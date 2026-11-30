"""The numbers of one mock recall: the twin's list against the truth. Standard library only.

The list ready to sign is what the rule put in the groups ``affected`` and ``uncertain`` (the lots a
person would recall or hold as possibly affected). ``suspect`` lots (the unconfirmed source of a pack
alarm) are counted apart: they are not on the list, and the numbers say how many truly contaminated
lots sit there.

    lots missed               contaminated lots not in affected or uncertain
    recalled for nothing      lots in affected or uncertain that were not contaminated
    share recalled for nothing   the same, as a share of the list (None for an empty list)

The story stops at the alarm (the first positive's e-mail): the truth holds only lots started before
it. A list read later also holds lots the plant went on making, because in a mock recall nobody stops
the line. Those lots are not judged: with ``runs`` and ``alarm_at`` a lot started at or after the
alarm is left out of the list, of the suspects and of what a later positive is said to have added,
and is counted in ``listed_started_after_the_alarm``.

"Recalled for nothing" is split with ``exposed`` (the lots that ran on the machine while the cause
was there): an exposed lot the model's dice left clean is not the same thing as a lot the cause
could never have reached.
"""

# The rule's own sentence for a lot (the start of its ``why``), and the short name used in the reports.
RULE_REASONS = (
    ("Positive finished-pack report names this lot", "named by the positive pack report"),
    ("Ran on ", "ran on the alarm machine after its last verified deep clean"),
    ("Offcut record names affected lots", "grated from the offcuts of a listed lot (offcut sheet)"),
    ("Grated on ", "grated while the rule holds the grater contaminated (no verified grater clean since)"),
    ("Offcut record missing", "grated with no offcut sheet, inside the feeding window (uncertain)"),
    ("The positive grated pack", "made on a feeding line of a positive grated pack with no offcut sheet (uncertain)"),
)
FOR_NOTHING_KINDS = (
    "same_machine_before_the_cause",             # the window reaches back before the cause started
    "same_machine_exposed_left_clean_by_the_dice",   # ran while the cause was there; intermittent contact
    "same_machine_after_the_cause_was_removed",
    "other_machine_before_the_cause",            # in practice the grater's lots, listed through offcuts
    "other_machine_since_the_cause",
)


def rule_reason(why):
    for start, label in RULE_REASONS:
        if (why or "").startswith(start):
            return label
    return "other: %s" % why


def by_rule_reason(listed, scopes, truth_lots):
    """The lots of one list by the rule's own reason for listing them, and how many of each were truly
    contaminated: {reason: {"lots": n, "contaminated": k}}. A lot listed by several cases takes the
    first reason in the order of RULE_REASONS."""
    order = [label for _, label in RULE_REASONS]
    truth, out = set(truth_lots), {}
    for lot in listed:
        found = {rule_reason(s["groups"][lot][1]) for s in scopes
                 if lot in s["groups"] and s["groups"][lot][0] in ("affected", "uncertain")}
        reason = min(found, key=lambda r: (order.index(r) if r in order else len(order), r)) if found else "not said"
        entry = out.setdefault(reason, {"lots": 0, "contaminated": 0})
        entry["lots"] += 1
        entry["contaminated"] += lot in truth
    return dict(sorted(out.items()))


def _kind(lot, runs, cause, exposed):
    if lot in exposed:
        return FOR_NOTHING_KINDS[1]
    run = runs.get(lot)
    if run is None:
        return "unknown_lot"
    before = run["t_start"] < cause["start"]
    if run["machine"] == cause["machine"]:
        return FOR_NOTHING_KINDS[0] if before else FOR_NOTHING_KINDS[2]
    return FOR_NOTHING_KINDS[3] if before else FOR_NOTHING_KINDS[4]


def numbers(truth_lots, affected, uncertain, suspect=(), runs=None, alarm_at=None, cause=None, exposed=()):
    """The numbers of one list. ``runs``: lot -> {machine, t_start, t_end} from the history's pack runs;
    with ``alarm_at`` only lots started before the alarm are judged. ``cause`` and ``exposed`` (from the
    truth) split the lots recalled for nothing."""
    truth, exposed = set(truth_lots), set(exposed)

    def judged(lot):
        return runs is None or alarm_at is None or (lot in runs and runs[lot]["t_start"] < alarm_at)

    everything = set(affected) | set(uncertain)
    listed = {i for i in everything if judged(i)}
    suspect = {i for i in suspect if judged(i)}
    missed = truth - listed
    for_nothing = listed - truth
    out = {
        "truth_lots": len(truth),
        "list_lots": len(listed),
        "affected": len({i for i in affected if judged(i)}),
        "uncertain": len({i for i in uncertain if judged(i)} - set(affected)),
        "suspect": len(suspect - listed),
        "listed_started_after_the_alarm": len(everything - listed),
        "lots_missed": len(missed),
        "lots_missed_held_as_suspect": len(missed & suspect),
        "lots_missed_nowhere": len(missed - suspect),
        "recalled_for_nothing": len(for_nothing),
        "recalled_for_nothing_exposed": len(for_nothing & exposed),
        "recalled_for_nothing_never_exposed": len(for_nothing - exposed),
        "share_recalled_for_nothing": round(len(for_nothing) / len(listed), 4) if listed else None,
        "share_never_exposed": round(len(for_nothing - exposed) / len(listed), 4) if listed else None,
        # Lots that ran while the cause was there (before the alarm) and are not on the list: contaminated
        # ones are missed; the others were left clean by the model's dice, a miss that did not happen.
        "exposed_not_listed": len({i for i in exposed if judged(i)} - listed),
        "missed": sorted(missed),
        "judged": sorted(listed),
    }
    if runs is not None and cause is not None:
        kinds = dict.fromkeys(FOR_NOTHING_KINDS, 0)
        for lot in for_nothing:
            kind = _kind(lot, runs, cause, exposed)
            kinds[kind] = kinds.get(kind, 0) + 1
        out["for_nothing_kinds"] = kinds
    return out


def compare(truth_lots, lists, runs=None, alarm_at=None, cause=None, exposed=()):
    """``lists``: the list after each positive e-mail, in order, each a dict with ``affected``,
    ``uncertain`` and ``suspect`` (lot IDs) and, when played, ``at`` (the e-mail's clock).

    ``first`` is the list ready to sign: the one after the last e-mail that carries the clock of the
    first (two reports of the same minute are one alarm; the e-mails before it are counted in
    ``same_minute_positives``). ``final`` is the list after the last e-mail. For each later positive:
    whether it widened the list (new judged lots in affected or uncertain) and by how many lots."""
    if not lists:
        return {"first": None, "final": None, "head": None, "same_minute_positives": 0, "later_positives": 0,
                "later_positives_widened": 0, "later_positives_added_lots": 0, "steps": []}
    alarm = lists[0].get("at")
    head = max(n for n, item in enumerate(lists) if n == 0 or (alarm is not None and item.get("at") == alarm))
    steps, before = [], None
    for item in lists:
        step = numbers(truth_lots, item["affected"], item["uncertain"], item.get("suspect", ()),
                       runs, alarm_at, cause, exposed)
        listed = set(step["judged"])
        new = set() if before is None else listed - before
        step["added"] = None if before is None else len(new)
        step["added_lots"] = sorted(new)
        step["widened"] = None if before is None else bool(new)
        step["added_were_contaminated"] = len(new & set(truth_lots))
        steps.append(step)
        before = listed if before is None else before | listed
    later = steps[head + 1:]
    return {"first": steps[head], "final": steps[-1], "head": head, "same_minute_positives": head,
            "later_positives": len(later), "later_positives_widened": sum(1 for s in later if s["widened"]),
            "later_positives_added_lots": sum(s["added"] for s in later), "steps": steps}


def explain(lot, entry, cause, scopes, missed=()):
    """Why the rule did not list one contaminated lot: read from the rule's own stored scope.

    ``entry`` is the truth's record of the lot (route, start), ``cause`` the truth's cause, ``scopes``
    what each open case holds (phase, machine windows, the rule's group and sentence for the lot).
    The reason is one of: held_as_suspect, before_the_window_start, other_machine, offcut_route,
    offcut_route_source_missed, no_case, other. The rule's own sentence is always kept beside it."""
    seen = [{"case": s["case"], "phase": s.get("phase"),
             "group": (s["groups"].get(lot) or ["not a run the rule sees", ""])[0],
             "why": (s["groups"].get(lot) or ["", ""])[1]} for s in scopes]
    out = {"lot_id": lot, "route": entry["route"], "t_start": entry["t_start"], "rule": seen}
    windows = [w for s in scopes for w in s["windows"]]
    said = "; ".join(sorted({"%s: %s" % (x["group"], x["why"]) for x in seen}))
    if not scopes:
        code, text = "no_case", "the e-mail opened no case: there is no list"
    elif any(x["group"] == "suspect" for x in seen):
        code = "held_as_suspect"
        text = ("held as suspect, not on the list: the alarm is a finished pack and no follow-up swab has "
                "confirmed a machine, so the rule lists the named lot only and holds the lots tied to it")
    elif entry["route"].startswith("offcuts of "):
        source = entry["route"][len("offcuts of "):]
        if source in missed:
            code, text = "offcut_route_source_missed", "grated from the offcuts of %s, itself missed" % source
        else:
            code = "offcut_route"
            text = "grated from the offcuts of %s, which is listed; the rule says: %s" % (source, said)
    else:
        on = [w for w in windows if w["machine"] == cause["machine"]]
        early = [w for w in on if w["from"] and entry["t_start"] <= w["from"]]
        if not on:
            code = "other_machine"
            where = ", ".join(sorted({w["machine"] for w in windows})) or "no machine"
            if any(s.get("phase") == "pack_first" for s in scopes):
                text = ("ran on %s, the machine of the cause; the alarm is a finished pack made on %s, so the "
                        "rule's window is on %s and it holds as suspect only the lots tied to that pack (the same "
                        "machine, the lots its offcut sheet names); of this lot it says: %s" % (
                            cause["machine"], where, where, said))
            else:
                text = "the rule's window is on %s; the cause was on %s; the rule says: %s" % (
                    where, cause["machine"], said)
        elif len(early) == len(on):
            w = min(early, key=lambda x: x["from"])
            survived = w["clean_id"] in {c["clean_id"] for c in cause["cleans_survived"]}
            code = "before_the_window_start"
            text = ("started %s, before the rule's window: the window starts at the clean %s (ended %s), which "
                    "the records show as verified; the cause was there from %s%s" % (
                        entry["t_start"], w["clean_id"], w["from"], cause["start"],
                        " and survived that clean" if survived else ""))
        else:
            code, text = "other", "inside the machine window and not listed; the rule says: %s" % said
    out.update(reason=code, reason_text=text)
    return out
