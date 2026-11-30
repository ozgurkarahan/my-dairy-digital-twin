"""Group pages6: screen lane s6 of the twin page, in a real browser: the page after a lab result (customers, the calculated notice).

    python -B tests/twin/groups/pages6.py

tests/twin/page/s6_check.py: what the lane brought back on the page, proved against the database or the
API at several clock times and on fresh runs. Run exactly as group page (its run()): own server on
_support.PORT with its runs under tests/_out/pages6/runs, the script, the server stopped, the ports closed.
One group per lane, so the runner can run the six side by side (python -B tests/run_all.py --jobs 6):
as one group they took 25 minutes one after the other.
"""
import importlib.util
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))   # tests/twin
import _support  # noqa: E402,F401

EXPECTED = "s6_check 98: 98 checks passed, then port closed"
SCRIPTS = (("s6_check.py",),)
COUNTS = (98,)


def run():
    spec = importlib.util.spec_from_file_location("page_group", HERE / "page.py")
    page = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(page)
    return page.run("pages6", SCRIPTS, COUNTS)


if __name__ == "__main__":
    sys.exit(run())
