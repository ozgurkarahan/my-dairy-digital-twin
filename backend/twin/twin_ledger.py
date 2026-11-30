"""twin_ledger (moved from twin_server.py, #142 step 9e)."""
from contextlib import closing
import hashlib
import json
import re
try:
    from . import twin_jobs as jobs
except ImportError:
    import twin_jobs as jobs
try:
    from . import twin_incident as incident
except ImportError:
    import twin_incident as incident
try:
    from .twin_state import APIError, _connect, _has_table, _json_text
except ImportError:
    from twin_state import APIError, _connect, _has_table, _json_text


# Lane G1: what a laboratory e-mail can say about a sample (the Quality Signal agent proposes
# one of these, a person confirms or corrects it).
INBOX_VERDICTS = ("detected", "not_detected", "presumptive")
# A person signs one scope version of a case (agents/twin_agents/recall_coordination.py, SIGN_*).
SIGN_SCOPE = "sign_scope"
# Wave 5B: one approval per kind of action (AP-01 §4), on the exact drafts shown. The fixed sentences of its refusals.
APPROVE_ACTION = incident.APPROVE_ACTION
APPROVAL_KEYS = ("kind", "signature", "drafts", "drafts_hash")
APPROVAL_NOT_IN_FORCE = "its signature is no longer in force"
DOOR_FIELDS = ("channel", "signed_in_as")
INBOX_SAMPLE = r"S-\d{2}-\d{4,}"
MATCH_FIELDS = {"message_id", "sample_id", "verdict", "sample_quote", "verdict_quote", "confidence",
                "reason", "conflicts", "candidates"}
NOT_CONFIRMED = "not yet confirmed by a person"
AGENT_SCALARS = ("agent_run_id", "agent", "case_id", "status", "runner", "provider", "model",
                 "input_tokens", "output_tokens", "cost", "cost_note", "wall_started",
                 "wall_seconds", "recorded_at")


def _action_schema(conn):
    conn.execute("CREATE TABLE IF NOT EXISTS ledger.proposals ("
                 "proposal_id TEXT PRIMARY KEY,case_id TEXT,action TEXT,target TEXT,"
                 "proposed_at TEXT,retired_at TEXT,reason TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS ledger.decisions ("
                 "request_id TEXT PRIMARY KEY,proposal_id TEXT UNIQUE,action TEXT,target TEXT,"
                 "name TEXT,role TEXT,decided_at TEXT,source_table TEXT,source_record_id TEXT,"
                 "request TEXT,step TEXT,scope_version TEXT,lots_signed TEXT)")
    # sign_scope (stage 10): a ledger made before it has no step, scope_version or lots_signed column.
    have = {r[1] for r in conn.execute("PRAGMA ledger.table_info(decisions)")}
    for column in ("step", "scope_version", "lots_signed"):
        if column not in have:
            conn.execute("ALTER TABLE ledger.decisions ADD COLUMN " + column + " TEXT")
    # Task 2M: the order in which the ledger wrote a decision, across decisions and agent runs (_next_order).
    # Not shown by any read; a row of an older ledger has none and is ordered by time (incident.order_numbers).
    if "write_order" not in have:
        conn.execute("ALTER TABLE ledger.decisions ADD COLUMN write_order INTEGER")
    # Wave 5B: what an approval of one kind of action covers (JSON: kind, signature, drafts, drafts_hash), written by
    # the server; null on every other decision. Not shown as such: the decisions read gives its keys (APPROVAL_KEYS).
    if "approval" not in have:
        conn.execute("ALTER TABLE ledger.decisions ADD COLUMN approval TEXT")
    # Wave 5b (#64): through which door a decision came, and who was signed in there. A row of before has null: "page".
    for column in DOOR_FIELDS:
        if column not in have:
            conn.execute("ALTER TABLE ledger.decisions ADD COLUMN " + column + " TEXT")
    # Task 2M: the procedure that applied to a case, written once when the case opens, never rewritten.
    conn.execute("CREATE TABLE IF NOT EXISTS ledger.procedure_pins (case_id TEXT PRIMARY KEY,pinned_at TEXT NOT NULL,"
                 "procedure TEXT NOT NULL,definition_hash TEXT NOT NULL,pin TEXT NOT NULL)")


def _ledger_actions(conn, at, kind, prefix=""):
    if not conn.execute("SELECT 1 FROM " + prefix +
                        "sqlite_master WHERE type='table' AND name=?", (kind,)).fetchone():
        return []
    if kind == "decisions":
        rows = [dict(r) for r in conn.execute(
            "SELECT rowid AS _seq,* FROM " + prefix +
            "decisions WHERE decided_at<=? ORDER BY decided_at,request_id", (at,))]
        return _signatures_in_force(conn, at, prefix, rows)
    # A proposal listed at a clock is not retired at that clock. A retirement written later (the
    # row is updated in place) is a later fact: it is not shown, so the same read gives the same answer.
    return [{**dict(r), "retired_at": None} for r in conn.execute(
        "SELECT p.* FROM " + prefix + "proposals p WHERE proposed_at<=? "
        "AND (retired_at IS NULL OR retired_at>?) AND NOT EXISTS (SELECT 1 FROM " +
        prefix + "decisions d WHERE d.proposal_id=p.proposal_id AND d.decided_at<=?) "
        "ORDER BY proposed_at,proposal_id", (at, at, at))]


SIGN_GROUPS = ("affected", "uncertain", "suspect")


def _signed_lots(snapshot):
    """The lot ids of each group of a case snapshot: what a signature is on."""
    scope = json.loads(snapshot["payload"]).get("scope") or {}
    return {k: sorted(scope.get(k) or []) for k in SIGN_GROUPS}


def _lots_mark(snapshot):
    """A mark of the lot lists only: a lot joining, leaving or moving group changes it; the clock,
    pack counts, holds and the trace do not."""
    return hashlib.sha256(_json_text(_signed_lots(snapshot)).encode()).hexdigest()[:16]


def _signed_record(case_id, snapshot):
    """What a signature points at: the case's snapshot (its time) and a mark of its lot lists. The
    signature stays in force while the case's lot lists keep that mark (_signatures_in_force)."""
    return "%s@%s#%s" % (case_id, snapshot["as_of"], _lots_mark(snapshot))


def _lots_changed_at(conn, case_id, since, at, mark, prefix):
    """The time of the first snapshot of the case at or after `since` (up to `at`) whose lot mark
    differs from `mark`; None if there is none."""
    for snap in conn.execute("SELECT as_of,payload FROM " + prefix + "snapshots WHERE case_id=? "
                             "AND as_of>=? AND as_of<=? ORDER BY as_of", (case_id, since, at)):
        if _lots_mark(snap) != mark:
            return snap["as_of"]
    return None


def _case_snapshot(conn, case_id, at, prefix=""):
    if not _has_table(conn, "snapshots", prefix):
        return None
    return conn.execute("SELECT as_of,payload FROM " + prefix + "snapshots WHERE case_id=? AND as_of<=? "
                        "ORDER BY as_of DESC LIMIT 1", (case_id, at)).fetchone()


def _signatures_in_force(conn, at, prefix, rows):
    """The decisions read: every row gets step, scope_version (null unless sign_scope) and in_force
    (null unless sign_scope). A signature is on a list of lots: it is in force at `at` when it is
    the latest signature of its case (decided_at, then the order written) and the case's lot lists
    at `at` have the mark stored with it, however often the clock moved since. A signature row also
    gets lots_signed (the count of each group at signing) and, when not in force,
    not_in_force_because (in plain words)."""
    latest = {}
    for r in rows:
        if r["action"] == SIGN_SCOPE:
            key = (r["decided_at"], r["_seq"])
            latest[r["target"]] = max(latest.get(r["target"], key), key)
    current = {case: _case_snapshot(conn, case, at, prefix) for case in latest}
    out = []
    for r in rows:
        row = _door_row({k: v for k, v in r.items()
                         if k not in ("request", "_seq", "lots_signed", "write_order", "approval")})
        row.setdefault("step", None)
        row.setdefault("scope_version", None)
        if r["action"] == APPROVE_ACTION:
            row.update({k: v for k, v in json.loads(r["approval"]).items() if k in APPROVAL_KEYS})
            row["in_force"] = None                 # set below, from its signature's (wave 5B)
            out.append(row)
            continue
        if r["action"] != SIGN_SCOPE:
            row["in_force"] = None
            out.append(row)
            continue
        snap, mark = current.get(r["target"]), (r["source_record_id"] or "").rpartition("#")[2]
        row["lots_signed"] = json.loads(r["lots_signed"]) if r.get("lots_signed") else None
        if (r["decided_at"], r["_seq"]) != latest[r["target"]]:
            row["in_force"], row["not_in_force_because"] = False, "a later signature replaces it"
        elif snap and _lots_mark(snap) == mark:
            row["in_force"] = True
        else:
            changed = _lots_changed_at(conn, r["target"], r["scope_version"] or "", at, mark, prefix)
            row["in_force"] = False
            row["not_in_force_because"] = ("the list of lots changed at %s" % changed if changed
                                           else "the case has no list of lots at this clock")
        out.append(row)
    # Wave 5B: an approval is in force while the signature its action belongs to is; the first notice's approval
    # needs no signature and stays in force.
    signed = {row["request_id"]: row["in_force"] for row in out if row["action"] == SIGN_SCOPE}
    for row in out:
        if row["action"] == APPROVE_ACTION:
            row["in_force"] = row["signature"] is None or bool(signed.get(row["signature"]))
            if not row["in_force"]:
                row["not_in_force_because"] = APPROVAL_NOT_IN_FORCE
    return out


def _ledger_cases(conn, as_of, prefix=""):
    def hold_row(row):
        out = {**dict(row), "t_recorded": row["placed_at"], "status": "hold"}
        for decision in _ledger_actions(conn, as_of, "decisions", prefix):
            if decision["target"] == row["lot_id"]:
                if decision["action"] in {"confirm-hold", "block"}:
                    out.update(confirmation="decided by a person", status="hold",
                               name=decision["name"], role=decision["role"])
                elif decision["action"] in {"lift-hold", "release"}:
                    out.update(confirmation="decided by a person", status="released",
                               name=decision["name"], role=decision["role"])
        return out

    cases = []
    for case in conn.execute(
            "SELECT * FROM " + prefix + "cases WHERE opened_at<=? ORDER BY case_id", (as_of,)):
        snapshot = conn.execute(
            "SELECT * FROM " + prefix + "snapshots WHERE case_id=? AND as_of<=? "
            "ORDER BY as_of DESC LIMIT 1", (case["case_id"], as_of)).fetchone()
        if snapshot:
            payload = json.loads(snapshot["payload"])
            payload["holds"] = [hold_row(row) for row in payload["holds"]]
            cases.append({**dict(case), "trigger_id": case["sample_id"],
                          "t_recorded": case["opened_at"], "snapshot_at": snapshot["as_of"],
                          **payload})
    holds = [hold_row(r) for r in conn.execute(
        "SELECT * FROM " + prefix + "holds WHERE placed_at<=? ORDER BY lot_id", (as_of,))]
    return {"cases": cases, "holds": holds}


def _inbox_matches(conn, at, prefix=""):
    """message_id -> the matches agents proposed for it up to the clock, oldest first."""
    out = {}
    if _has_table(conn, "inbox_matches", prefix):
        for row in conn.execute("SELECT * FROM " + prefix + "inbox_matches WHERE recorded_at<=? "
                                "ORDER BY recorded_at,rowid", (at,)):
            match = json.loads(row["match"])
            out.setdefault(row["message_id"], []).append({
                "by": "agent " + row["agent"], "mark": "proposed by an agent",
                "agent_run_id": row["agent_run_id"], "finding_id": row["finding_id"],
                "proposed_at": row["recorded_at"],
                **{k: match[k] for k in sorted(MATCH_FIELDS - {"message_id"})}})
    return out


def _inbox_decisions(conn, at, prefix=""):
    """message_id -> the person's confirmation or correction, when decided at or before the clock."""
    out = {}
    if _has_table(conn, "decisions", prefix):
        for row in conn.execute("SELECT * FROM " + prefix + "decisions WHERE action='confirm_match' "
                                "AND decided_at<=? ORDER BY decided_at,request_id", (at,)):
            request = json.loads(row["request"])
            out[row["target"]] = _door_row({
                "mark": "decided by a person", "name": row["name"], "role": row["role"],
                "decided_at": row["decided_at"], "request_id": row["request_id"],
                "sample_id": request["sample"], "verdict": request["verdict"],
                "source_table": row["source_table"], "source_record_id": row["source_record_id"],
                **{k: row[k] for k in DOOR_FIELDS if k in row.keys()}})
    return out


def _match_outcome(proposal, sample, verdict):
    """What the person did with what the agent had proposed when the person decided."""
    if proposal is None:
        return "matched by a person"          # no agent had looked at the e-mail
    if (proposal["sample_id"], proposal["verdict"]) == (sample, verdict):
        return "confirmed"
    return "corrected"


def _inbox_decision(conn, message_id, at, prefix=""):
    """One e-mail's decision with its outcome against the agent's proposal of that moment."""
    decision = _inbox_decisions(conn, at, prefix)[message_id]
    before = [p for p in _inbox_matches(conn, at, prefix).get(message_id, [])
              if p["proposed_at"] <= decision["decided_at"]]
    decision["outcome"] = _match_outcome(before[-1] if before else None,
                                         decision["sample_id"], decision["verdict"])
    return decision


POSITIVE_WORDS = ("detected", "positive", "presumptive", "isolated", "found", "present", "pos")
NEGATION_WORDS = ("not", "no", "non", "none", "never", "nothing", "without", "neither", "nor")
LISTERIA_WORD = r"(?:listeria|monocytogenes|l\.?\s?mono\w*)"


def _reads_positive(email):
    """The e-mail's own words report a positive (review 4D, F3). The text is normalised first: NFKC, Unicode
    format characters (category Cf, such as a zero-width space inside "detected") dropped, any case. Then
    it is positive when a clause holds one of POSITIVE_WORDS as a whole word that no negation word stands
    before within three words of the same clause ("not detected", "no Listeria found", "was not found",
    "not yet confirmed" do not count; "absent" and "negative" are no positive words; "no" before a number,
    as in "sample no 12", is no negation), or when a "+" stands beside a Listeria word ("Listeria +",
    "L. monocytogenes: (+)", "(+) Listeria" at the start of a clause; not "Listeria + Salmonella"). Clauses
    end at . , ; : ! ? and line breaks. It errs on the side of the alert: "found" or "present" in another
    sense also raise it. Not covered: look-alike letters of other alphabets, and other languages."""
    import unicodedata
    text = "".join(c for c in unicodedata.normalize("NFKC", email) if unicodedata.category(c) != "Cf").lower()
    text = re.sub(r"n['’]t\b", " not", text)               # wasn't, isn't -> was not, is not
    text = re.sub(r"\b(spp|sp|subsp|l|approx|ca)\.", r"\1", text)   # the dot of an abbreviation ends no clause
    if (re.search(LISTERIA_WORD + r"\.?[\s:=(]{0,3}\+(?!\s*[^\W\d_])", text)
            or re.search(r"(?:^|[\n(:;,=])\s*\(?\+\)?\s*" + LISTERIA_WORD, text)):
        return True
    for clause in re.split(r"[.,;:!?\n\r]", text):
        words = re.findall(r"\w+", clause)
        for index, word in enumerate(words):
            if word not in POSITIVE_WORDS:
                continue
            start = max(0, index - 3)
            if not any(w in NEGATION_WORDS and not (w == "no" and j + 1 < len(words) and words[j + 1].isdigit())
                       for j, w in enumerate(words[start:index], start)):
                return True
    return False


def _mail_failures(conn, at):
    """Review 4D, F1: message_id -> the readings of that e-mail by an agent that left no proposal, up to the clock,
    counted from the ledger alone (so the count survives a restart of the server): every quality-signal run about it
    with no finding (a failed record, or a completed one without a match), plus every row of mail_attempts that
    names no run (a reading of the mail check that left no record at all: no_record, too_long; see _mail_attempt).
    A row that names a run is that run's reading: counted once, through the run."""
    out = {}
    if _has_table(conn, "agent_runs") and _has_table(conn, "agent_findings"):
        for row in conn.execute("SELECT case_id FROM agent_runs r WHERE agent='quality-signal' AND recorded_at<=? AND "
                                "NOT EXISTS (SELECT 1 FROM agent_findings f WHERE f.agent_run_id=r.agent_run_id)", (at,)):
            out[row[0]] = out.get(row[0], 0) + 1
    if _has_table(conn, "mail_attempts"):
        for row in conn.execute("SELECT message_id FROM mail_attempts WHERE recorded_at<=? AND agent_run_id IS NULL",
                                (at,)):
            out[row[0]] = out.get(row[0], 0) + 1
    return out


UNREADABLE_TEXT = "The agent could not read this e-mail. Match it by hand."
TEXT_ONLY_ALERT = ("This e-mail's own words report a positive result. No agent has matched it and no person has "
                   "confirmed it. No case is opened and no stock is held until a person confirms.")


def _inbox(path, ledger, at):
    """GET inbox: the run's e-mails received at or before the clock, each with its state."""
    with closing(_connect(path)) as conn:
        mails = ([dict(r) for r in conn.execute(
            "SELECT message_id,received_at,email FROM lab_inbox WHERE received_at<=? "
            "ORDER BY received_at,message_id", (at,))] if _has_table(conn, "lab_inbox") else [])
    with closing(_connect(ledger)) as conn:
        matches, decisions = _inbox_matches(conn, at), _inbox_decisions(conn, at)
        failures = _mail_failures(conn, at)
    for mail in mails:
        proposed = matches.get(mail["message_id"], [])
        decision = decisions.get(mail["message_id"])
        proposal = proposed[-1] if proposed else None
        failed = failures.get(mail["message_id"], 0)
        alert = None
        if decision:
            before = [p for p in proposed if p["proposed_at"] <= decision["decided_at"]]
            proposal = before[-1] if before else None
            decision["outcome"] = _match_outcome(proposal, decision["sample_id"], decision["verdict"])
            state = "corrected" if decision["outcome"] == "corrected" else "confirmed"
            text = "%s by %s (%s) at %s: sample %s, %s" % (
                "Corrected" if state == "corrected" else "Confirmed", decision["name"], decision["role"],
                decision["decided_at"], decision["sample_id"], decision["verdict"])
        elif proposal is None and failed >= jobs.MAIL_TRIES:
            # Review 4D, F1: read MAIL_TRIES times with no proposal: left to a person, out of the mail check.
            state, text = "unreadable", UNREADABLE_TEXT
        elif proposal is None:
            state, text = "waiting", "Waiting for a match"
        elif proposal["sample_id"] is None:
            state, text = "no_match", "No match proposed by %s: no waiting sample fits" % proposal["by"]
        else:
            state = "proposed"
            text = "Match proposed by %s: sample %s, %s; %s" % (
                proposal["by"], proposal["sample_id"], proposal["verdict"], NOT_CONFIRMED)
        by_agent = bool(proposal) and proposal["verdict"] != "not_detected"
        by_text = _reads_positive(mail["email"])
        if not decision and not proposal and by_text:
            # Review 4D, F3: a waiting or unreadable e-mail whose own words report a positive is shown at once too.
            alert = {"verdict": None, "sample_id": None, "received_at": mail["received_at"], "proposed_at": None,
                     "raised_by": "e-mail text", "text": TEXT_ONLY_ALERT}
        elif not decision and (by_agent or by_text):
            # Safeguard (a): a positive nobody confirmed yet is shown at once, with its time. The
            # e-mail's own words count too (security review M2): text in the e-mail can make the
            # agent say "not detected", so the e-mail's positive words (_reads_positive) keep it shown.
            alert = {"verdict": proposal["verdict"], "sample_id": proposal["sample_id"],
                     "received_at": mail["received_at"], "proposed_at": proposal["proposed_at"],
                     "raised_by": ("agent and e-mail text" if by_agent and by_text
                                   else "agent" if by_agent else "e-mail text"),
                     "text": ("Positive result read by an agent, " if by_agent else
                              "The e-mail's text reads as positive (a word such as detected, found or positive) "
                              "although the agent proposed not detected; ") + NOT_CONFIRMED +
                             ". No case is opened and no stock is held until a person confirms."}
        mail.update(state=state, state_text=text, proposal=proposal, decision=decision,
                    unconfirmed_positive=alert, failed_attempts=failed)
    return mails


def _door_row(row):
    """A decision as read (wave 5b): channel and signed_in_as always there; a row of before (no column, or null) reads
    as "page", with no one signed in."""
    row["channel"] = row.get("channel") or "page"
    row["signed_in_as"] = row.get("signed_in_as") if row["channel"] != "page" else None
    return row


def _agent_fields(value, fields, what):
    if not isinstance(value, dict):
        raise APIError(400, what + " must be a JSON object.")
    unknown, missing = sorted(set(value) - fields), sorted(fields - set(value))
    if unknown or missing:
        raise APIError(400, (what + ": " + "; ".join(part for part in (
            "unknown field(s) " + ", ".join(unknown) if unknown else "",
            "missing field(s) " + ", ".join(missing) if missing else "") if part))[:300] + ".")


def _agent_text(value, field, limit, line=True, empty=False, null=False):
    if value is None and null:
        return None
    if (not isinstance(value, str) or len(value) > limit or (not empty and not value.strip())
            or "\x00" in value or (line and any(ord(c) < 32 or ord(c) == 127 for c in value))):
        raise APIError(400, "%s must be %stext of at most %d characters%s%s." % (
            field, "" if empty else "nonempty ", limit, " on one line" if line else "",
            ", or null" if null else ""))
    return value


def _agent_number(value, field, limit, integer=False, null=False):
    # The range test also refuses NaN and infinity (json reads them).
    if value is None and null:
        return None
    if (isinstance(value, bool) or not isinstance(value, int if integer else (int, float))
            or not 0 <= value <= limit):
        raise APIError(400, "%s must be a %snumber from 0 to %d%s." % (
            field, "whole " if integer else "", limit, ", or null" if null else ""))
    return value


def _agent_list(value, field, limit):
    if not isinstance(value, list) or len(value) > limit:
        raise APIError(400, "%s must be a list of at most %d items." % (field, limit))
    return value


def _ledger_agent_runs(conn, at, run_id=None):
    """Agent runs recorded at or before the clock. The list leaves out the large
    texts (system, prompt, answer, tool answers); one run by id is whole."""
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='agent_runs'").fetchone():
        rows = []
    elif run_id is None:
        rows = conn.execute("SELECT * FROM agent_runs WHERE recorded_at<=? "
                            "ORDER BY recorded_at,rowid", (at,)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM agent_runs WHERE recorded_at<=? AND agent_run_id=?",
                            (at, run_id)).fetchall()
    out = []
    matches = ({r["finding_id"]: json.loads(r["match"]) for r in conn.execute("SELECT * FROM inbox_matches")}
               if _has_table(conn, "inbox_matches") else {})
    for row in rows:
        item = {k: row[k] for k in AGENT_SCALARS}
        item["refused"] = json.loads(row["refused"])
        item["findings"] = [{**dict(f), "lots": json.loads(f["lots"]), "evidence": json.loads(f["evidence"]),
                             **({"match": matches[f["finding_id"]]} if f["finding_id"] in matches else {})}
                            for f in conn.execute("SELECT * FROM agent_findings WHERE agent_run_id=? "
                                                  "ORDER BY finding_id", (row["agent_run_id"],))]
        calls = conn.execute("SELECT * FROM agent_tool_calls WHERE agent_run_id=? ORDER BY seq",
                             (row["agent_run_id"],)).fetchall()
        item["tool_calls"] = [{"seq": c["seq"], "tool": c["tool"], "args": json.loads(c["args"]),
                               "answer_chars": c["answer_chars"],
                               **({"answer": c["answer"]} if run_id is not None else {})}
                              for c in calls]
        if run_id is not None:
            item.update(system=row["system"], prompt=row["prompt"], answer=row["answer"])
        out.append(item)
    if run_id is None:
        return out
    if not out:
        raise APIError(404, "No agent run with this id is recorded in this run at this clock.")
    return out[0]
