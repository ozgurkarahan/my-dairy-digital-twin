"""Screen lane S1 (16 November 2026): inside the dairy, on the twin page, against the records.

    python -B tests/twin/page/s1_check.py

Vat run state, packs so far, ripening stock, the pasteuriser's record, line source, the lot grid cell of a lot
being packed (history, three clocks); stopped line, stopped hall outline and held stock on the dairy card (a
fresh run: absent before the lab e-mail and the person's stops, present after). Every number on the page is
compared with the database, read here read-only with its own SQL, and with /api/dairy at the same clock.

Starts the twin server when none answers on TWIN_TEST_PORT, and a plain file server over deck/ on
TWIN_TEST_PORT+2 for the simulator's pictures; stops what it started. Writes s1-check.json and the pictures
(<group>-twin.png, <group>-sim.png) under tests/_out/page/s1/. Exit code 0 only when every check passes.
"""
import json
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _page  # noqa: E402

HERE = _page.OUT / "s1"
HERE.mkdir(parents=True, exist_ok=True)
PAGE = _page.PAGE
SIM = _page.SIMULATOR
CLOCKS = ("2026-10-27T08:50", "2026-11-01T10:00", "2026-11-03T16:10")
OUT = {"checks": [], "console": [], "clocks": {}, "run": {}}
FMT = "%Y-%m-%dT%H:%M"


def check(name, ok, detail=None):
    OUT["checks"].append({"check": name, "pass": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + ("" if detail is None else " | " + json.dumps(detail, ensure_ascii=False)[:500]),
          flush=True)


def mins(a, b):
    return int((datetime.strptime(b, FMT) - datetime.strptime(a, FMT)).total_seconds() // 60)


def fmt(n):
    return format(int(round(n)), ",")


def hm(t):
    return t[11:16]


def from_db(at):
    """What the production records hold at `at`, worked out here (not by the server)."""
    c = sqlite3.connect(_page.HISTORY.resolve().as_uri() + "?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    day = at[:10]
    lines, today = {}, {"A": 0, "B": 0}
    for r in c.execute("SELECT * FROM mes_pack_runs WHERE t_recorded_start<=? AND substr(t_start,1,10)=? ORDER BY t_start",
                       (at, day)):
        ended = r["t_recorded_end"] and r["t_recorded_end"] <= at
        if ended:
            packs, calc = r["packs"], False
        else:
            ran = mins(r["t_start"], at)
            for s in c.execute("SELECT t_start,t_end,t_recorded_end FROM mes_stops WHERE lot_id=? AND t_recorded_start<=?",
                               (r["lot_id"], at)):
                end = s["t_end"] if s["t_recorded_end"] and s["t_recorded_end"] <= at else at
                ran -= max(0, mins(max(s["t_start"], r["t_start"]), min(end, at)))
            packs, calc = r["rate_per_h"] * max(0, ran) // 60, True
        today[r["hall"]] += packs
        stopped = bool(c.execute("SELECT 1 FROM mes_stops WHERE lot_id=? AND t_recorded_start<=? AND "
                                 "(t_recorded_end IS NULL OR t_recorded_end>?)", (r["lot_id"], at, at)).fetchone())
        lines[int(r["line_id"][-1])] = {   # the latest run of the line that day wins
            "lot": r["lot_id"], "running": not ended, "stopped": stopped, "packs": packs, "calc": calc,
            "rate": r["rate_per_h"],
            "make_lots": [x[0] for x in c.execute(
                "SELECT input_lot_id FROM mes_consumption WHERE lot_id=? AND input_type='make_lot' AND t_recorded<=? "
                "ORDER BY input_lot_id", (r["lot_id"], at))],
            "offcuts": [x[0] for x in c.execute(
                "SELECT source_lot_id FROM forms_offcut_sheets WHERE grated_lot_id=? AND t_recorded<=? "
                "ORDER BY source_lot_id", (r["lot_id"], at))]}
    vats = {}
    for m in c.execute("SELECT * FROM mes_make_orders WHERE t_recorded_start<=? AND "
                       "(t_recorded_end IS NULL OR t_recorded_end>?) ORDER BY t_start", (at, at)):
        p = c.execute("SELECT litres,t_recorded_end FROM mes_pasteurisation WHERE make_lot_id=? AND t_recorded_start<=?",
                      (m["make_lot_id"], at)).fetchone()
        filled = p and p["t_recorded_end"] and p["t_recorded_end"] <= at
        vats[int(m["vat_id"][-1])] = {"lot": m["make_lot_id"], "t_start": m["t_start"],
                                      "litres": p["litres"] if filled else None, "filling": bool(p) and not filled}
    n_vats = c.execute("SELECT COUNT(DISTINCT vat_id) FROM mes_make_orders WHERE t_recorded_start<=?", (at,)).fetchone()[0]
    rip = c.execute("SELECT COALESCE(SUM(kg),0),COUNT(*) FROM mes_make_orders WHERE t_recorded_end<=? AND make_lot_id "
                    "NOT IN (SELECT input_lot_id FROM mes_consumption WHERE t_recorded<=?)", (at, at)).fetchone()
    past = c.execute("SELECT * FROM mes_pasteurisation WHERE t_recorded_start<=? ORDER BY t_start DESC,record_id DESC "
                     "LIMIT 1", (at,)).fetchone()
    past = dict(past)
    past["done"] = bool(past["t_recorded_end"] and past["t_recorded_end"] <= at)
    units = c.execute("SELECT COUNT(DISTINCT pasteuriser_id) FROM mes_pasteurisation WHERE t_recorded_start<=?",
                      (at,)).fetchone()[0]
    c.close()
    return {"lines": lines, "today": today, "vats": vats, "n_vats": n_vats, "ripening_kg": rip[0],
            "ripening_lots": rip[1], "past": past, "units": units}


READ = """() => {const k = (key) => {const e = document.querySelector('[data-k="' + key + '"]'); if (!e) return null;
    const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    return {text: e.textContent, calc: e.classList.contains('s1calc'),
            mark: e.classList.contains('s1calc') ? getComputedStyle(e, '::after').content : '',
            shown: r.width > 0 && r.height > 0 && s.visibility !== 'hidden'}};
  const o = {lines: {}, vats: {}, level: document.querySelector('#simstage .simL3,.simL3') ? 3 : document.querySelector('.simL2') ? 2 : 1};
  for (let n = 1; n <= 5; n++) {const b = document.getElementById('simb' + n), g = document.getElementById('simpb' + n);
    o.lines[n] = {lot: k('lot' + n), packs: k('lp' + n), rate: k('lr' + n), source: k('su' + n), chip: k('ls' + n), note: k('nt' + n),
      state: b.getAttribute('data-state'), band: b.getAttribute('stroke'), gauge: +g.getAttribute('height'),
      bar: getComputedStyle(document.getElementById('simlbi' + n).parentNode).display}}
  document.querySelectorAll('[data-k^="vt"]').forEach(e => {const n = +e.getAttribute('data-k').slice(2), f = document.getElementById('simvf' + n);
    o.vats[n] = {label: k('vt' + n), bar: +f.getAttribute('width'), barShown: getComputedStyle(f).display !== 'none'}});
  o.flows = [...document.querySelectorAll('.simfl.on')].map(e => e.getAttribute('data-g')).filter(g => g === 'milk' || /^v\\d+$/.test(g)).sort();
  o.hpA = k('hpA'); o.hpB = k('hpB'); o.packed = k('packed'); o.rip = k('rip');
  o.ripLabel = (document.querySelector('[data-k="rip"]') || {parentNode: {parentNode: {}}}).parentNode.parentNode.textContent;
  o.bp = [...document.querySelectorAll('#simgrid .simgc.bp')].map(e => e.getAttribute('title')).sort();
  o.halls = {}; ['A', 'B'].forEach(h => {const r = document.getElementById('simh' + h); o.halls[h] = {stroke: r.getAttribute('stroke'), width: +r.getAttribute('stroke-width')}});
  const b = document.querySelector('.csbadge[data-cs=PAST]'); o.badge = !!b && getComputedStyle(b).display !== 'none';
  o.amber = (document.querySelector('.geodairy .geoam') || {}).textContent || '';
  o.flip = !!document.querySelector('.geodairy.miflip');
  return o}"""


def settle(page, ms=1500):
    page.wait_for_function("window.TWIN && TWIN.ready && !TWIN.busy", timeout=180000)
    page.wait_for_timeout(ms)


def open_at(page, query):
    page.goto(_page.drawn(PAGE + "?" + query))
    settle(page, 2500)


def story_minute(at):
    return mins("2026-10-25T00:00", at)


def history(page, shots):
    for i, at in enumerate(CLOCKS):
        db = from_db(at)
        api = _page.get("/api/dairy?as_of=%s&days=2" % at)["data"]
        open_at(page, "as_of=%s&view=halls" % at)
        halls = page.evaluate(READ)
        page.evaluate("__SIM.goPre('cheese', true)")
        page.wait_for_timeout(1500)
        cheese = page.evaluate(READ)
        OUT["clocks"][at] = {"db": {k: v for k, v in db.items() if k != "past"}, "halls": halls, "cheese": cheese}
        tag = "at %s: " % at[5:].replace("T", " ")
        running = {n: l for n, l in db["lines"].items() if l["running"]}

        # ---- packs so far (calculated), rate, pallet gauge, hall and dairy totals
        got = {n: halls["lines"][str(n)]["packs"]["text"] for n in db["lines"]}
        want = {n: fmt(l["packs"]) for n, l in db["lines"].items()}
        check(tag + "packs on each line label = the records (rate x minutes run less stops; the count once ended)",
              got == want and all(halls["lines"][str(n)]["packs"]["shown"] for n in db["lines"]), {"page": got, "db": want})
        apiq = {int(r["line_id"][-1]): r["packs_so_far"] for r in api["pack_runs"] if r["t_start"][:10] == at[:10]}
        check(tag + "/api/dairy packs_so_far = the same figures, calculated for a running lot and recorded for an ended one",
              all(apiq[n]["qty"] == l["packs"] and apiq[n]["basis"] == ("calculated" if l["calc"] else "recorded")
                  for n, l in db["lines"].items()), {n: apiq[n]["qty"] for n in apiq})
        check(tag + "a running line's packs are marked calculated on the page, an ended line's are not; no progress bar while running",
              all(halls["lines"][str(n)]["packs"]["calc"] == l["calc"] and
                  (not l["calc"] or ("calculated" in halls["lines"][str(n)]["packs"]["mark"] and halls["lines"][str(n)]["bar"] == "none"))
                  for n, l in db["lines"].items()),
              {n: [halls["lines"][str(n)]["packs"]["mark"], halls["lines"][str(n)]["bar"]] for n in db["lines"]})
        got = {n: halls["lines"][str(n)]["rate"]["text"] for n in db["lines"]}
        want = {n: fmt(l["rate"] if l["running"] and not l["stopped"] else 0) for n, l in db["lines"].items()}
        check(tag + "line rate (packs an hour) = mes_pack_runs.rate_per_h while the line runs", got == want, {"page": got, "db": want})
        got = {n: halls["lines"][str(n)]["gauge"] for n in running}
        want = {n: 260 * (l["packs"] % 1200) / 1200 for n, l in running.items()}
        check(tag + "pallet gauge beside each running line = packs so far modulo 1,200",
              bool(running) and all(abs(got[n] - want[n]) <= 0.051 for n in running),
              {"page": got, "db": {n: round(v, 2) for n, v in want.items()}})
        got = [halls["hpA"]["text"], halls["hpB"]["text"], halls["packed"]["text"]]
        want = [fmt(db["today"]["A"]), fmt(db["today"]["B"]), fmt(db["today"]["A"] + db["today"]["B"])]
        check(tag + "hall A, hall B and the dairy's packs today = the records, marked calculated",
              got == want and halls["hpA"]["calc"] and halls["hpB"]["calc"] and halls["packed"]["calc"] and
              api["packs_today"]["qty"] == db["today"]["A"] + db["today"]["B"] and api["packs_today"]["basis"] == "calculated",
              {"page": got, "db": want, "api": api["packs_today"]["qty"]})

        # ---- line source
        ok, seen = True, {}
        for n, l in db["lines"].items():
            text = halls["lines"][str(n)]["source"]["text"]
            seen[n] = text
            if n == 5:
                ok &= text.startswith("grater · offcuts of ") and (all(x in text for x in l["offcuts"]) if l["offcuts"]
                                                                      else "lines 3 and 4" in text)
            else:
                ok &= text.startswith("slicer %d · cheese from make-lots " % n) and bool(l["make_lots"]) and \
                    all(m in text for m in l["make_lots"]) and text.count("M2") == len(l["make_lots"])
        check(tag + "line source = slicer and the make-lots scanned in (mes_consumption); line 5 = the grater and its offcut lines or lots",
              ok, seen)

        # ---- vats
        check(tag + "the drawing has as many vats as the records (mes_make_orders.vat_id)",
              len(cheese["vats"]) == db["n_vats"] == len(api["vats"]), [len(cheese["vats"]), db["n_vats"]])
        want, got = {}, {}
        for n in range(1, db["n_vats"] + 1):
            v = db["vats"].get(n)
            want[n] = "idle" if not v else "%s · since %s%s" % (
                v["lot"], hm(v["t_start"]), " · %s L" % fmt(v["litres"]) if v["litres"] is not None else "")
            got[n] = cheese["vats"][str(n)]["label"]["text"]
        check(tag + "vat labels = the make-lot running in each vat and since when (litres once recorded), else idle",
              got == want and all(cheese["vats"][str(n)]["label"]["shown"] for n in want), {"page": got, "db": want})
        usual = api["make_usual"]["minutes"]
        want = {n: round(280 * min(1, mins(v["t_start"], at) / usual), 1) for n, v in db["vats"].items()}
        got = {n: round(cheese["vats"][str(n)]["bar"], 1) for n in db["vats"]}
        idle = [n for n in range(1, db["n_vats"] + 1) if n not in db["vats"]]
        check(tag + "vat fill bars: time since the recorded start over the usual %s min (calculated), shown; empty on idle vats" % usual,
              got == want and bool(want) and all(cheese["vats"][str(n)]["barShown"] for n in want) and
              all(cheese["vats"][str(n)]["bar"] == 0 for n in idle), {"page": got, "db": want})
        want = sorted(["v%d" % n for n, v in db["vats"].items() if v["filling"]] +
                      (["milk"] if any(v["filling"] for v in db["vats"].values()) else []))
        check(tag + "milk flows lit = the vats whose milk is going in at this minute (pasteurisation started, end not recorded)",
              cheese["flows"] == want, {"page": cheese["flows"], "db": want})

        # ---- ripening
        check(tag + "ripening label = cheese made and not yet sliced, in tonnes, marked calculated; the six-weeks line is there",
              cheese["rip"]["text"] == fmt(db["ripening_kg"] / 1000) and cheese["rip"]["calc"] and cheese["rip"]["shown"] and
              "t of cheese ripening" in cheese["ripLabel"] and "made about six weeks ago" in cheese["ripLabel"] and
              api["ripening"]["kg"] == db["ripening_kg"] and api["ripening"]["basis"] == "calculated",
              {"page": cheese["ripLabel"], "db_kg": db["ripening_kg"], "db_make_lots": db["ripening_lots"]})

        # ---- pasteuriser record
        p = db["past"]
        opened = page.evaluate("window.__CS ? __CS.open('PAST') : false")
        page.wait_for_timeout(600)
        card = page.evaluate("""() => {const c = document.querySelector('.cscard'); return {
          shown: !!c && getComputedStyle(c).display !== 'none', text: c ? c.innerText : '',
          strip: c ? c.querySelectorAll('svg.csstrip polyline').length : 0,
          points: c && c.querySelector('svg.csstrip polyline') ? c.querySelector('svg.csstrip polyline').getAttribute('points').split(' ').length : 0,
          limit: c && c.querySelector('svg.csstrip text') ? c.querySelector('svg.csstrip text').textContent : ''}}""")
        want = ["Pasteuriser %s of %d · make-lot %s" % (p["pasteuriser_id"][-1], db["units"], p["make_lot_id"]),
                "vat %s" % p["vat_id"][-1], "72 °C limit"]
        if p["done"]:
            want += ["to %s" % hm(p["t_end"]), "%s L" % fmt(p["litres"]),
                     "Heated %.1f to %.1f °C for %d s, limit %g °C for %g s" % (
                         p["temp_min_c"], p["temp_max_c"], p["hold_s"], p["temp_limit_c"], p["hold_limit_s"]),
                     "No diversion, passed" if p["flow_diversions"] == 0 and p["result"] == "passed" else "diversion",
                     "recorded by the %s; the trace is drawn from the lowest and highest temperature only" % p["checked_by_role"]]
        else:
            want += ["heating now", "Heating to at least %g °C for %g s" % (p["temp_limit_c"], p["hold_limit_s"])]
        text = card["text"] + " " + card["limit"]
        check(tag + "pasteuriser: chart badge shown; its card = the latest mes_pasteurisation row (%s)" %
              ("heated" if p["done"] else "heating now"),
              cheese["badge"] and opened and card["shown"] and card["strip"] == 1 and
              card["points"] == (11 if p["done"] else 2) and all(w in text for w in want) and hm(p["t_start"]) in text,
              {"card": card["text"], "missing": [w for w in want if w not in text]})
        if i == 1:
            page.screenshot(path=str(HERE / "Pasteuriser record-twin.png"))
        page.evaluate("__CS.close()")
        if i == 1:
            shots(page, at)
            open_at(page, "as_of=%s&view=halls" % at)
        # ---- lot grid (the grid is in the drawer: follow a running lot, as a click on its cell does)
        first = sorted(l["lot"] for l in running.values())[0]
        page.evaluate("""(lot) => {const c = document.querySelector('#simgrid .simgc[title="' + lot + '"]'); if (c) c.click()}""", first)
        page.wait_for_function("(lot) => TWIN.selected === lot", arg=first, timeout=120000)
        settle(page, 2500)
        grid = page.evaluate(READ)["bp"]
        check(tag + "lot grid: the cells 'being packed' are the lots running in the records",
              grid == sorted(l["lot"] for l in running.values()) and len(grid) > 0, grid)
        if i == 1:
            page.screenshot(path=str(HERE / "Lot grid being packed-twin.png"))


def pictures(page, at):
    """The twin's pictures at one clock (the simulator's are taken at the end)."""
    page.evaluate("__SIM.goPre('cheese', true)")
    page.wait_for_timeout(1200)
    page.screenshot(path=str(HERE / "Vat run state-twin.png"))
    page.screenshot(path=str(HERE / "Ripening stock-twin.png"))
    page.evaluate("__SIM.goPre('halls', true)")
    page.wait_for_timeout(1200)
    page.screenshot(path=str(HERE / "Packs so far-twin.png"))
    open_at(page, "as_of=%s&view=halls&cam=8600,2350,0.45" % at)
    close = page.evaluate(READ)
    seen = [n for n in (1, 2, 3, 4, 5) if close["lines"][str(n)]["rate"]["shown"] and close["lines"][str(n)]["source"]["shown"]]
    check("close-up of the lines: the rate and source lines are on screen", len(seen) >= 1, {"lines": seen, "level": close["level"]})
    page.screenshot(path=str(HERE / "Line source-twin.png"))


def simulator(page):
    for name, query in (("Vat run state", "view=cheese&clock=D0T10:00"), ("Ripening stock", "view=cheese&clock=D0T10:00"),
                        ("Packs so far", "view=halls&clock=D0T10:00"), ("Pasteuriser record", "view=cheese&clock=D0T10:00&sheet=PAST"),
                        ("Line source", "view=halls&clock=D0T10:00&cam=8600,2350,0.45"),
                        ("Lot grid being packed", "view=halls&clock=D0T10:00&lot=L263051A"),
                        ("Stopped line", "view=halls&clock=D2T16:00&alarm=A"), ("Stopped hall outline", "view=halls&clock=D2T16:00&alarm=A"),
                        ("Held stock on dairy card", "view=whole&clock=D2T16:00&alarm=A&lot=L263073A"),
                        ("Dairy card side", "view=whole&clock=D0T10:00")):
        page.goto(SIM + "?" + query)
        page.wait_for_timeout(5000)
        page.screenshot(path=str(HERE / (name + "-sim.png")))


def run_part(page):
    name = "s1-%s" % time.strftime("%m%d-%H%M%S")
    t0, t1, t2, t3, t4 = ("2026-11-03T14:50", "2026-11-03T15:00", "2026-11-03T15:10", "2026-11-03T15:20", "2026-11-03T15:30")
    _page.post("runs", {"run": name, "as_of": t0})
    OUT["run"]["name"] = name
    q = "run=%s&as_of=%%s&view=%%s" % name

    def at(clock, view="halls"):
        open_at(page, q % (clock, view))
        return page.evaluate(READ)

    def follow(lot):
        ok = page.evaluate("""(lot) => {const c = document.querySelector('#simgrid .simgc[title="' + lot + '"]'); if (!c) return false; c.click(); return true}""", lot)
        if ok:
            page.wait_for_function("(lot) => TWIN.selected === lot", arg=lot, timeout=120000)
        settle(page, 2500)
        return ok, page.evaluate(READ)

    def halted(o):
        return sorted(int(n) for n, l in o["lines"].items() if l["state"] == "halted")

    def red(o):
        return sorted(h for h, r in o["halls"].items() if r["stroke"] == "#D13438" and r["width"] == 24)

    before = at(t0)
    check("run, before the lab e-mail: no line stopped, no hall outlined red", halted(before) == [] and red(before) == [],
          {"halted": halted(before), "halls": before["halls"]})
    _page.post("advance", {"run": name, "as_of": t1})
    _page.post("intake", {"run": name, "as_of": t1, "email": _page.EMAIL % "S-26-1159"})
    _page.post("advance", {"run": name, "as_of": t2})
    holds = _page.get("/api/cases?run=%s&as_of=%s" % (name, t2))["data"]["holds"]
    held = sorted(holds, key=lambda h: -h["packs"])[0] if holds else None
    check("run, after the lab e-mail: the engine has placed own-stock holds", bool(held), holds[:3])
    if held:
        lot = held["lot_id"]
        cold = _page.get("/api/cold-store?run=%s&as_of=%s&lot=%s" % (name, t2, lot))["data"]
        want = cold["stock_by_type"].get("quality hold", 0)
        o = at(t2, "whole")
        ok, o = follow(lot)
        page.screenshot(path=str(HERE / "Held stock on dairy card-twin.png"))
        check("held stock on the dairy card: '%s held in our cold store' for %s = /api/cold-store quality hold" % (fmt(want), lot),
              ok and want > 0 and ("%s held in our cold store" % fmt(want)) in o["amber"] and
              ("%s in our cold store" % fmt(2 * want)) not in o["amber"], {"amber": o["amber"], "api": cold["stock_by_type"]})
        # the same lot before the e-mail was taken in: read from the history at 14:50 (no hold there)
        open_at(page, "as_of=%s&view=whole" % t0)
        ok0, o0 = follow(lot)
        check("the same lot with no alarm (history, 14:50): on the dairy card, in our cold store, not held",
              ok0 and "held" not in o0["amber"] and "in our cold store" in o0["amber"], o0["amber"])
    o = at(t2)
    check("run, alarm but no stop decided yet: no line stopped", halted(o) == [] and red(o) == [], halted(o))

    def decide(target, clock):
        return _page.post("actions", {"run": name, "as_of": clock, "request_id": "s1-%s-%s" % (target, time.strftime("%H%M%S")),
                                      "action": "stop", "target": target, "name": "Synthetic Person", "role": "shift lead"})

    decide("LN-3", t2)
    _page.post("advance", {"run": name, "as_of": t3})
    o = at(t3)
    events = [e for e in _page.get("/api/plant?run=%s&as_of=%s&window_days=9" % (name, t3))["data"]["events"]
              if e["event_type"] == "production_hold"]
    l3 = o["lines"]["3"]
    page.screenshot(path=str(HERE / "Stopped line-twin.png"))
    check("stopped line: after a person's stop of LN-3 (mes_production_holds), line 3 is red, chip and note 'stopped by the alarm'",
          [e["location_id"] for e in events] == ["LN-3"] and halted(o) == [3] and l3["chip"]["text"] == "stopped by the alarm" and
          l3["note"]["text"] == "stopped by the alarm" and l3["note"]["shown"] and l3["band"] == "#D13438",
          {"events": [[e["location_id"], e["t_event"], e["source_table"]] for e in events], "halted": halted(o),
           "chip": l3["chip"]["text"], "note": l3["note"]})
    check("one stopped line of three does not outline the hall red", red(o) == [], o["halls"])
    decide("HALL-B", t3)
    _page.post("advance", {"run": name, "as_of": t4})
    o = at(t4)
    events = [e for e in _page.get("/api/plant?run=%s&as_of=%s&window_days=9" % (name, t4))["data"]["events"]
              if e["event_type"] == "production_hold"]
    page.screenshot(path=str(HERE / "Stopped hall outline-twin.png"))
    check("stopped hall outline: after a person's stop of HALL-B, hall B is outlined red, its three lines are stopped, hall A is not",
          sorted(e["location_id"] for e in events) == ["HALL-B", "LN-3"] and red(o) == ["B"] and halted(o) == [3, 4, 5] and
          o["halls"]["A"]["stroke"] == "#9CC4F0",
          {"events": [e["location_id"] for e in events], "halls": o["halls"], "halted": halted(o)})


def side(page):
    """The dairy card's side: upper right; upper left when the right has no room (the map panned so the dairy is at the right edge)."""
    seen = {}
    for view in ("farms", "customers", "cold", "whole"):
        open_at(page, "as_of=2026-11-01T10:00&view=%s" % view)
        det = page.evaluate("""() => {const g = document.getElementById('geomap'); return !!g && g.classList.contains('geodet') && !g.classList.contains('geofst')}""")
        seen[view] = det
        if det:
            break
    page.screenshot(path=str(HERE / "Dairy card side-twin.png"))
    a = page.evaluate(READ)["flip"]
    moved = page.evaluate("""() => {const m = window.__GEO && __GEO.map; if (!m) return false;
      const d = GEO.places.find(p => p.type === 'dairy'), q = m.project([d.lon, d.lat]), w = m.getCanvas().getBoundingClientRect().width;
      m.panBy([q.x - (w - 90), 0], {animate: false}); return true}""")
    page.wait_for_timeout(3000)
    b = page.evaluate(READ)["flip"]
    page.screenshot(path=str(HERE / "Dairy card side-twin-right-edge.png"))
    check("dairy card side: upper right with room, flips to the upper left when the dairy is at the right edge of the map",
          moved and not a and b, {"with_room": a, "at_right_edge": b, "detail_views": seen})


def views(page):
    for v in ("whole", "farms", "cheese", "halls", "cold", "customers"):
        open_at(page, "as_of=2026-11-01T10:00&view=%s" % v)
    check("no page error or console error in any view and at any clock of this check", not OUT["console"], OUT["console"][:8])


_page.server_for_this_script()
_page.files_for_this_script(_page.DECK_PORT, _page.ROOT / "deck")
PARTS = sys.argv[1:] or ["history", "run", "side", "sim", "views"]
with sync_playwright() as pw:
    browser = pw.chromium.launch(args=_page.CHROMIUM)
    page = browser.new_page(viewport={"width": 1600, "height": 1000})
    page.on("pageerror", lambda e: OUT["console"].append("pageerror " + str(e)))
    page.on("console", lambda m: OUT["console"].append(m.text) if m.type == "error" else None)
    if "history" in PARTS:
        history(page, pictures)
    if "run" in PARTS:
        run_part(page)
    if "side" in PARTS:
        side(page)
    if "views" in PARTS:
        views(page)
    if "sim" in PARTS:
        simulator(browser.new_page(viewport={"width": 1600, "height": 1000}))
    browser.close()

(HERE / "s1-check.json").write_text(json.dumps(OUT, indent=1, ensure_ascii=False), encoding="utf-8")
passed = sum(c["pass"] for c in OUT["checks"])
print("%d/%d passed" % (passed, len(OUT["checks"])))
sys.exit(0 if OUT["checks"] and passed == len(OUT["checks"]) else 1)
