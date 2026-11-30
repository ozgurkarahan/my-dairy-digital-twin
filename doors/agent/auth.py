"""What must be true before the door starts in real mode: the token check on every request.

In real mode Microsoft posts each Teams message and each mail notification to the door's public
address, a dev tunnel with anonymous access: anyone who learns the address can post to it. So:

- require_token_check(settings) refuses to start when anything would let a request without a valid
  token in: the SDK's anonymous switch on, the client id or tenant id missing, issuer validation off.
- expected_token(settings) says, for the owner, what the installed SDK will check on each token.
- BODY_LIMIT and service_url_allowed(url) are the size limit and the reply addresses allowed.
- self_test(public_url, post) sends the door, through the tunnel, one activity with no token at each
  start; the door must stop unless that activity is refused (401 or 403).
- require_wired(app) checks that the SDK's JWT middleware is really on the aiohttp application.

The settings are the environment as the SDK reads it (load_configuration_from_env), flat
("CONNECTIONS__SERVICE_CONNECTION__SETTINGS__CLIENTID") or already nested ({"CONNECTIONS": ...}).

Read in the installed SDK (doors/.venv, microsoft-agents-hosting-core and -aiohttp 1.9.0):
- microsoft_agents/hosting/core/authorization/agent_auth_configuration.py: the setting names
  ANONYMOUS_ALLOWED (default False), VALIDATE_ISSUER (default False), ISSUERS, CLIENTID, TENANTID,
  AUTHORITY / AUTHORITYENDPOINT. A misspelt key (e.g. VALIDATEISSUER, the name guessed in
  who-can-reach.md) is silently kept aside in provider_settings and has no effect: refused here.
- .../authorization/jwt/_authorize_request.py: no Authorization header -> 401, unless
  ANONYMOUS_ALLOWED, which gives an empty (anonymous) identity.
- .../authorization/jwt/jwt_token_validator.py and _entra_issuers.py: what a token must satisfy.
- microsoft_agents/hosting/aiohttp/jwt_authorization_middleware.py: the check runs only when this
  middleware is on the aiohttp app and app["agent_configuration"] is set. Without it, the adapter
  takes every request as anonymous (_http_adapter_base.py: "default to anonymous if not set").
- microsoft_agents/hosting/core/_http_adapter_base.py: the token's serviceurl claim is compared with
  the activity's serviceUrl (host only), and a mismatch is refused only when an OutboundHostValidator
  is enabled on the adapter; otherwise it is a warning. Hence service_url_allowed() in the door.

Not known before the real account exists (settled by the first real message, logged before refusal):
- the issuer Microsoft puts in the agentic token sent to the door (Entra v1 sts.windows.net/<tid>/,
  v2 login.microsoftonline.com/<tid>/v2.0, or api.botframework.com), so whether VALIDATE_ISSUER with
  the default issuer list accepts it; and from where its signing keys are read in practice;
- its audience: Learn says the blueprint app id (InboundActivityTokenValidator page); not seen yet;
- whether it carries a serviceurl claim, and the serviceUrl of a mail notification (Learn's sample
  shows a localhost one; the "agents" channel host is not on Learn): mail replies stay refused;
- whether a mail notification carries the sender's Entra object id (Learn's sample has none);
- appid / azp of the token, if a fixed Microsoft id could be allow-listed.
"""
import json
import re
from urllib.parse import urlsplit

BODY_LIMIT = 256 * 1024          # bytes; same as app.MAX_BODY_BYTES (the dev tunnel's own limit is 16 MB)

SERVICE = "SERVICE_CONNECTION"
_GUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
_FALSE = ("false", "0")
_TRUE = ("true", "1")

# Reply addresses (an activity's serviceUrl) allowed. Strict on purpose: only the Teams public
# service host, from the installed SDK (conversation_reference_builder.py and the "Teams service URLs"
# entry of _DEFAULT_MICROSOFT_HOSTS in core/security/outbound_host_validator.py) and Learn
# (TeamsServiceEndpoints.publicGlobal = https://smba.trafficmanager.net/teams/). The SDK's wider
# default list (botframework.com, teams.microsoft.com, graph.microsoft.com, sharepoint.com, svc.ms,
# blob.core.windows.net) covers attachments and other channels, not replies to a Teams chat, and is
# not used. The host of a mail notification's serviceUrl is not on Learn: add it only once seen.
SERVICE_HOSTS = ("smba.trafficmanager.net",)

# Settings that would let an unauthenticated request through, in other kits (Teams SDK for Python:
# dangerously_allow_unauthenticated_requests, skip_auth). Not read by the Agents SDK; refused anyway.
_UNSAFE_NAME_PARTS = ("ALLOW_UNAUTHENTICATED", "SKIP_AUTH", "SKIPAUTH", "DISABLE_AUTH", "NO_AUTH")
# Misspellings the SDK would silently ignore, with the name it reads.
_MISSPELT = {"VALIDATEISSUER": "VALIDATE_ISSUER", "ANONYMOUSALLOWED": "ANONYMOUS_ALLOWED",
             "CLIENT_ID": "CLIENTID", "TENANT_ID": "TENANTID"}


class TokenCheckOff(RuntimeError):
    """The door must not start: a request without a valid token could reach its code."""


def _is_guid(value):
    return isinstance(value, str) and _GUID.fullmatch(value.strip()) is not None


def connections(settings):
    """{connection name: {SETTING: value}} from flat or nested settings (keys upper case)."""
    out = {}
    nested = settings.get("CONNECTIONS") if isinstance(settings, dict) else None
    if isinstance(nested, dict):
        for name, conn in nested.items():
            values = conn.get("SETTINGS") if isinstance(conn, dict) else None
            if isinstance(values, dict):
                out.setdefault(str(name).upper(), {}).update({str(k).upper(): v for k, v in values.items()})
    for key, value in (settings or {}).items():
        parts = str(key).upper().split("__")
        if len(parts) == 4 and parts[0] == "CONNECTIONS" and parts[2] == "SETTINGS":
            out.setdefault(parts[1], {})[parts[3]] = value
    return out


def _flag(value):
    """'true' / 'false' / None (unset) / 'unclear', as the setting is written."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    text = str(value).strip().lower()
    return "true" if text in _TRUE else "false" if text in _FALSE else "unclear"


def _authority_tenant(authority):
    segments = [s for s in urlsplit(str(authority).rstrip("/")).path.split("/") if s]
    return segments[-1] if segments else None


def problems(settings):
    """Every reason the token check is not safely on, as plain sentences ([] when all is well)."""
    found = []
    conns = connections(settings)
    for key, value in (settings or {}).items():
        k = str(key).upper()
        if any(p in k for p in _UNSAFE_NAME_PARTS) and _flag(value) not in (None, "false"):
            found.append("%s is set to %.20r: nothing may switch off the token check." % (key, value))
    for name, values in sorted(conns.items()):
        anon = _flag(values.get("ANONYMOUS_ALLOWED"))
        if anon == "true":
            found.append("CONNECTIONS__%s__SETTINGS__ANONYMOUS_ALLOWED is on: a request with no token "
                         "would be let in. Remove it." % name)
        elif anon == "unclear":
            found.append("CONNECTIONS__%s__SETTINGS__ANONYMOUS_ALLOWED=%.20r is neither true nor false. "
                         "Remove it." % (name, values.get("ANONYMOUS_ALLOWED")))
        for wrong, right in _MISSPELT.items():
            if wrong in values:
                found.append("CONNECTIONS__%s__SETTINGS__%s is not read by the SDK (it reads %s). "
                             "Rename it." % (name, wrong, right))
    service = conns.get(SERVICE)
    if service is None:
        found.append("No CONNECTIONS__%s__SETTINGS__... is set: the token check has no audience." % SERVICE)
        return found
    client_id = service.get("CLIENTID")
    tenant_id = service.get("TENANTID")
    if not _is_guid(client_id):
        found.append("CONNECTIONS__%s__SETTINGS__CLIENTID (the blueprint app id, the token's audience) "
                     "is %s." % (SERVICE, "missing" if not client_id else "not a GUID"))
    if not _is_guid(tenant_id):
        found.append("CONNECTIONS__%s__SETTINGS__TENANTID (the tenant) is %s; 'common' or "
                     "'organizations' would accept any tenant." % (SERVICE, "missing" if not tenant_id else
                                                                   "not a GUID"))
    for key in ("AUTHORITY", "AUTHORITYENDPOINT"):
        authority = service.get(key)
        if authority:
            parts = urlsplit(str(authority))
            seg = _authority_tenant(authority)
            if (parts.scheme != "https" or (parts.hostname or "").lower() != "login.microsoftonline.com"
                    or not _is_guid(seg) or not _is_guid(tenant_id) or seg.lower() != tenant_id.strip().lower()):
                found.append("CONNECTIONS__%s__SETTINGS__%s=%.80r: the SDK takes its tenant over TENANTID; "
                             "it must be https://login.microsoftonline.com/<TENANTID> or unset." % (
                                 SERVICE, key, authority))
    if _flag(service.get("VALIDATE_ISSUER")) != "true":
        found.append("CONNECTIONS__%s__SETTINGS__VALIDATE_ISSUER is not true: the SDK checks the token's "
                     "issuer against a list only when it is (default False)." % SERVICE)
    issuers = service.get("ISSUERS")
    if issuers:
        tenant = (tenant_id or "").strip().lower()
        allowed = {"https://api.botframework.com", "https://sts.windows.net/%s/" % tenant,
                   "https://login.microsoftonline.com/%s/v2.0" % tenant}
        listed = issuers.replace(",", " ").split() if isinstance(issuers, str) else [str(i) for i in issuers]
        for issuer in listed:
            if issuer.strip().lower() not in allowed:
                found.append("ISSUERS holds %.80r, not the Bot Framework issuer nor an Entra issuer of the "
                             "tenant (strict until the real token's issuer is seen)." % issuer)
    return found


def require_token_check(settings):
    """None when the token check is safely on; TokenCheckOff with every reason otherwise."""
    found = problems(settings)
    if found:
        raise TokenCheckOff("The door does not start in real mode:\n- " + "\n- ".join(found))


def expected_token(settings):
    """What the installed SDK checks on each token, for these settings (to show the owner).

    Builds the SDK's own AgentAuthConfiguration from the settings (imported here only), so the
    values are those the SDK will use, after its own reading of the strings."""
    from microsoft_agents.hosting.core.authorization import AgentAuthConfiguration
    from microsoft_agents.hosting.core.authorization._entra_issuers import (
        well_known_first_party_issuers)
    from microsoft_agents.hosting.core.authorization.authentication_constants import (
        AuthenticationConstants as C)

    cfg = AgentAuthConfiguration(**connections(settings).get(SERVICE, {}))
    tenant = cfg.TENANT_ID or "common"
    issuers = (sorted(set(cfg.ISSUERS + well_known_first_party_issuers(cfg.AUTHORITY)))
               if cfg.VALIDATE_ISSUER else "not checked (VALIDATE_ISSUER is off)")
    return {
        "header": "Authorization: Bearer <JWT>. No header: 401" + (
            "; NOW ANONYMOUS_ALLOWED IS ON: no header is let in" if cfg.ANONYMOUS_ALLOWED else "."),
        "anonymous_allowed": cfg.ANONYMOUS_ALLOWED,
        "signature": "RS256 only, key chosen by the token's kid",
        "signing_keys": {
            "issuer %s" % C.AGENTS_SDK_TOKEN_ISSUER: C.PUBLIC_ABS_JWKS_URL,
            "any other issuer": "https://login.microsoftonline.com/%s/discovery/v2.0/keys" % tenant,
        },
        "expiry": "exp (and nbf, iat when present) checked by PyJWT, 300 seconds of leeway",
        "audience": "aud must be one string equal to %s (case ignored); a list is refused" % cfg.CLIENT_ID,
        "issuer_allow_list": issuers,
        "tenant_binding": "when iss is an Entra issuer with a tenant GUID and tid is present, tid must be "
                          "that tenant; skipped otherwise (Bot Framework issuer, or no tid)",
        "service_url": "token serviceurl claim vs activity serviceUrl, host only, refused only when an "
                       "OutboundHostValidator is enabled on the adapter; the door also requires %s" % (
                           ", ".join(SERVICE_HOSTS)),
        "not_checked_by_the_sdk": "azp / appid of the caller, recipient, channelId: left to the door",
        "read_in": "microsoft_agents/hosting/core/authorization/jwt/jwt_token_validator.py, "
                   "_authorize_request.py, agent_auth_configuration.py, _entra_issuers.py (1.9.0)",
    }


_URL_CHARS = re.compile(r"[A-Za-z0-9:/._~%-]+")


def service_url_allowed(url):
    """True only for https://<one of SERVICE_HOSTS>[:443]/<path>: no user, no query, no fragment."""
    if not isinstance(url, str) or not _URL_CHARS.fullmatch(url):
        return False
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return False
    if parts.scheme != "https" or parts.query or parts.fragment or "@" in parts.netloc:
        return False
    if port not in (None, 443):
        return False
    return (parts.hostname or "").lower() in SERVICE_HOSTS


def require_wired(app):
    """TokenCheckOff unless the aiohttp app runs the SDK's JWT middleware with a non-anonymous config."""
    from microsoft_agents.hosting.aiohttp import jwt_authorization_middleware
    from microsoft_agents.hosting.core.authorization import AgentAuthConfiguration

    if jwt_authorization_middleware not in list(getattr(app, "middlewares", [])):
        raise TokenCheckOff("The SDK's jwt_authorization_middleware is not on the application: "
                            "every request would be taken as anonymous.")
    cfg = app.get("agent_configuration") if hasattr(app, "get") else None
    if not isinstance(cfg, AgentAuthConfiguration):
        raise TokenCheckOff('app["agent_configuration"] is not set: the middleware would answer 500.')
    if cfg.ANONYMOUS_ALLOWED or not cfg.VALIDATE_ISSUER or not cfg.CLIENT_ID:
        raise TokenCheckOff('app["agent_configuration"] allows anonymous requests, has no client id '
                            "or does not validate the issuer.")


# ---------------------------------------------------------------- the validated token's claims (review H1, M1)
# Read from request["claims_identity"].claims, which the SDK's middleware sets only after the signature,
# audience, expiry, issuer and tenant checks passed. Never the token itself.

BOT_FRAMEWORK_ISSUER = "https://api.botframework.com"
CLAIMS_SHOWN = ("iss", "aud", "azp", "appid", "tid", "ver", "serviceurl")
EXPIRY_LEEWAY = 60          # seconds; the SDK itself allows 300


def tenant_issuers(tenant_id, allow_bot_framework=False):
    """The Entra issuers of one tenant, both forms (v1 and v2); the Bot Framework issuer only if asked."""
    if not _is_guid(tenant_id):
        raise ValueError("the tenant id is not a GUID")
    t = tenant_id.strip().lower()
    out = ["https://sts.windows.net/%s/" % t, "https://login.microsoftonline.com/%s/v2.0" % t]
    if allow_bot_framework:
        out.append(BOT_FRAMEWORK_ISSUER)
    return out


def issuer_allowed(claims, issuers):
    """The SDK always adds three Microsoft first-party tenants' issuers to its list (_entra_issuers.py,
    well_known_first_party_issuers); this check keeps only ours."""
    iss = claims.get("iss") if isinstance(claims, dict) else None
    return isinstance(iss, str) and iss.strip().lower() in {i.lower() for i in issuers}


def caller_of(claims):
    """The application that obtained the token: azp (v2 tokens) or appid (v1), lower case; None if absent."""
    if not isinstance(claims, dict):
        return None
    for name in ("azp", "appid"):
        value = claims.get(name)
        if isinstance(value, str) and value.strip():
            return value.strip().lower()
    return None


def fresh(claims, now, leeway=EXPIRY_LEEWAY):
    """exp present and not passed by more than leeway seconds (the SDK's own leeway is 300 s)."""
    exp = claims.get("exp") if isinstance(claims, dict) else None
    return isinstance(exp, (int, float)) and not isinstance(exp, bool) and exp + leeway >= now


def _shown(value):
    text = value if isinstance(value, str) else json.dumps(value)
    text = "".join(ch for ch in text if ch.isprintable() and not ch.isspace())
    return text[:100]


def claims_line(claims):
    """The non-secret claims for a log line: iss, aud, azp, appid, tid, ver, serviceurl. Never the token."""
    claims = claims if isinstance(claims, dict) else {}
    return " ".join("%s=%s" % (k, _shown(claims[k])) for k in CLAIMS_SHOWN if k in claims) or "no claims"


SELF_TEST_ACTIVITY = {
    # Well formed and with an allowed serviceUrl, so that only the missing token can be the reason
    # of a refusal; no object id, so that the owner check would drop it too if it ever got that far.
    "type": "message", "id": "doors-self-test", "channelId": "msteams", "text": "door self-test",
    "serviceUrl": "https://smba.trafficmanager.net/teams/",
    "from": {"id": "doors-self-test", "name": "door self-test"},
    "recipient": {"id": "doors-self-test"},
    "conversation": {"id": "doors-self-test", "conversationType": "personal"},
}


def self_test(public_url, post):
    """None when the door refused one activity with no token sent to its public address; else why to stop.

    post(url, body: bytes, headers: dict) -> HTTP status (int); it may raise when the address cannot
    be reached. Only 401 and 403 count as refused."""
    if not isinstance(public_url, str) or urlsplit(public_url).scheme != "https":
        return "the public address %.80r is not https" % (public_url,)
    base = public_url.rstrip("/")
    url = base if base.endswith("/api/messages") else base + "/api/messages"
    body = json.dumps(SELF_TEST_ACTIVITY).encode("utf-8")
    try:
        status = post(url, body, {"Content-Type": "application/json"})
    except Exception as e:        # the tunnel is down or the door is not listening
        return "the self-test could not reach %s (%s)" % (url, type(e).__name__)
    if isinstance(status, bool) or not isinstance(status, int):
        return "the self-test got no HTTP status from %s (%.40r)" % (url, status)
    if status in (401, 403):
        return None
    return "an activity with no token got HTTP %d from %s instead of 401 or 403" % (status, url)
