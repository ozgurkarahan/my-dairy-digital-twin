"""Group rootcause: the Root-Cause agent without a model (tests/twin/agents/test_root_cause.py).

The Supervisor's checks of a hypothesis, fed with recorded tool answers; then one run created under
tests/_out/rootcause (history replay, about half a minute) to post a checked record to a server
started in this process on a free port. No model is called.
"""
import importlib.util
from pathlib import Path
import sys
import unittest

TESTS = Path(__file__).resolve().parents[1]           # tests/twin
# Drop this script's own folder from the import path (a group file could shadow a real package).
sys.path[:] = [p for p in sys.path if Path(p or ".").resolve() != Path(__file__).resolve().parent]
sys.path.insert(0, str(TESTS))
import _support  # noqa: E402

GROUP = "rootcause"
EXPECTED = "22/22"
COUNT = 22


def run():
    _support.out(GROUP)
    path = TESTS / "agents" / "test_root_cause.py"
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    suite = unittest.defaultTestLoader.loadTestsFromModule(module)
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
    failed = len(result.failures) + len(result.errors) + len(result.unexpectedSuccesses)
    print("EXPECTED", EXPECTED, "; ran", result.testsRun)
    print("RESULT %s ran=%d failed=%d" % (GROUP, result.testsRun, failed), flush=True)
    return 0 if failed == 0 and result.testsRun == COUNT else 1


if __name__ == "__main__":
    sys.exit(run())
