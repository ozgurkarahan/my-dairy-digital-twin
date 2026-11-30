"""The Incident Supervisor's view of one case, built from the run's ledger (docs/plan-incident-supervisor.md,
task 2M).

The server reads the rows (decisions, agent runs, the pin) at a clock; this module turns them into the
`state` dict that twin_playbook documents at its top, and the definition into what the page reads. Pure given
the rows: no database, no clock, no file. Standard library and twin_playbook only.

- START_ACTION, START_REASON         the proposal "Start the investigation" (its action word and its fixed
                                     reason sentence; a reason on a proposal is never written by an agent).
- NO_PIN_NOTE, PIN_CHANGED_NOTE,     the fixed sentences of the read `procedure` for a case: no pinned
  STATE_FAULT_NOTE                   procedure; a procedure changed since the case opened; records that do
                                     not give a state.
- add_basis(procedure, steps, next, state)  what each step's and planned action's state rests on (BASES).
- asked_by_log(runs, log)            which run each step row of the Supervisor's log started (M1).
- definition_view(procedure)         the definition as the read `procedure` gives it.
- build_state(procedure, case, ...)  the playbook's state for one case.
- order_numbers(decisions, runs)     the growing write order of the rows, old rows (no number) first.
"""
import re

try:
    from . import twin_playbook as playbook
except ImportError:
    import twin_playbook as playbook

START_ACTION = "start-investigation"
APPROVE_ACTION = "approve_action"           # wave 5B: one approval per kind of action (AP-01 §4)
START_REASON = ("Start the investigation (RP-01 §4.3): the case is open; nothing of the investigation is due "
                "until a person confirms its start.")
NO_PIN_NOTE = ("No procedure was pinned when this case opened: it opened before the recall procedure was in "
               "force in this twin, or while the procedure could not be read. Its steps are not shown.")
PIN_CHANGED_NOTE = ("The procedure has changed since this case opened; its steps are shown with the procedure in "
                    "use now.")
STATE_FAULT_NOTE = "The steps of this case cannot be worked out from its records."
SIGN_SCOPE = "sign_scope"
# What the state of a step or of a planned action rests on (review 2Q, M1). Wave 5 must not let a person approve
# drafts whose kind rests on "title" alone.
#   decision  a person's recorded decision (confirm_match, the start, a signature)
#   agent     a recorded run of an agent whose purpose is fixed by the agent's name (lot-scoping, root-cause)
#   title     a recorded run of a draft agent made by hand, whose purpose and signature come from its drafts'
#             fixed title words (or, with no draft, from when it was recorded): words a run's poster can write
#   log       the Supervisor's own log (task 3C): a draft agent's run whose purpose and signature are what the
#             chain's step row asked for, or only log rows (a step started, failed or stopped, no run recorded)
#   records   the run's records (whether a lot has left the dairy)
#   none      nothing recorded yet: the state is "later", "next" or waits for a first decision
BASES = ("decision", "agent", "title", "log", "records", "none")
_CONDITION_BASIS = {"opened_by_report": "decision", "no_lot_left_dairy": "records",
                    "signed_before_first_notice": "decision"}
# The words the draft agents write in a draft's title after a signature (NT-01 §4.1, §5.1, §7.1).
_SIGNED_AT = re.compile(r"signed at ([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}) on the list calculated at "
                        r"([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2})")
_TABLE_RANK = {"decision": 0, "agent_run": 1}


def _cite(value):
    return {"doc": value["doc"], "section": value["section"]}


def _approval(value):
    if value is None:
        return None
    return {"action": value["action"], "roles": list(value["roles"]), **_cite(value["cite"])}


def _step(step):
    row = {"id": step["id"], "mark": step["mark"], "who": step["who"], "title": step["title"],
           "kind": step["kind"], **_cite(step["cite"]), "also": [_cite(c) for c in step["also"]],
           "agent": step.get("agent"), "approval": _approval(step.get("approval"))}
    return row


def definition_view(procedure):
    """The definition as the page needs it: the procedure, its documents with version and hash (what a case
    opened now pins), the steps in the file's order (the investigation's steps under the step of kind
    "investigation"), the actions per signed step, the limits."""
    loaded = procedure["_loaded"]
    steps = []
    for step in procedure["steps"]:
        row = _step(step)
        if step["kind"] == "investigation":
            row["investigation"] = [_step(sub) for sub in procedure["investigation"]]
        steps.append(row)
    kinds = procedure["actions"]["kinds"]
    return {
        "procedure": procedure["procedure"], "title": procedure["title"], "file": loaded["file"],
        "definition_hash": loaded["definition_hash"],
        "documents": [dict(d) for d in loaded["documents"]],
        "steps": steps,
        "actions": {
            **_cite(procedure["actions"]["cite"]),
            "kinds": [{"kind": kind, "title": kinds[kind]["title"], "drafted_by": kinds[kind]["drafted_by"],
                       "wording": _cite(kinds[kind]["wording"]), "approval": _approval(kinds[kind]["approval"])}
                      for kind in kinds],
            "after_signature": {step: list(names)
                                for step, names in procedure["actions"]["after_signature"].items()},
        },
        "limits": {"steps_per_chain": procedure["limits"]["steps_per_chain"],
                   "chains_per_run": procedure["limits"]["chains_per_run"], **_cite(procedure["limits"]["cite"])},
    }


def order_numbers(decisions, runs):
    """{("decision", request_id) | ("agent_run", agent_run_id): order}.

    decisions and runs are ALL rows of the ledger (not only those visible at a clock), each a dict with
    the row's write_order (None for a row written before write_order existed), its time and its rowid.
    Old rows come first, by time, then decisions before agent runs, then rowid; numbered rows follow by
    write_order. Every new row gets a number larger than all before it, so the order of a row never
    changes when later rows are written: the as-of rule holds."""
    rows = [("decision", d["request_id"], d["write_order"], d["at"], d["rowid"]) for d in decisions]
    rows += [("agent_run", r["agent_run_id"], r["write_order"], r["at"], r["rowid"]) for r in runs]
    old = sorted((r for r in rows if r[2] is None), key=lambda r: (r[3], _TABLE_RANK[r[0]], r[4]))
    new = sorted((r for r in rows if r[2] is not None), key=lambda r: r[2])
    return {(r[0], r[1]): i for i, r in enumerate(old + new)}


def _drafting(procedure):
    return {row["drafted_by"] for row in procedure["actions"]["kinds"].values()}


def _investigating(procedure):
    """Agents of the investigation that do not draft the first notice."""
    first = procedure["actions"]["kinds"]["first_notice"]["drafted_by"]
    return {s["agent"] for s in procedure["investigation"] if s["agent"] != first}


def _signature_of(titles, signatures, order):
    """The signature a draft was written for: the one its title names (signed at, list calculated at), the
    latest written before the run if two match; else the latest signature written before the run."""
    before = [s for s in signatures if s["order"] < order]
    for title in titles:
        named = _SIGNED_AT.search(title or "")
        if named:
            match = [s for s in before if (s["at"], s["scope_version"]) == named.groups()]
            if match:
                return max(match, key=lambda s: s["order"])["id"]
    return max(before, key=lambda s: s["order"])["id"] if before else None


def asked_by_log(runs, log, ties):
    """{agent run id: the step_started row of the Supervisor's log that asked for it} (task 3C, review 2Q M1,
    review 3F F1).

    runs: [{id, agent, ...}] of one case; log: that case's log rows (event, step, agent, order); ties: {agent run
    id: order of a step_started row}, the ledger's tie the server wrote when the run came back with the running
    step's secret (twin_jobs.STEP_TOKEN_ENV). Only a tied run is the run a step asked for; a run posted by anyone
    else, also inside a step's time, is a run made by hand."""
    started = {row["order"]: row for row in log if row["event"] == "step_started"}
    asked = {}
    for run in runs:
        row = started.get((ties or {}).get(run["id"]))
        if row is not None and row["agent"] == run["agent"]:
            asked[run["id"]] = row
    return asked


def _run(procedure, run, signatures, order, asked=None):
    drafts, titles = {}, []
    for finding in run["findings"]:
        titles.append(finding["title"])
        kind = playbook.draft_kind(procedure, finding["title"])
        if kind:
            drafts.setdefault(kind, []).append(finding["finding_id"])
    agent = run["agent"]
    if asked is not None and asked.get("purpose") in playbook.PURPOSES:
        # What the Supervisor asked when the step started, not what a draft's title says (M1).
        purpose, signature = asked["purpose"], asked.get("signature")
    elif agent in _investigating(procedure):
        purpose, signature = "investigation", None
    elif "first_notice" in drafts:
        purpose, signature = "first_notice", None
    elif drafts or agent != procedure["actions"]["kinds"]["first_notice"]["drafted_by"]:
        purpose = "after_signature"
        signature = _signature_of(titles, signatures, order)
    else:
        # A run of the first notice's agent with no draft: started by hand, no log row (wave 3 adds them).
        # After a signature written before it, it drafted for that signature; else it was the first notice.
        signature = _signature_of([], signatures, order)
        purpose = "after_signature" if signature else "first_notice"
    return {"id": run["agent_run_id"], "agent": agent, "status": run["status"], "at": run["recorded_at"],
            "order": order, "purpose": purpose, "signature": signature, "drafts": drafts}


_BASIS_RANK = ("title", "log", "agent")      # several runs behind one row: the weakest basis is the row's


def _step_purpose(procedure, step_id):
    """The purpose a step asks for, as twin_playbook reckons it."""
    if step_id == next(s["id"] for s in procedure["steps"] if s["kind"] == "plan_actions"):
        return "after_signature"
    if any(s["id"] == step_id and s["produces"] == "first_notice" for s in procedure["investigation"]):
        return "first_notice"
    return "investigation"


def _key_basis(procedure, state, asked, key):
    """What the outcome of one (step, agent, signature) rests on: "agent" (a recorded run of an agent whose
    purpose its name fixes), "log" (a draft agent's run whose purpose and signature the Supervisor's log says it
    asked for, or only rows of that log: a step started, failed, stopped, with no run recorded), "title" (a draft
    agent's run made by hand: its purpose from its drafts' titles); None when nothing is recorded."""
    step_id, agent, signature = key
    purpose = _step_purpose(procedure, step_id)
    runs = sorted((r for r in state["runs"] if r["agent"] == agent and r["purpose"] == purpose
                   and r["signature"] == signature), key=lambda r: r["order"])
    if runs:
        run = ([r for r in runs if r["status"] == "completed"] or runs)[-1]   # the run the state rests on
        if agent in _investigating(procedure):
            return "agent"
        return "log" if run["id"] in asked else "title"
    if any(row["event"] in playbook.STEP_EVENTS and (row["step"], row["agent"], row["signature"]) == key
           for row in state["log"]):
        return "log"
    return None


def _keys_basis(procedure, state, asked, keys, fallback):
    found = [b for b in (_key_basis(procedure, state, asked, key) for key in keys) if b]
    return next((b for b in _BASIS_RANK if b in found), fallback)


def add_basis(procedure, steps, result, state=None, ties=None):
    """Give each row of twin_playbook.steps() and each planned action of next_step() a field `basis` (BASES):
    what its state rests on. Changes the rows in place; returns nothing.

    With the state (task 3C, review 2Q M1), a row of an agent's step or of drafts rests on "log" when the
    Supervisor's log is what tells its purpose (the chain started the run) or is all there is (a step row with no
    run recorded); "title" only for a draft agent's run made by hand. Without the state (wave 2), a draft
    agent's row rests on "title"."""
    kinds = {s["id"]: s for s in list(procedure["steps"]) + list(procedure["investigation"])}
    skipped = {row["step"]: row["condition"] for row in result["skipped"]}
    first = procedure["actions"]["kinds"]["first_notice"]["drafted_by"]
    fn = next((s for s in procedure["investigation"] if s["produces"] == "first_notice"), None)
    plan = next(s for s in procedure["steps"] if s["kind"] == "plan_actions")
    if state is not None:
        asked = asked_by_log(state["runs"], state["log"], ties)
        sig = next((s for s in state["signatures"] if s["in_force"]), None)
        signed_keys = ([] if sig is None else
                       [(plan["id"], agent, sig["id"]) for agent in dict.fromkeys(
                           procedure["actions"]["kinds"][kind]["drafted_by"]
                           for kind in procedure["actions"]["after_signature"][sig["step"]])])

    def of(keys, fallback):
        return fallback if state is None else _keys_basis(procedure, state, asked, keys, fallback)

    for row in steps:
        step, row_state = kinds[row["id"]], row["state"]
        if row_state == "skipped":
            basis = _CONDITION_BASIS.get(skipped.get(row["id"]), "none")
        elif row_state in ("later", "next") or step["kind"] == "close":
            basis = "none"
        elif step["kind"] in ("mail_check", "confirm_match", "propose_start", "sign_scope"):
            basis = "decision" if row_state == "done" else "none"
        elif step["kind"] == "agent_run":
            basis = of([(step["id"], step["agent"], None)], "title" if step["agent"] == first else "agent")
        elif step["kind"] == "approve_action" and step["covers"] == "first_notice":
            basis = of([(fn["id"], fn["agent"], None)] if fn else [], "title")
        else:                                   # approve_action (signed), plan_actions: drafts and their kinds
            basis = of(signed_keys if state is not None else [], "title")
        row["basis"] = basis
    for row in result["planned"]:
        if row["state"] == "no_longer_in_force":
            row["basis"] = "decision"
        elif row["drafts"] or row["state"] != "being_drafted":
            key = ((fn["id"], fn["agent"], None) if row["kind"] == "first_notice" and fn else
                   (plan["id"], row["drafted_by"], row["signature"]))
            row["basis"] = of([key], "title")
        else:
            row["basis"] = "none"


def build_state(procedure, case, decisions, runs, orders, opened_by, left_dairy, chains_in_run=0, log=None,
                ties=None):
    """The playbook's state of one case at one clock.

    case       {case_id, opened_at}
    decisions  the rows of the read `decisions` at the clock (in_force as that read gives it)
    runs       the agent runs recorded at the clock: {agent_run_id, agent, case_id, status, recorded_at,
               findings: [{finding_id, title}]}
    orders     order_numbers() of the whole ledger
    opened_by  "mail" or "report"; left_dairy: bool
    log        this case's Supervisor's log rows visible at the clock (wave 3), each with its `order` in the
               same numbering and the `purpose` its step row asked for; None or [] for no log. A run tied to
               a step row (ties: {agent run id: that row's order}, see asked_by_log) takes its purpose and
               signature from that row; the state's log rows leave `purpose` out (not a key of the state).
    Wave 5B: the approvals are the case's decisions approve_action (kind, signature, drafts as the decisions read
    gives them).
    """
    cid = case["case_id"]
    mine = [d for d in decisions if d["target"] == cid]
    starts = sorted((d for d in mine if d["action"] == START_ACTION),
                    key=lambda d: orders[("decision", d["request_id"])])
    start = ({"at": starts[0]["decided_at"], "order": orders[("decision", starts[0]["request_id"])]}
             if starts else None)
    signed = [{"id": d["request_id"], "step": d["step"], "at": d["decided_at"], "in_force": bool(d["in_force"]),
               "order": orders[("decision", d["request_id"])], "scope_version": d["scope_version"]}
              for d in mine if d["action"] == SIGN_SCOPE]
    agents = _investigating(procedure) | _drafting(procedure)
    mine_runs = [r for r in runs if r["case_id"] == cid and r["agent"] in agents]
    log = list(log or [])
    asked = asked_by_log([{"id": r["agent_run_id"], "agent": r["agent"]} for r in mine_runs], log, ties)
    state_runs = [_run(procedure, r, signed, orders[("agent_run", r["agent_run_id"])], asked.get(r["agent_run_id"]))
                  for r in mine_runs]
    return {
        "case": {"case_id": cid, "opened_at": case["opened_at"], "opened_by": opened_by,
                 "left_dairy": bool(left_dairy)},
        "start": start,
        "signatures": [{k: v for k, v in s.items() if k != "scope_version"} for s in signed],
        "approvals": [{"kind": d["kind"], "signature": d["signature"], "at": d["decided_at"], "name": d["name"],
                       "role": d["role"], "drafts": list(d["drafts"]),
                       "order": orders[("decision", d["request_id"])]}
                      for d in mine if d["action"] == APPROVE_ACTION],
        "runs": state_runs,
        "log": [{k: v for k, v in row.items() if k != "purpose"} for row in log],
        "chains_in_run": chains_in_run,
    }
