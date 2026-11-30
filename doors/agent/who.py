"""Who may use the door: one person, told by his Entra object id and tenant id.

The door answers only the owner's Entra account in the tenant. The two ids come from the
environment (DOORS_OWNER_TENANT, DOORS_OWNER_OBJECT_ID; both must be GUIDs, there is no default
in the code), with the role written next to his decisions (DOORS_OWNER_ROLE, default
"QA manager"). An incoming activity is read as a plain dict (the JSON Microsoft posts):

- sender_of(activity) picks the sender's object id (from.aadObjectId) and tenant id
  (channelData.tenant.id and conversation.tenantId, which must agree when both are there), and
  says what kind of activity it is: a Teams message, a card click, a mail notification.
- decide(activity, allowed) says ok only when both ids are present and equal to the owner's
  (GUIDs compared without regard to case). A refused activity is counted by reason, in memory;
  counts() gives the figures. Nothing else is kept.

A display name or a mail address is never used to decide: Learn calls the name "user-controlled
text", and an address is what an outside sender can forge. They may appear, shortened, in a log
line (Sender.shown), and nowhere else.

A mail notification with no object id is refused with its own reason ("mail without an Entra object
id"): option A of the creation sheet (doors/docs/creation-sheet.md, section 7). Learn's sample mail
payload has no object id, so every mail may be dropped until the first real one shows otherwise.

This module must be called only after the token check has passed (doors/agent/auth.py): Learn says
the identity fields "aren't a replacement for request authentication".

Standard library only; no SDK import.
"""
import collections
import re
import threading
from typing import NamedTuple

DEFAULT_ROLE = "QA manager"
ENV_TENANT = "DOORS_OWNER_TENANT"
ENV_OBJECT_ID = "DOORS_OWNER_OBJECT_ID"
ENV_ROLE = "DOORS_OWNER_ROLE"

_GUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")

# The kinds of activity, as sender_of() names them.
TEAMS_MESSAGE = "teams message"
CARD_CLICK = "card click"
MAIL = "mail notification"
OTHER = "other"

# The reasons of a refusal (the keys of counts()).
NOT_A_DICT = "not an activity"
MAIL_NO_OBJECT_ID = "mail without an Entra object id"
NO_OBJECT_ID = "no Entra object id"
BAD_OBJECT_ID = "object id is not a GUID"
NO_TENANT = "no tenant id"
BAD_TENANT = "tenant id is not a GUID"
TENANTS_DISAGREE = "the two tenant fields disagree"
OTHER_TENANT = "another tenant"
OTHER_PERSON = "another person of the tenant"


def is_guid(value):
    """True for a GUID written plainly (36 characters, any case, no braces)."""
    return isinstance(value, str) and _GUID.fullmatch(value) is not None


def _norm(value):
    """A GUID in lower case, or None for anything that is not a GUID."""
    return value.lower() if is_guid(value) else None


class Allowed(NamedTuple):
    """The one person the door answers: his tenant id, his object id (both lower case), his role."""
    tenant_id: str
    object_id: str
    role: str

    @classmethod
    def from_env(cls, environ):
        """Allowed from DOORS_OWNER_TENANT, DOORS_OWNER_OBJECT_ID, DOORS_OWNER_ROLE.

        ValueError with a plain sentence when an id is missing or is not a GUID (no default id)."""
        ids = []
        for name in (ENV_TENANT, ENV_OBJECT_ID):
            raw = str(environ.get(name, "") or "").strip()
            if not raw:
                raise ValueError("%s is not set: the door answers one Entra account, given by its ids." % name)
            if not is_guid(raw):
                raise ValueError("%s must be a GUID (8-4-4-4-12 hexadecimal digits), not %.60r." % (name, raw))
            ids.append(raw.lower())
        role = " ".join(str(environ.get(ENV_ROLE, "") or "").split()) or DEFAULT_ROLE
        if len(role) > 60:
            raise ValueError("%s is longer than 60 characters." % ENV_ROLE)
        return cls(ids[0], ids[1], role)


def role_of(object_id, allowed):
    """The role written with a decision for this object id: the owner's role, or None for anyone else."""
    return allowed.role if _norm(object_id) is not None and _norm(object_id) == allowed.object_id else None


class Sender(NamedTuple):
    """Who sent an activity, as read from it. tenant_id and object_id are the raw values (or None)."""
    tenant_id: object
    object_id: object
    kind: str
    tenants_disagree: bool = False
    shown: str = ""            # for a log line only: shortened name and address; never used to decide


class Verdict(NamedTuple):
    ok: bool
    reason: str


def _dict(value):
    return value if isinstance(value, dict) else {}


def _text(value):
    return value.strip() if isinstance(value, str) and value.strip() else None


def _short(value, width=24):
    text = " ".join(value.split()) if isinstance(value, str) else ""
    text = "".join(ch for ch in text if ch.isprintable())
    return text if len(text) <= width else text[:width - 3] + "..."


def kind_of(activity):
    """TEAMS_MESSAGE, CARD_CLICK, MAIL or OTHER for an activity given as a dict."""
    a = _dict(activity)
    entities = a.get("entities") if isinstance(a.get("entities"), list) else []
    types = {_dict(e).get("type") for e in entities}
    products = {_dict(e).get("id") for e in entities if _dict(e).get("type") == "productInfo"}
    if a.get("name") == "emailNotification" or "emailNotification" in types or "email" in products:
        return MAIL
    if a.get("type") == "invoke":
        return CARD_CLICK               # Action.Execute (adaptiveCard/action) and other invokes
    if a.get("type") == "message":
        if isinstance(a.get("value"), dict) and not _text(a.get("text")):
            return CARD_CLICK           # Action.Submit: a message with a value and no text
        return TEAMS_MESSAGE
    return OTHER


def sender_of(activity):
    """The Sender of an activity given as a plain dict (the JSON as posted)."""
    a = _dict(activity)
    frm = _dict(a.get("from"))
    tenants = [t for t in (_dict(_dict(a.get("channelData")).get("tenant")).get("id"),
                           _dict(a.get("conversation")).get("tenantId")) if t not in (None, "")]
    tenant = tenants[0] if tenants else None
    disagree = len(tenants) == 2 and (_norm(tenants[0]) is None or _norm(tenants[0]) != _norm(tenants[1]))
    object_id = frm.get("aadObjectId")
    if object_id in (None, ""):
        object_id = None
    shown = " / ".join(s for s in (_short(frm.get("name")), _short(frm.get("id"), 32)) if s)
    return Sender(tenant, object_id, kind_of(a), disagree, shown)


_lock = threading.Lock()
_drops = collections.Counter()


def _drop(reason):
    with _lock:
        _drops[reason] += 1
    return Verdict(False, reason)


def counts():
    """The refusals since the start (or the last reset), by reason: {reason: number}."""
    with _lock:
        return dict(_drops)


def reset_counts():
    with _lock:
        _drops.clear()


def decide(activity, allowed):
    """Verdict(ok, reason) for one activity. ok only for the owner: both ids present, GUIDs, equal.

    Order: the object id first (so a mail without one gets its own reason), then the tenant, then the
    person. Every refusal is counted. The name and the address are never read here."""
    if not isinstance(activity, dict):
        return _drop(NOT_A_DICT)
    s = sender_of(activity)
    if s.object_id is None:
        return _drop(MAIL_NO_OBJECT_ID if s.kind == MAIL else NO_OBJECT_ID)
    if not is_guid(s.object_id):
        return _drop(BAD_OBJECT_ID)
    if s.tenant_id is None:
        return _drop(NO_TENANT)
    if s.tenants_disagree:
        return _drop(TENANTS_DISAGREE)
    if not is_guid(s.tenant_id):
        return _drop(BAD_TENANT)
    if s.tenant_id.lower() != allowed.tenant_id.lower():
        return _drop(OTHER_TENANT)
    if s.object_id.lower() != allowed.object_id.lower():
        return _drop(OTHER_PERSON)
    return Verdict(True, "the owner")


# ---------------------------------------------------------------- rules on the body (wave 3 review)
# Each says Verdict(ok, reason). They are not part of decide(), so the owner check keeps its own reasons.

def delivery_ok(activity):
    """Only the normal delivery: deliveryMode absent or "normal". "expectReplies" would make the SDK put
    the answer in the HTTP response to the caller instead of sending it to Teams (review H2)."""
    mode = _dict(activity).get("deliveryMode")
    if mode in (None, "", "normal"):
        return Verdict(True, "normal delivery")
    return Verdict(False, "deliveryMode %.20r refused" % (mode,))


def one_to_one(activity):
    """Only a one-to-one chat: conversation.conversationType "personal" and not isGroup (review M2)."""
    conv = _dict(_dict(activity).get("conversation"))
    if conv.get("isGroup") is True:
        return Verdict(False, "a group conversation")
    kind = conv.get("conversationType")
    if kind == "personal":
        return Verdict(True, "one-to-one chat")
    # Seen on 19 Nov 2026: Teams sends the first activity of a chat with an agent user as "personal",
    # and a later message with no conversationType at all. A chat between two accounts has an id of
    # the form 19:<id>_<id>@unq.gbl.spaces (a group chat ends in @thread.v2).
    cid = conv.get("id")
    if kind is None and isinstance(cid, str) and _TWO_PARTY_CHAT.fullmatch(cid):
        return Verdict(True, "one-to-one chat (by its id)")
    shape = cid.rsplit("@", 1)[-1][:30] if isinstance(cid, str) and "@" in cid else type(cid).__name__
    return Verdict(False, "conversation type %.20r (id ending %r, fields %s), not a one-to-one chat" % (
        kind, shape, ",".join(sorted(str(k)[:20] for k in conv)[:8])))


_TWO_PARTY_CHAT = re.compile(r"19:[0-9a-fA-F-]{36}_[0-9a-fA-F-]{36}@unq\.gbl\.spaces")


RECIPIENT_ID_FIELDS = ("agenticAppId", "agenticUserId", "aadObjectId")


def recipient_ids(activity):
    """{field: value} of the recipient's ids that name an agent (id with a "28:" prefix stripped)."""
    rec = _dict(_dict(activity).get("recipient"))
    out = {f: rec.get(f) for f in RECIPIENT_ID_FIELDS if rec.get(f) not in (None, "")}
    rid = rec.get("id")
    if isinstance(rid, str) and rid:
        out["id"] = rid.split(":", 1)[1] if rid.startswith("28:") else rid
    if rec.get("tenantId") not in (None, ""):
        out["tenantId"] = rec.get("tenantId")
    if rec.get("role") not in (None, ""):
        out["role"] = rec.get("role")
    return out


def recipient_ok(activity, agent_ids, tenant_id):
    """The recipient must be this agent (review M3): every agentic or object id present must be one of
    agent_ids, at least one recipient id must be, and recipient.tenantId (when present) the tenant.
    agent_ids empty: not checked (ok), the caller logs the recipient instead."""
    ids = {str(i).lower() for i in (agent_ids or ())}
    if not ids:
        return Verdict(True, "recipient not checked")
    found = recipient_ids(activity)
    for field in RECIPIENT_ID_FIELDS:
        value = found.get(field)
        if value is not None and (not isinstance(value, str) or value.lower() not in ids):
            return Verdict(False, "recipient %s is not this agent" % field)
    named = [v for k, v in found.items() if k in RECIPIENT_ID_FIELDS + ("id",)]
    if not any(isinstance(v, str) and v.lower() in ids for v in named):
        return Verdict(False, "the recipient names no id of this agent")
    rt = found.get("tenantId")
    if rt is not None and (not isinstance(rt, str) or rt.lower() != str(tenant_id or "").lower()):
        return Verdict(False, "recipient tenant is not the agent's tenant")
    return Verdict(True, "this agent")


def recipient_line(activity):
    """The recipient's ids for a log line (ids only, never the name)."""
    found = recipient_ids(activity)
    return " ".join("%s=%s" % (k, _short(str(v), 48)) for k, v in sorted(found.items())) or "none"


def log_line(activity, verdict):
    """One short line for the console: kind, verdict, shortened name and address. No message text."""
    s = sender_of(activity)
    return "%s %s (%s)%s" % (s.kind, "accepted" if verdict.ok else "dropped", verdict.reason,
                             " from %s" % s.shown if s.shown else "")
