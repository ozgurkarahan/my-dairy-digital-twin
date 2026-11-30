"""Wave 5 (issue #63) in a scripted browser: after the signature, the planned actions with their states, "Start the drafts",
one approval per kind in Notices, a refusal shown on the page, and the same state after a reload.

    python -B tests/twin/agents/planned_page_check.py [--port 8857] [--out tests/_out/agentspage/planned]

It starts ITS OWN twin server on --port (default TWIN_PLANNED_PORT or 8857; --base, given by the group agentspage, is not
used: this check needs a server whose agent command is the stub Supervisor), with its runs under --out/runs, and stops it
at the end. No model: the stub (tests/twin/agents/_tools/stub_supervisor.py) posts records whose drafts' titles this script
gives (TWIN_STUB_DRAFTS_<AGENT>, and _SIGNED for the drafts after a signature). The chain runs for real (its log, the step's
secret), so the drafts after the signature rest on the Supervisor's log and can be approved. Nothing is mocked.
Written from docs/plan-incident-supervisor.md ("The path, step by step", rows 6 to 9; Wave 5, row 5C).
Prints PASS/FAIL lines and RESULT planned ran=N failed=M. Python Playwright, Chromium, headless, 1600x1000.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tests" / "twin" / "page"))
import _page  # noqa: E402

AT = "2026-11-03T15:00"
SAMPLE = "S-26-1159"
CASE = "CASE/" + SAMPLE
STUB = Path(__file__).resolve().parent / "_tools" / "stub_supervisor.py"
FIRST = ["Draft: First notice to the authority, case %s, no signed scope in force" % CASE]
SIGNED_RN = ["Draft: Update to the authority, case %s, scope signed" % CASE,
             "Draft: notice to customer Retail One, GLN 5790000000001, case %s" % CASE,
             "Draft: notice to customer Wholesale Two, GLN 5790000000002, case %s" % CASE]
SIGNED_RC = ["Draft: instructions for Retail One (GLN 5790000000001), scope signed",
             "Draft: instructions for Wholesale Two (GLN 5790000000002), scope signed"]
CHECKS = []


def check(name, ok, detail=None):
    CHECKS.append({"check": name, "pass": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + ("" if ok or detail is None else " | " + json.dumps(detail)[:600]), flush=True)


def up(port):
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=int(os.environ.get("TWIN_PLANNED_PORT") or 8857))
    p.add_argument("--base", default=None, help="ignored (the group's server); this check starts its own")
    p.add_argument("--out", default=str(ROOT / "tests" / "_out" / "agentspage" / "planned"))
    a = p.parse_args(argv)
    out = Path(a.out)
    runs = out / "runs"
    shutil.rmtree(runs, ignore_errors=True)
    runs.mkdir(parents=True, exist_ok=True)
    if up(a.port):
        print("FAIL port %d is already in use; give --port or TWIN_PLANNED_PORT" % a.port)
        print("RESULT planned ran=1 failed=1")
        return False
    base = "http://127.0.0.1:%d" % a.port
    origin = {"Origin": base}
    env = dict(os.environ, TWIN_RUNS=str(runs), PYTHONIOENCODING="utf-8", TWIN_STUB_AS_OF=AT, TWIN_STUB_MODE="post",
               TWIN_AGENT_COMMAND=json.dumps([sys.executable, "-B", str(STUB)]),
               TWIN_STUB_DRAFTS_REGULATORY_NOTIFICATION=json.dumps(FIRST),
               TWIN_STUB_DRAFTS_REGULATORY_NOTIFICATION_SIGNED=json.dumps(SIGNED_RN),
               TWIN_STUB_DRAFTS_RECALL_COORDINATION=json.dumps(SIGNED_RC))
    log = (out / "server.log").open("w", encoding="utf-8")
    server = subprocess.Popen([sys.executable, "-B", str(ROOT / "backend" / "twin" / "twin_server.py"), "--port", str(a.port)],
                              cwd=str(ROOT), env=env, stdout=log, stderr=subprocess.STDOUT)
    try:
        for _ in range(240):
            if up(a.port):
                break
            if server.poll() is not None:
                break
            time.sleep(0.25)
        return work(base, origin, out)
    finally:
        server.terminate()
        try:
            server.wait(timeout=20)
        except subprocess.TimeoutExpired:
            server.kill()
        log.close()


def call(base, method, endpoint, body=None, headers=None, **params):
    """(status, answer)."""
    url = base + "/api/" + endpoint + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def data(base, method, endpoint, body=None, headers=None, **params):
    status, answer = call(base, method, endpoint, body, headers, **params)
    if status >= 300:
        raise SystemExit("%s %s answered %d: %s" % (method, endpoint, status, answer))
    return answer.get("data", answer)


def wait_job(base, run, limit=120):
    stop = time.monotonic() + limit
    while time.monotonic() < stop:
        job = data(base, "GET", "agent-jobs", run=run).get("job")
        if job and job["state"] == "ended":
            return job
        time.sleep(0.5)
    raise SystemExit("the chain did not end")


def work(base, origin, out):
    run = "pp-" + time.strftime("%m%d-%H%M%S")
    data(base, "POST", "runs", {"run": run, "as_of": AT})
    data(base, "POST", "intake", {"run": run, "as_of": AT, "email": "Sample: %s\nResult: detected\n"
                                  "Report: Synthetic lab report: Listeria monocytogenes detected." % SAMPLE})
    data(base, "POST", "actions", {"run": run, "as_of": AT, "request_id": "start-pp", "action": "start-investigation",
                                   "target": CASE, "name": "Alex Example", "role": "QA manager"}, origin)
    data(base, "POST", "agent-jobs", {"run": run, "as_of": AT, "agent": "incident-run", "case_id": CASE}, origin)
    first = wait_job(base, run)

    def planned():
        cs = data(base, "GET", "procedure", run=run, as_of=AT)["cases"]
        return {(r["kind"], r["signature"]): r for r in cs[0]["next"]["planned"]}

    check("setup: the investigation's chain ran with the stub; the first notice has its one draft",
          first["state"] == "ended" and len(planned()[("first_notice", None)]["drafts"]) == 1, first)
    errors, posts = [], []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, args=_page.CHROMIUM)
        try:
            page = browser.new_page(viewport={"width": 1600, "height": 1000})
            page.on("pageerror", lambda e: errors.append(str(e)))
            # the browser's own line for the one refusal this check provokes (409) is expected; any other is a fault
            page.on("console", lambda m: errors.append(m.text) if m.type == "error"
                    and "status of 409" not in m.text else None)
            page.on("request", lambda r: posts.append((r.url.split("/api/")[-1].split("?")[0], json.loads(r.post_data or "{}")))
                    if r.method == "POST" and "/api/" in r.url else None)

            def ready():
                page.wait_for_function("at => window.TWIN && TWIN.ready && !TWIN.busy && TWIN.as_of===at", arg=AT, timeout=300000)
                page.wait_for_timeout(700)

            def waits():
                _page.sheet(page, "waits")
                page.wait_for_selector("#ly-s-waits .sv-steps li.sv-step", timeout=30000)

            def p5():
                return page.locator('#ly-s-waits .twd [data-twd-part="5"]').first

            def stands():
                n = page.locator("#ly-s-waits .twd-stands")
                return n.first.inner_text() if n.count() else ""

            def plan_states():
                return page.evaluate("() => Object.fromEntries([...document.querySelectorAll('#ly-s-waits .twd-plan li')]"
                                     ".map(l => [l.dataset.twdPlan.split('|')[0], l.dataset.state]))")

            def step(sid):
                return page.evaluate("id => { const e = document.querySelector('#ly-s-waits .sv-step[data-step=\"' + id + '\"]');"
                                     " return e && e.dataset.state }", sid)

            def settle(cond, timeout=20000):
                try:
                    page.wait_for_function(cond, timeout=timeout)
                    return True
                except Exception:                                     # noqa: BLE001  (the check that follows says what is wrong)
                    return False

            page.goto(_page.with_layout(base + "/twin.html?run=%s&as_of=%s&panel=alarm" % (run, AT)))
            ready()
            waits()
            settle("() => document.querySelector('#ly-s-waits .twd-stands')")
            check("before the signature: one line 'Where the case stands' and the first notice planned, no button by hand",
                  "no signature in force" in stands() and plan_states() == {"first_notice": "drafts_ready"}
                  and p5().locator('[data-twd-agent="regulatory-notification"]').count() == 0, [stands(), plan_states()])

            # ---- sign: withdrawal
            b = page.locator("#ly-s-waits .twd").first
            b.locator('[data-twd-f="step"][value="withdrawal"]').check()
            b.locator('[data-twd-f="name"]').fill("Alex Example")
            b.locator('[data-twd-f="role"]').select_option("QA manager")   # review 5F (#122)
            with page.expect_response(lambda r: "/api/actions" in r.url, timeout=30000):
                b.locator("[data-twd-sign]").click()
            fresh = settle("() => document.querySelector('#ly-s-waits .sv-step[data-step=\"4.6\"]')?.dataset.state === 'done'"
                           " && document.querySelectorAll('#ly-s-waits .twd-plan li').length === 4", 15000)
            sig = next(d for d in data(base, "GET", "decisions", run=run, as_of=AT) if d["action"] == "sign_scope")
            check("within 15 s of the signature the steps say 4.6 done and 4.7 next (lead's finding 2)",
                  fresh and step("4.6") == "done" and step("4.7") == "next", [step("4.6"), step("4.7")])
            st = stands()
            check("after the signature: the line, the list and the count agree: 0 of 4 approved, four actions listed (lead's finding 1)",
                  "signed for a withdrawal at" in st and "0 of 4 planned actions approved" in st
                  and plan_states() == {"first_notice": "drafts_ready", "authority_update": "being_drafted",
                                        "customer_notices": "being_drafted", "customer_instructions": "being_drafted"},
                  [st, plan_states()])
            check("the signature started nothing: no POST agent-jobs after it", not [u for u, _ in posts if u == "agent-jobs"], posts)
            nb = p5().locator("[data-twd-notstarted]")
            check("'Signed; the drafts are not started.' with 'Start the drafts', and no button by hand",
                  nb.count() == 1 and nb.inner_text().startswith("Signed; the drafts are not started.")
                  and p5().locator('[data-twd-agent="incident-run"]').count() == 1
                  and p5().locator('[data-twd-agent="regulatory-notification"],[data-twd-agent="recall-coordination"]').count() == 0,
                  p5().inner_text()[:500])

            # ---- Start the drafts: the chain drafts after the signature
            p5().locator('[data-twd-agent="incident-run"]').click()
            page.wait_for_timeout(500)
            job = wait_job(base, run)
            sent = [b_ for u, b_ in posts if u == "agent-jobs"]
            check("'Start the drafts' posts exactly {run, as_of, agent: incident-run, case_id}",
                  sent == [{"run": run, "as_of": AT, "agent": "incident-run", "case_id": CASE}], sent)
            done = settle("() => !(window.TWA && TWA.running()) && document.querySelector('#ly-s-waits .twd-plan li[data-state=\"drafts_ready\"]')"
                          " && document.querySelectorAll('#ly-s-waits .twd-plan li[data-state=\"drafts_ready\"]').length === 4", 60000)
            check("after the drafts: the four actions read 'drafts ready', the button is gone",
                  done and job["state"] == "ended" and p5().locator('[data-twd-agent="incident-run"]').count() == 0, [plan_states(), job])

            # ---- Notices: every kind with its drafts, every recipient listed, its Approve
            _page.sheet(page, "notices")
            settle("() => document.querySelector('.twd-approvals .twd-kind')")
            settle("() => !TWIN.busy && /Retail One/.test(document.querySelector('.twd-approvals')?.textContent || '')", 60000)
            kinds = page.evaluate("() => [...document.querySelectorAll('.twd-approvals .twd-kind')].map(k => ({k: k.dataset.twdKind.split('|')[0],"
                                  " n: k.querySelectorAll('.twd-recipients li').length, form: !!k.querySelector('[data-twd-aform]'),"
                                  " roles: [...k.querySelectorAll('[data-twd-a=\"role\"] option')].map(o => o.value)}))")
            by = {k["k"]: k for k in kinds}
            check("Notices: one block per kind with its recipients (first 1, update 1, customers 2, instructions 2), each with Approve",
                  {k: (v["n"], v["form"]) for k, v in by.items()} == {"first_notice": (1, True), "authority_update": (1, True),
                                                                     "customer_notices": (2, True), "customer_instructions": (2, True)}, kinds)
            check("the roles offered are AP-01's for the kind",
                  by.get("customer_instructions", {}).get("roles") == ["QA manager", "logistics lead"]
                  and by.get("first_notice", {}).get("roles") == ["QA manager", "on-call duty manager"], kinds)
            names = page.evaluate("() => [...document.querySelectorAll('.twd-kind[data-twd-kind^=\"customer_notices\"] .twd-recipients li')].map(l => l.textContent)")
            check("the recipients are named as the drafts name them", any("Retail One" in n for n in names)
                  and any("Wholesale Two" in n for n in names), names)

            # ---- review 5F (#126): every approval form shows the full text of exactly the drafts it approves, by id, whatever
            #      run they are in: the first notice's draft is in the chain's first run, not the agent's latest run
            texts = page.evaluate("() => Object.fromEntries([...document.querySelectorAll('.twd-approvals .twd-kind')].map(k => [k.dataset.twdKind.split('|')[0],"
                                  " [...k.querySelectorAll('.twd-recipients li')].map(l => [l.dataset.twdDraftid, (l.querySelector('.twd-atext') || {}).textContent || ''])]))")
            ledger = {f["finding_id"]: f["text"] for r in data(base, "GET", "agent-runs", run=run, as_of=AT) for f in r["findings"]}
            rn_runs = [r["agent_run_id"] for r in data(base, "GET", "agent-runs", run=run, as_of=AT) if r["agent"] == "regulatory-notification"]
            fn_ids = planned()[("first_notice", None)]["drafts"]
            check("#126: each approval form draws the full text of its drafts, by id, as the ledger holds it",
                  all(sorted(i for i, _ in texts.get(k, [])) == sorted(v["drafts"]) for (k, s_), v in planned().items()
                      if v["state"] == "drafts_ready" and k in texts)
                  and all(t.strip() and ledger[i].split(": ")[0] in t for rows in texts.values() for i, t in rows), texts)   # times are drawn as the page draws them
            check("#126: the first notice's form after the signature's drafts shows its draft from the earlier run",
                  len(rn_runs) == 2 and fn_ids and fn_ids[0].startswith(rn_runs[0] + "/")
                  and [i for i, _ in texts.get("first_notice", [])] == fn_ids, [rn_runs, fn_ids, texts.get("first_notice")])

            # ---- approve the customer notices
            want = planned()[("customer_notices", sig["request_id"])]["drafts"]
            k = page.locator('.twd-kind[data-twd-kind^="customer_notices"]')
            k.locator('[data-twd-a="name"]').fill("Alex Example")
            k.locator('[data-twd-a="role"]').select_option("QA manager")
            n0 = len(posts)
            with page.expect_response(lambda r: "/api/actions" in r.url, timeout=30000):
                k.locator('[data-twd-aform] button[type="submit"]').click()
            body = next((b_ for u, b_ in posts[n0:] if u == "actions"), {})
            check("Approve posts exactly the contract's fields: the kind, its signature and the ids shown",
                  set(body) == {"run", "as_of", "request_id", "action", "target", "kind", "signature", "drafts", "name", "role"}
                  and body["action"] == "approve_action" and body["kind"] == "customer_notices"
                  and body["signature"] == sig["request_id"] and sorted(body["drafts"]) == sorted(want)
                  and body["role"] == "QA manager" and body["request_id"].startswith("person-"), body)
            ok = settle("() => document.querySelector('.twd-kind[data-twd-kind^=\"customer_notices\"]')?.dataset.state === 'approved'")
            kt = page.locator('.twd-kind[data-twd-kind^="customer_notices"]').inner_text() if ok else ""
            check("Notices: the customer notices read 'Approved by Alex Example (QA manager) at …', without a form",
                  ok and "Approved by Alex Example (QA manager) at 3 Nov 15:00" in kt
                  and page.locator('.twd-kind[data-twd-kind^="customer_notices"] [data-twd-aform]').count() == 0, kt)

            # ---- a refusal shown on the page: the update approved meanwhile by another person, then Approve on the page
            upd = planned()[("authority_update", sig["request_id"])]["drafts"]
            data(base, "POST", "actions", {"run": run, "as_of": AT, "request_id": "other-person", "action": "approve_action",
                                           "target": CASE, "kind": "authority_update", "signature": sig["request_id"],
                                           "drafts": upd, "name": "Sam Example", "role": "QA manager"}, origin)
            k = page.locator('.twd-kind[data-twd-kind^="authority_update"]')
            k.locator('[data-twd-a="name"]').fill("Alex Example")
            with page.expect_response(lambda r: "/api/actions" in r.url, timeout=30000) as resp:
                k.locator('[data-twd-aform] button[type="submit"]').click()
            status = resp.value.status
            page.wait_for_timeout(800)
            msg = page.evaluate("() => (document.querySelector('.twd-kind[data-twd-kind^=\"authority_update\"] .twa-msg') || {}).textContent || ''")
            check("a refusal is shown in the page's words of the server: 'This action is already approved by Sam Example (QA manager) at …'",
                  status == 409 and msg.startswith("This action is already approved by Sam Example (QA manager) at 2026-11-03T15:00"), [status, msg])

            # ---- Your decisions after the approvals, then a reload: the same state
            waits()
            settle("() => /2 of 4 planned actions approved/.test(document.querySelector('#ly-s-waits .twd-stands')?.textContent || '')")
            before = (stands(), plan_states(), step("4.8"))
            check("the line counts the two approvals: '2 of 4 planned actions approved'", "2 of 4 planned actions approved" in before[0], before)
            decided = page.evaluate("() => [...document.querySelectorAll('.ly-decision[data-action=\"approve_action\"]')].map(d => d.textContent)")
            check("Recorded decisions: one line per approval, its kind and who", len(decided) == 2
                  and any("Customer notices" in d and "approved by Alex Example" in d for d in decided), decided)
            page.reload()
            ready()
            waits()
            settle("() => /2 of 4 planned actions approved/.test(document.querySelector('#ly-s-waits .twd-stands')?.textContent || '')", 30000)
            after = (stands(), plan_states(), step("4.8"))
            check("after a reload: the same line, the same states, the same step 4.8 (lead's finding 3)", after == before, [before, after])
            check("no page error, console error or dialog", not errors, errors[:6])

            # ---- a fresh load from the address in a tab that gets no animation frames: no click, no reread; the
            # Supervisor's head, the steps and step 5's planned actions must still be drawn (the lead's findings on the
            # rebased branch: the reads that arrive after the first draw were never drawn). Two cases:
            #   hidden  frames until the page is first ready, none after, and document.hidden true from then on
            #   unshown NO frame ever, while document.hidden stays false (an embedded pane that is not shown)
            stubs = {
                "hidden": """const gone = () => !!(window.TWIN && TWIN.ready);
                    Object.defineProperty(document, 'hidden', {get: gone});
                    Object.defineProperty(document, 'visibilityState', {get: () => gone() ? 'hidden' : 'visible'});
                    window.requestAnimationFrame = function (cb) { return gone() ? 0 : setTimeout(() => cb(performance.now()), 16) };""",
                "unshown": """window.requestAnimationFrame = function () { return 0 };""",
            }
            parts = "() => [!!document.querySelector('#ly-s-waits .sv-head'), !!document.querySelector('#ly-s-waits .sv-steps li.sv-step'), "                     "/2 of 4 planned actions approved/.test(document.querySelector('#ly-s-waits .twd-stands')?.textContent || '')]"
            for case, stub in stubs.items():
                bg = browser.new_page(viewport={"width": 1600, "height": 1000})
                bg.add_init_script(stub)
                bg.goto(_page.with_layout(base + "/twin.html?run=%s&as_of=%s&panel=alarm" % (run, AT)))
                try:
                    bg.wait_for_function("at => window.TWIN && TWIN.ready && !TWIN.busy && TWIN.as_of===at", arg=AT, timeout=120000)
                    bg.wait_for_function("() => (" + parts + ")().every(Boolean)", timeout=20000)
                except Exception:                                 # noqa: BLE001  (the check says what is missing)
                    pass
                got = bg.evaluate(parts) + [bg.evaluate("() => document.hidden")]
                want = [True, True, True, case == "hidden"]
                check("a fresh load from the address in a tab with no animation frames (%s: document.hidden %s) shows the "
                      "Supervisor's head, the steps and 'Where the case stands' within 20 s, without a click or a second read"
                      % (case, "true" if case == "hidden" else "false"), got == want, got)
                bg.close()
        finally:
            browser.close()
    (out / "planned-evidence.json").write_text(json.dumps(CHECKS, indent=2) + "\n", encoding="utf-8")
    failed = [c for c in CHECKS if not c["pass"]]
    print("RESULT planned ran=%d failed=%d" % (len(CHECKS), len(failed)))
    return not failed


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
