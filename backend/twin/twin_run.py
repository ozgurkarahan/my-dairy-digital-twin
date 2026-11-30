"""twin_run (moved from twin_server.py, #142 step 9g)."""
from contextlib import closing
import json
import re
import shutil
import sqlite3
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
    from . import twin_jobs as jobs
except ImportError:
    import twin_jobs as jobs
try:
    from . import twin_incident as incident
except ImportError:
    import twin_incident as incident
try:
    from . import twin_state
except ImportError:
    import twin_state
try:
    from .twin_state import APIError, DATABASES, MAX_RUNS, TEMP_PREFIX, _connect, _insert, _json_text, _run_cursor, _run_paths, _time, _tracking
except ImportError:
    from twin_state import APIError, DATABASES, MAX_RUNS, TEMP_PREFIX, _connect, _insert, _json_text, _run_cursor, _run_paths, _time, _tracking
try:
    from .twin_procedure_reads import _pin_procedure
except ImportError:
    from twin_procedure_reads import _pin_procedure
try:
    from .twin_ledger import _action_schema
except ImportError:
    from twin_ledger import _action_schema
try:
    from .twin_supervisor import _write_stage
except ImportError:
    from twin_supervisor import _write_stage


INBOX_SOURCE_SHAPE = "source must be the mail's id: 1 to 512 visible characters, no spaces."
INBOX_SOURCE_TWICE = "This mail was already received as %s; the same source is not kept twice."


def _stock_status(conn, lot, at):
    return conn.execute(
        "SELECT * FROM erp_stock_status WHERE lot_id=? AND t_effective<=? AND t_recorded<=? "
        "ORDER BY t_effective DESC,t_recorded DESC,rowid DESC LIMIT 1", (lot, at, at)).fetchone()


def _propose(conn, case_id, scope, layout, at):
    wanted = {}
    # Task 2M: "Start the investigation", once per case, for a case whose procedure was pinned when it opened
    # (a case of an older run, or one opened while the procedure could not be read, gets none). Wanted until a
    # person decided it; then it is retired like any decided proposal and never proposed again.
    if (conn.execute("SELECT 1 FROM ledger.procedure_pins WHERE case_id=?", (case_id,)).fetchone()
            and not conn.execute("SELECT 1 FROM ledger.decisions WHERE action=? AND target=?",
                                 (incident.START_ACTION, case_id)).fetchone()):
        wanted[(incident.START_ACTION, case_id)] = incident.START_REASON
    trigger = scope["trigger"]
    machine = trigger["equipment"]
    if not machine and scope["windows"]:
        machine = scope["windows"][0]["machine"]
    line = next((line for line, item in layout.items() if item["machine"] == machine), None)
    if line:
        hall = "HALL-" + layout[line]["hall"].removeprefix("HALL-")
        stopped = conn.execute(
            "SELECT 1 FROM mes_production_holds WHERE t_start<=? AND t_recorded<=? "
            "AND ((target_type='hall' AND target_id=?) OR "
            "(target_type='line' AND target_id=?))", (at, at, hall, line)).fetchone()
        # The smallest stop that ends the affected window: the alarm machine's
        # line. A hall stop stays available as a decision of its own.
        if not stopped:
            wanted[("stop", line)] = "Stop the line that carries the alarm machine."
        waiting = conn.execute(
            "SELECT 1 FROM lims_samples s WHERE equipment_id=? AND programme='follow_up' "
            "AND t_recorded<=? AND NOT EXISTS (SELECT 1 FROM lims_results r "
            "WHERE r.sample_id=s.sample_id AND r.t_recorded<=?)", (machine, at, at)).fetchone()
        swab_decided = conn.execute(
            "SELECT 1 FROM ledger.decisions d JOIN ledger.proposals p "
            "ON p.proposal_id=d.proposal_id WHERE p.case_id=? AND d.action='swab' "
            "AND d.target=?", (case_id, machine)).fetchone()
        if not waiting and not swab_decided:
            wanted[("swab", machine)] = "Take a follow-up swab of the alarm machine."
    # A grater that took offcuts of an affected lot stays contaminated until its
    # next verified clean: while that window is open, its line keeps making
    # affected lots, so the rule proposes stopping it too.
    for window in scope.get("grater_windows") or []:
        g_line = window.get("line")
        if window.get("to") is not None or not g_line or g_line == line or g_line not in layout:
            continue
        g_hall = "HALL-" + layout[g_line]["hall"].removeprefix("HALL-")
        g_stopped = conn.execute(
            "SELECT 1 FROM mes_production_holds WHERE t_start<=? AND t_recorded<=? "
            "AND ((target_type='hall' AND target_id=?) OR "
            "(target_type='line' AND target_id=?))", (at, at, g_hall, g_line)).fetchone()
        if not g_stopped:
            wanted[("stop", g_line)] = ("Stop the grater line: the grater took offcuts of an "
                                        "affected lot and has had no verified clean since.")
    for lot in sorted(set(scope["affected"] + scope["uncertain"] + scope["suspect"])):
        status = _stock_status(conn, lot, at)
        if status and status["status"] in {"hold", "blocked"}:
            if status["set_by_role"] == "automatic quality rule":
                wanted[("confirm-hold", lot)] = "Confirm the automatic own-stock hold."
        else:
            wanted[("block", lot)] = "Block stock from the calculated scope."
    active = conn.execute(
        "SELECT * FROM ledger.proposals WHERE case_id=? AND retired_at IS NULL", (case_id,)).fetchall()
    existing = {(r["action"], r["target"]) for r in active}
    for row in active:
        if (row["action"], row["target"]) not in wanted:
            conn.execute("UPDATE ledger.proposals SET retired_at=? WHERE proposal_id=?",
                         (at, row["proposal_id"]))
    for (action, target), reason in sorted(wanted.items()):
        if (action, target) not in existing:
            version = conn.execute("SELECT count(*) FROM ledger.proposals WHERE case_id=? "
                                   "AND action=? AND target=?", (case_id, action, target)).fetchone()[0]
            pid = "/".join((case_id, action, target, at, str(version + 1)))
            conn.execute("INSERT INTO ledger.proposals VALUES (?,?,?,?,?,NULL,?)",
                         (pid, case_id, action, target, at, reason))


def _project(conn, path, at):
    """Bring the tracking tables up to the source rows the server has just written.

    The tracking tables have one writer, the engine's projection. After the server has written
    source rows of its own (the lab result of an intake, an own-stock hold), the engine projects
    exactly those records here, in the caller's transaction, at the clock the plant already
    stands at (nothing else is due). A read at this clock is then built from the same tracking
    rows now and after any later step: the as-of rule (tests/twin/asof/test_asof_stable.py).
    """
    with engine.Engine(path, connection=conn) as plant:
        plant.step(at)


def _refresh(conn, path, as_of):
    _action_schema(conn)
    with _tracking(conn, path):
        alarms = {r["sample_id"]: r for r in rules.detect(as_of)
                  if r["classification"] == "alarm"}
    for sample, alarm in sorted(alarms.items()):
        # Cases are created only for this run's intake, not historical findings.
        if not conn.execute("SELECT 1 FROM intake_inbox WHERE sample_id=?", (sample,)).fetchone():
            continue
        case_id = "CASE/" + sample
        opened = conn.execute("INSERT OR IGNORE INTO ledger.cases VALUES (?,?,?)",
                              (case_id, sample, alarm["t_recorded"])).rowcount == 1
        if opened:
            _pin_procedure(conn, case_id, alarm["t_recorded"])
        with _tracking(conn, path):
            scope = rules.scope(sample, as_of)
            lots = sorted(set(scope["affected"] + scope["uncertain"] + scope["suspect"]))
            traced = rules.trace(lots, as_of)
            stock = rules.own_stock(lots, as_of)
            # Stage 2b: the hold stays one stock record per lot and names the pallets it covers.
            pallets = {item["lot_id"]: [p["pallet_id"] for p in
                                        rules.cold_store(item["lot_id"], as_of)["pallets_in_cold_store"]]
                       for item in stock}
            layout = rules.plant_layout(as_of)
        placed = False
        for item in stock:
            lot = item["lot_id"]
            if conn.execute("SELECT 1 FROM ledger.holds WHERE lot_id=?", (lot,)).fetchone():
                continue
            hold_id = "HOLD/" + lot
            reason = "Calculated suspect scope; awaiting confirmation by a person"
            # The hold is this one source record. Its tracking rows (the hold event and the hold
            # evidence, which carries who set it and this reason) are the engine's projection of it.
            _insert(conn, "erp_stock_status", {
                "status_id": hold_id, "lot_id": lot, "status": "hold", "packs": item["packs"],
                "reason": reason, "set_by_role": "automatic quality rule",
                "t_effective": as_of, "t_recorded": as_of, "movement_type": "quality_hold",
                "material_doc": hold_id, "stock_type_from": "unrestricted",
                "stock_type_to": "quality hold", "case_id": case_id, "decision_id": None,
                "pallets": _json_text(pallets[lot]) if pallets.get(lot) else None,
            })
            conn.execute("INSERT INTO ledger.holds VALUES (?,?,?,?,?,?)",
                         (lot, hold_id, case_id, as_of, item["packs"],
                          "awaiting confirmation by a person"))
            placed = True
        if placed:
            _project(conn, path, as_of)
        holds = [dict(r) for r in conn.execute(
            "SELECT * FROM ledger.holds WHERE placed_at<=? ORDER BY lot_id", (as_of,))
                 if r["lot_id"] in lots]
        payload = {"scope": scope, "trace": traced, "holds": holds}
        conn.execute("INSERT OR REPLACE INTO ledger.snapshots VALUES (?,?,?)",
                     (case_id, as_of, _json_text(payload)))
        _propose(conn, case_id, scope, layout, as_of)
        _write_stage(conn, case_id, as_of)           # wave 5A: a signature the new list puts out of force


def _create_run(name, as_of):
    final, _ = _run_paths(name, exists=False)
    if final.parent.exists():
        _, ledger = _run_paths(name)
        _run_cursor(ledger)
        with closing(_connect(ledger)) as conn:
            meta = dict(conn.execute("SELECT key,value FROM meta"))
        if meta.get("created_at") != as_of:
            raise APIError(409, "Run exists with a different creation clock.")
        return {"created": False, "cursor": meta["cursor"]}
    twin_state.RUNS.mkdir(parents=True, exist_ok=True)
    existing = [p for p in twin_state.RUNS.iterdir() if p.is_dir() and not p.name.startswith(TEMP_PREFIX)]
    if len(existing) >= MAX_RUNS:
        raise APIError(409, "Run limit reached: %d runs exist, at most %d are allowed. Delete old "
                            "run folders by hand (data/runs), then create the run "
                            "again. There is no delete call." % (len(existing), MAX_RUNS))
    # Atomic creation: build in a temporary folder beside the runs, then rename.
    # A crash leaves only the temporary folder, never a run without its ledger.
    temp = twin_state.RUNS / (TEMP_PREFIX + name)
    if temp.exists():
        shutil.rmtree(temp)
    temp.mkdir()
    path, ledger = temp / "run.sqlite", temp / "ledger.sqlite"
    try:
        _build_run(path, ledger, as_of)
        temp.rename(final.parent)
    except BaseException:
        shutil.rmtree(temp, ignore_errors=True)
        raise
    return {"created": True, "cursor": as_of}


def _build_run(path, ledger, as_of):
    """The run copy, its plant state and its ledger at the start clock, in the given (temporary) paths."""
    shutil.copyfile(DATABASES["twin"], path)
    shutil.copyfile(engine.state_path(DATABASES["twin"]), engine.state_path(path))
    # Source rows contain updated completion fields; deleting future rows
    # alone cannot restore their earlier state or the consumed work queue.
    with engine.Engine(path) as plant:
        if not plant.state["first_day"] + "T00:00" <= as_of <= plant.end:
            raise APIError(400, "Run clock must be within the built plant history.")
    for file in (path, engine.state_path(path)):
        with closing(_connect(file, "rw")) as conn, conn:
            tables = [r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
            for table in tables:
                conn.execute('DROP TABLE "' + table.replace('"', '""') + '"')
    with engine.Engine(path) as plant:
        plant.step(as_of)
    with closing(_connect(path, "rw")) as conn, conn:
        conn.execute("CREATE TABLE intake_inbox (message_id TEXT PRIMARY KEY, "
                     "sample_id TEXT UNIQUE NOT NULL, received_at TEXT NOT NULL, "
                     "email TEXT NOT NULL, result TEXT NOT NULL, report_text TEXT NOT NULL)")
    with closing(sqlite3.connect(ledger)) as conn, conn:
        conn.executescript(
            "CREATE TABLE meta (key TEXT PRIMARY KEY,value TEXT NOT NULL);"
            "CREATE TABLE cases (case_id TEXT PRIMARY KEY,sample_id TEXT UNIQUE,opened_at TEXT);"
            "CREATE TABLE snapshots (case_id TEXT,as_of TEXT,payload TEXT,"
            "PRIMARY KEY(case_id,as_of));"
            "CREATE TABLE holds (lot_id TEXT PRIMARY KEY,hold_id TEXT UNIQUE,case_id TEXT,"
            "placed_at TEXT,packs INTEGER,confirmation TEXT);")
        conn.executemany("INSERT INTO meta VALUES (?,?)",
                         (("created_at", as_of), ("cursor", as_of), ("plant", "live-v8")))


def _step_run(conn, path, as_of, cursor):
    if conn.execute("SELECT value FROM ledger.meta WHERE key='plant'").fetchone() is None:
        raise APIError(409, "This is a pre-live run. Create a fresh run for live advancement.")
    if conn.execute("SELECT value FROM engine_state WHERE key='moment'").fetchone()[0] != cursor:
        raise APIError(409, "Plant clock and run cursor disagree; advancement refused.")
    if as_of == cursor:
        return
    with engine.Engine(path, connection=conn) as plant:
        if as_of > plant.end:
            raise APIError(400, "Advance clock must not exceed the built plant history.")
        plant.step(as_of)


def _next_hold_moment(conn, start, end):
    """While a case is open, the next moment in (start, end) when stock enters
    the cold store, or a new day is scheduled. Stepping to it and refreshing
    places the own-stock hold at put-away, so a long clock jump cannot let a
    suspect lot reach the next morning's trucks. None without a case."""
    if not conn.execute("SELECT 1 FROM ledger.cases LIMIT 1").fetchone():
        return None
    for due, kind, payload in conn.execute(
            "SELECT t_due,kind,payload FROM engine_queue WHERE t_due>? AND t_due<? "
            "AND kind IN ('day','row','put_away') ORDER BY t_due,priority,event_id", (start, end)):
        # Stage 2b: a lot is put away by its own plant event (pallets, goods receipt, stock move).
        if kind in ("day", "put_away"):
            return due
        table, row = json.loads(payload)[:2]
        if table == "wms_stock_moves" and row.get("move_type") == "put_away":
            return due
    return None


def _advance_with_holds(conn, path, at, cursor):
    current = cursor
    while (moment := _next_hold_moment(conn, current, at)):
        _step_run(conn, path, moment, current)
        _refresh(conn, path, moment)
        current = moment
    _step_run(conn, path, at, current)


def _parse_email(email):
    if not isinstance(email, str) or len(email) > 16000:
        raise APIError(400, "email must be text of at most 16000 characters.")
    match = re.fullmatch(
        r"Sample: (S-\d{2}-\d{4,})\nResult: (detected|not_detected)\nReport: ([^\r\n]+)\n?",
        email.replace("\r\n", "\n"))
    if not match or not match[3].strip() or any(ord(c) < 32 for c in match[3]):
        raise APIError(400, "Use exactly Sample: ID, Result: detected|not_detected, "
                       "Report: nonempty text, on three labelled lines.")
    return match.groups()


def _register_result(conn, sample, verdict, report, at, stage="screen"):
    """Write the lab result of an intake as one source record (lims_results). The caller projects
    it (_project) before anything reads the tracking tables: this function writes no tracking row."""
    # stage: "screen" (the intake stand-in, as before) or "presumptive" (lane G1: a person
    # confirmed an e-mail that says presumptive positive, confirmation follows).
    sid, rid = sample["sample_id"], "INTAKE/" + sample["sample_id"]
    # Replace, do not append before the history's ordinary later report. Remove
    # all its versions (their projections go with them) and any queued lab-result work for this sample.
    conn.execute("DELETE FROM lims_results WHERE sample_id=?", (sid,))
    for event in conn.execute("SELECT event_id,payload FROM engine_queue").fetchall():
        payload = json.loads(event["payload"])
        if (isinstance(payload, list) and len(payload) > 1 and payload[0] == "lims_results"
                and isinstance(payload[1], dict) and payload[1].get("sample_id") == sid):
            conn.execute("DELETE FROM engine_queue WHERE event_id=?", (event["event_id"],))
    product = sample["sample_type"] == "product"
    result_id = rid + "/v1"
    _insert(conn, "lims_results", {
        "result_id": result_id, "report_id": rid, "version": 1, "sample_id": sid,
        "stage": stage, "result": verdict, "listeria_spp": None if product else verdict,
        "method": "synthetic helper report", "t_received": at, "t_issued": at,
        "t_recorded": at, "lab_sample_no": "HELPER/" + sid,
        "result_text": report,
    })


def _receive_email(params):
    """POST inbox: keep one e-mail as received. No result is registered, no case is opened. Optional source (wave 5b,
    #64): the mail's own id in the door that forwarded it; a source already kept is refused (409), whatever the text."""
    if (not isinstance(params, dict) or set(params) - {"source"} != {"run", "as_of", "email"}
            or any(not isinstance(v, str) or not v for v in params.values())):
        raise APIError(400, "Use exactly as_of, email, run; optional source.")
    source = params.get("source")
    if source is not None and not re.fullmatch(r"[!-~]{1,512}", source):
        raise APIError(400, INBOX_SOURCE_SHAPE)
    email = params["email"]
    if (len(email) > 16000 or not email.strip()
            or any((ord(c) < 32 and c not in "\n\r\t") or ord(c) == 127 for c in email)):
        raise APIError(400, "email must be nonempty text of at most 16000 characters "
                            "(line breaks and tabs are the only control characters accepted).")
    try:
        email.encode("utf-8")              # review 4D, F5: a lone surrogate (JSON "\ud800") is not text
    except UnicodeEncodeError:
        raise APIError(400, "email must be text that can be written as UTF-8.") from None
    at, name = _time(params["as_of"]), params["run"]
    path, ledger = _run_paths(name)
    if _clock_waits(name, at):
        raise APIError(409, jobs.ADVANCE_WAITS)        # the agent posts its record at this cursor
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
            conn.execute("CREATE TABLE IF NOT EXISTS lab_inbox (message_id TEXT PRIMARY KEY, "
                         "received_at TEXT NOT NULL, email TEXT NOT NULL)")
            # Wave 5b (#64): the mail's id in the door that forwarded it; an inbox of before gets the column (null).
            if "source" not in {r[1] for r in conn.execute("PRAGMA table_info(lab_inbox)")}:
                conn.execute("ALTER TABLE lab_inbox ADD COLUMN source TEXT")
            conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS lab_inbox_source ON lab_inbox(source)")
            if source is not None:
                kept = conn.execute("SELECT message_id FROM lab_inbox WHERE source=?", (source,)).fetchone()
                if kept:
                    raise APIError(409, INBOX_SOURCE_TWICE % kept["message_id"])
            duplicate = conn.execute("SELECT message_id FROM lab_inbox WHERE email=? AND received_at=? "
                                     "AND source IS NULL", (email, at)).fetchone() if source is None else None
            if duplicate:
                message_id = duplicate["message_id"]
                conn.rollback()
            else:
                if at < cursor:
                    raise APIError(409, "An e-mail cannot arrive before the run cursor.")
                _advance_with_holds(conn, path, at, cursor)
                _refresh(conn, path, at)
                message_id = "MAIL-%04d" % (conn.execute("SELECT count(*) FROM lab_inbox").fetchone()[0] + 1)
                _insert(conn, "lab_inbox", {"message_id": message_id, "received_at": at, "email": email,
                                            **({"source": source} if source is not None else {})})
                conn.execute("UPDATE ledger.meta SET value=? WHERE key='cursor'", (at,))
                conn.commit()
            return {"synthetic": True, "run": name, "cursor": cursor if duplicate else at, "as_of": at,
                    "data": {"message_id": message_id, "received_at": at, "duplicate": bool(duplicate),
                             "registered": None, "source": source,
                             "note": "Kept as received. No result is registered until a person confirms a match."}}
        except Exception:
            conn.rollback()
            raise
        finally:
            records.use_db(DATABASES["twin"])


def _clock_waits(name, at, always=False):
    """True while an agent job runs on this run and this write would move the run's clock: the
    agent posts its record at the clock it started at, and a later cursor would refuse it.
    Writes that move a cursor: advance (always refused during a job, as before), intake and
    inbox when later than the cursor. Decisions (sign_scope included) and confirm_match are made
    at the cursor and never move it."""
    if not jobs.running_on(name):
        return False
    if always:
        return True
    _, ledger = _run_paths(name)
    return at > _run_cursor(ledger)
