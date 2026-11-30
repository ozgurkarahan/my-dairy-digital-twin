"""Group page: the twin page's own checks, in a real browser (the page work of 15 November 2026).

    python -B tests/twin/groups/page.py

Empties tests/_out/page/runs, starts twin_server.py on _support.PORT with its runs in that folder
(refuses to start if something already listens there), waits for /api/dictionary, runs the scripts
of tests/twin/page/ one after the other, stops the server and checks the port is closed again.
The scripts also use _support.PORT+1 and +2 for two plain file servers of their own (the page with
no records server; the frozen simulator). lab_check.py creates one fresh run. Needs Playwright with
Chromium. Output (screenshots, evidence, server log) in tests/_out/page/.

In the group: lead_check.py, lead_lab.py, lab_check.py, and test_b.py in its phases live, noserver
and trace. Not in the group, run by hand: test_b.py speed (a timing on this machine) and
test_b.py stub / stubreal (the page against invented answers from before the server had
/api/moves; one of their checks, the tag of the first hovered tanker, fails since the
laboratory's label took its room: see tests/README.md).

The six screen lanes' checks (s1_check.py to s6_check.py) are the groups pages1 to pages6, and w1_check.py the
group pagew1: one group per script, each through run() below with its own script, output folder and runs
folder, so the runner can run them side by side.
"""
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402

EXPECTED = ("lead_check 8, lead_lab 7, lab_check 23, test_b live 19, noserver 1, trace 3: "
            "61 checks passed, then port closed")
SCRIPTS = (("lead_check.py",), ("lead_lab.py",), ("lab_check.py",), ("test_b.py", "live"),
           ("test_b.py", "noserver"), ("test_b.py", "trace"))
COUNTS = (8, 7, 23, 19, 1, 3)


def listening(port):
    with socket.socket() as s:
        s.settimeout(2)
        return s.connect_ex(("127.0.0.1", port)) == 0


def script(args, env):
    """Run one check script; echo its output; return (exit code, passed, failed)."""
    done = subprocess.run([sys.executable, "-B", str(_support.stage("page") / args[0]), *args[1:]],
                          cwd=str(_support.ROOT), env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    print(done.stdout, end="", flush=True)
    print(done.stderr, end="", flush=True)
    lines = done.stdout.splitlines()
    return (done.returncode, sum(l.startswith("PASS ") for l in lines),
            sum(l.startswith("FAIL ") for l in lines))


def run(group="page", scripts=SCRIPTS, counts=COUNTS):
    # The cards hold characters outside the Windows code page; the log file is UTF-8.
    if sys.stdout.isatty():
        sys.stdout.reconfigure(errors="backslashreplace")
    else:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    out = _support.out(group)
    runs = out / "runs"
    ran = failed = 0
    busy = [p for p in (_support.PORT, _support.PORT + 1, _support.PORT + 2) if listening(p)]
    if busy:
        print("FAIL port(s) %s already in use; set TWIN_TEST_PORT so that it and the next two are free" % busy)
        print("RESULT %s ran=1 failed=1" % group)
        return 1
    shutil.rmtree(runs, ignore_errors=True)
    runs.mkdir(parents=True)
    env = dict(os.environ, TWIN_RUNS=str(runs), TWIN_PAGE_RUNS=str(runs), PYTHONIOENCODING="utf-8")
    codes, counts_seen = {}, []
    with (out / "server.log").open("w", encoding="utf-8") as log:
        server = subprocess.Popen([sys.executable, "-B", str(_support.SERVER_SCRIPT), "--port", str(_support.PORT)],
                                  cwd=str(_support.ROOT), env=env, stdout=log, stderr=subprocess.STDOUT)
        try:
            for _ in range(200):
                try:
                    urllib.request.urlopen(_support.BASE + "/api/dictionary?as_of=2026-11-03T15:00", timeout=5).read()
                    break
                except OSError:
                    if server.poll() is not None:
                        break
                    time.sleep(0.3)
            for args in scripts:
                name = " ".join(args)
                print("=== page/" + name, flush=True)
                start = time.time()
                code, passed, bad = script(args, env)
                print("--- page/%s: %d passed, %d failed, exit %d, %d s" % (name, passed, bad, code, time.time() - start),
                      flush=True)
                codes[name] = code
                counts_seen.append(passed)
                ran += passed + bad
                failed += bad + (code != 0 and bad == 0)
        finally:
            server.terminate()
            server.wait(timeout=30)
    closed = all(_support.port_closed(p) for p in (_support.PORT, _support.PORT + 1, _support.PORT + 2))
    print(("PASS " if closed else "FAIL ") + "ports %d to %d closed after the check" % (_support.PORT, _support.PORT + 2))
    ran += 1
    failed += not closed
    whole = tuple(counts_seen) == tuple(counts)
    print(("PASS " if whole else "FAIL ") + "every script ran all its checks: %s (expected %s)" % (counts_seen, list(counts)))
    failed += not whole
    print("exit codes:", codes, flush=True)
    print("RESULT %s ran=%d failed=%d" % (group, ran, failed), flush=True)
    return 0 if failed == 0 and all(c == 0 for c in codes.values()) and len(codes) == len(scripts) else 1


if __name__ == "__main__":
    sys.exit(run())
