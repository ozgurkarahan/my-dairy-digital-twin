"""twin_agent_runs (moved from twin_server.py, #142 step 9h)."""
from contextlib import closing
from datetime import datetime
import re
try:
    from . import twin_paths as paths  # noqa: F401  (query_records is found through twin_paths)
except ImportError:
    import twin_paths as paths  # noqa: F401
import query_records as records
try:
    from . import twin_jobs as jobs
except ImportError:
    import twin_jobs as jobs
try:
    from .twin_state import APIError, DATABASES, _connect, _has_table, _insert, _json_text, _next_order, _pending, _run_cursor, _run_paths, _time
except ImportError:
    from twin_state import APIError, DATABASES, _connect, _has_table, _insert, _json_text, _next_order, _pending, _run_cursor, _run_paths, _time
try:
    from .twin_ledger import AGENT_SCALARS, INBOX_SAMPLE, INBOX_VERDICTS, MATCH_FIELDS, POSITIVE_WORDS, _agent_fields, _agent_list, _agent_number, _agent_text, _reads_positive
except ImportError:
    from twin_ledger import AGENT_SCALARS, INBOX_SAMPLE, INBOX_VERDICTS, MATCH_FIELDS, POSITIVE_WORDS, _agent_fields, _agent_list, _agent_number, _agent_text, _reads_positive


AGENT_NAMES = {"lot-scoping", "quality-signal", "root-cause", "chat", "regulatory-notification",
               "recall-coordination"}
AGENT_RUNS_LIMIT = 200               # agent runs recorded in one run's ledger (a record may be 4 MB)
# The harness (agents/twin_agents/harness.py) reads these three limits from here, so that it never
# hands a model a reading the ledger could not keep.
AGENT_TOOL_ANSWER_LIMIT = 300000     # characters of one tool answer in a recorded run
AGENT_TOOL_CALLS_LIMIT = 60          # tool calls in a recorded run
AGENT_RUN_FIELDS = {
    "agent_run_id", "agent", "case_id", "status", "runner", "provider", "model",
    "system", "prompt", "answer", "input_tokens", "output_tokens", "cost", "cost_note",
    "wall_started", "wall_seconds", "tool_calls", "refused", "findings"}


def _quoted(quote, email):
    """The quoted words are in the e-mail, letter for letter; only line breaks and runs of
    spaces are read as one space (a lab's e-mail wraps its lines)."""
    words = " ".join(str(quote or "").split())
    return bool(words) and words in " ".join(email.split())


def _agent_schema(conn):
    """Stage 7 tables, created on the first agent run a ledger records. Older
    ledgers without them read as having no agent runs."""
    conn.execute("CREATE TABLE IF NOT EXISTS agent_runs ("
                 "agent_run_id TEXT PRIMARY KEY,agent TEXT,case_id TEXT,status TEXT,runner TEXT,"
                 "provider TEXT,model TEXT,system TEXT,prompt TEXT,answer TEXT,"
                 "input_tokens INTEGER,output_tokens INTEGER,cost,cost_note TEXT,"
                 "wall_started TEXT,wall_seconds,refused TEXT,recorded_at TEXT,request TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS agent_tool_calls ("
                 "agent_run_id TEXT,seq INTEGER,tool TEXT,args TEXT,answer TEXT,"
                 "answer_chars INTEGER,PRIMARY KEY(agent_run_id,seq))")
    conn.execute("CREATE TABLE IF NOT EXISTS agent_findings ("
                 "finding_id TEXT PRIMARY KEY,agent_run_id TEXT,case_id TEXT,kind TEXT,"
                 "title TEXT,text TEXT,lots TEXT,evidence TEXT,proposed_change TEXT,recorded_at TEXT)")
    # Task 2M: the write order (see _next_order); an agent_runs table of an older ledger gets the column here.
    if "write_order" not in {r[1] for r in conn.execute("PRAGMA table_info(agent_runs)")}:
        conn.execute("ALTER TABLE agent_runs ADD COLUMN write_order INTEGER")


def _agent_match(match, name, kind, message_id):
    """Lane G1: the match a quality-signal finding carries (shape only; the e-mail is checked
    where the run is known, in _record_agent_run)."""
    _agent_fields(match, MATCH_FIELDS, name)
    if match["message_id"] != message_id:
        raise APIError(400, name + ".message_id must be the run's case_id (the inbox message).")
    if match["verdict"] not in INBOX_VERDICTS:
        raise APIError(400, name + ".verdict must be detected, not_detected or presumptive.")
    sample = match["sample_id"]
    if sample is not None and (not isinstance(sample, str) or not re.fullmatch(INBOX_SAMPLE, sample)):
        raise APIError(400, name + ".sample_id must be a sample ID such as S-26-1159, or null for no match.")
    if (kind == "proposal") != (sample is not None):
        raise APIError(400, name + ": a proposal names a sample; a finding (no match) has sample_id null.")
    _agent_text(match["verdict_quote"], name + ".verdict_quote", 500, line=False)
    _agent_text(match["sample_quote"], name + ".sample_quote", 500, line=False, null=sample is None)
    if match["confidence"] not in ("high", "medium", "low"):
        raise APIError(400, name + ".confidence must be high, medium or low.")
    _agent_text(match["reason"], name + ".reason", 1000, line=False)
    for text in _agent_list(match["conflicts"], name + ".conflicts", 10):
        _agent_text(text, name + ".conflicts", 500, line=False)
    for item in _agent_list(match["candidates"], name + ".candidates", 10):
        _agent_fields(item, {"sample_id", "why_not"}, name + ".candidates")
        if not isinstance(item["sample_id"], str) or not re.fullmatch(INBOX_SAMPLE, item["sample_id"]):
            raise APIError(400, name + ".candidates sample_id must be a sample ID.")
        _agent_text(item["why_not"], name + ".candidates.why_not", 500, line=False)


# Issue #121 (review 4D, F2): the sample and the result a quality-signal match names must be tied to the e-mail's own
# words, not only quoted from it. One copy, used by the server (_check_match_record) and by the Supervisor
# (agents/twin_agents/quality_signal.py, to_findings, which imports this module as the harness does).
MAIL_SAMPLE_NUMBER = re.compile(r"(?<![A-Za-z0-9-])S-[0-9]{2}-[0-9]{4,}(?![0-9])", re.ASCII | re.IGNORECASE)
NEGATIVE_RESULT_WORDS = ("negative", "neg", "absent", "undetected", "not_detected")
EQUIPMENT_WORDS = {"SL": "slicer", "GR": "grater", "LN": "line", "HALL": "hall"}   # as in quality_signal.SYSTEM
MONTH_NAMES = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
               "november", "december")
TIE_NUMBER = "the e-mail gives one or more sample numbers and the proposed sample is not one of them"
TIE_RECORD = ("the words quoted for the sample hold no value of the proposed sample's record (its equipment code or "
              "name, its lot or its sampling date)")
TIE_POSITIVE = "the words quoted for the verdict do not read as a positive result"
TIE_NEGATIVE = "the words quoted for the verdict do not read as not detected (a negative wording, and no positive one)"


def _mail_plain(text):
    """The text as the word tests read it (the same normalisation as _reads_positive): NFKC, Unicode format
    characters dropped, lower case, runs of white space as one space."""
    import unicodedata
    text = "".join(c for c in unicodedata.normalize("NFKC", str(text or "")) if unicodedata.category(c) != "Cf")
    return " ".join(text.lower().split())


def _mail_sample_numbers(email):
    """The dairy's sample numbers the e-mail gives (ASCII S-NN-NNNN..., any case, read after _mail_plain so that a
    zero-width or full-width character does not hide one), in upper case."""
    return {n.upper() for n in MAIL_SAMPLE_NUMBER.findall(_mail_plain(email))}


def _record_value_patterns(sample):
    """The values of one sample's record that tie a quote to it, as patterns on _mail_plain text:
    - the equipment code, its letters and its number or letter with a hyphen, a space or nothing between
      (SL-3: "sl-3", "sl 3", "sl3"), and its name from EQUIPMENT_WORDS ("slicer 3", "slicer no. 3", "hall a");
    - the lot as one word ("l263053a");
    - the sampling date (from t_taken) as a laboratory writes it: "2026-11-01" (also "2026-11-01T10:30"); "01.11.2026", "1.11.2026",
      "01/11/2026", "1-11-26" (day first); "1 November 2026", "1st of November", "1 Nov 2026", "1 November"
      (a year, when one follows, must be the right one); "November 1, 2026", "Nov 1".
    The site alone (blade, drum, frame, drain 1) is not a value here: the same words name a place on many machines.
    Every number is bounded: "slicer 3" is not "slicer 31", "1 November" is not "11 November"."""
    patterns = []
    equipment = sample.get("equipment")
    if equipment:
        parts = re.fullmatch(r"([A-Za-z]+)-?([A-Za-z0-9]+)", equipment)
        if parts:
            head, tail = parts.group(1).lower(), parts.group(2).lower()
            patterns.append(r"\b%s[-\s]?%s\b" % (head, tail))
            name = EQUIPMENT_WORDS.get(parts.group(1).upper())
            if name:
                patterns.append(r"\b%s\s?(?:no\.?\s?|nr\.?\s?|#\s?)?%s\b" % (name, tail))
        else:
            patterns.append(r"(?<!\w)%s(?!\w)" % re.escape(equipment.lower()))
    if sample.get("lot_id"):
        patterns.append(r"(?<!\w)%s(?!\w)" % re.escape(sample["lot_id"].lower()))
    taken = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", str(sample.get("t_taken") or "")[:10])
    if taken:
        year, month, day = (int(x) for x in taken.groups())
        d = r"(?<!\d)0?%d(?!\d)" % day
        m = r"(?<!\d)0?%d(?!\d)" % month
        word = r"(?:%s|%s\b\.?)" % (MONTH_NAMES[month - 1], MONTH_NAMES[month - 1][:3])
        right_year = r"(?:,?\s%d\b|(?!,?\s\d{4}))" % year
        patterns += [r"(?<!\d)%04d-%02d-%02d(?!\d)" % (year, month, day),
                     r"(?<![\d./-])%s[./-]%s[./-](?:%d|%02d)(?![\d])" % (d, m, year, year % 100),
                     r"%s(?:st|nd|rd|th)?\.?\s(?:of\s)?%s%s" % (d, word, right_year),
                     r"\b%s\s%s(?:st|nd|rd|th)?%s" % (word, d, right_year)]
    return patterns


def _match_tie_problems(match, email, sample):
    """Issue #121: the reasons (fixed sentences, TIE_*) why a quality-signal match is not tied to its e-mail; empty
    when it is. match: the finding's match (sample_id, sample_quote, verdict, verdict_quote); sample: the proposed
    sample's waiting record (equipment, lot_id, t_taken), None for "no match". The quotes are already known to be
    the e-mail's words (_quoted); these rules decide whether those words say what the match says.
    (a) When the e-mail gives one or more of the dairy's sample numbers (_mail_sample_numbers), the proposed sample
        must be one of them (TIE_NUMBER).
    (b) When it gives none, sample_quote must hold at least one value of the proposed sample's record
        (_record_value_patterns: equipment code or name, lot, sampling date), in any case (TIE_RECORD). This ties the
        quote to the sample, not to one sample only: "slicer 3" fits every swab of slicer 3; the person decides.
    (c) verdict_quote must agree with the verdict. detected or presumptive: it reads positive by _reads_positive's
        rule (TIE_POSITIVE). not_detected: it does not read positive, and it holds a negative wording: one of
        NEGATIVE_RESULT_WORDS, or one of POSITIVE_WORDS, which in a quote that does not read positive stands negated
        ("not detected", "not found", "not isolated", "no Listeria present") (TIE_NEGATIVE).
    "No match" (sample_id null): (a) and (b) do not apply, (c) does, because the finding still states the result
    and raises or lowers the alert. Not covered: words of another language, a negative wording such as "no growth"."""
    problems = []
    if match["sample_id"] is not None:
        numbers = _mail_sample_numbers(email)
        if numbers:
            if match["sample_id"] not in numbers:
                problems.append(TIE_NUMBER)
        elif not (sample and any(re.search(p, _mail_plain(match["sample_quote"]))
                                 for p in _record_value_patterns(sample))):
            problems.append(TIE_RECORD)
    quote = match["verdict_quote"]
    if match["verdict"] in ("detected", "presumptive"):
        if not _reads_positive(quote):
            problems.append(TIE_POSITIVE)
    elif match["verdict"] == "not_detected":
        words = re.findall(r"\w+", _mail_plain(quote))
        if _reads_positive(quote) or not any(w in POSITIVE_WORDS or w in NEGATIVE_RESULT_WORDS for w in words):
            problems.append(TIE_NEGATIVE)
    return problems


def _waiting_records(path, at):
    """sample_id -> record of every sample waiting for a result in this run at this clock, as confirm_match decides
    it (_pending, and not already given through the old intake)."""
    records.use_db(path)
    try:
        waiting = {s["sample_id"]: s for s in _pending(at)}
    finally:
        records.use_db(DATABASES["twin"])
    with closing(_connect(path)) as run:
        if _has_table(run, "intake_inbox"):
            for row in run.execute("SELECT sample_id FROM intake_inbox"):
                waiting.pop(row[0], None)
    return waiting


def _check_match_record(path, conn, record, at):
    """Lane G1: a quality-signal run is about one e-mail of this run's inbox, not about a case. Each match must quote
    the e-mail word for word, name a sample waiting at this clock (issue #121, d), and be tied to the e-mail's words
    (_match_tie_problems, issue #121, a to c)."""
    with closing(_connect(path)) as run:
        mail = (run.execute("SELECT email FROM lab_inbox WHERE message_id=? AND received_at<=?",
                            (record["case_id"], at)).fetchone() if _has_table(run, "lab_inbox") else None)
    if not mail:
        raise APIError(409, "For quality-signal, case_id is the inbox message the run is about; "
                            "it is not an e-mail in this run's inbox at this clock.")
    if _has_table(conn, "decisions") and conn.execute(
            "SELECT 1 FROM decisions WHERE action='confirm_match' AND target=?", (record["case_id"],)).fetchone():
        raise APIError(409, "This e-mail's match was already decided by a person.")
    for finding in record["findings"]:
        match = finding["match"]
        for field in ("verdict_quote", "sample_quote"):
            if match[field] is not None and not _quoted(match[field], mail["email"]):
                raise APIError(400, "match.%s is not in the e-mail, word for word." % field)
        sample = None
        if match["sample_id"] is not None:
            sample = _waiting_records(path, at).get(match["sample_id"])
            if sample is None:
                raise APIError(409, "match.sample_id %s is not waiting for a result at this clock." % match["sample_id"])
        problems = _match_tie_problems(match, mail["email"], sample)
        if problems:
            raise APIError(400, "The match is not tied to the e-mail: %s." % problems[0])


def _agent_record(record):
    """The record of one agent run, checked strictly against agents/README.md."""
    _agent_fields(record, AGENT_RUN_FIELDS, "agent_run")
    if (not isinstance(record["agent_run_id"], str)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,159}", record["agent_run_id"])):
        raise APIError(400, "agent_run_id must be 1-160 letters, digits, _ . : / or -, "
                            "starting with a letter or digit.")
    if not isinstance(record["agent"], str) or record["agent"] not in AGENT_NAMES:
        raise APIError(400, "agent must be one of " + ", ".join(sorted(AGENT_NAMES)) + ".")
    _agent_text(record["case_id"], "case_id", 120)
    if record["status"] not in ("completed", "failed"):
        raise APIError(400, "status must be completed or failed.")
    for field in ("runner", "provider", "model"):
        _agent_text(record[field], field, 200)
    _agent_text(record["system"], "system", 100000, line=False)
    _agent_text(record["prompt"], "prompt", 100000, line=False)
    _agent_text(record["answer"], "answer", 300000, line=False, empty=True)
    for field in ("input_tokens", "output_tokens"):
        _agent_number(record[field], field, 10 ** 12, integer=True, null=True)
    _agent_number(record["cost"], "cost", 10 ** 9, null=True)
    _agent_text(record["cost_note"], "cost_note", 500, null=True)
    if record["cost"] is None and record["cost_note"] is None:
        raise APIError(400, "cost_note must say why cost is null.")
    started = _agent_text(record["wall_started"], "wall_started", 40)
    try:
        timezone = datetime.fromisoformat(started).tzinfo
    except ValueError:
        timezone = None
    if timezone is None:
        raise APIError(400, "wall_started must be an ISO 8601 real time with a time zone, "
                            "for example 2026-11-15T22:10:03Z.")
    _agent_number(record["wall_seconds"], "wall_seconds", 10 ** 7)
    seqs = set()
    for index, call in enumerate(_agent_list(record["tool_calls"], "tool_calls", AGENT_TOOL_CALLS_LIMIT), 1):
        _agent_fields(call, {"seq", "tool", "args", "answer"}, "tool_calls[%d]" % index)
        if isinstance(call["seq"], bool) or not isinstance(call["seq"], int) or call["seq"] != index:
            raise APIError(400, "tool_calls seq must be 1, 2, 3 ... in order, without gaps.")
        if not isinstance(call["tool"], str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", call["tool"]):
            raise APIError(400, "tool_calls[%d].tool must be 1-80 letters, digits, _ . or -." % index)
        if not isinstance(call["args"], dict) or len(_json_text(call["args"])) > 20000:
            raise APIError(400, "tool_calls[%d].args must be a JSON object of at most 20000 "
                                "characters." % index)
        _agent_text(call["answer"], "tool_calls[%d].answer" % index, AGENT_TOOL_ANSWER_LIMIT, line=False,
                    empty=True)
        seqs.add(index)
    if len(_json_text(_agent_list(record["refused"], "refused", 60))) > 100000:
        raise APIError(400, "refused must be at most 100000 characters as JSON.")
    findings = _agent_list(record["findings"], "findings", 30)
    if record["status"] == "failed" and findings:
        raise APIError(400, "A failed run has no findings; its error goes in answer.")
    matching = record["agent"] == "quality-signal"
    if matching and len(findings) > 1:
        raise APIError(400, "A quality-signal run is about one e-mail: at most one finding.")
    for index, finding in enumerate(findings, 1):
        name = "findings[%d]" % index
        _agent_fields(finding, {"kind", "title", "text", "lots", "evidence", "proposed_change"}
                      | ({"match"} if matching else set()), name)
        if matching:
            _agent_match(finding["match"], name + ".match", finding["kind"], record["case_id"])
        if finding["kind"] not in ("finding", "proposal"):
            raise APIError(400, name + ".kind must be finding or proposal.")
        _agent_text(finding["title"], name + ".title", 200)
        _agent_text(finding["text"], name + ".text", 2000, line=False)
        for lot in _agent_list(finding["lots"], name + ".lots", 500):
            if not isinstance(lot, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_./-]{0,47}", lot):
                raise APIError(400, name + ".lots must be a list of lot IDs (1-48 letters, digits, "
                                           "_ . / or -).")
        evidence = _agent_list(finding["evidence"], name + ".evidence", 30)
        if not evidence:
            raise APIError(400, name + " has no evidence: every finding names the tool calls "
                                       "it rests on.")
        for item in evidence:
            _agent_fields(item, {"seq", "record"}, name + ".evidence")
            if isinstance(item["seq"], bool) or not isinstance(item["seq"], int) or item["seq"] not in seqs:
                raise APIError(400, name + ".evidence seq must be the seq of a tool call in this run.")
            _agent_text(item["record"], name + ".evidence.record", 1000, line=False)
        if finding["kind"] == "proposal":
            _agent_text(finding["proposed_change"], name + ".proposed_change", 1000)
        elif finding["proposed_change"] is not None:
            raise APIError(400, name + ".proposed_change must be null for a finding.")
    return record


def _tie_to_step(conn, run_id, case_id, agent):
    """Review 3F, F1: the run came back with the running chain step's secret. Keep the tie in the ledger, in
    the run's own transaction (so it obeys the as-of rule and survives a restart): the run's id and the write
    order of the step_started row of that step (the latest of this case and agent: the step running now).
    The secret itself is not kept."""
    if not _has_table(conn, "supervisor_log"):
        return
    row = conn.execute("SELECT write_order FROM supervisor_log WHERE case_id=? AND agent=? AND event='step_started' "
                       "ORDER BY write_order DESC LIMIT 1", (case_id, agent)).fetchone()
    if row is not None:
        conn.execute("CREATE TABLE IF NOT EXISTS supervisor_ties (agent_run_id TEXT PRIMARY KEY,"
                     "step_order INTEGER NOT NULL)")
        _insert(conn, "supervisor_ties", {"agent_run_id": run_id, "step_order": row[0]})


def _record_agent_run(params):
    """Stage 7: store the whole record of one agent run in the run's ledger.
    Nothing else changes: no scope, hold, proposal, decision, cursor or plant step."""
    if not isinstance(params, dict) or set(params) - {"step_token"} != {"run", "as_of", "agent_run"}:
        raise APIError(400, "Use exactly run, as_of and agent_run (and step_token, sent only by a chain's step).")
    # Review 3F, F1: step_token is the secret the chain gave the step's child. It is never stored nor answered:
    # the request kept in the ledger leaves it out. A token that is not the running step's is no error: the run
    # is then recorded as a run made by hand.
    token = params.get("step_token")
    params = {k: v for k, v in params.items() if k != "step_token"}
    at = _time(params["as_of"])
    record = _agent_record(params["agent_run"])
    path, ledger = _run_paths(params["run"])
    _run_cursor(ledger)
    request = _json_text(params)
    run_id = record["agent_run_id"]
    with closing(_connect(ledger, "rw")) as conn:
        conn.execute("PRAGMA journal_mode=DELETE")
        try:
            conn.execute("BEGIN IMMEDIATE")
            _agent_schema(conn)
            cursor = conn.execute("SELECT value FROM meta WHERE key='cursor'").fetchone()[0]
            previous = conn.execute("SELECT request,recorded_at FROM agent_runs WHERE agent_run_id=?",
                                    (run_id,)).fetchone()
            if previous:
                if previous["request"] != request:
                    raise APIError(409, "This agent_run_id is already recorded with a different record.")
                recorded_at = previous["recorded_at"]
                created = False
            else:
                if at != cursor:
                    raise APIError(409, "Record an agent run at the current run clock (" + cursor +
                                   "); it does not step the plant.")
                if conn.execute("SELECT count(*) FROM agent_runs").fetchone()[0] >= AGENT_RUNS_LIMIT:
                    raise APIError(409, "This run already holds %d agent runs, the most one run keeps. "
                                        "Create a new run to record more." % AGENT_RUNS_LIMIT)
                if record["agent"] == "quality-signal":
                    _check_match_record(path, conn, record, at)
                elif not conn.execute("SELECT 1 FROM cases WHERE case_id=? AND opened_at<=?",
                                      (record["case_id"], at)).fetchone():
                    raise APIError(409, "case_id is not a case open in this run at this clock.")
                recorded_at, created = at, True
                _insert(conn, "agent_runs", {
                    **{k: record[k] for k in AGENT_SCALARS if k != "recorded_at"},
                    "system": record["system"], "prompt": record["prompt"],
                    "answer": record["answer"], "refused": _json_text(record["refused"]),
                    "recorded_at": at, "request": request, "write_order": _next_order(conn)})
                if record["agent"] != "quality-signal" and jobs.step_token_matches(
                        params["run"], record["case_id"], record["agent"], token):
                    _tie_to_step(conn, run_id, record["case_id"], record["agent"])
                for call in record["tool_calls"]:
                    _insert(conn, "agent_tool_calls", {
                        "agent_run_id": run_id, "seq": call["seq"], "tool": call["tool"],
                        "args": _json_text(call["args"]), "answer": call["answer"],
                        "answer_chars": len(call["answer"])})
                for index, finding in enumerate(record["findings"], 1):
                    _insert(conn, "agent_findings", {
                        "finding_id": "%s/F%02d" % (run_id, index), "agent_run_id": run_id,
                        "case_id": record["case_id"], "kind": finding["kind"],
                        "title": finding["title"], "text": finding["text"],
                        "lots": _json_text(finding["lots"]), "evidence": _json_text(finding["evidence"]),
                        "proposed_change": finding["proposed_change"], "recorded_at": at})
                    if "match" in finding:
                        # Lane G1: the proposed match of one e-mail. A proposal, never a result.
                        conn.execute("CREATE TABLE IF NOT EXISTS inbox_matches (finding_id TEXT PRIMARY KEY,"
                                     "agent_run_id TEXT,agent TEXT,message_id TEXT,match TEXT,recorded_at TEXT)")
                        _insert(conn, "inbox_matches", {
                            "finding_id": "%s/F%02d" % (run_id, index), "agent_run_id": run_id,
                            "agent": record["agent"], "message_id": record["case_id"],
                            "match": _json_text(finding["match"]), "recorded_at": at})
            finding_ids = [r[0] for r in conn.execute(
                "SELECT finding_id FROM agent_findings WHERE agent_run_id=? ORDER BY finding_id", (run_id,))]
            if created:
                conn.commit()
            else:
                conn.rollback()
        except Exception:
            conn.rollback()
            raise
    return {"synthetic": True, "run": params["run"], "cursor": cursor, "as_of": at,
            "data": {"created": created, "agent_run_id": run_id, "recorded_at": recorded_at,
                     "finding_ids": finding_ids}}
