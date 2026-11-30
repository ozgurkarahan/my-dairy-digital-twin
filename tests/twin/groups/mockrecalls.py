"""Group mockrecalls: mock recalls, stage 10 (tests/twin/mock/test_mock_recalls.py), and the scoring of the
agents on them, #45 (tests/twin/mock/test_mock_recalls_agents.py: fixed saved records, no model).

The contamination model, the import rule, the comparison arithmetic, the batch command, the truth kept
away from the twin, the story stopping at the alarm, the causes never detected, and why a lot is missed.
Reads the published history read only; two small runs of it are created under tests/_out/e4/tests (a few
seconds each). No history is built and no case of the batch is run.
"""
import importlib.util
import os
from pathlib import Path
import sys
import unittest

TESTS = Path(__file__).resolve().parents[1]           # tests/twin
# Drop this script's own folder from the import path (a group file could shadow a real package).
sys.path[:] = [p for p in sys.path if Path(p or ".").resolve() != Path(__file__).resolve().parent]
sys.path.insert(0, str(TESTS))
# The group's runs go under tests/_out/e4, never to data/runs: set before the twin's locations are read.
os.environ["TWIN_RUNS"] = str(TESTS.parents[1] / "tests" / "_out" / "e4" / "tests" / "runs")
import _support  # noqa: E402, F401

GROUP = "mockrecalls"
EXPECTED = "16/16"
COUNT = 16


def run():
    suite = unittest.TestSuite()
    for name in ("test_mock_recalls.py", "test_mock_recalls_agents.py"):
        path = TESTS / "mock" / name
        spec = importlib.util.spec_from_file_location(path.stem, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(module))
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
    failed = len(result.failures) + len(result.errors) + len(result.skipped) + len(result.unexpectedSuccesses)
    print("EXPECTED", EXPECTED, "; ran", result.testsRun)
    print("RESULT %s ran=%d failed=%d" % (GROUP, result.testsRun, failed), flush=True)
    return 0 if failed == 0 and result.testsRun == COUNT else 1


if __name__ == "__main__":
    sys.exit(run())
