"""Screen lane S5: the cleaning sheets on the twin page (badges, cards, paper sheets, check swabs, slider marks,
slicer labels), compared with the database at each clock.

    python -B tests/twin/page/s5_check.py

Starts the twin server itself when none answers on TWIN_TEST_PORT, and a plain file server over deck/ on
TWIN_TEST_PORT+2 for the frozen simulator's screenshots; stops what it started. Reads the history read only;
creates one run (name s5-check-...). Writes s5-check.json and the screenshots under tests/_out/page/s5/.
What is compared with what: every figure on a sheet or card with cip_manual_cleans, cip_clean_steps,
lims_samples, lims_submissions and lims_results read here, filtered by t_recorded at the clock; the VERIFIED
stamp and the slicer labels with the rule's verdict in /api/cleans (a calculation, not a record).
Exit code 0 only when every check passes.
"""
from datetime import datetime, timedelta
import json
import sqlite3
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _page  # noqa: E402

OUT_DIR = _page.OUT / "s5"
OUT_DIR.mkdir(parents=True, exist_ok=True)
PAGE = _page.PAGE
MACHINES = ["SL-1", "SL-2", "SL-3", "SL-4", "GR-5"]
NAMES = {"SL-1": "Slicer 1", "SL-2": "Slicer 2", "SL-3": "Slicer 3", "SL-4": "Slicer 4", "GR-5": "Grater, line 5"}
KINDS = {"deep": "Weekly deep clean", "daily_full": "Daily full clean", "short": "Short clean between runs"}
CUT = "2026-10-31/SL-3/daily_full"
DEEP = "2026-10-28/SL-3/deep"
DAYS = 14
EPOCH = datetime(2026, 10, 25)
OUT = {"console": [], "checks": []}


def check(name, ok, detail=None):
    OUT["checks"].append({"check": name, "pass": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + ("" if detail is None else " | " + json.dumps(detail, ensure_ascii=False)[:600]),
          flush=True)


def db():
    c = sqlite3.connect(_page.HISTORY.resolve().as_uri() + "?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    return c


def ts(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M")


def minute(s):
    return int((ts(s) - EPOCH).total_seconds() // 60)


def day_label(s):
    d = (ts(s).date() - datetime(2026, 11, 1).date()).days
    return ("\u2212%d" % -d) if d < 0 else str(d)


def back(at, days=DAYS):
    return (ts(at) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M")


def db_sheets(c, machine, at):
    """The machine's cleans ended and recorded by `at`, started in the page's window, in the order of their end."""
    return c.execute("SELECT * FROM cip_manual_cleans WHERE equipment_id=? AND t_recorded_end<=? AND t_start BETWEEN ? AND ? "
                     "ORDER BY t_end,t_start", (machine, at, back(at), at)).fetchall()


def db_steps(c, clean, at):
    return [{"step": r["step"], "done": bool(r["done"]), "signed": r["signed_by_role"] or "",
             "time": r["t_done"][11:16] if r["t_done"] else ""}
            for r in c.execute("SELECT * FROM cip_clean_steps WHERE clean_id=? AND t_recorded<=? ORDER BY step_no", (clean, at))]


def db_swabs(c, clean, at):
    out = []
    for s in c.execute("SELECT * FROM lims_samples WHERE linked_cleaning_id=? AND t_recorded<=? ORDER BY t_taken,sample_id", (clean, at)):
        sent = c.execute("SELECT min(t_sent) FROM lims_submissions WHERE sample_id=? AND t_recorded<=?", (s["sample_id"], at)).fetchone()[0]
        res = c.execute("SELECT result,t_recorded FROM lims_results WHERE sample_id=? AND t_recorded<=? "
                        "ORDER BY t_recorded DESC,version DESC LIMIT 1", (s["sample_id"], at)).fetchone()
        state = "reported" if res else "sent" if sent and sent <= at else "taken" if s["t_taken"] <= at else ""
        words = ({"not_detected": "negative", "detected": "positive"}.get(res["result"], res["result"]) if res
                 else "sent" if state == "sent" else "taken " + s["t_taken"][11:16] if state == "taken" else "")
        out.append({"sample": s["sample_id"], "site": s["site"], "state": state, "words": words,
                    "reported_at": res["t_recorded"] if res else None})
    return out


def ready(page, at=None):
    if at:
        page.wait_for_function("t => window.TWIN && TWIN.ready && !TWIN.busy && TWIN.as_of === t", arg=at, timeout=150000)
    else:
        page.wait_for_function("window.TWIN && TWIN.ready && !TWIN.busy", timeout=150000)
    page.wait_for_timeout(700)


def jump(page, at):
    page.evaluate("at => {document.getElementById('twin-jump').value = at; document.getElementById('twin-go').click()}", at)
    ready(page, at)


def open_sheet(page, machine, clean):
    """Open the machine's paper sheet and page back to one clean. Returns what the paper shows."""
    page.evaluate("id => __CS.open(id, true)", machine)
    ids = page.evaluate("id => __S5.sheets(id).map(x => x.id)", machine)
    if clean not in ids:
        return None
    for _ in range(len(ids) - 1 - ids.index(clean)):
        page.evaluate("__CS.prev()")
    page.wait_for_timeout(250)
    return page.evaluate("""() => {const f = document.querySelector('.cssheet'), q = s => [...f.querySelectorAll(s)];
      const hw = q('svg.cspaper text.hw').map(e => e.textContent);
      return {on: f.style.display !== 'none', head: f.querySelector('.cshd b').textContent, n: f.querySelector('.csn').textContent,
        title: f.querySelector('text.prh').textContent, hall: f.querySelector('text.prs').textContent, hw: hw,
        steps: q('g.s5st').map(g => ({step: g.getAttribute('data-step'), done: g.getAttribute('data-done') === '1',
          ticks: g.querySelectorAll('path.tk').length, signed: g.getAttribute('data-signed'), time: g.getAttribute('data-time'),
          shown: [...g.querySelectorAll('text')].map(e => e.textContent)})),
        swabs: q('g.s5sw').map(g => ({sample: g.getAttribute('data-sample'), state: g.getAttribute('data-state'),
          shown: [...g.querySelectorAll('text')].map(e => e.textContent)})),
        stamp: f.querySelector('.sokt') ? 'VERIFIED' : f.querySelector('.snot') ? 'NOT VERIFIED' : '',
        classes: [...new Set(q('svg.cspaper *').map(e => e.getAttribute('class') || e.tagName))].sort(),
        text: f.textContent}}""")


def card(page, machine):
    page.evaluate("id => __CS.open(id, false)", machine)
    page.wait_for_timeout(120)
    return page.evaluate("__CS.state().card")


_page.server_for_this_script()
_page.files_for_this_script(_page.DECK_PORT, _page.ROOT / "deck")
with sync_playwright() as p, db() as c:
    b = p.chromium.launch(args=_page.CHROMIUM)
    page = b.new_page(viewport={"width": 1600, "height": 1000})
    page.on("pageerror", lambda e: OUT["console"].append("pageerror " + str(e)))
    page.on("console", lambda m: OUT["console"].append(m.text) if m.type == "error" else None)

    # ---- 1. the URL opens the paper sheet; the cut-short clean of slicer 3 shows what the record says
    AT = "2026-11-02T09:00"
    page.goto(PAGE + "?as_of=%s&view=halls&sheet=SL-3&full=1" % AT)
    ready(page, AT)
    st = page.evaluate("__CS.state()")
    check("?sheet=SL-3&full=1 opens the paper sheet of slicer 3 at load", st["sel"] == "SL-3" and st["full"] and "Slicer 3: cleaning sheets" in st["sheet"],
          {k: st[k] for k in ("sel", "full", "idx")})
    badges = page.evaluate("[...document.querySelectorAll('.csbadge')].map(e => [e.getAttribute('data-cs'), e.style.display, e.title])")
    # Combined page: lane s1 puts the pasteuriser's chart badge (PAST) in the same box, first. It is not a cleaning sheet:
    # it is counted apart here and in the view counts below, as this script already does for the simulator's.
    past = [x for x in badges if x[0] == "PAST"]
    badges = [x for x in badges if x[0] != "PAST"]
    check("a clipboard badge beside each slicer and the grater, with its tooltip",
          [x[0] for x in badges] == MACHINES and all(x[1] == "block" for x in badges) and len(past) == 1
          and badges[2][2] == "Cleaning sheets of slicer 3: click" and badges[4][2] == "Cleaning sheets of grater, line 5: click", past + badges)
    row = c.execute("SELECT * FROM cip_manual_cleans WHERE clean_id=?", (CUT,)).fetchone()
    want = db_steps(c, CUT, AT)
    got = open_sheet(page, "SL-3", CUT)
    OUT["cut"] = {"page": got, "db_steps": want, "db_row": dict(row)}
    page.screenshot(path=str(OUT_DIR / "cleaning-sheets-twin.png"))
    steps = [{k: s[k] for k in ("step", "done", "signed", "time")} for s in got["steps"]]
    check("cut-short clean: 5 steps equal to cip_clean_steps (step, done, who signed, time)", len(steps) == 5 and steps == want, {"page": steps, "db": want})
    done = [s for s in got["steps"] if s["done"]]
    rest = [s for s in got["steps"] if not s["done"]]
    check("cut-short clean: 3 steps ticked, each with its time and signature",
          len(done) == 3 and all(s["ticks"] == 1 and s["signed"] == "sanitation" and s["time"] in s["shown"] and "sanitation" in s["shown"] for s in done),
          [s["shown"] for s in done])
    check("cut-short clean: disinfect and final rinse not ticked, shown as not done with no signature and no time",
          [s["step"] for s in rest] == ["disinfect", "final rinse"]
          and all(s["ticks"] == 0 and not s["signed"] and not s["time"] and s["shown"][1:] == ["not done", "no signature"] for s in rest),
          [s["shown"] for s in rest])
    check("cut-short clean: start 22:45 and end 23:21, equal to cip_manual_cleans",
          row["t_start"][11:] == "22:45" and row["t_end"][11:] == "23:21" and got["hw"][2:4] == ["22:45", "23:21"]
          and got["hw"][1] == "Day " + day_label(row["t_start"]), got["hw"])
    actual = minute(row["t_end"]) - minute(row["t_start"])
    check("cut-short clean: the line Planned says %d min, cut short after %d min (planned_minutes, end less start)" % (row["planned_minutes"], actual),
          "%d min, cut short after %d min" % (row["planned_minutes"], actual) in got["hw"] and actual == 36 and row["planned_minutes"] == 60, got["hw"])
    full = [r for r in db_sheets(c, "SL-3", AT) if r["clean_type"] == "daily_full" and r["clean_id"] != CUT][-1]
    other = open_sheet(page, "SL-3", full["clean_id"])
    check("cut-short clean: drawn with the same marks as another daily full clean of slicer 3 (no alarm colour of its own)",
          got["stamp"] == other["stamp"] == "NOT VERIFIED" and set(got["classes"]) <= set(other["classes"]) | {"s5st"}
          and not page.evaluate("document.querySelectorAll('#simtl .mk.red').length"),
          {"cut": got["classes"], "other": other["classes"]})

    # ---- 2. a normal clean of another machine: every step ticked and signed
    for machine in ("SL-1", "GR-5"):
        last = db_sheets(c, machine, AT)[-1]
        want = db_steps(c, last["clean_id"], AT)
        got = open_sheet(page, machine, last["clean_id"])
        steps = [{k: s[k] for k in ("step", "done", "signed", "time")} for s in got["steps"]]
        check("%s, %s: all %d steps ticked and signed, equal to cip_clean_steps" % (machine, last["clean_id"], len(want)),
              steps == want and want and all(s["ticks"] == 1 and s["signed"] and s["time"] for s in got["steps"])
              and got["head"] == NAMES[machine] + ": cleaning sheets" and got["title"] == KINDS[last["clean_type"]].upper()
              and got["hw"][2:4] == [last["t_start"][11:], last["t_end"][11:]], {"page": steps, "hw": got["hw"]})
    n = len(db_sheets(c, "SL-3", AT))
    got = open_sheet(page, "SL-3", db_sheets(c, "SL-3", AT)[-1]["clean_id"])
    check("paper header counts slicer 3's sheets of the last %d days: %d of %d" % (DAYS, n, n), got["n"] == "%d of %d" % (n, n), got["n"])
    page.evaluate("__CS.prev()")
    page.wait_for_timeout(150)
    a = page.evaluate("__CS.state().idx")
    page.evaluate("__CS.next()")
    page.wait_for_timeout(150)
    check("previous and next page through the sheets", a == n - 2 and page.evaluate("__CS.state().idx") == n - 1, a)
    page.keyboard.press("Escape")
    s1 = page.evaluate("__CS.state()")
    page.keyboard.press("Escape")
    s2 = page.evaluate("__CS.state()")
    check("Escape closes the paper sheet, then the card", s1["sel"] == "SL-3" and not s1["full"] and s1["card"] and not s2["sel"], [s1["full"], s2["sel"]])

    # ---- 3. the check swabs of a deep clean, at five clocks, equal to lims_samples and lims_results at that clock
    for at, what in (("2026-10-29T09:00", "none taken yet"), ("2026-10-29T12:00", "taken, not sent"), ("2026-10-30T10:00", "sent, awaited"),
                     ("2026-11-02T08:30", "two reported, one not yet recorded"), ("2026-11-02T10:00", "all reported")):
        jump(page, at)
        want = db_swabs(c, DEEP, at)
        got = open_sheet(page, "SL-3", DEEP)
        api = [x for x in _page.get("/api/cleans?as_of=%s&equipment=SL-3&from=%s&to=%s" % (at, back(at), at))["data"] if x["clean_id"] == DEEP][0]
        swabs = [{"sample": s["sample"], "state": s["state"], "site": s["shown"][0].lower(), "words": s["shown"][1]} for s in got["swabs"]]
        expect = [{"sample": s["sample"], "state": s["state"], "site": s["site"], "words": s["words"]} for s in want]
        allrep = bool(want) and all(s["state"] == "reported" for s in want)
        line = ("Lab report received" + ("Day %s, %s, all negative" % (day_label(max(s["reported_at"] for s in want)),
                                                                     max(s["reported_at"] for s in want)[11:]) if allrep else "awaited"))
        stamp = "VERIFIED" if api["verification"]["verified"] else ""
        future = [s for s in want if s["reported_at"] and s["reported_at"] > at]
        check("deep clean swabs at %s (%s): equal to the lab records at that clock, nothing later" % (at, what),
              swabs == expect and line in got["text"] and got["stamp"] == stamp and not future
              and ("none recorded" in got["text"]) == (not want),
              {"page": swabs, "db": expect, "line": line, "stamp": got["stamp"], "rule": api["verification"]["verified"]})
        if at == "2026-11-02T08:30":
            page.screenshot(path=str(OUT_DIR / "cleaning-sheets-deep-twin.png"))
        text = card(page, "SL-3")
        words = ("Verified, swabs negative" if stamp else "Swabs sent, result awaited" if want and all(s["state"] in ("sent", "reported") for s in want)
                 else "Swabs taken, result awaited" if want else "Swabs due 3 hours into the next run")
        last = db_sheets(c, "SL-3", at)[-1]
        if last["clean_id"] == DEEP:
            check("card of slicer 3 at %s says: %s" % (at, words), "Verified" + words in text, text)
        else:
            deep_words = "Last deep clean: Day %s, %s" % (day_label(DEEP[:10] + "T00:00"), "verified" if stamp else "result awaited")
            check("card of slicer 3 at %s says: %s" % (at, deep_words), deep_words in text, text)

    # ---- 4. the badge's card of every machine equals its last clean in the database, at three clocks
    for at in ("2026-10-27T10:00", "2026-11-01T06:00", "2026-11-04T16:00"):
        jump(page, at)
        bad, seen = [], {}
        for machine in MACHINES:
            last = db_sheets(c, machine, at)[-1]
            cut = minute(last["t_end"]) - minute(last["t_start"]) < last["planned_minutes"]
            want = ["Machine" + NAMES[machine], "Kind of clean" + KINDS[last["clean_type"]] + (", cut short" if cut else "") + "Start to end",
                    "Start to endDay %s, %s to %s" % (day_label(last["t_start"]), last["t_start"][11:], last["t_end"][11:]),
                    "Signed by" + last["signed_by_role"] + "Verified"]
            text = card(page, machine)
            seen[machine] = last["clean_id"]
            if not all(w in text for w in want):
                bad.append({"machine": machine, "want": want, "page": text})
            shown = page.evaluate("id => document.querySelector('.csbadge[data-cs=\"' + id + '\"]').style.display", machine)
            if shown != "block":
                bad.append({"machine": machine, "badge": shown})
        check("badge and card of every machine equal its last clean in cip_manual_cleans at %s" % at, not bad, bad or seen)
        if at == "2026-11-01T06:00":
            check("slicer 3's card at 1 Nov 06:00 is the cut-short clean, said plainly", "Daily full clean, cut short" in card(page, "SL-3")
                  and seen["SL-3"] == CUT, seen["SL-3"])
            page.screenshot(path=str(OUT_DIR / "cleaning-card-twin.png"))

    # ---- 5. slider marks and slicer labels at three clocks
    for at in ("2026-10-28T12:00", "2026-11-02T09:00", "2026-11-05T12:00"):
        jump(page, at)
        deep_t, rep_t, labels = [], [], {}
        for machine in MACHINES:
            api = {x["clean_id"]: x for x in _page.get("/api/cleans?as_of=%s&equipment=%s&from=%s&to=%s" % (at, machine, back(at), at))["data"]}
            for r in db_sheets(c, machine, at):
                if r["clean_type"] != "deep":
                    continue
                if minute(r["t_start"]) >= 0:
                    deep_t.append(minute(r["t_start"]))
                sw = db_swabs(c, r["clean_id"], at)
                if sw and all(s["state"] == "reported" for s in sw):
                    rep = minute(max(s["reported_at"] for s in sw))
                    if rep >= 0:
                        rep_t.append(rep)
                    if api[r["clean_id"]]["verification"]["verified"] and machine != "GR-5":
                        labels[machine] = "last cleaning checked by a clean wipe test: Day " + day_label(r["t_start"])
        got = page.evaluate("""() => ({d: [...document.querySelectorAll('#simtl .csmk.d')].map(e => +e.getAttribute('data-t')).sort((a, b) => a - b),
          v: [...document.querySelectorAll('#simtl .csmk.v')].map(e => +e.getAttribute('data-t')).sort((a, b) => a - b),
          titles: [...document.querySelectorAll('#simtl .csmk')].map(e => e.title),
          labels: [1, 2, 3, 4].map(n => document.querySelector('[data-k=cl' + n + ']').textContent)})""")
        check("slider at %s: a tick per deep clean ended by the clock and a dot per lab report recorded by it (cip_manual_cleans, lims_results)" % at,
              got["d"] == sorted(deep_t) and got["v"] == sorted(rep_t) and (deep_t or rep_t)
              and all("weekly deep clean, Day" in t or "verified by the lab report, Day" in t for t in got["titles"]),
              {"page": [got["d"], got["v"]], "db": [sorted(deep_t), sorted(rep_t)]})
        want = [labels.get("SL-%d" % n, "") for n in (1, 2, 3, 4)]
        check("slicer labels at %s: the last deep clean the rule counts as verified (/api/cleans)" % at, got["labels"] == want and any(want),
              {"page": got["labels"], "want": want})

    # ---- 6. clicks: badge opens and closes the card, the card opens the paper; every view without an error
    jump(page, "2026-11-02T09:00")
    page.evaluate("__CS.close()")
    box = page.evaluate("(() => {const r = document.querySelector('.csbadge[data-cs=\"SL-2\"]').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]})()")
    page.mouse.click(box[0], box[1])
    page.wait_for_timeout(300)
    s1 = page.evaluate("__CS.state()")
    lead = page.evaluate("document.querySelector('.cslead').style.display")
    page.mouse.click(*page.evaluate("(() => {const r = document.querySelector('.cscard .csfacts').getBoundingClientRect(); return [r.left + 20, r.top + 20]})()"))
    page.wait_for_timeout(300)
    s2 = page.evaluate("__CS.state()")
    page.evaluate("document.querySelector('.cssheet .csx').click()")
    page.mouse.click(box[0], box[1])
    page.wait_for_timeout(300)
    s3 = page.evaluate("__CS.state()")
    check("a click on the badge opens the card with its leader line, a click on the card the paper sheet, the badge again closes",
          s1["sel"] == "SL-2" and s1["card"] and not s1["full"] and lead != "none" and s2["full"] and "Slicer 2: cleaning sheets" in s2["sheet"] and not s3["sel"],
          [s1["sel"], s1["full"], lead, s2["full"], s3["sel"]])
    views = {}
    for view in ("whole", "farms", "cheese", "halls", "cold", "customers"):
        page.evaluate("v => __SIM.goPre(v, true)", view)
        page.wait_for_timeout(900)
        views[view] = page.evaluate("[...document.querySelectorAll('.csbadge')].filter(e => e.style.display === 'block' && e.getAttribute('data-cs') !== 'PAST').length")
    check("badges on the packing halls, none on the whole chain, and nowhere an error in the six views",
          views["halls"] == 5 and views["whole"] == 0 and not OUT["console"],
          {"badges": views, "console": OUT["console"][:6]})

    # ---- 7. a fresh run reads the same sheets from its own records
    run, _ = _page.fresh_run("s5-check", "2026-11-02T09:00")
    page2 = b.new_page(viewport={"width": 1600, "height": 1000})
    page2.on("pageerror", lambda e: OUT["console"].append("run pageerror " + str(e)))
    page2.goto(PAGE + "?run=%s&as_of=2026-11-02T09:00&view=halls&sheet=SL-3&full=1" % run)
    ready(page2)
    got = open_sheet(page2, "SL-3", CUT)
    check("on a fresh run (%s) the cut-short sheet is the same" % run,
          got and [s["done"] for s in got["steps"]] == [True, True, True, False, False] and got["hw"][2:4] == ["22:45", "23:21"]
          and "Run records read" in page2.evaluate("document.getElementById('twin-status').textContent"), got and got["hw"])
    page2.close()

    # ---- the simulator at a comparable moment, for the eye
    sim = b.new_page(viewport={"width": 1600, "height": 1000})
    sim.goto(_page.SIMULATOR + "?view=halls&sheet=SL-3&full=1&clock=D1T09:00")
    sim.wait_for_function("window.__CS", timeout=60000)
    sim.wait_for_timeout(2500)
    for _ in range(2):
        sim.evaluate("__CS.prev()")
    sim.wait_for_timeout(300)
    sim.screenshot(path=str(OUT_DIR / "cleaning-sheets-sim.png"))
    ids = sim.evaluate("MAPINFO.cleanSheets.sheets['SL-3'].filter(x => x.end <= 12060).map(x => x.kind)")
    for _ in range(len(ids) - 3 - max(i for i, k in enumerate(ids) if k == "deep")):
        sim.evaluate("__CS.prev()")
    sim.wait_for_timeout(300)
    sim.screenshot(path=str(OUT_DIR / "cleaning-sheets-deep-sim.png"))
    sim.evaluate("__CS.open('SL-3', false)")
    sim.wait_for_timeout(300)
    sim.screenshot(path=str(OUT_DIR / "cleaning-card-sim.png"))
    sim.evaluate("__CS.close()")
    sim_views = {}
    for view in views:
        sim.evaluate("v => __SIM.goPre(v, true)", view)
        sim.wait_for_timeout(900)
        sim_views[view] = sim.evaluate("[...document.querySelectorAll('.csbadge')].filter(e => e.style.display === 'block' && e.getAttribute('data-cs') !== 'PAST').length")
    # under the new layout the dairy is one line on the customers view (plan, task L8c): its drawing and so its machine
    # badges are not shown there; in the five other views the twin still has as many as the simulator
    want_views = dict(sim_views)
    if _page.layout_on(page):
        want_views["customers"] = 0
    check("in each of the six views as many machine badges as on the simulator (none on the customers view, where the dairy is one line)",
          views == want_views and sim_views["customers"] > 0, {"twin": views, "simulator": sim_views})
    b.close()

check("no page error or console error", not OUT["console"], OUT["console"][:8])
(OUT_DIR / "s5-check.json").write_text(json.dumps(OUT, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
n_ok = sum(x["pass"] for x in OUT["checks"])
print("%d/%d passed" % (n_ok, len(OUT["checks"])))
sys.exit(0 if OUT["checks"] and n_ok == len(OUT["checks"]) else 1)
