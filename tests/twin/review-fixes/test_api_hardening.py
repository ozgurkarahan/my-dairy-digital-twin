"""Security review fixes of the twin's local API and the agents' MCP door.

One focused test per defect, synthetic data only. Runs use a temporary runs
folder under tests/_out/hardening; the HTTP server runs in this process on a free port
(port 0) and is shut down at the end. The built history and the two fixtures
are never written: their SHA-256 is checked before and after.

Run from the repository root:
    python -B tests/run_all.py hardening
"""


# --- stage 2b runner helpers (injected at load time) ---
import sqlite3 as _sq2b, shutil as _sh2b
from pathlib import Path as _P2b
def _state2b(path):
    p = _P2b(path)
    return p.with_name(p.stem + "-plant-state.sqlite")
def _cws(path, *args, **kwargs):
    """A raw connection that, like before stage 2b, also sees the plant's queue and clock (now in their own file)."""
    conn = _sq2b.connect(path, *args, **kwargs)
    if not kwargs.get("uri") and isinstance(path, (str, _P2b)) and str(path).endswith(".sqlite") \
            and _state2b(path).is_file():
        conn.execute("ATTACH DATABASE ? AS plant", (str(_state2b(path)),))
    return conn
def _copy_with_state(src, dst, *args, **kwargs):
    """Copy an engine file together with its plant state, as a run copy does."""
    out = _sh2b.copyfile(src, dst, *args, **kwargs)
    if str(src).endswith(".sqlite") and _state2b(src).is_file():
        _sh2b.copyfile(_state2b(src), _state2b(dst))
    return out
def _all_tables2b(conn):
    names = [r[0] for r in conn.execute("SELECT name FROM main.sqlite_master WHERE type='table' ORDER BY name")]
    if any(r[1] == "plant" for r in conn.execute("PRAGMA database_list")):
        names += [r[0] for r in conn.execute("SELECT name FROM plant.sqlite_master WHERE type='table' ORDER BY name")]
    return [(n,) for n in names]
def _checks_findings_2b(q, line):
    """query_records._checks_findings without the two constraints that encoded the old fixed dates: findings
    taken before 2026-10-11 and on both halls. Every other condition is kept."""
    import json as _js
    f = q.lims_findings(None, "2026-07-27", "2026-10-24", "2026-11-03T15:00")
    ok = len(f) >= 3
    for x in f:
        rc = [c for c in x["cleans_after"] if (c["clean"] or {}).get("value") == "re_clean"]
        fu = x["follow_up_swabs_after"]
        ok = ok and x["zone"] == 3 and x["l_monocytogenes"] == "not_detected" and x["listeria_spp"] == "detected" \
            and len(rc) >= 1 and rc[0]["t_start"] > x["t_first_report"] and x["report_id"] in ((rc[0]["clean"] or {}).get("detail") or {}).get("reason", "") \
            and len(fu) >= 1 and fu[0]["t_taken"] > rc[0]["t_end"] and fu[0]["latest_result"] and fu[0]["latest_result"]["value"] == "not_detected" \
            and fu[0]["latest_result"]["detail"]["listeria_spp"] == "not_detected"
        ok = ok and x["version"] == 2 and x["stage"] == "confirmed" and x["species"] == "Listeria innocua" and x["t_recorded"] > x["t_first_report"]
        early = q.lims_findings(x["equipment"], x["t_taken"][:10], x["t_taken"][:10], q._add_min(x["t_first_report"], -1))
        mid = q.lims_findings(x["equipment"], x["t_taken"][:10], x["t_taken"][:10], x["t_first_report"])
        ok = ok and early == [] and len(mid) == 1 and mid[0]["stage"] == "presumptive" and mid[0]["species"] is None
    line("8  lims.findings (stage 2b, seeded): %d routine drain findings, each re-cleaned and re-swabbed negative" % len(f),
         ok, _js.dumps([(x["sample_id"], x["equipment"], x["site"], x["t_taken"]) for x in f]))
# --- end of injected helpers ---
import asyncio
from contextlib import closing
import gc
import hashlib
import http.client
import json
import logging
import os
from pathlib import Path
import shutil
import socket
import sqlite3
import sys
import threading
import time
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support
OUT = _support.out("hardening")   # everything this suite writes (runs, evidence)
import twin_server as api
import twin_state
import twin_run
import twin_mcp as mcp
import twin_rules as rules

AT = "2026-11-03T15:00"
LATER = "2026-11-03T15:01"
FROZEN = {name: api.DATABASES[name] for name in ("twin", "A", "C")}
TWIN_SHA = "558907836bef86143b80d4f0d78664f4afc2e3dbdc8115bd8a611605442895e7"
RUNS = OUT / "hardening-test-runs"
EVIDENCE = {}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def tool(name, **arguments):
    result = asyncio.run(mcp.call_tool(name, arguments))
    return result.isError, result.structuredContent, result.content[0].text


def big(power):
    """A generated text of 9 * 10**power characters, built by SQLite itself."""
    expr = "'aaaaaaaaa'"
    for _ in range(power):
        expr = "replace(%s,'a','aaaaaaaaaa')" % expr
    return expr


class Hardening(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = {name: sha(path) for name, path in FROZEN.items()}
        assert cls.before["twin"] == TWIN_SHA, cls.before["twin"]
        cls.original_runs = twin_state.RUNS
        if RUNS.exists():
            shutil.rmtree(RUNS)
        twin_state.RUNS = RUNS
        started = time.monotonic()
        api._create_run("base", AT)
        EVIDENCE["base_run_seconds"] = round(time.monotonic() - started, 1)
        cls.http = api.make_server(0)
        cls.port = cls.http.server_port
        cls.thread = threading.Thread(target=cls.http.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.thread.join(timeout=30)
        cls.http.server_close()
        api.records.use_db(api.DATABASES["twin"])
        gc.collect()
        shutil.rmtree(RUNS, ignore_errors=True)
        twin_state.RUNS = cls.original_runs
        after = {name: sha(path) for name, path in FROZEN.items()}
        EVIDENCE["frozen_sha256"] = after
        (OUT / "hardening-evidence.json").write_text(json.dumps(EVIDENCE, indent=2) + "\n")
        assert after == cls.before, (cls.before, after)
        print("FROZEN UNCHANGED", after["twin"], flush=True)

    def copy(self, name):
        if (RUNS / name).exists():
            shutil.rmtree(RUNS / name)
        shutil.copytree(RUNS / "base", RUNS / name)
        return name

    def request(self, method, url, body=None, headers=None, host=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        try:
            headers = dict(headers or {})
            if host is not None:
                headers["Host"] = host
            if body is not None and not isinstance(body, bytes):
                body = json.dumps(body).encode()
                headers.setdefault("Content-Type", "application/json")
            conn.request(method, url, body=body, headers=headers)
            response = conn.getresponse()
            raw = response.read()
            return response.status, raw
        finally:
            conn.close()

    # 1. Door (b): memory exhaustion and the row-limit bypass.

    def test_1a_large_values_many_columns_are_bounded(self):
        base = {"db": "twin", "as_of": AT, "limit": 10}
        # The demonstrated shape: many columns of large generated strings.
        # (a1) 100 columns of 900 KB each: refused before any value is built.
        err, payload, _ = tool("twin_select", **base, sql="SELECT " + ",".join(
            "%s AS c%d" % (big(5), i) for i in range(100)) + " FROM trk_lots")
        self.assertTrue(err)
        self.assertIn("Too many result columns", payload["error"])
        # (a2) Few columns of 900 KB: SQLite refuses a value above 100000 bytes.
        err, payload, _ = tool("twin_select", **base, sql="SELECT %s AS c FROM trk_lots" % big(5))
        self.assertTrue(err)
        self.assertIn("too long", payload["error"])
        # (a3) 50 columns of 90 KB with limit=10: answered, but every value is
        # cut to 4 KB with a marker and the whole answer is cut at 256 KB.
        sql = "SELECT " + ",".join("%s AS c%d" % (big(4), i) for i in range(50)) + " FROM trk_lots"
        err, payload, text = tool("twin_select", **base, sql=sql)
        self.assertFalse(err, payload)
        data = payload["data"]
        self.assertEqual(len(data["columns"]), 50)
        self.assertLessEqual(len(text), mcp.ANSWER_BYTES + 4096)
        self.assertGreater(data["values_cut"], 0)
        self.assertIn("Answer cut at 262144 bytes", data["answer_cut"])
        self.assertTrue(data["truncated"])
        cell = data["rows"][0][0]
        self.assertTrue(cell.endswith("[value cut: 4096 of 90000 bytes shown]"), cell[-60:])
        # 51 columns of a tiny value are refused; 50 are accepted.
        self.assertTrue(tool("twin_select", **base, sql="SELECT " + ",".join(["1"] * 51))[0])
        self.assertFalse(tool("twin_select", **base, sql="SELECT " + ",".join(["1"] * 50))[0])
        EVIDENCE["door_b_large"] = {"answer_bytes": len(text), "rows": len(data["rows"]),
                                    "values_cut": data["values_cut"], "answer_cut": data["answer_cut"]}
        print("PASS door (b) large answer bounded:", len(text), "bytes (was 97 MB)", flush=True)

    def test_1b_limit_bypass_comments_markers_semicolons_refused(self):
        base = {"db": "twin", "as_of": AT, "limit": 10}
        attack = "SELECT row_id FROM trk_events) LIMIT -1 OFFSET ?*0 --"
        err, payload, _ = tool("twin_select", **base, sql=attack)
        self.assertTrue(err)
        self.assertEqual(payload["mark"], "not checked")
        refusals = {"attack": payload["error"]}
        for sql, text in (
                ("SELECT row_id FROM trk_events -- tail", "Comments"),
                ("SELECT row_id /* x */ FROM trk_events", "Comments"),
                ("SELECT row_id FROM trk_events WHERE row_id > ?", "Parameter markers"),
                ("SELECT row_id FROM trk_events WHERE row_id > :n", "Parameter markers"),
                ("SELECT row_id FROM trk_events WHERE row_id > @n", "Parameter markers"),
                ("SELECT row_id FROM trk_events WHERE row_id > $n", "Parameter markers"),
                ("SELECT row_id FROM trk_events WHERE row_id > ?1", "Parameter markers"),
                ("SELECT row_id FROM trk_events;", "Semicolons"),
                ("SELECT 1; SELECT 2", "Semicolons"),
                ("SELECT 'open", "not closed"),
                ("-- c\nSELECT 1", "SELECT only"),
                ("SELECT * FROM trk_lots; DELETE FROM trk_lots", "Semicolons")):
            err, payload, _ = tool("twin_select", **base, sql=sql)
            self.assertTrue(err, sql)
            self.assertIn(text, payload["error"], sql)
            refusals[sql] = payload["error"]
        # The same characters inside quoted text are data, not syntax.
        err, payload, _ = tool("twin_select", **base, sql="SELECT '--;?:@$/*' AS \"a;b\"")
        self.assertFalse(err, payload)
        self.assertEqual(payload["data"]["rows"], [["--;?:@$/*"]])
        # Without a wrapper the row bound still holds: LIMIT -1 returns 10 rows.
        err, payload, _ = tool("twin_select", **base, sql="SELECT row_id FROM trk_events LIMIT -1")
        self.assertFalse(err, payload)
        self.assertEqual(len(payload["data"]["rows"]), 10)
        self.assertTrue(payload["data"]["truncated"])
        EVIDENCE["door_b_refusals"] = refusals
        print("PASS door (b) limit bypass refused:", refusals["attack"], flush=True)

    def test_1c_wall_clock_and_instruction_budget(self):
        base = {"db": "twin", "as_of": AT}
        heavy = "SELECT count(*) FROM trk_links a CROSS JOIN trk_links b CROSS JOIN trk_links c"
        err, payload, _ = tool("twin_select", **base, sql=heavy)
        self.assertTrue(err)
        self.assertIn("instruction budget", payload["error"])
        # The instruction budget alone would allow this query to run long; the
        # one-second clock stops it.
        with patch.object(mcp, "INSTRUCTION_STEPS", 10 ** 9), patch.object(mcp, "SECONDS", 1):
            started = time.monotonic()
            err, payload, _ = tool("twin_select", **base, sql=heavy)
            elapsed = time.monotonic() - started
        self.assertTrue(err)
        self.assertIn("1-second time limit", payload["error"])
        self.assertLess(elapsed, 8)
        EVIDENCE["door_b_clock_seconds"] = round(elapsed, 2)
        print("PASS door (b) wall clock stops a long query after", round(elapsed, 2), "s", flush=True)

    # 2. Reads past a run's cursor.

    def test_2_reads_past_cursor_refused_and_cursor_in_answers(self):
        run = self.copy("cursor")
        answer = api.answer("alarms", {"run": run, "as_of": AT})
        self.assertEqual(answer["cursor"], AT)
        self.assertEqual(api.answer("alarms", {"run": run, "as_of": "2026-11-03T14:00"})["cursor"], AT)
        with self.assertRaisesRegex(api.APIError, "only been generated up to 2026-11-03T15:00") as caught:
            api.answer("plant", {"run": run, "as_of": LATER})
        self.assertEqual(caught.exception.status, 409)
        status, raw = self.request("GET", "/api/cases?run=cursor&as_of=" + LATER)
        self.assertEqual(status, 409, raw)
        self.assertIn("only been generated up to 2026-11-03T15:00", json.loads(raw)["error"])
        status, raw = self.request("GET", "/api/cases?run=cursor&as_of=" + AT)
        self.assertEqual((status, json.loads(raw)["cursor"]), (200, AT))
        for name, extra in (("twin_alarms", {}), ("twin_select", {"sql": "SELECT 1"}),
                            ("twin_model", {})):
            err, payload, _ = tool(name, run=run, as_of=LATER, **extra)
            self.assertTrue(err, name)
            self.assertEqual(payload["status"], 409)
            self.assertIn("only been generated up to", payload["error"])
            err, payload, _ = tool(name, run=run, as_of=AT, **extra)
            self.assertFalse(err, payload)
            self.assertEqual(payload["cursor"], AT)
        # After POST advance the same read is answered, with the new cursor.
        status, raw = self.request("POST", "/api/advance", {"run": run, "as_of": LATER})
        self.assertEqual((status, json.loads(raw)["cursor"]), (200, LATER))
        status, raw = self.request("GET", "/api/cases?run=cursor&as_of=" + LATER)
        self.assertEqual((status, json.loads(raw)["cursor"]), (200, LATER))
        print("PASS reads past the cursor refused (HTTP 409, MCP status 409); cursor in answers", flush=True)

    # 3. HTTP robustness.

    def test_3a_idle_connection_does_not_freeze_server(self):
        with patch.object(api.Handler, "timeout", 2):
            idle = socket.create_connection(("127.0.0.1", self.port))
            try:
                time.sleep(0.3)  # the server accepts the idle socket first
                started = time.monotonic()
                status, _ = self.request("GET", "/api/dictionary?as_of=" + AT)
                elapsed = time.monotonic() - started
                idle.settimeout(5)
                closed = idle.recv(1) == b""
            finally:
                idle.close()
        self.assertEqual(status, 200)
        self.assertLess(elapsed, 10)
        self.assertTrue(closed)
        EVIDENCE["idle_connection_wait_seconds"] = round(elapsed, 2)
        print("PASS idle connection timed out; next request answered after", round(elapsed, 2), "s",
              flush=True)

    def test_3b_host_header_checked(self):
        url = "/api/dictionary?as_of=" + AT
        for host in ("127.0.0.1:%d" % self.port, "localhost:%d" % self.port, "LOCALHOST:%d" % self.port):
            self.assertEqual(self.request("GET", url, host=host)[0], 200, host)
        for host in ("evil.example", "evil.example:%d" % self.port, "127.0.0.1",
                     "127.0.0.1:%d" % (self.port + 1), "localhost.evil.example:%d" % self.port, ""):
            status, raw = self.request("GET", url, host=host)
            self.assertEqual(status, 403, host)
            self.assertIn("Host must be", json.loads(raw)["error"])
        self.assertEqual(self.request("GET", "/twin.html", host="evil.example")[0], 403)
        status, _ = self.request("POST", "/api/runs", {"run": "rebound", "as_of": AT},
                                 host="evil.example:%d" % self.port)
        self.assertEqual(status, 403)
        self.assertFalse((RUNS / "rebound").exists())
        with closing(socket.create_connection(("127.0.0.1", self.port), timeout=10)) as raw_socket:
            raw_socket.sendall(b"GET /twin.html HTTP/1.0\r\n\r\n")
            self.assertTrue(raw_socket.recv(64).startswith(b"HTTP/1.0 403"))
        print("PASS Host header: only 127.0.0.1/localhost with the server's port", flush=True)

    def test_3c_unexpected_error_is_generic_json_500(self):
        secret = r"C:\Users\someone\projects\deck\_working\twin\runs\x\run.sqlite"
        with patch.object(api, "answer", side_effect=RuntimeError("boom " + secret)):
            status, raw = self.request("GET", "/api/alarms?as_of=" + AT)
        self.assertEqual(status, 500)
        body = json.loads(raw)
        self.assertEqual(body, {"error": "Internal server error; see the server log."})
        with patch.object(api, "write", side_effect=KeyError(secret)):
            status, raw = self.request("POST", "/api/advance", {"run": "base", "as_of": AT})
        self.assertEqual(status, 500)
        self.assertNotIn(b"Users", raw)
        self.assertEqual(self.request("GET", "/twin.html")[0], 200)
        print("PASS unexpected errors answer JSON 500 without paths", flush=True)

    def test_3d_odd_static_paths_do_not_raise(self):
        for route in ("/data/records/twin.sqlite%00", "/%00", "/twin.html%00", "/a%00b/c",
                      "/data/records/twin.sqlite%00.html", "/%01x"):
            status, _ = self.request("GET", route)
            self.assertIn(status, (400, 404), route)
        self.assertEqual(self.request("GET", "/data/records/twin.sqlite")[0], 403)
        # The real locations since the move: history and runs under data/.
        for route in ("/data/twin/twin.sqlite", "/data/twin/twin-plant-state.sqlite",
                      "/data/runs/base/run.sqlite", "/data/runs/base/ledger.sqlite"):
            self.assertEqual(self.request("GET", route)[0], 403, route)
        self.assertEqual(self.request("GET", "/twin.html")[0], 200)
        print("PASS NUL and control characters in static paths answer 400", flush=True)

    # 4. Run creation.

    def test_4a_creation_is_atomic(self):
        def failing(path, ledger, as_of):
            _copy_with_state(api.DATABASES["twin"], path)
            raise RuntimeError("simulated crash during creation")

        with patch.object(twin_run, "_build_run", failing):
            with self.assertRaisesRegex(RuntimeError, "simulated"):
                api._create_run("crash", AT)
        self.assertFalse((RUNS / "crash").exists())
        self.assertFalse((RUNS / (api.TEMP_PREFIX + "crash")).exists())
        with self.assertRaises(api.APIError) as caught:
            api.answer("alarms", {"run": "crash", "as_of": AT})
        self.assertEqual(caught.exception.status, 404)
        # A hard crash (no cleanup at all) leaves only the temporary folder.
        with patch.object(twin_run, "_build_run", failing), patch.object(twin_run.shutil, "rmtree"):
            with self.assertRaises(RuntimeError):
                api._create_run("killed", AT)
        self.assertTrue((RUNS / (api.TEMP_PREFIX + "killed")).is_dir())
        self.assertFalse((RUNS / "killed").exists())
        with self.assertRaisesRegex(api.APIError, "incomplete: its creation did not finish") as caught:
            api.answer("alarms", {"run": "killed", "as_of": AT})
        self.assertEqual(caught.exception.status, 409)
        status, raw = self.request("GET", "/api/alarms?run=killed&as_of=" + AT)
        self.assertEqual(status, 409)
        self.assertNotIn(b"does not exist", raw)

        def quick(path, ledger, as_of):
            _copy_with_state(RUNS / "base" / "run.sqlite", path)
            _copy_with_state(RUNS / "base" / "ledger.sqlite", ledger)

        with patch.object(twin_run, "_build_run", quick):
            self.assertEqual(api._create_run("killed", AT), {"created": True, "cursor": AT})
        self.assertFalse((RUNS / (api.TEMP_PREFIX + "killed")).exists())
        self.assertEqual(api.answer("alarms", {"run": "killed", "as_of": AT})["cursor"], AT)
        print("PASS creation builds in a temporary folder and renames; leftovers reported", flush=True)

    def test_4b_incomplete_run_folder_reported(self):
        (RUNS / "legacy").mkdir()
        _copy_with_state(RUNS / "base" / "run.sqlite", RUNS / "legacy" / "run.sqlite")
        try:
            for call in (lambda: api.answer("alarms", {"run": "legacy", "as_of": AT}),
                         lambda: api.write("runs", {"run": "legacy", "as_of": AT}),
                         lambda: api.write("advance", {"run": "legacy", "as_of": AT})):
                with self.assertRaisesRegex(api.APIError, "Run is incomplete") as caught:
                    call()
                self.assertEqual(caught.exception.status, 409)
            _cws(RUNS / "legacy" / "ledger.sqlite").close()  # empty ledger, no cursor
            with self.assertRaisesRegex(api.APIError, "ledger has no cursor"):
                api.answer("alarms", {"run": "legacy", "as_of": AT})
            err, payload, _ = tool("twin_alarms", run="legacy", as_of=AT)
            self.assertTrue(err)
            self.assertIn("incomplete", payload["error"])
        finally:
            gc.collect()
            shutil.rmtree(RUNS / "legacy")
        print("PASS a run folder without a complete ledger is reported as incomplete", flush=True)

    def test_4c_run_count_is_capped(self):
        dummies = []
        try:
            while sum(1 for p in RUNS.iterdir() if p.is_dir()
                      and not p.name.startswith(api.TEMP_PREFIX)) < api.MAX_RUNS:
                folder = RUNS / ("dummy-%02d" % len(dummies))
                folder.mkdir()
                dummies.append(folder)
            status, raw = self.request("POST", "/api/runs", {"run": "one-too-many", "as_of": AT})
            self.assertEqual(status, 409)
            message = json.loads(raw)["error"]
            self.assertIn("Run limit reached", message)
            self.assertIn("Delete old run folders by hand", message)
            self.assertIn("data/runs", message)          # the runs folder since the move
            self.assertNotIn("_working", message)
            self.assertFalse((RUNS / "one-too-many").exists())
            # An existing run can still be reopened with its creation clock.
            self.assertEqual(api.write("runs", {"run": "base", "as_of": AT})["data"]["created"], False)
            EVIDENCE["run_cap_message"] = message
        finally:
            for folder in dummies:
                folder.rmdir()
        print("PASS run count capped at", api.MAX_RUNS, flush=True)

    # 5. MCP errors carry no file paths.

    def test_5_mcp_errors_are_short_and_path_free(self):
        secret = r"C:\Users\someone\projects\recall-agents\deck\_working\twin\runs\x\run.sqlite"
        # The real locations since the move: runs and history under data/, code under backend/.
        moved = r"C:\Users\someone\projects\recall-agents\data\runs\x\run.sqlite"
        cases = (OSError(2, "No such file or directory", secret),
                 sqlite3.OperationalError("unable to open database file: " + secret),
                 RuntimeError("unexpected " + secret),
                 ValueError("bad value at /home/someone/deck/sim/x.py"),
                 OSError(2, "No such file or directory", moved),
                 sqlite3.OperationalError("unable to open database file: data/twin/twin.sqlite"),
                 ValueError("bad value at /home/someone/backend/twin/twin_server.py"))
        messages = []
        for exc in cases:
            with patch.object(api, "answer", side_effect=exc):
                err, payload, text = tool("twin_alarms", as_of=AT)
            self.assertTrue(err)
            messages.append(payload["error"])
            for token in ("Users", "C:\\", "/home/", "recall-agents", "_working",
                          "data\\runs", "data/runs", "data/twin", "backend", ".sqlite"):
                self.assertNotIn(token, text)
            self.assertLessEqual(len(payload["error"]), 300)
        err, payload, _ = tool("twin_select", db="twin", as_of=AT, sql="SELECT " + "x" * 15990)
        self.assertTrue(err)
        self.assertLessEqual(len(payload["error"]), 300)
        err, payload, _ = tool("twin_alarms", run="missing", as_of=AT)
        self.assertEqual((payload["status"], payload["error"]),
                         (404, "Run does not exist. Create it explicitly first."))
        EVIDENCE["mcp_error_messages"] = messages
        print("PASS MCP errors are short and path-free:", messages, flush=True)

    # 6. Release rule: waiting samples block only within the lot's cleaning cycle.

    def test_6_release_blocked_only_within_cleaning_cycle(self):
        run = self.copy("release")
        path = api._run_paths(run)[0]
        inside, outside = "L263043A", "L263013B"   # both ran on SL-3 / LN-3
        api.records.use_db(path)
        try:
            layout = rules.plant_layout(AT)
            runs = rules._runs(AT, layout)
            cleans = [c["t_end"] for c in rules._verified_cleans("SL-3", AT)]
            pending = {s["sample_id"]: s for s in api._awaiting_result(AT)}
        finally:
            api.records.use_db(api.DATABASES["twin"])
        swab = pending["S-26-1159"]
        self.assertEqual((swab["equipment"], swab["t_taken"]), ("SL-3", "2026-11-01T10:30"))
        for lot in (inside, outside):
            self.assertIn("SL-3", runs[lot]["equipment"])  # the old rule blocked both
        # Inside: last verified clean before the run, no verified clean after it yet.
        last_before = max(c for c in cleans if c < runs[inside]["start"])
        self.assertFalse([c for c in cleans if c > runs[inside]["end"]])
        self.assertLess(last_before, swab["t_taken"])
        # Outside: the next verified clean after the run ends before the swab.
        next_after = min(c for c in cleans if c > runs[outside]["end"])
        self.assertLess(next_after, swab["t_taken"])
        EVIDENCE["release_rule"] = {
            "sample": "S-26-1159 on SL-3 taken " + swab["t_taken"],
            inside: {"run": [runs[inside]["start"], runs[inside]["end"]],
                     "cycle": [last_before, None]},
            outside: {"run": [runs[outside]["start"], runs[outside]["end"]],
                      "next_verified_clean": next_after}}

        def decide(action, target, request):
            return api.write("actions", {"run": run, "as_of": AT, "request_id": request,
                                         "action": action, "target": target,
                                         "name": "Alex Example", "role": "QA director"})["data"]

        # A new, unrelated follow-up swab on the same slicer, taken now.
        swab_id = decide("swab", "SL-3", "new-swab")["decision"]["source_record_id"]
        self.assertIn(swab_id, {s["sample_id"] for s in api.answer(
            "samples", {"run": run, "as_of": AT})["data"]})
        # After the next verified clean: neither waiting sample blocks the old lot.
        released = decide("release", outside, "release-outside")["decision"]
        self.assertEqual((released["action"], released["target"]), ("release", outside))
        # Inside the cycle: the waiting blade swab blocks release and lift.
        with self.assertRaisesRegex(api.APIError, "pending.*S-26-1159") as caught:
            decide("release", inside, "release-inside")
        self.assertEqual(caught.exception.status, 409)
        self.assertIn(swab_id, str(caught.exception))  # open cycle: the new swab is inside too
        decide("block", inside, "block-inside")
        with self.assertRaisesRegex(api.APIError, "pending.*S-26-1159"):
            decide("lift-hold", inside, "lift-inside")
        # A sample on the lot itself blocks whatever its time.
        own = next(s for s in pending.values() if s["lot_id"] == "L263071A" and not s["equipment"])
        with self.assertRaisesRegex(api.APIError, own["sample_id"]):
            decide("release", "L263071A", "release-own")
        EVIDENCE["release_rule"]["refusal"] = str(caught.exception)
        print("PASS release: blocked inside the cleaning cycle, allowed after the next verified clean",
              flush=True)


    # 7. Wave 5b (#64): the door token. It protects the truth of the mark "through Teams" and nothing else.

    def test_7_door_token(self):
        run = self.copy("door")
        token = "synthetic-door-token-" + "k" * 24
        page = "http://127.0.0.1:%d"
        said = []

        class Keep(logging.Handler):
            def emit(self, record):
                said.append(record.getMessage())

        keep = Keep(level=logging.DEBUG)
        twin_log = logging.getLogger("twin")
        level = twin_log.level
        twin_log.addHandler(keep)
        twin_log.setLevel(logging.DEBUG)

        def post(port, path, body, headers=None, pairs=()):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
            try:
                raw = json.dumps(body).encode()
                conn.putrequest("POST", path)
                for key, value in [("Content-Type", "application/json"), ("Content-Length", str(len(raw))),
                                   *(headers or {}).items(), *pairs]:
                    conn.putheader(key, value)
                conn.endheaders(raw)
                response = conn.getresponse()
                text = response.read()
                self.assertNotIn(token[-24:].encode(), text)          # never in an answer
                return response.status, json.loads(text)
            finally:
                conn.close()

        def decision(request, **mark):
            return {"run": run, "as_of": AT, "request_id": request, "action": "swab", "target": "SL-3",
                    "name": "Alex Example", "role": "QA director", **mark}

        teams = {"channel": "teams", "signed_in_as": "alex.example@dairy.example"}
        bearer = {"Authorization": "Bearer " + token}
        try:
            # No token set: no door. A channel other than the page, a token, a start without the page: refused.
            self.assertIsNone(self.http.door_token)
            self.assertEqual(post(self.port, "/api/actions", decision("t-1", **teams)),
                             (403, {"error": api.DOOR_NEEDED}))
            self.assertEqual(post(self.port, "/api/actions", decision("t-1", **teams), bearer),
                             (403, {"error": api.DOOR_NONE}))
            self.assertEqual(post(self.port, "/api/agent-jobs", {}, bearer), (403, {"error": api.DOOR_NONE}))
            self.assertEqual(post(self.port, "/api/agent-jobs", {}),
                             (403, {"error": "Starting an agent needs the page's own Origin."}))
            # A token shorter than DOOR_TOKEN_MIN is not taken: no door either.
            with patch.dict(os.environ, {api.DOOR_TOKEN_ENV: "k" * (api.DOOR_TOKEN_MIN - 1)}):
                short = api.make_server(0)
            short.server_close()
            self.assertIsNone(short.door_token)
            # A token: read once and taken out of the environment (no agent process inherits it).
            with patch.dict(os.environ, {api.DOOR_TOKEN_ENV: token}):
                server = api.make_server(0)
                self.assertNotIn(api.DOOR_TOKEN_ENV, os.environ)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            port = server.server_port
            try:
                # A wrong token, another scheme or two headers: refused before anything is written.
                for headers, pairs, text in (
                        ({"Authorization": "Bearer " + token[:-1] + "x"}, (), api.DOOR_WRONG),
                        ({"Authorization": "Bearer " + token + "x"}, (), api.DOOR_WRONG),
                        ({"Authorization": "Bearer "}, (), api.DOOR_WRONG),
                        ({"Authorization": "Basic " + token}, (), api.DOOR_SHAPE),
                        ({}, (("Authorization", "Bearer " + token), ("Authorization", "Bearer " + token)),
                         api.DOOR_SHAPE)):
                    self.assertEqual(post(port, "/api/actions", decision("t-1", **teams), headers, pairs),
                                     (403, {"error": text}))
                    self.assertEqual(post(port, "/api/agent-jobs", {}, headers, pairs), (403, {"error": text}))
                self.assertEqual(post(port, "/api/actions", decision("t-1", **teams)),
                                 (403, {"error": api.DOOR_NEEDED}))
                self.assertEqual(api.answer("decisions", {"run": run, "as_of": AT})["data"], [])
                # The page writes as before, without a token: its decision reads "page".
                status, answer = post(port, "/api/actions", decision("p-1"), {"Origin": page % port})
                self.assertEqual((status, answer["data"]["decision"]["channel"]), (200, "page"))
                # The right token: the mark is kept and read back as it was sent.
                status, answer = post(port, "/api/actions", decision("t-1", **teams), bearer)
                self.assertEqual((status, answer["data"]["decision"]["channel"],
                                  answer["data"]["decision"]["signed_in_as"]),
                                 (200, "teams", "alex.example@dairy.example"))
                self.assertEqual([(d["request_id"], d["channel"], d["signed_in_as"])
                                  for d in api.answer("decisions", {"run": run, "as_of": AT})["data"]],
                                 [("p-1", "page", None), ("t-1", "teams", "alex.example@dairy.example")])
                # The token stands in for the page's origin when starting agents (the body is checked next: 400),
                # not for another site's origin, and not for a stop.
                status, answer = post(port, "/api/agent-jobs", {}, bearer)
                self.assertEqual(status, 400, answer)
                self.assertEqual(post(port, "/api/agent-jobs", {}, {**bearer, "Origin": "http://evil.example"}),
                                 (403, {"error": "Cross-origin writes are not accepted."}))
                self.assertEqual(post(port, "/api/agent-jobs/stop", {"run": run}, bearer),
                                 (403, {"error": "Stopping an agent needs the page's own Origin."}))
            finally:
                server.shutdown()
                thread.join(timeout=30)
                server.server_close()
        finally:
            twin_log.removeHandler(keep)
            twin_log.setLevel(level)
        self.assertTrue(said)
        self.assertFalse([line for line in said if token[-24:] in line])     # never in the server's log
        EVIDENCE["door_token"] = {"answers_and_log_lines_checked": len(said)}
        print("PASS door token: no token no door, wrong token refused, the mark kept as sent", flush=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
