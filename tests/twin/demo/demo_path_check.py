"""The demo path, end to end: a laboratory alarm, its lots, their pallets and their customers.

    python -B tests/twin/demo/demo_path_check.py              compare with demo_path_expected.json
    python -B tests/twin/demo/demo_path_check.py --record     write demo_path_expected.json (on a known-good tree)
    python -B tests/twin/demo/demo_path_check.py --no-browser only the server part

Starts its own twin server on TWIN_TEST_PORT with a fresh runs folder under the test output,
makes alarm A and alarm C as a person does from the helper page, and checks the case, the lot
groups, every lot -> pallet and lot -> customer link of the trace, and the notice's totals
against the recorded file. Then the page, with the map tiles blocked, must show the same figures
on both alarms, the history must open, and the old layout must open, with no console error.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
import urllib.parse
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _support  # noqa: E402
import browser_gl  # noqa: E402

for _stream in (sys.stdout, sys.stderr):
    _stream.reconfigure(errors="backslashreplace")

HERE = Path(__file__).resolve().parent
EXPECTED = HERE / "demo_path_expected.json"
OUT = _support.out("demo")
RUNS = OUT / "runs"
PORT = _support.PORT
BASE = _support.BASE
AT = "2026-11-03T15:00"
ALARMS = {"A": "S-26-1159", "C": "S-26-1164"}
EMAIL = "Sample: %s\nResult: detected\nReport: Synthetic lab report: Listeria monocytogenes detected."
TILES = "**/tiles.openfreemap.org/**"
QUIET = ("Map ground off", "Failed to load resource")
CHROMIUM = browser_gl.CHROMIUM               # SwiftShader, or the GPU with TWIN_TEST_GPU=1 (#282)

results = []


def check(name, ok, detail=None):
    results.append(bool(ok))
    print("%s  %s" % ("PASS" if ok else "FAIL", name), flush=True)
    if not ok and detail is not None:
        print("      " + json.dumps(detail, sort_keys=True, default=str)[:1500], flush=True)


def listening(port):
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def start_server():
    if listening(PORT):
        raise SystemExit("Port %d is already in use; set TWIN_TEST_PORT to a free port." % PORT)
    shutil.rmtree(RUNS, ignore_errors=True)
    RUNS.mkdir(parents=True)
    env = dict(os.environ, TWIN_RUNS=str(RUNS), TWIN_PLAIN_MAP="0")   # the page as a person gets it (#97)
    log = (OUT / "server.log").open("w", encoding="utf-8")
    process = subprocess.Popen([sys.executable, "-B", str(_support.SERVER_SCRIPT), "--port", str(PORT)],
                               cwd=str(_support.ROOT), env=env, stdout=log, stderr=subprocess.STDOUT)
    for _ in range(240):
        if listening(PORT):
            return process
        if process.poll() is not None:
            break
        time.sleep(0.25)
    raise SystemExit("The twin server did not come up on port %d (see %s)" % (PORT, OUT / "server.log"))


def get(endpoint, **query):
    with urllib.request.urlopen(BASE + "/api/" + endpoint + "?" + urllib.parse.urlencode(query), timeout=300) as r:
        return json.loads(r.read())["data"]


def post(endpoint, body):
    req = urllib.request.Request(BASE + "/api/" + endpoint, data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read())["data"]


def digest(items):
    return hashlib.sha256("\n".join(items).encode("utf-8")).hexdigest()


def fingerprint(run):
    cases = get("cases", run=run, as_of=AT)["cases"]
    case = cases[0]
    scope, trace = case["scope"], case["trace"]
    lots = scope["affected"] + scope["uncertain"] + scope["suspect"]
    notice = get("notice", run=run, as_of=AT, lots=",".join(lots))
    links = trace["links"]
    by_lot = {}
    for lot in sorted(lots):
        pallets = sorted(l["to_id"] for l in links if l["link_type"] == "on_pallet" and l["from_id"] == lot)
        customers = sorted({l["customer_gln"] for l in links if l["link_type"] == "delivered_to" and l["from_id"] == lot})
        by_lot[lot] = {"pallets": len(pallets), "pallets_sha256": digest(pallets), "customers": customers}
    edges = sorted("%s|%s|%s" % (l.get("from_id"), l["link_type"], l.get("to_id") or l.get("customer_gln")) for l in links)
    kinds = {}
    for l in links:
        kinds[l["link_type"]] = kinds.get(l["link_type"], 0) + 1
    return {
        "cases": len(cases),
        "case_id": case["case_id"],
        "counts": scope["counts"],
        "affected": sorted(scope["affected"]),
        "uncertain": sorted(scope["uncertain"]),
        "suspect": sorted(scope["suspect"]),
        "trace_lots_equal_scope": sorted(trace["lots"]) == sorted(lots),
        "customers": sorted(trace["customers"]),
        "pallets": len(trace["pallets"]),
        "pallets_sha256": digest(sorted(trace["pallets"])),
        "farms": len(trace["farms"]),
        "silo_lots": len(trace["silo_lots"]),
        "link_kinds": dict(sorted(kinds.items())),
        "edges_sha256": digest(edges),
        "by_lot": by_lot,
        "notice_totals": {k: notice["totals"][k] for k in sorted(notice["totals"]) if k != "difference_basis"},
    }


def make_runs():
    runs = {}
    for tag, sample in ALARMS.items():
        name = "demo-check-" + tag
        post("runs", {"run": name, "as_of": AT})
        intake = post("intake", {"run": name, "as_of": AT, "email": EMAIL % sample})
        check("alarm %s: the lab e-mail of %s is taken in as an alarm" % (tag, sample),
              intake.get("classification") == "alarm" and intake.get("cases"), intake.get("classification"))
        runs[tag] = name
    return runs


def server_part(runs, expected, record):
    found = {tag: fingerprint(run) for tag, run in runs.items()}
    if record:
        EXPECTED.write_text(json.dumps({"as_of": AT, "alarms": ALARMS, "found": found}, indent=1, sort_keys=True) + "\n",
                            encoding="utf-8")
        print("Recorded %s" % EXPECTED)
        return found
    for tag, got in found.items():
        want = expected["found"][tag]
        for key in ("cases", "case_id", "counts", "affected", "uncertain", "suspect", "trace_lots_equal_scope"):
            check("alarm %s: %s as recorded" % (tag, key), got[key] == want[key], {"got": got[key], "want": want[key]})
        check("alarm %s: every lot's pallets and customers as recorded" % tag, got["by_lot"] == want["by_lot"],
              {lot: {"got": got["by_lot"].get(lot), "want": want["by_lot"].get(lot)}
               for lot in sorted(set(got["by_lot"]) | set(want["by_lot"])) if got["by_lot"].get(lot) != want["by_lot"].get(lot)})
        for key in ("customers", "pallets", "pallets_sha256", "farms", "silo_lots", "link_kinds", "edges_sha256"):
            check("alarm %s: trace %s as recorded" % (tag, key), got[key] == want[key], {"got": got[key], "want": want[key]})
        check("alarm %s: notice totals as recorded" % tag, got["notice_totals"] == want["notice_totals"],
              {"got": got["notice_totals"], "want": want["notice_totals"]})
    return found


def open_page(browser, query, errors, at):
    page = browser.new_page(viewport={"width": 1600, "height": 900})
    page.on("pageerror", lambda e: errors.append("pageerror " + str(e)))
    page.on("console", lambda m: errors.append(m.type + " " + m.text) if m.type == "error" else None)
    page.route(TILES, lambda route: route.abort())
    page.goto(BASE + "/twin.html?" + query, timeout=60000)
    page.wait_for_function("at => window.TWIN && TWIN.ready && !TWIN.busy && !TWIN.error && (!at || TWIN.as_of === at)",
                           arg=at, timeout=180000)
    page.wait_for_timeout(500)
    return page


def browser_part(runs, found):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(args=CHROMIUM)
        try:
            for tag, run in runs.items():
                errors = []
                page = open_page(browser, "run=%s&as_of=%s&view=customers&panel=alarm" % (run, AT), errors, AT)
                page.wait_for_function("() => { try { const m = TWIN.ly.model(); return m.state === 'case' && !!m.far } catch (e) { return false } }",
                                       timeout=60000)
                far = page.evaluate("() => TWIN.ly.model().far")
                f, tot = found[tag], found[tag]["notice_totals"]
                want = {"lots": len(f["affected"]) + len(f["uncertain"]) + len(f["suspect"]), "affected": len(f["affected"]),
                        "uncertain": len(f["uncertain"]), "suspect": len(f["suspect"]), "packs": tot["packs_made"],
                        "customers": tot["customers"], "held": tot["packs_in_cold_store"], "trucks": tot["packs_on_trucks"],
                        "atCustomers": tot["packs_at_customers"]}
                got = {k: far.get(k) for k in want}
                check("page, alarm %s: lots, groups, packs, customers, held, on trucks, at customers as the server's" % tag,
                      got == want, {"page": got, "server": want})
                text = page.evaluate("() => (document.getElementById('ly-tile-far') || {}).innerText || ''")
                check("page, alarm %s: the tile 'How far' names %d lots and %d customers" % (tag, want["lots"], want["customers"]),
                      ("%d lot" % want["lots"]) in text and ("%d customer" % want["customers"]) in text, text[:300])
                page.close()
                bad = [e for e in errors if not any(q in e for q in QUIET)]
                check("page, alarm %s: no console error and no page error" % tag, not bad, bad[:5])
            for label, query in (("the history, no run", "as_of=2026-11-02T09:00"),
                                 ("the old layout on alarm A", "run=%s&as_of=%s&view=customers&layout=0" % (runs["A"], AT))):
                errors = []
                page = open_page(browser, query, errors, None)
                page.close()
                bad = [e for e in errors if not any(q in e for q in QUIET)]
                check("page, %s: opens, no console error and no page error" % label, not bad, bad[:5])
        finally:
            browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--record", action="store_true", help="write the expected file instead of comparing")
    parser.add_argument("--no-browser", action="store_true", help="skip the page part")
    args = parser.parse_args()
    expected = None if args.record else json.loads(EXPECTED.read_text(encoding="utf-8"))
    start = time.monotonic()
    server = start_server()
    try:
        runs = make_runs()
        found = server_part(runs, expected, args.record)
        if not args.no_browser:
            browser_part(runs, found)
    finally:
        server.terminate()
        server.wait(30)
    print("RESULT %d/%d passed in %.0f s" % (sum(results), len(results), time.monotonic() - start))
    return 0 if results and all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
