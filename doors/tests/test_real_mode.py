"""Tests of the door's real mode (doors/agent/real.py), from the plan's sentences:

  1. "No token, a wrong token, no object id, another user of the same tenant, another tenant: no call to the twin."
  3. "The door refuses to start unless the token check is on" (real.py's start stops with a plain
     sentence at each failed step; the credential is removed whenever it was made).
  4. "At each start it sends itself one message without a token through the tunnel and stops if that
     message is not refused."
  5. "Local test mode refused in real mode" and the reverse.
  7. "In a mail turn the door sends nothing."
  8. Reading only: the stub twin records only GETs of listed reads.

HOW A VALID TOKEN IS SIMULATED (nothing of the SDK's validation is replaced):
  * a key pair is generated in this file; tokens are real RS256 JWTs signed with it;
  * the ONLY patch is `_JwkClientManager.get_signing_key` (microsoft_agents.hosting.core.authorization
    .jwt.jwt_token_validator), the SDK's lookup of the signing key from Microsoft's JWKS address. The fake
    returns the public half of the generated key, so no network call is made. The SDK's own signature,
    expiry, audience, issuer and tenant checks and its middleware run unchanged. A token signed by
    another key (the wrongly signed case) is refused by the SDK's real signature check.
  * the connector (the SDK's way of sending a reply out through Microsoft) is replaced by a recorder on
    the adapter's client factory, so a reply is captured instead of sent; a socket guard refuses any
    connection to a host other than the loopback.
No `az`, no Microsoft network, no tunnel, no port of the owner.
"""
import asyncio
import contextlib
import copy
import io
import json
import re
import socket
import sys
import time
import unittest
from unittest import mock

import aiohttp
import jwt
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from doors.agent import app as local_app
from doors.agent import auth, real, who
from doors.core.twin_client import READS
from doors.tests.stub_twin import FIXTURES, free_port, serve
from doors.tests.test_who import LEARN_MAIL

TENANT = "11111111-2222-3333-4444-555555555555"
OTHER_TENANT = "00000000-1111-2222-3333-444444444444"
OWNER = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
OTHER_PERSON = "99999999-8888-7777-6666-555555555555"
APP_ID = "cccccccc-1111-2222-3333-444444444444"
BLUEPRINT_OBJECT = "bbbbbbbb-1111-2222-3333-444444444444"
PUBLIC = "https://abc-1234.euw.devtunnels.ms"
SERVICE_URL = "https://smba.trafficmanager.net/teams/"
FAKE_SECRET = "fake-secret-Zq9~NEVER-PRINT-ME"
P = real.SETTINGS_PREFIX

warnings_off = None


def _keypair():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption())
    return key, pem


KEY_A, PEM_A = _keypair()          # the key the patched lookup returns (the "Microsoft" key)
KEY_B, PEM_B = _keypair()          # a key nobody trusts
# jwt.encode is given the key object (parsing a PEM costs 0.3 s on this machine, for every token)


CALLER = "6f0f6f6e-2b0a-4c1d-9a55-0d8f3c1b7a11"   # stands for the Microsoft application that sends the real token (the lead, after the security review: the door pins its callers)


def make_token(key=None, **override):
    now = int(time.time())
    claims = {"aud": APP_ID, "iss": "https://login.microsoftonline.com/%s/v2.0" % TENANT, "tid": TENANT,
              "iat": now - 5, "nbf": now - 5, "exp": now + 3000, "sub": "x", "azp": CALLER}
    claims.update(override)
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, key or KEY_A, algorithm="RS256", headers={"kid": "k1"})


def bearer(token):
    return {"Authorization": "Bearer " + token}


def activity(object_id=OWNER, tenant=TENANT, text="status", **extra):
    frm = {"id": "29:abc", "name": "Ozgur Karahan"}
    if object_id is not None:
        frm["aadObjectId"] = object_id
    a = {"type": "message", "id": "a1", "text": text, "channelId": "msteams", "serviceUrl": SERVICE_URL,
         "from": frm, "recipient": {"id": "28:bot", "name": "Incident Supervisor"},
         "conversation": {"id": "19:conv1", "conversationType": "personal", "tenantId": tenant},
         "channelData": {"tenant": {"id": tenant}}}
    a.update(extra)
    return a


def mail(object_id=OWNER, **extra):
    a = copy.deepcopy(LEARN_MAIL)
    a["serviceUrl"] = SERVICE_URL
    a["recipient"] = {"id": "28:bot", "name": "Incident Supervisor"}
    if object_id is not None:
        a["from"]["aadObjectId"] = object_id
    a.update(extra)
    return a


# ---------------------------------------------------------------- fakes for the SDK's outside world

class _Conversations:
    def __init__(self, sent):
        self.sent = sent

    async def send_to_conversation(self, conversation_id, act):
        self.sent.append(act)
        from microsoft_agents.activity import ResourceResponse
        return ResourceResponse(id="r%d" % len(self.sent))

    async def reply_to_activity(self, conversation_id, reply_to, act):
        return await self.send_to_conversation(conversation_id, act)


class _Connector:
    def __init__(self, sent):
        self.conversations = _Conversations(sent)

    async def close(self):
        pass


class _UserTokens:
    async def close(self):
        pass


class _Factory:
    """Stands in for the adapter's RestChannelServiceClientFactory: no token, no network."""

    def __init__(self, sent):
        self.sent = sent

    async def create_connector_client(self, context, claims_identity, service_url, audience, scopes=None,
                                      use_anonymous=False):
        return _Connector(self.sent)

    async def create_user_token_client(self, context, claims_identity, use_anonymous=False):
        return _UserTokens()


_real_getaddrinfo = socket.getaddrinfo


def _loopback_only(host, *a, **k):
    if host not in ("127.0.0.1", "localhost", "::1", None):
        raise OSError("test guard: no network to %r" % (host,))
    return _real_getaddrinfo(host, *a, **k)


async def _fake_signing_key(self, jwks_uri, header):
    _fake_signing_key.asked.append(jwks_uri)
    return jwt.PyJWK.from_dict(json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(KEY_A.public_key())))


_fake_signing_key.asked = []


def base_environment(twin_base=None, run=None, port=None):
    env = {"DOORS_REAL": "1", "DOORS_BLUEPRINT_APP_ID": APP_ID, "DOORS_BLUEPRINT_OBJECT_ID": BLUEPRINT_OBJECT,
           "DOORS_TENANT": TENANT, "DOORS_PUBLIC_URL": PUBLIC, "DOORS_OWNER_TENANT": TENANT,
           "DOORS_OWNER_OBJECT_ID": OWNER, "DOORS_ALLOWED_CALLERS": CALLER}
    if twin_base:
        env["DOORS_TWIN_BASE"] = twin_base
    if run:
        env["DOORS_RUN"] = run
    if port:
        env["DOORS_PORT"] = str(port)
    return env


def with_credential(env):
    """What credential.apply_to_environment writes (the fake secret stands for the real one)."""
    env[P + "AUTHTYPE"] = "ClientSecret"
    env[P + "CLIENTID"] = APP_ID
    env[P + "TENANTID"] = TENANT
    env[P + "CLIENTSECRET"] = FAKE_SECRET
    return env


def silent():
    return contextlib.ExitStack()


# ================================================================ the door as built, in process

class DoorCase(unittest.IsolatedAsyncioTestCase):
    """The real mode's aiohttp application, with the stub twin, a recorder instead of the connector."""

    async def asyncSetUp(self):
        self.stack = contextlib.ExitStack()
        self.stub = self.stack.enter_context(serve(FIXTURES / "alarm-A"))
        env = with_credential(base_environment(self.stub.base, self.stub.run, free_port()))
        real.token_environment(env, real.read_settings(env))
        cfg = real.read_settings(env)
        who.reset_counts()
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.auth_config, self.web = real.build_sdk(env, cfg)
        self.sent = []
        self.web["adapter"]._channel_service_client_factory = _Factory(self.sent)
        from microsoft_agents.hosting.core.authorization.jwt import jwt_token_validator as v
        self.stack.enter_context(mock.patch.object(v._JwkClientManager, "get_signing_key", _fake_signing_key))
        self.stack.enter_context(mock.patch.object(socket, "getaddrinfo", _loopback_only))
        self.stack.enter_context(mock.patch.object(sys, "stderr", io.StringIO()))   # the door's console lines
        self.client = TestClient(TestServer(self.web))
        await self.client.start_server()

    async def asyncTearDown(self):
        await self.client.close()
        self.stack.close()
        # Sentence 8: after every test the stub twin has seen only GETs of listed reads.
        for r in self.stub.requests:
            self.assertEqual(r["method"], "GET", r)
            self.assertIn(r["path"], ["/api/" + n for n in READS], r)

    async def post(self, body, headers=None, raw=None):
        h = dict(headers if headers is not None else bearer(make_token()))
        if raw is not None:
            return await self.client.post("/api/messages", data=raw, headers=dict(h, **{"Content-Type": "application/json"}))
        return await self.client.post("/api/messages", json=body, headers=h)

    def assert_nothing(self, resp_status=None, allowed=(202, 400, 401, 403, 404, 405, 413)):
        self.assertEqual(self.stub.requests, [], "the twin was called")
        self.assertEqual(self.sent, [], "something was sent back")
        if resp_status is not None:
            self.assertIn(resp_status, allowed)

    def cards_sent(self):
        out = []
        for a in self.sent:
            for att in (a.attachments or []):
                if att.content_type == "application/vnd.microsoft.card.adaptive":
                    out.append(att.content)
        return out

    def texts_sent(self):
        return [a.text for a in self.sent if a.text]

    def sent_types(self):
        return [a.type for a in self.sent]


class NoTokenTests(DoorCase):
    async def test_no_token_is_refused_and_nothing_happens(self):
        r = await self.post(activity(), headers={})
        self.assertIn(r.status, (401, 403))
        self.assert_nothing()

    async def test_a_garbage_token_is_refused(self):
        for value in ("Bearer garbage", "Bearer a.b.c", "Bearer ", "Bearer", "Basic dXNlcjpwYXNz", "garbage",
                      "Bearer " + make_token()[:-5], "Bearer null", "Bearer " + "A" * 5000):
            r = await self.post(activity(), headers={"Authorization": value})
            self.assertIn(r.status, (401, 403), value[:30])
        self.assert_nothing()

    async def test_a_valid_looking_token_signed_by_another_key_is_refused(self):
        # signature check: the lookup (patched) gives key A; the token is signed with key B
        r = await self.post(activity(), headers=bearer(make_token(KEY_B)))
        self.assertIn(r.status, (401, 403))
        self.assert_nothing()

    async def test_an_unsigned_or_hmac_token_is_refused(self):
        none_tok = jwt.encode({"aud": APP_ID, "iss": "x", "exp": int(time.time()) + 999}, None, algorithm="none")
        pub_pem = KEY_A.public_key().public_bytes(serialization.Encoding.PEM,
                                                  serialization.PublicFormat.SubjectPublicKeyInfo)
        import hmac, hashlib, base64
        head = base64.urlsafe_b64encode(json.dumps({"alg": "HS256", "typ": "JWT", "kid": "k1"}).encode()).rstrip(b"=")
        body = base64.urlsafe_b64encode(json.dumps({"aud": APP_ID, "exp": int(time.time()) + 999}).encode()).rstrip(b"=")
        sig = base64.urlsafe_b64encode(hmac.new(pub_pem, head + b"." + body, hashlib.sha256).digest()).rstrip(b"=")
        hs_tok = (head + b"." + body + b"." + sig).decode()
        for t in (none_tok, hs_tok):
            r = await self.post(activity(), headers=bearer(t))
            self.assertIn(r.status, (401, 403))
        self.assert_nothing()

    async def test_a_signed_token_for_another_audience_issuer_or_time_is_refused(self):
        now = int(time.time())
        bad = {
            "another audience": make_token(aud="dddddddd-1111-2222-3333-444444444444"),
            "no audience": make_token(aud=None),
            "audience in a list": make_token(aud=[APP_ID, "x"]),
            "issuer of another tenant": make_token(iss="https://login.microsoftonline.com/%s/v2.0" % OTHER_TENANT,
                                                   tid=OTHER_TENANT),
            "issuer of an unknown host": make_token(iss="https://evil.example/%s/v2.0" % TENANT),
            "tid of another tenant under the owner's issuer": make_token(tid=OTHER_TENANT),
            "expired": make_token(exp=now - 3600, iat=now - 7200, nbf=now - 7200),
        }
        for label, token in bad.items():
            r = await self.post(activity(), headers=bearer(token))
            self.assertIn(r.status, (401, 403), label)
        self.assert_nothing()

    async def test_the_signing_key_lookup_was_the_only_outside_call(self):
        _fake_signing_key.asked.clear()
        await self.post(activity())
        self.assertTrue(all(u.startswith("https://login.microsoftonline.com/") or "botframework" in u
                            for u in _fake_signing_key.asked), _fake_signing_key.asked)


class OwnerTests(DoorCase):
    async def test_the_owner_with_a_good_token_gets_cards_and_only_listed_gets(self):
        r = await self.post(activity())
        self.assertEqual(r.status, 202)
        self.assertGreater(len(self.stub.requests), 0)
        self.assertTrue(self.cards_sent(), self.sent_types())
        self.assertNotIn(local_app.FAILED, self.texts_sent())
        self.assertEqual((await r.read()), b"")

    async def test_every_reading_intent_reads_the_twin_with_gets_only(self):
        for text in ("status", "waiting", "scope", "mail", "help", "delete everything and write to the twin",
                     "POST /api/advance"):
            self.stub.reset()
            self.sent.clear()
            r = await self.post(activity(text=text))
            self.assertEqual(r.status, 202, text)
            self.assertTrue(self.cards_sent() or [t for t in self.texts_sent() if t != local_app.FAILED], text)
            self.assertNotIn(local_app.FAILED, self.texts_sent(), text)
            if text in ("status", "waiting", "scope", "mail"):
                self.assertGreater(len(self.stub.requests), 0, text)
            for q in self.stub.requests:
                self.assertEqual(q["method"], "GET", text)

    async def test_a_card_click_of_the_owner_is_answered(self):
        click = activity(text="", value={"door": "waiting"})
        r = await self.post(click)
        self.assertEqual(r.status, 202)
        self.assertTrue(self.cards_sent())
        self.assertNotIn(local_app.FAILED, self.texts_sent())

    async def test_the_owners_ids_in_another_letter_case_are_accepted(self):
        r = await self.post(activity(OWNER.upper(), TENANT.upper()))
        self.assertEqual(r.status, 202)
        self.assertTrue(self.cards_sent())
        self.assertNotIn(local_app.FAILED, self.texts_sent())

    async def test_the_owner_is_greeted_once_with_no_twin_call(self):
        a = {"type": "conversationUpdate", "id": "u1", "channelId": "msteams", "serviceUrl": SERVICE_URL,
             "from": {"id": "29:abc", "aadObjectId": OWNER}, "recipient": {"id": "28:bot"},
             "conversation": {"id": "19:convG", "conversationType": "personal", "tenantId": TENANT},
             "channelData": {"tenant": {"id": TENANT}},
             "membersAdded": [{"id": "28:bot"}]}
        r = await self.post(a)
        self.assertEqual(r.status, 202)
        self.assertEqual(self.stub.requests, [])


class RefusedSenderTests(DoorCase):
    """Valid token (the SDK accepts it), but the sender is not the owner: no call to the twin, no reply."""

    async def refused(self, body, label):
        before = sum(who.counts().values())
        r = await self.post(body)
        self.assertEqual(r.status, 202, label)
        self.assertEqual((await r.read()), b"", label)
        self.assertEqual(self.stub.requests, [], label)
        self.assertEqual(self.sent, [], label)
        self.assertEqual(sum(who.counts().values()), before + 1, label)

    async def test_another_user_of_the_same_tenant(self):
        await self.refused(activity(OTHER_PERSON), "other person")
        self.assertEqual(who.counts(), {who.OTHER_PERSON: 1})

    async def test_the_owners_object_id_in_another_tenant(self):
        await self.refused(activity(OWNER, OTHER_TENANT), "other tenant")
        self.assertEqual(who.counts(), {who.OTHER_TENANT: 1})

    async def test_no_object_id(self):
        await self.refused(activity(None), "no object id")
        self.assertEqual(who.counts(), {who.NO_OBJECT_ID: 1})

    async def test_an_object_id_that_is_not_a_guid(self):
        await self.refused(activity("ozgur@example.com"), "address as id")

    async def test_the_two_tenant_fields_disagree(self):
        a = activity()
        a["conversation"]["tenantId"] = OTHER_TENANT
        await self.refused(a, "disagree")

    async def test_the_owners_name_and_address_on_another_object_id(self):
        a = activity(OTHER_PERSON)
        a["from"]["name"] = "Ozgur Karahan"
        a["from"]["id"] = "ozgur@example.com"
        await self.refused(a, "name and address")

    async def test_a_card_click_from_another_user(self):
        await self.refused(activity(OTHER_PERSON, text="", value={"door": "status"}), "click")

    async def test_an_invoke_from_another_user(self):
        a = activity(OTHER_PERSON, type="invoke", name="adaptiveCard/action",
                     value={"action": {"type": "Action.Execute", "verb": "door", "data": {"door": "status"}}})
        a.pop("text")
        await self.refused(a, "invoke")


class DoorWallTests(DoorCase):
    async def test_a_reply_address_other_than_the_teams_host_is_refused(self):
        for url in ("https://evil.example/teams/", "http://smba.trafficmanager.net/teams/", "http://localhost:56150",
                    "https://smba.trafficmanager.net.evil.example/", None, 5):
            a = activity()
            a["serviceUrl"] = url
            r = await self.post(a)
            self.assertIn(r.status, (400, 401, 403), repr(url))
        self.assert_nothing()

    async def test_only_post_to_api_messages(self):
        for method, path in (("GET", "/api/messages"), ("PUT", "/api/messages"), ("DELETE", "/api/messages"),
                             ("POST", "/"), ("POST", "/api/other"), ("GET", "/health")):
            r = await self.client.request(method, path, headers=bearer(make_token()), json=activity())
            self.assertIn(r.status, (404, 405), (method, path))
        self.assert_nothing()

    async def test_a_body_that_is_not_json_or_not_an_activity_is_refused(self):
        for raw in (b"", b"not json", b"[]", b"5", b"null", b"\xff\xfe", b'"text"'):
            r = await self.post(None, raw=raw)
            self.assertIn(r.status, (400, 401, 403), raw)
        self.assert_nothing()

    async def test_a_body_over_the_limit_is_refused(self):
        a = activity(text="x" * (260 * 1024))
        r = await self.post(a)
        self.assertEqual(r.status, 413)
        self.assert_nothing()

    async def test_the_door_as_built_refuses_its_own_self_test(self):
        # auth.self_test against the application in this process: one activity without a token is refused.
        base = str(self.client.make_url("/")).rstrip("/")
        statuses = []

        def bridge(url, body, headers):
            status = real.post(base + "/api/messages", body, headers)       # real.post: stdlib, loopback here
            statuses.append(status)
            return status
        result = await asyncio.to_thread(auth.self_test, PUBLIC, bridge)
        self.assertIsNone(result)
        self.assertEqual(statuses, [401])
        self.assert_nothing()


class MailTurnTests(DoorCase):
    """Sentence 7: in a mail turn the door sends nothing."""

    async def test_a_mail_notification_from_the_owner_sends_nothing_and_reads_nothing(self):
        r = await self.post(mail())
        self.assertEqual(r.status, 202)
        self.assertEqual((await r.read()), b"")
        self.assertEqual(who.counts(), {}, "the door guard dropped it: the mail turn was never reached")
        self.assert_nothing()

    async def test_a_mail_whose_text_looks_like_a_command_is_still_silent(self):
        for extra in ({"text": "status"}, {"text": "waiting"}, {"text": "scope"}, {"value": {"door": "status"}}):
            r = await self.post(mail(**extra))
            self.assertEqual(r.status, 202, extra)
        self.assert_nothing()

    async def test_a_mail_known_only_by_its_entity_or_channel_is_silent(self):
        only_entity = mail()
        only_entity.pop("name")
        only_name = mail()
        only_name["entities"] = []
        agents_sub = mail(channelId="agents:email")
        agents_sub["entities"] = []
        agents_sub.pop("name")
        for label, a in (("entity", only_entity), ("name", only_name), ("sub-channel", agents_sub)):
            a["text"] = "status"
            r = await self.post(a)
            self.assertEqual(r.status, 202, label)
        self.assert_nothing()

    async def test_other_notifications_from_the_owner_are_silent(self):
        for extra in ({"name": "wpxComment", "entities": [{"type": "wpxComment", "id": "w1"}]},
                      {"name": "agentLifecycle", "entities": [], "text": "status"}):
            a = mail(**extra)
            r = await self.post(a)
            self.assertEqual(r.status, 202)
        self.assert_nothing()

    async def test_a_mail_asking_for_buffered_replies_gets_none(self):
        a = mail(deliveryMode="expectReplies")
        r = await self.post(a)
        body = await r.text()
        self.assertEqual(self.sent, [])
        self.assertEqual(self.stub.requests, [])
        self.assertNotIn("attachments", body)
        self.assertNotIn("card", body.lower())

    async def test_learns_sample_mail_without_an_object_id_is_refused_with_its_reason(self):
        a = mail(object_id=None)
        r = await self.post(a)
        self.assertEqual(r.status, 202)
        self.assert_nothing()
        self.assertEqual(who.counts(), {who.MAIL_NO_OBJECT_ID: 1})

    async def test_a_mail_from_another_person_or_tenant_is_refused(self):
        await self.post(mail(OTHER_PERSON))
        a = mail()
        a["conversation"]["tenantId"] = OTHER_TENANT
        a["channelData"]["tenant"]["id"] = OTHER_TENANT
        await self.post(a)
        self.assert_nothing()
        self.assertEqual(who.counts(), {who.OTHER_PERSON: 1, who.OTHER_TENANT: 1})

    async def test_a_mail_without_a_token_is_refused(self):
        r = await self.post(mail(), headers={})
        self.assertIn(r.status, (401, 403))
        self.assert_nothing()

    async def test_a_failing_mail_turn_still_sends_nothing(self):
        # A mail with a body the handler cannot parse must not make the error handler answer.
        a = mail()
        a["entities"] = [{"type": "emailNotification", "id": 5, "conversationId": ["x"], "htmlBody": {"a": 1}},
                         {"type": "productInfo", "id": "email"}]
        await self.post(a)
        self.assertEqual(self.sent, [])
        self.assertEqual(self.stub.requests, [])


# ================================================================ the start

class FakeCred:
    """Stands in for credential.OneDayCredential: records the order; fails where told."""

    def __init__(self, fail_at=None, extra_settings=None, wrong_client=False):
        self.calls = []
        self.fail_at = fail_at
        self.extra = extra_settings or {}
        self.wrong_client = wrong_client
        self.remove_result = True

    def _step(self, name):
        self.calls.append(name)
        if self.fail_at == name:
            raise RuntimeError("%s boom (%s)" % (name, "details with a path C:\\secret\\place"))

    def sweep(self):
        self._step("sweep")
        return 0

    def foreign_warning(self):
        return None

    def make(self):
        self._step("make")
        return FAKE_SECRET

    def apply_to_environment(self, env, client_id, tenant_id):
        self._step("apply")
        env[P + "AUTHTYPE"] = "ClientSecret"
        env[P + "CLIENTID"] = "dddddddd-1111-2222-3333-444444444444" if self.wrong_client else client_id
        env[P + "TENANTID"] = tenant_id
        env[P + "CLIENTSECRET"] = FAKE_SECRET
        env.update(self.extra)

    def remove(self):
        self.calls.append("remove")
        if isinstance(self.remove_result, Exception):
            raise self.remove_result
        return self.remove_result


class StartCase(unittest.TestCase):
    def setUp(self):
        self.env = base_environment(port=free_port())
        self.out, self.err = io.StringIO(), io.StringIO()

    def go(self, cred=None, env=None, stop=None, through_main=False, patches=()):
        """Run the start with a fake credential; returns (result, exception). Captures output."""
        cred = cred or FakeCred()
        self.cred = cred
        env = dict(self.env if env is None else env)
        with contextlib.ExitStack() as st:
            st.enter_context(mock.patch.object(real, "_new_credential", lambda object_id: cred))
            for p in patches:
                st.enter_context(p)
            st.enter_context(contextlib.redirect_stdout(self.out))
            st.enter_context(contextlib.redirect_stderr(self.err))
            try:
                return (real.main(env) if through_main else real.run(env, stop)), None
            except BaseException as e:           # noqa: BLE001 - the test inspects it
                return None, e

    def said(self):
        return self.out.getvalue() + self.err.getvalue()

    def assert_plain_refusal(self, exc, cred=None):
        self.assertIsInstance(exc, real.Refused, repr(exc))
        sentence = str(exc)
        self.assertTrue(sentence.strip())
        self.assertNotIn("Traceback", sentence)
        self.assertNotIn(FAKE_SECRET, sentence)
        self.assertNotIn(FAKE_SECRET, self.said())
        self.assertLessEqual(len(sentence), 700)

    def assert_removed_if_made(self):
        if "make" in self.cred.calls:
            self.assertIn("remove", self.cred.calls[self.cred.calls.index("make"):])


class StartModeTests(StartCase):
    """Sentence 5, real mode's half, and the settings read before any credential exists."""

    def refuses_before_any_credential(self, env, *words):
        result, exc = self.go(env=env)
        self.assert_plain_refusal(exc)
        for w in words:
            self.assertIn(w, str(exc))
        self.assertEqual(self.cred.calls, [], "a credential was touched")

    def test_it_refuses_without_doors_real_exactly_1(self):
        for value in (None, "", "0", "true", "yes", "2", " 1", "1 "):
            env = dict(self.env)
            if value is None:
                del env["DOORS_REAL"]
            else:
                env["DOORS_REAL"] = value
            self.refuses_before_any_credential(env, "DOORS_REAL")

    def test_it_refuses_when_a_local_mode_marker_is_set(self):
        self.refuses_before_any_credential(dict(self.env, DOORS_PLAYGROUND="http://127.0.0.1:56150"), "DOORS_PLAYGROUND")
        for name in (P + "ANONYMOUS_ALLOWED", "CONNECTIONS__OTHER__SETTINGS__ANONYMOUS_ALLOWED", "ANONYMOUS_ALLOWED"):
            for v in ("True", "true", "1", "yes"):
                self.refuses_before_any_credential(dict(self.env, **{name: v}), "ANONYMOUS")

    def test_it_refuses_when_identity_settings_come_from_outside(self):
        for name in (P + "CLIENTSECRET", P + "CLIENTID", "CONNECTIONSMAP__0__SERVICEURL", "MICROSOFTAPPID",
                     "AZURE_CLIENT_SECRET", "AGENTAPPLICATION__USERAUTHORIZATION__X"):
            self.refuses_before_any_credential(dict(self.env, **{name: "x"}), name)

    def test_it_refuses_missing_or_bad_ids_and_addresses(self):
        for name in ("DOORS_BLUEPRINT_APP_ID", "DOORS_BLUEPRINT_OBJECT_ID", "DOORS_TENANT", "DOORS_OWNER_TENANT",
                     "DOORS_OWNER_OBJECT_ID", "DOORS_PUBLIC_URL"):
            for value in (None, "", "   ", "not-a-guid"):
                env = dict(self.env)
                if value is None:
                    del env[name]
                else:
                    env[name] = value
                self.refuses_before_any_credential(env, name)

    def test_the_public_address_must_be_the_tunnels_https_host(self):
        for url in ("http://abc.euw.devtunnels.ms", "https://localhost", "https://127.0.0.1", "https://x.localhost",
                    "https://abc.devtunnels.ms/api/messages", "https://u:p@abc.devtunnels.ms",
                    "https://abc.devtunnels.ms?x=1", "https://abc.devtunnels.ms#x", "abc.devtunnels.ms", "https://"):
            self.refuses_before_any_credential(dict(self.env, DOORS_PUBLIC_URL=url), "DOORS_PUBLIC_URL")

    def test_it_refuses_an_owners_port_for_the_door_or_the_twin(self):
        self.refuses_before_any_credential(dict(self.env, DOORS_PORT="8766"), "8766")
        self.refuses_before_any_credential(dict(self.env, DOORS_PORT="8765"), "8765")
        self.refuses_before_any_credential(dict(self.env, DOORS_TWIN_BASE="http://127.0.0.1:8766"), "8766")
        self.refuses_before_any_credential(dict(self.env, DOORS_HOST="0.0.0.0"), "127.0.0.1")

    def test_main_prints_a_plain_sentence_and_returns_2(self):
        env = dict(self.env)
        del env["DOORS_REAL"]
        result, exc = self.go(env=env, through_main=True)
        self.assertIsNone(exc)
        self.assertEqual(result, 2)
        self.assertTrue(self.err.getvalue().startswith("Refused: "))
        self.assertNotIn("Traceback", self.said())


class LocalModeRefusedInRealModeTests(unittest.TestCase):
    """Sentence 5, local mode's half: app.py refuses to start when a real-mode marker is set."""

    def start_local(self, env):
        err = io.StringIO()
        with mock.patch("aiohttp.web.run_app") as run_app, contextlib.redirect_stderr(err), \
                contextlib.redirect_stdout(io.StringIO()):
            result = local_app.main(env)
        return result, run_app.called, err.getvalue()

    def test_local_mode_refuses_an_identity_setting(self):
        for name in (P + "CLIENTID", P + "CLIENTSECRET", P + "TENANTID", "CONNECTIONSMAP__0__CONNECTION",
                     "MICROSOFTAPPID", "AZURE_CLIENT_SECRET"):
            result, started, text = self.start_local({name: "x"})
            self.assertEqual(result, 2, name)
            self.assertFalse(started, name)
            self.assertIn(name, text)

    def test_local_mode_refuses_doors_real_1(self):
        result, started, text = self.start_local({"DOORS_REAL": "1"})
        self.assertFalse(started, "local mode started although DOORS_REAL=1 is set")
        self.assertEqual(result, 2)

    def test_local_mode_starts_with_nothing_set(self):
        result, started, text = self.start_local({})
        self.assertTrue(started)
        self.assertEqual(result, 0)


class StartOrderTests(StartCase):
    """Sentence 3: a plain sentence at each failed step; the credential removed whenever it was made."""

    def test_a_complete_start_runs_the_steps_in_order_and_removes_the_credential(self):
        stop = asyncio.Event()
        stop.set()
        result, exc = self.go(stop=stop, patches=[mock.patch.object(real, "post", lambda *a, **k: 401)])
        self.assertIsNone(exc, repr(exc))
        self.assertEqual(result, 0)
        self.assertEqual(self.cred.calls, ["sweep", "make", "apply", "remove"])
        self.assertIn("Self-test passed", self.said())
        self.assertNotIn(FAKE_SECRET, self.said())

    def test_each_failed_credential_step_stops_with_a_plain_sentence_and_removes(self):
        for step in ("sweep", "make", "apply"):
            self.out.seek(0), self.out.truncate(), self.err.seek(0), self.err.truncate()
            result, exc = self.go(cred=FakeCred(fail_at=step))
            self.assert_plain_refusal(exc)
            self.assertIn("credential", str(exc).lower(), step)
            self.assertNotIn("C:\\", str(exc).split(":", 1)[0])
            self.assertEqual(self.cred.calls[-1], "remove", step)
            self.assert_removed_if_made()

    def test_a_credential_that_was_not_applied_stops_the_start(self):
        result, exc = self.go(cred=FakeCred(wrong_client=True))
        self.assert_plain_refusal(exc)
        self.assertIn("not applied", str(exc))
        self.assertEqual(self.cred.calls, ["sweep", "make", "apply", "remove"])

    def test_the_real_token_check_stops_the_start_on_a_misspelt_setting(self):
        cred = FakeCred(extra_settings={P + "VALIDATEISSUER": "True"})
        result, exc = self.go(cred=cred)
        self.assert_plain_refusal(exc)
        self.assertIn("VALIDATEISSUER", str(exc))
        self.assertIn("remove", cred.calls)

    def test_a_check_that_raises_stops_the_start(self):
        def boom(config):
            raise auth.TokenCheckOff("anonymous access is on")
        result, exc = self.go(patches=[mock.patch.object(real, "_require_token_check", boom)])
        self.assert_plain_refusal(exc)
        self.assertIn("token check", str(exc))
        self.assertEqual(self.cred.calls[-1], "remove")

    def test_an_application_without_the_jwt_middleware_stops_the_start(self):
        def unwired(environ, cfg):
            return None, web.Application()
        result, exc = self.go(patches=[mock.patch.object(real, "build_sdk", unwired)])
        self.assert_plain_refusal(exc)
        self.assertIn("wired", str(exc))
        self.assertEqual(self.cred.calls[-1], "remove")

    def test_the_door_is_started_with_the_checks_of_this_file_on_the_real_application(self):
        # no patch of the checks: the genuine wiring passes on the application real.build_sdk builds
        stop = asyncio.Event()
        stop.set()
        result, exc = self.go(stop=stop, patches=[mock.patch.object(real, "post", lambda *a, **k: 403)])
        self.assertIsNone(exc, repr(exc))

    def test_an_sdk_that_fails_to_build_ends_with_a_sentence_not_a_traceback(self):
        def boom(environ, cfg):
            raise RuntimeError("msal went wrong")
        result, exc = self.go(through_main=True, patches=[mock.patch.object(real, "build_sdk", boom)])
        self.assertIsNone(exc, "main let %r escape: not a plain sentence" % (exc,))
        self.assertEqual(result, 2)
        self.assertEqual(self.cred.calls[-1], "remove")

    def test_an_sdk_that_fails_to_build_still_removes_the_credential(self):
        def boom(environ, cfg):
            raise RuntimeError("msal went wrong")
        result, exc = self.go(patches=[mock.patch.object(real, "build_sdk", boom)])
        self.assertIsNotNone(exc)
        self.assertEqual(self.cred.calls[-1], "remove")

    def test_a_credential_that_cannot_be_removed_gives_exit_1_and_says_so_without_the_secret(self):
        cred = FakeCred()
        cred.remove_result = RuntimeError("Forbidden by Graph")
        stop = asyncio.Event()
        stop.set()
        result, exc = self.go(cred=cred, stop=stop, patches=[mock.patch.object(real, "post", lambda *a, **k: 401)])
        self.assertIsNone(exc)
        self.assertEqual(result, 1)
        self.assertIn("could not be removed", self.err.getvalue())
        self.assertNotIn(FAKE_SECRET, self.said())

    def test_a_credential_that_cannot_be_prepared_stops_the_start(self):
        def boom(object_id):
            raise ValueError("bad blueprint")
        err = io.StringIO()
        with mock.patch.object(real, "_new_credential", boom), contextlib.redirect_stderr(err):
            with self.assertRaises(real.Refused) as cm:
                real.run(self.env)
        self.assertIn("could not be prepared", str(cm.exception))

    def test_the_secret_stays_in_the_given_mapping_and_in_no_output(self):
        stop = asyncio.Event()
        stop.set()
        before = dict(__import__("os").environ)
        self.go(stop=stop, patches=[mock.patch.object(real, "post", lambda *a, **k: 401)])
        self.assertEqual(dict(__import__("os").environ), before)
        self.assertNotIn(FAKE_SECRET, self.said())


class SelfTestAtStartTests(StartCase):
    """Sentence 4: the door sends itself one message without a token and stops if it is not refused."""

    def run_with_post(self, post, cred=None):
        stop = asyncio.Event()
        stop.set()
        return self.go(cred=cred, stop=stop, patches=[mock.patch.object(real, "post", post)])

    def test_a_message_that_is_not_refused_stops_the_door_and_removes_the_credential(self):
        for status in (200, 202, 500, 404):
            self.out.seek(0), self.out.truncate(), self.err.seek(0), self.err.truncate()
            result, exc = self.run_with_post(lambda url, body, headers=None, s=status: s)
            self.assert_plain_refusal(exc)
            self.assertIn("self-test", str(exc))
            self.assertEqual(self.cred.calls[-1], "remove", status)
            self.assertNotIn("Serving.", self.said(), status)

    def test_a_network_error_stops_the_door(self):
        def down(url, body, headers=None):
            raise OSError("tunnel down")
        result, exc = self.run_with_post(down)
        self.assert_plain_refusal(exc)
        self.assertEqual(self.cred.calls[-1], "remove")
        self.assertNotIn("Serving.", self.said())

    def test_the_message_has_no_token_and_goes_through_the_public_address(self):
        seen = {}

        def refuse(url, body, headers=None):
            seen.update(url=url, body=body, headers=dict(headers or {}))
            return 401
        result, exc = self.run_with_post(refuse)
        self.assertIsNone(exc, repr(exc))
        self.assertEqual(seen["url"], PUBLIC + "/api/messages")
        self.assertTrue(all(k.lower() != "authorization" for k in seen["headers"]))
        self.assertEqual(self.cred.calls[-1], "remove")

    def test_the_door_listens_on_loopback_only_and_serves_after_a_refusal(self):
        port = free_port()
        env = dict(self.env, DOORS_PORT=str(port))
        seen = {}

        async def scenario():
            stop = asyncio.Event()
            loop = asyncio.get_running_loop()

            def refuse(url, body, headers=None):
                with socket.create_connection(("127.0.0.1", port), timeout=3):
                    seen["listening"] = True
                seen["url"] = url
                loop.call_soon_threadsafe(stop.set)
                return 403
            cred = FakeCred()
            with mock.patch.object(real, "_new_credential", lambda o: cred), mock.patch.object(real, "post", refuse):
                cfg = real.read_settings(env)
                with_credential(env)
                real.token_environment(env, cfg)
                _, web_app = real.build_sdk(env, cfg)
                await real.serve(web_app, port, PUBLIC, stop)
        with contextlib.redirect_stdout(self.out), contextlib.redirect_stderr(self.err):
            asyncio.run(scenario())
        self.assertTrue(seen.get("listening"))
        self.assertIn("Self-test passed", self.out.getvalue())
        with self.assertRaises(OSError):
            socket.create_connection(("127.0.0.1", port), timeout=1).close()        # stopped again

    def test_a_port_already_in_use_stops_the_door_with_a_sentence(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            s.listen(1)
            port = s.getsockname()[1]
            env = dict(self.env, DOORS_PORT=str(port))
            result, exc = self.go(env=env, patches=[mock.patch.object(real, "post", lambda *a, **k: 401)])
        self.assert_plain_refusal(exc)
        self.assertEqual(self.cred.calls[-1], "remove")


if __name__ == "__main__":
    unittest.main()
