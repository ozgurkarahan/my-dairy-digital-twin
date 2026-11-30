"""Lane s2: the cold store's pallets, the dock, the vehicles in the drawing, the tanker tags and temperatures.

    python -B tests/twin/page/s2_check.py

Starts nothing but the plain file server of the frozen simulator (TWIN_TEST_PORT+2, for the comparison
screenshots); the twin server must answer on TWIN_TEST_PORT (it is started when none answers, as the other
page checks do). Every number on the page is compared with the database, opened read only: the published
history, or the run's own copy. Writes s2-check.json and screenshots under tests/_out/page/s2/.
Creates two runs, named s2-tk-... and s2-al-.... Exit code 0 only when every check passes.
"""
import json
import os
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _page  # noqa: E402

OUT_DIR = _page.OUT / "s2"
OUT_DIR.mkdir(parents=True, exist_ok=True)
RUNS = Path(os.environ.get("TWIN_RUNS") or _page.RUNS)
OUT = {"console": [], "checks": [], "seen": {}}
ALARM_SAMPLE = "S-26-1159"      # alarm A: the blade swab of slicer 3, waiting at 3 Nov 15:00


def check(name, ok, detail=None):
    OUT["checks"].append({"check": name, "pass": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + ("" if detail is None else " | " + json.dumps(detail, ensure_ascii=False)[:500]),
          flush=True)


def db(path):
    conn = sqlite3.connect("file:%s?mode=ro" % Path(path).as_posix(), uri=True)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only=ON")
    return conn


# ---- what the database says at a moment (written here on purpose, not taken from the API) ----
def store(conn, at):
    """Pallets in the cold store: put away and recorded by `at`, less those whose loading is recorded."""
    rows = conn.execute(
        "SELECT h.pallet_id,h.lot_id,h.bin,h.packs,m.line_id,m.hall FROM wms_handling_units h "
        "LEFT JOIN mes_pack_runs m ON m.lot_id=h.lot_id WHERE h.t_recorded<=? AND h.t_put_away<=? AND NOT EXISTS "
        "(SELECT 1 FROM wms_pallets w WHERE w.pallet_id=h.pallet_id AND w.t_recorded<=? AND w.t_load_start<=?)",
        (at, at, at, at)).fetchall()
    held = {}
    for s in conn.execute("SELECT lot_id,status FROM erp_stock_status WHERE t_recorded<=? AND t_effective<=? "
                          "ORDER BY t_effective,t_recorded,status_id", (at, at)):
        held[s["lot_id"]] = s["status"] in ("hold", "blocked")
    return {r["pallet_id"]: dict(r, held=bool(held.get(r["lot_id"]))) for r in rows}


def trucks(conn, at):
    """Trucks loading (load start recorded, departure not yet recorded) and on the road (departure recorded, not arrived),
    with their pallets, as the records stand at `at` (lane w1: `moves` obeys as-of on the history). The arrival is the
    recorded one once it is recorded, the planned one until then; a truck's pallets are recorded at its departure."""
    loading, road, pallets = [], [], 0
    for s in conn.execute(
            "SELECT s.shipment_id,s.t_load_start,s.t_depart,s.t_recorded_plan,s.t_recorded_depart,"
            "CASE WHEN t.t_recorded_arrive<=? THEN t.t_arrive ELSE COALESCE(t.t_planned_arrive,s.t_planned_arrive) END AS arr "
            "FROM tms_shipments s LEFT JOIN tms_stops t ON t.shipment_id=s.shipment_id AND t.stop_no=1 "
            "WHERE s.t_recorded_plan<=?", (at, at)):
        left = s["t_recorded_depart"] and s["t_recorded_depart"] <= at
        if not left and s["t_load_start"] and s["t_load_start"] <= at:
            loading.append(s["shipment_id"])
        elif left and s["t_depart"] <= at < s["arr"]:
            road.append(s["shipment_id"])
            pallets += conn.execute("SELECT COUNT(*) FROM wms_pallets WHERE truck_id=? AND t_recorded<=?",
                                    (s["shipment_id"], at)).fetchone()[0]
    return {"loading": sorted(loading), "road": sorted(road), "pallets_on_road": pallets}


def tankers(conn, at):
    """Tanker runs on the road and unloading as the records stand at `at` (lane w1), with the last pickup's temperature.
    On the road: a run with a pickup recorded and no run record yet (it is written at arrival). Unloading: the run record
    is there, its end of unloading is not: the end is calculated as `moves` does (the unloading time of the latest
    finished run of the same round, never before `at`), the litres are the sum of the recorded pickups."""
    road, unloading = {}, {}
    for p in conn.execute(
            "SELECT p.run_id,f.round_id FROM mc_farm_pickups p JOIN mc_farms f ON f.farm_id=p.farm_id WHERE p.t_recorded<=? "
            "AND substr(p.t_pickup,1,10)=? AND NOT EXISTS (SELECT 1 FROM mc_tanker_runs r WHERE r.run_id=p.run_id "
            "AND r.t_recorded_start<=?) GROUP BY p.run_id", (at, at[:10], at)):
        temps = conn.execute("SELECT temp_c,litres FROM mc_farm_pickups WHERE run_id=? AND t_recorded<=? ORDER BY stop_no",
                             (p["run_id"], at)).fetchall()
        road[p["run_id"].split("/")[0]] = {"temp": temps[-1]["temp_c"], "litres": sum(t["litres"] for t in temps), "route": p["round_id"]}
    for r in conn.execute("SELECT * FROM mc_tanker_runs WHERE substr(t_depart,1,10)=? AND t_recorded_start<=? AND t_recorded_end>?",
                          (at[:10], at, at)):
        before = conn.execute("SELECT t_arrive,t_unload_end FROM mc_tanker_runs WHERE route=? AND t_recorded_end<=? AND t_arrive<? "
                              "ORDER BY t_arrive DESC LIMIT 1", (r["route"], at, r["t_arrive"])).fetchone()
        took = datetime.fromisoformat(before["t_unload_end"]) - datetime.fromisoformat(before["t_arrive"])
        end = max(datetime.fromisoformat(r["t_arrive"]) + took, datetime.fromisoformat(at) + timedelta(minutes=1))
        litres = conn.execute("SELECT SUM(litres) FROM mc_farm_pickups WHERE run_id=? AND t_recorded<=?", (r["run_id"], at)).fetchone()[0]
        unloading[r["tanker_id"]] = {"litres": litres, "arrive": r["t_arrive"], "end": end.isoformat(timespec="minutes"),
                                     "run_id": r["run_id"]}
    return {"road": road, "unloading": unloading}


def minutes(a, b):
    from datetime import datetime
    return (datetime.fromisoformat(b) - datetime.fromisoformat(a)).total_seconds() / 60


# ---- what the page shows ----
SEEN = """() => {
  const vis = e => e.style.display !== 'none', shown = e => e.style.visibility === 'visible';
  const lab = t => { const e = [...document.querySelectorAll('.simc.lb')].find(x => x.textContent.startsWith(t)); return e ? e.innerText.replace(/\\s+/g, ' ') : null };
  const k = n => { const e = document.querySelector('[data-k="' + n + '"]'); return e ? e.textContent : null };
  return {
    cold_label: lab('Our cold store'), dock_label: lab('Loading dock'), pal: k('pal'), held: k('held'), proad: k('proad'),
    held_shown: [...document.querySelectorAll('[data-hide="held"]')].some(e => e.style.display !== 'none'),
    dairy_card: (() => { const e = [...document.querySelectorAll('.geolb')].find(x => /pallets in the cold store/.test(x.textContent)); return e ? e.innerText.replace(/\\s+/g, ' ') : null })(),
    cells_display: getComputedStyle(document.getElementById('simcells')).display,
    cells_total: document.querySelectorAll('#simcells .simcell').length,
    cells: [...document.querySelectorAll('#simcells .simcell[data-f]')].map(g => ({pallet: g.dataset.pallet, lot: g.dataset.lot,
      held: !!g.dataset.held, li: g.dataset.li, title: g.querySelector('title').textContent, fill: g.firstChild.getAttribute('fill'),
      hatch: g.children[1].getAttribute('display'), cn: g.children[2].textContent, cl: g.children[3].textContent,
      amb: g.children[4].getAttribute('display'), red: g.children[5].getAttribute('display')})),
    trucks: [...document.querySelectorAll('#simtrucks g[data-tr]')].filter(vis).map(g => ({id: g.getAttribute('data-id'),
      red: g.querySelector('.trec').getAttribute('display'), amb: g.querySelector('.tamb').getAttribute('display')})),
    tanks: [...document.querySelectorAll('#simtanks g[data-tk]')].filter(vis).map(g => ({id: g.getAttribute('data-id'),
      bar: +g.querySelector('.bf').getAttribute('width'), bar_shown: g.querySelector('.bf').style.display !== 'none'})),
    tags: [...document.querySelectorAll('.simc.tag')].filter(shown).map(e => e.innerText.replace(/\\s+/g, ' ')),
    geotags: [...document.querySelectorAll('.geotag')].filter(shown).map(e => e.innerText.replace(/\\s+/g, ' ')),
    tkcard: [...document.querySelectorAll('#geotk .row')].map(e => e.innerText.replace(/\\s+/g, ' ')),
    map_tankers: (TWIN.mapVehicles || []).filter(v => v.id.startsWith('tk')).map(v => v.id.slice(2)),
    cold: TWIN.cold, status: document.getElementById('twin-status').textContent}}"""


def ready(page):
    """Records read and the map ground on. The map's tiles come from outside this machine: when they are slow,
    the page is loaded again (three tries)."""
    for attempt in range(3):
        page.wait_for_function("window.TWIN && TWIN.ready && !TWIN.busy", timeout=180000)
        try:
            page.wait_for_function("window.__GEO && __GEO.on", timeout=60000)
            break
        except Exception:
            if attempt == 2:
                raise
            print("map ground not on after 60 s: loading the page again", flush=True)
            page.reload()
    page.wait_for_timeout(2500)


def jump(page, at):
    """The clock as a person sets it: the helper opens the clock's box on the new layout."""
    _page.jump(page, at)
    page.wait_for_timeout(1500)


def shot(page, name):
    page.screenshot(path=str(OUT_DIR / name))


def cells_against(seen, want, at, what, label=True):
    cells = {c["pallet"]: c for c in seen["cells"]}
    check("%s %s: the cold-store label and the filled cells show the database's %d pallets"
          % (what, at, len(want)), seen["pal"] == str(len(want)) and len(seen["cells"]) == len(want)
          and set(cells) == set(want) and seen["cells_display"] != "none"
          and (not label or (seen["cold_label"] or "").startswith("Our cold store %d pallets" % len(want))),
          {"label": seen["cold_label"], "cells": len(seen["cells"]), "database": len(want), "grid": seen["cells_total"],
           "display": seen["cells_display"]})
    wrong = []
    for pid, w in want.items():
        c = cells.get(pid)
        line = (w["line_id"] or "").replace("LN-", "")
        title = "%s · line %s · hall %s%s · bin %s · pallet %s" % (w["lot_id"], line, w["hall"], " · held" if w["held"] else "",
                                                                   w["bin"], pid)
        if not c or c["lot"] != w["lot_id"] or c["cl"] != w["lot_id"] or c["cn"] != line or c["title"] != title \
                or c["fill"] != {"A": "#0F6CBD", "B": "#5BA3E6"}[w["hall"]] or c["held"] != w["held"] \
                or (c["hatch"] == "inline") != w["held"]:
            wrong.append({"pallet": pid, "page": c, "database": title})
    check("%s %s: each cell carries its pallet's lot, line, hall colour, bin and hold as in the database" % (what, at),
          not wrong, wrong[:3])


_page.server_for_this_script()
_page.files_for_this_script(_page.DECK_PORT, _page.ROOT / "deck")
hist = db(_page.HISTORY)
with sync_playwright() as p:
    b = p.chromium.launch(args=_page.CHROMIUM)
    page = b.new_page(viewport={"width": 1600, "height": 1000})
    page.on("pageerror", lambda e: OUT["console"].append("pageerror " + str(e)))
    page.on("console", lambda m: OUT["console"].append(m.text) if m.type == "error" else None)

    # ---- history, the cold store and the dock (view cold), four clock times ----
    first = True
    for at in ("2026-11-01T15:00", "2026-11-02T04:45", "2026-11-03T05:30", "2026-11-03T22:45"):
        if first:
            page.goto(_page.with_layout(_page.PAGE + "?as_of=%s&view=cold" % at))
            ready(page)
            first = False
        else:
            jump(page, at)
        seen = page.evaluate(SEEN)
        OUT["seen"]["cold " + at] = {k: v for k, v in seen.items() if k != "cells"}
        cells_against(seen, store(hist, at), at, "history")
        check("history %s: no pallet is held and no '· N held' shows (no alarm in the history)" % at,
              seen["held"] == "0" and not seen["held_shown"] and not any(c["held"] for c in seen["cells"]), seen["held"])
        tr = trucks(hist, at)
        check("history %s: 'pallets on the road' equals the database (%d pallets on %d trucks)"
              % (at, tr["pallets_on_road"], len(tr["road"])),
              seen["proad"] == format(tr["pallets_on_road"], ",") and "pallets on the road" in (seen["dock_label"] or ""),
              {"dock": seen["dock_label"], "dairy card": seen["dairy_card"]})
        check("history %s: the trucks at the dock in the drawing are the %d loading in the database" % (at, len(tr["loading"])),
              sorted(t["id"] for t in seen["trucks"]) == tr["loading"], {"page": seen["trucks"], "database": tr["loading"]})
        tk = tankers(hist, at)
        bars = {t["id"]: t["bar"] for t in seen["tanks"]}
        want = {i: 120 * minutes(u["arrive"], at) / minutes(u["arrive"], u["end"]) for i, u in tk["unloading"].items()}
        check("history %s: the tankers at the intake bays are the %d unloading in the database, each with its unload bar"
              % (at, len(want)), set(bars) == set(want) and all(abs(bars[i] - want[i]) < 0.2 for i in want)
              and all(t["bar_shown"] for t in seen["tanks"]), {"page": bars, "database": want})
        if tr["loading"]:
            check("history %s: each truck at the dock has its tag 'loading for ...' in the drawing" % at,
                  sum(t.startswith("loading for") for t in seen["tags"]) == len(tr["loading"]), seen["tags"])
        if at in ("2026-11-01T15:00", "2026-11-03T05:30"):
            shot(page, "cold-store-pallets-twin.png" if at.endswith("15:00") else "trucks-at-the-dock-twin.png")

    # ---- history, inside the dairy (view cheese): the tanker at its intake bay with its bar and its tag ----
    for at in ("2026-11-03T05:30", "2026-11-02T05:00", "2026-10-27T05:10"):
        jump(page, at)
        if at.endswith("05:30"):
            page.evaluate("__GEO.go('cheese', true)")
            page.wait_for_timeout(2500)
        seen = page.evaluate(SEEN)
        tk = tankers(hist, at)
        bars = {t["id"]: t["bar"] for t in seen["tanks"]}
        want = {i: 120 * minutes(u["arrive"], at) / minutes(u["arrive"], u["end"]) for i, u in tk["unloading"].items()}
        tags_ok = all(any(t.startswith(i) and format(u["litres"], ",") + " L" in t for t in seen["tags"])
                      for i, u in tk["unloading"].items())
        check("history %s, inside the dairy: %d tanker(s) at the intake bays with unload bar and tag (id, recorded litres), as the database"
              % (at, len(want)), want and set(bars) == set(want) and all(abs(bars[i] - want[i]) < 0.2 for i in want) and tags_ok,
              {"page": bars, "tags": seen["tags"], "database": {i: (round(want[i], 1), u["litres"]) for i, u in tk["unloading"].items()}})
        if at.endswith("05:30"):
            shot(page, "vehicles-in-dairy-drawing-twin.png")
    page.evaluate("__GEO.go('cold', true)")
    page.wait_for_timeout(2000)

    # ---- follow a lot in the store: amber cells; click a cell: that lot is followed ----
    jump(page, "2026-11-01T20:00")
    want = store(hist, "2026-11-01T20:00")
    lot = "L263053A"
    cell = page.evaluate("""lot => {const g = document.querySelector('#simcells .simcell[data-lot="' + lot + '"]');
      if (!g) return null; const r = g.getBoundingClientRect(); return {x: r.left + r.width / 2, y: r.top + r.height / 2}}""", lot)
    if cell:
        page.mouse.click(cell["x"], cell["y"])
        page.wait_for_function("id => TWIN.selected === id", arg=lot, timeout=60000)
        page.wait_for_timeout(1200)
    seen = page.evaluate(SEEN)
    amber = sorted(c["pallet"] for c in seen["cells"] if c["amb"] == "inline")
    check("click on a pallet cell follows its lot, and the lot's pallets in the store get the amber outline (%s)" % lot,
          bool(cell) and amber == sorted(pid for pid, w in want.items() if w["lot_id"] == lot) and len(amber) > 0,
          {"amber": len(amber), "database": sum(1 for w in want.values() if w["lot_id"] == lot)})
    shot(page, "cold-store-follow-twin.png")

    # ---- a truck in the drawing: a click follows its biggest lot; the truck then has the amber frame and tag ----
    at = "2026-11-03T05:30"
    jump(page, at)
    truck = trucks(hist, at)["loading"][0]
    # lane w1: a truck's pallets are recorded at its departure, so at `at` the database may hold none for a truck at the dock
    big = hist.execute("SELECT lot_id,SUM(packs) AS p FROM wms_pallets WHERE truck_id=? AND t_recorded<=? GROUP BY lot_id ORDER BY p DESC,lot_id",
                       (truck, at)).fetchone()
    selected_before = page.evaluate("TWIN.selected")
    box = page.evaluate("""id => {const g = document.querySelector('#simtrucks g[data-id="' + id + '"]'); if (!g) return null;
      const r = g.getBoundingClientRect(); return {x: r.left + r.width / 2, y: r.top + r.height / 2, w: r.width, h: r.height}}""", truck)
    followed = None
    for dx, dy in ((0, 0), (-0.2, 0), (0.2, 0.1), (0, 0.2), (-0.3, 0.2), (0.3, -0.1)):
        if not box:
            break
        page.mouse.click(box["x"] + dx * box["w"], box["y"] + dy * box["h"])
        page.wait_for_timeout(1500)
        followed = page.evaluate("TWIN.selected")
        if followed and big:
            break
    seen = page.evaluate(SEEN)
    mine = [t for t in seen["trucks"] if t["id"] == truck]
    if big:
        n_pal = -(-big["p"] // 1200)
        tag = "carries %s: %d pallet%s" % (big["lot_id"], n_pal, "" if n_pal == 1 else "s")
        check("click on truck %s in the drawing follows its biggest lot in the database (%s); the truck gets the amber frame and '%s'"
              % (truck, big["lot_id"], tag), followed == big["lot_id"] and mine and mine[0]["amb"] == "inline" and tag in seen["tags"],
              {"followed": followed, "truck": mine, "tags": seen["tags"]})
    else:
        check("truck %s at the dock at %s: the database holds no pallet of it yet (they are recorded at its departure), so a click on it "
              "follows no lot (the lot followed before stays: %s), it has no amber frame, and its tag says only 'loading for ...'"
              % (truck, at, selected_before), bool(box) and followed == selected_before and mine and mine[0]["amb"] == "none"
              and all(t.startswith("loading for") and "pallets" not in t for t in seen["tags"] if t.startswith("loading")),
              {"followed": followed, "truck": mine, "tags": seen["tags"]})
    shot(page, "trucks-in-the-drawing-twin.png")

    # ---- history, the map (view farms): tanker tags without the pointer, the tanker card's temperatures ----
    for at in ("2026-11-02T03:30", "2026-11-03T05:30", "2026-10-27T06:00"):
        if at.endswith("03:30"):
            page.goto(_page.with_layout(_page.PAGE + "?as_of=%s&view=farms" % at))
            ready(page)
        else:
            jump(page, at)
        page.mouse.move(5, 5)
        page.wait_for_timeout(600)
        seen = page.evaluate(SEEN)
        OUT["seen"]["farms " + at] = {k: v for k, v in seen.items() if k != "cells"}
        tk = tankers(hist, at)
        ids = [t.split(" ")[0] for t in seen["geotags"] if t.startswith("T-")]
        check("history %s: tanker tags show without the pointer, each a tanker on the road in the database (%d of %d placed)"
              % (at, len(ids), len(tk["road"])), ids and set(ids) <= set(tk["road"]) and sorted(seen["map_tankers"]) == sorted(tk["road"]),
              {"tags": seen["geotags"], "database": sorted(tk["road"])})
        rows, bad = {r.split(" ")[0]: r for r in seen["tkcard"]}, []
        for i, w in tk["road"].items():
            text = "%s L collected so far · %s" % (format(w["litres"], ","),
                                                  "%.1f °C at the last pickup" % w["temp"] if w["litres"] else "tank empty")
            if text not in rows.get(i, ""):
                bad.append({"tanker": i, "page": rows.get(i), "database": text})
        check("history %s: the tanker card's rows give the recorded litres and the last pickup's temperature, or 'tank empty'" % at,
              rows and not bad, bad[:3] or list(rows.values())[:2])
        if at.endswith("03:30"):
            shot(page, "vehicle-tags-always-on-twin.png")

    # ---- the tanker's click card at the dairy: the intake temperature (click it on the road, then let it arrive) ----
    run = hist.execute("SELECT r.*,(SELECT value FROM mc_intake_tests t WHERE t.run_id=r.run_id AND t.test='temperature') AS temp, "
                       "(SELECT t_recorded FROM mc_intake_tests t WHERE t.run_id=r.run_id AND t.test='temperature') AS t_temp "
                       "FROM mc_tanker_runs r WHERE r.run_date='2026-11-03' ORDER BY r.t_arrive LIMIT 1").fetchone()
    jump(page, run["t_arrive"][:11] + "04:50")
    pt = page.evaluate("""id => {const v = (TWIN.mapVehicles || []).find(x => x.id === 'tk' + id); if (!v) return null;
      const m = __GEO.map, q = m.project(v.p), r = m.getCanvas().getBoundingClientRect(); return {x: r.left + q.x, y: r.top + q.y}}""",
                       run["tanker_id"])
    card = None
    if pt:
        page.mouse.move(pt["x"] - 30, pt["y"] - 30)
        page.mouse.move(pt["x"], pt["y"], steps=4)
        page.mouse.click(pt["x"], pt["y"])
        page.wait_for_timeout(800)
        jump(page, run["t_arrive"][:11] + "05:20")
        card = page.evaluate("""() => {const c = [...document.querySelectorAll('body *')].filter(x => /Milk tanker T-/.test(x.innerText || '') &&
          /Left the dairy/.test(x.innerText || '') && getComputedStyle(x).display !== 'none').map(x => x.innerText.replace(/\\s+/g, ' '));
          c.sort((a, b) => a.length - b.length); return c[0] || null}""")
    check("tanker %s at the dairy: its card says 'Milk at %.1f °C on arrival', the run's intake test in the database"
          % (run["tanker_id"], run["temp"]), card and "Milk at %.1f °C on arrival" % run["temp"] in card, card)
    shot(page, "tanker-temperature-lines-twin.png")

    # ---- the drawn ground: tanker backing out and fading, trucks on their lanes ----
    at = "2026-11-03T06:00"
    page.goto(_page.with_layout(_page.PAGE + "?as_of=%s&view=whole&ground=drawn" % at))
    page.wait_for_function("window.TWIN && TWIN.ready && !TWIN.busy", timeout=180000)
    page.wait_for_timeout(2000)
    seen = page.evaluate(SEEN)
    tr = trucks(hist, at)
    check("drawn ground %s: the trucks in the drawing are the database's %d loading and %d on the road"
          % (at, len(tr["loading"]), len(tr["road"])), sorted(t["id"] for t in seen["trucks"]) == sorted(tr["loading"] + tr["road"]),
          {"page": sorted(t["id"] for t in seen["trucks"]), "database": sorted(tr["loading"] + tr["road"])})
    shot(page, "drawn-ground-vehicles-twin.png")
    road_tags = page.evaluate("""() => [...document.querySelectorAll('.simc.tag')].map(e => e.innerText.replace(/\\s+/g, ' ')).filter(t => /^to the /.test(t))""")
    want_tags = []
    for sid in tr["road"]:
        n = hist.execute("SELECT COUNT(*),COUNT(DISTINCT lot_id) FROM wms_pallets WHERE truck_id=?", (sid,)).fetchone()
        ch = hist.execute("SELECT DISTINCT channel FROM trk_deliveries WHERE truck_id=?", (sid,)).fetchone()[0]
        want_tags.append("%s · %d pallets · %d lot%s" % ({"retailer": "to the retailer", "wholesaler": "to the wholesaler",
                         "manufacturer": "to the food manufacturer", "export": "to the importer abroad"}[ch], n[0], n[1],
                         "" if n[1] == 1 else "s"))
    check("drawn ground %s: each truck on the road carries the tag text 'to the ... · N pallets · n lots' of the database "
          "(the text; the drawing shows a tag only where it has room)" % at, sorted(road_tags) == sorted(want_tags),
          {"page": sorted(road_tags), "database": sorted(want_tags)})
    done = hist.execute("SELECT tanker_id,t_unload_end FROM mc_tanker_runs WHERE run_date='2026-11-03' AND t_unload_end IS NOT NULL "
                        "ORDER BY t_unload_end LIMIT 1").fetchone()
    at10 = "%s%02d:%02d" % (done["t_unload_end"][:11], *divmod(int(done["t_unload_end"][11:13]) * 60 + int(done["t_unload_end"][14:16]) + 10, 60))
    jump(page, at10)
    fade = page.evaluate("""id => {const g = [...document.querySelectorAll('#simtanks g[data-id="' + id + '"]')].find(
      g => g.style.display !== 'none' && !g.hasAttribute('data-tk')); return g ? +g.style.opacity : null}""", done["tanker_id"])
    check("drawn ground %s: tanker %s, 10 minutes after its recorded end of unloading, backs out and fades (opacity 0.67)"
          % (at10, done["tanker_id"]), fade is not None and abs(fade - 0.67) < 0.02, fade)

    # ---- a run: the tankers on the road at 05:30 (the defect of 16 November: none was drawn) ----
    name, _ = _page.fresh_run("s2-tk", "2026-11-03T05:00")
    _page.post("advance", {"run": name, "as_of": "2026-11-03T05:30"})   # the page no longer advances a run from the address
    page.goto(_page.with_layout(_page.PAGE + "?run=%s&as_of=2026-11-03T05:30&view=farms" % name))
    ready(page)
    page.wait_for_function("TWIN.as_of === '2026-11-03T05:30' && !TWIN.busy", timeout=180000)
    page.wait_for_timeout(1500)
    seen = page.evaluate(SEEN)
    OUT["seen"]["run 05:30"] = {k: v for k, v in seen.items() if k != "cells"}
    tk = tankers(hist, "2026-11-03T05:30")
    rdb = db(RUNS / name / "run.sqlite")
    picked = sorted(r[0] for r in rdb.execute(
        "SELECT DISTINCT substr(run_id,1,6) FROM mc_farm_pickups p WHERE substr(t_pickup,1,10)='2026-11-03' AND NOT EXISTS "
        "(SELECT 1 FROM mc_tanker_runs r WHERE r.run_id=p.run_id)"))
    check("run at 05:30: the map draws the tankers on the road: the %d the run copy knows by their pickups, "
          "the same as the history's run records at that minute" % len(picked),
          sorted(seen["map_tankers"]) == picked == sorted(tk["road"]) and len(picked) > 0,
          {"page": sorted(seen["map_tankers"]), "run copy": picked, "history": sorted(tk["road"])})
    cells_against(seen, store(rdb, "2026-11-03T05:30"), "2026-11-03T05:30", "run", label=False)
    shot(page, "run-tankers-0530-twin.png")
    rdb.close()

    # ---- a run with the alarm: before the lab e-mail no pallet is held; after, the held pallets are marked ----
    at = "2026-11-03T15:00"
    name, _ = _page.fresh_run("s2-al", at)
    page.goto(_page.with_layout(_page.PAGE + "?run=%s&as_of=%s&view=cold" % (name, at)))
    ready(page)
    seen = page.evaluate(SEEN)
    rdb = db(RUNS / name / "run.sqlite")
    cells_against(seen, store(rdb, at), at, "run before the e-mail")
    check("run before the lab e-mail: no held pallet, no red outline, no '· N held'",
          seen["held"] == "0" and not seen["held_shown"] and not any(c["held"] or c["red"] == "inline" for c in seen["cells"]),
          {"label": seen["cold_label"]})
    shot(page, "cold-store-before-alarm-twin.png")
    _page.post("intake", {"run": name, "as_of": at, "email": _page.EMAIL % ALARM_SAMPLE})
    page.goto(_page.with_layout(_page.PAGE + "?run=%s&as_of=%s&view=cold" % (name, at)))
    ready(page)
    seen = page.evaluate(SEEN)
    OUT["seen"]["run after alarm"] = {k: v for k, v in seen.items() if k != "cells"}
    want = store(rdb, at)
    api = _page.get("/api/cold-pallets?run=%s&as_of=%s" % (name, at))["data"]
    scope = _page.get("/api/scope?run=%s&as_of=%s&trigger=%s" % (name, at, ALARM_SAMPLE))["data"]
    recalled = set(scope.get("affected", [])) | set(scope.get("uncertain", [])) | set(scope.get("suspect", []))
    n_held = sum(1 for w in want.values() if w["held"])
    cells_against(seen, want, at, "run after the e-mail")
    check("run after the lab e-mail: the held pallets are hatched red and counted: %d in the run's database, the API and the label"
          % n_held, n_held > 0 and api["held"] == n_held and seen["held"] == str(n_held) and seen["held_shown"]
          and sum(1 for c in seen["cells"] if c["held"] and c["hatch"] == "inline") == n_held
          and "· %d held" % n_held in (seen["cold_label"] or ""), {"label": seen["cold_label"], "api": api["held"], "database": n_held})
    red = sorted(c["pallet"] for c in seen["cells"] if c["red"] == "inline")
    check("run after the lab e-mail: red outline on the pallets of the lots in the calculated scope",
          red == sorted(pid for pid, w in want.items() if w["lot_id"] in recalled) and len(red) > 0,
          {"page": len(red), "scope lots in the store": sorted({w["lot_id"] for w in want.values() if w["lot_id"] in recalled})})
    per_lot = {}
    for lot in sorted({w["lot_id"] for w in want.values()}):
        one = _page.get("/api/cold-store?run=%s&as_of=%s&lot=%s" % (name, at, lot))["data"]
        per_lot[lot] = sorted((x["pallet_id"], x["stock_type"]) for x in one["pallets_in_cold_store"])
    whole = {}
    for x in api["pallets"]:
        whole.setdefault(x["lot_id"], []).append((x["pallet_id"], x["stock_type"]))
    check("the whole-store read agrees with the per-lot read (cold-store) for every lot in the store, pallet by pallet",
          {k: sorted(v) for k, v in whole.items()} == per_lot, {"lots": len(per_lot)})
    shot(page, "cold-store-after-alarm-twin.png")
    rdb.close()

    # ---- no console error in any view ----
    page.goto(_page.with_layout(_page.PAGE + "?as_of=2026-11-03T05:30&view=whole"))
    ready(page)
    for view in ("whole", "farms", "cheese", "halls", "cold", "customers"):
        page.evaluate("n => __GEO.go(n, true)", view)
        page.wait_for_timeout(1200)
    check("no page error or console error (every view, history and runs)", not OUT["console"], OUT["console"][:8])

    # ---- the simulator, for the eye: the same places at comparable moments ----
    sim = b.new_page(viewport={"width": 1600, "height": 1000})
    for name, query in (("cold-store-pallets-sim.png", "clock=D0T15:00&view=cold"), ("trucks-at-the-dock-sim.png", "clock=D2T05:30&view=cold"),
                        ("vehicle-tags-always-on-sim.png", "clock=D1T03:30&view=farms"),
                        ("vehicles-in-dairy-drawing-sim.png", "clock=D2T05:30&view=cheese"),
                        ("trucks-in-the-drawing-sim.png", "clock=D2T05:30&view=cold&lot=L263061A"),
                        ("tanker-temperature-lines-sim.png", "clock=D2T05:20&view=farms"),
                        ("drawn-ground-vehicles-sim.png", "clock=D2T06:00&view=whole&ground=drawn"),
                        ("cold-store-after-alarm-sim.png", "clock=D2T15:00&view=cold&alarm=A")):
        try:
            sim.goto(_page.SIMULATOR + "?" + query)
            sim.wait_for_timeout(6000)
            sim.screenshot(path=str(OUT_DIR / name))
        except Exception as e:      # the comparison picture is for the eye only
            print("simulator screenshot %s not taken: %s" % (name, e))
    b.close()
hist.close()

(OUT_DIR / "s2-check.json").write_text(json.dumps(OUT, indent=1, ensure_ascii=False), encoding="utf-8")
n_ok = sum(c["pass"] for c in OUT["checks"])
print("%d/%d passed" % (n_ok, len(OUT["checks"])))
sys.exit(0 if OUT["checks"] and n_ok == len(OUT["checks"]) else 1)
