"""Screen lane S3 check of the twin page: the caption line, the words panel, the assumptions tables, the address
parameters at load, the customers' normal day, the deliveries rows and the slider marks after an alarm.

    python -B tests/twin/page/s3_check.py

Like the other page checks: the port from TWIN_TEST_PORT; uses the twin server that answers there (starts one only
when none does, and stops it); starts a plain file server over deck/ on TWIN_TEST_PORT+2 for the simulator's
screenshots. Every expected value is worked out here from the published history opened read-only (or, for the
alarm on a fresh run, from the API), never from the page. Creates one fresh run (name s3-check-...), takes the lab
e-mail of S-26-1159 in on it and confirms one stop decision. Writes s3-check.json and the screenshots
<group>-twin.png / <group>-sim.png under tests/_out/page/s3/. Exit code 0 only when every check passes.
"""
import json
import math
import sqlite3
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _page  # noqa: E402

HERE = _page.OUT / "s3"
HERE.mkdir(parents=True, exist_ok=True)
ROOT = _page.ROOT
BASE = _page.PAGE
SIM = _page.SIMULATOR
LOT = "L263053A"
SAMPLE = "S-26-1159"
RUN_AT = "2026-11-03T15:00"
MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
CHECKS = []
OUT = {"checks": CHECKS, "console": {}}


def check(name, ok, detail=None):
    CHECKS.append({"check": name, "pass": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + ("" if detail is None else " | " + json.dumps(detail, ensure_ascii=False)[:500]),
          flush=True)


def db():
    return sqlite3.connect(_page.HISTORY.resolve().as_uri() + "?mode=ro", uri=True)


def tw_time(s):
    return "%d %s %s" % (int(s[8:10]), MON[int(s[5:7]) - 1], s[11:16])


def fmt(n):
    return "{:,}".format(int(math.floor(n + 0.5)))


def n1(x):
    if x >= 10:
        return fmt(x)
    v = math.floor(x * 10 + 0.5) / 10
    return str(int(v)) if v == int(v) else str(v)


def day_window(at, back):
    last = date.fromisoformat(at[:10])
    return (last - timedelta(days=back)).isoformat(), last.isoformat()


# ---------------------------------------------------------------- expected values from the database
def expected_caption(at):
    """The sentence of the moment from the source tables: pack runs, short cleans, shipments, tanker runs."""
    c = db()
    day, minute = at[:10], int(at[11:13]) * 60 + int(at[14:16])
    runs = c.execute("SELECT t_start,t_end FROM mes_pack_runs WHERE substr(t_start,1,10)=? AND t_recorded_start<=?",
                     (day, at)).fetchall()
    packing = c.execute("SELECT COUNT(*) FROM mes_pack_runs WHERE t_recorded_start<=? AND t_start<=? AND "
                        "(t_end IS NULL OR t_end>? OR t_recorded_end>?)", (at, at, at, at)).fetchone()[0]
    cleaning = c.execute("SELECT COUNT(*) FROM cip_manual_cleans WHERE clean_type='short' AND t_recorded_start<=? AND "
                         "t_start<=? AND (t_end IS NULL OR t_end>? OR t_recorded_end>?)", (at, at, at, at)).fetchone()[0]
    first, last = day_window(at, 3)
    loading = on_road = 0
    for ls, dep, arr in c.execute(
            "SELECT s.t_load_start,COALESCE(s.t_depart,s.t_planned_depart),COALESCE(t.t_arrive,t.t_planned_arrive,"
            "s.t_planned_arrive) FROM tms_shipments s LEFT JOIN tms_stops t ON t.shipment_id=s.shipment_id AND t.stop_no=1 "
            "WHERE substr(COALESCE(s.t_depart,s.t_planned_depart),1,10) BETWEEN ? AND ?", (first, last)):
        if not dep or not arr or arr <= dep:
            continue
        ls = ls if ls and ls <= dep else dep
        loading += ls <= at < dep
        on_road += dep <= at < arr
    # Tankers, as the records know them at the clock (the as-of rule; the trips read obeys it since 16 November):
    # a run's own row is written when the tanker arrives, so a tanker on its round is one with a pickup recorded
    # by the clock and no run row recorded yet; a tanker unloading is one whose arrival is recorded and whose
    # end of unloading is not. A tanker that has left the dairy and has no pickup recorded yet is not known.
    rounds = c.execute(
        "SELECT COUNT(DISTINCT p.run_id) FROM mc_farm_pickups p WHERE p.t_recorded<=? AND substr(p.t_pickup,1,10)>=? "
        "AND NOT EXISTS (SELECT 1 FROM mc_tanker_runs r WHERE r.run_id=p.run_id AND r.t_recorded_start<=?)",
        (at, first, at)).fetchone()[0]
    unloading = c.execute(
        "SELECT COUNT(*) FROM mc_tanker_runs WHERE t_recorded_start<=? AND t_arrive<=? AND "
        "(t_recorded_end IS NULL OR t_recorded_end>?)", (at, at, at)).fetchone()[0]
    c.close()
    done = bool(runs) and all(e and e <= at for _, e in runs)
    second = any(s[11:16] >= "14:30" for s, _ in runs)
    parts = ["%d of 5 lines are packing" % packing if packing else
             "Short cleaning between shifts" if cleaning else
             ("The lines have not started the second shift yet" if minute < 900 and not second
              else "The lines have finished for today") if done else "The lines have not started yet"]
    if loading:
        parts.append("trucks are loading for the morning deliveries" if minute < 720 else
                     "%d truck%s loading" % (loading, "s are" if loading > 1 else " is"))
    elif on_road:
        parts.append("%d truck%s on the road" % (on_road, "s" if on_road > 1 else ""))
    if unloading:
        parts.append("%d milk tankers are unloading" % unloading if unloading > 1 else "a milk tanker is unloading")
    elif rounds:
        parts.append("%d milk tanker%s" % (rounds, "s are on their rounds" if rounds > 1 else " is on its round"))
    text = " · ".join(parts[:3])
    return text[0].upper() + text[1:] + ".", {"packing": packing, "cleaning": cleaning, "loading": loading,
                                              "on_road": on_road, "unloading": unloading, "rounds": rounds}


def expected_normal_day(gln, at):
    """Trucks and pallets a day to one customer over the three whole days before the day of `at`."""
    c = db()
    first, last = day_window(at, 3)
    last = (date.fromisoformat(last) - timedelta(days=1)).isoformat()
    ids = [r[0] for r in c.execute(
        "SELECT s.shipment_id FROM tms_shipments s JOIN tms_stops t ON t.shipment_id=s.shipment_id AND t.stop_no=1 "
        "WHERE t.customer_gln=? AND substr(COALESCE(s.t_depart,s.t_planned_depart),1,10) BETWEEN ? AND ?",
        (gln, first, last))]
    pallets = c.execute("SELECT COUNT(*) FROM wms_pallets WHERE truck_id IN (%s)" % ",".join("?" * len(ids)), ids).fetchone()[0]
    c.close()
    return len(ids) / 3, pallets / 3


def expected_road_days(gln, at):
    c = db()
    first, last = day_window(at, 3)
    spans = sorted((datetime.fromisoformat(a) - datetime.fromisoformat(d)).total_seconds() / 86400 for d, a in c.execute(
        "SELECT COALESCE(s.t_depart,s.t_planned_depart),COALESCE(t.t_arrive,t.t_planned_arrive,s.t_planned_arrive) "
        "FROM tms_shipments s JOIN tms_stops t ON t.shipment_id=s.shipment_id AND t.stop_no=1 WHERE t.customer_gln=? "
        "AND substr(COALESCE(s.t_depart,s.t_planned_depart),1,10) BETWEEN ? AND ?", (gln, first, last)))
    c.close()
    return (int(math.floor(spans[len(spans) // 2] + 0.5)), len(spans)) if spans else None


def expected_deliveries(lot, at):
    c = db()
    done = dict(c.execute("SELECT subject_id,t_event FROM trk_events WHERE event_type='delivered' AND "
                          "subject_type='delivery' AND t_recorded<=?", (at,)).fetchall())
    pallets = dict(c.execute("SELECT truck_id,COUNT(*) FROM wms_pallets WHERE lot_id=? AND t_recorded<=? GROUP BY truck_id",
                             (lot, at)).fetchall())
    rows = {}
    for did, truck, packs, dep in c.execute("SELECT delivery_id,truck_id,packs,t_depart FROM trk_deliveries WHERE "
                                            "lot_id=? AND t_recorded<=?", (lot, at)):
        state = ("delivered " + tw_time(done[did]) if did in done and done[did] <= at
                 else "on the road, despatched " + tw_time(dep))
        n = pallets.get(truck, 0)
        rows[did] = [state, ("%s pallet%s · " % (fmt(n), "" if n == 1 else "s") if n else "") + fmt(packs) + " packs"]
    c.close()
    return rows


STAGE_WORDS = {"screen": "first lab test", "presumptive": "presumptive", "confirmed": "confirmed by the lab"}


def found_words(a):
    """The result in the words of its stage (new layout, decision 5): the germ, where, and the stage; never 'positive'
    alone. Written here from the alarm's own record (species, site, stage, equipment or lot), not taken from the page."""
    ev = a.get("evidence") or {}
    detail = ev.get("detail") or {}
    germ = detail.get("species") or "Listeria"
    if a["kind"] == "product_result":
        where = "in a finished pack of lot " + a["lot_id"]
    else:
        kind, _, no = (a["equipment"] or "").partition("-")
        name = {"SL": "slicer", "GR": "grater"}.get(kind)
        where = "on " + ("%s %d" % (name, int(no)) if name else a["equipment"]) + (" (%s)" % detail["site"] if detail.get("site") else "")
    return "%s detected %s, %s" % (germ, where, STAGE_WORDS[ev["stage"]])


def expected_alarm_caption(run, at):
    """The latest alarm events at `at`, from the API's alarms, scope, cases and decisions of the run."""
    q = "?run=%s&as_of=%s" % (run, at)
    alarms = sorted((a for a in _page.get("/api/alarms" + q)["data"] if a["classification"] == "alarm"),
                    key=lambda a: (a["t_recorded"], a["sample_id"]))
    if not alarms:
        return None, {}
    a = alarms[0]
    counts = _page.get("/api/scope" + q + "&trigger=" + a["sample_id"])["data"]["counts"]
    n = counts["affected"] + counts["uncertain"] + counts["suspect"]
    events = [(a["t_recorded"], 0, "Result recorded: %s (sample %s); calculated scope %d lot%s (%s)" % (
        found_words(a),
        a["sample_id"], n, "" if n == 1 else "s",
        ", ".join("%d %s" % (counts[g], g) for g in ("affected", "uncertain", "suspect") if counts[g])))]
    cases = _page.get("/api/cases" + q)["data"]
    groups = {}
    for case in cases["cases"]:
        groups.update(case["scope"]["groups"])
    holds = {}
    for h in cases["holds"]:
        if groups.get(h["lot_id"], {}).get("g", "clear") != "clear":
            holds[h["t_recorded"][:16]] = holds.get(h["t_recorded"][:16], 0) + 1
    events += [(t, 1, "Own stock held by rule: %d lot%s" % (k, "" if k == 1 else "s")) for t, k in holds.items()]
    decisions = _page.get("/api/decisions" + q)["data"]
    labels = {"confirm-hold": "confirm own-stock hold", "lift-hold": "lift own-stock hold", "block": "block lot",
              "stop": "stop production at", "release": "release lot", "swab": "take new swab on"}
    events += [(d["decided_at"][:16], 2, "Confirmed by a person: %s %s" % (labels[d["action"]], d["target"]))
               for d in decisions]
    events.sort(key=lambda e: (e[0], e[1]))
    latest = max(t for t, _, _ in events if t <= at)
    text = tw_time(latest) + ". " + ". ".join([x for t, _, x in events if t == latest][:2]) + "."
    return text, {"alarm": a["sample_id"], "counts": counts, "hold_minutes": sorted(holds),
                  "decision_minutes": sorted({d["decided_at"][:16] for d in decisions}), "last_event": events[-1][0]}


# ---------------------------------------------------------------- the browser
_page.server_for_this_script()
_page.files_for_this_script(_page.DECK_PORT, ROOT / "deck")       # the frozen simulator, for the screenshots
ERR = []


def new_page(browser):
    page = browser.new_page(viewport={"width": 1600, "height": 1000})
    page.on("pageerror", lambda e: ERR.append("pageerror " + str(e)))
    page.on("console", lambda m: ERR.append(m.text) if m.type == "error" else None)
    return page


def ready(page, map_too=False):
    """Records read; with map_too also the map on. The page gives the map up when its style (an internet address)
    has not come within 5 s: then the page is loaded again, at most four times."""
    for attempt in range(5):
        page.wait_for_function("window.TWIN && TWIN.ready && !TWIN.busy", timeout=180000)
        if not map_too:
            break
        try:
            page.wait_for_function("window.__GEO && (__GEO.on || __GEO.why)", timeout=60000)
        except Exception:
            pass
        if page.evaluate("!!(window.__GEO && __GEO.on)"):
            break
        print("NOTE the map did not start (%s); loading the page again" % page.evaluate("window.__GEO && __GEO.why"), flush=True)
        if attempt == 4:
            raise SystemExit("The map did not start in five loads of the page")
        page.reload()
    page.wait_for_timeout(1200)


def caption(page):
    return page.evaluate("document.getElementById('ct').textContent")


def shot(page, name):
    page.screenshot(path=str(HERE / name))


def sim_shot(browser, query, name, after=None):
    page = browser.new_page(viewport={"width": 1600, "height": 1000})
    try:
        page.goto(SIM + query)
        page.wait_for_function("window.__SIM", timeout=60000)
        page.wait_for_timeout(5000)
        if after:
            page.evaluate(after)
            page.wait_for_timeout(800)
        page.screenshot(path=str(HERE / name))
    finally:
        page.close()


with sync_playwright() as p:
    b = p.chromium.launch(args=_page.CHROMIUM)
    page = new_page(b)

    # 1. Caption line, normal life: five clock times against the source tables
    for at in ("2026-11-02T04:00", "2026-11-02T05:00", "2026-11-02T10:00", "2026-11-02T14:15", "2026-11-02T23:30"):
        page.goto(_page.with_layout(BASE + "?as_of=" + at))
        ready(page)
        want, facts = expected_caption(at)
        got = caption(page)
        check("caption at %s equals the records" % at, got == want, {"page": got, "database": want, "facts": facts})
        if at.endswith("10:00"):
            shot(page, "caption-twin.png")
    check("caption is no longer the fixed sentence", "Synthetic records twin" not in caption(page), caption(page))

    # 2. Words panel
    page.goto(_page.with_layout(BASE + "?as_of=2026-11-02T10:00"))
    ready(page)
    _page._open_more(page, "#simwordb")      # new layout: the button sits in the menu More; today's: in the top row
    visible = page.evaluate("(() => {const r = document.getElementById('simwordb').getBoundingClientRect(); return r.width > 0 && r.height > 0})()")
    check("the Words button is shown (in the menu More on the new layout)", visible)
    _page.more(page, "#simwordb")
    page.wait_for_timeout(400)
    words = page.evaluate("({h: document.querySelector('#simasm h2').textContent, lead: document.querySelector('#simasm .lead').textContent,"
                          " rows: [...document.querySelectorAll('#simasm tr')].slice(1).map(r => [...r.children].map(c => c.textContent))})")
    check("words panel: heading, lead and the simulator's 13 words plus 3 of the twin",
          words["h"] == "Plain words" and words["lead"] == "The dairy terms used on this page." and len(words["rows"]) == 16
          and [r[0] for r in words["rows"]][:13] == ["Tanker", "Silo", "Pasteuriser", "Vat", "Make-lot", "Brine bath", "Ripening room",
                                                    "Slicer", "Case packer", "Palletiser", "Cold store", "Wipe test (swab)",
                                                    "The customer’s door"], [r[0] for r in words["rows"]])
    c = db()
    per_pallet = {r[0] for r in c.execute("SELECT packs_per_case*cases_per_pallet FROM erp_materials WHERE packs_per_case IS NOT NULL")}
    weeks = [(datetime.fromisoformat(a) - datetime.fromisoformat(m)).days / 7 for a, m in c.execute(
        "SELECT r.t_start,l.t_event FROM mes_pack_runs r JOIN trk_links k ON k.to_id=r.lot_id AND k.from_type='make_lot' "
        "JOIN trk_lots l ON l.lot_id=k.from_id AND l.lot_type='make_lot' WHERE r.lot_id=?", (LOT,))]
    c.close()
    text = dict((r[0], r[1]) for r in words["rows"])
    check("words: the pallet size is the records' (packs a case x cases a pallet)",
          len(per_pallet) == 1 and ("One pallet holds %s packs here." % fmt(per_pallet.pop())) in text["Palletiser"], text["Palletiser"])
    check("words: 'about six weeks' agrees with the make-lots of %s" % LOT,
          "about six weeks" in text["Ripening room"] and weeks and all(5.5 <= w <= 6.5 for w in weeks), {"weeks": weeks})
    check("words: nothing of the simulator's prepared alarms", not any(
        w in json.dumps(words).lower() for w in ("alarm a", "alarm c", "recall clock", "notice")))
    shot(page, "words-twin.png")
    page.click("#simasx")

    # 3. Assumptions tables: the page equals the read, the read equals the two files the engine reads
    api = _page.get("/api/assumptions?as_of=2026-11-02T10:00")["data"]
    files = {"backend/twin/twin_assumptions.json": json.loads((ROOT / "backend/twin/twin_assumptions.json").read_text(encoding="utf-8")),
             "deck/sim/assumptions.json": json.loads((ROOT / "deck/sim/assumptions.json").read_text(encoding="utf-8"))}
    def within(raw, entry):
        """raw equals the file's entry, or (a row that shows part of a section) every key it carries does."""
        if isinstance(raw, dict) and isinstance(entry, dict) and set(raw) < set(entry):
            return all(within(v, entry[k]) for k, v in raw.items())
        return raw == entry

    wrong = []
    for row in api["rows"]:
        entry = files[row["source_table"]]
        for part in row["source_record_id"].split("."):
            entry = entry[int(part)] if isinstance(entry, list) else entry[part]
        if not within(row["raw"], entry):
            wrong.append(row["source_record_id"])
    check("assumptions read: every row's value is the keyed entry of its file (%d rows)" % len(api["rows"]),
          api["rows"] and not wrong and not api["gaps"], {"wrong": wrong, "gaps": api["gaps"]})
    engine_source = (ROOT / "backend/twin/twin_engine.py").read_text(encoding="utf-8")
    unused = [r["source_record_id"] for r in api["rows"] if r["group"] != "The customers"
              and ('"%s"' % r["source_record_id"].split(".")[-1]) not in engine_source
              and not any(('"%s"' % k) in engine_source for k in (r["raw"] if isinstance(r["raw"], dict) else {}))]
    check("assumptions read: every listed key is named in the engine", not unused, unused)
    leaked = [w for w in ("deviations", "steps_not_done", "kept_pattern", "false_screen", "2026-10-31", "ended early",
                          "sales_rule", "sell_days", "tanker_ids", "routes", "make_history")
              if w in json.dumps(api)]
    check("assumptions read: neither the planted single events nor unused simulator figures are in the answer",
          not leaked, leaked)
    _page.more(page, "#simasmb")
    page.wait_for_timeout(400)
    panel = page.evaluate("({h: document.querySelector('#simasm h2').textContent, lead: document.querySelector('#simasm .lead').textContent,"
                          " heads: [...document.querySelectorAll('#simasm h3')].map(e => e.textContent),"
                          " cols: [...document.querySelectorAll('#simasm table tr:first-child th')].slice(0, 4).map(e => e.textContent),"
                          " rows: [...document.querySelectorAll('#simasm tr[data-s3-key]')].map(r => [r.getAttribute('data-s3-key'), ...[...r.children].map(c => c.textContent)])})")
    want_rows = [[r["source_record_id"], r["label"], r["value"], r["plain"], r["source"] + (" source page" if r["url"] else "")]
                 for r in api["rows"]]
    check("assumptions panel: heading, lead, columns and the sections of the read",
          panel["h"] == "Assumptions" and panel["lead"].startswith("Every figure here is illustrative")
          and panel["cols"] == ["Figure", "Value", "In plain words", "Source"]
          and panel["heads"][:6] == ["The plant", "Milk collection", "Movement rules", "Laboratory", "Cleaning", "The customers"], panel["heads"])
    check("assumptions panel: its %d rows equal the read's rows" % len(panel["rows"]), panel["rows"] == want_rows,
          [a for a, w in zip(panel["rows"], want_rows) if a != w][:2])
    shown = json.dumps([panel["rows"], panel["heads"]]).lower()
    story = [w for w in ("Fixed by the story", "Two alarms", "recall clock", "The notice", "Sales rule", "After the alarm")
             if w.lower() in shown]
    check("assumptions panel: no section or figure of the simulator's prepared story", not story, story)
    shot(page, "assumptions-twin.png")
    page.click("#simasx")

    # 4. Address parameters at load, 5. deliveries rows: ?lot= at three clock times
    for at in ("2026-11-02T07:30", "2026-11-02T10:00", "2026-11-03T12:00"):
        page.goto(_page.with_layout(BASE + "?as_of=%s&lot=%s" % (at, LOT)))
        ready(page)
        page.wait_for_function("TWIN.selected === '%s' && document.querySelector('#simdel .simdr')" % LOT, timeout=60000)
        page.wait_for_timeout(600)
        got = page.evaluate("Object.fromEntries([...document.querySelectorAll('#simdel .simdr')].map(r => [r.getAttribute('data-s3-delivery'),"
                            " [...r.querySelectorAll('.simdr2 span')].map(s => s.textContent)]))")
        want = expected_deliveries(LOT, at)
        check("deliveries rows of %s at %s equal the records (%d rows)" % (LOT, at, len(want)), got == want and want,
              {"page": got, "database": want})
        if at.endswith("10:00"):
            check("?lot= follows the lot at load", page.evaluate("TWIN.selected") == LOT
                  and LOT in page.evaluate("document.getElementById('simrec').textContent"))
            page.evaluate("document.getElementById('simdel').scrollIntoView({block: 'center'})")
            page.wait_for_timeout(300)
            shot(page, "deliveries-twin.png")
    page.goto(_page.with_layout(BASE + "?as_of=2026-11-01T20:00&lot=" + LOT))
    ready(page)
    page.wait_for_function("TWIN.selected === '%s'" % LOT, timeout=60000)
    page.wait_for_timeout(600)
    check("a lot with no despatch yet keeps 'No despatch visible.'", not expected_deliveries(LOT, "2026-11-01T20:00")
          and page.evaluate("document.getElementById('simdel').textContent") == "No despatch visible.")
    farm = _page.get("/api/farms?as_of=2026-11-02T10:00")["data"][12]["farm_id"]
    page.goto(_page.with_layout(BASE + "?as_of=2026-11-02T10:00&view=farms&info=" + farm))
    ready(page, True)
    page.wait_for_function("window.__MI && __MI.sel()", timeout=60000)
    check("?info=<farm> opens that farm's card at load", page.evaluate("__MI.sel().id") == farm
          and farm in page.evaluate("document.querySelector('.micard').textContent"), farm)
    shot(page, "address-twin.png")

    # 6. Customers' normal day: three days, the first retailer centre and the importer
    customers = _page.get("/api/customers?as_of=2026-11-02T10:00")["data"]
    gln = {c["place_id"]: c["gln"] for c in customers if c.get("place_id")}
    export = next(c["gln"] for c in customers if (c.get("channel") or c.get("kind")) == "export")
    for at in ("2026-10-30T10:00", "2026-11-02T10:00", "2026-11-04T16:00"):
        page.goto(_page.with_layout(BASE + "?as_of=%s&view=customers" % at))
        ready(page, True)
        for place, g in (("dc", gln["dc"]), ("importer", export)):
            page.evaluate("__MI.open('%s')" % place)
            page.wait_for_timeout(700)
            card = page.evaluate("[...document.querySelectorAll('.micard .mil')].map(e => e.textContent)")
            trucks, pallets = expected_normal_day(g, at)
            want = "Normal day: %s truck%s, %s palletscalculated: average of the 3 days before today" % (
                n1(trucks), "" if trucks == 1 else "s", n1(pallets))
            check("normal day of %s at %s equals the records" % (place, at), card and card[0] == want,
                  {"page": card[:1], "database": want})
            if place == "importer":
                days, n = expected_road_days(g, at)
                line = "About %d day%s by roadcalculated from the %d export trip%s read: departure to arrival at the importer" % (
                    days, "" if days == 1 else "s", n, "" if n == 1 else "s")
                check("export card at %s: days by road equal the records" % at, line in card, {"page": card, "database": line})
            elif at.startswith("2026-11-02"):
                shot(page, "normal-day-twin.png")
    shot(page, "normal-day-export-twin.png")

    # 7. No console error in any view
    for view in ("whole", "farms", "cheese", "halls", "cold", "customers"):
        before = len(ERR)
        page.goto(_page.with_layout(BASE + "?as_of=2026-11-02T10:00&view=" + view))
        ready(page)
        page.wait_for_timeout(1500)
        OUT["console"][view] = ERR[before:]
    check("no page error or console error in the six views (and none before)", not ERR, ERR[:6])

    # 8. After an alarm on a fresh run: caption and slider marks, absent before the e-mail, equal to the API after
    t0 = time.time()
    RUN, _ = _page.fresh_run("s3-check", RUN_AT)
    OUT["run"] = {"name": RUN, "created_s": round(time.time() - t0)}
    page.goto(_page.with_layout(BASE + "?run=%s&as_of=%s" % (RUN, RUN_AT)))
    ready(page)
    before = {"caption": caption(page), "marks": page.evaluate("document.querySelectorAll('#simtl .mk').length")}
    check("run before the lab e-mail: a normal caption and no slider mark",
          "Result recorded" not in before["caption"] and "of 5 lines are packing" in before["caption"] and before["marks"] == 0, before)
    _page.post("intake", {"run": RUN, "as_of": RUN_AT, "email": _page.EMAIL % SAMPLE})
    page.goto(_page.with_layout(BASE + "?run=%s&as_of=%s&panel=alarm&asel=%s" % (RUN, RUN_AT, LOT)))
    ready(page)
    page.wait_for_function("TWIN.selected === '%s'" % LOT, timeout=60000)
    check("?asel= on the run follows that lot at load (as a click in the alarm grid does on the twin)",
          LOT in page.evaluate("document.getElementById('simrec').textContent"))
    want, facts = expected_alarm_caption(RUN, RUN_AT)
    check("run after the lab e-mail: the caption is the calculated alarm facts", caption(page) == want and SAMPLE in want
          and "positive" not in caption(page),
          {"page": caption(page), "api": want})
    marks = page.evaluate("[...document.querySelectorAll('#simtl .mk')].map(e => ({cls: e.className, t: +e.getAttribute('data-t'),"
                          " text: e.textContent, hold: e.getAttribute('data-hold'), decision: e.getAttribute('data-decision'), title: e.title}))")
    hold_marks = [m for m in marks if "s3hold" in m["cls"]]
    check("slider: the alarm mark and one hold mark per minute a hold was recorded (%d)" % len(facts["hold_minutes"]),
          sum("red" in m["cls"] for m in marks) == 1 and len(hold_marks) == len(facts["hold_minutes"]) > 0
          and not any("s3dec" in m["cls"] for m in marks), {"marks": marks, "api": facts})
    shot(page, "caption-alarm-twin.png")
    later = "2026-11-03T15:20"
    t0 = time.time()
    _page.post("advance", {"run": RUN, "as_of": later})
    _page.post("actions", {"run": RUN, "as_of": later, "request_id": "s3-" + time.strftime("%m%d%H%M%S"), "action": "stop",
                           "target": "LN-3", "name": "Check script", "role": "quality manager"})
    OUT["run"]["advance_and_decide_s"] = round(time.time() - t0)
    page.goto(_page.with_layout(BASE + "?run=%s&as_of=%s" % (RUN, later)))
    ready(page)
    want, facts = expected_alarm_caption(RUN, later)
    check("run after a confirmed stop: the caption says the decision", caption(page) == want and "stop production at LN-3" in want,
          {"page": caption(page), "api": want})
    marks = page.evaluate("[...document.querySelectorAll('#simtl .mk.s3mk')].map(e => ({cls: e.className, t: +e.getAttribute('data-t'),"
                          " text: e.textContent, title: e.title}))")
    epoch = datetime(2026, 10, 25)
    minutes = lambda s: int((datetime.fromisoformat(s) - epoch).total_seconds() // 60)
    check("slider: one decision mark at the minute the decision was recorded",
          [m["t"] for m in marks if "s3dec" in m["cls"]] == [minutes(t) for t in facts["decision_minutes"]]
          and len(facts["decision_minutes"]) == 1 and any("decision 15:20" in m["text"] for m in marks), {"marks": marks, "api": facts})
    page.evaluate("document.getElementById('simtl').scrollIntoView({block: 'center'})")
    shot(page, "marks-twin.png")
    # three hours after the last alarm event the sentence of the moment returns, with the stopped line
    end = (datetime.fromisoformat(facts["last_event"]) + timedelta(minutes=185)).strftime("%Y-%m-%dT%H:%M")
    t0 = time.time()
    _page.post("advance", {"run": RUN, "as_of": end})
    OUT["run"]["advance_3h_s"] = round(time.time() - t0)
    page.goto(_page.with_layout(BASE + "?run=%s&as_of=%s" % (RUN, end)))
    ready(page)
    plant = _page.get("/api/plant?run=%s&as_of=%s&window_days=9" % (RUN, end))["data"]
    running = {r["run_start"][0]["location_id"] for r in plant["lots"] if r["run_start"] and not r["run_end"]}
    open_lines = running - {"LN-3"}
    want = "Line 3 is stopped by a confirmed decision" + ("; %d of the 4 other lines are packing" % len(open_lines) if open_lines else "")
    check("run three hours later: 'Line 3 is stopped by a confirmed decision' (no open run on LN-3 in the run's records) "
          "and the other lines from the run's records",
          caption(page).split(" · ")[0].rstrip(".") == want and "LN-3" not in running,
          {"page": caption(page), "api": want, "open_lines": sorted(running)})
    shot(page, "caption-stop-twin.png")
    check("no page error or console error on the run", not ERR, ERR[:6])

    # the simulator at comparable moments, for the eye (frozen page, own prepared data)
    for query, name, after in (
            ("?clock=D1T10:00", "caption-sim.png", None),
            ("?clock=D1T10:00", "words-sim.png", "document.getElementById('simwordb').click()"),
            ("?clock=D1T10:00&panel=assumptions", "assumptions-sim.png", None),
            ("?clock=D1T10:00&lot=" + LOT, "deliveries-sim.png", "document.getElementById('simdel').scrollIntoView({block: 'center'})"),
            ("?clock=D1T10:00&view=farms&info=F-0388", "address-sim.png", None),
            ("?clock=D1T10:00&view=customers&info=dc", "normal-day-sim.png", None),
            ("?clock=D2T15:20", "caption-alarm-sim.png", None),
            ("?clock=D2T15:20", "marks-sim.png", "document.getElementById('simtl').scrollIntoView({block: 'center'})")):
        try:
            sim_shot(b, query, name, after)
        except Exception as exc:   # a screenshot for the eye only; the checks above do not depend on it
            print("NOTE simulator screenshot %s not taken: %s" % (name, str(exc)[:200]), flush=True)
    b.close()

(HERE / "s3-check.json").write_text(json.dumps(OUT, indent=1, ensure_ascii=False), encoding="utf-8")
n_ok = sum(c["pass"] for c in CHECKS)
print("%d/%d passed" % (n_ok, len(CHECKS)))
sys.exit(0 if CHECKS and n_ok == len(CHECKS) else 1)
