"""The page starts one agent run ("run again live", the chat): one job at a time for the server.

The server (twin_server.py) checks the request and the run under its lock WORK, then calls
start() still under WORK; start() only launches the Supervisor and returns. The wait is in a
daemon thread that takes this module's own lock, never WORK: the Supervisor posts its record back
to the same server, which needs WORK. Lock order is always WORK, then _LOCK.

Nothing of the child's output reaches an HTTP answer: stdout and stderr go to a log file.

THE CHAIN (wave 3, task 3B: docs/plan-incident-supervisor.md, "The path, step by step", row 4)
`agent: "incident-run"` starts a Chain instead of one agent run. ONE Chain object holds the job slot
(_CURRENT) and so the clock (running_on) from its start to its end, between two steps too. Each step
is today's single job: same command, same arguments, same 660 s limit, same kill of the tree, its
own log file. After each step the next one is worked out again by twin_playbook.next_step from the
ledger, so a signature placed meanwhile is picked up. A step counts as tried once the Supervisor's
log says it started: a failing step, one that leaves no record and one killed at its limit are
logged step_failed, do not stop the next step and are not started again by this chain. The bounds
(steps a chain, chains a run) are counted in the ledger by next_step, from the log rows.

STOP (task 3C): stop(run) asks the running chain to start no further step and kills the running
step's process tree, waiting at most STOP_LIMIT seconds. A step a stop ended is logged step_stopped
(never step_failed): it is neither done nor failed, so "Run again" (a new chain) may start it. A stop
that arrives while the chain works out its next step logs no step at all; one that arrives in the
moment between the step_started row and the launch logs step_stopped "stopped_before_start".

The server hands the chain two callables (join_chain); the chain never touches a database itself:
    read_state(run, case_id) -> (procedure, state)   procedure: the loaded definition
        (twin_playbook.load); state: the playbook's state of this case at the run's current clock,
        built from the ledger, with `log` (this case's Supervisor log rows) and `chains_in_run`.
    write_log(run, case_id, row) -> None   one row of the Supervisor's log; the server adds the
        story time (the run's cursor), the order (the ledger's shared counter) and the version.
        row = {event, step, agent, signature, purpose, state, seconds, by}.
Both raise when they cannot do their work; the chain then ends (it never starts a step that the
log does not say it started).

LOCK RULE: the chain takes the work lock (WORK, inside read_state and write_log) only between two
steps and never while it holds the job lock (_LOCK). Lock order stays WORK, then _LOCK.

THE CHECK OF THE LABORATORY MAIL (task 4A)
`agent: "mail-check"` starts a MailCheck: a job without a case. The server picks the inbox e-mails in
state "waiting" at the run's clock (ordered by received_at, then message_id) and hands them to
start_mail(), which keeps the first MAIL_LIMIT; the list is fixed there. One Quality Signal process an
e-mail, one after the other, each today's single job (same 660 s limit, same kill of the tree, its own
log file), with --message <id> and neither --case nor --again. Like a chain, ONE MailCheck holds the
job slot (and so the clock, running_on) from its start to its end. The side effect is tested, not the
exit code: the e-mail's state is read again (read_mail, joined by the server through join_mail, which
takes WORK) right before each launch and right after each process ends. A failed e-mail does not stop
the next one. This job writes nothing to the Supervisor's log (supervisor_log is keyed by case) and
sets no step token: its records are the agent runs the Supervisor posts, and (review 4D, F1) one row of
the ledger table mail_attempts for each reading that ended failed, no_record or too_long, written by the
server's note_mail. The server picks e-mails never tried first; after MAIL_TRIES failed readings an
e-mail is "unreadable", left for a person and never picked again.
    read_mail(run, message_id) -> state   the e-mail's inbox state at the run's clock ("waiting",
        "unreadable", "proposed", "no_match", "confirmed", "corrected"), or None when it is not in the inbox.
    note_mail(run, message_id, outcome, launched) -> state   records one failed reading (launched: the
        real time its process was started, ISO 8601 UTC); returns the state afterwards, as read_mail.
"""
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import time

try:
    from . import twin_paths as paths
    from . import twin_playbook as playbook
except ImportError:
    import twin_paths as paths
    import twin_playbook as playbook

LOG = logging.getLogger("twin.jobs")
ROOT = paths.ROOT                                   # the repository of this server: the child's cwd
OUT = ROOT / "agents" / "_out"                      # the Supervisor's --out
LOGS = OUT / "_jobs"                                # one log file per job
STARTABLE = ("lot-scoping", "root-cause", "chat", "regulatory-notification", "recall-coordination")
CASE_ID = r"CASE/S-[0-9]{2}-[0-9]{4,}"              # ASCII digits only (\d also takes other scripts)
QUESTION_LIMIT = 1000
AGENT_TIMEOUT = 300                                 # the Supervisor's own --timeout, seconds
TIME_LIMIT = 660                                    # seconds before the job is killed with its tree
FIELDS = {"run", "as_of", "agent", "case_id"}
NOT_INSTALLED = "The agents are not installed on this server."
ADVANCE_WAITS = "An agent is reading this run's records; the clock waits until it has finished."
RECORDED = "The agent run is recorded."
FAILED_RECORDED = "The agent run failed; the failed run is recorded."   # Supervisor exit 1
FAILED = "The agent run failed and is not in the ledger."              # exit 2 or any other code
TOO_LONG = "The agent took too long and was stopped."
NOT_STARTED = "The agent could not be started."
CHAIN_AGENT = "incident-run"                        # the chain of the investigation (wave 3)
MAIL_AGENT = "mail-check"                           # the check of the laboratory mail (task 4A): no case
MAIL_CHILD = "quality-signal"                       # the agent each e-mail's process runs
MAIL_LIMIT = 5                                      # e-mails one check reads at most
MAIL_TRIES = 2                                      # review 4D, F1: failed readings before an e-mail is "unreadable"
MAIL_FIELDS = {"run", "as_of", "agent"}
ACCEPTED = STARTABLE + (CHAIN_AGENT, MAIL_AGENT)
CHAIN_BY = "Incident Supervisor"                    # `by` of the chain's log rows
CHAIN_NOT_JOINED = "The Incident Supervisor's chain is not joined to this server."
CHAIN_NOT_CONFIRMED = ("Nothing is started: a person has not confirmed the start of the investigation of "
                       "this case (RP-01 §4.3).")
CHAIN_DONE = "The chain has ended: every step it started is recorded."
CHAIN_FAILED = "The chain has ended: %d of its steps failed. Run again starts a new chain."
CHAIN_LIMIT = ("The chain has ended at its limit of %d steps; steps remain to be done. Run again starts a "
               "new chain.")
CHAIN_LIMIT_FAILED = ("The chain has ended at its limit of %d steps; %d of its steps failed and steps remain "
                      "to be done. Run again starts a new chain.")
CHAIN_STOPPED = "The chain was stopped."
CHAIN_FAULT = "The chain stopped: the Supervisor's log could not be read or written."
NO_CHAIN = "No chain is running on this run."
STOP_LIMIT = 15                                     # seconds the stop route waits for the step's processes
STOP_DONE = "The chain is stopped: no further step starts, and the step that was running is ended."
STOP_LATE = ("The chain starts no further step, but the step that was running did not end within %d seconds; "
             "it is ended at its own time limit at the latest." % STOP_LIMIT)
# The `state` word of the chain's log rows. step_started: running. step_ended: recorded.
# step_failed: failed (exit 1, the failed run is recorded), no_record (exit 2 or other), too_long
# (killed at TIME_LIMIT), not_started (could not be launched). step_stopped: stopped (a person's
# Stop killed it), stopped_before_start. chain_started: null. chain_ended: done, stopped, fault,
# steps_per_chain, interrupted (a chain cut by a server stop, closed by the server after its restart).
STOPPED_STATES = ("stopped", "stopped_before_start")
# The check of the laboratory mail (task 4A): fixed sentences only, never a child's output or an e-mail's text.
MAIL_NONE = "No laboratory e-mail waits for a match at the run's clock."
MAIL_NOT_JOINED = "The check of the laboratory mail is not joined to this server."
MAIL_DONE = "The laboratory mail was checked: %d e-mail(s) read."
MAIL_FAILED = "The laboratory mail was checked: %d of %d e-mail(s) gave no proposal. Run it again."
# Review 4D, F1: some e-mails of the check failed for the MAIL_TRIES-th time; they are left for a person.
MAIL_LEFT = ("The laboratory mail was checked: %d of %d e-mail(s) gave no proposal. %d e-mail(s) are left for a "
             "person to match by hand.")
MAIL_LEFT_AGAIN = MAIL_LEFT + " Run it again for the other %d."
MAIL_STOPPED = "The check of the laboratory mail was stopped."
# The stop route's answers for a check of the laboratory mail (the chain's own are STOP_DONE and STOP_LATE).
MAIL_STOP_DONE = ("The check of the laboratory mail is stopped: no further e-mail is read, and the reading "
                  "that was running is ended.")
MAIL_STOP_LATE = ("The check of the laboratory mail reads no further e-mail, but the reading that was running "
                  "did not end within %d seconds; it is ended at its own time limit at the latest." % STOP_LIMIT)
# The `state` of one e-mail in the job: next, running, then one outcome. The first four count as ok.
MAIL_OK = ("proposed", "no_match", "skipped", "decided")
MAIL_DECIDED = ("confirmed", "corrected")          # inbox states a person's decision gives
# Review 3F, F1: a random secret per chain step, in the child's environment under this name. The child
# sends it back with its record (POST agent-runs, field step_token); only a run that carries the running
# step's secret is tied to that step. The secret is kept in this process's memory for the step's time
# only: never in a read, the job's public state, a log file or the ledger.
STEP_TOKEN_ENV = "TWIN_STEP_TOKEN"


class JobError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def _read_command():
    """TWIN_AGENT_COMMAND, a JSON list of strings, read once when the server starts."""
    text = os.environ.get("TWIN_AGENT_COMMAND")
    if not text:
        return [str(ROOT / ".venv" / "Scripts" / "python.exe"), "-B", "-m", "agents.twin_agents.supervisor"]
    try:
        command = json.loads(text)
    except ValueError:
        command = None
    if not isinstance(command, list) or not command or not all(isinstance(c, str) and c for c in command):
        LOG.warning("TWIN_AGENT_COMMAND is not a JSON list of strings; agents cannot be started.")
        return None
    return command


COMMAND = _read_command()
_LOCK = threading.Lock()
_CURRENT = None          # the running job (one for the whole server); a chain's job for its whole time
_LATEST = {}             # run -> its latest job since the server started (memory only)
_JOIN = None             # (read_state, write_log), handed by the server through join_chain()
_READ_MAIL = None        # read_mail, handed by the server through join_mail()
_NOTE_MAIL = None        # note_mail (review 4D, F1), handed by the server through join_mail()


def join_chain(read_state, write_log):
    """The server hands the chain its two functions (see the top of this module). None, None unjoins."""
    global _JOIN
    _JOIN = (read_state, write_log) if read_state and write_log else None


def join_mail(read_mail, note_mail=None):
    """The server hands the check of the laboratory mail its read function and its note function (see the top).
    None unjoins. Without note_mail a reading that left no record is not counted (review 4D, F1)."""
    global _READ_MAIL, _NOTE_MAIL
    _READ_MAIL = read_mail or None
    _NOTE_MAIL = note_mail or None


def set_command(command):
    """For tests: the command that starts the Supervisor (a list), or None."""
    global COMMAND
    COMMAND = list(command) if command else None


def check_body(params):
    """The request's own fields, before anything touches the run. Returns the five values."""
    if not isinstance(params, dict):
        raise JobError(400, "Send a JSON object.")
    agent = params.get("agent")
    if not isinstance(agent, str) or agent not in ACCEPTED:
        raise JobError(400, "agent must be one of " + ", ".join(ACCEPTED) + ".")
    if agent == MAIL_AGENT:                       # task 4A: no case, no question
        if set(params) != MAIL_FIELDS:
            raise JobError(400, "Use exactly " + ", ".join(sorted(MAIL_FIELDS)) + "." +
                           (" The question is for the chat only." if "question" in params else ""))
        if any(not isinstance(params[k], str) or not params[k] for k in MAIL_FIELDS):
            raise JobError(400, "run, as_of and agent must be nonempty text.")
        return params["run"], params["as_of"], agent, None, None
    fields = FIELDS | ({"question"} if agent == "chat" else set())
    if set(params) != fields:
        raise JobError(400, "Use exactly " + ", ".join(sorted(fields)) + "." +
                       (" The question is for the chat only." if "question" in params else ""))
    if any(not isinstance(params[k], str) or not params[k] for k in FIELDS):
        raise JobError(400, "run, as_of, agent and case_id must be nonempty text.")
    question = None
    if agent == "chat":
        question = params["question"].strip() if isinstance(params["question"], str) else ""
        if not 1 <= len(question) <= QUESTION_LIMIT or "\x00" in question:
            raise JobError(400, "question must be text of 1 to %d characters." % QUESTION_LIMIT)
        try:
            question.encode("utf-8")              # a lone surrogate (JSON "\ud800") is not text
        except UnicodeEncodeError:
            raise JobError(400, "question must be text of 1 to %d characters." % QUESTION_LIMIT) from None
    return params["run"], params["as_of"], agent, params["case_id"], question


def check_case_id(case_id):
    if len(case_id) > 40 or not re.fullmatch(CASE_ID, case_id):
        raise JobError(400, "case_id must be a case ID such as CASE/S-26-1159.")
    return case_id


def _wall(moment):
    return datetime.fromtimestamp(moment, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if moment else None


def _public(job):
    """Called under _LOCK. A chain's job also has `step` (the step running now, or null) and `steps`
    (the steps it ended, in order); a single job keeps exactly its nine keys."""
    ended = job["ended"]
    seconds = (ended or time.time()) - job["started"]
    out = {"run": job["run"], "agent": job["agent"], "case_id": job["case_id"],
           "state": "ended" if ended else "running", "ok": job["ok"], "reason": job["reason"],
           "started_wall": _wall(job["started"]), "ended_wall": _wall(ended), "seconds": round(seconds, 1)}
    chain = job.get("chain")
    if chain is not None:
        now = chain.current
        out["step"] = None if now is None else {"step": now["step"], "agent": now["agent"],
                                                "signature": now["signature"], "started_wall": _wall(now["started"])}
        out["steps"] = [dict(row) for row in chain.ended_steps]
    mail = job.get("mail")
    if mail is not None:                              # task 4A: the e-mails of the check, in order
        out["emails"] = [dict(row) for row in mail.emails]
    return out


def running_on(run):
    """True while a job is running on this run (POST advance waits)."""
    with _LOCK:
        return _CURRENT is not None and _CURRENT["run"] == run


def status(run):
    """GET agent-jobs: the latest job of this run since the server started, and whether any runs."""
    with _LOCK:
        job = _LATEST.get(run)
        return {"job": _public(job) if job else None, "busy": _CURRENT is not None}


def start(run, agent, case_id, question, port):
    """Launch the Supervisor for one agent run and return at once. The caller has checked run,
    clock and case, and holds WORK; this function never waits for the child."""
    global _CURRENT
    case_id = check_case_id(case_id)
    if agent == CHAIN_AGENT:
        return _start_chain(run, case_id, port)
    with _LOCK:
        _check_free()
        job = {"run": run, "agent": agent, "case_id": case_id, "started": time.time(), "ended": None,
               "ok": None, "reason": None}
        try:
            child = _launch(run, agent, case_id, question, port,
                            "%s-%s.log" % (run, time.strftime("%Y%m%d-%H%M%S")))
        except JobError:
            job.update(ended=time.time(), ok=False, reason=NOT_STARTED)
            _LATEST[run] = job
            raise
        _CURRENT = _LATEST[run] = job
        threading.Thread(target=_wait, args=(job, *child, TIME_LIMIT), name="agent-job", daemon=True).start()
        return _public(job)


def _check_free():
    """Under _LOCK: refuse when a job runs or the agents are not installed."""
    if _CURRENT is not None:
        raise JobError(409, "An agent is already running: %s on run %s. Wait until it has finished."
                       % (_CURRENT["agent"], _CURRENT["run"]))
    if not COMMAND or not Path(COMMAND[0]).is_file():
        raise JobError(503, NOT_INSTALLED)


def _launch(run, agent, case_id, question, port, log_name, token=None, message_id=None):
    """Under _LOCK: start the Supervisor for one agent run, its output to LOGS/log_name. Returns
    (process, log, question_file, group); raises JobError(500, NOT_STARTED) when it cannot.
    token: a chain step's secret (review 3F, F1), given to the child in its environment only
    (STEP_TOKEN_ENV), never on its command line; a single job gets none.
    message_id: the check of the laboratory mail (task 4A): --message <id> instead of --case and
    --again (the Supervisor then reads only that e-mail, and never one that has a proposal)."""
    question_file = log = None
    env = {k: v for k, v in os.environ.items() if k != STEP_TOKEN_ENV}
    if token:
        env[STEP_TOKEN_ENV] = token
    try:
        LOGS.mkdir(parents=True, exist_ok=True)
        target = ["--message", message_id] if message_id is not None else ["--case", case_id, "--again"]
        argv = list(COMMAND) + ["--base", "http://127.0.0.1:%d" % port, "--run", run, "--agent", agent,
                                *target, "--timeout", str(AGENT_TIMEOUT), "--out", str(OUT)]
        if question is not None:
            handle, question_file = tempfile.mkstemp(prefix="twin-question-", suffix=".txt")
            with os.fdopen(handle, "w", encoding="utf-8", newline="") as f:
                f.write(question)
            argv += ["--question-file", question_file]
        log = open(LOGS / log_name, "ab")
        process = subprocess.Popen(argv, cwd=str(ROOT), stdin=subprocess.DEVNULL, stdout=log,
                                   stderr=subprocess.STDOUT, shell=False, env=env,
                                   start_new_session=sys.platform != "win32")
    except Exception:
        LOG.exception("Could not start the agent %s on run %s", agent, run)
        if log:
            log.close()
        _remove(question_file)
        raise JobError(500, NOT_STARTED) from None
    return process, log, question_file, _job_object(process)   # the child's children join the job object


def _remove(path):
    if path:
        try:
            os.unlink(path)
        except OSError:
            LOG.warning("Could not delete the question file %s", path)


def _job_object(process):
    """Windows: put the child in a job object, so that the processes it starts (the Supervisor's
    tool server and model runtime) can be ended with it even after the child itself has exited
    (taskkill /T finds no tree under a dead parent). None elsewhere or when it cannot be made."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateJobObjectW.restype = wintypes.HANDLE
        k32.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
        k32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
        k32.CloseHandle.argtypes = (wintypes.HANDLE,)
        handle = k32.CreateJobObjectW(None, None)
        if not handle:
            return None
        if not k32.AssignProcessToJobObject(handle, int(process._handle)):
            k32.CloseHandle(handle)
            return None
        return handle
    except Exception:
        LOG.warning("Could not put the agent job in a job object; its children may outlive it.")
        return None


def _end_group(process, group):
    """End whatever the child started, also when the child has already ended by itself."""
    try:
        if group is not None:
            import ctypes
            from ctypes import wintypes
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.TerminateJobObject.argtypes = (wintypes.HANDLE, wintypes.UINT)
            k32.CloseHandle.argtypes = (wintypes.HANDLE,)
            k32.TerminateJobObject(group, 1)
            k32.CloseHandle(group)
        elif sys.platform != "win32":
            os.killpg(process.pid, 9)                 # the child's own session (start_new_session)
    except (OSError, ProcessLookupError):
        pass
    except Exception:
        LOG.exception("Could not end the agent job's process group")


def _kill_tree(process, timeout=None):
    """Kill the child and its tree. With a timeout, taskkill is given at most that many seconds."""
    if sys.platform == "win32":
        try:
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, check=False, timeout=timeout)
        except subprocess.TimeoutExpired:
            LOG.warning("taskkill did not end within %s s for process %s", timeout, process.pid)
    else:
        try:
            process.kill()
        except OSError:
            pass


def _wait(job, process, log, question_file, group, limit):
    """The job's own thread: wait, kill after the limit, record how it ended. Never takes WORK."""
    global _CURRENT
    code, killed = _wait_child(process, log, question_file, group, limit)
    ok = code == 0 and not killed
    # The Supervisor's exit code: 0 recorded, 1 failed and recorded, 2 (or anything else) not recorded.
    reason = (TOO_LONG if killed else RECORDED if code == 0 else FAILED_RECORDED if code == 1 else FAILED)
    with _LOCK:
        job.update(ended=time.time(), ok=ok, reason=reason)
        if _CURRENT is job:
            _CURRENT = None
    LOG.info("Agent job %s on %s ended: exit %s%s", job["agent"], job["run"], code, " (killed)" if killed else "")


def _wait_child(process, log, question_file, group, limit):
    """Wait for one child, kill its tree after the limit, end what it started. Returns (exit code or
    None, killed). Takes no lock."""
    killed = False
    try:
        try:
            code = process.wait(timeout=limit)
        except subprocess.TimeoutExpired:
            killed = True
            _kill_tree(process)
            try:
                code = process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                process.kill()
                code = process.wait()
    except Exception:
        LOG.exception("Waiting for the agent job failed")
        code = None
    finally:
        _end_group(process, group)                    # grandchildren never outlive the job
        log.close()
        _remove(question_file)
    return code, killed


# ------------------------------------------------------------------------------- the chain
def _start_chain(run, case_id, port):
    """Called by start() under WORK, in the request thread. Claims the slot, then (outside _LOCK)
    reads the state and writes chain_started; on any refusal the slot is given back and nothing is
    remembered for the run."""
    global _CURRENT
    if _JOIN is None:
        raise JobError(503, CHAIN_NOT_JOINED)
    chain = Chain(run, case_id, port, *_JOIN)
    with _LOCK:
        _check_free()
        _CURRENT = chain.job
    try:
        chain.open()
    except BaseException:
        with _LOCK:
            if _CURRENT is chain.job:
                _CURRENT = None
        raise
    with _LOCK:
        _LATEST[run] = chain.job
        answer = _public(chain.job)
    threading.Thread(target=chain.work, name="incident-run", daemon=True).start()
    return answer


def chain_case(run):
    """The case of the chain running on this run in this server, or None (the server's closing of
    interrupted chains leaves that one alone)."""
    with _LOCK:
        job = _CURRENT
        return job["case_id"] if job is not None and job["run"] == run and job.get("chain") else None


def step_token_matches(run, case_id, agent, token):
    """True when `token` is the secret of the chain step running now on this run, case and agent
    (review 3F, F1). Anything else, a missing or malformed token included, is False: the posted run
    is then a run made by hand. Takes _LOCK for a moment (the caller may hold WORK)."""
    if not isinstance(token, str) or not token:
        return False
    with _LOCK:
        job = _CURRENT
        chain = job.get("chain") if job is not None else None
        if chain is None or job["run"] != run or job["case_id"] != case_id or chain.token is None:
            return False
        want_agent, want = chain.token
    return agent == want_agent and secrets.compare_digest(token.encode("utf-8", "replace"), want.encode("ascii"))


def stop(run, limit=STOP_LIMIT):
    """For the stop route (task 3C): stop the chain running on this run. No further step starts; the
    step running now is killed with its tree. Never takes WORK, and holds _LOCK only for moments.
    Waits at most `limit` seconds: for taskkill, then for the chain's thread to see the step's process
    end (that thread also ends the step's job object, so its grandchildren are gone too).
    Returns (ended, job): ended is False when the limit was reached; the chain then still starts no
    further step and its thread kills the step at the step's own TIME_LIMIT at the latest.
    JobError 409 (NO_CHAIN) when no chain of this run is running in this server.
    Task 4A: a running check of the laboratory mail is stopped the same way (its current e-mail's process
    tree is killed, the remaining e-mails are not started), with the same answers. A single job is not."""
    began = time.monotonic()
    with _LOCK:
        job = _CURRENT
        chain = None if job is None or job["run"] != run else (job.get("chain") or job.get("mail"))
        if chain is None:
            raise JobError(409, NO_CHAIN)
        process = chain.ask_stop()
    ended = True
    if process is not None:
        _kill_tree(process, timeout=limit)            # outside _LOCK: taskkill may take a moment
        ended = False
        while time.monotonic() - began < limit:
            with _LOCK:
                if chain.process is not process:      # the chain's thread has seen the step end
                    ended = True
                    break
            time.sleep(0.05)
    with _LOCK:
        return ended, _public(job)


class Chain:
    """One investigation chain: owns the job slot from open() to the end of work(), between steps too.

    open()       request thread, under WORK: refuses (JobError 409) without the decision "Start the
                 investigation", when nothing is due or a bound is reached; else writes chain_started.
    work()       the chain's own thread: one step at a time, each today's single job; ends with
                 chain_ended and gives the slot back.
    ask_stop()   under _LOCK: no further step; returns the process to kill, if one runs.
    """

    def __init__(self, run, case_id, port, read_state, write_log):
        self.run, self.case_id, self.port = run, case_id, port
        self.read_state, self.write_log = read_state, write_log
        self.job = {"run": run, "agent": CHAIN_AGENT, "case_id": case_id, "started": time.time(),
                    "ended": None, "ok": None, "reason": None, "chain": self}
        self.current = None           # the step running now: {step, agent, signature, purpose, started}
        self.ended_steps = []         # [{step, agent, signature, state, seconds}]
        self.process = None
        self.token = None             # (agent, secret) of the step running now (F1); never made public
        self.stopping = False

    def _log(self, event, item=None, state=None, seconds=None):
        self.write_log(self.run, self.case_id, {
            "event": event, "step": item and item["step"], "agent": item and item["agent"],
            "signature": item and item["signature"], "purpose": item and item["purpose"], "state": state,
            "seconds": None if seconds is None else round(seconds, 1), "by": CHAIN_BY})

    def _next(self):
        procedure, state = self.read_state(self.run, self.case_id)
        return procedure, state, playbook.next_step(procedure, state)

    def open(self):
        procedure, state, result = self._next()
        if state["start"] is None:
            raise JobError(409, CHAIN_NOT_CONFIRMED)
        if result["chain"]["open"]:
            # This chain holds the slot, so an open chain in the log is one that never ended (its server
            # was killed): close it and read again.
            self._log("chain_ended", state="interrupted")
            procedure, state, result = self._next()
        if not result["due"]:
            raise JobError(409, result["reason"])     # a fixed sentence of twin_playbook (limits included)
        self._log("chain_started")

    def ask_stop(self):
        self.stopping = True
        return self.process

    def work(self):
        global _CURRENT
        started, failed, end, limit = set(), 0, "done", None
        try:
            while True:
                procedure, _, result = self._next()
                limit = procedure["limits"]["steps_per_chain"]
                if self.stopping or not result["due"]:
                    end = "stopped" if self.stopping else (result["limit_reached"] or "done")
                    break
                item = result["due"][0]
                key = (item["step"], item["agent"], item["signature"])
                if key in started or len(started) >= limit:
                    # The log read back does not show a step this chain started: end, never loop.
                    LOG.error("Chain on %s: the Supervisor's log does not show step %s as started.", self.run, key)
                    end = "fault"
                    break
                started.add(key)
                self._log("step_started", item, "running")
                outcome, seconds = self._step(item)
                # A step a person's Stop ended is not a failed step (review of 3A/3B, finding 3).
                event = ("step_ended" if outcome == "recorded" else
                         "step_stopped" if outcome in STOPPED_STATES else "step_failed")
                self._log(event, item, outcome, seconds)
                failed += event == "step_failed"
                with _LOCK:
                    self.ended_steps.append({"step": item["step"], "agent": item["agent"],
                                             "signature": item["signature"], "state": outcome,
                                             "seconds": round(seconds, 1)})
                    self.current = None
                if outcome in STOPPED_STATES:
                    end = "stopped"
                    break
        except Exception:
            LOG.exception("The chain on run %s stopped", self.run)
            end = "fault"
        try:
            self._log("chain_ended", state=end, seconds=time.time() - self.job["started"])
        except Exception:
            LOG.exception("The chain on run %s could not write its end", self.run)
            end = "fault"
        if end == "fault":
            reason = CHAIN_FAULT
        elif end == "stopped":
            reason = CHAIN_STOPPED
        elif end == "steps_per_chain":                # steps remain: never "every step is recorded"
            reason = CHAIN_LIMIT_FAILED % (limit, failed) if failed else CHAIN_LIMIT % limit
        else:
            reason = CHAIN_FAILED % failed if failed else CHAIN_DONE
        with _LOCK:
            self.job.update(ended=time.time(), ok=end == "done" and not failed, reason=reason)
            self.current = None
            if _CURRENT is self.job:
                _CURRENT = None
        LOG.info("Chain on %s ended: %s, %d step(s) failed", self.run, end, failed)

    def _step(self, item):
        """Today's single job for one step, with its own log file. Returns (state word, seconds)."""
        began = time.time()
        with _LOCK:
            if self.stopping:                         # stopped while its step_started row was written
                return "stopped_before_start", 0.0
            self.current = dict(item, started=began)
            token = secrets.token_hex(32)
            try:
                child = _launch(self.run, item["agent"], self.case_id, None, self.port, "%s-%s-%s-%s.log" % (
                    self.run, time.strftime("%Y%m%d-%H%M%S"), item["step"], item["agent"]), token=token)
            except JobError:
                return "not_started", time.time() - began
            self.process = child[0]
            self.token = (item["agent"], token)
        code, killed = _wait_child(*child, TIME_LIMIT)
        with _LOCK:
            self.process = None
            self.token = None
            stopped = self.stopping
        seconds = time.time() - began
        if stopped and code != 0:
            return "stopped", seconds
        return ("too_long" if killed else "recorded" if code == 0 else "failed" if code == 1
                else "no_record"), seconds


# ------------------------------------------------------------- the check of the laboratory mail (task 4A)
_READ_FAULT = object()                                # read_mail raised: the state is not known


def start_mail(run, waiting, port):
    """Called by the server under WORK, in the request thread, once it has checked the run and the clock
    and closed an interrupted chain. waiting: the message ids in state "waiting" at the run's clock, ordered
    by received_at then message_id; the first MAIL_LIMIT are kept and the list is fixed here. Refuses with
    409 (MAIL_NONE) when it is empty, then with today's slot rules (409 busy, 503 not installed or not joined,
    500 not started); a refusal launches nothing, takes no slot and remembers nothing for the run. The first
    e-mail's process is launched here, as a single job's is; the others in the job's own thread."""
    global _CURRENT
    waiting = list(waiting or ())[:MAIL_LIMIT]
    if not waiting:
        raise JobError(409, MAIL_NONE)
    with _LOCK:
        _check_free()
        if _READ_MAIL is None:
            raise JobError(503, MAIL_NOT_JOINED)
        mail = MailCheck(run, waiting, port, _READ_MAIL, _NOTE_MAIL)
        child = mail.launch(0)                        # JobError(500, NOT_STARTED): nothing is taken
        _CURRENT = _LATEST[run] = mail.job
        answer = _public(mail.job)
    threading.Thread(target=mail.work, args=(child,), name="mail-check", daemon=True).start()
    return answer


class MailCheck:
    """One check of the laboratory mail: owns the job slot from start_mail() to the end of work().

    launch(i)    under _LOCK: start e-mail i's Quality Signal process (--message, no --case, no --again).
    work(child)  the job's own thread: waits for e-mail 0's process (launched by start_mail), then reads,
                 launches and waits for each next e-mail in turn; gives the slot back at the end.
    ask_stop()   under _LOCK: no further e-mail; returns the process to kill, if one runs.

    The job writes nothing to the Supervisor's log (supervisor_log is keyed by case and this job has
    none) and sets no step token (a quality-signal run is never tied to a chain step): its only records
    are the agent runs the Supervisor posts. Its job's case_id is None.
    """

    def __init__(self, run, message_ids, port, read_mail, note_mail=None):
        self.run, self.port, self.read_mail, self.note_mail = run, port, read_mail, note_mail
        self.left = 0                                 # review 4D, F1: e-mails this check left for a person
        self.launched = None                          # real time (UTC, ISO) the current e-mail's process started
        self.job = {"run": run, "agent": MAIL_AGENT, "case_id": None, "started": time.time(),
                    "ended": None, "ok": None, "reason": None, "mail": self}
        # state: next, running, then proposed | no_match | skipped | decided | failed | too_long |
        # stopped | no_record | not_started. seconds: null until the e-mail's process has ended.
        self.emails = [{"message_id": m, "state": "next", "seconds": None} for m in message_ids]
        self.process = None
        self.stopping = False
        self.cut = False                              # a stop ended the job before its list was done

    def ask_stop(self):
        self.stopping = True
        return self.process

    def launch(self, index):
        row = self.emails[index]
        name = "%s-%s-mail-%s.log" % (self.run, time.strftime("%Y%m%d-%H%M%S"),
                                      re.sub(r"[^A-Za-z0-9_-]", "_", row["message_id"]))
        self.launched = datetime.now(timezone.utc).isoformat()
        child = _launch(self.run, MAIL_CHILD, None, None, self.port, name, message_id=row["message_id"])
        self.process = child[0]
        row["state"] = "running"
        return child

    def _read(self, message_id):
        """The e-mail's state at the run's clock; takes WORK (inside read_mail), so never under _LOCK."""
        try:
            return self.read_mail(self.run, message_id)
        except Exception:
            LOG.exception("The check of the laboratory mail on %s could not read e-mail %s", self.run, message_id)
            return _READ_FAULT

    def _note(self, message_id, outcome, launched):
        """Review 4D, F1: record one failed reading (server's note_mail, takes WORK: never under _LOCK). Returns the
        e-mail's state afterwards, or _READ_FAULT."""
        if self.note_mail is None or launched is None:
            return self._read(message_id)
        try:
            return self.note_mail(self.run, message_id, outcome, launched)
        except Exception:
            LOG.exception("The check of the laboratory mail on %s could not note e-mail %s", self.run, message_id)
            return _READ_FAULT

    def _end_row(self, row, state, seconds=None):
        with _LOCK:
            row.update(state=state, seconds=None if seconds is None else round(seconds, 1))

    def work(self, child):
        global _CURRENT
        try:
            for index, row in enumerate(self.emails):
                began = time.time()
                if index:
                    with _LOCK:
                        if self.stopping:
                            self.cut = True
                            break
                    before = self._read(row["message_id"])     # outside _LOCK: read_mail takes WORK
                    if before is _READ_FAULT:
                        self._end_row(row, "not_started")
                        continue
                    if before != "waiting":                    # a person (or someone else) was quicker
                        self._end_row(row, "skipped")
                        continue
                    with _LOCK:
                        if self.stopping:
                            self.cut = True
                            break
                        began = time.time()
                        try:
                            child = self.launch(index)
                        except JobError:
                            row["state"] = "not_started"
                            continue
                code, killed = _wait_child(*child, TIME_LIMIT)
                with _LOCK:
                    self.process = None
                    stopped = self.stopping
                seconds = time.time() - began
                after = self._read(row["message_id"])
                # The side effect decides, not the exit code.
                if after in ("proposed", "no_match"):
                    outcome = after
                elif after in MAIL_DECIDED:
                    outcome = "decided"
                elif stopped:
                    outcome = "stopped"
                elif killed:
                    outcome = "too_long"
                elif code == 1:
                    outcome = "failed"
                else:
                    outcome = "no_record"
                if outcome in ("failed", "too_long", "no_record"):
                    # Review 4D, F1: the failed reading is counted in the ledger; at the MAIL_TRIES-th the e-mail
                    # is "unreadable" and left for a person.
                    if self._note(row["message_id"], outcome, self.launched) == "unreadable":
                        self.left += 1
                self._end_row(row, outcome, seconds)
                if stopped:
                    self.cut = True
                    break
        except Exception:
            LOG.exception("The check of the laboratory mail on run %s stopped", self.run)
            with _LOCK:
                process, self.process = self.process, None
            if process is not None:
                _kill_tree(process)                   # outside _LOCK: taskkill may take a moment
        with _LOCK:
            for row in self.emails:
                if row["state"] in ("next", "running"):
                    row["state"] = "not_started" if row["state"] == "next" else "no_record"
            total = len(self.emails)
            bad = sum(row["state"] not in MAIL_OK for row in self.emails)
            reason = (MAIL_STOPPED if self.cut else MAIL_DONE % total if not bad
                      else MAIL_FAILED % (bad, total) if not self.left
                      else MAIL_LEFT % (bad, total, self.left) if self.left >= bad
                      else MAIL_LEFT_AGAIN % (bad, total, self.left, bad - self.left))
            self.job.update(ended=time.time(), ok=not bad and not self.cut, reason=reason)
            if _CURRENT is self.job:
                _CURRENT = None
        LOG.info("Check of the laboratory mail on %s ended: %d e-mail(s), %d without a proposal%s",
                 self.run, total, bad, " (stopped)" if self.cut else "")
