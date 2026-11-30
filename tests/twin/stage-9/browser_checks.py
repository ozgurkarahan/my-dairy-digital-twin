"""Stage 9 browser check: alarm panel, a person confirms the line stop, the plant reacts.

Needs the twin server already listening on 127.0.0.1:<_support.PORT> (group browser9 starts it). Uses the installed
Python Playwright; installs nothing. All records are synthetic.
"""

# --- stage 2b runner helpers (injected at load time) ---
import sqlite3 as _sq2b, shutil as _sh2b
from pathlib import Path as _P2b
def _state2b(path):
    p = _P2b(path)
    return p.with_name(p.stem + "-plant-state.sqlite")
def _cws(path, *args, **kwargs):
    """A raw connection that, like before stage 2b, also sees the plant's queue and clock (now in their own file)."""
    conn = _sq2b.connect(path, *args, **kwargs)
    if not kwargs.get("uri") and isinstance(path, (str, _P2b)) and str(path).endswith(".sqlite") \
            and _state2b(path).is_file():
        conn.execute("ATTACH DATABASE ? AS plant", (str(_state2b(path)),))
    return conn
def _copy_with_state(src, dst, *args, **kwargs):
    """Copy an engine file together with its plant state, as a run copy does."""
    out = _sh2b.copyfile(src, dst, *args, **kwargs)
    if str(src).endswith(".sqlite") and _state2b(src).is_file():
        _sh2b.copyfile(_state2b(src), _state2b(dst))
    return out
def _all_tables2b(conn):
    names = [r[0] for r in conn.execute("SELECT name FROM main.sqlite_master WHERE type='table' ORDER BY name")]
    if any(r[1] == "plant" for r in conn.execute("PRAGMA database_list")):
        names += [r[0] for r in conn.execute("SELECT name FROM plant.sqlite_master WHERE type='table' ORDER BY name")]
    return [(n,) for n in names]
def _checks_findings_2b(q, line):
    """query_records._checks_findings without the two constraints that encoded the old fixed dates: findings
    taken before 2026-10-11 and on both halls. Every other condition is kept."""
    import json as _js
    f = q.lims_findings(None, "2026-07-27", "2026-10-24", "2026-11-03T15:00")
    ok = len(f) >= 3
    for x in f:
        rc = [c for c in x["cleans_after"] if (c["clean"] or {}).get("value") == "re_clean"]
        fu = x["follow_up_swabs_after"]
        ok = ok and x["zone"] == 3 and x["l_monocytogenes"] == "not_detected" and x["listeria_spp"] == "detected" \
            and len(rc) >= 1 and rc[0]["t_start"] > x["t_first_report"] and x["report_id"] in ((rc[0]["clean"] or {}).get("detail") or {}).get("reason", "") \
            and len(fu) >= 1 and fu[0]["t_taken"] > rc[0]["t_end"] and fu[0]["latest_result"] and fu[0]["latest_result"]["value"] == "not_detected" \
            and fu[0]["latest_result"]["detail"]["listeria_spp"] == "not_detected"
        ok = ok and x["version"] == 2 and x["stage"] == "confirmed" and x["species"] == "Listeria innocua" and x["t_recorded"] > x["t_first_report"]
        early = q.lims_findings(x["equipment"], x["t_taken"][:10], x["t_taken"][:10], q._add_min(x["t_first_report"], -1))
        mid = q.lims_findings(x["equipment"], x["t_taken"][:10], x["t_taken"][:10], x["t_first_report"])
        ok = ok and early == [] and len(mid) == 1 and mid[0]["stage"] == "presumptive" and mid[0]["species"] is None
    line("8  lims.findings (stage 2b, seeded): %d routine drain findings, each re-cleaned and re-swabbed negative" % len(f),
         ok, _js.dumps([(x["sample_id"], x["equipment"], x["site"], x["t_taken"]) for x in f]))
# --- end of injected helpers ---
import json
from pathlib import Path
import sys
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "page"))   # tests/twin/page
import _page  # noqa: E402   # with_layout and the helpers that work on both layouts

STAGE = _support.out("browser9")   # screenshots and evidence
BASE = _support.BASE
AT = "2026-11-03T15:00"
NEXT = "2026-11-04T06:00"
RUN, OTHER = sys.argv[1] if len(sys.argv) > 1 else "stage9-browser", "stage9-no-stop"
EMAIL = "Sample: S-26-1159\nResult: detected\nReport: Synthetic lab report: Listeria monocytogenes detected on slicer 3 blade."
CHECKS = []


def check(name, ok, detail=None):
    CHECKS.append({"check": name, "pass": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + ("" if detail is None else " | " + json.dumps(detail)))


def post(page, endpoint, body):
    response = page.request.post(BASE + "/api/" + endpoint, data=body, timeout=180000)
    data = response.json()
    response.dispose()
    if not response.ok:
        raise AssertionError(endpoint + ": " + json.dumps(data))
    return data["data"]


def ready(page, at):
    page.wait_for_function(
        "at => window.TWIN && TWIN.ready && !TWIN.busy && !TWIN.error && TWIN.as_of===at",
        arg=at, timeout=300000)
    page.wait_for_load_state("networkidle")


def jump(page, at):
    _page.jump(page, at)   # opens the clock's box when the date field is not shown
    ready(page, at)


LINE_FACTS = """([line, stop]) => {
  // The page's helpers are private; repeat its minute clock (epoch 25 Oct 2026 UTC).
  const minute = t => (Date.parse(t + 'Z') - Date.UTC(2026, 9, 25)) / 60000;
  const s = minute(stop), now = TWIN.clock, lots = SIM.lots.filter(l => l.line === line);
  return {
    clock_minute: now, lots_drawn_on_line: lots.length,
    started_after_stop: lots.filter(l => l.start > s).map(l => l.id),
    running_now: lots.filter(l => l.start <= now && l.end > now).map(l => l.id),
    ended_after_stop: lots.filter(l => l.start <= s && l.end > s).map(l => [l.id, l.end === null || l.end > 1e12 ? 'open' : l.end - s]),
  };
}"""


KIND_LINES = """() => [...document.querySelectorAll('#simdrawer #ly-kinds .ly-kind')].map(k => ({
  kind: k.getAttribute('data-kind'), text: (k.textContent || '').replace(/\\s+/g, ' '),
  approve: k.querySelectorAll('.ly-kind-approve').length,
  ticks: [...k.querySelectorAll('input.ly-tick')].map(t => t.getAttribute('data-target'))}))"""


def shipped(page, run, at, stop, morning):
    """Same records the page reads: the run's plant snapshot and case holds."""
    def get(name):
        r = page.request.get(BASE + "/api/" + name + "?run=" + run + "&as_of=" + at)
        data = r.json()["data"]
        r.dispose()
        return data
    plant, cases = get("plant"), get("cases")
    held = {h["lot_id"] for h in cases["holds"]}
    scope = cases["cases"][0]["scope"]
    nonclear = set(scope["affected"] + scope["uncertain"] + scope["suspect"])
    after = [d for d in plant["deliveries"] if d.get("t_depart") and d["t_depart"] > stop]
    return {
        "held_lots": len(held),
        "nonclear_shipped_after_alarm": sorted({d["lot_id"] for d in after if d["lot_id"] in nonclear}),
        "held_shipped_after_hold": [[d["lot_id"], d["truck_id"], d["t_depart"]] for d in after if d["lot_id"] in held],
        "morning_departures": sum(1 for e in plant["shipments"]
                                  if e["event_type"] == "departed" and e["t_event"] == morning),
        "lots_shipped_after_hold": len({d["lot_id"] for d in after}),
    }


def main():
    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": 1680, "height": 1180})
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.goto(_page.with_layout(BASE + "/twin.html"))
            created = post(page, "runs", {"run": RUN, "as_of": AT})
            check("fresh run created at 3 Nov 15:00", created["created"], created)
            intake = post(page, "intake", {"run": RUN, "as_of": AT, "email": EMAIL})
            check("intake call: S-26-1159 detected is an alarm with a case",
                  intake["classification"] == "alarm" and len(intake["cases"]) == 1,
                  {"classification": intake["classification"], "holds": len(intake["holds"])})

            page.goto(_page.with_layout(BASE + "/twin.html?run=" + RUN + "&as_of=" + AT + "&ground=drawn&panel=alarm"))
            ready(page, AT)
            legend = page.locator("#ly-marks .tw-mark").all_inner_texts()
            check("legend shows four distinct marks", legend == [
                "= Calculated by rule", "? Proposed by rule", "~ Proposed by an agent", "! Decided by a person"], legend)
            panel = page.locator("body").text_content()
            state = page.evaluate("""() => ({case: TWIN.cases.map(c => c.case_id), counts: TWIN.scope.counts,
                holds: TWIN.cases[0].holds.map(h => [h.lot_id, h.confirmation]),
                proposals: TWIN.proposals.map(p => [p.action, p.target]), decisions: TWIN.decisions.length})""")
            check("alarm panel shows the case", "Case CASE/S-26-1159" in panel, state["case"])
            # New layout: the rule's list and its mark are in the sheet "How far" (the sentence is "= Calculated by rule The rule's list: ... Not a signed recall decision.")
            far = " ".join(_page.sheet(page, "far").text_content().split())
            check("calculated scope shown with the rule mark",
                  "= Calculated by rule" in far and "Not a signed recall decision." in far and state["counts"]["affected"] > 0,
                  state["counts"])
            _page.sheet(page, "waits")
            check("own-stock hold shown awaiting confirmation by a person",
                  state["holds"] and all(c == "awaiting confirmation by a person" for _, c in state["holds"])
                  and "awaiting confirmation by a person" in panel, len(state["holds"]))
            actions = {a for a, _ in state["proposals"]}
            check("proposals listed (stop line, confirm hold, follow-up swab), none decided",
                  ["stop", "LN-3"] in state["proposals"] and {"confirm-hold", "swab"} <= actions
                  and state["decisions"] == 0, sorted(actions))
            # New layout: the proposals are one line per kind in the sheet "Waits for you" (panel=alarm opens it).
            lines = page.locator("#simdrawer #ly-kinds .ly-kind")
            for toggle in page.locator("#simdrawer #ly-kinds .ly-kind-toggle").all():   # open every list
                toggle.click()
            page.wait_for_timeout(300)
            rows = page.evaluate("() => TWIN.proposals.map(p => ({action: p.action, target: p.target, reason: p.reason || ''}))")
            kinds = {}
            for r in rows:
                kinds.setdefault(r["action"], []).append(r)
            shown = page.evaluate(KIND_LINES)

            def line_ok(k):
                rs = kinds.get(k["kind"], [])
                # the reason of EVERY kind, as the read proposals give it, is in the kind's line (never compared with the page itself)
                reasons = bool(rs) and all(r["reason"] and r["reason"] in k["text"] for r in rs)
                # several targets: the list holds every one, ticked; one target: no list
                if len(rs) > 1:
                    lists = sorted(k["ticks"]) == sorted(r["target"] for r in rs)
                else:
                    lists = len(rs) == 1 and not k["ticks"]
                return lists and reasons and "? Proposed by rule" in k["text"] and "3 Nov 15:00" in k["text"] and k["approve"] == 1
            check("one line per kind of proposal, marked proposed by rule, dated 3 Nov 15:00, its list with every target and its reason, one Approve",
                  lines.count() == len(kinds) == len(shown) and {k["kind"] for k in shown} == set(kinds)
                  and all(line_ok(k) for k in shown)
                  and page.locator("#simdrawer .ly-kind-approve").count() == len(kinds),
                  {"read": {a: len(v) for a, v in kinds.items()},
                   "lines": [(k["kind"], len(k["ticks"]), k["approve"], line_ok(k)) for k in shown]})
            page.screenshot(path=str(STAGE / "panel-before-confirmation.png"))

            # The kind "stop" holds LN-3 and LN-5: untick LN-5, so that exactly one decision (the stop of LN-3) is recorded.
            stop = page.locator('#simdrawer #ly-kinds .ly-kind[data-kind="stop"]')
            stop_targets = sorted(r["target"] for r in kinds.get("stop", []))
            both = stop_targets == ["LN-3", "LN-5"] and stop.locator("input.ly-tick:checked").count() == 2
            stop.locator('input.ly-tick[data-target="LN-5"]').uncheck()
            stop.locator(".ly-kind-approve").click()
            dialog = page.locator("#ly-approve")
            check("Approve on the kind stop (LN-3 and LN-5 ticked, LN-5 unticked) opens a box asking for name and role",
                  both and stop.locator("input.ly-tick:checked").count() == 1 and dialog.is_visible() and page.locator("#ly-approve-name").get_attribute("required") is not None
                  and page.locator("#ly-approve-role").get_attribute("required") is not None,
                  page.locator("#ly-approve-title").inner_text())
            page.locator("#ly-approve-ok").click()
            check("an empty name is not sent", dialog.is_visible() and page.evaluate("TWIN.decisions.length") == 0)
            page.screenshot(path=str(STAGE / "confirmation-dialog.png"))
            page.locator("#ly-approve-name").fill("Alex Example")
            page.locator("#ly-approve-role").fill("QA director")
            page.locator("#ly-approve-ok").click()
            page.wait_for_function("TWIN.decisions && TWIN.decisions.length===1 && !TWIN.busy", timeout=300000)
            ready(page, AT)
            decision = page.locator("#simdrawer .ly-decision").first.inner_text()
            after = page.evaluate("() => ({d: TWIN.decisions[0], p: TWIN.proposals.map(p => [p.action, p.target])})")
            check("decision recorded by a person with name, role and 3 Nov 15:00",
                  after["d"]["action"] == "stop" and after["d"]["target"] == "LN-3"
                  and after["d"]["source_table"] == "mes_production_holds"
                  and all(x in decision for x in ("! Decided by a person", "Alex Example", "QA director", "3 Nov 15:00")),
                  decision)
            check("the stop proposal of LN-3 leaves the waiting list; the unticked LN-5 stays, and the kind stays",
                  ["stop", "LN-3"] not in after["p"] and ["stop", "LN-5"] in after["p"]
                  and page.locator('#simdrawer #ly-kinds .ly-kind[data-kind="stop"]').count() == 1, after["p"])
            page.screenshot(path=str(STAGE / "panel-after-confirmation.png"))
            page.evaluate("document.documentElement.style.filter='grayscale(1)'")
            page.locator("#ly-marks").screenshot(path=str(STAGE / "legend-grayscale.png"))
            page.evaluate("document.documentElement.style.filter=''")

            jump(page, NEXT)
            line = page.evaluate(LINE_FACTS, [3, AT])
            check("after the confirmed stop, line 3 packs nothing more",
                  not line["started_after_stop"] and not line["running_now"] and not line["ended_after_stop"], line)
            ship = shipped(page, RUN, NEXT, AT, "2026-11-04T05:19")
            check("held stock and every lot the rule lists stay off the 04:00 trucks; other stock ships",
                  ship["held_lots"] > 0 and not ship["held_shipped_after_hold"]
                  and not ship["nonclear_shipped_after_alarm"]
                  and ship["morning_departures"] > 0, ship)
            page.screenshot(path=str(STAGE / "next-morning-stopped.png"))

            jump(page, "2026-11-03T14:59")
            rewind = page.evaluate("() => ({d: TWIN.decisions.length, p: TWIN.proposals.length, scope: !!TWIN.scope})")
            check("rewind before the alarm hides proposals and decisions", rewind == {"d": 0, "p": 0, "scope": False}, rewind)

            # Control: nobody confirms the stop. The line keeps packing; trucks leave with what is not held.
            post(page, "runs", {"run": OTHER, "as_of": AT})
            post(page, "intake", {"run": OTHER, "as_of": AT, "email": EMAIL})
            post(page, "advance", {"run": OTHER, "as_of": NEXT})   # the page no longer advances a run from the address
            page.goto(_page.with_layout(BASE + "/twin.html?run=" + OTHER + "&as_of=" + NEXT + "&ground=drawn&panel=alarm"))
            ready(page, NEXT)
            line = page.evaluate(LINE_FACTS, [3, AT])
            ship = shipped(page, OTHER, NEXT, AT, "2026-11-04T05:19")
            waiting = page.evaluate("TWIN.proposals.some(p => p.action==='stop' && p.target==='LN-3') && TWIN.decisions.length===0")
            check("without a confirmed stop, line 3 keeps packing and the stop is still proposed",
                  (line["started_after_stop"] or line["ended_after_stop"]) and waiting, line)
            check("without a stop, 04:00 trucks still leave with clear stock only",
                  ship["morning_departures"] > 0 and not ship["held_shipped_after_hold"]
                  and not ship["nonclear_shipped_after_alarm"], ship)
            page.screenshot(path=str(STAGE / "unconfirmed-stop-next-morning.png"))
            check("no page error or console error", not errors, errors)
        finally:
            browser.close()
    (STAGE / "browser-evidence.json").write_text(json.dumps(CHECKS, indent=2) + "\n")
    failed = [c["check"] for c in CHECKS if not c["pass"]]
    print("BROWSER CHECKS:", len(CHECKS) - len(failed), "passed,", len(failed), "failed")
    return not failed


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
