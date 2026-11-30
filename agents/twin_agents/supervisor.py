"""The Supervisor: code, no model. It finds the case, runs one agent, checks its answer and records the run.

    python -m agents.twin_agents.supervisor --base http://127.0.0.1:<port> --run <run> --agent lot-scoping
        [--case <id>] [--again] [--out <folder>]          (--agent root-cause for the Root-Cause agent)
    python -m agents.twin_agents.supervisor --base http://127.0.0.1:<port> --run <run> --agent quality-signal
        [--message <inbox message id>] [--again] [--out <folder>]
    python -m agents.twin_agents.supervisor --base http://127.0.0.1:<port> --run <run> --agent chat
        --question-file <question.txt> [--case <id>] [--out <folder>]     (each question is a new run)
        (also --agent regulatory-notification and --agent recall-coordination, on a case)
    python -m agents.twin_agents.supervisor --base http://127.0.0.1:<port> --post-file <record.json>

A record is in the ledger only when the POST succeeded at the run's unchanged cursor; otherwise the
command prints "NOT IN THE LEDGER", names the saved file and returns 2.

Exit codes (backend/twin/twin_jobs.py maps them to the page's sentences): 0 = the run completed and
is recorded; 1 = the run failed (model or check) and the failed run IS recorded; 2 = the record is
NOT in the ledger (post refused, clock moved, ids or cursor not readable, any error before or at
the post).

Steps: read the run's cursor and cases (GET), refuse when there is no case, run the agent, validate
its answer against the agent's JSON shape and the contract's rules (agents/README.md), build the
record with a new agent_run_id, save it as JSON under --out, and POST it to /api/agent-runs.

Quality Signal works on the laboratory's e-mails, not on a case: the Supervisor reads the run's inbox
(GET /api/inbox), runs the agent once per e-mail still waiting for a match, applies the three checks
of quality_signal.to_findings and records the match as a proposal. Nothing is registered: a person
confirms or corrects it through POST /api/actions (action confirm_match).
"""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

try:
    import jsonschema
except ImportError:          # the SDK's venv has no jsonschema; a small check of the same shape is used
    jsonschema = None

from agents.twin_agents import lot_scoping, quality_signal, root_cause

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "agents" / "_out"
AGENTS = {lot_scoping.AGENT: lot_scoping, root_cause.AGENT: root_cause, quality_signal.AGENT: quality_signal}


def _register_case_agents():
    """The agents that import this module (they use its checks) are registered after it is loaded."""
    from agents.twin_agents import chat, recall_coordination, regulatory_notification
    for module in (regulatory_notification, recall_coordination, chat):
        AGENTS[module.AGENT] = module


EARLY = "2000-01-01T00:00"     # any valid clock: a read at or before the cursor returns the cursor
ID_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_./-]*[A-Za-z0-9]")
TIME = re.compile(r"\b\d{4}-\d{2}-\d{2}T\d{2}:\d{2}\b")     # a story time quoted in a finding
WITHHELD = "ANSWER WITHHELD"     # harness.withheld(): nothing of the reading reached the model


def withheld(call):
    """True when the harness withheld this reading: it is evidence of nothing."""
    return (call.get("answer") or "").lstrip().startswith(WITHHELD)


def window_times(cited, text):
    """The `from` and `to` of a cited call, allowed only as a pair: when ``text`` names BOTH, the
    agent describes the window it read. A lone time that is only in the arguments is not allowed."""
    allowed = set()
    for c in cited:
        args = c.get("args") if isinstance(c.get("args"), dict) else {}
        start, end = args.get("from"), args.get("to")
        if isinstance(start, str) and isinstance(end, str) and start in text and end in text:
            allowed |= {start, end}
    return allowed


def evidence_ids(record):
    """The ids an evidence item must find in the answer it cites: id-like words and short record ids
    (SL-3). Full times are left out (the time rule checks them against every answer cited), except
    in a record that names no other id ("trigger t_taken 2026-11-01T10:30"): then its times are its ids."""
    rest = TIME.sub(" ", record or "")
    return (list(dict.fromkeys(id_tokens(rest) + record_ids(rest) + GLN_ID.findall(rest)))
            or TIME.findall(record or ""))


def whole_token(word, text):
    """``word`` stands alone in ``text``: not inside a longer id (L263053A is not in L263053AB)."""
    return re.search(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(word), text or "") is not None


# Document readings (task 2N, review 2K F1). A twin_procedure answer is a controlled document: it says what
# should be done, it is not a record of the run. It backs only its own references (a document number, a
# section, a law it quotes) and, in an answer that cites no record reading, the procedure's own figures.
# A lot, a sample, a machine, a case id, a count, a quantity or a time is checked against record readings only.
DOCUMENT_TOOLS = ("twin_procedure",)
DOC_NUMBER = re.compile(r"[A-Z]{2}-[0-9]{2}")
# HR-01, HR-01 §5.1, §3, VEJ 9078 §17: a reference as a procedure writes it.
DOC_REFERENCE = re.compile(r"(?<![\w-])[A-Z]{2}-[0-9]{2}(?:\s?§\s?[0-9]+(?:\.[0-9]+)?)?(?![\w-])"
                           r"|(?<![\w-])(?:[A-Z]{2,}\s[0-9]+\s)?§\s?[0-9]+(?:\.[0-9]+)?(?!\d|\.\d)")
NOT_A_RECORD = "a procedure document, which is not a record of the run"


def is_document(call):
    """True for a reading of a controlled document (twin_procedure), never a record of the run."""
    return tool_name((call or {}).get("tool")) in DOCUMENT_TOOLS


def without_references(text, documents):
    """``text`` with the document references cut out that the cited ``documents`` back: a reference that
    names a document number found in one of them, or one written letter for letter in one of them, or a
    bare "§N" whose section one of them is. Each other reference stays and is checked as before."""
    hay = "\n".join(c.get("answer") or "" for c in documents)
    if not hay:
        return text or ""

    def cut(match):
        ref = match.group(0)
        number = DOC_NUMBER.match(ref)
        bare = re.fullmatch(r"§\s?([0-9]+(?:\.[0-9]+)?)", ref)
        if (number and whole_token(number.group(0), hay)) or ref in hay or (
                bare and '"section": "%s"' % bare.group(1) in hay):
            return " "
        return ref
    return DOC_REFERENCE.sub(cut, text or "")

# What the Root-Cause check reads in a hypothesis's own words (ground_hypotheses).
CLEAN_ID = re.compile(r"\b\d{4}-\d{2}-\d{2}/[A-Za-z0-9-]+/[A-Za-z_]+")          # 2026-10-31/SL-3/daily_full
CLEAN_TOOLS = ("twin_cleans", "twin_clean_sheets")     # the readings that hold a clean record itself
CLEAN_WORDS = re.compile(r"\b(clean(?:s|ed|ing)?|disinfect\w*|rins\w*|sanit\w+)\b", re.I)
ISO_DATE = re.compile(r"\b\d{4}-(\d{2})-(\d{2})\b")
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_MONTH = (r"(January|February|March|April|May|June|July|August|September|October|November|December"
          r"|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept|Sep|Oct|Nov|Dec)\b")
PROSE_DATE = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+%s(?:\s+\d{4}\b)?|\b%s\s+(\d{1,2})(?:st|nd|rd|th)?\b"
                        % (_MONTH, _MONTH))
CLOCK = re.compile(r"(?<![\d:])([01]?\d|2[0-3]):([0-5]\d)(?![\d:])")              # 23:21 in a sentence
PROSE_NUMBER = re.compile(r"(?<![A-Za-z\d.])\d+(?:\.\d+)?(?![A-Za-z\d]|\.\d)")
VALUE_NUMBER = re.compile(r"(?<![\w./])(?<!\w-)\d+(?:\.\d+)?(?![\w/-]|\.\d)")     # a number standing alone
GLN_ID = re.compile(r"(?<!\d)\d{13}(?!\d)")          # a GLN (13 digits) counts as a record id of an evidence item
# A number written with a thousands separator (37,860; 37 860; 37'860; thin or non-breaking space; 37.860):
# one number. The same separator throughout; a decimal (3.0, 5.5) has no group of three and is not read here.
GROUPED_NUMBER = re.compile(r"(?<![\w.,'   ])\d{1,3}([,'.    ])\d{3}(?:\1\d{3})*"
                            r"(?![\w]|[.,]\d)")


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__("%s %s" % (status, message))
        self.status = status


# --------------------------------------------------------------------------------------------- API

def _request(base, path, params=None, body=None, timeout=300):
    url = base.rstrip("/") + path + ("?" + urllib.parse.urlencode(params) if params else "")
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="GET" if body is None else "POST",
                                 headers={"Content-Type": "application/json"} if body is not None else {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        text = exc.read().decode("utf-8", "replace")
        try:
            text = json.loads(text).get("error", text)
        except (ValueError, AttributeError):
            pass
        raise ApiError(exc.code, text) from None


def run_cursor(base, run):
    return _request(base, "/api/dictionary", {"run": run, "as_of": EARLY})["cursor"]


def run_cases(base, run, as_of):
    return _request(base, "/api/cases", {"run": run, "as_of": as_of})["data"]["cases"]


def run_inbox(base, run, as_of):
    """The run's laboratory e-mails with their state (GET /api/inbox)."""
    return _request(base, "/api/inbox", {"run": run, "as_of": as_of})["data"]


def known_agent_run_ids(base, run, as_of):
    """agent_run_ids the server already holds; empty when the route does not exist yet (404, 405).
    Any other refusal stops the run before the model is called: an id could otherwise be reused."""
    try:
        answer = _request(base, "/api/agent-runs", {"run": run, "as_of": as_of})
    except ApiError as exc:
        if exc.status in (404, 405):
            return set()
        raise SystemExit("Stopped before the model was called: GET /api/agent-runs answered %s, so the "
                         "agent_run_ids the ledger holds are not known and a new id could repeat one." % exc)
    found = set()

    def walk(value):
        if isinstance(value, dict):
            if isinstance(value.get("agent_run_id"), str):
                found.add(value["agent_run_id"])
            for v in value.values():
                walk(v)
        elif isinstance(value, list):
            for v in value:
                walk(v)
    walk(answer.get("data"))
    return found


def post_record(base, record):
    """POST the record. Returns (ok, message)."""
    # A chain's step (server task 3C, review 3F F1): send back the step's secret from the environment, so the
    # server ties this run to the step that asked for it. Only in the request: never saved with the record.
    token = os.environ.get("TWIN_STEP_TOKEN")
    body = dict(record, step_token=token) if token else record
    try:
        answer = _request(base, "/api/agent-runs", body=body)
        return True, "posted: " + json.dumps(answer.get("data"), default=str)[:300]
    except ApiError as exc:
        if exc.status in (404, 405):
            return False, ("POST /api/agent-runs answered %s: the route does not exist on this server yet. "
                           "The record is kept; post it later with --post-file." % exc.status)
        if exc.status == 413:
            return False, ("POST /api/agent-runs answered 413: the record is larger than the server accepts "
                           "(whole tool answers). The record is kept; post it later with --post-file.")
        return False, "POST /api/agent-runs failed: %s. The record is kept." % exc
    except (urllib.error.URLError, OSError) as exc:
        return False, "POST /api/agent-runs failed: %s. The record is kept." % exc


# ------------------------------------------------------------------------------------- validation

def parse_answer(text):
    """The agent's final message as a JSON object (code fences and surrounding words tolerated)."""
    if not text or not text.strip():
        raise ValueError("the agent gave no answer")
    body = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", body, re.S)
    if fence:
        body = fence.group(1).strip()
    if not body.startswith("{"):
        start, end = body.find("{"), body.rfind("}")
        if start < 0 or end < start:
            raise ValueError("no JSON object in the answer")
        body = body[start:end + 1]
    try:
        value = json.loads(body)
    except ValueError as exc:
        raise ValueError("the answer is not valid JSON: %s" % exc) from None
    if not isinstance(value, dict):
        raise ValueError("the answer is not a JSON object")
    return value


SHAPE_FAULTS_MAX = 20          # shape faults named in the one resend message


def _faults_text(faults):
    """Every shape fault of the answer in one message, so that the one resend can fix them all."""
    more = len(faults) - SHAPE_FAULTS_MAX
    return "; ".join(faults[:SHAPE_FAULTS_MAX]) + ("; and %d more" % more if more > 0 else "")


def _check(value, schema, path="answer", faults=None):
    """A small check of the schema keywords the agents' shapes use (used when jsonschema is absent).
    Collects every fault (with the limit and the actual size) and raises them together."""
    top, faults = faults is None, [] if faults is None else faults
    kinds = schema.get("type")
    if kinds is not None:
        kinds = [kinds] if isinstance(kinds, str) else kinds
        types = {"object": dict, "array": list, "string": str, "null": type(None)}
        ok = any((k == "integer" and isinstance(value, int) and not isinstance(value, bool)) or
                 (k in types and isinstance(value, types[k])) for k in kinds)
        if not ok:
            faults.append("%s: expected %s" % (path, "/".join(kinds)))
            return _raise_faults(faults) if top else faults     # nothing below a wrong type is checked
    if "enum" in schema and value not in schema["enum"]:
        faults.append("%s: %r is not one of %s" % (path, value, schema["enum"]))
    if isinstance(value, str):
        if len(value) > schema.get("maxLength", 10 ** 9):
            faults.append("%s: at most %d characters; yours has %d" % (path, schema["maxLength"], len(value)))
        elif len(value) < schema.get("minLength", 0):
            faults.append("%s: at least %d characters; yours has %d" % (path, schema["minLength"], len(value)))
    if isinstance(value, int) and not isinstance(value, bool) and value < schema.get("minimum", value):
        faults.append("%s: at least %s; yours is %s" % (path, schema["minimum"], value))
    if isinstance(value, list):
        if len(value) > schema.get("maxItems", 10 ** 9):
            faults.append("%s: at most %d items; yours has %d" % (path, schema["maxItems"], len(value)))
        elif len(value) < schema.get("minItems", 0):
            faults.append("%s: at least %d items; yours has %d" % (path, schema["minItems"], len(value)))
        for i, item in enumerate(value):
            _check(item, schema.get("items", {}), "%s[%d]" % (path, i), faults)
    if isinstance(value, dict):
        props = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in value:
                faults.append("%s: missing %s" % (path, key))
        if schema.get("additionalProperties") is False:
            extra = sorted(set(value) - set(props))
            if extra:
                faults.append("%s: unexpected %s" % (path, extra))
        for key, sub in props.items():
            if key in value:
                _check(value[key], sub, "%s.%s" % (path, key), faults)
    return _raise_faults(faults) if top else faults


def _raise_faults(faults):
    if faults:
        raise ValueError(_faults_text(faults))
    return faults


def _schema_fault(error):
    """One jsonschema error in the words of _check: the place, the limit and the actual size."""
    path = "answer" + "".join("[%d]" % p if isinstance(p, int) else ".%s" % p for p in error.absolute_path)
    limit, value = error.validator_value, error.instance
    words = {"maxLength": "at most %s characters; yours has %s", "minLength": "at least %s characters; yours has %s",
             "maxItems": "at most %s items; yours has %s", "minItems": "at least %s items; yours has %s"}
    if error.validator in words and isinstance(value, (str, list)):
        return "%s: %s" % (path, words[error.validator] % (limit, len(value)))
    return "%s: %s" % (path, error.message[:200])


def validate_shape(answer, schema):
    if jsonschema is not None:
        errors = sorted(jsonschema.validators.validator_for(schema)(schema).iter_errors(answer),
                        key=lambda e: [str(p) for p in e.absolute_path])
        if errors:
            raise ValueError("answer does not match the shape: %s" % _faults_text([_schema_fault(e) for e in errors]))
    else:
        _check(answer, schema)


def id_tokens(text):
    """Record-id-like words: letters and digits mixed, five characters or more."""
    return [t for t in ID_TOKEN.findall(text or "")
            if len(t) >= 5 and re.search(r"\d", t) and re.search(r"[A-Za-z/-]", t)]


def tool_name(name):
    """A tool's name without the server prefix the runtime shows the agent: an answer that cites
    "twin-twin_results" cites the recorded call "twin_results" (live run of 16 November 2026)."""
    from agents.twin_agents import harness
    return harness.short_tool_name(str(name or ""))


def ground_findings(findings, tool_calls, known=""):
    """Apply the contract's rules. Returns (kept findings, refusals for the record's `refused`).

    An evidence item holds when its seq is a call of this run whose answer was not withheld and
    EVERY id-like word of its `record` is in that answer (an item naming no id is refused). A lot
    is kept when it stands as a whole word in an answer the finding cites. A quoted time must be in
    an answer the finding cites or in ``known`` (the task the Supervisor wrote, with its as_of),
    never only in the arguments the agent chose."""
    calls = {c["seq"]: c for c in tool_calls}
    kept, refused = [], []
    for f in findings:
        title = f.get("title", "")
        evidence = []
        for ev in f.get("evidence", []):
            call = calls.get(ev.get("seq"))
            reason = None
            if call is None:
                reason = "evidence seq %s is not a tool call of this run" % ev.get("seq")
            elif ev.get("tool") and tool_name(ev["tool"]) != tool_name(call["tool"]):
                reason = "evidence seq %s names %s but that call was %s" % (ev["seq"], ev["tool"], call["tool"])
            elif withheld(call):
                reason = "evidence seq %s: that reading was withheld by the harness; it is evidence of nothing" % ev["seq"]
            else:
                ids = evidence_ids(ev.get("record"))
                missing = [i for i in ids if i not in (call.get("answer") or "")]
                if not ids:
                    reason = "evidence seq %s: the record names no record id to check in that tool answer" % ev["seq"]
                elif missing:
                    reason = "evidence seq %s: %s not in that tool answer" % (ev["seq"], missing[:5])
                elif is_document(call) and [i for i in ids if not DOC_NUMBER.fullmatch(i)]:
                    reason = ("evidence seq %s: %s is named only in %s" % (
                        ev["seq"], [i for i in ids if not DOC_NUMBER.fullmatch(i)][:5], NOT_A_RECORD))
            if reason:
                refused.append({"finding": title, "evidence": ev, "reason": reason})
            else:
                evidence.append({"seq": ev["seq"], "record": ev["record"]})
        change = f.get("proposed_change")
        if f.get("kind") == "proposal" and not (change or "").strip():
            refused.append({"finding": title, "reason": "a proposal without proposed_change is dropped"})
            continue
        if not evidence:
            refused.append({"finding": title, "reason": "finding without evidence from a tool call of this run is dropped"})
            continue
        cited = [calls[e["seq"]] for e in evidence]
        documents = [c for c in cited if is_document(c)]
        cited = [c for c in cited if not is_document(c)]     # a document backs no lot, id or time of the run
        if documents and not cited:
            said = TIME.sub(" ", without_references(" ".join([f.get("text") or "", change or ""]), documents))
            named = sorted(set(f.get("lots") or []) | set(record_ids(said)) | set(GLN_ID.findall(said)))
            if named:
                refused.append({"finding": title, "reason": "finding dropped: it cites only %s, and names %s"
                                                            % (NOT_A_RECORD, ", ".join(named[:5]))})
                continue
        haystack = "\n".join([c.get("answer") or "" for c in cited] + [known or ""])     # never the args
        lots = []
        for lot in f.get("lots", []):
            if whole_token(lot, "\n".join(c.get("answer") or "" for c in cited)):
                lots.append(lot)
            elif any(whole_token(lot, c.get("answer") or "") for c in documents):
                refused.append({"finding": title, "lot": lot, "reason": "the lot is named only in %s" % NOT_A_RECORD})
            else:
                refused.append({"finding": title, "lot": lot, "reason": "lot is in no tool answer the finding "
                                                                       "cites (seq %s)" % [e["seq"] for e in evidence]})
        words = " ".join([title, f.get("text") or "", change or ""] + [e["record"] for e in evidence])
        window = window_times(cited, words)
        missing = sorted({t for t in TIME.findall(words) if t not in haystack and t not in window})
        if missing:
            refused.append({"finding": title, "reason": "finding dropped: time(s) %s not in the tool answers it cites "
                                                        "(seq %s)" % (", ".join(missing), [e["seq"] for e in evidence])})
            continue
        kept.append({"kind": f["kind"], "title": one_line(title), "text": f["text"], "lots": lots,
                     "evidence": evidence,
                     "proposed_change": (one_line(change) if f["kind"] == "proposal" else None)})
    return kept, refused


# ------------------------------------------------------------- validation: Root-Cause hypotheses

def record_ids(text):
    """Record ids written in a sentence: words that mix a digit with a capital letter or a slash
    (S-26-1159, L263053A, SL-3, REP/S-26-1159/v1). Times and clean ids are taken out before."""
    return [t for t in ID_TOKEN.findall(text or "")
            if len(t) >= 4 and re.search(r"\d", t) and re.search(r"[A-Za-z]", t) and re.search(r"[A-Z/]", t)]


def quoted(text):
    """What a sentence quotes from the records, by kind. Each kind is cut out before the next is read."""
    out = {"cleans": [], "times": [], "dates": [], "clocks": [], "ids": [], "grouped": [], "numbers": []}
    rest = " ".join(text or ())

    def take(pattern, keep):
        def cut(match):
            keep(match)
            return " "
        return pattern.sub(cut, rest)

    rest = take(CLEAN_ID, lambda m: out["cleans"].append(m.group(0)))
    rest = take(TIME, lambda m: out["times"].append(m.group(0)))
    rest = take(ISO_DATE, lambda m: out["dates"].append((m.group(0), "-%s-%s" % (m.group(1), m.group(2)))))

    def prose_date(m):
        day, month = (m.group(1), m.group(2)) if m.group(1) else (m.group(4), m.group(3))
        out["dates"].append((one_line(m.group(0)), "-%02d-%02d" % (_MONTHS.index(month.lower()[:3]) + 1, int(day))))
    rest = take(PROSE_DATE, prose_date)
    rest = take(CLOCK, lambda m: out["clocks"].append((m.group(0), "T%02d:%s" % (int(m.group(1)), m.group(2)))))
    for token in record_ids(rest):
        out["ids"].append(token)
        rest = rest.replace(token, " ")
    # (as written, the plain number, the separator): "37,860" -> ("37,860", "37860", ",")
    rest = take(GROUPED_NUMBER, lambda m: out["grouped"].append(
        (m.group(0), re.sub(r"\D", "", m.group(0)), m.group(1))))
    for n in PROSE_NUMBER.findall(rest):
        if ("." in n or len(n) >= 2) and not re.fullmatch(r"(19|20)\d\d", n):   # single digits and years: not checked
            out["numbers"].append(n)
    return out


def number_values(text):
    """The numbers that stand alone in a tool answer (not inside an id, a date or a time)."""
    bare = ISO_DATE.sub(" ", TIME.sub(" ", text or ""))
    bare = re.sub(r"\d{1,2}:\d{2}(?::\d{2})?", " ", bare)
    return {float(n) for n in VALUE_NUMBER.findall(bare)}


def unsupported(facts, advice, cited, known="", read=""):
    """What a hypothesis quotes that the records do not hold. Returns a list of sentences.

    ``facts``: its statements; ``advice``: its recommendations. ``cited``: the tool calls of its
    evidence. ``read``: every tool answer of the run. ``known``: the task the agent was given (the
    case, the run, the clock, the trigger).
    - A clean named anywhere must be in a cleaning record it cites.
    - A time written whole, anywhere, must be in an answer it cites.
    - A date, a clock time or a number in its statements must be in an answer it cites (a
      recommendation may name a delay or a count of its own).
    - Any other record id (a sample, a lot, a machine) must be in a tool answer of the run.
    """
    hay = "\n".join(c.get("answer") or "" for c in cited)     # the answers, never the args the agent chose
    hay += "\n" + (known or "")
    clean_hay = "\n".join(c.get("answer") or "" for c in cited if c.get("tool") in CLEAN_TOOLS)
    said, hint = quoted(facts), quoted(advice)
    faults = []
    for clean in dict.fromkeys(said["cleans"] + hint["cleans"]):
        if clean not in clean_hay:
            faults.append("clean %s is in no cleaning record it cites" % clean)
    for word in dict.fromkeys(said["ids"] + hint["ids"]):
        if word not in hay and word not in read:
            faults.append("record %s is in no tool answer of this run" % word)
    window = window_times(cited, " ".join(list(facts or ()) + list(advice or ())))
    for time in dict.fromkeys(said["times"] + hint["times"]):
        if time not in hay and time not in window:
            faults.append("time %s is in no answer it cites" % time)
    for shown, needle in dict.fromkeys(said["dates"] + said["clocks"]):
        if needle not in hay:
            faults.append("date or time %s is in no answer it cites" % shown)
    values = number_values(hay) if said["numbers"] or said["grouped"] else set()
    for n in dict.fromkeys(said["numbers"]):
        if float(n) not in values:
            faults.append("number %s is in no answer it cites" % n)
    # A number with thousands separators is one number: kept when the plain number is in a cited answer.
    # A dotted form that is itself a decimal of the answers (5.500 for 5.5) is kept too. With an ordinary
    # space the words may be two numbers ("3 120"): then each part is checked as before.
    for shown, plain, sep in dict.fromkeys(said["grouped"]):
        if float(plain) in values or (sep == "." and shown.count(".") == 1 and float(shown) in values):
            continue
        parts = [p for p in shown.split(" ") if len(p) >= 2] if sep == " " else None
        if parts and all(float(p) in values for p in parts):
            continue
        faults.append("number %s is in no answer it cites" % shown)
    return faults


ORGANISM = re.compile(r"\b(?:Listeria(?:\s+(?:monocytogenes|spp\.?))?|L\.\s?monocytogenes|Salmonella|"
                      r"Escherichia coli|E\.\s?coli|STEC|Cronobacter|Bacillus cereus|Staphylococc\w+|"
                      r"Clostridi\w+)", re.I)


def organisms_unsupported(texts, cited):
    """An organism a draft names must be named in an answer it cites (the lab report's result text):
    "what was found" is quoted, never guessed. Its last word (monocytogenes, Salmonella) is looked for."""
    hay = "\n".join(c.get("answer") or "" for c in cited).lower()
    faults = []
    for name in dict.fromkeys(m.group(0) for m in ORGANISM.finditer(" ".join(texts or ()))):
        words = [w.rstrip(".").lower().split(".")[-1] for w in name.split()]
        if (words[0] if words[-1] == "spp" else words[-1]) not in hay:
            faults.append("organism %s is named in no answer it cites" % name)
    return faults


def clean_facts(call, clean_id):
    """What a cleaning reading holds for one clean, in one line (read by code, not by the agent)."""
    try:
        data = json.loads(call.get("answer") or "")["data"]
        cleans = data if isinstance(data, list) else [c for m in data["machines"] for c in m["cleans"]]
        clean = next(c for c in cleans if c.get("clean_id") == clean_id)
    except (ValueError, KeyError, TypeError, StopIteration):
        return None
    missing = [str(s.get("step")) for s in clean.get("steps") or [] if not s.get("done") or not s.get("signed_by")]
    return "planned %s, actual %s minutes; %s" % (
        clean.get("planned_minutes"), clean.get("actual_minutes"),
        "steps not done or not signed: " + ", ".join(missing) if missing else "every step done and signed")


def _evidence(items, calls, label, refused):
    """The evidence items that hold: (items for the ledger, the tool calls they cite)."""
    kept, cited = [], []
    for ev in items:
        call = calls.get(ev.get("seq"))
        record_id = one_line(ev.get("record_id") or "")
        reason = None
        if call is None:
            reason = "evidence seq %s is not a tool call of this run" % ev.get("seq")
        elif ev.get("tool") and tool_name(ev["tool"]) != tool_name(call["tool"]):
            reason = "evidence seq %s names %s but that call was %s" % (ev["seq"], ev["tool"], call["tool"])
        elif withheld(call):
            reason = "evidence seq %s: that reading was withheld by the harness; it is evidence of nothing" % ev["seq"]
        elif not record_id or record_id not in (call.get("answer") or ""):
            reason = "evidence seq %s: record %s is not in that tool answer" % (ev["seq"], record_id or "(none)")
        elif CLEAN_ID.search(record_id) and call["tool"] not in CLEAN_TOOLS:
            reason = ("evidence seq %s: clean %s is cited from %s, which only mentions it; a clean record is "
                      "read with twin_cleans" % (ev["seq"], record_id, call["tool"]))
        if reason:
            refused.append({"finding": label, "evidence": ev, "reason": reason})
        else:
            record = "%s: %s" % (record_id, one_line(ev.get("shows") or ""))
            facts = clean_facts(call, record_id) if call["tool"] in CLEAN_TOOLS else None
            if facts:        # beside the agent's words, the record's own figures, so a reader can compare
                record += " | The record holds: %s." % facts
            kept.append({"seq": ev["seq"], "record": record, "_shows": ev.get("shows") or "",
                         "_clean": bool(CLEAN_ID.search(record_id))})
            cited.append(call)
    return kept, cited


def ground_hypotheses(answer, tool_calls, known=""):
    """The Root-Cause agent's answer, checked and turned into ledger findings.

    Returns (findings of the contract, refusals for the record's `refused`). A hypothesis is kept
    only when it cites a record that is in a tool answer of this run (a clean only from a reading of
    cleaning records), when every time, date and number it quotes is in the answers it cites, when
    every record it names is in a tool answer of the run, and, if its one line is about a clean,
    when it cites a clean record. Beside each cited clean the Supervisor writes what that record
    holds (clean_facts). The hypotheses keep the agent's order
    and are numbered after the dropped ones are out; one of low confidence is titled "Possible
    cause", not "Likely cause". What it checked and did not check becomes one last finding.
    `lots` is always empty.
    """
    calls = {c["seq"]: c for c in tool_calls}
    everything = "\n".join(c.get("answer") or "" for c in tool_calls) + "\n" + (known or "")
    refused, ranked = [], []
    for position, h in enumerate(answer.get("hypotheses") or [], 1):
        label = "hypothesis %d: %s" % (position, one_line(h.get("hypothesis", "")))
        evidence, cited = _evidence(h.get("evidence") or [], calls, label, refused)
        if not evidence:
            refused.append({"finding": label,
                            "reason": "hypothesis without evidence from a tool call of this run is dropped"})
            continue
        faults = unsupported([h["hypothesis"], h["text"]] + [e["_shows"] for e in evidence],
                             [h["would_confirm"], h["would_refute"], h["corrective_action"]], cited, known, everything)
        if CLEAN_WORDS.search(h["hypothesis"]) and not any(e["_clean"] for e in evidence):
            faults.append("it is about a clean and cites no clean record read with twin_cleans")
        if faults:
            refused.append({"finding": label, "reason": "hypothesis dropped: %s (it cites seq %s)"
                                                        % ("; ".join(faults), [e["seq"] for e in evidence])})
            continue
        ranked.append((h, evidence))
    findings = []
    for rank, (h, evidence) in enumerate(ranked, 1):
        findings.append({
            "kind": "finding",
            "title": "%s cause %d (confidence: %s): %s" % ("Possible" if h["confidence"] == "low" else "Likely", rank,
                                                         h["confidence"], one_line(h["hypothesis"])),
            "text": "\n".join([one_line(h["text"]),
                               "Would confirm: " + one_line(h["would_confirm"]),
                               "Would refute: " + one_line(h["would_refute"]),
                               "Recommended action: " + one_line(h["corrective_action"])]),
            "lots": [], "evidence": [{"seq": e["seq"], "record": e["record"]} for e in evidence],
            "proposed_change": None})
    lines, summary_evidence = [], []
    for item in answer.get("checked") or []:
        label = "checked: %s" % one_line(item.get("what", ""))
        evidence, cited = _evidence(item.get("evidence") or [], calls, label, refused)
        faults = (unsupported([item["what"]] + [e["_shows"] for e in evidence], [], cited, known, everything)
                  if evidence else ["it cites no record of this run"])
        if faults:
            refused.append({"finding": label, "reason": "line dropped: %s" % "; ".join(faults)})
            continue
        lines.append("Checked: " + one_line(item["what"]))
        summary_evidence += [e for e in evidence if e["record"] not in [x["record"] for x in summary_evidence]]
    for sentence in answer.get("not_checked") or []:
        said = quoted([sentence])
        strangers = [w for w in said["cleans"] + said["ids"] + said["times"] if w not in everything]
        if strangers:
            refused.append({"finding": "not checked: %s" % one_line(sentence),
                            "reason": "line dropped: %s in no tool answer of this run" % ", ".join(strangers)})
            continue
        lines.append("Not checked: " + one_line(sentence))
    if lines and summary_evidence:
        findings.append({"kind": "finding", "title": "Checked and not checked", "text": "\n".join(lines),
                         "lots": [], "evidence": [{"seq": e["seq"], "record": e["record"]} for e in summary_evidence],
                         "proposed_change": None})
    elif lines:
        refused.append({"finding": "Checked and not checked",
                        "reason": "not recorded as a finding: no line with evidence was left (%d line(s) are in "
                                  "the raw answer only)" % len(lines)})
    return findings, refused


# ---------------------------------------------------------------------------------------- records

def id_prefix(agent, case_id):
    """agent_run_id is built from the case id as it is (CASE/S-26-1159): the server accepts / . : -"""
    return "AR-%s-%s-" % (agent, case_id)


def next_agent_run_id(agent, case_id, existing):
    prefix = id_prefix(agent, case_id)
    numbers = [int(x[len(prefix):]) for x in existing if x.startswith(prefix) and x[len(prefix):].isdigit()]
    return prefix + str(max(numbers, default=0) + 1)


def file_name(agent_run_id):
    return re.sub(r"[^A-Za-z0-9_.-]+", "-", agent_run_id) + ".json"


def local_agent_run_ids(out, run):
    """agent_run_ids of the records saved for this run (read from the files: names lose the slash)."""
    folder = Path(out) / run
    found = set()
    for path in (folder.glob("AR-*.json") if folder.is_dir() else ()):
        try:
            found.add(json.loads(path.read_text(encoding="utf-8"))["agent_run"]["agent_run_id"])
        except (ValueError, KeyError, TypeError, OSError):
            continue
    return found


def one_line(text):
    return " ".join(str(text).split())


CONTRACT_FIELDS = ("runner", "provider", "model", "system", "prompt", "answer", "input_tokens", "output_tokens",
                   "cost", "cost_note", "wall_started", "wall_seconds", "tool_calls", "refused")


# Wave 5, task 5D: every refusal of the record carries `kind` (one of REFUSAL_KINDS) and `what` (what was refused, at
# most WHAT_LIMIT characters on one line). The kinds are those of the check line under each agent run
# (docs/plan-incident-supervisor.md, wave 1; frontend/twin-agents.js A.checkParts reads `kind` when a record has it):
#   refused    a statement refused whole               line       a line of "Checked and not checked" left out
#   lot        a lot taken out of a statement kept     reference  a record reference taken out of a statement kept
#   tool       a tool (or permission) refused          large      a reading too large to give the agent
#   again      the agent asked once to answer again    part       a part the agent left out, noted
#   other      no sentence in the plan (the runtime's own summary, a budget, "N more refusals not kept")
#   second     wave 6 (issue #15): the agent's one second chance, what it was asked and what came back (apply_second)
# They are worked out from each entry's own keys after every check has run: NO CHECK CHANGES ITS VERDICT.
REFUSAL_KINDS = ("refused", "line", "lot", "reference", "tool", "large", "again", "part", "other", "second")
WHAT_LIMIT = 120
_CHECKED_LINE = re.compile(r"(not )?checked: ", re.I)
_TOOL_REFUSAL = "Only the twin's reading tools are allowed."     # harness.REFUSAL (imported lazily there; tested equal)


def refusal_kind(item):
    """The kind of one refusal, from its keys only (the same rules the page used before records carried it)."""
    if not isinstance(item, dict):
        return "other"
    label = item.get("finding") if isinstance(item.get("finding"), str) else None
    missing = str(item.get("action") or "").startswith("missing")
    if item.get("second_chance") is not None:
        return "second"
    if item.get("answer_fault") is not None:
        return "again"
    if label is not None and missing:
        return "part"
    if label is None:
        if item.get("permission") is not None or (item.get("tool") is not None and item.get("reason") == _TOOL_REFUSAL):
            return "tool"
        if item.get("tool") is not None and item.get("seq") is not None and "args" not in item:
            return "large"
        return "other"
    if "lot" in item:
        return "lot"
    if item.get("evidence") or "candidate" in item:
        return "reference"
    if _CHECKED_LINE.match(label) and str(item.get("reason") or "").startswith("line dropped"):
        return "line"
    return "refused"


def refusal_what(item, kind):
    """What was refused, in a few words of the entry itself, one line, at most WHAT_LIMIT characters."""
    if kind == "again":
        text = "the agent's answer"
    elif kind == "second":
        if item.get("statement") is not None:
            text = "statement %s: %s" % (item.get("statement"), item.get("statement_title") or "")
        else:
            text = "the second chance on statement(s) %s" % ", ".join(str(n) for n in item.get("statements") or [])
    elif kind == "tool":
        text = "tool %s" % (item.get("tool") if item.get("tool") is not None else "permission " + str(item.get("permission")))
    elif kind == "large":
        text = "the reading of %s (seq %s)" % (item.get("tool"), item.get("seq"))
    elif kind == "lot":
        text = "lot %s in: %s" % (item.get("lot"), item.get("finding"))
    elif kind == "other":
        text = str(item.get("reason") or item.get("runtime")
                   or ("tool %s" % item["tool"] if item.get("tool") is not None else "an entry the plan gives no sentence for"))
    else:
        text = item.get("finding")
    return one_line(str(text))[:WHAT_LIMIT]


def with_kinds(refused):
    """Each refusal with `kind` and `what` (an entry that already has a known kind keeps it); a new list."""
    out = []
    for item in refused:
        row = dict(item) if isinstance(item, dict) else {"reason": str(item)}
        kind = row.get("kind") if row.get("kind") in REFUSAL_KINDS else refusal_kind(row)
        row["kind"] = kind
        row["what"] = one_line(str(row["what"]))[:WHAT_LIMIT] if isinstance(row.get("what"), str) and row["what"] \
            else refusal_what(row, kind)
        out.append(row)
    return out


def build_record(run, as_of, agent_run_id, agent, case_id, harness_result, findings, extra_refused=(),
                 status="completed", answer=None):
    agent_run = {"agent_run_id": agent_run_id, "agent": agent, "case_id": case_id, "status": status}
    for key in CONTRACT_FIELDS:
        agent_run[key] = harness_result.get(key)
    if answer is not None:
        agent_run["answer"] = answer
    # Server rules (TWIN-API.md, Stage 7): args is an object, seq is 1..n, refused at most 60 items.
    agent_run["tool_calls"] = [{"seq": c["seq"], "tool": c["tool"],
                                "args": c["args"] if isinstance(c.get("args"), dict) else {"raw": c.get("args")},
                                "answer": c.get("answer") or ""}
                               for c in agent_run.get("tool_calls") or []]
    if [c["seq"] for c in agent_run["tool_calls"]] != list(range(1, len(agent_run["tool_calls"]) + 1)):
        raise ValueError("tool-call seq must be 1..n in order")
    refused = list(agent_run.get("refused") or []) + list(extra_refused)
    if len(refused) > 60:
        refused = refused[:59] + [{"reason": "%d more refusals not kept" % (len(refused) - 59)}]
    agent_run["refused"] = with_kinds(refused)          # wave 5D: kind and what on every refusal
    if not agent_run.get("wall_started"):
        agent_run["wall_started"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if agent_run.get("wall_seconds") is None:
        agent_run["wall_seconds"] = 0.0
    if agent_run.get("cost") is None and not agent_run.get("cost_note"):
        agent_run["cost_note"] = "No price was reported."
    agent_run["findings"] = findings if status == "completed" else []
    return {"run": run, "as_of": as_of, "agent_run": agent_run}


def check_answer(module, harness_result, subject=None):
    """(status, findings, refusals, answer text) from the agent's raw answer.

    An agent module that has its own checks (``to_findings``, for example quality_signal) is given
    the parsed answer, the ``subject`` (the e-mail) and the run's tool calls; the others go through
    ``ground_findings``.
    """
    raw = harness_result.get("answer") or ""
    try:
        parsed = parse_answer(raw)
        validate_shape(parsed, module.ANSWER_SCHEMA)
    except ValueError as exc:
        return "failed", [], [], "Answer rejected by the Supervisor: %s\n\nRaw answer:\n%s" % (exc, raw)
    calls = harness_result.get("tool_calls") or []
    known = harness_result.get("prompt") or ""
    turn = harness_result.get("_second")
    if turn and module.AGENT in SECOND_AGENTS:          # wave 6: the answer checked is the first one, corrected
        parsed, entries = apply_second(module, parsed, turn, calls, known)
        findings, refusals = _grounding(module, parsed, calls, known, subject)
        return "completed", findings, entries + refusals, None
    findings, refusals = _grounding(module, parsed, calls, known, subject)
    return "completed", findings, refusals, None


def _grounding(module, parsed, calls, known, subject=None):
    """The one check of a readable answer: the same function for a first answer and for a corrected one."""
    if hasattr(module, "to_findings"):
        return module.to_findings(parsed, subject, calls)
    if getattr(module, "ANSWER", "findings") == "hypotheses":
        return ground_hypotheses(parsed, calls, known=known)
    return ground_findings(parsed["findings"], calls, known=known)


# ------------------------------------------------------------------ wave 6: the agent's second chance
# Issue #15, docs/plan-incident-supervisor.md, wave 6. A statement refused WHOLE, for no other reason than a quoted time,
# date or number missing from the readings it cites, is told back to the agent once, with the refusal's kind, what and
# reason (fixed words, the agent's own quoted values and the seq numbers it cited: nothing a reading holds). The agent may
# send a replacement for each such statement, or withdraw it. The first answer with those statements replaced goes
# through _grounding, the same function as any first answer. Nothing else of the second answer is used.
# No check function is changed by this: eligibility is read from the reasons the checks wrote.
SECOND_AGENTS = ("lot-scoping", "root-cause")
_T = r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}"
_SEQS = r"\[[0-9, ]*\]"
SECOND_FINDING = re.compile(r"finding dropped: time\(s\) %s(?:, %s)* not in the tool answers it cites \(seq %s\)"
                            % (_T, _T, _SEQS))
_QUOTE_FAULT = r"(?:time %s|date or time [^;()]{1,60}?|number [^;()]{1,40}?) is in no answer it cites" % _T
SECOND_HYPOTHESIS = re.compile(r"hypothesis dropped: %s(?:; %s)* \(it cites seq %s\)" % (_QUOTE_FAULT, _QUOTE_FAULT, _SEQS))
SECOND_OUTCOMES = ("corrected", "refused again", "withdrawn", "not answered", "unreadable")
SECOND_ANSWER_LIMIT = 20000      # characters of the agent's second answer kept in the record (a cut is said)


def second_chance_on():
    """On unless TWIN_SECOND_CHANCE is 0 (for a comparison run)."""
    return os.environ.get("TWIN_SECOND_CHANCE", "1").strip() != "0"


def _statements_key(module):
    return "hypotheses" if getattr(module, "ANSWER", "findings") == "hypotheses" else "findings"


def _alone(module, parsed, index):
    """The answer reduced to its statement ``index`` (0-based): every statement is checked on its own words and
    the run's readings only, so its verdict is the same alone as in the whole answer (tested)."""
    key = _statements_key(module)
    one = {key: [parsed[key][index]]}
    if key == "hypotheses":
        one.update(checked=[], not_checked=[])
    return one


def statement_verdict(module, parsed, index, calls, known):
    """(kept, reasons it was refused whole) of statement ``index`` (0-based) of a readable answer, by _grounding."""
    kept, refusals = _grounding(module, _alone(module, parsed, index), calls, known)
    whole = [r.get("reason") for r in refusals if refusal_kind(r) == "refused"]
    return bool(kept), whole


def eligible_statements(module, parsed, calls, known):
    """[(number from 1, the agent's own label, the refusal's reason)] of the statements that open the turn: refused
    whole, with one reason, and that reason a quoted time, date or number missing from the readings it cites."""
    if module.AGENT not in SECOND_AGENTS:
        return []
    pattern = SECOND_HYPOTHESIS if _statements_key(module) == "hypotheses" else SECOND_FINDING
    out = []
    for index, item in enumerate(parsed.get(_statements_key(module)) or []):
        kept, whole = statement_verdict(module, parsed, index, calls, known)
        if not kept and len(whole) == 1 and pattern.fullmatch(str(whole[0])):
            label = item.get("hypothesis") if _statements_key(module) == "hypotheses" else item.get("title")
            out.append((index + 1, one_line(label or "")[:WHAT_LIMIT], one_line(whole[0])))
    return out


SECOND_HEAD = ("The Supervisor's check (code, not a model) refused %d of your statements because a time, a date or a "
               "number they quote is not in the readings they cite. You have one chance to correct them. Your other "
               "statements were checked already and stay as they are.")
SECOND_LINE = "Statement %d (kind: refused): %s. Reason: %s."
SECOND_RULES = ("Rules for this answer: correct only the statements listed here. Call no tool: cite only readings you "
                "have already made, by their seq. Quote a time, a date or a number only as it stands in a reading you "
                "cite; never calculate one. If a statement cannot be supported by your readings, withdraw it "
                "(replacement null). Anything else you send is ignored. The same checks read your corrections.")
SECOND_SHAPE = ('Your final message is ONLY a JSON object of this shape, with no text around it: {"corrections": '
                '[{"statement": %d, "replacement": %s}]}, where a replacement is one whole %s in the shape of your '
                'instructions, or null.')


def second_chance_message(module, eligible):
    """The one message of the second chance, from fixed sentences and ``eligible`` (eligible_statements)."""
    kind = "hypothesis" if _statements_key(module) == "hypotheses" else "finding"
    lines = [SECOND_HEAD % len(eligible)]
    lines += [SECOND_LINE % (n, label, reason) for n, label, reason in eligible]
    lines += [SECOND_RULES, SECOND_SHAPE % (eligible[0][0], "{...}", kind)]
    return "\n".join(lines)


def second_chance(module, known):
    """The harness's ``second`` function for this agent, or None when it has no second chance."""
    if module.AGENT not in SECOND_AGENTS or not second_chance_on():
        return None

    def turn(text, calls):
        try:
            parsed = parse_answer(text)
            validate_shape(parsed, module.ANSWER_SCHEMA)
        except ValueError:
            return None
        eligible = eligible_statements(module, parsed, calls, known)
        if not eligible:
            return None
        return second_chance_message(module, eligible), [n for n, _, _ in eligible]
    return turn


CORRECTIONS_SCHEMA = {
    "type": "object", "required": ["corrections"], "additionalProperties": False,
    "properties": {"corrections": {"type": "array", "items": {
        "type": "object", "required": ["statement", "replacement"], "additionalProperties": False,
        "properties": {"statement": {"type": "integer", "minimum": 1}, "replacement": {"type": ["object", "null"]}}}}}}


def apply_second(module, parsed, turn, calls, known):
    """(the answer to check, the record's entries about the turn). ``turn`` is the harness's ``_second``.

    The rule: only a statement that was asked about AND is refused for a quote in the first answer now may be
    replaced. A correction of any other statement, of a number that does not exist, or a second correction of the
    same statement is ignored and recorded. A withdrawn statement, or one with no readable correction, stays as the
    agent first wrote it (and is refused again with its first reason). Nothing else of the first answer changes."""
    key = _statements_key(module)
    asked = [n for n in turn.get("statements") or [] if isinstance(n, int)]
    if turn.get("second_chance") != "asked":
        return parsed, [{"second_chance": "not asked", "statements": asked, "why": turn.get("why")}]
    first = {n: (label, reason) for n, label, reason in eligible_statements(module, parsed, calls, known)}
    open_ = [n for n in asked if n in first]
    raw = turn.get("answer")
    record = {"second_chance": "asked", "statements": asked, "message": turn.get("message"),
              "seconds": turn.get("seconds"), "answer": None if raw is None else raw[:SECOND_ANSWER_LIMIT]}
    if raw is not None and len(raw) > SECOND_ANSWER_LIMIT:
        record["answer_cut"] = "the second answer had %d characters; the first %d are kept here" % (
            len(raw), SECOND_ANSWER_LIMIT)
    entries, merged = [record], json.loads(json.dumps(parsed))
    outcome, ignored, fault = {}, [], None
    if raw is None:
        fault = "no answer came back in the time left" if turn.get("fault") == "time" else "no answer came back"
    else:
        try:
            corrections = parse_answer(raw)
            validate_shape(corrections, CORRECTIONS_SCHEMA)
        except ValueError as exc:
            fault = "the second answer could not be read: %s" % exc
            corrections = {"corrections": []}
    if fault:
        outcome = {n: ("not answered", fault) for n in open_}
    else:
        item_schema = module.ANSWER_SCHEMA["properties"][key]["items"]
        for c in corrections["corrections"]:
            n = c["statement"]
            if n not in open_ or n in outcome:
                ignored.append(n)
                continue
            if c["replacement"] is None:
                outcome[n] = ("withdrawn", None)
                continue
            try:
                validate_shape(c["replacement"], item_schema)
            except ValueError as exc:
                outcome[n] = ("unreadable", "the corrected statement could not be read: %s" % exc)
                continue
            merged[key][n - 1] = c["replacement"]
            kept, whole = statement_verdict(module, merged, n - 1, calls, known)
            outcome[n] = ("corrected", None) if kept else ("refused again", "; ".join(str(w) for w in whole))
        for n in open_:
            outcome.setdefault(n, ("not answered", "the second answer has no correction of this statement"))
    for n in open_:
        result, why = outcome[n]
        entries.append({"second_chance": result, "statement": n, "statement_title": first[n][0],
                        "first_reason": first[n][1], "reason": why})
    if ignored:
        entries.append({"second_chance": "ignored", "statements": ignored,
                        "reason": "not one of the statements the agent was told about, or a second correction of one"})
    validate_shape(merged, module.ANSWER_SCHEMA)        # holds: each replacement has the shape of one statement
    return merged, entries


def save(record, out):
    folder = Path(out) / record["run"]
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / file_name(record["agent_run"]["agent_run_id"])
    path.write_text(json.dumps(record, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    return path


NO_CALL = "No model call completed"
NO_CALL_NOTES = (       # (pattern of the error text, fixed sentence): first match wins
    (re.compile(r"content management policy|content[ _]filter|filtered|jailbreak", re.I),
     NO_CALL + ": the model provider's content filter refused the request."),
    (re.compile(r"\b40[13]\b|authenticat|unauthori[sz]ed|forbidden|permission", re.I),
     NO_CALL + ": the model refused the sign-in or the permission."),
    (re.compile(r"time ?out|timed out|AgentTimeout", re.I),
     NO_CALL + ": the model did not answer in time."),
)


def failure_note(error):
    """The record's cost_note for a run in which no model call completed: a fixed sentence chosen by
    the kind of error, never the provider's own text (which can hold a URL)."""
    for pattern, note in NO_CALL_NOTES:
        if pattern.search(str(error or "")):
            return note
    return NO_CALL + "."


def blank_result(system, prompt, error=None):
    from agents.twin_agents import harness
    provider, model, _ = harness.provider_settings()
    return {"runner": harness.runner_name(), "provider": provider, "model": model, "system": system,
            "prompt": prompt, "answer": "", "input_tokens": 0, "output_tokens": 0, "cost": None,
            "cost_note": failure_note(error), "wall_started": None, "wall_seconds": None,
            "tool_calls": [], "refused": []}


# ------------------------------------------------------------------------------------------- main

def choose_case(cases, wanted):
    if wanted:
        for c in cases:
            if wanted in (c.get("case_id"), c.get("sample_id"), c.get("trigger_id")):
                return c
        raise SystemExit("No case %s in this run. Cases: %s" % (wanted, [c.get("case_id") for c in cases]))
    return max(cases, key=lambda c: (c.get("opened_at") or "", c.get("case_id") or ""))


def answer_fault(module):
    """A check for the harness: what is wrong with the answer's form, or None."""
    def check(text):
        try:
            return validate_shape(parse_answer(text), module.ANSWER_SCHEMA)
        except ValueError as exc:
            return str(exc)
    return check


def read_question(path):
    """The chat question from --question-file: the text stripped, 1 to 1000 characters."""
    from agents.twin_agents import chat
    try:
        text = Path(path).read_text(encoding="utf-8-sig").strip()
    except OSError as exc:
        raise SystemExit("The question file %s could not be read: %s" % (path, exc))
    try:
        return chat.check_question(text)
    except ValueError as exc:
        raise SystemExit("Question refused: %s." % exc)


def run_once(args):
    _register_case_agents()
    from agents.twin_agents import chat, recall_coordination, regulatory_notification
    module = AGENTS[args.agent]
    question = None
    if module is chat:                           # read before anything else: a bad question costs no call
        if not getattr(args, "question_file", None):
            raise SystemExit("--agent %s needs --question-file <path>." % chat.AGENT)
        question = read_question(args.question_file)
    as_of = run_cursor(args.base, args.run)
    if module is quality_signal:                 # quality-signal works on e-mails, not on a case
        return run_on_inbox(args, module, as_of)
    cases = run_cases(args.base, args.run, as_of)
    if not cases:
        raise SystemExit("Run %s has no case at its cursor %s: nothing for the agent to do." % (args.run, as_of))
    case = choose_case(cases, args.case)
    # The trigger as plain text for every agent's task, never a printed record.
    case_id, trigger = case["case_id"], chat.trigger_id(case.get("sample_id") or case.get("trigger_id"))
    existing = known_agent_run_ids(args.base, args.run, as_of) | local_agent_run_ids(args.out, args.run)
    mine = [x for x in existing if x.startswith(id_prefix(args.agent, case_id))]
    if mine and not args.again and module is not chat:      # each chat question is a new run
        raise SystemExit("Agent %s already ran on %s (%s). Use --again to run it again live; both are kept."
                         % (args.agent, case_id, ", ".join(sorted(mine))))
    agent_run_id = next_agent_run_id(args.agent, case_id, existing)
    extra, subject = {}, None
    if module is chat:
        extra["question"] = question
    prompt = module.build_prompt(args.run, as_of, case_id, trigger, case.get("scope"), **extra)
    if module is chat:
        subject = {"question": question, "known": chat.task_header(args.run, as_of, case_id, trigger)}
    elif module is recall_coordination:
        subject = case
    elif module is regulatory_notification:
        subject = {"case_id": case_id, "prompt": prompt}
    print("Case %s, trigger %s, story clock %s: running %s as %s" % (case_id, trigger, as_of, args.agent, agent_run_id))
    return execute(args, module, as_of, agent_run_id, case_id, prompt, subject)


def run_on_inbox(args, module, as_of):
    """Quality Signal: one agent run per e-mail still waiting for a match (or the one named by
    --message). The record's case_id holds the inbox message id: there is no case yet."""
    inbox = run_inbox(args.base, args.run, as_of)
    if args.message:
        chosen = [m for m in inbox if m["message_id"] == args.message]
        if not chosen:
            raise SystemExit("No e-mail %s in the inbox of run %s at %s. E-mails: %s"
                             % (args.message, args.run, as_of, [m["message_id"] for m in inbox]))
    else:
        chosen = [m for m in inbox if m["state"] == "waiting" or (args.again and m["decision"] is None)]
    if not chosen:
        raise SystemExit("Run %s has no e-mail waiting for a match at its cursor %s." % (args.run, as_of))
    worst = 0
    for message in chosen:
        if message["decision"] is not None:
            print("E-mail %s was already decided by a person: not run." % message["message_id"])
            continue
        if message["proposal"] is not None and not args.again:
            print("E-mail %s already has a proposal (%s). Use --again to run again live; both are kept."
                  % (message["message_id"], message["proposal"]["agent_run_id"]))
            continue
        existing = known_agent_run_ids(args.base, args.run, as_of) | local_agent_run_ids(args.out, args.run)
        agent_run_id = next_agent_run_id(args.agent, message["message_id"], existing)
        prompt = module.build_prompt(args.run, as_of, message)
        print("E-mail %s, received %s, story clock %s: running %s as %s"
              % (message["message_id"], message["received_at"], as_of, args.agent, agent_run_id))
        worst = max(worst, execute(args, module, as_of, agent_run_id, message["message_id"], prompt, message))
    return worst


RECORDED, RECORDED_FAILED, NOT_RECORDED = 0, 1, 2      # the exit codes (module docstring)


def execute(args, module, as_of, agent_run_id, case_id, prompt, subject=None):
    """Run the agent once, check its answer, save the record and post it. Returns 0 when completed."""
    from agents.twin_agents import harness
    # The door is a process of its own: it must look for the run where this server keeps its runs.
    door_env = {k: os.environ[k] for k in ("TWIN_ROOT", "TWIN_DATA", "TWIN_RUNS",
                                             "TWIN_CASE_SOURCE", "DYNAMICS_URL",
                                             "TWIN_PROCEDURES") if os.environ.get(k)}
    result, error = None, None
    for attempt in (1, 2):                       # one retry on a model timeout
        try:
            result = harness.run_agent(module.SYSTEM, prompt, model=args.model, timeout=args.timeout,
                                       tools=module.TOOLS, check=answer_fault(module),
                                       door_args_env=door_env or None,
                                       max_calls=getattr(module, "MAX_CALLS", None),
                                       second=second_chance(module, prompt))
            error = None
            break
        except harness.AgentTimeout as exc:
            error, result = "model timeout (attempt %d): %s" % (attempt, exc), exc.partial
            print(error)
        except Exception as exc:                 # noqa: BLE001 - a failed run is recorded, not lost
            error, result = "%s: %s" % (type(exc).__name__, exc), None
            break
    if result is None or (error and not result.get("answer")):
        base = result or blank_result(module.SYSTEM, prompt, error)
        if result is not None and not result.get("_model_calls") and not result.get("input_tokens"):
            base = dict(result, cost_note=failure_note(error))   # a timeout before any model call ended
        record = build_record(args.run, as_of, agent_run_id, args.agent, case_id, base, [], status="failed",
                              answer="Run failed: %s" % error)
    else:
        status, findings, refusals, answer = check_answer(module, result, subject)
        record = build_record(args.run, as_of, agent_run_id, args.agent, case_id, result, findings, refusals,
                              status=status, answer=answer)
    model_calls = (result or {}).get("_model_calls")
    path = save(record, args.out)
    ar = record["agent_run"]
    print("Status %s. Model %s via %s, %s model calls, %s tool calls, %s in / %s out tokens, %s s."
          % (ar["status"], ar["model"], ar["provider"], model_calls, len(ar["tool_calls"]), ar["input_tokens"],
             ar["output_tokens"], ar["wall_seconds"]))
    for row in ar["refused"]:
        if row["kind"] == "second":
            print("Second chance: %s (%s)" % (row["second_chance"], row["what"]))
    if (result or {}).get("_usage"):
        print("Tokens in / out of each model call: %s" % " ".join("%s/%s" % tuple(u) for u in result["_usage"]))
    if (result or {}).get("_call_seconds"):
        print("Seconds of each model call: %s" % " ".join(str(s) for s in result["_call_seconds"]))
    for notice in (result or {}).get("_notices") or []:
        print("Runtime notice after reading %s: %s %s" % (notice["after_seq"], notice["event"], notice["detail"]))
    for f in ar["findings"]:
        print("- [%s] %s  (evidence %s)" % (f["kind"], f["title"], [e["seq"] for e in f["evidence"]]))
        if f.get("match"):
            m = f["match"]
            print("  match: sample %s, verdict %s, confidence %s, conflicts %s"
                  % (m["sample_id"], m["verdict"], m["confidence"], m["conflicts"]))
    if ar["refused"]:
        print("Refused: %d item(s)" % len(ar["refused"]))
    print("Saved: %s" % path)
    # The ledger takes a record only at the run's cursor: if the clock moved while the agent worked,
    # the record is kept in its file and not posted (the server's rule is not changed here).
    try:
        now = run_cursor(args.base, args.run)
    except (ApiError, urllib.error.URLError, OSError, KeyError) as exc:
        print("NOT IN THE LEDGER: the run's clock could not be read again before posting (%s). The run is saved "
              "in the file %s and is NOT in the ledger." % (exc, path))
        return NOT_RECORDED
    if now != as_of:
        print("NOT IN THE LEDGER: the run's clock moved from %s to %s while the agent worked. The run is saved in "
              "the file %s and is NOT in the ledger." % (as_of, now, path))
        return NOT_RECORDED
    ok, message = post_record(args.base, record)
    print(message)
    if not ok:
        print("NOT IN THE LEDGER: the run is saved in the file %s and is NOT in the ledger. Server's reason: %s"
              % (path, message))
        return NOT_RECORDED
    return RECORDED if ar["status"] == "completed" else RECORDED_FAILED


def main(argv=None):
    _register_case_agents()
    p = argparse.ArgumentParser(description="Run one twin agent on a case and record the run.")
    p.add_argument("--base", required=True, help="twin server, e.g. http://127.0.0.1:8768")
    p.add_argument("--run")
    p.add_argument("--agent", choices=sorted(AGENTS), default=lot_scoping.AGENT)
    p.add_argument("--question-file", help="chat only: a UTF-8 text file holding the question (1 to 1000 characters)")
    p.add_argument("--case", help="case id or trigger sample; default: the latest case")
    p.add_argument("--message", help="quality-signal only: one inbox message id; default: every e-mail "
                                     "still waiting for a match")
    p.add_argument("--again", action="store_true", help="run again live even if this agent already ran on the case")
    p.add_argument("--out", default=str(DEFAULT_OUT), help="folder for saved records (default agents/_out)")
    p.add_argument("--model", help="model name; default from TWIN_AGENT_MODEL or the harness")
    p.add_argument("--timeout", type=float, default=600.0, help="seconds for one agent run")
    p.add_argument("--post-file", help="post a saved record without calling a model")
    args = p.parse_args(argv)
    if args.post_file:
        record = json.loads(Path(args.post_file).read_text(encoding="utf-8"))
        ok, message = post_record(args.base, record)
        print(message)
        return RECORDED if ok else NOT_RECORDED
    if not args.run:
        p.error("--run is required unless --post-file is given")
    try:
        return run_once(args)
    except SystemExit as exc:                    # a refusal before the post: nothing is recorded
        if exc.code in (None, 0):
            return RECORDED
        if not isinstance(exc.code, int):
            print(exc.code, file=sys.stderr)
        print("NOT IN THE LEDGER: the run stopped before its record was posted.")
        return NOT_RECORDED
    except Exception as exc:                     # noqa: BLE001 - any error before or at the post
        print("NOT IN THE LEDGER: %s: %s" % (type(exc).__name__, exc))
        return NOT_RECORDED


if __name__ == "__main__":
    sys.exit(main())
