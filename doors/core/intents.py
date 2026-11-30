"""Typed words or the data of a card button -> one Intent from a small closed list.

Commands are code, not a model. The whole message is compared with the list after trimming,
lower-casing and collapsing spaces; a command word inside another sentence is not searched for.
Standard library only, pure functions, never raises.

Wave 4: "approve" (asks) and "approve_confirm" (writes) come only from a card click that carries the
proposal's id ({"door": "approve", "proposal": "<id>"}); no typed words ever give them.
"""
import re
from dataclasses import dataclass

NAMES = ("status", "waiting", "scope", "mail", "pasted_mail", "help", "approve", "approve_confirm")
CARD_ONLY = ("approve", "approve_confirm")     # need the proposal's id from a card; never typed
WRITES = ("approve_confirm",)                  # the only intent that writes (real mode, wave 4)

MAX_MAIL_CHARS = 20_000

_WORDS = {
    "status": "status",
    "what waits for me": "waiting",
    "what waits": "waiting",
    "waiting": "waiting",
    "scope": "scope",
    "mail": "mail",
    "inbox": "mail",
    "help": "help",
}

# Optional polite words around one command of the list, and one optional final "?", "." or "!".
_COMMAND = re.compile(
    r"(?:please )?(?:show me |show )?(?:the )?"
    r"(" + "|".join(re.escape(w) for w in sorted(_WORDS, key=len, reverse=True)) + r")"
    r"(?: please)?[?.!]?"
)

# Only the first characters are needed to recognise a command; longer text is never a command.
_MAX_COMMAND_CHARS = 200


@dataclass(frozen=True)
class Intent:
    name: str
    arg: str = ""


_HELP = Intent("help")
_PROPOSAL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,199}")


def _command(text):
    if len(text) > _MAX_COMMAND_CHARS:
        return None
    m = _COMMAND.fullmatch(" ".join(text.split()).lower())
    return _WORDS[m.group(1)] if m else None


def _looks_like_mail(text):
    if text.lstrip()[:8].lower() == "subject:":
        return True
    count = 0
    for line in text.splitlines():
        if line.strip():
            count += 1
            if count >= 3:
                return True
    return False


def parse(text) -> Intent:
    """Typed words -> one Intent whose name is in NAMES. Anything not text, or empty, gives help."""
    try:
        if not isinstance(text, str) or not text.strip():
            return _HELP
        name = _command(text)
        if name is not None:
            return Intent(name)
        if _looks_like_mail(text):
            return Intent("pasted_mail", str(text.strip()[:MAX_MAIL_CHARS]))
        return _HELP
    except Exception:  # never raises, whatever it is given
        return _HELP


def from_card(data) -> Intent:
    """The data of a card button -> one Intent; only {"door": <a reading name>} counts, extra keys ignored.
    "approve" and "approve_confirm" need {"proposal": <id>} too; without a well-formed id they give help."""
    try:
        if not isinstance(data, dict):
            return _HELP
        door = data.get("door")
        if isinstance(door, str) and door in CARD_ONLY:
            pid = data.get("proposal")
            if isinstance(pid, str) and _PROPOSAL.fullmatch(pid):
                return Intent(door, pid)
            return _HELP
        if isinstance(door, str) and door in NAMES and door != "pasted_mail":
            return Intent(door)
        return _HELP
    except Exception:
        return _HELP
