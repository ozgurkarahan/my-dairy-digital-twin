"""Group stage1: the stage-1 rule tests, then their acceptance evidence.

Runs tests/twin/stage-1/test_twin_rules.py (every test), then acceptance_evidence(), which
writes acceptance-evidence.json. Scratch databases and evidence go to tests/_out/stage1.
Reads deck/data/records/*.sqlite, deck/data/sim-events.js and deck/sim/assumptions.json.
"""
import importlib.util
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402

EXPECTED = "13/13, then the acceptance evidence"
GROUP = "stage1"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def run():
    out = _support.out(GROUP)
    module = load("stage1_rules", _support.stage("stage-1") / "test_twin_rules.py")
    module.STAGE = out
    suite = unittest.defaultTestLoader.loadTestsFromModule(module)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    failed = len(result.failures) + len(result.errors) + len(result.unexpectedSuccesses)
    evidence = True
    try:
        module.acceptance_evidence()
    except Exception as exc:  # noqa: BLE001  (reported, and the group fails)
        print("acceptance_evidence failed:", type(exc).__name__, exc)
        evidence = False
    ok = result.wasSuccessful() and result.testsRun == 13 and evidence
    print("EXPECTED", EXPECTED)
    print("RESULT %s ran=%d failed=%d" % (GROUP, result.testsRun, failed + (not evidence)))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(run())
