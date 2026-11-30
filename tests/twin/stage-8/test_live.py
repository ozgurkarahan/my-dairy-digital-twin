"""Stage-8 live plant acceptance. Only disposable stage-local run copies."""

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
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support
STAGE = _support.out("live")   # everything this suite writes (temporary runs, evidence)
import query_records as q
import twin_server as server
import twin_state
import twin_run

AT = "2026-11-03T15:00"
END = "2026-11-06T18:00"
# Review fixes (15 Nov 2026): history rebuilt (deep cleans record the surface
# hygiene test). Was bcc2edabf0bbc519134a87970d3a4f79f12322e75cc2954a1638329791348f45.
EXPECTED = "558907836bef86143b80d4f0d78664f4afc2e3dbdc8115bd8a611605442895e7"
EVIDENCE = {}


def rows(path, table):
    with closing(_cws(path)) as conn:
        return sorted(tuple(r) for r in conn.execute('SELECT * FROM "' + table + '"'))


def digest(path, exclude=()):
    with closing(_cws(path)) as conn:
        values = {}
        for (table,) in _all_tables2b(conn):
            if table not in exclude:
                values[table] = sorted(json.dumps(list(r), sort_keys=True) for r in
                                       conn.execute('SELECT * FROM "' + table + '"'))
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()


class Live(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original_runs = twin_state.RUNS
        cls.temp = tempfile.TemporaryDirectory(prefix="live-", dir=STAGE)
        twin_state.RUNS = Path(cls.temp.name)
        cls.history_hash = hashlib.sha256(server.DATABASES["twin"].read_bytes()).hexdigest()
        assert cls.history_hash == EXPECTED
        server.write("runs", {"run": "seed", "as_of": AT})
        cls.addClassCleanup(cls.finish)

    @classmethod
    def finish(cls):
        q.use_db()
        twin_state.RUNS = cls.original_runs
        cls.temp.cleanup()
        assert hashlib.sha256(server.DATABASES["twin"].read_bytes()).hexdigest() == EXPECTED
        (STAGE / "live-evidence.json").write_text(json.dumps(EVIDENCE, indent=2, sort_keys=True) + "\n")

    def clone(self, name):
        shutil.copytree(twin_state.RUNS / "seed", twin_state.RUNS / name)
        return server._run_paths(name)

    def post(self, endpoint, name, at=AT, **fields):
        return server.write(endpoint, {"run": name, "as_of": at, **fields})["data"]

    def read(self, endpoint, name, at=AT, **fields):
        return server.answer(endpoint, {"run": name, "as_of": at, **fields})["data"]

    def test_01_cutback_and_no_action_exact_history(self):
        path, ledger = self.clone("normal")
        with closing(_cws(path)) as conn:
            self.assertEqual(conn.execute(
                "SELECT value FROM engine_state WHERE key='moment'").fetchone()[0], AT)
            self.assertGreater(conn.execute("SELECT COUNT(*) FROM engine_queue WHERE t_due>?", (AT,)).fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM engine_queue WHERE t_due<=?", (AT,)).fetchone()[0], 0)
            for table, in conn.execute("SELECT name FROM sqlite_master WHERE type='table'"):
                for column in conn.execute('PRAGMA table_info("' + table + '")'):
                    if column[1].startswith("t_recorded"):
                        self.assertEqual(conn.execute(
                            'SELECT COUNT(*) FROM "' + table + '" WHERE "' + column[1] + '">?', (AT,)).fetchone()[0], 0,
                            (table, column[1]))
            self.assertTrue(conn.execute(
                "SELECT 1 FROM mes_pack_runs WHERE t_recorded_end IS NULL").fetchone())
        before = digest(path), digest(ledger)
        for endpoint, fields in (("plant", {}), ("results", {"sample": "S-26-1159"})):
            with self.assertRaisesRegex(server.APIError, "only been generated up to " + AT) as refused:
                self.read(endpoint, "normal", at=END, **fields)
            self.assertEqual(refused.exception.status, 409)
        self.assertEqual(before, (digest(path), digest(ledger)), "Future GET must not step the plant")
        self.post("advance", "normal", "2026-11-04T06:00")
        self.post("advance", "normal", END)
        actual = digest(path, {"intake_inbox"})
        expected = digest(server.DATABASES["twin"])
        self.assertEqual(actual, expected)
        self.assertEqual(rows(path, "intake_inbox"), [])
        self.assertEqual(self.read("cases", "normal", END), {"cases": [], "holds": []})
        EVIDENCE["no_action"] = {"all_table_digest": actual, "equals_history": True,
                                 "cutback": AT, "end": END}

    def test_02_hold_next_morning_and_result_replacement(self):
        path, ledger = self.clone("held")
        receipt = self.post("intake", "held", email=
                            "Sample: S-26-1159\nResult: detected\nReport: Synthetic live test")
        held = {r["lot_id"] for r in receipt["holds"]}
        self.assertTrue(held)
        self.post("advance", "held", "2026-11-04T12:00")
        held |= {r["lot_id"] for r in self.read("cases", "held", "2026-11-04T12:00")["holds"]}
        with closing(_cws(path)) as conn, closing(_cws(server.DATABASES["twin"])) as history:
            shipped = {r[0] for r in conn.execute(
                "SELECT DISTINCT lot_id FROM wms_pallets WHERE t_recorded>?", (AT,))}
            self.assertFalse(held & shipped)
            expected = [tuple(r) for r in history.execute(
                "SELECT * FROM wms_pallets WHERE t_recorded<=?", ("2026-11-04T12:00",))
                        if r[1] not in held]
            actual = [tuple(r) for r in conn.execute("SELECT * FROM wms_pallets")]
            self.assertEqual(sorted(actual), sorted(expected))
            self.assertFalse(conn.execute("SELECT 1 FROM wms_stock_moves WHERE move_type='load' "
                                          "AND lot_id IN (" + ",".join("?" for _ in held) + ") "
                                          "AND t_recorded>?", (*sorted(held), AT)).fetchone())
            self.assertFalse(conn.execute("SELECT 1 FROM erp_delivery_lines WHERE lot_id IN (" +
                                          ",".join("?" for _ in held) + ") AND t_recorded>?",
                                          (*sorted(held), AT)).fetchone())
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM mes_production_holds").fetchone()[0], 0)
            EVIDENCE["hold"] = {"held_lots": sorted(held), "unaffected_pallet_rows": len(actual),
                                "blocked_pallets": history.execute(
                                    "SELECT COUNT(*) FROM wms_pallets WHERE t_recorded>? AND t_recorded<=?",
                                    (AT, "2026-11-04T12:00")).fetchone()[0] -
                                conn.execute("SELECT COUNT(*) FROM wms_pallets WHERE t_recorded>?", (AT,)).fetchone()[0]}
        self.post("advance", "held", END)
        result = self.read("results", "held", END, sample="S-26-1159")
        self.assertEqual([(r["value"], r["t_recorded"]) for r in result], [("detected", AT)])
        self.assertEqual([r[5] for r in rows(path, "lims_results") if r[3] == "S-26-1159"], ["detected"])
        self.assertEqual(self.read("cases", "held", "2026-11-03T14:59"), {"cases": [], "holds": []})
        self.assertTrue(self.read("cases", "held", END)["holds"])

    def test_03_transaction_rollback_and_retries(self):
        path, ledger = self.clone("atomic")
        before = digest(path), digest(ledger)
        with patch.object(twin_run, "_refresh", side_effect=RuntimeError("test refresh failure")):
            with self.assertRaisesRegex(RuntimeError, "test refresh failure"):
                self.post("advance", "atomic", "2026-11-04T12:00")
        self.assertEqual(before, (digest(path), digest(ledger)))
        with self.assertRaises(server.APIError) as error:
            self.post("intake", "atomic", "2026-11-04T09:00", email=
                      "Sample: S-26-1159\nResult: detected\nReport: Too late")
        self.assertEqual(error.exception.status, 409)
        self.assertEqual(before, (digest(path), digest(ledger)))
        self.post("advance", "atomic", "2026-11-04T12:00")
        before = [hashlib.sha256(p.read_bytes()).hexdigest() for p in (path, ledger)]
        for at in (AT, "2026-11-04T12:00", "2026-11-03T14:00"):
            self.assertFalse(self.post("advance", "atomic", at)["advanced"])
        self.assertEqual(before, [hashlib.sha256(p.read_bytes()).hexdigest() for p in (path, ledger)])
        EVIDENCE["atomic"] = {"refresh_failure_rolls_back_engine_and_ledger": True,
                               "invalid_intake_rolls_back_step": True, "retries_byte_identical": True}

    def test_04_subday_restart_and_range(self):
        name, start = "subday", "2026-08-26T12:01"
        self.post("runs", name, start)
        path, ledger = server._run_paths(name)
        self.post("advance", name, AT)
        self.post("advance", name, END)
        self.assertEqual(digest(path, {"intake_inbox"}), digest(server.DATABASES["twin"]))
        for endpoint, run, at in (("runs", "outside", "2027-01-01T00:00"),
                                   ("advance", name, "2027-01-01T00:00")):
            with self.assertRaises(server.APIError) as error:
                self.post(endpoint, run, at)
            self.assertEqual(error.exception.status, 400)
        self.assertFalse((twin_state.RUNS / "outside").exists())
        EVIDENCE["subday_resume"] = {"start": start, "equals_history": True}

    def test_05_holds_after_planning_and_during_loading(self):
        with closing(_cws(server.DATABASES["twin"])) as history:
            truck, load, departure = history.execute(
                "SELECT truck_id,t_load_start,t_recorded FROM wms_pallets "
                "WHERE t_recorded LIKE '2026-11-04%' ORDER BY t_load_start,truck_id LIMIT 1").fetchone()
            lots = sorted({r[0] for r in history.execute(
                "SELECT lot_id FROM wms_pallets WHERE truck_id=?", (truck,))})
            self.assertGreater(len(lots), 1)
            original_pallets = history.execute(
                "SELECT * FROM wms_pallets WHERE truck_id=?", (truck,)).fetchall()
            original_lines = history.execute(
                "SELECT * FROM erp_delivery_lines WHERE delivery_id=?", ("DEL-" + truck,)).fetchall()
        for name, when, selected in (
                ("planned", "2026-11-04T00:01", lots[:1]),
                ("loading", load, lots[:1]),
                ("during-loading", (datetime.fromisoformat(load) + timedelta(minutes=16)).isoformat(timespec="minutes"), lots[:1]),
                ("all-held", (datetime.fromisoformat(load) + timedelta(minutes=16)).isoformat(timespec="minutes"), lots)):
            path, ledger = self.clone(name)
            self.post("advance", name, when)
            known = {table: [r for r in rows(path, table) if truck in r]
                     for table in ("tms_shipments", "tms_stops", "tms_temp_log")}
            with closing(_cws(path)) as conn, conn:
                for lot in selected:
                    packs = conn.execute("SELECT packs FROM mes_pack_runs WHERE lot_id=?", (lot,)).fetchone()[0]
                    server._insert(conn, "erp_stock_status", {
                        "status_id": "TEST/" + lot, "lot_id": lot, "status": "hold", "packs": packs,
                        "reason": "Synthetic hold boundary test", "set_by_role": "automatic quality rule",
                        "t_effective": when, "t_recorded": when})
            self.post("advance", name, END)
            with closing(_cws(path)) as conn:
                actual_pallets = conn.execute("SELECT * FROM wms_pallets WHERE truck_id=?", (truck,)).fetchall()
                self.assertEqual(sorted(actual_pallets),
                                 sorted(r for r in original_pallets if r[1] not in selected))
                actual_lines = conn.execute(
                    "SELECT * FROM erp_delivery_lines WHERE delivery_id=?", ("DEL-" + truck,)).fetchall()
                self.assertEqual(sorted(actual_lines),
                                 sorted(r for r in original_lines if r[3] not in selected))
                if name == "all-held":
                    self.assertFalse(conn.execute(
                        "SELECT 1 FROM tms_shipments WHERE shipment_id=? AND t_depart IS NOT NULL", (truck,)).fetchone())
                    self.assertFalse(conn.execute(
                        "SELECT 1 FROM tms_pod WHERE shipment_id=?", (truck,)).fetchone())
                    self.assertFalse(conn.execute(
                        "SELECT 1 FROM erp_deliveries WHERE delivery_id=?", ("DEL-" + truck,)).fetchone())
                    self.assertTrue(known["tms_shipments"] and known["tms_stops"] and known["tms_temp_log"])
                    for table, records in known.items():
                        self.assertEqual(records, [r for r in rows(path, table) if truck in r],
                                         "Cancellation must preserve already-recorded plans/telemetry")
                else:
                    cases = conn.execute(
                        "SELECT SUM(l.packs / m.packs_per_case) FROM erp_delivery_lines l "
                        "JOIN erp_materials m USING (material_no) WHERE l.delivery_id=?",
                        ("DEL-" + truck,)).fetchone()[0]
                    pod = conn.execute("SELECT cases_delivered,cases_received FROM tms_pod "
                                       "WHERE shipment_id=?", (truck,)).fetchone()
                    self.assertEqual(pod, (cases, cases))
        EVIDENCE["hold_boundaries"] = {
            "trip": truck, "load": load, "departure": departure,
            "after_midnight_planning": True, "at_load": True,
            "mixed_trip_keeps_unaffected_rows": True, "empty_trip_does_not_depart": True}

    def test_06_legacy_and_inconsistent_run_refusals(self):
        for name, table, sql in (
                ("legacy", "ledger", "DELETE FROM meta WHERE key='plant'"),
                ("bad-clock", "run", "UPDATE engine_state SET value='2026-11-03T15:01' WHERE key='moment'")):
            path, ledger = self.clone(name)
            with closing(_cws(ledger if table == "ledger" else path)) as conn, conn:
                conn.execute(sql)
            before = digest(path), digest(ledger)
            with self.assertRaises(server.APIError) as error:
                self.post("advance", name, "2026-11-04T06:00")
            self.assertEqual(error.exception.status, 409)
            self.assertEqual(before, (digest(path), digest(ledger)))
            self.assertEqual(self.read("cases", name), {"cases": [], "holds": []})
        EVIDENCE["refusals"] = {"legacy_and_inconsistent_clocks": 409, "readable_without_reset": True}


if __name__ == "__main__":
    unittest.main(verbosity=2)
