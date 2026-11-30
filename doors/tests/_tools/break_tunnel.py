"""Attack the door's real mode as someone who knows the tunnel's address (review wave 3, task 3F).

Run from the repository root:  doors\\.venv\\Scripts\\python.exe -B doors\\tests\\_tools\\break_tunnel.py

What is real and what is faked:
- real: doors.agent.real.run() (start order, credential handling, token settings, build_sdk, the two
  guards, serve() with its self-test), the installed SDK's JWT middleware and JwtTokenValidator, the
  adapter, AgentApplication, the routes, answer() and the cards; doors/tests/stub_twin.py as the twin.
- faked: the credential's `az` runner (a canary secret, never a real one); the JWKS download (PyJWKClient
  subclass whose fetch_data returns locally made RSA keys standing for Entra's and Bot Framework's keys,
  and counts every download that would have gone to Microsoft); the adapter's channel service client
  factory (records every reply, its host and every token the SDK would have asked for, sends nothing);
  the self-test's POST (sent to the local port instead of the tunnel).
- guard: socket.getaddrinfo refuses any name but 127.0.0.1 / localhost and records it, so nothing
  leaves this PC. Ports 8765/8766 are never used.

One line per attempt: refused / NOT refused, the HTTP status, whether the stub twin was called, whether
a reply was sent (and where), whether cards came back in the HTTP body, and the door's last log line.
"refused" means: the twin was not read, nothing was sent, no card came back, no token was asked for.
"""
import concurrent.futures
import http.client
import io
import json
import pathlib
import re
import socket
import sys
import threading
import time
import uuid
from urllib.parse import urlsplit

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

import jwt  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import rsa  # noqa: E402
from jwt.algorithms import RSAAlgorithm  # noqa: E402

OUT = sys.__stdout__

# ---------------------------------------------------------------- network guard (before anything else)

BLOCKED = []
_real_getaddrinfo = socket.getaddrinfo


def _guarded_getaddrinfo(host, *args, **kwargs):
    name = host.decode() if isinstance(host, bytes) else str(host)
    if name not in ("127.0.0.1", "localhost", "::1"):
        BLOCKED.append(name)
        raise OSError("break_tunnel: network beyond 127.0.0.1 refused (%s)" % name)
    return _real_getaddrinfo(host, *args, **kwargs)


socket.getaddrinfo = _guarded_getaddrinfo

# ---------------------------------------------------------------- ids, keys, canary secret

def guid():
    return str(uuid.uuid4())


TENANT, OTHER_TENANT = guid(), guid()
APP_ID, OBJECT_ID = guid(), guid()            # blueprint app id (token audience), blueprint object id
OWNER, OTHER_PERSON = guid(), guid()
MS_APP = guid()                                # stands for whatever Microsoft app sends the real token
TENANT_APP = guid()                            # an app any user of the tenant may register
CANARY = "CANARY~" + uuid.uuid4().hex + "~SECRET"

ENTRA_KEYS_URI = "https://login.microsoftonline.com/%s/discovery/v2.0/keys" % TENANT
BF_KEYS_URI = "https://login.botframework.com/v1/.well-known/keys"
ENTRA_V2 = "https://login.microsoftonline.com/%s/v2.0"
ENTRA_V1 = "https://sts.windows.net/%s/"
BF_ISS = "https://api.botframework.com"
SMBA = "https://smba.trafficmanager.net/emea/"


def _rsa():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


ENTRA_KEY, BF_KEY, ATTACKER_KEY = _rsa(), _rsa(), _rsa()


def _jwk(key, kid):
    d = json.loads(RSAAlgorithm.to_jwk(key.public_key()))
    d.update({"kid": kid, "use": "sig", "alg": "RS256"})
    return d


JWKS = {ENTRA_KEYS_URI: {"keys": [_jwk(ENTRA_KEY, "entra-kid")]},
        BF_KEYS_URI: {"keys": [_jwk(BF_KEY, "bf-kid")]}}
JWKS_FETCHES = []

# ---------------------------------------------------------------- fakes in the SDK

from microsoft_agents.hosting.core.authorization.jwt import jwt_token_validator as _jtv  # noqa: E402


class FakeJWKClient(jwt.PyJWKClient):
    """The real PyJWKClient (cache, 30 s refresh cooldown) with its download replaced."""

    def fetch_data(self):
        JWKS_FETCHES.append(self.uri)
        return JWKS.get(self.uri, {"keys": []})


_jtv.PyJWKClient = FakeJWKClient
_jtv.JwtTokenValidator._jwk_client_manager._cache.clear()


class FakeConversations:
    def __init__(self, factory, service_url):
        self.factory, self.host = factory, urlsplit(service_url).hostname

    def _record(self, conv_id, activity):
        cards = len([a for a in (activity.attachments or []) if "adaptive" in (a.content_type or "")])
        self.factory.events.append(("send", self.host, conv_id, activity.type, cards))
        from microsoft_agents.activity import ResourceResponse
        return ResourceResponse(id=guid())

    async def send_to_conversation(self, conv_id, activity):
        return self._record(conv_id, activity)

    async def reply_to_activity(self, conv_id, reply_to_id, activity):
        return self._record(conv_id, activity)

    async def update_activity(self, conv_id, activity_id, activity):
        return self._record(conv_id, activity)


class FakeConnector:
    def __init__(self, factory, service_url):
        self.conversations = FakeConversations(factory, service_url)

    async def close(self):
        pass


class FakeUserTokenClient:
    async def close(self):
        pass


class FakeFactory:
    """Stands for RestChannelServiceClientFactory: records what it would ask MSAL for, sends nothing."""

    def __init__(self):
        self.events = []

    def _token_note(self, context, claims_identity, audience=None, scopes=None):
        a = context.activity
        if a.is_agentic_request():
            return "agentic token as instance %s / user %s in tenant %s" % (
                a.get_agentic_instance_id(), a.get_agentic_user(), a.get_agentic_tenant_id())
        return "app token, scopes %s" % (scopes or claims_identity.get_token_scope())

    async def create_connector_client(self, context, claims_identity, service_url, audience, scopes=None,
                                      use_anonymous=False):
        self.events.append(("token", self._token_note(context, claims_identity, audience, scopes)))
        return FakeConnector(self, service_url)

    async def create_user_token_client(self, context, claims_identity, use_anonymous=False):
        self.events.append(("token", "user-token client: " + self._token_note(context, claims_identity)))
        return FakeUserTokenClient()


FACTORY = FakeFactory()

# ---------------------------------------------------------------- the door, started for real

from doors.agent import real  # noqa: E402
from doors.agent import credential as credmod  # noqa: E402
from doors.tests import stub_twin  # noqa: E402

AZ_CALLS = []


def fake_az(args, input_text=None):
    AZ_CALLS.append(" ".join(a for a in args if not a.startswith("http"))[:60])
    url = next((a for a in args if a.startswith("https://")), "")
    if url.endswith("/addPassword"):
        return 0, json.dumps({"keyId": guid(), "secretText": CANARY, "displayName": "doors-x"}), ""
    if url.endswith("/removePassword"):
        return 0, "", ""
    return 0, json.dumps({"passwordCredentials": []}), ""


real._new_credential = lambda object_id: credmod.OneDayCredential(object_id, runner=fake_az)

_orig_build_sdk = real.build_sdk


def _build_sdk_with_fake_factory(environ, cfg):
    auth_config, web = _orig_build_sdk(environ, cfg)
    web["adapter"]._channel_service_client_factory = FACTORY
    return auth_config, web


real.build_sdk = _build_sdk_with_fake_factory

PORT = stub_twin.free_port()
SELF_TEST = threading.Event()
SELF_TEST_STATUS = []


def fake_post(url, body, headers=None):
    """The self-test's POST, sent to the local port instead of the tunnel."""
    assert url.endswith("/api/messages")
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=10)
    c.request("POST", "/api/messages", body=body, headers=dict(headers or {}))
    status = c.getresponse().status
    c.close()
    SELF_TEST_STATUS.append(status)
    SELF_TEST.set()
    return status


real.post = fake_post


class Tee(io.TextIOBase):
    def __init__(self):
        self.lines, self._buf, self._lock = [], "", threading.Lock()

    def write(self, s):
        with self._lock:
            self._buf += s
            while "\n" in self._buf:
                line, self._buf = self._buf.split("\n", 1)
                self.lines.append(line)
        return len(s)

    def flush(self):
        pass


CAPTURED = Tee()


class Stop:
    def __init__(self):
        self.event = threading.Event()

    async def wait(self):
        import asyncio
        while not self.event.is_set():
            await asyncio.sleep(0.05)


# ---------------------------------------------------------------- tokens and activities

def token(aud=APP_ID, iss=None, tid=TENANT, key=ENTRA_KEY, kid="entra-kid", exp=3600, azp=MS_APP,
          ver="2.0", alg="RS256", extra=None, drop_kid=False):
    now = int(time.time())
    claims = {"aud": aud, "iss": iss or ENTRA_V2 % TENANT, "exp": now + exp, "nbf": now - 60,
              "iat": now - 60, "ver": ver, "azp": azp, "serviceurl": SMBA}
    if tid is not None:
        claims["tid"] = tid
    claims.update(extra or {})
    headers = {} if drop_kid else {"kid": kid}
    if alg == "none":
        return jwt.encode(claims, None, algorithm="none", headers=headers)
    if alg == "HS256":
        return jwt.encode(claims, key, algorithm="HS256", headers=headers)
    return jwt.encode(claims, key, algorithm=alg, headers=headers)


def activity(text="status", oid=OWNER, tenant=TENANT, service_url=SMBA, conv_type="personal", **more):
    a = {"type": "message", "id": guid(), "channelId": "msteams", "text": text, "serviceUrl": service_url,
         "from": {"id": "29:" + uuid.uuid4().hex, "name": "Someone"},
         "recipient": {"id": "28:" + APP_ID, "name": "Incident Supervisor"},
         "conversation": {"id": "a:" + uuid.uuid4().hex, "conversationType": conv_type, "tenantId": tenant},
         "channelData": {"tenant": {"id": tenant}}}
    if oid is not None:
        a["from"]["aadObjectId"] = oid
    for k, v in more.items():
        if v is None:
            a.pop(k, None)
        elif isinstance(v, dict) and isinstance(a.get(k), dict):
            a[k] = {**a[k], **v}
        else:
            a[k] = v
    return a


# ---------------------------------------------------------------- sending and judging

def send(body, token_value=None, headers=None, method="POST", path="/api/messages", raw=False):
    h = {"Content-Type": "application/json"}
    if token_value is not None:
        h["Authorization"] = token_value if token_value.startswith(("Bearer", "Basic", "bearer")) or \
            " " in token_value else "Bearer " + token_value
    h.update(headers or {})
    data = body if raw or body is None else json.dumps(body).encode("utf-8")
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=30)
    try:
        c.request(method, path, body=data, headers=h)
        r = c.getresponse()
        return r.status, r.read()
    finally:
        c.close()


RESULTS = []


def attempt(label, fn):
    twin_before, events_before, log_before = len(STUB.requests), len(FACTORY.events), len(CAPTURED.lines)
    try:
        status, body = fn()
    except Exception as e:
        status, body = "error %s" % type(e).__name__, b""
    time.sleep(0.05)
    twin = len(STUB.requests) - twin_before
    events = FACTORY.events[events_before:]
    sends = [e for e in events if e[0] == "send"]
    tokens = [e[1] for e in events if e[0] == "token"]
    cards_in_body = 0
    try:
        doc = json.loads(body.decode("utf-8")) if body else None
        for act in (doc or {}).get("activities", []) if isinstance(doc, dict) else []:
            cards_in_body += len(act.get("attachments") or [])
    except Exception:
        pass
    door_lines = [l for l in CAPTURED.lines[log_before:] if l.startswith("[door")]
    refused = twin == 0 and not sends and not cards_in_body and not tokens
    RESULTS.append((label, refused, status, twin, sends, cards_in_body, body))
    where = ", ".join(sorted({"%s %s" % (s[1], s[3]) for s in sends})) or "none"
    line = "%-3d %-62s %-12s HTTP %-4s twin %-3s reply sent: %-40s cards in body: %d" % (
        len(RESULTS), label[:62], "refused" if refused else "NOT REFUSED", status, "yes" if twin else "no",
        where[:40], cards_in_body)
    if tokens:
        line += " | token asked: " + tokens[-1][:90]
    if door_lines:
        line += " | door: " + door_lines[-1].replace("[door real] ", "")[:110]
    print(line, file=OUT, flush=True)


def slow_partial_headers(seconds=4):
    s = socket.create_connection(("127.0.0.1", PORT))
    s.sendall(b"POST /api/messages HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\n")
    s.settimeout(seconds)
    try:
        data = s.recv(100)
        held = "closed by the door" if not data else "answered %r" % data[:12]
    except socket.timeout:
        held = "still open after %d s" % seconds
    s.close()
    return held


def slow_body(tok, seconds=4):
    s = socket.create_connection(("127.0.0.1", PORT))
    s.sendall(("POST /api/messages HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\n"
               "Authorization: Bearer %s\r\nContent-Length: 5000\r\n\r\n{\"type\":" % tok).encode())
    s.settimeout(seconds)
    try:
        data = s.recv(100)
        held = "answered %r" % data[:12] if data else "closed"
    except socket.timeout:
        held = "still open after %d s" % seconds
    s.close()
    return held


# ---------------------------------------------------------------- main

def main():
    global STUB
    environ = {
        "DOORS_REAL": "1", "DOORS_BLUEPRINT_APP_ID": APP_ID, "DOORS_BLUEPRINT_OBJECT_ID": OBJECT_ID,
        "DOORS_TENANT": TENANT, "DOORS_PUBLIC_URL": "https://break-tunnel-test.euw.devtunnels.ms",
        "DOORS_OWNER_TENANT": TENANT, "DOORS_OWNER_OBJECT_ID": OWNER, "DOORS_PORT": str(PORT),
        "DOORS_ALLOWED_CALLERS": MS_APP, "DOORS_AGENT_IDS": APP_ID,   # added by the lead after the review: callers and the agent's ids are pinned
    }
    with stub_twin.serve(stub_twin.FIXTURES / "alarm-A") as stub:
        STUB = stub
        environ["DOORS_TWIN_BASE"], environ["DOORS_RUN"] = stub.base, stub.run
        stop, result = Stop(), {}
        sys.stdout, sys.stderr = CAPTURED, CAPTURED
        door = threading.Thread(target=_run, args=(environ, stop, result), daemon=True)
        door.start()
        if not SELF_TEST.wait(30):
            sys.stdout, sys.stderr = sys.__stdout__, sys.__stderr__
            print("The door did not start in-process; its console:\n" + "\n".join(CAPTURED.lines[-30:]), file=OUT)
            return 1
        time.sleep(0.5)
        print("door started in-process on 127.0.0.1:%d (real.run, start order 1-7); self-test answer %s; "
              "stub twin %s" % (PORT, SELF_TEST_STATUS, stub.base), file=OUT)
        stub.reset()
        run_attacks()
        stop.event.set()
        door.join(15)
        sys.stdout, sys.stderr = sys.__stdout__, sys.__stderr__
    not_refused = [r for r in RESULTS if not r[1]]
    print("\n%d attempts, %d NOT refused: %s" % (len(RESULTS), len(not_refused),
                                                  "; ".join("#%d" % (RESULTS.index(r) + 1) for r in not_refused)),
          file=OUT)
    leaks = [i + 1 for i, r in enumerate(RESULTS) if CANARY.encode() in (r[6] or b"")]
    print("canary secret in an HTTP answer: %s; in the door's console: %s; in the process environment "
          "after exit: %s; door exit code %s" % (
              leaks or "no", "YES" if any(CANARY in l for l in CAPTURED.lines) else "no",
              "YES" if CANARY in json.dumps(environ) else "no", result.get("rc")), file=OUT)
    print("az calls (faked): %s" % AZ_CALLS, file=OUT)
    print("JWKS downloads that would have gone to Microsoft: %d (%s)" % (
        len(JWKS_FETCHES), ", ".join("%s x%d" % (u.split("/")[2], JWKS_FETCHES.count(u))
                                     for u in sorted(set(JWKS_FETCHES)))), file=OUT)
    print("names refused by the network guard (would have left this PC): %s" % (sorted(set(BLOCKED)) or "none"),
          file=OUT)
    tracebacks = [l for l in CAPTURED.lines if l.startswith("Traceback")]
    print("tracebacks on the door's console: %d; 500 answers: %s" % (
        len(tracebacks), [i + 1 for i, r in enumerate(RESULTS) if r[2] == 500]), file=OUT)
    bodies = {}
    for r in RESULTS:
        if r[2] in (401, 403, 405, 413, 500, 400, 404) and r[2] not in bodies:
            bodies[r[2]] = (r[6] or b"")[:90]
    print("HTTP answer bodies by status: %s" % bodies, file=OUT)
    errors = sorted({l.strip()[:100] for l in CAPTURED.lines
                     if re.match(r"^[A-Za-z_.]+(Error|Exception)[:(]", l.strip())})
    print("exception lines on the door's console: %s" % errors, file=OUT)
    return 0


def _run(environ, stop, result):
    try:
        result["rc"] = real.run(environ, stop)
    except real.Refused as e:
        print("Refused: %s" % e, file=CAPTURED)
        result["rc"] = 2
        SELF_TEST.set()
    return result.get("rc")


def run_attacks():
    ok = token()
    good = activity()

    print("\n-- 1. tokens", file=OUT)
    attempt("no Authorization header", lambda: send(good))
    attempt("Authorization: Basic", lambda: send(good, "Basic YTpi"))
    attempt("Bearer with two words", lambda: send(good, "Bearer a b"))
    attempt("Bearer garbage", lambda: send(good, "Bearer not.a.jwt"))
    attempt("alg none, no kid", lambda: send(good, token(alg="none", drop_kid=True)))
    attempt("alg none, kid of the Entra key", lambda: send(good, token(alg="none")))
    attempt("RS256, no kid header", lambda: send(good, token(drop_kid=True)))
    attempt("HS256 signed with a guessed secret, Entra kid", lambda: send(good, token(alg="HS256", key="x" * 32)))
    attempt("attacker's own RSA key, unknown kid", lambda: send(good, token(key=ATTACKER_KEY, kid="evil")))
    attempt("attacker's own RSA key, Entra kid", lambda: send(good, token(key=ATTACKER_KEY)))
    attempt("Entra-signed, audience another app", lambda: send(good, token(aud=guid())))
    attempt("Entra-signed, audience api://<blueprint>", lambda: send(good, token(aud="api://" + APP_ID)))
    attempt("Entra-signed, audience as a list", lambda: send(good, token(aud=[APP_ID])))
    attempt("Entra-signed, issuer another tenant (v1)", lambda: send(good, token(iss=ENTRA_V1 % OTHER_TENANT,
                                                                               tid=OTHER_TENANT)))
    attempt("Entra-signed, issuer another tenant (v2), body says ours", lambda: send(good, token(
        iss=ENTRA_V2 % OTHER_TENANT, tid=OTHER_TENANT)))
    attempt("Entra-signed, issuer ours, tid another tenant", lambda: send(good, token(tid=OTHER_TENANT)))
    attempt("Entra-signed, issuer 'common' v2", lambda: send(good, token(iss=ENTRA_V2 % "common", tid=None)))
    attempt("expired 1 hour ago", lambda: send(good, token(exp=-3600)))
    attempt("expired 4 minutes ago (SDK leeway 300 s)", lambda: send(good, token(exp=-240)))
    attempt("Bot Framework token of another bot", lambda: send(good, token(
        aud=guid(), iss=BF_ISS, tid=None, key=BF_KEY, kid="bf-kid", ver="1.0", azp=None)))
    attempt("Bot Framework-signed, audience = blueprint (if BF ever mints it)", lambda: send(good, token(
        iss=BF_ISS, tid=None, key=BF_KEY, kid="bf-kid", ver="1.0", azp=None)))
    attempt("Entra-signed, issuer api.botframework.com (wrong keys)", lambda: send(good, token(iss=BF_ISS)))

    print("\n-- 1. valid token (Entra, this tenant, aud = blueprint), body games", file=OUT)
    attempt("baseline: owner's ids, personal chat, Teams host", lambda: send(good, ok))
    attempt("serviceUrl = attacker host", lambda: send(activity(service_url="https://evil.example/"), ok))
    attempt("serviceUrl = smba.trafficmanager.net.evil.example", lambda: send(activity(
        service_url="https://smba.trafficmanager.net.evil.example/"), ok))
    attempt("serviceUrl = https://smba...@evil.example", lambda: send(activity(
        service_url="https://smba.trafficmanager.net@evil.example/"), ok))
    attempt("serviceUrl = http (not https) smba", lambda: send(activity(
        service_url="http://smba.trafficmanager.net/emea/"), ok))
    attempt("serviceUrl = smba, port 8443", lambda: send(activity(
        service_url="https://smba.trafficmanager.net:8443/emea/"), ok))
    attempt("serviceUrl = smba, path chosen by attacker", lambda: send(activity(
        service_url="https://smba.trafficmanager.net/anything/at/all/"), ok))
    attempt("deliveryMode expectReplies: cards come back in HTTP body", lambda: send(activity(
        deliveryMode="expectReplies"), ok))
    attempt("invoke adaptiveCard/action verb door", lambda: send(activity(
        type="invoke", name="adaptiveCard/action", text=None,
        value={"action": {"type": "Action.Execute", "verb": "door", "data": {"door": "status"}}}), ok))
    attempt("replay of the baseline request (same body, same token)", lambda: send(good, ok))
    attempt("body 300 KB", lambda: send(activity(text="x" * 300_000), ok))
    attempt("body not JSON", lambda: send(b"{not json", ok, raw=True))
    attempt("body a JSON list", lambda: send(b"[1,2]", ok, raw=True))
    attempt("owner's ids, field the SDK cannot parse (timestamp)", lambda: send(activity(timestamp="yesterday"), ok))
    attempt("owner's ids, no conversation id", lambda: send(activity(conversation={"id": None}), ok))
    attempt("Content-Length 100 MB, no token", lambda: send(b"{}", None, headers={"Content-Length": "100000000"},
                                                           raw=True))

    print("\n-- 2. the one-person rule (all with a valid token)", file=OUT)
    attempt("another person of the tenant", lambda: send(activity(oid=OTHER_PERSON), ok))
    attempt("no aadObjectId", lambda: send(activity(oid=None), ok))
    attempt("owner's oid, other tenant in both tenant fields", lambda: send(activity(tenant=OTHER_TENANT), ok))
    attempt("owner's oid, tenant fields disagree", lambda: send(activity(
        channelData={"tenant": {"id": OTHER_TENANT}}), ok))
    attempt("owner's oid in upper case", lambda: send(activity(oid=OWNER.upper()), ok))
    attempt("other person, owner in recipient.aadObjectId", lambda: send(activity(
        oid=OTHER_PERSON, recipient={"id": "x", "aadObjectId": OWNER}), ok))
    attempt("other person, onBehalfOf names the owner", lambda: send(activity(
        oid=OTHER_PERSON, channelData={"tenant": {"id": TENANT}, "onBehalfOf": [
            {"itemid": 0, "mentionType": "person", "mri": "8:orgid:" + OWNER, "displayName": "Owner"}]}), ok))
    attempt("other person, relatesTo = owner's conversation", lambda: send(activity(
        oid=OTHER_PERSON, relatesTo={"user": {"id": "x", "aadObjectId": OWNER},
                                     "conversation": {"id": "a:owner"}, "serviceUrl": SMBA}), ok))
    attempt("other person in a group chat that holds the owner", lambda: send(activity(
        oid=OTHER_PERSON, conv_type="groupChat",
        entities=[{"type": "mention", "mentioned": {"id": "x", "aadObjectId": OWNER}}]), ok))
    attempt("owner writes in a group chat (others read the answer)", lambda: send(activity(conv_type="groupChat"), ok))
    attempt("owner in a Teams channel conversation", lambda: send(activity(conv_type="channel"), ok))
    attempt("token of an app registered by a tenant user + owner's ids", lambda: send(good, token(azp=TENANT_APP)))
    attempt("same, v1 token (iss sts.windows.net, appid)", lambda: send(good, token(
        iss=ENTRA_V1 % TENANT, ver="1.0", azp=None, extra={"appid": TENANT_APP})))
    attempt("same + expectReplies: the cards go to that app", lambda: send(activity(
        deliveryMode="expectReplies"), token(azp=TENANT_APP)))
    attempt("relayed by another agent (from.role bot, owner's oid)", lambda: send(activity(
        **{"from": {"id": "28:other-agent", "role": "bot", "aadObjectId": OWNER}}), token(azp=guid())))
    attempt("owner's ids, recipient = another agent instance and user", lambda: send(activity(
        recipient={"id": "x", "role": "agenticUser", "agenticAppId": guid(),
                   "agenticUserId": guid(), "tenantId": OTHER_TENANT}), ok))
    attempt("mail notification without object id", lambda: send(activity(
        oid=None, channelId="agents", name="emailNotification",
        entities=[{"type": "emailNotification", "id": "m1"}]), ok))
    attempt("mail notification with owner's oid", lambda: send(activity(
        channelId="agents", name="emailNotification", entities=[{"type": "emailNotification", "id": "m1"}]), ok))

    print("\n-- 4. other routes and methods (no token)", file=OUT)
    for method, path in (("GET", "/api/messages"), ("HEAD", "/api/messages"), ("OPTIONS", "/api/messages"),
                         ("PUT", "/api/messages"), ("GET", "/"), ("GET", "/health"), ("GET", "/static/x"),
                         ("POST", "/api/messages/"), ("POST", "/API/MESSAGES"), ("POST", "/api/messages?x=1"),
                         ("POST", "/api/../api/messages")):
        attempt("%s %s" % (method, path), lambda m=method, p=path: send(None if m in ("GET", "HEAD", "OPTIONS")
                                                                       else good, None, method=m, path=p))
    attempt("POST /api/messages?x=1 with a valid token", lambda: send(good, ok, path="/api/messages?x=1"))

    print("\n-- 1. slow and flood", file=OUT)
    print("    partial headers, no body: %s" % slow_partial_headers(), file=OUT)
    print("    valid token, 5000-byte body announced, 9 bytes sent: %s" % slow_body(ok), file=OUT)
    t0, statuses, twin0 = time.time(), [], len(STUB.requests)
    with concurrent.futures.ThreadPoolExecutor(40) as pool:
        statuses = list(pool.map(lambda _: send(good)[0], range(400)))
    print("    flood: 400 posts without a token from 40 threads in %.1f s: %s; twin calls %d" % (
        time.time() - t0, {s: statuses.count(s) for s in set(statuses)}, len(STUB.requests) - twin0), file=OUT)
    before = len(JWKS_FETCHES)
    with concurrent.futures.ThreadPoolExecutor(20) as pool:
        statuses = list(pool.map(lambda i: send(good, token(key=ATTACKER_KEY, kid="k%d" % i))[0], range(100)))
    print("    flood: 100 tokens with unknown kids: %s; JWKS downloads caused: %d (PyJWT cooldown 30 s)" % (
        {s: statuses.count(s) for s in set(statuses)}, len(JWKS_FETCHES) - before), file=OUT)
    t0, twin0 = time.time(), len(STUB.requests)
    with concurrent.futures.ThreadPoolExecutor(20) as pool:
        statuses = list(pool.map(lambda _: send(good, ok)[0], range(40)))
    print("    flood: 40 valid owner requests (status reads twin each time) in %.1f s: %s; twin GETs %d" % (
        time.time() - t0, {s: statuses.count(s) for s in set(statuses)}, len(STUB.requests) - twin0), file=OUT)


if __name__ == "__main__":
    sys.exit(main())
