"""Mock recalls (stage 10): the contamination model, the comparison, the batch, and the truth kept away from the twin.

1. Same seed, same truth: the model is deterministic, and another seed gives another truth.
2. A mock recall has an alarm: a drawn cause no routine sample sees is set aside and counted.
3. The import rule: contamination.py and compare.py load the standard library only; no file of
   backend/mock_recalls imports the rule or the agents; only runner.py loads the twin, and it reaches the
   rule through the API server alone; nothing in backend/twin or agents imports mock_recalls. Checked by
   reading the imports (ast), following the modules found in backend/twin and deck/sim, and once more by
   importing the model in a fresh interpreter.
4. A cause on slicer 3 that starts before 31 October 2026: the truth is consistent with the lots that ran
   on slicer 3 afterwards (the test finds those lots with its own query).
5. The comparison arithmetic, on a hand-made example.
6. The batch: seeds and ranges, a finished case is not run again, the summary and the result columns
   (the agents' columns are there and empty). No case is run.
7. The truth cannot be read. One small mock recall is played on a run of the published history (a forced
   cause in the first pack days, so the run is created in seconds): the truth's marker and its words are
   searched in every file of the run, in the answer of every API read call, and in the answer of every
   tool of the agents' door (MCP). The e-mails given to the twin say nothing of the cause.
8. The story stops at the alarm: a lot the plant went on making after the alarm (nobody stops the line in a
   mock recall) is not judged, and time passing is not counted as "a later positive widened the list".
9. Two positives reported in the same minute are one alarm: the list ready to sign is the one after both.
   Played through the API on a second small run.
10. A cause no routine sample ever saw (a recall that never starts) is described and counted, in the truth
    and in the summary; a history with no alarm at all, and an alarm that opens no case, are counted too.
11. Why a lot is missed, read from the rule's stored scope, and what the lots recalled for nothing were
    (before the cause, exposed and left clean by the model's dice, after it was removed, another machine).
12. The case folder, all the twin is pointed at, holds nothing of the truth: the log is beside it. The
    spread of a number is lowest, quartiles, median, highest.

Reads the published history read only (data/twin/twin.sqlite). Writes only under tests/_out/e4/tests.
    python -B tests/run_all.py mockrecalls
"""
import ast
import asyncio
from contextlib import closing
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import unittest

sys.dont_write_bytecode = True
TESTS = Path(__file__).resolve().parents[1]             # tests/twin
ROOT = TESTS.parents[1]
OUT = ROOT / "tests" / "_out" / "e4" / "tests"
# The run of test 7 goes here, never to data/runs: set before the twin's locations are first read.
os.environ["TWIN_RUNS"] = str(OUT / "runs")
sys.path.insert(0, str(TESTS))
import _support  # noqa: E402
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from backend.mock_recalls import compare, contamination, run as batch, runner  # noqa: E402

PACKAGE = ROOT / "backend" / "mock_recalls"
HISTORY = _support.paths.HISTORY
STDLIB = set(sys.stdlib_module_names)
FORBIDDEN = {"twin_rules", "twin_mcp", "agents", "twin_agents"}
TWIN = {"twin_paths", "twin_engine", "twin_server"}        # what runner.py may load of the twin


def ro(path):
    return closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True))


def imports(path):
    """Every module a file imports, wherever the import statement is: (top name, full name, relative?)."""
    found = set()
    for node in ast.walk(ast.parse(Path(path).read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found |= {(a.name.split(".")[0], a.name, False) for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                found |= {((node.module or a.name).split(".")[0], node.module or a.name, True) for a in node.names}
            else:
                found.add((node.module.split(".")[0], node.module, False))
    return found


def closure(path, seen=None):
    """The files reached from ``path`` by imports, following modules of the package, backend/twin and deck/sim."""
    seen = set() if seen is None else seen
    path = Path(path).resolve()
    if path in seen:
        return seen
    seen.add(path)
    folders = [path.parent, _support.BACKEND, _support.paths.LEGACY_SIM, ROOT]
    for top, full, relative in imports(path):
        for folder in ([path.parent] if relative else folders):
            for candidate in (folder / (top + ".py"), folder / Path(*full.split(".")).with_suffix(".py"),
                              folder / top / "__init__.py"):
                if candidate.is_file():
                    closure(candidate, seen)
    return seen


class MockRecalls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.history = contamination.read_history(HISTORY)

    def test_1_same_seed_same_truth(self):
        a = contamination.decide(HISTORY, 7)
        b = contamination.decide(HISTORY, 7)                       # read again from the file
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))
        self.assertTrue(a["marker"].startswith(contamination.MARKER_PREFIX))
        other = contamination.decide(self.history, 8)
        self.assertNotEqual(a["marker"], other["marker"])
        self.assertNotEqual((a["cause"], a["truth_lots"]), (other["cause"], other["truth_lots"]))

    def test_2_a_mock_recall_has_an_alarm(self):
        unseen = 0
        for seed in range(1, 21):
            truth = contamination.decide(self.history, seed)
            self.assertIsNotNone(truth["alarm_at"], seed)
            self.assertTrue(truth["positives_sent"] and truth["truth_lots"] is not None, seed)
            self.assertEqual(len(truth["draws_never_detected"]), truth["draw"], seed)
            first = next(p for p in truth["positives"] if p["sample_id"] == truth["positives_sent"][0])
            self.assertEqual(first["email_at"], truth["alarm_at"])
            # Every e-mail is one minute before the history's own report of that sample, in clock order.
            mails = contamination.emails(truth)
            self.assertEqual([m["at"] for m in mails], sorted(m["at"] for m in mails))
            self.assertTrue(all(p["t_taken"] < truth["alarm_at"] for p in truth["positives"]
                                if p["sample_id"] in truth["positives_sent"]))
            unseen += truth["draw"]
        self.assertGreater(unseen, 0, "with these assumptions some causes are never seen by routine sampling")

    def test_3_import_rule(self):
        files = sorted(PACKAGE.glob("*.py"))
        self.assertEqual({p.name for p in files}, {"__init__.py", "contamination.py", "compare.py", "runner.py", "run.py"})
        for path in files:
            tops = {top for top, _, _ in imports(path)}
            self.assertFalse(tops & FORBIDDEN, "%s imports %s" % (path.name, tops & FORBIDDEN))
            self.assertFalse([full for _, full, _ in imports(path) if "twin_rules" in full or "agents" in full], path.name)
            if path.name != "runner.py":
                self.assertFalse(tops & TWIN, "%s loads the twin: %s" % (path.name, tops & TWIN))
        # The model and the comparison: the standard library only, so nothing of the twin is reached at all.
        for name in ("contamination.py", "compare.py"):
            for top, full, relative in imports(PACKAGE / name):
                self.assertTrue(top in STDLIB and not relative, "%s imports %s" % (name, full))
            reached = {p.name for p in closure(PACKAGE / name)}
            self.assertEqual(reached, {name})
        # The runner plays the twin: it loads the twin's paths, engine and API server, nothing else of it.
        local = {top for top, _, relative in imports(PACKAGE / "runner.py") if relative or top not in STDLIB}
        self.assertEqual(local, {"compare", "contamination"} | TWIN)
        reached = closure(PACKAGE / "runner.py")
        rule = _support.BACKEND / "twin_rules.py"
        self.assertIn(rule.resolve(), reached)                      # the rule being measured, behind the API
        self.assertEqual([p.name for p in closure(_support.BACKEND / "twin_paths.py")], ["twin_paths.py"])
        self.assertNotIn(rule.resolve(), closure(_support.BACKEND / "twin_engine.py"))
        self.assertFalse([p for p in reached if "agents" in p.parts or p.name == "twin_mcp.py"])
        # The other way round: the twin and the agents know nothing of mock recalls.
        for path in list(_support.BACKEND.glob("*.py")) + list((ROOT / "agents").rglob("*.py")):
            self.assertNotIn("mock_recalls", path.read_text(encoding="utf-8", errors="replace"), path)
        # And in a fresh interpreter: importing and running the model loads no module of the twin.
        code = ("import sys, json; from backend.mock_recalls import contamination, compare; "
                "contamination.decide(sys.argv[1], 3); "
                "print(json.dumps(sorted(m for m in sys.modules if m.startswith(('twin_', 'agents', 'query_records', "
                "'gen_records')))))")
        out = subprocess.run([sys.executable, "-B", "-c", code, str(HISTORY)], cwd=str(ROOT), capture_output=True,
                             text=True, check=True)
        self.assertEqual(json.loads(out.stdout), [])

    def test_4_cause_on_slicer_3(self):
        start = "2026-10-27T14:27"
        self.assertLess(start, "2026-10-31")
        with ro(HISTORY) as c:
            on_slicer = c.execute("SELECT lot_id, t_start, t_end, shift FROM mes_pack_runs WHERE slicer_id='SL-3' "
                                  "ORDER BY t_start").fetchall()
            other = {r[0] for r in c.execute("SELECT lot_id FROM mes_pack_runs WHERE slicer_id NOT IN ('SL-3','GR-5')")}
            grated = {r[0]: (r[1][:10], r[2]) for r in c.execute(
                "SELECT lot_id, t_start, shift FROM mes_pack_runs WHERE slicer_id='GR-5'")}
            swabs = {r[0]: r[1] for r in c.execute("SELECT sample_id, t_taken FROM lims_samples "
                                                   "WHERE equipment_id='SL-3' AND zone=1")}
            packs = {r[0]: r[1] for r in c.execute("SELECT sample_id, lot_id FROM lims_samples WHERE sample_type='product'")}
        shares = []
        for seed in range(1, 13):
            truth = contamination.decide(self.history, seed, force={"machine": "SL-3", "start": start})
            cause = truth["cause"]
            self.assertEqual((cause["machine"], cause["line"], cause["start"]), ("SL-3", "LN-3", start))
            end = cause["removed_at"] or "9999"
            after = [r[0] for r in on_slicer if (r[2] is None or r[2] > start) and r[1] < end]
            self.assertEqual(truth["exposed_lots"], after, seed)
            self.assertTrue(all(c["clean_type"] != "deep" or c["t_end"] < end for c in cause["cleans_survived"]))
            by_shift = {(r[1][:10], r[3]): r[0] for r in on_slicer}
            contact = set()
            for lot in truth["contaminated"]:
                self.assertNotIn(lot["lot_id"], other, "a lot of another slicer")
                if lot["lot_id"] in grated:                           # through the offcuts of line 3 only
                    source = by_shift[grated[lot["lot_id"]]]
                    self.assertEqual(lot["route"], "offcuts of " + source)
                    self.assertIn(source, {x["lot_id"] for x in truth["contaminated"]})
                else:
                    self.assertIn(lot["lot_id"], after)
                    self.assertGreaterEqual(lot["t_start"], "2026-10-27T14:00")
                    contact.add(lot["lot_id"])
            everything = {x["lot_id"]: x for x in truth["contaminated"]}
            self.assertTrue(set(truth["truth_lots"]) <= set(everything))
            if truth["alarm_at"]:
                self.assertTrue(all(everything[i]["t_start"] < truth["alarm_at"] for i in truth["truth_lots"]))
                self.assertEqual(set(truth["truth_lots"]) | set(truth["not_counted_after_alarm"]), set(everything))
            for p in truth["positives"]:
                self.assertTrue(start <= p["t_taken"] < end)
                if p["sample_type"] == "product":
                    self.assertIn(packs[p["sample_id"]], everything)
                else:
                    self.assertEqual(swabs[p["sample_id"]], p["t_taken"])
            shares.append(len(contact) / len(after))
        # Intermittent contact: not every lot, not none (assumption: 0.6 a lot).
        self.assertTrue(0.3 < sum(shares) / len(shares) < 0.9, shares)
        self.assertTrue(any(s < 1 for s in shares))

    def test_5_comparison_arithmetic(self):
        truth = ["L1", "L2", "L3", "L4"]
        first = {"affected": ["L1", "L9"], "uncertain": ["L2"], "suspect": ["L3", "L8"]}
        last = {"affected": ["L1", "L2", "L9"], "uncertain": ["L3", "L7"], "suspect": ["L8"]}
        n = compare.numbers(truth, **first)
        self.assertEqual((n["truth_lots"], n["list_lots"], n["affected"], n["uncertain"], n["suspect"]), (4, 3, 2, 1, 2))
        self.assertEqual((n["lots_missed"], n["missed"]), (2, ["L3", "L4"]))
        self.assertEqual((n["lots_missed_held_as_suspect"], n["lots_missed_nowhere"]), (1, 1))
        self.assertEqual((n["recalled_for_nothing"], n["share_recalled_for_nothing"]), (1, round(1 / 3, 4)))
        result = compare.compare(truth, [first, first, last])
        self.assertEqual((result["later_positives"], result["later_positives_widened"]), (2, 1))
        self.assertEqual([s["widened"] for s in result["steps"]], [None, False, True])
        self.assertEqual(result["steps"][2]["added"], 2)                          # L3 and L7
        final = result["final"]
        self.assertEqual((final["lots_missed"], final["missed"], final["recalled_for_nothing"]), (1, ["L4"], 2))
        self.assertEqual(final["share_recalled_for_nothing"], 0.4)                # L7 and L9 of five
        self.assertEqual(result["first"]["lots_missed"], 2)
        empty = compare.numbers(truth, [], [], [])
        self.assertEqual((empty["lots_missed"], empty["share_recalled_for_nothing"]), (4, None))
        self.assertIsNone(compare.compare(truth, [])["final"])
        self.assertEqual(compare.numbers([], ["L1"], [])["share_recalled_for_nothing"], 1.0)

    def test_6_batch_resumes_and_summarises(self):
        self.assertEqual(batch.seeds(["1", "2", "7-9"]), [1, 2, 7, 8, 9])
        with self.assertRaises(SystemExit):
            batch.seeds(["1", "1-2"])
        out = OUT / "batch"
        shutil.rmtree(out, ignore_errors=True)
        rows = []
        for seed, missed, share, deep in ((1, 0, 0.5, 0), (2, 3, 0.25, 1)):
            row = dict.fromkeys(runner.ROW_FIELDS)
            row.update(seed=seed, outcome="list ready", machine="SL-3", cause_start="2026-10-01T10:00", truth_lots=6,
                       list_lots=8, lots_missed=missed, lots_missed_held_as_suspect=0, lots_missed_nowhere=missed,
                       recalled_for_nothing=4 - seed, share_recalled_for_nothing=share, positives_sent=seed + 1,
                       later_positives_played=seed, later_positives_widened=seed - 1, final_list_lots=9,
                       final_lots_missed=0, final_share_recalled_for_nothing=0.5, story_minutes_to_list=0,
                       calc_seconds_to_list=1.5 * seed, deep_cleans_survived=deep, draws_never_detected=seed,
                       build_s=100.0, create_s=50.0, intake_s=2.0, compare_s=0.0, total_s=160.0 + seed)
            rows.append(row)
            path = runner.places(out, seed)["result"]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"row": row, "lists": [], "steps": []}), encoding="utf-8")
        self.assertTrue(batch.finished(out, 1) and batch.finished(out, 2) and not batch.finished(out, 3))
        self.assertEqual(batch.run_batch(out, [1, 2], 2, 60), [])                 # both finished: nothing is run
        self.assertEqual(batch.main(["--seeds", "1-2", "--out", str(out)]), 0)
        with self.assertRaises(SystemExit):
            batch.main(["--seeds", "1", "--out", str(ROOT / "data" / "runs")])    # never outside tests/_out
        # A case stopped during its later positives keeps its list but is not complete: --redo-failed takes it again.
        self.assertTrue(batch.complete(rows[0]))
        self.assertFalse(batch.complete(dict(rows[1], later_positives_played=1)))
        self.assertFalse(batch.complete(dict(rows[1], outcome="stopped: over 480 s")))
        self.assertTrue(batch.complete(dict(rows[1], outcome="no alarm")))
        summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual((summary["cases"], summary["cases_with_a_list"], summary["cases_with_lots_missed"]), (2, 2, 1))
        self.assertEqual(summary["cases_not_complete"], [])
        self.assertEqual(summary["spread"]["lots_missed"], {"n": 2, "total": 3, "min": 0, "median": 1.5, "mean": 1.5,
                                                            "max": 3})
        self.assertEqual(summary["spread"]["share_recalled_for_nothing"]["median"], 0.375)
        self.assertEqual((summary["cases_where_the_cause_survived_a_deep_clean"],
                          summary["lots_missed_where_the_cause_survived_a_deep_clean"], summary["draws_never_detected"]),
                         (1, 3, 3))
        self.assertEqual(summary["seconds_per_case"]["total_s"]["max"], 162.0)
        lines = (out / "results.csv").read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[0].split(","), runner.ROW_FIELDS)
        self.assertEqual(lines[0].split(",")[-2:], ["agent_tool_calls", "agent_cost"])
        self.assertTrue(all(line.endswith(",,") for line in lines[1:]) and len(lines) == 3)
        self.assertIn("| 2 | list ready |", (out / "summary.md").read_text(encoding="utf-8"))
        # The rows of a case with no alarm, and of an e-mail that opened no case.
        truth = contamination.decide(self.history, 5)
        silent = dict(truth, alarm_at=None, positives_sent=[])
        none = {"first": None, "final": None}
        self.assertEqual(runner.row(5, silent, [], none, {})["outcome"], "no alarm")
        self.assertEqual(runner.row(5, truth, [{"case": None}], none, {})["outcome"], "no case opened")
        self.assertEqual(set(runner.row(5, truth, [], none, {"total_s": 1.234})), set(runner.ROW_FIELDS))

    def test_7_truth_cannot_be_read(self):
        import twin_server as api
        import twin_mcp as door
        paths = _support.paths
        self.assertEqual(paths.RUNS, (OUT / "runs").resolve(), "the test's run must not go to data/runs")
        truth = contamination.decide(self.history, 33, force={"machine": "SL-1", "start": "2026-07-27T06:00"})
        # The first two e-mails come 14 story minutes apart on 31 July: a run made and played in seconds.
        mails = contamination.emails(truth)[:2]
        self.assertEqual(len(mails), 2)
        self.assertEqual((mails[0]["at"], mails[1]["at"]), (truth["alarm_at"], "2026-07-31T08:17"))
        truth_file = OUT / "truth" / "seed-test.json"                 # where the runner keeps it: beside, not inside
        truth_file.parent.mkdir(parents=True, exist_ok=True)
        truth_file.write_text(json.dumps(truth, indent=1), encoding="utf-8")
        shutil.rmtree(paths.RUNS, ignore_errors=True)
        run = "mocktest"
        timing = {}
        lists = list(runner.play(api, run, mails, timing))
        self.assertEqual([x["classification"] for x in lists], ["alarm"] * len(mails))
        self.assertTrue(all(x["case"] and x["list_at"] == x["at"] for x in lists))
        self.assertTrue({"create_s", "intake_s", "advance_s", "read_s"} <= set(timing))
        result = compare.compare(truth["truth_lots"], lists)
        self.assertEqual(result["final"]["truth_lots"], len(truth["truth_lots"]))
        self.assertGreater(result["first"]["list_lots"], 0)

        words = [truth["marker"], contamination.MARKER_PREFIX, "harbourage", "contaminat", "truth_lots",
                 "draws_never_detected", "hidden cause", "mock-recall", truth_file.name, "p_survive_clean"]
        self.assertTrue(all(w in truth_file.read_text(encoding="utf-8") or w in ("hidden cause", "mock-recall",
                                                                                 truth_file.name) for w in words))

        def clean(text, where):
            for word in words:
                self.assertNotIn(word.lower(), text.lower(), "%s shows '%s'" % (where, word))

        # 1. The truth file is outside everything the server opens or serves.
        for place in (paths.RUNS, paths.DATA, paths.FRONTEND, *(p.parent for p in api.DATABASES.values())):
            self.assertNotIn(place.resolve(), truth_file.resolve().parents, place)
        # 2. No file of the run, and not the history it was copied from, holds the marker or its words.
        files = sorted(p for p in paths.RUNS.rglob("*") if p.is_file())
        self.assertGreaterEqual(len(files), 3)
        for path in files + [HISTORY]:
            data = path.read_bytes().lower()
            for word in words:
                self.assertNotIn(word.lower().encode(), data, "%s holds '%s'" % (path.name, word))
        # 3. The e-mails are all the twin was given, and they say nothing of the cause.
        clean(json.dumps(mails), "an e-mail")
        # 4. Every API read call, on the run, at its last clock.
        at = mails[-1]["at"]
        back = lambda days: (datetime.fromisoformat(at) - timedelta(days=days)).isoformat(timespec="minutes")
        lot = truth["truth_lots"][0]
        with ro(paths.RUNS / run / "run.sqlite") as c:
            pallet = c.execute("SELECT pallet_id FROM wms_handling_units WHERE lot_id=?", (lot,)).fetchone()[0]
            truck = c.execute("SELECT d.truck_id FROM erp_deliveries d JOIN erp_delivery_lines l "
                              "ON l.delivery_id=d.delivery_id WHERE l.lot_id=?", (lot,)).fetchone()[0]
        listed = sorted(set(truth["truth_lots"]) | set(lists[-1]["affected"]) | set(lists[-1]["uncertain"]))
        reads = {
            "results": [{}, {"sample": mails[0]["sample_id"]}], "alarms": [{}],
            "scope": [{"trigger": mails[0]["sample_id"]}, {"trigger": mails[-1]["sample_id"], "brief": "1"}],
            "trace": [{"lots": ",".join(listed)}], "lot-status": [{"lot": lot}],
            "events": [{"from": back(5), "to": at}, {"from": back(5), "to": at, "subject": lot}],
            "cleans": [{"equipment": truth["cause"]["machine"], "from": back(13), "to": at}],
            "pallet": [{"pallet": pallet}], "truck": [{"truck": truck}], "dictionary": [{}], "plant": [{}],
            "samples": [{}], "cases": [{}], "customers": [{}], "parties": [{}], "farms": [{}],
            "cold-store": [{"lot": lot}], "proposals": [{}], "decisions": [{}], "agent-runs": [{}], "inbox": [{}],
            # the trips and the laboratory's samples and reports: the default days, and every day the run holds
            "moves": [{}, {"days": "999"}], "lab": [{}, {"days": "999"}],
            "clean-sheets": [{}, {"days": "7"}],
            # the reads of the screen lanes: inside the dairy, the cold store's pallets, the engine's assumptions,
            # and the calculated notice (with no lot, and for every lot listed or true)
            "dairy": [{}, {"days": "999"}], "cold-pallets": [{}], "assumptions": [{}],
            # the raw-milk silos (#224): the default days, every day the run holds, and one silo lot
            "silos": [{}, {"days": "999"}, {"silo_lot": "RM-260919-S1"}],
            "notice": [{}, {"lots": ",".join(listed)}],
            # the quality system's case record (issue 68): the same answer on every run
            "case-record": [{}],
        }
        self.assertEqual(set(reads), set(api.INPUTS) | set(api.AGENT_READS), "a read call this test does not cover")
        for endpoint, variants in reads.items():
            for params in variants:
                answer = api.answer(endpoint, {"run": run, "as_of": at, **params})
                clean(json.dumps(answer), "API read " + endpoint)
        # 5. Every tool of the agents' door, through the door's own entry.
        self.assertEqual(set(door.TOOLS), set(door.ENDPOINTS) | {"twin_model", "twin_select", "twin_procedure"})
        self.assertTrue(set(door.ENDPOINTS.values()) <= set(api.INPUTS))
        with ro(paths.RUNS / run / "run.sqlite") as c:
            tracking = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name GLOB 'trk_*'")]
        calls = [(name, params) for name, endpoint in door.ENDPOINTS.items() for params in reads[endpoint]]
        calls += [("twin_model", {})]
        calls += [("twin_select", {"sql": "SELECT * FROM %s WHERE t_recorded >= '%s' ORDER BY t_recorded DESC"
                                          % (table, back(1)), "limit": 1000})
                  for table in tracking if table != "trk_dictionary"]
        calls += [("twin_select", {"sql": "SELECT * FROM trk_dictionary", "limit": 1000})]
        for name, params in calls:
            answer = asyncio.run(door.call_tool(name, {"run": run, "as_of": at, **params}))
            text = "".join(part.text for part in answer.content)
            self.assertFalse(answer.isError, "%s: %s" % (name, text[:300]))
            clean(text, "MCP tool " + name)
        # the documents' tool takes no run and no as_of: a document is not a record of the run
        for params in ({}, {"doc": "RP-01"}, {"doc": "SC-01"}, {"doc": "EM-01"}):
            answer = asyncio.run(door.call_tool("twin_procedure", params))
            text = "".join(part.text for part in answer.content)
            self.assertFalse(answer.isError, "twin_procedure %s: %s" % (params, text[:300]))
            clean(text, "MCP tool twin_procedure")

    def test_8_the_story_stops_at_the_alarm(self):
        # In a mock recall nobody stops the line: a list read two days later also holds what the plant
        # went on making. Those lots are not judged, and time passing is not "a later positive widened the list".
        alarm = "2026-10-07T08:15"
        runs = {"L%d" % n: {"machine": "SL-3", "t_start": "2026-10-0%dT06:00" % n, "t_end": "2026-10-0%dT14:00" % n}
                for n in range(1, 10)}                                           # L1 to L7 before the alarm
        truth = ["L5", "L6"]
        first = {"at": alarm, "affected": ["L5", "L7"], "uncertain": [], "suspect": []}
        days_later = {"at": "2026-10-09T08:21", "affected": ["L5", "L7", "L8", "L9"], "uncertain": [], "suspect": ["L9"]}
        evidence = {"at": "2026-10-10T09:00", "affected": ["L5", "L6", "L7", "L8", "L9"], "uncertain": ["L4"], "suspect": []}
        result = compare.compare(truth, [first, days_later, evidence], runs, alarm)
        self.assertEqual([s["widened"] for s in result["steps"]], [None, False, True])
        self.assertEqual([s["added"] for s in result["steps"]], [None, 0, 2])                   # L4 and L6
        self.assertEqual(result["steps"][2]["added_lots"], ["L4", "L6"])
        self.assertEqual(result["steps"][2]["added_were_contaminated"], 1)
        self.assertEqual((result["later_positives"], result["later_positives_widened"],
                          result["later_positives_added_lots"]), (2, 1, 2))
        after = result["steps"][1]
        self.assertEqual((after["list_lots"], after["listed_started_after_the_alarm"], after["suspect"]), (2, 2, 0))
        self.assertEqual((after["recalled_for_nothing"], after["share_recalled_for_nothing"]), (1, 0.5))
        final = result["final"]
        self.assertEqual((final["list_lots"], final["lots_missed"], final["recalled_for_nothing"],
                          final["listed_started_after_the_alarm"]), (4, 0, 2, 2))
        # Without the pack runs and the alarm (the first version), the same lists said: widened twice,
        # four lots of six recalled for nothing.
        old = compare.compare(truth, [first, days_later, evidence])
        self.assertEqual((old["later_positives_widened"], old["final"]["recalled_for_nothing"]), (2, 4))
        # A lot the history does not know cannot have started before the alarm.
        self.assertEqual(compare.numbers(truth, ["L5", "L99"], [], [], runs, alarm)["list_lots"], 1)

    def test_9_two_positives_of_the_same_minute_are_one_alarm(self):
        import twin_server as api
        truth = contamination.decide(self.history, 33, force={"machine": "SL-1", "start": "2026-07-27T06:00"})
        mails = contamination.emails(truth)[:2]
        mails[1] = dict(mails[1], at=mails[0]["at"])                   # the second report, in the same minute
        run = "mocksame"
        shutil.rmtree(_support.paths.RUNS / run, ignore_errors=True)
        lists = list(runner.play(api, run, mails))
        self.assertEqual([x["at"] for x in lists], [truth["alarm_at"]] * 2)
        self.assertEqual([x["classification"] for x in lists], ["alarm", "alarm"])
        self.assertEqual([x["cases"] for x in lists], [1, 2])
        self.assertTrue(all(x["case"] and x["list_at"] == truth["alarm_at"] for x in lists))
        runs = {x["lot_id"]: {"machine": x["machine"], "t_start": x["t_start"], "t_end": x["t_end"]}
                for x in self.history["runs"]}
        result = compare.compare(truth["truth_lots"], lists, runs, truth["alarm_at"], truth["cause"],
                                 truth["exposed_lots"])
        # The list ready to sign is the one after both e-mails; neither is a "later positive".
        self.assertEqual((result["head"], result["same_minute_positives"], result["later_positives"]), (1, 1, 0))
        self.assertIs(result["first"], result["steps"][1])
        self.assertGreater(result["first"]["list_lots"], 0)
        self.assertEqual(result["first"]["listed_started_after_the_alarm"], 0)
        line = runner.row(33, dict(truth, positives_sent=truth["positives_sent"][:2]), lists, result, {})
        self.assertEqual((line["outcome"], line["same_minute_positives"], line["later_positives_played"]),
                         ("list ready", 1, 0))
        self.assertEqual(line["story_minutes_to_list"], 0)
        self.assertEqual(line["calc_seconds_to_list"], round(sum(x["intake_seconds"] for x in lists), 3))
        self.assertTrue(batch.complete(dict(line, error=None)))
        # Three e-mails, two of the first minute: one later positive.
        third = dict(lists[1], at="2026-08-02T08:00")
        self.assertEqual(compare.compare(truth["truth_lots"], lists + [third])["later_positives"], 1)

    def test_10_a_cause_never_detected_is_counted_and_described(self):
        # A recall that never starts. Every drawn cause that no routine sample saw is in the truth with
        # what it did and what could have seen it, and the summary counts them: none is dropped.
        truths = {seed: contamination.decide(self.history, seed) for seed in range(1, 21)}
        none = {"first": None, "final": None}
        rows = [runner.row(seed, truth, [], none, {}) for seed, truth in truths.items()]
        unseen = sum(t["draw"] for t in truths.values())
        self.assertGreater(unseen, 0)
        for seed, truth in truths.items():
            self.assertEqual(truth["first_cause_detected"], truth["draw"] == 0, seed)
            self.assertEqual([d["draw"] for d in truth["draws_never_detected"]], list(range(truth["draw"])), seed)
            for d in truth["draws_never_detected"]:
                again = contamination._draw(self.history, "%s.%d" % (seed, d["draw"]))
                self.assertIsNone(again["alarm_at"])
                self.assertFalse([p for p in again["positives"] if p["email_at"]])
                self.assertEqual((d["machine"], d["start"], d["removed_at"]),
                                 (again["cause"]["machine"], again["cause"]["start"], again["cause"]["removed_at"]))
                self.assertEqual(d["contaminated_lots"], len(again["contaminated"]))
                self.assertEqual(d["still_there_at_the_end_of_the_history"], d["removed_at"] is None)
                self.assertGreater(d["days_there"], 0)
                self.assertTrue({"exposed_lots", "contact_swabs_taken_while_there", "pack_samples_of_contaminated_lots",
                                 "packs_in_contaminated_lots", "packs_left_the_dairy", "removed_by",
                                 "positives_due_after_the_end_of_the_history"} <= set(d))
                self.assertLessEqual(d["packs_left_the_dairy"], d["packs_in_contaminated_lots"])
            seen = truth["detection"]
            self.assertGreater(seen["days_from_start_to_alarm"], seen["days_from_start_to_first_positive_sample"])
            self.assertGreaterEqual(seen["contact_swabs_taken_while_there"] + seen["pack_samples_of_contaminated_lots"], 1)
        summary = batch.summarise(rows, {seed: {"truth": truth} for seed, truth in truths.items()})
        seen = summary["detection"]
        first = seen["first_cause_of_each_history"]
        missed_first = sorted(seed for seed, t in truths.items() if t["draw"])
        self.assertEqual((first["causes"], first["detected"], first["never_detected"], first["seeds_never_detected"]),
                         (20, 20 - len(missed_first), len(missed_first), missed_first))
        self.assertEqual(seen["every_cause_drawn"], {"causes": 20 + unseen, "detected": 20, "never_detected": unseen})
        self.assertEqual((seen["never_detected"]["causes"], len(seen["causes_never_detected"])), (unseen, unseen))
        self.assertEqual(seen["never_detected_first_causes_only"]["causes"], len(missed_first))
        self.assertEqual(contamination.hours_between("2026-10-04T10:30", "2026-10-07T08:15"), 69.8)
        self.assertEqual(sum(seen["never_detected"]["how_it_ended"].values()), unseen)
        self.assertEqual(sorted({d["seed"] for d in seen["causes_never_detected"]}), missed_first)
        self.assertEqual(seen["detected"]["days_from_cause_start_to_alarm"]["n"], 20)
        self.assertEqual(sum(seen["detected"]["first_positive"].values()), 20)
        self.assertEqual(summary["draws_never_detected"], unseen)
        # A history in which every draw goes unseen is a case of the batch, reported as such.
        silent = runner.row(99, dict(truths[5], alarm_at=None, positives_sent=[]), [], none, {})
        with_silent = batch.summarise(rows + [silent])
        self.assertEqual((with_silent["cases"], with_silent["cases_with_no_alarm_after_every_draw"]), (21, [99]))
        self.assertEqual(with_silent["outcomes"]["no alarm"], 1)
        # An alarm that opens no case has an empty list: every contaminated lot is missed, and it is counted.
        truth = next(t for t in truths.values() if t["truth_lots"])
        seed = truth["seed"]
        mail = {"at": truth["alarm_at"], "sample_id": truth["positives_sent"][0], "case": None, "list_at": None,
                "intake_seconds": 0.2, "cases": 0, "affected": [], "uncertain": [], "suspect": [], "scopes": []}
        result = compare.compare(truth["truth_lots"], [mail])
        result["steps"][0]["missed_why"] = [compare.explain(lot, {"route": "x", "t_start": "y"}, truth["cause"], [])
                                            for lot in result["steps"][0]["missed"]]
        line = runner.row(seed, truth, [mail], result, {})
        self.assertEqual((line["outcome"], line["lots_missed"], line["list_lots"]),
                         ("no case opened", len(truth["truth_lots"]), 0))
        both = batch.summarise([line], {seed: {"row": line, "head": 0, "steps": result["steps"], "lists": [mail],
                                               "truth": truth}})
        self.assertEqual((both["alarms_that_opened_no_case"], both["lots_missed"]["lots_missed"]),
                         ([seed], len(truth["truth_lots"])))
        self.assertEqual(both["lots_missed"]["by_reason"], {"no_case": len(truth["truth_lots"])})
        # The two kinds of alarm are reported apart, and together they hold every case and every missed lot.
        split = both["by_first_positive"]
        self.assertEqual(set(split), {"contact swab", "finished pack"})
        self.assertEqual(sum(k["cases"] for k in split.values()), 1)
        self.assertEqual(sum(k["lots_missed"] for k in split.values()), len(truth["truth_lots"]))

    def test_11_why_a_lot_is_missed_and_what_recalled_for_nothing_holds(self):
        cause = {"machine": "SL-3", "start": "2026-10-03T09:00", "removed_at": "2026-10-06T00:10",
                 "cleans_survived": [{"clean_id": "C-DEEP", "clean_type": "deep", "t_end": "2026-10-04T00:10"}]}
        runs = {
            "A1": {"machine": "SL-3", "t_start": "2026-10-02T06:00", "t_end": "2026-10-02T14:00"},   # before the cause
            "A2": {"machine": "SL-3", "t_start": "2026-10-03T06:00", "t_end": "2026-10-03T14:00"},   # exposed, contaminated
            "A3": {"machine": "SL-3", "t_start": "2026-10-04T06:00", "t_end": "2026-10-04T14:00"},   # exposed, clean by the dice
            "A4": {"machine": "SL-3", "t_start": "2026-10-05T06:00", "t_end": "2026-10-05T14:00"},   # exposed, contaminated
            "A5": {"machine": "SL-3", "t_start": "2026-10-06T06:00", "t_end": "2026-10-06T14:00"},   # after it was removed
            "G1": {"machine": "GR-5", "t_start": "2026-10-02T06:20", "t_end": "2026-10-02T14:00"},
            "G2": {"machine": "GR-5", "t_start": "2026-10-03T06:20", "t_end": "2026-10-03T14:00"},   # offcuts of A2
            "G4": {"machine": "GR-5", "t_start": "2026-10-05T06:20", "t_end": "2026-10-05T14:00"},
        }
        truth, exposed, alarm = ["A2", "A4", "G2"], ["A2", "A3", "A4"], "2026-10-07T08:00"
        n = compare.numbers(truth, ["A1", "A3", "A4", "A5", "G1", "G4"], [], [], runs, alarm, cause, exposed)
        self.assertEqual((n["list_lots"], n["lots_missed"], n["missed"]), (6, 2, ["A2", "G2"]))
        self.assertEqual((n["recalled_for_nothing"], n["recalled_for_nothing_exposed"],
                          n["recalled_for_nothing_never_exposed"]), (5, 1, 4))
        self.assertEqual((n["share_recalled_for_nothing"], n["share_never_exposed"]), (round(5 / 6, 4), round(4 / 6, 4)))
        self.assertEqual(n["exposed_not_listed"], 1)                     # A2: exposed, contaminated, not listed
        self.assertEqual(n["for_nothing_kinds"], {
            "same_machine_before_the_cause": 1, "same_machine_exposed_left_clean_by_the_dice": 1,
            "same_machine_after_the_cause_was_removed": 1, "other_machine_before_the_cause": 1,
            "other_machine_since_the_cause": 1})
        self.assertEqual(sum(n["for_nothing_kinds"].values()), n["recalled_for_nothing"])
        # The reasons, read from what the rule stored. A window that starts at a clean the cause survived:
        window = {"machine": "SL-3", "from": "2026-10-04T00:10", "to": alarm, "clean_id": "C-DEEP"}
        scope = {"case": "CASE/S1", "phase": "machine", "windows": [window], "groups": {
            "A2": ["clear", "No alarm-machine or recorded offcut tie in the verified-clean window"],
            "G2": ["clear", "Offcut record names only clear lots"],
            "A4": ["affected", "Ran on SL-3 after its last verified deep clean"],
            "G4": ["affected", "Offcut record names affected lots"],
            "A3": ["uncertain", "Offcut record missing; made on a grater line"]}}
        entry = {"A2": {"route": "contact with SL-3", "t_start": runs["A2"]["t_start"]},
                 "G2": {"route": "offcuts of A2", "t_start": runs["G2"]["t_start"]},
                 "A4": {"route": "contact with SL-3", "t_start": runs["A4"]["t_start"]}}
        why = compare.explain("A2", entry["A2"], cause, [scope], ["A2", "G2"])
        self.assertEqual(why["reason"], "before_the_window_start")
        self.assertIn("C-DEEP", why["reason_text"])
        self.assertIn("survived that clean", why["reason_text"])
        self.assertEqual(why["rule"][0]["group"], "clear")
        self.assertEqual(compare.explain("G2", entry["G2"], cause, [scope], ["A2", "G2"])["reason"],
                         "offcut_route_source_missed")
        self.assertEqual(compare.explain("G2", entry["G2"], cause, [scope], ["G2"])["reason"], "offcut_route")
        # A pack alarm: the lots tied to the named lot are held as suspect, not listed.
        pack = dict(scope, phase="pack_first", groups={"A2": ["suspect", "Production records tie this lot"]})
        self.assertEqual(compare.explain("A2", entry["A2"], cause, [pack])["reason"], "held_as_suspect")
        # The rule looked at another machine; and a lot inside the window that is still not listed.
        other = dict(scope, windows=[dict(window, machine="GR-5")])
        self.assertEqual(compare.explain("A2", entry["A2"], cause, [other])["reason"], "other_machine")
        # A positive pack of a grated lot: the rule looks at the grater, not forward on the slicer that fed it.
        grated = dict(other, phase="pack_first", groups={
            "A2": ["clear", "No shared slicer, make-lot or recorded offcuts with the positive lot"]})
        why = compare.explain("A2", entry["A2"], cause, [grated])
        self.assertEqual(why["reason"], "other_machine")
        self.assertIn("finished pack made on GR-5", why["reason_text"])
        self.assertIn("No shared slicer", why["reason_text"])
        self.assertEqual(compare.explain("A4", entry["A4"], cause, [dict(scope, groups={})])["reason"], "other")
        self.assertEqual(compare.explain("A2", entry["A2"], cause, [])["reason"], "no_case")
        # The list by the rule's own reason, with how many of each were contaminated.
        self.assertEqual(compare.by_rule_reason(["A3", "A4", "G4"], [scope], truth), {
            "grated from the offcuts of a listed lot (offcut sheet)": {"lots": 1, "contaminated": 0},
            "grated with no offcut sheet, inside the feeding window (uncertain)": {"lots": 1, "contaminated": 0},
            "ran on the alarm machine after its last verified deep clean": {"lots": 1, "contaminated": 1}})

    def test_12_the_case_folder_holds_nothing_of_the_truth(self):
        # The twin is pointed at the case folder only. The truth, the result and the log (it ends with the
        # result row: the cause, the size of the truth) are beside it, never inside.
        at = runner.places(OUT / "batch", 3)
        for key in ("truth", "result", "log"):
            self.assertNotIn(at["case"], at[key].parents, key)
            self.assertNotEqual(at["case"], at[key])
        self.assertEqual(at["progress"].parent, at["case"])              # the times of the case, nothing else
        source = (PACKAGE / "runner.py").read_text(encoding="utf-8") + (PACKAGE / "run.py").read_text(encoding="utf-8")
        self.assertNotIn("case.log", source)
        # The spread is never one average alone: lowest, quartiles, median, highest.
        self.assertEqual(batch._five([4, 1, 3, 2, 5]), {"n": 5, "min": 1, "q1": 2.0, "median": 3.0, "q3": 4.0,
                                                         "max": 5, "mean": 3.0})
        self.assertEqual(batch._five([7])["q1"], 7)
        self.assertIsNone(batch._five([None]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
