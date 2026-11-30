"""The as-of rule on a run: an answer at a clock time is built only from what was recorded by
that time, and asking again later gives the same answer.

THE RULE THIS SUITE HOLDS THE TWIN TO (never loosen it)

For every write through the server (an advance, the intake of a lab result, a confirmed action) at
clock A, on a run whose cursor was C:

1. Every read of the API (every entry of twin_server.INPUTS and the agent reads, ``moves`` included
   since #6) asked at a clock before A gives, after the write, the answer it gave when it was first
   asked. Compared as the whole answer, key by key.
2. The rows of the ten tracking tables recorded up to C (when A is later than C), or before A (when
   the write is in the cursor's own minute and so adds facts of that minute), are the same rows
   after the write: every column, every row, with counts. The reads follow from this.
3. The published history, read at a clock, says what a run standing at that clock says: a run holds
   nothing after its clock, so anything else the history said would be a fact from later.

The measuring is done by tests/twin/asof/asof_stable.py (also a tool by hand, with longer
scenarios). Two things made this fail before 16 November 2026, both in twin_server.py:
the server wrote tracking rows of its own beside the source rows of an intake and of an own-stock
hold, and the next clock step replaced them by the engine's projection (other ids, status, place
and detail), so `results`, `alarms`, `scope`, `events` and `plant` at the clock of the intake
changed when the run advanced; and `proposals` showed, at an earlier clock, the later time at which
a proposal was retired. test_02 and test_03 fail on that code.
"""
from contextlib import closing
import hashlib
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402

STAGE = _support.out("asofstable")   # everything this suite writes
sys.path.insert(0, str(Path(__file__).resolve().parent))
import asof_stable as tool  # noqa: E402
import twin_server as server  # noqa: E402
import twin_state  # noqa: E402
import query_records as q  # noqa: E402

BASE = "2026-11-03T14:50"       # the run every test starts from (copied, never changed)
ALARM = "2026-11-03T15:00"


def say(text):
    print(text, flush=True)


class AsOfStable(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original_runs = twin_state.RUNS
        cls.folder = Path(tempfile.mkdtemp(prefix="runs-", dir=STAGE))
        twin_state.RUNS = cls.folder
        cls.history_hash = hashlib.sha256(server.DATABASES["twin"].read_bytes()).hexdigest()
        cls.addClassCleanup(cls.finish)
        tool.create("base", BASE, say)

    @classmethod
    def finish(cls):
        q.use_db()
        twin_state.RUNS = cls.original_runs
        shutil.rmtree(cls.folder, ignore_errors=True)
        assert hashlib.sha256(server.DATABASES["twin"].read_bytes()).hexdigest() == cls.history_hash

    def setUp(self):
        self._started = time.perf_counter()

    def tearDown(self):
        q.use_db()
        say("SECONDS %-52s %6.1f" % (self._testMethodName, time.perf_counter() - self._started))

    def watch(self, sample=None):
        name = self._testMethodName[:7]         # a run's name is at most 48 characters
        tool.copy_run("base", name)
        watch = tool.Watch(name, sample, log=say, follow=False, variants=False)
        self.addCleanup(watch.close)
        return watch

    def stable(self, watch):
        """Rules 1 and 2 for everything the watch has seen so far."""
        text = tool.report(self._testMethodName, watch.findings, watch.rows)
        self.assertEqual(([], []), (watch.findings[:1], watch.rows[:1]),
                         "an answer or a tracking row of an earlier clock changed:\n" + text[:6000])

    def test_01_advances_without_an_alarm(self):
        watch = self.watch()
        watch.record(BASE)
        watch.advance(10)
        watch.advance(60)
        self.stable(watch)

    def test_02_alarm_A_intake_confirmed_hold_stopped_line_and_a_night(self):
        watch = self.watch(tool.SAMPLES["A"])
        watch.record(BASE)
        data = watch.intake(tool.SAMPLES["A"], ALARM)
        self.assertEqual("alarm", data["classification"])
        self.assertTrue(data["holds"], "the intake placed no own-stock hold")
        watch.record(ALARM)                     # the minute of the intake, asked after it
        watch.advance(10)                       # what was seen on 16 November: the read at 15:00 changed here
        self.stable(watch)
        # #80: an action made at the clock's minute M is a fact of M. The stop of LN-3 ends its running lot,
        # which is put away and held in M, so the reads at M change; the reads at M-1 must not.
        minute = watch.cursor()
        watch.record(tool.plus(minute, -1))
        watch.record(minute)
        self.assertFalse(watch.decide("confirm-hold", ask=False)["duplicate"])
        self.assertFalse(watch.decide("stop")["duplicate"])
        self.stable(watch)
        changed = next(labels for action, clock, labels in watch.same_minute if action.startswith("stop"))
        self.assertIn("cold-pallets", changed, "the stop at %s put no lot away in its own minute" % minute)
        watch.advance(16 * 60, "advance overnight")     # the reads are asked again here, after both decisions
        self.stable(watch)

    def test_03_alarm_C_intake_and_a_confirmed_hold(self):
        watch = self.watch(tool.SAMPLES["C"])
        data = watch.intake(tool.SAMPLES["C"], ALARM)
        self.assertEqual("alarm", data["classification"])
        self.assertTrue(data["holds"], "the intake placed no own-stock hold")
        watch.record(ALARM)
        watch.advance(10)
        self.stable(watch)
        self.assertFalse(watch.decide("confirm-hold", ask=False)["duplicate"])
        watch.advance(60)
        self.stable(watch)

    def test_04_the_history_at_a_clock_says_what_a_run_at_that_clock_says(self):
        name = self._testMethodName[:7]
        tool.copy_run("base", name)
        findings, rows = tool.history_against_run(name, ["2026-11-04T09:30"], say, variants=False)
        with closing(sqlite3.connect(server._run_paths(name)[0])) as conn:
            self.assertTrue(conn.execute("SELECT 1 FROM trk_events LIMIT 1").fetchone())
        text = tool.report(self._testMethodName, findings, rows)
        self.assertEqual(([], []), (findings[:1], rows[:1]),
                         "the history, read at a clock, holds a fact a run at that clock does not have:\n" + text[:6000])


if __name__ == "__main__":
    unittest.main(verbosity=2)
