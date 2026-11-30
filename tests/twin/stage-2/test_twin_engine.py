"""Focused stage-2 verification. No writes outside the output folder tests/_out/engine.

Run from the repository root: python -B tests/twin/stage-2/test_twin_engine.py (or the group
tests/twin/groups/engine.py, which also runs stage-5/test_parties.py and cleans up).
History files are working evidence, never the published twin.sqlite.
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
from datetime import timedelta
import hashlib
import json
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402  (puts backend/twin and the frozen deck/sim on the import path)

STAGE = _support.out("engine")   # the histories this suite builds; test_parties reads test-day30.sqlite here
import twin_engine as engine
import query_records as q
import twin_rules as rules

END = "2026-11-06T18:00"
PENDING_AT = "2026-11-03T15:00"
SWAB = None
PACK = None


def digest(conn):
    """All tables, all explicit columns; no dependence on implicit row order."""
    h = hashlib.sha256()
    for (table,) in _all_tables2b(conn):
        h.update(table.encode())
        rows = [json.dumps(list(r), sort_keys=True, separators=(",", ":"), ensure_ascii=True)
                for r in conn.execute("SELECT * FROM " + table)]
        for row in sorted(rows):
            h.update(row.encode())
            h.update(b"\n")
    return h.hexdigest()


def metrics(path):
    with _cws(Path(path).resolve().as_uri() + "?mode=ro", uri=True) as c:
        lots, dates = c.execute("SELECT COUNT(*),COUNT(DISTINCT substr(t_start,1,10)) "
                                "FROM mes_pack_runs WHERE t_end IS NOT NULL").fetchone()
        pallets, pallet_lots = c.execute("SELECT COUNT(*),COUNT(DISTINCT lot_id) FROM wms_pallets").fetchone()
        deliveries, delivery_dates = c.execute("SELECT COUNT(*),COUNT(DISTINCT substr(t_goods_issue,1,10)) "
                                              "FROM erp_deliveries").fetchone()
        return dict(lots=lots, packing_days=dates, lots_per_day=round(lots / dates, 4),
                    pallets=pallets, pallets_per_shipped_lot=round(pallets / pallet_lots, 4),
                    deliveries=deliveries, deliveries_per_day=round(deliveries / delivery_dates, 4))


class EngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        global SWAB, PACK
        cls.full = STAGE / "test-full-1.sqlite"
        cls.second = STAGE / "test-full-2.sqlite"
        cls.resumed = STAGE / "test-resumed.sqlite"
        cls.mid = STAGE / "test-day30.sqlite"
        cls.pending = STAGE / "test-pending.sqlite"
        cls.action = STAGE / "test-hold.sqlite"
        cls.failure = STAGE / "test-rollback.sqlite"
        for path in (cls.full, cls.second, cls.resumed, cls.mid, cls.pending, cls.action, cls.failure):
            path.unlink(missing_ok=True)
        # These entry points read alarm fixtures; schema and source-only sync
        # are the only generator services that the engine may use.
        with patch.object(engine.schema, "load_sim", side_effect=AssertionError("answer-key read")), \
             patch.object(engine.schema, "load_gps", side_effect=AssertionError("GPS fixture read")), \
             patch.object(engine.schema, "World", side_effect=AssertionError("alarm world")), \
             patch.object(engine.schema, "build_db", side_effect=AssertionError("fixture generation")):
            with engine.Engine(cls.full) as e:
                e.step(e.end)
            # Poison every alarm/answer-only input; a second complete run must
            # remain identical without using those values even for IDs.
            raw = json.loads(_support.paths.LEGACY_ASSUMPTIONS.read_text(encoding="utf-8"))
            for key in ("scenarios", "scope_rule", "recall_clock", "notice", "systems"):
                raw[key] = {"forbidden": "not a plant-engine input"}
            assumptions = STAGE / "test-engine-assumptions.json"
            assumptions.write_text(json.dumps(raw), encoding="utf-8")
            try:
                with engine.Engine(cls.second, assumptions=assumptions) as e:
                    e.step(e.end)
            finally:
                assumptions.unlink()
            with engine.Engine(cls.resumed) as e:
                # Day 30 of packing history, not day 30 of ripening warmup.
                cls.day30 = engine.at(e.pack_start + timedelta(days=30), 721)
                e.step(cls.day30)
                cls.mid_hash = digest(e.conn)
            _copy_with_state(cls.resumed, cls.mid)
            with engine.Engine(cls.resumed) as e:
                if digest(e.conn) != cls.mid_hash:
                    raise AssertionError("Opening the engine changed persisted state")
                e.step(PENDING_AT)
            _copy_with_state(cls.resumed, cls.pending)
            with engine.Engine(cls.resumed) as e:
                e.step(e.end)
        with _cws(cls.full) as c:
            cls.full_hash = digest(c)
            SWAB = c.execute("SELECT sample_id FROM lims_samples WHERE equipment_id='SL-3' "
                             "AND site='blade' AND t_taken='2026-11-01T10:30'").fetchone()[0]
            PACK = c.execute("SELECT sample_id FROM lims_samples WHERE sample_type='product' "
                             "AND lot_id='L263051A'").fetchone()[0]
        print("FULL_HISTORY_SHA256", cls.full_hash, flush=True)

    def tearDown(self):
        q.use_db()

    def test_01_two_full_runs_and_day30_restart_equal(self):
        for path in (self.second, self.resumed):
            with _cws(path) as c:
                self.assertEqual(self.full_hash, digest(c), str(path))
        print("PASS two full runs and day-30 close/reopen: every row, ID, queue and clock equal")

    def test_02_real_steps_do_not_write_future_records(self):
        with _cws(self.mid) as c:
            for table, columns in engine.schema.REC_COLS.items():
                for col in columns:
                    self.assertEqual(0, c.execute("SELECT COUNT(*) FROM %s WHERE %s>?" % (table, col),
                                                  (self.day30,)).fetchone()[0], (table, col))
            for table in engine.schema.L2:
                self.assertEqual(0, c.execute("SELECT COUNT(*) FROM " + table + " WHERE t_recorded>?",
                                              (self.day30,)).fetchone()[0])
            self.assertEqual(0, c.execute("SELECT COUNT(*) FROM mes_pack_runs WHERE t_start>?",
                                          (self.day30,)).fetchone()[0])
            self.assertGreater(c.execute("SELECT COUNT(*) FROM mes_pack_runs WHERE t_end IS NULL").fetchone()[0], 0)
            self.assertGreater(c.execute("SELECT COUNT(*) FROM engine_queue WHERE t_due>?",
                                         (self.day30,)).fetchone()[0], 0)
        q.use_db(self.mid)
        mid_rows = {t: q._visible(t, self.day30) for t in q.TRK_TABLES}
        q.use_db(self.full)
        for table, rows in mid_rows.items():
            self.assertEqual(rows, q._visible(table, self.day30), table)
        print("PASS day30 source/tracking contain due transitions only; historical tracking facts and IDs stable")

    def test_03_no_alarm_hold_case_decision(self):
        q.use_db(self.full)
        findings = rules.detect(END)
        self.assertGreaterEqual(len(findings), 3)
        self.assertTrue(all(x["classification"] == "finding" for x in findings))
        with _cws(self.full) as c:
            for table in ("mes_production_holds", "erp_stock_status") + tuple(t for t in engine.schema.L1 if t.startswith("qms_")):
                self.assertEqual(0, c.execute("SELECT COUNT(*) FROM " + table).fetchone()[0], table)
            self.assertEqual(0, c.execute("SELECT COUNT(*) FROM trk_events WHERE event_type IN "
                "('hold','production_hold','case_opened','decision_signed')").fetchone()[0])
            self.assertEqual(0, c.execute("SELECT COUNT(*) FROM lims_results r JOIN lims_samples s USING(sample_id) "
                "WHERE (r.result='detected' OR r.listeria_spp='detected') "
                "AND (s.zone=1 OR s.sample_type='product')").fetchone()[0])
            cleared = c.execute("SELECT r.sample_id,r.t_recorded FROM lims_results r "
                               "JOIN lims_samples s USING(sample_id) WHERE r.stage='presumptive' "
                               "AND s.zone=2").fetchone()
        self.assertIsNotNone(cleared)
        self.assertIn(cleared[0], [f["sample_id"] for f in rules.detect(cleared[1])])
        self.assertNotIn(cleared[0], [f["sample_id"] for f in rules.detect(END)])
        self.assertEqual([], rules.scope(None, END)["affected"])

    def test_04_pending_sample_contract_and_end_waiting(self):
        evidence = []
        with _cws(self.pending) as c:
            for sid, when, typ, eq, lot in (
                (SWAB, "2026-11-01T10:30", "environmental swab", "SL-3", "L263053A"),
                (PACK, "2026-11-01T13:30", "product", None, "L263051A"),
            ):
                row = c.execute("SELECT sample_type,equipment_id,lot_id,t_taken FROM lims_samples "
                                "WHERE sample_id=?", (sid,)).fetchone()
                self.assertEqual((typ, eq, lot, when), row)
                self.assertEqual(0, c.execute("SELECT COUNT(*) FROM lims_results WHERE sample_id=?", (sid,)).fetchone()[0])
                queued = c.execute("SELECT t_due FROM engine_queue WHERE kind='row' AND payload LIKE ? ORDER BY t_due",
                                   ('%"sample_id":"' + sid + '"%',)).fetchall()
                self.assertTrue(queued)
                self.assertTrue(all(r[0] > PENDING_AT for r in queued))
                evidence.append(dict(sample_id=sid, t_taken=when, waiting_at=PENDING_AT, normal_report_due=queued[0][0]))
        with _cws(self.full) as c:
            count = c.execute("SELECT COUNT(*) FROM lims_samples s WHERE NOT EXISTS "
                              "(SELECT 1 FROM lims_results r WHERE r.sample_id=s.sample_id)").fetchone()[0]
            self.assertGreater(count, 0)
        print("PENDING_SAMPLES", json.dumps(evidence), "END_WAITING", count)

    def test_05_existing_applicable_query_selfchecks(self):
        q.use_db(self.full)
        failures = []

        def line(name, ok, detail=""):
            print(("PASS " if ok else "FAIL ") + name)
            if not ok:
                failures.append((name, detail))

        times = ("2026-11-03T14:00", PENDING_AT, END)
        traced = {t: q.trace_lot("L263053A", t) for t in times}
        mids = [u["make_lot"] for u in traced[END]["upstream"]]
        self.assertEqual(3, len(mids))
        q._checks_pasteur(line, traced, "L263053A", mids)
        _checks_findings_2b(q, line)
        q._readonly(line, self.full, lambda: q.mes_runs("LN-3", "2026-11-01", "2026-11-03", END))
        # _readonly and the query self-check helpers select databases internally.
        q.use_db(self.full)
        self.assertEqual([], failures)
        # These checks cannot use fixture alarm IDs, cut-short cleans or case data.
        for t, tr in traced.items():
            self.assertTrue(tr["pallets"])
            self.assertTrue(tr["deliveries"])
            self.assertEqual(len(tr["deliveries"]), len(tr["transport"]))
            self.assertTrue(all(x["temperature_in_range"] for x in tr["transport"] if x["temperature"]))
            self.assertTrue(all(x["t_recorded"] <= t for x in q._visible("trk_events", t)))
        early = q.trace_lot("L263053A", "2026-10-31T23:59")
        self.assertFalse(early["run"])
        self.assertEqual([], q.qms_cases(END))
        self.assertEqual([], q.qms_decisions(None, END))
        self.assertEqual([], q.qms_notices(None, END))

    def test_06_volumes_and_all_five_lines_to_end(self):
        values = {name: metrics(path) for name, path in (
            ("engine", self.full), ("fixture_A", _support.paths.RECORDS_A),
            ("fixture_C", _support.paths.RECORDS_C))}
        for field in ("lots_per_day", "pallets_per_shipped_lot", "deliveries_per_day"):
            ratio = values["engine"][field] / values["fixture_A"][field]
            self.assertGreater(ratio, .8, (field, values))
            self.assertLess(ratio, 1.25, (field, values))
        with _cws(self.full) as c:
            got = c.execute("SELECT line_id,t_start,t_end FROM mes_pack_runs WHERE lot_id LIKE 'L26310%B' "
                            "ORDER BY line_id").fetchall()
            self.assertEqual(5, len(got))
            self.assertTrue(all(row[2] is None for row in got))
            self.assertEqual(5, c.execute("SELECT COUNT(*) FROM trk_equipment").fetchone()[0])
            self.assertEqual(24, c.execute("SELECT COUNT(*) FROM mes_make_orders WHERE substr(t_start,1,10)='2026-11-06'").fetchone()[0])
            self.assertEqual(0, c.execute("SELECT COUNT(*) FROM mes_pack_runs m WHERE substr(m.t_start,1,10)<'2026-11-06' "
                "AND m.packs<>COALESCE((SELECT SUM(packs) FROM wms_pallets w WHERE w.lot_id=m.lot_id),0)").fetchone()[0])
            self.assertEqual(0, c.execute("SELECT COUNT(*) FROM mc_tanker_runs m WHERE "
                "m.litres<>COALESCE((SELECT SUM(litres) FROM mc_farm_pickups p WHERE p.run_id=m.run_id),0)").fetchone()[0])
            self.assertEqual(0, c.execute("SELECT COUNT(*) FROM mes_pasteurisation a JOIN mes_pasteurisation b "
                "ON a.pasteuriser_id=b.pasteuriser_id AND a.record_id<b.record_id "
                "AND a.t_start<b.t_end AND b.t_start<a.t_end").fetchone()[0])
            self.assertLessEqual(c.execute("SELECT MAX(n) FROM (SELECT COUNT(*) n FROM wms_pallets GROUP BY truck_id)").fetchone()[0], 33)
        print("VOLUME_COMPARISON", json.dumps(values, sort_keys=True))

    def test_07_temporary_source_hold_sync_and_rule_bound(self):
        _copy_with_state(self.pending, self.action)
        with engine.Engine(self.action) as e:
            # Only a temporary run receives this external result and signed stop.
            with e.conn:
                sample = e.conn.execute("SELECT * FROM lims_samples WHERE sample_id=?", (SWAB,)).fetchone()
                self.assertIsNotNone(sample)
                e._put("lims_results", dict(result_id="EXTERNAL/v1", report_id="EXTERNAL", version=1,
                    sample_id=SWAB, stage="presumptive", result="detected", listeria_spp="detected",
                    t_issued=PENDING_AT, t_recorded=PENDING_AT, supersedes=None))
                e._put("mes_production_holds", dict(hold_id="TEST-HALL-STOP", target_type="hall",
                    target_id="HALL-B", t_start="2026-11-03T15:10", t_recorded="2026-11-03T15:20",
                    who="Synthetic production manager", reason="Focused verification only"))
            e.step("2026-11-03T15:30")
        q.use_db(self.action)
        trigger = next(x for x in rules.detect(PENDING_AT) if x["classification"] == "alarm")
        before = rules.scope(trigger, "2026-11-03T15:19")
        after = rules.scope(trigger, "2026-11-03T15:30")
        self.assertEqual("2026-11-03T15:19", before["windows"][0]["to"])
        self.assertEqual("2026-11-03T15:10", after["windows"][0]["to"])
        events = q._visible("trk_events", "2026-11-03T15:30", "event_type='production_hold'")
        self.assertEqual(1, len(events))
        self.assertEqual("TEST-HALL-STOP", events[0]["source_record_id"])
        self.assertEqual("Synthetic production manager", events[0]["detail"]["who"])
        with _cws(self.full) as c:
            self.assertEqual(self.full_hash, digest(c))
        print("PASS temporary source production hold projects to tracking; delayed recording bounds scope, built history unchanged")

    def test_08_configuration_no_scenario_coupling_and_atomic_failure(self):
        # A changed seed/config must not silently resume another plant's queue.
        with self.assertRaises(ValueError):
            engine.Engine(self.full, seed=13)
        _copy_with_state(self.mid, self.failure)
        with engine.Engine(self.failure) as e:
            before = digest(e.conn)
            with patch.object(engine.schema, "sync", side_effect=RuntimeError("test sync failure")):
                with self.assertRaises(RuntimeError):
                    e.step(engine.plus(self.day30, 1440))
            self.assertEqual(before, digest(e.conn))
            with self.assertRaises(ValueError):
                e.step("2026-01-01T00:00")
            with self.assertRaises(ValueError):
                e.step("2026-11-06T18:00:01")
            with self.assertRaises(ValueError):
                e.step("2026-11-06T18:00+01:00")
        print("PASS wrong-config/rewind refusal and atomic failed-step rollback")

    def test_09_fixture_sample_ids_and_all_references(self):
        for path in (self.mid, self.pending, self.full):
            with _cws(path) as c:
                samples = {r[0] for r in c.execute("SELECT sample_id FROM lims_samples")}
                allocated = set(samples)
                for (payload,) in c.execute("SELECT payload FROM engine_queue WHERE kind='row'"):
                    table, row, _, _ = json.loads(payload)
                    if table == "lims_samples":
                        allocated.add(row["sample_id"])
                    if "sample_id" in row:
                        self.assertRegex(row["sample_id"], r"^S-26-\d{4,}$")
                    self.assertNotRegex(payload, r"PRD/|ENV/")
                self.assertTrue(all(re.fullmatch(r"S-26-\d{4,}", sid) for sid in allocated))
                sequence = int(c.execute("SELECT value FROM engine_state "
                                         "WHERE key='sample_sequence'").fetchone()[0])
                self.assertEqual(set(range(1, sequence + 1)), {int(s.rsplit("-", 1)[1]) for s in allocated})
                for table in ("lims_submissions", "lims_results"):
                    self.assertEqual(0, c.execute("SELECT COUNT(*) FROM " + table +
                        " r LEFT JOIN lims_samples s USING(sample_id) WHERE s.sample_id IS NULL").fetchone()[0])
                for table in q.TRK_TABLES:
                    for row in c.execute("SELECT * FROM " + table):
                        self.assertNotRegex(json.dumps(row), r"PRD/|ENV/")
                tracked = {r[0] for r in c.execute(
                    "SELECT subject_id FROM trk_events WHERE subject_type='sample'")}
                self.assertEqual(samples, tracked)
                evidence = {r[0] for r in c.execute(
                    "SELECT json_extract(detail,'$.sample') FROM trk_evidence "
                    "WHERE source_table='lims_results'")}
                self.assertTrue(evidence <= samples)
                q.use_db(path)
                t = c.execute("SELECT value FROM engine_state WHERE key='moment'").fetchone()[0]
                for sid in (SWAB, PACK):
                    actual = q.lims_results(sid, t)
                    self.assertEqual(q.lims_results("REP/" + sid, t), actual)
                    if path == self.full:
                        self.assertTrue(actual)
        print("PASS fixture-format sample IDs; source, queue and tracking references; sample/report lookup parity")


if __name__ == "__main__":
    unittest.main(verbosity=2)
