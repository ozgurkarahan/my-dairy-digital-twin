"""The door, local mode: a chat in the Microsoft 365 Agents Playground on this PC, answered with cards.

Start from the repository root:  doors\\.venv\\Scripts\\python.exe -B -m doors.agent.app

Reading only. A message or a card click becomes one Intent (doors.core.intents); every intent but
help and pasted_mail reads the twin once through TwinClient.gather() (GET only, no write method);
the answer is a list of Adaptive Cards (plain dicts from doors.core) or plain sentences.
No model is called, nothing is stored on disk, no identity: local mode only, bound to 127.0.0.1.
Every request passes check_request() first: the reply goes only to the Playground's port
(DOORS_PLAYGROUND, default http://127.0.0.1:56150); any other serviceUrl, Host or Origin gets 403.

The work is done by answer(), which imports nothing of the SDK, so that it can be tested without
the SDK and reused by the real mode of a later wave. The SDK code is the thin part at the bottom.
"""
import json
import os
import re
import sys
import traceback
from urllib.parse import urlsplit

from doors.core import cards_case, cards_status, intents
from doors.core.twin_client import TwinClient, TwinError

HOST = "127.0.0.1"                # fixed: not a setting
DEFAULT_PORT = 3978
DEFAULT_TWIN_BASE = "http://127.0.0.1:8871"
DEFAULT_RUN = "doors-A"
DEFAULT_PLAYGROUND = "http://127.0.0.1:56150"   # the only address a reply may go to (its port is what counts)
MAX_CARDS = 10                    # cards sent for one answer; the rest are counted, never dropped silently
OWNER_PORTS = (8765, 8766)        # the owner's servers: never used by the door
MAX_BODY_BYTES = 256 * 1024       # a larger request is refused
PASTED_MAX_CHARS = 16_000         # same figure as cards_case.PASTED_MAX_CHARS; checked here on the text as typed
LOOPBACK_NAMES = ("127.0.0.1", "localhost")

FAILED = "Something went wrong in the door; nothing was written."
# Wave 4: approving is real mode's only, with the twin's door token. Here (and in real mode without the token)
# an approve click gets this one sentence, and no card shows the Approve button.
APPROVE_OFF = ("Approving from this chat is off: it needs the Teams door with the twin's door token "
               "(TWIN_DOOR_TOKEN). Nothing was written.")

# Settings that would give the program a real identity (Microsoft 365 Agents SDK connection
# settings read by load_configuration_from_env, and the usual Bot Framework / Teams names).
# Local mode refuses to start when one is set: real mode is a later wave.
# Real-mode settings: when one is present at all (any value, even empty), local mode refuses to start.
# Checked in main() only, so settings() and the rest stay usable by doors/agent/real.py.
REAL_MODE_SETTINGS = ("DOORS_REAL", "DOORS_BLUEPRINT_APP_ID", "DOORS_BLUEPRINT_OBJECT_ID", "DOORS_PUBLIC_URL",
                      "DOORS_OWNER_OBJECT_ID", "DOORS_OWNER_TENANT", "DOORS_TENANT")
IDENTITY_PREFIXES = ("CONNECTIONS__", "CONNECTIONSMAP__", "AGENTAPPLICATION__USERAUTHORIZATION")
IDENTITY_NAMES = ("CLIENT_ID", "CLIENT_SECRET", "TENANT_ID", "CLIENTID", "CLIENTSECRET", "TENANTID",
                  "MICROSOFTAPPID", "MICROSOFTAPPPASSWORD", "MICROSOFTAPPTENANTID", "MICROSOFTAPPTYPE",
                  "BOT_ID", "BOT_PASSWORD", "AZURE_CLIENT_ID", "AZURE_CLIENT_SECRET", "AZURE_TENANT_ID")


# ---------------------------------------------------------------- the work (no SDK here)

def _log(*words):
    print("[door]", *words, file=sys.stderr, flush=True)


_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_ISO_MINUTE = re.compile(r"(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})")


def story_time(value):
    """'2026-11-03T15:00' (seconds or a zone may follow) -> '3 Nov 15:00', as the cards show story times."""
    if not isinstance(value, str) or not value.strip():
        return "not read"
    m = _ISO_MINUTE.match(value.strip())
    if not m or not 1 <= int(m.group(2)) <= 12:
        return value.strip()
    return "%d %s %s:%s" % (int(m.group(3)), _MONTHS[int(m.group(2)) - 1], m.group(4), m.group(5))


def _n(number):
    return "{:,}".format(number)


def _twin_sentence(error):
    said = " ".join(str(getattr(error, "message", "") or "").split()).rstrip(".")
    return "The twin did not answer: %s." % (said or "no reason given")


def _cards_for(intent, client, can_approve=False):
    """The cards (or sentences) of one intent, before the limit of MAX_CARDS."""
    name = intent.name
    if name in intents.CARD_ONLY:
        return [APPROVE_OFF]                                       # no call to the twin, nothing written
    if name == "pasted_mail":
        return [cards_case.pasted_mail_card(intent.arg)]          # no call to the twin at all
    if name not in ("status", "waiting", "scope", "mail"):
        return [cards_status.help_card()]
    snapshot = client.gather()
    if name == "status":
        return cards_status.status_cards(snapshot)
    if name == "waiting":
        return cards_status.waiting_cards(snapshot, can_approve)
    if name == "scope":
        cases = snapshot.get("cases") if isinstance(snapshot.get("cases"), dict) else {}
        open_cases = [c for c in (cases.get("cases") or []) if isinstance(c, dict)]
        if not open_cases:
            return ["No case is open in run %s at story time %s." % (
                snapshot.get("run"), story_time(snapshot.get("cursor")))]
        out = []
        for case in open_cases:
            cid = case.get("case_id")
            out.extend(cards_case.scope_cards(
                case, (snapshot.get("scope_brief") or {}).get(cid), (snapshot.get("notice") or {}).get(cid),
                snapshot.get("decisions"), snapshot.get("cursor"), snapshot.get("agent_runs")))
        return out
    # mail
    inbox = [m for m in (snapshot.get("inbox") or []) if isinstance(m, dict)]
    if not inbox:
        return ["No laboratory e-mail is in the inbox of run %s at story time %s." % (
            snapshot.get("run"), story_time(snapshot.get("cursor")))]
    out = []
    for item in inbox:
        out.extend(cards_case.lab_mail_cards(item, snapshot.get("cursor")))
    return out


def _limit(items):
    """At most MAX_CARDS items, and a sentence that says how many more there are."""
    if len(items) <= MAX_CARDS:
        return items
    more = len(items) - MAX_CARDS
    return items[:MAX_CARDS] + [
        "%s not sent in this chat: one answer holds at most %d cards. Nothing was left out of the list "
        "on the twin's page." % ("1 more card is" if more == 1 else "%d more cards are" % more, MAX_CARDS)]


def _too_long_paste(intent, pasted_length):
    """The refusal sentence of a pasted mail longer than PASTED_MAX_CHARS, or None.

    intents.parse keeps at most intents.MAX_MAIL_CHARS of the text, so the card alone cannot say the
    true length: the handler gives it (the stripped text as typed); without it, a kept text of the full
    MAX_MAIL_CHARS is said to be "at least" that long."""
    if intent.name != "pasted_mail":
        return None
    kept = len(intent.arg or "")
    if isinstance(pasted_length, int) and pasted_length >= kept:
        length, at_least = pasted_length, False
    else:
        length, at_least = kept, kept >= intents.MAX_MAIL_CHARS
    if length <= PASTED_MAX_CHARS:
        return None
    return ("The pasted e-mail is refused: the text has %s%s characters; at most %s are kept. "
            "Nothing was written." % ("at least " if at_least else "", _n(length), _n(PASTED_MAX_CHARS)))


def answer(intent, client, pasted_length=None, can_approve=False):
    """One intent -> the list of cards (dicts) and plain sentences (str) to send, in order. Never writes.

    pasted_length: the length of the message as typed (stripped), for a pasted mail; see _too_long_paste.
    can_approve: real mode with the door token only; the waiting card then shows "Approve" buttons.
    Blocking (the twin is read over HTTP): call it off the event loop. Never raises: a TwinError
    gives one plain sentence, anything else the FAILED sentence and the traceback on the console only.
    """
    try:
        refused = _too_long_paste(intent, pasted_length)
        if refused:
            return [refused]
        return _limit(_cards_for(intent, client, can_approve))
    except TwinError as e:
        _log("twin error:", str(e))
        return [_twin_sentence(e)]
    except Exception:
        traceback.print_exc(file=sys.stderr)
        return [FAILED]


def intent_of(text, value):
    """A message's text and value (a card click arrives as a message with a value) -> one Intent."""
    if isinstance(value, dict) and not (text or "").strip():
        return intents.from_card(value)
    return intents.parse(text)


# ---------------------------------------------------------------- the request guard (no SDK here)

_PORT_TEXT = re.compile(r"[1-9][0-9]{0,4}")
_URL_CHARS = re.compile(r"[A-Za-z0-9:/._~%-]+")     # no space, backslash, @, ?, #, control or non-ASCII


def _port_of(text):
    """'3978' -> 3978; None for anything else ('03978', '+3978', '', '70000', non-ASCII digits)."""
    if not isinstance(text, str) or not _PORT_TEXT.fullmatch(text):
        return None
    port = int(text)
    return port if port <= 65535 else None


def _loopback_host_port(netloc):
    """'127.0.0.1:3978' or 'localhost:3978' -> 3978; None for any other form (no user info, no other host)."""
    if not isinstance(netloc, str) or netloc.count(":") != 1:
        return None
    name, port = netloc.split(":")
    if name.lower() not in LOOPBACK_NAMES:
        return None
    return _port_of(port)


def loopback_origin(url):
    """'http://127.0.0.1:56150' (path allowed) -> 56150; None unless plain http to 127.0.0.1 or localhost
    with an explicit port, no user info, no query, no fragment."""
    if not isinstance(url, str) or not _URL_CHARS.fullmatch(url):
        return None
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    if parts.scheme != "http" or parts.query or parts.fragment:
        return None
    return _loopback_host_port(parts.netloc)


def check_request(host_header, origin_header, service_url, body_length, port, playground_port=None):
    """The reason to refuse one request to /api/messages, or None to let it through.

    Local mode: the SDK sends the reply to the activity's own serviceUrl, so the serviceUrl must be
    plain http on 127.0.0.1 / localhost, and on the Playground's port when it is given (then a listener
    on any other port cannot receive a reply). The Host header must name this program (127.0.0.1 or
    localhost and its port: no other name, so a page reached through another name cannot call it). An
    Origin, when there is one, must be a loopback origin (on the Playground's port when given); the
    Playground's server sends none. The body is at most MAX_BODY_BYTES.
    """
    if body_length is not None and (not isinstance(body_length, int) or body_length > MAX_BODY_BYTES):
        return "body over %d bytes" % MAX_BODY_BYTES
    if _loopback_host_port(host_header) != port:
        return "Host header %.80r is not 127.0.0.1:%d or localhost:%d" % (host_header, port, port)
    if origin_header is not None:
        origin_port = loopback_origin(origin_header)
        if origin_port is None or (playground_port is not None and origin_port != playground_port):
            return "Origin %.80r is not the Playground's" % origin_header
    reply_port = loopback_origin(service_url)
    if reply_port is None:
        return "serviceUrl %.80r is not plain http on 127.0.0.1 or localhost" % (service_url,)
    if playground_port is not None and reply_port != playground_port:
        return "serviceUrl %.80r is not on the Playground's port %d" % (service_url, playground_port)
    if reply_port == port or reply_port in OWNER_PORTS:
        return "serviceUrl %.80r points at this program or an owner's port" % (service_url,)
    return None


def _activity(body):
    try:
        activity = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return {}
    return activity if isinstance(activity, dict) else {}


def service_url_of(body):
    """The serviceUrl of a request body (bytes), or None when the body is not a JSON activity."""
    value = _activity(body).get("serviceUrl")
    return value if isinstance(value, str) else None


def _activity_type(body):
    value = _activity(body).get("type")
    return value if isinstance(value, str) else None


# ---------------------------------------------------------------- settings and start checks

def identity_settings(environ):
    """The names of environment variables that would give the program a real identity."""
    found = []
    for key, value in environ.items():
        k = key.upper()
        if not str(value).strip():
            continue
        if k in IDENTITY_NAMES or any(k.startswith(p) for p in IDENTITY_PREFIXES):
            found.append(key)
    return sorted(found)


def settings(environ):
    """(port, twin base, run, Playground port) from the environment; ValueError with a plain sentence if refused.

    The bind host is not a setting: always 127.0.0.1 (DOORS_HOST, if set, must be exactly that).
    Every port is compared as a number, so '08766' cannot pass for something else than 8766.
    """
    if "DOORS_HOST" in environ and environ["DOORS_HOST"] != HOST:
        raise ValueError("Local mode listens on %s only; DOORS_HOST=%r is refused (remove it)." % (
            HOST, environ["DOORS_HOST"]))
    raw = environ.get("DOORS_PORT", str(DEFAULT_PORT)).strip() or str(DEFAULT_PORT)
    port = _port_of(raw)
    if port is None:
        raise ValueError("DOORS_PORT must be a port number from 1 to 65535 written plainly, not %r." % raw)
    if port in OWNER_PORTS:
        raise ValueError("Port %d is the owner's; the door does not use it." % port)
    base = environ.get("DOORS_TWIN_BASE", DEFAULT_TWIN_BASE).strip() or DEFAULT_TWIN_BASE
    run = environ.get("DOORS_RUN", DEFAULT_RUN).strip() or DEFAULT_RUN
    TwinClient(base, run)          # refuses a base other than 127.0.0.1 / localhost, or a bad run name
    try:
        twin_port = urlsplit(base).port or 80
    except ValueError:
        raise ValueError("The twin base %s has no readable port." % base) from None
    if twin_port in OWNER_PORTS:
        raise ValueError("The twin base %s is one of the owner's servers; the door does not read it." % base)
    if twin_port == port:
        raise ValueError("The twin base %s is the door's own port." % base)
    pg = environ.get("DOORS_PLAYGROUND", DEFAULT_PLAYGROUND).strip() or DEFAULT_PLAYGROUND
    pg_port = loopback_origin(pg)
    if pg_port is None:
        raise ValueError("DOORS_PLAYGROUND must be http://127.0.0.1:<port> or http://localhost:<port>, not %r." % pg)
    if pg_port in OWNER_PORTS or pg_port in (port, twin_port):
        raise ValueError("DOORS_PLAYGROUND %s uses the port of the owner, the door or the twin." % pg)
    return port, base, run, pg_port


# ---------------------------------------------------------------- the SDK part (thin)

def build_app(base, run, port, playground_port):
    """The aiohttp application with the Agents SDK routes. Imports the SDK here only.

    Every request first passes guard() (check_request): a refused one gets 403 before the SDK sees it,
    so nothing is sent anywhere and the twin is not read."""
    import asyncio

    from aiohttp import web as aioweb
    from aiohttp.web import Application
    from microsoft_agents.activity import Activity, Attachment
    from microsoft_agents.hosting.aiohttp import CloudAdapter, start_agent_process
    from microsoft_agents.hosting.core import (AgentApplication, AgentAuthConfiguration, AnonymousTokenProvider,
                                               ConnectionManager, MemoryStorage, RouteRank, TurnContext,
                                               TurnState)
    import re

    # Anonymous local mode: the only connection hands out no real token (doors/docs/spike-cards.md).
    connections = ConnectionManager(
        provider_factory=lambda cfg: AnonymousTokenProvider(),
        connections_configurations={"SERVICE_CONNECTION": AgentAuthConfiguration(anonymous_allowed=True)})
    adapter = CloudAdapter(connection_manager=connections)
    agent = AgentApplication[TurnState](storage=MemoryStorage(), adapter=adapter,
                                        connection_manager=connections)
    greeted = set()                # conversation ids greeted with the help card, in memory only

    async def send(ctx, items):
        for item in items:
            if isinstance(item, str):
                await ctx.send_activity(item)
            else:
                await ctx.send_activity(Activity(type="message", attachments=[
                    Attachment(content_type="application/vnd.microsoft.card.adaptive", content=item)]))

    async def reply(ctx, intent, pasted_length=None):
        _log("intent:", intent.name)
        items = await asyncio.to_thread(answer, intent, TwinClient(base, run), pasted_length)
        await send(ctx, items)

    # A click on Action.Submit is a message with a value and no text; data {"door": <reading>}.
    @agent.adaptive_card.action_submit(re.compile(r"."), submit_filter="door", rank=RouteRank.FIRST)
    async def on_submit(ctx: TurnContext, state: TurnState, data):
        await reply(ctx, intents.from_card(data))

    # A click on Action.Execute (verb "door"), for clients that send the universal action.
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
        if conv in greeted:
            return
        greeted.add(conv)
        await send(ctx, answer(intents.Intent("help"), None))

    @agent.error
    async def on_error(ctx: TurnContext, err: Exception):
        traceback.print_exception(type(err), err, err.__traceback__, file=sys.stderr)
        try:
            await ctx.send_activity(FAILED)
        except Exception:
            traceback.print_exc(file=sys.stderr)

    async def messages(req):
        return await start_agent_process(req, agent, adapter)

    first = []                     # the headers of the first accepted request, shown once on the console

    @aioweb.middleware
    async def guard(req, handler):
        if req.method != "POST":       # the Playground probes with HEAD; only POST reaches the SDK
            return aioweb.Response(status=405, headers={"Allow": "POST"})
        body, size = b"", req.content_length
        if size is None or size <= MAX_BODY_BYTES:
            try:
                body = await req.read()        # capped by client_max_size; aiohttp keeps it for the SDK's read
                size = len(body)
            except aioweb.HTTPRequestEntityTooLarge:
                size = MAX_BODY_BYTES + 1
        host, origin, service_url = req.headers.get("Host"), req.headers.get("Origin"), service_url_of(body)
        reason = check_request(host, origin, service_url, size, port, playground_port)
        if reason is not None:
            _log("refused (403, nothing sent, twin not read): %s (%s %s, %s bytes, type %.40r)" % (
                reason, req.method, req.path[:60], size, _activity_type(body)))
            return aioweb.Response(status=403, text="Refused by the door's local mode.\n")
        if not first:
            first.append(1)
            _log("first accepted request: Host=%r Origin=%r serviceUrl=%r" % (host, origin, service_url))
        return await handler(req)

    web = Application(client_max_size=MAX_BODY_BYTES, middlewares=[guard])
    web.router.add_post("/api/messages", messages)
    web["agent_app"] = agent
    web["adapter"] = adapter
    return web


def main(environ=None):
    environ = os.environ if environ is None else environ
    real = sorted(name for name in REAL_MODE_SETTINGS if name in environ)
    if real:
        print("Refused: local mode does not start when a real-mode setting is present (%s). "
              "Remove it, or start real mode instead." % ", ".join(real), file=sys.stderr)
        return 2
    found = identity_settings(environ)
    if found:
        print("Refused: local mode runs with no identity, but these settings are set: %s. "
              "Remove them; real mode is a later wave." % ", ".join(found), file=sys.stderr)
        return 2
    try:
        port, base, run, playground_port = settings(environ)
    except ValueError as e:
        print("Refused: %s" % e, file=sys.stderr)
        return 2
    print("Local mode, no authentication: for the Microsoft 365 Agents Playground on this PC only "
          "(http://%s:%d/api/messages)." % (HOST, port), flush=True)
    print("Replies go only to the Playground on port %d of this PC (DOORS_PLAYGROUND)." % playground_port, flush=True)
    print("Twin %s, run %s." % (base, run), flush=True)
    print("This door only reads: no write to the twin, no model, nothing stored on disk.", flush=True)
    from aiohttp.web import run_app
    run_app(build_app(base, run, port, playground_port), host=HOST, port=port, print=None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
