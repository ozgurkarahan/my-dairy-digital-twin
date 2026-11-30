"""The agents on the mock recalls (#45): the scoring of saved records against the truth. No model, no server.

1. Lot Scoping: fixed records in (findings kept and dropped, lots named on and off the rule's list, a
   proposal), the expected row out: lots named on the list, held as suspect, off it (contaminated or not),
   the rule's misses it named.
2. Root-Cause: the rank of the first hypothesis that names the cause's machine (and, stricter, the machine
   with a harbourage word), among the raw hypotheses and among those the Supervisor kept; the clean the
   cause started after and a deep clean it survived before the alarm; the
   alarm's kind and whether it points at the machine (a pack grated from offcuts does not).
3. Failures and the truth's marker: a failed record and a run with no record are rows with their reason;
   a record that holds the truth's marker says so; the summary counts attempts, the latest row per agent and
   the ranks by alarm kind.
4. The packages stay apart: backend/mock_recalls imports nothing of this package, the agents know nothing of
   mock recalls, and the driver hands the Supervisor no file of the truth.
"""
import ast
import json
from pathlib import Path
import sys
import unittest

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from backend.mock_recalls_agents import run as driver, scores  # noqa: E402

MARKER = "MOCK-RECALL-TRUTH-abc123"


def record(agent, findings, answer, refused=(), status="completed", calls=3):
    return {"run": "agents-0007", "as_of": "2026-10-12T08:24", "agent_run": {
        "agent_run_id": "AR-%s-CASE-S-1-1" % agent, "agent": agent, "case_id": "CASE-S-1", "status": status,
        "wall_seconds": 120.5, "input_tokens": 90000, "output_tokens": 2500, "answer": answer,
        "prompt": "Case CASE-S-1 in run agents-0007.", "refused": list(refused), "findings": findings,
        "tool_calls": [{"seq": n, "tool": "twin_scope", "args": {}, "answer": "..."} for n in range(1, calls + 1)]}}


def truth(**cause):
    base = {"machine": "SL-3", "line": "LN-3", "start": "2026-10-04T14:27", "start_event": "after a short clean",
            "start_record": "2026-10-04/SL-3/short", "removed_at": None,
            "cleans_survived": [{"clean_id": "2026-10-05/SL-3/daily_full", "clean_type": "daily_full",
                                 "t_end": "2026-10-05T23:30"},
                                {"clean_id": "2026-10-06/SL-3/deep", "clean_type": "deep", "t_end": "2026-10-06T04:00"},
                                {"clean_id": "2026-10-20/SL-3/deep", "clean_type": "deep", "t_end": "2026-10-20T06:00"}]}
    base.update(cause)
    return {"marker": MARKER, "cause": base, "alarm_at": "2026-10-09T08:25",
            "truth_lots": ["L1", "L2", "L3", "L4"],
            "contaminated": [{"lot_id": "L1", "route": "contact with SL-3"}, {"lot_id": "L2", "route": "contact with SL-3"},
                             {"lot_id": "L3", "route": "contact with SL-3"}, {"lot_id": "G1", "route": "offcuts of L1"},
                             {"lot_id": "L4", "route": "contact with SL-3"}],
            "positives_sent": ["S-9"],
            "positives": [{"sample_id": "S-9", "sample_type": "swab", "equipment_id": "SL-3", "lot_id": None}]}


ALARM = {"listed": ["L1", "L2", "L8", "L9"], "suspect": ["L3", "L7"]}


class MockRecallAgents(unittest.TestCase):
    def test_1_lot_scoping_row(self):
        raw = {"findings": [
            {"kind": "finding", "title": "Window", "text": "t", "lots": ["L1", "L3", "L5"], "evidence": [], "proposed_change": None},
            {"kind": "proposal", "title": "Widen", "text": "t", "lots": ["L4", "L6"], "evidence": [], "proposed_change": "x"},
            {"kind": "finding", "title": "Dropped", "text": "t", "lots": ["L4"], "evidence": [], "proposed_change": None},
            {"kind": "finding", "title": SCORES_SUMMARY, "text": "t", "lots": [], "evidence": [], "proposed_change": None}]}
        kept = [{"kind": "finding", "title": "Window", "text": "t", "lots": ["L1", "L3"], "evidence": []},
                {"kind": "proposal", "title": "Widen", "text": "t", "lots": ["L4", "L6"], "evidence": []},
                {"kind": "finding", "title": SCORES_SUMMARY, "text": "t", "lots": [], "evidence": []}]
        refused = [{"finding": "Window", "lot": "L5", "reason": "lot is in no tool answer the finding cites"},
                   {"finding": "Dropped", "reason": "finding dropped: time(s) not in the tool answers"},
                   {"tool": "twin_trace", "seq": 2, "reason": "The answer (400000 characters) was not given"}]
        row = scores.score(record("lot-scoping", kept, json.dumps(raw), refused), ALARM, truth(), 7, 1, 0)
        expected = {
            "seed": 7, "agent": "lot-scoping", "attempt": 1, "exit_code": 0, "status": "completed", "seconds": 120.5,
            "tokens_in": 90000, "tokens_out": 2500, "readings": 3, "readings_withheld": 1, "raw": 4, "kept": 3,
            "dropped": 1, "supervisor_refusals": 2, "lots_dropped": 1, "truth_seen": False, "failure": None,
            "alarm_kind": "swab", "rule_list_lots": 4, "rule_suspect_lots": 2, "truth_lots": 4,
            "rule_missed": 2, "rule_missed_held_as_suspect": 1, "rule_missed_nowhere": 1,
            "named_lots": 4, "named_on_list": 1, "named_suspect": 1, "named_off_list": 3,
            "named_off_list_contaminated": 2, "named_off_list_clean": 1, "missed_named": 2, "missed_nowhere_named": 1,
            "proposals_raw": 1, "proposals_kept": 1, "named": "L1 L3 L4 L6", "missed": "L3 L4",
            "titles_kept": "Window | Widen | " + SCORES_SUMMARY}
        self.assertEqual({k: row.get(k) for k in expected}, expected)
        self.assertEqual(set(row) - {"agent_run_id", "case_id"}, set(scores.RUN_FIELDS + scores.LOT_FIELDS) - {"agent_run_id", "case_id"})

    def test_2_root_cause_row(self):
        raw = {"hypotheses": [
            {"hypothesis": "Drain in hall 2", "text": "Earlier finding in a drain."},
            {"hypothesis": "Short clean on slicer", "text": "The short clean 2026-10-04/SL-3/short on SL-3 was cut."},
            {"hypothesis": "Harbourage on SL-3 surviving cleans", "text": "SL-31 is no machine; SL-3 is."}],
            "checked": [], "not_checked": []}
        kept = [{"kind": "finding", "title": "Likely cause 1 (confidence: medium): Short clean on slicer",
                 "text": "The short clean 2026-10-04/SL-3/short on SL-3 was cut.", "lots": [],
                 "evidence": [{"seq": 2, "record": "2026-10-04/SL-3/short: 12 minutes"}]},
                {"kind": "finding", "title": "Possible cause 2 (confidence: low): Harbourage on SL-3 surviving cleans",
                 "text": "x", "lots": [], "evidence": [{"seq": 3, "record": "2026-10-06/SL-3/deep: done"}]},
                {"kind": "finding", "title": "Checked and not checked", "text": "Checked: x", "lots": [], "evidence": []}]
        refused = [{"finding": "hypothesis 1: Drain in hall 2", "reason": "hypothesis dropped: 2026-10-01 not cited"}]
        row = scores.score(record("root-cause", kept, json.dumps(raw), refused), ALARM, truth(), 7, 1, 0)
        expected = {"raw": 3, "kept": 2, "dropped": 1, "supervisor_refusals": 1, "alarm_kind": "swab",
                    "cause_machine": "SL-3", "trigger_on_cause_machine": True, "machine_rank_raw": 2,
                    "machine_rank_kept": 1, "harbourage_rank_raw": 3, "harbourage_rank_kept": 2,
                    "top_kept_cause_words": False, "start_record_named": True, "survived_deep_clean_named": True}
        self.assertEqual({k: row.get(k) for k in expected}, expected)
        # Machine ids are whole words: SL-31 is not SL-3. A clean survived after the alarm does not count.
        self.assertFalse(scores.names("SL-3", "SL-31 and SL-30"))
        self.assertTrue(scores.names("SL-3", "on 2026-10-04/SL-3/short"))
        # Naming a daily clean the cause survived counts for nothing: only a deep clean before the alarm does.
        daily = truth(cleans_survived=[{"clean_id": "2026-10-05/SL-3/daily_full", "clean_type": "daily_full",
                                        "t_end": "2026-10-05T23:30"}])
        self.assertIsNone(scores.score(record("root-cause", kept, json.dumps(raw)), ALARM, daily, 7, 1)["survived_deep_clean_named"])
        late = truth(cleans_survived=[{"clean_id": "2026-10-20/SL-3/deep", "clean_type": "deep", "t_end": "2026-10-20T06:00"}],
                     start_event="no visible event", start_record="L1")
        row = scores.score(record("root-cause", kept, json.dumps(raw), refused), ALARM, late, 7, 1, 0)
        self.assertIsNone(row["survived_deep_clean_named"])
        self.assertIsNone(row["start_record_named"])
        # A finished pack grated from the offcuts of a slicer's lot does not point at the slicer.
        pack = truth()
        pack["positives"] = [{"sample_id": "S-9", "sample_type": "product", "equipment_id": None, "lot_id": "G1"}]
        self.assertEqual(scores.alarm_kind(pack), ("pack", False))
        pack["positives"][0]["lot_id"] = "L2"
        self.assertEqual(scores.alarm_kind(pack), ("pack", True))
        none = scores.score(record("root-cause", [], json.dumps({"hypotheses": []})), ALARM, truth(), 7, 1)
        self.assertEqual((none["raw"], none["kept"], none["machine_rank_raw"], none["machine_rank_kept"],
                          none["top_kept_cause_words"]), (0, 0, None, None, False))

    def test_3_failures_marker_and_summary(self):
        failed = scores.score(record("lot-scoping", [], "Run failed: model timeout", status="failed", calls=0),
                              ALARM, truth(), 7, 1, 1)
        self.assertEqual((failed["status"], failed["raw"], failed["kept"], failed["dropped"], failed["readings"]),
                         ("failed", None, None, None, 0))
        self.assertTrue(failed["failure"].startswith("Run failed"))
        seen = record("root-cause", [], json.dumps({"hypotheses": []}))
        seen["agent_run"]["tool_calls"][0]["answer"] = "... %s ..." % MARKER
        self.assertTrue(scores.score(seen, ALARM, truth(), 7, 1)["truth_seen"])
        gone = scores.no_record_row(8, "root-cause", 2, 2, "NOT IN THE LEDGER: stopped")
        self.assertEqual((gone["status"], gone["attempt"], gone["kept"]), ("no record", 2, None))
        rows = [dict(failed, latest=False),
                dict(scores.score(record("lot-scoping", [], json.dumps({"findings": []})), ALARM, truth(), 7, 2), latest=True),
                dict(scores.score(seen, ALARM, truth(), 7, 1), latest=True)]
        s = driver.summary(rows, [7])
        self.assertEqual((s["attempts"], s["failed_attempts"], s["seeds_with_rows"]), (3, 1, 1))
        lot, cause = s["agents"]["lot-scoping"], s["agents"]["root-cause"]
        self.assertEqual((lot["cases"], lot["completed"], lot["swab"]["cases_with_a_miss"], lot["swab"]["missed_named"]),
                         (1, 1, 1, 0))
        self.assertEqual(lot["seconds"]["n"], 2)                    # every attempt's time counts, the failed one too
        self.assertEqual((cause["truth_seen"], cause["swab"]["machine_rank_kept"], cause["swab"]["no_hypothesis_kept"]),
                         (1, {"None": 1}, 1))

    def test_4_the_packages_stay_apart(self):
        def tops(path):
            found = set()
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Import):
                    found |= {a.name for a in node.names}
                elif isinstance(node, ast.ImportFrom) and node.module:
                    found.add(node.module)
            return found
        for path in (ROOT / "backend" / "mock_recalls").glob("*.py"):
            self.assertFalse([m for m in tops(path) if "mock_recalls_agents" in m], path.name)
        for path in list((ROOT / "agents").rglob("*.py")) + list((ROOT / "backend" / "twin").glob("*.py")):
            self.assertNotIn("mock_recalls", path.read_text(encoding="utf-8", errors="replace"), path)
        # What the driver gives the Supervisor: the server, the run, the agent, the case and the records folder.
        source = (ROOT / "backend" / "mock_recalls_agents" / "run.py").read_text(encoding="utf-8")
        call = source[source.index('"agents.twin_agents.supervisor"'):source.index("started = time.time()")]
        self.assertNotIn("truth", call)
        at = driver.places(ROOT / "tests" / "_out" / "e45", 7)
        for key in ("runs", "records", "alarm", "case"):
            self.assertNotIn(at["truth"].parent, [at[key]] + list(at[key].parents), key)
        self.assertEqual(driver.exit_note(Path("x/AR-root-cause-CASE-1-1.json")).name, "EXIT-AR-root-cause-CASE-1-1.json")


SCORES_SUMMARY = scores.SUMMARY_TITLE

if __name__ == "__main__":
    unittest.main(verbosity=2)
