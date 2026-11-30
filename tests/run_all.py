"""Run the twin's test groups, each in its own process, and say where the time went.

    python -B tests/run_all.py                 every group, one after the other
    python -B tests/run_all.py stage1 query    only these groups
    python -B tests/run_all.py --jobs 4        up to four groups at the same time
    python -B tests/run_all.py --list          the group names
    python -B tests/run_all.py --timings       the summary of the last run; nothing is run

A group is a file tests/twin/groups/<name>.py with a function run() that returns 0 when
every test passed, and a line EXPECTED = "13/13" saying what a full pass looks like.
Each group's output goes to tests/_out/<name>.log; the summary is tests/_out/summary.txt.
Groups that need a browser are named browser*, and page; they need Playwright with Chromium.

Time. tests/twin/_support.py makes every group print a line "TIME <seconds>s <test>" per test.
The summary lists them, the 15 slowest first, and marks a single test over 60 seconds SLOW.

--jobs N (default 1: as before, no setting is changed). With N > 1 each running group gets
its own TWIN_TEST_PORT, taken from --port-base (default 8783) upwards, and holds it until it
ends; a group that finds no free port waits. Groups of the serial lane (SERIAL below) never
run at the same time as each other. Every other group gets a private runs folder
(TWIN_RUNS = tests/_out/<name>/private-runs), so nothing but the serial lane can write in data/runs.
--ports K limits how many ports are used (default: one per job).
--timeout S stops a group (and the server or browser it started) after S seconds and counts it as failed.
The summary is rewritten after every group, so a run that is stopped still leaves one.
"""
import argparse
import ast
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
GROUPS = ROOT / "tests" / "twin" / "groups"
OUT = Path(os.environ.get("TWIN_TEST_OUT") or ROOT / "tests" / "_out")   # the same setting as tests/twin/_support.py
SUMMARY = OUT / "summary.txt"

# Quick groups first, so a broken move shows early.
# No group file may be named after an installed package (a file mcp.py here would hide the real one).
ORDER = ["stage1", "rulefixes", "stage2b", "reads", "hardening", "engine", "backend", "live",
         "engactions", "mcpdoor", "actions", "query", "browser9", "browser2b"]

# The serial lane. These groups work in the shared runs folder data/runs: browser9 and browser2b create and
# delete runs there through a twin server on TWIN_TEST_PORT. One at a time, and nobody else in data/runs.
# (mcpdoor left the lane on issue 73: it makes its own two runs in tests/_out/mcp/runs.)
# tests/twin/agents/panel_check.py is the same kind but is not a group: run it alone.
SERIAL = {"browser9", "browser2b"}

PORT_BASE = 8783
PORT_STEP = 4                 # ports given out are this far apart: the group page also uses its port +1 and +2
RESERVED = {8765, 8766}       # the owner's page server and twin server: never a test port
SLOW = 60                     # seconds; a single test above this is marked SLOW
SLOWEST = 15                  # how many tests the "Slowest tests" section lists


def names():
    found = sorted(p.stem for p in GROUPS.glob("*.py") if not p.stem.startswith("_"))
    return [n for n in ORDER if n in found] + [n for n in found if n not in ORDER]


def expected(name):
    """The group's EXPECTED line, read from its file without running it."""
    found = re.search(r"^EXPECTED = (.+)$", (GROUPS / (name + ".py")).read_text(encoding="utf-8"), re.M)
    try:
        return str(ast.literal_eval(found.group(1))) if found else "(no EXPECTED line)"
    except (SyntaxError, ValueError):
        return found.group(1)


def read_log(name):
    """What the group's log says: its last RESULT line and every TIME line, in order."""
    result, times, last = None, [], ""
    path = OUT / (name + ".log")
    if path.exists():
        for text in path.read_text(encoding="utf-8", errors="replace").splitlines():
            last = text.strip() or last
            timed = re.match(r"TIME\s+(\d+(?:\.\d+)?)s\s+(.+)$", text)
            if timed:
                times.append((float(timed.group(1)), timed.group(2).strip()))
            elif text.startswith("RESULT "):
                result = text.split(" ", 2)[-1]
    # A group that was stopped has no RESULT line: its last line names the test it was in.
    return result or "(no RESULT line; the log ends with: %s)" % last[:150], times


def stop(child):
    """Stop a group and whatever it started (a twin server, a browser)."""
    if child.poll() is None:
        if os.name == "nt":
            subprocess.call(["taskkill", "/PID", str(child.pid), "/T", "/F"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            child.kill()
    child.wait()


def run_group(name, port=None, runs=None, children=None, timeout=None):
    """Run one group in its own process; return its exit code and how long it took."""
    env = None                                    # None: the group inherits this process's settings
    if port is not None or runs is not None:
        env = dict(os.environ)
        if port is not None:
            env["TWIN_TEST_PORT"] = str(port)
        if runs is not None:
            env["TWIN_RUNS"] = str(runs)
    start = time.time()
    with (OUT / (name + ".log")).open("w", encoding="utf-8", errors="replace") as log:
        child = subprocess.Popen([sys.executable, "-B", str(GROUPS / (name + ".py"))],
                                 cwd=str(ROOT), stdout=log, stderr=subprocess.STDOUT, env=env)
        if children is not None:
            children[name] = child
        try:
            code = child.wait(timeout)
        except subprocess.TimeoutExpired:
            stop(child)
            code = "stopped after %d s, --timeout" % timeout
    return code, time.time() - start


def line(o):
    status = "PASS" if o["code"] == 0 else "FAIL (exit %d)" % o["code"] if isinstance(o["code"], int) \
        else "FAIL (%s)" % o["code"]
    text = "%-11s %s  %4ds" % (o["name"], status, o["seconds"])
    text += "  expected: %s | result: %s" % (o["expected"], o["result"])
    slow = sum(seconds > SLOW for seconds, _ in o["times"])
    if slow:
        text += " | SLOW: %d over %ds" % (slow, SLOW)
    if o["port"] is not None:
        text += " | port %d, +%ds to +%ds" % (o["port"], o["started"], o["started"] + o["seconds"])
    return text


def slowest(outcomes):
    timed = sorted(((seconds, o["name"], label) for o in outcomes for seconds, label in o["times"]),
                   key=lambda t: -t[0])
    lines = ["Slowest tests"]
    for rank, (seconds, group, label) in enumerate(timed[:SLOWEST], 1):
        lines.append("%3d. %8.2fs  %-11s %s%s" % (rank, seconds, group, label, "  SLOW" if seconds > SLOW else ""))
    return lines if timed else lines + ["  (no group printed a TIME line)"]


def summary(outcomes, wall, jobs, left=0):
    """The text of tests/_out/summary.txt; its last line is the total wall time."""
    lines = [line(o) for o in outcomes] + [""] + slowest(outcomes) + ["", "Every timed test, by group"]
    for o in outcomes:
        steps = [seconds for seconds, label in o["times"] if label.startswith("[step]")]
        inside = sum(steps or [seconds for seconds, _ in o["times"]])   # steps contain their checks
        lines.append("%s  (%ds; %ds of it in no TIME line: start, imports, what runs after the tests, "
                     "or the test that was running when the group was stopped)"
                     % (o["name"], o["seconds"], max(0, o["seconds"] - inside)))
        lines += ["  %8.2fs  %s%s" % (seconds, label, "  SLOW" if seconds > SLOW else "")
                  for seconds, label in o["times"]] or ["  (no TIME line in the log)"]
    total = sum(o["seconds"] for o in outcomes)
    note = "; NOT FINISHED: %d group(s) still to end" % left if left else ""
    return lines + ["", "Total wall time: %ds (the groups add up to %ds; --jobs %d%s)" % (wall, total, jobs, note)]


def claim(ports):
    """Refuse a port that is not free; hold the others until this runner ends.

    The hold is a UDP socket of the same number: it leaves the TCP port to the tests, a second
    runner asking for the same port cannot bind it, and the system frees it when this process ends.
    """
    def refuse(port, why):
        print("Refused: port %d %s. Nothing was run." % (port, why))
        sys.exit(2)

    for port in ports:
        if port in RESERVED or not 1024 <= port <= 65535:
            refuse(port, "is not a test port (8765 and 8766 are the owner's servers)")
    held = []
    for port in ports:
        with socket.socket() as probe:
            probe.settimeout(2)
            if probe.connect_ex(("127.0.0.1", port)) == 0:
                refuse(port, "already has something listening on it; choose another --port-base")
        guard = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            guard.bind(("127.0.0.1", port))
        except OSError:
            refuse(port, "is held by another test runner; choose another --port-base")
        held.append(guard)
    return held


def run_lanes(wanted, jobs=1, ports=None, run=run_group, timeout=None, each=None):
    """Run the groups in `jobs` lanes; return one outcome per group, in the order asked.

    A group starts only when a port is free (if ports are given) and, for a group of the serial
    lane, when no other group of the serial lane is running. With one job the order is `wanted`.
    `each` is called with the outcomes so far every time a group ends.
    """
    pending, running, done, children, told = list(wanted), {}, {}, {}, set()
    free = sorted(ports) if ports else None
    turn = threading.Condition()
    began = time.time()

    def choose():
        """The group that may start now, or None and why the first one waits."""
        if free is not None and not free:
            return None, "%s waits for a free port (%s)" % (
                pending[0], ", ".join("%d is held by %s" % (p, n) for n, p in running.items()))
        busy = [n for n in running if n in SERIAL]
        if jobs > 1 and not busy:                 # the serial lane is one long chain: keep it going
            for name in pending:
                if name in SERIAL:
                    return name, None
        for name in pending:
            if not (name in SERIAL and busy):
                return name, None
        return None, "%s waits for the serial lane (%s is running)" % (pending[0], busy[0])

    def lane():
        while True:
            with turn:
                while True:
                    if not pending:
                        return
                    name, why = choose()
                    if name:
                        break
                    if why not in told:
                        told.add(why)
                        print("queued: " + why, flush=True)
                    turn.wait()
                pending.remove(name)
                port = free.pop(0) if free is not None else None
                running[name] = port
            started = time.time() - began
            runs = OUT / name / "private-runs" if jobs > 1 and name not in SERIAL else None
            try:
                code, seconds = run(name, port, runs, children, timeout)
            except Exception as error:  # noqa: BLE001  (reported as a failed group)
                code, seconds = "runner error: %s" % error, time.time() - began - started
            result, times = read_log(name)
            outcome = dict(name=name, code=code, seconds=seconds, started=started, port=port,
                           expected=expected(name), result=result, times=times)
            with turn:
                del running[name]
                if port is not None:
                    free.append(port)
                    free.sort()
                done[name] = outcome
                print(line(outcome), flush=True)
                if each:
                    each([done[n] for n in wanted if n in done])
                turn.notify_all()

    lanes = [threading.Thread(target=lane, daemon=True) for _ in range(jobs)]
    for thread in lanes:
        thread.start()
    try:
        while any(thread.is_alive() for thread in lanes):
            time.sleep(0.2)
    except KeyboardInterrupt:
        with turn:
            not_run = list(pending)
            pending.clear()
            turn.notify_all()
        for child in list(children.values()):
            stop(child)
        for thread in lanes:
            thread.join(30)
        print("Interrupted; not run: %s" % (", ".join(not_run) or "none"), flush=True)
    return [done[name] for name in wanted if name in done]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("groups", nargs="*", help="group names; none means every group")
    parser.add_argument("--list", action="store_true", help="print the group names")
    parser.add_argument("--timings", action="store_true", help="print the summary of the last run")
    parser.add_argument("--jobs", type=int, default=1, help="how many groups may run at the same time (default 1)")
    parser.add_argument("--port-base", type=int, help="first TWIN_TEST_PORT to give out (default %d when --jobs > 1)" % PORT_BASE)
    parser.add_argument("--ports", type=int, help="how many ports to use from the base (default: one per job)")
    parser.add_argument("--timeout", type=float, help="seconds one group may take before it is stopped and "
                        "counted as failed (default: no limit)")
    args = parser.parse_args()
    if args.list:
        print("\n".join(names()))
        return 0
    if args.timings:
        print(SUMMARY.read_text(encoding="utf-8") if SUMMARY.exists() else "No summary yet: run some groups first.\n", end="")
        return 0
    unknown = [n for n in args.groups if n not in names()]
    if unknown:
        print("Unknown group(s): %s. Known: %s" % (", ".join(unknown), ", ".join(names())))
        return 2
    if args.jobs < 1 or (args.ports is not None and args.ports < 1):
        print("--jobs and --ports must be 1 or more.")
        return 2
    wanted = list(dict.fromkeys(args.groups or names()))
    ports = None                                  # one job and no port option: nothing is set, as before
    if args.jobs > 1 or args.port_base is not None or args.ports is not None:
        base = PORT_BASE if args.port_base is None else args.port_base
        ports = [base + PORT_STEP * i for i in range(args.ports or args.jobs)]
    held = claim(ports) if ports else []
    OUT.mkdir(parents=True, exist_ok=True)
    start = time.time()

    def save(outcomes):
        """Write the summary; called after every group, so a run that is stopped leaves one too."""
        text = summary(outcomes, time.time() - start, args.jobs, len(wanted) - len(outcomes))
        SUMMARY.write_text("\n".join(text) + "\n", encoding="utf-8")
        return text

    save([])
    try:
        outcomes = run_lanes(wanted, args.jobs, ports, timeout=args.timeout, each=save)
    finally:
        for guard in held:
            guard.close()
    print("\n".join([""] + slowest(outcomes) + save(outcomes)[-2:]), flush=True)
    return 1 if len(outcomes) < len(wanted) or any(o["code"] != 0 for o in outcomes) else 0


if __name__ == "__main__":
    sys.exit(main())
