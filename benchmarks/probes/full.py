"""Tier full, after quick: the mock recalls, rule only, on fixed seeds. No model is called.

Each seed runs in its own process (backend.mock_recalls.runner: the twin's locations are fixed at its first
import). Histories are kept in BENCH_OUT/_mock and reused by the next run, so the seconds measured are those of
the rule and the run (create, intake, advance), not of building a history.

The first metric is the safety metric: contaminated lots that the rule's list called clear (neither listed nor
held as suspect; the runner's lots_missed_nowhere), summed over the seeds. It fails when it is worse than the
baseline, and each seed is checked against the published results (docs/twin-mock-recalls/results-rule-only.json):
never worse than published. Seed 19 has 7 today (#30); that value is recorded, not hidden.
"""
import json
import subprocess
import sys
import time

from benchmarks import core
from benchmarks.compare import SAFETY

SEEDS = (1, 3, 5, 8, 12, 19, 23, 30, 37, 44)
PUBLISHED = core.ROOT / "docs" / "twin-mock-recalls" / "results-rule-only.json"
SERIES = {"mock": "rule only, histories reused, one seed at a time"}


def series(seeds):
    return dict(SERIES, seeds=list(seeds))


def count(v):
    if isinstance(v, (list, tuple, set)):
        return len(v)
    return v


def published():
    data = json.loads(PUBLISHED.read_text(encoding="utf-8"))
    return {c["seed"]: c for c in data["cases"]}


def run_full(rec, raw, seeds=SEEDS, log=print):
    pub = published()
    out = core.raw_root() / "_mock"
    rows, wall = {}, []
    for seed in seeds:
        log("mock recall, seed %d" % seed)
        t = time.perf_counter()
        done = subprocess.run([sys.executable, "-B", "-m", "backend.mock_recalls.runner", "--seed", str(seed),
                               "--out", str(out)], cwd=str(core.ROOT), capture_output=True, text=True, timeout=1800)
        wall.append(time.perf_counter() - t)
        (raw / ("mock-seed-%04d.log" % seed)).write_text(done.stdout + "\n" + done.stderr, encoding="utf-8")
        try:
            rows[seed] = json.loads(done.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            rows[seed] = {"outcome": "error", "error": done.stderr[-300:]}
    called_clear = [count(r.get("lots_missed_nowhere")) for r in rows.values()]
    rec.value(SAFETY, "mock-rule", None if None in called_clear else sum(called_clear), "lots",
              label="contaminated lots the list called clear, over %d seeds" % len(seeds))
    for seed, r in rows.items():
        ready = r.get("outcome") in ("list ready", "no alarm", "no case opened")
        rec.check("mock.seed%02d.list_ready" % seed, "mock-rule", ready, {"outcome": r.get("outcome"), "error": r.get("error")})
        mine, theirs = count(r.get("lots_missed_nowhere")), pub.get(seed, {}).get("lots_missed_nowhere")
        rec.value("mock.seed%02d.called_clear" % seed, "mock-rule", mine, "lots")
        if theirs is not None:
            rec.check("mock.seed%02d.called_clear_not_worse_than_published" % seed, "mock-rule",
                      mine is not None and mine <= theirs, {"now": mine, "published": theirs})
    for field, unit in (("lots_missed", "lots"), ("lots_missed_held_as_suspect", "lots"),
                        ("recalled_for_nothing", "lots")):
        vals = [count(r.get(field)) for r in rows.values()]
        rec.value("mock.total.%s" % field, "mock-rule", None if None in vals else sum(vals), unit)
    listed = [count(r.get("list_lots")) for r in rows.values()]
    truth = [count(r.get("truth_lots")) for r in rows.values()]
    if None not in listed and None not in truth and sum(truth):
        rec.value("mock.total.over_scoping", "mock-rule", round(sum(listed) / sum(truth), 3), "listed per contaminated",
                  better="lower", kind="info", label="lots listed / lots contaminated: the cost of being safe")
    for field, floor in (("calc_seconds_to_list", 0.5), ("intake_s", 1.0), ("advance_s", 2.0), ("create_s", 2.0)):
        vals = [r.get(field) for r in rows.values() if isinstance(r.get(field), (int, float))]
        rec.timing("mock.%s" % field, "mock-rule", vals, "s", floor, label="across the seeds")
    rec.timing("mock.case_wall_s", "mock-rule", wall, "s", 5.0, label="one case's process, history reused after the first run")
    return dict(SERIES, seeds=list(seeds))
