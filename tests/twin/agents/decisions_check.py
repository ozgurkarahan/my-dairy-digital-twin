"""'Your decisions' in the sheet "Waits for you" (the path of a case, signing the scope) and the agents' drafts in Notices,
in a scripted browser. It follows the address switch of tests/twin/page/_page.py (TWIN_LAYOUT=b adds &layout=b).

    python -B tests/twin/agents/decisions_check.py --base http://127.0.0.1:8840 [--out tests/_out/lane-page3]

Needs a twin server already running on --base (it starts none and calls no model). It creates a fresh run with alarm A,
advances it one minute, MOCKS /api/agent-jobs with page.route (a finished job records a hand-made run through the real
POST /api/agent-runs; titles made with the agents' own title functions when they import) and signs through the REAL
POST /api/actions. One check (a signature not in force) mocks the GET of /api/decisions: making the list of lots change
needs a new lab result that moves a lot, which the API offers no cheap way to do.
Prints PASS/FAIL lines and RESULT decisions ran=N failed=M. Python Playwright, Chromium, headless, 1600x1000.
"""
import argparse
import json
from pathlib import Path
import sys
import time
import urllib.parse
import urllib.request

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "twin" / "page"))   # the helpers of the layout switch
import _page  # noqa: E402
try:
    from agents.twin_agents.regulatory_notification import _title as reg_title
    from agents.twin_agents.recall_coordination import signed_title
except Exception:                                          # noqa: BLE001  (a copy of the title format)
    def signed_title(sig):
        return "signed at %s on the list calculated at %s" % (sig.get("decided_at"), sig.get("scope_version"))

    def reg_title(recipient, case_id, sign, customer=None):
        version = "scope %s (step: %s)" % (signed_title(sign), sign["step"]) if sign else "no signed scope in force"
        head = ({"authority": "%s to the authority (Fødevarestyrelsen)" % ("Update" if sign else "First notice"),
                 "consumers": "notice to consumers (public)"}.get(recipient)
                or "notice to customer %s, GLN %s" % (customer.get("name"), customer["customer_gln"]))
        return ("Draft: %s, case %s, %s" % (head, case_id, version))[:200]

AT0 = "2026-11-03T15:00"
AT = "2026-11-03T15:01"
LATER = "2026-11-03T16:01"
SAMPLE = "S-26-1159"
NEEDS = "needs a signed scope: withdrawal or recall"
FIELDS = {"run", "as_of", "request_id", "action", "target", "step", "scope_version", "name", "role"}
CHECKS = []


def check(name, ok, detail=None):
    CHECKS.append({"check": name, "pass": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + ("" if ok or detail is None else " | " + json.dumps(detail)[:500]), flush=True)


def call(base, method, endpoint, body=None, **params):
    url = base + "/api/" + endpoint + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.loads(r.read())["data"]


def record(run, at, case_id, rid, agent, findings, model="sample-draft-model"):
    return {"run": run, "as_of": at, "agent_run": {
        "agent_run_id": rid, "agent": agent, "case_id": case_id, "status": "completed",
        "runner": "decisions check (no model called)", "provider": "none", "model": model,
        "system": "Sample system text.", "prompt": "Sample prompt.", "answer": "Sample answer.",
        "input_tokens": 1000, "output_tokens": 50, "cost": None, "cost_note": "Sample cost note.",
        "wall_started": "2026-11-16T10:00:00Z", "wall_seconds": 1.0,
        "tool_calls": [{"seq": 1, "tool": "twin_decisions", "args": {"run": run, "as_of": at}, "answer": "Sample."},
                       {"seq": 2, "tool": "twin_notice", "args": {"run": run, "as_of": at}, "answer": "Sample."}],
        "refused": [], "findings": findings}}


def finding(title, text, seq=2):
    return {"kind": "finding", "title": title[:200], "text": text, "lots": [], "proposed_change": None,
            "evidence": [{"seq": seq, "record": "Sample evidence: " + title[:60]}]}


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--base", default="http://127.0.0.1:8840")
    p.add_argument("--out", default="tests/_out/lane-page3")
    a = p.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    base = a.base
    run = "lp3-" + time.strftime("%m%d-%H%M%S")
    t0 = time.monotonic()
    call(base, "POST", "runs", {"run": run, "as_of": AT0})
    call(base, "POST", "intake", {"run": run, "as_of": AT0, "email": "Sample: %s\nResult: detected\n"
                                  "Report: Synthetic lab report: Listeria monocytogenes detected." % SAMPLE})
    call(base, "POST", "advance", {"run": run, "as_of": AT})
    case = call(base, "GET", "cases", run=run, as_of=AT)["cases"][0]
    case_id, snap = case["case_id"], case["snapshot_at"]
    sc = call(base, "GET", "scope", run=run, as_of=AT, trigger=SAMPLE)
    lots = sc["affected"] + sc["uncertain"] + sc["suspect"]
    notice = call(base, "GET", "notice", run=run, as_of=AT, lots=",".join(lots))
    custs = notice["customers"]
    c1, c2 = custs[0], custs[1]
    print("run %s, case %s, snapshot %s, %d customers, ready in %.0f s" % (run, case_id, snap, len(custs), time.monotonic() - t0), flush=True)

    mock = {"finish": False, "agent": None, "bodies": [], "done": set(), "n": 0}

    def sig_now():
        rows = [d for d in call(base, "GET", "decisions", run=run, as_of=mock["at"]) if d.get("action") == "sign_scope" and d.get("in_force")]
        return rows[-1] if rows else None

    def finish_once(agent):
        key = "%s-%d" % (agent, mock["n"])
        if key in mock["done"]:
            return
        mock["done"].add(key)
        at, sig = mock["at"], sig_now()
        rid = "AR-dec-%s-%d" % (agent[:3], mock["n"])
        if agent == "regulatory-notification":
            fs = [finding(reg_title("authority", case_id, sig), "Subject: Update\nTo: the food authority.\n\nSample text <script>window.__d=1</script>.")]
            fs += [finding(reg_title("customer", case_id, sig, c), "Subject: Please block\nTo: %s.\n\nSample customer notice." % c["name"]) for c in (c1, c2)]
            if sig and sig.get("step") == "recall":
                fs.append(finding(reg_title("consumers", case_id, sig), "Subject: Public notice\n\nSample consumer notice."))
            call(base, "POST", "agent-runs", record(run, at, case_id, rid, agent, fs))
        elif agent == "recall-coordination":
            fs = [finding("Draft: instructions for %s (GLN %s), scope %s %s" % (c1["name"], c1["customer_gln"], case_id, signed_title(sig)),
                          "Instruction from: sample.\nBlock and hold for return: sample."),
                  finding("Reconciliation of scope %s signed at %s: difference 0 packs" % (case_id, sig["decided_at"]), "Sample reconciliation."),
                  finding("Our own cold store: 2 pallet(s) of 1 scope lot(s) are not on hold", "Sample own-store finding.")]
            call(base, "POST", "agent-runs", record(run, at, case_id, rid, agent, fs))
            chat = record(run, at, case_id, "AR-dec-chat-%d" % mock["n"], "chat", [finding("Sample question?", "Sample answer.", 1)],
                          model="sample-chat-model")
            call(base, "POST", "agent-runs", chat)

    def jobs_route(route):
        req = route.request
        job = lambda st, ok=None: {"run": run, "agent": mock["agent"], "case_id": case_id, "state": st, "ok": ok,
                                   "reason": None if st == "running" else "The agent run is recorded.",
                                   "started_wall": "2026-11-16T10:00:00Z", "ended_wall": None, "seconds": 2}
        if req.method == "POST":
            body = json.loads(req.post_data or "{}")
            mock["bodies"].append(body)
            mock["agent"] = body.get("agent")
            return route.fulfill(status=202, content_type="application/json", body=json.dumps({"job": job("running")}))
        if not mock["agent"]:
            body = {"job": None, "busy": False}
        elif not mock["finish"]:
            body = {"job": job("running"), "busy": True}
        else:
            finish_once(mock["agent"])
            body = {"job": job("ended", True), "busy": False}
        return route.fulfill(status=200, content_type="application/json", body=json.dumps(body))

    requests, errors, actions = [], [], []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": 1600, "height": 1000})
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.on("dialog", lambda d: (errors.append("dialog: " + d.message), d.dismiss()))
            page.on("request", lambda r: (requests.append((r.method, r.url[len(base):])),
                                          actions.append(json.loads(r.post_data or "{}")) if r.method == "POST" and "/api/actions" in r.url else None))
            page.route("**/api/agent-jobs*", jobs_route)

            def ready(at):
                page.wait_for_function("at => window.TWIN && TWIN.ready && !TWIN.busy && TWIN.as_of===at", arg=at, timeout=300000)
                page.wait_for_timeout(700)

            def posted(path):
                return [u for m, u in requests if m == "POST" and u.startswith(path)]

            def tab(name):
                """Open a part of the panel as a person does: the sheet "Waits for you" ('alarm'), Notices ('not')."""
                _page.sheet(page, {"alarm": "waits", "not": "notices"}[name])
                page.wait_for_timeout(400)

            def shot(name):
                page.locator("#simdrawer").screenshot(path=str(out / name))

            def blk():
                return page.locator("#ly-s-waits .twd").first

            def step_state(step_id):
                """The state word-key the page's list of the procedure's steps (#ly-slot-steps .sv-steps) draws for a step, e.g. "4.6" (sign the scope)."""
                return page.evaluate("id => { const e = document.querySelector('#ly-s-waits .sv-steps li.sv-step[data-step=\"' + id + '\"]'); return e && e.getAttribute('data-state') }", step_id)

            def read_state(step_id):
                """The state the read GET /api/procedure gives the step, at the run's clock now."""
                pc = (call(base, "GET", "procedure", run=run, as_of=mock["at"]).get("cases") or [{}])[0]
                return next((x["state"] for x in pc.get("steps") or [] if x["id"] == step_id), None)

            def held_clock():
                """While an agent reads, the clock does not move: in the clock's box 'Jump' is off, with its reason, and a date typed there goes nowhere."""
                at0, advances = page.evaluate("() => TWIN.as_of"), len(posted("/api/advance"))
                opened = False
                if not _page._shown(page, "#twin-jump"):
                    page.click("#ly-clock")
                    page.wait_for_selector("#twin-jump", state="visible", timeout=5000)
                    opened = True
                off = page.is_disabled("#twin-go")
                reason = page.evaluate("() => { const n = document.getElementById('twa-clock'); return n && !n.hidden ? n.textContent : '' }")
                page.fill("#twin-jump", LATER)
                try:
                    page.click("#twin-go", timeout=1500)
                    clicked = True
                except Exception:                                 # noqa: BLE001  (a disabled button cannot be pressed: that is the claim)
                    clicked = False
                page.wait_for_timeout(1500)
                check("while an agent reads, the clock does not move: 'Jump' in the clock's box is off with its reason, the date typed goes nowhere, no advance",
                      off and not clicked and "waits" in reason.lower() and page.evaluate("() => TWIN.as_of") == at0
                      and len(posted("/api/advance")) == advances, [off, clicked, reason, at0])
                page.fill("#twin-jump", "")
                if opened:
                    page.keyboard.press("Escape")

            def run_job(selector, held=False):
                mock["finish"] = False
                mock["n"] += 1
                page.click(selector)
                page.wait_for_selector('.twd-run[data-twd-state="running"]', timeout=10000)
                if held:
                    held_clock()
                mock["finish"] = True
                page.wait_for_function("() => !(window.TWA && TWA.running()) && !TWIN.busy", timeout=60000)
                page.wait_for_timeout(1500)

            def fit():
                return page.evaluate("""() => {const d = document.getElementById('simdrawer').getBoundingClientRect();
                  return {w: Math.round(d.width), over: [...document.querySelectorAll('.twd *, #twd-drafts *')]
                    .filter(e => e.getClientRects().length && e.getBoundingClientRect().right > d.right + 1).map(e => e.className || e.tagName).slice(0, 5)}}""")

            def refresh():
                """'Refresh records': in the menu More on the new layout; the menu stays open after it, so close it."""
                _page.more(page, "#twin-retry")
                if _page.layout_on(page) and _page._shown(page, "#ly-morebox"):
                    page.keyboard.press("Escape")
                    if _page._shown(page, "#ly-morebox"):
                        page.click("#ly-more")

            def sign(step, name, role, again=False):
                b = blk()
                if again:
                    b.locator(".twd-change > summary").click()
                b.locator('[data-twd-f="step"][value="%s"]' % step).check()
                b.locator('[data-twd-f="name"]').fill(name)
                b.locator('[data-twd-f="role"]').select_option(role)     # review 5F (#122): a list of AP-01's roles
                n = len(actions)
                with page.expect_response(lambda r: "/api/actions" in r.url, timeout=30000):
                    b.locator("[data-twd-sign]").click()
                page.wait_for_timeout(400)
                page.wait_for_function("() => !TWIN.busy", timeout=60000)
                page.wait_for_timeout(1200)
                return actions[n:]

            mock["at"] = AT
            page.goto(_page.with_layout(base + "/twin.html?run=%s&as_of=%s&panel=alarm" % (run, AT)))
            ready(AT)
            b = blk()
            bt = b.inner_text()
            page.wait_for_selector("#ly-s-waits .sv-steps li.sv-step", timeout=30000)     # the page draws today's block until the read procedure has answered
            page.wait_for_timeout(500)
            b = blk()
            bt = b.inner_text()
            proc = (call(base, "GET", "procedure", run=run, as_of=AT).get("cases") or [{}])[0]
            here_read = [x["id"] for x in proc["steps"] if x["state"] == "waits_for_you"]
            here_page = lambda: page.evaluate("() => [...document.querySelectorAll('#ly-s-waits .sv-steps li.sv-step[data-state=\"waits_for_you\"]')].map(e => e.getAttribute('data-step'))")
            check("on a pinned case the sheet shows the procedure's steps (one li.sv-step for each step of the read) and the signature part under them: no heading 'Your decisions', no five written steps (decision 10), "
                  "and 'you are here' is the step the read marks 'waits for you' (before the start of the investigation is confirmed: step 4.3), the page's list agreeing with the read",
                  page.locator("#ly-s-waits .twd-signpart").count() == 1 and "Your decisions" not in bt and b.locator(".twd-path").count() == 0 and "you are here" not in bt
                  and page.locator("#ly-s-waits .sv-steps li.sv-step").count() == len(proc["steps"]) >= 5
                  and here_page() == here_read and here_read, [bt[:200], here_page(), here_read])
            check("the agents are in 'What was found' and the decisions in 'Waits for you': the block is in the sheet 'waits', 'What the agents say' in the sheet 'found'; the block and its signature are in the page ONCE",
                  page.evaluate("""() => { const w = document.querySelector('#ly-s-waits'), f = document.querySelector('#ly-s-found');
                    return {inWaits: !!w && w.querySelectorAll('.twd').length === 1, once: document.querySelectorAll('.twd').length === 1,
                      agentsInFound: !!f && f.querySelectorAll('.tw-agents').length === 1 && !!f.querySelector('.tw-agents .ly-agent'),
                      noAgentsInWaits: !w.querySelector('.tw-agents'), noBlockInFound: !f.querySelector('.twd')} }""")
                  == {"inWaits": True, "once": True, "agentsInFound": True, "noAgentsInWaits": True, "noBlockInFound": True})
            order = page.evaluate("""() => { const w = document.querySelector('#ly-s-waits'); const first = (sel, re) => [...w.querySelectorAll(sel)].find(e => !re || re.test(e.textContent));
              const marks = {rule: first('h4', /^Proposed by the rule at the alarm$/), steps: w.querySelector('.sv-steps'), twd: w.querySelector('.twd'), holds: w.querySelector('.twin-case.ly-holds'),
                recorded: first('h4', /^Recorded decisions$/), other: [...w.querySelectorAll('details > summary')].find(e => /^Other decisions$/.test(e.textContent))};
              const names = Object.keys(marks); if (names.some(n => !marks[n])) return {missing: names.filter(n => !marks[n])};
              const sorted = names.slice().sort((a, b) => marks[a].compareDocumentPosition(marks[b]) & Node.DOCUMENT_POSITION_FOLLOWING ? -1 : 1);
              return {order: sorted, listed: w.querySelectorAll('.sv-steps li.sv-step').length, written: w.querySelectorAll('.twd-path li').length, signatureSlots: w.querySelectorAll('.twd-form').length} }""")
            check("order in 'Waits for you': the rule's proposals, then the procedure's steps, then the way to sign (the part of 'Your decisions' without its five steps), then the holds, the recorded decisions, 'Other decisions'; the steps are listed once, the five written steps not at all, one signature form",
                  order.get("order") == ["rule", "steps", "twd", "holds", "recorded", "other"] and order.get("listed") == len(proc["steps"]) and order.get("written") == 0
                  and order.get("signatureSlots") == 1, order)
            p5 = b.locator('[data-twd-part="5"]')
            check("before a signature: 'Draft the notices' and 'Prepare the customer instructions' disabled with the reason",
                  p5.locator('[data-twd-agent="regulatory-notification"]').is_disabled()
                  and p5.locator('[data-twd-agent="recall-coordination"]').is_disabled() and p5.inner_text().count(NEEDS) == 2, p5.inner_text())
            check("'Draft the first notice' is enabled without a signature",
                  b.locator('[data-twd-part="2"] [data-twd-agent="regulatory-notification"]').is_enabled()
                  and "needs no signature" in b.locator('[data-twd-part="2"]').inner_text())
            check("what is signed: the list calculated at the snapshot with 20 / 4 / 0",
                  "the list calculated at 3 Nov %s: 20 affected, 4 uncertain, 0 suspect" % snap[11:16] in b.locator(".twd-what").inner_text(),
                  b.locator(".twd-what").inner_text())
            check("nothing posted on load (no action, no job, no advance)",
                  not posted("/api/actions") and not posted("/api/agent-jobs") and not posted("/api/advance"), posted("/api/"))
            f = fit()
            check("the block fits the 360 px drawer", f["w"] == 360 and not f["over"], f)
            b.scroll_into_view_if_needed()
            shot("path-before.png")

            # ---- sign: withdrawal
            b.locator('[data-twd-f="step"][value="withdrawal"]').check()
            b.locator('[data-twd-f="name"]').fill("Alex Example")
            roles = b.locator('[data-twd-f="role"] option').all_inner_texts()
            check("review 5F (#122): the sign form offers only the roles AP-01 allows to sign (QA manager), as a list",
                  b.locator('select[data-twd-f="role"]').count() == 1 and roles == ["QA manager"], roles)
            b.locator('[data-twd-f="role"]').select_option("QA manager")
            b.locator(".twd-form").scroll_into_view_if_needed()
            shot("sign-form.png")
            sent = sign("withdrawal", "Alex Example", "QA manager")
            body = sent[0] if sent else {}
            check("Sign posts exactly the contract's fields, with the case's current snapshot_at and the run's clock",
                  len(sent) == 1 and set(body) == FIELDS and body["action"] == "sign_scope" and body["target"] == case_id
                  and body["step"] == "withdrawal" and body["scope_version"] == snap and body["as_of"] == AT and body["run"] == run
                  and body["name"] == "Alex Example" and body["role"] == "QA manager" and body["request_id"].startswith("person-"), sent)
            cur = blk().locator(".twd-current")
            ct = cur.inner_text() if cur.count() else ""
            check("the signature shows under '! Decided by a person': who, role, when, step, counts 20/4/0",
                  cur.count() == 1 and cur.get_attribute("data-twd-inforce") == "1" and cur.locator(".tw-mark.person").count() == 1
                  and page.locator("[data-twd-sig]").count() == 1 and "Withdrawal · signed by Alex Example (QA manager), 3 Nov 15:01" in ct and "Signed: the list calculated at 3 Nov %s" % snap[11:16] in ct
                  and "20 affected, 4 uncertain, 0 suspect" in ct, ct)
            p5 = blk().locator('[data-twd-part="5"]')
            check("after the signature: the two buttons are enabled and the step 'sign the scope' (4.6) is no longer waiting: its state is the read's (done)",
                  p5.locator('[data-twd-agent="regulatory-notification"]').is_enabled()
                  and p5.locator('[data-twd-agent="recall-coordination"]').is_enabled()
                  and step_state("4.6") == read_state("4.6") == "done", [step_state("4.6"), read_state("4.6")])
            p2 = blk().locator('[data-twd-part="2"]')
            p2t = p2.inner_text()
            check("#112: signed before any first notice, the read marks 4.4a skipped and the sign part follows it: no 'Draft the first notice', "
                  "and a plain line says the step is skipped and why (the read's note)",
                  read_state("4.4a") == step_state("4.4a") == "skipped" and p2.locator('[data-twd-agent="regulatory-notification"]').count() == 0
                  and "The procedure skips this step: the scope was signed first" in p2t and "needs no signature" not in p2t,
                  [read_state("4.4a"), step_state("4.4a"), p2t])
            cur.scroll_into_view_if_needed()
            shot("signed.png")

            # ---- the two draft agents (jobs mocked; their runs recorded through the real API)
            run_job('.twd [data-twd-part="5"] [data-twd-agent="regulatory-notification"]', held=True)
            jb = mock["bodies"][-1]
            check("'Draft the notices' starts regulatory-notification with exactly {run, as_of, agent, case_id}",
                  jb == {"run": run, "as_of": AT, "agent": "regulatory-notification", "case_id": case_id}, jb)
            run_job('.twd [data-twd-part="5"] [data-twd-agent="recall-coordination"]')
            check("'Prepare the customer instructions' starts recall-coordination",
                  mock["bodies"][-1].get("agent") == "recall-coordination", mock["bodies"][-1])
            _page.sheet(page, "found")
            ag = page.locator("#ly-s-found .tw-agents").first
            at_ = ag.inner_text()
            check("'What the agents say' (in 'What was found'): one line per draft agent, no full drafts, no chat",
                  ag.locator(".twd-line").count() == 2 and "Regulatory Notification: 3 drafts, recorded at 3 Nov 15:01, see Notices" in at_
                  and "Recall Coordination: 1 draft and 2 other findings" in at_ and "sample-chat-model" not in at_
                  and "Sample question?" not in at_ and ag.locator(".tw-agent-finding").count() == 0, at_[:500])

            # ---- the notice tab
            ag.locator('.twd-line[data-twd-line="regulatory-notification"] a').click()
            page.wait_for_selector("#twd-drafts", timeout=10000)
            dr = page.locator("#twd-drafts")
            dt = dr.inner_text()
            groups = page.evaluate("[...document.querySelectorAll('#twd-drafts .twd-case > .twd-group')].map(g => g.dataset.twdG)")
            check("the link opens Notices: 'Drafts written by the agents', the agent mark, 'Draft, not sent'",
                  page.locator("#simpN").is_visible() and "Drafts written by the agents" in dt and dr.locator(".tw-mark.agent").count() >= 1
                  and "Draft, not sent. A person reads, corrects and sends." in dt, dt[:300])
            check("drafts grouped: authority, customers, instructions, reconciliation and own store; each a closed details",
                  groups == ["authority", "customers", "instructions", "store"]
                  and page.evaluate("[...document.querySelectorAll('#twd-drafts .twd-draft')].every(d => !d.open)"), groups)
            check("a summary is the title without 'Draft: '",
                  page.evaluate("[...document.querySelectorAll('#twd-drafts .twd-draft > summary')].every(s => !s.textContent.startsWith('Draft:'))"))
            sm = page.evaluate("""() => { const o = {}; document.querySelectorAll('#twd-drafts .twd-draft').forEach(d => {
                (o[d.dataset.twdGroup] = o[d.dataset.twdGroup] || []).push({t: d.firstElementChild.textContent, ti: d.firstElementChild.title}) }); return o }""")
            cs = sm.get("customers", [])
            check("a customer draft's summary is the customer's name and its GLN: no 'case', no 'signed at'; the full title is the tooltip",
                  len(cs) >= 1 and cs[0]["t"].startswith(c1["name"]) and all(("case" not in x["t"].lower() and "signed at" not in x["t"]) for x in cs + sm.get("instructions", []))
                  and "signed at" in cs[0]["ti"] and "case " in cs[0]["ti"] and cs[0]["ti"].startswith("Draft: notice to customer"), sm)
            check("the authority summary says 'Update after the signature'",
                  any(x["t"].strip() == "Update after the signature" for x in sm.get("authority", [])), sm.get("authority"))
            made = page.locator("#twd-drafts .twd-made").first.inner_text() if page.locator("#twd-drafts .twd-made").count() else ""
            check("the top line names who signed, the step and the time once; no summary repeats it",
                  "made from the scope signed at 3 Nov 15:01 by Alex Example, QA manager" in made and "recorded at" in made
                  and "GLN: the customer" in dt and "signed at" not in " ".join(x["t"] for v in sm.values() for x in v), made)
            check("the opened draft's first line is the full original title (small)",
                  (page.locator("#twd-drafts .twd-draft .twd-title").first.text_content() or "").startswith(("notice to customer", "First notice", "Update", "instructions for", "notice to consumers")))
            # (text_content: the draft is closed, where Chromium's innerText is "")
            check("no draft is marked superseded while the signature they were made for is in force",
                  dr.locator("[data-twd-stale]").count() == 0)
            banner = page.locator("#s6draft").inner_text()
            check("the rule's banner keeps its meaning: '= Calculated by rule', 'Draft, not sent', 'No agent wrote it' on the rule's part",
                  "Draft, not sent" in banner and "No agent wrote it" in banner and "rule’s content below" in banner
                  and page.locator("#s6draft .tw-mark.rule").count() == 1, banner[:300])
            inj = page.evaluate("() => ({els: document.querySelectorAll('#twd-drafts script').length, d: window.__d})")
            check("<script> in a draft's text is shown as text", inj["els"] == 0 and not inj["d"], inj)
            page.locator("#twd-drafts").scroll_into_view_if_needed()
            shot("notice-drafts.png")
            cd = dr.locator('.twd-draft[data-twd-group="customers"]').first
            cd.locator("> summary").click()
            rule = cd.locator('.twd-rule[data-twd-rule="%s"]' % c1["customer_gln"])
            rt = rule.inner_text() if rule.count() else ""
            check("a customer draft carries the rule's own list for its GLN under '= Calculated by rule' (lots, pallets, trucks)",
                  rule.count() == 1 and rule.locator(".tw-mark.rule").count() == 1 and all(l in rt for l in c1["lots"])
                  and all(t["truck_id"] in rt for t in c1["trucks"]) and ("%s pallets" % c1["pallets"]) in rt, rt[:400])
            check("the draft shows its run line and 'Records it rests on'",
                  "recorded at 3 Nov 15:01 · sample-draft-model" in cd.inner_text() and cd.locator("details").count() == 1)
            f = fit()
            check("the notice drafts fit the 360 px drawer", not f["over"], f)
            cd.scroll_into_view_if_needed()
            shot("customer-draft-open.png")
            tab("alarm")

            # ---- an hour later: the signature is still in force
            call(base, "POST", "advance", {"run": run, "as_of": LATER})
            mock["at"] = LATER
            _page.jump(page, LATER)
            ready(LATER)
            cur = blk().locator(".twd-current")
            check("after the run's clock moved an hour (API), the withdrawal is still shown in force",
                  cur.get_attribute("data-twd-inforce") == "1" and "Withdrawal" in cur.inner_text() and step_state("4.6") == read_state("4.6") == "done",
                  [cur.inner_text(), step_state("4.6"), read_state("4.6")])

            # ---- a second signature: recall replaces the first
            sent = sign("recall", "Alex Example", "QA manager", again=True)
            cur = blk().locator(".twd-current")
            ea = blk().locator(".twd-earlier")
            check("a second signature 'recall' replaces the first; the first goes to a closed 'Earlier signatures'",
                  len(sent) == 1 and sent[0]["step"] == "recall" and "Recall" in cur.inner_text() and cur.get_attribute("data-twd-inforce") == "1"
                  and ea.count() == 1 and ea.get_attribute("open") is None and "Withdrawal" in ea.text_content()
                  and "Replaced by a later signature." in ea.text_content(), [sent, cur.inner_text()])
            run_job('.twd [data-twd-part="5"] [data-twd-agent="regulatory-notification"]')
            tab("not")
            dr = page.locator("#twd-drafts")
            groups = page.evaluate("[...document.querySelectorAll('#twd-drafts .twd-case > .twd-group')].map(g => g.dataset.twdG)")
            stale = page.evaluate("[...document.querySelectorAll('#twd-drafts .twd-case > .twd-group [data-twd-stale]')].map(d => d.dataset.twdGroup)")
            check("after recall: a consumer group; the earlier regulatory run in a closed 'Earlier drafts'",
                  "consumers" in groups and dr.locator(".twd-older").count() == 1 and dr.locator(".twd-older").get_attribute("open") is None, groups)
            check("the customer instructions made before the recall signature are marked superseded (greyed); the new drafts are not",
                  stale == ["instructions"] and "Made for an earlier signed list — superseded" in dr.inner_text(), stale)
            tab("alarm")

            # ---- not in force (GET decisions mocked for this one check)
            def dec_route(route):
                if route.request.method != "GET":
                    return route.continue_()
                resp = route.fetch()
                j = resp.json()
                rows = [d for d in j["data"] if d.get("action") == "sign_scope"]
                if rows:
                    rows[-1]["in_force"] = False
                    rows[-1]["not_in_force_because"] = "the list of lots changed at " + LATER
                route.fulfill(response=resp, body=json.dumps(j))
            page.route("**/api/decisions?*", dec_route)
            refresh()
            page.wait_for_function("() => document.querySelector('.twd .twd-current[data-twd-inforce=\"0\"]')", timeout=120000)
            page.wait_for_function("() => !TWIN.busy", timeout=60000)
            page.wait_for_timeout(800)
            b = blk()
            cur = b.locator(".twd-current")
            bt = b.inner_text()
            check("a signature not in force is greyed with the server's reason in plain words and 'sign again'; the form shows",
                  "twd-off" in (cur.get_attribute("class") or "") and "Signed on an earlier list: the list of lots changed at 3 Nov 16:01." in cur.inner_text()
                  and "Read the new list and sign again." in bt and b.locator(".twd-form").is_visible(), bt[:600])
            check("not in force: the after-signature buttons are disabled with the reason",
                  b.locator('[data-twd-part="5"] [data-twd-agent="recall-coordination"]').is_disabled() and NEEDS in b.locator('[data-twd-part="5"]').inner_text())
            cur.scroll_into_view_if_needed()
            shot("not-in-force.png")
            tab("not")
            stale = page.evaluate("[...document.querySelectorAll('#twd-drafts .twd-case > .twd-group [data-twd-stale]')].map(d => d.dataset.twdGroup)")
            check("not in force: every customer, consumer and instruction draft is marked superseded",
                  sorted(set(stale)) == ["consumers", "customers", "instructions"] and page.locator('#twd-drafts .twd-case > [data-twd-g="authority"] [data-twd-stale]').count() == 0, stale)
            page.unroute("**/api/decisions?*")
            tab("alarm")
            refresh()
            page.wait_for_function("() => document.querySelector('.twd .twd-current[data-twd-inforce=\"1\"]')", timeout=120000)
            page.wait_for_function("() => !TWIN.busy", timeout=60000)

            # ---- a typed name with <script>; a hold
            sent = sign("hold", "<script>window.__s=1</script>Ann", "QA manager", again=True)   # #122: the role is a list now
            cur = blk().locator(".twd-current")
            inj = page.evaluate("() => ({els: document.querySelectorAll('.twd script, .twd b.x').length, s: window.__s})")
            check("<script> in a typed name is shown as text (no element, nothing ran)",
                  "<script>window.__s=1</script>Ann" in cur.inner_text() and inj["els"] == 0 and not inj["s"],
                  [cur.inner_text(), inj])
            check("a hold: one sentence that nothing is asked of customers; the two buttons disabled",
                  "On a hold nothing is asked of customers" in blk().locator('[data-twd-part="5"]').inner_text()
                  and blk().locator('[data-twd-part="5"] [data-twd-agent="regulatory-notification"]').is_disabled())
            f = fit()
            check("with signatures and the form the block still fits 360 px", not f["over"], f)

            # ---- looking back before the signatures
            n_act = len(posted("/api/actions"))
            _page.jump(page, AT0)
            ready(AT0)
            b = blk()
            check("looking back at 15:00: no signature, no form, no agent button, a sentence why; nothing posted",
                  b.locator("[data-twd-sig]").count() == 0 and b.locator("[data-twd-form]").count() == 0
                  and b.locator("[data-twd-agent]").count() == 0 and "looking back" in b.inner_text()
                  and len(posted("/api/actions")) == n_act, b.inner_text()[:400])
            check("no page error, console error or dialog", not errors, errors[:6])
        finally:
            browser.close()
    (out / "decisions-evidence.json").write_text(json.dumps(CHECKS, indent=2) + "\n", encoding="utf-8")
    failed = [c for c in CHECKS if not c["pass"]]
    print("RESULT decisions ran=%d failed=%d" % (len(CHECKS), len(failed)))
    return not failed


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
