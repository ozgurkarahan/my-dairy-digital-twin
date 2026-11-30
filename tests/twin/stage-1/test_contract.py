"""Historical boundary audit, not stage acceptance. See test_twin_rules.py.

The retry decisions now permit all-history rules and a layout-only assumptions
read. The original boundary refusals remain correct but no longer block a build.
First-attempt output is preserved in contract-check.log.
"""

import json
from datetime import datetime, timedelta
from pathlib import Path
import sys
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402  (puts backend/twin and deck/sim on the import path)
paths = _support.paths
sys.dont_write_bytecode = True
import query_records as records


def fixture():
    text = (paths.LEGACY_RECORDS.parent / "sim-events.js").read_text(encoding="utf-8")
    sim = json.loads(text.split("=", 1)[1].strip().rstrip(";"))
    meta = sim["meta"]
    end = datetime.fromisoformat(meta["day0_date"]) + timedelta(
        days=meta["firstDay"], minutes=meta["tEnd"]
    )
    return sim, end.strftime("%Y-%m-%dT%H:%M")


class ContractBoundaryTests(unittest.TestCase):
    def tearDown(self):
        records.use_db()

    def test_dictionary_is_not_available_through_visible(self):
        for world, path in sorted(records.DB_PATHS.items()):
            with self.subTest(world=world):
                records.use_db(path)
                with self.assertRaisesRegex(
                    ValueError, "not a layer 2 table: trk_dictionary"
                ):
                    records._visible("trk_dictionary", fixture()[1])

    def test_source_equipment_master_is_denied(self):
        for world, path in sorted(records.DB_PATHS.items()):
            with self.subTest(world=world):
                records.use_db(path)
                with self.assertRaisesRegex(records.sqlite3.DatabaseError, "prohibited"):
                    records._conn().execute(
                        "SELECT equipment_id FROM cmms_equipment LIMIT 1"
                    ).fetchall()

    def test_write_is_denied(self):
        for world, path in sorted(records.DB_PATHS.items()):
            with self.subTest(world=world):
                records.use_db(path)
                with self.assertRaisesRegex(records.sqlite3.OperationalError, "readonly"):
                    records._conn().execute("DELETE FROM trk_lots WHERE 0")


def describe_contract():
    sim, as_of = fixture()
    print("Synthetic data. Historical boundary audit, not current stage acceptance.")
    print("Allowed _visible tables:", ", ".join(records.TRK_TABLES))
    for world, path in sorted(records.DB_PATHS.items()):
        records.use_db(path)
        lots = records._visible("trk_lots", as_of, "lot_type='pack_lot'")
        print(f"{world}: fixture end={as_of}; visible pack lots={len(lots)}")
        print("  trk_lots columns:", ", ".join(sorted(lots[0])))
        scenario = next(s for s in sim["scenarios"] if s["id"] == world)
        print(f"  simulator final-scope lot count={len(scenario['groups'])}")
        try:
            records._visible("trk_dictionary", as_of)
        except ValueError as exc:
            print(f"  Expected _visible boundary: {type(exc).__name__}: {exc}")
    records.use_db()
    print(
        "Retry decisions: use all visible history, read only plant layout from "
        "assumptions via plant_layout(), and leave query_records untouched. "
        "Dictionary metadata may be read directly through its read-only connection. "
        "Run test_twin_rules.py for the current implementation's acceptance checks."
    )


if __name__ == "__main__":
    describe_contract()
    unittest.main(verbosity=2)
