"""The new live 3D dairy (frontend/twin-dairy.html, wave 2 of #209, checks #231): what the page draws is what the records say.

    $env:TWIN_TEST_PORT='8920'; python -B tests\\twin\\page\\dairy_check.py

Uses the twin server on TWIN_TEST_PORT (starts one when none answers, and stops it). Creates one run, dy-a-<time>, with the lab
e-mail of alarm A taken in (sample S-26-1159 at 2026-11-03T15:00). Writes dairy-check.json under tests/_out/dairy/.
Exit code 0 only when every check passes. The page's contract is the last section of frontend/twin-dairy/README.md
(window.__state with drawn and panels, __ready, __error, __info, __go, __playTo).

Each figure of the page (window.__state) is compared with the same figure worked out here, in Python, from the API's
answers (urllib): never the page against itself.
1. three clock times of the history (3 Nov 15:00, 3 Nov 05:30, 1 Nov 07:00) and a fresh run with alarm A at 15:00: tankers at
   the bays and on the road, the silos and their total, running pasteurisers, making vats, each line running, stopped or idle,
   the ripening kilograms, every pallet in its recorded aisle, bay and level and none left undrawn, pallets on hold, trucks
   loading = trailers drawn, the alarm row, counts = drawn, the figures of the panels, the reads (GET only, this server only,
   one set), no console error. A paused page asks for nothing.
2. a time after the run's cursor shows the cursor's time and writes nothing.
3. play equals a jump: __playTo from one time to another gives the state of a page opened there; the reads follow the steps.
4. Follow marks exactly one lot's pallets; the guided journey goes forward and back twice.
5. in the twin's frame (twin.html ... mode=3d&v3=dairy): the frame is twin-dairy.html, takes the twin's clock, its counts equal
   the reads; since wave 4 (#265) mode=3d without v3 also opens twin-dairy.html; the old page twin-3d.html is gone (#273); the server lets
   twin-dairy.html be framed by its own site only.
6. wave 3 of the journey (#249 to #254), in headed Edge (the eye-level scenes need a real graphics context; the software
   Chromium of the other checks takes minutes to build one): all 17 steps forward and back with `where` at every step; the figures
   of the four scenes (reception, pasteuriser, vats, slicer at 9, A1, A2) against the reads; the cold store at 10, 11 and A3
   against cold-pallets, scope and moves; &eye=0 stays on the model; Escape at a scene and at a cold step gives the live page
   back as it was; inside the twin a page with no tour has no dtour-* map layer, the journey's step 1 shows the map, Escape
   takes the layers away again (never Play).
7. the plant model in the map (#262, #263, #281), twin.html with &plant=3d in headed Edge, on the run with alarm A (16 checks, and 12 for a click on the model): the default since 25 Nov 2026; off with &plant=2d (plain and
   view=cheese: no in-map frame, no request for twin-dairy, no page error); on: the frame is ready, the drawn dairy is put away, the frame's plate
   corners (window.__inmap.plate) equal TWIN.pim.rect within 3 px at the start, after a zoom by the wheel and after a pan by the mouse (the map moved);
   the labels in the frame (DAIRY.labels.texts and window.__state.labels) show the figures worked out here from /api/dairy, silos and cold-pallets
   (each vat's make lot and litres, each line's lot and packs so far, each silo's litres, tonnes ripening, pallets in the cold store), at two zoom
   levels with no two shown labels overlapping; no switch "Drawing | 3D model" on the box's title (gone since 26 Nov 2026, issue 270;
   the drawing only by &plant=2d, where nothing is put away); following lot L263072A (&lot=) reaches the frame (its 30 pallets marked,
   the cold-store label amber) and stopping clears it; the labels alone (twin-dairy.html?labels=1) at one time; Play in the twin, on its OWN
   fresh run on this group's server (never elsewhere), 2 hours then pause: the frame's as_of and records_as_of are the twin's clock, label texts changed
   and equal the reads at the paused minute. A click on the model (#281, 12 checks): on the run with alarm A in the halls at 15:00 a line (nothing followed) opens its
   card with the running lot of /api/dairy and follows that lot at once (TWIN.selected, the drawer, the frame's amber); a pallet while another lot is followed
   shows the SSCC, lot, bin and stock type of /api/cold-pallets and one 'Follow lot' button, and the button follows it; the card stays clear of the alarm labels
   and off the drawer, follows its pallet after a wheel zoom and a mouse pan (the frame's own pick at its ring), a drag picks nothing; a vat shows its make lot
   and the plain line, no button; a station's label and an alarm label pick nothing; the empty ground and Esc close it; the full-screen 3D and the country
   view close it for good; on the history at 05:30 a truck loading shows its customer's GLN and closes after a paused jump past its recorded departure, and a
   line's card is read again after a jump back; with &plant=2d a click on a line's band still follows. DAIRY_PICK_ONLY=1 runs these 12 alone.
8. wave 4, the alarm on the model (#265 to #268), on a run with alarm A at 15:00 whose cursor is moved to 15:30 (software Chromium): the
   expected values come from alarms, scope, notice and cold-pallets fetched here at the same as_of, never from the page. The page alone at
   15:00 and 15:30: alarm_view (counts, lots by group, lines, pallets in store in total and per aisle, pallets left, customers, on the
   road, the customer list), the page's own scope and notice requests, the four labels on screen with the reads' figures, drawn.scope_pallets,
   scope_bins, scope_machines. At 12:00: no label, no red pallet, no scope and no notice request. Play from 14:00 to 15:30 equals a page
   opened there. In the map (inmap=1&rect=): the figures and no other label over an alarm label. The journey at A1 to A4: the cards'
   figures, window.__journey.alarm.source 'reads', and again with the story pack's alarm figures made wrong. A failed notice read says
   "could not be read" and shows no figure. DAIRY_W4_ONLY=1 (and DAIRY_W4_RUN=<run>, read only) runs these alone while developing.
A module that is missing (live, panels, follow, journey) makes the checks that need it FAIL; nothing is skipped.
The page is opened with still=1 and fast=1 (one frame at a time, no shadows): this machine draws in software.
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _page  # noqa: E402

OUT_DIR = _page._support.OUT_ROOT / "dairy"
OUT_DIR.mkdir(parents=True, exist_ok=True)
PAGE = _page.BASE + "/twin-dairy.html"
ALARM_AT, SAMPLE = "2026-11-03T15:00", "S-26-1159"
EARLY_AT = "2026-11-03T05:30"     # 197 pallets, 2 tankers at the bays, 10 on the road, trucks loading
MORNING_AT = "2026-11-01T07:00"   # 7 tankers at the bays, 67 pallets
PLAY_TO = "2026-11-03T08:00"      # played to from EARLY_AT
LATER = "2026-11-04T10:00"        # after the run's cursor
SIZE = (1280, 720)
MODULES = ("live", "panels", "follow", "journey")
OUT = {"checks": []}


def check(name, ok, detail=None):
    OUT["checks"].append({"name": name, "pass": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + (" | " + json.dumps(detail, ensure_ascii=False, default=str)[:700] if detail is not None else ""),
          flush=True)


def api(name, source, at, **more):
    query = dict(source, as_of=at, **more)
    return _page.get("/api/%s?%s" % (name, "&".join("%s=%s" % kv for kv in query.items())))["data"]


# ---- the same facts, worked out here from the API's answers ----
def lines_of(plant):
    by = {}
    for e in plant["equipment"]:
        lid = e.get("line_id")
        if lid and (lid not in by or (e.get("valid_from") or "") > (by[lid].get("valid_from") or "")):
            by[lid] = e
    return by


def line_states(dairy, plant, at):
    """running / stopped / idle per line: a person's production stop first, then the open pack run and its stops."""
    holds = [(e["t_event"], str(e.get("location_id") or e.get("subject_id") or "")) for e in plant["events"]
             if e["event_type"] == "production_hold"]
    out = {}
    for name, line in lines_of(plant).items():
        hall = line["hall"]
        if any(t <= at and where in (name, hall, "HALL-" + hall) for t, where in holds):
            out[name] = "stopped"
            continue
        runs = [p for p in dairy["pack_runs"] if p["line_id"] == name and p["t_start"] <= at and (p["t_end"] is None or at < p["t_end"])]
        if not runs:
            out[name] = "idle"
            continue
        run = max(runs, key=lambda p: p["t_start"])
        stopped = any(s["t_start"] <= at and (s["t_end"] is None or at < s["t_end"]) for s in run["stops"])
        out[name] = "stopped" if stopped else "running"
    return out


def open_ids(rows, key, at):
    return sorted({r[key] for r in rows if r["t_start"] <= at and (not r.get("t_end") or at < r["t_end"])})


def expected(source, at):
    """What the records say at `at`: every figure of the page, from the API alone."""
    dairy, cold = api("dairy", source, at, days=2), api("cold-pallets", source, at)
    plant, moves = api("plant", source, at, window_days=9), api("moves", source, at, days=4)
    silos, alarms = api("silos", source, at, days=2), api("alarms", source, at)
    runs = moves["tanker_runs"]

    def end(r):
        return r.get("t_unload_end") or r.get("t_unload_end_calculated") or "9999"
    at_bay = sorted(r["run_id"] for r in runs if not r.get("open") and r.get("t_arrive") and r["t_arrive"] <= at < end(r))
    on_road = sorted(r["run_id"] for r in runs if r.get("t_depart") and r["t_depart"] <= at < (r.get("t_arrive") or "9999"))
    trucks = sorted(t["truck_id"] for t in moves["trucks"] if t.get("t_load_start") and t["t_load_start"] <= at
                    and ("t_depart" in (t.get("planned") or []) or at < t["t_depart"]))
    states = line_states(dairy, plant, at)
    levels = {s["silo_id"]: s["level_litres"] for s in silos["silos"]}
    alarm = [a for a in alarms if a.get("classification") == "alarm" and a.get("t_recorded") and a["t_recorded"] <= at]
    alarm = max(alarm, key=lambda a: (a["t_recorded"], a["sample_id"])) if alarm else None
    past, vats = open_ids(dairy["pasteurisation"], "pasteuriser_id", at), open_ids(dairy["make_orders"], "vat_id", at)
    held = sorted(p["pallet_id"] for p in cold["pallets"] if p.get("stock_type") and p["stock_type"] != "unrestricted")
    counts = {"tankers_at_bay": len(at_bay), "tankers_on_road": len(on_road), "silos_holding": sum(1 for v in levels.values() if (v or 0) > 0),
              "pasteurisers_running": len(past), "vats_making": len(vats),
              "lines_running": list(states.values()).count("running"), "lines_stopped": list(states.values()).count("stopped"),
              "lines_idle": list(states.values()).count("idle"), "pallets": cold["count"], "pallets_held": len(held), "trucks_loading": len(trucks)}
    day = at[:10]
    unloaded = [r for r in runs if r.get("t_unload_end") and r["t_unload_end"][:10] == day and r["t_unload_end"] <= at]
    departed = [x for x in moves["trucks"] if "t_depart" not in (x.get("planned") or []) and x.get("t_depart") and x["t_depart"][:10] == day and x["t_depart"] <= at]
    by_aisle = {}
    for pl in cold["pallets"]:
        by_aisle[pl["aisle"]] = by_aisle.get(pl["aisle"], 0) + 1
    extra = {"received": [sum(r.get("litres") or 0 for r in unloaded), len(unloaded)], "departed": len(departed), "by_aisle": by_aisle,
             "ripening_lots": dairy["ripening"]["make_lots"], "n_past": len(set(dairy["pasteurisers"]) | {r["pasteuriser_id"] for r in dairy["pasteurisation"]}),
             "n_vats": len(set(dairy["vats"]) | {r["vat_id"] for r in dairy["make_orders"]}), "lots": cold["lots"]}
    return {"extra": extra, "counts": counts, "at_bay": at_bay, "on_road": on_road, "trucks": trucks, "lines": states, "levels": levels,
            "total": sum(v or 0 for v in levels.values()), "alarm": alarm, "pasteurisers": past, "vats": vats, "held": held,
            "ripening": dairy["ripening"]["kg"], "pallets": sorted(p["pallet_id"] for p in cold["pallets"]),
            "bins": {p["pallet_id"]: (p["aisle"], p["bay"], p["level"], p["bin"]) for p in cold["pallets"]}, "cold": cold}


# ---- the page ----
def watch(page):
    seen, asked = [], []
    page.on("pageerror", lambda e: seen.append("pageerror " + str(e)))
    page.on("console", lambda m: seen.append(m.type + " " + m.text) if m.type == "error" else None)
    page.on("request", lambda r: asked.append((r.method, r.url)))
    return seen, asked


def open_dairy(browser, query, extra="&still=1&fast=1", size=SIZE, route=None):
    """The page, ready. A software 3D context can be lost on load: one more try. `route(page)` may hold requests back or change them."""
    for attempt in (1, 2):
        page = browser.new_page(viewport={"width": size[0], "height": size[1]})
        seen, asked = watch(page)
        if route:
            route(page)
        page.goto(PAGE + "?" + query + extra)
        try:
            page.wait_for_function("window.__ready === true || window.__error", timeout=240000)
            return page, seen, asked
        except Exception as exc:                                  # noqa: BLE001
            if attempt == 2:
                raise
            print("note: the page was not ready on try 1 (%s); once more" % str(exc)[:120], flush=True)
            page.close()


def state_of(page):
    return page.evaluate("JSON.parse(JSON.stringify(window.__state || null))")


def query_of(source, at):
    return "&".join("%s=%s" % kv for kv in dict(source, as_of=at).items())


def api_names(asked):
    return [u.split("/api/")[1].split("?")[0] for m, u in asked if "/api/" in u]


READS = ("dairy", "cold-pallets", "moves", "lab", "clean-sheets", "silos", "alarms", "plant")


def facts(tag, browser, source, at, pallets=None):
    """One opening of the page at one clock time, compared with the API at that time."""
    want = expected(source, at)
    page, seen, asked = open_dairy(browser, query_of(source, at))
    error = page.evaluate("window.__error || null")
    check("%s: the page is ready, with no error message" % tag, error is None, error)
    if error is not None:
        page.close()
        return None
    s = state_of(page)
    drawn, panels = s.get("drawn"), s.get("panels")
    c = want["cold"]
    if pallets is not None:
        check("%s: the cold store holds %d pallets in the API" % (tag, pallets), c["count"] == pallets, c["count"])
    check("%s: the page's modules are all there (live, panels, follow, journey) and the page has drawn and panels" % tag,
          all(page.evaluate("m => !!(window.DAIRY && DAIRY[m])", m) for m in MODULES) and bool(drawn) and bool(panels),
          {m: page.evaluate("m => !!(window.DAIRY && DAIRY[m])", m) for m in MODULES} | {"drawn": bool(drawn), "panels": bool(panels)})
    check("%s: the clock shows the asked time and the run's own state names are there" % tag,
          s["as_of"] == at and s["run"] == source.get("run") and s["capped"] is False and s["embed"] is False, {"as_of": s["as_of"], "run": s["run"]})
    st = s["reception"]
    check("%s: tankers at the bays and on the road are the records' (counts and runs)" % tag,
          sorted(r["run_id"] for r in st["at_bay"]) == want["at_bay"] and sorted(r["run_id"] for r in st["on_road"]) == want["on_road"]
          and (drawn or {}).get("tankers_at_bay") == len(want["at_bay"]) == s["counts"]["tankers_at_bay"]
          and sorted(t["run_id"] for t in (drawn or {}).get("tankers") or []) == want["at_bay"] and not (drawn or {}).get("tankers_not_drawn"),
          {"records": [want["at_bay"], want["on_road"]], "page": [[r["run_id"] for r in st["at_bay"]], [r["run_id"] for r in st["on_road"]]],
           "drawn": [(drawn or {}).get("tankers_at_bay"), [t["run_id"] for t in (drawn or {}).get("tankers") or []]]})
    rows = {r["silo_id"]: r["level_litres"] for r in s["silos"]["rows"]}
    check("%s: each silo's level and the total are the records'" % tag,
          rows == want["levels"] and s["silos"]["total_litres"] == want["total"] and (drawn or {}).get("silos_holding") == want["counts"]["silos_holding"]
          and (drawn or {}).get("silo_levels") == {k: v for k, v in want["levels"].items() if v},
          {"records": want["levels"], "page": rows, "total": [want["total"], s["silos"]["total_litres"]], "drawn": (drawn or {}).get("silo_levels")})
    check("%s: the pasteurisers running and the vats making are the open records' (and drawn so)" % tag,
          sorted(p["pasteuriser_id"] for p in s["pasteurisers"] if p["state"] == "running") == want["pasteurisers"]
          and sorted(v["vat_id"] for v in s["vats"] if v["state"] == "making") == want["vats"]
          and (drawn or {}).get("pasteurisers_running") == len(want["pasteurisers"]) and (drawn or {}).get("vats_making") == len(want["vats"])
          and sorted((drawn or {}).get("pasteurisers") or []) == want["pasteurisers"] and sorted((drawn or {}).get("vats") or []) == want["vats"],
          {"records": [want["pasteurisers"], want["vats"]], "drawn": [(drawn or {}).get("pasteurisers"), (drawn or {}).get("vats")]})
    got = {x["line_id"]: x["state"] for x in s["lines"]}
    check("%s: each line runs, is stopped or idle as the records say (and drawn so)" % tag,
          got == want["lines"] and len(got) == 5 and all((drawn or {}).get("lines_" + k) == list(want["lines"].values()).count(k) for k in ("running", "stopped", "idle"))
          and (drawn or {}).get("lines") == want["lines"],
          {"records": want["lines"], "page": got, "drawn": (drawn or {}).get("lines")})
    check("%s: the ripening kilograms are the dairy read's" % tag, s["ripening"]["kg"] == want["ripening"], [want["ripening"], s["ripening"]["kg"]])
    mine = want["bins"]
    theirs = {p["pallet_id"]: (p["aisle"], p["bay"], p["level"], p["bin"]) for p in s["cold"]["pallets"]}
    pallet_bins = (drawn or {}).get("pallet_bins")
    drawn_bins = sorted(pallet_bins.values() if isinstance(pallet_bins, dict) else pallet_bins or [])
    check("%s: every pallet stands in its recorded aisle, bay and level, and none is left undrawn" % tag,
          mine == theirs and drawn_bins == sorted(m[3] for m in mine.values()) and (drawn or {}).get("pallets") == c["count"]
          and not (drawn or {}).get("pallets_without_bin"),
          {"only API": sorted(set(mine) - set(theirs))[:4], "drawn": len(drawn_bins), "records": c["count"],
           "without bin": (drawn or {}).get("pallets_without_bin")})
    check("%s: the pallets on hold are the records' (%d)" % (tag, len(want["held"])),
          s["cold"]["held"] == c["held"] == len(want["held"]) and (drawn or {}).get("pallets_held") == len(want["held"]),
          {"records": len(want["held"]), "page": s["cold"]["held"], "drawn": (drawn or {}).get("pallets_held")})
    loading = sorted(t["truck_id"] for t in s["dock"]["loading"])
    check("%s: the trucks loading are the records' and as many trailers are drawn" % tag,
          loading == want["trucks"] and (drawn or {}).get("trucks_loading") == len(want["trucks"])
          and sorted(x["truck_id"] for x in (drawn or {}).get("trailers") or []) == want["trucks"] and not (drawn or {}).get("trailers_not_drawn"),
          {"records": want["trucks"], "page": loading, "drawn": [(drawn or {}).get("trucks_loading"), (drawn or {}).get("trailers")]})
    al = s["alarm"]
    check("%s: the alarm row is the newest alarm recorded by the clock" % tag,
          (al is None and want["alarm"] is None) or (al is not None and want["alarm"] is not None and al["sample_id"] == want["alarm"]["sample_id"]
                                                     and al["t_recorded"] == want["alarm"]["t_recorded"]),
          {"records": want["alarm"] and want["alarm"]["sample_id"], "page": al and al["sample_id"]})
    check("%s: the counts are the records' and equal what is drawn on every shared key" % tag,
          s["counts"] == want["counts"] and bool(drawn) and all(drawn.get(k) == v for k, v in s["counts"].items() if k != "tankers_on_road"),
          {"records": want["counts"], "counts": s["counts"], "drawn": {k: drawn.get(k) for k in s["counts"]} if drawn else None})   # tankers on the road are on the map, not in the model: counts only
    bad = panel_diffs(s, want)
    check("%s: the figures of the panels are the reads' (reception, silos, pasteurisers, vats, ripening, lines, cold store, dock, alarm)" % tag, not bad, bad[:6])
    names = api_names(asked)
    allowed = {k: 1 for k in READS}
    if "run" in source:
        allowed["cold-pallets"] = 2
    extra = ("scope", "notice") if want["alarm"] else ()       # wave 4: while an alarm is recorded by the clock the step also reads scope and notice, once each
    allowed.update({k: 1 for k in extra})
    check("%s: the page only reads (GET), from this server, one set of reads" % tag,
          all(m == "GET" and u.startswith(_page.BASE) for m, u in asked) and set(names) <= set(READS) | set(extra)
          and all(names.count(k) <= n for k, n in allowed.items()) and all(names.count(k) >= 1 for k in READS + extra) and s["reads"]["count"] >= len(READS) + len(extra),
          {"api": sorted(names), "other": [u for m, u in asked if not u.startswith(_page.BASE)][:3], "not GET": [(m, u) for m, u in asked if m != "GET"][:3],
           "allowed": allowed, "state.reads": s["reads"]})
    check("%s: no console error and no page error" % tag, not seen, seen[:3])
    return page


def panel_diffs(s, want):
    """The panels' published figures (state.panels.figures, by station) against the reads, worked out here."""
    f, p, x, c = (s.get("panels") or {}).get("figures"), s.get("panels") or {}, want["extra"], want["counts"]
    if not f:
        return ["state.panels.figures is missing"]
    bad = []

    def eq(name, got, exp):
        if got != exp:
            bad.append("%s: panel %r, reads %r" % (name, got, exp))
    g = lambda *path: _dig(f, path)                                   # noqa: E731
    eq("reception at the bays", sorted(r["run_id"] for r in g("reception", "at_bay") or []), want["at_bay"])
    eq("reception on the way", g("reception", "on_road"), len(want["on_road"]))
    eq("reception received today", [g("reception", "received_today_litres"), g("reception", "received_today_loads")], x["received"])
    eq("silos total", g("silos", "total_litres"), want["total"])
    eq("silos holding", g("silos", "holding"), c["silos_holding"])
    eq("silos levels", {k: v["level_litres"] for k, v in (g("silos", "silos") or {}).items()}, want["levels"])
    eq("pasteurisers running/total", [g("pasteurisers", "running"), g("pasteurisers", "total")], [c["pasteurisers_running"], x["n_past"]])
    eq("vats making/total", [g("vats", "making"), g("vats", "total")], [c["vats_making"], x["n_vats"]])
    eq("ripening kg and make lots", [g("ripening", "kg"), g("ripening", "make_lots")], [want["ripening"], x["ripening_lots"]])
    eq("lines running/stopped/idle/total", [g("lines", "running"), g("lines", "stopped"), g("lines", "idle"), g("lines", "total")],
       [c["lines_running"], c["lines_stopped"], c["lines_idle"], 5])
    eq("lines each", {k: v["state"] for k, v in (f.get("lines") or {}).items() if isinstance(v, dict)}, want["lines"])
    eq("cold pallets/held/lots", [g("cold", "pallets"), g("cold", "held"), g("cold", "lots")], [c["pallets"], c["pallets_held"], x["lots"]])
    eq("cold by aisle", g("cold", "by_aisle"), x["by_aisle"])
    eq("dock loading/departed today", [g("dock", "loading"), g("dock", "departed_today")], [c["trucks_loading"], x["departed"]])
    eq("dock trucks", sorted(k["truck_id"] for k in g("dock", "trucks") or []), want["trucks"])
    eq("alarm", (g("alarm", "sample_id") if f.get("alarm") else None), want["alarm"] and want["alarm"]["sample_id"])
    for st, text in (("reception", str(c["tankers_at_bay"])), ("dock", str(c["trucks_loading"])), ("pasteurisers", "%d of %d" % (c["pasteurisers_running"], x["n_past"])),
                     ("vats", "%d of %d" % (c["vats_making"], x["n_vats"])), ("lines", "%d of 5" % c["lines_running"])):
        eq("the words of the %s panel (value)" % st, (p.get(st) or {}).get("value"), text)
    return bad


def _dig(d, path):
    for k in path:
        d = d.get(k) if isinstance(d, dict) else None
    return d


def idle_two_seconds(browser, source):
    """A paused page asks for nothing: count the requests of two seconds, frames running."""
    page, seen, asked = open_dairy(browser, query_of(source, ALARM_AT), extra="&fast=1")
    n0 = len(asked)
    page.wait_for_timeout(2000)
    later = asked[n0:]
    check("a paused page asks for nothing: no request at all in two seconds, frames running", not later, [u for m, u in later][:3])
    page.close()


def past_cursor(browser, run):
    page, seen, asked = open_dairy(browser, "run=%s&as_of=%s" % (run, LATER))
    s = state_of(page)
    said = page.evaluate("document.getElementById('dairy-status').textContent")
    check("a time after the run's cursor: the page shows the cursor's time and says so",
          bool(s) and s["as_of"] == ALARM_AT == s["cursor"] and s["capped"] is True and "recorded up to" in said, {"as_of": s and s["as_of"], "said": said})
    j = page.evaluate("window.__go('2026-11-05T12:00').then(s => ({as_of: s.as_of, capped: s.capped}))")
    cursor = _page.get("/api/cold-pallets?run=%s&as_of=%s" % (run, ALARM_AT))["cursor"]
    check("a time after the run's cursor: a jump past it shows the cursor's time, nothing is written, the cursor stays",
          j == {"as_of": ALARM_AT, "capped": True} and all(m == "GET" for m, u in asked) and not seen and cursor == ALARM_AT,
          {"jump": j, "not GET": [m for m, u in asked if m != "GET"][:3], "cursor": cursor, "seen": seen[:2]})
    page.close()


def strip(s):
    """The state without what play changes by itself."""
    s = dict(s)
    for k in ("playing", "speed", "reads"):
        s.pop(k, None)
    return s


def diff(a, b):
    return sorted(k for k in set(a) | set(b) if json.dumps(a.get(k), sort_keys=True) != json.dumps(b.get(k), sort_keys=True))


def play(browser, source):
    """Play from EARLY_AT to PLAY_TO at one hour a second and compare with a page opened at that minute."""
    page = browser.new_page(viewport={"width": SIZE[0], "height": SIZE[1]})
    seen, asked = watch(page)
    page.goto(PAGE + "?" + query_of(source, EARLY_AT) + "&fast=1&still=1")
    page.wait_for_function("window.__ready === true || window.__error", timeout=240000)
    before = state_of(page)
    n0 = len(asked)
    t0 = time.time()
    played = page.evaluate("window.__playTo('%s', 60).then(s => JSON.parse(JSON.stringify(s)))" % PLAY_TO)
    secs = time.time() - t0
    reads = [u for m, u in asked[n0:] if "/api/" in u]
    page.close()
    fresh, seen2, _ = open_dairy(browser, query_of(source, PLAY_TO))
    opened = state_of(fresh)
    fresh.close()
    check("play equals a jump: __playTo from %s to %s ends on that minute, paused" % (EARLY_AT, PLAY_TO),
          played["as_of"] == PLAY_TO and played["playing"] is False and before["as_of"] == EARLY_AT, {"as_of": played["as_of"], "playing": played["playing"]})
    check("play equals a jump: the state is the state of a page opened at that time (but playing, speed, reads)",
          not diff(strip(played), strip(opened)), diff(strip(played), strip(opened)))
    check("play equals a jump: something changed on the way (tankers, lines, pallets or trucks)",
          played["counts"] != before["counts"], {"before": before["counts"], "after": played["counts"]})
    dairy_at = [u.split("as_of=")[1].split("&")[0] for u in reads if "/api/dairy" in u]
    names = [u.split("/api/")[1].split("?")[0] for u in reads]
    steps = (int(played["minute"] - before["minute"]) + 29) // 30
    check("play equals a jump: one set of reads per clock step (30 minutes at 1 h/s), no plant, never a write",
          len(dairy_at) == steps and len(set(dairy_at)) == steps and all(names.count(k) == steps for k in READS if k != "plant")
          and "plant" not in names and all(m == "GET" for m, u in asked) and not seen,
          {"steps": steps, "dairy reads": len(dairy_at), "names": {k: names.count(k) for k in set(names)}, "seconds": round(secs, 1)})


def follow(browser, source):
    """Follow marks exactly one lot's pallets and clearing removes the marks."""
    want = expected(source, ALARM_AT)
    from collections import Counter
    lot = Counter(p["lot_id"] for p in want["cold"]["pallets"]).most_common(1)[0][0]
    in_store = {p["pallet_id"] for p in want["cold"]["pallets"] if p["lot_id"] == lot}
    traced = set(api("trace", source, ALARM_AT, lots=lot)["pallets"])
    page, seen, asked = open_dairy(browser, query_of(source, ALARM_AT))
    has = page.evaluate("!!(window.DAIRY && DAIRY.follow && DAIRY.follow.lot)")
    check("follow: DAIRY.follow.lot exists", has)
    marked, cleared = None, None
    probe = """() => ({ ids: DAIRY.live.st.pal.signal.map(p => p.pallet_id).sort(), marked: window.__state.drawn.marked ? window.__state.drawn.marked.pallets : null,
                     held: window.__state.drawn.marked === null, mode: DAIRY.page.mode })"""
    if has:
        page.evaluate("l => DAIRY.follow.lot(l).then(c => c && { lot: c.lot, traced: c.traced })", lot)
        marked = page.evaluate(probe)
        page.evaluate("() => DAIRY.follow.clear()")
        page.wait_for_timeout(300)
        cleared = page.evaluate(probe)
    check("follow: the lot %s marks exactly its pallets in the store (%d, the same as the trace's pallets in the store)" % (lot, len(in_store)),
          bool(marked) and marked["ids"] == sorted(in_store) == sorted(traced & {p["pallet_id"] for p in want["cold"]["pallets"]}) and marked["marked"] == len(in_store),
          {"marked": marked and len(marked["ids"]), "count in drawn.marked": marked and marked["marked"], "lot": len(in_store), "traced": len(traced)})
    check("follow: clearing removes the marks", has and cleared is not None and cleared["ids"] == [] and cleared["held"], cleared)
    check("follow: no console error and no page error", not seen, seen[:3])
    page.close()


def journey(browser, source):
    """The guided journey: forward through all steps and back, twice; each arrived step's clock is its step's time."""
    page, seen, asked = open_dairy(browser, query_of(source, ALARM_AT))
    page.set_default_timeout(900000)
    engine = page.evaluate("!!(window.DAIRY && DAIRY.journey && DAIRY.journey.start)")
    check("journey: DAIRY.journey exists", engine)
    out, first = None, state_of(page)
    if engine:
        out = page.evaluate("""async () => {
            const J = DAIRY.journey, S = await J.load(), n = J.steps.length, rounds = [], strip = (s) => { s = JSON.parse(JSON.stringify(s)); delete s.playing; delete s.speed; delete s.reads; return JSON.stringify(s); };
            const want = J.steps.map(st => DAIRY.data.iso(DAIRY.data.minute(st.at(S))));
            const row = (i, ok) => ({ i: i, id: J.steps[i].id, clock: window.__state.as_of, want: want[i], arrived: ok === true, at: window.__journey && window.__journey.at });
            for (let r = 0; r < 2; r++) {
              const fwd = [], back = [];
              fwd.push(row(0, await J.start(0)));
              for (let i = 1; i < n; i++) fwd.push(row(i, await J.next()));
              for (let i = n - 2; i >= 0; i--) back.push(row(i, await J.back()));
              rounds.push({ fwd: fwd, back: back, end: strip(window.__state), error: J.error });
              await J.stop();
            }
            return { n: n, rounds: rounds, stopped: strip(window.__state), journeyError: window.__journey && window.__journey.error }; }""")
    forward = out and all(r["clock"] == r["want"] and r["arrived"] and r["at"] == r["i"] for rd in out["rounds"] for r in rd["fwd"] + rd["back"])
    check("journey: forward through all %s steps and back, twice: every step arrives, and its clock is the step's time" % (out and out["n"]), bool(forward),
          out and [r for rd in out["rounds"] for r in rd["fwd"] + rd["back"] if r["clock"] != r["want"] or not r["arrived"]][:4])
    check("journey: the end state of the two rounds is the same, and leaving it brings back the state the page was opened in",
          bool(out) and out["rounds"][0]["end"] == out["rounds"][1]["end"]
          and not diff(strip(json.loads(out["stopped"])), strip(first)),
          out and diff(strip(json.loads(out["stopped"])), strip(first)))
    check("journey: no console error, no page error, no journey error", not seen and not page.evaluate("window.__error") and not (out and out["journeyError"]), (seen[:3], out and out["journeyError"]))
    page.close()


def header(path, method="GET"):
    try:
        with urllib.request.urlopen(urllib.request.Request(_page.BASE + path, method=method), timeout=60) as r:
            return [r.status, r.headers.get("X-Frame-Options")]
    except urllib.error.HTTPError as e:
        return [e.code, e.headers.get("X-Frame-Options")]


def twin_frame(browser, source, key, pallets):
    """The twin's frame with v3=dairy (or without): which page, whose clock, which counts."""
    want, want_early = expected(source, ALARM_AT), expected(source, EARLY_AT)      # read before the twin loads the server
    page = browser.new_page(viewport={"width": 1600, "height": 900})
    seen, asked = watch(page)
    ready = "t => window.TWIN && TWIN.ready && !TWIN.busy && TWIN.as_of === t"
    page.goto(_page.with_layout(_page.PAGE + "?%s&as_of=%s&view=cold&mode=3d&v3=dairy" % ("&".join("%s=%s" % kv for kv in source.items()), ALARM_AT)))
    page.wait_for_function(ready, arg=ALARM_AT, timeout=180000)
    page.wait_for_function("window.TWIN.v3 && TWIN.v3.on && TWIN.v3.ready", timeout=240000)
    frame = next((f for f in page.frames if "twin-dairy.html" in f.url), None)
    check("%s: the twin's 3D frame is twin-dairy.html (v3=dairy)" % key, frame is not None, [f.url for f in page.frames])
    if frame:
        frame.wait_for_function("t => window.__ready === true && window.__state && window.__state.as_of === t && window.__state.records_as_of === t", arg=ALARM_AT, timeout=90000)
        s = frame.evaluate("JSON.parse(JSON.stringify(window.__state))")
        check("%s: inside the twin the page shows the twin's clock and its counts are the reads'" % key,
              s["embed"] is True and s["as_of"] == ALARM_AT == page.evaluate("TWIN.as_of") and s["counts"] == want["counts"] and s["cold"]["count"] == pallets
              and {k: x for k, x in s["counts"].items() if k != "tankers_on_road"} == {k: (s.get("drawn") or {}).get(k) for k in s["counts"] if k != "tankers_on_road"},
              {"as_of": s["as_of"], "counts": s["counts"], "records": want["counts"]})
        page.evaluate("t => TWIN.lib.twGo(TWIN.lib.twMinute(t))", EARLY_AT)
        page.wait_for_function(ready, arg=EARLY_AT, timeout=180000)
        frame.wait_for_function("t => window.__state.as_of === t && window.__state.records_as_of === t", arg=EARLY_AT, timeout=90000)
        s2 = frame.evaluate("JSON.parse(JSON.stringify(window.__state))")
        check("%s: a jump of the twin's clock is followed by the frame, its counts are the reads'" % key,
              s2["counts"] == want_early["counts"] and {k: x for k, x in s2["counts"].items() if k != "tankers_on_road"} == {k: (s2.get("drawn") or {}).get(k) for k in s2["counts"] if k != "tankers_on_road"},
              {"as_of": s2["as_of"], "counts": s2["counts"], "records": want_early["counts"]})
    check("%s: the twin writes nothing and no console error, in the twin or in the frame" % key,
          not [u for m, u in asked if m != "GET"] and not [x for x in seen if "Map ground off" not in x], [x for x in seen][:3])
    page.close()


def switch(browser, run):
    paths = ("/twin-dairy.html", "/twin-dairy.html?embed=1&run=" + run, "/twin-3d.html", "/twin.html", "/twin-dairy/page.js", "/api/dictionary?as_of=" + ALARM_AT)
    got = {p: header(p) for p in paths}
    check("the server lets twin-dairy.html be shown in a frame of its own site, and nothing else; the old page twin-3d.html is gone (404)",
          got[paths[0]] == [200, "SAMEORIGIN"] and got[paths[1]] == [200, "SAMEORIGIN"] and header(paths[0], "HEAD") == [200, "SAMEORIGIN"]
          and got[paths[2]][0] == 404 and got[paths[3]] == [200, "DENY"] and got[paths[4]] == [200, "DENY"] and got[paths[5]] == [200, "DENY"], got)
    twin_frame(browser, {"run": run}, "twin frame, run with alarm A", 118)
    twin_frame(browser, {"db": "twin"}, "twin frame, history", 118)
    # since wave 4 (#265, the owner's decision of 25 Nov 2026) the 3D button and mode=3d open the new page; the old page is deleted (#273), v3=old no longer chooses it
    for extra, new, key in (("", "twin-dairy.html", "without v3"), ("&v3=old", "twin-dairy.html", "with v3=old")):
        page = browser.new_page(viewport={"width": 1600, "height": 900})
        page.goto(_page.with_layout(_page.PAGE + "?db=twin&as_of=%s&view=cold&mode=3d%s" % (ALARM_AT, extra)))
        page.wait_for_function("window.TWIN && TWIN.v3 && TWIN.v3.on && TWIN.v3.ready", timeout=240000)
        urls = [f.url for f in page.frames if "inmap=1" not in f.url]      # the model in the map (the default) has its own frame, put away in the full-screen 3D
        other = "twin-3d.html"
        check("%s (mode=3d) the twin's 3D frame is %s, not %s" % (key, new, other), any(new in u for u in urls) and not any(other in u for u in urls), urls)
        page.close()


# ---- wave 3: the eye-level scenes, the cold store in the tour, the map part (headed Edge) ----
EDGE = ["--window-size=1400,900", "--disable-renderer-backgrounding", "--disable-backgrounding-occluded-windows",
        "--disable-background-timer-throttling"]
LOT = "L263053A"
RECEPTION_RUN = "T-1031/2026-09-19/1"
SCENES = {"4": "reception", "6": "pasteuriser", "7": "vats", "9": "slicer", "A1": "slicer", "A2": "slicer"}
COLD_STEPS = ("10", "11", "A3")
SNAP = """() => { const D = DAIRY, j = window.__journey, h = D.stops && D.stops.handle, on = j.where.startsWith('stop:');
  const layer = document.getElementById('dairy-stop-layer');
  return { j: JSON.parse(JSON.stringify(j)), as_of: window.__state.as_of, error: window.__error || null,
    stops: { current: D.stops ? D.stops.current : null, covers: D.stops ? D.stops.covers : null, on: layer ? layer.classList.contains('is-on') : false,
             opacity: layer ? +getComputedStyle(layer).opacity : 0 },
    fig: on && h ? JSON.parse(JSON.stringify(h.figures())) : null,
    cold: window.__tourCold ? JSON.parse(JSON.stringify(window.__tourCold)) : null,
    head: (document.querySelector('.dairy-headline') || {}).textContent || null,
    counters: [...document.querySelectorAll('.dairy-count.tc-count')].map(c => [c.querySelector('.a').textContent, c.querySelector('.c').textContent]) }; }"""
SETTLE = """async () => { const t0 = Date.now(); const h = () => DAIRY.stops && DAIRY.stops.handle;
  while (window.__journey.where === 'stop:reception' && h() && h().figures().rows_shown < 4 && Date.now() - t0 < 40000) await new Promise(r => setTimeout(r, 250));
  await new Promise(r => setTimeout(r, 400)); }"""


def edge_page(p, query, size=(1400, 760)):
    browser = p.chromium.launch(channel="msedge", headless=False, args=EDGE)
    page = browser.new_page(viewport={"width": size[0], "height": size[1]})
    seen, asked = watch(page)
    page.set_default_timeout(600000)
    page.goto(PAGE + "?" + query)
    page.wait_for_function("window.__ready === true || window.__error", timeout=240000)
    return browser, page, seen, asked


def where_expected(step_id):
    return "stop:" + SCENES[step_id] if step_id in SCENES else "cold" if step_id in COLD_STEPS else "model"


def counters_of(rows):
    return {re.sub(r"^AISLE\s*", "", a).strip(): int(c) for a, c in rows}


def first_int(text):
    m = re.search(r"\d+", text or "")
    return int(m.group()) if m else None


def journey_snaps(p, source):
    """One pass forward through every step and one back; a snapshot of the page at each."""
    browser, page, seen, asked = edge_page(p, query_of(source, ALARM_AT))
    try:
        ids = page.evaluate("DAIRY.journey.load().then(() => DAIRY.journey.steps.map(s => s.id))")
        fwd, back = [], []
        for i in range(len(ids)):
            page.evaluate("i => i === 0 ? DAIRY.journey.start(0) : DAIRY.journey.next()", i)
            page.evaluate(SETTLE)
            fwd.append(page.evaluate(SNAP))
        for i in range(len(ids) - 2, -1, -1):
            page.evaluate("DAIRY.journey.back()")
            page.evaluate(SETTLE)
            back.append(page.evaluate(SNAP))
        page.evaluate("DAIRY.journey.stop()")
        return ids, fwd, back, seen, page.evaluate("window.__error || null")
    finally:
        browser.close()


def scene_figure_diffs(source, snaps):
    """The figures of each scene against the reads, worked out here (not against the story pack)."""
    bad, by = [], {s["j"]["step_id"]: s for s in snaps}

    def eq(name, got, want):
        if got != want:
            bad.append("%s: page %r, reads %r" % (name, got, want))
    tests = [t for t in api("lab", source, "2026-09-19T23:59")["intake_tests"] if t["run_id"] == RECEPTION_RUN]
    tests.sort(key=lambda t: t["t_tested"])
    keys = lambda rows: [(r["test"], r.get("value"), r.get("unit"), r.get("result"), r["t_tested"]) for r in rows]   # noqa: E731
    eq("4 tests", keys((by["4"]["fig"] or {}).get("tests") or []), keys(tests))
    eq("4 four tests, all shown", [len(tests), (by["4"]["fig"] or {}).get("rows_shown")], [4, 4])
    f = by["6"]["fig"] or {}
    row = [r for r in api("dairy", source, by["6"]["as_of"], days=2)["pasteurisation"] if r["make_lot_id"] == "M2665-55"]
    row = row[0] if row else {}
    for k in ("litres", "temp_min_c", "temp_max_c", "temp_limit_c", "hold_s", "hold_limit_s", "result", "t_start", "t_end", "record_id"):
        eq("6 " + k, f.get(k), row.get(k))
    eq("6 machine", f.get("machine"), row.get("pasteuriser_id"))
    f = by["7"]["fig"] or {}
    row = [r for r in api("dairy", source, by["7"]["as_of"], days=2)["make_orders"] if r["make_lot_id"] == "M2665-55"]
    row = row[0] if row else {}
    for k in ("litres", "kg", "t_start", "t_end", "vat_id"):
        eq("7 " + k, f.get(k), row.get(k))
    f = by["9"]["fig"] or {}
    row = [r for r in api("dairy", source, by["9"]["as_of"], days=2)["pack_runs"] if r["lot_id"] == LOT]
    row = row[0] if row else {}
    for k in ("lot_id", "packs", "rate_per_h", "t_start", "t_end"):
        eq("9 " + k, f.get(k), row.get(k))
    eq("9 machine and line", [f.get("machine"), f.get("line_id")], [row.get("slicer_id"), row.get("line_id")])
    al = [a for a in api("alarms", source, by["A1"]["as_of"]) if a["classification"] == "alarm"]
    al = max(al, key=lambda a: (a["t_recorded"], a["sample_id"])) if al else {}
    f = (by["A1"]["fig"] or {}).get("alarm") or {}
    for k in ("sample_id", "report_id", "equipment", "lot_id", "t_recorded"):
        eq("A1 " + k, f.get(k), al.get(k))
    detail = (al.get("evidence") or {}).get("detail") or {}
    eq("A1 site and swab time", [f.get("site"), f.get("t_swab_taken")], [detail.get("site"), (al.get("evidence") or {}).get("t_event")])
    sc = api("scope", source, by["A2"]["as_of"], trigger=al.get("sample_id"))
    w = (sc.get("windows") or [{}])[0]
    f = by["A2"]["fig"] or {}
    for k in ("machine", "from", "cutoff", "to", "running"):
        eq("A2 window " + k, (f.get("window") or {}).get(k), w.get(k))
    eq("A2 counts", f.get("counts"), sc.get("counts"))
    return bad


def aisles_of(pallets):
    out = {}
    for x in pallets:
        out[x["aisle"]] = out.get(x["aisle"], 0) + 1
    return out


def cold_figure_diffs(source, by):
    bad = []

    def eq(name, got, want):
        if got != want:
            bad.append("%s: page %r, reads %r" % (name, got, want))
    s10 = by["10"]
    mine = [x for x in api("cold-pallets", source, s10["as_of"])["pallets"] if x["lot_id"] == LOT]
    eq("10 headline", first_int(s10["head"]), len(mine))
    eq("10 aisle counters", counters_of(s10["counters"]), aisles_of(mine))
    eq("10 published headline and bins", [(s10["cold"] or {}).get("headline"), (s10["cold"] or {}).get("bins")], [len(mine), sorted(x["bin"] for x in mine)])
    s3 = by["A3"]
    trigger = [a for a in api("alarms", source, s3["as_of"]) if a["classification"] == "alarm"][-1]["sample_id"]
    sc = api("scope", source, s3["as_of"], trigger=trigger)
    lots = set(sc["affected"]) | set(sc["suspect"]) | set(sc["uncertain"])
    mine = [x for x in api("cold-pallets", source, s3["as_of"])["pallets"] if x["lot_id"] in lots]
    eq("A3 headline", first_int(s3["head"]), len(mine))
    eq("A3 aisle counters", counters_of(s3["counters"]), aisles_of(mine))
    eq("A3 published bins", (s3["cold"] or {}).get("bins"), sorted(x["bin"] for x in mine))
    s11 = by["11"]
    moves = api("moves", source, s11["as_of"], days=4)
    page_trucks = (s11["cold"] or {}).get("trucks") or []
    rows = {t["truck_id"]: t for t in moves["trucks"]}

    def departed(r):
        return "t_depart" not in (r.get("planned") or []) and bool(r.get("t_depart")) and r["t_depart"] <= s11["as_of"]
    want = sorted(t["truck_id"] for t in moves["trucks"] if departed(t) and any(x["lot_id"] == LOT for x in t["lots"]))
    eq("11 trucks that left with the lot", sorted(t["truck_id"] for t in page_trucks if t["left"]), want)
    for t in page_trucks:
        r = rows.get(t["truck_id"]) or {}
        eq("11 %s left" % t["truck_id"], t["left"], departed(r))
        if t["left"]:
            eq("11 %s pallets and lots" % t["truck_id"], [t["pallets"], sorted(t["lots"])], [r["pallets"], sorted(x["lot_id"] for x in r["lots"])])
    return bad


def journey_wave3(p, source):
    ids, fwd, back, seen, error = journey_snaps(p, source)
    want = [where_expected(i) for i in ids]
    check("journey wave 3: %d steps forward and back once: every step arrives, no journey error" % len(ids),
          len(ids) == 17 and all(s["j"]["arrived"] and not s["j"]["error"] and s["j"]["step_id"] == i for s, i in zip(fwd, ids))
          and all(s["j"]["arrived"] and not s["j"]["error"] for s in back) and len(back) == len(ids) - 1,
          [(s["j"]["step_id"], s["j"]["arrived"], s["j"]["error"]) for s in fwd + back if not s["j"]["arrived"] or s["j"]["error"]][:4])
    got_f, got_b = [s["j"]["where"] for s in fwd], [s["j"]["where"] for s in back]
    check("journey wave 3: where is stop:<scene> at 4, 6, 7, 9, A1, A2, cold at 10, 11, A3 and model elsewhere (forward and back)",
          got_f == want and got_b == want[:-1][::-1], {"forward": [(i, g) for i, g, w in zip(ids, got_f, want) if g != w],
                                                       "back": [g for g, w in zip(got_b, want[:-1][::-1]) if g != w]})

    def scene_ok(s):
        at = s["j"]["where"].startswith("stop:")
        return (bool(s["stops"]["covers"]) and s["stops"]["on"] and s["stops"]["current"] == s["j"]["where"][5:]) if at else \
            (not s["stops"]["on"] and s["stops"]["current"] is None)
    check("journey wave 3: a scene covers the picture exactly at its steps, none elsewhere", all(scene_ok(s) for s in fwd + back),
          [(s["j"]["step_id"], s["j"]["where"], s["stops"]) for s in fwd + back if not scene_ok(s)][:3])
    check("journey wave 3: no page error, no console error, no page error message", not seen and not error, (seen[:3], error))
    by = {s["j"]["step_id"]: s for s in fwd}
    bad = scene_figure_diffs(source, fwd)
    check("scenes: reception, pasteuriser, vats and slicer (9, A1, A2) show the reads' figures (lab, dairy, alarms, scope)", not bad, bad[:6])
    bad = cold_figure_diffs(source, by)
    check("cold store in the tour: steps 10, 11 and A3 show the figures of cold-pallets, scope and moves", not bad, bad[:6])


def eye_off(p, source):
    browser, page, seen, asked = edge_page(p, query_of(source, ALARM_AT) + "&eye=0")
    try:
        out = []
        for i in (3, 5, 6, 8):
            page.evaluate("i => DAIRY.journey.running ? DAIRY.journey.go(i) : DAIRY.journey.start(i)", i)
            page.wait_for_timeout(1500)
            out.append(page.evaluate(SNAP))
        check("&eye=0: steps 4, 6, 7 and 9 stay on the model, no scene canvas shown",
              [s["j"]["step_id"] for s in out] == ["4", "6", "7", "9"] and all(s["j"]["arrived"] and s["j"]["where"] == "model" for s in out)
              and all(not s["stops"]["on"] and s["stops"]["current"] is None and s["stops"]["opacity"] < 0.01 for s in out) and not seen,
              [(s["j"]["step_id"], s["j"]["where"], s["stops"]) for s in out])
    finally:
        browser.close()


LEFT = """() => { const L = document.getElementById('dairy-stop-layer'); let hidden = 0, frames = 0;
  DAIRY.page.ctx.scene.traverse(o => { if (o.name === 'still rack') { frames++; if (!o.visible) hidden++; } });
  DAIRY.page.ctx.scene.children.forEach(o => { if (o.isMesh && o.position.y < 0.1 && !o.visible) hidden++; });
  return { drawn: JSON.stringify(window.__state.drawn), as_of: window.__state.as_of, frames: frames, hidden: hidden,
           layer: L ? L.classList.contains('is-on') || +getComputedStyle(L).opacity > 0.01 : false, current: DAIRY.stops ? DAIRY.stops.current : null,
           where: window.__journey ? window.__journey.where : null,
           elements: document.querySelectorAll('.tc-label, .tc-dock, .tc-tag, .dairy-count.tc-count, .dairy-headline').length }; }"""


def leaving(p, source):
    browser, page, seen, asked = edge_page(p, query_of(source, ALARM_AT))
    try:
        before = page.evaluate(LEFT)
        for name, index, want_where in (("a scene (step 6)", 5, "stop:pasteuriser"), ("a cold step (step 10)", 9, "cold")):
            page.evaluate("i => DAIRY.journey.start(i)", index)
            page.wait_for_timeout(800)
            during = page.evaluate(LEFT)
            page.keyboard.press("Escape")
            page.wait_for_function("window.__journey.running === false", timeout=60000)
            page.wait_for_function("t => window.__state.as_of === t", arg=ALARM_AT, timeout=60000)
            page.wait_for_timeout(1500)
            after = page.evaluate(LEFT)
            shown = during["layer"] if index == 5 else during["hidden"] > 0
            check("leaving the journey (Escape) at %s: no scene shown, rack frames and floor letters back, the page's drawn state as before" % name,
                  during["where"] == want_where and shown and not after["layer"] and after["current"] is None and after["hidden"] == 0
                  and after["frames"] == before["frames"] > 0 and after["elements"] == 0 and after["as_of"] == ALARM_AT and after["drawn"] == before["drawn"],
                  {"during": {k: v for k, v in during.items() if k != "drawn"}, "after": {k: v for k, v in after.items() if k != "drawn"},
                   "drawn same": after["drawn"] == before["drawn"]})
        check("leaving the journey: no console error, no page error", not seen, seen[:3])
    finally:
        browser.close()


LAYERS = "() => { const m = window.__GEO && __GEO.map; return m ? m.getStyle().layers.filter(l => /^dtour/.test(l.id)).map(l => l.id) : null; }"


def twin_tour(p, source):
    """Inside the twin: no tour started = no dtour-* layer; the journey's step 1 shows the map; Escape takes the layers away."""
    browser = p.chromium.launch(channel="msedge", headless=False, args=EDGE)
    try:
        page = browser.new_page(viewport={"width": 1600, "height": 900})
        seen, asked = watch(page)
        page.set_default_timeout(600000)
        page.goto(_page.with_layout(_page.PAGE + "?%s&as_of=%s&view=cold&mode=3d&v3=dairy" % ("&".join("%s=%s" % kv for kv in source.items()), ALARM_AT)))
        page.wait_for_function("window.TWIN && TWIN.ready && !TWIN.busy && TWIN.as_of === '%s'" % ALARM_AT, timeout=180000)
        page.wait_for_function("window.TWIN.v3 && TWIN.v3.on && TWIN.v3.ready", timeout=240000)
        frame = next((f for f in page.frames if "twin-dairy.html" in f.url), None)
        frame.wait_for_function("window.__ready === true", timeout=120000)
        page.wait_for_timeout(2500)
        quiet = page.evaluate(LAYERS)
        check("twin tour: a twin page on which no tour is started has no dtour-* map layer (and the map is there)", quiet == [], quiet)
        frame.evaluate("window.__go = DAIRY.journey.start(0)")
        frame.wait_for_function("window.__journey && window.__journey.arrived && window.__journey.step_id === '1'", timeout=180000)
        frame.wait_for_function("window.__journey.where === 'map'", timeout=60000)
        page.wait_for_timeout(1500)
        step1 = {"where": frame.evaluate("window.__journey.where"), "error": frame.evaluate("window.__journey.error"), "layers": page.evaluate(LAYERS)}
        check("twin tour: after starting the journey in the frame, step 1 shows the map (where = map, dtour-* layers on the map)",
              step1["where"] == "map" and not step1["error"] and bool(step1["layers"]), step1)
        page.evaluate("document.getElementById('v3-frame').focus()")
        page.keyboard.press("Escape")
        frame.wait_for_function("window.__journey.running === false", timeout=60000)
        page.wait_for_function("(" + LAYERS + ")().length === 0 && !document.body.classList.contains('dtour')", timeout=30000)   # the class goes about 4 s after the layers
        left = {"layers": page.evaluate(LAYERS), "labels": page.evaluate("document.querySelectorAll('.dtour-lb').length"),
                "body": page.evaluate("document.body.classList.contains('dtour')")}
        check("twin tour: after Escape no dtour-* layer is left and the map's tour parts are gone", left == {"layers": [], "labels": 0, "body": False}, left)
        check("twin tour: the twin writes nothing, no page error, no console error (Play never pressed)",
              not [u for m, u in asked if m != "GET"] and not [x for x in seen if "Map ground off" not in x and "Failed to load resource" not in x], seen[:3])
    finally:
        browser.close()


def wave3(p, source):
    journey_wave3(p, source)
    eye_off(p, source)
    leaving(p, source)
    twin_tour(p, source)


# ---- the plant model in the map (#262, #263): twin.html with &plant=3d, in headed Edge; the frame twin-dairy.html?embed=1&inmap=1 ----
LOTP = "L263072A"       # the lot with the most pallets in the cold store of the run at ALARM_AT (30)
TIME_H = "2026-11-02T10:00"
FRAME = ("() => ({ pim: JSON.parse(JSON.stringify(TWIN.pim)), box: (() => { const r = document.querySelector('#simmap > rect[x=\"3200\"][y=\"900\"]'), "
         "f = document.getElementById('pim-frame'); if (!r || !f) return null; const b = r.getBoundingClientRect(), g = f.getBoundingClientRect(); "
         "return { x: b.left - g.left, y: b.top - g.top, w: b.width, h: b.height }; })(), "
         "map: window.__GEO && __GEO.map ? { c: __GEO.map.getCenter().toArray(), z: __GEO.map.getZoom() } : null })")
IN_FRAME = "() => ({ im: window.__inmap ? JSON.parse(JSON.stringify(window.__inmap)) : null, as_of: window.__state.as_of, records: window.__state.records_as_of })"
LABELS = ("() => JSON.parse(JSON.stringify({ texts: DAIRY.labels.texts, state: window.__state.labels, plate: DAIRY.labels.plate, level: DAIRY.labels.level, "
          "rects: DAIRY.labels.rects(), as_of: window.__state.as_of, marked: window.__state.drawn && window.__state.drawn.marked }))")
HIDDEN = ("() => { const all = [...document.querySelectorAll('[data-pim]')]; return { all: all.length, "
          "none: all.filter(e => getComputedStyle(e).display === 'none').length, pim: document.getElementById('stage').classList.contains('pim') }; }")
# the old switch "Drawing | 3D model" on the dairy box's title (gone since 26 Nov 2026, issue 270): none made, and no button with its words visible
NO_SWITCH = ("() => ({ made: document.querySelectorAll('.pim-sw, [data-pim-v]').length, visible: [...document.querySelectorAll('button')]"
             ".filter(b => /^(Drawing|3D model)$/.test(b.textContent.trim()) && b.getClientRects().length > 0 && getComputedStyle(b).visibility !== 'hidden')"
             ".map(b => b.textContent.trim()) })")


def quiet(seen):
    return [x for x in seen if "Map ground off" not in x and "Failed to load resource" not in x]


def twin_edge(p, source, at, extra):
    browser = p.chromium.launch(channel="msedge", headless=False, args=EDGE)
    page = browser.new_page(viewport={"width": 1600, "height": 900})
    seen, asked = watch(page)
    page.set_default_timeout(600000)
    page.goto(_page.with_layout(_page.PAGE + "?%s&as_of=%s%s" % ("&".join("%s=%s" % kv for kv in source.items()), at, extra)))
    page.wait_for_function("t => window.TWIN && TWIN.ready && !TWIN.busy && TWIN.as_of === t", arg=at, timeout=180000)
    page.wait_for_function("window.__GEO && window.__GEO.map && !document.body.classList.contains('geowait')", timeout=90000)
    page.wait_for_timeout(2000)
    return browser, page, seen, asked


def model_frame(page):
    """The in-map frame, once the twin has the model up and the frame has drawn."""
    page.wait_for_function("window.TWIN.pim && TWIN.pim.ready && TWIN.pim.shown", timeout=240000)
    frame = next((f for f in page.frames if "twin-dairy.html" in f.url), None)
    frame.wait_for_function("window.__ready === true && window.__inmap && __inmap.ready && window.__state.labels", timeout=240000)
    return frame


def settled(page, frame):
    """The twin's rectangle and the frame's, unchanged over two looks 0.5 s apart (the map's easing is over, the message is in)."""
    last = None
    for _ in range(60):
        page.wait_for_timeout(500)
        now = json.dumps([page.evaluate("TWIN.pim.rect"), frame.evaluate("window.__inmap.rect")])
        if now == last:
            break
        last = now
    return page.evaluate(FRAME), frame.evaluate(IN_FRAME)


def corner_diff(m, f):
    r, pl = m["pim"]["rect"], f["im"]["plate"]
    want = [[r["x"], r["y"]], [r["x"] + r["w"], r["y"]], [r["x"] + r["w"], r["y"] + r["h"]], [r["x"], r["y"] + r["h"]]]
    return round(max(abs(a - b) for g, w in zip(pl, want) for a, b in zip(g, w)), 2)


def inside_box(m):
    r, b = m["pim"]["rect"], m["box"]
    return bool(b) and r["x"] >= b["x"] - 3 and r["y"] >= b["y"] - 3 and r["x"] + r["w"] <= b["x"] + b["w"] + 3 and r["y"] + r["h"] <= b["y"] + b["h"] + 3


def num_s(n):
    return "{:,}".format(int(n)) if float(n) == int(n) else "{:,}".format(n)


def open_row(rows, at):
    out = None
    for r in rows:
        if r.get("t_start") and r["t_start"] <= at and (not r.get("t_end") or at < r["t_end"]) and (out is None or r["t_start"] > out["t_start"]):
            out = r
    return out


def label_tokens(source, at):
    """What each label must say, from the API's answers alone: id -> figures (lot ids, litres, packs, tonnes, pallets)."""
    d, si, cold = api("dairy", source, at, days=2), api("silos", source, at, days=2), api("cold-pallets", source, at)
    want = {}
    for v in sorted({r["vat_id"] for r in d["make_orders"] if r.get("vat_id")}):
        r = open_row([x for x in d["make_orders"] if x["vat_id"] == v], at)
        if r:
            want[v] = [r["make_lot_id"]] + ([num_s(r["litres"]) + " L"] if r.get("litres") is not None else [])
    for ln in sorted({r["line_id"] for r in d["pack_runs"] if r.get("line_id")}):
        r = open_row([x for x in d["pack_runs"] if x["line_id"] == ln], at)
        if r:
            ps = r.get("packs_so_far")
            want[ln] = [r["lot_id"]] + ([num_s(ps["qty"])] if ps and ps.get("qty") is not None else [])
    for s in si["silos"]:
        want[s["silo_id"]] = [num_s(s["level_litres"]) + " L"]
    rp = d["ripening"]
    if rp.get("kg") is not None:
        want["ripening"] = ["about " + num_s(int(rp["kg"] / 1000 + 0.5))]
    held = len([x for x in cold["pallets"] if x.get("stock_type") and x["stock_type"] != "unrestricted"])
    want["cold"] = [num_s(cold["count"]) + (" pallet" if cold["count"] == 1 else " pallets")] + (["%d held" % held] if held else [])
    return want


def has(text, token):
    return re.search(r"(?<![\d,])" + re.escape(token) + r"(?![\d,]*\d)", text) is not None


def label_diffs(got, want):
    """The frame's labels against the reads: every figure of the reads is in its label's text; what is shown is one of its forms, a label
    shown in full carries all of them, and no number is shown that the label's own forms do not hold."""
    bad = []
    for lid, tokens in want.items():
        forms = got["texts"].get(lid) or {}
        text = "\n".join(" | ".join(t) for t in forms.values())
        if not forms:
            bad.append("%s: no label (reads: %s)" % (lid, tokens))
            continue
        lacking = [t for t in tokens if not has(text, t)]
        if lacking:
            bad.append("%s: reads say %s, label says %r" % (lid, lacking, forms.get("near") or forms))
        st = got["state"].get(lid) or {}
        if st.get("shown"):
            if st["lines"] not in forms.values():
                bad.append("%s: shown lines %r are none of its forms" % (lid, st["lines"]))
            if st.get("form") == "near":
                miss = [t for t in tokens if not has(" | ".join(st["lines"]), t)]
                if miss:
                    bad.append("%s: shown in full, lacks %s: %r" % (lid, miss, st["lines"]))
    for lid, st in got["state"].items():
        if st.get("shown"):
            held = set(re.findall(r"\d[\d,]*", " ".join(" ".join(t) for t in (got["texts"].get(lid) or {}).values())))
            extra = set(re.findall(r"\d[\d,]*", " ".join(st["lines"]))) - held
            if extra:
                bad.append("%s: shown figures %s are in none of its forms" % (lid, sorted(extra)))
    return bad


def overlaps(rects):
    return [(a["id"], b["id"]) for i, a in enumerate(rects) for b in rects[i + 1:]
            if a["x"] < b["x"] + b["w"] - 0.5 and b["x"] < a["x"] + a["w"] - 0.5 and a["y"] < b["y"] + b["h"] - 0.5 and b["y"] < a["y"] + a["h"] - 0.5]


def pim_off(p, source):
    """Off with &plant=2d (the model is the default since 25 Nov 2026): plain, and view=cheese: no in-map frame, no message to one, no request for twin-dairy, no page error."""
    for extra in ("&plant=2d", "&plant=2d&view=cheese"):
        browser, page, seen, asked = twin_edge(p, source, ALARM_AT, extra)
        try:
            page.mouse.move(800, 450)
            page.mouse.wheel(0, -300)
            page.wait_for_timeout(2500)
            r = page.evaluate("({ frame: !!document.getElementById('pim-frame'), iframes: [...document.querySelectorAll('iframe')].map(f => f.src), pim: TWIN.pim, "
                              "hidden: document.querySelectorAll('[data-pim]').length, cls: document.getElementById('stage').classList.contains('pim'), sw: (" + NO_SWITCH + ")() })")
            asked_3d = [u for m, u in asked if "twin-dairy" in u]
            check("plant in map, off with plant=2d (%s): the drawing shows (nothing put away), no frame, no dairy-inmap message, no request for twin-dairy, "
                  "no switch 'Drawing | 3D model' on the title, no page error" % extra.lstrip("&"),
                  not r["frame"] and not [f for f in r["iframes"] if "twin-dairy" in f] and not [f for f in page.frames if "twin-dairy" in f.url]
                  and r["pim"]["on"] is False and r["pim"]["sent"] == 0 and r["hidden"] == 0 and not r["cls"] and r["sw"]["made"] == 0 and not r["sw"]["visible"]
                  and not asked_3d and not quiet(seen), (r, asked_3d[:2], seen[:2]))
        finally:
            browser.close()


def pim_on(p, source):
    """On: the frame, the drawing put away, the plate on the twin's rectangle (also after a zoom and a pan), labels = reads, no overlap, then off again."""
    browser, page, seen, asked = twin_edge(p, source, ALARM_AT, "&plant=&view=cheese")      # plant= with no value: the page's own default, the model (the helper adds plant=2d to an address without plant=)
    try:
        frame = model_frame(page)
        m, f = settled(page, frame)
        gone = page.evaluate(HIDDEN)
        check("plant in map: by default (plant= with no value) the frame appears and is ready, the drawn dairy is put away (every marked drawing hidden)",
              m["pim"]["on"] and m["pim"]["ready"] and m["pim"]["shown"] and f["im"]["ready"] and gone["pim"] and gone["all"] > 20 and gone["none"] == gone["all"],
              {"pim": m["pim"], "hidden": gone})
        want = label_tokens(source, ALARM_AT)
        got = frame.evaluate(LABELS)
        check("plant in map: the twin's clock reaches the frame (as_of, records_as_of) and the frame's labels show the reads' figures "
              "(vats' make lot and litres, lines' lot and packs, silos' litres, tonnes ripening, pallets in the cold store)",
              f["as_of"] == f["records"] == ALARM_AT == page.evaluate("TWIN.as_of") and len(want) >= 12 and not label_diffs(got, want),
              (f["as_of"], f["records"], label_diffs(got, want)[:6], len(want)))
        r1, plate1 = got["rects"], got["plate"]
        check("plant in map: shown labels do not overlap (level %s, plate %s px, %d shown)" % (got["level"], got["plate"], len(r1)), len(r1) >= 8 and not overlaps(r1), (len(r1), overlaps(r1)))
        d0, in0 = corner_diff(m, f), inside_box(m)
        check("plant in map: the frame's plate corners equal the twin's rectangle within 3 px, the rectangle lies in the dairy box on the map",
              d0 <= 3 and in0, (d0, in0, m["pim"]["rect"], f["im"]["plate"]))
        before = m
        page.mouse.move(1000, 560)
        page.mouse.wheel(0, -500)
        m, f = settled(page, frame)
        d1 = corner_diff(m, f)
        check("plant in map: after a zoom in by the wheel the map moved and the plate corners still equal the rectangle within 3 px",
              before["map"] != m["map"] and before["pim"]["rect"] != m["pim"]["rect"] and d1 <= 3 and inside_box(m), (d1, before["map"], m["map"], m["pim"]["rect"]))
        got = frame.evaluate(LABELS)
        r2 = got["rects"]
        check("plant in map: after the zoom in (plate %s px, was %s) the %d shown labels still equal the reads and do not overlap" % (got["plate"], plate1, len(r2)),
              len(r2) >= 4 and not overlaps(r2) and not label_diffs(got, want) and f["as_of"] == ALARM_AT, (overlaps(r2), label_diffs(got, want)[:4], len(r2)))
        before = m
        page.mouse.move(900, 600)
        page.mouse.down()
        page.mouse.move(700, 520, steps=12)
        page.mouse.up()
        m, f = settled(page, frame)
        d2 = corner_diff(m, f)
        check("plant in map: after a pan by the mouse the map moved and the plate corners still equal the rectangle within 3 px",
              before["map"] != m["map"] and before["pim"]["rect"] != m["pim"]["rect"] and d2 <= 3 and inside_box(m), (d2, before["map"], m["map"], m["pim"]["rect"]))
        # the owner's word, 26 Nov 2026 (issue 270): no switch "Drawing | 3D model" on the dairy box's title; the drawing only by &plant=2d (pim_off)
        sw = page.evaluate(NO_SWITCH)
        check("plant in map: the dairy box's title carries no switch 'Drawing | 3D model' (none made, no such button visible) while the model shows, no page error, no console error",
              sw["made"] == 0 and not sw["visible"] and page.evaluate("TWIN.pim.on && TWIN.pim.shown") and not quiet(seen), (sw, quiet(seen)[:3]))
        check("plant in map: the twin writes nothing (GET only) while the model is on", not [u for m_, u in asked if m_ != "GET"], [u for m_, u in asked if m_ != "GET"][:2])
    finally:
        browser.close()


def pim_follow(p, source):
    browser, page, seen, asked = twin_edge(p, source, ALARM_AT, "&plant=3d&view=cheese&lot=" + LOTP)
    try:
        frame = model_frame(page)
        page.wait_for_function("l => TWIN.pim.follow === l", arg=LOTP, timeout=60000)
        page.wait_for_timeout(2500)
        st = frame.evaluate(LABELS)
        amber = sorted(k for k, v in st["state"].items() if v.get("tone") == "amber")
        n = len([x for x in api("cold-pallets", source, ALARM_AT)["pallets"] if x["lot_id"] == LOTP])
        check("plant in map: following lot %s in the twin: TWIN.pim.follow is the lot, the frame marks its %d pallets and a label turns amber" % (LOTP, n),
              page.evaluate("TWIN.pim.follow") == LOTP and bool(st["marked"]) and st["marked"]["pallets"] == n > 0 and "cold" in amber, (st["marked"], amber))
        page.evaluate("document.getElementById('simfolb').click()")
        page.wait_for_function("TWIN.pim.follow === null", timeout=60000)
        page.wait_for_timeout(2500)
        st = frame.evaluate(LABELS)
        check("plant in map: stopping the follow clears it in the frame (no marks, no amber label), no page error",
              st["marked"] is None and not [k for k, v in st["state"].items() if v.get("tone") == "amber"] and not quiet(seen), (st["marked"], quiet(seen)[:2]))
    finally:
        browser.close()


def pim_play(p, source, start):
    """Play in the twin on its own fresh run (this group's server only), pause: the frame is on the twin's clock and a label changed."""
    from datetime import datetime, timedelta
    browser, page, seen, asked = twin_edge(p, source, start, "&plant=3d&view=cheese")
    try:
        frame = model_frame(page)
        page.wait_for_timeout(2500)
        before = frame.evaluate(LABELS)
        until = (datetime.fromisoformat(start) + timedelta(hours=2)).isoformat()[:16]
        page.click("#simplay")
        page.wait_for_function("u => TWIN.as_of >= u", arg=until, timeout=120000)
        page.click("#simplay")
        page.wait_for_function("!TWIN.busy && document.getElementById('simplay').textContent === 'Play'", timeout=60000)
        stop_at = page.evaluate("TWIN.as_of")
        frame.wait_for_function("t => window.__state.as_of === t && window.__state.records_as_of === t", arg=stop_at, timeout=60000)
        page.wait_for_timeout(1500)
        after = frame.evaluate(LABELS)
        f = frame.evaluate(IN_FRAME)
        changed = sorted(k for k in after["state"] if after["state"][k]["lines"] != (before["state"].get(k) or {}).get("lines"))
        check("plant in map: Play in the twin from %s, paused at %s: the frame's as_of and records_as_of are the twin's clock, and %d label texts changed" % (start, stop_at, len(changed)),
              f["as_of"] == f["records"] == stop_at > start and bool(changed), (f["as_of"], f["records"], stop_at, changed[:6]))
        want = label_tokens(source, stop_at)
        check("plant in map: after Play the frame's labels show the reads' figures at the paused minute, no page error",
              not label_diffs(after, want) and f["im"]["ready"] and not quiet(seen), (label_diffs(after, want)[:5], quiet(seen)[:2]))
    finally:
        browser.close()


def pim_alone(p, source):
    """The labels on the model alone (twin-dairy.html?...&labels=1), at one time."""
    browser = p.chromium.launch(channel="msedge", headless=False, args=EDGE)
    try:
        page = browser.new_page(viewport={"width": 1600, "height": 900})
        seen, asked = watch(page)
        page.set_default_timeout(600000)
        page.goto(PAGE + "?%s&as_of=%s&labels=1" % ("&".join("%s=%s" % kv for kv in source.items()), TIME_H))
        page.wait_for_function("window.__ready === true || window.__error", timeout=240000)
        page.wait_for_function("window.DAIRY && DAIRY.labels && window.__state && window.__state.labels && Object.keys(window.__state.labels).length > 10", timeout=120000)
        page.wait_for_timeout(2000)
        got = page.evaluate(LABELS)
        want = label_tokens(source, TIME_H)
        shown = [k for k, v in got["state"].items() if v.get("shown")]
        check("labels alone (twin-dairy.html?...&labels=1 at %s): %d labels shown (plate %s px), every figure equals the reads, none overlap" % (TIME_H, len(shown), got["plate"]),
              got["as_of"] == TIME_H and len(shown) >= 5 and len(want) >= 12 and not label_diffs(got, want) and not overlaps(got["rects"]) and not quiet(seen),
              (label_diffs(got, want)[:6], overlaps(got["rects"]), quiet(seen)[:2], len(shown)))
    finally:
        browser.close()


# ---- a click on the plant model in the map (#281): the twin asks the frame what is under the point, draws its record card, and follows its lot ----
PICK_AT = "2026-11-03T05:30"      # the history: two trucks loading at the dock (no lots yet), two tankers at the bays
PICK_JUMP = "2026-11-03T15:30"    # a paused jump on the history: a line's card is read again
PIM_CARD = ("() => { const e = document.getElementById('pim-card'), g = document.getElementById('pim-ring'), f = document.getElementById('pim-frame').getBoundingClientRect(), "
        "b = e && !e.hidden ? e.getBoundingClientRect() : null, r = g && !g.hidden ? g.getBoundingClientRect() : null; "
        "return { card: TWIN.pim.card, last: TWIN.pim.last, sel: TWIN.selected || null, follow: TWIN.pim.follow, drawer: document.getElementById('simdrawer').classList.contains('on'), "
        "text: e && !e.hidden ? e.innerText : '', buttons: e ? [...e.querySelectorAll('button[data-pim-lot]')].map(x => x.getAttribute('data-pim-lot')) : [], "
        "box: b && { x: b.left, y: b.top, w: b.width, h: b.height }, ring: r && { x: r.left + r.width / 2 - f.left, y: r.top + r.height / 2 - f.top }, "
        "frame: { x: f.left, y: f.top, w: f.width, h: f.height }, focus: document.activeElement && document.activeElement.id }; }")


def spots(frame, kind, n=3):
    return frame.evaluate("([k, n]) => DAIRY.inmap.spots(k, n)", [kind, n])


def tap(page, s, wait=900):
    f = page.evaluate("(() => { const r = document.getElementById('pim-frame').getBoundingClientRect(); return [r.left, r.top]; })()")
    page.mouse.click(f[0] + s["x"], f[1] + s["y"])
    page.wait_for_timeout(wait)
    return page.evaluate(PIM_CARD)


def card_follows(page, frame, at, kind):
    """The card follows its thing: the frame's own pick at the ring's point (in the frame's pixels) is the same thing."""
    c = page.evaluate(PIM_CARD)
    if not c["ring"] or not c["card"]:
        return False, c
    a = frame.evaluate("([x, y]) => DAIRY.inmap.pickAt(x, y)", [c["ring"]["x"], c["ring"]["y"]])
    return bool(a.get("hit")) and a.get("kind") == kind and a.get("id") == c["card"]["id"], (c["ring"], {k: a.get(k) for k in ("hit", "kind", "id", "blocked")})


def clear_of(box, rects):
    return box and not [r for r in rects if box["x"] < r["x"] + r["w"] and r["x"] < box["x"] + box["w"] and box["y"] < r["y"] + r["h"] and r["y"] < box["y"] + box["h"]]


def pim_pick(p, source):
    """On the run with alarm A, the halls at 15:00: a line, a pallet, a vat; Follow; the card on the map; what never picks; what closes it."""
    browser, page, seen, asked = twin_edge(p, source, ALARM_AT, "&plant=3d&view=halls")
    try:
        frame = model_frame(page)
        settled(page, frame)
        page.wait_for_timeout(1500)
        d = api("dairy", source, ALARM_AT, days=2)
        cold = {x["pallet_id"]: x for x in api("cold-pallets", source, ALARM_AT)["pallets"]}
        # a line, nothing followed: the card, and its lot followed at once (as the drawing did)
        sl = spots(frame, "line", 1)
        c = tap(page, sl[0]) if sl else {}
        lid = sl[0]["id"] if sl else None
        run = open_row([x for x in d["pack_runs"] if x["line_id"] == lid], ALARM_AT) if lid else None
        lot = run["lot_id"] if run else None
        ok = bool(c.get("card")) and c["card"]["kind"] == "line" and c["card"]["id"] == lid and c["card"]["shown"] and ("Line " + str(lid)) in c["text"] and bool(lot) and lot in c["text"]
        if ok:
            page.wait_for_function("l => TWIN.selected === l && TWIN.pim.follow === l", arg=lot, timeout=60000)
            try:
                frame.wait_for_function("window.__state.drawn && window.__state.drawn.marked", timeout=60000)      # the frame's own trace read, then its amber
            except Exception:                                                                                        # noqa: BLE001
                pass
            page.wait_for_timeout(1000)
            c = page.evaluate(PIM_CARD)
        marked = frame.evaluate("window.__state.drawn && window.__state.drawn.marked")
        parts = {"card": ok, "sel": c.get("sel") == lot, "follow": c.get("follow") == lot, "drawer": c.get("drawer"), "auto": (c.get("card") or {}).get("auto") == lot,
                 "says": ("Following lot " + str(lot)) in (c.get("text") or ""), "amber": bool(marked)}
        check("plant in map, a click on a line (%s, nothing followed): its record card beside it with the running lot of /api/dairy (%s), and the lot followed at once "
              "(TWIN.selected, the drawer open, the frame's amber), 'Following lot' on the card" % (lid, lot),
              all(parts.values()), {"parts": parts, "spot": sl[:1], "last": c.get("last"), "card": c.get("card"), "text": (c.get("text") or "")[-160:]})
        # a pallet, another lot followed: the card, a button per lot, nothing moves until it is pressed
        sp = [s for s in spots(frame, "pallet", 12) if cold.get(s["id"]) and cold[s["id"]]["lot_id"] != lot]
        c = tap(page, sp[0]) if sp else {}
        row = cold.get(sp[0]["id"]) if sp else None
        want = [row["sscc"], row["lot_id"], row["bin"], row["stock_type"]] if row else []
        check("plant in map, a click on a pallet (%s) while lot %s is followed: the card says the SSCC, lot, bin and stock type of /api/cold-pallets, one button "
              "'Follow lot %s', and the followed lot is unchanged" % (sp[0]["id"] if sp else None, lot, row and row["lot_id"]),
              bool(row) and c["card"] and c["card"]["kind"] == "pallet" and all(str(w) in c["text"] for w in want) and c["buttons"] == [row["lot_id"]] and c["sel"] == lot and c["card"]["auto"] is None,
              {"spot": sp[:1], "want": want, "card": c.get("card"), "buttons": c.get("buttons"), "sel": c.get("sel"), "text": (c.get("text") or "")[:300]})
        if row:
            page.click("#pim-card button[data-pim-lot]")
            page.wait_for_function("l => TWIN.selected === l && TWIN.pim.follow === l", arg=row["lot_id"], timeout=60000)
            page.wait_for_timeout(1500)
        c = page.evaluate(PIM_CARD)
        alarms = frame.evaluate("DAIRY.alarm && DAIRY.alarm.rects ? DAIRY.alarm.rects() : []")
        fx, fy = c["frame"]["x"], c["frame"]["y"]
        on_stage = [{"x": r["x"] + fx, "y": r["y"] + fy, "w": r["w"], "h": r["h"]} for r in alarms]
        check("plant in map: pressing 'Follow lot %s' follows it (TWIN.selected, the frame's follow), the card says 'Following lot', stays on the model's view "
              "(not over the drawer), and covers none of the %d alarm labels" % (row and row["lot_id"], len(alarms)),
              bool(row) and c["sel"] == row["lot_id"] and c["follow"] == row["lot_id"] and ("Following lot " + row["lot_id"]) in c["text"] and bool(c["box"])
              and c["box"]["x"] + c["box"]["w"] <= c["frame"]["x"] + c["frame"]["w"] + 1 and clear_of(c["box"], on_stage),
              {"sel": c.get("sel"), "box": c.get("box"), "frame": c.get("frame"), "alarms": on_stage, "text": (c.get("text") or "")[-120:]})
        # the card moves with the map: a zoom by the wheel and a pan by the mouse (both away from the card, which keeps the wheel and the drag for itself)
        b = c["box"] or {"x": 0, "y": 0, "w": 0, "h": 0}
        wx = c["frame"]["x"] + (c["frame"]["w"] * 0.85 if b["x"] < c["frame"]["w"] / 2 else c["frame"]["w"] * 0.15)
        page.mouse.move(wx, c["frame"]["y"] + c["frame"]["h"] * 0.3)
        page.mouse.wheel(0, 240)
        settled(page, frame)
        page.wait_for_timeout(800)
        z_ok, z = card_follows(page, frame, ALARM_AT, "pallet")
        x0, y0 = wx, c["frame"]["y"] + c["frame"]["h"] - 60
        last0 = page.evaluate("TWIN.pim.last")
        page.mouse.move(x0, y0)
        page.mouse.down()
        page.mouse.move(x0 + 90, y0 - 40, steps=8)
        page.mouse.up()
        settled(page, frame)
        page.wait_for_timeout(800)
        p_ok, pz = card_follows(page, frame, ALARM_AT, "pallet")
        last = page.evaluate("TWIN.pim.last")
        check("plant in map: the card stays on its pallet after a zoom by the wheel and a pan by the mouse (the frame's own pick at the card's ring is the same pallet), "
              "and the drag picked nothing",
              z_ok and p_ok and page.evaluate("TWIN.pim.card && TWIN.pim.card.id") == (sp[0]["id"] if sp else 0) and last == last0, {"zoom": z, "pan": pz, "last": [last0, last]})
        # a vat: the card only, the honest line, the followed lot unchanged
        sel0 = page.evaluate("TWIN.selected")
        sv = spots(frame, "vat", 1)
        c = tap(page, sv[0]) if sv else {}
        mk = open_row([x for x in d["make_orders"] if x["vat_id"] == (sv[0]["id"] if sv else None)], ALARM_AT) or {}
        lastmk = max([x for x in d["make_orders"] if x["vat_id"] == (sv[0]["id"] if sv else None) and x.get("t_end") and x["t_end"] <= ALARM_AT], key=lambda x: x["t_end"], default={})
        m = mk.get("make_lot_id") or lastmk.get("make_lot_id")
        check("plant in map, a click on a vat (%s): its card with make lot %s from /api/dairy, the plain line that the records trace forward from a pack lot, "
              "no Follow button, the followed lot unchanged" % (sv[0]["id"] if sv else None, m),
              bool(c.get("card")) and c["card"]["kind"] == "vat" and bool(m) and m in c["text"] and "trace forward from a pack lot" in c["text"] and not c["buttons"] and c["sel"] == sel0,
              {"card": c.get("card"), "text": (c.get("text") or "")[:300]})
        # what never picks: a station's label, an alarm label; the empty ground closes; Esc closes
        labs = frame.evaluate("DAIRY.labels.rects().filter(r => ['cold', 'vats', 'silos', 'dock', 'packing', 'bays'].includes(r.id))")
        alarms = frame.evaluate("DAIRY.alarm && DAIRY.alarm.rects ? DAIRY.alarm.rects() : []")      # where they stand now (the map moved)
        tests = [{"x": r["x"] + r["w"] / 2, "y": r["y"] + r["h"] / 2, "id": r["id"]} for r in (labs[:1] + alarms[:1])]
        blocked = []
        for t in tests:
            under = page.evaluate("([x, y]) => { const f = document.getElementById('pim-frame').getBoundingClientRect(); return document.elementsFromPoint(f.left + x, f.top + y).slice(0, 3).map(e => e.tagName + '#' + e.id + '.' + (e.getAttribute('class') || '')); }", [t["x"], t["y"]])
            c = tap(page, t, 600)
            blocked.append((t["id"], c["last"] and c["last"]["blocked"], c["card"] and c["card"]["kind"], under))
        check("plant in map: a click on a station's label (%s) and on an alarm label (%d shown) picks nothing: the vat's card stays as it was"
              % ([t["id"] for t in tests], len(alarms)),
              len(tests) >= 1 and all(b[1] is True and b[2] == "vat" for b in blocked), blocked)
        grounds = frame.evaluate("""() => { const r = window.__inmap.rect, W = innerWidth, H = innerHeight, out = [];
            for (let i = 1; i < 40; i++) for (let j = 1; j < 40; j++) { const x = r.x + r.w * i / 40, y = r.y + r.h * j / 40;
              if (x < 8 || y < 8 || x > W - 8 || y > H - 8) continue; const a = DAIRY.inmap.pickAt(x, y); if (a.hit === false && !a.blocked) out.push({ x, y }); } return out; }""")
        ground = page.evaluate("""g => { const f = document.getElementById('pim-frame').getBoundingClientRect(), s = document.getElementById('simmap'), c = document.getElementById('pim-card'), b = c && !c.hidden ? c.getBoundingClientRect() : null;
            return g.find(p => { const e = document.elementFromPoint(f.left + p.x, f.top + p.y); return e && (e === s || s.contains(e))
              && !(b && f.left + p.x > b.left - 8 && f.left + p.x < b.right + 8 && f.top + p.y > b.top - 8 && f.top + p.y < b.bottom + 8); }) || null; }""", grounds)
        c = tap(page, ground) if ground else {}
        closed = ground is not None and c.get("card") is None
        sv2 = spots(frame, "silo", 1)
        c = tap(page, sv2[0]) if sv2 else {}
        opened = bool(c.get("card")) and c["card"]["kind"] == "silo" and c["focus"] == "pim-card"
        silo = {"spot": sv2[:1], "card": c.get("card"), "last": c.get("last"), "focus": c.get("focus")}
        page.keyboard.press("Escape")
        page.wait_for_timeout(500)
        c = page.evaluate(PIM_CARD)
        check("plant in map: a click on the model's empty ground closes the card; a silo opens its card with the focus on it; Esc closes it, the drawer stays",
              closed and opened and c["card"] is None and c["drawer"], {"ground": ground, "closed": closed, "silo": silo, "after": c.get("card"), "drawer": c.get("drawer")})
        # the full-screen 3D and the country view put the card away for good
        c = tap(page, sv2[0]) if sv2 else {}
        had = bool(c.get("card"))
        page.evaluate("document.querySelector('#v3-switch [data-v3=\"3d\"]').click()")
        page.wait_for_function("document.getElementById('stage').classList.contains('v3d')", timeout=60000)
        page.wait_for_timeout(1500)
        in3d = page.evaluate("TWIN.pim.card")
        page.evaluate("document.querySelector('#v3-switch [data-v3=\"2d\"]').click()")
        page.wait_for_function("!document.getElementById('stage').classList.contains('v3d') && TWIN.pim.shown", timeout=120000)
        page.wait_for_timeout(1500)
        back = page.evaluate("TWIN.pim.card")
        c = tap(page, sv2[0]) if sv2 else {}
        had2 = bool(c.get("card"))
        page.evaluate("__GEO.go('whole')")
        page.wait_for_timeout(4000)
        tilt = page.evaluate("TWIN.pim.card")
        page.evaluate("__GEO.go('halls')")
        page.wait_for_function("TWIN.pim.shown && TWIN.pim.rect", timeout=60000)
        page.wait_for_timeout(4000)
        check("plant in map: the full-screen 3D closes the card and it does not come back in 2D; the country view closes it and it does not come back; no page error",
              had and in3d is None and back is None and had2 and tilt is None and page.evaluate("TWIN.pim.card") is None and not quiet(seen),
              {"had": had, "in3d": in3d, "back": back, "had2": had2, "tilt": tilt, "errors": quiet(seen)[:2]})
    finally:
        browser.close()


def pim_pick_clock(p, source):
    """On the history (read only): a truck at the dock, then the clock past its recorded departure; a line's card read again after a paused jump."""
    browser, page, seen, asked = twin_edge(p, source, PICK_AT, "&plant=3d&view=cold")
    try:
        frame = model_frame(page)
        settled(page, frame)
        page.wait_for_timeout(1500)
        mv = api("moves", source, PICK_AT, days=4)
        later = {t["truck_id"]: t for t in api("moves", source, PICK_JUMP, days=4)["trucks"]}
        # a truck whose departure the records hold by PICK_JUMP (a planned departure is not one: such a truck stays at the dock)
        gone = lambda i: bool(later.get(i)) and "t_depart" not in (later[i].get("planned") or []) and (later[i].get("t_depart") or "9")[:16] < PICK_JUMP
        st = [s for s in spots(frame, "truck", 4) if gone(s["id"])]
        c = tap(page, st[0]) if st else {}
        tk = next((t for t in mv["trucks"] if st and t["truck_id"] == st[0]["id"]), None)
        check("plant in map, a click on a truck loading at the dock (%s, %s): its card with the customer's GLN of /api/moves, the plain line that a truck's lots "
              "are recorded at its departure, no Follow button" % (st[0]["id"] if st else None, PICK_AT[11:]),
              bool(tk) and bool(c.get("card")) and c["card"]["kind"] == "truck" and tk["customer_gln"] in c["text"] and "recorded at its departure" in c["text"] and not c["buttons"],
              {"spot": st[:1], "last": c.get("last"), "card": c.get("card"), "text": (c.get("text") or "")[:300]})
        dep = later.get(st[0]["id"], {}).get("t_depart") if st else None
        if dep and dep[:16] < PICK_JUMP:
            page.evaluate("t => { const i = document.getElementById('twin-jump'); i.value = t; document.getElementById('twin-go').click(); }", PICK_JUMP)
            page.wait_for_function("t => TWIN.as_of === t && !TWIN.busy", arg=PICK_JUMP, timeout=120000)
            frame.wait_for_function("t => window.__state.as_of === t && window.__state.records_as_of === t", arg=PICK_JUMP, timeout=120000)
            page.wait_for_timeout(1500)
        c = page.evaluate(PIM_CARD)
        check("plant in map: after a paused jump past the truck's recorded departure (%s, to %s) its card is closed" % (dep, PICK_JUMP[11:]),
              bool(dep) and dep[:16] < PICK_JUMP and page.evaluate("TWIN.as_of") == PICK_JUMP and c["card"] is None, {"dep": dep, "card": c.get("card")})
        page.evaluate("__GEO.go('halls')")
        page.wait_for_function("TWIN.pim.shown && TWIN.pim.rect", timeout=60000)
        settled(page, frame)
        page.wait_for_timeout(1500)
        sl = spots(frame, "line", 1)
        c = tap(page, sl[0]) if sl else {}
        before = (c.get("card") or {}).get("as_of"), c.get("text")
        back = "2026-11-03T15:00"
        page.evaluate("t => { const i = document.getElementById('twin-jump'); i.value = t; document.getElementById('twin-go').click(); }", back)
        page.wait_for_function("t => TWIN.as_of === t && !TWIN.busy", arg=back, timeout=120000)
        frame.wait_for_function("t => window.__state.as_of === t && window.__state.records_as_of === t", arg=back, timeout=120000)
        page.wait_for_timeout(1500)
        c = page.evaluate(PIM_CARD)
        d = api("dairy", source, back, days=2)
        run = open_row([x for x in d["pack_runs"] if sl and x["line_id"] == sl[0]["id"]], back)
        ps = run and run.get("packs_so_far")
        check("plant in map: a line's card is read again after a paused jump (%s to %s): it stays open and says the lot and packs so far of /api/dairy at the new time, no page error"
              % (PICK_JUMP[11:], back[11:]),
              before[0] == PICK_JUMP and bool(c.get("card")) and c["card"]["as_of"] == back and bool(run) and run["lot_id"] in c["text"]
              and (not ps or num_s(ps["qty"]) in c["text"]) and c["text"] != before[1] and not quiet(seen),
              {"before": before, "card": c.get("card"), "text": c.get("text"), "lot": run and run["lot_id"], "packs": ps and ps.get("qty"), "errors": quiet(seen)[:2]})
    finally:
        browser.close()


def pim_pick_2d(p, source):
    """With the drawing (&plant=2d) a click on a line's band still follows its lot, as before; no card of the model."""
    browser, page, seen, asked = twin_edge(p, source, ALARM_AT, "&plant=2d&view=halls")
    try:
        page.wait_for_timeout(1500)
        b = page.evaluate("(() => { const e = document.getElementById('simb1'); if (!e) return null; const r = e.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; })()")
        if b:
            page.mouse.click(b["x"], b["y"])
            page.wait_for_timeout(1500)
        r = page.evaluate("({ sel: TWIN.selected || null, drawer: document.getElementById('simdrawer').classList.contains('on'), card: !!document.getElementById('pim-card'), frame: !!document.getElementById('pim-frame') })")
        check("plant in map off (&plant=2d): a click on line 1's band in the drawing still follows its lot (the drawer opens on a lot), no model card, no frame",
              bool(b) and bool(r["sel"]) and r["drawer"] and not r["card"] and not r["frame"], (b, r))
    finally:
        browser.close()


def plantmap(p, source, play_source, play_start):
    pim_off(p, source)
    pim_on(p, source)
    pim_follow(p, source)
    pim_alone(p, source)
    pim_play(p, play_source, play_start)
    guarded("plant in map, clicks", lambda: pim_pick(p, source))
    guarded("plant in map, clicks and the clock", lambda: pim_pick_clock(p, {"db": "twin"}))
    guarded("plant in map, drawing clicks", lambda: pim_pick_2d(p, source))


# ---- wave 4: the alarm on the model (#265 to #268): every figure on the model is the answer of alarms, scope, notice and cold-pallets ----
# Each expected value is worked out HERE from reads this script fetches itself over HTTP at the same as_of; never from the page's own
# numbers, a builder's script or a fixed figure. A part that is missing (no label, no state key, no door) FAILS; nothing is skipped.
W4_BEFORE = "2026-11-03T12:00"        # three hours before the alarm is recorded
W4_FROM = "2026-11-03T14:00"          # play from one hour before the alarm ...
W4_AFTER = "2026-11-03T15:30"         # ... to 30 minutes after it (the run's cursor is moved there by the group)
W4_SIZE = (1600, 900)
W4_IDS = ("A1", "A2", "A3", "A4")
NOT_READ = "could not be read"


def alarm_want(source, at):
    """The alarm at `at` and everything the model must show for it, from the API alone; None when the records hold no alarm by then."""
    rows = [a for a in api("alarms", source, at) if a.get("classification") == "alarm" and a.get("t_recorded") and a["t_recorded"] <= at]
    if not rows:
        return None
    al = max(rows, key=lambda a: (a["t_recorded"], a["sample_id"]))
    sc = api("scope", source, at, trigger=al["sample_id"], brief=1)
    groups = {k: sorted(x["lot"] for x in (sc.get("groups") or {}).get(k, [])) for k in ("affected", "uncertain", "suspect")}
    lots = sorted(set(groups["affected"]) | set(groups["uncertain"]) | set(groups["suspect"]))
    nt = api("notice", source, at, lots=",".join(lots))
    cold = [p for p in api("cold-pallets", source, at)["pallets"] if p["lot_id"] in set(lots)]
    by = {}
    for p in cold:
        by[p["aisle"]] = by.get(p["aisle"], 0) + 1
    t = nt["totals"]
    return {"alarm": al, "trigger": al["sample_id"], "equipment": al.get("equipment"), "counts": sc["counts"], "groups": groups, "lots": lots,
            "machines": sorted({w["machine"] for w in sc.get("windows") or []}), "lines": sorted({x["line_id"] for x in nt["lots"] if x.get("line_id")}),
            "in_store": t["pallets_in_cold_store"], "rows": cold, "by_aisle": by, "bins": sorted(p["bin"] for p in cold), "pallet_ids": sorted(p["pallet_id"] for p in cold),
            "left": t["pallets_despatched"], "customers": t["customers"], "road_pallets": t["pallets_on_trucks"], "road_trucks": t["trucks_on_road"],
            "list": sorted((c["name"], c.get("town"), c["pallets"]) for c in nt["customers"])}


def eq_to(bad):
    def eq(name, got, exp):
        if got != exp:
            bad.append("%s: page %r, reads %r" % (name, got, exp))
    return eq


def view_missing(s):
    """The parts of the contract (README, Wave 4) that must be there; what is not there is said plainly."""
    out = []
    if not s.get("alarm_view"):
        out.append("state.alarm_view is missing")
    labels = s.get("alarm_labels") or {}
    out += ["state.alarm_labels.%s is missing" % i for i in W4_IDS if not labels.get(i)]
    out += ["state.drawn.%s is missing" % k for k in ("scope_pallets", "scope_bins", "scope_machines") if k not in (s.get("drawn") or {})]
    return out


def scope_diffs(s, w):
    av, bad = s.get("alarm_view") or {}, []
    eq = eq_to(bad)
    eq("trigger", av.get("trigger"), w["trigger"])
    eq("failed", av.get("failed"), None)
    eq("counts", av.get("counts"), w["counts"])
    lots = av.get("lots") or {}
    for k in ("affected", "uncertain", "suspect"):
        eq("lots." + k, sorted(lots.get(k) or []), w["groups"][k])
    eq("lots.all", sorted(lots.get("all") or []), w["lots"])
    eq("lines", sorted(av.get("lines") or []), w["lines"])
    return bad


def store_diffs(s, w):
    st, bad = (s.get("alarm_view") or {}).get("in_store") or {}, []
    eq = eq_to(bad)
    if not st:
        return ["in_store is missing"]
    eq("in-store pallets (notice.totals.pallets_in_cold_store)", st.get("pallets"), w["in_store"])
    eq("in-store pallets (cold-pallets rows of the scope's lots)", st.get("pallets"), len(w["rows"]))
    eq("in-store pallets per aisle", st.get("by_aisle"), w["by_aisle"])
    eq("in-store pallet ids", sorted(p["pallet_id"] for p in st.get("rows") or []), w["pallet_ids"])
    return bad


def left_diffs(s, w):
    lf, bad = (s.get("alarm_view") or {}).get("left") or {}, []
    eq = eq_to(bad)
    if not lf:
        return ["left is missing"]
    eq("pallets left", lf.get("pallets"), w["left"])
    eq("customers", lf.get("customers"), w["customers"])
    eq("on the road: pallets", (lf.get("on_road") or {}).get("pallets"), w["road_pallets"])
    eq("on the road: trucks", (lf.get("on_road") or {}).get("trucks"), w["road_trucks"])
    eq("customer list (name, town, pallets)", sorted((c.get("name"), c.get("town"), c.get("pallets")) for c in lf.get("list") or []), w["list"])
    return bad


def model_diffs(s, w):
    d, bad = s.get("drawn") or {}, []
    eq = eq_to(bad)
    eq("drawn.scope_pallets", d.get("scope_pallets"), w["in_store"])
    eq("drawn.scope_pallets and the cold-pallets rows", d.get("scope_pallets"), len(w["rows"]))
    eq("drawn.scope_bins", sorted(d.get("scope_bins") or []), w["bins"])
    lacking = [m for m in w["machines"] if m not in (d.get("scope_machines") or [])]
    if lacking or not w["machines"]:
        bad.append("drawn.scope_machines %r lacks the windows' machines %r" % (d.get("scope_machines"), lacking or w["machines"]))
    return bad


ALARM_DOM = """() => { const out = {}; for (const e of document.querySelectorAll('.dairy-alarm-label')) {
    const r = e.getBoundingClientRect(), cs = getComputedStyle(e), id = e.getAttribute('data-id');
    out[id] = { text: [...e.children].filter(c => !c.classList.contains('n')).map(c => c.textContent).join(' | '), n: (e.querySelector('.n') || {}).textContent || null,
                x: r.left, y: r.top, w: r.width, h: r.height, display: cs.display, visibility: cs.visibility, opacity: +cs.opacity, compact: e.classList.contains('is-compact') }; }
  return { dom: out, W: window.innerWidth, H: window.innerHeight, body: document.body.classList.contains('dairy-alarm-on') }; }"""


def alarm_snap(page):
    return dict(page.evaluate(ALARM_DOM), state=state_of(page))


def shown(d, W, H):
    return bool(d) and d["display"] != "none" and d["visibility"] != "hidden" and d["opacity"] > 0 and d["w"] > 0 and d["h"] > 0 \
        and d["x"] >= 0 and d["y"] >= 0 and d["x"] + d["w"] <= W + 0.5 and d["y"] + d["h"] <= H + 0.5


def wait_alarm(page, n=4):
    try:
        page.wait_for_function("n => { const l = window.__state && window.__state.alarm_labels; return !!l && Object.values(l).filter(x => x.shown).length >= n; }",
                               arg=n, timeout=45000)
    except Exception:                                              # noqa: BLE001 - the checks say what is missing
        pass
    page.wait_for_timeout(400)


def need_tokens(w):
    """What each label must hold, as (text that must be in the label) patterns; figures from the reads, never a sentence."""
    c = w["counts"]
    a2 = [str(c["affected"]), str(c["uncertain"])] + ([str(c["suspect"])] if c.get("suspect") else [])
    return {"A1": [w["equipment"], w["trigger"]], "A2": a2, "A3": [str(w["in_store"])], "A4": [str(w["left"]), str(w["customers"])] + ([str(w["road_pallets"]), str(w["road_trucks"])] if w["road_trucks"] else [])}


def label_text_diffs(dom, w):
    bad = []
    for lid, toks in need_tokens(w).items():
        text = (dom.get(lid) or {}).get("text")
        if text is None:
            bad.append("%s: no label on the page" % lid)
            continue
        lack = [t for t in toks if not has(text, t)]
        if lack:
            bad.append("%s: label says %r, reads say %s" % (lid, text, lack))
    t2, t3 = (dom.get("A2") or {}).get("text") or "", (dom.get("A3") or {}).get("text") or ""
    for ln in w["lines"]:
        if not (has(t2, ln) or (re.search(r"\blines?\b", t2, re.I) and has(t2, ln.replace("LN-", "")))):
            bad.append("A2: line %s is not named in %r" % (ln, t2))
    for aisle, n in sorted(w["by_aisle"].items()):
        if not re.search(r"aisle\s*%s\W{0,3}%d(?!\d)" % (re.escape(aisle), n), t3, re.I):
            bad.append("A3: aisle %s %d is not in %r" % (aisle, n, t3))
    return bad


def alarm_page(browser, source, at, tag):
    """The page alone at `at` after the alarm: state, labels on screen and the model against the reads."""
    w = alarm_want(source, at)
    if w is None:
        check("%s: the records hold an alarm by then" % tag, False, "no alarm in the alarms read at %s" % at)
        return
    page, seen, asked = open_dairy(browser, query_of(source, at), size=W4_SIZE)
    try:
        wait_alarm(page)
        snap = alarm_snap(page)
        s = snap["state"] or {}
        miss = view_missing(s)
        check("%s: the page has the alarm view, the four labels and the three drawn keys" % tag, not miss and not page.evaluate("window.__error || null"), miss)
        bad = scope_diffs(s, w)
        check("%s: alarm_view counts, lots by group and lines equal scope and notice (%s: %d affected, %d uncertain, lines %s)"
              % (tag, w["trigger"], w["counts"]["affected"], w["counts"]["uncertain"], w["lines"]), not bad, bad[:6])
        bad = store_diffs(s, w)
        check("%s: pallets in store equal notice.totals and the cold-pallets rows of the scope's lots, per aisle (%d, %s)" % (tag, w["in_store"], w["by_aisle"]), not bad, bad[:6])
        bad = left_diffs(s, w)
        check("%s: pallets left, customers, on-road pallets and trucks and the customer list equal notice (%d to %d, %d on %d trucks)"
              % (tag, w["left"], w["customers"], w["road_pallets"], w["road_trucks"]), not bad, bad[:6])
        scopes = [parse_qs(urlparse(u).query) for m, u in asked if urlparse(u).path.endswith("/api/scope")]
        notices = [parse_qs(urlparse(u).query) for m, u in asked if urlparse(u).path.endswith("/api/notice")]
        ok = bool(scopes) and bool(notices) and all(q.get("trigger") == [w["trigger"]] and q.get("as_of") == [at] for q in scopes) \
            and all(q.get("as_of") == [at] and set((q.get("lots") or [""])[0].split(",")) == set(w["lots"]) for q in notices)
        check("%s: the page asked scope for the alarm's sample and notice for exactly the scope's lots, at this minute" % tag, ok,
              {"scope asks": len(scopes), "notice asks": len(notices), "trigger": [q.get("trigger") for q in scopes][:2]})
        dom, W, H = snap["dom"], snap["W"], snap["H"]
        check("%s: all four labels are on screen (not hidden, not empty, inside the window)" % tag,
              all(shown(dom.get(i), W, H) for i in W4_IDS) and snap["body"], {i: dom.get(i) and {k: dom[i][k] for k in ("x", "y", "w", "h", "display")} for i in W4_IDS})
        bad = label_text_diffs(dom, w)
        check("%s: the texts of the labels hold the reads' figures (equipment and sample, lots, lines, pallets per aisle, pallets left, customers, on the road)" % tag, not bad, bad[:5])
        bad = model_diffs(s, w)
        check("%s: the model draws the reads' pallets red (scope_pallets %d), in their recorded bins, and frames the windows' machines %s" % (tag, w["in_store"], w["machines"]), not bad, bad[:5])
        check("%s: no console error and no page error" % tag, not seen, seen[:3])
    finally:
        page.close()


def alarm_before(browser, source, at):
    """Three hours before the alarm: no label, no red pallet, and no request for scope or notice."""
    page, seen, asked = open_dairy(browser, query_of(source, at), size=W4_SIZE)
    try:
        page.wait_for_timeout(2500)
        snap = alarm_snap(page)
        s = snap["state"] or {}
        shown_now = [i for i, d in snap["dom"].items() if shown(d, snap["W"], snap["H"])]
        labels_on = [i for i, lab in (s.get("alarm_labels") or {}).items() if lab.get("shown")]
        drawn = s.get("drawn") or {}
        red = drawn.get("scope_pallets")
        want = alarm_want(source, at)
        check("before the alarm (%s): the records hold no alarm, the page shows no alarm label, no red pallet and no alarm view" % at,
              want is None and not shown_now and not labels_on and not s.get("alarm") and not s.get("alarm_view") and red == 0 and not snap["body"],
              {"records": want and want["trigger"], "dom": shown_now, "labels": labels_on, "scope_pallets": red, "alarm_view": bool(s.get("alarm_view"))})
        names = api_names(asked)
        check("before the alarm: the page asked no scope and no notice (it reads the others)", "scope" not in names and "notice" not in names and "alarms" in names and not seen,
              {"api": sorted(set(names)), "seen": seen[:2]})
    finally:
        page.close()


def alarm_play(browser, source):
    """Play from one hour before the alarm to 30 minutes after it gives the labels' texts and the red pallets of a page opened there."""
    page = browser.new_page(viewport={"width": W4_SIZE[0], "height": W4_SIZE[1]})
    seen, asked = watch(page)
    try:
        page.goto(PAGE + "?" + query_of(source, W4_FROM) + "&fast=1&still=1")
        page.wait_for_function("window.__ready === true || window.__error", timeout=240000)
        before = state_of(page)
        page.evaluate("window.__playTo('%s', 60).then(s => true)" % W4_AFTER)
        wait_alarm(page)
        played = state_of(page)
    finally:
        page.close()
    fresh, seen2, _ = open_dairy(browser, query_of(source, W4_AFTER), size=W4_SIZE)
    try:
        wait_alarm(fresh)
        opened = state_of(fresh)
    finally:
        fresh.close()

    def texts(s):
        return {i: [lab.get("title"), lab.get("lines")] for i, lab in ((s or {}).get("alarm_labels") or {}).items()}
    pd, od = played.get("drawn") or {}, opened.get("drawn") or {}
    check("play equals jump (alarm): the page played from %s to %s holds an alarm, four labels and red pallets; before the alarm it held none" % (W4_FROM, W4_AFTER),
          played.get("as_of") == W4_AFTER and before.get("as_of") == W4_FROM and not (before.get("alarm_labels") or {}) .get("A1", {}).get("shown") and not before.get("alarm_view")
          and sorted(texts(played)) == sorted(W4_IDS) and (pd.get("scope_pallets") or 0) > 0,
          {"as_of": played.get("as_of"), "labels": sorted(texts(played)), "scope_pallets": pd.get("scope_pallets")})
    check("play equals jump (alarm): the labels' texts and the red pallets and bins are those of a page opened at %s" % W4_AFTER,
          texts(played) == texts(opened) and bool(texts(opened)) and pd.get("scope_pallets") == od.get("scope_pallets") and sorted(pd.get("scope_bins") or []) == sorted(od.get("scope_bins") or [])
          and sorted(pd.get("scope_machines") or []) == sorted(od.get("scope_machines") or []) and not seen and not seen2,
          {"played": texts(played), "opened": texts(opened), "red": [pd.get("scope_pallets"), od.get("scope_pallets")], "seen": (seen + seen2)[:2]})


def alarm_inmap(browser, source, at):
    """The model alone in the twin's map mode (&inmap=1&rect=...): the four labels with the reads' figures; no other label under them."""
    w = alarm_want(source, at)
    page, seen, asked = open_dairy(browser, query_of(source, at) + "&inmap=1&rect=150,50,1300,800", size=W4_SIZE)
    try:
        wait_alarm(page)
        page.wait_for_timeout(1500)
        snap = alarm_snap(page)
        rects = page.evaluate("() => ({ alarm: window.DAIRY && DAIRY.alarm && DAIRY.alarm.rects ? DAIRY.alarm.rects() : null, "
                              "labels: window.DAIRY && DAIRY.labels && DAIRY.labels.rects ? DAIRY.labels.rects() : null, "
                              "ready: !!(window.__inmap && __inmap.ready) })")
        dom, s = snap["dom"], snap["state"] or {}
        bad = (label_text_diffs(dom, w) if w else ["the records hold no alarm"]) + view_missing(s)
        check("in the map (inmap=1): the four labels are on screen with the reads' figures", bool(w) and all(shown(dom.get(i), snap["W"], snap["H"]) for i in W4_IDS) and not bad and rects["ready"],
              (bad[:4], {i: dom.get(i) and dom[i]["text"] for i in W4_IDS}))
        other = [r for r in (rects["labels"] or []) if not str(r.get("id", "")).lower().startswith("alarm") and r.get("id") not in W4_IDS]
        mine = rects["alarm"] or []
        hits = [(a["id"], b["id"]) for a in mine for b in other if a["x"] < b["x"] + b["w"] - 0.5 and b["x"] < a["x"] + a["w"] - 0.5 and a["y"] < b["y"] + b["h"] - 0.5 and b["y"] < a["y"] + a["h"] - 0.5]
        check("in the map: no other label's rectangle (DAIRY.labels.rects) overlaps an alarm label's (DAIRY.alarm.rects); %d alarm labels, %d other labels shown" % (len(mine), len(other)),
              rects["alarm"] is not None and rects["labels"] is not None and len(mine) == 4 and len(other) >= 3 and not hits, {"overlaps": hits[:4], "alarm": len(mine), "other": len(other)})
    finally:
        page.close()


# (fixer) where each alarm label's own place (DAIRY.alarm.places, model metres) falls on screen, worked out here with the page's
# camera: outside the window (16 px at 1080 lines kept at the edge, as the contract's labels), behind the camera, or within 24 px
# of a page element of the page itself (card, ribbon, standing line, clock, bars); `out` is any of these
PLACES = """() => { const A = window.DAIRY && DAIRY.alarm, P = window.DAIRY && DAIRY.page, cam = P && ((P.camera && P.camera.object) || (P.ctx && P.ctx.camera)), cv = P && P.ctx && P.ctx.canvas;
  if (!A || !A.places || !cam || !cv || !window.THREE) return null;
  cam.updateMatrixWorld(); const R = cv.getBoundingClientRect(), W = innerWidth, H = innerHeight, u = H / 1080, E = 16 * u, m = 24 * u;
  const chrome = [...document.querySelectorAll('.dairy-clock, .dairy-bar, .dairy-standing, .dairy-card, #dairy-status, .dairy-headline, .dairy-follow, .dairy-journey-btn, .dairy-ribbon, .dairy-calendar')]
    .filter(e => { const s = getComputedStyle(e), r = e.getBoundingClientRect(); return !e.hidden && s.display !== 'none' && s.visibility !== 'hidden' && r.width > 0 && r.height > 0; })
    .map(e => { const r = e.getBoundingClientRect(); return { x: r.left, y: r.top, w: r.width, h: r.height }; });
  const out = {};
  for (const id of Object.keys(A.places)) {
    const p = A.places[id], v = new THREE.Vector3(p[0], p[1], p[2]).project(cam);
    const x = R.left + (v.x + 1) / 2 * R.width, y = R.top + (1 - v.y) / 2 * R.height, front = v.z > -1 && v.z < 1;
    const win = front && x >= E && x <= W - E && y >= E && y <= H - E, under = chrome.some(r => x > r.x - m && x < r.x + r.w + m && y > r.y - m && y < r.y + r.h + m);
    out[id] = { p: p, x: Math.round(x), y: Math.round(y), front: front, in_window: win, under: under, out: !win || under };
  }
  return out; }"""
CARD = """() => { const cs = [...document.querySelectorAll('.dairy-card')].filter(c => { const r = c.getBoundingClientRect(); return r.width > 0 && r.height > 0; }), c = cs[cs.length - 1];
  const t = (s) => (c && c.querySelector(s) || {}).textContent || '';
  return { card: c ? { kicker: t('.k'), v: t('.v'), s: t('.s'), text: c.innerText, rows: [...c.querySelectorAll('dl.rows dt')].map(d => [d.textContent, d.nextElementSibling ? d.nextElementSibling.textContent : '']) } : null,
           j: window.__journey ? JSON.parse(JSON.stringify(window.__journey)) : null, labels: window.__state && window.__state.alarm_labels ? JSON.parse(JSON.stringify(window.__state.alarm_labels)) : null,
           as_of: window.__state && window.__state.as_of, places: (""" + PLACES + """)(),
           dots: window.DAIRY && DAIRY.alarm && DAIRY.alarm.dots ? DAIRY.alarm.dots() : null }; }"""


def first_number(text):
    m = re.search(r"\d[\d,]*", text or "")
    return int(m.group().replace(",", "")) if m else None


def card_diffs(step, snap, w):
    """The journey's card at step A1..A4 against the reads; ids and figures, not sentences."""
    c, bad = snap["card"], []
    if not c:
        return ["no card on screen"]
    text = c["text"]
    need = {"A1": [w["equipment"], w["trigger"], w["alarm"]["lot_id"]], "A2": [str(w["counts"]["uncertain"]), str(w["counts"]["clear"])] + w["lines"], "A3": [], "A4": [str(w["customers"])]}[step]
    if step == "A4" and w["road_trucks"]:
        need += [str(w["road_pallets"]), str(w["road_trucks"])]
    bad += ["the card lacks %s (reads) in %r" % (t, text[:160]) for t in need if not has(text, t)]
    head = {"A2": w["counts"]["affected"], "A3": w["in_store"], "A4": w["left"]}.get(step)
    if head is not None and first_number(c["v"]) != head:
        bad.append("the card's big figure is %r, reads say %r" % (c["v"], head))
    if step == "A2":
        for lot_machine in w["machines"]:
            if not has(text, lot_machine):
                bad.append("the card does not name the window's machine %s" % lot_machine)
    if step == "A3":
        for aisle, n in sorted(w["by_aisle"].items()):
            if not any(re.search(r"aisle\s*%s$" % re.escape(aisle), d, re.I) and first_number(v) == n for d, v in c["rows"]):
                bad.append("no row 'Aisle %s' with %d pallets in %r" % (aisle, n, c["rows"]))
    if step == "A4":
        rows = list(c["rows"])
        for name, town, n in w["list"]:
            hit = next((r for r in rows if (town or name) in r[0] and first_number(r[1]) == n), None)
            if hit is None:
                bad.append("no row for %s with %d pallets" % (town or name, n))
            else:
                rows.remove(hit)
    return bad


def tamper_pack(count):
    """A route that returns the story pack with its alarm parts' figures made wrong (and counts the times it did)."""
    def wrong(o):
        if isinstance(o, bool):
            return o
        if isinstance(o, int):
            return o * 7 + 1001
        if isinstance(o, dict):
            return {k: wrong(v) for k, v in o.items()}
        return [wrong(x) for x in o] if isinstance(o, list) else o

    def install(page):
        def handler(route):
            resp = route.fetch()
            try:
                data = resp.json()
            except Exception:                                      # noqa: BLE001
                return route.fulfill(response=resp)
            for key in ("alarm", "scope", "in_scope_pallets_in_store", "hero_lot_pallets_still_in_store", "customers_reached_by_hero_lot"):
                if key in data:
                    data[key] = wrong(data[key])
            count.append(1)
            return route.fulfill(response=resp, body=json.dumps(data), headers={k: v for k, v in resp.headers.items() if k.lower() not in ("content-length", "content-encoding")})
        page.route(re.compile(r"dairy-story-[^/]*\.json"), handler)
    return install


def alarm_journey_snaps(browser, source, route=None):
    """Steps A1 to A4 of the journey (13 to 16), the eye-level scenes off; a snapshot of the page at each."""
    page, seen, asked = open_dairy(browser, query_of(source, ALARM_AT) + "&eye=0", size=W4_SIZE, route=route)
    out = []
    try:
        page.set_default_timeout(300000)
        for i, step in enumerate(W4_IDS):
            page.evaluate("i => i === 0 ? DAIRY.journey.start(12) : DAIRY.journey.next()", i)
            page.wait_for_function("id => window.__journey && __journey.arrived && __journey.step_id === id", arg=step, timeout=120000)
            page.wait_for_timeout(1200)
            out.append(page.evaluate(CARD))
        return out, seen, page.evaluate("window.__error || null")
    finally:
        page.close()


def number_diffs(snaps):
    """The contract's rule for the journey's round numbers at A1 to A4 (README, wave 4: "the numbers 1 to n when their place is in view")."""
    bad = []
    if len(snaps) != len(W4_IDS):
        return ["%d snapshots" % len(snaps)]
    for n, (step, s) in enumerate(zip(W4_IDS, snaps), 1):
        labels, places, dots = s["labels"] or {}, s["places"] or {}, {d["id"]: d for d in (s["dots"] or [])}
        for k, lid in enumerate(W4_IDS, 1):
            lab, pl = labels.get(lid) or {}, places.get(lid)
            if k > n:
                if lab.get("shown"):
                    bad.append("%s: number %d shown" % (step, k))
                continue
            if lab.get("shown"):
                d = dots.get(lid)
                if not lab.get("compact"):
                    bad.append("%s: number %d not compact" % (step, k))
                if not pl or not d or abs(d["x"] - pl["x"]) > 2 or abs(d["y"] - pl["y"]) > 2:
                    bad.append("%s: number %d's dot %s is not on its place %s" % (step, k, d, pl))
            elif k == n:
                bad.append("%s: number %d (this step's) not shown: %s, place %s" % (step, k, lab, pl))
            elif not (lab.get("in_view") is False and pl and pl["out"]):
                bad.append("%s: number %d not shown, in_view %r, its place %s" % (step, k, lab.get("in_view"), pl))
    return bad


def journey_diffs(snaps, w):
    bad = []
    for step, snap in zip(W4_IDS, snaps):
        bad += ["%s: %s" % (step, d) for d in card_diffs(step, snap, w)]
    return bad


def alarm_journey(browser, source):
    w = alarm_want(source, ALARM_AT)
    snaps, seen, error = alarm_journey_snaps(browser, source)
    check("journey A1 to A4 (steps 13 to 16): the card's figures equal the reads of the same minute (alarm, scope, notice, cold-pallets)",
          len(snaps) == 4 and not journey_diffs(snaps, w) and not seen and not error, (journey_diffs(snaps, w)[:5], seen[:2], error))
    src = [(s["j"] or {}).get("alarm") or {} for s in snaps]
    cursor = _page.get("/api/alarms?%s&as_of=%s" % ("&".join("%s=%s" % kv for kv in source.items()), ALARM_AT))["cursor"]    # the journey reads the alarms at the run's cursor
    check("journey A1 to A4: window.__journey.alarm.source is 'reads', with the alarm's sample and the run's cursor as the minute read, and no journey error",
          all(a.get("source") == "reads" and a.get("trigger") == w["trigger"] and a.get("as_of") == cursor and not (s["j"] or {}).get("error") for a, s in zip(src, snaps)),
          [(a.get("source"), a.get("trigger"), a.get("as_of")) for a in src] + [cursor])
    check("journey A1 to A4: at step n number n stands on the model (shown, compact); each number below n is shown, or its own place (DAIRY.alarm.places, "
          "projected here with the page's camera) is out of the window or under the card, ribbon or standing line and it says in_view false; "
          "a shown number's dot is on its own place (within 2 px); no number above n",
          not number_diffs(snaps), number_diffs(snaps)[:6])
    hit = []
    snaps2, seen2, error2 = alarm_journey_snaps(browser, source, route=tamper_pack(hit))
    check("journey with the story pack's alarm figures made wrong (the pack was served changed %d times): the cards still show the reads' figures, source 'reads'" % len(hit),
          bool(hit) and len(snaps2) == 4 and not journey_diffs(snaps2, w) and all(((s["j"] or {}).get("alarm") or {}).get("source") == "reads" for s in snaps2) and not error2,
          (len(hit), journey_diffs(snaps2, w)[:5], error2))


def alarm_failed_read(browser, source, at):
    """The notice cannot be read: the labels that depend on it say so and show no figure."""
    w = alarm_want(source, at)
    page, seen, asked = open_dairy(browser, query_of(source, at), size=W4_SIZE, route=lambda p: p.route("**/api/notice*", lambda r: r.abort()))
    try:
        wait_alarm(page, 4)
        snap = alarm_snap(page)
        dom, s = snap["dom"], snap["state"] or {}
        t = {i: (dom.get(i) or {}).get("text") for i in W4_IDS}
        check("a failed notice read: labels 2, 3 and 4 say it could not be read, and labels 3 and 4 show no figure at all (the notice's figures are %s)"
              % [w["in_store"], w["left"], w["customers"]],
              all(t[i] and NOT_READ in t[i] for i in ("A2", "A3", "A4")) and not re.search(r"\d", (t["A3"] or "") + (t["A4"] or "")),
              {i: t[i] for i in ("A2", "A3", "A4")})
        av = s.get("alarm_view") or {}
        check("a failed notice read: the page says which read failed (alarm_view.failed is 'notice'), label 1 and the scope's counts stay",
              av.get("failed") == "notice" and av.get("counts") == w["counts"] and shown(dom.get("A1"), snap["W"], snap["H"]),
              {"failed": av.get("failed"), "counts": av.get("counts")})
    finally:
        page.close()


def guarded(name, fn):
    """A step that raises is a failed check, never a skipped one."""
    try:
        fn()
    except Exception as exc:                                      # noqa: BLE001
        check("%s: the step raised %s" % (name, type(exc).__name__), False, str(exc)[:400])


def alarm_wave4(browser, source):
    guarded("alarm at the alarm's minute", lambda: alarm_page(browser, source, ALARM_AT, "alarm at its minute (%s)" % ALARM_AT[11:]))
    guarded("alarm after the alarm", lambda: alarm_page(browser, source, W4_AFTER, "alarm 30 minutes later (%s)" % W4_AFTER[11:]))
    guarded("before the alarm", lambda: alarm_before(browser, source, W4_BEFORE))
    guarded("alarm play equals jump", lambda: alarm_play(browser, source))
    guarded("alarm in the map", lambda: alarm_inmap(browser, source, ALARM_AT))
    guarded("alarm journey", lambda: alarm_journey(browser, source))
    guarded("alarm failed read", lambda: alarm_failed_read(browser, source, ALARM_AT))


def alarm_run():
    """A run with alarm A at 15:00 whose cursor is moved to 15:30 (on this group's server only), for the times after the alarm."""
    name, _ = _page.fresh_run("dy-w", ALARM_AT, SAMPLE)
    _page.post("advance", {"run": name, "as_of": W4_AFTER})
    return name


def main():
    _page.server_for_this_script()
    if os.environ.get("DAIRY_PICK_ONLY"):                         # while developing: the clicks on the plant model in the map alone (#281)
        run, _ = _page.fresh_run("dy-k", ALARM_AT, SAMPLE)
        with sync_playwright() as p:
            guarded("plant in map, clicks", lambda: pim_pick(p, {"run": run}))
            guarded("plant in map, clicks and the clock", lambda: pim_pick_clock(p, {"db": "twin"}))
            guarded("plant in map, drawing clicks", lambda: pim_pick_2d(p, {"run": run}))
        ok = sum(c["pass"] for c in OUT["checks"])
        print("%d/%d passed" % (ok, len(OUT["checks"])))
        return 0 if OUT["checks"] and ok == len(OUT["checks"]) else 1
    if os.environ.get("DAIRY_W4_ONLY"):                           # while developing: the alarm checks alone (DAIRY_W4_RUN names a run that is read only)
        source = {"run": os.environ.get("DAIRY_W4_RUN") or alarm_run()}
        with sync_playwright() as p:
            browser = p.chromium.launch(args=_page.CHROMIUM)
            alarm_wave4(browser, source)
            browser.close()
        ok = sum(c["pass"] for c in OUT["checks"])
        print("%d/%d passed" % (ok, len(OUT["checks"])))
        return 0 if OUT["checks"] and ok == len(OUT["checks"]) else 1
    run, _ = _page.fresh_run("dy-a", ALARM_AT, SAMPLE)
    history, on_run = {"db": "twin"}, {"run": run}
    with sync_playwright() as p:
        browser = p.chromium.launch(args=_page.CHROMIUM)
        for tag, source, at, n in (("history, 3 Nov 15:00", history, ALARM_AT, 118), ("run with alarm A, 15:00", on_run, ALARM_AT, 118),
                                   ("history, 3 Nov 05:30", history, EARLY_AT, 197), ("history, 1 Nov 07:00", history, MORNING_AT, 67)):
            page = facts(tag, browser, source, at, pallets=n)
            if page:
                page.close()
        idle_two_seconds(browser, history)
        past_cursor(browser, run)
        play(browser, history)
        follow(browser, history)
        journey(browser, history)
        switch(browser, run)
        alarm_wave4(browser, {"run": alarm_run()})
        browser.close()
        wave3(p, on_run)
        play_run, _ = _page.fresh_run("dy-p", ALARM_AT)
        plantmap(p, on_run, {"run": play_run}, ALARM_AT)
    (OUT_DIR / "dairy-check.json").write_text(json.dumps(OUT, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    ok = sum(c["pass"] for c in OUT["checks"])
    print("%d/%d passed" % (ok, len(OUT["checks"])))
    return 0 if OUT["checks"] and ok == len(OUT["checks"]) else 1


if __name__ == "__main__":
    sys.exit(main())
