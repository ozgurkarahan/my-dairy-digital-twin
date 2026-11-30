#!/usr/bin/env python
"""Loopback-only synthetic records API; the live plant writes run copies only."""

import argparse
from contextlib import closing
import hmac
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import os
from pathlib import Path
import re
import socket
import sqlite3
import time
from urllib.parse import parse_qs, unquote, urlsplit

try:
    from . import twin_paths as paths
except ImportError:
    import twin_paths as paths
import query_records as records  # frozen old simulator, found through twin_paths
try:
    from . import twin_rules as rules
    from . import twin_engine as engine
    from . import twin_jobs as jobs
    from . import twin_procedures as procedures
except ImportError:
    import twin_rules as rules
    import twin_engine as engine
    import twin_jobs as jobs
    import twin_procedures as procedures
# The split modules (#142). A name imported as itself (`X as X`) is a re-export: other files read it here.
try:
    from .twin_state import (
        APIError, DATABASES, LOG, MAX_RUNS as MAX_RUNS, TEMP_PREFIX as TEMP_PREFIX, WORK, _connect, _insert,
        _json_text as _json_text, _pending, _room, _run_cursor, _run_paths, _serial, _time, _tracking)
except ImportError:
    from twin_state import (
        APIError, DATABASES, LOG, MAX_RUNS as MAX_RUNS, TEMP_PREFIX as TEMP_PREFIX, WORK, _connect, _insert,
        _json_text as _json_text, _pending, _room, _run_cursor, _run_paths, _serial, _time, _tracking)
try:
    from .twin_reads import (
        CLEANS_MAX_DAYS, NOTICE_MAX_LOTS, SHEETS_DAYS, SHEETS_MAX_DAYS, _minutes, _plant_equipment as _plant_equipment,
        _sort, case_record, case_source as case_source, clean_sheets, cleans, cold_pallets, customers, dairy,
        dictionary, events, farms, lab, moves, pallet_location, parties as parties, plant, s6_notice, scope_brief,
        silos)
except ImportError:
    from twin_reads import (
        CLEANS_MAX_DAYS, NOTICE_MAX_LOTS, SHEETS_DAYS, SHEETS_MAX_DAYS, _minutes, _plant_equipment as _plant_equipment,
        _sort, case_record, case_source as case_source, clean_sheets, cleans, cold_pallets, customers, dairy,
        dictionary, events, farms, lab, moves, pallet_location, parties as parties, plant, s6_notice, scope_brief,
        silos)
try:
    from .twin_assumption_reads import assumptions
except ImportError:
    from twin_assumption_reads import assumptions
try:
    from .twin_procedure_reads import (
        PROCEDURES, PROCEDURES_UNREADABLE, PROCEDURE_READS, _playbook, _procedure_route, _procedure_rows,
        procedure_file, procedure_read)
except ImportError:
    from twin_procedure_reads import (
        PROCEDURES, PROCEDURES_UNREADABLE, PROCEDURE_READS, _playbook, _procedure_route, _procedure_rows,
        procedure_file, procedure_read)
try:
    from .twin_ledger import (
        MATCH_FIELDS as MATCH_FIELDS, _inbox, _ledger_actions, _ledger_agent_runs, _ledger_cases,
        _reads_positive as _reads_positive)
except ImportError:
    from twin_ledger import (
        MATCH_FIELDS as MATCH_FIELDS, _inbox, _ledger_actions, _ledger_agent_runs, _ledger_cases,
        _reads_positive as _reads_positive)
try:
    from .twin_supervisor import (
        STAGE_SIGNED as STAGE_SIGNED, STAGE_WITHDRAWN as STAGE_WITHDRAWN, SUPERVISOR_LOG_LIMIT as SUPERVISOR_LOG_LIMIT,
        _chain_read_state, _chain_write_log, _close_interrupted, _mail_attempt, _mail_state, _start_agent_job,
        _stop_chain, _write_stage as _write_stage, supervisor_log, supervisor_log_write as supervisor_log_write,
        supervisor_procedure)
except ImportError:
    from twin_supervisor import (
        STAGE_SIGNED as STAGE_SIGNED, STAGE_WITHDRAWN as STAGE_WITHDRAWN, SUPERVISOR_LOG_LIMIT as SUPERVISOR_LOG_LIMIT,
        _chain_read_state, _chain_write_log, _close_interrupted, _mail_attempt, _mail_state, _start_agent_job,
        _stop_chain, _write_stage as _write_stage, supervisor_log, supervisor_log_write as supervisor_log_write,
        supervisor_procedure)
try:
    from . import twin_run
    from .twin_run import (
        INBOX_SOURCE_SHAPE as INBOX_SOURCE_SHAPE, INBOX_SOURCE_TWICE as INBOX_SOURCE_TWICE, _advance_with_holds,
        _clock_waits, _create_run, _parse_email, _project, _receive_email, _register_result, _step_run)
except ImportError:
    import twin_run
    from twin_run import (
        INBOX_SOURCE_SHAPE as INBOX_SOURCE_SHAPE, INBOX_SOURCE_TWICE as INBOX_SOURCE_TWICE, _advance_with_holds,
        _clock_waits, _create_run, _parse_email, _project, _receive_email, _register_result, _step_run)
try:
    from .twin_agent_runs import (
        AGENT_NAMES as AGENT_NAMES, AGENT_RUNS_LIMIT as AGENT_RUNS_LIMIT,
        AGENT_TOOL_ANSWER_LIMIT as AGENT_TOOL_ANSWER_LIMIT, AGENT_TOOL_CALLS_LIMIT as AGENT_TOOL_CALLS_LIMIT,
        TIE_NEGATIVE as TIE_NEGATIVE, TIE_NUMBER as TIE_NUMBER, TIE_POSITIVE as TIE_POSITIVE, TIE_RECORD as TIE_RECORD,
        _agent_record as _agent_record, _mail_plain as _mail_plain, _mail_sample_numbers as _mail_sample_numbers,
        _match_tie_problems as _match_tie_problems, _record_agent_run,
        _record_value_patterns as _record_value_patterns)
except ImportError:
    from twin_agent_runs import (
        AGENT_NAMES as AGENT_NAMES, AGENT_RUNS_LIMIT as AGENT_RUNS_LIMIT,
        AGENT_TOOL_ANSWER_LIMIT as AGENT_TOOL_ANSWER_LIMIT, AGENT_TOOL_CALLS_LIMIT as AGENT_TOOL_CALLS_LIMIT,
        TIE_NEGATIVE as TIE_NEGATIVE, TIE_NUMBER as TIE_NUMBER, TIE_POSITIVE as TIE_POSITIVE, TIE_RECORD as TIE_RECORD,
        _agent_record as _agent_record, _mail_plain as _mail_plain, _mail_sample_numbers as _mail_sample_numbers,
        _match_tie_problems as _match_tie_problems, _record_agent_run,
        _record_value_patterns as _record_value_patterns)
try:
    from .twin_decisions import (
        APPROVE_BY_HAND as APPROVE_BY_HAND, APPROVE_CHANGED as APPROVE_CHANGED, APPROVE_DONE as APPROVE_DONE,
        APPROVE_NOT_IN_FORCE as APPROVE_NOT_IN_FORCE, APPROVE_NOT_PLANNED as APPROVE_NOT_PLANNED,
        APPROVE_NO_DRAFT as APPROVE_NO_DRAFT, APPROVE_ROLE as APPROVE_ROLE, APPROVE_SHAPE as APPROVE_SHAPE,
        DECISION_ROLE as DECISION_ROLE, DOOR_CHANNEL as DOOR_CHANNEL, DOOR_NEEDED as DOOR_NEEDED,
        DOOR_SIGNED_IN as DOOR_SIGNED_IN, _awaiting_result as _awaiting_result, _decide)
except ImportError:
    from twin_decisions import (
        APPROVE_BY_HAND as APPROVE_BY_HAND, APPROVE_CHANGED as APPROVE_CHANGED, APPROVE_DONE as APPROVE_DONE,
        APPROVE_NOT_IN_FORCE as APPROVE_NOT_IN_FORCE, APPROVE_NOT_PLANNED as APPROVE_NOT_PLANNED,
        APPROVE_NO_DRAFT as APPROVE_NO_DRAFT, APPROVE_ROLE as APPROVE_ROLE, APPROVE_SHAPE as APPROVE_SHAPE,
        DECISION_ROLE as DECISION_ROLE, DOOR_CHANNEL as DOOR_CHANNEL, DOOR_NEEDED as DOOR_NEEDED,
        DOOR_SIGNED_IN as DOOR_SIGNED_IN, _awaiting_result as _awaiting_result, _decide)

DECK = paths.FRONTEND        # the folder served as pages (the name is kept for the tests)
PORT = 8766
TIMEOUT = 10                  # seconds a connection may stay silent
INPUTS = {
    "results": (set(), {"sample"}),
    "alarms": (set(), set()),
    "scope": ({"trigger"}, {"brief"}),
    "trace": ({"lots"}, set()),
    "lot-status": ({"lot"}, set()),
    "events": ({"from", "to"}, {"subject"}),
    "cleans": ({"equipment", "from", "to"}, set()),
    "pallet": ({"pallet"}, set()),
    "truck": ({"truck"}, set()),
    "dictionary": (set(), set()),
    "plant": (set(), {"window_days"}),
    "moves": (set(), {"days"}),
    "lab": (set(), {"days"}),
    "clean-sheets": (set(), {"days"}),
    "dairy": (set(), {"days"}),
    "assumptions": (set(), set()),
    "samples": (set(), set()),
    "cases": (set(), set()),
    "customers": (set(), set()),
    "parties": (set(), set()),
    "farms": (set(), set()),
    "cold-store": ({"lot"}, set()),
    "cold-pallets": (set(), set()),
    "silos": (set(), {"days", "silo_lot"}),
    "proposals": (set(), set()),
    "decisions": (set(), set()),
    "notice": (set(), {"lots"}),
    "case-record": (set(), {"case", "part"}),
    "inbox": (set(), set()),
}
# Wave 5b (issue #64): the other doors (Teams, Copilot). A decision keeps through which door it came (channel) and who
# was signed in there (signed_in_as); a row written before reads as "page". A channel other than "page", and a start of
# agents without the page's origin, need the door token: read once from TWIN_DOOR_TOKEN when the server is made, taken
# out of the process's environment (no agent process inherits it), sent as "Authorization: Bearer <token>", compared
# in constant time, never logged and never answered. None set, or one shorter than DOOR_TOKEN_MIN: no door at all.
# What it protects is the truth of the mark "through Teams", nothing more: any local program can write to the twin.
DOOR_TOKEN_ENV = "TWIN_DOOR_TOKEN"
DOOR_TOKEN_MIN = 32
DOOR_NONE = "This twin has no door token: only the page can write here."
DOOR_WRONG = "The door token is not accepted."
DOOR_SHAPE = "Send the door token once, as Authorization: Bearer followed by the token."
DOOR_TOKEN_SHORT = "The door token in TWIN_DOOR_TOKEN is shorter than %d characters: the twin has no door."
RUNS_LOCK = ".server.lock"    # #113: one server per runs folder; this file in it is locked for the server's life
RUNS_TAKEN = ("Another twin server already uses the runs folder %s. One server per runs folder: stop that server, "
              "or set TWIN_RUNS to another folder.")
# Stage 7: the ledger's agent runs. Kept out of INPUTS on purpose: INPUTS is
# also the list of the MCP door's reading tools, and an agent does not read
# the record of agent runs.
AGENT_READS = {"agent-runs": (set(), {"id"})}
BODY_LIMIT = 65536
AGENT_BODY_LIMIT = 4 * 1024 * 1024   # POST agent-runs only: a run carries its tools' whole answers
TIMING = bool(os.environ.get("TWIN_TIMING"))   # one log line per API request: where its time went
# Tests only (#97): TWIN_PLAIN_MAP=1 (set by tests/twin/_support.py) serves twin.html with one more line before
# twin-page.js, window.TWIN_MAP_STYLE, so the map's background is the one-layer local style
# frontend/data/map-plain-style.json instead of tiles.openfreemap.org: the browser checks need no network.
# Not set (a person's server): twin.html is served as it is on disk.
PLAIN_MAP = os.environ.get("TWIN_PLAIN_MAP", "") not in ("", "0")
PLAIN_MAP_AT = b'<script src="twin-page.js"'
PLAIN_MAP_LINE = b'<script>window.TWIN_MAP_STYLE="data/map-plain-style.json"</script>\n'


def _encode(value):
    return (json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False) + "\n").encode("utf-8")


def _work(function, *args):
    """Do one read or write and put its answer into bytes, all under the lock, so nothing another
    request does can reach the answer before it is fixed. Returns the bytes (None when the encoding
    failed), the encoding's error (to raise where it was raised before) and the seconds spent
    waiting for the lock, working and encoding."""
    asked = time.perf_counter()
    with WORK:
        began = time.perf_counter()
        payload = function(*args)
        done = time.perf_counter()
        try:
            body, error = _encode(payload), None
        except Exception as exc:
            body, error = None, exc
        return body, error, (began - asked, done - began, time.perf_counter() - done)


@_serial
def write(endpoint, params, door=False):
    """Narrow run operations; no fixture/database-path selector. `door`: the request carried the right door token
    (wave 5b); it only lets a decision name a channel other than "page"."""
    if endpoint != "runs" and isinstance(params, dict) and isinstance(params.get("run"), str):
        # Review 3F, F2 and F3: a chain cut by a server stop is closed before ANY write to its run (actions,
        # agent-runs, inbox, advance, intake): before the clock can move and before any row is written, so the
        # closing row carries the clock the chain was cut at and nothing lands inside the cut step.
        _close_interrupted(params["run"])
    if endpoint == "actions":
        return _decide(params, door)
    if endpoint == "agent-runs":
        return _record_agent_run(params)
    if endpoint == "inbox":
        return _receive_email(params)
    required = {"runs": {"run", "as_of"}, "advance": {"run", "as_of"},
                "intake": {"run", "as_of", "email"}}
    if endpoint not in required:
        raise APIError(405, "This route does not accept POST.")
    if (not isinstance(params, dict) or set(params) != required[endpoint]
            or any(not isinstance(v, str) or not v for v in params.values())):
        raise APIError(400, "Use exactly " + ", ".join(sorted(required[endpoint])) + ".")
    at, name = _time(params["as_of"]), params["run"]
    if endpoint in {"advance", "intake"} and _clock_waits(name, at, always=endpoint == "advance"):
        raise APIError(409, jobs.ADVANCE_WAITS)        # the agent posts its record at this cursor
    if endpoint == "runs":
        data = _create_run(name, at)
        return {"synthetic": True, "run": name, "cursor": data["cursor"], "as_of": at, "data": data}
    path, ledger = _run_paths(name)
    parsed = _parse_email(params["email"]) if endpoint == "intake" else None
    records.use_db(DATABASES["twin"])
    with closing(_connect(path, "rw")) as conn:
        conn.execute("PRAGMA journal_mode=DELETE")
        conn.execute("ATTACH DATABASE ? AS ledger", (str(ledger),))
        conn.execute("PRAGMA ledger.journal_mode=DELETE")
        engine.attach_state(conn, path)
        conn.execute("PRAGMA plant.journal_mode=DELETE")
        try:
            conn.execute("BEGIN IMMEDIATE")
            cursor = conn.execute("SELECT value FROM ledger.meta WHERE key='cursor'").fetchone()[0]
            if endpoint == "advance" and at <= cursor:
                data = {"advanced": False, "cursor": cursor,
                        **_ledger_cases(conn, at, "ledger.")}
                conn.rollback()
            else:
                duplicate = None
                if parsed:
                    sid, verdict, report = parsed
                    duplicate = conn.execute(
                        "SELECT * FROM intake_inbox WHERE sample_id=?", (sid,)).fetchone()
                    if duplicate:
                        if duplicate["email"] != params["email"] or duplicate["received_at"] != at:
                            raise APIError(409, "This sample has already been reported.")
                    else:
                        if at < cursor:
                            raise APIError(409, "Intake cannot precede the run cursor.")
                        _step_run(conn, path, at, cursor)
                        with _tracking(conn, path):
                            sample = next((s for s in _pending(at) if s["sample_id"] == sid), None)
                        if sample is None:
                            raise APIError(409, "Sample is not pending at this clock.")
                        _insert(conn, "intake_inbox", {
                            "message_id": "EMAIL/" + sid, "sample_id": sid, "received_at": at,
                            "email": params["email"], "result": verdict, "report_text": report,
                        })
                        _register_result(conn, sample, verdict, report, at)
                        _project(conn, path, at)      # the result's evidence row, by the engine's projection
                if not duplicate:
                    if not parsed:
                        _advance_with_holds(conn, path, at, cursor)
                    twin_run._refresh(conn, path, at)
                    conn.execute("UPDATE ledger.meta SET value=? WHERE key='cursor'", (at,))
                    conn.commit()
                else:
                    conn.rollback()
                with _tracking(conn, path):
                    detection = next((r for r in rules.detect(at)
                                      if parsed and r["sample_id"] == parsed[0]), None)
                data = {"cursor": cursor if duplicate else at,
                        "advanced": not bool(duplicate),
                        **_ledger_cases(conn, at, "ledger.")}
                if parsed:
                    data.update(sample_id=parsed[0], duplicate=bool(duplicate),
                                classification=detection["classification"] if detection else None)
            return {"synthetic": True, "run": name, "cursor": data["cursor"], "as_of": at, "data": data}
        except Exception:
            conn.rollback()
            raise
        finally:
            records.use_db(DATABASES["twin"])


@_serial
def answer(endpoint, params):
    """Dispatch an allow-listed read; one at a time (WORK), whatever thread calls."""
    if endpoint not in INPUTS and endpoint not in AGENT_READS:
        raise APIError(404, "Unknown API call.")
    required, optional = INPUTS.get(endpoint) or AGENT_READS[endpoint]
    if set(params) - required - optional - {"as_of", "db", "run"}:
        raise APIError(400, "Unknown parameter.")
    if (required | {"as_of"}) - set(params) or any(not v for v in params.values()):
        raise APIError(400, "Missing or empty parameter.")
    db = params.get("db", "twin")
    if "run" in params and "db" in params:
        raise APIError(400, "Use run or db, never both.")
    if db not in DATABASES:
        raise APIError(400, "db must be twin, A or C; paths are not accepted.")
    path, ledger = _run_paths(params["run"]) if "run" in params else (DATABASES[db], None)
    if endpoint in {"cases", "proposals", "decisions", "agent-runs", "inbox"} and "run" not in params:
        raise APIError(400, endpoint + " requires a run.")
    at = _time(params["as_of"])
    if endpoint in {"events", "cleans"}:
        start, end = _time(params["from"]), _time(params["to"])
        if start > end:
            raise APIError(400, "from must not be after to.")
        if endpoint == "cleans" and _minutes(start, end) > CLEANS_MAX_DAYS * 24 * 60:
            raise APIError(400, "The interval of cleans is at most %d days." % CLEANS_MAX_DAYS)
    if endpoint == "scope" and params.get("brief", "1") != "1":
        raise APIError(400, "brief must be 1 when given.")
    counts = {}
    for name in ("window_days", "days"):
        if name in params:
            if not re.fullmatch(r"[1-9][0-9]{0,2}", params[name]):
                raise APIError(400, name + " must be a whole number of days from 1 to 999.")
            counts[name] = int(params[name])
    if endpoint == "trace" or (endpoint == "notice" and "lots" in params):
        lots = params["lots"].split(",")
        if any(not lot or lot != lot.strip() for lot in lots):
            raise APIError(400, "lots must be a comma-separated list of non-empty lot IDs.")
        if endpoint == "notice" and len(lots) > NOTICE_MAX_LOTS:
            raise APIError(400, "notice takes at most %d lots." % NOTICE_MAX_LOTS)
    # A run holds records only up to its cursor: a later read would look
    # complete while it is not, so it is refused (409) and every run answer
    # states the cursor.
    selection = ({"run": params["run"], "cursor": _run_cursor(ledger, at)}
                 if "run" in params else {"db": db})
    # query_records has a process-global connection. Only one read or write runs at a
    # time (WORK); close after each request to isolate fixture selection.
    records.use_db(path)
    try:
        if endpoint not in {"cases", "proposals", "decisions", "agent-runs", "inbox", "case-record"}:
            _room(records._conn())      # these five read the ledger (inbox: and the run's e-mails) only;
            #                             case-record reads the quality system, never the run
        if endpoint == "results":
            data = (records.lims_results(params["sample"], at) if "sample" in params else
                    _sort(rules._visible(
                        "trk_evidence", at, "kind IN ('swab_result','product_result')")))
        elif endpoint == "alarms":
            data = rules.alarms_read(at)
        elif endpoint == "scope":
            data = rules.scope(params["trigger"], at)
            if params.get("brief") == "1":
                data = scope_brief(data)
        elif endpoint == "trace":
            data = rules.trace(lots, at)
        elif endpoint == "lot-status":
            data = records.lot_status(params["lot"], at)
        elif endpoint == "events":
            data = events(start, end, at, params.get("subject"))
        elif endpoint == "cleans":
            data = cleans(params["equipment"], start, end, at)
        elif endpoint == "pallet":
            data = pallet_location(params["pallet"], at)
        elif endpoint == "truck":
            data = records.tms_shipment(params["truck"], at)
        elif endpoint == "plant":
            data = plant(at, counts.get("window_days"))
        elif endpoint == "moves":
            data = moves(path, at, counts.get("days", 2))
        elif endpoint == "lab":
            data = lab(path, at, counts.get("days", 3))
        elif endpoint == "clean-sheets":
            if counts.get("days", SHEETS_DAYS) > SHEETS_MAX_DAYS:
                raise APIError(400, "days of clean-sheets is at most %d." % SHEETS_MAX_DAYS)
            data = clean_sheets(path, at, counts.get("days", SHEETS_DAYS))
        elif endpoint == "dairy":
            data = dairy(path, at, counts.get("days", 2))
        elif endpoint == "notice":
            data = s6_notice(path, at, lots if "lots" in params else [])
        elif endpoint == "case-record":
            data = case_record(at, params.get("case"), params.get("part"))
        elif endpoint == "assumptions":
            data = assumptions()
        elif endpoint == "samples":
            data = _pending(at)
        elif endpoint == "cases":
            with closing(_connect(ledger)) as conn:
                data = _ledger_cases(conn, at)
        elif endpoint in {"proposals", "decisions"}:
            with closing(_connect(ledger)) as conn:
                data = _ledger_actions(conn, at, endpoint)
        elif endpoint == "agent-runs":
            with closing(_connect(ledger)) as conn:
                data = _ledger_agent_runs(conn, at, params.get("id"))
        elif endpoint == "inbox":
            data = _inbox(path, ledger, at)
        elif endpoint in {"customers", "parties"}:
            # customers stays an alias of parties: both carry the place fields (parity build).
            data = customers(at)
        elif endpoint == "farms":
            data = farms(at)
        elif endpoint == "cold-store":
            data = rules.cold_store(params["lot"], at)
        elif endpoint == "cold-pallets":
            data = cold_pallets(path, at)
        elif endpoint == "silos":
            data = silos(path, at, counts.get("days", 2), params.get("silo_lot"))
        else:
            data = dictionary(at)
        return {"synthetic": True, **selection, "as_of": at, "data": data}
    finally:
        records.use_db(DATABASES["twin"])


class Handler(SimpleHTTPRequestHandler):
    server_version = "TwinRuns/9"
    # Socket timeout on every connection (set in StreamRequestHandler.setup):
    # a silent or slow client cannot hold a thread of this server for longer.
    timeout = TIMEOUT

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(DECK), **kwargs)

    def setup(self):
        super().setup()
        self._connected = time.perf_counter()

    def parse_request(self):
        if not super().parse_request():
            return False
        # DNS rebinding: a browser page on another name that resolves to
        # 127.0.0.1 sends its own Host. Answer only our own names and port.
        port = self.server.server_port
        allowed = {"127.0.0.1:%d" % port, "localhost:%d" % port}
        if (self.headers.get("Host") or "").strip().lower() not in allowed:
            self._drain()
            self.close_connection = True
            self._json(403, {"error": "Host must be 127.0.0.1:%d or localhost:%d." % (port, port)},
                       self.command == "HEAD")
            return False
        # Security review L2: a browser says where a request comes from. An API request sent by a
        # page of another site (or a sibling site) is refused, whatever its method.
        # The procedures' files (wave 2a) are served to the page, not to other sites: the same rule.
        site = self.headers.get("Sec-Fetch-Site")
        api_path = unquote(urlsplit(self.path).path)
        if ((api_path == "/api" or api_path.startswith("/api/") or _procedure_route(api_path)) and site is not None
                and site.strip().lower() not in ("same-origin", "none")):
            self._drain()
            self.close_connection = True
            self._json(403, {"error": "Cross-site API requests are not accepted."}, self.command == "HEAD")
            return False
        return True

    def end_headers(self):
        # Security review L5: no answer of this server may be framed by another page or sniffed
        # as another type (static files included; the JSON answers had nosniff already).
        # One exception (#203, #226): the dairy in 3D, twin-dairy.html, is shown by the twin page inside its own frame,
        # so that one file may be framed by a page of this same origin; everything else stays DENY. (The old page
        # twin-3d.html, the first to have this exception, is deleted since 26 Nov 2026, #273.)
        same_origin, self._frame_same_origin = getattr(self, "_frame_same_origin", False), False
        self.send_header("X-Frame-Options", "SAMEORIGIN" if same_origin else "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def _drain(self):
        """Read a small unread body: Windows may reset a socket closed with
        unread input before the client receives the answer."""
        length = self.headers.get("Content-Length", "")
        if length.isdecimal() and int(length) <= 65536:
            self.connection.settimeout(5)
            try:
                self.rfile.read(int(length))
            except (TimeoutError, ConnectionError, OSError) as exc:
                LOG.warning("Could not drain request body: %s", exc)

    def _guarded(self, method, *args):
        """Every request: an unexpected error answers JSON 500 with a generic
        message; the traceback goes to stderr only, never to the client."""
        try:
            method(*args)
        except (TimeoutError, ConnectionError) as exc:
            self.close_connection = True
            LOG.warning("Connection ended during %s: %s", self.command, exc)
        except Exception:
            self.close_connection = True
            LOG.exception("Request failed: %s", self.command)
            try:
                self._json(500, {"error": "Internal server error; see the server log."},
                           self.command == "HEAD")
            except Exception:
                pass

    def _json(self, status, value, head=False):
        self._send(status, _encode(value), head)

    def _send(self, status, body, head=False):
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()                       # adds X-Content-Type-Options and X-Frame-Options
        if not head:
            self.wfile.write(body)

    def _timed(self, name, asked, spent, body):
        """TWIN_TIMING=1: where one API request's time went, in milliseconds. "request" is from the
        connection's start to the request read; "lock" is the wait behind other work."""
        if TIMING:
            now = time.perf_counter()
            LOG.info("TIMING %s request=%.1f lock=%.1f work=%.1f encode=%.1f send=%.1f bytes=%d", name,
                     1000 * (asked - self._connected), 1000 * spent[0], 1000 * spent[1], 1000 * spent[2],
                     1000 * (now - asked - sum(spent)), len(body or b""))

    def _read(self, head=False):
        parsed = urlsplit(self.path)
        path = unquote(parsed.path)
        if path == "/api" or path.startswith("/api/"):
            asked = time.perf_counter()
            try:
                args = parse_qs(parsed.query, keep_blank_values=True, max_num_fields=20)
            except ValueError:
                self._json(400, {"error": "Invalid query string."}, head)
                return
            try:
                if any(len(values) != 1 for values in args.values()):
                    raise APIError(400, "Each parameter must appear once.")
                if path == "/api/agent-jobs":
                    # Not a record read (no as_of, not a tool of the door) and never under WORK.
                    if set(args) != {"run"}:
                        raise APIError(400, "Use exactly run.")
                    _run_paths(args["run"][0], exists=False)          # the name check only
                    self._json(200, jobs.status(args["run"][0]), head)
                    return
                if path.removeprefix("/api/") in PROCEDURE_READS:
                    # Not a record read (no run, no as_of, not a tool of the door), never under WORK.
                    self._json(200, procedure_read(path.removeprefix("/api/"),
                                                   {k: v[0] for k, v in args.items()}), head)
                    return
                if path == "/api/procedure":
                    # The Supervisor's procedure (task 2M): not a door tool, like agent-runs; under WORK.
                    body, error, spent = _work(supervisor_procedure, {k: v[0] for k, v in args.items()})
                elif path == "/api/supervisor-log":
                    # The Supervisor's log (task 3A): not a door tool, like agent-runs; under WORK.
                    body, error, spent = _work(supervisor_log, {k: v[0] for k, v in args.items()})
                else:
                    body, error, spent = _work(answer, path.removeprefix("/api/"),
                                               {k: v[0] for k, v in args.items()})
            except APIError as exc:
                self._json(exc.status, {"error": str(exc)}, head)
            except sqlite3.Error:
                LOG.exception("Tracking query failed: %s", path)
                self._json(500, {"error": "Tracking query failed; see server log."}, head)
            else:
                if error:
                    raise error
                self._send(200, body, head)
                self._timed("GET " + path.removeprefix("/api/"), asked, spent, body)
            return
        if _procedure_route(path):
            self._procedure_file(head)
            return
        # Do not let static file serving become a second database/path API.
        if any(ord(c) < 32 or ord(c) == 127 for c in path):
            self.send_error(400, "Static path is not valid.")
            return
        try:
            target = Path(self.translate_path(parsed.path)).resolve()
        except (OSError, ValueError):
            self.send_error(404, "Static path is not available.")
            return
        relative = target.relative_to(DECK) if target.is_relative_to(DECK) else None
        if (relative is None or ".." in path.replace("\\", "/").split("/")
                or any(p.startswith((".", "_")) for p in relative.parts)
                or target.suffix.lower() in {".sqlite", ".sqlite3", ".db"}
                # Stage 2b: the plant's state (its future) is never served, whatever its name ends with.
                or engine.STATE_SUFFIX.removesuffix(".sqlite") in target.name.lower()
                or target.name.endswith(("-wal", "-shm", "-journal"))):
            self.send_error(403, "Static path is not available.")
            return
        if target.is_dir() and not any((target / name).is_file() for name in ("index.html", "index.htm")):
            self.send_error(403, "Directory listing is disabled.")
            return
        if PLAIN_MAP and relative == Path("twin.html"):
            body = target.read_bytes().replace(PLAIN_MAP_AT, PLAIN_MAP_LINE + PLAIN_MAP_AT, 1)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if not head:
                self.wfile.write(body)
            return
        self._frame_same_origin = relative == Path("twin-dairy.html") and target.is_file()
        if head:
            super().do_HEAD()
        else:
            super().do_GET()

    def _procedure_file(self, head):
        """One file of procedures/, found by the exact request target as sent on the request line (http.server
        folds leading slashes into self.path; the target is never decoded nor joined to a folder). A query, a
        fragment, an encoded character or any other spelling answers 404; no listing; read-only."""
        place = None
        try:
            sent = self.raw_requestline.decode("iso-8859-1").rstrip("\r\n").split(" ")
            place, media, disposition = procedure_file(sent[1] if len(sent) == 3 else "")
            with open(place, "rb") as handle:
                body = handle.read()
            # Review 2K F5: a master is sent with the hash of the text actually served, so the page can compare
            # it with the listed hash (a master may change between the list and the download). The PDF and
            # Word copies claim no hash: they carry the master's stamp inside.
            etag = ('"%s"' % procedures.doc_hash(body.decode("utf-8"))
                    if place.suffix == ".md" else None)
        except UnicodeDecodeError:
            LOG.warning("A procedure master is not UTF-8 text: %s", place.name)
            self._json(503, {"error": PROCEDURES_UNREADABLE}, head)
            return
        except APIError as exc:
            self._json(exc.status, {"error": str(exc)}, head)
            return
        except OSError as exc:
            LOG.warning("A procedure file could not be read: %s (%s)", place.name if place else "?",
                        type(exc).__name__)
            self._json(503, {"error": PROCEDURES_UNREADABLE}, head)
            return
        self.send_response(200)
        self.send_header("Content-Type", media)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Disposition", '%s; filename="%s"' % (disposition, place.name))
        self.send_header("Cache-Control", "no-store")
        if etag:
            self.send_header("ETag", etag)
        self.end_headers()                       # adds X-Content-Type-Options and X-Frame-Options
        if not head:
            self.wfile.write(body)

    def do_GET(self):
        self._guarded(self._read)

    def do_HEAD(self):
        self._guarded(self._read, True)

    def _refuse_write(self):
        # Closing with unread input can reset the socket on Windows before
        # the client receives its refusal. Drain only small, bounded bodies.
        self._drain()
        self.close_connection = True
        self._json(405, {"error": "Method not allowed on this route."},
                   self.command == "HEAD")

    def do_POST(self):
        self._guarded(self._post)

    def _door(self):
        """Wave 5b (#64): whether this POST carries the door token. No Authorization header: False. A header with the
        right token: True. Anything else (a header while the twin has no token, a second header, another scheme, a
        wrong token) is refused. The comparison takes the same time whatever the token sent; the token sent is never
        logged nor put in an answer."""
        sent = self.headers.get_all("Authorization") or []
        if not sent:
            return False
        expected = getattr(self.server, "door_token", None)
        if not expected:
            raise APIError(403, DOOR_NONE)
        scheme, _, token = sent[0].partition(" ")
        if len(sent) != 1 or scheme.lower() != "bearer":
            raise APIError(403, DOOR_SHAPE)
        if not hmac.compare_digest(token.strip().encode("utf-8", "surrogateescape"), expected.encode("utf-8")):
            raise APIError(403, DOOR_WRONG)
        return True

    def _post(self):
        parsed = urlsplit(self.path)
        path = unquote(parsed.path)
        if path not in ("/api/runs", "/api/intake", "/api/advance", "/api/actions", "/api/agent-runs",
                        "/api/inbox", "/api/agent-jobs", "/api/agent-jobs/stop"):
            self._refuse_write()
            return
        self.close_connection = True
        length = self.headers.get("Content-Length", "")
        limit = AGENT_BODY_LIMIT if path == "/api/agent-runs" else BODY_LIMIT
        consumed = False
        try:
            if parsed.query:
                raise APIError(400, "POST inputs belong in the JSON body, not the URL.")
            if self.headers.get("Transfer-Encoding"):
                raise APIError(400, "Transfer-Encoding is not accepted.")
            if not length.isdecimal():
                raise APIError(411, "Content-Length is required.")
            if int(length) > limit:
                raise APIError(413, "Request body is too large.")
            self.connection.settimeout(5)
            raw = self.rfile.read(int(length))
            consumed = True
            if len(raw) != int(length):
                raise APIError(400, "Incomplete request body.")
            if self.headers.get_content_type() != "application/json":
                raise APIError(415, "Content-Type must be application/json.")
            origin = self.headers.get("Origin")
            if len(self.headers.get_all("Origin") or []) > 1:
                raise APIError(403, "Cross-origin writes are not accepted.")    # a browser sends one
            if origin and origin not in (
                    "http://127.0.0.1:" + str(self.server.server_port),
                    "http://localhost:" + str(self.server.server_port)):
                raise APIError(403, "Cross-origin writes are not accepted.")
            def unique(pairs):
                result = {}
                for key, value in pairs:
                    if key in result:
                        raise ValueError("Duplicate JSON field.")
                    result[key] = value
                return result
            try:
                params = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
            except (ValueError, UnicodeError):
                raise APIError(400, "Invalid JSON or duplicate field.") from None
            except RecursionError:
                if path != "/api/agent-runs":
                    raise
                raise APIError(400, "JSON is nested too deeply.") from None
            asked = time.perf_counter()
            status = 200
            door = self._door()                 # wave 5b: True only with the right door token; refused if wrong
            if path == "/api/agent-jobs/stop":
                # Task 3C. Stopping a process: the same Origin rules as starting one. Never under WORK: a stop
                # must not wait behind long reads; twin_jobs.stop takes only its own lock, for moments, and
                # waits at most jobs.STOP_LIMIT seconds for the step's processes to end.
                if origin not in ("http://127.0.0.1:" + str(self.server.server_port),
                                  "http://localhost:" + str(self.server.server_port)):
                    raise APIError(403, "Stopping an agent needs the page's own Origin.")
                site = self.headers.get("Sec-Fetch-Site")
                if site is not None and site.strip().lower() != "same-origin":
                    raise APIError(403, "Stopping an agent is accepted from the page's own origin only.")
                began = time.perf_counter()
                status, answer = _stop_chain(params)
                body, error, spent = _encode(answer), None, (0.0, time.perf_counter() - began, 0.0)
            elif path == "/api/agent-jobs":
                # Starting a process: the page's own Origin is required (not only checked), and a
                # browser's Sec-Fetch-Site, when sent, must be same-origin. Wave 5b: the right door token stands in
                # for the page's Origin (a foreign Origin was refused above, token or not).
                if not door and origin not in ("http://127.0.0.1:" + str(self.server.server_port),
                                               "http://localhost:" + str(self.server.server_port)):
                    raise APIError(403, "Starting an agent needs the page's own Origin.")
                site = self.headers.get("Sec-Fetch-Site")
                if site is not None and site.strip().lower() != "same-origin":
                    raise APIError(403, "Starting an agent is accepted from the page's own origin only.")
                # Checks and launch under WORK; _work releases WORK before this thread answers, and
                # the job's waiting thread never takes it (the Supervisor posts back here).
                body, error, spent = _work(_start_agent_job, params, self.server.server_port)
                status = 202
            else:
                body, error, spent = _work(write, path.removeprefix("/api/"), params, door)
        except APIError as exc:
            # Windows may reset a socket closed with unread request bytes.
            if not consumed and length.isdecimal() and int(length) <= 2 * limit:
                self.connection.settimeout(5)
                try:
                    self.rfile.read(int(length))
                except (TimeoutError, ConnectionError):
                    pass
            self._json(exc.status, {"error": str(exc)})
        except (TimeoutError, ConnectionError):
            if consumed:
                raise
            self._json(408, {"error": "Timed out reading the request."})
        except (sqlite3.Error, OSError, ValueError):
            LOG.exception("Run operation failed: %s", path)
            self._json(500, {"error": "Run operation failed; see server log."})
        else:
            if error:
                raise error
            self._send(status, body)
            self._timed("POST " + path.removeprefix("/api/"), asked, spent, body)

    do_PUT = do_PATCH = do_DELETE = do_OPTIONS = do_TRACE = do_CONNECT = _refuse_write

    def log_message(self, fmt, *args):
        LOG.info(fmt, *args)


class ReadOnlyServer(ThreadingHTTPServer):
    allow_reuse_address = False
    # Each connection has its own thread, so a connection that says nothing (a browser opens spare
    # ones) or a client that reads slowly no longer makes every other request wait. The database
    # work itself is still done one piece at a time (WORK): the threads only wait, read the request
    # and send the answer side by side. Proved by tests/twin/stage-3/test_parallel.py.
    daemon_threads = True
    request_queue_size = 64

    def server_bind(self):
        # Windows SO_REUSEADDR can silently share an occupied port.
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def make_server(port=PORT):
    _playbook()                 # the recall procedure is loaded when the server starts (logged once if it cannot be)
    # Task 3C: the chain of the investigation gets the server's two callables (see "the join of the chain", with
    # its LOCK RULE); POST agent-jobs with agent "incident-run" no longer answers 503.
    jobs.join_chain(_chain_read_state, _chain_write_log)
    jobs.join_mail(_mail_state, _mail_attempt)  # task 4A: reads one e-mail's state at a time; 4D F1: notes a failed reading
    server = ReadOnlyServer(("127.0.0.1", port), Handler)
    server.door_token = _door_token()
    return server


def _door_token():
    """Wave 5b (#64): the door token, read once from the environment when the server is made and taken out of it, so
    that no agent process this server starts inherits it. None set, or shorter than DOOR_TOKEN_MIN: no door."""
    token = (os.environ.pop(DOOR_TOKEN_ENV, None) or "").strip()
    if token and len(token) < DOOR_TOKEN_MIN:
        LOG.warning(DOOR_TOKEN_SHORT, DOOR_TOKEN_MIN)
        return None
    if token:
        LOG.info("A door token is set: Teams and Copilot may write decisions through it.")
    return token or None


def _hold_runs(folder):
    """#113: lock RUNS_LOCK in the runs folder, held until the process ends (the OS frees it then, also on a crash).
    None if another server process holds it. Only main() takes it: servers made in one process by the tests share."""
    folder.mkdir(parents=True, exist_ok=True)
    handle = open(folder / RUNS_LOCK, "a+b")
    try:
        if os.name == "nt":
            import msvcrt
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return None
    return handle


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=PORT)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    runs_lock = _hold_runs(paths.RUNS)      # kept in this frame for the server's life
    if runs_lock is None:
        LOG.error(RUNS_TAKEN, paths.RUNS)
        raise SystemExit(1)
    with make_server(args.port) as server:
        LOG.info("Synthetic twin, run-only writes: http://127.0.0.1:%s", server.server_port)
        try:
            LOG.info("Procedures: %d documents in %s", len(_procedure_rows()), PROCEDURES)
        except APIError:
            pass                        # logged once by _procedure_rows; the twin is served all the same
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            LOG.info("Stopped.")
        finally:
            records.use_db(DATABASES["twin"])


if __name__ == "__main__":
    main()
