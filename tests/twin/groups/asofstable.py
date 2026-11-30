"""Group asofstable: an answer at a clock time is built only from what was recorded by that
time, and asking again later gives the same answer (tests/twin/asof/test_asof_stable.py).

No server process; the test calls twin_server directly on runs of the published history in a
temporary folder under tests/_out/asofstable. The published history is hashed before and after.
About three to five minutes (191 s and 271 s measured on 21 November 2026).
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

GROUP = "asofstable"
FILE = TESTS / "asof" / "test_asof_stable.py"
EXPECTED = "4/4"


def run():
    _support.out(GROUP)   # the test takes its folder from _support.out("asofstable") itself
    spec = importlib.util.spec_from_file_location("test_asof_stable", FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    suite = unittest.defaultTestLoader.loadTestsFromModule(module)
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
    failed = len(result.failures) + len(result.errors) + len(result.unexpectedSuccesses)
    print("RESULT %s ran=%d failed=%d" % (GROUP, result.testsRun, failed), flush=True)
    return 0 if failed == 0 and "%d/%d" % (result.testsRun, result.testsRun) == EXPECTED else 1


if __name__ == "__main__":
    sys.exit(run())
