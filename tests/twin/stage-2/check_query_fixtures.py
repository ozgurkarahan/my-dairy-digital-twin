"""Run the unchanged query checks of the frozen simulator (query_records.run_checks) with scratch
writes confined to the output folder tests/_out/query.

    python -B tests/twin/stage-2/check_query_fixtures.py
"""

from contextlib import redirect_stdout
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402  (puts the frozen deck/sim on the import path)
import query_records  # noqa: E402

OUT = _support.out("query")


def main():
    tempfile.tempdir = str(OUT)   # process-wide, as the old runner did
    log_path = OUT / "query-fixture-check.log"
    with log_path.open("w", encoding="utf-8") as log:
        # The checks run unchanged; only the page cache of the connections they open is larger.
        with redirect_stdout(log), _support.page_cache(query_records):
            code = query_records.run_checks()
    print(log_path.read_text(encoding="utf-8"), flush=True)
    return code


if __name__ == "__main__":
    sys.exit(main())
