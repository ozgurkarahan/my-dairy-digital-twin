"""Tests of doors/agent/who.py, written from the plan's sentence, not from the code's details:

  "The door answers only the owner's Entra account, told by its Entra object id and tenant id,
   never by a name or an address."

Standard library only; no SDK, no network.
"""
import copy
import unittest

from doors.agent import who

TENANT = "11111111-2222-3333-4444-555555555555"
OWNER = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
OTHER_PERSON = "99999999-8888-7777-6666-555555555555"
OTHER_TENANT = "00000000-1111-2222-3333-444444444444"
OWNER_NAME = "Ozgur Karahan"
OWNER_ADDRESS = "ozgur@example.com"

ALLOWED = who.Allowed(TENANT, OWNER, "QA manager")


def teams_message(object_id=OWNER, tenant=TENANT, text="status", name=OWNER_NAME, address=OWNER_ADDRESS):
    frm = {"id": "29:" + address, "name": name}
    if object_id is not None:
        frm["aadObjectId"] = object_id
    return {"type": "message", "text": text, "channelId": "msteams", "from": frm,
            "conversation": {"id": "19:abc", "tenantId": tenant},
            "channelData": {"tenant": {"id": tenant}}}


# Learn's sample mail notification, as spike-mail.md records it: from.id is an address, there is no
# aadObjectId anywhere, the entities carry productInfo "email" and the emailNotification.
LEARN_MAIL = {
    "id": "m1", "channelId": "agents", "serviceUrl": "http://localhost:56160/_connector",
    "recipient": {"id": "agent-1", "name": "Test Bot"},
    "conversation": {"id": "c1", "conversationType": "personal", "tenantId": TENANT},
    "from": {"id": OWNER_ADDRESS, "name": OWNER_NAME, "role": "user"},
    "type": "message", "name": "emailNotification", "locale": "en-US",
    "channelData": {"tenant": {"id": TENANT}},
    "entities": [{"type": "clientInfo", "locale": "en-US"},
                 {"type": "productInfo", "id": "email"},
                 {"type": "emailNotification", "id": "e1", "conversationId": "c1", "htmlBody": "<body>x</body>"}],
}


class DecideTests(unittest.TestCase):
    def setUp(self):
        who.reset_counts()

    def test_the_owner_is_accepted(self):
        v = who.decide(teams_message(), ALLOWED)
        self.assertTrue(v.ok)
        self.assertEqual(who.counts(), {})

    def test_ids_in_another_letter_case_are_accepted(self):
        for obj, ten in ((OWNER.upper(), TENANT), (OWNER, TENANT.upper()), (OWNER.upper(), TENANT.upper())):
            self.assertTrue(who.decide(teams_message(obj, ten), ALLOWED).ok, (obj, ten))
        upper_allowed = who.Allowed(TENANT.upper(), OWNER.upper(), "QA manager")
        self.assertTrue(who.decide(teams_message(), upper_allowed).ok)

    def test_the_owners_name_and_address_on_another_object_id_is_refused(self):
        v = who.decide(teams_message(object_id=OTHER_PERSON, name=OWNER_NAME, address=OWNER_ADDRESS), ALLOWED)
        self.assertFalse(v.ok)
        self.assertEqual(v.reason, who.OTHER_PERSON)

    def test_a_name_or_address_never_replaces_the_object_id(self):
        # The owner's address, and even the owner's object id written in from.id, with no aadObjectId.
        a = teams_message(object_id=None)
        self.assertFalse(who.decide(a, ALLOWED).ok)
        a["from"]["id"] = OWNER                  # from.id is not the object id
        self.assertFalse(who.decide(a, ALLOWED).ok)
        a["from"]["name"] = OWNER
        self.assertFalse(who.decide(a, ALLOWED).ok)
        b = teams_message(object_id=OTHER_PERSON)
        b["from"]["id"] = OWNER                  # the owner's id in the wrong field, another in the right one
        self.assertFalse(who.decide(b, ALLOWED).ok)

    def test_object_id_in_another_field_is_not_read(self):
        a = teams_message(object_id=None)
        a["from"]["objectId"] = OWNER
        a["channelData"]["aadObjectId"] = OWNER
        a["recipient"] = {"id": "x", "aadObjectId": OWNER}
        self.assertFalse(who.decide(a, ALLOWED).ok)

    def test_another_tenant_is_refused_even_with_the_owners_object_id(self):
        v = who.decide(teams_message(OWNER, OTHER_TENANT), ALLOWED)
        self.assertFalse(v.ok)
        self.assertEqual(v.reason, who.OTHER_TENANT)

    def test_no_object_id_is_refused(self):
        v = who.decide(teams_message(object_id=None), ALLOWED)
        self.assertFalse(v.ok)
        self.assertEqual(v.reason, who.NO_OBJECT_ID)

    def test_no_tenant_is_refused(self):
        a = teams_message()
        del a["conversation"]["tenantId"]
        del a["channelData"]
        v = who.decide(a, ALLOWED)
        self.assertFalse(v.ok)
        self.assertEqual(v.reason, who.NO_TENANT)

    def test_the_two_tenant_fields_must_agree(self):
        a = teams_message()
        a["conversation"]["tenantId"] = OTHER_TENANT      # channelData says the owner's tenant
        v = who.decide(a, ALLOWED)
        self.assertFalse(v.ok)
        self.assertEqual(v.reason, who.TENANTS_DISAGREE)
        b = teams_message()
        b["channelData"]["tenant"]["id"] = OTHER_TENANT   # and the other way round
        self.assertFalse(who.decide(b, ALLOWED).ok)

    def test_only_one_tenant_field_is_enough_if_it_is_the_owners(self):
        a = teams_message()
        del a["conversation"]["tenantId"]
        self.assertTrue(who.decide(a, ALLOWED).ok)

    def test_ids_that_are_not_guids_are_refused(self):
        for bad in ("", " ", OWNER + "\n", " " + OWNER, "{" + OWNER + "}", OWNER[:-1], OWNER + "0",
                    "ozgur@example.com", 12345, ["x"], {"a": 1}, True):
            self.assertFalse(who.decide(teams_message(object_id=bad), ALLOWED).ok, repr(bad))
            self.assertFalse(who.decide(teams_message(tenant=bad), ALLOWED).ok, repr(bad))

    def test_anything_that_is_not_an_activity_is_refused(self):
        for bad in (None, "text", 5, [], [teams_message()], b"{}"):
            v = who.decide(bad, ALLOWED)
            self.assertFalse(v.ok, repr(bad))
            self.assertEqual(v.reason, who.NOT_A_DICT)

    def test_odd_shapes_never_raise_and_are_refused(self):
        for a in ({}, {"from": "x"}, {"from": None, "conversation": []}, {"from": {"aadObjectId": OWNER}},
                  {"from": {"aadObjectId": OWNER}, "channelData": {"tenant": "x"}, "conversation": 5},
                  {"entities": "x", "from": {"aadObjectId": OWNER}}):
            self.assertFalse(who.decide(a, ALLOWED).ok, repr(a))

    def test_every_kind_of_activity_is_decided_the_same_way(self):
        click = teams_message(text="")
        click["value"] = {"door": "status"}
        invoke = {"type": "invoke", "name": "adaptiveCard/action", "from": {"aadObjectId": OTHER_PERSON},
                  "conversation": {"tenantId": TENANT}, "channelData": {"tenant": {"id": TENANT}}}
        self.assertFalse(who.decide(invoke, ALLOWED).ok)
        invoke["from"]["aadObjectId"] = OWNER
        self.assertTrue(who.decide(invoke, ALLOWED).ok)
        c = who.decide(click, ALLOWED)
        self.assertTrue(c.ok)
        self.assertEqual(who.sender_of(click).kind, who.CARD_CLICK)

    def test_the_input_is_not_changed(self):
        a = teams_message()
        before = copy.deepcopy(a)
        who.decide(a, ALLOWED)
        self.assertEqual(a, before)


class MailTests(unittest.TestCase):
    def setUp(self):
        who.reset_counts()

    def test_learns_sample_mail_is_refused_with_its_own_reason(self):
        v = who.decide(copy.deepcopy(LEARN_MAIL), ALLOWED)
        self.assertFalse(v.ok)
        self.assertEqual(v.reason, who.MAIL_NO_OBJECT_ID)
        self.assertNotEqual(who.MAIL_NO_OBJECT_ID, who.NO_OBJECT_ID)
        self.assertEqual(who.sender_of(LEARN_MAIL).kind, who.MAIL)

    def test_a_mail_is_recognised_by_name_entity_or_product(self):
        base = {"type": "message", "from": {"id": OWNER_ADDRESS}}
        for extra in ({"name": "emailNotification"},
                      {"entities": [{"type": "emailNotification"}]},
                      {"entities": [{"type": "productInfo", "id": "email"}]}):
            a = dict(base, **extra)
            self.assertEqual(who.sender_of(a).kind, who.MAIL, extra)
            self.assertEqual(who.decide(a, ALLOWED).reason, who.MAIL_NO_OBJECT_ID, extra)

    def test_a_mail_with_the_owners_address_but_no_object_id_is_refused(self):
        a = copy.deepcopy(LEARN_MAIL)
        a["from"]["id"] = OWNER_ADDRESS
        a["from"]["name"] = OWNER_NAME
        self.assertFalse(who.decide(a, ALLOWED).ok)

    def test_a_mail_from_the_owner_with_his_object_id_is_decided_like_a_message(self):
        a = copy.deepcopy(LEARN_MAIL)
        a["from"]["aadObjectId"] = OWNER
        self.assertTrue(who.decide(a, ALLOWED).ok)
        a["from"]["aadObjectId"] = OTHER_PERSON
        self.assertEqual(who.decide(a, ALLOWED).reason, who.OTHER_PERSON)


class CountTests(unittest.TestCase):
    def setUp(self):
        who.reset_counts()

    def test_drops_are_counted_by_reason(self):
        who.decide(teams_message(object_id=OTHER_PERSON), ALLOWED)
        who.decide(teams_message(object_id=OTHER_PERSON), ALLOWED)
        who.decide(teams_message(OWNER, OTHER_TENANT), ALLOWED)
        who.decide(copy.deepcopy(LEARN_MAIL), ALLOWED)
        who.decide(teams_message(object_id=None), ALLOWED)
        who.decide("nope", ALLOWED)
        who.decide(teams_message(), ALLOWED)                  # accepted: not counted
        self.assertEqual(who.counts(), {who.OTHER_PERSON: 2, who.OTHER_TENANT: 1, who.MAIL_NO_OBJECT_ID: 1,
                                        who.NO_OBJECT_ID: 1, who.NOT_A_DICT: 1})

    def test_counts_hold_only_figures_no_personal_data(self):
        who.decide(teams_message(object_id=OTHER_PERSON, name="Zed Secret", address="zed@elsewhere.example"),
                   ALLOWED)
        text = repr(who.counts())
        for word in ("Zed", "elsewhere", OTHER_PERSON):
            self.assertNotIn(word, text)

    def test_reset_clears_and_counts_returns_a_copy(self):
        who.decide(teams_message(object_id=None), ALLOWED)
        c = who.counts()
        c.clear()
        self.assertEqual(sum(who.counts().values()), 1)
        who.reset_counts()
        self.assertEqual(who.counts(), {})


class LogLineTests(unittest.TestCase):
    def test_a_log_line_has_no_message_text_and_is_short(self):
        a = teams_message(object_id=OTHER_PERSON, text="SECRET MESSAGE TEXT", name="N" * 200)
        line = who.log_line(a, who.decide(a, ALLOWED))
        self.assertNotIn("SECRET MESSAGE TEXT", line)
        self.assertLess(len(line), 200)
        self.assertIn("dropped", line)

    def test_a_log_line_has_no_control_characters(self):
        a = teams_message(name="bad\x1b[31m\nname")
        line = who.log_line(a, who.Verdict(False, "x"))
        self.assertTrue(all(ch.isprintable() for ch in line), repr(line))


class AllowedTests(unittest.TestCase):
    def env(self, **kw):
        base = {who.ENV_TENANT: TENANT, who.ENV_OBJECT_ID: OWNER}
        base.update(kw)
        return base

    def test_the_ids_come_from_the_environment_in_lower_case(self):
        a = who.Allowed.from_env(self.env(**{who.ENV_OBJECT_ID: OWNER.upper()}))
        self.assertEqual((a.tenant_id, a.object_id, a.role), (TENANT, OWNER, "QA manager"))

    def test_the_role_can_be_set_and_is_tidied(self):
        a = who.Allowed.from_env(self.env(**{who.ENV_ROLE: "  Plant   manager "}))
        self.assertEqual(a.role, "Plant manager")

    def test_a_missing_or_bad_id_is_refused_with_a_sentence_and_no_default(self):
        for name in (who.ENV_TENANT, who.ENV_OBJECT_ID):
            for value in (None, "", "  ", "not-a-guid", OWNER + "x", "ozgur@example.com"):
                env = self.env()
                if value is None:
                    del env[name]
                else:
                    env[name] = value
                with self.assertRaises(ValueError) as cm:
                    who.Allowed.from_env(env)
                self.assertIn(name, str(cm.exception))
        with self.assertRaises(ValueError):
            who.Allowed.from_env({})

    def test_a_name_or_address_setting_is_not_an_identity(self):
        # An address given where the object id belongs is refused: the door has no name-based mode.
        with self.assertRaises(ValueError):
            who.Allowed.from_env(self.env(**{who.ENV_OBJECT_ID: OWNER_ADDRESS}))

    def test_role_of_gives_the_role_only_to_the_owner(self):
        self.assertEqual(who.role_of(OWNER.upper(), ALLOWED), "QA manager")
        self.assertIsNone(who.role_of(OTHER_PERSON, ALLOWED))
        self.assertIsNone(who.role_of(None, ALLOWED))
        self.assertIsNone(who.role_of(OWNER_ADDRESS, ALLOWED))


if __name__ == "__main__":
    unittest.main()


class OneToOneWithoutType(unittest.TestCase):
    """Seen on 19 Nov 2026: a later message of a chat with the agent user has no conversationType."""
    TWO = "19:22222222-3333-4444-5555-666666666666_11111111-2222-3333-4444-555555555555@unq.gbl.spaces"

    def test_two_party_chat_id_is_accepted(self):
        self.assertTrue(who.one_to_one({"conversation": {"id": self.TWO}}).ok)

    def test_group_flag_still_refuses(self):
        self.assertFalse(who.one_to_one({"conversation": {"id": self.TWO, "isGroup": True}}).ok)

    def test_group_chat_id_is_refused(self):
        self.assertFalse(who.one_to_one({"conversation": {"id": "19:abc@thread.v2"}}).ok)

    def test_another_type_is_refused(self):
        self.assertFalse(who.one_to_one({"conversation": {"id": self.TWO, "conversationType": "groupChat"}}).ok)
