"""The door, real mode: the same answers as local mode, given as the Microsoft Agent 365 agent
"Incident Supervisor" (an agent user made from an Entra Agent ID blueprint). Wave 3: reading; wave 4: one
write (an approval) and the first message of the Supervisor when a case opens.

Start from the repository root:  doors\\.venv\\Scripts\\python.exe -B -m doors.agent.real

Start order; each failure is one plain sentence and the program exits (the credential, once made,
is always removed on the way out):
  1. refuse unless DOORS_REAL is exactly 1, and refuse local mode's markers (DOORS_PLAYGROUND,
     anonymous access) and identity settings set from outside (this program writes them itself);
  2. read DOORS_BLUEPRINT_APP_ID, DOORS_BLUEPRINT_OBJECT_ID, DOORS_TENANT, DOORS_PUBLIC_URL (https,
     the tunnel's address), the owner's ids (DOORS_OWNER_TENANT, DOORS_OWNER_OBJECT_ID), the twin
     settings of local mode, and check that the SDK parts real mode needs are installed;
  3. credential: sweep the old ones, make a one-day one, apply it to this process's environment only;
  4. require the token check on the settings (auth.require_token_check: no anonymous access, issuer
     list on), build the SDK objects, and require it wired on the application (auth.require_wired);
  5. bind 127.0.0.1 only, on DOORS_PORT (the tunnel points here);
  6. self-test through the public address: an activity without a token must be refused;
  7. serve.

Every request: POST to /api/messages only; then the SDK's token check (jwt_authorization_middleware);
then the serviceUrl rule and decide() on the raw activity. A refusal: no call to the twin, no reply
at all, one console line with the reason (never the message text). Then the same intents -> answer()
-> cards as local mode, with a typing indicator sent at once. A mail notification or any other
notification: one console line, nothing sent. Nothing is stored on disk.

Wave 4, what is no longer "reading only" (doors/docs/contract.md, "Wave 4: one write"):
  - One write (issue #2): with TWIN_DOOR_TOKEN set in this process's environment (at least 32 characters, the
    same token as the twin's), the "what waits for me" card shows "Approve" on a proposal to start the
    investigation; the click asks for a confirmation card; only its "Yes, approve" writes, through
    doors/agent/approve.py and TwinClient.act(): POST /api/actions start-investigation, channel "teams",
    signed_in_as the sender's display name from the activity, role DOORS_OWNER_ROLE ("QA manager"), the owner
    only (object id checked again), request_id "teams-" + a hash of the click's activity id. Typed text never
    writes. Without the token the button is not shown and a click answers one sentence.
  - The first message (issue #150): the owner's one-to-one conversation is kept in memory from his first
    accepted activity since start (the SDK's proactive Conversation: the reference and the token's claims).
    A background task reads the twin's cases every DOORS_ALARM_SECONDS (default 20); the first read is the
    baseline; a case id not seen before gets the status card, sent with adapter.continue_conversation_with_claims
    on the reference's continuation activity, whose recipient is the agent user as received (role, agenticAppId,
    agenticUserId, tenant), so the SDK's connector factory takes the same agentic token path as for a reply.
    One console line per send or failure, never the text.

Not proven before the real account exists (each written the way the installed code or Learn shows it):
  a. The reply leaves as the agent user. Nothing in this file asks for it: the SDK's
     RestChannelServiceClientFactory._get_agentic_token (microsoft_agents/hosting/core/
     rest_channel_service_client_factory.py) gets an agentic user token from the SERVICE_CONNECTION
     provider when the activity's recipient is agentic (Activity.is_agentic_request()). It needs the
     MSAL provider: package microsoft-agents-authentication-msal, NOT installed in doors\\.venv today
     (step 2 refuses with a sentence). MsalConnectionManager(**load_configuration_from_env(...)) as in
     https://learn.microsoft.com/microsoft-365/agents-sdk/configure-authentication-msal (Python).
  b. Setting names, read in microsoft_agents/hosting/core/authorization/agent_auth_configuration.py
     and microsoft_agents/activity/config/_load_configuration.py (keys split on "__"):
     CONNECTIONS__SERVICE_CONNECTION__SETTINGS__CLIENTID / __TENANTID / __CLIENTSECRET (written by
     credential.apply_to_environment; names also on https://learn.microsoft.com/microsoft-agent-365/
     developer/testing), __ANONYMOUS_ALLOWED=False and __VALIDATE_ISSUER=True (installed code; the
     guess "VALIDATEISSUER" in doors/docs/who-can-reach.md would be ignored silently),
     CONNECTIONSMAP__0__SERVICEURL=* and CONNECTIONSMAP__0__CONNECTION=SERVICE_CONNECTION (Learn's
     testing page writes CONNECTIONSMAP_0_SERVICEURL with single underscores, which the installed
     parser does not split; the observability page writes the double form).
  c. Not set on purpose: USE_AGENTIC_AUTH (no installed module reads it; only Learn's samples do) and
     AGENTAPPLICATION__USERAUTHORIZATION__HANDLERS__AGENTIC__SETTINGS__* (TYPE=AgenticUserAuthorization,
     SCOPES, ALTERNATEBLUEPRINTCONNECTIONNAME; Learn's testing page calls them required, but in the
     installed code they serve only tokens for other resources such as Graph, through
     app/oauth/_handlers/agentic_user_authorization.py; this wave calls no such resource).
  d. Issuers: set explicitly (ISSUERS) to DOORS_TENANT's Entra issuers, v1 and v2, plus Bot Framework's
     only with DOORS_ALLOW_BOTFRAMEWORK_ISSUER=1; the SDK adds Microsoft first-party issuers itself, so
     the door guard checks the issuer again (auth.issuer_allowed). The token's caller (azp / appid)
     must be in DOORS_ALLOWED_CALLERS; empty, the door is in learning mode (refuses all, logs the
     claims). The recipient is checked against DOORS_AGENT_IDS when set. Which issuer, caller and
     recipient ids Microsoft really sends is not on Learn (who-can-reach.md, point 8; review wave 3).
  e. Reply destinations: OutboundHostValidator(auth.SERVICE_HOSTS, enabled=True,
     include_default_microsoft_hosts=False) on the adapter (core/security/outbound_host_validator.py;
     enabled, it also refuses a token whose serviceurl claim's host differs from the activity's,
     core/_http_adapter_base.py), and auth.service_url_allowed() on every activity before the SDK.
     The serviceUrl Agent 365 really sends to an agent user is not known: if it is not
     smba.trafficmanager.net, every chat is refused (403) until auth.SERVICE_HOSTS is widened.
  f. A refused activity gets HTTP 202 with no body and never reaches the SDK; whether Teams retries
     a refused invoke (Action.Execute) is not known.
  g. What a notification is: channel "agents" with a sub-channel, an emailNotification / wpxComment
     entity, or a notification name (microsoft_agents_a365/notifications/models). If a Teams chat to
     the agent user arrives on channel "agents" with a sub-channel, the door stays silent and logs
     "notification turn": fail-safe, but the chat would then not be answered.
  h. Mail: the package's on_email route (agent_notification.py) is used and the handler sends
     nothing; whether anything sent in a mail turn would leave as an e-mail is not settled
     (spike-mail.md), which is why nothing is sent.
  i. A Windows console closed with the window's X does not run "finally": the credential then stays
     until its one-day end and the next start's sweep (credential.md, 3.3).
  j. The proactive send as the agent user (wave 4): the continuation activity's recipient is copied from the
     owner's message, so Activity.is_agentic_request() holds and RestChannelServiceClientFactory takes
     _get_agentic_token as for a reply (tested with a fake factory only). Whether Teams accepts a message the
     agent user starts (a continueConversation turn, not a reply to an activity) is not proven.
  k. signed_in_as is the display name Teams puts in from.name; a UPN is not in the activity (it would need a
     Graph or Teams roster call, not made). Whether Teams sends Action.Submit's data with "proposal" unchanged
     is not proven either.
"""
import asyncio
import hashlib
import json
import logging
import os
import re
import sys
import time
import traceback
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from doors.agent import approve
from doors.agent.app import FAILED, HOST, MAX_BODY_BYTES, answer, identity_settings, intent_of, settings
from doors.core import intents
from doors.core.twin_client import TwinClient, TwinError

TWIN_TIMEOUT = 15                 # seconds; Teams waits 25 for the answer
SELF_TEST_TIMEOUT = 20
REPLAY_SECONDS = 3600             # an accepted activity id is not accepted again for an hour
REPLAY_MAX = 5000                 # entries kept before old ones are dropped
MESSAGES_PATH = "/api/messages"
ALARM_SECONDS = 20                # the twin's cases are read this often for the first message (DOORS_ALARM_SECONDS)

LOCAL_MARKERS = ("DOORS_PLAYGROUND",)           # local mode's own setting
_GUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
_HOSTNAME = re.compile(r"[A-Za-z0-9.-]+")

SETTINGS_PREFIX = "CONNECTIONS__SERVICE_CONNECTION__SETTINGS__"
# Non-secret settings this program sets itself, after the credential is applied (see b. above).
TOKEN_SETTINGS = {
    SETTINGS_PREFIX + "ANONYMOUS_ALLOWED": "False",
    SETTINGS_PREFIX + "VALIDATE_ISSUER": "True",
    "CONNECTIONSMAP__0__SERVICEURL": "*",
    "CONNECTIONSMAP__0__CONNECTION": "SERVICE_CONNECTION",
}
SDK_PREFIXES = ("CONNECTIONS__", "CONNECTIONSMAP__", "AGENTAPPLICATION__")

# Notification markers (microsoft_agents_a365/notifications/models, lower case).
NOTIFICATION_ENTITIES = ("emailnotification", "wpxcomment")
NOTIFICATION_NAMES = ("emailnotification", "wpxcomment", "agentlifecycle")


class Refused(Exception):
    """A start condition failed; the message is one plain sentence."""


def _log(*words):
    print("[door real]", *words, file=sys.stderr, flush=True)


# ---------------------------------------------------------------- the sibling modules (one line each)

def _load_allowed(environ):
    from doors.agent import who
    return who.Allowed.from_env(environ)


def _decide(activity, allowed):
    """(ok, reason) for one raw activity dict; any failure of decide() refuses."""
    from doors.agent import who
    try:
        verdict = who.decide(activity, allowed)
    except Exception as e:
        return False, "the sender check failed (%s)" % type(e).__name__
    return bool(getattr(verdict, "ok", False)), str(getattr(verdict, "reason", "") or "no reason given")


def _service_url_allowed(url):
    from doors.agent import auth
    try:
        return bool(auth.service_url_allowed(url))
    except Exception:
        return False


def _require_token_check(config):
    from doors.agent import auth
    auth.require_token_check(config)


def _require_wired(web):
    from doors.agent import auth
    auth.require_wired(web)


def _reply_hosts():
    from doors.agent import auth
    return list(auth.SERVICE_HOSTS)


def _run_self_test(public_url):
    """(ok, reason) of auth.self_test (None = refused as it must be, else the reason); raising fails."""
    from doors.agent import auth
    try:
        result = auth.self_test(public_url, post)
    except Exception as e:
        return False, "%s: %s" % (type(e).__name__, _one_line(e))
    return (True, "") if result is None else (False, _one_line(result))


def _new_credential(blueprint_object_id):
    from doors.agent import credential
    return credential.OneDayCredential(blueprint_object_id)


def _one_line(error):
    return " ".join(str(error).split())[:200] or type(error).__name__


# ---------------------------------------------------------------- start checks (no SDK here)

def check_mode(environ):
    """Step 1."""
    if environ.get("DOORS_REAL") != "1":
        raise Refused("Real mode starts only with DOORS_REAL=1 exactly; for the Playground use "
                      "doors.agent.app.")
    local = [k for k in LOCAL_MARKERS if str(environ.get(k, "")).strip()]
    anonymous = [k for k, v in environ.items()
                 if k.upper().endswith("ANONYMOUS_ALLOWED") and str(v).strip().lower() not in ("", "false", "0")]
    if local or anonymous:
        raise Refused("Local mode's settings are set: %s. Remove them; real mode never runs without "
                      "a token check." % ", ".join(sorted(local + anonymous)))
    preset = identity_settings(environ)
    if preset:
        raise Refused("Identity settings are already set: %s. Remove them; real mode writes them "
                      "itself from the DOORS_* values and its own one-day credential." % ", ".join(preset))


def _guid(environ, name):
    value = str(environ.get(name, "")).strip()
    if not value:
        raise Refused("%s is not set." % name)
    if not _GUID.fullmatch(value):
        raise Refused("%s must be a GUID (8-4-4-4-12 hexadecimal)." % name)
    return value.lower()


def public_url_of(value):
    """'https://abc-3979.euw.devtunnels.ms' (a trailing / allowed) -> the same without the slash."""
    value = str(value or "").strip()
    if not value:
        raise Refused("DOORS_PUBLIC_URL is not set (the tunnel's https address).")
    try:
        parts = urlsplit(value)
        port = parts.port
    except ValueError:
        raise Refused("DOORS_PUBLIC_URL is not a readable address.") from None
    if (parts.scheme != "https" or not parts.hostname or not _HOSTNAME.fullmatch(parts.hostname)
            or parts.username or parts.password or parts.query or parts.fragment
            or parts.path not in ("", "/") or "@" in parts.netloc):
        raise Refused("DOORS_PUBLIC_URL must be https://<the tunnel's host>, with no path, user, "
                      "query or fragment.")
    if parts.hostname in ("127.0.0.1", "localhost") or parts.hostname.endswith(".localhost"):
        raise Refused("DOORS_PUBLIC_URL must be the tunnel's public address, not this PC.")
    return "https://%s%s" % (parts.hostname.lower(), ":%d" % port if port else "")


def read_settings(environ):
    """Step 2: a dict of everything the start needs; Refused with a sentence otherwise."""
    cfg = {
        "app_id": _guid(environ, "DOORS_BLUEPRINT_APP_ID"),
        "object_id": _guid(environ, "DOORS_BLUEPRINT_OBJECT_ID"),
        "tenant": _guid(environ, "DOORS_TENANT"),
        "public_url": public_url_of(environ.get("DOORS_PUBLIC_URL")),
    }
    for name in ("DOORS_OWNER_TENANT", "DOORS_OWNER_OBJECT_ID"):
        _guid(environ, name)
    try:
        cfg["port"], cfg["twin_base"], cfg["run"], _ = settings(environ)
    except ValueError as e:
        raise Refused(str(e)) from None
    try:
        cfg["allowed"] = _load_allowed(environ)
    except ImportError:
        raise Refused("doors/agent/who.py is missing: no sender check, no start.") from None
    except Exception as e:
        raise Refused("The owner's ids could not be read: %s." % _one_line(e).rstrip(".")) from None
    cfg["callers"] = _guid_list(environ, "DOORS_ALLOWED_CALLERS")
    cfg["agent_ids"] = _guid_list(environ, "DOORS_AGENT_IDS")
    bf = str(environ.get("DOORS_ALLOW_BOTFRAMEWORK_ISSUER", "") or "").strip()
    if bf not in ("", "0", "1"):
        raise Refused("DOORS_ALLOW_BOTFRAMEWORK_ISSUER must be 1 (accept) or unset / 0 (refuse).")
    cfg["allow_bf"] = bf == "1"
    cfg["issuers"] = _tenant_issuers(cfg["tenant"], cfg["allow_bf"])
    raw = str(environ.get("DOORS_ALARM_SECONDS", "") or "").strip()
    try:
        cfg["alarm_seconds"] = float(raw) if raw else ALARM_SECONDS
        if not 0 < cfg["alarm_seconds"] <= 3600:
            raise ValueError
    except ValueError:
        raise Refused("DOORS_ALARM_SECONDS must be a number of seconds from 0 to 3600 (default 20).") from None
    return cfg


def _guid_list(environ, name):
    """A comma-separated list of GUIDs (lower case, in order, no repeat); empty when unset."""
    out = []
    for part in str(environ.get(name, "") or "").split(","):
        part = part.strip()
        if not part:
            continue
        if not _GUID.fullmatch(part):
            raise Refused("%s must hold GUIDs separated by commas; one entry is not a GUID." % name)
        if part.lower() not in out:
            out.append(part.lower())
    return tuple(out)


def _tenant_issuers(tenant, allow_bf):
    from doors.agent import auth
    return auth.tenant_issuers(tenant, allow_bf)


def check_installed():
    """Step 2, end: the SDK parts real mode needs, before any credential is made."""
    missing = []
    for module, package in (("microsoft_agents.authentication.msal", "microsoft-agents-authentication-msal"),
                            ("microsoft_agents_a365.notifications", "microsoft-agents-a365-notifications"),
                            ("microsoft_agents.hosting.aiohttp", "microsoft-agents-hosting-aiohttp")):
        try:
            __import__(module)
        except ImportError:
            missing.append(package)
    for module in ("doors.agent.auth", "doors.agent.credential"):
        try:
            __import__(module)
        except ImportError:
            missing.append(module.replace(".", "/") + ".py")
    if missing:
        raise Refused("Real mode needs %s, not found in this environment." % ", ".join(missing))


def token_environment(environ, cfg):
    """After the credential is applied: check it landed, and set the non-secret token settings.

    Never prints a value. The secret is only checked for presence."""
    if str(environ.get(SETTINGS_PREFIX + "CLIENTID", "")).strip().lower() != cfg["app_id"]:
        raise Refused("The credential was not applied: the client id is not the blueprint's app id.")
    if str(environ.get(SETTINGS_PREFIX + "TENANTID", "")).strip().lower() != cfg["tenant"]:
        raise Refused("The credential was not applied: the tenant id is not DOORS_TENANT.")
    if not str(environ.get(SETTINGS_PREFIX + "CLIENTSECRET", "")).strip():
        raise Refused("The credential was not applied: no secret in this process's environment.")
    for key, value in TOKEN_SETTINGS.items():
        environ[key] = value
    # The accepted issuers, explicit (review M1): the tenant's Entra issuers, v1 and v2; Bot Framework's
    # only with DOORS_ALLOW_BOTFRAMEWORK_ISSUER=1. The SDK adds Microsoft first-party issuers on its own;
    # the door guard refuses those (auth.issuer_allowed).
    issuers = cfg.get("issuers") or _tenant_issuers(cfg["tenant"], cfg.get("allow_bf", False))
    environ[SETTINGS_PREFIX + "ISSUERS"] = " ".join(issuers)


# ---------------------------------------------------------------- notifications (SDK activity, no import)

def notification_kind(activity):
    """'email', another kind, or None for a chat message / card click."""
    ch = getattr(activity, "channel_id", None)
    channel = str(getattr(ch, "channel", None) or ch or "").split(":")[0].lower()
    sub = str(getattr(ch, "sub_channel", None) or "").lower()
    entities = [str(getattr(e, "type", "") or "").lower() for e in (getattr(activity, "entities", None) or [])]
    name = str(getattr(activity, "name", "") or "").lower()
    if "emailnotification" in entities or name == "emailnotification" or (channel == "agents" and sub == "email"):
        return "email"
    for marker in NOTIFICATION_ENTITIES + NOTIFICATION_NAMES:
        if marker in entities or name == marker:
            return marker
    if channel == "agents" and sub:
        return "agents/%s" % sub[:40]
    return None


# ---------------------------------------------------------------- the self-test's POST (stdlib)

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def post(url, body, headers=None):
    """POST body (bytes) to url with no proxy and no redirect; the HTTP status (int).

    Given to auth.self_test. A network failure raises (the self-test then fails)."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    request = urllib.request.Request(url, data=body, headers=dict(headers or {}), method="POST")
    try:
        with opener.open(request, timeout=SELF_TEST_TIMEOUT) as response:
            return response.status
    except urllib.error.HTTPError as e:
        return e.code


# ---------------------------------------------------------------- the first message (wave 4, issue #150)

class AlarmWatcher:
    """Reads the twin's cases every `interval` seconds; a case id not seen before gets the status card in the
    owner's one-to-one chat, sent proactively. The first read only records the baseline. In memory only."""

    def __init__(self, adapter, base, run, interval=ALARM_SECONDS):
        self.adapter, self.base, self.run, self.interval = adapter, base, run, interval
        self.conversation = None        # the SDK's proactive Conversation of the owner's chat
        self.baseline = None            # case ids at the first read; None before it
        self.sent = set()               # case ids already sent

    def remember(self, ctx):
        """Keeps the conversation of the owner's first accepted activity since start (the door guard lets only
        the owner, in a one-to-one chat, through)."""
        if self.conversation is not None:
            return
        from microsoft_agents.hosting.core.app.proactive import Conversation
        self.conversation = Conversation.from_turn_context(ctx)
        _log("alarm: the owner's chat is kept in memory for the first message")

    def _case_ids(self):
        data = TwinClient(self.base, self.run, timeout=TWIN_TIMEOUT).read("cases")
        cases = data.get("cases") if isinstance(data, dict) else None
        return [c["case_id"] for c in (cases or []) if isinstance(c, dict) and isinstance(c.get("case_id"), str)]

    async def poll(self):
        """One read of the cases and the sends it calls for. Never raises."""
        try:
            ids = await asyncio.to_thread(self._case_ids)
        except Exception as e:
            _log("alarm: the cases could not be read (%s)" % (str(e) if isinstance(e, TwinError) else type(e).__name__))
            return
        if self.baseline is None:
            self.baseline = set(ids)
            _log("alarm: baseline of %d open case(s), nothing sent" % len(ids))
            return
        for case_id in ids:
            if case_id in self.baseline or case_id in self.sent:
                continue
            if self.conversation is None:
                _log("alarm: case %s opened, but no chat of the owner is known yet; tried again at the next read"
                     % case_id)
                continue
            try:
                await self._send(case_id)
            except Exception as e:
                _log("alarm failed: case %s (%s)" % (case_id, type(e).__name__))
                continue
            self.sent.add(case_id)
            _log("alarm sent: case %s" % case_id)

    async def _send(self, case_id):
        from microsoft_agents.activity import Activity, Attachment
        from microsoft_agents.hosting.core.app.proactive import Conversation
        client = TwinClient(self.base, self.run, timeout=TWIN_TIMEOUT)
        items = ["A case opened in the twin: %s. Here is where the run stands." % case_id]
        items += await asyncio.to_thread(answer, intents.Intent("status"), client)
        conv = self.conversation
        claims = Conversation.identity_from_claims(conv.claims)
        continuation = conv.conversation_reference.get_continuation_activity()
        failures = []

        async def callback(ctx):
            try:
                for item in items:
                    if isinstance(item, str):
                        await ctx.send_activity(item)
                    else:
                        await ctx.send_activity(Activity(type="message", attachments=[
                            Attachment(content_type="application/vnd.microsoft.card.adaptive", content=item)]))
            except Exception as e:          # the adapter's turn-error handler would otherwise swallow it
                failures.append(e)

        await self.adapter.continue_conversation_with_claims(claims, continuation, callback)
        if failures:
            raise failures[0]

    async def watch(self, stop=None):
        """Waits one interval, then reads (the first read is the baseline), and again every interval."""
        while not (stop and stop.is_set()):
            await asyncio.sleep(self.interval)
            await self.poll()


# ---------------------------------------------------------------- the SDK part

def _sdk_environment(environ):
    return {k: v for k, v in environ.items() if k.upper().startswith(SDK_PREFIXES)}


def build_sdk(environ, cfg):
    """(auth configuration, aiohttp application). Imports the SDK here only. No network call."""
    from aiohttp import web as aioweb
    from microsoft_agents.activity import Activity, Attachment, load_configuration_from_env
    from microsoft_agents.authentication.msal import MsalConnectionManager
    from microsoft_agents.hosting.aiohttp import CloudAdapter, jwt_authorization_middleware, start_agent_process
    from microsoft_agents.hosting.core import (AgentApplication, MemoryStorage, RouteRank, TurnContext,
                                               TurnState)
    from microsoft_agents.hosting.core.security import OutboundHostValidator
    from microsoft_agents_a365.notifications import AgentNotification

    # The activity model logs a refused body with its values (the sender's text) and a traceback
    # (microsoft_agents/activity/activity.py, "Validation error for Activity"): silenced; the outer
    # guard logs the exception's type instead.
    logging.getLogger("microsoft_agents.activity").setLevel(logging.CRITICAL)
    sdk_config = load_configuration_from_env(_sdk_environment(environ))
    connections = MsalConnectionManager(**sdk_config)
    auth_config = connections.get_default_connection_configuration()
    # Enabled, the validator also refuses a token whose serviceurl claim's host differs from the
    # activity's (_http_adapter_base.py); hosts: auth.SERVICE_HOSTS only, not the SDK's wider default list.
    adapter = CloudAdapter(connection_manager=connections, host_validator=OutboundHostValidator(
        _reply_hosts(), enabled=True, include_default_microsoft_hosts=False))
    agent = AgentApplication[TurnState](storage=MemoryStorage(), adapter=adapter, connection_manager=connections,
                                        start_typing_timer=False)      # typing only after the checks
    notes = AgentNotification(agent)
    base, run = cfg["twin_base"], cfg["run"]
    greeted = set()
    alarm = AlarmWatcher(adapter, base, run, cfg.get("alarm_seconds", ALARM_SECONDS))

    async def send(ctx, items):
        for item in items:
            if isinstance(item, str):
                await ctx.send_activity(item)
            else:
                await ctx.send_activity(Activity(type="message", attachments=[
                    Attachment(content_type="application/vnd.microsoft.card.adaptive", content=item)]))

    async def reply(ctx, intent, pasted_length=None):
        if notification_kind(ctx.activity):                 # second wall: never answer a notification
            _log("notification turn (%s): nothing sent" % notification_kind(ctx.activity))
            return
        alarm.remember(ctx)
        if ctx.activity.type == "message":
            await ctx.send_activity(Activity(type="typing"))
        _log("intent:", intent.name)
        client = TwinClient(base, run, timeout=TWIN_TIMEOUT)
        if intent.name == "approve":
            items = await asyncio.to_thread(approve.ask, intent, client)
        elif intent.name == "approve_confirm":
            a = ctx.activity
            frm = a.from_property
            items = await asyncio.to_thread(approve.confirm, intent, client, a.id,
                                            getattr(frm, "aad_object_id", None), getattr(frm, "name", None),
                                            cfg["allowed"])
        else:
            items = await asyncio.to_thread(answer, intent, client, pasted_length, approve.token_set())
        await send(ctx, items)

    @notes.on_email(rank=RouteRank.FIRST)
    async def on_mail(ctx, state, notification):
        _log("mail turn: nothing sent")

    def other_notification(ctx):
        kind = notification_kind(ctx.activity)
        return kind is not None and kind != "email"

    async def on_other_notification(ctx, state):
        _log("notification turn (%s): nothing sent" % notification_kind(ctx.activity))

    agent.add_route(other_notification, on_other_notification, rank=RouteRank.FIRST)

    @agent.adaptive_card.action_submit(re.compile(r"."), submit_filter="door", rank=RouteRank.FIRST)
    async def on_submit(ctx: TurnContext, state: TurnState, data):
        await reply(ctx, intents.from_card(data))

    @agent.adaptive_card.action_execute("door")
    async def on_execute(ctx: TurnContext, state: TurnState, data):
        await reply(ctx, intents.from_card(data))
        return None

    @agent.activity("message")
    async def on_message(ctx: TurnContext, state: TurnState):
        a = ctx.activity
        typed = len(a.text.strip()) if isinstance(a.text, str) else None
        await reply(ctx, intent_of(a.text, a.value), typed)

    @agent.conversation_update("membersAdded")
    async def on_members_added(ctx: TurnContext, state: TurnState):
        conv = getattr(ctx.activity.conversation, "id", None)
        if conv in greeted or notification_kind(ctx.activity):
            return
        greeted.add(conv)
        await send(ctx, answer(intents.Intent("help"), None))

    async def on_anything_else(ctx, state):      # so the SDK never logs "No route found ... with text"
        _log("ignored activity of type %.40r" % (ctx.activity.type,))

    agent.add_route(lambda ctx: True, on_anything_else, rank=RouteRank.LAST)

    @agent.error
    async def on_error(ctx: TurnContext, err: Exception):
        traceback.print_exception(type(err), err, err.__traceback__, file=sys.stderr)
        if notification_kind(ctx.activity):
            _log("notification turn: error, nothing sent")
            return
        try:
            await ctx.send_activity(FAILED)
        except Exception:
            traceback.print_exc(file=sys.stderr)

    async def messages(req):
        return await start_agent_process(req, agent, adapter)

    web = aioweb.Application(client_max_size=MAX_BODY_BYTES,
                             middlewares=[_outer_guard(aioweb), jwt_authorization_middleware,
                                          _door_guard(aioweb, cfg)])
    web.router.add_post(MESSAGES_PATH, messages)
    web["agent_configuration"] = auth_config        # read by jwt_authorization_middleware
    web["agent_app"] = agent
    web["adapter"] = adapter
    web["alarm"] = alarm               # started by serve(), after the self-test
    return auth_config, web


def _outer_guard(aioweb):
    """Before the token check: POST to /api/messages only; a 401 from the token check is logged.

    Any exception below (a token the SDK cannot even read, such as one with no kid, which its validator
    lets escape as KeyError; an activity its model refuses) becomes a plain answer and one line naming
    the exception's type only (its text may hold the sender's words): 401 when the token check had not
    passed, 400 after it. Never a 500, never a traceback (review L1, L3)."""
    @aioweb.middleware
    async def outer(req, handler):
        if req.method != "POST" or req.path != MESSAGES_PATH:
            return aioweb.Response(status=405 if req.path == MESSAGES_PATH else 404)
        try:
            response = await handler(req)
        except aioweb.HTTPException:
            raise
        except Exception as e:
            if req.get("claims_identity") is None:
                _log("refused (401, nothing sent, twin not read): the token could not be read (%s)"
                     % type(e).__name__)
                return aioweb.Response(status=401)
            _log("refused (400): the activity could not be read (%s)" % type(e).__name__)
            return aioweb.Response(status=400)
        if response.status == 401 and req.get("claims_identity") is None:
            _log("refused (401, nothing sent, twin not read): no valid token")
        return response
    return outer


def _host_of(url):
    try:
        return urlsplit(url).hostname if isinstance(url, str) else None
    except ValueError:
        return None


def _claims_of(req):
    identity = req.get("claims_identity")
    claims = getattr(identity, "claims", None)
    return claims if isinstance(claims, dict) else {}


def _door_guard(aioweb, cfg):
    """After the token check, in order: the token's issuer, expiry and caller; the body's delivery mode,
    serviceUrl, one-to-one conversation and recipient; then decide() (the owner). Any refusal: the twin
    is not read, nothing is sent, no card in the answer, and the request never reaches the SDK.

    No caller pinned (DOORS_ALLOWED_CALLERS empty): learning mode, every activity is refused and the
    token's non-secret claims and the recipient's ids are logged so that they can be pinned."""
    from doors.agent import auth, who
    allowed, callers, agent_ids = cfg["allowed"], set(cfg.get("callers") or ()), cfg.get("agent_ids") or ()
    issuers, tenant = cfg["issuers"], cfg["tenant"]

    def refuse(status, reason, kind):
        how = "no reply" if status == 202 else "%d, nothing sent" % status
        _log("refused (%s, twin not read): %.200s (type %.40r)" % (how, " ".join(str(reason).split()), kind))
        return aioweb.Response(status=status)

    @aioweb.middleware
    async def door(req, handler):
        try:
            body = await req.read()             # aiohttp keeps it for the SDK's own read
        except aioweb.HTTPRequestEntityTooLarge:
            _log("refused (413): body over %d bytes" % MAX_BODY_BYTES)
            return aioweb.Response(status=413)
        try:
            activity = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            activity = None
        if not isinstance(activity, dict):
            _log("refused (400): the body is not a JSON activity")
            return aioweb.Response(status=400)
        kind = activity.get("type") if isinstance(activity.get("type"), str) else None
        claims = _claims_of(req)
        # 1. who obtained the token (review H1, M1, L2 leeway)
        if not auth.issuer_allowed(claims, issuers):
            return refuse(401, "token issuer not accepted (%s)" % auth.claims_line({"iss": claims.get("iss")}), kind)
        if not auth.fresh(claims, time.time()):
            return refuse(401, "token expired", kind)
        if not callers:
            _log("learning (refused, nothing sent, twin not read): token %s | activity type=%.20r "
                 "channelId=%.20r conversationType=%.20r serviceUrl host=%.60r | recipient %s" % (
                     auth.claims_line(claims), kind, activity.get("channelId"),
                     (activity.get("conversation") or {}).get("conversationType")
                     if isinstance(activity.get("conversation"), dict) else None,
                     _host_of(activity.get("serviceUrl")), who.recipient_line(activity)))
            return aioweb.Response(status=202)
        caller = auth.caller_of(claims)
        if caller not in callers:
            return refuse(403, "token caller %s is not pinned in DOORS_ALLOWED_CALLERS" % (caller or "absent"), kind)
        # 2. the body
        verdict = who.delivery_ok(activity)
        if not verdict.ok:
            return refuse(403, verdict.reason, kind)
        service_url = activity.get("serviceUrl")
        if not isinstance(service_url, str) or not _service_url_allowed(service_url):
            return refuse(403, "serviceUrl host %.80r not allowed" % (_host_of(service_url),), kind)
        verdict = who.one_to_one(activity)
        if not verdict.ok:
            return refuse(202, verdict.reason, kind)
        verdict = who.recipient_ok(activity, agent_ids, tenant)
        if not verdict.ok:
            return refuse(202, verdict.reason, kind)
        if not agent_ids:
            _log("recipient not checked (DOORS_AGENT_IDS unset): %s" % who.recipient_line(activity))
        # 3. the owner
        ok, reason = _decide(activity, allowed)
        if not ok:
            return refuse(202, reason, kind)
        # 4. a request already answered (review L2): the same body again within the hour. Changing one
        # byte defeats it, but changing the body needs a token holder, whom step 1 already pins.
        if not activity.get("id"):
            return refuse(202, "no activity id", kind)
        key = hashlib.sha256(body).hexdigest()
        now = time.time()
        if len(seen) > REPLAY_MAX:
            for k in [k for k, t in seen.items() if now - t > REPLAY_SECONDS]:
                del seen[k]
        if key in seen and now - seen[key] <= REPLAY_SECONDS:
            return refuse(202, "the same activity again (replay or retry)", kind)
        seen[key] = now
        return await handler(req)

    seen = {}           # sha256 of an accepted body -> time accepted; in memory only
    return door


async def serve(web, port, public_url, stop=None):
    """Steps 5 to 7: bind 127.0.0.1:port, self-test through the public address, then serve until stop."""
    from aiohttp import web as aioweb
    runner = aioweb.AppRunner(web, access_log=None)
    watcher = None
    await runner.setup()
    try:
        site = aioweb.TCPSite(runner, HOST, port)
        try:
            await site.start()
        except OSError as e:
            raise Refused("Port %d on %s could not be opened (%s)." % (
                port, HOST, e.strerror or type(e).__name__)) from None
        print("Listening on http://%s:%d%s (the tunnel points here)." % (HOST, port, MESSAGES_PATH), flush=True)
        ok, reason = await asyncio.to_thread(_run_self_test, public_url)
        if not ok:
            raise Refused("The self-test through %s failed (%s): a request without a token must be "
                          "refused. Nothing is served." % (public_url, reason or "no reason given"))
        print("Self-test passed: %s refuses a request without a token." % public_url, flush=True)
        print("Serving. %s Nothing stored on disk." % (
            "Approvals write to the twin through its door token (TWIN_DOOR_TOKEN)." if approve.token_set()
            else "No TWIN_DOOR_TOKEN: reading only, no Approve button."), flush=True)
        alarm = web.get("alarm")
        if isinstance(alarm, AlarmWatcher):
            watcher = asyncio.create_task(alarm.watch())
            print("The twin's cases are read every %g s; a new case is sent to the owner's chat." % alarm.interval,
                  flush=True)
        await (stop or asyncio.Event()).wait()
    finally:
        if watcher is not None:
            watcher.cancel()
        await runner.cleanup()


# ---------------------------------------------------------------- main

def mode_lines(cfg):
    """The start-up lines that say which mode the door is in (no secret, ids only)."""
    callers = cfg.get("callers") or ()
    if callers:
        first = "Callers pinned (DOORS_ALLOWED_CALLERS): %s. A token obtained by any other app is refused." % (
            ", ".join(callers))
    else:
        first = ("LEARNING MODE: no caller pinned (DOORS_ALLOWED_CALLERS is empty). Every activity is refused "
                 "and nothing is answered; each token's iss, aud, azp/appid, tid, ver and serviceurl and the "
                 "recipient's ids are logged, to be pinned.")
    issuers = "Issuers accepted: %s%s." % (", ".join(cfg.get("issuers") or ()), "" if cfg.get("allow_bf") else
                                           " (Bot Framework's refused; DOORS_ALLOW_BOTFRAMEWORK_ISSUER=1 accepts it)")
    agents = ("Recipient must be one of DOORS_AGENT_IDS: %s." % ", ".join(cfg["agent_ids"]) if cfg.get("agent_ids")
              else "Recipient not checked (DOORS_AGENT_IDS unset): logged on every activity.")
    return [first, issuers, agents, "One-to-one chats only; deliveryMode other than normal refused."]


def _scrub(text, environ):
    """text with the secret now held in environ replaced (an SDK message could carry it)."""
    secret = str(environ.get(SETTINGS_PREFIX + "CLIENTSECRET", "") or "")
    return text.replace(secret, "<secret>") if len(secret) >= 4 else text


def _print_traceback(error, environ):
    """The traceback to the console log only, with the secret scrubbed out."""
    text = "".join(traceback.format_exception(type(error), error, error.__traceback__))
    print(_scrub(text, environ), file=sys.stderr, end="", flush=True)


def _remove(cred):
    """True when removed; never raises, never prints the secret."""
    try:
        if cred.remove() is not False:
            print("Credential removed.", file=sys.stderr, flush=True)
        return True
    except Exception as e:
        print("The credential could not be removed (%s: %s); it ends within a day and the next start "
              "sweeps it." % (type(e).__name__, _one_line(e).rstrip(".")), file=sys.stderr, flush=True)
        return False


def run(environ, stop=None):
    """The start order. Refused carries the sentence; the credential is removed whatever happens."""
    check_mode(environ)
    cfg = read_settings(environ)
    check_installed()
    try:
        cred = _new_credential(cfg["object_id"])
    except Exception as e:
        raise Refused("The credential could not be prepared: %s." % _one_line(e).rstrip(".")) from None
    removed = True
    try:
        try:
            cred.sweep()
            warning = getattr(cred, "foreign_warning", lambda: None)()
            if warning:
                print(warning, file=sys.stderr, flush=True)
            cred.make()
            cred.apply_to_environment(environ, cfg["app_id"], cfg["tenant"])
        except Refused:
            raise
        except Exception as e:
            raise Refused("The one-day credential could not be made (%s): %s." % (
                type(e).__name__, _one_line(e).rstrip("."))) from None
        token_environment(environ, cfg)
        try:
            _require_token_check(_sdk_environment(environ))
        except Exception as e:
            raise Refused("The token check is not as required: %s." % _one_line(e).rstrip(".")) from None
        try:
            auth_config, web = build_sdk(environ, cfg)
        except Exception as e:
            _print_traceback(e, environ)
            raise Refused("The SDK could not be built (%s): %s. The traceback is above." % (
                type(e).__name__, _scrub(_one_line(e), environ).rstrip("."))) from None
        try:
            _require_wired(web)
        except Exception as e:
            raise Refused("The token check is not wired on the application: %s." % _one_line(e).rstrip(".")) from None
        print("Real mode as the Incident Supervisor agent; twin %s, run %s; replies only to allowed "
              "Microsoft hosts; the owner only." % (cfg["twin_base"], cfg["run"]), flush=True)
        for line in mode_lines(cfg):
            print(line, flush=True)
        try:
            asyncio.run(serve(web, cfg["port"], cfg["public_url"], stop))
        except (Refused, KeyboardInterrupt):
            raise
        except Exception as e:
            _print_traceback(e, environ)
            raise Refused("The door stopped on an error (%s); the traceback is above." % type(e).__name__) from None
    finally:
        removed = _remove(cred)       # safe when nothing was made (credential.remove returns False)
    return 0 if removed else 1


def main(environ=None):
    environ = os.environ if environ is None else environ
    try:
        return run(environ)
    except Refused as e:
        print("Refused: %s" % e, file=sys.stderr, flush=True)
        return 2
    except KeyboardInterrupt:
        return 0
    except Exception as e:          # last wall: a sentence, never a traceback with a message in it
        print("Refused: the start failed on an unexpected error (%s)." % type(e).__name__,
              file=sys.stderr, flush=True)
        return 2


if __name__ == "__main__":
    sys.exit(main())
