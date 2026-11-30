"""The chain of the investigation (plan task 3E): `agent: "incident-run"` on POST /api/agent-jobs runs the
first notice, Lot Scoping and Root-Cause one after the other, logs every step in the Supervisor's log
(GET /api/supervisor-log) and can be stopped (POST /api/agent-jobs/stop). No model: the command is the stub
Supervisor (tests/twin/agents/_tools/stub_supervisor.py), told what to do by TWIN_STUB_MODE_<AGENT>.

Written from docs/plan-incident-supervisor.md ("The path, step by step", row 4 and the rules under the table;
Wave 3, rows 3A, 3B, 3C and 3E) and from the contract the lead fixed for 3C, not from the builder's code.
One alarm run (S-26-1159, which opens CASE/S-26-1159) is made ONCE; every test works on a copy of it, as
test_agent_jobs.py does. The server of class Chain runs in this process on a free port (so that
jobs.TIME_LIMIT can be lowered); class Restart starts the server as a process on TWIN_CHAIN_PORT (default 8856)
because a server stop and a restart cannot be played inside one process. Everything this suite writes goes
to tests/_out/lane-jobs (chain-runs, chain-logs, chain-out, restart-runs).

Run from the repository root:
    python -B tests/twin/groups/agentjobs.py
"""
import gc
import http.client
import json
import os
from pathlib import Path
import shutil
import socket
import sqlite3
import subprocess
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
BEFORE = "2026-11-03T14:59"
LATER = "2026-11-03T15:01"
RUNS = OUT / "chain-runs"
RESTART_RUNS = OUT / "restart-runs"
STUB = Path(__file__).resolve().parent / "_tools" / "stub_supervisor.py"
COMMAND = [sys.executable, "-B", str(STUB)]
CASE = "CASE/S-26-1159"
PERSON = {"name": "Alex Example", "role": "QA manager"}
CHAIN = "incident-run"
STEPS = [("4.4a", "regulatory-notification"), ("4.4b", "lot-scoping"), ("4.4c", "root-cause")]   # the plan, row 4
MODE_VARS = ["TWIN_STUB_MODE"] + ["TWIN_STUB_MODE_" + a.upper().replace("-", "_") for _, a in STEPS]
CHAIN_PORT = int(os.environ.get("TWIN_CHAIN_PORT") or 8856)
SAVED = None


def setUpModule():
    global SAVED
    SAVED = (twin_state.RUNS, jobs.OUT, jobs.LOGS, jobs.COMMAND, jobs.TIME_LIMIT)
    for folder in (RUNS, RESTART_RUNS):
        shutil.rmtree(folder, ignore_errors=True)
    twin_state.RUNS = RUNS
    jobs.OUT, jobs.LOGS = OUT / "chain-out", OUT / "chain-logs"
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
    for name in MODE_VARS:
        os.environ.pop(name, None)


def call(port, method, target, body=None, headers=None):
    """(status, bytes)."""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=120)
    try:
        headers = dict(headers or {})
        if body is not None:
            body = json.dumps(body).encode("utf-8")
            headers.setdefault("Content-Type", "application/json")
        conn.request(method, target, body=body, headers=headers)
        response = conn.getresponse()
        return response.status, response.read()
    finally:
        conn.close()


def alive(pid):
    if sys.platform == "win32":
        listed = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid, "/NH", "/FO", "CSV"],
                                capture_output=True, text=True).stdout
        return ('"%d"' % pid) in listed
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def kill_tree(pid):
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
    else:
        try:
            os.killpg(pid, 9)
        except OSError:
            pass


class Base(unittest.TestCase):
    """Helpers shared by both classes; `port` and `origin` come from the subclass."""
    port = None
    origin = None

    def req(self, method, target, body=None, **headers):
        status, raw = call(self.port, method, target, body, headers)
        return status, json.loads(raw)

    def raw(self, method, target, body=None, **headers):
        return call(self.port, method, target, body, headers)

    def confirm(self, run, at=AT):
        status, answer = self.req("POST", "/api/actions", {
            "run": run, "as_of": at, "request_id": "start-" + run, "action": "start-investigation",
            "target": CASE, **PERSON}, Origin=self.origin)
        self.assertEqual(status, 200, answer)

    def start_chain(self, run, **headers):
        headers.setdefault("Origin", self.origin)
        return self.req("POST", "/api/agent-jobs", {"run": run, "as_of": AT, "agent": CHAIN, "case_id": CASE},
                        **headers)

    def job(self, run):
        status, answer = self.req("GET", "/api/agent-jobs?run=" + run)
        self.assertEqual(status, 200, answer)
        return answer

    def wait_ended(self, run, limit=90, pause=0.2):
        stop = time.monotonic() + limit
        while time.monotonic() < stop:
            answer = self.job(run)
            if answer["job"] and answer["job"]["state"] == "ended":
                return answer
            time.sleep(pause)
        self.fail("the chain did not end within %d s" % limit)

    def log_raw(self, run, at=AT):
        status, raw = self.raw("GET", "/api/supervisor-log?run=%s&as_of=%s" % (run, quote(at)))
        self.assertEqual(status, 200, raw)
        return raw

    def log(self, run, at=AT):
        return json.loads(self.log_raw(run, at))["data"]

    def started(self, run):
        return [(r["step"], r["agent"]) for r in self.log(run) if r["event"] == "step_started"]

    def agent_runs(self, run):
        status, answer = self.req("GET", "/api/agent-runs?run=%s&as_of=%s" % (run, AT))
        self.assertEqual(status, 200, answer)
        return answer["data"]


class Chain(Base):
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

    def fresh(self, confirmed=True):
        type(self).count += 1
        run = "c%02d" % self.count
        shutil.copytree(RUNS / "base", RUNS / run)
        self.runs.append(run)
        if confirmed:
            self.confirm(run)
        return run

    def setUp(self):
        self.runs, self.pids = [], []
        for name in MODE_VARS:
            os.environ.pop(name, None)
        os.environ["TWIN_STUB_MODE"] = "post"
        jobs.set_command(COMMAND)
        jobs.TIME_LIMIT = 660

    def tearDown(self):
        stop = time.monotonic() + 60
        while jobs._CURRENT is not None and time.monotonic() < stop:
            time.sleep(0.2)
        for pid in self.pids:
            kill_tree(pid)
        api.records.use_db(api.DATABASES["twin"])
        gc.collect()
        for run in self.runs:
            shutil.rmtree(RUNS / run, ignore_errors=True)

    def mode(self, agent, value):
        os.environ["TWIN_STUB_MODE_" + agent.upper().replace("-", "_")] = value

    def chain(self, run):
        """Start a chain and wait for its end; returns the ended job."""
        status, answer = self.start_chain(run)
        self.assertEqual(status, 202, answer)
        self.assertEqual((answer["job"]["agent"], answer["job"]["run"]), (CHAIN, run))
        return self.wait_ended(run)["job"]

    def stuck_command(self):
        """A step that never ends and has a child of its own; the pids are written to a file."""
        pids = OUT / ("pids-%d.json" % time.time_ns())
        code = ("import subprocess,sys,json,os,time;"
                "g=subprocess.Popen([sys.executable,'-c','import time; time.sleep(600)']);"
                "open(%r,'w').write(json.dumps([os.getpid(),g.pid]));time.sleep(600)" % str(pids))
        jobs.set_command([sys.executable, "-c", code])
        return pids

    def wait_pids(self, pids):
        stop = time.monotonic() + 30
        while time.monotonic() < stop:
            try:
                found = json.loads(pids.read_text())
                self.pids.extend(found)
                return found
            except (OSError, ValueError):
                time.sleep(0.2)
        self.fail("the step did not start (no pid file)")

    def wait_gone(self, pids, limit=15):
        stop = time.monotonic() + limit
        while time.monotonic() < stop and any(alive(p) for p in pids):
            time.sleep(0.3)
        return [p for p in pids if alive(p)]

    # "The Supervisor runs, one after the other: the first notice to the authority, Lot Scoping, Root-Cause"

    def test_01_one_start_records_the_three_steps_in_order(self):
        run = self.fresh()
        job = self.chain(run)
        self.assertEqual((job["state"], job["ok"], job["agent"]), ("ended", True, CHAIN))
        rows = self.log(run)
        self.assertEqual([r["event"] for r in rows],
                         ["chain_started"] + ["step_started", "step_ended"] * 3 + ["chain_ended"])
        self.assertEqual(self.started(run), STEPS)
        self.assertTrue(all(r["case_id"] == CASE and r["at"] == AT for r in rows), rows)
        self.assertLessEqual(len([r for r in rows if r["event"] == "step_started"]), 6)   # "at most 6 steps a chain"
        by = {r.get("written_by", r.get("by")) for r in rows}
        self.assertEqual(by, {"Incident Supervisor"}, rows)
        # What the agents were run for is what the log says, in the same order.
        self.assertEqual([r["agent"] for r in self.agent_runs(run)], [a for _, a in STEPS])
        # Each step was today's single job: its own log file, three of them for three steps.
        self.assertEqual(len(list(jobs.LOGS.glob(run + "-*.log"))), 3)

    # "Failures: ... the chain does not retry again; it goes on, ends '1 step failed' with 'Run again'.
    #  A step counts as tried once the log says it started."

    def failing_step(self, mode, limit=None):
        run = self.fresh()
        self.mode("lot-scoping", mode)
        if limit:
            jobs.TIME_LIMIT = limit
        job = self.chain(run)
        self.assertFalse(job["ok"], job)
        self.assertRegex(job["reason"], r"\b1\b.*\bstep", "the plan: the chain ends '1 step failed'")
        rows = self.log(run)
        self.assertEqual(self.started(run), STEPS, "the next step still ran, and nothing ran twice")
        events = {(r["step"], r["event"]) for r in rows}
        self.assertIn(("4.4b", "step_failed"), events)
        self.assertNotIn(("4.4b", "step_ended"), events)
        self.assertIn(("4.4c", "step_ended"), events)
        self.assertEqual(len(list(jobs.LOGS.glob(run + "-*.log"))), 3, "the chain started a step again")
        return rows

    def test_02a_a_step_that_fails_and_is_recorded_does_not_stop_the_next_nor_start_again(self):
        self.failing_step("failrec")                 # exit 1, the failed run is in the ledger

    def test_02b_a_step_that_leaves_no_record_does_not_stop_the_next_nor_start_again(self):
        self.failing_step("fail:0")                  # exit 2, nothing in the ledger
        self.assertEqual([r["agent"] for r in self.agent_runs(self.runs[-1])],
                         ["regulatory-notification", "root-cause"])

    def test_02c_a_step_killed_at_its_time_limit_does_not_stop_the_next_nor_start_again(self):
        # jobs.TIME_LIMIT is the hook: the same limit the single job has (660 s), lowered for the test.
        # The other two steps are a stub that posts at once, far under 6 s.
        self.failing_step("forever", limit=6)

    # "The story clock waits during a chain" (also between two steps)

    def test_03_the_clock_is_refused_between_two_steps(self):
        run = self.fresh()
        for agent in ("regulatory-notification", "lot-scoping", "root-cause"):
            self.mode(agent, "sleep:1")
        status, answer = self.start_chain(run)
        self.assertEqual(status, 202, answer)
        refused = tried = 0
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            before = self.job(run)
            if before["job"]["state"] == "ended":
                break
            status, answer = self.req("POST", "/api/advance", {"run": run, "as_of": LATER}, Origin=self.origin)
            after = self.job(run)
            if before["busy"] and after["busy"]:         # the chain held the slot before and after: no gap excuse
                tried += 1
                self.assertEqual((status, answer.get("error")), (409, jobs.ADVANCE_WAITS), (tried, answer))
                refused += 1
            time.sleep(0.05)
        self.assertGreaterEqual(refused, 20, "the clock was tried only %d times during the chain" % refused)
        self.wait_ended(run)
        status, answer = self.req("POST", "/api/advance", {"run": run, "as_of": LATER}, Origin=self.origin)
        self.assertEqual((status, answer["data"]["cursor"]), (200, LATER))

    # "twenty reads during a change of step answer fast"

    def test_04_reads_during_a_change_of_step_answer_fast(self):
        # FAST = every read is answered in under 3.0 s while each step takes 5 s: a read that waited for
        # a step (a lock held through it) would be about 5 s late, whatever the load; a read on an idle
        # server takes some tens of milliseconds, and 1.4 to 2.1 s were seen on a loaded machine (that is
        # why the limit is no longer 1.0 s with 2 s steps: the meaning is "never waits for a step").
        # The reads go on from the chain's start to its end, so they cross both changes of step
        # (4.4a to 4.4b and 4.4b to 4.4c), and there are far more than twenty of them.
        run = self.fresh()
        for agent in ("regulatory-notification", "lot-scoping", "root-cause"):
            self.mode(agent, "sleep:5")
        status, answer = self.start_chain(run)
        self.assertEqual(status, 202, answer)
        targets = ["/api/cases?run=%s&as_of=%s" % (run, AT), "/api/supervisor-log?run=%s&as_of=%s" % (run, AT),
                   "/api/agent-jobs?run=" + run, "/api/agent-runs?run=%s&as_of=%s" % (run, AT),
                   "/api/procedure?run=%s&as_of=%s" % (run, AT)]
        slow, count, worst = [], 0, 0.0
        while True:
            for target in targets:
                began = time.monotonic()
                status, raw = self.raw("GET", target)
                took = time.monotonic() - began
                count += 1
                worst = max(worst, took)
                self.assertEqual(status, 200, (target, raw[:200]))
                if took >= 3.0:
                    slow.append((target, round(took, 2)))
            if self.job(run)["job"]["state"] == "ended":
                break
        print("READS during the chain: %d, slowest %.3f s" % (count, worst), flush=True)
        self.assertGreaterEqual(count, 20)
        self.assertEqual(slow, [], "reads waited for the chain")

    # "accepted only when the ledger holds the decision"

    def test_05_no_start_without_the_decision(self):
        run = self.fresh(confirmed=False)
        status, answer = self.start_chain(run)
        self.assertEqual(status, 409, answer)
        self.assertIsInstance(answer["error"], str)
        self.assertEqual(self.job(run), {"job": None, "busy": False})
        self.assertEqual(self.log(run), [])
        self.assertEqual(self.agent_runs(run), [])
        self.assertEqual(list(jobs.LOGS.glob(run + "-*.log")), [])
        # The decision is the only thing that opens the door: now it is recorded, the same call is accepted.
        self.confirm(run)
        self.assertEqual(self.chain(run)["ok"], True)

    # "There is a Stop button"; the contract of POST /api/agent-jobs/stop

    def test_06_stop_ends_the_process_tree_and_logs_no_failed_step(self):
        run = self.fresh()
        pids = self.stuck_command()
        self.assertEqual(self.start_chain(run)[0], 202)
        stub, child = self.wait_pids(pids)
        self.assertTrue(alive(stub) and alive(child))
        status, answer = self.req("POST", "/api/agent-jobs/stop", {"run": run}, Origin=self.origin)
        self.assertEqual((status, answer.get("ok")), (200, True), answer)
        job = self.wait_ended(run, 30)["job"]
        self.assertEqual(job["state"], "ended")
        self.assertFalse(job["ok"])
        self.assertEqual(self.wait_gone([stub, child]), [], "the step's process or its child outlived the stop")
        rows = self.log(run)
        self.assertNotIn("step_failed", [r["event"] for r in rows], rows)
        self.assertIn("step_stopped", [r["event"] for r in rows], rows)     # what 3C writes for a Stop
        self.assertEqual(rows[-1]["event"], "chain_ended", rows)
        self.assertEqual(self.started(run), STEPS[:1], "no further step started after the stop")
        # Nothing runs now: a second stop is refused, and the slot is free.
        status, answer = self.req("POST", "/api/agent-jobs/stop", {"run": run}, Origin=self.origin)
        self.assertEqual(status, 409, answer)
        self.assertFalse(self.job(run)["busy"])

    def test_07_a_stop_for_another_run_and_from_a_foreign_origin_are_refused(self):
        run, other = self.fresh(), self.fresh()
        pids = self.stuck_command()
        self.assertEqual(self.start_chain(run)[0], 202)
        stub, child = self.wait_pids(pids)
        evil = self.origin.replace("127.0.0.1", "evil.example")
        refusals = [
            ("another run", {"run": other}, {"Origin": self.origin}, 409),
            ("missing Origin", {"run": run}, {}, 403),
            ("foreign Origin", {"run": run}, {"Origin": evil}, 403),
            ("cross-site fetch", {"run": run}, {"Origin": self.origin, "Sec-Fetch-Site": "cross-site"}, 403),
            ("extra field", {"run": run, "x": 1}, {"Origin": self.origin}, 400),
        ]
        for label, body, headers, expected in refusals:
            with self.subTest(label):
                status, answer = self.req("POST", "/api/agent-jobs/stop", body, **headers)
                self.assertEqual(status, expected, (label, answer))
                self.assertTrue(alive(stub) and alive(child), "%s stopped the chain" % label)
                self.assertEqual(self.job(run)["job"]["state"], "running", label)
        self.assertEqual(self.log(other), [])
        # The right stop still works, to end the test.
        self.assertEqual(self.req("POST", "/api/agent-jobs/stop", {"run": run}, Origin=self.origin)[0], 200)
        self.wait_ended(run, 30)

    # "Replay": the log is hidden before its time and is the same on every read

    def test_08_the_log_is_hidden_before_its_time_and_the_same_on_every_read(self):
        run = self.fresh()
        self.assertTrue(self.chain(run)["ok"])
        def same(raw):
            """The answer as the as-of tests compare it: the field `cursor` follows the run's clock, so it is left out."""
            answer = json.loads(raw)
            answer.pop("cursor", None)
            return answer
        at = self.log_raw(run)
        self.assertTrue(json.loads(at)["data"], "the chain wrote nothing")
        status, answer = self.req("GET", "/api/supervisor-log?run=%s&as_of=%s" % (run, BEFORE))
        self.assertEqual((status, answer["data"]), (200, []), "a row is visible before the clock of the chain")
        self.assertEqual(self.log_raw(run), at, "two loads gave different bytes")
        # The clock moves on; what was written at AT is read at AT as before.
        status, _ = self.req("POST", "/api/advance", {"run": run, "as_of": LATER}, Origin=self.origin)
        self.assertEqual(status, 200)
        self.assertEqual(same(self.log_raw(run, AT)), same(at))
        self.assertEqual(self.log_raw(run, BEFORE), self.log_raw(run, BEFORE))
        self.assertEqual(self.log(run, BEFORE), [])
        self.assertEqual(self.log(run, LATER), self.log(run, AT), "no row of the chain was moved to another time")
        status, case_rows = self.raw("GET", "/api/supervisor-log?run=%s&as_of=%s&case=%s" % (run, AT, quote(CASE)))
        self.assertEqual(same(case_rows), same(at), "the read for the case differs from the read for the run")

    # "a ledger of before answers an empty log"

    def test_09_a_ledger_of_before_answers_an_empty_log(self):
        run = self.fresh(confirmed=False)
        ledger = RUNS / run / "ledger.sqlite"
        with closing(sqlite3.connect(ledger)) as conn:         # make it as it was before the log: no table
            conn.execute("DROP TABLE IF EXISTS supervisor_log")
            conn.commit()
        status, answer = self.req("GET", "/api/supervisor-log?run=%s&as_of=%s" % (run, AT))
        self.assertEqual((status, answer["data"]), (200, []), answer)
        status, answer = self.req("GET", "/api/supervisor-log?run=%s&as_of=%s&case=%s" % (run, AT, quote(CASE)))
        self.assertEqual((status, answer["data"]), (200, []), answer)

    # "Bounds, counted in the ledger: at most 6 steps a chain and 12 chains a run."

    def test_10_twelve_chains_a_run_and_never_more_than_six_steps_a_chain(self):
        # 12 chains cost little with the stub: the first notice fails at once (exit 2, no record) and is
        # tried again by every new chain (a failed step is due again: "Run again"); once Lot Scoping and
        # Root-Cause are recorded, a chain is one step, about half a second. The 13th is refused.
        run = self.fresh()
        self.mode("regulatory-notification", "fail:0")
        for number in range(1, 13):
            status, answer = self.start_chain(run)
            self.assertEqual(status, 202, (number, answer))
            self.wait_ended(run, 60, pause=0.1)
        rows = self.log(run)
        self.assertEqual(len([r for r in rows if r["event"] == "chain_started"]), 12)
        chains, size = 0, 0
        for r in rows:
            if r["event"] == "chain_started":
                chains, size = chains + 1, 0
            elif r["event"] == "step_started":
                size += 1
                self.assertLessEqual(size, 6, "a chain started more than six steps")
        before = len(rows)
        status, answer = self.start_chain(run)
        self.assertEqual(status, 409, answer)
        self.assertIsInstance(answer["error"], str)
        self.assertEqual(self.job(run)["busy"], False)
        self.assertEqual(len(self.log(run)), before, "the refused chain wrote a row")
        # The bound is the plan's, read from the definition the server serves (when it shows its limits).
        status, procedure = self.req("GET", "/api/procedure?run=%s&as_of=%s" % (run, AT))
        text = json.dumps(procedure)
        if '"chains_per_run"' in text:
            self.assertIn('"chains_per_run": 12', text)
            self.assertIn('"steps_per_chain": 6', text)

    # after a Stop; a signature placed meanwhile; finding M1

    def sign(self, run):
        case = self.req("GET", "/api/cases?run=%s&as_of=%s" % (run, AT))[1]["data"]["cases"][0]
        status, answer = self.req("POST", "/api/actions", {
            "run": run, "as_of": AT, "request_id": "sign-" + run, "action": "sign_scope", "target": CASE,
            "step": "hold", "scope_version": case["snapshot_at"], **PERSON}, Origin=self.origin)
        self.assertEqual(status, 200, answer)

    def step_states(self, run):
        status, answer = self.req("GET", "/api/procedure?run=%s&as_of=%s" % (run, AT))
        self.assertEqual(status, 200, answer)
        case = next(c for c in answer["data"]["cases"] if c["case_id"] == CASE)
        return {r["id"]: r["state"] for r in case["steps"]}

    def test_13_after_a_stop_no_step_counts_as_failed_and_a_new_chain_starts_it_again(self):
        run = self.fresh()
        pids = self.stuck_command()
        self.assertEqual(self.start_chain(run)[0], 202)
        self.wait_pids(pids)
        self.assertEqual(self.req("POST", "/api/agent-jobs/stop", {"run": run}, Origin=self.origin)[0], 200)
        self.wait_ended(run, 30)
        events = [(r["event"], r["step"]) for r in self.log(run)]
        self.assertIn(("step_stopped", "4.4a"), events)
        self.assertNotIn(("step_failed", "4.4a"), events)
        self.assertNotEqual(self.step_states(run).get("4.4a"), "failed", "the playbook counts a stopped step as failed")
        jobs.set_command(COMMAND)                          # "Run again"
        self.assertTrue(self.chain(run)["ok"])
        self.assertEqual(self.started(run), [STEPS[0]] + STEPS, "the stopped step was not started again, or the others did not follow")

    def test_14_a_signature_placed_while_the_first_step_runs_is_picked_up(self):
        run = self.fresh()
        self.mode("regulatory-notification", "sleep:3")
        self.assertEqual(self.start_chain(run)[0], 202)
        self.sign(run)                                     # at the cursor; does not move the clock
        self.assertTrue(self.wait_ended(run)["job"]["state"] == "ended")
        rows = [r for r in self.log(run) if r["event"] == "step_started"]
        self.assertEqual([(r["step"], r["agent"]) for r in rows[:3]], STEPS)
        signed = [r for r in rows[3:] if r["signature"]]
        self.assertTrue(signed, "no step of the signature was worked out after the first step: %s" % rows)
        self.assertIn("4.7", {r["step"] for r in signed})
        self.assertLessEqual(len(rows), 6)

    def test_15_the_first_notice_run_is_not_taken_for_the_draft_after_the_signature(self):
        # Finding M1 (issue 61): the stub's first-notice run (4.4a) has no draft. After a signature the
        # drafts of step 4.7 are due all the same, and the first notice's agent is started for them.
        run = self.fresh()
        self.assertTrue(self.chain(run)["ok"])
        self.sign(run)
        self.assertTrue(self.chain(run)["state"] == "ended")
        rows = [r for r in self.log(run) if r["event"] == "step_started"]
        after = [(r["step"], r["agent"]) for r in rows[3:]]
        self.assertIn(("4.7", "regulatory-notification"), after, rows)
        self.assertTrue(all(r["signature"] for r in rows[3:]) and not any(r["signature"] for r in rows[:3]), rows)


class Restart(Base):
    """The server as a process on CHAIN_PORT: a stop of the server and its start again, on the same runs."""
    port = CHAIN_PORT
    origin = "http://127.0.0.1:%d" % CHAIN_PORT

    @classmethod
    def setUpClass(cls):
        shutil.rmtree(RESTART_RUNS, ignore_errors=True)
        RESTART_RUNS.mkdir(parents=True)
        cls.server = None
        cls.count = 0

    @classmethod
    def tearDownClass(cls):
        cls.stop()
        shutil.rmtree(RESTART_RUNS, ignore_errors=True)

    @staticmethod
    def up():
        with socket.socket() as s:
            s.settimeout(0.5)
            return s.connect_ex(("127.0.0.1", CHAIN_PORT)) == 0

    @classmethod
    def start(cls, mode="post"):
        if cls.up():
            raise unittest.SkipTest("port %d is in use" % CHAIN_PORT)
        env = dict(os.environ, TWIN_RUNS=str(RESTART_RUNS), TWIN_STUB_AS_OF=AT, TWIN_STUB_MODE=mode,
                   TWIN_AGENT_COMMAND=json.dumps(COMMAND))
        for name in MODE_VARS[1:]:
            env.pop(name, None)
        log = (OUT / "restart-server.log").open("a", encoding="utf-8")
        kwargs = {} if sys.platform == "win32" else {"start_new_session": True}
        cls.server = subprocess.Popen([sys.executable, "-B", str(_support.SERVER_SCRIPT), "--port", str(CHAIN_PORT)],
                                      cwd=str(_support.ROOT), env=env, stdout=log, stderr=subprocess.STDOUT, **kwargs)
        log.close()                                       # the child has its own handle
        for _ in range(240):
            if cls.up():
                return
            if cls.server.poll() is not None:
                break
            time.sleep(0.25)
        cls.stop()
        raise RuntimeError("no server came up on port %d (see %s)" % (CHAIN_PORT, OUT / "restart-server.log"))

    @classmethod
    def stop(cls):
        """A server stop, as a person's Ctrl+C or a closed window does it: the server and what it started."""
        if cls.server is not None and cls.server.poll() is None:
            kill_tree(cls.server.pid)
            try:
                cls.server.wait(30)
            except subprocess.TimeoutExpired:
                cls.server.kill()
        cls.server = None
        time.sleep(0.5)

    def fresh(self):
        type(self).count += 1
        run = "r%02d" % self.count
        shutil.copytree(RUNS / "base", RESTART_RUNS / run)
        return run

    def tearDown(self):
        self.stop()

    def test_16_the_log_is_identical_after_a_server_restart(self):
        run = self.fresh()
        self.start()
        self.confirm(run)
        status, answer = self.start_chain(run)
        self.assertEqual(status, 202, answer)
        self.assertTrue(self.wait_ended(run)["job"]["ok"])
        before = self.log_raw(run)
        self.assertEqual(len(json.loads(before)["data"]), 8)
        self.stop()
        self.start()
        self.assertEqual(self.log_raw(run), before, "the log read differs after a restart")
        self.assertEqual(self.job(run), {"job": None, "busy": False}, "a chain ended is not a chain running")
        self.assertEqual(self.log_raw(run, BEFORE), self.log_raw(run, BEFORE))

    def test_17_a_chain_cut_by_a_server_stop_ends_interrupted_once_after_the_restart(self):
        run = self.fresh()
        self.start(mode="forever")
        self.confirm(run)
        self.assertEqual(self.start_chain(run)[0], 202)
        stop = time.monotonic() + 60
        while time.monotonic() < stop and ("4.4a", "regulatory-notification") not in self.started(run):
            time.sleep(0.2)
        self.assertEqual(self.started(run), STEPS[:1])
        cut = self.log(run)
        self.assertNotIn("chain_ended", [r["event"] for r in cut])
        self.stop()
        self.start()
        ended = [r for r in self.log(run) if r["event"] == "chain_ended"]
        self.assertEqual([r["state"] for r in ended], ["interrupted"], ended)
        self.assertEqual(self.job(run), {"job": None, "busy": False})
        self.assertEqual(self.log(run)[:len(cut)], cut, "the earlier rows changed")
        again = self.log_raw(run)
        self.stop()
        self.start()                                          # once: a second restart adds nothing
        self.assertEqual(self.log_raw(run), again)

    def test_18_a_second_server_on_the_same_runs_folder_exits_at_start(self):
        # #113: one server per runs folder. The second is given the folder by another spelling (relative).
        run = self.fresh()
        self.start()
        env = dict(os.environ, TWIN_RUNS=os.path.relpath(RESTART_RUNS, _support.ROOT))
        second = subprocess.run([sys.executable, "-B", str(_support.SERVER_SCRIPT), "--port", "0"],
                                cwd=str(_support.ROOT), env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(second.returncode, 1, second.stderr)
        self.assertIn(api.RUNS_TAKEN % RESTART_RUNS.resolve(), second.stderr)
        self.assertIsNone(self.server.poll(), "the first server stopped")
        self.assertEqual(self.job(run), {"job": None, "busy": False})


if __name__ == "__main__":
    unittest.main(verbosity=2)
