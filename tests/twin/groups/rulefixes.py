"""Group rulefixes: the review fixes of the recall rules.

Runs tests/twin/review-fixes/test_rule_fixes.py (every test). Temporary copies go to
tests/_out/rulefixes. Reads the three published databases and
tests/fixtures/twin-before-rule-fixes.sqlite.
"""
import importlib.util
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402

EXPECTED = "14/14"
GROUP = "rulefixes"


def run():
    _support.out(GROUP)
    path = _support.stage("review-fixes") / "test_rule_fixes.py"
    spec = importlib.util.spec_from_file_location("rule_fixes", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["rule_fixes"] = module
    spec.loader.exec_module(module)
    suite = unittest.defaultTestLoader.loadTestsFromModule(module)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    failed = len(result.failures) + len(result.errors) + len(result.unexpectedSuccesses)
    print("EXPECTED", EXPECTED)
    print("RESULT %s ran=%d failed=%d" % (GROUP, result.testsRun, failed))
    return 0 if result.wasSuccessful() and result.testsRun == 14 else 1


if __name__ == "__main__":
    sys.exit(run())
