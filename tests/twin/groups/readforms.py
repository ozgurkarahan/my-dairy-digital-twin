"""Group readforms: the rule's read forms give exactly what the frozen read gives.

Runs tests/twin/read-forms/test_read_forms.py (every test). Reads the published history
and deck/data/records/records.sqlite; writes nothing.
"""
import importlib.util
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402

EXPECTED = "4/4"
GROUP = "readforms"


def run():
    path = _support.stage("read-forms") / "test_read_forms.py"
    spec = importlib.util.spec_from_file_location("read_forms", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["read_forms"] = module
    spec.loader.exec_module(module)
    suite = unittest.defaultTestLoader.loadTestsFromModule(module)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    failed = len(result.failures) + len(result.errors) + len(result.unexpectedSuccesses)
    print("EXPECTED", EXPECTED)
    print("RESULT %s ran=%d failed=%d" % (GROUP, result.testsRun, failed))
    return 0 if result.wasSuccessful() and result.testsRun == 4 else 1


if __name__ == "__main__":
    sys.exit(run())
