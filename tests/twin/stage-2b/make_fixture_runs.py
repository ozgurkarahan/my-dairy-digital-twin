"""Make the two runs the stage 6 MCP test reads: browser-a-parties-3 (SL-3 swab reported detected) and
browser-c-parties-3 (pack of L263051A), both at 2026-11-03T15:00 on the stage 2b history, as stage 5's
browser check made them, in the runs folder (TWIN_RUNS, else data/runs/).
The group mcpdoor runs this file itself, in its own runs folder tests/_out/mcp/runs (issue 73).
By hand, from the repository root: python -B tests/twin/stage-2b/make_fixture_runs.py"""
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402, F401
import twin_server as api  # noqa: E402

AT = "2026-11-03T15:00"


def make():
    with sqlite3.connect(api.DATABASES["twin"].resolve().as_uri() + "?mode=ro", uri=True) as c:
        a = c.execute("SELECT sample_id FROM lims_samples WHERE equipment_id='SL-3' AND site='blade' "
                      "AND t_taken='2026-11-01T10:30'").fetchone()[0]
        cc = c.execute("SELECT sample_id FROM lims_samples WHERE sample_type='product' AND lot_id='L263051A'").fetchone()[0]
    for run, sid in (("browser-a-parties-3", a), ("browser-c-parties-3", cc)):
        print(run, api.write("runs", {"run": run, "as_of": AT})["data"], flush=True)
        data = api.write("intake", {"run": run, "as_of": AT,
                                    "email": "Sample: %s\nResult: detected\nReport: Synthetic report." % sid})["data"]
        print(run, sid, data["classification"], len(data["holds"]), flush=True)


if __name__ == "__main__":
    make()
