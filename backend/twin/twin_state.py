"""twin_state (moved from twin_server.py, #142 step 9a)."""
from contextlib import contextmanager
from contextlib import closing
from datetime import datetime
import functools
import json
import logging
import re
import sqlite3
import threading
try:
    from . import twin_paths as paths
except ImportError:
    import twin_paths as paths
import query_records as records
try:
    from . import twin_engine as engine
except ImportError:
    import twin_engine as engine


DATABASES = {
    "twin": paths.HISTORY,
    "A": paths.RECORDS_A,
    "C": paths.RECORDS_C,
}
RUNS = paths.RUNS
MAX_RUNS = 20                 # run folders; old ones are deleted by hand
TEMP_PREFIX = ".creating-"    # a run is built here, then renamed into place
CACHE_KIB = 262144            # page cache of a connection that reads tracking tables (256 MB at most)
LOG = logging.getLogger("twin")


class APIError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


# One piece of database work at a time, whatever thread asks for it. The frozen query layer keeps
# one current database for the whole process (query_records.use_db) and a write holds a
# transaction, so every read (answer) and every write (write) runs under this lock from its first
# line to its last. The HTTP server gives each connection its own thread only for what touches no
# database: waiting for the request, sending the answer, static files.
WORK = threading.RLock()


def _serial(function):
    @functools.wraps(function)
    def one_at_a_time(*args, **kwargs):
        with WORK:
            return function(*args, **kwargs)
    return one_at_a_time


def _time(value):
    try:
        records._check_asof(value)
        datetime.strptime(value, "%Y-%m-%dT%H:%M")
    except (ValueError, TypeError):
        raise APIError(400, "Time must be a valid YYYY-MM-DDTHH:MM story time.") from None
    return value


def _run_paths(name, exists=True):
    if (not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,47}", name)
            or name.upper() in {"CON", "PRN", "AUX", "NUL",
                               *("COM" + str(i) for i in range(10)),
                               *("LPT" + str(i) for i in range(10))}):
        raise APIError(400, "run must be a safe name: 1-48 letters, digits, _ or -.")
    folder = RUNS / name
    paths = (folder / "run.sqlite", folder / "ledger.sqlite")
    # Stage 2b: the plant's queue and clock live beside the run copy, never in it.
    state = engine.state_path(paths[0])
    temp = RUNS / (TEMP_PREFIX + name)
    if (RUNS.is_symlink() or folder.is_symlink() or temp.is_symlink()
            or folder.resolve().parent != RUNS.resolve()
            or any(p.is_symlink() for p in paths + (state,))):
        raise APIError(400, "Run paths may not be links.")
    if exists and not all(p.is_file() for p in paths + (state,)):
        if folder.exists():
            raise APIError(409, "Run is incomplete: its folder lacks the run copy, the plant state or the ledger "
                                "(a creation did not finish). Delete that run folder by hand, "
                                "then create the run again.")
        if temp.exists():
            raise APIError(409, "Run is incomplete: its creation did not finish. "
                                "Create it again (POST runs); the unfinished copy is replaced.")
        raise APIError(404, "Run does not exist. Create it explicitly first.")
    return paths


def _run_cursor(ledger, at=None):
    """The run's write cursor. A run holds records only up to it, so a read
    later than the cursor is refused rather than answered from partial data."""
    try:
        with closing(_connect(ledger)) as conn:
            row = conn.execute("SELECT value FROM meta WHERE key='cursor'").fetchone()
    except sqlite3.Error:
        row = None
    if not row:
        raise APIError(409, "Run is incomplete: its ledger has no cursor. Delete that run "
                            "folder by hand, then create the run again.")
    if at is not None and at > row[0]:
        raise APIError(409, "This run has only been generated up to " + row[0] +
                       ". Advance it first (POST advance), or read at or before that time.")
    return row[0]


def _room(conn):
    """Give one connection a page cache large enough to hold the tracking tables.

    The frozen as-of query (query_records._visible) lets SQLite walk the t_recorded
    index: at a clock near the end of the records that is every row of the table,
    fetched one by one in recorded order, and in the twin's files that order is not
    the order on disk. With SQLite's default 2 MB cache each of those fetches reads
    its page from the file again (measured: 0.6 to 1.6 s for one read of trk_events).
    The setting changes no answer; the memory is taken only as pages are read and is
    given back when the connection closes.
    """
    conn.execute("PRAGMA cache_size=-%d" % CACHE_KIB)
    return conn


def _connect(path, mode="ro"):
    conn = sqlite3.connect(path.resolve().as_uri() + "?mode=" + mode, uri=True)
    conn.row_factory = sqlite3.Row
    return _room(conn)


def _json_text(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False)


def _insert(conn, table, row):
    # Only internal constant table/column names reach this helper.
    conn.execute("INSERT INTO " + table + " (" + ",".join(row) + ") VALUES (" +
                 ",".join("?" for _ in row) + ")", tuple(row.values()))


@contextmanager
def _tracking(conn, path):
    """Uncommitted run facts, through the same authorizer and visibility rule."""
    records.use_db(path)
    conn.execute("PRAGMA query_only=ON")
    conn.set_authorizer(records._authorizer)
    records._state["conn"] = conn
    try:
        yield
    finally:
        records._state["conn"] = None
        conn.set_authorizer(None)
        conn.execute("PRAGMA query_only=OFF")


def _pending(as_of):
    return [s for s in records.lims_samples(None, None, None, as_of)
            if not s["result_recorded"]]


def _next_order(conn, prefix=""):
    """1 + the largest write order of the ledger's decisions, agent runs and Supervisor's log rows (task 3A):
    the order of the row written now. One count for the three tables (review 2Q, finding M1)."""
    top = 0
    for table in ("decisions", "agent_runs", "supervisor_log"):
        if _has_table(conn, table, prefix) and "write_order" in {
                r[1] for r in conn.execute("PRAGMA %stable_info(%s)" % (prefix, table))}:
            top = max(top, conn.execute("SELECT coalesce(max(write_order),0) FROM %s%s"
                                        % (prefix, table)).fetchone()[0])
    return top + 1


# ----------------------------------------------------------------------------------------------
# Lane G1: the laboratory's e-mails as they arrive (free text), the match an agent proposes and
# the match a person confirms or corrects. Nothing is a lab result before a person confirmed it.

def _has_table(conn, name, prefix=""):
    return bool(conn.execute("SELECT 1 FROM " + prefix + "sqlite_master WHERE type='table' AND name=?",
                             (name,)).fetchone())
