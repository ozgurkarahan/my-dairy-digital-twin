"""Stage-1 acceptance on frozen synthetic fixtures and isolated temporal records.

Only this test module reads simulator answers, calendar metadata and expect.
Scratch databases are made beside this file and removed after each test.
"""

from contextlib import contextmanager
from datetime import datetime, timedelta
import json
from pathlib import Path
import sqlite3
import sys
import unittest
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402  (puts backend/twin and deck/sim on the import path)
paths = _support.paths
# Scratch databases and evidence go to the group's output folder; the group sets it too.
STAGE = _support.out("stage1")
sys.dont_write_bytecode = True
import query_records as q
import twin_rules as rules

SIM = json.loads((paths.LEGACY_RECORDS.parent / "sim-events.js").read_text(
    encoding="utf-8").split("=", 1)[1].strip().rstrip(";"))
ASSUMPTIONS = json.loads(paths.LEGACY_ASSUMPTIONS.read_text(encoding="utf-8"))
BASE = datetime.fromisoformat(SIM["meta"]["day0_date"]) + timedelta(days=SIM["meta"]["firstDay"])
END = (BASE + timedelta(minutes=SIM["meta"]["tEnd"])).isoformat(timespec="minutes")
GROUPS = ("affected", "uncertain", "suspect", "clear")
# Review fix 5 (15 Nov 2026): these four alarm A grated lots were uncertain;
# GR-5 took affected offcuts from 2026-10-31T06:25 (L263045A) and has no later
# verified clean visible, so they are affected.
GRATER_AFFECTED_A = {"L263065A", "L263065B", "L263075A", "L263075B"}


def clock(minutes):
    return (BASE + timedelta(minutes=minutes)).isoformat(timespec="minutes")


def primary(as_of):
    return next(r for r in rules.detect(as_of) if r["report_id"] == "26-01159")


def fixture_farms(ids):
    lots = {l["id"]: l for l in SIM["lots"]}
    make = {m["id"]: m for m in SIM["makeHistory"]}
    result = set()
    seen = set()

    def visit(i):
        if i in seen:
            return
        seen.add(i)
        lot = lots[i]
        for m in lot["makeLots"]:
            for tanker in make[m]["tankers"]:
                result.update(tanker["farms"])
        for source in lot["offcutSources"] or []:
            visit(source)
    for i in ids:
        visit(i)
    return sorted(result)


def fixture_customers(ids, world, minute):
    variant = SIM["scenarioTrucks"].get(world)
    trucks = SIM["trucks"]
    lots = dict(enumerate(SIM["lots"]))
    for i, changes in SIM["scenarioLots"].get(world, {}).items():
        if changes is None:
            lots.pop(int(i), None)
        else:
            lots[int(i)] = dict(lots.get(int(i), {}), **changes)
    if variant:
        trucks = [t for t in trucks if t["id"] not in variant["drop"]] + variant["trucks"]
    return sorted({t["location"] for t in trucks if t["depart"] <= minute
                   and any(lots[i]["id"] in ids for i, qty in t["lots"] if qty)})


def production_times(as_of):
    return {r["subject_id"]: r["t_event"] for r in q._visible(
        "trk_events", as_of, "subject_type='pack_lot' AND event_type='run_start'")}


def unbounded_uncertain(actual, as_of):
    links = q._visible("trk_links", as_of)
    lines = {r["from_id"]: r["to_id"] for r in links
             if r["link_type"] == "ran_on" and r["to_id"].startswith("LN-")}
    recorded = {r["to_id"] for r in links if r["link_type"] == "offcut_from"}
    affected_lines = {lines[i] for i in actual["affected"]}
    return sorted(i for i in actual["groups"] if i not in recorded
                  and i not in actual["affected"]
                  and affected_lines.intersection(rules.plant_layout()[lines[i]]["feeders"]))


def recorded_c_first_farms(as_of):
    links = q._visible("trk_links", as_of)
    makes = {r["from_id"] for r in links
             if r["link_type"] == "cut_from" and r["to_id"] == "L263051A"}
    tankers = {r["from_id"] for r in links
               if r["link_type"] == "made_from" and r["to_id"] in makes}
    return sorted({r["from_id"] for r in links
                   if r["link_type"] == "collected_from" and r["to_id"] in tankers})


@contextmanager
def scratch():
    q.use_db()
    schemas = [q._conn().execute("SELECT sql FROM sqlite_master WHERE name=?", (t,)).fetchone()[0]
               for t in q.TRK_TABLES]
    path = STAGE / "temporal-test.sqlite"
    if path.exists():
        raise RuntimeError("Refusing to overwrite an existing scratch database")
    db = sqlite3.connect(path)
    try:
        for schema in schemas:
            db.execute(schema)
        yield db, path
    finally:
        q.use_db()
        db.close()
        path.unlink()


def row(db, table, rid, t, **fields):
    values = dict(source="Synthetic test", source_table="test", source_record_id=rid,
                  t_event=t, t_recorded=t)
    values.update(fields)
    if "detail" in values:
        values["detail"] = json.dumps(values["detail"])
    db.execute("INSERT INTO %s (%s) VALUES (%s)" % (
        table, ",".join(values), ",".join("?" for _ in values)), list(values.values()))


def result(db, rid, t, value="detected", sample="S-test", machine="SL-3", **kwargs):
    detail = dict(sample=sample, zone=1, site="blade", programme="routine")
    detail.update(kwargs.pop("detail", {}))
    row(db, "trk_evidence", rid, t, subject_type="equipment", subject_id=machine,
        kind="swab_result", value=value, report_id=sample, version=kwargs.pop("version", 1),
        stage="presumptive", detail=detail, **kwargs)


def run(db, lot, start, end=None, machine="SL-3", line="LN-3"):
    row(db, "trk_events", lot, start, event_type="run_start", subject_type="pack_lot",
        subject_id=lot, location_id=line)
    for equipment in (machine, line):
        row(db, "trk_links", lot, start, from_id=lot, from_type="pack_lot",
            to_id=equipment, to_type="equipment", link_type="ran_on")
    if end:
        row(db, "trk_events", lot, end, event_type="run_end", subject_type="pack_lot",
            subject_id=lot, location_id=line)


SITES = {"SL": ("blade", "infeed belt", "outfeed chute"), "GR": ("drum", "infeed belt", "outfeed chute")}


def check_swabs(db, cid, machine, verified):
    # Review fix 7 (15 Nov 2026): a verified clean needs every required site
    # reported negative, with an explicit Listeria spp. result.
    for site in SITES[machine[:2]]:
        tag = site.replace(" ", "-")
        result(db, cid + "-check-" + tag, verified, "not_detected", sample=cid + "-sample-" + tag,
               machine=machine, linked_record=cid,
               detail={"site": site, "listeria_spp": "not_detected", "programme": "check_after_clean"})


def clean(db, cid, machine, end, verified):
    start = (datetime.fromisoformat(end) - timedelta(minutes=30)).isoformat(timespec="minutes")
    row(db, "trk_evidence", cid, start, kind="cleaning", value="deep",
        subject_type="equipment", subject_id=machine, source_table="cip_manual_cleans",
        detail={"signed_by": "sanitation", "t_end": end,
                "steps": [["scrub", 1, "sanitation", end]]})
    for event, time in (("clean_start", start), ("clean_end", end)):
        row(db, "trk_events", cid, time, event_type=event, subject_type="equipment",
            subject_id=machine, location_id=machine, source_table="cip_manual_cleans")
    row(db, "trk_evidence", cid, end, kind="cleaning_check",
        value="visual_and_surface_hygiene_test_pass", subject_id=machine,
        source_table="cip_manual_cleans")
    check_swabs(db, cid, machine, verified)


class FixtureTests(unittest.TestCase):
    def tearDown(self):
        q.use_db()

    def test_exact_scopes_and_expect_counts(self):
        for sc in SIM["scenarios"]:
            q.use_db(q.DB_PATHS[sc["id"]])
            expected_counts = next(s["expect"] for s in ASSUMPTIONS["scenarios"] if s["id"] == sc["id"])
            for n, fixture in enumerate(sc["scopes"], 1):
                with self.subTest(world=sc["id"], scope=n):
                    as_of = clock(fixture["signT"])
                    actual = rules.scope(primary(as_of), as_of)
                    times = production_times(as_of)
                    removed = set()
                    moved = set()
                    if sc["id"] == "A":
                        removed = {i for i, v in fixture["groups"].items()
                                   if v["g"] == "uncertain" and times[i] < actual["windows"][0]["from"]}
                        # Review fix 5 (15 Nov 2026): grated on GR-5 after affected
                        # offcuts with no verified grater clean in between.
                        moved = GRATER_AFFECTED_A
                    for g in GROUPS:
                        expected = {i for i, v in fixture["groups"].items() if v["g"] == g}
                        self.assertEqual(len(expected), fixture["counts"][g]["lots"])
                        count = expected_counts.get("scope%d" % n, {}).get(g)
                        if sc["id"] == "A" and g != "suspect":
                            count = expected_counts[g + "_lots"]
                        if count is not None:
                            self.assertEqual(len(expected), count)
                        if g == "uncertain":
                            self.assertTrue(moved <= expected)
                            expected -= removed | moved
                        elif g == "affected":
                            expected |= moved
                        elif g == "clear":
                            expected |= removed
                        self.assertEqual(set(actual[g]) & set(fixture["groups"]), expected)
                    self.assertTrue(all(actual["groups"][i]["why"] for i in actual["groups"]))
                    self.assertEqual(actual["phase"], "pack_first" if sc["id"] == "C" and n == 1 else "machine")

    def test_alarm_timing_drains_and_prealarm_scope(self):
        for sc in SIM["scenarios"]:
            with self.subTest(world=sc["id"]):
                q.use_db(q.DB_PATHS[sc["id"]])
                alarm = clock(sc["alarmT"])
                before = clock(sc["alarmT"] - 1)
                self.assertEqual([x for x in rules.detect(before) if x["classification"] == "alarm"], [])
                for trigger in ("26-01159", {"sample_id": primary(alarm)["sample_id"]}):
                    self.assertEqual(rules.scope(trigger, before)["groups"], {})
                self.assertEqual(primary(alarm)["t_recorded"], alarm)
                findings = [r for r in rules.detect(END) if r["classification"] == "finding"]
                self.assertEqual(len(findings), 3)
                self.assertTrue(all(_["evidence"]["detail"]["zone"] == 3 for _ in findings))

    def test_c_followup_changes_scope_at_result_not_signature(self):
        q.use_db(q.DB_PATHS["C"])
        before, after = "2026-11-05T14:59", "2026-11-05T15:00"
        self.assertEqual(rules.scope("26-01159", before)["counts"]["suspect"], 7)
        actual = rules.scope("26-01159", after)
        self.assertEqual(actual["counts"]["affected"], 8)
        self.assertEqual(actual["counts"]["suspect"], 0)
        self.assertEqual(actual["confirmation"][0]["equipment"], "SL-1")
        self.assertEqual(actual["confirmation"][0]["evidence"]["detail"]["programme"], "follow_up")

    def test_drain_confirmations_remain_findings_not_alarms(self):
        for world, path in q.DB_PATHS.items():
            q.use_db(path)
            corrections = [dict(r) for r in q._conn().execute(
                "SELECT report_id,t_recorded FROM trk_evidence "
                "WHERE supersedes IS NOT NULL AND value='not_detected' AND kind='swab_result'")]
            tested = 0
            for correction in corrections:
                before = (datetime.fromisoformat(correction["t_recorded"]) - timedelta(minutes=1)).isoformat(timespec="minutes")
                prior = [r for r in rules.detect(before) if r["report_id"] == correction["report_id"]]
                if prior:
                    tested += 1
                    self.assertEqual(prior[0]["classification"], "finding")
                    current = next(r for r in rules.detect(correction["t_recorded"])
                                   if r["report_id"] == correction["report_id"])
                    self.assertEqual(current["classification"], "finding")
                    self.assertEqual(rules.scope(prior[0], correction["t_recorded"])["groups"], {})
            self.assertEqual(tested, 3, world)

    def test_full_trace_fixture_farms_customers_and_pallets(self):
        for sc in SIM["scenarios"]:
            q.use_db(q.DB_PATHS[sc["id"]])
            for fixture in sc["scopes"]:
                with self.subTest(world=sc["id"], minute=fixture["signT"]):
                    as_of = clock(fixture["signT"])
                    ids = {i for i, v in fixture["groups"].items() if v["g"] == "affected"}
                    actual = rules.trace(ids, as_of)
                    with self.subTest(check="farms"):
                        if sc["id"] == "C" and ids == {"L263051A"}:
                            self.assertEqual(actual["farms"], recorded_c_first_farms(as_of))
                            self.assertEqual(len(actual["farms"]), 6)
                            self.assertEqual(len(fixture_farms(ids)), 10)
                            self.assertTrue(set(actual["farms"]) < set(fixture_farms(ids)))
                        else:
                            self.assertEqual(actual["farms"], fixture_farms(ids))
                    with self.subTest(check="customers"):
                        self.assertEqual(actual["customers"], fixture_customers(ids, sc["id"], fixture["signT"]))
                    expected_pallets = {p["pallet_id"] for i in ids for p in q.wms_pallets(i, as_of)}
                    self.assertEqual(set(actual["pallets"]), expected_pallets)
                    self.assertTrue(actual["make_lots"])
                    self.assertTrue(actual["tanker_runs"])
                    self.assertTrue(any(e["link_type"] == "loaded_on" for e in actual["links"]))

    def test_time_bound_removes_history_and_eight_display_lots(self):
        q.use_db(q.DB_PATHS["A"])
        sc = SIM["scenarios"][0]
        as_of = clock(sc["signT"])
        actual = rules.scope("26-01159", as_of)
        extras = {i for i in actual["uncertain"] if i not in sc["groups"]}
        self.assertEqual(extras, set())
        before = unbounded_uncertain(actual, as_of)
        # Review fix 5: 196 -> 192 and 8 -> 4 (four grated lots are now affected).
        self.assertEqual(len(before), 192)
        self.assertEqual(actual["counts"]["uncertain"], 4)
        self.assertTrue(GRATER_AFFECTED_A <= set(actual["affected"]))
        times = production_times(as_of)
        removed = set(before) - set(actual["uncertain"])
        self.assertEqual(len(removed), 188)
        self.assertTrue(all(times[i] < actual["windows"][0]["from"] for i in removed))
        self.assertEqual(removed & set(sc["groups"]), {
            "L262985A", "L262985B", "L262995A", "L262995B",
            "L263005A", "L263005B", "L263015A", "L263015B"})
        self.assertTrue(removed <= set(actual["clear"]))
        self.assertEqual(set(actual["affected"]) - set(sc["groups"]), set())
        self.assertTrue(set(i for i, v in sc["groups"].items() if v["g"] == "clear") <= set(actual["clear"]))
        self.assertIsNone(actual["uncertainty_windows"][0]["to"])
        # Review fix 6: no grater-clean bound; no keeping time recorded.
        self.assertIn("open to as_of", actual["uncertainty_windows"][0]["basis"])

    def test_runtime_ignores_answer_keys_cases_and_decisions(self):
        q.use_db(q.DB_PATHS["C"])
        as_of = "2026-11-05T15:35"
        expected = rules.scope("26-01159", as_of)
        visible = q._visible

        def guarded(table, t, where="", params=()):
            rows = visible(table, t, where, params)
            return [r for r in rows if not r["source_table"].startswith("qms_")]
        only_master = {"plant": {"lines": ASSUMPTIONS["plant"]["lines"]}}
        with patch.object(q, "_visible", side_effect=guarded), patch.object(rules.json, "load", return_value=only_master):
            self.assertEqual(rules.scope("26-01159", as_of), expected)

    def test_order_determinism(self):
        q.use_db(q.DB_PATHS["A"])
        as_of = "2026-11-03T15:35"
        expected = rules.scope("26-01159", as_of)
        traced = rules.trace(expected["affected"], as_of)
        visible = q._visible
        with patch.object(q, "_visible", side_effect=lambda *a, **k: list(reversed(visible(*a, **k)))):
            self.assertEqual(rules.scope("26-01159", as_of), expected)
            self.assertEqual(rules.trace(reversed(expected["affected"]), as_of), traced)


class TemporalTests(unittest.TestCase):
    def test_uncertainty_bounds_are_inclusive_and_clean_verification_is_as_of(self):
        # Review fix 6 (15 Nov 2026): a verified grater clean no longer bounds
        # uncertain grated lots (cleaning the grater does not destroy offcuts in
        # the cold store). Was: at 12:00 "after-clean" clear, bound 11:00.
        with scratch() as (db, path):
            clean(db, "slicer-clean", "SL-3", "2026-01-02T08:00", "2026-01-02T08:30")
            result(db, "alarm", "2026-01-02T10:00")
            run(db, "source", "2026-01-02T09:00", "2026-01-02T10:00")
            for lot, time in (("before", "07:59"), ("at-start", "08:00"),
                              ("during", "09:30"), ("after-stop", "10:01"),
                              ("at-clean", "11:00"), ("after-clean", "11:01")):
                run(db, lot, "2026-01-02T" + time, machine="GR-5", line="LN-5")
            clean(db, "grater-clean", "GR-5", "2026-01-02T11:00", "2026-01-02T12:00")
            db.commit()
            q.use_db(path)
            waiting = rules.scope("S-test", "2026-01-02T11:59")
            self.assertEqual(set(waiting["uncertain"]),
                             {"at-start", "during", "after-stop", "at-clean", "after-clean"})
            self.assertIsNone(waiting["uncertainty_windows"][0]["to"])
            later = rules.scope("S-test", "2026-01-02T12:00")
            self.assertEqual(set(later["uncertain"]),
                             {"at-start", "during", "after-stop", "at-clean", "after-clean"})
            self.assertEqual(set(later["clear"]), {"before"})
            self.assertIsNone(later["uncertainty_windows"][0]["to"])
            self.assertEqual(later["uncertainty_windows"][0]["effective_to"], "2026-01-02T12:00")
            self.assertIn("open to as_of", later["uncertainty_windows"][0]["basis"])

    def test_running_lots_grow_short_stops_do_not_end_window_run_end_does(self):
        with scratch() as (db, path):
            result(db, "alarm", "2026-01-02T10:00")
            run(db, "one", "2026-01-02T09:00")
            row(db, "trk_events", "brief", "2026-01-02T10:01", event_type="stop",
                subject_type="pack_lot", subject_id="one", location_id="LN-3", status="started")
            run(db, "two", "2026-01-02T10:02", "2026-01-02T10:05")
            run(db, "three", "2026-01-02T11:00")
            db.commit()
            q.use_db(path)
            early = rules.scope("S-test", "2026-01-02T10:00")
            short = rules.scope("S-test", "2026-01-02T10:01")
            growing = rules.scope("S-test", "2026-01-02T10:02")
            ended = rules.scope("S-test", "2026-01-02T10:30")
            resumed = rules.scope("S-test", "2026-01-02T11:00")
            self.assertEqual(early["affected"], ["one"])
            self.assertEqual(short["windows"][0]["to"], "2026-01-02T10:01")
            self.assertTrue(short["windows"][0]["running"])
            self.assertEqual(growing["affected"], ["one", "two"])
            self.assertEqual(ended["windows"][0]["to"], "2026-01-02T10:05")
            self.assertFalse(ended["windows"][0]["running"])
            self.assertEqual(resumed["affected"], ["one", "three", "two"])
            self.assertEqual(resumed["windows"][0]["to"], "2026-01-02T11:00")

    def test_clean_needs_visible_negative_linked_check_and_completed_steps(self):
        with scratch() as (db, path):
            for cid, date in (("old", "2026-01-01"), ("new", "2026-01-02")):
                row(db, "trk_evidence", cid, date + "T05:00", kind="cleaning", value="deep",
                    subject_type="equipment", subject_id="SL-3",
                    source_table="cip_manual_cleans",
                    detail={"signed_by": "sanitation", "t_end": date + "T05:30",
                            "steps": [["scrub", 1, "sanitation", date + "T05:30"]]})
                for event, time in (("clean_start", "05:00"), ("clean_end", "05:30")):
                    row(db, "trk_events", cid, date + "T" + time, event_type=event,
                        subject_type="equipment", subject_id="SL-3", location_id="SL-3",
                        source_table="cip_manual_cleans")
                row(db, "trk_evidence", cid, date + "T05:40", kind="cleaning_check",
                    value="visual_and_surface_hygiene_test_pass", subject_id="SL-3",
                    source_table="cip_manual_cleans")
            check_swabs(db, "old", "SL-3", "2026-01-01T06:00")
            check_swabs(db, "new", "SL-3", "2026-01-02T12:00")
            result(db, "alarm", "2026-01-02T10:00")
            run(db, "before-new", "2026-01-01T09:00", "2026-01-01T15:00")
            run(db, "after-new", "2026-01-02T09:00")
            db.commit()
            q.use_db(path)
            early = rules.scope("S-test", "2026-01-02T11:59")
            self.assertEqual(early["affected"], ["after-new", "before-new"])
            self.assertEqual(early["narrowing_available"], [])
            # Review fix 2 (15 Nov 2026): the "new" clean is verified only at
            # 12:00, after the first report (10:00). Was: affected ["after-new"].
            # The scope keeps the wider list and offers the narrowing instead.
            later = rules.scope("S-test", "2026-01-02T12:00")
            self.assertEqual(later["affected"], ["after-new", "before-new"])
            self.assertEqual([(n["clean_id"], n["lots_cleared"]) for n in later["narrowing_available"]],
                             [("new", ["before-new"])])
            q.use_db()
            db.execute("UPDATE trk_evidence SET detail=? WHERE kind='cleaning' AND source_record_id='new'",
                       (json.dumps({"signed_by": "sanitation", "steps": [["scrub", 0, None, None]]}),))
            db.commit()
            q.use_db(path)
            unsigned = rules.scope("S-test", "2026-01-02T12:00")
            self.assertEqual(unsigned["affected"], ["after-new", "before-new"])
            self.assertEqual(unsigned["narrowing_available"], [])

    def test_supersession_is_scoped_by_source_table_and_recorded_time(self):
        with scratch() as (db, path):
            result(db, "v1", "2026-01-02T10:00")
            result(db, "v2", "2026-01-02T12:00", "not_detected", version=2, supersedes="v1")
            run(db, "one", "2026-01-02T09:00")
            row(db, "trk_lots", "v1", "2026-01-02T09:00", lot_id="one", lot_type="pack_lot")
            db.commit()
            q.use_db(path)
            old = rules.detect("2026-01-02T11:59")[0]
            self.assertEqual(rules.scope(old, "2026-01-02T11:59")["affected"], ["one"])
            self.assertEqual(rules.detect("2026-01-02T12:00"), [])
            self.assertEqual(rules.scope(old, "2026-01-02T12:00")["groups"], {})
            self.assertEqual(len(q._visible("trk_lots", "2026-01-02T12:00")), 1)
            self.assertEqual(rules.scope(old, "2026-01-02T11:59")["affected"], ["one"])

    def test_trace_does_not_follow_shared_ancestors_to_sibling_customers(self):
        with scratch() as (db, path):
            for rid, a, at, b, bt, kind in (
                ("f", "farm", "farm", "tanker", "tanker_run", "collected_from"),
                ("m", "tanker", "tanker_run", "make", "make_lot", "made_from"),
                ("a", "make", "make_lot", "wanted", "pack_lot", "cut_from"),
                ("b", "make", "make_lot", "sibling", "pack_lot", "cut_from"),
                ("p", "wanted", "pack_lot", "pallet", "pallet", "on_pallet"),
                ("s", "sibling", "pack_lot", "bad-pallet", "pallet", "on_pallet"),
            ):
                row(db, "trk_links", rid, "2026-01-01T09:00", from_id=a, from_type=at,
                    to_id=b, to_type=bt, link_type=kind)
            for lot, customer in (("wanted", "customer"), ("sibling", "bad-customer")):
                row(db, "trk_deliveries", lot, "2026-01-02T09:00", lot_id=lot,
                    customer_gln=customer, delivery_id=lot)
            db.commit()
            q.use_db(path)
            before = rules.trace({"wanted"}, "2026-01-01T10:00")
            after = rules.trace({"wanted"}, "2026-01-02T10:00")
            self.assertEqual(before["customers"], [])
            self.assertEqual(after["farms"], ["farm"])
            self.assertEqual(after["customers"], ["customer"])
            self.assertEqual(after["pallets"], ["pallet"])
            self.assertNotIn("sibling", [n["id"] for n in after["nodes"]])


def acceptance_evidence():
    output = {"synthetic": True, "cases": []}
    for sc in SIM["scenarios"]:
        q.use_db(q.DB_PATHS[sc["id"]])
        for n, fixture in enumerate(sc["scopes"], 1):
            as_of = clock(fixture["signT"])
            actual = rules.scope("26-01159", as_of)
            traced = rules.trace(actual["affected"], as_of)
            extras = {i: v for i, v in actual["groups"].items()
                      if i not in fixture["groups"] and v["g"] != "clear"}
            entry = {"world": sc["id"], "scope": n, "as_of": as_of,
                     "counts": actual["counts"], "total": len(actual["groups"]),
                     "fixture_counts": fixture["counts"], "affected": actual["affected"],
                     "uncertain": actual["uncertain"], "suspect": actual["suspect"],
                     "extra_nonclear": extras, "farms": traced["farms"],
                     "customers": traced["customers"], "pallet_count": len(traced["pallets"]),
                     "make_lot_count": len(traced["make_lots"]),
                     "tanker_run_count": len(traced["tanker_runs"]),
                     "simulator_farms": fixture_farms(set(actual["affected"])),
                     "farm_parity": traced["farms"] == fixture_farms(set(actual["affected"])),
                     "windows": [{k: w[k] for k in ("machine", "from", "to", "running", "stop_basis")}
                                 for w in actual["windows"]]}
            entry["uncertainty_windows"] = actual["uncertainty_windows"]
            if sc["id"] == "A":
                before = unbounded_uncertain(actual, as_of)
                times = production_times(as_of)
                removed = sorted(set(before) - set(actual["uncertain"]))
                entry["time_bound"] = {
                    "uncertain_before": len(before), "uncertain_after": len(actual["uncertain"]),
                    "display_uncertain_before": fixture["counts"]["uncertain"]["lots"],
                    "display_uncertain_after": len(set(actual["uncertain"]) & set(fixture["groups"])),
                    "removed": [{"lot": i, "production_start": times[i],
                                 "simulator_uncertain": i in fixture["groups"],
                                 "reason": actual["groups"][i]["why"]} for i in removed]}
                print("TIME BOUND", json.dumps({k: v for k, v in entry["time_bound"].items() if k != "removed"}))
                print("Removed simulator-uncertain lots:", [(i, times[i]) for i in removed if i in fixture["groups"]])
            if sc["id"] == "C" and n == 1:
                entry["recorded_farms"] = recorded_c_first_farms(as_of)
                entry["records_farm_parity"] = traced["farms"] == entry["recorded_farms"]
            output["cases"].append(entry)
            print("ACCEPTANCE", sc["id"], n, as_of, "all-history", actual["counts"],
                  "extra nonclear", len(extras), "farms", len(traced["farms"]),
                  "customers", len(traced["customers"]), "pallets", len(traced["pallets"]))
            if not entry["farm_parity"]:
                print("KNOWN FROZEN-FIXTURE DIFFERENCE: C first scope named lot traces to six farms in the DB,"
                      " ten in sim makeHistory. Final C eight-lot farm/customer set parity is exact."
                      " No runtime answer import or fixture edit was used.")
    (STAGE / "acceptance-evidence.json").write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
    print("Every extra nonclear lot and its reason: acceptance-evidence.json")
    q.use_db()


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    outcome = unittest.TextTestRunner(verbosity=2).run(suite)
    acceptance_evidence()
    sys.exit(not outcome.wasSuccessful())
