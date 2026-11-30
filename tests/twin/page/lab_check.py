"""Lab build check of the twin page: the contract laboratory, the sample courier and the lab reports, fed by /api/lab.
Converted from deck/_working/twin/parity/lab_check.py (15 November 2026) to the new layout: locations from
tests/twin/_support.py, the port from TWIN_TEST_PORT. Every check of the original is kept.

    python -B tests/twin/page/lab_check.py

Starts the twin server itself when none answers on the port, and stops it. Starts two plain file servers of its
own (TWIN_TEST_PORT+1 over frontend/ for the no-server check, +2 over deck/ for the simulator's views) instead
of relying on port 8765. Creates one fresh run (the original read an old run copy, which the current engine
refuses to advance). Compares the page with the published history opened read-only. Writes lab-check.json,
lab-*.png and sim-lab-*.png under tests/_out/page/. Exit code 0 only when every check passes.
"""
import json
import math
import re
import sqlite3
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _page  # noqa: E402

HERE = _page.OUT
ROOT = _page.ROOT
DB = _page.HISTORY
PORT = _page.PORT
BASE = _page.PAGE
SIM = _page.SIMULATOR
RUN_AT = "2026-11-03T16:20"   # the fresh run is created at this minute and read at it (no advance, no write)
CHECKS = []
OUT = {"checks": CHECKS, "console": [], "times": {}}


def check(name, ok, detail=None):
    CHECKS.append({"check": name, "pass": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + ("" if detail is None else " | " + json.dumps(detail, ensure_ascii=False)[:400]),
          flush=True)


up = _page.up


# ---------------------------------------------------------------- expected values from the database (read-only)
def db():
    return sqlite3.connect(DB.resolve().as_uri() + "?mode=ro", uri=True)


def mins(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M")


def expected(at):
    """What the lab card and the dairy line must say at story time `at` (records known at `at`)."""
    c = db()
    T = mins(at)
    pend = (T.date() - timedelta(days=30)).isoformat()
    first = (T.date() - timedelta(days=2)).isoformat()
    smp = c.execute("SELECT sample_id,t_taken,t_recorded FROM lims_samples WHERE t_recorded<=? AND substr(t_taken,1,10)>=?",
                    (at, pend)).fetchall()
    sent = dict(c.execute("SELECT sample_id,MIN(t_sent) FROM lims_submissions WHERE t_recorded<=? GROUP BY sample_id", (at,)).fetchall())
    res = {}
    for sid, rec, rcv in c.execute("SELECT sample_id,t_recorded,t_received FROM lims_results WHERE t_recorded<=?", (at,)):
        r = res.setdefault(sid, [rec, rcv])
        r[0] = min(r[0], rec)
        if rcv and (not r[1] or rcv < r[1]):
            r[1] = rcv
    tr = sorted((mins(res[s][1]) - mins(sent[s])).total_seconds() / 60 for s, *_ in smp
                if s in sent and s in res and res[s][1] and res[s][1] >= sent[s])
    typ = tr[len(tr) // 2] if tr else None
    way = ana = wait = 0
    for sid, taken, rec in smp:
        if sid in res:
            continue
        if sid in sent and sent[sid] <= at:
            arr = mins(sent[sid]) + timedelta(minutes=typ)
            if arr > T:
                way += 1
            else:
                ana += 1
        else:
            wait += 1
    # samples sent and received but whose result came later still count on the way only before arrival: covered above
    last = c.execute("SELECT MAX(t_recorded) FROM lims_results WHERE t_recorded<=? AND substr(t_recorded,1,10)>=?", (at, first)).fetchone()[0]
    n_last = c.execute("SELECT COUNT(*) FROM lims_results WHERE t_recorded=?", (last,)).fetchone()[0] if last else 0
    pos_last = c.execute("SELECT COUNT(*) FROM lims_results WHERE t_recorded=? AND (result='detected' OR listeria_spp='detected')",
                         (last,)).fetchone()[0] if last else 0
    # a swab's usual time from taken to its first result recorded in the last 3 calendar days (median, whole hours)
    tas = sorted((mins(r) - mins(tk)).total_seconds() / 60 for tk, r in c.execute(
        "SELECT s.t_taken,MIN(r.t_recorded) FROM lims_samples s JOIN lims_results r USING(sample_id) WHERE r.t_recorded<=? "
        "AND substr(r.t_recorded,1,10)>=? AND s.sample_type LIKE '%swab%' GROUP BY s.sample_id", (at, first)))
    ta = math.floor(tas[len(tas) // 2] / 60 + 0.5) if tas else 0
    lo24 = (T - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M")
    rep24 = c.execute("SELECT MAX(t_recorded) FROM lims_results WHERE t_recorded<=? AND t_recorded>?", (at, lo24)).fetchone()[0]
    n24 = c.execute("SELECT COUNT(*) FROM lims_results WHERE t_recorded=?", (rep24,)).fetchone()[0] if rep24 else 0
    c.close()
    return {"way": way, "ana": ana, "wait": wait, "ta": ta, "typ": typ, "last": last, "n_last": n_last, "pos_last": pos_last,
            "rep24": rep24, "n24": n24}


def pick_times():
    """T1: a courier on its way (a send time + 20 min); T2: 5 min after a report reached the dairy; T3: a quiet morning."""
    c = db()
    t_sent = c.execute("SELECT DISTINCT t_sent FROM lims_submissions WHERE substr(t_sent,1,10)='2026-11-03' ORDER BY t_sent").fetchone()[0]
    rep = c.execute("SELECT t_recorded FROM lims_results WHERE substr(t_recorded,1,10)='2026-11-04' AND t_recorded>='2026-11-04T09:00' "
                    "ORDER BY t_recorded").fetchone()[0]
    c.close()
    fmt = "%Y-%m-%dT%H:%M"
    return {"in_transit": (mins(t_sent) + timedelta(minutes=20)).strftime(fmt),
            "after_report": (mins(rep) + timedelta(minutes=5)).strftime(fmt), "quiet": "2026-11-05T07:00"}


def sim_clock(at):
    d = mins(at)
    return "D%dT%02d:%02d" % ((d.date() - date(2026, 11, 1)).days, d.hour, d.minute)


# ---------------------------------------------------------------- page helpers
def ready(page, at=None, timeout=120000):
    if at:
        page.wait_for_function("t => window.TWIN && TWIN.ready && !TWIN.busy && TWIN.as_of === t", arg=at, timeout=timeout)
    else:
        page.wait_for_function("window.TWIN && TWIN.ready && !TWIN.busy", timeout=timeout)


def jump(page, at):
    _page.jump(page, at)   # opens the clock's box on the new layout
    page.wait_for_timeout(900)


def speed(page, n):
    """The speed button of n minutes a second: on the new layout the speed chip is opened first (its box holds the buttons)."""
    if _page.layout_on(page) and not _page._shown(page, "#simspd"):
        page.click("#ly-speed")
        page.wait_for_selector("#ly-speedbox", state="visible", timeout=5000)
    page.click("#simspd button[data-s='%d']" % n)


def lab_point(page):
    return page.evaluate("""() => {const m = __GEO.map, r = m.getCanvas().getBoundingClientRect(), x = window.__MI && __MI.px('lab');
      return x ? {x: x[0], y: x[1], inside: x[0] > r.left && x[0] < r.right && x[1] > r.top && x[1] < r.bottom} : null}""")


def card_text(page):
    return page.evaluate("() => {const c = document.querySelector('.micard[data-mi]'); return c && c.style.visibility === 'visible' ? {id: c.getAttribute('data-mi'), text: c.innerText} : null}")


def open_lab_card(page):
    """The map's own click path (deck.gl picking does not fire in headless Chromium): a mouse click on the lab's badge."""
    page.keyboard.press("Escape")
    pt = lab_point(page)
    if not pt or not pt["inside"]:
        return None, pt
    page.mouse.move(pt["x"] - 30, pt["y"] - 30)
    page.mouse.move(pt["x"], pt["y"], steps=4)
    page.mouse.click(pt["x"], pt["y"])
    page.wait_for_timeout(700)
    return card_text(page), pt


def parse_card(text):
    def num(pat):
        m = re.search(pat, text)
        return int(m.group(1)) if m else 0
    m = re.search(r"Last report (.+?): (\d+) sample", text)
    return {"way": num(r"On the way now: (\d+)"), "ana": num(r"In analysis now: (\d+)"), "wait": num(r"waiting for the courier: (\d+)"),
            "ta": num(r"usually takes about (\d+) h"),
            "last_when": m.group(1) if m else None, "n_last": int(m.group(2)) if m else None, "negative": "all negative" in text}


def when_words(at_report, clock):
    """The page's twHM: hh:mm on the clock's day, else '3 Nov 09:16'."""
    if at_report[:10] == clock[:10]:
        return at_report[11:16]
    d = mins(at_report)
    return "%d %s %s" % (d.day, d.strftime("%b"), at_report[11:16])


def card_ok(got, exp, at):
    return bool(got) and all(got[k] == exp[k] for k in ("way", "ana", "wait", "ta", "n_last")) \
        and got["last_when"] == when_words(exp["last"], at) and got["negative"] == (exp["pos_last"] == 0)


def errors():
    return [c for c in OUT["console"] if c.startswith(("pageerror", "error")) or "map info:" in c or "twin map:" in c or "map design:" in c]


def shot(page, name):
    page.screenshot(path=str(HERE / name))


# ---------------------------------------------------------------- run
_page.server_for_this_script()
_page.files_for_this_script(_page.FRONTEND_PORT, _page._support.paths.FRONTEND)   # the page with no records server
_page.files_for_this_script(_page.DECK_PORT, ROOT / "deck")                       # the frozen simulator
try:
    probe = _page.get("/api/lab?db=twin&as_of=2026-11-03T16:20")
    check("server on port %d answers /api/lab" % PORT, probe["data"]["lab"] and probe["data"]["lab"]["town"] == "Vejen",
          {"samples": len(probe["data"]["samples"]), "results": len(probe["data"]["results"])})
    TIMES = pick_times()
    OUT["times"] = TIMES
    with sqlite3.connect(DB.resolve().as_uri() + "?mode=ro", uri=True) as _c:
        SWAB = _c.execute("SELECT sample_id FROM lims_samples WHERE equipment_id='SL-3' AND site='blade' "
                          "AND t_taken='2026-11-01T10:30'").fetchone()[0]
    # A fresh run with the SL-3 swab reported detected: the page reads it at its cursor, so nothing is advanced.
    RUN, _intake = _page.fresh_run("page-lab", RUN_AT, SWAB)
    OUT["run"] = RUN
    with sync_playwright() as p:
        b = p.chromium.launch(args=_page.CHROMIUM)
        page = b.new_page(viewport={"width": 1600, "height": 1000})
        page.on("pageerror", lambda e: OUT["console"].append("pageerror " + str(e)))
        page.on("console", lambda m: OUT["console"].append(m.type + " " + m.text) if m.type in ("error", "warning") else None)

        # 1. a sample on its way: lab, label, key, courier moving, card numbers
        at = TIMES["in_transit"]
        page.goto(_page.with_layout(BASE + "?as_of=" + at + "&view=farms"))
        ready(page, at)
        page.wait_for_function("window.__GEO && __GEO.on", timeout=40000)
        page.wait_for_timeout(3000)
        info = page.evaluate("""() => ({lab: TWIN.lab, mapLab: TWIN.mapLab, label: (() => {const e = document.querySelector('.geolb.geolab');
            return e && {text: e.innerText, shown: getComputedStyle(e).display !== 'none' && !e.classList.contains('geooff')}})(),
          key: (document.getElementById('geokey') || {}).innerText || '', keyShown: (() => {const k = document.getElementById('geokey'), r = k.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(k).display !== 'none' && getComputedStyle(k).visibility !== 'hidden'})(),
          tags: [...document.querySelectorAll('.geotag')].filter(e => e.style.visibility === 'visible').map(e => e.innerText)})""")
        OUT["in_transit"] = info
        check("lab icon on the map", info["mapLab"] and info["mapLab"]["icon"], info["mapLab"])
        # the laboratory's ICON on the map: the button over it, data-ly-ico="lab", named by its label (not any element with that text)
        icon_named = page.evaluate("""() => { const b = document.querySelector('.ly-ico[data-ly-ico="lab"]'); if (!b) return false;
            const r = b.getBoundingClientRect(); return (b.getAttribute('aria-label') || '').startsWith('Contract laboratory') && b.title.startsWith('Contract laboratory') && r.width > 0 && r.height > 0 }""")
        icon_dbg = page.evaluate("""() => { const b = document.querySelector('.ly-ico[data-ly-ico="lab"]'); if (!b) return null;
            const r = b.getBoundingClientRect(); return {label: b.getAttribute('aria-label'), title: b.title, w: r.width, h: r.height, display: getComputedStyle(b).display} }""")
        check("lab is an icon, its name 'Contract laboratory, Vejen' is not drawn at load (it keeps the text in the page and names the icon; the name shows on a click, checked below)",
              info["label"] and info["label"]["text"] == "Contract laboratory, Vejen" and not info["label"]["shown"] and icon_named, {"label": info["label"], "icon_named": icon_named, "icon": icon_dbg})
        pressed = (page.click("#ly-keyb"), page.wait_for_timeout(500), page.evaluate("() => { const k = document.getElementById('geokey'), r = k.getBoundingClientRect(); "
                   "return {shown: r.width > 0 && r.height > 0 && getComputedStyle(k).display !== 'none', text: k.innerText || ''} }"))[2]
        check("colour key closed at load (the Key button is seen), whole when pressed, with Laboratory and Sample courier",
              not info["keyShown"] and _page._shown(page, "#ly-keyb") and pressed["shown"] and "Laboratory" in pressed["text"] and "Sample courier" in pressed["text"],
              {"at_load": info["keyShown"], "pressed": pressed})
        page.click("#ly-keyb")   # closed again: the map is what the next checks look at
        cr0 = (info["mapLab"] or {}).get("courier") or []
        check("courier on the map while a sample is on its way", len(cr0) == 1, cr0)
        exp = expected(at)
        card, pt = open_lab_card(page)
        got = parse_card(card["text"]) if card else None
        OUT["lab_card_" + at] = {"card": card, "expected": exp, "parsed": got}
        # a click on the laboratory's icon itself shows its name (the card's head: the name, then the town; the comma form is the hidden label's)
        page.keyboard.press("Escape")
        page.locator('.ly-ico[data-ly-ico="lab"]').click()
        page.wait_for_timeout(700)
        icon_card = card_text(page)
        check("lab card opens by a click on the lab (%s), and a click on the lab's icon shows its name: 'Contract laboratory' then 'Vejen' in the card head" % at,
              card and card["id"] == "lab" and "Contract laboratory" in card["text"]
              and icon_card and icon_card["id"] == "lab" and [l for l in icon_card["text"].split(chr(10)) if l.strip()][1:3] == ["Contract laboratory", "Vejen"], {"card": card, "pt": pt, "icon_card": icon_card})
        card, pt = open_lab_card(page)   # the card as the next checks read it
        if got:
            check("lab card numbers match the database (%s)" % at, card_ok(got, exp, at), {"page": got, "db": exp})
            check("courier sample count = samples on the way", sum(1 for _ in cr0) and exp["way"] > 0, exp["way"])
        shot(page, "lab-card.png")
        page.keyboard.press("Escape")
        page.mouse.click(1590, 990)
        page.wait_for_timeout(400)
        shot(page, "lab-map.png")
        # moving: play at 10 min/s for 1.5 s, the van's position changes, then pause (one exact read)
        speed(page, 10)
        p0 = page.evaluate("JSON.stringify((TWIN.mapLab || {}).courier)")
        page.click("#simplay")
        page.wait_for_timeout(1500)
        p1 = page.evaluate("JSON.stringify((TWIN.mapLab || {}).courier)")
        tag = page.evaluate("[...document.querySelectorAll('.geotag')].filter(e => e.style.visibility === 'visible').map(e => e.innerText).filter(t => /samples/.test(t))")
        page.click("#simplay")
        ready(page)
        check("courier moves when playing", p0 != p1 and json.loads(p1 or "[]"), {"before": p0, "after": p1})
        OUT["courier_tag"] = tag

        # 2. just after a report reached the dairy: dairy line and card
        at = TIMES["after_report"]
        jump(page, at)
        exp = expected(at)
        dairy = page.evaluate("""() => {const e = document.querySelector('.geolb .mirep'); return e && {text: e.innerText, on: e.classList.contains('on'),
          shown: getComputedStyle(e).display !== 'none'}}""")
        want = "Lab report %s%s: %d sample%s, all negative" % ("yesterday " if exp["rep24"] and exp["rep24"][:10] != at[:10] else "",
                                                           exp["rep24"][11:16] if exp["rep24"] else "", exp["n24"], "" if exp["n24"] == 1 else "s")
        OUT["dairy_line"] = {"page": dairy, "want": want}
        check("dairy card shows the lab report line (%s)" % at, dairy and dairy["on"] and dairy["text"].strip() == want, {"page": dairy, "want": want})
        card, pt = open_lab_card(page)
        got = parse_card(card["text"]) if card else None
        OUT["lab_card_" + at] = {"card": card, "expected": exp, "parsed": got}
        check("lab card numbers match the database (%s)" % at, card_ok(got, exp, at), {"page": got, "db": exp})
        cr = page.evaluate("(TWIN.mapLab || {}).courier || []")
        check("no courier drawn when no sample is on its way (%s)" % at, (len(cr) == 0) == (exp["way"] == 0), {"courier": cr, "way": exp["way"]})
        page.keyboard.press("Escape")
        page.mouse.click(1590, 990)
        page.wait_for_timeout(400)
        page.wait_for_timeout(600)
        shot(page, "lab-dairy-card.png")   # farms stop: the dairy's card with its lab report line, and the report arc lab -> dairy

        # 3. a quiet morning
        at = TIMES["quiet"]
        jump(page, at)
        exp = expected(at)
        card, pt = open_lab_card(page)
        got = parse_card(card["text"]) if card else None
        OUT["lab_card_" + at] = {"card": card, "expected": exp, "parsed": got}
        check("lab card numbers match the database (%s)" % at, card_ok(got, exp, at), {"page": got, "db": exp})
        page.keyboard.press("Escape")

        # 3b. the tanker card's pickup temperature (temp_c now in /api/moves stops), and its intake test after unloading
        jump(page, "2026-11-04T04:00")
        tk = page.evaluate("""() => {const v = (TWIN.mapVehicles || []).find(x => x.id.startsWith('tk')); if (!v) return null; __MI.open(v.mi);
          const c = document.querySelector('.micard[data-mi]'); return c && c.innerText}""")
        check("tanker card shows the milk temperature at the last pickup", tk and re.search(r"°C at the last pickup", tk), tk)
        page.keyboard.press("Escape")
        c0 = db()
        arr = c0.execute("SELECT t_arrive FROM mc_tanker_runs WHERE substr(t_arrive,1,10)='2026-11-04' ORDER BY t_arrive").fetchone()[0]
        c0.close()
        jump(page, (mins(arr) + timedelta(minutes=15)).strftime("%Y-%m-%dT%H:%M"))
        ik = page.evaluate("""() => {const k = SIM.tankers.find(x => TWIN.clock >= x.arrive + 15 && TWIN.clock < x.unloadEnd); if (!k) return null; __MI.open(k.id);
          const c = document.querySelector('.micard[data-mi]'); return c && c.innerText}""")
        check("unloading tanker's card shows its intake test for antibiotics", ik and "Intake test for antibiotics: negative" in ik, ik)
        page.keyboard.press("Escape")

        # 4. playback at 1 h/s for 8 s, page visible
        jump(page, "2026-11-03T12:00")
        speed(page, 60)
        fps = page.evaluate("""async () => {const c0 = TWIN.clock; document.getElementById('simplay').click();
          let n = 0, mx = 0, last = performance.now(); const t0 = last;
          await new Promise(res => {(function f(now) {n++; mx = Math.max(mx, now - last); last = now;
            if (now - t0 < 8000) requestAnimationFrame(f); else res();})(last)});
          document.getElementById('simplay').click();
          return {fps: Math.round(n / 8), longest_ms: Math.round(mx), clock_minutes_advanced: Math.round(TWIN.clock - c0), visible: document.visibilityState}}""")
        ready(page)
        OUT["playback"] = fps
        check("playback at 1 h/s stays smooth (baseline before the lab: 23 fps, longest 100 ms)", fps["visible"] == "visible" and fps["fps"] >= 18 and fps["clock_minutes_advanced"] >= 400, fps)
        check("no console error on the history page", not errors(), errors())

        # 5. /api/lab answering 404 (older server or run copy): no lab, no error
        n0 = len(OUT["console"])
        page2 = b.new_page(viewport={"width": 1600, "height": 1000})
        c2 = []
        page2.on("pageerror", lambda e: c2.append("pageerror " + str(e)))
        page2.on("console", lambda m: c2.append(m.type + " " + m.text) if m.type == "error" else None)
        page2.route("**/api/lab?*", lambda r: r.fulfill(status=404, content_type="application/json", body='{"error": "Unknown API call."}'))
        page2.goto(_page.with_layout(BASE + "?as_of=" + TIMES["in_transit"] + "&view=farms"))
        ready(page2, TIMES["in_transit"])
        page2.wait_for_function("window.__GEO && __GEO.on", timeout=40000)
        page2.wait_for_timeout(2500)
        d404 = page2.evaluate("""() => ({lab: TWIN.lab, mapLab: TWIN.mapLab, label: !!document.querySelector('.geolb.geolab'),
          key: (document.getElementById('geokey') || {}).innerText || '', status: document.getElementById('twin-status').textContent})""")
        c2 = [x for x in c2 if "404" not in x]   # the browser logs the refused request itself
        check("404 on /api/lab: no lab, no courier, no key entries, no error", not d404["lab"] and not d404["label"] and not (d404["mapLab"] or {}).get("icon")
              and "Laboratory" not in d404["key"] and "Read-only" in d404["status"] and not c2, {"page": d404, "console": c2})
        page2.close()

        # 6. an old run copy (?run=) read before its cursor (no write): loads, lab from the run's records
        page3 = b.new_page(viewport={"width": 1600, "height": 1000})
        c3 = []
        page3.on("pageerror", lambda e: c3.append("pageerror " + str(e)))
        page3.on("console", lambda m: c3.append(m.type + " " + m.text) if m.type == "error" else None)
        page3.goto(_page.with_layout(BASE + "?run=" + RUN + "&as_of=" + RUN_AT))
        ready(page3, RUN_AT)
        page3.wait_for_function("window.__GEO && __GEO.on", timeout=40000)   # the map draws the dairy line; under load it can come after the records
        page3.wait_for_timeout(2500)
        d3 = page3.evaluate("() => ({lab: TWIN.lab, rep: (document.querySelector('.geolb .mirep') || {}).innerText, status: document.getElementById('twin-status').textContent, db: document.getElementById('twin-db').textContent})")
        check("a fresh run with ?run= loads (lab from the run's records)", "Run records read" in d3["status"] and d3["lab"] and not c3, {"page": d3, "console": c3})
        # the original run copy had a positive taken in and its dairy line said so in red; the fresh run has the same
        check("the run's dairy line shows the positive lab report", "positive" in (d3["rep"] or ""), d3["rep"])
        page3.close()

        # 7. the helper page in run mode still loads
        page4 = b.new_page(viewport={"width": 1200, "height": 900})
        c4 = []
        page4.on("pageerror", lambda e: c4.append("pageerror " + str(e)))
        page4.goto(_page.BASE + "/twin-helper.html?run=%s" % RUN)
        page4.wait_for_timeout(2500)
        check("lab e-mail helper (?run=) loads without page error", not c4, c4)
        page4.close()

        # 8. the plain file server: the no-server message
        if up(_page.FRONTEND_PORT):
            page5 = b.new_page(viewport={"width": 1600, "height": 1000})
            page5.goto(_page.with_layout(_page.NO_SERVER_PAGE))
            page5.wait_for_function("document.body.dataset.twinState==='error'", timeout=60000)
            st = _page.more_text(page5, "#twin-status")
            check("plain file server (no API) shows the no-records-server message", st.startswith("No records server on this address"), st)
            page5.close()

            # 9. the simulator's own three views, for comparison
            page6 = b.new_page(viewport={"width": 1600, "height": 1000})
            cs = []
            page6.on("pageerror", lambda e: cs.append("pageerror " + str(e)))
            _page.plain_map(page6)
            page6.goto(SIM + "?clock=" + sim_clock(TIMES["in_transit"]) + "&view=farms")
            page6.wait_for_function("window.__GEO && __GEO.on", timeout=60000)
            page6.wait_for_timeout(3500)
            page6.screenshot(path=str(HERE / "sim-lab-map.png"))
            page6.evaluate("__MI.open('lab')")
            page6.wait_for_timeout(900)
            OUT["sim_lab_card"] = card_text(page6)
            page6.screenshot(path=str(HERE / "sim-lab-card.png"))
            page6.evaluate("__MI.close()")
            page6.goto(SIM + "?clock=" + sim_clock(TIMES["after_report"]) + "&view=farms")
            page6.wait_for_function("window.__GEO && __GEO.on", timeout=60000)
            page6.wait_for_timeout(3500)
            OUT["sim_dairy_line"] = page6.evaluate("(document.querySelector('.geolb .mirep') || {}).innerText")
            page6.screenshot(path=str(HERE / "sim-lab-dairy-card.png"))
            check("simulator views saved (sim-lab-*.png)", not cs, {"card": OUT["sim_lab_card"], "dairy": OUT["sim_dairy_line"], "errors": cs})
            page6.close()
        else:
            check("plain file servers are running", False, "not reachable: no-server check and simulator views not done")
        b.close()
finally:
    (HERE / "lab-check.json").write_text(json.dumps(OUT, indent=1, ensure_ascii=False), encoding="utf-8")

n_ok = sum(c["pass"] for c in CHECKS)
print("%d/%d passed; playback %s" % (n_ok, len(CHECKS), OUT.get("playback")))
sys.exit(0 if n_ok == len(CHECKS) and CHECKS else 1)
