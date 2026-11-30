"""Unit tests of the Supervisor: no model, no server.

Run:  .venv\\Scripts\\python -m unittest tests/twin/agents/test_supervisor.py   (from the repository root)
"""
from datetime import timedelta
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agents.twin_agents import harness, lot_scoping, supervisor as sv  # noqa: E402

CALLS = [
    {"seq": 1, "tool": "twin_scope", "args": {"run": "r", "as_of": "2026-11-03T15:00", "trigger": "S-26-1159"},
     "answer": '{"affected":["L263053A","L263043A"],"windows":[{"clean_id":"2026-10-28/SL-3/deep"}]}'},
    {"seq": 2, "tool": "twin_events", "args": {"subject": "SL-3"},
     "answer": '[{"ref_id":"2026-10-31/SL-3/daily_full","t_event":"2026-10-31T23:45","lots":["L263053A"]}]'},
]


def finding(**over):
    f = {"kind": "finding", "title": "Short clean", "text": "The clean was short.", "lots": ["L263053A"],
         "evidence": [{"seq": 2, "tool": "twin_events", "record": "2026-10-31/SL-3/daily_full ended 23:45"}],
         "proposed_change": None}
    f.update(over)
    return f


class AnswerValidation(unittest.TestCase):
    def test_plain_and_fenced_json(self):
        body = {"findings": [finding()]}
        self.assertEqual(sv.parse_answer(json.dumps(body)), body)
        self.assertEqual(sv.parse_answer("Here:\n```json\n%s\n```" % json.dumps(body)), body)

    def test_no_json(self):
        with self.assertRaises(ValueError):
            sv.parse_answer("I could not find anything.")
        with self.assertRaises(ValueError):
            sv.parse_answer("")

    def test_shape(self):
        sv.validate_shape({"findings": [finding()]}, lot_scoping.ANSWER_SCHEMA)
        for bad in ({"findings": [finding(kind="opinion")]},
                    {"findings": [finding()] * 7},
                    {"findings": [finding(extra=1)]},
                    {"findings": [finding(evidence=[{"seq": "2", "record": "x"}])]},
                    {"notes": []}):
            with self.assertRaises(ValueError):
                sv.validate_shape(bad, lot_scoping.ANSWER_SCHEMA)

    def test_fallback_check_matches(self):
        # The SDK's venv has no jsonschema; the small check must refuse the same things.
        sv._check({"findings": [finding()]}, lot_scoping.ANSWER_SCHEMA)
        with self.assertRaises(ValueError):
            sv._check({"findings": [finding(lots="L1")]}, lot_scoping.ANSWER_SCHEMA)
        with self.assertRaises(ValueError):
            sv._check({"findings": [finding(evidence=[{"seq": 0, "record": "x"}])]}, lot_scoping.ANSWER_SCHEMA)

    def test_all_shape_faults_in_one_message_with_limits(self):
        # One resend must be able to fix everything: every fault, its limit and the actual size.
        bad = {"findings": [finding(title="t" * 412), finding(text="x" * 1600)]}
        checks = [lambda: sv._check(bad, lot_scoping.ANSWER_SCHEMA)]
        if sv.jsonschema is not None:
            checks.append(lambda: sv.validate_shape(bad, lot_scoping.ANSWER_SCHEMA))
        for check in checks:
            with self.assertRaises(ValueError) as caught:
                check()
            message = str(caught.exception)
            self.assertIn("answer.findings[0].title: at most 200 characters; yours has 412", message)
            self.assertIn("answer.findings[1].text: at most 1500 characters; yours has 1600", message)
        many = {"findings": [finding(title="t" * 201)] * 6 + [finding()] * 20}
        with self.assertRaises(ValueError) as caught:
            sv._check({"findings": [finding(title="t" * 201) for _ in range(6)]}, lot_scoping.ANSWER_SCHEMA)
        self.assertEqual(str(caught.exception).count("at most 200 characters"), 6)
        with self.assertRaises(ValueError) as caught:
            sv._check(many, {"type": "object", "properties": {"findings": {
                "type": "array", "items": {"type": "object", "properties": {
                    "title": {"type": "string", "maxLength": 1}, "text": {"type": "string", "maxLength": 1}}}}}})
        self.assertEqual(str(caught.exception).count("at most 1 characters"), sv.SHAPE_FAULTS_MAX)
        self.assertIn("more", str(caught.exception))

    def test_rejected_answer_is_a_failed_run(self):
        status, findings, refused, answer = sv.check_answer(lot_scoping, {"answer": "not json", "tool_calls": CALLS})
        self.assertEqual((status, findings), ("failed", []))
        self.assertIn("not json", answer)


class EvidenceMapping(unittest.TestCase):
    def test_grounded_finding_kept_and_tool_field_stripped(self):
        kept, refused = sv.ground_findings([finding()], CALLS)
        self.assertEqual(refused, [])
        self.assertEqual(kept[0]["evidence"], [{"seq": 2, "record": "2026-10-31/SL-3/daily_full ended 23:45"}])

    def test_unknown_seq_dropped(self):
        kept, refused = sv.ground_findings([finding(evidence=[{"seq": 9, "record": "2026-10-31/SL-3/daily_full"}])],
                                           CALLS)
        self.assertEqual(kept, [])
        self.assertEqual(len(refused), 2)        # the evidence item, then the finding left without evidence
        self.assertIn("not a tool call", refused[0]["reason"])
        self.assertIn("without evidence", refused[1]["reason"])

    def test_wrong_tool_dropped(self):
        kept, refused = sv.ground_findings(
            [finding(evidence=[{"seq": 1, "tool": "twin_events", "record": "2026-10-28/SL-3/deep"}])], CALLS)
        self.assertEqual(kept, [])
        self.assertIn("names twin_events", refused[0]["reason"])

    def test_record_id_not_in_answer_dropped(self):
        kept, refused = sv.ground_findings(
            [finding(evidence=[{"seq": 2, "record": "CIP-99999-XX9 not signed"}])], CALLS)
        self.assertEqual(kept, [])
        self.assertIn("['CIP-99999-XX9'] not in that tool answer", refused[0]["reason"])

    def test_one_bad_item_keeps_the_finding(self):
        ev = [{"seq": 1, "record": "2026-10-28/SL-3/deep"}, {"seq": 5, "record": "x"}]
        kept, refused = sv.ground_findings([finding(evidence=ev)], CALLS)
        self.assertEqual([e["seq"] for e in kept[0]["evidence"]], [1])
        self.assertEqual(len(refused), 1)

    def test_invented_lot_removed(self):
        kept, refused = sv.ground_findings([finding(lots=["L263053A", "L999999Z"])], CALLS)
        self.assertEqual(kept[0]["lots"], ["L263053A"])
        self.assertEqual(refused[0]["lot"], "L999999Z")

    def test_quoted_time_in_cited_answer_kept(self):
        kept, refused = sv.ground_findings(
            [finding(text="The clean ended at 2026-10-31T23:45, before the sample.")], CALLS)
        self.assertEqual((len(kept), refused), (1, []))

    def test_quoted_time_not_in_cited_answers_drops_the_finding(self):
        # 2026-10-31T23:45 is only in seq 2's answer; the finding cites seq 1 alone.
        kept, refused = sv.ground_findings(
            [finding(text="The clean ended at 2026-10-31T23:45, after 2026-10-28T22:30.",
                     evidence=[{"seq": 1, "record": "2026-10-28/SL-3/deep"}])], CALLS)
        self.assertEqual(kept, [])
        self.assertIn("2026-10-28T22:30, 2026-10-31T23:45", refused[0]["reason"])

    def test_proposal_needs_change_and_finding_has_none(self):
        kept, refused = sv.ground_findings([finding(kind="proposal", proposed_change=None)], CALLS)
        self.assertEqual(kept, [])
        kept, _ = sv.ground_findings([finding(kind="finding", proposed_change="widen")], CALLS)
        self.assertIsNone(kept[0]["proposed_change"])
        kept, _ = sv.ground_findings([finding(kind="proposal", proposed_change="Widen the\nwindow.")], CALLS)
        self.assertEqual(kept[0]["proposed_change"], "Widen the window.")


WINDOW_CALLS = CALLS + [
    {"seq": 3, "tool": "twin_events", "args": {"subject": "SL-3", "from": "2026-10-26T00:00", "to": "2026-11-03T15:00"},
     "answer": '[{"ref_id":"2026-10-31/SL-3/daily_full","t_event":"2026-10-31T23:45","lot":"L263053AB"}]'},
    {"seq": 4, "tool": "twin_trace", "args": {"lots": "L263053A"},
     "answer": "ANSWER WITHHELD BY THE HARNESS. The answer of twin_trace for 2026-10-31/SL-3/daily_full was "
               "400000 characters."},
]


class StricterEvidence(unittest.TestCase):
    """Part 3 (16 November 2026). Each case was kept by the check before this change."""

    def test_a_every_id_of_the_record_must_be_in_the_cited_answer(self):
        kept, refused = sv.ground_findings([finding(evidence=[
            {"seq": 2, "record": "2026-10-31/SL-3/daily_full, then CIP-99999-XX9"}])], CALLS)
        self.assertEqual(kept, [])
        self.assertIn("['CIP-99999-XX9'] not in that tool answer", refused[0]["reason"])

    def test_a_a_record_with_no_id_is_refused(self):
        kept, refused = sv.ground_findings([finding(evidence=[{"seq": 2, "record": "the clean ended late"}])], CALLS)
        self.assertEqual(kept, [])
        self.assertIn("names no record id", refused[0]["reason"])

    def test_a_a_withheld_reading_is_refused(self):
        kept, refused = sv.ground_findings([finding(lots=[], evidence=[
            {"seq": 4, "record": "2026-10-31/SL-3/daily_full"}])], WINDOW_CALLS)
        self.assertEqual(kept, [])
        self.assertIn("withheld by the harness", refused[0]["reason"])

    def test_b_a_time_only_in_the_agents_own_arguments_is_not_support(self):
        f = finding(lots=[], text="Events from 2026-10-26T00:00 show the clean.",
                    evidence=[{"seq": 3, "record": "2026-10-31/SL-3/daily_full"}])
        kept, refused = sv.ground_findings([f], WINDOW_CALLS)
        self.assertEqual(kept, [])
        self.assertIn("2026-10-26T00:00", refused[-1]["reason"])
        self.assertEqual(sv.unsupported(["The window opened 2026-10-26T00:00."], [], [WINDOW_CALLS[2]]),
                         ["time 2026-10-26T00:00 is in no answer it cites"])
        # the run's own clock, from the task the Supervisor wrote, is still allowed
        f = finding(lots=[], text="At 2026-11-03T15:00 the clean is the last one.",
                    evidence=[{"seq": 3, "record": "2026-10-31/SL-3/daily_full"}])
        self.assertEqual(len(sv.ground_findings([f], WINDOW_CALLS, known="as_of 2026-11-03T15:00")[0]), 1)
        self.assertEqual(sv.ground_findings([f], WINDOW_CALLS)[0], [])

    def test_b_the_window_a_cited_call_read_is_allowed_as_a_pair(self):
        # Coordinator, 16 November 2026: both `from` and `to` of a cited call named = the window it read.
        pair = "Events from 2026-10-26T00:00 to 2026-11-03T15:00 show the clean."
        f = finding(lots=[], text=pair, evidence=[{"seq": 3, "record": "2026-10-31/SL-3/daily_full"}])
        self.assertEqual(len(sv.ground_findings([f], WINDOW_CALLS)[0]), 1)
        # the same pair is not support when the finding does not cite that call
        f = finding(lots=[], text=pair, evidence=[{"seq": 2, "record": "2026-10-31/SL-3/daily_full"}])
        self.assertEqual(sv.ground_findings([f], WINDOW_CALLS)[0], [])
        self.assertEqual(sv.unsupported([pair], [], [WINDOW_CALLS[2]]), [])
        self.assertEqual(sv.unsupported(["Events from 2026-10-26T00:00 show it."], [], [WINDOW_CALLS[2]]),
                         ["time 2026-10-26T00:00 is in no answer it cites"])

    def test_a_full_times_are_left_to_the_time_rule(self):
        calls = [{"seq": 1, "tool": "twin_scope", "args": {}, "answer": '{"SL-3":{"from":"2026-10-29T00:10"}}'},
                 CALLS[1]]
        ev = [{"seq": 2, "record": "2026-10-31/SL-3/daily_full started after 2026-10-29T00:10"},
              {"seq": 1, "record": "SL-3 window from 2026-10-29T00:10"}]
        kept, refused = sv.ground_findings([finding(evidence=ev)], calls)
        self.assertEqual(([e["seq"] for e in kept[0]["evidence"]], refused), ([2, 1], []))
        kept, refused = sv.ground_findings([finding(evidence=ev[:1])], calls)   # no cited answer holds the time
        self.assertEqual(kept, [])
        self.assertIn("2026-10-29T00:10", refused[-1]["reason"])
        # a record naming only times: its times are its ids, checked in its own answer
        only = [{"seq": 1, "record": "window from 2026-10-29T00:10"}]
        self.assertEqual(len(sv.ground_findings([finding(lots=[], evidence=only)], calls)[0]), 1)
        only = [{"seq": 2, "record": "window from 2026-10-29T00:10"}]
        self.assertIn("['2026-10-29T00:10'] not in", sv.ground_findings([finding(lots=[], evidence=only)], calls)[1][0]["reason"])

    def test_a_a_short_id_is_checked_and_a_joined_id_is_refused(self):
        calls = [{"seq": 1, "tool": "twin_events", "args": {}, "answer": '[{"subject":"SL-3","line":"LN-5","m":"GR-5"}]'}]
        ok = sv.ground_findings([finding(lots=[], evidence=[{"seq": 1, "record": "SL-3 events: cleans only"}])], calls)
        self.assertEqual((len(ok[0]), ok[1]), (1, []))
        for record, missing in (("SL-4 events: cleans only", "SL-4"), ("GR-5/LN-5 offcut window", "GR-5/LN-5")):
            kept, refused = sv.ground_findings([finding(lots=[], evidence=[{"seq": 1, "record": record}])], calls)
            self.assertEqual(kept, [], record)
            self.assertIn(missing, refused[0]["reason"])

    def test_c_a_lot_must_stand_whole_in_an_answer_the_finding_cites(self):
        ev3 = [{"seq": 3, "record": "2026-10-31/SL-3/daily_full"}]
        kept, refused = sv.ground_findings([finding(lots=["L263053A"], evidence=ev3)], WINDOW_CALLS)
        self.assertEqual(kept[0]["lots"], [])               # only L263053AB is in seq 3: a longer id
        self.assertEqual(refused[0]["lot"], "L263053A")
        kept, refused = sv.ground_findings([finding(lots=["L263043A"])], CALLS)
        self.assertEqual(kept[0]["lots"], [])               # in seq 1, which the finding does not cite
        self.assertIn("cites (seq [2])", refused[0]["reason"])
        kept, refused = sv.ground_findings([finding(lots=["L263053A"])], CALLS)
        self.assertEqual((kept[0]["lots"], refused), (["L263053A"], []))


class RecordBuilding(unittest.TestCase):
    RESULT = {"runner": "github-copilot-sdk 1.0.31", "provider": "github-copilot", "model": "claude-sonnet-5.5",
              "system": "s", "prompt": "p", "answer": "{}", "input_tokens": 10, "output_tokens": 2, "cost": None,
              "cost_note": "Copilot subscription.", "wall_started": "2026-11-15T22:10:03Z", "wall_seconds": 4.2,
              "tool_calls": CALLS, "refused": [{"tool": "powershell"}], "_model_calls": 2}

    def test_record_has_exactly_the_contract_fields(self):
        rec = sv.build_record("r", "2026-11-03T15:00", "AR-lot-scoping-CASE/S-26-1159-1", "lot-scoping",
                              "CASE/S-26-1159", self.RESULT, [finding()], [{"reason": "dropped"}])
        self.assertEqual(set(rec), {"run", "as_of", "agent_run"})
        ar = rec["agent_run"]
        self.assertEqual(set(ar), {"agent_run_id", "agent", "case_id", "status", *sv.CONTRACT_FIELDS, "findings"})
        # Wave 5, task 5D (rewritten on purpose): every refusal also carries kind and what; nothing else changes.
        self.assertEqual(ar["refused"], [{"tool": "powershell", "kind": "other", "what": "tool powershell"},
                                         {"reason": "dropped", "kind": "other", "what": "dropped"}])
        self.assertEqual([c["seq"] for c in ar["tool_calls"]], [1, 2])
        self.assertEqual(set(ar["tool_calls"][0]), {"seq", "tool", "args", "answer"})

    def test_failed_run_has_no_findings(self):
        rec = sv.build_record("r", "t", "id", "lot-scoping", "c", self.RESULT, [finding()], status="failed",
                              answer="Run failed: timeout")
        self.assertEqual(rec["agent_run"]["findings"], [])
        self.assertEqual(rec["agent_run"]["answer"], "Run failed: timeout")

    def test_failed_before_any_call_still_valid(self):
        base = {"runner": "x", "provider": "github-copilot", "model": "m", "system": "s", "prompt": "p",
                "answer": "", "input_tokens": 0, "output_tokens": 0, "cost": None, "cost_note": None,
                "wall_started": None, "wall_seconds": None, "tool_calls": [], "refused": []}
        ar = sv.build_record("r", "t", "id", "lot-scoping", "c", base, [], status="failed", answer="x")["agent_run"]
        self.assertTrue(ar["wall_started"].endswith("Z"))
        self.assertTrue(ar["cost_note"])
        self.assertEqual(ar["wall_seconds"], 0.0)

    def test_agent_run_id_keeps_the_case_id_and_counts_up(self):
        self.assertEqual(sv.next_agent_run_id("lot-scoping", "CASE/S-26-1159", set()),
                         "AR-lot-scoping-CASE/S-26-1159-1")
        existing = {"AR-lot-scoping-CASE/S-26-1159-1", "AR-lot-scoping-CASE/S-26-1159-2",
                    "AR-root-cause-CASE/S-26-1159-7"}
        self.assertEqual(sv.next_agent_run_id("lot-scoping", "CASE/S-26-1159", existing),
                         "AR-lot-scoping-CASE/S-26-1159-3")

    def test_saved_file_and_local_ids(self):
        rec = sv.build_record("r", "t", "AR-lot-scoping-CASE/S-26-1159-1", "lot-scoping", "CASE/S-26-1159",
                              self.RESULT, [finding()])
        with tempfile.TemporaryDirectory() as out:
            path = sv.save(rec, out)
            self.assertEqual(path.name, "AR-lot-scoping-CASE-S-26-1159-1.json")
            self.assertEqual(sv.local_agent_run_ids(out, "r"), {"AR-lot-scoping-CASE/S-26-1159-1"})


class Harness(unittest.TestCase):
    FOUNDRY = {"TWIN_AGENT_PROVIDER": "foundry", "TWIN_AGENT_BASE_URL": "https://name.openai.azure.com"}

    def test_provider_switch(self):
        self.assertEqual(harness.provider_settings(env={}), ("github-copilot", "claude-sonnet-5.5", None))
        label, model, cfg = harness.provider_settings(env={
            "TWIN_AGENT_PROVIDER": "foundry", "TWIN_AGENT_MODEL": "gpt-x", "TWIN_AGENT_BASE_URL": "https://e/",
            "TWIN_AGENT_DEPLOYMENT": "dep"})
        self.assertEqual((label, model, cfg["type"], cfg["wire_model"], cfg["model_id"], cfg["base_url"]),
                         ("foundry", "gpt-x", "azure", "dep", "gpt-x", "https://e/"))
        _, _, cfg = harness.provider_settings(env={"TWIN_AGENT_PROVIDER": "foundry", "TWIN_AGENT_BASE_URL": "u"})
        self.assertTrue(callable(cfg["bearer_token_provider"]))
        with self.assertRaises(ValueError):
            harness.provider_settings(env={"TWIN_AGENT_PROVIDER": "foundry"})
        with self.assertRaises(ValueError):
            harness.provider_settings(env={"TWIN_AGENT_PROVIDER": "elsewhere"})

    def test_foundry_openai_deployment_uses_the_responses_route_unless_told_otherwise(self):
        def wire(**extra):
            return harness.provider_settings(env={**self.FOUNDRY, **extra})[2].get("wire_api")
        self.assertEqual(wire(), "responses")                                     # type azure, the default
        self.assertEqual(wire(TWIN_AGENT_PROVIDER_TYPE="openai"), "responses")
        self.assertEqual(wire(TWIN_AGENT_WIRE_API="completions"), "completions")  # still the user's choice
        self.assertIsNone(wire(TWIN_AGENT_PROVIDER_TYPE="anthropic"))             # not an OpenAI route
        self.assertEqual(wire(TWIN_AGENT_PROVIDER_TYPE="anthropic", TWIN_AGENT_WIRE_API="responses"), "responses")
        self.assertNotIn("azure", harness.provider_settings(env=self.FOUNDRY)[2])  # no API version: the v1 route
        cfg = harness.provider_settings(env={**self.FOUNDRY, "TWIN_AGENT_API_VERSION": "2026-01-01"})[2]
        self.assertEqual(cfg["azure"], {"api_version": "2026-01-01"})

    def test_foundry_takes_the_sign_in_and_refuses_a_key(self):
        cfg = harness.provider_settings(env=self.FOUNDRY)[2]
        self.assertIs(cfg["bearer_token_provider"], harness._az_token)
        self.assertNotIn("api_key", cfg)
        with self.assertRaises(ValueError) as refusal:
            harness.provider_settings(env={**self.FOUNDRY, "TWIN_AGENT_API_KEY": "k"})
        self.assertIn("keys disabled", str(refusal.exception))
        self.assertNotIn("'k'", str(refusal.exception))
        # the Copilot route does not look at the variable at all
        self.assertIsNone(harness.provider_settings(env={"TWIN_AGENT_API_KEY": "k"})[2])

    def test_token_is_asked_once_kept_until_it_expires_and_asked_again_when_az_fails(self):
        asked, clock = [], [1000.0]

        def az(command, **_):
            asked.append(command)
            if len(asked) == 1:
                raise OSError("az did not start")
            return type("Done", (), {"stdout": json.dumps(["token-%d" % len(asked), clock[0] + 3600])})()
        real_run, real_time, saved = harness.subprocess.run, harness.time.time, dict(harness._TOKEN)
        harness.subprocess.run, harness.time.time = az, lambda: clock[0]
        harness._TOKEN.update(value=None, until=0.0)
        try:
            self.assertEqual(harness._az_token(), "token-2")              # the first try failed, the second answered
            self.assertEqual((len(asked), asked[1][1:3]), (2, ["account", "get-access-token"]))
            self.assertIn(harness.FOUNDRY_SCOPE, asked[1])
            self.assertFalse(any("login" in part for part in asked[1]))     # the harness never signs in
            clock[0] += 3000
            self.assertEqual(harness._az_token(), "token-2")              # kept: no new `az`
            self.assertEqual(len(asked), 2)
            clock[0] += 400                                               # inside its last five minutes
            self.assertEqual(harness._az_token(), "token-3")
        finally:
            harness.subprocess.run, harness.time.time = real_run, real_time
            harness._TOKEN.update(saved)

    def test_recorder_numbers_calls_and_refuses_others(self):
        rec = harness._Recorder(lot_scoping.TOOLS)
        self.assertEqual(rec.on_pre_tool_use({"toolName": "twin-twin_scope"}, {})["permissionDecision"], "allow")
        self.assertEqual(rec.on_pre_tool_use({"toolName": "powershell", "toolArgs": {}}, {})["permissionDecision"],
                         "deny")
        self.assertEqual(rec.on_pre_tool_use({"toolName": "twin-twin_select"}, {})["permissionDecision"], "deny")
        out = rec.on_post_tool_use({"toolName": "twin-twin_scope", "toolArgs": '{"run":"r"}',
                                    "toolResult": {"textResultForLlm": "ANSWER"}}, {})
        self.assertIn("seq 1", out["additionalContext"])
        self.assertNotIn("modifiedResult", out)
        self.assertEqual(rec.tool_calls, [{"seq": 1, "tool": "twin_scope", "args": {"run": "r"}, "answer": "ANSWER"}])
        self.assertEqual(len(rec.refused), 2)

    def test_a_module_budget_refuses_the_ninth_call_and_others_keep_sixty(self):
        from agents.twin_agents import chat

        def calls(rec, n):
            out = [rec.on_pre_tool_use({"toolName": "twin-twin_scope", "toolArgs": {}}, {}) for _ in range(n)]
            return [o["permissionDecision"] for o in out], out
        rec = harness._Recorder(chat.TOOLS, max_calls=chat.MAX_CALLS)
        decided, out = calls(rec, 10)
        self.assertEqual(decided, ["allow"] * 8 + ["deny"] * 2)
        reason = out[8]["permissionDecisionReason"]
        self.assertEqual(reason, harness.over_budget(8))
        for words in ("8 readings", "Call no more tools", "answer now", "return no finding"):
            self.assertIn(words, reason)
        self.assertEqual([r["reason"] for r in rec.refused], [reason, reason])
        other = harness._Recorder(lot_scoping.TOOLS)                       # no budget of its own
        decided, out = calls(other, 61)
        self.assertEqual(decided, ["allow"] * 60 + ["deny"])
        self.assertIn("60 readings its record can hold", out[60]["permissionDecisionReason"])
        self.assertIsNone(harness._Recorder(lot_scoping.TOOLS, max_calls=500).max_calls)   # never above 60


def _ledger():
    harness.ledger_limits()                      # puts backend/twin on the import path
    import twin_server
    return twin_server


def _read(rec, tool, answer, args=None):
    """One tool call through the recorder, as the runtime makes it. Returns what the hook answers."""
    rec.on_pre_tool_use({"toolName": "twin-" + tool, "toolArgs": args or {}}, {})
    return rec.on_post_tool_use({"toolName": "twin-" + tool, "toolArgs": args or {"run": "r"}, "toolResult": {
        "textResultForLlm": answer, "resultType": "success", "structuredContent": {"data": answer},
        "sessionLog": answer, "contents": [{"type": "text", "text": answer}]}}, {})


class EveryRunFitsTheLedger(unittest.TestCase):
    """The harness never hands a model a reading the ledger could not keep (no model, no server)."""

    def test_the_limits_are_the_ledgers_own(self):
        server, limits = _ledger(), harness.ledger_limits()
        self.assertEqual(limits, {"answer_chars": server.AGENT_TOOL_ANSWER_LIMIT,
                                  "tool_calls": server.AGENT_TOOL_CALLS_LIMIT,
                                  "body_bytes": server.AGENT_BODY_LIMIT})
        self.assertEqual(harness._Recorder(lot_scoping.TOOLS).limits, limits)

        def record(chars, calls=1):
            result = {"runner": "x", "provider": "foundry", "model": "m", "system": "s", "prompt": "p",
                      "answer": "a", "input_tokens": 1, "output_tokens": 1, "cost": None, "cost_note": "none",
                      "wall_started": "2026-11-16T09:00:00Z", "wall_seconds": 1.0, "refused": [],
                      "tool_calls": [{"seq": n, "tool": "twin_scope", "args": {}, "answer": "x" * chars}
                                     for n in range(1, calls + 1)]}
            return sv.build_record("r", "2026-11-03T15:00", "AR-1", "lot-scoping", "CASE/S", result, [])["agent_run"]
        server._agent_record(record(limits["answer_chars"]))                  # at the limit: the ledger takes it
        with self.assertRaises(server.APIError):                              # one more: the ledger refuses
            server._agent_record(record(limits["answer_chars"] + 1))
        server._agent_record(record(10, limits["tool_calls"]))
        with self.assertRaises(server.APIError):
            server._agent_record(record(10, limits["tool_calls"] + 1))

    def test_a_reading_too_large_is_refused_not_cut(self):
        rec = harness._Recorder(lot_scoping.TOOLS)
        limit = rec.limits["answer_chars"]
        whole = _read(rec, "twin_scope", "a" * limit)                         # exactly what the ledger holds
        self.assertNotIn("modifiedResult", whole)
        self.assertEqual(len(rec.tool_calls[0]["answer"]), limit)
        out = _read(rec, "twin_trace", "L263011A " * 40000, {"lots": "L263011A,L263011B"})
        given = out["modifiedResult"]
        self.assertEqual(set(given), {"textResultForLlm", "resultType"})       # no other copy of the answer
        text = given["textResultForLlm"]
        self.assertEqual(rec.tool_calls[1], {"seq": 2, "tool": "twin_trace", "args": {"lots": "L263011A,L263011B"},
                                             "answer": text})                # the record holds what the model got
        self.assertLess(len(text), 600)
        for words in ("WITHHELD", "twin_trace", "360000 characters", "at most %d" % limit, "fewer lots"):
            self.assertIn(words, text)
        self.assertNotIn("L263011A", text)                                    # nothing of the answer, not a part
        self.assertIn("do not cite", out["additionalContext"])
        self.assertEqual([r["seq"] for r in rec.refused], [2])
        self.assertIn("360000 characters", rec.refused[0]["reason"])
        self.assertIn('brief="1"', harness.withheld("twin_scope", limit + 1, limit))
        self.assertIn("brief form", harness.withheld("twin_cold_store", limit + 1, limit))   # no hint of its own

    def test_a_withheld_reading_is_evidence_of_nothing(self):
        rec = harness._Recorder(lot_scoping.TOOLS)
        _read(rec, "twin_trace", '{"lot":"L263011A","t":"2026-10-31T23:21"}' + " " * rec.limits["answer_chars"])
        kept, refused = sv.ground_findings([finding(lots=["L263011A"], evidence=[
            {"seq": 1, "tool": "twin_trace", "record": "L263011A was shipped"}])], rec.tool_calls)
        self.assertEqual(kept, [])
        self.assertTrue(any("withheld by the harness" in str(r.get("reason")) for r in refused))

    def test_the_fullest_run_the_harness_allows_is_accepted_by_the_ledger(self):
        server = _ledger()
        rec = harness._Recorder(lot_scoping.TOOLS)
        # The worst text for the record's size: every character needs six bytes as JSON.
        answer = "\u00f8" * rec.limits["answer_chars"]
        for n in range(rec.limits["tool_calls"] + 5):
            if rec.on_pre_tool_use({"toolName": "twin-twin_events", "toolArgs": {}}, {})["permissionDecision"] == "allow":
                rec.on_post_tool_use({"toolName": "twin-twin_events", "toolArgs": {"n": n},
                                      "toolResult": {"textResultForLlm": answer}}, {})
        self.assertEqual(len(rec.tool_calls), rec.limits["tool_calls"])       # the 61st call is refused
        whole = [c for c in rec.tool_calls if c["answer"] == answer]
        self.assertEqual(len(whole), 1)                                       # 1.8 MB: a second would pass 3 MB
        self.assertTrue(all("WITHHELD" in c["answer"] and "already fill" in c["answer"]
                            for c in rec.tool_calls if c["answer"] != answer))
        self.assertIn("Call no more tools", rec.refused[-1]["reason"])
        result = {"runner": "x", "provider": "foundry", "model": "m", "system": "s" * 100000, "prompt": "p" * 100000,
                  "answer": "a" * 300000, "input_tokens": 1, "output_tokens": 1, "cost": None, "cost_note": "none",
                  "wall_started": "2026-11-16T09:00:00Z", "wall_seconds": 1.0,
                  "tool_calls": rec.tool_calls, "refused": rec.refused}
        record = sv.build_record("r", "2026-11-03T15:00", "AR-1", "lot-scoping", "CASE/S", result, [])
        server._agent_record(record["agent_run"])                             # every field within its limit
        self.assertLess(len(json.dumps(record).encode("utf-8")), rec.limits["body_bytes"])

    def test_many_ordinary_readings_stay_whole_until_the_record_is_full(self):
        rec = harness._Recorder(lot_scoping.TOOLS, limits={"answer_chars": 1000, "tool_calls": 60, "body_bytes": 4000})
        self.assertEqual(rec.budget, 3000)
        outs = [_read(rec, "twin_cleans", "c" * 900) for _ in range(5)]
        self.assertEqual(["modifiedResult" in o for o in outs], [False, False, False, True, True])
        self.assertIn("already fill", rec.tool_calls[3]["answer"])
        whole = sum(len(json.dumps(c)) for c in rec.tool_calls if "WITHHELD" not in c["answer"])
        self.assertLessEqual(whole, rec.budget)                               # the answers kept whole fit


class _Event:
    def __init__(self, kind, **data):
        self.type = type("Kind", (), {"value": kind})()
        self.data = type("Data", (), data)()


class EveryReadingFitsTheConversation(unittest.TestCase):
    """The runtime cuts a conversation that passes its token limit; the harness does not let a
    reading take it there, and says so in the record when the runtime cut all the same."""

    def test_no_limit_known_means_no_check(self):
        rec = harness._Recorder(lot_scoping.TOOLS)
        self.assertNotIn("modifiedResult", _read(rec, "twin_trace", "t" * 290000))

    def test_a_reading_that_would_pass_the_limit_is_withheld(self):
        rec = harness._Recorder(lot_scoping.TOOLS)
        rec.on_event(_Event("session.usage_info", token_limit=128000, current_tokens=3000))
        self.assertNotIn("modifiedResult", _read(rec, "twin_scope", "s" * 132000))    # about 53,000 tokens
        self.assertNotIn("modifiedResult", _read(rec, "twin_cleans", "c" * 18000))
        out = _read(rec, "twin_trace", "t" * 100000)
        text = out["modifiedResult"]["textResultForLlm"]
        # 3000 + 52800 + 7200 = 63000 tokens held; 80% of 128000 = 102400 may be held; 98500 characters fit
        for words in ("WITHHELD", "100000 characters", "about 40000 tokens", "holds about 63000 tokens",
                      "only up to 102400", "About 98500 characters", "fewer lots", "say what you did not read"):
            self.assertIn(words, text)
        self.assertEqual(rec.tool_calls[2]["answer"], text)
        self.assertIn("would not fit the conversation", rec.refused[0]["reason"])
        self.assertNotIn("modifiedResult", _read(rec, "twin_trace", "t" * 30000))     # a narrower call still fits
        # the runtime's own count replaces the estimate at the next model call
        rec.on_event(_Event("session.usage_info", token_limit=128000, current_tokens=95000))
        self.assertIn("modifiedResult", _read(rec, "twin_samples", "s" * 26000))
        self.assertNotIn("modifiedResult", _read(rec, "twin_results", "r" * 800))

    def test_a_cut_by_the_runtime_is_said_in_the_record(self):
        rec = harness._Recorder(lot_scoping.TOOLS)
        _read(rec, "twin_scope", "s")
        rec.on_event(_Event("session.compaction_start", token_limit=128000, current_tokens=154246))
        self.assertEqual(rec.refused[0]["runtime"], "session.compaction_start")
        self.assertEqual(rec.refused[0]["after_seq"], 1)
        for words in ("After reading 1", "remove or summarise", "held 154246 tokens", "limit is 128000"):
            self.assertIn(words, rec.refused[0]["reason"])
        rec.on_event(_Event("session.warning", message="slow"))
        self.assertEqual(len(rec.refused), 1)                 # a warning is for the log, not for the record
        self.assertEqual([n["event"] for n in rec.notices], ["session.compaction_start", "session.warning"])
        # issue #41: a model call the runtime gave up and tried again is in the log, with each call's seconds
        rec.on_event(_Event("assistant.turn_retry", reason="streaming_error"))
        rec.on_event(_Event("assistant.usage", model="m", input_tokens=1, output_tokens=2, duration=timedelta(seconds=162.94)))
        self.assertEqual(rec.notices[-1]["event"], "assistant.turn_retry")
        self.assertEqual(len(rec.refused), 1)
        self.assertEqual(rec.usage[-1]["seconds"], 162.9)


class _Patched:
    """Set attributes for one test and put them back (no server, no model)."""
    def __init__(self, *triples):
        self.triples, self.saved = triples, []

    def __enter__(self):
        for obj, name, value in self.triples:
            self.saved.append((obj, name, getattr(obj, name)))
            setattr(obj, name, value)
        return self

    def __exit__(self, *exc):
        for obj, name, value in reversed(self.saved):
            setattr(obj, name, value)


SNAP = "2026-11-03T15:00"
CASE_ROW = {"case_id": "CASE/S-26-1159", "sample_id": "S-26-1159", "opened_at": "2026-11-03T09:16",
            "snapshot_at": SNAP, "scope": {"affected": ["L263053A"], "uncertain": ["L263043A"], "suspect": [],
                                           "counts": {"affected": 1, "uncertain": 1, "suspect": 0}}}


def _args(out, **over):
    import argparse
    a = argparse.Namespace(base="http://127.0.0.1:1", run="r", agent=lot_scoping.AGENT, case=None, message=None,
                           again=False, out=out, model=None, timeout=1.0, question_file=None)
    for k, v in over.items():
        setattr(a, k, v)
    return a


def _quiet(fn, *args):
    """Run fn, return (its result or the SystemExit, what it printed)."""
    import contextlib
    import io
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try:
            value = fn(*args)
        except SystemExit as exc:
            value = exc
    return value, buf.getvalue()


class NoRunLostInSilence(unittest.TestCase):
    """Part 1 (16 November 2026): a run that is not in the ledger says so and returns failure."""
    RESULT = dict(RecordBuilding.RESULT, answer=json.dumps({"findings": [finding()]}))

    def run_execute(self, cursors, post=(True, "posted: {}")):
        posted, clocks = [], list(cursors[1:])          # cursors[0]: the as_of the run started at
        with tempfile.TemporaryDirectory() as out, _Patched(
                (harness, "run_agent", lambda *a, **k: dict(self.RESULT)),
                (sv, "run_cursor", lambda base, run: clocks.pop(0)),
                (sv, "post_record", lambda base, rec: posted.append(rec) or post)):
            code, text = _quiet(sv.execute, _args(out), lot_scoping, cursors[0], "AR-lot-scoping-C-1", "C", "p")
            files = list(Path(out).rglob("*.json"))
        return code, text, posted, files

    def test_posted_run_returns_0(self):
        code, text, posted, files = self.run_execute([SNAP, SNAP])
        self.assertEqual((code, len(posted), len(files)), (0, 1, 1))
        self.assertNotIn("NOT IN THE LEDGER", text)

    def test_a_refused_post_returns_failure_and_names_the_file_and_the_reason(self):
        code, text, posted, files = self.run_execute([SNAP, SNAP], post=(False, "POST /api/agent-runs failed: 400 "
                                                                           "as_of is not the cursor"))
        self.assertEqual(code, 2)
        self.assertIn("NOT IN THE LEDGER", text)
        self.assertIn(str(files[0].name), text)
        self.assertIn("as_of is not the cursor", text)

    def test_a_clock_that_moved_is_not_posted(self):
        code, text, posted, files = self.run_execute([SNAP, "2026-11-03T16:00"])
        self.assertEqual((code, posted, len(files)), (2, [], 1))
        self.assertIn("moved from %s to 2026-11-03T16:00" % SNAP, text)
        self.assertIn("NOT IN THE LEDGER", text)

    def test_known_ids_swallow_only_a_missing_route(self):
        for status in (404, 405):
            def missing(*a, **k):
                raise sv.ApiError(status, "no route")
            with _Patched((sv, "_request", missing)):
                self.assertEqual(sv.known_agent_run_ids("b", "r", SNAP), set())

        def broken(*a, **k):
            raise sv.ApiError(500, "database is locked")
        called = []
        with tempfile.TemporaryDirectory() as out, _Patched(
                (sv, "_request", broken), (sv, "run_cursor", lambda *a: SNAP),
                (sv, "run_cases", lambda *a: [CASE_ROW]),
                (harness, "run_agent", lambda *a, **k: called.append(1))):
            value, _ = _quiet(sv.run_once, _args(out))
        self.assertIsInstance(value, SystemExit)
        self.assertIn("500", str(value))
        self.assertIn("before the model", str(value))
        self.assertEqual(called, [])


FILTERED = ("JSON-RPC Error -32603: 400 The response was filtered due to the prompt triggering Azure OpenAI's "
            "content management policy.")
SIGN_IN = "JSON-RPC Error -32603: Authentication failed with provider at https://example.invalid/openai (HTTP 401)."


class LiveRunDefects(unittest.TestCase):
    """Found in live runs on the Foundry model, 16 November 2026."""

    def test_a_tool_named_with_the_server_prefix_is_the_recorded_call(self):
        prefixed = finding(evidence=[{"seq": 2, "tool": harness.SERVER + "-twin_events",
                                      "record": "2026-10-31/SL-3/daily_full ended 23:45"}])
        kept, refused = sv.ground_findings([prefixed], CALLS)
        self.assertEqual((len(kept), refused), (1, []))
        calls = [dict(c, tool=harness.SERVER + "-" + c["tool"]) for c in CALLS]     # prefix on the call's side
        self.assertEqual(len(sv.ground_findings([finding()], calls)[0]), 1)
        wrong = finding(evidence=[{"seq": 2, "tool": harness.SERVER + "-twin_scope",
                                   "record": "2026-10-31/SL-3/daily_full ended 23:45"}])
        kept, refused = sv.ground_findings([wrong], CALLS)
        self.assertEqual(kept, [])
        self.assertTrue(any("but that call was twin_events" in r["reason"] for r in refused))

    def test_the_failure_note_names_the_kind_of_error_only(self):
        self.assertEqual(sv.failure_note("RuntimeError: " + FILTERED),
                         "No model call completed: the model provider's content filter refused the request.")
        self.assertEqual(sv.failure_note("RuntimeError: " + SIGN_IN),
                         "No model call completed: the model refused the sign-in or the permission.")
        self.assertEqual(sv.failure_note("model timeout (attempt 2): no answer"),
                         "No model call completed: the model did not answer in time.")
        self.assertEqual(sv.failure_note("OSError: pipe closed"), "No model call completed.")
        self.assertEqual(sv.failure_note(None), "No model call completed.")

    def test_a_failed_run_records_the_fixed_sentence(self):
        for text, word in ((FILTERED, "content filter"), (SIGN_IN, "sign-in")):
            def refused(*a, **k):
                raise RuntimeError(text)
            with tempfile.TemporaryDirectory() as out, _Patched(
                    (harness, "run_agent", refused), (sv, "run_cursor", lambda base, run: SNAP),
                    (sv, "post_record", lambda base, rec: (True, "posted"))):
                code, _ = _quiet(sv.execute, _args(out), lot_scoping, SNAP, "AR-lot-scoping-C-1", "C", "p")
                record = json.loads(next(Path(out).rglob("*.json")).read_text(encoding="utf-8"))
            note = record["agent_run"]["cost_note"]
            self.assertEqual((code, record["agent_run"]["status"]), (1, "failed"))
            self.assertIn(word, note)
            self.assertNotIn("http", note)
            self.assertNotIn("JSON-RPC", note)


class CaseAgentsRouting(unittest.TestCase):
    """Part 2: the three case agents are registered and get what their own checks need."""

    def route(self, out, **over):
        seen = {}

        def execute(args, module, as_of, agent_run_id, case_id, prompt, subject=None):
            seen.update(module=module, agent_run_id=agent_run_id, prompt=prompt, subject=subject)
            return 0

        def no_route(*a, **k):
            raise sv.ApiError(404, "no route")
        with _Patched((sv, "_request", no_route), (sv, "run_cursor", lambda *a: SNAP),
                      (sv, "run_cases", lambda *a: [dict(CASE_ROW)]), (sv, "execute", execute),
                      (sv, "run_on_inbox", lambda *a: self.fail("inbox mode for a case agent"))):
            value, _ = _quiet(sv.run_once, _args(out, **over))
        return value, seen

    def test_registered(self):
        sv._register_case_agents()
        self.assertTrue({"chat", "regulatory-notification", "recall-coordination"} <= set(sv.AGENTS))

    def test_regulatory_notification_gets_the_case_id_and_prompt(self):
        from agents.twin_agents import regulatory_notification as rn
        with tempfile.TemporaryDirectory() as out:
            value, seen = self.route(out, agent=rn.AGENT)
        self.assertEqual((value, seen["module"]), (0, rn))
        self.assertEqual(seen["subject"], {"case_id": CASE_ROW["case_id"], "prompt": seen["prompt"]})
        self.assertIn("with in_force true counts", seen["prompt"])      # the server decides; no version passed

    def test_recall_coordination_gets_the_case(self):
        from agents.twin_agents import recall_coordination as rc
        with tempfile.TemporaryDirectory() as out:
            value, seen = self.route(out, agent=rc.AGENT)
        self.assertEqual(seen["subject"]["snapshot_at"], SNAP)
        self.assertEqual(seen["subject"]["case_id"], CASE_ROW["case_id"])
        self.assertIn("with in_force true counts", seen["prompt"])
        self.assertNotIn("scope version", seen["prompt"])
        self.assertIn("L263043A,L263053A", seen["prompt"])

    def test_chat_question_file(self):
        from agents.twin_agents import chat
        with tempfile.TemporaryDirectory() as out:
            q = Path(out) / "q.txt"
            for text in ("   \n", "x" * 1001):
                q.write_text(text, encoding="utf-8")
                value, seen = self.route(out, agent=chat.AGENT, question_file=str(q))
                self.assertIsInstance(value, SystemExit, text[:5])
                self.assertEqual(seen, {})
            value, seen = self.route(out, agent=chat.AGENT)
            self.assertIn("--question-file", str(value))
            q.write_text("  Where did lot L263053A go?\n", encoding="utf-8")
            # an earlier chat run on the case is no reason to refuse: each question is a new run
            sv.save(sv.build_record("r", SNAP, "AR-chat-CASE/S-26-1159-1", "chat", "CASE/S-26-1159",
                                    RecordBuilding.RESULT, []), out)
            value, seen = self.route(out, agent=chat.AGENT, question_file=str(q))
        self.assertEqual(value, 0)
        self.assertEqual(seen["agent_run_id"], "AR-chat-CASE/S-26-1159-2")
        self.assertIn('QUESTION: "Where did lot L263053A go?"', seen["prompt"])
        self.assertEqual(seen["subject"]["question"], "Where did lot L263053A go?")
        self.assertNotIn("L263053A go", seen["subject"]["known"])

    def test_exit_codes_say_whether_the_run_is_recorded(self):
        args = ["--base", "b", "--run", "r"]
        for outcome, code in ((0, 0), (1, 1), (2, 2), (SystemExit("No case X in this run."), 2),
                              (RuntimeError("boom"), 2)):
            def run_once(_args, outcome=outcome):
                if isinstance(outcome, BaseException):
                    raise outcome
                return outcome
            with _Patched((sv, "run_once", run_once)):
                value, text = _quiet(sv.main, args)
            self.assertEqual(value, code, outcome)
            if isinstance(outcome, BaseException):       # an int 2 was already explained by execute()
                self.assertIn("NOT IN THE LEDGER", text)

    def test_main_takes_question_file(self):
        captured = []
        with _Patched((sv, "run_once", lambda args: captured.append(args) or 0)):
            self.assertEqual(sv.main(["--base", "b", "--run", "r", "--agent", "chat", "--question-file", "q.txt"]), 0)
        self.assertEqual((captured[0].agent, captured[0].question_file), ("chat", "q.txt"))

    def test_chat_check_is_ground_answer_and_no_finding_is_a_completed_run(self):
        from agents.twin_agents import chat
        subject = {"question": "When did the clean end?", "known": "Case C in run r."}
        status, findings, refused, answer = sv.check_answer(chat, {"answer": '{"findings": []}', "tool_calls": CALLS},
                                                            subject)
        self.assertEqual((status, findings, refused, answer), ("completed", [], [], None))
        f = finding(lots=["L263053A"], title="agent's own words", text="Lot L263053A is in the affected group.",
                    evidence=[{"seq": 1, "tool": "twin_scope", "record": "L263053A affected"}])
        status, findings, refused, _ = sv.check_answer(chat, {"answer": json.dumps({"findings": [f]}),
                                                              "tool_calls": CALLS}, subject)
        self.assertEqual(status, "completed")
        self.assertEqual([x["title"] for x in findings], ["When did the clean end?"], refused)


class LeadReviewChecks(unittest.TestCase):
    """The lead's review of 16 November 2026: A (thousands separators) and G (a GLN is an id)."""
    TOTALS = [{"seq": 1, "tool": "twin_notice", "args": {},
               "answer": '{"totals":{"packs_in_cold_store":37860,"log_reduction":3.0},'
                         '"t":"2026-11-01T10:30","d":"2026-11-03"}'}]

    def faults(self, text):
        return sv.unsupported([text], [], self.TOTALS)

    def test_a_number_with_thousands_separators_is_one_number(self):
        for written in ("37,860", "37 860", "37 860", "37 860", "37 860", "37'860", "37.860"):
            self.assertEqual(self.faults("Our cold store holds %s packs." % written), [], written)

    def test_a_wrong_number_with_separators_is_refused(self):
        self.assertEqual(self.faults("Our cold store holds 37,861 packs."),
                         ["number 37,861 is in no answer it cites"])
        self.assertEqual(self.faults("Our cold store holds 37 861 packs."),
                         ["number 37 861 is in no answer it cites"])

    def test_a_decimal_keeps_its_meaning(self):
        self.assertEqual(self.faults("A 3.0 log reduction."), [])
        self.assertEqual(self.faults("A 5.5 log reduction."), ["number 5.5 is in no answer it cites"])

    def test_a_date_or_a_time_is_not_touched(self):
        self.assertEqual(self.faults("Taken 2026-11-01T10:30, at 10:30 on 1 November 2026; reported 2026-11-03."), [])
        self.assertEqual(self.faults("Taken on 2 November at 11:45."),
                         ["date or time 2 November is in no answer it cites",
                          "date or time 11:45 is in no answer it cites"])

    def test_two_numbers_with_a_plain_space_still_read_as_two(self):
        calls = [{"seq": 1, "tool": "twin_notice", "args": {}, "answer": '{"trucks":12,"packs":120}'}]
        self.assertEqual(sv.unsupported(["12 120 packs"], [], calls), [])

    def test_a_gln_is_an_id_of_an_evidence_item(self):
        calls = [{"seq": 1, "tool": "twin_notice", "args": {},
                  "answer": '{"customers":[{"customer_gln":"9521003000114","name":"Importer abroad"}]}'}]
        kept, refused = sv.ground_findings([finding(lots=[], evidence=[
            {"seq": 1, "tool": "twin_notice", "record": "9521003000114"}])], calls)
        self.assertEqual(len(kept), 1, refused)
        kept, refused = sv.ground_findings([finding(lots=[], evidence=[
            {"seq": 1, "tool": "twin_notice", "record": "9521003000999"}])], calls)
        self.assertEqual(kept, [])
        self.assertIn("['9521003000999'] not in that tool answer", refused[0]["reason"])

    def test_an_organism_must_be_named_by_a_cited_answer(self):
        report = [{"seq": 1, "tool": "twin_results", "args": {},
                   "answer": '[{"detail":{"result_text":"L. monocytogenes: detected per sponge"}}]'}]
        self.assertEqual(sv.organisms_unsupported(["Listeria monocytogenes was detected."], report), [])
        self.assertEqual(sv.organisms_unsupported(["Salmonella was detected."], report),
                         ["organism Salmonella is named in no answer it cites"])
        self.assertEqual(sv.organisms_unsupported(["A positive laboratory result."], []), [])


if __name__ == "__main__":
    unittest.main()
