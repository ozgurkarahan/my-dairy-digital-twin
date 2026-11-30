"""Group stage2b: the engine and mass-balance checks of stage 2b (stage-2b/test_stage2b.py, 15 tests).

    python -B tests/twin/groups/stage2b.py              builds full-1, full-2 and resumed in
                                                        tests/_out/stage2b/build/ and checks them (about 2 min)
    TWIN_2B_HISTORY=<records.sqlite> python -B ...      checks that existing history instead (no build)
    python -B tests/twin/groups/stage2b.py --history    checks the published history data/twin/twin.sqlite

When a history is checked rather than built, test 01 (two builds and a stop/continue are equal)
is skipped by the suite itself: it needs the builds. Every other test runs.
"""
import importlib.util
import os
from pathlib import Path
import sys
import unittest

TESTS = Path(__file__).resolve().parents[1]                     # tests/twin
sys.path.insert(0, str(TESTS))
import _support  # noqa: E402

EXPECTED = "15/15 (built), or 15 run with test 01 skipped (existing history)"
OUT = _support.out("stage2b")


def run():
    if "--history" in sys.argv and not os.environ.get("TWIN_2B_HISTORY"):
        os.environ["TWIN_2B_HISTORY"] = str(_support.paths.HISTORY)    # read only
    given = os.environ.get("TWIN_2B_HISTORY")
    print("MODE", "build in " + str(OUT / "build") if not given else "check existing history " + given,
          flush=True)
    path = _support.stage("stage-2b") / "test_stage2b.py"
    spec = importlib.util.spec_from_file_location("test_stage2b", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    tests = unittest.defaultTestLoader.loadTestsFromModule(module)
    result = unittest.TextTestRunner(verbosity=2, stream=sys.stdout).run(tests)
    failed = len(result.failures) + len(result.errors)
    skipped = [t.id().rsplit(".", 1)[-1] for t, _ in result.skipped]
    allowed_skips = [] if not given else ["test_01_two_full_runs_and_stop_continue_equal"]
    ok = result.testsRun == 15 and failed == 0 and skipped == allowed_skips
    print("SKIPPED %d %s" % (len(skipped), " ".join(skipped)), flush=True)
    print("RESULT stage2b ran=%d failed=%d" % (result.testsRun, failed if ok else max(failed, 1)), flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(run())
