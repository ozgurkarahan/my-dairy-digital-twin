"""`moves` obeys "as of" on the published history exactly as on a run copy (lane W1, 16 November 2026).

The rule of the twin: an answer is built only from records visible at as_of. A run copy holds nothing later
than its clock, so `moves` on a fresh run created at a moment is what the records could say at that moment.
1. For fifteen moments over three days (night, early morning with tankers out, mid-morning with trucks out,
   afternoon, late evening) `moves` on the history equals, item for item, `moves` on a fresh run created at
   that moment (for days=1, 2 and 4).
2. Every item of the history's answer is walked back to the database by its source_table and
   source_record_id: its record, and every field of it that the answer shows, was recorded at or before
   as_of; a time later than as_of is in the answer only where the item names it calculated or planned.
3. One of the runs advanced through four later moments still equals the history at each of them.

Creates fifteen runs under tests/_out/movesasof/runs (four at a time, each in its own process), reads the
history read-only. No server, no port.
"""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402

if __name__ == "__main__" and len(sys.argv) == 4 and sys.argv[1] == "--create":
    import twin_server
    twin_server.write("runs", {"run": sys.argv[2], "as_of": sys.argv[3]})
    sys.exit(0)

import twin_server as server  # noqa: E402
import twin_state  # noqa: E402

MOMENTS = (
    "2026-09-17T01:30", "2026-09-17T04:10", "2026-09-17T06:30", "2026-09-17T08:40", "2026-09-17T22:30",
    "2026-10-27T03:20", "2026-10-27T05:30", "2026-10-27T07:30", "2026-10-27T14:30", "2026-10-27T23:30",
    "2026-11-03T01:30", "2026-11-03T05:30", "2026-11-03T08:40", "2026-11-03T11:00", "2026-11-03T22:30",
)
ADVANCE_FROM, ADVANCE_TO = "2026-11-03T01:30", ("2026-11-03T04:10", "2026-11-03T06:30", "2026-11-03T09:30",
                                                 "2026-11-04T00:10")
DAYS = ("1", "2", "4")
STAGE = _support.OUT_ROOT / "movesasof"


def name_of(at):
    return "w1-" + at.replace(":", "").replace("-", "").replace("T", "-")


def read(at, days, run=None):
    params = {"as_of": at, "days": days}
    if run:
        params["run"] = run
    return server.answer("moves", params)["data"]


class MovesAsOf(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.runs = STAGE / "runs"
        shutil.rmtree(cls.runs, ignore_errors=True)
        cls.runs.mkdir(parents=True)
        env = dict(os.environ, TWIN_RUNS=str(cls.runs))

        def create(at):
            return subprocess.run([sys.executable, "-B", str(Path(__file__).resolve()), "--create", name_of(at), at],
                                  cwd=str(_support.ROOT), env=env, capture_output=True, text=True)

        with ThreadPoolExecutor(4) as pool:
            done = list(pool.map(create, MOMENTS))
        bad = [(at, d.stderr[-400:]) for at, d in zip(MOMENTS, done) if d.returncode]
        if bad:
            raise AssertionError("runs not created: %r" % bad)
        cls.kept, twin_state.RUNS = twin_state.RUNS, cls.runs
        cls.db = sqlite3.connect("file:%s?mode=ro" % _support.paths.HISTORY.as_posix(), uri=True)
        cls.db.row_factory = sqlite3.Row

    @classmethod
    def tearDownClass(cls):
        twin_state.RUNS = cls.kept
        cls.db.close()

    def test_1_history_equals_a_fresh_run_at_fifteen_moments(self):
        seen = {"open": 0, "unloading": 0, "planned_depart": 0, "planned_arrive": 0, "delivered": 0, "runs": 0}
        for at in MOMENTS:
            for days in DAYS:
                with self.subTest(as_of=at, days=days):
                    history, run = read(at, days), read(at, days, name_of(at))
                    self.assertEqual(history, run)
            for r in history["tanker_runs"]:
                seen["runs"] += 1
                seen["open"] += bool(r.get("open"))
                seen["unloading"] += "t_unload_end_calculated" in r
            for t in history["trucks"]:
                seen["planned_depart"] += "t_depart" in t.get("planned", ())
                seen["planned_arrive"] += "t_arrive" in t.get("planned", ())
                seen["delivered"] += bool(t["t_unload_end"])
        print("situations met over the moments (days=4):", seen)
        # the comparison is not empty: each kind of half-recorded trip was met
        self.assertTrue(all(seen.values()), seen)

    def test_2_nothing_in_the_history_answer_is_recorded_after_as_of(self):
        db, walked = self.db, 0

        def row(table, key, record_id):
            found = db.execute("SELECT * FROM %s WHERE %s=?" % (table, key), (record_id,)).fetchone()
            self.assertIsNotNone(found, (table, record_id))
            return found

        for at in MOMENTS:
            data = read(at, "4")
            for r in data["tanker_runs"]:
                where = (at, r["run_id"])
                calculated = set((r.get("calculated") or {}).get("fields", ()))
                for s in r["stops"]:
                    self.assertEqual(s["source_table"], "mc_farm_pickups", where)
                    p = row("mc_farm_pickups", "pickup_id", s["source_record_id"])
                    self.assertLessEqual(p["t_recorded"], at, where)
                    self.assertEqual((s["t_pickup"], s["litres"], s["temp_c"]), (p["t_pickup"], p["litres"], p["temp_c"]))
                    walked += 1
                if r["source_table"] == "mc_farm_pickups":       # known only by its pickups
                    self.assertLessEqual(row("mc_farm_pickups", "pickup_id", r["source_record_id"])["t_recorded"], at, where)
                    self.assertTrue(r["open"] and {"t_depart", "t_arrive"} <= calculated, where)
                    own = db.execute("SELECT t_recorded_start FROM mc_tanker_runs WHERE run_id=?", (r["run_id"],)).fetchone()
                    self.assertTrue(own is None or own[0] > at, where)   # its own row is not yet recorded
                    self.assertIsNone(r["litres"], where)
                    self.assertIsNone(r["bay"], where)
                else:
                    self.assertEqual(r["source_table"], "mc_tanker_runs", where)
                    own = row("mc_tanker_runs", "run_id", r["source_record_id"])
                    self.assertLessEqual(own["t_recorded_start"], at, where)
                    self.assertEqual((r["t_depart"], r["t_arrive"], r["bay"]), (own["t_depart"], own["t_arrive"], own["bay"]))
                    if own["t_recorded_end"] <= at:
                        self.assertEqual((r["litres"], r["t_unload_end"]), (own["litres"], own["t_unload_end"]), where)
                    else:
                        self.assertEqual((r["litres"], r["t_unload_end"]), (None, None), where)
                        self.assertIn("t_unload_end_calculated", calculated, where)
                for key, value in r.items():
                    if key.startswith("t_") and value and key not in calculated:
                        self.assertLessEqual(value, at, (where, key))
                walked += 1
            for t in data["trucks"]:
                where = (at, t["truck_id"])
                planned = set(t.get("planned", ()))
                self.assertEqual(t["source_table"], "tms_shipments", where)
                ship = row("tms_shipments", "shipment_id", t["source_record_id"])
                stop = row("tms_stops", "shipment_id", t["source_record_id"])
                self.assertLessEqual(ship["t_recorded_plan"], at, where)
                self.assertLessEqual(stop["t_recorded_plan"], at, where)
                if ship["t_recorded_depart"] and ship["t_recorded_depart"] <= at:
                    self.assertEqual(t["t_depart"], ship["t_depart"], where)
                    self.assertNotIn("t_depart", planned, where)
                else:
                    self.assertEqual(t["t_depart"], ship["t_planned_depart"], where)
                    self.assertIn("t_depart", planned, where)
                if stop["t_recorded_arrive"] and stop["t_recorded_arrive"] <= at:
                    self.assertEqual(t["t_arrive"], stop["t_arrive"], where)
                    self.assertNotIn("t_arrive", planned, where)
                else:
                    self.assertEqual(t["t_arrive"], stop["t_planned_arrive"], where)
                    self.assertIn("t_arrive", planned, where)
                if stop["t_recorded_end"] and stop["t_recorded_end"] <= at:
                    self.assertEqual(t["t_unload_end"], stop["t_unload_end"], where)
                else:
                    self.assertIsNone(t["t_unload_end"], where)
                on = db.execute("SELECT COUNT(*),COALESCE(SUM(packs),0),COUNT(DISTINCT lot_id) FROM wms_pallets "
                                "WHERE truck_id=? AND t_recorded<=?", (t["truck_id"], at)).fetchone()
                self.assertEqual((t["pallets"], t["packs"], len(t["lots"])), tuple(on), where)
                for key, value in t.items():
                    if key.startswith("t_") and value and key not in planned:
                        self.assertLessEqual(value, at, (where, key))
                walked += 1
            # and nothing visible is left out: every tanker run and truck of the window recorded by as_of is there
            first = db.execute("SELECT date(?, '-3 days')", (at[:10],)).fetchone()[0]
            runs = {r[0] for r in db.execute(
                "SELECT run_id FROM mc_tanker_runs WHERE t_recorded_start<=? AND substr(t_depart,1,10) BETWEEN ? AND ? "
                "UNION SELECT run_id FROM mc_farm_pickups WHERE t_recorded<=? AND substr(t_pickup,1,10) BETWEEN ? AND ?",
                (at, first, at[:10], at, first, at[:10]))}
            self.assertEqual({r["run_id"] for r in data["tanker_runs"]}, runs, at)
            ships = {r[0] for r in db.execute(
                "SELECT shipment_id FROM tms_shipments WHERE t_recorded_plan<=? AND substr(CASE WHEN t_recorded_depart<=? "
                "THEN t_depart ELSE t_planned_depart END,1,10) BETWEEN ? AND ?", (at, at, first, at[:10]))}
            self.assertEqual({t["truck_id"] for t in data["trucks"]}, ships, at)
        print("items walked back to the database:", walked)
        self.assertGreater(walked, 500)

    def test_3_a_run_advanced_to_later_moments_still_equals_the_history(self):
        run = name_of(ADVANCE_FROM)
        for at in ADVANCE_TO:
            server.write("advance", {"run": run, "as_of": at})
            with self.subTest(as_of=at):
                self.assertEqual(read(at, "4"), read(at, "4", run))


if __name__ == "__main__":
    unittest.main(verbosity=2)
