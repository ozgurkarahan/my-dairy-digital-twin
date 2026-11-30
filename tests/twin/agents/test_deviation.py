"""The planted cleaning deviation (docs/twin-status.md, "Planted deviation"; docs/decision-slicer-3-likely-cause.md).

1. The published history shows the daily full clean of slicer 3 of 31 October cut short exactly as specified:
   planned 60 minutes, ended after 36; rinse, foam, rinse done and signed; disinfect and final rinse not done,
   no signature, no time; the clean's end signed by sanitation; the next morning's visual check a pass.
2. No other clean in the whole history has a step not done or not signed, or ends before its planned minutes.
3. The deviation is data: two short scratch builds (the shortest the engine makes: its first pack day needs
   42 days of ripening before it, so the build starts in September and stops on 1 November 06:00), one with
   the assumptions as they are and one with cleaning.deviations emptied. Without the entry the clean is fully
   signed and lasts its 60 minutes; the two builds differ only in that clean, its steps and their tracking rows.

Reads the published history read only; builds only under tests/_out/deviation.
    python -B tests/run_all.py deviation
"""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402
OUT = _support.out("deviation")
import twin_engine as engine  # noqa: E402

CLEAN = "2026-10-31/SL-3/daily_full"
UNTIL = "2026-11-01T06:00"
ASSUMPTIONS = json.loads(_support.paths.TWIN_ASSUMPTIONS.read_text(encoding="utf-8"))
CLEAN_ROW = (CLEAN, "SL-3", "daily_full", "2026-10-31T22:45", "2026-10-31T23:21", "sanitation",
             "visual pre-start check: pass", "2026-11-01T05:45", "2026-10-31T22:45", "2026-10-31T23:21",
             "2026-11-01T05:45", None, None, 60)
STEP_ROWS = [
    (CLEAN, 1, "rinse", "potable water", 1, "sanitation", "2026-10-31T22:54", "2026-10-31T23:21"),
    (CLEAN, 2, "foam", "alkaline foam cleaner, 2 %", 1, "sanitation", "2026-10-31T23:12", "2026-10-31T23:21"),
    (CLEAN, 3, "rinse", "potable water", 1, "sanitation", "2026-10-31T23:21", "2026-10-31T23:21"),
    (CLEAN, 4, "disinfect", "peracetic acid disinfectant, 0.2 %", 0, None, None, "2026-10-31T23:21"),
    (CLEAN, 5, "final rinse", "potable water", 0, None, None, "2026-10-31T23:21"),
]


def ro(path):
    return closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True))


def rows(path):
    with ro(path) as c:
        names = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        return {t: sorted(json.dumps(list(r)) for r in c.execute('SELECT * FROM "' + t + '"')) for t in names}


def short_build(name, assumptions):
    path = OUT / (name + ".sqlite")
    for p in (path, engine.state_path(path)):
        p.unlink(missing_ok=True)
    spec = OUT / (name + "-assumptions.json")
    spec.write_text(json.dumps(assumptions, indent=1), encoding="utf-8")
    with engine.Engine(path, days=0, twin_assumptions=spec) as e:
        e.step(UNTIL)
    return path


class PlantedDeviation(unittest.TestCase):
    def test_01_assumptions_hold_one_entry(self):
        devs = ASSUMPTIONS["cleaning"]["deviations"]
        self.assertEqual(len(devs), 1)
        d = devs[0]
        self.assertEqual((d["date"], d["equipment"], d["clean_type"], d["steps_not_done"]),
                         ("2026-10-31", "SL-3", "daily_full", ["disinfect", "final rinse"]))
        self.assertIn("planted", d["note"].lower())

    def test_02_published_clean_exactly_as_specified(self):
        with ro(_support.paths.HISTORY) as c:
            self.assertEqual(c.execute("SELECT * FROM cip_manual_cleans WHERE clean_id=?", (CLEAN,)).fetchall(),
                             [CLEAN_ROW])
            self.assertEqual(c.execute("SELECT * FROM cip_clean_steps WHERE clean_id=? ORDER BY step_no",
                                       (CLEAN,)).fetchall(), STEP_ROWS)
            detail = json.loads(c.execute("SELECT detail FROM trk_evidence WHERE source_table='cip_manual_cleans' "
                                          "AND source_record_id=? AND kind='cleaning'", (CLEAN,)).fetchone()[0])
            self.assertEqual(detail["steps"], [list(r[2:3]) + [r[4], r[5], r[6]] for r in STEP_ROWS])
            self.assertEqual((detail["t_end"], detail["signed_by"], detail["planned_minutes"]),
                             ("2026-10-31T23:21", "sanitation", 60))
            ended = c.execute("SELECT t_event,t_recorded FROM trk_events WHERE source_table='cip_manual_cleans' "
                              "AND source_record_id=? AND event_type='clean_end'", (CLEAN,)).fetchall()
            self.assertEqual(ended, [("2026-10-31T23:21", "2026-10-31T23:21")])
            check = c.execute("SELECT value,t_event FROM trk_evidence WHERE source_table='cip_manual_cleans' "
                              "AND source_record_id=? AND kind='cleaning_check'", (CLEAN,)).fetchall()
            self.assertEqual(check, [("visual_pre_start_check_pass", "2026-11-01T05:45")])

    def test_03_no_other_clean_has_a_gap(self):
        with ro(_support.paths.HISTORY) as c:
            gaps = c.execute("SELECT DISTINCT clean_id FROM cip_clean_steps WHERE done<>1 OR signed_by_role IS NULL "
                             "OR t_done IS NULL").fetchall()
            self.assertEqual(gaps, [(CLEAN,)])
            unsigned = c.execute("SELECT clean_id FROM cip_manual_cleans WHERE signed_by_role IS NULL "
                                 "OR t_end IS NULL").fetchall()
            self.assertEqual(unsigned, [])
            short = [cid for cid, a, b, planned in c.execute(
                "SELECT clean_id,t_start,t_end,planned_minutes FROM cip_manual_cleans")
                if planned is not None and engine.datetime.fromisoformat(b) - engine.datetime.fromisoformat(a)
                != engine.timedelta(minutes=planned)]
            self.assertEqual(short, [CLEAN])
            no_steps = c.execute("SELECT clean_id FROM cip_manual_cleans WHERE clean_id NOT IN "
                                 "(SELECT clean_id FROM cip_clean_steps)").fetchall()
            self.assertEqual(no_steps, [])

    def test_04_without_the_entry_the_clean_is_fully_signed(self):
        planted = short_build("with-deviation", ASSUMPTIONS)
        plain = dict(ASSUMPTIONS, cleaning=dict(ASSUMPTIONS["cleaning"], deviations=[]))
        clean = short_build("without-deviation", plain)
        with ro(clean) as c:
            row = c.execute("SELECT t_start,t_end,signed_by_role,planned_minutes,pre_start_check FROM cip_manual_cleans "
                            "WHERE clean_id=?", (CLEAN,)).fetchone()
            self.assertEqual(row, ("2026-10-31T22:45", "2026-10-31T23:45", "sanitation", 60,
                                   "visual pre-start check: pass"))
            steps = c.execute("SELECT step,done,signed_by_role,t_done FROM cip_clean_steps WHERE clean_id=? "
                              "ORDER BY step_no", (CLEAN,)).fetchall()
            self.assertEqual([s[0] for s in steps], ["rinse", "foam", "rinse", "disinfect", "final rinse"])
            self.assertTrue(all(s[1] == 1 and s[2] == "sanitation" and s[3] for s in steps), steps)
            self.assertEqual(steps[-1][3], "2026-10-31T23:45")
            self.assertEqual(c.execute("SELECT COUNT(*) FROM cip_clean_steps WHERE done<>1").fetchone()[0], 0)
        with ro(planted) as c:
            self.assertEqual(c.execute("SELECT * FROM cip_manual_cleans WHERE clean_id=?", (CLEAN,)).fetchall(),
                             [CLEAN_ROW])
            self.assertEqual(c.execute("SELECT * FROM cip_clean_steps WHERE clean_id=? ORDER BY step_no",
                                       (CLEAN,)).fetchall(), STEP_ROWS)
        a, b = rows(clean), rows(planted)
        differ = {t: (len(set(a[t]) - set(b[t])), len(set(b[t]) - set(a[t]))) for t in a if a[t] != b[t]}
        self.assertEqual(differ, {"cip_clean_steps": (5, 5), "cip_manual_cleans": (1, 1),
                                  "trk_events": (1, 1), "trk_evidence": (1, 1)})
        for t in ("cip_clean_steps", "cip_manual_cleans", "trk_events", "trk_evidence"):
            for r in set(a[t]) ^ set(b[t]):
                self.assertIn(json.dumps(CLEAN), r, t)
        for p in (planted, clean):
            for f in (p, engine.state_path(p)):
                f.unlink()

    def test_05_the_assumptions_read_never_returns_the_planted_entries(self):
        """The read `assumptions` is also a tool of the agents' door: the entries that plant single events
        (the cut-short clean above all) must not be in its answer, on any records, nor through the door."""
        import asyncio
        import twin_server as api
        import twin_mcp as door
        planted = {"cleaning.deviations": ASSUMPTIONS["cleaning"]["deviations"],
                   "offcut_sheets.kept_pattern": ASSUMPTIONS["offcut_sheets"]["kept_pattern"],
                   "sampling_findings.false_screen": ASSUMPTIONS["sampling_findings"]["false_screen"]}
        self.assertTrue(all(planted.values()), "the file no longer holds the planted entries: nothing would be proved")
        words = ["deviations", "steps_not_done", "kept_pattern", "false_screen", "present_days"]

        def texts(value):
            if isinstance(value, dict):
                for v in value.values():
                    yield from texts(v)
            elif isinstance(value, list):
                for v in value:
                    yield from texts(v)
            elif isinstance(value, str) and len(value) >= 12:     # the sentences and the dates, not "SL-3" or "Mon"
                yield value

        words += sorted(set(texts(planted)))
        self.assertIn(ASSUMPTIONS["cleaning"]["deviations"][0]["what"], words)
        answers = {"db " + db: json.dumps(api.answer("assumptions", {"db": db, "as_of": UNTIL})) for db in api.DATABASES}
        self.assertIn("twin_assumptions", door.TOOLS)
        told = asyncio.run(door.call_tool("twin_assumptions", {"as_of": UNTIL}))
        self.assertFalse(told.isError)
        answers["the door's tool"] = "".join(part.text for part in told.content)
        for where, text in answers.items():
            if where.startswith("db "):
                rows = json.loads(text)["data"]["rows"]
                self.assertGreater(len(rows), 40, where)          # an empty answer would prove nothing
                for row in rows:
                    for key in planted:
                        self.assertFalse(row["source_record_id"].startswith(key), "%s lists %s" % (where, key))
            for word in words:
                self.assertNotIn(word, text, "%s holds the planted '%s'" % (where, word[:60]))


if __name__ == "__main__":
    unittest.main()
