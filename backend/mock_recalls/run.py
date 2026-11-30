"""A batch of mock recalls: each seed in its own process, in parallel, resumable, with a summary.

    python -B -m backend.mock_recalls.run --seeds 1 2 --jobs 2 --out tests/_out/e4/smoke
    python -B -m backend.mock_recalls.run --seeds 1-50 --jobs 5 --out tests/_out/e4/batch
    python -B -m backend.mock_recalls.run --seeds 1-50 --out tests/_out/e4/batch \
        --publish docs/twin-mock-recalls/results-rule-only.json

--seeds takes numbers and ranges (1 2 7-12). A case whose result file exists is not run again
(--redo-failed runs again the cases that did not reach their end). Each case writes its own times.
--skip-advance: between two e-mails the intake call alone steps the plant (one rule refresh per
e-mail instead of one at every put-away; the own-stock holds come later). Not needed any more: a
case with the clock advanced takes under a minute.
--publish writes the machine-readable results (the summary and one record per case) to a file that
can be committed; the histories and the runs stay in the batch folder.

In the batch folder (which must be under tests/_out/, the place for what tests write):
    cases/seed-NNNN/     all the twin is pointed at: the case's own history (data/), its run (runs/),
                         its copy of the assumptions
    truth/seed-NNNN.json the truth: read by nothing but the comparison
    results/seed-NNNN.json   the result row, the list after each positive, the comparison steps
    logs/seed-NNNN.log   what the case printed (it ends with the result row, so it is not in cases/)
    results.csv          one row per finished case
    summary.json, summary.md   the totals and the spread

Rule-only numbers. The agents' columns (tool calls, cost) stay empty.
"""
import argparse
import csv
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import time

from . import compare as comparison
from . import contamination
from . import runner

ROOT = runner.ROOT
GRACE_SECONDS = 120     # a case that did not stop itself this long after its budget is killed
DONE = ("list ready", "no alarm", "no case opened")
WHAT = ("mock recalls, rule only: the twin's fixed rule on this project's own synthetic histories, under this "
        "project's own stated assumptions about contamination; not a measured field rate; the model and the "
        "rule are both this project's")


def seeds(values):
    out = []
    for value in values:
        a, _, b = value.partition("-")
        out.extend(range(int(a), int(b or a) + 1))
    if len(set(out)) != len(out) or any(s < 0 for s in out):
        raise SystemExit("--seeds: give each seed once, none negative")
    return out


def complete(line):
    """A case that reached its end: a list with every later positive played, or no alarm, or no case."""
    if line["outcome"] == "list ready":
        played = line["later_positives_played"] + (line.get("same_minute_positives") or 0)
        return played == line["positives_sent"] - 1 and not line["error"]
    return line["outcome"] in DONE


def finished(out, seed, redo_failed=False):
    path = runner.places(out, seed)["result"]
    if not path.exists():
        return False
    return not redo_failed or complete(json.loads(path.read_text(encoding="utf-8"))["row"])


def run_batch(out, wanted, jobs, budget, redo_failed=False, advance=True):
    """Run the cases not yet finished, at most ``jobs`` at a time. Returns the seeds it ran."""
    todo = [s for s in wanted if not finished(out, s, redo_failed)]
    running, ran = {}, []
    while todo or running:
        while todo and len(running) < jobs:
            seed = todo.pop(0)
            at = runner.places(out, seed)
            at["case"].mkdir(parents=True, exist_ok=True)
            at["log"].parent.mkdir(parents=True, exist_ok=True)
            at["result"].unlink(missing_ok=True)
            log = at["log"].open("w", encoding="utf-8", errors="replace")
            env = dict(os.environ, TWIN_DATA=str(at["case"] / "data"), TWIN_RUNS=str(at["case"] / "runs"))
            process = subprocess.Popen(
                [sys.executable, "-B", "-m", "backend.mock_recalls.runner", "--seed", str(seed), "--out", str(out),
                 "--budget", str(budget)] + ([] if advance else ["--skip-advance"]),
                cwd=str(ROOT), env=env, stdout=log, stderr=subprocess.STDOUT)
            running[seed] = (process, log, time.time())
            print("start  seed %d" % seed, flush=True)
        time.sleep(1)
        for seed, (process, log, started) in list(running.items()):
            code = process.poll()
            if code is None and time.time() - started > budget + GRACE_SECONDS:
                process.kill()
                process.wait()
                code = "killed"
            if code is None:
                continue
            log.close()
            del running[seed]
            ran.append(seed)
            at = runner.places(out, seed)
            progress = json.loads(at["progress"].read_text(encoding="utf-8")) if at["progress"].exists() else {}
            died = code == "killed" or progress.get("phase") != "done"
            if died:
                # The case was killed or died. A list already written keeps its numbers; the progress
                # file says where the time went.
                if at["result"].exists():
                    line = json.loads(at["result"].read_text(encoding="utf-8"))
                else:
                    line = {"row": dict.fromkeys(runner.ROW_FIELDS, None) | {"seed": seed, "outcome": "error"},
                            "lists": [], "steps": []}
                what = ("killed after %d s" % (budget + GRACE_SECONDS) if code == "killed"
                        else "exit %s; see %s" % (code, at["log"]))
                line["row"].update({k: v for k, v in progress.items() if k.endswith("_s")})
                line["row"].update(stopped_in=progress.get("phase"), error=what, total_s=round(time.time() - started, 2))
                if line["row"]["outcome"] != "list ready":
                    line["row"]["outcome"] = what if code == "killed" else "error"
                at["result"].parent.mkdir(parents=True, exist_ok=True)
                at["result"].write_text(json.dumps(line, indent=1), encoding="utf-8")
            line = json.loads(at["result"].read_text(encoding="utf-8"))["row"]
            print("finish seed %d: %s%s, %.0f s" % (seed, line["outcome"], "" if complete(line) else
                                                    " (not complete: %s in %s)" % (line["error"], line["stopped_in"]),
                                                    line["total_s"] or 0), flush=True)
    return ran


def _spread(values):
    values = [v for v in values if v is not None]
    if not values:
        return None
    return {"n": len(values), "total": round(sum(values), 4), "min": min(values),
            "median": round(statistics.median(values), 4), "mean": round(statistics.fmean(values), 4),
            "max": max(values)}


def _five(values):
    """The spread of one number over the cases: lowest, quartiles, median, highest, and the mean beside
    them (never alone). Quartiles by the inclusive method; one value has no spread."""
    values = sorted(v for v in values if v is not None)
    if not values:
        return None
    q = statistics.quantiles(values, n=4, method="inclusive") if len(values) > 1 else [values[0]] * 3
    return {"n": len(values), "min": values[0], "q1": round(q[0], 4), "median": round(q[1], 4),
            "q3": round(q[2], 4), "max": values[-1], "mean": round(statistics.fmean(values), 4)}


def _count(values):
    out = {}
    for v in values:
        out[v] = out.get(v, 0) + 1
    return dict(sorted(out.items(), key=lambda kv: (0, kv[0], "") if isinstance(kv[0], int) else (1, 0, str(kv[0]))))


def _head(case):
    """The step of the list ready to sign in one case's result file (None if there is none)."""
    steps = case.get("steps") or []
    at = case.get("head")
    return steps[at] if steps and at is not None else None


def _unseen(unseen):
    """What a set of causes never detected did, and what could have seen them."""
    return {
        "causes": len(unseen),
        "how_it_ended": _count(
            "still there at the end of the history" if d.get("still_there_at_the_end_of_the_history")
            else "removed by a %s clean" % str(d.get("removed_by") or "?").rsplit("/", 1)[-1] for d in unseen),
        "days_there": _five([d.get("days_there") for d in unseen]),
        "contaminated_lots": _five([d.get("contaminated_lots") for d in unseen]),
        "contaminated_lots_total": sum(d.get("contaminated_lots") or 0 for d in unseen),
        "causes_that_contaminated_no_lot": sum(1 for d in unseen if not d.get("contaminated_lots")),
        "packs_left_the_dairy": _five([d.get("packs_left_the_dairy") for d in unseen]),
        "packs_left_the_dairy_total": sum(d.get("packs_left_the_dairy") or 0 for d in unseen),
        "contact_swabs_taken_while_there": _five([d.get("contact_swabs_taken_while_there") for d in unseen]),
        "causes_with_no_contact_swab_while_there": sum(
            1 for d in unseen if d.get("contact_swabs_taken_while_there") == 0),
        "pack_samples_of_contaminated_lots": _five([d.get("pack_samples_of_contaminated_lots") for d in unseen]),
        "causes_with_no_sample_that_could_see_them": sum(
            1 for d in unseen if not d.get("contact_swabs_taken_while_there")
            and not d.get("pack_samples_of_contaminated_lots")),
        "causes_with_a_positive_due_after_the_end_of_the_history": sum(
            1 for d in unseen if d.get("positives_due_after_the_end_of_the_history"))}


def detection(rows, cases):
    """How many hidden causes a routine sample ever saw, and after how long.

    Two counts. The first cause drawn in each history is a sample with no selection: so many detected,
    so many never. Then, where the first was not detected, causes were drawn again until one was (the
    recall to measure): every cause drawn is counted, detected or not. A cause never detected is a
    recall that never starts; each is listed with what it did and what could have seen it."""
    known = [r for r in rows if r.get("first_cause_detected") is not None]
    hit = [r for r in known if r["first_cause_detected"]]
    alarms = [r for r in rows if r.get("alarm_at")]
    unseen = [{"seed": r["seed"], **d} for r in rows
              for d in ((cases.get(r["seed"]) or {}).get("truth") or {}).get("draws_never_detected", [])]
    kinds = _count("finished pack" if (r["first_positive_kind"] or "").startswith("pack")
                   else "check swab after a deep clean" if "check_after_clean" in (r["first_positive_kind"] or "")
                   else "routine swab" for r in alarms)
    drawn = sum((r["draws_never_detected"] or 0) for r in rows) + len(alarms)

    def share(key):
        return _five([round(r[key] / r["truth_packs"], 4) for r in alarms
                      if r.get("truth_packs") and r.get(key) is not None])

    return {
        "first_cause_of_each_history": {
            "causes": len(known), "detected": len(hit), "never_detected": len(known) - len(hit),
            "seeds_never_detected": sorted(r["seed"] for r in known if not r["first_cause_detected"])},
        "every_cause_drawn": {"causes": drawn, "detected": len(alarms), "never_detected": drawn - len(alarms)},
        "detected": {
            "first_positive": kinds,
            "days_from_cause_start_to_the_positive_sample": _five(
                [r["cause_days_before_first_positive_sample"] for r in alarms]),
            "lab_hours_from_sample_to_email": _five([r["lab_hours_from_sample_to_email"] for r in alarms]),
            "days_from_cause_start_to_alarm": _five([r["cause_days_before_alarm"] for r in alarms]),
            "days_from_cause_start_to_alarm_first_causes_only": _five([r["cause_days_before_alarm"] for r in hit]),
            "contaminated_lots_before_the_alarm": _five([r["truth_lots"] for r in alarms]),
            "packs_in_those_lots": _five([r.get("truth_packs") for r in alarms]),
            "share_of_those_packs_that_had_left_the_dairy_before_the_alarm": share(
                "truth_packs_left_dairy_before_alarm"),
            "share_of_those_packs_at_a_customer_before_the_alarm": share("truth_packs_at_customer_before_alarm")},
        "never_detected": _unseen(unseen),
        "never_detected_first_causes_only": _unseen([d for d in unseen if d["draw"] == 0]),
        "causes_never_detected": unseen,
    }


def missed(judged, cases):
    """Every contaminated lot the list ready to sign did not hold, with its reason, case by case."""
    lots = []
    for r in judged:
        case = cases.get(r["seed"]) or {}
        head = _head(case)
        if not head:
            continue
        later = (case.get("steps") or [])[case["head"] + 1:]
        mails = (case.get("lists") or [])[case["head"] + 1:]
        for why in head.get("missed_why") or []:
            found = next((m["at"] for s, m in zip(later, mails) if why["lot_id"] not in s["missed"]), None)
            lots.append({"seed": r["seed"], "machine": r["machine"], "first_positive": r["first_positive_kind"],
                         "lot_id": why["lot_id"], "route": why["route"], "t_start": why["t_start"],
                         "reason": why["reason"], "reason_text": why["reason_text"],
                         "rule_group": sorted({x["group"] for x in why["rule"]}),
                         "listed_after_a_later_positive_at": found,
                         "hours_from_the_alarm_to_that_positive": contamination.hours_between(r["alarm_at"], found)})
    hours = {}
    for x in lots:
        if x["listed_after_a_later_positive_at"]:
            hours[x["seed"]] = x["hours_from_the_alarm_to_that_positive"]
    return {
        "lots_missed": sum(r["lots_missed"] for r in judged),
        "of_which_held_as_suspect": sum(r["lots_missed_held_as_suspect"] for r in judged),
        "of_which_nowhere": sum(r["lots_missed_nowhere"] for r in judged),
        "truth_lots": sum(r["truth_lots"] for r in judged),
        "cases_with_lots_missed": sorted(r["seed"] for r in judged if r["lots_missed"]),
        "cases_by_lots_missed": _count(r["lots_missed"] for r in judged),
        "lots_missed_per_case": _five([r["lots_missed"] for r in judged]),
        "lots_missed_per_case_where_any": _five([r["lots_missed"] for r in judged if r["lots_missed"]]),
        "by_reason": _count(x["reason"] for x in lots),
        "listed_after_a_later_positive": sum(1 for x in lots if x["listed_after_a_later_positive_at"]),
        "hours_from_the_alarm_to_the_positive_that_listed_them_per_case": _five(list(hours.values())),
        "still_missed_after_the_last_positive": sum(r["final_lots_missed"] or 0 for r in judged),
        "cases_still_missing_lots_after_the_last_positive": sorted(
            r["seed"] for r in judged if r["final_lots_missed"]),
        "lots": lots,
    }


def by_first_positive(judged, cases=None):
    """The same numbers apart for the two kinds of alarm: a swab of a product-contact surface (the rule
    opens a machine window) and a finished pack (the rule lists the named lot and holds the rest as suspect)."""
    out = {}
    for name, rows in (("contact swab", [r for r in judged if not (r["first_positive_kind"] or "").startswith("pack")]),
                       ("finished pack", [r for r in judged if (r["first_positive_kind"] or "").startswith("pack")])):
        wide = width(rows, cases or {})
        out[name] = {
            "cases": len(rows), "seeds": sorted(r["seed"] for r in rows),
            "truth_lots": sum(r["truth_lots"] for r in rows),
            "lots_missed": sum(r["lots_missed"] for r in rows),
            "lots_missed_held_as_suspect": sum(r["lots_missed_held_as_suspect"] for r in rows),
            "lots_missed_nowhere": sum(r["lots_missed_nowhere"] for r in rows),
            "cases_with_lots_missed": sum(1 for r in rows if r["lots_missed"]),
            "lots_missed_after_the_last_positive": sum(r["final_lots_missed"] or 0 for r in rows),
            "exposed_lots_not_on_the_list": sum(r.get("exposed_not_listed") or 0 for r in rows),
            "exposed_lots_not_on_the_list_after_the_last_positive": sum(
                r.get("final_exposed_not_listed") or 0 for r in rows),
            "cause_already_removed_at_the_alarm": sum(1 for r in rows if r.get("cause_removed_before_alarm")),
            "cause_survived_a_deep_clean": sum(1 for r in rows if r["deep_cleans_survived"]),
            "later_positives": sum(r["later_positives_played"] or 0 for r in rows),
            "later_positives_that_widened_the_list": sum(r["later_positives_widened"] or 0 for r in rows),
            "lots_listed": wide["lots_listed"], "lots_recalled_for_nothing": wide["lots_recalled_for_nothing"],
            "pooled_share_recalled_for_nothing": wide["pooled_share_recalled_for_nothing"],
            "lots_recalled_for_nothing_by_what_they_were": wide["lots_recalled_for_nothing_by_what_they_were"],
            "lots_listed_by_the_rules_reason": wide["lots_listed_by_the_rules_reason"],
            "list_lots": _five([r["list_lots"] for r in rows]),
            "lots_missed_per_case": _five([r["lots_missed"] for r in rows]),
            "recalled_for_nothing": _five([r["recalled_for_nothing"] for r in rows]),
            "share_recalled_for_nothing": _five([r["share_recalled_for_nothing"] for r in rows]),
            "share_never_exposed": _five([r.get("share_never_exposed") for r in rows]),
            "window_days_before_alarm": _five([r.get("window_days_before_alarm") for r in rows]),
            "cause_days_before_alarm": _five([r.get("cause_days_before_alarm") for r in rows]),
            "seconds_of_calculation": _five([r["calc_seconds_to_list"] for r in rows]),
        }
    return out


def width(judged, cases):
    """Why the lists are wide: the lots recalled for nothing by what they were, and the list by the
    rule's own reason for each lot."""
    kinds, reasons = dict.fromkeys(comparison.FOR_NOTHING_KINDS, 0), {}
    for r in judged:
        head = _head(cases.get(r["seed"]) or {}) or {}
        for kind, n in (head.get("for_nothing_kinds") or {}).items():
            kinds[kind] = kinds.get(kind, 0) + n
        for reason, n in (head.get("listed_by_rule_reason") or {}).items():
            entry = reasons.setdefault(reason, {"lots": 0, "contaminated": 0})
            entry["lots"] += n["lots"]
            entry["contaminated"] += n["contaminated"]
    listed = sum(r["list_lots"] for r in judged)
    nothing = sum(r["recalled_for_nothing"] for r in judged)
    return {
        "lots_listed": listed, "lots_recalled_for_nothing": nothing,
        "pooled_share_recalled_for_nothing": round(nothing / listed, 4) if listed else None,
        "share_recalled_for_nothing": _five([r["share_recalled_for_nothing"] for r in judged]),
        "share_never_exposed": _five([r.get("share_never_exposed") for r in judged]),
        "lots_recalled_for_nothing_by_what_they_were": kinds,
        "lots_listed_by_the_rules_reason": dict(sorted(reasons.items())),
        "window_days_before_alarm": _five([r.get("window_days_before_alarm") for r in judged]),
        "cause_days_before_alarm": _five([r.get("cause_days_before_alarm") for r in judged]),
        "cases_where_the_window_has_no_start": sum(
            1 for r in judged if r["outcome"] == "list ready" and r.get("window_from") is None
            and r.get("cause_days_before_alarm") is not None),
    }


def later(judged, cases):
    """What the later positives of the same cause did to the list (lots started before the alarm only)."""
    events = []
    for r in judged:
        case = cases.get(r["seed"]) or {}
        if case.get("head") is None:
            continue
        for step, mail in zip(case["steps"][case["head"] + 1:], case["lists"][case["head"] + 1:]):
            events.append({"seed": r["seed"], "at": mail["at"], "sample_id": mail["sample_id"],
                           "added": step["added"], "widened": step["widened"],
                           "added_were_contaminated": step["added_were_contaminated"],
                           "lots_missed_after": step["lots_missed"]})
    wide = [e for e in events if e["widened"]]
    return {
        "cases_with_a_later_positive": len({e["seed"] for e in events}),
        "later_positives": len(events), "later_positives_that_widened_the_list": len(wide),
        "cases_where_a_later_positive_widened_the_list": sorted({e["seed"] for e in wide}),
        "lots_added_when_widened": _five([e["added"] for e in wide]),
        "added_lots_that_were_contaminated": sum(e["added_were_contaminated"] for e in wide),
        "same_minute_positives": sum(r.get("same_minute_positives") or 0 for r in judged),
        "events": events,
    }


def summarise(rows, cases=None):
    """The totals and the spread over the result rows. The rule's numbers are over the cases with an
    alarm (a list, or an alarm that opened no case: every lot missed). ``cases``: seed -> the case's
    result file and truth, for the reasons; without it only the rows are summarised."""
    cases = cases or {}
    ready = [r for r in rows if r["outcome"] == "list ready"]
    judged = [r for r in rows if r.get("lots_missed") is not None]
    outcomes = {}
    for r in rows:
        outcomes[r["outcome"]] = outcomes.get(r["outcome"], 0) + 1
    keys = ("truth_lots", "exposed_lots", "contaminated_lots_started_after_alarm", "list_lots", "affected",
            "uncertain", "suspect", "lots_missed",
            "lots_missed_held_as_suspect", "lots_missed_nowhere", "exposed_not_listed",
            "recalled_for_nothing", "recalled_for_nothing_exposed", "recalled_for_nothing_never_exposed",
            "share_recalled_for_nothing", "share_never_exposed", "window_days_before_alarm",
            "cause_days_before_alarm", "story_minutes_to_list", "calc_seconds_to_list",
            "later_positives_played", "later_positives_widened", "later_positives_added_lots", "final_list_lots",
            "final_lots_missed", "final_exposed_not_listed", "final_share_recalled_for_nothing",
            "final_listed_started_after_the_alarm",
            "truth_packs", "truth_packs_left_dairy_before_alarm", "truth_packs_at_customer_before_alarm")
    return {
        "synthetic": True,
        "what": WHAT,
        "cases": len(rows), "seeds": sorted(r["seed"] for r in rows), "outcomes": outcomes,
        "cases_with_a_list": len(ready),
        "alarms_that_opened_no_case": sorted(r["seed"] for r in rows if r["outcome"] == "no case opened"),
        "cases_with_no_alarm_after_every_draw": sorted(r["seed"] for r in rows if r["outcome"] == "no alarm"),
        "cases_not_complete": sorted(r["seed"] for r in rows if not complete(r)),
        "cases_with_lots_missed": sum(1 for r in judged if r["lots_missed"]),
        "cases_where_the_cause_survived_a_deep_clean": sum(1 for r in judged if r["deep_cleans_survived"]),
        "lots_missed_where_the_cause_survived_a_deep_clean": sum(r["lots_missed"] for r in judged
                                                                 if r["deep_cleans_survived"]),
        "draws_never_detected": sum(r["draws_never_detected"] or 0 for r in rows),
        "pooled_share_recalled_for_nothing": (round(sum(r["recalled_for_nothing"] for r in judged)
                                                    / sum(r["list_lots"] for r in judged), 4)
                                              if sum(r["list_lots"] for r in judged) else None),
        "detection": detection(rows, cases),
        "lots_missed": missed(judged, cases),
        "by_first_positive": by_first_positive(judged, cases),
        "contaminated_lots_started_after_the_alarm_not_counted": {
            "total": sum(r.get("contaminated_lots_started_after_alarm") or 0 for r in judged),
            "per_case": _five([r.get("contaminated_lots_started_after_alarm") for r in judged]),
            "note": "in a mock recall nobody stops the line or orders a clean after the alarm; these lots are "
                    "neither in the truth nor judged"},
        "recalled_for_nothing": width(judged, cases),
        "time_to_a_list": {
            "story_minutes_from_the_first_positive_email_to_the_list": _five(
                [r["story_minutes_to_list"] for r in judged]),
            "note": "0 by construction for the rule alone: the list is stored in the call that takes the e-mail "
                    "in, and the story clock does not move during a call",
            "seconds_of_calculation": _five([r["calc_seconds_to_list"] for r in judged])},
        "later_positives": later(judged, cases),
        "spread": {key: _spread([r.get(key) for r in judged]) for key in keys},
        "distribution": {key: _five([r.get(key) for r in judged]) for key in keys},
        "seconds_per_case": {key: _spread([r[key] for r in rows]) for key in (
            "build_s", "model_s", "create_s", "intake_s", "advance_s", "read_s", "compare_s", "total_s")},
        "seconds_per_case_distribution": {key: _five([r[key] for r in rows]) for key in (
            "build_s", "model_s", "create_s", "intake_s", "advance_s", "read_s", "compare_s", "total_s")},
        "agents": "not run: tool calls and cost per case are empty",
    }


def load(out):
    """The result rows of a batch folder and, by seed, each case's result file and truth."""
    out = Path(out)
    rows, cases = [], {}
    for path in sorted((out / "results").glob("seed-*.json")):
        case = json.loads(path.read_text(encoding="utf-8"))
        truth = out / "truth" / path.name
        case["truth"] = json.loads(truth.read_text(encoding="utf-8")) if truth.exists() else None
        rows.append(case["row"])
        cases[case["row"]["seed"]] = case
    return sorted(rows, key=lambda r: r["seed"]), cases


def _table(head, lines):
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + [
        "| " + " | ".join("" if v is None else str(v) for v in line) + " |" for line in lines]


def _five_line(name, s):
    return [name] + ([s[k] for k in ("n", "min", "q1", "median", "q3", "max", "mean")] if s else [""] * 7)


def write_summary(out):
    out = Path(out)
    rows, cases = load(out)
    with (out / "results.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=runner.ROW_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    summary = summarise(rows, cases)
    (out / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    lines = ["# Mock recalls: summary", "",
             "Synthetic. Rule only. %d case(s): %s. Not complete: %s." % (len(rows), ", ".join(
                 "%d %s" % (n, o) for o, n in sorted(summary["outcomes"].items())),
                 ", ".join("seed %d" % s for s in summary["cases_not_complete"]) or "none"), "",
             "The list is the one set at the first positive (affected and uncertain lots started before the alarm).", "",
             "| Seed | Outcome | Cause | Truth lots | List | Missed | For nothing | Share | Later positives played "
             "of sent (widened) | Missed after them | Calc s | Total s |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append("| %s | %s | %s from %s | %s | %s | %s | %s | %s | %s of %s (%s) | %s | %s | %s |" % tuple(
            "" if v is None else v for v in (
                r["seed"], r["outcome"], r["machine"], r["cause_start"], r["truth_lots"], r["list_lots"],
                r["lots_missed"], r["recalled_for_nothing"], r["share_recalled_for_nothing"],
                r["later_positives_played"], (r["positives_sent"] or 1) - 1, r["later_positives_widened"],
                r["final_lots_missed"], r["calc_seconds_to_list"], r["total_s"])))
    lines += ["", "| Number (cases with a list) | Total | Min | Median | Max |", "|---|---|---|---|---|"]
    for key, s in summary["spread"].items():
        if s:
            total = "" if "share" in key or "seconds" in key or "minutes" in key or "days" in key else s["total"]
            lines.append("| %s | %s | %s | %s | %s |" % (key, total, s["min"], s["median"], s["max"]))
    lines += ["", "All lists together: %s of the listed lots were not contaminated. Causes drawn and never seen by "
              "routine sampling before these cases: %d." % (summary["pooled_share_recalled_for_nothing"],
                                                            summary["draws_never_detected"])]
    seen = summary["detection"]
    first, every = seen["first_cause_of_each_history"], seen["every_cause_drawn"]
    lines += ["", "## Detection", "",
              "First cause drawn in each history: %d of %d detected by a routine sample, %d never (seeds %s)." % (
                  first["detected"], first["causes"], first["never_detected"],
                  ", ".join(str(s) for s in first["seeds_never_detected"]) or "none"),
              "Every cause drawn: %d of %d detected, %d never." % (
                  every["detected"], every["causes"], every["never_detected"]),
              "First positive: %s. Causes never detected, how they ended: %s." % (
                  seen["detected"]["first_positive"], seen["never_detected"]["how_it_ended"]), ""]
    lines += _table(["Number", "n", "min", "q1", "median", "q3", "max", "mean"], [
        _five_line(name, block[key]) for block, key, name in (
            (seen["detected"], "days_from_cause_start_to_the_positive_sample", "detected: days, cause start to the sample"),
            (seen["detected"], "lab_hours_from_sample_to_email", "detected: lab hours, sample to e-mail"),
            (seen["detected"], "days_from_cause_start_to_alarm", "detected: days, cause start to alarm"),
            (seen["detected"], "days_from_cause_start_to_alarm_first_causes_only", "the same, first causes only"),
            (seen["never_detected"], "days_there", "never detected: days there"),
            (seen["never_detected"], "contaminated_lots", "never detected: contaminated lots"),
            (seen["never_detected"], "packs_left_the_dairy", "never detected: packs that left the dairy"),
            (seen["never_detected"], "contact_swabs_taken_while_there", "never detected: contact swabs while there"),
            (seen["never_detected"], "pack_samples_of_contaminated_lots", "never detected: pack samples of its lots"))])
    lines += ["", "## Distribution over the cases with an alarm", ""]
    lines += _table(["Number", "n", "min", "q1", "median", "q3", "max", "mean"],
                    [_five_line(key, s) for key, s in summary["distribution"].items()])
    gone = summary["lots_missed"]
    lines += ["", "## Lots missed", "",
              "%d of %d truly contaminated lots missed (%d held as suspect, %d nowhere), in %d case(s): %s. "
              "Cases by lots missed: %s. By reason: %s. Listed after a later positive: %d; still missed after "
              "the last: %d." % (
                  gone["lots_missed"], gone["truth_lots"], gone["of_which_held_as_suspect"], gone["of_which_nowhere"],
                  len(gone["cases_with_lots_missed"]), gone["cases_with_lots_missed"] or "none",
                  gone["cases_by_lots_missed"], gone["by_reason"], gone["listed_after_a_later_positive"],
                  gone["still_missed_after_the_last_positive"]), ""]
    lines += _table(["Seed", "Machine", "First positive", "Lot", "Route", "Started", "Reason", "Listed later at"], [
        (x["seed"], x["machine"], x["first_positive"], x["lot_id"], x["route"], x["t_start"], x["reason_text"],
         x["listed_after_a_later_positive_at"] or "never") for x in gone["lots"]])
    lines += ["", "## By the kind of the first positive", ""]
    kinds = summary["by_first_positive"]
    names = list(kinds)
    lines += _table(["Number"] + names, [
        [key] + [kinds[n][key] for n in names] for key in (
            "cases", "truth_lots", "lots_missed", "lots_missed_held_as_suspect", "lots_missed_nowhere",
            "cases_with_lots_missed", "lots_missed_after_the_last_positive", "exposed_lots_not_on_the_list",
            "exposed_lots_not_on_the_list_after_the_last_positive", "cause_already_removed_at_the_alarm",
            "cause_survived_a_deep_clean", "later_positives", "later_positives_that_widened_the_list",
            "lots_listed", "lots_recalled_for_nothing", "pooled_share_recalled_for_nothing",
            "lots_recalled_for_nothing_by_what_they_were")] + [
        ["%s: min / q1 / median / q3 / max" % key] + [
            " / ".join(str(kinds[n][key][k]) for k in ("min", "q1", "median", "q3", "max")) if kinds[n][key] else ""
            for n in names] for key in ("list_lots", "lots_missed_per_case", "recalled_for_nothing",
                                        "share_recalled_for_nothing", "share_never_exposed",
                                        "window_days_before_alarm", "cause_days_before_alarm",
                                        "seconds_of_calculation")])
    lines += ["", "Contaminated lots started after the alarm, not counted: %s." % (
        summary["contaminated_lots_started_after_the_alarm_not_counted"],)]
    wide = summary["recalled_for_nothing"]
    lines += ["", "## Recalled for nothing", "",
              "%s lots listed, %s not contaminated. By what they were: %s." % (
                  wide["lots_listed"], wide["lots_recalled_for_nothing"],
                  wide["lots_recalled_for_nothing_by_what_they_were"]), ""]
    lines += _table(["The rule's reason", "Lots listed", "Of which contaminated"], [
        (reason, n["lots"], n["contaminated"]) for reason, n in wide["lots_listed_by_the_rules_reason"].items()])
    after = summary["later_positives"]
    lines += ["", "## Later positives", "",
              "%d later positive(s) in %d case(s); %d widened the list (cases %s); lots added when widened: %s; "
              "of the lots added, %d were contaminated. Same-minute positives: %d." % (
                  after["later_positives"], after["cases_with_a_later_positive"],
                  after["later_positives_that_widened_the_list"],
                  after["cases_where_a_later_positive_widened_the_list"] or "none", after["lots_added_when_widened"],
                  after["added_lots_that_were_contaminated"], after["same_minute_positives"])]
    lines += ["", "| Seconds per case | Min | Median | Max |", "|---|---|---|---|"]
    for key, s in summary["seconds_per_case"].items():
        if s:
            lines.append("| %s | %s | %s | %s |" % (key, s["min"], s["median"], s["max"]))
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return summary


def record(case):
    """One case for the published file: the hidden cause, the alarm, the truth's size, each list with
    when it was ready, the lots missed and why, the lots recalled for nothing, the later positives."""
    r, truth, steps = case["row"], case.get("truth") or {}, case.get("steps") or []
    head = case.get("head")
    cause = truth.get("cause") or {}
    lists = []
    for n, (step, mail) in enumerate(zip(steps, case.get("lists") or [])):
        lists.append({
            "is": ("the list ready to sign" if n == head else "before it, same minute" if n < head
                   else "after a later positive"),
            "email_at": mail["at"], "sample_id": mail["sample_id"], "ready_at": mail["list_at"],
            "seconds_of_calculation": mail["intake_seconds"], "cases_open": mail["cases"],
            "lots": step["list_lots"], "affected": step["affected"], "uncertain": step["uncertain"],
            "suspect_not_on_the_list": step["suspect"],
            "listed_started_after_the_alarm_not_judged": step["listed_started_after_the_alarm"],
            "lots_missed": step["lots_missed"], "lots_missed_held_as_suspect": step["lots_missed_held_as_suspect"],
            "exposed_lots_not_on_the_list": step["exposed_not_listed"],
            "missed": [{**{k: w[k] for k in ("lot_id", "route", "t_start", "reason", "reason_text")},
                        "rule_group": sorted({x["group"] for x in w["rule"]})}
                       for w in step.get("missed_why") or []],
            "recalled_for_nothing": step["recalled_for_nothing"],
            "recalled_for_nothing_exposed": step["recalled_for_nothing_exposed"],
            "share_recalled_for_nothing": step["share_recalled_for_nothing"],
            "recalled_for_nothing_by_what_they_were": step.get("for_nothing_kinds"),
            "listed_by_the_rules_reason": step.get("listed_by_rule_reason"),
            "added": step["added"], "widened": step["widened"],
            "added_were_contaminated": step["added_were_contaminated"]})
    return {
        "seed": r["seed"], "outcome": r["outcome"], "complete": complete(r),
        "hidden_cause": {
            "machine": cause.get("machine"), "line": cause.get("line"), "started": cause.get("start"),
            "start_event": cause.get("start_event"), "removed_at": cause.get("removed_at"),
            "removed_by": cause.get("removed_by"), "deep_cleans_survived": r["deep_cleans_survived"],
            "already_removed_at_the_alarm": r.get("cause_removed_before_alarm"),
            "first_cause_drawn_in_this_history": r["first_cause_detected"],
            "causes_drawn_and_never_detected_before_it": r["draws_never_detected"]},
        "alarm": {
            "first_positive": r["first_positive"], "kind": r["first_positive_kind"],
            "sample_taken": r["first_positive_taken"], "email_at": r["alarm_at"],
            "cause_days_before_the_sample": r["cause_days_before_first_positive_sample"],
            "lab_hours_from_sample_to_email": r["lab_hours_from_sample_to_email"],
            "cause_days_before_alarm": r["cause_days_before_alarm"]},
        "truth": {
            "lots": r["truth_lots"], "lot_ids": truth.get("truth_lots"), "exposed_lots": r["exposed_lots"],
            "contaminated_lots_started_after_the_alarm_not_counted": len(truth.get("not_counted_after_alarm") or []),
            "packs": r["truth_packs"], "packs_left_the_dairy_before_alarm": r["truth_packs_left_dairy_before_alarm"],
            "packs_at_a_customer_before_alarm": r["truth_packs_at_customer_before_alarm"]},
        "list_ready_to_sign": {
            "lots": r["list_lots"], "ready_at": lists[head]["ready_at"] if lists and head is not None else None,
            "story_minutes_from_the_email": r["story_minutes_to_list"],
            "seconds_of_calculation": r["calc_seconds_to_list"],
            "window_from": r["window_from"], "window_days_before_alarm": r["window_days_before_alarm"]},
        "lots_missed": r["lots_missed"], "lots_missed_held_as_suspect": r["lots_missed_held_as_suspect"],
        "lots_missed_nowhere": r["lots_missed_nowhere"],
        "recalled_for_nothing": r["recalled_for_nothing"],
        "share_recalled_for_nothing": r["share_recalled_for_nothing"],
        "later_positives": [x for x in lists[head + 1:]] if head is not None else [],
        "lots_missed_after_the_last_positive": r["final_lots_missed"],
        "lists": lists,
        "seconds": {k: r[k] for k in ("build_s", "model_s", "create_s", "intake_s", "advance_s", "read_s",
                                      "compare_s", "total_s")},
        "between_emails": r["between_emails"], "error": r["error"],
    }


def publish(out, target):
    """The machine-readable results: the summary and one record per case. Seconds are this machine's
    on that day; everything else is the same on every run of the same seeds."""
    rows, cases = load(out)
    truth = next((c["truth"] for c in cases.values() if c.get("truth")), {})
    document = {
        "synthetic": True, "what": WHAT,
        "read_this_first": [
            "Every figure is synthetic: the plant, the histories, the contamination and the lab results.",
            "The hidden cause follows this project's own assumptions (below); none is a measured rate.",
            "The rule and the model are both this project's: the numbers say how the rule behaves on these "
            "assumptions, not how it would behave in a dairy.",
            "The rule's numbers are over the cases with an alarm; the causes never detected are counted apart.",
            "The story stops at the alarm: lots started after it are neither in the truth nor judged.",
            "No person and no agent acts: no line is stopped, no follow-up swab is taken, no clean is ordered."],
        "model_version": truth.get("model_version"), "assumptions": truth.get("assumptions"),
        "summary": summarise(rows, cases),
        "cases": [record(cases[r["seed"]]) for r in rows],
    }
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(document, indent=1) + "\n", encoding="utf-8")
    return document


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", nargs="+", required=True, help="numbers and ranges: 1 2 7-12")
    parser.add_argument("--jobs", type=int, default=2, help="cases run at the same time")
    parser.add_argument("--out", required=True, help="the batch folder, under tests/_out/")
    parser.add_argument("--budget", type=int, default=runner.BUDGET_SECONDS, help="seconds before a case is stopped")
    parser.add_argument("--redo-failed", action="store_true",
                        help="run again the cases that did not reach their end (no list, or later positives not played)")
    parser.add_argument("--skip-advance", action="store_true",
                        help="between two e-mails, let the intake call alone step the plant (no POST advance)")
    parser.add_argument("--publish", help="also write the machine-readable results to this file (to be committed)")
    args = parser.parse_args(argv)
    out = Path(args.out).resolve()
    if (ROOT / "tests" / "_out").resolve() not in out.parents:
        raise SystemExit("--out must be under tests/_out/ (what a run writes stays out of data/ and out of git)")
    out.mkdir(parents=True, exist_ok=True)
    wanted = seeds(args.seeds)
    ran = run_batch(out, wanted, max(1, args.jobs), args.budget, args.redo_failed, not args.skip_advance)
    summary = write_summary(out)
    if args.publish:
        publish(out, args.publish)
    print("ran %d case(s), %d already finished; outcomes %s; not complete: %s; summary in %s" % (
        len(ran), len(wanted) - len(ran), summary["outcomes"], summary["cases_not_complete"] or "none",
        out / "summary.md"), flush=True)
    return 0 if not summary["cases_not_complete"] else 1


if __name__ == "__main__":
    sys.exit(main())
