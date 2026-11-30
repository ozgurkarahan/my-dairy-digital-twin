"""Lane S6 check of the twin page: what the page shows after a lab result is taken in.

    python -B tests/twin/page/s6_check.py

Per-customer figures on the map and in "customers to call", the scope's shares and totals, the alarm tab's
header, the evidence list of a lot, and the notice tab's calculated draft (customer lists, public notice facts,
the records-prove bar). Two fresh runs (alarm A: S-26-1159, alarm C: S-26-1164), each read before the lab
e-mail (nothing of this present) and after it, alarm A at four clocks. Every figure on the page is compared
with the `trace` read and with the run's database opened read-only (queries written here, not the server's).

Starts nothing of the twin itself: the server must answer on TWIN_TEST_PORT (default from _support). It starts
one plain file server on TWIN_TEST_PORT+2 over deck/ for the simulator's screenshots, unless one is there.
Writes s6-check.json and the screenshots under tests/_out/page/s6/. Exit code 0 only when every check passes.
"""
import json
import os
import re
import sqlite3
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import urlencode

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _page  # noqa: E402

OUT_DIR = _page.OUT / "s6"
OUT_DIR.mkdir(parents=True, exist_ok=True)
PAGE = _page.PAGE
SIM = _page.SIMULATOR
T0 = "2026-11-03T15:00"
CLOCKS_A = ("2026-11-03T15:00", "2026-11-03T16:00", "2026-11-03T23:00", "2026-11-04T07:00")
EMAIL = "Sample: %s\nResult: detected\nReport: Synthetic lab report: Listeria monocytogenes detected."
VIEWS = ("whole", "farms", "cheese", "halls", "cold", "customers")
CHECKS = []
OUT = {"checks": CHECKS, "figures": {}}
FIXED = "No notice is sent by this screen"


def check(name, ok, detail=None):
    CHECKS.append({"check": name, "pass": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + ("" if ok or detail is None else " | " + json.dumps(detail, ensure_ascii=False, default=str)[:700]),
          flush=True)


def api(name, run, at, **args):
    return _page.get("/api/%s?%s" % (name, urlencode(dict(run=run, as_of=at, **args))))["data"]


def run_db(run):
    """The run's own database, read only. The server keeps its runs in TWIN_RUNS, else in the default folder."""
    for folder in (os.environ.get("TWIN_RUNS"), _page.RUNS, _page._support.paths.RUNS):
        path = Path(folder) / run / "run.sqlite" if folder else None
        if path and path.exists():
            return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    raise SystemExit("run database of %s not found" % run)


def num(text):
    return int(re.sub(r"[^0-9]", "", text))


def nums(text):
    return [int(x.replace(",", "")) for x in re.findall(r"\d[\d,]*", text or "")]


def expected(run, at, trigger, w_from, w_to):
    """The figures the page must show, from the trace read and from the run's database.
    w_from, w_to: the first and last packing-run start among the lots the page draws (it states them)."""
    scope = api("scope", run, at, trigger=trigger)
    lots = sorted(scope["affected"] + scope["uncertain"] + scope["suspect"])
    trace = api("trace", run, at, lots=",".join(lots))
    customers = {c["gln"]: c for c in api("customers", run, at)}
    by_trace = {}
    for d in trace["deliveries"]:
        c = by_trace.setdefault(d["customer_gln"], {"packs": 0, "deliveries": set(), "trucks": set(), "lots": set()})
        c["packs"] += d["packs"]
        c["deliveries"].add(d["delivery_id"])
        c["trucks"].add(d["truck_id"])
        c["lots"].add(d["lot_id"])
    on_truck = Counter(l["to_id"] for l in trace["links"] if l["link_type"] == "loaded_on")
    from_trace = {g: (c["packs"], len(c["deliveries"]), sum(on_truck[t] for t in c["trucks"]), len(c["lots"]))
                  for g, c in by_trace.items()}
    marks = ",".join("?" * len(lots))
    with run_db(run) as db:
        lines = db.execute(
            "SELECT d.customer_gln,SUM(l.packs),COUNT(DISTINCT l.delivery_id),COUNT(DISTINCT l.lot_id),SUM(l.cases) "
            "FROM erp_delivery_lines l JOIN erp_deliveries d ON d.delivery_id=l.delivery_id "
            "WHERE l.t_recorded<=? AND l.lot_id IN (%s) GROUP BY d.customer_gln" % marks, [at] + lots).fetchall()
        pallets = dict(db.execute(
            "SELECT d.customer_gln,COUNT(*) FROM wms_pallets p JOIN erp_deliveries d ON d.truck_id=p.truck_id "
            "WHERE p.t_recorded<=? AND p.lot_id IN (%s) GROUP BY d.customer_gln" % marks, [at] + lots).fetchall())
        from_db = {g: (packs, dels, pallets.get(g, 0), nlots) for g, packs, dels, nlots, _cases in lines}
        cases = {g: c for g, _p, _d, _n, c in lines}
        made, done = db.execute("SELECT COALESCE(SUM(packs),0),COUNT(*) FROM mes_pack_runs WHERE t_recorded_end<=? "
                                "AND lot_id IN (%s)" % marks, [at] + lots).fetchone()
        cold, cold_pallets = db.execute(
            "SELECT COALESCE(SUM(packs),0),COUNT(*) FROM wms_handling_units WHERE t_recorded<=? AND lot_id IN (%s) "
            "AND pallet_id NOT IN (SELECT pallet_id FROM wms_pallets WHERE t_recorded<=? AND truck_id IS NOT NULL)"
            % marks, [at] + lots + [at]).fetchone()
        road, road_trucks = db.execute(
            "SELECT COALESCE(SUM(l.packs),0),COUNT(DISTINCT d.truck_id) FROM erp_delivery_lines l "
            "JOIN erp_deliveries d ON d.delivery_id=l.delivery_id LEFT JOIN tms_stops s ON s.shipment_id=d.truck_id "
            "AND s.stop_no=1 WHERE l.t_recorded<=? AND l.lot_id IN (%s) AND (s.t_recorded_arrive IS NULL OR "
            "s.t_recorded_arrive>?)" % marks, [at] + lots + [at]).fetchone()
        window = db.execute(
            "SELECT COUNT(*),COALESCE(SUM(CASE WHEN t_recorded_end<=? THEN packs END),0) FROM mes_pack_runs "
            "WHERE t_recorded_start<=? AND t_start BETWEEN ? AND ?", (at, at, w_from, w_to)).fetchone()
        in_window = db.execute(
            "SELECT COUNT(*),COALESCE(SUM(CASE WHEN t_recorded_end<=? THEN packs END),0) FROM mes_pack_runs "
            "WHERE t_recorded_start<=? AND t_start BETWEEN ? AND ? "
            "AND lot_id IN (%s)" % marks, [at, at, w_from, w_to] + lots).fetchone()
        products = {m: (name, gtin, g) for m, name, gtin, g in db.execute(
            "SELECT material_no,description,gtin,pack_g FROM erp_materials WHERE gtin IS NOT NULL")}
        dates = {}
        for lot, material, best in db.execute("SELECT lot_id,material_no,best_before FROM mes_pack_runs "
                                              "WHERE t_recorded_start<=? AND lot_id IN (%s)" % marks, [at] + lots):
            dates.setdefault(material, {})[lot] = best
        channel = dict(db.execute("SELECT customer_gln,channel FROM erp_customers"))
        truck_rows = db.execute(
            "SELECT d.customer_gln,p.truck_id,p.lot_id,MIN(p.pallet_id),MAX(p.pallet_id),COUNT(*) FROM wms_pallets p "
            "JOIN erp_deliveries d ON d.truck_id=p.truck_id WHERE p.t_recorded<=? AND p.lot_id IN (%s) "
            "GROUP BY d.customer_gln,p.truck_id,p.lot_id" % marks, [at] + lots).fetchall()
    return {"scope": scope, "lots": lots, "trace": from_trace, "db": from_db, "cases": cases, "made": made, "done": done,
            "cold": (cold, cold_pallets), "road": (road, road_trucks), "window": window, "in_window": in_window,
            "products": products, "dates": dates, "channel": channel, "truck_rows": truck_rows,
            "place": {g: c.get("place_id") for g, c in customers.items()}}


READ = """() => {
 const q = s => document.querySelector(s), qa = s => [...document.querySelectorAll(s)], tx = e => e ? e.textContent : null;
 const shown = e => {const r = e.getBoundingClientRect(), c = getComputedStyle(e); return r.width > 0 && r.height > 0 && c.visibility !== 'hidden' && c.display !== 'none'};
 return {
  s6on: document.body.classList.contains('s6on'), strip: !!q('#ly-strip') && shown(q('#ly-strip')), nbtn: !!q('#ly-b-notices') && shown(q('#ly-b-notices')),
  door: tx(q('#s6door')), share: tx(q('#s6share')), sharen: tx(q('#s6sharen')), blanket: tx(q('#s6blanket')),
  wfrom: q('#s6sharen') ? q('#s6sharen').dataset.from : null, wto: q('#s6sharen') ? q('#s6sharen').dataset.to : null,
  blank: q('#s6blank') ? getComputedStyle(q('#s6blank')).display : 'none',
  call: qa('#s6call .simcall[data-s6c]').map(e => ({gln: e.dataset.s6c, rows: [...e.querySelectorAll('.simdr2')].map(r => r.textContent)})),
  cold: tx(q('#s6cold .num')), road: tx(q('#s6road .num')), roadn: tx(q('#s6road .loc')), bal: tx(q('#s6bal')),
  v: window.__GEO ? Object.assign({}, __GEO.alarm.v) : null, cols: window.__GEO ? __GEO.alarm.cols.map(c => [c.id, c.v]) : null,
  lines: qa('.geolb .geoal.on').map(e => e.textContent).filter(t => /packs/.test(t)),
  badges: Object.fromEntries(qa('#geomap .geolb.ly-badge').map(e => [e.getAttribute('data-ly-id'), +e.getAttribute('data-ly-packs')])),
  notice: tx(q('#simpN')),
  ncards: qa('#simpN .simncard').map(e => ({id: e.querySelector('.simnch').dataset.nc, gln: e.querySelector('.simnch').dataset.gln,
    num: tx(e.querySelector('.simnnum')), sub: tx(e.querySelector('.simnch .sub')), road: tx(e.querySelector('.simnroad')),
    cc: e.style.getPropertyValue('--cc')})),
  prods: qa('#simpN .simnprod').map(e => ({mat: e.dataset.s6p, name: tx(e.querySelector('b')), sub: tx(e.querySelector('.sub')),
    lots: [...e.querySelectorAll('.simnlots span')].map(s => s.textContent)})),
  parts: Object.fromEntries(qa('#simpN [data-s6part]').map(e => [e.dataset.s6part, tx(e.querySelector('b'))])),
  made: tx(q('#s6made')), proof: tx(q('#s6proof')), bars: qa('#simpN .simnbar i').length,
  marks: qa('#simpN .tw-mark.rule').length, draft: tx(q('#s6draft')),
  sel: window.__GEO ? __GEO.fol.sel : null, geosel: qa('.geolb.geosel').length, zoom: window.__GEO && __GEO.map ? __GEO.map.getZoom() : null
 }}"""


FAR_KEYS = ("door", "share", "sharen", "blanket", "wfrom", "wto", "blank", "call", "cold", "road", "roadn", "bal")


def read_all(page):
    """The page's figures. On the new layout they sit in two sheets: "How far" holds the customers to call, the
    shares, the totals and the balance (today's ids), the Notices sheet the calculated notice. Each is opened as a
    person opens it, and read; the map's figures are read the same way whichever sheet is open."""
    _page.sheet(page, "far")
    page.wait_for_timeout(500)
    far = page.evaluate(READ)
    _page.sheet(page, "notices")
    page.wait_for_timeout(700)
    d = page.evaluate(READ)
    d.update({k: far[k] for k in FAR_KEYS})
    return d


def close_sheet(page):
    page.click("#ly-sheet-close")


def open_page(browser, query, at=None, wait=2500, need_map=True):
    """need_map: the map must be on (its style and tiles come over the network; a load that does not get them
    is tried again, twice at most, and the reason the page gives is kept)."""
    for attempt in range(3):
        page = browser.new_page(viewport={"width": 1600, "height": 1000})
        errors = []
        page.on("console", lambda m, errors=errors: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e, errors=errors: errors.append("pageerror: " + str(e)))
        page.goto(_page.with_layout(PAGE + "?" + query))
        if at:
            page.wait_for_function("t => window.TWIN && TWIN.ready && !TWIN.busy && TWIN.as_of === t", arg=at, timeout=180000)
        else:
            page.wait_for_function("window.TWIN && TWIN.ready && !TWIN.busy", timeout=180000)
        try:
            page.wait_for_function("window.__GEO && __GEO.on", timeout=60000 if need_map else 20000)
        except Exception:
            if need_map and attempt < 2:
                OUT.setdefault("map_retries", []).append({"query": query, "why": page.evaluate("window.__GEO ? __GEO.why : 'no map object'"), "console": errors[:3]})
                page.close()
                continue
            if need_map:
                raise
        page.wait_for_timeout(wait)
        return page, errors


def absent(tag, d):
    """Before the lab e-mail: none of the lane's content."""
    check("%s before the e-mail: no customer marked on the map, no badge, no column" % tag,
          not d["lines"] and not d["cols"] and not d["badges"] and not any(v for k, v in (d["v"] or {}).items() if k != "today"),
          {"lines": d["lines"], "cols": d["cols"], "badges": d["badges"], "v": d["v"]})
    check("%s before the e-mail: no customers to call, no shares, no header line, no 'without narrowing'" % tag,
          not d["call"] and not d["share"] and not d["door"] and not d["bal"] and d["blank"] == "none" and not d["s6on"],
          {k: d[k] for k in ("call", "share", "door", "bal", "blank", "s6on")})
    check("%s before the e-mail: the notice sheet holds only the fixed text, no strip and no Notices button" % tag,
          FIXED in (d["notice"] or "") and not d["ncards"] and not d["prods"] and not d["bars"] and not d["draft"]
          and not d["strip"] and not d["nbtn"], {"notice": d["notice"], "strip": d["strip"], "nbtn": d["nbtn"]})


def compare(tag, at, d, e, alarm):
    """After the e-mail, one clock: the page against the trace read and the database."""
    scope = e["scope"]
    check("%s %s: the trace read and the database agree on every customer (packs, deliveries, pallets, lots)" % (tag, at),
          e["trace"] == e["db"] and e["trace"], {"trace": e["trace"], "db": e["db"]})
    page_call = {}
    for row in d["call"]:
        first = nums(row["rows"][0])
        page_call[row["gln"]] = (first[1], first[0], first[2])
    want = {g: v[:3] for g, v in e["trace"].items()}
    check("%s %s: customers to call: exactly the customers of the trace, each with its own packs, deliveries, pallets" % (tag, at),
          page_call == want, {"page": page_call, "trace": want})
    by_place = {e["place"][g]: v for g, v in e["trace"].items()}
    v = {k: n for k, n in (d["v"] or {}).items() if k != "today" and n}
    check("%s %s: map: each customer that received scope lots carries its own packs; the others none" % (tag, at),
          v == {p: x[0] for p, x in by_place.items()}, {"page": v, "trace": {p: x[0] for p, x in by_place.items()}})
    # replaces "one column per domestic customer": the columns are gone on the new layout (the customers are badges)
    check("%s %s: map: one badge per customer of the trace (the importer too), each with its own packs" % (tag, at),
          d["badges"] == {p: x[0] for p, x in by_place.items()}, {"page": d["badges"], "trace": {p: x[0] for p, x in by_place.items()}})
    lines = sorted(tuple(nums(t.split("of these")[0])[:3]) for t in d["lines"])
    check("%s %s: map cards: the red lines give packs, deliveries and pallets of each customer, equal to the trace" % (tag, at),
          lines == sorted(x[:3] for x in e["trace"].values()), {"page": lines, "trace": sorted(e["trace"].values())})
    check("%s %s: cold store and trucks rows equal the database" % (tag, at),
          tuple(nums(d["cold"])) == e["cold"] and nums(d["road"])[0] == e["road"][0] and nums(d["roadn"])[0] == e["road"][1],
          {"page": [d["cold"], d["road"], d["roadn"]], "db": [e["cold"], e["road"]]})
    at_doors = sum(x[0] for x in e["db"].values()) - e["road"][0]
    diff = e["made"] - at_doors - e["road"][0] - e["cold"][0]
    bal = nums(d["bal"].split("Calculated by rule")[-1])
    shows = ("The records add up" in d["bal"]) if diff == 0 else ("Difference: %s packs" % format(diff, ",") in d["bal"])
    check("%s %s: at customers + on our trucks + cold store = packs that left the line (database), or the page shows the difference"
          % (tag, at), bal[:5] == [e["made"], e["done"], at_doors, e["road"][0], e["cold"][0]] and shows,
          {"page": d["bal"], "db": {"made": e["made"], "lots": e["done"], "doors": at_doors, "road": e["road"], "cold": e["cold"], "diff": diff}})
    wl, wp = e["window"]
    nl, np_ = e["in_window"]
    pct = lambda x: "%d %%" % int(x * 100 + 0.5)
    want_share = "%s of the lots, %s of the packs; %s of the lots are cleared." % (pct(nl / wl), pct(np_ / wp), pct(1 - nl / wl))
    check("%s %s: shares of the lots drawn (%s to %s) and of their packs equal the database (%s)" % (tag, at, d["wfrom"], d["wto"], want_share),
          d["share"] == want_share and nums(d["sharen"])[:2] == [nl, wl] and nums(d["sharen"])[4:6] == [np_, wp],
          {"page": [d["share"], d["sharen"]], "db": [nl, wl, np_, wp]})
    check("%s %s: 'without narrowing' gives the packs and lots of the days drawn from the database" % (tag, at),
          d["blank"] != "none" and nums(d["blanket"])[-2:] == [wp, wl], {"page": d["blanket"], "db": [wp, wl]})
    ev = alarm["evidence"]["detail"]
    door = d["door"] or ""
    check("%s %s: header says which door the alarm came through (alarms read)" % (tag, at),
          ("our routine check" in door) == (ev.get("programme") == "routine") and alarm["sample_id"] in door
          and alarm["report_id"] in door and (alarm.get("equipment") or alarm.get("lot_id")) in door, door)
    # the notice tab
    check("%s %s: notice tab: 'No notice is sent' stays visible, the content is marked a draft calculated by rule" % (tag, at),
          FIXED in d["notice"] and "Draft, not sent" in (d["draft"] or "") and d["marks"] >= 1 and d["nbtn"]
          and "No customer or authority is contacted" in d["notice"], d["draft"])
    cards = {c["gln"]: tuple(nums(c["num"])) + (nums(c["sub"])[0],) for c in d["ncards"]}
    want_cards = {g: (x[3], x[2], e["cases"][g], x[0], x[1]) for g, x in e["db"].items()}
    check("%s %s: notice: one card per customer, lots, pallets, cases, packs and deliveries equal the database" % (tag, at),
          cards == want_cards, {"page": cards, "db": want_cards})
    check("%s %s: notice: cards carry the customer's map place and a channel colour" % (tag, at),
          all(c["id"] == e["place"][c["gln"]] and c["cc"] for c in d["ncards"]), [(c["id"], c["cc"]) for c in d["ncards"]])
    prods = {p["mat"]: (p["name"], nums(p["sub"])[-1], nums(p["sub"])[0], sorted(p["lots"])) for p in d["prods"]}
    fmt_date = lambda s: "%d %s %s" % (int(s[8:10]), "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()[int(s[5:7]) - 1], s[:4])
    want_prods = {m: (e["products"][m][0], int(e["products"][m][1]), e["products"][m][2],
                      sorted("%s %s" % (lot, fmt_date(best)) for lot, best in lots.items())) for m, lots in e["dates"].items()}
    check("%s %s: public notice: product, pack size, barcode, and every scope lot with its best-before date (database)" % (tag, at),
          prods == want_prods and sum(len(p["lots"]) for p in d["prods"]) == len(e["lots"]),
          {"page": prods, "db": want_prods})
    by_ch = Counter()
    for g, x in e["db"].items():
        by_ch[e["channel"][g]] += x[0]
    with_road = dict(by_ch)
    parts = {k: num(t) for k, t in d["parts"].items()}
    arrived = sum(parts.get(k, 0) for k in ("retailer", "wholesaler", "manufacturer", "export"))
    check("%s %s: records-prove bar: made, still with us, on our trucks, per channel equal the database" % (tag, at),
          num(d["made"]) == e["made"] and parts.get("withUs") == e["cold"][0] and parts.get("road") == e["road"][0]
          and arrived == at_doors and all(parts.get(k, 0) <= with_road.get(k, 0) for k in with_road)
          and d["bars"] == sum(1 for x in parts.values() if x)
          and (("Every pack of the listed lots" in d["proof"]) if diff == 0 else ("not accounted for" in d["proof"])),
          {"page": parts, "made": d["made"], "db": {"made": e["made"], "cold": e["cold"], "road": e["road"], "channels": with_road}})
    OUT["figures"]["%s %s" % (tag, at)] = {
        "counts": scope["counts"], "lots": len(e["lots"]), "made": e["made"], "cold": e["cold"], "road": e["road"],
        "at_doors": at_doors, "difference": diff, "customers": e["trace"], "window": [wl, wp], "in_window": [nl, np_]}


def main():
    if not _page.up(_page.PORT):
        raise SystemExit("No twin server on port %d (set TWIN_TEST_PORT and start it)" % _page.PORT)
    if not _page.up(_page.DECK_PORT):
        _page.files_for_this_script(_page.DECK_PORT, _page.ROOT / "deck")
    run_a, _ = _page.fresh_run("s6-a", T0)
    run_c, _ = _page.fresh_run("s6-c", T0)
    OUT["runs"] = [run_a, run_c]
    console = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(args=_page.CHROMIUM)
        # ---- before the lab e-mail
        for tag, run in (("A", run_a), ("C", run_c)):
            page, errors = open_page(browser, "run=%s&as_of=%s&panel=notice" % (run, T0), T0)
            absent(tag, read_all(page))
            if tag == "A":
                page.screenshot(path=str(OUT_DIR / "before-email-twin.png"))
            console["before " + tag] = errors
            page.close()
        # ---- the lab e-mails, in the format of backend/TWIN-API.md
        for run, sample in ((run_a, "S-26-1159"), (run_c, "S-26-1164")):
            got = _page.post("intake", {"run": run, "as_of": T0, "email": EMAIL % sample})
            check("lab e-mail of %s taken in on %s: an alarm with a case" % (sample, run),
                  got["classification"] == "alarm" and got["cases"], got.get("classification"))
        # ---- after it: alarm A at four clocks, alarm C at one
        seen = {}
        for tag, run, sample, clocks in (("A", run_a, "S-26-1159", CLOCKS_A), ("C", run_c, "S-26-1164", (T0,))):
            for at in clocks:
                _page.post("advance", {"run": run, "as_of": at})   # the page no longer advances a run from the address
                page, errors = open_page(browser, "run=%s&as_of=%s&panel=alarm" % (run, at), at)
                if tag == "A" and at == T0:
                    _page.sheet(page, "far")
                    page.screenshot(path=str(OUT_DIR / "customers-to-call-figures-twin.png"))
                    page.evaluate("document.getElementById('simdrawer').scrollTop = 520")
                    page.wait_for_timeout(300)
                    page.screenshot(path=str(OUT_DIR / "scope-shares-and-totals-twin.png"))
                    visible = page.evaluate("(() => {const e = document.getElementById('ly-b-notices'); if (!e) return false; const r = e.getBoundingClientRect();"
                                            " return getComputedStyle(e).display !== 'none' && r.width > 0 && r.height > 0})()")
                    page.click("#ly-b-notices") if visible else None
                    page.wait_for_timeout(700)
                    check("A %s: the strip's button 'Notices' is shown and opens the notice sheet" % at,
                          visible and page.evaluate("() => TWIN.ly.sheet") == "notices")
                _page.sheet(page, "notices")
                page.wait_for_timeout(700)
                d = read_all(page)
                e = expected(run, at, sample, d["wfrom"], d["wto"])
                if tag == "A" and at == T0:
                    check("A %s: the lots drawn are those packed 25 Oct to 3 Nov" % at,
                          (d["wfrom"] or "")[:10] == "2026-10-25" and (d["wto"] or "")[:10] == "2026-11-03", [d["wfrom"], d["wto"]])
                alarm = [a for a in api("alarms", run, at) if a["sample_id"] == sample][0]
                compare(tag, at, d, e, alarm)
                seen[(tag, at)] = e
                if at == T0:
                    page.screenshot(path=str(OUT_DIR / ("calculated-notice-twin.png" if tag == "A" else "calculated-notice-C-twin.png")))
                if tag == "A" and at == T0:
                    interactions(page, run, at, e)
                console["%s %s" % (tag, at)] = errors
                page.close()
        a0, a1, a2, a3 = (seen[("A", c)] for c in CLOCKS_A)
        check("A after one hour (16:00): the page equals the records at 16:00; they hold no change since 15:00 "
              "(no run ended or started, no truck left or arrived: an open run has no recorded quantity)",
              (len(a1["lots"]), a1["made"], a1["cold"], a1["road"], a1["db"]) == (len(a0["lots"]), a0["made"], a0["cold"], a0["road"], a0["db"]),
              {"15:00": [len(a0["lots"]), a0["made"]], "16:00": [len(a1["lots"]), a1["made"]]})
        check("A at 23:00: the figures followed the records (packs made of the scope grew when the evening runs ended)",
              a2["made"] > a0["made"] and a2["cold"][0] > a0["cold"][0], {"15:00": a0["made"], "23:00": a2["made"]})
        check("A next morning 07:00: the scope grew while nobody stopped the line (more lots listed)",
              len(a3["lots"]) > len(a0["lots"]), {"15:00": len(a0["lots"]), "04T07:00": len(a3["lots"])})
        c0 = seen[("C", T0)]
        unmarked = sorted(p for g, p in c0["place"].items() if g not in c0["trace"])
        check("C: a customer that received no lot of the scope is not marked (%s)" % ", ".join(unmarked), bool(unmarked), unmarked)
        # ---- at load: ?panel=notice&ncust=
        page, errors = open_page(browser, "run=%s&as_of=%s&panel=notice&ncust=dc2" % (run_a, T0), T0, 4000)
        d = page.evaluate(READ)
        check("?panel=notice&ncust=dc2 at load: the tab is open with the draft, the customer is open, marked and the map is on it",
              "Draft, not sent" in (d["draft"] or "") and d["sel"] == "dc2" and d["geosel"] == 1 and abs(d["zoom"] - 10) < 0.01,
              {"sel": d["sel"], "geosel": d["geosel"], "zoom": d["zoom"]})
        page.screenshot(path=str(OUT_DIR / "notice-customer-on-the-map-twin.png"))
        console["ncust"] = errors
        page.close()
        # ---- every view, with the alarm on: the map figures, no console error
        views = {}
        for view in VIEWS:
            page, errors = open_page(browser, "run=%s&as_of=%s&view=%s" % (run_a, T0, view), T0, 4000, need_map=(view == "customers"))
            views[view] = page.evaluate("({map: !!(window.__GEO && __GEO.on), marked: [...document.querySelectorAll('.geolb .geoal.on')].filter(e => /packs/.test(e.textContent)).length,"
                                        " badges: document.querySelectorAll('#geomap .geolb.ly-badge').length})")
            if view == "customers":
                page.screenshot(path=str(OUT_DIR / "per-customer-alarm-figures-twin.png"))
            console["view " + view] = errors
            page.close()
        OUT["views"] = views
        check("view customers: the map is on and the nine customers of alarm A carry their red lines (and their badges)",
              views["customers"]["map"] and views["customers"]["marked"] == len(seen[("A", T0)]["trace"])
              and views["customers"]["badges"] == len(seen[("A", T0)]["trace"]), views)
        bad = {k: v for k, v in console.items() if v}
        check("no console error on any page load of this check (views %s, runs A and C, every clock)" % ", ".join(VIEWS), not bad, bad)
        # ---- the simulator at a comparable moment, for the eye
        for name, query in (("customers-to-call-figures", "alarm=A&clock=D3T12:00&panel=alarm"),
                            ("scope-shares-and-totals", "alarm=A&clock=D3T12:00&panel=alarm&dscroll=520"),
                            ("calculated-notice", "alarm=A&clock=D3T12:00&panel=notice"),
                            ("notice-customer-on-the-map", "alarm=A&clock=D3T12:00&panel=notice&ncust=dc"),
                            ("per-customer-alarm-figures", "alarm=A&clock=D3T12:00&view=customers")):
            page = browser.new_page(viewport={"width": 1600, "height": 1000})
            page.goto(SIM + "?" + query)
            page.wait_for_timeout(6000)
            page.screenshot(path=str(OUT_DIR / (name + "-sim.png")))
            page.close()
        browser.close()
    OUT["console"] = console
    failed = [c for c in CHECKS if not c["pass"]]
    (OUT_DIR / "s6-check.json").write_text(json.dumps(OUT, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    print("RESULT s6_check ran=%d failed=%d" % (len(CHECKS), len(failed)), flush=True)
    return 1 if failed else 0


def interactions(page, run, at, e):
    """Alarm A at 15:00, notice tab open: a customer's trucks and pallet numbers, the map mark, the evidence list."""
    page.click('.simnch[data-nc="dc2"]')
    page.wait_for_timeout(2500)
    got = page.evaluate("""() => ({sel: __GEO.fol.sel, geosel: document.querySelectorAll('.geolb.geosel').length, zoom: __GEO.map.getZoom(),
      trucks: [...document.querySelectorAll('.simncard.open .simntrk')].map(t => ({head: t.querySelector('.simntrh').textContent,
        lines: [...t.querySelectorAll('.simnl')].map(l => l.textContent)}))})""")
    gln = [g for g, p in e["place"].items() if p == "dc2"][0]
    want = sorted((t, lot, a, b, n) for g, t, lot, a, b, n in e["truck_rows"] if g == gln)
    page_rows = []
    for t in got["trucks"]:
        truck = re.search(r"TR-[\w-]+", t["head"]).group(0)
        for line in t["lines"]:
            ids = re.findall(r"P\d+", line)
            page_rows.append((truck, re.search(r"L\d+[AB]", line).group(0), ids[0], ids[-1]))
    check("A notice: a clicked customer opens its trucks; truck ids, lots and pallet numbers equal the database (wms_pallets)",
          sorted(page_rows) == [w[:4] for w in want] and page_rows, {"page": sorted(page_rows), "db": want})
    check("A notice: the clicked customer is marked on the map and the map flies to it (zoom 10)",
          got["sel"] == "dc2" and got["geosel"] == 1 and abs(got["zoom"] - 10) < 0.01, {k: got[k] for k in ("sel", "geosel", "zoom")})
    page.screenshot(path=str(OUT_DIR / "notice-customer-lists-twin.png"))
    page.click('.simnch[data-nc="dc2"]')
    page.wait_for_timeout(900)
    off = page.evaluate("({sel: __GEO.fol.sel, geosel: document.querySelectorAll('.geolb.geosel').length, open: document.querySelectorAll('.simncard.open').length})")
    check("A notice: clicking again deselects: no mark, the card closes", off == {"sel": None, "geosel": 0, "open": 0}, off)
    page.click('.simnch[data-nc="importer"]')
    page.wait_for_timeout(2500)
    imp = page.evaluate("({sel: __GEO.fol.sel, geosel: document.querySelectorAll('.geolb.geosel').length, road: (document.querySelector('.simncard.open .simnroad')||{}).textContent})")
    check("A notice: the importer picked marks the export card; its trucks still on the road are named (database: %d)" % e["road"][1],
          imp["sel"] == "importer" and imp["geosel"] == 1 and nums(imp["road"] or "0")[0] == e["road"][1], imp)
    close_sheet(page)
    page.wait_for_timeout(900)
    closed = page.evaluate("({sel: __GEO.fol.sel, geosel: document.querySelectorAll('.geolb.geosel').length})")
    check("A notice: closing the drawer removes the mark", closed == {"sel": None, "geosel": 0}, closed)
    # the evidence list of one affected lot, against the scope read
    lot = "L263053A"
    _page.sheet(page, "far")
    page.locator("#simdrawer").get_by_text("Show the %d lots" % len(e["lots"]), exact=True).first.click()   # the lots sit behind this
    page.locator('#simdrawer [data-twin-lot="%s"]:visible' % lot).first.click()
    page.wait_for_selector('#simrec .s6ev[data-s6ev="%s"] li' % lot, timeout=60000)
    items = page.evaluate("[...document.querySelectorAll('#simrec .s6ev li')].map(li => li.textContent)")
    group = e["scope"]["groups"][lot]
    window = [w for w in e["scope"]["windows"] if w.get("clean") and w["clean"]["clean_id"] in group["evidence"]]
    swabs = [r["detail"]["sample"] for w in window for r in w["clean"]["linked_swab_results"]]
    text = " | ".join(items)
    check("A lot %s: evidence list '<system>: <text>' names the scope's record ids, the clean's check swabs and the alarm's sample" % lot,
          len(items) >= 3 and all(x in text for x in group["evidence"]) and all(s in text for s in swabs) and swabs
          and e["scope"]["trigger"]["sample_id"] in text and all(re.match(r"^[^:]+: .+", i) for i in items), items)
    page.evaluate("document.getElementById('simdrawer').scrollTop = 0")
    page.wait_for_timeout(300)
    page.screenshot(path=str(OUT_DIR / "scope-evidence-list-twin.png"))


if __name__ == "__main__":
    sys.exit(main())
