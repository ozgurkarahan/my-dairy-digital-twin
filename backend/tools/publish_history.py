"""Build the twin's history, check it, compare it with the published one, and publish it on request.

    python -B backend/tools/publish_history.py                 build, check, compare (writes nothing in data/)
    python -B backend/tools/publish_history.py --publish --what "one line on what changed"

1. Builds the full history with the current engine and assumptions into tests/_out/publish/candidate/
   (twin.sqlite and twin-plant-state.sqlite), and a second time with a stop at 3 Nov 15:00 then a
   continue (resumed/): both must be equal, table by table, in both files.
2. Runs the engine's own checks: the stage 2b suite (tests/twin/stage-2b/test_stage2b.py) on the
   candidate, and the publication checks of stages 2 and 2b (integrity; no case, decision, hold or
   scope rows; no tracking row after the end; findings but no alarm in normal life; five lines; a trace).
3. Compares the candidate with the published pair (data/twin/), table by table: rows only in the
   published file and rows only in the candidate, written to tests/_out/publish/diff.json.
4. Only with --publish: moves the published pair to data/twin/previous/ (replacing the pair kept
   there), puts the candidate pair in its place, checks the bytes, and writes data/twin/MANIFEST.md.

A first install (no published pair yet, as in a fresh clone): step 3 is skipped, and --publish installs
the candidate with its MANIFEST.md and needs no --what:

    python -B backend/tools/publish_history.py --publish

Locations come from backend/twin/twin_paths.py. This is the successor of the archived
deck/_working/twin/stage-2b/publish_2b.py.
"""
import argparse
from contextlib import closing
from datetime import date
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "twin"))
import twin_paths as paths  # noqa: E402  (also puts the frozen deck/sim on the import path)
import twin_engine as engine  # noqa: E402
import twin_rules as rules  # noqa: E402
import query_records as q  # noqa: E402

TARGET = paths.HISTORY
TARGET_STATE = engine.state_path(TARGET)
PREVIOUS = TARGET.parent / "previous"
MANIFEST = TARGET.parent / "MANIFEST.md"
OUT = paths.ROOT / "tests" / "_out" / "publish"
CANDIDATE = OUT / "candidate" / "twin.sqlite"
RESUMED = OUT / "resumed" / "twin.sqlite"
SUITE = paths.ROOT / "tests" / "twin" / "stage-2b" / "test_stage2b.py"
STOP = "2026-11-03T15:00"
FIRST_WHAT = "First install: built from the shipped inputs by this engine"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def ro(path):
    """A read-only connection that is closed at the end of its with-block (Windows cannot move an open file)."""
    return closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True))


def rows(path):
    """{table: sorted list of rows as JSON text}: the whole file, independent of row order."""
    with ro(path) as c:
        names = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        return {t: sorted(json.dumps(list(r), separators=(",", ":"), ensure_ascii=True)
                          for r in c.execute('SELECT * FROM "' + t + '"')) for t in names}


def remove(path):
    for p in (Path(path), engine.state_path(path)):
        p.unlink(missing_ok=True)


def build(path, stops=()):
    remove(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    for until in stops:
        with engine.Engine(path) as e:
            e.step(until)
    with engine.Engine(path) as e:
        e.step(e.end)
        return e.end


def compare(old, new):
    """Rows only in ``old`` and only in ``new``, per table (a changed row is one of each)."""
    a, b = rows(old), rows(new)
    out = {}
    for table in sorted(set(a) | set(b)):
        x, y = a.get(table, []), b.get(table, [])
        if x == y:
            continue
        sx, sy = set(x), set(y)
        out[table] = {"only_old": [json.loads(r) for r in x if r not in sy],
                      "only_new": [json.loads(r) for r in y if r not in sx]}
    return out


def verify(path, end):
    """The publication checks of stages 2 and 2b (archived stage-2/publish_history.py, as adapted by
    stage-2b/publish_2b.py). Opens the file read only; its bytes must not change."""
    before = sha(path)
    with ro(path) as c:
        assert c.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert not {"engine_state", "engine_queue"} & tables, "the records file holds the plant's queue"
        for table in sorted(t for t in tables if any(w in t for w in ("case", "decision", "hold", "scope"))):
            assert c.execute('SELECT count(*) FROM "' + table + '"').fetchone()[0] == 0, table
        assert c.execute("SELECT count(*) FROM trk_events WHERE event_type='production_hold'").fetchone()[0] == 0
        for table in q.TRK_TABLES + ("trk_equipment", "trk_pallets", "trk_farms"):
            assert c.execute('SELECT count(*) FROM "' + table + '" WHERE t_recorded > ?', (end,)).fetchone()[0] == 0
    with ro(engine.state_path(path)) as s:
        assert {r[0] for r in s.execute("SELECT name FROM sqlite_master WHERE type='table'")} == {"engine_state",
                                                                                               "engine_queue"}
        assert s.execute("SELECT value FROM engine_state WHERE key='moment'").fetchone()[0] == end
    q.use_db(path)
    try:
        detected = rules.detect(end)
        assert len(detected) >= 3 and all(r["classification"] == "finding" for r in detected), detected
        assert len(rules.plant_layout(end)) == 5
        assert rules.scope("no-alarm", end)["groups"] == {}
        trace = rules.trace({"L263051A"}, end)
        assert trace["farms"] and trace["customers"] and trace["pallets"]
    finally:
        q.use_db()
    assert sha(path) == before
    print("PASS publication checks:", len(detected), "findings, no alarm; five lines; trace; clock at", end, flush=True)


def publish(what):
    digest, state_digest = sha(CANDIDATE), sha(engine.state_path(CANDIDATE))
    TARGET.parent.mkdir(parents=True, exist_ok=True)       # a first install: data/twin/ may not exist yet
    staged = [(CANDIDATE, TARGET.with_name(TARGET.name + ".new")),
              (engine.state_path(CANDIDATE), TARGET_STATE.with_name(TARGET_STATE.name + ".new"))]
    for src, dst in staged:
        shutil.copyfile(src, dst)
    kept = {}
    for current in (TARGET, TARGET_STATE):
        if current.exists():
            PREVIOUS.mkdir(exist_ok=True)
            kept[current.name] = sha(current)
            os.replace(current, PREVIOUS / current.name)
    for (_, dst), final in zip(staged, (TARGET, TARGET_STATE)):
        os.replace(dst, final)
    assert sha(TARGET) == digest and sha(TARGET_STATE) == state_digest
    MANIFEST.write_text("\n".join([
        "# Published history",
        "",
        "Written by `backend/tools/publish_history.py --publish`. Synthetic data.",
        "",
        "| File | SHA-256 |",
        "|---|---|",
        "| `twin.sqlite` | `%s` |" % digest,
        "| `twin-plant-state.sqlite` | `%s` |" % state_digest,
        "",
        "- Engine VERSION: %d" % engine.VERSION,
        "- Published: %s" % date.today().isoformat(),
        "- What changed: %s" % what,
        "- Previous pair kept in `previous/`: %s" % (", ".join("`%s` %s" % kv for kv in kept.items()) or "none"),
        "",
    ]), encoding="utf-8")
    print("PUBLISHED", TARGET, digest, "plant state", state_digest, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--publish", action="store_true", help="replace the published pair after every check passed")
    parser.add_argument("--what", help="one line on what changed (required with --publish, except on a first install)")
    args = parser.parse_args()
    first = not (TARGET.exists() and TARGET_STATE.exists())       # no published pair: a first install
    if args.publish and not args.what:
        if not first:
            parser.error("--publish needs --what")
        args.what = FIRST_WHAT
    OUT.mkdir(parents=True, exist_ok=True)

    end = build(CANDIDATE)
    build(RESUMED, stops=(STOP,))
    for a, b in ((CANDIDATE, RESUMED), (engine.state_path(CANDIDATE), engine.state_path(RESUMED))):
        if rows(a) != rows(b):
            raise SystemExit("FAIL a build stopped at %s and continued differs from a full build: %s" % (STOP, a.name))
    print("PASS full build equals a build stopped at", STOP, "and continued", flush=True)

    env = dict(os.environ, TWIN_2B_HISTORY=str(CANDIDATE))
    with (OUT / "engine-suite.log").open("w", encoding="utf-8") as log:
        code = subprocess.call([sys.executable, "-B", str(SUITE)], cwd=str(paths.ROOT), env=env,
                               stdout=log, stderr=subprocess.STDOUT)
    if code:
        raise SystemExit("FAIL the stage 2b engine suite on the candidate; see " + str(OUT / "engine-suite.log"))
    print("PASS stage 2b engine suite on the candidate (test 01 skipped: the builds are compared above)", flush=True)
    verify(CANDIDATE, end)

    if first:
        print("No published pair at %s: nothing to compare (a first install); candidate %s, plant state %s" % (
            TARGET.parent, sha(CANDIDATE), sha(engine.state_path(CANDIDATE))), flush=True)
    else:
        diff = {"records": compare(TARGET, CANDIDATE),
                "plant_state": compare(TARGET_STATE, engine.state_path(CANDIDATE))}
        (OUT / "diff.json").write_text(json.dumps(diff, indent=1) + "\n", encoding="utf-8")
        for part, tables in diff.items():
            if not tables:
                print("SAME %s: every table equal to the published file" % part)
            for table, d in tables.items():
                print("DIFF %-12s %-22s only published %4d, only candidate %4d" % (part, table, len(d["only_old"]),
                                                                                  len(d["only_new"])))
        print("Candidate", sha(CANDIDATE), "published", sha(TARGET), "; rows in", OUT / "diff.json", flush=True)
    if args.publish:
        publish(args.what)
        verify(TARGET, end)
    return 0


if __name__ == "__main__":
    sys.exit(main())
