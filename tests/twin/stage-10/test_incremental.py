"""Stage 10: tracking updated by what a step wrote must equal the full rebuild.

The engine no longer rebuilds the tracking tables at the end of every step. It re-projects the source
records written since the last projection (twin_engine.Engine._sync_touched) and falls back to the full
rebuild (Engine._sync, unchanged, the reference) whenever it cannot be sure.

THE RULE THIS SUITE HOLDS THE ENGINE TO (the oracle; never loosen it)

1. After every engine step, each of the ten tracking tables (trk_lots, trk_links, trk_events,
   trk_evidence, trk_deliveries, trk_dictionary, trk_equipment, trk_parties, trk_farms, trk_pallets)
   equals what the full rebuild gives on a copy of the same source records: every column, every row,
   and the same number of copies of every row (rows are compared with their counts, because a set
   comparison would not see a duplicate and trk_dictionary has no key).
2. The server writes source rows of its own after its step (the lab result of an intake, the
   own-stock holds of a case, the record of a decision). It writes no tracking row: the engine
   projects those records in the same transaction (twin_server._project). So rule 1 also holds
   RIGHT AFTER a server action, before any further step, and no record is left pending in the
   plant state (keys ``touched:<table>:<record>``).
   (Until 16 November 2026 the server wrote tracking rows of its own there, which the next step
   replaced; an answer at the clock of an intake then changed when the run advanced. The as-of
   rule that this broke is held by tests/twin/asof/test_asof_stable.py.)

Two plants are used: a small one (two days of packing; the rebuild takes about a second, so every
step is checked) driven through the engine, and the published history driven through the server
(one or two checks per test: one check costs one full rebuild).
"""
from contextlib import closing
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402

STAGE = _support.out("incremental")   # everything this suite writes
import twin_engine as engine  # noqa: E402
import query_records as q  # noqa: E402
import twin_server as server  # noqa: E402
import twin_state  # noqa: E402

LIMIT = 60.0   # seconds a single test may take


def plus(at, minutes):
    return (datetime.fromisoformat(at) + timedelta(minutes=minutes)).isoformat(timespec="minutes")


def difference(path, days=90):
    """{table: rows} where the run's tracking differs from the full rebuild of the same source records.

    A row is all its columns plus a count: positive when the run holds that many more copies of the
    row than the rebuild, negative when it holds fewer. Empty means equal. The rebuild runs on a copy.
    """
    path = Path(path)
    work = Path(tempfile.mkdtemp(prefix="oracle-", dir=STAGE))
    ref = work / "ref.sqlite"
    shutil.copyfile(path, ref)
    shutil.copyfile(engine.state_path(path), engine.state_path(ref))
    out = {}
    try:
        with engine.Engine(ref, days=days) as plant:
            conn = plant.conn
            conn.execute("PRAGMA journal_mode=OFF")
            conn.execute("PRAGMA synchronous=OFF")
            with plant._transaction():
                plant._sync()                      # the reference
            conn.execute("ATTACH DATABASE ? AS run", (str(path),))
            try:
                for table in engine.TRACKING:
                    columns = [row[1] for row in conn.execute("PRAGMA main.table_info(%s)" % table)]
                    if columns != [row[1] for row in conn.execute("PRAGMA run.table_info(%s)" % table)]:
                        out[table] = [("the columns differ",)]
                        continue
                    names = ",".join(columns)
                    rows = conn.execute(
                        "SELECT %s,SUM(side) FROM (SELECT %s,1 AS side FROM run.%s UNION ALL "
                        "SELECT %s,-1 AS side FROM main.%s) GROUP BY %s HAVING SUM(side)<>0"
                        % (names, names, table, names, table, names)).fetchall()
                    if rows:
                        out[table] = rows
            finally:
                conn.execute("DETACH DATABASE run")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return out


def pending(path):
    """The source records waiting to be projected: {(table, source_record_id)}."""
    with closing(sqlite3.connect(engine.state_path(path))) as conn:
        return {tuple(row[0].split(":", 2)[1:]) for row in conn.execute(
            "SELECT key FROM engine_state WHERE key>='touched:' AND key<'touched;'")}


def tracking_digest(path):
    h = hashlib.sha256()
    with closing(sqlite3.connect(path)) as conn:
        for table in engine.TRACKING:
            for row in conn.execute("SELECT * FROM %s ORDER BY 1,2,3,4,5,6" % table):
                h.update(repr(row).encode())
        h.update(repr(conn.execute("PRAGMA user_version").fetchone()).encode())
    return h.hexdigest()


def copy_plant(source, target):
    shutil.copyfile(source, target)
    shutil.copyfile(engine.state_path(source), engine.state_path(target))
    return target


class Timed(unittest.TestCase):
    def setUp(self):
        self._started = time.perf_counter()

    def tearDown(self):
        q.use_db()
        seconds = time.perf_counter() - self._started
        print("SECONDS %-52s %6.1f" % (self._testMethodName, seconds), flush=True)
        self.assertLess(seconds, LIMIT, "a test of this suite may not take over a minute")

    def describe(self, found):
        return json.dumps({t: [list(r) for r in rows[:4]] + ["%d row(s)" % len(rows)] for t, rows in found.items()})[:3000]


class SmallPlant(Timed):
    """Two days of packing, through the engine; the oracle after every step."""
    DAYS = 2
    START = "2026-11-03T05:00"
    LOT = "L263073A"    # line 3, shift A of 3 November

    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp(prefix="small-", dir=STAGE))
        cls.seed = cls.folder / "seed.sqlite"
        with engine.Engine(cls.seed, days=cls.DAYS) as plant:
            plant.step(cls.START)
            assert plant.projection["mode"] == "full", plant.projection
        cls.addClassCleanup(shutil.rmtree, cls.folder, True)

    def plant(self, source=None):
        self.path = copy_plant(source or self.seed, self.folder / (self._testMethodName + ".sqlite"))
        plant = engine.Engine(self.path, days=self.DAYS)
        self.addCleanup(plant.close)
        return plant

    def equal(self, label):
        found = difference(self.path, self.DAYS)
        self.assertEqual({}, found, "tracking differs from the rebuild after %s: %s" % (label, self.describe(found)))
        self.assertEqual(set(), pending(self.path), "records still pending after " + label)

    def stepped(self, plant, until, mode=None):
        plant.step(until)
        if mode:
            self.assertEqual(mode, plant.projection["mode"], (until, plant.projection))
        self.equal("the step to %s (%s)" % (until, plant.projection))

    def put(self, plant, table, row):
        plant._put(table, row)
        plant.conn.commit()

    def stock(self, plant, record, status, when, lot=None):
        lot = lot or self.LOT
        packs = plant.conn.execute("SELECT packs FROM mes_pack_runs WHERE lot_id=?", (lot,)).fetchone()[0]
        self.put(plant, "erp_stock_status", dict(
            status_id=record, lot_id=lot, status=status, packs=packs or 0, set_by_role="Synthetic signer | quality manager",
            reason="Stage 10", t_effective=when, t_recorded=when, decision_id=record))

    def test_01_steps_of_a_minute_an_hour_a_night_each_checked(self):
        plant = self.plant()
        modes = []
        for until in ("2026-11-03T05:01", "2026-11-03T05:02", "2026-11-03T06:00", "2026-11-03T06:01",
                      "2026-11-03T07:01", "2026-11-03T14:15", "2026-11-03T14:16", "2026-11-03T22:45",
                      "2026-11-04T00:00", "2026-11-04T00:01", "2026-11-04T06:00"):
            self.stepped(plant, until)
            modes.append(plant.projection["mode"])
        self.assertNotIn("full", modes, "a normal step of a minute, an hour or a night must not rebuild")
        self.assertIn("none", modes)
        self.assertIn("incremental", modes)
        print("    %d steps, modes:" % len(modes), {m: modes.count(m) for m in sorted(set(modes))}, flush=True)

    def test_02_hold_block_stop_release_swab(self):
        plant = self.plant()
        when = "2026-11-03T12:00"
        self.stepped(plant, when)
        self.stock(plant, "ACTION/1", "hold", when)
        self.stepped(plant, when, "incremental")
        self.stock(plant, "ACTION/2", "blocked", when)
        self.stepped(plant, when, "incremental")
        self.put(plant, "mes_production_holds", dict(hold_id="ACTION/STOP", target_type="line", target_id="LN-3",
                 t_start=when, t_recorded=when, who="Synthetic signer | production manager", reason="Stage 10"))
        self.stepped(plant, when, "incremental")
        self.assertEqual(when, plant.conn.execute(
            "SELECT t_end FROM mes_pack_runs WHERE lot_id=?", (self.LOT,)).fetchone()[0], "the stop cut the running lot")
        self.put(plant, "lims_samples", dict(sample_id="ACTION/SWAB", programme="follow_up", sample_type="environmental swab",
                 equipment_id="SL-3", site="blade", zone=1, organism_target="Listeria monocytogenes",
                 sampler_role="Synthetic signer | quality manager", t_taken=when, t_recorded=when))
        self.stepped(plant, when, "incremental")
        self.stepped(plant, "2026-11-03T13:00", "incremental")
        self.stock(plant, "ACTION/3", "released", "2026-11-03T13:00")
        self.stepped(plant, "2026-11-03T13:00", "incremental")
        self.stepped(plant, "2026-11-04T12:00", "incremental")     # the night's trucks, with and without the lot
        events = plant.conn.execute("SELECT event_type,COUNT(*) FROM trk_events WHERE source_table IN "
                                    "('erp_stock_status','mes_production_holds') GROUP BY 1 ORDER BY 1").fetchall()
        self.assertEqual([("hold", 2), ("production_hold", 1), ("release", 1)], [tuple(r) for r in events])

    def test_03_hold_written_by_another_connection(self):
        plant = self.plant()
        self.stepped(plant, "2026-11-03T12:00")
        with closing(sqlite3.connect(self.path)) as raw, raw:      # as stage-8 test_05 does: no engine, no triggers
            raw.execute("INSERT INTO erp_stock_status (status_id,lot_id,status,packs,reason,set_by_role,t_effective,t_recorded) "
                        "VALUES ('RAW/1',?,'hold',100,'raw','test','2026-11-03T12:00','2026-11-03T12:00')", (self.LOT,))
        self.assertEqual(set(), pending(self.path), "an unwatched connection leaves no pending key")
        self.stepped(plant, "2026-11-03T12:05", "incremental")
        self.assertEqual(1, plant.conn.execute(
            "SELECT COUNT(*) FROM trk_events WHERE source_record_id='RAW/1' AND event_type='hold'").fetchone()[0])

    def test_04_every_fallback_rebuilds_in_full(self):
        plant = self.plant()
        at = "2026-11-03T12:00"
        self.stepped(plant, at)

        def falls_back(label, reason, until):
            plant.step(until)
            self.assertEqual("full", plant.projection["mode"], (label, plant.projection))
            self.assertIn(reason, plant.projection["reason"], label)
            self.equal(label)
            plant.step(until)
            self.assertNotEqual("full", plant.projection["mode"], "after a fallback the next step is incremental again: " + label)

        with closing(sqlite3.connect(self.path)) as raw, raw:
            row = list(raw.execute("SELECT * FROM lims_submissions ORDER BY rowid DESC LIMIT 1").fetchone())
            row[0] = "SUB/RAW"
            raw.execute("INSERT INTO lims_submissions VALUES (%s)" % ",".join("?" * len(row)), row)
        falls_back("a source row from an unwatched connection", "without being captured", plus(at, 1))
        self.assertEqual(1, plant.conn.execute(
            "SELECT COUNT(*) FROM trk_events WHERE source_table='lims_submissions' AND source_record_id='SUB/RAW'").fetchone()[0])

        self.put(plant, "qms_cases", dict(case_id="QC-TEST", case_type="test", title="Stage 10", hazard="none",
                 trigger_ref="none", hall="B", opened_by_role="test", t_opened=at, t_recorded=at))
        falls_back("a quality-system row", "quality-system", plus(at, 2))
        self.assertEqual(1, plant.conn.execute("SELECT COUNT(*) FROM trk_events WHERE event_type='case_opened'").fetchone()[0])

        self.assertTrue(plant.conn.execute("SELECT 1 FROM erp_delivery_lines LIMIT 1").fetchone())
        plant.conn.execute("UPDATE erp_customers SET town='Elsewhere' WHERE rowid=(SELECT MIN(rowid) FROM erp_customers)")
        plant.conn.commit()
        falls_back("a customer changed after delivery lines exist", "customer changed", plus(at, 3))

        with closing(sqlite3.connect(self.path)) as raw, raw:
            raw.execute("PRAGMA user_version=0")
        falls_back("a file never stamped", "never stamped", plus(at, 4))

        with closing(sqlite3.connect(self.path)) as raw, raw:
            raw.execute("DROP TABLE trk_farms")
        falls_back("a missing tracking table", "missing", plus(at, 5))

    def test_05_a_jump_of_more_than_seven_days_rebuilds(self):
        self.path = self.folder / "jump.sqlite"
        with engine.Engine(self.path, days=self.DAYS) as plant:
            plant.step("2026-10-20T00:00")
            self.assertEqual("full", plant.projection["mode"])
            plant.step("2026-10-27T00:00")
            self.assertEqual("incremental", plant.projection["mode"], "seven days exactly are still incremental")
            self.equal("seven days in one incremental step")
            plant.step("2026-11-03T00:01")
            self.assertEqual("full", plant.projection["mode"])
            self.assertIn("jump", plant.projection["reason"])
            self.equal("a jump of seven days and a minute")

    def test_06_a_touched_lookup_reprojects_its_readers(self):
        """Review point 2: whatever happens to a row another record's projection reads, the readers follow."""
        plant = self.plant()
        at = "2026-11-04T12:00"
        self.stepped(plant, at)
        c = plant.conn
        lot = c.execute("SELECT p.lot_id FROM wms_pallets p JOIN wms_handling_units h USING(pallet_id) "
                        "WHERE p.lot_id<>(SELECT lot_id FROM mes_pack_runs ORDER BY rowid DESC LIMIT 1) ORDER BY p.rowid LIMIT 1").fetchone()[0]
        sample = c.execute("SELECT r.sample_id FROM lims_results r JOIN lims_samples s USING(sample_id) "
                           "WHERE s.sample_type<>'product' ORDER BY r.rowid LIMIT 1").fetchone()[0]
        delivery = c.execute("SELECT delivery_id FROM erp_delivery_lines ORDER BY rowid LIMIT 1").fetchone()[0]
        clean = c.execute("SELECT s.clean_id FROM cip_clean_steps s JOIN cip_manual_cleans m USING(clean_id) "
                          "WHERE m.t_recorded_end IS NOT NULL ORDER BY s.rowid LIMIT 1").fetchone()[0]
        pallet = c.execute("SELECT pallet_id FROM wms_pallets ORDER BY rowid LIMIT 1").fetchone()[0]
        result = c.execute("SELECT result_id FROM lims_results ORDER BY rowid LIMIT 1").fetchone()[0]
        changes = (
            ("a pack run's product code", "UPDATE mes_pack_runs SET product_code='CHANGED' WHERE lot_id=?", (lot,),
             "SELECT COUNT(*) FROM trk_lots WHERE lot_type='pallet' AND product='CHANGED'"),
            ("a pack run's lot key", "UPDATE mes_pack_runs SET lot_id='L-RENAMED' WHERE lot_id=?", (lot,),
             "SELECT COUNT(*) FROM trk_lots WHERE lot_type='pallet' AND product IS NULL"),
            ("a pack run deleted", "DELETE FROM mes_pack_runs WHERE lot_id='L-RENAMED'", (), None),
            ("a sample's site", "UPDATE lims_samples SET site='elsewhere' WHERE sample_id=?", (sample,),
             "SELECT COUNT(*) FROM trk_evidence WHERE source_table='lims_results' AND detail LIKE '%elsewhere%'"),
            ("a delivery's arrival time", "UPDATE erp_deliveries SET t_eta='2026-12-01T00:00' WHERE delivery_id=?", (delivery,),
             "SELECT COUNT(*) FROM trk_deliveries WHERE t_eta='2026-12-01T00:00'"),
            ("a clean's step", "UPDATE cip_clean_steps SET signed_by_role='somebody else' WHERE clean_id=?", (clean,),
             "SELECT COUNT(*) FROM trk_evidence WHERE source_table='cip_manual_cleans' AND detail LIKE '%somebody else%'"),
            ("a handling unit deleted", "DELETE FROM wms_handling_units WHERE pallet_id=?", (pallet,),
             "SELECT COUNT(*) FROM trk_links WHERE source_table='wms_pallets' AND link_type='on_pallet'"),
            ("a result deleted", "DELETE FROM lims_results WHERE result_id=?", (result,), None),
        )
        for label, sql, args, proof in changes:
            c.execute(sql, args)
            c.commit()
            self.assertTrue(pending(self.path), label)
            plant.step(at)
            self.assertEqual("incremental", plant.projection["mode"], (label, plant.projection))
            self.equal(label)
            if proof:
                self.assertGreater(c.execute(proof).fetchone()[0], 0, "the readers did not follow: " + label)

    def test_07_a_failed_step_leaves_nothing_behind(self):
        plant = self.plant()
        before = tracking_digest(self.path), pending(self.path)
        with patch.object(engine.schema, "sync", side_effect=RuntimeError("stage 10 sync failure")):
            with self.assertRaisesRegex(RuntimeError, "stage 10 sync failure"):
                plant.step("2026-11-03T07:00")
        self.assertEqual(before, (tracking_digest(self.path), pending(self.path)))
        self.assertEqual(self.START, plant.state["moment"])
        self.stepped(plant, "2026-11-03T07:00", "incremental")

    def test_08_a_step_in_which_nothing_happened_writes_no_tracking(self):
        plant = self.plant()
        before = tracking_digest(self.path)
        started = time.perf_counter()
        plant.step("2026-11-03T05:01")
        seconds = time.perf_counter() - started
        self.assertEqual("none", plant.projection["mode"], plant.projection)
        self.assertEqual(before, tracking_digest(self.path))
        self.assertEqual("2026-11-03T05:01", plant.state["moment"])
        print("    empty step: %.4f s" % seconds, flush=True)
        self.assertLess(seconds, 0.2)


class History(Timed):
    """The published history, through the server, at four moments and with the four actions."""
    START = "2026-07-28T06:00"      # the second day of packing
    MIDDLE = "2026-09-20T06:00"
    ALARM = "2026-11-03T15:00"
    LAST = "2026-11-06T06:00"
    END = "2026-11-06T18:00"
    EMAIL = "Sample: S-26-1159\nResult: detected\nReport: Synthetic stage 10 report"

    @classmethod
    def setUpClass(cls):
        cls.original_runs = twin_state.RUNS
        cls.folder = Path(tempfile.mkdtemp(prefix="history-", dir=STAGE))
        twin_state.RUNS = cls.folder
        cls.history_hash = hashlib.sha256(server.DATABASES["twin"].read_bytes()).hexdigest()
        cls.addClassCleanup(cls.finish)
        for name, how in (("start", lambda: cls.write("runs", "start", cls.START)),
                          ("middle", lambda: cls.write("runs", "middle", cls.MIDDLE)),
                          ("alarm", lambda: (cls.copy("middle", "alarm"), cls.write("advance", "alarm", cls.ALARM))),
                          ("last", lambda: (cls.copy("alarm", "last"), cls.write("advance", "last", cls.LAST))),
                          ("case", lambda: (cls.copy("alarm", "case"),
                                            cls.write("intake", "case", cls.ALARM, email=cls.EMAIL)))):
            started = time.perf_counter()
            how()
            print("SEED    %-52s %6.1f" % (name, time.perf_counter() - started), flush=True)

    @classmethod
    def finish(cls):
        q.use_db()
        twin_state.RUNS = cls.original_runs
        shutil.rmtree(cls.folder, ignore_errors=True)
        assert hashlib.sha256(server.DATABASES["twin"].read_bytes()).hexdigest() == cls.history_hash

    @classmethod
    def write(cls, endpoint, name, at, **fields):
        return server.write(endpoint, {"run": name, "as_of": at, **fields})["data"]

    @classmethod
    def copy(cls, source, name):
        shutil.copytree(cls.folder / source, cls.folder / name)

    def clone(self, source):
        self.copy(source, self._testMethodName)
        self.path = server._run_paths(self._testMethodName)[0]
        return self._testMethodName

    def equal(self, label):
        found = difference(self.path)
        self.assertEqual({}, found, "tracking differs from the rebuild after %s: %s" % (label, self.describe(found)))
        self.assertEqual(set(), pending(self.path), "records still pending after " + label)

    def steps(self, name, start, minutes):
        at = start
        for step in minutes:
            at = plus(at, step)
            self.assertTrue(self.write("advance", name, at)["advanced"])
        return at

    def ledger(self, name, sql):
        with closing(sqlite3.connect(server._run_paths(name)[1])) as conn:
            return conn.execute(sql).fetchall()

    def decide(self, name, action, target):
        return server.write("actions", {"run": name, "as_of": self.ALARM, "request_id": "stage10-" + action,
                                        "action": action, "target": target, "name": "Synthetic person",
                                        "role": "quality manager"})["data"]

    def test_11_start_of_the_history(self):
        name = self.clone("start")
        self.equal("the creation of a run")
        at = self.steps(name, self.START, [1, 1, 1])
        self.equal("three steps of a minute")
        at = self.steps(name, at, [60, 60])
        self.equal("two steps of an hour")
        self.steps(name, at, [15 * 60])
        self.equal("a night")

    def test_12_middle_of_the_history(self):
        name = self.clone("middle")
        self.steps(name, self.MIDDLE, [1, 1, 1, 60, 60, 15 * 60, 1])
        self.equal("minutes, hours, a night and a minute")

    def test_13_the_alarm_day(self):
        name = self.clone("alarm")
        self.steps(name, self.ALARM, [1, 60, 14 * 60, 1])
        self.equal("a minute, an hour, the night and a minute after 3 November 15:00")

    def test_14_the_last_day(self):
        name = self.clone("last")       # the seed itself was two and a half days in one incremental step
        self.steps(name, self.LAST, [1, 60])
        self.write("advance", name, self.END)
        self.equal("the days from 3 November 15:00 to the end of the history")

    def test_15_intake_opens_a_case_and_places_holds(self):
        name = self.clone("case")
        holds = self.ledger(name, "SELECT lot_id FROM holds")
        self.assertTrue(holds, "the intake placed no own-stock hold")
        with closing(sqlite3.connect(self.path)) as conn:
            for record in ["INTAKE/S-26-1159/v1"] + ["HOLD/" + lot for lot, in holds]:
                self.assertTrue(conn.execute("SELECT 1 FROM trk_evidence WHERE source_record_id=?", (record,)).fetchone(),
                                "no tracking row of " + record)
        self.equal("the intake, before any further step")       # rule 2
        self.steps(name, self.ALARM, [1])
        self.equal("the minute after the intake")
        print("    %d hold(s); tracking equals the rebuild right after the intake and after the next step" % len(holds), flush=True)

    def test_16_a_confirmed_block(self):
        name = self.clone("case")
        lot = self.ledger(name, "SELECT lot_id FROM holds ORDER BY lot_id")[0][0]
        self.assertFalse(self.decide(name, "block", lot)["duplicate"])
        self.equal("the block")
        with closing(sqlite3.connect(self.path)) as conn:
            self.assertEqual(1, conn.execute("SELECT COUNT(*) FROM trk_evidence WHERE source_table='erp_stock_status' "
                                             "AND value='blocked' AND subject_id=?", (lot,)).fetchone()[0])

    def test_17_a_production_stop(self):
        name = self.clone("case")
        self.assertFalse(self.decide(name, "stop", "LN-3")["duplicate"])
        self.equal("the stop")
        with closing(sqlite3.connect(self.path)) as conn:
            self.assertEqual(1, conn.execute("SELECT COUNT(*) FROM trk_events WHERE event_type='production_hold'").fetchone()[0])
            self.assertTrue(conn.execute("SELECT 1 FROM mes_pack_runs WHERE line_id='LN-3' AND t_end=?", (self.ALARM,)).fetchone())

    def test_18_a_release(self):
        name = self.clone("case")
        payload = json.loads(self.ledger(name, "SELECT payload FROM snapshots ORDER BY as_of DESC LIMIT 1")[0][0])
        lot = payload["scope"]["clear"][0]
        self.assertFalse(self.decide(name, "release", lot)["duplicate"])
        self.equal("the release")
        with closing(sqlite3.connect(self.path)) as conn:
            self.assertEqual(1, conn.execute("SELECT COUNT(*) FROM trk_events WHERE source_table='erp_stock_status' "
                                             "AND event_type='release' AND subject_id=?", (lot,)).fetchone()[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
