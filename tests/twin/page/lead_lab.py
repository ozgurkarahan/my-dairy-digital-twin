"""The lead's check of the laboratory on the twin page. Converted from
deck/_working/twin/parity/lead_lab.py (15 November 2026) to the new layout: locations from
tests/twin/_support.py, the port from TWIN_TEST_PORT.

    python -B tests/twin/page/lead_lab.py

Starts the twin server itself when none answers on the port, and stops it. Reads only.
Writes lead-lab.png and lead-lab.json under tests/_out/page/. The original printed what it saw;
each observation now also has a PASS or FAIL line. Exit code 0 only when every check passes.
"""
import json
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _page  # noqa: E402

HERE = _page.OUT
BASE = _page.BASE
AS_OF = "2026-10-27T16:20"
OUT = {"console": [], "checks": []}


def check(name, ok, detail=None):
    OUT["checks"].append({"check": name, "pass": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + ("" if detail is None else " | " + json.dumps(detail, ensure_ascii=False)[:400]),
          flush=True)


_page.server_for_this_script()
api = _page.get("/api/lab?db=twin&as_of=" + AS_OF)["data"]
OUT["api_keys"] = {k: (len(v) if isinstance(v, list) else v) for k, v in api.items()}
check("/api/lab answers with the laboratory's place", api["lab"] and api["lab"]["town"] == "Vejen" and api["samples"], OUT["api_keys"])

with sync_playwright() as p:
    b = p.chromium.launch(args=_page.CHROMIUM)
    page = b.new_page(viewport={"width": 1600, "height": 1000})
    page.on("pageerror", lambda e: OUT["console"].append("pageerror " + str(e)))
    page.on("console", lambda m: OUT["console"].append(m.text) if m.type == "error" else None)
    page.goto(_page.with_layout(BASE + "/twin.html?as_of=" + AS_OF + "&view=farms"))
    page.wait_for_function("window.TWIN && TWIN.ready && !TWIN.busy", timeout=120000)
    page.wait_for_function("window.__GEO && __GEO.on", timeout=40000)
    page.wait_for_timeout(3500)
    OUT["lab_places"] = page.evaluate("GEO.places.filter(x => /lab/i.test((x.type||'') + (x.id||'') + (x.name||''))).map(x => ({id: x.id, type: x.type, name: x.name, town: x.town}))")
    OUT["vehicles"] = page.evaluate("(TWIN.mapVehicles || []).map(v => v.id)")
    OUT["key"] = page.evaluate("document.getElementById('geokey').innerText")
    OUT["lab_texts"] = page.evaluate("[...document.querySelectorAll('.geolb')].map(e => e.innerText.trim()).filter(t => /lab|sample|courier/i.test(t))")
    check("colour key has Laboratory and Sample courier", "Laboratory" in OUT["key"] and "Sample courier" in OUT["key"], OUT["key"])
    check("the laboratory's label is on the map", "Contract laboratory, Vejen" in OUT["lab_texts"], OUT["lab_texts"])
    # the dairy is one line on the new layout: its card opens with the line's small "i" button (the card is the one that carries the line)
    page.keyboard.press("Escape")
    page.click(".geolb.geodairy .ly-di")
    page.wait_for_timeout(900)
    OUT["dairy_card"] = page.evaluate("""() => {const c = document.querySelector('.micard[data-mi="dairy"]'); const e = document.querySelector('.geolb .mirep');
      return {card: c && c.style.visibility === 'visible' ? c.innerText : null, line: e ? e.innerText : null}}""")
    dc = OUT["dairy_card"]
    check("the dairy's card carries a lab report line", "Lab report" in (dc["card"] or ""), dc)
    page.keyboard.press("Escape")
    # The laboratory is a map-information object, not one of GEO.places (the original looked only there and
    # found nothing to click on the finished page): take its point on the screen from the map information.
    pt = page.evaluate("""() => {const f = GEO.places.find(x => /lab/i.test((x.type||'') + (x.id||'')));
      const m = __GEO.map, r = m.getCanvas().getBoundingClientRect();
      if (f) {const q = m.project([f.lon, f.lat]); return {x: r.left + q.x, y: r.top + q.y}}
      const x = window.__MI && __MI.px('lab'); return x ? {x: x[0], y: x[1]} : null}""")
    check("the laboratory has a point to click", bool(pt), pt)
    if pt:
        page.mouse.move(pt["x"] - 30, pt["y"] - 30)
        page.mouse.move(pt["x"], pt["y"], steps=4)
        page.mouse.click(pt["x"], pt["y"])
        page.wait_for_timeout(1000)
        OUT["after_click"] = page.evaluate("[...document.querySelectorAll('body *')].filter(e => e.children.length < 14 && /laborator/i.test(e.innerText || '') && e.getBoundingClientRect().width > 150 && getComputedStyle(e).visibility !== 'hidden').map(e => e.innerText.trim()).sort((a, b) => b.length - a.length).slice(0, 1)")
        check("a click on the laboratory opens its card", any("In analysis now" in t for t in OUT["after_click"]), OUT["after_click"])
    page.screenshot(path=str(HERE / "lead-lab.png"))
    check("no page error or console error", not OUT["console"], OUT["console"][:8])
    b.close()

(HERE / "lead-lab.json").write_text(json.dumps(OUT, indent=1, ensure_ascii=False), encoding="utf-8")
print(json.dumps({k: v for k, v in OUT.items() if k != "checks"}, indent=1, ensure_ascii=False)[:4500])
n_ok = sum(c["pass"] for c in OUT["checks"])
print("%d/%d passed" % (n_ok, len(OUT["checks"])))
sys.exit(0 if OUT["checks"] and n_ok == len(OUT["checks"]) else 1)
