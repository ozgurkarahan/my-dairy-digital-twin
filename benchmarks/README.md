# Benchmark

One command that measures the twin, keeps each result with its date, its commit and its machine, and compares it with an accepted baseline. Its purpose: show when a change has made something slower or wrong, and give measured figures.

The code sits here, apart from the product and from `tests/`. Nothing in the product imports it. A test passes or fails; a benchmark measures and compares, so it is not a group of `tests/run_all.py` and not a step of `tests/gate.py`.

## Run it

Use an interpreter that has Playwright and its Chromium (`tests/README.md`, "Three machine notes"). Work from the repository root.

| Command | What it does |
|---|---|
| `python -B benchmarks/bench.py run --tier quick` | Measures without a model; about 15 minutes. Writes one record, then compares it with the baseline. `--map online` measures the page as a person gets it, with the real map tiles |
| `python -B benchmarks/bench.py run --tier full` | `quick` plus the mock recalls on 10 fixed seeds |
| `python -B benchmarks/bench.py compare [RECORD] [--all]` | The latest record of this machine (or RECORD) against the baseline |
| `python -B benchmarks/bench.py accept RECORD --with OTHER` | Makes RECORD the baseline of its machine and tier, and keeps the noise measured between RECORD and OTHER (another run of the same commit). A change must then be more than twice that noise. Without `--with`, the baseline has no measure of the noise between runs. It refuses a noisy run or a run with failing checks unless `--force` is given |
| `python -B benchmarks/bench.py report` | Writes `results/REPORT.md` from the records: the verdict of the latest run, a table of the results by date (one row per run, the main figures as columns), and every metric of the latest run |
| `python -B benchmarks/bench.py list` | Lists the records, with the baseline marked |
| `python -B benchmarks/bench.py selftest` | The benchmark's own tests, on synthetic records; no server and no model |

Exit codes of `run` and `compare`: 0 PASS (or no baseline yet), 1 FAIL, 2 FLAG, 3 not compared.

**Before a run:**
- The machine should be quiet.
- A run takes the machine's lock `%USERPROFILE%\recall-locks\heavy-tests.lock`, retried every 15 s, and waits while another run's `heavy-tests.next` reservation exists. So no test run and no other measurement loads the machine at the same time. `--no-lock` skips it.
- The run starts its own twin server on port 8840 (`--port`, 8840 to 8850 only), with an empty runs folder of its own.
- It copies the published history once into `BENCH_OUT\_data` and checks it against `data/twin/MANIFEST.md`. So a worktree without `data/twin/twin.sqlite` can be measured too; `BENCH_HISTORY` names another copy.

## What it measures

**`quick`, no model:**
- Server start: process start until a read answers.
- `POST runs`: a fresh private copy.
- The lab e-mail of alarm A and of alarm C (`POST intake`), each on a fresh run.
- **The lab e-mail until its lots and customers are visible on a fresh page.**
- `POST advance` by five minutes with the case open.
- The demo path's checks against the pinned truth `tests/twin/demo/demo_path_expected.json`: the case, the lot groups, every lot's pallets and customers, the trace, the notice's totals.
- Lots whose packs do not add up. Pallets of the case found neither on a truck nor in the cold store.
- Page loads, each in a fresh browser context: DOM, records ready, the moment the expected content is on screen, and the moment the map ground is drawn. **Every path of `twin.html`:**
  - the bare page (`/twin.html`, no parameter);
  - the six views (`whole`, `farms`, `cheese`, `halls`, `cold`, `customers`), on the history and on the alarm-A run;
  - the panels `alarm` (alarms A and C), `notice`, `ask` and `assumptions`;
  - the drawn ground (`ground=drawn`) and the old layout (`layout=0`);
  - and `twin-helper.html` (open, then "Load" until the waiting samples are listed).

  The map uses the plain local style (`TWIN_PLAIN_MAP=1`), so it has a ground and no internet enters the numbers. `run --map online` measures the same paths **as a person gets the page**, with the real map tiles from the internet. It is its own series and baseline (tier `quick-online`), never compared with the plain one.
- Every read the page makes, timed over HTTP and in process (without HTTP), with its size.

**`full`, after `quick`:**
- The mock recalls, rule only, on seeds 1, 3, 5, 8, 12, 19, 23, 30, 37, 44.
- **The first metric is the safety metric:** contaminated lots that the rule's list called clear (neither listed nor held as suspect). It fails when it is worse than the baseline, and each seed is checked against the published results (`docs/twin-mock-recalls/results-rule-only.json`). Today seed 19 has 7: the benchmark records the figure, it does not hide it.
- Missed lots, lots recalled for nothing, over-scoping (lots listed per lot contaminated, the cost of being safe), and the rule's seconds.

**Not measured yet:**
- the agents (command line and in the page);
- the expert exam of the chat agent;
- a probe of the page in real Microsoft Edge.

## Protocol

| Measure | Warm-up | Measured |
|---|---|---|
| Server start | 1 | 5 |
| Writes (runs, intake, advance, e-mail to visible), each on a fresh run | 1 run per alarm, kept unchanged for the checks, reads and pages | 4 per alarm |
| Page loads, each in a fresh browser context | 2 | 7 per address (the five first addresses); 1 + 5 for the other paths |
| Reads, over HTTP and in process | 2 | 15 per read |

`--repeats N` changes every measured count.

- Each measure keeps its raw samples and reports their median, MAD (median absolute deviation), minimum and maximum. No p95 is given: there are too few samples for one.
- **Calibration:** before and after the run, a fixed CPU loop and a fixed SQLite read, three times each. When the two calibrations differ by more than 10 %, the record is marked **noisy**: its flags stay unconfirmed, and `accept` refuses it.
- The machine's state is kept before and after: CPU and its load, RAM, Python and browser processes, whether a file-sync client runs, the power plan.

## How it compares

- A record is compared only with the baseline of the same machine, tier and series. The series holds the browser, the map (plain or online), the cache mode and **the probe version**. A change of the measuring protocol (for example version 2, which loads every path of the page before the reads) starts a new series and needs a new baseline: the server's state before the reads is not the same, and on 21 Nov 2026 comparing across the two protocols gave 15 false flags on unchanged code. Numbers from another machine mean nothing here.
- **Latency or size:** **FLAG** when the median rises by more than `max(20 % of the baseline median, 3 × 1.4826 × the baseline MAD, the metric's floor)`. The floors:
  - 16 ms for a read over HTTP: on Windows a small read lands on steps of the 15.6 ms timer tick, 16 or 30 ms for the same read;
  - 2 ms for a read in process; 50 ms for a write; 100 ms for a page or a server start;
  - 0.5 to 5 s for the mock recalls.

  **Improved** when the median falls by as much.
- **Two groups of samples:** when a metric's samples form two groups (a gap above 10 % of the median and six spreads of either group, at least two samples on each side), the median jumps between the groups from one run to the next. The means are compared instead, with the 20 % margin and the floor only. Seen on 21 Nov 2026: the history page was ready either at about 1.35 s or at about 1.85 s, never between.
- **The noise between runs:** one run's spread does not show how much the next run moves. Measured on 21 Nov 2026 on unchanged code, the history page (no run) was ready at 1.36 s in one run and 1.69 s in the next, with steps from 1.35 s to 2.6 s; the run pages moved by less than 0.1 s. So a baseline is accepted from two runs (`accept A --with B`): their difference per metric is kept in `baselines.json`, and a change must also be more than twice it.
- **Correctness value** (the safety metric, missed lots, mass balance): **FAIL** when it is worse at all.
- **Check against the pinned truth:**
  - **FAIL** when it passed in the baseline and fails now;
  - **KNOWN** when it failed in both;
  - **FAIL** when there is no baseline yet.
- **Confirmed:** a flag also seen on the record just before, against the same baseline. Run again before you believe a single flag.
- **Proof that a regression reaches the verdict:** `BENCH_INJECT`, a benchmark-only switch. `delay:<part of a metric id>:<amount>` adds to the samples; `wrong:<part of a check id>` fails the checks. The selftest uses it. Never accept a record made with it; the record says it was used.

## Where things are

```
benchmarks/
  bench.py              the command
  core.py               record, statistics, machine, calibration
  compare.py            the rule, the baseline, the report
  probes/quick.py       tier quick;  probes/full.py  tier full (mock recalls)
  probes/server.py      the benchmark's own server, its port and its copy of the history
  probes/inproc_reads.py the page's reads in process (runs after the server has stopped)
  selftest/             the benchmark's own tests
  results/history/      one JSON per run: <date>T<time>_<commit>_<machine>_<tier>.json
  results/baselines.json the accepted baseline of each machine and tier
  results/REPORT.md     written by `report`
```

A run writes its records into `benchmarks/results/`. They belong to the machine that made them, so none are in this repository: on a new machine, make two runs and accept one as the baseline (`accept A --with B`).

Raw samples, server logs and the runs are in `BENCH_OUT\<record id>\` (default `%USERPROFILE%\bench-out`), outside the repository and outside any synced folder.

## Each time a feature lands

Run `bench.py run --tier quick` (and `--tier full` when the rule or the engine changed) on the changed code, then `bench.py report`, and keep the record and the report with the change. When a new feature has something a person waits for, or a list that must stay right, add its probe here in the same change.

## Known limits

- Numbers compare only with the same machine. Other work on the machine can still load it; the lock and the calibration reduce this but cannot remove it.
- Headless Chromium draws with a software renderer, so it measures load and layout time, not frames per second. A probe in real Edge is not built yet.
- The mock recalls reuse their histories after the first run (`BENCH_OUT\_mock`). Building a history is therefore measured only once, and the first full run is slower than the next.
- The checks for mass balance and pallets unaccounted are compared with the baseline, not with a pinned truth.
