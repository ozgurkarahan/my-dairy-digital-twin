"""Attack attempts on POST/GET /api/agent-jobs (independent check). Stub children only, no model.

Server in this process on port TWIN_BREAK_PORT (default 8857); everything written goes to tests/_out/lane-break,
the chain's attempts (task 3F, docs/plan-incident-supervisor.md wave 3) to tests/_out/supervisor/3F/break.
Run from the repository root:
    python -B tests/twin/agents/_tools/break_agent_jobs.py            # every attempt
    python -B tests/twin/agents/_tools/break_agent_jobs.py --chain    # the chain's attempts only (3F)
Prints PASS/FAIL per attempt (PASS = the server behaved safely / as the brief says). Each chain attempt also
prints what the server answered.
"""
import glob
import http.client
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))           # tests/twin
import _support
OUT = _support.out("lane-break")
import twin_server as api
import twin_state
jobs = api.jobs

AT = "2026-11-03T15:00"
LATER = "2026-11-03T15:01"
RUNS = OUT / "runs"
STUB = HERE / "stub_supervisor.py"
STUB_CMD = [sys.executable, "-B", str(STUB)]
RESULTS = []
PORT = int(os.environ.get("TWIN_BREAK_PORT") or 8857)
OUT_3F = HERE.parents[2] / "_out" / "supervisor" / "3F" / "break"


def report(name, ok, detail=""):
    RESULTS.append((name, ok))
    print("%s  %s%s" % ("PASS" if ok else "FAIL", name, ("  -- " + detail) if detail else ""), flush=True)


def request(port, method, url, body=None, headers=None, timeout=60):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        headers = dict(headers or {})
        if body is not None and not isinstance(body, bytes):
            body = json.dumps(body).encode()
        if body is not None:
            headers.setdefault("Content-Type", "application/json")
        conn.request(method, url, body=body, headers=headers)
        r = conn.getresponse()
        data = r.read()
        try:
            return r.status, json.loads(data)
        except ValueError:
            return r.status, data.decode("utf-8", "replace")
    finally:
        conn.close()


def wait_idle(limit=60):
    stop = time.monotonic() + limit
    while jobs._CURRENT is not None and time.monotonic() < stop:
        time.sleep(0.1)
    return jobs._CURRENT is None


def pid_alive(pid):
    out = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid, "/NH", "/FO", "CSV"],
                         capture_output=True, text=True).stdout
    return ('"%d"' % pid) in out


def question_files():
    return set(glob.glob(os.path.join(tempfile.gettempdir(), "twin-question-*.txt")))


def main():
    chain_only = "--chain" in sys.argv[1:]
    saved = (twin_state.RUNS, jobs.OUT, jobs.LOGS, jobs.COMMAND, jobs.TIME_LIMIT)
    shutil.rmtree(RUNS, ignore_errors=True)
    twin_state.RUNS = RUNS
    jobs.OUT, jobs.LOGS = OUT / "agents-out", OUT / "logs"
    jobs.set_command(STUB_CMD)
    api._create_run("base", AT)
    data = api.write("intake", {"run": "base", "as_of": AT, "email":
                                "Sample: S-26-1159\nResult: detected\nReport: Synthetic positive"})["data"]
    case_id = data["cases"][0]["case_id"]
    os.environ["TWIN_STUB_AS_OF"] = AT
    server = api.make_server(PORT)
    port = server.server_port
    origin = "http://127.0.0.1:%d" % port
    threading.Thread(target=server.serve_forever, daemon=True).start()
    counter = [0]
    if chain_only:
        try:
            chain_attempts(port, origin)
        finally:
            wait_idle(60)
            server.shutdown()
            server.server_close()
            api.records.use_db(api.DATABASES["twin"])
            twin_state.RUNS, jobs.OUT, jobs.LOGS, jobs.COMMAND, jobs.TIME_LIMIT = saved
        print("\n%d PASS, %d FAIL" % (sum(ok for _, ok in RESULTS), sum(not ok for _, ok in RESULTS)))
        return

    def fresh():
        counter[0] += 1
        name = "b%02d" % counter[0]
        shutil.copytree(RUNS / "base", RUNS / name)
        return name

    def body(run, **over):
        b = {"run": run, "as_of": AT, "agent": "lot-scoping", "case_id": case_id}
        b.update(over)
        return b

    def start(b, hdrs=None, p=None):
        h = {"Origin": origin}
        h.update(hdrs or {})
        h = {k: v for k, v in h.items() if v is not None}
        return request(p or port, "POST", "/api/agent-jobs", b, h)

    try:
        # 1. 20 simultaneous starts -> exactly one 202
        os.environ["TWIN_STUB_MODE"] = "sleep:2"
        run = fresh()
        barrier = threading.Barrier(20)
        statuses = []

        def fire(i):
            barrier.wait()
            statuses.append(start(body(run, agent=jobs.STARTABLE[i % 2]))[0])
        threads = [threading.Thread(target=fire, args=(i,)) for i in range(20)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        report("20 simultaneous starts -> one 202, rest 409",
               statuses.count(202) == 1 and statuses.count(409) == 19, "statuses=%s" % sorted(statuses))
        wait_idle()

        # 2. odd run names
        os.environ["TWIN_STUB_MODE"] = "post"
        bad_runs = ["--help", "-x", "a" * 49, "CON", "nul", "../base", "base/../base", "base\\x", "base ",
                    "bаse", "ｂase", "base\x00", "base.", "COM1", ""]
        got = {r: start(body(r))[0] for r in bad_runs}
        report("odd run names refused (400/404), nothing started",
               all(s in (400, 404) for s in got.values()) and jobs._CURRENT is None,
               "" if all(s in (400, 404) for s in got.values()) else repr(got))

        # 3. odd case ids
        run = fresh()
        bad_cases = [case_id + " --model x", "--case", case_id + "\n", case_id + "\x00", "CASE/S-26-1159/../x",
                     "case/s-26-1159", "CASE\\S-26-1159", "C" * 5000, "CASE/S-٢٦-١١٥٩",
                     "CASE/S-26-1159​", "' OR 1=1 --"]
        got = {c[:30]: start(body(run, case_id=c))[0] for c in bad_cases}
        report("odd case ids refused (400/404), nothing started",
               all(s in (400, 404) for s in got.values()) and jobs.status(run)["job"] is None, repr(got))
        # The pattern itself: \d also takes non-ASCII digits (only reachable if such a case existed).
        try:
            jobs.check_case_id("CASE/S-٢٦-١١٥٩")
            report("case pattern refuses non-ASCII digits", False, "check_case_id accepted Arabic-Indic digits")
        except jobs.JobError:
            report("case pattern refuses non-ASCII digits", True)

        # 4. Origin variants
        variants = {
            "missing": None, "null": "null", "trailing slash": origin + "/", "upper scheme": origin.upper(),
            "trailing dot": "http://127.0.0.1.:%d" % port, "ipv6": "http://[::1]:%d" % port,
            "no port": "http://127.0.0.1", "other port": "http://127.0.0.1:%d" % (port + 1),
            "https": "https://127.0.0.1:%d" % port, "0.0.0.0": "http://0.0.0.0:%d" % port,
            "127.1": "http://127.1:%d" % port, "userinfo": "http://x@127.0.0.1:%d" % port,
            "LOCALHOST": "http://LOCALHOST:%d" % port, "localhost.": "http://localhost.:%d" % port,
        }
        got = {k: start(body(run), {"Origin": v})[0] for k, v in variants.items()}
        report("Origin variants all refused 403", all(s == 403 for s in got.values()) and jobs._CURRENT is None,
               "" if all(s == 403 for s in got.values()) else repr(got))
        got = {s: start(body(run), {"Sec-Fetch-Site": s})[0] for s in ("cross-site", "same-site", "none", "", "SAME-ORIGIN ")}
        ok = all(v == 403 for k, v in got.items() if k.strip().lower() != "same-origin")
        report("Sec-Fetch-Site other than same-origin refused", ok, repr(got))
        wait_idle()
        # duplicate Origin headers (non-browser): first good, second foreign
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        raw = json.dumps(body(fresh())).encode()
        conn.putrequest("POST", "/api/agent-jobs")
        for k, v in (("Content-Type", "application/json"), ("Content-Length", str(len(raw))),
                     ("Origin", origin), ("Origin", "http://evil.example")):
            conn.putheader(k, v)
        conn.endheaders(raw)
        dup = conn.getresponse().status
        conn.close()
        report("two Origin headers (good, foreign) refused", dup == 403, "status %d" % dup)
        wait_idle()

        # 5. start while WORK is held (a long advance): no deadlock, answered after release
        run = fresh()
        os.environ["TWIN_STUB_MODE"] = "post"
        held = threading.Event()
        release = threading.Event()

        def hold():
            with api.WORK:
                held.set()
                release.wait(3)
        threading.Thread(target=hold, daemon=True).start()
        held.wait()
        t0 = time.monotonic()
        timer = threading.Timer(3, release.set)
        timer.start()
        st = start(body(run))[0]
        waited = time.monotonic() - t0
        ended = wait_idle(60)
        report("start during held WORK waits, then 202, job ends ok",
               st == 202 and waited >= 2.5 and ended and jobs.status(run)["job"]["ok"] is True,
               "status %s waited %.1fs job=%s" % (st, waited, jobs.status(run)["job"]))
        # a long advance then the start: start at the old clock is refused after the advance
        run = fresh()
        st_adv = request(port, "POST", "/api/advance", {"run": run, "as_of": LATER})[0]
        st = start(body(run))[0]
        report("start at an old clock after advance refused 409", st_adv == 200 and st == 409, "%s %s" % (st_adv, st))

        # 6. job holds WORK while child posts? child posts while a write holds WORK -> still ends ok
        run = fresh()
        os.environ["TWIN_STUB_MODE"] = "sleep:1"
        st = start(body(run))[0]
        with api.WORK:                         # the child's POST arrives while WORK is held here
            time.sleep(2.5)
        report("child POST waits behind WORK, job still ends ok",
               st == 202 and wait_idle(60) and jobs.status(run)["job"]["ok"] is True, repr(jobs.status(run)))

        # 7. reads answered during a job, and GET leaks nothing
        run = fresh()
        os.environ["TWIN_STUB_MODE"] = "sleep:3"
        q = "SECRET-QUESTION-91x"
        st = start(body(run, agent="chat", question=q))[0]
        t0 = time.monotonic()
        rs = request(port, "GET", "/api/cases?run=%s&as_of=%s" % (run, AT))[0]
        read_s = time.monotonic() - t0
        other = request(port, "GET", "/api/agent-jobs?run=base")[1]
        mine = request(port, "GET", "/api/agent-jobs?run=" + run)[1]
        text = json.dumps([other, mine])
        report("reads answered during a job (<1.5 s)", st == 202 and rs == 200 and read_s < 1.5, "%.2fs" % read_s)
        report("GET agent-jobs shows no question, path or output",
               q not in text and "\\\\" not in text and "STUB-CHILD" not in text and other["job"] is None, text[:200])
        wait_idle()

        # 8. advance refused during a job; intake not (builder's note)
        run = fresh()
        os.environ["TWIN_STUB_MODE"] = "sleep:3"
        start(body(run))
        adv = request(port, "POST", "/api/advance", {"run": run, "as_of": LATER})[0]
        report("advance on the job's run refused 409", adv == 409, str(adv))
        wait_idle()

        # 9. question with a lone surrogate: answer, temp file left behind?
        run = fresh()
        os.environ["TWIN_STUB_MODE"] = "post"
        before = question_files()
        raw = b'{"run": "%s", "as_of": "%s", "agent": "chat", "case_id": "%s", "question": "why \\ud800"}' % (
            run.encode(), AT.encode(), case_id.encode())
        st, ans = request(port, "POST", "/api/agent-jobs", raw, {"Origin": origin})
        wait_idle()
        left = question_files() - before
        report("lone-surrogate question refused 400 and leaves no temp file",
               st == 400 and not left, "status %s %s; leftover files %d" % (st, ans, len(left)))
        for f in left:
            os.unlink(f)

        # 10. failed launch (command exists but is not executable): nothing left, not busy
        run = fresh()
        fake = OUT / "not-an-exe.exe"
        fake.write_text("x")
        jobs.set_command([str(fake)])
        before = question_files()
        st, ans = start(body(run, agent="chat", question="hello"))
        report("failed launch: not busy, question file removed",
               jobs._CURRENT is None and not (question_files() - before),
               "status %s job=%s" % (st, ans.get("job") if isinstance(ans, dict) else ans))
        report("failed launch answers an error status (not 202)", st != 202, "status %s" % st)
        jobs.set_command(STUB_CMD)

        # 11. kill path with a grandchild
        run = fresh()
        pids = OUT / "pids.json"
        if pids.exists():
            pids.unlink()
        code = ("import subprocess,sys,time,json,os;"
                "g=subprocess.Popen([sys.executable,'-c','import time; time.sleep(120)']);"
                "open(%r,'w').write(json.dumps([os.getpid(),g.pid]));time.sleep(120)" % str(pids))
        jobs.set_command([sys.executable, "-c", code])
        jobs.TIME_LIMIT = 3
        st = start(body(run))[0]
        ended = wait_idle(60)
        child, grand = json.loads(pids.read_text())
        time.sleep(1)
        report("kill after limit: job ended TOO_LONG, not busy",
               st == 202 and ended and jobs.status(run)["job"]["reason"] == jobs.TOO_LONG, repr(jobs.status(run)))
        report("kill after limit: child and grandchild gone",
               not pid_alive(child) and not pid_alive(grand), "child %s alive=%s grand %s alive=%s"
               % (child, pid_alive(child), grand, pid_alive(grand)))
        for pid in (child, grand):
            subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)

        # 12. child exits 0 but leaves a grandchild running (not tracked)
        run = fresh()
        pids.unlink()
        code = ("import subprocess,sys,json;"
                "g=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)']);"
                "open(%r,'w').write(json.dumps([0,g.pid]))" % str(pids))
        jobs.set_command([sys.executable, "-c", code])
        jobs.TIME_LIMIT = 660
        start(body(run))
        wait_idle(30)
        _, grand = json.loads(pids.read_text())
        alive = pid_alive(grand)
        report("child exits: its grandchild does not outlive the job", not alive,
               "grandchild %s alive=%s, job=%s" % (grand, alive, jobs.status(run)["job"]["reason"]))
        subprocess.run(["taskkill", "/PID", str(grand), "/F"], capture_output=True)

        # 13. server shutdown with a job running: job state is module-global
        jobs.set_command(STUB_CMD)
        os.environ["TWIN_STUB_MODE"] = "sleep:6"
        run = fresh()
        second = api.make_server(0)
        threading.Thread(target=second.serve_forever, daemon=True).start()
        st = request(second.server_port, "POST", "/api/agent-jobs", body(run),
                     {"Origin": "http://127.0.0.1:%d" % second.server_port})[0]
        second.shutdown()
        second.server_close()
        st2 = start(body(fresh()))[0]
        report("after its server shut down, a job does not block another server",
               st == 202 and st2 == 202, "start on 2nd %s, then on 1st %s" % (st, st2))
        wait_idle(60)
        report("job whose server is gone ends (not 'running' forever)",
               jobs.status(run)["job"]["state"] == "ended", repr(jobs.status(run)["job"]))
        wait_idle(60)

        # 14. unset TWIN_AGENT_COMMAND in a checkout without .venv: 503, nothing started
        env = dict(os.environ)
        env.pop("TWIN_AGENT_COMMAND", None)
        probe = ("import sys; sys.path.insert(0, %r); import twin_jobs as j;"
                 "from pathlib import Path; j.ROOT=Path(%r); del sys.modules['twin_jobs'];"
                 "import importlib, twin_paths; twin_paths.ROOT=Path(%r); j=importlib.import_module('twin_jobs');"
                 "print(j.COMMAND)" % (str(api.Path(api.__file__).parent), str(OUT), str(OUT)))
        cmd_line = subprocess.run([sys.executable, "-B", "-c", probe], capture_output=True, text=True, env=env).stdout
        report("TWIN_AGENT_COMMAND unset -> default under ROOT/.venv (is_file check gives 503)",
               ".venv" in cmd_line, cmd_line.strip()[-120:])
        jobs.set_command([str(OUT / "nope" / ".venv" / "Scripts" / "python.exe"), "-B"])
        st = start(body(fresh()))[0]
        report("missing default python -> 503, not busy", st == 503 and jobs._CURRENT is None, str(st))
        jobs.set_command(STUB_CMD)
        jobs.TIME_LIMIT = 660
        chain_attempts(port, origin)
    finally:
        wait_idle(60)
        server.shutdown()
        server.server_close()
        api.records.use_db(api.DATABASES["twin"])
        twin_state.RUNS, jobs.OUT, jobs.LOGS, jobs.COMMAND, jobs.TIME_LIMIT = saved
    print("\n%d PASS, %d FAIL" % (sum(ok for _, ok in RESULTS), sum(not ok for _, ok in RESULTS)))


# ------------------------------------------------------------------ the chain (task 3F: review of 3A, 3B, 3C)
CASE = "CASE/S-26-1159"
PERSON = {"name": "Alex Example", "role": "QA manager"}
CHAIN_AGENTS = ("regulatory-notification", "lot-scoping", "root-cause", "recall-coordination")
MODE_VARS = ["TWIN_STUB_MODE"] + ["TWIN_STUB_MODE_" + a.upper().replace("-", "_") for a in CHAIN_AGENTS]
LEAK_MARKS = ("Traceback", 'File "', ".py\"", ":\\\\", "STUB-CHILD", "sqlite3.")
FUTURE = "2026-11-03T15:05"


def modes(default="post", **per):
    """TWIN_STUB_MODE for every agent, and per agent (lot_scoping="forever")."""
    for name in MODE_VARS:
        os.environ.pop(name, None)
    os.environ["TWIN_STUB_MODE"] = default
    for agent, mode in per.items():
        os.environ["TWIN_STUB_MODE_" + agent.upper()] = mode


def hand_record(agent, status="completed", title=None):
    """An agent run as any local program can post it (no Origin): the stub's shape, runner "hand"."""
    findings = [] if title is None else [{"title": title, "text": "Hand-made.", "citations": []}]
    return {"agent_run_id": "AR-hand-%s-%d" % (agent, time.time_ns()), "agent": agent, "case_id": CASE,
            "status": status, "runner": "hand", "provider": "none", "model": "none", "system": "hand",
            "prompt": "hand", "answer": "", "input_tokens": None, "output_tokens": None, "cost": None,
            "cost_note": "No model was called.", "wall_started": "2026-11-17T10:00:00Z", "wall_seconds": 0.0,
            "tool_calls": [], "refused": [], "findings": findings}


def chain_attempts(port, origin):
    """The plan's new attempts (twenty starts at once, a start at an old clock, a start without a decision, a stop
    for another run or from a foreign origin) and the reviewer's own. Each prints what the server answered."""
    saved = (twin_state.RUNS, jobs.OUT, jobs.LOGS, jobs.COMMAND, jobs.TIME_LIMIT)
    shutil.rmtree(OUT_3F, ignore_errors=True)
    runs = OUT_3F / "runs"
    runs.mkdir(parents=True)
    twin_state.RUNS = runs
    jobs.OUT, jobs.LOGS = OUT_3F / "agents-out", OUT_3F / "logs"
    jobs.set_command(STUB_CMD)
    jobs.TIME_LIMIT = 660
    os.environ["TWIN_STUB_AS_OF"] = AT
    api._create_run("cbase", AT)
    api.write("intake", {"run": "cbase", "as_of": AT, "email":
                         "Sample: S-26-1159\nResult: detected\nReport: Synthetic positive"})
    seen = []
    count = [0]

    def fresh():
        count[0] += 1
        name = "c%02d" % count[0]
        shutil.copytree(runs / "cbase", runs / name)
        return name

    def call(method, url, body=None, hdrs=None):
        st, ans = request(port, method, url, body, hdrs)
        seen.append((method + " " + url, st, ans))
        return st, ans

    def short(ans):
        return json.dumps(ans, ensure_ascii=True)[:170]

    def confirm(run, at=AT):
        return call("POST", "/api/actions", {"run": run, "as_of": at, "request_id": "start-" + run,
                                             "action": "start-investigation", "target": CASE, **PERSON},
                    {"Origin": origin})

    def start_chain(run, at=AT, case=CASE, hdrs=None):
        return call("POST", "/api/agent-jobs", {"run": run, "as_of": at, "agent": jobs.CHAIN_AGENT,
                                                "case_id": case}, {"Origin": origin, **(hdrs or {})})

    def stop(run, hdrs=None):
        h = {"Origin": origin, **(hdrs or {})}
        return call("POST", "/api/agent-jobs/stop", {"run": run}, {k: v for k, v in h.items() if v is not None})

    def log(run, at=AT, hdrs=None):
        st, ans = call("GET", "/api/supervisor-log?run=%s&as_of=%s" % (run, at), None, hdrs)
        return ans["data"] if st == 200 else (st, ans)

    def events(rows):
        return [(r["event"], r["step"], r["state"]) for r in rows]

    def step_running(agent=None, limit=30):
        """The chain object once its step's process runs (of `agent`, if given), else None."""
        end = time.monotonic() + limit
        while time.monotonic() < end:
            job = jobs._CURRENT
            chain = job and job.get("chain")
            if chain is not None and chain.process is not None and (
                    agent is None or (chain.current or {}).get("agent") == agent):
                return chain
            time.sleep(0.05)
        return None

    def ledger_rows(run, query):
        con = api.sqlite3.connect(str(runs / run / "ledger.sqlite"))
        try:
            return con.execute(query).fetchall()
        finally:
            con.close()

    def simulate_cut(run, with_step=True):
        """What a server killed during a step leaves: chain_started and step_started, no chain in this server."""
        api.supervisor_log_write(run, CASE, "chain_started", jobs.CHAIN_BY)
        if with_step:
            api.supervisor_log_write(run, CASE, "step_started", jobs.CHAIN_BY, step="4.4a",
                                     agent="regulatory-notification", purpose="first_notice", state="running")

    def step_row(run, step_id, at=AT):
        st, ans = call("GET", "/api/procedure?run=%s&as_of=%s" % (run, at))
        case = ans["data"]["cases"][0]
        return next((r for r in case["steps"] if r["id"] == step_id), None), case

    try:
        # C1. Twenty starts of the chain at once on a confirmed run: exactly one chain, one process at a time.
        modes("sleep:1")
        run = fresh()
        confirm(run)
        barrier = threading.Barrier(20)
        answers = []

        def fire():
            barrier.wait()
            answers.append(start_chain(run))
        threads = [threading.Thread(target=fire) for _ in range(20)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        wait_idle(120)
        statuses = sorted(a[0] for a in answers)
        refusals = {a[1].get("error") for a in answers if a[0] == 409}
        rows = log(run)
        files = [p for p in jobs.LOGS.glob(run + "-*.log")]
        ok = (statuses.count(202) == 1 and statuses.count(409) == 19
              and [r["event"] for r in rows].count("chain_started") == 1
              and len(files) == [r["event"] for r in rows].count("step_started"))
        report("C1 twenty chain starts at once -> one 202, nineteen 409, one chain, one log file a step", ok,
               "answered %s; refusal %s; log %s; step log files %d" % (statuses, refusals, events(rows), len(files)))

        # C2. A start at an old clock and at a later clock than the run's: refused, nothing starts.
        modes("post")
        run = fresh()
        confirm(run)
        st_adv, _ = call("POST", "/api/advance", {"run": run, "as_of": LATER})
        old = start_chain(run, at=AT)
        future = start_chain(run, at=FUTURE)
        rows = log(run, LATER)
        report("C2 a start at an old clock (and a future one) -> 409, no log row",
               st_adv == 200 and old[0] == 409 and future[0] in (409,) and rows == [] and jobs._CURRENT is None,
               "advance %s; old clock %s %s; future clock %s %s; log %s"
               % (st_adv, old[0], short(old[1]), future[0], short(future[1]), rows))
        # The decision is hidden before its time: confirmed only after the advance, a start at the clock before.
        run = fresh()
        call("POST", "/api/advance", {"run": run, "as_of": LATER})
        confirm(run, LATER)
        early = start_chain(run, at=AT)
        report("C2b a decision recorded at a later clock does not start a chain at the earlier clock -> 409",
               early[0] == 409 and jobs._CURRENT is None, "%s %s" % (early[0], short(early[1])))

        # C3. A start without the decision: refused with the fixed sentence, no row, the slot free.
        run = fresh()
        no = start_chain(run)
        rows = log(run)
        report("C3 a start without the decision -> 409, no log row, nothing runs",
               no[0] == 409 and no[1].get("error") == jobs.CHAIN_NOT_CONFIRMED and rows == []
               and jobs._CURRENT is None, "%s %s; log %s" % (no[0], short(no[1]), rows))

        # C4. A start for a case that is not this run's, and for a run where another run's case was confirmed.
        run, other = fresh(), fresh()
        confirm(run)
        wrong_case = start_chain(run, case="CASE/S-26-1160")
        other_run = start_chain(other)
        report("C4 a start for a case not in the run -> 404; on a run where the case was confirmed elsewhere -> 409",
               wrong_case[0] == 404 and other_run[0] == 409 and jobs._CURRENT is None,
               "case %s %s; other run %s %s" % (wrong_case[0], short(wrong_case[1]), other_run[0], short(other_run[1])))

        # C5-C7. One chain running (every step waits forever); stops that must not touch it.
        modes("forever")
        run, other = fresh(), fresh()
        confirm(run)
        started = start_chain(run)
        chain = step_running()
        process = chain and chain.process

        def untouched():
            return (jobs._CURRENT is not None and jobs._CURRENT.get("chain") is chain and not chain.stopping
                    and process is not None and process.poll() is None)
        got = {"other run": stop(other), "missing run": stop("nope-run"), "odd run": stop("../" + run)}
        report("C5 a stop for another run -> 409/400, the chain runs on",
               started[0] == 202 and got["other run"][0] == 409 and got["missing run"][0] == 409
               and got["odd run"][0] == 400 and untouched(),
               "start %s; %s" % (started[0], {k: (v[0], v[1].get("error")) for k, v in got.items()}))
        port_s = str(port)
        variants = {"missing": None, "null": "null", "trailing slash": origin + "/", "upper scheme": origin.upper(),
                    "other port": "http://127.0.0.1:%d" % (port + 1), "https": "https://127.0.0.1:" + port_s,
                    "ipv6": "http://[::1]:" + port_s, "evil": "http://evil.example",
                    "localhost.": "http://localhost.:" + port_s}
        got = {k: stop(run, {"Origin": v})[0] for k, v in variants.items()}
        sites = {s: stop(run, {"Sec-Fetch-Site": s})[0] for s in ("cross-site", "same-site", "none")}
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        raw = json.dumps({"run": run}).encode()
        conn.putrequest("POST", "/api/agent-jobs/stop")
        for k, v in (("Content-Type", "application/json"), ("Content-Length", str(len(raw))),
                     ("Origin", origin), ("Origin", "http://evil.example")):
            conn.putheader(k, v)
        conn.endheaders(raw)
        dup = conn.getresponse()
        dup_status = dup.status
        dup.read()
        conn.close()
        report("C6 a stop from a foreign or missing Origin, a cross-site request, two Origins -> 403, the chain runs on",
               all(s == 403 for s in got.values()) and all(s == 403 for s in sites.values()) and dup_status == 403
               and untouched(), "origins %s; Sec-Fetch-Site %s; two Origins %s" % (got, sites, dup_status))
        bodies = {
            "not JSON": (b"run=" + run.encode(), "application/json", 400),
            "a list": (json.dumps([run]).encode(), "application/json", 400),
            "extra field": (json.dumps({"run": run, "pid": 4}).encode(), "application/json", 400),
            "run a number": (b'{"run": 5}', "application/json", 400),
            "empty object": (b"{}", "application/json", 400),
            "duplicate run": (b'{"run": "nope-run", "run": "%s"}' % run.encode(), "application/json", 400),
            "text/plain": (json.dumps({"run": run}).encode(), "text/plain", 415),
            "too large": (b'{"run": "' + b"a" * api.BODY_LIMIT + b'"}', "application/json", 413),
        }
        got = {}
        for k, (data, ctype, want) in bodies.items():
            got[k] = (call("POST", "/api/agent-jobs/stop", data, {"Origin": origin, "Content-Type": ctype})[0], want)
        query = call("POST", "/api/agent-jobs/stop?run=" + run, {"run": run}, {"Origin": origin})[0]
        report("C7 stop bodies that are not {\"run\"} -> 400/413/415, the chain runs on",
               all(s == w for s, w in got.values()) and query == 400 and untouched(),
               "%s; query string %s" % ({k: v[0] for k, v in got.items()}, query))
        real = stop(run)
        wait_idle(30)
        rows = log(run)
        report("C7b the page's own stop -> 200 ok, step_stopped, no step_failed, chain_ended stopped",
               real[0] == 200 and real[1].get("ok") is True and process.poll() is not None
               and [r["event"] for r in rows].count("step_stopped") == 1
               and "step_failed" not in [r["event"] for r in rows]
               and rows[-1]["event"] == "chain_ended" and rows[-1]["state"] == "stopped",
               "%s %s; log %s" % (real[0], short(real[1]), events(rows)))

        # C8. A stop on a run where a single agent job (not a chain) runs: refused, the job is not killed.
        modes("sleep:3")
        run = fresh()
        single = call("POST", "/api/agent-jobs", {"run": run, "as_of": AT, "agent": "lot-scoping", "case_id": CASE},
                      {"Origin": origin})
        time.sleep(0.5)
        st = stop(run)
        wait_idle(60)
        job = jobs.status(run)["job"]
        report("C8 a stop where a single agent job runs -> 409, the job ends recorded",
               single[0] == 202 and st[0] == 409 and job["ok"] is True and job["reason"] == jobs.RECORDED,
               "start %s; stop %s %s; job %s" % (single[0], st[0], short(st[1]), job["reason"]))

        # C9. A start of the other kind while one runs, both ways.
        modes("sleep:3")
        run = fresh()
        confirm(run)
        call("POST", "/api/agent-jobs", {"run": run, "as_of": AT, "agent": "lot-scoping", "case_id": CASE},
             {"Origin": origin})
        chain_while_single = start_chain(run)
        wait_idle(60)
        modes("forever")
        started = start_chain(run)
        step_running()
        single_while_chain = call("POST", "/api/agent-jobs", {"run": run, "as_of": AT, "agent": "lot-scoping",
                                                              "case_id": CASE}, {"Origin": origin})
        stop(run)
        wait_idle(30)
        report("C9 a chain while a single job runs, and a single job while a chain runs -> 409",
               chain_while_single[0] == 409 and started[0] == 202 and single_while_chain[0] == 409,
               "chain %s %s; single %s %s" % (chain_while_single[0], short(chain_while_single[1]),
                                              single_while_chain[0], short(single_while_chain[1])))

        # C10. Two stops at once on a step whose process has a child: both answered, the whole tree gone.
        pids = OUT_3F / "pids.txt"
        code = ("import subprocess,sys,time,json,os;"
                "g=subprocess.Popen([sys.executable,'-c','import time; time.sleep(120)']);"
                "open(%r,'a').write(json.dumps([os.getpid(),g.pid])+chr(10));time.sleep(120)" % str(pids))
        jobs.set_command([sys.executable, "-c", code])
        run = fresh()
        confirm(run)
        start_chain(run)
        step_running()
        deadline = time.monotonic() + 20
        while not (pids.exists() and pids.read_text().strip()) and time.monotonic() < deadline:
            time.sleep(0.1)
        both = []
        threads = [threading.Thread(target=lambda: both.append(stop(run))) for _ in range(2)]
        t0 = time.monotonic()
        [t.start() for t in threads]
        [t.join() for t in threads]
        spent = time.monotonic() - t0
        wait_idle(30)
        child, grand = json.loads(pids.read_text().strip().splitlines()[-1])
        time.sleep(0.5)
        rows = log(run)
        evs = [r["event"] for r in rows]
        report("C10 two stops at once -> answered within 15 s, child and grandchild gone, one step_stopped",
               all(s in (200, 409) for s, _ in both) and any(s == 200 for s, _ in both) and spent < 16
               and not pid_alive(child) and not pid_alive(grand) and evs.count("step_stopped") == 1
               and "step_failed" not in evs and evs.count("chain_ended") == 1,
               "stops %s in %.1fs; child alive %s, grandchild alive %s; log %s"
               % ([s for s, _ in both], spent, pid_alive(child), pid_alive(grand), events(rows)))
        for pid in (child, grand):
            subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True)
        jobs.set_command(STUB_CMD)

        # C11. The stop never waits for the work lock: a long read holds WORK, the stop answers at once.
        modes("forever")
        run = fresh()
        confirm(run)
        start_chain(run)
        step_running()
        held, release = threading.Event(), threading.Event()

        def hold():
            with api.WORK:
                held.set()
                release.wait(8)
        threading.Thread(target=hold, daemon=True).start()
        held.wait()
        t0 = time.monotonic()
        st = stop(run)
        spent = time.monotonic() - t0
        release.set()
        wait_idle(30)
        report("C11 a stop while a read holds the work lock answers without waiting for it",
               st[0] == 200 and spent < 4, "%s in %.2fs (the lock was held 8 s)" % (st[0], spent))

        # C12. Reads during a step and during a change of step stay fast (twenty reads, timing under load).
        modes("sleep:1")
        run = fresh()
        confirm(run)
        start_chain(run)
        times = []
        while jobs._CURRENT is not None and len(times) < 40:
            t0 = time.monotonic()
            call("GET", "/api/procedure?run=%s&as_of=%s" % (run, AT))
            call("GET", "/api/supervisor-log?run=%s&as_of=%s" % (run, AT))
            times.append(time.monotonic() - t0)
        wait_idle(60)
        report("C12 reads (procedure + supervisor-log) during a chain answer under 2 s each pair",
               times and max(times) < 2.0, "%d pairs, slowest %.2fs" % (len(times), max(times or [0])))

        # C13 (finding M1). During a step of regulatory-notification any local program posts a run of that agent
        # (no Origin). The step's own child leaves no record. Expected (safe): the hand-made run is not taken for
        # the run the Supervisor asked for, so the step does not rest on "log".
        modes("post", regulatory_notification="fail:4")
        run = fresh()
        confirm(run)
        start_chain(run)
        step_running("regulatory-notification")
        posted = call("POST", "/api/agent-runs", {"run": run, "as_of": AT,
                                                  "agent_run": hand_record("regulatory-notification")})
        wait_idle(60)
        row, case = step_row(run, "4.4a")
        rows = log(run)
        unsafe = row is not None and row["state"] == "done" and row.get("basis") == "log"
        report("C13 (M1) a run posted by hand inside a step's window is not taken for the step's run",
               not unsafe, "agent-runs %s; step 4.4a %s; log %s" % (posted[0], row and {k: row.get(k) for k in (
                   "state", "basis")}, events(rows)))

        # C14 (M1, after a server stop). A chain cut during 4.4a (as a killed server leaves the log); after the
        # restart the first request is POST agent-runs, which does not close the cut chain first.
        modes("post")
        run = fresh()
        confirm(run)
        simulate_cut(run)
        posted = call("POST", "/api/agent-runs", {"run": run, "as_of": AT,
                                                  "agent_run": hand_record("regulatory-notification")})
        row, case = step_row(run, "4.4a")                      # this read closes the chain, after the run
        rows = log(run)
        unsafe = row is not None and row["state"] == "done" and row.get("basis") == "log"
        report("C14 (M1) after a cut chain, a run posted before any read is not taken for the cut step's run",
               not unsafe, "agent-runs %s; step 4.4a %s; log %s" % (posted[0], row and {k: row.get(k) for k in (
                   "state", "basis")}, events(rows)))

        # C15. A cut chain and then POST inbox at a later clock: the clock moves before the chain is closed.
        run = fresh()
        confirm(run)
        simulate_cut(run)
        inbox = call("POST", "/api/inbox", {"run": run, "as_of": LATER,
                                            "email": "Sample: S-26-1160\nResult: not detected\nReport: x"})
        rows = log(run, LATER)
        closing_rows = [r for r in rows if r["event"] == "chain_ended"]
        report("C15 a chain cut at %s is closed at the clock it was cut at, also when POST inbox moves the clock" % AT,
               bool(closing_rows) and closing_rows[0]["at"] == AT,
               "inbox %s; chain_ended at %s; log %s" % (inbox[0], [r["at"] for r in closing_rows], events(rows)))

        # C16. The lazy closing does not change a read at an earlier clock (as-of rule), and a GET from another
        # site triggers no write.
        modes("post")
        run = fresh()
        confirm(run)
        start_chain(run)
        wait_idle(60)
        call("POST", "/api/advance", {"run": run, "as_of": LATER})
        simulate_cut(run, with_step=False)
        foreign = call("GET", "/api/supervisor-log?run=%s&as_of=%s" % (run, LATER), None,
                       {"Sec-Fetch-Site": "cross-site"})[0]
        closed_by_foreign = ledger_rows(run, "SELECT count(*) FROM supervisor_log WHERE state='interrupted'")[0][0]
        first = json.dumps(log(run, AT), sort_keys=True)
        second = json.dumps(log(run, AT), sort_keys=True)
        later = log(run, LATER)
        report("C16 the closing row is hidden at an earlier clock, two reads give the same bytes; a cross-site GET "
               "writes nothing", foreign == 403 and closed_by_foreign == 0 and first == second
               and "interrupted" not in first and later[-1]["state"] == "interrupted" and later[-1]["at"] == LATER,
               "cross-site %s, rows it closed %d; earlier reads equal %s; last row now %s"
               % (foreign, closed_by_foreign, first == second, events(later[-1:])))

        # C17. No route writes the Supervisor's log; the read is not a tool of the agents' door.
        st_post = call("POST", "/api/supervisor-log", {"run": run, "as_of": LATER}, {"Origin": origin})[0]
        mcp_text = (HERE.parents[3] / "backend" / "twin" / "twin_mcp.py").read_text(encoding="utf-8")
        report("C17 POST supervisor-log refused; the log is not in INPUTS, AGENT_READS nor the door's code",
               st_post == 405 and "supervisor-log" not in api.INPUTS and "supervisor-log" not in api.AGENT_READS
               and "supervisor-log" not in mcp_text and "supervisor_log" not in mcp_text,
               "POST %s" % st_post)

        # C18. Two server processes on one runs folder: a read in the second closes the live chain of the first.
        modes("forever")
        run = fresh()
        confirm(run)
        start_chain(run)
        step_running()
        probe = ("import sys; from pathlib import Path; sys.path.insert(0, %r); import twin_server as api;"
                 "import twin_state; twin_state.RUNS = Path(%r);"
                 "print(api.supervisor_log({'run': %r, 'as_of': %r})['data'][-1]['state'])"
                 % (str(Path(api.__file__).parent), str(runs), run, AT))
        other = subprocess.run([sys.executable, "-B", "-c", probe], capture_output=True, text=True, timeout=120)
        stop(run)
        wait_idle(30)
        rows = log(run)
        evs = [(r["event"], r["state"]) for r in rows]
        report("C18 a second server on the same runs folder does not close a chain that runs in the first",
               ("chain_ended", "interrupted") not in evs,
               "second process said %r; log %s" % (other.stdout.strip()[-40:], evs))

        # C19. The bounds by restarts and stops: twelve chains started and stopped, the thirteenth refused.
        modes("forever")
        run = fresh()
        confirm(run)
        cycle = []
        for _ in range(12):
            s = start_chain(run)[0]
            step_running(limit=20)
            t = stop(run)[0]
            wait_idle(30)
            cycle.append((s, t))
        thirteenth = start_chain(run)
        rows = log(run)
        evs = [r["event"] for r in rows]
        per_chain = []
        for e in evs:
            if e == "chain_started":
                per_chain.append(0)
            elif e == "step_started":
                per_chain[-1] += 1
        report("C19 twelve start+stop cycles, then the 13th start -> 409 with the fixed sentence; <= 6 steps a chain",
               all(c == (202, 200) for c in cycle) and thirteenth[0] == 409 and evs.count("chain_started") == 12
               and max(per_chain) <= 6 and len(rows) < api.SUPERVISOR_LOG_LIMIT,
               "cycles %s; 13th %s %s; rows %d" % (sorted(set(cycle)), thirteenth[0], short(thirteenth[1]), len(rows)))

        # C20. No answer of this section holds a stack trace, a file path or the child's output.
        leaks = [(u, s) for u, s, a in seen if any(m in json.dumps(a) for m in LEAK_MARKS)]
        report("C20 no answer holds a trace, a path or the child's output (%d answers)" % len(seen), not leaks,
               repr(leaks[:5]))
    finally:
        wait_idle(60)
        for name in MODE_VARS:
            os.environ.pop(name, None)
        os.environ["TWIN_STUB_AS_OF"] = AT
        twin_state.RUNS, jobs.OUT, jobs.LOGS, jobs.COMMAND, jobs.TIME_LIMIT = saved


if __name__ == "__main__":
    main()
