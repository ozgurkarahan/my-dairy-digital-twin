"""Stage-5 HTTP acceptance on an ephemeral loopback port, stdlib only."""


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
import shutil
import sqlite3
import sys
import threading
import unittest
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support
STAGE = _support.out("backend")   # everything this suite writes (runs, evidence)
import query_records as q
import twin_rules as rules
import twin_server as server
import twin_state

AT = "2026-11-03T15:00"
EVIDENCE = {}


def identity(path):
    with path.open("rb") as stream:
        return [hashlib.file_digest(stream, "sha256").hexdigest(), path.stat().st_mtime_ns]


def mail(sample="S-26-1159", result="detected", report="Synthetic lab result"):
    return f"Sample: {sample}\nResult: {result}\nReport: {report}"


class Backend(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = {k: identity(p) for k, p in server.DATABASES.items()}
        cls.original_runs = twin_state.RUNS
        twin_state.RUNS = STAGE / "backend-test-runs"
        if twin_state.RUNS.exists():
            raise RuntimeError("Previous test run directory exists; inspect before deleting.")
        cls.http = server.make_server(0)
        cls.base = "http://127.0.0.1:" + str(cls.http.server_port)
        cls.thread = threading.Thread(target=cls.http.serve_forever)
        cls.thread.start()
        cls.addClassCleanup(cls.finish)
        with urlopen(cls.base + "/api/alarms?as_of=" + AT, timeout=30) as response:
            assert response.status == 200

    @classmethod
    def finish(cls):
        cls.http.shutdown()
        cls.thread.join(timeout=10)
        cls.http.server_close()
        q.use_db()
        after = {k: identity(p) for k, p in server.DATABASES.items()}
        evidence = {"before": cls.before, "after": after, "unchanged": cls.before == after}
        (STAGE / "backend-integrity.json").write_text(json.dumps(evidence, indent=2) + "\n")
        (STAGE / "backend-evidence.json").write_text(
            json.dumps(EVIDENCE, indent=2, sort_keys=True) + "\n")
        if twin_state.RUNS.exists():
            shutil.rmtree(twin_state.RUNS)
        twin_state.RUNS = cls.original_runs
        assert cls.before == after, evidence

    def setUp(self):
        self.created = []

    def tearDown(self):
        q.use_db()
        for name in self.created:
            shutil.rmtree(twin_state.RUNS / name)

    def request(self, route, method="GET", body=None, headers=None, raw=None):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        req = Request(self.base + route, data=data, method=method,
                      headers=headers or ({"Content-Type": "application/json"} if data else {}))
        try:
            response = urlopen(req, timeout=90)
        except HTTPError as exc:
            response = exc
        with response:
            raw_body = response.read()
            value = (json.loads(raw_body) if raw_body and
                     response.headers.get_content_type() == "application/json" else raw_body or None)
            return response.status, value

    def get(self, endpoint, run=None, at=AT, **args):
        params = {"as_of": at, **args}
        if run:
            params["run"] = run
        status, body = self.request("/api/" + endpoint + "?" + urlencode(params))
        self.assertEqual(status, 200, body)
        return body["data"]

    def post(self, endpoint, **params):
        status, body = self.request("/api/" + endpoint, "POST", params)
        self.assertEqual(status, 200, body)
        return body["data"]

    def create(self, name, at=AT):
        self.created.append(name)
        return self.post("runs", run=name, as_of=at)

    def intake(self, name, at=AT, sample="S-26-1159", result="detected"):
        return self.post("intake", run=name, as_of=at, email=mail(sample, result))

    def test_01_prepared_A_C_and_lot_level_holds(self):
        for name, sample in (("prepared-A", "S-26-1159"), ("prepared-C", "S-26-1164")):
            with self.subTest(sample=sample):
                self.create(name)
                self.assertEqual(self.get("cases", name), {"cases": [], "holds": []})
                self.assertIn(sample, {s["sample_id"] for s in self.get("samples", name)})
                result = self.intake(name, sample=sample)
                self.assertEqual(result["classification"], "alarm")
                self.assertEqual(len(result["cases"]), 1)
                case = result["cases"][0]
                self.assertEqual(case["opened_at"], AT)
                self.assertEqual(case["snapshot_at"], AT)
                self.assertEqual(case["sample_id"], sample)
                self.assertEqual(case["scope"], self.get("scope", name, trigger=sample))
                selected = sorted(set(case["scope"]["affected"] + case["scope"]["suspect"]
                                      + case["scope"]["uncertain"]))
                self.assertEqual(case["trace"], self.get("trace", name, lots=",".join(selected)))
                self.assertTrue(case["holds"])
                self.assertEqual(len({h["lot_id"] for h in case["holds"]}), len(case["holds"]))
                path, ledger = server._run_paths(name)
                with closing(_cws(path)) as conn:
                    rows = conn.execute("SELECT lot_id,packs,reason,decision_id "
                                        "FROM erp_stock_status").fetchall()
                    self.assertEqual(len(rows), len(case["holds"]))
                    self.assertTrue(all("awaiting confirmation by a person" in r[2]
                                        and r[3] is None for r in rows))
                    self.assertEqual(conn.execute("SELECT COUNT(*) FROM mes_production_holds").fetchone()[0], 0)
                    self.assertEqual(conn.execute("SELECT COUNT(*) FROM intake_inbox").fetchone()[0], 1)
                    self.assertEqual(conn.execute(
                        "SELECT COUNT(*) FROM erp_stock_status WHERE status<>'hold'").fetchone()[0], 0)
                    self.assertFalse(conn.execute(
                        "SELECT lot_id FROM erp_stock_status GROUP BY lot_id HAVING COUNT(*)<>1").fetchall())
                with closing(_cws(ledger)) as conn:
                    saved = json.loads(conn.execute("SELECT payload FROM snapshots").fetchone()[0])
                    self.assertEqual(saved["scope"], case["scope"])
                    self.assertEqual(saved["trace"], case["trace"])
                q.use_db(path)
                try:
                    stock = rules.own_stock(selected, AT)
                finally:
                    q.use_db()
                self.assertEqual({h["lot_id"]: h["packs"] for h in case["holds"]},
                                 {r["lot_id"]: r["packs"] for r in stock})
                self.assertTrue(all(h["confirmation"] == "awaiting confirmation by a person"
                                    and h["status"] == "hold" for h in case["holds"]))
                EVIDENCE[name] = result

    def test_02_drain_finding_and_negative_no_case(self):
        for name, result in (("drain", "detected"), ("negative", "not_detected")):
            self.create(name)
            pending = self.get("samples", name)
            sample = next(s for s in pending if s["zone"] in (2, 3) and "drain" in s["site"])
            outcome = self.intake(name, sample=sample["sample_id"], result=result)
            self.assertEqual(outcome["classification"], "finding" if result == "detected" else None)
            self.assertEqual(outcome["cases"], [])
            self.assertEqual(outcome["holds"], [])
            with closing(_cws(server._run_paths(name)[0])) as conn:
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM erp_stock_status").fetchone()[0], 0)
            EVIDENCE[name] = outcome
        self.create("negative-product")
        outcome = self.intake("negative-product", sample="S-26-1164", result="not_detected")
        self.assertIsNone(outcome["classification"])
        self.assertEqual(outcome["cases"], [])
        self.assertEqual(outcome["holds"], [])

    def test_03_two_minute_growth_and_literal_prepared_clock_limit(self):
        name, start, end = "growth", "2026-11-03T14:54", "2026-11-03T14:56"
        self.create(name, start)
        initial = self.intake(name, start)
        old = initial["cases"][0]["scope"]
        path, ledger = server._run_paths(name)
        before = identity(path), identity(ledger)
        # A later GET may compute a scope, but must never persist snapshots or holds.
        for endpoint, args in (("scope", {"trigger": "S-26-1159"}), ("cases", {})):
            status, body = self.request("/api/" + endpoint + "?" + urlencode(
                {"run": name, "as_of": end, **args}))
            self.assertEqual(status, 409, body)
            self.assertIn("only been generated up to " + start, body["error"])
        self.assertEqual(before, (identity(path), identity(ledger)))
        advanced = self.post("advance", run=name, as_of=end)
        new = advanced["cases"][0]["scope"]
        self.assertEqual(new, self.get("scope", name, at=end, trigger="S-26-1159"))
        old_ids = set(old["affected"] + old["uncertain"] + old["suspect"])
        new_ids = set(new["affected"] + new["uncertain"] + new["suspect"])
        self.assertGreater(len(new_ids), len(old_ids))
        self.assertEqual(sorted(new_ids - old_ids), ["L263075B"])
        self.assertTrue(any(w["running"] for w in new["windows"]))
        self.assertEqual(self.get("cases", name, at=start)["cases"][0]["scope"], old)
        at15 = self.post("advance", run=name, as_of=AT)["cases"][0]["scope"]
        at1502 = self.post("advance", run=name, as_of="2026-11-03T15:02")["cases"][0]["scope"]
        self.assertEqual(at15["counts"], at1502["counts"])
        EVIDENCE["growth"] = {"start": start, "end": end, "before": old["counts"],
                              "after": new["counts"], "added_lots": sorted(new_ids - old_ids),
                              "literal_15_00_to_15_02": at15["counts"],
                              "unchanged_at_15_02": True}
        # At completion, the newly suspect run reaches cold storage: explicit
        # advance refreshes the holds without duplicating any lot's ERP record.
        later = self.post("advance", run=name, as_of="2026-11-03T22:30")
        self.assertGreater(len(later["holds"]), len(initial["holds"]))
        with closing(_cws(path)) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM erp_stock_status").fetchone()[0],
                             len(later["holds"]))
        EVIDENCE["growth"]["holds_initial"] = initial["holds"]
        EVIDENCE["growth"]["holds_later"] = later["holds"]

    def test_04_replacement_never_returns_later_negative_and_isolated(self):
        self.create("replacement")
        self.create("isolated")
        self.intake("replacement")
        status, body = self.request("/api/results?" + urlencode(
            {"run": "replacement", "as_of": "2026-11-06T18:00", "sample": "S-26-1159"}))
        self.assertEqual(status, 409, body)
        self.assertIn("only been generated up to " + AT, body["error"])
        for at in (AT, "2026-11-03T16:45"):
            if at > AT:
                self.post("advance", run="replacement", as_of=at)
            result = self.get("results", "replacement", at=at, sample="S-26-1159")
            self.assertEqual(len(result), 1)
            self.assertEqual(result[0]["value"], "detected")
            self.assertEqual(result[0]["t_recorded"], AT)
            alarms = self.get("alarms", "replacement", at=at)
            self.assertTrue(any(a["sample_id"] == "S-26-1159" for a in alarms))
        for endpoint in ("results", "alarms", "cases"):
            args = {"sample": "S-26-1159"} if endpoint == "results" else {}
            early = self.get(endpoint, "replacement", at="2026-11-03T14:59", **args)
            if endpoint == "cases":
                self.assertEqual(early, {"cases": [], "holds": []})
            elif endpoint == "results":
                self.assertEqual(early, [])
            else:
                self.assertFalse(any(a["sample_id"] == "S-26-1159" for a in early))
        self.post("advance", run="isolated", as_of="2026-11-06T18:00")
        unchanged = self.get("results", "isolated", at="2026-11-06T18:00", sample="S-26-1159")
        self.assertEqual(unchanged[0]["value"], "not_detected")
        with closing(_cws(server._run_paths("replacement")[0])) as conn:
            self.assertEqual(conn.execute("SELECT result FROM lims_results WHERE sample_id=?",
                                          ("S-26-1159",)).fetchall(), [("detected",)])
            for row in conn.execute("SELECT payload FROM engine_queue"):
                self.assertNotIn('"sample_id":"S-26-1159"', row[0])

    def test_05_idempotency_rewind_no_writes_and_conflicts(self):
        self.create("idempotent")
        initial = self.intake("idempotent")
        paths = server._run_paths("idempotent")
        before = [identity(p) for p in paths]
        self.assertFalse(self.post("runs", run="idempotent", as_of=AT)["created"])
        duplicate = self.intake("idempotent")
        self.assertTrue(duplicate["duplicate"])
        self.assertEqual(duplicate["cases"], initial["cases"])
        self.assertFalse(self.post("advance", run="idempotent", as_of=AT)["advanced"])
        rewind = self.post("advance", run="idempotent", as_of="2026-11-03T14:00")
        self.assertFalse(rewind["advanced"])
        self.assertEqual(rewind["cursor"], AT)
        self.assertEqual(rewind["cases"], [])
        self.assertEqual(before, [identity(p) for p in paths])
        for payload in (
                {"run": "idempotent", "as_of": AT, "email": mail(result="not_detected")},
                {"run": "idempotent", "as_of": "2026-11-03T15:01", "email": mail()},
                {"run": "idempotent", "as_of": "2026-11-03T14:59",
                 "email": mail("S-26-1164")}):
            self.assertEqual(self.request("/api/intake", "POST", payload)[0], 409)
        self.assertEqual(before, [identity(p) for p in paths])

    def test_06_pending_validation_and_strict_parser(self):
        self.create("validation")
        paths = server._run_paths("validation")
        before = [identity(p) for p in paths]
        invalid = ["", "Sample: S-26-1159\nResult: positive\nReport: test",
                   "Sample: S-26-1159\nResult: detected\nReport: ",
                   mail() + "\nZone: 1", mail() + "\nSample: S-26-1164",
                   mail().replace("Sample:", "sample:"), mail().replace("Report:", "Notes:"),
                   mail(report="bad\tcontrol"), "x" * 16001]
        for email in invalid:
            with self.subTest(email=email[:80]):
                self.assertEqual(self.request("/api/intake", "POST",
                                              {"run": "validation", "as_of": AT, "email": email})[0], 400)
        for sample in ("S-26-999999", "S-26-0001"):
            self.assertEqual(self.request("/api/intake", "POST",
                                          {"run": "validation", "as_of": AT, "email": mail(sample)})[0], 409)
        self.assertEqual(before, [identity(p) for p in paths])
        self.assertEqual(self.get("cases", "validation"), {"cases": [], "holds": []})

    def test_07_selectors_methods_paths_json_and_origin(self):
        self.create("routes")
        body = {"run": "routes", "as_of": AT}
        for run in ("../escape", r"..\escape", r"C:\escape", "file:test", ".", "CON", "a" * 49):
            self.assertEqual(self.request("/api/runs", "POST", {**body, "run": run})[0], 400)
            self.assertEqual(self.request("/api/alarms?" + urlencode(
                {"run": run, "as_of": AT}))[0], 400)
        for db in ("twin", "A", "C", r"C:\escape"):
            self.assertEqual(self.request("/api/intake", "POST",
                                          {**body, "db": db, "email": mail()})[0], 400)
        for payload in ({"db": "twin", "as_of": AT}, {**body, "sql": "DELETE FROM trk_lots"},
                        {**body, "as_of": "2026-02-30T12:00"}, {**body, "run": None},
                        [], {"run": "routes", "as_of": 5}):
            self.assertEqual(self.request("/api/advance", "POST", payload)[0], 400)
        self.assertEqual(self.request("/api/alarms?" + urlencode(
            {"run": "routes", "db": "twin", "as_of": AT}))[0], 400)
        self.assertEqual(self.request("/api/alarms?run=missing&as_of=" + AT)[0], 404)
        self.assertEqual(self.request("/api/advance?run=routes", "POST", body)[0], 400)
        for method in ("PUT", "PATCH", "DELETE", "OPTIONS", "TRACE", "CONNECT"):
            self.assertEqual(self.request("/api/intake", method, body)[0], 405)
        for route in ("alarms", "scope", "trace", "results", "cases", "stop", "release", "notify", "sql"):
            self.assertEqual(self.request("/api/" + route, "POST", body)[0], 405)
        for raw in (b"{", b'{"run":"routes","run":"other","as_of":"2026-11-03T15:00"}', b"\xff"):
            self.assertEqual(self.request("/api/advance", "POST", raw=raw)[0], 400)
        self.assertEqual(self.request("/api/advance", "POST", body,
                                      headers={"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.request("/api/advance", "POST", body,
                                      headers={"Content-Type": "application/json",
                                               "Origin": "https://untrusted.invalid"})[0], 403)
        self.assertEqual(self.request("/api/advance", "POST", raw=b"x" * 65537)[0], 413)
        for route in ("/_working/twin/runs/routes/run.sqlite", "/data/records/twin.sqlite",
                      "/%2e%2e/AGENTS.md",
                      # the real locations since the move: runs and history under data/
                      "/data/runs/routes/run.sqlite", "/data/twin/twin.sqlite",
                      "/data/twin/twin-plant-state.sqlite", "/%2e%2e/data/twin/twin.sqlite"):
            self.assertEqual(self.request(route)[0], 403)

    def test_08_all_run_reads_deterministic_read_only_and_authorized(self):
        self.create("all-reads")
        self.intake("all-reads")
        paths = server._run_paths("all-reads")
        before = [identity(p) for p in paths]
        endpoints = {
            "results": {}, "alarms": {}, "samples": {}, "cases": {}, "customers": {}, "parties": {},
            "scope": {"trigger": "S-26-1159"}, "trace": {"lots": "L263053A"},
            "lot-status": {"lot": "L263053A"}, "events": {"from": "2026-11-01T00:00", "to": AT},
            "pallet": {"pallet": "missing"}, "truck": {"truck": "missing"},
            "dictionary": {}, "plant": {},
        }
        for endpoint, args in endpoints.items():
            with self.subTest(endpoint=endpoint):
                one = self.get(endpoint, "all-reads", **args)
                self.assertEqual(one, self.get(endpoint, "all-reads", **args))
                route = "/api/" + endpoint + "?" + urlencode({"run": "all-reads", "as_of": AT, **args})
                self.assertEqual(self.request(route, "HEAD"), (200, None))
        self.assertEqual(before, [identity(p) for p in paths])
        customers = self.get("customers", "all-reads")
        self.assertTrue(customers)
        self.assertTrue(all(r["name"] and r["source_table"] == "erp_customers" for r in customers))
        self.assertEqual(customers, self.get("parties", "all-reads"))
        # Nine customers, eight with a recorded town: the importer has none (twin_assumptions.json "customers").
        self.assertEqual(8, sum(bool(r["town"]) for r in customers))
        self.assertTrue(all(r["country"] is None and r["gap"] for r in customers))
        EVIDENCE["customer_metadata"] = customers
        q.use_db(paths[0])
        try:
            conn = q._conn()
            self.assertEqual(conn.execute("PRAGMA query_only").fetchone()[0], 1)
            for sql in ("SELECT * FROM lims_results", "SELECT * FROM erp_customers",
                        "SELECT * FROM intake_inbox", "SELECT * FROM mes_pack_runs",
                        "DELETE FROM trk_events"):
                with self.assertRaises(sqlite3.DatabaseError):
                    conn.execute(sql)
        finally:
            q.use_db()


if __name__ == "__main__":
    unittest.main(verbosity=2)
