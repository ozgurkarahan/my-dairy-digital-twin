"""Engine-only action acceptance; all disposable databases stay in this folder."""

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
from datetime import date
import gc
import hashlib
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support
STAGE = _support.out("engactions")   # everything this suite writes (disposable plant copies)
import twin_engine as engine
import query_records as query

BUILT = _support.paths.HISTORY
# Review fixes (15 Nov 2026): history rebuilt (deep cleans record the surface
# hygiene test). Was bcc2edabf0bbc519134a87970d3a4f79f12322e75cc2954a1638329791348f45.
FROZEN_HASH = "558907836bef86143b80d4f0d78664f4afc2e3dbdc8115bd8a611605442895e7"
DAY = date(2026, 11, 3)
EARLY = "2026-11-03T05:30"
NOON = "2026-11-03T12:00"
END = "2026-11-05T12:00"


class EngineActionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.paths = []
        cls.before = hashlib.sha256(BUILT.read_bytes()).hexdigest()
        if cls.before != FROZEN_HASH:
            raise AssertionError("Unexpected frozen history hash")
        cls.seed = STAGE / "engine-actions-seed.sqlite"
        cls.paths.append(cls.seed)
        cls.seed.unlink(missing_ok=True)
        with engine.Engine(cls.seed, days=2) as plant:
            plant.step(EARLY)
        cls.baseline = STAGE / "engine-actions-baseline.sqlite"
        cls.paths.append(cls.baseline)
        _copy_with_state(cls.seed, cls.baseline)
        with engine.Engine(cls.baseline, days=2) as plant:
            plant.step(END)

    @classmethod
    def tearDownClass(cls):
        gc.collect()
        for path in cls.paths:
            path.unlink(missing_ok=True)
        if hashlib.sha256(BUILT.read_bytes()).hexdigest() != cls.before:
            raise AssertionError("Frozen history changed")
        print("FROZEN_HISTORY_SHA256", cls.before)
        print("DISPOSABLE_DATABASES_REMOVED", len(cls.paths))

    def plant(self):
        path = STAGE / (self._testMethodName + ".sqlite")
        self.paths.append(path)
        _copy_with_state(self.seed, path)
        return engine.Engine(path, days=2)

    def stop(self, plant, typ, target, when):
        plant._put("mes_production_holds", dict(
            hold_id="ACTION/STOP", target_type=typ, target_id=target,
            t_start=when, t_recorded=when, who="Synthetic signer | production manager",
            reason="Engine acceptance"))
        plant.conn.commit()
        plant.step(when)

    def stock(self, plant, lid, status, when):
        number = plant.conn.execute("SELECT COUNT(*) FROM erp_stock_status").fetchone()[0] + 1
        packs = plant.conn.execute(
            "SELECT packs-COALESCE((SELECT SUM(packs) FROM wms_pallets w WHERE w.lot_id=p.lot_id),0) "
            "FROM mes_pack_runs p WHERE lot_id=?", (lid,)).fetchone()[0]
        plant._put("erp_stock_status", dict(
            status_id="ACTION/STOCK/%d" % number, lot_id=lid, status=status,
            packs=packs,
            set_by_role="Synthetic signer | quality manager | decision/action-%d" % number,
            reason="Engine acceptance", t_effective=when, t_recorded=when,
            decision_id="action-%d" % number))
        plant.conn.commit()
        plant.step(when)

    def assert_stopped(self, typ, target, when):
        column = "line_id" if typ == "line" else "hall"
        source_target = target.removeprefix("HALL-") if typ == "hall" else target
        with self.plant() as plant:
            plant.step(when)
            before = plant.conn.execute(
                "SELECT lot_id FROM mes_pack_runs WHERE " + column + "=? AND t_end IS NULL",
                (source_target,)).fetchall()
            self.stop(plant, typ, target, when)
            plant.step(END)
            self.assertEqual(0, plant.conn.execute(
                "SELECT COUNT(*) FROM mes_pack_runs WHERE " + column + "=? AND (t_start>=? OR t_end>?)",
                (source_target, when, when)).fetchone()[0])
            self.assertEqual(1, plant.conn.execute("SELECT COUNT(*) FROM mes_production_holds").fetchone()[0])
            self.assertEqual(1, plant.conn.execute(
                "SELECT COUNT(*) FROM trk_events WHERE source_table='mes_production_holds'").fetchone()[0])
            for (lid,) in before:
                row = plant.conn.execute(
                    "SELECT t_end,packs FROM mes_pack_runs WHERE lot_id=?", (lid,)).fetchone()
                self.assertEqual(when, row[0])
                with _cws(self.baseline) as baseline:
                    full = baseline.execute("SELECT packs FROM mes_pack_runs WHERE lot_id=?", (lid,)).fetchone()[0]
                self.assertGreater(row[1], 0)
                self.assertLess(row[1], full)
                self.assertEqual(row[1], plant.conn.execute(
                    "SELECT SUM(qty) FROM wms_stock_moves WHERE lot_id=? AND move_type='put_away'",
                    (lid,)).fetchone()[0])
                self.assertEqual(row[1], plant.conn.execute(
                    "SELECT SUM(packs) FROM wms_pallets WHERE lot_id=?", (lid,)).fetchone()[0])
            with _cws(self.baseline) as baseline:
                expected = baseline.execute(
                    "SELECT * FROM mes_pack_runs WHERE " + column + "<>? ORDER BY lot_id", (source_target,)).fetchall()
            actual = plant.conn.execute(
                "SELECT * FROM mes_pack_runs WHERE " + column + "<>? ORDER BY lot_id", (source_target,)).fetchall()
            self.assertEqual(expected, actual)
            print("STOP", typ, target, when, "cut_lots", len(before), "unaffected_runs", len(actual))

    def test_stop_current_line(self):
        self.assert_stopped("line", "LN-3", NOON)

    def test_stop_current_hall(self):
        self.assert_stopped("hall", "HALL-B", NOON)

    def test_stop_future_line(self):
        self.assert_stopped("line", "LN-3", EARLY)

    def test_stop_future_hall(self):
        self.assert_stopped("hall", "HALL-B", EARLY)

    def test_hold_and_block_suppress_loading_and_departure(self):
        for status in ("hold", "blocked"):
            with self.subTest(status=status), self.plant() as plant:
                plant.step("2026-11-03T15:00")
                lid = engine.lot_id(DAY, 3, "A")
                self.stock(plant, lid, status, "2026-11-03T15:00")
                plant.step("2026-11-04T12:00")
                self.assertEqual(0, plant.conn.execute(
                    "SELECT COUNT(*) FROM wms_pallets WHERE lot_id=?", (lid,)).fetchone()[0])
                self.assertEqual(0, plant.conn.execute(
                    "SELECT COUNT(*) FROM wms_stock_moves WHERE lot_id=? AND move_type='load'", (lid,)).fetchone()[0])
                self.assertEqual(0, plant.conn.execute(
                    "SELECT COUNT(*) FROM erp_delivery_lines WHERE lot_id=?", (lid,)).fetchone()[0])
                plant.step(END)
                with _cws(self.baseline) as baseline:
                    unaffected = baseline.execute(
                        "SELECT * FROM wms_pallets WHERE lot_id<>? ORDER BY pallet_id", (lid,)).fetchall()
                self.assertEqual(unaffected, plant.conn.execute(
                    "SELECT * FROM wms_pallets WHERE lot_id<>? ORDER BY pallet_id", (lid,)).fetchall())
                fact = plant.conn.execute(
                    "SELECT value,detail FROM trk_evidence WHERE source_table='erp_stock_status'").fetchone()
                self.assertEqual(status, fact[0])
                self.assertIn("Synthetic signer | quality manager", fact[1])

    def test_release_missed_dispatch_next_morning_no_duplicates(self):
        with self.plant() as plant:
            plant.step("2026-11-03T15:00")
            lid = engine.lot_id(DAY, 3, "A")
            self.stock(plant, lid, "blocked", "2026-11-03T15:00")
            plant.step("2026-11-04T12:00")
            self.stock(plant, lid, "released", "2026-11-04T12:00")
            plant.step("2026-11-05T12:00")
            packs = plant.conn.execute("SELECT packs FROM mes_pack_runs WHERE lot_id=?", (lid,)).fetchone()[0]
            shipped, first = plant.conn.execute(
                "SELECT SUM(packs),MIN(t_recorded) FROM wms_pallets WHERE lot_id=?", (lid,)).fetchone()
            self.assertEqual(packs, shipped)
            self.assertTrue(first.startswith("2026-11-05"))
            plant.step("2026-11-06T12:00")
            self.assertEqual(packs, plant.conn.execute(
                "SELECT SUM(packs) FROM wms_pallets WHERE lot_id=?", (lid,)).fetchone()[0])
            self.assertEqual(2, plant.conn.execute("SELECT COUNT(*) FROM erp_stock_status").fetchone()[0])
            self.assertEqual(2, plant.conn.execute(
                "SELECT COUNT(*) FROM trk_events WHERE source_table='erp_stock_status'").fetchone()[0])
            print("RELEASE_NEXT_MORNING", lid, "packs", packs, "first_departure", first)

    def test_latest_effective_status_and_same_clock_release(self):
        with self.plant() as plant:
            plant.step("2026-11-03T15:00")
            lid = engine.lot_id(DAY, 3, "A")
            self.stock(plant, lid, "hold", "2026-11-03T15:00")
            self.stock(plant, lid, "blocked", "2026-11-03T15:00")
            self.stock(plant, lid, "released", "2026-11-03T15:00")
            before = plant.conn.execute(
                "SELECT * FROM trk_events WHERE source_table='erp_stock_status' ORDER BY row_id").fetchall()
            # A late-recorded, older-effective hold must not override release.
            plant._put("erp_stock_status", dict(status_id="LATE", lot_id=lid, status="hold",
                       t_effective="2026-11-03T14:00", t_recorded="2026-11-03T16:00"))
            plant.conn.commit()
            plant.step("2026-11-03T16:00")
            self.assertEqual(before, plant.conn.execute(
                "SELECT * FROM trk_events WHERE source_table='erp_stock_status' "
                "AND source_record_id<>'LATE' ORDER BY row_id").fetchall())
            plant.step("2026-11-04T12:00")
            self.assertGreater(plant.conn.execute(
                "SELECT SUM(packs) FROM wms_pallets WHERE lot_id=?", (lid,)).fetchone()[0], 0)

    def test_confirm_block_release_project_stock_deltas_and_pending_swab(self):
        with self.plant() as plant:
            when = "2026-11-03T15:00"
            plant.step(when)
            lid = engine.lot_id(DAY, 3, "A")
            for status in ("hold", "hold", "blocked", "released"):
                self.stock(plant, lid, status, when)
            projected = plant.conn.execute(
                "SELECT event_type,qty FROM trk_events WHERE source_table='erp_stock_status' "
                "ORDER BY source_record_id").fetchall()
            packs = plant.conn.execute("SELECT packs FROM mes_pack_runs WHERE lot_id=?", (lid,)).fetchone()[0]
            self.assertEqual([("hold", packs), ("hold", 0), ("hold", 0), ("release", packs)], projected)
            query.use_db(plant.path)
            try:
                status = query.lot_status(lid, when)
                self.assertEqual(0, status["stock"]["blocked"])
            finally:
                query.use_db()
            plant._put("lims_samples", dict(
                sample_id="ACTION/SWAB", programme="follow_up",
                sample_type="environmental swab", equipment_id="SL-3", site="blade", zone=1,
                organism_target="Listeria monocytogenes",
                sampler_role="Synthetic signer | quality manager", t_taken=when, t_recorded=when))
            plant.conn.commit()
            plant.step(when)
            plant.step(END)
            self.assertEqual(1, plant.conn.execute(
                "SELECT COUNT(*) FROM trk_events WHERE source_table='lims_samples' "
                "AND source_record_id='ACTION/SWAB'").fetchone()[0])
            self.assertIn("Synthetic signer | quality manager", plant.conn.execute(
                "SELECT detail FROM trk_events WHERE source_table='lims_samples' "
                "AND source_record_id='ACTION/SWAB'").fetchone()[0])
            self.assertEqual(0, plant.conn.execute(
                "SELECT COUNT(*) FROM lims_results WHERE sample_id='ACTION/SWAB'").fetchone()[0])

    def test_block_during_loading_and_shipped_pallets_not_repeated(self):
        with self.plant() as plant:
            plant.step("2026-11-04T03:30")
            lid = engine.lot_id(DAY, 3, "A")
            self.stock(plant, lid, "blocked", "2026-11-04T03:30")
            plant.step("2026-11-04T12:00")
            self.stock(plant, lid, "released", "2026-11-04T12:00")
            plant.step("2026-11-05T12:00")
            packs = plant.conn.execute("SELECT packs FROM mes_pack_runs WHERE lot_id=?", (lid,)).fetchone()[0]
            self.assertEqual(packs, plant.conn.execute(
                "SELECT SUM(packs) FROM wms_pallets WHERE lot_id=?", (lid,)).fetchone()[0])

    def test_release_after_partial_shipment_does_not_duplicate_departed_pallets(self):
        with self.plant() as plant:
            plant.step("2026-11-04T05:39")
            lid = engine.lot_id(DAY, 3, "A")
            departed = plant.conn.execute(
                "SELECT * FROM wms_pallets WHERE lot_id=? ORDER BY pallet_id", (lid,)).fetchall()
            packs = plant.conn.execute("SELECT packs FROM mes_pack_runs WHERE lot_id=?", (lid,)).fetchone()[0]
            self.assertTrue(departed)
            self.assertLess(sum(row[2] for row in departed), packs)
            self.stock(plant, lid, "blocked", "2026-11-04T05:39")
            plant.step("2026-11-04T12:00")
            self.assertEqual(departed, plant.conn.execute(
                "SELECT * FROM wms_pallets WHERE lot_id=? ORDER BY pallet_id", (lid,)).fetchall())
            self.stock(plant, lid, "released", "2026-11-04T12:00")
            plant.step("2026-11-06T12:00")
            self.assertEqual(packs, plant.conn.execute(
                "SELECT SUM(packs) FROM wms_pallets WHERE lot_id=?", (lid,)).fetchone()[0])
            print("PARTIAL_SHIPMENT_RELEASE", lid, "already_departed_packs",
                  sum(row[2] for row in departed), "total_shipped_packs", packs)
            plant.step("2026-11-06T12:00")
            self.assertEqual(packs, plant.conn.execute(
                "SELECT SUM(packs) FROM wms_pallets WHERE lot_id=?", (lid,)).fetchone()[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
