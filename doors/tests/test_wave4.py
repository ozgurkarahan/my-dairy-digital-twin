"""Tests of wave 4: the one write (issue #2) and the first message when a case opens (issue #150).

Feature A, from the brief: the POST body and header the stub records; refusal for a non-owner; no Approve button
without TWIN_DOOR_TOKEN; a replayed click uses the same request_id and counts once; typed "approve" writes nothing;
local mode stays read-only.
Feature B: the first read is a baseline and sends nothing; a new case is sent once; the same case is not sent twice;
no conversation known means no send and no crash; the proactive send takes the SDK's agentic token path with the
same recipient ids as a normal reply.
The stub twin answers POST /api/actions as backend/TWIN-API.md says; no network, no real twin.
"""
import contextlib
import io
import os
import sys
import types
import unittest
from unittest import mock

from doors.agent import app, approve, real, who
from doors.core import cardbase, intents
from doors.core.intents import Intent
from doors.core.twin_client import TwinClient, TwinError
from doors.tests.stub_twin import FIXTURES, serve
from doors.tests.test_real_mode import (OTHER_PERSON, OWNER, TENANT, DoorCase, _Connector, _UserTokens, activity,
                                        base_environment, free_port, make_token, bearer, with_credential)

TOKEN = "t0k3n-for-tests-" + "x" * 32           # synthetic, at least 32 characters
CASE = "CASE/S-26-1159"
PID = "%s/start-investigation/%s/2026-11-03T15:00/1" % (CASE, CASE)
START_PROPOSAL = {"action": "start-investigation", "case_id": CASE, "proposal_id": PID,
                  "proposed_at": "2026-11-03T15:00", "retired_at": None, "target": CASE,
                  "reason": "Start the investigation (RP-01 §4.3): the case is open; nothing of the investigation "
                            "is due until a person confirms its start."}
ALLOWED = who.Allowed(TENANT, OWNER, "QA manager")


def with_token():
    return mock.patch.dict(os.environ, {"TWIN_DOOR_TOKEN": TOKEN})


def without_token():
    env = {k: v for k, v in os.environ.items() if k != "TWIN_DOOR_TOKEN"}
    return mock.patch.dict(os.environ, env, clear=True)


def texts(items):
    out = []
    for item in items:
        if isinstance(item, str):
            out.append(item)
        else:
            out.extend(b.get("text", "") for b in item.get("body", []))
    return "\n".join(out)


def actions_of(items):
    return [a for item in items if isinstance(item, dict) for a in item.get("actions", [])]


def posts(stub):
    return [r for r in stub.requests if r["method"] != "GET"]


@contextlib.contextmanager
def quiet():
    with contextlib.redirect_stderr(io.StringIO()):
        yield


class ApproveFlow(unittest.TestCase):
    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.stub = self.stack.enter_context(serve(FIXTURES / "alarm-A", door_token=TOKEN,
                                                   extra_proposals=[START_PROPOSAL]))
        self.client = TwinClient(self.stub.base, self.stub.run, timeout=10)
        self.stack.enter_context(quiet())

    def tearDown(self):
        self.stack.close()

    def confirm(self, activity_id="click-1", object_id=OWNER, name="Ozgur Karahan"):
        return approve.confirm(Intent("approve_confirm", PID), self.client, activity_id, object_id, name, ALLOWED)

    def test_the_post_body_and_header_as_recorded_by_the_stub(self):
        with with_token():
            items = self.confirm()
        [p] = posts(self.stub)
        self.assertEqual(p["path"], "/api/actions")
        self.assertEqual(p["authorization"], "Bearer " + TOKEN)
        self.assertEqual(p["content_type"], "application/json")
        self.assertEqual(p["body"], {
            "run": self.stub.run, "as_of": self.stub.cursor, "request_id": approve.request_id_of("click-1"),
            "action": "start-investigation", "target": CASE, "name": "Ozgur Karahan", "role": "QA manager",
            "proposal_id": PID, "channel": "teams", "signed_in_as": "Ozgur Karahan"})
        self.assertTrue(p["body"]["request_id"].startswith("teams-"))
        # read back from the decisions read, after the write
        later = self.stub.requests[self.stub.requests.index(p) + 1:]
        self.assertIn("/api/decisions", [r["path"] for r in later])
        said = texts(items)
        self.assertIn("through Teams, signed in as Ozgur Karahan", said)
        self.assertIn(cardbase.MARK_PERSON + " Decided by Ozgur Karahan (QA manager)", said)
        self.assertNotIn(TOKEN, said)

    def test_a_non_owner_is_refused_and_nothing_is_posted(self):
        with with_token():
            items = self.confirm(object_id=OTHER_PERSON)
        self.assertEqual(items, [approve.NOT_OWNER])
        self.assertEqual(posts(self.stub), [])
        with with_token():
            self.assertEqual(self.confirm(object_id=None), [approve.NOT_OWNER])
        self.assertEqual(posts(self.stub), [])

    def test_without_the_token_no_button_and_one_sentence(self):
        with without_token():
            self.assertFalse(approve.token_set())
            cards = app.answer(Intent("waiting"), self.client, None, approve.token_set())
            self.assertFalse([a for a in actions_of(cards) if a["data"].get("door") in intents.CARD_ONLY])
            self.assertEqual(approve.ask(Intent("approve", PID), self.client), [app.APPROVE_OFF])
            self.assertEqual(self.confirm(), [app.APPROVE_OFF])
            with self.assertRaises(TwinError):          # the client itself sends nothing without a token
                self.client.act("start-investigation", CASE, "teams-x", "n", "QA manager", "n", self.stub.cursor)
        self.assertEqual(posts(self.stub), [])

    def test_with_the_token_approve_then_the_confirmation_card(self):
        with with_token():
            cards = app.answer(Intent("waiting"), self.client, None, approve.token_set())
            buttons = [a for a in actions_of(cards) if a["data"].get("door") == "approve"]
            self.assertEqual([b["data"] for b in buttons], [{"door": "approve", "proposal": PID}])
            asked = approve.ask(intents.from_card(buttons[0]["data"]), self.client)
        said = texts(asked)
        self.assertIn("You approve: start the investigation of case %s, for 24 lots" % CASE, said)
        self.assertEqual([(a["title"], a["data"]) for a in actions_of(asked)],
                         [("Yes, approve", {"door": "approve_confirm", "proposal": PID}),
                          ("Cancel", {"door": "waiting"})])
        self.assertEqual(posts(self.stub), [], "asking must not write")

    def test_a_replayed_click_uses_the_same_request_id_and_counts_once(self):
        with with_token():
            first = self.confirm("click-7")
            again = self.confirm("click-7")
            other = self.confirm("click-8")
        ids = [p["body"]["request_id"] for p in posts(self.stub)]
        self.assertEqual(ids[0], ids[1])
        self.assertNotEqual(ids[1], ids[2])
        self.assertEqual(len(self.stub.decisions), 1)
        self.assertIn("already recorded", texts(again))
        self.assertIn("Decided by", texts(first))
        self.assertIn("already confirmed by Ozgur Karahan", texts(other))

    def test_local_mode_never_writes(self):
        with with_token():
            for data in ({"door": "approve", "proposal": PID}, {"door": "approve_confirm", "proposal": PID}):
                self.assertEqual(app.answer(intents.from_card(data), self.client), [app.APPROVE_OFF])
            for text in ("approve", "yes, approve", "approve_confirm"):
                app.answer(app.intent_of(text, None), self.client)
        self.assertEqual(posts(self.stub), [])

    def test_request_id_fits_the_twin(self):
        import re
        for aid in ("1:abc", "f:" + "z" * 500, "é"):
            self.assertRegex(approve.request_id_of(aid), r"^teams-[0-9a-f]{32}$")
            self.assertTrue(re.fullmatch(r"[A-Za-z0-9_-]{1,48}", approve.request_id_of(aid)))


# ================================================================ through real mode's application

def agentic_activity(**extra):
    a = activity(**extra)
    a["recipient"] = {"id": "28:agent-user", "name": "Incident Supervisor", "role": "agenticUser",
                      "agenticAppId": "a1a1a1a1-0000-0000-0000-000000000001",
                      "agenticUserId": "b2b2b2b2-0000-0000-0000-000000000002", "tenantId": TENANT}
    return a


class _AgenticFactory:
    """The SDK's own RestChannelServiceClientFactory, so its choice of token path runs unchanged; the token
    provider is a recorder, and the connector it would make is swapped for a recorder after the token is got."""

    def __init__(self, sent, asked):
        from microsoft_agents.hosting.core.rest_channel_service_client_factory import (
            RestChannelServiceClientFactory)

        class Provider:
            configuration = types.SimpleNamespace(ALT_BLUEPRINT_ID=None)

            async def get_agentic_user_token(self, tenant_id, instance_id, user_id, scopes):
                asked.append(("agentic user", tenant_id, instance_id, user_id))
                return "fake-agentic-token"

            async def get_agentic_instance_token(self, tenant_id, instance_id):
                asked.append(("agentic instance", tenant_id, instance_id))
                return "fake-instance-token", None

            async def get_access_token(self, audience, scopes):
                asked.append(("app", audience))
                return "fake-app-token"

        class Connections:
            def get_token_provider(self, identity, service_url):
                return Provider()

        self.real = RestChannelServiceClientFactory(Connections())
        self.sent = sent

    async def create_connector_client(self, context, claims_identity, service_url, audience, scopes=None,
                                      use_anonymous=False):
        await self.real.create_connector_client(context, claims_identity, service_url, audience, scopes,
                                                use_anonymous)
        return _Connector(self.sent)

    async def create_user_token_client(self, context, claims_identity, use_anonymous=False):
        return _UserTokens()


class RealModeWave4(DoorCase):
    """Real mode's aiohttp application with a stub twin that has a start proposal and the door token."""

    async def asyncSetUp(self):
        with mock.patch("doors.tests.test_real_mode.serve",
                        lambda folder: serve(folder, door_token=TOKEN, extra_proposals=[START_PROPOSAL])):
            await super().asyncSetUp()
        self.asked = []

    async def asyncTearDown(self):          # writes are expected here: no "GET only" check
        await self.client.close()
        self.stack.close()

    async def test_typed_approve_writes_nothing(self):
        with with_token():
            for i, text in enumerate(("approve", "Approve", "yes, approve", "approve_confirm " + PID)):
                r = await self.post(activity(text=text, id="typed-%d" % i))
                self.assertEqual(r.status, 202)
        self.assertEqual(posts(self.stub), [])

    async def test_a_click_asks_then_yes_writes_through_teams(self):
        with with_token():
            await self.post(activity(text="", id="c1", value={"door": "approve", "proposal": PID}))
            self.assertEqual(posts(self.stub), [])
            self.assertIn("You approve", "\n".join(texts(self.cards_sent()).splitlines()))
            await self.post(activity(text="", id="c2", value={"door": "approve_confirm", "proposal": PID}))
        [p] = posts(self.stub)
        self.assertEqual(p["body"]["request_id"], approve.request_id_of("c2"))
        self.assertEqual(p["body"]["signed_in_as"], "Ozgur Karahan")
        self.assertEqual(p["body"]["channel"], "teams")
        self.assertIn("through Teams, signed in as Ozgur Karahan", texts(self.cards_sent()))

    async def test_a_click_of_another_person_never_reaches_the_twin(self):
        with with_token():
            r = await self.post(activity(OTHER_PERSON, text="", id="c3",
                                         value={"door": "approve_confirm", "proposal": PID}))
        self.assertEqual(r.status, 202)
        self.assertEqual(self.stub.requests, [])
        self.assertEqual(self.sent, [])

    async def test_without_the_token_the_waiting_card_has_no_approve_and_a_click_one_sentence(self):
        with without_token():
            await self.post(activity(text="what waits for me", id="w1"))
            self.assertFalse([a for a in actions_of(self.cards_sent()) if a["data"].get("door") == "approve"])
            self.sent.clear()
            await self.post(activity(text="", id="w2", value={"door": "approve_confirm", "proposal": PID}))
        self.assertEqual(self.texts_sent(), [app.APPROVE_OFF])
        self.assertEqual(posts(self.stub), [])

    async def test_with_the_token_the_waiting_card_shows_approve(self):
        with with_token():
            await self.post(activity(text="what waits for me", id="w3"))
        self.assertIn({"door": "approve", "proposal": PID},
                      [a["data"] for a in actions_of(self.cards_sent())])

    # ---- feature B through the real application

    async def test_the_first_message_takes_the_same_agentic_path_as_a_reply(self):
        self.web["adapter"]._channel_service_client_factory = _AgenticFactory(self.sent, self.asked)
        alarm = self.web["alarm"]
        self.assertIsInstance(alarm, real.AlarmWatcher)
        await alarm.poll()                                          # baseline: one case
        self.assertEqual(self.sent, [])
        r = await self.post(agentic_activity(text="status", id="m1"))
        self.assertEqual(r.status, 202)
        reply_asks = list(self.asked)
        self.assertTrue(reply_asks and reply_asks[0][0] == "agentic user", reply_asks)
        self.asked.clear()
        self.sent.clear()
        self.stub.extra_cases = [{"case_id": "CASE/S-26-2000", "sample_id": "S-26-1159"}]
        await alarm.poll()
        self.assertEqual(self.asked[0], reply_asks[0], "the proactive send must ask the same agentic token")
        self.assertTrue(self.sent)
        self.assertIn("CASE/S-26-2000", self.sent[0].text)
        self.assertTrue([a for a in self.sent if a.attachments])
        for a in self.sent:     # it leaves as the agent user, to the owner's chat
            self.assertEqual(a.conversation.id, "19:conv1")
            self.assertEqual(a.from_property.agentic_user_id, "b2b2b2b2-0000-0000-0000-000000000002")
        n = len(self.sent)
        await alarm.poll()
        self.assertEqual(len(self.sent), n, "the same case is not sent twice")


class AlarmWatcherUnit(unittest.IsolatedAsyncioTestCase):
    """The watcher alone, with the stub twin and a fake adapter."""

    async def asyncSetUp(self):
        self.stack = contextlib.ExitStack()
        self.stub = self.stack.enter_context(serve(FIXTURES / "alarm-A"))
        self.err = io.StringIO()
        self.stack.enter_context(mock.patch.object(sys, "stderr", self.err))
        self.calls, self.sent = [], []
        test = self

        class Ctx:
            async def send_activity(self, a):
                test.sent.append(a)

        class Adapter:
            async def continue_conversation_with_claims(self, claims, continuation, callback):
                test.calls.append((claims, continuation))
                await callback(Ctx())

        self.watcher = real.AlarmWatcher(Adapter(), self.stub.base, self.stub.run, interval=0.01)

    async def asyncTearDown(self):
        self.stack.close()

    def remember(self):
        from microsoft_agents.activity import Activity
        from microsoft_agents.hosting.core.authorization import ClaimsIdentity
        act = Activity.model_validate(agentic_activity(text="status", id="m1"))
        self.watcher.remember(types.SimpleNamespace(activity=act, identity=ClaimsIdentity({"aud": "x", "ver": "2.0"})))

    async def test_the_first_read_is_a_baseline_and_sends_nothing(self):
        self.remember()
        await self.watcher.poll()
        self.assertEqual(self.calls, [])
        self.assertEqual(self.watcher.baseline, {CASE})
        self.assertTrue(all(r["method"] == "GET" for r in self.stub.requests))

    async def test_a_new_case_is_sent_once(self):
        self.remember()
        await self.watcher.poll()
        self.stub.extra_cases = [{"case_id": "CASE/S-26-2000", "sample_id": "S-26-1159"}]
        await self.watcher.poll()
        self.assertEqual(len(self.calls), 1)
        claims, continuation = self.calls[0]
        self.assertTrue(continuation.is_agentic_request())
        self.assertEqual(continuation.get_agentic_user(), "b2b2b2b2-0000-0000-0000-000000000002")
        self.assertEqual(continuation.get_agentic_instance_id(), "a1a1a1a1-0000-0000-0000-000000000001")
        self.assertEqual(continuation.conversation.id, "19:conv1")
        self.assertIn("alarm sent: case CASE/S-26-2000", self.err.getvalue())
        self.assertNotIn("A case opened", self.err.getvalue(), "the message text is never logged")
        for _ in range(3):
            await self.watcher.poll()
        self.assertEqual(len(self.calls), 1, "the same case is not sent twice")

    async def test_no_conversation_means_no_send_and_no_crash_then_it_is_sent_later(self):
        await self.watcher.poll()
        self.stub.extra_cases = [{"case_id": "CASE/S-26-2000", "sample_id": "S-26-1159"}]
        await self.watcher.poll()
        self.assertEqual(self.calls, [])
        self.assertIn("no chat of the owner is known yet", self.err.getvalue())
        self.remember()
        await self.watcher.poll()
        self.assertEqual(len(self.calls), 1)

    async def test_a_failed_send_is_logged_and_tried_again(self):
        self.remember()
        await self.watcher.poll()
        self.stub.extra_cases = [{"case_id": "CASE/S-26-2000", "sample_id": "S-26-1159"}]
        good = self.watcher.adapter

        class Broken:
            async def continue_conversation_with_claims(self, *a):
                raise RuntimeError("no token")
        self.watcher.adapter = Broken()
        await self.watcher.poll()
        self.assertIn("alarm failed: case CASE/S-26-2000 (RuntimeError)", self.err.getvalue())
        self.watcher.adapter = good
        await self.watcher.poll()
        self.assertEqual(len(self.calls), 1)

    async def test_a_twin_that_does_not_answer_is_one_line(self):
        self.watcher.base = "http://127.0.0.1:%d" % free_port()
        await self.watcher.poll()
        self.assertIsNone(self.watcher.baseline)
        self.assertIn("alarm: the cases could not be read", self.err.getvalue())


if __name__ == "__main__":
    unittest.main()
