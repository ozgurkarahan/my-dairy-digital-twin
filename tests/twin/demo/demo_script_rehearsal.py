"""One timed walkthrough of the live demo script (docs/demo-script.md), step by step, in a browser.

    python -B tests/twin/demo/demo_script_rehearsal.py                     own server, fresh demo-A and demo-C
    python -B tests/twin/demo/demo_script_rehearsal.py --shots DIR          and one screenshot per step
    python -B tests/twin/demo/demo_script_rehearsal.py --paced              wait each step's talk time too
    python -B tests/twin/demo/demo_script_rehearsal.py --base http://127.0.0.1:8766 --run-a demo-A --run-c demo-C

Without --base it starts its own twin server on TWIN_TEST_PORT with a fresh runs folder under the
test output, and makes demo-A (S-26-1159) and demo-C (S-26-1164) as tests/twin/agents/make_alarm_run.py
does; that part is not timed. With --base it uses runs that already exist: they must be fresh,
because step 5 signs the scope and step 6 records an approval in the run.

Each step clicks what the script says, waits until the screen shows the script's words, and prints
the seconds from the first click to that screen (machine time, not talk time). --paced then waits
the rest of the step's talk time, so the whole run lasts as long as the demo.
"""
import argparse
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

AT = "2026-11-03T15:00"
EMAIL = "Sample: %s\nResult: detected\nReport: Synthetic lab report: Listeria monocytogenes detected."
CHROMIUM = browser_gl.CHROMIUM               # SwiftShader, or the GPU with TWIN_TEST_GPU=1 (#282)
TILES = "**/tiles.openfreemap.org/**"
QUIET = ("Map ground off", "Failed to load resource")
NAME, ROLE = "A. Jensen", "QA manager"
LOT = "L263023A"


def listening(port):
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def post(base, endpoint, body):
    req = urllib.request.Request(base + "/api/" + endpoint, data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read())["data"]


def start_server(out):
    port = _support.PORT
    if listening(port):
        raise SystemExit("Port %d is already in use; set TWIN_TEST_PORT to a free port." % port)
    runs = out / "runs"
    shutil.rmtree(runs, ignore_errors=True)
    runs.mkdir(parents=True)
    log = (out / "server.log").open("w", encoding="utf-8")
    process = subprocess.Popen([sys.executable, "-B", str(_support.SERVER_SCRIPT), "--port", str(port)],
                               cwd=str(_support.ROOT), env=dict(os.environ, TWIN_RUNS=str(runs), TWIN_PLAIN_MAP="0"),   # the page as a person gets it (#97)
                               stdout=log, stderr=subprocess.STDOUT)
    for _ in range(240):
        if listening(port):
            return process, _support.BASE
        if process.poll() is not None:
            break
        time.sleep(0.25)
    raise SystemExit("The twin server did not come up on port %d (see %s)" % (port, out / "server.log"))


def make_run(base, run, sample):
    t = time.monotonic()
    post(base, "runs", {"run": run, "as_of": AT})
    made = time.monotonic() - t
    t = time.monotonic()
    intake = post(base, "intake", {"run": run, "as_of": AT, "email": EMAIL % sample})
    took = time.monotonic() - t
    counts = ((intake.get("cases") or [{}])[0].get("scope") or {}).get("counts")
    print("made %s in %.1f s; lab e-mail of %s taken in as %s in %.1f s; counts %s" % (
        run, made, sample, intake.get("classification"), took, json.dumps(counts, sort_keys=True)), flush=True)


def drawer(page):
    return page.locator("#simdrawer")


def wait_text(page, where, texts, timeout=60000):
    """Wait until the element `where` (a CSS selector) shows every text in `texts`, visible."""
    page.wait_for_function(
        "([sel, texts]) => { const e = document.querySelector(sel); if (!e || e.offsetParent === null) return false;"
        " const t = e.innerText; return texts.every(x => t.includes(x)) }", arg=[where, texts], timeout=timeout)


# The steps of docs/demo-script.md: number, short name, talk seconds, what is clicked, what the screen must show.
def step_alarm(page):
    page.click("#ly-tile-found")
    wait_text(page, "#ly-tile-found", ["Listeria monocytogenes detected on slicer 3"])
    wait_text(page, "#simdrawer", ["Sample S-26-1159", "The 5 earlier findings were all in drain 2 of hall A"])


def step_lots(page):
    page.click("#ly-tile-far")
    wait_text(page, "#ly-tile-far", ["24 lots: 20 affected, 4 uncertain"])
    wait_text(page, "#simdrawer", ["24 lots (20 affected, 4 uncertain)", "25 % of the lots, 17 % of the packs"])
    drawer(page).get_by_text("Show the 12 lots", exact=True).click()
    drawer(page).locator("button.twin-lot", has_text=LOT).first.wait_for(state="visible")


def step_pallets(page):
    drawer(page).locator("button.twin-lot", has_text=LOT).first.click()
    wait_text(page, "#simdrawer", ["Lot " + LOT, "31,520 packs = 27 pallets", "27 pallets recorded for this lot"])
    pallets = drawer(page).locator("details", has=page.locator("summary", has_text="Pallet IDs")).first
    pallets.locator("summary").click()
    page.wait_for_function("e => e.open", arg=pallets.element_handle())
    ids = [x for x in pallets.locator("p").inner_text().split(", ") if x.strip()]
    if len(ids) != 27:
        raise AssertionError("Pallet IDs of %s: %d, want 27" % (LOT, len(ids)))
    pallets.evaluate("e => e.scrollIntoView({block: 'start'})")
    wait_text(page, "#simdrawer", ["delivered to Retailer distribution centre (Køge)",
                                   "The parts add up: 31,520 made = 0 in our cold store + 0 on our trucks + 31,520 delivered"])


def step_customers(page):
    page.locator("#ly-back button").click()
    wait_text(page, "#simdrawer", ["Sent to 9 customers", "37,860", "18,800", "360,480",
                                   "Retailer distribution centre Hasselager"])
    cust = drawer(page).locator("button.ly-cust").first
    cust.scroll_into_view_if_needed()
    cust.click()


def step_sign(page):
    page.click("#ly-tile-waits")
    form = page.locator("form.twd-form").first
    form.wait_for(state="attached")
    form.evaluate("e => e.scrollIntoView({block: 'center'})")
    form.locator("input[value=withdrawal]").check()
    form.locator("input[data-twd-f=name]").fill(NAME)
    form.locator("button[data-twd-sign]").click()
    wait_text(page, "#ly-tile-waits", ["Scope signed: Withdrawal by " + NAME])
    wait_text(page, "#simdrawer", ["Withdrawal · signed by %s (%s)" % (NAME, ROLE)])
    page.locator(".twd-current").first.evaluate("e => e.scrollIntoView({block: 'center'})")


def step_approve(page):
    kind = page.locator(".ly-kind[data-kind=confirm-hold]")
    kind.evaluate("e => e.scrollIntoView({block: 'center'})")
    kind.locator(".ly-kind-approve").click()
    page.fill("#ly-approve-name", NAME)
    page.fill("#ly-approve-role", ROLE)
    page.click("#ly-approve-ok")
    page.wait_for_function("() => !document.getElementById('ly-approve').open", timeout=60000)
    page.wait_for_function("() => !document.querySelector('.ly-kind[data-kind=confirm-hold]')", timeout=60000)
    wait_text(page, "#ly-tile-waits", ["26 proposed actions in 4 kinds", "Scope signed: Withdrawal by " + NAME])
    done = "Confirm own-stock hold on 2 lots · approved by %s (%s)" % (NAME, ROLE)
    wait_text(page, "#simdrawer", [done])
    drawer(page).get_by_text("Recorded decisions", exact=True).evaluate("e => e.scrollIntoView({block: 'center'})")


def step_alarm_c(page):
    page.bring_to_front()
    page.click("#ly-tile-far")
    wait_text(page, "#ly-tile-far", ["8 lots: 1 affected, 7 suspect"])
    wait_text(page, "#simdrawer", ["8 lots (1 affected, 7 suspect)", "Sent to 8 customers"])


STEPS = [
    (1, "The alarm", 15, "A", step_alarm),
    (2, "The impacted lots", 20, "A", step_lots),
    (3, "The pallets of one lot", 20, "A", step_pallets),
    (4, "The customers", 15, "A", step_customers),
    (5, "A person signs the scope", 20, "A", step_sign),
    (6, "One approval for one kind", 10, "A", step_approve),
    (7, "Optional: alarm C", 20, "C", step_alarm_c),
]


def open_page(browser, base, run, errors, tiles):
    page = browser.new_page(viewport={"width": 1600, "height": 900})
    page.on("pageerror", lambda e: errors.append("pageerror " + str(e)))
    page.on("console", lambda m: errors.append(m.type + " " + m.text) if m.type == "error" else None)
    if not tiles:
        page.route(TILES, lambda route: route.abort())
    t = time.monotonic()
    page.goto(base + "/twin.html?" + urllib.parse.urlencode({"run": run, "as_of": AT, "view": "customers"}), timeout=60000)
    page.wait_for_function("at => window.TWIN && TWIN.ready && !TWIN.busy && !TWIN.error && TWIN.as_of === at",
                           arg=AT, timeout=180000)
    page.wait_for_timeout(1000)
    return page, time.monotonic() - t


def walk(base, runs, args):
    from playwright.sync_api import sync_playwright
    shots = Path(args.shots) if args.shots else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)
    rows, ok = [], True
    with sync_playwright() as p:
        browser = p.chromium.launch(args=CHROMIUM, headless=not args.headed)
        try:
            errors = []
            pages = {}
            for tag in ("A", "C") if not args.skip_c else ("A",):
                pages[tag], secs = open_page(browser, base, runs[tag], errors, not args.no_tiles)
                print("pre-load: page of %s ready in %.1f s (before the demo starts, not counted)" % (runs[tag], secs), flush=True)
            pages["A"].bring_to_front()
            if shots:
                pages["A"].screenshot(path=str(shots / "step-0-ready.png"))
            start = time.monotonic()
            for number, name, talk, tag, action in STEPS:
                if tag not in pages:
                    continue
                t = time.monotonic()
                try:
                    action(pages[tag])
                    passed, why = True, ""
                except Exception as exc:  # noqa: BLE001 - one failed step is reported, then the run goes on
                    passed, why = False, str(exc).splitlines()[0][:300]
                machine = time.monotonic() - t
                ok = ok and passed
                pages[tag].wait_for_timeout(400)
                if shots:
                    pages[tag].screenshot(path=str(shots / ("step-%d.png" % number)))
                if args.paced and talk > machine:
                    time.sleep(talk - machine)
                rows.append((number, name, talk, machine, passed))
                print("%s  step %d  %-28s machine %5.1f s  talk %3d s%s" % (
                    "PASS" if passed else "FAIL", number, name, machine, talk, ("  " + why) if why else ""), flush=True)
            total = time.monotonic() - start
            bad = [e for e in errors if not any(q in e for q in QUIET)]
            if bad:
                ok = False
                print("FAIL  console or page errors: %s" % json.dumps(bad[:5]), flush=True)
        finally:
            browser.close()
    main_rows = [r for r in rows if r[0] <= 6]
    print("machine time, steps 1-6: %.1f s; with step 7: %.1f s; talk time planned: %d s (steps 1-6) + %d s (step 7)" % (
        sum(r[3] for r in main_rows), sum(r[3] for r in rows), sum(r[2] for r in main_rows),
        sum(r[2] for r in rows if r[0] == 7)), flush=True)
    print("wall clock of the walkthrough%s: %.1f s" % (" (paced)" if args.paced else "", total), flush=True)
    return ok


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base", help="a running twin server; default: start one on TWIN_TEST_PORT")
    parser.add_argument("--run-a", default="demo-A")
    parser.add_argument("--run-c", default="demo-C")
    parser.add_argument("--shots", help="a folder for one screenshot per step")
    parser.add_argument("--paced", action="store_true", help="wait each step's talk time")
    parser.add_argument("--skip-c", action="store_true", help="leave out the optional step on alarm C")
    parser.add_argument("--no-tiles", action="store_true", help="block the map tiles (no network)")
    parser.add_argument("--headed", action="store_true", help="show the browser")
    args = parser.parse_args()
    runs = {"A": args.run_a, "C": args.run_c}
    server = None
    if args.base:
        base = args.base.rstrip("/")
    else:
        out = _support.out("demo-rehearsal")
        server, base = start_server(out)
    try:
        if server:
            make_run(base, runs["A"], "S-26-1159")
            if not args.skip_c:
                make_run(base, runs["C"], "S-26-1164")
        ok = walk(base, runs, args)
    finally:
        if server:
            server.terminate()
            server.wait(30)
    print("RESULT %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
