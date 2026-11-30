"""The drawer's tab "Ask" (a question about the open case, answered by the chat agent) and three page fixes
(1a: a failed run shows at once; 1b: the inbox warning says who raised it; 1c: without twin-agents.js the address
never advances a run), in a scripted browser.

    python -B tests/twin/agents/ask_check.py --base http://127.0.0.1:8840 [--out tests/_out/lane-page2]

Needs a twin server already running on --base (it starts none and calls no model). It creates a fresh run with
alarm A, advances it one minute, records hand-made chat runs through the real POST /api/agent-runs (every text
invented) and MOCKS /api/agent-jobs (and, for 1b only, the GET of /api/inbox) with page.route.
Prints PASS/FAIL lines and RESULT ask ran=N failed=M. Python Playwright, Chromium, headless, 1600x1000.
"""
import argparse
import json
import re
from pathlib import Path
import sys
import time
import urllib.parse
import urllib.request

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(1, str(Path(__file__).resolve().parents[1] / "page"))   # tests/twin/page: the helpers of the layout switch
import _page  # noqa: E402
try:
    from agents.twin_agents.chat import build_prompt      # the real line format of the question in the prompt
except Exception:                                          # noqa: BLE001  (a copy of the line format, if it does not import)
    def build_prompt(run, as_of, case_id, trigger, scope=None, question=None):
        return "Case %s in run %s.\nQUESTION: %s\nAnswer from the records only." % (
            case_id, run, json.dumps(question, ensure_ascii=False))

AT0 = "2026-11-03T15:00"
AT = "2026-11-03T15:01"
LATER = "2026-11-03T16:00"
SAMPLE = "S-26-1159"
ASK_WHAT = "Ask a question about this case. An agent reads the records and answers with what they hold. It changes nothing."
Q1 = 'Which lots ran after the clean? <script>window.__x=1</script><img src=x onerror="window.__y=1">'
Q2 = "Who signed the scope of this case?"
Q3 = "Which trucks carried the affected lots?"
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


def record(run, case_id, rid, agent, status, question, findings):
    return {"run": run, "as_of": AT, "agent_run": {
        "agent_run_id": rid, "agent": agent, "case_id": case_id, "status": status,
        "runner": "ask check (no model called)", "provider": "none", "model": "sample-chat-model",
        "system": "Sample system text for the ask check.",
        "prompt": build_prompt(run, AT, case_id, SAMPLE, question=question) if question else "Sample prompt for the ask check.",
        "answer": "Sample answer for the ask check.", "input_tokens": 2000, "output_tokens": 70, "cost": None,
        "cost_note": "Sample cost note for the ask check.", "wall_started": "2026-11-16T10:00:00Z", "wall_seconds": 1.0,
        "tool_calls": [{"seq": 1, "tool": "twin_scope", "args": {"run": run, "as_of": AT, "trigger": SAMPLE},
                        "answer": "Sample answer for the ask check."}],
        "refused": [], "findings": findings}}


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--base", default="http://127.0.0.1:8840")
    p.add_argument("--out", default="tests/_out/lane-page2")
    a = p.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    base = a.base
    run = "lp2-" + time.strftime("%m%d-%H%M%S")
    t0 = time.monotonic()
    call(base, "POST", "runs", {"run": run, "as_of": AT0})
    intake = call(base, "POST", "intake", {"run": run, "as_of": AT0, "email": "Sample: %s\nResult: detected\n"
                                           "Report: Synthetic lab report: Listeria monocytogenes detected." % SAMPLE})
    case_id = (intake.get("cases") or call(base, "GET", "cases", run=run, as_of=AT0)["cases"])[0]["case_id"]
    affected = call(base, "GET", "scope", run=run, as_of=AT0, trigger=SAMPLE)["affected"]
    call(base, "POST", "advance", {"run": run, "as_of": AT})   # the chat runs get their own minute
    print("run %s with case %s at %s ready in %.0f s" % (run, case_id, AT, time.monotonic() - t0), flush=True)

    mock = {"mode": "none", "finish": False, "gets": 0, "posts": 0, "bodies": [], "done": set(), "lot": affected[0]}

    def job(agent, state="running", ok=None, reason=None):
        return {"run": run, "agent": agent, "case_id": case_id, "state": state, "ok": ok, "reason": reason,
                "started_wall": "2026-11-16T10:00:00Z", "ended_wall": None if state == "running" else "2026-11-16T10:00:30Z",
                "seconds": 3}

    def finish_once(mode):
        if mode in mock["done"]:
            return
        mock["done"].add(mode)
        lot = mock["lot"]
        if mode == "chat-ok":
            text = ("Lot %s was packed after the clean that ended at %s. The next clean is planned for 2026-11-03T18:00. "
                    "<img src=x onerror=\"window.__z=1\"> <script>window.__w=1</script>") % (lot, AT0)
            call(base, "POST", "agent-runs", record(run, case_id, "AR-ask-1", "chat", "completed", Q1, [
                {"kind": "finding", "title": Q1, "text": text, "lots": [lot],
                 "evidence": [{"seq": 1, "record": "Sample evidence for the ask check: scope of " + SAMPLE}], "proposed_change": None}]))
        elif mode == "chat-empty":
            call(base, "POST", "agent-runs", record(run, case_id, "AR-ask-2", "chat", "completed", Q2, []))
        elif mode == "chat-fail":
            call(base, "POST", "agent-runs", record(run, case_id, "AR-ask-3", "chat", "failed", Q3, []))
        elif mode == "rc-fail":
            call(base, "POST", "agent-runs", record(run, case_id, "AR-ask-rc", "root-cause", "failed", None, []))

    def jobs_route(route):
        req = route.request
        if req.method == "POST":
            mock["posts"] += 1
            body = json.loads(req.post_data or "{}")
            mock["bodies"].append(body)
            return route.fulfill(status=202, content_type="application/json", body=json.dumps({"job": job(body.get("agent"))}))
        mock["gets"] += 1
        m = mock["mode"]
        agent = "root-cause" if m == "rc-fail" else "chat"
        if m == "none":
            body = {"job": None, "busy": False}
        elif not mock["finish"]:
            body = {"job": job(agent), "busy": True}
        else:
            finish_once(m)
            ok = m in ("chat-ok", "chat-empty")
            body = {"job": job(agent, "ended", ok, "The agent run is recorded." if ok else
                               "The agent run failed; the failed run is recorded."), "busy": False}
        return route.fulfill(status=200, content_type="application/json", body=json.dumps(body))

    requests, errors = [], []

    def watch(pg, reqs, allow_script_abort=False):
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.on("console", lambda m: errors.append(m.text + " @ " + (m.location or {}).get("url", ""))
              if m.type == "error" and not (allow_script_abort and "twin-agents.js" in (m.location or {}).get("url", "") + m.text)
              and not (allow_script_abort and "ERR_FAILED" in m.text) else None)
        pg.on("request", lambda r: reqs.append((r.method, r.url[len(base):])))
        pg.on("dialog", lambda d: (errors.append("dialog: " + d.message), d.dismiss()))

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, args=_page.CHROMIUM)
        try:
            page = browser.new_page(viewport={"width": 1600, "height": 1000})
            watch(page, requests)
            page.route("**/api/agent-jobs*", jobs_route)

            def ready(pg, at):
                pg.wait_for_function("at => window.TWIN && TWIN.ready && !TWIN.busy && TWIN.as_of===at", arg=at, timeout=300000)
                pg.wait_for_timeout(600)

            def posted(path, reqs=requests):
                return [u for m, u in reqs if m == "POST" and u.startswith(path)]

            def drawer_shot(name):
                page.locator("#simdrawer").screenshot(path=str(out / name))

            def ask_tab():
                _page.sheet(page, "ask")      # the small button of the strip (the tab row is hidden on the new layout)
                page.wait_for_function("getComputedStyle(document.getElementById('simpK')).display !== 'none'", timeout=10000)

            page.goto(_page.with_layout(base + "/twin.html?run=%s&as_of=%s&panel=alarm" % (run, AT)))
            ready(page, AT)
            lot = page.evaluate("ids => ids.find(id => typeof LIDX !== 'undefined' && LIDX[id] != null) || ids[0]", affected)
            mock["lot"] = lot
            ask_tab()
            pk = page.locator("#simpK")
            check("tab Ask opens by a click: the sentence and the agent mark in the legend line",
                  ASK_WHAT in pk.inner_text() and pk.locator(".twk-legend .tw-mark.agent").count() == 1, pk.inner_text()[:300])
            check("at the run's clock with an open case: a question box (max 1000) and an Ask button",
                  page.locator("#twk-q").is_visible() and page.get_attribute("#twk-q", "maxlength") == "1000"
                  and page.locator("#twk-go").inner_text() == "Ask")
            fit = page.evaluate("""() => {const d = document.getElementById('simdrawer').getBoundingClientRect();
              return {w: Math.round(d.width), over: [...document.querySelectorAll('#simpK *')]
                .filter(e => e.getBoundingClientRect().right > d.right + 1).map(e => e.id || e.className || e.tagName)}}""")
            check("the tab and its box fit the %d px drawer" % fit["w"], fit["w"] == 360 and not fit["over"], fit)
            check("nothing is posted to /api/agent-jobs on load", not posted("/api/agent-jobs"), posted("/api/agent-jobs"))
            drawer_shot("ask-empty.png")

            # ---- a question answered
            mock.update(mode="chat-ok", finish=False)
            page.fill("#twk-q", Q1)
            check("the counter counts the characters", page.locator("#twk-n").inner_text() == "%d / 1000" % len(Q1),
                  page.locator("#twk-n").inner_text())
            page.click("#twk-go")
            page.wait_for_selector('#twk-run[data-twk-state="running"]', timeout=10000)
            page.wait_for_timeout(1300)
            body = mock["bodies"][-1] if mock["bodies"] else None
            check("the POST body is exactly {run, as_of, agent:'chat', case_id, question}",
                  body == {"run": run, "as_of": AT, "agent": "chat", "case_id": case_id, "question": Q1}, body)
            run_line = page.locator("#twk-run").inner_text()
            check("while running: input and button disabled, the reading line with the agent mark and seconds, clock held",
                  page.locator("#twk-q").is_disabled() and page.locator("#twk-go").is_disabled()
                  and "The agent is reading the records" in run_line and any(ch.isdigit() for ch in run_line)
                  and page.locator("#twk-run .tw-mark.agent").count() == 1 and page.locator("#simplay").is_disabled(), run_line)
            drawer_shot("ask-running.png")
            mock["finish"] = True
            page.wait_for_selector('.twk-ex[data-twk-run="AR-ask-1"]', timeout=60000)
            page.wait_for_timeout(800)
            ex = page.locator('.twk-ex[data-twk-run="AR-ask-1"]')
            et = ex.inner_text()
            check("the answer is under the agent mark, with recorded time, model, readings and tokens",
                  ex.locator(".twk-a .tw-mark.agent").count() == 1 and "Recorded at 3 Nov 15:01" in et and "sample-chat-model" in et
                  and "1 record readings" in et and "tokens in 2000, out 70" in et, et[:400])
            check("the question is shown under 'You asked', not under the person's decision mark",
                  ex.locator(".twk-q .twk-qtext").inner_text() == Q1 and ex.locator(".tw-mark.person").count() == 0,
                  ex.locator(".twk-q").inner_text())
            inj = page.evaluate("""() => ({els: document.querySelectorAll('#simpK script, #simpK img').length,
               x: window.__x, y: window.__y, z: window.__z, w: window.__w})""")
            check("<script> and <img onerror> in the question and in the answer are shown as text (no element, nothing ran)",
                  inj["els"] == 0 and not any(inj[k] for k in "xyzw") and "<img src=x" in et and "<script>" in et, inj)
            check("the answer's 'Records it rests on' is closed and lists the evidence",
                  ex.locator("details").count() == 1 and ex.locator("details").get_attribute("open") is None
                  and "twin_scope(" in ex.locator("details").text_content())
            links = ex.locator(".twk-at")
            check("a time at or before the run's clock is a link written as the page writes times (no ISO 'T', no '(show at'); a later time is plain text",
                  links.count() == 1 and links.get_attribute("data-twk-at") == AT0 and links.inner_text() == "3 Nov 15:00" and links.get_attribute("title") == AT0
                  and not re.search(r"\d{4}-\d\d-\d\dT", links.inner_text()) and "(show at" not in et
                  and "3 Nov 18:00" in et and ex.locator('span[title="2026-11-03T18:00"]').count() == 1 and ex.locator('[data-twk-at="2026-11-03T18:00"]').count() == 0,
                  [links.count(), et[:300]])
            _page.sheet(page, "found")
            agents_block = page.locator("#ly-s-found .ly-agents").first.inner_text()
            check("chat runs are absent from 'What the agents say', whose lines still say no agent has looked (every agent 'Run live', no run, no 'Read')",
                  "sample-chat-model" not in agents_block
                  and "No agent has looked at this case yet." in page.locator("#ly-s-found").inner_text() and page.locator("#ly-s-found .ly-agent[data-run]").count() == 0
                  and page.locator("#ly-s-found .ly-agent-read").count() == 0
                  and page.locator("#ly-s-found .ly-agent [data-twa-run]").count() >= 2
                  and all(b.inner_text() == "Run live" for b in page.locator("#ly-s-found .ly-agent [data-twa-run]").all()), agents_block[:300])
            ask_tab()
            drawer_shot("ask-answer.png")

            # lot link: opens 'Follow a lot' on that lot
            ex.locator(".twk-lot").first.click()
            page.wait_for_function("lot => TWIN.selected === lot && getComputedStyle(document.getElementById('simpL')).display !== 'none'",
                                   arg=lot, timeout=60000)
            check("a lot link opens 'Follow a lot' on that lot", True, lot)
            ask_tab()

            # ---- a question the records do not answer (sent with Ctrl+Enter)
            mock.update(mode="chat-empty", finish=False)
            page.fill("#twk-q", Q2)
            page.press("#twk-q", "Control+Enter")
            page.wait_for_selector('#twk-run[data-twk-state="running"]', timeout=10000)
            mock["finish"] = True
            page.wait_for_selector('.twk-ex[data-twk-run="AR-ask-2"] .twk-qtext', timeout=60000)
            e2 = page.locator('.twk-ex[data-twk-run="AR-ask-2"]').inner_text()
            check("Ctrl+Enter sends; a run with zero findings shows the question read from its prompt and the sentence",
                  Q2 in e2 and "The records the agent could read do not hold an answer to this." in e2 and len(mock["bodies"]) == 2, e2[:300])
            order = page.evaluate("[...document.querySelectorAll('#twk-conv .twk-ex')].map(e => e.dataset.twkRun)")
            check("oldest first, newest at the bottom", order == ["AR-ask-1", "AR-ask-2"], order)
            drawer_shot("ask-no-answer.png")

            # ---- 1a: a failed run shows at once (chat, and in 'What the agents say')
            mock.update(mode="chat-fail", finish=False)
            page.fill("#twk-q", Q3)
            page.click("#twk-go")
            page.wait_for_selector('#twk-run[data-twk-state="running"]', timeout=10000)
            mock["finish"] = True
            page.wait_for_selector('.twk-ex[data-twk-run="AR-ask-3"] .twk-qtext', timeout=60000)
            e3 = page.locator('.twk-ex[data-twk-run="AR-ask-3"]').inner_text()
            check("1a chat: ended with ok=false; the recorded failed run shows without a reload, with its question and the reason",
                  "This run failed; nothing is answered." in e3 and Q3 in e3
                  and page.locator("#twk-msg").inner_text() == "The agent run failed; the failed run is recorded.", e3[:300])
            mock.update(mode="rc-fail", finish=False)
            _page.sheet(page, "found")
            page.click('#ly-s-found [data-twa-run="root-cause"]')
            page.wait_for_selector('[data-twa-state="running"]', timeout=10000)
            mock["finish"] = True
            page.wait_for_function("document.querySelector('#ly-s-found .ly-agents') && document.querySelector('#ly-s-found .ly-agents').innerText"
                                   ".includes('This run failed; nothing is proposed.')", timeout=60000)
            blk = page.locator("#ly-s-found .ly-agents").first.inner_text()
            # The page writes the agent's one line with "This run failed; nothing is proposed."; the job's reason (the span .twa-msg, beside
            # the agent's button) is drawn only in the reader (the line of the sheet draws the button's line only while an agent reads):
            # ONE place is asserted, the reader, with no fallback to the sheet.
            page.click('.ly-agent[data-agent="root-cause"] .ly-agent-read')
            page.wait_for_selector("#ly-reader", state="visible", timeout=10000)
            rd = page.locator("#ly-reader").inner_text()
            msg_in_reader = page.locator("#ly-reader .twa-msg").count()
            page.keyboard.press("Escape")
            check("1a block: a failed Root-Cause run appears in 'What the agents say' without a reload; its reason, beside the button, is in the reader (not in the sheet's line)",
                  "This run failed; nothing is proposed." in blk and "The agent run failed; the failed run is recorded." in rd and msg_in_reader >= 1,
                  [blk[:300], rd[:400], msg_in_reader])
            mock.update(mode="none")

            # ---- a time link moves the view back (no advance); before its recorded time the exchange is hidden
            ask_tab()
            adv = len(posted("/api/advance"))
            page.locator('.twk-ex[data-twk-run="AR-ask-1"] .twk-at').click()
            ready(page, AT0)
            why = page.locator("#twk-why").inner_text()
            check("the time link moves the view to 15:00 and posts no advance", len(posted("/api/advance")) == adv)
            check("at 15:00 (before 15:01) no exchange is shown; looking back: no box, one sentence why",
                  page.locator("#twk-conv .twk-ex").count() == 0 and page.locator("#twk-f").is_hidden() and "looking back" in why, why)
            _page.jump(page, AT)
            ready(page, AT)
            check("back at the run's clock: the three exchanges and the box again, no advance",
                  page.locator("#twk-conv .twk-ex").count() == 3 and page.locator("#twk-q").is_visible()
                  and len(posted("/api/advance")) == adv)

            # ---- 1b: the inbox warning raised by the e-mail's text (GET inbox mocked: a real one needs a model)
            alert_text = ("The e-mail's text reads as positive (detected, positive or presumptive) although the agent proposed "
                          "not detected; not yet confirmed by a person. No case is opened and no stock is held until a person confirms.")

            def inbox_route(route):
                if route.request.method != "GET":
                    return route.continue_()
                mail = {"message_id": "MAIL-ASK-1", "received_at": AT, "state": "proposed", "email": "Synthetic e-mail: Listeria detected.",
                        "proposal": {"sample_id": SAMPLE, "verdict": "not_detected", "confidence": "low", "proposed_at": AT,
                                     "reason": "Invented reason.", "sample_quote": "S-26-1159", "verdict_quote": "not detected",
                                     "conflicts": [], "candidates": []},
                        "decision": None, "unconfirmed_positive": {"verdict": "not_detected", "sample_id": SAMPLE, "received_at": AT,
                                                                   "proposed_at": AT, "raised_by": "e-mail text", "text": alert_text}}
                route.fulfill(status=200, content_type="application/json",
                              body=json.dumps({"synthetic": True, "run": run, "as_of": AT, "data": [mail]}))
            page.route("**/api/inbox?*", inbox_route)
            _page.sheet(page, "found")                       # the e-mails are in "What was found"
            _page.more(page, "#twin-retry")
            page.keyboard.press("Escape")                    # More stays open after Refresh records
            page.wait_for_selector('[data-g1-mail="MAIL-ASK-1"] .g1-alert', timeout=120000)
            al = page.locator('[data-g1-mail="MAIL-ASK-1"] .g1-alert')
            at_ = al.inner_text()
            check("1b: the warning shows the server's text and says the e-mail's own words raised it, in the red style",
                  alert_text in at_ and "Raised by the e-mail’s own words" in at_ and "Positive result, not yet confirmed" not in at_
                  and al.get_attribute("role") == "alert", at_)
            page.unroute("**/api/inbox?*")
            page.wait_for_function("!TWIN.busy", timeout=120000)

            # ---- panel=ask in the address: the tab, nothing sent
            r2 = []
            p2 = browser.new_page(viewport={"width": 1600, "height": 1000})
            watch(p2, r2)
            n_posts = mock["posts"]
            p2.route("**/api/agent-jobs*", jobs_route)
            p2.goto(_page.with_layout(base + "/twin.html?run=%s&as_of=%s&panel=ask" % (run, AT)))
            ready(p2, AT)
            p2.wait_for_timeout(1500)
            check("panel=ask opens the tab with the recorded conversation; nothing is posted (no job, no advance)",
                  p2.locator("#simpK").is_visible() and p2.locator("#twk-conv .twk-ex").count() == 3 and mock["posts"] == n_posts
                  and not posted("/api/agent-jobs", r2) and not posted("/api/advance", r2))
            p2.close()

            # ---- panel=ask (with view=customers), first read: the box shows once the page is ready, without any click
            p5 = browser.new_page(viewport={"width": 1600, "height": 1000})
            watch(p5, [])
            p5.route("**/api/agent-jobs*", jobs_route)
            p5.goto(_page.with_layout(base + "/twin.html?run=%s&as_of=%s&view=customers&panel=ask" % (run, AT)))
            ready(p5, AT)
            p5.wait_for_timeout(700)
            check("opened by panel=ask: the question box is visible once the page is ready, without a click",
                  p5.locator("#twk-q").is_visible() and p5.locator("#twk-why").is_hidden(),
                  p5.locator("#simpK").inner_text()[:200])
            p5.close()

            # ---- history: no run, no box
            r3 = []
            p3 = browser.new_page(viewport={"width": 1600, "height": 1000})
            watch(p3, r3)
            p3.goto(_page.with_layout(base + "/twin.html?panel=ask"))
            p3.wait_for_function("window.TWIN && TWIN.ready", timeout=300000)
            p3.wait_for_timeout(800)
            w3 = p3.locator("#twk-why").inner_text() if p3.locator("#twk-why").count() else ""
            check("history page: the tab says why there is no box", "on a run only" in w3 and p3.locator("#twk-f").is_hidden(), w3)
            p3.close()

            # ---- 1c: twin-agents.js blocked
            r4 = []
            p4 = browser.new_page(viewport={"width": 1600, "height": 1000})
            watch(p4, r4, allow_script_abort=True)
            p4.route("**/twin-agents.js*", lambda route: route.abort())
            p4.goto(_page.with_layout(base + "/twin.html?run=%s&as_of=%s&panel=ask" % (run, LATER)))
            p4.wait_for_function("at => window.TWIN && TWIN.ready && !TWIN.busy && TWIN.as_of===at", arg=AT, timeout=300000)
            p4.wait_for_timeout(1500)
            line = p4.locator("#tw-noagents")
            check("1c: script blocked: no POST advance, read at the run's clock, a plain line says the controls could not be loaded",
                  not posted("/api/advance", r4) and p4.evaluate("TWIN.as_of") == AT and line.count() == 1
                  and "could not be loaded" in line.inner_text() and "could not be loaded" in p4.locator("#simpK").inner_text(),
                  [posted("/api/advance", r4), p4.evaluate("TWIN.as_of")])
            p4.close()
            check("no page error, console error or dialog", not errors, errors[:6])
        finally:
            browser.close()
    (out / "ask-evidence.json").write_text(json.dumps(CHECKS, indent=2) + "\n", encoding="utf-8")
    failed = [c for c in CHECKS if not c["pass"]]
    print("RESULT ask ran=%d failed=%d" % (len(CHECKS), len(failed)))
    return not failed


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
