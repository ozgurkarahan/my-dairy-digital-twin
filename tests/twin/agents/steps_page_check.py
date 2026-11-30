"""The steps of the recall procedure and the Supervisor's status line on the twin page (plan: docs/plan-incident-supervisor.md,
"The layout is picked", "The interface", "The path, step by step", wave 2b task 2O; docs/plan-alarm-view-layout.md decision 10 and the rows
`status` and `steps`), in a scripted browser. Task 2P, page part. Written from the plan's sentences, not from the page's code.

    python -B tests/twin/agents/steps_page_check.py --base http://127.0.0.1:8981 [--out tests/_out/steps-page]
    python -B tests/twin/agents/steps_page_check.py [--port 8981]          # starts a server of its own, stops it at the end

It makes fresh runs with alarm A and opens the sheet "Waits for you" as a person does (TWIN.ly.open('waits')). The places are
#ly-slot-steps (div.sv-steps[data-case]: h4.sv-steps-title "The steps", ol.sv-steps-list > li.sv-step[data-step][data-state] with
.sv-step-mark, .sv-step-no, .sv-step-title, .sv-step-state, .sv-step-note and the opener a.sv-doc-open[data-doc][data-section]; after the list,
once, div.sv-sign[data-case] with the way to sign) and #ly-slot-status (the third line of the tile #ly-tile-waits, text only).
The proposals are today's #ly-kinds (div.ly-kind[data-kind], button.ly-kind-approve, the box #ly-approve); the way to sign is today's
form (data-twd-form, data-twd-f, data-twd-sign); today's five written steps are ol.twd-path. A step's words come from the read
GET /api/procedure?run&as_of (cases[].steps and cases[].next.waits); the script never writes a sentence of its own where the read gives it.
Prints PASS/FAIL lines and a last line "STEPS PAGE CHECKS: N passed, M failed". Python Playwright, Chromium, headless, 1280 x 720.
"""
import argparse
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tests" / "twin" / "page"))   # the helpers of the layout switch
import _page  # noqa: E402

AT = "2026-11-03T15:00"
SAMPLE = "S-26-1159"
CHECKS = []
VIEW = {"width": 1280, "height": 720}

MARKS = {"=", "?", "~", "!"}
STATE_WORDS = {"done": "recorded", "running": "running", "next": "next", "waits_for_you": "waits for you", "skipped": "skipped",
               "failed": "failed", "no_draft": "no draft: a person writes it", "later": "later"}
# What the status line says for a waiting point, in the plan's words ("sign the scope", "start the investigation").
WAIT_WORDS = {"start_investigation": "start the investigation", "sign_scope": "sign the scope"}
INVESTIGATION = ("4.4a", "4.4b", "4.4c")          # first notice to the authority, Lot Scoping, Root-Cause
INJECT = "<img src=x onerror=window.__x=1>"
WRITTEN = "The alarm and the rule’s list of lots"  # the first of today's five written steps


def check(name, ok, detail=None):
    CHECKS.append({"check": name, "pass": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + ("" if ok or detail is None else " | " + json.dumps(detail, default=str)[:500]), flush=True)


def squash(text):
    return re.sub(r"\s+", " ", text or "").strip()


def call(base, method, endpoint, body=None, **params):
    url = base + "/api/" + endpoint + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=900) as r:
            body = json.loads(r.read())
            return body["data"] if "data" in body else body     # GET agent-jobs answers {job, busy} with no envelope
    except urllib.error.HTTPError as exc:
        raise SystemExit("%s %s answered %s: %s" % (method, endpoint, exc.code, exc.read().decode("utf-8", "replace")[:500]))


def listening(port):
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def start_server(port, out):
    """A twin server of this script's own (runs under out/runs; no agent command, so no model can start)."""
    if listening(port):
        raise SystemExit("Port %d is already in use; give --port a free one." % port)
    runs = out / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, TWIN_RUNS=str(runs), PYTHONIOENCODING="utf-8")
    env.pop("TWIN_AGENT_COMMAND", None)
    log = (out / "server.log").open("w", encoding="utf-8")
    process = subprocess.Popen([sys.executable, "-B", str(_page._support.SERVER_SCRIPT), "--port", str(port)],
                               cwd=str(ROOT), env=env, stdout=log, stderr=subprocess.STDOUT)
    base = "http://127.0.0.1:%d" % port
    for _ in range(400):
        try:
            urllib.request.urlopen(base + "/api/dictionary?as_of=" + AT, timeout=5).read()
            return process, base
        except OSError:
            if process.poll() is not None:
                break
            time.sleep(0.5)
    process.terminate()
    raise SystemExit("The server did not come up on port %d (see %s)" % (port, out / "server.log"))


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--base", default=None, help="a twin server already running; without it one is started on --port")
    p.add_argument("--port", type=int, default=8981)
    p.add_argument("--out", default="tests/_out/steps-page")
    a = p.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    process = None
    if a.base:
        base = a.base
    else:
        process, base = start_server(a.port, out)
    try:
        return run_checks(base, out)
    finally:
        if process:
            process.terminate()
            try:
                process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                process.kill()


def fresh(base, suffix, with_case=True):
    run = "stp-" + time.strftime("%m%d-%H%M%S") + suffix
    call(base, "POST", "runs", {"run": run, "as_of": AT})
    case_id = None
    if with_case:
        intake = call(base, "POST", "intake", {"run": run, "as_of": AT, "email": _page.EMAIL % SAMPLE})
        cases = intake.get("cases") or []
        if not cases:
            raise SystemExit("No case opened for %s" % SAMPLE)
        case_id = cases[0]["case_id"]
    return run, case_id


def procedure(base, run):
    """The read the page draws from: the case's steps and waiting point."""
    data = call(base, "GET", "procedure", run=run, as_of=AT)
    case = (data.get("cases") or [None])[0]
    return case


def run_checks(base, out):
    t0 = time.monotonic()
    run, case_id = fresh(base, "")
    run_b, case_b = fresh(base, "b")           # for the pages that must see an untouched case (fallback, hostile text, old layout)
    run_e, _ = fresh(base, "e", with_case=False)
    case0 = procedure(base, run)
    if not case0 or not case0.get("steps"):
        raise SystemExit("The read procedure gives no steps for the case (needs task 2L/2M): %s" % json.dumps(case0)[:300])
    print("run %s, case %s, %d steps read, ready in %.0f s" % (run, case_id, len(case0["steps"]), time.monotonic() - t0), flush=True)
    url = "%s/twin.html?run=%s&as_of=%s&panel=alarm" % (base, run, AT)
    url_b = "%s/twin.html?run=%s&as_of=%s&panel=alarm" % (base, run_b, AT)

    def watch(page, sink, ignore=None):
        page.on("pageerror", lambda e: sink.append(str(e)))
        page.on("console", lambda m: sink.append(m.text) if m.type == "error"
                and not (ignore and ignore in (m.location.get("url") or "")) else None)
        page.on("dialog", lambda d: (sink.append("dialog: " + d.message), d.dismiss()))

    def ready(page):
        page.wait_for_function("at => window.TWIN && TWIN.ready && !TWIN.busy && !TWIN.error && TWIN.as_of===at", arg=AT, timeout=300000)
        try:
            page.wait_for_load_state("networkidle", timeout=20000)
        except Exception:  # noqa: BLE001  (map tiles may keep the network busy)
            pass
        page.wait_for_timeout(1000)

    def settle(page, ms=1500):
        page.wait_for_function("() => !TWIN.busy", timeout=60000)
        page.wait_for_timeout(ms)

    def open_waits(page):
        page.evaluate("() => TWIN.ly.open('waits')")
        page.wait_for_function("() => document.querySelector('#simdrawer').getAttribute('data-ly-sheet') === 'waits'", timeout=10000)
        page.wait_for_timeout(1000)

    def close_sheet(page):
        if _page._shown(page, "#ly-sheet-close"):
            page.click("#ly-sheet-close")
            page.wait_for_function("() => document.querySelector('#simdrawer').getAttribute('data-ly-sheet') !== 'waits'", timeout=10000)
            page.wait_for_timeout(500)

    def reader_open(page):
        return page.evaluate("() => { const r = document.getElementById('ly-reader'); return !!r && !r.hidden && r.getBoundingClientRect().width > 2 }")

    def close_reader(page):
        if reader_open(page):
            page.click("#ly-reader-close")
            page.wait_for_function("() => document.getElementById('ly-reader').hidden", timeout=10000)

    def shown_steps(page):
        """What the page draws for the steps: one dict per li.sv-step, in the page's order."""
        return page.evaluate("""() => [...document.querySelectorAll('#ly-slot-steps .sv-steps .sv-step')].map(li => {
            const t = s => { const e = li.querySelector(s); return e ? e.textContent.replace(/\\s+/g, ' ').trim() : null };
            const o = li.querySelector('a.sv-doc-open');
            return {step: li.getAttribute('data-step'), state: li.getAttribute('data-state'), mark: t('.sv-step-mark'), no: t('.sv-step-no'),
                    title: t('.sv-step-title'), word: t('.sv-step-state'), note: t('.sv-step-note'),
                    doc: o && o.getAttribute('data-doc'), section: o && o.getAttribute('data-section'), opener: o && o.textContent.replace(/\\s+/g, ' ').trim()} })""")

    def mismatches(page, case):
        """Every difference between the page's steps and the read's: order, number, title, state word, note, section link, mark."""
        want, got, bad = case["steps"], shown_steps(page), []
        if [g["step"] for g in got] != [w["id"] for w in want]:
            return [["order or number of steps", [g["step"] for g in got], [w["id"] for w in want]]]
        for g, w in zip(got, want):
            short = w["id"].split(".", 1)[1] if w["id"].startswith("4.") else w["id"]
            if g["state"] != w["state"] or g["word"] != STATE_WORDS.get(w["state"]):
                bad.append([w["id"], "state", g["state"], g["word"], w["state"]])
            if (g["no"] or "").replace(" ", "") not in (w["id"], short) or g["title"] != w["title"]:
                bad.append([w["id"], "number or title", g["no"], g["title"], w["title"]])
            if g["mark"] not in MARKS:
                bad.append([w["id"], "mark", g["mark"]])
            if w.get("note"):
                if squash(w["note"]) not in (g["note"] or ""):
                    bad.append([w["id"], "note", g["note"], w["note"]])
            elif g["note"]:
                bad.append([w["id"], "a note the read does not give", g["note"]])
            if g["doc"] != w["doc"] or g["section"] != str(w["section"]) or "%s §%s" % (w["doc"], w["section"]) not in (g["opener"] or ""):
                bad.append([w["id"], "section link", g["doc"], g["section"], g["opener"], w["doc"], w["section"]])
        return bad

    def status_of(page):
        return page.evaluate("""() => { const s = document.querySelector('#ly-tile-waits #ly-slot-status'), r = s && s.getBoundingClientRect();
            return !s ? null : {text: s.textContent.replace(/\\s+/g, ' ').trim(), controls: s.querySelectorAll('a, button, input, [role=button], [tabindex]').length,
              width: r.width, cut: [s, ...s.querySelectorAll('*')].filter(e => e.scrollWidth > e.clientWidth + 1).length,
              inTile: !!s.closest('#ly-tile-waits')} }""")

    def sign_info(page):
        info = page.evaluate("""written => ({forms: document.querySelectorAll('#simdrawer [data-twd-form]').length,
            buttons: document.querySelectorAll('#simdrawer [data-twd-sign]').length,
            signBoxes: document.querySelectorAll('#ly-slot-steps .sv-sign').length,
            signIn: document.querySelectorAll('#ly-slot-steps .sv-sign [data-twd-sign]').length,
            signAfterList: (() => { const b = document.querySelector('#ly-slot-steps .sv-sign'), l = document.querySelector('#ly-slot-steps .sv-steps-list');
                return !!b && !!l && !!(l.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING) })(),
            twd: document.querySelectorAll('#simdrawer .twd').length, path: document.querySelectorAll('#simdrawer .twd-path li').length,
            written: document.getElementById('simdrawer').textContent.includes(written), sv: document.querySelectorAll('#simdrawer .sv-steps').length})""", WRITTEN)
        return info

    def proposal_state(page):
        return page.evaluate("""() => ({cards: document.querySelectorAll('#ly-kinds .ly-kind[data-kind="start-investigation"]').length,
            approve: document.querySelectorAll('#ly-kinds .ly-kind[data-kind="start-investigation"] .ly-kind-approve').length,
            inSteps: [...document.querySelectorAll('#ly-slot-steps .ly-kind, #ly-slot-steps .ly-kind-approve, #ly-slot-steps [data-kind], #ly-slot-steps button')].filter(e => !e.closest('.sv-sign')).length,
            title: [...document.querySelectorAll('#ly-kinds .ly-kind-t')].filter(e => e.textContent.includes('Start the investigation')).length})""")

    requests, errors = [], []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        _new_page = browser.new_page
        browser.new_page = lambda **kw: (lambda pg: (pg.set_default_timeout(8000), pg)[1])(_new_page(**kw))   # a missing part fails a check fast
        try:
            # ---------------------------------------------------------------- the new layout, a fresh alarm A, before the confirmation
            page = browser.new_page(viewport=VIEW)
            watch(page, errors)
            page.on("request", lambda r: requests.append((r.method, r.url[len(base):])))
            page.goto(_page.with_layout(url))
            ready(page)

            # -- the status line (the sheet is closed: the tile is in view)
            st = status_of(page)
            want0 = (case0.get("next") or {}).get("waits") or []
            word0 = WAIT_WORDS.get(want0[0]["kind"]) if want0 else None
            check("the status line (third line of the tile 'Waits for you') says the waiting point the read gives: 'Supervisor: waits for you: ...' and, before the confirmation, starting the investigation",
                  st is not None and st["inTile"] and want0 and want0[0]["kind"] == "start_investigation" and word0
                  and st["text"].lower().startswith("supervisor: waits for you:") and word0 in st["text"].lower(), [st, want0[:1]])
            check("the status line is text only (no button, no link, nothing to press) and is not cut at 1280 x 720 (scrollWidth within clientWidth, itself and what it holds)",
                  st is not None and st["controls"] == 0 and st["width"] > 0 and st["cut"] == 0, st)

            open_waits(page)
            page.screenshot(path=str(out / "sheet-before.png"))

            # -- the steps equal the read
            box = page.locator('#ly-slot-steps div.sv-steps[data-case="%s"]' % case_id)
            title = squash(box.locator("h4.sv-steps-title").inner_text()) if box.locator("h4.sv-steps-title").count() else None
            check("the place 'steps' holds one div.sv-steps for the case with the heading 'The steps' and an ordered list ol.sv-steps-list",
                  box.count() == 1 and page.locator("#ly-slot-steps .sv-steps").count() == 1 and title == "The steps" and box.locator("ol.sv-steps-list").count() == 1,
                  [box.count(), title])
            got = shown_steps(page)
            check("the steps listed are the read's steps, in the same order: one li.sv-step[data-step] for each (%d)" % len(case0["steps"]),
                  [g["step"] for g in got] == [s["id"] for s in case0["steps"]], [[g["step"] for g in got], [s["id"] for s in case0["steps"]]])
            bad = mismatches(page, case0)
            check("each step shows its number, its title, the state word of the read's state (recorded, running, next, waits for you, skipped, failed, no draft: a person writes it, later), the note when the read gives one (and none otherwise), a mark of the four, and a section link 'DOC §N'",
                  not bad, bad[:4])
            check("each step's state word is the read's state in the plan's words (a table of the eight states): %s" % sorted({s["state"] for s in case0["steps"]}),
                  all(STATE_WORDS.get(s["state"]) for s in case0["steps"]), [s["state"] for s in case0["steps"]])

            # -- a click on a section link
            first = page.locator('#ly-slot-steps .sv-step a.sv-doc-open').first
            doc, sec = first.get_attribute("data-doc"), first.get_attribute("data-section")
            other = next((l for l in page.locator('#ly-slot-steps .sv-step a.sv-doc-open').all() if l.get_attribute("data-doc") != doc), None)
            bad = []
            for link in [first] + ([other] if other else []):
                d, s = link.get_attribute("data-doc"), link.get_attribute("data-section")
                try:
                    link.click()
                    page.wait_for_selector('#ly-reader-body .sv-docread[data-doc="%s"]' % d, state="attached", timeout=15000)
                    page.wait_for_timeout(500)
                except Exception as exc:  # noqa: BLE001
                    bad.append([d, s, "did not open: " + str(exc)[:100]])
                    close_reader(page)
                    continue
                marked = page.evaluate("() => [...document.querySelectorAll('#ly-reader-body .sv-section-on')].map(e => e.getAttribute('data-section'))")
                if not reader_open(page) or marked != [s]:
                    bad.append([d, s, marked, reader_open(page)])
                close_reader(page)
            check("a click on a step's section link opens the reader on that document with that section marked (.sv-section-on), for the first step's link and for a link to another document (%s §%s; %s)"
                  % (doc, sec, other.get_attribute("data-doc") if other else "no other document in the steps"), not bad and doc and sec, bad)

            # -- the proposal, once
            ps = proposal_state(page)
            check("before the confirmation 'Start the investigation' is shown once among the proposals (one card, one Approve) and not again in the steps (no card, no button, no Approve there)",
                  ps["cards"] == 1 and ps["approve"] == 1 and ps["title"] == 1 and ps["inSteps"] == 0, ps)
            si = sign_info(page)
            check("one way to sign for the case in the sheet: one form, one Sign button, inside div.sv-sign[data-case], once, after the list",
                  si["forms"] == 1 and si["buttons"] == 1 and si["signBoxes"] == 1 and si["signIn"] == 1 and si["signAfterList"]
                  and page.locator('#ly-slot-steps div.sv-sign[data-case="%s"]' % case_id).count() == 1, si)
            check("today's five written steps are not in the sheet beside the steps (no ol.twd-path, no 'The alarm and the rule's list of lots', no second block 'Your decisions')",
                  si["path"] == 0 and not si["written"] and si["sv"] == 1 and "Your decisions" not in page.locator("#simdrawer").inner_text(), si)

            # -- a name typed in the signature survives a redraw
            fld = page.locator('#ly-slot-steps .sv-sign [data-twd-f="name"]')
            fld.fill("Alex Typed")
            page.evaluate("() => TWIN.lib.redraw()")
            page.wait_for_timeout(1200)
            check("a name typed in the signature survives TWIN.lib.redraw() (the field still holds it, the steps are still listed)",
                  page.locator('#ly-slot-steps .sv-sign [data-twd-f="name"]').input_value() == "Alex Typed" and not mismatches(page, case0),
                  [page.locator('#ly-slot-steps .sv-sign [data-twd-f="name"]').count(), mismatches(page, case0)[:2]])
            page.locator('#ly-slot-steps .sv-sign [data-twd-f="name"]').fill("")

            # -- confirm the proposal through the page
            n_posts = len([r for r in requests if r[0] == "POST"])
            page.locator('#ly-kinds .ly-kind[data-kind="start-investigation"] .ly-kind-approve').click()
            page.wait_for_function("() => { const d = document.getElementById('ly-approve'); return !!d && d.open }", timeout=10000)
            page.fill("#ly-approve-name", "Alex Example")
            page.select_option("#ly-approve-role", "QA manager")   # review 5F (#122): the start takes a role of a list
            page.click("#ly-approve-ok")
            page.wait_for_function("() => { const d = document.getElementById('ly-approve'); return !d || !d.open }", timeout=60000)
            settle(page, 2500)
            posts = [r for r in requests if r[0] == "POST"][n_posts:]
            case1 = procedure(base, run)
            decisions = call(base, "GET", "decisions", run=run, as_of=AT)
            starts = [d for d in decisions if d.get("action") == "start-investigation"]
            ps = proposal_state(page)
            check("the confirmation through the page is one recorded decision 'start-investigation' (one POST /api/actions) and the proposal is gone: no card, no Approve",
                  len(starts) == 1 and [u for m, u in posts if u.startswith("/api/actions")] == ["/api/actions"] and ps["cards"] == 0 and ps["approve"] == 0, [starts, posts, ps])
            jobs = call(base, "GET", "agent-jobs", run=run)
            runs_rec = call(base, "GET", "agent-runs", run=run, as_of=AT)
            check("confirming starts NO agent job: no POST /api/agent-jobs from the page, GET /api/agent-jobs gives no job, no agent run is recorded",
                  not [u for m, u in requests if m == "POST" and u.startswith("/api/agent-jobs")] and not (jobs or {}).get("job") and not runs_rec,
                  [[u for m, u in requests if m == "POST"], jobs, len(runs_rec)])

            # -- the investigation steps, with the state the read gives
            bad = mismatches(page, case1)
            got = {g["step"]: g for g in shown_steps(page)}
            check("after the confirmation the steps are the read's again (same order, numbers, state words, notes, links) and the page's step for the start says the read's state (%s)"
                  % next((s["state"] for s in case1["steps"] if s["id"] == "4.3"), "?"), not bad and (case1["steps"] != case0["steps"]), [bad[:3], case1["steps"] == case0["steps"]])
            inv = [s for s in case1["steps"] if s["id"] in INVESTIGATION]
            check("the three steps of the investigation (first notice to the authority, Lot Scoping, Root-Cause) are listed with the state the read gives, each with its word",
                  [s["id"] for s in inv] == list(INVESTIGATION)
                  and all(got.get(s["id"]) and got[s["id"]]["state"] == s["state"] and got[s["id"]]["word"] == STATE_WORDS[s["state"]] for s in inv),
                  [[(s["id"], s["state"]) for s in inv], {k: (v["state"], v["word"]) for k, v in got.items() if k in INVESTIGATION}])
            page.screenshot(path=str(out / "sheet-after-confirm.png"))
            si = sign_info(page)
            check("after the confirmation there is still exactly one way to sign for the case, and the five written steps are not back",
                  si["forms"] == 1 and si["buttons"] == 1 and si["signIn"] == 1 and si["path"] == 0 and not si["written"] and si["sv"] == 1, si)

            # -- the status line after the confirmation
            close_sheet(page)
            st = status_of(page)
            want1 = (case1.get("next") or {}).get("waits") or []
            word1 = WAIT_WORDS.get(want1[0]["kind"]) if want1 else None
            check("after the confirmation the status line speaks of the waiting point the read gives now (signing the scope), not of starting the investigation; still text only, not cut",
                  st is not None and want1 and want1[0]["kind"] == "sign_scope" and word1 and st["text"].lower().startswith("supervisor: waits for you:")
                  and word1 in st["text"].lower() and "start the investigation" not in st["text"].lower() and st["controls"] == 0 and st["cut"] == 0, [st, want1[:1]])
            open_waits(page)

            # -- a signature placed through the page
            sig = page.locator('#ly-slot-steps .sv-sign')
            sig.locator('[data-twd-f="step"][value="withdrawal"]').check()
            sig.locator('[data-twd-f="name"]').fill("Alex Example")
            sig.locator('[data-twd-f="role"]').select_option("QA manager")
            with page.expect_response(lambda r: "/api/actions" in r.url and r.request.method == "POST", timeout=30000):
                sig.locator("[data-twd-sign]").click()
            settle(page, 2500)
            case2 = procedure(base, run)
            signed = [d for d in call(base, "GET", "decisions", run=run, as_of=AT) if d.get("action") == "sign_scope"]
            check("a signature placed through the page is recorded once (one sign_scope in the read decisions) ...",
                  len(signed) == 1 and signed[0].get("target") == case_id, signed)
            bad = mismatches(page, case2)
            check("... and the steps change as the read says: the read's steps changed with the signature and the page shows them (order, state words, notes), and there is still one way to sign",
                  case2["steps"] != case1["steps"] and not bad and sign_info(page)["forms"] == 1, [bad[:3], case2["steps"] == case1["steps"]])
            page.screenshot(path=str(out / "sheet-after-sign.png"))
            check("the new layout: no page error and no console error", not errors, errors[:5])
            page.close()

            # ---------------------------------------------------------------- the read missing, failing or holding no steps: today's block
            def fallback_ok(pg):
                info = sign_info(pg)
                block = pg.locator("#simdrawer .twd")
                return info["sv"] == 0 and info["twd"] == 1 and info["path"] == 5 and info["buttons"] == 1 and info["forms"] == 1 \
                    and block.count() == 1 and squash(block.locator("h4").first.inner_text()) == "Your decisions" and info["written"], info

            errors_500 = []
            fb = browser.new_page(viewport=VIEW)
            watch(fb, errors_500, ignore="/api/procedure?")
            hit = []
            fb.route("**/api/procedure?*", lambda route: (hit.append(route.request.url), route.fulfill(
                status=500, content_type="application/json", body=json.dumps({"error": "The recall procedure cannot be read now."}))))
            fb.goto(_page.with_layout(url_b))
            ready(fb)
            open_waits(fb)
            ok, info = fallback_ok(fb)
            check("with the read procedure answering 500 (%d requests) the sheet shows today's block 'Your decisions' whole (its five steps, a way to sign) and no .sv-steps" % len(hit),
                  len(hit) >= 1 and ok, info)
            check("with the read answering 500: no page error and no console error other than the browser's own line for that address", not errors_500, errors_500[:5])
            fb.close()

            errors_none = []
            fn = browser.new_page(viewport=VIEW)
            watch(fn, errors_none)

            def no_steps(route):
                resp = route.fetch()
                body = resp.json()
                for c in body["data"].get("cases") or []:
                    c["steps"] = None
                    c["next"] = None
                route.fulfill(response=resp, body=json.dumps(body))
            fn.route("**/api/procedure?*", no_steps)
            fn.goto(_page.with_layout(url_b))
            ready(fn)
            open_waits(fn)
            ok, info = fallback_ok(fn)
            check("with a read that holds no steps for the case (steps null): today's block whole, no .sv-steps, no page error and no console error", ok and not errors_none, [info, errors_none[:3]])
            fn.close()

            # ---------------------------------------------------------------- text from the read is shown as text
            errors_x = []
            xs = browser.new_page(viewport=VIEW)
            watch(xs, errors_x)

            def hostile(route):
                resp = route.fetch()
                body = resp.json()
                for c in body["data"].get("cases") or []:
                    if c.get("steps"):
                        c["steps"][2]["title"] = INJECT + " title"
                        c["steps"][3]["note"] = INJECT + " note"
                route.fulfill(response=resp, body=json.dumps(body))
            xs.route("**/api/procedure?*", hostile)
            xs.goto(_page.with_layout(url_b))
            ready(xs)
            open_waits(xs)
            made = xs.evaluate("""() => ({els: document.querySelectorAll('#simdrawer img, #simdrawer script, #simdrawer [onerror]').length,
                ran: window.__x === undefined ? 0 : 1, text: document.getElementById('ly-slot-steps').textContent})""")
            check("a step title and a note that hold '<img src=x onerror=...>' are shown as text: no element is made, nothing ran, the markup is visible in the steps",
                  made["els"] == 0 and made["ran"] == 0 and made["text"].count(INJECT) == 2 and not errors_x, [made["els"], made["ran"], made["text"].count(INJECT), errors_x[:3]])
            xs.close()

            # ---------------------------------------------------------------- no run, a run with no case
            errors_h = []
            hist = browser.new_page(viewport=VIEW)
            watch(hist, errors_h)
            hist.goto(_page.with_layout("%s/twin.html?as_of=%s" % (base, AT)))
            ready(hist)
            try:
                open_waits(hist)
            except Exception:  # noqa: BLE001
                pass
            stat = hist.evaluate("() => { const s = document.getElementById('ly-slot-status'); return s ? s.textContent.trim() : '' }")
            check("the history with no run: no steps, no status text, no page error and no console error",
                  hist.locator(".sv-steps, .sv-step").count() == 0 and stat == "" and not errors_h, [hist.locator(".sv-steps").count(), stat, errors_h[:5]])
            hist.close()
            errors_e = []
            empty = browser.new_page(viewport=VIEW)
            watch(empty, errors_e)
            empty.goto(_page.with_layout("%s/twin.html?run=%s&as_of=%s" % (base, run_e, AT)))
            ready(empty)
            try:
                open_waits(empty)
            except Exception:  # noqa: BLE001
                pass
            stat = empty.evaluate("() => { const s = document.getElementById('ly-slot-status'); return s ? s.textContent.trim() : '' }")
            check("a run with no case: no steps, no status text, no page error and no console error",
                  empty.locator(".sv-steps, .sv-step").count() == 0 and stat == "" and not errors_e, [empty.locator(".sv-steps").count(), stat, errors_e[:5]])
            empty.close()

            # ---------------------------------------------------------------- today's page (layout=0)
            errors_old = []
            old = browser.new_page(viewport={"width": 1680, "height": 1050})
            watch(old, errors_old)
            old.goto(url_b + "&layout=0")
            old.wait_for_function("at => window.TWIN && TWIN.ready && !TWIN.busy && !TWIN.error && TWIN.as_of===at", arg=AT, timeout=300000)
            old.wait_for_timeout(1500)
            _page.sheet(old, "waits")
            old.wait_for_timeout(500)
            blk = old.locator("#simdrawer .twd")
            check("the old page (?layout=0): the block 'Your decisions' is unchanged (one block, five written steps, its signature), no .sv-steps, no page error and no console error",
                  not _page.layout_on(old) and blk.count() == 1 and squash(blk.locator("h4").first.inner_text()) == "Your decisions"
                  and blk.locator(".twd-path li").count() == 5 and blk.locator("[data-twd-sign]").count() == 1
                  and old.locator(".sv-steps, #ly-slot-steps").count() == 0 and not errors_old, [blk.count(), errors_old[:5]])
            old.close()
        finally:
            browser.close()
    (out / "steps-page.json").write_text(json.dumps(CHECKS, indent=2) + "\n", encoding="utf-8")
    failed = [c["check"] for c in CHECKS if not c["pass"]]
    print("STEPS PAGE CHECKS:", len(CHECKS) - len(failed), "passed,", len(failed), "failed")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
