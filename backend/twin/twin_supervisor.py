"""twin_supervisor (moved from twin_server.py, #142 step 9f)."""
from contextlib import closing
from datetime import datetime
import json
import re
import sqlite3
try:
    from . import twin_jobs as jobs
except ImportError:
    import twin_jobs as jobs
try:
    from . import twin_playbook as playbook
except ImportError:
    import twin_playbook as playbook
try:
    from . import twin_incident as incident
except ImportError:
    import twin_incident as incident
try:
    from .twin_state import APIError, LOG, _connect, _has_table, _insert, _next_order, _run_cursor, _run_paths, _serial, _time
except ImportError:
    from twin_state import APIError, LOG, _connect, _has_table, _insert, _next_order, _run_cursor, _run_paths, _serial, _time
try:
    from .twin_reads import _notice_authorizer
except ImportError:
    from twin_reads import _notice_authorizer
try:
    from .twin_procedure_reads import PLAYBOOK_UNREADABLE, _playbook
except ImportError:
    from twin_procedure_reads import PLAYBOOK_UNREADABLE, _playbook
try:
    from .twin_ledger import SIGN_SCOPE, _agent_number, _inbox, _ledger_actions
except ImportError:
    from twin_ledger import SIGN_SCOPE, _agent_number, _inbox, _ledger_actions


# Wave 5A: the case's stage, a row of the Supervisor's log (RP-01 §4.7, §6), written by the server only.
STAGE_SIGNED = "Stage: the scope is signed for a %s; the rule plans the actions of this step (RP-01 §4.7)."
STAGE_WITHDRAWN = "Stage: the signature is no longer in force (%s); its planned actions are withdrawn."


def _start_agent_job(params, port):
    """POST agent-jobs: check the request against the run under WORK, then launch one agent run
    (twin_jobs.start returns at once; nothing here waits for the child)."""
    try:
        name, as_of, agent, case_id, question = jobs.check_body(params)
        at = _time(as_of)
        _, ledger = _run_paths(name)
        cursor = _run_cursor(ledger)
        if at != cursor:
            raise APIError(409, "Start an agent at the run's current clock (" + cursor + "). Refresh first.")
        if agent == jobs.MAIL_AGENT:
            # Task 4A: the check of the laboratory mail has no case. The e-mails still waiting for a proposal
            # at the run's clock (state "waiting" only: a proposal, a "no match", a person's decision or
            # "unreadable" takes an e-mail out for good). Review 4D, F1: ordered by failed readings, then
            # received_at, then message_id, so an e-mail never tried goes before one that failed.
            _close_interrupted(name)
            path, _ = _run_paths(name)
            waiting = [m["message_id"] for m in sorted(
                (m for m in _inbox(path, ledger, cursor) if m["state"] == "waiting"),
                key=lambda m: (m["failed_attempts"], m["received_at"], m["message_id"]))]
            if not waiting:
                raise APIError(409, jobs.MAIL_NONE)
            return {"job": jobs.start_mail(name, waiting, port)}
        with closing(_connect(ledger)) as conn:
            case = conn.execute("SELECT opened_at FROM cases WHERE case_id=?", (case_id,)).fetchone()
        if not case:
            raise APIError(404, "No such case in this run.")
        if case[0] > at:
            raise APIError(409, "This case is not open at the run's clock.")
        _close_interrupted(name)                    # task 3C: a chain cut by a server stop is closed first
        return {"job": jobs.start(name, agent, case_id, question, port)}
    except jobs.JobError as exc:
        raise APIError(exc.status, str(exc)) from None


def _order_rows(conn, table, key, time):
    """Every row of decisions or agent_runs (all clocks) with its write order, time and rowid."""
    if not _has_table(conn, table):
        return []
    order = ("write_order" if "write_order" in {r[1] for r in conn.execute("PRAGMA table_info(%s)" % table)}
             else "NULL AS write_order")
    return [{key: r[0], "write_order": r[1], "at": r[2], "rowid": r[3]} for r in conn.execute(
        "SELECT %s,%s,%s,rowid FROM %s" % (key, order, time, table))]


_state_faults_logged = set()          # (case, fault) pairs already in the log: each is logged once


def _left_dairy(path, at, lots):
    """True when a despatch line of one of the lots, with packs, is recorded at or before the clock: the same
    answer as the notice's totals "packs at customers + packs on our trucks > 0" (every despatch line is either
    arrived or on the road there), read with one query instead of the whole notice (review 2Q L1)."""
    if not lots:
        return False
    with closing(_connect(path)) as conn:
        conn.execute("PRAGMA query_only=ON")
        conn.set_authorizer(_notice_authorizer)
        have = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"erp_delivery_lines", "erp_deliveries"} <= have:
            return False
        for i in range(0, len(lots), 500):
            part = lots[i:i + 500]
            if conn.execute("SELECT 1 FROM erp_delivery_lines l JOIN erp_deliveries d ON d.delivery_id=l.delivery_id "
                            "WHERE l.t_recorded<=? AND coalesce(l.packs,0)>0 AND l.lot_id IN (%s) LIMIT 1"
                            % ",".join("?" for _ in part), (at, *part)).fetchone():
                return True
    return False


def _case_lots(conn, case_id, at):
    """The lot ids of the case's list (affected, uncertain, suspect) in its snapshot at the clock, read by SQLite
    from the stored JSON (the snapshot also holds the whole trace: parsing it in Python cost most of the read)."""
    row = conn.execute(
        "SELECT json_extract(payload,'$.scope.affected'),json_extract(payload,'$.scope.uncertain'),"
        "json_extract(payload,'$.scope.suspect') FROM snapshots WHERE case_id=? AND as_of<=? "
        "ORDER BY as_of DESC LIMIT 1", (case_id, at)).fetchone() if _has_table(conn, "snapshots") else None
    return sorted({lot for part in (row or ()) if part for lot in json.loads(part)})


def _state_fault(case_id, fault):
    key = (case_id, "%s: %s" % (type(fault).__name__, fault))
    if key not in _state_faults_logged:
        _state_faults_logged.add(key)
        LOG.error("The Supervisor's state of %s cannot be worked out from its records: %s", case_id, key[1])


def _supervisor_cases(conn, path, procedure, at, only=None, keep_state=False):
    """Every case open at the clock (or only the case `only`), with its pin and, when pinned, the playbook's steps
    and next step. A fault in the records of one case gives that case steps and next null and a fixed note; the
    others stay whole (L2). keep_state (for supervisor_state only, never a read) adds the playbook's state dict.
    Task 3A: the state holds the case's Supervisor's log rows visible at the clock, and chains_in_run counts the
    chains started in the whole run at the clock."""
    cases = [c for c in conn.execute("SELECT case_id,sample_id,opened_at FROM cases WHERE opened_at<=? "
                                     "ORDER BY case_id", (at,)).fetchall()
             if only is None or c["case_id"] == only]
    if not cases:
        return []
    shared, ties = None, {}
    try:
        decisions = _ledger_actions(conn, at, "decisions")
        # The log rows join the agent runs in order_numbers under a key no agent run id can have (a space):
        # every log row has a write order, so they sit in the one count with decisions and agent runs.
        orders = incident.order_numbers(_order_rows(conn, "decisions", "request_id", "decided_at"),
                                        _order_rows(conn, "agent_runs", "agent_run_id", "recorded_at")
                                        + _log_order_rows(conn))
        runs = []
        if _has_table(conn, "agent_runs"):
            for r in conn.execute("SELECT agent_run_id,agent,case_id,status,recorded_at FROM agent_runs "
                                  "WHERE recorded_at<=? ORDER BY recorded_at,rowid", (at,)):
                runs.append({**dict(r), "findings": [dict(f) for f in conn.execute(
                    "SELECT finding_id,title FROM agent_findings WHERE agent_run_id=? ORDER BY finding_id",
                    (r["agent_run_id"],))]})
        by_mail = set()
        if _has_table(conn, "decisions"):
            for r in conn.execute("SELECT request FROM decisions WHERE action='confirm_match' AND decided_at<=?",
                                  (at,)):
                by_mail.add(json.loads(r["request"]).get("sample"))
        log = _log_rows(conn, at)
        chains = sum(1 for row in log if row["event"] == "chain_started")
        # Review 3F, F1: the runs a chain step asked for, tied when they came back with the step's secret; the
        # tie names the step row's write order, given here in the numbering of `orders`.
        ties = ({r[0]: orders[("agent_run", LOG_ORDER_KEY % r[1])]
                 for r in conn.execute("SELECT agent_run_id,step_order FROM supervisor_ties")
                 if ("agent_run", LOG_ORDER_KEY % r[1]) in orders}
                if _has_table(conn, "supervisor_ties") else {})
        shared = (decisions, orders, runs, by_mail, log, chains)
    except (ValueError, TypeError, KeyError, AttributeError) as fault:
        _state_fault("(every case of the run)", fault)
    pins = ({r["case_id"]: r for r in conn.execute("SELECT * FROM procedure_pins WHERE pinned_at<=?", (at,))}
            if _has_table(conn, "procedure_pins") else {})
    in_use = playbook.pin(procedure)
    out = []
    for case in cases:
        case_id = case["case_id"]
        item = {"case_id": case_id, "opened_at": case["opened_at"],
                "opened_by": "mail" if shared and case["sample_id"] in shared[3] else "report",
                "left_dairy": _left_dairy(path, at, _case_lots(conn, case_id, at))}
        pin = pins.get(case_id)
        if pin is None:
            item.update(pin=None, steps=None, next=None, note=incident.NO_PIN_NOTE)
            out.append(item)
            continue
        try:
            pinned = json.loads(pin["pin"])
            if shared is None:
                raise ValueError("the run's decisions or agent runs could not be read")
            decisions, orders, runs, _, log, chains = shared
            # Task 3C (M1): the log rows go in with the purpose their step asked for; build_state gives a run the
            # chain started that purpose and signature, and keeps `purpose` out of the state's log rows.
            case_log = [{**{k: row[k] for k in ("event", "step", "agent", "purpose", "signature", "at", "state",
                                                 "seconds", "by", "version")},
                         "order": orders[("agent_run", LOG_ORDER_KEY % row["order"])]}
                        for row in log if row["case_id"] == case_id]
            state = incident.build_state(procedure, {"case_id": case_id, "opened_at": case["opened_at"]},
                                         decisions, runs, orders, item["opened_by"], item["left_dairy"], chains,
                                         log=case_log, ties=ties)
            steps, result = playbook.steps(procedure, state), playbook.next_step(procedure, state)
            incident.add_basis(procedure, steps, result, state, ties)
            item.update(pin={**pinned, "pinned_at": pin["pinned_at"]}, steps=steps, next=result,
                        note=None if pinned == in_use else incident.PIN_CHANGED_NOTE)
            if keep_state:
                item["state"] = state
        except (ValueError, TypeError, KeyError, AttributeError) as fault:   # StateError is a ValueError
            _state_fault(case_id, fault)
            item.update(pin=None, steps=None, next=None, note=incident.STATE_FAULT_NOTE)
            try:
                item["pin"] = {**json.loads(pin["pin"]), "pinned_at": pin["pinned_at"]}
            except ValueError:
                pass
        out.append(item)
    return out


def supervisor_procedure(params):
    """GET procedure: the definition; with run and as_of, also each case open at that clock (as-of rule)."""
    if set(params) - {"run", "as_of"}:
        raise APIError(400, "Unknown parameter.")
    if any(not v for v in params.values()):
        raise APIError(400, "Missing or empty parameter.")
    if ("run" in params) != ("as_of" in params):
        raise APIError(400, "procedure takes run and as_of together, or neither.")
    at = _time(params["as_of"]) if "as_of" in params else None
    procedure = _playbook()
    if procedure is None:
        raise APIError(503, PLAYBOOK_UNREADABLE)
    data = incident.definition_view(procedure)
    if at is None:
        return {"synthetic": True, "data": data}
    path, ledger = _run_paths(params["run"])
    cursor = _run_cursor(ledger, at)
    _close_interrupted(params["run"])               # task 3C: a chain cut by a server stop is closed first
    with closing(_connect(ledger)) as conn:
        data["cases"] = _supervisor_cases(conn, path, procedure, at)
    return {"synthetic": True, "run": params["run"], "cursor": cursor, "as_of": at, "data": data}


# The Incident Supervisor's log (wave 3, task 3A). One thin table of the run's ledger, written by this server only
# (supervisor_log_write, called by the chain of twin_jobs; no POST route writes it), read through GET
# /api/supervisor-log. Not in INPUTS nor AGENT_READS: it is not a tool of the agents' door, and the agents never read
# what the Supervisor asked of them. A ledger made before this table answers an empty log; the table is created by
# the first row written. A row carries the story time it was written at (the run's cursor: the clock waits during a
# chain), the real seconds the writer gives, who wrote it, and the version of the procedure followed.
# What each step asked for (review 2Q, finding M1): agent, purpose and signature on its step rows. Its number comes
# from the one write order of decisions and agent runs (_next_order).
SUPERVISOR_LOG_COLUMNS = ("order", "case_id", "event", "step", "agent", "purpose", "signature", "state", "at",
                          "seconds", "by", "version")
SUPERVISOR_LOG_LIMIT = 1000           # rows of one run's log (a chain writes about 15; at most 12 chains a run)
SUPERVISOR_LOG_FIELDS = {"run", "as_of"}, {"case"}
LOG_ORDER_KEY = "supervisor log %d"   # the key of a log row in incident.order_numbers (no agent run id has a space)
_STEP_EVENTS = playbook.STEP_EVENTS     # step_started, step_ended, step_failed, step_stopped (3C)


def _log_schema(conn, prefix=""):
    conn.execute("CREATE TABLE IF NOT EXISTS " + prefix + "supervisor_log (write_order INTEGER PRIMARY KEY,"
                 "case_id TEXT NOT NULL,"
                 "event TEXT NOT NULL,step TEXT,agent TEXT,purpose TEXT,signature TEXT,state TEXT,"
                 "at TEXT NOT NULL,seconds,written_by TEXT NOT NULL,version TEXT NOT NULL)")


def _log_row(r):
    """A stored row as the read gives it (columns write_order and written_by read as order and by)."""
    return {"order": r["write_order"], "by": r["written_by"],
            **{k: r[k] for k in SUPERVISOR_LOG_COLUMNS if k not in ("order", "by")}}


def _log_rows(conn, at, case_id=None):
    """The log rows written at or before the clock (all cases, or one), in the order they were written."""
    if not _has_table(conn, "supervisor_log"):
        return []
    query = "SELECT * FROM supervisor_log WHERE at<=?" + (" AND case_id=?" if case_id is not None else "")
    return [_log_row(r) for r in conn.execute(query + " ORDER BY write_order",
                                              (at,) if case_id is None else (at, case_id))]


def _log_order_rows(conn):
    """Every log row (all clocks) in the shape incident.order_numbers takes for an agent run."""
    if not _has_table(conn, "supervisor_log"):
        return []
    return [{"agent_run_id": LOG_ORDER_KEY % r[0], "write_order": r[0], "at": r[1], "rowid": r[2]}
            for r in conn.execute("SELECT write_order,at,rowid FROM supervisor_log")]


def supervisor_log(params):
    """GET supervisor-log: run and as_of, optional case. The rows written at or before as_of, oldest first."""
    required, optional = SUPERVISOR_LOG_FIELDS
    if set(params) - required - optional:
        raise APIError(400, "Unknown parameter.")
    if required - set(params) or any(not v for v in params.values()):
        raise APIError(400, "supervisor-log requires run and as_of; case is optional.")
    at = _time(params["as_of"])
    case_id = params.get("case")
    if case_id is not None and not re.fullmatch(jobs.CASE_ID, case_id):
        raise APIError(400, "case must be a case id such as CASE/S-26-1159.")
    path, ledger = _run_paths(params["run"])
    cursor = _run_cursor(ledger, at)
    _close_interrupted(params["run"])               # task 3C: a chain cut by a server stop is closed first
    with closing(_connect(ledger)) as conn:
        data = _log_rows(conn, at, case_id)
    return {"synthetic": True, "run": params["run"], "cursor": cursor, "as_of": at, "data": data}


@_serial
def supervisor_state(run, case_id):
    """For the chain (task 3C): the Supervisor's state of one case at the run's clock, built as the read
    `procedure` builds it (decisions, agent runs, this log). Takes WORK: call it between two steps, never while
    holding twin_jobs' lock (lock order: WORK, then twin_jobs._LOCK). Returns {run, case_id, cursor, state (the
    playbook's state dict), next (twin_playbook.next_step), steps, note}. APIError with a plain sentence when the
    procedure cannot be read (503), or the case is not open or has no state (409)."""
    procedure = _playbook()
    if procedure is None:
        raise APIError(503, PLAYBOOK_UNREADABLE)
    if not isinstance(case_id, str) or not re.fullmatch(jobs.CASE_ID, case_id):
        raise APIError(400, "case must be a case id such as CASE/S-26-1159.")
    path, ledger = _run_paths(run)
    cursor = _run_cursor(ledger)
    with closing(_connect(ledger)) as conn:
        found = _supervisor_cases(conn, path, procedure, cursor, only=case_id, keep_state=True)
    if not found:
        raise APIError(409, "No case of this run with this id is open at the run's clock.")
    item = found[0]
    if "state" not in item:
        raise APIError(409, item["note"])
    return {"run": run, "case_id": case_id, "cursor": cursor, "state": item["state"], "next": item["next"],
            "steps": item["steps"], "note": item["note"]}


def _log_text(value, field, limit, null=False):
    if value is None and null:
        return None
    if (not isinstance(value, str) or not value.strip() or len(value) > limit
            or any(ord(c) < 32 or ord(c) == 127 for c in value)):
        raise APIError(400, "%s must be text of at most %d characters on one line%s." % (
            field, limit, ", or null" if null else ""))
    return value


def _log_version(pinned):
    """The words of a log row's version: the procedure's own document version and the definition's hash."""
    return "%s, definition %s" % (
        "; ".join("%s version %s" % (d["number"], d["version"]) for d in pinned["documents"]
                  if d["number"] == pinned["procedure"]) or pinned["procedure"], pinned["definition_hash"][:12])


def _log_fits_step(procedure, step, agent, purpose, signature):
    """A step row fits its step (review of 3A/3B): an investigation step names its own agent, the purpose that
    step asks for and no signature; the step that drafts after a signature names one of the drafting agents,
    the purpose after_signature and a signature. Checked against the procedure in use (a case's pin keeps only
    versions and hashes, not the definition); its log rows carry the pinned version."""
    plan = next(s for s in procedure["steps"] if s["kind"] == "plan_actions")
    sub = next((s for s in procedure["investigation"] if s["id"] == step), None)
    if sub is not None:
        want = ("first_notice" if sub["produces"] == "first_notice" else "investigation")
        if agent != sub["agent"] or purpose != want or signature is not None:
            raise APIError(400, "This step row does not fit its step: step %s is run by %s, for the purpose %s, "
                                "with no signature." % (step, sub["agent"], want))
    elif step == plan["id"]:
        agents = {row["drafted_by"] for row in procedure["actions"]["kinds"].values()}
        if agent not in agents or purpose != "after_signature" or signature is None:
            raise APIError(400, "This step row does not fit its step: step %s is run by %s, for the purpose "
                                "after_signature, with a signature." % (step, " or ".join(sorted(agents))))
    else:
        raise APIError(400, "A step row names a step an agent runs.")


@_serial
def supervisor_log_write(run, case_id, event, by, step=None, agent=None, purpose=None, signature=None, state=None,
                         seconds=None):
    """For the chain (task 3C): write one row of the Supervisor's log, at the run's clock (story time = the
    ledger's cursor; nothing moves the clock), with the next write order. Takes WORK and the ledger's write lock
    (BEGIN IMMEDIATE): call it between two steps, never while holding twin_jobs' lock. Returns the row as the read
    gives it. APIError with a plain sentence for a row that does not fit the procedure in use or the ledger.

    event      one of twin_playbook.EVENTS; a step row (step_started, step_ended, step_failed) names step and agent
    by         who: "Incident Supervisor", or the name of the person whose click the row records
    step       a step id of the procedure in use (4.4a, 4.7 ...); agent one of twin_playbook.AGENTS
    purpose    one of twin_playbook.PURPOSES: what the step asked the agent for (M1)
    signature  the request_id of a sign_scope decision of this case: the signature it drafts for (M1)
    state      a fixed word or sentence (a step's outcome, a chain's end, the case's new stage)
    seconds    real seconds (a number from 0 to 10 000 000), or None"""
    procedure = _playbook()
    if procedure is None:
        raise APIError(503, PLAYBOOK_UNREADABLE)
    if not isinstance(case_id, str) or not re.fullmatch(jobs.CASE_ID, case_id):
        raise APIError(400, "case must be a case id such as CASE/S-26-1159.")
    if event not in playbook.EVENTS:
        raise APIError(400, "event must be one of " + ", ".join(playbook.EVENTS) + ".")
    _log_text(by, "by", 120)
    _log_text(state, "state", 300, null=True)
    steps = {s["id"] for s in list(procedure["steps"]) + list(procedure["investigation"])}
    if step is not None and step not in steps:
        raise APIError(400, "step must be a step id of the procedure in use.")
    if agent is not None and agent not in playbook.AGENTS:
        raise APIError(400, "agent must be one of " + ", ".join(playbook.AGENTS) + ".")
    if event in _STEP_EVENTS and (step is None or agent is None):
        raise APIError(400, "A step row names its step and its agent.")
    if purpose is not None and purpose not in playbook.PURPOSES:
        raise APIError(400, "purpose must be one of " + ", ".join(playbook.PURPOSES) + ".")
    _log_text(signature, "signature", 48, null=True)
    if event in _STEP_EVENTS:
        _log_fits_step(procedure, step, agent, purpose, signature)
    if seconds is not None:
        _agent_number(seconds, "seconds", 10 ** 7)
    _, ledger = _run_paths(run)
    _run_cursor(ledger)
    with closing(_connect(ledger, "rw")) as conn:
        conn.execute("PRAGMA journal_mode=DELETE")
        try:
            conn.execute("BEGIN IMMEDIATE")
            _log_schema(conn)
            at = conn.execute("SELECT value FROM meta WHERE key='cursor'").fetchone()[0]
            if not conn.execute("SELECT 1 FROM cases WHERE case_id=? AND opened_at<=?", (case_id, at)).fetchone():
                raise APIError(409, "No case of this run with this id is open at the run's clock.")
            # The version of the procedure pinned to the case when it opened (review of 3A/3B), not the one in use
            # now; a case with no pin (opened before the procedure) names the one in use.
            pin = (conn.execute("SELECT pin FROM procedure_pins WHERE case_id=?", (case_id,)).fetchone()
                   if _has_table(conn, "procedure_pins") else None)
            version = _log_version(json.loads(pin[0]) if pin else playbook.pin(procedure))
            if signature is not None and not (_has_table(conn, "decisions") and conn.execute(
                    "SELECT 1 FROM decisions WHERE request_id=? AND action=? AND target=? AND decided_at<=?",
                    (signature, SIGN_SCOPE, case_id, at)).fetchone()):
                raise APIError(409, "signature is not a signature of this case recorded at the run's clock.")
            if conn.execute("SELECT count(*) FROM supervisor_log").fetchone()[0] >= SUPERVISOR_LOG_LIMIT:
                raise APIError(409, "This run's Supervisor's log holds %d rows, the most one run keeps."
                               % SUPERVISOR_LOG_LIMIT)
            row = {"write_order": _next_order(conn), "case_id": case_id, "event": event, "step": step,
                   "agent": agent, "purpose": purpose, "signature": signature, "state": state, "at": at,
                   "seconds": seconds, "written_by": by, "version": version}
            _insert(conn, "supervisor_log", row)
            written = _log_row(conn.execute("SELECT * FROM supervisor_log WHERE write_order=?",
                                            (row["write_order"],)).fetchone())
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return written


def _write_stage(conn, case_id, at, prefix="ledger."):
    """Wave 5A: the case's stage after a signature, one row of the Supervisor's log (event "stage") each time it
    changes (RP-01 §6: "A case's stage is a row of that log"). Called inside the transaction of a signature
    (_sign_scope) and of every refresh of a case's list (_refresh), with the ledger attached as `prefix`.

    The stage is the case's signature that counts now (the one in force, else the latest one, which the list of
    lots put out of force) and a fixed sentence: STAGE_SIGNED with its step, or STAGE_WITHDRAWN with the read's
    plain reason. A row is written only when (signature, sentence) differ from the case's last stage row, so a
    refresh that changes nothing writes nothing. A case with no signature, or with no pinned procedure, has no
    stage row. The row carries the story time `at`, the next write order, the pinned version, by the Incident
    Supervisor. The planned actions themselves are not rows: twin_playbook.next_step works them out from the
    signatures (each tied to one; no_longer_in_force when it is not in force), as the read `procedure` gives them."""
    if not _has_table(conn, "procedure_pins", prefix):
        return
    pin = conn.execute("SELECT pin FROM " + prefix + "procedure_pins WHERE case_id=?", (case_id,)).fetchone()
    if pin is None:
        return
    signed = [d for d in _ledger_actions(conn, at, "decisions", prefix)
              if d["action"] == SIGN_SCOPE and d["target"] == case_id]
    sig = (next((d for d in signed if d["in_force"]), None)
           or next((d for d in signed if d.get("not_in_force_because") != "a later signature replaces it"), None))
    if sig is None:
        return
    sentence = (STAGE_SIGNED % sig["step"] if sig["in_force"]
                else STAGE_WITHDRAWN % sig["not_in_force_because"])
    _log_schema(conn, prefix)
    last = conn.execute("SELECT signature,state FROM " + prefix + "supervisor_log WHERE case_id=? AND event='stage' "
                        "ORDER BY write_order DESC LIMIT 1", (case_id,)).fetchone()
    if last is not None and (last[0], last[1]) == (sig["request_id"], sentence):
        return
    if conn.execute("SELECT count(*) FROM " + prefix + "supervisor_log").fetchone()[0] >= SUPERVISOR_LOG_LIMIT:
        LOG.warning("Case %s: the stage row is not written; the run's Supervisor's log is full.", case_id)
        return
    _insert(conn, prefix + "supervisor_log", {
        "write_order": _next_order(conn, prefix), "case_id": case_id, "event": "stage", "step": None,
        "agent": None, "purpose": None, "signature": sig["request_id"], "state": sentence, "at": at,
        "seconds": None, "written_by": jobs.CHAIN_BY, "version": _log_version(json.loads(pin[0]))})


# ----------------------------------------------------------------- the join of the chain (wave 3, task 3C)
# The server hands twin_jobs' chain its two callables (make_server: jobs.join_chain). They adapt the functions
# above to the shapes the chain calls: read_state(run, case_id) -> (procedure, state) and write_log(run, case_id,
# row) with row {event, step, agent, signature, purpose, state, seconds, by}.
#
# LOCK RULE: the chain takes the work lock (WORK) only between two steps, inside _chain_read_state and
# _chain_write_log, and never while it holds the job lock (twin_jobs._LOCK). Lock order everywhere: WORK, then
# twin_jobs._LOCK. How the code obeys it: twin_jobs calls the two callables from Chain.open() (the request thread
# of POST agent-jobs, which already holds WORK and has let go of _LOCK) and from Chain.work() between two steps,
# outside every `with _LOCK`; a step's child process is launched and waited for under _LOCK or no lock, never
# under WORK; the stop route (POST agent-jobs/stop) takes only _LOCK, for moments, and never WORK; a read or
# write that asks whether a chain runs (jobs.running_on, jobs.chain_case) holds WORK and then takes _LOCK.
CHAIN_ROW = ("event", "step", "agent", "signature", "purpose", "state", "seconds", "by")
CHAIN_LEDGER_FAULT = ("The Incident Supervisor's state or log could not be read or written; the server's log says "
                      "why.")
STOP_FIELDS = {"run"}


def _chain_call(what, run, function):
    """Run one callable of the chain. An APIError keeps its status and sentence; anything else is logged here
    (with its traceback, in the server's log only) and becomes one fixed sentence: 503 when the ledger is busy
    or cannot be opened, 500 otherwise. At the start, the request answers it; in the chain's thread, the chain
    ends with its fault state and gives the slot back (twin_jobs.Chain.work)."""
    try:
        return function()
    except APIError:
        raise
    except (sqlite3.OperationalError, OSError):
        LOG.exception("The chain could not %s run %s", what, run)
        raise APIError(503, CHAIN_LEDGER_FAULT) from None
    except Exception:
        LOG.exception("The chain could not %s run %s", what, run)
        raise APIError(500, CHAIN_LEDGER_FAULT) from None


@_serial
def _chain_read_state(run, case_id):
    """read_state for the chain: (the procedure in use, the playbook's state of the case at the run's clock)."""
    def read():
        procedure = _playbook()
        if procedure is None:
            raise APIError(503, PLAYBOOK_UNREADABLE)
        return procedure, supervisor_state(run, case_id)["state"]
    return _chain_call("read the Supervisor's state of", run, read)


@_serial
def _chain_write_log(run, case_id, row):
    """write_log for the chain: one row of the Supervisor's log, checked whole by supervisor_log_write."""
    def write_row():
        if not isinstance(row, dict) or set(row) != set(CHAIN_ROW):
            raise ValueError("a row of the chain does not have exactly the keys of CHAIN_ROW")
        supervisor_log_write(run, case_id, row["event"], row["by"], step=row["step"], agent=row["agent"],
                             purpose=row["purpose"], signature=row["signature"], state=row["state"],
                             seconds=row["seconds"])
    return _chain_call("write the Supervisor's log of", run, write_row)


def _close_interrupted(name):
    """Finding 2 of the review of 3A/3B: a chain cut by a server stop is closed after the restart. Called under
    WORK before the first read or start that concerns the run (supervisor-log, procedure with a run, POST
    agent-jobs) and before every write to it (write(): actions, agent-runs, inbox, advance, intake): a case whose log has a chain_started with no chain_ended after it, and whose
    chain is not running in this server, gets its row chain_ended "interrupted" at the run's clock, written by the
    Incident Supervisor. Written once: after it the chain is no longer open. A read at an earlier clock does not
    see it (as-of rule). Cheap when nothing is open: one read of the log. Never raises: a failure is logged and
    the read goes on; the next start closes the chain itself (twin_jobs.Chain.open)."""
    try:
        _, ledger = _run_paths(name)
        with closing(_connect(ledger)) as conn:
            if not _has_table(conn, "supervisor_log"):
                return
            rows = conn.execute("SELECT case_id,event FROM supervisor_log WHERE event IN "
                                "('chain_started','chain_ended') ORDER BY write_order").fetchall()
    except (APIError, sqlite3.Error, OSError):
        return                                       # the caller's own checks answer for the run
    is_open = {}
    for r in rows:
        is_open[r["case_id"]] = r["event"] == "chain_started"
    live = jobs.chain_case(name)
    for case_id in sorted(c for c, value in is_open.items() if value and c != live):
        try:
            supervisor_log_write(name, case_id, "chain_ended", jobs.CHAIN_BY, state="interrupted")
            LOG.warning("Run %s, case %s: a chain cut by a server stop is closed as interrupted.", name, case_id)
        except (APIError, sqlite3.Error, OSError) as fault:
            LOG.error("Run %s, case %s: an interrupted chain could not be closed: %s", name, case_id, fault)


@_serial
def _mail_state(run, message_id):
    """read_mail for the check of the laboratory mail (task 4A, make_server: jobs.join_mail): the inbox state of
    one e-mail at the run's clock (waiting, proposed, no_match, confirmed, corrected), or None when the e-mail is
    not in the inbox at that clock. Takes WORK, like the chain's read: the job calls it between two e-mails,
    never while it holds twin_jobs._LOCK."""
    path, ledger = _run_paths(run)
    cursor = _run_cursor(ledger)
    for mail in _inbox(path, ledger, cursor):
        if mail["message_id"] == message_id:
            return mail["state"]
    return None


@_serial
def _mail_attempt(run, message_id, outcome, launched):
    """note_mail for the check of the laboratory mail (review 4D, F1; make_server: jobs.join_mail): one reading of
    this e-mail by the job ended with no proposal (outcome failed, no_record or too_long; launched: the real time,
    ISO 8601 with a time zone, at which its process was started). Writes ONE row to the ledger table mail_attempts
    at the run's clock, and nothing else (not supervisor_log, which is keyed by case): the quality-signal run this
    reading left, if any (the latest run about this e-mail without a finding, started at or after the launch and not
    named by an earlier row), else null. _mail_failures counts the runs and the rows that name none, so a reading
    is counted once whether or not it left a record. Returns the e-mail's state afterwards, as _mail_state does."""
    path, ledger = _run_paths(run)
    since = datetime.fromisoformat(launched).replace(microsecond=0)   # a record's wall_started has whole seconds
    with closing(_connect(ledger, "rw")) as conn:
        conn.execute("PRAGMA journal_mode=DELETE")
        try:
            conn.execute("BEGIN IMMEDIATE")
            cursor = conn.execute("SELECT value FROM meta WHERE key='cursor'").fetchone()[0]
            conn.execute("CREATE TABLE IF NOT EXISTS mail_attempts (attempt INTEGER PRIMARY KEY AUTOINCREMENT,"
                         "message_id TEXT NOT NULL,outcome TEXT NOT NULL,agent_run_id TEXT,recorded_at TEXT NOT NULL,"
                         "launched TEXT NOT NULL)")
            left = None
            if _has_table(conn, "agent_runs") and _has_table(conn, "agent_findings"):
                for row in conn.execute(
                        "SELECT agent_run_id,wall_started FROM agent_runs r WHERE agent='quality-signal' AND case_id=? "
                        "AND NOT EXISTS (SELECT 1 FROM agent_findings f WHERE f.agent_run_id=r.agent_run_id) "
                        "AND NOT EXISTS (SELECT 1 FROM mail_attempts a WHERE a.agent_run_id=r.agent_run_id) "
                        "ORDER BY rowid DESC", (message_id,)):
                    if datetime.fromisoformat(row["wall_started"]) >= since:
                        left = row["agent_run_id"]
                        break
            _insert(conn, "mail_attempts", {"message_id": message_id, "outcome": outcome, "agent_run_id": left,
                                            "recorded_at": cursor, "launched": launched})
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return _mail_state(run, message_id)


def _stop_chain(params):
    """POST agent-jobs/stop, outside WORK: the body is exactly {"run": "<run>"}; the chain running on that run in
    this server is stopped (twin_jobs.stop). Task 4A: so is a check of the laboratory mail running on that run.
    Returns (status, answer)."""
    if not isinstance(params, dict) or set(params) != STOP_FIELDS or not isinstance(params["run"], str) \
            or not params["run"]:
        raise APIError(400, "Use exactly run.")
    _run_paths(params["run"], exists=False)          # the name check only; no database
    try:
        ended, job = jobs.stop(params["run"])
    except jobs.JobError as exc:
        raise APIError(exc.status, str(exc)) from None
    mail = job.get("agent") == jobs.MAIL_AGENT       # the sentence names what was stopped
    if ended:
        return 200, {"ok": True, "reason": jobs.MAIL_STOP_DONE if mail else jobs.STOP_DONE, "job": job}
    return 202, {"ok": False, "reason": jobs.MAIL_STOP_LATE if mail else jobs.STOP_LATE, "job": job}
