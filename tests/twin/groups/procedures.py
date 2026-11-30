"""Group procedures: the unit tests of the controlled documents (procedures/*.md), of their reader
(backend/twin/twin_procedures.py) and of the checks of their PDF and Word copies
(tests/twin/procedures/test_procedures.py). No model, no server, no page.

Output in tests/_out/procedures.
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

GROUP = "procedures"
FILES = (TESTS / "procedures" / "test_procedures.py",)
EXPECTED = "31"
COUNTS = (31,)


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
