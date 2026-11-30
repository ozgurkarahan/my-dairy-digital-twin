"""Time the twin page's load in headless Chromium, as a person opening it would see it.

    python -B tests/twin/_tools/page_timing.py --base http://127.0.0.1:8881 --run l1-a
    python -B tests/twin/_tools/page_timing.py --base ... --run l1-a --block unpkg.com
    python -B tests/twin/_tools/page_timing.py --base ... --run l1-a --block unpkg.com,tiles.openfreemap.org

Three addresses (the history at 2 Nov 10:00, whole chain; the same, halls; a run with alarm A, customers
view, alarm panel), --repeats loads each in a fresh browser context (nothing cached), medians printed.
"DOM" is DOMContentLoaded; "records" is the moment the page says data-twin-state=ready.
--block aborts every request to the named hosts (a machine without the internet).
--reads prints, for the last load of each address, every /api read: when the page asked, how long
the answer took to arrive, its size.
The run must exist with alarm A taken in: --make-run creates it (POST runs, POST intake).
Nothing is asserted; exit code 1 only when a load does not reach ready.
"""
import argparse
import json
from pathlib import Path
import statistics
import sys
import time
import urllib.request

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import browser_gl  # noqa: E402

CHROMIUM = browser_gl.CHROMIUM               # SwiftShader, or the GPU with TWIN_TEST_GPU=1 (#282)
EMAIL = "Sample: S-26-1159\nResult: detected\nReport: Synthetic lab report: Listeria monocytogenes detected."
RUN_AT = "2026-11-03T15:00"


def post(base, path, body):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "Origin": base})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.loads(r.read())["data"]


def load(browser, url, block, settle=1500):
    ctx = browser.new_context(viewport={"width": 1600, "height": 1000})
    page = ctx.new_page()
    errors, reqs, started = [], [], {}
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append("PAGEERROR " + str(e)))
    if block:
        ctx.route(lambda u: any(h in u.split("/")[2] for h in block), lambda route: route.abort())
    t0 = time.perf_counter()
    page.on("request", lambda r: started.setdefault(r, time.perf_counter() - t0))
    page.on("requestfinished", lambda r: reqs.append((r.url, started.get(r, 0), time.perf_counter() - t0, r)))
    page.goto(url, wait_until="domcontentloaded")
    dom = time.perf_counter() - t0
    page.wait_for_function("['ready','error'].includes(document.body.dataset.twinState)", timeout=120000)
    ready = time.perf_counter() - t0
    state = page.evaluate("document.body.dataset.twinState")
    page.wait_for_timeout(settle)
    ground = page.evaluate("document.body.getAttribute('data-ground')")
    veil = page.evaluate("(function(){var e=document.getElementById('geooff');return (window.__GEO?'why='+window.__GEO.why:'')"
                         "+' | note='+(e&&getComputedStyle(e).display!=='none'?e.textContent:'')})()")
    hosts, reads = {}, []
    for u, asked, done, r in reqs:
        hosts[u.split("/")[2]] = hosts.get(u.split("/")[2], 0) + 1
        if "/api/" in u:
            try:
                size = r.sizes()["responseBodySize"]
            except Exception:
                size = -1
            reads.append((u.split("/api/")[1].split("?")[0], asked, done - asked, size))
    ctx.close()
    return {"dom": dom, "ready": ready, "state": state, "ground": ground, "veil": veil,
            "hosts": hosts, "reads": reads, "errors": errors}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--run", required=True)
    ap.add_argument("--repeats", type=int, default=5)
    ap.add_argument("--block", default="")
    ap.add_argument("--make-run", action="store_true")
    ap.add_argument("--reads", action="store_true")
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    block = [h for h in a.block.split(",") if h]
    if a.make_run:
        print("run:", post(a.base, "/api/runs", {"run": a.run, "as_of": RUN_AT}))
        d = post(a.base, "/api/intake", {"run": a.run, "as_of": RUN_AT, "email": EMAIL})
        print("intake:", d.get("classification"), "cases", len(d.get("cases", [])), "holds", len(d.get("holds", [])))
    urls = [("history whole", "/twin.html?as_of=2026-11-02T10:00&view=whole"),
            ("history halls", "/twin.html?as_of=2026-11-02T10:00&view=halls"),
            ("run alarm A  ", "/twin.html?run=%s&as_of=%s&view=customers&panel=alarm" % (a.run, RUN_AT))]
    bad = 0
    with sync_playwright() as p:
        b = p.chromium.launch(args=CHROMIUM)
        print("%s  blocked: %s  repeats: %d" % (a.base, ",".join(block) or "nothing", a.repeats))
        print("%-14s %8s %9s   %s" % ("address", "DOM s", "records s", "each load (DOM/records)"))
        for label, path in urls:
            if a.only and a.only not in label:
                continue
            got = [load(b, a.base + path, block) for _ in range(a.repeats)]
            bad += sum(g["state"] != "ready" for g in got)
            print("%-14s %8.2f %9.2f   %s" % (label, statistics.median(g["dom"] for g in got),
                                              statistics.median(g["ready"] for g in got),
                                              " ".join("%.1f/%.1f%s" % (g["dom"], g["ready"], "" if g["ground"] == "map" else "[" + g["ground"] + "]") for g in got)))
            last = got[-1]
            print("   state %s, ground %s, map %r, console errors %d, requests by host %s" % (
                last["state"], last["ground"], last["veil"], sum(len(g["errors"]) for g in got),
                json.dumps(last["hosts"], sort_keys=True)))
            for e in sorted({e for g in got for e in g["errors"]})[:6]:
                print("   ERROR", e[:200])
            if a.reads:
                print("   %-14s %9s %10s %10s" % ("read", "asked s", "arrived ms", "bytes"))
                for name, asked, took, size in sorted(last["reads"], key=lambda r: r[1]):
                    print("   %-14s %9.2f %10.0f %10d" % (name, asked, took * 1000, size))
        b.close()
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
