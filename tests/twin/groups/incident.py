"""Group incident: the Incident Supervisor's server side, waves 2a and 2b (plan task 2P, second part;
tests/twin/agents/test_incident.py): the pin of the procedure in a run's ledger, the proposal "Start the
investigation", its confirmation as a recorded decision and nothing else, the read `procedure`, an old ledger.

The test starts its own twin servers as processes on TWIN_TEST_PORT and the next port (the second reads a temporary
copy of the folder of procedures) and keeps its runs under tests/_out/incident. It makes three runs (alarm A, alarm C,
a case opened by a confirmed e-mail) and copies the old run tests/_out/supervisor/runs/w0-C (and w0-A) when they exist.
About five minutes. No model.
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

GROUP = "incident"
FILE = TESTS / "agents" / "test_incident.py"
EXPECTED = "22/22"


def run():
    _support.out(GROUP)   # the test takes its folder from _support.out("incident") itself
    spec = importlib.util.spec_from_file_location("test_incident", FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    suite = unittest.defaultTestLoader.loadTestsFromModule(module)
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
    failed = len(result.failures) + len(result.errors) + len(result.unexpectedSuccesses)
    print("RESULT %s ran=%d failed=%d" % (GROUP, result.testsRun, failed), flush=True)
    return 0 if failed == 0 and "%d/%d" % (result.testsRun, result.testsRun) == EXPECTED else 1


if __name__ == "__main__":
    sys.exit(run())
