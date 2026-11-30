"""Group pagelayout: the new layout of the view after an alarm (wave L), behind the address flag `&layout=b`, in a real browser.

    python -B tests/twin/groups/pagelayout.py

tests/twin/page/layout_check.py, part by part (one entry of SCRIPTS per part; l4 is added by its own task).
Run exactly as group page (its run()): own server on _support.PORT with its runs under tests/_out/pagelayout/runs, the script,
the server stopped, the ports closed. Part l1 is the frame: the model against the API, the heights, the controls of today's
top rows, the keys, the bottom line with the four marks, a fault in red, the clock that waits.
"""
import importlib.util
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))   # tests/twin
import _support  # noqa: E402,F401

EXPECTED = "layout_check l1 99, l2 117, l3 78, l4 78: 372 checks passed, then port closed"
SCRIPTS = (("layout_check.py", "l1"), ("layout_check.py", "l2"), ("layout_check.py", "l3"), ("layout_check.py", "l4"))
COUNTS = (99, 117, 78, 78)


def run():
    spec = importlib.util.spec_from_file_location("page_group", HERE / "page.py")
    page = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(page)
    return page.run("pagelayout", SCRIPTS, COUNTS)


if __name__ == "__main__":
    sys.exit(run())
