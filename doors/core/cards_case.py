"""Cards about one case or one e-mail: the laboratory e-mail with its proposed match,
a mail pasted in the chat, the scope a person will sign, and one planned action.

Pure functions over the twin's answers (see doors/docs/contract.md, "The snapshot"):
standard library only, no network, no clock, no randomness. Every statement is a
cardbase.line() with its mark; every text from a mail or an agent goes through
cardbase.plain() (inside text()/line()), so it can put no link, image or button on a
card. No button writes: the only actions are Action.Submit asking for another reading.
"""
import json

from . import cardbase as cb
from .cardbase import MARK_AGENT, MARK_PERSON, MARK_PROPOSED, MARK_RULE

DOOR_INTENTS = ("status", "waiting", "scope", "mail", "help")
MAIL_DISPLAY_CHARS = 2_000
MAIL_DISPLAY_LINES = 60
AGENT_TEXT_CHARS = 1_000
PASTED_MAX_CHARS = 16_000
GROUPS = ("affected", "uncertain", "suspect")
# Said once where customers are shown (scope card and status card): what the customers rest on.
CUSTOMERS_SOURCE = ("Customers and packs are calculated from the despatch records. "
                    "The twin sends nothing to anyone.")
# A quoted line (a mail's text, a quote of several lines) starts with this, never with a mark,
# so a line of a mail that starts with "!" cannot pass for a person's decision.
QUOTE_PREFIX = "│"
# The mark of an inbox state sentence is who speaks: an agent proposed (or found nothing), a person
# decided, or nothing has been proposed yet (read from the records).
_STATE_MARKS = {"proposed": MARK_AGENT, "no_match": MARK_AGENT,
                "confirmed": MARK_PERSON, "corrected": MARK_PERSON, "waiting": MARK_RULE}


def state_mark(state):
    """The mark of the sentence that gives a laboratory e-mail's state in the inbox."""
    return _STATE_MARKS.get(state, MARK_RULE)
# Room kept on every card for the "(n of m)" in the title and the closing parts.
_MARGIN = 400

_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_VERDICTS = {"detected": "detected (positive)", "not_detected": "not detected",
             "presumptive": "presumptive positive"}
_STEPS = {"hold": "hold (stock kept on hold, nothing asked of customers)",
          "withdrawal": "withdrawal (customers asked to block and return)",
          "recall": "recall (consumers told too)"}


# ---------------------------------------------------------------- small helpers

def _d(value):
    return value if isinstance(value, dict) else {}


def _l(value):
    return value if isinstance(value, list) else []


def _s(value, missing="not recorded"):
    if value is None or value == "":
        return missing
    return str(value)


def _when(value):
    """Story time as the page shows it: '2026-11-03T15:00' -> '3 Nov 15:00'."""
    if not isinstance(value, str):
        return "time not recorded" if value is None else str(value)
    try:
        month = int(value[5:7])
        day = int(value[8:10])
        if value[4] != "-" or value[7] != "-" or value[10] != "T" or not 1 <= month <= 12:
            raise ValueError
        return "%d %s %s" % (day, _MONTHS[month - 1], value[11:16])
    except (ValueError, IndexError):
        return value


def _n(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return "not recorded" if value is None else str(value)
    return "{:,}".format(value)


def _safe(words):
    """Control characters other than line breaks and tabs shown as a replacement sign."""
    return "".join(ch if ch in "\n\r\t" or ord(ch) >= 32 and ch != "\x7f" else "�"
                   for ch in str(words))


def _cut(words, limit):
    words = _safe(words)
    if len(words) <= limit:
        return words
    return words[:limit] + "\n(shortened for display: %s characters in all)" % _n(len(words))


def _title(words):
    return cb.text(words, size="Medium", weight="Bolder")


def _heading(mark, words):
    return cb.line(mark, words, weight="Bolder", spacing="Medium")


def _lines_block(words, limit, monospace):
    """Text from a mail or an agent, one TextBlock per line (a TextBlock shows a line break as a
    space), in a Container so it reads as one block. At most MAIL_DISPLAY_LINES lines and `limit`
    characters are shown; an empty line stays as a small gap. Every line goes through cardbase."""
    words = _safe(words)
    lines = words.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    more = {"fontType": "Monospace"} if monospace else {}
    items, used, cut = [], 0, False
    for row in lines[:MAIL_DISPLAY_LINES]:
        if used >= limit:
            break
        if len(row) > limit - used:
            row, cut = row[:limit - used], True
        used += len(row) + 1
        if row.strip():
            items.append(cb.text(QUOTE_PREFIX + " " + row, spacing="None", **more))
        else:
            items.append(cb.text(QUOTE_PREFIX, spacing="None", size="Small", **more))
    hidden = len(lines) - len(items)
    if hidden > 0:
        items.append(cb.text("(%s more lines not shown; %s characters in all)" % (_n(hidden), _n(len(words))),
                             spacing="Small", isSubtle=True))
    elif cut:
        items.append(cb.text("(shortened for display: %s characters in all)" % _n(len(words)),
                             spacing="Small", isSubtle=True))
    return {"type": "Container", "spacing": "Small", "items": items}


def _mail_block(body):
    return _lines_block(body, MAIL_DISPLAY_CHARS, True)


def _quote_blocks(mark, label, quote):
    """A quote of the e-mail: on its own line when short, as a block of lines when it holds breaks."""
    quote = _s(quote, "")
    if "\n" not in quote and "\r" not in quote:
        return [cb.line(mark, "%s: “%s”" % (label, _cut(quote, AGENT_TEXT_CHARS)), spacing="Small")]
    return [cb.line(mark, "%s:" % label, spacing="Small"), _lines_block(quote, AGENT_TEXT_CHARS, False)]


def _closing():
    return [cb.text(cb.LEGEND, size="Small", isSubtle=True, spacing="Medium"),
            cb.text(cb.SYNTHETIC, size="Small", isSubtle=True, spacing="None")]


def _button(title, intent, **more):
    if intent not in DOOR_INTENTS:
        raise ValueError("unknown door intent")
    data = {"door": intent}
    data.update(more)
    return {"type": "Action.Submit", "title": title, "data": data}


# ---------------------------------------------------------------- packing into cards

def _block_bytes(block):
    """What one body element adds to a card: its compact JSON and the comma before it."""
    return cb.card_bytes(block) + 1


def _text_bytes(words):
    """What `words` add inside a TextBlock's text, once made plain and written as JSON."""
    return len(json.dumps(cb.plain(words), ensure_ascii=False)[1:-1].encode("utf-8"))


class _Fixed:
    """A section whose atoms are ready blocks. On a later card it starts again with
    its heading marked as continued."""

    def __init__(self, atoms, continued=None):
        self.atoms = atoms
        self.continued = continued
        self._atom_bytes = [sum(_block_bytes(b) for b in atom) for atom in atoms]
        self._continued_bytes = _block_bytes(continued) if continued is not None else 0

    def render(self, first, last):
        out = []
        if first > 0 and self.continued is not None:
            out.append(self.continued)
        for atom in self.atoms[first:last]:
            out.extend(atom)
        return out

    def span(self, first):
        return _FixedSpan(self, first)


class _FixedSpan:
    """The atoms first..last-1 of a _Fixed section on one card, with their size in bytes."""

    def __init__(self, section, first):
        self.section, self.first = section, first
        self.last = min(first + 1, len(section.atoms))
        self.bytes = (section._continued_bytes if first > 0 else 0) + \
            sum(section._atom_bytes[first:self.last])

    def peek(self):
        return self.bytes + self.section._atom_bytes[self.last]

    def grow(self):
        self.bytes = self.peek()
        self.last += 1


class _LotGroup:
    """One group of the scope. Atoms are lots, in the rule's order. Each card shows its
    lots as runs of neighbours sharing a reason, then the reasons used on that card."""

    def __init__(self, name, rows):
        self.name = name
        self.atoms = []
        self.reasons = []
        number = {}
        for row in rows:
            row = _d(row)
            why = _s(row.get("why"), "reason not given")
            if why not in number:
                self.reasons.append(why)
                number[why] = len(self.reasons)
            self.atoms.append((_s(row.get("lot"), "lot id missing"), number[why]))
        self.total = len(self.atoms)
        self.single = len(self.reasons) == 1
        self.counts = {}
        for _, key in self.atoms:
            self.counts[key] = self.counts.get(key, 0) + 1
        self._reason_bytes = {}

    def head(self, first, last):
        label = self.name.capitalize()
        if self.total == 0:
            return _heading(MARK_RULE, "%s: 0 lots." % label)
        if first == 0 and last == self.total:
            return _heading(MARK_RULE, "%s: %s lots, in the rule's order" % (label, _n(self.total)))
        return _heading(MARK_RULE, "%s: lots %s to %s of %s, in the rule's order" % (
            label, _n(first + 1), _n(last), _n(self.total)))

    def listing(self, words):
        return cb.line(MARK_RULE, words, spacing="Small")

    def reason(self, key):
        count = self.counts[key]
        prefix = "Why, for all %s lots" % _n(count) if self.single else \
            "Reason %d (%s of the %s lots)" % (key, _n(count), _n(self.total))
        return cb.line(MARK_RULE, "%s: %s" % (prefix, self.reasons[key - 1]), isSubtle=True, spacing="None")

    def reason_bytes(self, key):
        if key not in self._reason_bytes:
            self._reason_bytes[key] = _block_bytes(self.reason(key))
        return self._reason_bytes[key]

    def render(self, first, last):
        if self.total == 0:
            return [self.head(0, 0)]
        shown = self.atoms[first:last]
        runs, used = [], set()
        for lot, key in shown:
            used.add(key)
            if runs and runs[-1][1] == key:
                runs[-1][0].append(lot)
            else:
                runs.append(([lot], key))
        if self.single:
            listing = ", ".join(lot for lot, _ in shown)
        else:
            listing = "; ".join("%s (reason %d)" % (", ".join(lots), key) for lots, key in runs)
        return [self.head(first, last), self.listing(listing)] + [self.reason(k) for k in sorted(used)]

    def span(self, first):
        return _LotSpan(self, first)


class _LotSpan:
    """The lots first..last-1 of a group on one card. Its size in bytes is kept up to date
    lot by lot: the listing grows by the text one lot adds (", L123456A", or "; L123456A
    (reason 2)" when the reason changes), a reason line is added the first time its reason
    is used on the card, and the heading is measured again (it names the last lot's place)."""

    def __init__(self, group, first):
        self.group, self.first, self.last = group, first, first
        self.used, self.last_key = set(), None
        self.listing_bytes = _block_bytes(group.listing(""))   # the line with its mark, no lot yet
        self.reasons_bytes = 0
        if group.total == 0:
            self.bytes = _block_bytes(group.head(0, 0))
        else:
            self.grow()

    def _next(self):
        lot, key = self.group.atoms[self.last]
        if self.group.single:
            piece = lot if self.last == self.first else ", " + lot
        elif self.last > self.first and key == self.last_key:
            piece = ", " + lot              # goes before the run's " (reason k)"
        else:
            piece = ("" if self.last == self.first else "; ") + "%s (reason %d)" % (lot, key)
        listing = self.listing_bytes + _text_bytes(piece)
        reasons = self.reasons_bytes + (0 if key in self.used else self.group.reason_bytes(key))
        return key, listing, reasons

    def peek(self):
        _, listing, reasons = self._next()
        return _block_bytes(self.group.head(self.first, self.last + 1)) + listing + reasons

    def grow(self):
        key, self.listing_bytes, self.reasons_bytes = self._next()
        self.used.add(key)
        self.last_key = key
        self.last += 1
        self.bytes = _block_bytes(self.group.head(self.first, self.last)) + self.listing_bytes + self.reasons_bytes


def _pack(title, header, sections, actions):
    """Greedy packing: every atom of every section on a card, in order, each card under
    cardbase.MAX_CARD_BYTES. `header(i)` gives the blocks heading every card.

    Linear in the number of atoms: a card's size is measured once without its sections,
    with the longest title ("(999 of 999)") and the actions, and each span adds the bytes of
    its blocks (a body element adds its JSON and one comma); a span grows atom by atom."""
    limit = cb.MAX_CARD_BYTES - _MARGIN
    probe = [_title("%s (999 of 999)" % title)] + header(999) + _closing()
    base = cb.card_bytes(cb.card(probe, actions))
    cards = []      # each: list of (section index, first atom, last atom)
    current, size = [], base

    for index, section in enumerate(sections):
        if not section.atoms:   # an empty lot group still says "0 lots"
            span = section.span(0)
            if current and size + span.bytes > limit:
                cards.append(current)
                current, size = [], base
            current.append((index, 0, 0))
            size += span.bytes
            continue
        span = None
        for atom in range(len(section.atoms)):
            if span is not None:
                grown = span.peek()
                if size - span.bytes + grown <= limit:
                    size += grown - span.bytes
                    span.grow()
                    current[-1] = (index, span.first, span.last)
                    continue
                cards.append(current)
                current, size = [], base
            span = section.span(atom)
            if current and size + span.bytes > limit:
                cards.append(current)
                current, size = [], base
            current.append((index, span.first, span.last))
            size += span.bytes
    cards.append(current)
    total = len(cards)

    def render(spans, number, with_actions):
        name = title if total == 1 else "%s (%d of %d)" % (title, number, total)
        body = [_title(name)] + header(number)
        for index, first, last in spans:
            body.extend(sections[index].render(first, last))
        body.extend(_closing())
        return cb.card(body, actions if with_actions else None)

    return [render(spans, i + 1, i + 1 == total) for i, spans in enumerate(cards)]


# ---------------------------------------------------------------- laboratory e-mail

def lab_mail_cards(inbox_item, cursor):
    """One laboratory e-mail of the inbox with its proposed match and decision, if any."""
    item = _d(inbox_item)
    message = _s(item.get("message_id"), "without id")
    atoms = []
    alarm = _d(item.get("unconfirmed_positive"))
    atoms.append([cb.line(MARK_RULE, "Received %s (story time)." % _when(item.get("received_at")))])
    atoms.append([cb.line(state_mark(item.get("state")), "State: %s" % _s(
        item.get("state_text") or item.get("state"), "not given"))])
    atoms.append([cb.line(MARK_RULE, "Attachments are not read.")])
    body = item.get("email")
    atoms.append([_heading(MARK_RULE, "The e-mail as received:"),
                  _mail_block(body if body is not None else "(no text)")])

    prop = item.get("proposal")
    if isinstance(prop, dict):
        by = _s(prop.get("by"), "an agent")
        when = _when(prop.get("proposed_at"))
        if prop.get("sample_id"):
            atoms.append([_heading(MARK_AGENT, "Proposed by %s at %s: sample %s, %s, confidence %s." % (
                by, when, prop.get("sample_id"), _VERDICTS.get(prop.get("verdict"), _s(prop.get("verdict"))),
                _s(prop.get("confidence"))))])
            atoms.append(_quote_blocks(MARK_AGENT, "Words of the e-mail that name the sample",
                                       prop.get("sample_quote")))
        else:
            atoms.append([_heading(MARK_AGENT, "Proposed by %s at %s: no waiting sample fits this e-mail "
                                               "(verdict read: %s, confidence %s)." % (
                by, when, _VERDICTS.get(prop.get("verdict"), _s(prop.get("verdict"))),
                _s(prop.get("confidence"))))])
        atoms.append(_quote_blocks(MARK_AGENT, "Words of the e-mail that give the result",
                                   prop.get("verdict_quote")))
        atoms.append([cb.line(MARK_AGENT, "Reason: %s" % _cut(_s(prop.get("reason")), AGENT_TEXT_CHARS),
                              spacing="Small")])
        conflicts = _l(prop.get("conflicts"))
        if not conflicts:
            atoms.append([cb.line(MARK_AGENT, "Conflicts: none noted.", spacing="Small")])
        for conflict in conflicts[:20]:
            atoms.append([cb.line(MARK_AGENT, "Conflict: %s" % _cut(_s(conflict), AGENT_TEXT_CHARS),
                                  spacing="Small")])
        if len(conflicts) > 20:
            atoms.append([cb.line(MARK_AGENT, "%d more conflicts, not shown here." % (len(conflicts) - 20))])
        for cand in _l(prop.get("candidates"))[:10]:
            cand = _d(cand)
            atoms.append([cb.line(MARK_AGENT, "Other sample considered: %s, not chosen because %s" % (
                _s(cand.get("sample_id")), _cut(_s(cand.get("why_not")), AGENT_TEXT_CHARS)), spacing="Small")])
    else:
        atoms.append([cb.line(MARK_RULE, "No agent has proposed a match for this e-mail yet.")])

    dec = item.get("decision")
    if isinstance(dec, dict):
        atoms.append([_heading(MARK_PERSON, "%s by %s (%s) at %s: sample %s, %s." % (
            _s(dec.get("outcome"), "Decided").capitalize(), _s(dec.get("name")), _s(dec.get("role")),
            _when(dec.get("decided_at")), _s(dec.get("sample_id")),
            _VERDICTS.get(dec.get("verdict"), _s(dec.get("verdict")))))])
        if dec.get("source_record_id"):
            atoms.append([cb.line(MARK_RULE, "Lab result recorded as %s (%s)." % (
                dec.get("source_record_id"), _s(dec.get("source_table"))), spacing="Small")])
    else:
        atoms.append([cb.line(MARK_RULE, "No person has confirmed or corrected the match yet. "
                                         "This chat cannot do it: it only reads.")])

    def header(_number):
        # The positive not yet confirmed comes first, on every card (safeguard (a) of the twin).
        # The sentence is the server's, read from the inbox record: "=", not the agent's words.
        first = [cb.line(MARK_RULE, alarm.get("text"), color="Attention", weight="Bolder")] \
            if alarm.get("text") else []
        return first + [cb.line(MARK_RULE, "Story time %s." % _when(cursor), isSubtle=True, spacing="Small")]

    actions = [_button("What waits for me", "waiting"), _button("Status", "status")]
    return _pack("Laboratory e-mail %s" % message, header, [_Fixed(atoms)], actions)


# ---------------------------------------------------------------- pasted mail

def _refusal(reason):
    return cb.card([_title("Pasted text: not kept"),
                    cb.line(MARK_RULE, "Refused: %s" % reason),
                    cb.line(MARK_RULE, "Nothing was written to the dairy's records and nothing was sent to an agent.")]
                   + _closing())


def pasted_mail_card(text):
    """A mail pasted in the chat, shown back as it would be kept. Nothing is written."""
    if not isinstance(text, str):
        return _refusal("this is not text.")
    if not text.strip():
        return _refusal("the text is empty.")
    if len(text) > PASTED_MAX_CHARS:
        return _refusal("the text has %s characters; at most %s are kept." % (
            _n(len(text)), _n(PASTED_MAX_CHARS)))
    bad = sorted({ch for ch in text if (ord(ch) < 32 or 0x7f <= ord(ch) < 0xa0) and ch not in "\n\r\t"})
    if bad:
        return _refusal("the text holds control characters (%s); only line breaks and tabs are accepted." % (
            ", ".join("U+%04X" % ord(ch) for ch in bad[:5]) + (" and more" if len(bad) > 5 else "")))
    return cb.card([
        _title("Pasted laboratory e-mail: shown back only"),
        cb.line(MARK_RULE, "%s characters, kept as plain text exactly as below." % _n(len(text))),
        cb.line(MARK_RULE, "Attachments are not read."),
        _mail_block(text),
        cb.line(MARK_RULE, "Nothing was written to the dairy's records and nothing was sent to an agent.",
                weight="Bolder", spacing="Medium"),
    ] + _closing(), [_button("Show the inbox", "mail")])


# ---------------------------------------------------------------- scope to sign

def _signature_atoms(case_id, decisions):
    rows = [r for r in _l(decisions) if isinstance(r, dict) and r.get("action") == "sign_scope"
            and case_id in (r.get("target"), r.get("case_id"))]
    in_force = [r for r in rows if r.get("in_force") is True]
    out = []
    for r in in_force[-1:]:
        signed = _d(r.get("lots_signed"))
        counts = ", ".join("%s %s" % (_n(signed.get(g)), g) for g in GROUPS if g in signed)
        out.append([_heading(MARK_PERSON, "Signed and in force: %s, by %s (%s) at %s, on list version %s%s." % (
            _STEPS.get(r.get("step"), _s(r.get("step"))), _s(r.get("name")), _s(r.get("role")),
            _when(r.get("decided_at")), _when(r.get("scope_version")),
            " (%s)" % counts if counts else ""))])
    if not in_force:
        if rows:
            r = rows[-1]
            out.append([cb.line(MARK_PERSON, "Latest signature: %s, by %s (%s) at %s, on list version %s; "
                                             "not in force: %s." % (
                _s(r.get("step")), _s(r.get("name")), _s(r.get("role")), _when(r.get("decided_at")),
                _when(r.get("scope_version")), _s(r.get("not_in_force_because"), "reason not given")))])
        out.append([_heading(MARK_RULE, "Nobody has signed this list: no hold, withdrawal or recall "
                                        "signature is in force for it.")])
    return out


def _windows_lines(brief):
    out = []
    for w in _l(brief.get("windows")):
        w = _d(w)
        clean = _d(w.get("clean"))
        end = "still running at %s" % _when(w.get("to")) if w.get("running") else "to %s" % _when(w.get("to"))
        out.append(cb.line(MARK_RULE, "Affected window on %s: from %s (end of the last verified clean %s), %s." % (
            _s(w.get("machine")), _when(w.get("from")), _s(clean.get("clean_id")), end), spacing="Small"))
    for w in _l(brief.get("grater_windows")):
        w = _d(w)
        out.append(cb.line(MARK_RULE, "Window on %s: from %s (first lot %s), %s." % (
            _s(w.get("machine")), _when(w.get("from")), _s(w.get("first_lot")),
            "to %s" % _when(w.get("to")) if w.get("to") else "no end: %s" % _s(w.get("basis"))), spacing="Small"))
    return out


def _customer_atoms(notice):
    if not isinstance(notice, dict):
        return [[_heading(MARK_RULE, "Customers and packs: the notice was not read for this case.")]]
    customers = _l(notice.get("customers"))
    atoms = [[_heading(MARK_RULE, "Customers who received these lots: %s." % _n(len(customers))),
              cb.line(MARK_RULE, CUSTOMERS_SOURCE, spacing="Small")]]
    for c in customers:
        c = _d(c)
        road = _d(c.get("on_road"))
        where = ""
        if road.get("packs"):
            where = "; %s still on %s of our trucks" % (_n(road.get("packs")), _n(road.get("trucks")))
        atoms.append([cb.line(MARK_RULE, "%s, %s, %s: %s packs of %s lots%s." % (
            _s(c.get("name")), _s(c.get("channel")), _s(c.get("town"), "town not recorded"),
            _n(c.get("packs")), _n(len(_l(c.get("lots")))), where), spacing="Small")])
    t = _d(notice.get("totals"))
    if t:
        atoms.append([cb.line(MARK_RULE, "Totals for these lots: packs made %s; in our cold store %s; on our "
                                         "trucks %s (%s trucks); at customers %s; difference %s (%s)." % (
            _n(t.get("packs_made")), _n(t.get("packs_in_cold_store")), _n(t.get("packs_on_trucks")),
            _n(t.get("trucks_on_road")), _n(t.get("packs_at_customers")), _n(t.get("difference")),
            _s(t.get("difference_basis"), "basis not given")), weight="Bolder", spacing="Medium")])
    return atoms


def _unknown_atoms(case_id, brief, notice, groups, agent_runs):
    atoms = [[_heading(MARK_RULE, "Not known yet:")]]
    unc = groups["uncertain"]
    if unc:
        atoms.append([cb.line(MARK_RULE, "%s uncertain lots (listed above): the records cannot say "
                                         "whether they are affected." % _n(len(unc)), spacing="Small")])
    else:
        atoms.append([cb.line(MARK_RULE, "No uncertain lot.", spacing="Small")])
    for w in _l(brief.get("uncertainty_windows")):
        w = _d(w)
        if not w.get("to"):
            atoms.append([cb.line(MARK_RULE, "The uncertain window on %s has no upper bound: %s." % (
                _s(w.get("machine")), _s(w.get("basis"))), spacing="Small")])
    if isinstance(notice, dict):
        packing = [_s(lot.get("lot_id")) for lot in _l(notice.get("lots"))
                   if isinstance(lot, dict) and lot.get("state") == "packing"]
        if packing:
            atoms.append([cb.line(MARK_RULE, "Still packing, packs not counted yet: %s." % ", ".join(packing),
                                  spacing="Small")])
        for gap in _l(notice.get("gaps")):
            atoms.append([cb.line(MARK_RULE, "Gap in the records: %s" % _s(gap), spacing="Small")])
    for key, words in (("narrowing_available", "evidence that could narrow the list"),
                       ("clearance_available", "evidence that could clear lots")):
        if _l(brief.get(key)):
            atoms.append([cb.line(MARK_RULE, "%s: %s item(s); see the twin's page." % (
                words.capitalize(), _n(len(_l(brief.get(key))))), spacing="Small")])
    atoms.append([_lot_scoping_line(case_id, agent_runs)])
    return atoms


def _lot_scoping_line(case_id, agent_runs):
    """Whether the Lot Scoping agent has answered for this case, from the recorded runs
    (GET agent-runs, ordered by recorded_at then order written). None: not read."""
    if not isinstance(agent_runs, list):
        return cb.line(MARK_RULE, "Whether a Lot Scoping agent run is recorded for %s is not part of "
                                  "this reading; ask “status”." % case_id, spacing="Small")
    runs = [r for r in agent_runs if isinstance(r, dict) and r.get("agent") == "lot-scoping"
            and r.get("case_id") == case_id]
    done = [i for i, r in enumerate(runs) if r.get("status") == "completed"]
    failed = [i for i, r in enumerate(runs) if r.get("status") == "failed"]
    # The mark says who speaks: "~" only when an agent has said something; that it has not is read
    # from the records, "=".
    if done:
        last = runs[done[-1]]
        words = "Lot Scoping has answered (%s, %s findings kept)." % (
            _when(last.get("recorded_at")), _n(len(_l(last.get("findings")))))
        later = [i for i in failed if i > done[-1]]
        if later:
            words += " A later run failed at %s." % _when(runs[later[-1]].get("recorded_at"))
        return cb.line(MARK_AGENT, words, spacing="Small")
    if failed:
        words = "Lot Scoping has not answered yet: its run at %s failed." % _when(
            runs[failed[-1]].get("recorded_at"))
    else:
        words = "Lot Scoping has not answered yet: no run is recorded for this case."
    return cb.line(MARK_RULE, words, spacing="Small")


def scope_cards(case, brief, notice, decisions, cursor, agent_runs=None):
    """The scope a person would sign, on as many cards as needed: every lot of every group.
    `agent_runs` is snapshot["agent_runs"]; None means the agent runs were not read."""
    case = _d(case)
    brief = _d(brief)
    case_id = _s(case.get("case_id"), "without id")
    sample = _s(case.get("sample_id") or case.get("trigger_id"))
    version = case.get("snapshot_at")
    groups = {g: _l(_d(brief.get("groups")).get(g)) for g in GROUPS}

    first = []
    trig = _d(brief.get("trigger"))
    if trig:
        first.append([cb.line(MARK_RULE, "Opened %s on sample %s: %s of %s, %s (zone %s), taken %s; result %s." % (
            _when(case.get("opened_at")), sample, _s(trig.get("kind")).replace("_", " "),
            _s(trig.get("equipment")), _s(trig.get("site")), _s(trig.get("zone")), _when(trig.get("t_taken")),
            _VERDICTS.get(trig.get("result"), _s(trig.get("result")))))])
    else:
        first.append([cb.line(MARK_RULE, "Opened %s on sample %s." % (_when(case.get("opened_at")), sample))])
    counts = _d(brief.get("counts"))
    first.append([cb.line(MARK_RULE, "%s affected, %s uncertain, %s suspect lots; %s clear lots not listed." % (
        _n(len(groups["affected"])), _n(len(groups["uncertain"])), _n(len(groups["suspect"])),
        _n(counts.get("clear"))), weight="Bolder")])
    mismatch = [g for g in GROUPS if g in counts and counts.get(g) != len(groups[g])]
    stored = _d(case.get("scope"))
    for g in GROUPS:
        if isinstance(stored.get(g), list) and [_d(r).get("lot") for r in groups[g]] != stored.get(g):
            mismatch.append(g + " (case record)")
    if mismatch:
        first.append([cb.line(MARK_RULE, "Warning: the lists read do not agree (%s). Read the scope again "
                                         "before deciding." % ", ".join(mismatch), color="Attention")])
    first.extend(_signature_atoms(case_id, decisions))
    holds = [h for h in _l(case.get("holds")) if isinstance(h, dict)]
    if holds:
        packs = sum(h.get("packs") for h in holds if isinstance(h.get("packs"), int))
        states = sorted({_s(h.get("confirmation"), "") for h in holds} - {""})
        first.append([cb.line(MARK_RULE, "Own stock on hold: %s lots (%s), %s packs%s." % (
            _n(len(holds)), ", ".join(_s(h.get("lot_id")) for h in holds), _n(packs),
            "; " + "; ".join(states) if states else ""))])
    windows = _windows_lines(brief)
    if windows:
        first.append(windows)

    sections = [_Fixed(first)]
    sections += [_LotGroup(g, groups[g]) for g in GROUPS]
    sections.append(_Fixed(_customer_atoms(notice),
                           continued=_heading(MARK_RULE, "Customers, continued:")))
    sections.append(_Fixed(_unknown_atoms(case_id, brief, notice, groups, agent_runs),
                           continued=_heading(MARK_RULE, "Not known yet, continued:")))

    def header(_number):
        return [cb.line(MARK_RULE, "Case %s, sample %s. List version %s (the version a signature names). "
                                   "Story time %s." % (case_id, sample, _when(version), _when(cursor)),
                        isSubtle=True, spacing="None")]

    actions = [_button("Status", "status"), _button("What waits for me", "waiting")]
    return _pack("Scope to decide on: case %s" % case_id, header, sections, actions)


# ---------------------------------------------------------------- planned action (provisional)

def action_card(action):
    """One planned action, provisional shape (the server has none yet). Proposed by rule; no button."""
    a = _d(action)
    body = [_title("Planned action: %s" % _s(a.get("title"), "untitled")),
            cb.line(MARK_PROPOSED, "Kind: %s. State: %s." % (_s(a.get("kind")), _s(a.get("state")))),
            cb.line(MARK_PROPOSED, "Rests on the signature: %s." % _s(a.get("signature"), "none named"))]
    recipients = _l(a.get("recipients"))
    body.append(_heading(MARK_PROPOSED, "Recipients: %s" % _n(len(recipients))))
    shown = 0
    for r in recipients:
        r = _d(r)
        block = cb.line(MARK_PROPOSED, "%s: draft “%s”" % (
            _s(r.get("name")), _cut(_s(r.get("draft_title")), 300)), spacing="Small")
        if cb.card_bytes(cb.card(body + [block] + _closing())) > cb.MAX_CARD_BYTES - _MARGIN:
            break
        body.append(block)
        shown += 1
    if shown < len(recipients):
        body.append(cb.line(MARK_PROPOSED, "%s more recipients, not shown on this card." % _n(len(recipients) - shown)))
    body.append(cb.line(MARK_RULE, "Nothing is sent from this chat.", spacing="Medium"))
    return cb.card(body + _closing())
