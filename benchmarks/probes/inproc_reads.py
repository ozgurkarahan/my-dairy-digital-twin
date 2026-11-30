"""The page's reads in process: the time inside the server's answer() and the JSON encoding, without HTTP.

    python -B benchmarks/probes/inproc_reads.py --runs DIR --data DIR --reads reads.json --warm 2 --n 15 --out out.json

Run in its own process after the benchmark's server has stopped (one user of a runs folder at a time, #113):
the twin's locations are read once, when twin_paths is first imported, so TWIN_RUNS and TWIN_DATA are set
before that import. Every sample is kept (not only the fastest).
"""
import argparse
import json
import os
from pathlib import Path
import sys
import time
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[2]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--reads", required=True)
    ap.add_argument("--warm", type=int, default=2)
    ap.add_argument("--n", type=int, default=15)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.environ["TWIN_RUNS"] = a.runs
    os.environ["TWIN_DATA"] = a.data
    sys.path.insert(0, str(ROOT / "backend" / "twin"))
    import twin_server as server

    out = {}
    for path in json.loads(Path(a.reads).read_text(encoding="utf-8")):
        parts = urlsplit(path)
        name = parts.path.removeprefix("/api/")
        params = {k: v[0] for k, v in parse_qs(parts.query).items()}
        answer_ms, encode_ms = [], []
        for i in range(a.warm + a.n):
            t = time.perf_counter()
            try:
                payload = server.answer(name, params)
            except Exception as exc:          # noqa: BLE001  (a read that only works over HTTP is reported, not fatal)
                out[path] = {"error": "%s: %s" % (type(exc).__name__, exc), "answer_ms": [], "encode_ms": []}
                break
            took = time.perf_counter() - t
            t = time.perf_counter()
            json.dumps(payload, sort_keys=True, ensure_ascii=True, allow_nan=False)
            enc = time.perf_counter() - t
            if i >= a.warm:
                answer_ms.append(took * 1000)
                encode_ms.append(enc * 1000)
        else:
            out[path] = {"answer_ms": answer_ms, "encode_ms": encode_ms}
    Path(a.out).write_text(json.dumps(out, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
