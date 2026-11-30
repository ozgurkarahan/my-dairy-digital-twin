"""Lane W1 (16 November 2026): the page after `moves` obeys "as of" on the history, and three layout defects.

    $env:TWIN_TEST_PORT='8885'; python -B tests\\twin\\page\\w1_check.py            # the checks
    $env:TWIN_TEST_PORT='8885'; python -B tests\\twin\\page\\w1_check.py shots before   # only the pictures and the playback figure

Uses the twin server on TWIN_TEST_PORT (starts one when none answers, and stops it). Creates one run, w1-a-<time>,
with the lab e-mail of alarm A taken in (sample S-26-1159 at 2026-11-03T15:00); W1_RUN names a run to use instead.
Writes w1-check.json and the pictures under tests/_out/w1/. Exit code 0 only when every check passes.

What is checked (each against the database or the API, never the page against itself):
1. history, three clock times: the vehicles the page holds are the ones `moves` gives at that as_of, and none of them
   has a record later than as_of in the database; the page says how a tanker comes to be drawn; playback stays smooth.
2. run with alarm A, view customers, 1600x1000 and 1280x720: no two customer cards overlap, none is cut by the window,
   every customer of /api/notice is visible (its card on the map, or its line in the list of the panel).
3. views cheese and halls, both sizes: the vat labels cross neither the pasteuriser's nor the brine baths' drawing or label,
   nor one another.
4. view cold, both sizes: no label of the base map is drawn under the drawing of the dairy.
"""
import json
import os
import re
import sqlite3
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _page  # noqa: E402

OUT_DIR = _page._support.OUT_ROOT / "w1"
OUT_DIR.mkdir(parents=True, exist_ok=True)
SIZES = ((1600, 1000), (1280, 720))
ALARM_AT, SAMPLE = "2026-11-03T15:00", "S-26-1159"
VAT_AT = "2026-11-02T09:00"      # vat 4 holds M2676-28 since 07:45: the label the lead saw across the pasteuriser
COLD_AT = "2026-11-02T16:00"
PLAY_AT = "2026-11-03T05:30"     # ten tankers on the road in the database
OUT = {"checks": [], "pictures": [], "console": {}}


def check(name, ok, detail=None):
    OUT["checks"].append({"name": name, "pass": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + (" | " + json.dumps(detail, ensure_ascii=False, default=str)[:700] if detail is not None else ""),
          flush=True)


def open_page(browser, query, at, wait=2500, need_map=True, size=(1600, 1000)):
    page = browser.new_page(viewport={"width": size[0], "height": size[1]})
    seen = []
    page.on("pageerror", lambda e: seen.append("pageerror " + str(e)))
    page.on("console", lambda m: seen.append(m.type + " " + m.text) if m.type in ("error", "warning") else None)
    for attempt in range(3):
        page.goto(_page.with_layout(_page.PAGE + "?" + query))
        page.wait_for_function("t => window.TWIN && TWIN.ready && !TWIN.busy && TWIN.as_of === t", arg=at, timeout=180000)
        if not need_map:
            break
        try:
            page.wait_for_function("window.__GEO && __GEO.on", timeout=30000)
            break
        except Exception:
            seen.append("note: map not up on load %d" % (attempt + 1))
    page.wait_for_timeout(wait)
    return page, seen


def errors(seen):
    return [s for s in seen if (s.startswith("pageerror") or s.startswith("error "))
            and "Map ground off" not in s and "Failed to load resource" not in s]


def shot(page, name):
    page.screenshot(path=str(OUT_DIR / name))
    OUT["pictures"].append(name)


def the_run():
    name = os.environ.get("W1_RUN")
    if name:
        return name
    name, intake = _page.fresh_run("w1-a", ALARM_AT, SAMPLE)
    if not (intake and intake["classification"] == "alarm"):
        raise SystemExit("The lab e-mail of %s did not give an alarm" % SAMPLE)
    (OUT_DIR / "run.txt").write_text(name, encoding="utf-8")
    return name


FPS = """async () => {const c0 = TWIN.clock; document.getElementById('simplay').click();
  let n = 0, mx = 0, last = performance.now(); const t0 = last;
  await new Promise(res => {(function f(now) {n++; mx = Math.max(mx, now - last); last = now;
    if (now - t0 < 8000) requestAnimationFrame(f); else res();})(last)});
  document.getElementById('simplay').click();
  return {fps: Math.round(n / 8), longest_ms: Math.round(mx), clock_minutes_advanced: Math.round(TWIN.clock - c0), visible: document.visibilityState}}"""


def tag_of(size):
    return "%dx%d" % size


def shots(browser, tag, run):
    """The pictures of the four places of part 2 at both sizes, and the playback figure, named <place>-<size>-<tag>.png."""
    for size in SIZES:
        s = tag_of(size)
        page, _ = open_page(browser, "run=%s&as_of=%s&view=customers" % (run, ALARM_AT), ALARM_AT, 4000, size=size)
        shot(page, "customers-%s-%s.png" % (s, tag))
        page.close()
        for view in ("cheese", "halls"):
            page, _ = open_page(browser, "as_of=%s&view=%s" % (VAT_AT, view), VAT_AT, need_map=False, size=size)
            shot(page, "%s-%s-%s.png" % (view, s, tag))
            page.close()
        page, _ = open_page(browser, "as_of=%s&view=cold" % COLD_AT, COLD_AT, 3500, size=size)
        shot(page, "cold-%s-%s.png" % (s, tag))
        page.close()
    page, _ = open_page(browser, "as_of=%s&view=farms" % PLAY_AT, PLAY_AT, 3000)
    shot(page, "play-start-%s.png" % tag)
    fps = page.evaluate(FPS)
    page.wait_for_timeout(1500)
    shot(page, "play-end-%s.png" % tag)
    page.close()
    OUT["playback_" + tag] = fps
    print("playback %s: %s" % (tag, json.dumps(fps)), flush=True)
    return fps


def db():
    conn = sqlite3.connect("file:%s?mode=ro" % _page.HISTORY.as_posix(), uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def expected_vehicles(conn, at):
    """What the map may draw at `at` under the as-of rule, from the database alone.
    Tankers: a run with a pickup recorded by `at` whose own row is not yet recorded (it is written at arrival).
    Trucks: departure recorded by `at`; still on the road until the recorded arrival, or the planned one while
    the arrival is not recorded. Export trucks are drawn only as far as their way out of Denmark."""
    tankers = {"tk" + r[0] for r in conn.execute(
        "SELECT DISTINCT substr(p.run_id,1,instr(p.run_id,'/')-1) FROM mc_farm_pickups p WHERE p.t_recorded<=? "
        "AND substr(p.t_pickup,1,10)=? AND NOT EXISTS (SELECT 1 FROM mc_tanker_runs r WHERE r.run_id=p.run_id "
        "AND r.t_recorded_start<=?)", (at, at[:10], at))}
    home, export = set(), set()
    for r in conn.execute(
            "SELECT s.shipment_id,t.t_planned_arrive,t.t_arrive,t.t_recorded_arrive,"
            "(SELECT channel FROM trk_deliveries d WHERE d.truck_id=s.shipment_id AND d.t_recorded<=? LIMIT 1) AS channel "
            "FROM tms_shipments s JOIN tms_stops t ON t.shipment_id=s.shipment_id AND t.stop_no=1 "
            "WHERE s.t_recorded_depart<=? AND s.t_depart<=?", (at, at, at)):
        arrive = r["t_arrive"] if r["t_recorded_arrive"] and r["t_recorded_arrive"] <= at else r["t_planned_arrive"]
        if at < arrive:
            (export if r["channel"] == "export" else home).add("tr" + r["shipment_id"])
    return tankers, home, export


def part1_history(browser):
    conn = db()
    for at in ("2026-11-03T04:10", "2026-11-03T05:30", "2026-11-03T08:40"):
        page, seen = open_page(browser, "as_of=%s&view=farms" % at, at, 3500)
        got = page.evaluate("() => ({v: (TWIN.mapVehicles || []).map(v => v.id), moves: TWIN.moves, at: TWIN.movesAt,"
                            " note: (document.querySelector('#geotk .sub') || {}).textContent})")
        api = _page.get("/api/moves?as_of=%s&days=4" % at)["data"]
        tankers, home, export = expected_vehicles(conn, at)
        page_tk = {v for v in got["v"] if v.startswith("tk")}
        page_tr = {v for v in got["v"] if v.startswith("tr")}
        left = conn.execute("SELECT COUNT(*) FROM mc_tanker_runs WHERE t_depart<=? AND t_recorded_start>?", (at, at)).fetchone()[0]
        check("history %s: the page holds the trips `moves` gives at that as_of (%d tanker runs, %d trucks), read at that time"
              % (at, len(api["tanker_runs"]), len(api["trucks"])),
              got["moves"] == {"tanker_runs": len(api["tanker_runs"]), "trucks": len(api["trucks"])} and got["at"] == at, got["moves"])
        check("history %s: tankers on the map = the runs with a pickup recorded and no arrival recorded in the database (%d; %d have left "
              "the dairy, the others have no pickup recorded yet)" % (at, len(tankers), left), page_tk == tankers and len(tankers) > 0,
              {"page": sorted(page_tk), "database": sorted(tankers)})
        check("history %s: trucks on the map = the trucks whose departure is recorded and that are not yet due or arrived (database: %d "
              "in Denmark, %d export)" % (at, len(home), len(export)), page_tr - export == home and page_tr <= home | export,
              {"page": sorted(page_tr), "database": sorted(home), "export": sorted(export)})
        if at.endswith("05:30"):
            shot(page, "history-0530-tankers-as-of.png")
            check("the tanker card says how a tanker comes to be drawn (from its first recorded pickup) and keeps the no-GPS words",
                  "first recorded pickup" in (got["note"] or "") and "no GPS" in (got["note"] or ""), got["note"])
        check("history %s: no page error, no console error" % at, not errors(seen), errors(seen)[:4] or None)
        page.close()

    # playing from 03:00: the trips in memory are never later than the clock, tankers come on at their first pickup.
    # Up to three goes: the two rules of honesty must hold in every go; that tankers are seen while playing must hold in one
    # (how far the trips in memory are behind the clock depends on how fast this machine answers; it is printed).
    start = "2026-11-03T03:00"
    late, wrong, lags, mosts, looks, end = [], [], [], [], 0, None
    for go in range(3):
        page, seen = open_page(browser, "as_of=%s&view=farms" % start, start, 3000)
        samples = page.evaluate("""async () => {const out = []; document.getElementById('simplay').click(); const t0 = performance.now(), c0 = TWIN.clock;
          while (performance.now() - t0 < 12000 && TWIN.clock - c0 < 215) {await new Promise(r => setTimeout(r, 120));
            out.push({clock: Math.floor(TWIN.clock), moves_at: TWIN.movesAt, v: (TWIN.mapVehicles || []).map(v => v.id)})}
          document.getElementById('simplay').click(); return out}""")
        page.wait_for_function("TWIN.ready && !TWIN.busy && document.body.dataset.twinState === 'ready'", timeout=120000)
        page.wait_for_timeout(1500)
        end = page.evaluate("() => ({at: TWIN.as_of, moves_at: TWIN.movesAt, v: (TWIN.mapVehicles || []).map(v => v.id)})")
        lag, most = 0, 0
        for s in samples:
            at = s["moves_at"]
            m = page.evaluate("s => TWIN.w1.minute(s)", at)
            if m > s["clock"]:
                late.append(s)
            lag = max(lag, s["clock"] - m)
            tankers, home, export = expected_vehicles(conn, at)
            most = max(most, len([v for v in s["v"] if v.startswith("tk")]))
            if not set(s["v"]) <= tankers | home | export:
                wrong.append({"moves_at": at, "not_in_database": sorted(set(s["v"]) - tankers - home - export)})
        looks += len(samples)
        lags.append(lag)
        mosts.append(most)
        tankers, home, export = expected_vehicles(conn, end["at"])
        check("go %d, paused at %s: one exact read at that time; the map's vehicles equal the database at that time" % (go + 1, end["at"]),
              end["moves_at"] == end["at"] and {v for v in end["v"] if v.startswith("tk")} == tankers
              and {v for v in end["v"] if v.startswith("tr")} - export == home,
              {"page": sorted(end["v"]), "tankers": sorted(tankers), "trucks": sorted(home)})
        page.close()
        if most >= 3:
            break
    check("playing from 03:00 at 1 h/s (%d looks in %d go(es)): the trips in memory are never later than the clock (behind it by at most %s "
          "simulated minutes)" % (looks, len(lags), lags), looks > 10 and not late, {"late": late[:3], "lag_minutes": lags})
    check("while playing every vehicle on the map has its record in the database by the time of the trips in memory; "
          "tankers came on during play (most at once, per go: %s)" % mosts, not wrong and max(mosts) >= 3, wrong[:3])

    page, seen = open_page(browser, "as_of=%s&view=farms" % PLAY_AT, PLAY_AT, 3000)
    fps = page.evaluate(FPS)
    OUT["playback"] = fps
    check("playback at 1 h/s from 3 Nov 05:30 (ten tankers on the road) stays smooth: %d frames per second, longest frame %d ms"
          % (fps["fps"], fps["longest_ms"]), fps["visible"] == "visible" and fps["fps"] >= 15 and fps["clock_minutes_advanced"] >= 400, fps)
    check("playing: no page error, no console error", not errors(seen), errors(seen)[:4] or None)
    page.close()
    conn.close()


CARDS = """() => {const vis = e => {const s = getComputedStyle(e); return s.display !== 'none' && s.visibility !== 'hidden' && +s.opacity > 0.05},
    box = e => {const r = (e.firstChild || e).getBoundingClientRect(); return {left: r.left, top: r.top, right: r.right, bottom: r.bottom}},
    marked = [...document.querySelectorAll('.geolb')].filter(e => [...e.querySelectorAll('.geoal.on')].some(a => /packs/.test(a.textContent))),
    one = id => {const e = document.getElementById(id); return e && vis(e) && e.getBoundingClientRect().width > 1 ? box({firstChild: e}) : null},
    dairy = document.querySelector('.geolb.geodairy'), room = TWIN.w1.room();
  return {on: !!(TWIN.ly && TWIN.ly.on), marked: marked.length,
    cards: TWIN.ly.badges().filter(b => b.shown).map(b => ({name: b.id, packs: b.packs, text: b.text,
      box: {left: b.rect[0], top: b.rect[1], right: b.rect[2], bottom: b.rect[3]}})),
    atIcon: TWIN.ly.atIcon(),
    others: {dairy: dairy && vis(dairy) ? box(dairy) : null, key: one('geokey'), clock: one('simrclock'), note: one('geonote')},
    room: {left: room.left, top: room.top, right: room.right, bottom: room.bottom}, window: [innerWidth, innerHeight], w1: TWIN.w1cards}}"""

OPEN_CARDS = """() => [...document.querySelectorAll('.micard[data-mi]')].filter(e => e.style.visibility === 'visible').map(e => {
    const r = e.getBoundingClientRect(); return {id: e.getAttribute('data-mi'), text: (e.innerText || '').replace(/\\s+/g, ' '), box: {left: r.left, top: r.top, right: r.right, bottom: r.bottom}}})"""


def cross(a, b, slack=0.5):
    return a["left"] < b["right"] - slack and a["right"] > b["left"] + slack and a["top"] < b["bottom"] - slack and a["bottom"] > b["top"] + slack


def part2_customers(browser, run):
    notice_lots = sum((_page.get("/api/scope?run=%s&as_of=%s&trigger=%s" % (run, ALARM_AT, SAMPLE))["data"][k]
                       for k in ("affected", "uncertain", "suspect")), [])
    notice = _page.get("/api/notice?run=%s&as_of=%s&lots=%s" % (run, ALARM_AT, ",".join(notice_lots)))["data"]
    want = sorted(c["packs"] for c in notice["customers"] if c["packs"] > 0)
    for size in SIZES:
        s = tag_of(size)
        page, seen = open_page(browser, "run=%s&as_of=%s&view=customers" % (run, ALARM_AT), ALARM_AT, 4500, size=size)
        got = page.evaluate(CARDS)
        shot(page, "customers-%s-check.png" % s)
        cards, room = got["cards"], got["room"]
        pairs = [(a["name"], b["name"]) for i, a in enumerate(cards) for b in cards[i + 1:] if cross(a["box"], b["box"])]
        cut = [c["name"] for c in cards if c["box"]["left"] < max(0, room["left"]) - 1 or c["box"]["top"] < room["top"] - 1
               or c["box"]["right"] > min(size[0], room["right"]) + 1 or c["box"]["bottom"] > min(size[1], room["bottom"]) + 1]
        under = [(c["name"], k) for c in cards for k, o in got["others"].items() if o and cross(c["box"], o)]
        check("customers after alarm A at %s: no two badges overlap (%d badges placed of %d marked)" % (s, len(cards), got["marked"]),
              len(cards) >= 2 and not pairs, pairs or [c["name"] for c in cards])
        check("customers after alarm A at %s: no badge is cut by the window or the bands, none lies under the dairy's label, the key or the clock"
              % s, not cut and not under, {"cut": cut, "under": under})
        shown = sorted(c["packs"] for c in cards)
        check("customers after alarm A at %s: every customer of /api/notice (%d, with its packs) has a badge on the first screen with its packs "
              "(%d badges, %d of them drawn at their icon for want of room)" % (s, len(want), len(cards), len(got["atIcon"])),
              shown == want and got["marked"] == len(want) and all(re.sub(r"\D", "", c["text"]) == str(c["packs"]) for c in cards),
              {"page": shown, "api": want, "texts": [c["text"] for c in cards][:3]})
        covered, wrongcard, ncards = [], [], []
        for c in cards:
            page.keyboard.press("Escape")
            page.wait_for_timeout(400)
            page.locator('.ly-badge[data-ly-id="%s"] .ly-fig' % c["name"]).first.click(timeout=5000)
            page.wait_for_timeout(900)
            opened = page.evaluate(OPEN_CARDS)
            ncards.append(len(opened))
            if len(opened) != 1:
                wrongcard.append((c["name"], len(opened)))
                continue
            now = {b["id"]: b for b in page.evaluate("() => TWIN.ly.badges().filter(b => b.shown)")}
            hits = [i for i, b in now.items() if i != c["name"] and cross(opened[0]["box"], {"left": b["rect"][0], "top": b["rect"][1], "right": b["rect"][2], "bottom": b["rect"][3]})]
            if hits:
                covered.append((c["name"], hits))
        page.keyboard.press("Escape")
        check("customers after alarm A at %s: a click on each badge opens exactly one card, and the open card covers no other badge" % s,
              not wrongcard and not covered, {"cards_open": wrongcard, "covers": covered[:4]})
        check("customers after alarm A at %s: no page error, no console error" % s, not errors(seen), errors(seen)[:4] or None)
        page.close()


VATS = """() => {const vis = e => {const s = getComputedStyle(e); return s.display !== 'none' && s.visibility !== 'hidden' && +s.opacity > 0.05 && !e.classList.contains('cull')},
    box = e => {const r = e.getBoundingClientRect(); return {left: r.left, top: r.top, right: r.right, bottom: r.bottom}},
    range = e => {const g = document.createRange(); g.selectNodeContents(e); const r = g.getBoundingClientRect(); return {left: r.left, top: r.top, right: r.right, bottom: r.bottom}},
    labels = [...document.querySelectorAll('.simc.lb')], icon = p => document.querySelector('#simmap g.pl[transform^="translate(' + p[0] + ' ' + p[1] + ')"]'),
    named = t => labels.find(e => e.textContent.trim().startsWith(t)), badge = document.querySelector('.csbadge[data-cs="PAST"]'), out = {vats: [], things: {}};
  labels.filter(e => e.classList.contains('w1vat')).forEach(e => out.vats.push({text: e.textContent, shown: vis(e), box: range(e)}));
  [['pasteuriser icon', icon(TWIN.w1.geom.PAST)], ['brine baths icon', icon(TWIN.w1.geom.BRINE)], ['pasteuriser label', named('Pasteuriser')], ['brine baths label', named('Brine baths')],
   ['pasteuriser record badge', badge]].forEach(q => {if (q[1] && (q[1].namespaceURI.indexOf('svg') >= 0 || vis(q[1]))) out.things[q[0]] = q[0].endsWith('label') ? range(q[1]) : box(q[1])});
  return out}"""


def part2_vats(browser):
    conn = db()
    row = conn.execute("SELECT make_lot_id,t_start FROM mes_make_orders WHERE vat_id='VAT-4' AND t_recorded_start<=? AND t_start<=? "
                       "AND (t_end>? OR t_end IS NULL) ORDER BY t_start DESC LIMIT 1", (VAT_AT, VAT_AT, VAT_AT)).fetchone()
    conn.close()
    for view in ("cheese", "halls"):
        for size in SIZES:
            s = tag_of(size)
            page, seen = open_page(browser, "as_of=%s&view=%s" % (VAT_AT, view), VAT_AT, 3000, need_map=False, size=size)
            got = page.evaluate(VATS)
            shot(page, "%s-%s-check.png" % (view, s))
            shown = [v for v in got["vats"] if v["shown"]]
            hits = [(v["text"][:12], k) for v in shown for k, o in got["things"].items() if cross(v["box"], o)]
            own = [(a["text"][:12], b["text"][:12]) for i, a in enumerate(shown) for b in shown[i + 1:] if cross(a["box"], b["box"])]
            check("%s at %s: no vat label crosses the pasteuriser, its record badge or the brine baths (drawing or label), nor another vat label "
                  "(%d of %d vat labels shown; compared with: %s)" % (view, s, len(shown), len(got["vats"]), ", ".join(sorted(got["things"]))),
                  len(got["vats"]) == 8 and len(got["things"]) >= 4 and not hits and not own, {"hits": hits, "own": own})
            if view == "cheese":
                v4 = [v for v in shown if v["text"].startswith("Vat 4")]
                gaps = {"to pasteuriser, px": round(v4[0]["box"]["left"] - got["things"]["pasteuriser icon"]["right"], 1),
                        "to brine baths, px": round(got["things"]["brine baths icon"]["left"] - v4[0]["box"]["right"], 1)} if v4 else None
                check("cheese at %s: all eight vat labels are shown, and vat 4's is the make-lot of the database (%s since %s), words unchanged; "
                      "room left beside it: %s" % (s, row["make_lot_id"], row["t_start"][11:16], gaps),
                      len(shown) == 8 and v4 and (row["make_lot_id"] + " · since " + row["t_start"][11:16]) in v4[0]["text"], [v["text"][:40] for v in shown])
            check("%s at %s: no page error, no console error" % (view, s), not errors(seen), errors(seen)[:4] or None)
            page.close()


COLD = """() => {const box = e => {const r = e.getBoundingClientRect(); return {left: r.left, top: r.top, right: r.right, bottom: r.bottom}},
    q = s => document.querySelector(s), back = q('#simmap .w1back'), plate = q('#simmap .geoplate'), COLD = TWIN.w1.geom.COLD, DOCK = TWIN.w1.geom.DOCK,
    cold = q('#simmap rect[x="' + COLD[0] + '"][y="' + COLD[1] + '"]'), dock = q('#simmap rect[x="' + DOCK[0] + '"][y="' + DOCK[1] + '"]'),
    b = box(back), m = __GEO.map, r = m.getCanvas().getBoundingClientRect(), cs = getComputedStyle(back);
  const under = m.queryRenderedFeatures([[b.left - r.left, b.top - r.top], [b.right - r.left, b.bottom - r.top]]).filter(f => f.layer.type === 'symbol');
  return {back: b, cold: box(cold), dock: box(dock), display: cs.display, fill_opacity: +cs.fillOpacity, opacity: +cs.opacity, svg_opacity: +getComputedStyle(q('#simmap')).opacity,
    dairy_fill_opacity: +getComputedStyle(plate).fillOpacity, map_labels_under: [...new Set(under.map(f => f.properties.name || f.properties.ref || f.layer.id))].slice(0, 12),
    band: ((c, l) => ({x: l.right + 6, y: c.top + 10, width: c.right - l.right - 16, height: Math.max(8, document.querySelector('#simcells .simcell').getBoundingClientRect().top - c.top - 18)}))(box(cold),
      box([...document.querySelectorAll('.simc.lb')].find(e => e.textContent.trim().startsWith('Our cold store')))),
    gap: (c => ({x: c.right + 6, y: c.top + 10, width: box(dock).left - c.right - 12, height: c.bottom - c.top - 20}))(box(cold))}}"""


def darkest(page, clip):
    """The darkest pixel (its grey value times three, of 765) in one part of the page as a person sees it."""
    import io
    from PIL import Image
    img = Image.open(io.BytesIO(page.screenshot(clip=clip))).convert("L")
    return img.getextrema()[0] * 3


def part2_cold(browser):
    for size in SIZES:
        s = tag_of(size)
        page, seen = open_page(browser, "as_of=%s&view=cold" % COLD_AT, COLD_AT, 4000, size=size)
        got = page.evaluate(COLD)
        shot(page, "cold-%s-check.png" % s)
        b = got["back"]
        inside = all(b["left"] <= o["left"] + 1 and b["top"] <= o["top"] + 1 and b["right"] >= o["right"] - 1 and b["bottom"] >= o["bottom"] - 1
                     for o in (got["cold"], got["dock"]))
        check("cold at %s: the cold store and the loading dock stand on an opaque ground that covers the base map (labels of the map under it: %s)"
              % (s, ", ".join(map(str, got["map_labels_under"])) or "none at this zoom"),
              inside and got["display"] != "none" and got["fill_opacity"] == 1 and got["opacity"] == 1 and got["svg_opacity"] == 1
              and got["dairy_fill_opacity"] == 1, {k: got[k] for k in ("display", "fill_opacity", "opacity", "svg_opacity", "dairy_fill_opacity")})
        band, gap = darkest(page, got["band"]), darkest(page, got["gap"])
        check("cold at %s: no letter of a street name shows in the cold store above its pallets, nor between the cold store and the dock "
              "(darkest pixel there, red+green+blue of 765: %d and %d; a map label is under 450)" % (s, band, gap), band > 560 and gap > 560,
              {"band": got["band"], "gap": got["gap"]})
        check("cold at %s: no page error, no console error" % s, not errors(seen), errors(seen)[:4] or None)
        page.close()


def main():
    _page.server_for_this_script()
    mode = sys.argv[1] if len(sys.argv) > 1 else "check"
    with sync_playwright() as p:
        browser = p.chromium.launch(args=_page.CHROMIUM)
        run = the_run()
        OUT["run"] = run
        if mode == "shots":
            tag = sys.argv[2] if len(sys.argv) > 2 else "look"
            shots(browser, tag, run)
            (OUT_DIR / ("w1-shots-%s.json" % tag)).write_text(json.dumps(OUT, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
            browser.close()
            return 0
        parts = sys.argv[2:] or ["history", "customers", "vats", "cold"]
        if "history" in parts:
            part1_history(browser)
        if "customers" in parts:
            part2_customers(browser, run)
        if "vats" in parts:
            part2_vats(browser)
        if "cold" in parts:
            part2_cold(browser)
        browser.close()
    (OUT_DIR / "w1-check.json").write_text(json.dumps(OUT, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    ok = sum(c["pass"] for c in OUT["checks"])
    print("%d/%d passed" % (ok, len(OUT["checks"])))
    return 0 if OUT["checks"] and ok == len(OUT["checks"]) else 1


if __name__ == "__main__":
    sys.exit(main())
