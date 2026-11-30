"""The block "What the agents say" on the twin page: one line per agent in the sheet "What was found", the full text of a run in the
reader ("Read"). It follows the address switch of tests/twin/page/_page.py (TWIN_LAYOUT=b adds &layout=b).

Starts its own server on 127.0.0.1:<_support.PORT> (set TWIN_TEST_PORT, for example 8772) and stops it.
Creates the run panel-dev-A at 2026-11-03T15:00 (kept afterwards, reused when it exists), reports the
SL-3 swab S-26-1159 detected, and records two invented agent runs (one completed with two findings, one
failed). Every text in them is invented for this test. Then opens /twin.html?run=panel-dev-A and checks
the block, the legend, the time filter and the console. Screenshots and evidence in tests/_out/panel/.
Python Playwright, already installed. All data synthetic."""
import json
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "page"))   # the helpers of the layout switch
import _page  # noqa: E402

ROOT = _support.ROOT
OUT = _support.out("panel")
BASE = _support.BASE
RUN = "panel-dev-A"
AT = "2026-11-03T15:00"
BEFORE = "2026-11-03T14:00"
SAMPLE = "S-26-1159"
CHECKS = []


def check(name, ok, detail=None):
    CHECKS.append({"check": name, "pass": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + ("" if detail is None else " | " + json.dumps(detail)), flush=True)


def post(endpoint, body):
    req = urllib.request.Request(BASE + "/api/" + endpoint, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=900) as r:
        return json.loads(r.read())["data"]


def get(endpoint, **params):
    with urllib.request.urlopen(BASE + "/api/" + endpoint + "?" + urllib.parse.urlencode(params), timeout=300) as r:
        return json.loads(r.read())["data"]


def agent_run(case_id, lots, number, status):
    calls = [
        {"seq": 1, "tool": "twin_scope", "args": {"run": RUN, "as_of": AT, "trigger": SAMPLE},
         "answer": "Sample answer for the panel test."},
        {"seq": 2, "tool": "twin_trace", "args": {"run": RUN, "as_of": AT, "lots": lots[0]},
         "answer": "Sample answer for the panel test."},
    ]
    findings = [] if status == "failed" else [
        {"kind": "finding", "title": "Sample finding for the panel test",
         "text": "Sample finding text for the panel test. It is invented and says nothing about the plant.",
         "lots": lots[:2], "evidence": [{"seq": 1, "record": "Sample evidence for the panel test: scope of " + SAMPLE}],
         "proposed_change": None},
        {"kind": "proposal", "title": "Sample proposal for the panel test",
         "text": "Sample proposal text for the panel test. It is invented.",
         "lots": lots[:1], "evidence": [{"seq": 1, "record": "Sample evidence for the panel test: scope"},
                                        {"seq": 2, "record": "Sample evidence for the panel test: trace of " + lots[0]}],
         "proposed_change": "Sample proposed change for the panel test."},
    ]
    return {"run": RUN, "as_of": AT, "agent_run": {
        "agent_run_id": "AR-panel-test-%s-%d" % (status, number), "agent": "lot-scoping", "case_id": case_id,
        "status": status, "runner": "panel test (no model called)", "provider": "none", "model": "sample-model",
        "system": "Sample system text for the panel test.", "prompt": "Sample prompt for the panel test.",
        "answer": "Sample error for the panel test." if status == "failed" else "Sample answer for the panel test.",
        "input_tokens": 1234, "output_tokens": 56, "cost": None, "cost_note": "Sample cost note for the panel test.",
        "wall_started": "2026-11-15T22:10:03Z", "wall_seconds": 1.5,
        "tool_calls": calls, "refused": [], "findings": findings}}


def ready(page, at):
    page.wait_for_function("at => window.TWIN && TWIN.ready && !TWIN.busy && !TWIN.error && TWIN.as_of===at",
                           arg=at, timeout=600000)
    page.wait_for_load_state("networkidle")


def jump(page, at):
    _page.jump(page, at)                       # opens the clock's box when the new layout is on
    ready(page, at)
    page.wait_for_timeout(1000)


def main():
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", _support.PORT)) == 0:
            raise SystemExit("Port %d is already in use; set TWIN_TEST_PORT to a free port." % _support.PORT)
    server = subprocess.Popen([sys.executable, "-B", str(_support.SERVER_SCRIPT), "--port", str(_support.PORT)],
                              cwd=str(ROOT), stdout=open(OUT / "server.log", "w"), stderr=subprocess.STDOUT)
    errors = []
    try:
        for _ in range(100):
            try:
                urllib.request.urlopen(BASE + "/api/dictionary?as_of=" + AT, timeout=5).read()
                break
            except OSError:
                time.sleep(0.3)
        post("runs", {"run": RUN, "as_of": AT})
        intake = post("intake", {"run": RUN, "as_of": AT, "email": "Sample: %s\nResult: detected\n"
                                 "Report: Synthetic lab report: Listeria monocytogenes detected." % SAMPLE})
        cases = intake["cases"] or get("cases", run=RUN, as_of=AT)["cases"]
        case_id = cases[0]["case_id"]
        lots = get("scope", run=RUN, as_of=AT, trigger=SAMPLE)["affected"]
        check("intake gives a case and affected lots", case_id and len(lots) >= 2, {"case": case_id, "lots": lots[:3]})
        done = post("agent-runs", agent_run(case_id, lots, 1, "completed"))
        failed = post("agent-runs", agent_run(case_id, lots, 2, "failed"))
        check("both invented agent runs are stored at 15:00",
              done["recorded_at"] == AT and failed["recorded_at"] == AT, [done, failed])
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = browser.new_page(viewport={"width": 1680, "height": 1050})
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                page.goto(_page.with_layout(BASE + "/twin.html?run=" + RUN + "&panel=alarm"))
                page.wait_for_function("() => window.TWIN && TWIN.ready && !TWIN.busy", timeout=600000)
                jump(page, AT)
                legend = page.locator("#ly-marks").inner_text()           # the four marks sit in the bottom line (today's words)
                check("the key has the four marks", all(m in legend for m in [
                    "= Calculated by rule", "? Proposed by rule", "~ Proposed by an agent", "! Decided by a person"])
                    and "agent later" not in legend and page.locator("#ly-marks .tw-mark").count() == 4, legend)

                def found():
                    _page.sheet(page, "found")
                    return page.locator("#ly-s-found .tw-agents")

                def reader_of(run_id=None):
                    """Open the reader of Lot Scoping from its line ("Read"), or the run run_id from the list of earlier runs. Returns the reader's text."""
                    if run_id is None:
                        found()
                        page.locator('#ly-s-found .ly-agent[data-agent="lot-scoping"] .ly-agent-read').click()
                    else:
                        page.locator('#ly-reader .ly-rd-other[data-run="%s"]' % run_id).click()
                    page.wait_for_function("() => { const r = document.getElementById('ly-reader'); return !!r && !r.hidden && r.getBoundingClientRect().width > 2 }", timeout=10000)
                    page.wait_for_timeout(500)
                    return page.locator("#ly-reader-body").inner_text()

                block = found()
                check("one block per case", block.count() == 1, block.count())
                text = block.first.inner_text()
                check("the block's title and opening sentence", "What the agents say" in text and
                      "Agents read the records and give an opinion. They do not change the lot list." in text, text[:200])
                line = page.locator('#ly-s-found .ly-agent[data-agent="lot-scoping"]')
                lt = line.inner_text()
                check("one line for the agent, with the newest run (the failed run has the later id); no full run in the sheet",
                      line.count() == 1 and "This run failed; nothing is proposed." in lt and page.locator("#ly-s-found .tw-agent-run").count() == 0
                      and "Sample finding" not in lt, [line.count(), lt])
                check("the line has the agent mark and the plain name",
                      line.locator(".tw-mark.agent").count() == 1 and "Lot Scoping" in lt and page.locator("#ly-s-found .ly-agents .tw-mark.agent").count() == 1)
                check("the line holds the time, the number of findings and of readings",
                      "recorded 3 Nov 15:00 · 0 findings · 2 readings" in lt, lt)
                done_id = "AR-panel-test-completed-1"
                rt = reader_of()
                check("the reader of the newest run (failed): its title, the agent mark and plain name once, the sentence that nothing is proposed; the earlier run is listed",
                      "Lot Scoping" in page.locator("#ly-reader-title").text_content() and "recorded 3 Nov 15:00" in page.locator("#ly-reader-title").text_content()
                      and page.locator("#ly-reader .tw-agent-run").count() == 1 and page.locator("#ly-reader .tw-agent-run .tw-mark.agent").count() == 1
                      and rt.count("Lot Scoping agent") == 1 and "This run failed; nothing is proposed." in rt and "Sample finding" not in rt
                      and page.locator("#ly-reader .ly-rd-others .ly-rd-other").count() == 1,
                      [page.locator("#ly-reader-title").text_content(), page.locator("#ly-reader .tw-agent-run").count(),
                       page.locator("#ly-reader .tw-agent-run .tw-mark.agent").count(), page.locator("#ly-reader .ly-rd-others .ly-rd-other").count()])
                page.locator("#ly-reader .ly-rd-others > summary").click()
                ct = reader_of(done_id)
                check("the reader of the earlier run (completed): the agent mark and the plain name once",
                      page.locator("#ly-reader .tw-agent-run").count() == 1 and page.locator("#ly-reader .tw-agent-run .tw-mark.agent").count() == 1
                      and ct.count("Lot Scoping agent") == 1, ct[:300])
                check("the run line: time, model, readings, tokens, cost note",
                      all(s in ct for s in ["Recorded at 3 Nov 15:00", "sample-model", "2 record readings",
                                            "tokens in 1234, out 56", "Sample cost note for the panel test."]), ct[:400])
                check("findings, lots and the proposal sentence", all(s in ct for s in [
                    "Sample finding for the panel test", "Sample proposal for the panel test", "Lots: " + lots[0],
                    "Sample proposed change for the panel test.",
                    "A person must sign this before the rule runs again."]), ct[:600])
                for d in page.locator("#ly-reader details").all():
                    d.evaluate("d => d.open = true")
                ev = page.locator("#ly-reader .tw-agent-evidence").all_inner_texts()
                check("evidence lines name the tool call and its arguments", len(ev) == 3 and
                      any(e.startswith("twin_trace(as_of=%s, lots=%s, run=%s): Sample evidence" % (AT, lots[0], RUN))
                          for e in ev) and any(e.startswith("twin_scope(") for e in ev), ev)
                over = page.evaluate("""() => { const out = [];
                  for (const [root, box] of [['#ly-reader-body', '#ly-reader'], ['#ly-s-found .tw-agents', '#simdrawer']]) {
                    const r = document.querySelector(box).getBoundingClientRect();
                    for (const e of [document.querySelector(root), ...document.querySelectorAll(root + ' *')])
                      if (e.getClientRects().length && (e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflowX !== 'visible'
                        || e.getBoundingClientRect().right > r.right + 1)) out.push(e.className || e.tagName) }
                  return out }""")
                check("no text overflows the reader or the sheet", not over, over[:5])
                page.screenshot(path=str(OUT / "page-agents.png"))
                page.locator("#ly-reader").screenshot(path=str(OUT / "reader-agents.png"))
                page.keyboard.press("Escape")
                page.locator("#simdrawer").screenshot(path=str(OUT / "case-panel-agents.png"))
                page.locator("#ly-marks").screenshot(path=str(OUT / "legend.png"))
                jump(page, BEFORE)
                hidden = page.evaluate("() => ({runs: (TWIN.agentRuns||[]).length,"
                                       " drawn: document.querySelectorAll('.tw-agent-run, .ly-agent[data-run]').length})")
                check("before the alarm no agent run is read or drawn", hidden == {"runs": 0, "drawn": 0}, hidden)
                jump(page, AT)
                found()
                check("back at 15:00 both runs return (the newest on the line, the earlier one in the reader)",
                      page.evaluate("() => (TWIN.agentRuns||[]).length") == 2 and page.locator(".ly-agent[data-run]").count() == 1
                      and "Earlier runs (1)" in reader_of())
                check("no page error or console error", not errors, errors[:10])
            finally:
                browser.close()
    finally:
        server.terminate()
        server.wait(timeout=30)
    with socket.socket() as s:
        free = s.connect_ex(("127.0.0.1", _support.PORT)) != 0
    check("port %d closed after the check" % _support.PORT, free)
    (OUT / "panel-evidence.json").write_text(json.dumps(CHECKS, indent=2) + "\n", encoding="utf-8")
    failed = [c["check"] for c in CHECKS if not c["pass"]]
    print("PANEL CHECKS:", len(CHECKS) - len(failed), "passed,", len(failed), "failed")
    return not failed


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
