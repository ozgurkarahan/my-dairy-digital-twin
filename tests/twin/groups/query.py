"""Group query: the frozen simulator's own query checks, then the query contract over the history.

    python -B tests/twin/groups/query.py

1. stage-2/check_query_fixtures.py: query_records.run_checks() on the two alarm fixtures
   (tempfile.tempdir = tests/_out/query, process-wide).
2. stage-2/test_query_contract.py main() over the published history data/twin/twin.sqlite
   (read only; trimmed copies under tests/_out/query). Slow: about 10 minutes.
"""
import importlib.util
from pathlib import Path
import re
import sys
import time

TESTS = Path(__file__).resolve().parents[1]                     # tests/twin
sys.path.insert(0, str(TESTS))
import _support  # noqa: E402

EXPECTED = "69 checks + 33 checks, 0 failed"
OUT = _support.out("query")


class _Tee:
    """Copy what a step prints, to read its 'N checks, M failed' line.

    Also notes when each 'PASS ...' or 'FAIL ...' line arrives, so the slow checks can be named.
    """
    def __init__(self, stream):
        self.stream, self.parts = stream, []
        self.mark, self.checks = time.perf_counter(), []

    def write(self, text):
        self.parts.append(text)
        if text.startswith(("PASS ", "FAIL ")) and "\n" not in text.rstrip("\n"):
            now = time.perf_counter()
            self.checks.append((now - self.mark, text[5:].strip()[:100]))
            self.mark = now
        return self.stream.write(text)

    def flush(self):
        self.stream.flush()

    def text(self):
        return "".join(self.parts)


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _step(function, label):
    tee, real = _Tee(sys.stdout), sys.stdout
    start = time.perf_counter()
    sys.stdout = tee
    try:
        code = function()
    finally:
        sys.stdout = real
    # Timing only: the whole step, then each check that took a second or more.
    print(_support.time_line(time.perf_counter() - start, "[step] " + label))
    for seconds, name in tee.checks:
        if seconds >= 1:
            print(_support.time_line(seconds, "%s: %s" % (label, name)))
    found = re.findall(r"^(\d+) checks, (\d+) failed$", tee.text(), re.M)
    ran, failed = (int(found[-1][0]), int(found[-1][1])) if found else (0, 1)
    return code, ran, failed


def run():
    ran = failed = 0
    codes = []
    fixtures = _load("check_query_fixtures", _support.stage("stage-2") / "check_query_fixtures.py")
    code, n, f = _step(fixtures.main, "query fixtures")
    codes.append(code); ran += n; failed += f
    print("STEP query fixtures: %d checks, %d failed (expected 69, 0)" % (n, f), flush=True)

    contract_file = _support.stage("stage-2") / "test_query_contract.py"
    contract = _load("test_query_contract", contract_file)
    sys.argv = [str(contract_file)]                             # --db takes its default: the history
    code, n, f = _step(contract.main, "query contract")
    codes.append(code); ran += n; failed += f
    print("STEP query contract: %d checks, %d failed (expected 33, 0)" % (n, f), flush=True)

    ok = codes == [0, 0] and failed == 0 and ran > 0
    print("RESULT query ran=%d failed=%d" % (ran, failed if ok else max(failed, 1)), flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(run())
