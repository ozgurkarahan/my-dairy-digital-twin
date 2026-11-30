"""twin_decisions (moved from twin_server.py, #142 step 9i)."""
from contextlib import closing
import hashlib
import json
import re
try:
    from . import twin_paths as paths  # noqa: F401  (query_records is found through twin_paths)
except ImportError:
    import twin_paths as paths  # noqa: F401
import query_records as records
try:
    from . import twin_rules as rules
except ImportError:
    import twin_rules as rules
try:
    from . import twin_engine as engine
except ImportError:
    import twin_engine as engine
try:
    from . import twin_playbook as playbook
except ImportError:
    import twin_playbook as playbook
try:
    from . import twin_incident as incident
except ImportError:
    import twin_incident as incident
try:
    from . import twin_run
except ImportError:
    import twin_run
try:
    from .twin_state import APIError, DATABASES, _connect, _has_table, _insert, _json_text, _next_order, _pending, _run_paths, _time, _tracking
except ImportError:
    from twin_state import APIError, DATABASES, _connect, _has_table, _insert, _json_text, _next_order, _pending, _run_paths, _time, _tracking
try:
    from .twin_procedure_reads import PLAYBOOK_UNREADABLE, _playbook
except ImportError:
    from twin_procedure_reads import PLAYBOOK_UNREADABLE, _playbook
try:
    from .twin_ledger import APPROVE_ACTION, DOOR_FIELDS, INBOX_SAMPLE, INBOX_VERDICTS, SIGN_SCOPE, _action_schema, _case_snapshot, _door_row, _inbox_decision, _inbox_matches, _ledger_actions, _ledger_cases, _match_outcome, _signed_lots, _signed_record
except ImportError:
    from twin_ledger import APPROVE_ACTION, DOOR_FIELDS, INBOX_SAMPLE, INBOX_VERDICTS, SIGN_SCOPE, _action_schema, _case_snapshot, _door_row, _inbox_decision, _inbox_matches, _ledger_actions, _ledger_cases, _match_outcome, _signed_lots, _signed_record
try:
    from .twin_supervisor import _supervisor_cases, _write_stage
except ImportError:
    from twin_supervisor import _supervisor_cases, _write_stage
try:
    from .twin_run import _project, _register_result, _step_run, _stock_status
except ImportError:
    from twin_run import _project, _register_result, _step_run, _stock_status


SIGN_STEPS = ("hold", "withdrawal", "recall")
SIGN_FIELDS = {"run", "as_of", "request_id", "action", "target", "name", "role", "step", "scope_version"}
APPROVE_FIELDS = {"run", "as_of", "request_id", "action", "target", "kind", "drafts", "name", "role"}
APPROVE_DRAFTS_LIMIT = 60
APPROVE_SHAPE = ("approve_action uses exactly run, as_of, request_id, action, target (the case), kind, drafts (the ids "
                 "of the drafts shown), name and role, and signature for every kind but the first notice.")
APPROVE_ROLE = "The approval matrix (AP-01 §%s) lets only the %s approve this action."
# Review 5F (#122): the three other decisions of the Supervisor's path take their role from their step's approval
# (recall_procedure.json, which repeats AP-01 §3), checked by the same _check_role as approve_action. A decision
# recorded before this check, with a role typed freely, is kept, read and in force as it was: only a new decision is
# checked. When the procedure cannot be read, the confirmation of a match still takes AP-01's QA manager.
DECISION_ROLE = "The approval matrix (AP-01 §%s) lets only the %s %s."
DECISION_VERBS = {"confirm_match": "confirm the match of a laboratory e-mail",
                  "propose_start": "start the investigation", "sign_scope": "sign the scope"}
CONFIRM_APPROVAL = {"roles": ["qa_manager"], "cite": {"doc": "AP-01", "section": "3"}}
APPROVE_NOT_PLANNED = "This action is not planned for this case and this signature at this clock."
APPROVE_NOT_IN_FORCE = ("This action is no longer in force: its signature was replaced or the list of lots changed. "
                        "Read the new list and sign it again.")
APPROVE_NO_DRAFT = "There is no draft of this action to approve: a person writes it."
APPROVE_BEING_DRAFTED = "The drafts of this action are being written; approve them when they are ready."
APPROVE_DONE = "This action is already approved by %s (%s) at %s."
APPROVE_BY_HAND = ("These drafts were not asked for by the Incident Supervisor (they were recorded by hand); they "
                   "cannot be approved here.")
APPROVE_CHANGED = "The drafts have changed since they were shown; read them again and approve what is shown."
DOOR_CHANNELS = ("page", "teams", "copilot")
DOOR_NEEDED = "A decision through Teams or Copilot needs the door token."
DOOR_CHANNEL = "channel must be page, teams or copilot."
DOOR_SIGNED_IN = ("signed_in_as is required with a channel other than page and refused with page: text of at most "
                  "240 characters.")


def _awaiting_result(as_of):
    """Samples whose result has not fully come back: none yet, or only a
    presumptive screen still waiting for its confirmation test."""
    return [s for s in records.lims_samples(None, None, None, as_of)
            if not s["result_recorded"] or s["latest_result"]["stage"] == "presumptive"]


def _blocking_samples(lot, at, layout):
    """Waiting samples that block the release (or lift) of one lot.

    Lead's decision (security review, 15 November 2026): a sample with no full
    result blocks the lot if it was taken from the lot itself, or on a machine
    or line the lot ran on AND within the lot's cleaning cycle: from the last
    verified clean of that machine before the lot's run started to the next
    verified clean after the run ended (open-ended while there is none, or
    while the run has not ended). Verified cleans are twin_rules' exact test,
    as visible at the decision clock. A line's cycle is its machine's.
    """
    run = rules._runs(at, layout).get(lot)
    machines = set(run["machines"]) if run else set()
    lines = set(run["lines"]) if run else set()
    cycles = {}

    def cycle(machine):
        if machine not in cycles:
            cleans = rules._verified_cleans(machine, at)
            before = [c for c in cleans if c["t_end"] < run["start"]]
            after = [c for c in cleans if run["end"] and c["t_end"] > run["end"]]
            cycles[machine] = (before[-1]["t_end"] if before else None,
                               after[0]["t_end"] if after else None)
        return cycles[machine]

    blocking = []
    for s in _awaiting_result(at):
        if s["lot_id"] == lot:
            blocking.append(s["sample_id"])
            continue
        equipment = s["equipment"]
        machine = (equipment if equipment in machines else
                   layout[equipment]["machine"] if equipment in lines else None)
        if machine is None:
            continue
        start, end = cycle(machine)
        if (start is None or s["t_taken"] >= start) and (end is None or s["t_taken"] <= end):
            blocking.append(s["sample_id"])
    return sorted(blocking)


def _check_role(approval, role, sentence=APPROVE_ROLE, verb=None):
    """Review 5F (#122): the one check of a person's role against an approval of the procedure ({roles, cite}),
    for approve_action and the three decisions of the Supervisor's path. Role words are compared without case or
    outer spaces; the role is stored as typed. Refused with a fixed sentence naming the roles allowed."""
    allowed = [playbook.ROLES[r] for r in approval["roles"]]
    if role.strip().lower() not in [r.lower() for r in allowed]:
        words = (approval["cite"]["section"], " or ".join(allowed)) + ((verb,) if verb else ())
        raise APIError(409, sentence % words)


def _step_role(kind, role):
    """_check_role for the decision of the procedure's step of this kind (confirm_match, propose_start,
    sign_scope): the step's approval in the procedure in use. The procedure unreadable: the start and the signature
    answer 503 (they need it anyway); the confirmation of a match takes AP-01's QA manager (CONFIRM_APPROVAL)."""
    procedure = _playbook()
    if procedure is None:
        if kind != "confirm_match":
            raise APIError(503, PLAYBOOK_UNREADABLE)
        approval = CONFIRM_APPROVAL
    else:
        approval = next(s["approval"] for s in procedure["steps"] if s["kind"] == kind)
    _check_role(approval, role, DECISION_ROLE, DECISION_VERBS[kind])


def _confirm_match(params, mark):
    """POST actions, action confirm_match: a person confirms (or corrects) which waiting sample an
    e-mail is about and what it says. Exactly one lab result is written, by _register_result."""
    fields = {"run", "as_of", "request_id", "action", "target", "name", "role", "sample", "verdict"}
    if (set(params) != fields
            or any(not isinstance(v, str) or not v.strip() or len(v) > 240
                   or any(ord(c) < 32 for c in v) for v in params.values())):
        raise APIError(400, "confirm_match uses exactly run, as_of, request_id, action, target "
                            "(the inbox message), sample, verdict, name and role.")
    try:
        for value in params.values():      # review 4D, F5: no lone surrogate (name, role, and target too)
            value.encode("utf-8")
    except UnicodeEncodeError:
        raise APIError(400, "Every field of confirm_match must be text that can be written as UTF-8.") from None
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,48}", params["request_id"]):
        raise APIError(400, "request_id must be 1-48 letters, digits, _ or -.")
    if params["verdict"] not in INBOX_VERDICTS:
        raise APIError(400, "verdict must be detected, not_detected or presumptive.")
    if not re.fullmatch(INBOX_SAMPLE, params["sample"]):
        raise APIError(400, "sample must be a sample ID such as S-26-1159.")
    at, message_id, sid, verdict = _time(params["as_of"]), params["target"], params["sample"], params["verdict"]
    path, ledger = _run_paths(params["run"])
    records.use_db(DATABASES["twin"])
    with closing(_connect(path, "rw")) as conn:
        conn.execute("ATTACH DATABASE ? AS ledger", (str(ledger),))
        engine.attach_state(conn, path)
        try:
            conn.execute("BEGIN IMMEDIATE")
            _action_schema(conn)
            cursor = conn.execute("SELECT value FROM ledger.meta WHERE key='cursor'").fetchone()[0]
            previous = (conn.execute("SELECT * FROM ledger.decisions WHERE request_id=?",
                                     (params["request_id"],)).fetchone()
                        or conn.execute("SELECT * FROM ledger.decisions WHERE action='confirm_match' "
                                        "AND target=?", (message_id,)).fetchone())
            if previous:
                # A double confirmation writes one record: the first one is given back.
                old = json.loads(previous["request"])
                if any(old.get(k) != params[k] for k in ("action", "target", "sample", "verdict")) or (
                        previous["request_id"] == params["request_id"] and not _same_door(previous, mark)):
                    raise APIError(409, "This e-mail (or this confirmation) was already used for a different "
                                        "decision: %s, sample %s, %s. A confirmed match is not changed here."
                                   % (previous["target"], old.get("sample"), old.get("verdict")))
                conn.rollback()
                decision = _inbox_decision(conn, previous["target"], cursor, "ledger.")
                return {"synthetic": True, "run": params["run"], "cursor": cursor, "as_of": at,
                        "data": {"duplicate": True, "decision": decision}}
            if at != cursor:
                raise APIError(409, "Decide at the current run clock. Refresh records first.")
            _step_role("confirm_match", params["role"])
            mail = (conn.execute("SELECT * FROM lab_inbox WHERE message_id=? AND received_at<=?",
                                 (message_id, at)).fetchone() if _has_table(conn, "lab_inbox") else None)
            if not mail:
                raise APIError(404, "No such e-mail in this run's inbox at this clock.")
            _step_run(conn, path, at, cursor)
            with _tracking(conn, path):
                sample = next((s for s in _pending(at) if s["sample_id"] == sid), None)
            if sample is None or conn.execute("SELECT 1 FROM intake_inbox WHERE sample_id=?", (sid,)).fetchone():
                raise APIError(409, "Sample %s is not waiting for a result at this clock; nothing is registered." % sid)
            proposed = _inbox_matches(conn, at, "ledger.").get(message_id, [])
            proposal = proposed[-1] if proposed else None
            outcome = _match_outcome(proposal, sid, verdict)
            identity = params["name"].strip() + " (" + params["role"].strip() + ")"
            report = "%s [laboratory e-mail %s; match %s by %s]" % (
                " ".join(mail["email"].split())[:600], message_id,
                "corrected" if outcome == "corrected" else "confirmed", identity)
            _insert(conn, "intake_inbox", {
                "message_id": message_id, "sample_id": sid, "received_at": mail["received_at"],
                "email": mail["email"], "result": verdict, "report_text": report})
            _register_result(conn, sample, "not_detected" if verdict == "not_detected" else "detected",
                             report, at, stage="presumptive" if verdict == "presumptive" else "screen")
            _insert(conn, "ledger.decisions", {
                "request_id": params["request_id"], "proposal_id": proposal["finding_id"] if proposal else None,
                "action": "confirm_match", "target": message_id, "name": params["name"].strip(),
                "role": params["role"].strip(), "decided_at": at, "source_table": "lims_results",
                "source_record_id": "INTAKE/" + sid + "/v1", "request": _json_text(params),
                "write_order": _next_order(conn, "ledger."), **mark})
            _project(conn, path, at)      # the result's evidence row, by the engine's projection
            twin_run._refresh(conn, path, at)      # the rule runs as after intake: alarm, case, scope, holds
            with _tracking(conn, path):
                detection = next((r for r in rules.detect(at) if r["sample_id"] == sid), None)
            decision = _inbox_decision(conn, message_id, at, "ledger.")
            cases = _ledger_cases(conn, at, "ledger.")
            conn.commit()
            return {"synthetic": True, "run": params["run"], "cursor": at, "as_of": at,
                    "data": {"duplicate": False, "decision": decision, "proposal": proposal,
                             "sample_id": sid, "verdict": verdict,
                             "classification": detection["classification"] if detection else None, **cases}}
        except Exception:
            conn.rollback()
            raise
        finally:
            records.use_db(DATABASES["twin"])


def _sign_scope(params, mark):
    """POST actions, action sign_scope: a named person signs one scope version of an open case and
    a step (hold, withdrawal or recall). One ledger.decisions row; nothing else changes: no lot
    list, no hold, no clock, no tracking row. Every signature is kept; the latest is in force."""
    if (set(params) != SIGN_FIELDS
            or any(not isinstance(v, str) or not v.strip() or len(v) > 240
                   or any(ord(c) < 32 for c in v) for v in params.values())):
        raise APIError(400, "sign_scope uses exactly run, as_of, request_id, action, target (the case), "
                            "step, scope_version, name and role.")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,48}", params["request_id"]):
        raise APIError(400, "request_id must be 1-48 letters, digits, _ or -.")
    at, case_id, step = _time(params["as_of"]), params["target"], params["step"]
    path, ledger = _run_paths(params["run"])
    with closing(_connect(path, "rw")) as conn:
        conn.execute("ATTACH DATABASE ? AS ledger", (str(ledger),))
        try:
            conn.execute("BEGIN IMMEDIATE")
            _action_schema(conn)
            cursor = conn.execute("SELECT value FROM ledger.meta WHERE key='cursor'").fetchone()[0]
            duplicate = conn.execute("SELECT * FROM ledger.decisions WHERE request_id=?",
                                     (params["request_id"],)).fetchone()
            if duplicate:
                if json.loads(duplicate["request"]) != params or not _same_door(duplicate, mark):
                    raise APIError(409, "This confirmation was already used for a different decision.")
                conn.commit()                         # keeps a column added to an older ledger
                decision = next(d for d in _ledger_actions(conn, max(cursor, duplicate["decided_at"]),
                                                           "decisions", "ledger.")
                                if d["request_id"] == params["request_id"])
                return {"synthetic": True, "run": params["run"], "cursor": cursor, "as_of": at,
                        "data": {"duplicate": True, "decision": decision}}
            if at != cursor:
                raise APIError(409, "Decide at the current run clock. Refresh records first.")
            case = conn.execute("SELECT opened_at FROM ledger.cases WHERE case_id=? AND opened_at<=?",
                                (case_id, at)).fetchone() if _has_table(conn, "cases", "ledger.") else None
            snapshot = _case_snapshot(conn, case_id, at, "ledger.") if case else None
            if not snapshot:
                raise APIError(409, "No open case %s at this clock; there is nothing to sign." % case_id[:60])
            if step not in SIGN_STEPS:
                raise APIError(409, "step must be hold (keep the stock on hold), withdrawal (customers "
                                    "block and return) or recall (consumers are told too).")
            if params["scope_version"] != snapshot["as_of"]:
                raise APIError(409, "The scope changed at %s; read it again and sign the new version."
                               % snapshot["as_of"])
            _step_role("sign_scope", params["role"])
            _insert(conn, "ledger.decisions", {
                "request_id": params["request_id"], "proposal_id": None, "action": SIGN_SCOPE,
                "target": case_id, "name": params["name"].strip(), "role": params["role"].strip(),
                "decided_at": at, "source_table": "ledger.snapshots",
                "source_record_id": _signed_record(case_id, snapshot), "request": _json_text(params),
                "step": step, "scope_version": snapshot["as_of"],
                "lots_signed": _json_text({k: len(v) for k, v in _signed_lots(snapshot).items()}),
                "write_order": _next_order(conn, "ledger."), **mark})
            _write_stage(conn, case_id, at)           # wave 5A: the case's new stage, a row of the Supervisor's log
            decision = next(d for d in _ledger_actions(conn, at, "decisions", "ledger.")
                            if d["request_id"] == params["request_id"])
            conn.commit()
            return {"synthetic": True, "run": params["run"], "cursor": at, "as_of": at,
                    "data": {"duplicate": False, "decision": decision}}
        except Exception:
            conn.rollback()
            raise


def _door_mark(params, door):
    """Takes channel and signed_in_as out of a decision's body (wave 5b): (the body without them, the mark). Without
    them the decision came through the page. A channel other than "page" needs the door token (`door`: the handler
    checked it) and a signed_in_as; "page" takes none. Each action's own check then sees the body it always had."""
    mark = {"channel": "page", "signed_in_as": None}
    if not isinstance(params, dict) or not any(k in params for k in DOOR_FIELDS):
        return params, mark
    rest = {k: v for k, v in params.items() if k not in DOOR_FIELDS}
    channel, signed = params.get("channel", "page"), params.get("signed_in_as")
    if not isinstance(channel, str) or channel not in DOOR_CHANNELS:
        raise APIError(400, DOOR_CHANNEL)
    if channel != "page" and not door:
        raise APIError(403, DOOR_NEEDED)
    if (channel == "page") != (signed is None) or signed is not None and (
            not isinstance(signed, str) or not signed.strip() or len(signed) > 240
            or any(ord(c) < 32 or ord(c) == 127 for c in signed)):
        raise APIError(400, DOOR_SIGNED_IN)
    try:
        if signed is not None:
            signed.encode("utf-8")
    except UnicodeEncodeError:
        raise APIError(400, DOOR_SIGNED_IN) from None
    mark.update(channel=channel, signed_in_as=signed.strip() if signed is not None else None)
    return rest, mark


def _same_door(row, mark):
    """A decision given again with the same request_id came through the same door, signed in as the same person."""
    keys = row.keys()
    return ((row["channel"] if "channel" in keys else None) or "page",
            row["signed_in_as"] if "signed_in_as" in keys else None) == (mark["channel"], mark["signed_in_as"])


def _decide(params, door=False):
    """POST actions. `door`: the request carried the right door token (the handler checked it); only then may the body
    name a channel other than "page" (wave 5b, #64)."""
    params, mark = _door_mark(params, door)
    if isinstance(params, dict) and params.get("action") == "confirm_match":
        return _confirm_match(params, mark)
    if isinstance(params, dict) and params.get("action") == SIGN_SCOPE:
        return _sign_scope(params, mark)
    if isinstance(params, dict) and params.get("action") == incident.START_ACTION:
        return _start_investigation(params, mark)
    if isinstance(params, dict) and params.get("action") == APPROVE_ACTION:
        return _approve_action(params, mark)
    required = {"run", "as_of", "request_id", "action", "target", "name", "role"}
    if (not isinstance(params, dict) or set(params) - required - {"proposal_id"}
            or required - set(params)
            or any(not isinstance(v, str) or not v.strip() or len(v) > 240
                   or any(ord(c) < 32 for c in v) for v in params.values())):
        raise APIError(400, "Use run, as_of, request_id, action, target, name and role; optional proposal_id.")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,48}", params["request_id"]):
        raise APIError(400, "request_id must be 1-48 letters, digits, _ or -.")
    action, target, at = params["action"], params["target"], _time(params["as_of"])
    if action not in {"confirm-hold", "lift-hold", "block", "stop", "release", "swab"}:
        raise APIError(400, "Unknown action.")
    path, ledger = _run_paths(params["run"])
    records.use_db(DATABASES["twin"])
    with closing(_connect(path, "rw")) as conn:
        conn.execute("ATTACH DATABASE ? AS ledger", (str(ledger),))
        engine.attach_state(conn, path)
        try:
            conn.execute("BEGIN IMMEDIATE")
            _action_schema(conn)
            duplicate = conn.execute("SELECT * FROM ledger.decisions WHERE request_id=?",
                                     (params["request_id"],)).fetchone()
            if not duplicate and params.get("proposal_id"):
                duplicate = conn.execute("SELECT * FROM ledger.decisions WHERE proposal_id=?",
                                         (params["proposal_id"],)).fetchone()
            if duplicate:
                previous = json.loads(duplicate["request"])
                if {k: v for k, v in previous.items() if k != "request_id"} != {
                        k: v for k, v in params.items() if k != "request_id"} or not _same_door(duplicate, mark):
                    raise APIError(409, "This confirmation was already used for a different decision.")
                cursor = conn.execute("SELECT value FROM ledger.meta WHERE key='cursor'").fetchone()[0]
                conn.rollback()
                return {"synthetic": True, "run": params["run"], "cursor": cursor, "as_of": at,
                        "data": {"duplicate": True, "decision": _door_row({
                            k: v for k, v in dict(duplicate).items() if k not in ("request", "write_order", "approval")})}}
            cursor = conn.execute("SELECT value FROM ledger.meta WHERE key='cursor'").fetchone()[0]
            if at != cursor:
                raise APIError(409, "Decide at the current run clock. Refresh records first.")
            _step_run(conn, path, at, cursor)
            if params.get("proposal_id"):
                proposal = next((p for p in _ledger_actions(conn, at, "proposals", "ledger.")
                                 if p["proposal_id"] == params["proposal_id"]), None)
                if not proposal or (proposal["action"], proposal["target"]) != (action, target):
                    raise APIError(409, "Proposal is no longer current or does not match the action.")
            cases = _ledger_cases(conn, at, "ledger.")
            with _tracking(conn, path):
                layout = rules.plant_layout(at)
                lots = {r["lot_id"] for r in rules._visible("trk_lots", at, "lot_type='pack_lot'")}
                scopes = [rules.scope(c["sample_id"], at) for c in cases["cases"]]
                blocking = (_blocking_samples(target, at, layout)
                             if action in {"release", "lift-hold"} else [])
                stock = rules.own_stock([target], at)
                in_store = ([p["pallet_id"] for p in rules.cold_store(target, at)["pallets_in_cold_store"]]
                            if action not in {"stop", "swab"} else [])
            machines = {item["machine"] for item in layout.values()}
            halls = {"HALL-" + item["hall"].removeprefix("HALL-") for item in layout.values()}
            if action == "stop" and target not in set(layout) | halls:
                raise APIError(400, "Stop target must be a recorded line or hall.")
            if action == "swab" and target not in machines:
                raise APIError(400, "Swab target must be a recorded packing machine.")
            if action not in {"stop", "swab"} and target not in lots:
                raise APIError(400, "Lot is not visible at this clock.")
            status = _stock_status(conn, target, at)
            if action in {"confirm-hold", "lift-hold"} and (
                    not status or status["status"] not in {"hold", "blocked"}):
                raise APIError(409, "This lot has no current hold to confirm or lift.")
            if action in {"release", "lift-hold"}:
                if any(target in sc["affected"] for sc in scopes):
                    raise APIError(409, "Release refused: the current rule scope lists this lot as affected.")
                if blocking:
                    raise APIError(409, "Release refused: a result linked to this lot is pending "
                                   "(on the lot, or on its machine or line within its cleaning "
                                   "cycle): " + ", ".join(blocking) + ".")
            identity = params["name"].strip() + " (" + params["role"].strip() + ")"
            rid = "ACTION/" + params["request_id"]
            if action == "stop":
                table = "mes_production_holds"
                _insert(conn, table, {
                    "hold_id": rid, "target_type": "hall" if target in halls else "line",
                    "target_id": target, "t_start": at, "t_recorded": at,
                    "who": identity, "reason": "Decided by a person: stop production"})
            elif action == "swab":
                table = "lims_samples"
                with engine.Engine(path, connection=conn) as plant:
                    number = int(plant._get("sample_sequence")) + 1
                    plant._set("sample_sequence", str(number))
                rid = "S-" + at[2:4] + "-" + str(number).zfill(4)
                _insert(conn, table, {
                    "sample_id": rid, "programme": "follow_up", "sample_type": "environmental",
                    "equipment_id": target, "site": "product-contact surface", "zone": 1,
                    "context": "confirmed follow-up swab", "lot_id": None,
                    "linked_cleaning_id": None, "organism_target": "Listeria spp. and L. monocytogenes",
                    "sampler_role": identity, "t_taken": at, "t_recorded": at})
            else:
                table = "erp_stock_status"
                released = action in {"release", "lift-hold"}
                _insert(conn, table, {
                    "status_id": rid, "lot_id": target,
                    "status": "released" if released else ("blocked" if action == "block" else "hold"),
                    "packs": stock[0]["packs"] if stock else (status["packs"] if status else 0),
                    "reason": "Decided by a person: " + action, "set_by_role": identity,
                    "t_effective": at, "t_recorded": at, "movement_type": action,
                    "material_doc": rid,
                    # Stage 2b: a hold or block changes the stock type of stock that exists.
                    "stock_type_from": (("blocked" if status and status["status"] == "blocked" else "quality hold")
                                        if released else ("quality hold" if status and status["status"] in
                                                          {"hold", "blocked"} else "unrestricted")),
                    "stock_type_to": ("unrestricted" if released else
                                      "blocked" if action == "block" else "quality hold"),
                    "case_id": None, "decision_id": params["request_id"],
                    "pallets": _json_text(in_store) if in_store else None})
            _insert(conn, "ledger.decisions", {
                "request_id": params["request_id"], "proposal_id": params.get("proposal_id"),
                "action": action, "target": target, "name": params["name"].strip(),
                "role": params["role"].strip(), "decided_at": at,
                "source_table": table, "source_record_id": rid, "request": _json_text(params),
                "write_order": _next_order(conn, "ledger."), **mark})
            with engine.Engine(path, connection=conn) as plant:
                plant.step(at)
            twin_run._refresh(conn, path, at)
            decision = next(d for d in _ledger_actions(conn, at, "decisions", "ledger.")
                            if d["request_id"] == params["request_id"])
            conn.commit()
            return {"synthetic": True, "run": params["run"], "cursor": at, "as_of": at,
                    "data": {"duplicate": False, "decision": decision}}
        except Exception:
            conn.rollback()
            raise
        finally:
            records.use_db(DATABASES["twin"])


def _start_investigation(params, mark):
    """POST actions, action start-investigation: a named person confirms the start of the investigation of
    one case, on the open proposal. One ledger.decisions row and nothing else: no hold, no stop, no clock
    move, no lot list change, no agent started (starting agents is a separate call, wave 3)."""
    fields = {"run", "as_of", "request_id", "action", "target", "name", "role"}
    if (not isinstance(params, dict) or set(params) - {"proposal_id"} != fields
            or any(not isinstance(v, str) or not v.strip() or len(v) > 240
                   or any(ord(c) < 32 for c in v) for v in params.values())):
        raise APIError(400, "start-investigation uses exactly run, as_of, request_id, action, target (the case), "
                            "name and role; optional proposal_id.")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,48}", params["request_id"]):
        raise APIError(400, "request_id must be 1-48 letters, digits, _ or -.")
    at, case_id = _time(params["as_of"]), params["target"]
    if _playbook() is None:
        raise APIError(503, PLAYBOOK_UNREADABLE)
    path, ledger = _run_paths(params["run"])
    with closing(_connect(path, "rw")) as conn:
        conn.execute("ATTACH DATABASE ? AS ledger", (str(ledger),))
        try:
            conn.execute("BEGIN IMMEDIATE")
            _action_schema(conn)
            cursor = conn.execute("SELECT value FROM ledger.meta WHERE key='cursor'").fetchone()[0]
            duplicate = conn.execute("SELECT * FROM ledger.decisions WHERE request_id=?",
                                     (params["request_id"],)).fetchone()
            if duplicate:
                if json.loads(duplicate["request"]) != params or not _same_door(duplicate, mark):
                    raise APIError(409, "This confirmation was already used for a different decision.")
                conn.commit()                         # keeps a column or table added to an older ledger
                decision = next(d for d in _ledger_actions(conn, max(cursor, duplicate["decided_at"]),
                                                           "decisions", "ledger.")
                                if d["request_id"] == params["request_id"])
                return {"synthetic": True, "run": params["run"], "cursor": cursor, "as_of": at,
                        "data": {"duplicate": True, "decision": decision}}
            if at != cursor:
                raise APIError(409, "Decide at the current run clock. Refresh records first.")
            if not conn.execute("SELECT 1 FROM ledger.cases WHERE case_id=? AND opened_at<=?",
                                (case_id, at)).fetchone():
                raise APIError(409, "No case of this run with this id is open at this clock; there is no "
                                    "investigation to start.")
            done = conn.execute("SELECT name,role,decided_at FROM ledger.decisions WHERE action=? AND target=? "
                                "ORDER BY decided_at,rowid", (incident.START_ACTION, case_id)).fetchone()
            if done:
                raise APIError(409, "The start of the investigation of this case was already confirmed by %s (%s) "
                                    "at %s." % (done["name"], done["role"], done["decided_at"]))
            proposal = next((p for p in _ledger_actions(conn, at, "proposals", "ledger.")
                             if p["action"] == incident.START_ACTION and p["target"] == case_id), None)
            if proposal is None:
                raise APIError(409, "There is no proposal to start the investigation of this case: no procedure "
                                    "was pinned when the case opened.")
            if params.get("proposal_id") not in (None, proposal["proposal_id"]):
                raise APIError(409, "Proposal is no longer current or does not match the action.")
            _step_role("propose_start", params["role"])
            _insert(conn, "ledger.decisions", {
                "request_id": params["request_id"], "proposal_id": proposal["proposal_id"],
                "action": incident.START_ACTION, "target": case_id, "name": params["name"].strip(),
                "role": params["role"].strip(), "decided_at": at, "source_table": "ledger.proposals",
                "source_record_id": proposal["proposal_id"], "request": _json_text(params),
                "write_order": _next_order(conn, "ledger."), **mark})
            decision = next(d for d in _ledger_actions(conn, at, "decisions", "ledger.")
                            if d["request_id"] == params["request_id"])
            conn.commit()
            return {"synthetic": True, "run": params["run"], "cursor": at, "as_of": at,
                    "data": {"duplicate": False, "decision": decision}}
        except Exception:
            conn.rollback()
            raise


def _drafts_hash(conn, drafts, prefix="ledger."):
    """SHA-256 of the drafts' exact text: [[finding id, title, text], ...] in the order of their ids, as JSON."""
    rows = {r[0]: [r[0], r[1], r[2]] for r in conn.execute(
        "SELECT finding_id,title,text FROM " + prefix + "agent_findings WHERE finding_id IN (%s)"
        % ",".join("?" for _ in drafts), list(drafts))}
    return hashlib.sha256(_json_text([rows[d] for d in sorted(drafts)]).encode()).hexdigest()


def _approve_action(params, mark):
    """POST actions, action approve_action (wave 5B, AP-01 §4): a named person approves ONE kind of planned action
    of one case, on the exact drafts shown. One ledger.decisions row and nothing else: nothing is sent, no agent is
    started, the clock does not move.

    Body: run, as_of (the run's clock), request_id, action, target (the case), kind (one of the procedure's kinds of
    action), drafts (the ids of the drafts the page showed, every recipient's), name, role; signature (the
    request_id of the signature the action belongs to) for every kind but first_notice, which has none.
    Refused (409, fixed sentences) when the role is not one AP-01 allows for the kind, the action is not planned or
    no longer in force, it has no draft, its drafts are being written, it is already approved on these drafts, its
    drafts rest on titles alone (a run made by hand, review 2Q), or the drafts differ from those shown.
    The row keeps kind, signature, the draft ids and the SHA-256 of their text (column approval)."""
    if (not isinstance(params, dict) or not APPROVE_FIELDS <= set(params)
            or set(params) - APPROVE_FIELDS - {"signature"}
            or any(not isinstance(v, str) or not v.strip() or len(v) > 240 or any(ord(c) < 32 for c in v)
                   for k, v in params.items() if k != "drafts")
            or not isinstance(params["drafts"], list) or not 0 < len(params["drafts"]) <= APPROVE_DRAFTS_LIMIT
            or any(not isinstance(d, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,199}", d)
                   for d in params["drafts"])
            or len(set(params["drafts"])) != len(params["drafts"])):
        raise APIError(400, APPROVE_SHAPE)
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,48}", params["request_id"]):
        raise APIError(400, "request_id must be 1-48 letters, digits, _ or -.")
    procedure = _playbook()
    if procedure is None:
        raise APIError(503, PLAYBOOK_UNREADABLE)
    kinds = procedure["actions"]["kinds"]
    kind = params["kind"]
    if kind not in kinds:
        raise APIError(400, "kind must be one of: " + ", ".join(kinds) + ".")
    if ("signature" in params) == (kind == "first_notice"):
        raise APIError(400, APPROVE_SHAPE)
    approval = kinds[kind]["approval"]
    at, case_id, signature = _time(params["as_of"]), params["target"], params.get("signature")
    path, ledger = _run_paths(params["run"])
    with closing(_connect(path, "rw")) as conn:
        conn.execute("ATTACH DATABASE ? AS ledger", (str(ledger),))
        try:
            conn.execute("BEGIN IMMEDIATE")
            _action_schema(conn)
            cursor = conn.execute("SELECT value FROM ledger.meta WHERE key='cursor'").fetchone()[0]
            duplicate = conn.execute("SELECT * FROM ledger.decisions WHERE request_id=?",
                                     (params["request_id"],)).fetchone()
            if duplicate:
                if json.loads(duplicate["request"]) != params or not _same_door(duplicate, mark):
                    raise APIError(409, "This confirmation was already used for a different decision.")
                conn.commit()                         # keeps a column added to an older ledger
                decision = next(d for d in _ledger_actions(conn, max(cursor, duplicate["decided_at"]),
                                                           "decisions", "ledger.")
                                if d["request_id"] == params["request_id"])
                return {"synthetic": True, "run": params["run"], "cursor": cursor, "as_of": at,
                        "data": {"duplicate": True, "decision": decision}}
            if at != cursor:
                raise APIError(409, "Decide at the current run clock. Refresh records first.")
            _check_role(approval, params["role"])
            if not conn.execute("SELECT 1 FROM ledger.cases WHERE case_id=? AND opened_at<=?",
                                (case_id, at)).fetchone():
                raise APIError(409, "No case of this run with this id is open at this clock; there is nothing "
                                    "to approve.")
            conn.commit()                             # the schema; the state is read by a connection of its own
            with closing(_connect(ledger)) as read:
                found = _supervisor_cases(read, path, procedure, at, only=case_id)
            conn.execute("BEGIN IMMEDIATE")           # nothing else writes: every write holds WORK
            item = found[0] if found else {"next": None, "note": incident.STATE_FAULT_NOTE}
            if item["next"] is None:
                raise APIError(409, item["note"])
            row = next((r for r in item["next"]["planned"] if r["kind"] == kind and r["signature"] == signature),
                       None)
            if row is None:
                raise APIError(409, APPROVE_NOT_PLANNED)
            if row["state"] == "no_longer_in_force":
                raise APIError(409, APPROVE_NOT_IN_FORCE)
            if row["state"] == "approved":
                raise APIError(409, APPROVE_DONE % (row["approved"]["name"], row["approved"]["role"],
                                                    row["approved"]["at"]))
            if row["state"] == "being_drafted" and row["drafts"]:
                raise APIError(409, APPROVE_BEING_DRAFTED)
            if not row["drafts"]:
                raise APIError(409, APPROVE_NO_DRAFT)
            if row.get("basis") == "title":
                raise APIError(409, APPROVE_BY_HAND)
            if sorted(params["drafts"]) != sorted(row["drafts"]):
                raise APIError(409, APPROVE_CHANGED)
            drafts = sorted(row["drafts"])
            covered = {"kind": kind, "signature": signature, "drafts": drafts,
                       "drafts_hash": _drafts_hash(conn, drafts)}
            _insert(conn, "ledger.decisions", {
                "request_id": params["request_id"], "proposal_id": None, "action": APPROVE_ACTION,
                "target": case_id, "name": params["name"].strip(), "role": params["role"].strip(),
                "decided_at": at, "source_table": "ledger.agent_findings",
                "source_record_id": covered["drafts_hash"], "request": _json_text(params),
                "approval": _json_text(covered), "write_order": _next_order(conn, "ledger."), **mark})
            decision = next(d for d in _ledger_actions(conn, at, "decisions", "ledger.")
                            if d["request_id"] == params["request_id"])
            conn.commit()
            return {"synthetic": True, "run": params["run"], "cursor": at, "as_of": at,
                    "data": {"duplicate": False, "decision": decision}}
        except Exception:
            conn.rollback()
            raise
