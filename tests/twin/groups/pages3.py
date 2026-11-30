"""Group pages3: screen lane s3 of the twin page, in a real browser: the caption line, words and assumptions.

    python -B tests/twin/groups/pages3.py

tests/twin/page/s3_check.py: what the lane brought back on the page, proved against the database or the
API at several clock times and on fresh runs. Run exactly as group page (its run()): own server on
_support.PORT with its runs under tests/_out/pages3/runs, the script, the server stopped, the ports closed.
One group per lane, so the runner can run the six side by side (python -B tests/run_all.py --jobs 6):
as one group they took 25 minutes one after the other.
"""
import importlib.util
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))   # tests/twin
import _support  # noqa: E402,F401

EXPECTED = "s3_check 41: 41 checks passed, then port closed"
SCRIPTS = (("s3_check.py",),)
COUNTS = (41,)


def run():
    spec = importlib.util.spec_from_file_location("page_group", HERE / "page.py")
    page = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(page)
    return page.run("pages3", SCRIPTS, COUNTS)


if __name__ == "__main__":
    sys.exit(run())
