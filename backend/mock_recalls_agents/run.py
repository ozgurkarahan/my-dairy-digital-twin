"""The agents on the mock recalls (#45): Lot Scoping and Root-Cause, through the real Supervisor, on
each history, scored against the hidden truth.

    python -B -m backend.mock_recalls_agents.run --seeds 1-3 --jobs 2 --work %USERPROFILE%\\venvs\\mock45
    python -B -m backend.mock_recalls_agents.run --seeds 1-50 --jobs 2 --work ... \\
        --publish docs/twin-mock-recalls/results-agents.json
    python -B -m backend.mock_recalls_agents.run --score-only --seeds 1-50 --work ... --publish ...

For each seed, in its own worker (at most ``--jobs`` at a time, one private port each):
  1. history and truth: the mock-recall runner (``backend.mock_recalls.runner``) builds the history and
     draws the hidden cause into <work>/batch (reused when done). It also plays every positive through
     the rule alone, which is the rule-only result row, kept beside;
  2. a private twin server on that history (``serve`` below: the case's own assumptions file, so the
     engine replays the history with its seed) with its runs in <work>/runs/seed-NNNN;
  3. the alarm: a new run ``agents-NNNN`` at the first positive's e-mail clock, and that minute's
     e-mails taken in through the API, as the helper page does. Nothing else is given: the agents work
     on the list ready to sign, at the alarm. What the rule listed then is saved in <work>/alarm/;
  4. Lot Scoping, then Root-Cause, each once through ``python -m agents.twin_agents.supervisor`` with
     its record saved in <work>/records/agents-NNNN/. A run that fails (or saves no record) is kept and
     run once more with --again;
  5. scoring (``scores``), after both agents: the truth is read then, by this process only.

The agents see the run through the server and the door; the truth file is in <work>/batch/truth, outside
the case's data folder and outside the runs folder, and each row says whether the truth file's marker
appears anywhere in the record (it must not).

Resumable: a step whose output exists is not done again; a seed/agent with a completed record, or with
two attempts, is not run again. Nothing is written to data/ or to the repository except --publish.
The model is chosen by the TWIN_AGENT_* variables (agents/README.md, "Run it").
"""
import argparse
import csv
import json
import os
from pathlib import Path
import socket
import statistics
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request

from backend.mock_recalls import contamination
from backend.mock_recalls import runner
from backend.mock_recalls.run import seeds as parse_seeds
from . import scores as agent_scores

ROOT = runner.ROOT
AGENTS = (agent_scores.LOT_SCOPING, agent_scores.ROOT_CAUSE)
FORBIDDEN_PORTS = (8765, 8766)
RUNNER_BUDGET = 900
AGENT_PROCESS_SECONDS = 1500        # the Supervisor's own timeout is 600 s, with one retry on a model timeout
WHAT = ("mock recalls with agents: Lot Scoping and Root-Cause run once each, on the list ready to sign at the "
        "alarm, on this project's own synthetic histories under its own assumptions; one model, one run per "
        "history; not a field rate")
PRINT = threading.Lock()


def say(text):
    with PRINT:
        print(time.strftime("%H:%M:%S ") + text, flush=True)


def places(work, seed):
    work = Path(work).resolve()
    name = runner.name(seed)
    return {"batch": work / "batch", "runs": work / "runs" / name, "records": work / "records",
            "alarm": work / "alarm" / (name + ".json"), "logs": work / "logs", "failures": work / "failures",
            "run": "agents-%04d" % seed, **{k: v for k, v in runner.places(work / "batch", seed).items()}}


# ----------------------------------------------------------------------------------- the server

def serve(case, runs, port):
    """The twin server on one mock history: data and runs redirected, and the case's own assumptions
    file (the seed), as the runner does in its own process. Runs until killed."""
    if port in FORBIDDEN_PORTS:
        raise SystemExit("Port %d is the owner's" % port)
    case, runs = Path(case).resolve(), Path(runs).resolve()
    os.environ["TWIN_DATA"], os.environ["TWIN_RUNS"] = str(case / "data"), str(runs)
    sys.path.insert(0, str(ROOT / "backend" / "twin"))
    import twin_paths as paths
    own = case / "assumptions.json"
    if not own.exists():
        raise SystemExit("No assumptions file in %s: build the history first" % case)
    paths.LEGACY_ASSUMPTIONS = own
    import twin_server
    sys.argv = ["twin_server", "--port", str(port)]
    twin_server.main()


def request(base, path, params=None, body=None, timeout=600):
    url = base + path + ("?" + urllib.parse.urlencode(params) if params else "")
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="GET" if body is None else "POST",
                                 headers={"Content-Type": "application/json"} if body is not None else {})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def start_server(at, port, log):
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", port)) == 0:
            raise RuntimeError("port %d is already in use" % port)
    at["runs"].mkdir(parents=True, exist_ok=True)
    process = subprocess.Popen([sys.executable, "-B", "-m", "backend.mock_recalls_agents.run", "--serve",
                                "--case", str(at["case"]), "--runs", str(at["runs"]), "--port", str(port)],
                               cwd=str(ROOT), stdout=log, stderr=subprocess.STDOUT)
    for _ in range(240):
        if process.poll() is not None:
            raise RuntimeError("the twin server stopped at start (exit %s)" % process.returncode)
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return process
        time.sleep(0.5)
    process.kill()
    raise RuntimeError("the twin server did not open port %d" % port)


# ----------------------------------------------------------------------------------- the alarm

def make_alarm(at, base, truth, runs_by_lot):
    """The run at the first positive, with that minute's e-mails; returns what the rule listed."""
    if at["alarm"].exists():
        return json.loads(at["alarm"].read_text(encoding="utf-8"))
    mails = contamination.emails(truth)
    head = [m for m in mails if m["at"] == mails[0]["at"]]
    as_of = head[0]["at"]
    request(base, "/api/runs", body={"run": at["run"], "as_of": as_of})
    for mail in head:
        request(base, "/api/intake", body={"run": at["run"], "as_of": as_of, "email": mail["email"]})
    cases = request(base, "/api/cases", {"run": at["run"], "as_of": as_of})["data"]["cases"]
    own = next((c for c in cases if c["trigger_id"] == head[0]["sample_id"]), None)

    def judged(lot):
        return lot in runs_by_lot and runs_by_lot[lot] < as_of

    affected = sorted({i for c in cases for i in c["scope"]["affected"]})
    uncertain = sorted({i for c in cases for i in c["scope"]["uncertain"]})
    suspect = sorted({i for c in cases for i in c["scope"]["suspect"]})
    alarm = {"seed_run": at["run"], "as_of": as_of, "mails": [m["sample_id"] for m in head],
             "case_id": own["case_id"] if own else None, "cases": [c["case_id"] for c in cases],
             "affected": affected, "uncertain": uncertain, "suspect": suspect,
             "listed": sorted(i for i in set(affected) | set(uncertain) if judged(i)),
             "suspect_judged": sorted(i for i in suspect if judged(i))}
    at["alarm"].parent.mkdir(parents=True, exist_ok=True)
    at["alarm"].write_text(json.dumps(alarm, indent=1), encoding="utf-8")
    return alarm


# ----------------------------------------------------------------------------------- the agents

def attempts(at, agent, case_id):
    """(saved records, failures without a record) of this agent on this case, oldest first."""
    folder = at["records"] / at["run"]
    prefix = "AR-%s-%s-" % (agent, case_id.replace("/", "-"))
    records = sorted((p for p in folder.glob(prefix + "*.json") if p.stem[len(prefix):].isdigit())
                     if folder.is_dir() else [],
                     key=lambda p: int(p.stem[len(prefix):]) if p.stem[len(prefix):].isdigit() else 0)
    failures = sorted(at["failures"].glob("%s-%s-*.json" % (at["run"], agent))) if at["failures"].is_dir() else []
    return records, failures


def exit_note(record_path):
    """Beside a saved record: the Supervisor's exit code and the log (not an AR- file, so the Supervisor
    never reads it as a record)."""
    return record_path.with_name("EXIT-" + record_path.name)


def done(at, agent, case_id):
    records, failures = attempts(at, agent, case_id)
    completed = any(json.loads(p.read_text(encoding="utf-8"))["agent_run"]["status"] == "completed" for p in records)
    return completed or len(records) + len(failures) >= 2


def run_agent(at, base, agent, case_id, env):
    records, failures = attempts(at, agent, case_id)
    attempt = len(records) + len(failures) + 1
    log_path = at["logs"] / ("%s-%s-%d.log" % (at["run"], agent, attempt))
    log_path.parent.mkdir(parents=True, exist_ok=True)
    command = [sys.executable, "-B", "-m", "agents.twin_agents.supervisor", "--base", base, "--run", at["run"],
               "--agent", agent, "--case", case_id, "--out", str(at["records"])] + (["--again"] if attempt > 1 else [])
    started = time.time()
    with log_path.open("w", encoding="utf-8", errors="replace") as log:
        try:
            code = subprocess.run(command, cwd=str(ROOT), env=env, stdout=log, stderr=subprocess.STDOUT,
                                  timeout=AGENT_PROCESS_SECONDS).returncode
        except subprocess.TimeoutExpired:
            code = "killed after %d s" % AGENT_PROCESS_SECONDS
    after, _ = attempts(at, agent, case_id)
    new = [p for p in after if p not in records]
    note = {"exit_code": code, "log": str(log_path), "seconds": round(time.time() - started, 1)}
    if new:
        side = exit_note(new[-1])
        side.write_text(json.dumps(note), encoding="utf-8")
        status = json.loads(new[-1].read_text(encoding="utf-8"))["agent_run"]["status"]
    else:
        at["failures"].mkdir(parents=True, exist_ok=True)
        tail = log_path.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-5:]
        note["failure"] = " / ".join(tail)[:600]
        (at["failures"] / ("%s-%s-%d.json" % (at["run"], agent, attempt))).write_text(json.dumps(note), encoding="utf-8")
        status = "no record"
    say("seed %s %s attempt %d: %s (exit %s, %.0f s)" % (at["run"][-4:], agent, attempt, status, code, note["seconds"]))


def agent_env(at):
    env = dict(os.environ)
    env.update(TWIN_DATA=str(at["case"] / "data"), TWIN_RUNS=str(at["runs"]), PYTHONDONTWRITEBYTECODE="1")
    return env


def one_seed(seed, work, port):
    at = places(work, seed)
    at["logs"].mkdir(parents=True, exist_ok=True)
    # 1. history and truth
    if not (at["truth"].exists() and at["result"].exists() and (at["case"] / "assumptions.json").exists()):
        say("seed %d: building the history and the truth" % seed)
        with (at["logs"] / ("runner-%04d.log" % seed)).open("w", encoding="utf-8", errors="replace") as log:
            subprocess.run([sys.executable, "-B", "-m", "backend.mock_recalls.runner", "--seed", str(seed),
                            "--out", str(at["batch"]), "--budget", str(RUNNER_BUDGET)],
                           cwd=str(ROOT), stdout=log, stderr=subprocess.STDOUT, timeout=RUNNER_BUDGET + 300)
    if not at["truth"].exists():
        raise RuntimeError("seed %d: no truth file after the runner" % seed)
    alarm = json.loads(at["alarm"].read_text(encoding="utf-8")) if at["alarm"].exists() else None
    if alarm and all(done(at, a, alarm["case_id"]) for a in AGENTS):
        return
    # The driver plays the lab: it reads the truth's e-mails, as the runner does. No agent is running yet.
    truth = json.loads(at["truth"].read_text(encoding="utf-8"))
    if not truth["alarm_at"]:
        raise RuntimeError("seed %d: the truth has no alarm" % seed)
    base = "http://127.0.0.1:%d" % port
    with (at["logs"] / ("server-%04d.log" % seed)).open("a", encoding="utf-8", errors="replace") as log:
        server = start_server(at, port, log)
        try:
            records = contamination.read_history(at["case"] / "data" / "twin" / "twin.sqlite")
            alarm = make_alarm(at, base, truth, {x["lot_id"]: x["t_start"] for x in records["runs"]})
            del truth, records
            if not alarm["case_id"]:
                raise RuntimeError("seed %d: the alarm opened no case" % seed)
            say("seed %d: alarm %s at %s, %d lots listed, %d suspect" % (
                seed, alarm["case_id"], alarm["as_of"], len(alarm["listed"]), len(alarm["suspect_judged"])))
            for agent in AGENTS:
                while not done(at, agent, alarm["case_id"]):
                    run_agent(at, base, agent, alarm["case_id"], agent_env(at))
        finally:
            server.kill()
            server.wait()


def run_seeds(wanted, work, jobs, port_base):
    queue, lock, errors = list(wanted), threading.Lock(), {}

    def worker(slot):
        port = port_base + slot
        while True:
            with lock:
                if not queue:
                    return
                seed = queue.pop(0)
            try:
                one_seed(seed, work, port)
                say("seed %d: done" % seed)
            except Exception as exc:        # noqa: BLE001 - the seed is reported, the batch goes on
                errors[seed] = "%s: %s" % (type(exc).__name__, exc)
                say("seed %d: STOPPED: %s" % (seed, errors[seed]))

    threads = [threading.Thread(target=worker, args=(slot,)) for slot in range(jobs)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return errors


# ----------------------------------------------------------------------------------- scoring

def rows_for(seed, work):
    """Every attempt of both agents on this seed, scored. The truth is read here, after the runs."""
    at = places(work, seed)
    if not at["alarm"].exists():
        return []
    alarm = json.loads(at["alarm"].read_text(encoding="utf-8"))
    truth = json.loads(at["truth"].read_text(encoding="utf-8"))
    view = {"listed": alarm["listed"], "suspect": alarm["suspect_judged"]}
    out = []
    for agent in AGENTS:
        records, failures = attempts(at, agent, alarm["case_id"])
        items = [(p, "record") for p in records] + [(p, "failure") for p in failures]
        for n, (path, kind) in enumerate(sorted(items, key=lambda x: os.path.getmtime(x[0])), 1):
            if kind == "record":
                side = exit_note(path)
                code = json.loads(side.read_text(encoding="utf-8"))["exit_code"] if side.exists() else None
                row = agent_scores.score(json.loads(path.read_text(encoding="utf-8")), view, truth, seed, n, code)
                row["record"] = str(path.relative_to(Path(work).resolve()))
            else:
                note = json.loads(path.read_text(encoding="utf-8"))
                row = agent_scores.no_record_row(seed, agent, n, note["exit_code"], note.get("failure"))
            row["latest"] = n == len(items)
            out.append(row)
    return out


def _five(values):
    values = sorted(v for v in values if v is not None)
    if not values:
        return None
    q = statistics.quantiles(values, n=4, method="inclusive") if len(values) > 1 else [values[0]] * 3
    return {"n": len(values), "min": values[0], "q1": round(q[0], 2), "median": round(q[1], 2),
            "q3": round(q[2], 2), "max": values[-1], "total": round(sum(values), 2)}


def summary(rows, wanted, errors=None):
    latest = [r for r in rows if r["latest"]]
    out = {"what": WHAT, "seeds": len(wanted), "seeds_with_rows": len({r["seed"] for r in rows}),
           "stopped": errors or {}, "attempts": len(rows),
           "failed_attempts": sum(1 for r in rows if r["status"] != "completed"), "agents": {}}
    for agent in AGENTS:
        mine = [r for r in latest if r["agent"] == agent]
        done_ = [r for r in mine if r["status"] == "completed"]
        every = [r for r in rows if r["agent"] == agent]
        entry = {"cases": len(mine), "completed": len(done_),
                 "seconds": _five([r["seconds"] for r in every]), "tokens_in": _five([r["tokens_in"] for r in every]),
                 "tokens_out": _five([r["tokens_out"] for r in every]), "readings": _five([r["readings"] for r in done_]),
                 "kept": _five([r["kept"] for r in done_]), "dropped": _five([r["dropped"] for r in done_]),
                 "truth_seen": sum(1 for r in rows if r["agent"] == agent and r.get("truth_seen"))}
        for kind in ("swab", "pack"):
            sub = [r for r in done_ if r.get("alarm_kind") == kind]
            if agent == agent_scores.LOT_SCOPING:
                entry[kind] = {k: sum(r[k] for r in sub) for k in (
                    "rule_list_lots", "truth_lots", "rule_missed", "rule_missed_held_as_suspect", "rule_missed_nowhere",
                    "named_lots", "named_on_list", "named_suspect", "named_off_list", "named_off_list_contaminated",
                    "named_off_list_clean", "missed_named", "missed_nowhere_named", "proposals_kept")}
                entry[kind]["cases"] = len(sub)
                entry[kind]["cases_with_a_miss"] = sum(1 for r in sub if r["rule_missed"])
                entry[kind]["cases_with_a_miss_named"] = sum(1 for r in sub if r["missed_named"])
                entry[kind]["cases_naming_a_clean_lot_off_list"] = sum(1 for r in sub if r["named_off_list_clean"])
            else:
                entry[kind] = {"cases": len(sub),
                               "trigger_on_cause_machine": sum(1 for r in sub if r["trigger_on_cause_machine"]),
                               "machine_rank_kept": {str(k): sum(1 for r in sub if r["machine_rank_kept"] == k)
                                                     for k in sorted({r["machine_rank_kept"] for r in sub},
                                                                     key=lambda x: (x is None, x or 0))},
                               "machine_rank_raw": {str(k): sum(1 for r in sub if r["machine_rank_raw"] == k)
                                                    for k in sorted({r["machine_rank_raw"] for r in sub},
                                                                    key=lambda x: (x is None, x or 0))},
                               "harbourage_rank_kept": {str(k): sum(1 for r in sub if r["harbourage_rank_kept"] == k)
                                                        for k in sorted({r["harbourage_rank_kept"] for r in sub},
                                                                        key=lambda x: (x is None, x or 0))},
                               "no_hypothesis_kept": sum(1 for r in sub if not r["kept"]),
                               "top_kept_cause_words": sum(1 for r in sub if r["top_kept_cause_words"]),
                               "start_record_named": sum(1 for r in sub if r["start_record_named"]),
                               "start_after_short_clean": sum(1 for r in sub if r["start_record_named"] is not None),
                               "survived_deep_clean_named": sum(1 for r in sub if r["survived_deep_clean_named"]),
                               "survived_a_deep_clean": sum(1 for r in sub if r["survived_deep_clean_named"] is not None)}
        out["agents"][agent] = entry
    return out


def publish(rows, wanted, path, errors=None, model=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {"summary": summary(rows, wanted, errors), "model": model, "rows": rows}
    path.write_text(json.dumps(body, indent=1, ensure_ascii=False), encoding="utf-8")
    fields = (["seed", "agent", "attempt", "latest", "record"] + agent_scores.RUN_FIELDS
              + agent_scores.LOT_FIELDS + agent_scores.CAUSE_FIELDS)
    fields = list(dict.fromkeys(fields))
    with path.with_suffix(".csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)
    return body["summary"]


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--seeds", nargs="+", default=["1-50"])
    p.add_argument("--work", default=str(Path(os.environ.get("USERPROFILE", ".")) / "venvs" / "mock45"),
                   help="private folder for histories, runs, records and logs (outside the repository)")
    p.add_argument("--jobs", type=int, default=2, help="seeds at a time (one agent run each at a time)")
    p.add_argument("--port-base", type=int, default=8921)
    p.add_argument("--publish", help="write the rows and the summary to this JSON file (and a .csv beside it)")
    p.add_argument("--score-only", action="store_true", help="run nothing; score what is saved")
    p.add_argument("--serve", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--case", help=argparse.SUPPRESS)
    p.add_argument("--runs", help=argparse.SUPPRESS)
    p.add_argument("--port", type=int, help=argparse.SUPPRESS)
    args = p.parse_args(argv)
    if args.serve:
        return serve(args.case, args.runs, args.port)
    wanted = parse_seeds(args.seeds)
    if any(args.port_base + i in FORBIDDEN_PORTS for i in range(args.jobs)):
        raise SystemExit("--port-base: 8765 and 8766 are the owner's")
    work = Path(args.work).resolve()
    if ROOT.resolve() in work.parents or work == ROOT.resolve():
        raise SystemExit("--work must be outside the repository")
    errors = {}
    if not args.score_only:
        started = time.time()
        errors = run_seeds(wanted, work, args.jobs, args.port_base)
        say("batch: %d seeds in %.0f s; stopped: %s" % (len(wanted), time.time() - started, errors or "none"))
    rows = [r for s in wanted for r in rows_for(s, work)]
    model = os.environ.get("TWIN_AGENT_DEPLOYMENT") or os.environ.get("TWIN_AGENT_MODEL")
    if args.publish:
        result = publish(rows, wanted, args.publish, errors, model)
    else:
        result = summary(rows, wanted, errors)
    print(json.dumps(result, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
