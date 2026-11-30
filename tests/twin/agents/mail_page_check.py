"""Task 4B/4C of issue #62: the head of the block "Laboratory e-mails" ("Check the laboratory mail") and the buttons
"Confirm the match and start the investigation" / "Confirm the match only", in a scripted browser.

    python -B tests/twin/agents/mail_page_check.py --base http://127.0.0.1:8840 [--out tests/_out/mail_page]

Needs a twin server already running on --base (it starts none and calls no model). It creates a fresh run with alarm A
(a case from a direct intake of S-26-1159), posts free-text e-mails (every text invented) and records hand-made Quality
Signal proposals through the real API. /api/agent-jobs (GET, POST, stop) is MOCKED with page.route; /api/actions and
/api/inbox go to the real server, except where a route forces a refusal (said in the check). Written from the contract of
the page's behaviour: the elements are found by id.
Prints PASS/FAIL lines and RESULT mail_page ran=N failed=M. Python Playwright, Chromium, headless, 1600x1000.
"""
import argparse
import json
from pathlib import Path
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "page"))   # tests/twin/page: the helpers of the layout switch
import _page  # noqa: E402

AT = "2026-11-03T15:00"
CHECKS = []

NONE_WAIT = "No laboratory e-mail waits for a match at the run's clock."
BUSY = "Another agent is reading this run; try again when it has ended."
NOT_INSTALLED = "The agents are not installed on this server."
STOP_SAID = "Stop sentence of the server for the page check: no further e-mail is read."
STOPPED_REASON = "The check of the laboratory mail was stopped."
DONE_REASON = "The laboratory mail was checked: 2 e-mail(s) read."
START_NOTE = "Confirming registers the result, opens the case and holds our own stock at once."
CLOCK_NOTE = "An agent is reading the records at this clock; the clock waits."
WORDS = {"next": "waits its turn", "running": "being read now", "proposed": "a match is proposed",
         "no_match": "no waiting sample fits", "failed": "the reading failed", "no_record": "the reading ended without a record"}
OTHER_STATES = ["skipped", "decided", "stopped", "too_long", "not_started"]
ALL_STATES = ["next", "running", "proposed", "no_match", "failed", "no_record"] + OTHER_STATES


def check(name, ok, detail=None):
    CHECKS.append({"check": name, "pass": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + ("" if ok or detail is None else " | " + json.dumps(detail, default=str)[:600]), flush=True)


def call(base, method, endpoint, body=None, **params):
    url = base + "/api/" + endpoint + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.loads(r.read())["data"]


def mail_record(run, message_id, email, sample, verdict):
    """The smallest Quality Signal record the server accepts for one e-mail (as the stub of the job tests makes it)."""
    # Since issue 121 the server ties a match to the e-mail's own words: the sample quote names the sample, the verdict
    # quote reads as the verdict. Both are words of the e-mails posted below.
    quote = {"detected": "Listeria monocytogenes detected.", "not_detected": "Listeria monocytogenes not detected.",
             "presumptive": "presumptive positive."}[verdict]
    assert quote in email and (not sample or sample in email), (email, sample, verdict)
    finding = {"kind": "proposal" if sample else "finding", "title": "E-mail %s" % message_id, "text": "Invented text for the mail page check.",
               "lots": [], "evidence": [{"seq": 1, "record": "Invented evidence for the mail page check"}],
               "proposed_change": "Confirm the match." if sample else None,
               "match": {"message_id": message_id, "sample_id": sample, "verdict": verdict, "sample_quote": ("sample " + sample) if sample else None,
                         "verdict_quote": quote, "confidence": "low", "reason": "Invented reason for the mail page check.",
                         "conflicts": [], "candidates": []}}
    return {"run": run, "as_of": AT, "agent_run": {
        "agent_run_id": "AR-mailpage-%s-%d" % (message_id, time.time_ns()), "agent": "quality-signal", "case_id": message_id,
        "status": "completed", "runner": "mail page check (no model called)", "provider": "none", "model": "sample-model",
        "system": "Sample system text.", "prompt": "Sample prompt.", "answer": "", "input_tokens": None, "output_tokens": None,
        "cost": None, "cost_note": "No model was called.", "wall_started": "2026-11-18T10:00:00Z", "wall_seconds": 0.0,
        "tool_calls": [{"seq": 1, "tool": "twin_samples", "args": {}, "answer": ""}], "refused": [], "findings": [finding]}}


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--base", default="http://127.0.0.1:8840")
    p.add_argument("--out", default="tests/_out/mail_page")
    a = p.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    base = a.base
    run = "mp-" + time.strftime("%m%d-%H%M%S")
    t0 = time.monotonic()
    call(base, "POST", "runs", {"run": run, "as_of": AT})
    call(base, "POST", "intake", {"run": run, "as_of": AT, "email": "Sample: S-26-1159\nResult: detected\nReport: Synthetic lab report for the mail page check."})
    case0 = call(base, "GET", "cases", run=run, as_of=AT)["cases"][0]["case_id"]
    ids = {}

    def post_mail(key, text):
        ids[key] = call(base, "POST", "inbox", {"run": run, "as_of": AT, "email": text})["message_id"]

    # the e-mails: every one carries a marker, so that the check can tell whether any text of an e-mail strays into the head
    post_mail("P1", "Lab MARK-P1 report: sample S-26-1160 Listeria monocytogenes detected.")          # happy path
    post_mail("P2", "Lab MARK-P2 report: sample S-26-1164 Listeria monocytogenes detected.")          # start-investigation refused
    post_mail("P3", "Lab MARK-P3 report: sample S-26-1179 Listeria monocytogenes detected.")          # chain start refused
    post_mail("P4", "Lab MARK-P4 report: sample S-26-1162 Listeria monocytogenes detected.")          # confirm refused
    post_mail("P5", "Lab MARK-P5 report: sample S-26-1168 Listeria monocytogenes not detected.")      # proposed not_detected
    post_mail("P6", "Lab MARK-P6 report: sample S-26-1172 presumptive positive.")                      # presumptive; confirm only
    post_mail("P7", "Lab MARK-P7 report: no sample number, Listeria monocytogenes detected.")          # no match
    for key, sample, verdict in [("P1", "S-26-1160", "detected"), ("P2", "S-26-1164", "detected"), ("P3", "S-26-1179", "detected"),
                                 ("P4", "S-26-1162", "detected"), ("P5", "S-26-1168", "not_detected"),
                                 ("P6", "S-26-1172", "presumptive"), ("P7", None, "detected")]:
        text = next(m["email"] for m in call(base, "GET", "inbox", run=run, as_of=AT) if m["message_id"] == ids[key])
        call(base, "POST", "agent-runs", mail_record(run, ids[key], text, sample, verdict))
    print("run %s with case %s and 7 proposed e-mails ready in %.0f s" % (run, case0, time.monotonic() - t0), flush=True)

    mock = {"post": "ok", "job": None, "emails": []}
    refuse = {}                       # action -> (status, sentence) forced on POST /api/actions
    calls, errors = [], []

    def make_job(agent, case_id=None, state="running", ok=None, reason=None, emails=None, seconds=3):
        j = {"run": run, "agent": agent, "case_id": case_id, "state": state, "ok": ok, "reason": reason,
             "started_wall": "2026-11-18T10:00:00Z", "ended_wall": None if state == "running" else "2026-11-18T10:00:30Z", "seconds": seconds}
        if emails is not None:
            j["emails"] = emails
        return j

    def reply(route, status, body):
        route.fulfill(status=status, content_type="application/json", body=json.dumps(body))

    def jobs_route(route):
        req = route.request
        if req.method == "POST":
            body = json.loads(req.post_data or "{}")
            m = mock["post"]
            if m == "409none":
                return reply(route, 409, {"error": NONE_WAIT})
            if m == "409busy":
                return reply(route, 409, {"error": BUSY})
            if m == "503":
                return reply(route, 503, {"error": NOT_INSTALLED})
            mail = body.get("agent") == "mail-check"
            mock["job"] = make_job(body.get("agent"), None if mail else body.get("case_id"), emails=mock["emails"] if mail else None)
            return reply(route, 202, {"job": mock["job"]})
        j = mock["job"]
        return reply(route, 200, {"job": j, "busy": bool(j and j["state"] == "running")})

    def stop_route(route):
        reply(route, 200, {"reason": STOP_SAID})

    def actions_route(route):
        req = route.request
        if req.method == "POST":
            action = (json.loads(req.post_data or "{}")).get("action")
            if action in refuse:
                return reply(route, refuse[action][0], {"error": refuse[action][1]})
        return route.continue_()

    def posts(prefix):
        return [c for c in calls if c["path"].startswith(prefix)]

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, args=_page.CHROMIUM)
        try:
            page = browser.new_page(viewport={"width": 1600, "height": 1000})
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text) if m.type == "error"
                    and not ("status of 503" in m.text or "status of 409" in m.text) else None)

            def on_request(r):
                if r.method == "POST":
                    try:
                        body = json.loads(r.post_data or "null")
                    except ValueError:
                        body = r.post_data
                    calls.append({"path": r.url[len(base):].split("?")[0], "body": body})
            page.on("request", on_request)
            page.route("**/api/agent-jobs*", jobs_route)
            page.route("**/api/agent-jobs/stop", stop_route)
            page.route("**/api/actions*", actions_route)

            def ready():
                page.wait_for_function("at => window.TWIN && TWIN.ready && !TWIN.busy && TWIN.as_of===at", arg=AT, timeout=300000)
                page.wait_for_timeout(600)

            def load():
                page.goto(base + "/twin.html?run=%s&as_of=%s&panel=alarm&layout=b" % (run, AT))
                ready()
                _page.sheet(page, "found")

            def controls():
                return page.evaluate("""() => ({play: document.getElementById('simplay').disabled,
                  speed: [...document.querySelectorAll('#simspd button')].every(b => b.disabled),
                  h1: document.querySelector('#simjmp [data-j="h1"]').disabled,
                  h72: document.querySelector('#simjmp [data-j="h72"]').disabled,
                  note: (document.getElementById('twa-clock') || {}).hidden === false ? document.getElementById('twa-clock').textContent : ''})""")

            def head_text():
                return page.locator("#ly-slot-mail .twa-mail").first.inner_text() if page.locator("#ly-slot-mail .twa-mail").count() else ""

            def dialog(button, name="Alex Example", role="QA manager", submit=True):
                _page.sheet(page, "found")
                page.click(button)
                page.wait_for_selector("#g1-dialog[open]", timeout=20000)
                title = page.locator("#g1-title").inner_text()
                if submit:
                    page.fill("#g1-person", name)
                    page.select_option("#g1-role", role)   # review 5F (#122): a list of the roles AP-01 allows
                    page.click("#g1-submit")
                return title

            def inbox_state(key):
                return next(m["state"] for m in call(base, "GET", "inbox", run=run, as_of=AT) if m["message_id"] == ids[key])

            def scenario(label, fn):
                try:
                    fn()
                except Exception as e:      # a scenario that cannot go on is one failure, the next one starts from the page as it is
                    check("%s: the scenario ran to its end" % label, False, repr(e)[:500])
                    try:
                        page.keyboard.press("Escape")
                    except Exception:
                        pass

            # ---------------------------------------------------------------- A. the check of the laboratory mail
            def a_load_and_button():
                load()
                check("no e-mail waits (seven are proposed): no 'Check the laboratory mail' button", page.locator("#twa-mail-check").count() == 0)
                check("nothing is posted to /api/agent-jobs on load", not posts("/api/agent-jobs"), posts("/api/agent-jobs"))
                # two e-mails arrive and wait for a match
                for k, t in (("W1", "Lab MARK-W1 report: sample S-26-1161 Listeria monocytogenes detected. Nothing yet read by an agent."), ("W2", "Lab MARK-W2 report: Listeria monocytogenes detected. Nothing yet read by an agent.")):
                    post_mail(k, t)
                load()
                btn = page.locator("#ly-slot-mail #twa-mail-check")
                check("two e-mails wait: the button 'Check the laboratory mail' shows once, enabled, in the mail head",
                      btn.count() == 1 and btn.inner_text() == "Check the laboratory mail" and btn.is_enabled(),
                      btn.count() and btn.inner_text())
                check("the new layout is on and the mail head is drawn in #ly-slot-mail", _page.layout_on(page) and page.locator("#ly-slot-mail").count() == 1)
                check("still nothing posted to /api/agent-jobs on load", not posts("/api/agent-jobs"), posts("/api/agent-jobs"))
            scenario("A load", a_load_and_button)

            def a_run_and_stop():
                page.evaluate("() => { window.__same_document = 1 }")
                mock.update(post="ok", emails=[{"message_id": "MAIL-%s" % s.upper(), "state": s, "seconds": 1.4 if s not in ("next", "running") else None} for s in ALL_STATES])
                mark = len(calls)
                page.click("#twa-mail-check")
                page.wait_for_selector("#twa-mail-run", timeout=10000)
                page.wait_for_timeout(1500)
                sent = [c for c in calls[mark:] if c["path"].startswith("/api/agent-jobs")]
                check("the click sends exactly one POST /api/agent-jobs, with the body {run, as_of, agent: mail-check} and no case",
                      len(sent) == 1 and sent[0]["path"] == "/api/agent-jobs" and sent[0]["body"] == {"run": run, "as_of": AT, "agent": "mail-check"}, sent)
                line = page.locator("#twa-mail-run")
                text = line.inner_text()
                check("while running: the running line with the agent mark and the seconds, inside #ly-slot-mail",
                      page.locator("#ly-slot-mail #twa-mail-run").count() == 1 and "~ Proposed by an agent" in text and re.search(r"\(\d+ s\)", text) is not None, text)
                check("while running: the button Check is gone and Stop is there", page.locator("#twa-mail-check").count() == 0
                      and page.locator("#twa-mail-stop").count() == 1 and page.locator("#twa-mail-stop").inner_text() == "Stop")
                rows = page.evaluate("""() => [...document.querySelectorAll('.twa-mail-list li[data-twa-mail][data-twa-mail-state]')]
                  .map(li => [li.getAttribute('data-twa-mail'), li.getAttribute('data-twa-mail-state'), li.textContent])""")
                check("one row per e-mail of the job, with its message id and state",
                      [r[1] for r in rows] == ALL_STATES and [r[0] for r in rows] == ["MAIL-%s" % s.upper() for s in ALL_STATES], rows[:3])
                bad = [r for r in rows if r[1] in WORDS and WORDS[r[1]] not in r[2]]
                check("the six states of the contract read in plain words (next, running, proposed, no_match, failed, no_record)", not bad, bad)
                other = [r for r in rows if r[1] in OTHER_STATES]
                check("the five other states (skipped, decided, stopped, too_long, not_started) read as words, not as their codes",
                      len(other) == 5 and all(r[0] in r[2] and ": " in r[2] and "_" not in r[2].split(": ", 1)[1] and r[2].split(": ", 1)[1].strip() != r[1]
                                              for r in other), other)
                c = controls()
                check("while running: Play, speed, +1 h and +72 h are held, with the note beside the clock",
                      c["play"] and c["speed"] and c["h1"] and c["h72"] and c["note"] == CLOCK_NOTE, c)
                other_btns = page.evaluate("() => [...document.querySelectorAll('[data-twa-run]')].map(b => b.disabled)")
                check("while running: the other agent-start buttons are disabled", len(other_btns) >= 2 and all(other_btns), other_btns)
                starts = page.evaluate("() => [...document.querySelectorAll('[data-g1-confirm-start]')].map(b => b.disabled)")
                check("while running: every 'Confirm the match and start the investigation' button is disabled", len(starts) >= 5 and all(starts), starts)
                check("no e-mail text in the mail head while running", "MARK-" not in head_text() and "Listeria" not in head_text(), head_text()[:200])
                page.locator("#simdrawer").screenshot(path=str(out / "mail-running.png"))
                # stop
                mark = len(calls)
                page.click("#twa-mail-stop")
                page.wait_for_selector(".twa-mail-stopmsg", timeout=10000)
                sent = [c for c in calls[mark:] if c["path"].startswith("/api/agent-jobs")]
                check("Stop: exactly one POST /api/agent-jobs/stop with {run}", len(sent) == 1 and sent[0]["path"] == "/api/agent-jobs/stop" and sent[0]["body"] == {"run": run}, sent)
                check("Stop: the server's sentence is shown in .twa-mail-stopmsg, verbatim", page.locator(".twa-mail-stopmsg").first.inner_text() == STOP_SAID,
                      page.locator(".twa-mail-stopmsg").first.inner_text())
                mock["job"] = make_job("mail-check", state="ended", ok=False, reason=STOPPED_REASON,
                                       emails=[{"message_id": "MAIL-A", "state": "stopped", "seconds": 1.0}, {"message_id": "MAIL-B", "state": "next", "seconds": None}])
                page.wait_for_selector("#twa-mail-reason", timeout=15000)
                reason = page.locator("#twa-mail-reason")
                check("ended (stopped): #twa-mail-reason shows the job's reason verbatim, with data-twa-ok false",
                      reason.inner_text() == STOPPED_REASON and reason.get_attribute("data-twa-ok") == "false", [reason.inner_text(), reason.get_attribute("data-twa-ok")])
                page.wait_for_timeout(800)
                c = controls()
                check("ended: the clock controls are free again and the running line is gone",
                      not (c["play"] or c["speed"] or c["h1"] or c["h72"]) and not c["note"] and page.locator("#twa-mail-run").count() == 0, c)
                check("ended: the button Check shows again (two e-mails still wait); no e-mail text in the head",
                      page.locator("#twa-mail-check").count() == 1 and "MARK-" not in head_text(), head_text()[:200])
                check("the page was not reloaded during the run", page.evaluate("() => window.__same_document") == 1)
            scenario("A run and stop", a_run_and_stop)

            def a_run_ends_ok():
                w1, w2 = ids["W1"], ids["W2"]
                mock.update(post="ok", emails=[{"message_id": w1, "state": "next", "seconds": None}, {"message_id": w2, "state": "next", "seconds": None}])
                mark = len(calls)
                page.click("#twa-mail-check")
                page.wait_for_selector("#twa-mail-run", timeout=10000)
                check("a second click sends one more POST (one in this step)", len([c for c in calls[mark:] if c["path"] == "/api/agent-jobs"]) == 1)
                check("the old stop sentence is gone once a new check starts", page.locator(".twa-mail-stopmsg").count() == 0)
                page.evaluate("() => { window.__same_document = 2 }")
                # the agent's records arrive on the real server, then the job ends
                call(base, "POST", "agent-runs", mail_record(run, w1, "Lab MARK-W1 report: sample S-26-1161 Listeria monocytogenes detected. Nothing yet read by an agent.", "S-26-1161", "detected"))
                call(base, "POST", "agent-runs", mail_record(run, w2, "Lab MARK-W2 report: Listeria monocytogenes detected. Nothing yet read by an agent.", None, "detected"))
                mock["job"] = make_job("mail-check", state="ended", ok=True, reason=DONE_REASON,
                                       emails=[{"message_id": w1, "state": "proposed", "seconds": 2.0}, {"message_id": w2, "state": "no_match", "seconds": 2.0}])
                page.wait_for_selector("#twa-mail-reason", timeout=15000)
                reason = page.locator("#twa-mail-reason")
                check("ended (ok): #twa-mail-reason shows the job's reason verbatim, with data-twa-ok true",
                      reason.inner_text() == DONE_REASON and reason.get_attribute("data-twa-ok") == "true", [reason.inner_text(), reason.get_attribute("data-twa-ok")])
                rows = page.evaluate("() => [...document.querySelectorAll('.twa-mail-list li')].map(li => [li.getAttribute('data-twa-mail'), li.getAttribute('data-twa-mail-state'), li.textContent])")
                check("ended: one row per e-mail with its end state in words (a match is proposed; no waiting sample fits)",
                      [r[:2] for r in rows] == [[w1, "proposed"], [w2, "no_match"]] and WORDS["proposed"] in rows[0][2] and WORDS["no_match"] in rows[1][2], rows)
                page.wait_for_selector('[data-g1-mail="%s"][data-g1-state="proposed"] .g1-proposal' % w1, timeout=30000)
                check("ended: the inbox was read again; the new proposal shows without a reload (sample S-26-1161, with the confirm buttons)",
                      page.evaluate("() => window.__same_document") == 2
                      and "S-26-1161" in page.locator('[data-g1-mail="%s"] .g1-proposal' % w1).inner_text()
                      and page.locator('[data-g1-confirm-start="%s"]' % w1).count() == 1
                      and page.locator('[data-g1-mail="%s"][data-g1-state="no_match"]' % w2).count() == 1)
                check("no e-mail waits now: the button Check is gone; no e-mail text in the head",
                      page.locator("#twa-mail-check").count() == 0 and "MARK-" not in head_text(), head_text()[:200])
            scenario("A run ends ok", a_run_ends_ok)

            def a_refusals():
                post_mail("W3", "Lab MARK-W3 report, nothing yet read by an agent.")
                mock["job"] = None
                load()
                for mode, sentence, label in (("409none", NONE_WAIT, "409 (no e-mail waits)"), ("409busy", BUSY, "409 (busy)"), ("503", NOT_INSTALLED, "503")):
                    mock["post"] = mode
                    mark = len(calls)
                    page.click("#twa-mail-check")
                    page.wait_for_selector("#twa-mail-msg", timeout=10000)
                    msg = page.locator("#twa-mail-msg").inner_text()
                    check("refused start, %s: the server's sentence verbatim in #twa-mail-msg, one POST, no running line, the button stays"
                          % label, msg == sentence and len([c for c in calls[mark:] if c["path"] == "/api/agent-jobs"]) == 1
                          and page.locator("#twa-mail-run").count() == 0 and page.locator("#twa-mail-check").count() == 1, msg)
                    page.reload()
                    ready()
                    _page.sheet(page, "found")
            scenario("A refusals", a_refusals)

            def a_reload_while_running():
                mock.update(post="ok")
                mock["job"] = make_job("mail-check", emails=[{"message_id": ids["W3"], "state": "running", "seconds": 1.0}])
                mark = len(calls)
                page.reload()
                ready()
                _page.sheet(page, "found")
                page.wait_for_selector("#twa-mail-run", timeout=15000)
                c = controls()
                rows = page.locator('.twa-mail-list li[data-twa-mail-state="running"]').count()
                check("reload while a mail job runs: the running line (with its row) and the held clock come back, nothing is posted",
                      c["play"] and c["note"] == CLOCK_NOTE and rows == 1 and not [x for x in calls[mark:] if x["path"].startswith("/api/agent-jobs")],
                      [c, rows, calls[mark:]])
                mock["job"] = make_job("mail-check", state="ended", ok=False, reason="The reading failed for the page check.",
                                       emails=[{"message_id": ids["W3"], "state": "failed", "seconds": 1.0}])
                page.wait_for_selector("#twa-mail-reason", timeout=15000)
                check("after the resumed job ends its reason is shown verbatim and the clock is free",
                      page.locator("#twa-mail-reason").inner_text() == "The reading failed for the page check." and not controls()["play"])
                mock["job"] = None
            scenario("A reload", a_reload_while_running)

            # ---------------------------------------------------------------- B. the confirm buttons
            def b_buttons():
                mock["job"] = None
                load()
                _page.sheet(page, "found")
                bad = []
                for k in ("P1", "P2", "P3", "P4", "P6"):
                    m = '[data-g1-mail="%s"]' % ids[k]
                    s, o, cr, note = (page.locator("%s %s" % (m, x)) for x in ("[data-g1-confirm-start]", "[data-g1-confirm]", "[data-g1-correct]", ".g1-start-note"))
                    if not (s.count() == 1 and s.inner_text() == "Confirm the match and start the investigation" and s.is_enabled()
                            and o.count() == 1 and o.inner_text() == "Confirm the match only" and cr.count() == 1 and cr.inner_text() == "Correct"
                            and note.count() == 1 and note.inner_text() == START_NOTE):
                        bad.append(k)
                check("detected or presumptive proposal (P1 to P4, P6): start, 'Confirm the match only', Correct and the note, exactly", not bad, bad)
                m5, m7 = '[data-g1-mail="%s"]' % ids["P5"], '[data-g1-mail="%s"]' % ids["P7"]
                check("proposed not_detected: the old buttons only (a single 'Confirm', 'Correct'), no start button, no note",
                      page.locator(m5 + " [data-g1-confirm]").count() == 1 and page.locator(m5 + " [data-g1-confirm]").inner_text() == "Confirm"
                      and page.locator(m5 + " [data-g1-correct]").inner_text() == "Correct"
                      and page.locator(m5 + " [data-g1-confirm-start]").count() == 0 and page.locator(m5 + " .g1-start-note").count() == 0)
                check("no match: no confirm and no start button, only Correct, no note",
                      page.locator(m7 + " [data-g1-confirm]").count() == 0 and page.locator(m7 + " [data-g1-confirm-start]").count() == 0
                      and page.locator(m7 + " [data-g1-correct]").count() == 1 and page.locator(m7 + " .g1-start-note").count() == 0)
                page.screenshot(path=str(out / "confirm-buttons.png"))
            scenario("B buttons", b_buttons)

            def settle():
                page.wait_for_function("() => !document.getElementById('g1-dialog').open", timeout=120000)
                ready()
                _page.sheet(page, "found")

            def b_confirm_refused():
                sentence = "Sentence of the server for a refused confirmation."
                refuse["confirm_match"] = (409, sentence)
                mark = len(calls)
                title = dialog('[data-g1-confirm-start="%s"]' % ids["P4"])
                page.wait_for_function("() => document.getElementById('g1-error').textContent.length > 0", timeout=60000)
                err = page.locator("#g1-error").inner_text()
                since = calls[mark:]
                check("the start dialog's title ends 'and start the investigation'", title.endswith(" and start the investigation"), title)
                check("confirm refused: the error in the dialog starts 'Nothing was recorded and the investigation was not started: ' and carries the server's sentence",
                      err == "Nothing was recorded and the investigation was not started: " + sentence, err)
                check("confirm refused: one POST /api/actions (confirm_match) and nothing further (no start-investigation, no agent-jobs)",
                      [(c["path"], (c["body"] or {}).get("action")) for c in since] == [("/api/actions", "confirm_match")], since)
                check("confirm refused: the dialog stays open", page.evaluate("() => document.getElementById('g1-dialog').open"))
                page.click("#g1-cancel")
                refuse.clear()
            scenario("B confirm refused", b_confirm_refused)

            def b_start_refused():
                sentence = "Sentence of the server for a refused start of the investigation."
                refuse["start-investigation"] = (409, sentence)
                mark = len(calls)
                dialog('[data-g1-confirm-start="%s"]' % ids["P2"])
                page.wait_for_selector("#g1-start-msg", timeout=120000)
                settle()
                msg = page.locator("#g1-start-msg").inner_text()
                since = calls[mark:]
                check("start-investigation refused: the order of calls is confirm_match then start-investigation, and no agent-jobs POST",
                      [(c["path"], (c["body"] or {}).get("action")) for c in since] == [("/api/actions", "confirm_match"), ("/api/actions", "start-investigation")], since)
                check("start-investigation refused: the message says the match is confirmed and the case open, and carries the server's sentence",
                      msg.startswith("The match is confirmed and case CASE/S-26-1164 is open. The start of the investigation was not recorded:") and sentence in msg, msg)
                check("start-investigation refused: the confirmation itself stands (the e-mail is confirmed on the server)", inbox_state("P2") == "confirmed", inbox_state("P2"))
                refuse.clear()
            scenario("B start refused", b_start_refused)

            def b_chain_refused():
                mock["post"] = "409busy"
                mark = len(calls)
                dialog('[data-g1-confirm-start="%s"]' % ids["P3"])
                page.wait_for_selector("#g1-start-msg", timeout=120000)
                settle()
                msg = page.locator("#g1-start-msg").inner_text()
                since = calls[mark:]
                check("chain start refused: the order of calls is confirm_match, start-investigation, then the refused agent-jobs POST",
                      [(c["path"], (c["body"] or {}).get("action") or (c["body"] or {}).get("agent")) for c in since]
                      == [("/api/actions", "confirm_match"), ("/api/actions", "start-investigation"), ("/api/agent-jobs", "incident-run")], since)
                check("chain start refused: the message says the match is confirmed and the start recorded, and the investigation did not start, with the server's sentence",
                      msg == "The match is confirmed and the start of the investigation of case CASE/S-26-1179 is recorded. The investigation did not start: " + BUSY, msg)
                decided = [d for d in call(base, "GET", "decisions", run=run, as_of=AT) if d.get("action") == "start-investigation" and d.get("target") == "CASE/S-26-1179"]
                check("chain start refused: the start of the investigation is recorded on the server, in the person's name", len(decided) == 1 and decided[0].get("name") == "Alex Example", decided)
                mock["post"] = "ok"
            scenario("B chain refused", b_chain_refused)

            def b_happy():
                mock["post"] = "ok"
                mark = len(calls)
                title = dialog('[data-g1-confirm-start="%s"]' % ids["P1"], name="Sam Sample", role="QA manager")
                page.wait_for_selector("#g1-start-msg", timeout=120000)
                page.wait_for_function("() => !document.getElementById('g1-dialog').open", timeout=120000)
                msg = page.locator("#g1-start-msg").inner_text()
                since = calls[mark:]
                check("happy path: the dialog's title ends 'and start the investigation'", title.endswith(" and start the investigation"), title)
                kinds = [(c["path"], (c["body"] or {}).get("action") or (c["body"] or {}).get("agent")) for c in since]
                check("happy path: three calls in order: confirm_match, start-investigation, agent-jobs incident-run",
                      kinds == [("/api/actions", "confirm_match"), ("/api/actions", "start-investigation"), ("/api/agent-jobs", "incident-run")], kinds)
                if len(since) == 3:
                    c1, c2, c3 = (c["body"] for c in since)
                    check("happy path: confirm_match names the message, the sample, the verdict, the person and a request id",
                          c1.get("target") == ids["P1"] and c1.get("sample") == "S-26-1160" and c1.get("verdict") == "detected" and c1.get("name") == "Sam Sample"
                          and c1.get("role") == "QA manager" and c1.get("run") == run and c1.get("as_of") == AT and c1.get("request_id"), c1)
                    check("happy path: start-investigation targets CASE/S-26-1160 with the same name and role",
                          c2.get("target") == "CASE/S-26-1160" and c2.get("name") == "Sam Sample" and c2.get("role") == "QA manager"
                          and c2.get("run") == run and c2.get("as_of") == AT, c2)
                    check("happy path: the job incident-run is started for that case, body {run, as_of, agent, case_id}",
                          c3 == {"run": run, "as_of": AT, "agent": "incident-run", "case_id": "CASE/S-26-1160"}, c3)
                else:
                    for n in ("confirm_match carries the person and the sample", "start-investigation carries the case and the person", "incident-run body"):
                        check("happy path: " + n, False, len(since))
                check("happy path: #g1-start-msg says the match is confirmed, the start recorded and the investigation started",
                      msg == "The match is confirmed, the start of the investigation of case CASE/S-26-1160 is recorded, and the investigation has started.", msg)
                page.screenshot(path=str(out / "confirm-and-start.png"))
            scenario("B happy path", b_happy)

            def b_while_running():
                # the incident-run job of the happy path is the mock's running job
                ready()
                _page.sheet(page, "found")
                st = page.evaluate("() => [...document.querySelectorAll('[data-g1-confirm-start]')].map(b => b.disabled)")
                check("while a job runs: every start button is disabled", len(st) >= 1 and all(st), st)
                check("while a job runs: 'Confirm the match only' is still enabled",
                      page.locator('[data-g1-confirm="%s"]' % ids["P6"]).is_enabled())
                mark = len(calls)
                title = dialog('[data-g1-confirm="%s"]' % ids["P6"], name="Alex Example", role="QA manager")
                settle()
                since = calls[mark:]
                check("'Confirm the match only' while a job runs: exactly one POST /api/actions (confirm_match), no agent-jobs POST",
                      [(c["path"], (c["body"] or {}).get("action")) for c in since] == [("/api/actions", "confirm_match")], since)
                check("'Confirm the match only': the dialog title does not offer to start, and the e-mail is confirmed",
                      "start the investigation" not in title and inbox_state("P6") == "confirmed", [title, inbox_state("P6")])
                mock["job"] = make_job("incident-run", "CASE/S-26-1160", state="ended", ok=True, reason="The investigation ended.")
                page.wait_for_timeout(2600)
                check("after the job ends the clock controls are free", not controls()["play"], controls())
            scenario("B while running", b_while_running)

            check("no page error or console error (mocked 409/503 answers excepted)", not errors, errors[:6])
        finally:
            browser.close()
    (out / "mail-page-evidence.json").write_text(json.dumps(CHECKS, indent=2, default=str) + "\n", encoding="utf-8")
    failed = [c for c in CHECKS if not c["pass"]]
    print("RESULT mail_page ran=%d failed=%d" % (len(CHECKS), len(failed)))
    return not failed


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
