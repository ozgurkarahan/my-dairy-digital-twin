"""The planned actions after the signature and one approval per kind (plan task 5E, issue #63): a signature makes
the rule plan the next actions of its signed step, each tied to that signature, and writes the case's new stage
in the Supervisor's log; a changed list or a later signature withdraws them; the decision approve_action records
name, role, story time and the exact drafts (ids and a hash of their text) of ONE kind, and nothing else.

Written from docs/plan-incident-supervisor.md ("The path, step by step", rows 7 and 8 and the rules under the
table; Wave 5, rows 5A, 5B and 5E), not from the builder's code. No model: the agents are the stub Supervisor
(tests/twin/agents/_tools/stub_supervisor.py), whose drafts' titles the test gives (TWIN_STUB_DRAFTS_<AGENT>).
One alarm run (S-26-1159, which opens CASE/S-26-1159) is made ONCE; every test works on a copy of it. The server
runs in this process on a free port. Everything this suite writes goes to tests/_out/lane-jobs (planned-runs,
planned-logs, planned-out).

Run from the repository root:
    python -B tests/twin/groups/agentjobs.py
"""
import gc
import hashlib
import http.client
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import threading
import time
import unittest
from contextlib import closing
from urllib.parse import quote

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support
OUT = _support.out("lane-jobs")
import twin_server as api
import twin_state
jobs = api.jobs

AT = "2026-11-03T15:00"
LATER = "2026-11-03T15:01"
RUNS = OUT / "planned-runs"
STUB = Path(__file__).resolve().parent / "_tools" / "stub_supervisor.py"
COMMAND = [sys.executable, "-B", str(STUB)]
CASE = "CASE/S-26-1159"
PERSON = {"name": "Alex Example", "role": "QA manager"}
RN, RC = "regulatory-notification", "recall-coordination"
ENV = ["TWIN_STUB_MODE"] + ["TWIN_STUB_DRAFTS_" + a.upper().replace("-", "_") for a in (RN, RC)]
# The fixed words code writes at the start of each kind's draft titles (recall_procedure.json, actions.kinds).
FIRST = ["Draft: First notice to the authority, case CASE/S-26-1159, version 1"]
UPDATE = "Draft: Update to the authority, case CASE/S-26-1159, version 1"
CUSTOMERS = ["Draft: notice to customer Retail One (GLN 5790000000001), case CASE/S-26-1159",
             "Draft: notice to customer Wholesale Two (GLN 5790000000002), case CASE/S-26-1159"]
CONSUMERS = "Draft: notice to consumers, case CASE/S-26-1159"
INSTRUCTIONS = ["Draft: instructions for Retail One (GLN 5790000000001), scope 2026-11-03T15:00",
                "Draft: instructions for Wholesale Two (GLN 5790000000002), scope 2026-11-03T15:00"]
WITHDRAWAL = ["authority_update", "customer_notices", "customer_instructions"]
RECALL = ["authority_update", "customer_notices", "consumer_notice", "customer_instructions"]
SAVED = None


def setUpModule():
    global SAVED
    SAVED = (twin_state.RUNS, jobs.OUT, jobs.LOGS, jobs.COMMAND, jobs.TIME_LIMIT)
    shutil.rmtree(RUNS, ignore_errors=True)
    twin_state.RUNS = RUNS
    jobs.OUT, jobs.LOGS = OUT / "planned-out", OUT / "planned-logs"
    shutil.rmtree(jobs.LOGS, ignore_errors=True)
    jobs.set_command(COMMAND)
    api._create_run("base", AT)
    api.write("intake", {"run": "base", "as_of": AT, "email":
                         "Sample: S-26-1159\nResult: detected\nReport: Synthetic positive"})
    os.environ["TWIN_STUB_AS_OF"] = AT


def tearDownModule():
    api.records.use_db(api.DATABASES["twin"])
    gc.collect()
    shutil.rmtree(RUNS, ignore_errors=True)
    twin_state.RUNS, jobs.OUT, jobs.LOGS, jobs.COMMAND, jobs.TIME_LIMIT = SAVED
    for name in ENV + ["TWIN_STUB_AS_OF"]:
        os.environ.pop(name, None)


def call(port, method, target, body=None, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
    try:
        headers = dict(headers or {})
        if body is not None:
            body = json.dumps(body).encode("utf-8")
            headers.setdefault("Content-Type", "application/json")
        conn.request(method, target, body=body, headers=headers)
        response = conn.getresponse()
        return response.status, json.loads(response.read())
    finally:
        conn.close()


class PlannedActions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.http = api.make_server(0)
        cls.port = cls.http.server_port
        cls.origin = "http://127.0.0.1:%d" % cls.port
        cls.thread = threading.Thread(target=cls.http.serve_forever, daemon=True)
        cls.thread.start()
        cls.count = 0

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.thread.join(timeout=30)
        cls.http.server_close()

    def setUp(self):
        self.runs = []
        for name in ENV:
            os.environ.pop(name, None)
        os.environ["TWIN_STUB_MODE"] = "post"
        jobs.set_command(COMMAND)

    def tearDown(self):
        stop = time.monotonic() + 60
        while jobs._CURRENT is not None and time.monotonic() < stop:
            time.sleep(0.2)
        api.records.use_db(api.DATABASES["twin"])
        gc.collect()
        for run in self.runs:
            shutil.rmtree(RUNS / run, ignore_errors=True)

    # ---------------------------------------------------------------- helpers
    def req(self, method, target, body=None):
        return call(self.port, method, target, body, {"Origin": self.origin})

    def ok(self, method, target, body=None, status=200):
        got, answer = self.req(method, target, body)
        self.assertEqual(got, status, answer)
        return answer

    def fresh(self):
        type(self).count += 1
        run = "p%02d" % self.count
        shutil.copytree(RUNS / "base", RUNS / run)
        self.runs.append(run)
        self.ok("POST", "/api/actions", {"run": run, "as_of": AT, "request_id": "start-" + run,
                                         "action": "start-investigation", "target": CASE, **PERSON})
        return run

    def drafts(self, agent, titles):
        os.environ["TWIN_STUB_DRAFTS_" + agent.upper().replace("-", "_")] = json.dumps(titles)

    def chain(self, run):
        self.ok("POST", "/api/agent-jobs", {"run": run, "as_of": AT, "agent": "incident-run", "case_id": CASE},
                status=202)
        stop = time.monotonic() + 90
        while time.monotonic() < stop:
            job = self.ok("GET", "/api/agent-jobs?run=" + run)["job"]
            if job and job["state"] == "ended":
                return job
            time.sleep(0.2)
        self.fail("the chain did not end")

    def investigated(self):
        """A run whose investigation is done, the first notice drafted (one draft)."""
        run = self.fresh()
        self.drafts(RN, FIRST)
        self.assertTrue(self.chain(run)["ok"])
        return run

    def sign(self, run, step, request, at=AT):
        case = self.ok("GET", "/api/cases?run=%s&as_of=%s" % (run, quote(at)))["data"]["cases"][0]
        return self.ok("POST", "/api/actions", {
            "run": run, "as_of": at, "request_id": request, "action": "sign_scope", "target": CASE,
            "step": step, "scope_version": case["snapshot_at"], **PERSON})["data"]["decision"]

    def drafted(self, run, rn, rc=None):
        """The chain drafts after the signature: rn are the titles of Regulatory Notification, rc of Recall
        Coordination (None: no draft)."""
        self.drafts(RN, rn)
        if rc is not None:
            self.drafts(RC, rc)
        else:
            os.environ.pop("TWIN_STUB_DRAFTS_RECALL_COORDINATION", None)
        self.assertEqual(self.chain(run)["state"], "ended")

    def case(self, run, at=AT):
        answer = self.ok("GET", "/api/procedure?run=%s&as_of=%s" % (run, quote(at)))
        return next(c for c in answer["data"]["cases"] if c["case_id"] == CASE)

    def planned(self, run, at=AT):
        return self.case(run, at)["next"]["planned"]

    def row(self, run, kind, signature, at=AT):
        return next(r for r in self.planned(run, at) if r["kind"] == kind and r["signature"] == signature)

    def log(self, run, at=AT):
        return self.ok("GET", "/api/supervisor-log?run=%s&as_of=%s" % (run, quote(at)))["data"]

    def decisions(self, run, at=AT):
        return self.ok("GET", "/api/decisions?run=%s&as_of=%s" % (run, quote(at)))["data"]

    def approve(self, run, kind, signature, drafts, request, at=AT, role="QA manager", status=200):
        body = {"run": run, "as_of": at, "request_id": request, "action": "approve_action", "target": CASE,
                "kind": kind, "drafts": drafts, "name": "Alex Example", "role": role}
        if signature is not None:
            body["signature"] = signature
        got, answer = self.req("POST", "/api/actions", body)
        self.assertEqual(got, status, answer)
        return answer

    def refused(self, sentence, *args, **kwargs):
        answer = self.approve(*args, status=kwargs.pop("status", 409), **kwargs)
        self.assertEqual(answer.get("error"), sentence, answer)

    def approvals(self, run, at=AT):
        return [d for d in self.decisions(run, at) if d["action"] == "approve_action"]

    # ---------------------------------------------------------------- 5A: a signature plans the actions
    def test_01_a_withdrawal_plans_its_actions_tied_to_the_signature_and_writes_its_stage(self):
        run = self.investigated()
        self.assertEqual([(r["kind"], r["state"]) for r in self.planned(run)], [("first_notice", "drafts_ready")])
        self.assertEqual([r for r in self.log(run) if r["event"] == "stage"], [])
        self.sign(run, "withdrawal", "sign-w")
        rows = self.planned(run)
        self.assertEqual([(r["kind"], r["signature"], r["signed_step"], r["state"]) for r in rows[1:]],
                         [(k, "sign-w", "withdrawal", "being_drafted") for k in WITHDRAWAL])
        stages = [r for r in self.log(run) if r["event"] == "stage"]
        self.assertEqual([(r["signature"], r["state"], r["by"], r["at"]) for r in stages],
                         [("sign-w", api.STAGE_SIGNED % "withdrawal", "Incident Supervisor", AT)])
        # "The two agents prepare the drafts at once": a new chain drafts them; every recipient has its draft.
        self.drafted(run, [UPDATE] + CUSTOMERS, INSTRUCTIONS)
        rows = {r["kind"]: r for r in self.planned(run) if r["signature"] == "sign-w"}
        self.assertEqual({k: (r["state"], len(r["drafts"]), r["basis"]) for k, r in rows.items()},
                         {"authority_update": ("drafts_ready", 1, "log"), "customer_notices": ("drafts_ready", 2, "log"),
                          "customer_instructions": ("drafts_ready", 2, "log")})
        self.assertEqual({r["roles"] and tuple(r["roles"]) for r in rows.values()},
                         {("qa_manager",), ("qa_manager", "logistics_lead")})
        # A signature is not a stage written twice: reads and a refresh leave one stage row.
        self.ok("POST", "/api/advance", {"run": run, "as_of": LATER})
        self.assertEqual(len([r for r in self.log(run, LATER) if r["event"] == "stage"]), 1)

    def test_02_a_later_signature_withdraws_the_actions_of_the_first_and_plans_its_own(self):
        run = self.investigated()
        self.sign(run, "withdrawal", "sign-w")
        self.drafted(run, [UPDATE] + CUSTOMERS, INSTRUCTIONS)
        drafts = self.row(run, "customer_notices", "sign-w")["drafts"]
        self.approve(run, "customer_notices", "sign-w", drafts, "ok-w")
        self.sign(run, "recall", "sign-r")
        rows = self.planned(run)
        self.assertEqual([(r["kind"], r["state"]) for r in rows if r["signature"] == "sign-w"],
                         [(k, "no_longer_in_force") for k in WITHDRAWAL])
        self.assertEqual(self.row(run, "customer_notices", "sign-w")["approved"]["name"], "Alex Example")
        self.assertEqual([(r["kind"], r["state"]) for r in rows if r["signature"] == "sign-r"],
                         [(k, "being_drafted") for k in RECALL])
        self.assertEqual([(r["signature"], r["state"]) for r in self.log(run) if r["event"] == "stage"],
                         [("sign-w", api.STAGE_SIGNED % "withdrawal"), ("sign-r", api.STAGE_SIGNED % "recall")])
        old = next(d for d in self.approvals(run) if d["request_id"] == "ok-w")
        self.assertEqual((old["in_force"], old["not_in_force_because"]),
                         (False, "its signature is no longer in force"))
        self.refused(api.APPROVE_NOT_IN_FORCE, run, "authority_update", "sign-w",
                     self.row(run, "authority_update", "sign-w")["drafts"], "late-w")
        # The recall's own drafts, the consumer notice included, and its approval matrix.
        self.drafted(run, [UPDATE] + CUSTOMERS + [CONSUMERS], INSTRUCTIONS)
        consumer = self.row(run, "consumer_notice", "sign-r")
        self.assertEqual((consumer["state"], consumer["roles"]), ("drafts_ready", ["managing_director"]))
        self.refused(api.APPROVE_ROLE % ("3", "managing director"), run, "consumer_notice", "sign-r",
                     consumer["drafts"], "md-1")
        self.approve(run, "consumer_notice", "sign-r", consumer["drafts"], "md-2", role="Managing director")
        self.assertEqual(self.row(run, "consumer_notice", "sign-r")["state"], "approved")

    def test_03_a_changed_list_withdraws_the_actions_and_writes_a_stage_row_once(self):
        run = self.investigated()
        self.sign(run, "withdrawal", "sign-w")
        self.drafted(run, [UPDATE] + CUSTOMERS, INSTRUCTIONS)
        update = self.row(run, "authority_update", "sign-w")["drafts"]
        self.approve(run, "authority_update", "sign-w", update, "ok-u")
        path, ledger = api._run_paths(run)
        with closing(sqlite3.connect(ledger)) as conn:      # one lot moves from affected to uncertain
            payload = json.loads(conn.execute("SELECT payload FROM snapshots WHERE case_id=? AND as_of=?",
                                              (CASE, AT)).fetchone()[0])
            payload["scope"]["uncertain"].append(payload["scope"]["affected"].pop(0))
            conn.execute("UPDATE snapshots SET payload=? WHERE case_id=? AND as_of=?", (json.dumps(payload), CASE, AT))
            conn.commit()
        self.assertEqual({r["state"] for r in self.planned(run) if r["signature"] == "sign-w"},
                         {"no_longer_in_force"})
        self.assertEqual(self.approvals(run)[0]["in_force"], False)
        self.refused(api.APPROVE_NOT_IN_FORCE, run, "customer_notices", "sign-w",
                     self.row(run, "customer_notices", "sign-w")["drafts"], "late-c")
        # The refresh of a case (here called as _refresh calls it) writes the new stage, once.
        for _ in range(2):
            with closing(api._connect(path, "rw")) as conn:
                conn.execute("ATTACH DATABASE ? AS ledger", (str(ledger),))
                conn.execute("BEGIN IMMEDIATE")
                api._write_stage(conn, CASE, AT)
                conn.commit()
        self.assertEqual([(r["signature"], r["state"]) for r in self.log(run) if r["event"] == "stage"],
                         [("sign-w", api.STAGE_SIGNED % "withdrawal"),
                          ("sign-w", api.STAGE_WITHDRAWN % ("the list of lots changed at %s" % AT))])

    # ---------------------------------------------------------------- 5B: one approval per kind
    def test_04_an_approval_records_name_role_and_the_exact_drafts_and_is_replayed_at_its_time(self):
        run = self.investigated()
        self.sign(run, "withdrawal", "sign-w")
        self.drafted(run, [UPDATE] + CUSTOMERS, INSTRUCTIONS)
        self.ok("POST", "/api/advance", {"run": run, "as_of": LATER})
        drafts = self.row(run, "customer_notices", "sign-w", LATER)["drafts"]
        self.assertEqual(len(drafts), 2)
        _, ledger = api._run_paths(run)

        def counts():
            with closing(sqlite3.connect(ledger)) as conn:
                return {t: conn.execute('SELECT count(*) FROM "%s"' % t).fetchone()[0]
                        for (t,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
                        if t != "decisions"}
        before = counts()
        answer = self.approve(run, "customer_notices", "sign-w", list(reversed(drafts)), "ok-c", at=LATER)
        self.assertEqual(counts(), before, "an approval wrote something else than its decision")
        self.assertIsNone(jobs._CURRENT, "an approval started an agent")
        decision = answer["data"]["decision"]
        with closing(sqlite3.connect(ledger)) as conn:
            texts = {r[0]: [r[0], r[1], r[2]] for r in conn.execute(
                "SELECT finding_id,title,text FROM agent_findings")}
            cursor = conn.execute("SELECT value FROM meta WHERE key='cursor'").fetchone()[0]
        expected = hashlib.sha256(json.dumps([texts[d] for d in sorted(drafts)], sort_keys=True,
                                             ensure_ascii=True).encode()).hexdigest()
        self.assertEqual({k: decision[k] for k in ("action", "target", "kind", "signature", "drafts", "name", "role",
                                                   "decided_at", "in_force")},
                         {"action": "approve_action", "target": CASE, "kind": "customer_notices",
                          "signature": "sign-w", "drafts": sorted(drafts), "name": "Alex Example",
                          "role": "QA manager", "decided_at": LATER, "in_force": True})
        self.assertEqual(decision["drafts_hash"], expected)
        self.assertEqual(cursor, LATER)
        row = self.row(run, "customer_notices", "sign-w", LATER)
        self.assertEqual((row["state"], row["approved"]),
                         ("approved", {"name": "Alex Example", "role": "QA manager", "at": LATER,
                                       "drafts": sorted(drafts)}))
        # Only that kind: the others still wait.
        self.assertEqual(self.row(run, "authority_update", "sign-w", LATER)["state"], "drafts_ready")
        # Replayed at its time: before it, nothing; the same answer on every read.
        self.assertEqual(self.row(run, "customer_notices", "sign-w", AT)["state"], "drafts_ready")
        self.assertEqual(self.approvals(run, AT), [])
        self.assertEqual(self.planned(run, LATER), self.planned(run, LATER))
        # A retry gives the same decision back; the kind cannot be approved twice on the same drafts.
        again = self.approve(run, "customer_notices", "sign-w", list(reversed(drafts)), "ok-c", at=LATER)
        self.assertTrue(again["data"]["duplicate"])
        self.refused(api.APPROVE_DONE % ("Alex Example", "QA manager", LATER), run, "customer_notices", "sign-w",
                     drafts, "ok-c2", at=LATER)
        self.assertEqual(len(self.approvals(run, LATER)), 1)

    def test_05_no_approval_without_a_draft_on_changed_drafts_for_another_role_or_out_of_shape(self):
        run = self.investigated()
        self.sign(run, "withdrawal", "sign-w")
        # Being drafted: no draft yet.
        self.refused(api.APPROVE_NO_DRAFT, run, "authority_update", "sign-w", ["x/F01"], "r1")
        self.drafted(run, [UPDATE] + CUSTOMERS, None)      # Recall Coordination writes no draft
        instructions = self.row(run, "customer_instructions", "sign-w")
        self.assertEqual((instructions["state"], instructions["drafts"]), ("no_draft", []))
        self.refused(api.APPROVE_NO_DRAFT, run, "customer_instructions", "sign-w", ["x/F01"], "r2")
        notices = self.row(run, "customer_notices", "sign-w")["drafts"]
        self.refused(api.APPROVE_CHANGED, run, "customer_notices", "sign-w", notices[:1], "r3")
        self.refused(api.APPROVE_ROLE % ("3", "QA manager"), run, "customer_notices", "sign-w", notices, "r4",
                     role="logistics lead")
        self.refused(api.APPROVE_NOT_PLANNED, run, "consumer_notice", "sign-w", notices, "r5",
                     role="managing director")
        self.refused(api.APPROVE_SHAPE, run, "customer_notices", None, notices, "r6", status=400)
        self.refused(api.APPROVE_SHAPE, run, "customer_notices", "sign-w", [], "r7", status=400)
        got, answer = self.req("POST", "/api/actions", {
            "run": run, "as_of": AT, "request_id": "r8", "action": "approve_action", "target": CASE,
            "kind": "first_notice", "signature": "sign-w", "drafts": notices, **PERSON})
        self.assertEqual((got, answer.get("error")), (400, api.APPROVE_SHAPE))
        self.assertEqual(self.approvals(run), [])

    def test_06_the_first_notice_is_approved_without_a_signature_by_a_role_ap01_allows(self):
        run = self.investigated()
        first = self.row(run, "first_notice", None)
        self.assertEqual((first["state"], len(first["drafts"])), ("drafts_ready", 1))
        self.refused(api.APPROVE_ROLE % ("3", "QA manager or on-call duty manager"), run, "first_notice", None,
                     first["drafts"], "f0", role="logistics lead")
        self.approve(run, "first_notice", None, first["drafts"], "f1", role="on-call duty manager")
        row = self.row(run, "first_notice", None)
        self.assertEqual((row["state"], row["approved"]["role"]), ("approved", "on-call duty manager"))
        self.assertEqual(self.approvals(run)[0]["in_force"], True)
        # The signature does not withdraw the first notice's approval.
        self.sign(run, "hold", "sign-h")
        self.assertEqual(self.row(run, "first_notice", None)["state"], "approved")
        self.assertEqual([(r["kind"], r["signature"]) for r in self.planned(run)][1:],
                         [("authority_update", "sign-h")])

    def test_07_a_run_again_after_the_approval_leaves_it_on_the_earlier_draft(self):
        run = self.investigated()
        self.sign(run, "withdrawal", "sign-w")
        self.drafted(run, [UPDATE] + CUSTOMERS, INSTRUCTIONS)
        first = self.row(run, "authority_update", "sign-w")["drafts"]
        self.approve(run, "authority_update", "sign-w", first, "ok-u")
        # Regulatory Notification run again by hand: a newer draft of the update.
        record = {
            "agent_run_id": "AR-again-%d" % time.time_ns(), "agent": RN, "case_id": CASE, "status": "completed",
            "runner": "test", "provider": "none", "model": "none", "system": "s", "prompt": "p", "answer": "",
            "input_tokens": None, "output_tokens": None, "cost": None, "cost_note": "No model was called.",
            "wall_started": "2026-11-18T10:00:00Z", "wall_seconds": 0.0,
            "tool_calls": [{"seq": 1, "tool": "twin_notice", "args": {}, "answer": "x"}], "refused": [],
            "findings": [{"kind": "finding", "title": UPDATE + ", run again", "text": "A newer draft.", "lots": [],
                          "evidence": [{"seq": 1, "record": "x"}], "proposed_change": None}]}
        self.ok("POST", "/api/agent-runs", {"run": run, "as_of": AT, "agent_run": record})
        row = self.row(run, "authority_update", "sign-w")
        self.assertEqual(row["state"], "earlier_draft_approved")
        self.assertEqual(row["approved"]["drafts"], first)
        self.assertNotEqual(row["drafts"], first)
        steps = {s["id"]: s for s in self.case(run)["steps"]}
        self.assertEqual(steps["4.8"]["note"], "an earlier draft is approved; the newer draft is not")
        # The newer draft rests on its title alone (a run made by hand): it is not approved here.
        self.refused(api.APPROVE_BY_HAND, run, "authority_update", "sign-w", row["drafts"], "ok-u2")

    # ---------------------------------------------------------------- review 5F
    def test_08_start_and_signature_take_only_the_roles_ap01_allows(self):
        """#122, reproductions A1, A3, A4 of review 5F: the start and the signature refuse a role AP-01 §3 does not
        allow for their step (409, a fixed sentence naming the roles); a QA manager is accepted; nothing is written."""
        type(self).count += 1
        run = "p%02d" % self.count
        shutil.copytree(RUNS / "base", RUNS / run)
        self.runs.append(run)
        start = {"run": run, "as_of": AT, "action": "start-investigation", "target": CASE}
        for request, who in (("a1", {"name": "Alex Example", "role": "intern"}),
                             ("a4", {"name": "-", "role": "-"})):
            got, answer = self.req("POST", "/api/actions", {**start, "request_id": request, **who})
            self.assertEqual((got, answer.get("error")),
                             (409, api.DECISION_ROLE % ("3", "QA manager", "start the investigation")))
        self.assertEqual(self.decisions(run), [])
        self.ok("POST", "/api/actions", {**start, "request_id": "a1-ok", "name": "Alex Example",
                                         "role": " qa MANAGER "})
        case = self.ok("GET", "/api/cases?run=%s&as_of=%s" % (run, quote(AT)))["data"]["cases"][0]
        sign = {"run": run, "as_of": AT, "action": "sign_scope", "target": CASE, "step": "withdrawal",
                "scope_version": case["snapshot_at"]}
        for request, who in (("a3", {"name": "Alex Example", "role": "intern"}),
                             ("a4s", {"name": "-", "role": "-"}),
                             ("a3b", {"name": "Alex Example", "role": "on-call duty manager"})):
            got, answer = self.req("POST", "/api/actions", {**sign, "request_id": request, **who})
            self.assertEqual((got, answer.get("error")),
                             (409, api.DECISION_ROLE % ("3", "QA manager", "sign the scope")))
        self.assertEqual([d["action"] for d in self.decisions(run)], ["start-investigation"])
        self.assertEqual([r for r in self.log(run) if r["event"] == "stage"], [])
        self.sign(run, "withdrawal", "sign-ok")
        self.assertEqual([d["role"] for d in self.decisions(run)], ["qa MANAGER", "QA manager"])
        # A decision recorded before the check, with a role typed freely (an old run folder): still read, in force.
        _, ledger = api._run_paths(run)
        with closing(sqlite3.connect(ledger)) as conn:
            conn.execute("UPDATE decisions SET role='intern' WHERE request_id='sign-ok'")
            conn.commit()
        old = next(d for d in self.decisions(run) if d["request_id"] == "sign-ok")
        self.assertEqual((old["role"], old["in_force"]), ("intern", True))
        self.assertEqual([(r["kind"], r["state"]) for r in self.planned(run) if r["signature"] == "sign-ok"],
                         [(k, "being_drafted") for k in WITHDRAWAL])


if __name__ == "__main__":
    unittest.main(verbosity=2)
