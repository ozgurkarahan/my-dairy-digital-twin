"""Are the answers of every read the twin page makes still the same bytes?

    python -B tests/twin/_tools/reads_identical.py record  --base http://127.0.0.1:8882 --run l1-a --out tests/_out/l1/reads
    python -B tests/twin/_tools/reads_identical.py compare --base http://127.0.0.1:8881 --out tests/_out/l1/reads

record: opens the page in headless Chromium on the history at three clock times and on the run (alarm A
taken in at 3 Nov 15:00) at two, notes every GET /api/... address the page asks, then asks each address
once more itself and keeps the answer's bytes (status, body) under --out.
compare: asks the same addresses of another server (or the same one after a change) and prints
PASS with the count, or the first difference (address, position, both sides) and exits 1.
The second run clock advances the run (through POST advance before the page opens): record before compare.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import urllib.error
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import browser_gl  # noqa: E402

HISTORY = ["2026-10-27T08:15", "2026-11-02T10:00", "2026-11-06T17:45"]
RUN = ["2026-11-03T15:00", "2026-11-03T18:00"]


def fetch(base, path):
    try:
        with urllib.request.urlopen(base + path, timeout=300) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def record(a):
    from playwright.sync_api import sync_playwright
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    pages = [("/twin.html?as_of=%s&view=whole" % t) for t in HISTORY] + \
            [("/twin.html?run=%s&as_of=%s&view=customers&panel=alarm" % (a.run, t)) for t in RUN]
    asked = []
    with sync_playwright() as p:
        b = p.chromium.launch(args=browser_gl.CHROMIUM)
        for path in pages:
            ctx = b.new_context(viewport={"width": 1600, "height": 1000})
            page = ctx.new_page()
            mine = []
            page.on("request", lambda r: mine.append(r.url[len(a.base):])
                    if r.method == "GET" and r.url.startswith(a.base + "/api/") else None)
            if "run=" in path:   # the page no longer advances a run from the address: advance it first
                at = path.split("as_of=")[1].split("&")[0]
                req = urllib.request.Request(a.base + "/api/advance", method="POST", headers={"Content-Type": "application/json"},
                                             data=json.dumps({"run": a.run, "as_of": at}).encode())
                urllib.request.urlopen(req, timeout=600).read()
            page.goto(a.base + path, wait_until="domcontentloaded")
            page.wait_for_function("['ready','error'].includes(document.body.dataset.twinState)", timeout=180000)
            state = page.evaluate("document.body.dataset.twinState")
            page.wait_for_timeout(2500)
            print("%-75s %s, %d reads" % (path, state, len(mine)))
            asked.append({"page": path, "state": state, "reads": mine})
            ctx.close()
        b.close()
    urls = []
    for entry in asked:
        for u in entry["reads"]:
            if u not in urls:
                urls.append(u)
    kept = []
    for i, u in enumerate(urls):
        status, body = fetch(a.base, u)
        (out / ("%03d.bin" % i)).write_bytes(body)
        kept.append({"url": u, "status": status, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()})
    (out / "reads.json").write_text(json.dumps({"base": a.base, "pages": asked, "reads": kept}, indent=1), encoding="utf-8")
    print("recorded %d different reads (%d asked by the page in all), %d bytes" % (
        len(kept), sum(len(e["reads"]) for e in asked), sum(k["bytes"] for k in kept)))
    return 0


def compare(a):
    out = Path(a.out)
    kept = json.loads((out / "reads.json").read_text(encoding="utf-8"))["reads"]
    for round_ in range(a.rounds):
        for i, k in enumerate(kept):
            status, body = fetch(a.base, k["url"])
            was = (out / ("%03d.bin" % i)).read_bytes()
            if status != k["status"] or body != was:
                at = next((n for n, (x, y) in enumerate(zip(body, was)) if x != y), min(len(body), len(was)))
                print("DIFFERENT %s\n  status %s (was %s), %d bytes (was %d), first difference at byte %d" % (
                    k["url"], status, k["status"], len(body), len(was), at))
                print("  now: %r\n  was: %r" % (body[max(0, at - 60):at + 60], was[max(0, at - 60):at + 60]))
                return 1
    print("PASS %d reads byte-identical (%d bytes), asked %d time(s) each of %s" % (
        len(kept), sum(k["bytes"] for k in kept), a.rounds, a.base))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["record", "compare"])
    ap.add_argument("--base", required=True)
    ap.add_argument("--run", default="")
    ap.add_argument("--out", required=True)
    ap.add_argument("--rounds", type=int, default=1)
    a = ap.parse_args()
    return record(a) if a.what == "record" else compare(a)


if __name__ == "__main__":
    sys.exit(main())
