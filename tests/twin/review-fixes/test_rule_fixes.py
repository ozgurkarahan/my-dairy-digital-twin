"""Review fixes of the recall rules (lead's decisions, 15 November 2026).

One focused test per defect. Every scenario is built on a temporary copy of a
database in the rulefixes output folder (tests/_out/rulefixes); the originals are never
opened for writing, and their SHA-256 is checked before and after. Synthetic data only.

Run from the repository root: python -B tests/run_all.py rulefixes
"""

import gc
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402  (puts backend/twin and deck/sim on the import path)
paths = _support.paths
OUT = _support.out("rulefixes")        # temporary copies and the scopes evidence
# The three published databases by their old file names: the two frozen alarm fixtures
# stay in deck/data/records, the twin's history moved to data/twin.
RECORDS = {"records.sqlite": paths.RECORDS_A, "records-C.sqlite": paths.RECORDS_C,
           "twin.sqlite": paths.HISTORY}
sys.dont_write_bytecode = True
import query_records as q
import twin_rules as rules

A_AT, C_AT = "2026-11-03T15:35", "2026-11-03T15:35"
ORIGINALS = ("records.sqlite", "records-C.sqlite", "twin.sqlite")
SLICER_SITES = ("blade", "infeed belt", "outfeed chute")
GRATER_SITES = ("drum", "infeed belt", "outfeed chute")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class Copy:
    """A writable temporary copy of one database; the rule reads it read-only."""

    def __init__(self, folder, name, number):
        self.path = Path(folder) / ("copy-%d-%s" % (number, name))
        shutil.copyfile(RECORDS[name], self.path)
        self.db = sqlite3.connect(self.path)
        self.db.row_factory = sqlite3.Row
        self.n = 0

    def put(self, table, t, recorded=None, **fields):
        self.n += 1
        values = dict(source="Synthetic review test", source_table="review_test",
                      source_record_id="review-%d" % self.n, t_event=t,
                      t_recorded=recorded or t, supersedes=None)
        values.update(fields)
        if isinstance(values.get("detail"), dict):
            values["detail"] = json.dumps(values["detail"])
        self.db.execute("INSERT INTO %s (%s) VALUES (%s)" % (
            table, ",".join(values), ",".join("?" for _ in values)), list(values.values()))

    def swab(self, sample, machine, taken, reported, value="detected", site="blade", zone=1,
             programme="routine", linked=None, listeria="same", **detail):
        d = {"sample": sample, "site": site, "programme": programme}
        if zone is not None:
            d["zone"] = zone
        if listeria == "same":
            d["listeria_spp"] = value
        elif listeria is not None:
            d["listeria_spp"] = listeria
        d.update(detail)
        self.put("trk_evidence", taken, reported, source="Lab system", source_table="lims_results",
                 source_record_id=sample + "/v1", subject_type="equipment", subject_id=machine,
                 kind="swab_result", value=value, stage="presumptive", report_id="R-" + sample,
                 version=1, linked_record=linked, detail=d)

    def pack_result(self, sample, lot, taken, reported):
        self.put("trk_evidence", taken, reported, source="Lab system", source_table="lims_results",
                 source_record_id=sample + "/v1", subject_type="lot", subject_id=lot,
                 kind="product_result", value="detected", stage="presumptive", report_id="R-" + sample,
                 version=1, detail={"sample": sample, "programme": "routine", "sample_type": "product"})

    def clean(self, cid, machine, start, end, check_at, swab_taken, swab_reported,
              check="visual_and_surface_hygiene_test_pass", sites=None):
        sites = sites or (GRATER_SITES if machine.startswith("GR") else SLICER_SITES)
        common = dict(source="Cleaning records", source_table="cip_manual_cleans", source_record_id=cid)
        self.put("trk_evidence", start, end, **common, subject_type="equipment", subject_id=machine,
                 kind="cleaning", value="deep",
                 detail={"clean_id": cid, "signed_by": "sanitation", "t_end": end,
                         "steps": [["scrub", 1, "sanitation", end]]})
        self.put("trk_events", start, end, **common, event_type="clean_start", subject_type="equipment",
                 subject_id=machine, location_id=machine, ref_id=cid)
        self.put("trk_events", end, end, **common, event_type="clean_end", subject_type="equipment",
                 subject_id=machine, location_id=machine, ref_id=cid)
        if check:
            self.put("trk_evidence", check_at, check_at, **common, subject_type="equipment",
                     subject_id=machine, kind="cleaning_check", value=check, detail={"clean_id": cid})
        for n, site in enumerate(sites):
            self.swab("%s-S%d" % (cid, n), machine, swab_taken, swab_reported, "not_detected",
                      site=site, programme="check_after_clean", linked=cid)

    def run(self, lot, line, machine, start, end=None):
        common = dict(source="MES (production records)", source_table="mes_pack_runs", source_record_id=lot)
        self.put("trk_events", start, start, **common, event_type="run_start", subject_type="pack_lot",
                 subject_id=lot, location_id=line)
        if end:
            self.put("trk_events", end, end, **common, event_type="run_end", subject_type="pack_lot",
                     subject_id=lot, location_id=line)
        for equipment in (line, machine):
            if equipment:
                self.put("trk_links", start, start, **common, from_id=lot, from_type="pack_lot",
                         to_id=equipment, to_type="equipment", link_type="ran_on")

    def hold(self, hid, target, start, recorded=None):
        self.put("trk_events", start, recorded, source="MES (production records)",
                 source_table="mes_production_holds", source_record_id=hid, event_type="production_hold",
                 subject_type="equipment", subject_id=target, location_id=target, step="production",
                 status="stopped", ref_id=hid, detail={"who": "Synthetic production manager"})

    def master(self, keep_hours=None):
        """Give an old fixture copy an equipment master (assumptions layout)."""
        self.db.execute("CREATE TABLE trk_equipment (row_id INTEGER PRIMARY KEY, source TEXT, "
                        "source_table TEXT, source_record_id TEXT, t_event TEXT, t_recorded TEXT, "
                        "supersedes TEXT, line_id TEXT, hall TEXT, kind TEXT, machine_id TEXT, "
                        "offcut_feeders TEXT, valid_from TEXT, valid_to TEXT, offcut_max_keep_hours REAL)")
        for n, hall, kind, machine, feeders in ((1, "A", "sliced", "SL-1", []), (2, "A", "sliced", "SL-2", []),
                                                (3, "B", "sliced", "SL-3", []), (4, "B", "sliced", "SL-4", []),
                                                (5, "B", "grated", "GR-5", ["LN-3", "LN-4"])):
            self.put("trk_equipment", "2026-01-01T00:00", source_table="mes_equipment",
                     source_record_id="LN-%d" % n, line_id="LN-%d" % n, hall=hall, kind=kind,
                     machine_id=machine, offcut_feeders=json.dumps(feeders),
                     valid_from="2026-01-01T00:00", valid_to=None,
                     offcut_max_keep_hours=keep_hours if kind == "grated" else None)

    def commit(self):
        self.db.commit()
        q.use_db(self.path)

    def close(self):
        q.use_db()
        self.db.close()


class ReviewFixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = {n: sha(RECORDS[n]) for n in ORIGINALS}
        cls.tmp = tempfile.TemporaryDirectory(prefix="tmp-", dir=OUT)

    @classmethod
    def tearDownClass(cls):
        q.use_db()
        gc.collect()
        after = {n: sha(RECORDS[n]) for n in ORIGINALS}
        cls.tmp.cleanup()
        assert after == cls.before, "An original database changed"
        print("ORIGINALS UNCHANGED", json.dumps(after, sort_keys=True))

    def copy(self, name):
        ReviewFixTests.copies = getattr(ReviewFixTests, "copies", 0) + 1
        c = Copy(self.tmp.name, name, ReviewFixTests.copies)
        self.addCleanup(c.close)
        return c

    def tearDown(self):
        q.use_db()

    # ---- 1. window start: last verified clean before the sample, not the report
    def test_1_clean_between_sampling_and_report_does_not_shorten_window(self):
        q.use_db(RECORDS["records.sqlite"])
        baseline = rules.scope("26-01159", A_AT)
        a = self.copy("records.sqlite")
        # Alarm A: sample 2026-11-01T10:30, first report 2026-11-03T15:00. A verified
        # clean between them (all checks known before the report).
        a.clean("REVIEW-SL3-BETWEEN", "SL-3", "2026-11-01T22:30", "2026-11-02T00:10",
                "2026-11-02T05:45", "2026-11-02T09:30", "2026-11-02T12:00")
        a.commit()
        self.assertTrue(any(c["clean_id"] == "REVIEW-SL3-BETWEEN" for c in rules._verified_cleans("SL-3", A_AT)))
        actual = rules.scope("26-01159", A_AT)
        self.assertEqual(actual["windows"][0]["from"], "2026-10-29T00:10")
        self.assertEqual(actual["windows"][0]["clean"]["clean_id"], "CIP-26301-SL3-1")
        self.assertEqual(actual["affected"], baseline["affected"])
        self.assertEqual(actual["narrowing_available"], [])
        c = self.copy("records-C.sqlite")
        # Alarm C: named lot L263051A ran from 2026-11-01T06:00; clean after its start.
        c.clean("REVIEW-SL1-BETWEEN", "SL-1", "2026-11-01T22:30", "2026-11-02T00:10",
                "2026-11-02T05:45", "2026-11-02T09:30", "2026-11-02T12:00")
        c.commit()
        first = rules.scope("26-01159", C_AT)
        self.assertEqual(first["windows"][0]["from"], "2026-10-31T00:10")
        self.assertEqual(first["windows"][0]["cutoff"], "2026-11-01T06:00")
        self.assertEqual((first["counts"]["affected"], first["counts"]["suspect"]), (1, 7))

    # ---- 2. a scope never shrinks by itself; narrowing is reported, widening is automatic
    def test_2_later_verification_offers_narrowing_and_invalidation_widens(self):
        a = self.copy("records.sqlite")
        # A clean before the sample whose check swabs are reported after the first report.
        a.clean("REVIEW-SL3-LATE", "SL-3", "2026-10-30T22:30", "2026-10-31T00:10",
                "2026-10-31T05:45", "2026-10-31T09:30", "2026-11-04T09:00")
        a.commit()
        at_alarm = rules.scope("26-01159", A_AT)
        self.assertEqual(at_alarm["narrowing_available"], [])
        later = rules.scope("26-01159", "2026-11-04T09:00")
        self.assertEqual(later["windows"][0]["from"], "2026-10-29T00:10")
        self.assertEqual(later["affected"], at_alarm["affected"])
        self.assertEqual(later["uncertain"], at_alarm["uncertain"])
        (offer,) = later["narrowing_available"]
        self.assertEqual((offer["kind"], offer["clean_id"], offer["would_be_from"]),
                         ("window start", "REVIEW-SL3-LATE", "2026-10-31T00:10"))
        self.assertEqual(offer["lots_cleared"], ["L263023A", "L263023B", "L263025A", "L263025B",
                                                 "L263033A", "L263033B", "L263035A", "L263035B"])
        self.assertTrue(offer["evidence"])
        # Widening stays automatic: a corrected report (recorded later) turns the
        # 10-29 clean's blade check swab positive.
        q.use_db()
        row = dict(a.db.execute("SELECT * FROM trk_evidence WHERE source_record_id='26-01114/v1'").fetchone())
        detail = dict(json.loads(row["detail"]), listeria_spp="detected")
        a.put("trk_evidence", row["t_event"], "2026-11-04T08:00", source="Lab system", source_table="lims_results",
              source_record_id="26-01114/v2", supersedes="26-01114/v1", subject_type="equipment",
              subject_id="SL-3", kind="swab_result", value="detected", stage="confirmed",
              report_id="26-01114", version=2, linked_record=row["linked_record"], detail=detail)
        a.commit()
        self.assertEqual(rules.scope("26-01159", "2026-11-04T07:59")["windows"][0]["from"], "2026-10-29T00:10")
        wider = rules.scope("26-01159", "2026-11-04T09:00")
        self.assertLess(wider["windows"][0]["from"], "2026-10-29T00:10")
        self.assertGreater(wider["counts"]["affected"], later["counts"]["affected"])
        self.assertTrue(set(later["affected"]) <= set(wider["affected"]))
        self.assertEqual([n["clean_id"] for n in wider["narrowing_available"]], ["REVIEW-SL3-LATE"])

    # ---- 3. only a hold at or after the first report, and not lifted, ends the window
    def test_3_hold_before_alarm_and_lifted_hold_do_not_end_window(self):
        t = self.copy("twin.sqlite")
        # Prepared alarm A sample of the twin: blade swab of SL-3 taken 2026-11-01T10:30.
        sample = t.db.execute("SELECT subject_id FROM trk_events WHERE event_type='sample_taken' "
                              "AND location_id='SL-3' AND t_event='2026-11-01T10:30' "
                              "AND json_extract(detail,'$.site')='blade'").fetchone()[0]
        # As the run intake does: the lab's e-mail replaces the history's later report.
        t.db.execute("DELETE FROM trk_evidence WHERE source_table='lims_results' "
                     "AND json_extract(detail,'$.sample')=?", (sample,))
        t.swab(sample, "SL-3", "2026-11-01T10:30", "2026-11-03T15:00")
        t.hold("REVIEW-EARLY", "LN-3", "2026-11-02T08:00")          # before the alarm, never lifted
        t.hold("REVIEW-LIFTED", "HALL-B", "2026-11-03T16:00")       # after the alarm, lifted at 18:00
        t.put("trk_events", "2026-11-03T18:00", source="MES (production records)",
              source_table="mes_production_holds", source_record_id="REVIEW-LIFTED/lift",
              event_type="production_hold_lifted", subject_type="equipment", subject_id="HALL-B",
              location_id="HALL-B", ref_id="REVIEW-LIFTED")
        t.commit()
        early = rules.scope(sample, "2026-11-03T15:30")
        self.assertEqual(early["windows"][0]["to"], "2026-11-03T15:30")
        self.assertIsNone(early["windows"][0]["stop_basis"])
        held = rules.scope(sample, "2026-11-03T17:00")
        self.assertEqual(held["windows"][0]["to"], "2026-11-03T16:00")
        self.assertEqual(held["windows"][0]["stop_basis"]["source_record_id"], "REVIEW-LIFTED")
        lifted = rules.scope(sample, "2026-11-04T08:00")
        self.assertEqual(lifted["windows"][0]["to"], "2026-11-04T08:00")
        self.assertIsNone(lifted["windows"][0]["stop_basis"])
        self.assertTrue(set(held["affected"]) <= set(lifted["affected"]))
        self.assertGreater(len(lifted["affected"]), len(held["affected"]))

    # ---- 4. positive grated pack: offcut sources suspect; no sheet -> feeding lines uncertain
    def test_4_positive_grated_pack_walks_back_offcut_links(self):
        for name in ("records.sqlite", "records-C.sqlite", "twin.sqlite"):
            with self.subTest(link=name):
                q.use_db(RECORDS[name])
                layout = rules.plant_layout(A_AT)
                runs = rules._runs(A_AT, layout)
                grated = [i for i, r in runs.items() if r["line"] == "LN-5"]
                self.assertTrue(grated)
                self.assertTrue(all("GR-5" in runs[i]["machines"] for i in grated))
                if name != "twin.sqlite":   # old fixtures: ran_on LN-5 only
                    self.assertFalse(any("GR-5" in runs[i]["equipment"] for i in grated))
        q.use_db()
        a = self.copy("records.sqlite")
        a.pack_result("S-REVIEW-PACK", "L263055A", "2026-11-01T13:30", "2026-11-04T15:00")
        a.commit()
        sheet = rules.scope("S-REVIEW-PACK", "2026-11-04T15:30")
        self.assertEqual(sheet["phase"], "pack_first")
        self.assertEqual([w["machine"] for w in sheet["windows"]], ["GR-5"])
        self.assertEqual(sheet["groups"]["L263055A"]["g"], "affected")
        for source in ("L263053A", "L263054A"):
            self.assertEqual(sheet["groups"][source]["g"], "suspect")
            self.assertIn("Offcut sheet", sheet["groups"][source]["why"])
        self.assertIsNone(sheet["named_pack_offcut_bound"])
        b = self.copy("records.sqlite")
        b.pack_result("S-REVIEW-NOSHEET", "L263065A", "2026-11-02T13:30", "2026-11-04T15:00")
        b.commit()
        missing = rules.scope("S-REVIEW-NOSHEET", "2026-11-04T15:30")
        runs = rules._runs("2026-11-04T15:30", rules.plant_layout("2026-11-04T15:30"))
        feeding = {i for i, r in runs.items() if r["line"] in ("LN-3", "LN-4") and r["start"] <= "2026-11-02T14:00"}
        self.assertEqual(missing["named_pack_offcut_bound"]["to"], "2026-11-02T14:00")
        self.assertIsNone(missing["named_pack_offcut_bound"]["from"])
        self.assertIn("lower bound open", missing["named_pack_offcut_bound"]["basis"])
        nonclear = {i for i, g in missing["groups"].items() if g["g"] != "clear"}
        self.assertTrue(feeding <= nonclear)
        self.assertTrue(feeding - set(missing["suspect"]) <= set(missing["uncertain"]))
        self.assertEqual(missing["groups"]["L263065A"]["g"], "affected")

    # ---- 5. offcuts of an affected lot contaminate the grater until its next verified clean
    def test_5_grater_contaminated_until_next_verified_clean(self):
        q.use_db(RECORDS["records.sqlite"])
        actual = rules.scope("26-01159", A_AT)
        moved = ["L263065A", "L263065B", "L263075A", "L263075B"]
        for lot in moved:
            self.assertEqual(actual["groups"][lot]["g"], "affected")
            self.assertIn("Grated on GR-5", actual["groups"][lot]["why"])
        self.assertEqual(actual["grater_windows"][0]["from"], "2026-10-31T06:25")
        self.assertIsNone(actual["grater_windows"][0]["to"])
        # Whatever its own sheet says: a sheet naming a clear lot does not clear it.
        s = self.copy("records.sqlite")
        s.put("trk_links", "2026-11-02T14:00", "2026-11-03T08:00", source_table="forms_offcut_sheets",
              from_id="L263064A", from_type="pack_lot", to_id="L263065A", to_type="pack_lot",
              link_type="offcut_from")
        s.commit()
        self.assertEqual(rules.scope("26-01159", A_AT)["groups"]["L263065A"]["g"], "affected")
        # A verified grater clean known before the report ends the contamination window.
        v = self.copy("records.sqlite")
        v.clean("REVIEW-GR5", "GR-5", "2026-11-01T22:30", "2026-11-02T00:10",
                "2026-11-02T05:45", "2026-11-02T09:30", "2026-11-02T12:00")
        v.commit()
        bounded = rules.scope("26-01159", A_AT)
        self.assertEqual(bounded["grater_windows"][0]["to"], "2026-11-02T00:10")
        self.assertEqual([bounded["groups"][i]["g"] for i in moved], ["uncertain"] * 4)
        self.assertEqual(bounded["groups"]["L263055A"]["g"], "affected")
        # Verified only after the report: lots stay affected, narrowing offered.
        late = self.copy("records.sqlite")
        late.clean("REVIEW-GR5-LATE", "GR-5", "2026-11-01T22:30", "2026-11-02T00:10",
                   "2026-11-02T05:45", "2026-11-02T09:30", "2026-11-04T09:00")
        late.commit()
        kept = rules.scope("26-01159", "2026-11-04T10:00")
        self.assertEqual([kept["groups"][i]["g"] for i in moved], ["affected"] * 4)
        offer = next(n for n in kept["narrowing_available"] if n["kind"] == "grater window end")
        self.assertEqual(offer["clean_id"], "REVIEW-GR5-LATE")
        self.assertEqual(offer["lots_regrouped"], {i: ["affected", "uncertain"] for i in moved})

    # ---- 6. uncertain grated lots: no grater-clean bound; optional recorded keeping time
    def test_6_uncertain_upper_bound_open_or_recorded_keeping_time(self):
        for keep in (None, 24):
            with self.subTest(keep=keep):
                c = self.copy("records.sqlite")
                c.master(keep)
                # End the contamination window first, so only the missing-sheet rule applies.
                c.clean("REVIEW-GR5", "GR-5", "2026-11-01T22:30", "2026-11-02T00:10",
                        "2026-11-02T05:45", "2026-11-02T09:30", "2026-11-02T12:00")
                # With a master the old run-end bound no longer applies: the line
                # stop at the alarm is recorded as a production hold.
                c.hold("REVIEW-STOP-LN3", "LN-3", "2026-11-03T15:00")
                c.run("L-REVIEW-EARLY", "LN-5", None, "2026-11-04T10:00", "2026-11-04T14:00")
                c.run("L-REVIEW-LATE", "LN-5", None, "2026-11-04T20:00", "2026-11-04T23:00")
                c.commit()
                actual = rules.scope("26-01159", "2026-11-05T15:35")
                self.assertEqual(actual["layout_source"], rules.LAYOUT_FROM_MASTER)
                bound = actual["uncertainty_windows"][0]
                self.assertEqual(actual["groups"]["L-REVIEW-EARLY"]["g"], "uncertain")
                self.assertEqual(actual["groups"]["L263025A"]["g"], "uncertain")
                if keep is None:
                    self.assertIsNone(bound["to"])
                    self.assertIn("open to as_of", bound["basis"])
                    self.assertEqual(actual["groups"]["L-REVIEW-LATE"]["g"], "uncertain")
                else:
                    self.assertEqual(bound["to"], "2026-11-04T15:00")
                    self.assertIn("24 hours", bound["basis"])
                    self.assertEqual(actual["groups"]["L-REVIEW-LATE"]["g"], "clear")

    # ---- 7. verified clean: exact values, all checks, all sites, explicit Listeria spp.
    def test_7_verified_clean_is_exact(self):
        cid, at = "CIP-26301-SL3-1", "2026-11-01T00:00"
        cases = {
            "visual check only (the twin's old records)":
                "UPDATE trk_evidence SET value='visual_pre_start_check_pass' WHERE kind='cleaning_check' AND source_record_id=?",
            "check value only contains pass":
                "UPDATE trk_evidence SET value='visual_and_surface_hygiene_test_pass_with_remarks' WHERE kind='cleaning_check' AND source_record_id=?",
            "clean type only starts with deep":
                "UPDATE trk_evidence SET value='deep_partial' WHERE kind='cleaning' AND source_record_id=?",
            "listeria field missing":
                "UPDATE trk_evidence SET detail=json_remove(detail,'$.listeria_spp') WHERE source_record_id='26-01115/v1' AND ?<>''",
            "one required site missing":
                "DELETE FROM trk_evidence WHERE source_record_id='26-01116/v1' AND ?<>''",
        }
        q.use_db(RECORDS["records.sqlite"])
        self.assertIn(cid, [c["clean_id"] for c in rules._verified_cleans("SL-3", at)])
        for label, sql in cases.items():
            with self.subTest(case=label):
                c = self.copy("records.sqlite")
                self.assertEqual(c.db.execute(sql, (cid,)).rowcount, 1)
                c.commit()
                self.assertNotIn(cid, [x["clean_id"] for x in rules._verified_cleans("SL-3", at)])
                c.close()
        # The data: the old fixtures and the rebuilt twin carry what the decision
        # requires; the twin before the fix carried only a visual check.
        for name in ("records.sqlite", "records-C.sqlite", "twin.sqlite"):
            with self.subTest(data=name):
                q.use_db(RECORDS[name])
                for machine in ("SL-1", "SL-2", "SL-3", "SL-4", "GR-5"):
                    self.assertTrue(rules._verified_cleans(machine, "2026-11-06T18:00"), machine)
        old = _support.FIXTURES / "twin-before-rule-fixes.sqlite"
        if old.exists():
            q.use_db(old)
            self.assertEqual(sum(len(rules._verified_cleans(m, "2026-11-06T18:00"))
                                 for m in ("SL-1", "SL-2", "SL-3", "SL-4", "GR-5")), 0)

    # ---- 8. product contact from the equipment master, site and normalised zone
    def test_8_product_contact_from_master_site_and_zone(self):
        t = self.copy("twin.sqlite")
        at = "2026-11-03T15:00"
        for sample, machine, site, zone in (
                ("S-RV-ZSTR", "SL-3", "blade", "1"), ("S-RV-ZNONE", "SL-3", "blade", None),
                ("S-RV-GRNONE", "GR-5", "drum", None), ("S-RV-FRAME", "LN-3", "frame", 2),
                ("S-RV-UNDER", "SL-3", "underside of infeed belt", 2), ("S-RV-DRAIN", "HALL-A", "drain 1", None),
                ("S-RV-CONFLICT", "SL-4", "blade", 2)):
            t.swab(sample, machine, "2026-11-01T10:30", at, site=site, zone=zone)
        t.commit()
        found = {r["sample_id"]: r for r in rules.detect(at) if r["sample_id"].startswith("S-RV-")}
        self.assertEqual({k: v["classification"] for k, v in found.items()}, {
            "S-RV-ZSTR": "alarm", "S-RV-ZNONE": "alarm", "S-RV-GRNONE": "alarm", "S-RV-FRAME": "finding",
            "S-RV-UNDER": "finding", "S-RV-DRAIN": "finding", "S-RV-CONFLICT": "alarm"})
        self.assertEqual(found["S-RV-ZSTR"]["zone"], 1)
        self.assertTrue(found["S-RV-ZNONE"]["zone_missing"])
        self.assertIn("Zone not recorded", found["S-RV-ZNONE"]["notes"][0])
        self.assertIn("conflicts", found["S-RV-CONFLICT"]["notes"][0])
        self.assertFalse(found["S-RV-ZSTR"]["zone_missing"])

    # ---- 9a. layout source is stated
    def test_9a_layout_source_reported(self):
        for name, source in (("records.sqlite", rules.LAYOUT_FROM_FALLBACK),
                             ("records-C.sqlite", rules.LAYOUT_FROM_FALLBACK)):
            q.use_db(RECORDS[name])
            self.assertEqual(rules.scope("26-01159", "2026-11-05T15:35")["layout_source"], source)
        t = self.copy("twin.sqlite")
        t.pack_result("S-RV-PACK", "L263051A", "2026-11-01T13:30", "2026-11-03T15:00")
        t.commit()
        self.assertEqual(rules.scope("S-RV-PACK", "2026-11-03T15:30")["layout_source"], rules.LAYOUT_FROM_MASTER)

    # ---- 9b. an equipment master with no visible rows is an error
    def test_9b_empty_master_is_an_error(self):
        t = self.copy("twin.sqlite")
        t.pack_result("S-RV-PACK", "L263051A", "2026-11-01T13:30", "2026-11-03T15:00")
        t.db.execute("UPDATE trk_equipment SET t_recorded='2026-12-31T00:00'")
        t.commit()
        with self.assertRaisesRegex(ValueError, "trk_equipment exists but has no row visible"):
            rules.plant_layout("2026-11-03T15:30")
        with self.assertRaisesRegex(ValueError, "no row visible"):
            rules.scope("S-RV-PACK", "2026-11-03T15:30")

    # ---- 9c. several windows and run records combine by time, not loop order
    def test_9c_deterministic_combination(self):
        c = self.copy("records-C.sqlite")
        # L263051A also recorded on SL-2: two windows apply to it.
        c.put("trk_links", "2026-11-01T06:00", source_table="mes_pack_runs", source_record_id="L263051A",
              from_id="L263051A", from_type="pack_lot", to_id="SL-2", to_type="equipment", link_type="ran_on")
        # A second, earlier start and a later end of an affected lot.
        c.put("trk_events", "2026-11-01T05:00", source_table="mes_pack_runs", source_record_id="L263051A/b",
              event_type="run_start", subject_type="pack_lot", subject_id="L263051A", location_id="LN-1")
        c.put("trk_events", "2026-11-01T15:00", source_table="mes_pack_runs", source_record_id="L263051A/c",
              event_type="run_end", subject_type="pack_lot", subject_id="L263051A", location_id="LN-1")
        c.commit()
        runs = rules._runs(C_AT, rules.plant_layout(C_AT))
        self.assertEqual((runs["L263051A"]["start"], runs["L263051A"]["end"]), ("2026-11-01T05:00", "2026-11-01T15:00"))
        at = "2026-11-05T15:00"
        expected = rules.scope("26-01159", at)
        self.assertEqual([w["machine"] for w in expected["windows"]], ["SL-1", "SL-2"])
        self.assertIn("SL-1 and SL-2", expected["groups"]["L263051A"]["why"])
        visible = q._visible
        with patch.object(q, "_visible", side_effect=lambda *a, **k: list(reversed(visible(*a, **k)))):
            self.assertEqual(rules.scope("26-01159", at), expected)
            self.assertEqual(rules._runs(C_AT, rules.plant_layout(C_AT))["L263051A"]["start"], "2026-11-01T05:00")

    # ---- 9d. suspects whose linked follow-ups are all negative: offered, not cleared
    def test_9d_clearance_available_is_not_applied(self):
        c = self.copy("records-C.sqlite")
        changed = c.db.execute(
            "UPDATE trk_evidence SET value='not_detected', detail=json_set(detail,'$.listeria_spp','not_detected') "
            "WHERE kind='swab_result' AND value='detected' AND subject_id='SL-1' "
            "AND json_extract(detail,'$.programme')='follow_up'").rowcount
        self.assertGreater(changed, 0)
        c.commit()
        at = "2026-11-05T15:35"
        actual = rules.scope("26-01159", at)
        self.assertEqual(actual["phase"], "pack_first")
        self.assertEqual(actual["counts"]["suspect"], 7)
        offered = {x["lot_id"] for x in actual["clearance_available"]}
        self.assertEqual(offered, set(actual["suspect"]))
        self.assertTrue(all("SL-1" in x["equipment"] for x in actual["clearance_available"]))
        q.use_db(RECORDS["records-C.sqlite"])
        self.assertEqual(rules.scope("26-01159", C_AT)["clearance_available"], [])

    # ---- 10. #178: lots made on the alarm machine before the window are clear, under review, not cleared
    def test_10_lots_before_the_window_are_under_review(self):
        q.use_db(RECORDS["records.sqlite"])
        actual = rules.scope("26-01159", A_AT)
        window = actual["windows"][0]
        runs = rules._runs(A_AT, rules.plant_layout(A_AT))
        before = sorted(i for i, r in runs.items() if window["machine"] in r["machines"]
                        and r["start"] <= window["from"])
        self.assertTrue(before)
        self.assertEqual(actual["under_review"], before)
        self.assertTrue(set(before) <= set(actual["clear"]))
        self.assertEqual(sum(actual["counts"].values()), len(actual["groups"]))
        for lot in before:
            self.assertIn("under review by the QA manager", actual["groups"][lot]["why"])
        others = [i for i in actual["clear"] if i not in before]
        self.assertTrue(others)
        self.assertFalse(any("under review" in actual["groups"][i]["why"] for i in others))

    # ---- 11. #188: a finding away from product gets a follow-up, from the records only
    def test_11_finding_follow_up_open_then_reswabbed(self):
        t = self.copy("twin.sqlite")
        t.swab("S-RV-DR9", "HALL-A", "2026-11-01T10:30", "2026-11-02T08:00", site="drain 9", zone=3)
        t.commit()
        def follow(at):
            (f,) = [a for a in rules.alarms_read(at) if a["sample_id"] == "S-RV-DR9"]
            self.assertEqual(f["classification"], "finding")
            return f["follow_up"]
        first = follow("2026-11-02T09:00")
        self.assertEqual((first["state"], first["reswab"]), ("open", None))
        self.assertIn("re-clean drain 9 of HALL-A", first["proposal"])
        self.assertIn("A person decides", first["proposal"])
        t.swab("S-RV-DR9B", "HALL-A", "2026-11-02T10:30", "2026-11-03T08:00", value="not_detected",
               site="drain 9", zone=3, programme="follow_up")
        t.commit()
        self.assertEqual(follow("2026-11-03T07:59")["state"], "open")
        done = follow("2026-11-03T09:00")
        self.assertEqual((done["state"], done["reswab"]["sample_id"]), ("re-swabbed: not detected", "S-RV-DR9B"))
        t.swab("S-RV-DR9C", "HALL-A", "2026-11-03T10:30", "2026-11-04T08:00", site="drain 9", zone=3,
               programme="follow_up")
        t.commit()
        self.assertTrue(follow("2026-11-04T09:00")["state"].startswith("re-swabbed: detected again"))
        self.assertFalse(any(a["classification"] == "alarm" and a["sample_id"].startswith("S-RV-DR9")
                             for a in rules.detect("2026-11-04T09:00")))


def scope_report():
    """New counts with the reason per lot for the two fixtures (evidence file)."""
    out = []
    for name, at in (("records.sqlite", A_AT), ("records-C.sqlite", C_AT),
                     ("records-C.sqlite", "2026-11-05T15:35")):
        q.use_db(RECORDS[name])
        s = rules.scope("26-01159", at)
        out.append({"db": name, "as_of": at, "phase": s["phase"], "counts": s["counts"],
                    "layout_source": s["layout_source"],
                    "lots": {i: [s["groups"][i]["g"], s["groups"][i]["why"]]
                             for i in s["affected"] + s["uncertain"] + s["suspect"]},
                    "narrowing_available": s["narrowing_available"],
                    "clearance_available": s["clearance_available"],
                    "grater_windows": s["grater_windows"], "uncertainty_windows": s["uncertainty_windows"]})
        print("SCOPE", name, at, s["phase"], json.dumps(s["counts"]))
    q.use_db()
    (OUT / "scopes-new.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    outcome = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    scope_report()
    sys.exit(not outcome.wasSuccessful())
