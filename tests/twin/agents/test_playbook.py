"""The Incident Supervisor's playbook (backend/twin/recall_procedure.json and
backend/twin/twin_playbook.py), tested from the plan's words (docs/plan-incident-supervisor.md:
"How a dairy does this" points 2 and 3, "The path, step by step" with its rules, waves 2b, 3 and 5,
"What the reviews changed") and from RP-01 §4 and §5 and AP-01 §3. Written by someone who did not
build the playbook. No server, no page, no model, no clock.

Run from the repository root:
    python -B -m unittest tests/twin/agents/test_playbook.py -v
"""
import copy
import datetime
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402  (prints a TIME line after each test)

ROOT = _support.ROOT
import twin_playbook as pb  # noqa: E402
import twin_procedures as tp  # noqa: E402

DEFINITION = ROOT / "backend" / "twin" / "recall_procedure.json"
NT01 = ROOT / "procedures" / "NT-01-notification-templates.md"

PROC = pb.load()
INV = PROC["investigation"]
AGENT_STEP = {step["agent"]: step["id"] for step in INV}     # agent -> id of its investigation step
FIRST, SCOPING, ROOT_CAUSE = (AGENT_STEP["regulatory-notification"], AGENT_STEP["lot-scoping"],
                              AGENT_STEP["root-cause"])
PLAN = next(s["id"] for s in PROC["steps"] if s["kind"] == "plan_actions")
REG, COORD = "regulatory-notification", "recall-coordination"
AT = "2026-11-03T15:00"


# ----------------------------------------------------------------------------- building a state
class Story:
    """A state, built by hand the way the ledger would write it: every row gets the next `order`."""

    def __init__(self, left_dairy=True, opened_by="mail"):
        self.n = 0
        self.runs_made = 0
        self.d = {"case": {"case_id": "CASE/S-26-1159", "opened_at": AT, "opened_by": opened_by,
                           "left_dairy": left_dairy},
                  "start": None, "signatures": [], "approvals": [], "runs": [], "log": [],
                  "chains_in_run": 0}

    def _o(self):
        self.n += 1
        return self.n

    def state(self):
        return copy.deepcopy(self.d)

    # the person's confirmation and the chain
    def start(self):
        self.d["start"] = {"at": AT, "order": self._o()}
        return self

    def chain(self):
        self.d["log"].append({"event": "chain_started", "step": None, "agent": None,
                              "signature": None, "at": AT, "order": self._o()})
        self.d["chains_in_run"] += 1
        return self

    def end_chain(self):
        self.d["log"].append({"event": "chain_ended", "step": None, "agent": None,
                              "signature": None, "at": AT, "order": self._o()})
        return self

    def _row(self, event, step, agent, sig):
        self.d["log"].append({"event": event, "step": step, "agent": agent, "signature": sig,
                              "at": AT, "order": self._o()})

    def begin(self, step, agent, sig=None):
        self._row("step_started", step, agent, sig)
        return self

    def run(self, agent, purpose, drafts=None, sig=None, status="completed"):
        self.runs_made += 1
        self.d["runs"].append({"id": "AR-%s-%d" % (agent, self.runs_made), "agent": agent,
                               "status": status, "at": AT, "order": self._o(), "purpose": purpose,
                               "signature": sig, "drafts": drafts or {}})
        return self

    def end(self, step, agent, sig=None, drafts=None, purpose=None, record=True):
        """The step ends well: the run is recorded (unless record=False), then the log says so."""
        if purpose is None:
            purpose = ("after_signature" if sig else
                       "first_notice" if step == FIRST else "investigation")
        if record:
            self.run(agent, purpose, drafts, sig)
        self._row("step_ended", step, agent, sig)
        return self

    def fail(self, step, agent, sig=None, purpose=None, record=True):
        if purpose is None:
            purpose = ("after_signature" if sig else
                       "first_notice" if step == FIRST else "investigation")
        if record:
            self.run(agent, purpose, None, sig, status="failed")
        self._row("step_failed", step, agent, sig)
        return self

    def step(self, step, agent, sig=None, drafts=None):
        return self.begin(step, agent, sig).end(step, agent, sig, drafts)

    # the investigation
    def investigate(self, upto=3):
        """The first notice, Lot Scoping, Root-Cause, in a chain, each ended; `upto` of them."""
        self.chain()
        for i, sub in enumerate(INV[:upto]):
            if sub["id"] == FIRST and not self.d["case"]["left_dairy"]:
                continue
            drafts = {"first_notice": ["FN-1"]} if sub["id"] == FIRST else None
            self.step(sub["id"], sub["agent"], None, drafts)
        return self

    # signatures, approvals
    def sign(self, step="withdrawal", sid="sig-1", in_force=True):
        self.d["signatures"].append({"id": sid, "step": step, "at": AT, "in_force": in_force,
                                     "order": self._o()})
        return self

    def withdraw(self, sid):
        for sig in self.d["signatures"]:
            if sig["id"] == sid:
                sig["in_force"] = False
        return self

    def approve(self, kind, drafts, sig=None, name="Alex Example", role="QA manager"):
        self.d["approvals"].append({"kind": kind, "signature": sig, "at": AT, "name": name,
                                    "role": role, "drafts": list(drafts), "order": self._o()})
        return self

    def draft_after_signature(self, sig="sig-1", reg=None, coord=None):
        """The drafts of step 4.7 for a signature: `reg` and `coord` are dicts kind -> draft ids,
        or None when that agent is not run."""
        self.chain()
        if reg is not None:
            self.step(PLAN, REG, sig, reg)
        if coord is not None:
            self.step(PLAN, COORD, sig, coord)
        return self


WITHDRAWAL_DRAFTS = ({"authority_update": ["U1"], "customer_notices": ["C1", "C2"]},
                     {"customer_instructions": ["I1"]})


def signed_withdrawal(drafted=True):
    """The investigation done, a withdrawal signed, its drafts made (or not yet)."""
    s = Story().start().investigate().end_chain().sign("withdrawal")
    if drafted:
        s.draft_after_signature("sig-1", *WITHDRAWAL_DRAFTS)
    return s


def rows_of(result, signature):
    return {row["kind"]: row for row in result["planned"] if row["signature"] == signature}


# ------------------------------------------------------------------------------ the definition
def raw_definition():
    return json.loads(DEFINITION.read_text(encoding="utf-8"))


def walk_cites(node, where="file"):
    if isinstance(node, dict):
        if set(node) == {"doc", "section"}:
            yield where, node
        else:
            for key, value in node.items():
                yield from walk_cites(value, "%s.%s" % (where, key))
    elif isinstance(node, list):
        for i, value in enumerate(node):
            yield from walk_cites(value, "%s[%d]" % (where, i))


def ap01_rows():
    """AP-01 §3 as {first cell: third cell}, read here, not through the playbook."""
    rows = {}
    for line in tp.read_section("AP-01", "3")["text"].split("\n"):
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) >= 3:
                rows[cells[0]] = cells[2]
    return rows


AP_ROW_OF_KIND = {"first_notice": "First notice to the authority",
                  "authority_update": "Update to the authority",
                  "customer_notices": "Customer notices",
                  "consumer_notice": "Consumer notice",
                  "customer_instructions": "Customer instructions"}
ROLE_WORDS = {"qa_manager": "QA manager", "on_call_duty_manager": "on-call duty manager",
              "managing_director": "managing director", "logistics_lead": "logistics lead",
              "production_manager": "production manager",
              "laboratory_technician": "laboratory technician"}


class A_Definition(unittest.TestCase):

    def test_a01_load_accepts_the_real_file(self):
        loaded = pb.load()
        self.assertEqual(loaded["procedure"], "RP-01")
        self.assertEqual(len(loaded["steps"]), 9)

    def test_a02_every_citation_resolves_in_procedures(self):
        found = list(walk_cites(raw_definition()))
        self.assertGreater(len(found), 25, "steps, extra cites, actions and limits all cite")
        for where, cite in found:
            try:
                tp.read_section(cite["doc"], cite["section"])
            except tp.ProcedureError as fault:
                self.fail("%s cites %s §%s: %s" % (where, cite["doc"], cite["section"], fault))

    def test_a03_every_step_and_every_action_has_a_citation(self):
        data = raw_definition()
        for step in data["steps"] + data["investigation"]:
            self.assertIn("cite", step, step["id"])
            self.assertIn(step["cite"]["doc"], {d["number"] for d in data["documents"]})
        for kind, row in data["actions"]["kinds"].items():
            self.assertIn("doc", row["wording"], kind)
            self.assertIn("doc", row["approval"]["cite"], kind)

    def test_a04_document_versions_equal_the_masters(self):
        listed = raw_definition()["documents"]
        self.assertTrue(listed)
        for row in listed:
            self.assertEqual(row["version"], tp.read_doc(row["number"])["version"], row["number"])
        self.assertIn("RP-01", {row["number"] for row in listed})
        self.assertIn("AP-01", {row["number"] for row in listed})

    def test_a05_steps_are_the_nine_rows_of_the_path_in_order(self):
        steps = raw_definition()["steps"]
        self.assertEqual([s["id"] for s in steps], ["4.%d" % n for n in range(1, 10)])
        for step in steps:
            self.assertEqual(step["cite"], {"doc": "RP-01", "section": step["id"]})
        # who acts and with which mark, row by row (plan: "The path", column Who)
        wanted = [("agent", "~"), ("person", "!"), ("rule", "?"), ("agent", "~"), ("person", "!"),
                  ("person", "!"), ("rule", "?"), ("person", "!"), ("code", "=")]
        self.assertEqual([(s["who"], s["mark"]) for s in steps], wanted)

    def test_a06_investigation_order_is_first_notice_scoping_root_cause(self):
        order = [s["agent"] for s in raw_definition()["investigation"]]
        self.assertEqual(order, ["regulatory-notification", "lot-scoping", "root-cause"])
        for step in raw_definition()["investigation"]:
            self.assertEqual(step["cite"]["doc"], "RP-01")
            self.assertEqual(step["cite"]["section"], "4.4")

    def test_a07_actions_after_each_signed_step(self):
        after = raw_definition()["actions"]["after_signature"]
        self.assertEqual(after["withdrawal"],
                         ["authority_update", "customer_notices", "customer_instructions"])
        self.assertEqual(after["recall"], ["authority_update", "customer_notices",
                                           "consumer_notice", "customer_instructions"])
        self.assertTrue(after["hold"])
        for name, kinds in after.items():
            self.assertNotIn("first_notice", kinds, name + ": it has its own approval, not a signature")

    def test_a08_limits_are_6_steps_a_chain_and_12_chains_a_run(self):
        limits = raw_definition()["limits"]
        self.assertEqual((limits["steps_per_chain"], limits["chains_per_run"]), (6, 12))

    def test_a09_roles_of_each_kind_are_roles_ap01_names_for_it(self):
        data = raw_definition()
        rows = ap01_rows()
        for kind, label in AP_ROW_OF_KIND.items():
            cell = next((v for k, v in rows.items() if k.startswith(label)), None)
            self.assertIsNotNone(cell, "AP-01 §3 has no row for " + label)
            roles = data["actions"]["kinds"][kind]["approval"]["roles"]
            self.assertTrue(roles, kind)
            for role in roles:
                self.assertIn(ROLE_WORDS[role].lower(), cell.lower(), "%s: %s" % (kind, role))
        # the consumer notice: the managing director only (AP-01 §3, §4 RP-01 4.8)
        self.assertEqual(data["actions"]["kinds"]["consumer_notice"]["approval"]["roles"],
                         ["managing_director"])
        # the signature of the scope: the QA manager
        sign = next(s for s in data["steps"] if s["id"] == "4.6")
        self.assertEqual(sign["approval"]["roles"], ["qa_manager"])

    def test_a10_the_reconciliation_is_not_an_action(self):
        data = raw_definition()
        self.assertEqual(sorted(data["actions"]["kinds"]),
                         ["authority_update", "consumer_notice", "customer_instructions",
                          "customer_notices", "first_notice"])
        self.assertNotIn("reconcil", json.dumps(data["actions"]).lower())


# ---------------------------------------------------------------------------- the loader refuses
class B_Loader(unittest.TestCase):

    def refuse(self, change, *fragments, text=None, file_name=False):
        """Write a changed copy of the definition, load it, expect a PlaybookError whose sentence
        is one line and names each fragment."""
        data = raw_definition()
        if change is not None:
            change(data)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "recall_procedure.json"
            body = text(data) if text else json.dumps(data, ensure_ascii=False, indent=2)
            path.write_text(body, encoding="utf-8")
            with self.assertRaises(pb.PlaybookError) as caught:
                pb.load(path)
        sentence = str(caught.exception)
        self.assertTrue(sentence.strip())
        self.assertNotIn("\n", sentence)
        for fragment in fragments:
            self.assertIn(fragment, sentence)
        if file_name:
            self.assertIn("recall_procedure.json", sentence)

    def test_b01_unknown_key(self):
        self.refuse(lambda d: d.update(bogus=1), "bogus")
        self.refuse(lambda d: d["steps"][2].update(bogus=1), "bogus")
        self.refuse(lambda d: d["steps"][0]["cite"].update(bogus=1), "bogus")
        self.refuse(lambda d: d["limits"].update(bogus=1), "bogus")

    def test_b02_unknown_word_in_who(self):
        self.refuse(lambda d: d["steps"][0].update(who="robot"), "robot")

    def test_b03_unknown_word_in_mark(self):
        self.refuse(lambda d: d["steps"][0].update(mark="#"), "#")

    def test_b04_unknown_word_in_kind(self):
        self.refuse(lambda d: d["steps"][0].update(kind="magic"), "magic")

    def test_b05_unknown_word_in_agent(self):
        self.refuse(lambda d: d["investigation"][0].update(agent="nobody"), "nobody")

    def test_b06_unknown_word_in_action_kind(self):
        self.refuse(lambda d: d["actions"]["after_signature"]["withdrawal"].append("carrier_notice"),
                    "carrier_notice")
        self.refuse(lambda d: d["actions"]["kinds"].update(carrier_notice=d["actions"]["kinds"][
            "first_notice"]), "carrier_notice")

    def test_b07_unknown_word_in_condition(self):
        self.refuse(lambda d: d["steps"][0].update(skip_when=["when_it_rains"]), "when_it_rains")
        self.refuse(lambda d: d["investigation"][1].update(skip_when=["when_it_rains"]),
                    "when_it_rains")

    def test_b08_missing_key(self):
        self.refuse(lambda d: d["steps"][1].pop("title"), "title")
        self.refuse(lambda d: d.pop("limits"), "limits")
        self.refuse(lambda d: d["limits"].pop("chains_per_run"), "chains_per_run")
        self.refuse(lambda d: d["steps"][0]["cite"].pop("section"), "section")

    def test_b09_wrong_type(self):
        self.refuse(lambda d: d["steps"][0].update(title=5), "title")
        self.refuse(lambda d: d.update(steps={}), "steps")
        self.refuse(lambda d: d.update(documents="RP-01"), "documents")
        self.refuse(lambda d: d["investigation"][0].update(skip_when="x"), "skip_when")
        self.refuse(lambda d: d["steps"][0]["cite"].update(doc=5), "doc")

    def test_b10_duplicate_step_id(self):
        self.refuse(lambda d: d["steps"][1].update(id=d["steps"][0]["id"]), "4.1")
        self.refuse(lambda d: d["investigation"][1].update(id=d["investigation"][0]["id"]), "4.4a")

    def test_b11_citation_to_a_section_that_does_not_exist(self):
        self.refuse(lambda d: d["steps"][0]["cite"].update(section="99"), "99")
        self.refuse(lambda d: d["investigation"][0]["cite"].update(section="4.99"), "4.99")
        self.refuse(lambda d: d["actions"]["cite"].update(section="77"), "77")

    def test_b12_citation_to_a_document_that_does_not_exist(self):
        self.refuse(lambda d: d["steps"][0]["cite"].update(doc="ZZ-99"), "ZZ-99")

    def test_b13_document_version_that_differs_from_the_master(self):
        def change(d):
            d["documents"][0]["version"] += 1
        self.refuse(change, d_number())

    def test_b14_limits_that_are_not_positive_whole_numbers(self):
        for key in ("steps_per_chain", "chains_per_run"):
            for bad in (0, -1, 2.5, "6"):
                with self.subTest(key=key, value=bad):
                    self.refuse(lambda d, k=key, b=bad: d["limits"].update({k: b}), key)

    def test_b15_empty_investigation(self):
        self.refuse(lambda d: d.update(investigation=[]), "investigation")

    def test_b16_file_that_is_not_json(self):
        self.refuse(None, file_name=True, text=lambda d: "this is not json {")
        self.refuse(None, file_name=True, text=lambda d: "")

    def test_b17_second_top_level_object_or_trailing_junk(self):
        self.refuse(None, file_name=True, text=lambda d: json.dumps(d) + "\n{}")
        self.refuse(None, file_name=True, text=lambda d: json.dumps(d) + "\nxyz")
        self.refuse(None, file_name=True, text=lambda d: json.dumps(d) + "\n" + json.dumps(d))

    def test_b18_nothing_in_the_file_is_executed(self):
        bomb = "__import__('os').environ.__setitem__('PLAYBOOK_TEST_EXECUTED','1')"
        data = raw_definition()
        data["steps"][0]["title"] = bomb
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "recall_procedure.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            loaded = pb.load(path)
        self.assertEqual(loaded["steps"][0]["title"], bomb)
        self.assertNotIn("PLAYBOOK_TEST_EXECUTED", os.environ)


def d_number():
    return raw_definition()["documents"][0]["number"]


# ------------------------------------------------------------------------------------- the pin
class C_Pin(unittest.TestCase):

    def test_c01_pin_holds_number_definition_hash_and_documents(self):
        pinned = pb.pin(PROC)
        self.assertEqual(pinned["procedure"], "RP-01")
        text = DEFINITION.read_text(encoding="utf-8")
        self.assertEqual(pinned["definition_hash"], tp.doc_hash(text))
        masters = {row["number"]: row for row in tp.list_docs()}
        self.assertEqual({d["number"] for d in pinned["documents"]},
                         {d["number"] for d in raw_definition()["documents"]})
        for doc in pinned["documents"]:
            self.assertEqual(doc["version"], masters[doc["number"]]["version"])
            self.assertEqual(doc["hash"], masters[doc["number"]]["hash"])

    def test_c02_the_same_inputs_give_the_same_pin(self):
        self.assertEqual(pb.pin(pb.load()), pb.pin(pb.load()))

    def test_c03_one_character_changes_the_definitions_hash(self):
        text = DEFINITION.read_text(encoding="utf-8")
        changed = text.replace("Check the laboratory mail", "Check the laboratory mails", 1)
        self.assertNotEqual(changed, text)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "recall_procedure.json"
            path.write_text(changed, encoding="utf-8")
            other = pb.load(path)
        self.assertNotEqual(pb.pin(other)["definition_hash"], pb.pin(PROC)["definition_hash"])
        self.assertEqual(pb.pin(other)["documents"], pb.pin(PROC)["documents"])


# --------------------------------------------------------------------------------- the path
class D_Path(unittest.TestCase):

    def ask(self, story):
        return pb.next_step(PROC, story.state())

    def due_ids(self, result):
        return [d["step"] for d in result["due"]]

    # -- rows 2 and 3: nothing before the confirmation
    def test_d01_before_the_start_nothing_is_due_and_the_start_waits(self):
        result = self.ask(Story())
        self.assertEqual(result["due"], [])
        self.assertFalse(result["done"])
        self.assertEqual([w["kind"] for w in result["waits"]], ["start_investigation"])
        self.assertEqual(result["waits"][0]["doc"], "AP-01")
        self.assertIn("qa_manager", result["waits"][0]["roles"])
        self.assertTrue(result["reason"])

    def test_d02_after_the_confirmation_the_first_notice_is_due_first(self):
        result = self.ask(Story().start())
        self.assertEqual(result["due"][0]["step"], FIRST)
        self.assertEqual(result["due"][0]["agent"], "regulatory-notification")
        self.assertEqual(self.due_ids(result), [FIRST, SCOPING, ROOT_CAUSE])
        self.assertEqual(result["waits"] and [w["kind"] for w in result["waits"]], ["sign_scope"])

    def test_d03_one_at_a_time_while_a_step_runs_nothing_else_is_due(self):
        result = self.ask(Story().start().chain().begin(FIRST, REG))
        self.assertEqual(result["due"], [])
        self.assertTrue(result["chain"]["running"])
        result = self.ask(Story().start().chain().step(FIRST, REG, None, {"first_notice": ["F1"]})
                          .begin(SCOPING, "lot-scoping"))
        self.assertEqual(result["due"], [])

    def test_d04_the_order_is_first_notice_then_scoping_then_root_cause(self):
        s = Story().start().chain()
        self.assertEqual(self.ask(s)["due"][0]["step"], FIRST)
        s.step(FIRST, REG, None, {"first_notice": ["F1"]})
        self.assertEqual(self.ask(s)["due"][0]["step"], SCOPING)
        s.step(SCOPING, "lot-scoping")
        self.assertEqual(self.ask(s)["due"][0]["step"], ROOT_CAUSE)
        s.step(ROOT_CAUSE, "root-cause")
        result = self.ask(s)
        self.assertEqual(result["due"], [])
        self.assertIn("sign_scope", [w["kind"] for w in result["waits"]])

    def test_d05_first_notice_is_skipped_with_a_reason_when_no_lot_left_the_dairy(self):
        s = Story(left_dairy=False).start()
        result = self.ask(s)
        self.assertEqual(result["due"][0]["step"], SCOPING)
        skipped = {row["step"]: row for row in result["skipped"]}
        self.assertIn(FIRST, skipped)
        self.assertTrue(skipped[FIRST]["note"])
        self.assertEqual(skipped[FIRST]["condition"], "no_lot_left_dairy")
        rows = {r["id"]: r for r in pb.steps(PROC, s.state())}
        self.assertEqual(rows[FIRST]["state"], "skipped")
        self.assertTrue(rows[FIRST]["note"])

    # -- "a step counts as tried once the log says it started"
    def test_d06_a_started_step_is_not_due_again_in_the_chain_with_no_recorded_run(self):
        ended = Story().start().chain().begin(FIRST, REG)
        ended._row("step_ended", FIRST, REG, None)               # ended, no run in the ledger
        result = self.ask(ended)
        self.assertNotIn(FIRST, self.due_ids(result))
        self.assertEqual(result["due"][0]["step"], SCOPING)
        failed = Story().start().chain().begin(FIRST, REG)
        failed._row("step_failed", FIRST, REG, None)             # failed, no run in the ledger
        result = self.ask(failed)
        self.assertNotIn(FIRST, self.due_ids(result))
        self.assertEqual(result["due"][0]["step"], SCOPING)

    def test_d07_a_new_chain_may_try_a_failed_step_again(self):
        s = Story().start().chain().fail(FIRST, REG, record=False).end_chain()
        self.assertIn(FIRST, self.due_ids(self.ask(s)))

    # -- failures
    def test_d08_a_failed_step_does_not_block_the_next_and_is_not_due_again(self):
        s = Story().start().chain().step(FIRST, REG, None, {"first_notice": ["F1"]})
        s.begin(SCOPING, "lot-scoping").fail(SCOPING, "lot-scoping")
        result = self.ask(s)
        self.assertEqual(result["due"][0]["step"], ROOT_CAUSE)
        self.assertNotIn(SCOPING, self.due_ids(result))
        self.assertEqual([f["step"] for f in result["failed"]], [SCOPING])
        rows = {r["id"]: r for r in pb.steps(PROC, s.state())}
        self.assertEqual(rows[SCOPING]["state"], "failed")
        s.step(ROOT_CAUSE, "root-cause")
        result = self.ask(s)
        self.assertEqual(result["due"], [])
        self.assertIn("1 step failed", result["reason"])
        self.assertEqual(len(result["failed"]), 1)

    def test_d09_a_failed_agent_never_blocks_the_signature(self):
        s = Story().start().chain()
        s.begin(FIRST, REG).fail(FIRST, REG)
        s.begin(SCOPING, "lot-scoping").fail(SCOPING, "lot-scoping")
        s.begin(ROOT_CAUSE, "root-cause").fail(ROOT_CAUSE, "root-cause").end_chain()
        result = self.ask(s)
        self.assertIn("sign_scope", [w["kind"] for w in result["waits"]])
        self.assertEqual(len(result["failed"]), 3)

    def test_d10_the_signature_waits_from_the_moment_the_start_is_confirmed(self):
        for story in (Story().start(),                                   # nothing has run
                      Story().start().chain().begin(FIRST, REG)):       # an agent is running
            result = self.ask(story)
            self.assertIn("sign_scope", [w["kind"] for w in result["waits"]])
            wait = next(w for w in result["waits"] if w["kind"] == "sign_scope")
            self.assertEqual(wait["roles"], ["qa_manager"])

    # -- signed before the agents have finished
    def test_d11_a_signature_before_the_agents_finished_names_the_steps_not_ended(self):
        s = Story().start().chain().step(FIRST, REG, None, {"first_notice": ["F1"]})
        s.begin(SCOPING, "lot-scoping").sign("withdrawal")
        result = self.ask(s)
        self.assertIsNotNone(result["signed_before"])
        self.assertEqual(result["signed_before"]["signature"], "sig-1")
        self.assertEqual(result["signed_before"]["steps"], [SCOPING, ROOT_CAUSE])

    def test_d12_a_step_that_ends_after_the_signature_is_still_named(self):
        s = Story().start().chain().step(FIRST, REG, None, {"first_notice": ["F1"]})
        s.begin(SCOPING, "lot-scoping").sign("withdrawal")
        s.end(SCOPING, "lot-scoping").step(ROOT_CAUSE, "root-cause")
        result = self.ask(s)
        self.assertEqual(result["signed_before"]["steps"], [SCOPING, ROOT_CAUSE])

    def test_d13_a_signature_after_the_agents_finished_says_nothing(self):
        result = self.ask(signed_withdrawal(drafted=False))
        self.assertIsNone(result["signed_before"])

    # -- row 5
    def test_d14_the_first_notice_draft_waits_as_an_action_of_its_own(self):
        s = Story().start().chain().step(FIRST, REG, None, {"first_notice": ["F1"]})
        result = self.ask(s)
        waits = [w for w in result["waits"] if w["kind"] == "approve_action"]
        self.assertEqual([(w["action"], w["signature"]) for w in waits], [("first_notice", None)])
        self.assertEqual(waits[0]["roles"], ["qa_manager", "on_call_duty_manager"])
        rows = rows_of(result, None)
        self.assertEqual(rows["first_notice"]["state"], "drafts_ready")
        self.assertEqual(rows["first_notice"]["drafts"], ["F1"])
        self.assertEqual(self.due_ids(result)[:1], [SCOPING])        # the chain goes on meanwhile

    def test_d15_the_first_notice_approval_records_who_and_when(self):
        s = Story().start().investigate().approve("first_notice", ["FN-1"], None, "Sam", "QA manager")
        row = rows_of(self.ask(s), None)["first_notice"]
        self.assertEqual(row["state"], "approved")
        self.assertEqual((row["approved"]["name"], row["approved"]["role"], row["approved"]["at"]),
                         ("Sam", "QA manager", AT))

    # -- row 7: the planned actions
    def test_d16_after_a_withdrawal_the_actions_are_the_withdrawals_tied_to_it(self):
        s = signed_withdrawal(drafted=False)
        planned = [r for r in self.ask(s)["planned"] if r["signature"] == "sig-1"]
        self.assertEqual(sorted(r["kind"] for r in planned),
                         ["authority_update", "customer_instructions", "customer_notices"])
        self.assertEqual({r["signed_step"] for r in planned}, {"withdrawal"})

    def test_d17_after_a_recall_the_actions_are_the_recalls(self):
        s = Story().start().investigate().end_chain().sign("recall")
        planned = [r for r in self.ask(s)["planned"] if r["signature"] == "sig-1"]
        self.assertEqual(sorted(r["kind"] for r in planned),
                         ["authority_update", "consumer_notice", "customer_instructions",
                          "customer_notices"])

    def test_d18_after_a_hold_the_actions_are_what_the_file_gives_for_a_hold(self):
        s = Story().start().investigate().end_chain().sign("hold")
        planned = [r for r in self.ask(s)["planned"] if r["signature"] == "sig-1"]
        self.assertEqual(sorted(r["kind"] for r in planned),
                         sorted(PROC["actions"]["after_signature"]["hold"]))
        self.assertNotIn("customer_notices", [r["kind"] for r in planned])

    def test_d19_the_drafts_of_the_signed_actions_are_due_after_the_signature(self):
        s = signed_withdrawal(drafted=False)
        result = self.ask(s)
        self.assertEqual({d["agent"] for d in result["due"]}, {REG, COORD})
        self.assertEqual({d["signature"] for d in result["due"]}, {"sig-1"})

    def test_d20_the_drafting_of_a_hold_is_what_the_file_says(self):
        s = Story().start().investigate().end_chain().sign("hold")
        wanted = {PROC["actions"]["kinds"][k]["drafted_by"]
                  for k in PROC["actions"]["after_signature"]["hold"]}
        self.assertEqual({d["agent"] for d in self.ask(s)["due"]}, wanted)

    # -- the state of each planned action
    def test_d21_being_drafted_before_its_agent_has_run(self):
        rows = rows_of(self.ask(signed_withdrawal(drafted=False)), "sig-1")
        self.assertEqual({r["state"] for r in rows.values()}, {"being_drafted"})
        running = Story().start().investigate().end_chain().sign("withdrawal").chain()
        running.begin(PLAN, REG, "sig-1")
        rows = rows_of(self.ask(running), "sig-1")
        self.assertEqual(rows["authority_update"]["state"], "being_drafted")

    def test_d22_drafts_ready_after_the_agents_have_run(self):
        result = self.ask(signed_withdrawal())
        rows = rows_of(result, "sig-1")
        self.assertEqual({r["state"] for r in rows.values()}, {"drafts_ready"})
        self.assertEqual(rows["customer_notices"]["drafts"], ["C1", "C2"])
        self.assertEqual(rows["customer_instructions"]["drafts"], ["I1"])
        approving = [w["action"] for w in result["waits"] if w["kind"] == "approve_action"
                     and w["signature"] == "sig-1"]
        self.assertEqual(sorted(approving),
                         ["authority_update", "customer_instructions", "customer_notices"])

    def test_d23_approved_with_who_and_when_after_an_approval_of_those_drafts(self):
        s = signed_withdrawal().approve("customer_notices", ["C1", "C2"], "sig-1", "Kim", "QA manager")
        result = self.ask(s)
        row = rows_of(result, "sig-1")["customer_notices"]
        self.assertEqual(row["state"], "approved")
        self.assertEqual((row["approved"]["name"], row["approved"]["role"], row["approved"]["at"]),
                         ("Kim", "QA manager", AT))
        self.assertEqual(row["approved"]["drafts"], ["C1", "C2"])
        waiting = [w["action"] for w in result["waits"] if w["kind"] == "approve_action"]
        self.assertNotIn("customer_notices", waiting)
        self.assertIn("authority_update", waiting)

    def test_d24_an_agent_run_again_after_the_approval_reads_an_earlier_draft_approved(self):
        s = signed_withdrawal().approve("authority_update", ["U1"], "sig-1")
        s.chain().step(PLAN, REG, "sig-1", {"authority_update": ["U2"]})
        row = rows_of(self.ask(s), "sig-1")["authority_update"]
        self.assertEqual(row["state"], "earlier_draft_approved")
        self.assertEqual(row["drafts"], ["U2"])
        self.assertEqual(row["approved"]["drafts"], ["U1"])

    def test_d25_no_draft_for_a_kind_whose_draft_was_refused_or_never_made(self):
        # the agent ran and every draft of that kind was refused by the check
        s = Story().start().investigate().end_chain().sign("withdrawal")
        s.draft_after_signature("sig-1", {"authority_update": ["U1"]}, {})
        result = self.ask(s)
        rows = rows_of(result, "sig-1")
        self.assertEqual(rows["customer_notices"]["state"], "no_draft")
        self.assertEqual(rows["customer_instructions"]["state"], "no_draft")
        self.assertEqual(rows["authority_update"]["state"], "drafts_ready")
        waiting = [w["action"] for w in result["waits"] if w["kind"] == "approve_action"
                   and w["signature"] == "sig-1"]
        self.assertEqual(waiting, ["authority_update"])      # nothing without a draft can be approved
        # the agent failed
        f = Story().start().investigate().end_chain().sign("withdrawal").chain()
        f.fail(PLAN, REG, "sig-1")
        f.step(PLAN, COORD, "sig-1", {"customer_instructions": ["I1"]})
        rows = rows_of(self.ask(f), "sig-1")
        self.assertEqual(rows["authority_update"]["state"], "no_draft")
        self.assertEqual(rows["customer_notices"]["state"], "no_draft")

    # -- withdrawn
    def test_d26_when_the_list_changes_the_actions_read_no_longer_in_force(self):
        s = signed_withdrawal().approve("authority_update", ["U1"], "sig-1").withdraw("sig-1")
        result = self.ask(s)
        rows = rows_of(result, "sig-1")
        self.assertEqual({r["state"] for r in rows.values()}, {"no_longer_in_force"})
        self.assertEqual([w for w in result["waits"] if w["kind"] == "approve_action"
                          and w["signature"] == "sig-1"], [])
        self.assertEqual([d for d in result["due"] if d["signature"] == "sig-1"], [])

    def test_d27_after_the_list_changed_the_scope_waits_for_a_new_signature(self):
        s = signed_withdrawal().withdraw("sig-1")
        self.assertIn("sign_scope", [w["kind"] for w in self.ask(s)["waits"]])

    def test_d28_a_later_signature_replaces_the_first(self):
        s = signed_withdrawal().approve("customer_notices", ["C1", "C2"], "sig-1")
        s.withdraw("sig-1").sign("recall", "sig-2")
        result = self.ask(s)
        first = rows_of(result, "sig-1")
        second = rows_of(result, "sig-2")
        self.assertEqual({r["state"] for r in first.values()}, {"no_longer_in_force"})
        self.assertEqual(sorted(second), ["authority_update", "consumer_notice",
                                          "customer_instructions", "customer_notices"])
        self.assertEqual({r["state"] for r in second.values()}, {"being_drafted"})
        self.assertEqual({d["signature"] for d in result["due"]}, {"sig-2"})

    def test_d29_the_reconciliation_is_never_an_action(self):
        result = self.ask(signed_withdrawal())
        text = json.dumps(result).lower()
        self.assertNotIn("reconcil", text)
        for row in result["planned"]:
            self.assertIn(row["kind"], ("first_notice", "authority_update", "customer_notices",
                                        "consumer_notice", "customer_instructions"))

    # -- row 9: the end
    def test_d30_when_every_action_is_approved_nothing_is_due_nothing_waits_and_done(self):
        s = signed_withdrawal()
        s.approve("first_notice", ["FN-1"], None)
        s.approve("authority_update", ["U1"], "sig-1")
        s.approve("customer_notices", ["C1", "C2"], "sig-1")
        s.approve("customer_instructions", ["I1"], "sig-1")
        result = self.ask(s)
        self.assertEqual(result["due"], [])
        self.assertEqual(result["waits"], [])
        self.assertTrue(result["done"])
        rows = pb.steps(PROC, s.state())
        self.assertEqual(rows[-1]["id"], "4.9")
        self.assertEqual(rows[-1]["state"], "done")

    def test_d31_an_action_with_no_draft_does_not_keep_the_case_open(self):
        s = Story().start().investigate().end_chain().sign("withdrawal")
        s.draft_after_signature("sig-1", {"authority_update": ["U1"]}, {})
        s.approve("first_notice", ["FN-1"], None)
        s.approve("authority_update", ["U1"], "sig-1")
        result = self.ask(s)
        self.assertEqual((result["due"], result["waits"], result["done"]), ([], [], True))

    def test_d32_before_the_end_the_case_is_not_done(self):
        for s in (Story(), Story().start(), signed_withdrawal(), signed_withdrawal(False)):
            self.assertFalse(self.ask(s)["done"])

    # -- the limits
    def test_d33_a_chain_that_started_six_steps_gets_nothing_more_due(self):
        # one chain, six steps started; Root-Cause was never tried and is still due
        s2 = Story().start().chain()
        s2.step(FIRST, REG, None, {"first_notice": ["F1"]}).step(SCOPING, "lot-scoping")
        s2.sign("withdrawal", "sig-0")
        s2.step(PLAN, REG, "sig-0", {"authority_update": ["U0"]})
        s2.step(PLAN, COORD, "sig-0", {"customer_instructions": ["I0"]})
        s2.withdraw("sig-0").sign("withdrawal", "sig-1")
        s2.step(PLAN, REG, "sig-1", {"authority_update": ["U1"]})
        self.assertEqual(self.ask(s2)["chain"]["steps_started"], 5)
        self.assertIn(ROOT_CAUSE, self.due_ids(self.ask(s2)))
        s2.step(PLAN, COORD, "sig-1", {"customer_instructions": ["I1"]})
        result = self.ask(s2)
        self.assertEqual(result["chain"]["steps_started"], 6)
        self.assertEqual(result["due"], [])
        self.assertEqual(result["limit_reached"], "steps_per_chain")
        self.assertIn("6", result["reason"])
        self.assertFalse(result["done"])      # Root-Cause could still run in a new chain

    def test_d34_a_run_with_twelve_chains_gets_no_new_chain(self):
        s = Story().start()
        s.d["chains_in_run"] = 12
        result = self.ask(s)
        self.assertEqual(result["due"], [])
        self.assertEqual(result["limit_reached"], "chains_per_run")
        self.assertIn("12", result["reason"])
        s.d["chains_in_run"] = 11
        result = self.ask(s)
        self.assertEqual(result["due"][0]["step"], FIRST)
        self.assertIsNone(result["limit_reached"])

    # -- the order comes from the file
    def test_d35_two_investigation_steps_swapped_in_the_file_change_the_order(self):
        for swap, first in (((0, 1), SCOPING), ((1, 2), FIRST), ((0, 2), ROOT_CAUSE)):
            data = raw_definition()
            a, b = swap
            data["investigation"][a], data["investigation"][b] = (data["investigation"][b],
                                                                  data["investigation"][a])
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "recall_procedure.json"
                path.write_text(json.dumps(data), encoding="utf-8")
                swapped = pb.load(path)
            result = pb.next_step(swapped, Story().start().state())
            self.assertEqual(result["due"][0]["step"], first, swap)
            self.assertEqual([d["step"] for d in result["due"]],
                             [s["id"] for s in swapped["investigation"]])
            listed = [r["id"] for r in pb.steps(swapped, Story().start().state())
                      if r["id"].startswith("4.4")]
            self.assertEqual(listed, [s["id"] for s in swapped["investigation"]])

    # -- steps()
    def check_rows(self, rows):
        self.assertEqual([r["id"] for r in rows],
                         ["4.1", "4.2", "4.3", FIRST, SCOPING, ROOT_CAUSE, "4.5", "4.6", "4.7",
                          "4.8", "4.9"])
        by_id = {s["id"]: s for s in PROC["steps"] + PROC["investigation"]}
        for r in rows:
            for key in ("id", "mark", "title", "doc", "section", "state"):
                self.assertIn(key, r)
            self.assertIn(r["state"], pb.STEP_STATES)
            self.assertEqual((r["doc"], r["section"]),
                             (by_id[r["id"]]["cite"]["doc"], by_id[r["id"]]["cite"]["section"]))
            self.assertEqual(r["mark"], by_id[r["id"]]["mark"])
            self.assertEqual(r["title"], by_id[r["id"]]["title"])
        return {r["id"]: r["state"] for r in rows}

    def test_d36_steps_before_the_start(self):
        states = self.check_rows(pb.steps(PROC, Story().state()))
        self.assertEqual(states["4.3"], "waits_for_you")
        self.assertEqual({states[FIRST], states[SCOPING], states[ROOT_CAUSE]}, {"later"})
        self.assertEqual(states["4.9"], "later")

    def test_d37_steps_in_the_middle_of_the_investigation(self):
        s = Story().start().chain().step(FIRST, REG, None, {"first_notice": ["F1"]})
        s.begin(SCOPING, "lot-scoping")
        states = self.check_rows(pb.steps(PROC, s.state()))
        self.assertEqual(states["4.3"], "done")
        self.assertEqual(states[FIRST], "done")
        self.assertEqual(states[SCOPING], "running")
        self.assertEqual(states[ROOT_CAUSE], "next")        # the plan's own drawing: 4c "next" while 4b reads
        self.assertEqual(states["4.6"], "waits_for_you")
        self.assertEqual(states["4.5"], "waits_for_you")

    def test_d38_steps_after_the_signature(self):
        states = self.check_rows(pb.steps(PROC, signed_withdrawal(drafted=False).state()))
        self.assertEqual(states["4.6"], "done")
        self.assertEqual(states["4.7"], "next")
        self.assertEqual(states["4.9"], "later")
        states = self.check_rows(pb.steps(PROC, signed_withdrawal().state()))
        self.assertEqual(states["4.7"], "done")
        self.assertEqual(states["4.8"], "waits_for_you")

    def test_d39_steps_when_nothing_left_the_dairy_say_so(self):
        states = self.check_rows(pb.steps(PROC, Story(left_dairy=False).start().state()))
        self.assertEqual(states[FIRST], "skipped")
        self.assertEqual(states["4.5"], "skipped")

    # -- purity
    def test_d40_the_same_state_gives_the_same_answer_and_is_not_changed(self):
        for story in (Story(), Story().start().chain().begin(FIRST, REG), signed_withdrawal()):
            state = story.state()
            before = copy.deepcopy(state)
            first = pb.next_step(PROC, state)
            second = pb.next_step(PROC, state)
            self.assertEqual(first, second)
            self.assertEqual(state, before)
            self.assertEqual(pb.steps(PROC, state), pb.steps(PROC, state))
            self.assertEqual(state, before)

    def test_d41_no_call_reads_the_clock(self):
        class NoDateTime(datetime.datetime):
            @classmethod
            def now(cls, *a, **k):
                raise AssertionError("the playbook read the clock")
            utcnow = today = now

        def boom(*a, **k):
            raise AssertionError("the playbook read the clock")
        with mock.patch("time.time", boom), mock.patch("time.monotonic", boom), \
                mock.patch("time.perf_counter", boom), mock.patch("time.localtime", boom), \
                mock.patch("time.gmtime", boom), mock.patch("datetime.datetime", NoDateTime):
            for story in (Story().start(), signed_withdrawal()):
                state = story.state()
                pb.next_step(PROC, state)
                pb.steps(PROC, state)

    # -- a malformed state
    def test_d42_a_malformed_state_raises_state_error(self):
        good = signed_withdrawal().state()

        def broken():
            def drop(key):
                s = copy.deepcopy(good)
                del s[key]
                return s
            yield "no log", drop("log")
            yield "no case", drop("case")
            yield "no chains", drop("chains_in_run")
            s = copy.deepcopy(good); s["chains_in_run"] = "1"; yield "chains as text", s
            s = copy.deepcopy(good); s["signatures"] = {}; yield "signatures as object", s
            s = copy.deepcopy(good); s["case"]["opened_by"] = "phone"; yield "unknown opener", s
            s = copy.deepcopy(good); s["log"][0]["event"] = "dance"; yield "unknown event", s
            s = copy.deepcopy(good); s["runs"][0]["purpose"] = "whim"; yield "unknown purpose", s
            s = copy.deepcopy(good); s["signatures"][0]["step"] = "pardon"; yield "unknown step", s
            s = copy.deepcopy(good); s["signatures"][0]["in_force"] = "yes"; yield "in_force text", s
            s = copy.deepcopy(good); del s["runs"][0]["order"]; yield "run without order", s
            yield "none", None
            yield "list", []
        for name, state in broken():
            with self.subTest(name):
                with self.assertRaises(pb.StateError):
                    pb.next_step(PROC, state)
                with self.assertRaises(pb.StateError):
                    pb.steps(PROC, state)


# ------------------------------------------------------------------------------ draft_kind
def nt01_titles():
    """{block name: the title line}, read from NT-01's fenced blocks without the playbook."""
    text = NT01.read_text(encoding="utf-8").replace("\r\n", "\n")
    found = dict(re.findall(r"Wording `(TITLE_[A-Z_]+)`:\n\n```\n([^\n]*)\n```", text))
    return {name: line.replace("%s", "X1") for name, line in found.items()}


class E_DraftKind(unittest.TestCase):

    def test_e01_the_fixed_title_words_of_nt01_give_the_right_kind(self):
        titles = nt01_titles()
        wanted = {"TITLE_FIRST_NOTICE": "first_notice", "TITLE_UPDATE": "authority_update",
                  "TITLE_CUSTOMER_NOTICE": "customer_notices",
                  "TITLE_CONSUMER_NOTICE": "consumer_notice",
                  "TITLE_INSTRUCTION": "customer_instructions"}
        self.assertEqual(sorted(titles), sorted(wanted))
        for name, kind in wanted.items():
            with self.subTest(name):
                self.assertTrue(titles[name].startswith("Draft: "))
                self.assertEqual(pb.draft_kind(PROC, titles[name]), kind)

    def test_e02_an_unknown_title_gives_none(self):
        for title in ("Draft: Reminder to the authority", "Update to the authority", "", "x",
                      "Draft: ", None):
            with self.subTest(title):
                self.assertIsNone(pb.draft_kind(PROC, title))

    def test_e03_the_five_kinds_are_told_apart(self):
        kinds = [pb.draft_kind(PROC, t) for _, t in sorted(nt01_titles().items())]
        self.assertEqual(len(set(kinds)), 5)


if __name__ == "__main__":
    unittest.main()
