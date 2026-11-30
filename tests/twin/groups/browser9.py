"""Group browser9: a person confirms the line stop in the twin page, then MCP reads the decision.

Deletes the runs stage9-browser and stage9-no-stop from data/runs, starts twin_server.py on
_support.PORT (refuses to start if something already listens there), waits for
/api/dictionary, runs stage-9/browser_checks.py then stage-9/mcp_actions_check.py, stops the
server and checks the port is closed again. Needs Playwright with Chromium.
Output (screenshots, evidence, server and MCP logs) in tests/_out/browser9/.
"""
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402

EXPECTED = "18 browser checks passed, then MCP ACTION READS: all passed (10 checks), port closed"
RUNS = ("stage9-browser", "stage9-no-stop")


def listening():
    with socket.socket() as s:
        s.settimeout(2)
        return s.connect_ex(("127.0.0.1", _support.PORT)) == 0


def script(path):
    """Run one check script; echo its output; return (exit code, passed, failed)."""
    start = time.perf_counter()
    done = subprocess.run([sys.executable, "-B", str(path)], cwd=str(_support.ROOT),
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    print(done.stdout, end="", flush=True)
    print(done.stderr, end="", flush=True)
    print(_support.time_line(time.perf_counter() - start, "[step] " + path.name), flush=True)
    lines = done.stdout.splitlines()
    return (done.returncode, sum(l.startswith("PASS ") for l in lines),
            sum(l.startswith("FAIL ") for l in lines))


def run():
    out = _support.out("browser9")
    ran = failed = 0
    if listening():
        print("FAIL port %d is already in use; set TWIN_TEST_PORT to a free port" % _support.PORT)
        print("RESULT browser9 ran=1 failed=1")
        return 1
    for name in RUNS:
        shutil.rmtree(_support.paths.RUNS / name, ignore_errors=True)
    codes = {}
    began = time.perf_counter()
    with (out / "server.log").open("w", encoding="utf-8") as log:
        server = subprocess.Popen([sys.executable, "-B", str(_support.SERVER_SCRIPT), "--port", str(_support.PORT)],
                                  cwd=str(_support.ROOT), stdout=log, stderr=subprocess.STDOUT)
        try:
            for _ in range(200):
                try:
                    urllib.request.urlopen(_support.BASE + "/api/dictionary?as_of=2026-11-03T15:00", timeout=5).read()
                    break
                except OSError:
                    if server.poll() is not None:
                        break
                    time.sleep(0.3)
            print(_support.time_line(time.perf_counter() - began, "[step] server start and first answer"), flush=True)
            for name in ("browser_checks.py", "mcp_actions_check.py"):
                print("=== stage-9/" + name, flush=True)
                code, passed, bad = script(_support.stage("stage-9") / name)
                codes[name] = code
                ran += passed + bad
                failed += bad + (code != 0 and bad == 0)
        finally:
            server.terminate()
            server.wait(timeout=30)
    closed = _support.port_closed(_support.PORT)
    print(("PASS " if closed else "FAIL ") + "port %d closed after the check" % _support.PORT)
    ran += 1
    failed += not closed
    print("exit codes:", codes, flush=True)
    print("RESULT browser9 ran=%d failed=%d" % (ran, failed), flush=True)
    return 0 if failed == 0 and all(c == 0 for c in codes.values()) and len(codes) == 2 else 1


if __name__ == "__main__":
    sys.exit(run())
