"""Wave 6 (issue #15), unit tests: the agent's one second chance. No model, no server.

The contract (docs/plan-incident-supervisor.md, wave 6, and the design comment on #15): when the check refuses a
statement because a quoted time or number is not in the reading it cites, the agent is told the reason once and may
correct it; the second answer goes through exactly the same checks; the record and the page say what came back.
Each test below names the point it covers. "The model" is a fake session that answers from a script.

    python -B tests/twin/agents/test_second_chance.py
"""
import asyncio
import copy
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agents.twin_agents import harness, lot_scoping, root_cause, supervisor as sv  # noqa: E402

# ------------------------------------------------------------------------------------------------ fixtures
LS_CALLS = [
    {"seq": 1, "tool": "twin_scope", "args": {"run": "r", "as_of": "2026-11-03T15:00", "trigger": "S-26-1159"},
     "answer": '{"affected":["L263053A","L263043A"],"windows":[{"clean_id":"2026-10-28/SL-3/deep"}]}'},
    {"seq": 2, "tool": "twin_events", "args": {"subject": "SL-3"},
     "answer": '[{"ref_id":"2026-10-31/SL-3/daily_full","t_event":"2026-10-31T23:45","lots":["L263053A"]}]'},
]
LS_PROMPT = lot_scoping.build_prompt("r", "2026-11-03T15:00", "CASE/S-26-1159", "S-26-1159")
RIGHT_TIME, WRONG_TIME = "2026-10-31T23:45", "2026-10-31T22:10"


def finding(**over):
    f = {"kind": "finding", "title": "Short clean", "text": "The clean ended at %s." % RIGHT_TIME, "lots": ["L263053A"],
         "evidence": [{"seq": 2, "tool": "twin_events", "record": "2026-10-31/SL-3/daily_full ended"}],
         "proposed_change": None}
    f.update(over)
    return f


KEPT = finding(title="Lot L263043A is in the scope", text="The scope lists L263043A.", lots=["L263043A"],
               evidence=[{"seq": 1, "tool": "twin_scope", "record": "2026-10-28/SL-3/deep window"}])
WRONG = finding(title="The clean ended late", text="The daily clean ended at %s." % WRONG_TIME)
RIGHT = finding(title="The clean ended late", text="The daily clean ended at %s." % RIGHT_TIME)
# refused for a time AND for something else: an id the cited answer does not hold makes the only evidence go away
NO_EVIDENCE = finding(title="Unsupported", text="At %s." % WRONG_TIME,
                      evidence=[{"seq": 2, "tool": "twin_events", "record": "2026-10-30/SL-9/daily_full"}])

RC_CALLS = json.loads((HERE / "root_cause_calls.json").read_text(encoding="utf-8"))
RC_PROMPT = root_cause.build_prompt("g2-dev", "2026-11-03T15:00", "CASE/S-26-1159", "S-26-1159")
CLEAN = "2026-10-31/SL-3/daily_full"


def hypothesis(**over):
    h = {"hypothesis": "The daily clean of slicer 3 the evening before the swab was cut short",
         "text": "The daily clean of 31 October ended at 2026-10-31T23:21 after 36 of 60 planned minutes. "
                 "The disinfect step and the final rinse are recorded as not done and carry no signature. "
                 "This is a likely cause, not a proven one.",
         "confidence": "medium",
         "would_confirm": "The sanitation crew confirms the disinfectant was not applied that evening.",
         "would_refute": "The paper sheet shows the step was done and only the entry is missing.",
         "corrective_action": "Deep clean slicer 3 and swab it again before it runs.",
         "evidence": [{"seq": 2, "tool": "twin_cleans", "record_id": CLEAN,
                       "shows": "planned 60 minutes, actual 36; disinfect and final rinse not done and not signed"}]}
    h.update(over)
    return h


RC_GOOD = hypothesis()
RC_CALC = hypothesis(text=RC_GOOD["text"].replace("after 36 of 60 planned minutes", "about 847 minutes before the swab"))
RC_CALC_FIXED = hypothesis(text=RC_GOOD["text"])
RC_STRANGER = hypothesis(hypothesis="Earlier positive on slicer 9", text="Sample S-99-0001 was positive at 847 cfu.")


def rc_answer(hyps):
    return {"hypotheses": hyps, "checked": [], "not_checked": ["Maintenance orders: there is no reading of them."]}


# ----------------------------------------------------------------------------------------- the fake model
class _Reply:
    def __init__(self, text):
        self.data = type("D", (), {"content": text})()


class FakeSession:
    """Answers each send_and_wait from a script: a text, or an exception to raise. Records what it was sent."""
    def __init__(self, *script):
        self.script, self.sent = list(script), []

    async def send_and_wait(self, message, timeout=None):
        self.sent.append((message, timeout))
        step = self.script.pop(0)
        if isinstance(step, BaseException):
            raise step
        return _Reply(step)


class Clock:
    def __init__(self, *ticks):
        self.ticks = list(ticks)

    def __call__(self):
        return self.ticks.pop(0) if len(self.ticks) > 1 else self.ticks[0]


def run_turn(module, first, second_texts, calls, prompt, timeout=600.0, clock=None, token_limit=None, held=0.0):
    """One conversation with the fake model and the Supervisor's own `second` function; returns
    (harness result as the Supervisor reads it, the fake session)."""
    session = FakeSession(json.dumps(first), *second_texts)
    rec = harness._Recorder(module.TOOLS, limits={"answer_chars": 300000, "tool_calls": 60, "body_bytes": 4 << 20})
    rec.tool_calls = copy.deepcopy(calls)
    rec.token_limit, rec.held = token_limit, held
    text = asyncio.run(harness.converse(session, prompt, timeout, sv.answer_fault(module), rec,
                                        sv.second_chance(module, prompt), clock=clock or Clock(0.0)))
    return {"answer": text, "tool_calls": rec.tool_calls, "prompt": prompt, "refused": rec.refused,
            "_second": rec.second}, session, rec


def corrections(*pairs):
    return json.dumps({"corrections": [{"statement": n, "replacement": r} for n, r in pairs]})


def check(module, result):
    status, findings, refusals, _ = sv.check_answer(module, result)
    return status, findings, refusals


def seconds(refusals):
    return [r for r in refusals if r.get("second_chance") is not None]


# --------------------------------------------------------------------------------------------------- tests
class WhatOpensTheTurn(unittest.TestCase):
    """Point 1: only a statement refused whole, for a quoted time, date or number alone."""

    def eligible(self, module, answer, calls, prompt):
        return [n for n, _, _ in sv.eligible_statements(module, answer, calls, prompt)]

    def test_a_finding_dropped_only_for_a_time_opens_it(self):
        self.assertEqual(self.eligible(lot_scoping, {"findings": [KEPT, WRONG]}, LS_CALLS, LS_PROMPT), [2])

    def test_a_kept_finding_and_one_dropped_for_another_reason_do_not(self):
        self.assertEqual(self.eligible(lot_scoping, {"findings": [KEPT, NO_EVIDENCE]}, LS_CALLS, LS_PROMPT), [])
        lot_only = finding(lots=["L999999X"])           # a lot taken out of a statement kept: no turn
        self.assertEqual(self.eligible(lot_scoping, {"findings": [lot_only]}, LS_CALLS, LS_PROMPT), [])

    def test_a_hypothesis_dropped_for_a_number_opens_it_and_one_with_a_stranger_record_does_not(self):
        self.assertEqual(self.eligible(root_cause, rc_answer([RC_GOOD, RC_CALC]), RC_CALLS, RC_PROMPT), [2])
        self.assertEqual(self.eligible(root_cause, rc_answer([RC_STRANGER]), RC_CALLS, RC_PROMPT), [])

    def test_other_agents_and_the_switch_get_no_turn(self):
        from agents.twin_agents import chat, quality_signal
        for module in (chat, quality_signal):
            self.assertIsNone(sv.second_chance(module, "p"))
        import os
        old = os.environ.get("TWIN_SECOND_CHANCE")
        os.environ["TWIN_SECOND_CHANCE"] = "0"
        try:
            self.assertIsNone(sv.second_chance(lot_scoping, LS_PROMPT))
        finally:
            if old is None:
                del os.environ["TWIN_SECOND_CHANCE"]
            else:
                os.environ["TWIN_SECOND_CHANCE"] = old


class WhatTheAgentIsTold(unittest.TestCase):
    """Point 3: the refusal's kind, what and reason; never the right value, a reading's content or another statement."""

    def test_the_message_names_kind_what_and_reason_and_teaches_nothing(self):
        answer = {"findings": [KEPT, WRONG]}
        _, session, _ = run_turn(lot_scoping, answer, [corrections((2, RIGHT))], LS_CALLS, LS_PROMPT)
        message = session.sent[1][0]
        self.assertIn("Statement 2 (kind: refused): The clean ended late.", message)
        self.assertIn("time(s) %s not in the tool answers it cites (seq [2])" % WRONG_TIME, message)
        self.assertNotIn(RIGHT_TIME, message)                    # never the right value
        self.assertNotIn(KEPT["title"], message)                 # never another statement
        self.assertNotIn("L263043A", message)
        # every word of the message is a fixed word of the Supervisor or a word the agent itself wrote
        fixed = " ".join([sv.SECOND_HEAD, sv.SECOND_LINE, sv.SECOND_RULES, sv.SECOND_SHAPE, sv.SECOND_FINDING.pattern,
                          "finding dropped: time(s) not in the tool answers it cites (seq"])
        own = json.dumps(answer["findings"][1])
        for word in re.findall(r"[A-Za-z0-9:-]{4,}", message):
            self.assertTrue(word in fixed or word in own, word)

    def test_a_reason_with_anything_but_quoted_values_is_not_sent(self):
        # the patterns accept only the fixed shapes of the two checks' reasons
        for reason in ("finding dropped: time(s) 2026-10-31T22:10 not in the tool answers it cites (seq [2]) "
                       "and the answer holds 2026-10-31T23:45",
                       "hypothesis dropped: record S-99-0001 is in no tool answer of this run (it cites seq [2])",
                       "hypothesis dropped: clean 2026-10-31/SL-3/daily_full is in no cleaning record it cites "
                       "(it cites seq [2])"):
            self.assertIsNone(sv.SECOND_FINDING.fullmatch(reason))
            self.assertIsNone(sv.SECOND_HYPOTHESIS.fullmatch(reason))


class TheTurnWithAFakeModel(unittest.TestCase):
    """Points 4 and 5: wrongly then rightly, wrongly twice, rightly at once, and the rule for the second answer."""

    def test_wrong_then_right_keeps_the_corrected_statement(self):
        result, session, rec = run_turn(lot_scoping, {"findings": [KEPT, WRONG]}, [corrections((2, RIGHT))],
                                        LS_CALLS, LS_PROMPT)
        self.assertEqual(len(session.sent), 2)
        self.assertTrue(rec.closed)                                # no reading allowed from the turn on
        status, findings, refusals = check(lot_scoping, result)
        self.assertEqual([f["title"] for f in findings], [KEPT["title"], RIGHT["title"]])
        self.assertEqual([r["second_chance"] for r in seconds(refusals)], ["asked", "corrected"])
        self.assertEqual(json.loads(result["answer"]), {"findings": [KEPT, WRONG]})   # the record keeps the first answer

    def test_wrong_twice_is_refused_again_with_the_same_check(self):
        again = finding(title="The clean ended late", text="It ended at 2026-10-31T21:00.")
        result, _, _ = run_turn(lot_scoping, {"findings": [KEPT, WRONG]}, [corrections((2, again))], LS_CALLS, LS_PROMPT)
        _, findings, refusals = check(lot_scoping, result)
        self.assertEqual([f["title"] for f in findings], [KEPT["title"]])
        outcome = seconds(refusals)[1]
        self.assertEqual(outcome["second_chance"], "refused again")
        self.assertIn("2026-10-31T21:00", outcome["reason"])
        self.assertEqual(sv.refusal_kind([r for r in refusals if r.get("finding") == "The clean ended late"][0]),
                         "refused")

    def test_right_at_once_asks_nothing(self):
        result, session, _ = run_turn(lot_scoping, {"findings": [KEPT, RIGHT]}, [], LS_CALLS, LS_PROMPT)
        self.assertEqual(len(session.sent), 1)
        self.assertIsNone(result["_second"])
        self.assertEqual(seconds(check(lot_scoping, result)[2]), [])

    def test_a_new_finding_or_a_change_to_a_statement_not_refused_is_ignored(self):
        changed_kept = dict(KEPT, text="The scope lists L263043A and L263053A.")
        new = finding(title="A new finding")
        result, _, _ = run_turn(lot_scoping, {"findings": [KEPT, WRONG]},
                                [corrections((1, changed_kept), (3, new), (2, RIGHT), (2, new))], LS_CALLS, LS_PROMPT)
        _, findings, refusals = check(lot_scoping, result)
        self.assertEqual([f["title"] for f in findings], [KEPT["title"], RIGHT["title"]])
        self.assertEqual(findings[0]["text"], KEPT["text"])                        # statement 1 as first checked
        ignored = [r for r in seconds(refusals) if r["second_chance"] == "ignored"]
        self.assertEqual(ignored[0]["statements"], [1, 3, 2])

    def test_withdrawn_unreadable_and_silent(self):
        for second, outcome in ((corrections((2, None)), "withdrawn"),
                                ("this is not JSON", "not answered"),
                                (corrections((2, {"title": "no shape"})), "unreadable"),
                                (corrections(), "not answered")):
            with self.subTest(outcome=outcome):
                result, _, _ = run_turn(lot_scoping, {"findings": [KEPT, WRONG]}, [second], LS_CALLS, LS_PROMPT)
                _, findings, refusals = check(lot_scoping, result)
                self.assertEqual([f["title"] for f in findings], [KEPT["title"]])        # the first check stands
                self.assertEqual(seconds(refusals)[1]["second_chance"], outcome)

    def test_a_timeout_in_the_turn_keeps_the_first_answer(self):
        result, _, _ = run_turn(lot_scoping, {"findings": [KEPT, WRONG]}, [TimeoutError("late")], LS_CALLS, LS_PROMPT)
        _, findings, refusals = check(lot_scoping, result)
        self.assertEqual([f["title"] for f in findings], [KEPT["title"]])
        self.assertEqual(seconds(refusals)[1]["reason"], "no answer came back in the time left")

    def test_root_cause_calculated_figure_then_quoted_figures(self):
        result, session, _ = run_turn(root_cause, rc_answer([RC_GOOD, RC_CALC]), [corrections((2, RC_CALC_FIXED))],
                                      RC_CALLS, RC_PROMPT)
        self.assertIn("number 847 is in no answer it cites", session.sent[1][0])
        _, findings, refusals = check(root_cause, result)
        self.assertEqual([f["title"][:14] for f in findings[:2]], ["Likely cause 1", "Likely cause 2"])
        self.assertEqual(seconds(refusals)[1]["second_chance"], "corrected")


class Limits(unittest.TestCase):
    """Point 4: one turn, no reading in it, inside the time and the conversation's room."""

    def test_one_turn_only_and_its_time_is_what_is_left(self):
        _, session, _ = run_turn(lot_scoping, {"findings": [KEPT, WRONG]}, [corrections((2, WRONG))],
                                 LS_CALLS, LS_PROMPT, timeout=600.0, clock=Clock(0.0, 200.0, 200.0, 250.0))
        self.assertEqual(len(session.sent), 2)                        # the same fault again: no third message
        self.assertEqual(session.sent[1][1], 400.0)

    def test_not_asked_without_time_or_room(self):
        result, session, _ = run_turn(lot_scoping, {"findings": [KEPT, WRONG]}, [], LS_CALLS, LS_PROMPT,
                                      timeout=600.0, clock=Clock(0.0, 550.0))
        self.assertEqual((len(session.sent), result["_second"]["why"]), (1, "time"))
        result, session, _ = run_turn(lot_scoping, {"findings": [KEPT, WRONG]}, [], LS_CALLS, LS_PROMPT,
                                      token_limit=1000, held=799.0)
        self.assertEqual((len(session.sent), result["_second"]["why"]), (1, "room"))
        refusals = check(lot_scoping, result)[2]
        self.assertEqual(seconds(refusals)[0]["second_chance"], "not asked")

    def test_no_reading_in_the_turn(self):
        rec = harness._Recorder(lot_scoping.TOOLS, limits={"answer_chars": 10, "tool_calls": 60, "body_bytes": 1000})
        rec.closed = True
        answer = rec.on_pre_tool_use({"toolName": "twin-twin_scope", "toolArgs": {}}, None)
        self.assertEqual(answer["permissionDecision"], "deny")
        self.assertEqual(rec.refused[0]["reason"], harness.SECOND_NO_TOOL)

    def test_a_shape_fault_keeps_its_one_resend_and_the_turn_follows_it(self):
        session = FakeSession("not json", json.dumps({"findings": [KEPT, WRONG]}), corrections((2, RIGHT)))
        rec = harness._Recorder(lot_scoping.TOOLS, limits={"answer_chars": 300000, "tool_calls": 60,
                                                           "body_bytes": 4 << 20})
        rec.tool_calls = copy.deepcopy(LS_CALLS)
        asyncio.run(harness.converse(session, LS_PROMPT, 600.0, sv.answer_fault(lot_scoping), rec,
                                     sv.second_chance(lot_scoping, LS_PROMPT), clock=Clock(0.0)))
        self.assertEqual(len(session.sent), 3)
        self.assertEqual(sv.refusal_kind(rec.refused[0]), "again")
        self.assertEqual(rec.second["second_chance"], "asked")


class NoCheckLoosened(unittest.TestCase):
    """Point 4: every check's verdict on a given statement is the same in the first and in the second answer."""
    LS_STATEMENTS = [KEPT, WRONG, RIGHT, NO_EVIDENCE, finding(lots=["L999999X"]),
                     finding(kind="proposal", proposed_change=None), finding(evidence=[]),
                     finding(text="Between 2026-10-31T23:45 and %s." % WRONG_TIME),
                     finding(evidence=[{"seq": 9, "tool": "twin_events", "record": "2026-10-31/SL-3/daily_full"}])]
    RC_STATEMENTS = [RC_GOOD, RC_CALC, RC_CALC_FIXED, RC_STRANGER,
                     hypothesis(text="Cleaned on 2 November at 05:10 for 4 minutes."),
                     hypothesis(evidence=[{"seq": 1, "tool": "twin_scope", "record_id": CLEAN, "shows": "x"}])]

    def verdicts(self, module, answer, calls, prompt):
        _, findings, refusals = check(module, {"answer": json.dumps(answer), "tool_calls": calls, "prompt": prompt})
        return findings, [r for r in refusals if r.get("second_chance") is None]

    def same_verdict(self, module, statements, base, wrap, calls, prompt):
        key = sv._statements_key(module)
        for candidate in statements:
            with self.subTest(statement=candidate.get("title") or candidate.get("hypothesis")):
                first = wrap(base + [candidate])                        # the candidate as a first answer
                kept_first, _ = sv.statement_verdict(module, first, len(base), calls, prompt)
                findings_first, refused_first = self.verdicts(module, first, calls, prompt)
                # the candidate as the correction of a statement refused for a time
                start = wrap(base + [WRONG if key == "findings" else RC_CALC])
                turn = {"second_chance": "asked", "statements": [len(base) + 1], "message": "m",
                        "answer": corrections((len(base) + 1, candidate))}
                status, findings_second, refused_second, _ = sv.check_answer(
                    module, {"answer": json.dumps(start), "tool_calls": calls, "prompt": prompt, "_second": turn})
                outcome = [r for r in refused_second if r.get("statement") == len(base) + 1][0]["second_chance"]
                self.assertEqual(outcome == "corrected", kept_first)
                self.assertEqual(findings_second, findings_first)               # the same findings, word for word
                self.assertEqual([r for r in refused_second if r.get("second_chance") is None], refused_first)

    def test_lot_scoping(self):
        self.same_verdict(lot_scoping, self.LS_STATEMENTS, [KEPT], lambda items: {"findings": items},
                          LS_CALLS, LS_PROMPT)

    def test_root_cause(self):
        self.same_verdict(root_cause, self.RC_STATEMENTS, [RC_GOOD], rc_answer, RC_CALLS, RC_PROMPT)

    def test_a_statement_alone_has_the_verdict_it_has_in_the_whole_answer(self):
        whole = {"findings": self.LS_STATEMENTS[:6]}
        kept, _ = sv.ground_findings(whole["findings"], LS_CALLS, known=LS_PROMPT)
        alone = [f for i in range(6) for f in sv.ground_findings([whole["findings"][i]], LS_CALLS, known=LS_PROMPT)[0]]
        self.assertEqual(kept, alone)


class TheRecord(unittest.TestCase):
    """Point 6: the record says what came back, and the ledger takes it with no new field."""

    def record(self):
        result, _, _ = run_turn(lot_scoping, {"findings": [KEPT, WRONG]}, [corrections((2, RIGHT), (1, KEPT))],
                                LS_CALLS, LS_PROMPT)
        result.update({"runner": "r", "provider": "github-copilot", "model": "m", "system": "s", "input_tokens": 1,
                       "output_tokens": 1, "cost": None, "cost_note": "n", "wall_started": "2026-11-18T10:00:00Z",
                       "wall_seconds": 1.0})
        status, findings, refusals, answer = sv.check_answer(lot_scoping, result)
        return sv.build_record("r", "2026-11-03T15:00", "AR-lot-scoping-C-1", "lot-scoping", "C", result, findings,
                               refusals, status=status, answer=answer)

    def test_entries_of_kind_second_with_what_and_both_answers(self):
        ar = self.record()["agent_run"]
        rows = [r for r in ar["refused"] if r["kind"] == "second"]
        self.assertEqual([r["second_chance"] for r in rows], ["asked", "corrected", "ignored"])
        self.assertEqual(rows[0]["what"], "the second chance on statement(s) 2")
        self.assertEqual(rows[1]["what"], "statement 2: The clean ended late")
        self.assertIn(WRONG_TIME, rows[1]["first_reason"])
        self.assertEqual(json.loads(ar["answer"])["findings"][1], WRONG)               # the first answer
        self.assertEqual(json.loads(rows[0]["answer"])["corrections"][0]["replacement"], RIGHT)   # the second
        self.assertTrue(all(len(r["what"]) <= sv.WHAT_LIMIT for r in ar["refused"]))

    def test_the_ledger_takes_it(self):
        harness.ledger_limits()
        import twin_server
        twin_server._agent_record(self.record()["agent_run"])

    def test_execute_runs_the_turn_and_saves_it(self):
        sys.path.insert(0, str(HERE))
        import test_supervisor as ts
        result = dict(ts.RecordBuilding.RESULT, answer=json.dumps({"findings": [KEPT, WRONG]}), tool_calls=LS_CALLS,
                      prompt=LS_PROMPT, _second={"second_chance": "asked", "statements": [2], "message": "m",
                                                 "answer": corrections((2, RIGHT))})
        seen = {}
        with tempfile.TemporaryDirectory() as out, ts._Patched(
                (harness, "run_agent", lambda *a, **k: seen.update(k) or dict(result)),
                (sv, "run_cursor", lambda base, run: ts.SNAP), (sv, "post_record", lambda base, rec: (True, "ok"))):
            code, text = ts._quiet(sv.execute, ts._args(out), lot_scoping, ts.SNAP, "AR-lot-scoping-C-1", "C",
                                   LS_PROMPT)
            saved = json.loads(next(Path(out).rglob("*.json")).read_text(encoding="utf-8"))
        self.assertEqual(code, 0)
        self.assertTrue(callable(seen["second"]))
        self.assertIn("Second chance: corrected (statement 2: The clean ended late)", text)
        self.assertEqual([f["title"] for f in saved["agent_run"]["findings"]], [KEPT["title"], RIGHT["title"]])

    def test_recheck_replays_the_turn(self):
        sys.path.insert(0, str(ROOT / "tests" / "twin" / "agents" / "_tools"))
        import recheck_saved_runs as rr
        ar = self.record()["agent_run"]
        result = rr.result_of(ar)
        self.assertEqual(sv.check_answer(lot_scoping, result)[1], ar["findings"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
