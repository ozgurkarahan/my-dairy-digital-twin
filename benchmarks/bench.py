"""The benchmark: measure, record by date and commit, compare with the accepted baseline, report.

    python -B benchmarks/bench.py run --tier quick            # no model; about 10 minutes
    python -B benchmarks/bench.py run --tier full             # quick + the mock recalls on 10 seeds
    python -B benchmarks/bench.py compare [RECORD]            # the latest record (or RECORD) against the baseline
    python -B benchmarks/bench.py accept RECORD               # make RECORD the baseline of its machine and tier
    python -B benchmarks/bench.py report                      # write benchmarks/results/REPORT.md
    python -B benchmarks/bench.py list                        # the records, oldest first
    python -B benchmarks/bench.py selftest                    # the benchmark's own tests; no server, no model

Run with an interpreter that has Playwright and its Chromium (tests/README.md, "Two machine notes").
A measuring run takes the machine's heavy-tests lock (C:\\Users\\<you>\\recall-locks, see its README) so that
no test run or other measurement loads the machine at the same time. How to read the results: benchmarks/README.md.
Exit codes of run and compare: 0 PASS or no baseline yet, 1 FAIL, 2 FLAG, 3 not compared.
"""
import argparse
import os
from pathlib import Path
import sys
import time
import traceback
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from benchmarks import compare as cmp  # noqa: E402
from benchmarks import core  # noqa: E402

LOCK_DIR = Path(os.environ.get("BENCH_LOCK_DIR") or Path.home() / "recall-locks")
EXIT = {"PASS": 0, "NO BASELINE": 0, "FAIL": 1, "FLAG": 2, "NOT COMPARED": 3}


class Lock:
    """The machine-wide heavy-tests lock: created atomically, retried every 15 s, never taken while another
    session's reservation (heavy-tests.next) waits. Nothing happens when the lock folder does not exist."""

    def __init__(self, what, enabled=True):
        self.path = LOCK_DIR / "heavy-tests.lock"
        self.next = LOCK_DIR / "heavy-tests.next"
        self.what, self.enabled, self.held = what, enabled and LOCK_DIR.is_dir(), False

    def __enter__(self):
        if not self.enabled:
            return self
        who = os.environ.get("BENCH_WHO", "34d61cc0-performance-benchmark")
        waited = 0
        while True:
            try:
                reserved = who not in self.next.read_text(encoding="utf-8", errors="replace")
            except OSError:
                reserved = False
            if not reserved:
                try:
                    fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                    os.write(fd, ("%s %s %s" % (who, self.what, time.strftime("%Y-%m-%dT%H:%M:%S"))).encode())
                    os.close(fd)
                    self.held = True
                    return self
                except FileExistsError:
                    pass
            if waited % 300 == 0:
                print("waiting for %s%s" % (self.path, " (reserved)" if reserved else ""), flush=True)
            time.sleep(15)
            waited += 15

    def __exit__(self, *exc):
        if self.held:
            self.path.unlink(missing_ok=True)


def log(msg):
    print("[%s] %s" % (time.strftime("%H:%M:%S"), msg), flush=True)


def show(result):
    for line in cmp.lines_for(result):
        print(line)


def do_run(a):
    from benchmarks.probes import quick, server
    started = time.time()
    env = core.environment()
    tier = a.tier + ("-online" if a.map == "online" else "")      # an online-map run has its own baseline
    rid = core.record_id(started, env, tier)
    raw = core.raw_root() / rid
    raw.mkdir(parents=True, exist_ok=True)
    rec = core.Recorder()
    notes = []
    seeds = tuple(a.seeds) if a.seeds else None
    series, protocol = quick.series(a.map), quick.protocol_of(a.repeats)
    if a.tier == "full":
        from benchmarks.probes import full
        series = dict(series, **full.series(seeds or full.SEEDS))
    with Lock("bench run --tier %s" % a.tier, enabled=not a.no_lock):
        log("record %s; raw files in %s" % (rid, raw))
        data, sums = server.history_data()
        calib = {"before": core.calibration(core.raw_root() / "_calibration")}
        state = {"before": core.machine_state()}
        try:
            quick.run_quick(rec, raw, a.port, data, a.repeats, log, a.map)
            if a.tier == "full":
                full.run_full(rec, raw, seeds or full.SEEDS, log)
            rec.check("bench.completed", core.NO_FEATURE, True)
        except BaseException as exc:          # noqa: BLE001  (a broken run is recorded as such, then re-raised below)
            if isinstance(exc, KeyboardInterrupt) or not (rec.metrics or rec.checks):
                raise                          # nothing measured yet (a port in use, no history): no record
            rec.check("bench.completed", core.NO_FEATURE, False, "%s: %s" % (type(exc).__name__, exc))
            notes.append(traceback.format_exc()[-1500:])
        calib["after"] = core.calibration(core.raw_root() / "_calibration")
        state["after"] = core.machine_state()
    notes.append("history %s" % sums["twin.sqlite"][:12])
    if a.note:
        notes.append(a.note)
    record = core.build_record(rid, tier, started, env, series, rec, state, calib, raw / "raw.json",
                               dict(protocol=protocol, text=notes))
    path = core.write_record(record, rec.raw)
    log("written %s (%d metrics, %d checks, %.0f s)" % (path, len(rec.metrics), len(rec.checks), record["seconds"]))
    result = cmp.evaluate(record)
    show(result)
    if result["verdict"] == "NO BASELINE":
        print("No baseline yet for %s: when this run is quiet and right, run  bench.py accept %s" % (cmp.key(record), rid))
    return EXIT[result["verdict"]]


def latest():
    recs = core.records(os.environ.get("COMPUTERNAME"))
    if not recs:
        raise SystemExit("No record on this machine yet.")
    return recs[-1]


def do_compare(a):
    cand = core.load_record(a.record) if a.record else latest()
    if a.baseline:
        result = cmp.compare(core.load_record(a.baseline), cand)
    else:
        result = cmp.evaluate(cand)
    print("Candidate `%s`" % cand["id"])
    for line in cmp.lines_for(result, everything=a.all):
        print(line)
    return EXIT[result["verdict"]]


def do_accept(a):
    rec = core.load_record(a.record)
    others = [core.load_record(o) for o in (a.with_ or [])]
    for r in [rec] + others:
        failed = [c for c, v in r["checks"].items() if not v["ok"]]
        if r["calibration"].get("noisy") and not a.force:
            raise SystemExit("Refused: %s is noisy (calibration drift %s). Use --force to accept it anyway."
                             % (r["id"], r["calibration"].get("drift")))
        if failed and not a.force:
            raise SystemExit("Refused: %s has %d failing check(s) (%s). Use --force to accept known failures."
                             % (r["id"], len(failed), ", ".join(failed[:5])))
    print("Baseline of %s is now %s%s" % (cmp.accept(rec, others), rec["id"],
                                          ", with the noise measured against %s" % ", ".join(o["id"] for o in others)
                                          if others else " (one run: no noise between runs measured; prefer --with)"))
    return 0


def do_report(a):
    print("written %s" % cmp.report())
    return 0


def do_list(a):
    base = {k: cmp.entry_id(v) for k, v in cmp.baselines().items()}
    for r in core.records():
        failed = sum(not c["ok"] for c in r["checks"].values())
        print("%s  %s  %4d metrics  %3d checks (%d failing)%s%s" % (
            r["id"], r["date"], len(r["metrics"]), len(r["checks"]), failed,
            "  noisy" if r["calibration"].get("noisy") else "", "  BASELINE" if base.get(cmp.key(r)) == r["id"] else ""))
    return 0


def do_selftest(a):
    suite = unittest.defaultTestLoader.discover(str(ROOT / "benchmarks" / "selftest"), top_level_dir=str(ROOT))
    return 0 if unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful() else 1


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--tier", choices=["quick", "full"], default="quick")
    r.add_argument("--port", type=int, default=8840, help="in 8840-8850 (default 8840)")
    r.add_argument("--repeats", type=int, help="measured repeats of every measure (default: the protocol's)")
    r.add_argument("--seeds", type=int, nargs="+", help="full tier: the mock-recall seeds (default: the 10 fixed)")
    r.add_argument("--map", choices=["plain", "online"], default="plain",
                   help="plain: the local map style, no internet (default); online: the real tiles, as a person gets the page"
                        " (its own series: never compared with plain)")
    r.add_argument("--note", help="a line kept in the record")
    r.add_argument("--no-lock", action="store_true", help="do not take the machine's heavy-tests lock")
    c = sub.add_parser("compare")
    c.add_argument("record", nargs="?")
    c.add_argument("--baseline", help="compare with this record instead of the accepted baseline")
    c.add_argument("--all", action="store_true", help="also list the metrics that are ok")
    ac = sub.add_parser("accept")
    ac.add_argument("record")
    ac.add_argument("--with", dest="with_", nargs="+", metavar="RECORD",
                    help="other runs of the same commit and series: their difference with RECORD is kept as the noise "
                         "between runs, and a change must be more than twice that noise")
    ac.add_argument("--force", action="store_true")
    sub.add_parser("report")
    sub.add_parser("list")
    sub.add_parser("selftest")
    a = p.parse_args(argv)
    return {"run": do_run, "compare": do_compare, "accept": do_accept, "report": do_report, "list": do_list,
            "selftest": do_selftest}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
