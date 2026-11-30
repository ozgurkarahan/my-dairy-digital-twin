"""What the Incident Supervisor checked, shown on the page (plan: docs/plan-incident-supervisor.md, "The check line under each
agent run", wave 1, task 1B), in a scripted browser. Written from the plan's sentences, not from the page's code.

    python -B tests/twin/agents/supervisor_shown_check.py --base http://127.0.0.1:8941 [--out tests/_out/supervisor-shown]
    python -B tests/twin/agents/supervisor_shown_check.py [--port 8941]          # starts a server of its own, stops it at the end

It makes a fresh run with alarm A, records three hand-made agent runs through the real POST /api/agent-runs (no model, no job):
  lot-scoping    a run with nothing refused (3 statements kept)
  root-cause     a run with one refusal of EACH kind the record can hold (3 statements kept, 2 edited, 1 statement refused,
                 and seven other things the check did or noted); two reasons carry HTML
and, in a second fresh run (a line is drawn for an agent's latest run only, and only lot-scoping and root-cause can
  carry a case of their own):
  lot-scoping    a failed run: no statement, nothing refused (no check data: the place draws nothing)
then opens the page as a person does: the line under each agent in "What was found" and the reader opened by "Read".
The place is <div class="ly-slot-check" data-run="..."> with .sv-check-head, .sv-check-note and ul.sv-check-list > li.
Prints PASS/FAIL lines and a last line "SUPERVISOR SHOWN CHECKS: N passed, M failed". Python Playwright, Chromium, headless.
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

NOTE = ("Kept means the records it cites hold what it quotes. "
        "It does not mean the statement is true: read it before relying on it.")
HEAD = "= Checked by the Incident Supervisor (code, not a model): %d statements kept, %d of them edited; %s"

# What the root-cause run's record holds: one item of each kind, and the plan's sentence each one gives.
REASONS = {
    "statement": "hypothesis dropped: it quotes <b>x</b> in no reading (it cites seq [1])",
    "record": "evidence seq 2: <img src=x onerror=window.__pwned=1> not in that tool answer",
    "lot": "lot is in no tool answer the finding cites (seq [1])",
    "line": "line dropped: SL-4 in no tool answer of this run",
    "fault": "the answer is not valid JSON (line 1, column 1)",
    "part": "customer Nordic Dairy Retail (5790000000001) of the notice has no draft kept: a person must write it",
}
EXPECTED = {
    "statement": "Refused a statement: %s." % REASONS["statement"],
    "record": "Took a record reference out of a statement it kept: %s." % REASONS["record"],
    "lot": "Took a lot out of a statement it kept: the lot is in no reading the statement cites.",
    "line": "Left out a line of 'Checked and not checked': %s." % REASONS["line"],
    "large": "Did not give the agent a reading too large to keep; nothing can be quoted from it.",
    "tool": "Refused a tool the agent asked for: it is not one of the twin's reading tools.",
    "resend": "Asked the agent once to send its answer again: %s." % REASONS["fault"],
    "part": "Noted a part the agent left out: %s." % REASONS["part"],
}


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
            return json.loads(r.read())["data"]
    except urllib.error.HTTPError as exc:
        raise SystemExit("%s %s answered %s: %s" % (method, endpoint, exc.code, exc.read().decode("utf-8", "replace")[:500]))


def listening(port):
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def start_server(port, out):
    """A twin server of this script's own (runs under out/runs; no agent command, so no model can start)."""
    if listening(port):
        raise SystemExit("Port %d is already in use; give --port a free one (not 8765, 8766, 8851, 8861, 8871)." % port)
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


def record(run, case_id, rid, agent, status, tool_calls, refused, findings):
    return {"run": run, "as_of": AT, "agent_run": {
        "agent_run_id": rid, "agent": agent, "case_id": case_id, "status": status,
        "runner": "supervisor shown check (no model called)", "provider": "none", "model": "sample-model",
        "system": "Sample system text.", "prompt": "Sample prompt.", "answer": "Sample answer.",
        "input_tokens": 1000, "output_tokens": 50, "cost": None, "cost_note": "Sample cost note.",
        "wall_started": "2026-11-17T10:00:00Z", "wall_seconds": 1.0,
        "tool_calls": tool_calls, "refused": refused, "findings": findings}}


def reading(seq, tool, answer):
    return {"seq": seq, "tool": tool, "args": {"run": "x", "as_of": AT}, "answer": answer}


def statement(title, text, lots=(), seq=1):
    return {"kind": "finding", "title": title, "text": text, "lots": list(lots), "proposed_change": None,
            "evidence": [{"seq": seq, "record": "scope: L263053A"}]}


def make_records(run, case_id):
    """The three hand-made runs. root-cause: N=3 kept; K=2 edited (the record and the lot taken out of two kept statements);
    R=1 statement refused; and one item of each other kind (7 more lines: 8 in all)."""
    answers = [reading(1, "twin_scope", "scope: lots L263053A L263054B on SL-3"), reading(2, "twin_trace", "trace: L263053A"),
               reading(3, "twin_events", "events: SL-3 clean"), reading(4, "twin_scope", "ANSWER WITHHELD BY THE HARNESS (sample).")]
    kept = [statement("Likely cause 1 (confidence: high): the clean of SL-3 ended late", "Sample text one."),
            statement("Lot L263053A ran on SL-3 after the last clean", "Sample text two.", ["L263053A"]),
            statement("Lot L263054B ran on SL-3 after the last clean", "Sample text three.", ["L263054B"])]
    refused = [
        {"finding": "hypothesis 4: the room was humid", "reason": REASONS["statement"]},
        {"finding": kept[1]["title"], "evidence": {"seq": 2, "record": "trace: L263099Z"}, "reason": REASONS["record"]},
        {"finding": kept[2]["title"], "lot": "L263099Z", "reason": REASONS["lot"]},
        {"finding": "not checked: the swab at SL-4", "reason": REASONS["line"]},
        {"tool": "twin_scope", "seq": 4, "reason": "The answer (123456 characters) was not given to the agent and is not in the "
                                                  "record: it would not fit the ledger. The agent was told so and what to ask instead."},
        {"tool": "bash", "args": {"command": "ls"}, "reason": "Only the twin's reading tools are allowed."},
        {"answer_fault": REASONS["fault"], "action": "asked once to send it again"},
        {"finding": "draft for 5790000000001", "action": "missing draft", "reason": REASONS["part"]},
    ]
    clean = [statement("Lot L263053A ran on SL-3 after the last clean", "Sample text.", ["L263053A"]),
             statement("Lot L263054B ran on SL-3 after the last clean", "Sample text.", ["L263054B"]),
             statement("SL-3 is still running", "Sample text.")]
    return {
        "lot-scoping": record(run, case_id, "AR-svc-clean-1", "lot-scoping", "completed", answers[:3], [], clean),
        "root-cause": record(run, case_id, "AR-svc-kinds-1", "root-cause", "completed", answers, refused, kept),
    }


def no_data(run, case_id):
    return record(run, case_id, "AR-svc-none-1", "lot-scoping", "failed", [], [], [])


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--base", default=None, help="a twin server already running; without it one is started on --port")
    p.add_argument("--port", type=int, default=8941)
    p.add_argument("--out", default="tests/_out/supervisor-shown")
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


def run_checks(base, out):
    t0 = time.monotonic()
    run = "svs-" + time.strftime("%m%d-%H%M%S")
    call(base, "POST", "runs", {"run": run, "as_of": AT})
    intake = call(base, "POST", "intake", {"run": run, "as_of": AT, "email": _page.EMAIL % SAMPLE})
    cases = intake.get("cases") or []
    if not cases:
        raise SystemExit("No case opened for %s" % SAMPLE)
    case_id = cases[0]["case_id"]
    records = make_records(run, case_id)
    for rec in records.values():
        call(base, "POST", "agent-runs", rec)
    run2 = run + "b"
    call(base, "POST", "runs", {"run": run2, "as_of": AT})
    case2 = (call(base, "POST", "intake", {"run": run2, "as_of": AT, "email": _page.EMAIL % SAMPLE}).get("cases") or [{}])[0].get("case_id")
    call(base, "POST", "agent-runs", no_data(run2, case2))
    stored = {r["agent"]: r for r in call(base, "GET", "agent-runs", run=run, as_of=AT)}
    print("run %s, case %s, %d agent runs recorded, ready in %.0f s" % (run, case_id, len(stored), time.monotonic() - t0), flush=True)
    ids = {agent: rec["agent_run"]["agent_run_id"] for agent, rec in records.items()}
    n_kept = len(stored["root-cause"]["findings"])
    edited = len({x["finding"] for x in stored["root-cause"]["refused"] if "evidence" in x or "lot" in x})
    refused_statements = 1
    head_kinds = HEAD % (n_kept, edited, "%d refused." % refused_statements)
    head_clean = HEAD % (len(stored["lot-scoping"]["findings"]), 0, "nothing refused.")
    ids["none"] = "AR-svc-none-1"
    url = "%s/twin.html?run=%s&as_of=%s&panel=alarm" % (base, run, AT)
    url2 = "%s/twin.html?run=%s&as_of=%s&panel=alarm" % (base, run2, AT)
    errors = []

    def watch(page, ignore=None):
        page.on("pageerror", lambda e: errors.append(str(e)))

        def console(m):
            if m.type == "error" and not (ignore and ignore in (m.location.get("url") or "")):
                errors.append(m.text)
        page.on("console", console)
        page.on("dialog", lambda d: (errors.append("dialog: " + d.message), d.dismiss()))

    def ready(page):
        page.wait_for_function("at => window.TWIN && TWIN.ready && !TWIN.busy && !TWIN.error && TWIN.as_of===at", arg=AT, timeout=300000)
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(1000)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            # ---------------------------------------------------------------- the new layout (the page's default)
            page = browser.new_page(viewport={"width": 1680, "height": 1050})
            watch(page)
            page.goto(_page.with_layout(url))
            ready(page)
            _page.sheet(page, "found")
            page.wait_for_timeout(600)

            def line_place(agent):
                return page.locator('#ly-s-found .ly-agent[data-agent="%s"] .ly-slot-check[data-run="%s"]' % (agent, ids[agent]))

            def reader_place(agent):
                return page.locator('#ly-reader .ly-slot-check[data-run="%s"]' % ids[agent])

            def open_reader(agent):
                page.locator('#ly-s-found .ly-agent[data-agent="%s"] .ly-agent-read' % agent).click()
                page.wait_for_function("() => { const r = document.getElementById('ly-reader'); return !!r && !r.hidden && r.getBoundingClientRect().width > 2 }", timeout=10000)
                page.wait_for_timeout(700)

            def close_reader():
                if page.evaluate("() => { const r = document.getElementById('ly-reader'); return !!r && !r.hidden }"):
                    page.click("#ly-reader-close")
                    page.wait_for_function("() => document.getElementById('ly-reader').hidden", timeout=10000)

            def head_of(place):
                return squash(place.locator(".sv-check-head").inner_text()) if place.locator(".sv-check-head").count() == 1 else None

            # -- under the one line
            kinds_line, clean_line = line_place("root-cause"), line_place("lot-scoping")
            check("under the one line of a run with refusals: the place exists once, with the head sentence, exactly (N statements kept, K of them edited; R refused.)",
                  kinds_line.count() == 1 and head_of(kinds_line) == head_kinds, [kinds_line.count(), head_of(kinds_line), head_kinds])
            check("under the one line of a run with nothing refused: the head sentence ends 'nothing refused.'",
                  clean_line.count() == 1 and head_of(clean_line) == head_clean, [clean_line.count(), head_of(clean_line), head_clean])
            check("under the one line there is the head only: no list, no note, no list line (both runs)",
                  all(x.locator(".sv-check-list, .sv-check-note, li").count() == 0 for x in (kinds_line, clean_line))
                  and NOTE not in squash(kinds_line.inner_text()), [kinds_line.inner_html()[:200]])
            # -- a run with no check data
            page.screenshot(path=str(out / "line.png"))

            # -- the reader of the run with one refusal of each kind
            open_reader("root-cause")
            place = reader_place("root-cause")
            check("in the reader the place is there once, and sits above the run's own text",
                  place.count() == 1 and page.locator('#ly-reader .ly-slot-check').count() == 1 and page.evaluate(
                      "() => { const s = document.querySelector('#ly-reader .ly-slot-check'), r = document.querySelector('#ly-reader .tw-agent-run');"
                      " return !!s && !!r && s.getBoundingClientRect().top <= r.getBoundingClientRect().top + 1 }"),
                  [place.count(), page.locator('#ly-reader .ly-slot-check').count()])
            check("in the reader the head sentence is the same, exactly", head_of(place) == head_kinds, [head_of(place), head_kinds])
            notes = place.locator(".sv-check-note")
            check("in the reader the note is there once, exactly: kept does not mean true",
                  notes.count() == 1 and squash(notes.inner_text()) == NOTE, notes.all_inner_texts())
            items = [squash(t) for t in place.locator("ul.sv-check-list > li").all_inner_texts()]
            check("in the reader the list has one line for each of the %d things the record holds" % len(EXPECTED),
                  len(items) == len(EXPECTED) == len(stored["root-cause"]["refused"]), items)
            wording = {"statement": "a refused statement: 'Refused a statement: {reason}.'",
                       "record": "a record reference taken out of a kept statement: 'Took a record reference out of a statement it kept: {reason}.'",
                       "lot": "a lot taken out of a kept statement: the fixed sentence 'the lot is in no reading the statement cites' (not the record's reason)",
                       "line": "a line of 'Checked and not checked' left out: 'Left out a line of 'Checked and not checked': {reason}.'",
                       "large": "a reading too large to keep: the fixed sentence, no number from the record",
                       "tool": "a refused tool: the fixed sentence 'it is not one of the twin's reading tools'",
                       "resend": "the one resend: 'Asked the agent once to send its answer again: {fault}.'",
                       "part": "a part the agent left out: 'Noted a part the agent left out: {reason}.'"}
            for kind, sentence in EXPECTED.items():
                check("list line, " + wording[kind] + ", exactly once", items.count(sentence) == 1, [sentence, items])
            html_ok = page.evaluate("""() => { const l = document.querySelector('#ly-reader .ly-slot-check ul.sv-check-list');
                return {markup: l ? l.querySelectorAll('b, img, script').length : -1, ran: window.__pwned === undefined ? 0 : 1} }""")
            check("a reason that contains HTML is shown as text: '<b>x</b>' and '<img ...>' are in the list's text, no element was made, nothing ran",
                  html_ok == {"markup": 0, "ran": 0} and "<b>x</b>" in " ".join(items) and "<img src=x onerror=window.__pwned=1>" in " ".join(items), [html_ok])
            page.screenshot(path=str(out / "reader-with-refusals.png"))
            close_reader()

            # -- the reader of the clean run
            open_reader("lot-scoping")
            place = reader_place("lot-scoping")
            check("in the reader of a run with nothing refused: the head says 'nothing refused.', the note is there, the list has no line",
                  place.count() == 1 and head_of(place) == head_clean and squash(place.locator(".sv-check-note").inner_text()) == NOTE
                  and place.locator("ul.sv-check-list > li").count() == 0 and place.locator(".sv-check-note").count() == 1,
                  [place.count(), head_of(place), place.locator("ul.sv-check-list > li").count()])
            close_reader()
            check("the new layout: no page error and no console error", not errors, errors[:5])
            page.close()

            # ---------------------------------------------------------------- a run with no check data (second run)
            none_page = browser.new_page(viewport={"width": 1680, "height": 1050})
            watch(none_page)
            none_page.goto(_page.with_layout(url2))
            ready(none_page)
            _page.sheet(none_page, "found")
            none_page.wait_for_timeout(600)
            agent = none_page.locator('#ly-s-found .ly-agent[data-agent="lot-scoping"]')
            quiet = agent.locator(".ly-slot-check")
            quiet_text = squash(quiet.first.inner_text()) if quiet.count() else ""
            check("a run with no check data (failed, no statement, nothing refused): nothing is drawn under its one line",
                  agent.count() == 1 and agent.get_attribute("data-run") == ids["none"]
                  and agent.locator(".sv-check-head, .sv-check-note, .sv-check-list, li").count() == 0 and quiet_text == "", [agent.count(), quiet_text])
            agent.locator(".ly-agent-read").click()
            none_page.wait_for_function("() => { const r = document.getElementById('ly-reader'); return !!r && !r.hidden && r.getBoundingClientRect().width > 2 }", timeout=10000)
            none_page.wait_for_timeout(700)
            quiet = none_page.locator("#ly-reader .ly-slot-check")
            check("in the reader of a run with no check data: nothing is drawn (no head, no note, no list)",
                  none_page.locator("#ly-reader .tw-agent-run").count() == 1
                  and none_page.locator("#ly-reader .sv-check-head, #ly-reader .sv-check-note, #ly-reader .sv-check-list, #ly-reader li.sv-check-item").count() == 0
                  and (squash(quiet.first.inner_text()) if quiet.count() else "") == "", [quiet.count()])
            check("the second run's page: no page error and no console error", not errors, errors[:5])
            none_page.close()

            # ---------------------------------------------------------------- the script missing
            errors_blocked = []
            blocked = browser.new_page(viewport={"width": 1680, "height": 1050})
            blocked.on("pageerror", lambda e: errors_blocked.append(str(e)))
            blocked.on("console", lambda m: errors_blocked.append(m.text) if m.type == "error"
                       and "twin-agents.js" not in (m.location.get("url") or "") else None)
            aborted = []
            blocked.route("**/twin-agents.js*", lambda route: (aborted.append(route.request.url), route.abort()))
            blocked.goto(_page.with_layout(url))
            blocked.wait_for_function("at => window.TWIN && TWIN.ready && !TWIN.busy && !TWIN.error && TWIN.as_of===at", arg=AT, timeout=300000)
            blocked.wait_for_timeout(1500)
            check("with twin-agents.js blocked (the request aborted: %d) the page still loads, no page error and no other console error" % len(aborted),
                  len(aborted) >= 1 and not errors_blocked and blocked.evaluate("() => !!(TWIN.ready && !TWIN.error)")
                  and blocked.locator(".sv-check-head").count() == 0, [len(aborted), errors_blocked[:5]])
            blocked.close()

            # ---------------------------------------------------------------- today's page (layout=0)
            errors_old = []
            old = browser.new_page(viewport={"width": 1680, "height": 1050})
            old.on("pageerror", lambda e: errors_old.append(str(e)))
            old.on("console", lambda m: errors_old.append(m.text) if m.type == "error" else None)
            old.goto(url + "&layout=0")
            old.wait_for_function("at => window.TWIN && TWIN.ready && !TWIN.busy && !TWIN.error && TWIN.as_of===at", arg=AT, timeout=300000)
            old.wait_for_load_state("networkidle")
            old.wait_for_timeout(1000)
            _page.sheet(old, "found")
            old.wait_for_timeout(500)
            agents_text = squash(old.locator(".tw-agents").first.inner_text())
            check("the old page (?layout=0) says what the Supervisor checked, for the run with refusals: the head sentence is in 'What the agents say'",
                  not _page.layout_on(old) and head_kinds in agents_text, [agents_text[agents_text.find("Checked by") - 20:][:400] if "Checked by" in agents_text else agents_text[:400]])
            check("the old page says it for the run with nothing refused ('... nothing refused.')", head_clean in agents_text, [agents_text.count("Checked by"), head_clean])
            check("the old page: no page error and no console error", not errors_old, errors_old[:5])
            old.close()
        finally:
            browser.close()
    (out / "supervisor-shown.json").write_text(json.dumps(CHECKS, indent=2) + "\n", encoding="utf-8")
    failed = [c["check"] for c in CHECKS if not c["pass"]]
    print("SUPERVISOR SHOWN CHECKS:", len(CHECKS) - len(failed), "passed,", len(failed), "failed")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
