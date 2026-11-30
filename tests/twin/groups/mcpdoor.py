"""Group mcpdoor: the read-only MCP door through real twin_mcp.py subprocesses (stage-6/test_mcp.py).

The test reads two runs, browser-a-parties-3 and browser-c-parties-3. The group makes them itself, fresh,
in its own runs folder tests/_out/mcp/runs (TWIN_RUNS, also seen by the MCP subprocesses), with
tests/twin/stage-2b/make_fixture_runs.py; it reads no data/runs of any checkout (issue 73).
Test 07 checks that nothing listens on _support.PORT. Output in tests/_out/mcp/.
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

# Before anything imports twin_paths, which reads TWIN_RUNS once. The same output root as _support.OUT_ROOT.
RUNS = Path(os.environ.get("TWIN_TEST_OUT") or Path(__file__).resolve().parents[3] / "tests" / "_out") / "mcp" / "runs"
os.environ["TWIN_RUNS"] = str(RUNS)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402

EXPECTED = "7/7"


def run():
    shutil.rmtree(RUNS, ignore_errors=True)
    RUNS.mkdir(parents=True)
    # In its own process, as the runs were made before: nothing of the write path stays open in this one.
    made = subprocess.run([sys.executable, "-B", str(_support.stage("stage-2b") / "make_fixture_runs.py")],
                          cwd=str(_support.ROOT))
    if made.returncode:
        print("RESULT mcpdoor ran=0 failed=1 (the fixture runs could not be made)", flush=True)
        return 1
    sys.path.insert(0, str(_support.stage("stage-6")))
    import test_mcp
    suite = unittest.defaultTestLoader.loadTestsFromModule(test_mcp)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    failed = len(result.failures) + len(result.errors) + len(result.skipped)
    print("RESULT mcpdoor ran=%d failed=%d" % (result.testsRun, failed), flush=True)
    return 0 if result.wasSuccessful() and failed == 0 and result.testsRun == 7 else 1


if __name__ == "__main__":
    sys.exit(run())
