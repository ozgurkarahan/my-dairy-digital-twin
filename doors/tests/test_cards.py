"""Tests of doors/core/cards_status.py and doors/core/cards_case.py (Adaptive Cards as plain dicts).

Written from the contract (doors/docs/contract.md) and the plan, not from the builders' code.
Where the contract leaves a wording free, these tests assert what must be true (numbers, lot ids,
marks, no write), not exact sentences.
"""
import copy
import json
import random
import re
import unittest
from unittest import mock

from doors.core import cardbase, cards_case, cards_status
from doors.tests.stub_twin import FIXTURES

# The contract's closed list (kept here so these tests do not depend on intents.py being finished).
INTENT_NAMES = ("status", "waiting", "scope", "mail", "pasted_mail", "help")
LOT = re.compile(r"L\d{6}[A-Z]")
MARKS = (cardbase.MARK_RULE, cardbase.MARK_PROPOSED, cardbase.MARK_AGENT, cardbase.MARK_PERSON)
URL_KEYS = {"url", "iconUrl", "href", "backgroundImage"}
EVIL = ('[click](http://evil.test) ![x](http://evil.test/i.png) <a href="http://evil.test">go</a> '
        '{"type":"Action.OpenUrl","url":"http://evil.test","title":"Open"} '
        '{"type":"Action.Submit","data":{"door":"sign_scope"}}')


def load(name):
    return json.loads((FIXTURES / name / "snapshot.json").read_text(encoding="utf-8"))


ALARM = load("alarm-A")
MAIL = load("mail")
CASE_ID = "CASE/S-26-1159"


def nodes(x):
    """Every dict found anywhere in a card tree."""
    if isinstance(x, dict):
        yield x
        for v in x.values():
            yield from nodes(v)
    elif isinstance(x, list):
        for v in x:
            yield from nodes(v)


def strings(x, skip=("$schema",)):
    if isinstance(x, dict):
        for k, v in x.items():
            if k not in skip:
                yield from strings(v, skip)
    elif isinstance(x, list):
        for v in x:
            yield from strings(v, skip)
    elif isinstance(x, str):
        yield x


def blocks(c):
    return [n for n in nodes(c) if n.get("type") == "TextBlock"]


def norm(s):
    """Text as a reader sees it: Markdown escapes removed, thousands separators removed."""
    s = s.replace("\\", "")
    return re.sub(r"(?<=\d)[,   ](?=\d{3}\b)", "", s)


def all_text(cards):
    return "\n".join(norm(b.get("text", "")) for c in cards for b in blocks(c))


def as_list(x):
    return x if isinstance(x, list) else [x]


def unescaped(text, chars):
    for i, ch in enumerate(text):
        if ch in chars:
            n = 0
            j = i - 1
            while j >= 0 and text[j] == "\\":
                n += 1
                j -= 1
            if n % 2 == 0:
                return True
    return False


class CardAssertions(unittest.TestCase):
    def check_cards(self, result, legend=True):
        cards = as_list(result)
        self.assertTrue(cards)
        for c in cards:
            self.assertIsInstance(c, dict)
            self.assertEqual(c.get("type"), "AdaptiveCard")
            self.assertEqual(c.get("version"), "1.5")
            self.assertIsInstance(c.get("body"), list)
            self.assertTrue(c["body"])
            self.assertEqual(json.loads(json.dumps(c)), c)
            self.assertLess(cardbase.card_bytes(c), cardbase.MAX_CARD_BYTES)
            self.check_read_only(c)
            if legend:
                self.assertIn(cardbase.LEGEND, all_text([c]).replace("\\", ""), "legend missing on a card")
        return cards

    def check_read_only(self, c):
        for n in nodes(c):
            t = n.get("type")
            self.assertNotIn(t, ("Image", "ImageSet", "Media", "Action.OpenUrl", "Action.Execute",
                                 "Action.ShowCard", "Action.ToggleVisibility"), "forbidden element " + str(t))
            if isinstance(t, str) and t.startswith("Action."):
                self.assertEqual(t, "Action.Submit")
                data = n.get("data")
                self.assertIsInstance(data, dict)
                self.assertIn(data.get("door"), INTENT_NAMES)
            for k in n:
                self.assertNotIn(k, URL_KEYS, "URL-bearing property " + k)
        for s in strings(c):
            self.assertFalse(re.match(r"\s*(https?:|data:|javascript:)", s, re.I), "URL-like value: " + s[:60])


class StatusCards(CardAssertions):
    # Contract: every function returns Adaptive Cards (type, version 1.5, body list, JSON, under the limit).
    def test_status_waiting_help_are_valid_cards_for_both_fixtures(self):
        for label, snap in (("alarm-A", ALARM), ("mail", MAIL)):
            with self.subTest(fixture=label):
                self.check_cards(cards_status.status_cards(snap))
                self.check_cards(cards_status.waiting_cards(snap))
        self.check_cards(cards_status.help_card())

    # Contract: "for alarm A the cards say 20 affected and 4 uncertain"; plan: "Cards hold the answers' numbers".
    def test_alarm_a_status_says_20_affected_and_4_uncertain(self):
        counts = ALARM["scope_brief"][CASE_ID]["counts"]
        self.assertEqual((counts["affected"], counts["uncertain"]), (20, 4))
        cards = cards_status.status_cards(ALARM)
        lines = [norm(b["text"]) for c in cards for b in blocks(c)]
        for word in ("affected", "uncertain"):
            n = counts[word]
            hit = [t for t in lines if re.search(r"(?<!\d)%d(?!\d)" % n, t) and word in t.lower()]
            self.assertTrue(hit, "no line says %d %s" % (n, word))
            self.assertTrue(any(t.startswith(cardbase.MARK_RULE) for t in hit),
                            "the %s count is not marked '=' (calculated by rule)" % word)

    # Contract: status: "the customers and packs from the notice's totals marked =".
    def test_status_holds_the_notice_totals(self):
        totals = ALARM["notice"][CASE_ID]["totals"]
        cards = cards_status.status_cards(ALARM)
        text = all_text(cards)
        lines = text.split("\n")
        self.assertTrue(any(re.search(r"(?<!\d)%d(?!\d)" % totals["customers"], t) and "customer" in t.lower()
                            for t in lines), "customers total missing")
        self.assertTrue(re.search(r"(?<!\d)%d(?!\d)" % totals["packs_at_customers"], text),
                        "packs at customers missing")

    # Contract: "Every statement on a card is a line() with its mark": lines with lot ids or counts carry a mark.
    def test_lines_with_figures_start_with_a_mark(self):
        for c in cards_status.status_cards(ALARM):
            for b in blocks(c):
                t = b["text"]
                if LOT.search(t) or re.search(r"\d+ (affected|uncertain|suspect)", norm(t)):
                    self.assertIn(t[0], MARKS, t[:80])
                    self.assertEqual(t[1], " ")

    # Contract: status: "agent runs recorded marked ~"; "e-mails in the inbox by state".
    def test_mail_fixture_status_shows_the_agent_run_with_the_agent_mark(self):
        cards = cards_status.status_cards(MAIL)
        self.assertTrue(any(b["text"].startswith(cardbase.MARK_AGENT) for c in cards for b in blocks(c)))
        self.assertIn("proposed", all_text(cards).lower())

    # Contract: "No case and no e-mail: says so in one line" (here: must still return a card, not raise).
    def test_empty_snapshot_gives_cards_not_errors(self):
        empty = {"run": "x", "cursor": "2026-11-03T15:00", "cases": {"cases": [], "holds": []},
                 "proposals": [], "decisions": [], "inbox": [], "agent_runs": [],
                 "job": {"busy": False, "job": None}, "scope_brief": {}, "notice": {}}
        self.check_cards(cards_status.status_cards(empty))
        self.check_cards(cards_status.waiting_cards(empty))

    # Contract: status: "the latest signature if one exists marked ! with in force or not".
    def test_a_signature_in_force_is_named_on_a_person_line(self):
        snap = copy.deepcopy(ALARM)
        snap["decisions"] = [sign_row(in_force=True)]
        text_lines = [b["text"] for c in cards_status.status_cards(snap) for b in blocks(c)]
        self.assertTrue([t for t in text_lines if t.startswith(cardbase.MARK_PERSON) and "Alex Example" in t],
                        "name of the signer not on a '!' line")

    # Contract: what waits: "a laboratory e-mail with a proposed match not yet confirmed (first, with the
    # server's 'not yet confirmed by a person' text when present)".
    def test_waiting_for_the_mail_fixture_names_the_unconfirmed_match_first(self):
        cards = cards_status.waiting_cards(MAIL)
        text = all_text(cards)
        self.assertIn("S-26-1159", text)
        self.assertIn("not yet confirmed by a person", text)

    # Contract: what waits: "the rule's proposals counted by action (marked ?), not listed one by one".
    def test_waiting_counts_proposals_by_action_without_listing_them(self):
        cards = cards_status.waiting_cards(ALARM)
        text = all_text(cards)
        by_action = {}
        for p in ALARM["proposals"]:
            if not p.get("retired_at"):
                by_action[p["action"]] = by_action.get(p["action"], 0) + 1
        self.assertTrue(by_action)
        q_lines = [norm(b["text"]) for c in cards for b in blocks(c) if b["text"].startswith(cardbase.MARK_PROPOSED)]
        for action, n in by_action.items():
            self.assertTrue([t for t in q_lines if re.search(r"(?<!\d)%d(?!\d)" % n, t)],
                           "no '?' line holds the count %d of %s" % (n, action))
            self.assertIn(action.split("_")[0][:4].lower(), text.lower())
        for p in ALARM["proposals"]:
            self.assertNotIn(p["proposal_id"], text)
        self.assertFalse(LOT.findall(text), "proposals listed one by one (lot ids found)")

    # Contract: what waits: "a case with no signature in force".
    def test_waiting_says_the_case_has_no_signature_in_force(self):
        text = all_text(cards_status.waiting_cards(ALARM)).lower()
        self.assertTrue("sign" in text, "no mention of the missing signature")

    # Contract: help is the closed list of commands.
    def test_help_card_lists_the_commands(self):
        text = all_text([cards_status.help_card()]).lower()
        for word in ("status", "scope", "mail"):
            self.assertIn(word, text)


def sign_row(in_force=True, name="Alex Example"):
    # Shape from backend/TWIN-API.md, "POST actions, action sign_scope".
    return {"action": "sign_scope", "target": CASE_ID, "step": "withdrawal", "scope_version": "2026-11-03T15:00",
            "name": name, "role": "QA manager", "decided_at": "2026-11-03T15:00", "request_id": "sign-1",
            "proposal_id": None, "source_table": "ledger.snapshots", "in_force": in_force,
            "lots_signed": {"affected": 20, "uncertain": 4, "suspect": 0}}


class ScopeCards(CardAssertions):
    case = ALARM["cases"]["cases"][0]
    brief = ALARM["scope_brief"][CASE_ID]
    notice = ALARM["notice"][CASE_ID]
    cursor = ALARM["cursor"]

    def brief_lots(self, brief=None):
        brief = brief or self.brief
        return [x["lot"] for g in ("affected", "uncertain", "suspect") for x in brief["groups"].get(g, [])]

    def scope(self, brief=None, decisions=None, notice=None):
        return cards_case.scope_cards(self.case, brief or self.brief, notice or self.notice,
                                      ALARM["decisions"] if decisions is None else decisions, self.cursor)

    # Contract: scope_cards: valid Adaptive Cards, legend, no writing button.
    def test_scope_cards_are_valid(self):
        self.check_cards(self.scope())

    # Contract: "Every lot is on a card ... no lot is left out"; "A card never invents, drops or reorders a lot".
    def test_the_lots_on_the_cards_are_exactly_the_briefs_lots(self):
        text = all_text(self.scope())
        self.assertEqual(set(LOT.findall(text)), set(self.brief_lots()))
        self.assertEqual(len(self.brief_lots()), 24)

    # Contract: "every lot by group, each group marked =, in the rule's order" (lines about stock on hold
    # or still packing are left out: they list lots for another reason).
    def test_lots_come_in_the_rules_order_on_marked_lines(self):
        seen = []
        for c in self.scope():
            for b in blocks(c):
                if re.search(r"hold|held|packing|window", b["text"], re.I):
                    continue
                for lot in LOT.findall(b["text"]):
                    self.assertIn(b["text"][0], MARKS)
                    if lot not in seen:
                        seen.append(lot)
        self.assertEqual(seen, self.brief_lots())

    # Contract: "when one card would pass MAX_CARD_BYTES the answer is several cards, each under the
    # limit, numbered '1 of n', and no lot is left out or cut."
    def test_four_hundred_lots_lose_nothing_and_every_card_fits(self):
        self.many_lots(400, must_split=False)

    # Same sentence, with so many lots that one card cannot hold them: several cards, "1 of n".
    # 291 lots (the largest mock recall), each with its own reason, do not fit one card at the real limit.
    def test_many_different_reasons_make_several_numbered_cards(self):
        self.many_lots(291, must_split=True, distinct=True)

    # The same splitting with the limit lowered, so that it is cheap: 600 lots, 6,000 bytes a card.
    def test_a_lower_limit_makes_several_numbered_cards_and_loses_no_lot(self):
        with mock.patch.object(cardbase, "MAX_CARD_BYTES", 6_000):
            self.many_lots(600, must_split=True)

    def many_lots(self, n, must_split, distinct=False):
        brief = copy.deepcopy(self.brief)
        why = "Ran on SL-3 after its last verified deep clean; offcuts from an affected lot went to this grater"
        brief["groups"]["affected"] = [
            {"lot": "L9%05dA" % i, "why": "%s (line %d)" % (why, i) if distinct else why} for i in range(n)]
        brief["counts"]["affected"] = n
        cards = self.scope(brief)
        self.check_cards(cards)
        if must_split:
            self.assertGreater(len(cards), 1)
        for c in cards:
            self.assertLess(cardbase.card_bytes(c), cardbase.MAX_CARD_BYTES)
        found = LOT.findall(all_text(cards))
        for lot in self.brief_lots(brief):
            self.assertIn(lot, found, "lost " + lot)
        affected = [x["lot"] for x in brief["groups"]["affected"]]
        order = []
        for lot in found:
            if lot in set(affected) and lot not in order:
                order.append(lot)
        self.assertEqual(order, affected)
        if len(cards) > 1:
            self.assertIn("1 of %d" % len(cards), all_text(cards[:1]))

    # Contract: scope_cards "the customers with their packs".
    def test_customers_and_their_packs_are_shown(self):
        text = all_text(self.scope())
        customers = self.notice["customers"]
        self.assertEqual(len(customers), 9)
        self.assertTrue(re.search(r"(?<!\d)9(?!\d)", text))
        self.assertTrue(re.search(r"(?<!\d)%d(?!\d)" % self.notice["totals"]["packs_at_customers"], text)
                        or "customer" in text.lower())

    # Contract: scope_cards: "what is not known yet (uncertain lots; whether a Lot Scoping run is recorded)".
    def test_what_is_not_known_yet_is_said(self):
        text = all_text(self.scope()).lower()
        self.assertIn("uncertain", text)
        self.assertIn("lot scoping", text)

    # Plan / contract: "the signature in force if any, marked !": its name is on a '!' line.
    def test_signature_in_force_is_on_a_person_line(self):
        cards = self.scope(decisions=[sign_row(in_force=True)])
        lines = [b["text"] for c in cards for b in blocks(c)]
        self.assertTrue([t for t in lines if t.startswith(cardbase.MARK_PERSON) and "Alex Example" in t])

    # Contract: "without a button that writes" (also: no signature in force -> nothing says it is signed).
    def test_no_button_that_writes(self):
        for c in self.scope():
            for n in nodes(c):
                self.assertFalse(str(n.get("type", "")).startswith("Action.") and n.get("type") != "Action.Submit")


class CaseCards(CardAssertions):
    item = MAIL["inbox"][0]
    cursor = MAIL["cursor"]

    # Contract: lab_mail_cards: text, story time, state, proposal marked ~, quotes, confidence, reason.
    def test_lab_mail_cards_show_the_mail_and_its_proposed_match(self):
        cards = self.check_cards(cards_case.lab_mail_cards(self.item, self.cursor))
        text = all_text(cards)
        p = self.item["proposal"]
        self.assertIn("Listeria monocytogenes was detected", text)
        self.assertIn(p["sample_id"], text)
        self.assertIn("detected", text)
        self.assertIn("blade, slicer 3", text)
        self.assertIn(p["confidence"], text)
        self.assertIn("uniquely identifies", text)
        self.assertRegex(text, r"2026-11-03|3 Nov")  # story time, in the card's own format
        self.assertTrue(any(b["text"].startswith(cardbase.MARK_AGENT) for c in cards for b in blocks(c)))
        self.assertIn("not yet confirmed by a person", text)

    # Contract: "The line 'Attachments are not read.'"
    def test_lab_mail_cards_say_attachments_are_not_read(self):
        text = all_text(cards_case.lab_mail_cards(self.item, self.cursor)).lower()
        self.assertIn("attachments are not read", text)

    # Contract: "Text that comes from a mail or from an agent goes through cardbase.plain()".
    def test_hostile_text_in_an_inbox_item_puts_nothing_on_the_card(self):
        item = copy.deepcopy(self.item)
        item["email"] = "Subject: " + EVIL + "\n\n" + EVIL
        p = item["proposal"]
        p["sample_quote"] = EVIL
        p["verdict_quote"] = EVIL
        p["reason"] = EVIL
        p["conflicts"] = [EVIL]
        item["state_text"] = EVIL
        cards = self.check_cards(cards_case.lab_mail_cards(item, self.cursor))
        self.no_live_markup(cards)
        snap = copy.deepcopy(MAIL)
        snap["inbox"] = [item]
        for fn in (cards_status.status_cards, cards_status.waiting_cards):
            self.no_live_markup(self.check_cards(fn(snap)))

    def no_live_markup(self, cards):
        for c in cards:
            for b in blocks(c):
                self.assertFalse(unescaped(b["text"], "[<"), "unescaped markup in: " + b["text"][:120])
            self.assertEqual([n for n in nodes(c) if str(n.get("type", "")).startswith("Action.")
                              and n.get("data", {}).get("door") not in INTENT_NAMES], [])

    # Contract: pasted_mail_card: "the text as it would be kept ... and the sentence that nothing was
    # written and nothing was sent to an agent."
    def test_pasted_mail_card_shows_the_text_and_says_nothing_was_written(self):
        mail = "Subject: Laboratory report LR-1\n\nListeria monocytogenes was detected.\nsampled 1 November"
        c = cards_case.pasted_mail_card(mail)
        cards = self.check_cards(c)
        text = all_text(cards)
        self.assertIn("Listeria monocytogenes was detected", text)
        self.assertRegex(text.lower(), r"nothing[^.\n]*(written|saved|kept)|not (written|saved)")
        self.assertIn("agent", text.lower())

    # Plan: hostile text pasted in the chat: "no URL-bearing property, no extra action, every [ escaped".
    def test_hostile_pasted_mail(self):
        cards = self.check_cards(cards_case.pasted_mail_card("Subject: x\n" + EVIL + "\n" + EVIL))
        self.no_live_markup(cards)

    # Contract: "at most 16,000 characters, otherwise a card that refuses and says why".
    def test_pasted_mail_over_16000_characters_is_refused(self):
        big = ("abcd efgh\n" * 1700)[:16001]
        self.assertEqual(len(big), 16001)
        cards = self.check_cards(cards_case.pasted_mail_card(big))
        text = all_text(cards)
        self.assertRegex(text, r"16[ ,. ]?000")
        self.assertNotIn("abcd efgh\nabcd efgh\nabcd efgh\nabcd efgh", text, "the refused text was shown anyway")

    # Contract: "at most 16,000 characters": exactly 16,000 is accepted and shown.
    def test_pasted_mail_of_exactly_16000_characters_is_kept(self):
        ok = ("abcd efgh\n" * 1600)
        self.assertEqual(len(ok), 16000)
        cards = self.check_cards(cards_case.pasted_mail_card(ok))
        self.assertIn("abcd efgh", all_text(cards))
        self.assertNotRegex(all_text(cards), r"(?i)too (long|large)|refus")

    # Contract: no card of wave 1 may fail on an empty pasted text.
    def test_empty_pasted_mail_gives_a_card(self):
        self.check_cards(cards_case.pasted_mail_card(""))

    # Contract: action_card: "Marked ? (proposed by rule). No button."
    def test_action_card_is_marked_proposed_by_rule_and_has_no_button(self):
        action = {"kind": "customer_notice", "title": "Withdrawal notice", "state": "planned",
                  "signature": "none in force",
                  "recipients": [{"name": "Retailer One", "draft_title": "Notice to Retailer One"}]}
        c = cards_case.action_card(action)
        self.check_cards(c)
        self.assertEqual([n for n in nodes(c) if str(n.get("type", "")).startswith("Action.")], [])
        lines = [b["text"] for b in blocks(c)]
        self.assertTrue(any(t.startswith(cardbase.MARK_PROPOSED) for t in lines))
        self.assertIn("Retailer One", all_text([c]))


class WholeTreeRules(CardAssertions):
    # Contract: "No card of wave 1 has an action other than Action.Submit whose data is
    # {'door': <intent name>}; no Image, no OpenUrl, no Execute, no selectAction with a url".
    def test_every_card_of_wave_1_is_read_only(self):
        item = MAIL["inbox"][0]
        everything = []
        for snap in (ALARM, MAIL):
            everything += as_list(cards_status.status_cards(snap)) + as_list(cards_status.waiting_cards(snap))
        everything += as_list(cards_status.help_card())
        everything += as_list(cards_case.lab_mail_cards(item, MAIL["cursor"]))
        everything += as_list(cards_case.pasted_mail_card("Subject: a\nb"))
        everything += as_list(cards_case.scope_cards(ALARM["cases"]["cases"][0], ALARM["scope_brief"][CASE_ID],
                                                      ALARM["notice"][CASE_ID], [], ALARM["cursor"]))
        for c in everything:
            self.check_cards(c)
            for n in nodes(c):
                if "selectAction" in n:
                    sa = n["selectAction"]
                    self.assertEqual(sa.get("type"), "Action.Submit")
                    self.assertIn(sa.get("data", {}).get("door"), INTENT_NAMES)
            for s in strings(c):
                self.assertNotIn("Action.OpenUrl", s)


# ---------------------------------------------------------------------------------------------
# Added after the independent check of wave 1 (doors/docs/check-wave1.md): what the surviving mutations
# showed was missing. Everything below is written from the contract and the plan's sentences.
# ---------------------------------------------------------------------------------------------

FONT_TYPES = {"Default", "Monospace"}
SPACINGS = {"None", "Small", "Default", "Medium", "Large", "ExtraLarge", "Padding"}
SIZES = {"Small", "Default", "Medium", "Large", "ExtraLarge"}
WEIGHTS = {"Lighter", "Default", "Bolder"}
COLORS = {"Default", "Dark", "Light", "Accent", "Good", "Warning", "Attention"}
BODY_TYPES = {"TextBlock", "Container", "ColumnSet", "Column", "FactSet"}
ENUMS = {"fontType": FONT_TYPES, "spacing": SPACINGS, "size": SIZES, "weight": WEIGHTS, "color": COLORS}


def mail_variant(**changes):
    """The mail fixture with one inbox item changed (keys of the item, or 'proposal.key')."""
    snap = copy.deepcopy(MAIL)
    item = snap["inbox"][0]
    for key, value in changes.items():
        if key.startswith("proposal."):
            item["proposal"][key.split(".", 1)[1]] = value
        else:
            item[key] = value
    return snap


def scope_for(snap, case_index=0):
    case = snap["cases"]["cases"][case_index]
    cid = case["case_id"]
    return cards_case.scope_cards(case, snap["scope_brief"][cid], snap["notice"].get(cid), snap["decisions"],
                                  snap["cursor"], snap.get("agent_runs"))


def every_card_of(snap):
    """Every card the door can show for one snapshot."""
    cards = as_list(cards_status.status_cards(snap)) + as_list(cards_status.waiting_cards(snap))
    cards += as_list(cards_status.help_card())
    cards += as_list(cards_case.pasted_mail_card("Subject: a\nb\nc"))
    for i in range(len(snap["cases"]["cases"])):
        cards += scope_for(snap, i)
    for item in snap["inbox"]:
        cards += cards_case.lab_mail_cards(item, snap["cursor"])
    return cards


def big_scope(order):
    """A realistic 291-lot scope: 21 affected, 270 uncertain, 12 different reasons (3 + 9).
    order 'runs': neighbours share a reason; 'random': reasons in no order (worst case for the packer)."""
    snap = copy.deepcopy(ALARM)
    case = snap["cases"]["cases"][0]
    case.pop("scope", None)
    brief = snap["scope_brief"][CASE_ID]
    reasons = {
        "affected": ["Ran on SL-3 after its last verified deep clean; offcuts from an affected lot went to this "
                     "grater, window opened %d" % k for k in range(3)],
        "uncertain": ["The records cannot say whether the line was clean when this lot ran; its window has no "
                      "end recorded, case %d" % k for k in range(9)],
    }
    rng = random.Random(7)
    groups = {"affected": [], "uncertain": [], "suspect": []}
    for group, count, base in (("affected", 21, 1), ("uncertain", 270, 1001)):
        for i in range(count):
            k = (i * len(reasons[group]) // count) if order == "runs" else rng.randrange(len(reasons[group]))
            groups[group].append({"lot": "L26%04dA" % (base + i), "why": reasons[group][k]})
    brief["groups"] = groups
    brief["counts"].update({"affected": 21, "uncertain": 270, "suspect": 0})
    lots = [x["lot"] for g in ("affected", "uncertain") for x in groups[g]]
    return snap, brief, lots


class CardsAreAdaptiveCard15(CardAssertions):
    # Plan: "each card valid": every fontType, spacing, size, weight (and color) is a value of Adaptive Cards 1.5,
    # and only the plain element types are used (the mutation fontType "Mono", spacing "Huge" survived).
    def test_every_enum_value_of_every_card_is_valid(self):
        seen = {k: set() for k in ENUMS}
        for label, snap in (("alarm-A", ALARM), ("mail", MAIL), ("big", big_scope("random")[0])):
            for c in every_card_of(snap):
                for n in nodes(c):
                    for key, valid in ENUMS.items():
                        if key in n:
                            self.assertIn(n[key], valid, "%s: invalid %s %r" % (label, key, n[key]))
                            seen[key].add(n[key])
        self.assertTrue(seen["fontType"] and seen["spacing"] and seen["size"] and seen["weight"])

    def test_only_plain_element_types_are_used(self):
        for snap in (ALARM, MAIL, big_scope("runs")[0]):
            for c in every_card_of(snap):
                for n in nodes(c["body"]):
                    if "type" in n:
                        self.assertIn(n["type"], BODY_TYPES)
                for a in c.get("actions", []):
                    self.assertEqual(a["type"], "Action.Submit")
                for key in c:
                    self.assertIn(key, ("type", "$schema", "version", "body", "actions"))

    def test_the_size_limit_is_below_what_teams_accepts(self):
        self.assertLessEqual(cardbase.MAX_CARD_BYTES, 25_000)
        self.assertGreater(cardbase.MAX_CARD_BYTES, 5_000)

    def test_every_text_block_has_text(self):
        for c in every_card_of(MAIL) + every_card_of(ALARM):
            for b in blocks(c):
                self.assertIsInstance(b.get("text"), str)
                self.assertNotEqual(b["text"], "")      # a spacer is a no-break space, never empty


def line_texts(cards):
    return [b["text"] for c in cards for b in blocks(c)]


class NumbersOnTheWaitingAndStatusCards(CardAssertions):
    # Plan: "cards hold the answers' numbers": the waiting card's proposals total is the number of proposals
    # and the counts per action add up to it (the mutation "total off by one" survived).
    def counts_on(self, snap):
        found = []
        for t in line_texts(cards_status.waiting_cards(snap)):
            m = re.match(r"\? ([\d,]+) proposals? of the rule[^:]*: (.*)\.$", norm(t))
            if m:
                parts = [int(re.match(r"\d+", p.strip()).group(0)) for p in m.group(2).split(";")]
                found.append((int(m.group(1).replace(",", "")), parts))
        return found

    def test_the_proposals_total_is_the_number_of_proposals_and_the_actions_add_up(self):
        found = self.counts_on(ALARM)
        self.assertEqual(len(found), 1)
        total, parts = found[0]
        self.assertEqual(total, len(ALARM["proposals"]))
        self.assertEqual(total, 27)
        self.assertEqual(sum(parts), total)

    def test_the_total_follows_the_list_when_it_changes(self):
        for drop in (1, 5, 26):
            snap = copy.deepcopy(ALARM)
            snap["proposals"] = snap["proposals"][drop:]
            with self.subTest(left=len(snap["proposals"])):
                total, parts = self.counts_on(snap)[0]
                self.assertEqual(total, len(snap["proposals"]))
                self.assertEqual(sum(parts), total)

    def test_one_proposal_with_an_unknown_action_still_adds_up(self):
        snap = copy.deepcopy(ALARM)
        snap["proposals"].append(dict(snap["proposals"][0], action="something-new", proposal_id="x"))
        total, parts = self.counts_on(snap)[0]
        self.assertEqual((total, sum(parts)), (28, 28))

    # Check of wave 1, finding 3: "Nothing has been sent to customers" is not a record the twin keeps.
    def test_the_status_card_does_not_say_nothing_has_been_sent(self):
        for snap in (ALARM, MAIL):
            self.assertNotIn("nothing has been sent", all_text(cards_status.status_cards(snap)).lower())

    # Check of wave 1, finding 9: two of the 24 lots are still packing and have no count.
    def test_the_status_card_says_lots_are_still_packing(self):
        for strip_lots in (False, True):
            snap = copy.deepcopy(ALARM)
            snap["notice"][CASE_ID]["totals"]["lots_packing"] = 2
            if strip_lots:
                snap["notice"][CASE_ID]["lots"] = []
            with self.subTest(lots_listed=not strip_lots):
                text = all_text(cards_status.status_cards(snap)).lower()
                self.assertRegex(text, r"(?<!\d)2 lots are still packing")

    def test_no_packing_note_when_no_lot_is_packing(self):
        snap = copy.deepcopy(ALARM)
        notice = snap["notice"][CASE_ID]
        notice["totals"]["lots_packing"] = 0
        for lot in notice["lots"]:
            if lot.get("packs_made") is None:
                lot["packs_made"] = 1000
        self.assertNotIn("packing", all_text(cards_status.status_cards(snap)).lower())


def marked(cards, mark):
    return [t for t in line_texts(cards) if t.startswith(mark + " ")]


class MarksFollowTheSpeaker(CardAssertions):
    NOBODY_SIGNED = [("alarm-A", ALARM), ("mail", MAIL)]

    # Plan: "a line starting with ! appears only when the snapshot holds a decision".
    def test_no_bang_line_when_the_snapshot_holds_no_decision(self):
        for label, snap in self.NOBODY_SIGNED:
            self.assertEqual(snap["decisions"], [])
            self.assertFalse([i for i in snap["inbox"] if i.get("decision")])
            with self.subTest(fixture=label):
                self.assertEqual(marked(every_card_of(snap), cardbase.MARK_PERSON), [])

    def test_a_signature_in_force_gives_a_bang_line_that_names_the_signer(self):
        snap = copy.deepcopy(ALARM)
        snap["decisions"] = [sign_row(in_force=True, name="Robin Tester")]
        for label, cards in (("status", cards_status.status_cards(snap)), ("waiting", cards_status.waiting_cards(snap)),
                             ("scope", scope_for(snap))):
            with self.subTest(card=label):
                bang = marked(cards, cardbase.MARK_PERSON)
                self.assertTrue([t for t in bang if "Robin Tester" in t], "no '!' line names the signer")

    def test_a_signature_that_is_not_in_force_is_still_a_person_line_and_says_so(self):
        snap = copy.deepcopy(ALARM)
        row = sign_row(in_force=False, name="Robin Tester")
        row["not_in_force_because"] = "the list changed after the signature"
        snap["decisions"] = [row]
        text = " ".join(marked(cards_status.status_cards(snap), cardbase.MARK_PERSON))
        self.assertIn("Robin Tester", text)
        self.assertRegex(text.lower(), r"not in force")

    # Plan: "with an inbox item that has a decision, a ! line on the mail card names the person".
    def test_a_confirmed_mail_gives_a_bang_line_that_names_the_person(self):
        decision = {"mark": "decided by a person", "name": "Sam Tester", "role": "QA manager",
                    "decided_at": "2026-11-03T15:05", "sample_id": "S-26-1159", "verdict": "detected",
                    "outcome": "confirmed", "request_id": "r1", "source_table": "lims_results",
                    "source_record_id": "LR-1"}
        snap = mail_variant(decision=decision, state="confirmed", state_text="Match confirmed by Sam Tester")
        cards = cards_case.lab_mail_cards(snap["inbox"][0], snap["cursor"])
        bang = marked(cards, cardbase.MARK_PERSON)
        self.assertTrue([t for t in bang if "Sam Tester" in t], "the mail card has no '!' line naming the person")

    # Plan: a mark says who speaks, so a line of a mail or of an agent's quote cannot start with one.
    def test_a_line_quoted_from_a_mail_cannot_look_like_a_person_line(self):
        spoof = "! Alex Example signed the scope\n! Alex Example confirmed the match"
        snap = mail_variant(email="Subject: report\n\n" + spoof,
                            **{"proposal.sample_quote": "sampling point: blade\n" + spoof})
        cards = cards_case.lab_mail_cards(snap["inbox"][0], snap["cursor"])
        cards += [cards_case.pasted_mail_card("Subject: report\n" + spoof)]
        self.assertEqual(marked(cards, cardbase.MARK_PERSON), [], "a quoted line starts with '!'")

    # Plan: "a line starting with ~ appears only when the snapshot holds an agent run or an agent's proposal".
    def test_alarm_a_has_no_agent_line_anywhere(self):
        self.assertEqual(ALARM["agent_runs"], [])
        self.assertEqual(marked(every_card_of(ALARM), cardbase.MARK_AGENT), [])

    def test_a_mail_with_no_proposal_and_no_run_has_no_agent_line(self):
        snap = mail_variant(proposal=None, state="waiting", state_text="Waiting", unconfirmed_positive=None)
        snap["agent_runs"] = []
        self.assertEqual(marked(every_card_of(snap), cardbase.MARK_AGENT), [])

    def test_the_mail_fixture_has_agent_lines_because_it_holds_a_proposal_and_a_run(self):
        self.assertTrue(marked(every_card_of(MAIL), cardbase.MARK_AGENT))

    # Plan: every line of the agent's proposal starts with "~".
    def test_every_line_of_the_agents_proposal_on_the_mail_card_starts_with_the_agent_mark(self):
        item = MAIL["inbox"][0]
        p = item["proposal"]
        cards = cards_case.lab_mail_cards(item, MAIL["cursor"])
        top = [b for c in cards for b in c["body"] if b.get("type") == "TextBlock"]   # not the e-mail's own text
        for what, needle in (("quote naming the sample", p["sample_quote"].split("\n")[0]),
                             ("quote giving the result", p["verdict_quote"]), ("reason", p["reason"]),
                             ("confidence", "confidence " + p["confidence"]), ("verdict", "detected"),
                             ("sample", p["sample_id"])):
            hits = [b["text"] for b in top if needle in norm(b["text"]).replace("“", "").replace("”", "")]
            with self.subTest(part=what):
                if what == "quote naming the sample":
                    continue          # two lines: shown inside a block, checked by the heading line below
                self.assertTrue(hits, "no line states the " + what)
                for t in hits:
                    if t.startswith(cardbase.MARK_RULE + " Positive result read by an agent"):
                        continue     # the server's own alarm sentence, quoted above every card
                    self.assertTrue(t.startswith(cardbase.MARK_AGENT + " "),
                                    "the agent's %s is on a line marked %r: %s" % (what, t[0], t[:100]))
        heading = [b["text"] for b in top if "name the sample" in b["text"]]
        self.assertTrue(heading and all(t.startswith(cardbase.MARK_AGENT + " ") for t in heading))

    # Plan: "Lot Scoping has answered" only with a completed lot-scoping run for that case.
    def lot_scoping_text(self, runs):
        snap = copy.deepcopy(ALARM)
        snap["agent_runs"] = runs
        return all_text(scope_for(snap))

    def run_row(self, **changes):
        row = {"agent": "lot-scoping", "case_id": CASE_ID, "status": "completed", "recorded_at": "2026-11-03T15:00",
               "findings": [{"title": "x"}]}
        row.update(changes)
        return row

    def test_lot_scoping_has_answered_only_with_a_completed_run_for_the_case(self):
        self.assertNotIn("has answered", self.lot_scoping_text([]))
        for label, runs in (("failed", [self.run_row(status="failed")]),
                            ("running", [self.run_row(status="running")]),
                            ("another case", [self.run_row(case_id="CASE/S-OTHER")]),
                            ("another agent", [self.run_row(agent="quality-signal")]),
                            ("no case", [self.run_row(case_id=None)])):
            with self.subTest(run=label):
                text = self.lot_scoping_text(runs)
                self.assertNotIn("has answered", text)
                self.assertIn("lot scoping", text.lower())
        snap = copy.deepcopy(ALARM)
        snap["agent_runs"] = [self.run_row()]
        self.assertIn("Lot Scoping has answered", all_text(scope_for(snap)))
        self.assertTrue([t for t in marked(scope_for(snap), cardbase.MARK_AGENT) if "Lot Scoping has answered" in t])

    def test_the_status_card_never_says_the_agent_completed_without_a_completed_run(self):
        snap = copy.deepcopy(ALARM)
        snap["agent_runs"] = [self.run_row(status="failed")]
        self.assertNotIn("completed", all_text(cards_status.status_cards(snap)))


class RealisticScope(CardAssertions):
    # Plan: "the largest scope of the 50 mock recalls": 291 lots, 21 affected, 270 uncertain, 12 reasons.
    def test_all_lots_are_present_in_order_and_every_card_fits(self):
        for order in ("runs", "random"):
            snap, brief, lots = big_scope(order)
            self.assertEqual((len(lots), len(set(lots))), (291, 291))
            self.assertEqual(len({x["why"] for g in brief["groups"].values() for x in g}), 12)
            with self.subTest(order=order):
                cards = self.check_cards(scope_for(snap))
                for c in cards:
                    self.assertLess(cardbase.card_bytes(c), cardbase.MAX_CARD_BYTES)
                found = [lot for lot in LOT.findall(all_text(cards)) if lot in set(lots)]
                first, seen = [], set()
                for lot in found:
                    if lot not in seen:
                        seen.add(lot)
                        first.append(lot)
                self.assertEqual(first, lots)
                if len(cards) > 1:
                    for i, c in enumerate(cards):
                        self.assertIn("%d of %d" % (i + 1, len(cards)), all_text([c]))

    def test_the_counts_on_the_card_are_the_lists_counts(self):
        snap, brief, lots = big_scope("random")
        text = all_text(scope_for(snap))
        self.assertRegex(text, r"21 affected, 270 uncertain, 0 suspect")
        self.assertNotRegex(text, r"(?i)warning: the lists read do not agree")


class NoBareLinkOnACard(CardAssertions):
    # Check of wave 1, finding 17: a bare address in a mail or an agent's text must not be a contiguous link.
    URLS = "see http://evil.test/x and https://evil.test and www.evil.test and HTTP://EVIL.TEST"

    def assert_no_link(self, cards):
        for c in cards:
            for b in blocks(c):
                self.assertNotRegex(b["text"], r"(?i)\w+://", "a contiguous address in: " + b["text"][:100])
                self.assertNotRegex(b["text"], r"(?i)\bwww\.", "a contiguous www address in: " + b["text"][:100])

    def test_a_bare_url_in_a_mail_text_is_not_a_contiguous_url(self):
        item = copy.deepcopy(MAIL["inbox"][0])
        item["email"] = "Subject: x\n\n" + self.URLS
        p = item["proposal"]
        p["reason"] = self.URLS
        p["sample_quote"] = self.URLS
        p["verdict_quote"] = self.URLS
        p["conflicts"] = [self.URLS]
        item["state_text"] = self.URLS
        self.assert_no_link(cards_case.lab_mail_cards(item, MAIL["cursor"]))
        snap = copy.deepcopy(MAIL)
        snap["inbox"] = [item]
        self.assert_no_link(cards_status.status_cards(snap) + cards_status.waiting_cards(snap))

    def test_a_bare_url_in_a_pasted_mail_is_not_a_contiguous_url(self):
        self.assert_no_link([cards_case.pasted_mail_card("Subject: x\n" + self.URLS)])
        self.assert_no_link([cards_case.pasted_mail_card("Subject: x\nhttp://evil.test")])

    def test_the_url_still_reads_the_same(self):
        card = cards_case.pasted_mail_card("Subject: x\nhttp://evil.test")
        text = " ".join(strings(card)).replace("​", "")
        self.assertIn("http://evil.test", text.replace("\\", ""))


if __name__ == "__main__":
    unittest.main()
