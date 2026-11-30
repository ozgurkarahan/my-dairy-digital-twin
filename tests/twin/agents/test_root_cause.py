"""The Root-Cause agent without a model: the Supervisor's checks of its answer, and the ledger.

The tool answers are recorded ones (root_cause_calls.json, written by record_root_cause_calls.py from
a run holding alarm A): the brief scope, the cleans of slicer 3 from 28 October to the swab, the
alarms and findings, and the events of slicer 3 around the cut-short clean. The answers of "the
agent" are written here by hand, right ones and wrong ones.

The last class creates one run (history replay, about half a minute) under tests/_out/rootcause and
posts a checked record to the server it starts in this process on a free port.

Run from the repository root:
    python -B tests/run_all.py rootcause
"""
import copy
import gc
import http.client
import json
from pathlib import Path
import shutil
import sys
import threading
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402
if str(_support.ROOT) not in sys.path:
    sys.path.insert(0, str(_support.ROOT))

from agents.twin_agents import harness, lot_scoping, root_cause, supervisor as sv  # noqa: E402

CALLS = json.loads((Path(__file__).resolve().parent / "root_cause_calls.json").read_text(encoding="utf-8"))
SCOPE, CLEANS, ALARMS, EVENTS = 1, 2, 3, 4          # the seq of each recorded reading
CLEAN = "2026-10-31/SL-3/daily_full"
AT = "2026-11-03T15:00"
PROMPT = root_cause.build_prompt("g2-dev", AT, "CASE/S-26-1159", "S-26-1159")


def clean_evidence(**over):
    ev = {"seq": CLEANS, "tool": "twin_cleans", "record_id": CLEAN,
          "shows": "planned 60 minutes, actual 36; disinfect and final rinse not done and not signed"}
    ev.update(over)
    return ev


def hypothesis(**over):
    h = {"hypothesis": "The daily clean of slicer 3 the evening before the swab was cut short",
         "text": "The daily clean of 31 October ended at 2026-10-31T23:21 after 36 of 60 planned minutes. "
                 "The disinfect step and the final rinse are recorded as not done and carry no signature. "
                 "The blade was swabbed the next morning. This is a likely cause, not a proven one.",
         "confidence": "medium",
         "would_confirm": "The sanitation crew confirms the disinfectant was not applied that evening.",
         "would_refute": "The paper sheet shows the step was done and only the entry is missing.",
         "corrective_action": "Deep clean slicer 3 and swab it again before it runs.",
         "evidence": [clean_evidence()]}
    h.update(over)
    return h


def checked(**over):
    c = {"what": "Earlier positives: the list holds drain findings in HALL-A and no earlier alarm on slicer 3.",
         "evidence": [{"seq": ALARMS, "tool": "twin_alarms", "record_id": "S-26-1102",
                       "shows": "drain 2 of HALL-A, zone 3, Listeria innocua"}]}
    c.update(over)
    return c


def answer(hypotheses=None, checked_items=None, not_checked=None):
    return {"hypotheses": [hypothesis()] if hypotheses is None else hypotheses,
            "checked": [checked()] if checked_items is None else checked_items,
            "not_checked": ["Maintenance orders: there is no reading of them."] if not_checked is None else not_checked}


def ground(ans):
    return sv.ground_hypotheses(ans, CALLS, known=PROMPT)


def reasons(refused):
    return " | ".join(r["reason"] for r in refused)


class Shape(unittest.TestCase):
    def test_answer_shape(self):
        sv.validate_shape(answer(), root_cause.ANSWER_SCHEMA)
        sv._check(answer(), root_cause.ANSWER_SCHEMA)          # the check used where jsonschema is absent
        sv.validate_shape(answer(hypotheses=[]), root_cause.ANSWER_SCHEMA)     # no cause found is a valid answer
        no_refute = hypothesis()
        del no_refute["would_refute"]
        for bad in (answer(hypotheses=[hypothesis(confidence="certain")]),
                    answer(hypotheses=[hypothesis()] * 5),
                    answer(hypotheses=[no_refute]),
                    answer(hypotheses=[hypothesis(lots=["L263053A"])]),          # the lot list is not its subject
                    answer(hypotheses=[hypothesis(evidence=[{"seq": 2, "shows": "no record id"}])]),
                    answer(not_checked=["x" * 151]),
                    {"findings": []}):
            with self.assertRaises(ValueError):
                sv.validate_shape(bad, root_cause.ANSWER_SCHEMA)
            with self.assertRaises(ValueError):
                sv._check(bad, root_cause.ANSWER_SCHEMA)

    def test_registered_beside_lot_scoping(self):
        self.assertIs(sv.AGENTS["root-cause"], root_cause)
        self.assertIs(sv.AGENTS["lot-scoping"], lot_scoping)
        self.assertTrue(set(root_cause.TOOLS) <= set(harness.DOOR_A_TOOLS))
        rec = harness._Recorder(root_cause.TOOLS)
        self.assertEqual(rec.on_pre_tool_use({"toolName": "twin-twin_cleans"}, {})["permissionDecision"], "allow")
        for other in ("twin-twin_trace", "twin-twin_select", "powershell"):
            self.assertEqual(rec.on_pre_tool_use({"toolName": other, "toolArgs": {}}, {})["permissionDecision"], "deny")

    def test_the_agent_is_not_told_the_planted_lead(self):
        told = root_cause.SYSTEM + PROMPT
        for hint in ("2026-10-31", "31 October", "disinfect", "final rinse", "36", "cut short"):
            self.assertNotIn(hint, told)
        self.assertNotIn("affected", PROMPT)       # nor the rule's lot counts: the lot list is not its subject


class Grounding(unittest.TestCase):
    def test_hypothesis_read_from_the_clean_record_is_kept(self):
        findings, refused = ground(answer(checked_items=[], not_checked=[]))
        self.assertEqual(refused, [])
        [f] = findings
        self.assertEqual((f["kind"], f["lots"], f["proposed_change"]), ("finding", [], None))
        self.assertEqual(f["title"], "Likely cause 1 (confidence: medium): The daily clean of slicer 3 the evening "
                                     "before the swab was cut short")
        lines = f["text"].split("\n")
        self.assertEqual([line.split(":")[0] for line in lines[1:]],
                         ["Would confirm", "Would refute", "Recommended action"])
        self.assertEqual(f["evidence"], [{"seq": CLEANS, "record": CLEAN + ": planned 60 minutes, actual 36; "
                                          "disinfect and final rinse not done and not signed | The record holds: "
                                          "planned 60, actual 36 minutes; steps not done or not signed: disinfect, "
                                          "final rinse."}])

    def test_a_hypothesis_about_a_clean_needs_a_clean_record(self):
        # No id, no number: only the words. Without a clean record read with twin_cleans it is dropped.
        words = hypothesis(text="The daily clean of slicer 3 on 31 October was cut short and one step was not done.",
                           evidence=[{"seq": SCOPE, "tool": "twin_scope", "record_id": "S-26-1159", "shows": "the trigger"}])
        findings, refused = ground(answer(hypotheses=[words], checked_items=[], not_checked=[]))
        self.assertEqual(findings, [])
        self.assertIn("it is about a clean and cites no clean record", refused[0]["reason"])
        # A hypothesis about something else may mention the cleans in passing (seen live on alarm C).
        passing = hypothesis(hypothesis="An earlier drain finding", confidence="low",
                             text="A drain was positive for Listeria innocua. No clean record shows a gap.",
                             evidence=[{"seq": ALARMS, "tool": "twin_alarms", "record_id": "S-26-1102", "shows": "drain 2"}])
        findings, refused = ground(answer(hypotheses=[passing], checked_items=[], not_checked=[]))
        self.assertEqual((len(findings), refused), (1, []))
        # Citing another clean than the one it speaks of cannot be told apart by code: the hypothesis is kept,
        # and the record's own figures stand beside the agent's words for the reader.
        other = hypothesis(text="The daily clean of slicer 3 was cut short.",
                           evidence=[clean_evidence(record_id="2026-10-30/SL-3/daily_full", shows="cut short")])
        findings, refused = ground(answer(hypotheses=[other], checked_items=[], not_checked=[]))
        self.assertEqual(findings[0]["evidence"][0]["record"],
                         "2026-10-30/SL-3/daily_full: cut short | The record holds: planned 70, actual 70 minutes; "
                         "every step done and signed.")

    def test_naming_the_clean_without_its_record_is_dropped(self):
        # The clean id is in no answer the hypothesis cites: it cites the scope (the trigger) only.
        h = hypothesis(text="The clean " + CLEAN + " was cut short.",
                       evidence=[{"seq": SCOPE, "tool": "twin_scope", "record_id": "S-26-1159", "shows": "the trigger"}])
        findings, refused = ground(answer(hypotheses=[h], checked_items=[], not_checked=[]))
        self.assertEqual(findings, [])
        self.assertIn("clean %s is in no cleaning record it cites" % CLEAN, reasons(refused))

    def test_the_clean_cited_from_a_reading_that_only_mentions_it_is_dropped(self):
        # The events of slicer 3 name the clean (its start and end) but hold none of its steps.
        self.assertIn(CLEAN, CALLS[EVENTS - 1]["answer"])
        h = hypothesis(text="The daily clean was cut short.",
                       evidence=[clean_evidence(seq=EVENTS, tool="twin_events", shows="clean ended early")])
        findings, refused = ground(answer(hypotheses=[h], checked_items=[], not_checked=[]))
        self.assertEqual(findings, [])
        self.assertIn("a clean record is read with twin_cleans", refused[0]["reason"])
        self.assertIn("without evidence", refused[1]["reason"])

    def test_evidence_must_be_a_record_of_this_run(self):
        for ev, word in ((clean_evidence(seq=9), "not a tool call of this run"),
                         (clean_evidence(tool="twin_alarms"), "names twin_alarms but that call was twin_cleans"),
                         (clean_evidence(record_id="2026-10-30/SL-3/deep"), "is not in that tool answer"),
                         (clean_evidence(record_id="the evening clean"), "is not in that tool answer")):
            findings, refused = ground(answer(hypotheses=[hypothesis(evidence=[ev])], checked_items=[], not_checked=[]))
            self.assertEqual(findings, [], ev)
            self.assertIn(word, refused[0]["reason"])
        findings, refused = ground(answer(hypotheses=[hypothesis(evidence=[])], checked_items=[], not_checked=[]))
        self.assertEqual(findings, [])
        self.assertIn("without evidence", refused[0]["reason"])

    def test_one_bad_evidence_item_keeps_the_hypothesis(self):
        h = hypothesis(evidence=[clean_evidence(), clean_evidence(seq=7)])
        findings, refused = ground(answer(hypotheses=[h], checked_items=[], not_checked=[]))
        self.assertEqual([e["seq"] for e in findings[0]["evidence"]], [CLEANS])
        self.assertEqual(len(refused), 1)

    def test_quoted_number_must_stand_in_a_cited_answer(self):
        wrong = hypothesis(text="The daily clean ended after 45 of 60 planned minutes.")
        findings, refused = ground(answer(hypotheses=[wrong], checked_items=[], not_checked=[]))
        self.assertEqual(findings, [])
        self.assertIn("number 45", refused[0]["reason"])
        self.assertNotIn("number 60", refused[0]["reason"])
        in_evidence = hypothesis(evidence=[clean_evidence(shows="planned 60 minutes, actual 24")])
        findings, refused = ground(answer(hypotheses=[in_evidence], checked_items=[], not_checked=[]))
        self.assertEqual(findings, [])
        self.assertIn("number 24", refused[0]["reason"])
        # 1159 stands in the answers only inside a sample id, and 23 only inside times: neither is a number there.
        for text in ("The plant took 1159 swabs.", "The clean lasted 23 minutes."):
            findings, refused = ground(answer(hypotheses=[hypothesis(text=text)], checked_items=[], not_checked=[]))
            self.assertEqual(findings, [], text)

    def test_quoted_time_and_date_must_stand_in_a_cited_answer(self):
        for text, word in (("The clean ended at 2026-10-31T23:45.", "time 2026-10-31T23:45"),
                           ("The clean of 12 October was short.", "date or time 12 October"),
                           ("The clean of October 12 was short.", "date or time October 12"),
                           ("The clean of 2026-10-12 was short.", "date or time 2026-10-12"),
                           ("The clean ended at 23:45.", "date or time 23:45")):
            findings, refused = ground(answer(hypotheses=[hypothesis(text=text)], checked_items=[], not_checked=[]))
            self.assertEqual(findings, [], text)
            self.assertIn(word, refused[0]["reason"])
        ok = hypothesis(text="The clean of 31 October 2026 started at 22:45 and ended at 23:21, on 2026-10-31.")
        findings, refused = ground(answer(hypotheses=[ok], checked_items=[], not_checked=[]))
        self.assertEqual((len(findings), refused), (1, []))

    def test_a_time_from_an_answer_it_does_not_cite_drops_it(self):
        # 2026-10-31T23:21 is in the cleans and the events; this hypothesis cites the alarms only.
        h = hypothesis(text="A clean ended at 2026-10-31T23:21.",
                       evidence=[{"seq": ALARMS, "tool": "twin_alarms", "record_id": "S-26-1159", "shows": "the alarm"}])
        findings, refused = ground(answer(hypotheses=[h], checked_items=[], not_checked=[]))
        self.assertEqual(findings, [])
        self.assertIn("time 2026-10-31T23:21", refused[0]["reason"])

    def test_a_record_named_in_its_words_must_have_been_read_in_this_run(self):
        for text, word in (("Lot L999999Z ran on the slicer.", "record L999999Z is in no tool answer of this run"),
                           ("Slicer SL-9 was cleaned.", "record SL-9 is in no tool answer of this run")):
            findings, refused = ground(answer(hypotheses=[hypothesis(text=text)], checked_items=[], not_checked=[]))
            self.assertEqual(findings, [], text)
            self.assertIn(word, refused[0]["reason"])
        # S-26-0636 is in the alarms, which this hypothesis does not cite: the record was read in this run, so
        # naming it is allowed (first version: dropped; changed after alarm C, see the notes of lane G2).
        read = hypothesis(text="Sample S-26-0636 was positive before; SL-3 was cleaned short.")
        findings, refused = ground(answer(hypotheses=[read], checked_items=[], not_checked=[]))
        self.assertEqual((len(findings), refused), (1, []))
        # ... but a time or a number from that uncited answer is still refused.
        quoted = hypothesis(text="Sample S-26-0636 was reported at 2026-09-25T08:12.")
        findings, refused = ground(answer(hypotheses=[quoted], checked_items=[], not_checked=[]))
        self.assertEqual(findings, [])
        self.assertIn("time 2026-09-25T08:12", refused[0]["reason"])

    def test_a_recommendation_may_name_its_own_delay_but_no_unread_record(self):
        own = hypothesis(would_confirm="Three negative swabs within 48 hours would not confirm it.",
                         corrective_action="Swab the blade again within 24 hours of the deep clean.")
        findings, refused = ground(answer(hypotheses=[own], checked_items=[], not_checked=[]))
        self.assertEqual((len(findings), refused), (1, []))
        unread = hypothesis(corrective_action="Review the sheet of 2026-10-30/SL-3/deep.")
        findings, refused = ground(answer(hypotheses=[unread], checked_items=[], not_checked=[]))
        self.assertEqual(findings, [])
        self.assertIn("clean 2026-10-30/SL-3/deep", refused[0]["reason"])

    def test_rank_is_the_agents_order_without_the_dropped_ones(self):
        first = hypothesis()
        second = hypothesis(hypothesis="Invented", text="The clean ended after 45 minutes.", confidence="high")
        third = hypothesis(hypothesis="An earlier drain finding", confidence="low",
                           text="A drain was positive for Listeria innocua.",
                           evidence=[{"seq": ALARMS, "tool": "twin_alarms", "record_id": "S-26-1102", "shows": "drain 2"}])
        findings, refused = ground(answer(hypotheses=[first, second, third], checked_items=[], not_checked=[]))
        self.assertEqual([f["title"].split(":")[0] for f in findings],
                         ["Likely cause 1 (confidence", "Possible cause 2 (confidence"])     # low confidence: "possible"
        self.assertIn("An earlier drain finding", findings[1]["title"])
        self.assertEqual([r["finding"] for r in refused], ["hypothesis 2: Invented"])

    def test_checked_and_not_checked_become_the_last_finding(self):
        findings, refused = ground(answer())
        self.assertEqual(refused, [])
        last = findings[-1]
        self.assertEqual((len(findings), last["title"], last["lots"]), (2, "Checked and not checked", []))
        self.assertEqual(last["text"].split("\n"),
                         ["Checked: Earlier positives: the list holds drain findings in HALL-A and no earlier alarm "
                          "on slicer 3.", "Not checked: Maintenance orders: there is no reading of them."])
        self.assertEqual(last["evidence"], [{"seq": ALARMS, "record": "S-26-1102: drain 2 of HALL-A, zone 3, "
                                             "Listeria innocua"}])

    def test_a_checked_line_is_held_to_the_same_rules(self):
        bad = [checked(what="The slicer had 12 earlier positives."),                  # a number in no cited answer
               checked(what="Sample S-26-9998 was negative."),                         # a record in no answer
               checked(evidence=[]),
               checked()]
        strangers = ["Sample S-26-9999 was not read.", "Maintenance was not read."]
        findings, refused = ground(answer(hypotheses=[], checked_items=bad, not_checked=strangers))
        [last] = findings
        self.assertEqual(last["text"].count("Checked: "), 1)
        self.assertEqual(last["text"].count("Not checked: "), 1)
        self.assertNotIn("S-26-9999", last["text"])
        self.assertEqual(len(refused), 4)
        self.assertIn("number 12", reasons(refused))
        self.assertIn("record S-26-9998", reasons(refused))
        self.assertIn("it cites no record of this run", reasons(refused))
        self.assertIn("S-26-9999 in no tool answer of this run", reasons(refused))

    def test_no_cause_found_is_an_answer_not_a_failure(self):
        findings, refused = ground(answer(hypotheses=[]))
        self.assertEqual(([f["title"] for f in findings], refused), (["Checked and not checked"], []))
        # Nothing checked with evidence: the lines stay in the raw answer and the refusal says so.
        findings, refused = ground(answer(hypotheses=[], checked_items=[]))
        self.assertEqual(findings, [])
        self.assertIn("no line with evidence was left", refused[0]["reason"])

    def test_findings_fit_the_ledger(self):
        long = hypothesis(hypothesis="h" * 150, text="t" * 900, would_confirm="c" * 300, would_refute="r" * 300,
                          corrective_action="a" * 300)
        many = [checked(what="w" * 150)] * 6
        ans = answer(hypotheses=[long], checked_items=many, not_checked=["n" * 150] * 6)
        sv.validate_shape(ans, root_cause.ANSWER_SCHEMA)
        findings, _ = ground(ans)
        self.assertEqual(len(findings), 2)
        for f in findings:
            self.assertLessEqual(len(f["title"]), 200)
            self.assertLessEqual(len(f["text"]), 2000)
            self.assertNotIn("\n", f["title"])

    def test_check_answer_uses_the_hypothesis_check_for_this_agent_only(self):
        result = {"answer": "```json\n%s\n```" % json.dumps(answer()), "tool_calls": CALLS, "prompt": PROMPT}
        status, findings, refused, text = sv.check_answer(root_cause, result)
        self.assertEqual((status, [f["title"][:14] for f in findings], refused, text),
                         ("completed", ["Likely cause 1", "Checked and no"], [], None))
        status, findings, _, text = sv.check_answer(lot_scoping, result)       # the other agent's shape is refused
        self.assertEqual((status, findings), ("failed", []))
        status, findings, _, text = sv.check_answer(root_cause, {"answer": '{"findings": []}', "tool_calls": CALLS})
        self.assertEqual((status, findings), ("failed", []))


class Ledger(unittest.TestCase):
    """A checked Root-Cause record is accepted by the server as it is, and changes no lot list."""

    @classmethod
    def setUpClass(cls):
        import twin_server as api
        import twin_state
        cls.api = api
        cls.state = twin_state
        cls.runs = _support.out("rootcause") / "runs"
        cls.original_runs = twin_state.RUNS
        shutil.rmtree(cls.runs, ignore_errors=True)
        twin_state.RUNS = cls.runs
        api._create_run("rc", AT)
        data = api.write("intake", {"run": "rc", "as_of": AT, "email":
                                    "Sample: S-26-1159\nResult: detected\nReport: Synthetic positive"})["data"]
        cls.case_id = data["cases"][0]["case_id"]
        cls.http = api.make_server(0)
        cls.thread = threading.Thread(target=cls.http.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.thread.join(timeout=30)
        cls.http.server_close()
        cls.api.records.use_db(cls.api.DATABASES["twin"])
        gc.collect()
        shutil.rmtree(cls.runs, ignore_errors=True)
        cls.state.RUNS = cls.original_runs

    def request(self, method, url, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.http.server_port, timeout=120)
        try:
            data = None if body is None else json.dumps(body).encode()
            conn.request(method, url, body=data, headers={"Content-Type": "application/json"} if data else {})
            response = conn.getresponse()
            return response.status, json.loads(response.read())
        finally:
            conn.close()

    def scope(self):
        status, body = self.request("GET", "/api/scope?run=rc&as_of=%s&trigger=S-26-1159&brief=1" % AT)
        self.assertEqual(status, 200, body)
        return body["data"]["counts"], body["data"]["groups"]

    def test_record_is_stored_in_rank_order_and_the_scope_is_untouched(self):
        before = self.scope()
        cases_before = self.request("GET", "/api/cases?run=rc&as_of=" + AT)[1]["data"]
        drain = hypothesis(hypothesis="An earlier drain finding", confidence="low",
                           text="A drain was positive for Listeria innocua.",
                           evidence=[{"seq": ALARMS, "tool": "twin_alarms", "record_id": "S-26-1102", "shows": "drain 2"}])
        invented = hypothesis(hypothesis="Invented", text="The clean ended after 45 minutes.")
        result = {"runner": "unit test (no model called)", "provider": "none", "model": "none",
                  "system": root_cause.SYSTEM, "prompt": PROMPT,
                  "answer": json.dumps(answer(hypotheses=[hypothesis(), invented, drain])),
                  "input_tokens": 0, "output_tokens": 0, "cost": None, "cost_note": "No model was called.",
                  "wall_started": "2026-11-16T03:00:00Z", "wall_seconds": 0.0,
                  "tool_calls": copy.deepcopy(CALLS), "refused": []}
        status, findings, refused, text = sv.check_answer(root_cause, result)
        self.assertEqual((status, len(findings), len(refused)), ("completed", 3, 1))
        run_id = sv.next_agent_run_id("root-cause", self.case_id, set())
        record = sv.build_record("rc", AT, run_id, "root-cause", self.case_id, result, findings, refused, status, text)
        status, body = self.request("POST", "/api/agent-runs", record)
        self.assertEqual(status, 200, body)
        self.assertEqual(body["data"]["finding_ids"], [run_id + "/F0%d" % n for n in (1, 2, 3)])
        status, body = self.request("GET", "/api/agent-runs?run=rc&as_of=" + AT)
        [stored] = [r for r in body["data"] if r["agent_run_id"] == run_id]
        self.assertEqual((stored["agent"], stored["status"], len(stored["refused"])), ("root-cause", "completed", 1))
        self.assertEqual([f["title"].split(":")[0] for f in stored["findings"]],
                         ["Likely cause 1 (confidence", "Possible cause 2 (confidence", "Checked and not checked"])
        self.assertTrue(all(f["lots"] == [] and f["kind"] == "finding" and f["proposed_change"] is None
                            for f in stored["findings"]))
        self.assertTrue(stored["findings"][0]["evidence"][0]["record"].startswith(CLEAN))
        self.assertEqual(self.scope(), before)
        self.assertEqual(self.request("GET", "/api/cases?run=rc&as_of=" + AT)[1]["data"], cases_before)

    def test_a_run_with_nothing_left_is_still_recorded(self):
        result = {"runner": "unit test (no model called)", "provider": "none", "model": "none",
                  "system": root_cause.SYSTEM, "prompt": PROMPT,
                  "answer": json.dumps(answer(hypotheses=[], checked_items=[], not_checked=[])),
                  "input_tokens": 0, "output_tokens": 0, "cost": None, "cost_note": "No model was called.",
                  "wall_started": "2026-11-16T03:00:00Z", "wall_seconds": 0.0,
                  "tool_calls": copy.deepcopy(CALLS), "refused": []}
        status, findings, refused, text = sv.check_answer(root_cause, result)
        self.assertEqual((status, findings, refused), ("completed", [], []))
        record = sv.build_record("rc", AT, "AR-root-cause-%s-9" % self.case_id, "root-cause", self.case_id, result,
                                 findings, refused, status, text)
        status, body = self.request("POST", "/api/agent-runs", record)
        self.assertEqual(status, 200, body)
        self.assertEqual(body["data"]["finding_ids"], [])


if __name__ == "__main__":
    unittest.main()
