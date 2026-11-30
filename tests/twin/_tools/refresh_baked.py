"""Keep the values the flattened tests read from the history as literals in step with the history.

    python -B tests/twin/_tools/refresh_baked.py --check   report differences only; exit 1 if any
    python -B tests/twin/_tools/refresh_baked.py           rewrite the tests and baked-values.json

The flattening (FLATTEN-REPORT.md, "Values baked today") baked sample ids, times and the SHA-256
of the history into the test files. This script recomputes each of them from the published history
(data/twin/twin.sqlite, opened read only) with the derivations of the old stage-2b runner. When a
value changed, the old literal is replaced by the new one in every .py and .js under tests/twin
(not under _tools), then tests/twin/baked-values.json (name -> value) is updated.

Files the flattening copied unchanged or left identical to their originals are skipped, as listed
in _tools/flatten-manifest.json: nothing was baked into them, and some hold the same text as test
data of their own (review-fixes/test_rule_fixes.py has 2026-11-04T09:00 on its own fixture).
The page checks (tests/twin/page/) are skipped for the same reason: they were not flattened, they
read their values from the history themselves, and page/lab_check.py holds 2026-11-04T09:00 as a
bound of its own.
"""
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import sys

TOOLS = Path(__file__).resolve().parent
TESTS = TOOLS.parent                                            # tests/twin
sys.path.insert(0, str(TESTS))
import _support  # noqa: E402

BAKED = TESTS / "baked-values.json"
MANIFEST = TOOLS / "flatten-manifest.json"

# The values of the table in FLATTEN-REPORT.md, used when baked-values.json does not exist yet.
SEED = {
    "A_ID": "S-26-1159", "C_ID": "S-26-1164", "PRES": "S-26-0078",
    "V1": "2026-08-05T08:51", "V2": "2026-08-07T15:36", "BETWEEN": "2026-08-06T12:13",
    "FIRST_NOV4": "2026-11-04T05:25", "PARTIAL": "2026-11-04T05:45",
    "A_DUE": "2026-11-04T08:30", "TOO_LATE": "2026-11-04T09:00",
    "HISTORY_SHA256": "ca62101fa8caa49378acd88976855fc7ef229c37a78b8588e430c37b2e22338c",
}


def minutes(value):
    return value.isoformat(timespec="minutes")


def derive(history):
    """Each value as the old stage-2b runner computed it (run_2b_regressions.py, lines 25-45)."""
    v = {"HISTORY_SHA256": hashlib.sha256(history.read_bytes()).hexdigest()}
    with sqlite3.connect(history.resolve().as_uri() + "?mode=ro", uri=True) as c:
        v["A_ID"] = c.execute("SELECT sample_id FROM lims_samples WHERE equipment_id='SL-3' AND site='blade' "
                              "AND t_taken='2026-11-01T10:30'").fetchone()[0]
        v["C_ID"] = c.execute("SELECT sample_id FROM lims_samples WHERE sample_type='product' "
                              "AND lot_id='L263051A'").fetchone()[0]
        v["PRES"], v["V1"] = c.execute("SELECT sample_id,t_recorded FROM lims_results WHERE stage='presumptive' "
                                       "ORDER BY t_recorded LIMIT 1").fetchone()
        v["V2"] = c.execute("SELECT t_recorded FROM lims_results WHERE sample_id=? AND version=2",
                            (v["PRES"],)).fetchone()[0]
        v["FIRST_NOV4"] = c.execute("SELECT MIN(t_depart) FROM tms_shipments "
                                    "WHERE t_depart LIKE '2026-11-04%'").fetchone()[0]
        v["A_DUE"] = c.execute("SELECT MIN(t_recorded) FROM lims_results WHERE sample_id=?",
                               (v["A_ID"],)).fetchone()[0]
    v1, v2 = datetime.fromisoformat(v["V1"]), datetime.fromisoformat(v["V2"])
    v["BETWEEN"] = minutes(v1 + (v2 - v1) / 2)
    v["PARTIAL"] = minutes(datetime.fromisoformat(v["FIRST_NOV4"]) + timedelta(minutes=20))
    v["TOO_LATE"] = minutes(datetime.fromisoformat(v["A_DUE"]) + timedelta(minutes=30))
    missing = [k for k, x in v.items() if not x]
    if missing:
        raise SystemExit("The history gives no value for: " + ", ".join(missing))
    return v


def skipped_files():
    """Files the flattening did not bake values into (copied, or identical to the original)."""
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    names = set(manifest.get("copied", []))
    names |= {rel for rel, info in manifest.get("flattened", {}).items() if not info.get("changed")}
    return names


def targets():
    skip = skipped_files()
    for path in sorted(TESTS.rglob("*")):
        rel = path.relative_to(TESTS).as_posix()
        if (path.suffix in (".py", ".js") and path.is_file() and not rel.startswith(("_tools/", "page/"))
                and rel not in skip):
            yield rel, path


def pattern(literals):
    alternatives = "|".join(re.escape(x) for x in sorted(literals, key=len, reverse=True))
    return re.compile(r"(?<![0-9A-Za-z])(" + alternatives + r")(?![0-9A-Za-z])")


def main():
    check = "--check" in sys.argv
    current = json.loads(BAKED.read_text(encoding="utf-8")) if BAKED.exists() else dict(SEED)
    fresh = derive(_support.paths.HISTORY)
    changed = {k: (current.get(k), fresh[k]) for k in sorted(fresh) if current.get(k) != fresh[k]}
    files = list(targets())
    texts = {rel: path.read_bytes().decode("utf-8") for rel, path in files}   # line endings kept
    for name in sorted(fresh):
        old = current.get(name)
        where = {rel: len(pattern([old]).findall(t)) for rel, t in texts.items()} if old else {}
        where = {rel: n for rel, n in where.items() if n}
        mark = "CHANGED" if name in changed else "same   "
        print("%s %-14s %-66s -> %-66s in %s" % (mark, name, old, fresh[name],
                                                 ", ".join("%s (%d)" % kv for kv in where.items()) or "no file"))
    if not changed:
        print("No difference: every baked value matches %s" % _support.paths.HISTORY)
        return 0
    if check:
        print("%d value(s) differ; run without --check to rewrite the tests" % len(changed))
        return 1
    olds = {}
    for name, (old, new) in changed.items():
        if old is None:
            continue
        if old in olds and olds[old] != new:
            raise SystemExit("Two names share the old value %s but change to different values" % old)
        olds[old] = new
    rewritten = 0
    if olds:
        regex = pattern(olds)
        for rel, path in files:
            text = texts[rel]
            new_text, count = regex.subn(lambda m: olds[m.group(1)], text)
            if count:
                path.write_bytes(new_text.encode("utf-8"))
                rewritten += 1
                print("rewrote %s (%d replacements)" % (rel, count))
    BAKED.write_text(json.dumps({**current, **fresh}, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print("%d value(s) changed, %d file(s) rewritten, %s updated" % (len(changed), rewritten, BAKED.name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
