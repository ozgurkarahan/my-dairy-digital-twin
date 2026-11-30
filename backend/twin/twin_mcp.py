#!/usr/bin/env python
"""Read-only stdio MCP doors over the synthetic twin's Python reading contract."""

import asyncio
from contextlib import closing
import json
import logging
import re
import sqlite3
import time

from jsonschema import ValidationError, validate
from mcp import types
from mcp.server import Server
from mcp.server.stdio import stdio_server

try:
    from . import twin_server as api
    from . import twin_procedures as procedures
except ImportError:
    import twin_server as api
    import twin_procedures as procedures

records = api.records
LOG = logging.getLogger("twin_mcp")
SERVER = Server("twin_mcp", version="9")
LOCK = asyncio.Lock()
LIMIT = 1000
# Door (b) bounds (security review, 15 November 2026).
MAX_COLUMNS = 50                 # result columns
VALUE_BYTES = 4096               # each output text value, cut with a marker
ANSWER_BYTES = 256 * 1024        # all output rows together, then "answer cut"
SQLITE_VALUE_BYTES = 100000      # any string SQLite may build while answering
HEAP_BYTES = 512 * 1024 * 1024   # SQLite heap while the caller's query runs
INSTRUCTION_STEPS = 10000        # x 1000 VM instructions = 10 million
SECONDS = 10                     # wall-clock limit for one query


class Refused(ValueError):
    """A door refusal (door (b), or twin_procedure); its message is written here and safe to return."""


FUNCTIONS = frozenset({
    "abs", "avg", "char", "coalesce", "count", "hex", "ifnull", "instr",
    "json", "json_array", "json_array_length", "json_extract", "json_object",
    "json_quote", "json_type", "json_valid", "length", "like", "glob", "lower",
    "ltrim", "max", "min", "nullif", "quote", "replace", "round", "rtrim",
    "substr", "substring", "sum", "total", "trim", "typeof", "unicode", "upper",
})
DESCRIPTIONS = {
    "results": "Read visible lab evidence, optionally by sample or report ID.",
    "alarms": "Read rule-detected alarms and findings; discover scope trigger IDs here.",
    "scope": ("Calculate the lot list by the fixed rule from a recorded trigger. "
              "Accepts no caller lot list, SQL result, proposal or action. brief=1 gives the short form."),
    "trace": "Trace comma-separated lot IDs through recorded farms, pallets and customers.",
    "lot-status": "Read a lot's recorded stock/status, distinct from its rule verdict.",
    "events": "Read visible events between from/to story minutes, optionally for a subject.",
    "cleans": ("Read one machine's hand cleans started between from/to (at most 14 days): steps and "
               "signatures, pre-start checks, linked check swabs, and whether the rule counts each as verified."),
    "pallet": "Read the pallet's recorded chain to the customer's door, not GPS.",
    "truck": "Read a recorded shipment/trip ID, not a reusable truck registration.",
    "dictionary": "Read the timeless tracking dictionary (as_of is still required).",
    "plant": ("Read the screen's plant snapshot. Large, unpaginated; no invented counters. "
              "window_days keeps only the events, shipments, deliveries, tanker rows and lot groups of the last days."),
    "moves": ("Read vehicle trips by their recorded times: tanker rounds with their farm stops, and trucks with "
              "customer, pallets, packs and lots, for departure days in the last `days` days (default 2) up to the "
              "as_of day. Not GPS. Built only from what was recorded at or before as_of, on the built history (db) "
              "as on a run: a truck appears at its recorded load start (t_depart and t_arrive are the plan until "
              "recorded, named in `planned`; pallets and lots come with the recorded departure); a tanker run appears "
              "at its first recorded pickup with `open` and calculated t_depart and t_arrive until its arrival is "
              "recorded (named in `calculated`). A time later than as_of is always one of those named fields."),
    "lab": ("Read lab samples with their dispatch and lab receipt, lab results and milk intake tests recorded at "
            "or before as_of, for the last `days` days (default 3), and the laboratory's place (a map assumption, "
            "not a record)."),
    "clean-sheets": ("Read every machine's hand cleans started in the last `days` days (default 14, at most 31) "
                     "as the paper sheet holds them: steps done or not with who signed and when, pre-start "
                     "check, the check swabs taken, sent and reported, and the rule's verdict for a deep clean. "
                     "Only rows recorded at or before as_of."),
    "dairy": ("Read the inside of the dairy from the production records at as_of: the vats and their make orders, "
              "the pasteuriser's records, the pack runs with rate, stops, make-lots cut and offcut sources (started "
              "in the last `days` days, default 2), packs so far and the cheese made and not yet sliced. Values "
              "worked out from recorded facts say basis=calculated."),
    "assumptions": ("Read the figures the synthetic plant was built with (line speeds, shifts, pack and pallet "
                    "sizes, milk collection, deliveries, laboratory and cleaning times), each with the file and "
                    "key it comes from. Stated assumptions, not records; the same at every as_of."),
    "samples": "Read taken samples with no result visible at as_of.",
    "cases": "Read persisted as-of cases and holds; requires an existing run, never refreshes it.",
    "proposals": "Read current rule proposals in a run's ledger. Proposals are not system records.",
    "decisions": "Read named human decisions in a run's ledger and their system-record references.",
    "inbox": ("Read the laboratory e-mails a run received at or before as_of, as received (free text), each with "
              "its state: waiting for a match, match proposed (by whom), confirmed or corrected by a person (who, "
              "when). An e-mail is not a lab result until a person confirmed its match. Requires an existing run."),
    "customers": "Read effective recorded customer master data; alias of parties.",
    "parties": "Read effective customer master data and explicitly disclosed metadata gaps.",
    "farms": ("Read the effective farm master: herd size, real village and coordinates, collection round. "
              "Old fixtures have farm IDs only, with a stated gap."),
    "cold-store": ("Read one lot's pallets still in our cold store (number, SSCC, bin, packs), the pallets "
                   "already loaded, its goods receipt and its stock type. Recorded facts, not a verdict."),
    "cold-pallets": ("Read every pallet in our cold store at as_of, one item per pallet: number, SSCC, lot, packs, "
                     "bin (aisle, bay, level), put-away time, customer, the lot's packing line and hall, and the "
                     "lot's stock type (unrestricted, quality hold, blocked), with the counts. Recorded facts."),
    "silos": ("Read the raw-milk silos at as_of: each silo's level (calculated: its current lot's receipts less its "
              "draws, recorded at or before as_of) and current silo lot, and the silo lots, tanker loads received and "
              "draws into make-lots started in the last `days` days (default 2); silo_lot gives one lot's receipts "
              "and draws whatever their day."),
    "notice": ("Calculate what a notice for the given comma-separated lots would hold, from the records at as_of: "
               "each lot's product, barcode and best-before date; each customer's deliveries, packs, cases and "
               "pallets, truck by truck with pallet numbers; packs still in our cold store and on our trucks; and "
               "whether the parts add up to the packs made. No notice exists in the records and none is sent; "
               "this read does not set scope membership. Without lots the answer is empty."),
    "case-record": ("Read the quality system's record of the alarm A recall case (QC-26-0001, report 26-01159 of "
                    "sample S-26-1159), recorded at or before as_of: the case and its status history, the signed "
                    "decisions (hold, recall, release) with the lots each names, the notices sent (food authority, "
                    "customers, public) and the replies received (acknowledgements, stock reports). A system apart "
                    "from the run: the same record whatever run or db (run only refuses an as_of past the run's "
                    "clock); the run's own sign-offs are in twin_decisions. Its times are 2026-11-03T15:00 to "
                    "2026-11-05T15:35, the story days of a run on alarm A: pass the run's as_of. Notices and replies "
                    "give line_count, not their delivery lines; part=<one notice or reply id> gives that one with "
                    "its lines."),
}
COMMON = {
    "as_of": {"type": "string", "description": "Required story minute, YYYY-MM-DDTHH:MM.",
              "pattern": r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$"},
    "db": {"type": "string", "enum": ["twin", "A", "C"],
           "description": "Default twin. Omit when selecting run."},
    "run": {"type": "string", "minLength": 1,
            "description": "Existing API run name. Never creates a run; omit db."},
}
EXTRA = {
    "sample": "Sample or report ID.",
    "trigger": "Sample or report ID from twin_alarms; never an exploratory answer.",
    "lots": "Comma-separated nonempty lot IDs; this read does not set scope membership.",
    "lot": "Lot ID.",
    "from": "First event story minute (inclusive), YYYY-MM-DDTHH:MM.",
    "to": "Last event story minute (inclusive), YYYY-MM-DDTHH:MM.",
    "subject": "Event subject ID.",
    "pallet": "Pallet ID.",
    "truck": "Shipment/trip ID.",
    "equipment": "Equipment ID (machine), for example SL-3 or GR-5.",
    "brief": "Give 1 for the short form (lots and windows without per-lot evidence or clear lots).",
    "days": "Whole number of days from 1 to 999, as text (for example \"2\").",
    "window_days": "Whole number of days from 1 to 999, as text (for example \"9\").",
    "case": "Quality system case ID, for example QC-26-0001.",
    "silo_lot": "Raw-milk silo lot ID, for example RM-260919-S1.",
    "part": "One notice ID (QN-...) or reply ID (QR-...): that one only, with its delivery lines.",
}
DAY_COUNT = r"^[1-9][0-9]{0,2}$"   # the API's own test for days and window_days


def _schema(required=(), optional=(), extra=None):
    properties = dict(COMMON)
    properties.update({key: {"type": "string", "minLength": 1, "description": EXTRA[key]}
                       for key in sorted(set(required) | set(optional)) if key in EXTRA})
    if "brief" in properties:
        properties["brief"]["enum"] = ["1"]
    for key in ("days", "window_days"):
        if key in properties:
            properties[key]["pattern"] = DAY_COUNT
    properties.update(extra or {})
    return {
        "type": "object", "properties": properties,
        "required": ["as_of", *sorted(required)], "additionalProperties": False,
        "not": {"required": ["db", "run"]},
    }


def _tool(name, description, schema):
    return types.Tool(
        name=name, description=description, inputSchema=schema,
        annotations=types.ToolAnnotations(
            readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False),
    )


TOOLS = {
    "twin_" + endpoint.replace("-", "_"): _tool(
        "twin_" + endpoint.replace("-", "_"), "Door (a). " + description,
        _schema(*api.INPUTS[endpoint]))
    for endpoint, description in DESCRIPTIONS.items()
}
TOOLS["twin_model"] = _tool(
    "twin_model",
    "Describe the tracking SELECT model from trk_dictionary, including columns and time rules. "
    "Metadata is timeless; this door (b) answer is marked not checked.",
    _schema())
TOOLS["twin_select"] = _tool(
    "twin_select",
    "Door (b): one read-only SELECT over as-of tracking snapshots only. "
    "For exploration, never scope or actions. Every answer is marked not checked. "
    "Use twin_model for tables; add ORDER BY for a meaningful limited subset.",
    _schema(("sql",), extra={
        "sql": {"type": "string", "minLength": 1, "maxLength": 16000,
                "description": "One SELECT over trk_ tables. No PRAGMA, writes or source tables."},
        "limit": {"type": "integer", "minimum": 1, "maximum": LIMIT, "default": 100,
                  "description": "Maximum output rows, enforced outside the supplied SELECT."},
    }))
ENDPOINTS = {"twin_" + key.replace("-", "_"): key for key in DESCRIPTIONS}

# twin_procedure (plan-incident-supervisor.md, task 2N): the dairy's controlled documents in procedures/,
# read through twin_procedures only. Not a read of the server: a document is not a record of a run, so
# the tool takes no run, db or as_of and always reads the current master. Its answer carries the
# document's version and hash, and the harness keeps that answer in the agent run's record, so a
# replay shows which text applied. Three forms, each small (measured on the eight documents of
# 17 November 2026): no argument, the list of documents (about 0.7 KB); doc alone, that document's
# header and section titles, no text (at most about 2 KB, NT-01); doc and section, that section's
# exact text (at most about 4.3 KB, RP-01 §4). Never a whole document.
PROCEDURE_DOC = r"^[A-Z]{2}-[0-9]{2}$"
PROCEDURE_SECTION = r"^[0-9]{1,3}(\.[0-9]{1,3})?$"
PROCEDURE_NOTE = ("A controlled document of the dairy: it says what the procedure is, read from the current "
                  "master. It is not a record of what happened to any lot, sample or machine.")
TOOLS["twin_procedure"] = _tool(
    "twin_procedure",
    "Door (a). Reads one section of the cooperative's controlled recall documents (RP-01 procedure, AP-01 "
    "approvals, NT-01 wording, SC-01 scope, EM-01 Listeria response, HR-01 hold and release, IM-01 incident "
    "team, TR-01 mock recall), exact text with the document's version. The documents describe the "
    "procedure; they are not records of what happened. With doc alone: that document's sections (number "
    "and title, no text); with no argument: the list of documents. Takes no run, db or as_of.",
    {"type": "object", "properties": {
        "doc": {"type": "string", "minLength": 5, "maxLength": 5, "pattern": PROCEDURE_DOC,
                "description": "Document number, for example RP-01. Omit to list the documents."},
        "section": {"type": "string", "minLength": 1, "maxLength": 7, "pattern": PROCEDURE_SECTION,
                    "description": "Section number, for example 4 or 4.3, as listed by doc alone. Needs doc."},
    }, "additionalProperties": False})


def _procedure_args(arguments):
    """(doc, section) or Refused with a plain sentence. Nothing is opened before this passes, and a
    refused value is never repeated (it may be long or hostile)."""
    arguments = {} if arguments is None else arguments
    if not isinstance(arguments, dict):
        raise Refused("twin_procedure takes an object with doc and section.")
    extra = sorted(set(arguments) - {"doc", "section"})
    if extra:
        raise Refused("twin_procedure takes only doc and section, no run, db or as_of: a document is not "
                      "a record of the run.")
    doc, section = arguments.get("doc"), arguments.get("section")
    if doc is not None and not (isinstance(doc, str) and doc.isascii() and re.fullmatch(PROCEDURE_DOC[1:-1], doc)):
        raise Refused("doc must be a document number: two capital letters, a hyphen and two digits, for "
                      "example RP-01. twin_procedure with no argument lists the documents.")
    if section is not None and not (isinstance(section, str) and section.isascii()
                                    and re.fullmatch(PROCEDURE_SECTION[1:-1], section)):
        raise Refused("section must be a section number, for example 4 or 4.3. twin_procedure with doc "
                      "alone lists that document's sections.")
    if section is not None and doc is None:
        raise Refused("section needs doc: give the document number too, for example doc RP-01.")
    validate(arguments, TOOLS["twin_procedure"].inputSchema)      # the declared schema, as a second check
    return doc, section


PROCEDURES_UNREADABLE = "The cooperative's procedures cannot be read now."
_PROCEDURES_FAULT = {"logged": None}      # the last fault written to the log: each new fault once


def _documents(doc=None):
    """(rows of the folder, the whole document ``doc`` or None), read through twin_procedures. A folder
    that cannot be read or a master that does not parse gives ONE fixed sentence: nothing of a file or of
    the parser's message reaches the agent (review 2K, F2). The detail goes to the door's log once."""
    try:
        rows = procedures.list_docs()
        whole = procedures.read_doc(doc) if doc in {r["number"] for r in rows} else None
    except (procedures.ProcedureError, OSError, UnicodeError) as exc:
        detail = "%s: %s" % (type(exc).__name__, exc)
        if _PROCEDURES_FAULT["logged"] != detail:
            _PROCEDURES_FAULT["logged"] = detail
            LOG.warning("twin_procedure: the procedures cannot be read: %r", detail)
        raise Refused(PROCEDURES_UNREADABLE) from None
    if _PROCEDURES_FAULT["logged"] is not None:
        _PROCEDURES_FAULT["logged"] = None
        LOG.warning("twin_procedure: the procedures can be read again.")
    return rows, whole


def procedure(arguments):
    """The answer of twin_procedure in its three forms (see PROCEDURE_NOTE and the comment above)."""
    doc, section = _procedure_args(arguments)
    rows, whole = _documents(doc)
    if doc is None:
        return {"synthetic": True, "note": PROCEDURE_NOTE, "documents": [
            {"number": r["number"], "title": r["title"], "version": r["version"]} for r in rows]}
    if whole is None:
        raise Refused("There is no document %s. The documents are %s." % (doc, ", ".join(r["number"] for r in rows)))
    head = {"synthetic": True, "note": PROCEDURE_NOTE, "number": whole["number"], "title": whole["title"],
            "version": whole["version"], "hash": whole["hash"]}
    if section is None:
        return {**head, "sections": [{"section": s["id"], "title": s["title"]} for s in whole["sections"]]}
    # The same fields as twin_procedures.read_section, from the one reading of the document above.
    part = next((s for s in whole["sections"] if s["id"] == section), None)
    if part is None:
        ids = [s["id"] for s in whole["sections"]]
        top = section.split(".")[0]
        if top in ids:
            listed = "its sections under %s are %s" % (top, ", ".join(i for i in ids if i.split(".")[0] == top))
        else:
            listed = "its sections are " + ", ".join(i for i in ids if "." not in i)
        raise Refused("%s has no section %s; %s." % (doc, section, listed))
    return {**head, "section": part["id"], "section_title": part["title"], "text": part["text"]}


def _procedure_text(payload):
    # Not api._json_text: the documents' own characters (§, ·, ø) stay as written, so the text the model
    # reads and the record keeps is the document's text, and the Supervisor's quote check finds "§5.2".
    return json.dumps(payload, sort_keys=True, ensure_ascii=False, allow_nan=False)


def _selection(params):
    at = api._time(params["as_of"])
    if "run" in params:
        path, ledger = api._run_paths(params["run"])
        # Same cursor rule as the API: a run holds records only up to its cursor.
        selected = {"run": params["run"], "cursor": api._run_cursor(ledger, at)}
    else:
        label = params.get("db", "twin")
        path, selected = api.DATABASES[label], {"db": label}
    return path, {"synthetic": True, **selected, "as_of": at}


def _quote(name):
    if not re.fullmatch(r"trk_[a-z_]+", name):
        raise ValueError("Invalid tracking table name in schema.")
    return '"' + name + '"'


def _tables(conn):
    return [row[0] for row in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name GLOB 'trk_*' ORDER BY name")]


def _columns(conn, name):
    return list(conn.execute("PRAGMA table_info(" + _quote(name) + ")"))


def model(params):
    path, envelope = _selection(params)
    records.use_db(path)
    try:
        conn = records._conn()
        dictionary = api.dictionary(params["as_of"])
        tables = []
        for name in _tables(conn):
            entries = [row for row in dictionary if row["table_name"] == name]
            tables.append({
                "name": name,
                "columns": [{"name": col["name"], "type": col["type"],
                             "dictionary": [row for row in entries
                                            if row["column_name"] == col["name"]]}
                            for col in _columns(conn, name)],
                "dictionary": entries,
                "timeless": name == "trk_dictionary",
            })
        return {**envelope, "mark": "not checked", "data": {
            "tables": tables,
            "visibility": "t_recorded <= as_of; source-scoped superseded rows removed. "
                          "Equipment, parties and farms also use valid_from <= as_of < valid_to.",
            "metadata": "trk_dictionary is timeless. Empty dictionary entries mean undocumented.",
            "functions": sorted(FUNCTIONS),
            "row_limit": {"default": 100, "maximum": LIMIT},
            "use": "Exploration only. Named scope re-reads recorded evidence, not this answer.",
        }}
    finally:
        records.use_db(api.DATABASES["twin"])


def _snapshot(target, source, at):
    # Copy visible rows, not SQL text: subqueries and joins cannot bypass the clock.
    for name in _tables(source):
        columns = _columns(source, name)
        names = {col["name"] for col in columns}
        quoted = _quote(name)
        target.execute("CREATE TABLE " + quoted + " (" + ",".join(
            '"' + col["name"].replace('"', '""') + '" ' + col["type"] for col in columns) + ")")
        if name == "trk_dictionary":
            sql, args = "SELECT * FROM " + quoted, ()
            order = ",".join(str(i + 1) for i in range(len(columns)))
        else:
            if not {"t_recorded", "source_table", "source_record_id", "supersedes"} <= names:
                raise ValueError("Tracking table lacks the as-of contract: " + name)
            sql = (
                "SELECT r.* FROM " + quoted + " r LEFT JOIN "
                "(SELECT DISTINCT source_table,supersedes FROM " + quoted +
                " WHERE supersedes IS NOT NULL AND t_recorded<=?) s ON "
                "s.source_table=r.source_table AND s.supersedes=r.source_record_id "
                "WHERE r.t_recorded<=? AND s.supersedes IS NULL")
            args = (at, at)
            if name in {"trk_equipment", "trk_parties", "trk_farms"}:
                sql += " AND r.valid_from<=? AND (r.valid_to IS NULL OR r.valid_to>?)"
                args += (at, at)
            order = "r.row_id"
        target.executemany("INSERT INTO " + quoted + " VALUES (" +
                           ",".join("?" for _ in columns) + ")",
                           source.execute(sql + " ORDER BY " + order, args))


def _select_authorizer(action, arg1, arg2, database, source):
    if action == sqlite3.SQLITE_SELECT:
        return sqlite3.SQLITE_OK
    # SQLite reports database=None for a count(*) table read with no columns.
    if (action == sqlite3.SQLITE_READ and arg1.startswith("trk_")
            and (database == "main" or (database is None and arg2 == ""))):
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_FUNCTION and arg2.lower() in FUNCTIONS:
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def _check_sql(sql):
    """Refuse what could escape or rewrite the statement: comments, parameter
    markers and semicolons, outside quoted text. Quoted text is skipped exactly
    as SQLite reads it ('' and "" escape a quote; [..] and `..` quote names)."""
    if not re.match(r"\s*SELECT\b", sql, re.IGNORECASE):
        raise Refused("Door (b) accepts one SELECT only, starting with SELECT.")
    i, n = 0, len(sql)
    while i < n:
        ch = sql[i]
        if ch in "'\"`[":
            close = "]" if ch == "[" else ch
            j = i + 1
            while True:
                j = sql.find(close, j)
                if j < 0:
                    raise Refused("Quoted text or name is not closed.")
                if close != "]" and sql.startswith(close * 2, j):
                    j += 2
                    continue
                break
            i = j + 1
            continue
        if sql.startswith("--", i) or sql.startswith("/*", i):
            raise Refused("Comments (-- and /* */) are not accepted in door (b) SQL.")
        if ch == ";":
            raise Refused("Semicolons are not accepted: send one SELECT, with no trailing semicolon.")
        if ch in "?:@$#":
            raise Refused("Parameter markers (?, :name, @name, $name) are not accepted; "
                          "write values as literals.")
        i += 1


def _cell(value):
    """One output value, cut to VALUE_BYTES with a marker. Returns (value, was cut)."""
    if isinstance(value, str):
        raw = value.encode("utf-8")
        if len(raw) > VALUE_BYTES:
            kept = raw[:VALUE_BYTES].decode("utf-8", errors="ignore")
            return kept + " [value cut: %d of %d bytes shown]" % (VALUE_BYTES, len(raw)), True
    return value, False


def select(params):
    path, envelope = _selection(params)
    sql = params["sql"]
    _check_sql(sql)
    limit = params.get("limit", 100)
    records.use_db(path)
    try:
        with closing(sqlite3.connect(":memory:")) as conn:
            _snapshot(conn, records._conn(), params["as_of"])
            conn.execute("PRAGMA query_only=ON")
            heap = conn.execute("PRAGMA hard_heap_limit").fetchone()[0]
            conn.execute("PRAGMA hard_heap_limit=%d" % HEAP_BYTES)
            conn.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, SQLITE_VALUE_BYTES)
            conn.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, 17000)
            conn.setlimit(sqlite3.SQLITE_LIMIT_EXPR_DEPTH, 100)
            conn.setlimit(sqlite3.SQLITE_LIMIT_COLUMN, MAX_COLUMNS)
            conn.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 1)
            budget = INSTRUCTION_STEPS
            deadline = time.monotonic() + SECONDS

            def progress():
                nonlocal budget
                budget -= 1
                return int(budget <= 0 or time.monotonic() > deadline)

            conn.set_progress_handler(progress, 1000)
            conn.set_authorizer(_select_authorizer)
            try:
                # The caller's statement runs as sent: no string wrapping. The
                # row limit is enforced by fetching at most limit+1 rows here.
                cursor = conn.execute(sql, ())
                columns = [col[0] for col in cursor.description or ()]
                if len(columns) > MAX_COLUMNS:
                    raise Refused("Too many result columns: %d (at most %d)."
                                  % (len(columns), MAX_COLUMNS))
                rows, size, cut_values, answer_cut = [], 0, 0, None
                while len(rows) <= limit:
                    row = cursor.fetchone()
                    if row is None:
                        break
                    if len(rows) == limit:
                        rows.append(None)  # only proves there is more
                        break
                    out = []
                    for value in row:
                        value, cut = _cell(value)
                        cut_values += cut
                        out.append(value)
                    size += len(api._json_text(out)) + 1
                    if size > ANSWER_BYTES:
                        answer_cut = ("Answer cut at %d bytes after %d rows; select fewer or "
                                      "shorter columns, or narrow the query." % (ANSWER_BYTES, len(rows)))
                        break
                    rows.append(out)
            except sqlite3.Error as exc:
                if "interrupted" in str(exc):
                    raise Refused("Query stopped: over the instruction budget or the %d-second "
                                  "time limit." % SECONDS) from None
                if "too many columns" in str(exc):
                    raise Refused("Too many result columns (at most %d)." % MAX_COLUMNS) from None
                if "too big" in str(exc):
                    raise Refused("A value is too long: SQLite builds at most %d bytes per value."
                                  % SQLITE_VALUE_BYTES) from None
                raise
            except MemoryError:
                raise Refused("Query stopped: over the memory limit.") from None
            finally:
                conn.set_progress_handler(None, 0)
                conn.set_authorizer(None)
                conn.execute("PRAGMA hard_heap_limit=%d" % heap)
            more = bool(rows) and rows[-1] is None
            rows = [r for r in rows if r is not None]
            return {**envelope, "mark": "not checked", "data": {
                "columns": columns, "rows": rows, "limit": limit,
                "truncated": more or answer_cut is not None,
                "values_cut": cut_values, "answer_cut": answer_cut,
            }}
    finally:
        records.use_db(api.DATABASES["twin"])


_PATHS = re.compile(r"(?:[A-Za-z]:[\\/]|\\\\|/(?:[^\s/'\"]+/)+|\S*\\\S*)[^\s'\"]*")


def _safe_message(exc):
    """A short message for the caller, with no file path. Details stay in the log."""
    if isinstance(exc, ValidationError):
        message = "Invalid input: " + exc.message
    elif isinstance(exc, (api.APIError, Refused)):
        message = str(exc)
    elif isinstance(exc, sqlite3.Error):
        message = "SQL failed: " + (str(exc).splitlines() or ["unknown error"])[0]
    elif isinstance(exc, TypeError) or (isinstance(exc, ValueError) and "JSON" in str(exc)):
        message = "The answer holds a value that cannot be sent as JSON (use hex() for binary)."
    elif isinstance(exc, ValueError) and not isinstance(exc, OSError):
        message = str(exc)
    else:
        message = "Read failed; see the server log."
    message = _PATHS.sub("<path>", message)
    return message if len(message) <= 300 else message[:297] + "..."


@SERVER.list_tools()
async def list_tools():
    return list(TOOLS.values())


@SERVER.call_tool(validate_input=False)
async def call_tool(name, arguments):
    # The query layer owns a process-global connection. Never interleave tools.
    async with LOCK:
        unchecked = name in {"twin_select", "twin_model"}
        try:
            if name not in TOOLS:
                raise ValueError("Unknown reading tool; intake, advance and run creation are not exposed.")
            if name == "twin_procedure":                 # its own plain checks first, then its schema
                payload = procedure(arguments)
                text = _procedure_text(payload)
                return types.CallToolResult(
                    isError=False, structuredContent=payload,
                    content=[types.TextContent(type="text", text=text)])
            validate(arguments, TOOLS[name].inputSchema)
            if name == "twin_select":
                payload = select(arguments)
            elif name == "twin_model":
                payload = model(arguments)
            else:
                payload = api.answer(ENDPOINTS[name], arguments)
            text = api._json_text(payload)
        except Exception as exc:  # every failure becomes a short, path-free tool error
            expected = isinstance(exc, (ValidationError, api.APIError, Refused, procedures.ProcedureError))
            LOG.warning("Read refused/failed (%s): %s", name, exc, exc_info=not expected)
            payload = {"synthetic": True, "error": _safe_message(exc)}
            if isinstance(exc, api.APIError):
                payload["status"] = exc.status
            if unchecked:
                payload["mark"] = "not checked"
            return types.CallToolResult(
                isError=True, structuredContent=payload,
                content=[types.TextContent(type="text", text=api._json_text(payload))])
        return types.CallToolResult(
            isError=False, structuredContent=payload,
            content=[types.TextContent(type="text", text=text)])


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await SERVER.run(read_stream, write_stream, SERVER.create_initialization_options())


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    asyncio.run(main())
