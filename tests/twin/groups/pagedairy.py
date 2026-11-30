"""Group pagedairy: the new live 3D dairy (frontend/twin-dairy.html, wave 2 of #209, checks #231), in a real browser.

    python -B tests/twin/groups/pagedairy.py

tests/twin/page/dairy_check.py: what the new page draws is what the records say at its clock (tankers, silos, pasteurisers,
vats, lines, ripening, every pallet in its recorded bin, held pallets, trailers at the dock, the alarm row, the panels'
figures), proved against the API on the history at three times and on a fresh run with alarm A; the reads (GET only, one
set per clock step, none per frame); a time after the run's cursor; play equals a jump; Follow; the guided journey;
the twin's frame with v3=dairy; wave 3 (eye-level scenes, cold store, map, in headed Edge); the plant model in the map (#262, #263, twin.html with &plant=3d, in headed Edge). Run exactly as group page (its run()): own server on _support.PORT with its runs under
tests/_out/pagedairy/runs, the script, the server stopped, the ports closed.
"""
import importlib.util
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))   # tests/twin
import _support  # noqa: E402,F401

EXPECTED = "dairy_check 166: 166 checks passed, then port closed"
SCRIPTS = (("dairy_check.py",),)
COUNTS = (166,)


def run():
    spec = importlib.util.spec_from_file_location("page_group", HERE / "page.py")
    page = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(page)
    return page.run("pagedairy", SCRIPTS, COUNTS)


if __name__ == "__main__":
    sys.exit(run())
