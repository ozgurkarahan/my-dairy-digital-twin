"""The check of the laboratory mail (task 4A): `agent: "mail-check"` on POST /api/agent-jobs reads the e-mails of the
run's inbox that still wait for a match, one Quality Signal process per e-mail, and can be stopped
(POST /api/agent-jobs/stop).

Written from the contract of the job (refusals and their order, the selection of at most five waiting e-mails, the
command line, the outcome of each e-mail, the answer's `emails` list, the fixed sentences, the stop, the clock that
waits), not from the builder's code. No model: the command is the stub Supervisor
(tests/twin/agents/_tools/stub_supervisor.py), whose mode comes from TWIN_STUB_MODE; a test that needs two modes in a
row changes the variable right after the job's 202 (the first process has been launched by then, the next ones read the
variable when they start). One run (no intake, so no case) is created once; each test works on a copy. The server runs
in this process on a free port. Everything this suite writes goes to tests/_out/lane-mail-tests.

Run from the repository root:
    python -B tests/twin/groups/agentjobs.py
"""
from contextlib import closing
import gc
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

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support
OUT = _support.out("lane-mail-tests")
import twin_server as api
import twin_state
jobs = api.jobs

AT = "2026-11-03T15:00"
BEFORE = "2026-11-03T14:59"
LATER = "2026-11-03T15:01"
EARLIER = "2026-11-03T14:00"
RUNS = OUT / "runs"
STUB = Path(__file__).resolve().parent / "_tools" / "stub_supervisor.py"
COMMAND = [sys.executable, "-B", str(STUB)]
MARKER = "STUB-CHILD-OUTPUT-7f3a"
# Issue #121: the stub quotes the e-mail's last line for the sample and the verdict, and the server checks that those
# words name the proposed sample (S-26-1159, a swab of SL-3, in test_06) and read as the verdict (not detected).
BODY = "MAILBODY-%d-never-in-an-answer\nSwab of slicer 3 (SL-3): Listeria monocytogenes not detected."
NONE = "No laboratory e-mail waits for a match at the run's clock."
STOP_DONE = ("The check of the laboratory mail is stopped: no further e-mail is read, and the reading that was "
             "running is ended.")
JOB_KEYS = {"run", "agent", "case_id", "state", "ok", "reason", "started_wall", "ended_wall", "seconds"}
PERSON = {"name": "Alex Example", "role": "QA manager"}       # review 5F (#122): a role AP-01 allows for the confirmation
MODE_VARS = ["TWIN_STUB_MODE", "TWIN_STUB_MODE_QUALITY_SIGNAL"]


class MailCheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.saved = (twin_state.RUNS, jobs.OUT, jobs.LOGS, jobs.COMMAND, jobs.TIME_LIMIT)
        if RUNS.exists():
            shutil.rmtree(RUNS)
        twin_state.RUNS = RUNS
        jobs.OUT, jobs.LOGS = OUT / "agents-out", OUT / "logs"
        shutil.rmtree(jobs.LOGS, ignore_errors=True)
        jobs.set_command(COMMAND)
        api._create_run("base", AT)
        cls.http = api.make_server(0)
        cls.port = cls.http.server_port
        cls.origin = "http://127.0.0.1:%d" % cls.port
        cls.thread = threading.Thread(target=cls.http.serve_forever, daemon=True)
        cls.thread.start()
        cls.count = 0
        cls.answers = []
        os.environ["TWIN_STUB_AS_OF"] = AT

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.thread.join(timeout=30)
        cls.http.server_close()
        api.records.use_db(api.DATABASES["twin"])
        gc.collect()
        shutil.rmtree(RUNS, ignore_errors=True)
        twin_state.RUNS, jobs.OUT, jobs.LOGS, jobs.COMMAND, jobs.TIME_LIMIT = cls.saved
        for name in MODE_VARS:
            os.environ.pop(name, None)

    def setUp(self):
        type(self).count += 1
        self.run_name = "m%02d" % self.count
        self.extra_runs = []
        shutil.copytree(RUNS / "base", RUNS / self.run_name)
        for name in MODE_VARS:
            os.environ.pop(name, None)
        os.environ["TWIN_STUB_MODE"] = "post"
        jobs.set_command(COMMAND)
        jobs.TIME_LIMIT = 660

    def tearDown(self):
        self.wait_idle()
        api.records.use_db(api.DATABASES["twin"])
        gc.collect()
        for name in [self.run_name] + self.extra_runs:
            shutil.rmtree(RUNS / name, ignore_errors=True)

    # helpers

    def request(self, method, url, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        try:
            headers = dict(headers or {})
            if body is not None:
                body = json.dumps(body).encode()
                headers.setdefault("Content-Type", "application/json")
            conn.request(method, url, body=body, headers=headers)
            response = conn.getresponse()
            data = response.read()
            type(self).answers.append(data.decode("utf-8", "replace"))
            return response.status, json.loads(data)
        finally:
            conn.close()

    def post(self, url, body, **headers):
        headers.setdefault("Origin", self.origin)
        return self.request("POST", url, body, headers)

    def body(self, run=None, **over):
        body = {"run": run or self.run_name, "as_of": AT, "agent": "mail-check"}
        body.update(over)
        return body

    def start(self, run=None, **headers):
        return self.post("/api/agent-jobs", self.body(run), **headers)

    def job(self, run=None):
        status, answer = self.request("GET", "/api/agent-jobs?run=" + (run or self.run_name))
        self.assertEqual(status, 200, answer)
        return answer

    def wait_ended(self, run=None, limit=50):
        stop = time.monotonic() + limit
        while time.monotonic() < stop:
            answer = self.job(run)
            if answer["job"] and answer["job"]["state"] == "ended":
                return answer["job"]
            time.sleep(0.2)
        self.fail("the job did not end within %d s" % limit)

    def wait_idle(self, limit=60):
        stop = time.monotonic() + limit
        while jobs._CURRENT is not None and time.monotonic() < stop:
            time.sleep(0.2)

    def mails(self, count, run=None, at=AT, first=1):
        """Post `count` free-text e-mails to the inbox; returns their message ids."""
        ids = []
        for number in range(first, first + count):
            data = api.write("inbox", {"run": run or self.run_name, "as_of": at,
                                       "email": "Lab%d %s" % (number, BODY % number)})["data"]
            ids.append(data["message_id"])
        return ids

    def inbox(self, at=AT):
        status, answer = self.request("GET", "/api/inbox?run=%s&as_of=%s" % (self.run_name, at))
        self.assertEqual(status, 200, answer)
        return {m["message_id"]: m["state"] for m in answer["data"]}

    def agent_runs(self):
        status, answer = self.request("GET", "/api/agent-runs?run=%s&as_of=%s" % (self.run_name, AT))
        self.assertEqual(status, 200, answer)
        return answer["data"]

    def supervisor_log(self):
        status, answer = self.request("GET", "/api/supervisor-log?run=%s&as_of=%s" % (self.run_name, AT))
        self.assertEqual(status, 200, answer)
        return answer["data"]

    def states(self, job):
        return [(e["message_id"], e["state"]) for e in job["emails"]]

    def waiting_samples(self):
        status, answer = self.request("GET", "/api/samples?run=%s&as_of=%s" % (self.run_name, AT))
        self.assertEqual(status, 200, answer)
        return [s["sample_id"] for s in answer["data"]]

    def confirm(self, message_id, sample, request_id):
        return self.post("/api/actions", {"run": self.run_name, "as_of": AT, "request_id": request_id,
                                          "action": "confirm_match", "target": message_id, "sample": sample,
                                          "verdict": "not_detected", **PERSON})

    # 1. the start, the answer, the fixed sentence

    def test_01_two_waiting_emails_are_read_and_the_answer_has_the_usual_keys_and_the_list(self):
        ids = self.mails(2)
        before = self.supervisor_log()
        status, answer = self.start()
        self.assertEqual(status, 202, answer)
        self.assertEqual(answer["job"]["agent"], "mail-check")
        ended = self.wait_ended()
        self.assertEqual(set(ended), JOB_KEYS | {"emails"})
        self.assertEqual((ended["agent"], ended["case_id"], ended["state"], ended["ok"]),
                         ("mail-check", None, "ended", True))
        self.assertEqual(ended["reason"], "The laboratory mail was checked: 2 e-mail(s) read.")
        self.assertEqual(self.states(ended), [(ids[0], "no_match"), (ids[1], "no_match")])
        for row in ended["emails"]:
            self.assertEqual(set(row), {"message_id", "state", "seconds"})
            self.assertIsInstance(row["seconds"], (int, float))
        self.assertEqual(self.inbox(), {ids[0]: "no_match", ids[1]: "no_match"})
        self.assertEqual([r["case_id"] for r in self.agent_runs()], ids)
        # 12. Nothing in the Supervisor's log.
        self.assertEqual(self.supervisor_log(), before)

    # 1 and 2. the refusals

    def test_02_refusals_launch_nothing_and_leave_no_job(self):
        self.mails(1)
        bad = self.origin.replace("127.0.0.1", "evil.example")
        cases = [
            ("missing Origin", self.body(), {"Origin": None}, 403),
            ("foreign Origin", self.body(), {"Origin": bad}, 403),
            ("cross-site fetch", self.body(), {"Sec-Fetch-Site": "cross-site"}, 403),
            ("same-site fetch", self.body(), {"Sec-Fetch-Site": "same-site"}, 403),
            ("with a case", self.body(case_id="CASE/S-26-1159"), {}, 400),
            ("with a question", self.body(question="Why?"), {}, 400),
            ("with an extra key", self.body(extra="x"), {}, 400),
            ("bad clock text", self.body(as_of="tomorrow"), {}, 400),
            ("a body fault before an unknown run", self.body(run="nosuchrun", extra="x"), {}, 400),
            ("unknown run before the clock", self.body(run="nosuchrun", as_of=BEFORE), {}, 404),
            ("wrong clock", self.body(as_of=BEFORE), {}, 409),
        ]
        for label, body, headers, expected in cases:
            with self.subTest(label):
                sent = {"Origin": self.origin, **headers}
                sent = {k: v for k, v in sent.items() if v is not None}
                status, answer = self.request("POST", "/api/agent-jobs", body, sent)
                self.assertEqual(status, expected, (label, answer))
                self.assertIsInstance(answer["error"], str)
                self.assertNotEqual(answer["error"], NONE, label)
                self.assertEqual(self.job(), {"job": None, "busy": False}, label)
        self.assertEqual(self.agent_runs(), [])
        # No e-mail waits: 409 with the one sentence (a run with no inbox at all, and one whose e-mails are done).
        status, answer = self.start()
        self.assertEqual(status, 202, answer)
        self.wait_ended()
        status, answer = self.start()
        self.assertEqual((status, answer["error"]), (409, NONE))
        self.assertEqual(len(self.agent_runs()), 1)
        shutil.copytree(RUNS / "base", RUNS / (self.run_name + "e"))
        self.extra_runs.append(self.run_name + "e")
        status, answer = self.start(self.run_name + "e")
        self.assertEqual((status, answer["error"]), (409, NONE))
        self.assertEqual(self.job(self.run_name + "e"), {"job": None, "busy": False})

    def test_03_another_job_on_the_server_is_409_before_not_installed_is_503(self):
        other = self.run_name + "b"
        shutil.copytree(RUNS / "base", RUNS / other)
        self.extra_runs.append(other)
        self.mails(1, other)
        api.write("intake", {"run": self.run_name, "as_of": AT, "email":
                             "Sample: S-26-1159\nResult: detected\nReport: Synthetic positive"})
        case = "CASE/S-26-1159"
        os.environ["TWIN_STUB_MODE"] = "sleep:3"
        status, answer = self.post("/api/agent-jobs", {"run": self.run_name, "as_of": AT, "agent": "lot-scoping",
                                                       "case_id": case})
        self.assertEqual(status, 202, answer)
        # Busy anywhere on the server: 409, and the other run has no job.
        self.assertEqual(self.start(other)[0], 409)
        self.assertEqual(self.job(other)["job"], None)
        # Nothing waiting is told before the busy server; here: the busy run has no e-mail.
        status, answer = self.start()
        self.assertEqual((status, answer["error"]), (409, NONE))
        # Busy comes before not installed.
        jobs.set_command([str(OUT / "no-such-python.exe"), "-B"])
        self.assertEqual(self.start(other)[0], 409)
        self.wait_ended()
        status, answer = self.start(other)
        self.assertEqual(status, 503, answer)
        self.assertEqual(self.job(other), {"job": None, "busy": False})
        jobs.set_command(COMMAND)
        self.assertEqual(self.start(other)[0], 202)
        self.wait_ended(other)

    # 3 and 4. which e-mails, in which order, with which command line

    def test_04_seven_waiting_emails_are_read_five_then_two(self):
        ids = self.mails(7)
        self.assertEqual(self.start()[0], 202)
        first = self.wait_ended(limit=55)
        self.assertEqual(self.states(first), [(i, "no_match") for i in ids[:5]])
        self.assertEqual(self.start()[0], 202)
        second = self.wait_ended(limit=55)
        self.assertEqual(self.states(second), [(i, "no_match") for i in ids[5:]])
        self.assertEqual(second["reason"], "The laboratory mail was checked: 2 e-mail(s) read.")
        self.assertEqual(self.start()[1]["error"], NONE)

    def test_05_order_is_received_at_then_message_id_and_the_command_line_has_no_case_no_again(self):
        ids = self.mails(3)
        with closing(sqlite3.connect(api._run_paths(self.run_name)[0])) as conn:   # MAIL-0003 came first
            conn.execute("UPDATE lab_inbox SET received_at=? WHERE message_id=?", (EARLIER, ids[2]))
            conn.commit()
        self.assertEqual(self.start()[0], 202)
        ended = self.wait_ended()
        expected = [ids[2], ids[0], ids[1]]
        self.assertEqual([e["message_id"] for e in ended["emails"]], expected)
        self.assertEqual([r["case_id"] for r in self.agent_runs()], expected)       # the order they were read in
        logs = {}
        for log in jobs.LOGS.glob(self.run_name + "-*.log"):
            text = log.read_text(encoding="utf-8")
            argv = json.loads(text.split(MARKER + " argv ", 1)[1].splitlines()[0])
            logs[argv[argv.index("--message") + 1]] = argv
        self.assertEqual(sorted(logs), sorted(ids))
        for message_id, argv in logs.items():
            self.assertEqual(argv[argv.index("--agent") + 1], "quality-signal")
            self.assertNotIn("--case", argv, message_id)
            self.assertNotIn("--again", argv, message_id)
            self.assertEqual(argv[argv.index("--run") + 1], self.run_name)

    # 5. the outcomes

    def test_06_proposed_when_the_state_is_proposed_and_a_proposal_is_never_picked_again(self):
        ids = self.mails(2)
        sample = self.waiting_samples()[0]
        os.environ["TWIN_STUB_MODE"] = "match:%s:not_detected" % sample
        self.assertEqual(self.start()[0], 202)
        ended = self.wait_ended()
        self.assertEqual(self.states(ended), [(i, "proposed") for i in ids])
        self.assertEqual((ended["ok"], ended["reason"]), (True, "The laboratory mail was checked: 2 e-mail(s) read."))
        self.assertEqual(self.inbox(), {i: "proposed" for i in ids})
        status, answer = self.start()
        self.assertEqual((status, answer["error"]), (409, NONE))

    def test_07_a_failed_email_does_not_stop_the_next_and_is_picked_again(self):
        ids = self.mails(2)
        os.environ["TWIN_STUB_MODE"] = "failrec"          # exit 1, the e-mail still waits
        self.assertEqual(self.start()[0], 202)
        os.environ["TWIN_STUB_MODE"] = "post"             # the next process reads this
        ended = self.wait_ended()
        self.assertEqual(self.states(ended), [(ids[0], "failed"), (ids[1], "no_match")])
        self.assertEqual((ended["ok"], ended["reason"]),
                         (False, "The laboratory mail was checked: 1 of 2 e-mail(s) gave no proposal. Run it again."))
        self.assertEqual(self.inbox(), {ids[0]: "waiting", ids[1]: "no_match"})
        # 11. The next check picks the failed one, and only that one.
        self.assertEqual(self.start()[0], 202)
        again = self.wait_ended()
        self.assertEqual(self.states(again), [(ids[0], "no_match")])
        self.assertTrue(again["ok"])
        # Review 4D, F1: the failed record and the job's note about it are one failed reading.
        with closing(sqlite3.connect(api._run_paths(self.run_name)[1])) as conn:
            self.assertEqual(conn.execute("SELECT message_id,outcome,agent_run_id IS NOT NULL FROM mail_attempts").fetchall(),
                             [(ids[0], "failed", 1)])

    def test_08_exit_zero_or_two_with_the_email_still_waiting_is_no_record(self):
        ids = self.mails(1)
        jobs.set_command([sys.executable, "-c", "pass"])   # exit 0, posts nothing
        self.assertEqual(self.start()[0], 202)
        ended = self.wait_ended()
        self.assertEqual(self.states(ended), [(ids[0], "no_record")])
        self.assertEqual((ended["ok"], ended["reason"]),
                         (False, "The laboratory mail was checked: 1 of 1 e-mail(s) gave no proposal. Run it again."))
        self.assertEqual(self.inbox(), {ids[0]: "waiting"})
        jobs.set_command(COMMAND)
        os.environ["TWIN_STUB_MODE"] = "fail:1"            # exit 2, posts nothing
        self.assertEqual(self.start()[0], 202)
        ended = self.wait_ended()
        self.assertEqual(self.states(ended), [(ids[0], "no_record")])
        self.assertFalse(ended["ok"])
        # Review 4D, F1: two readings with no record are two failed readings: the e-mail is left for a person.
        self.assertEqual(ended["reason"], "The laboratory mail was checked: 1 of 1 e-mail(s) gave no proposal. "
                                          "1 e-mail(s) are left for a person to match by hand.")
        self.assertEqual(self.inbox(), {ids[0]: "unreadable"})

    def test_09_a_process_over_the_time_limit_is_killed_and_the_next_is_still_read(self):
        ids = self.mails(2)
        os.environ["TWIN_STUB_MODE"] = "forever"
        jobs.TIME_LIMIT = 2
        self.assertEqual(self.start()[0], 202)
        ended = self.wait_ended(limit=40)
        self.assertEqual(self.states(ended), [(ids[0], "too_long"), (ids[1], "too_long")])
        self.assertFalse(ended["ok"])
        self.assertLess(ended["seconds"], 30)
        self.assertEqual(ended["reason"],
                         "The laboratory mail was checked: 2 of 2 e-mail(s) gave no proposal. Run it again.")

    def test_10_a_person_deciding_meanwhile_gives_decided_for_the_current_and_skipped_for_a_later_one(self):
        ids = self.mails(3)
        samples = self.waiting_samples()
        os.environ["TWIN_STUB_MODE"] = "sleep:5"
        self.assertEqual(self.start()[0], 202)
        os.environ["TWIN_STUB_MODE"] = "post"
        # A decision at the clock is accepted during the job: for the e-mail being read and for a later one.
        status, answer = self.confirm(ids[0], samples[0], "decide-first")
        self.assertEqual(status, 200, answer)
        status, answer = self.confirm(ids[1], samples[1], "decide-second")
        self.assertEqual(status, 200, answer)
        ended = self.wait_ended()
        self.assertEqual(self.states(ended), [(ids[0], "decided"), (ids[1], "skipped"), (ids[2], "no_match")])
        self.assertEqual((ended["ok"], ended["reason"]), (True, "The laboratory mail was checked: 3 e-mail(s) read."))
        # 11. A person's decision and a "no match" are never picked again.
        self.assertEqual(self.inbox(), {ids[0]: "confirmed", ids[1]: "confirmed", ids[2]: "no_match"})
        status, answer = self.start()
        self.assertEqual((status, answer["error"]), (409, NONE))

    # 9. the stop

    def test_11_a_stop_kills_the_reading_marks_the_rest_not_started_and_answers_with_its_sentence(self):
        ids = self.mails(3)
        os.environ["TWIN_STUB_MODE"] = "forever"
        self.assertEqual(self.start()[0], 202)
        started = time.monotonic()
        status, answer = self.post("/api/agent-jobs/stop", {"run": self.run_name})
        self.assertEqual(status, 200, answer)
        self.assertEqual(answer["reason"], STOP_DONE)
        ended = self.wait_ended(limit=20)
        self.assertLess(time.monotonic() - started, 20)    # the process slept for an hour: it was killed
        self.assertEqual(self.states(ended), [(ids[0], "stopped"), (ids[1], "not_started"), (ids[2], "not_started")])
        self.assertEqual((ended["ok"], ended["reason"]), (False, "The check of the laboratory mail was stopped."))
        self.assertFalse(self.job()["busy"])
        self.assertEqual(self.inbox(), {i: "waiting" for i in ids})
        self.assertEqual(self.agent_runs(), [])

    def test_12_other_jobs_have_no_emails_key_and_a_single_agent_job_is_not_stoppable(self):
        api.write("intake", {"run": self.run_name, "as_of": AT, "email":
                             "Sample: S-26-1159\nResult: detected\nReport: Synthetic positive"})
        os.environ["TWIN_STUB_MODE"] = "sleep:3"
        status, answer = self.post("/api/agent-jobs", {"run": self.run_name, "as_of": AT, "agent": "lot-scoping",
                                                       "case_id": "CASE/S-26-1159"})
        self.assertEqual(status, 202, answer)
        self.assertNotIn("emails", answer["job"])
        status, answer = self.post("/api/agent-jobs/stop", {"run": self.run_name})
        self.assertEqual(status, 409, answer)
        ended = self.wait_ended()
        self.assertEqual(set(ended), JOB_KEYS)
        self.assertTrue(ended["ok"])

    # 10. the clock waits

    def test_13_while_the_check_runs_the_clock_waits_and_a_decision_is_accepted(self):
        ids = self.mails(2)
        os.environ["TWIN_STUB_MODE"] = "sleep:4"
        status, answer = self.start()
        self.assertEqual(status, 202, answer)
        os.environ["TWIN_STUB_MODE"] = "post"
        self.assertEqual(self.states(self.job()["job"]), [(ids[0], "running"), (ids[1], "next")])
        status, answer = self.post("/api/advance", {"run": self.run_name, "as_of": LATER})
        self.assertEqual((status, answer.get("error")), (409, jobs.ADVANCE_WAITS))
        late = {"run": self.run_name, "as_of": LATER, "email": "Late MAILBODY-late"}
        status, answer = self.post("/api/inbox", late)
        self.assertEqual((status, answer.get("error")), (409, jobs.ADVANCE_WAITS))
        # An e-mail at the clock does not move it; a decision at the clock is accepted. Neither joins the list.
        [new] = self.mails(1, first=3)
        status, answer = self.confirm(new, self.waiting_samples()[0], "decide-new")
        self.assertEqual(status, 200, answer)
        ended = self.wait_ended()
        self.assertEqual(self.states(ended), [(ids[0], "no_match"), (ids[1], "no_match")])
        self.assertGreaterEqual(ended["seconds"], 4)
        status, answer = self.post("/api/advance", {"run": self.run_name, "as_of": LATER})
        self.assertEqual((status, answer["data"]["cursor"]), (200, LATER))

    # 8. nothing of the e-mails or of the child output in an answer

    def test_14_no_email_text_and_no_child_output_in_any_answer(self):
        first = len(type(self).answers)
        ids = self.mails(2)
        os.environ["TWIN_STUB_MODE"] = "failrec"
        self.assertEqual(self.start()[0], 202)
        os.environ["TWIN_STUB_MODE"] = "post"
        self.wait_ended()
        self.assertEqual(self.start()[0], 202)
        self.wait_ended()
        self.job()
        mine = type(self).answers[first:]
        self.assertTrue(mine)
        for text in mine:
            self.assertNotIn(MARKER, text)
            self.assertNotIn("MAILBODY", text)
            self.assertNotIn("Traceback", text)
        self.assertEqual(len(ids), 2)

    # Review 4D, F1: starvation by failing e-mails

    def items(self, at=AT, port=None):
        port = port or self.port
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
        try:
            conn.request("GET", "/api/inbox?run=%s&as_of=%s" % (self.run_name, at))
            response = conn.getresponse()
            answer = json.loads(response.read())
        finally:
            conn.close()
        self.assertEqual(response.status, 200, answer)
        return {m["message_id"]: m for m in answer["data"]}

    def test_15_untried_emails_go_first_and_two_failed_readings_leave_an_email_for_a_person(self):
        ids = self.mails(8)
        os.environ["TWIN_STUB_MODE"] = "fail:0"           # exit 2, nothing in the ledger
        self.assertEqual(self.start()[0], 202)
        first = self.wait_ended(limit=55)
        self.assertEqual(self.states(first), [(i, "no_record") for i in ids[:5]])
        self.assertEqual(first["reason"], "The laboratory mail was checked: 5 of 5 e-mail(s) gave no proposal. Run it again.")
        items = self.items()
        self.assertEqual([items[i]["failed_attempts"] for i in ids], [1] * 5 + [0] * 3)
        self.assertEqual({items[i]["state"] for i in ids}, {"waiting"})
        # The second check reads the three never tried first, then the two oldest of those that failed once.
        os.environ["TWIN_STUB_MODE"] = "failrec"          # exit 1, a failed record in the ledger
        self.assertEqual(self.start()[0], 202)
        second = self.wait_ended(limit=55)
        self.assertEqual(self.states(second), [(i, "failed") for i in ids[5:] + ids[:2]])
        self.assertEqual(second["reason"], "The laboratory mail was checked: 5 of 5 e-mail(s) gave no proposal. "
                                           "2 e-mail(s) are left for a person to match by hand. Run it again for the other 3.")
        items = self.items()
        # A failed record and the job's note about the same reading count once.
        self.assertEqual([items[i]["failed_attempts"] for i in ids], [2, 2, 1, 1, 1, 1, 1, 1])
        self.assertEqual([items[i]["state"] for i in ids], ["unreadable"] * 2 + ["waiting"] * 6)
        self.assertEqual(items[ids[0]]["state_text"], "The agent could not read this e-mail. Match it by hand.")
        # An unreadable e-mail is never picked again; the others are, by failures, received_at, message_id.
        os.environ["TWIN_STUB_MODE"] = "post"
        self.assertEqual(self.start()[0], 202)
        third = self.wait_ended(limit=55)
        self.assertEqual(self.states(third), [(i, "no_match") for i in ids[2:7]])
        self.assertEqual(self.start()[0], 202)
        fourth = self.wait_ended(limit=55)
        self.assertEqual(self.states(fourth), [(ids[7], "no_match")])
        # Only unreadable e-mails are left: the same 409 as when nothing waits.
        status, answer = self.start()
        self.assertEqual((status, answer["error"]), (409, NONE))
        # A person matches an unreadable e-mail by hand, exactly as a waiting one.
        sample = self.waiting_samples()[0]
        status, answer = self.confirm(ids[0], sample, "hand-unreadable")
        self.assertEqual(status, 200, answer)
        self.assertEqual(answer["data"]["decision"]["outcome"], "matched by a person")
        self.assertEqual(self.inbox()[ids[0]], "confirmed")
        self.assertEqual(self.inbox()[ids[1]], "unreadable")

    def test_16_the_failed_readings_survive_a_new_server_object_and_a_stop_is_not_counted(self):
        ids = self.mails(2)
        log_before = self.supervisor_log()
        os.environ["TWIN_STUB_MODE"] = "forever"
        self.assertEqual(self.start()[0], 202)
        self.assertEqual(self.post("/api/agent-jobs/stop", {"run": self.run_name})[0], 200)
        self.wait_ended(limit=20)
        self.assertEqual([m["failed_attempts"] for m in self.items().values()], [0, 0])     # a stop is not a failure
        os.environ["TWIN_STUB_MODE"] = "fail:0"
        for _ in range(2):
            self.assertEqual(self.start()[0], 202)
            ended = self.wait_ended()
        self.assertEqual(ended["reason"], "The laboratory mail was checked: 2 of 2 e-mail(s) gave no proposal. "
                                          "2 e-mail(s) are left for a person to match by hand.")
        with closing(sqlite3.connect(api._run_paths(self.run_name)[1])) as conn:
            rows = conn.execute("SELECT message_id,outcome,agent_run_id,recorded_at FROM mail_attempts "
                                "ORDER BY attempt").fetchall()
        self.assertEqual(rows, [(i, "no_record", None, AT) for i in ids * 2])
        self.assertEqual(self.supervisor_log(), log_before)                      # nothing in the Supervisor's log
        # A new server object on the same run folder reads the same counts from the ledger.
        other = api.make_server(0)
        thread = threading.Thread(target=other.serve_forever, daemon=True)
        thread.start()
        try:
            items = self.items(port=other.server_port)
            self.assertEqual([(m["state"], m["failed_attempts"]) for m in items.values()], [("unreadable", 2)] * 2)
            conn = http.client.HTTPConnection("127.0.0.1", other.server_port, timeout=60)
            try:
                conn.request("POST", "/api/agent-jobs", body=json.dumps(self.body()),
                             headers={"Content-Type": "application/json",
                                      "Origin": "http://127.0.0.1:%d" % other.server_port})
                response = conn.getresponse()
                answer = json.loads(response.read())
            finally:
                conn.close()
            self.assertEqual((response.status, answer["error"]), (409, NONE))
        finally:
            other.shutdown()
            thread.join(timeout=30)
            other.server_close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
