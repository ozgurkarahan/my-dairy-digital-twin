"""One mock recall, with no screen and no person.

    python -B -m backend.mock_recalls.runner --seed 1 --out tests/_out/e4/batch

For one seed:
  a. a normal history, built by the plant engine with that seed (or reused if already built for it);
  b. the truth and the positives, from the contamination model (contamination.py), written to the
     truth file <out>/truth/seed-NNNN.json: outside the run's databases, outside the twin's data
     folder and outside the pages the server serves;
  c. a run created through the twin's API at the first positive's e-mail clock; each positive's
     e-mail taken in at its clock through the same calls the helper page uses (POST runs, advance,
     intake), the clock advanced between them;
  d. after each e-mail, the list ready to sign read through the read call ``cases``, with what the
     rule stored of its reasons (phase, machine windows, the group and sentence of each lot);
  e. the list compared with the truth (compare.py): one result row, <out>/results/seed-NNNN.json.
     Only lots started before the alarm are judged; each missed lot gets its reason.

The twin's own places are redirected for this process (TWIN_DATA, TWIN_RUNS) to the case folder
<out>/cases/seed-NNNN, so nothing is written to data/twin or data/runs. The truth, the result and
the log are beside the case folder, never inside it.

``play`` is the only part that talks to the twin, and it is given the e-mails only, never the truth.
"""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import sys
import time

from . import compare as comparison
from . import contamination

ROOT = Path(__file__).resolve().parents[2]
BUDGET_SECONDS = 480          # a case that runs longer is stopped and says where the time went
ROW_FIELDS = [
    "seed", "outcome", "machine", "cause_start", "cause_start_event", "cause_removed_at", "cleans_survived",
    "deep_cleans_survived", "first_cause_detected", "draws_never_detected", "lots_of_draws_never_detected",
    "first_positive", "first_positive_kind", "first_positive_taken", "alarm_at",
    "cause_days_before_first_positive_sample", "lab_hours_from_sample_to_email", "cause_days_before_alarm",
    "cause_removed_before_alarm", "truth_lots", "exposed_lots", "contaminated_lots_started_after_alarm",
    # The list ready to sign: the one the rule set at the first positive (lots started before the alarm).
    "list_lots", "affected", "uncertain", "suspect", "lots_missed", "lots_missed_held_as_suspect",
    "lots_missed_nowhere", "missed_reasons", "recalled_for_nothing", "recalled_for_nothing_exposed",
    "recalled_for_nothing_never_exposed", "share_recalled_for_nothing", "share_never_exposed",
    "exposed_not_listed", "window_from", "window_days_before_alarm",
    "story_minutes_to_list", "calc_seconds_to_list", "same_minute_positives",
    # The later positives of the same cause, and the list after the last one played. Lots started after
    # the alarm are not judged (the plant goes on making them: nobody stops the line in a mock recall).
    "positives_sent", "later_positives_played", "later_positives_widened", "later_positives_added_lots",
    "final_list_lots", "final_lots_missed", "final_lots_missed_nowhere", "final_exposed_not_listed",
    "final_recalled_for_nothing",
    "final_share_recalled_for_nothing", "final_listed_started_after_the_alarm",
    "truth_packs", "truth_packs_left_dairy_before_alarm", "truth_packs_at_customer_before_alarm",
    "build_s", "model_s", "create_s", "intake_s", "advance_s", "read_s", "compare_s", "total_s",
    "history_reused", "history_build_s", "between_emails", "stopped_in", "error",
    "agent_tool_calls", "agent_cost",          # the agents' columns: empty until the agents run
]


class Stopped(Exception):
    """The case went over its time budget; the message names the phase."""


def name(seed):
    return "seed-%04d" % seed


def places(out, seed):
    """Where one case keeps its things. The truth, the result and the log (which ends with the result
    row) are beside the case folder, never inside it: the case folder is all the twin is pointed at."""
    out = Path(out).resolve()
    case = out / "cases" / name(seed)
    return {"case": case, "truth": out / "truth" / (name(seed) + ".json"),
            "result": out / "results" / (name(seed) + ".json"), "log": out / "logs" / (name(seed) + ".log"),
            "progress": case / "timing.json"}


def load_twin(case):
    """The twin's modules, with its data and its runs inside the case folder.

    The locations are read once, when twin_paths is first imported, so this must be the first use of
    the twin in the process."""
    if "twin_paths" in sys.modules:
        raise RuntimeError("The twin is already loaded in this process; run a case in its own process")
    os.environ["TWIN_DATA"] = str(case / "data")
    os.environ["TWIN_RUNS"] = str(case / "runs")
    sys.path.insert(0, str(ROOT / "backend" / "twin"))
    import twin_paths as paths
    import twin_engine as engine
    import twin_server as api
    for place in (paths.DATA, paths.RUNS):
        if case.resolve() not in place.parents:
            raise RuntimeError("Refusing to run: the twin would write outside the case folder: %s" % place)
    return paths, engine, api


def history(case, seed, paths, engine):
    """Build the normal history of this seed into the case's data folder, or reuse the one built.

    The run later replays the plant with the engine's default seed, read from the assumptions file,
    so the case gets its own copy of that file with its seed (the engine refuses a different one)."""
    spec = json.loads(paths.LEGACY_ASSUMPTIONS.read_text(encoding="utf-8"))
    spec["seed"] = seed
    own = case / "assumptions.json"
    own.write_text(json.dumps(spec, indent=1), encoding="utf-8")
    paths.LEGACY_ASSUMPTIONS = own
    target, note = paths.HISTORY, case / "history.json"
    if note.exists() and target.exists() and engine.state_path(target).exists():
        built = json.loads(note.read_text(encoding="utf-8"))
        if built.get("seed") == seed and built.get("engine_version") == engine.VERSION:
            return True, built["build_seconds"]
    build = case / "build" / "twin.sqlite"
    for p in (build, engine.state_path(build), target, engine.state_path(target), note):
        p.unlink(missing_ok=True)
    started = time.perf_counter()
    with engine.Engine(build, seed=seed) as plant:
        plant.step(plant.end)
        end = plant.end
    target.parent.mkdir(parents=True, exist_ok=True)
    os.replace(build, target)
    os.replace(engine.state_path(build), engine.state_path(target))
    seconds = round(time.perf_counter() - started, 1)
    note.write_text(json.dumps({"seed": seed, "end": end, "engine_version": engine.VERSION,
                                "build_seconds": seconds}), encoding="utf-8")
    return False, seconds


def view(case):
    """What one stored case says of its scope, in short: the phase, the machine windows and where they
    start, the grater and offcut windows, and the rule's group and sentence for every lot it saw."""
    scope = case["scope"]
    return {
        "case": case["case_id"], "trigger": case["trigger_id"], "phase": scope.get("phase"),
        "windows": [{"machine": w["machine"], "from": w["from"], "to": w["to"], "cutoff": w.get("cutoff"),
                     "clean_id": (w.get("clean") or {}).get("clean_id"), "from_basis": w.get("from_basis")}
                    for w in scope.get("windows") or []],
        "grater_windows": [{k: g.get(k) for k in ("machine", "from", "to", "first_lot", "clean_id", "basis")}
                           for g in scope.get("grater_windows") or []],
        "uncertainty_windows": [{k: b.get(k) for k in ("machine", "alarm_machine", "from", "effective_to")}
                                for b in scope.get("uncertainty_windows") or []],
        "narrowing_available": [{"kind": n.get("kind"), "machine": n.get("machine"), "clean_id": n.get("clean_id"),
                                 "lots_cleared": len(n.get("lots_cleared") or [])}
                                for n in scope.get("narrowing_available") or []],
        "groups": {lot: [g["g"], g["why"]] for lot, g in (scope.get("groups") or {}).items()},
    }


def play(api, run, mails, timing=None, check=lambda phase: None, advance=True):
    """Play the lab's e-mails on a new run through the API; yield the list read after each.

    ``mails`` come from contamination.emails: clock, sample, e-mail text. Nothing of the truth is
    given. Between two e-mails the clock is advanced with POST advance (the plant runs and, while a
    case is open, the rule is refreshed and own stock is held at every put-away); with
    ``advance=False`` the intake call alone steps the plant to the e-mail's clock. Two e-mails of the
    same minute are taken in one after the other at that minute. ``timing`` collects the real seconds
    of each kind of call; ``check(phase)`` is called before each call."""
    timing = {} if timing is None else timing

    def timed(key, call, *args):
        check(key)
        started = time.perf_counter()
        value = call(*args)
        spent = time.perf_counter() - started
        timing[key] = timing.get(key, 0.0) + spent
        return value, spent

    cursor = mails[0]["at"]
    timed("create_s", api.write, "runs", {"run": run, "as_of": cursor})
    for mail in mails:
        at = mail["at"]
        if at > cursor and advance:
            timed("advance_s", api.write, "advance", {"run": run, "as_of": at})
        cursor = at
        taken, spent = timed("intake_s", api.write, "intake", {"run": run, "as_of": at, "email": mail["email"]})
        cases = timed("read_s", api.answer, "cases", {"run": run, "as_of": at})[0]["data"]["cases"]
        own = next((c for c in cases if c["trigger_id"] == mail["sample_id"]), None)
        yield {
            "at": at, "sample_id": mail["sample_id"], "classification": taken["data"].get("classification"),
            "case": own["case_id"] if own else None, "list_at": own["snapshot_at"] if own else None,
            "intake_seconds": round(spent, 3), "cases": len(cases),
            "affected": sorted({i for c in cases for i in c["scope"]["affected"]}),
            "uncertain": sorted({i for c in cases for i in c["scope"]["uncertain"]}),
            "suspect": sorted({i for c in cases for i in c["scope"]["suspect"]}),
            "scopes": [view(c) for c in cases],
        }


def _minutes(a, b):
    return int((datetime.fromisoformat(b) - datetime.fromisoformat(a)).total_seconds() // 60)


def row(seed, truth, lists, result, timing):
    """One result row: the case, the numbers, the times. Agent columns stay empty.

    The headline numbers are those of the list ready to sign, the one set at the first positive
    (after every e-mail of that same minute); the ``final_`` numbers are those of the list after the
    last later positive played. An alarm that opens no case has an empty list: every lot is missed."""
    cause, first = truth["cause"], next((p for p in truth["positives"]
                                         if truth["positives_sent"][:1] == [p["sample_id"]]), None)
    seen = truth.get("detection") or {}
    out = dict.fromkeys(ROW_FIELDS)
    out.update(
        seed=seed, machine=cause["machine"], cause_start=cause["start"], cause_start_event=cause["start_event"],
        cause_removed_at=cause["removed_at"], cleans_survived=len(cause["cleans_survived"]),
        deep_cleans_survived=sum(1 for c in cause["cleans_survived"] if c["clean_type"] == "deep"),
        first_cause_detected=truth.get("first_cause_detected"),
        draws_never_detected=len(truth["draws_never_detected"]),
        lots_of_draws_never_detected=sum(d["contaminated_lots"] for d in truth["draws_never_detected"]),
        first_positive=first["sample_id"] if first else None,
        first_positive_kind=("pack of " + first["lot_id"] if first["sample_type"] == "product"
                             else "swab %s %s (%s)" % (first["equipment_id"], first["site"], first["programme"]))
        if first else None,
        first_positive_taken=first["t_taken"] if first else None,
        cause_days_before_first_positive_sample=seen.get("days_from_start_to_first_positive_sample"),
        lab_hours_from_sample_to_email=seen.get("lab_hours_from_sample_to_email"),
        cause_days_before_alarm=seen.get("days_from_start_to_alarm"),
        alarm_at=truth["alarm_at"], positives_sent=len(truth["positives_sent"]), truth_lots=len(truth["truth_lots"]),
        exposed_lots=len(truth.get("exposed_lots") or []),
        # What the plant went on making after the alarm, contaminated: not in the truth, not judged.
        contaminated_lots_started_after_alarm=len(truth.get("not_counted_after_alarm") or []),
        cause_removed_before_alarm=bool(truth["alarm_at"] and cause["removed_at"]
                                        and cause["removed_at"] <= truth["alarm_at"]),
        truth_packs=truth["packs"]["in_truth_lots"],
        truth_packs_left_dairy_before_alarm=truth["packs"]["left_the_dairy_before_alarm"],
        truth_packs_at_customer_before_alarm=truth["packs"]["at_the_customer_before_alarm"])
    out.update({k: round(v, 2) for k, v in timing.items()})
    if not truth["alarm_at"]:
        out["outcome"] = "no alarm"
        return out
    head, final, at = result.get("first"), result.get("final"), result.get("head")
    opened = bool(lists) and at is not None and bool(lists[at]["case"])
    out["outcome"] = "list ready" if opened else "no case opened"
    if not head:
        return out
    out.update({k: head[k] for k in ("list_lots", "affected", "uncertain", "suspect", "lots_missed",
                                     "lots_missed_held_as_suspect", "lots_missed_nowhere",
                                     "recalled_for_nothing", "recalled_for_nothing_exposed",
                                     "recalled_for_nothing_never_exposed", "share_recalled_for_nothing",
                                     "share_never_exposed", "exposed_not_listed")})
    reasons = {}
    for item in head.get("missed_why") or []:
        reasons[item["reason"]] = reasons.get(item["reason"], 0) + 1
    own = next((s for s in lists[at].get("scopes") or [] if s["case"] == lists[at]["case"]), None)
    starts = [w["from"] for w in own["windows"]] if own else []
    window = None if not starts or None in starts else min(starts)
    out.update(missed_reasons="; ".join("%d %s" % (n, r) for r, n in sorted(reasons.items())) or None,
               window_from=window if starts else None,
               window_days_before_alarm=contamination.days_between(window, truth["alarm_at"]),
               story_minutes_to_list=_minutes(truth["alarm_at"], lists[at]["list_at"]) if opened else None,
               calc_seconds_to_list=round(sum(x["intake_seconds"] for x in lists[:at + 1]), 3),
               same_minute_positives=result["same_minute_positives"],
               later_positives_played=result["later_positives"],
               later_positives_widened=result["later_positives_widened"],
               later_positives_added_lots=result["later_positives_added_lots"],
               final_list_lots=final["list_lots"], final_lots_missed=final["lots_missed"],
               final_lots_missed_nowhere=final["lots_missed_nowhere"],
               final_exposed_not_listed=final["exposed_not_listed"],
               final_recalled_for_nothing=final["recalled_for_nothing"],
               final_share_recalled_for_nothing=final["share_recalled_for_nothing"],
               final_listed_started_after_the_alarm=final["listed_started_after_the_alarm"])
    return out


def run_case(seed, out, budget=BUDGET_SECONDS, advance=True):
    """One case end to end. Writes the truth file and the result file; returns the result row.

    The result file is written when the first list is ready and again after each later positive,
    so a case stopped during its later positives keeps the numbers of its list."""
    at = places(out, seed)
    case = at["case"]
    for folder in (case, at["truth"].parent, at["result"].parent):
        folder.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    timing = {"build_s": 0.0, "model_s": 0.0, "create_s": 0.0, "intake_s": 0.0, "advance_s": 0.0,
              "read_s": 0.0, "compare_s": 0.0, "total_s": 0.0}
    phase = {"now": "start"}
    extra = {"between_emails": "advance" if advance else "intake only"}

    def note(now):
        phase["now"] = now
        timing["total_s"] = time.perf_counter() - started
        at["progress"].write_text(json.dumps({"seed": seed, "phase": now, **{k: round(v, 2) for k, v in timing.items()}}),
                                  encoding="utf-8")

    def check(now):
        note(now)
        if time.perf_counter() - started > budget:
            raise Stopped(now)

    truth, lists, result = None, [], {"first": None, "final": None}

    def save():
        timing["total_s"] = time.perf_counter() - started
        if truth is None:
            line = dict.fromkeys(ROW_FIELDS)
            line.update(seed=seed, **{k: round(v, 2) for k, v in timing.items()})
        else:
            line = row(seed, truth, lists, result, timing)
        line.update({k: v for k, v in extra.items() if k != "outcome" or line["outcome"] != "list ready"})
        at["result"].write_text(json.dumps({"row": line, "head": result.get("head"), "lists": lists,
                                            "steps": result.get("steps", [])}, indent=1), encoding="utf-8")
        return line

    try:
        note("load")
        paths, engine, api = load_twin(case)
        note("build_s")
        t = time.perf_counter()
        extra["history_reused"], extra["history_build_s"] = history(case, seed, paths, engine)
        timing["build_s"] = time.perf_counter() - t
        check("model_s")
        t = time.perf_counter()
        records = contamination.read_history(paths.HISTORY)
        truth = contamination.decide(records, seed)
        at["truth"].write_text(json.dumps(truth, indent=1), encoding="utf-8")
        timing["model_s"] = time.perf_counter() - t
        mails = contamination.emails(truth)
        # The comparison's side only: when each lot ran and on which machine, to leave out of the
        # judgement the lots started after the alarm and to say why a listed lot was not contaminated.
        runs = {x["lot_id"]: {"machine": x["machine"], "t_start": x["t_start"], "t_end": x["t_end"]}
                for x in records["runs"]}
        contaminated = {c["lot_id"]: c for c in truth["contaminated"]}
        if mails:
            shutil.rmtree(paths.RUNS, ignore_errors=True)        # a run left by an unfinished earlier try
            for item in play(api, "mock-%04d" % seed, mails, timing, check, advance):
                lists.append(item)
                t = time.perf_counter()
                result = comparison.compare(truth["truth_lots"], lists, runs, truth["alarm_at"], truth["cause"],
                                            truth["exposed_lots"])
                for step, played in zip(result["steps"], lists):
                    step["missed_why"] = [comparison.explain(lot, contaminated[lot], truth["cause"],
                                                             played["scopes"], step["missed"])
                                          for lot in step["missed"]]
                    step["listed_by_rule_reason"] = comparison.by_rule_reason(step["judged"], played["scopes"],
                                                                              truth["truth_lots"])
                # Kept in the result file: the rule's sentence for the lots listed, held or true, not for
                # the hundreds it cleared.
                keep = set(item["affected"]) | set(item["uncertain"]) | set(item["suspect"]) | set(contaminated)
                for scope in item["scopes"]:
                    scope["groups"] = {lot: g for lot, g in scope["groups"].items() if lot in keep}
                timing["compare_s"] += time.perf_counter() - t
                save()
    except Stopped as stop:
        # With a list ready the case keeps its numbers; the row says where it stopped.
        extra.update(outcome="stopped: over %d s" % budget, stopped_in=str(stop),
                     error="over %d s: %d of %d positives played" % (budget, len(lists), len(truth["positives_sent"]))
                     if truth else None)
    except Exception as error:   # the row says what failed; the batch goes on
        extra.update(outcome="error", error="%s: %s" % (type(error).__name__, error), stopped_in=phase["now"])
    line = save()
    note("done")
    return line


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--out", required=True, help="the batch folder (under tests/_out/)")
    parser.add_argument("--budget", type=int, default=BUDGET_SECONDS, help="seconds before the case is stopped")
    parser.add_argument("--skip-advance", action="store_true",
                        help="between two e-mails, let the intake call alone step the plant (no POST advance)")
    args = parser.parse_args(argv)
    line = run_case(args.seed, args.out, args.budget, not args.skip_advance)
    print(json.dumps(line), flush=True)
    return 0 if line["outcome"] in ("list ready", "no alarm", "no case opened") else 1


if __name__ == "__main__":
    sys.exit(main())
