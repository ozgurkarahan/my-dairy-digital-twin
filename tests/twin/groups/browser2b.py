"""Group browser2b: the twin page on the history (normal life) and on a fresh alarm run.

Runs stage-2b/browser_2b.py, which starts its own server on _support.PORT, creates and
deletes the run stage2b-browser in data/runs, and stops the server. Needs Playwright with
Chromium. Output in tests/_out/browser2b/.
"""
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402

EXPECTED = "10/10"


def run():
    _support.out("browser2b")
    done = subprocess.run([sys.executable, "-B", str(_support.stage("stage-2b") / "browser_2b.py")],
                          cwd=str(_support.ROOT), capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    print(done.stdout, end="", flush=True)
    print(done.stderr, end="", flush=True)
    lines = done.stdout.splitlines()
    passed = sum(l.startswith("PASS ") for l in lines)
    failed = sum(l.startswith("FAIL ") for l in lines)
    failed += done.returncode != 0 and failed == 0
    print("RESULT browser2b ran=%d failed=%d" % (passed + failed, failed), flush=True)
    return 0 if done.returncode == 0 and failed == 0 and passed == 10 else 1


if __name__ == "__main__":
    sys.exit(run())
