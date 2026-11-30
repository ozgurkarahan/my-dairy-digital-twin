"""The lead's check of the twin page: click a tanker, a truck, a farm and a customer, save what opens,
and measure playback smoothness. Converted from deck/_working/twin/parity/lead_check.py (15 November 2026)
to the new layout: locations from tests/twin/_support.py, the port from TWIN_TEST_PORT.

    python -B tests/twin/page/lead_check.py

Starts the twin server itself when none answers on the port, and stops it. Reads only.
Writes lead-*.png and lead-check.json under tests/_out/page/. The original printed what it saw and
left the judgement to the reader; each observation now also has a PASS or FAIL line, so that the
group can decide. Exit code 0 only when every check passes.
"""
import json
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _page  # noqa: E402

HERE = _page.OUT
BASE = _page.PAGE
OUT = {"console": [], "clicks": {}, "checks": []}


def check(name, ok, detail=None):
    OUT["checks"].append({"check": name, "pass": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + ("" if detail is None else " | " + json.dumps(detail, ensure_ascii=False)[:400]),
          flush=True)


VISIBLE_TEXT = """() => [...document.querySelectorAll('body *')].filter(e => {
  const s = getComputedStyle(e); if (s.display === 'none' || s.visibility === 'hidden' || +s.opacity === 0) return false;
  const r = e.getBoundingClientRect(); return r.width > 60 && r.height > 20 && e.children.length < 12 &&
    /card|tag|pop|tip|info|geotk|geolb/i.test((e.id || '') + ' ' + (e.className && e.className.baseVal === undefined ? e.className : ''));
}).map(e => (e.innerText || '').trim()).filter(t => t.length > 15)"""


def pt_of(page, expr):
    return page.evaluate("""(expr) => {const m = __GEO.map, r = m.getCanvas().getBoundingClientRect();
      const t = (0, eval)(expr); if (!t) return null; const q = m.project(t.p);
      return {id: t.id, x: r.left + q.x, y: r.top + q.y}}""", expr)


def click_and_shoot(page, name, expr):
    before = set(page.evaluate(VISIBLE_TEXT))
    pt = pt_of(page, expr)
    if not pt:
        OUT["clicks"][name] = {"error": "target not found"}
        check("click on a %s opens its card" % name, False, "target not found")
        return
    page.mouse.move(pt["x"] - 30, pt["y"] - 30)
    page.mouse.move(pt["x"], pt["y"], steps=4)
    page.mouse.click(pt["x"], pt["y"])
    page.wait_for_timeout(900)
    after = page.evaluate(VISIBLE_TEXT)
    new = [t for t in after if t not in before]
    OUT["clicks"][name] = {"target": pt["id"], "new_text": new[:6]}
    # the card that opened is the clicked thing's own: its code or name is in the new text
    words = pt["id"][2:] if name in ("tanker", "truck") else pt["id"] if name == "farm" else "Retailer distribution centre Horsens"
    check("click on a %s opens its card" % name, any(words in t for t in new), OUT["clicks"][name])
    x = max(0, min(1600 - 760, pt["x"] - 380))
    y = max(0, min(1000 - 520, pt["y"] - 260))
    page.screenshot(path=str(HERE / ("lead-%s.png" % name)), clip={"x": x, "y": y, "width": 760, "height": 520})
    page.keyboard.press("Escape")
    page.mouse.click(1590, 990)
    page.wait_for_timeout(300)


_page.server_for_this_script()
with sync_playwright() as p:
    b = p.chromium.launch(args=_page.CHROMIUM)
    page = b.new_page(viewport={"width": 1600, "height": 1000})
    page.on("pageerror", lambda e: OUT["console"].append("pageerror " + str(e)))
    page.on("console", lambda m: OUT["console"].append(m.text) if m.type == "error" else None)
    page.goto(_page.with_layout(BASE + "?as_of=2026-10-27T06:00&view=farms"))
    page.wait_for_function("window.TWIN && TWIN.ready && !TWIN.busy", timeout=120000)
    page.wait_for_function("window.__GEO && __GEO.on", timeout=40000)
    page.wait_for_timeout(3000)
    OUT["status"] = _page.more_text(page, "#twin-status")   # on the new layout the status sits in the menu More
    OUT["vehicles"] = page.evaluate("(TWIN.mapVehicles || []).map(v => v.id)")
    page.screenshot(path=str(HERE / "lead-farms-view.png"))
    check("the page reads the history (status line)", "Read-only" in OUT["status"], OUT["status"])
    check("tankers and trucks on the map at 27 Oct 06:00",
          any(v.startswith("tk") for v in OUT["vehicles"]) and any(not v.startswith("tk") for v in OUT["vehicles"]),
          OUT["vehicles"])

    click_and_shoot(page, "tanker", "(() => {const v = TWIN.mapVehicles.find(x => x.id.startsWith('tk')); return v && {id: v.id, p: v.p}})()")
    click_and_shoot(page, "truck", "(() => {const v = TWIN.mapVehicles.find(x => !x.id.startsWith('tk')); return v && {id: v.id, p: v.p}})()")
    click_and_shoot(page, "farm", "(() => {const f = GEO.places.filter(x => x.type === 'farm')[20]; return f && {id: f.id, p: [f.lon, f.lat]}})()")
    click_and_shoot(page, "customer", "(() => {const f = GEO.places.find(x => x.id === 'dc4'); return f && {id: f.id, p: [f.lon, f.lat]}})()")

    # smoothness: frames while playing at 1 h/s for 8 s, and how far the clock moved
    fps = page.evaluate("""async () => {const c0 = TWIN.clock; document.getElementById('simplay').click();
      let n = 0, mx = 0, last = performance.now(); const t0 = last;
      await new Promise(res => {(function f(now) {n++; mx = Math.max(mx, now - last); last = now;
        if (now - t0 < 8000) requestAnimationFrame(f); else res();})(last)});
      document.getElementById('simplay').click();
      return {fps: Math.round(n / 8), longest_ms: Math.round(mx), clock_minutes_advanced: Math.round(TWIN.clock - c0)}}""")
    OUT["playback"] = fps
    check("playing moves the clock (frames per second and the longest frame are in the detail)",
          fps["clock_minutes_advanced"] > 0 and fps["fps"] > 0, fps)
    page.wait_for_timeout(1500)
    page.screenshot(path=str(HERE / "lead-after-play.png"))
    check("no page error or console error", not OUT["console"], OUT["console"][:8])
    b.close()

(HERE / "lead-check.json").write_text(json.dumps(OUT, indent=1, ensure_ascii=False), encoding="utf-8")
print(json.dumps({k: v for k, v in OUT.items() if k != "checks"}, indent=1, ensure_ascii=False)[:5000])
n_ok = sum(c["pass"] for c in OUT["checks"])
print("%d/%d passed" % (n_ok, len(OUT["checks"])))
sys.exit(0 if OUT["checks"] and n_ok == len(OUT["checks"]) else 1)
