"""Shared by every twin test: where things are, which port to use, where to write.

A test file starts with:

    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
    import _support

and then takes every location from here or from `_support.paths` (backend/twin/twin_paths.py).
No test computes a path from its own position, except to find its own neighbours.

Importing this module also makes every unittest text runner print how long each test took
(see Timed below). It changes what is printed, never what is asserted.
"""
import contextlib
import os
from pathlib import Path
import sys
import time
import unittest

sys.dont_write_bytecode = True

TESTS = Path(__file__).resolve().parent            # tests/twin
ROOT = TESTS.parents[1]                            # the repository
BACKEND = ROOT / "backend" / "twin"

if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))
import twin_paths as paths  # noqa: E402, F401  (also puts the frozen deck/sim on the import path)

FIXTURES = ROOT / "tests" / "fixtures"             # large databases the tests read; not in git
# Everything the tests write; not in git. TWIN_TEST_OUT moves it, for a checkout in a folder that a file-sync
# program watches (it can mark the folders read-only and refuse a rename); run_all.py reads the same setting.
OUT_ROOT = Path(os.environ.get("TWIN_TEST_OUT") or ROOT / "tests" / "_out")

# The port for tests that need the twin server on a fixed port. Never 8766 by default:
# that port belongs to the server a person is looking at.
PORT = int(os.environ.get("TWIN_TEST_PORT") or 8768)
BASE = "http://127.0.0.1:%d" % PORT

SERVER_SCRIPT = BACKEND / "twin_server.py"
MCP_SCRIPT = BACKEND / "twin_mcp.py"

# #97: every twin server a test starts (it inherits this environment) gives the page the one-layer local map style
# (frontend/data/map-plain-style.json) instead of the online one, so no browser check needs tiles.openfreemap.org.
# A check of the page as a person gets it starts its server with TWIN_PLAIN_MAP=0 (the demo checks do).
os.environ.setdefault("TWIN_PLAIN_MAP", "1")


def port_closed(port, wait=10.0):
    """True once nothing listens on the port; looks again for up to `wait` seconds. A server started through a
    virtual environment's python.exe on Windows is a launcher with the real Python as its child: terminate()
    stops the launcher at once and the child, which holds the port, a moment later."""
    import socket
    end = time.time() + wait
    while True:
        with socket.socket() as s:
            s.settimeout(2)
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return True
        if time.time() >= end:
            return False
        time.sleep(0.25)


def stage(name):
    """The folder of one stage's tests, for example stage("stage-4")."""
    return TESTS / name


def time_line(seconds, label):
    """The line tests/run_all.py collects from a group's log: one timed test, set-up or step."""
    return "TIME %8.2fs  %s" % (seconds, label)


class Timed(unittest.TextTestResult):
    """The usual text result, plus one TIME line after each test (setUp, test and tearDown).

    The time between tests is printed too when it is 0.05 s or more: "[setup] <class>" before
    the first test of a class (its setUpClass, and the tearDownClass of the class before it),
    "[teardown] <class>" after the last test of the run.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._mark = time.perf_counter()      # when the last test ended, or the run began
        self._owner = None                    # the class of the last test

    def _between(self, label):
        gap = time.perf_counter() - self._mark
        if gap >= 0.05:
            self.stream.writeln(time_line(gap, label))
            self.stream.flush()

    def startTest(self, test):
        owner = "%s.%s" % (type(test).__module__, type(test).__qualname__)
        if owner != self._owner:
            self._between("[setup] " + owner)
            self._owner = owner
        self._began = time.perf_counter()
        super().startTest(test)

    def stopTest(self, test):
        super().stopTest(test)
        self._mark = time.perf_counter()
        self.stream.writeln(time_line(self._mark - self._began, test.id()))
        self.stream.flush()

    def stopTestRun(self):
        if self._owner:
            self._between("[teardown] " + self._owner)
        super().stopTestRun()


unittest.TextTestRunner.resultclass = Timed


@contextlib.contextmanager
def page_cache(records):
    """While the block runs, every connection the frozen query layer opens gets the page cache
    the twin server gives its own (twin_server._room).

    `records` is the module query_records. Its file is not edited: its helper _conn is wrapped for
    the block and put back after it. The setting changes no answer. Why it matters: the frozen as-of
    query walks the t_recorded index for every call, also a filtered one, and with SQLite's default
    2 MB cache it reads the same pages from the file again and again (measured on the alarm A
    fixture, three query functions, 110 as-of reads: 2.9 s of processor time without, 1.7 s with).
    """
    from twin_server import _room
    real = records._conn

    def conn():
        fresh = records._state["conn"] is None
        opened = real()
        return _room(opened) if fresh else opened

    records._conn = conn
    try:
        yield
    finally:
        records._conn = real


def out(group):
    """The output folder of one group, created empty of orphaned plant-state files."""
    folder = OUT_ROOT / group
    folder.mkdir(parents=True, exist_ok=True)
    for state in folder.glob("*-plant-state.sqlite"):
        records = state.with_name(state.name.replace("-plant-state.sqlite", ".sqlite"))
        if not records.exists():
            state.unlink()
    return folder
