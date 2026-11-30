"""Stage 7: the record of one agent run in the run's ledger (POST/GET /api/agent-runs).

The contract is agents/README.md, "The record of one agent run". One run is created
once (history replay, about a minute) with the positive result of S-26-1159, which
opens the case; each test works on a copy of it. The HTTP server runs in this process
on a free port (port 0). Everything this suite writes goes to tests/_out/agentledger.

Run from the repository root:
    python -B tests/run_all.py agentledger
"""
from contextlib import closing
import copy
import gc
import hashlib
import http.client
import json
from pathlib import Path
import shutil
import sqlite3
import sys
import threading
import unittest
from urllib.parse import quote

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support
OUT = _support.out("agentledger")   # everything this suite writes (its runs folder)
import twin_server as api
import twin_state

AT = "2026-11-03T15:00"
BEFORE = "2026-11-03T14:59"
LATER = "2026-11-03T15:01"
RUNS = OUT / "agent-test-runs"
AGENT_TABLES = {"agent_runs", "agent_tool_calls", "agent_findings"}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class AgentLedger(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original_runs = twin_state.RUNS
        if RUNS.exists():
            shutil.rmtree(RUNS)
        twin_state.RUNS = RUNS
        api._create_run("base", AT)
        data = api.write("intake", {"run": "base", "as_of": AT, "email":
                                    "Sample: S-26-1159\nResult: detected\nReport: Synthetic positive"})["data"]
        cls.case_id = data["cases"][0]["case_id"]
        cls.http = api.make_server(0)
        cls.port = cls.http.server_port
        cls.thread = threading.Thread(target=cls.http.serve_forever, daemon=True)
        cls.thread.start()
        cls.count = 0

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.thread.join(timeout=30)
        cls.http.server_close()
        api.records.use_db(api.DATABASES["twin"])
        gc.collect()
        shutil.rmtree(RUNS, ignore_errors=True)
        twin_state.RUNS = cls.original_runs

    def setUp(self):
        type(self).count += 1
        self.run_name = "t%02d" % self.count
        shutil.copytree(RUNS / "base", RUNS / self.run_name)
        self.path, self.ledger = api._run_paths(self.run_name)

    def tearDown(self):
        api.records.use_db(api.DATABASES["twin"])
        gc.collect()
        shutil.rmtree(RUNS / self.run_name, ignore_errors=True)

    # helpers

    def record(self, **changes):
        agent_run = {
            "agent_run_id": "AR-lot-scoping-" + self.case_id + "-1",
            "agent": "lot-scoping",
            "case_id": self.case_id,
            "status": "completed",
            "runner": "github-copilot-sdk 1.0.31",
            "provider": "github-copilot",
            "model": "claude-sonnet-5.5",
            "system": "the instructions given to the agent",
            "prompt": "the task given to the agent",
            "answer": "the agent's raw final answer",
            "input_tokens": 15000,
            "output_tokens": 900,
            "cost": None,
            "cost_note": "Copilot subscription: no price per call is reported.",
            "wall_started": "2026-11-15T22:10:03Z",
            "wall_seconds": 41.2,
            "tool_calls": [
                {"seq": 1, "tool": "twin_scope",
                 "args": {"run": self.run_name, "as_of": AT, "trigger": "S-26-1159"},
                 "answer": "scope answer as text"},
                {"seq": 2, "tool": "twin_trace", "args": {"lots": "L263053A"},
                 "answer": "trace answer as text"},
            ],
            "refused": [],
            "findings": [
                {"kind": "finding", "title": "Lot L263053A ran on SL-3 after the last clean",
                 "text": "The scope lists the lot as affected.", "lots": ["L263053A"],
                 "evidence": [{"seq": 1, "record": "affected: L263053A"}], "proposed_change": None},
                {"kind": "proposal", "title": "Widen the window to the previous clean",
                 "text": "The clean before the run was not verified.", "lots": [],
                 "evidence": [{"seq": 1, "record": "windows"}, {"seq": 2, "record": "trace"}],
                 "proposed_change": "Start the window at the last verified clean of SL-3."},
            ],
        }
        agent_run.update(changes)
        return {"run": self.run_name, "as_of": AT, "agent_run": agent_run}

    def request(self, method, url, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        try:
            headers = dict(headers or {})
            if body is not None and not isinstance(body, bytes):
                body = json.dumps(body).encode()
            if body is not None:
                headers.setdefault("Content-Type", "application/json")
            conn.request(method, url, body=body, headers=headers)
            response = conn.getresponse()
            return response.status, json.loads(response.read())
        finally:
            conn.close()

    def post(self, body, **headers):
        return self.request("POST", "/api/agent-runs", body, headers)

    def get(self, at=AT, run_id=None):
        url = "/api/agent-runs?run=%s&as_of=%s" % (self.run_name, at)
        if run_id is not None:
            url += "&id=" + quote(run_id, safe="")
        return self.request("GET", url)

    def agent_tables(self):
        with closing(sqlite3.connect(self.ledger)) as conn:
            return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")} & AGENT_TABLES

    def ledger_rows(self):
        with closing(sqlite3.connect(self.ledger)) as conn:
            tables = [r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
            return {t: sorted(conn.execute('SELECT * FROM "%s"' % t).fetchall(), key=repr)
                    for t in tables if t not in AGENT_TABLES}

    # tests

    def test_01_happy_path_and_list_read(self):
        status, body = self.post(self.record())
        self.assertEqual(status, 200, body)
        run_id = "AR-lot-scoping-" + self.case_id + "-1"
        self.assertEqual(body["data"], {"created": True, "agent_run_id": run_id, "recorded_at": AT,
                                        "finding_ids": [run_id + "/F01", run_id + "/F02"]})
        self.assertEqual((body["run"], body["cursor"], body["as_of"]), (self.run_name, AT, AT))
        status, body = self.get()
        self.assertEqual(status, 200, body)
        [item] = body["data"]
        for hidden in ("system", "prompt", "answer"):
            self.assertNotIn(hidden, item)
        self.assertEqual((item["agent"], item["case_id"], item["status"], item["recorded_at"],
                          item["cost"], item["refused"]),
                         ("lot-scoping", self.case_id, "completed", AT, None, []))
        self.assertEqual(item["tool_calls"][0], {
            "seq": 1, "tool": "twin_scope", "answer_chars": len("scope answer as text"),
            "args": {"run": self.run_name, "as_of": AT, "trigger": "S-26-1159"}})
        finding, proposal = item["findings"]
        self.assertEqual(finding["lots"], ["L263053A"])
        self.assertEqual(finding["evidence"], [{"seq": 1, "record": "affected: L263053A"}])
        self.assertEqual((finding["kind"], finding["proposed_change"], finding["recorded_at"],
                          finding["case_id"], finding["agent_run_id"]),
                         ("finding", None, AT, self.case_id, run_id))
        self.assertEqual(proposal["proposed_change"], "Start the window at the last verified clean of SL-3.")
        self.assertEqual(self.agent_tables(), AGENT_TABLES)

    def test_02_identical_retry_is_not_written_again(self):
        first = self.post(self.record())[1]["data"]
        status, body = self.post(self.record())
        self.assertEqual(status, 200, body)
        self.assertEqual(body["data"], {**first, "created": False})
        with closing(sqlite3.connect(self.ledger)) as conn:
            self.assertEqual([conn.execute("SELECT count(*) FROM " + t).fetchone()[0]
                              for t in ("agent_runs", "agent_tool_calls", "agent_findings")], [1, 2, 2])

    def test_03_changed_record_under_same_id_is_409(self):
        self.post(self.record())
        before = sha(self.ledger)
        status, body = self.post(self.record(answer="a different answer"))
        self.assertEqual(status, 409, body)
        self.assertIn("already recorded with a different record", body["error"])
        self.assertEqual(sha(self.ledger), before)
        self.assertEqual(self.get(run_id="AR-lot-scoping-" + self.case_id + "-1")[1]["data"]["answer"],
                         "the agent's raw final answer")

    def test_04_invalid_records_refused_and_nothing_written(self):
        good = self.record()
        unknown = self.record(extra="x")
        bad_seq = self.record()
        bad_seq["agent_run"]["findings"][0]["evidence"][0]["seq"] = 3
        no_evidence = self.record()
        no_evidence["agent_run"]["findings"][0]["evidence"] = []
        no_change = self.record()
        no_change["agent_run"]["findings"][1]["proposed_change"] = None
        change_on_finding = self.record()
        change_on_finding["agent_run"]["findings"][0]["proposed_change"] = "Change it."
        wrong_clock = {**good, "as_of": BEFORE}
        unknown_case = self.record(case_id="CASE/S-26-0001")
        unknown_agent = self.record(agent="recall-writer")
        seq_gap = self.record()
        seq_gap["agent_run"]["tool_calls"][1]["seq"] = 3
        failed_with_findings = self.record(status="failed")
        unknown_in_finding = self.record()
        unknown_in_finding["agent_run"]["findings"][0]["score"] = 1
        long_title = self.record()
        long_title["agent_run"]["findings"][0]["title"] = "x" * 201
        lots_not_ids = self.record()
        lots_not_ids["agent_run"]["findings"][0]["lots"] = "L263053A"
        cases = [
            ("unknown field", unknown, 400, "unknown field"),
            ("bad evidence seq", bad_seq, 400, "seq of a tool call"),
            ("finding without evidence", no_evidence, 400, "no evidence"),
            ("proposal without proposed_change", no_change, 400, "proposed_change"),
            ("finding with proposed_change", change_on_finding, 400, "null for a finding"),
            ("wrong as_of", wrong_clock, 409, "current run clock"),
            ("unknown case", unknown_case, 409, "not a case open"),
            ("unknown agent", unknown_agent, 400, "agent must be one of"),
            ("tool seq gap", seq_gap, 400, "in order"),
            ("failed run with findings", failed_with_findings, 400, "failed run has no findings"),
            ("unknown field in a finding", unknown_in_finding, 400, "unknown field"),
            ("title over 200", long_title, 400, "title"),
            ("lots not a list", lots_not_ids, 400, "lots"),
            ("missing agent_run", {"run": self.run_name, "as_of": AT}, 400, "Use exactly"),
            ("as_of after cursor", {**good, "as_of": LATER}, 409, "current run clock"),
        ]
        before = sha(self.ledger)
        for label, body, expected, text in cases:
            with self.subTest(label):
                status, answer = self.post(body)
                self.assertEqual(status, expected, (label, answer))
                self.assertIn(text, answer["error"], label)
                self.assertEqual(self.agent_tables(), set(), label)
                self.assertEqual(sha(self.ledger), before, label)
        # NaN is read by json but is not a number the record allows.
        raw = json.dumps(self.record(cost=0.5)).replace("0.5", "NaN").encode()
        status, answer = self.post(raw)
        self.assertEqual(status, 400, answer)
        self.assertEqual(self.agent_tables(), set())
        self.assertEqual(self.get()[1]["data"], [])

    def test_05_read_before_recorded_at_does_not_show_it(self):
        run_id = "AR-lot-scoping-" + self.case_id + "-1"
        self.post(self.record())
        self.assertEqual(self.get(BEFORE)[1]["data"], [])
        status, body = self.get(BEFORE, run_id)
        self.assertEqual(status, 404, body)
        # A second run recorded after the clock moved on is hidden at the earlier clock.
        status, body = self.request("POST", "/api/advance", {"run": self.run_name, "as_of": LATER})
        self.assertEqual(status, 200, body)
        later = self.record(agent_run_id="AR-later")
        later["as_of"] = LATER
        status, body = self.post(later)
        self.assertEqual((status, body["data"]["recorded_at"]), (200, LATER), body)
        self.assertEqual([r["agent_run_id"] for r in self.get(AT)[1]["data"]], [run_id])
        self.assertEqual([r["agent_run_id"] for r in self.get(LATER)[1]["data"]], [run_id, "AR-later"])
        # The identical retry after the clock moved on still answers created:false.
        self.assertFalse(self.post(self.record())[1]["data"]["created"])

    def test_06_id_read_returns_the_whole_run(self):
        record = self.record()
        record["agent_run"]["tool_calls"][1]["answer"] = "line one\nline two æøå"
        self.post(record)
        status, body = self.get(run_id=record["agent_run"]["agent_run_id"])
        self.assertEqual(status, 200, body)
        item = body["data"]
        for field in ("system", "prompt", "answer"):
            self.assertEqual(item[field], record["agent_run"][field])
        self.assertEqual([c["answer"] for c in item["tool_calls"]],
                         [c["answer"] for c in record["agent_run"]["tool_calls"]])
        self.assertEqual(item["tool_calls"][1]["answer_chars"], len(record["agent_run"]["tool_calls"][1]["answer"]))
        status, body = self.get(run_id="AR-missing")
        self.assertEqual(status, 404, body)

    def test_07_old_ledger_without_tables_reads_empty(self):
        before = sha(self.ledger)
        status, body = self.get()
        self.assertEqual((status, body["data"], body["cursor"]), (200, [], AT))
        self.assertEqual(self.get(run_id="AR-any")[0], 404)
        self.assertEqual(self.agent_tables(), set())
        self.assertEqual(sha(self.ledger), before)
        # The read requires a run, like cases.
        status, body = self.request("GET", "/api/agent-runs?as_of=" + AT)
        self.assertEqual(status, 400, body)
        self.assertIn("requires a run", body["error"])
        self.assertEqual(self.request("GET", "/api/agent-runs?run=%s&as_of=%s" % (self.run_name, LATER))[0], 409)

    def test_08_nothing_else_changes(self):
        files = {p: sha(p) for p in (self.path, api.engine.state_path(self.path))}
        rows = self.ledger_rows()
        reads = {e: api.answer(e, {"run": self.run_name, "as_of": AT})["data"]
                 for e in ("cases", "proposals", "decisions")}
        self.assertTrue(reads["cases"]["cases"] and reads["cases"]["holds"] and reads["proposals"])
        self.assertEqual(self.post(self.record())[0], 200)
        self.assertEqual({p: sha(p) for p in files}, files)            # run copy and plant: byte for byte
        self.assertEqual(self.ledger_rows(), rows)                     # scope, holds, proposals: row for row
        self.assertEqual({e: api.answer(e, {"run": self.run_name, "as_of": AT})["data"]
                          for e in reads}, reads)

    def test_09_body_limit_is_4_mb_on_this_route_only(self):
        # Just over the ordinary limit (and under the drained size, so the refusal reaches us).
        record = self.record()
        record["agent_run"]["tool_calls"][0]["answer"] = "x" * 70000
        raw = json.dumps(record).encode()
        self.assertGreater(len(raw), 65536)
        status, body = self.post(raw)
        self.assertEqual(status, 200, body)
        status, body = self.request("POST", "/api/intake", raw)
        self.assertEqual(status, 413, body)
        big = self.record(agent_run_id="AR-big")
        big["agent_run"]["tool_calls"][0]["answer"] = "x" * 300000
        big["agent_run"]["tool_calls"][1]["answer"] = "y" * 300000
        status, body = self.post(big)
        self.assertEqual(status, 200, body)
        self.assertEqual([c["answer_chars"] for c in self.get(run_id="AR-big")[1]["data"]["tool_calls"]],
                         [300000, 300000])
        status, body = self.post(b" " * (api.AGENT_BODY_LIMIT + 1))
        self.assertEqual(status, 413, body)
        too_long = self.record(agent_run_id="AR-too-long")
        too_long["agent_run"]["tool_calls"][0]["answer"] = "x" * 300001
        status, body = self.post(too_long)
        self.assertEqual(status, 400, body)
        self.assertIn("300000", body["error"])

    def test_10_origin_and_content_type_checked(self):
        status, body = self.post(self.record(), Origin="http://evil.example")
        self.assertEqual(status, 403, body)
        status, body = self.post(json.dumps(self.record()).encode(), **{"Content-Type": "text/plain"})
        self.assertEqual(status, 415, body)
        status, body = self.request("POST", "/api/agent-runs?run=x", self.record())
        self.assertEqual(status, 400, body)
        status, body = self.post(b"[" * 5000 + b"]" * 5000)
        self.assertEqual(status, 400, body)
        self.assertEqual(self.agent_tables(), set())

    def test_11_direct_call_matches_contract_example_shape(self):
        # The contract's example record, field for field, with this run's names.
        record = self.record()
        example = copy.deepcopy(record)
        example["agent_run"]["findings"] = example["agent_run"]["findings"][:1]
        example["agent_run"]["tool_calls"] = example["agent_run"]["tool_calls"][:1]
        data = api.write("agent-runs", example)["data"]
        self.assertTrue(data["created"])
        with self.assertRaises(api.APIError) as caught:
            api.write("agent-runs", {**example, "db": "twin"})
        self.assertEqual(caught.exception.status, 400)

    # stage 7 acceptance: replay is identical, a finding is hidden before its time

    def raw(self, url):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        try:
            conn.request("GET", url)
            response = conn.getresponse()
            return response.status, response.read()
        finally:
            conn.close()

    def run_url(self, at, run_id=None):
        url = "/api/agent-runs?run=%s&as_of=%s" % (self.run_name, at)
        return url + ("&id=" + quote(run_id, safe="") if run_id else "")

    def advance(self, at):
        status, body = self.request("POST", "/api/advance", {"run": self.run_name, "as_of": at})
        self.assertEqual(status, 200, body)

    def post_at(self, at, agent_run_id, **changes):
        body = self.record(agent_run_id=agent_run_id, **changes)
        body["as_of"] = at
        status, answer = self.post(body)
        self.assertEqual((status, answer["data"]["created"], answer["data"]["recorded_at"]),
                         (200, True, at), answer)
        return body

    def test_12_replay_reads_are_byte_identical_also_after_a_restart(self):
        first, second = "AR-replay-1", "AR-replay-2"
        self.post_at(AT, first)
        self.advance(LATER)
        self.post_at(LATER, second)
        urls = [self.run_url(LATER), self.run_url(LATER, first), self.run_url(LATER, second),
                self.run_url(AT), self.run_url(AT, first)]
        before = [self.raw(u) for u in urls]
        self.assertEqual([s for s, _ in before], [200] * 5)
        self.assertEqual([r["agent_run_id"] for r in json.loads(before[0][1])["data"]], [first, second])
        self.assertEqual([r["agent_run_id"] for r in json.loads(before[3][1])["data"]], [first])
        self.assertEqual([self.raw(u) for u in urls], before)                 # read twice
        self.assertEqual(self.raw(self.run_url(AT, second))[0], 404)          # hidden at the earlier clock
        cls = type(self)
        cls.http.shutdown()
        cls.thread.join(timeout=30)
        cls.http.server_close()
        cls.http = api.make_server(0)                                         # a new server, same runs folder
        cls.port = cls.http.server_port
        cls.thread = threading.Thread(target=cls.http.serve_forever, daemon=True)
        cls.thread.start()
        self.assertEqual([self.raw(u) for u in urls], before)
        self.assertEqual(self.raw(self.run_url(AT, second))[0], 404)

    def test_13_case_and_run_and_proposal_hidden_before_their_time(self):
        mail = self.request("POST", "/api/inbox", {"run": self.run_name, "as_of": AT, "email":
                            "Hello, your sample S-26-1159: Listeria monocytogenes detected in the swab"})
        self.assertEqual(mail[0], 200, mail)
        message_id = mail[1]["data"]["message_id"]
        self.advance(LATER)                                                   # T = LATER, T - 1 minute = AT
        run_id = "AR-lot-scoping-" + self.case_id + "-1"
        self.post_at(LATER, run_id)
        match = {"message_id": message_id, "sample_id": "S-26-1159", "verdict": "detected",
                 "sample_quote": "your sample S-26-1159", "verdict_quote": "Listeria monocytogenes detected in the swab",
                 "confidence": "high", "reason": "The e-mail names the sample and the result.",
                 "conflicts": [], "candidates": []}
        self.assertEqual(set(match), api.MATCH_FIELDS)
        proposal = self.record(
            agent_run_id="AR-quality-signal-%s-1" % message_id, agent="quality-signal", case_id=message_id,
            findings=[{"kind": "proposal", "title": "Match to S-26-1159", "text": "The e-mail names it.",
                       "lots": [], "evidence": [{"seq": 1, "record": "samples"}],
                       "proposed_change": "Register the result on S-26-1159.", "match": match}])
        proposal["as_of"] = LATER
        status, body = self.post(proposal)
        self.assertEqual(status, 200, body)
        cases = lambda at: [c["case_id"] for c in self.request(
            "GET", "/api/cases?run=%s&as_of=%s" % (self.run_name, at))[1]["data"]["cases"]]
        inbox = lambda at: self.request("GET", "/api/inbox?run=%s&as_of=%s" % (self.run_name, at))[1]["data"]
        # One minute before the agent runs: the case is there, the runs and the proposal are not.
        self.assertEqual(cases(AT), [self.case_id])
        self.assertEqual(self.get(AT)[1]["data"], [])
        self.assertEqual(self.get(AT, run_id)[0], 404)
        self.assertEqual(self.get(AT, proposal["agent_run"]["agent_run_id"])[0], 404)
        [waiting] = inbox(AT)
        self.assertEqual((waiting["state"], waiting["proposal"]), ("waiting", None))
        # At T: all of them.
        self.assertEqual(cases(LATER), [self.case_id])
        self.assertEqual([r["agent_run_id"] for r in self.get(LATER)[1]["data"]],
                         [run_id, proposal["agent_run"]["agent_run_id"]])
        self.assertEqual(self.get(LATER, run_id)[0], 200)
        [proposed] = inbox(LATER)
        self.assertEqual((proposed["state"], proposed["proposal"]["sample_id"], proposed["proposal"]["proposed_at"]),
                         ("proposed", "S-26-1159", LATER))

    def test_14_runs_are_listed_in_the_order_they_were_recorded(self):
        ids = ["AR-ord-%d" % n for n in range(1, 13)]
        for run_id in ids:
            self.post_at(AT, run_id)
        self.advance(LATER)
        self.post_at(LATER, "AR-ord-0")                                       # sorts first as text
        recorded = ids + ["AR-ord-0"]
        # The old order (id as text) would differ from the recorded order, so this test tells them apart.
        self.assertNotEqual(sorted(recorded), recorded)
        self.assertEqual(sorted(ids)[:3], ["AR-ord-1", "AR-ord-10", "AR-ord-11"])
        listed = [r["agent_run_id"] for r in self.get(LATER)[1]["data"]]
        self.assertEqual(listed, recorded)
        self.assertEqual([r["agent_run_id"] for r in self.get(AT)[1]["data"]], ids)

    def test_15_replayed_write_after_the_clock_moved_changes_no_byte(self):
        body = self.post_at(AT, "AR-idem-1")
        self.advance(LATER)
        before = sha(self.ledger)
        status, answer = self.post(body)
        self.assertEqual(status, 200, answer)
        self.assertEqual((answer["data"]["created"], answer["data"]["recorded_at"]), (False, AT))
        self.assertEqual(sha(self.ledger), before)
        self.assertEqual([r["agent_run_id"] for r in self.get(LATER)[1]["data"]], ["AR-idem-1"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
