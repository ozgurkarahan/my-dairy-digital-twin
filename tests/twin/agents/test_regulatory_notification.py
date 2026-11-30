"""The Regulatory Notification agent without a model and without a server.

The tool answers below are written by hand in the shape TWIN-API.md documents for `scope&brief=1`,
`cases`, `notice` and `decisions`; the signed scope (`action` "sign_scope") follows the contract of
regulatory_notification.SIGN_* (the signature is being built in parallel). Synthetic data only.
The answers of "the agent" are written here, right ones and wrong ones.

Run from the repository root:
    python -B tests/twin/agents/test_regulatory_notification.py
"""
import copy
import json
from pathlib import Path
import sys
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402
if str(_support.ROOT) not in sys.path:
    sys.path.insert(0, str(_support.ROOT))

from agents.twin_agents import regulatory_notification as rn, supervisor as sv  # noqa: E402

AT = "2026-11-03T15:00"
CASE = "CASE/S-26-1159"
SNAP = "2026-11-03T15:00"
PROMPT = rn.build_prompt("rn-dev", AT, CASE, "S-26-1159")
SUBJECT = {"case_id": CASE, "prompt": PROMPT}
RETAILER, WHOLESALER = "9521002000108", "9521002000115"
BARCODE, LOT, BEST_BEFORE = "9521001100151", "L263023A", "2026-12-09"
PRODUCT = "Sliced semi-hard cheese, 150 g pack"


def envelope(data):
    return json.dumps({"synthetic": True, "run": "rn-dev", "as_of": AT, "data": data})


SCOPE = envelope({"brief": True, "as_of": AT, "counts": {"affected": 20, "uncertain": 4},
                  "trigger": {"sample": "S-26-1159", "report": "REP/S-26-1159/v1", "equipment": "SL-3",
                              "lot": None, "site": "blade", "zone": 1, "t_taken": "2026-11-01T10:30",
                              "t_recorded": "2026-11-03T09:16", "result": "detected"},
                  "groups": {"affected": [{"lot": LOT, "why": "ran on SL-3 in the window"}],
                             "uncertain": [], "suspect": []}})
# twin_results with sample=S-26-1159: the lab report; its result_text names the organism (B).
REPORT = envelope([{"report_id": "REP/S-26-1159", "version": 1, "kind": "swab_result", "value": "detected",
                    "result": "detected", "t_event": "2026-11-01T10:30", "t_recorded": "2026-11-03T09:16",
                    "detail": {"sample": "S-26-1159", "site": "blade", "zone": 1,
                               "result_text": "L. monocytogenes: detected per sponge"},
                    "source_table": "lims_results", "source_record_id": "REP/S-26-1159/v1"}])
# twin_proposals: an open confirm-hold proposal means the lot is under the automatic own-stock hold (F).
PROPOSALS = envelope([{"proposal_id": CASE + "/confirm-hold/L263053A/2026-11-03T09:16/1", "case_id": CASE,
                       "action": "confirm-hold", "target": "L263053A", "proposed_at": "2026-11-03T09:16",
                       "retired_at": None, "reason": "Confirm the automatic own-stock hold."},
                      {"proposal_id": CASE + "/confirm-hold/L263054A/2026-11-03T09:16/1", "case_id": CASE,
                       "action": "confirm-hold", "target": "L263054A", "proposed_at": "2026-11-03T09:16",
                       "retired_at": None, "reason": "Confirm the automatic own-stock hold."}])


def customer(gln, name, lots=(LOT,)):
    return {"customer_gln": gln, "name": name, "channel": "retailer", "town": "Køge", "place_id": "dc",
            "lots": list(lots), "deliveries": 5, "packs": 60720, "cases": 3036, "pallets": 54,
            "trucks": [{"truck_id": "TR-26303-r-01", "lines": [
                {"lot_id": LOT, "packs": 18920, "pallets": 16, "pallet_first": "P122286",
                 "pallet_last": "P122301", "pallet_ids": ["P122286", "P122287"]}]}],
            "source_table": "erp_customers", "source_record_id": gln}


NOTICE = envelope({"calculated": True, "sent": False, "gaps": [],
                   "lots": [{"lot_id": LOT, "material_no": "30000150", "product": PRODUCT, "pack_g": 150,
                             "barcode": BARCODE, "best_before": BEST_BEFORE, "state": "packed",
                             "packs_made": 31520, "source_table": "mes_pack_runs", "source_record_id": LOT}],
                   "products": [{"material_no": "30000150", "product": PRODUCT, "pack_g": 150, "barcode": BARCODE,
                                 "lots": [{"lot_id": LOT, "best_before": BEST_BEFORE}]}],
                   "customers": [customer(RETAILER, "Retailer distribution centre"),
                                 customer(WHOLESALER, "Wholesaler")],
                   "totals": {"lots": 24, "customers": 9, "packs_despatched": 379280, "packs_in_cold_store": 37860,
                              "packs_on_trucks": 18800, "packs_at_customers": 360480, "difference": 0}})


def signed(step, case=CASE, request="sign-1", in_force=True, why=None):
    """A sign_scope row as the server's decisions read gives it (backend/TWIN-API.md)."""
    row = {"request_id": request, "proposal_id": None, "action": rn.SIGN_ACTION, rn.SIGN_CASE: case,
           rn.SIGN_STEP: step, rn.SIGN_VERSION: SNAP, rn.SIGN_NAME: "Alex Example",
           rn.SIGN_ROLE: "QA director", rn.SIGN_TIME: "2026-11-03T15:00",
           "source_table": "ledger.snapshots", "source_record_id": CASE + "@" + SNAP + "#0123456789abcdef",
           "lots_signed": {"affected": 20, "uncertain": 4, "suspect": 0}, rn.SIGN_IN_FORCE: in_force}
    if not in_force:
        row["not_in_force_because"] = why or "the list of lots changed at 2026-11-03T15:00"
    return row


HOLD_DECISION = {"request_id": "confirm-1", "proposal_id": None, "action": "confirm-hold", "target": "L263053A",
                 "name": "Alex Example", "role": "QA director", "decided_at": "2026-11-03T14:00",
                 "source_table": "erp_stock_status", "source_record_id": "ACTION/confirm-1"}

S_SCOPE, S_REPORT, S_NOTICE, S_UNSIGNED, S_RECALL, S_WITHDRAWAL, S_OTHER_CASE, S_PROPOSALS = 1, 2, 3, 4, 5, 6, 7, 8
CALLS = [
    {"seq": 1, "tool": "twin_scope", "args": {"trigger": "S-26-1159", "brief": "1"}, "answer": SCOPE},
    {"seq": 2, "tool": "twin_results", "args": {"sample": "S-26-1159"}, "answer": REPORT},
    {"seq": 3, "tool": "twin_notice", "args": {"lots": LOT}, "answer": NOTICE},
    {"seq": 4, "tool": "twin_decisions", "args": {}, "answer": envelope([HOLD_DECISION])},
    {"seq": 5, "tool": "twin_decisions", "args": {}, "answer": envelope([HOLD_DECISION, signed("recall")])},
    {"seq": 6, "tool": "twin_decisions", "args": {}, "answer": envelope([signed("withdrawal", request="sign-2")])},
    {"seq": 7, "tool": "twin_decisions", "args": {},
     "answer": envelope([signed("recall", case="CASE/S-26-1164", request="sign-3")])},
    {"seq": 8, "tool": "twin_proposals", "args": {}, "answer": PROPOSALS},
]


def ev(seq, record_id, shows, tool=None):
    return {"seq": seq, "tool": tool or CALLS[seq - 1]["tool"], "record_id": record_id, "shows": shows}


SIGN_EV = {S_RECALL: ev(S_RECALL, "sign-1", "the scope is signed, step recall"),
           S_WITHDRAWAL: ev(S_WITHDRAWAL, "sign-2", "the scope is signed, step withdrawal"),
           S_UNSIGNED: ev(S_UNSIGNED, "confirm-1", "a hold confirmed, no signed scope"),
           S_OTHER_CASE: ev(S_OTHER_CASE, "sign-3", "a signature of another case")}
REPORT_EV = ev(S_REPORT, "REP/S-26-1159/v1", "the lab report: L. monocytogenes detected")


def authority(**over):
    d = {"recipient": "authority", "customer_gln": None,
         "subject": "Listeria monocytogenes found on a slicer at the dairy",
         "text": "The dairy has reason to believe that some of its sliced cheese may be unsafe. A swab of the "
                 "blade of a slicing machine (SL-3) taken at 2026-11-01T10:30 was reported positive for Listeria "
                 "monocytogenes (report REP/S-26-1159/v1), received at 2026-11-03T09:16. Stock still in our "
                 "cold store is on hold. The cause is not yet known; the investigation continues. The list of "
                 "lots and customers follows as an update once the scope is signed.",
         "evidence": [ev(S_SCOPE, "REP/S-26-1159/v1", "the trigger: blade of SL-3, detected"), REPORT_EV,
                      ev(S_PROPOSALS, "L263053A", "a lot under the automatic own-stock hold")]}
    d.update(over)
    return d


def to_customer(gln=RETAILER, sign=S_RECALL, **over):
    d = {"recipient": "customer", "customer_gln": gln,
         "subject": "Block and hold for return: %s" % PRODUCT,
         "text": "Listeria monocytogenes was found on a routine hygiene swab of equipment at our plant "
                 "used for %s (barcode %s). Please block this product from the lots listed below and hold it for "
                 "return. Please pass this notice on to your own customers. Please follow the instructions that "
                 "come with this notice and answer as they ask." % (PRODUCT, BARCODE),
         "evidence": [ev(S_NOTICE, gln, "a customer that received lots of the scope"), SIGN_EV[sign], REPORT_EV]}
    d.update(over)
    return d


def to_consumers(sign=S_RECALL, **over):
    d = {"recipient": "consumers", "customer_gln": None,
         "subject": "Do not eat: %s, best before %s" % (PRODUCT, BEST_BEFORE),
         "text": "The dairy recalls %s, barcode %s, lot %s, best before %s. Do not eat it. Return it to the "
                 "shop or discard it." % (PRODUCT, BARCODE, LOT, BEST_BEFORE),
         "evidence": [ev(S_NOTICE, BARCODE, "the product's barcode and best-before date"), SIGN_EV[sign]]}
    d.update(over)
    return d


def check(*drafts, calls=CALLS, subject=SUBJECT):
    answer = {"drafts": list(drafts), "not_drafted": []}
    sv.validate_shape(answer, rn.ANSWER_SCHEMA)
    return rn.to_findings(answer, subject, copy.deepcopy(calls))


def reasons(refused):
    return " | ".join(r["reason"] for r in refused)


class Shape(unittest.TestCase):
    def test_module_contract(self):
        self.assertEqual(rn.AGENT, "regulatory-notification")
        self.assertEqual(set(rn.TOOLS), {"twin_scope", "twin_results", "twin_notice", "twin_decisions",
                                         "twin_proposals", "twin_lab", "twin_customers"})
        self.assertNotIn("twin_cases", rn.TOOLS)      # 730,325 characters: withheld on every live run
        self.assertNotIn("twin_cases", rn.SYSTEM)
        self.assertIn("sample=S-26-1159", PROMPT)
        self.assertEqual(rn.STEPS, ("hold", "withdrawal", "recall"))
        self.assertEqual(rn.SIGN_ACTION, "sign_scope")
        for name in ("SYSTEM", "ANSWER_SCHEMA", "build_prompt", "to_findings"):
            self.assertTrue(hasattr(rn, name), name)

    def test_prompt_names_the_case_and_clock(self):
        self.assertIn(CASE, PROMPT)
        self.assertIn(AT, PROMPT)
        self.assertIn("S-26-1159", PROMPT)
        self.assertIn("with in_force true counts", PROMPT)

    def test_destination_rules_come_from_the_table_with_a_source(self):
        for key, row in rn.DESTINATIONS.items():
            self.assertTrue(row["source"].startswith("docs/"), key)
            self.assertIn(row["to"], rn.SYSTEM)

    def test_schema_refuses_extra_fields(self):
        with self.assertRaises(ValueError):
            sv.validate_shape({"drafts": [dict(authority(), lots=[LOT])], "not_drafted": []}, rn.ANSWER_SCHEMA)

    def test_check_answer_routes_to_the_agents_own_checks(self):
        raw = json.dumps({"drafts": [authority()], "not_drafted": ["No customer notice: no signed scope."]})
        status, findings, refused, _ = sv.check_answer(rn, {"answer": raw, "tool_calls": CALLS}, SUBJECT)
        self.assertEqual(status, "completed")
        self.assertEqual(len(findings), 1, reasons(refused))


class Kept(unittest.TestCase):
    def test_a_good_set_of_drafts_is_kept(self):
        findings, refused = check(authority(), to_customer(RETAILER), to_customer(WHOLESALER), to_consumers())
        self.assertEqual(len(findings), 4, reasons(refused))
        self.assertEqual(refused, [])
        titles = [f["title"] for f in findings]
        for f in findings:
            self.assertTrue(f["title"].startswith("Draft: "))
            self.assertEqual(f["kind"], "finding")
            self.assertEqual(f["lots"], [])
            self.assertIsNone(f["proposed_change"])
        self.assertIn("First notice to the authority (Fødevarestyrelsen)", titles[0])
        self.assertIn("no signed scope in force", titles[0])
        self.assertIn("GLN %s" % RETAILER, titles[1])
        self.assertIn("Retailer distribution centre", titles[1])
        self.assertIn("scope signed at 2026-11-03T15:00 on the list calculated at %s (step: recall)" % SNAP, titles[1])
        self.assertIn("notice to consumers", titles[3])
        self.assertIn("Fødevarestyrelsen", findings[0]["text"])
        self.assertIn("filed by Fødevarestyrelsen, never by the dairy", findings[0]["text"])
        self.assertIn("Scope signed by Alex Example (QA director)", findings[1]["text"])
        # C: the agent's words first, the lines for the sender at the end, the customer named in "To:".
        for f in findings:
            body, sender = f["text"].split("\n\nFor the sender:\nTo: ")
            self.assertTrue(body.startswith("Subject: "))
            self.assertNotIn("How:", body)
            self.assertIn("How:", sender)
        self.assertIn("For the sender:\nTo: Retailer distribution centre (GLN %s). How: e-mail" % RETAILER,
                      findings[1]["text"])
        self.assertIn("For the sender:\nTo: Wholesaler (GLN %s)" % WHOLESALER, findings[2]["text"])
        self.assertTrue(findings[0]["text"].rstrip().endswith("never by the dairy."))

    def test_the_authority_draft_after_a_signature_is_an_update(self):
        findings, refused = check(authority(evidence=authority()["evidence"] + [SIGN_EV[S_WITHDRAWAL]]))
        self.assertEqual(len(findings), 1, reasons(refused))
        self.assertIn("Update to the authority", findings[0]["title"])
        self.assertIn("step: withdrawal", findings[0]["title"])

    def test_a_customer_notice_after_a_withdrawal_is_kept(self):
        findings, refused = check(to_customer(sign=S_WITHDRAWAL))
        self.assertEqual(len(findings), 1, reasons(refused))

    def test_without_a_subject_the_case_is_not_filtered(self):
        findings, refused = check(to_customer(), subject=None)
        self.assertEqual(len(findings), 1, reasons(refused))


class LeadReview(unittest.TestCase):
    """The food-safety lead's review of the first live drafts (16 November 2026), points A to F."""

    def test_a_first_notice_with_a_thousands_separator_is_kept(self):
        d = authority(evidence=authority()["evidence"] + [ev(S_NOTICE, LOT, "the lots and the totals")])
        d["text"] += " Our cold store holds 37,860 packs of the lots concerned; 18 800 packs are on our trucks."
        findings, refused = check(d)
        self.assertEqual(len(findings), 1, reasons(refused))

    def test_a_wrong_figure_with_a_separator_is_still_dropped(self):
        d = authority(evidence=authority()["evidence"] + [ev(S_NOTICE, LOT, "the lots and the totals")])
        d["text"] += " Our cold store holds 37,861 packs."
        findings, refused = check(d)
        self.assertEqual(findings, [])
        self.assertIn("number 37,861", reasons(refused))

    def test_the_organism_named_from_the_cited_report_is_kept_and_is_not_a_cause(self):
        findings, refused = check(authority(), to_customer())
        self.assertEqual(len(findings), 2, reasons(refused))
        self.assertIn("Listeria monocytogenes", findings[1]["text"])

    def test_an_organism_no_cited_answer_names_is_dropped(self):
        d = to_customer()
        d["evidence"] = d["evidence"][:2]            # the lab report is not cited
        findings, refused = check(d)
        self.assertEqual(findings, [])
        self.assertIn("organism Listeria monocytogenes is named in no answer it cites", reasons(refused))
        d = to_customer(text=to_customer()["text"].replace("Listeria monocytogenes", "Salmonella"))
        self.assertIn("organism Salmonella", reasons(check(d)[1]))

    def test_a_positive_laboratory_result_needs_no_organism(self):
        d = to_customer(text=to_customer()["text"].replace("Listeria monocytogenes was found", "A positive "
                                                           "laboratory result was found"))
        d["evidence"] = d["evidence"][:2]
        self.assertEqual(len(check(d)[0]), 1)

    def test_naming_the_organism_and_a_cause_is_still_dropped_for_the_cause(self):
        d = authority()
        d["text"] += " The Listeria monocytogenes came from a clean that was cut short."
        findings, refused = check(d)
        self.assertEqual(findings, [])
        self.assertIn("it states a cause", reasons(refused))
        self.assertNotIn("organism", reasons(refused))

    def test_plant_words_and_the_case_id_stay_out_of_customer_and_consumer_drafts(self):
        d = to_customer(text=to_customer()["text"].replace("equipment at our plant", "slicer SL-3"))
        self.assertIn("plant id(s) SL-3", reasons(check(d)[1]))
        d = to_consumers(text=to_consumers()["text"] + " Case %s." % CASE)
        self.assertIn("internal case id", reasons(check(d)[1]))
        self.assertEqual(len(check(authority())[0]), 1)     # the authority may read "(SL-3)"

    def test_the_update_after_a_signature_holds_the_counts(self):
        text = ("Update: the scope was signed for a withdrawal by Alex Example (QA director) at 2026-11-03T15:00. "
                "Listeria monocytogenes was detected on a swab of a slicing machine (SL-3). Product: %s, barcode "
                "%s. 20 lots are affected and 4 uncertain. 9 customers received them; the rule calculated "
                "360,480 packs at customers, 37,860 in our cold store and 18800 on our trucks. Stock of lot "
                "L263053A in our cold store is under the automatic own-stock hold. The detailed list is the "
                "rule's list shown below this draft." % (PRODUCT, BARCODE))
        d = authority(subject="Update: withdrawal of sliced cheese", text=text,
                      evidence=[ev(S_SCOPE, "S-26-1159", "20 affected, 4 uncertain"), REPORT_EV,
                                ev(S_NOTICE, BARCODE, "the product and the totals"), SIGN_EV[S_WITHDRAWAL],
                                ev(S_PROPOSALS, "L263053A", "a lot under the automatic own-stock hold")])
        findings, refused = check(d)
        self.assertEqual(len(findings), 1, reasons(refused))
        self.assertIn("Update to the authority", findings[0]["title"])
        for figure in ("20 lots are affected", "9 customers", "360,480", "37,860", "18800", BARCODE):
            self.assertIn(figure, findings[0]["text"])

    def test_the_instructions_say_what_the_lead_asked(self):
        system = " ".join(rn.SYSTEM.split())
        for words in ("twin_results with sample = the trigger sample", "a positive laboratory result",
                      "without a thousands separator", rn.SAMPLE_WORDS["swab_result"],
                      rn.SAMPLE_WORDS["product_result"], "twin_proposals",
                      "confirm receipt, report the quantities blocked and held by product and lot",
                      "never inside a draft", "the totals the rule calculated"):
            self.assertIn(words, system)


class Dropped(unittest.TestCase):
    def assertDropped(self, draft, words):
        findings, refused = check(draft)
        self.assertEqual(findings, [])
        self.assertIn(words, reasons(refused))

    def test_customer_draft_without_a_signed_scope(self):
        self.assertDropped(to_customer(sign=S_UNSIGNED), "needs the signed scope in force")

    def test_customer_draft_citing_no_decisions_at_all(self):
        d = to_customer()
        d["evidence"] = d["evidence"][:1]
        self.assertDropped(d, "needs the signed scope in force")

    def test_a_signature_of_another_case_does_not_count(self):
        self.assertDropped(to_customer(sign=S_OTHER_CASE), "needs the signed scope in force")

    def test_consumer_draft_without_a_signed_scope(self):
        self.assertDropped(to_consumers(sign=S_UNSIGNED), "needs the signed scope in force")

    def test_consumer_draft_when_the_step_is_not_recall(self):
        self.assertDropped(to_consumers(sign=S_WITHDRAWAL), "only when the signed step is recall")

    def test_a_signed_hold_allows_no_customer_and_no_consumer_draft_only_the_authority_update(self):
        # A hold keeps the stock inside the dairy (16 November 2026, domain correction).
        calls = CALLS + [{"seq": 9, "tool": "twin_decisions", "args": {},
                          "answer": envelope([signed("hold", request="sign-4")])}]
        hold = ev(9, "sign-4", "the scope is signed, step hold", tool="twin_decisions")
        cust = to_customer()
        cust["evidence"] = [cust["evidence"][0], hold]
        cons = to_consumers()
        cons["evidence"] = [cons["evidence"][0], hold]
        upd = authority(evidence=authority()["evidence"] + [hold])
        findings, refused = check(upd, cust, cons, calls=calls)
        self.assertEqual(len(findings), 1, reasons(refused))
        self.assertIn("Update to the authority", findings[0]["title"])
        self.assertIn("step: hold", findings[0]["title"])
        self.assertIn("a customer draft only when the signed step is withdrawal or recall", reasons(refused))
        self.assertIn("only when the signed step is recall (signed: hold)", reasons(refused))

    def test_only_the_signature_in_force_counts(self):
        self.assertEqual(rn.SIGN_IN_FORCE, "in_force")
        self.assertIn("`in_force` true; there is at most one", " ".join(rn.SYSTEM.split()))
        changed = signed("recall", request="sign-5", in_force=False)
        replaced = signed("recall", request="z-sign-6", in_force=False, why="a later signature replaces it")
        calls = CALLS + [
            {"seq": 9, "tool": "twin_decisions", "args": {}, "answer": envelope([HOLD_DECISION, changed])},
            {"seq": 10, "tool": "twin_decisions", "args": {},
             "answer": envelope([replaced, signed("withdrawal", request="a-sign-7")])}]
        not_in_force = ev(9, "sign-5", "a signature whose list of lots changed", tool="twin_decisions")
        later = ev(10, "a-sign-7", "the signature in force, step withdrawal", tool="twin_decisions")
        cust = to_customer()
        cust["evidence"] = [cust["evidence"][0], not_in_force]
        first = authority(evidence=authority()["evidence"] + [not_in_force])   # needs no signature
        cons = to_consumers()
        cons["evidence"] = [cons["evidence"][0], later]                      # the recall was replaced
        findings, refused = check(first, cust, cons, calls=calls)
        self.assertEqual(len(findings), 1, reasons(refused))
        self.assertIn("First notice to the authority", findings[0]["title"])
        self.assertIn("no signed scope in force: the list of lots changed after the signature", reasons(refused))
        self.assertIn("only when the signed step is recall (signed: withdrawal)", reasons(refused))

    def test_customer_not_in_the_cited_notice(self):
        self.assertDropped(to_customer(gln="9521002000999",
                                       evidence=[ev(S_NOTICE, RETAILER, "a customer"), SIGN_EV[S_RECALL]]),
                           "is not a customer with lots")

    def test_barcode_not_in_a_cited_answer(self):
        d = to_consumers()
        d["text"] = d["text"].replace(BARCODE, "9521001100999")
        self.assertDropped(d, "number 9521001100999")

    def test_lot_code_not_in_a_cited_answer(self):
        d = to_consumers()
        d["text"] = d["text"].replace(LOT, "L263099A")
        self.assertDropped(d, "record L263099A")

    def test_lot_code_read_in_the_run_but_not_cited(self):
        d = to_consumers()      # L263054A is only in the proposals answer, which this draft does not cite
        d["text"] = d["text"].replace(LOT, "L263054A")
        self.assertDropped(d, "record L263054A")

    def test_best_before_date_not_in_a_cited_answer(self):
        d = to_consumers()
        d["text"] = d["text"].replace(BEST_BEFORE, "2026-12-19")
        self.assertDropped(d, "date or time 2026-12-19")

    def test_gln_in_the_text_not_in_a_cited_answer(self):
        d = to_customer()
        d["text"] += " Your customer number is 9521002000999."
        self.assertDropped(d, "number 9521002000999")

    def test_a_quantity_not_in_a_cited_answer(self):
        d = to_customer()
        d["text"] += " You received 12345 packs."
        self.assertDropped(d, "number 12345")

    def test_a_draft_that_states_a_cause(self):
        d = authority()
        d["text"] += " The positive came from a daily clean that was cut short."
        self.assertDropped(d, "it states a cause")

    def test_because_is_a_cause(self):
        d = authority()
        d["text"] = d["text"].replace("The cause is not yet known; the investigation continues.",
                                      "The cheese was contaminated because the slicer was not disinfected.")
        self.assertDropped(d, "it states a cause")

    def test_cause_sentences_refused_and_passed(self):
        for s in ("The cheese was contaminated because the slicer was not disinfected.",
                  "The result is positive due to an incomplete clean.",
                  "The Listeria came from the drain."):
            self.assertIsNotNone(rn.cause_stated(s), s)
        for s in ("We are writing because you received these lots.",
                  "Lots the rule holds because they share the finished product's history.",
                  "The cause is not yet known; the investigation continues."):
            self.assertIsNone(rn.cause_stated(s), s)

    def test_a_draft_with_the_fixed_suspect_sentence_is_kept(self):
        d = authority()
        d["text"] += "\n\n" + rn.SUSPECT_MEANING
        findings, refused = check(d)
        self.assertEqual(refused, [])
        self.assertEqual(len(findings), 1)

    def test_a_draft_that_retypes_a_lot_list(self):
        lots = ["L263023A", "L263024A", "L263025A", "L263026A"]
        calls = copy.deepcopy(CALLS)
        notice = json.loads(calls[S_NOTICE - 1]["answer"])
        notice["data"]["customers"][0]["lots"] = lots
        calls[S_NOTICE - 1]["answer"] = json.dumps(notice)
        d = to_customer()
        d["text"] += " Lots: " + ", ".join(lots) + "."
        findings, refused = check(d, calls=calls)
        self.assertEqual(findings, [])
        self.assertIn("retypes a lot list", reasons(refused))

    def test_a_draft_that_names_pallets(self):
        d = to_customer()
        d["text"] += " Pallets P122286 and P122287."
        self.assertDropped(d, "pallet numbers")

    def test_an_unknown_recipient(self):
        self.assertDropped(authority(recipient="retailer"), "is not authority, customer or consumers")

    def test_evidence_that_is_not_in_the_cited_answer(self):
        self.assertDropped(authority(evidence=[ev(S_SCOPE, "REP/S-26-9999/v1", "invented")]), "no evidence")

    def test_a_second_draft_for_the_same_customer(self):
        findings, refused = check(to_customer(), to_customer())
        self.assertEqual(len(findings), 1)
        self.assertIn("a second draft for the same recipient", reasons(refused))


# Alarm C (the lead's domain review, 16 November 2026): the trigger is a positive FINISHED-PACK sample of
# one lot; the rule counts 1 affected, 0 uncertain and 7 suspect lots; the QA manager signed "recall".
SAMPLE_C, LOT_C = "S-26-1201", "L263051A"
SUSPECT_C = ["L2630%02dA" % n for n in range(44, 51)]                 # seven suspect lots
SCOPE_C = envelope({"brief": True, "as_of": AT, "counts": {"affected": 1, "uncertain": 0, "suspect": 7, "clear": 900},
                    "trigger": {"sample_id": SAMPLE_C, "report_id": "REP/%s" % SAMPLE_C, "kind": "product_result",
                                "equipment": None, "lot_id": LOT_C, "contact_basis": ["finished pack"],
                                "t_recorded": "2026-11-03T09:16", "site": None, "t_taken": "2026-11-01T10:30",
                                "result": "detected"},
                    "groups": {"affected": [{"lot": LOT_C, "why": "the positive pack"}], "uncertain": [],
                               "suspect": [{"lot": lot, "why": "shares the pack's history"} for lot in SUSPECT_C]}})


def report_c(text="Listeria monocytogenes: detected"):
    return envelope([{"report_id": "REP/%s" % SAMPLE_C, "version": 1, "kind": "product_result", "value": "detected",
                      "t_event": "2026-11-01T10:30", "t_recorded": "2026-11-03T09:16",
                      "detail": {"sample": SAMPLE_C, "lot": LOT_C, "result_text": text},
                      "source_table": "lims_results", "source_record_id": "REP/%s/v1" % SAMPLE_C}])


SIGNED_C = dict(signed("recall"), lots_signed={"affected": 1, "uncertain": 0, "suspect": 7})
CALLS_C = [
    {"seq": 1, "tool": "twin_scope", "args": {"trigger": SAMPLE_C, "brief": "1"}, "answer": SCOPE_C},
    {"seq": 2, "tool": "twin_results", "args": {"sample": SAMPLE_C}, "answer": report_c()},
    {"seq": 3, "tool": "twin_notice", "args": {"lots": LOT_C}, "answer": NOTICE.replace(LOT, LOT_C)},
    {"seq": 4, "tool": "twin_decisions", "args": {}, "answer": envelope([SIGNED_C])},
]
PROMPT_C = rn.build_prompt("rn-dev", AT, CASE, SAMPLE_C, {"trigger": {"kind": "product_result", "lot_id": LOT_C}})
SUBJECT_C = {"case_id": CASE, "prompt": PROMPT_C}
EV_C = {"scope": ev(1, SAMPLE_C, "the trigger: a finished pack of L263051A", tool="twin_scope"),
        "report": ev(2, "REP/%s/v1" % SAMPLE_C, "the lab report: Listeria monocytogenes", tool="twin_results"),
        "notice": ev(3, BARCODE, "the product and the totals", tool="twin_notice"),
        "sign": ev(4, "sign-1", "the scope is signed, step recall", tool="twin_decisions")}
PACK_WORDS = "a routine laboratory test of a finished pack"


def check_c(*drafts, calls=CALLS_C):
    return check(*drafts, calls=calls, subject=SUBJECT_C)


def customer_c(words=PACK_WORDS):
    return to_customer(text="Listeria monocytogenes was found on %s of %s (barcode %s). Please block this product "
                            "from the lots listed below and hold it for return, and pass this notice on to your own "
                            "customers." % (words, PRODUCT, BARCODE),
                       evidence=[ev(3, RETAILER, "a customer of the scope", tool="twin_notice"), EV_C["sign"],
                                 EV_C["report"]])


def consumers_c(extra=""):
    return to_consumers(text="The dairy recalls %s, barcode %s. Listeria monocytogenes was found on %s. Do not eat "
                             "it; return it to the shop or discard it. The lots and best-before dates are those of "
                             "the list below.%s" % (PRODUCT, BARCODE, PACK_WORDS, extra),
                        evidence=[EV_C["notice"], EV_C["sign"], EV_C["report"]])


class AlarmCReview(unittest.TestCase):
    """The three fixes of the lead's domain review of the alarm C drafts (16 November 2026)."""

    def test_the_task_gives_the_words_for_the_trigger(self):
        self.assertIn('exactly as "a routine laboratory test of a finished pack"', PROMPT_C)
        swab = rn.build_prompt("rn-dev", AT, CASE, "S-26-1159", {"trigger": {"kind": "swab_result",
                                                                            "equipment": "SL-3"}})
        self.assertIn('exactly as "a routine hygiene swab of equipment at our plant"', swab)
        self.assertIn("a swab_result is", PROMPT)            # no scope given: both phrases and which is which
        self.assertIn(rn.SAMPLE_WORDS["product_result"], PROMPT)

    def test_1_a_swab_said_of_a_pack_sample_is_dropped(self):
        findings, refused = check_c(customer_c(rn.SAMPLE_WORDS["swab_result"]))
        self.assertEqual(findings, [])
        self.assertIn("it says 'swab', but the trigger is a laboratory test of a finished pack", reasons(refused))
        findings, refused = check_c(customer_c())
        self.assertEqual(len(findings), 1, reasons(refused))

    def test_1_a_finished_pack_said_of_a_swab_is_dropped(self):
        d = to_customer(text=to_customer()["text"].replace("a routine hygiene swab of equipment at our plant",
                                                           PACK_WORDS))
        findings, refused = check(d)
        self.assertEqual(findings, [])
        self.assertIn("but the trigger is a hygiene swab", reasons(refused))

    def test_1_the_kind_is_read_from_the_prompt_when_no_answer_holds_it(self):
        calls = [c for c in CALLS_C if c["tool"] != "twin_scope"]
        calls[0] = dict(calls[0], answer=report_c().replace('"kind": "product_result", ', ""))
        findings, refused = check_c(customer_c(rn.SAMPLE_WORDS["swab_result"]), calls=calls)
        self.assertIn("it says 'swab'", reasons(refused))

    def update_c(self, counts):
        text = ("Update: the scope was signed for a recall by Alex Example (QA director) at 2026-11-03T15:00. "
                "Listeria monocytogenes was detected in a finished pack of lot %s (sample %s). %s The detailed "
                "list is the rule's list shown below this draft." % (LOT_C, SAMPLE_C, counts))
        return authority(subject="Update: recall of sliced cheese", text=text,
                         evidence=[EV_C["scope"], EV_C["report"], EV_C["notice"], EV_C["sign"]])

    def test_2_counts_without_the_suspect_lots_are_dropped(self):
        findings, refused = check_c(self.update_c("The rule counts 1 affected lot and 0 uncertain lots."))
        self.assertEqual(findings, [])
        self.assertIn("leaves out 7 suspect (the scope counts 1 affected, 0 uncertain, 7 suspect)", reasons(refused))

    def test_2_counts_with_the_suspect_lots_are_kept_and_suspect_is_explained_once(self):
        findings, refused = check_c(self.update_c("The rule counts 1 affected lot and 7 suspect lots."))
        self.assertEqual(len(findings), 1, reasons(refused))
        body = findings[0]["text"].split("\n\nFor the sender:")[0]
        self.assertTrue(body.endswith(rn.SUSPECT_MEANING))
        said = self.update_c("The rule counts 1 affected lot and 7 suspect lots (suspect: not yet confirmed).")
        text = check_c(said)[0][0]["text"]
        self.assertNotIn(rn.SUSPECT_MEANING, text)

    def test_2_a_consumer_draft_does_not_recall_a_suspect_lot_by_its_own_words(self):
        findings, refused = check_c(consumers_c(" Lot %s is recalled." % SUSPECT_C[1]))
        self.assertEqual(findings, [])
        self.assertIn("names suspect lot(s) %s" % SUSPECT_C[1], reasons(refused))

    def test_3_the_risk_sentence_is_added_by_code_for_listeria_monocytogenes(self):
        findings, refused = check_c(consumers_c())
        self.assertEqual(len(findings), 1, reasons(refused))
        self.assertEqual(refused, [])
        body, sender = findings[0]["text"].split("\n\nFor the sender:\n")
        self.assertTrue(body.endswith(rn.RISK_SENTENCES[0]["sentence"]))
        self.assertIn("If you have eaten the product and feel unwell, contact your doctor.", body)
        self.assertIn(rn.CONSUMER_CONTACT, sender)
        self.assertNotIn("Risk sentence missing", sender)

    def test_3_another_organism_gets_no_sentence_and_a_note(self):
        calls = copy.deepcopy(CALLS_C)
        calls[1]["answer"] = report_c("Salmonella: detected")
        d = consumers_c()
        d["text"] = d["text"].replace("Listeria monocytogenes", "Salmonella")
        findings, refused = check_c(d, calls=calls)
        self.assertEqual(len(findings), 1, reasons(refused))
        body, sender = findings[0]["text"].split("\n\nFor the sender:\n")
        self.assertNotIn("contact your doctor", body)
        self.assertIn("Risk sentence missing: no risk sentence for Salmonella: a person must write it", sender)
        self.assertIn(rn.CONSUMER_CONTACT, sender)
        self.assertEqual([r["action"] for r in refused], ["missing text"])

    def test_3_the_risk_table_names_its_source(self):
        for row in rn.RISK_SENTENCES:
            self.assertTrue(row["source"].startswith("docs/research/recall-case-management.md"))
            self.assertIn("wording not sourced", row["source"])


class FitsTheLedger(unittest.TestCase):
    def test_nothing_can_carry_a_lot_list_and_every_finding_fits(self):
        many = [customer("95210020%05d" % i, "Customer %d" % i) for i in range(30)]
        calls = copy.deepcopy(CALLS)
        notice = json.loads(calls[S_NOTICE - 1]["answer"])
        notice["data"]["customers"] = many
        calls[S_NOTICE - 1]["answer"] = json.dumps(notice)
        long_text = ("Please block this product and hold it for return. " * 40)[:1500]
        drafts = [to_customer(c["customer_gln"], text=long_text, subject="x" * 150,
                              evidence=[ev(S_NOTICE, c["customer_gln"], "s" * 300), SIGN_EV[S_RECALL]])
                  for c in many[:19]] + [authority(text=long_text, subject="y" * 150)]
        findings, refused = check(*drafts, calls=calls)
        self.assertEqual(len(findings), 20, reasons(refused))
        self.assertLessEqual(len(findings), 30)
        for f in findings:
            self.assertEqual(f["lots"], [])
            self.assertLessEqual(len(f["title"]), 200)
            self.assertNotIn("\n", f["title"])
            self.assertLessEqual(len(f["text"]), 2000)
            self.assertTrue(1 <= len(f["evidence"]) <= 30)
            self.assertLessEqual(len(rn.LOT_CODE.findall(f["text"] + f["title"])), rn.MAX_LOT_CODES)
            self.assertFalse(rn.PALLET_ID.search(f["text"]))
            self.assertEqual(set(f), {"kind", "title", "text", "lots", "evidence", "proposed_change"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
