"""Per read, in process: time inside answer(), connections opened and the time to open them, JSON encoding, size.

    python -B tests/twin/_tools/read_cost.py --reads tests/_out/l1/reads/reads.json [--profile plant]

Takes the addresses recorded by reads_identical.py (the page of 2 Nov 10:00 on the history, and of
3 Nov 15:00 on the run). Each read is asked three times; the fastest is printed.
Set TWIN_RUNS to the runs folder the recorded run lives in.
"""
import argparse
import cProfile
import json
from pathlib import Path
import pstats
import sqlite3
import sys
import time
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import _support  # noqa: E402,F401
import twin_server as server  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--reads", required=True)
ap.add_argument("--profile", default="")
a = ap.parse_args()
pages = json.loads(Path(a.reads).read_text(encoding="utf-8"))["pages"]

opened = {"n": 0, "s": 0.0}
real_connect = sqlite3.connect


def connect(*args, **kwargs):
    t = time.perf_counter()
    try:
        return real_connect(*args, **kwargs)
    finally:
        opened["n"] += 1
        opened["s"] += time.perf_counter() - t


sqlite3.connect = connect

for entry in (pages[1], pages[3]):
    print("\n%s" % entry["page"])
    print("%-14s %9s %6s %9s %9s %10s" % ("read", "answer ms", "conns", "open ms", "encode ms", "bytes"))
    total = [0.0, 0.0, 0]
    for url in entry["reads"]:
        parts = urlsplit(url)
        name = parts.path.removeprefix("/api/")
        params = {k: v[0] for k, v in parse_qs(parts.query).items()}
        best = None
        for _ in range(3):
            opened.update(n=0, s=0.0)
            t = time.perf_counter()
            payload = server.answer(name, params)
            took = time.perf_counter() - t
            t = time.perf_counter()
            body = (json.dumps(payload, sort_keys=True, ensure_ascii=True, allow_nan=False) + "\n").encode()
            enc = time.perf_counter() - t
            if best is None or took + enc < best[0] + best[3]:
                best = (took, opened["n"], opened["s"], enc, len(body))
        total[0] += best[0]
        total[1] += best[3]
        total[2] += best[4]
        print("%-14s %9.0f %6d %9.1f %9.0f %10d" % (name, best[0] * 1000, best[1], best[2] * 1000, best[3] * 1000, best[4]))
        if a.profile == name:
            prof = cProfile.Profile()
            prof.runcall(server.answer, name, params)
            pstats.Stats(prof).sort_stats("cumulative").print_stats(18)
    print("%-14s %9.0f %6s %9s %9.0f %10d" % ("ALL", total[0] * 1000, "", "", total[1] * 1000, total[2]))
