"""The agents' numbers in one mock recall: a saved agent record scored against the hidden truth.

Pure functions, no model, no server, no file: a saved record of the Supervisor, what the rule listed
at the alarm and the truth in; one result row out. Used by ``run`` after both agents of a case
have finished (the truth is read only then) and by the tests with fixed records.

Every run (both agents):
    status, seconds, tokens_in, tokens_out    as the record says
    readings                                  tool calls of the run
    readings_withheld                         readings the harness withheld (too large)
    raw / kept / dropped                      findings (Lot Scoping) or hypotheses (Root-Cause) in the
                                              agent's raw answer, kept by the Supervisor, dropped by it
    supervisor_refusals                       items in ``refused`` written by the Supervisor's checks
    truth_seen                                the truth file's marker appears in the record (must be False)

Lot Scoping (it challenges the rule's list; it never sets it). N = lots named in its kept findings,
L = the rule's list at the alarm (affected + uncertain, lots started before the alarm), S = the rule's
suspects, T = the truth's lots, M = T - L (the rule's misses):
    named_on_list = |N & L|, named_off_list = |N - L|, of which contaminated |N - L & T| and clean
    missed_named = |M & N|, missed_nowhere_named = |(M - S) & N|

Root-Cause. The hidden cause is a harbourage on one machine. machine_rank_raw / machine_rank_kept: the
rank (1 = first) of the first hypothesis whose line or text names the cause's machine id, among the
raw hypotheses and among those the Supervisor kept; None when none names it. harbourage_rank_raw /
harbourage_rank_kept: the same, for the first hypothesis that names the machine AND speaks of a harbourage
(a word of CAUSE_WORDS: harbour, niche, biofilm, persist, ...): a keyword test, not a reading. Naming the
machine alone is generous: a hypothesis that blames the hall's air "reaching" the machine names it too.
start_record_named: a kept hypothesis names the short clean the cause started after (when it did).
survived_deep_clean_named: a kept hypothesis names a deep clean the cause survived before the alarm (the
clean a rule based on the last verified deep clean trusts); short and daily cleans are left out, because
the cause survives nearly all of them and naming one says nothing.
"""
import json
import re

from agents.twin_agents.supervisor import parse_answer

LOT_SCOPING, ROOT_CAUSE = "lot-scoping", "root-cause"
SUMMARY_TITLE = "Checked and not checked"
CAUSE_TITLE = re.compile(r"^(Likely|Possible) cause \d+ ")
CAUSE_WORDS = re.compile(r"harbou?r|niche|biofilm|persist|resident|surviv|establish|recontaminat|re-contaminat",
                         re.I)

RUN_FIELDS = ["seed", "agent", "attempt", "agent_run_id", "case_id", "status", "exit_code", "seconds",
              "tokens_in", "tokens_out", "readings", "readings_withheld", "raw", "kept", "dropped",
              "supervisor_refusals", "lots_dropped", "truth_seen", "failure"]
LOT_FIELDS = ["alarm_kind", "rule_list_lots", "rule_suspect_lots", "truth_lots", "rule_missed",
              "rule_missed_held_as_suspect", "rule_missed_nowhere", "named_lots", "named_on_list",
              "named_suspect", "named_off_list", "named_off_list_contaminated", "named_off_list_clean",
              "missed_named", "missed_nowhere_named", "proposals_raw", "proposals_kept", "named", "missed",
              "titles_kept"]
CAUSE_FIELDS = ["alarm_kind", "cause_machine", "cause_start_event", "trigger_on_cause_machine",
                "machine_rank_raw", "machine_rank_kept", "harbourage_rank_raw", "harbourage_rank_kept",
                "top_kept_cause_words", "start_record_named", "survived_deep_clean_named", "titles_kept"]


def names(token, text):
    """``token`` (a machine id such as SL-3, a clean or lot id) stands in ``text`` as a whole word."""
    return bool(token) and re.search(r"(?<![A-Za-z0-9])%s(?![A-Za-z0-9])" % re.escape(token), text or "") is not None


def raw_answer(record):
    """The agent's raw answer as a dict, or None (failed run, answer rejected, no JSON)."""
    ar = record["agent_run"]
    if ar.get("status") != "completed":
        return None
    try:
        return parse_answer(ar.get("answer") or "")
    except ValueError:
        return None


def run_numbers(record, marker=None):
    ar = record["agent_run"]
    refused = ar.get("refused") or []
    raw = raw_answer(record)
    agent = ar.get("agent")
    findings = ar.get("findings") or []
    if agent == ROOT_CAUSE:
        raw_n = len(raw.get("hypotheses") or []) if raw is not None else None
        kept_n = sum(1 for f in findings if CAUSE_TITLE.match(f.get("title") or ""))
    else:
        raw_n = len(raw.get("findings") or []) if raw is not None else None
        kept_n = len(findings)
    text = json.dumps(record, ensure_ascii=False)
    return {
        "agent_run_id": ar.get("agent_run_id"), "case_id": ar.get("case_id"), "status": ar.get("status"),
        "seconds": ar.get("wall_seconds"), "tokens_in": ar.get("input_tokens"), "tokens_out": ar.get("output_tokens"),
        "readings": len(ar.get("tool_calls") or []),
        "readings_withheld": sum(1 for r in refused if "finding" not in r and "seq" in r),
        "raw": raw_n, "kept": kept_n if ar.get("status") == "completed" else None,
        "dropped": (raw_n - kept_n) if raw_n is not None else None,
        "supervisor_refusals": sum(1 for r in refused if "finding" in r),
        "lots_dropped": sum(1 for r in refused if "lot" in r),
        "truth_seen": bool(marker) and marker in text,
        "failure": None if ar.get("status") == "completed" else (ar.get("answer") or "")[:300],
    }


def alarm_kind(truth):
    """What the first positive is: a swab of a machine or a finished pack, and whether it points at the
    cause's machine (a swab of that machine, or a pack of a lot that ran on it)."""
    first = next(p for p in truth["positives"] if p["sample_id"] == truth["positives_sent"][0])
    machine = truth["cause"]["machine"]
    if first["sample_type"] == "product":
        route = next((c["route"] for c in truth["contaminated"] if c["lot_id"] == first["lot_id"]), "")
        return "pack", route == "contact with " + machine
    return "swab", first["equipment_id"] == machine


def score_lot_scoping(record, alarm, truth):
    """``alarm``: what the rule listed at the alarm, lots started before it: ``listed`` (affected and
    uncertain) and ``suspect``."""
    findings = record["agent_run"].get("findings") or []
    raw = raw_answer(record)
    named = {lot for f in findings for lot in f.get("lots") or []}
    listed, suspect, truth_lots = set(alarm["listed"]), set(alarm["suspect"]) - set(alarm["listed"]), set(truth["truth_lots"])
    missed = truth_lots - listed
    off = named - listed
    kind, _ = alarm_kind(truth)
    return {
        "alarm_kind": kind, "rule_list_lots": len(listed), "rule_suspect_lots": len(suspect),
        "truth_lots": len(truth_lots), "rule_missed": len(missed),
        "rule_missed_held_as_suspect": len(missed & suspect), "rule_missed_nowhere": len(missed - suspect),
        "named_lots": len(named), "named_on_list": len(named & listed), "named_suspect": len(named & suspect),
        "named_off_list": len(off), "named_off_list_contaminated": len(off & truth_lots),
        "named_off_list_clean": len(off - truth_lots),
        "missed_named": len(missed & named), "missed_nowhere_named": len((missed - suspect) & named),
        "proposals_raw": (sum(1 for f in raw.get("findings") or [] if f.get("kind") == "proposal")
                          if raw is not None else None),
        "proposals_kept": sum(1 for f in findings if f.get("kind") == "proposal"),
        "named": " ".join(sorted(named)), "missed": " ".join(sorted(missed)),
        "titles_kept": " | ".join(f.get("title") or "" for f in findings),
    }


def first_rank(items, machine, words=None):
    for rank, text in enumerate(items, 1):
        if names(machine, text) and (words is None or words.search(text)):
            return rank
    return None


def score_root_cause(record, truth):
    cause = truth["cause"]
    machine = cause["machine"]
    findings = record["agent_run"].get("findings") or []
    kept = [f for f in findings if CAUSE_TITLE.match(f.get("title") or "")]
    raw = raw_answer(record)
    raw_texts = [" ".join([h.get("hypothesis") or "", h.get("text") or ""]) for h in (raw or {}).get("hypotheses") or []]
    kept_texts = [" ".join([f.get("title") or "", f.get("text") or ""]) for f in kept]
    kept_all = "\n".join(kept_texts + [e.get("record") or "" for f in kept for e in f.get("evidence") or []])
    survived = [c["clean_id"] for c in cause.get("cleans_survived") or [] if c.get("clean_type") == "deep"
                and truth.get("alarm_at") and c["t_end"] and c["t_end"] < truth["alarm_at"]]
    kind, on_machine = alarm_kind(truth)
    return {
        "alarm_kind": kind, "cause_machine": machine, "cause_start_event": cause.get("start_event"),
        "trigger_on_cause_machine": on_machine,
        "machine_rank_raw": first_rank(raw_texts, machine) if raw is not None else None,
        "machine_rank_kept": first_rank(kept_texts, machine),
        "harbourage_rank_raw": first_rank(raw_texts, machine, CAUSE_WORDS) if raw is not None else None,
        "harbourage_rank_kept": first_rank(kept_texts, machine, CAUSE_WORDS),
        "top_kept_cause_words": bool(kept_texts) and CAUSE_WORDS.search(kept_texts[0]) is not None,
        "start_record_named": (names(cause.get("start_record"), kept_all)
                               if cause.get("start_event") == "after a short clean" else None),
        "survived_deep_clean_named": any(names(c, kept_all) for c in survived) if survived else None,
        "titles_kept": " | ".join(f.get("title") or "" for f in kept),
    }


def score(record, alarm, truth, seed, attempt, exit_code=None):
    """One result row for one saved record."""
    agent = record["agent_run"].get("agent")
    out = {"seed": seed, "agent": agent, "attempt": attempt, "exit_code": exit_code}
    out.update(run_numbers(record, truth.get("marker")))
    if agent == LOT_SCOPING:
        out.update(score_lot_scoping(record, alarm, truth))
    elif agent == ROOT_CAUSE:
        out.update(score_root_cause(record, truth))
    return out


def no_record_row(seed, agent, attempt, exit_code, failure):
    """A run that saved no record (the Supervisor stopped before the model, or the process died)."""
    out = dict.fromkeys(RUN_FIELDS)
    out.update(seed=seed, agent=agent, attempt=attempt, exit_code=exit_code, status="no record", failure=failure)
    return out
