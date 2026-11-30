"""Stage 2b check 6: the twin page on the rebuilt history (normal life) and on a fresh run after the SL-3
swab is reported detected. Starts its own server on 127.0.0.1:<_support.PORT> and stops it. Python Playwright, already
installed. Screenshots and evidence in tests/_out/browser2b/. All data synthetic."""
import json
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
import urllib.request

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "page"))   # tests/twin/page
import _page  # noqa: E402   # with_layout and the helpers that work on both layouts

ROOT = _support.ROOT
OUT = _support.out("browser2b")
BASE = _support.BASE
AT = "2026-11-03T15:00"
RUN = "stage2b-browser"
CHECKS = []
import sqlite3  # noqa: E402

with sqlite3.connect(_support.paths.HISTORY.as_uri() + "?mode=ro", uri=True) as c:
    SWAB = c.execute("SELECT sample_id FROM lims_samples WHERE equipment_id='SL-3' AND site='blade' "
                     "AND t_taken='2026-11-01T10:30'").fetchone()[0]
    FARMS = c.execute("SELECT COUNT(*) FROM mc_farms").fetchone()[0]


def check(name, ok, detail=None):
    CHECKS.append({"check": name, "pass": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + ("" if detail is None else " | " + json.dumps(detail)), flush=True)


def ready(page, at):
    page.wait_for_function("at => window.TWIN && TWIN.ready && !TWIN.busy && !TWIN.error && TWIN.as_of===at",
                           arg=at, timeout=600000)
    page.wait_for_load_state("networkidle")


def post(endpoint, body):
    req = urllib.request.Request(BASE + "/api/" + endpoint, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=900) as r:
        return json.loads(r.read())["data"]


def main():
    runs = _support.paths.RUNS
    shutil.rmtree(runs / RUN, ignore_errors=True)
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", _support.PORT)) == 0:
            raise SystemExit("Port %d is already in use; set TWIN_TEST_PORT to a free port." % _support.PORT)
    server = subprocess.Popen([sys.executable, "-B", str(_support.SERVER_SCRIPT), "--port", str(_support.PORT)],
                              cwd=str(ROOT), stdout=open(OUT / "server.log", "w"), stderr=subprocess.STDOUT)
    errors = []
    try:
        for _ in range(100):
            try:
                urllib.request.urlopen(BASE + "/api/dictionary?as_of=" + AT, timeout=5).read()
                break
            except OSError:
                time.sleep(0.3)
        status = urllib.request.urlopen(BASE + "/data/records/twin-plant-state.sqlite", timeout=5).status \
            if False else None
        try:
            urllib.request.urlopen(BASE + "/data/records/twin-plant-state.sqlite", timeout=5)
            status = 200
        except urllib.error.HTTPError as exc:
            status = exc.code
        check("the static server refuses the plant state file", status == 403, status)
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = browser.new_page(viewport={"width": 1680, "height": 1050})
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                # 1. Normal life on the new history, the farms stop of the map.
                page.goto(_page.with_layout(BASE + "/twin.html?as_of=2026-10-20T12:00&view=farms"))
                ready(page, "2026-10-20T12:00")
                page.wait_for_timeout(4000)
                state = page.evaluate("() => ({farms: TWIN.farms, alarm: !!TWIN.scope, note: document.getElementById('twin-farms-note').textContent,"
                                      " ground: document.body.getAttribute('data-ground'), summary: document.getElementById('twin-summary').textContent})")
                check("normal life: no alarm, the page says no case", not state["alarm"] and "No alarm" in state["summary"], state)
                check("farms drawn from the records (farm master)", state["farms"] and state["farms"]["drawn"] == FARMS
                      and str(FARMS) + " farms" in state["note"], state["farms"])
                text = page.locator("body").text_content()
                check("the page says the data is synthetic", "ynthetic" in text)
                page.screenshot(path=str(OUT / "normal-life-farms.png"))
                page.goto(_page.with_layout(BASE + "/twin.html?as_of=2026-10-20T12:00"))
                ready(page, "2026-10-20T12:00")
                page.wait_for_timeout(3000)
                page.screenshot(path=str(OUT / "normal-life-whole.png"))
                # 2. A fresh run, the SL-3 swab reported detected at 3 Nov 15:00.
                post("runs", {"run": RUN, "as_of": AT})
                intake = post("intake", {"run": RUN, "as_of": AT, "email": "Sample: %s\nResult: detected\nReport: Synthetic "
                                                                       "stage 2b browser check." % SWAB})
                check("intake: the SL-3 swab is an alarm with a case", intake["classification"] == "alarm"
                      and len(intake["cases"]) == 1, intake["classification"])
                page.goto(_page.with_layout(BASE + "/twin.html?run=" + RUN + "&as_of=" + AT + "&view=farms&panel=alarm"))
                ready(page, AT)
                page.wait_for_timeout(4000)
                alarm = page.evaluate("() => ({counts: TWIN.scope && TWIN.scope.counts, farms: TWIN.farms,"
                                      " hot: (TWIN.affectedTrace||{}).farms ? TWIN.affectedTrace.farms.length : 0})")
                check("alarm run: scope 20 affected and 4 uncertain at 15:00", alarm["counts"] and alarm["counts"]["affected"] == 20
                      and alarm["counts"]["uncertain"] == 4, alarm["counts"])
                check("alarm run: affected farms highlighted from the trace", alarm["hot"] > 0 and alarm["farms"]["drawn"] == FARMS, alarm)
                page.screenshot(path=str(OUT / "alarm-A-farms.png"))
                # New layout: a lot is reached through the sheet "How far" and its list ("Show the N lots"), not in an open panel
                n_lots = sum(alarm["counts"].get(k, 0) for k in ("affected", "uncertain", "suspect"))
                _page.sheet(page, "far")
                page.locator("#simdrawer").get_by_text("Show the %d lots" % n_lots, exact=True).first.click()
                page.locator('#simdrawer [data-twin-lot="L263073A"]:visible').first.click()
                page.wait_for_function("() => document.getElementById('twin-cold')", timeout=300000)
                page.wait_for_timeout(1500)
                cold = page.locator("#twin-cold").inner_text()
                check("lot panel shows the pallets still in the cold store", "Our cold store" in cold and "pallets" in cold, cold[:300])
                page.screenshot(path=str(OUT / "alarm-A-lot-cold-store.png"))
                check("no page error or console error", not errors, errors[:10])
            finally:
                browser.close()
    finally:
        server.terminate()
        server.wait(timeout=30)
        shutil.rmtree(runs / RUN, ignore_errors=True)
    with socket.socket() as s:
        free = s.connect_ex(("127.0.0.1", _support.PORT)) != 0
    check("port %d closed after the check" % _support.PORT, free)
    (OUT / "browser-evidence.json").write_text(json.dumps(CHECKS, indent=2) + "\n", encoding="utf-8")
    failed = [c["check"] for c in CHECKS if not c["pass"]]
    print("BROWSER CHECKS:", len(CHECKS) - len(failed), "passed,", len(failed), "failed")
    return not failed


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
