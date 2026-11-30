"""Stage-2 equipment and lasting-stop tests, with unchanged stage-1 regressions."""

import importlib.util
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402  (puts backend/twin and deck/sim on the import path)
paths = _support.paths
# Scratch databases go to the reads group's output folder; the group sets it too.
STAGE = _support.out("reads")
sys.dont_write_bytecode = True
import query_records as q
import twin_rules as rules


def load_previous(name, filename):
    spec = importlib.util.spec_from_file_location(name, _support.stage("stage-1") / filename)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    module.STAGE = STAGE
    return module


previous = load_previous("stage1_rules", "test_twin_rules.py")
boundary = load_previous("stage1_boundary", "test_contract.py")


def master(db):
    db.execute(
        "CREATE TABLE trk_equipment (row_id INTEGER PRIMARY KEY, source TEXT, source_table TEXT, "
        "source_record_id TEXT, t_event TEXT, t_recorded TEXT, supersedes TEXT, "
        "line_id TEXT,hall TEXT,kind TEXT,machine_id TEXT,offcut_feeders TEXT,valid_from TEXT,valid_to TEXT)")
    for line, hall in ((1, "A"), (3, "B"), (4, "B")):
        previous.row(db, "trk_equipment", "equipment-" + str(line), "2026-01-01T00:00",
                     source_table="mes_equipment", line_id="LN-" + str(line), hall=hall,
                     kind="sliced", machine_id="SL-" + str(line), offcut_feeders="[]",
                     valid_from="2026-01-01T00:00")


class TrackingContractTests(unittest.TestCase):
    def tearDown(self):
        q.use_db()

    def test_equipment_visibility_validity_and_supersession(self):
        with previous.scratch() as (db, path):
            master(db)
            previous.row(
                db, "trk_equipment", "equipment-v2", "2026-01-02T10:00",
                source_table="mes_equipment", supersedes="equipment-3",
                line_id="LN-3", hall="A", kind="sliced", machine_id="SL-3",
                offcut_feeders='["LN-4"]', valid_from="2026-01-02T10:00",
                valid_to="2026-01-03T00:00")
            db.commit()
            q.use_db(path)
            with patch.object(rules.Path, "open", side_effect=AssertionError("No JSON fallback")):
                # Review fix 9b (15 Nov 2026): an existing master with no visible
                # row is an error, not an empty layout. Was: == {}.
                with self.assertRaisesRegex(ValueError, "no row visible"):
                    rules.plant_layout("2025-12-31T23:59")
                self.assertEqual(rules.plant_layout("2026-01-02T09:59")["LN-3"]["hall"], "B")
                current = rules.plant_layout("2026-01-02T10:00")["LN-3"]
                self.assertEqual(current["hall"], "A")
                self.assertEqual(current["feeders"], ["LN-4"])
                self.assertNotIn("LN-3", rules.plant_layout("2026-01-03T00:00"))

    def test_line_and_hall_holds_end_window_when_recorded(self):
        for target in ("LN-3", "HALL-B"):
            with self.subTest(target=target), previous.scratch() as (db, path):
                master(db)
                previous.clean(db, "clean", "SL-3", "2026-01-01T05:30", "2026-01-01T09:00")
                previous.result(db, "alarm", "2026-01-02T10:00")
                previous.run(db, "before", "2026-01-02T09:00", "2026-01-02T10:30")
                previous.run(db, "at-stop", "2026-01-02T11:00")
                previous.run(db, "after", "2026-01-02T11:01")
                previous.row(
                    db, "trk_events", "hold-1", "2026-01-02T11:00",
                    t_recorded="2026-01-02T11:05", source_table="mes_production_holds",
                    event_type="production_hold", subject_type="equipment",
                    subject_id=target, location_id=target,
                    detail={"who": "Synthetic QA operator", "reason": "Stop production"})
                db.commit()
                q.use_db(path)
                before_record = rules.scope("S-test", "2026-01-02T11:04")
                self.assertIn("after", before_record["affected"])
                stopped = rules.scope("S-test", "2026-01-02T11:05")
                self.assertEqual(stopped["affected"], ["at-stop", "before"])
                self.assertEqual(stopped["windows"][0]["to"], "2026-01-02T11:00")
                self.assertFalse(stopped["windows"][0]["running"])
                self.assertEqual(stopped["windows"][0]["stop_basis"]["source_record_id"], "hold-1")

    def test_other_hall_short_stop_and_preclean_hold_do_not_end_window(self):
        with previous.scratch() as (db, path):
            master(db)
            previous.clean(db, "clean", "SL-3", "2026-01-01T05:30", "2026-01-01T09:00")
            previous.result(db, "alarm", "2026-01-02T10:00")
            previous.run(db, "one", "2026-01-02T09:00", "2026-01-02T10:30")
            for rid, target, time, event in (
                ("old", "HALL-B", "2026-01-01T04:00", "production_hold"),
                ("other", "HALL-A", "2026-01-02T10:00", "production_hold"),
                ("short", "LN-3", "2026-01-02T10:01", "stop"),
            ):
                previous.row(db, "trk_events", rid, time, source_table="mes_production_holds",
                             event_type=event, subject_type="equipment", subject_id=target)
            db.commit()
            q.use_db(path)
            window = rules.scope("S-test", "2026-01-02T11:00")["windows"][0]
            self.assertEqual(window["to"], "2026-01-02T11:00")
            self.assertIsNone(window["stop_basis"])


if __name__ == "__main__":
    suite = unittest.TestSuite()
    for module in (previous, boundary, sys.modules[__name__]):
        suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(module))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    q.use_db()
    sys.exit(not result.wasSuccessful())
