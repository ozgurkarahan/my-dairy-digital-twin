"""Stage 2b checks 1 and 2: the engine suite (repeatable, resumable, the plant state beside the records)
and the mass balance of the rebuilt history. Synthetic data.

  python -B tests/twin/stage-2b/test_stage2b.py                    builds candidates in tests/_out/stage2b/build/
  TWIN_2B_HISTORY=<records.sqlite> python -B ... test_stage2b.py   checks an existing history instead (no build)

The candidate history is build/full-1.sqlite with build/full-1-plant-state.sqlite. The group
tests/twin/groups/stage2b.py sets TWIN_2B_HISTORY to the published history unless asked to build.
"""
from datetime import date, datetime, timedelta
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402  (puts backend/twin and the frozen deck/sim on the import path)

STAGE = _support.out("stage2b")   # evidence-stage2b.json and the build/ folder
import twin_engine as engine  # noqa: E402
import query_records as q  # noqa: E402
import twin_rules as rules  # noqa: E402

BUILD = STAGE / "build"
END = "2026-11-06T18:00"
DAY30 = None
T = json.loads(_support.paths.TWIN_ASSUMPTIONS.read_text(encoding="utf-8"))
A = json.loads(_support.paths.LEGACY_ASSUMPTIONS.read_text(encoding="utf-8"))
EVIDENCE = {}


def digest(path):
    """All tables, all columns, sorted rows: one file."""
    h = hashlib.sha256()
    with sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True) as c:
        for (table,) in c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"):
            h.update(table.encode())
            rows = sorted(json.dumps(list(r), sort_keys=True, separators=(",", ":"), ensure_ascii=True)
                          for r in c.execute('SELECT * FROM "' + table + '"'))
            for row in rows:
                h.update(row.encode() + b"\n")
    return h.hexdigest()


def pair(path):
    return digest(path), digest(engine.state_path(path))


def ro(path):
    c = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    return c


def remove(path):
    for p in (Path(path), engine.state_path(path)):
        p.unlink(missing_ok=True)


class Stage2b(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        global DAY30
        BUILD.mkdir(exist_ok=True)
        cls.given = os.environ.get("TWIN_2B_HISTORY")
        cls.full = Path(cls.given) if cls.given else BUILD / "full-1.sqlite"
        cls.second, cls.resumed = BUILD / "full-2.sqlite", BUILD / "resumed.sqlite"
        if not cls.given:
            for p in (cls.full, cls.second, cls.resumed):
                remove(p)
            for p in (cls.full, cls.second):
                with engine.Engine(p) as e:
                    e.step(e.end)
            with engine.Engine(cls.resumed) as e:
                DAY30 = engine.at(e.pack_start + timedelta(days=30), 721)
                e.step(DAY30)
            mid = pair(cls.resumed)
            with engine.Engine(cls.resumed) as e:
                if pair(cls.resumed) != mid:
                    raise AssertionError("Opening the engine changed persisted state")
                e.step("2026-11-03T15:00")
            with engine.Engine(cls.resumed) as e:
                e.step(e.end)
        cls.c = ro(cls.full)
        EVIDENCE["history"] = str(cls.full)
        EVIDENCE["records_sha256"] = hashlib.sha256(cls.full.read_bytes()).hexdigest()
        EVIDENCE["plant_state_sha256"] = hashlib.sha256(engine.state_path(cls.full).read_bytes()).hexdigest()

    @classmethod
    def tearDownClass(cls):
        cls.c.close()
        q.use_db()
        (STAGE / "evidence-stage2b.json").write_text(json.dumps(EVIDENCE, indent=1, sort_keys=True) + "\n",
                                                     encoding="utf-8")

    def one(self, sql, *args):
        return self.c.execute(sql, args).fetchone()

    def all(self, sql, *args):
        return self.c.execute(sql, args).fetchall()

    # ------------------------------------------------------------ check 1: the engine suite
    def test_01_two_full_runs_and_stop_continue_equal(self):
        if self.given:
            self.skipTest("existing history checked; build comparisons ran with the candidate")
        full = pair(self.full)
        self.assertEqual(full, pair(self.second), "two full runs differ")
        self.assertEqual(full, pair(self.resumed), "stop at day 30 and at 3 Nov 15:00, then continue, differs")
        EVIDENCE["engine_runs_equal"] = {"records": full[0], "plant_state": full[1], "stops": [DAY30, "2026-11-03T15:00"]}

    def test_02_plant_state_beside_the_records(self):
        names = {r[0] for r in self.all("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertFalse({"engine_state", "engine_queue"} & names, "records file holds the plant's queue")
        with ro(engine.state_path(self.full)) as s:
            state = {r[0] for r in s.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertEqual({"engine_state", "engine_queue"}, state)
            self.assertEqual(END, s.execute("SELECT value FROM engine_state WHERE key='moment'").fetchone()[0])
            queued = s.execute("SELECT COUNT(*) FROM engine_queue").fetchone()[0]
        self.assertGreater(queued, 0)
        # The engine never opens the published pair for writing.
        for path in (engine.FROZEN, engine.FROZEN_STATE):
            with self.assertRaises(ValueError):
                engine.Engine(path)
        EVIDENCE["plant_state"] = {"tables": sorted(state), "queued_at_end": queued}

    # ------------------------------------------------------------ check 2: mass balance and realism
    def test_10_tanker_loads_once_and_fully_drawn(self):
        runs = dict(self.all("SELECT run_id,litres FROM mc_tanker_runs WHERE litres IS NOT NULL"))
        receipts = self.all("SELECT run_id,COUNT(*),SUM(litres) FROM mc_silo_receipts GROUP BY run_id")
        self.assertEqual(set(runs), {r[0] for r in receipts})
        for run, n, litres in receipts:
            self.assertEqual((1, runs[run]), (n, litres), run)
        cap = engine.value(T["tankers"]["capacity_litres"])
        self.assertLessEqual(max(runs.values()), cap)
        for sl, litres_in, out, emptied in self.all("SELECT silo_lot_id,litres_in,litres_out,t_emptied FROM mes_silo_lots"):
            got_in = self.one("SELECT SUM(litres) FROM mc_silo_receipts WHERE silo_lot_id=?", sl)[0]
            drawn = self.one("SELECT COALESCE(SUM(litres),0) FROM mes_silo_draws WHERE silo_lot_id=?", sl)[0]
            if emptied:
                self.assertEqual((got_in, got_in), (litres_in, drawn), sl)
                self.assertEqual(out, drawn, sl)
            else:
                self.assertEqual(0, drawn, sl)
        open_days = {r[0] for r in self.all("SELECT collection_date FROM mes_silo_lots WHERE t_emptied IS NULL")}
        self.assertEqual({END[:10]}, open_days, "only the last collection day may still be in the silos")
        per_day = self.all("SELECT run_date,COUNT(*),SUM(litres) FROM mc_tanker_runs GROUP BY run_date")
        EVIDENCE["tanker_loads"] = {"per_day_min": min(r[1] for r in per_day), "per_day_max": max(r[1] for r in per_day),
                                    "litres_per_day_mean": round(sum(r[2] for r in per_day) / len(per_day)),
                                    "load_litres_max": max(runs.values()), "capacity": cap, "loads": len(runs)}

    def test_11_silo_levels_within_bounds_and_cleaned(self):
        cap = engine.value(T["silos"]["capacity_litres"])
        moves = {}
        for silo, t, litres in self.all("SELECT silo_id,t_start,litres FROM mc_silo_receipts"):
            moves.setdefault(silo, []).append((t, 0, litres))
        for silo, t, litres in self.all("SELECT silo_id,t_start,litres FROM mes_silo_draws"):
            moves.setdefault(silo, []).append((t, 1, -litres))
        peak = 0
        for silo, rows in moves.items():
            level = 0
            for _, _, change in sorted(rows):
                level += change
                self.assertGreaterEqual(level, 0, silo)
                self.assertLessEqual(level, cap, silo)
                peak = max(peak, level)
        # Each emptied silo lot is cleaned in place before the silo's next lot starts filling.
        lots = self.all("SELECT silo_id,silo_lot_id,t_first_in,t_emptied,clean_cycle_id FROM mes_silo_lots "
                        "ORDER BY silo_id,t_first_in")
        hours = []
        for a, b in zip(lots, lots[1:]):
            if a[0] != b[0]:
                continue
            clean = self.one("SELECT t_start,t_end,result FROM cip_cycles WHERE cycle_id=?", a[4])
            self.assertEqual("passed", clean[2])
            self.assertTrue(a[3] < clean[0] and clean[1] <= b[2], (a, b, clean))
            hours.append((datetime.fromisoformat(a[3]) - datetime.fromisoformat(a[2])).total_seconds() / 3600)
        # A draw takes only milk unloaded before it.
        late = self.one("SELECT COUNT(*) FROM mes_silo_draws d JOIN mc_silo_receipts r USING(silo_lot_id) "
                        "WHERE r.t_end > d.t_start")[0]
        self.assertEqual(0, late)
        EVIDENCE["silos"] = {"peak_litres": peak, "capacity": cap, "silo_lots": len(lots),
                             "fill_to_empty_hours_max": round(max(hours), 1)}

    def test_12_litres_to_cheese_within_band(self):
        lo, hi = T["cheese"]["band"]
        ratios = []
        for day, kg in self.all("SELECT substr(t_start,1,10),SUM(kg) FROM mes_make_orders WHERE kg IS NOT NULL GROUP BY 1"):
            litres = self.one("SELECT SUM(d.litres) FROM mes_silo_draws d JOIN mes_make_orders o USING(make_lot_id) "
                              "WHERE substr(o.t_start,1,10)=? AND o.kg IS NOT NULL", day)[0]
            ratios.append(litres / kg)
            self.assertTrue(lo <= litres / kg <= hi, (day, litres, kg))
        collected = self.one("SELECT SUM(litres) FROM mc_tanker_runs")[0]
        drawn = self.one("SELECT SUM(litres) FROM mes_silo_draws")[0]
        in_silos = self.one("SELECT SUM(r.litres) FROM mc_silo_receipts r JOIN mes_silo_lots l USING(silo_lot_id) "
                            "WHERE l.t_emptied IS NULL")[0]
        self.assertEqual(collected, drawn + in_silos)
        # Make-lot numbers never repeat (they are a primary key in tracking too) and stay unique per year.
        self.assertEqual(self.one("SELECT COUNT(*) FROM mes_make_orders")[0],
                         self.one("SELECT COUNT(DISTINCT make_lot_id) FROM mes_make_orders")[0])
        EVIDENCE["cheese"] = {"litres_per_kg_min": round(min(ratios), 3), "litres_per_kg_max": round(max(ratios), 3),
                              "band": [lo, hi], "collected": collected, "drawn": drawn, "in_silos_at_end": in_silos}

    def test_13_farm_volume_from_cows(self):
        F = T["farms"]
        yield_ = engine.value(F["yield_litres_per_cow_day"])
        flo, fhi = engine.span(F["farm_factor"])
        dlo, dhi = engine.span(F["day_factor"])
        e = engine.Engine.__new__(engine.Engine)
        e.T = T
        farms = {r["farm_id"]: r for r in self.all("SELECT * FROM mc_farms")}
        worst = [9, 0]
        for farm, litres, day in self.all("SELECT farm_id,litres,substr(t_pickup,1,10) FROM mc_farm_pickups"):
            d = date.fromisoformat(day)
            expected = farms[farm]["herd_size"] * yield_ * (e.season(d - timedelta(days=1)) + e.season(d))
            ratio = litres / expected
            worst = [min(worst[0], ratio), max(worst[1], ratio)]
            self.assertTrue(flo * dlo - .001 <= ratio <= fhi * dhi + .001, (farm, day, ratio))
        every = {r[0] for r in self.all("SELECT collection_every_days FROM mc_farms")}
        self.assertEqual({2}, every)
        # Every second day: a farm's pickups are two days apart.
        gaps = set()
        for farm in farms:
            days = [date.fromisoformat(r[0]) for r in self.all(
                "SELECT DISTINCT substr(t_pickup,1,10) FROM mc_farm_pickups WHERE farm_id=? ORDER BY 1", farm)]
            gaps |= {(b - a).days for a, b in zip(days, days[1:])}
        self.assertEqual({2}, gaps)
        herds = [r["herd_size"] for r in farms.values()]
        # Lead's check: the mean herd of the farms drawn is within 5% of the cited national mean (245 cows),
        # and equals the measured figures recorded in the assumptions file.
        national = F["herd_size"]["national_mean"]
        mean = sum(herds) / len(herds)
        self.assertLessEqual(abs(mean - national), 0.05 * national, (mean, national))
        measured = F["herd_size"]["measured"]
        self.assertEqual((measured["farms"], measured["mean"], measured["min"], measured["max"]),
                         (len(herds), round(mean, 1), min(herds), max(herds)))
        EVIDENCE["farms"] = {"count": len(farms), "herd_mean": round(sum(herds) / len(herds), 1), "national_mean": national, "herd_min": min(herds),
                             "herd_max": max(herds), "rounds": self.one("SELECT COUNT(DISTINCT round_id) FROM mc_farms")[0],
                             "pickup_to_cows_ratio": [round(worst[0], 3), round(worst[1], 3)],
                             "allowed": [round(flo * dlo, 3), round(fhi * dhi, 3)],
                             "villages": self.one("SELECT COUNT(DISTINCT village) FROM mc_farms")[0]}

    def test_14_packs_pallets_shipped_and_stock(self):
        packed = self.one("SELECT SUM(packs) FROM mes_pack_runs WHERE t_recorded_end IS NOT NULL")[0]
        put = self.one("SELECT SUM(packs) FROM wms_handling_units")[0]
        loaded = self.one("SELECT SUM(packs) FROM wms_pallets")[0]
        store = self.one("SELECT SUM(packs) FROM wms_handling_units h WHERE NOT EXISTS "
                         "(SELECT 1 FROM wms_pallets w WHERE w.pallet_id=h.pallet_id)")[0]
        # Packs packed = packs on pallets put away (whole cases), = shipped + still in the cold store.
        self.assertEqual(packed, put)
        self.assertEqual(put, loaded + store)
        n_put = self.one("SELECT COUNT(*) FROM wms_handling_units")[0]
        n_loaded = self.one("SELECT COUNT(*) FROM wms_pallets")[0]
        n_store = self.one("SELECT COUNT(*) FROM wms_handling_units h WHERE NOT EXISTS "
                           "(SELECT 1 FROM wms_pallets w WHERE w.pallet_id=h.pallet_id)")[0]
        self.assertEqual(n_put, n_loaded + n_store)
        # A loaded pallet keeps its number and SSCC.
        self.assertEqual(0, self.one("SELECT COUNT(*) FROM wms_pallets w LEFT JOIN wms_handling_units h USING(pallet_id) "
                                     "WHERE h.pallet_id IS NULL OR h.sscc<>w.sscc OR h.lot_id<>w.lot_id OR h.packs<>w.packs")[0])
        # Per lot: put away = its packs; goods receipt = its packs; batch status carries the quantity.
        self.assertEqual(0, self.one("SELECT COUNT(*) FROM mes_pack_runs m WHERE m.t_recorded_end IS NOT NULL AND m.packs>0 AND "
                                     "m.packs<>(SELECT SUM(packs) FROM wms_handling_units h WHERE h.lot_id=m.lot_id)")[0])
        self.assertEqual(0, self.one("SELECT COUNT(*) FROM mes_pack_runs m WHERE m.t_recorded_end IS NOT NULL AND m.packs>0 AND "
                                     "m.packs<>(SELECT packs FROM erp_goods_receipts g WHERE g.batch=m.lot_id "
                                     "AND g.stock_type='unrestricted')")[0])
        self.assertEqual(0, self.one("SELECT COUNT(*) FROM erp_batch_status s JOIN mes_pack_runs m ON m.lot_id=s.batch "
                                     "WHERE s.packs IS NULL OR s.packs<>m.packs")[0])
        # Nothing loaded before it exists; nothing shipped before the lot ended.
        self.assertEqual(0, self.one("SELECT COUNT(*) FROM wms_pallets w JOIN wms_handling_units h USING(pallet_id) "
                                     "WHERE w.t_load_start<=h.t_put_away")[0])
        self.assertEqual(0, self.one("SELECT COUNT(*) FROM erp_delivery_lines l JOIN erp_deliveries d USING(delivery_id) "
                                     "JOIN mes_pack_runs m ON m.lot_id=l.lot_id WHERE d.t_goods_issue<=m.t_end")[0])
        self.assertEqual(0, self.one("SELECT COUNT(*) FROM mes_consumption c JOIN mes_make_orders o ON o.make_lot_id=c.input_lot_id "
                                     "WHERE c.t_scanned<o.t_end")[0])
        self.assertEqual(0, self.one("SELECT COUNT(*) FROM mes_silo_draws d JOIN mes_make_orders o USING(make_lot_id) "
                                     "WHERE d.t_start<o.t_start")[0])
        # Every lot shipped: whatever is in the cold store at the end was put away after the last planning.
        self.assertEqual(0, self.one("SELECT COUNT(*) FROM wms_handling_units h WHERE h.t_put_away<'2026-11-06T00:00' "
                                     "AND NOT EXISTS (SELECT 1 FROM wms_pallets w WHERE w.pallet_id=h.pallet_id)")[0])
        # Proof of delivery: each product's own packs per case.
        ppc = {r[0]: r[1] for r in self.all("SELECT material_no,packs_per_case FROM erp_materials WHERE packs_per_case>0")}
        for truck, cases in self.all("SELECT shipment_id,cases_delivered FROM tms_pod"):
            want = sum(p // ppc[m] for p, m in self.all(
                "SELECT w.packs,h.material_no FROM wms_pallets w JOIN wms_handling_units h USING(pallet_id) "
                "WHERE w.truck_id=?", truck))
            self.assertEqual(want, cases, truck)
        EVIDENCE["warehouse"] = {"packs_packed": packed, "pallets_put_away": n_put, "pallets_loaded": n_loaded,
                                 "pallets_in_cold_store_at_end": n_store, "packs_in_cold_store_at_end": store,
                                 "lots": self.one("SELECT COUNT(*) FROM mes_pack_runs")[0]}

    def test_15_no_record_before_its_event(self):
        pairs = {
            "mes_make_orders": [("t_start", "t_recorded_start"), ("t_end", "t_recorded_end")],
            "mes_pack_runs": [("t_start", "t_recorded_start"), ("t_end", "t_recorded_end")],
            "mes_pasteurisation": [("t_start", "t_recorded_start"), ("t_end", "t_recorded_end")],
            "mes_stops": [("t_start", "t_recorded_start"), ("t_end", "t_recorded_end")],
            "cip_manual_cleans": [("t_start", "t_recorded_start"), ("t_end", "t_recorded_end"),
                                  ("t_pre_start_check", "t_recorded_check")],
            "cip_cycles": [("t_start", "t_recorded_start"), ("t_end", "t_recorded_end")],
            "lims_samples": [("t_taken", "t_recorded")], "lims_results": [("t_issued", "t_recorded")],
            "lims_submissions": [("t_sent", "t_recorded")],
            "mc_tanker_runs": [("t_arrive", "t_recorded_start"), ("t_unload_end", "t_recorded_end")],
            "mc_farm_pickups": [("t_pickup", "t_recorded")], "mc_silo_receipts": [("t_end", "t_recorded")],
            "mes_silo_lots": [("t_first_in", "t_recorded_start"), ("t_emptied", "t_recorded_end")],
            "mes_silo_draws": [("t_end", "t_recorded")], "wms_handling_units": [("t_put_away", "t_recorded")],
            "erp_goods_receipts": [("t_posted", "t_recorded")], "wms_pallets": [("t_load_start", "t_recorded")],
            "wms_stock_moves": [("t_event", "t_recorded")], "forms_offcut_sheets": [("t_written", "t_recorded")],
            "erp_deliveries": [("t_goods_issue", "t_recorded_issue"), ("t_delivered", "t_recorded_delivered")],
            "erp_batch_status": [("t_effective", "t_recorded")], "tms_pod": [("t_signed", "t_recorded")],
        }
        for table, cols in pairs.items():
            for event, recorded in cols:
                self.assertEqual(0, self.one('SELECT COUNT(*) FROM %s WHERE %s IS NOT NULL AND %s < %s'
                                             % (table, recorded, recorded, event))[0], (table, event, recorded))
        self.assertEqual(0, self.one("SELECT COUNT(*) FROM lims_results r JOIN lims_samples s USING(sample_id) "
                                     "WHERE r.t_issued<=s.t_taken OR r.t_received<s.t_taken")[0])
        for table in q.TRK_TABLES + ("trk_pallets", "trk_farms"):
            self.assertEqual(0, self.one("SELECT COUNT(*) FROM %s WHERE t_recorded < t_event" % table)[0], table)
            self.assertEqual(0, self.one("SELECT COUNT(*) FROM %s WHERE t_recorded > ?" % table, END)[0], table)

    def test_16_sample_numbers_in_registration_order(self):
        rows = self.all("SELECT sample_id,t_recorded,t_taken FROM lims_samples")
        ordered = sorted(rows, key=lambda r: int(r[0].rsplit("-", 1)[1]))
        numbers = [int(r[0].rsplit("-", 1)[1]) for r in ordered]
        self.assertEqual(list(range(1, len(rows) + 1)), numbers)
        times = [r[1] for r in ordered]
        self.assertEqual(sorted(times), times, "a later number was registered earlier")
        # A follow-up swab is numbered after the finding that caused it.
        for sid, taken in self.all("SELECT sample_id,t_taken FROM lims_samples WHERE programme='follow_up'"):
            first = self.one("SELECT MIN(t_recorded) FROM lims_results WHERE stage='presumptive' AND t_recorded<?", taken)[0]
            self.assertIsNotNone(first)
            self.assertGreater(self.one("SELECT t_recorded FROM lims_samples WHERE sample_id=?", sid)[0], first)
        EVIDENCE["samples"] = {"count": len(rows), "numbered_in_registration_order": True}

    def test_17_lab_issues_on_working_days_in_office_hours(self):
        office = T["lab"]["office"]
        opens, closes = engine.Engine.minute(office["open"]), engine.Engine.minute(office["close"])
        turn = []
        for issued, received, taken in self.all("SELECT r.t_issued,r.t_received,s.t_taken FROM lims_results r "
                                                "JOIN lims_samples s USING(sample_id)"):
            t = datetime.fromisoformat(issued)
            self.assertIn(t.weekday(), office["weekdays"], issued)
            minute = t.hour * 60 + t.minute
            self.assertTrue(opens <= minute <= closes + 90, issued)
            turn.append((t - datetime.fromisoformat(received)).total_seconds() / 3600)
        screens = [h for h in turn if h < 100]
        EVIDENCE["lab"] = {"reports": len(turn), "turnaround_hours_from_receipt": [round(min(screens), 1),
                           round(sorted(screens)[len(screens) // 2], 1), round(max(screens), 1)],
                           "weekend_reports": 0}

    def test_18_deliveries_in_opening_hours(self):
        hours = {schema_gln: (A["movement"][ch]["open_hour"], A["movement"][ch]["close_hour"])
                 for ch, schema_gln in ((r[1], r[0]) for r in self.all("SELECT customer_gln,channel FROM erp_customers"))}
        arrive = []
        for gln, delivered in self.all("SELECT customer_gln,t_delivered FROM erp_deliveries WHERE t_delivered IS NOT NULL"):
            t = datetime.fromisoformat(delivered)
            o, c = hours[gln]
            self.assertTrue(o * 60 <= t.hour * 60 + t.minute < c * 60, (gln, delivered))
            arrive.append(delivered[11:])
        EVIDENCE["deliveries"] = {"count": len(arrive), "earliest": min(arrive), "latest": max(arrive)}

    def test_19_cleaning_calendar_and_durations(self):
        deep = self.all("SELECT planned_minutes FROM cip_manual_cleans WHERE clean_type='deep'")
        full = self.all("SELECT planned_minutes FROM cip_manual_cleans WHERE clean_type='daily_full'")
        self.assertGreater(min(r[0] for r in deep), max(r[0] for r in full))
        cal = {eq: engine.WEEKDAYS[d] for eq, d in T["cleaning"]["calendar"].items()}
        for eq, start in self.all("SELECT equipment_id,t_start FROM cip_manual_cleans WHERE clean_type='deep'"):
            self.assertEqual(cal[eq], date.fromisoformat(start[:10]).weekday(), (eq, start))
        # The demo's window start: SL-3's deep clean ending 2026-10-29T00:10, verified before the alarm.
        q.use_db(self.full)
        verified = [c for c in rules._verified_cleans("SL-3", "2026-11-03T15:00") if c["t_end"] == "2026-10-29T00:10"]
        self.assertEqual(1, len(verified))
        EVIDENCE["cleaning"] = {"deep_minutes": sorted({r[0] for r in deep}), "daily_full_minutes":
                                [min(r[0] for r in full), max(r[0] for r in full)],
                                "SL-3_verified_clean": verified[0]["clean_id"], "known_at": verified[0]["verified_known_at"]}

    def test_20_normal_life_findings_and_sheets(self):
        q.use_db(self.full)
        det = rules.detect(END)
        self.assertTrue(det and all(x["classification"] == "finding" for x in det))
        self.assertGreaterEqual(len(det), 3)
        self.assertTrue(all(x["equipment"].startswith("HALL-") for x in det))
        self.assertEqual(0, self.one("SELECT COUNT(*) FROM lims_results r JOIN lims_samples s USING(sample_id) "
                                     "WHERE (r.result='detected' OR r.listeria_spp='detected') "
                                     "AND (s.zone=1 OR s.sample_type='product')")[0])
        cleared = self.all("SELECT DISTINCT r.sample_id FROM lims_results r JOIN lims_samples s USING(sample_id) "
                           "WHERE s.zone=2 AND r.stage='presumptive'")
        self.assertEqual(1, len(cleared))
        sid = cleared[0][0]
        v1 = self.one("SELECT t_recorded FROM lims_results WHERE sample_id=? AND version=1", sid)[0]
        v2 = self.one("SELECT t_recorded FROM lims_results WHERE sample_id=? AND version=2", sid)[0]
        self.assertIn(sid, [x["sample_id"] for x in rules.detect(v1)])
        self.assertNotIn(sid, [x["sample_id"] for x in rules.detect(v2)])
        # Offcut sheets: the alarm week exactly as before; earlier, most days with a seeded minority missing.
        kept = T["offcut_sheets"]["kept_pattern"]
        grated = self.all("SELECT lot_id,substr(t_start,1,10) FROM mes_pack_runs WHERE line_id='LN-5' "
                          "AND t_recorded_end IS NOT NULL")
        with_sheet = {r[0] for r in self.all("SELECT DISTINCT grated_lot_id FROM forms_offcut_sheets")}
        week = {lot: lot in with_sheet for lot, day in grated if kept["from"] <= day <= kept["to"]}
        self.assertEqual({lot for lot, ok in week.items() if ok},
                         {lot for lot, day in grated if day in kept["present_days"]})
        early = [lot in with_sheet for lot, day in grated if day < kept["from"]]
        share = 1 - sum(early) / len(early)
        self.assertTrue(0.05 <= share <= 0.30, share)
        findings = [(x["sample_id"], x["equipment"], x["evidence"]["detail"]["site"], x["evidence"]["t_event"]) for x in det]
        EVIDENCE["normal_life"] = {"drain_findings": findings, "cleared_presumptive": {"sample_id": sid, "v1": v1, "v2": v2},
                                   "offcut_missing_share_before_alarm_week": round(share, 3),
                                   "alarm_week_sheets": sorted(lot for lot, ok in week.items() if ok)}

    def test_21_alarm_week_lots_and_anchors(self):
        lots = {r[0] for r in self.all("SELECT lot_id FROM mes_pack_runs WHERE t_start>='2026-10-25' AND t_start<'2026-11-04'")}
        expected = {"L26%03d%d%s" % (doy, line, shift) for doy in range(298, 308) for line in range(1, 6) for shift in "AB"}
        self.assertEqual(expected, lots)
        swab = self.one("SELECT sample_id FROM lims_samples WHERE equipment_id='SL-3' AND site='blade' "
                        "AND t_taken BETWEEN '2026-11-01T00:00' AND '2026-11-01T23:59'")[0]
        pack = self.one("SELECT sample_id FROM lims_samples WHERE sample_type='product' AND lot_id='L263051A'")[0]
        for sid in (swab, pack):
            first = self.one("SELECT MIN(t_recorded) FROM lims_results WHERE sample_id=?", sid)[0]
            self.assertGreater(first, "2026-11-03T15:00", sid)
            self.assertLessEqual(self.one("SELECT t_recorded FROM lims_samples WHERE sample_id=?", sid)[0], "2026-11-03T15:00")
        EVIDENCE["prepared_samples"] = {"A_swab_SL3_blade_2026-11-01T10:30": swab, "C_pack_L263051A": pack}

    def test_22_trace_follows_silo_records(self):
        q.use_db(self.full)
        tr = rules.trace(["L263053A"], END)
        self.assertTrue(tr["silo_lots"] and tr["farms"] and tr["tanker_runs"])
        # The farms are exactly those whose milk was in the silo lots the make-lots drew.
        want = {r[0] for r in self.all(
            "SELECT DISTINCT p.farm_id FROM mes_consumption c JOIN mes_silo_draws d ON d.make_lot_id=c.input_lot_id "
            "JOIN mc_silo_receipts r ON r.silo_lot_id=d.silo_lot_id JOIN mc_farm_pickups p ON p.run_id=r.run_id "
            "WHERE c.lot_id='L263053A'")}
        self.assertEqual(sorted(want), tr["farms"])
        # On the two old fixtures (no silos) trace still follows tanker runs to farms.
        for path in (_support.paths.RECORDS_A, _support.paths.RECORDS_C):
            q.use_db(path)
            old = rules.trace(["L263053A"], END)
            self.assertTrue(old["farms"])
            self.assertEqual([], old["silo_lots"])
        EVIDENCE["trace_L263053A"] = {"farms": len(tr["farms"]), "silo_lots": tr["silo_lots"],
                                      "tanker_runs": len(tr["tanker_runs"]), "pallets": len(tr["pallets"])}


if __name__ == "__main__":
    unittest.main(verbosity=2)
