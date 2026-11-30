"""Compare a record with the accepted baseline, accept a baseline, write the report.

The rule, per metric of the candidate that the baseline also has:
- latency or size (lower is better): FLAG when the candidate's median is above the baseline's median by more
  than max(20 % of the baseline median, 3 x 1.4826 x the baseline's MAD, the metric's absolute floor);
  IMPROVED when it is below by as much. 1.4826 x MAD estimates one standard deviation from the median spread.
- a value with a direction (correctness, the safety metric): FAIL when it is worse at all, IMPROVED when better.
- a check (against a pinned truth): FAIL when it passed in the baseline and fails now; KNOWN when it failed in
  both; FAIL when there is no baseline and it fails.
A FLAG is CONFIRMED when the record before the candidate (same machine and tier, after the baseline) was flagged
on the same metric. A run whose calibration drifted (noisy) keeps its flags as UNCONFIRMED.
Records of another machine, tier or series are not compared.
"""
import json

from benchmarks import core

REL = 0.20
MAD_K = 3 * 1.4826
NOISE_K = 2          # a change must be more than twice the difference measured between the baseline's own runs


def baselines_file():
    return core.results_dir() / "baselines.json"


def key(record):
    return "%s|%s" % (record["env"]["machine"], record["tier"])


def baselines():
    """{machine|tier: entry}. An entry is a record id (the first baselines) or {"id", "with", "noise"}."""
    p = baselines_file()
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def entry_id(entry):
    return entry["id"] if isinstance(entry, dict) else entry


def center(m):
    return m["mean"] if m.get("bimodal") and m.get("mean") is not None else m.get("median")


def run_noise(record, others):
    """For each timing, the largest difference between the record and the other runs of the same commit: the noise
    between runs, which the spread inside one run does not show (the history page moves in 0.3-0.5 s steps)."""
    noise = {}
    for mid, m in record["metrics"].items():
        if "value" in m or center(m) is None:
            continue
        diffs = [abs(center(o["metrics"][mid]) - center(m)) for o in others
                 if mid in o["metrics"] and "value" not in o["metrics"][mid] and center(o["metrics"][mid]) is not None]
        if diffs:
            noise[mid] = round(max(diffs), 4)
    return noise


def accept(record, others=()):
    """Make record the baseline of its machine and tier. With other runs of the same series, also keep the noise
    measured between them (two runs are the minimum for a baseline that the next runs can trust)."""
    for o in others:
        ok, why = comparable(record, o)
        if not ok:
            raise SystemExit("Refused: %s is not of the same machine, tier and series (%s)." % (o["id"], why))
    data = baselines()
    data[key(record)] = {"id": record["id"], "with": [o["id"] for o in others], "noise": run_noise(record, others)} \
        if others else record["id"]
    baselines_file().parent.mkdir(parents=True, exist_ok=True)
    baselines_file().write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return key(record)


def baseline_for(record):
    entry = baselines().get(key(record))
    return core.load_record(entry_id(entry)) if entry else None


def noise_for(record):
    entry = baselines().get(key(record))
    return entry.get("noise", {}) if isinstance(entry, dict) else {}


def comparable(base, cand):
    if base["env"]["machine"] != cand["env"]["machine"]:
        return False, "another machine (%s against %s)" % (cand["env"]["machine"], base["env"]["machine"])
    if base["tier"] != cand["tier"]:
        return False, "another tier (%s against %s)" % (cand["tier"], base["tier"])
    if base.get("series") != cand.get("series"):
        return False, "another series (%s against %s)" % (cand.get("series"), base.get("series"))
    return True, ""


def threshold(m, noise=0.0):
    return max(REL * abs(m["median"]), MAD_K * (m.get("mad") or 0.0), m.get("floor") or 0.0, NOISE_K * noise)


def metric_row(mid, b, c, noise=0.0):
    row = {"id": mid, "feature": c["feature"], "kind": c["kind"], "unit": c["unit"]}
    if "value" in c:
        row.update(base=b.get("value"), cand=c["value"])
        bv, cv = b.get("value"), c["value"]
        if bv is None or cv is None or bv == cv:
            row["status"] = "ok" if bv == cv else "new"
        elif c["kind"] == "info":
            row["status"] = "changed"
        else:
            worse = cv > bv if c["better"] == "lower" else cv < bv
            row["status"] = "fail" if worse else "improved"
        return row
    row.update(base=b.get("median"), cand=c.get("median"), n=c.get("n"))
    if b.get("median") is None or c.get("median") is None:
        row["status"] = "new"
        return row
    # Two groups of samples in either record: the median jumps between the groups, so the means are compared, with
    # the relative margin and the floor only (the MAD of two groups says nothing).
    two = (b.get("bimodal") or c.get("bimodal")) and b.get("mean") is not None and c.get("mean") is not None
    key = "mean" if two else "median"
    t = max(REL * abs(b["mean"]), b.get("floor") or 0.0, NOISE_K * noise) if two else threshold(b, noise)
    delta = c[key] - b[key]
    if c["better"] == "higher":
        delta = -delta
    row.update(base=b[key], cand=c[key], threshold=round(t, 4), delta=round(c[key] - b[key], 4),
               pct=round(100.0 * (c[key] - b[key]) / b[key], 1) if b[key] else None)
    row["status"] = "flag" if delta > t else "improved" if -delta > t else "ok"
    if two:
        row["note"] = "two groups of samples: means compared"
    return row


def compare(base, cand, noise=None):
    """Rows for every metric and check of the candidate, and a verdict: PASS, FLAG, FAIL or NOT COMPARED."""
    if base is None:
        rows = [{"id": cid, "feature": c["feature"], "kind": "check", "status": "ok" if c["ok"] else "fail"}
                for cid, c in cand["checks"].items()]
        verdict = "FAIL" if any(r["status"] == "fail" for r in rows) else "NO BASELINE"
        return {"comparable": False, "reason": "no accepted baseline", "verdict": verdict, "rows": rows}
    ok, reason = comparable(base, cand)
    if not ok:
        return {"comparable": False, "reason": reason, "verdict": "NOT COMPARED", "rows": []}
    rows = []
    for mid, c in cand["metrics"].items():
        b = base["metrics"].get(mid)
        rows.append(metric_row(mid, b, c, (noise or {}).get(mid, 0.0)) if b else {"id": mid, "feature": c["feature"], "kind": c["kind"],
                                                       "unit": c["unit"], "status": "new"})
    for mid in sorted(set(base["metrics"]) - set(cand["metrics"])):
        rows.append({"id": mid, "feature": base["metrics"][mid]["feature"], "kind": base["metrics"][mid]["kind"],
                     "unit": base["metrics"][mid]["unit"], "status": "gone"})
    for cid, c in cand["checks"].items():
        b = base["checks"].get(cid)
        status = "ok" if c["ok"] else ("known" if b is not None and not b["ok"] else "fail")
        rows.append({"id": cid, "feature": c["feature"], "kind": "check", "status": status,
                     "detail": c.get("detail")})
    for cid in sorted(set(base["checks"]) - set(cand["checks"])):
        rows.append({"id": cid, "feature": base["checks"][cid]["feature"], "kind": "check", "status": "fail",
                     "detail": "this check was not made"})
    noisy = bool(cand.get("calibration", {}).get("noisy"))
    if noisy:
        for r in rows:
            if r["status"] == "flag":
                r["status"] = "flag (unconfirmed: noisy run)"
    if any(r["status"] == "fail" for r in rows):
        verdict = "FAIL"
    elif any(r["status"].startswith("flag") for r in rows):
        verdict = "FLAG"
    else:
        verdict = "PASS"
    return {"comparable": True, "reason": "", "verdict": verdict, "rows": rows, "noisy": noisy,
            "baseline": base["id"], "candidate": cand["id"]}


def previous(cand, base):
    """The record just before the candidate on the same machine and tier, made after the baseline."""
    before = [r for r in core.records(cand["env"]["machine"], cand["tier"])
              if r.get("series") == cand.get("series") and not r.get("inject")
              and (r["date"], r["id"]) < (cand["date"], cand["id"]) and (r["date"], r["id"]) > (base["date"], base["id"])]
    return before[-1] if before else None


def confirm(result, cand, base, noise=None):
    """Mark as confirmed the flags that the previous record also had against the same baseline."""
    if not result["comparable"]:
        return result
    prev = previous(cand, base)
    if prev is None:
        return result
    flagged = {r["id"] for r in compare(base, prev, noise)["rows"] if r["status"] == "flag"}
    for r in result["rows"]:
        if r["status"] == "flag" and r["id"] in flagged:
            r["status"] = "flag (confirmed)"
    result["previous"] = prev["id"]
    return result


def evaluate(cand):
    base = baseline_for(cand)
    noise = noise_for(cand)
    result = compare(base, cand, noise)
    return confirm(result, cand, base, noise) if base else result


ORDER = {"fail": 0, "flag (confirmed)": 1, "flag": 2, "flag (unconfirmed: noisy run)": 3, "known": 4, "improved": 5,
         "changed": 6, "new": 7, "gone": 8, "ok": 9}


def fmt(v):
    if v is None:
        return "-"
    if isinstance(v, float):
        return "%.4g" % v
    return str(v)


def lines_for(result, everything=False):
    out = ["Verdict: **%s**%s" % (result["verdict"], "" if result["comparable"] else " (%s)" % result["reason"])]
    if result.get("baseline"):
        out.append("Baseline `%s`%s" % (result["baseline"],
                                         ", previous `%s`" % result["previous"] if result.get("previous") else ""))
    rows = sorted(result["rows"], key=lambda r: (ORDER.get(r["status"], 9), r["id"]))
    shown = rows if everything else [r for r in rows if r["status"] not in ("ok",)]
    if shown:
        out += ["", "| Status | Metric or check | Feature | Baseline | Now | Change | Threshold |",
                "|---|---|---|---|---|---|---|"]
        for r in shown:
            change = ("%+.1f %%" % r["pct"]) if r.get("pct") is not None else fmt(r.get("delta"))
            out.append("| %s | `%s` | %s | %s | %s | %s | %s |" % (
                r["status"], r["id"], r["feature"], fmt(r.get("base")), fmt(r.get("cand")),
                change if r.get("delta") is not None else "-", fmt(r.get("threshold"))))
    ok = sum(r["status"] == "ok" for r in rows)
    out.append("")
    out.append("%d rows: %d ok, %d improved, %d flagged, %d failed, %d known, %d new." % (
        len(rows), ok, sum(r["status"] == "improved" for r in rows), sum(r["status"].startswith("flag") for r in rows),
        sum(r["status"] == "fail" for r in rows), sum(r["status"] == "known" for r in rows),
        sum(r["status"] == "new" for r in rows)))
    return out


SAFETY = "mock.safety.contaminated_called_clear"

# The figures a person waits for, one column each in the table by date (shown when a record has them).
HEADLINE = [
    ("e2e.A.email_to_visible_ms", "E-mail to visible, A (s)", 0.001),
    ("e2e.C.email_to_visible_ms", "E-mail to visible, C (s)", 0.001),
    ("intake.A.email_to_list_ms", "E-mail to list, A (s)", 0.001),
    ("page.run_A_alarm.ready_ms", "Alarm page ready, A (s)", 0.001),
    ("page.history_whole.ready_ms", "History page ready (s)", 0.001),
    ("advance.A.five_minutes_ms", "Advance 5 min, A (s)", 0.001),
    ("runs.create_ms", "Create a run (s)", 0.001),
    ("server.start_ms", "Server start (s)", 0.001),
    (SAFETY, "Contaminated lots called clear", 1),
]


def pages_table(last, base=None):
    """Every page path of the latest record: one row each, the baseline's records-ready beside it."""
    names = sorted({mid.split(".")[1] for mid in last["metrics"] if mid.startswith("page.") and mid.endswith(".ready_ms")})
    if not names:
        return []

    def val(rec, name, what, scale=0.001):
        m = (rec or {}).get("metrics", {}).get("page.%s.%s" % (name, what))
        return "-" if not m or m.get("median") is None else ("%.2f" % (m["median"] * scale) if scale != 1 else
                                                               "%d" % m["median"])
    out = ["### Page loads, every path (latest record)", "",
           "| Path | DOM (s) | Records ready (s) | Content visible (s) | Map ground (s) | API reads | Ready at baseline (s) |",
           "|---|---|---|---|---|---|---|"]
    for n in names:
        out.append("| `%s` | %s | %s | %s | %s | %s | %s |" % (
            n, val(last, n, "dom_ms"), val(last, n, "ready_ms"), val(last, n, "visible_ms"), val(last, n, "map_ms"),
            val(last, n, "api_reads", 1), val(base, n, "ready_ms")))
    helper = last["metrics"].get("page.helper.load_samples_ms")
    if helper:
        out += ["", "Helper page (`twin-helper.html`): open %s s, Load until the waiting samples are listed %s s." % (
            val(last, "helper", "dom_ms"), val(last, "helper", "load_samples_ms"))]
    return out


def by_date(recs, cmp_base=None):
    """The results by date: one row per record (oldest first), the headline figures as columns."""
    cols = [(mid, title, scale) for mid, title, scale in HEADLINE if any(mid in r["metrics"] for r in recs)]
    out = ["### Results by date", "",
           "| Date | Commit | Checks | Verdict | " + " | ".join(title for _, title, _ in cols) + " | Drift |",
           "|---|---|---|---|" + "---|" * len(cols) + "---|"]
    for r in recs:
        ok = sum(c["ok"] for c in r["checks"].values())
        verdict = "baseline" if r["id"] == cmp_base else evaluate(r)["verdict"]
        cells = []
        for mid, _, scale in cols:
            m = r["metrics"].get(mid)
            v = None if m is None else m.get("value", m.get("median"))
            cells.append("-" if v is None else ("%.2f" % (v * scale) if scale != 1 else str(v)))
        out.append("| %s | `%s` | %d/%d | %s | %s | %s%s |" % (
            r["date"].replace("T", " ")[:16], r["env"]["sha"][:7], ok, len(r["checks"]), verdict, " | ".join(cells),
            fmt(r["calibration"].get("drift")), " noisy" if r["calibration"].get("noisy") else ""))
    out += ["", "Medians in seconds. Every metric of every record: `benchmarks/results/history/`."]
    return out


def report():
    """benchmarks/results/REPORT.md, written from the records and baselines.json only."""
    out = ["# Benchmark report", "",
           "Written by `python -B benchmarks/bench.py report` from `benchmarks/results/`. Do not edit by hand.",
           "How to read it: `benchmarks/README.md`.", ""]
    groups = {}
    for r in core.records():
        groups.setdefault(key(r), []).append(r)
    if not groups:
        out.append("No record yet.")
    for k in sorted(groups):
        recs = groups[k]
        last = recs[-1]
        machine, tier = k.split("|")
        out += ["## %s, tier `%s`" % (machine, tier), "",
                "Latest `%s` (%s, commit `%s`%s, %s s, calibration drift %s%s). %d record(s) on this machine and tier." % (
                    last["id"], last["date"], last["env"]["sha"][:7], ", uncommitted changes" if last["env"]["dirty"] else "",
                    last["seconds"], fmt(last["calibration"].get("drift")),
                    ", NOISY" if last["calibration"].get("noisy") else "", len(recs)), ""]
        if SAFETY in last["metrics"]:
            out.append("**Safety first: contaminated lots called clear = %s** (lower is better; fails when worse "
                       "than the baseline)." % last["metrics"][SAFETY]["value"])
            out.append("")
        failed = [c for c, v in last["checks"].items() if not v["ok"]]
        out.append("Checks: %d of %d pass%s." % (len(last["checks"]) - len(failed), len(last["checks"]),
                                                ("; failing: " + ", ".join("`%s`" % c for c in failed)) if failed else ""))
        out.append("")
        out += lines_for(evaluate(last))
        base_id = entry_id(baselines()[k]) if k in baselines() else None
        out += [""] + by_date(recs, cmp_base=base_id)
        out += [""] + pages_table(last, core.load_record(base_id) if base_id else None)
        out += ["", "<details><summary>Every metric of the latest record</summary>", "",
                "| Metric | Feature | Unit | Median or value | MAD | n | Min | Max |", "|---|---|---|---|---|---|---|---|"]
        for mid, m in last["metrics"].items():
            out.append("| `%s` | %s | %s | %s | %s | %s | %s | %s |" % (
                mid, m["feature"], m["unit"], fmt(m.get("value", m.get("median"))), fmt(m.get("mad")),
                fmt(m.get("n")), fmt(m.get("min")), fmt(m.get("max"))))
        out += ["", "</details>", ""]
    path = core.results_dir() / "REPORT.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    return path
