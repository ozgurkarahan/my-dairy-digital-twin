"""Group actions: stage-9 confirmations and ledger reads (tests/twin/stage-9/test_actions.py).

No server; the test calls twin_server directly with its runs in tests/_out/actions/action-test-runs.
Slow: about 6 minutes.
"""
import importlib.util
from pathlib import Path
import sys
import unittest

TESTS = Path(__file__).resolve().parents[1]           # tests/twin
# Drop this script's own folder from the import path: group files such as mcp.py would
# otherwise shadow real packages (the mcp package that twin_mcp imports).
sys.path[:] = [p for p in sys.path if Path(p or ".").resolve() != Path(__file__).resolve().parent]
sys.path.insert(0, str(TESTS))
import _support  # noqa: E402

GROUP = "actions"
FILE = TESTS / "stage-9" / "test_actions.py"
EXPECTED = "18/18"      # #64: test_door_mark_is_true_and_needs_the_door, test_door_mark_on_a_ledger_made_before_it


def run():
    out = _support.out(GROUP)
    spec = importlib.util.spec_from_file_location("test_actions", FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.STAGE = out
    suite = unittest.defaultTestLoader.loadTestsFromModule(module)
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
    failed = len(result.failures) + len(result.errors) + len(result.unexpectedSuccesses)
    print("RESULT %s ran=%d failed=%d" % (GROUP, result.testsRun, failed), flush=True)
    return 0 if failed == 0 and "%d/%d" % (result.testsRun, result.testsRun) == EXPECTED else 1


if __name__ == "__main__":
    sys.exit(run())
