"""Group incident: the Incident Supervisor's server side, waves 2a and 2b (plan task 2P, second part):
the pin of the procedure in the run's ledger, the proposal "Start the investigation", its confirmation as a
recorded decision and nothing else, and the read `procedure`.

Written from docs/plan-incident-supervisor.md ("The path, step by step" and the rules under it, "How a dairy does
this, and what I propose", waves 2a and 2b, "Verification, end to end" point 1) and from the public surface of
tasks 2H and 2M. The server runs as a process on TWIN_TEST_PORT with its own runs folder under
tests/_out/incident/runs; a second one (port + 1, class PinStaysAsItWas) reads a TEMPORARY copy of the folder
of procedures (TWIN_PROCEDURES). The runs are made ONCE (alarm A, alarm C, a case opened by a confirmed e-mail),
and every test works on a copy of one of them, as tests/twin/stage-9/test_actions.py does.
A run made before this change (tests/_out/supervisor/runs/w0-C, w0-A) is COPIED; the originals are never touched.

Run from the repository root:
    python -B tests/run_all.py incident
"""
import hashlib
import threading
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import closing

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support
import twin_procedures as procs

OUT = _support.out("incident")
ROOT = _support.ROOT
RUNS = OUT / "runs"
PORT = _support.PORT
AT = "2026-11-03T15:00"
BEFORE = "2026-11-03T14:59"
LATER = "2026-11-03T15:01"
HOUR = "2026-11-03T16:00"
SAMPLE = {"A": "S-26-1159", "C": "S-26-1164"}
CASE = {"A": "CASE/S-26-1159", "C": "CASE/S-26-1164", "M": "CASE/S-26-1159"}
REASON = ("Start the investigation (RP-01 §4.3): the case is open; nothing of the investigation is due "
          "until a person confirms its start.")
PERSON = {"name": "Alex Example", "role": "QA manager"}
START = "start-investigation"
STEPS = ["4.1", "4.2", "4.3", "4.4", "4.5", "4.6", "4.7", "4.8", "4.9"]
SUBSTEPS = [("4.4a", "regulatory-notification"), ("4.4b", "lot-scoping"), ("4.4c", "root-cause")]
PINNED_DOCUMENTS = {"RP-01", "AP-01", "NT-01", "SC-01", "EM-01", "HR-01", "IM-01"}
LEAKS = re.compile(r"Traceback|File \"|\.py\b|[A-Za-z]:\\|/Users/|ozgurkarahan|sqlite", re.I)
OLD = {"oldC": ROOT / "tests" / "_out" / "supervisor" / "runs" / "w0-C",
       "oldA": ROOT / "tests" / "_out" / "supervisor" / "runs" / "w0-A"}


def up(port):
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def start(port, runs, procedures=None, name="server"):
    if up(port):
        raise SystemExit("Port %d already has something listening on it" % port)
    runs.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, TWIN_RUNS=str(runs))
    if procedures is not None:
        env["TWIN_PROCEDURES"] = str(procedures)
    log = (OUT / (name + ".log")).open("a", encoding="utf-8")
    process = subprocess.Popen([sys.executable, "-B", str(_support.SERVER_SCRIPT), "--port", str(port)],
                               cwd=str(ROOT), env=env, stdout=log, stderr=subprocess.STDOUT)
    for _ in range(240):
        if up(port):
            return process
        if process.poll() is not None:
            break
        time.sleep(0.25)
    stop(process)
    raise SystemExit("No server came up on port %d (see %s)" % (port, OUT / (name + ".log")))


def stop(process):
    if process and process.poll() is None:
        process.terminate()
        try:
            process.wait(30)
        except subprocess.TimeoutExpired:
            process.kill()
    time.sleep(0.5)


def call(port, method, target, body=None, headers=None):
    """(status, bytes)."""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=300)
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


def lot_scoping_record(run, case_id):
    """A hand-made record of one Lot Scoping run, as tests/twin/agents/test_agent_ledger.py posts one."""
    return {
        "agent_run_id": "AR-lot-scoping-%s-1" % case_id, "agent": "lot-scoping", "case_id": case_id,
        "status": "completed", "runner": "github-copilot-sdk 1.0.31", "provider": "github-copilot",
        "model": "claude-sonnet-5.5", "system": "the instructions given to the agent",
        "prompt": "the task given to the agent", "answer": "the agent's raw final answer",
        "input_tokens": 15000, "output_tokens": 900, "cost": None,
        "cost_note": "Copilot subscription: no price per call is reported.",
        "wall_started": "2026-11-15T22:10:03Z", "wall_seconds": 41.2,
        "tool_calls": [{"seq": 1, "tool": "twin_scope", "args": {"run": run, "as_of": AT, "trigger": "S-26-1159"},
                        "answer": "scope answer as text"}],
        "refused": [],
        "findings": [{"kind": "finding", "title": "Lot L263053A ran on SL-3 after the last clean",
                      "text": "The scope lists the lot as affected.", "lots": ["L263053A"],
                      "evidence": [{"seq": 1, "record": "affected: L263053A"}], "proposed_change": None}],
    }


def agent_record(run, case_id, agent, title):
    """A hand-made record of one run of another agent, with one finding of the given title."""
    record = lot_scoping_record(run, case_id)
    record.update(agent_run_id="AR-%s-%s-1" % (agent, case_id), agent=agent)
    record["findings"][0]["title"] = title
    return record


BASES = ("decision", "agent", "title", "log", "records", "none")


def keys_of(value):
    """Every key of a JSON value, at any depth."""
    if isinstance(value, dict):
        for k, v in value.items():
            yield k
            yield from keys_of(v)
    elif isinstance(value, list):
        for v in value:
            yield from keys_of(v)


class Incident(unittest.TestCase):
    count = 0

    @classmethod
    def setUpClass(cls):
        if RUNS.exists():
            shutil.rmtree(RUNS, ignore_errors=True)
        RUNS.mkdir(parents=True)
        cls.process = start(PORT, RUNS, None, "main")
        for name in ("A", "C"):
            status, body = cls.post_to("runs", {"run": name, "as_of": AT})
            assert status == 200, body
            status, body = cls.post_to("intake", {"run": name, "as_of": AT, "email":
                                       "Sample: %s\nResult: detected\nReport: Synthetic lab report: "
                                       "Listeria monocytogenes detected." % SAMPLE[name]})
            assert status == 200 and body["data"]["cases"], body
        # A case opened by a confirmed free-text e-mail (the Quality Signal path, RP-01 4.2).
        status, body = cls.post_to("runs", {"run": "M", "as_of": AT})
        assert status == 200, body
        status, body = cls.post_to("inbox", {"run": "M", "as_of": AT, "email":
                                   "Hello, your sample S-26-1159: Listeria monocytogenes detected in the swab"})
        assert status == 200, body
        cls.message_id = body["data"]["message_id"]
        status, body = cls.post_to("actions", {"run": "M", "as_of": AT, "request_id": "mail-confirm",
                                               "action": "confirm_match", "target": cls.message_id,
                                               "sample": "S-26-1159", "verdict": "detected", **PERSON})
        assert status == 200 and body["data"]["cases"], body
        for name, source in OLD.items():
            if source.is_dir():
                shutil.copytree(source, RUNS / name)

    @classmethod
    def tearDownClass(cls):
        stop(cls.process)
        shutil.rmtree(RUNS, ignore_errors=True)

    # helpers

    @classmethod
    def post_to(cls, endpoint, body, headers=None):
        status, data = call(PORT, "POST", "/api/" + endpoint, body, headers)
        try:
            return status, json.loads(data)
        except ValueError:
            return status, data

    def copy(self, base):
        """A private copy of one made run; returns its name."""
        type(self).count += 1
        name = "t%02d%s" % (type(self).count, base)
        shutil.copytree(RUNS / base, RUNS / name)
        return name

    @classmethod
    def restart(cls):
        stop(cls.process)
        cls.process = start(PORT, RUNS, None, "main")

    def raw(self, endpoint, run, at=AT, **params):
        query = "&".join("%s=%s" % kv for kv in [("run", run), ("as_of", at)] + sorted(params.items()))
        return call(PORT, "GET", "/api/%s?%s" % (endpoint, query))

    def read(self, endpoint, run, at=AT, **params):
        status, data = self.raw(endpoint, run, at, **params)
        self.assertEqual(status, 200, (endpoint, data[:300]))
        return json.loads(data)["data"]

    def advance(self, run, at):
        status, body = self.post_to("advance", {"run": run, "as_of": at})
        self.assertEqual(status, 200, body)

    def confirm(self, run, case, request="confirm-1", at=AT, **extra):
        body = {"run": run, "as_of": at, "request_id": request, "action": START, "target": case, **PERSON}
        body.update(extra)
        for key in [k for k, v in body.items() if v is None]:
            del body[key]
        return self.post_to("actions", body)

    def starts(self, run, at=AT):
        return [p for p in self.read("proposals", run, at) if p["action"] == START]

    def ledger(self, run):
        return RUNS / run / "ledger.sqlite"

    def pins(self, run):
        with closing(sqlite3.connect("file:%s?mode=ro" % self.ledger(run).as_posix(), uri=True)) as conn:
            return conn.execute("SELECT case_id,pinned_at,procedure,definition_hash,pin FROM procedure_pins "
                                "ORDER BY case_id").fetchall()

    def plain(self, body, status=None):
        """The answer of a refusal: one plain sentence, no path, no trace."""
        self.assertIsInstance(body, dict, body)
        self.assertEqual(set(body), {"error"}, body)
        self.assertRegex(body["error"], r"^[A-Za-z].*[.?]$", body)
        self.assertNotRegex(body["error"], LEAKS, body)

    def fingerprint(self, run):
        """A hash of every table of the run's three files, the decisions table of the ledger left out."""
        out = {}
        for file in ("run.sqlite", "run-plant-state.sqlite", "ledger.sqlite"):
            path = RUNS / run / file
            with closing(sqlite3.connect("file:%s?mode=ro" % path.as_posix(), uri=True)) as conn:
                for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"):
                    if file == "ledger.sqlite" and name == "decisions":
                        continue
                    digest = hashlib.sha256()
                    for row in conn.execute('SELECT * FROM "%s"' % name):
                        digest.update(repr(row).encode("utf-8"))
                    out[file + "." + name] = digest.hexdigest()
        return out

    # 01 the definition

    def test_01_the_definition_without_a_run_has_the_nine_steps_in_order_each_citing_a_real_section(self):
        status, data = call(PORT, "GET", "/api/procedure")
        self.assertEqual(status, 200, data[:300])
        body = json.loads(data)
        self.assertIs(body["synthetic"], True)
        d = body["data"]
        self.assertNotIn("cases", d)
        self.assertEqual(d["procedure"], "RP-01")
        self.assertEqual([s["id"] for s in d["steps"]], STEPS)
        self.assertRegex(d["definition_hash"], r"^[0-9a-f]{64}$")
        cites = []
        for step in d["steps"]:
            self.assertEqual((step["doc"], step["section"]), ("RP-01", step["id"]), step["id"])
            self.assertIn(step["mark"], ("~", "!", "?", "="), step)
            self.assertIn(step["who"], ("agent", "person", "rule", "code"))
            self.assertTrue(step["title"].strip())
            cites.append((step["doc"], step["section"]))
            cites += [(c["doc"], c["section"]) for c in step["also"]]
            if step["approval"]:
                cites.append((step["approval"]["doc"], step["approval"]["section"]))
        self.assertEqual([s["id"] for s in d["steps"][3]["investigation"]], [s for s, _ in SUBSTEPS])
        self.assertEqual([s["agent"] for s in d["steps"][3]["investigation"]], [a for _, a in SUBSTEPS])
        for sub in d["steps"][3]["investigation"]:
            cites.append((sub["doc"], sub["section"]))
            self.assertEqual(sub["kind"], "agent_run")
        cites += [(d["actions"]["doc"], d["actions"]["section"]), (d["limits"]["doc"], d["limits"]["section"])]
        for kind in d["actions"]["kinds"]:
            cites += [(kind["wording"]["doc"], kind["wording"]["section"])]
            if kind["approval"]:
                cites.append((kind["approval"]["doc"], kind["approval"]["section"]))
        self.assertGreaterEqual(len(cites), 20)
        for doc, section in cites:                       # every citation resolves in the master
            self.assertEqual(procs.read_section(doc, section)["number"], doc, (doc, section))
        self.assertEqual((d["limits"]["steps_per_chain"], d["limits"]["chains_per_run"]), (6, 12))
        masters = {r["number"]: r for r in procs.list_docs()}
        for doc in d["documents"]:
            self.assertEqual((doc["version"], doc["hash"]), (masters[doc["number"]]["version"],
                                                            masters[doc["number"]]["hash"]))
        # The RP-01 section "4" of the master names the nine steps the definition cites.
        self.assertEqual(sorted(s["id"] for s in procs.read_doc("RP-01")["sections"] if re.fullmatch(r"4\.\d", s["id"])),
                         STEPS)

    def test_02_the_read_takes_run_and_as_of_together_or_neither_and_refuses_the_rest_plainly(self):
        for target in ("/api/procedure?run=A", "/api/procedure?as_of=" + AT, "/api/procedure?run=A&as_of=",
                       "/api/procedure?run=&as_of=" + AT, "/api/procedure?foo=Zq7x", "/api/procedure?db=twin",
                       "/api/procedure?run=A&as_of=" + AT + "&run=C", "/api/procedure?run=..%2F..%2FZq7x&as_of=" + AT,
                       "/api/procedure?run=A&as_of=Zq7x", "/api/procedure?run=A&as_of=2026-11-03T15:00%00"):
            status, data = call(PORT, "GET", target)
            self.assertIn(status, (400, 404), (target, data[:200]))
            self.plain(json.loads(data))
            self.assertNotIn("Zq7x", data.decode("utf-8"))
        status, data = call(PORT, "GET", "/api/procedure?run=nosuchrun&as_of=" + AT)
        self.assertIn(status, (400, 404))
        status, data = call(PORT, "GET", "/api/procedure?run=A&as_of=" + LATER)     # later than the run's clock
        self.assertEqual(status, 409, data[:200])
        self.plain(json.loads(data))
        status, data = call(PORT, "POST", "/api/procedure", {"run": "A"})
        self.assertEqual(status, 405)

    # 02 the pin

    def test_03_each_case_has_one_pin_with_the_procedure_the_definition_and_seven_documents(self):
        masters = {r["number"]: r for r in procs.list_docs()}
        definition = json.loads(call(PORT, "GET", "/api/procedure")[1])["data"]
        for run in ("A", "C", "M"):
            rows = self.pins(run)
            cases = self.read("cases", run)["cases"]
            self.assertEqual([r[0] for r in rows], sorted(c["case_id"] for c in cases), run)
            self.assertEqual(len(rows), 1)
            case_id, pinned_at, procedure, definition_hash, pin = rows[0]
            self.assertEqual((case_id, pinned_at, procedure, definition_hash),
                             (CASE[run], AT, "RP-01", definition["definition_hash"]), run)
            pin = json.loads(pin)
            self.assertEqual((pin["procedure"], pin["definition_hash"]), ("RP-01", definition["definition_hash"]))
            self.assertEqual({d["number"] for d in pin["documents"]}, PINNED_DOCUMENTS)
            self.assertEqual(len(pin["documents"]), 7)
            for doc in pin["documents"]:
                self.assertEqual((doc["version"], doc["hash"]),
                                 (masters[doc["number"]]["version"], masters[doc["number"]]["hash"]), doc["number"])
            # The read gives the same pin, with the time it was pinned.
            read = self.read("procedure", run)["cases"]
            self.assertEqual([c["case_id"] for c in read], [CASE[run]])
            self.assertEqual(read[0]["pin"], {**pin, "pinned_at": AT})
            self.assertIsNone(read[0]["note"])

    def test_04_the_pin_is_hidden_before_the_case_and_a_replay_gives_the_same_bytes_also_after_a_restart(self):
        run = self.copy("A")
        self.assertEqual(self.read("procedure", run, BEFORE)["cases"], [])
        first, second = self.raw("procedure", run), self.raw("procedure", run)
        self.assertEqual((first[0], first), (200, second))
        urls = [("procedure", AT), ("procedure", BEFORE), ("proposals", AT), ("proposals", BEFORE), ("decisions", AT)]
        before = {u: self.raw(u[0], run, u[1]) for u in urls}
        self.assertEqual(before[("procedure", BEFORE)][0], 200)
        # The clock moves on: what was asked at an earlier clock gives the same data (the run's cursor is part of
        # an answer, so the data is compared).
        self.advance(run, HOUR)
        for u in urls:
            old = json.loads(before[u][1])["data"]
            self.assertEqual(self.read(u[0], run, u[1]), old, u)
        self.assertEqual(self.read("procedure", run, HOUR)["cases"][0]["pin"],
                         self.read("procedure", run, AT)["cases"][0]["pin"])
        later = {u: self.raw(u[0], run, u[1]) for u in urls}
        self.restart()
        self.assertEqual({u: self.raw(u[0], run, u[1]) for u in urls}, later, "after a restart")
        self.assertEqual(self.raw("procedure", run, HOUR), self.raw("procedure", run, HOUR))

    # 03 the proposal

    def test_05_the_proposal_appears_once_per_case_is_time_filtered_and_has_the_fixed_reason(self):
        for base in ("A", "C", "M"):
            run = self.copy(base)
            self.assertEqual(self.read("proposals", run, BEFORE), [])
            first = self.starts(run)
            self.assertEqual(len(first), 1, base)
            row = first[0]
            self.assertEqual((row["action"], row["target"], row["case_id"], row["reason"], row["proposed_at"],
                              row["retired_at"]), (START, CASE[base], CASE[base], REASON, AT, None))
            self.assertIn("RP-01 §4.3", row["reason"])
            for _ in range(5):                                      # asked five times
                self.assertEqual(self.starts(run), first)
            self.advance(run, HOUR)                                 # one hour on
            self.assertEqual(self.starts(run, HOUR), first, base)
            self.assertEqual(self.starts(run, AT), first, base)
            self.assertEqual(self.starts(run, BEFORE), [], base)
            self.advance(run, "2026-11-03T17:00")
            self.assertEqual(self.starts(run, "2026-11-03T17:00"), first, base)
            self.assertEqual(self.starts(run, LATER), first, base)

    def test_06_the_counts_by_kind_on_both_alarms_and_only_one_row_more_than_before(self):
        def kinds(rows):
            out = {}
            for r in rows:
                out[r["action"]] = out.get(r["action"], 0) + 1
            return out
        a, c = self.read("proposals", "A"), self.read("proposals", "C")
        self.assertEqual((len(a), kinds(a)), (28, {"block": 22, "confirm-hold": 2, "stop": 2, "swab": 1, START: 1}))
        self.assertEqual((len(c), kinds(c)), (11, {"block": 7, "confirm-hold": 1, "stop": 1, "swab": 1, START: 1}))
        for fresh, old in (("A", "oldA"), ("C", "oldC")):
            if not (RUNS / old).is_dir():
                self.skipTest("the run %s made before the change is not in tests/_out/supervisor/runs" % old)
            was = self.read("proposals", old)
            self.assertEqual(len(self.read("proposals", fresh)) - len(was), 1, fresh)
            key = lambda rows: sorted((r["action"], r["target"], r["reason"]) for r in rows if r["action"] != START)
            self.assertEqual(key(self.read("proposals", fresh)), key(was), fresh)

    # 04 the confirmation is a recorded decision and nothing else

    def test_07_the_confirmation_records_one_decision_and_changes_nothing_else(self):
        for base in ("A", "C"):
            run = self.copy(base)
            case = CASE[base]
            reads = [("scope", {"trigger": SAMPLE[base]}), ("cases", {}), ("cold-pallets", {}), ("notice", {}),
                     ("agent-runs", {}), ("customers", {})]
            before = {name: self.raw(name, run, **p) for name, p in reads}
            for name, answer in before.items():
                self.assertEqual(answer[0], 200, (name, answer[1][:200]))
            others = [p for p in self.read("proposals", run) if p["action"] != START]
            self.assertEqual(self.read("decisions", run), [])
            jobs_before = json.loads(call(PORT, "GET", "/api/agent-jobs?run=" + run)[1])
            self.assertEqual((jobs_before.get("busy"), jobs_before.get("job")), (False, None))
            ledger_before = self.fingerprint(run)
            with closing(sqlite3.connect("file:%s?mode=ro" % self.ledger(run).as_posix(), uri=True)) as conn:
                cursor = conn.execute("SELECT value FROM meta WHERE key='cursor'").fetchone()[0]
            status, body = self.confirm(run, case, "confirm-1", proposal_id=self.starts(run)[0]["proposal_id"])
            self.assertEqual(status, 200, body)
            self.assertIs(body["data"]["duplicate"], False)
            decision = body["data"]["decision"]
            self.assertEqual((decision["action"], decision["target"], decision["name"], decision["role"],
                              decision["decided_at"], decision["request_id"]),
                             (START, case, PERSON["name"], PERSON["role"], AT, "confirm-1"))
            after = {name: self.raw(name, run, **p) for name, p in reads}
            for name in before:
                self.assertEqual(after[name], before[name], "%s changed on %s" % (name, base))
            decisions = self.read("decisions", run)
            self.assertEqual(len(decisions), 1)
            self.assertEqual((decisions[0]["action"], decisions[0]["name"], decisions[0]["role"],
                              decisions[0]["decided_at"]), (START, PERSON["name"], PERSON["role"], AT))
            self.assertEqual(self.read("decisions", run, BEFORE), [])
            self.assertEqual(self.fingerprint(run), ledger_before, "a table other than the decisions changed")
            with closing(sqlite3.connect("file:%s?mode=ro" % self.ledger(run).as_posix(), uri=True)) as conn:
                self.assertEqual(conn.execute("SELECT value FROM meta WHERE key='cursor'").fetchone()[0], cursor)
            jobs = json.loads(call(PORT, "GET", "/api/agent-jobs?run=" + run)[1])
            self.assertEqual((jobs.get("busy"), jobs.get("job")), (False, None), "a decision starts no agent")
            self.assertEqual(self.read("agent-runs", run), [])
            # The proposal is hidden; the others stay. Also after an advance and after a restart.
            self.assertEqual(self.starts(run), [])
            self.assertEqual([p for p in self.read("proposals", run)], others)
            self.advance(run, HOUR)
            self.assertEqual(self.starts(run, HOUR), [])
            self.assertEqual(self.starts(run, AT), [])
            self.assertEqual([p for p in self.read("proposals", run, HOUR) if p["action"] == START], [])
            self.restart()
            self.assertEqual(self.starts(run, HOUR), [])
            self.assertEqual(self.starts(run, AT), [])
            self.assertEqual(len(self.read("decisions", run, HOUR)), 1)

    def test_08_a_second_confirmation_is_refused_naming_who_confirmed_and_the_same_request_records_once(self):
        run = self.copy("A")
        case = CASE["A"]
        status, first = self.confirm(run, case, "confirm-1")
        self.assertEqual(status, 200, first)
        # The same request again: the first answer, one decision.
        status, again = self.confirm(run, case, "confirm-1")
        self.assertEqual(status, 200, again)
        self.assertIs(again["data"]["duplicate"], True)
        self.assertEqual(again["data"]["decision"], first["data"]["decision"])
        self.assertEqual(len(self.read("decisions", run)), 1)
        # Another person, another request: refused, plain, naming the first.
        status, other = self.confirm(run, case, "confirm-2", name="Sam Other", role="Plant manager")
        self.assertEqual(status, 409, other)
        self.plain(other)
        self.assertIn(PERSON["name"], other["error"])
        # The first request id with another body is a different decision.
        status, clash = self.confirm(run, case, "confirm-1", name="Sam Other")
        self.assertEqual(status, 409, clash)
        self.plain(clash)
        decisions = self.read("decisions", run)
        self.assertEqual([(d["request_id"], d["name"], d["role"]) for d in decisions],
                         [("confirm-1", PERSON["name"], PERSON["role"])])

    def test_09_a_confirmation_that_is_not_right_is_refused_and_records_nothing(self):
        run = self.copy("A")
        case = CASE["A"]
        lot = next(p["target"] for p in self.read("proposals", run) if p["action"] == "block")
        proposals = self.read("proposals", run)
        cases = [
            ("earlier clock", dict(at=BEFORE), (400, 409)),
            ("later clock", dict(at=LATER), (409,)),
            ("unknown case", dict(target="CASE/S-99-9999"), (400, 409)),
            ("a lot as the target", dict(target=lot), (400, 409)),
            ("a sample as the target", dict(target="S-26-1159"), (400, 409)),
            ("no name", dict(name=None), (400,)),
            ("no role", dict(role=None), (400,)),
            ("a blank name", dict(name="  "), (400,)),
            ("a blank role", dict(role=""), (400,)),
            ("no request id", dict(request_id=None), (400,)),
            ("a bad request id", dict(request="a b/../c"), (400,)),
            ("a too long name", dict(name="N" * 500), (400,)),
            ("a control character in the name", dict(name="Alex\x07"), (400,)),
            ("a name that is not text", dict(name=["Alex"]), (400,)),
            ("an extra field", dict(extra_field="x"), (400,)),
            ("a proposal of another kind", dict(proposal_id=proposals[0]["proposal_id"]), (400, 409)),
            ("the story's database", dict(db="twin"), (400,)),
        ]
        for label, spec, allowed in cases:
            spec = dict(spec)
            status, body = self.confirm(run, spec.pop("target", case), spec.pop("request", "confirm-x"),
                                        spec.pop("at", AT), **spec)
            self.assertIn(status, allowed, (label, body))
            self.plain(body)
        self.assertEqual(self.read("decisions", run), [], "a refusal recorded something")
        self.assertEqual(self.read("proposals", run), proposals)
        # A confirmation sent for another kind of action word is not this action.
        status, body = self.post_to("actions", {"run": run, "as_of": AT, "request_id": "x1", "action": "start_investigation",
                                                "target": case, **PERSON})
        self.assertIn(status, (400, 409))
        self.assertEqual(self.read("decisions", run), [])
        # And it is still possible after all those refusals.
        status, body = self.confirm(run, case, "confirm-ok")
        self.assertEqual(status, 200, body)
        self.assertEqual(len(self.read("decisions", run)), 1)

    # 05 the read `procedure` for a run

    def test_10_the_state_of_a_case_before_and_after_the_confirmation_on_alarm_a(self):
        run = self.copy("A")
        case = CASE["A"]
        c = self.read("procedure", run)["cases"][0]
        self.assertEqual((c["case_id"], c["opened_at"], c["opened_by"], c["left_dairy"]), (case, AT, "report", True))
        self.assertEqual([s["id"] for s in c["steps"]], ["4.1", "4.2", "4.3", "4.4a", "4.4b", "4.4c", "4.5", "4.6",
                                                         "4.7", "4.8", "4.9"])
        self.assertEqual({s["id"]: s["state"] for s in c["steps"]}["4.3"], "waits_for_you")
        n = c["next"]
        self.assertEqual(n["due"], [], "nothing of the investigation is due before the confirmation")
        self.assertEqual([w["step"] for w in n["waits"]], ["4.3"])
        self.assertIs(n["done"], False)
        self.assertTrue(n["reason"].strip())
        self.assertNotRegex(n["reason"], LEAKS)
        self.confirm(run, case)
        c = self.read("procedure", run)["cases"][0]
        n = c["next"]
        self.assertEqual({s["id"]: s["state"] for s in c["steps"]}["4.3"], "done")
        self.assertEqual(n["due"][0]["step"], "4.4a", "the first step due is the first notice")
        self.assertEqual((n["due"][0]["agent"], n["due"][0]["purpose"]), ("regulatory-notification", "first_notice"))
        self.assertEqual([w["step"] for w in n["waits"]], ["4.6"], "the signature waits")
        self.assertEqual(n["waits"][0]["kind"], "sign_scope")
        self.assertEqual(n["waits"][0]["roles"], ["qa_manager"])
        # A hand-made record of Lot Scoping turns that step to done; the one after it is due.
        record = {"run": run, "as_of": AT, "agent_run": lot_scoping_record(run, case)}
        status, body = self.post_to("agent-runs", record)
        self.assertEqual(status, 200, body)
        c = self.read("procedure", run)["cases"][0]
        states = {s["id"]: s["state"] for s in c["steps"]}
        self.assertEqual(states["4.4b"], "done")
        due = [d["step"] for d in c["next"]["due"]]
        self.assertNotIn("4.4b", due)
        self.assertIn("4.4c", due, "the step after Lot Scoping is due")
        self.assertEqual(self.read("procedure", run, BEFORE)["cases"], [])
        self.assertEqual(self.read("procedure", run, AT)["cases"][0]["next"], c["next"])

    def test_11_on_alarm_c_the_same_steps_follow_the_confirmation(self):
        run = self.copy("C")
        case = CASE["C"]
        self.assertEqual(self.read("procedure", run)["cases"][0]["next"]["due"], [])
        self.confirm(run, case)
        c = self.read("procedure", run)["cases"][0]
        self.assertEqual({s["id"]: s["state"] for s in c["steps"]}["4.3"], "done")
        due = [d["step"] for d in c["next"]["due"]]
        self.assertIn("4.4b", due)
        self.assertIn("4.4c", due)
        self.assertEqual([w["step"] for w in c["next"]["waits"]], ["4.6"])
        if c["left_dairy"]:
            self.assertEqual(due[0], "4.4a")
        else:
            self.assertNotIn("4.4a", due)

    def test_12_the_read_obeys_the_as_of_rule_and_replays_after_a_restart(self):
        run = self.copy("A")
        self.confirm(run, CASE["A"])
        first = self.raw("procedure", run)
        self.assertEqual(first, self.raw("procedure", run))
        early = self.raw("procedure", run, BEFORE)
        self.assertEqual(json.loads(early[1])["data"]["cases"], [])
        self.advance(run, HOUR)
        self.assertEqual(json.loads(self.raw("procedure", run)[1])["data"], json.loads(first[1])["data"])
        self.assertEqual(json.loads(self.raw("procedure", run, BEFORE)[1])["data"], json.loads(early[1])["data"])
        at_hour = self.raw("procedure", run, HOUR)
        self.restart()
        self.assertEqual(self.raw("procedure", run, HOUR), at_hour)
        self.assertEqual(json.loads(self.raw("procedure", run)[1])["data"], json.loads(first[1])["data"])
        self.assertEqual(json.loads(self.raw("procedure", run, BEFORE)[1])["data"], json.loads(early[1])["data"])

    # 06 the mail path

    def test_13_a_case_opened_by_a_confirmed_mail_gets_its_pin_and_its_proposal(self):
        run = self.copy("M")
        c = self.read("procedure", run)["cases"][0]
        self.assertEqual((c["case_id"], c["opened_by"]), (CASE["M"], "mail"))
        self.assertIsNotNone(c["pin"])
        self.assertEqual(len(self.pins(run)), 1)
        row = self.starts(run)
        self.assertEqual([(r["target"], r["reason"]) for r in row], [(CASE["M"], REASON)])
        decisions = self.read("decisions", run)
        self.assertEqual([d["action"] for d in decisions], ["confirm_match"])
        self.assertEqual(self.read("proposals", run, BEFORE), [])
        # The confirmation of the match is not the start of the investigation: it still waits for a person.
        self.assertEqual(c["next"]["due"], [])
        self.assertEqual([w["step"] for w in c["next"]["waits"]], ["4.3"])
        status, body = self.confirm(run, CASE["M"])
        self.assertEqual(status, 200, body)
        self.assertEqual(self.starts(run), [])
        n = self.read("procedure", run)["cases"][0]["next"]
        self.assertTrue(n["due"], "after the start, steps are due")

    # 07 the door

    def test_14_procedure_is_not_a_tool_of_the_agents_door_and_not_an_input_of_the_server(self):
        import twin_mcp
        import twin_server
        names = set(twin_mcp.TOOLS)
        self.assertIn("twin_procedure", names)
        self.assertEqual({n for n in names if "procedure" in n or "playbook" in n or "supervisor" in n or "pin" in n.split("_")},
                         {"twin_procedure"})
        self.assertEqual({n for n in names if n.startswith("twin_proc")}, {"twin_procedure"})
        self.assertFalse({n for n in names if "state" in n and "procedure" in n})
        for key in twin_server.INPUTS:
            self.assertNotIn("procedure", key, key)
            self.assertNotIn("playbook", key)
            self.assertNotIn("pin", key.split("-"))
        self.assertNotIn("procedure", twin_server.INPUTS)
        self.assertTrue(set(twin_mcp.TOOLS) >= {"twin_" + k.replace("-", "_") for k in twin_server.INPUTS})

    # 08 an old ledger

    def test_15_a_run_made_before_the_change_answers_every_read_and_gets_no_proposal(self):
        if not (RUNS / "oldC").is_dir():
            self.skipTest("no run made before the change (tests/_out/supervisor/runs/w0-C) to copy")
        run = self.copy("oldC")
        case = self.read("cases", run)["cases"][0]["case_id"]
        reads = [("proposals", {}), ("decisions", {}), ("cases", {}), ("samples", {}), ("customers", {}),
                 ("parties", {}), ("farms", {}), ("cold-pallets", {}), ("notice", {}), ("inbox", {}),
                 ("agent-runs", {}), ("dictionary", {}), ("assumptions", {}), ("procedure", {}),
                 ("scope", {"trigger": "S-26-1164"})]
        for name, params in reads:
            for at in (AT, BEFORE):
                status, data = self.raw(name, run, at, **params)
                self.assertEqual(status, 200, (name, at, data[:300]))
        self.assertEqual(self.starts(run), [])
        self.assertEqual(self.read("proposals", run, BEFORE), [])
        self.assertEqual(len(self.read("proposals", run)), 10, "the old ledger's proposals are as they were")
        c = self.read("procedure", run)["cases"][0]
        self.assertEqual((c["pin"], c["steps"], c["next"]), (None, None, None))
        self.assertTrue(c["note"] and c["note"].strip())
        self.assertNotRegex(c["note"], LEAKS)
        # The clock moves on: still no proposal, still no pin.
        self.advance(run, HOUR)
        self.assertEqual(self.starts(run, HOUR), [])
        self.assertEqual(self.starts(run, AT), [])
        self.assertEqual(self.read("procedure", run, HOUR)["cases"][0]["pin"], None)
        # There is nothing to confirm for a case with no pinned procedure.
        status, body = self.confirm(run, case, at=HOUR)
        self.assertEqual(status, 409, body)
        self.plain(body)
        self.assertEqual(self.read("decisions", run, HOUR), [])
        # The older writes still work on it (a swab is not touched by this change).
        status, body = self.post_to("actions", {"run": run, "as_of": HOUR, "request_id": "old-1", "action": "stop",
                                                "target": "LN-3", **PERSON})
        self.assertEqual(status, 200, body)

    # 09 what the independent review of 2M found

    def test_17_twenty_confirmations_at_once_record_one(self):
        run = self.copy("A")
        case = CASE["A"]
        results = {}

        def go(n):
            results[n] = self.confirm(run, case, "par-%02d" % n, name="Person %02d" % n)
        for turn in ("first", "replayed"):
            threads = [threading.Thread(target=go, args=(n,)) for n in range(20)]
            [t.start() for t in threads]
            [t.join(120) for t in threads]
            self.assertEqual(len(results), 20)
            codes = sorted(status for status, _ in results.values())
            self.assertEqual(codes, [200] + [409] * 19, (turn, codes))
            if turn == "first":
                winner = next(n for n, (st, _) in results.items() if st == 200)
                self.assertIs(results[winner][1]["data"]["duplicate"], False)
            else:
                self.assertEqual([n for n, (st, b) in results.items() if st == 200], [winner])
                self.assertIs(results[winner][1]["data"]["duplicate"], True)
            for status, body in results.values():
                if status == 409:
                    self.plain(body)
            results.clear()
            rows = [d for d in self.read("decisions", run) if d["action"] == START]
            self.assertEqual([d["request_id"] for d in rows], ["par-%02d" % winner])
        self.assertEqual(len(self.read("decisions", run)), 1)

    def test_18_write_order_is_in_no_read_and_grows_in_the_ledger(self):
        run = self.copy("A")
        case = CASE["A"]
        self.assertEqual(self.confirm(run, case)[0], 200)
        status, body = self.post_to("agent-runs", {"run": run, "as_of": AT, "agent_run": lot_scoping_record(run, case)})
        self.assertEqual(status, 200, body)
        status, body = self.post_to("actions", {"run": run, "as_of": AT, "request_id": "stop-1", "action": "stop",
                                                "target": "LN-3", **PERSON})
        self.assertEqual(status, 200, body)
        for endpoint in ("decisions", "agent-runs", "proposals", "cases", "procedure"):
            for at in (AT, BEFORE):
                status, data = self.raw(endpoint, run, at)
                self.assertEqual(status, 200)
                self.assertNotIn(b"write_order", data, endpoint)
                self.assertNotIn("write_order", set(keys_of(json.loads(data))), endpoint)
        with closing(sqlite3.connect("file:%s?mode=ro" % self.ledger(run).as_posix(), uri=True)) as conn:
            decisions = conn.execute("SELECT request_id,write_order FROM decisions ORDER BY rowid").fetchall()
            runs = conn.execute("SELECT agent_run_id,write_order FROM agent_runs ORDER BY rowid").fetchall()
        numbers = [n for _, n in decisions + runs]
        self.assertTrue(all(isinstance(n, int) for n in numbers), (decisions, runs))
        self.assertEqual(len(numbers), len(set(numbers)), "the numbers are not unique")
        order = dict(decisions + runs)
        self.assertLess(order["confirm-1"], order["AR-lot-scoping-%s-1" % case])
        self.assertLess(order["AR-lot-scoping-%s-1" % case], order["stop-1"])

    def test_19_basis_says_what_each_state_rests_on(self):
        run = self.copy("A")
        case = CASE["A"]

        def rows():
            c = self.read("procedure", run)["cases"][0]
            return c, c["steps"] + c["next"]["planned"]
        c, every = rows()
        self.assertTrue(every)
        for row in every:
            self.assertIn(row["basis"], BASES, row)
        self.assertEqual(self.confirm(run, case)[0], 200)
        c, every = rows()
        for row in every:
            self.assertIn(row["basis"], BASES, row)
        status, body = self.post_to("agent-runs", {"run": run, "as_of": AT, "agent_run": lot_scoping_record(run, case)})
        self.assertEqual(status, 200, body)
        c, every = rows()
        step = {s["id"]: s for s in c["steps"]}["4.4b"]
        self.assertEqual((step["state"], step["basis"]), ("done", "agent"))
        title = "Draft: First notice to the authority (Fødevarestyrelsen), case %s, no signed scope in force" % case
        self.assertIn(title.replace(case, "%s"), procs.read_doc("NT-01")["text"])       # the words of NT-01 TITLE_FIRST_NOTICE
        status, body = self.post_to("agent-runs", {"run": run, "as_of": AT, "agent_run":
                                                   agent_record(run, case, "regulatory-notification", title)})
        self.assertEqual(status, 200, body)
        c, every = rows()
        for row in every:
            self.assertIn(row["basis"], BASES, row)
        step = {s["id"]: s for s in c["steps"]}["4.4a"]
        self.assertEqual((step["state"], step["basis"]), ("done", "title"), step)

    def test_20_a_refusal_does_not_repeat_the_target_sent(self):
        run = self.copy("A")
        marker = ("QMARK7" * 40)[:200]
        self.assertEqual(len(marker), 200)
        status, body = self.confirm(run, marker)
        self.assertIn(status, (400, 409), body)
        self.plain(body)
        self.assertNotIn(marker[:12], json.dumps(body))
        # The other two 409 refusals: already confirmed, and a case with no pin.
        self.assertEqual(self.confirm(run, CASE["A"])[0], 200)
        status, body = self.confirm(run, CASE["A"], "confirm-2", name="Sam Other")
        self.assertEqual(status, 409)
        self.assertNotIn(CASE["A"], json.dumps(body))
        if (RUNS / "oldC").is_dir():
            old = self.copy("oldC")
            case = self.read("cases", old)["cases"][0]["case_id"]
            status, body = self.confirm(old, case)
            self.assertEqual(status, 409)
            self.assertNotIn(case, json.dumps(body))

    def test_21_a_fault_in_one_cases_records_does_not_break_the_read(self):
        run = self.copy("A")
        status, body = self.post_to("intake", {"run": run, "as_of": AT, "email":
                                    "Sample: S-26-1164\nResult: detected\nReport: Synthetic lab report."})
        self.assertEqual(status, 200, body)
        cases = {c["case_id"]: c for c in self.read("cases", run)["cases"]}
        self.assertEqual(set(cases), {CASE["A"], CASE["C"]})
        status, body = self.post_to("actions", {
            "run": run, "as_of": AT, "request_id": "sign-1", "action": "sign_scope", "target": CASE["A"],
            "step": "withdrawal", "scope_version": cases[CASE["A"]]["snapshot_at"], "name": "Alex Example",
            "role": "QA manager"})
        self.assertEqual(status, 200, body)
        whole = self.read("procedure", run)["cases"]
        self.assertTrue(all(c["steps"] and c["next"] for c in whole))
        with closing(sqlite3.connect(self.ledger(run))) as conn:       # a signature with no step: a fault of the records
            conn.execute("UPDATE decisions SET step=NULL WHERE request_id='sign-1'")
            conn.commit()
        status, data = self.raw("procedure", run)
        self.assertEqual(status, 200, data[:300])
        got = {c["case_id"]: c for c in json.loads(data)["data"]["cases"]}
        broken, fine = got[CASE["A"]], got[CASE["C"]]
        self.assertEqual((broken["steps"], broken["next"]), (None, None))
        self.assertIsNotNone(broken["pin"])
        self.assertEqual(broken["note"], "The steps of this case cannot be worked out from its records.")
        self.assertTrue(fine["steps"] and fine["next"] and fine["pin"])
        self.assertIsNone(fine["note"])
        self.assertNotRegex(data.decode("utf-8"), LEAKS)


class PinInForce(unittest.TestCase):
    """The pin is made from the procedure in force when the case opens, not from the one loaded at the start."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="procs-force-", dir=str(OUT)))
        cls.folder = cls.tmp / "p"
        shutil.copytree(procs.FOLDER, cls.folder)
        cls.runs = cls.tmp / "runs"
        cls.port = PORT + 1
        cls.process = start(cls.port, cls.runs, cls.folder, "force")

    @classmethod
    def tearDownClass(cls):
        stop(cls.process)
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def change(self, sentence):
        path = next(self.folder.glob("RP-01-*.md"))
        text = path.read_text(encoding="utf-8")
        at = text.index("\n## 2.")
        path.write_bytes((text[:at].rstrip("\n") + "\n\n" + sentence + "\n" + text[at:]).encode("utf-8"))
        return procs.doc_hash(path.read_text(encoding="utf-8"))

    def get(self, target):
        status, data = call(self.port, "GET", target)
        self.assertEqual(status, 200, (target, data[:300]))
        return json.loads(data)["data"]

    def pinned(self, case):
        c = next(c for c in self.get("/api/procedure?run=P&as_of=" + AT)["cases"] if c["case_id"] == case)
        return next(d for d in c["pin"]["documents"] if d["number"] == "RP-01")["hash"]

    def test_22_the_pin_holds_the_masters_in_force_when_the_case_opens(self):
        port = self.port
        first = self.change("A word added to section one by the test, after the server started.")
        self.assertEqual({r["number"]: r["hash"] for r in self.get("/api/procedure-docs")}["RP-01"], first)
        self.assertEqual(call(port, "POST", "/api/runs", {"run": "P", "as_of": AT})[0], 200)
        status, data = call(port, "POST", "/api/intake", {"run": "P", "as_of": AT, "email":
                            "Sample: S-26-1159\nResult: detected\nReport: Synthetic lab report."})
        self.assertEqual(status, 200, data[:300])
        self.assertEqual(self.pinned(CASE["A"]), first)
        second = self.change("Another word added to section one, after the first case opened.")
        self.assertNotEqual(first, second)
        self.assertEqual({r["number"]: r["hash"] for r in self.get("/api/procedure-docs")}["RP-01"], second)
        self.assertEqual(self.pinned(CASE["A"]), first, "the pin of the open case moved")
        status, data = call(port, "POST", "/api/intake", {"run": "P", "as_of": AT, "email":
                            "Sample: S-26-1164\nResult: detected\nReport: Synthetic lab report."})
        self.assertEqual(status, 200, data[:300])
        self.assertEqual(self.pinned(CASE["C"]), second, "the second case pins the newer master")
        self.assertEqual(self.pinned(CASE["A"]), first)


class PinStaysAsItWas(unittest.TestCase):
    """The pin is written once, when the case opens, and never rewritten (plan: "a replay shows the procedure that
    applied"). A server that reads a TEMPORARY copy of the folder of procedures, whose master is then changed."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="procs-pin-", dir=str(OUT)))
        cls.folder = cls.tmp / "p"
        shutil.copytree(procs.FOLDER, cls.folder)
        cls.runs = cls.tmp / "runs"
        cls.port = PORT + 1
        cls.process = start(cls.port, cls.runs, cls.folder, "pin")

    @classmethod
    def tearDownClass(cls):
        stop(cls.process)
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def get(self, target):
        status, data = call(self.port, "GET", target)
        self.assertEqual(status, 200, (target, data[:300]))
        return json.loads(data)["data"]

    def test_16_a_pin_is_not_rewritten_when_a_master_changes(self):
        port = self.port
        self.assertEqual(call(port, "POST", "/api/runs", {"run": "P", "as_of": AT})[0], 200)
        status, data = call(port, "POST", "/api/intake", {"run": "P", "as_of": AT, "email":
                            "Sample: S-26-1159\nResult: detected\nReport: Synthetic lab report."})
        self.assertEqual(status, 200, data[:300])
        ledger = self.runs / "P" / "ledger.sqlite"

        def pin_rows():
            with closing(sqlite3.connect("file:%s?mode=ro" % ledger.as_posix(), uri=True)) as conn:
                return conn.execute("SELECT * FROM procedure_pins").fetchall()
        before_rows = pin_rows()
        self.assertEqual(len(before_rows), 1)
        pinned = self.get("/api/procedure?run=P&as_of=" + AT)["cases"][0]["pin"]
        rp = next(d for d in pinned["documents"] if d["number"] == "RP-01")
        path = next(self.folder.glob("RP-01-*.md"))
        text = path.read_text(encoding="utf-8")
        self.assertEqual(rp["hash"], procs.doc_hash(text))
        changed = text.rstrip("\n") + "\n\nA sentence added by the test after the case opened.\n"
        path.write_bytes(changed.encode("utf-8"))
        self.assertEqual({r["number"]: r["hash"] for r in self.get("/api/procedure-docs")}["RP-01"],
                         procs.doc_hash(changed))
        # The clock moves; the case is read again; the server restarts and reads the changed master.
        self.assertEqual(call(port, "POST", "/api/advance", {"run": "P", "as_of": HOUR})[0], 200)
        self.assertEqual(pin_rows(), before_rows)
        self.assertEqual(self.get("/api/procedure?run=P&as_of=" + AT)["cases"][0]["pin"], pinned)
        stop(self.process)
        type(self).process = start(port, self.runs, self.folder, "pin")
        self.assertEqual(pin_rows(), before_rows)
        self.assertEqual(self.get("/api/procedure?run=P&as_of=" + AT)["cases"][0]["pin"], pinned)
        self.assertEqual(self.get("/api/procedure?run=P&as_of=" + HOUR)["cases"][0]["pin"], pinned)
        now = self.get("/api/procedure")
        current = next(d for d in now["documents"] if d["number"] == "RP-01")
        self.assertEqual(current["hash"], procs.doc_hash(changed), "the definition now holds the changed master")
        self.assertNotEqual(current["hash"], rp["hash"])
        self.assertEqual(len(pin_rows()), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
