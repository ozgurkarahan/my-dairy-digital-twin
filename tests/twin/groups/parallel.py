"""Group parallel: the server answers on one thread per connection; the database work stays one piece
at a time (tests/twin/stage-3/test_parallel.py).

The test starts its own server with make_server(0) and makes two runs under tests/_out/parallel/runs.
"""
import importlib.util
from pathlib import Path
import sys
import unittest

TESTS = Path(__file__).resolve().parents[1]           # tests/twin
sys.path[:] = [p for p in sys.path if Path(p or ".").resolve() != Path(__file__).resolve().parent]
sys.path.insert(0, str(TESTS))
import _support  # noqa: E402

GROUP = "parallel"
FILE = TESTS / "stage-3" / "test_parallel.py"
EXPECTED = "4/4"


def run():
    _support.out(GROUP)
    spec = importlib.util.spec_from_file_location("test_parallel", FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    suite = unittest.defaultTestLoader.loadTestsFromModule(module)
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
    failed = len(result.failures) + len(result.errors) + len(result.unexpectedSuccesses)
    print("RESULT %s ran=%d failed=%d" % (GROUP, result.testsRun, failed), flush=True)
    return 0 if failed == 0 and "%d/%d" % (result.testsRun, result.testsRun) == EXPECTED else 1


if __name__ == "__main__":
    sys.exit(run())
