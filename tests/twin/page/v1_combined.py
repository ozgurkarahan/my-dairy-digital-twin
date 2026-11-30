"""The combined twin page (the six screen lanes together), looked at as a person would: lane V1, 16 November 2026.

    $env:TWIN_TEST_PORT='8811'; python -B tests\\twin\\page\\v1_combined.py

Not a lane check and not in a group: the six lane checks (s1_check.py to s6_check.py) prove the figures.
This script proves two things about the page with all six parts on it and saves the pictures to look at:
1. no page error and no console error in the six views at two clock times of the history, and in the six
   views on a fresh run with alarm A taken in (sample S-26-1159 at 2026-11-03T15:00);
2. the parts of different lanes are on the page at the same moment (each named below with its lane).

Uses the twin server on TWIN_TEST_PORT (starts one when none answers, and stops it). Creates one run, v1-a-<time>.
Writes v1-combined.json and the pictures under tests/_out/v1/. Exit code 0 only when every check passes.
"""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _page  # noqa: E402

OUT_DIR = _page._support.OUT_ROOT / "v1"
OUT_DIR.mkdir(parents=True, exist_ok=True)
VIEWS = ("whole", "farms", "cheese", "halls", "cold", "customers")
CLOCKS = ("2026-11-02T10:00", "2026-11-02T16:00")     # first shift in full swing; second shift, 120 pallets in the cold store
# (the cold store is empty in the records from about 08:00, when the last morning truck is loaded, to the 14:00 put-away)
ALARM_AT, SAMPLE = "2026-11-03T15:00", "S-26-1159"
OUT = {"checks": [], "console": {}, "pictures": []}


def check(name, ok, detail=None):
    OUT["checks"].append({"name": name, "pass": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + (" | " + json.dumps(detail, ensure_ascii=False, default=str)[:600] if detail is not None else ""),
          flush=True)


def open_page(browser, query, at, wait=2500, need_map=True, size=(1600, 1000)):
    """A new page at ?query, records read at `at`; the map up when asked (the page gives the map up after 5 s: load again)."""
    page = browser.new_page(viewport={"width": size[0], "height": size[1]})
    seen = []
    page.on("pageerror", lambda e: seen.append("pageerror " + str(e)))
    page.on("console", lambda m: seen.append(m.type + " " + m.text) if m.type in ("error", "warning") else None)
    for attempt in range(3):
        page.goto(_page.with_layout(_page.PAGE + "?" + query))
        page.wait_for_function("t => window.TWIN && TWIN.ready && !TWIN.busy && TWIN.as_of === t", arg=at, timeout=180000)
        if not need_map:
            break
        try:
            page.wait_for_function("window.__GEO && __GEO.on", timeout=30000)
            break
        except Exception:
            seen.append("note: map not up on load %d (%s)" % (attempt + 1, page.evaluate("window.__GEO && __GEO.why")))
    page.wait_for_timeout(wait)
    return page, seen


def errors(seen):
    """Page errors and console errors. The map's own give-up line and warnings are kept apart: they are not page faults."""
    return [s for s in seen if (s.startswith("pageerror") or s.startswith("error "))
            and "Map ground off" not in s and "Failed to load resource" not in s]


def shot(page, name):
    page.screenshot(path=str(OUT_DIR / name))
    OUT["pictures"].append(name)


PARTS = """() => {const q = s => document.querySelector(s), n = s => document.querySelectorAll(s).length,
  vis = e => !!e && getComputedStyle(e).display !== 'none' && getComputedStyle(e).visibility !== 'hidden';
  return {caption: q('#ct').textContent,
    badges: [...document.querySelectorAll('.csbadge')].filter(e => e.style.display === 'block').map(e => e.getAttribute('data-cs')),
    cells: n('#simcells .simcell[data-f]'), cold: window.TWIN && TWIN.cold, vats: [1,2,3,4,5,6,7,8].map(i => (q('[data-k="vt' + i + '"]') || {}).textContent || null),
    calc: n('.s1calc'), words: vis(q('#simwordb')), notice: vis(q('#ly-b-notices')), s6: document.body.classList.contains('s6on'),
    marks: n('#simtl .csmk'), drawer: q('#simdrawer') && q('#simdrawer').classList.contains('on')}}"""


PLACED = """() => [...document.querySelectorAll('.geolb')].filter(e => [...e.querySelectorAll('.geoal.on')].some(a => /packs/.test(a.textContent))
  && getComputedStyle(e).display !== 'none' && getComputedStyle(e).visibility !== 'hidden' && !e.classList.contains('geooff')
  && +getComputedStyle(e).opacity > 0).map(e => e.innerText.split('\\n').slice(0, 2).join(' / '))"""


def main():
    _page.server_for_this_script()
    with sync_playwright() as p:
        browser = p.chromium.launch(args=_page.CHROMIUM)

        # ---- 1. the history: six views at two clock times
        for at in CLOCKS:
            for view in VIEWS:
                page, seen = open_page(browser, "as_of=%s&view=%s" % (at, view), at, need_map=view in ("whole", "farms", "customers"))
                OUT["console"]["%s %s" % (at, view)] = seen
                parts = page.evaluate(PARTS)
                check("history %s, view %s: no page error, no console error" % (at, view), not errors(seen), errors(seen)[:4] or None)
                if at == CLOCKS[0]:
                    if view == "halls":
                        shot(page, "1-halls-normal-production.png")
                        check("halls, 2 Nov 10:00: cleaning badges (s5) and the pasteuriser badge (s1) are both shown, packs so far marked calculated (s1), "
                              "the caption is a sentence of the moment (s3)",
                              {"SL-1", "SL-2", "SL-3", "SL-4", "GR-5", "PAST"} <= set(parts["badges"]) and parts["calc"] > 0
                              and "lines are packing" in parts["caption"], parts)
                    elif view == "cheese":
                        shot(page, "2-cheese-normal-production.png")
                        check("cheese, 2 Nov 10:00: eight vat labels written from the records (s1)",
                              len([v for v in parts["vats"] if v and v != "not read"]) == 8, parts["vats"])
                    else:
                        shot(page, "look-%s-%s.png" % (view, at[5:10] + "-" + at[11:13]))
                elif view == "cold":
                    shot(page, "3-cold-pallet-cells.png")
                    check("cold, 2 Nov 16:00: one filled cell per pallet of /api/cold-pallets (s2)",
                          parts["cold"] and parts["cells"] == parts["cold"]["count"] > 0, [parts["cells"], parts["cold"]])
                else:
                    shot(page, "look-%s-%s.png" % (view, at[5:10] + "-" + at[11:13]))
                page.close()

        # ---- 2. the named moments of the history
        at = "2026-11-02T06:30"
        page, seen = open_page(browser, "as_of=%s&view=whole" % at, at)
        cap = page.evaluate("document.getElementById('ct').textContent")
        shot(page, "4-caption-busy-morning.png")
        check("caption on a busy morning (2 Nov 06:30): lines, trucks and tankers in one sentence (s3)",
              "lines are packing" in cap and "truck" in cap and "tanker" in cap and not errors(seen), [cap, errors(seen)[:3]])
        page.close()

        at = "2026-11-02T10:00"
        page, seen = open_page(browser, "as_of=%s&view=customers&lot=L263053A" % at, at, 4000)
        page.wait_for_function("TWIN.s4.key && TWIN.s4.key.endsWith('|" + at + "')", timeout=60000)
        page.wait_for_timeout(1200)
        d = page.evaluate("""() => ({lot: (document.querySelector('#simrec .simlotid') || {}).innerText, sum: (document.querySelector('#s4sum') || {}).innerText,
          rows: [...document.querySelectorAll('#simlc .simlr[data-s4]')].map(r => [r.dataset.s4, r.querySelector('.v').textContent]),
          trace: document.getElementById('simtrb') && document.getElementById('simtrb').getAttribute('aria-pressed'),
          lit: document.querySelectorAll('.geolb.twfarm.twlit').length, dels: [...document.querySelectorAll('#simdel .simdr')].map(e => e.getAttribute('data-s3-delivery'))})""")
        page.evaluate("s => {const d = document.getElementById('simdrawer'), e = document.querySelector(s); d.scrollTop += e.getBoundingClientRect().top - d.getBoundingClientRect().top - 60}", "#simbc")
        page.wait_for_timeout(400)
        shot(page, "5-lot-drawer-partly-delivered.png")
        delivered = [r for r in d["rows"] if r[0].startswith("del:") and r[1] not in ("", "0")]
        road = [r for r in d["rows"] if r[0] == "road" and r[1] not in ("", "0")]
        check("?lot=L263053A (s3) opens the drawer (s4) on a lot partly delivered: delivered rows and packs still on our trucks, the parts add up, "
              "the deliveries rows are s3's (one per delivery, by its id), the farm trace off until asked",
              d["lot"] == "Lot L263053A" and delivered and road and "The parts add up" in (d["sum"] or "") and d["trace"] == "false"
              and d["lit"] == 0 and len(d["dels"]) == 4 and all(x and x.startswith("DEL-") for x in d["dels"]) and not errors(seen), [d, errors(seen)[:3]])
        page.close()

        at = "2026-11-01T06:00"
        page, seen = open_page(browser, "as_of=%s&view=halls&sheet=SL-3&full=1" % at, at, need_map=False)
        st = page.evaluate("__CS.state()")
        shot(page, "6-cleaning-sheet-slicer-3-31-oct.png")
        sheet = st.get("sheet") or ""
        check("?sheet=SL-3&full=1 at 1 Nov 06:00: the paper sheet of slicer 3 for 31 October, cut short (s5)",
              st["sel"] == "SL-3" and st["full"] and "Slicer 3: cleaning sheets" in sheet and "cut short" in sheet and not errors(seen),
              [st.get("sel"), st.get("full"), st.get("idx"), errors(seen)[:3]])
        page.close()

        # ---- 3. a fresh run with alarm A taken in: six views, the customers, the notice
        run, intake = _page.fresh_run("v1-a", ALARM_AT, SAMPLE)
        OUT["run"] = run
        check("lab e-mail of %s taken in on a fresh run: an alarm with a case" % SAMPLE,
              intake and intake["classification"] == "alarm" and intake["cases"], intake and intake.get("classification"))
        notice = _page.get("/api/notice?run=%s&as_of=%s&lots=%s" % (run, ALARM_AT, ",".join(
            sum((_page.get("/api/scope?run=%s&as_of=%s&trigger=%s" % (run, ALARM_AT, SAMPLE))["data"][k] for k in ("affected", "uncertain", "suspect")), []))))["data"]
        for view in VIEWS:
            page, seen = open_page(browser, "run=%s&as_of=%s&view=%s" % (run, ALARM_AT, view), ALARM_AT, 4000, need_map=view in ("whole", "farms", "customers"))
            OUT["console"]["run %s" % view] = seen
            parts = page.evaluate(PARTS)
            check("run with alarm A, view %s: no page error, no console error; the strip's Notices button is shown (s6)" % view,
                  not errors(seen) and parts["s6"] and parts["notice"], [errors(seen)[:4], parts["s6"], parts["notice"]])
            if view == "customers":
                marked = page.evaluate("[...document.querySelectorAll('.geolb .geoal.on')].filter(e => /packs/.test(e.textContent)).map(e => e.textContent.slice(0, 60))")
                # an observation, not a check: nine customers in a small country, the map places only the cards that do not collide
                # (4 of 9 at 1600 x 1000, on lane s6's own branch too)
                OUT["customer_cards_placed_after_alarm_1600x1000"] = {"marked": len(marked), "cards_placed": page.evaluate(PLACED)}
                shot(page, "7b-alarm-A-customers-1600.png")
                check("customers view after alarm A: a red line on every customer of /api/notice (s6); the caption tells the alarm (s3)",
                      len(marked) == len(notice["customers"]) > 0 and "S-26-1159" in parts["caption"],
                      {"marked": len(marked), "notice_customers": len(notice["customers"]), "caption": parts["caption"]})
            elif view == "cold":
                shot(page, "look-run-cold.png")
                held = page.evaluate("document.querySelectorAll('#simcells .simcell[data-held]').length")
                check("cold view after alarm A: held pallet cells (s2) = held pallets of /api/cold-pallets; a stop of nothing is drawn (no person has decided)",
                      parts["cold"] and held == parts["cold"]["held"] > 0, [held, parts["cold"]])
            else:
                shot(page, "look-run-%s.png" % view)
            page.close()
        # the same view on a large screen (3200 x 2000): there every marked customer's card has room
        page, seen = open_page(browser, "run=%s&as_of=%s&view=customers" % (run, ALARM_AT), ALARM_AT, 4000, size=(3200, 2000))
        placed = page.evaluate(PLACED)
        shot(page, "7-alarm-A-customers-marked.png")
        check("customers view after alarm A on a large screen (3200 x 2000): the card of every customer of /api/notice is placed, with its red line",
              len(placed) == len(notice["customers"]) and not errors(seen), {"cards_placed": placed, "notice_customers": len(notice["customers"])})
        page.close()
        page, seen = open_page(browser, "run=%s&as_of=%s&view=customers&panel=notice" % (run, ALARM_AT), ALARM_AT, 4000)
        n = page.evaluate("""() => ({tab: document.querySelector('#simpN') && getComputedStyle(document.querySelector('#simpN')).display !== 'none',
          text: document.querySelector('#simpN').innerText.slice(0, 400), cards: document.querySelectorAll('#simpN [data-s6c], #simpN .ncard').length})""")
        shot(page, "8-alarm-A-notice-tab.png")
        check("?panel=notice after alarm A: the notice tab is open with the calculated draft (s6)",
              n["tab"] and "No notice is sent by this screen" in page.evaluate("document.querySelector('#simpN').innerText") and not errors(seen),
              [n, errors(seen)[:3]])
        page.close()
        browser.close()

    (OUT_DIR / "v1-combined.json").write_text(json.dumps(OUT, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    ok = sum(c["pass"] for c in OUT["checks"])
    print("%d/%d passed" % (ok, len(OUT["checks"])))
    return 0 if ok == len(OUT["checks"]) else 1


if __name__ == "__main__":
    sys.exit(main())
