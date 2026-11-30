"""The hidden cause of a mock recall, and the truth that follows from it.

Given a built history (the records file of the plant engine) and a seed, this model decides
where a contamination really was: which machine carried it, from when, which cleans it survived,
which pack lots it reached, and which of the routine samples already in the history would have
come back positive. The twin never sees any of it.

Standard library only. It reads the history's source records (MES pack runs, hand cleans,
equipment master, lab samples and the lab's first report of each, deliveries) and nothing else:
no tracking table, no rule, no engine, no agent. docs/twin-mock-recalls.md states every assumption.

Every probability below is an ASSUMPTION of this model, not a measured rate.
"""
from contextlib import closing
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
import random
import sqlite3

# 2: the truth file also describes each cause never detected and what could have seen it. The dice are
#    those of version 1: the same seed gives the same cause, the same lots and the same positives.
MODEL_VERSION = 2
MARKER_PREFIX = "MOCK-RECALL-TRUTH-"
MAX_DRAWS = 50

ASSUMPTIONS = {
    "cause_kind": {
        "value": "harbourage on one product-contact machine (a slicer or the grater)",
        "why": "the first of the three places of the proposal; drain and make-lot causes are not built yet"},
    "machine": {
        "value": "one of the machines of the equipment master, each equally likely",
        "why": "no reason to prefer one"},
    "p_start_after_short_clean": {
        "value": 0.5,
        "why": "half of the causes start at the end of a short clean between shifts (a visible event), "
               "the other half at a minute of a run with no visible event; the history has no maintenance job"},
    "start_not_in_first_days": {
        "value": 7, "why": "days after the first pack day; the plant has a week of records before the cause"},
    "start_not_in_last_days": {
        "value": 10, "why": "days before the last pack day; leaves room for a sample and its three lab days"},
    "p_survive_clean": {
        "value": {"short": 1.0, "daily_full": 0.9, "deep": 0.3, "re_clean": 0.3},
        "why": "a niche is not reached by the short clean, rarely by the daily full clean; the weekly deep "
               "clean removes it in 70% of cases and fails in 30% (the case a rule based on the last "
               "verified clean can miss)"},
    "p_lot_contaminated": {
        "value": 0.6, "why": "contact contamination is intermittent: a lot run on the machine while the "
                             "harbourage is there is contaminated with this chance"},
    "p_offcuts_carry": {
        "value": 0.5, "why": "the offcuts of a contaminated sliced lot contaminate the lot grated in the same "
                             "shift with this chance, whether or not an offcut sheet was kept; no carry-over "
                             "on the grater to later lots"},
    "p_swab_positive": {
        "value": 0.5, "why": "a product-contact swab of the machine taken while the harbourage is there is "
                             "positive with this chance; a clean surface is never positive"},
    "p_pack_positive": {
        "value": 0.2, "why": "a finished-pack sample (25 g) of a contaminated lot is positive with this "
                             "chance; a clean lot is never positive"},
    "email_minutes_before_due": {
        "value": 1, "why": "the lab's e-mail for a positive is dated one minute before the history's own "
                           "(negative) report of that sample, because the API takes an e-mail only for a "
                           "sample still pending"},
    "a_mock_recall_has_an_alarm": {
        "value": True, "why": "a drawn cause that no routine sample of the history sees gives no recall to "
                              "measure: it is set aside, described and counted in the truth file and the result "
                              "row (a recall that never starts), and the next cause is drawn; the rule's numbers "
                              "are therefore conditional on an alarm, and the share of causes never detected is "
                              "reported beside them"},
    "story_stops_at_the_alarm": {
        "value": True, "why": "what the plant does after the first positive is not modelled: lots started "
                              "after it and samples taken after it are left out of the truth"},
}


def _p(name):
    return ASSUMPTIONS[name]["value"]


def _minus(moment, minutes):
    return (datetime.fromisoformat(moment) - timedelta(minutes=minutes)).isoformat(timespec="minutes")


def _plus(moment, minutes):
    return _minus(moment, -minutes)


def _rng(seed, *key):
    return random.Random("mock-recall:%s:%s" % (seed, "|".join(str(k) for k in key)))


def days_between(a, b):
    """Days from one minute to another, to one decimal; None if either is missing."""
    if not a or not b:
        return None
    return round((datetime.fromisoformat(b) - datetime.fromisoformat(a)).total_seconds() / 86400, 1)


def hours_between(a, b):
    """Hours from one minute to another, to one decimal; None if either is missing."""
    if not a or not b:
        return None
    return round((datetime.fromisoformat(b) - datetime.fromisoformat(a)).total_seconds() / 3600, 1)


def _rows(conn, sql, params=()):
    return [dict(r) for r in conn.execute(sql, params)]


def read_history(path):
    """The records this model needs, read only."""
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        equipment = {}
        for e in _rows(conn, "SELECT line_id, kind, machine_id, offcut_feeders FROM mes_equipment ORDER BY line_id"):
            e["offcut_feeders"] = json.loads(e["offcut_feeders"] or "[]")
            equipment[e["line_id"]] = e
        return {
            "equipment": equipment,
            "runs": _rows(conn, "SELECT lot_id, line_id, slicer_id AS machine, shift, t_start, t_end, packs "
                                "FROM mes_pack_runs ORDER BY t_start, lot_id"),
            "cleans": _rows(conn, "SELECT clean_id, equipment_id, clean_type, t_start, t_end FROM cip_manual_cleans "
                                  "WHERE t_end IS NOT NULL ORDER BY t_end, clean_id"),
            "samples": _rows(conn, "SELECT s.sample_id, s.programme, s.sample_type, s.equipment_id, s.site, s.zone, "
                                   "s.lot_id, s.t_taken, (SELECT min(r.t_issued) FROM lims_results r "
                                   "WHERE r.sample_id = s.sample_id) AS due FROM lims_samples s "
                                   "ORDER BY s.t_taken, s.sample_id"),
            "shipped": _rows(conn, "SELECT l.lot_id, l.packs, d.t_goods_issue, d.t_delivered FROM erp_delivery_lines l "
                                   "JOIN erp_deliveries d ON d.delivery_id = l.delivery_id "
                                   "WHERE d.t_goods_issue IS NOT NULL ORDER BY d.t_goods_issue, l.lot_id"),
        }


def choose_cause(history, seed, force=None):
    """Which machine, from when, and how it started. ``force`` (tests) fixes machine and start."""
    machines = sorted(e["machine_id"] for e in history["equipment"].values())
    if force:
        if force["machine"] not in machines:
            raise ValueError("Unknown machine: %s" % force["machine"])
        return {"kind": "harbourage", "machine": force["machine"], "start": force["start"],
                "start_event": "fixed by the caller", "start_record": None}
    r = _rng(seed, "cause")
    machine = r.choice(machines)
    runs = [x for x in history["runs"] if x["machine"] == machine]
    first = _plus(runs[0]["t_start"][:10] + "T00:00", 1440 * _p("start_not_in_first_days"))
    last = _minus(runs[-1]["t_start"][:10] + "T00:00", 1440 * _p("start_not_in_last_days"))
    after_short = r.random() < _p("p_start_after_short_clean")
    cleans = [c for c in history["cleans"] if c["equipment_id"] == machine and c["clean_type"] == "short"
              and first <= c["t_end"] < last]
    ended = [x for x in runs if first <= x["t_start"] < last and x["t_end"]]
    if not cleans or not ended:
        raise ValueError("The history is too short for a hidden cause (it needs more than %d pack days)"
                         % (_p("start_not_in_first_days") + _p("start_not_in_last_days")))
    if after_short:
        clean = r.choice(cleans)
        return {"kind": "harbourage", "machine": machine, "start": clean["t_end"],
                "start_event": "after a short clean", "start_record": clean["clean_id"]}
    run = r.choice(ended)
    minutes = int((datetime.fromisoformat(run["t_end"]) - datetime.fromisoformat(run["t_start"])).total_seconds() // 60)
    return {"kind": "harbourage", "machine": machine, "start": _plus(run["t_start"], r.randrange(minutes)),
            "start_event": "no visible event", "start_record": run["lot_id"]}


def decide(history_path, seed, force=None):
    """The truth of one mock recall: a dict that is written to the truth file and nowhere else.

    A mock recall needs an alarm. A drawn cause that no routine sample of the history sees is a
    recall that never starts: it is set aside, described and counted (``draws_never_detected``: where,
    from when, how long, how many lots and packs, how many samples could have seen it), and the next
    one is drawn, up to MAX_DRAWS. ``first_cause_detected`` says whether the first cause drawn in this
    history was the one detected: over a set of histories, the first causes are a sample with no
    selection. With ``force`` (tests) the cause is fixed and there is one draw only.
    ``history_path`` may also be the dict already read by ``read_history``.
    """
    h = history_path if isinstance(history_path, dict) else read_history(history_path)
    unseen = []
    for draw in range(1 if force else MAX_DRAWS):
        truth = _draw(h, "%s.%d" % (seed, draw), force)
        if truth["alarm_at"] or force:
            break
        unseen.append({"draw": draw, "machine": truth["cause"]["machine"], "start": truth["cause"]["start"],
                       "start_event": truth["cause"]["start_event"],
                       "removed_at": truth["cause"]["removed_at"], "removed_by": truth["cause"]["removed_by"],
                       "contaminated_lots": len(truth["contaminated"]), **truth["detection"],
                       "packs_in_contaminated_lots": truth["packs"]["in_contaminated_lots"],
                       "packs_left_the_dairy": truth["packs"]["left_the_dairy_by_the_end_of_the_history"]})
    truth = {"model_version": MODEL_VERSION, "seed": seed, "synthetic": True, "draw": draw,
             "first_cause_detected": bool(truth["alarm_at"]) and draw == 0,
             "draws_never_detected": unseen, "assumptions": {k: v["value"] for k, v in ASSUMPTIONS.items()}, **truth}
    digest = hashlib.sha256(json.dumps(truth, sort_keys=True).encode()).hexdigest()[:20]
    return {"marker": MARKER_PREFIX + digest, **truth}


def _draw(h, seed, force=None):
    """One drawn cause and what follows from it. ``seed`` is the case's seed and the draw's number."""
    cause = choose_cause(h, seed, force)
    machine, start = cause["machine"], cause["start"]
    line = next(e for e in h["equipment"].values() if e["machine_id"] == machine)

    # What each later clean of the machine does to the harbourage.
    survived, removed_at, removed_by = [], None, None
    for c in h["cleans"]:
        if c["equipment_id"] != machine or c["t_start"] < start:
            continue
        if _rng(seed, "clean", c["clean_id"]).random() < _p("p_survive_clean")[c["clean_type"]]:
            survived.append({"clean_id": c["clean_id"], "clean_type": c["clean_type"], "t_end": c["t_end"]})
        else:
            removed_at, removed_by = c["t_end"], c["clean_id"]
            break
    cause.update(line=line["line_id"], removed_at=removed_at, removed_by=removed_by, cleans_survived=survived)

    def active(moment):
        return start <= moment and (removed_at is None or moment < removed_at)

    # Lots run on the machine while the harbourage is there, and the ones it really reached.
    exposed, contaminated = [], {}
    for x in h["runs"]:
        if x["machine"] != machine or (x["t_end"] is not None and x["t_end"] <= start):
            continue
        if removed_at is not None and x["t_start"] >= removed_at:
            continue
        exposed.append(x["lot_id"])
        if _rng(seed, "lot", x["lot_id"]).random() < _p("p_lot_contaminated"):
            contaminated[x["lot_id"]] = {"lot_id": x["lot_id"], "route": "contact with " + machine,
                                         "t_start": x["t_start"], "packs": x["packs"]}
    # Offcuts of a contaminated sliced lot go to the grater of the same shift (the plant's fixed layout).
    by_lot = {x["lot_id"]: x for x in h["runs"]}
    for grater in h["equipment"].values():
        if line["line_id"] not in grater["offcut_feeders"]:
            continue
        for source in [by_lot[i] for i in sorted(contaminated) if by_lot[i]["line_id"] == line["line_id"]]:
            for x in h["runs"]:
                if (x["line_id"] == grater["line_id"] and x["shift"] == source["shift"]
                        and x["t_start"][:10] == source["t_start"][:10] and x["lot_id"] not in contaminated
                        and _rng(seed, "offcut", x["lot_id"], source["lot_id"]).random() < _p("p_offcuts_carry")):
                    contaminated[x["lot_id"]] = {"lot_id": x["lot_id"], "route": "offcuts of " + source["lot_id"],
                                                 "t_start": x["t_start"], "packs": x["packs"]}

    # Which routine samples of the history would have come back positive.
    positives, chances = [], {"contact_swabs": 0, "pack_samples": 0}
    for s in h["samples"]:
        if not active(s["t_taken"]):
            continue
        if s["sample_type"] == "product":
            chance = _p("p_pack_positive") if s["lot_id"] in contaminated else 0.0
        else:
            chance = _p("p_swab_positive") if s["equipment_id"] == machine and s["zone"] == 1 else 0.0
        if chance:
            chances["pack_samples" if s["sample_type"] == "product" else "contact_swabs"] += 1
        key = (s["t_taken"], s["equipment_id"], s["site"], s["lot_id"])
        if chance and _rng(seed, "sample", *key).random() < chance:
            positives.append({"sample_id": s["sample_id"], "sample_type": s["sample_type"],
                              "programme": s["programme"], "equipment_id": s["equipment_id"], "site": s["site"],
                              "lot_id": s["lot_id"], "t_taken": s["t_taken"], "due": s["due"],
                              "email_at": _minus(s["due"], _p("email_minutes_before_due")) if s["due"] else None})
    deliverable = sorted((p for p in positives if p["email_at"]), key=lambda p: (p["email_at"], p["sample_id"]))
    alarm_at = deliverable[0]["email_at"] if deliverable else None
    sent = [p for p in deliverable if p["t_taken"] < alarm_at] if alarm_at else []

    counted = sorted(i for i, c in contaminated.items() if alarm_at is None or c["t_start"] < alarm_at)
    cut = alarm_at or "9999"
    end = max(x["t_end"] or x["t_start"] for x in h["runs"])
    first = deliverable[0] if deliverable else None
    return {
        "cause": cause,
        # How the cause was, or was not, seen. Days are story days, to one decimal.
        "detection": {
            "days_there": days_between(start, removed_at or end),
            "still_there_at_the_end_of_the_history": removed_at is None,
            "exposed_lots": len(exposed),
            "contact_swabs_taken_while_there": chances["contact_swabs"],
            "pack_samples_of_contaminated_lots": chances["pack_samples"],
            "positives_due_after_the_end_of_the_history": sum(1 for p in positives if not p["email_at"]),
            "days_from_start_to_first_positive_sample": days_between(start, first["t_taken"]) if first else None,
            "days_from_start_to_alarm": days_between(start, alarm_at),
            "lab_hours_from_sample_to_email": hours_between(first["t_taken"], alarm_at) if first else None},
        "exposed_lots": exposed,
        "contaminated": [contaminated[i] for i in sorted(contaminated)],
        "truth_lots": counted,
        "not_counted_after_alarm": sorted(set(contaminated) - set(counted)),
        "positives": positives,
        "positives_sent": [p["sample_id"] for p in sent],
        "positives_not_sent": [{"sample_id": p["sample_id"],
                                "why": "result due after the end of the history" if not p["email_at"]
                                else "taken after the alarm"} for p in positives if p not in sent],
        "alarm_at": alarm_at,
        "packs": {
            "in_contaminated_lots": sum(c["packs"] or 0 for c in contaminated.values()),
            "left_the_dairy_by_the_end_of_the_history": sum(x["packs"] for x in h["shipped"]
                                                            if x["lot_id"] in contaminated),
            "in_truth_lots": sum(contaminated[i]["packs"] or 0 for i in counted),
            "left_the_dairy_before_alarm": sum(x["packs"] for x in h["shipped"]
                                               if x["lot_id"] in counted and x["t_goods_issue"] <= cut),
            "at_the_customer_before_alarm": sum(x["packs"] for x in h["shipped"] if x["lot_id"] in counted
                                                and x["t_delivered"] and x["t_delivered"] <= cut)},
    }


def emails(truth):
    """The only thing the twin is given: the lab's e-mails for the positives, in order, with their clock.

    The text says what a lab report says and nothing of the cause."""
    by_id = {p["sample_id"]: p for p in truth["positives"]}
    return [{"at": by_id[i]["email_at"], "sample_id": i,
             "email": "Sample: %s\nResult: detected\nReport: Listeria monocytogenes detected (synthetic lab report)" % i}
            for i in truth["positives_sent"]]
