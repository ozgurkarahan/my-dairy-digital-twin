"""Group engine: the plant engine suite, then the parties projection, then the cleanup.

    python -B tests/twin/groups/engine.py

1. stage-2/test_twin_engine.py (all 9 tests). Builds three full histories and four partial ones
   in tests/_out/engine (slow: three complete engine runs).
2. stage-5/test_parties.py (all 4 tests). Reads test-day30.sqlite left by step 1 in the same
   folder, the published history (read only) and tests/fixtures/full-1.sqlite.
3. Always, as the old runner did: query_records.use_db(), gc.collect(), then delete the
   test-*.sqlite histories (and their plant-state files) from tests/_out/engine.
"""
import gc
import importlib.util
from pathlib import Path
import sys
import unittest

TESTS = Path(__file__).resolve().parents[1]                     # tests/twin
sys.path.insert(0, str(TESTS))
import _support  # noqa: E402

EXPECTED = "9/9 engine + 4/4 parties"
OUT = _support.out("engine")
BUILT = ("test-full-1", "test-full-2", "test-resumed", "test-day30", "test-pending", "test-hold",
         "test-rollback")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _suite(name, path):
    module = _load(name, path)
    tests = unittest.defaultTestLoader.loadTestsFromModule(module)
    return unittest.TextTestRunner(verbosity=2, stream=sys.stdout).run(tests)


def run():
    results = []
    try:
        results.append(_suite("test_twin_engine", _support.stage("stage-2") / "test_twin_engine.py"))
        print("STEP engine: %d run, %d failed (expected 9, 0)"
              % (results[-1].testsRun, len(results[-1].failures) + len(results[-1].errors)), flush=True)
        results.append(_suite("test_parties", _support.stage("stage-5") / "test_parties.py"))
        print("STEP parties: %d run, %d failed (expected 4, 0)"
              % (results[-1].testsRun, len(results[-1].failures) + len(results[-1].errors)), flush=True)
    finally:
        import query_records
        query_records.use_db()
        gc.collect()
        for stem in BUILT:
            for suffix in (".sqlite", "-plant-state.sqlite"):
                (OUT / (stem + suffix)).unlink(missing_ok=True)
        _support.out("engine")   # also drops plant-state files left beside deleted scratch copies
    ran = sum(r.testsRun for r in results)
    failed = sum(len(r.failures) + len(r.errors) for r in results)
    ok = (len(results) == 2 and failed == 0 and [r.testsRun for r in results] == [9, 4]
          and not any(r.skipped for r in results))
    print("RESULT engine ran=%d failed=%d" % (ran, failed if ok else max(failed, 1)), flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(run())
