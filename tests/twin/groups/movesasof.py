"""Group movesasof: `moves` obeys "as of" on the published history exactly as on a run copy (lane W1).

Runs tests/twin/moves-asof/test_moves_asof.py (every test). Creates fifteen runs under
tests/_out/movesasof/runs, four at a time; reads the published history read-only. No server, no port.
"""
import importlib.util
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402

EXPECTED = "3/3"
GROUP = "movesasof"


def run():
    out = _support.out(GROUP)
    path = _support.stage("moves-asof") / "test_moves_asof.py"
    spec = importlib.util.spec_from_file_location("moves_asof", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["moves_asof"] = module
    spec.loader.exec_module(module)
    module.STAGE = out
    suite = unittest.defaultTestLoader.loadTestsFromModule(module)
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
    failed = len(result.failures) + len(result.errors) + len(result.unexpectedSuccesses)
    print("EXPECTED", EXPECTED)
    print("RESULT %s ran=%d failed=%d" % (GROUP, result.testsRun, failed), flush=True)
    return 0 if result.wasSuccessful() and result.testsRun == 3 else 1


if __name__ == "__main__":
    sys.exit(run())
