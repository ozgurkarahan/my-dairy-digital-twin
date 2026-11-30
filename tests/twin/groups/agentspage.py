"""Group agentspage: the agents' parts of the twin page, in a real browser, no model.

    python -B tests/twin/groups/agentspage.py

Eight scripts, one after the other, on one server of the group's own (_support.PORT, runs under
tests/_out/agentspage/runs): tests/twin/agents/run_live_check.py ("Run live", the clock that waits, no
advance from a link), ask_check.py (the tab "Ask") and decisions_check.py ("Your decisions", the signature,
the agents' drafts in the notice tab) and supervisor_shown_check.py (what the Incident Supervisor checked, shown under
each agent run and in its reader) and procedures_page_check.py (the dairy's procedures in the sheet "Waits for you":
the head, the list, the reader) and steps_page_check.py (the steps of the recall procedure and the Supervisor's status line, from the
read /api/procedure). Each mocks /api/agent-jobs with page.route and records hand-made agent
runs through the real API; signatures go through the real POST /api/actions. The eighth, planned_page_check.py (wave 5: the
planned actions after the signature, "Start the drafts", one approval per kind, a refusal, a reload), starts its own server
on TWIN_PLANNED_PORT (default 8857) whose agent command is the stub Supervisor; it mocks nothing.
They are sensitive to the machine's load: a failure must be repeated alone before it is believed.
"""
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import urllib.request

HERE = Path(__file__).resolve().parent
sys.path[:] = [p for p in sys.path if Path(p or ".").resolve() != HERE]
sys.path.insert(0, str(HERE.parent))   # tests/twin
import _support  # noqa: E402

GROUP = "agentspage"
SCRIPTS = ("run_live_check.py", "ask_check.py", "decisions_check.py", "supervisor_shown_check.py",
           "procedures_page_check.py", "steps_page_check.py", "mail_page_check.py", "planned_page_check.py")
COUNTS = (28, 27, 42, 25, 23, 27, 57, 22)      # review 5F: decisions +1 (#122), planned_page +2 (#126); decisions +1 (#112)
EXPECTED = ("run_live 28, ask 27, decisions 42, supervisor_shown 25, procedures_page 23, steps_page 27, mail_page 57, "
            "planned_page 22: 250 checks passed, then port closed")


def listening(port):
    with socket.socket() as s:
        s.settimeout(2)
        return s.connect_ex(("127.0.0.1", port)) == 0


def run():
    if sys.stdout.isatty():
        sys.stdout.reconfigure(errors="backslashreplace")
    else:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    out = _support.out(GROUP)
    runs = out / "runs"
    if listening(_support.PORT):
        print("FAIL port %d already in use; set TWIN_TEST_PORT to a free one" % _support.PORT)
        print("RESULT %s ran=1 failed=1" % GROUP)
        return 1
    shutil.rmtree(runs, ignore_errors=True)
    runs.mkdir(parents=True)
    env = dict(os.environ, TWIN_RUNS=str(runs), PYTHONIOENCODING="utf-8")
    env.pop("TWIN_AGENT_COMMAND", None)        # no real agent can be started from this group
    passed, failed, seen = 0, 0, []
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
            for name in SCRIPTS:
                print("=== agents/%s" % name, flush=True)
                done = subprocess.run([sys.executable, "-B", str(_support.TESTS / "agents" / name) if hasattr(_support, "TESTS")
                                       else str(HERE.parent / "agents" / name), "--base", _support.BASE,
                                       "--out", str(out / name.replace("_check.py", ""))],
                                      cwd=str(_support.ROOT), env=env, capture_output=True, text=True,
                                      encoding="utf-8", errors="replace")
                text = (done.stdout or "") + (done.stderr or "")
                print(text, flush=True)
                p = len(re.findall(r"^PASS ", text, flags=re.M))
                f = len(re.findall(r"^FAIL ", text, flags=re.M))
                if done.returncode != 0 and f == 0:
                    f = 1
                    print("FAIL %s ended with exit code %d" % (name, done.returncode))
                seen.append(p)
                passed += p
                failed += f
        finally:
            server.terminate()
            try:
                server.wait(timeout=20)
            except subprocess.TimeoutExpired:
                server.kill()
    closed = not listening(_support.PORT)
    print(("PASS" if closed else "FAIL") + " port %d closed after the checks" % _support.PORT)
    failed += 0 if closed else 1
    if tuple(seen) != COUNTS:
        print("FAIL every script ran all its checks: %s (expected %s)" % (seen, list(COUNTS)))
        failed += 1
    print("EXPECTED", EXPECTED)
    print("RESULT %s ran=%d failed=%d" % (GROUP, passed + failed, failed), flush=True)
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(run())
