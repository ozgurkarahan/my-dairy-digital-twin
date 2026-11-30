"""The new layout of the view after an alarm (wave L of docs/plan-alarm-view-layout.md), checked in a real browser.

    python -B tests/twin/page/layout_check.py l1            # part l1: the frame (one top row, the clock's box, More, the bottom line)
    python -B tests/twin/page/layout_check.py l1 l2         # several parts, in the order given (l2 to l4 are added by later tasks)

Written from the plan and from tests/_out/layout/briefs/contract.md, not from the page's code. Every address opened
here carries `&layout=b` (the flag), except the one load that proves today's page is untouched without it.
Uses the twin server on TWIN_TEST_PORT (starts one when none answers, and stops it). Makes its own runs, once for all
parts: alarm A (sample S-26-1159), alarm C (S-26-1164), both at 2026-11-03T15:00, and a run with one free-text lab
e-mail waiting and no case. The history (no run) is opened read only. Nothing is written to a run after its start,
except the one e-mail put in the inbox of the e-mail run. Windows: 1600 x 900 and 1280 x 720.

An unknown or missing part name runs nothing and exits 2. Exit code 0 only when every check passes.
Lines that start with `PASS ` or `FAIL ` are the checks (the group counts them). Pictures and the json go to
tests/_out/layout/ (shots-<part>/ and layout-check.json).

Part l1, in the order of the checks:
  - today's page without the flag is unchanged (no layout element visible), with the flag `TWIN.ly.on` and `body.lyB`;
  - `TWIN.ly.model()` equals the API on alarm A, on alarm C, on the e-mail run and on the history;
  - on four first screens at both sizes: heights, no page scroll, no cut text, the bottom line (day and hour, four marks,
    chip, the fitted sentence);
  - on alarm A at both sizes: every control of today's top rows reachable (date, speed, More with its entries,
    Assumptions, Words, Follow a lot);
  - on the history: the keys 1 to 6, Space, the run's name or "History", the date reached through the clock's box;
  - a fault of the server shows in red in the chip; "the clock waits" shows beside the clock; no console error.
"""
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path
from urllib.parse import urlencode

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _page  # noqa: E402

OUT_DIR = _page._support.OUT_ROOT / "layout"
OUT_DIR.mkdir(parents=True, exist_ok=True)
SIZES = ((1600, 900), (1280, 720))
T0 = "2026-11-03T15:00"
SAMPLE_A, SAMPLE_C = "S-26-1159", "S-26-1164"
FLAG = "layout=b"
LAB_EMAIL = "Sample: %s\nResult: detected\nReport: Synthetic lab report: Listeria monocytogenes detected."
MAIL = ("From: lab@example.invalid\nSubject: Result for a slicer swab\n\nSample S-26-1159 (blade, slicer 3): "
        "Listeria monocytogenes detected.\nSynthetic text for the layout check.")
SURE = "First lab test, not confirmed yet."
MARKS = ["= Calculated by rule", "? Proposed by rule", "~ Proposed by an agent", "! Decided by a person"]
WAIT_NOTE = "An agent is reading the records at this clock; the clock waits."
LAYOUT_IDS = ("ly-clock", "ly-more", "ly-chip", "ly-marks", "ly-strip")
MON = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
OUT = {"checks": [], "pictures": []}


def check(name, ok, detail=None):
    OUT["checks"].append({"name": name, "pass": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + ("" if ok or detail is None else " | " + json.dumps(detail, ensure_ascii=False, default=str)[:700]),
          flush=True)


def api(name, **args):
    return _page.get("/api/%s?%s" % (name, urlencode(args)))["data"]


def listify(data, key):
    return data if isinstance(data, list) else (data.get(key) or [])


# ---------- what the page is asked, in one place ----------
VIS = "const vis = e => { if (!e) return false; const r = e.getBoundingClientRect(), s = getComputedStyle(e); " \
      "return r.width > 2 && r.height > 2 && s.display !== 'none' && s.visibility !== 'hidden' && +s.opacity > 0.05 }; " \
      "const norm = t => (t || '').replace(/\\s+/g, ' ').trim(); const q = s => document.querySelector(s);"

PROBE = "sels => {" + VIS + " return sels.map(s => { const e = q(s); if (!e) return {s: s, n: 0, vis: false, inwin: false}; " \
        "const r = e.getBoundingClientRect(); return {s: s, n: document.querySelectorAll(s).length, vis: vis(e), " \
        "inwin: r.left >= -1 && r.top >= -1 && r.right <= innerWidth + 1 && r.bottom <= innerHeight + 1}}) }"

FRAME = "() => {" + VIS + """
  const cut = [];
  for (const root of [q('#simctl'), q('#bar')]) {
    if (!root) continue;
    for (const e of [root, ...root.querySelectorAll('*')]) {
      if (e.closest('svg') || e.closest('#ct') || e.tagName === 'INPUT' || e.tagName === 'SELECT') continue;
      const s = getComputedStyle(e), r = e.getBoundingClientRect();
      if (s.display === 'none' || s.visibility === 'hidden' || e.getClientRects().length === 0 || r.width <= 2 || e.clientWidth === 0) continue;
      if (e.scrollWidth > e.clientWidth + 1) cut.push({id: e.id || null, cls: String(e.className).slice(0, 40), text: norm(e.textContent).slice(0, 50),
        scroll: e.scrollWidth, client: e.clientWidth});
    }
  }
  const h = e => e ? Math.round(e.getBoundingClientRect().height * 10) / 10 : null;
  const chip = q('#ly-chip'), ct = q('#ct'), said = q('#ly-said'), sid = q('#sid'), marks = [...document.querySelectorAll('#ly-marks .tw-mark')];
  const de = document.documentElement, cr = chip ? chip.getBoundingClientRect() : null;
  return {simctl: h(q('#simctl')), bar: h(q('#bar')), scrollH: de.scrollHeight, innerH: innerHeight, scrollW: de.scrollWidth, innerW: innerWidth,
    cut: cut.slice(0, 6), asof: window.TWIN ? TWIN.as_of : null, sid: norm(sid && sid.textContent), sidVis: vis(sid),
    marksBox: document.querySelectorAll('#ly-marks').length, marks: marks.map(e => norm(e.textContent)), marksVis: marks.every(vis),
    chip: chip ? {vis: vis(chip), text: norm(chip.textContent), cut: chip.scrollWidth > chip.clientWidth + 1, cls: chip.className,
      inwin: cr.left >= -1 && cr.top >= -1 && cr.right <= innerWidth + 1 && cr.bottom <= innerHeight + 1} : null,
    ct: norm(ct && ct.textContent), ctVis: vis(ct), saidThere: !!said, saidVis: vis(said), said: norm(said && said.textContent)}
}"""

MODEL = "() => { try { return TWIN.ly.model() } catch (e) { return {error: String(e)} } }"
OPEN_BOXES = "() => ['ly-clockbox', 'ly-speedbox', 'ly-morebox'].filter(id => { const e = document.getElementById(id); " \
             "if (!e) return false; const s = getComputedStyle(e); return e.getBoundingClientRect().width > 2 && s.display !== 'none' && s.visibility !== 'hidden' })"
BOX_BUTTON = {"ly-clockbox": "#ly-clock", "ly-speedbox": "#ly-speed", "ly-morebox": "#ly-more"}
ASM = "() => { const a = document.getElementById('simasm'), h = a && a.querySelector('h2'); " \
      "return {on: !!a && a.classList.contains('on'), h: h ? h.textContent.trim() : null} }"


class Ctx:
    def __init__(self, browser, runs):
        self.browser = browser
        self.run_a, self.run_c, self.run_mail = runs
        self.seen = []            # the console and page errors of every page of the part, but the one made to fail
        self.expected = {}
        self.cache = {}


def open_page(ctx, query, size, at=None, flag=True, routes=(), track=True, ready=True, listeners=()):
    """A page at one window size. Returns (page, None), or (None, reason) when it did not come up."""
    page = ctx.browser.new_page(viewport={"width": size[0], "height": size[1]})
    page.set_default_timeout(10000)
    seen = []
    if track:
        ctx.seen.append(seen)
    page.on("pageerror", lambda e: seen.append("pageerror " + str(e)))
    page.on("console", lambda m: seen.append(m.type + " " + m.text) if m.type == "error" else None)
    for pattern, handler in routes:
        page.route(pattern, handler)
    for event, fn in listeners:
        page.on(event, fn)
    # flag=True: no layout parameter (the page's own default is what is tested); flag=False: layout=0, today's page
    q = "&".join(x for x in (query, "" if flag else "layout=0") if x)
    try:
        page.goto(_page.PAGE + "?" + q, timeout=60000)
        if ready:
            page.wait_for_function("at => window.TWIN && TWIN.ready && !TWIN.busy && (!at || TWIN.as_of === at)", arg=at, timeout=180000)
        if flag and ready:
            page.wait_for_function("() => !!document.getElementById('ly-chip')", timeout=10000)
        page.wait_for_timeout(500)
    except Exception as e:  # noqa: BLE001
        reason = str(e).splitlines()[0][:300]
        page.close()
        return None, reason
    return page, None


def errors(ctx):
    return [s for seen in ctx.seen for s in seen if "Map ground off" not in s and "Failed to load resource" not in s]


def shot(page, name, part="l1"):
    folder = OUT_DIR / ("shots-" + part)
    folder.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(folder / name))
    OUT["pictures"].append(name)


def tag_of(size):
    return "%dx%d" % size


def attempt(fn):
    """Run one interaction; a page that lacks the control gives a failed check with the reason, never a crash."""
    try:
        return fn()
    except Exception as e:  # noqa: BLE001
        return {"error": str(e).splitlines()[0][:300]}


def close_menus(page):
    for _ in range(3):
        opened = page.evaluate(OPEN_BOXES)
        if not opened:
            return True
        for box in opened:
            page.click(BOX_BUTTON[box])
        page.wait_for_timeout(150)
        if page.evaluate(OPEN_BOXES):
            page.keyboard.press("Escape")
            page.wait_for_timeout(150)
    return not page.evaluate(OPEN_BOXES)


def open_box(page, button, box):
    if not page.evaluate("id => { const e = document.getElementById(id); return !!e && e.getBoundingClientRect().width > 2 && getComputedStyle(e).display !== 'none' }", box):
        close_menus(page)
        page.click(button)
    page.wait_for_function("id => { const e = document.getElementById(id); return !!e && e.getBoundingClientRect().width > 2 && getComputedStyle(e).display !== 'none' }",
                           arg=box, timeout=4000)


def all_fine(probes):
    return all(p["n"] >= 1 and p["vis"] and p["inwin"] for p in probes)


# ---------- the runs ----------
def lab_run(prefix, sample):
    """As _page.fresh_run, but the e-mail's Report line names the germ, as the records of a real report do (s6_check's words)."""
    name = "%s-%s" % (prefix, time.strftime("%m%d-%H%M%S"))
    _page.post("runs", {"run": name, "as_of": T0})
    return name, _page.post("intake", {"run": name, "as_of": T0, "email": LAB_EMAIL % sample})


def make_runs():
    run_a, intake_a = lab_run("ly-a", SAMPLE_A)
    run_c, intake_c = lab_run("ly-c", SAMPLE_C)
    for sample, intake in ((SAMPLE_A, intake_a), (SAMPLE_C, intake_c)):
        if not (intake and intake["classification"] == "alarm"):
            raise SystemExit("The lab e-mail of %s did not give an alarm" % sample)
    run_m, _ = _page.fresh_run("ly-mail", T0)
    _page.post("inbox", {"run": run_m, "as_of": T0, "email": MAIL})
    return run_a, run_c, run_m


def read_expected(run, sample):
    """What the API says at the clock of the check, with the page's own question for each figure."""
    scope = api("scope", run=run, as_of=T0, trigger=sample)
    lots = scope["affected"] + scope["uncertain"] + scope["suspect"]
    notice = api("notice", run=run, as_of=T0, lots=",".join(lots))
    return {"scope": scope, "lots": lots, "notice": notice,
            "props": [p for p in listify(api("proposals", run=run, as_of=T0), "proposals") if not p.get("retired_at")],
            "decisions": listify(api("decisions", run=run, as_of=T0), "decisions"),
            "cases": listify(api("cases", run=run, as_of=T0), "cases"),
            "inbox": listify(api("inbox", run=run, as_of=T0), "inbox")}


def waiting_mails(inbox):
    return sum(1 for m in inbox if m.get("state") in ("waiting", "proposed", "no_match"))


def stage_of(trigger):
    ev = trigger.get("evidence") or {}
    return ev.get("stage") or (ev.get("detail") or {}).get("stage")


def model_alarm(ctx, page, tag, run, sample):
    """Six checks: the model of alarm `tag` against the scope, notice, proposals, decisions, cases and inbox reads."""
    try:
        page.wait_for_function("() => { try { const m = TWIN.ly.model(); return m.state === 'case' && !!m.far && !!m.waits } catch (e) { return false } }",
                               timeout=30000)
    except Exception:  # noqa: BLE001
        pass
    m = page.evaluate(MODEL)
    e = read_expected(run, sample)
    t, s, n = e["scope"]["trigger"] or {}, e["scope"], e["notice"]
    f, far, waits, mail = (m.get("found") or {}), (m.get("far") or {}), (m.get("waits") or {}), (m.get("mail") or {})
    stage = stage_of(t)
    equipment_ok = (f.get("equipment") == t.get("equipment")) if t.get("equipment") else (f.get("equipment") in (None, "", t.get("lot_id")))
    check("%s: the model says what was found (stage, sample, machine) as the alarm's own record does" % tag,
          bool(m.get("found")) and stage is not None and f.get("stage") == stage and f.get("sample") == t.get("sample_id")
          and f.get("kind") == t.get("kind") and equipment_ok,
          {"model": f, "api": {"stage": stage, "sample": t.get("sample_id"), "kind": t.get("kind"), "equipment": t.get("equipment"), "lot": t.get("lot_id")}})
    check("%s: the model's lots (all, affected, uncertain, suspect) equal the scope read" % tag,
          far.get("lots") == len(e["lots"]) and far.get("affected") == len(s["affected"]) and far.get("uncertain") == len(s["uncertain"])
          and far.get("suspect") == len(s["suspect"]) and len(e["lots"]) > 0,
          {"model": far, "api": {"affected": len(s["affected"]), "uncertain": len(s["uncertain"]), "suspect": len(s["suspect"]), "counts": s.get("counts")}})
    tot = n["totals"]
    check("%s: the model's packs, customers, in our store, on our trucks, at customers equal the notice read" % tag,
          far.get("packs") == tot["packs_made"] and far.get("customers") == tot["customers"] and far.get("held") == tot["packs_in_cold_store"]
          and far.get("trucks") == tot["packs_on_trucks"] and far.get("atCustomers") == tot["packs_at_customers"],
          {"model": far, "api": {k: tot.get(k) for k in ("packs_made", "customers", "packs_in_cold_store", "packs_on_trucks", "packs_at_customers")}})
    by = Counter(p["action"] for p in e["props"])
    check("%s: the model's proposals, kinds and count per kind equal the open rows of the proposals read" % tag,
          waits.get("proposals") == len(e["props"]) and waits.get("kinds") == len(by) and waits.get("byKind") == dict(by),
          {"model": {k: waits.get(k) for k in ("proposals", "kinds", "byKind")}, "api": {"proposals": len(e["props"]), "kinds": len(by), "byKind": dict(by)}})
    signed = any(d.get("action") == "sign_scope" and d.get("in_force") for d in e["decisions"])
    case_id = e["cases"][0].get("case_id") if e["cases"] else None
    check("%s: the model is in state case with the case of the cases read, the scope not signed, no e-mail waiting" % tag,
          m.get("state") == "case" and case_id is not None and m.get("caseId") == case_id and m.get("moreCases") == len(e["cases"]) - 1
          and waits.get("signed") is False and not signed and mail.get("waiting") == waiting_mails(e["inbox"]),
          {"model": {k: m.get(k) for k in ("state", "caseId", "moreCases")}, "signed": waits.get("signed"), "mail": mail,
           "api": {"case": case_id, "cases": len(e["cases"]), "signed_in_force": signed, "mails": waiting_mails(e["inbox"])}})
    texts = ((f.get("text") or "") + " " + (f.get("short") or "")).lower()
    check("%s: the finding is worded by its stage (%s): a first lab test is 'not confirmed yet' and never 'positive'" % (tag, stage),
          (f.get("sure") == SURE and "positive" not in texts) if stage == "screen" else (isinstance(f.get("sure"), str) and bool(f.get("sure"))),
          {"stage": stage, "sure": f.get("sure"), "text": f.get("text"), "short": f.get("short")})
    ctx.expected[tag] = {"scope_lots": len(e["lots"]), "proposals": len(e["props"]), "stage": stage}


def model_mail(ctx, page):
    try:
        page.wait_for_function("() => { try { return TWIN.ly.model().state === 'mail' } catch (e) { return false } }", timeout=30000)
    except Exception:  # noqa: BLE001
        pass
    m = page.evaluate(MODEL)
    inbox = listify(api("inbox", run=ctx.run_mail, as_of=T0), "inbox")
    want = waiting_mails(inbox)
    check("e-mail run: the model is in state mail, and the e-mails waiting for a person are those of the inbox read",
          m.get("state") == "mail" and want >= 1 and (m.get("mail") or {}).get("waiting") == want,
          {"model": {"state": m.get("state"), "mail": m.get("mail"), "error": m.get("error")}, "api_waiting": want, "api_states": [x.get("state") for x in inbox]})


def model_none(page):
    m = page.evaluate(MODEL)
    check("history: the model is in state none (no case, no e-mail: a day with no alarm)", m.get("state") == "none",
          {"state": m.get("state"), "error": m.get("error")})


# ---------- the checks of a first screen ----------
def frame_checks(page, label, size):
    g = page.evaluate(FRAME)
    s = "%s at %s" % (label, tag_of(size))
    check("%s: the top row is at most 56 px high and the bottom line at most 36 px" % s,
          g["simctl"] is not None and g["bar"] is not None and g["simctl"] <= 56.5 and g["bar"] <= 36.5, {"simctl": g["simctl"], "bar": g["bar"]})
    check("%s: the page does not scroll, down or sideways" % s, g["scrollH"] <= g["innerH"] and g["scrollW"] <= g["innerW"],
          {"scroll": [g["scrollW"], g["scrollH"]], "window": [g["innerW"], g["innerH"]]})
    check("%s: no text is cut in the top row or in the bottom line" % s, not g["cut"], g["cut"])
    at = g["asof"] or ""
    day = "%d %s" % (int(at[8:10]), MON[int(at[5:7]) - 1]) if re.match(r"^\d{4}-\d\d-\d\dT\d\d:\d\d", at) else None
    check("%s: the bottom line shows the day and hour of the clock (%s)" % (s, at), bool(day) and g["sidVis"] and day in g["sid"] and at[11:16] in g["sid"],
          {"sid": g["sid"], "as_of": at, "visible": g["sidVis"]})
    check("%s: the bottom line holds the four marks, each with its words" % s,
          g["marksBox"] == 1 and g["marks"] == MARKS and g["marksVis"], {"boxes": g["marksBox"], "marks": g["marks"], "visible": g["marksVis"]})
    chip = g["chip"] or {}
    check("%s: the chip is visible and not cut, and it says something" % s,
          bool(chip) and chip["vis"] and chip["inwin"] and not chip["cut"] and bool(chip["text"]), chip or "no #ly-chip")
    said = g["said"]
    fitted = (not g["saidVis"]) or (bool(said) and g["ct"].startswith(said) and not said.endswith("\u2026") and not said.endswith("..."))
    check("%s: the full sentence is kept (hidden) and the fitted sentence is whole, its first part, or hidden, never cut with dots" % s,
          g["saidThere"] and bool(g["ct"]) and not g["ctVis"] and fitted, {"ct": g["ct"][:120], "ct_visible": g["ctVis"], "said": said[:120], "said_visible": g["saidVis"],
                                                                          "said_exists": g["saidThere"]})


# ---------- every control of today's top rows ----------
def controls_a(ctx, page, size):
    s = tag_of(size)
    run = ctx.run_a

    def clock():
        close_menus(page)
        page.click("#ly-clock")
        page.wait_for_timeout(200)
        p = page.evaluate(PROBE, ["#ly-clockbox", "#twin-jump", "#twin-go"])
        return {"probe": p, "expanded": page.get_attribute("#ly-clock", "aria-expanded")}
    got = attempt(clock)
    check("alarm A at %s: the clock opens its box, with the date field and Jump in it, and the button says it is expanded" % s,
          "probe" in got and all_fine(got["probe"]) and got["expanded"] == "true", got)

    def speed_open():
        close_menus(page)
        page.click("#ly-speed")
        page.wait_for_timeout(200)
        p = page.evaluate(PROBE, ["#ly-speedbox"])
        buttons = page.evaluate("() => {" + VIS + " return [...document.querySelectorAll('#simspd button')].map(b => ({t: norm(b.textContent), vis: vis(b)}))}")
        return {"probe": p, "buttons": buttons}
    got = attempt(speed_open)
    check("alarm A at %s: the speed chip opens its box with the three speed buttons" % s,
          "probe" in got and all_fine(got["probe"]) and len(got["buttons"]) == 3 and all(b["vis"] for b in got["buttons"]), got)

    def speed_pick():
        before = page.evaluate("() => (document.getElementById('ly-speed').textContent || '').replace(/\\s+/g, ' ').trim()")
        page.locator("#simspd button:not(.sel)").first.click()
        page.wait_for_timeout(300)
        after = page.evaluate("() => (document.getElementById('ly-speed').textContent || '').replace(/\\s+/g, ' ').trim()")
        return {"before": before, "after": after}
    got = attempt(speed_pick)
    check("alarm A at %s: choosing another speed changes the text of the chip" % s, "after" in got and got["before"] != got["after"] and bool(got["after"]), got)

    def more():
        close_menus(page)
        page.click("#ly-more")
        page.wait_for_timeout(200)
        ids = ["#ly-morebox", "#twin-retry", "#twin-helper-link", "#twin-db", "#twin-status", "#simasmb", "#simwordb", "#ly-more-decisions", "#simtag"]
        tag = page.evaluate("() => { const e = document.getElementById('simtag'); return {inner: e ? e.innerText : '', "
                            "lines: e ? e.innerText.split('\\n').map(x => x.trim()).filter(Boolean) : []} }")
        db = page.evaluate("() => (document.getElementById('twin-db') || {}).textContent || ''")
        return {"probe": page.evaluate(PROBE, ids), "lines": tag["lines"], "db": db}
    got = attempt(more)
    lines = got.get("lines") or []
    wanted = ["Synthetic records only", "Scope: calculated by rule", "Beyond the door: estimates not shown"]
    check("alarm A at %s: More opens a menu with Refresh records, the helper link, the run's name, the status, Assumptions, Words, Other decisions and the three lines"
          % s, "probe" in got and all_fine(got["probe"]) and len(lines) == 3 and all(w in " ".join(lines) for w in wanted),
          {"missing": [p["s"] for p in got.get("probe", []) if not (p["n"] >= 1 and p["vis"] and p["inwin"])], "lines": lines, "error": got.get("error")})
    check("alarm A at %s: the menu names the run (%s)" % (s, run), run in (got.get("db") or ""), got.get("db") or got.get("error"))

    def assumptions():
        open_box(page, "#ly-more", "ly-morebox")
        page.click("#simasmb")
        page.wait_for_function("() => { const a = document.getElementById('simasm'); return !!a && a.classList.contains('on') }", timeout=4000)
        got = page.evaluate(ASM)
        page.click("#simasx")
        page.wait_for_timeout(300)
        got["closed"] = not page.evaluate(ASM)["on"]
        return got
    got = attempt(assumptions)
    check("alarm A at %s: Assumptions, pressed in the menu, opens the assumptions panel as today, and Close shuts it" % s,
          bool(got.get("on")) and bool(got.get("h")) and got.get("h") != "Plain words" and got.get("closed") is True, got)

    def words():
        close_menus(page)
        open_box(page, "#ly-more", "ly-morebox")
        page.click("#simwordb")
        page.wait_for_function("() => { const a = document.getElementById('simasm'); return !!a && a.classList.contains('on') }", timeout=4000)
        got = page.evaluate(ASM)
        page.click("#simasx")
        page.wait_for_timeout(300)
        got["closed"] = not page.evaluate(ASM)["on"]
        return got
    got = attempt(words)
    check("alarm A at %s: Words, pressed in the menu, opens 'Plain words' as today, and Close shuts it" % s,
          bool(got.get("on")) and got.get("h") == "Plain words" and got.get("closed") is True, got)

    def follow():
        close_menus(page)
        return page.evaluate("() => {" + VIS + " const f = q('#simfolb'), c = q('#simctl'); if (!f || !c) return {vis: false}; "
                             "const a = f.getBoundingClientRect(), b = c.getBoundingClientRect(); return {vis: vis(f), "
                             "inside: a.top >= b.top - 1 && a.bottom <= b.bottom + 1 && a.right <= innerWidth + 1, box: [a.left, a.top, a.right, a.bottom], row: [b.top, b.bottom]} }")
    got = attempt(follow)
    check("alarm A at %s: 'Follow a lot' is in the top row, visible" % s, bool(got.get("vis")) and bool(got.get("inside")), got)


def history_checks(page):
    """The history at 1600 x 900: the keys, Space, the name in More, the date through the clock's box. Read only."""
    def keys():
        views = page.evaluate("() => [...document.querySelectorAll('#simstops button')].map(b => b.getAttribute('data-v'))")
        got = []
        page.evaluate("() => { if (document.activeElement) document.activeElement.blur() }")
        for i in range(6):
            page.keyboard.press(str(i + 1))
            try:
                page.wait_for_function("v => { const b = document.querySelector('#simstops button.sel'); return !!b && b.getAttribute('data-v') === v }",
                                       arg=views[i], timeout=5000)
                got.append(True)
            except Exception:  # noqa: BLE001
                got.append(page.evaluate("() => { const b = document.querySelector('#simstops button.sel'); return b ? b.getAttribute('data-v') : null }"))
        return {"views": views, "result": got}
    got = attempt(keys)
    check("history: the keys 1 to 6 change the view to the six views of the chips, in order",
          "views" in got and len(got["views"]) == 6 and got["result"] == [True] * 6, got)

    def space():
        text = "() => document.getElementById('simplay').textContent.trim()"
        page.evaluate("() => { if (document.activeElement) document.activeElement.blur() }")
        before = page.evaluate(text)
        page.keyboard.press("Space")
        try:
            page.wait_for_function("() => document.getElementById('simplay').textContent.trim() === 'Pause'", timeout=3000)
        except Exception:  # noqa: BLE001
            pass
        playing = page.evaluate(text)
        page.keyboard.press("Space")
        try:
            page.wait_for_function("() => document.getElementById('simplay').textContent.trim() === 'Play'", timeout=3000)
        except Exception:  # noqa: BLE001
            pass
        return {"before": before, "after_one": playing, "after_two": page.evaluate(text)}
    got = attempt(space)
    check("history: Space starts Play (the button says Pause) and a second Space pauses it",
          got.get("before") == "Play" and got.get("after_one") == "Pause" and got.get("after_two") == "Play", got)

    def db():
        open_box(page, "#ly-more", "ly-morebox")
        return {"text": page.evaluate("() => (document.getElementById('twin-db') || {}).textContent || ''")}
    got = attempt(db)
    check("history: the menu says it is the history, not a run (the words 'History' in the run's place)", "History" in (got.get("text") or ""), got)

    def jump():
        close_menus(page)
        now = page.evaluate("() => TWIN.as_of")
        target = "2026-11-02T09:00" if now != "2026-11-02T09:00" else "2026-11-02T10:00"
        page.click("#ly-clock")
        page.wait_for_timeout(200)
        page.fill("#twin-jump", target)
        page.click("#twin-go")
        page.wait_for_function("t => window.TWIN && TWIN.ready && !TWIN.busy && TWIN.as_of === t", arg=target, timeout=120000)
        page.wait_for_timeout(400)
        return {"from": now, "target": target, "as_of": page.evaluate("() => TWIN.as_of"),
                "sid": page.evaluate("() => (document.getElementById('sid') || {}).textContent || ''")}
    got = attempt(jump)
    check("history: a date filled in the clock's box and Jump moves the clock there (the page's clock and the bottom line)",
          got.get("as_of") == got.get("target") and bool(got.get("target")) and got["target"][11:16] in re.sub(r"\s+", " ", got.get("sid") or ""), got)


# ---------- a fault, and the clock that waits ----------
def fault_check(ctx):
    def alarms_fail(route):
        route.fulfill(status=500, content_type="application/json", body=json.dumps({"error": "Synthetic fault for the layout check."}))
    page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (ctx.run_a, T0), SIZES[0], ready=False, track=False, routes=[("**/api/alarms*", alarms_fail)])
    if page is None:
        check("a fault of the server shows in red in the chip, without opening More", False, why)
        return
    try:
        page.wait_for_function("() => !!document.querySelector('#twin-status.bad')", timeout=120000)
        page.wait_for_function("() => { const c = document.getElementById('ly-chip'); return !!c && c.classList.contains('ly-fault') }", timeout=10000)
    except Exception:  # noqa: BLE001
        pass
    got = page.evaluate("() => {" + VIS + " const c = q('#ly-chip'), s = q('#twin-status'); return {chip: c ? {cls: c.className, text: norm(c.textContent), vis: vis(c)} : null, "
                        "status: s ? {cls: s.className, text: norm(s.textContent)} : null, more_open: !!q('#ly-morebox') && vis(q('#ly-morebox'))} }")
    chip = got["chip"] or {}
    check("a fault of the server shows in red in the chip, without opening More (one read answers HTTP 500)",
          bool(chip) and "ly-fault" in chip["cls"].split() and chip["vis"] and not got["more_open"], got)
    shot(page, "fault-chip-%s.png" % tag_of(SIZES[0]))
    page.close()


def clock_waits(ctx):
    cases = listify(api("cases", run=ctx.run_a, as_of=T0), "cases")
    case_id = cases[0]["case_id"] if cases else None
    job = {"run": ctx.run_a, "agent": "lot-scoping", "case_id": case_id, "state": "running", "ok": None, "reason": None,
           "started_wall": "2026-11-16T10:00:00Z", "ended_wall": None, "seconds": 3}

    def jobs(route):
        if route.request.method == "POST":
            return route.fulfill(status=202, content_type="application/json", body=json.dumps({"job": job}))
        return route.fulfill(status=200, content_type="application/json", body=json.dumps({"job": job, "busy": True}))
    page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (ctx.run_a, T0), SIZES[0], at=T0, routes=[("**/api/agent-jobs*", jobs)])
    if page is None:
        check("while an agent reads: the note 'the clock waits' is seen beside the clock without opening anything", False, why)
        check("while an agent reads: Play and the clock box's Jump are switched off", False, why)
        return
    try:
        page.wait_for_function("() => { const n = document.getElementById('ly-clocknote'); return !!n && n.textContent.indexOf('the clock waits') >= 0 }", timeout=30000)
    except Exception:  # noqa: BLE001
        pass
    got = page.evaluate("() => {" + VIS + " const n = q('#ly-clocknote'); return {vis: vis(n), text: norm(n && n.textContent), play: q('#simplay').disabled, go: q('#twin-go').disabled, "
                        "boxes_open: ['ly-clockbox', 'ly-speedbox', 'ly-morebox'].filter(i => vis(document.getElementById(i)))} }")
    check("while an agent reads: the note 'the clock waits' is seen beside the clock without opening anything",
          got["vis"] and WAIT_NOTE in got["text"] and not got["boxes_open"], got)
    check("while an agent reads: Play and the clock box's Jump are switched off", got["play"] is True and got["go"] is True, {"play_disabled": got["play"], "go_disabled": got["go"]})
    shot(page, "clock-waits-%s.png" % tag_of(SIZES[0]))
    page.close()


DRAWER = "() => { const d = document.getElementById('simdrawer'); if (!d) return {on: false}; const r = d.getBoundingClientRect(), s = getComputedStyle(d); " \
         "return {on: d.classList.contains('on') && s.display !== 'none' && r.width > 100 && r.right > 0 && r.left < innerWidth, sheet: d.getAttribute('data-ly-sheet'), " \
         "text: (d.textContent || '').replace(/\\s+/g, ' ').slice(0, 2000)} }"


def more_and_chip_checks(ctx):
    """Three checks added once the page existed (wave L2 tightens the first two: the chip opens the sheet 'What was found',
    data-ly-sheet='found', not only the drawer on the alarm content)."""
    page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (ctx.run_a, T0), SIZES[0], at=T0)
    if page is None:
        for name in ("the chip's text is the model's chip", "a click on the chip opens the alarm panel (the sheet 'What was found' from wave L2)",
                     "Other decisions in More opens the block of decisions"):
            check(name, False, why)
        return
    got = page.evaluate("() => ({chip: (document.getElementById('ly-chip').textContent || '').replace(/\\s+/g, ' ').trim(), model: TWIN.ly.model().chip})")
    check("the chip's text equals the chip of TWIN.ly.model() (alarm A: one case open)",
          bool(got["model"]) and got["chip"] == got["model"] and "case" in got["model"], got)

    def chip_click():
        before = page.evaluate(DRAWER)
        page.click("#ly-chip")
        page.wait_for_timeout(500)
        after = page.evaluate(DRAWER)
        return {"before": before["on"], "after": after, "alarm_content": bool(re.search(r"alarm|Positive|detected|lots|case", after["text"], re.I))}
    got = attempt(chip_click)
    # wave L2 tightens this to: the sheet is open with data-ly-sheet == 'found'
    check("a click on the chip opens the alarm panel (until wave L2: the drawer open on the alarm content; then the sheet 'What was found')",
          "after" in got and got["before"] is False and got["after"]["on"] and got["alarm_content"], {k: (v if k != "after" else {a: b for a, b in v.items() if a != "text"}) for k, v in got.items()})
    page.close()
    page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (ctx.run_a, T0), SIZES[0], at=T0)
    if page is None:
        check("Other decisions in More opens the block of decisions on a run", False, why)
        return

    def other():
        open_box(page, "#ly-more", "ly-morebox")
        page.click("#ly-more-decisions")
        page.wait_for_function("() => { const s = document.getElementById('tw-action'), d = s && s.closest('details'); return !!d && d.open && s.getBoundingClientRect().width > 2 }", timeout=5000)
        return {"drawer": page.evaluate(DRAWER)["on"], "action_select_visible": True}
    got = attempt(other)
    check("Other decisions in More opens the panel on the block of decisions (the 'Other decisions' details, open, with its action list)",
          bool(got.get("drawer")) and got.get("action_select_visible") is True, got)
    page.close()


# ---------- part l1 ----------
def part_l1(ctx):
    # today's page, without the flag
    page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (ctx.run_a, T0), SIZES[0], at=T0, flag=False)
    if page is None:
        check("with layout=0: today's page is unchanged (no layout element is seen, TWIN.ly.on is false)", False, why)
    else:
        got = page.evaluate("() => {" + VIS + " const ids = %s; return {ly: !!(window.TWIN && TWIN.ly), on: window.TWIN && TWIN.ly ? TWIN.ly.on : null, "
                            "body: document.body.classList.contains('lyB'), seen: ids.filter(i => vis(document.getElementById(i)))} }" % json.dumps(list(LAYOUT_IDS)))
        check("with layout=0: today's page is unchanged (TWIN.ly.on is false, no class lyB, none of the layout's elements is seen)",
              got["ly"] and got["on"] is False and not got["body"] and not got["seen"], got)
        page.close()

    scenarios = (("alarm A", "run=%s&as_of=%s&view=customers" % (ctx.run_a, T0), T0),
                 ("alarm C", "run=%s&as_of=%s&view=customers" % (ctx.run_c, T0), T0),
                 ("e-mail run", "run=%s&as_of=%s" % (ctx.run_mail, T0), T0),
                 ("history", "", None))
    for label, query, at in scenarios:
        for size in SIZES:
            page, why = open_page(ctx, query, size, at=at)
            if page is None:
                check("%s at %s: the page comes up with the new layout by default" % (label, tag_of(size)), False, why)
                continue
            first = size == SIZES[0]
            if label == "alarm A" and first:
                got = page.evaluate("() => ({on: window.TWIN && TWIN.ly ? TWIN.ly.on : null, body: document.body.classList.contains('lyB')})")
                pb, whyb = open_page(ctx, "run=%s&as_of=%s&view=customers&layout=b" % (ctx.run_a, T0), size, at=T0)   # layout=b means on as well
                gotb = pb.evaluate("() => ({on: window.TWIN && TWIN.ly ? TWIN.ly.on : null, body: document.body.classList.contains('lyB')})") if pb else {"error": whyb}
                if pb:
                    pb.close()
                check("by default (no parameter) and with layout=b: TWIN.ly.on is true and the body has the class lyB", got["on"] is True and got["body"] and gotb.get("on") is True and gotb.get("body"), {"default": got, "layout_b": gotb})
            if first:
                if label == "alarm A":
                    model_alarm(ctx, page, "alarm A", ctx.run_a, SAMPLE_A)
                elif label == "alarm C":
                    model_alarm(ctx, page, "alarm C", ctx.run_c, SAMPLE_C)
                elif label == "e-mail run":
                    model_mail(ctx, page)
                else:
                    model_none(page)
            frame_checks(page, label, size)
            shot(page, "%s-%s.png" % (label.replace(" ", "-"), tag_of(size)))
            if label == "alarm A":
                controls_a(ctx, page, size)
            if label == "history" and first:
                history_checks(page)
            page.close()
    more_and_chip_checks(ctx)
    fault_check(ctx)
    clock_waits(ctx)
    bad = errors(ctx)
    check("no console error and no page error while part l1 ran (every page of the part but the one made to fail)", not bad, bad[:5] or None)


# ---------- part l2: the strip and the sheet ----------
# Written from the plan ("What the owner sees", decisions 1, 9, 10, 11, 12, the owner's answer 2, the places for the Supervisor,
# traps 1 and 2, rows L3, L4a, L4b, L4c, T-L2) and from contract.md. Assumptions are listed in the report of the task.
def n_(n):
    return format(n, ",")


TILES = "() => {" + VIS + """
  const rect = e => { if (!e) return null; const r = e.getBoundingClientRect(); return {l: r.left, t: r.top, r: r.right, b: r.bottom, w: r.width, h: r.height} };
  const cut = root => { const res = []; if (!root) return res;
    for (const e of [root, ...root.querySelectorAll('*')]) { const s = getComputedStyle(e), r = e.getBoundingClientRect();
      if (s.display === 'none' || s.visibility === 'hidden' || e.getClientRects().length === 0 || r.width <= 2 || e.clientWidth === 0) continue;
      if (e.scrollWidth > e.clientWidth + 1) res.push({id: e.id || null, cls: String(e.className).slice(0, 30), text: norm(e.textContent).slice(0, 40), scroll: e.scrollWidth, client: e.clientWidth}) }
    return res.slice(0, 4) };
  const out = {};
  for (const id of ['ly-tile-found', 'ly-tile-far', 'ly-tile-waits', 'ly-tile-mail']) { const e = document.getElementById(id);
    if (!e) { out[id] = null; continue }
    const s = getComputedStyle(e), bar = e.querySelector('[role=img]');
    out[id] = {vis: vis(e), rect: rect(e), text: norm(e.innerText), pressed: e.getAttribute('aria-pressed'), border: s.borderTopColor, bw: s.borderTopWidth,
      ruleMark: !!e.querySelector('.tw-mark.rule'), bar: bar ? bar.children.length : null, cut: cut(e)} }
  const strip = q('#ly-strip');
  out.strip = strip ? {vis: vis(strip), hidden: strip.hidden, rect: rect(strip)} : null;
  out.stage = rect(q('#stage')); out.simctl = rect(q('#simctl')); out.bar = rect(q('#bar'));
  out.small = ['ly-b-notices', 'ly-b-ask'].map(id => ({id: id, vis: vis(document.getElementById(id)), rect: rect(document.getElementById(id))}));
  const m = document.getElementById('ly-morecases'); out.more = m ? {vis: vis(m), text: norm(m.textContent)} : null;
  const de = document.documentElement; out.scroll = {h: de.scrollHeight, ih: innerHeight, w: de.scrollWidth, iw: innerWidth};
  return out }"""

SHEET = "() => {" + VIS + """
  const d = q('#simdrawer'), r = d ? d.getBoundingClientRect() : null, t = q('#ly-sheet-title'), c = q('#ly-sheet-close');
  const rr = e => { if (!e || !vis(e)) return null; const b = e.getBoundingClientRect(); return {l: b.left, t: b.top, r: b.right, b: b.bottom} };
  const hit = (a, b) => !!a && !!b && a.l < b.r - 0.5 && a.r > b.l + 0.5 && a.t < b.b - 0.5 && a.b > b.t + 0.5;
  const dr = d && vis(d) ? {l: r.left, t: r.top, r: r.right, b: r.bottom, w: r.width} : null;
  const pressed = ['ly-tile-found', 'ly-tile-far', 'ly-tile-waits', 'ly-tile-mail', 'ly-b-notices', 'ly-b-ask']
    .filter(i => { const e = document.getElementById(i); return !!e && e.getAttribute('aria-pressed') === 'true' });
  return {open: !!dr, attr: d ? d.getAttribute('data-ly-sheet') : null, api: window.TWIN && TWIN.ly ? TWIN.ly.sheet : null,
    title: t ? norm(t.textContent) : null, titleVis: vis(t), closeVis: vis(c), width: dr ? Math.round(dr.w * 10) / 10 : null,
    overlaps: dr ? ['#simctl', '#ly-strip', '#bar'].filter(s => hit(dr, rr(q(s)))) : [], pressed: pressed} }"""

DTEXT = "() => { const d = document.getElementById('simdrawer'); return d ? d.innerText.replace(/\\s+/g, ' ') : '' }"
FOLLOWS = "([a, b]) => { const x = document.querySelector(a), y = document.querySelector(b); return x && y ? !!(x.compareDocumentPosition(y) & Node.DOCUMENT_POSITION_FOLLOWING) : null }"
DUPS = "() => { const c = {}; document.querySelectorAll('[id]').forEach(e => { c[e.id] = (c[e.id] || 0) + 1 }); return Object.keys(c).filter(k => c[k] > 1) }"
TILE_IDS = ("ly-tile-found", "ly-tile-far", "ly-tile-waits", "ly-tile-mail")


def wait_tiles(page):
    try:
        page.wait_for_function("() => { const f = document.getElementById('ly-tile-far'), w = document.getElementById('ly-tile-waits');"
                               " return !!f && !!w && /lots?/.test(f.innerText) && !/reading/i.test(f.innerText + w.innerText) }", timeout=30000)
    except Exception:  # noqa: BLE001
        pass
    page.wait_for_timeout(400)


def open_sheet(page, name):
    page.evaluate("n => TWIN.ly.open(n)", name)
    try:
        page.wait_for_function("n => window.TWIN && TWIN.ly && TWIN.ly.sheet === n", arg=name, timeout=4000)
    except Exception:  # noqa: BLE001
        pass
    page.wait_for_timeout(700)


def close_sheet(page):
    page.evaluate("() => { if (TWIN.ly && TWIN.ly.close) TWIN.ly.close() }")
    page.wait_for_timeout(300)


def expected_for(ctx, run, sample):
    key = (run, sample)
    if key not in ctx.cache:
        ctx.cache[key] = read_expected(run, sample)
    return ctx.cache[key]


# ----- the first screen, alarm A and alarm C, both sizes -----
def first_screen(ctx, label, run, sample, size):
    s = "%s at %s" % (label, tag_of(size))
    page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (run, T0), size, at=T0)
    if page is None:
        check("%s: the first screen comes up with the strip" % s, False, why)
        return
    wait_tiles(page)
    g = page.evaluate(TILES)
    e = expected_for(ctx, run, sample)
    t = e["scope"]["trigger"] or {}
    stage = stage_of(t)
    found, far, waits = g["ly-tile-found"] or {}, g["ly-tile-far"] or {}, g["ly-tile-waits"] or {}
    # what was found, and how sure
    eq = t.get("equipment")
    mm = re.match(r"^(SL|GR)-(\d+)$", eq or "")
    words = ([eq, ("slicer %s" if mm and mm.group(1) == "SL" else "grater %s") % mm.group(2)] if mm else [eq]) if eq else [t.get("lot_id")]
    ft = found.get("text", "")
    check("%s: the tile 'What was found' holds the label Lab record (no mark =), the germ, the machine or lot, and how sure" % s,
          bool(found) and found["vis"] and "Lab record" in ft and not found["ruleMark"] and not ft.lstrip().startswith("=") and "Listeria" in ft
          and any(w and w.lower() in ft.lower() for w in words)
          and ((SURE in ft and "positive" not in ft.lower()) if stage == "screen" else True),
          {"text": ft, "stage": stage, "machine_or_lot": words, "rule_mark": found.get("ruleMark")})
    # how far
    nl, tot = len(e["lots"]), e["notice"]["totals"]
    sc = e["scope"]
    ftx = far.get("text", "")
    parts = (tot["packs_in_cold_store"], tot["packs_on_trucks"], tot["packs_at_customers"])
    miss = []
    if "%d lot" % nl not in ftx:
        miss.append("lots %d" % nl)
    for gname in ("affected", "uncertain", "suspect"):
        k = len(sc[gname])
        if k > 0 and size[0] >= 1600 and "%s %s" % (n_(k), gname) not in ftx:
            miss.append("%d %s" % (k, gname))
    if "%s packs" % n_(tot["packs_made"]) not in ftx:
        miss.append("packs")
    if not re.search(r"(?<![\d,])%d customers?\b" % tot["customers"], ftx):
        miss.append("customers %d" % tot["customers"])
    for pat, v in ((r"held", parts[0]), (r"on (?:our )?trucks", parts[1]), (r"at customers", parts[2])):
        if not re.search(r"(?<![\d,])%s\s+%s" % (re.escape(n_(v)), pat), ftx):
            miss.append("%s %s" % (n_(v), pat))
    check("%s: the tile 'How far' says the lots and their groups, packs, customers, and held / on trucks / at customers, each as the scope and notice reads" % s,
          bool(far) and far["vis"] and not miss, {"missing": miss, "text": ftx})
    check("%s: the bar of the tile 'How far' draws one part for each of the three figures that is not zero" % s,
          far.get("bar") is not None and far["bar"] == sum(1 for v in parts if v > 0), {"parts": parts, "drawn": far.get("bar")})
    # what waits
    by = Counter(p["action"] for p in e["props"])
    n, k = len(e["props"]), len(by)
    want = ("%d proposed %s in %d %s" % (n, "action" if n == 1 else "actions", k, "kind" if k == 1 else "kinds")) if n else "No proposed action waits"
    wt = waits.get("text", "")
    check("%s: the tile 'Waits for you' says %s and that the scope is to be signed" % (s, want),
          bool(waits) and waits["vis"] and want in wt and re.search(r"sign", wt, re.I) is not None and not re.search(r"signed", wt, re.I),
          {"text": wt, "api": {"proposals": n, "kinds": k}})
    # geometry
    st, sctl, bar = g["strip"] or {}, g["simctl"], g["bar"]
    srect = st.get("rect") or {}
    check("%s: the strip is at most 92 px high, the top row 56, the bottom line 36" % s,
          bool(st) and st["vis"] and srect["h"] <= 92.5 and sctl["h"] <= 56.5 and bar["h"] <= 36.5, {"strip": srect.get("h"), "top": sctl["h"], "bottom": bar["h"]})
    sc_ = g["scroll"]
    check("%s: the page does not scroll with the strip" % s, sc_["h"] <= sc_["ih"] and sc_["w"] <= sc_["iw"], sc_)
    cuts = {i: (g[i] or {}).get("cut") for i in TILE_IDS[:3] if (g[i] or {}).get("cut")}
    check("%s: no text is cut in a tile" % s, bool(found and far and waits) and not cuts, cuts or None)
    ws = [(g[i] or {}).get("rect", {}).get("w") for i in TILE_IDS[:3]]
    check("%s: the three tiles are of equal width (%s px)" % (s, ws), all(w is not None for w in ws) and max(ws) - min(ws) <= 2.5, ws)
    sm = g["small"]
    wr = waits.get("rect") or {}
    check("%s: the fourth cell holds the two small buttons Notices and Ask, after the three tiles, inside the strip" % s,
          all(b["vis"] and b["rect"] and b["rect"]["l"] >= wr.get("r", 1e9) - 1 and b["rect"]["r"] <= srect.get("r", 0) + 1 and b["rect"]["b"] <= srect.get("b", 0) + 1 for b in sm),
          sm)
    check("%s: the tile 'Waits for you' is the accented one (its border differs from the two others)" % s,
          bool(waits and found and far) and waits["border"] != found["border"] and waits["border"] != far["border"],
          {k_: (g[k_] or {}).get("border") for k_ in TILE_IDS[:3]})
    stage_h = (g["stage"] or {}).get("h")
    want_h = {1600: 716, 1280: 536}[size[0]]
    check("%s: the map is the height left by the strip (%d px, and shorter than a day with no alarm by the strip's own height)" % (s, want_h),
          stage_h is not None and abs(stage_h - want_h) <= 3 and abs(stage_h - ((size[1] - 92) - srect.get("h", 0))) <= 3, {"stage": stage_h, "strip": srect.get("h")})
    shot(page, "%s-%s.png" % (label.replace(" ", "-"), tag_of(size)), "l2")
    page.close()


# ----- no strip, one tile -----
def no_strip(ctx, label, query, size, at=None):
    page, why = open_page(ctx, query, size, at=at)
    s = "%s at %s" % (label, tag_of(size))
    if page is None:
        check("%s: no strip, the map at its full height" % s, False, why)
        return
    page.wait_for_timeout(800)
    g = page.evaluate(TILES)
    st = g["strip"]
    shown = [i for i in TILE_IDS if g[i] and g[i]["vis"]]
    want_h = size[1] - 92
    check("%s: no strip (#ly-strip not seen, no tile), the map %d px high" % (s, want_h),
          (st is None or not st["vis"]) and not shown and g["stage"] is not None and abs(g["stage"]["h"] - want_h) <= 2,
          {"strip": st, "tiles_seen": shown, "stage": (g["stage"] or {}).get("h")})
    page.close()


def mail_strip(ctx, size):
    s = "e-mail run at %s" % tag_of(size)
    page, why = open_page(ctx, "run=%s&as_of=%s" % (ctx.run_mail, T0), size, at=T0)
    if page is None:
        check("%s: the strip holds one tile, the laboratory e-mails waiting" % s, False, why)
        return
    try:
        page.wait_for_function("() => !!document.getElementById('ly-tile-mail')", timeout=30000)
    except Exception:  # noqa: BLE001
        pass
    g = page.evaluate(TILES)
    want = waiting_mails(listify(api("inbox", run=ctx.run_mail, as_of=T0), "inbox"))
    mt = g["ly-tile-mail"] or {}
    others = [i for i in TILE_IDS[:3] if g[i] and g[i]["vis"]]
    srect = (g["strip"] or {}).get("rect") or {}
    check("%s: the strip holds one tile, 'Laboratory e-mail waiting: %d' as the inbox read says, and no other tile; at most 92 px" % (s, want),
          bool(mt) and mt["vis"] and want >= 1 and ("Laboratory e-mail waiting: %d" % want) in mt["text"] and not others and srect.get("h", 999) <= 92.5,
          {"text": mt.get("text"), "others": others, "strip": srect.get("h")})
    page.close()


# ----- the sheets -----
OPENERS = (("found", "#ly-tile-found", ["ly-tile-found"], "the tile 'What was found'"),
           ("far", "#ly-tile-far", ["ly-tile-far"], "the tile 'How far'"),
           ("waits", "#ly-tile-waits", ["ly-tile-waits"], "the tile 'Waits for you'"),
           ("notices", "#ly-b-notices", ["ly-b-notices"], "the small button Notices"),
           ("ask", "#ly-b-ask", ["ly-b-ask"], "the small button Ask"),
           ("found", "#ly-chip", ["ly-tile-found"], "the chip of the bottom line"),
           ("lot", "#simfolb", [], "Follow a lot"))


def sheet_opening(ctx, size):
    s = "alarm A at %s" % tag_of(size)
    page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (ctx.run_a, T0), size, at=T0)
    if page is None:
        check("%s: the sheets can be tried" % s, False, why)
        return
    wait_tiles(page)
    for name, sel, pressed, what in OPENERS:
        def go():
            close_sheet(page)
            close_menus(page)
            page.click(sel)
            try:
                page.wait_for_function("n => window.TWIN && TWIN.ly && TWIN.ly.sheet === n", arg=name, timeout=4000)
            except Exception:  # noqa: BLE001
                pass
            page.wait_for_timeout(500)
            return page.evaluate(SHEET)
        got = attempt(go)
        if "open" in got:
            shot(page, "sheet-%s-%s%s.png" % (name, tag_of(size), "-chip" if "chip" in sel else ""), "l2")
        check("%s: %s opens the sheet '%s' (data-ly-sheet, a title, the tile pressed and no other), 360 px wide, over neither the strip, the top row nor the bottom line"
              % (s, what, name),
              "open" in got and got["open"] and got["attr"] == name and got["api"] == name and bool(got["title"]) and got["titleVis"]
              and sorted(got["pressed"]) == sorted(pressed) and got["width"] is not None and abs(got["width"] - 360) <= 2 and not got["overlaps"], got)
    if size == SIZES[0]:
        def replace():
            close_sheet(page)
            page.click("#ly-tile-found")
            page.wait_for_timeout(400)
            page.click("#ly-tile-far")
            page.wait_for_timeout(500)
            return page.evaluate(SHEET)
        got = attempt(replace)
        check("%s: opening a second sheet replaces the first (one sheet at a time, only the second tile pressed)" % s,
              got.get("attr") == "far" and got.get("pressed") == ["ly-tile-far"] and got.get("api") == "far", got)

        def toggle():
            page.click("#ly-tile-far")
            page.wait_for_timeout(500)
            return page.evaluate(SHEET)
        got = attempt(toggle)
        check("%s: a second click on the pressed tile closes the sheet" % s, got.get("open") is False and got.get("api") == "" and not got.get("pressed"), got)

        def closer():
            open_sheet(page, "waits")
            page.click("#ly-sheet-close")
            page.wait_for_timeout(500)
            return page.evaluate(SHEET)
        got = attempt(closer)
        check("%s: the Close button of the sheet closes it" % s, got.get("open") is False and got.get("api") == "" and not got.get("pressed"), got)

        def escape():
            page.click("#ly-b-notices")
            page.wait_for_timeout(500)
            page.keyboard.press("Escape")
            page.wait_for_timeout(500)
            return page.evaluate(SHEET)
        got = attempt(escape)
        check("%s: Esc closes the sheet" % s, got.get("open") is False and got.get("api") == "" and not got.get("pressed"), got)
    page.close()


# ----- what each sheet holds -----
def order_ok(text, patterns):
    idx = []
    for p in patterns:
        m = re.search(p, text, re.I)
        if not m:
            return False, [None]
        idx.append(m.start())
    return idx == sorted(idx) and len(set(idx)) == len(idx), idx


def sheet_contents(ctx):
    page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (ctx.run_a, T0), SIZES[0], at=T0)
    names = ("found", "far (ids of today's content)", "far (customers)", "waits", "notices", "ask", "lot")
    if page is None:
        for nme in names:
            check("sheet '%s' holds its content" % nme, False, why)
        return
    wait_tiles(page)
    e = expected_for(ctx, ctx.run_a, SAMPLE_A)
    t = e["scope"]["trigger"] or {}
    open_sheet(page, "found")
    text = page.evaluate(DTEXT)
    ok, idx = order_ok(text, [re.escape(t.get("sample_id") or "?") + "|" + re.escape(t.get("report_id") or "?"), r"what (?:has )?happened|before|earlier|previous", r"\bagents?\b"])
    sec = page.evaluate("() => { const e = document.querySelector('#simdrawer #ly-s-found'); return !!e }")
    check("sheet 'found' (alarm A): (alarm A has no e-mail in its inbox, so no e-mail block is drawn) where the result comes from, what happened before, then the agents, in that order, in #ly-s-found",
          ok and sec, {"positions": idx, "section": sec, "text": text[:600]})
    open_sheet(page, "far")
    # the farm codes (#twin-farms) are behind the milk switch and its "Show the N farms" (wave L4): press both, then the ids are looked at
    attempt(lambda: (page.click("#ly-milk"), page.wait_for_timeout(600), page.locator('#simdrawer [data-ly-list="milk|farms"]').first.click(timeout=3000), page.wait_for_timeout(600)))
    ids = page.evaluate("() => {" + VIS + " return ['s6cnt', 's6call', 's6cold', 's6road', 's6bal', 's6blank', 'twin-farms'].map(i => ({i: i, n: document.querySelectorAll('#' + i).length, "
                        "vis: vis(document.getElementById(i)), inside: !!document.querySelector('#simdrawer #' + i)})) }")
    bad = [x for x in ids if not (x["n"] == 1 and x["vis"] and x["inside"])]
    sec = page.evaluate("() => !!document.querySelector('#simdrawer #ly-s-far')")
    check("sheet 'far' (alarm A): today's #s6cnt, #s6call, #s6cold, #s6road, #s6bal, #s6blank and #twin-farms are each once in the page, visible, inside the sheet, in #ly-s-far",
          not bad and sec, {"bad": bad, "section": sec})
    text = page.evaluate(DTEXT)
    names_ = [c.get("name") for c in e["notice"]["customers"] if c.get("name")]
    check("sheet 'far' (alarm A): the customers are listed (a name of the notice read is there) and 'without narrowing' is said",
          any(nm in text for nm in names_) and re.search(r"without narrowing|narrowing", text, re.I) is not None, {"names": names_[:3], "text": text[:300]})
    open_sheet(page, "waits")
    text = page.evaluate(DTEXT)
    # A case with a pin and a good read `procedure` (every run made now): the procedure's steps, then the way to sign, without the heading
    # 'Your decisions' and the five written steps (decision 10: the steps are not written twice, the signature once).
    ok, idx = order_ok(text, [r"Proposed by rule", r"The steps", r"Sign the scope|Sign\b"])
    once = page.evaluate("() => ({blocks: document.querySelectorAll('section.twd').length, heads: [...document.querySelectorAll('h4')].filter(h => h.textContent.trim() === 'Your decisions').length, "
                         "steps: document.querySelectorAll('#simdrawer .sv-steps').length, written: document.querySelectorAll('#simdrawer .twd-path').length, forms: document.querySelectorAll('#simdrawer form.twd-form').length, "
                         "inside: !!document.querySelector('#simdrawer section.twd'), section: !!document.querySelector('#simdrawer #ly-s-waits')})")
    check("sheet 'waits' (alarm A): the rule's proposals, then the procedure's steps, then the way to sign (the signature part of the block: no heading 'Your decisions', no five written steps), each exactly once in the page",
          ok and once["blocks"] == 1 and once["heads"] == 0 and once["steps"] == 1 and once["written"] == 0 and once["forms"] == 1 and once["inside"] and once["section"], {"positions": idx, "once": once})
    open_sheet(page, "notices")
    nv = page.evaluate("() => {" + VIS + " const n = document.querySelector('#simdrawer #simpN'); return {vis: vis(n), text: norm(n && n.innerText)} }")
    check("sheet 'notices' (alarm A): today's content (the fixed text 'No notice is sent' and the draft or its empty state)",
          nv["vis"] and "No notice is sent" in nv["text"], nv)
    open_sheet(page, "ask")
    av = page.evaluate("() => {" + VIS + " return {q: vis(document.querySelector('#simdrawer #twk-q')), f: !!document.querySelector('#simdrawer #twk-f')} }")
    check("sheet 'ask' (alarm A): the question box is there", av["q"] and av["f"], av)
    open_sheet(page, "lot")
    lv = page.evaluate("() => {" + VIS + " return {grid: vis(document.querySelector('#simdrawer #simgrid'))} }")
    check("sheet 'lot' (alarm A): the lot follower (its grid) is in the sheet", lv["grid"], lv)
    page.close()


def mail_sheet(ctx):
    page, why = open_page(ctx, "run=%s&as_of=%s" % (ctx.run_mail, T0), SIZES[0], at=T0)
    if page is None:
        check("e-mail run: the sheet 'found' lists the waiting e-mail", False, why)
        return
    try:
        page.wait_for_function("() => !!document.getElementById('ly-tile-mail')", timeout=30000)
    except Exception:  # noqa: BLE001
        pass
    page.click("#ly-tile-mail")
    page.wait_for_timeout(1200)
    sh = page.evaluate(SHEET)
    text = page.evaluate(DTEXT)
    check("e-mail run: the tile opens the sheet 'found', and the waiting e-mail is listed there (its id or its subject)",
          sh["attr"] == "found" and ("MAIL-0001" in text or "Result for a slicer swab" in text), {"sheet": sh["attr"], "text": text[:400]})
    page.close()


# ----- the places for the Supervisor -----
SLOT_REG = "names => { window.__m = {}; names.forEach(n => { TWIN.slot(n, ctx => '<p class=\"t-slot\" data-slot=\"' + n + '\">SLOT-' + n + '</p>', " \
           "(name, el) => { window.__m[n] = (window.__m[n] || 0) + 1; window.__m[n + '_el'] = !!el && document.contains(el) }) }); TWIN.lib.redraw() }"
SLOT_INFO = "n => { const e = document.getElementById('ly-slot-' + n); return {there: !!e, text: e ? e.textContent.trim() : null, mounted: (window.__m || {})[n] || 0, " \
            "mounted_el: !!(window.__m || {})[n + '_el'], inside_drawer: !!e && !!e.closest('#simdrawer'), inside_waits_tile: !!e && !!e.closest('#ly-tile-waits')} }"


def slot_checks(ctx):
    page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (ctx.run_a, T0), SIZES[0], at=T0)
    labels = ("TWIN.slot is a function", "no word 'planned' with nothing registered", "status", "sup-head", "steps", "log", "docs", "planned", "empty slot")
    if page is None:
        for nme in labels:
            check("places for the Supervisor: %s" % nme, False, why)
        return
    wait_tiles(page)
    kinds = page.evaluate("() => typeof TWIN.slot")
    check("places for the Supervisor: TWIN.slot is a function", kinds == "function", kinds)
    planned = []
    for sh in ("found", "far", "waits", "notices", "ask", "lot"):
        open_sheet(page, sh)
        hit = page.evaluate("() => { for (const e of document.querySelectorAll('#ly-strip, #simdrawer, #ly-reader')) { const m = /.{0,50}\\bplanned\\b.{0,50}/i.exec((e.id === 'simdrawer' ? [...e.children].filter(c => c.id !== 'simpN') : [e]).map(c => c.innerText || '').join(' ')); if (m) return e.id + ': ' + m[0] } return null }")
        if hit:
            planned.append([sh, hit])
    close_sheet(page)
    check("places for the Supervisor: with nothing registered the word 'planned' is nowhere in the strip, the sheets or the reader (decision 11; the map's cards are not looked at)", not planned, planned)
    open_sheet(page, "waits")
    page.evaluate(SLOT_REG, ["status", "sup-head", "steps", "after-sign", "log", "docs", "planned", "mail", "check"])
    page.wait_for_timeout(1200)
    info = {n: page.evaluate(SLOT_INFO, n) for n in ("status", "sup-head", "steps", "log", "docs")}
    ok = info["status"]["there"] and "SLOT-status" in (info["status"]["text"] or "") and info["status"]["inside_waits_tile"] and info["status"]["mounted"] >= 1 and info["status"]["mounted_el"]
    check("places for the Supervisor: 'status' draws inside the tile 'Waits for you' and its mounted callback is called", ok, info["status"])
    i = info["sup-head"]
    before_props = page.evaluate(FOLLOWS, ["#ly-slot-sup-head", ".tw-proposal, #ly-kinds"])
    check("places for the Supervisor: 'sup-head' draws in the sheet 'waits', before the proposals (and before the block 'Your decisions', checked once the block is back, in the check after 'steps' is unregistered)",
          i["there"] and "SLOT-sup-head" in (i["text"] or "") and i["inside_drawer"] and before_props is True and i["mounted"] >= 1 and i["mounted_el"],
          {"info": i, "before_proposals": before_props})
    i = info["steps"]
    after_props = page.evaluate("() => { const e = document.getElementById('ly-slot-steps'), p = [...document.querySelectorAll('#simdrawer .tw-proposal, #simdrawer #ly-kinds')].pop();"
                                " return e && p ? !!(p.compareDocumentPosition(e) & Node.DOCUMENT_POSITION_FOLLOWING) : null }")
    blocks = page.evaluate("() => document.querySelectorAll('section.twd').length")
    forms = page.evaluate("() => document.querySelectorAll('#simdrawer .twd-sig, #simdrawer [data-twd-sig], #simdrawer form.twd-form').length")
    check("places for the Supervisor: 'steps' draws in the sheet 'waits' after the proposals, and with it registered today's block 'Your decisions' is not drawn (the contract: the block shows only while no script has registered 'steps')",
          i["there"] and "SLOT-steps" in (i["text"] or "") and i["inside_drawer"] and after_props is True and blocks == 0 and forms == 0 and i["mounted"] >= 1 and i["mounted_el"],
          {"info": i, "after_proposals": after_props, "blocks": blocks, "signature_forms": forms})
    page.evaluate("() => TWIN.slot('steps', null)")   # the place unregistered: today's block comes back
    page.wait_for_timeout(1000)
    open_sheet(page, "waits")
    back = page.evaluate("() => ({blocks: document.querySelectorAll('section.twd').length, forms: document.querySelectorAll('#simdrawer section.twd form.twd-form').length, "
                         "steps: !!document.getElementById('ly-slot-steps')})")
    foot = {}
    for n in ("log", "docs"):
        foot[n] = page.evaluate(FOLLOWS, ["section.twd", "#ly-slot-" + n])
    back["sup_head_before_block"] = page.evaluate(FOLLOWS, ["#ly-slot-sup-head", "section.twd"])
    check("places for the Supervisor: after 'steps' is unregistered today's block 'Your decisions' is back (once, with its signature form), and 'log' and 'docs' draw at the foot of the sheet 'waits', after that block",
          back["blocks"] == 1 and back["forms"] >= 1 and not back["steps"] and back["sup_head_before_block"] is True and all(info[n]["there"] and info[n]["inside_drawer"] and foot[n] is True and info[n]["mounted"] >= 1 and info[n]["mounted_el"] for n in ("log", "docs")),
          {"back": back, "info": {n: info[n] for n in ("log", "docs")}, "after_block": foot})
    open_sheet(page, "notices")
    page.wait_for_timeout(600)
    i = page.evaluate(SLOT_INFO, "planned")
    above = page.evaluate(FOLLOWS, ["#ly-slot-planned", "#s6draft, .simncard"])
    check("places for the Supervisor: 'planned' draws in the sheet 'notices', above the drafts", i["there"] and "SLOT-planned" in (i["text"] or "") and i["inside_drawer"] and above is not False and i["mounted"] >= 1,
          {"info": i, "above_drafts": above})
    page.evaluate("() => { TWIN.slot('docs', ctx => '', () => {}); TWIN.slot('planned', ctx => '', () => {}); TWIN.lib.redraw() }")
    page.wait_for_timeout(1000)
    open_sheet(page, "waits")
    emp = page.evaluate("() => { const e = document.getElementById('ly-slot-docs'); return {there: !!e, text: e ? e.textContent.trim() : '', kids: e ? e.children.length : 0} }")
    check("places for the Supervisor: a slot whose function answers '' draws nothing (its element is absent or empty)", (not emp["there"]) or (emp["text"] == "" and emp["kids"] == 0), emp)
    page.close()


def mail_slot(ctx):
    page, why = open_page(ctx, "run=%s&as_of=%s" % (ctx.run_mail, T0), SIZES[0], at=T0)
    if page is None:
        check("places for the Supervisor: 'mail' draws in the sheet 'found' and in the one-tile strip", False, why)
        return
    try:
        page.wait_for_function("() => !!document.getElementById('ly-tile-mail')", timeout=30000)
    except Exception:  # noqa: BLE001
        pass
    page.evaluate(SLOT_REG, ["mail"])
    page.wait_for_timeout(800)
    strip_text = page.evaluate("() => (document.getElementById('ly-strip') || {}).textContent || ''")
    page.click("#ly-tile-mail")
    page.wait_for_timeout(1200)
    page.evaluate("() => TWIN.lib.redraw()")
    page.wait_for_timeout(800)
    i = page.evaluate("() => { const e = document.querySelector('#simdrawer #ly-slot-mail'); return {there: !!e, text: e ? e.textContent.trim() : null, "
                      "mounted: (window.__m || {}).mail || 0, mounted_el: !!(window.__m || {}).mail_el, inside_drawer: !!e, ids_of_that_name: document.querySelectorAll('#ly-slot-mail').length} }")
    check("places for the Supervisor: 'mail' draws in the sheet 'found' (by the e-mails) and in the one-tile strip, and its mounted callback is called",
          "SLOT-mail" in strip_text and i["there"] and "SLOT-mail" in (i["text"] or "") and i["inside_drawer"] and i["mounted"] >= 1 and i["mounted_el"],
          {"strip_has_it": "SLOT-mail" in strip_text, "info": i})
    dups = page.evaluate(DUPS)
    check("places for the Supervisor: with 'mail' registered no id is twice in the page (the strip's place has its own id)", not dups, dups)
    page.close()


# ----- the address -----
def address_checks(ctx):
    e = expected_for(ctx, ctx.run_a, SAMPLE_A)
    lot = e["scope"]["affected"][0]
    qa = "run=%s&as_of=%s&view=customers" % (ctx.run_a, T0)
    cases = (("alarm A, panel=alarm", qa + "&panel=alarm", T0, "waits"),
             ("e-mail run, panel=alarm", "run=%s&as_of=%s&panel=alarm" % (ctx.run_mail, T0), T0, "found"),
             ("history, panel=alarm", "panel=alarm", None, "found"),
             ("alarm A, panel=notice", qa + "&panel=notice", T0, "notices"),
             ("alarm A, panel=ask", qa + "&panel=ask", T0, "ask"),
             ("alarm A, no panel", qa, T0, ""),
             ("alarm A, lot=%s" % lot, qa + "&lot=" + lot, T0, "lot"))
    for label, query, at, want in cases:
        page, why = open_page(ctx, query, SIZES[0], at=at)
        if page is None:
            check("address %s: opens the sheet '%s'" % (label, want), False, why)
            continue
        try:
            if want:
                page.wait_for_function("n => TWIN.ly && TWIN.ly.sheet === n", arg=want, timeout=15000)
        except Exception:  # noqa: BLE001
            pass
        page.wait_for_timeout(1000)
        sh = page.evaluate(SHEET)
        text = page.evaluate(DTEXT)
        ok = sh["api"] == want and ((sh["attr"] == want and sh["open"]) if want else (not sh["open"] and not sh["pressed"]))
        if want == "lot":
            ok = ok and lot in text
        check("address %s: %s" % (label, ("opens the sheet '%s'" % want) if want else "nothing is open"), ok,
              {"sheet": sh["attr"], "api": sh["api"], "open": sh["open"], "has_lot": lot in text if want == "lot" else None})
        page.close()
    page, why = open_page(ctx, qa + "&panel=assumptions", SIZES[0], at=T0)
    if page is None:
        check("address panel=assumptions: opens the assumptions as today", False, why)
        return
    page.wait_for_timeout(1500)
    got = page.evaluate(ASM)
    check("address panel=assumptions: opens the assumptions panel as today", got["on"] and bool(got["h"]), got)
    page.close()


# ----- the keyboard -----
def keyboard_checks(ctx):
    page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (ctx.run_a, T0), SIZES[0], at=T0)
    if page is None:
        for nme in ("Tab reaches the three tiles", "Space on a tile", "Enter on a tile", "Esc closes the card then the sheet"):
            check("keyboard: %s" % nme, False, why)
    else:
        wait_tiles(page)
        page.evaluate("() => { if (document.activeElement) document.activeElement.blur() }")
        seen = []
        for _ in range(70):
            page.keyboard.press("Tab")
            seen.append(page.evaluate("() => document.activeElement ? document.activeElement.id : ''"))
            if all(i in seen for i in TILE_IDS[:3]):
                break
        check("keyboard: Tab reaches the three tiles, in order", all(i in seen for i in TILE_IDS[:3]) and [i for i in seen if i in TILE_IDS[:3]] == list(TILE_IDS[:3]), [i for i in seen if i])

        def key_open(key, tile, name):
            close_sheet(page)
            page.focus("#" + tile)
            page.keyboard.press(key)
            try:
                page.wait_for_function("n => TWIN.ly.sheet === n", arg=name, timeout=4000)
            except Exception:  # noqa: BLE001
                pass
            page.wait_for_timeout(300)
            return page.evaluate(SHEET)
        got = attempt(lambda: key_open("Space", "ly-tile-far", "far"))
        check("keyboard: Space on the focused tile 'How far' opens its sheet (and does not play)", got.get("attr") == "far" and got.get("api") == "far"
              and page.evaluate("() => document.getElementById('simplay').textContent.trim()") == "Play", got)
        got = attempt(lambda: key_open("Enter", "ly-tile-waits", "waits"))
        check("keyboard: Enter on the focused tile 'Waits for you' opens its sheet", got.get("attr") == "waits" and got.get("api") == "waits", got)

        def esc_order():
            close_sheet(page)
            page.evaluate("() => { if (document.activeElement) document.activeElement.blur() }")
            pt = page.evaluate("() => { const m = __GEO.map, r = m.getCanvas().getBoundingClientRect(), x = window.__MI && __MI.px('lab'); "
                               "return x ? {x: x[0], y: x[1], inside: x[0] > r.left && x[0] < r.right && x[1] > r.top && x[1] < r.bottom} : null }")
            if not pt or not pt["inside"]:
                return {"error": "the lab badge is not on the screen", "point": pt}
            page.keyboard.press("Escape")   # a fresh start: no card
            page.mouse.move(pt["x"] - 30, pt["y"] - 30)
            page.mouse.move(pt["x"], pt["y"], steps=4)
            page.mouse.click(pt["x"], pt["y"])
            page.wait_for_timeout(700)
            card = "() => { const c = document.querySelector('.micard[data-mi]'); return !!c && c.style.visibility === 'visible' }"
            card_alone = page.evaluate(card)
            open_sheet(page, "far")
            st = {"card_alone": card_alone, "card_open": page.evaluate(card), "sheet": page.evaluate("() => TWIN.ly.sheet")}
            page.keyboard.press("Escape")
            page.wait_for_timeout(400)
            st1 = {"card_open": page.evaluate(card), "sheet": page.evaluate("() => TWIN.ly.sheet")}
            page.keyboard.press("Escape")
            page.wait_for_timeout(400)
            st2 = {"card_open": page.evaluate(card), "sheet": page.evaluate("() => TWIN.ly.sheet")}
            return {"start": st, "after_first_esc": st1, "after_second_esc": st2}
        got = attempt(esc_order)
        check("keyboard: with a map card and a sheet open, the first Esc closes the card and the second the sheet",
              "start" in got and got["start"]["card_alone"] and got["start"]["sheet"] == "far" and not got["after_first_esc"]["card_open"] and got["after_first_esc"]["sheet"] == "far"
              and got["after_second_esc"]["sheet"] == "", got)
        page.close()
    page, why = open_page(ctx, "", SIZES[0])
    if page is None:
        check("keyboard: Space right after a click on a view chip toggles Play", False, why)
        return

    def chip_space():
        page.click('#simstops button[data-v="farms"]')
        page.wait_for_timeout(400)
        page.keyboard.press("Space")
        try:
            page.wait_for_function("() => document.getElementById('simplay').textContent.trim() === 'Pause'", timeout=3000)
        except Exception:  # noqa: BLE001
            pass
        got = {"play": page.evaluate("() => document.getElementById('simplay').textContent.trim()"),
               "view": page.evaluate("() => { const b = document.querySelector('#simstops button.sel'); return b ? b.getAttribute('data-v') : null }")}
        page.keyboard.press("Space")
        page.wait_for_timeout(300)
        return got
    got = attempt(chip_space)
    check("keyboard: Space right after a click on a view chip toggles Play (history), the view stays", got.get("play") == "Pause" and got.get("view") == "farms", got)
    page.close()


# ----- the run of its own: two cases, a typed name, a signature -----
def agent_run_body(run, case_id, lots):
    return {"run": run, "as_of": T0, "agent_run": {
        "agent_run_id": "AR-ly2-1", "agent": "lot-scoping", "case_id": case_id, "status": "completed",
        "runner": "layout check (no model called)", "provider": "none", "model": "sample-model-layout",
        "system": "Sample system text for the layout check.", "prompt": "Sample prompt for the layout check.",
        "answer": "Sample answer for the layout check.", "input_tokens": 1000, "output_tokens": 50, "cost": None,
        "cost_note": "Sample cost note for the layout check.", "wall_started": "2026-11-16T10:00:00Z", "wall_seconds": 1.0,
        "tool_calls": [{"seq": 1, "tool": "twin_scope", "args": {"run": run, "as_of": T0, "trigger": SAMPLE_A}, "answer": "Sample answer for the layout check."}],
        "refused": [],
        "findings": [{"kind": "finding", "title": "Sample finding of the layout check", "text": "Invented text for the layout check.",
                      "lots": lots[:1], "evidence": [{"seq": 1, "record": "Sample evidence for the layout check"}], "proposed_change": None}]}}


def own_run(ctx):
    size = SIZES[0]
    run, intake = lab_run("ly2", SAMPLE_A)
    got_c = _page.post("intake", {"run": run, "as_of": T0, "email": LAB_EMAIL % SAMPLE_C})
    q = "run=%s&as_of=%s&view=customers" % (run, T0)
    page, why = open_page(ctx, q, size, at=T0)
    names = ("two cases: the strip names its case and says '1 more case open'", "agent line: 'check' draws under the agent's line", "typed name survives the clock's text pass",
             "typed name survives closing and re-opening the sheet", "signed: the tile 'Waits for you' says the signed step and the name",
             "signed: the model holds the signature of the decisions read", "signed: the signature is in the page once", "'after-sign' draws under the signature")
    if page is None or not (intake and intake["classification"] == "alarm" and got_c["classification"] == "alarm"):
        for nme in names:
            check("own run: %s" % nme, False, why or {"intake": intake and intake.get("classification"), "second": got_c.get("classification")})
        return
    wait_tiles(page)
    m = page.evaluate(MODEL)
    case_id = m.get("caseId")
    sample = (case_id or "/").split("/")[-1]
    more = page.evaluate(TILES)
    ftxt = (more["ly-tile-found"] or {}).get("text", "")
    check("own run: two cases open: the strip names its case (%s) and says '1 more case open'" % sample,
          m.get("moreCases") == 1 and more["more"] is not None and more["more"]["vis"] and "1 more case open" in more["more"]["text"] and sample in ftxt,
          {"model": {k: m.get(k) for k in ("state", "caseId", "moreCases")}, "more": more["more"], "found_tile": ftxt})
    lots = api("scope", run=run, as_of=T0, trigger=sample)
    all_lots = lots["affected"] + lots["uncertain"] + lots["suspect"]
    _page.post("agent-runs", agent_run_body(run, case_id, all_lots))
    page.close()
    page, why = open_page(ctx, q, size, at=T0)
    if page is None:
        for nme in names[1:5]:
            check("own run: %s" % nme, False, why)
    else:
        wait_tiles(page)
        page.evaluate("() => { window.__m = {}; TWIN.slot('check', ctx => '<i class=\"t-check\">CHECK-' + ctx.where + '</i>', (n, el) => { window.__m.check = (window.__m.check || 0) + 1 }); TWIN.lib.redraw() }")
        open_sheet(page, "found")
        page.wait_for_timeout(1200)
        c = page.evaluate("() => { const l = [...document.querySelectorAll('#simdrawer .ly-slot-check')]; return {n: l.length, runs: l.map(e => e.getAttribute('data-run')), "
                          "text: l.map(e => e.textContent.trim()), mounted: (window.__m || {}).check || 0, agents: document.querySelectorAll('#simdrawer .ly-agent').length} }")
        check("places for the Supervisor: 'check' draws in an element .ly-slot-check (with data-run) in the sheet 'found' under the agent's line, and mounted is called",
              c["n"] >= 1 and all(c["runs"]) and any("CHECK-line" in x for x in c["text"]) and c["mounted"] >= 1, c)
        open_sheet(page, "waits")
        typed = "Typed Name"

        def type_name():
            loc = page.locator('#simdrawer [data-twd-f="name"]').first
            loc.fill(typed)
            page.evaluate("() => { TWIN.lib.redraw(); TWIN.lib.redraw() }")
            page.wait_for_timeout(2000)
            return {"value": page.locator('#simdrawer [data-twd-f="name"]').first.input_value()}
        got = attempt(type_name)
        check("trap 2: a name typed in the signature's field is still there after the page builds again twice and 2 s", got.get("value") == typed, got)

        def reopen():
            close_sheet(page)
            open_sheet(page, "waits")
            return {"value": page.locator('#simdrawer [data-twd-f="name"]').first.input_value()}
        got = attempt(reopen)
        check("trap 2: the typed name is still there after the sheet is closed and opened again", got.get("value") == typed, got)
        page.close()
    # the signature
    cases = listify(api("cases", run=run, as_of=T0), "cases")
    snap = next((c_["snapshot_at"] for c_ in cases if c_["case_id"] == case_id), None)
    sign_err = None
    try:
        _page.post("actions", {"run": run, "as_of": T0, "request_id": "ly2-sign-1", "action": "sign_scope", "target": case_id, "step": "withdrawal",
                               "scope_version": snap, "name": "Check Person", "role": "QA manager"})
    except Exception as ex:  # noqa: BLE001
        sign_err = str(ex)[:300]
    page, why = open_page(ctx, q, size, at=T0)
    if page is None or sign_err:
        for nme in names[4:]:
            check("own run: %s" % nme, False, why or sign_err)
        return
    wait_tiles(page)
    page.wait_for_timeout(800)
    g = page.evaluate(TILES)
    wt = (g["ly-tile-waits"] or {}).get("text", "")
    decs = listify(api("decisions", run=run, as_of=T0), "decisions")
    sig = next((d for d in decs if d.get("action") == "sign_scope" and d.get("in_force")), None)
    check("signed: the tile 'Waits for you' says the scope is signed, with the step and the name (the decisions read)",
          bool(sig) and re.search(r"signed", wt, re.I) is not None and sig["name"] in wt and sig["step"].lower() in wt.lower(), {"tile": wt, "decision": sig and {k: sig.get(k) for k in ("step", "name")}})
    m = page.evaluate(MODEL)
    sb = (m.get("waits") or {}).get("signedBy") or {}
    check("signed: the model holds the signature in force of the decisions read (signed true, step and name)",
          bool(sig) and (m.get("waits") or {}).get("signed") is True and sb.get("name") == sig["name"] and str(sb.get("step")).lower() == str(sig["step"]).lower(), {"signedBy": sb, "line": (m.get("waits") or {}).get("signedLine")})
    open_sheet(page, "waits")
    once = page.evaluate("() => document.querySelectorAll('[data-twd-sig=\"ly2-sign-1\"]').length")
    check("signed: the signature appears once in the page (decision 10)", once == 1, once)
    page.evaluate(SLOT_REG, ["after-sign"])
    page.wait_for_timeout(1200)
    i = page.evaluate(SLOT_INFO, "after-sign")
    under = page.evaluate(FOLLOWS, ['.twd-sig[data-twd-sig="ly2-sign-1"]', "#ly-slot-after-sign"])
    check("places for the Supervisor: 'after-sign' draws in the sheet 'waits' under the signature, and mounted is called",
          i["there"] and "SLOT-after-sign" in (i["text"] or "") and i["inside_drawer"] and under is True and i["mounted"] >= 1 and i["mounted_el"], {"info": i, "under_signature": under})
    page.close()


def reader_checks(ctx):
    """The reader (plan: a panel over the map, left of the sheet, as high as the map, at most 720 px wide; Esc closes it before the sheet;
    the map behind it does not move). Three checks."""
    names = ("the reader opens over the map, left of the sheet, at most 720 px wide and as high as the map",
             "Esc closes the reader first and the sheet second", "the map's centre and zoom are the same before and after the reader")
    cam = "() => { const m = window.__GEO && __GEO.map; if (!m) return null; const c = m.getCenter(); return {lng: c.lng, lat: c.lat, zoom: m.getZoom()} }"
    page = None
    for attempt_no in range(3):   # the map's tiles come over the network: a load whose map is not up is tried again (as w1_check does)
        page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (ctx.run_a, T0), SIZES[0], at=T0)
        if page is None:
            continue
        try:
            page.wait_for_function("() => window.__GEO && __GEO.on && __GEO.map", timeout=30000)
        except Exception:  # noqa: BLE001
            pass
        wait_tiles(page)
        open_sheet(page, "far")
        before = page.evaluate(cam)
        page.evaluate("() => TWIN.lib.reader({title: 'Layout check reader', html: '<p>Reader text of the layout check.</p>'})")
        page.wait_for_timeout(700)
        after = page.evaluate(cam)
        if before and after:
            break
        page.close()
        page = None
    if page is None:
        for nme in names:
            check("reader: %s" % nme, False, why or "the map was not up in three loads")
        return
    g = page.evaluate("() => {" + VIS + " const r = q('#ly-reader'), d = q('#simdrawer'), s = q('#stage'); const a = r ? r.getBoundingClientRect() : null, b = d.getBoundingClientRect(), c = s.getBoundingClientRect();"
                      " return {vis: vis(r), title: norm((q('#ly-reader-title') || {}).textContent), rect: a && {l: a.left, t: a.top, r: a.right, b: a.bottom, w: a.width, h: a.height},"
                      " drawer_left: b.left, stage: {t: c.top, b: c.bottom, h: c.height}} }")
    r = g["rect"] or {}
    check("reader: the reader opens over the map, left of the sheet, at most 720 px wide and as high as the map (within 20 px)",
          bool(r) and g["vis"] and g["title"] == "Layout check reader" and r["w"] <= 721 and r["r"] <= g["drawer_left"] + 1
          and abs(r["h"] - g["stage"]["h"]) <= 20 and abs(r["t"] - g["stage"]["t"]) <= 20, g)
    same = bool(before and after) and abs(before["lng"] - after["lng"]) < 1e-6 and abs(before["lat"] - after["lat"]) < 1e-6 and abs(before["zoom"] - after["zoom"]) < 1e-6

    def esc():
        out = {}
        page.keyboard.press("Escape")
        page.wait_for_timeout(400)
        out["cam_after_reader_closed"] = page.evaluate(cam)
        out["after_first"] = page.evaluate("() => ({reader: !document.getElementById('ly-reader').hidden, sheet: TWIN.ly.sheet})")
        page.keyboard.press("Escape")
        page.wait_for_timeout(400)
        out["after_second"] = page.evaluate("() => ({reader: !document.getElementById('ly-reader').hidden, sheet: TWIN.ly.sheet})")
        return out
    got = attempt(esc)
    check("reader: Esc closes the reader first and the sheet second", "after_first" in got and got["after_first"] == {"reader": False, "sheet": "far"}
          and got["after_second"] == {"reader": False, "sheet": ""}, got)
    after2 = (got or {}).get("cam_after_reader_closed")
    check("reader: the map's centre and zoom are the same before the reader, while it is open and after the reader is closed (sheet still open: no camera move)",
          same and bool(after2) and abs(before["lng"] - after2["lng"]) < 1e-6 and abs(before["lat"] - after2["lat"]) < 1e-6 and abs(before["zoom"] - after2["zoom"]) < 1e-6,
          {"before": before, "open": after, "closed": after2})
    page.close()


def duplicate_ids(ctx):
    page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (ctx.run_a, T0), SIZES[0], at=T0)
    if page is None:
        check("no id twice in the page with a sheet open", False, why)
        return
    wait_tiles(page)
    for name in ("found", "far", "waits", "notices", "ask", "lot"):
        open_sheet(page, name)
        d = page.evaluate(DUPS)
        check("no id twice in the page with the sheet '%s' open" % name, not d, d)
    page.close()


def part_l2(ctx):
    ctx.seen = []
    ctx.cache = {}
    steps = [lambda: [first_screen(ctx, lab, run, smp, size) for lab, run, smp in (("alarm A", ctx.run_a, SAMPLE_A), ("alarm C", ctx.run_c, SAMPLE_C)) for size in SIZES],
             lambda: [no_strip(ctx, "history", "", size) for size in SIZES],
             lambda: [no_strip(ctx, "alarm A one hour before the alarm (14:00)", "run=%s&as_of=2026-11-03T14:00&view=customers" % ctx.run_a, size, at="2026-11-03T14:00") for size in SIZES],
             lambda: [mail_strip(ctx, size) for size in SIZES],
             lambda: [sheet_opening(ctx, size) for size in SIZES],
             lambda: sheet_contents(ctx), lambda: mail_sheet(ctx), lambda: slot_checks(ctx), lambda: mail_slot(ctx),
             lambda: address_checks(ctx), lambda: keyboard_checks(ctx), lambda: own_run(ctx), lambda: reader_checks(ctx), lambda: duplicate_ids(ctx)]
    for i, step in enumerate(steps):
        try:
            step()
        except Exception as ex:  # noqa: BLE001
            check("part l2, step %d ran without an error of the test itself" % (i + 1), False, str(ex)[:400])
    bad = errors(ctx)
    check("no console error and no page error while part l2 ran", not bad, bad[:5] or None)


# ---------- part l3: what the sheet says ----------
# Written from the plan (decisions 5, 6, 10, 11, the owner's three answers, the rows L5a to L7b, J2, T-L3) and contract.md.
NAME_L3, ROLE_L3 = "Check Person", "QA manager"
SENTENCE_409 = "Synthetic refusal for the layout check."
REFUSED_LOTS = ("L263073B", "L263075B")   # two lots still being packed: the server refuses their block (filed as #83)
NOTHING_SENT = "Nothing is sent to a customer or an authority by this approval."

KINDS_JS = "() => {" + VIS + """
  const out = [];
  document.querySelectorAll('#simdrawer #ly-kinds .ly-kind').forEach(k => {
    const n = k.querySelector('.ly-kind-n'), msg = k.querySelector('.ly-kind-msg'), ap = [...k.querySelectorAll('.ly-kind-approve')];
    const marks = [...k.querySelectorAll('.tw-mark')].map(m => norm(m.textContent) + ' ' + (m.title || '') + ' ' + (m.getAttribute('aria-label') || ''));
    out.push({kind: k.getAttribute('data-kind'), n: n ? parseInt(n.getAttribute('data-n') || (n.textContent || '').replace(/[^0-9]/g, ''), 10) : null, text: norm(k.textContent).slice(0, 200),
      mark: marks.some(m => /Proposed by rule/.test(m)) || /\\? Proposed by rule/.test(norm(k.textContent)), approve: ap.length, approve_off: ap.map(b => b.disabled),
      approve_why: ap.map(b => norm(b.title || '') + ' | ' + norm(b.getAttribute('aria-label') || '')), toggle: !!k.querySelector('.ly-kind-toggle'),
      ticks: [...k.querySelectorAll('input.ly-tick')].map(t => ({proposal: t.getAttribute('data-proposal'), target: t.getAttribute('data-target'), checked: t.checked})),
      msg: msg ? norm(msg.textContent) : '', inside_text: norm(k.textContent)}) });
  return out }"""

CUTSHEET = "() => {" + VIS + """
  const d = q('#simdrawer'), res = [];
  if (!d) return res;
  for (const e of d.querySelectorAll('*')) {
    if (e.closest('svg') || e.tagName === 'INPUT' || e.tagName === 'SELECT' || e.tagName === 'PRE') continue;
    const s = getComputedStyle(e), r = e.getBoundingClientRect();
    if (s.display === 'none' || s.visibility === 'hidden' || e.getClientRects().length === 0 || r.width <= 2 || e.clientWidth === 0) continue;
    if (/(auto|scroll)/.test(s.overflowX)) continue;
    if (e.scrollWidth > e.clientWidth + 1) res.push({id: e.id || null, cls: String(e.className).slice(0, 30), text: norm(e.textContent).slice(0, 40), scroll: e.scrollWidth, client: e.clientWidth});
  }
  return res.slice(0, 5) }"""


def props_of(run, at=T0):
    return [p for p in listify(api("proposals", run=run, as_of=at), "proposals") if not p.get("retired_at")]


def kinds_of(page):
    return page.evaluate(KINDS_JS)


def open_lists(page):
    """Open the list of every kind that has a toggle."""
    for k in page.locator("#simdrawer #ly-kinds .ly-kind-toggle").all():
        try:
            k.click(timeout=3000)
        except Exception:  # noqa: BLE001
            pass
    page.wait_for_timeout(400)


def wait_kinds(page):
    try:
        page.wait_for_function("() => document.querySelectorAll('#simdrawer #ly-kinds .ly-kind').length > 0", timeout=20000)
    except Exception:  # noqa: BLE001
        pass
    page.wait_for_timeout(300)


# ----- one line per kind, equal to the read -----
def kinds_checks(ctx, label, run):
    s = label
    page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (run, T0), SIZES[0], at=T0)
    names = ("lines", "approve count", "lists and ticks")
    if page is None:
        for nme in names:
            check("%s: kinds: %s" % (s, nme), False, why)
        return
    wait_tiles(page)
    open_sheet(page, "waits")
    wait_kinds(page)
    rows = props_of(run)
    by = Counter(p["action"] for p in rows)
    ks = kinds_of(page)
    shown = {k["kind"]: k["n"] for k in ks}
    check("%s: 'Waits for you' shows one line per kind of the proposals read (%d kinds), each with its count of rows, the mark ? Proposed by rule and exactly one Approve" % (s, len(by)),
          shown == dict(by) and len(ks) == len(by) and all(k["mark"] and k["approve"] == 1 for k in ks), {"page": shown, "api": dict(by), "lines": [(k["kind"], k["mark"], k["approve"]) for k in ks]})
    total = page.evaluate("() => document.querySelectorAll('#simdrawer .ly-kind-approve').length")
    check("%s: the number of Approve buttons in the sheet (%s) equals the number of kinds (%d), not one per proposal (%d)" % (s, total, len(by), len(rows)),
          total == len(by), {"approve": total, "kinds": len(by), "proposals": len(rows)})
    open_lists(page)
    ks = kinds_of(page)
    bad = {}
    for k in ks:
        want = {(p["proposal_id"], p["target"]) for p in rows if p["action"] == k["kind"]}
        got = {(t["proposal"], t["target"]) for t in k["ticks"]}
        multi = by[k["kind"]] > 1
        problem = []
        if multi and not k["toggle"]:
            problem.append("no toggle")
        if not multi and k["toggle"]:
            problem.append("a list for one target")
        if multi and (got != want or not all(t["checked"] for t in k["ticks"])):
            problem.append({"ticks": len(got), "rows": len(want), "unticked": sum(1 for t in k["ticks"] if not t["checked"])})
        if problem:
            bad[k["kind"]] = problem
    check("%s: a kind with several targets has a toggle, its list holds one tick per target of the read (proposal id and target), all ticked; a kind with one target has no list" % s,
          not bad and bool(ks), bad or None)
    page.close()


def unknown_kind(ctx):
    def add_rows(route):
        resp = route.fetch()
        data = resp.json()
        rows = data.get("data") if isinstance(data, dict) else data
        base = (rows or [{}])[0]
        extra = [{"proposal_id": "INV-%d" % i, "case_id": base.get("case_id"), "action": "invent-new-kind", "target": "X-%d" % i, "proposed_at": T0, "retired_at": None,
                  "reason": "Invented for the layout check."} for i in (1, 2)]
        if isinstance(data, dict):
            data["data"] = list(rows or []) + extra
        else:
            data = list(rows or []) + extra
        route.fulfill(response=resp, body=json.dumps(data))
    page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (ctx.run_a, T0), SIZES[0], at=T0, routes=[("**/api/proposals*", add_rows)])
    name = "a kind the page has never seen gets a line with a readable name, a list of two and an Approve"
    if page is None:
        check(name, False, why)
        return
    wait_tiles(page)
    open_sheet(page, "waits")
    wait_kinds(page)
    open_lists(page)
    k = next((x for x in kinds_of(page) if x["kind"] == "invent-new-kind"), None)
    check("%s (invented action invent-new-kind, two rows added to the answer)" % name,
          bool(k) and "invent-new-kind" not in k["text"] and re.search(r"invent new kind", k["text"], re.I) is not None and k["n"] == 2 and len(k["ticks"]) == 2 and k["approve"] == 1,
          k and {"text": k["text"], "n": k["n"], "approve": k["approve"], "ticks": len(k["ticks"])})
    page.close()


# ----- the approval box -----
def approval_box(ctx):
    names = ("the box shows the kind, the count, what it touches, the list and the sentence", "without a name or a role nothing is sent", "Cancel sends nothing",
             "the typed name survives the page building again")
    posts = []

    def guard(route):
        if route.request.method == "POST":
            posts.append(route.request.url)
            return route.abort()
        return route.continue_()
    page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (ctx.run_a, T0), SIZES[0], at=T0, routes=[("**/api/actions*", guard)])
    if page is None:
        for nme in names:
            check("approval box: %s" % nme, False, why)
        return
    wait_tiles(page)
    open_sheet(page, "waits")
    wait_kinds(page)
    rows = props_of(ctx.run_a)
    by = Counter(p["action"] for p in rows)
    kind = max(by, key=lambda k: (by[k], k))
    targets = [p["target"] for p in rows if p["action"] == kind]

    def press():
        page.locator('#simdrawer .ly-kind[data-kind="%s"] .ly-kind-approve' % kind).first.click()
        page.wait_for_function("() => { const b = document.getElementById('ly-approve'); return !!b && b.getBoundingClientRect().width > 2 && getComputedStyle(b).display !== 'none' }", timeout=5000)
        return page.evaluate("() => ({box: (document.getElementById('ly-approve').textContent || '').replace(/\\s+/g, ' '), what: (document.getElementById('ly-approve-what') || {}).textContent || ''})")
    got = attempt(press)
    box = got.get("box", "")
    missing = [t for t in targets if t not in box]
    check("approval box: Approve on the largest kind (%s, %d targets) opens #ly-approve with the kind, the count, the targets and exactly '%s'" % (kind, len(targets), NOTHING_SENT),
          "box" in got and kind.split("-")[0] in box.lower() and str(len(targets)) in got.get("what", "") + box and not missing and NOTHING_SENT in box,
          {"missing_targets": missing[:5], "has_sentence": NOTHING_SENT in box, "what": got.get("what"), "error": got.get("error")})
    page.click("#ly-approve-ok")
    page.wait_for_timeout(800)
    still = page.evaluate("() => { const b = document.getElementById('ly-approve'); return !!b && b.getBoundingClientRect().width > 2 && getComputedStyle(b).display !== 'none' }")
    check("approval box: Approve pressed without a name and a role sends nothing and the box stays", not posts and still, {"posts": len(posts), "box_open": still})
    page.click("#ly-approve-cancel")
    page.wait_for_timeout(500)
    gone = page.evaluate("() => { const b = document.getElementById('ly-approve'); return !b || b.getBoundingClientRect().width <= 2 || getComputedStyle(b).display === 'none' }")
    check("approval box: Cancel sends nothing and closes the box", not posts and gone, {"posts": len(posts), "closed": gone})

    def typed():
        press()
        page.fill("#ly-approve-name", "Typed Approve Name")
        page.evaluate("() => { TWIN.lib.redraw(); TWIN.lib.redraw() }")
        page.wait_for_timeout(2000)
        return {"value": page.input_value("#ly-approve-name"), "open": page.evaluate("() => { const b = document.getElementById('ly-approve'); return !!b && b.getBoundingClientRect().width > 2 }")}
    got = attempt(typed)
    check("approval box: a name typed in the box is still there, and the box still open, after the page builds again twice and 2 s", got.get("value") == "Typed Approve Name" and got.get("open"), got)
    page.close()


def approval_fit(ctx, size):
    page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (ctx.run_a, T0), size, at=T0, routes=[("**/api/actions*", lambda r: r.abort() if r.request.method == "POST" else r.continue_())])
    if page is None:
        check("approval box at %s: fits in the window" % tag_of(size), False, why)
        return
    wait_tiles(page)
    open_sheet(page, "waits")
    wait_kinds(page)

    def fit():
        page.locator("#simdrawer .ly-kind-approve").first.click()
        page.wait_for_timeout(600)
        return page.evaluate("() => {" + VIS + " const b = q('#ly-approve'); if (!b || !vis(b)) return {open: false}; const r = b.getBoundingClientRect(); "
                             "return {open: true, rect: [r.left, r.top, r.right, r.bottom], inwin: r.left >= -1 && r.top >= -1 && r.right <= innerWidth + 1 && r.bottom <= innerHeight + 1, "
                             "ok_vis: vis(q('#ly-approve-ok')), cancel_vis: vis(q('#ly-approve-cancel'))} }")
    got = attempt(fit)
    check("approval box at %s: fits in the window, its buttons seen" % tag_of(size), got.get("open") and got.get("inwin") and got.get("ok_vis") and got.get("cancel_vis"), got)
    page.close()


# ----- the approval loop: N calls for N ticked targets, one refusal, one network failure -----
def approve_flow(ctx, run, mode):
    rows = props_of(run)
    by = Counter(p["action"] for p in rows)
    kind = max(by, key=lambda k: (by[k], k))
    targets = [(p["proposal_id"], p["target"]) for p in rows if p["action"] == kind]
    n = len(targets)
    out = {"kind": kind, "n": n, "targets": targets, "posts": [], "error": None, "refused": None, "unticked": []}
    expect = {"plain": n - 2, "409": n - 2, "abort": 3}[mode]
    reqs, gets = [], []
    page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (run, T0), SIZES[0], at=T0)
    if page is None:
        out["error"] = why
        return out
    count = {"n": 0}

    def handler(route):
        r = route.request
        if r.method != "POST":
            return route.continue_()
        count["n"] += 1
        if mode == "409" and count["n"] == 3:
            try:
                out["refused"] = json.loads(r.post_data or "{}").get("target")
            except Exception:  # noqa: BLE001
                pass
            return route.fulfill(status=409, content_type="application/json", body=json.dumps({"error": SENTENCE_409}))
        if mode == "abort" and count["n"] == 3:
            return route.abort()
        return route.continue_()
    page.route("**/api/actions*", handler)

    def on_req(r):
        if "/api/actions" in r.url and r.method == "POST":
            try:
                body = json.loads(r.post_data or "{}")
            except Exception:  # noqa: BLE001
                body = {}
            reqs.append({"req": r, "start": time.monotonic(), "end": None, "body": body, "failed": False})
        elif "/api/proposals" in r.url and r.method == "GET":
            gets.append(time.monotonic())

    def on_done(r):
        for x in reqs:
            if x["req"] is r:
                x["end"] = time.monotonic()

    def on_fail(r):
        for x in reqs:
            if x["req"] is r:
                x["end"] = time.monotonic()
                x["failed"] = True
    page.on("request", on_req)
    page.on("requestfinished", on_done)
    page.on("requestfailed", on_fail)
    wait_tiles(page)
    open_sheet(page, "waits")
    wait_kinds(page)

    def drive():
        line = page.locator('#simdrawer .ly-kind[data-kind="%s"]' % kind)
        if line.locator(".ly-kind-toggle").count():
            line.locator(".ly-kind-toggle").first.click()
            page.wait_for_timeout(300)
        ticks = line.locator("input.ly-tick")
        total = ticks.count()
        if total:
            order = sorted(range(total), key=lambda i: 0 if ticks.nth(i).get_attribute("data-target") in REFUSED_LOTS else 1)
            for i in order[:2]:   # the two lots the server refuses are left out first; the first others if they are not in this kind
                el = ticks.nth(i)
                out["unticked"].append((el.get_attribute("data-proposal"), el.get_attribute("data-target")))
                el.uncheck()
        line.locator(".ly-kind-approve").first.click()
        page.fill("#ly-approve-name", NAME_L3)
        page.fill("#ly-approve-role", ROLE_L3)
        page.click("#ly-approve-ok")
        return {}
    got = attempt(drive)
    if "error" in got:
        out["error"] = got["error"]
    deadline = time.monotonic() + 180
    while len(reqs) < expect and time.monotonic() < deadline:
        page.wait_for_timeout(500)
    while any(x["end"] is None for x in reqs) and time.monotonic() < deadline:
        page.wait_for_timeout(300)
    # the page reads everything again after the last POST and only then redraws the line: wait for that read to end
    # (a fixed 4 s was too short on a busy machine: the line still showed the count of before)
    page.wait_for_timeout(1000)
    try:
        page.wait_for_function("() => window.TWIN && TWIN.ready && !TWIN.busy", timeout=120000)
    except Exception as e:
        out.setdefault("error", "the page was still reading 120 s after the approval: %s" % e)
    page.wait_for_timeout(3000)
    out["posts"] = [{"start": x["start"], "end": x["end"], "body": x["body"], "failed": x["failed"]} for x in reqs]
    last_end = max([x["end"] for x in reqs if x["end"]] or [0])
    first_start = min([x["start"] for x in reqs] or [0])
    out["gets_after"] = sum(1 for g in gets if g >= last_end - 0.05)
    out["gets_during"] = sum(1 for g in gets if first_start <= g < last_end - 0.05)
    line = next((k for k in kinds_of(page) if k["kind"] == kind), None)
    out["line"] = line and {"n": line["n"], "msg": line["msg"]}
    out["remaining"] = {(p["proposal_id"], p["target"]) for p in props_of(run) if p["action"] == kind}
    out["decided"] = [d for d in listify(api("decisions", run=run, as_of=T0), "decisions") if d.get("action") == kind]
    page.close()
    return out


def approval_loop_checks(ctx):
    r = approve_flow(ctx, ctx.w1, "plain")
    if r.get("error") and not r["posts"]:
        for nme in ("N-2 POSTs", "own proposal, name and role", "one after the other", "one read at the end", "the decisions and the two left"):
            check("approval of a kind with two targets unticked: %s" % nme, False, r.get("error"))
    else:
        n, posts = r["n"], r["posts"]
        ticked = set(r["targets"]) - set(r["unticked"])
        bodies = [p["body"] for p in posts]
        check("approval with two targets unticked (kind %s, %d targets): exactly %d POST /api/actions calls, one per ticked target" % (r["kind"], n, n - 2),
              len(posts) == n - 2 and len(posts) > 0, {"posts": len(posts), "error": r.get("error")})
        check("approval with two targets unticked: each call has its own proposal_id and target (the ticked ones), the same name and role, the run's clock",
              {(b.get("proposal_id"), b.get("target")) for b in bodies} == ticked and len(bodies) == n - 2
              and all(b.get("name") == NAME_L3 and b.get("role") == ROLE_L3 and b.get("as_of") == T0 and b.get("action") == r["kind"] for b in bodies),
              {"first": bodies[:1], "unticked": r["unticked"]})
        seq = all(posts[i]["end"] is not None and posts[i + 1]["start"] >= posts[i]["end"] - 0.02 for i in range(len(posts) - 1))
        check("approval: the calls go one after the other (no two in flight at once)", len(posts) > 1 and seq, [(round(p["start"], 2), p["end"] and round(p["end"], 2)) for p in posts[:6]])
        check("approval: the page reads the proposals once at the end, none while the loop runs", r["gets_during"] == 0 and r["gets_after"] == 1,
              {"during": r["gets_during"], "after": r["gets_after"]})
        new_ids = {d.get("proposal_id") for d in r["decided"]}
        check("approval: the decisions read holds %d new rows, the kind's line shows the two left, and they are still open proposals" % (n - 2),
              len(r["decided"]) == n - 2 and new_ids == {t[0] for t in ticked} and r["remaining"] == set(r["unticked"]) and (r.get("line") or {}).get("n") == 2,
              {"decided": len(r["decided"]), "remaining": len(r["remaining"]), "line": r.get("line")})
    r = approve_flow(ctx, ctx.w2, "409")
    if r.get("error") and not r["posts"]:
        for nme in ("the loop goes on", "the message", "the kind stays open"):
            check("one refusal among several: %s" % nme, False, r.get("error"))
    else:
        n, posts = r["n"], r["posts"]
        msg = (r.get("line") or {}).get("msg", "")
        m = re.search(r"(\d+)\s+of\s+(\d+)", msg)
        check("one refusal among several (HTTP 409 on the third call): the loop goes on, all %d ticked targets are tried" % (n - 2), len(posts) == n - 2, {"posts": len(posts), "error": r.get("error")})
        check("one refusal among several: the message under the kind's line says %d of %d recorded, names the target not recorded and gives the server's sentence" % (n - 3, n - 2),
              bool(m) and int(m.group(1)) == n - 3 and int(m.group(2)) == n - 2 and bool(r["refused"]) and r["refused"] in msg and SENTENCE_409 in msg, {"msg": msg, "refused": r["refused"]})
        check("one refusal among several: the kind stays open for the refused target and the two not ticked (line count 3, three proposals left in the read)",
              r["remaining"] == {t for t in r["targets"] if t[1] == r["refused"]} | set(r["unticked"]) and (r.get("line") or {}).get("n") == 3, {"remaining": sorted(r["remaining"])[:3], "line": r.get("line")})
    r = approve_flow(ctx, ctx.w3, "abort")
    if r.get("error") and not r["posts"]:
        for nme in ("the loop stops", "the message", "the targets after it are proposals"):
            check("a network failure among several calls: %s" % nme, False, r.get("error"))
    else:
        n, posts = r["n"], r["posts"]
        msg = (r.get("line") or {}).get("msg", "")
        check("a network failure on the third call: the loop stops there (three calls, no fourth)", len(posts) == 3 and posts[2]["failed"], {"posts": len(posts), "error": r.get("error")})
        check("a network failure: the message under the kind's line says the loop stopped (network, connection or stopped)", re.search(r"stop|network|connection|reach|interrupt", msg, re.I) is not None, {"msg": msg})
        check("a network failure: the targets after it are still proposals (%d left, the line shows them)" % (n - 2), len(r["remaining"]) == n - 2 and (r.get("line") or {}).get("n") == n - 2,
              {"remaining": len(r["remaining"]), "line": r.get("line")})


def look_back_after_advance(ctx):
    why = None
    try:
        _page.post("advance", {"run": ctx.w4, "as_of": "2026-11-03T16:00"})
    except Exception as ex:  # noqa: BLE001
        why = str(ex)[:200]
    page, why2 = (None, why) if why else open_page(ctx, "run=%s&as_of=%s&view=customers" % (ctx.w4, T0), SIZES[0], at=T0)
    if page is None:
        check("looking back in time: every Approve is off and says why", False, why or why2)
        return
    wait_tiles(page)
    open_sheet(page, "waits")
    wait_kinds(page)
    ks = kinds_of(page)
    cursor = page.evaluate("() => TWIN.cursor")
    ok = bool(ks) and all(k["approve_off"] and all(k["approve_off"]) for k in ks)
    banner = page.evaluate("() => (document.querySelector('#simdrawer #ly-s-waits') || document.getElementById('simdrawer')).innerText.replace(/\\s+/g, ' ')")
    why_ok = re.search(r"earlier hour", banner) is not None and re.search(r"run.s clock", banner) is not None
    check("looking back (run advanced to 16:00, page at %s): every Approve is disabled and the line says why" % T0, ok and why_ok,
          {"cursor": cursor, "off": [k["approve_off"] for k in ks][:3], "why": [k["approve_why"] for k in ks][:2]})
    page.close()


# ----- recorded decisions, the line of a decision -----
def decision_line(ctx):
    page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (ctx.run_a, T0), SIZES[0], at=T0)
    if page is None:
        check("decisionLine: a channel gives a second line 'through Teams'", False, why)
        check("decisionLine: without a channel no such line", False, why)
        return
    js = "d => { const e = document.createElement('div'); e.innerHTML = TWIN.lib.decisionLine(d); return (e.textContent || '').replace(/\\s+/g, ' ') }"
    base = {"action": "stop", "target": "LN-3", "name": "Alex Example", "role": "QA manager", "decided_at": T0, "request_id": "ly3-x", "proposal_id": None, "step": None,
            "scope_version": None, "in_force": None, "source_table": "mes_production_holds", "source_record_id": "x"}
    t1 = page.evaluate(js, dict(base, channel="teams", signed_in_as="Alex Example"))
    t2 = page.evaluate(js, base)
    check("TWIN.lib.decisionLine: with channel teams and signed_in_as it gives a second line with 'through Teams' and the name, and the person's mark",
          "through Teams" in t1 and t1.count("Alex Example") >= 2 and "Decided by a person" in t1, t1)
    check("TWIN.lib.decisionLine: without a channel there is no 'through Teams' line", "through Teams" not in t2 and "Alex Example" in t2, t2)
    page.close()


# ----- the wording by stage -----
def wording(ctx, label, run, sample):
    page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (run, T0), SIZES[0], at=T0)
    names = ("the tile", "the map's label of the dairy", "the slider's mark", "the bottom sentence", "the history line", "the list 'what has happened'", "the phrase")
    if page is None:
        for nme in names:
            check("wording by stage, %s: %s" % (label, nme), False, why)
        return
    wait_tiles(page)
    e = expected_for(ctx, run, sample)
    stage = stage_of(e["scope"]["trigger"] or {})
    skip = stage != "screen"   # the checks pass, named as skipped, when the record's stage is not "screen"
    pos = lambda t: re.search(r"\bpositive\b", t or "", re.I) is not None  # noqa: E731
    det = lambda t: re.search(r"\bdetected\b", t or "", re.I) is not None  # noqa: E731
    tile = page.evaluate("() => (document.getElementById('ly-tile-found') || {}).innerText || ''")
    label_txt = page.evaluate("() => { const e = document.querySelector('.geolb.geodairy'); return e ? e.innerText : null }")
    slider = page.evaluate("() => [...document.querySelectorAll('#simtl .mk')].map(e => (e.textContent || '') + ' ' + (e.title || '') + ' ' + (e.getAttribute('data-full') || '')).join(' | ')")
    bottom = page.evaluate("() => ({ct: (document.getElementById('ct') || {}).textContent || '', said: (document.getElementById('ly-said') || {}).textContent || ''})")
    open_sheet(page, "found")
    sheet = page.evaluate(DTEXT)
    head = page.evaluate("() => (document.getElementById('ly-found-head') || {}).innerText || ''")
    hist = page.evaluate("() => (document.getElementById('ly-history') || {}).innerText || ''")
    sk = {"stage": stage, "skipped": skip}
    check("wording by stage, %s: the tile says detected and never positive" % label, skip or (det(tile) and not pos(tile)), dict(sk, tile=tile))
    check("wording by stage, %s: the map's label of the dairy says detected and never positive" % label, skip or (label_txt is not None and det(label_txt) and not pos(label_txt)), dict(sk, label=label_txt))
    check("wording by stage, %s: the slider's mark never says positive" % label, skip or (bool(slider) and not pos(slider)), dict(sk, slider=slider[:200]))
    check("wording by stage, %s: the bottom sentence (the full one and the fitted one) says detected and never positive" % label,
          skip or (det(bottom["ct"]) and not pos(bottom["ct"]) and not pos(bottom["said"])), dict(sk, bottom=bottom))
    check("wording by stage, %s: the head of 'What was found' (where the result comes from) never says positive" % label, skip or (bool(head) and not pos(head)), dict(sk, head=head[:300]))
    check("wording by stage, %s: the list of what has happened never says positive" % label, skip or (bool(hist) and not pos(hist)), dict(sk, hist=hist[:300]))
    check("wording by stage, %s: 'first lab test, not confirmed yet' is in the tile or the sheet" % label, skip or ("first lab test, not confirmed yet" in (tile + " " + sheet).lower()), sk)
    page.close()


def wording_unflagged(ctx):
    page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (ctx.run_a, T0), SIZES[0], at=T0, flag=False)
    if page is None:
        check("with layout=0, today's bottom sentence still says positive (the wording edits are guarded)", False, why)
        return
    ct = page.evaluate("() => (document.getElementById('ct') || {}).textContent || ''")
    check("with layout=0, today's bottom sentence still says positive (the wording edits are guarded)", re.search(r"positive", ct, re.I) is not None, ct)
    page.close()


def history_words(ctx):
    page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (ctx.run_a, T0), SIZES[0], at=T0)
    if page is None:
        check("the history in words: innocua and drain, no bare line", False, why)
        check("the history in words: every finding of the alarms read is there", False, why)
        return
    wait_tiles(page)
    open_sheet(page, "found")
    hist = page.evaluate("() => (document.getElementById('ly-history') || {}).innerText || ''")
    bare = re.findall(r"finding\s*·\s*S-\d{2}-\d{4}\s*·\s*HALL-[AB]\b(?!\s*[,;:(—-])", hist)
    check("the history in words (alarm A): the earlier findings say 'innocua' and 'drain' from their records, and no line is the bare 'finding · S-26-… · HALL-A'",
          re.search(r"innocua", hist, re.I) is not None and re.search(r"drain", hist, re.I) is not None and not bare, {"bare": bare[:3], "hist": hist[:400]})
    alarms = api("alarms", run=ctx.run_a, as_of=T0)
    alarms = alarms if isinstance(alarms, list) else alarms.get("alarms", [])
    stamps = []
    for a in alarms:
        t = a.get("t_recorded") or ""
        if re.match(r"\d{4}-\d\d-\d\dT\d\d:\d\d", t):
            stamps.append("%d %s %s" % (int(t[8:10]), MON[int(t[5:7]) - 1], t[11:16]))
    missing = [x for x in stamps if x not in hist]
    check("the history in words (alarm A): each of the %d findings of the alarms read is listed with its time" % len(stamps), bool(stamps) and not missing, {"missing": missing, "alarms": len(alarms)})
    page.close()


# ----- the agents in one line each, and the reader -----
def agent_rec(run, case_id, agent, rid, texts, lots, refused=None):
    return {"run": run, "as_of": T0, "agent_run": {
        "agent_run_id": rid, "agent": agent, "case_id": case_id, "status": "completed", "runner": "layout check (no model called)", "provider": "none",
        "model": "sample-model-layout", "system": "Sample system text for the layout check.", "prompt": "Sample prompt for the layout check.",
        "answer": "Sample answer for the layout check.", "input_tokens": 1000, "output_tokens": 50, "cost": None, "cost_note": "Sample cost note for the layout check.",
        "wall_started": "2026-11-16T10:00:00Z", "wall_seconds": 1.0,
        "tool_calls": [{"seq": 1, "tool": "twin_scope", "args": {"run": run, "as_of": T0, "trigger": SAMPLE_A}, "answer": "Sample answer for the layout check."}],
        "refused": refused or [],
        "findings": [{"kind": "finding", "title": "Layout check finding %s-%d" % (agent, i + 1), "text": x, "lots": lots[:1],
                      "evidence": [{"seq": 1, "record": "Sample evidence for the layout check"}], "proposed_change": None} for i, x in enumerate(texts)]}}


def agents_checks(ctx):
    names = ("one line per agent", "the full findings are not in the sheet", "Read (Lot Scoping)", "Read (Root-Cause)", "today's page", "the place check", "Run live reachable", "Run live off")
    page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (ctx.w4, T0), SIZES[0], at=T0)
    if page is None:
        for nme in names:
            check("agents: %s" % nme, False, why)
        return
    wait_tiles(page)
    runs = api("agent-runs", run=ctx.w4, as_of=T0)
    runs = runs if isinstance(runs, list) else runs.get("agent_runs", runs.get("runs", []))
    by_agent = {}
    for r in runs:
        by_agent.setdefault(r["agent"], []).append(r)
    ftexts = {a: [f["text"] for r in rs for f in r.get("findings", [])] for a, rs in by_agent.items()}
    open_sheet(page, "found")
    page.wait_for_timeout(800)
    info = page.evaluate("() => {" + VIS + """ const o = {}; document.querySelectorAll('#simdrawer .ly-agent[data-agent]').forEach(e => { const a = e.getAttribute('data-agent');
      o[a] = {n: (o[a] ? o[a].n : 0) + 1, mark: /Proposed by an agent/.test(norm(e.textContent) + ' ' + [...e.querySelectorAll('.tw-mark')].map(m => (m.title || '') + (m.getAttribute('aria-label') || '')).join(' ')),
      read: e.querySelectorAll('.ly-agent-read').length}}); return o }""")
    check("agents (run with recorded runs of Lot Scoping and Root-Cause): 'What was found' shows exactly one line per agent, each with the mark ~ Proposed by an agent and a Read control",
          all(a in info and info[a]["n"] == 1 and info[a]["mark"] and info[a]["read"] >= 1 for a in ("lot-scoping", "root-cause")), info)
    sheet = page.evaluate(DTEXT)
    second = (ftexts.get("lot-scoping") or ["?", "?"])[1]
    check("agents: the full findings are not in the sheet (the second finding of Lot Scoping is not in its text)", bool(second) and second != "?" and second not in sheet, {"second": second})
    for agent in ("lot-scoping", "root-cause"):
        def read(agent=agent):
            page.evaluate("() => TWIN.lib.reader(null)")
            page.locator('#simdrawer .ly-agent[data-agent="%s"] .ly-agent-read' % agent).first.click()
            page.wait_for_function("() => { const r = document.getElementById('ly-reader'); return !!r && !r.hidden && r.getBoundingClientRect().width > 2 }", timeout=5000)
            return {"body": page.evaluate("() => (document.getElementById('ly-reader-body').textContent || '').replace(/\\s+/g, ' ')")}
        got = attempt(read)
        body = got.get("body", "")
        miss = [t for t in ftexts.get(agent, []) if re.sub(r"\s+", " ", t) not in body]
        check("agents: Read opens the reader, its body holds every finding of the %s run (%d, as the agent-runs read has them)" % (agent, len(ftexts.get(agent, []))),
              bool(ftexts.get(agent)) and not miss and "body" in got, {"missing": miss[:2], "error": got.get("error")})
    p2, why2 = open_page(ctx, "run=%s&as_of=%s&view=customers&panel=alarm" % (ctx.w4, T0), SIZES[0], at=T0, flag=False)
    if p2 is None:
        check("agents: today's page (layout=0) holds the same findings in its panel", False, why2)
    else:
        p2.wait_for_timeout(1500)
        txt = re.sub(r"\s+", " ", p2.evaluate("() => (document.getElementById('simdrawer') || {}).textContent || ''"))
        allt = [t for ts in ftexts.values() for t in ts]
        miss = [t for t in allt if re.sub(r"\s+", " ", t) not in txt]
        check("agents: today's page (layout=0) holds the same findings (%d) in its panel" % len(allt), bool(allt) and not miss, miss[:2])
        p2.close()
    page.evaluate("() => TWIN.slot('check', ctx => '<i class=\"t-check\">CHECK-' + ctx.where + '</i>', () => {})")
    page.evaluate("() => TWIN.lib.reader(null)")
    page.evaluate("() => TWIN.lib.redraw()")
    page.wait_for_timeout(1200)
    line_slot = page.evaluate("() => [...document.querySelectorAll('#simdrawer .ly-agent .ly-slot-check, #simdrawer .ly-slot-check')].map(e => e.textContent.trim())")

    def top_of_reader():
        page.locator('#simdrawer .ly-agent[data-agent="lot-scoping"] .ly-agent-read').first.click()
        page.wait_for_timeout(900)
        return page.evaluate("() => { const r = document.getElementById('ly-reader'), s = r && r.querySelector('.ly-slot-check'), t = r ? r.innerText : ''; "
                             "return {text: s ? s.textContent.trim() : null, at: s ? t.indexOf(s.textContent.trim()) : -1, first_finding: t.indexOf('Layout check finding')} }")
    got = attempt(top_of_reader)
    check("agents: the place 'check' draws under the agent's line (where line) and at the top of the reader, before the findings (where reader)",
          any("CHECK-line" in x for x in line_slot) and bool(got.get("text")) and "CHECK-reader" in got["text"] and 0 <= got["at"] < got["first_finding"], {"line": line_slot, "reader": got})
    in_reader = page.evaluate("() => [...document.querySelectorAll('#ly-reader [data-twa-run]')].map(b => b.getAttribute('data-twa-run'))")
    page.evaluate("() => TWIN.lib.reader(null)")
    attempt(lambda: page.locator('#simdrawer .ly-agent[data-agent="root-cause"] .ly-agent-read').first.click())
    page.wait_for_timeout(700)
    in_reader += page.evaluate("() => [...document.querySelectorAll('#ly-reader [data-twa-run]')].map(b => b.getAttribute('data-twa-run'))")
    page.evaluate("() => TWIN.lib.reader(null)")
    in_line = page.evaluate("() => [...document.querySelectorAll('#simdrawer [data-twa-run]')].map(b => b.getAttribute('data-twa-run'))")
    found = set(in_line) | set(in_reader)
    check("agents: the Run live / Run again live buttons of Lot Scoping and Root-Cause are reachable (in the line or in the reader)", {"lot-scoping", "root-cause"} <= found, {"in_line": in_line, "in_reader": in_reader})
    page.close()
    job = {"run": ctx.w4, "agent": "lot-scoping", "case_id": ctx.w4_case, "state": "running", "ok": None, "reason": None, "started_wall": "2026-11-16T10:00:00Z", "ended_wall": None, "seconds": 3}

    def jobs(route):
        if route.request.method == "POST":
            return route.fulfill(status=202, content_type="application/json", body=json.dumps({"job": job}))
        return route.fulfill(status=200, content_type="application/json", body=json.dumps({"job": job, "busy": True}))
    p3, why3 = open_page(ctx, "run=%s&as_of=%s&view=customers" % (ctx.w4, T0), SIZES[0], at=T0, routes=[("**/api/agent-jobs*", jobs)])
    if p3 is None:
        check("agents: while a mocked job runs the Run live buttons are disabled", False, why3)
        return
    try:
        p3.wait_for_function("() => { const n = document.getElementById('ly-clocknote'); return !!n && n.textContent.indexOf('the clock waits') >= 0 }", timeout=30000)
    except Exception:  # noqa: BLE001
        pass
    open_sheet(p3, "found")
    attempt(lambda: p3.locator('#simdrawer .ly-agent[data-agent="lot-scoping"] .ly-agent-read').first.click())
    p3.wait_for_timeout(800)
    btn = p3.evaluate("() => [...document.querySelectorAll('#simdrawer [data-twa-run], #ly-reader [data-twa-run]')].map(b => ({a: b.getAttribute('data-twa-run'), off: b.disabled}))")
    running = p3.evaluate("() => document.querySelectorAll('#simdrawer [data-twa-state=\"running\"], #ly-reader [data-twa-state=\"running\"]').length")
    check("agents: while a mocked job runs, every Run live button (line and reader) is disabled, and the running line shows", all(b["off"] for b in btn) and (bool(btn) or running > 0), {"buttons": btn, "running_lines": running})
    p3.close()


# ----- How far -----
def far_checks(ctx):
    names = ("bar", "customers as rows", "a row selects the customer", "lots behind Show the N lots", "reasons", "link to the milk", "Back to How far")
    page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (ctx.run_a, T0), SIZES[0], at=T0)
    if page is None:
        for nme in names:
            check("How far: %s" % nme, False, why)
        return
    wait_tiles(page)
    e = expected_for(ctx, ctx.run_a, SAMPLE_A)
    tot = e["notice"]["totals"]
    open_sheet(page, "far")
    page.wait_for_timeout(800)
    text = page.evaluate(DTEXT)
    bar = page.evaluate("() => { const b = document.querySelector('#simdrawer [role=img]'); return b ? b.children.length : null }")
    parts = (tot["packs_in_cold_store"], tot["packs_on_trucks"], tot["packs_at_customers"])
    miss = [n_(v) for v in parts if n_(v) not in text]
    check("How far: one bar in three parts, and the three figures equal the notice totals (in our store, on our trucks, at customers)", bar == sum(1 for v in parts if v > 0) and not miss,
          {"bar_parts": bar, "missing": miss, "totals": parts})
    sel = "#simdrawer [data-ly-cust]"
    rows = page.evaluate("s => [...document.querySelectorAll(s)].map(e => ({gln: e.getAttribute('data-s6c') || e.getAttribute('data-ly-cust'), text: (e.textContent || '').replace(/\\s+/g, ' ')}))", sel)
    cust = e["notice"]["customers"]
    wrong = [c.get("name") for c in cust if not any(n_(c["packs"]) in r["text"] for r in rows)]
    check("How far: the customers are rows, as many as the notice read (%d), each with its packs" % len(cust), len(rows) == len(cust) and not wrong, {"rows": len(rows), "customers": len(cust), "no_row_for": wrong[:3]})

    def click_row():
        r0 = page.locator(sel).first
        gln = r0.get_attribute("data-ly-cust")
        r0.click()
        page.wait_for_timeout(2500)
        picked = page.evaluate("() => { const c = document.querySelector('.micard[data-mi]'); const card = c && c.style.visibility === 'visible' ? c.getAttribute('data-mi') : null; "
                               "return card || (window.__GEO && __GEO.fol ? __GEO.fol.sel : null) }")
        place = next((c.get("place_id") for c in cust if c.get("customer_gln") == gln or c.get("place_id") == gln), None)
        return {"gln": gln, "sel": picked, "place": place}
    got = attempt(click_row)
    check("How far: a click on a customer row opens that customer's card on the map (its place is selected)", got.get("sel") is not None and got.get("sel") == got.get("place"), got)
    lots = e["lots"]
    pre = re.search(r"Show the %d lots" % len(lots), text)

    def show_lots():
        page.locator("#simdrawer").get_by_text("Show the %d lots" % len(lots), exact=True).first.click()
        page.wait_for_timeout(700)
        return {"text": page.evaluate(DTEXT)}
    got = attempt(show_lots)
    t2 = got.get("text", "")
    check("How far: the lots are behind 'Show the %d lots' (the scope's listed lots) and open on a click" % len(lots), bool(pre) and lots[0] in t2,
          {"label_found": bool(pre), "expected": len(lots), "error": got.get("error")})
    why_txt = ""
    groups = e["scope"].get("groups") or {}
    for lot in lots[:12]:
        g = groups.get(lot)
        w = g.get("why") if isinstance(g, dict) else None
        if w:
            why_txt = w if isinstance(w, str) else " ".join(map(str, w))
            break
    frag = re.sub(r"\s+", " ", why_txt)[:30]
    check("How far: the rule's reasons are shown (the start of a reason of scope.groups[lot].why is in the sheet)", bool(frag) and frag in re.sub(r"\s+", " ", t2), {"reason": frag})
    check("How far: a link to where the milk came from", re.search(r"milk came from|where the milk", t2, re.I) is not None, t2[:200])

    def back():
        page.locator("#simdrawer [data-twin-lot]:visible").first.click()
        page.wait_for_timeout(1200)
        mid = {"sheet": page.evaluate("() => TWIN.ly.sheet"), "back": re.search(r"Back to How far", page.evaluate(DTEXT)) is not None}
        page.locator("#ly-back button").first.click()
        page.wait_for_timeout(900)
        mid["after"] = page.evaluate("() => TWIN.ly.sheet")
        return mid
    got = attempt(back)
    check("How far: a lot followed from here shows 'Back to How far', which returns to the sheet", got.get("sheet") == "lot" and got.get("back") and got.get("after") == "far", got)
    page.close()


# ----- J2: Your decisions -----
def j2_unsigned(ctx):
    page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (ctx.w1, T0), SIZES[0], at=T0)
    if page is None:
        check("Your decisions: the figure of packs at customers", False, why)
        check("Your decisions: the sentence on the agents says 'in What was found'", False, why)
        return
    wait_tiles(page)
    e = read_expected(ctx.w1, SAMPLE_A)
    tot = e["notice"]["totals"]
    open_sheet(page, "waits")
    text = page.evaluate("() => ((document.getElementById('simdrawer') || {}).textContent || '').replace(/\\s+/g, ' ')")
    m = re.search(r"At this hour ([\d,]+) of ([\d,]+) packs are already at customers\.", text)
    check("Your decisions: 'At this hour N of M packs are already at customers.' with N and M as the notice read (%s of %s)" % (n_(tot["packs_at_customers"]), n_(tot["packs_made"])),
          bool(m) and int(m.group(1).replace(",", "")) == tot["packs_at_customers"] and int(m.group(2).replace(",", "")) == tot["packs_made"], m and m.group(0))

    def goto():
        t = page.evaluate("() => (document.querySelector('#simdrawer section.twd [data-twd-part=\"3\"]') || {}).textContent || ''")
        page.locator("#simdrawer [data-twd-goto]").first.click()
        page.wait_for_timeout(900)
        return {"text": re.sub(r"\s+", " ", t), "sheet": page.evaluate("() => TWIN.ly.sheet")}
    got = attempt(goto)
    check("Your decisions: the sentence on the agents says 'in What was found' (not 'in the block above') and its link opens that sheet",
          "in What was found" in got.get("text", "") and "block above" not in got.get("text", "") and got.get("sheet") == "found", got)
    page.close()


def j2_signed(ctx):
    cases = listify(api("cases", run=ctx.w1, as_of=T0), "cases")
    case_id = (cases or [{}])[0].get("case_id")
    snap = (cases or [{}])[0].get("snapshot_at")
    err = None
    try:
        _page.post("actions", {"run": ctx.w1, "as_of": T0, "request_id": "ly3-sign-1", "action": "sign_scope", "target": case_id, "step": "withdrawal", "scope_version": snap,
                               "name": NAME_L3, "role": ROLE_L3})
    except Exception as ex:  # noqa: BLE001
        err = str(ex)[:200]
    page, why = (None, err) if err else open_page(ctx, "run=%s&as_of=%s&view=customers" % (ctx.w1, T0), SIZES[0], at=T0)
    if page is None:
        check("Your decisions: the signature's line carries the mark, the step and the name", False, why)
        check("recorded decisions show with the mark, the name, the role and the time", False, why)
        return
    wait_tiles(page)
    open_sheet(page, "waits")
    sig = page.evaluate("() => { const s = document.querySelector('#simdrawer .twd-sig'); return s ? (s.textContent || '').replace(/\\s+/g, ' ') : null }")
    check("Your decisions: the signature's line carries the mark ! Decided by a person, the step and the name", bool(sig) and "Decided by a person" in sig and re.search(r"withdrawal", sig, re.I) is not None and NAME_L3 in sig, sig)
    dec = page.evaluate("() => [...document.querySelectorAll('#simdrawer .ly-decision')].map(e => (e.textContent || '').replace(/\\s+/g, ' '))")
    want = ctx.w1_decided
    try:
        page.locator("#simdrawer .ly-decision", has_text=re.compile(r"\b%d\b" % want)).first.click(timeout=3000)
        page.wait_for_timeout(500)
    except Exception:  # noqa: BLE001
        pass
    dec = page.evaluate("() => [...document.querySelectorAll('#simdrawer .ly-decision')].map(e => (e.textContent || '').replace(/\\s+/g, ' '))")
    grouped = [d for d in dec if re.search(r"\b%d\b" % want, d)]
    group_text = page.evaluate("w => { const g = [...document.querySelectorAll('#simdrawer .ly-decgroup')].find(e => e.textContent.indexOf(w) >= 0); return g ? (g.textContent || '').replace(/" + chr(92) + "s+/g, ' ') : '' }", "Block %d lots" % want)
    check("recorded decisions (.ly-decision) are grouped by action, person, role and time: one line says %d (the rows recorded), with the name, the role, the time and the targets behind it" % want,
          bool(grouped) and all(NAME_L3 in d and ROLE_L3 in d and re.search(r"\d{1,2} [A-Z][a-z]{2} \d\d:\d\d", d) for d in grouped) and all(t in group_text for t in ctx.w1_targets[:3]) and re.search("Show the %d lots" % want, group_text) is not None,
          {"n": len(dec), "lines": [d[:160] for d in dec[:3]]})
    page.close()


def scroll_and_cut(ctx):
    page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (ctx.run_a, T0), SIZES[0], at=T0)
    if page is None:
        check("the sheet 'Waits for you' is at most 3 screens long at 900 px", False, why)
        return
    wait_tiles(page)
    open_sheet(page, "waits")
    wait_kinds(page)
    m = page.evaluate("() => { const d = document.getElementById('simdrawer'); return {scroll: d.scrollHeight, client: d.clientHeight, screens: Math.round(d.scrollHeight / d.clientHeight * 100) / 100, window: innerHeight} }")
    check("the sheet 'Waits for you' on alarm A, before any list is opened, is at most 3 screens long at 900 px high (today's tab: 12): measured %s screens" % m["screens"], m["screens"] <= 3.05, m)
    page.close()


def cut_checks(ctx, size):
    page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (ctx.run_a, T0), size, at=T0)
    for name in ("found", "far", "waits"):
        if page is None:
            check("no text is cut in the sheet '%s' at %s" % (name, tag_of(size)), False, why)
            continue
        wait_tiles(page)
        open_sheet(page, name)
        if name == "waits":
            wait_kinds(page)
        cut = page.evaluate(CUTSHEET)
        check("no text is cut in the sheet '%s' at %s" % (name, tag_of(size)), not cut, cut)
    if page is not None:
        page.close()


def dup_ids_l3(ctx):
    page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (ctx.run_a, T0), SIZES[0], at=T0)
    if page is None:
        for nme in ("found", "far", "waits", "notices", "ask", "lot", "the reader"):
            check("no id twice in the page with %s open" % nme, False, why)
        return
    wait_tiles(page)
    for name in ("found", "far", "waits", "notices", "ask", "lot"):
        open_sheet(page, name)
        if name == "waits":
            wait_kinds(page)
            open_lists(page)
        d = page.evaluate(DUPS)
        check("no id twice in the page with the sheet '%s' open%s" % (name, " and its lists" if name == "waits" else ""), not d, d)
    open_sheet(page, "found")
    page.evaluate("() => TWIN.lib.reader({title: 'Layout check reader', html: '<p>text</p>'})")
    page.wait_for_timeout(500)
    d = page.evaluate(DUPS)
    check("no id twice in the page with the reader open", not d, d)
    page.close()


def l3_pictures(ctx):
    """Pictures and lengths, no check: the three sheets on alarm A and C at both sizes, the approval box and the reader (tests/_out/layout/shots-l3)."""
    for label, run in (("A", ctx.run_a), ("C", ctx.run_c)):
        for size in SIZES:
            page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (run, T0), size, at=T0)
            if page is None:
                print("MEASURE alarm %s %s: page did not come up: %s" % (label, tag_of(size), why), flush=True)
                continue
            wait_tiles(page)
            for name in ("found", "far", "waits"):
                open_sheet(page, name)
                if name == "waits":
                    wait_kinds(page)
                m = page.evaluate("() => { const d = document.getElementById('simdrawer'); return Math.round(d.scrollHeight / d.clientHeight * 100) / 100 }")
                print("MEASURE alarm %s at %s: the sheet '%s' is %s screens long" % (label, tag_of(size), name, m), flush=True)
                shot(page, "sheet-%s-%s-%s.png" % (name, label, tag_of(size)), "l3")
            if label == "A" and size == SIZES[0]:
                open_sheet(page, "waits")
                page.locator("#simdrawer .ly-kind-approve").first.click()
                page.wait_for_timeout(700)
                shot(page, "approve-box-A-%s.png" % tag_of(size), "l3")
                page.keyboard.press("Escape")
                open_sheet(page, "found")
                page.evaluate("() => { const a = document.querySelector('#simdrawer .ly-agent-read'); if (a) a.click() }")
                page.wait_for_timeout(700)
                shot(page, "reader-A-%s.png" % tag_of(size), "l3")
            page.close()


def part_l3(ctx):
    ctx.seen = []
    ctx.cache = {}
    try:
        ctx.w1, _ = lab_run("ly3-w1", SAMPLE_A)
        ctx.w2, _ = lab_run("ly3-w2", SAMPLE_A)
        ctx.w3, _ = lab_run("ly3-w3", SAMPLE_A)
        ctx.w4, _ = lab_run("ly3-w4", SAMPLE_A)
        ctx.w4_case = (listify(api("cases", run=ctx.w4, as_of=T0), "cases") or [{}])[0].get("case_id")
        lots = api("scope", run=ctx.w4, as_of=T0, trigger=SAMPLE_A)["affected"]
        _page.post("agent-runs", agent_rec(ctx.w4, ctx.w4_case, "lot-scoping", "AR-ly3-ls",
                                           ["Invented finding one of the layout check (lot scoping).", "Invented finding two of the layout check (lot scoping).",
                                            "Invented finding three of the layout check (lot scoping)."], lots,
                                           refused=[{"evidence": {"record": "LN-5 \u2014 no events returned for the window", "seq": 12, "tool": "twin_events"},
                                                     "finding": "SL-3 is still running", "reason": "evidence seq 12: ['LN-5'] not in that tool answer"}]))
        _page.post("agent-runs", agent_rec(ctx.w4, ctx.w4_case, "root-cause", "AR-ly3-rc",
                                           ["Invented finding one of the layout check (root cause).", "Invented finding two of the layout check (root cause)."], lots))
        mine = Counter(p["action"] for p in props_of(ctx.w1))
        ctx.w1_decided = max(mine.values()) - 2
        big = max(mine, key=lambda k: (mine[k], k))
        ctx.w1_targets = [p["target"] for p in props_of(ctx.w1) if p["action"] == big and p["target"] not in REFUSED_LOTS]
    except Exception as ex:  # noqa: BLE001
        check("part l3: the runs of its own could be made", False, str(ex)[:300])
        return
    steps = [lambda: kinds_checks(ctx, "alarm A", ctx.run_a), lambda: kinds_checks(ctx, "alarm C", ctx.run_c), lambda: unknown_kind(ctx), lambda: approval_box(ctx),
             lambda: [approval_fit(ctx, size) for size in SIZES], lambda: j2_unsigned(ctx), lambda: approval_loop_checks(ctx), lambda: j2_signed(ctx),
             lambda: agents_checks(ctx), lambda: look_back_after_advance(ctx), lambda: decision_line(ctx),
             lambda: wording(ctx, "alarm A", ctx.run_a, SAMPLE_A), lambda: wording(ctx, "alarm C", ctx.run_c, SAMPLE_C), lambda: wording_unflagged(ctx),
             lambda: history_words(ctx), lambda: far_checks(ctx), lambda: scroll_and_cut(ctx), lambda: [cut_checks(ctx, size) for size in SIZES], lambda: dup_ids_l3(ctx), lambda: l3_pictures(ctx)]
    for i, step in enumerate(steps):
        try:
            step()
        except Exception as ex:  # noqa: BLE001
            check("part l3, step %d ran without an error of the test itself" % (i + 1), False, str(ex)[:400])
    bad = errors(ctx)
    check("no console error and no page error while part l3 ran", not bad, bad[:5] or None)


# ---------- part l4: the map ----------
# Written from the plan (decisions 3, 7, 8; the rows L8a to L9 and T-L4; "The checks"), REVIEW findings 7 to 9, and contract.md.
from urllib.parse import parse_qsl, urlparse

KEY_PHRASE = r"packs[^.]*scope[^.]*customer|scope[^.]*packs[^.]*customer|red badge[^.]*packs|packs[^.]*red badge"
LAB_NAMES = ("Contract laboratory, Vejen", "Port of Esbjerg", "Padborg border", "Øresund bridge", "Port of Aarhus")

BADGES = "() => {" + VIS + """
  const rect = e => { if (!e) return null; let r = e.getBoundingClientRect(); if (r.width < 2 && e.firstElementChild) r = e.firstElementChild.getBoundingClientRect(); return {l: r.left, t: r.top, r: r.right, b: r.bottom, w: r.width, h: r.height} };
  const shown = e => { const s = getComputedStyle(e); return s.display !== 'none' && s.visibility !== 'hidden' && +s.opacity > 0.05 && !e.classList.contains('geooff') && !e.classList.contains('w1off') };
  const bs = [...document.querySelectorAll('.ly-badge')].filter(shown).map(e => ({packs: e.getAttribute('data-ly-packs'), id: e.getAttribute('data-ly-id'), text: norm(e.innerText), rect: rect(e.querySelector('.ly-fig') || e)}));
  const d = q('#simdrawer'), dr = d && vis(d) ? rect(d) : null;
  const strip = q('#ly-strip'), more = q('#w1more');
  const red = [...document.querySelectorAll('.geolb .geoal.on')].filter(e => /packs/.test(e.textContent)).length;
  return {badges: bs, top: rect(q('#simctl')), strip: strip && vis(strip) ? rect(strip) : null, bar: rect(q('#bar')), drawer: dr, w1more_visible: !!more && vis(more), red_lines: red,
    chip: (() => { const c = q('#simrclock'); return c && vis(c) ? rect(c) : null })()} }"""

CARDS = "() => { const c = [...document.querySelectorAll('.micard[data-mi]')].filter(e => e.style.visibility === 'visible'); " \
        "return c.map(e => { const r = e.getBoundingClientRect(); return {id: e.getAttribute('data-mi'), text: (e.innerText || '').replace(/\\s+/g, ' '), rect: {l: r.left, t: r.top, r: r.right, b: r.bottom}} }) }"
KEYVIS = "() => {" + VIS + " const k = q('#geokey'), b = q('#ly-keyb'); const r = k ? k.getBoundingClientRect() : null; return {key: vis(k), button: vis(b), text: k ? (k.innerText || '') : '', " \
         "rect: r && {l: r.left, t: r.top, r: r.right, b: r.bottom}} }"


def hit(a, b):
    return bool(a) and bool(b) and a["l"] < b["r"] - 0.5 and a["r"] > b["l"] + 0.5 and a["t"] < b["b"] - 0.5 and a["b"] > b["t"] + 0.5


def read_badges(page):
    return page.evaluate(BADGES)


def customers_of(ctx, run, sample):
    return [c for c in expected_for(ctx, run, sample)["notice"]["customers"] if c.get("packs", 0) > 0]


def badge_checks(ctx, label, run, sample, size):
    s = "%s at %s" % (label, tag_of(size))
    page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (run, T0), size, at=T0)
    if page is None:
        check("%s: the map shows one red badge per customer" % s, False, why)
        return
    try:
        page.wait_for_function("() => window.__GEO && __GEO.on", timeout=40000)
    except Exception:  # noqa: BLE001
        pass
    wait_tiles(page)
    page.wait_for_timeout(2500)
    g = read_badges(page)
    cust = customers_of(ctx, run, sample)
    want = sorted(c["packs"] for c in cust)
    got = sorted(int(b["packs"]) for b in g["badges"] if b["packs"] and b["packs"].isdigit())
    check("%s: as many red badges as customers of the notice read (%d), each data-ly-packs equal to that customer's packs" % (s, len(cust)), got == want and len(g["badges"]) == len(cust), {"badges": got, "api": want})
    nofig = [b["packs"] for b in g["badges"] if n_(int(b["packs"] or 0)) not in b["text"] and str(b["packs"]) not in b["text"]]
    check("%s: each badge shows its figure (the packs sent)" % s, bool(g["badges"]) and not nofig, {"not_shown": nofig[:3], "first": g["badges"][:1]})
    rects = [b["rect"] for b in g["badges"]]
    pairs = [(i, j) for i in range(len(rects)) for j in range(i + 1, len(rects)) if hit(rects[i], rects[j])]
    check("%s: no two badges overlap (no sheet open)" % s, bool(rects) and not pairs, [(g["badges"][i]["packs"], g["badges"][j]["packs"]) for i, j in pairs])
    other = [(b["packs"], k) for b in g["badges"] for k in ("top", "strip", "bar") if hit(b["rect"], g[k])]
    check("%s: no badge lies under the top row, the strip or the bottom line" % s, bool(rects) and not other, other)
    check("%s: today's list 'No room on the map for the card of' (#w1more) is not seen" % s, not g["w1more_visible"], g["w1more_visible"])
    check("%s: each customer's red line is still in the page (%d lines with packs, as s6_check reads them)" % (s, len(cust)), g["red_lines"] == len(cust), {"lines": g["red_lines"], "customers": len(cust)})
    if label == "alarm A":
        for sheet in ("found", "far", "waits"):
            open_sheet(page, sheet)
            page.wait_for_timeout(1200)
            g2 = read_badges(page)
            r2 = [b["rect"] for b in g2["badges"]]
            p2 = [(g2["badges"][i]["packs"], g2["badges"][j]["packs"]) for i in range(len(r2)) for j in range(i + 1, len(r2)) if hit(r2[i], r2[j])]
            under = [b["packs"] for b in g2["badges"] if hit(b["rect"], g2["drawer"]) or any(hit(b["rect"], g2[k]) for k in ("top", "strip", "bar"))]
            check("%s: with the sheet '%s' open no two badges overlap and none lies under the sheet, the strip, the top row or the bottom line" % (s, sheet),
                  bool(r2) and not p2 and not under and g2["drawer"] is not None, {"overlaps": p2, "under": under})
        close_sheet(page)
    shot(page, "%s-%s.png" % (label.replace(" ", "-"), tag_of(size)), "l4")
    page.close()


# ----- the cards -----
def click_center(page, rect):
    page.mouse.move(rect["l"] + rect["w"] / 2 - 20, rect["t"] + rect["h"] / 2 - 20)
    page.mouse.click(rect["l"] + rect["w"] / 2, rect["t"] + rect["h"] / 2)


def card_checks(ctx, size):
    s = "alarm A at %s" % tag_of(size)
    page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (ctx.run_a, T0), size, at=T0)
    names = ("every customer's card opens with its figures, one at a time", "the open card lies over no other badge and none of the strip, top row, bottom line", "Esc closes the card")
    if page is None:
        for nme in names:
            check("%s: %s" % (s, nme), False, why)
        return
    try:
        page.wait_for_function("() => window.__GEO && __GEO.on", timeout=40000)
    except Exception:  # noqa: BLE001
        pass
    wait_tiles(page)
    page.wait_for_timeout(2500)
    g = read_badges(page)
    cust_all = customers_of(ctx, ctx.run_a, SAMPLE_A)
    by_id = {c.get("place_id"): c for c in cust_all}
    by_packs = {c["packs"]: c for c in cust_all}
    problems, overlaps, cannot = [], [], []
    ids = [b.get("id") for b in g["badges"]]
    for bid in ids:
        page.keyboard.press("Escape")
        page.wait_for_timeout(500)
        g = read_badges(page)
        b = next((x for x in g["badges"] if x.get("id") == bid), None)
        if b is None:
            problems.append({"badge": bid, "error": "badge not on the map before its click"})
            continue
        c = by_id.get(bid) or by_packs.get(int(b["packs"] or 0))
        try:
            page.locator('.ly-badge[data-ly-id="%s"] .ly-fig' % bid).first.click(timeout=5000)
        except Exception:  # noqa: BLE001
            click_center(page, b["rect"])
        page.wait_for_timeout(1500)
        g = read_badges(page)
        cards = page.evaluate(CARDS)
        name = (c or {}).get("name", "?")
        if len(cards) != 1:
            problems.append({"badge": b["packs"], "cards_open": len(cards)})
            cannot.append(name)
            continue
        t = cards[0]["text"]
        okf = bool(c) and name in t and n_(c["packs"]) in t and re.search(r"%d deliver" % c["deliveries"], t) is not None and re.search(r"%d pallet" % c["pallets"], t) is not None
        if not okf:
            problems.append({"badge": b["packs"], "name": name, "card": t[:160]})
        bad = [o["packs"] for o in g["badges"] if o.get("id") != bid and hit(cards[0]["rect"], o["rect"])]
        bad += [k for k in ("top", "strip", "bar") if hit(cards[0]["rect"], g[k])]
        if bad:
            overlaps.append({"customer": name, "covers": bad})
    check("%s: a click on each of the %d badges opens that customer's card (name, packs, deliveries and pallets as the notice read), exactly one card open each time" % (s, len(g["badges"])),
          len(g["badges"]) == len(cust_all) and not problems, {"problems": problems[:4], "cannot_be_opened": cannot})
    check("%s: each open card lies over no other badge and none of the strip, the top row, the bottom line" % s, not overlaps and len(g["badges"]) > 0, overlaps[:4])
    page.keyboard.press("Escape")
    page.wait_for_timeout(400)
    left = len(page.evaluate(CARDS))
    check("%s: Esc closes the open card" % s, left == 0, {"cards_open": left})
    page.close()


# ----- the dairy, the laboratory and the ways out -----
def dairy_and_icons(ctx):
    for label, run, sample in (("alarm A", ctx.run_a, SAMPLE_A), ("alarm C", ctx.run_c, SAMPLE_C)):
        page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (run, T0), SIZES[0], at=T0)
        if page is None:
            check("%s: the dairy carries one short line with the finding, in the stage's words" % label, False, why)
            continue
        try:
            page.wait_for_function("() => window.__GEO && __GEO.on", timeout=40000)
        except Exception:  # noqa: BLE001
            pass
        wait_tiles(page)
        page.wait_for_timeout(2000)
        txt = page.evaluate("() => { const e = document.querySelector('.geolb.geodairy'); return e ? e.innerText : null }") or ""
        lines = [x.strip() for x in txt.split("\n") if re.search(r"detected", x, re.I)]
        check("%s: the dairy's card carries one short line with the finding, saying detected and not positive" % label,
              len(lines) == 1 and len(lines[0]) <= 120 and re.search(r"\bpositive\b", lines[0], re.I) is None, {"lines": lines, "card": txt[:200]})
        if label == "alarm A":
            def inside():
                z0 = page.evaluate("() => __GEO.map.getZoom()")
                rect = page.evaluate("() => { const e = document.querySelector('.geolb.geodairy'); const w = document.createTreeWalker(e, NodeFilter.SHOW_TEXT); let n; "
                                     "while ((n = w.nextNode())) { if (/Dairy/.test(n.textContent)) { const g = document.createRange(); g.selectNodeContents(n); const r = g.getBoundingClientRect(); return {l: r.left, t: r.top, w: Math.min(r.width, 60), h: r.height} } } "
                                     "const r = e.getBoundingClientRect(); return {l: r.left, t: r.top, w: 40, h: r.height} }")
                click_center(page, rect)
                page.wait_for_timeout(3500)
                return {"zoom_before": z0, "zoom_after": page.evaluate("() => __GEO.map.getZoom()")}
            got = attempt(inside)
            check("alarm A: a click on the dairy still goes inside the dairy (decision 7: the map zooms in)", "zoom_after" in got and got["zoom_after"] - got["zoom_before"] > 1.5, got)
        page.close()
    for size in SIZES:
        page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (ctx.run_a, T0), size, at=T0)
        if page is None:
            check("alarm A at %s: the laboratory and the ways out are icons, their names are not shown at load" % tag_of(size), False, why)
            continue
        try:
            page.wait_for_function("() => window.__GEO && __GEO.on", timeout=40000)
        except Exception:  # noqa: BLE001
            pass
        page.wait_for_timeout(2500)
        seen = page.evaluate("names => [...document.querySelectorAll('.geolb')].filter(e => { const s = getComputedStyle(e), r = e.getBoundingClientRect(); return s.display !== 'none' && "
                             "s.visibility !== 'hidden' && r.width > 2 && !e.classList.contains('geooff') && names.some(n => (e.innerText || '').indexOf(n) >= 0) }).map(e => (e.innerText || '').slice(0, 40))", list(LAB_NAMES))
        check("alarm A at %s: the names of the laboratory and the ways out are not shown at load (icons only)" % tag_of(size), not seen, seen)
        if size == SIZES[0]:
            def lab():
                page.locator('[aria-label^="Contract laboratory"], [title^="Contract laboratory"]').first.click(force=True, timeout=5000)
                page.wait_for_timeout(900)
                return page.evaluate(CARDS)
            got = attempt(lab)
            check("alarm A: a click on the laboratory's icon shows its name (one card)", isinstance(got, list) and len(got) == 1 and "laboratory" in got[0]["text"].lower(), got)

            def way():
                page.locator('[aria-label^="Port of Esbjerg"], [title^="Port of Esbjerg"]').first.click(force=True, timeout=5000)
                page.wait_for_timeout(900)
                return {"cards": page.evaluate(CARDS)}
            got = attempt(way)
            check("alarm A: a click on a way out (the port of Esbjerg) shows its name, and only that card is open (one at a time)",
                  "cards" in got and len(got["cards"]) == 1 and "Esbjerg" in got["cards"][0]["text"], got)
        page.close()


# ----- the Key and the notes -----
def key_checks(ctx):
    base, why0 = open_page(ctx, "run=%s&as_of=%s&view=customers" % (ctx.run_a, T0), SIZES[0], at=T0, flag=False)
    today_lines = []
    if base is not None:
        try:
            base.wait_for_function("() => /laborator/i.test((document.getElementById('geokey') || {}).innerText || '')", timeout=20000)
        except Exception:  # noqa: BLE001
            pass
        base.wait_for_timeout(1500)
        txt = base.evaluate("() => (document.getElementById('geokey') || {}).innerText || ''")
        today_lines = [re.sub(r"\s+", " ", x).strip() for x in txt.split("\n") if x.strip()]
        base.close()
    for size in SIZES:
        s = "alarm A at %s" % tag_of(size)
        page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (ctx.run_a, T0), size, at=T0)
        if page is None:
            for nme in ("the key is closed at load", "the key shows whole", "the key does not cover the strip, rows or sheet", "the note is beside the button", "the chip"):
                check("%s: Key: %s" % (s, nme), False, why)
            continue
        try:
            page.wait_for_function("() => window.__GEO && __GEO.on", timeout=40000)
        except Exception:  # noqa: BLE001
            pass
        wait_tiles(page)
        page.wait_for_timeout(2500)
        k0 = page.evaluate(KEYVIS)
        check("%s: the key (#geokey) is not seen at load and the Key button (#ly-keyb) is" % s, not k0["key"] and k0["button"], {"key_seen": k0["key"], "button_seen": k0["button"]})
        got = attempt(lambda: (page.click("#ly-keyb"), page.wait_for_timeout(500), page.evaluate(KEYVIS))[2])
        t = re.sub(r"\s+", " ", got.get("text", "")) if isinstance(got, dict) else ""
        missing = [x for x in today_lines if x.lower() not in t.lower()]
        check("%s: a click on Key shows the key whole (every entry of today's key, %d lines) and the line that says what a red badge is" % (s, len(today_lines)),
              got.get("key") is True and bool(today_lines) and not missing and re.search(KEY_PHRASE, t, re.I) is not None, {"missing": missing[:4], "text": t[:300]})
        g = read_badges(page)
        rect = got.get("rect") or {}
        covers = [b["packs"] for b in g["badges"] if hit(b["rect"], rect)]
        bad = [k for k in ("top", "strip", "bar") if hit(rect, g[k])]
        open_sheet(page, "far")
        g2 = read_badges(page)
        bad_sheet = hit(rect, g2["drawer"])
        close_sheet(page)
        check("%s: the open key covers neither the strip, the top row, the bottom line nor the open sheet (it covers %d badges on the map)" % (s, len(covers)), bool(rect) and not bad and not bad_sheet,
              {"covers_badges": covers, "bad": bad, "over_sheet": bad_sheet})
        if size == SIZES[0]:
            def toggle():
                out = []
                page.click("#ly-keyb") if not page.evaluate(KEYVIS)["key"] else None
                out.append(page.evaluate(KEYVIS)["key"])
                page.click("#ly-keyb")
                page.wait_for_timeout(400)
                out.append(page.evaluate(KEYVIS)["key"])
                page.click("#ly-keyb")
                page.wait_for_timeout(400)
                out.append(page.evaluate(KEYVIS)["key"])
                page.keyboard.press("Escape")
                page.wait_for_timeout(400)
                out.append(page.evaluate(KEYVIS)["key"])
                return {"shown_hidden_shown_esc": out}
            got = attempt(toggle)
            check("alarm A: a second click on Key hides it, and Esc hides it too", got.get("shown_hidden_shown_esc") == [True, False, True, False], got)
        note = page.evaluate("() => {" + VIS + " const n = q('#geonote'), b = q('#ly-keyb'); const r = n ? n.getBoundingClientRect() : null, k = b ? b.getBoundingClientRect() : null; "
                             "return {vis: vis(n), text: norm(n && n.textContent), dx: r && k ? Math.min(Math.abs(r.left - k.right), Math.abs(k.left - r.right)) : null, dy: r && k ? Math.abs((r.top + r.bottom) / 2 - (k.top + k.bottom) / 2) : null} }")
        check("%s: the note 'Villages are real places…' is seen beside the Key button" % s, note["vis"] and "Villages are real places" in note["text"] and note["dx"] is not None and note["dx"] < 260 and note["dy"] < 60, note)
        page.keyboard.press("Escape")
        g = read_badges(page)
        chip = g["chip"]
        check("%s: the chip 'Alarm + 0 min' is seen and covers no badge" % s, chip is not None and not any(hit(chip, b["rect"]) for b in g["badges"]),
              {"chip": chip, "covers": [b["packs"] for b in g["badges"] if hit(chip, b["rect"])]})
        page.close()


# ----- farms, the milk switch -----
FARMS_JS = "() => { const t = window.__GEO ? __GEO.alarm.trace : null; const h = t && t.hex; const hn = !h ? 0 : (Array.isArray(h) ? h.length : (h instanceof Set || h instanceof Map ? h.size : Object.keys(h).length)); " \
           "return {lit: document.querySelectorAll('.geolb.twfarm.twlit').length, farm_labels: document.querySelectorAll('.geolb.twfarm').length, trace_hex: hn, red: window.__GEO ? (Object.keys(__GEO.alarm.red || {}).length) : null} }"


def farm_checks(ctx):
    for label, run in (("alarm A", ctx.run_a), ("alarm C", ctx.run_c)):
        for view in ("farms", "whole"):
            page, why = open_page(ctx, "run=%s&as_of=%s&view=%s" % (run, T0, view), SIZES[0], at=T0)
            name = "%s, view %s: no farm is coloured by the alarm (no lit farm label, nothing in __GEO.alarm.trace.hex)" % (label, view)
            if page is None:
                check(name, False, why)
                continue
            try:
                page.wait_for_function("() => window.__GEO && __GEO.on", timeout=40000)
            except Exception:  # noqa: BLE001
                pass
            wait_tiles(page)
            page.wait_for_timeout(2500)
            f = page.evaluate(FARMS_JS)
            check(name, f["lit"] == 0 and f["trace_hex"] == 0, f)
            page.close()
    page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (ctx.run_a, T0), SIZES[0], at=T0)
    if page is None:
        check("alarm A, view customers: the farms are grey (not lit, not red)", False, why)
        return
    page.wait_for_timeout(2500)
    f = page.evaluate(FARMS_JS)
    check("alarm A, view customers: the farms are not coloured by the alarm (none lit, none red; the grey itself is not measured: the page's marking of it is not in the contract)",
          f["lit"] == 0 and f["trace_hex"] == 0 and not f["red"], f)
    page.close()


def affected_farms(ctx, run, sample):
    e = expected_for(ctx, run, sample)
    aff = e["scope"]["affected"]
    tr = api("trace", run=run, as_of=T0, lots=",".join(aff))
    return aff, [f if isinstance(f, str) else f.get("farm_id") or f.get("id") for f in (tr.get("farms") or [])]


MILK_STATE = "() => ({pressed: (document.getElementById('ly-milk') || {}).getAttribute ? document.getElementById('ly-milk').getAttribute('aria-pressed') : null, on: !!(TWIN.ly.milk && TWIN.ly.milk.on), " \
             "n: TWIN.ly.milk && TWIN.ly.milk.farms ? TWIN.ly.milk.farms.length : null, page_farms: ((TWIN.affectedTrace || {}).farms || []).length, " \
             "lit: document.querySelectorAll('.geolb.twfarm.twlit').length, note: (() => { const n = document.getElementById('ly-milk-note'); return n && n.getClientRects().length ? n.innerText : '' })()})"


def milk_checks(ctx):
    for label, run, sample in (("alarm A", ctx.run_a, SAMPLE_A), ("alarm C", ctx.run_c, SAMPLE_C)):
        names = ("the switch draws a ring for each farm of the trace", "no farm label is lit", "the note says why the milk is not suspected, and for the record how many farms", "pressing again removes the rings and the note")
        aff, farms = affected_farms(ctx, run, sample)
        page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (run, T0), SIZES[0], at=T0)
        if page is None:
            for nme in names:
                check("%s, the milk switch: %s" % (label, nme), False, why)
            continue
        try:
            page.wait_for_function("() => window.__GEO && __GEO.on", timeout=40000)
        except Exception:  # noqa: BLE001
            pass
        wait_tiles(page)
        open_sheet(page, "far")
        page.wait_for_timeout(800)
        before = attempt(lambda: page.evaluate(MILK_STATE))
        got = attempt(lambda: (page.click("#ly-milk"), page.wait_for_timeout(1500), page.evaluate(MILK_STATE))[2])
        check("%s, the milk switch: pressing it (aria-pressed false to true) draws a ring for each farm of the trace (%d in the read, %s in the page's trace)" % (label, len(farms), got.get("page_farms")),
              before.get("pressed") == "false" and got.get("pressed") == "true" and got.get("on") and got.get("n") == len(farms) == got.get("page_farms") and len(farms) > 0, {"before": before.get("pressed"), "after": got})
        check("%s, the milk switch: no farm label is lit while the rings are drawn (%d farm codes must not light)" % (label, len(farms)), got.get("lit") == 0, got.get("lit"))
        note = re.sub(r"\s+", " ", got.get("note", ""))
        s1 = ("The milk is not suspected. In this dairy all milk is pasteurised before the cheese is made, and the finding is on the slicer, after that step."
              if label == "alarm A" else "A positive pack does not say where the contamination came in.")
        rec = re.search(r"For the record: %d farms? supplied the milk of the %d affected lots?\." % (len(farms), len(aff)), note)
        check("%s, the milk switch: the note says '%s' then 'For the record: %d farms supplied the milk of the %d affected lots.'" % (label, s1[:40] + "…", len(farms), len(aff)),
              s1 in note and bool(rec) and note.find(s1) < rec.start(), note)
        off = attempt(lambda: (page.click("#ly-milk"), page.wait_for_timeout(1000), page.evaluate(MILK_STATE))[2])
        check("%s, the milk switch: pressing again removes the rings (aria-pressed false, no farm listed) and the note" % label,
              off.get("pressed") == "false" and not off.get("on") and not off.get("n") and not off.get("note", "").strip(), off)
        if label == "alarm A":
            shot(page, "milk-rings-A-%s.png" % tag_of(SIZES[0]), "l4")
        page.close()


def trace_farms(lot):
    return (api("trace", run=CTXRUN[0], as_of=T0, lots=lot).get("farms") or [])


CTXRUN = [None]


def lot_farm_checks(ctx):
    CTXRUN[0] = ctx.run_a
    e = expected_for(ctx, ctx.run_a, SAMPLE_A)
    with_farm = no_farm = None
    for lot in e["lots"]:
        n = len(trace_farms(lot))
        if n and with_farm is None:
            with_farm = lot
        if not n and no_farm is None:
            no_farm = lot
        if with_farm and no_farm:
            break
    q = "run=%s&as_of=%s&view=customers" % (ctx.run_a, T0)
    if not with_farm:
        check("a followed lot still lights its farms amber, as today", False, "no listed lot has a farm in its trace")
    else:
        page, why = open_page(ctx, q + "&lot=" + with_farm, SIZES[0], at=T0)
        if page is None:
            check("a followed lot still lights its farms amber, as today", False, why)
        else:
            page.wait_for_timeout(2500)

            def milk_of_lot():
                page.locator("button:visible, a:visible", has_text=re.compile(r"milk came from", re.I)).first.click(timeout=5000)
                page.wait_for_timeout(2500)
                return page.evaluate("() => ({lit: document.querySelectorAll('.geolb.twfarm.twlit').length, amber: window.__GEO ? (__GEO.fol.amb ? (Array.isArray(__GEO.fol.amb) ? __GEO.fol.amb.length : Object.keys(__GEO.fol.amb).length) : 0) : null})")
            got = attempt(milk_of_lot)
            check("a followed lot (%s) still lights its farms amber, as today ('Show where its milk came from': lit farm labels and amber farms)" % with_farm, got.get("lit", 0) > 0 or (got.get("amber") or 0) > 0, got)
            page.close()
    if not no_farm:
        check("a lot with no farm in its trace says 'The trace gives no farm for this lot.'", False, "no listed lot at 15:00 has an empty trace of farms")
        return
    page, why = open_page(ctx, q + "&lot=" + no_farm, SIZES[0], at=T0)
    if page is None:
        check("a lot with no farm in its trace says 'The trace gives no farm for this lot.'", False, why)
        return
    page.wait_for_timeout(2500)
    attempt(lambda: (page.locator("button:visible, a:visible", has_text=re.compile(r"milk came from", re.I)).first.click(timeout=5000), page.wait_for_timeout(2000)))
    txt = page.evaluate("() => ((document.getElementById('simdrawer') || {}).innerText || '') + ' ' + ((document.getElementById('ly-milk-note') || {}).innerText || '')")
    check("a lot with no farm in its trace (%s) says 'The trace gives no farm for this lot.'" % no_farm, "The trace gives no farm for this lot." in re.sub(r"\s+", " ", txt), re.sub(r"\s+", " ", txt)[-700:])
    page.close()


# ----- no columns, no new read, no write at load -----
def norm_call(url):
    u = urlparse(url)
    q = sorted((k, v) for k, v in parse_qsl(u.query) if k != "layout")
    return u.path + "?" + "&".join("%s=%s" % kv for kv in q)


# The Incident Supervisor's own reads (plan: docs/plan-incident-supervisor.md, tasks 2I and 2O): the procedures' list and the case's steps, called by
# the page's script twin-agents.js when a case is open. They are not the LAYOUT's reads: the rule "the layout calls no new read" stays for every other call.
SUPERVISOR_READS = ("/api/procedure?", "/api/procedure-docs?")


def collect(ctx, query, flag, actions=None, at=T0):
    calls, methods = [], []

    def on_req(r):
        if "/api/" in r.url:
            calls.append(norm_call(r.url))
            methods.append(r.method)
    page, why = open_page(ctx, query, SIZES[0], at=at, flag=flag, routes=[("**/api/actions*", lambda r: r.abort() if r.request.method == "POST" else r.continue_())],
                          listeners=[("request", on_req)])
    if page is None:
        return None, calls, methods, why
    page.wait_for_timeout(3000)
    extra = None
    if actions:
        extra = actions(page)
    return page, calls, methods, extra


def read_checks(ctx):
    q = "run=%s&as_of=%s&view=customers" % (ctx.run_a, T0)
    names = ("the two sets of calls are equal", "no more calls than today's page plus a small tolerance", "no write at load", "only calls today's page makes, whatever is opened", "the columns are not drawn")
    pf, cf, mf, why = collect(ctx, q, True)
    pu, cu, mu, why2 = collect(ctx, q, False)
    if pf is None or pu is None:
        for nme in names:
            check("no new read: %s" % nme, False, why or why2)
        return
    cols_u = pu.evaluate("() => window.__GEO ? __GEO.alarm.cols.length : null")
    cols_f = pf.evaluate("() => { try { const c = TWIN.ly.cols(); return {n: c.data ? c.data.length : null, visible: c.visible} } catch (e) { return {error: String(e)} } }")
    check("columns (decision 8): today's page holds %s columns at the alarm, and with the flag their layer is not visible (TWIN.ly.cols().visible false)" % cols_u, bool(cols_u) and cols_f.get("visible") is False, {"unflagged_columns": cols_u, "flagged": cols_f})
    pu.close()
    sf, su = set(cf), set(cu)
    sup = {x for x in sf | su if x.split("?")[0] + "?" in SUPERVISOR_READS}     # the Supervisor's two reads, with whatever query they carry
    check("no new read: the set of /api/ calls (path and query, without layout) with the flag equals the set without it on the same run and clock (the Supervisor's own reads /api/procedure and /api/procedure-docs aside)",
          sf - sup == su - sup, {"only_with_flag": sorted(sf - su - sup)[:5], "only_without": sorted(su - sf - sup)[:5]})
    check("no new read: the flagged load makes no more /api/ calls than today's (%d against %d, tolerance 3)" % (len(cf), len(cu)), len(cf) <= len(cu) + 3, {"flagged": len(cf), "unflagged": len(cu)})
    check("no write when the page loads: every /api/ call of both loads is a GET", all(m == "GET" for m in mf + mu), sorted({m for m in mf + mu}))
    # everything opened with the flag
    before = len(cf)
    wait_tiles(pf)
    for sheet in ("found", "far", "waits", "notices", "ask", "lot"):
        open_sheet(pf, sheet)
    attempt(lambda: pf.evaluate("() => TWIN.lib.reader({title: 'Layout check reader', html: '<p>text</p>'})"))
    pf.keyboard.press("Escape")
    open_sheet(pf, "waits")
    wait_kinds(pf)
    attempt(lambda: (pf.locator("#simdrawer .ly-kind-approve").first.click(), pf.wait_for_timeout(500), pf.click("#ly-approve-cancel")))
    open_sheet(pf, "far")
    attempt(lambda: (pf.click("#ly-keyb"), pf.wait_for_timeout(500), pf.click("#ly-keyb")))
    attempt(lambda: (pf.click("#ly-milk"), pf.wait_for_timeout(1500), pf.click("#ly-milk")))
    pf.wait_for_timeout(2500)
    opened = set(cf[before:]) | sf
    pf.close()
    # what today's page calls when its own tabs are opened
    e = expected_for(ctx, ctx.run_a, SAMPLE_A)
    today = set(su)
    for query, act in ((q + "&panel=alarm", None), (q + "&panel=notice", None), (q + "&panel=ask", None), (q + "&lot=" + e["lots"][0], None), (q + "&lot=L263053A", None), ("run=%s&as_of=%s&view=farms&lot=%s" % (ctx.run_a, T0, e["lots"][0]), None), ("run=%s&as_of=%s&view=farms&lot=L263053A" % (ctx.run_a, T0), None)):
        p, c, m, _ = collect(ctx, query, False)
        if p is not None:
            today |= set(c)
            p.close()
    new = sorted(x for x in opened if x not in today and x.split("?")[0] + "?" not in SUPERVISOR_READS)
    check("no new read: opening each sheet, the reader, the approval box, the key and the milk switch calls nothing that today's page (its tabs and a followed lot) never calls (the Supervisor's own reads /api/procedure and /api/procedure-docs aside)", not new, new[:6])


def look_ground(ctx):
    for param in ("look=0", "ground=drawn"):
        page, why = open_page(ctx, "run=%s&as_of=%s&view=customers&%s" % (ctx.run_a, T0, param), SIZES[0], at=T0)
        if page is None:
            check("with the flag and ?%s the page loads and the strip and the sheet work" % param, False, why)
            continue
        wait_tiles(page)
        open_sheet(page, "far")
        sh = page.evaluate(SHEET)
        strip = page.evaluate("() => !!document.getElementById('ly-tile-far')")
        check("with the flag and ?%s the page loads, the strip is there and the sheet 'far' opens (console errors are in the last check of the part)" % param, strip and sh["attr"] == "far" and sh["open"], {"strip": strip, "sheet": sh["attr"]})
        page.close()


def l4_dups(ctx):
    page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (ctx.run_a, T0), SIZES[0], at=T0)
    if page is None:
        check("no id twice in the page with a card, the key and a sheet open", False, why)
        return
    try:
        page.wait_for_function("() => window.__GEO && __GEO.on", timeout=40000)
    except Exception:  # noqa: BLE001
        pass
    wait_tiles(page)
    page.wait_for_timeout(2000)
    open_sheet(page, "far")
    g = read_badges(page)
    if g["badges"]:
        click_center(page, g["badges"][0]["rect"])
        page.wait_for_timeout(800)
    attempt(lambda: page.click("#ly-keyb"))
    page.wait_for_timeout(500)
    d = page.evaluate(DUPS)
    check("no id twice in the page with a card, the key and a sheet open", not d, d)
    page.close()


def l4_pictures(ctx):
    page, why = open_page(ctx, "run=%s&as_of=%s&view=customers" % (ctx.run_a, T0), SIZES[0], at=T0)
    if page is None:
        return
    page.wait_for_timeout(3000)
    g = read_badges(page)
    if g["badges"]:
        click_center(page, g["badges"][0]["rect"])
        page.wait_for_timeout(800)
    shot(page, "card-open-A-%s.png" % tag_of(SIZES[0]), "l4")
    attempt(lambda: page.click("#ly-keyb"))
    page.wait_for_timeout(500)
    shot(page, "key-open-A-%s.png" % tag_of(SIZES[0]), "l4")
    page.close()


def part_l4(ctx):
    ctx.seen = []
    ctx.cache = {}
    steps = [lambda: [badge_checks(ctx, lab, run, smp, size) for lab, run, smp in (("alarm A", ctx.run_a, SAMPLE_A), ("alarm C", ctx.run_c, SAMPLE_C)) for size in SIZES],
             lambda: [card_checks(ctx, size) for size in SIZES], lambda: dairy_and_icons(ctx), lambda: key_checks(ctx), lambda: farm_checks(ctx), lambda: milk_checks(ctx),
             lambda: lot_farm_checks(ctx), lambda: read_checks(ctx), lambda: look_ground(ctx), lambda: l4_dups(ctx), lambda: l4_pictures(ctx)]
    for i, step in enumerate(steps):
        try:
            step()
        except Exception as ex:  # noqa: BLE001
            check("part l4, step %d ran without an error of the test itself" % (i + 1), False, str(ex)[:400])
    bad = errors(ctx)
    check("no console error and no page error while part l4 ran", not bad, bad[:5] or None)


PARTS = {"l1": part_l1, "l2": part_l2, "l3": part_l3, "l4": part_l4}


def main():
    names = sys.argv[1:]
    if not names or any(n not in PARTS for n in names):
        print("Name the part to run, one or more of: %s. Nothing was run." % ", ".join(sorted(PARTS)), flush=True)
        return 2
    _page.server_for_this_script()
    runs = make_runs()
    OUT["runs"] = list(runs)
    with sync_playwright() as p:
        browser = p.chromium.launch(args=_page.CHROMIUM)
        ctx = Ctx(browser, runs)
        for name in names:
            PARTS[name](ctx)
        browser.close()
    (OUT_DIR / "layout-check.json").write_text(json.dumps(OUT, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    failed = [c for c in OUT["checks"] if not c["pass"]]
    print("RESULT layout_check ran=%d failed=%d" % (len(OUT["checks"]), len(failed)), flush=True)
    return 1 if failed or not OUT["checks"] else 0


if __name__ == "__main__":
    sys.exit(main())
