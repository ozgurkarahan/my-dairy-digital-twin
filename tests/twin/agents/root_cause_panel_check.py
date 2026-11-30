"""The block "What the agents say" for a recorded Root-Cause run, in a scripted browser: its line in the sheet "What was found",
its full text (today's markup of the run) in the reader opened by "Read". It follows the address switch of
tests/twin/page/_page.py (TWIN_LAYOUT=b adds &layout=b).

    python -B tests/twin/agents/root_cause_panel_check.py --base http://127.0.0.1:8875 --run g2-A4 [--out tests/_out/g2]

Needs a twin server already running on --base and a run that holds a recorded Root-Cause run
(the Supervisor wrote it). It starts no server, calls no model and writes nothing but a screenshot
and its checks, under --out. Python Playwright with Chromium.
"""
import argparse
import json
from pathlib import Path
import re
import sys
import urllib.parse
import urllib.request

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "page"))   # tests/twin/page: the helpers of the layout switch
import _page  # noqa: E402

AT = "2026-11-03T15:00"
CHECKS = []


def check(name, ok, detail=None):
    CHECKS.append({"check": name, "pass": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + ("" if detail is None else " | " + json.dumps(detail)[:400]), flush=True)


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--base", required=True)
    p.add_argument("--run", required=True)
    p.add_argument("--out", default="tests/_out/g2")
    a = p.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(a.base + "/api/agent-runs?" + urllib.parse.urlencode({"run": a.run, "as_of": AT}),
                                timeout=120) as r:
        recorded = [x for x in json.loads(r.read())["data"] if x["agent"] == "root-cause" and x["status"] == "completed"]
    if not recorded:
        raise SystemExit("Run %s holds no completed Root-Cause run at %s." % (a.run, AT))
    stored = recorded[-1]
    titles = [f["title"] for f in stored["findings"]]
    dropped = sum("dropped" in (x.get("reason") or "") for x in stored["refused"])
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": 1680, "height": 1050})
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.goto(_page.with_layout("%s/twin.html?run=%s&as_of=%s&panel=alarm" % (a.base, a.run, AT)))
            page.wait_for_function("at => window.TWIN && TWIN.ready && !TWIN.busy && !TWIN.error && TWIN.as_of===at",
                                   arg=AT, timeout=300000)
            page.wait_for_load_state("networkidle")
            page.wait_for_timeout(1000)
            _page.sheet(page, "found")
            line = page.locator('#ly-s-found .tw-agents .ly-agent[data-agent="root-cause"]')
            check("the Root-Cause agent has its line in the block 'What the agents say' (sheet 'What was found'): mark, name, time, findings, readings",
                  line.count() == 1 and "What the agents say" in page.locator("#ly-s-found .tw-agents").first.inner_text()
                  and line.locator(".tw-mark.agent").count() == 1 and "Root-Cause" in line.inner_text()
                  and "recorded 3 Nov 15:00 · %d finding" % len(titles) in line.inner_text()
                  and "%d reading" % len(stored["tool_calls"]) in line.inner_text(), line.inner_text() if line.count() else None)
            line.locator(".ly-agent-read").click()
            page.wait_for_function("() => { const r = document.getElementById('ly-reader'); return !!r && !r.hidden && r.getBoundingClientRect().width > 2 }", timeout=10000)
            page.wait_for_timeout(600)
            mine = page.locator("#ly-reader .tw-agent-run")
            check("the full text of the run is in the reader, the Root-Cause agent's run",
                  mine.count() == 1 and "Root-Cause agent" in mine.first.inner_text(), mine.count())
            block = mine.first
            text = block.inner_text()
            check("it carries the mark '~ Proposed by an agent' and the plain name",
                  block.locator(".tw-mark.agent").count() == 1
                  and block.locator(".tw-mark.agent").inner_text() == "~ Proposed by an agent"
                  and "Root-Cause agent" in text)
            check("the run line: time, model, readings, tokens",
                  all(s in text for s in ["Recorded at 3 Nov 15:00", stored["model"],
                                          "%d record readings" % len(stored["tool_calls"]),
                                          "tokens in %s, out %s" % (stored["input_tokens"], stored["output_tokens"])]))
            shown = block.locator(".tw-agent-finding > p:first-child").all_inner_texts()
            check("the hypotheses are shown in rank order, then what was checked", shown == titles,
                  {"shown": shown, "stored": titles})
            ranks = [t.split(" (")[0] for t in titles if "cause" in t.split(":")[0]]
            check("ranks count up from 1", [r.split()[-1] for r in ranks] == [str(n) for n in range(1, len(ranks) + 1)], ranks)
            first = block.locator(".tw-agent-finding").first
            lines = first.locator(":scope > p").all_inner_texts()
            if ranks:
                check("a hypothesis shows its three labelled lines on lines of their own",
                      [any(x.startswith(label) for x in lines)
                       for label in ("Would confirm: ", "Would refute: ", "Recommended action: ")] == [True] * 3, lines[1:])
            check("no 'Lots' line and no 'person must sign' sentence: it proposes no change to the lot list",
                  "Lots:" not in text and "must sign" not in text)
            for d in block.locator("details").all():
                d.evaluate("d => d.open = true")
            evidence = first.locator(".tw-agent-evidence").all_inner_texts()
            stored_first = stored["findings"][0]["evidence"]
            check("each hypothesis lists the records it rests on, with the reading that returned them",
                  len(evidence) == len(stored_first) and all(
                      e.startswith("twin_") and "(" in e and e.endswith(s["record"])
                      for e, s in zip(evidence, stored_first)), evidence[:2])
            # Task 1A (docs/plan-incident-supervisor.md, "The check line under each agent run") replaced today's sentence
            # "The check of this run dropped N statement(s) ..." by the Supervisor's check at the top of the reader: a head
            # and a list with one line per thing the record holds, each with the record's own reason.
            reasons = [re.sub(r"\s+", " ", x["reason"]).strip().rstrip(".") for x in stored["refused"] if "dropped" in (x.get("reason") or "")]
            checked = re.sub(r"\s+", " ", " ".join(page.locator("#ly-reader .ly-slot-check ul.sv-check-list > li").all_inner_texts()))
            check("statements the check dropped are listed in the reader's check with the record's own reason (%d), and today's old sentence is gone" % dropped,
                  "The check of this run dropped" not in text and
                  ((all(r in checked for r in reasons)) if dropped else ("dropped" not in text)), reasons[:3])
            over = page.evaluate("""() => [].slice.call(document.querySelectorAll('#ly-reader-body, #ly-reader-body *'))
                .filter(e => e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflowX !== 'visible'
                  || e.getBoundingClientRect().right > document.getElementById('ly-reader').getBoundingClientRect().right + 1)
                .map(e => e.className || e.tagName)""")
            check("nothing overflows the reader", not over, over[:5])
            # Two pictures: the page as a person sees it with the reader open, and the reader in a tall window, to read the whole run in one picture.
            page.screenshot(path=str(out / ("root-cause-page-%s.png" % a.run)))
            page.set_viewport_size({"width": 1680, "height": 3400})
            page.wait_for_timeout(1500)
            page.locator("#ly-reader").screenshot(path=str(out / ("root-cause-panel-%s.png" % a.run)))
            check("no page error or console error", not errors, errors[:5])
        finally:
            browser.close()
    (out / ("root-cause-panel-%s.json" % a.run)).write_text(json.dumps(CHECKS, indent=2) + "\n", encoding="utf-8")
    failed = [c["check"] for c in CHECKS if not c["pass"]]
    print("ROOT-CAUSE PANEL CHECKS:", len(CHECKS) - len(failed), "passed,", len(failed), "failed")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
