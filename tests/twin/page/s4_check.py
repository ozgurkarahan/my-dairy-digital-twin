"""Lane S4: the follow-a-lot drawer of the twin page, checked against the database.

    python -B tests/twin/page/s4_check.py          (port from TWIN_TEST_PORT)

For five lots of different days and lines, at two clocks each (one while the lot is partly in our
cold store, one after its last delivery), every number the drawer shows is compared with the
source tables of the history, read here with SQL (read only), never with the page itself:
packs made, in our cold store, on our trucks, delivered per customer, pallets, the record lines,
the make-lots, silo lots, tanker loads and farms, the hour-by-hour chart and the customers' cards.
The parts must add up to the packs made. Then: a running lot, the grated lots, the farm trace
button, the default lot, the chart click, and no console error in the six views.

Starts the twin server when none answers on the port, and a plain file server over deck/ on
port+2 for the simulator screenshots; stops what it started. Reads only.
Writes s4-check.json and the screenshots under tests/_out/page/s4/. Exit code 0 only when every check passes.
"""
import datetime
import json
import re
import sqlite3
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _page  # noqa: E402

HERE = _page.OUT / "s4"
HERE.mkdir(parents=True, exist_ok=True)
OUT = {"console": [], "checks": [], "lots": {}}
MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
# lot, a clock while it is partly in our cold store, a clock after its last delivery
LOTS = [("L263003A", "2026-10-28T06:30", "2026-10-31T09:00"),   # 27 Oct, line 3, five deliveries
        ("L263014B", "2026-10-29T06:30", "2026-11-01T09:00"),   # 28 Oct, line 4, shift B
        ("L263025A", "2026-10-30T06:00", "2026-10-30T09:00"),   # 29 Oct, line 5, grated
        ("L263042B", "2026-11-01T06:30", "2026-11-04T09:00"),   # 31 Oct, line 2, five deliveries
        ("L263051A", "2026-11-02T06:30", "2026-11-05T09:00")]   # 1 Nov, line 1
VIEWS = ["whole", "farms", "cheese", "halls", "cold", "customers"]
# which map card is which customer: the delivery addresses' master data (not a record), by the customer's name
PLACE = {c["name"]: c["place_id"] for c in json.loads((_page.ROOT / "backend" / "twin" / "twin_assumptions.json").read_text(encoding="utf-8"))["customers"]}


def check(name, ok, detail=None):
    OUT["checks"].append({"check": name, "pass": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + ("" if ok or detail is None else " | " + json.dumps(detail, ensure_ascii=False)[:900]),
          flush=True)


def num(s):
    d = re.sub(r"[^\d]", "", s or "")
    return int(d) if d else None


def day(iso):
    return "%d %s" % (int(iso[8:10]), MON[int(iso[5:7]) - 1])


def when(iso):
    return "%s %s" % (day(iso), iso[11:16])


def expected(con, lot, at):
    """What the source tables say about one lot, knowing only what was recorded at or before `at`."""
    q = lambda sql, *a: con.execute(sql, a).fetchall()
    run = q("select line_id,hall,slicer_id,t_start,t_end,packs,t_recorded_end from mes_pack_runs where lot_id=? and t_recorded_start<=?", lot, at)[0]
    ended = bool(run[6] and run[6] <= at)
    hu = q("select pallet_id,packs,customer_gln from wms_handling_units where lot_id=? and t_recorded<=?", lot, at)
    loaded = dict(q("select pallet_id,truck_id from wms_pallets where lot_id=? and t_recorded<=?", lot, at))
    held = sum(r[0] or 0 for r in q("select packs from erp_stock_status where lot_id=? and t_recorded<=?", lot, at))
    lines = q("""select d.truck_id,d.customer_gln,l.packs,d.t_goods_issue,
                 case when d.t_recorded_delivered<=? then d.t_delivered end
                 from erp_delivery_lines l join erp_deliveries d using(delivery_id) where l.lot_id=? and l.t_recorded<=?""", at, lot, at)
    per_truck = {}
    for t in loaded.values():
        per_truck[t] = per_truck.get(t, 0) + 1
    delivered, del_pal = {}, {}
    for truck, gln, packs, _, t_del in lines:
        if t_del:
            delivered[gln] = delivered.get(gln, 0) + packs
            del_pal[gln] = del_pal.get(gln, 0) + per_truck.get(truck, 0)
    grated = run[0] == "LN-5"
    off = sorted(r[0] for r in q("select source_lot_id from forms_offcut_sheets where grated_lot_id=? and t_recorded<=?", lot, at))
    packs_of = off if grated else [lot]
    mk = sorted({r[0] for p in packs_of for r in q("select input_lot_id from mes_consumption where lot_id=? and t_recorded<=?", p, at)})
    makes = {m: q("select vat_id,kg,t_start from mes_make_orders where make_lot_id=? and t_recorded_end<=?", m, at) for m in mk}
    silos = sorted({r[0] for m in mk for r in q("select silo_lot_id from mes_silo_draws where make_lot_id=? and t_recorded<=?", m, at)})
    runs = sorted({r[0] for s in silos for r in q("select run_id from mc_silo_receipts where silo_lot_id=? and t_recorded<=?", s, at)})
    tk = {r: (q("select litres,route from mc_tanker_runs where run_id=?", r)[0],
              sorted(x[0] for x in q("select farm_id from mc_farm_pickups where run_id=? and t_recorded<=?", r, at))) for r in runs}
    farms = sorted({f for r in runs for f in tk[r][1]})
    names = dict(q("select customer_gln,name from erp_customers"))
    return {"line": run[0], "hall": run[1], "slicer": run[2], "t_start": run[3], "t_end": run[4] if ended else None,
            "made": run[5] if ended else None, "pallets": len(hu),
            "cold": sum(p[1] for p in hu if p[0] not in loaded) - held, "cold_pal": sum(1 for p in hu if p[0] not in loaded), "held": held,
            "road": sum(l[2] for l in lines if not l[4]), "road_pal": sum(per_truck.get(l[0], 0) for l in lines if not l[4]),
            "delivered": delivered, "del_pal": del_pal, "lines": len(lines), "off": off, "grated": grated,
            "make_lots": mk, "makes": makes, "silos": silos, "tankers": tk, "farms": farms, "names": names}


def at_hour(con, lot, at):
    """cold, road, delivered in total at one clock, from the source tables (for one sample of the chart)."""
    e = expected(con, lot, at)
    return {"cold": e["cold"], "held": e["held"], "road": e["road"], "delivered": sum(e["delivered"].values())}


READ = """() => {const q = s => document.querySelector(s), t = s => {const e = q(s); return e ? e.innerText.trim() : null};
  const shown = e => {const s = getComputedStyle(e); return s.display !== 'none' && s.visibility !== 'hidden'};
  const s4 = TWIN.s4, ch = s4.chart;
  return {lot: t('#simrec .simlotid'), prod: t('#s4prod'), line: t('#s4line'), pack: t('#s4pack'), qty: t('#s4qty'), mach: t('#s4mach'),
    make: t('#s4make'), off: t('#s4off'), sum: t('#s4sum'), sumBad: !!q('#s4sum.bad'),
    rows: [...document.querySelectorAll('#simlc .simlr[data-s4]')].map(r => ({k: r.dataset.s4, v: r.querySelector('.v').textContent,
      p: r.querySelector('.p').textContent, l: r.querySelector('.l').innerText})),
    bar: [...document.querySelectorAll('#simbc i')].map(i => ({w: parseFloat(i.style.width), t: i.title})),
    mk: [...document.querySelectorAll('#simfarm [data-s4mk]')].map(e => ({id: e.dataset.s4mk, text: e.innerText})),
    silo: [...document.querySelectorAll('#simfarm [data-s4silo]')].map(e => ({id: e.dataset.s4silo, text: e.firstChild.innerText})),
    tk: [...document.querySelectorAll('#simfarm [data-s4tk]')].map(e => ({id: e.dataset.s4tk, text: e.innerText})),
    farms: t('#s4farms'), farmNote: t('#simfarm .sub'), trace: t('#simtrace'), trb: q('#simtrb') ? q('#simtrb').getAttribute('aria-pressed') : null,
    dels: [...document.querySelectorAll('#simdel .simdr')].map(e => e.innerText),
    chartShown: getComputedStyle(q('#simch')).display !== 'none', paths: [...document.querySelectorAll('#simch path[data-s4]')].map(p => ({k: p.dataset.s4,
      maxX: Math.max(...p.getAttribute('d').replace(/[MLZ]/g, ' ').trim().split(/\\s+/).filter((v, i) => i % 2 === 0).map(Number))})),
    marker: q('#simchm') ? +q('#simchm').getAttribute('x1') : null, ticks: document.querySelectorAll('#simch text').length,
    chart: ch ? {end: ch.end, at: ch.at, cols: ch.cols.map(c => c.k), rows: ch.rows} : null,
    cards: [...document.querySelectorAll('.geolb .geoam.on[data-s4place]')].map(e => {const c = e.closest('.geolb'); return {
      place: e.dataset.s4place, am: e.textContent, shown: !c.classList.contains('geooff') && shown(c) && e.getBoundingClientRect().width > 1}}),
    badges: [...document.querySelectorAll('.simbadge:not(.red)')].filter(shown).map(e => e.innerText),
    lit: document.querySelectorAll('.geolb.twfarm.twlit').length, selected: TWIN.selected, key: s4.key, status: t('#twin-status')}}"""


def jump(page, at):
    _page.jump(page, at)     # the clock's box on the new layout, the date field and Go as a person uses them


def close_drawer(page):
    """Close the panel as a person does: the sheet's Close on the new layout (today's #simdrx is hidden there)."""
    page.click("#ly-sheet-close" if _page.layout_on(page) else "#simdrx")


def settle(page, lot, at):
    page.wait_for_function("k => TWIN.s4.key === k && Object.values(TWIN.s4.vatAsk).every(v => !v)", arg=lot + "|" + at, timeout=120000)
    page.wait_for_timeout(700)


def follow(page, lot, at):
    if not page.evaluate("document.getElementById('simdrawer').classList.contains('on')"):
        page.click("#simfolb")
    page.evaluate("id => document.querySelector('#simgrid .simgc[title=\"' + id + '\"]').click()", lot)
    settle(page, lot, at)


def compare(page, con, lot, at, tag):
    """Every number of the drawer against the database at this clock."""
    e, d = expected(con, lot, at), page.evaluate(READ)
    OUT["lots"][lot + "@" + at] = {"page": {k: d[k] for k in ("prod", "line", "pack", "qty", "mach", "make", "off", "rows", "sum", "farms", "cards", "badges", "dels")},
                                   "db": {k: e[k] for k in ("made", "cold", "road", "delivered", "pallets", "make_lots", "silos", "farms")}}
    rows = {r["k"]: r for r in d["rows"]}
    name = "%s %s (%s): " % (lot, when(at), tag)
    check(name + "the drawer follows the lot at this clock", d["lot"] == "Lot " + lot and d["key"] == lot + "|" + at, [d["lot"], d["key"]])
    line_no = e["line"].replace("LN-", "")
    check(name + "line and hall = mes_pack_runs", d["line"] and d["line"].startswith("Line %s, hall %s, shift %s" % (line_no, e["hall"], lot[-1])), d["line"])
    want = "Packed %s to %s" % (when(e["t_start"]), e["t_end"][11:16]) if e["t_end"] else "since " + when(e["t_start"])
    check(name + "packing times = mes_pack_runs", d["pack"] and want in re.sub(r"^(Packed|Being packed now,) \w{3} ", r"\1 ", d["pack"]).replace("to ", "to ", 1), [d["pack"], want])
    check(name + "packs made and pallets = mes_pack_runs, wms_handling_units",
          d["qty"] == "{:,} packs = {:,} pallet{}".format(e["made"], e["pallets"], "" if e["pallets"] == 1 else "s") and num(rows["made"]["v"]) == e["made"]
          and num(rows["made"]["p"]) == e["pallets"], [d["qty"], rows.get("made"), e["made"], e["pallets"]])
    check(name + "in our cold store = handling units not loaded (packs and pallets)",
          num(rows["cold"]["v"]) == e["cold"] and (num(rows["cold"]["p"]) or 0) == e["cold_pal"], [rows["cold"], e["cold"], e["cold_pal"]])
    check(name + "on our trucks = despatch lines not delivered (packs and pallets)",
          num(rows["road"]["v"]) == e["road"] and (num(rows["road"]["p"]) or 0) == e["road_pal"], [rows["road"], e["road"], e["road_pal"]])
    got_del = {k[4:]: (num(r["v"]), num(r["p"]) or 0) for k, r in rows.items() if k.startswith("del:") and num(r["v"])}
    check(name + "delivered per customer = delivery lines delivered (packs and pallets)",
          got_del == {g: (v, e["del_pal"][g]) for g, v in e["delivered"].items()}, [got_del, e["delivered"], e["del_pal"]])
    check(name + "each delivered row names its customer", all(e["names"][k[4:]] in r["l"] for k, r in rows.items() if k.startswith("del:")),
          [r["l"] for k, r in rows.items() if k.startswith("del:")])
    parts = sum(num(r["v"]) or 0 for k, r in rows.items() if k in ("cold", "held", "road") or k.startswith("del:"))
    check(name + "the parts add up to the packs made (page rows, and the database)",
          parts == e["made"] == e["cold"] + e["held"] + e["road"] + sum(e["delivered"].values()) and "diff" not in rows
          and not d["sumBad"] and d["sum"].startswith("The parts add up: {:,} made".format(e["made"])) and when(at) in d["sum"], [parts, e["made"], d["sum"]])
    check(name + "the bar's parts are the rows' shares", len(d["bar"]) == sum(1 for k, r in rows.items() if k != "made" and num(r["v"]))
          and abs(sum(b["w"] for b in d["bar"]) - 100) < 0.1, d["bar"])
    check(name + "despatch lines listed = delivery lines", len(d["dels"]) == e["lines"], [len(d["dels"]), e["lines"]])
    # the record: machine, make-lots, offcut lots
    if e["grated"]:
        check(name + "grater and offcut lots = forms_offcut_sheets", "Grater" in (d["mach"] or "") and
              (all(o in d["off"] for o in e["off"]) and d["off"].startswith("Offcuts from lot") if e["off"] else d["off"].startswith("No offcut sheet")), [d["mach"], d["off"], e["off"]])
    else:
        check(name + "slicer and make-lots = mes_pack_runs, mes_consumption", e["slicer"] in (d["mach"] or "") and e["make_lots"]
              and all(m in d["make"] for m in e["make_lots"]) and all(day(e["makes"][m][0][2]) in d["make"] for m in e["make_lots"]), [d["mach"], d["make"], e["make_lots"]])
    # back to the farm
    mk = {m["id"]: m["text"] for m in d["mk"]}
    ok = set(mk) == set(e["make_lots"]) and all(
        "made " + day(e["makes"][m][0][2]) in mk[m] and "vat " + e["makes"][m][0][0].replace("VAT-", "") in mk[m]
        and "{:,} kg".format(round(e["makes"][m][0][1])) in mk[m] for m in e["make_lots"])
    check(name + "make-lot rows (made date, vat, kg) = mes_make_orders", ok, [mk, {m: e["makes"][m] for m in e["make_lots"]}])
    check(name + "silo lots = mes_silo_draws", sorted(s["id"] for s in d["silo"]) == e["silos"], [d["silo"], e["silos"]])
    tk = {x["id"]: x["text"] for x in d["tk"]}
    ok = set(tk) == set(e["tankers"]) and all(
        tk[r].startswith(r.split("/")[0]) and "{:,} L".format(round(v[0][0])) in tk[r] and "round " + v[0][1] in tk[r]
        and tk[r].endswith("farms " + ", ".join(v[1])) for r, v in e["tankers"].items())
    check(name + "tanker rows (tanker, round, litres, farms) = mc_tanker_runs, mc_silo_receipts, mc_farm_pickups", ok,
          [list(tk.items())[:3], list(e["tankers"].items())[:3], len(tk), len(e["tankers"])])
    want = "Farms (%d): %s" % (len(e["farms"]), ", ".join(e["farms"])) if e["farms"] else None
    check(name + "farms = the pickups of those tanker loads", d["farms"] == want, [d["farms"], want])
    # the chart: shown, built from the records up to the clock only, last sample = the rows, one earlier hour = the database
    ch = d["chart"]
    x_at = ch["end"] / 18480 * 320
    last = ch["rows"][-1]
    val = lambda row, k: sum(v for c, v in zip(ch["cols"], row["v"]) if (c == k if k != "delivered" else c.startswith("c:")))
    check(name + "chart shown, nothing drawn after the clock", d["chartShown"] and d["paths"] and ch["at"] == at and last["t"] == ch["end"]
          and max(r["t"] for r in ch["rows"]) <= ch["end"] and all(p["maxX"] <= x_at + 0.11 for p in d["paths"]) and d["ticks"] == 13,
          [d["chartShown"], d["paths"], x_at, ch["at"]])
    check(name + "chart's last sample = the rows", val(last, "cold") == e["cold"] and val(last, "road") == e["road"]
          and val(last, "delivered") == sum(e["delivered"].values()), [last, ch["cols"]])
    early = ch["rows"][max(0, len(ch["rows"]) - 4)]
    iso = (datetime.datetime(2026, 10, 25) + datetime.timedelta(minutes=early["t"])).strftime("%Y-%m-%dT%H:%M")
    h = at_hour(con, lot, iso)
    check(name + "chart sample at %s = the database at that hour" % when(iso),
          val(early, "cold") == h["cold"] and val(early, "road") == h["road"] and val(early, "delivered") == h["delivered"], [early, h])
    check(name + "chart marker at the clock", d["marker"] is not None and abs(d["marker"] - x_at) < 0.2, [d["marker"], x_at])
    # the lot at its customers: one amber line per customer delivered to, on that customer's own card; the dairy's card
    cards = {c["place"]: num(c["am"].split(":")[-1]) for c in d["cards"] if c["place"] != "dairy"}
    want_cards = {PLACE[e["names"][g]]: v for g, v in e["delivered"].items()}
    check(name + "amber line on each customer's map card = packs delivered there", cards == want_cards and all(lot in c["am"] for c in d["cards"]),
          [d["cards"], want_cards])
    if page.evaluate("new URLSearchParams(location.search).get('view')") == "customers":
        # an observation, not a check: at the customers stop two neighbouring cards cannot both be placed (nine customers, small country)
        OUT.setdefault("cards_hidden_at_customers_stop", {})[lot + "@" + at] = [c["place"] for c in d["cards"] if not c["shown"]]
    dairy = [c["am"] for c in d["cards"] if c["place"] == "dairy"]
    check(name + "the dairy's card: what is still in our cold store", len(dairy) == 1 and
          ("{:,} in our cold store".format(e["cold"]) in dairy[0] if e["cold"] else "left the dairy" in dairy[0]), dairy)
    return d


_page.server_for_this_script()
_page.files_for_this_script(_page.DECK_PORT, _page.ROOT / "deck")
con = sqlite3.connect(_page.HISTORY.resolve().as_uri() + "?mode=ro", uri=True)
with sync_playwright() as p:
    b = p.chromium.launch(args=_page.CHROMIUM)
    page = b.new_page(viewport={"width": 1600, "height": 1000})
    page.on("pageerror", lambda e: OUT["console"].append("pageerror " + str(e)))
    page.on("console", lambda m: OUT["console"].append(m.text) if m.type == "error" else None)

    # ---- the default lot ----
    page.goto(_page.with_layout(_page.PAGE + "?as_of=2026-10-27T06:20&view=customers"))
    page.wait_for_function("window.TWIN && TWIN.ready && !TWIN.busy", timeout=150000)
    page.wait_for_function("window.__GEO && __GEO.on", timeout=60000)
    page.click("#simfolb")
    page.wait_for_function("TWIN.s4.key && TWIN.s4.key.endsWith('|2026-10-27T06:20')", timeout=60000)
    page.wait_for_timeout(600)
    d = page.evaluate(READ)
    first = con.execute("select lot_id from mes_pack_runs where t_recorded_start<='2026-10-27T06:20' and (t_recorded_end is null or t_recorded_end>'2026-10-27T06:20') order by line_id limit 1").fetchone()[0]
    check("default lot at 27 Oct 06:20 (L263053A not yet in the records): the lot being packed on the lowest line", d["lot"] == "Lot " + first, [d["lot"], first])
    # Combined page: lane s1 gives the running lot its recorded rate (/api/dairy), so the drawer no longer says "No pack
    # count yet" (this lane alone had no count for an open run). The count is calculated: recorded rate x minutes run
    # less the recorded stops; worked out here from mes_pack_runs and mes_stops, not by the server.
    AT0 = "2026-10-27T06:20"
    mins = lambda a, b: int((datetime.datetime.fromisoformat(b) - datetime.datetime.fromisoformat(a)).total_seconds() // 60)
    rate, began = con.execute("select rate_per_h, t_start from mes_pack_runs where lot_id=?", (first,)).fetchone()
    ran = mins(began, AT0)
    for s0, s1, rec1 in con.execute("select t_start, t_end, t_recorded_end from mes_stops where lot_id=? and t_recorded_start<=?", (first, AT0)):
        ran -= max(0, mins(max(s0, began), min(s1 if rec1 and rec1 <= AT0 else AT0, AT0)))
    so_far = rate * max(0, ran) // 60
    rows0 = {r["k"]: num(r["v"]) for r in d["rows"]}
    check("a running lot: 'Being packed now', packs so far calculated from the recorded rate (= mes_pack_runs, mes_stops), all of it still on the line, the reason said",
          "Being packed now, since" in d["pack"] and so_far > 0 and d["qty"] == "{:,} packs so far (calculated)".format(so_far)
          and "Nothing of an open run is put away yet" in d["sum"] and rows0.get("line") == so_far and rows0.get("made") == so_far
          and not rows0.get("cold") and not rows0.get("road") and len(d["bar"]) == 1,
          [d["pack"], d["qty"], d["sum"], d["rows"], d["bar"], {"db": so_far, "rate_per_h": rate, "minutes_run": ran}])
    page.screenshot(path=str(HERE / "default-lot-running-twin.png"))
    jump(page, "2026-11-02T10:00")
    check("the followed lot is dropped when the records at the new clock no longer hold it in the window, or kept when they do",
          page.evaluate("TWIN.selected") in (first, None), page.evaluate("TWIN.selected"))
    close_drawer(page)
    page.click("#simfolb")
    settle(page, page.evaluate("TWIN.selected") or "L263053A", "2026-11-02T10:00")

    # ---- five lots, two clocks each ----
    for lot, t_a, t_b in LOTS:
        jump(page, t_a)
        follow(page, lot, t_a)
        a = compare(page, con, lot, t_a, "partly in our cold store")
        check("%s: at the first clock part of the lot is in our cold store and part has left" % lot,
              num([r for r in a["rows"] if r["k"] == "cold"][0]["v"]) and any(num(r["v"]) for r in a["rows"] if r["k"] == "road" or r["k"].startswith("del:")), a["rows"])
        jump(page, t_b)
        settle(page, lot, t_b)                      # the lot stays followed when the clock moves
        c = compare(page, con, lot, t_b, "all delivered")
        check("%s: at the second clock every pack is delivered" % lot,
              not any(num(r["v"]) for r in c["rows"] if r["k"] in ("cold", "road", "held")), c["rows"])
    several = [k for k, v in OUT["lots"].items() if len(v["db"]["delivered"]) >= 4]
    check("a lot delivered to four or more customers was among them", bool(several), several)

    # ---- L263053A at 2 Nov 10:00: the screenshots, the trace button, the chart click ----
    jump(page, "2026-11-02T10:00")
    follow(page, "L263053A", "2026-11-02T10:00")
    d = compare(page, con, "L263053A", "2026-11-02T10:00", "three customers reached, export on the road")
    for name, sel in (("lot-record-lines", "#simrec"), ("where-its-packs-are", "#simbc"), ("hour-by-hour", "#simch"), ("back-to-the-farm", "#simfarm")):
        page.evaluate("s => {const d = document.getElementById('simdrawer'), e = document.querySelector(s); d.scrollTop += e.getBoundingClientRect().top - d.getBoundingClientRect().top - 60}", sel)
        page.wait_for_timeout(300)
        page.screenshot(path=str(HERE / (name + "-twin.png")))
    page.evaluate("document.getElementById('simdrawer').scrollTop = 0")
    page.wait_for_timeout(1500)
    page.screenshot(path=str(HERE / "followed-lot-at-customers-twin.png"))
    check("trace off after a lot is picked in the grid: button 'Show where its milk came from', no farm lit",
          d["trb"] == "false" and "Show where its milk came from" in d["trace"] and d["lit"] == 0, [d["trb"], d["trace"], d["lit"]])
    page.click("#simtrgo") if page.query_selector("#simtrgo") else None
    page.click("#simtrb")
    page.wait_for_timeout(800)
    e = expected(con, "L263053A", "2026-11-02T10:00")
    d = page.evaluate(READ)
    want = "%d farms light up: this lot’s cheese came from %d make-lots (batches of cheese), made with the milk of %d tankers" % (
        len(e["farms"]), len(e["make_lots"]), len(e["tankers"]))
    check("trace on: the sentence counts farms, make-lots and tankers as the database does", d["trb"] == "true" and want in d["trace"]
          and "Hide where its milk came from" in d["trace"] and "Show the farms" in d["trace"], [d["trace"], want])
    page.click("#simtrgo")
    page.wait_for_timeout(3500)
    lit = page.evaluate("[...document.querySelectorAll('.geolb.twfarm.twlit')].map(e => e.textContent.trim()).sort()")
    check("'Show the farms' goes to the Farms stop; the lot's farms are lit there, and only they", lit == e["farms"], [lit, e["farms"]])
    page.screenshot(path=str(HERE / "farm-trace-twin.png"))
    page.evaluate("document.querySelector('#simgrid .simgc[title=\"L263053B\"]').click()")
    settle(page, "L263053B", "2026-11-02T10:00")
    d = page.evaluate(READ)
    check("the trace switches off when another lot is followed", d["trb"] == "false" and d["lit"] == 0 and d["lot"] == "Lot L263053B", [d["trb"], d["lit"], d["lot"]])
    page.click("#simtrb")
    page.wait_for_timeout(600)
    on = page.evaluate("document.querySelectorAll('.geolb.twfarm.twlit').length")
    close_drawer(page)
    page.wait_for_timeout(600)
    off = page.evaluate("document.querySelectorAll('.geolb.twfarm.twlit').length")
    check("Close switches the trace off (no farm stays lit)", on > 0 and off == 0, [on, off])
    # the grated lots
    page.click("#simfolb")
    follow(page, "L263055A", "2026-11-02T10:00")
    compare(page, con, "L263055A", "2026-11-02T10:00", "grated, offcut sheet recorded")
    d = page.evaluate(READ)
    check("grated lot with its sheet: traced through the lots its offcuts came from", "traced through the lots its offcuts came from (L263053A and L263054A)" in (d["farmNote"] or ""), d["farmNote"])
    page.evaluate("document.querySelector('#simgrid .simgc[title=\"L263035A\"]').click()")
    settle(page, "L263035A", "2026-11-02T10:00")
    d = page.evaluate(READ)
    none = con.execute("select count(*) from forms_offcut_sheets where grated_lot_id='L263035A'").fetchone()[0]
    check("grated lot with no sheet in the database: said so, no farm guessed", none == 0 and d["off"].startswith("No offcut sheet") and d["farms"] is None
          and "its farms are not guessed" in (d["farmNote"] or ""), [none, d["off"], d["farms"], d["farmNote"]])
    # the chart click moves the clock, the lot stays followed, the marker follows
    follow(page, "L263053A", "2026-11-02T10:00")
    page.evaluate("document.getElementById('simch').scrollIntoView({block: 'center'})")
    page.wait_for_timeout(400)
    box = page.locator("#simch").bounding_box()
    page.mouse.click(box["x"] + box["width"] * 0.62, box["y"] + 40)
    page.wait_for_function("TWIN.as_of !== '2026-11-02T10:00' && !TWIN.busy", timeout=150000)
    at2 = page.evaluate("TWIN.as_of")
    settle(page, "L263053A", at2)
    d = page.evaluate(READ)
    check("a click on the chart moves the clock (to %s); the lot stays followed and the marker is at the new clock" % at2,
          d["lot"] == "Lot L263053A" and abs(d["marker"] - 0.62 * 320) < 2 and d["chart"]["at"] == at2, [at2, d["marker"], d["lot"]])
    compare(page, con, "L263053A", at2, "after the chart click")
    # default lot when the records hold L263053A
    jump(page, "2026-11-01T20:00")
    close_drawer(page)
    page.evaluate("TWIN.selected")
    page.goto(_page.with_layout(_page.PAGE + "?as_of=2026-11-01T20:00&view=farms"))
    page.wait_for_function("window.TWIN && TWIN.ready && !TWIN.busy", timeout=150000)
    page.wait_for_function("window.__GEO && __GEO.on", timeout=60000)
    page.click("#simfolb")
    settle(page, "L263053A", "2026-11-01T20:00")
    page.wait_for_timeout(1500)
    d = compare(page, con, "L263053A", "2026-11-01T20:00", "default lot, all in our cold store")
    # Decided 16 November 2026 (S4_TRACE_ON_OPEN is false): the drawer opens with the farm trace off, as on the simulator;
    # the drawer's button lights the farms. Both are checked here (before: the farms were lit as soon as the drawer opened).
    page.click("#simtrb")
    page.wait_for_function("document.getElementById('simtrb').getAttribute('aria-pressed') === 'true'", timeout=30000)
    page.wait_for_timeout(1200)
    d2 = page.evaluate(READ)
    check("default lot at 1 Nov 20:00 is L263053A, as on the simulator; no farm is lit when the drawer opens; its button lights the lot's farms",
          d["lot"] == "Lot L263053A" and d["trb"] == "false" and d["lit"] == 0 and d2["trb"] == "true" and d2["lit"] > 0,
          [d["lot"], d["trb"], d["lit"], d2["trb"], d2["lit"]])
    page.screenshot(path=str(HERE / "default-lot-twin.png"))
    # no console error in the six views, with the drawer open on a lot
    for v in VIEWS:
        page.goto(_page.with_layout(_page.PAGE + "?as_of=2026-11-02T10:00&view=" + v))
        page.wait_for_function("window.TWIN && TWIN.ready && !TWIN.busy", timeout=150000)
        page.click("#simfolb")
        settle(page, "L263053A", "2026-11-02T10:00")
        page.wait_for_timeout(1200)
    check("no page error or console error in the six views", not OUT["console"], OUT["console"][:8])

    # ---- on a fresh run: a lot held after the lab e-mail is taken in (absent before, present and equal to the run's records after) ----
    HELD, RUN_AT, SAMPLE = "L263073A", "2026-11-03T15:00", "S-26-1159"
    run, _ = _page.fresh_run("s4-run", RUN_AT)
    page.goto(_page.with_layout(_page.PAGE + "?run=%s&as_of=%s&view=cold" % (run, RUN_AT)))
    page.wait_for_function("window.TWIN && TWIN.ready && !TWIN.busy", timeout=240000)
    page.click("#simfolb")
    follow(page, HELD, RUN_AT)
    d0 = compare(page, con, HELD, RUN_AT, "on the run, before the lab e-mail")
    check("run, before the lab e-mail: no held row, no hatched part in the bar or the chart",
          not any(r["k"] == "held" for r in d0["rows"]) and not any(p["k"] == "held" for p in d0["paths"]) and not any("held" in b["t"] for b in d0["bar"]), d0["rows"])
    _page.post("intake", {"run": run, "as_of": RUN_AT, "email": _page.EMAIL % SAMPLE})
    _page.more(page, "#twin-retry")       # Refresh records sits in the menu More on the new layout
    if _page.layout_on(page):
        page.keyboard.press("Escape")        # it stays open after Refresh records
    page.wait_for_function("TWIN.scope && !TWIN.busy && TWIN.s4.key && TWIN.s4.cs && TWIN.s4.cs.latest_stock_record", timeout=240000)
    page.wait_for_timeout(1200)
    d1 = page.evaluate(READ)
    run_db = _page.RUNS / run / "run.sqlite"
    if run_db.exists():
        rc = sqlite3.connect(run_db.resolve().as_uri() + "?mode=ro", uri=True)
        packs, to, pallets = rc.execute("select packs,stock_type_to,pallets from erp_stock_status where lot_id=? and t_recorded<=? order by t_recorded desc, status_id desc limit 1", (HELD, RUN_AT)).fetchone()
        want_held, want_pal, source = (packs if to in ("quality hold", "blocked") else 0), len(json.loads(pallets)), "the run's erp_stock_status"
        rc.close()
    else:   # a server started elsewhere keeps its runs elsewhere: the API's answer then
        cs = _page.get("/api/cold-store?run=%s&as_of=%s&lot=%s" % (run, RUN_AT, HELD))["data"]
        want_held, want_pal, source = cs["stock_by_type"]["quality hold"] + cs["stock_by_type"]["blocked"], len(cs["latest_stock_record"]["pallets_named"]), "/api/cold-store"
    rows = {r["k"]: r for r in d1["rows"]}
    made = expected(con, HELD, RUN_AT)["made"]
    check("run, after the lab e-mail: 'held in our cold store' = %s (packs and pallets), hatched in the bar" % source,
          want_held > 0 and "held" in rows and num(rows["held"]["v"]) == want_held and num(rows["held"]["p"]) == want_pal
          and num(rows["cold"]["v"]) in (0, None) and any(b["t"] == "held in our cold store" for b in d1["bar"]), [rows.get("held"), rows.get("cold"), want_held, want_pal])
    check("run, after the lab e-mail: the parts still add up to the packs made", not d1["sumBad"] and "diff" not in rows
          and sum(num(r["v"]) or 0 for k, r in rows.items() if k != "made") == made == num(rows["made"]["v"]), [d1["sum"], made])
    ch = d1["chart"]
    check("run, after the lab e-mail: the chart has the held part (hatched) from the hold's time on",
          any(p["k"] == "held" for p in d1["paths"]) and ch["rows"][-1]["v"][ch["cols"].index("held")] == want_held
          and ch["rows"][-1]["v"][ch["cols"].index("cold")] == 0, [d1["paths"], ch["rows"][-1], ch["cols"]])
    page.evaluate("s => {const d = document.getElementById('simdrawer'), e = document.querySelector(s); d.scrollTop += e.getBoundingClientRect().top - d.getBoundingClientRect().top - 60}", "#simbc")
    page.wait_for_timeout(400)
    page.screenshot(path=str(HERE / "held-on-a-run-twin.png"))
    check("no page error or console error on the run", not OUT["console"], OUT["console"][:8])

    # ---- the simulator at a comparable moment (2 Nov 10:00, lot L263053A), for the eye ----
    try:
        sim = b.new_page(viewport={"width": 1600, "height": 1000})
        sim.goto(_page.SIMULATOR + "?clock=D1T10:00&lot=L263053A&view=customers")
        sim.wait_for_selector("#simdrawer.on", timeout=90000)
        sim.wait_for_timeout(5000)
        sim.screenshot(path=str(HERE / "followed-lot-at-customers-sim.png"))
        sim.screenshot(path=str(HERE / "default-lot-sim.png"))
        for name, sel in (("lot-record-lines", "#simrec"), ("where-its-packs-are", "#simbc"), ("hour-by-hour", "#simch"), ("back-to-the-farm", "#simfarm")):
            sim.evaluate("s => {const d = document.getElementById('simdrawer'), e = document.querySelector(s); d.scrollTop += e.getBoundingClientRect().top - d.getBoundingClientRect().top - 60}", sel)
            sim.wait_for_timeout(300)
            sim.screenshot(path=str(HERE / (name + "-sim.png")))
        sim.evaluate("document.getElementById('simdrawer').scrollTop = 0")
        sim.click("#simtrb")
        sim.click("#simtrgo")
        sim.wait_for_timeout(5000)
        sim.screenshot(path=str(HERE / "farm-trace-sim.png"))
        check("simulator screenshots saved", True)
    except Exception as err:  # the simulator is only photographed, never compared by numbers
        check("simulator screenshots saved", False, str(err)[:300])
    b.close()

(HERE / "s4-check.json").write_text(json.dumps(OUT, indent=1, ensure_ascii=False), encoding="utf-8")
n_ok = sum(c["pass"] for c in OUT["checks"])
print("console:", OUT["console"][:8])
print("%d/%d passed" % (n_ok, len(OUT["checks"])))
sys.exit(0 if OUT["checks"] and n_ok == len(OUT["checks"]) else 1)
