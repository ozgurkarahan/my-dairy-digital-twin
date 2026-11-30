"""Check the runner's own rules without running any group (a few seconds).

    python -B tests/runner_check.py

Every group name goes through tests/run_all.py's lanes with a stand-in that sleeps instead of
testing and notes when it ran, with which port and which runs folder. Then:
- one job keeps the order of --list and sets nothing;
- with four jobs, two groups of the serial lane never overlap, two groups running at the same
  time never have the same port, and every group outside the serial lane has a runs folder of its own;
- with four jobs and one port, groups queue: never two at the same time.
"""
import contextlib
import io
from pathlib import Path
import sys
import threading
import time

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_all  # noqa: E402

NAMES = run_all.names()
SERIAL = set(run_all.SERIAL)
CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + (" | " + str(detail) if detail else ""), flush=True)


def lanes(jobs, ports):
    """Run every group name through the lanes; return (name, start, end, port, runs) per group."""
    seen, lock = [], threading.Lock()

    def stand_in(name, port, runs, children, timeout):
        start = time.perf_counter()
        time.sleep(0.15 if name in SERIAL else 0.05)
        with lock:
            seen.append((name, start, time.perf_counter(), port, runs))
        return 0, 0.0

    with contextlib.redirect_stdout(io.StringIO()) as said:
        outcomes = run_all.run_lanes(NAMES, jobs, ports, run=stand_in)
    return seen, outcomes, said.getvalue()


def overlaps(seen):
    return [(a[0], b[0]) for i, a in enumerate(seen) for b in seen[i + 1:] if a[1] < b[2] and b[1] < a[2]]


def main():
    check("the serial lane names existing groups", SERIAL <= set(NAMES), sorted(SERIAL))

    seen, outcomes, _ = lanes(1, None)
    check("one job: the order of --list, every group once",
          [s[0] for s in seen] == NAMES == [o["name"] for o in outcomes])
    check("one job: no port and no runs folder is set", all(s[3] is None and s[4] is None for s in seen))
    check("one job: no two groups at the same time", not overlaps(seen))

    ports = [8783, 8784, 8785, 8786]
    seen, outcomes, _ = lanes(4, ports)
    together = overlaps(seen)
    by_name = {s[0]: s for s in seen}
    check("four jobs: every group ran once", sorted(s[0] for s in seen) == sorted(NAMES))
    check("four jobs: groups did run at the same time", len(together) > 0, "%d pairs" % len(together))
    check("four jobs: serial-lane groups never overlap",
          not [p for p in together if set(p) <= SERIAL])
    check("four jobs: two groups at the same time never share a port",
          not [p for p in together if by_name[p[0]][3] == by_name[p[1]][3]])
    check("four jobs: every port comes from the given ports", {s[3] for s in seen} <= set(ports))
    check("four jobs: serial-lane groups keep the shared runs folder",
          all(by_name[n][4] is None for n in SERIAL))
    private = [str(by_name[n][4]) for n in NAMES if n not in SERIAL]
    check("four jobs: every other group has a runs folder of its own",
          "None" not in private and len(set(private)) == len(private))
    check("four jobs: outcomes come back in the order asked", [o["name"] for o in outcomes] == NAMES)

    seen, _, said = lanes(4, [8783])
    check("four jobs, one port: every group ran once", sorted(s[0] for s in seen) == sorted(NAMES))
    check("four jobs, one port: never two groups at the same time", not overlaps(seen), overlaps(seen)[:3])
    check("four jobs, one port: the wait is announced", "waits for a free port (8783 is held by" in said)

    print("%d checks, %d failed" % (len(CHECKS), CHECKS.count(False)))
    return int(not all(CHECKS))


if __name__ == "__main__":
    sys.exit(main())
