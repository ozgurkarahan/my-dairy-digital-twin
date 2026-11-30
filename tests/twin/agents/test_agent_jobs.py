"""The page starts one agent run (POST/GET /api/agent-jobs), and the small fixes of the same wave.

No model: the command is a stub Supervisor (tests/twin/agents/_tools/stub_supervisor.py) whose
mode comes from TWIN_STUB_MODE. One run is created once with the positive result of S-26-1159,
which opens the case; each test works on a copy. The server runs in this process on a free port.
Everything this suite writes goes to tests/_out/lane-jobs (runs, job logs, the Supervisor's --out).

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
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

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
RUNS = OUT / "runs"
STUB = Path(__file__).resolve().parent / "_tools" / "stub_supervisor.py"
COMMAND = [sys.executable, "-B", str(STUB)]
MARKER = "STUB-CHILD-OUTPUT-7f3a"


class AgentJobs(unittest.TestCase):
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
        data = api.write("intake", {"run": "base", "as_of": AT, "email":
                                    "Sample: S-26-1159\nResult: detected\nReport: Synthetic positive"})["data"]
        cls.case_id = data["cases"][0]["case_id"]
        cls.http = api.make_server(0)
        cls.port = cls.http.server_port
        cls.origin = "http://127.0.0.1:%d" % cls.port
        cls.thread = threading.Thread(target=cls.http.serve_forever, daemon=True)
        cls.thread.start()
        cls.count = 0
        cls.answers = []                      # every HTTP answer body of the suite, as text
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

    def setUp(self):
        type(self).count += 1
        self.run_name = "j%02d" % self.count
        shutil.copytree(RUNS / "base", RUNS / self.run_name)
        self.path, self.ledger = api._run_paths(self.run_name)
        os.environ["TWIN_STUB_MODE"] = "post"
        jobs.set_command(COMMAND)
        jobs.TIME_LIMIT = 660

    def tearDown(self):
        self.wait_idle()
        api.records.use_db(api.DATABASES["twin"])
        gc.collect()
        shutil.rmtree(RUNS / self.run_name, ignore_errors=True)

    # helpers

    def request(self, method, url, body=None, headers=None, raw=False):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        try:
            headers = dict(headers or {})
            if body is not None and not isinstance(body, bytes):
                body = json.dumps(body).encode()
            if body is not None:
                headers.setdefault("Content-Type", "application/json")
            conn.request(method, url, body=body, headers=headers)
            response = conn.getresponse()
            data = response.read()
            type(self).answers.append(data.decode("utf-8", "replace"))
            if raw:
                return response, data
            return response.status, json.loads(data)
        finally:
            conn.close()

    def body(self, **over):
        body = {"run": self.run_name, "as_of": AT, "agent": "lot-scoping", "case_id": self.case_id}
        body.update(over)
        return {k: v for k, v in body.items() if v is not None}

    def start(self, body=None, origin=True, **headers):
        if origin:
            headers.setdefault("Origin", self.origin)
        return self.request("POST", "/api/agent-jobs", self.body() if body is None else body, headers)

    def job(self, run=None):
        status, answer = self.request("GET", "/api/agent-jobs?run=" + (run or self.run_name))
        self.assertEqual(status, 200, answer)
        return answer

    def wait_ended(self, limit=60):
        stop = time.monotonic() + limit
        while time.monotonic() < stop:
            answer = self.job()
            if answer["job"] and answer["job"]["state"] == "ended":
                return answer
            time.sleep(0.2)
        self.fail("the job did not end within %d s" % limit)

    def wait_idle(self, limit=60):
        stop = time.monotonic() + limit
        while jobs._CURRENT is not None and time.monotonic() < stop:
            time.sleep(0.2)

    def agent_runs(self, at=AT):
        status, answer = self.request("GET", "/api/agent-runs?run=%s&as_of=%s" % (self.run_name, at))
        self.assertEqual(status, 200, answer)
        return answer["data"]

    # the job route

    def test_01_happy_path_ends_ok_and_the_record_is_in_the_ledger(self):
        status, answer = self.start()
        self.assertEqual(status, 202, answer)
        job = answer["job"]
        self.assertEqual((job["run"], job["agent"], job["case_id"], job["state"], job["ok"], job["reason"]),
                         (self.run_name, "lot-scoping", self.case_id, "running", None, None))
        ended = self.wait_ended()
        print("JOB ANSWER", json.dumps(ended, sort_keys=True), flush=True)
        job = ended["job"]
        self.assertEqual((job["state"], job["ok"], job["reason"], ended["busy"]),
                         ("ended", True, jobs.RECORDED, False))
        self.assertEqual(set(job), {"run", "agent", "case_id", "state", "ok", "reason", "started_wall",
                                    "ended_wall", "seconds"})
        [record] = self.agent_runs()
        self.assertEqual((record["runner"], record["agent"], record["case_id"]),
                         ("stub", "lot-scoping", self.case_id))
        # The child's output went to its log, with the arguments the contract names.
        [log] = jobs.LOGS.glob(self.run_name + "-*.log")
        text = log.read_text(encoding="utf-8")
        self.assertIn(MARKER, text)
        argv = json.loads(text.split(MARKER + " argv ", 1)[1].splitlines()[0])
        self.assertEqual(argv, ["--base", "http://127.0.0.1:%d" % self.port, "--run", self.run_name,
                                "--agent", "lot-scoping", "--case", self.case_id, "--again",
                                "--timeout", "300", "--out", str(jobs.OUT)])
        # Another run has no job; a bad run name is refused.
        self.assertEqual(self.job("nosuchrun"), {"job": None, "busy": False})
        self.assertEqual(self.request("GET", "/api/agent-jobs?run=../x")[0], 400)
        self.assertEqual(self.request("GET", "/api/agent-jobs?run=%s&as_of=%s" % (self.run_name, AT))[0], 400)

    def test_02_refusals_start_nothing(self):
        bad = self.origin.replace("127.0.0.1", "evil.example")
        cases = [
            ("missing Origin", self.body(), {"origin": False}, 403),
            ("foreign Origin", self.body(), {"Origin": bad}, 403),
            ("cross-site fetch", self.body(), {"Sec-Fetch-Site": "cross-site"}, 403),
            ("same-site fetch", self.body(), {"Sec-Fetch-Site": "same-site"}, 403),
            ("fetch site none", self.body(), {"Sec-Fetch-Site": "none"}, 403),
            ("extra field", self.body(extra="x"), {}, 400),
            ("unknown agent", self.body(agent="recall-writer"), {}, 400),
            ("quality-signal", self.body(agent="quality-signal"), {}, 400),
            ("question without chat", self.body(question="Why?"), {}, 400),
            ("chat without question", self.body(agent="chat"), {}, 400),
            ("chat with blank question", self.body(agent="chat", question="   "), {}, 400),
            ("chat with long question", self.body(agent="chat", question="x" * 1001), {}, 400),
            ("number as case", self.body(case_id=5), {}, 400),
            ("bad clock text", self.body(as_of="tomorrow"), {}, 400),
            ("unknown run", self.body(run="nosuchrun"), {}, 404),
            ("unknown case", self.body(case_id="CASE/S-26-0001"), {}, 404),
            ("odd case text", self.body(case_id="CASE/S-26-1159 --model x"), {}, 404),
            ("wrong clock", self.body(as_of=BEFORE), {}, 409),
        ]
        for label, body, headers, expected in cases:
            with self.subTest(label):
                status, answer = self.start(body, **headers)
                self.assertEqual(status, expected, (label, answer))
                self.assertIsInstance(answer["error"], str)
                self.assertEqual(self.job(), {"job": None, "busy": False}, label)
        # Same-origin fetch and the localhost origin are accepted.
        status, answer = self.start(**{"Sec-Fetch-Site": "same-origin", "Origin": "http://localhost:%d" % self.port})
        self.assertEqual(status, 202, answer)
        self.wait_ended()

    def test_03_one_job_at_a_time_and_the_clock_waits(self):
        os.environ["TWIN_STUB_MODE"] = "sleep:3"
        self.assertEqual(self.start()[0], 202)
        self.assertTrue(self.job()["busy"])
        status, answer = self.start(self.body(agent="root-cause"))
        self.assertEqual(status, 409, answer)
        self.assertIn(self.run_name, answer["error"])
        self.assertIn("lot-scoping", answer["error"])
        status, answer = self.request("POST", "/api/advance", {"run": self.run_name, "as_of": LATER})
        self.assertEqual((status, answer["error"]), (409, jobs.ADVANCE_WAITS))
        # Reads are answered while the job runs: no lock is held by the job.
        status, answer = self.request("GET", "/api/cases?run=%s&as_of=%s" % (self.run_name, AT))
        self.assertEqual((status, answer["data"]["cases"][0]["case_id"]), (200, self.case_id))
        ended = self.wait_ended()
        self.assertEqual((ended["job"]["ok"], ended["busy"]), (True, False))
        self.assertGreaterEqual(ended["job"]["seconds"], 3)
        self.assertEqual(len(self.agent_runs()), 1)
        status, answer = self.request("POST", "/api/advance", {"run": self.run_name, "as_of": LATER})
        self.assertEqual((status, answer["data"]["cursor"]), (200, LATER))

    def test_04_a_failed_agent_ends_not_ok_and_reads_go_on(self):
        os.environ["TWIN_STUB_MODE"] = "fail:2"
        self.assertEqual(self.start()[0], 202)
        started = time.monotonic()
        status, _ = self.request("GET", "/api/samples?run=%s&as_of=%s" % (self.run_name, AT))
        self.assertEqual(status, 200)
        self.assertLess(time.monotonic() - started, 2, "a read waited for the job")
        job = self.wait_ended()["job"]
        self.assertEqual((job["state"], job["ok"], job["reason"]), ("ended", False, jobs.FAILED))
        self.assertEqual(self.agent_runs(), [])
        # Exit 1: the run failed but the failed run is recorded; the page must not say otherwise.
        os.environ["TWIN_STUB_MODE"] = "failrec"
        self.assertEqual(self.start()[0], 202)
        job = self.wait_ended()["job"]
        self.assertEqual((job["ok"], job["reason"]), (False, jobs.FAILED_RECORDED))
        self.assertEqual([r["status"] for r in self.agent_runs()], ["failed"])

    def test_05_a_job_over_the_time_limit_is_killed(self):
        os.environ["TWIN_STUB_MODE"] = "forever"
        jobs.TIME_LIMIT = 2
        self.assertEqual(self.start()[0], 202)
        job = self.wait_ended(30)["job"]
        self.assertEqual((job["ok"], job["reason"]), (False, jobs.TOO_LONG))
        self.assertLess(job["seconds"], 20)
        self.assertFalse(self.job()["busy"])

    def test_06_missing_command_is_503_and_nothing_starts(self):
        jobs.set_command([str(OUT / "no-such-python.exe"), "-B", "-m", "agents.twin_agents.supervisor"])
        status, answer = self.start()
        self.assertEqual((status, answer["error"]), (503, jobs.NOT_INSTALLED))
        self.assertEqual(self.job(), {"job": None, "busy": False})
        jobs.set_command(None)
        self.assertEqual(self.start()[0], 503)

    def test_07_chat_question_goes_through_a_file_that_is_deleted(self):
        question = "Which lots ran on slicer 3 after the last clean? Answer in one line; ÆØÅ ok."
        status, answer = self.start(self.body(agent="chat", question=question))
        self.assertEqual(status, 202, answer)
        self.assertTrue(self.wait_ended()["job"]["ok"])
        [record] = self.agent_runs()
        status, whole = self.request("GET", "/api/agent-runs?run=%s&as_of=%s&id=%s"
                                     % (self.run_name, AT, record["agent_run_id"]))
        self.assertEqual(whole["data"]["prompt"], question)
        question_file = whole["data"]["system"].removeprefix("question file: ")
        self.assertTrue(question_file and question_file != "None")
        self.assertFalse(Path(question_file).exists())
        [log] = jobs.LOGS.glob(self.run_name + "-*.log")
        self.assertNotIn(question, log.read_text(encoding="utf-8"))   # never on the command line

    def test_08_nothing_of_the_child_output_in_any_answer(self):
        self.assertEqual(self.start()[0], 202)
        self.wait_ended()
        self.assertTrue(type(self).answers)
        self.assertFalse([a for a in type(self).answers if MARKER in a])

    # the small fixes of the same wave

    def test_09_agent_runs_list_by_recorded_order_and_capped(self):
        def record(number):
            return {"run": self.run_name, "as_of": AT, "agent_run": {
                "agent_run_id": "AR-%d" % number, "agent": "chat", "case_id": self.case_id,
                "status": "completed", "runner": "test", "provider": "none", "model": "none",
                "system": "s", "prompt": "p", "answer": "", "input_tokens": None, "output_tokens": None,
                "cost": None, "cost_note": "No model.", "wall_started": "2026-11-16T10:00:00Z",
                "wall_seconds": 0.0, "tool_calls": [], "refused": [], "findings": []}}
        for number in (9, 10):
            api.write("agent-runs", record(number))
        self.assertEqual([r["agent_run_id"] for r in self.agent_runs()], ["AR-9", "AR-10"])
        for agent in ("regulatory-notification", "recall-coordination"):
            self.assertIn(agent, api.AGENT_NAMES)
        with closing(sqlite3.connect(self.ledger)) as conn:
            conn.executemany("INSERT INTO agent_runs (agent_run_id,recorded_at) VALUES (?,?)",
                             [("AR-fill-%03d" % i, AT) for i in range(api.AGENT_RUNS_LIMIT - 2)])
            conn.commit()
        with self.assertRaises(api.APIError) as caught:
            api.write("agent-runs", record(11))
        self.assertEqual(caught.exception.status, 409)
        self.assertIn("200", str(caught.exception))
        self.assertFalse(api.write("agent-runs", record(9))["data"]["created"])   # a retry still answers

    def test_10_cross_site_api_requests_and_frame_headers(self):
        url = "/api/cases?run=%s&as_of=%s" % (self.run_name, AT)
        for site, expected in (("cross-site", 403), ("same-site", 403), ("same-origin", 200), ("none", 200)):
            with self.subTest(site):
                self.assertEqual(self.request("GET", url, headers={"Sec-Fetch-Site": site})[0], expected)
        status, answer = self.request("POST", "/api/advance", {"run": self.run_name, "as_of": LATER},
                                      {"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(status, 403, answer)
        response, _ = self.request("GET", "/twin.html", raw=True)
        self.assertEqual(response.status, 200)
        self.assertEqual((response.getheader("X-Frame-Options"), response.getheader("X-Content-Type-Options")),
                         ("DENY", "nosniff"))
        response, _ = self.request("GET", url, raw=True)
        self.assertEqual((response.getheader("X-Frame-Options"), response.getheader("X-Content-Type-Options")),
                         ("DENY", "nosniff"))
        self.assertEqual(len(response.headers.get_all("X-Content-Type-Options")), 1)
        response, _ = self.request("GET", "/no-such-page.html", raw=True)
        self.assertEqual((response.status, response.getheader("X-Frame-Options")), (404, "DENY"))

    # fixes of the independent security check

    def test_11_surrogate_question_digits_two_origins_failed_launch(self):
        def question_files():
            return set(Path(tempfile.gettempdir()).glob("twin-question-*.txt"))
        before = question_files()
        raw = ('{"run": "%s", "as_of": "%s", "agent": "chat", "case_id": "%s", "question": "why \\ud800"}'
               % (self.run_name, AT, self.case_id)).encode()
        status, answer = self.start(raw)
        self.assertEqual(status, 400, answer)
        self.assertEqual(self.job(), {"job": None, "busy": False})
        for case in ("CASE/S-٢٦-١١٥٩", "CASE/S-２６-1159"):
            with self.assertRaises(jobs.JobError):
                jobs.check_case_id(case)
        # Two Origin headers (a browser sends one): refused even when the first is the page's own.
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            body = json.dumps(self.body()).encode()
            conn.putrequest("POST", "/api/agent-jobs")
            for key, value in (("Content-Type", "application/json"), ("Content-Length", str(len(body))),
                               ("Origin", self.origin), ("Origin", "http://evil.example")):
                conn.putheader(key, value)
            conn.endheaders(body)
            self.assertEqual(conn.getresponse().status, 403)
        finally:
            conn.close()
        self.assertEqual(self.job(), {"job": None, "busy": False})
        # A launch that fails: 500 with the fixed sentence, the ended job recorded, not busy, no file left.
        # Popen itself raises (#189): a fake .exe on disk can make CreateProcess block in the OS for
        # minutes on Windows, under the job lock, which stalled the whole group.
        with mock.patch.object(jobs.subprocess, "Popen", side_effect=OSError(193, "not a valid Win32 application")):
            status, answer = self.start(self.body(agent="chat", question="hello"))
        self.assertEqual((status, answer["error"]), (500, jobs.NOT_STARTED))
        job = self.job()
        self.assertEqual((job["job"]["state"], job["job"]["ok"], job["job"]["reason"], job["busy"]),
                         ("ended", False, jobs.NOT_STARTED, False))
        self.assertFalse(question_files() - before)

    def test_12_writes_that_move_the_clock_wait_and_grandchildren_end(self):
        os.environ["TWIN_STUB_MODE"] = "sleep:3"
        self.assertEqual(self.start()[0], 202)
        mail = "Sample: S-26-9999\nResult: not_detected\nReport: later"
        for route, body in (("/api/intake", {"run": self.run_name, "as_of": LATER, "email": mail}),
                            ("/api/inbox", {"run": self.run_name, "as_of": LATER, "email": mail}),
                            ("/api/advance", {"run": self.run_name, "as_of": LATER})):
            with self.subTest(route):
                status, answer = self.request("POST", route, body, {"Origin": self.origin})
                self.assertEqual((status, answer.get("error")), (409, jobs.ADVANCE_WAITS))
        # A signature is made at the cursor and does not move the clock: accepted during the job.
        case = self.request("GET", "/api/cases?run=%s&as_of=%s" % (self.run_name, AT))[1]["data"]["cases"][0]
        status, answer = self.request("POST", "/api/actions", {
            "run": self.run_name, "as_of": AT, "request_id": "sign-during-job", "action": "sign_scope",
            "target": self.case_id, "step": "hold", "scope_version": case["snapshot_at"],
            "name": "Alex Example", "role": "QA manager"}, {"Origin": self.origin})
        self.assertEqual(status, 200, answer)
        self.assertTrue(self.wait_ended()["job"]["ok"])
        self.assertEqual(len(self.agent_runs()), 1)
        # A child that ends by itself: what it started does not outlive the job.
        pids = OUT / "grandchild.json"
        pids.unlink(missing_ok=True)
        code = ("import subprocess,sys,json;"
                "g=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)']);"
                "open(%r,'w').write(json.dumps(g.pid))" % str(pids))
        jobs.set_command([sys.executable, "-c", code])
        self.assertEqual(self.start()[0], 202)
        self.wait_ended()
        grand = json.loads(pids.read_text())
        time.sleep(0.5)
        if sys.platform == "win32":
            listed = subprocess.run(["tasklist", "/FI", "PID eq %d" % grand, "/NH", "/FO", "CSV"],
                                    capture_output=True, text=True).stdout
            alive = ('"%d"' % grand) in listed
            subprocess.run(["taskkill", "/PID", str(grand), "/F"], capture_output=True)
        else:
            try:
                os.kill(grand, 0)
                alive = True
            except OSError:
                alive = False
        self.assertFalse(alive, "the grandchild outlived the job")


if __name__ == "__main__":
    unittest.main(verbosity=2)
