"""Stage-6 acceptance through real MCP subprocesses; standard-library client."""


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
from contextlib import closing
import hashlib
import json
from pathlib import Path
import socket
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))      # tests/twin/stage-6 (mcp_client)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402
import mcp_client  # noqa: E402
from mcp_client import Client  # noqa: E402
import twin_server as api  # noqa: E402
import twin_state  # noqa: E402

ROOT = _support.ROOT
OUT = _support.out("mcp")          # evidence, MCP stderr logs and the temporary records
mcp_client.LOGS = OUT

AT = "2026-11-03T15:35"
EARLY = "2026-11-03T14:00"
EVIDENCE = {}


def hashes():
    paths = [*api.DATABASES.values(), *twin_state.RUNS.rglob("*.sqlite")]
    # The runs folder can be outside the repository (TWIN_TEST_OUT): then the key is the full path.
    return {str(p.relative_to(ROOT) if p.is_relative_to(ROOT) else p): {
        "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
        "mtime_ns": p.stat().st_mtime_ns} for p in paths}


class Contract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = hashes()
        cls.client = Client()
        cls.tools = {t["name"]: t for t in cls.client.request("tools/list")["tools"]}

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        after = hashes()
        EVIDENCE["database_integrity"] = {"before": cls.before, "after": after,
                                         "unchanged": cls.before == after}
        (OUT / "evidence.json").write_text(
            json.dumps(EVIDENCE, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        if cls.before != after:
            raise AssertionError("Database bytes or modification times changed.")

    def read(self, tool, **params):
        error, result = self.client.call(tool, **params)
        self.assertFalse(error, result)
        return result

    def refused(self, tool, **params):
        error, result = self.client.call(tool, **params)
        self.assertTrue(error, result)
        self.assertIn("error", result)
        if tool in {"twin_select", "twin_model"}:
            self.assertEqual(result["mark"], "not checked")
        return result

    def test_01_discovery_and_read_only_surface(self):
        expected = {"twin_" + e.replace("-", "_") for e in api.INPUTS}
        # twin_procedure: the controlled documents, not a record read (Supervisor plan, task 2N)
        self.assertEqual(set(self.tools), expected | {"twin_model", "twin_select", "twin_procedure"})
        for tool in self.tools.values():
            self.assertTrue(tool["annotations"]["readOnlyHint"])
            self.assertFalse(tool["annotations"]["destructiveHint"])
            self.assertFalse(tool["inputSchema"]["additionalProperties"])
        for tool in ("twin_intake", "twin_advance", "twin_runs"):
            self.refused(tool, as_of=AT, run="browser-a-parties-3")
        self.assertIn("tools", self.client.initialized["capabilities"])
        EVIDENCE["discovery"] = sorted(self.tools)
        print("PASS initialization; %d API reads + model + SELECT; no write tools" % len(expected), flush=True)

    def test_02_all_named_reads_and_screen_parity(self):
        screen = json.loads((_support.stage("stage-4") / "screen-fixtures.json").read_text())
        summaries = {}
        probes = 0
        for db in ("A", "C", "twin"):
            base = {"db": db, "as_of": AT}
            alarms = self.read("twin_alarms", **base)["data"]
            alarm = next((r for r in alarms if r["classification"] == "alarm"), None)
            trigger = alarm["sample_id"] if alarm else "S-26-1159"
            scope = self.read("twin_scope", **base, trigger=trigger)["data"]
            trace = self.read("twin_trace", **base, lots=",".join(scope["affected"]) or "L263051A")["data"]
            extras = {
                "scope": {"trigger": trigger}, "trace": {"lots": "L263051A,L263053A"},
                "lot-status": {"lot": "L263051A"}, "cold-store": {"lot": "L263051A"},
                "events": {"from": "2026-11-01T10:00", "to": AT, "subject": "L263051A"},
                "cleans": {"equipment": "SL-3", "from": "2026-10-28T00:00", "to": AT},
                "pallet": {"pallet": trace["pallets"][0]},
                "truck": {"truck": trace["deliveries"][0]["truck_id"]},
            }
            for endpoint in api.INPUTS:
                if endpoint in {"cases", "proposals", "decisions", "inbox"}:     # these need a run (below)
                    continue
                params = {**base, **extras.get(endpoint, {})}
                actual = self.read("twin_" + endpoint.replace("-", "_"), **params)
                self.assertEqual(actual, api.answer(endpoint, params), endpoint)
                probes += 1
            for clock in (EARLY, AT):
                for endpoint, extra in (("results", {"sample": trigger}),
                                        ("alarms", {}), ("scope", {"trigger": trigger}),
                                        ("trace", {"lots": "L263051A"})):
                    params = {**base, "as_of": clock, **extra}
                    self.assertEqual(self.read("twin_" + endpoint, **params),
                                     api.answer(endpoint, params))
                    probes += 1
            if db in screen:
                for key in ("affected", "uncertain", "suspect"):
                    self.assertEqual(scope[key], screen[db].get(key, []))
                for key in ("farms", "customers"):
                    self.assertEqual(trace[key], screen[db][key])
                self.assertEqual(scope["counts"], screen[db]["counts"])
            summaries[db] = {"counts": scope["counts"], "farms": trace["farms"],
                             "customers": trace["customers"], "pallets": len(trace["pallets"])}
        for run in ("browser-a-parties-3", "browser-c-parties-3"):
            for endpoint, extra in (("cases", {}), ("scope", {
                    "trigger": "S-26-1159" if "-a-" in run else "S-26-1164"}),
                    ("parties", {}), ("alarms", {}), ("inbox", {})):
                for clock in ("2026-11-03T14:59", "2026-11-03T15:00"):
                    params = {"run": run, "as_of": clock, **extra}
                    actual = self.read("twin_" + endpoint, **params)
                    self.assertEqual(actual, api.answer(endpoint, params))
                    probes += 1
        # The day counts of moves, lab and plant are text, as in the API's query string.
        base = {"db": "twin", "as_of": "2026-10-27T10:00"}
        for endpoint, extra in (("moves", {"days": "1"}), ("lab", {"days": "7"}), ("plant", {"window_days": "2"})):
            params = {**base, **extra}
            self.assertEqual(self.read("twin_" + endpoint, **params), api.answer(endpoint, params), endpoint)
            probes += 1
            name = next(iter(extra))
            for bad in (1, "0", "1000", "2 ", ""):
                self.refused("twin_" + endpoint, **base, **{name: bad})
        self.refused("twin_moves", **base, window_days="2")
        self.refused("twin_plant", **base, days="2")
        self.refused("twin_agent_runs", as_of="2026-11-03T15:00", run="browser-a-parties-3")
        EVIDENCE["named_parity"] = {"probes": probes, "screen": summaries}
        print(f"PASS {probes} named-read/direct probes; A/C screen lot/customer/farm parity; run rewind",
              flush=True)

    def test_03_model_and_asof_selects(self):
        probes = 0
        for db in ("twin", "A", "C"):
            for at in ("2026-07-26T23:59", EARLY, AT):
                base = {"db": db, "as_of": at}
                model = self.read("twin_model", **base)
                self.assertEqual(model["mark"], "not checked")
                dictionary = api.answer("dictionary", base)["data"]
                mapped = [r for table in model["data"]["tables"] for r in table["dictionary"]]
                self.assertEqual(api._sort(mapped), dictionary)
                tables = [t["name"] for t in model["data"]["tables"]]
                sql = " UNION ALL ".join(
                    "SELECT '" + table + "',count(*)," +
                    ("NULL" if table == "trk_dictionary" else "max(t_recorded)") +
                    " FROM " + table for table in tables)
                result = self.read("twin_select", **base, sql=sql, limit=100)
                self.assertEqual(result["mark"], "not checked")
                self.assertFalse(result["data"]["truncated"])
                api.records.use_db(api.DATABASES[db])
                try:
                    for table, count, latest in result["data"]["rows"]:
                        if table in api.records.TRK_TABLES:
                            rows = api.records._visible(table, at)
                        elif table == "trk_equipment":
                            rows = api._plant_equipment(at)
                        elif table == "trk_parties":
                            rows = api.parties(at)
                        elif table == "trk_farms":
                            rows = api.farms(at)
                        elif table == "trk_pallets":
                            rows = api.records._conn().execute("SELECT * FROM trk_pallets WHERE t_recorded<=?", (at,)).fetchall()
                        else:
                            rows = dictionary
                        self.assertEqual(count, len(rows), (db, at, table))
                        if latest:
                            self.assertLessEqual(latest, at)
                        probes += 1
                finally:
                    api.records.use_db(api.DATABASES["twin"])
        EVIDENCE["select_temporal_probes"] = probes
        print(f"PASS {probes} tracking-table count/time probes; dictionary model parity", flush=True)

    def test_04_select_limits_joins_and_refusals(self):
        base = {"db": "A", "as_of": AT}
        result = self.read("twin_select", **base, limit=2,
                           sql="SELECT lot_id FROM trk_lots ORDER BY lot_id LIMIT -1")
        self.assertEqual(len(result["data"]["rows"]), 2)
        self.assertTrue(result["data"]["truncated"])
        self.assertEqual(result, self.read("twin_select", **base, limit=2,
                         sql="SELECT lot_id FROM trk_lots ORDER BY lot_id LIMIT -1"))
        joined = self.read("twin_select", **base, sql=(
            "SELECT d.customer_gln,count(*) AS n FROM trk_deliveries d "
            "JOIN trk_lots l ON l.lot_id=d.lot_id GROUP BY d.customer_gln ORDER BY 1"))
        self.refused("twin_select", **base, sql="SELECT lot_id FROM trk_lots;")
        self.assertEqual(len(joined["data"]["rows"]), 4)
        forbidden = [
            "DELETE FROM trk_lots", "UPDATE trk_lots SET lot_id='X'",
            "INSERT INTO trk_lots(lot_id) VALUES('X')", "DROP TABLE trk_lots",
            "CREATE TABLE trk_bad(x)", "PRAGMA query_only=OFF", "ATTACH ':memory:' AS other",
            "SELECT * FROM erp_customers", "SELECT * FROM sqlite_master",
            "SELECT * FROM main.sqlite_schema", "SELECT * FROM pragma_table_info('trk_lots')",
            "SELECT * FROM trk_lots; DELETE FROM trk_lots",
            "SELECT load_extension('missing')", "SELECT readfile('AGENTS.md')",
            "SELECT writefile('bad','bad')", "SELECT random()", "SELECT datetime('now')",
            "SELECT * FROM temp.trk_lots", "SELECT * FROM trk_lots UNION SELECT * FROM erp_customers",
            "SELECT (SELECT name FROM erp_customers LIMIT 1)",
            "WITH x AS (SELECT * FROM trk_lots) SELECT * FROM x",
            "SELECT CAST('a' AS BLOB)", "SELECT 1e999",
            "SELECT count(*) FROM trk_links a CROSS JOIN trk_links b CROSS JOIN trk_links c",
        ]
        errors = []
        for sql in forbidden:
            errors.append({"sql": sql, "response": self.refused("twin_select", **base, sql=sql)})
        for limit in (0, -1, 1001, True, 1.5, "2"):
            self.refused("twin_select", **base, sql="SELECT * FROM trk_lots", limit=limit)
        for params in ({"db": "A", "run": "browser-a-parties-3"}, {"db": "..\\records.sqlite"},
                       {"run": "..\\stage-6"}, {"run": "CON"}, {"run": "missing-stage6"},
                       {"as_of": "2026-02-30T12:00"}, {"as_of": ""},
                       {"sql": "SELECT 1", "extra": "denied"}):
            self.refused("twin_select", **{**base, "sql": "SELECT 1", **params})
        self.refused("twin_select", sql="SELECT 1")
        EVIDENCE["select_refusals"] = errors
        print(f"PASS row limit, repeatability, joins; {len(forbidden)} SQL refusals; "
              "invalid inputs/selectors; non-JSON values and compute budget", flush=True)

    def test_05_unchecked_answer_cannot_set_scope(self):
        base = {"db": "A", "as_of": AT}
        alarms = self.read("twin_alarms", **base)["data"]
        trigger = next(r["sample_id"] for r in alarms if r["classification"] == "alarm")
        before = self.read("twin_scope", **base, trigger=trigger)
        unchecked = self.read("twin_select", **base,
                              sql="SELECT lot_id FROM trk_lots ORDER BY lot_id", limit=2)
        refused = self.refused("twin_scope", **base, trigger=unchecked)
        extra = self.refused("twin_scope", **base, trigger=trigger, lots=unchecked["data"]["rows"])
        action = self.refused("twin_advance", **base, proposal=unchecked)
        after = self.read("twin_scope", **base, trigger=trigger)
        self.assertEqual(before, after)
        EVIDENCE["scope_quarantine"] = {
            "unchecked": unchecked, "wrapper_refused": refused,
            "lots_override_refused": extra, "action_refused": action,
            "scope_unchanged": True}
        print("PASS unchecked wrapper and lot-list override refused; no action tool; scope unchanged",
              flush=True)

    def test_06_temporal_noninterference_on_independent_records(self):
        with tempfile.TemporaryDirectory(dir=OUT, prefix="temporal-") as folder:
            path = Path(folder) / "mini.sqlite"
            with closing(sqlite3.connect(path)) as conn:
                conn.executescript("""
                    CREATE TABLE trk_dictionary(table_name,column_name,meaning,example,filled_from,value);
                    CREATE TABLE trk_events(
                        row_id INTEGER, source_table TEXT, source_record_id TEXT,
                        supersedes TEXT, t_recorded TEXT, t_event TEXT, value TEXT);
                    CREATE TABLE trk_parties(
                        row_id INTEGER, source_table TEXT, source_record_id TEXT,
                        supersedes TEXT, t_recorded TEXT, valid_from TEXT, valid_to TEXT, name TEXT);
                """)
                conn.executemany("INSERT INTO trk_events VALUES (?,?,?,?,?,?,?)", [
                    (1, "lab", "old", None, EARLY, EARLY, "old"),
                    (2, "lab", "new", "old", AT, AT, "new"),
                    (3, "other", "old", None, EARLY, EARLY, "other-source"),
                    (4, "lab", "secret", None, "2026-11-04T00:00", EARLY, "future"),
                ])
                conn.executemany("INSERT INTO trk_parties VALUES (?,?,?,?,?,?,?,?)", [
                    (1, "erp", "expired", None, EARLY, EARLY, AT, "expired"),
                    (2, "erp", "current", None, EARLY, AT, None, "current"),
                    (3, "erp", "later", None, "2026-11-04T00:00", AT, None, "future"),
                ])
                conn.commit()
            command = [sys.executable, "-B", "-c",
                       "import sys,asyncio;sys.path.insert(0," + repr(str(_support.BACKEND)) +
                       ");import twin_mcp as m;from pathlib import Path;"
                       "m.api.DATABASES['twin']=Path(" + repr(str(path)) + ");asyncio.run(m.main())"]
            client = Client(command, log="temporal-stderr.log")
            try:
                def rows(sql, at):
                    error, result = client.call("twin_select", as_of=at, sql=sql)
                    self.assertFalse(error, result)
                    return result["data"]["rows"]
                sql = "SELECT value FROM trk_events ORDER BY value"
                self.assertEqual(rows(sql, EARLY), [["old"], ["other-source"]])
                self.assertEqual(rows(sql, AT), [["new"], ["other-source"]])
                self.assertEqual(rows("SELECT name FROM trk_parties", AT), [["current"]])
                hidden = "SELECT count(*) FROM (SELECT * FROM trk_events WHERE value='future')"
                self.assertEqual(rows(hidden, AT), [[0]])
                before = rows(sql, AT)
                with closing(sqlite3.connect(path)) as conn:
                    conn.execute("DELETE FROM trk_events WHERE t_recorded>?", (AT,))
                    conn.execute("DELETE FROM trk_parties WHERE t_recorded>?", (AT,))
                    conn.commit()
                self.assertEqual(rows(sql, AT), before)
            finally:
                client.close()
        print("PASS independent records: cutoff, supersession, source isolation, validity, future-row deletion",
              flush=True)

    def test_07_no_http_listener(self):
        with socket.socket() as sock:
            self.assertNotEqual(sock.connect_ex(("127.0.0.1", _support.PORT)), 0)
        print("PASS port %d closed; no HTTP server needed" % _support.PORT, flush=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
