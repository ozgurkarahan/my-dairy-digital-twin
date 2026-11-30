"""Wave 5, task 5D and the shared list of 5A (issue #63), unit tests: no model, no server.

Written from docs/plan-incident-supervisor.md (Wave 5, rows 5A, 5D and 5E): "Every refusal carries `kind` and `what` (at
most 120 characters). The two draft agents take the title words from the shared list and the fixed wording from NT-01.
No check changes its verdict." and "The kinds of draft are told by the words the code, not the model, writes at the
start of each title; one list of those words, shared with the two agent modules."

    python -B tests/twin/agents/test_refusals_and_wording.py
"""
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend" / "twin"))
from agents.twin_agents import harness, recall_coordination as rc, regulatory_notification as rn  # noqa: E402
from agents.twin_agents import supervisor as sv, wording  # noqa: E402
import twin_playbook  # noqa: E402
import twin_procedures  # noqa: E402

SIGN = {"decided_at": "2026-11-03T15:00", "scope_version": "2026-11-03T14:30", "step": "recall"}
CUSTOMER = {"name": "Retail One", "customer_gln": "5790000000001"}
# One entry of each shape the harness, the Supervisor and the agent modules write, with the kind it must get.
SHAPES = [
    ({"tool": "shell", "args": {"cmd": "x"}, "reason": harness.REFUSAL}, "tool"),
    ({"permission": "write", "reason": harness.REFUSAL}, "tool"),
    ({"tool": "twin_trace", "seq": 4, "reason": "The answer (900000 characters) was not given to the agent"}, "large"),
    ({"runtime": "summary", "after_seq": 3, "reason": "the runtime summarised the conversation"}, "other"),
    ({"reason": "3 more refusals not kept"}, "other"),
    ({"answer_fault": "the answer is not JSON", "action": "asked once to send it again"}, "again"),
    ({"finding": "drafts", "action": "missing text", "reason": "the risk sentence is missing"}, "part"),
    ({"finding": "not checked: the cleaning sheet", "reason": "line dropped: no evidence"}, "line"),
    ({"finding": "checked: the swabs", "reason": "line dropped: SW-1 in no tool answer of this run"}, "line"),
    ({"finding": "Statement A", "reason": "finding dropped: it cites only the prompt"}, "refused"),
    ({"finding": "Draft: notice to customer X", "reason": "draft dropped: too long", "action": "finding dropped"}, "refused"),
    ({"finding": "Statement A", "lot": "L263023A", "reason": "lot is in no tool answer the finding cites"}, "lot"),
    ({"finding": "Statement B", "evidence": {"seq": 2, "record": "x"}, "reason": "evidence seq 2: not in it"}, "reference"),
    ({"finding": "match", "candidate": "S-26-1160", "reason": "candidate left out"}, "reference"),
    # wave 6 (issue #15): the second chance, what was asked and what came back (supervisor.apply_second)
    ({"second_chance": "corrected", "statement": 2, "statement_title": "Statement A", "first_reason": "x"}, "second"),
]


class Refusals(unittest.TestCase):
    def test_each_shape_gets_its_kind(self):
        for item, kind in SHAPES:
            with self.subTest(item=item):
                self.assertEqual(sv.refusal_kind(item), kind)
        self.assertEqual(set(k for _, k in SHAPES), set(sv.REFUSAL_KINDS))

    def test_every_refusal_of_a_record_carries_kind_and_what_of_at_most_120_characters(self):
        long_label = "Statement " + "very long words " * 20
        harness_result = {"tool_calls": [], "refused": [i for i, _ in SHAPES[:6]], "answer": ""}
        extra = [i for i, _ in SHAPES[6:]] + [{"finding": long_label, "reason": "finding dropped: x"}]
        record = sv.build_record("r", "2026-11-03T15:00", "AR-x", "lot-scoping", "CASE/S-26-1159", harness_result, [],
                                 extra_refused=extra)
        refused = record["refused"] if "refused" in record else record["agent_run"]["refused"]
        self.assertEqual(len(refused), len(SHAPES) + 1)
        for row in refused:
            with self.subTest(row=row):
                self.assertIn(row["kind"], sv.REFUSAL_KINDS)
                self.assertIsInstance(row["what"], str)
                self.assertTrue(0 < len(row["what"]) <= 120)
                self.assertNotIn("\n", row["what"])
        self.assertEqual(refused[-1]["what"], sv.one_line(long_label)[:120])

    def test_no_check_changes_its_verdict(self):
        # kind and what are added to each entry: every key the checks wrote keeps its value, no entry is added or
        # dropped, and the order stays; a kind already given (by a check that knows it) is kept.
        items = [dict(i) for i, _ in SHAPES] + [{"finding": "x", "reason": "y", "kind": "line"}]
        out = sv.with_kinds(items)
        self.assertEqual(len(out), len(items))
        for before, after in zip(items, out):
            self.assertEqual({k: v for k, v in after.items() if k not in ("kind", "what")},
                             {k: v for k, v in before.items() if k not in ("kind", "what")})
        self.assertEqual(out[-1]["kind"], "line")
        self.assertEqual(items[0].get("kind"), None, "with_kinds changed the entries it was given")

    def test_the_tool_refusal_is_the_harness_sentence(self):
        self.assertEqual(sv._TOOL_REFUSAL, harness.REFUSAL)


class Wording(unittest.TestCase):
    def test_the_agents_fixed_words_are_ntos_blocks(self):
        nt = twin_procedures.wordings("NT-01")
        self.assertEqual(rn.SUSPECT_MEANING, nt["SUSPECT_MEANING"])
        self.assertEqual(rn.CONSUMER_CONTACT, nt["CONSUMER_CONTACT"])
        self.assertEqual(rn.RISK_SENTENCES[0]["sentence"], nt["RISK_LISTERIA_MONOCYTOGENES"])
        self.assertEqual(rc.REPORT_BACK, nt["REPORT_BACK"])
        self.assertEqual(rc.SAMPLE_WORDS, {"swab_result": nt["SAMPLE_WORDS_SWAB"], "product_result": nt["SAMPLE_WORDS_PACK"]})
        self.assertEqual(wording.NT01, nt)

    def test_titles_follow_ntos_wording_and_begin_with_the_shared_list(self):
        procedure = twin_playbook.load()
        words = twin_playbook.title_words()
        self.assertEqual(words, {k: v["draft_title"] for k, v in procedure["actions"]["kinds"].items()})
        self.assertIs(wording.TITLE_WORDS, wording.TITLE_WORDS)
        made = {
            "first_notice": rn._title("authority", "CASE/S-26-1159", None),
            "authority_update": rn._title("authority", "CASE/S-26-1159", SIGN),
            "customer_notices": rn._title("customer", "CASE/S-26-1159", SIGN, CUSTOMER),
            "consumer_notice": rn._title("consumers", "CASE/S-26-1159", SIGN),
            "customer_instructions": wording.TITLES["customer_instructions"] % (
                "Retail One", "5790000000001", "CASE/S-26-1159", SIGN["decided_at"], SIGN["scope_version"]),
        }
        self.assertEqual(made["authority_update"], wording.NT01["TITLE_UPDATE"] % (
            "CASE/S-26-1159", "2026-11-03T15:00", "2026-11-03T14:30", "recall"))
        self.assertEqual(made["customer_notices"], wording.NT01["TITLE_CUSTOMER_NOTICE"] % (
            "Retail One", "5790000000001", "CASE/S-26-1159", "2026-11-03T15:00", "2026-11-03T14:30", "recall"))
        for kind, title in made.items():
            with self.subTest(kind=kind):
                self.assertTrue(title.startswith(words[kind]), title)
                self.assertEqual(twin_playbook.draft_kind(procedure, title), kind)

    def test_the_instruction_title_of_the_agent_module_is_the_wording(self):
        source = (ROOT / "agents" / "twin_agents" / "recall_coordination.py").read_text(encoding="utf-8")
        self.assertIn('TITLES["customer_instructions"]', source)
        self.assertNotIn('"Draft: instructions for', source)
        for name in ("regulatory_notification.py", "recall_coordination.py"):
            text = (ROOT / "agents" / "twin_agents" / name).read_text(encoding="utf-8")
            self.assertNotIn("For the sender:\\nTo:", text, name)

    def test_a_title_list_that_disagrees_is_refused(self):
        with self.assertRaisesRegex(RuntimeError, "does not begin with the words"):
            wording.check(dict(wording.TITLES, consumer_notice="Draft: public notice, case %s"), wording.TITLE_WORDS)

    def test_a_malformed_wording_block_is_refused(self):
        folder = Path(tempfile.mkdtemp())
        try:
            for path in (ROOT / "procedures").glob("*.md"):
                shutil.copy(path, folder / path.name)
            nt = next(folder.glob("NT-01-*.md"))
            text = nt.read_text(encoding="utf-8").replace("Wording `SENDER_LINE`:", "The sender's lines:", 1)
            nt.write_text(text, encoding="utf-8")
            with self.assertRaisesRegex(twin_procedures.ProcedureError, "has no line 'Wording `NAME`:'"):
                twin_procedures.wordings("NT-01", folder=folder)
        finally:
            shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
