"""Group procedurereads: the server's reads of the dairy's controlled documents (plan task 2J, second part;
tests/twin/procedures/test_procedure_reads.py).

The test starts its own twin servers as processes on TWIN_TEST_PORT and the two ports after it; two of them read a
temporary copy of the folder of procedures (TWIN_PROCEDURES). No run, no model. About a minute.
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

GROUP = "procedurereads"
FILE = TESTS / "procedures" / "test_procedure_reads.py"
EXPECTED = "14/14"


def run():
    _support.out(GROUP)   # the test takes its folder from _support.out("procedurereads") itself
    spec = importlib.util.spec_from_file_location("test_procedure_reads", FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    suite = unittest.defaultTestLoader.loadTestsFromModule(module)
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
    failed = len(result.failures) + len(result.errors) + len(result.unexpectedSuccesses)
    print("RESULT %s ran=%d failed=%d" % (GROUP, result.testsRun, failed), flush=True)
    return 0 if failed == 0 and "%d/%d" % (result.testsRun, result.testsRun) == EXPECTED else 1


if __name__ == "__main__":
    sys.exit(run())
