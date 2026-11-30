"""Builder B browser checks of the twin page. Reads only; never writes to the records server.
Converted from deck/_working/twin/parity/test_b.py (15 November 2026) to the new layout: locations from
tests/twin/_support.py, the port from TWIN_TEST_PORT. Every check of the original is kept.

  python -B tests/twin/page/test_b.py live      # the page against the server as it runs now
  python -B tests/twin/page/test_b.py stub      # /api/moves, /api/customers extras and data/twin-routes.js stubbed in the browser (stub_b.py)
  python -B tests/twin/page/test_b.py stubreal  # as stub, with the real data/twin-routes.js
  python -B tests/twin/page/test_b.py noserver  # the same page on a plain file server (started here on TWIN_TEST_PORT+1)
  python -B tests/twin/page/test_b.py speed     # the page's own cost of a 1 h step
  python -B tests/twin/page/test_b.py trace     # following a lot lights its farms and rounds
Starts the twin server itself when none answers on the port, and stops it.
Writes test-b-<phase>.json and screenshots under tests/_out/page/. Exit code 0 only when every check passes.
"""
import json
import sys
import time
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _page  # noqa: E402
import stub_b  # noqa: E402

HERE = _page.OUT
PHASE = sys.argv[1] if len(sys.argv) > 1 else "live"
BASE = _page.PAGE
CHECKS = []
OUT = {"phase": PHASE, "checks": CHECKS, "console": [], "api": []}


def check(name, ok, detail=None):
    CHECKS.append({"check": name, "pass": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + ("" if detail is None else " | " + json.dumps(detail)[:300]), flush=True)


def ready(page, timeout=120000):
    page.wait_for_function("window.TWIN && TWIN.ready && !TWIN.busy", timeout=timeout)


def speed(page, n):
    """Press the speed button of n minutes a second: on the new layout the speed chip is opened first (its box holds the buttons)."""
    if _page.layout_on(page) and not _page._shown(page, "#simspd"):
        page.click("#ly-speed")
        page.wait_for_selector("#ly-speedbox", state="visible", timeout=5000)
    page.click("#simspd button[data-s='%d']" % n)


def key_whole(page):
    """The colour key: closed at load (the Key button #ly-keyb is seen), whole when that button is pressed. Returns (shown at load, text when pressed)."""
    at_load = _page._shown(page, "#geokey")
    if _page.layout_on(page):
        page.click("#ly-keyb")
        page.wait_for_timeout(500)
    return at_load, page.evaluate("() => { const k = document.getElementById('geokey'); const r = k.getBoundingClientRect(); "
                                  "return {shown: r.width > 0 && r.height > 0 && getComputedStyle(k).display !== 'none' && getComputedStyle(k).visibility !== 'hidden', "
                                  "note: (k.querySelector('.twnote') || {}).textContent || '', text: k.innerText || ''} }")


def geo(page):
    page.wait_for_function("window.__GEO && __GEO.on", timeout=40000)


def stub(page):
    def moves(route):
        q = parse_qs(urlparse(route.request.url).query)
        body = stub_b.moves(q["as_of"][0], int(q.get("days", ["2"])[0]))
        route.fulfill(status=200, content_type="application/json; charset=utf-8", body=json.dumps(body))

    def customers(route):
        r = route.fetch()
        route.fulfill(response=r, body=json.dumps(stub_b.customers(r.json())))

    def routes(route):
        route.fulfill(status=200, content_type="text/javascript", body=stub_b.routes_js())
    page.route("**/api/moves?*", moves)
    page.route("**/api/customers?*", customers)
    if PHASE != "stubreal":  # stubreal: builder A's real data/twin-routes.js
        page.route("**/data/twin-routes.js", routes)


if PHASE == "noserver":
    _page.files_for_this_script(_page.FRONTEND_PORT, _page._support.paths.FRONTEND)
else:
    _page.server_for_this_script()
with sync_playwright() as p:
    b = p.chromium.launch(args=_page.CHROMIUM)
    page = b.new_page(viewport={"width": 1600, "height": 1000})
    page.on("pageerror", lambda e: OUT["console"].append("pageerror " + str(e)))
    page.on("console", lambda m: OUT["console"].append(m.type + " " + m.text) if m.type in ("error", "warning") else None)
    page.on("request", lambda r: OUT["api"].append(r.url.split("/api/")[1].split("&as_of")[0]) if "/api/" in r.url else None)

    if PHASE == "noserver":
        page.goto(_page.with_layout(_page.NO_SERVER_PAGE))
        page.wait_for_function("document.body.dataset.twinState==='error'", timeout=60000)
        st = _page.more_text(page, "#twin-status")
        check("no-server message", st == "No records server on this address. Open http://localhost:8766/twin.html", st)
        page.screenshot(path=str(HERE / "test-b-noserver.png"))

    elif PHASE == "live":
        page.goto(_page.with_layout(BASE + "?as_of=2026-11-02T06:30"))
        ready(page)
        geo(page)
        page.wait_for_timeout(2500)
        check("no page error", not [c for c in OUT["console"] if c.startswith("pageerror")], OUT["console"])
        info = page.evaluate("""() => ({farms: TWIN.farms, farmLabels: document.querySelectorAll('.geolb.twfarm').length,
          oldFarmLabels: document.querySelectorAll('.geolb.geofarm:not(.twfarm)').length,
          shownFarmLabels: [...document.querySelectorAll('.geolb.twfarm')].filter(e => getComputedStyle(e).display !== 'none').length,
          shownRoundLabels: [...document.querySelectorAll('.geolb.twround')].filter(e => getComputedStyle(e).display !== 'none').length,
          moves: TWIN.moves, status: document.getElementById('twin-status').textContent})""")
        check("66 farms from the records", info["farms"]["drawn"] == 66 and info["farmLabels"] == 66 and info["oldFarmLabels"] == 0, info)
        check("no permanent wall of farm codes or round names (whole view, no alarm)", info["shownFarmLabels"] == 0 and info["shownRoundLabels"] == 0, info)
        appearance = page.evaluate("""() => {
          const layers = __GEO.map.__deck.props.layers;
          const places = layers.find(l => l.id === 'geo-places');
          const palette = {farm:'#2F6B5A',retail:'#3F6FA0',logistics:'#475569',
            manufacturer:'#0F766E',exit:'#64748B',exitship:'#64748B'};
          const svg = (layer, row) => decodeURIComponent(layer.props.getIcon(row).url.split(',')[1]);
          const normal = places.props.data.filter(d => d.st === 'normal' && palette[d.ty]);
          const wholesalers = TWIN.customers.filter(c => c.kind === 'wholesaler');
          const lab = layers.find(l => l.id === 'mi-lab');
          return {normal: normal.length,
            wrongColours: normal.filter(d => !svg(places, d).includes(palette[d.ty])).map(d => d.id),
            wholesalers: wholesalers.map(c => {
              const d = places.props.data.find(p => p.id === c.place_id);
              return {id:c.place_id, warehouse:!!d && d.ty === 'logistics' && svg(places, d).includes('#475569')};
            }),
            lab: !!lab && lab.props.data.length === 1 && svg(lab, lab.props.data[0]).includes('#0F1720'),
            exports: layers.filter(l => l.id === 'geo-exports').length};
        }""")
        check("rendered place icons use White Tile colours, including record-added wholesaler warehouses",
              appearance["normal"] >= 66 and not appearance["wrongColours"]
              and len(appearance["wholesalers"]) >= 2
              and all(w["warehouse"] for w in appearance["wholesalers"]) and appearance["lab"], appearance)
        check("the live map has no export arcs to other countries", appearance["exports"] == 0, appearance["exports"])
        key0, key = key_whole(page)
        check("legend closed at load (the Key button is seen), whole when pressed, with the no-GPS line",
              not key0 and _page._shown(page, "#ly-keyb") and key["shown"] and "no GPS" in key["note"], {"at_load": key0, "pressed": key})
        page.click("#ly-keyb")   # closed again: the rest of the phase looks at the map
        # The server now has /api/moves (HANDOFF-twin-page.md: this check still expected it to be absent). The
        # live expectation is that the trips are read; the page without the call is checked at the end of this
        # phase, with the call answered 404 in the browser.
        check("vehicle trips read from /api/moves", info["moves"] and info["moves"]["tanker_runs"] > 0 and info["moves"]["trucks"] > 0
              and "Read-only" in info["status"], info)
        for i, name in enumerate(["whole", "farms", "cheese", "halls", "cold", "customers"]):
            page.click('#simstops button[data-v="%s"]' % name)
            page.wait_for_timeout(2600)
            sel = page.evaluate("document.querySelector('#simstops button.sel') && document.querySelector('#simstops button.sel').getAttribute('data-v')")
            check("step %d %s switches" % (i + 1, name), sel == name, sel)
            if name == "farms":
                fc = page.evaluate("""() => {const e = document.querySelector('.geolb.geofcard'); const r = e && e.firstChild.getBoundingClientRect();
                  return e && {w: r.width, off: e.classList.contains('geooff'), text: e.textContent}}""")
                check("farm card shows at step 2", fc and fc["w"] > 50 and not fc["off"] and "66 farms" in fc["text"], fc)
                page.screenshot(path=str(HERE / "test-b-live-farms.png"))
            if name == "customers":
                page.screenshot(path=str(HERE / "test-b-live-customers.png"))
        page.click('#simstops button[data-v="whole"]')
        # play: three 1 h steps, timed; farms and customers must not be read again within the same day
        n0 = len([a for a in OUT["api"] if a.startswith("farms")])
        c0 = page.evaluate("TWIN.clock")
        t0 = time.time()
        page.click("#simplay")
        page.wait_for_function("TWIN.clock >= %d && !TWIN.busy" % (c0 + 180), timeout=120000)
        dt = time.time() - t0
        page.click("#simplay")
        n1 = len([a for a in OUT["api"] if a.startswith("farms")])
        check("play advances the clock 3 h", True, {"seconds_for_3_steps": round(dt, 2)})
        check("farms not re-read inside the same day", n1 == n0, {"farm_reads_before": n0, "after": n1})
        OUT["step_seconds"] = round(dt / 3, 2)
        # day change re-reads farms once
        _page.jump(page, "2026-11-03T06:30")
        n2 = len([a for a in OUT["api"] if a.startswith("farms")])
        check("farms read again on a new day", n2 == n1 + 1, {"after_day_change": n2})
        check("no page error after play and jump", not [c for c in OUT["console"] if c.startswith("pageerror")], OUT["console"][-5:])
        # a server without /api/moves (older server or run copy): no vehicles, no error
        page2 = b.new_page(viewport={"width": 1600, "height": 1000})
        c2 = []
        page2.on("pageerror", lambda e: c2.append("pageerror " + str(e)))
        page2.route("**/api/moves?*", lambda r: r.fulfill(status=404, content_type="application/json", body='{"error": "Unknown API call."}'))
        page2.goto(_page.with_layout(BASE + "?as_of=2026-11-02T06:30"))
        ready(page2)
        geo(page2)
        page2.wait_for_timeout(2500)
        d404 = page2.evaluate("() => ({moves: TWIN.moves, vehicles: (TWIN.mapVehicles || []).length, status: document.getElementById('twin-status').textContent})")
        check("degrades without /api/moves (no vehicles, no error)", d404["moves"] is None and d404["vehicles"] == 0
              and "Read-only" in d404["status"] and not c2, {"page": d404, "errors": c2})
        page2.close()

    elif PHASE in ("stub", "stubreal"):
        stub(page)
        page.goto(_page.with_layout(BASE + "?as_of=2026-11-02T06:30&view=farms"))
        ready(page)
        geo(page)
        page.wait_for_timeout(3500)
        check("no page error", not [c for c in OUT["console"] if c.startswith("pageerror")], OUT["console"])
        info = page.evaluate("""() => ({moves: TWIN.moves, v: __GEO.v, veh: (TWIN.mapVehicles || []).length,
          cust: [...document.querySelectorAll('.geolb.geoplace')].map(e => e.firstChild.firstChild.textContent + ' / ' + (e.querySelector('.geot') || {}).textContent),
          twcd: [...document.querySelectorAll('.geolb .twcd')].map(e => e.textContent),
          tkcard: (document.querySelector('#geotk') || {}).innerText})""")
        check("tankers on the road from moves", len(info["v"]["tk"]) >= 3, info["v"])
        check("trucks on the road from moves", len(info["v"]["tr"]) >= 1, info["v"])
        check("new customers on the map", sum(1 for c in info["cust"] if "(test)" in c) == 5, info["cust"])
        check("per-customer card lines", len(info["twcd"]) >= 8, info["twcd"])
        check("tanker card says estimated, no GPS", "no GPS" in (info["tkcard"] or "") and "km/h" not in (info["tkcard"] or ""), info["tkcard"])
        page.screenshot(path=str(HERE / ("test-b-%s-farms.png" % PHASE)))
        # hover a tanker: its tag shows with the no-GPS line; without hover no tanker tag
        tags0 = page.evaluate("[...document.querySelectorAll('.geotag')].filter(e=>e.style.visibility==='visible').map(e=>e.textContent)")
        pt = page.evaluate("""() => {const v = TWIN.mapVehicles.find(x => x.id.startsWith('tk')); const m = __GEO.map, q = m.project(v.p),
          r = m.getCanvas().getBoundingClientRect(); return {id: v.id, x: r.left + q.x, y: r.top + q.y}}""")
        page.mouse.move(pt["x"] - 40, pt["y"] - 40)
        page.mouse.move(pt["x"], pt["y"], steps=5)
        page.wait_for_timeout(800)
        pt["top"] = page.evaluate("([x, y]) => {const e = document.elementFromPoint(x, y); return e && (e.id || e.className || e.tagName) + ''}", [pt["x"], pt["y"]])
        pt["hovered"] = page.evaluate("TWIN.hovered")
        tags1 = page.evaluate("[...document.querySelectorAll('.geotag')].filter(e=>e.style.visibility==='visible').map(e=>e.textContent)")
        check("no always-on tanker tags", not any(t.startswith("T-") for t in tags0), tags0)
        check("hovered tanker shows its tag with the no-GPS words", any("no GPS" in t for t in tags1), {"hover": pt, "tags": tags1})
        page.screenshot(path=str(HERE / ("test-b-%s-hover.png" % PHASE)))
        # pinned at a farm at its pickup time: jump to a pickup minute and compare the head with the farm
        m = stub_b.moves("2026-11-02T06:30", 1)["data"]["tanker_runs"]
        run = next(r for r in m if r["route"] in ("R01", "R02", "R05", "R11", "R13") and len(r["stops"]) >= 2 and r["stops"][1]["t_pickup"] > r["t_depart"])
        for which, key in (("road (stubbed twin-routes)", run),
                           ("straight fallback", next(r for r in m if r["route"] not in ("R01", "R02", "R05", "R11", "R13") and len(r["stops"]) >= 2))):
            s = key["stops"][1]
            _page.jump(page, s["t_pickup"])
            page.wait_for_timeout(600)
            got = page.evaluate("""([tk, farm]) => {const v = (TWIN.mapVehicles || []).find(x => x.id === 'tk' + tk); return v && v.p}""", [key["tanker_id"], s["farm_id"]])
            c = stub_b._db().execute("select lon,lat from mc_farms where farm_id=?", (s["farm_id"],)).fetchone()
            d = got and ((got[0] - c[0]) ** 2 + (got[1] - c[1]) ** 2) ** 0.5
            check("tanker at its farm at the recorded pickup time, " + which.replace("stubbed", "stubbed" if PHASE == "stub" else "real"), d is not None and d < 0.002, {"run": key["run_id"], "farm": s["farm_id"], "head": got, "farm_at": c, "deg": d})
        # play: tankers move between steps
        _page.jump(page, "2026-11-02T05:00")
        page.wait_for_timeout(500)
        a = page.evaluate("JSON.stringify(TWIN.mapVehicles)")
        speed(page, 10)
        page.click("#simplay")
        page.wait_for_function("TWIN.clock >= %d && !TWIN.busy" % (page.evaluate("TWIN.clock") + 20), timeout=120000)
        page.click("#simplay")
        page.wait_for_timeout(500)
        b2 = page.evaluate("JSON.stringify(TWIN.mapVehicles)")
        check("vehicles move when playing", a != b2, None)
        page.click('#simstops button[data-v="customers"]')
        _page.jump(page, "2026-11-02T07:30")
        page.wait_for_timeout(3000)
        info2 = page.evaluate("() => ({v: __GEO.v})")
        check("trucks on the road at 07:30 (customers stop)", len(info2["v"]["tr"]) >= 1, info2)
        page.screenshot(path=str(HERE / ("test-b-%s-customers.png" % PHASE)))
        check("no page error after stub run", not [c for c in OUT["console"] if c.startswith("pageerror")], OUT["console"][-6:])

    elif PHASE == "speed":
        # page-side cost of a 1 h step when the plant answer is a 9-day window: the plant call is answered in the browser from a
        # cached full answer cut to 9 days (an approximation of builder A's window_days, for timing only)
        cache = {}

        def plant(route):
            q = parse_qs(urlparse(route.request.url).query)
            if "window_days" not in q:
                return route.continue_()
            at = "2026-11-02T10:00"  # one 9-day cut served for every hour: timing of the page's own work only
            try:
                if at not in cache:
                    full = route.fetch(url=route.request.url.split("?")[0] + "?db=twin&as_of=" + at, timeout=120000).json()
                    lo = (datetime_from(at) - timedelta(days=9)).isoformat()[:16]
                    d = full["data"]
                    for k in ("events", "shipments", "deliveries"):
                        d[k] = [r for r in d[k] if r["t_event"] >= lo]
                    for k in ("lots", "make_lots"):
                        d[k] = [r for r in d[k] if ((r.get("lot") or {}).get("t_event") or max([e["t_event"] for e in r.get("run_start") or []] or ["9999"])) >= lo]
                    d["tankers"] = {"runs": [r for r in d["tankers"]["runs"] if r["t_event"] >= lo], "pickups": [r for r in d["tankers"]["pickups"] if r["t_event"] >= lo]}
                    cache[at] = json.dumps(full)
                    OUT["plant_cut_bytes"] = len(cache[at])
            except Exception as e:  # noqa: BLE001
                print("plant stub failed", repr(e))
                return route.continue_()
            route.fulfill(status=200, content_type="application/json; charset=utf-8", body=cache[at])
        from datetime import datetime as _dt, timedelta
        datetime_from = _dt.fromisoformat
        stub(page)
        page.route("**/api/plant?*", plant)
        page.add_init_script("""document.addEventListener('DOMContentLoaded', () => new MutationObserver(() => {const s = document.body && document.body.dataset.twinState; window.__steps = window.__steps || [];
          if (s === 'loading') window.__t0 = performance.now(); else if (s === 'ready' && window.__t0) {window.__steps.push(performance.now() - window.__t0); window.__t0 = 0}})
          .observe(document.documentElement, {attributes: true, subtree: true, attributeFilter: ['data-twin-state']}))""")
        page.goto(_page.with_layout(BASE + "?as_of=2026-11-02T05:00"))
        ready(page)
        geo(page)
        page.wait_for_timeout(1500)
        # one 1 h step = one as-of read and redraw, as Play does; first pass warms the per-hour cache (the cut is built in Python), second pass is timed
        hours = ["2026-11-02T%02d:00" % h for h in range(6, 11)]
        passes = []
        for _ in range(2):
            page.evaluate("window.__steps = []")
            for at in hours:
                _page.jump(page, at)
            passes.append(page.evaluate("window.__steps"))
        steps1, steps = passes
        check("a 1 h step (read to drawn) with a 9-day plant answer, cached in the browser", steps and max(steps) < 1000,
              {"ms": [round(x) for x in steps], "first_pass_ms_incl_python_cut": [round(x) for x in steps1]})

    elif PHASE == "trace":
        stub(page)
        page.goto(_page.with_layout(BASE + "?as_of=2026-11-02T06:30&view=farms"))
        ready(page)
        geo(page)
        page.wait_for_timeout(2500)
        page.click("text=Follow a lot")
        page.wait_for_function("TWIN.selected && !TWIN.busy && !/Reading the lot trace/.test(document.getElementById('simrec').innerText)", timeout=90000)
        # The drawer opens with the farm trace off, as on the simulator (S4_TRACE_ON_OPEN is false since 16 November 2026):
        # switch it on as a viewer would, with the drawer's own button "Show where its milk came from".
        page.wait_for_selector("#simtrb", timeout=30000)
        before = page.evaluate("""() => ({pressed: document.getElementById('simtrb').getAttribute('aria-pressed'),
          farms: document.querySelectorAll('.geolb.twfarm.twlit').length})""")
        page.click("#simtrb")
        page.wait_for_function("document.getElementById('simtrb').getAttribute('aria-pressed') === 'true'", timeout=30000)
        page.wait_for_timeout(1500)
        lit = page.evaluate("""() => ({sel: TWIN.selected, farms: document.querySelectorAll('.geolb.twfarm.twlit').length,
          shownFarms: [...document.querySelectorAll('.geolb.twfarm')].filter(e => getComputedStyle(e).display !== 'none' && !e.classList.contains('geooff')).length,
          rounds: [...document.querySelectorAll('.geolb.twround.twlit')].map(e => e.textContent), lit: __GEO.alarm.trace.key.slice(0, 80), rec: document.getElementById("simrec").innerText.slice(0, 200), st: document.getElementById("twin-status").textContent})""")
        lit["before_the_button"] = before
        check("following a lot, then its button 'Show where its milk came from', lights its farms and rounds (amber); none lit before the button",
              before["pressed"] == "false" and before["farms"] == 0 and lit["farms"] > 0 and len(lit["rounds"]) > 0, lit)
        page.screenshot(path=str(HERE / "test-b-trace-follow.png"))
        # #66: a finding after pasteurisation (alarm A, a slicer swab; alarm C, a finished pack) colours no farm, round or road;
        # the followed lot's amber trace is left as it was
        red = page.evaluate("""() => {const roads0 = __GEO.alarm.trace.roads.length;
          TWIN.affectedTrace = {farms: ['F-0101', 'F-0102', 'F-0108'], customers: []}; __SIM.render();
          const t = __GEO.alarm.trace;
          return {hex: t.hex, rounds: t.rounds, roads0: roads0, roads: t.roads.length}}""")
        listed = ["F-0101", "F-0102", "F-0108"]
        check("an alarm colours no farm red: the farms of the affected lots' trace keep their normal colour",
              all(red["hex"].get(f) != "#D13438" for f in listed) and "#D13438" not in red["hex"].values()
              and "#D13438" not in red["rounds"].values() and red["roads"] == red["roads0"], red)
        check("no page error in trace phase", not [c for c in OUT["console"] if c.startswith("pageerror")], OUT["console"][-4:])

    (HERE / ("test-b-%s.json" % PHASE)).write_text(json.dumps(OUT, indent=1), encoding="utf-8")
    print("console:", OUT["console"][:12])
    b.close()
print("%d/%d passed" % (sum(c["pass"] for c in CHECKS), len(CHECKS)))
sys.exit(0 if CHECKS and all(c["pass"] for c in CHECKS) else 1)
