"""What every card of the door shares: the four marks of the twin's page, and the size limit.

Cards are plain dicts in the Adaptive Card format, version 1.5. No Teams or
Microsoft package is imported under doors/core/: a card is data, built from the
twin's answers and nothing else.
"""
import json

SCHEMA = "http://adaptivecards.io/schemas/adaptive-card.json"
VERSION = "1.5"

# The same four marks as the page's legend. Every line of a card that states
# something starts with one of them, so the reader always knows who speaks.
MARK_RULE = "="        # calculated by rule
MARK_PROPOSED = "?"    # proposed by rule
MARK_AGENT = "~"       # proposed by an agent
MARK_PERSON = "!"      # decided by a person
LEGEND = "= calculated by rule   ? proposed by rule   ~ proposed by an agent   ! decided by a person"

# Teams refuses a message of about 28 KB. Cards stay under this, counted as UTF-8 JSON.
MAX_CARD_BYTES = 25_000

SYNTHETIC = "Synthetic data: a fictional dairy."


def card(body, actions=None):
    """One Adaptive Card from a list of body elements."""
    out = {"type": "AdaptiveCard", "$schema": SCHEMA, "version": VERSION, "body": list(body)}
    if actions:
        out["actions"] = list(actions)
    return out


def text(words, **more):
    """One wrapped TextBlock. `words` is shown as plain text: no Markdown from the twin's data."""
    block = {"type": "TextBlock", "text": plain(words), "wrap": True}
    block.update(more)
    return block


def line(mark, words, **more):
    """One statement, starting with its mark."""
    if mark not in (MARK_RULE, MARK_PROPOSED, MARK_AGENT, MARK_PERSON):
        raise ValueError("unknown mark")
    block = {"type": "TextBlock", "text": mark + " " + plain(words), "wrap": True}
    block.update(more)
    return block


def plain(words):
    """Text from the twin or from a mail, made harmless for a TextBlock: Teams reads
    Markdown there, so the characters that make a link, an image or emphasis are escaped."""
    out = []
    # Teams turns a bare address into a link by itself: a zero-width space after "://" and after
    # "www." stops that. The text reads the same; it is for display only, never what is kept.
    words = str(words).replace("://", ":/​/").replace("www.", "www​.").replace("WWW.", "WWW​.")
    for ch in words:
        if ch in "\\`*_[]<>":
            out.append("\\" + ch)
        else:
            out.append(ch)
    return "".join(out)


def card_bytes(c):
    return len(json.dumps(c, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
