"""Lane G1: the block "Laboratory e-mails" on the twin page, with a scripted browser.

Uses the twin server already running on 127.0.0.1:<TWIN_TEST_PORT> (it starts none) and a run whose
inbox already holds the six e-mails of g1_emails.json with the Quality Signal agent's recorded
proposals (default run name: g1-live; another name as the first argument). It then, as a person would:

  1. reads the block before any confirmation (positives shown at once, "not yet confirmed by a person",
     no case, no hold);
  2. confirms the first e-mail (slicer 3 blade, S-26-1159) through the dialog, and compares the case with
     a direct intake of the same result on a fresh run (alarm A: 20 affected, 4 uncertain);
  3. corrects one proposal on purpose (the negative of the grater drum is given to the infeed belt swab:
     a deliberate wrong correction, only to prove the path);
  4. tries to confirm the second e-mail, about the same sample, now no longer waiting: refused.

Screenshots and evidence go to tests/_out/g1/. Python Playwright. All data synthetic.
    python -B tests/twin/agents/g1_page_check.py [run]
Run by hand against a server already running on TWIN_TEST_PORT; it follows the address switch of tests/twin/page/_page.py
(TWIN_LAYOUT=b adds &layout=b). With no case open and e-mails waiting the page shows a strip of ONE tile (Laboratory e-mail
waiting: N) and ?panel=alarm opens the sheet "What was found", where the six e-mails are listed. The run is changed by
the check (it confirms and corrects): make a fresh run for each pass (tests/_out/t3b/prep_g1.py shows how one is made).
"""
import json
from pathlib import Path
import sys
import urllib.error
import urllib.parse
import urllib.request

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "page"))   # the helpers of the layout switch
import _page  # noqa: E402

OUT = _support.out("g1")
BASE = _support.BASE
RUN = sys.argv[1] if len(sys.argv) > 1 else "g1-live"
DIRECT = RUN + "-direct"
AT = "2026-11-03T15:00"
CHECKS = []


def check(name, ok, detail=None):
    CHECKS.append({"check": name, "pass": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + ("" if detail is None else " | " + json.dumps(detail)[:400]), flush=True)


def post(endpoint, body):
    req = urllib.request.Request(BASE + "/api/" + endpoint, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read())["data"]


def get(endpoint, run=RUN, **params):
    query = urllib.parse.urlencode({"run": run, "as_of": AT, **params})
    with urllib.request.urlopen(BASE + "/api/" + endpoint + "?" + query, timeout=300) as r:
        return json.loads(r.read())["data"]


def ready(page):
    page.wait_for_function("at => window.TWIN && TWIN.ready && !TWIN.busy && !TWIN.error && TWIN.as_of===at",
                           arg=AT, timeout=170000)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(800)


def decide(page, button, name, role, sample=None, verdict=None):
    _page.sheet(page, "found")                 # the e-mails are in the sheet "What was found"
    page.click(button)
    page.wait_for_selector("#g1-dialog[open]")
    if sample:
        page.select_option("#g1-sample", sample)
    if verdict:
        page.select_option("#g1-verdict", verdict)
    page.fill("#g1-person", name)
    page.select_option("#g1-role", role)       # review 5F (#122): a list of the roles AP-01 allows
    page.click("#g1-submit")


def mail_text(page, message_id):
    _page.sheet(page, "found")
    return page.locator('[data-g1-mail="%s"]' % message_id).inner_text()


def main():
    inbox = {m["message_id"]: m for m in get("inbox")}
    check("the run's inbox holds six e-mails, each with an agent's proposal and no decision",
          len(inbox) == 6 and all(m["proposal"] and not m["decision"] for m in inbox.values()),
          {k: v["state"] for k, v in inbox.items()})
    check("before any confirmation: no case, no hold, S-26-1159 still waiting",
          get("cases") == {"cases": [], "holds": []} and any(s["sample_id"] == "S-26-1159" for s in get("samples")))
    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": 1680, "height": 1050})
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.goto(_page.with_layout(BASE + "/twin.html?run=" + RUN + "&panel=alarm"))
            page.wait_for_function("() => window.TWIN && TWIN.ready && !TWIN.busy", timeout=170000)
            _page.jump(page, AT)
            ready(page)
            tile = page.locator("#ly-tile-mail")
            strip = page.evaluate("""() => ({tiles: [...document.querySelectorAll('#ly-strip button.ly-tile, #ly-strip [id^="ly-tile-"]')].map(e => e.id),
              sheet: document.getElementById('simdrawer').getAttribute('data-ly-sheet')})""")
            waiting = len([m for m in inbox.values() if not m["decision"]])
            check("no case, e-mails waiting: the strip has ONE tile, 'Laboratory e-mail waiting: N', N the e-mails no person has decided",
                  strip["tiles"] == ["ly-tile-mail"] and tile.count() == 1 and tile.is_visible()
                  and "Laboratory e-mail waiting: %d" % waiting in " ".join(tile.text_content().split()),
                  [strip, tile.text_content() if tile.count() else None, waiting])
            check("?panel=alarm with no case opens the sheet 'What was found', where the e-mails are listed",
                  strip["sheet"] == "found" and page.locator("#simdrawer #ly-s-found #g1-inbox").count() == 1, strip)
            block = page.locator("#g1-inbox")
            text = block.inner_text()
            check("the block Laboratory e-mails lists the six e-mails", "Laboratory e-mails" in text
                  and page.locator("#g1-inbox .g1-mail").count() == 6, page.locator("#g1-inbox .g1-mail").count())
            check("each proposal carries the mark ~ Proposed by an agent",
                  page.locator("#g1-inbox .tw-mark.agent").count() == 6 and text.count("~ Proposed by an agent") == 6)
            alerts = page.locator("#g1-inbox .g1-alert").all_inner_texts()
            check("safeguard (a): the five positives are shown at once with their time and 'not yet confirmed by a person'",
                  len(alerts) == 5 and all("not yet confirmed by a person" in a and "3 Nov 15:00" in a for a in alerts),
                  alerts[:1])
            check("the negative (MAIL-0004) is not an alert and shows its proposal",
                  "not detected" in mail_text(page, "MAIL-0004")
                  and page.locator('[data-g1-mail="MAIL-0004"] .g1-alert').count() == 0)
            check("the no-match e-mail says no match and has no Confirm button",
                  "No match" in mail_text(page, "MAIL-0006")
                  and page.locator('[data-g1-confirm="MAIL-0006"]').count() == 0
                  and page.locator('[data-g1-correct="MAIL-0006"]').count() == 1)
            check("no case is shown before the confirmation (no case block, no tile of a case)",
                  page.locator(".twin-case").count() == 0 and page.locator("#ly-tile-waits").count() == 0)
            page.screenshot(path=str(OUT / "1-before-confirmation.png"))

            # 2. Confirm the first e-mail as the agent proposed it.
            decide(page, '[data-g1-confirm="MAIL-0001"]', "Alex Example", "QA manager")
            page.wait_for_selector('[data-g1-mail="MAIL-0001"][data-g1-state="confirmed"]', timeout=170000)
            ready(page)
            cases = get("cases")["cases"]
            counts = cases[0]["scope"]["counts"] if cases else {}
            check("the confirmation opens the case with alarm A's scope: 20 affected, 4 uncertain",
                  len(cases) == 1 and cases[0]["case_id"] == "CASE/S-26-1159"
                  and (counts.get("affected"), counts.get("uncertain")) == (20, 4), counts)
            post("runs", {"run": DIRECT, "as_of": AT})
            direct = post("intake", {"run": DIRECT, "as_of": AT, "email":
                                     "Sample: S-26-1159\nResult: detected\nReport: Synthetic positive"})["cases"][0]
            check("the same scope as the direct intake gives (lot for lot), and the same held lots",
                  all(cases[0]["scope"][g] == direct["scope"][g] for g in ("affected", "uncertain", "suspect"))
                  and sorted(h["lot_id"] for h in cases[0]["holds"]) == sorted(h["lot_id"] for h in direct["holds"]),
                  {"confirm": cases[0]["scope"]["counts"], "direct": direct["scope"]["counts"],
                   "holds": len(cases[0]["holds"])})
            one = mail_text(page, "MAIL-0001")
            check("the page shows who confirmed and when, the proposal still beside it, and the case",
                  "Confirmed by Alex Example (QA manager), 3 Nov 15:00" in one and "! Decided by a person" in one
                  and "~ Proposed by an agent" in one and page.locator(".twin-case").count() == 1
                  and page.locator('[data-g1-mail="MAIL-0001"] .g1-alert').count() == 0, one[:200])
            results = get("results", sample="S-26-1159")
            check("exactly one lab result for S-26-1159, recorded at the confirmation",
                  len(results) == 1 and results[0]["t_recorded"] == AT, [r.get("source_record_id") for r in results])
            page.screenshot(path=str(OUT / "2-after-confirm.png"))

            # 3. Correct one proposal on purpose (none was wrong): the path, not the truth.
            decide(page, '[data-g1-correct="MAIL-0004"]', "Sam Sample", "QA manager",
                   sample="S-26-1169", verdict="not_detected")
            page.wait_for_selector('[data-g1-mail="MAIL-0004"][data-g1-state="corrected"]', timeout=170000)
            ready(page)
            four = next(m for m in get("inbox") if m["message_id"] == "MAIL-0004")
            d = four["decision"]
            check("the correction is a record with who and when, and the agent's proposal stays",
                  four["state"] == "corrected" and four["proposal"]["sample_id"] == "S-26-1168"
                  and (d["sample_id"], d["verdict"], d["name"], d["role"], d["decided_at"], d["outcome"]) ==
                  ("S-26-1169", "not_detected", "Sam Sample", "QA manager", AT, "corrected"), d)
            waiting = {s["sample_id"] for s in get("samples")}
            check("the corrected sample got the result; the agent's sample is still waiting",
                  "S-26-1169" not in waiting and "S-26-1168" in waiting)
            text4 = mail_text(page, "MAIL-0004")
            check("the page shows the correction beside the proposal",
                  "Corrected by Sam Sample (QA manager), 3 Nov 15:00" in text4 and "S-26-1168" in text4
                  and "S-26-1169" in text4 and "~ Proposed by an agent" in text4, text4[:200])

            # 4. The second e-mail is about the same sample, which is no longer waiting: refused.
            decide(page, '[data-g1-confirm="MAIL-0002"]', "Alex Example", "QA manager")
            page.wait_for_function("() => document.getElementById('g1-error').textContent.length > 0", timeout=60000)
            message = page.locator("#g1-error").inner_text()
            check("a confirmation for a sample no longer waiting is refused, and said so in the dialog",
                  "not waiting" in message, message)
            page.click("#g1-cancel")
            two = next(m for m in get("inbox") if m["message_id"] == "MAIL-0002")
            check("that e-mail stays proposed and still alerts", two["state"] == "proposed"
                  and two["unconfirmed_positive"] is not None and len(get("results", sample="S-26-1159")) == 1)
            page.screenshot(path=str(OUT / "3-after-correct-and-refusal.png"), full_page=False)
            check("no error on the page or in its console",
                  not [e for e in errors if "409" not in e], errors[:5])
        finally:
            browser.close()
    (OUT / "page-check.json").write_text(json.dumps(CHECKS, indent=1), encoding="utf-8")
    failed = [c["check"] for c in CHECKS if not c["pass"]]
    print("RESULT g1-page %d/%d" % (len(CHECKS) - len(failed), len(CHECKS)), flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
