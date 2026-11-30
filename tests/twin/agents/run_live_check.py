"""The case panel's "Run again live" lines, the clock while an agent reads, and two page fixes of the security
review (M1: the address never advances a run; M2: the Confirm dialog of a lab e-mail shows the e-mail), in a
scripted browser.

    python -B tests/twin/agents/run_live_check.py --base http://127.0.0.1:8840 [--out tests/_out/lane-page1]

Needs a twin server already running on --base (it starts none and calls no model). It creates a fresh run with
alarm A (about 20 to 40 s), records hand-made agent runs through the real API (every text invented), and MOCKS
/api/agent-jobs and, for M2 only, the GET of /api/inbox with page.route: the job server is not needed.
Prints PASS/FAIL lines and RESULT run_live ran=N failed=M. Python Playwright, Chromium, headless, 1600x1000.
"""
import argparse
import json
from pathlib import Path
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "page"))   # tests/twin/page: the helpers of the layout switch
import _page  # noqa: E402

AT = "2026-11-03T15:00"
LATER = "2026-11-03T16:00"
BEFORE = "2026-11-03T14:30"
SAMPLE = "S-26-1159"
CHECKS = []


def check(name, ok, detail=None):
    CHECKS.append({"check": name, "pass": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + ("" if ok or detail is None else " | " + json.dumps(detail)[:400]), flush=True)


def call(base, method, endpoint, body=None, **params):
    url = base + "/api/" + endpoint + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.loads(r.read())["data"]


def agent_run(run, case_id, lots, rid, agent, model):
    return {"run": run, "as_of": AT, "agent_run": {
        "agent_run_id": rid, "agent": agent, "case_id": case_id, "status": "completed",
        "runner": "run-live check (no model called)", "provider": "none", "model": model,
        "system": "Sample system text for the run-live check.", "prompt": "Sample prompt for the run-live check.",
        "answer": "Sample answer for the run-live check.", "input_tokens": 1000, "output_tokens": 50, "cost": None,
        "cost_note": "Sample cost note for the run-live check.", "wall_started": "2026-11-16T10:00:00Z", "wall_seconds": 1.0,
        "tool_calls": [{"seq": 1, "tool": "twin_scope", "args": {"run": run, "as_of": AT, "trigger": SAMPLE},
                        "answer": "Sample answer for the run-live check."}],
        "refused": [],
        "findings": [{"kind": "finding", "title": "Sample finding of " + model, "text": "Invented text for the run-live check.",
                      "lots": lots[:1], "evidence": [{"seq": 1, "record": "Sample evidence for the run-live check"}],
                      "proposed_change": None}]}}


MAIL = ("From: lab@example.invalid\nSubject: Result for slicer swab\n\nSample S-26-1159 (blade, slicer 3): "
        "Listeria monocytogenes detected.\nSynthetic text for the run-live check.")


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--base", default="http://127.0.0.1:8840")
    p.add_argument("--out", default="tests/_out/lane-page1")
    a = p.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    base = a.base
    run = "lp1-" + time.strftime("%m%d-%H%M%S")
    t0 = time.monotonic()
    call(base, "POST", "runs", {"run": run, "as_of": AT})
    intake = call(base, "POST", "intake", {"run": run, "as_of": AT, "email": "Sample: %s\nResult: detected\n"
                                           "Report: Synthetic lab report: Listeria monocytogenes detected." % SAMPLE})
    case_id = (intake.get("cases") or call(base, "GET", "cases", run=run, as_of=AT)["cases"])[0]["case_id"]
    lots = call(base, "GET", "scope", run=run, as_of=AT, trigger=SAMPLE)["affected"]
    call(base, "POST", "agent-runs", agent_run(run, case_id, lots, "AR-live-check-1", "lot-scoping", "sample-model-recorded"))
    print("run %s with case %s ready in %.0f s" % (run, case_id, time.monotonic() - t0), flush=True)

    # the mock of the job server: a mode and a flag the steps below set
    mock = {"mode": "none", "finish": False, "gets": 0, "posts": 0, "second_posted": False}

    def job(agent, state="running", ok=None, reason=None, seconds=3):
        return {"run": run, "agent": agent, "case_id": case_id, "state": state, "ok": ok, "reason": reason,
                "started_wall": "2026-11-16T10:00:00Z", "ended_wall": None if state == "running" else "2026-11-16T10:00:30Z",
                "seconds": seconds}

    def jobs_route(route):
        req = route.request
        if req.method == "POST":
            mock["posts"] += 1
            m = mock["mode"]
            if m == "503":
                return route.fulfill(status=503, content_type="application/json",
                                     body=json.dumps({"error": "The agents are not installed on this server."}))
            if m == "409":
                return route.fulfill(status=409, content_type="application/json",
                                     body=json.dumps({"error": "Another agent is reading this run; try again when it has ended."}))
            agent = json.loads(req.post_data or "{}").get("agent")
            mock["agent"] = agent
            return route.fulfill(status=202, content_type="application/json", body=json.dumps({"job": job(agent, seconds=0)}))
        mock["gets"] += 1
        m = mock["mode"]
        if m in ("none", "503", "409"):
            body = {"job": None, "busy": False}
        elif not mock["finish"]:
            body = {"job": job(mock.get("agent", "lot-scoping")), "busy": True}
        elif m == "ok":
            if not mock["second_posted"]:
                call(base, "POST", "agent-runs", agent_run(run, case_id, lots, "AR-live-check-2", "lot-scoping", "sample-model-live"))
                mock["second_posted"] = True
            body = {"job": job("lot-scoping", "ended", True), "busy": False}
        else:
            body = {"job": job(mock.get("agent"), "ended", False, "The model did not answer within ten minutes."), "busy": False}
        return route.fulfill(status=200, content_type="application/json", body=json.dumps(body))

    requests, errors = [], []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, args=_page.CHROMIUM)
        try:
            page = browser.new_page(viewport={"width": 1600, "height": 1000})
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text + " @ " + (m.location or {}).get("url", ""))
                    if m.type == "error" and "/api/agent-jobs" not in (m.location or {}).get("url", "")
                    and not ("status of 503" in m.text or "status of 409" in m.text) else None)
            page.on("request", lambda r: requests.append((r.method, r.url[len(base):])))
            page.route("**/api/agent-jobs*", jobs_route)

            def ready(at):
                page.wait_for_function("at => window.TWIN && TWIN.ready && !TWIN.busy && TWIN.as_of===at", arg=at, timeout=300000)
                page.wait_for_timeout(600)

            def posted(path):
                return [u for m, u in requests if m == "POST" and u.startswith(path)]

            def block():
                """The agents' block: the lines of the sheet "What was found" (one per agent)."""
                _page.sheet(page, "found")
                return page.locator("#ly-s-found .ly-agents").first

            def reader():
                """The reader of Lot Scoping's latest run (today's markup of the run, "Run again live")."""
                _page.sheet(page, "found")
                if page.locator("#ly-reader").is_hidden():
                    page.click('.ly-agent[data-agent="lot-scoping"] .ly-agent-read')
                    page.wait_for_selector("#ly-reader", state="visible", timeout=10000)
                return page.locator("#ly-reader")

            def go_by_slider(at):
                """Look at another time without the Jump button (it is off while an agent reads): the slider."""
                page.evaluate("""at => {const s = document.getElementById('simsl'); s.value = Math.round(TWIN.lib.twMinute(at) / 5) * 5;
                  s.dispatchEvent(new Event('input', {bubbles: true}))}""", at)

            def controls():
                return page.evaluate("""() => ({play: document.getElementById('simplay').disabled,
                  speed: [...document.querySelectorAll('#simspd button')].every(b => b.disabled),
                  h1: document.querySelector('#simjmp [data-j="h1"]').disabled,
                  h72: document.querySelector('#simjmp [data-j="h72"]').disabled,
                  note: (document.getElementById('twa-clock') || {}).hidden === false ? document.getElementById('twa-clock').textContent : ''})""")

            page.goto(_page.with_layout(base + "/twin.html?run=%s&as_of=%s&panel=alarm" % (run, AT)))
            ready(AT)
            block()
            # Lot Scoping has a run: its line shows "Read"; "Run again live" is in the reader (today's element). Root-Cause has none: "Run live" in its line.
            ls_line = page.locator('#ly-s-found .ly-agent[data-agent="lot-scoping"]')
            check_read = ls_line.locator(".ly-agent-read").count() == 1 and ls_line.locator(".ly-agent-read").inner_text() == "Read"
            reader()
            b1 = page.locator('#ly-reader [data-twa-run="lot-scoping"]')
            b2 = page.locator('#ly-s-found [data-twa-run="root-cause"]')
            check("one button per startable agent: Lot Scoping 'Run again live' (one run recorded; its line says 'Read', the button is in the reader), Root-Cause 'Run live'",
                  check_read and b1.count() == 1 and b2.count() == 1 and b1.inner_text() == "Run again live" and b2.inner_text() == "Run live"
                  and page.locator('[data-twa-run="lot-scoping"]').count() == 1, [check_read, b1.count(), b2.count()])
            check("no later agents shown yet (Regulatory Notification, Recall Coordination)",
                  "Regulatory" not in block().inner_text() and "Recall Coordination" not in block().inner_text())
            check("nothing is posted to /api/agent-jobs on load", not posted("/api/agent-jobs"), posted("/api/agent-jobs"))
            check("on load the page only asks the job's state (GET)", mock["gets"] >= 1, mock["gets"])
            page.locator("#simdrawer").screenshot(path=str(out / "run-live-idle.png"))

            # ---- a run that ends well
            mock.update(mode="ok", finish=False)
            n_get = mock["gets"]
            b1.click()
            page.wait_for_selector('[data-twa-state="running"]', timeout=10000)
            page.wait_for_timeout(1300)
            line = page.locator('#ly-s-found [data-twa-state="running"]').first
            text = line.inner_text()
            check("after the click: the reading line with the agent mark and a seconds counter",
                  "The agent is reading the records" in text and line.locator(".tw-mark.agent").count() == 1
                  and "~ Proposed by an agent" in text and any(ch.isdigit() for ch in text), text)
            check("exactly one POST to /api/agent-jobs, with run, as_of, agent and case",
                  mock["posts"] == 1 and len(posted("/api/agent-jobs")) == 1, mock["posts"])
            c = controls()
            check("while running: Play, speed, +1 h and +72 h are disabled, with the line saying why (the note sits beside the clock, in #ly-clocknote)",
                  c["play"] and c["speed"] and c["h1"] and c["h72"]
                  and c["note"] == "An agent is reading the records at this clock; the clock waits."
                  and page.locator("#ly-clocknote #twa-clock").is_visible(), c)
            other = page.locator('[data-twa-run="root-cause"]')
            check("while running: the other agent's button is disabled", other.count() == 1 and other.is_disabled())
            over = page.evaluate("""() => { const box = document.getElementById('simdrawer').getBoundingClientRect();
              return {drawer: Math.round(box.width),
                over: [...document.querySelectorAll('#ly-s-found .ly-agent, #ly-s-found .ly-agent *')].filter(e => e.getBoundingClientRect().right > box.right + 1)
                  .map(e => e.className || e.tagName)} }""")
            check("the lines fit inside the box of the drawer (%d px wide)" % over["drawer"], not over["over"], over)
            page.locator("#simdrawer").screenshot(path=str(out / "run-live-running.png"))
            page.wait_for_timeout(2500)
            check("the page asks the job's state about every 2 s", mock["gets"] - n_get >= 2, mock["gets"] - n_get)
            # forward is held, no advance; back is allowed without an advance
            adv = len(posted("/api/advance"))
            # The clock's box: on the new layout its button Jump is DISABLED while an agent reads (the reason in its title) and the
            # note beside the clock says why; a forced click on it (as the old script's plain click) still posts nothing.
            page.click("#ly-clock")
            page.wait_for_function("() => document.querySelector('#ly-clock').getAttribute('aria-expanded') === 'true'", timeout=5000)
            page.fill("#twin-jump", LATER)
            go_off = page.evaluate("() => ({disabled: document.getElementById('twin-go').disabled, title: document.getElementById('twin-go').title})")
            page.click("#twin-go", force=True)
            page.wait_for_timeout(1500)
            check("while running: Jump forward is held (button off with its reason, the note beside the clock, no POST advance, clock stays)",
                  len(posted("/api/advance")) == adv and page.evaluate("TWIN.as_of") == AT and go_off["disabled"]
                  and go_off["title"] == "An agent is reading the records at this clock; the clock waits."
                  and page.locator("#ly-clocknote").inner_text().strip() == "An agent is reading the records at this clock; the clock waits.",
                  [page.evaluate("TWIN.as_of"), go_off])
            page.keyboard.press("Escape")
            # looking back is still allowed while an agent reads: the box's button is off for every date, so the slider does it
            go_by_slider(BEFORE)
            ready(BEFORE)
            check("while running: going back to look is allowed and posts no advance (by the slider: the button is off on the new layout)",
                  len(posted("/api/advance")) == adv and page.evaluate("TWIN.as_of") == BEFORE)
            go_by_slider(AT)
            ready(AT)
            # the typed path too: the date typed in the clock's box and Jump, as a person does (today's script did this)
            page.click("#ly-clock")
            page.wait_for_function("() => document.querySelector('#ly-clock').getAttribute('aria-expanded') === 'true'", timeout=5000)
            page.fill("#twin-jump", BEFORE)
            typed_off = page.evaluate("() => document.getElementById('twin-go').disabled")
            if not typed_off:
                page.click("#twin-go")
            else:
                page.press("#twin-jump", "Enter")      # Enter clicks the button: nothing happens when it is off
            page.wait_for_timeout(2500)
            typed_at = page.evaluate("TWIN.as_of")
            check("while running: going back to look is allowed by the typed date and Jump too, and posts no advance",
                  typed_at == BEFORE and len(posted("/api/advance")) == adv, [typed_at, "button off" if typed_off else "button on"])
            page.keyboard.press("Escape")
            if typed_at != BEFORE:
                page.evaluate("() => { const j = document.getElementById('twin-jump'); j.value = ''}")
            else:
                go_by_slider(AT)
                ready(AT)
            mock["finish"] = True
            page.wait_for_function("document.getElementById('ly-reader-body').textContent.includes('sample-model-live')"
                                   " && !document.querySelector('[data-twa-state=\"running\"]')", timeout=60000)
            page.wait_for_timeout(800)
            # the reader shows today's markup of the newest run; the earlier run is kept under "Earlier runs" and opens in the same reader
            first = page.locator("#ly-reader-body .tw-agent-run").first.inner_text()
            page.locator("#ly-reader-body .ly-rd-others summary").click()
            page.locator("#ly-reader-body .ly-rd-other").first.click()
            page.wait_for_function("document.getElementById('ly-reader-body').textContent.includes('sample-model-recorded')", timeout=10000)
            second = page.locator("#ly-reader-body .tw-agent-run").first.inner_text()
            check("ended ok: the new run is shown first, the earlier one kept below, each with time, model, readings, tokens",
                  "sample-model-live" in first and "sample-model-recorded" in second
                  and all(s in first and s in second for s in ["Recorded at 3 Nov 15:00", "1 record readings", "tokens in 1000, out 50"])
                  and "sample-model-live" in page.locator('#ly-s-found .ly-agent[data-agent="lot-scoping"]').inner_text(),
                  [first[:200], second[:200]])
            page.locator("#ly-reader-body .ly-rd-others summary").click()
            page.locator("#ly-reader-body .ly-rd-other").first.click()
            page.wait_for_function("document.getElementById('ly-reader-body').textContent.includes('sample-model-live')", timeout=10000)
            c = controls()
            check("after the end: the clock controls are enabled again and the line is gone",
                  not (c["play"] or c["speed"] or c["h1"] or c["h72"]) and not c["note"], c)
            page.locator("#simdrawer").screenshot(path=str(out / "run-live-new-run.png"))

            # ---- a run that fails
            mock.update(mode="fail", finish=False)
            b2.click()
            page.wait_for_selector('[data-twa-state="running"]', timeout=10000)
            mock["finish"] = True
            page.wait_for_selector("#ly-s-found .twa-msg", timeout=20000)
            msg = page.locator("#ly-s-found .twa-msg").first.inner_text()
            check("ended with a failure: the server's reason sentence, nothing else",
                  msg == "The model did not answer within ten minutes.", msg)

            # ---- 503 and 409 on the POST
            reader()                      # the reader of Lot Scoping (reopened when it is not there)
            mock.update(mode="503", finish=False)
            b1.click()
            page.wait_for_function("[...document.querySelectorAll('.twa-msg')].some(e => e.textContent.includes('not installed'))", timeout=10000)
            check("503: the server's message beside the button",
                  "The agents are not installed on this server." in page.locator('#ly-reader [data-twa-line^="lot-scoping"]').inner_text())
            mock.update(mode="409")
            b1.click()
            page.wait_for_function("[...document.querySelectorAll('.twa-msg')].some(e => e.textContent.includes('Another agent'))", timeout=10000)
            check("409: the server's message beside the button",
                  "Another agent is reading this run" in page.locator('#ly-reader [data-twa-line^="lot-scoping"]').inner_text())

            # ---- reload while a job runs: the page resumes it
            mock.update(mode="ok", finish=False, agent="lot-scoping", second_posted=True)
            posts_before = mock["posts"]
            page.reload()
            ready(AT)
            _page.sheet(page, "found")
            page.wait_for_selector('[data-twa-state="running"]', timeout=10000)
            c = controls()
            check("reload during a running job: the reading line and the held clock come back, nothing posted",
                  c["play"] and c["note"] and mock["posts"] == posts_before, c)
            mock["finish"] = True
            page.wait_for_function("!document.querySelector('[data-twa-state=\"running\"]')", timeout=20000)
            check("after the resumed job ends, the controls are enabled", not controls()["play"])

            # ---- M2: the Confirm dialog of a lab e-mail shows the e-mail (inbox GET mocked, no model)
            def inbox_route(route):
                if route.request.method != "GET":
                    return route.continue_()
                mail = {"message_id": "MAIL-LIVE-1", "received_at": AT, "state": "proposed", "email": MAIL,
                        "proposal": {"sample_id": SAMPLE, "verdict": "detected", "confidence": "high", "proposed_at": AT,
                                     "reason": "Invented reason for the run-live check.", "sample_quote": "Sample S-26-1159",
                                     "verdict_quote": "Listeria monocytogenes detected", "conflicts": [], "candidates": []},
                        "decision": None, "unconfirmed_positive": None}
                route.fulfill(status=200, content_type="application/json",
                              body=json.dumps({"synthetic": True, "run": run, "as_of": AT, "data": [mail]}))
            page.route("**/api/inbox?*", inbox_route)
            _page.sheet(page, "found")
            _page.more(page, "#twin-retry")
            page.keyboard.press("Escape")             # More stays open after Refresh records
            page.wait_for_selector('[data-g1-confirm="MAIL-LIVE-1"]', timeout=120000)
            page.wait_for_function("!TWIN.busy", timeout=120000)
            page.click('[data-g1-confirm="MAIL-LIVE-1"]')
            page.wait_for_selector("#g1-dialog[open]", timeout=20000)
            seen = page.evaluate("""() => {const m = document.getElementById('g1-mail'), v = document.getElementById('g1-verdict');
              const r = m.getBoundingClientRect();
              return {text: m.textContent, visible: r.height > 20 && getComputedStyle(m).display !== 'none', inDetails: !!m.closest('details'),
                above: r.bottom <= v.getBoundingClientRect().top, verdictDisabled: v.disabled}}""")
            check("M2: the dialog shows the e-mail text unfolded, above the pre-filled verdict",
                  seen["text"] == MAIL and seen["visible"] and not seen["inDetails"] and seen["above"], seen)
            check("M2: who decides is unchanged (Confirm keeps the agent's verdict greyed)", seen["verdictDisabled"])
            page.locator("#g1-dialog").screenshot(path=str(out / "m2-confirm-dialog.png"))
            page.click("#g1-cancel")
            page.unroute("**/api/inbox?*")

            # ---- M1: a later as_of in the address posts no advance; Jump does
            mock.update(mode="none")
            page2 = browser.new_page(viewport={"width": 1600, "height": 1000})
            req2 = []
            page2.on("pageerror", lambda e: errors.append(str(e)))
            page2.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page2.on("request", lambda r: req2.append((r.method, r.url[len(base):])))
            page2.route("**/api/agent-jobs*", jobs_route)
            page2.goto(_page.with_layout(base + "/twin.html?run=%s&as_of=%s&panel=alarm&speed=360" % (run, LATER)))
            page2.wait_for_function("at => window.TWIN && TWIN.ready && !TWIN.busy && TWIN.as_of===at", arg=AT, timeout=300000)
            page2.wait_for_timeout(2500)
            adv2 = [u for m, u in req2 if m == "POST" and u.startswith("/api/advance")]
            note = page2.locator("#twa-ask")
            check("M1: a later as_of in the address posts no /api/advance; the page reads at the run's clock",
                  not adv2 and page2.evaluate("TWIN.as_of") == AT, adv2)
            check("M1: the line names the asked time and the run's clock",
                  note.count() == 1 and note.inner_text() ==
                  "This link asks for 3 Nov 16:00; the run's clock is at 3 Nov 15:00. Press Jump to move the run there.",
                  note.inner_text() if note.count() else None)
            box_words = page2.evaluate("""() => ({inNote: !!document.querySelector('#ly-clocknote #twa-ask'),
              title: (document.querySelector('#ly-clockbox h4') || {}).textContent, button: document.getElementById('twin-go').textContent})""")
            check("M1: the line sits beside the clock and its words are those of the clock's box (titled 'Go to a date and hour', button 'Jump')",
                  box_words == {"inNote": True, "title": "Go to a date and hour", "button": "Jump"}, box_words)
            check("M1: speed in the address does not play a run", page2.locator("#simplay").inner_text() == "Play")
            page2.screenshot(path=str(out / "m1-line.png"))
            page2.click("#ly-clock")
            page2.click("#twin-go")
            page2.wait_for_function("at => TWIN.ready && !TWIN.busy && TWIN.as_of===at", arg=LATER, timeout=300000)
            adv2 = [u for m, u in req2 if m == "POST" and u.startswith("/api/advance")]
            check("M1: a click on Jump advances the run (one POST advance) and the line goes",
                  len(adv2) == 1 and page2.locator("#twa-ask").count() == 0, adv2)
            page2.close()
            check("no page error or console error (mocked 409/503 answers of agent-jobs excepted)", not errors, errors[:6])
        finally:
            browser.close()
    (out / "run-live-evidence.json").write_text(json.dumps(CHECKS, indent=2) + "\n", encoding="utf-8")
    failed = [c for c in CHECKS if not c["pass"]]
    print("RESULT run_live ran=%d failed=%d" % (len(CHECKS), len(failed)))
    return not failed


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
