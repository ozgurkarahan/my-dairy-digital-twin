"""The benchmark's own twin server: its port, its runs folder, its copy of the published history.

One server per runs folder (#113): every run of the benchmark gets an empty TWIN_RUNS of its own under BENCH_OUT.
The published history (data/twin/twin.sqlite, not in git) is copied once into BENCH_OUT/_data/twin and checked
against the SHA-256 of data/twin/MANIFEST.md, so a worktree without the database can be measured too.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.parse
import urllib.request

from benchmarks import core

SERVER = core.ROOT / "backend" / "twin" / "twin_server.py"
PORTS = range(8840, 8851)              # the benchmark's block (orchestrator, 21 Nov 2026)
FILES = ("twin.sqlite", "twin-plant-state.sqlite")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def manifest():
    text = (core.ROOT / "data" / "twin" / "MANIFEST.md").read_text(encoding="utf-8")
    return {name: re.search(r"`%s` \| `([0-9a-f]{64})`" % re.escape(name), text).group(1) for name in FILES}


def history_sources():
    yield core.ROOT / "data" / "twin"
    if os.environ.get("BENCH_HISTORY"):
        yield Path(os.environ["BENCH_HISTORY"])
    lines = core.git("worktree", "list", "--porcelain").splitlines()
    for line in lines:
        if line.startswith("worktree "):
            yield Path(line[len("worktree "):]) / "data" / "twin"
            break                                   # the first entry is the main checkout


def history_data():
    """A TWIN_DATA folder holding the published history named by MANIFEST.md; its SHA-256 is checked."""
    want = manifest()
    cache = core.raw_root() / "_data"
    target = cache / "twin"
    if all((target / n).exists() for n in FILES) and all(sha256(target / n) == want[n] for n in FILES):
        return cache, want
    for src in history_sources():
        if all((src / n).exists() for n in FILES) and all(sha256(src / n) == want[n] for n in FILES):
            target.mkdir(parents=True, exist_ok=True)
            for n in FILES:
                shutil.copyfile(src / n, target / n)
            return cache, want
    raise SystemExit("No copy of the published history matches data/twin/MANIFEST.md. Set BENCH_HISTORY to a "
                     "data/twin folder that holds twin.sqlite and twin-plant-state.sqlite.")


def listening(port):
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def wait_closed(port, wait=20.0):
    end = time.time() + wait
    while listening(port):
        if time.time() > end:
            return False
        time.sleep(0.2)
    return True


class Server:
    def __init__(self, port, runs, data, log, plain_map=True):
        if port not in PORTS:
            raise SystemExit("Port %d is outside the benchmark's block 8840-8850." % port)
        self.port, self.runs, self.data, self.log = port, Path(runs), Path(data), Path(log)
        self.base = "http://127.0.0.1:%d" % port
        self.plain_map = plain_map
        self.process = None

    def start(self):
        """Start the server; return the seconds until it answers a light read."""
        if listening(self.port):
            raise SystemExit("Port %d is already in use." % self.port)
        self.runs.mkdir(parents=True, exist_ok=True)
        # The plain local map style (#97): a map ground without the internet, the same on every run; or the online
        # tiles, the page as a person gets it (--map online, a series of its own).
        env = dict(os.environ, TWIN_RUNS=str(self.runs), TWIN_DATA=str(self.data), TWIN_PLAIN_MAP="1" if self.plain_map else "0")
        t = time.perf_counter()
        self.process = subprocess.Popen([sys.executable, "-B", str(SERVER), "--port", str(self.port)], cwd=str(core.ROOT),
                                        env=env, stdout=self.log.open("a", encoding="utf-8"), stderr=subprocess.STDOUT)
        while True:
            if self.process.poll() is not None:
                self.stop()
                raise SystemExit("The twin server stopped at start (see %s)" % self.log)
            if listening(self.port):
                try:
                    get(self.base, "dictionary", as_of="2026-11-03T15:00")
                    return time.perf_counter() - t
                except OSError:
                    pass
            if time.perf_counter() - t > 120:
                self.stop()
                raise SystemExit("The twin server did not answer within 120 s (see %s)" % self.log)
            time.sleep(0.05)

    def stop(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(30)
            except subprocess.TimeoutExpired:
                self.process.kill()
        wait_closed(self.port)
        self.process = None


def get(base, endpoint, **query):
    url = base + "/api/" + endpoint + ("?" + urllib.parse.urlencode(query) if query else "")
    with urllib.request.urlopen(url, timeout=600) as r:
        return json.loads(r.read())["data"]


def get_raw(base, path):
    """GET of a path as the page asked it; returns the seconds and the bytes."""
    t = time.perf_counter()
    with urllib.request.urlopen(base + path, timeout=600) as r:
        body = r.read()
    return time.perf_counter() - t, len(body)


def post(base, endpoint, body):
    req = urllib.request.Request(base + "/api/" + endpoint, data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json", "Origin": base})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.loads(r.read())["data"]


def timed_post(base, endpoint, body):
    t = time.perf_counter()
    data = post(base, endpoint, body)
    return time.perf_counter() - t, data
