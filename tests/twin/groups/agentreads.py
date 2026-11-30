"""Group agentreads: stage 7 agent readings, `cleans` and the brief scope
(tests/twin/agents/test_cleans.py), plus the Supervisor's unit tests
(tests/twin/agents/test_supervisor.py: no model, no server), and wave 6's second chance
(tests/twin/agents/test_second_chance.py, issue #15: a fake model, no server).

Reads the frozen history and the old fixtures only; output in tests/_out/agentreads.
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

GROUP = "agentreads"
FILES = (TESTS / "agents" / "test_cleans.py", TESTS / "agents" / "test_supervisor.py",
         TESTS / "agents" / "test_second_chance.py")      # wave 6, issue #15
EXPECTED = "9 + 63 + 24"
COUNTS = (9, 63, 24)


def run():
    _support.out(GROUP)
    ran, failed = [], 0
    for path in FILES:
        spec = importlib.util.spec_from_file_location(path.stem, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        suite = unittest.defaultTestLoader.loadTestsFromModule(module)
        result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
        ran.append(result.testsRun)
        failed += len(result.failures) + len(result.errors) + len(result.unexpectedSuccesses)
    print("EXPECTED", EXPECTED, "; ran", " + ".join(map(str, ran)))
    print("RESULT %s ran=%d failed=%d" % (GROUP, sum(ran), failed), flush=True)
    return 0 if failed == 0 and tuple(ran) == COUNTS else 1


if __name__ == "__main__":
    sys.exit(run())
