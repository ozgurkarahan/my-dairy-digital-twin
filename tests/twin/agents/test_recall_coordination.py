"""The Recall Coordination agent without a model and without a server: the Supervisor's checks of
its answer (recall_coordination.to_findings) and the ledger's limits.

The tool answers are made here by hand, shaped like the real `decisions`, `notice` and
`cold-pallets` answers documented in backend/TWIN-API.md (the door's envelope: as_of, cursor, data,
run, synthetic). The scope signature (action sign_scope) does not exist in the server yet; its
fields are the contract in recall_coordination.py. Synthetic data only: no real company or person.

Run from the repository root:
    python -B tests/twin/agents/test_recall_coordination.py
"""
import json
from pathlib import Path
import re
import sys
import unittest

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agents.twin_agents import harness, recall_coordination as rc, supervisor as sv  # noqa: E402

RUN = "rc-dev"
AT = "2026-11-03T15:00"
EARLIER = "2026-11-03T09:30"
CASE = "CASE/S-26-1159"
LOTS = ["L2630%02dA" % n for n in range(20, 32)]               # twelve lots: L263020A .. L263031A
BARCODE = "9521001100151"
NAMES = [("Retailer distribution centre", "retailer"), ("Retailer south depot", "retailer"),
         ("Discount chain warehouse", "retailer"), ("Wholesaler north", "wholesaler"),
         ("Wholesaler west", "wholesaler"), ("Catering supplier", "wholesaler"),
         ("Ready-meal maker", "manufacturer"), ("Sandwich maker", "manufacturer"), ("Importer abroad", "export")]
GLNS = ["95210020%02d108" % (i + 1) for i in range(len(NAMES))]
ON_ROAD = {0: "2026-11-03T18:00", 3: "2026-11-03T17:30"}         # customers with a truck not yet arrived
SIGN, NOTICE, STORE = 1, 2, 3                                    # the seq of each reading


def envelope(data, args):
    return json.dumps({"as_of": AT, "cursor": AT, "data": data, "run": RUN, "synthetic": True},
                      sort_keys=True, ensure_ascii=False) + "\n"


def decision(request_id, action, target, at=AT, **extra):
    row = {"request_id": request_id, "proposal_id": None, "action": action, "target": target,
           "name": "Alex Example", "role": "QA director", "decided_at": at,
           "source_table": "erp_stock_status", "source_record_id": "ACTION/" + request_id}
    row.update(extra)
    return row


def signature(step="withdrawal", version=AT, request_id="sign-1", at=AT, in_force=True, why=None):
    """A sign_scope row as the server's decisions read gives it (backend/TWIN-API.md)."""
    row = decision(request_id, rc.SIGN_ACTION, CASE, at, step=step, scope_version=version, in_force=in_force,
                   lots_signed={"affected": 6, "uncertain": 3, "suspect": 3},
                   source_table="ledger.snapshots", source_record_id="%s@%s#0123456789abcdef" % (CASE, version))
    if not in_force:
        row["not_in_force_because"] = why or "the list of lots changed at %s" % AT
    return row


def make_notice():
    customers, pallet_no = [], 122200
    made = cold = road_packs = arrived_packs = 0
    for i, (name, channel) in enumerate(NAMES):
        lots = [LOTS[i % 12], LOTS[(i + 1) % 12]]
        trucks = []
        legs = [("TR-26307-%d-01" % i, True, "2026-11-03T08:00")]
        if i in ON_ROAD:
            legs.append(("TR-26307-%d-02" % i, False, ON_ROAD[i]))
        for truck_id, arrived, t_arrive in legs:
            lines = []
            for lot in lots:
                ids = ["P%d" % (pallet_no + k) for k in range(2)]
                pallet_no += 2
                lines.append({"lot_id": lot, "packs": 2400, "cases": 120, "pallets": 2, "pallet_first": ids[0],
                              "pallet_last": ids[-1], "pallet_ids": ids, "source_table": "erp_delivery_lines",
                              "source_record_id": "DEL-%s/1" % truck_id})
            trucks.append({"truck_id": truck_id, "delivery_id": "DEL-" + truck_id, "t_depart": "2026-11-03T05:40",
                           "t_arrive": t_arrive, "t_planned_arrive": t_arrive, "arrived": arrived, "packs": 4800,
                           "pallets": 4, "lines": lines, "source_table": "tms_shipments", "source_record_id": truck_id})
        packs = sum(t["packs"] for t in trucks)
        on_road = [t for t in trucks if not t["arrived"]]
        road = {"trucks": len(on_road), "packs": sum(t["packs"] for t in on_road),
                "pallets": sum(t["pallets"] for t in on_road)}
        road_packs += road["packs"]
        arrived_packs += packs - road["packs"]
        customers.append({"customer_gln": GLNS[i], "name": name, "channel": channel, "town": "Køge", "place_id": "dc",
                          "lots": lots, "deliveries": len(trucks), "packs": packs, "cases": packs // 20,
                          "pallets": sum(t["pallets"] for t in trucks), "packs_arrived": packs - road["packs"],
                          "pallets_arrived": sum(t["pallets"] for t in trucks if t["arrived"]), "on_road": road,
                          "t_first_arrive": "2026-11-03T08:00", "t_last_arrive": trucks[-1]["t_arrive"],
                          "trucks": trucks, "source_table": "erp_customers", "source_record_id": GLNS[i]})
    cold = 37860
    made = cold + road_packs + arrived_packs
    lots = [{"lot_id": lot, "material_no": "30000150", "line_id": "LN-3",
             "product": "Sliced semi-hard cheese, 150 g pack", "pack_g": 150, "barcode": BARCODE,
             "best_before": "2026-12-09", "best_before_batch": "2026-12-09", "state": "packed",
             "source_table": "mes_pack_runs", "source_record_id": lot} for lot in LOTS]
    totals = {"lots": len(LOTS), "lots_packing": 0, "packs_made": made, "packs_put_away": made,
              "packs_in_cold_store": cold, "pallets_in_cold_store": 34, "packs_on_trucks": road_packs,
              "pallets_on_trucks": 8, "trucks_on_road": len(ON_ROAD), "packs_at_customers": arrived_packs,
              "packs_despatched": road_packs + arrived_packs, "pallets_despatched": 80, "customers": len(NAMES),
              "difference": 0, "difference_basis": "packs made less cold store, on our trucks and at customers; "
                                                   "0 when the records add up"}
    return {"calculated": True, "sent": False, "basis": "Calculated from the records visible at as_of.", "gaps": [],
            "lots": lots, "products": [], "customers": customers, "totals": totals}


def cold_pallets(stock_type="unrestricted"):
    pallets = [{"pallet_id": "P130001", "sscc": "357210010000130010", "lot_id": LOTS[5], "packs": 1200,
                "stock_type": "quality hold", "bin": "A-01-1", "source_table": "wms_handling_units",
                "source_record_id": "P130001"},
               {"pallet_id": "P130002", "sscc": "357210010000130027", "lot_id": LOTS[6], "packs": 1200,
                "stock_type": stock_type, "bin": "A-01-2", "source_table": "wms_handling_units",
                "source_record_id": "P130002"},
               {"pallet_id": "P130003", "sscc": "357210010000130034", "lot_id": "L262990A", "packs": 1200,
                "stock_type": "unrestricted", "bin": "A-01-3", "source_table": "wms_handling_units",
                "source_record_id": "P130003"}]                   # not a scope lot: no concern of this case
    return {"pallets": pallets, "count": len(pallets), "held": 1, "lots": 3, "gaps": []}


def calls(decisions=None, notice_lots=None, store_type="unrestricted", notice=None):
    rows = [decision("confirm-stop-1", "stop", "LN-3", EARLIER), signature()] if decisions is None else decisions
    nargs = {"run": RUN, "as_of": AT, "lots": ",".join(LOTS if notice_lots is None else notice_lots)}
    return [
        {"seq": SIGN, "tool": "twin_decisions", "args": {"run": RUN, "as_of": AT},
         "answer": envelope(rows, None)},
        {"seq": NOTICE, "tool": "twin_notice", "args": nargs, "answer": envelope(notice or make_notice(), nargs)},
        {"seq": STORE, "tool": "twin_cold_pallets", "args": {"run": RUN, "as_of": AT},
         "answer": envelope(cold_pallets(store_type), None)},
    ]


def case(version=AT):
    return {"case_id": CASE, "sample_id": "S-26-1159", "trigger_id": "S-26-1159", "opened_at": EARLIER,
            "t_recorded": EARLIER, "snapshot_at": version, "holds": [], "trace": {},
            "scope": {"affected": LOTS[:6], "uncertain": LOTS[6:9], "suspect": LOTS[9:], "clear": ["L262990A"]}}


def draft(i, **over):
    d = {"customer_gln": GLNS[i],
         "block": ("Block at once in your warehouses and at the checkout, take the packs off the shelves, keep them "
                   "apart and hold them for return. The product code is %s; the lots and pallet numbers are those "
                   "listed below this instruction." % BARCODE),
         "fallback": ("If your systems do not record lots, block Sliced semi-hard cheese, 150 g pack (product code %s) "
                      "with best-before date 2026-12-09." % BARCODE),
         "on_road": None, "evidence": []}
    if i in ON_ROAD:
        d["on_road"] = ("One truck with 4800 packs is due at %s. At arrival a person at your site chooses: refuse the "
                        "delivery, or receive it into a blocked area and hold it for return." % ON_ROAD[i])
    d.update(over)
    return d


def answer(drafts=None, **over):
    a = {"case_id": CASE, "signature": {"seq": SIGN, "request_id": "sign-1"}, "stop_reason": None,
         "notice_seq": NOTICE,
         "drafts": [draft(i) for i in range(len(NAMES))] if drafts is None else drafts,
         "reconciliation": dict({k: make_notice()["totals"][k] for k in rc.RECONCILED},
                                text="The parts add up to the packs made."),
         "own_store": {"seq": STORE, "text": "Put the lot's pallet on quality hold and keep it from loading."},
         "not_checked": ["Whether each customer records lots: the records do not say."]}
    a.update(over)
    return a


def run(ans, the_calls=None, subject="case"):
    return rc.to_findings(ans, case() if subject == "case" else subject, calls() if the_calls is None else the_calls)


def reasons(refused):
    return " | ".join(r["reason"] for r in refused)


def drafts_of(findings):
    return [f for f in findings if f["title"].startswith("Draft: instructions for")]


LOT_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_./-]{0,47}")


def fits_ledger(test, findings, the_calls):
    """The ledger's own limits for findings (backend/twin/twin_server.py, _agent_record)."""
    seqs = {c["seq"] for c in the_calls}
    test.assertLessEqual(len(findings), 30)
    for f in findings:
        test.assertEqual(set(f), {"kind", "title", "text", "lots", "evidence", "proposed_change"})
        test.assertEqual(f["kind"], "finding")
        test.assertIsNone(f["proposed_change"])
        test.assertTrue(f["title"].strip())
        test.assertLessEqual(len(f["title"]), 200)
        test.assertFalse(any(ord(c) < 32 or ord(c) == 127 for c in f["title"]), f["title"])
        test.assertTrue(f["text"].strip())
        test.assertLessEqual(len(f["text"]), 2000)
        test.assertNotIn("\x00", f["text"])
        test.assertLessEqual(len(f["lots"]), 500)
        test.assertTrue(all(isinstance(x, str) and LOT_ID.fullmatch(x) for x in f["lots"]))
        test.assertTrue(1 <= len(f["evidence"]) <= 30, f["title"])
        for ev in f["evidence"]:
            test.assertEqual(set(ev), {"seq", "record"})
            test.assertIn(ev["seq"], seqs)
            test.assertTrue(ev["record"].strip())
            test.assertLessEqual(len(ev["record"]), 1000)


class Shape(unittest.TestCase):
    def test_answer_shape(self):
        for good in (answer(), answer(drafts=[], signature=None, stop_reason="No signature.", notice_seq=None,
                                      reconciliation=None, own_store=None, not_checked=[])):
            sv.validate_shape(good, rc.ANSWER_SCHEMA)
            sv._check(good, rc.ANSWER_SCHEMA)
        no_road = draft(1)
        del no_road["on_road"]
        rec = answer()["reconciliation"]
        for bad in (answer(drafts=[draft(1, lots=[LOTS[1]])]),                   # a draft carries no lot list
                    answer(drafts=[no_road]),
                    answer(drafts=[draft(1)] * (rc.MAX_DRAFTS + 1)),
                    answer(drafts=[draft(1, block="x" * 451)]),
                    answer(reconciliation=dict(rec, packs_made="many")),
                    answer(signature={"seq": 1}),
                    answer(findings=[])):
            with self.assertRaises(ValueError):
                sv.validate_shape(bad, rc.ANSWER_SCHEMA)
            with self.assertRaises(ValueError):
                sv._check(bad, rc.ANSWER_SCHEMA)

    def test_tools_are_door_readings(self):
        door = (ROOT / "backend" / "twin" / "twin_mcp.py").read_text(encoding="utf-8")
        for tool in rc.TOOLS:
            self.assertIn('"%s":' % tool[len("twin_"):].replace("_", "-"), door, tool)
        self.assertEqual(rc.AGENT, "recall-coordination")
        missing = sorted(set(rc.TOOLS) - set(harness.DOOR_A_TOOLS))
        print("\n  tools not yet in harness.DOOR_A_TOOLS: %s" % ", ".join(missing), end=" ")

    def test_prompt_carries_the_rule_lots_and_the_signature_rule(self):
        prompt = rc.build_prompt(RUN, AT, CASE, "S-26-1159", case()["scope"])
        self.assertIn(",".join(LOTS), prompt)
        self.assertIn("with in_force true counts", prompt)
        self.assertIn("`in_force` true; there\n   is at most one", rc.SYSTEM)
        self.assertNotIn("L262990A", prompt)                       # a clear lot is not in the notice
        no_list = rc.build_prompt(RUN, AT, CASE, "S-26-1159")
        self.assertIn("twin_scope with brief=1 and trigger=S-26-1159", no_list)
        self.assertNotIn("twin_cases", no_list)
        self.assertNotIn("twin_cases", rc.TOOLS)      # 730,325 characters: withheld on every live run
        self.assertNotIn("twin_cases", rc.SYSTEM)
        self.assertIn("For twin_results use sample=S-26-1159.", prompt)
        self.assertIn("Nothing is sent", rc.SYSTEM)

    def test_check_answer_routes_to_its_own_checks(self):
        the_calls = calls()
        result = {"answer": "```json\n%s\n```" % json.dumps(answer()), "tool_calls": the_calls, "prompt": ""}
        status, findings, refusals, raw = sv.check_answer(rc, result, case())
        self.assertEqual((status, raw), ("completed", None))
        self.assertEqual(len(drafts_of(findings)), 9, reasons(refusals))


class GoodDrafts(unittest.TestCase):
    def test_nine_customers_fit_the_ledger(self):
        the_calls = calls()
        findings, refused = rc.to_findings(answer(), case(), the_calls)
        self.assertEqual(refused, [])
        drafts = drafts_of(findings)
        self.assertEqual(len(drafts), 9)
        self.assertEqual(len(findings), 11)                        # nine drafts, the reconciliation, our own store
        fits_ledger(self, findings, the_calls)
        first = drafts[0]
        self.assertEqual(first["title"], "Draft: instructions for Retailer distribution centre (GLN %s), "
                                         "scope %s signed at %s on the list calculated at %s" % (GLNS[0], CASE, AT, AT))
        self.assertIn("Instruction from: Alex Example (QA director), signed %s, step: withdrawal" % AT, first["text"])
        self.assertIn("Draft only: nothing has been sent.", first["text"])
        self.assertIn("On the road to you (calculated by rule): 1 truck(s), 4 pallet(s), 4800 packs.", first["text"])
        self.assertIn("If you do not record lots:", first["text"])
        self.assertNotIn("On the road", drafts[1]["text"])
        for f in drafts:
            self.assertEqual(f["lots"], [])                       # the page joins the rule's list
            self.assertEqual([e["seq"] for e in f["evidence"]], [SIGN, NOTICE])
            self.assertIsNone(re.search(r"\bP\d{5,}\b", f["text"]))
        rec = findings[9]
        self.assertTrue(rec["title"].startswith("Reconciliation of scope %s signed at %s: difference 0" % (CASE, AT)))
        self.assertIn("A difference other than zero must be explained by a person", rec["text"])
        self.assertIn("Not checked: Whether each customer records lots", rec["text"])
        store = findings[10]
        self.assertEqual(store["lots"], [LOTS[6]])
        self.assertIn("P130002", store["evidence"][0]["record"])
        self.assertNotIn("P130003", store["evidence"][0]["record"])

    def test_recall_step_and_a_cited_moves_reading(self):
        the_calls = calls(decisions=[signature(step="recall")])
        moves_answer = envelope({"trucks": [{"truck_id": "TR-26307-0-02", "t_arrive": ON_ROAD[0],
                                             "planned": ["t_arrive"]}]}, None)
        the_calls.append({"seq": 4, "tool": "twin_moves", "args": {"run": RUN, "as_of": AT, "days": "2"},
                          "answer": moves_answer})
        ev = [{"seq": 4, "tool": "twin_moves", "record_id": "TR-26307-0-02", "shows": "arrival is still the plan"}]
        findings, refused = rc.to_findings(answer(drafts=[draft(0, evidence=ev)]), case(), the_calls)
        self.assertIn("step: recall", findings[0]["text"])
        self.assertIn("Block and hold for return (recall)", findings[0]["text"])
        self.assertEqual([e["seq"] for e in findings[0]["evidence"]], [SIGN, NOTICE, 4])
        missing = [r for r in refused if r.get("action") == "missing draft"]
        self.assertEqual(len(missing), 8)                          # the other eight customers have no draft
        self.assertEqual(len(refused), 8, reasons(refused))


REPORT_SEQ = 4
REPORT = envelope([{"report_id": "REP/S-26-1159", "version": 1, "value": "detected", "result": "detected",
                    "detail": {"sample": "S-26-1159", "result_text": "L. monocytogenes: detected per sponge"},
                    "source_table": "lims_results", "source_record_id": "REP/S-26-1159/v1"}], None)
REPORT_EV = [{"seq": REPORT_SEQ, "tool": "twin_results", "record_id": "REP/S-26-1159/v1",
              "shows": "the lab report names L. monocytogenes"}]


def with_report():
    return calls() + [{"seq": REPORT_SEQ, "tool": "twin_results", "args": {"sample": "S-26-1159"}, "answer": REPORT}]


class LeadReview(unittest.TestCase):
    """The food-safety lead's review of the first live drafts (16 November 2026), points A to F."""

    def test_the_customer_text_asks_for_an_answer_and_ends_with_the_sender_lines(self):
        findings, refused = run(answer(drafts=[draft(0)]))
        text = drafts_of(findings)[0]["text"]
        body, sender = text.split("\n\nFor the sender:\n")
        self.assertIn(rc.REPORT_BACK, body)
        for words in ("confirm receipt of this notice", "by product and lot",
                      "sent on to other sites or customers"):
            self.assertIn(words, body)
        self.assertNotIn(CASE, body)                   # the case id stays in the title and the sender's lines
        self.assertNotIn("seq", body)
        self.assertTrue(sender.startswith("To: Retailer distribution centre (GLN %s)" % GLNS[0]))
        self.assertIn("Instruction from: Alex Example", sender)
        self.assertLessEqual(len(text), rc.TEXT_LIMIT)

    def test_the_longest_draft_still_fits(self):
        long = draft(0, block="b" * 450, fallback="f" * 300, on_road=("refuse or receive into a blocked area "
                                                                     + "r" * 500)[:450])
        sv.validate_shape(answer(drafts=[long]), rc.ANSWER_SCHEMA)
        findings, refused = run(answer(drafts=[long]))
        self.assertEqual(len(drafts_of(findings)), 1, reasons(refused))

    def test_a_thousands_separator_in_the_reconciliation_is_read_as_one_number(self):
        rec = dict(answer()["reconciliation"], text="Our cold store holds 37,860 packs; the parts add up.")
        findings, refused = run(answer(reconciliation=rec))
        self.assertTrue(any(f["title"].startswith("Reconciliation") for f in findings), reasons(refused))
        rec = dict(rec, text="Our cold store holds 37,861 packs.")
        self.assertIn("number 37,861", reasons(run(answer(reconciliation=rec))[1]))

    def test_the_organism_from_the_cited_report_is_kept_else_dropped(self):
        named = draft(2, block="Listeria monocytogenes was found on a routine hygiene swab of equipment at "
                               "our plant. " + draft(2)["block"])
        findings, refused = run(answer(drafts=[dict(named, evidence=REPORT_EV)]), with_report())
        self.assertEqual(len(drafts_of(findings)), 1, reasons(refused))
        findings, refused = run(answer(drafts=[named]), with_report())      # the report is not cited
        self.assertEqual(drafts_of(findings), [])
        self.assertIn("organism Listeria monocytogenes", reasons(refused))

    def test_plant_words_and_the_case_id_are_dropped(self):
        for words, why in (("A swab of SL-3 was positive. ", "plant id(s) SL-3"),
                           ("Case %s. " % CASE, "the internal case id")):
            findings, refused = run(answer(drafts=[draft(2, block=words + draft(2)["block"])]))
            self.assertEqual(drafts_of(findings), [])
            self.assertIn(why, reasons(refused))


def case_with(kind):
    """The case with its scope's trigger: a swab of SL-3, or a sample of a finished pack of one lot."""
    c = case()
    c["scope"]["trigger"] = ({"kind": "swab_result", "equipment": "SL-3", "lot_id": None} if kind == "swab"
                             else {"kind": "product_result", "equipment": None, "lot_id": LOTS[0]})
    return c


class AlarmCReview(unittest.TestCase):
    """The lead's domain review of the alarm C drafts (16 November 2026): the words for the sample follow
    the trigger, chosen by code; counts of lots give all three groups."""

    def test_the_task_gives_the_words_for_the_trigger(self):
        pack = rc.build_prompt(RUN, AT, CASE, "S-26-1201", case_with("pack")["scope"])
        self.assertIn('exactly as "a routine laboratory test of a finished pack"', pack)
        swab = rc.build_prompt(RUN, AT, CASE, "S-26-1159", case_with("swab")["scope"])
        self.assertIn('exactly as "a routine hygiene swab of equipment at our plant"', swab)
        unknown = rc.build_prompt(RUN, AT, CASE, "S-26-1159", case()["scope"])
        for words in rc.SAMPLE_WORDS.values():
            self.assertIn(words, unknown)
        self.assertNotIn("slicing machine", rc.SYSTEM)

    def test_a_swab_said_of_a_pack_sample_is_dropped(self):
        said = draft(2, block="A positive laboratory result was found on a routine hygiene swab of equipment at "
                              "our plant. " + draft(2)["block"])
        findings, refused = run(answer(drafts=[said]), subject=case_with("pack"))
        self.assertEqual(drafts_of(findings), [])
        self.assertIn("it says 'swab', but the trigger is a laboratory test of a finished pack", reasons(refused))
        findings, refused = run(answer(drafts=[said]), subject=case_with("swab"))
        self.assertEqual(len(drafts_of(findings)), 1, reasons(refused))

    def test_a_finished_pack_said_of_a_swab_is_dropped(self):
        said = draft(2, block="A positive laboratory result was found on a routine laboratory test of a finished "
                              "pack. " + draft(2)["block"])
        findings, refused = run(answer(drafts=[said]), subject=case_with("swab"))
        self.assertEqual(drafts_of(findings), [])
        self.assertIn("but the trigger is a hygiene swab", reasons(refused))
        findings, refused = run(answer(drafts=[said]), subject=case_with("pack"))
        self.assertEqual(len(drafts_of(findings)), 1, reasons(refused))

    def test_the_kind_is_read_from_the_lab_report_when_the_case_has_no_trigger(self):
        report = REPORT.replace('"report_id"', '"kind": "product_result", "report_id"')
        the_calls = calls() + [{"seq": REPORT_SEQ, "tool": "twin_results", "args": {"sample": "S-26-1201"},
                                "answer": report}]
        self.assertEqual(rc.trigger_kind_in(the_calls), "product_result")
        said = draft(2, block="A positive laboratory result was found on a swab. " + draft(2)["block"])
        self.assertIn("it says 'swab'", reasons(run(answer(drafts=[said]), the_calls)[1]))

    def test_counts_of_lots_give_all_three_groups(self):
        said = draft(2, block="Of the lots of this notice, 6 are affected and 3 uncertain. " + draft(2)["block"])
        findings, refused = run(answer(drafts=[said]))
        self.assertEqual(drafts_of(findings), [])
        self.assertIn("leaves out 3 suspect (the scope counts 6 affected, 3 uncertain, 3 suspect)", reasons(refused))
        counts = rc.scope_counts(case()["scope"])
        self.assertIsNone(rc.counts_fault("6 affected, 3 uncertain and 3 suspect lots", counts))
        self.assertIsNone(rc.counts_fault("1 affected lot", {"affected": 1, "uncertain": 0, "suspect": 0}))
        self.assertIn("leaves out 7 suspect", rc.counts_fault("The rule counts 1 affected lot and 0 uncertain lots",
                                                              {"affected": 1, "uncertain": 0, "suspect": 7}))


class DropRules(unittest.TestCase):
    def one(self, d, the_calls=None):
        findings, refused = run(answer(drafts=[d]), the_calls)
        dropped = [r for r in refused if r.get("action") == "finding dropped"]
        return drafts_of(findings), " | ".join(r["reason"] for r in dropped)

    def assertDropped(self, d, words, the_calls=None):
        kept, why = self.one(d, the_calls)
        self.assertEqual(kept, [])
        self.assertIn(words, why)

    def test_good_single_draft_is_kept(self):
        kept, why = self.one(draft(2))
        self.assertEqual(len(kept), 1, why)

    def test_customer_not_in_the_notice(self):
        self.assertDropped(draft(2, customer_gln="9521009999108"), "is not in the cited notice reading")

    def test_second_draft_for_the_same_customer(self):
        findings, refused = run(answer(drafts=[draft(2), draft(2)]))
        self.assertEqual(len(drafts_of(findings)), 1)
        self.assertIn("a second draft for the same customer", reasons(refused))

    def test_pallet_number_retyped(self):
        self.assertDropped(draft(2, block=draft(2)["block"] + " Pallets P122216 and P122217."), "pallet number(s)")
        self.assertDropped(draft(2, block=draft(2)["block"] + " SSCC 357210010000130027."), "pallet number(s)")

    def test_lot_list_retyped(self):
        lots = ", ".join(LOTS[:4])
        self.assertDropped(draft(2, block=draft(2)["block"] + " Lots " + lots + "."), "4 lots retyped")

    def test_another_customers_lot(self):
        self.assertDropped(draft(2, block=draft(2)["block"] + " Lot %s first." % LOTS[9]), "are not this customer's")

    def test_another_customers_gln(self):
        self.assertDropped(draft(2, block=draft(2)["block"] + " As for %s." % GLNS[5]), "another customer's GLN")

    def test_time_number_and_record_not_in_a_cited_answer(self):
        bad_time = draft(0, on_road=draft(0)["on_road"].replace(ON_ROAD[0], "2026-11-03T19:45"))
        self.assertDropped(bad_time, "time 2026-11-03T19:45 is in no answer it cites")
        self.assertDropped(draft(2, block=draft(2)["block"] + " About 5000 packs."), "number 5000")
        self.assertDropped(draft(2, fallback=draft(2)["fallback"].replace("2026-12-09", "2026-12-24")),
                           "date or time 2026-12-24")
        self.assertDropped(draft(2, block=draft(2)["block"] + " Truck TR-99999-x-01."), "record TR-99999-x-01")

    def test_trucks_on_the_road_must_be_covered_and_left_to_a_person(self):
        self.assertDropped(draft(0, on_road=None), "on the road and the draft says nothing")
        self.assertDropped(draft(0, on_road="One truck with 4800 packs is due at %s. Refuse it." % ON_ROAD[0]),
                           "does not name both choices")
        self.assertDropped(draft(2, on_road="A truck is due. Refuse it or receive it into a blocked area."),
                           "the notice shows none")

    def test_cited_evidence_that_is_not_in_the_answer(self):
        ev = [{"seq": NOTICE, "tool": "twin_notice", "record_id": "TR-00000-z-01", "shows": "a truck"}]
        findings, refused = run(answer(drafts=[draft(2, evidence=ev)]))
        self.assertEqual(len(drafts_of(findings)), 1)               # the item goes; the draft keeps the code's evidence
        self.assertIn("record TR-00000-z-01 is not in that tool answer", reasons(refused))

    def test_reconciliation_must_equal_the_notice_totals(self):
        rec = dict(answer()["reconciliation"], packs_at_customers=1)
        findings, refused = run(answer(reconciliation=rec))
        self.assertFalse([f for f in findings if f["title"].startswith("Reconciliation")])
        self.assertIn("reconciliation dropped: packs_at_customers 1", reasons(refused))

    def test_reconciliation_shows_a_difference_left_to_a_person(self):
        notice = make_notice()
        notice["totals"]["difference"] = 2400
        rec = dict({k: notice["totals"][k] for k in rc.RECONCILED}, text="The parts do not add up.")
        findings, refused = run(answer(reconciliation=rec), calls(notice=notice))
        rec_f = [f for f in findings if f["title"].startswith("Reconciliation")][0]
        self.assertIn("difference 2400 packs", rec_f["title"])
        self.assertIn("It is not zero now.", rec_f["text"])

    def test_notice_read_for_other_lots(self):
        findings, refused = run(answer(), calls(notice_lots=LOTS[:6]))
        self.assertEqual(len(findings), 1)
        self.assertTrue(findings[0]["title"].startswith("No customer instructions drafted"))
        self.assertIn("lots other than the scope's", reasons(refused))

    def test_own_store_only_when_a_scope_lot_is_not_on_hold(self):
        findings, refused = run(answer(), calls(store_type="quality hold"))
        self.assertFalse([f for f in findings if f["title"].startswith("Our own cold store")])
        self.assertIn("own-store finding dropped", reasons(refused))
        findings, refused = run(answer(own_store=None))           # the records show one: code still says so
        store = [f for f in findings if f["title"].startswith("Our own cold store")]
        self.assertEqual(len(store), 1)
        self.assertIn("a person must decide the hold", store[0]["text"])


class NoSignedScope(unittest.TestCase):
    def assertStopped(self, findings, refused, words):
        self.assertEqual(len(findings), 1, [f["title"] for f in findings])
        f = findings[0]
        self.assertTrue(f["title"].startswith("No customer instructions drafted for %s" % CASE), f["title"])
        self.assertIn(words, f["title"] + f["text"])
        self.assertEqual([e["seq"] for e in f["evidence"]], [SIGN])
        self.assertIn("of the answer dropped", reasons(refused))

    def test_no_signature(self):
        findings, refused = run(answer(), calls(decisions=[decision("confirm-stop-1", "stop", "LN-3", EARLIER)]))
        self.assertStopped(findings, refused, "no signature of the scope is in the records")

    def test_signature_not_in_force_because_the_lots_changed(self):
        findings, refused = run(answer(), calls(decisions=[signature(version=EARLIER, at=EARLIER, in_force=False)]))
        self.assertStopped(findings, refused, "no signed scope in force: the list of lots changed after the signature")

    def test_signature_on_an_earlier_list_still_in_force(self):
        # The clock moved since the signature, the lots did not: the server keeps it in force.
        the_calls = calls(decisions=[signature(version=EARLIER, at=EARLIER)])
        findings, refused = run(answer(), the_calls)
        self.assertEqual(refused, [])
        self.assertEqual(len(drafts_of(findings)), 9)
        self.assertIn("signed at %s on the list calculated at %s" % (EARLIER, EARLIER), findings[0]["title"])

    def test_only_the_signature_in_force_counts(self):
        rows = [signature(step="recall", request_id="z-first", at=EARLIER, in_force=False,
                          why="a later signature replaces it"),
                signature(step="hold", request_id="a-later")]
        findings, refused = run(answer(), calls(decisions=rows))      # sorted by request_id, z-first would win
        self.assertStopped(findings, refused, "the signed step is hold")
        rows = [signature(request_id="z-first", at=EARLIER, in_force=False, why="a later signature replaces it"),
                signature(request_id="a-later")]
        findings, refused = run(answer(signature={"seq": SIGN, "request_id": "z-first"}), calls(decisions=rows))
        self.assertStopped(findings, refused, "but the signature in force is a-later")

    def test_signature_of_another_case(self):
        other = signature()
        other["target"] = "CASE/S-26-1164"
        findings, refused = run(answer(), calls(decisions=[other]))
        self.assertStopped(findings, refused, "no signature of the scope")

    def test_step_hold(self):
        findings, refused = run(answer(), calls(decisions=[signature(step="hold")]))
        self.assertStopped(findings, refused, "the signed step is hold")
        self.assertIn("nothing to coordinate with customers", findings[0]["text"])

    def test_the_agent_stops_by_itself(self):
        ans = answer(drafts=[], signature=None, stop_reason="The scope is signed for a hold only.", notice_seq=None,
                     reconciliation=None, own_store=None)
        findings, refused = run(ans, calls(decisions=[signature(step="hold")]))
        self.assertEqual(len(findings), 1)
        self.assertIn("The agent wrote: The scope is signed for a hold only.", findings[0]["text"])
        self.assertEqual(refused, [])

    def test_drafts_that_cite_no_signature(self):
        findings, refused = run(answer(signature=None))
        self.assertStopped(findings, refused, "the answer cites no scope signature")

    def test_scope_lots_read_from_a_cases_answer(self):
        the_calls = calls(notice_lots=LOTS[:6])
        cases = {"cases": [case(version=EARLIER)], "holds": []}
        the_calls.append({"seq": 4, "tool": "twin_cases", "args": {"run": RUN, "as_of": AT},
                          "answer": envelope(cases, None)})
        findings, refused = run(answer(), the_calls, subject=None)
        self.assertEqual(len(findings), 1)
        self.assertIn("lots other than the scope's", reasons(refused))

    def test_no_decisions_reading(self):
        findings, refused = run(answer(), calls()[1:])
        self.assertEqual(findings, [])
        self.assertIn("did not read the decisions", reasons(refused))

    def test_answer_about_another_case(self):
        findings, refused = run(answer(case_id="CASE/S-26-1164"))
        self.assertEqual(findings, [])
        self.assertIn("not case %s" % CASE, reasons(refused))


if __name__ == "__main__":
    unittest.main(verbosity=2)
