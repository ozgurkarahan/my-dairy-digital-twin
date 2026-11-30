"""Group agentmodules: the unit tests of the chat and of the two draft agents
(tests/twin/agents/test_chat.py, test_regulatory_notification.py, test_recall_coordination.py, test_procedure_grounding.py, and wave 5D's
test_refusals_and_wording.py: every refusal's kind and what, the fixed wording read from NT-01, the shared title words):
shape, prompts, the modules' own checks on hand-made tool answers. No model, no server.

Output in tests/_out/agentmodules.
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

GROUP = "agentmodules"
FILES = (TESTS / "agents" / "test_chat.py", TESTS / "agents" / "test_regulatory_notification.py",
         TESTS / "agents" / "test_recall_coordination.py",
         TESTS / "agents" / "test_procedure_grounding.py", TESTS / "agents" / "test_refusals_and_wording.py")
EXPECTED = "17 + 52 + 41 + 15 + 9"
COUNTS = (17, 52, 41, 15, 9)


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
