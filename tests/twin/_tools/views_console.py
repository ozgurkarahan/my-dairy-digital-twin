"""Every view of the twin page, on the history and on a run: does it come up, and is the console clean?

    python -B tests/twin/_tools/views_console.py --base http://127.0.0.1:8881 --run l1-a [--block host,host]

Six views (whole, farms, cheese, halls, cold, customers) on the history at 2 Nov 10:00 and on the run
at 3 Nov 15:00 (with the alarm panel, the notice panel and the assumptions panel once each), and the
helper page. Prints one line per page: state, ground, console errors and warnings other than the
browser's own. Exit code 1 when a page does not reach ready or has a console error.
"""
import argparse
from pathlib import Path
import sys

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import browser_gl  # noqa: E402

VIEWS = ["whole", "farms", "cheese", "halls", "cold", "customers"]

ap = argparse.ArgumentParser()
ap.add_argument("--base", required=True)
ap.add_argument("--run", required=True)
ap.add_argument("--block", default="")
a = ap.parse_args()
block = [h for h in a.block.split(",") if h]
pages = ["/twin.html?as_of=2026-11-02T10:00&view=%s" % v for v in VIEWS]
pages += ["/twin.html?run=%s&as_of=2026-11-03T15:00&view=%s%s" % (a.run, v, p) for v, p in zip(
    VIEWS, ["&panel=alarm", "", "&panel=assumptions", "&panel=notice", "&panel=words", "&panel=alarm"])]
pages += ["/twin-helper.html?run=%s" % a.run]
bad = 0
with sync_playwright() as p:
    b = p.chromium.launch(args=browser_gl.CHROMIUM)
    for path in pages:
        ctx = b.new_context(viewport={"width": 1600, "height": 1000})
        if block:
            ctx.route(lambda u: any(h in u.split("/")[2] for h in block), lambda route: route.abort())
        page = ctx.new_page()
        errors, others, far = [], [], set()
        page.on("console", lambda m: (errors if m.type == "error" else others).append(m.text)
                if m.type in ("error", "warning") else None)
        page.on("pageerror", lambda e: errors.append("PAGEERROR " + str(e)))
        page.on("request", lambda r: far.add(r.url.split("/")[2]) if not r.url.startswith((a.base, "blob:", "data:")) else None)
        page.goto(a.base + path, wait_until="domcontentloaded")
        helper = "helper" in path
        if not helper:
            page.wait_for_function("['ready','error'].includes(document.body.dataset.twinState)", timeout=120000)
        page.wait_for_timeout(3500)
        state = "loaded" if helper else page.evaluate("document.body.dataset.twinState")
        ground = "" if helper else page.evaluate("document.body.getAttribute('data-ground')")
        note = "" if helper else page.evaluate("(function(){var e=document.getElementById('geooff');return e&&e.className==='on'?e.textContent:''})()")
        # With a host blocked the browser itself reports each refused request; that is the block, not the page.
        mine = [e for e in errors if not (block and "net::ERR_FAILED" in e)]
        ok = state in ("ready", "loaded") and not mine
        bad += not ok
        print("%s %-78s %s %-5s errors %d warnings %d other hosts %s%s" % (
            "ok  " if ok else "BAD ", path, state, ground, len(mine), len(others), sorted(far) or "none",
            (" | " + note) if note else ""))
        for e in mine[:4] + others[:2]:
            print("       ", e[:180])
        ctx.close()
    b.close()
print("PASS every page ready, no console error" if not bad else "FAIL %d page(s)" % bad)
sys.exit(1 if bad else 0)
