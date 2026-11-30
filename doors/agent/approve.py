"""Wave 4: the door's one write, an approval made in Teams (GitHub issue #2). No SDK here.

Real mode only (doors/agent/real.py calls it; local mode answers app.APPROVE_OFF). Two steps, both card clicks
that carry the proposal's id; typed words never reach here (intents.parse never gives these names):
  ask(intent, client)      "approve": reads the twin, answers the confirmation card. Writes nothing.
  confirm(intent, client, ...)   "approve_confirm" ("Yes, approve"): the owner only, with TWIN_DOOR_TOKEN set;
      POST /api/actions start-investigation through the door "teams", request_id "teams-" + a hash of the click's
      activity id (a replayed click carries the same id, so the twin counts it once), then reads the decision
      back from the decisions read and shows what the twin recorded.
The only action is start-investigation: approve_action needs the planned action's signature and the exact
draft ids shown, which no read of the door has today.
"""
import hashlib
import os
import sys
import traceback

from doors.agent.app import APPROVE_OFF, FAILED, story_time
from doors.core import cards_status
from doors.core.twin_client import TOKEN_ENV, TOKEN_MIN, TwinError

ACTION = "start-investigation"
NOT_OWNER = "Only the owner can approve from this chat. Nothing was written."
NO_PROPOSAL = ("This proposal is not open in the twin now; nothing was written. "
               "Ask \"what waits for me\" for the current list.")


def _log(*words):
    print("[door real]", *words, file=sys.stderr, flush=True)


def token_set(environ=None):
    """True when TWIN_DOOR_TOKEN holds a token the twin would take (at least 32 characters). Never logs it."""
    environ = os.environ if environ is None else environ
    return len(str(environ.get(TOKEN_ENV, "") or "")) >= TOKEN_MIN


def request_id_of(activity_id):
    """'teams-' + 32 hex of SHA-256 of the click's activity id: the same click gives the same id."""
    return "teams-" + hashlib.sha256(str(activity_id).encode("utf-8")).hexdigest()[:32]


def case_of(proposal_id):
    """The case of a start proposal ('<case>/start-investigation/<case>/<at>/<n>'), or None."""
    marker = "/%s/" % ACTION
    if not isinstance(proposal_id, str) or marker not in proposal_id:
        return None
    case = proposal_id.split(marker, 1)[0]
    return case or None


def label(text):
    """A name for signed_in_as: one line, no control character, at most 240 characters, or ''."""
    if not isinstance(text, str):
        return ""
    return " ".join("".join(ch for ch in text if ch.isprintable()).split())[:240]


def ask(intent, client):
    """'approve': the confirmation card for one open proposal. Reads only."""
    try:
        if not token_set():
            return [APPROVE_OFF]
        if case_of(intent.arg) is None:
            return [NO_PROPOSAL]
        snapshot = client.gather()
        proposal = next((p for p in (snapshot.get("proposals") or [])
                         if isinstance(p, dict) and p.get("proposal_id") == intent.arg), None)
        if proposal is None or proposal.get("action") != ACTION:
            return [NO_PROPOSAL]
        return [cards_status.approve_ask_card(snapshot, proposal)]
    except TwinError as e:
        _log("twin error:", str(e))
        return ["The twin did not answer: %s." % (" ".join(str(e.message or "").split()).rstrip(".") or "no reason")]
    except Exception:
        traceback.print_exc(file=sys.stderr)
        return [FAILED]


def confirm(intent, client, activity_id, sender_object_id, sender_name, allowed):
    """'approve_confirm': write one decision, then read it back. Returns the items to send."""
    try:
        if not token_set():
            return [APPROVE_OFF]
        if not isinstance(sender_object_id, str) or sender_object_id.lower() != allowed.object_id.lower():
            _log("approve refused: the sender is not the owner")
            return [NOT_OWNER]
        case = case_of(intent.arg)
        if case is None:
            return [NO_PROPOSAL]
        if not activity_id:
            return ["The click has no activity id; nothing was written."]
        who = label(sender_name) or sender_object_id.lower()
        rid = request_id_of(activity_id)
        cursor = client.cursor()
        data = client.act(ACTION, case, rid, who, allowed.role, who, cursor, proposal_id=intent.arg)
        _log("write: %s %s, request %s%s" % (ACTION, case, rid, " (already recorded)" if data.get("duplicate") else ""))
        rows = client.read("decisions", as_of=cursor)
        row = next((r for r in (rows or []) if isinstance(r, dict) and r.get("request_id") == rid), None)
        if row is None:
            return ["The twin answered, but its decisions read at %s does not show request %s." % (
                story_time(cursor), rid)]
        out = []
        if data.get("duplicate"):
            out.append("This click was already recorded; nothing new was written.")
        out.append(cards_status.approve_done_card(row, client.run, cursor))
        return out
    except TwinError as e:
        _log("write refused by the twin:", str(e))
        said = " ".join(str(e.message or "").split()).rstrip(".")
        return ["The twin did not record it: %s." % (said or "no reason given")]
    except Exception:
        traceback.print_exc(file=sys.stderr)
        return [FAILED]
