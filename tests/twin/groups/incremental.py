"""Group incremental: stage-10, tracking updated by what a step wrote equals the full rebuild
(tests/twin/stage-10/test_incremental.py).

No server process; the test calls twin_engine and twin_server directly, with a small plant and runs of
the published history in temporary folders under tests/_out/incremental. The published history is hashed
before and after. Each test prints its seconds; none may take over a minute.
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

GROUP = "incremental"
FILE = TESTS / "stage-10" / "test_incremental.py"
EXPECTED = "16/16"


def run():
    out = _support.out(GROUP)
    spec = importlib.util.spec_from_file_location("test_incremental", FILE)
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
