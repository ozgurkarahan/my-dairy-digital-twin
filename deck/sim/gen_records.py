#!/usr/bin/env python3
"""gen_records.py: mock source-system records (layer 1) and the tracking database (layer 2), stage 2 of docs/records-spec.md.

Usage:
    python deck/sim/gen_records.py                 write both alarm worlds: deck/data/records/records.sqlite (alarm A),
                                                   deck/data/records/records-C.sqlite (alarm C) and deck/data/tracking.js (A)
    python deck/sim/gen_records.py --days 90       length of the history before the simulator week (default 90)
    python deck/sim/gen_records.py --alarm A       one alarm world only (A or C; default: all)
    python deck/sim/gen_records.py --check         build each world twice into a temp folder, compare, run the "Done means" checks

One code path for both worlds: the alarm is a parameter (ALARMS). Each world reads its own timeline from sim-events.js
(alarm A: the base lots, trucks and events; alarm C: scenarioLots.C, scenarioTrucks.C, scenarioEvents.C applied).

Stdlib only. Reads deck/data/sim-events.js (as JSON) and deck/sim/assumptions.json; never writes them.
Layer 1 (mes_, cip_, lims_, erp_, wms_, cmms_, mc_, forms_, qms_) is generated; layer 2 (trk_*) is written by sync(), which
reads ONLY layer 1 tables and copies. All data is synthetic. A value the spec marks with * is chosen here.
The quality system (qms_, spec 5.9) stores decisions, never calculated answers: the lots and times of every decision are
copied from the scenario of sim-events.js, each with a basis record that exists; nothing here works out a scope.
"""
import argparse
import hashlib
import json
import math
import os
import random
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from datetime import date, datetime, timedelta
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import real_roads  # noqa: E402  (deck/sim/real_roads.py: the real road time of a tanker round, as the simulator uses)
SIM_JS = ROOT / "deck" / "data" / "sim-events.js"
ASSUME = ROOT / "deck" / "sim" / "assumptions.json"
OUT_DIR = ROOT / "deck" / "data" / "records"
OUT_DB = OUT_DIR / "records.sqlite"
OUT_JS = ROOT / "deck" / "data" / "tracking.js"
GEN_SIM = ROOT / "deck" / "sim" / "gen_sim.py"

BASE = date(2026, 10, 25)          # Day -7 00:00 is m = 0
DAY0 = date(2026, 11, 1)
WEEK0 = "2026-10-25T00:00"         # start of the simulator week
SYSTEMS = {
    "mes": "MES (production records)", "lims": "Lab system", "cmms": "Maintenance system",
    "forms": "Offcut record (paper)", "wms": "WMS (warehouse)", "erp": "ERP (orders and despatch)",
    "mc": "Milk collection system", "cip": "Cleaning records", "qms": "Quality system", "tms": "Transport system",
}
CHANNELS = ["retailer", "wholesaler", "manufacturer", "export"]
LOC_KEY = {"retailer": "retailer_dc", "wholesaler": "wholesaler_wh", "manufacturer": "manufacturer_store",
           "export": "importer"}
FORBIDDEN = {"affected", "uncertain", "suspect", "clear"}

# ---------------------------------------------------------------------------------------------------------------
# alarm worlds: one file each, one routine base. Only the results that become the alarm, and what follows from it, differ.
#   positive      the sample (by its plan key) whose report v1 is the alarm; in the other world it is an ordinary negative
#   new_swabs     the swabs taken at the alarm, in the order of their sample ids; new_detected: the ones that read detected
#   hall          the hall that stops and whose cold-store stock is held
ALARMS = {
    "A": {"file": "records.sqlite", "timeline": "A", "scenario": 0, "hall": "B", "slicer": "SL-3",
          "positive": "rtn:SL-3:2026-11-01:blade",
          "t_v1": "2026-11-03T15:00", "t_v2": "2026-11-05T15:00",
          "t_new_swabs": "2026-11-03T15:10", "t_new_reports": "2026-11-05T15:00",
          "new_swabs": [("SL-4", s, 1) for s in ("blade", "infeed belt", "outfeed chute")] +
                       [("GR-5", s, 1) for s in ("drum", "infeed belt", "outfeed chute")] +
                       [("LN-3", "frame", 2), ("LN-4", "frame", 2), ("LN-5", "frame", 2),
                        ("HALL-B", "drain 1", 3), ("HALL-B", "drain 2", 3)] +
                       [("SL-3", s, 1) for s in ("blade", "infeed belt", "outfeed chute")],
          "new_detected": [("SL-3", "blade"), ("SL-3", "infeed belt")]},
    "C": {"file": "records-C.sqlite", "timeline": "C", "scenario": 1, "hall": "A", "slicer": "SL-1",
          "positive": "prd:L263051A",
          "t_v1": "2026-11-03T15:00", "t_v2": "2026-11-05T15:00",
          "t_new_swabs": "2026-11-03T15:10", "t_new_reports": "2026-11-05T15:00",
          "new_swabs": [("SL-2", s, 1) for s in ("blade", "infeed belt", "outfeed chute")] +
                       [("LN-1", "frame", 2), ("LN-2", "frame", 2), ("HALL-A", "drain 1", 3), ("HALL-A", "drain 2", 3)] +
                       [("SL-1", s, 1) for s in ("blade", "infeed belt", "outfeed chute")],
          "new_detected": [("SL-1", "blade")]},
}

# Ids are plain counters that rise with time (samples by t_taken, submissions by t_sent, reports by t_issued, ...).
# Nothing is pinned. Only a few sampling TIMES are fixed so that the spec's story reads well (times, not ids).
PIN_TIME = {"prd:L263053A": "2026-11-01T11:40",            # the worked lot's own product test
            "prd:L263051A": "2026-11-01T13:30",            # the line 1 product test (alarm C's sample)
            "chk:CIP-26301-SL3-1": "2026-10-29T09:30",     # slicer 3 verification swabs, first run after the deep clean
            "rtn:SL-3:2026-11-01": "2026-11-01T10:30"}     # slicer 3 routine swabs: the blade swab is the alarm swab
PIN_RECEIVED = {"rtn:SL-3:2026-11-01:blade": ("2026-11-01T16:45", 4.0)}   # the van of 16:00 arrives at 16:45 (records part 2)

# programme of spec section 9 (all rates are proposals, marked * in the spec)
EQ_LINE = {"SL-1": 1, "SL-2": 2, "SL-3": 3, "SL-4": 4, "GR-5": 5}          # the line whose shift A run sets the sampling time
ZONE1_SITES = {"SL": ["blade", "infeed belt", "outfeed chute"], "GR": ["drum", "infeed belt", "outfeed chute"]}
SITE_GAP_MIN = 4                                                          # minutes between the three sponges of one set
GRATER_CLEAN_DAY = -3                                                     # the grater's weekly deep clean (not in assumptions.json)
Z2_SITES = ["frame", "control panel", "underside of infeed belt", "motor housing"]
Z2_WEEKDAYS = {1: (0, 3), 2: (1, 4), 3: (2, 5), 4: (3, 6), 5: (4, 0)}      # two weekdays a week per line (0 = Monday)
Z3_WEEKDAYS = (1, 4)                                                      # drains: Tuesday and Friday
HALL_LINE = {"HALL-A": 1, "HALL-B": 3}                                    # a hall's swabs follow its first line's shift A run
# routine findings (spec 9.3): three existing routine drain swabs of the history read Listeria spp. (not L. monocytogenes).
# Each is closed by a re-clean of that drain on the evening its report arrives and a re-swab of the same drain after the
# re-clean (negative). Spread over the period and both halls; all closed before FINDINGS_BEFORE.
FINDINGS = ["z3:HALL-B:drain 1:2026-07-28", "z3:HALL-A:drain 1:2026-08-21", "z3:HALL-B:drain 2:2026-09-22"]
FINDINGS_BEFORE = "2026-10-11"                                            # two weeks before Day -7: no lead-up to the alarm
RECLEAN_START, RECLEAN_MIN = (22, 45), 45                                 # after the last shift (22:30)
# pasteuriser record (spec 5.1, mes_pasteurisation): HTST, values from the process control historian
PAST_UNITS = 3                                                            # pasteurisers PAST-1 to PAST-3
PAST_FLOW_L_H = 40000                                                     # milk through one pasteuriser, litres an hour
PAST_CHANGE_MIN = 5                                                       # flush between two vats on one pasteuriser
PAST_MAX_WAIT = 45                                                        # a vat waits at most this long for a free pasteuriser
PAST_TEMP_LIMIT, PAST_HOLD_LIMIT = 72.0, 15.0                             # HTST: at least 72 C held at least 15 s
LISTERIA_BOTH = "Listeria spp. and L. monocytogenes"
LISTERIA_LM = "Listeria monocytogenes"
# quality system, batch status, master data (spec 5.4 and 5.9, 15 Nov 2026). All proposals unless the spec says otherwise.
# GS1 keeps company prefixes starting 952 for demonstrations and examples, so these numbers belong to no real company.
# customer_gln (the simulator's location number) stays the key everywhere; the real-format numbers are new columns.
DAIRY_PLANT = ("DK01", "Cheese slicing and packing dairy", "9521001")                 # plant id, name, GS1 company prefix
GLN_PREFIX = {"retailer": "9521002", "wholesaler": "9521003", "manufacturer": "9521004", "export": "9521005"}
MAIL_DOMAIN = {"retailer": "retailer.example", "wholesaler": "wholesaler.example", "manufacturer": "manufacturer.example",
               "export": "importer.example"}
CONTACT_ROLES = ["quality", "goods-in", "out of hours"]
# material master (records part 2, 15 Nov 2026): SAP-style 8-digit material numbers; GTINs on the dairy's GS1 demo prefix
MATERIAL_NO = {"sliced": "30000150", "grated": "30000200", "block": "20000100"}
GTIN_ITEM = {"sliced": "10015", "grated": "20020"}           # item reference of the consumer pack under the company prefix
CASE_ID = "QC-26-0001"
SIGN_ROLES = "quality manager; plant manager"                # a withdraw or recall decision is signed by two roles
OFFICE_CUST = (8 * 60, 17 * 60)                              # customers' quality office, Monday to Friday
OFFICE_AUTH = (8 * 60, 16 * 60)                              # the food authority's office hours (out of hours: duty phone)
DECISION_ACTIONS = ("hold", "withdraw", "recall", "release")
# replies (what the dairy receives): acknowledgement delay in minutes, whether a stock report follows (per decision
# version), and how much of a delivery line a customer still has on hand (fraction at delivery, loss per day)
REPLY_PLAN = {"retailer": dict(ack=(10, 40), report_versions=(1, 2), base=0.55, per_day=0.18),
              "wholesaler": dict(ack=(20, 70), report_versions=(1, 2), base=0.70, per_day=0.12),
              "manufacturer": dict(ack=(5, 30), report_versions=(1,), base=0.60, per_day=0.15),
              "export": dict(ack=(90, 180), report_versions=(), base=0.0, per_day=0.0)}

# ---- records part 2 (15 Nov 2026): transport, daily cleans, lab wording, milk collection. All proposals (* in the spec).
MAP_ASSUME = ROOT / "deck" / "sim" / "map_info_assumptions.json"   # the courier's drive time (the van of map-info.js)
TANKER_GPS = ROOT / "deck" / "data" / "tanker-gps.js"               # farm stops of the simulated days (litres, temperature)
# daily cleans of the slicers and the grater (cip_manual_cleans): a full wet clean after the last shift, a short clean between
# the shifts. Step lists and chemicals as on a sanitation sheet; the minutes of each step add up to the clean.
DAILY_FULL_START = (22, 45)                     # after shift B (ends 22:30); the night sanitation team
DAILY_FULL_MIN = (120, 150)                     # planned minutes, seeded per clean, 5-minute steps
SHORT_START, SHORT_MIN = (14, 10), (15, 18)     # between shift A (ends 14:00) and shift B (starts 14:30)
STEPS = {
    "daily_full": [("rinse", "potable water", 0.15), ("foam", "alkaline foam cleaner, 2 %", 0.30), ("rinse", "potable water", 0.15),
                   ("disinfect", "peracetic acid disinfectant, 0.2 %", 0.25), ("final rinse", "potable water", 0.15)],
    "short": [("rinse", "potable water", 0.35), ("foam", "alkaline foam cleaner, 2 %", 0.35), ("rinse", "potable water", 0.30)],
    "deep": [("take apart", None, 0.15), ("rinse", "potable water", 0.10), ("foam", "alkaline foam cleaner, 2 %", 0.15),
             ("scrub", "alkaline foam cleaner, 2 %", 0.15), ("rinse", "potable water", 0.10),
             ("disinfect", "peracetic acid disinfectant, 0.2 %", 0.20), ("reassemble", None, 0.15)],
    "re_clean": [("rinse", "potable water", 0.20), ("foam", "alkaline foam cleaner, 2 %", 0.25), ("scrub", "alkaline foam cleaner, 2 %", 0.20),
                 ("rinse", "potable water", 0.15), ("disinfect", "peracetic acid disinfectant, 0.2 %", 0.20)],
}
CLEAN_ROLE = {"daily_full": "sanitation", "short": "line operator"}
# the cut-short clean (docs/decision-slicer-3-likely-cause.md): the daily full clean of slicer 3 after the last shift of Day -1.
# Its disinfection step is not signed and the clean ends early by that step's minutes. A record, not a label.
CUT_SHORT = ("SL-3", -1, "disinfect")
# lab (spec 9): receipt = the courier van's arrival (t_sent + drive); the analysis starts at registration
LAB_REGISTER_MIN = 30
LAB_NO_BASE = 104000                            # the contract lab numbers samples across all its clients
METHOD_SCREEN = "alternative method validated to ISO 16140-2 (rapid screen)"
METHOD_CONFIRM = "ISO 11290-1:2017 (culture)"
METHOD_IDENTIFY = "ISO 11290-1:2017 (culture and identification)"
DRAIN_SPECIES = "Listeria innocua"              # what the lab names on the confirmed report of a drain finding
# milk collection: farm tank temperature, intake tests (Regulation (EC) 853/2004: 8 C at the farm with daily collection, 10 C on arrival)
FARM_TEMP = (3.0, 5.0)
INTAKE_TESTS = [("antibiotic", "antibiotic residue screen (beta-lactams and tetracyclines), rapid test", None, "negative required"),
                ("temperature", "milk temperature at intake", "C", "at most 10.0"),
                ("acidity", "titratable acidity", "SH", "at most 7.5"),
                ("sensory", "smell and appearance", None, "normal required")]
INTAKE_TEST_MIN = 8                            # the rapid antibiotic test takes 8 minutes from arrival (as on the map)
# transport (tms_, spec 5.10): a fictional haulier, set point 3 C with a band of 2 to 4 C, a reading every 15 minutes
CARRIERS = {"domestic": ("HAUL-1", "Chilled road haulier, domestic"), "export": ("HAUL-2", "Chilled road haulier, international")}
SETPOINT, BAND = 3.0, (2.0, 4.0)
TEMP_EVERY = 15
DOOR_MAX = 7.0                                  # a door-open reading at the dock stays at or below this
REPORT_EVERY_H = 6                              # telematics temperature summary every 6 hours on the road, and one at delivery
# the maintenance jobs of the simulator week, as data version 13 wrote them (work orders 0061 to 0069); kept as they were
WEEK_WO = [("LN-4", "inspection", "scheduled inspection, LN-4", "2026-10-25T23:00", "2026-10-26T00:30"),
           ("LN-5", "repair", "belt or drive repair, LN-5", "2026-10-26T22:45", "2026-10-27T01:45"),
           ("LN-4", "repair", "belt or drive repair, LN-4", "2026-10-28T23:00", "2026-10-29T02:00"),
           ("LN-2", "repair", "conveyor belt change, line 2", "2026-10-29T22:45", "2026-10-30T01:15"),
           ("VAT-3", "repair", "belt or drive repair, VAT-3", "2026-10-29T22:50", "2026-10-29T23:50"),
           ("LN-1", "repair", "belt or drive repair, LN-1", "2026-10-31T23:00", "2026-11-01T01:00"),
           ("VAT-6", "inspection", "scheduled inspection, VAT-6", "2026-11-01T23:00", "2026-11-02T00:00"),
           ("LN-5", "inspection", "scheduled inspection, LN-5", "2026-11-03T23:10", "2026-11-04T01:10"),
           ("LN-5", "repair", "belt or drive repair, LN-5", "2026-11-04T22:45", "2026-11-05T00:45")]

# ---------------------------------------------------------------------------------------------------------------
# schema: layer 1
L1 = {
    "mes_make_orders": ("order_no", "TEXT PRIMARY KEY, make_lot_id TEXT, vat_id TEXT, product TEXT, kg INTEGER, t_start TEXT, "
                        "t_end TEXT, t_recorded_start TEXT, t_recorded_end TEXT, process_order_no TEXT, material_no TEXT"),
    "mes_pasteurisation": ("record_id", "TEXT PRIMARY KEY, order_no TEXT, make_lot_id TEXT, pasteuriser_id TEXT, vat_id TEXT, "
                           "litres INTEGER, t_start TEXT, t_end TEXT, temp_min_c REAL, temp_max_c REAL, temp_limit_c REAL, "
                           "hold_s REAL, hold_limit_s REAL, flow_diversions INTEGER, result TEXT, checked_by_role TEXT, "
                           "t_recorded_start TEXT, t_recorded_end TEXT"),
    "mes_pack_runs": ("lot_id", "TEXT PRIMARY KEY, order_no TEXT, product_code TEXT, line_id TEXT, hall TEXT, slicer_id TEXT, "
                      "shift TEXT, t_start TEXT, t_end TEXT, packs INTEGER, rate_per_h INTEGER, pack_g INTEGER, "
                      "best_before TEXT, t_recorded_start TEXT, t_recorded_end TEXT, process_order_no TEXT, material_no TEXT"),
    "mes_consumption": ("lot_id", "TEXT, input_lot_id TEXT, input_type TEXT, qty_kg REAL, t_scanned TEXT, t_recorded TEXT, "
                        "PRIMARY KEY (lot_id, input_lot_id)"),
    "mes_stops": ("stop_id", "TEXT PRIMARY KEY, lot_id TEXT, line_id TEXT, t_start TEXT, t_end TEXT, reason TEXT, "
                  "t_recorded_start TEXT, t_recorded_end TEXT"),
    "cip_cycles": ("cycle_id", "TEXT PRIMARY KEY, equipment_id TEXT, circuit TEXT, programme TEXT, temp_c REAL, "
                   "duration_min INTEGER, t_start TEXT, t_end TEXT, result TEXT, t_recorded_start TEXT, t_recorded_end TEXT"),
    "cip_manual_cleans": ("clean_id", "TEXT PRIMARY KEY, equipment_id TEXT, clean_type TEXT, t_start TEXT, t_end TEXT, "
                          "signed_by_role TEXT, pre_start_check TEXT, t_pre_start_check TEXT, t_recorded_start TEXT, "
                          "t_recorded_end TEXT, t_recorded_check TEXT, site TEXT, reason TEXT, planned_minutes INTEGER"),
    # the steps of a hand clean as ticked and signed on the sanitation sheet (records part 2)
    "cip_clean_steps": ("clean_id", "TEXT, step_no INTEGER, step TEXT, chemical TEXT, done INTEGER, signed_by_role TEXT, t_done TEXT, "
                        "t_recorded TEXT, PRIMARY KEY (clean_id, step_no)"),
    "lims_samples": ("sample_id", "TEXT PRIMARY KEY, programme TEXT, sample_type TEXT, equipment_id TEXT, site TEXT, "
                     "zone INTEGER, context TEXT, lot_id TEXT, linked_cleaning_id TEXT, organism_target TEXT, "
                     "sampler_role TEXT, t_taken TEXT, t_recorded TEXT"),
    "lims_submissions": ("submission_id", "TEXT PRIMARY KEY, sample_id TEXT, lab_id TEXT, agreement_no TEXT, contact_role TEXT, "
                         "sent_how TEXT, t_sent TEXT, analysis TEXT, method TEXT, priority TEXT, instructions TEXT, "
                         "t_recorded TEXT"),
    "lims_results": ("result_id", "TEXT PRIMARY KEY, report_id TEXT, version INTEGER, sample_id TEXT, stage TEXT, result TEXT, "
                     "listeria_spp TEXT, method TEXT, t_received TEXT, receipt_temp_c REAL, t_issued TEXT, t_recorded TEXT, supersedes TEXT, "
                     "lab_sample_no TEXT, method_ref TEXT, test_portion TEXT, result_text TEXT, species TEXT, t_analysis_start TEXT"),
    "erp_customers": ("customer_gln", "TEXT PRIMARY KEY, name TEXT, channel TEXT, town TEXT, t_recorded TEXT, sold_to_gln TEXT, "
                      "ship_to_gln TEXT"),
    "erp_plants": ("plant_id", "TEXT PRIMARY KEY, name TEXT, gln TEXT, t_recorded TEXT"),
    "erp_customer_contacts": ("contact_id", "TEXT PRIMARY KEY, customer_gln TEXT, role TEXT, channel TEXT, email TEXT, phone TEXT, "
                              "t_recorded TEXT"),
    "erp_batches": ("batch", "TEXT PRIMARY KEY, material_no TEXT, product_code TEXT, plant_id TEXT, line_id TEXT, t_produced TEXT, "
                    "best_before TEXT, t_recorded TEXT"),
    "erp_batch_status": ("status_id", "TEXT PRIMARY KEY, batch TEXT, status TEXT, reason TEXT, case_id TEXT, decision_id TEXT, "
                         "set_by_role TEXT, t_effective TEXT, t_recorded TEXT, supersedes TEXT"),
    "erp_deliveries": ("delivery_id", "TEXT PRIMARY KEY, customer_gln TEXT, truck_id TEXT, t_goods_issue TEXT, t_eta TEXT, "
                       "t_delivered TEXT, t_recorded_issue TEXT, t_recorded_delivered TEXT, delivery_no TEXT"),
    "erp_delivery_lines": ("delivery_id", "TEXT, line_no INTEGER, product_code TEXT, lot_id TEXT, packs INTEGER, "
                           "t_recorded TEXT, material_no TEXT, unit TEXT, cases INTEGER, net_kg REAL, PRIMARY KEY (delivery_id, line_no)"),
    "erp_materials": ("material_no", "TEXT PRIMARY KEY, description TEXT, material_type TEXT, legacy_code TEXT, gtin TEXT, case_gtin TEXT, "
                      "pack_g INTEGER, packs_per_case INTEGER, cases_per_pallet INTEGER, case_net_kg REAL, shelf_life_days INTEGER, "
                      "storage TEXT, t_recorded TEXT"),
    "erp_stock_status": ("status_id", "TEXT PRIMARY KEY, lot_id TEXT, status TEXT, packs INTEGER, reason TEXT, "
                         "set_by_role TEXT, t_effective TEXT, t_recorded TEXT, movement_type TEXT, material_doc TEXT, "
                         "stock_type_from TEXT, stock_type_to TEXT, case_id TEXT, decision_id TEXT"),
    "mc_tanker_runs": ("run_id", "TEXT PRIMARY KEY, tanker_id TEXT, route TEXT, run_date TEXT, run_no INTEGER, litres INTEGER, "
                       "t_arrive TEXT, t_unload_end TEXT, bay INTEGER, t_recorded_start TEXT, t_recorded_end TEXT, t_depart TEXT"),
    "mc_farm_pickups": ("pickup_id", "TEXT PRIMARY KEY, run_id TEXT, farm_id TEXT, stop_no INTEGER, litres INTEGER, "
                        "temp_c REAL, farm_sample_id TEXT, t_pickup TEXT, t_recorded TEXT"),
    "mc_intake_tests": ("test_id", "TEXT PRIMARY KEY, run_id TEXT, test TEXT, method TEXT, value REAL, unit TEXT, result TEXT, "
                        "limit_text TEXT, t_tested TEXT, by_role TEXT, t_recorded TEXT"),
    "cmms_work_orders": ("wo_no", "TEXT PRIMARY KEY, equipment_id TEXT, wo_type TEXT, note TEXT, t_opened TEXT, t_closed TEXT, "
                         "clearance_role TEXT, t_recorded_start TEXT, t_recorded_end TEXT, notification_no TEXT, notification_type TEXT, "
                         "order_type TEXT, pm_order_no TEXT"),
    "cmms_equipment": ("equipment_id", "TEXT PRIMARY KEY, equipment_no TEXT, functional_location TEXT, description TEXT, kind TEXT, "
                       "hall TEXT, line_id TEXT, hygiene_zone INTEGER, t_recorded TEXT"),
    "forms_offcut_sheets": ("grated_lot_id", "TEXT, source_lot_id TEXT, qty_kg REAL, t_written TEXT, t_recorded TEXT, "
                            "PRIMARY KEY (grated_lot_id, source_lot_id)"),
    "wms_pallets": ("pallet_id", "TEXT PRIMARY KEY, lot_id TEXT, packs INTEGER, truck_id TEXT, t_load_start TEXT, "
                    "t_recorded TEXT, sscc TEXT"),
    # transport system (spec 5.10): the trip, its stop, the proof of delivery and the trailer's temperature recorder
    "tms_shipments": ("shipment_id", "TEXT PRIMARY KEY, shipment_no TEXT, delivery_id TEXT, carrier_id TEXT, carrier_name TEXT, "
                      "vehicle_id TEXT, trailer_id TEXT, seal_no TEXT, from_location TEXT, setpoint_c REAL, band_low_c REAL, band_high_c REAL, "
                      "t_planned_depart TEXT, t_planned_arrive TEXT, t_load_start TEXT, t_depart TEXT, t_recorded_plan TEXT, t_recorded_depart TEXT"),
    "tms_stops": ("stop_id", "TEXT PRIMARY KEY, shipment_id TEXT, stop_no INTEGER, customer_gln TEXT, delivery_id TEXT, "
                  "t_planned_arrive TEXT, t_arrive TEXT, t_unload_end TEXT, temp_at_door_c REAL, t_recorded_plan TEXT, "
                  "t_recorded_arrive TEXT, t_recorded_end TEXT"),
    "tms_pod": ("pod_id", "TEXT PRIMARY KEY, stop_id TEXT, shipment_id TEXT, delivery_id TEXT, cmr_no TEXT, t_signed TEXT, "
                "signed_by_role TEXT, cases_delivered INTEGER, cases_received INTEGER, exceptions TEXT, note TEXT, temp_at_door_c REAL, t_recorded TEXT"),
    "tms_temp_log": ("shipment_id", "TEXT, t_reading TEXT, trailer_id TEXT, temp_c REAL, door_open INTEGER, t_recorded TEXT, "
                     "PRIMARY KEY (shipment_id, t_reading)"),
    "tms_temp_reports": ("report_id", "TEXT PRIMARY KEY, shipment_id TEXT, kind TEXT, t_from TEXT, t_to TEXT, readings INTEGER, "
                         "temp_min_c REAL, temp_max_c REAL, temp_mean_c REAL, door_openings INTEGER, door_max_c REAL, "
                         "closed_min_c REAL, closed_max_c REAL, result TEXT, t_recorded TEXT"),
    "wms_stock_moves": ("move_id", "TEXT PRIMARY KEY, lot_id TEXT, move_type TEXT, from_loc TEXT, to_loc TEXT, qty INTEGER, "
                        "t_event TEXT, t_recorded TEXT"),
    # quality system (spec 5.9): shaped like an SAP quality notification (header, items, tasks, activities) with the status
    # of each object as rows over time. A decision is a record of a person's act, written at its signature, never before.
    "qms_cases": ("case_id", "TEXT PRIMARY KEY, case_type TEXT, title TEXT, hazard TEXT, trigger_ref TEXT, hall TEXT, "
                  "opened_by_role TEXT, t_opened TEXT, t_recorded TEXT"),
    "qms_case_status": ("status_id", "TEXT PRIMARY KEY, case_id TEXT, seq INTEGER, status TEXT, by_role TEXT, t_effective TEXT, "
                        "t_recorded TEXT"),
    "qms_decisions": ("decision_id", "TEXT PRIMARY KEY, case_id TEXT, decision_type TEXT, version INTEGER, signed_by_role TEXT, "
                      "t_signed TEXT, evidence_refs TEXT, note TEXT, t_recorded TEXT, supersedes TEXT"),
    "qms_decision_lots": ("decision_id", "TEXT, lot_id TEXT, action TEXT, basis_ref TEXT, basis_more TEXT, basis_note TEXT, "
                          "t_recorded TEXT, supersedes TEXT, PRIMARY KEY (decision_id, lot_id)"),
    "qms_actions": ("action_id", "TEXT PRIMARY KEY, parent_type TEXT, parent_id TEXT, kind TEXT, text TEXT, owner_role TEXT, "
                    "t_opened TEXT, t_due TEXT, t_recorded TEXT"),
    "qms_action_status": ("status_id", "TEXT PRIMARY KEY, action_id TEXT, seq INTEGER, status TEXT, refs TEXT, by_role TEXT, "
                          "t_effective TEXT, t_recorded TEXT"),
    "qms_notices": ("notice_id", "TEXT PRIMARY KEY, case_id TEXT, decision_id TEXT, recipient_type TEXT, recipient_gln TEXT, "
                    "recipient_name TEXT, contact_role TEXT, address TEXT, channel TEXT, version INTEGER, previous_notice TEXT, "
                    "t_sent TEXT, document_ref TEXT, text TEXT, sent_by_role TEXT, t_recorded TEXT"),
    "qms_notice_lines": ("notice_id", "TEXT, line_no INTEGER, lot_id TEXT, delivery_id TEXT, delivery_line_no INTEGER, packs INTEGER, "
                         "pallets TEXT, t_goods_issue TEXT, t_recorded TEXT, PRIMARY KEY (notice_id, line_no)"),
    "qms_replies": ("reply_id", "TEXT PRIMARY KEY, notice_id TEXT, case_id TEXT, from_gln TEXT, reply_type TEXT, channel TEXT, "
                    "t_received TEXT, text TEXT, t_recorded TEXT"),
    "qms_reply_lines": ("reply_id", "TEXT, line_no INTEGER, lot_id TEXT, delivery_id TEXT, delivery_line_no INTEGER, "
                        "packs_on_hand INTEGER, t_recorded TEXT, PRIMARY KEY (reply_id, line_no)"),
    "qms_recall_lines": ("line_id", "TEXT PRIMARY KEY, case_id TEXT, decision_id TEXT, delivery_id TEXT, delivery_line_no INTEGER, "
                         "lot_id TEXT, customer_gln TEXT, packs_delivered INTEGER, t_recorded TEXT"),
    "qms_recall_line_status": ("status_id", "TEXT PRIMARY KEY, line_id TEXT, seq INTEGER, status TEXT, lot_id TEXT, customer_gln TEXT, "
                               "delivery_id TEXT, delivery_line_no INTEGER, ref_id TEXT, packs_on_hand INTEGER, t_effective TEXT, "
                               "t_recorded TEXT"),
    "qms_nonconformances": ("nc_id", "TEXT PRIMARY KEY, source_ref TEXT, equipment_id TEXT, site TEXT, text TEXT, raised_by_role TEXT, "
                            "t_raised TEXT, t_recorded TEXT"),
    "qms_nc_status": ("status_id", "TEXT PRIMARY KEY, nc_id TEXT, seq INTEGER, status TEXT, ref TEXT, by_role TEXT, t_effective TEXT, "
                      "t_recorded TEXT"),
}
# tables added on 15 Nov 2026 (quality system, batch status and master data): their trk rows are numbered after the rows
# of the stage 2 sources, so that every existing trk row keeps its row_id
NEW_L1 = {t for t in L1 if t.startswith("qms_")} | {"erp_plants", "erp_customer_contacts", "erp_batches", "erp_batch_status"}
# records part 2 (15 Nov 2026): transport, clean steps, intake tests and master data, numbered after those
NEW_L2 = {t for t in L1 if t.startswith("tms_")} | {"cip_clean_steps", "mc_intake_tests", "erp_materials", "cmms_equipment"}
# source_record_id of a layer 1 row (SQL), and its recorded-time columns
SRC_ID = {
    "mes_make_orders": "order_no", "mes_pasteurisation": "record_id", "mes_pack_runs": "lot_id", "mes_consumption": "lot_id||'|'||input_lot_id",
    "mes_stops": "stop_id", "cip_cycles": "cycle_id", "cip_manual_cleans": "clean_id", "lims_samples": "sample_id",
    "lims_submissions": "submission_id", "lims_results": "result_id", "erp_customers": "customer_gln",
    "erp_deliveries": "delivery_id", "erp_delivery_lines": "delivery_id||'/'||line_no", "erp_stock_status": "status_id",
    "mc_tanker_runs": "run_id", "mc_farm_pickups": "pickup_id", "cmms_work_orders": "wo_no",
    "forms_offcut_sheets": "grated_lot_id||'|'||source_lot_id", "wms_pallets": "pallet_id", "wms_stock_moves": "move_id",
    "erp_plants": "plant_id", "erp_customer_contacts": "contact_id", "erp_batches": "batch", "erp_batch_status": "status_id",
    "qms_cases": "case_id", "qms_case_status": "status_id", "qms_decisions": "decision_id",
    "qms_decision_lots": "decision_id||'|'||lot_id", "qms_actions": "action_id", "qms_action_status": "status_id",
    "qms_notices": "notice_id", "qms_notice_lines": "notice_id||'/'||line_no", "qms_replies": "reply_id",
    "qms_reply_lines": "reply_id||'/'||line_no", "qms_recall_lines": "line_id", "qms_recall_line_status": "status_id",
    "qms_nonconformances": "nc_id", "qms_nc_status": "status_id",
    "cip_clean_steps": "clean_id||'/'||step_no", "mc_intake_tests": "test_id", "erp_materials": "material_no",
    "cmms_equipment": "equipment_id", "tms_shipments": "shipment_id", "tms_stops": "stop_id", "tms_pod": "pod_id",
    "tms_temp_log": "shipment_id||'@'||t_reading", "tms_temp_reports": "report_id",
}
REC_COLS = {
    "mes_make_orders": ["t_recorded_start", "t_recorded_end"], "mes_pasteurisation": ["t_recorded_start", "t_recorded_end"],
    "mes_pack_runs": ["t_recorded_start", "t_recorded_end"],
    "mes_consumption": ["t_recorded"], "mes_stops": ["t_recorded_start", "t_recorded_end"],
    "cip_cycles": ["t_recorded_start", "t_recorded_end"],
    "cip_manual_cleans": ["t_recorded_start", "t_recorded_end", "t_recorded_check"], "lims_samples": ["t_recorded"],
    "lims_submissions": ["t_recorded"], "lims_results": ["t_recorded"], "erp_customers": ["t_recorded"],
    "erp_deliveries": ["t_recorded_issue", "t_recorded_delivered"], "erp_delivery_lines": ["t_recorded"],
    "erp_stock_status": ["t_recorded"], "mc_tanker_runs": ["t_recorded_start", "t_recorded_end"],
    "mc_farm_pickups": ["t_recorded"], "cmms_work_orders": ["t_recorded_start", "t_recorded_end"],
    "forms_offcut_sheets": ["t_recorded"], "wms_pallets": ["t_recorded"], "wms_stock_moves": ["t_recorded"],
}
REC_COLS.update({t: ["t_recorded"] for t in NEW_L1})
REC_COLS.update({t: ["t_recorded"] for t in NEW_L2})
REC_COLS.update({"tms_shipments": ["t_recorded_plan", "t_recorded_depart"],
                 "tms_stops": ["t_recorded_plan", "t_recorded_arrive", "t_recorded_end"]})
SYSTEM_OF = {t: SYSTEMS[t.split("_")[0]] for t in L1}

COMMON = "row_id INTEGER PRIMARY KEY, source TEXT, source_table TEXT, source_record_id TEXT, t_event TEXT, t_recorded TEXT, supersedes TEXT"
L2 = {
    "trk_lots": ["lot_id", "lot_type", "product", "qty", "unit"],
    "trk_links": ["from_id", "from_type", "to_id", "to_type", "link_type", "qty"],
    "trk_events": ["event_type", "subject_type", "subject_id", "location_id", "step", "status", "qty", "unit", "ref_id", "detail"],
    "trk_evidence": ["subject_type", "subject_id", "kind", "value", "stage", "report_id", "version", "linked_record", "detail"],
    "trk_deliveries": ["delivery_id", "truck_id", "customer_gln", "channel", "lot_id", "packs", "t_depart", "t_eta"],
}
L2_TYPES = {"qty": "REAL", "version": "INTEGER", "packs": "INTEGER"}
COMMON_COLS = ["source", "source_table", "source_record_id", "t_event", "t_recorded", "supersedes"]


# ---------------------------------------------------------------------------------------------------------------
# time helpers
def m2iso(m):
    d, r = divmod(int(m), 1440)
    return (BASE + timedelta(days=d)).isoformat() + "T%02d:%02d" % (r // 60, r % 60)


def iso2m(s):
    d = (date.fromisoformat(s[:10]) - BASE).days
    return d * 1440 + int(s[11:13]) * 60 + int(s[14:16])


def Tm(day, h=0, mi=0):
    return ((day + 7) * 24 + h) * 60 + mi


def cdate(day):
    return DAY0 + timedelta(days=day)


def day_of_iso(s):
    return (date.fromisoformat(s[:10]) - DAY0).days


def add_min(s, mins):
    return m2iso(iso2m(s) + mins)


def lot_code(day, line, shift):
    d = cdate(day)
    return "L%02d%03d%d%s" % (d.year % 100, d.timetuple().tm_yday, line, shift)


def gs1_check(base12):
    s = sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(base12))
    return str((10 - s % 10) % 10)


def gln(prefix, ref):
    """A 13-digit GS1 location number: company prefix, location reference, check digit."""
    base = prefix + "%0*d" % (12 - len(prefix), ref)
    return base + gs1_check(base)


def gs1_digit(data):
    """GS1 mod 10 check digit of any key length (GTIN-13, GTIN-14, SSCC): weight 3 on the rightmost data digit, then 1, 3, ..."""
    s = sum(int(c) * (3 if (len(data) - i) % 2 == 1 else 1) for i, c in enumerate(data))
    return str((10 - s % 10) % 10)


def gs1_valid(key):
    return key.isdigit() and gs1_digit(key[:-1]) == key[-1]


def sscc(prefix, serial):
    """18-digit SSCC: extension digit 3, company prefix, serial reference, check digit."""
    base = "3" + prefix + "%0*d" % (16 - len(prefix), serial)
    return base + gs1_digit(base)


def split_weighted(total, weights):
    W = sum(weights)
    q, r = [], []
    for w in weights:
        a, b = divmod(Fraction(total) * w, W)
        q.append(int(a))
        r.append(b)
    left = total - sum(q)
    for i in sorted(range(len(weights)), key=lambda i: (-r[i], i))[:left]:
        q[i] += 1
    return q


def split_cases(packs, ppc, share):
    cases = packs // ppc
    q = split_weighted(cases, [Fraction(str(share[c])) for c in CHANNELS])
    return {c: q[i] * ppc for i, c in enumerate(CHANNELS)}


# ---------------------------------------------------------------------------------------------------------------
# the simulator data (read only)
def load_sim():
    s = SIM_JS.read_text(encoding="utf8")
    sim = json.loads(s[s.index("{"):s.rindex("}") + 1])
    ass = json.loads(ASSUME.read_text(encoding="utf8"))
    return sim, ass


_CACHE = {}


def load_gps():
    """tanker-gps.js (read only): the farm stops of the simulated days' tanker runs (litres, arrival, tank temperature)."""
    if "gps" not in _CACHE:
        t = TANKER_GPS.read_text(encoding="utf8")
        _CACHE["gps"] = json.loads(t[t.index("{", t.index("window.")):t.rindex("}") + 1])
    return _CACHE["gps"]


def load_map_assume():
    """map_info_assumptions.json (read only): the courier van's drive time dairy to lab."""
    if "mi" not in _CACHE:
        _CACHE["mi"] = json.loads(MAP_ASSUME.read_text(encoding="utf8"))
    return _CACHE["mi"]


def round_minutes(farms, litres):
    k = (tuple(farms), litres)
    if k not in _CACHE:
        _CACHE[k] = real_roads.round_minutes(list(farms), litres)
    return _CACHE[k]


class World:
    """Everything the generator needs from the simulator, plus the lots, trucks and make-lots of the older days."""

    def __init__(self, sim, ass, days, alarm):
        self.sim, self.A, self.alarm = sim, ass, alarm
        self.seed = ass["seed"]
        self.days = days
        self.first_hist = -7 - days
        self.END = sim["meta"]["tEnd"]
        self.END_ISO = m2iso(self.END)
        self.ppc = ass["products"]["sliced"]["packs_per_case"]
        self.pallet_packs = self.ppc * ass["products"]["sliced"]["cases_per_pallet"]
        self.shelf = ass["movement"]["shelf_life_days"]
        self.locs = sim["meta"]["locations"]
        self.prod_code = {p["kind"]: p["barcode"] for p in sim["scenarios"][0]["notice"]["product"]}
        self.rng_cache = {}
        self.build_timeline()
        self.build_lots()
        self.build_trucks()
        self.build_make()

    def R(self, name):
        return random.Random(f"{self.seed + 2000}:rec:{name}")

    # -- the alarm's timeline (DATA.md: scenarioLots, scenarioTrucks, scenarioEvents) --------------------------
    def build_timeline(self):
        """Lots, trucks and moves of this alarm's timeline. Alarm A is the base of sim-events.js; another timeline
        replaces, adds or removes lots, trucks and moves as DATA.md says. idx_lot maps a lot index to its id."""
        sim = self.sim
        tl = ALARMS[self.alarm]["timeline"]
        base = [dict(l) for l in sim["lots"]]
        if tl == "A":
            self.tl_lots = base
            self.idx_lot = {i: l["id"] for i, l in enumerate(base)}
            self.tl_trucks = [dict(t) for t in sim["trucks"]]
            self.tl_events = list(sim["events"])
            return
        sl = sim["scenarioLots"][tl]
        lots, idx = {}, {}
        for i, l in enumerate(base):
            lots[i] = l
        for k, rec in sl.items():
            i = int(k)
            if rec is None:
                lots.pop(i, None)
            elif i >= len(base):
                lots[i] = dict(rec)
            else:
                lots[i] = dict(lots[i], **rec)
        self.tl_lots = [lots[i] for i in sorted(lots)]
        self.idx_lot = {i: l["id"] for i, l in lots.items()}
        st = sim["scenarioTrucks"][tl]
        drop = set(st["drop"])
        self.tl_trucks = [dict(t) for t in sim["trucks"] if t["id"] not in drop] + [dict(t) for t in st["trucks"]]
        se = sim["scenarioEvents"][tl]
        dl = set(se["dropLots"])
        self.tl_events = [e for e in sim["events"] if e[3] not in dl] + list(se["events"])

    # -- lots ---------------------------------------------------------------------------------------------
    def make_id_fn(self):
        up = self.A["upstream"]
        lines = self.A["plant"]["lines"]
        sliced = [l["line"] for l in lines if l["product"] == "sliced"]
        shifts = [s["id"] for s in self.A["plant"]["shifts"]]
        slots = [(s, ln) for s in shifts for ln in sliced]
        pat = up["make_lots_per_sliced_lot"]
        self.slot_j, acc = {}, 0
        for slot, k in zip(slots, pat):
            self.slot_j[slot] = (acc, k)
            acc += k
        self.mpd = up["make_lots_per_day"]
        self.ripe = up["ripening_days"]
        aid = up["make_history"]["pinned"]["make_lot"]  # M2609-14: line 3, Day 0, shift A
        a_date = cdate(0 - self.ripe)
        a_blk = int(aid[3:5])
        seq_off = int(aid[-2:]) - self.slot_j[("A", 3)][0]
        mpd = self.mpd
        bd = up["make_lot_block_days"]   # data version 13: a batch block covers 3 days (it was 4)
        self.a_date = a_date
        return lambda d, j: "M%02d%02d-%02d" % (d.year % 100, (a_blk + (d - a_date).days // bd) % 100,
                                              mpd * ((d - a_date).days % bd) + j + seq_off)

    def gen_lot(self, day, shf, L):
        A = self.A
        ss = A["plant"]["short_stops"]
        rate = L["packs_per_hour"]
        start = Tm(day) + shf["start"] + L["start_minute"]
        run_end = Tm(day) + shf["end"]
        lr = random.Random(f"{self.seed}:lot:{day}:{shf['id']}:{L['line']}")
        k = lr.randint(ss["per_lot_min"], ss["per_lot_max"])
        durs = [lr.randint(ss["minutes_min"], ss["minutes_max"]) for _ in range(k)]
        guard, gap = 10, 5
        free = (run_end - start) - 2 * guard - sum(durs) - gap * max(0, k - 1)
        cuts = sorted(lr.randint(0, free) for _ in range(k))
        stops, acc = [], 0
        for i, (c0, d0) in enumerate(zip(cuts, durs)):
            s0 = start + guard + c0 + acc + gap * i
            stops.append([s0, s0 + d0])
            acc += d0
        segs, cur = [], start
        for s0, e0 in stops:
            segs.append([cur, s0])
            cur = e0
        segs.append([cur, run_end])
        segs = [[a, b, rate * (b - a) // 60] for a, b in segs]
        exc = sum(s[2] for s in segs) % self.ppc
        for s in reversed(segs):
            take = min(exc, s[2])
            s[2] -= take
            exc -= take
            if exc == 0:
                break
        segs = [s for s in segs if s[2] > 0]
        packs = sum(s[2] for s in segs)
        mk = []
        if L["product"] == "sliced":
            j0, kk = self.slot_j[(shf["id"], L["line"])]
            md = cdate(day - self.ripe)
            mk = [self.make_id(md, j0 + q) for q in range(kk)]
        return dict(id=lot_code(day, L["line"], shf["id"]), line=L["line"], hall=L["hall"], day=day, shift=shf["id"],
                    product=L["product"], packs=packs, slicer=L["slicer"], offcutSources=None, start=start, end=run_end,
                    rate=rate, segments=segs, stops=stops, makeLots=mk, window=False)

    def build_lots(self):
        self.make_id = self.make_id_fn()
        sim = self.sim
        lines = self.A["plant"]["lines"]
        shifts = [dict(id=s["id"], start=int(s["start"][:2]) * 60 + int(s["start"][3:]),
                       end=int(s["end"][:2]) * 60 + int(s["end"][3:])) for s in self.A["plant"]["shifts"]]
        first_sim = min(l["day"] for l in sim["lots"])
        self.sim_lot_ids = [l["id"] for l in self.tl_lots]
        hist = []
        for day in range(self.first_hist, first_sim):
            for shf in shifts:
                for L in lines:
                    hist.append(self.gen_lot(day, shf, L))
        # the lots of alarm A's timeline: in another world, the cheese they were cut from was made all the same (build_make)
        self.base_lots = hist + [dict(l) for l in sim["lots"]]
        # self test: the generator reproduces the simulator's own lots (days that are not cut by the alarm)
        self.regen_mismatch = []
        for l in self.tl_lots:
            if l["day"] < 2:
                shf = next(s for s in shifts if s["id"] == l["shift"])
                L = next(x for x in lines if x["line"] == l["line"])
                g = self.gen_lot(l["day"], shf, L)
                for k in ("id", "packs", "start", "end", "segments", "stops", "makeLots"):
                    if g[k] != l[k]:
                        self.regen_mismatch.append((l["id"], k))
        order = lambda l: (l["day"], l["shift"], l["line"])
        self.lots = sorted(hist + [dict(l) for l in self.tl_lots], key=order)
        self.lot = {l["id"]: l for l in self.lots}
        for l in self.lots:
            l["cut"] = l["end"] != Tm(l["day"]) + next(s["end"] for s in shifts if s["id"] == l["shift"])
        self.lot_pos = {l["id"]: i for i, l in enumerate(self.lots)}
        self.shifts = shifts

    # -- trucks -------------------------------------------------------------------------------------------
    def pallets_of(self, lots):
        """The pallet rule: walk the lots in stored order; full pallets, then one part-full pallet per lot."""
        out = []
        for lid, packs in lots:
            while packs > 0:
                take = min(packs, self.pallet_packs)
                out.append((lid, take))
                packs -= take
        return out

    def build_trucks(self):
        sim, A = self.sim, self.A
        mv = A["movement"]
        self.sim_trucks = []
        for t in self.tl_trucks:
            u = dict(t)
            u["lots"] = [[self.idx_lot[i], p] for i, p in t["lots"]]
            self.sim_trucks.append(u)
        covered = {lid for t in self.sim_trucks for lid, _ in t["lots"]}
        sim_first_dispatch = min(t["day"] for t in self.sim_trucks)
        # older lots: dispatch the next day, split by channel in whole cases, 33 pallets a truck
        rg = self.R("trucks")
        dw0, dw1 = [round(h * 60) for h in mv["dispatch_window_next_day"]]
        ltime = mv["truck_load_minutes"]
        by_day = {}
        for l in self.lots:
            if l["id"] in covered or l["day"] + 1 >= sim_first_dispatch:
                continue
            share = A["products"][l["product"]]["split_share"]
            ch = split_cases(l["packs"], self.ppc, share)
            for c in CHANNELS:
                if ch[c]:
                    by_day.setdefault(l["day"] + 1, []).append((c, l["id"], ch[c]))
        hist = []
        for dday in sorted(by_day):
            doy = cdate(dday).timetuple().tm_yday
            cnt = 0
            bay_use = []
            for c in CHANNELS:
                pallets = []
                for (_, lid, packs) in sorted((x for x in by_day[dday] if x[0] == c), key=lambda x: self.lot_pos[x[1]]):
                    pallets.extend(self.pallets_of([(lid, packs)]))
                for i in range(0, len(pallets), mv["truck_pallets"]):
                    chunk = pallets[i:i + mv["truck_pallets"]]
                    cnt += 1
                    comp = {}
                    for lid, p in chunk:
                        comp[lid] = comp.get(lid, 0) + p
                    for _ in range(500):
                        dep = Tm(dday) + rg.randint(dw0, dw1)
                        ls = dep - ltime
                        free = [b for b in range(1, 6) if not any(u[0] == b and u[1] < dep and ls < u[2] for u in bay_use)]
                        if free:
                            bay = rg.choice(free)
                            break
                    else:
                        raise RuntimeError("no free dock bay")
                    bay_use.append((bay, ls, dep))
                    drive = mv[c]["road_days"] * 1440 if c == "export" else round(mv[c]["drive_hours"] * 60)
                    hist.append(dict(id="TR-%03d-%d" % (doy, cnt), channel=c, bay=bay, day=dday, loadStart=ls, depart=dep,
                                     arrive=dep + drive, lots=[[k, v] for k, v in comp.items()],
                                     location=self.locs[LOC_KEY[c]],
                                     packs=sum(comp.values()), pallets=len(chunk)))
        hist.sort(key=lambda t: (t["loadStart"], t["id"]))
        tot = sum(t["pallets"] for t in hist)
        nxt = min(t["pal0"] for t in self.tl_trucks) - tot
        assert nxt >= 1
        for t in hist:
            t["pal0"] = nxt
            nxt += t["pallets"]
        self.hist_trucks = hist
        self.trucks = hist + self.sim_trucks
        n_hist = len(hist)
        srt = sorted(self.trucks, key=lambda t: (t["loadStart"], t["id"]))
        for i, t in enumerate(srt):
            t["delivery_no"] = "%05d" % (80001 + i - n_hist)
        self.n_hist_trucks = n_hist
        self.truck = {t["id"]: t for t in self.trucks}

    # -- make-lots, tankers, farms ------------------------------------------------------------------------
    def build_make(self):
        """Make-lots, tanker runs and farm pickups (records part 2, audit items a1 to a3).

        The simulated days (Day -8 to +5) come from the simulator: its make-lots (vat, times, kg, the two tankers unloaded just
        before each one) and its tanker runs, with the farm stops of tanker-gps.js where it has them (Day -7 to +5).
        Every earlier made date, from the cheese of the oldest pack lot up to the day before the simulator's, is built here the
        same way as the simulated days: 24 make-lots a day on 8 vats (3 batches each, starts inside the simulator's start
        window), 16 tanker runs a day by 9 tankers (7 do two runs, at most 2 unloading at once, real road times), and each
        make-lot made from the silo milk of the two runs unloaded just before it started. This includes the four weeks from
        26 September that no pack lot of the data was cut from yet (the cheese is still ripening at the end). Both alarm
        worlds hold the same make-lots: the cheese was made weeks before either alarm.
        Kept from the simulator's make history (sim-events.js makeHistory, made 13 to 22 September): the id and kg of each
        make-lot, and its vat when that vat has a free batch that day (a vat makes 3 batches a day; the history gave some vats
        up to 7, which do not fit). M2609-14 keeps its tankers T-1031 and T-1053 (their first runs, with the litres the
        history gives) and its start at 07:30; M2609-15 keeps 09:30."""
        sim, A = self.sim, self.A
        up = A["upstream"]
        self.route_of = {t: r for r in up["routes"] for t in r["tankers"]}
        hist_rec = {h["id"]: h for h in sim["makeHistory"]}
        yl = up["cheese_yield"]
        keep = (1 - yl["ripening_loss"]) * yl["packs_share"]
        shf_of = {s["id"]: s for s in self.shifts}
        line_of = {L["line"]: L for L in A["plant"]["lines"]}
        slot_of_j = {}
        for slot, (j0, k) in self.slot_j.items():
            for q in range(k):
                slot_of_j[j0 + q] = slot
        lpk = up["litres_milk_per_kg_cheese"]

        def kg_of(md, j, mid):
            """The kg of a make-lot by the simulator's rule: it follows the full-shift packs of the lot cut from it."""
            if mid in hist_rec:
                return hist_rec[mid]["kg"]
            shift, ln = slot_of_j[j]
            day = (md - DAY0).days + self.ripe
            full = self.gen_lot(day, shf_of[shift], line_of[ln])["packs"]
            total = full * A["products"]["sliced"]["pack_grams"] / 1000 / keep
            u = random.Random(f"{self.seed}:mkkg:{mid}").uniform(-yl["make_lot_kg_noise"], yl["make_lot_kg_noise"])
            return int(round(total / self.slot_j[slot_of_j[j]][1] * (1 + u) / 10)) * 10

        sim_first = min(m["day"] for m in sim["makeLots"])                 # Day -8: the simulator's first made date
        d_first = cdate(self.first_hist - self.ripe)
        d_last = cdate(sim_first - 1)
        pins = {"M2609-14": 7 * 60 + 30, "M2609-15": 9 * 60 + 30}
        pin_runs = {"2026-09-20": {"T-1031": (6 * 60 + 10, 28300), "T-1053": (6 * 60 + 30, 29700)}}
        pin_make = {"2026-09-20": ("M2609-14", 7 * 60 + 30)}
        self.make_orders = []
        self.vat_moved = []
        hist_runs = []
        md = d_first - timedelta(days=1)
        day_kg = {}
        while md <= d_last:
            if md >= d_first:
                items = []
                for j in range(self.mpd):
                    mid = self.make_id(md, j)
                    items.append(dict(id=mid, j=j, kg=kg_of(md, j, mid), pref=hist_rec[mid]["vat"] if mid in hist_rec else None,
                                      pin=pins.get(mid)))
                plan = self.schedule_day(md, items, lpk)
                day_kg[md] = sum(p["kg"] for p in plan)
                for p in plan:
                    if p["pref"] is not None and p["vat"] != p["pref"]:
                        self.vat_moved.append((p["id"], p["pref"], p["vat"]))
                    off = Tm((md - DAY0).days)
                    self.make_orders.append(dict(id=p["id"], date=md.isoformat(), vat=p["vat"], kg=p["kg"], start=off + p["s"],
                                                 end=off + p["s"] + int(up["make_lot_vat_hours"] * 60), runs=[], kind="old"))
            pm = pin_make.get(md.isoformat())
            hist_runs += self.plan_tanker_day(md, day_kg.get(md), lpk, pin_runs.get(md.isoformat()),
                                              None if pm is None else pm[1])
            md += timedelta(days=1)
        # the two runs unloaded just before a history make-lot started (the simulated days' rule; it may be the day before)
        hist_runs.sort(key=lambda r: (r["unl_end"], r["tanker"], r["date"], r["run_no"]))
        ends = [r["unl_end"] for r in hist_runs]
        import bisect
        for m in self.make_orders:
            k = bisect.bisect_right(ends, m["start"])
            m["runs"] = hist_runs[max(0, k - 2):k]
        m14 = next(m for m in self.make_orders if m["id"] == "M2609-14")
        assert [(r["tanker"], r["run_no"]) for r in m14["runs"]] == [("T-1031", 1), ("T-1053", 1)], m14["runs"]
        # the simulator's own make-lots and tanker rounds (Day -8 to +5), with the farm stops of tanker-gps.js
        gps = {(r["id"], r["day"], r["run"]): r for r in load_gps()["runs"]}
        tk_by = {}
        for t in sim["tankers"]:
            g = gps.get((t["id"], t["day"], t["run"]))
            run = dict(tanker=t["id"], route=t["route"], litres=t["litres"], farms=t["farms"], arrive=t["arrive"],
                       unl_end=t["unloadEnd"], run_no=t["run"], date=cdate(t["day"]).isoformat(), bay=t["bay"], depart=t["depart"])
            rng = self.R("pickups:%s/%s/%d" % (t["id"], run["date"], t["run"]))
            if g:
                run["stops"] = [(s["farm"], s["litres"], int(round(s["arr"])), s["temp"]) for s in g["stops"]]
                run["arrive_temp"] = g["arriveTemp"]
                assert sum(s[1] for s in run["stops"]) == t["litres"] and int(round(g["arrive"])) == t["arrive"]
            else:
                run["stops"] = self.farm_stops(t["farms"], t["litres"], t["depart"], rng)
                run["arrive_temp"] = round(max(s[3] for s in run["stops"]) + 0.2, 1)
            tk_by[(t["id"], t["day"], t["run"])] = run
        self.sim_tankers = sim["tankers"]
        for m in sim["makeLots"]:
            runs = [tk_by[(tk["id"], tk["day"], tk["run"])] for tk in m["tankers"]]
            self.make_orders.append(dict(id=m["id"], date=cdate(m["day"]).isoformat(), vat=m["vat"], kg=m["kg"],
                                         start=m["start"], end=m["end"], runs=runs, kind="sim"))
        self.make_orders.sort(key=lambda m: (m["start"], m["id"]))
        assert len({m["id"] for m in self.make_orders}) == len(self.make_orders), "make-lot ids collide"
        self.all_runs = {}
        for r in hist_runs + list(tk_by.values()):
            rid = "%s/%s/%d" % (r["tanker"], r["date"], r["run_no"])
            assert rid not in self.all_runs, rid
            self.all_runs[rid] = r
        self.make_extra = set()          # data version 13 had extra make-lots in alarm C's world; now both worlds hold them all

    def farm_stops(self, farms, litres, depart, rng):
        """Metered litres, arrival minute and tank temperature at each farm of a round, in the order that drives shortest."""
        order = real_roads.best_order(farms)
        q = split_weighted(litres // 10, [rng.randint(70, 130) for _ in order])
        out, t, prev = [], depart, "dairy"
        for f, l10 in zip(order, q):
            t += real_roads.leg(prev, f)[0]["car_min"] * real_roads.TRUCK_FACTOR
            out.append((f, l10 * 10, int(round(t)), round(rng.uniform(*FARM_TEMP), 1)))
            t += real_roads.HOOKUP_MIN + l10 * 10 / real_roads.PUMP_L_PER_MIN
            prev = f
        return out

    def schedule_day(self, md, items, lpk):
        """Vats and start times of the 24 make-lots of one history day, as the simulator plans its days: 3 batches a vat, the
        first within two hours of the window's start, each next one after the batch and its wash, all starts inside the
        window. A make-lot of the simulator's history keeps its vat while that vat has a free batch. The plan is drawn
        again until the three pasteurisers can heat every vat fill with at most PAST_MAX_WAIT minutes of waiting."""
        up = self.A["upstream"]
        vats, per = up["vats"], self.mpd // up["vats"]
        D = int(up["make_lot_vat_hours"] * 60) + up["make_lot_wash_minutes"]
        w0, w1 = [round(h * 60) for h in up["make_lot_start_window"]]
        rng = self.R("mkday:" + md.isoformat())
        has_pref = any(i["pref"] is not None for i in items)
        for _attempt in range(2000):
            plan = [dict(i) for i in items]
            if has_pref:
                cnt = {v: 0 for v in range(1, vats + 1)}
                for p in sorted(plan, key=lambda p: (p["pin"] is None, p["j"])):
                    if cnt[p["pref"]] < per:
                        p["vat"] = p["pref"]
                        cnt[p["vat"]] += 1
                    else:
                        p["vat"] = None
                for p in plan:
                    if p["vat"] is None:
                        lo = min(cnt.values())
                        p["vat"] = rng.choice([v for v in cnt if cnt[v] == lo])
                        cnt[p["vat"]] += 1
                for v in range(1, vats + 1):
                    mine = sorted((p for p in plan if p["vat"] == v), key=lambda p: p["j"])
                    pin = next((p["pin"] for p in mine if p["pin"] is not None), None)
                    slots = self.vat_slots(rng, per, D, w0, w1, pin)
                    free = [s for s in slots if s != pin]
                    for p in mine:
                        p["s"] = p["pin"] if p["pin"] is not None else free.pop(0)
            else:
                slots = sorted((s, v) for v in range(1, vats + 1) for s in self.vat_slots(rng, per, D, w0, w1, None))
                for p, (s, v) in zip(sorted(plan, key=lambda p: p["j"]), slots):
                    p["s"], p["vat"] = s, v
            # the pasteurisers: a vat fill of litres / flow minutes, one vat at a time per unit, a flush between two
            busy = [[] for _ in range(PAST_UNITS)]
            ok = True
            for p in sorted(plan, key=lambda p: (p["s"], p["id"])):
                dur = -(-p["kg"] * lpk * 60 // PAST_FLOW_L_H)
                best = None
                for n in range(PAST_UNITS):
                    t = p["s"]
                    for x, y in sorted(busy[n]):
                        if t < y + PAST_CHANGE_MIN and x < t + dur + PAST_CHANGE_MIN:
                            t = y + PAST_CHANGE_MIN
                    if best is None or t < best[0]:
                        best = (t, n)
                if best[0] - p["s"] > PAST_MAX_WAIT:
                    ok = False
                    break
                busy[best[1]].append((best[0], best[0] + dur))
            if ok:
                return plan
        raise RuntimeError("no make plan for %s" % md)

    @staticmethod
    def vat_slots(rng, per, D, w0, w1, pin):
        """Start minutes of one vat's batches: the first within 120 minutes of the window's start, each next one at least a
        batch and its wash later and within 120 minutes of that, all inside the window (5-minute steps). A pinned start
        takes the slot it falls in."""
        if pin is None:
            out, prev = [], None
            for k in range(per):
                lo = w0 if prev is None else prev + D
                hi = min(w1 - (per - 1 - k) * D, lo + 120)
                s = lo + 5 * rng.randint(0, max(0, (hi - lo) // 5))
                out.append(s)
                prev = s
            return out
        before = max(0, min(per - 1, (pin - w0) // D))
        out = [pin]
        nxt = pin
        for k in range(per - 1 - before):
            lo = nxt + D
            hi = min(w1 - (per - 2 - before - k) * D, lo + 120)
            nxt = lo + 5 * rng.randint(0, max(0, (hi - lo) // 5))
            out.append(nxt)
        prv = pin
        for k in range(before):
            hi = prv - D
            lo = max(w0 + (before - 1 - k) * D, hi - 120)
            prv = hi - 5 * rng.randint(0, max(0, (hi - lo) // 5))
            out.insert(0, prv)
        assert all(w0 <= s <= w1 for s in out) and all(b - a >= D for a, b in zip(out, out[1:])), (out, pin)
        return out

    def plan_tanker_day(self, md, make_kg, lpk, pin_runs=None, pin_start=None):
        """The 16 tanker runs of one history day by the simulator's rule (gen_sim.py, version 8 on): 9 tankers, 7 of them
        do a second run; each run's farms and litres are drawn first, its round takes the real road time; first runs arrive
        in the first-run window, all in the arrival window; at most 2 unload at once (2 bays). The day is drawn again until
        its milk is within 9.6 to 10.4 litres per kg of the cheese made that day. Pinned runs keep their arrival and litres
        and visit every farm of their round; then no other run may finish unloading between the last pinned run and the
        pinned make start, so that the rule gives that make-lot exactly the pinned runs."""
        up = self.A["upstream"]
        rng = self.R("tk:" + md.isoformat())
        tids = list(up["tanker_ids"])
        unl, nbays = up["tanker_unload_minutes"], up["tanker_bays"]
        wk0, wk1 = [round(h * 60) for h in up["tanker_arrival_window"]]
        f0, f1 = [round(h * 60) for h in up["first_run_window"]]
        sl0, sl1 = up["second_run_slack_minutes"]
        pin_runs = pin_runs or {}

        def draw(tid):
            rt = self.route_of[tid]
            lit = rng.randint(up["tanker_litres_min"] // 100, up["tanker_litres_max"] // 100) * 100
            farms = sorted(rng.sample(rt["farms"], rng.randint(2, len(rt["farms"]))))
            return lit, farms, math.ceil(round_minutes(farms, lit))
        day_rel = (md - DAY0).days
        for _attempt in range(20000):
            two = set(rng.sample(tids, up["two_run_tankers"]))
            runs = []
            for tid in tids:
                if tid in pin_runs:
                    a1, lit1 = pin_runs[tid]
                    farms1 = sorted(self.route_of[tid]["farms"])
                    trip1 = math.ceil(round_minutes(farms1, lit1))
                else:
                    lit1, farms1, trip1 = draw(tid)
                    a1 = rng.randint(f0, f1)
                runs.append((a1, tid, trip1, lit1, farms1))
                if tid in two:
                    lit2, farms2, trip2 = draw(tid)
                    runs.append((a1 + unl + up["tanker_turnaround_minutes"] + rng.randint(sl0, sl1) + trip2, tid, trip2, lit2, farms2))
            runs.sort(key=lambda x: (x[0], x[1]))
            free_at, bays, ok = [-10 ** 9] * nbays, [], runs[0][0] >= wk0 and runs[-1][0] <= wk1
            for a, tid, trip, lit, farms in runs:
                b = next((q for q in range(nbays) if free_at[q] <= a), None)
                if b is None:
                    ok = False
                    break
                free_at[b] = a + unl
                bays.append(b + 1)
            if ok and make_kg:
                ok = 9.6 <= sum(x[3] for x in runs) / make_kg <= 10.4
            if ok and pin_runs:
                first_pin = min(a + unl for a, tid, *_ in runs if tid in pin_runs and a == pin_runs[tid][0])
                ok = not any(first_pin < a + unl <= pin_start for a, tid, *_ in runs if not (tid in pin_runs and a == pin_runs[tid][0]))
            if ok:
                break
        else:
            raise RuntimeError("no tanker plan for %s" % md)
        out, seen = [], {}
        for (a, tid, trip, lit, farms), bay in zip(runs, bays):
            seen[tid] = seen.get(tid, 0) + 1
            at = Tm(day_rel) + a
            r = dict(tanker=tid, route=self.route_of[tid]["id"], litres=lit, farms=farms, arrive=at, unl_end=at + unl, run_no=seen[tid],
                     date=md.isoformat(), bay=bay, depart=at - trip)
            prng = self.R("pickups:%s/%s/%d" % (tid, r["date"], r["run_no"]))
            r["stops"] = self.farm_stops(farms, lit, r["depart"], prng)
            r["arrive_temp"] = round(max(s[3] for s in r["stops"]) + prng.choice([0.1, 0.2, 0.3]), 1)
            out.append(r)
        return out


# ---------------------------------------------------------------------------------------------------------------
# layer 1 generation
def clean_plan(W):
    """Weekly deep cleans (hand cleans after the last shift): the simulator's four verified ones (assumptions.json) and the
    grater's, and in the history one a week back from each. The cleans after the simulator's own four are not written."""
    rec = W.A["records"]["verified_cleanings"]
    anchors = [("SL-%d" % c["slicer"], c["day"]) for c in rec] + [("GR-5", GRATER_CLEAN_DAY)]
    out = []
    for eq, d in anchors:
        out.append((eq, d))
        k = 1
        while d - 7 * k >= W.first_hist:
            out.append((eq, d - 7 * k))
            k += 1
    return sorted(out, key=lambda x: (x[1], x[0]))


def build_layer1(W):
    A, sim, END = W.A, W.sim, W.END
    ENDI = W.END_ISO
    T = {t: [] for t in L1}
    ok = lambda s: s is not None and s <= ENDI           # known by the end of the generated data

    def end_or_none(s):
        return s if ok(s) else None

    # ---- customers
    cust = [(W.locs["retailer_dc"], "Retailer distribution centre", "retailer", "Køge"),
            (W.locs["wholesaler_wh"], "Wholesaler warehouse", "wholesaler", "Ishøj"),
            (W.locs["manufacturer_store"], "Food manufacturer store", "manufacturer", "Odense"),
            (W.locs["importer"], "Importer", "export", None)]
    start_hist = m2iso(Tm(W.first_hist))
    for g, n, ch, tw in cust:
        T["erp_customers"].append(dict(customer_gln=g, name=n, channel=ch, town=tw, t_recorded=start_hist,
                                       sold_to_gln=gln(GLN_PREFIX[ch], 1), ship_to_gln=gln(GLN_PREFIX[ch], 10)))
        for k, role in enumerate(CONTACT_ROLES, 1):
            T["erp_customer_contacts"].append(dict(
                contact_id="%s/%d" % (g, k), customer_gln=g, role=role, channel="phone" if role == "out of hours" else "email",
                email="%s@%s" % (role.replace(" ", "-"), MAIL_DOMAIN[ch]),
                phone="%s 0000 %02d%02d" % ("+00" if ch == "export" else "+45", CHANNELS.index(ch) + 1, k), t_recorded=start_hist))
    T["erp_plants"].append(dict(plant_id=DAIRY_PLANT[0], name=DAIRY_PLANT[1], gln=gln(DAIRY_PLANT[2], 1), t_recorded=start_hist))
    # material master (records part 2): the consumer pack GTIN-13 and the case GTIN-14 (indicator 1) on the dairy's prefix
    for kind in ("sliced", "grated"):
        p = A["products"][kind]
        g13 = DAIRY_PLANT[2] + GTIN_ITEM[kind]
        g13 += gs1_digit(g13)
        g14 = "1" + g13[:-1]
        g14 += gs1_digit(g14)
        T["erp_materials"].append(dict(material_no=MATERIAL_NO[kind], description=p["name"], material_type="FERT", legacy_code=W.prod_code[kind],
                                       gtin=g13, case_gtin=g14, pack_g=p["pack_grams"], packs_per_case=p["packs_per_case"],
                                       cases_per_pallet=p["cases_per_pallet"], case_net_kg=round(p["pack_grams"] * p["packs_per_case"] / 1000, 2),
                                       shelf_life_days=W.shelf, storage="chilled, 2 to 4 C", t_recorded=start_hist))
    T["erp_materials"].append(dict(material_no=MATERIAL_NO["block"], description="Semi-hard cheese, block for ripening (a make-lot)",
                                   material_type="HALB", legacy_code=None, gtin=None, case_gtin=None, pack_g=None, packs_per_case=None,
                                   cases_per_pallet=None, case_net_kg=None, shelf_life_days=None, storage="ripening store",
                                   t_recorded=start_hist))
    chan_of = {g: ch for g, _, ch, _ in cust}

    # ---- MES: pack runs, consumption, stops
    lots = W.lots
    # MES order numbers: one counter for pack-run orders and make orders, rising with the start time (4 digits, more if needed).
    # The SAP-style process order number (records part 2) is a new column: its own range per order type, rising with the start.
    order_items = sorted([(l["start"], 1, l["id"]) for l in lots] + [(m["start"], 0, m["id"]) for m in W.make_orders])
    order_of = {(k, i): n for n, (_, k, i) in enumerate(order_items, 1)}
    po_of = {}
    for k, base in ((0, 1000000), (1, 1100000)):
        for n, (_, _, i) in enumerate((x for x in order_items if x[1] == k), 1):
            po_of[(k, i)] = "%07d" % (base + n)
    W.po_of = po_of
    for l in lots:
        l["order_no"] = "%04d" % order_of[(1, l["id"])]
    bb = lambda l: (cdate(l["day"]) + timedelta(days=W.shelf)).isoformat()
    for l in lots:
        ts, te = m2iso(l["start"]), m2iso(l["end"])
        if not ok(ts):
            continue
        done = ok(te)
        T["mes_pack_runs"].append(dict(
            lot_id=l["id"], order_no=l["order_no"], product_code=W.prod_code[l["product"]], line_id="LN-%d" % l["line"],
            hall=l["hall"], slicer_id=("SL-%d" % l["slicer"]) if l["slicer"] else None, shift=l["shift"], t_start=ts,
            t_end=te if done else None, packs=l["packs"] if done else None, rate_per_h=l["rate"],
            pack_g=A["products"][l["product"]]["pack_grams"], best_before=bb(l), t_recorded_start=ts,
            t_recorded_end=te if done else None, process_order_no=po_of[(1, l["id"])], material_no=MATERIAL_NO[l["product"]]))
        for mid in l["makeLots"]:
            T["mes_consumption"].append(dict(lot_id=l["id"], input_lot_id=mid, input_type="make_lot", qty_kg=None,
                                             t_scanned=ts, t_recorded=ts))
        for q, (a, b) in enumerate(l["stops"], 1):
            sa, sb = m2iso(a), m2iso(b)
            if ok(sa):
                T["mes_stops"].append(dict(stop_id="%s/%d" % (l["id"], q), lot_id=l["id"], line_id="LN-%d" % l["line"],
                                           t_start=sa, t_end=end_or_none(sb), reason=None, t_recorded_start=sa,
                                           t_recorded_end=end_or_none(sb)))
    have_mk = {m["id"] for m in W.make_orders}
    assert all(mid in have_mk for l in lots for mid in l["makeLots"]), "a pack lot names a make-lot that was not made"

    # ---- MES make orders, mes_consumption of tanker runs, milk collection, vat cleans
    mo_pos = sorted(W.make_orders, key=lambda m: (m["start"], m["id"]))
    # vat wash numbers per (made date, vat), in start order (records part 2: both worlds hold the same make-lots)
    cip_no, cnt_ = {}, {}
    for m in mo_pos:
        if ok(m2iso(m["start"])) and ok(m2iso(m["end"])):
            key = (date.fromisoformat(m["date"]), m["vat"])
            cnt_[key] = cnt_.get(key, 0) + 1
            cip_no[m["id"]] = cnt_[key]
    for i, m in enumerate(mo_pos):
        ts, te = m2iso(m["start"]), m2iso(m["end"])
        if not ok(ts):
            continue
        ono = "%04d" % order_of[(0, m["id"])]
        T["mes_make_orders"].append(dict(order_no=ono, make_lot_id=m["id"], vat_id="VAT-%d" % m["vat"],
                                         product="semi-hard cheese", kg=m["kg"], t_start=ts, t_end=end_or_none(te),
                                         t_recorded_start=ts, t_recorded_end=end_or_none(te), process_order_no=po_of[(0, m["id"])],
                                         material_no=MATERIAL_NO["block"]))
        for r in m["runs"]:
            rid = "%s/%s/%d" % (r["tanker"], r["date"], r["run_no"])
            T["mes_consumption"].append(dict(lot_id=m["id"], input_lot_id=rid, input_type="tanker_run", qty_kg=None,
                                             t_scanned=ts, t_recorded=ts))
        if ok(te):
            d0 = date.fromisoformat(m["date"])    # the id carries the made date
            cs = add_min(te, 15)
            ce = add_min(te, 60)
            if ok(ce):
                T["cip_cycles"].append(dict(
                    cycle_id="CIP-%02d%03d-VAT%d-%d" % (d0.year % 100, d0.timetuple().tm_yday, m["vat"], cip_no[m["id"]]),
                    equipment_id="VAT-%d" % m["vat"], circuit="vat %d" % m["vat"], programme="caustic wash", temp_c=75.0,
                    duration_min=20, t_start=cs, t_end=ce, result="passed", t_recorded_start=cs, t_recorded_end=ce))
    plan_pasteurisation(W, T, order_of)
    # tanker runs, metered farm pickups (litres, tank temperature, sample bottle) and the intake tests (audit a1 to a3)
    for rid in sorted(W.all_runs):
        r = W.all_runs[rid]
        ta, tu = m2iso(r["arrive"]), m2iso(r["unl_end"])
        if not ok(ta):
            continue
        T["mc_tanker_runs"].append(dict(run_id=rid, tanker_id=r["tanker"], route=r["route"], run_date=r["date"],
                                        run_no=r["run_no"], litres=r["litres"], t_arrive=ta, t_unload_end=end_or_none(tu),
                                        bay=r["bay"], t_recorded_start=ta, t_recorded_end=end_or_none(tu), t_depart=m2iso(r["depart"])))
        yymmdd = r["date"][2:4] + r["date"][5:7] + r["date"][8:10]
        for i, (f, lit, tp, temp) in enumerate(r["stops"], 1):
            tps = m2iso(tp)
            if ok(tps):
                T["mc_farm_pickups"].append(dict(pickup_id="%s/%d" % (rid, i), run_id=rid, farm_id=f, stop_no=i, litres=lit,
                                                 temp_c=temp, farm_sample_id="S%s-%s-%d-%d" % (yymmdd, r["tanker"][2:], r["run_no"], i),
                                                 t_pickup=tps, t_recorded=tps))
        tr = W.R("intake:" + rid)
        vals = {"antibiotic": (None, "negative"), "temperature": (r["arrive_temp"], "passed"),
                "acidity": (round(tr.uniform(6.4, 7.0), 1), "passed"), "sensory": (None, "normal")}
        for k, (test, method, unit, lim) in enumerate(INTAKE_TESTS, 1):
            tt = m2iso(r["arrive"] + (INTAKE_TEST_MIN if test == "antibiotic" else 2 + k))
            if ok(tt):
                v, res = vals[test]
                T["mc_intake_tests"].append(dict(test_id="%s/%d" % (rid, k), run_id=rid, test=test, method=method, value=v, unit=unit,
                                                 result=res, limit_text=lim, t_tested=tt, by_role="milk reception operator", t_recorded=tt))

    # ---- offcut sheets (paper): only where the simulator holds a record; typed in the next day at 08:00
    for l in lots:
        if l["offcutSources"] and ok(m2iso(l["end"])):
            tw = m2iso(l["end"])
            tr = (date.fromisoformat(tw[:10]) + timedelta(days=1)).isoformat() + "T08:00"
            for s in l["offcutSources"]:
                if ok(tr):
                    T["forms_offcut_sheets"].append(dict(grated_lot_id=l["id"], source_lot_id=s, qty_kg=None, t_written=tw,
                                                         t_recorded=tr))

    # ---- deliveries, pallets
    for t in sorted(W.trucks, key=lambda t: (t["loadStart"], t["id"])):
        dep = m2iso(t["depart"])
        if not ok(dep):
            continue
        arr = m2iso(t["arrive"])
        did = t["delivery_no"]
        t["delivery_id"] = did
        T["erp_deliveries"].append(dict(delivery_id=did, customer_gln=t["location"], truck_id=t["id"], t_goods_issue=dep,
                                        t_eta=arr, t_delivered=arr if ok(arr) else None, t_recorded_issue=dep,
                                        t_recorded_delivered=arr if ok(arr) else None, delivery_no="%08d" % (80100000 + int(did))))
        for ln, (lid, packs) in enumerate(t["lots"], 1):
            kind = W.lot[lid]["product"]
            ppc = A["products"][kind]["packs_per_case"]
            assert packs % ppc == 0, (did, lid, packs)
            T["erp_delivery_lines"].append(dict(delivery_id=did, line_no=ln, product_code=W.prod_code[kind],
                                                lot_id=lid, packs=packs, t_recorded=dep, material_no=MATERIAL_NO[kind], unit="CS",
                                                cases=packs // ppc, net_kg=round(packs * A["products"][kind]["pack_grams"] / 1000, 2)))
        pn = t["pal0"]
        for lid, packs in W.pallets_of(t["lots"]):
            T["wms_pallets"].append(dict(pallet_id="P%06d" % pn, lot_id=lid, packs=packs, truck_id=t["id"],
                                         t_load_start=m2iso(t["loadStart"]), t_recorded=dep, sscc=sscc(DAIRY_PLANT[2], pn)))
            pn += 1
        assert pn == t["pal0"] + t["pallets"], t["id"]
    plan_tms(W, T)
    # stock moves: put away at run end; load per truck and lot (numbered in time order)
    moves = []
    for l in lots:
        te = m2iso(l["end"])
        if ok(te):
            moves.append((te, te, l["id"], "put_away", "LN-%d" % l["line"], "COLD", l["packs"]))
    for t in W.trucks:
        dep = m2iso(t["depart"])
        if ok(dep):
            for lid, packs in t["lots"]:
                moves.append((m2iso(t["loadStart"]), dep, lid, "load", "COLD", t["id"], packs))
    moves.sort(key=lambda x: (x[1], x[0], x[2], x[3], x[5]))
    for i, (te, tr, lid, mt, fl, tl, q) in enumerate(moves, 1):
        T["wms_stock_moves"].append(dict(move_id="MV-26-%04d" % i, lot_id=lid, move_type=mt, from_loc=fl, to_loc=tl, qty=q,
                                         t_event=te, t_recorded=tr))

    # ---- cleaning records, lab programme
    cleans = clean_plan(W)
    clean_rows = {}
    for eq, d in cleans:
        ts = m2iso(Tm(d, 22, 30))
        te = add_min(ts, 100)
        d0 = date.fromisoformat(ts[:10])
        cid = "CIP-%02d%03d-%s-1" % (d0.year % 100, d0.timetuple().tm_yday, eq.replace("-", ""))
        tpc = (date.fromisoformat(te[:10])).isoformat() + "T05:45"
        row = dict(clean_id=cid, equipment_id=eq, clean_type="deep", t_start=ts, t_end=te,
                   signed_by_role="sanitation", pre_start_check="visual and surface hygiene test: pass", t_pre_start_check=tpc,
                   t_recorded_start=te, t_recorded_end=te, t_recorded_check=tpc, site=None, reason=None, planned_minutes=None)
        if ok(te):
            if not ok(tpc):
                row.update(pre_start_check=None, t_pre_start_check=None, t_recorded_check=None)
            T["cip_manual_cleans"].append(row)
            clean_rows[cid] = (eq, row)
    plan_lims(W, T, clean_rows)
    plan_daily_cleans(W, T)
    plan_clean_steps(W, T)

    # ---- maintenance: ordinary jobs after the last shift, never on a slicer
    plan_cmms(W, T)
    # ---- stock status: holds and releases of the alarm (events of the simulator)
    held = [e for e in W.tl_events if e[2] == "stock_held"]
    rel = [e for e in W.tl_events if e[2] == "released"]
    ss_rows = []
    for e in held:
        ss_rows.append((m2iso(e[0]), W.idx_lot[e[3]], "hold", e[6]))
    for e in rel:
        ss_rows.append((m2iso(e[0]), W.idx_lot[e[3]], "release", e[6]))
    ss_rows.sort(key=lambda x: (x[0], 0 if x[2] == "hold" else 1, x[1]))
    rep = W.alarm_report
    al = ALARMS[W.alarm]
    for i, (t, lid, st, packs) in enumerate(ss_rows):
        reason = ("hall %s stock at alarm; report %s v1" % (al["hall"], rep)) if st == "hold" else "released; swab reports of %s reviewed" % al["t_new_reports"]
        T["erp_stock_status"].append(dict(status_id="SS-26-%04d" % (1 + i), lot_id=lid, status=st, packs=packs, reason=reason,
                                          set_by_role="quality manager", t_effective=t, t_recorded=t))
    # ---- quality system (case, decisions, notices, replies, actions, non-conformances) and the ERP batch status
    plan_qms(W, T)
    return T



def plan_daily_cleans(W, T):
    """Daily cleans of the slicers and the grater (records part 2, docs/decision-slicer-3-likely-cause.md): a full wet clean
    by the sanitation team after the last shift of each day the machine ran (not on the evening of its weekly deep clean,
    which replaces it; not after a run the alarm cut short), with a visual pre-start check the next morning; and a short
    clean by the line operator between the two shifts. Only on days the machine's line packed in this alarm world. One full
    clean, slicer 3 after the last shift of Day -1, is cut short: its disinfection step is not signed and it ends early."""
    ENDI = W.END_ISO
    deep_eve = {(r["equipment_id"], r["t_start"][:10]) for r in T["cip_manual_cleans"] if r["clean_type"] == "deep"}
    lines = W.A["plant"]["lines"]
    machines = [("SL-%d" % L["slicer"], L["line"]) for L in lines if L["slicer"]] + \
               [("GR-%d" % L["line"], L["line"]) for L in lines if L["product"] == "grated"]
    W.clean_plan_steps = {}
    rows = []
    for eq, ln in machines:
        for day in range(W.first_hist, 6):
            la, lb = W.lot.get(lot_code(day, ln, "A")), W.lot.get(lot_code(day, ln, "B"))
            d = cdate(day)
            yd = "%02d%03d" % (d.year % 100, d.timetuple().tm_yday)
            r = W.R("clean:%s:%s" % (eq, d.isoformat()))
            if la and lb and not la["cut"] and la["end"] <= Tm(day, *SHORT_START):
                s = Tm(day, *SHORT_START)
                dur = r.randint(*SHORT_MIN)
                assert s + dur <= lb["start"], (eq, day)
                rows.append(("short", eq, "CIP-%s-%s-S" % (yd, eq.replace("-", "")), s, dur, dur, None))
            last = lb or la
            if last and not last["cut"] and (eq, d.isoformat()) not in deep_eve:
                s = Tm(day, *DAILY_FULL_START)
                planned = 5 * r.randint(DAILY_FULL_MIN[0] // 5, DAILY_FULL_MIN[1] // 5)
                skip = CUT_SHORT[2] if (eq, day) == CUT_SHORT[:2] else None
                mins = step_minutes("daily_full", planned)
                actual = planned - (mins[[x[0] for x in STEPS["daily_full"]].index(skip)] if skip else 0)
                rows.append(("daily_full", eq, "CIP-%s-%s-F" % (yd, eq.replace("-", "")), s, planned, actual, skip))
    for kind, eq, cid, s, planned, actual, skip in rows:
        ts, te = m2iso(s), m2iso(s + actual)
        if not te <= ENDI:
            continue
        row = dict(clean_id=cid, equipment_id=eq, clean_type=kind, t_start=ts, t_end=te, signed_by_role=CLEAN_ROLE[kind],
                   pre_start_check=None, t_pre_start_check=None, t_recorded_start=te, t_recorded_end=te, t_recorded_check=None,
                   site=None, reason=None, planned_minutes=planned)
        if kind == "daily_full":
            tpc = (date.fromisoformat(te[:10]) + timedelta(days=1 if te[11:] > "06:00" else 0)).isoformat() + "T05:45"
            if tpc <= ENDI:
                row.update(pre_start_check="visual pre-start check: pass", t_pre_start_check=tpc, t_recorded_check=tpc)
        T["cip_manual_cleans"].append(row)
        W.clean_plan_steps[cid] = skip


def step_minutes(kind, total):
    """Minutes of each step of a clean of `total` planned minutes (shares of STEPS, the last step takes the remainder)."""
    sh = [x[2] for x in STEPS[kind]]
    out = [int(round(total * f)) for f in sh[:-1]]
    return out + [total - sum(out)]


def plan_clean_steps(W, T):
    """The steps of every hand clean as ticked and signed on its sheet (cip_clean_steps): deep cleans, drain re-cleans and the
    daily cleans. A step is signed by the role that signs the clean, at the end of the step. A step that was not done has
    done 0, no signature and no time (the cut-short clean: its disinfection step); the steps after it move earlier."""
    skips = getattr(W, "clean_plan_steps", {})
    for c in T["cip_manual_cleans"]:
        kind = c["clean_type"]
        skip = skips.get(c["clean_id"])
        total = c["planned_minutes"] or (iso2m(c["t_end"]) - iso2m(c["t_start"]))
        t = iso2m(c["t_start"])
        for n, ((step, chem, _), mi) in enumerate(zip(STEPS[kind], step_minutes(kind, total)), 1):
            done = step != skip
            if done:
                t += mi
            T["cip_clean_steps"].append(dict(clean_id=c["clean_id"], step_no=n, step=step, chemical=chem, done=1 if done else 0,
                                             signed_by_role=c["signed_by_role"] if done else None, t_done=m2iso(t) if done else None,
                                             t_recorded=c["t_recorded_end"]))
        assert t == iso2m(c["t_end"]), (c["clean_id"], m2iso(t), c["t_end"])


def plan_tms(W, T):
    """Transport system (records part 2, review 4.3): one shipment per truck trip with one stop (the delivery), the proof of
    delivery signed by the customer's goods-in, and the trailer's temperature recorder (a reading every 15 minutes from the
    load start to the end of unloading; the door is open at the dock). ERP keeps its delivery: the trip departs at the goods
    issue and arrives (geofence) at the ERP delivered time. Planned times differ from the actual by a few seeded minutes.
    The telematics unit sends a temperature summary every 6 hours on the road and one at the end of unloading."""
    ENDI = W.END_ISO
    A = W.A
    mv = A["movement"]
    seq_seal = seq_pod = 0
    free = {"domestic": [], "export": []}          # (free from minute, vehicle number)
    nveh = {"domestic": 100, "export": 150}
    deliveries = {d["truck_id"]: d for d in T["erp_deliveries"]}
    lines_of = {}
    for l in T["erp_delivery_lines"]:
        lines_of.setdefault(l["delivery_id"], []).append(l)
    pods = []
    for t in sorted(W.trucks, key=lambda t: (t["depart"], t["id"])):
        d = deliveries.get(t["id"])
        if d is None:
            continue
        r = W.R("tms:" + t["id"])
        kind = "export" if t["channel"] == "export" else "domestic"
        # the tractor and trailer: the first unit free again (back at the dairy after the return drive)
        back = (mv["export"]["road_days"] * 1440) if kind == "export" else round(mv[t["channel"]]["drive_hours"] * 60)
        free[kind].sort()
        if free[kind] and free[kind][0][0] <= t["loadStart"]:
            _, vn = free[kind].pop(0)
        else:
            nveh[kind] += 1
            vn = nveh[kind]
        npal = t["pallets"]
        unload = 15 + npal
        t_arr = t["arrive"]
        t_unl = t_arr + unload
        free[kind].append((t_unl + back + 60, vn))
        seq_seal += 1
        plan_dep = t["depart"] + r.choice([-10, -8, -5, -3, 3, 5, 7])
        plan_arr = plan_dep + (t["arrive"] - t["depart"]) + r.choice([-12, -6, -4, 4, 6, 10])
        if plan_arr == t["arrive"]:
            plan_arr += 2                                         # a plan is never exactly the actual minute
        sid = t["id"]
        car = CARRIERS[kind]
        plan_rec = m2iso(Tm(t["day"] - 1, 16, 0))               # the trip is planned at 16:00 the day before
        dep = m2iso(t["depart"])
        T["tms_shipments"].append(dict(
            shipment_id=sid, shipment_no="%010d" % (1000000000 + int(d["delivery_id"])), delivery_id=d["delivery_id"], carrier_id=car[0],
            carrier_name=car[1], vehicle_id="V-%03d" % vn, trailer_id="TRL-%03d" % (vn + 100), seal_no="SEAL-%07d" % (5000000 + seq_seal),
            from_location=DAIRY_PLANT[0], setpoint_c=SETPOINT, band_low_c=BAND[0], band_high_c=BAND[1], t_planned_depart=m2iso(plan_dep),
            t_planned_arrive=m2iso(plan_arr), t_load_start=m2iso(t["loadStart"]), t_depart=dep, t_recorded_plan=plan_rec, t_recorded_depart=dep))
        # temperature log: load start to unload end; door open while loading at the dock and while unloading at the customer
        readings = []
        m0 = t["loadStart"] - t["loadStart"] % TEMP_EVERY + TEMP_EVERY
        tr_ = 3.0 + r.uniform(-0.3, 0.3)
        for m in range(m0, t_unl + 1, TEMP_EVERY):
            door = t["loadStart"] <= m < t["depart"] or t_arr <= m <= t_unl
            if door:
                v = round(min(DOOR_MAX - 1.0, SETPOINT + r.uniform(0.8, 2.6)), 1)
            else:
                tr_ = min(BAND[1] - 0.3, max(BAND[0] + 0.3, tr_ + r.uniform(-0.25, 0.25)))
                v = round(tr_, 1)
            readings.append((m, v, 1 if door else 0))
        for m, v, door in readings:
            if m2iso(m) <= ENDI:
                T["tms_temp_log"].append(dict(shipment_id=sid, t_reading=m2iso(m), trailer_id="TRL-%03d" % (vn + 100), temp_c=v,
                                              door_open=door, t_recorded=m2iso(m)))
        # summaries: every 6 hours after departure while on the road, and one at the end of unloading
        cuts = []
        k = 1
        while t["depart"] + k * REPORT_EVERY_H * 60 < t_arr:
            cuts.append((t["depart"] + k * REPORT_EVERY_H * 60, "on_road"))
            k += 1
        cuts.append((t_unl, "at_delivery"))
        prev = t["loadStart"]
        for n, (c, kd) in enumerate(cuts, 1):
            seg = [x for x in readings if prev < x[0] <= c] if n > 1 else [x for x in readings if x[0] <= c]
            prev = c
            if not seg or m2iso(c) > ENDI:
                continue
            closed = [x[1] for x in seg if not x[2]]
            opened = [x[1] for x in seg if x[2]]
            ok_ = all(BAND[0] <= v <= BAND[1] for v in closed) and all(v <= DOOR_MAX for v in opened)
            T["tms_temp_reports"].append(dict(
                report_id="%s/T%d" % (sid, n), shipment_id=sid, kind=kd, t_from=m2iso(seg[0][0]), t_to=m2iso(c), readings=len(seg),
                temp_min_c=min(x[1] for x in seg), temp_max_c=max(x[1] for x in seg), temp_mean_c=round(sum(x[1] for x in seg) / len(seg), 1),
                door_openings=sum(1 for a, b in zip([0] + [x[2] for x in seg], [x[2] for x in seg]) if b and not a),
                door_max_c=max(opened) if opened else None, closed_min_c=min(closed) if closed else None,
                closed_max_c=max(closed) if closed else None, result="in_range" if ok_ else "out_of_range", t_recorded=m2iso(c)))
        # the stop and its proof of delivery
        door_t = [x[1] for x in readings if x[0] < t_arr and not x[2]][-1]       # the load's air temperature when the door opens
        arr_iso = m2iso(t_arr)
        T["tms_stops"].append(dict(
            stop_id="%s/1" % sid, shipment_id=sid, stop_no=1, customer_gln=t["location"], delivery_id=d["delivery_id"],
            t_planned_arrive=m2iso(plan_arr), t_arrive=arr_iso if arr_iso <= ENDI else None,
            t_unload_end=m2iso(t_unl) if m2iso(t_unl) <= ENDI else None, temp_at_door_c=door_t if m2iso(t_unl) <= ENDI else None,
            t_recorded_plan=plan_rec, t_recorded_arrive=arr_iso if arr_iso <= ENDI else None,
            t_recorded_end=m2iso(t_unl) if m2iso(t_unl) <= ENDI else None))
        cases = sum(l["cases"] for l in lines_of[d["delivery_id"]])
        t_sig = t_unl + r.randint(3, 10)
        if m2iso(t_sig) <= ENDI:
            exc, rec_, note = "none", cases, None
            if t["depart"] < iso2m(WEEK0) and r.random() < 0.02:
                exc, rec_, note = "damaged", cases - 1, "1 case damaged in transit, refused at goods-in"
            pods.append((t_sig, dict(stop_id="%s/1" % sid, shipment_id=sid, delivery_id=d["delivery_id"], t_signed=m2iso(t_sig),
                                     signed_by_role="customer goods-in", cases_delivered=cases, cases_received=rec_, exceptions=exc,
                                     note=note, temp_at_door_c=round(door_t + r.choice([-0.2, 0.0, 0.1, 0.2]), 1), t_recorded=m2iso(t_sig))))
    pods.sort(key=lambda x: (x[0], x[1]["shipment_id"]))
    for n, (_, p) in enumerate(pods, 1):
        T["tms_pod"].append(dict(pod_id="POD-26-%05d" % n, cmr_no="CMR-26-%06d" % (300000 + n), **p))


def plan_pasteurisation(W, T, order_of):
    """One pasteuriser record per make-lot (spec 5.1). The process control historian holds the run; MES keeps it per make
    order. The milk is heated on its way into the vat, so the run is the vat fill: it starts at the make order's start
    (after the milk intake) or, when all three pasteurisers are busy, as soon as one is free (at most PAST_MAX_WAIT
    minutes later), and lasts litres / flow. A pasteuriser takes one vat at a time, with a flush between two vats.
    Pasteurisers are given in time order, the make-lots of alarm A's timeline first, so that every make-lot keeps its
    pasteuriser and times in both worlds."""
    ENDI = W.END_ISO
    lpk = W.A["upstream"]["litres_milk_per_kg_cheese"]
    busy = {n: [] for n in range(1, PAST_UNITS + 1)}

    def earliest(iv, t, p):
        for x, y in sorted(iv):
            if t < y + PAST_CHANGE_MIN and x < t + p + PAST_CHANGE_MIN:
                t = y + PAST_CHANGE_MIN
        return t
    for m in sorted(W.make_orders, key=lambda m: (m["id"] in W.make_extra, m["start"], m["id"])):
        litres = m["kg"] * lpk
        p = -(-litres * 60 // PAST_FLOW_L_H)
        # the vat fill starts at the make order's start, or as soon as a pasteuriser is free
        a, n = min((earliest(busy[k], m["start"], p), k) for k in busy)
        assert a - m["start"] <= PAST_MAX_WAIT, (m["id"], a - m["start"])
        b = a + p
        busy[n].append((a, b))
        ts, te = m2iso(a), m2iso(b)
        if ts > ENDI:
            continue
        done = te <= ENDI
        r = W.R("past:" + m["id"])
        tmin = round(72.5 + 0.1 * r.randint(0, 6), 1)
        tmax = round(min(74.0, tmin + 0.1 * r.randint(3, 9)), 1)
        hold = round(15.5 + 0.5 * r.randint(0, 3), 1)
        pid = "PAST-%d" % n
        T["mes_pasteurisation"].append(dict(
            record_id="%s/%s" % (pid, ts), order_no="%04d" % order_of[(0, m["id"])], make_lot_id=m["id"], pasteuriser_id=pid,
            vat_id="VAT-%d" % m["vat"], litres=litres, t_start=ts, t_end=te if done else None,
            temp_min_c=tmin if done else None, temp_max_c=tmax if done else None, temp_limit_c=PAST_TEMP_LIMIT,
            hold_s=hold if done else None, hold_limit_s=PAST_HOLD_LIMIT, flow_diversions=0 if done else None,
            result="passed" if done else None, checked_by_role="process operator" if done else None,
            t_recorded_start=ts, t_recorded_end=te if done else None))
    W.n_pasteurisers = len([k for k in busy if busy[k]])


def plan_lims(W, T, clean_rows):
    """The sampling programme of spec section 9, with the alarm world's results. Every id is a plain counter that rises
    with time. Result times: swabs 08:00 on the second day after sampling, product tests 48 hours after sampling."""
    ENDI = W.END_ISO
    al = ALARMS[W.alarm]
    S = []

    def shiftA(day, line):
        return W.lot.get(lot_code(day, line, "A"))

    def when(key, l, lo=180, hi_gap=70):
        """Sampling time: at least `lo` minutes into the shift A run of the lot, rounded to 5 minutes, not in the last hour."""
        if key in PIN_TIME:
            return iso2m(PIN_TIME[key])
        r = W.R("t:" + key)
        return l["start"] + lo + 5 * r.randint(0, (l["end"] - l["start"] - lo - hi_gap) // 5)

    def add(key, programme, stype, eq, site, zone, context, lot_id, linked, t_taken, organism, ordn=0, **kw):
        S.append(dict(key=key, programme=programme, sample_type=stype, equipment_id=eq, site=site, zone=zone, context=context,
                      lot_id=lot_id, linked_cleaning_id=linked, t_taken=t_taken, organism=organism, ord=ordn,
                      lm="not_detected", spp="not_detected" if stype != "product" else None, stage="screen", **kw))

    def zone1_set(setkey, eq, day, programme, linked):
        l = shiftA(day, EQ_LINE[eq])
        if l is None:
            return
        t0 = when(setkey, l)
        for i, site in enumerate(ZONE1_SITES[eq[:2]]):
            add("%s:%s" % (setkey, site), programme, "environmental swab", eq, site, 1, "during_production", l["id"], linked,
                m2iso(t0 + SITE_GAP_MIN * i), LISTERIA_BOTH)

    # zone 1: verification swabs on the first production day after each deep clean, routine swabs three days later
    for cid, (eq, c) in clean_rows.items():
        vday = day_of_iso(c["t_end"])
        zone1_set("chk:" + cid, eq, vday, "check_after_clean", cid)
        zone1_set("rtn:%s:%s" % (eq, cdate(vday + 3).isoformat()), eq, vday + 3, "routine", None)
    # zone 2 (next to the line) and zone 3 (drains)
    z2_idx = {ln: 0 for ln in range(1, 6)}
    n_spp = 0
    findings = []
    for day in range(W.first_hist, 6):
        d = cdate(day)
        for ln in range(1, 6):
            if d.weekday() in Z2_WEEKDAYS[ln]:
                l = shiftA(day, ln)
                if l is None:
                    continue
                key = "z2:LN-%d:%s" % (ln, d.isoformat())
                site = Z2_SITES[z2_idx[ln] % len(Z2_SITES)]
                z2_idx[ln] += 1
                add(key, "routine", "environmental swab", "LN-%d" % ln, site, 2, "during_production", l["id"], None,
                    m2iso(when(key, l)), LISTERIA_BOTH)
        if d.weekday() in Z3_WEEKDAYS:
            for hall, ln in HALL_LINE.items():
                l = shiftA(day, ln)
                if l is None:
                    continue
                for dr in (1, 2):
                    key = "z3:%s:drain %d:%s" % (hall, dr, d.isoformat())
                    t0 = when(key, l) + 5 * (dr - 1)
                    add(key, "routine", "environmental swab", hall, "drain %d" % dr, 3, "during_production", l["id"], None,
                        m2iso(t0), LISTERIA_BOTH)
                    if key in FINDINGS:
                        # a routine finding: this swab reads Listeria spp. (not L. monocytogenes). The report comes 08:00 on
                        # the second day; the drain is re-cleaned that evening after the last shift; the same drain is
                        # re-swabbed on the next production day without a routine swab of it (urgent, negative)
                        n_spp += 1
                        S[-1].update(spp="detected", stage="presumptive")
                        rday = day + 2
                        rc_s = m2iso(Tm(rday, *RECLEAN_START))
                        rc_e = add_min(rc_s, RECLEAN_MIN)
                        d0 = cdate(rday)
                        cid = "CIP-%02d%03d-%s-1" % (d0.year % 100, d0.timetuple().tm_yday, hall.replace("-", ""))
                        fday = rday + 1
                        while cdate(fday).weekday() in Z3_WEEKDAYS:
                            fday += 1
                        l2 = shiftA(fday, ln)
                        fk = "fup:" + key
                        add(fk, "follow_up", "environmental swab", hall, "drain %d" % dr, 3, "during_production", l2["id"], None,
                            m2iso(when(fk, l2)), LISTERIA_BOTH, priority="urgent")
                        findings.append(dict(key=key, follow_key=fk, hall=hall, site="drain %d" % dr, clean=dict(
                            clean_id=cid, equipment_id=hall, clean_type="re_clean", t_start=rc_s, t_end=rc_e,
                            signed_by_role="sanitation", pre_start_check=None, t_pre_start_check=None, t_recorded_start=rc_e,
                            t_recorded_end=rc_e, t_recorded_check=None, site="drain %d" % dr, reason=None, planned_minutes=None)))
    W.n_spp_history = n_spp
    # (c) routine product test: the shift A lot of each line, sampled at packing, one a day
    for l in W.lots:
        if l["shift"] != "A" or l["day"] < W.first_hist:
            continue
        key = "prd:" + l["id"]
        if key in PIN_TIME:
            tt = PIN_TIME[key]
        else:
            r = W.R(key)
            tt = m2iso(l["start"] + 90 + 5 * r.randint(0, (l["end"] - l["start"] - 120) // 5))
        add(key, "routine", "product", None, None, None, None, l["id"], None, tt, LISTERIA_LM)
    # the new swabs taken at the alarm, of the stopped hall (spec 9.6 for alarm A, 7.6 for alarm C)
    tn = al["t_new_swabs"]
    for i, (eq, site, zone) in enumerate(al["new_swabs"]):
        add("alm:%s:%s" % (eq, site), "follow_up", "environmental swab", eq, site, zone, "at_alarm", None, None, tn, LISTERIA_BOTH,
            ordn=i + 1, priority="urgent", t_issued=al["t_new_reports"], rx_fixed=True)
        if (eq, site) in al["new_detected"]:
            S[-1].update(lm="detected", spp="detected", stage="presumptive")
    S = [s for s in S if add_min(s["t_taken"], 10) <= ENDI]
    S.sort(key=lambda s: (s["t_taken"], s["ord"], s["key"]))
    for i, s in enumerate(S, 1):
        s["t_recorded"] = add_min(s["t_taken"], 10)
        s["sample_id"] = "S-26-%04d" % i
        s.setdefault("priority", "routine")
        s["t_sent"] = (tn[:11] + "15:40") if s["context"] == "at_alarm" else s["t_taken"][:10] + "T16:00"
    # reports: issue time by programme; receipt = the courier van's arrival at the lab (records part 2, audit a4): the van leaves
    # with the submissions at t_sent and drives map_info_assumptions.json courier.drive_minutes. The lab registers the samples
    # and starts the enrichment LAB_REGISTER_MIN later. Issue times did not move (48 hours from sampling for a product test,
    # 08:00 on the second day for a swab), so a screen has at least 24 to 26 hours of enrichment plus its run before its report.
    drive = load_map_assume()["courier"]["drive_minutes"]
    for s in S:
        r = W.R("rep:" + s["key"])
        dt = date.fromisoformat(s["t_taken"][:10])
        if "t_issued" not in s:
            s["t_issued"] = add_min(s["t_taken"], 48 * 60) if s["sample_type"] == "product" else (dt + timedelta(days=2)).isoformat() + "T08:00"
        if not s.get("rx_fixed"):
            r.randint(0, 25)            # the draw of the old next-morning receipt minute, kept so that receipt temperatures stay
        s["t_received"] = add_min(s["t_sent"], drive)
        s["t_analysis"] = add_min(s["t_received"], LAB_REGISTER_MIN)
        s["temp"] = round(r.uniform(3.6, 4.5), 1)
        if s["key"] in PIN_RECEIVED:
            s["t_received"], s["temp"] = PIN_RECEIVED[s["key"]]
            s["t_analysis"] = add_min(s["t_received"], LAB_REGISTER_MIN)
    lab_no = {s["sample_id"]: "CL-26-%06d" % (LAB_NO_BASE + n)
              for n, s in enumerate(sorted(S, key=lambda s: (s["t_received"], s["sample_id"])), 1)}
    W.expected_issue = {s["sample_id"]: s["t_issued"] for s in S}
    pos = al["positive"]
    for s in S:
        if s["key"] == pos:
            # a swab reports both organisms; a product report has listeria_spp NULL
            s["lm"], s["stage"], s["t_issued"] = "detected", "presumptive", al["t_v1"]
            s["spp"] = None if s["sample_type"] == "product" else "detected"
    W.alarm_sample = next(s["sample_id"] for s in S if s["key"] == pos)
    sub = [s for s in S if s["t_sent"] <= ENDI]
    sub.sort(key=lambda s: (s["t_sent"], s["sample_id"]))
    for i, s in enumerate(sub, 1):
        s["sub_id"] = "SUB-26-%04d" % i
    rep = [s for s in S if s["t_issued"] <= ENDI]
    rep.sort(key=lambda s: (s["t_issued"], s["sample_id"]))
    for i, s in enumerate(rep, 1):
        s["report"] = "26-%05d" % i
    W.alarm_report = next(s["report"] for s in rep if s["key"] == pos)
    W.keyed = {s["key"]: s for s in S}
    # the re-clean of each routine finding names the report that asked for it (known: issued that morning)
    for f in findings:
        s = W.keyed[f["key"]]
        assert s["t_issued"] < f["clean"]["t_start"] and f["clean"]["t_end"] < W.keyed[f["follow_key"]]["t_taken"], f["key"]
        f["clean"]["reason"] = "Listeria spp. detected on %s, report %s" % (f["site"], s["report"])
        T["cip_manual_cleans"].append(f["clean"])
    assert len(findings) == len(FINDINGS), "a routine finding has no drain swab"
    W.findings = findings
    for s in S:
        T["lims_samples"].append(dict(
            sample_id=s["sample_id"], programme=s["programme"], sample_type=s["sample_type"], equipment_id=s["equipment_id"],
            site=s["site"], zone=s["zone"], context=s["context"], lot_id=s["lot_id"],
            linked_cleaning_id=s["linked_cleaning_id"], organism_target=s["organism"],
            sampler_role="QA technician", t_taken=s["t_taken"], t_recorded=s["t_recorded"]))
    for s in sub:
        T["lims_submissions"].append(dict(
            submission_id=s["sub_id"], sample_id=s["sample_id"], lab_id="CL-1", agreement_no="AGR-2026-01",
            contact_role="quality manager", sent_how="courier, chilled", t_sent=s["t_sent"],
            analysis=s["organism"] + " detection", method="ISO 11290-1; rapid screen", priority=s["priority"],
            instructions="none", t_recorded=s["t_sent"]))
    finding_keys = {f["key"] for f in findings}

    def wording(s, version, stage, lm, spp, species):
        """How an accredited lab words the report line (audit a5): the method reference, the test portion and the result
        per test portion. The values result, listeria_spp and stage stay as they were."""
        prod = s["sample_type"] == "product"
        unit = "in 25 g" if prod else "per sponge"

        def w(v):
            if v != "detected":
                return "not detected %s" % unit
            return ("detected %s (confirmed)" % unit) if stage == "confirmed" else ("presumptive positive %s (screen), confirmation to follow" % unit)
        if prod:
            txt = "Listeria monocytogenes: " + w(lm)
        elif species and species != LISTERIA_LM:
            txt = "Listeria spp.: detected %s, identified as %s (confirmed); L. monocytogenes: %s" % (unit, species, w(lm))
        else:
            txt = "Listeria spp.: %s; L. monocytogenes: %s" % (w(spp), w(lm))
        ref = METHOD_SCREEN if version == 1 else (METHOD_IDENTIFY if species and species != LISTERIA_LM else METHOD_CONFIRM)
        return dict(lab_sample_no=lab_no[s["sample_id"]], method_ref=ref, test_portion="25 g" if prod else "one sponge",
                    result_text=txt, species=species, t_analysis_start=s["t_analysis"])
    for s in rep:
        T["lims_results"].append(dict(result_id=s["report"] + "/v1", report_id=s["report"], version=1,
                                      sample_id=s["sample_id"], stage=s["stage"], result=s["lm"], listeria_spp=s["spp"],
                                      method="rapid screen", t_received=s["t_received"], receipt_temp_c=s["temp"],
                                      t_issued=s["t_issued"], t_recorded=s["t_issued"], supersedes=None,
                                      **wording(s, 1, s["stage"], s["lm"], s["spp"], None)))
        if s["key"] == pos and al["t_v2"] <= ENDI:
            T["lims_results"].append(dict(result_id=s["report"] + "/v2", report_id=s["report"], version=2,
                                          sample_id=s["sample_id"], stage="confirmed", result="detected", listeria_spp=s["spp"],
                                          method="ISO 11290-1 culture", t_received=s["t_received"],
                                          receipt_temp_c=s["temp"], t_issued=al["t_v2"], t_recorded=al["t_v2"],
                                          supersedes=s["report"] + "/v1", **wording(s, 2, "confirmed", "detected", s["spp"], LISTERIA_LM)))
        if s["key"] in finding_keys:
            # records part 2 (review 1.3): the lab confirms the genus and names the species of a drain finding two days later
            t2 = add_min(s["t_issued"], 2 * 1440)
            T["lims_results"].append(dict(result_id=s["report"] + "/v2", report_id=s["report"], version=2,
                                          sample_id=s["sample_id"], stage="confirmed", result="not_detected", listeria_spp="detected",
                                          method="ISO 11290-1 culture", t_received=s["t_received"], receipt_temp_c=s["temp"],
                                          t_issued=t2, t_recorded=t2, supersedes=s["report"] + "/v1",
                                          **wording(s, 2, "confirmed", "not_detected", "detected", DRAIN_SPECIES)))
    W.samples_plan = S


def plan_cmms(W, T):
    """Ordinary maintenance jobs. Every job starts after the last shift (from 22:45), so none overlaps a run; none on a slicer."""
    ENDI = W.END_ISO
    items = []
    day = W.first_hist
    nvat = W.A["upstream"]["vats"]
    while day <= 5:
        for k in range(2):
            # records part 2: one random stream per job (so a change upstream does not move every later job) and all 8 vats
            r = W.R("cmms:%d:%d" % (day, k))
            eq = r.choice(["LN-1", "LN-2", "LN-3", "LN-4", "LN-5", "VAT-%d" % r.randint(1, nvat)])
            dur = r.choice([60, 90, 120, 150, 180])
            to = m2iso(Tm(day + k, 22, 45) + 5 * r.randint(0, 5))
            if eq.startswith("VAT-"):
                # a vat is not touched while it makes cheese or is being washed: if it is busy that evening, the job is on a line instead
                v = int(eq[4:])
                if any(m["vat"] == v and m["start"] < iso2m(to) + dur and iso2m(to) < m["end"] + 75 for m in W.make_orders):
                    eq = "LN-%d" % r.randint(1, 5)
            tc = add_min(to, dur)
            kind = r.choice(["repair", "inspection"])
            note = {"repair": "belt or drive repair, %s", "inspection": "scheduled inspection, %s"}[kind] % eq
            items.append(dict(key="wo:%s:%s" % (to, eq), eq=eq, wo_type=kind, note=note, to=to, tc=tc))
        day += 3
    # records part 2: the nine jobs of the simulator week are kept exactly as data version 13 had them (0061 to 0069, the LN-2
    # belt change among them). The new make plan of the history moved the jobs before the week; these stay, so that no job is
    # added near slicer 3 or its line in the week the story looks at (no repair touched slicer 3: decision of 15 Nov 2026)
    items = [i for i in items if i["to"] < WEEK0]
    for k, (eq, kind, note, to, tc) in enumerate(WEEK_WO):
        items.append(dict(key="wo:week:%d" % k, eq=eq, wo_type=kind, note=note, to=to, tc=tc))
    items.sort(key=lambda i: (i["to"], i["key"]))
    assert len(items) == 69 and sum(1 for i in items if i["to"] < WEEK0) == 60, len(items)
    for n, i in enumerate(items, 1):
        if i["to"] > ENDI:
            continue
        tc = i["tc"] if i["tc"] <= ENDI else None
        # SAP PM style (review 1.6): a notification (M2 malfunction for a repair, M1 request for an inspection) becomes an order
        # (PM01 corrective, PM03 inspection); the existing four-digit number stays the key
        rep = i["wo_type"] == "repair"
        T["cmms_work_orders"].append(dict(wo_no="%04d" % n, equipment_id=i["eq"], wo_type=i["wo_type"], note=i["note"],
                                          t_opened=i["to"], t_closed=tc, clearance_role="maintenance" if tc else None,
                                          t_recorded_start=i["to"], t_recorded_end=tc, notification_no="%08d" % (10000000 + n),
                                          notification_type="M2" if rep else "M1", order_type="PM01" if rep else "PM03",
                                          pm_order_no="%07d" % (4000000 + n)))
    # equipment master (review 1.6): SAP PM equipment number and functional location (plant, hall, line, machine)
    lines = W.A["plant"]["lines"]
    eqm = []
    for L in lines:
        h = "H" + L["hall"]
        eqm.append(("LN-%d" % L["line"], "DK01-%s-LN%02d" % (h, L["line"]), "packing line %d" % L["line"], "line", L["hall"], "LN-%d" % L["line"], 2))
        if L["slicer"]:
            eqm.append(("SL-%d" % L["slicer"], "DK01-%s-LN%02d-SL%02d" % (h, L["line"], L["slicer"]), "slicer %d" % L["slicer"], "slicer",
                        L["hall"], "LN-%d" % L["line"], 1))
        else:
            eqm.append(("GR-%d" % L["line"], "DK01-%s-LN%02d-GR%02d" % (h, L["line"], L["line"]), "grater of line %d" % L["line"], "grater",
                        L["hall"], "LN-%d" % L["line"], 1))
    for h in sorted(W.A["plant"]["halls"]):
        eqm.append(("HALL-%s" % h, "DK01-H%s" % h, "packing hall %s (floors and drains)" % h, "hall", h, None, 3))
    for v in range(1, nvat + 1):
        eqm.append(("VAT-%d" % v, "DK01-CM-VAT%02d" % v, "cheese vat %d" % v, "vat", None, None, None))
    for p in range(1, PAST_UNITS + 1):
        eqm.append(("PAST-%d" % p, "DK01-MR-PAST%02d" % p, "HTST pasteuriser %d" % p, "pasteuriser", None, None, None))
    for n, (eid, fl, desc, kind, hall, line, zone) in enumerate(eqm, 1):
        T["cmms_equipment"].append(dict(equipment_id=eid, equipment_no="%08d" % (10010000 + n), functional_location=fl, description=desc,
                                        kind=kind, hall=hall, line_id=line, hygiene_zone=zone, t_recorded=m2iso(Tm(W.first_hist))))


# ---------------------------------------------------------------------------------------------------------------
# database writing
def office(iso, hours):
    """True when the time is inside office hours (Monday to Friday)."""
    d = date.fromisoformat(iso[:10])
    m = int(iso[11:13]) * 60 + int(iso[14:16])
    return d.weekday() < 5 and hours[0] <= m < hours[1]


def next_office_open(iso, hours):
    """The next opening of an office after a time outside its hours (the same morning, or the next working day)."""
    d = date.fromisoformat(iso[:10])
    m = int(iso[11:13]) * 60 + int(iso[14:16])
    if not (d.weekday() < 5 and m < hours[0]):
        d += timedelta(days=1)
        while d.weekday() >= 5:
            d += timedelta(days=1)
    return d.isoformat() + "T%02d:%02d" % divmod(hours[0], 60)


def next_working_day(iso):
    d = date.fromisoformat(iso[:10]) + timedelta(days=1)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def rref(table, rid):
    """A reference to a layer 1 record: table and primary key."""
    return "%s:%s" % (table, rid)


def plan_qms(W, T):
    """The quality system of one alarm world (spec 5.9) and the ERP batch status (spec 5.4).
    Nothing here works out a scope. The lots of each decision, the signature times, the held and released lots and
    the notice steps are COPIED from the simulator's scenario (sim-events.js); the basis of each lot is a reference to
    a record that already exists; replies are seeded. Every row is recorded at its own time, never before."""
    ENDI = W.END_ISO
    al = ALARMS[W.alarm]
    sc = W.sim["scenarios"][al["scenario"]]
    hall, slicer = al["hall"], al["slicer"]
    slicer_name = "slicer %s" % slicer[3:]
    t_alarm = m2iso(sc["alarmT"])
    rep_v1 = rref("lims_results", "%s/v1" % W.alarm_report)
    runs = {r["lot_id"]: r for r in T["mes_pack_runs"]}
    kind_of_code = {v: k for k, v in W.prod_code.items()}
    dels = {d["delivery_id"]: d for d in T["erp_deliveries"]}
    cust = {c["customer_gln"]: c for c in T["erp_customers"]}
    contact = {(c["customer_gln"], c["role"]): c for c in T["erp_customer_contacts"]}
    samples = {s["sample_id"]: s for s in T["lims_samples"]}
    reports_of = {}
    for r in T["lims_results"]:
        reports_of.setdefault(r["sample_id"], []).append(r)
    pallets = {}
    for p in T["wms_pallets"]:
        pallets.setdefault((p["truck_id"], p["lot_id"]), []).append(p["pallet_id"])
    at_alarm = sorted((s for s in T["lims_samples"] if s["context"] == "at_alarm"), key=lambda s: s["sample_id"])
    offcut_lines = next(l["offcuts_from_lines"] for l in W.A["plant"]["lines"] if l.get("offcuts_from_lines"))

    def latest(sid, t):
        rr = [r for r in reports_of.get(sid, []) if r["t_recorded"] <= t]
        return max(rr, key=lambda r: r["version"]) if rr else None

    def deep_clean_before(eq, t):
        c = [r for r in T["cip_manual_cleans"] if r["equipment_id"] == eq and r["clean_type"] == "deep" and r["t_start"] <= t]
        return max(c, key=lambda r: r["t_start"])

    # ---- decisions: the stock hold at the alarm, each signed scope version, each release (all copied, none computed)
    vers = sc["notice"]["versions"]
    assert len(vers) == len(sc["scopes"]) and all(v["signT"] == s["signT"] for v, s in zip(vers, sc["scopes"]))
    holds = sorted((r for r in T["erp_stock_status"] if r["status"] == "hold"), key=lambda r: r["status_id"])
    rels = sorted((r for r in T["erp_stock_status"] if r["status"] == "release"), key=lambda r: r["status_id"])
    plan = [dict(type="hold", t=t_alarm, lots=[r["lot_id"] for r in holds], order=0, version=1)]
    for i, v in enumerate(vers):
        # the data cannot tell, per lot, whether product reached consumers (the records stop at the customer's door), and
        # every customer channel passes product on towards consumers: one action for every lot, recall (spec 5.9)
        plan.append(dict(type="recall", t=m2iso(v["signT"]), lots=list(v["lots"]), order=1, version=i + 1))
    for t in sorted({r["t_effective"] for r in rels}):
        plan.append(dict(type="release", t=t, lots=[r["lot_id"] for r in rels if r["t_effective"] == t], order=2, version=1))
    plan.sort(key=lambda d: (d["t"], d["order"], d["version"]))
    for i, d in enumerate(plan, 1):
        d["id"] = "QD-26-%04d" % i
    P = sc["trigger"].get("lot")

    def basis(d, lot):
        t, r = d["t"], runs[lot]
        if d["type"] == "hold":
            return rep_v1, [], "in our cold store in hall %s at the alarm; report %s v1" % (hall, W.alarm_report)
        if d["type"] == "release":
            own = [latest(s["sample_id"], t) for s in at_alarm if s["equipment_id"] == r["slicer_id"]]
            refs = [rref("lims_results", x["result_id"]) for x in own if x]
            return refs[0], refs[1:], "swabs of %s taken at the alarm: not detected" % r["slicer_id"]
        more = []
        if d["version"] > 1:       # a later version also names the positive swab of the slicer taken at the alarm
            for s in at_alarm:
                x = latest(s["sample_id"], t)
                if s["equipment_id"] == slicer and x and x["result"] == "detected":
                    more.append(rref("lims_results", x["result_id"]))
        if lot == P and d["version"] == 1:
            return rep_v1, more, "a finished pack of this lot tested by the contract lab: report %s v1" % W.alarm_report
        if r["slicer_id"] == slicer:
            c = deep_clean_before(slicer, r["t_start"])
            if lot == P:
                x = latest(W.alarm_sample, t)
                more.append(rref("lims_results", x["result_id"]))
            return rref("cip_manual_cleans", c["clean_id"]), more, "ran on %s after its deep clean %s" % (slicer, c["clean_id"])
        if r["slicer_id"] is None:
            sh = [s for s in T["forms_offcut_sheets"] if s["grated_lot_id"] == lot and s["source_lot_id"] in d["lots"]]
            if sh:
                refs = [rref("forms_offcut_sheets", "%s|%s" % (s["grated_lot_id"], s["source_lot_id"])) for s in sh]
                return refs[0], refs[1:] + more, "offcut sheet names %s" % ", ".join(s["source_lot_id"] for s in sh)
            return (rref("mes_pack_runs", lot), more, "grated in hall %s from the offcuts of lines %s; no offcut sheet recorded for this lot"
                    % (r["hall"], " and ".join(str(x) for x in offcut_lines)))
        raise RuntimeError("no basis record for %s in %s" % (lot, d["id"]))

    notes = {"hold": "Stop sale: block the hall %s stock in our cold store until the swabs are back" % hall,
             "release": "Release of %d held lots: the swabs of their machines taken at the alarm are back, not detected"}
    prev = None
    for d in plan:
        typ = d["type"]
        sup = prev["id"] if typ == "recall" and prev else None
        rows = []
        for lot in d["lots"]:
            b, more, note = basis(d, lot)
            rows.append(dict(decision_id=d["id"], lot_id=lot, action=typ, basis_ref=b, basis_more=jd(more) if more else None,
                             basis_note=note, t_recorded=d["t"],
                             supersedes=("%s|%s" % (sup, lot)) if sup and lot in prev["lots"] else None))
        refs = {x for r in rows for x in [r["basis_ref"]] + (json.loads(r["basis_more"]) if r["basis_more"] else [])}
        if typ == "release":        # the release also rests on the swabs of the other machines taken at the alarm
            refs |= {rref("lims_results", x["result_id"]) for x in (latest(s["sample_id"], d["t"]) for s in at_alarm if s["equipment_id"] != slicer)
                     if x and x["result"] == "not_detected"}
        else:
            refs.add(rep_v1)
        refs = sorted(refs)
        if typ == "recall":
            note = "Recall, scope version %d: %d lots" % (d["version"], len(d["lots"])) + ("; replaces %s" % sup if sup else "")
        else:
            note = notes[typ] % len(d["lots"]) if typ == "release" else notes[typ]
        T["qms_decisions"].append(dict(decision_id=d["id"], case_id=CASE_ID, decision_type=typ, version=d["version"],
                                       signed_by_role=SIGN_ROLES if typ in ("withdraw", "recall") else "quality manager",
                                       t_signed=d["t"], evidence_refs=jd(refs), note=note, t_recorded=d["t"], supersedes=sup))
        T["qms_decision_lots"].extend(rows)
        if typ == "recall":
            prev = d
    W.qms_plan = plan

    # ---- ERP: holds and releases are stock postings (344 to blocked, 343 back), linked to the case and the decision
    for i, r in enumerate(sorted(T["erp_stock_status"], key=lambda r: r["status_id"]), 1):
        hold = r["status"] == "hold"
        dec = next(d for d in plan if d["type"] == r["status"] and d["t"] == r["t_effective"] and r["lot_id"] in d["lots"])
        r.update(movement_type="344" if hold else "343", material_doc="49%08d" % i,
                 stock_type_from="unrestricted" if hold else "blocked", stock_type_to="blocked" if hold else "unrestricted",
                 case_id=CASE_ID, decision_id=dec["id"])
    # ---- ERP batch master and batch status: unrestricted from the start of production; restricted at the signature of
    # the first withdraw or recall decision that names the lot
    first = {}
    for d in plan:
        if d["type"] in ("withdraw", "recall"):
            for lot in d["lots"]:
                first.setdefault(lot, d)
    bs = []
    for r in T["mes_pack_runs"]:
        T["erp_batches"].append(dict(batch=r["lot_id"], material_no=MATERIAL_NO[kind_of_code[r["product_code"]]],
                                     product_code=r["product_code"], plant_id=DAIRY_PLANT[0], line_id=r["line_id"],
                                     t_produced=r["t_start"], best_before=r["best_before"], t_recorded=r["t_start"]))
        bs.append((r["t_start"], 0, r["lot_id"], "unrestricted", "batch created at the start of production", None, None, "production"))
    for lot, d in first.items():
        bs.append((d["t"], 1, lot, "restricted", "%s decision %s, version %d" % (d["type"], d["id"], d["version"]), CASE_ID, d["id"],
                   "quality manager"))
    bs.sort()
    unres = {}
    for i, (t, _, lot, st, reason, case, dec, role) in enumerate(bs, 1):
        sid = "BS-26-%04d" % i
        if st == "unrestricted":
            unres[lot] = sid
        T["erp_batch_status"].append(dict(status_id=sid, batch=lot, status=st, reason=reason, case_id=case, decision_id=dec,
                                          set_by_role=role, t_effective=t, t_recorded=t,
                                          supersedes=None if st == "unrestricted" else unres[lot]))

    # ---- the case and its status over time
    trig = sc["trigger"]
    title = ("%s on %s in hall %s (report %s v1)" % (LISTERIA_LM, slicer_name, hall, W.alarm_report) if trig.get("type") == "swab"
             else "%s in a finished pack of %s (report %s v1)" % (LISTERIA_LM, P, W.alarm_report))
    T["qms_cases"].append(dict(case_id=CASE_ID, case_type="recall", title=title, hazard=LISTERIA_LM, trigger_ref=rep_v1, hall=hall,
                               opened_by_role="quality manager", t_opened=t_alarm, t_recorded=t_alarm))

    # ---- notices: the simulator's steps to the food authority, each named customer and the public (copied: recipients,
    # times, versions, lots). A customer notice lists that customer's delivery lines of the lots acted on, issued by then.
    ver_at = {m2iso(v["signT"]): i + 1 for i, v in enumerate(vers)}
    rec = {d["version"]: d for d in plan if d["type"] == "recall"}
    dlines = sorted(T["erp_delivery_lines"], key=lambda l: (dels[l["delivery_id"]]["t_goods_issue"], l["delivery_id"], l["line_no"]))
    by_ch = {c["channel"]: g for g, c in cust.items()}
    product_name = {p["kind"]: p["name"][0].lower() + p["name"][1:] for p in sc["notice"]["product"]}
    plan_n = []
    for k, st in enumerate(sc["notice"]["steps"]):
        t, to = m2iso(st["t"]), st["to"]
        if to not in ("Food authority", "Each named customer", "The public"):
            continue                    # "Our own plant" is the hold decision and the containment actions; "The contract lab" is LIMS
        vn = ver_at.get(t) if "version" in st["title"] or to != "Food authority" else None
        d = rec.get(vn)
        if to == "Food authority":
            plan_n.append(dict(t=t, k=k, j=0, rtype="authority", gln=None, name="food authority", role=None,
                               address="contact form of the food authority",
                               chan="contact form" if office(t, OFFICE_AUTH) else "contact form; duty phone", d=d, version=vn,
                               text=st["text"], lines=[dict(lot_id=x) for x in (d["lots"] if d else [])]))
        elif to == "Each named customer":
            for j, ch in enumerate(CHANNELS):
                g = by_ch[ch]
                cl = [l for l in dlines if l["lot_id"] in d["lots"] and dels[l["delivery_id"]]["customer_gln"] == g
                      and dels[l["delivery_id"]]["t_goods_issue"] <= t]
                if not cl:
                    continue
                kinds = sorted({kind_of_code[l["product_code"]] for l in cl}, key=lambda x: ["sliced", "grated"].index(x))
                text = ("Recall of %s, version %d: %d delivery lines of %d lots (lot codes, pallets, delivery dates and quantities "
                        "listed). Reason: %s. Stop selling and using these lots, keep them apart and tell your own customers. Reply "
                        "that you received this notice and give the quantity on hand for each line."
                        % (" and ".join(product_name[x] for x in kinds), vn, len(cl), len({l["lot_id"] for l in cl}), LISTERIA_LM))
                lines = []
                for l in cl:
                    pids = sorted(pallets.get((dels[l["delivery_id"]]["truck_id"], l["lot_id"]), []))
                    lines.append(dict(lot_id=l["lot_id"], delivery_id=l["delivery_id"], delivery_line_no=l["line_no"], packs=l["packs"],
                                      pallets=(pids[0] if len(pids) == 1 else "%s to %s" % (pids[0], pids[-1])) if pids else None,
                                      t_goods_issue=dels[l["delivery_id"]]["t_goods_issue"]))
                plan_n.append(dict(t=t, k=k, j=j, rtype="customer", gln=g, name=cust[g]["name"], role="quality",
                                   address=contact[(g, "quality")]["email"],
                                   chan="email" if office(t, OFFICE_CUST) else "email; phone to the out of hours contact",
                                   d=d, version=vn, text=text, lines=lines))
        else:
            shops = {by_ch["retailer"], by_ch["wholesaler"]}       # customers that sell to shops and outlets
            sold = {l["lot_id"] for l in dlines if dels[l["delivery_id"]]["customer_gln"] in shops and dels[l["delivery_id"]]["t_goods_issue"] <= t}
            pl = [x for x in d["lots"] if x in sold]
            kinds = sorted({kind_of_code[runs[x]["product_code"]] for x in pl}, key=lambda x: ["sliced", "grated"].index(x))
            plan_n.append(dict(t=t, k=k, j=0, rtype="public", gln=None, name="the public", role=None, address="press release and website",
                               chan="press release; website", d=d, version=vn,
                               text="Recall of %s because %s was found. Lot codes and best-before dates are listed. Do not eat it; "
                                    "take it back to the shop or throw it away." % (" and ".join(product_name[x] for x in kinds), LISTERIA_LM),
                               lines=[dict(lot_id=x) for x in pl]))
    plan_n.sort(key=lambda n: (n["t"], n["k"], n["j"]))
    last = {}
    for i, n in enumerate(plan_n, 1):
        n["id"] = "QN-26-%04d" % i
        key = (n["rtype"], n["gln"])
        T["qms_notices"].append(dict(notice_id=n["id"], case_id=CASE_ID, decision_id=n["d"]["id"] if n["d"] else None,
                                     recipient_type=n["rtype"], recipient_gln=n["gln"], recipient_name=n["name"], contact_role=n["role"],
                                     address=n["address"], channel=n["chan"], version=n["version"], previous_notice=last.get(key),
                                     t_sent=n["t"], document_ref="%s.pdf" % n["id"], text=n["text"], sent_by_role="quality manager",
                                     t_recorded=n["t"]))
        last[key] = n["id"]
        for ln, x in enumerate(n["lines"], 1):
            n["lines"][ln - 1]["line_no"] = ln
            T["qms_notice_lines"].append(dict(notice_id=n["id"], line_no=ln, lot_id=x["lot_id"], delivery_id=x.get("delivery_id"),
                                              delivery_line_no=x.get("delivery_line_no"), packs=x.get("packs"), pallets=x.get("pallets"),
                                              t_goods_issue=x.get("t_goods_issue"), t_recorded=n["t"]))
    W.qms_notices = plan_n
    cnot = [n for n in plan_n if n["rtype"] == "customer"]
    T["qms_case_status"].extend(dict(status_id="%s/%d" % (CASE_ID, i), case_id=CASE_ID, seq=i, status=s, by_role="quality manager",
                                     t_effective=t, t_recorded=t) for i, (s, t) in enumerate(
        [("open", t_alarm), ("contained", t_alarm), ("notified", min(n["t"] for n in cnot))], 1))

    # ---- replies (what the dairy receives): an acknowledgement for every customer notice, minutes to hours later (the next
    # morning when that falls outside office hours); for most, a stock report the next working day with the quantity
    # the customer says it has on hand per line (never more than delivered). Some are still missing at the end of the data.
    reps, reported = [], {}
    for n in cnot:
        ch = cust[n["gln"]]["channel"]
        pr = REPLY_PLAN[ch]
        r = W.R("qms:reply:%s:%s" % (n["gln"], n["version"]))
        ta = add_min(n["t"], r.randint(*pr["ack"]))
        if not office(ta, OFFICE_CUST):
            ta = add_min(next_office_open(ta, OFFICE_CUST), r.randint(10, 50))
        if ta <= ENDI:
            reps.append(dict(n=n, t=ta, type="acknowledged", text="Notice %s received." % n["id"], lines=[]))
        if n["version"] in pr["report_versions"]:
            tr = add_min(next_working_day(n["t"]).isoformat() + "T09:00", 5 * r.randint(0, 30))
            if tr > ENDI:
                continue
            lines = []
            for x in n["lines"]:
                key = (n["gln"], x["delivery_id"], x["delivery_line_no"])
                td = dels[x["delivery_id"]]["t_delivered"]
                if td is None or td > tr:
                    continue                # not yet received: nothing to report on this line
                if key in reported:         # the stock stays blocked at the customer: the same quantity as before
                    q = reported[key]
                else:
                    f = pr["base"] - pr["per_day"] * (iso2m(tr) - iso2m(td)) / 1440 + r.uniform(-0.05, 0.05)
                    q = max(0, min(x["packs"], int(x["packs"] * max(f, 0)) // W.ppc * W.ppc))
                    reported[key] = q
                lines.append(dict(x, packs_on_hand=q))
            reps.append(dict(n=n, t=tr, type="stock_report", text="Quantity on hand per line of notice %s." % n["id"], lines=lines))
    reps.sort(key=lambda x: (x["t"], x["n"]["id"], x["type"]))
    for i, x in enumerate(reps, 1):
        x["id"] = "QR-26-%04d" % i
        T["qms_replies"].append(dict(reply_id=x["id"], notice_id=x["n"]["id"], case_id=CASE_ID, from_gln=x["n"]["gln"], reply_type=x["type"],
                                     channel="email", t_received=x["t"], text=x["text"], t_recorded=x["t"]))
        for y in x["lines"]:
            T["qms_reply_lines"].append(dict(reply_id=x["id"], line_no=y["line_no"], lot_id=y["lot_id"], delivery_id=y["delivery_id"],
                                             delivery_line_no=y["delivery_line_no"], packs_on_hand=y["packs_on_hand"], t_recorded=x["t"]))
    W.qms_replies = reps

    # ---- delivered product: one recall line per delivery line of a lot acted on (issued by the signature), with its
    # status over time from what the dairy sent and received: notified, acknowledged, stock reported
    lines, by_key = [], {}
    for d in plan:
        if d["type"] not in ("withdraw", "recall"):
            continue
        for l in dlines:
            key = (l["delivery_id"], l["line_no"])
            if l["lot_id"] in d["lots"] and dels[l["delivery_id"]]["t_goods_issue"] <= d["t"] and key not in by_key:
                by_key[key] = dict(id="RL-26-%04d" % (len(lines) + 1), d=d, l=l, gln=dels[l["delivery_id"]]["customer_gln"])
                lines.append(by_key[key])
    ev = {}
    for n in cnot:
        for x in n["lines"]:
            ev.setdefault((x["delivery_id"], x["delivery_line_no"]), []).append((n["t"], 0, "notified", n["id"], None))
    for x in reps:
        for y in (x["n"]["lines"] if x["type"] == "acknowledged" else x["lines"]):
            ev.setdefault((y["delivery_id"], y["delivery_line_no"]), []).append(
                (x["t"], 1 if x["type"] == "acknowledged" else 2, "acknowledged" if x["type"] == "acknowledged" else "stock_reported",
                 x["id"], y.get("packs_on_hand") if x["type"] == "stock_report" else None))
    for L in lines:
        l = L["l"]
        T["qms_recall_lines"].append(dict(line_id=L["id"], case_id=CASE_ID, decision_id=L["d"]["id"], delivery_id=l["delivery_id"],
                                          delivery_line_no=l["line_no"], lot_id=l["lot_id"], customer_gln=L["gln"],
                                          packs_delivered=l["packs"], t_recorded=L["d"]["t"]))
        for s, (t, _, st, rid, q) in enumerate(sorted(ev.get((l["delivery_id"], l["line_no"]), [])), 1):
            T["qms_recall_line_status"].append(dict(status_id="%s/%d" % (L["id"], s), line_id=L["id"], seq=s, status=st, lot_id=l["lot_id"],
                                                    customer_gln=L["gln"], delivery_id=l["delivery_id"], delivery_line_no=l["line_no"],
                                                    ref_id=rid, packs_on_hand=q, t_effective=t, t_recorded=t))

    # ---- non-conformances: the routine drain findings (history, the same in both worlds), each raised at its report and
    # closed by the negative re-swab report; their correction (the re-clean) is verified by that re-swab
    acts = []
    fnd = sorted(W.findings, key=lambda f: W.keyed[f["key"]]["t_issued"])
    for i, f in enumerate(fnd, 1):
        s, fs = W.keyed[f["key"]], W.keyed[f["follow_key"]]
        nc = "NC-26-%04d" % i
        t_r, t_c = s["t_issued"], fs["t_issued"]
        T["qms_nonconformances"].append(dict(
            nc_id=nc, source_ref=rref("lims_results", "%s/v1" % s["report"]), equipment_id=f["hall"], site=f["site"],
            text="Listeria spp. detected on %s of hall %s, L. monocytogenes not detected (report %s v1)" % (f["site"], f["hall"][-1], s["report"]),
            raised_by_role="quality manager", t_raised=t_r, t_recorded=t_r))
        for q, (st, t, rf) in enumerate([("open", t_r, rref("lims_results", "%s/v1" % s["report"])),
                                         ("closed", t_c, rref("lims_results", "%s/v1" % fs["report"]))], 1):
            T["qms_nc_status"].append(dict(status_id="%s/%d" % (nc, q), nc_id=nc, seq=q, status=st, ref=rf, by_role="quality manager",
                                           t_effective=t, t_recorded=t))
        c = f["clean"]
        acts.append(dict(t=t_r, o=0, ptype="nonconformance", pid=nc, kind="correction",
                         text="Re-clean %s of hall %s, then swab it again" % (f["site"], f["hall"][-1]), owner="sanitation",
                         due=add_min(t_r, 24 * 60),
                         st=[("open", t_r, t_r, []), ("done", c["t_end"], c["t_recorded_end"], [rref("cip_manual_cleans", c["clean_id"])]),
                             ("verified", t_c, t_c, [rref("lims_results", "%s/v1" % fs["report"])])]))
    # ---- actions of the recall case: containment and correction at the alarm; the clean of the positive machine, the
    # corrective and the preventive action once the machine is known. Only records that exist are linked; the deep clean
    # of the positive slicer has no record in the data (spec assumption 22), so it stays open.
    cut = sorted(r["lot_id"] for r in T["mes_pack_runs"] if r["hall"] == hall and r["t_end"] == t_alarm)
    t_reg = max(s["t_recorded"] for s in at_alarm)
    t_known = min(r["t_recorded"] for r in T["lims_results"] if samples[r["sample_id"]]["equipment_id"] == slicer and r["result"] == "detected")
    t_act = min(d["t"] for d in plan if d["type"] in ("withdraw", "recall") and d["t"] >= t_known)
    due = lambda t, days: (date.fromisoformat(t[:10]) + timedelta(days=days)).isoformat() + "T16:00"
    acts += [
        dict(t=t_alarm, o=1, ptype="case", pid=CASE_ID, kind="containment", text="Stop packing in hall %s" % hall, owner="production manager",
             due=t_alarm, st=[("open", t_alarm, t_alarm, []), ("done", t_alarm, t_alarm, [rref("mes_pack_runs", x) for x in cut])]),
        dict(t=t_alarm, o=2, ptype="case", pid=CASE_ID, kind="containment", text="Block the hall %s stock in our cold store" % hall,
             owner="quality manager", due=t_alarm,
             st=[("open", t_alarm, t_alarm, []), ("done", t_alarm, t_alarm, [rref("erp_stock_status", r["status_id"]) for r in holds])]),
        dict(t=t_alarm, o=3, ptype="case", pid=CASE_ID, kind="correction", text="Swab the machines and shared points of hall %s again" % hall,
             owner="quality manager", due=al["t_new_swabs"],
             st=[("open", t_alarm, t_alarm, []), ("done", al["t_new_swabs"], t_reg, [rref("lims_samples", s["sample_id"]) for s in at_alarm])]),
        dict(t=t_act, o=4, ptype="case", pid=CASE_ID, kind="correction",
             text="Strip down and deep clean %s, then three verification swabs before it runs again" % slicer_name, owner="sanitation",
             due=None, st=[("open", t_act, t_act, [])]),
        dict(t=t_act, o=5, ptype="case", pid=CASE_ID, kind="corrective",
             text="Find the source on %s: strip-down inspection and typing of the isolate" % slicer_name, owner="quality manager",
             due=due(t_act, 14), st=[("open", t_act, t_act, [])]),
        dict(t=t_act, o=6, ptype="case", pid=CASE_ID, kind="preventive",
             text="Review the deep clean method and the zone 1 swab plan of the slicers", owner="quality manager",
             due=due(t_act, 30), st=[("open", t_act, t_act, [])]),
    ]
    acts.sort(key=lambda a: (a["t"], a["o"]))
    for i, a in enumerate(acts, 1):
        aid = "CA-26-%04d" % i
        T["qms_actions"].append(dict(action_id=aid, parent_type=a["ptype"], parent_id=a["pid"], kind=a["kind"], text=a["text"],
                                     owner_role=a["owner"], t_opened=a["t"], t_due=a["due"], t_recorded=a["t"]))
        for q, (st, te, tr, refs) in enumerate(a["st"], 1):
            if tr <= ENDI:
                T["qms_action_status"].append(dict(status_id="%s/%d" % (aid, q), action_id=aid, seq=q, status=st,
                                                   refs=jd(refs) if refs else None, by_role=a["owner"], t_effective=te, t_recorded=tr))


def create_l1(conn):
    for t, (pk, ddl) in L1.items():
        conn.execute("CREATE TABLE %s (%s %s)" % (t, pk, ddl))


def create_l2(conn):
    for t, cols in L2.items():
        defs = ", ".join("%s %s" % (c, L2_TYPES.get(c, "TEXT")) for c in cols)
        conn.execute("CREATE TABLE %s (%s, %s)" % (t, COMMON, defs))
    conn.execute("CREATE TABLE trk_dictionary (table_name TEXT, column_name TEXT, meaning TEXT, example TEXT, filled_from TEXT, value TEXT)")


def insert(conn, table, rows):
    if not rows:
        return
    cols = list(rows[0].keys())
    conn.executemany("INSERT INTO %s (%s) VALUES (%s)" % (table, ",".join(cols), ",".join("?" * len(cols))),
                     [tuple(r[c] for c in cols) for r in rows])


def write_layer1(conn, T):
    create_l1(conn)
    sortkey = {"lims_results": "result_id"}
    for t in L1:
        rows = T[t]
        # insertion order: by recorded time then key, so that the file is the same on every run
        recs = REC_COLS[t]
        rows.sort(key=lambda r: (min(r[c] for c in recs if r.get(c)) if any(r.get(c) for c in recs) else "",
                                 tuple(str(r[k]) for k in r)))
        insert(conn, t, rows)
    conn.commit()


# ---------------------------------------------------------------------------------------------------------------
# sync: reads ONLY layer 1 tables, writes layer 2. Copies, never invents.
def jd(o):
    return json.dumps(o, separators=(",", ":"), ensure_ascii=False)


def sync(conn):
    conn.row_factory = sqlite3.Row
    create_l2(conn)
    rows = {t: [] for t in L2}
    rows_new = {t: [] for t in L2}      # rows of the sources added on 15 Nov 2026: numbered after the others
    rows_new2 = {t: [] for t in L2}     # records part 2 (transport, intake tests): numbered after those

    def q(sql):
        return [dict(r) for r in conn.execute(sql)]

    def common(table, rid, te, tr, sup=None):
        return [SYSTEM_OF[table], table, rid, te, tr, sup]

    def bucket(table):
        return rows_new2 if table in NEW_L2 else (rows_new if table in NEW_L1 else rows)

    def lot(table, rid, te, tr, lid, ltype, product, qty, unit):
        rows["trk_lots"].append(common(table, rid, te, tr) + [lid, ltype, product, qty, unit])

    def link(table, rid, te, tr, fr, ft, to, tt, lt, qty=None):
        rows["trk_links"].append(common(table, rid, te, tr) + [fr, ft, to, tt, lt, qty])

    def ev(table, rid, te, tr, et, st, sid, loc, step, status, qty=None, unit=None, ref=None, detail=None, sup=None):
        bucket(table)["trk_events"].append(
            common(table, rid, te, tr, sup) + [et, st, sid, loc, step, status, qty, unit, ref, jd(detail) if detail else None])

    def evd(table, rid, te, tr, st, sid, kind, value, stage=None, rep=None, ver=None, linked=None, detail=None, sup=None):
        bucket(table)["trk_evidence"].append(
            common(table, rid, te, tr, sup) + [st, sid, kind, value, stage, rep, ver, linked, jd(detail) if detail else None])

    cust = {r["customer_gln"]: r for r in q("SELECT * FROM erp_customers")}
    pcode = {r["lot_id"]: r["product_code"] for r in q("SELECT lot_id, product_code FROM mes_pack_runs")}
    samples = {r["sample_id"]: r for r in q("SELECT * FROM lims_samples")}
    runs = {r["lot_id"]: r for r in q("SELECT lot_id, slicer_id FROM mes_pack_runs")}

    for r in q("SELECT * FROM mes_make_orders"):
        t = "mes_make_orders"
        rid = r["order_no"]
        if r["t_recorded_end"]:
            lot(t, rid, r["t_start"], r["t_recorded_end"], r["make_lot_id"], "make_lot", r["product"], r["kg"], "kg")
        link(t, rid, r["t_start"], r["t_recorded_start"], r["make_lot_id"], "make_lot", r["vat_id"], "equipment", "ran_on")
        ev(t, rid, r["t_start"], r["t_recorded_start"], "run_start", "make_lot", r["make_lot_id"], r["vat_id"], "production", "started")
        if r["t_recorded_end"]:
            ev(t, rid, r["t_end"], r["t_recorded_end"], "run_end", "make_lot", r["make_lot_id"], r["vat_id"], "production",
               "ended", r["kg"], "kg")
    for r in q("SELECT * FROM mes_pasteurisation"):
        # the pasteuriser run of a make-lot: two events (start, end with the litres) and, at the end, the proof that the
        # milk was heated enough (evidence kind pasteurisation, value = the run's result)
        t, rid = "mes_pasteurisation", r["record_id"]
        ev(t, rid, r["t_start"], r["t_recorded_start"], "pasteurisation", "make_lot", r["make_lot_id"], r["pasteuriser_id"],
           "production", "started", ref=rid, detail={"order_no": r["order_no"], "vat": r["vat_id"]})
        if r["t_recorded_end"]:
            ev(t, rid, r["t_end"], r["t_recorded_end"], "pasteurisation", "make_lot", r["make_lot_id"], r["pasteuriser_id"],
               "production", "ended", r["litres"], "L", ref=rid, detail={"order_no": r["order_no"], "vat": r["vat_id"]})
            evd(t, rid, r["t_start"], r["t_recorded_end"], "lot", r["make_lot_id"], "pasteurisation", r["result"],
                detail={"record": rid, "order_no": r["order_no"], "pasteuriser": r["pasteuriser_id"], "vat": r["vat_id"],
                        "t_end": r["t_end"], "litres": r["litres"], "temp_min_c": r["temp_min_c"], "temp_max_c": r["temp_max_c"],
                        "temp_limit_c": r["temp_limit_c"], "hold_s": r["hold_s"], "hold_limit_s": r["hold_limit_s"],
                        "flow_diversions": r["flow_diversions"], "checked_by": r["checked_by_role"]})
    for r in q("SELECT * FROM mes_pack_runs"):
        t, rid = "mes_pack_runs", r["lot_id"]
        if r["t_recorded_end"]:
            lot(t, rid, r["t_start"], r["t_recorded_end"], r["lot_id"], "pack_lot", r["product_code"], r["packs"], "packs")
        if r["slicer_id"]:
            link(t, rid, r["t_start"], r["t_recorded_start"], r["lot_id"], "pack_lot", r["slicer_id"], "equipment", "ran_on")
        link(t, rid, r["t_start"], r["t_recorded_start"], r["lot_id"], "pack_lot", r["line_id"], "equipment", "ran_on")
        ev(t, rid, r["t_start"], r["t_recorded_start"], "run_start", "pack_lot", r["lot_id"], r["line_id"], "production", "started")
        if r["t_recorded_end"]:
            ev(t, rid, r["t_end"], r["t_recorded_end"], "run_end", "pack_lot", r["lot_id"], r["line_id"], "production",
               "ended", r["packs"], "packs")
    for r in q("SELECT * FROM mes_consumption"):
        t, rid = "mes_consumption", r["lot_id"] + "|" + r["input_lot_id"]
        if r["input_type"] == "make_lot":
            link(t, rid, r["t_scanned"], r["t_recorded"], r["input_lot_id"], "make_lot", r["lot_id"], "pack_lot", "cut_from", r["qty_kg"])
        else:
            link(t, rid, r["t_scanned"], r["t_recorded"], r["input_lot_id"], "tanker_run", r["lot_id"], "make_lot", "made_from", r["qty_kg"])
    for r in q("SELECT * FROM mes_stops"):
        t, rid = "mes_stops", r["stop_id"]
        ev(t, rid, r["t_start"], r["t_recorded_start"], "stop", "pack_lot", r["lot_id"], r["line_id"], "production", "started", ref=r["stop_id"])
        if r["t_recorded_end"]:
            ev(t, rid, r["t_end"], r["t_recorded_end"], "stop", "pack_lot", r["lot_id"], r["line_id"], "production", "ended", ref=r["stop_id"])
    for r in q("SELECT * FROM cip_cycles"):
        t, rid = "cip_cycles", r["cycle_id"]
        d = {"programme": r["programme"], "result": r["result"]}
        ev(t, rid, r["t_start"], r["t_recorded_start"], "clean_start", "equipment", r["equipment_id"], r["equipment_id"], "cleaning", "started", ref=r["cycle_id"], detail=d)
        ev(t, rid, r["t_end"], r["t_recorded_end"], "clean_end", "equipment", r["equipment_id"], r["equipment_id"], "cleaning", "ended", ref=r["cycle_id"], detail=d)
    steps_of = {}
    for r in q("SELECT * FROM cip_clean_steps ORDER BY clean_id, step_no"):
        steps_of.setdefault(r["clean_id"], []).append(r)
    for r in q("SELECT * FROM cip_manual_cleans"):
        t, rid = "cip_manual_cleans", r["clean_id"]
        sd = {"site": r["site"]} if r["site"] else None        # a re-clean of one drain names it; a machine clean has no site
        ev(t, rid, r["t_start"], r["t_recorded_start"], "clean_start", "equipment", r["equipment_id"], r["equipment_id"], "cleaning", "started", ref=r["clean_id"], detail=sd)
        ev(t, rid, r["t_end"], r["t_recorded_end"], "clean_end", "equipment", r["equipment_id"], r["equipment_id"], "cleaning", "ended", ref=r["clean_id"], detail=sd)
        d = {"clean_id": r["clean_id"], "signed_by": r["signed_by_role"], "t_end": r["t_end"]}
        if r["site"]:
            d.update(site=r["site"], reason=r["reason"])
        # records part 2: the sheet's steps (child rows) and the planned minutes of a daily clean
        d["steps"] = [[s["step"], s["done"], s["signed_by_role"], s["t_done"]] for s in steps_of.get(rid, [])]
        if r["planned_minutes"] is not None:
            d["planned_minutes"] = r["planned_minutes"]
        evd(t, rid, r["t_start"], r["t_recorded_end"], "equipment", r["equipment_id"], "cleaning", r["clean_type"], detail=d)
        if r["t_recorded_check"]:
            evd(t, rid, r["t_pre_start_check"], r["t_recorded_check"], "equipment", r["equipment_id"], "cleaning_check",
                re.sub(r"[^a-z0-9]+", "_", r["pre_start_check"].lower()), detail={"clean_id": r["clean_id"]})
    for r in q("SELECT * FROM lims_samples"):
        d = {"programme": r["programme"], "sample_type": r["sample_type"], "site": r["site"], "zone": r["zone"],
             "context": r["context"], "linked_cleaning": r["linked_cleaning_id"]}
        ev("lims_samples", r["sample_id"], r["t_taken"], r["t_recorded"], "sample_taken", "sample", r["sample_id"],
           r["equipment_id"], "sampling", "done", ref=r["lot_id"], detail=d)
    for r in q("SELECT * FROM lims_submissions"):
        d = {"agreement": r["agreement_no"], "priority": r["priority"], "method": r["method"], "analysis": r["analysis"],
             "sent_how": r["sent_how"], "contact_role": r["contact_role"]}
        ev("lims_submissions", r["submission_id"], r["t_sent"], r["t_recorded"], "sample_sent", "sample", r["sample_id"],
           r["lab_id"], "sampling", "done", ref=r["submission_id"], detail=d)
    for r in q("SELECT * FROM lims_results"):
        s = samples[r["sample_id"]]
        if s["sample_type"] == "product":
            kind, st, sid = "product_result", "lot", s["lot_id"]
            d = {"sample": s["sample_id"], "programme": s["programme"], "sample_type": s["sample_type"]}
        else:
            kind, st, sid = "swab_result", "equipment", s["equipment_id"]
            d = {"sample": s["sample_id"], "zone": s["zone"], "site": s["site"], "context": s["context"],
                 "programme": s["programme"]}
            if s["lot_id"]:
                d["lot"] = s["lot_id"]
            d["listeria_spp"] = r["listeria_spp"]
        # records part 2: the lab's own sample number, receipt, the method reference and the result as the report words it
        d.update(lab_sample_no=r["lab_sample_no"], t_received=r["t_received"], t_analysis_start=r["t_analysis_start"],
                 method_ref=r["method_ref"], result_text=r["result_text"])
        if r["species"]:
            d["species"] = r["species"]
        evd("lims_results", r["result_id"], s["t_taken"], r["t_recorded"], st, sid, kind, r["result"], r["stage"],
            r["report_id"], r["version"], s["linked_cleaning_id"], d, r["supersedes"])
    for r in q("SELECT * FROM erp_deliveries"):
        t, rid = "erp_deliveries", r["delivery_id"]
        ev(t, rid, r["t_goods_issue"], r["t_recorded_issue"], "despatched", "delivery", rid, r["truck_id"], "despatch", "done", ref=r["truck_id"])
        if r["t_recorded_delivered"]:
            ev(t, rid, r["t_delivered"], r["t_recorded_delivered"], "delivered", "delivery", rid, r["customer_gln"], "delivery", "done", ref=r["truck_id"])
    dl = {r["delivery_id"]: r for r in q("SELECT * FROM erp_deliveries")}
    for r in q("SELECT * FROM erp_delivery_lines"):
        d = dl[r["delivery_id"]]
        rows["trk_deliveries"].append(common("erp_delivery_lines", "%s/%d" % (r["delivery_id"], r["line_no"]),
                                             d["t_goods_issue"], r["t_recorded"]) +
                                      [r["delivery_id"], d["truck_id"], d["customer_gln"], cust[d["customer_gln"]]["channel"],
                                       r["lot_id"], r["packs"], d["t_goods_issue"], d["t_eta"]])
    for r in q("SELECT * FROM erp_stock_status"):
        t, rid = "erp_stock_status", r["status_id"]
        ev(t, rid, r["t_effective"], r["t_recorded"], r["status"], "pack_lot", r["lot_id"], None, "hold", "done", r["packs"], "packs", ref=r["status_id"])
        evd(t, rid, r["t_effective"], r["t_recorded"], "lot", r["lot_id"], "hold", r["status"], detail={"set_by": r["set_by_role"], "reason": r["reason"]})
    for r in q("SELECT * FROM mc_tanker_runs"):
        if r["t_recorded_end"]:
            lot("mc_tanker_runs", r["run_id"], r["t_arrive"], r["t_recorded_end"], r["run_id"], "tanker_run", None, r["litres"], "L")
    for r in q("SELECT * FROM mc_farm_pickups"):
        link("mc_farm_pickups", r["pickup_id"], r["t_pickup"], r["t_recorded"], r["farm_id"], "farm", r["run_id"], "tanker_run", "collected_from", r["litres"])
    for r in q("SELECT * FROM cmms_work_orders"):
        t, rid = "cmms_work_orders", r["wo_no"]
        evd(t, rid, r["t_opened"], r["t_recorded_start"], "equipment", r["equipment_id"], "repair", "opened",
            detail={"wo": r["wo_no"], "type": r["wo_type"], "note": r["note"]})
        if r["t_recorded_end"]:
            evd(t, rid, r["t_closed"], r["t_recorded_end"], "equipment", r["equipment_id"], "repair", "closed",
                detail={"wo": r["wo_no"], "type": r["wo_type"], "note": r["note"], "clearance": r["clearance_role"]})
    for r in q("SELECT * FROM forms_offcut_sheets"):
        t, rid = "forms_offcut_sheets", r["grated_lot_id"] + "|" + r["source_lot_id"]
        link(t, rid, r["t_written"], r["t_recorded"], r["source_lot_id"], "pack_lot", r["grated_lot_id"], "pack_lot", "offcut_from", r["qty_kg"])
        evd(t, rid, r["t_written"], r["t_recorded"], "lot", r["grated_lot_id"], "offcut_sheet", "present",
            detail={"source_lot": r["source_lot_id"]})
    for r in q("SELECT * FROM wms_pallets"):
        t, rid = "wms_pallets", r["pallet_id"]
        lot(t, rid, r["t_load_start"], r["t_recorded"], r["pallet_id"], "pallet", pcode.get(r["lot_id"]), r["packs"], "packs")
        link(t, rid, r["t_load_start"], r["t_recorded"], r["lot_id"], "pack_lot", r["pallet_id"], "pallet", "on_pallet", r["packs"])
        link(t, rid, r["t_load_start"], r["t_recorded"], r["pallet_id"], "pallet", r["truck_id"], "truck", "loaded_on", r["packs"])
        ev(t, rid, r["t_load_start"], r["t_recorded"], "loaded", "pallet", r["pallet_id"], r["truck_id"], "loading", "done",
           r["packs"], "packs", ref=r["lot_id"])
    for r in q("SELECT * FROM wms_stock_moves WHERE move_type = 'put_away'"):
        ev("wms_stock_moves", r["move_id"], r["t_event"], r["t_recorded"], "stock_in", "pack_lot", r["lot_id"], r["to_loc"],
           "storage", "done", r["qty"], "packs", detail={"from": r["from_loc"]})

    sync_qms(q, ev, evd)
    sync_part2(q, ev, evd)
    for t, cols in L2.items():
        key = lambda r: tuple("" if v is None else str(v) for v in (r[4], r[5], r[1], r[2], r[3]) + tuple(r[6:]))
        data = sorted(rows[t], key=key) + sorted(rows_new[t], key=key) + sorted(rows_new2[t], key=key)
        ncol = len(COMMON_COLS) + len(cols)
        conn.executemany("INSERT INTO %s (row_id, %s) VALUES (?, %s)" % (t, ",".join(COMMON_COLS + cols), ",".join("?" * ncol)),
                         [(i + 1,) + tuple(r) for i, r in enumerate(data)])
    write_dictionary(conn)
    for t in L2:
        conn.execute("CREATE INDEX ix_%s_sup ON %s (source_table, supersedes)" % (t, t))
        conn.execute("CREATE INDEX ix_%s_rec ON %s (t_recorded)" % (t, t))
    conn.commit()
    conn.row_factory = None


def sync_part2(q, ev, evd):
    """Sync of records part 2 (15 Nov 2026): the transport system and the milk intake tests. ERP keeps its despatched and
    delivered events; the transport system adds departed, arrived and pod_signed (subject: the shipment), and the trailer's
    temperature as evidence summaries (one per telematics report), never one row per reading."""
    for r in q("SELECT * FROM tms_shipments"):
        ev("tms_shipments", r["shipment_id"], r["t_depart"], r["t_recorded_depart"], "departed", "shipment", r["shipment_id"],
           r["from_location"], "shipping", "done", ref=r["delivery_id"],
           detail={"shipment_no": r["shipment_no"], "carrier": r["carrier_id"], "vehicle": r["vehicle_id"], "trailer": r["trailer_id"],
                   "seal": r["seal_no"], "setpoint_c": r["setpoint_c"], "band_c": [r["band_low_c"], r["band_high_c"]],
                   "planned_depart": r["t_planned_depart"], "planned_arrive": r["t_planned_arrive"], "load_start": r["t_load_start"]})
    for r in q("SELECT * FROM tms_stops WHERE t_recorded_arrive IS NOT NULL"):
        ev("tms_stops", r["stop_id"], r["t_arrive"], r["t_recorded_arrive"], "arrived", "shipment", r["shipment_id"], r["customer_gln"],
           "arriving", "done", ref=r["delivery_id"], detail={"stop": r["stop_id"], "stop_no": r["stop_no"], "planned_arrive": r["t_planned_arrive"]})
        if r["t_recorded_end"]:
            ev("tms_stops", r["stop_id"], r["t_unload_end"], r["t_recorded_end"], "unloaded", "shipment", r["shipment_id"], r["customer_gln"],
               "arriving", "done", ref=r["delivery_id"], detail={"stop": r["stop_id"], "temp_at_door_c": r["temp_at_door_c"]})
    for r in q("SELECT * FROM tms_pod"):
        ev("tms_pod", r["pod_id"], r["t_signed"], r["t_recorded"], "pod_signed", "shipment", r["shipment_id"], None, "receiving", "done",
           r["cases_received"], "cases", ref=r["delivery_id"],
           detail={"pod": r["pod_id"], "cmr": r["cmr_no"], "signed_by": r["signed_by_role"], "cases_delivered": r["cases_delivered"],
                   "exceptions": r["exceptions"], "note": r["note"], "temp_at_door_c": r["temp_at_door_c"]})
    for r in q("SELECT * FROM tms_temp_reports"):
        evd("tms_temp_reports", r["report_id"], r["t_to"], r["t_recorded"], "shipment", r["shipment_id"], "transport_temperature", r["result"],
            detail={"report": r["report_id"], "kind": r["kind"], "from": r["t_from"], "to": r["t_to"], "readings": r["readings"],
                    "min_c": r["temp_min_c"], "max_c": r["temp_max_c"], "mean_c": r["temp_mean_c"], "door_openings": r["door_openings"],
                    "door_max_c": r["door_max_c"], "closed_min_c": r["closed_min_c"], "closed_max_c": r["closed_max_c"]})
    for r in q("SELECT * FROM mc_intake_tests"):
        evd("mc_intake_tests", r["test_id"], r["t_tested"], r["t_recorded"], "lot", r["run_id"], "intake_test", r["result"],
            detail={"test": r["test"], "method": r["method"], "value": r["value"], "unit": r["unit"], "limit": r["limit_text"],
                    "by": r["by_role"]})


def sync_qms(q, ev, evd):
    """Sync of the quality system and the ERP batch status (15 Nov 2026). Copies only: every value is in the layer 1 row
    named by source_table and source_record_id (a detail may also copy the child rows of that row, such as the lines of
    a notice, or the decision a decision lot belongs to)."""
    def lst(s):
        return json.loads(s) if s else []
    for r in q("SELECT * FROM erp_batch_status"):
        t, rid = "erp_batch_status", r["status_id"]
        d = {"reason": r["reason"], "set_by": r["set_by_role"]}
        if r["decision_id"]:
            d.update(case=r["case_id"], decision=r["decision_id"])
        ev(t, rid, r["t_effective"], r["t_recorded"], "batch_" + r["status"], "pack_lot", r["batch"], None,
           "hold" if r["status"] == "restricted" else "production", "done", ref=r["decision_id"], detail=d)
        evd(t, rid, r["t_effective"], r["t_recorded"], "lot", r["batch"], "batch_status", r["status"], detail=d, sup=r["supersedes"])
    for r in q("SELECT * FROM qms_cases"):
        ev("qms_cases", r["case_id"], r["t_opened"], r["t_recorded"], "case_opened", "case", r["case_id"], None, "case", "done",
           ref=r["trigger_ref"], detail={"case_type": r["case_type"], "title": r["title"], "hazard": r["hazard"], "hall": r["hall"],
                                         "opened_by": r["opened_by_role"]})
    for r in q("SELECT * FROM qms_case_status"):
        ev("qms_case_status", r["status_id"], r["t_effective"], r["t_recorded"], "case_status", "case", r["case_id"], None, "case", "done",
           detail={"status": r["status"], "seq": r["seq"], "by": r["by_role"]})
    dec = {r["decision_id"]: r for r in q("SELECT * FROM qms_decisions")}
    for r in dec.values():
        ev("qms_decisions", r["decision_id"], r["t_signed"], r["t_recorded"], "decision_signed", "decision", r["decision_id"], None,
           "case", "done", ref=r["case_id"], sup=r["supersedes"],
           detail={"decision_type": r["decision_type"], "version": r["version"], "signed_by": r["signed_by_role"],
                   "evidence_refs": lst(r["evidence_refs"]), "note": r["note"], "supersedes": r["supersedes"]})
    for r in q("SELECT * FROM qms_decision_lots"):
        d = dec[r["decision_id"]]
        evd("qms_decision_lots", "%s|%s" % (r["decision_id"], r["lot_id"]), r["t_recorded"], r["t_recorded"], "lot", r["lot_id"],
            "decision", r["action"], sup=r["supersedes"],
            detail={"decision": r["decision_id"], "case": d["case_id"], "decision_type": d["decision_type"], "version": d["version"],
                    "signed_by": d["signed_by_role"], "t_signed": d["t_signed"], "basis": r["basis_ref"],
                    "basis_more": lst(r["basis_more"]), "basis_note": r["basis_note"]})
    acts = {r["action_id"]: r for r in q("SELECT * FROM qms_actions")}
    step_of = lambda a: "case" if a["parent_type"] == "case" else "nonconformance"
    for r in acts.values():
        ev("qms_actions", r["action_id"], r["t_opened"], r["t_recorded"], "action_opened", "action", r["action_id"], None, step_of(r), "done",
           ref=r["parent_id"], detail={"parent_type": r["parent_type"], "kind": r["kind"], "text": r["text"], "owner": r["owner_role"],
                                       "due": r["t_due"]})
    for r in q("SELECT * FROM qms_action_status"):
        ev("qms_action_status", r["status_id"], r["t_effective"], r["t_recorded"], "action_status", "action", r["action_id"], None,
           step_of(acts[r["action_id"]]), "done", detail={"status": r["status"], "seq": r["seq"], "refs": lst(r["refs"]), "by": r["by_role"]})
    for r in q("SELECT * FROM qms_nonconformances"):
        ev("qms_nonconformances", r["nc_id"], r["t_raised"], r["t_recorded"], "nc_raised", "nonconformance", r["nc_id"], r["equipment_id"],
           "nonconformance", "done", ref=r["source_ref"], detail={"site": r["site"], "text": r["text"], "raised_by": r["raised_by_role"]})
    for r in q("SELECT * FROM qms_nc_status"):
        ev("qms_nc_status", r["status_id"], r["t_effective"], r["t_recorded"], "nc_status", "nonconformance", r["nc_id"], None,
           "nonconformance", "done", ref=r["ref"], detail={"status": r["status"], "seq": r["seq"], "by": r["by_role"]})
    nl = {}
    for r in q("SELECT * FROM qms_notice_lines ORDER BY notice_id, line_no"):
        nl.setdefault(r["notice_id"], []).append(r)
    et_of = {"authority": "authority_notified", "customer": "customer_notified", "public": "public_notified"}
    for r in q("SELECT * FROM qms_notices"):
        ls = nl.get(r["notice_id"], [])
        lots = []
        for x in ls:
            if x["lot_id"] not in lots:
                lots.append(x["lot_id"])
        d = {"recipient_type": r["recipient_type"], "recipient_name": r["recipient_name"], "channel": r["channel"],
             "contact_role": r["contact_role"], "address": r["address"], "version": r["version"], "previous_notice": r["previous_notice"],
             "document": r["document_ref"], "case": r["case_id"], "decision": r["decision_id"], "sent_by": r["sent_by_role"],
             "text": r["text"], "lots": lots}
        if r["recipient_type"] == "customer":
            d["lines"] = [[x["delivery_id"], x["delivery_line_no"], x["lot_id"], x["packs"], x["pallets"], x["t_goods_issue"]] for x in ls]
        ev("qms_notices", r["notice_id"], r["t_sent"], r["t_recorded"], et_of[r["recipient_type"]], "notice", r["notice_id"],
           r["recipient_gln"], "notice", "done", ref=r["decision_id"] or r["case_id"], detail=d)
    rl = {}
    for r in q("SELECT * FROM qms_reply_lines ORDER BY reply_id, line_no"):
        rl.setdefault(r["reply_id"], []).append(r)
    for r in q("SELECT * FROM qms_replies"):
        d = {"reply_type": r["reply_type"], "channel": r["channel"], "text": r["text"], "case": r["case_id"]}
        if r["reply_type"] == "stock_report":
            d["lines"] = [[x["delivery_id"], x["delivery_line_no"], x["lot_id"], x["packs_on_hand"]] for x in rl.get(r["reply_id"], [])]
        ev("qms_replies", r["reply_id"], r["t_received"], r["t_recorded"],
           "customer_acknowledged" if r["reply_type"] == "acknowledged" else "stock_reported", "reply", r["reply_id"], r["from_gln"],
           "notice", "done", ref=r["notice_id"], detail=d)
    for r in q("SELECT * FROM qms_recall_lines"):
        ev("qms_recall_lines", r["line_id"], r["t_recorded"], r["t_recorded"], "recall_line", "delivery_line", r["line_id"], r["customer_gln"],
           "notice", "done", r["packs_delivered"], "packs", ref=r["lot_id"],
           detail={"case": r["case_id"], "decision": r["decision_id"], "delivery": r["delivery_id"], "line_no": r["delivery_line_no"]})
    for r in q("SELECT * FROM qms_recall_line_status"):
        ev("qms_recall_line_status", r["status_id"], r["t_effective"], r["t_recorded"], "line_" + r["status"], "delivery_line", r["line_id"],
           r["customer_gln"], "notice", "done", r["packs_on_hand"], "packs" if r["packs_on_hand"] is not None else None, ref=r["lot_id"],
           detail={"status": r["status"], "seq": r["seq"], "delivery": r["delivery_id"], "line_no": r["delivery_line_no"], "record": r["ref_id"]})


DICT = {
    "common": [
        ("row_id", "Surrogate key", "1", "assigned by the sync, in recorded-time order"),
        ("source", "One of the nine system strings", "Lab system", "layer 1 table's system"),
        ("source_table", "The layer 1 table the row was copied from", "lims_results", "the layer 1 table name"),
        ("source_record_id", "The layer 1 primary key of that row", "26-01159/v1", "primary key of the layer 1 row"),
        ("t_event", "When it happened", "2026-11-01T10:30", "a time column of the layer 1 row"),
        ("t_recorded", "When the source system wrote it", "2026-11-03T15:00", "a recorded-time column of the layer 1 row"),
        ("supersedes", "source_record_id this row replaces, or NULL", "26-01159/v1", "lims_results.supersedes"),
    ],
    "trk_lots": [
        ("lot_id", "Id in its own format", "L263053A", "mes_pack_runs.lot_id; mes_make_orders.make_lot_id; mc_tanker_runs.run_id; wms_pallets.pallet_id"),
        ("lot_type", "tanker_run, make_lot, pack_lot or pallet", "pack_lot", "the layer 1 table"),
        ("product", "Product name or code", "0000001000016", "mes_pack_runs.product_code; mes_make_orders.product"),
        ("qty", "Amount", "32760", "mes_pack_runs.packs; mes_make_orders.kg; mc_tanker_runs.litres; wms_pallets.packs"),
        ("unit", "L, kg or packs", "packs", "the quantity's unit"),
    ],
    "trk_links": [
        ("from_id", "Upstream thing", "M2609-14", "mes_consumption.input_lot_id; mc_farm_pickups.farm_id; wms_pallets.lot_id"),
        ("from_type", "Type of the upstream thing", "make_lot", "the layer 1 table"),
        ("to_id", "Downstream thing", "L263053A", "mes_consumption.lot_id; mc_farm_pickups.run_id; wms_pallets.pallet_id/truck_id"),
        ("to_type", "Type of the downstream thing", "pack_lot", "the layer 1 table"),
        ("link_type", "collected_from, made_from, cut_from, offcut_from, on_pallet, loaded_on, ran_on", "cut_from", "the layer 1 table"),
        ("qty", "Amount, or NULL when not known", "NULL", "mes_consumption.qty_kg; mc_farm_pickups.litres; wms_pallets.packs"),
    ],
    "trk_events": [
        ("event_type", "run_start, run_end, pasteurisation, stop, clean_start, clean_end, sample_taken, sample_sent, stock_in, hold, release, loaded, despatched, delivered", "run_end", "the layer 1 table and phase"),
        ("subject_type", "What: pack_lot, make_lot, pallet, delivery, equipment, sample", "pack_lot", "the layer 1 table"),
        ("subject_id", "Id of the subject", "L263053A", "the layer 1 key"),
        ("location_id", "Where: equipment id (SL-3, LN-3, VAT-6, PAST-1 the pasteuriser, HALL-B), COLD, a truck, a customer GLN, the lab", "LN-3", "mes_pack_runs.line_id; mes_pasteurisation.pasteuriser_id; wms_stock_moves.to_loc; erp_deliveries.truck_id/customer_gln"),
        ("step", "Why: production, cleaning, sampling, storage, loading, despatch, delivery, hold", "production", "the layer 1 table"),
        ("status", "started, ended or done", "ended", "the phase of a spanning row"),
        ("qty", "Amount where the source gives one", "32760", "mes_pack_runs.packs; erp_stock_status.packs; wms_pallets.packs"),
        ("unit", "Unit of qty", "packs", "the quantity's unit"),
        ("ref_id", "A related id (truck, delivery, sample, cleaning, lot, pasteuriser record)", "NULL", "erp_deliveries.truck_id; lims_samples.lot_id; cip_manual_cleans.clean_id; mes_pasteurisation.record_id"),
        ("detail", "JSON for the rest; for a sample: programme, sample type, site, zone, context, linked cleaning; for a pasteurisation: make order, vat; for a drain re-clean: site", "{\"programme\":\"routine\"}", "lims_samples columns; mes_pasteurisation columns; cip_manual_cleans.site"),
    ],
    "trk_evidence": [
        ("subject_type", "equipment (a machine, a line or a hall) or lot (a pack lot or a make-lot)", "equipment", "the layer 1 table"),
        ("subject_id", "Id of the subject", "SL-3", "lims_samples.equipment_id or lot_id; cip_manual_cleans.equipment_id; mes_pasteurisation.make_lot_id"),
        ("kind", "cleaning, cleaning_check, pasteurisation, swab_result, product_result, repair, offcut_sheet, hold", "swab_result", "the layer 1 table"),
        ("value", "The fact: deep, re_clean, visual_and_surface_hygiene_test_pass, passed, detected, not_detected, opened, closed, present, hold, release. For a swab or product result: the L. monocytogenes result. For a pasteurisation: the run's result", "detected", "lims_results.result; cip_manual_cleans.clean_type; mes_pasteurisation.result; erp_stock_status.status"),
        ("stage", "screen, presumptive, confirmed, typed (lab results only)", "presumptive", "lims_results.stage"),
        ("report_id", "Lab report", "26-01159", "lims_results.report_id"),
        ("version", "Version of the report", "1", "lims_results.version"),
        ("linked_record", "the cleaning id a swab is linked to, or `missing`", "CIP-26301-SL3-1", "lims_samples.linked_cleaning_id"),
        ("detail", "JSON for the rest (zone, site, context, programme, signed role, sources; for a swab result also listeria_spp, the Listeria (any species) result of the same test; for a pasteurisation the pasteuriser, the lowest and highest heating temperature, the shortest holding time, their limits, the flow diversions and who checked it; for a drain re-clean the site and the report that asked for it)", "{\"sample\":\"S-26-1153\"}", "lims_samples columns; lims_results.listeria_spp; mes_pasteurisation columns; cip_manual_cleans.site, reason"),
    ],
    "trk_deliveries": [
        ("delivery_id", "ERP delivery", "80090", "erp_deliveries.delivery_id"),
        ("truck_id", "Truck", "TR-306-2", "erp_deliveries.truck_id"),
        ("customer_gln", "Customer location number", "4012345000030", "erp_deliveries.customer_gln"),
        ("channel", "retailer, wholesaler, manufacturer, export", "retailer", "erp_customers.channel"),
        ("lot_id", "Pack lot", "L263053A", "erp_delivery_lines.lot_id"),
        ("packs", "Packs of this lot on this delivery", "18460", "erp_delivery_lines.packs"),
        ("t_depart", "Goods issue", "2026-11-02T04:14", "erp_deliveries.t_goods_issue"),
        ("t_eta", "Planned arrival at the door", "2026-11-02T06:34", "erp_deliveries.t_eta"),
    ],
}


# value rows (15 Nov 2026): the values the quality system and the batch status add to a column. A column row has value NULL.
# GS1 CBV 2.0 business step and disposition words are named where they apply; few dairies run EPCIS, the words are a
# neutral vocabulary (docs/research/lot-status-and-real-data-structures.md, section A5).
DICT_VALUES = [
    ("trk_events", "event_type", "case_opened", "A recall case is opened in the quality system, on the record that started it (ref_id)", "QC-26-0001", "qms_cases"),
    ("trk_events", "event_type", "case_status", "A status of the case over time: open, contained, notified (detail.status)", "contained", "qms_case_status.status"),
    ("trk_events", "event_type", "decision_signed", "A person signed a decision: hold, withdraw, recall or release, with its version, signers and evidence (detail). A later version supersedes the earlier one", "QD-26-0002", "qms_decisions"),
    ("trk_events", "event_type", "batch_unrestricted", "Batch created at the start of production and usable (ERP batch status; CBV business step commissioning, disposition active)", "BS-26-0001", "erp_batch_status"),
    ("trk_events", "event_type", "batch_restricted", "Batch status set to restricted at the signature of a withdraw or recall decision (CBV business step holding, disposition recalled)", "BS-26-1001", "erp_batch_status"),
    ("trk_events", "event_type", "authority_notified", "Notice sent to the food authority: its contact form, and the duty phone out of hours. The authority, not the dairy, files the EU alert", "QN-26-0001", "qms_notices"),
    ("trk_events", "event_type", "customer_notified", "Notice sent to a customer, with its delivery lines (detail.lines: delivery, line, lot, packs, pallets, goods issue)", "QN-26-0003", "qms_notices, qms_notice_lines"),
    ("trk_events", "event_type", "public_notified", "Press release to the public: the consumer part of a recall", "QN-26-0007", "qms_notices, qms_notice_lines"),
    ("trk_events", "event_type", "customer_acknowledged", "A customer acknowledged receipt of a notice (ref_id the notice)", "QR-26-0001", "qms_replies"),
    ("trk_events", "event_type", "stock_reported", "A customer reported the quantity it has on hand per line of a notice (detail.lines: delivery, line, lot, packs on hand)", "QR-26-0005", "qms_replies, qms_reply_lines"),
    ("trk_events", "event_type", "recall_line", "A delivery line of a lot acted on, opened in the case at the signature; qty the packs delivered, ref_id the lot", "RL-26-0001", "qms_recall_lines"),
    ("trk_events", "event_type", "line_notified", "Status of a recall line: the notice that lists it was sent (detail.record)", "RL-26-0001/1", "qms_recall_line_status"),
    ("trk_events", "event_type", "line_acknowledged", "Status of a recall line: the customer acknowledged the notice (detail.record the reply)", "RL-26-0001/2", "qms_recall_line_status"),
    ("trk_events", "event_type", "line_stock_reported", "Status of a recall line: the customer reported the quantity on hand (qty)", "RL-26-0001/3", "qms_recall_line_status"),
    ("trk_events", "event_type", "action_opened", "An action of a case or a non-conformance: containment, correction, corrective or preventive (detail.kind)", "CA-26-0004", "qms_actions"),
    ("trk_events", "event_type", "action_status", "A status of an action over time: open, done, verified (detail.status), with the records that show it (detail.refs)", "CA-26-0001/3", "qms_action_status"),
    ("trk_events", "event_type", "nc_raised", "A non-conformance raised on a finding (ref_id the lab report)", "NC-26-0001", "qms_nonconformances"),
    ("trk_events", "event_type", "nc_status", "A status of a non-conformance over time: open, closed (detail.status), with the record that closes it (ref_id)", "NC-26-0001/2", "qms_nc_status"),
    ("trk_events", "step", "case", "Work in the recall case: opening, status, decisions, actions", "case", "the layer 1 table"),
    ("trk_events", "step", "notice", "Notices sent and replies received, and the recall lines they move", "notice", "the layer 1 table"),
    ("trk_events", "step", "nonconformance", "A non-conformance and its actions", "nonconformance", "the layer 1 table"),
    ("trk_events", "subject_type", "case", "A recall case of the quality system", "QC-26-0001", "qms_cases.case_id"),
    ("trk_events", "subject_type", "decision", "A signed decision", "QD-26-0001", "qms_decisions.decision_id"),
    ("trk_events", "subject_type", "notice", "A notice sent", "QN-26-0001", "qms_notices.notice_id"),
    ("trk_events", "subject_type", "reply", "A reply received", "QR-26-0001", "qms_replies.reply_id"),
    ("trk_events", "subject_type", "delivery_line", "A recall line: one delivery line of a lot acted on", "RL-26-0001", "qms_recall_lines.line_id"),
    ("trk_events", "subject_type", "action", "An action", "CA-26-0001", "qms_actions.action_id"),
    ("trk_events", "subject_type", "nonconformance", "A non-conformance", "NC-26-0001", "qms_nonconformances.nc_id"),
    ("trk_evidence", "kind", "decision", "A decision that names this lot: value the action, detail the decision, version, signers, signed time and basis record", "recall", "qms_decision_lots"),
    ("trk_evidence", "kind", "batch_status", "The ERP batch status of this lot: value unrestricted or restricted; a change supersedes the row before", "restricted", "erp_batch_status"),
    ("trk_evidence", "value", "withdraw", "Decision action: take the lot out of the trade chain before it reaches consumers (CBV disposition non_sellable_other)", "withdraw", "qms_decision_lots.action"),
    ("trk_evidence", "value", "recall", "Decision action: withdrawal from every link and information to consumers (CBV disposition recalled)", "recall", "qms_decision_lots.action"),
    ("trk_evidence", "value", "unrestricted", "Batch status: the batch can be used and sold (CBV disposition active)", "unrestricted", "erp_batch_status.status"),
    ("trk_evidence", "value", "restricted", "Batch status: the batch cannot be used or sold (CBV disposition recalled when a recall set it)", "restricted", "erp_batch_status.status"),
    # records part 2 (15 Nov 2026): transport, milk intake, daily cleans
    ("trk_events", "event_type", "departed", "A trip left the dairy (transport system; subject the shipment, ref_id the ERP delivery; detail: planned times, vehicle, trailer, seal, set point). CBV business step shipping", "TR-306-2", "tms_shipments"),
    ("trk_events", "event_type", "arrived", "A trip reached the customer's site (geofence time; detail the planned arrival). CBV business step arriving", "TR-306-2/1", "tms_stops"),
    ("trk_events", "event_type", "unloaded", "Unloading ended at the customer; detail the air temperature of the load when the door opened", "TR-306-2/1", "tms_stops"),
    ("trk_events", "event_type", "pod_signed", "Proof of delivery signed by the customer's goods-in: qty the cases received, detail the cases delivered and any exception. CBV business step receiving", "POD-26-00001", "tms_pod"),
    ("trk_events", "subject_type", "shipment", "A trip of the transport system (one truck, one stop); its id is the truck id of ERP", "TR-306-2", "tms_shipments.shipment_id"),
    ("trk_events", "step", "shipping", "The trip leaves the dairy", "shipping", "the layer 1 table"),
    ("trk_events", "step", "arriving", "The trip reaches and unloads at the customer", "arriving", "the layer 1 table"),
    ("trk_events", "step", "receiving", "The customer receives the goods and signs", "receiving", "the layer 1 table"),
    ("trk_evidence", "kind", "transport_temperature", "A telematics summary of the trailer's temperature log (every 6 hours on the road and at delivery): value in_range when every door-closed reading is within the set band and every door-open reading at or below 7 C", "in_range", "tms_temp_reports"),
    ("trk_evidence", "kind", "intake_test", "A test of a tanker load at milk intake (antibiotic residues, temperature, acidity, smell and appearance); subject the tanker run", "negative", "mc_intake_tests"),
    ("trk_evidence", "value", "daily_full", "Cleaning: the daily full wet clean after the last shift (detail: steps, planned minutes)", "daily_full", "cip_manual_cleans.clean_type"),
    ("trk_evidence", "value", "short", "Cleaning: the short clean between the shifts (no disinfection step by design)", "short", "cip_manual_cleans.clean_type"),
]


def write_dictionary(conn):
    out = []
    for tname, cols in (("trk_*", DICT["common"]),) + tuple((k, v) for k, v in DICT.items() if k != "common"):
        for c, mean, ex, frm in cols:
            tn = ["trk_lots", "trk_links", "trk_events", "trk_evidence", "trk_deliveries"] if tname == "trk_*" else [tname]
            for tt in tn:
                out.append((tt, c, mean, ex, frm, None))
    out += [(t, c, m, ex, frm, v) for t, c, v, m, ex, frm in DICT_VALUES]
    conn.executemany("INSERT INTO trk_dictionary VALUES (?,?,?,?,?,?)", out)


# ---------------------------------------------------------------------------------------------------------------
# as_of: the rule of spec section 3 (a helper for the tests; the full query layer is a later stage)
def as_of(conn, table, t, where="", params=()):
    """Rows of a trk table with t_recorded <= t, minus every row R for which a row S exists with S.supersedes =
    R.source_record_id (same source_table) and S.t_recorded <= t."""
    conn.row_factory = sqlite3.Row
    try:
        sql = ("SELECT * FROM %s r WHERE r.t_recorded <= ? AND NOT EXISTS (SELECT 1 FROM %s s WHERE s.source_table = r.source_table "
               "AND s.supersedes = r.source_record_id AND s.t_recorded <= ?)" % (table, table))
        if where:
            sql += " AND (%s)" % where
        return [dict(r) for r in conn.execute(sql + " ORDER BY r.row_id", (t, t) + tuple(params))]
    finally:
        conn.row_factory = None


def content_hash(conn):
    h = hashlib.sha256()
    tabs = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
    for t in tabs:
        h.update(t.encode())
        for r in conn.execute("SELECT * FROM %s ORDER BY rowid" % t):
            h.update(repr(r).encode("utf8"))
    return h.hexdigest()


def build_db(path, days, alarm, quiet=False):
    sim, ass = load_sim()
    W = World(sim, ass, days, alarm)
    T = build_layer1(W)
    if os.path.exists(path):
        os.remove(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA journal_mode=OFF")
    conn.execute("PRAGMA synchronous=OFF")
    write_layer1(conn, T)
    sync(conn)
    conn.commit()
    return conn, W


# ---------------------------------------------------------------------------------------------------------------
# tracking.js: layer 2 for the simulator week, compact (columnar arrays; source and table as indexes)
def write_tracking_js(conn, W, path):
    END = W.END_ISO
    tabs = list(L2)

    def cols(t):
        return ["row_id", "source", "source_table", "source_record_id", "t_event", "t_recorded", "supersedes"] + L2[t]

    week = {}
    for t in tabs:
        week[t] = [r for r in conn.execute("SELECT * FROM %s ORDER BY row_id" % t)
                   if WEEK0 <= r[5] <= END]
    # upstream of the week's pack lots: make-lots, tanker runs, farms (recorded earlier), so a trace is complete
    wk_lots = {l["id"] for l in W.lots if l["day"] >= -7}
    ids = {r[7] for r in week["trk_lots"]}
    need = set(wk_lots)
    for t in ("trk_deliveries",):
        need |= {r[10] for r in week[t]}
    for t in ("trk_events", "trk_evidence"):
        pass
    old_lot_rows = [r for r in conn.execute("SELECT * FROM trk_lots") if r[7] in need and r[7] not in ids]
    extra_links = [r for r in conn.execute("SELECT * FROM trk_links") if r[10] in need and r[11] in ("cut_from", "ran_on")]
    mk = {r[7] for r in extra_links if r[11] == "cut_from"}
    extra_links += [r for r in conn.execute("SELECT * FROM trk_links") if r[10] in mk and r[11] in ("made_from", "ran_on")]
    runs = {r[7] for r in extra_links if r[11] == "made_from"}
    extra_links += [r for r in conn.execute("SELECT * FROM trk_links") if r[10] in runs and r[11] == "collected_from"]
    extra_lots = [r for r in conn.execute("SELECT * FROM trk_lots") if r[7] in (mk | runs) or r in old_lot_rows]
    extra_ev = [r for r in conn.execute("SELECT * FROM trk_events") if r[9] in need and r[7] in ("run_start", "run_end", "stock_in")]
    have = {t: {r[0] for r in week[t]} for t in tabs}
    for t, extra in (("trk_lots", extra_lots), ("trk_links", extra_links), ("trk_events", extra_ev)):
        for r in extra:
            if r[0] not in have[t]:
                week[t].append(r)
                have[t].add(r[0])
        week[t].sort(key=lambda r: r[0])
    in_week_ids = {r[7] for r in week["trk_lots"] if r[8] == "pack_lot"}
    older = sorted(l["id"] for l in W.lots if l["id"] not in in_week_ids and l["day"] < -7)
    out = {
        "meta": {"alarm": W.alarm, "seed": W.seed, "week": [WEEK0, END], "history_days": W.days,
                 "note": "Layer 2 (trk_*) of records.sqlite for Day -7 to Day +5, synthetic. Columns of each table are in "
                         "tables[name].cols; a column listed in tables[name].dicts holds an index into that list (null stays null). "
                         "Rows not recorded in the week are only the make-lots, tanker runs and farms behind the week's lots.",
                 "rows": {t: len(week[t]) for t in tabs}},
        "older_lots": older,
        "tables": {},
    }
    for t in tabs:
        c = cols(t)
        data = [list(r) for r in week[t]]
        # text columns with few distinct values hold an index into dicts[column]; null stays null
        dicts = {}
        for ci, name in enumerate(c):
            if name == "row_id":
                continue
            vals = {r[ci] for r in data if isinstance(r[ci], str)}
            if len(vals) > 1 and len(vals) <= len(data) // 2:
                lst = sorted(vals)
                ix = {v: i for i, v in enumerate(lst)}
                dicts[name] = lst
                for r in data:
                    if r[ci] is not None:
                        r[ci] = ix[r[ci]]
        out["tables"][t] = {"cols": c, "dicts": dicts, "rows": data}
    out["dictionary"] = [list(r) for r in conn.execute("SELECT * FROM trk_dictionary")]
    text = "window.TRACKING = " + json.dumps(out, separators=(",", ":"), ensure_ascii=False) + ";\n"
    import time
    for i in range(40):            # the file can be held for a moment by another process on this machine (Errno 22 on open)
        try:
            with open(path, "w", encoding="utf8", newline="\n") as f:
                f.write(text)
            break
        except OSError:
            if i == 39:
                raise
            time.sleep(0.5)


# ---------------------------------------------------------------------------------------------------------------
# checks
class Checks:
    def __init__(self):
        self.fail = 0

    def line(self, name, ok, msg=""):
        print("%-4s %s%s" % ("OK" if ok else "FAIL", name, (": " + msg) if msg else ""))
        if not ok:
            self.fail += 1
        return ok


def one(conn, sql, p=()):
    r = conn.execute(sql, p).fetchone()
    return r[0] if r else None


def run_checks(days, alarms):
    ck = Checks()
    tmp = tempfile.mkdtemp(prefix="gen_records_")
    built = {}
    try:
        sim_hash0 = hashlib.sha256(SIM_JS.read_bytes()).hexdigest()
        for alarm in alarms:
            f = ALARMS[alarm]["file"]
            print("== alarm %s world: %s" % (alarm, f))
            p1, p2 = os.path.join(tmp, alarm, "a", f), os.path.join(tmp, alarm, "b", f)
            c1, W = build_db(p1, days, alarm)
            c2, _ = build_db(p2, days, alarm)
            h1, h2 = content_hash(c1), content_hash(c2)
            ck.line("9  build twice, same content hash of all rows", h1 == h2, h1[:16])
            c2.close()
            conn = c1
            ck.line("0  the lot generator reproduces the simulator's own lots", not W.regen_mismatch,
                    "%d lots compared, %d mismatches" % (sum(1 for l in W.tl_lots if l["day"] < 2), len(W.regen_mismatch)))
            t1_checks(ck, conn, W)
            t2_checks(ck, conn, W)
            worked_checks(ck, conn, W)
            asof_checks(ck, conn, W)
            evidence_checks(ck, conn, W)
            qms_checks(ck, conn, W)
            part2_checks(ck, conn, W)
            built[alarm] = (conn, W)
        print("== both worlds")
        if "A" in built and "C" in built:
            two_world_checks(ck, built["A"], built["C"])
        else:
            print("SKIP 13 the two worlds differ only in the alarm and what follows from it: needs both worlds (run without --alarm)")
        # 10: gen_sim.py --check
        p = subprocess.run([sys.executable, str(GEN_SIM), "--check"], capture_output=True, text=True, cwd=str(ROOT),
                           env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        sim_hash1 = hashlib.sha256(SIM_JS.read_bytes()).hexdigest()
        ck.line("10 gen_sim.py --check exits 0 and sim-events.js is byte-identical", p.returncode == 0 and sim_hash0 == sim_hash1,
                "exit %d, sha256 %s" % (p.returncode, sim_hash1[:16]))
    finally:
        for conn, _ in built.values():
            conn.close()
        shutil.rmtree(tmp, ignore_errors=True)
    return ck.fail


def two_world_checks(ck, AW, CW):
    """13: alarms A and C are two worlds over one routine base. Every layer 1 row fully recorded before the alarm is the
    same in both files (lab reports: before 2026-11-03T08:00, when the first report differs), with two stated exceptions:
    world C also holds the make orders of the cheese that only its timeline packs (its hall B lots after the alarm; the
    cheese was made weeks before, so it exists in both worlds, but alarm A's file holds only cheese its own lots use), and
    therefore MES order numbers from the first of those make orders on are higher in C. Then the alarm results swap."""
    ca, WA = AW
    cc, WC = CW
    alarm_t = ALARMS["C"]["t_v1"]
    cut = {t: alarm_t for t in L1}
    cut["lims_results"] = "2026-11-03T08:00"
    # records part 2: both worlds hold every make-lot of every day (no extra make orders in C), so order numbers agree too
    extra = WC.make_extra
    assert not extra and not WA.make_extra
    first_extra = WC.END + 1
    probs, n_rows, n_extra, n_ord = [], 0, 0, 0
    key_of = {"mes_make_orders": "make_lot_id", "mes_pasteurisation": "make_lot_id"}
    for t in L1:
        recs = REC_COLS[t]
        w = " AND ".join("COALESCE(%s,'9999') < ?" % r for r in recs)
        cols = [r[1] for r in ca.execute("PRAGMA table_info(%s)" % t)]
        kc = key_of.get(t)
        ksql = kc if kc else SRC_ID[t]
        sql = "SELECT %s, * FROM %s WHERE %s" % (ksql, t, w)
        pa = tuple(cut[t] for _ in recs)
        RA = {r[0]: dict(zip(cols, r[1:])) for r in ca.execute(sql, pa)}
        RC = {r[0]: dict(zip(cols, r[1:])) for r in cc.execute(sql, pa)}
        n_rows += len(RA)
        if set(RA) - set(RC):
            probs.append("%s: %d rows of A missing in C" % (t, len(set(RA) - set(RC))))
        for k in set(RA) & set(RC):
            a, c = dict(RA[k]), dict(RC[k])
            if "order_no" in a and a["order_no"] != c["order_no"]:
                n_ord += 1
                if a["t_start"] < m2iso(first_extra):
                    probs.append("%s %s: order number differs before the first extra make order" % (t, k))
                a.pop("order_no"), c.pop("order_no")
            if a != c:
                probs.append("%s %s differs" % (t, k))
        only_c = set(RC) - set(RA)
        runs_x = set()
        for k in only_c:
            r = RC[k]
            if t in ("mes_make_orders", "mes_pasteurisation"):
                ok = r["make_lot_id"] in extra
            elif t == "mes_consumption":
                ok = r["lot_id"] in extra and r["input_type"] == "tanker_run"
            elif t == "mc_tanker_runs":
                ok = r["run_id"] in runs_x
            elif t == "mc_farm_pickups":
                ok = r["run_id"] in runs_x
            else:
                ok = False
            n_extra += 1
            if not ok:
                probs.append("%s %s only in C" % (t, k))
    ck.line("13a one routine base: %d layer 1 rows of A recorded before the alarm (lab reports: before 2026-11-03T08:00) are in C and the same in "
            "every column, MES order numbers included (%d differ); C holds no row recorded before the alarm that A lacks (%d)"
            % (n_rows, n_ord, n_extra), not probs and n_ord == 0 and n_extra == 0, "; ".join(probs[:4]))
    # the alarm results swap: the same two samples, with the other result in each world
    swab, prod = WA.keyed[ALARMS["A"]["positive"]]["sample_id"], WC.keyed[ALARMS["C"]["positive"]]["sample_id"]
    res = lambda c, s: [r for r in c.execute("SELECT version, stage, result, t_issued FROM lims_results WHERE sample_id=? ORDER BY version", (s,))]
    ok = (WA.keyed[ALARMS["C"]["positive"]]["sample_id"] == prod and WC.keyed[ALARMS["A"]["positive"]]["sample_id"] == swab
          and [r[2] for r in res(ca, swab)] == ["detected", "detected"] and [r[2] for r in res(cc, prod)] == ["detected", "detected"]
          and [r[1:] for r in res(ca, prod)] == [("screen", "not_detected", add_min(WA.keyed[ALARMS["C"]["positive"]]["t_taken"], 48 * 60))]
          and [r[1:] for r in res(cc, swab)] == [("screen", "not_detected", "2026-11-03T08:00")])
    ck.line("13b the alarm results swap: %s (slicer 3 blade) is the alarm in A and an ordinary negative in C (2026-11-03T08:00); %s (product of L263051A) "
            "is the alarm in C and an ordinary negative in A (48 hours after sampling)" % (swab, prod), ok, "A %s %s; C %s %s" % (res(ca, swab), res(ca, prod), res(cc, swab), res(cc, prod)))
    # what follows from the alarm: holds of the stopped hall, the swabs at the alarm, the timeline's trucks
    hold_h = {w.alarm: {r[0] for r in c.execute("SELECT DISTINCT r.hall FROM erp_stock_status s JOIN mes_pack_runs r USING (lot_id)")} for c, w in (AW, CW)}
    at_eq = {w.alarm: sorted({r[0] for r in c.execute("SELECT equipment_id FROM lims_samples WHERE context='at_alarm'")}) for c, w in (AW, CW)}
    tr = {w.alarm: {r[0] for r in c.execute("SELECT truck_id FROM erp_deliveries")} for c, w in (AW, CW)}
    st = WC.sim["scenarioTrucks"]["C"]
    hist = {t["id"] for t in WA.hist_trucks if t["depart"] <= WA.END}
    want_A = hist | {t["id"] for t in WA.sim["trucks"] if t["depart"] <= WA.END}
    want_C = hist | {t["id"] for t in WC.sim["trucks"] if t["id"] not in set(st["drop"]) and t["depart"] <= WC.END} | \
        {t["id"] for t in st["trucks"] if t["depart"] <= WC.END}
    ok = (hold_h == {"A": {"B"}, "C": {"A"}} and at_eq["A"] == ["GR-5", "HALL-B", "LN-3", "LN-4", "LN-5", "SL-3", "SL-4"]
          and at_eq["C"] == ["HALL-A", "LN-1", "LN-2", "SL-1", "SL-2"] and tr["A"] == want_A and tr["C"] == want_C)
    ck.line("13c what follows from the alarm: holds in hall B (A) and hall A (C); swabs at the alarm on the stopped hall's machines; deliveries follow "
            "each timeline (%d trucks of A not in C, %d trucks of C not in A)" % (len(tr["A"] - tr["C"]), len(tr["C"] - tr["A"])), ok,
            "%s %s" % (hold_h, at_eq))
    # the routine findings are history, before the alarm: the same in both worlds (sample, report, re-clean, re-swab)
    def fsig(c):
        return [(f["sample_id"], f["equipment_id"], f["site"], f["t_taken"], f["report_id"], f["t_issued"],
                 tuple((x["clean_id"], x["t_start"], x["t_end"], x["reason"]) for x in f["recleans"]),
                 tuple((x["sample_id"], x["t_taken"], x["report_id"], x["lm"], x["spp"], x["t_issued"]) for x in f["reswabs"])) for f in findings_of(c)]
    fa, fc = fsig(ca), fsig(cc)
    ck.line("13d the %d routine findings, their re-cleans and re-swabs are the same in both worlds" % len(fa), fa == fc and len(fa) >= 3,
            "A %s; C %s" % (fa[:1], fc[:1]))
    # 13e (records part 2): the cheese was made weeks before either alarm, so the make records and the milk are the same in full
    same = {}
    for t in ("mes_make_orders", "mes_pasteurisation", "cip_cycles", "mc_tanker_runs", "mc_farm_pickups", "mc_intake_tests"):
        cols = [r[1] for r in ca.execute("PRAGMA table_info(%s)" % t) if r[1] != "order_no"]
        sql = "SELECT %s FROM %s ORDER BY %s" % (",".join(cols), t, SRC_ID[t])
        same[t] = [tuple(r) for r in ca.execute(sql)] == [tuple(r) for r in cc.execute(sql)]
    ck.line("13e make orders, pasteuriser records, vat washes, tanker runs, farm pickups and intake tests are the same in both worlds, row for row, "
            "except the shared MES order number after the alarm (%d make orders)" % one(ca, "SELECT COUNT(*) FROM mes_make_orders"), all(same.values()), str(same))


def words(s):
    return set(re.findall(r"[a-z]+", str(s).lower()))


def t1_checks(ck, conn, W):
    END = W.END_ISO
    # 1: every trk row points to one layer 1 row, and its values are in that row
    keysets = {t: {r[0] for r in conn.execute("SELECT %s FROM %s" % (SRC_ID[t], t))} for t in L1}
    bad, badv, bad_t = 0, 0, 0
    L1ROW = {}
    for t in L1:
        cols = [r[1] for r in conn.execute("PRAGMA table_info(%s)" % t)]
        L1ROW[t] = (cols, {r[0]: r[1:] for r in conn.execute("SELECT %s, * FROM %s" % (SRC_ID[t], t))})
    idcols = {"trk_lots": ["lot_id", "product", "qty"], "trk_links": ["from_id", "to_id", "qty"],
              "trk_events": ["subject_id", "location_id", "qty", "ref_id"],
              "trk_evidence": ["subject_id", "value", "stage", "report_id", "version", "linked_record"],
              "trk_deliveries": ["delivery_id", "truck_id", "customer_gln", "lot_id", "packs", "t_depart", "t_eta"]}
    free_values = {"opened", "closed", "present", "visual_and_surface_hygiene_test_pass", "visual_pre_start_check_pass"}
    samples = L1ROW["lims_samples"][1]
    scols = L1ROW["lims_samples"][0]
    pcode_l1 = {r[0]: r[1] for r in conn.execute("SELECT lot_id, product_code FROM mes_pack_runs")}
    for t, cols in L2.items():
        names = ["row_id"] + COMMON_COLS + cols
        for r in conn.execute("SELECT * FROM %s" % t):
            d = dict(zip(names, r))
            st, sid = d["source_table"], d["source_record_id"]
            if st not in keysets or sid not in keysets[st]:
                bad += 1
                continue
            lc, lr = L1ROW[st]
            row = dict(zip(lc, lr[sid][:len(lc)]))
            vals = {str(v) for v in row.values() if v is not None}
            nums = set()
            for v in row.values():
                try:
                    nums.add(float(v))
                except (TypeError, ValueError):
                    pass
            if st == "lims_results":
                srow = dict(zip(scols, samples[row["sample_id"]][:len(scols)]))
                vals |= {str(v) for v in srow.values() if v is not None}
                vals.add("None")
            if st == "erp_delivery_lines":
                drow = dict(zip(*[[x[1] for x in conn.execute("PRAGMA table_info(erp_deliveries)")],
                                  conn.execute("SELECT * FROM erp_deliveries WHERE delivery_id=?", (row["delivery_id"],)).fetchone()]))
                vals |= {str(v) for v in drow.values() if v is not None}
                vals |= {one(conn, "SELECT channel FROM erp_customers WHERE customer_gln=?", (drow["customer_gln"],))}
                extra_times = {v for k, v in drow.items() if k.startswith("t_") and v}
            if st == "wms_pallets":
                vals.add(pcode_l1[row["lot_id"]])
            for c in idcols[t]:
                v = d[c]
                if v is None:
                    continue
                if c in ("qty", "packs", "version"):
                    ok_ = float(v) in nums
                elif c == "value":
                    ok_ = str(v) in vals or v in free_values
                elif c == "linked_record":
                    ok_ = str(v) in vals
                else:
                    ok_ = str(v) in vals
                if not ok_:
                    badv += 1
                    if badv < 4:
                        print("     value not in layer 1:", t, c, v, st, sid)
            times = {row[c] for c in lc if c.startswith("t_") and row[c]}
            if st == "erp_delivery_lines":
                times |= extra_times
            for c in ("t_event", "t_recorded", "t_depart", "t_eta"):
                v = d.get(c)
                if v is not None and v not in times and not (st == "lims_results" and v in {samples[row["sample_id"]][scols.index("t_taken")]}):
                    bad_t += 1
                    if bad_t < 4:
                        print("     time not in layer 1:", t, c, v, st, sid)
    ck.line("1  every trk row points to one layer 1 row; no trk value absent from layer 1", bad == 0 and badv == 0 and bad_t == 0,
            "%d dangling, %d values absent, %d times absent" % (bad, badv, bad_t))
    # 2: recorded time never before the source's recorded time; start rows hold no end value
    viol = 0
    for t, cols in L2.items():
        names = ["row_id"] + COMMON_COLS + cols
        for r in conn.execute("SELECT * FROM %s" % t):
            d = dict(zip(names, r))
            st, sid = d["source_table"], d["source_record_id"]
            lc, lr = L1ROW[st]
            row = dict(zip(lc, lr[sid][:len(lc)]))
            recs = [row[c] for c in REC_COLS[st] if row.get(c)]
            if d["t_recorded"] not in recs or d["t_recorded"] < min(recs) or d["t_recorded"] > END:
                viol += 1
            if d.get("event_type") in ("run_start",) and d["qty"] is not None:
                viol += 1
            if t == "trk_events" and d["status"] == "started" and d["qty"] is not None:
                viol += 1
    # the pre-start check is recorded at 05:45, not at 00:10
    pre = one(conn, "SELECT t_recorded FROM trk_evidence WHERE kind='cleaning_check' AND source_record_id='CIP-26301-SL3-1'")
    ck.line("2  no trk row recorded before its source, no future value", viol == 0 and pre == "2026-10-29T05:45",
            "%d violations; pre-start check recorded %s" % (viol, pre))
    # 4: no branch in a superseding chain
    br = one(conn, "SELECT COUNT(*) FROM (SELECT source_table, supersedes FROM trk_evidence WHERE supersedes IS NOT NULL "
                   "GROUP BY 1,2 HAVING COUNT(*) > 1)")
    ck.line("4  superseding chain has no branch (as_of hiding is tested below)", br == 0, "%d branches" % br)
    # 5: no scope labels in any column name or value, any table
    hits = []
    for t in [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]:
        cols = [r[1] for r in conn.execute("PRAGMA table_info(%s)" % t)]
        for c in cols:
            if words(c.replace("_", " ")) & FORBIDDEN:
                hits.append((t, c))
        for r in conn.execute("SELECT * FROM %s" % t):
            for v in r:
                if isinstance(v, str) and words(v.replace("_", " ")) & FORBIDDEN:
                    hits.append((t, v))
                    break
    ck.line("5  no column or value says affected, uncertain, suspect or clear (all tables)", not hits, "%d hits %s" % (len(hits), hits[:3]))
    # 6: the last event of every delivery is delivered; nothing for shelved, sold, used
    n_bad = 0
    ev_by = {}
    for r in conn.execute("SELECT subject_id, event_type, t_recorded FROM trk_events WHERE subject_type='delivery' ORDER BY t_recorded, row_id"):
        ev_by.setdefault(r[0], []).append(r[1])
    for did, evs in ev_by.items():
        if "delivered" in evs and evs[-1] != "delivered":
            n_bad += 1
        if evs[0] != "despatched":
            n_bad += 1
    n_nodel = one(conn, "SELECT COUNT(*) FROM erp_deliveries WHERE t_delivered IS NOT NULL AND delivery_id NOT IN "
                        "(SELECT subject_id FROM trk_events WHERE event_type='delivered')")
    n_forb = one(conn, "SELECT COUNT(*) FROM trk_events WHERE event_type IN ('shelved','sold','used')")
    n_inflight = one(conn, "SELECT COUNT(*) FROM erp_deliveries WHERE t_delivered IS NULL")
    ck.line("6  last event of every delivery is delivered; no shelved, sold or used", n_bad == 0 and n_nodel == 0 and n_forb == 0,
            "%d deliveries, %d still on the road at the end of the data (last event so far: despatched)" % (len(ev_by), n_inflight))
    # 7: L263053A
    q = conn.execute("SELECT SUM(packs), COUNT(*) FROM erp_delivery_lines WHERE lot_id='L263053A'").fetchone()
    pal = conn.execute("SELECT COUNT(*), SUM(packs) FROM wms_pallets WHERE lot_id='L263053A'").fetchone()
    per_truck = conn.execute("SELECT d.truck_id, l.packs, (SELECT SUM(p.packs) FROM wms_pallets p WHERE p.lot_id=l.lot_id AND p.truck_id=d.truck_id) "
                             "FROM erp_delivery_lines l JOIN erp_deliveries d USING (delivery_id) WHERE l.lot_id='L263053A'").fetchall()
    ok7 = q == (32760, 5) and pal == (30, 32760) and all(a == b for _, a, b in per_truck)
    loads = conn.execute("SELECT m.lot_id, m.to_loc, m.qty, (SELECT SUM(p.packs) FROM wms_pallets p WHERE p.lot_id=m.lot_id AND p.truck_id=m.to_loc) "
                         "FROM wms_stock_moves m WHERE move_type='load'").fetchall()
    badl = sum(1 for _, _, a, b in loads if a != b)
    nl = one(conn, "SELECT COUNT(*) FROM (SELECT lot_id, truck_id FROM wms_pallets GROUP BY 1,2)")
    ok7 = ok7 and badl == 0 and nl == len(loads)
    ck.line("7  L263053A: 5 deliveries = 32,760 packs, 30 pallets, pallets = delivery lines; load moves = pallet rows (all lots)", ok7,
            "deliveries %s, pallets %s, %d load moves, %d mismatches" % (q, pal, len(loads), badl))


def t2_checks(ck, conn, W):
    END = W.END_ISO
    # 11: results, samples, programme
    nres = one(conn, "SELECT COUNT(*) FROM lims_results")
    nev = one(conn, "SELECT COUNT(*) FROM trk_evidence WHERE kind IN ('swab_result','product_result')")
    nsam = one(conn, "SELECT COUNT(*) FROM lims_samples")
    nev_s = one(conn, "SELECT COUNT(*) FROM trk_events WHERE event_type='sample_taken'")
    nsub = one(conn, "SELECT COUNT(*) FROM lims_submissions")
    nev_u = one(conn, "SELECT COUNT(*) FROM trk_events WHERE event_type='sample_sent'")
    nodue = conn.execute("SELECT sample_id FROM lims_samples WHERE sample_id NOT IN (SELECT sample_id FROM lims_results)").fetchall()
    late = [s for (s,) in nodue if W.expected_issue[s] <= END]
    prod_ok = one(conn, "SELECT COUNT(*) FROM lims_samples WHERE sample_type='product' AND (lot_id IS NULL OR equipment_id IS NOT NULL)") == 0
    chk_ok = one(conn, "SELECT COUNT(*) FROM lims_samples WHERE programme='check_after_clean' AND linked_cleaning_id IS NULL") == 0
    pos = one(conn, "SELECT COUNT(*) FROM trk_evidence WHERE value='detected'")
    spp_in_detail = one(conn, "SELECT COUNT(*) FROM trk_evidence WHERE kind='swab_result' AND json_extract(detail,'$.listeria_spp') IS NULL") == 0
    spp_cols = one(conn, "SELECT COUNT(*) FROM lims_results r JOIN lims_samples s USING (sample_id) WHERE (s.sample_type='product') != (r.listeria_spp IS NULL)") == 0
    ck.line("11 every result copied (positive or not), with Listeria spp. in the detail; samples have a result or are waiting; product sample: "
            "lot set, equipment NULL; every verification swab has a cleaning id",
            nres == nev and nsam == nev_s and nsub == nev_u and not late and prod_ok and chk_ok and spp_in_detail and spp_cols,
            "%d samples, %d results (%d detected rows), %d waiting at the end of the data" % (nsam, nres, pos, len(nodue)))
    # 12: programme counts
    probs = []
    cleans = conn.execute("SELECT clean_id, equipment_id, t_start, t_end FROM cip_manual_cleans WHERE clean_type='deep' ORDER BY equipment_id, t_start").fetchall()
    by_eq = {}
    for cid, eq, ts, te in cleans:
        by_eq.setdefault(eq, []).append(date.fromisoformat(ts[:10]))
    if sorted(by_eq) != ["GR-5", "SL-1", "SL-2", "SL-3", "SL-4"]:
        probs.append("deep cleans on %s" % sorted(by_eq))
    for eq, ds in by_eq.items():
        if any((b - a).days != 7 for a, b in zip(ds, ds[1:])):
            probs.append("%s deep cleans not weekly" % eq)
    for cid, eq, ts, te in cleans:
        v = date.fromisoformat(te[:10])
        n_ver = one(conn, "SELECT COUNT(*) FROM lims_samples WHERE linked_cleaning_id=? AND substr(t_taken,1,10)=?", (cid, v.isoformat()))
        rt = (v + timedelta(days=3)).isoformat()
        n_rtn = one(conn, "SELECT COUNT(*) FROM lims_samples WHERE programme='routine' AND zone=1 AND equipment_id=? AND substr(t_taken,1,10)=?", (eq, rt))
        if n_ver != 3 or (n_rtn != 3 and rt < "2026-11-06"):
            probs.append("%s: %d verification, %d routine swabs" % (cid, n_ver, n_rtn))
    # zone 2 and zone 3 per full calendar week (Monday to Sunday) of the history, up to Day 0
    mon0 = cdate(W.first_hist)
    mon0 += timedelta(days=(7 - mon0.weekday()) % 7)
    wk, wk_ok = mon0, True
    while wk + timedelta(days=6) <= cdate(0):
        a, b = wk.isoformat(), (wk + timedelta(days=6)).isoformat()
        for ln in range(1, 6):
            n = one(conn, "SELECT COUNT(*) FROM lims_samples WHERE programme='routine' AND zone=2 AND equipment_id=? AND substr(t_taken,1,10) BETWEEN ? AND ?", ("LN-%d" % ln, a, b))
            if n != 2:
                wk_ok = False
                probs.append("LN-%d week %s: %d zone 2 swabs" % (ln, a, n))
        n3 = one(conn, "SELECT COUNT(*) FROM lims_samples WHERE programme='routine' AND zone=3 AND substr(t_taken,1,10) BETWEEN ? AND ?", (a, b))
        if n3 != 8:
            probs.append("week %s: %d zone 3 swabs" % (a, n3))
        wk += timedelta(days=7)
    perline = {}
    for lot_id, in conn.execute("SELECT lot_id FROM lims_samples WHERE sample_type='product'"):
        perline[lot_id] = perline.get(lot_id, 0) + 1
    if any(v != 1 for v in perline.values()):
        probs.append("a lot has several product tests")
    expect_lots = [l["id"] for l in W.lots if l["shift"] == "A" and l["day"] >= W.first_hist and
                   add_min(m2iso(l["start"]), 90 + 20) <= END]
    missing = [x for x in expect_lots if x not in perline]
    per_day_ok = True
    for day in range(W.first_hist, 6):
        ids = [lot_code(day, ln, "A") for ln in range(1, 6) if lot_code(day, ln, "A") in W.lot]
        got = [i for i in ids if i in perline]
        if day <= 4 and len(got) != len(ids):
            per_day_ok = False
    nchk = one(conn, "SELECT COUNT(*) FROM lims_samples WHERE programme='check_after_clean'")
    ncl = one(conn, "SELECT COUNT(*) FROM cip_manual_cleans WHERE clean_type='deep' AND t_recorded_end <= ?", (END,))
    sim_week_cleans = one(conn, "SELECT COUNT(*) FROM cip_manual_cleans WHERE clean_type='deep' AND t_start >= ? AND equipment_id LIKE 'SL-%'", (WEEK0,))
    # the gap helper: a machine and period without a result returns the gap, never a clean
    gap_eq = ALARMS[W.alarm]["slicer"]
    gaps = coverage_gaps(conn, gap_eq, "2026-11-03", "2026-11-06", "2026-11-06T18:00")
    gap_ok = gaps == ["2026-11-04", "2026-11-05", "2026-11-06"]    # 2026-11-03 holds the new swabs, back on 2026-11-05
    ck.line("12 programme: one deep clean a week per slicer and the grater, 3 verification swabs and 3 routine swabs per clean, 2 zone 2 "
            "swabs per line and 8 drain swabs per week, one product test per line per day; gaps returned as gaps",
            not probs and not missing and per_day_ok and sim_week_cleans == 4 and gap_ok,
            "%s%d verification swabs for %d deep cleans (4 slicer cleans in the simulator week); product tests %d; zone 1 routine %d; "
            "zone 2 %d; zone 3 %d; %s gaps %s" % (
                ("; ".join(probs[:4]) + "; ") if probs else "", nchk, ncl, len(perline),
                one(conn, "SELECT COUNT(*) FROM lims_samples WHERE programme='routine' AND zone=1"),
                one(conn, "SELECT COUNT(*) FROM lims_samples WHERE programme='routine' AND zone=2"),
                one(conn, "SELECT COUNT(*) FROM lims_samples WHERE programme='routine' AND zone=3"), gap_eq, gaps))
    # 14: three sites per zone 1 sampling
    sets = conn.execute("SELECT equipment_id, substr(t_taken,1,10), programme, context, COUNT(*), COUNT(DISTINCT site), group_concat(site, '|') "
                        "FROM lims_samples WHERE zone=1 GROUP BY 1,2,3,4").fetchall()
    bad14 = []
    for eq, d, prog, ctx, n, nd, sites in sets:
        want = set(ZONE1_SITES[eq[:2]])
        if n != 3 or nd != 3 or set(sites.split("|")) != want:
            bad14.append((eq, d, prog, sites))
    ck.line("14 every zone 1 sampling takes three sites (blade or drum, infeed belt, outfeed chute)", not bad14 and len(sets) > 0,
            "%d samplings, %d with other than three sites %s" % (len(sets), len(bad14), bad14[:2]))
    # 15: every verification swab is linked to a deep clean, on the first production day after it
    bad15 = []
    for sid, eq, cid, tt in conn.execute("SELECT sample_id, equipment_id, linked_cleaning_id, t_taken FROM lims_samples WHERE programme='check_after_clean'"):
        c = conn.execute("SELECT equipment_id, clean_type, t_end, pre_start_check FROM cip_manual_cleans WHERE clean_id=?", (cid,)).fetchone()
        if not c or c[0] != eq or c[1] != "deep" or tt[:10] != c[2][:10] or tt <= c[2] or c[3] != "visual and surface hygiene test: pass":
            bad15.append(sid)
    other_linked = one(conn, "SELECT COUNT(*) FROM lims_samples WHERE programme!='check_after_clean' AND linked_cleaning_id IS NOT NULL")
    ck.line("15 every verification swab is linked to a deep clean of its machine (pre-start check passed), taken the day it ends", not bad15 and other_linked == 0,
            "%d verification swabs, %d not matching, %d other samples with a link" % (nchk, len(bad15), other_linked))
    # 16: no routine or verification zone 1 sample earlier than three hours into its run
    bad16 = conn.execute("SELECT s.sample_id FROM lims_samples s LEFT JOIN mes_pack_runs r ON r.lot_id = s.lot_id WHERE s.zone=1 AND s.programme IN "
                         "('routine','check_after_clean') AND (r.t_start IS NULL OR s.t_taken < strftime('%Y-%m-%dT%H:%M', datetime(r.t_start, '+180 minutes')) "
                         "OR s.t_taken > r.t_end)").fetchall()
    n16 = one(conn, "SELECT COUNT(*) FROM lims_samples WHERE zone=1 AND programme IN ('routine','check_after_clean')")
    ck.line("16 no zone 1 routine or verification sample is taken earlier than three hours into its run", not bad16,
            "%d samples, %d too early" % (n16, len(bad16)))
    # 17: no maintenance job overlaps a run on its line (or a make-lot on its vat); none on a slicer
    bad17 = []
    for wo, eq, to, tc in conn.execute("SELECT wo_no, equipment_id, t_opened, COALESCE(t_closed, '9999') FROM cmms_work_orders"):
        if eq.startswith("SL-") or eq.startswith("GR-"):
            bad17.append((wo, eq))
        elif eq.startswith("LN-"):
            if conn.execute("SELECT 1 FROM mes_pack_runs WHERE line_id=? AND t_start < ? AND COALESCE(t_end, '9999') > ?", (eq, tc, to)).fetchone():
                bad17.append((wo, eq))
        elif eq.startswith("VAT-"):
            if conn.execute("SELECT 1 FROM mes_make_orders WHERE vat_id=? AND t_start < ? AND COALESCE(t_end, '9999') > ?", (eq, tc, to)).fetchone():
                bad17.append((wo, eq))
    n17 = one(conn, "SELECT COUNT(*) FROM cmms_work_orders")
    first_job = one(conn, "SELECT MIN(substr(t_opened,12,5)) FROM cmms_work_orders")
    ck.line("17 no maintenance job overlaps a run on its line or vat, none on a slicer, all start after the last shift", not bad17 and first_job >= "22:45",
            "%d jobs, %d overlaps %s, earliest start of day %s" % (n17, len(bad17), bad17[:2], first_job))
    # 18: ids of each kind rise with time, no exceptions
    def rising(sql, label):
        rows = conn.execute(sql).fetchall()
        ids = [r[0] for r in rows]
        tt = [r[1] for r in rows]
        bad = sum(1 for a, b in zip(tt, tt[1:]) if b < a)
        return label, len(rows), bad, len(set(ids)) == len(ids)
    kinds = [rising("SELECT sample_id, t_taken FROM lims_samples ORDER BY sample_id", "samples"),
             rising("SELECT submission_id, t_sent FROM lims_submissions ORDER BY submission_id", "submissions"),
             rising("SELECT report_id, t_issued FROM lims_results WHERE version=1 ORDER BY report_id", "reports"),
             rising("SELECT move_id, t_recorded FROM wms_stock_moves ORDER BY move_id", "moves"),
             rising("SELECT order_no, t_start FROM (SELECT order_no, t_start FROM mes_pack_runs UNION ALL SELECT order_no, t_start FROM mes_make_orders) ORDER BY order_no", "MES orders"),
             rising("SELECT wo_no, t_opened FROM cmms_work_orders ORDER BY wo_no", "work orders"),
             rising("SELECT status_id, t_effective FROM erp_stock_status ORDER BY status_id", "stock status rows"),
             rising("SELECT material_doc, t_effective FROM erp_stock_status ORDER BY material_doc", "material documents"),
             rising("SELECT status_id, t_effective FROM erp_batch_status ORDER BY status_id", "batch status rows"),
             rising("SELECT decision_id, t_signed FROM qms_decisions ORDER BY decision_id", "decisions"),
             rising("SELECT notice_id, t_sent FROM qms_notices ORDER BY notice_id", "notices"),
             rising("SELECT reply_id, t_received FROM qms_replies ORDER BY reply_id", "replies"),
             rising("SELECT action_id, t_opened FROM qms_actions ORDER BY action_id", "actions"),
             rising("SELECT nc_id, t_raised FROM qms_nonconformances ORDER BY nc_id", "non-conformances"),
             rising("SELECT line_id, t_recorded FROM qms_recall_lines ORDER BY line_id", "recall lines")]
    fmt = (one(conn, "SELECT COUNT(*) FROM lims_samples WHERE sample_id NOT GLOB 'S-26-[0-9][0-9][0-9][0-9]*'") == 0 and
           one(conn, "SELECT COUNT(*) FROM wms_stock_moves WHERE move_id NOT GLOB 'MV-26-[0-9][0-9][0-9][0-9]*'") == 0 and
           one(conn, "SELECT MIN(sample_id) FROM lims_samples") == "S-26-0001" and one(conn, "SELECT MIN(move_id) FROM wms_stock_moves") == "MV-26-0001")
    ck.line("18 ids of each kind rise with time with no exception, from 1 at the start of the history, 4 digits at least", all(b == 0 and u for _, _, b, u in kinds) and fmt,
            ", ".join("%s %d (%d out of order)" % (l, n, b) for l, n, b, _ in kinds))
    # 19: holds and releases of the alarm, against the scenario's own list of held lots (sim-events.js)
    al = ALARMS[W.alarm]
    sc = W.sim["scenarios"][al["scenario"]]
    t_rel = m2iso(max(m["t"] for m in sc["markers"] if m["type"] in ("lots_released", "scope_signed")))
    want_rel = sorted(l for l, v in sc["held"].items() if v == "released")
    rel = conn.execute("SELECT lot_id, packs, t_effective, t_recorded, status_id FROM erp_stock_status WHERE status='release' ORDER BY lot_id").fetchall()
    holds = conn.execute("SELECT lot_id, t_effective, t_recorded FROM erp_stock_status WHERE status='hold' ORDER BY lot_id").fetchall()
    ok19 = ([r[0] for r in rel] == want_rel and all(r[2] == r[3] == t_rel for r in rel)
            and [r[0] for r in holds] == sorted(sc["held"]) and all(r[1] == r[2] == m2iso(sc["alarmT"]) for r in holds))
    if W.alarm == "A":
        ok19 = ok19 and [(r[0], r[1]) for r in rel] == [("L263074A", 30800), ("L263074B", 840)]
    ck.line("19 %d hall %s hold rows at %s; release rows of %s at %s" % (len(sc["held"]), al["hall"], m2iso(sc["alarmT"]), " and ".join(want_rel), t_rel),
            ok19, str(rel))
    # 21: routine findings. Listeria spp. (not L. monocytogenes) only on 3 to 5 zone 3 swabs of the history, all of them closed
    # before FINDINGS_BEFORE: a re-clean of that drain after the report, then a re-swab of the same drain after the re-clean
    # that reads not detected for both. No stock row and no link refers to them; nothing else is positive except the alarm story
    fr = findings_of(conn)
    bad21 = []
    for f in fr:
        why = []
        if f["zone"] != 3 or f["programme"] != "routine" or not f["equipment_id"].startswith("HALL-") or not re.match(r"(drain|floor)", f["site"]):
            why.append("not a routine zone 3 drain or floor swab")
        if f["lm"] != "not_detected" or f["stage"] != "presumptive":
            why.append("L. monocytogenes %s, stage %s" % (f["lm"], f["stage"]))
        if len(f["recleans"]) != 1 or f["recleans"][0]["t_start"] <= f["t_issued"]:
            why.append("re-clean %s" % f["recleans"])
        elif len(f["reswabs"]) != 1 or f["reswabs"][0]["t_taken"] <= f["recleans"][0]["t_end"] or \
                (f["reswabs"][0]["lm"], f["reswabs"][0]["spp"]) != ("not_detected", "not_detected") or f["reswabs"][0]["priority"] != "urgent":
            why.append("re-swab %s" % f["reswabs"])
        last = max([f["t_issued"]] + [c["t_recorded_end"] for c in f["recleans"]] + [x["t_issued"] or "9999" for x in f["reswabs"]])
        if f["t_taken"] < m2iso(Tm(W.first_hist)) or last >= FINDINGS_BEFORE:
            why.append("outside the history before %s (last record %s)" % (FINDINGS_BEFORE, last))
        refs = [f["sample_id"], f["report_id"]] + [x["sample_id"] for x in f["reswabs"]] + [c["clean_id"] for c in f["recleans"]]
        like = lambda col: " OR ".join("%s LIKE ?" % col for _ in refs)
        pats = ["%%%s%%" % x for x in refs]
        if conn.execute("SELECT 1 FROM erp_stock_status WHERE " + like("reason"), pats).fetchone() or \
                conn.execute("SELECT 1 FROM trk_evidence WHERE kind='hold' AND (" + like("detail") + ")", pats).fetchone() or \
                conn.execute("SELECT 1 FROM trk_events WHERE event_type IN ('hold','release') AND (" + like("ref_id") + ")", pats).fetchone() or \
                conn.execute("SELECT 1 FROM trk_links WHERE from_id IN (%s) OR to_id IN (%s)" % (",".join("?" * len(refs)), ",".join("?" * len(refs))), refs + refs).fetchone():
            why.append("a stock row or a link refers to it")
        # as of: not visible before its report, visible (Listeria spp. detected, L. monocytogenes not detected) from it
        seen = lambda t: as_of(conn, "trk_evidence", t, "r.kind='swab_result' AND r.detail LIKE ?", ('%%"sample":"%s"%%' % f["sample_id"],))
        a, b = seen(add_min(f["t_issued"], -1)), seen(f["t_issued"])
        if a or len(b) != 1 or b[0]["value"] != "not_detected" or json.loads(b[0]["detail"])["listeria_spp"] != "detected":
            why.append("as of: %d rows before the report, %s at it" % (len(a), [(r["value"], r["detail"]) for r in b]))
        if why:
            bad21.append((f["sample_id"], why))
    n_fu = one(conn, "SELECT COUNT(*) FROM lims_samples WHERE programme='follow_up' AND context!='at_alarm'")
    halls = sorted({f["equipment_id"] for f in fr})
    # the alarm story's positives: the sample whose report is the alarm, and the swabs at the alarm that read detected
    al = ALARMS[W.alarm]
    story = sorted([W.keyed[al["positive"]]["sample_id"]] + [W.keyed["alm:%s:%s" % es]["sample_id"] for es in al["new_detected"]])
    pos_rows = conn.execute("SELECT DISTINCT s.sample_id, s.t_taken FROM lims_results r JOIN lims_samples s USING (sample_id) WHERE (r.listeria_spp='detected' OR r.result='detected') "
                            "AND s.sample_id NOT IN (SELECT sample_id FROM lims_results WHERE listeria_spp='detected' AND result='not_detected') ORDER BY 1").fetchall()
    other_pos = len([s for s, _ in pos_rows if s not in story])
    in_week = len([s for s, t in pos_rows if t >= WEEK0 and s not in story])
    other_pos += 0 if [s for s, _ in pos_rows if s in story] == story else 1
    ck.line("21 routine findings: Listeria spp. (not L. monocytogenes) on %d zone 3 drain swabs of the history (%s), each closed before %s by a re-clean "
            "of that drain after the report and a negative re-swab after the re-clean; not visible before its report; no stock row or link refers to "
            "them; every other result negative for both except the alarm story (%s)" % (len(fr), ", ".join(halls), FINDINGS_BEFORE, ", ".join(story)),
            not bad21 and 3 <= len(fr) <= 5 and halls == ["HALL-A", "HALL-B"] and n_fu == len(fr) and other_pos == 0 and in_week == 0,
            "%s; %d follow-ups outside the alarm, %d other positives, %d in the week; %s" % (
                "; ".join("%s %s %s (report %s %s; re-clean %s; re-swab %s)" % (f["t_taken"][:10], f["equipment_id"], f["site"], f["report_id"], f["t_issued"],
                          ",".join(c["clean_id"] for c in f["recleans"]), ",".join(x["sample_id"] for x in f["reswabs"])) for f in fr),
                n_fu, other_pos, in_week, bad21[:2]))
    pasteurisation_checks(ck, conn, W)


def findings_of(conn):
    """The routine findings of a records file (layer 1): every swab that reads Listeria spp. with L. monocytogenes not
    detected, with the re-clean of its site that names its report, and the follow-up swabs of that site taken after it
    (up to the next finding on that site)."""
    rf = conn.row_factory
    conn.row_factory = sqlite3.Row
    try:
        out = []
        for f in conn.execute("SELECT s.*, r.report_id, r.result AS lm, r.listeria_spp AS spp, r.stage, r.t_issued FROM lims_results r JOIN lims_samples s USING (sample_id) "
                              "WHERE r.listeria_spp='detected' AND r.result='not_detected' AND r.version=1 ORDER BY s.t_taken").fetchall():
            f = dict(f)
            f["recleans"] = [dict(x) for x in conn.execute(
                "SELECT * FROM cip_manual_cleans WHERE clean_type='re_clean' AND equipment_id=? AND site=? AND reason LIKE ? ORDER BY t_start",
                (f["equipment_id"], f["site"], "%report " + f["report_id"]))]
            nxt = conn.execute("SELECT MIN(s.t_taken) FROM lims_samples s JOIN lims_results r USING (sample_id) WHERE s.equipment_id=? AND s.site=? AND s.t_taken>? "
                               "AND r.listeria_spp='detected'", (f["equipment_id"], f["site"], f["t_taken"])).fetchone()[0] or "9999"
            f["reswabs"] = [dict(x) for x in conn.execute(
                "SELECT s.*, r.report_id, r.result AS lm, r.listeria_spp AS spp, r.t_issued, u.priority FROM lims_samples s LEFT JOIN lims_results r USING (sample_id) "
                "LEFT JOIN lims_submissions u USING (sample_id) WHERE s.programme='follow_up' AND s.equipment_id=? AND s.site=? AND s.t_taken>? AND s.t_taken<? "
                "AND s.context!='at_alarm' ORDER BY s.t_taken", (f["equipment_id"], f["site"], f["t_taken"], nxt))]
            out.append(f)
        return out
    finally:
        conn.row_factory = rf


def pasteurisation_checks(ck, conn, W):
    """P: every make-lot has exactly one pasteuriser record: passed, heating temperature and holding time within the HTST
    limits, no flow diversion, times in order with the make order (after the milk intake, the vat fill from the make start
    or at most PAST_MAX_WAIT minutes later, before the make ends), one vat at a time per pasteuriser; the synced rows
    trace back to it and are not visible before the run ends."""
    probs = []
    mo = {r[0]: r for r in conn.execute("SELECT make_lot_id, order_no, vat_id, kg, t_start, t_end FROM mes_make_orders")}
    pz = conn.execute("SELECT record_id, order_no, make_lot_id, pasteuriser_id, vat_id, litres, t_start, t_end, temp_min_c, temp_max_c, temp_limit_c, "
                      "hold_s, hold_limit_s, flow_diversions, result, checked_by_role, t_recorded_end FROM mes_pasteurisation").fetchall()
    per = {}
    for r in pz:
        per.setdefault(r[2], []).append(r)
    if set(per) != set(mo) or any(len(v) != 1 for v in per.values()):
        probs.append("%d make orders, %d with a record, %d with more than one" % (len(mo), len(per), sum(1 for v in per.values() if len(v) > 1)))
    unl = {r[0]: r[1] for r in conn.execute("SELECT x.lot_id, MAX(t.t_unload_end) FROM mes_consumption x JOIN mc_tanker_runs t ON t.run_id=x.input_lot_id "
                                            "WHERE x.input_type='tanker_run' GROUP BY 1")}
    lpk = W.A["upstream"]["litres_milk_per_kg_cheese"]
    for (rid, ono, mid, pid, vat, lit, ts, te, tmin, tmax, tlim, hold, hlim, div, res, chk, tre) in pz:
        m = mo.get(mid)
        if not m:
            continue
        if (ono, vat, lit) != (m[1], m[2], m[3] * lpk) or rid != "%s/%s" % (pid, ts):
            probs.append("%s: does not match make order %s" % (rid, m[1]))
        if res != "passed" or tmin is None or not (tlim == PAST_TEMP_LIMIT and tlim <= tmin <= tmax <= 74.0) or \
                not (hlim == PAST_HOLD_LIMIT and hold >= hlim) or div != 0 or chk != "process operator":
            probs.append("%s: %s %s-%s C, %s s, %s diversions" % (rid, res, tmin, tmax, hold, div))
        if not (unl.get(mid) and unl[mid] <= m[4] <= ts <= add_min(m[4], PAST_MAX_WAIT) and te and ts < te and (m[5] is None or te <= m[5]) and tre == te):
            probs.append("%s: times %s..%s against intake %s and make %s..%s" % (rid, ts, te, unl.get(mid), m[4], m[5]))
    by_p = {}
    for r in pz:
        by_p.setdefault(r[3], []).append((r[6], r[7]))
    for p, iv in by_p.items():
        iv.sort()
        if any(add_min(b0, PAST_CHANGE_MIN) > a1 for (a0, b0), (a1, b1) in zip(iv, iv[1:])):
            probs.append("%s takes two vats at once" % p)
    n_evd = one(conn, "SELECT COUNT(*) FROM trk_evidence WHERE kind='pasteurisation' AND source_table='mes_pasteurisation' AND value='passed' AND subject_type='lot' "
                      "AND subject_id IN (SELECT make_lot_id FROM mes_pasteurisation) AND source_record_id IN (SELECT record_id FROM mes_pasteurisation)")
    n_ev = one(conn, "SELECT COUNT(*) FROM trk_events WHERE event_type='pasteurisation' AND source_table='mes_pasteurisation' AND ref_id=source_record_id "
                     "AND source_record_id IN (SELECT record_id FROM mes_pasteurisation) AND subject_type='make_lot'")
    if n_evd != len(pz) or n_ev != 2 * len(pz):
        probs.append("synced: %d evidence rows, %d events for %d records" % (n_evd, n_ev, len(pz)))
    rid, te = conn.execute("SELECT record_id, t_end FROM mes_pasteurisation WHERE make_lot_id='M2609-14'").fetchone()
    vis = [len(as_of(conn, "trk_evidence", t, "r.kind='pasteurisation' AND r.source_record_id=?", (rid,))) for t in (add_min(te, -1), te)]
    if vis != [0, 1]:
        probs.append("as of: M2609-14 proof visible %s at end-1 and end" % vis)
    ck.line("P  every make-lot has exactly one pasteuriser record (%d records on %d pasteurisers), passed, %.1f C and %.0f s or more, no flow diversion; "
            "after the milk intake, the vat fill from the make start (waits up to %d min, longest %d), before the make ends; one vat at a time; "
            "synced as evidence and two events; not visible before the run ends" % (
                len(pz), len(by_p), PAST_TEMP_LIMIT, PAST_HOLD_LIMIT, PAST_MAX_WAIT,
                max((iso2m(r[6]) - iso2m(mo[r[2]][4]) for r in pz if r[2] in mo), default=0)), not probs, "; ".join(probs[:4]))

def coverage_gaps(conn, equipment, d0, d1, t):
    """Days of [d0, d1] on which a machine has no routine/check/follow-up result recorded by t (a gap is 'not known')."""
    have = {r[0] for r in conn.execute(
        "SELECT substr(e.t_event,1,10) FROM trk_evidence e WHERE e.kind='swab_result' AND e.subject_id=? AND e.t_recorded<=?"
        " AND substr(e.t_event,1,10) BETWEEN ? AND ?", (equipment, t, d0, d1))}
    out, d = [], date.fromisoformat(d0)
    while d <= date.fromisoformat(d1):
        if d.isoformat() not in have:
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def worked_checks(ck, conn, W):
    q = lambda sql, p=(): conn.execute(sql, p).fetchall()
    fails = []

    NEX = [0]

    def ex(name, got, want):
        NEX[0] += 1
        if got != want:
            fails.append("%s: got %r, want %r" % (name, got, want))

    IS_A = W.alarm == "A"
    # The rows below hold in both worlds (one routine base), unless marked. MES order numbers from 2026-09-23 on are
    # higher in alarm C's world: it also holds the make orders of the cheese its post-alarm hall B lots were cut from.
    r = q("SELECT order_no, product_code, line_id, hall, slicer_id, shift, t_start, t_end, packs, rate_per_h, pack_g, best_before, "
          "t_recorded_start, t_recorded_end FROM mes_pack_runs WHERE lot_id='L263053A'")[0]
    ex("pack run", r, ("4308", "0000001000016", "LN-3", "B", "SL-3", "A", "2026-11-01T06:05", "2026-11-01T14:00", 32760, 4140,
                       150, "2026-12-12", "2026-11-01T06:05", "2026-11-01T14:00"))
    ex("consumption", q("SELECT input_lot_id, input_type, qty_kg, t_scanned FROM mes_consumption WHERE lot_id='L263053A' ORDER BY 1"),
       [("M2609-14", "make_lot", None, "2026-11-01T06:05"), ("M2609-15", "make_lot", None, "2026-11-01T06:05"),
        ("M2609-16", "make_lot", None, "2026-11-01T06:05")])
    ex("L263053A stops", q("SELECT * FROM mes_stops WHERE lot_id='L263053A'"), [])
    ex("L263073A stops", q("SELECT stop_id, line_id, t_start, t_end FROM mes_stops WHERE lot_id='L263073A' ORDER BY 1"),
       [("L263073A/1", "LN-3", "2026-11-03T08:25", "2026-11-03T08:33"), ("L263073A/2", "LN-3", "2026-11-03T12:47", "2026-11-03T13:03")])
    ex("make-lot M2609-14", q("SELECT order_no, vat_id, kg, t_start, t_end FROM mes_make_orders WHERE make_lot_id='M2609-14'"),
       [("2888", "VAT-2", 2030, "2026-09-20T07:30", "2026-09-20T10:00")])
    ex("make-lot M2609-15", q("SELECT vat_id, kg, t_start, t_end FROM mes_make_orders WHERE make_lot_id='M2609-15'"),
       [("VAT-8", 2040, "2026-09-20T09:30", "2026-09-20T12:00")])
    ex("vat clean", q("SELECT equipment_id, programme, temp_c, duration_min, t_start, t_end, result FROM cip_cycles WHERE cycle_id='CIP-26263-VAT2-1'"),
       [("VAT-2", "caustic wash", 75.0, 20, "2026-09-20T10:15", "2026-09-20T11:00", "passed")])
    ex("tanker runs", q("SELECT run_id, route, litres, t_arrive, t_unload_end FROM mc_tanker_runs WHERE run_date='2026-09-20' AND run_no=1 AND run_id IN "
                        "('T-1031/2026-09-20/1','T-1053/2026-09-20/1') ORDER BY 1"),
       [("T-1031/2026-09-20/1", "west", 28300, "2026-09-20T06:10", "2026-09-20T06:50"),
        ("T-1053/2026-09-20/1", "south", 29700, "2026-09-20T06:30", "2026-09-20T07:10")])
    ex("first pickup", q("SELECT farm_id, stop_no, litres, t_pickup FROM mc_farm_pickups WHERE run_id='T-1031/2026-09-20/1' ORDER BY stop_no"),
       [("F-0412", 1, 9580, "2026-09-20T04:06"), ("F-0503", 2, 7690, "2026-09-20T04:39"), ("F-0457", 3, 11030, "2026-09-20T05:18")])
    ex("hand clean", q("SELECT equipment_id, clean_type, t_start, t_end, signed_by_role, pre_start_check, t_pre_start_check, t_recorded_start, t_recorded_end "
                       "FROM cip_manual_cleans WHERE clean_id='CIP-26301-SL3-1'"),
       [("SL-3", "deep", "2026-10-28T22:30", "2026-10-29T00:10", "sanitation", "visual and surface hygiene test: pass", "2026-10-29T05:45",
         "2026-10-29T00:10", "2026-10-29T00:10")])
    ex("hand clean SL-1", q("SELECT t_start FROM cip_manual_cleans WHERE clean_id='CIP-26303-SL1-1'"), [("2026-10-30T22:30",)])
    # the pasteuriser record of M2609-14 (spec 5.1) and its proof row in trk_evidence
    ex("pasteurisation M2609-14", q("SELECT record_id, order_no, pasteuriser_id, vat_id, litres, t_start, t_end, temp_min_c, temp_max_c, temp_limit_c, hold_s, "
                                    "hold_limit_s, flow_diversions, result, checked_by_role, t_recorded_start, t_recorded_end FROM mes_pasteurisation WHERE make_lot_id='M2609-14'"),
       [("PAST-2/2026-09-20T07:30", "2888", "PAST-2", "VAT-2", 20300, "2026-09-20T07:30", "2026-09-20T08:01", 72.6, 73.0, 72.0, 16.0, 15.0, 0, "passed",
         "process operator", "2026-09-20T07:30", "2026-09-20T08:01")])
    ex("pasteurisation M2609-14 evidence", q("SELECT subject_type, kind, value, source, source_table, source_record_id, t_event, t_recorded FROM trk_evidence "
                                             "WHERE kind='pasteurisation' AND subject_id='M2609-14'"),
       [("lot", "pasteurisation", "passed", "MES (production records)", "mes_pasteurisation", "PAST-2/2026-09-20T07:30", "2026-09-20T07:30", "2026-09-20T08:01")])
    # the first routine finding (spec 9.4): drain swab, report, re-clean, re-swab
    ex("routine finding S-26-0017", q("SELECT s.sample_id, s.equipment_id, s.site, s.t_taken, r.report_id, r.stage, r.result, r.listeria_spp, r.t_issued "
                                      "FROM lims_samples s JOIN lims_results r USING (sample_id) WHERE r.listeria_spp='detected' AND r.result='not_detected' ORDER BY 1")[0],
       ("S-26-0017", "HALL-B", "drain 1", "2026-07-28T11:20", "26-00014", "presumptive", "not_detected", "detected", "2026-07-30T08:00"))
    ex("re-clean CIP-26211-HALLB-1", q("SELECT equipment_id, site, clean_type, t_start, t_end, signed_by_role, reason, t_recorded_end FROM cip_manual_cleans "
                                        "WHERE clean_id='CIP-26211-HALLB-1'"),
       [("HALL-B", "drain 1", "re_clean", "2026-07-30T22:45", "2026-07-30T23:30", "sanitation", "Listeria spp. detected on drain 1, report 26-00014", "2026-07-30T23:30")])
    ex("re-swab S-26-0058", q("SELECT s.programme, s.equipment_id, s.site, s.lot_id, s.t_taken, u.priority, r.report_id, r.stage, r.result, r.listeria_spp, r.t_issued "
                              "FROM lims_samples s JOIN lims_submissions u USING (sample_id) JOIN lims_results r USING (sample_id) WHERE s.sample_id='S-26-0058'"),
       [("follow_up", "HALL-B", "drain 1", "L262133A", "2026-08-01T10:25", "urgent", "26-00058", "screen", "not_detected", "not_detected", "2026-08-03T08:00")])
    S = lambda sid: q("SELECT programme, sample_type, equipment_id, site, zone, context, lot_id, linked_cleaning_id, organism_target, sampler_role, t_taken, t_recorded "
                      "FROM lims_samples WHERE sample_id=?", (sid,))
    BOTH, LM, QA = "Listeria spp. and L. monocytogenes", "Listeria monocytogenes", "QA technician"
    ex("S-26-1153 alarm swab", S("S-26-1153"), [("routine", "environmental swab", "SL-3", "blade", 1, "during_production", "L263053A", None, BOTH, QA,
                                                 "2026-11-01T10:30", "2026-11-01T10:40")])
    ex("S-26-1154, S-26-1155", [x[2:4] + x[10:] for s_ in ("S-26-1154", "S-26-1155") for x in S(s_)],
       [("SL-3", "infeed belt", "2026-11-01T10:34", "2026-11-01T10:44"), ("SL-3", "outfeed chute", "2026-11-01T10:38", "2026-11-01T10:48")])
    ex("SL-3 verification swabs", [(x[0], x[2], x[3], x[5], x[6], x[7], x[10], x[11]) for s_ in ("S-26-1115", "S-26-1116", "S-26-1117") for x in S(s_)],
       [("check_after_clean", "SL-3", site, "during_production", "L263023A", "CIP-26301-SL3-1", t, tr) for site, t, tr in
        (("blade", "2026-10-29T09:30", "2026-10-29T09:40"), ("infeed belt", "2026-10-29T09:34", "2026-10-29T09:44"),
         ("outfeed chute", "2026-10-29T09:38", "2026-10-29T09:48"))])
    ex("S-26-1144 (SL-2 routine, Day -1)", [x[0:4] + x[6:7] + x[10:] for x in S("S-26-1144")],
       [("routine", "environmental swab", "SL-2", "blade", "L263042A", "2026-10-31T11:55", "2026-10-31T12:05")])
    ex("S-26-1139 (product, L263042A)", S("S-26-1139"), [("routine", "product", None, None, None, None, "L263042A", None, LM, QA,
                                                           "2026-10-31T08:45", "2026-10-31T08:55")])
    ex("S-26-1158 (product, L263053A)", [x[0:2] + x[6:7] + x[10:] for x in S("S-26-1158")], [("routine", "product", "L263053A", "2026-11-01T11:40", "2026-11-01T11:50")])
    ex("S-26-1159 (product, L263051A)", [x[1:3] + x[6:7] + x[10:] for x in S("S-26-1159")], [("product", None, "L263051A", "2026-11-01T13:30", "2026-11-01T13:40")])
    if IS_A:
        ex("S-26-1194..1196 (SL-3 at the alarm)", [(x[0], x[3], x[5], x[6], x[10], x[11]) for s_ in ("S-26-1194", "S-26-1195", "S-26-1196") for x in S(s_)],
           [("follow_up", site, "at_alarm", None, "2026-11-03T15:10", "2026-11-03T15:20") for site in ("blade", "infeed belt", "outfeed chute")])
    ex("SUB-26-1153", q("SELECT sample_id, lab_id, agreement_no, contact_role, sent_how, t_sent, analysis, method, priority, instructions, t_recorded "
                        "FROM lims_submissions WHERE submission_id='SUB-26-1153'"),
       [("S-26-1153", "CL-1", "AGR-2026-01", "quality manager", "courier, chilled", "2026-11-01T16:00", BOTH + " detection",
         "ISO 11290-1; rapid screen", "routine", "none", "2026-11-01T16:00")])
    ex("SUB-26-1139, SUB-26-1144", q("SELECT submission_id, sample_id, t_sent, analysis FROM lims_submissions WHERE submission_id IN ('SUB-26-1139','SUB-26-1144') ORDER BY 1"),
       [("SUB-26-1139", "S-26-1139", "2026-10-31T16:00", LM + " detection"), ("SUB-26-1144", "S-26-1144", "2026-10-31T16:00", BOTH + " detection")])
    R = lambda rid: q("SELECT report_id, version, sample_id, stage, result, listeria_spp, method, t_received, receipt_temp_c, t_issued, t_recorded, supersedes "
                      "FROM lims_results WHERE result_id=?", (rid,))
    ex("26-01114..26-01116 (SL-3 verification)", [(x[0], x[2], x[3], x[4], x[5], x[9]) for r_ in ("26-01114/v1", "26-01115/v1", "26-01116/v1") for x in R(r_)],
       [("26-0111%d" % n, "S-26-%d" % (1111 + n), "screen", "not_detected", "not_detected", "2026-10-31T08:00") for n in (4, 5, 6)])
    ex("26-01140 (SL-2 routine)", [x[2:11] for x in R("26-01140/v1")], [("S-26-1144", "screen", "not_detected", "not_detected", "rapid screen",
                                                                       "2026-10-31T16:45", 4.1, "2026-11-02T08:00", "2026-11-02T08:00")])
    ex("26-01146 (L263042A product test)", [x[2:11] for x in R("26-01146/v1")], [("S-26-1139", "screen", "not_detected", None, "rapid screen",
                                                                                "2026-10-31T16:45", 4.3, "2026-11-02T08:45", "2026-11-02T08:45")])
    ex("SL-1 verification swabs and reports", q("SELECT s.sample_id, s.t_taken, s.lot_id, s.linked_cleaning_id, r.report_id, r.stage, r.result, r.t_issued FROM lims_samples s "
                                                "JOIN lims_results r USING (sample_id) WHERE s.sample_id IN ('S-26-1147','S-26-1148','S-26-1149') ORDER BY 1"),
       [("S-26-1147", "2026-10-31T12:45", "L263041A", "CIP-26303-SL1-1", "26-01143", "screen", "not_detected", "2026-11-02T08:00"),
        ("S-26-1148", "2026-10-31T12:49", "L263041A", "CIP-26303-SL1-1", "26-01144", "screen", "not_detected", "2026-11-02T08:00"),
        ("S-26-1149", "2026-10-31T12:53", "L263041A", "CIP-26303-SL1-1", "26-01145", "screen", "not_detected", "2026-11-02T08:00")])
    ex("at the alarm: all urgent, taken 15:10, issued 2026-11-05T15:00",
       q("SELECT DISTINCT s.programme, s.t_taken, u.priority, r.t_issued FROM lims_samples s JOIN lims_submissions u USING (sample_id) JOIN lims_results r USING (sample_id) "
         "WHERE s.context='at_alarm'"), [("follow_up", "2026-11-03T15:10", "urgent", "2026-11-05T15:00")])
    if IS_A:
        worked_A(ex, q, R)
    else:
        worked_C(ex, q, R, S)
    ex("work order 0064", q("SELECT equipment_id, wo_type, note, t_opened, t_closed, clearance_role FROM cmms_work_orders WHERE wo_no='0064'"),
       [("LN-2", "repair", "conveyor belt change, line 2", "2026-10-29T22:45", "2026-10-30T01:15", "maintenance")])
    ex("offcut rows", q("SELECT source_lot_id, t_written, t_recorded FROM forms_offcut_sheets WHERE grated_lot_id='L263055A' ORDER BY 1"),
       [("L263053A", "2026-11-01T14:00", "2026-11-02T08:00"), ("L263054A", "2026-11-01T14:00", "2026-11-02T08:00")])
    ex("deliveries", q("SELECT d.delivery_id, d.truck_id, d.customer_gln, l.packs, d.t_goods_issue, d.t_eta, d.t_delivered FROM erp_deliveries d "
                       "JOIN erp_delivery_lines l USING (delivery_id) WHERE l.lot_id='L263053A' ORDER BY d.t_goods_issue, d.truck_id"),
       [("80090", "TR-306-2", "4012345000030", 18460, "2026-11-02T04:14", "2026-11-02T06:34", "2026-11-02T06:34"),
        ("80091", "TR-306-8", "4012345200027", 4900, "2026-11-02T04:22", "2026-11-02T05:04", "2026-11-02T05:04"),
        ("80094", "TR-306-1", "4012345000030", 1200, "2026-11-02T05:11", "2026-11-02T07:31", "2026-11-02T07:31"),
        ("80096", "TR-306-6", "4012345100037", 4920, "2026-11-02T05:21", "2026-11-02T07:56", "2026-11-02T07:56"),
        ("80097", "TR-306-10", "4012345300024", 3280, "2026-11-02T05:52", "2026-11-05T05:52", "2026-11-05T05:52")])
    ex("loads", q("SELECT truck_id, MIN(pallet_id), MAX(pallet_id), COUNT(*), SUM(packs), t_load_start, t_recorded FROM wms_pallets WHERE lot_id='L263053A' "
                  "GROUP BY truck_id ORDER BY MIN(pallet_id)"),
       [("TR-306-2", "P102152", "P102167", 16, 18460, "2026-11-02T03:34", "2026-11-02T04:14"),
        ("TR-306-8", "P102194", "P102198", 5, 4900, "2026-11-02T03:42", "2026-11-02T04:22"),
        ("TR-306-1", "P102292", "P102292", 1, 1200, "2026-11-02T04:31", "2026-11-02T05:11"),
        ("TR-306-6", "P102335", "P102339", 5, 4920, "2026-11-02T04:41", "2026-11-02T05:21"),
        ("TR-306-10", "P102365", "P102367", 3, 3280, "2026-11-02T05:12", "2026-11-02T05:52")])
    ex("pallet sizes", q("SELECT pallet_id, packs FROM wms_pallets WHERE pallet_id IN ('P102152','P102166','P102167')"),
       [("P102152", 1200), ("P102166", 1200), ("P102167", 460)])
    ex("put away", q("SELECT move_type, from_loc, to_loc, qty, t_event, t_recorded FROM wms_stock_moves WHERE lot_id='L263053A' AND move_type='put_away'"),
       [("put_away", "LN-3", "COLD", 32760, "2026-11-01T14:00", "2026-11-01T14:00")])
    ex("customers", q("SELECT customer_gln, name, channel, town, t_recorded FROM erp_customers ORDER BY 1")[0],
       ("4012345000030", "Retailer distribution centre", "retailer", "Køge", "2026-07-27T00:00"))
    # rows written for the story (spec 7.4)
    # data version 13: the lot is cut from 3 make-lots; the tanker runs are those its make-lots were made from
    ex("story links", q("SELECT link_type, COUNT(*) FROM trk_links WHERE (to_id IN ('L263053A','M2609-14','M2609-15','M2609-16') OR from_id='L263053A' "
                        "OR to_id IN (SELECT input_lot_id FROM mes_consumption WHERE lot_id IN ('M2609-14','M2609-15','M2609-16') AND input_type='tanker_run')) "
                        "AND link_type IN ('cut_from','made_from','collected_from') GROUP BY 1 ORDER BY 1"),
       [("collected_from", 17), ("cut_from", 3), ("made_from", 6)])
    ex("story links 2", q("SELECT link_type, COUNT(*) FROM trk_links WHERE (from_id='L263053A' AND link_type IN ('ran_on','on_pallet')) OR "
                          "(link_type='ran_on' AND from_id IN ('M2609-14','M2609-15','M2609-16')) OR (link_type='offcut_from' AND from_id='L263053A') OR "
                          "(link_type='loaded_on' AND from_id IN (SELECT pallet_id FROM wms_pallets WHERE lot_id='L263053A')) GROUP BY 1 ORDER BY 1"),
       [("loaded_on", 30), ("offcut_from", 1), ("on_pallet", 30), ("ran_on", 5)])
    ex("offcut links", one(conn, "SELECT COUNT(*) FROM trk_links WHERE link_type='offcut_from' AND to_id='L263055A'"), 2)
    ex("story events", q("SELECT event_type, COUNT(*) FROM trk_events WHERE (subject_id='L263053A' OR (subject_type='pallet' AND ref_id='L263053A') "
                         "OR (subject_type='delivery' AND subject_id IN ('80090','80091','80094','80096','80097'))) "
                         "AND source_table NOT LIKE 'qms_%' AND source_table <> 'erp_batch_status' GROUP BY 1 ORDER BY 1"),
       [("delivered", 5), ("despatched", 5), ("loaded", 30), ("run_end", 1), ("run_start", 1), ("stock_in", 1)])
    ex("trk_lots worked row", q("SELECT lot_type, product, qty, unit, source, source_table, source_record_id, t_event, t_recorded, supersedes FROM trk_lots WHERE lot_id='L263053A'"),
       [("pack_lot", "0000001000016", 32760.0, "packs", "MES (production records)", "mes_pack_runs", "L263053A", "2026-11-01T06:05", "2026-11-01T14:00", None)])
    ex("cut_from worked row", q("SELECT from_type, to_type, qty, source_table, source_record_id, t_event, t_recorded FROM trk_links WHERE from_id='M2609-14' AND to_id='L263053A'"),
       [("make_lot", "pack_lot", None, "mes_consumption", "L263053A|M2609-14", "2026-11-01T06:05", "2026-11-01T06:05")])
    ex("run_end worked row", q("SELECT subject_type, location_id, step, status, qty, unit, t_event, t_recorded FROM trk_events WHERE event_type='run_end' AND subject_id='L263053A'"),
       [("pack_lot", "LN-3", "production", "ended", 32760.0, "packs", "2026-11-01T14:00", "2026-11-01T14:00")])
    ex("run_start twin", q("SELECT qty FROM trk_events WHERE event_type='run_start' AND subject_id='L263053A'"), [(None,)])
    if IS_A:
        ex("alarm evidence row", q("SELECT subject_type, subject_id, kind, value, stage, report_id, version, linked_record, detail, source, source_table, "
                                   "source_record_id, t_event, t_recorded FROM trk_evidence WHERE source_record_id='26-01159/v1'"),
           [("equipment", "SL-3", "swab_result", "detected", "presumptive", "26-01159", 1, None,
             '{"sample":"S-26-1153","zone":1,"site":"blade","context":"during_production","programme":"routine","lot":"L263053A","listeria_spp":"detected","lab_sample_no":"CL-26-105153","t_received":"2026-11-01T16:45","t_analysis_start":"2026-11-01T17:15","method_ref":"alternative method validated to ISO 16140-2 (rapid screen)","result_text":"Listeria spp.: presumptive positive per sponge (screen), confirmation to follow; L. monocytogenes: presumptive positive per sponge (screen), confirmation to follow"}',
             "Lab system", "lims_results", "26-01159/v1", "2026-11-01T10:30", "2026-11-03T15:00")])
    ex("routine row 9.4 swab", q("SELECT subject_id, kind, value, stage, report_id, version, detail, t_event, t_recorded FROM trk_evidence WHERE source_record_id='26-01140/v1'"),
       [("SL-2", "swab_result", "not_detected", "screen", "26-01140", 1,
         '{"sample":"S-26-1144","zone":1,"site":"blade","context":"during_production","programme":"routine","lot":"L263042A","listeria_spp":"not_detected","lab_sample_no":"CL-26-105144","t_received":"2026-10-31T16:45","t_analysis_start":"2026-10-31T17:15","method_ref":"alternative method validated to ISO 16140-2 (rapid screen)","result_text":"Listeria spp.: not detected per sponge; L. monocytogenes: not detected per sponge"}',
         "2026-10-31T11:55", "2026-11-02T08:00")])
    ex("routine row 9.4 product", q("SELECT subject_type, subject_id, kind, value, stage, report_id, detail, t_event, t_recorded FROM trk_evidence WHERE source_record_id='26-01146/v1'"),
       [("lot", "L263042A", "product_result", "not_detected", "screen", "26-01146",
         '{"sample":"S-26-1139","programme":"routine","sample_type":"product","lab_sample_no":"CL-26-105139","t_received":"2026-10-31T16:45","t_analysis_start":"2026-10-31T17:15","method_ref":"alternative method validated to ISO 16140-2 (rapid screen)","result_text":"Listeria monocytogenes: not detected in 25 g"}', "2026-10-31T08:45", "2026-11-02T08:45")])
    ex("trk_deliveries worked row", q("SELECT truck_id, customer_gln, channel, lot_id, packs, t_depart, t_eta, source_record_id, t_event, t_recorded FROM trk_deliveries WHERE delivery_id='80090' AND lot_id='L263053A'"),
       [("TR-306-2", "4012345000030", "retailer", "L263053A", 18460, "2026-11-02T04:14", "2026-11-02T06:34", "80090/1", "2026-11-02T04:14", "2026-11-02T04:14")])
    ex("dictionary worked row", q("SELECT meaning, example, filled_from FROM trk_dictionary WHERE table_name='trk_evidence' AND column_name='linked_record'"),
       [("the cleaning id a swab is linked to, or `missing`", "CIP-26301-SL3-1", "lims_samples.linked_cleaning_id")])
    # the latest samplings of the other machines, as known at the alarm and two days later (spec 9.4 last table)
    def known(eq, t):
        rr = as_of(conn, "trk_evidence", t, "r.kind='swab_result' AND r.subject_id=?", (eq,))
        g = {}
        for r in rr:
            d = json.loads(r["detail"])
            k = (r["t_event"][:10], d["programme"])
            n, last = g.get(k, (0, ""))
            g[k] = (n + 1, max(last, r["t_recorded"]))
        return [(k[0], k[1], v[0], v[1]) for k, v in sorted(g.items())][-2:]
    ex("other machines at 2026-11-03T15:00", {eq: known(eq, "2026-11-03T15:00") for eq in ("SL-1", "SL-2", "SL-4", "GR-5")},
       {"SL-1": [("2026-10-27", "routine", 3, "2026-10-29T08:00"), ("2026-10-31", "check_after_clean", 3, "2026-11-02T08:00")],
        "SL-2": [("2026-10-28", "check_after_clean", 3, "2026-10-30T08:00"), ("2026-10-31", "routine", 3, "2026-11-02T08:00")],
        "SL-4": [("2026-10-27", "check_after_clean", 3, "2026-10-29T08:00"), ("2026-10-30", "routine", 3, "2026-11-01T08:00")],
        "GR-5": [("2026-10-26", "routine", 3, "2026-10-28T08:00"), ("2026-10-30", "check_after_clean", 3, "2026-11-01T08:00")]})
    if IS_A:
        ex("other machines at 2026-11-05T15:00", {eq: known(eq, "2026-11-05T15:00") for eq in ("SL-1", "SL-2", "SL-4", "GR-5")},
           {"SL-1": [("2026-10-31", "check_after_clean", 3, "2026-11-02T08:00"), ("2026-11-03", "routine", 3, "2026-11-05T08:00")],
            "SL-2": [("2026-10-28", "check_after_clean", 3, "2026-10-30T08:00"), ("2026-10-31", "routine", 3, "2026-11-02T08:00")],
            "SL-4": [("2026-10-30", "routine", 3, "2026-11-01T08:00"), ("2026-11-03", "follow_up", 3, "2026-11-05T15:00")],
            "GR-5": [("2026-11-02", "routine", 3, "2026-11-04T08:00"), ("2026-11-03", "follow_up", 3, "2026-11-05T15:00")]})
    else:
        # alarm C: hall A machines are swabbed at the alarm (follow_up); slicer 4 and the grater are not
        ex("other machines at 2026-11-05T15:00", {eq: known(eq, "2026-11-05T15:00") for eq in ("SL-1", "SL-2", "SL-4", "GR-5")},
           {"SL-1": [("2026-11-03", "follow_up", 3, "2026-11-05T15:00"), ("2026-11-03", "routine", 3, "2026-11-05T08:00")],
            "SL-2": [("2026-10-31", "routine", 3, "2026-11-02T08:00"), ("2026-11-03", "follow_up", 3, "2026-11-05T15:00")],
            "SL-4": [("2026-10-27", "check_after_clean", 3, "2026-10-29T08:00"), ("2026-10-30", "routine", 3, "2026-11-01T08:00")],
            "GR-5": [("2026-10-30", "check_after_clean", 3, "2026-11-01T08:00"), ("2026-11-02", "routine", 3, "2026-11-04T08:00")]})
    # fixed counts of the simulator (data version 11): 100 window lots; trucks of the alarm's timeline
    ex("100 window lots, %d trucks" % (129 if IS_A else 131), (len([l for l in W.lots if l["window"]]), len(W.sim_trucks)), (100, 129 if IS_A else 131))
    ex("no work order on a slicer", one(conn, "SELECT COUNT(*) FROM cmms_work_orders WHERE equipment_id LIKE 'SL-%'"), 0)
    ck.line("W  worked rows of the spec come out exactly (%d comparisons)" % NEX[0], not fails, "; ".join(fails[:6]) if fails else "")
    for f in fails:
        print("     ", f)


def worked_A(ex, q, R):
    """Worked rows of alarm A's world only (spec sections 5.3, 7.3, 9.6)."""
    ex("26-01159/v1", R("26-01159/v1"), [("26-01159", 1, "S-26-1153", "presumptive", "detected", "detected", "rapid screen", "2026-11-01T16:45", 4.0,
                                          "2026-11-03T15:00", "2026-11-03T15:00", None)])
    ex("26-01159/v2", R("26-01159/v2"), [("26-01159", 2, "S-26-1153", "confirmed", "detected", "detected", "ISO 11290-1 culture", "2026-11-01T16:45", 4.0,
                                          "2026-11-05T15:00", "2026-11-05T15:00", "26-01159/v1")])
    ex("26-01151, 26-01152 (belt, chute)", [(x[0], x[2], x[3], x[4], x[5], x[9]) for r_ in ("26-01151/v1", "26-01152/v1") for x in R(r_)],
       [("26-01151", "S-26-1154", "screen", "not_detected", "not_detected", "2026-11-03T08:00"),
        ("26-01152", "S-26-1155", "screen", "not_detected", "not_detected", "2026-11-03T08:00")])
    ex("26-01157 (L263053A product test)", [x[2:6] + x[9:11] for x in R("26-01157/v1")],
       [("S-26-1158", "screen", "not_detected", None, "2026-11-03T11:40", "2026-11-03T11:40")])
    ex("26-01194, 26-01195 (SL-3 at the alarm, detected)", [(x[0], x[3], x[4], x[5], x[9]) for r_ in ("26-01194/v1", "26-01195/v1") for x in R(r_)],
       [("26-01194", "presumptive", "detected", "detected", "2026-11-05T15:00"), ("26-01195", "presumptive", "detected", "detected", "2026-11-05T15:00")])
    ex("26-01196 (SL-3 chute at the alarm)", [(x[0], x[3], x[4], x[5], x[9]) for x in R("26-01196/v1")],
       [("26-01196", "screen", "not_detected", "not_detected", "2026-11-05T15:00")])
    ex("S-26-1159 result (alarm A world)", q("SELECT result FROM lims_results WHERE sample_id='S-26-1159'"), [("not_detected",)])
    # the swabs at the alarm: three sites on SL-4 and GR-5, zone 2 of LN-3 to LN-5, both HALL-B drains, three sites on SL-3
    ex("swabs at the alarm", q("SELECT equipment_id, COUNT(*), SUM(r.result='detected') FROM lims_samples s JOIN lims_results r USING (sample_id) "
                               "WHERE s.context='at_alarm' GROUP BY 1 ORDER BY 1"),
       [("GR-5", 3, 0), ("HALL-B", 2, 0), ("LN-3", 1, 0), ("LN-4", 1, 0), ("LN-5", 1, 0), ("SL-3", 3, 2), ("SL-4", 3, 0)])
    ex("hold row", q("SELECT lot_id, status, packs, reason, set_by_role, t_effective, t_recorded FROM erp_stock_status WHERE status_id='SS-26-0001'"),
       [("L263073A", "hold", 31100, "hall B stock at alarm; report 26-01159 v1", "quality manager", "2026-11-03T15:00", "2026-11-03T15:00")])
    ex("holds and releases", q("SELECT status, COUNT(*) FROM erp_stock_status GROUP BY 1"), [("hold", 6), ("release", 2)])
    # the quality system (spec 5.9 and 7.7)
    ex("A: decisions", q("SELECT decision_id, decision_type, version, signed_by_role, t_signed, supersedes, (SELECT COUNT(*) FROM qms_decision_lots l "
                         "WHERE l.decision_id=d.decision_id) FROM qms_decisions d ORDER BY 1"),
       [("QD-26-0001", "hold", 1, "quality manager", "2026-11-03T15:00", None, 6),
        ("QD-26-0002", "recall", 1, "quality manager; plant manager", "2026-11-03T15:35", None, 32),
        ("QD-26-0003", "release", 1, "quality manager", "2026-11-05T15:35", None, 2)])
    ex("A: decision lots of L263053A, L263055A, L262985A, L263073A", q("SELECT decision_id, lot_id, action, basis_ref, basis_note FROM qms_decision_lots "
                                                                       "WHERE lot_id IN ('L263053A','L263055A','L262985A','L263073A') ORDER BY lot_id, decision_id"),
       [("QD-26-0002", "L262985A", "recall", "mes_pack_runs:L262985A", "grated in hall B from the offcuts of lines 3 and 4; no offcut sheet recorded for this lot"),
        ("QD-26-0002", "L263053A", "recall", "cip_manual_cleans:CIP-26301-SL3-1", "ran on SL-3 after its deep clean CIP-26301-SL3-1"),
        ("QD-26-0002", "L263055A", "recall", "forms_offcut_sheets:L263055A|L263053A", "offcut sheet names L263053A"),
        ("QD-26-0001", "L263073A", "hold", "lims_results:26-01159/v1", "in our cold store in hall B at the alarm; report 26-01159 v1"),
        ("QD-26-0002", "L263073A", "recall", "cip_manual_cleans:CIP-26301-SL3-1", "ran on SL-3 after its deep clean CIP-26301-SL3-1")])
    ex("A: notices", q("SELECT notice_id, recipient_type, recipient_gln, channel, version, t_sent, (SELECT COUNT(*) FROM qms_notice_lines l WHERE "
                       "l.notice_id=n.notice_id) FROM qms_notices n ORDER BY 1"),
       [("QN-26-0001", "authority", None, "contact form", None, "2026-11-03T15:00", 0),
        ("QN-26-0002", "authority", None, "contact form", 1, "2026-11-03T15:35", 32),
        ("QN-26-0003", "customer", "4012345000030", "email", 1, "2026-11-03T15:35", 34),
        ("QN-26-0004", "customer", "4012345100037", "email", 1, "2026-11-03T15:35", 29),
        ("QN-26-0005", "customer", "4012345200027", "email", 1, "2026-11-03T15:35", 31),
        ("QN-26-0006", "customer", "4012345300024", "email", 1, "2026-11-03T15:35", 10),
        ("QN-26-0007", "public", None, "press release; website", 1, "2026-11-03T15:35", 28)])
    ex("A: replies", q("SELECT reply_id, notice_id, reply_type, t_received FROM qms_replies ORDER BY 1"),
       [("QR-26-0001", "QN-26-0003", "acknowledged", "2026-11-03T15:52"), ("QR-26-0002", "QN-26-0005", "acknowledged", "2026-11-03T15:53"),
        ("QR-26-0003", "QN-26-0004", "acknowledged", "2026-11-03T16:03"), ("QR-26-0004", "QN-26-0006", "acknowledged", "2026-11-04T08:44"),
        ("QR-26-0005", "QN-26-0005", "stock_report", "2026-11-04T09:20"), ("QR-26-0006", "QN-26-0004", "stock_report", "2026-11-04T10:10"),
        ("QR-26-0007", "QN-26-0003", "stock_report", "2026-11-04T10:35")])
    ex("A: recall lines of L263053A", q("SELECT l.line_id, l.delivery_id, l.delivery_line_no, l.packs_delivered, group_concat(s.status || ' ' || s.t_recorded || "
                                        "COALESCE(' ' || s.packs_on_hand, ''), '; ') FROM qms_recall_lines l JOIN qms_recall_line_status s USING (line_id) "
                                        "WHERE l.lot_id='L263053A' GROUP BY 1 ORDER BY 1"),
       [("RL-26-0073", "80090", 1, 18460, "notified 2026-11-03T15:35; acknowledged 2026-11-03T15:52; stock_reported 2026-11-04T10:35 2600"),
        ("RL-26-0075", "80091", 3, 4900, "notified 2026-11-03T15:35; acknowledged 2026-11-03T15:53; stock_reported 2026-11-04T09:20 1300"),
        ("RL-26-0081", "80094", 3, 1200, "notified 2026-11-03T15:35; acknowledged 2026-11-03T15:52; stock_reported 2026-11-04T10:35 140"),
        ("RL-26-0083", "80096", 3, 4920, "notified 2026-11-03T15:35; acknowledged 2026-11-03T16:03; stock_reported 2026-11-04T10:10 2120"),
        ("RL-26-0086", "80097", 3, 3280, "notified 2026-11-03T15:35; acknowledged 2026-11-04T08:44")])
    ex("A: batch status of L263053A", q("SELECT status_id, status, reason, decision_id, t_effective, supersedes FROM erp_batch_status WHERE batch='L263053A' ORDER BY 1"),
       [('BS-26-0972', 'unrestricted', 'batch created at the start of production', None, '2026-11-01T06:05', None), ('BS-26-1021', 'restricted', 'recall decision QD-26-0002, version 1', 'QD-26-0002', '2026-11-03T15:35', 'BS-26-0972')])
    ex("A: stock postings", q("SELECT status_id, movement_type, material_doc, stock_type_from, stock_type_to, case_id, decision_id FROM erp_stock_status "
                              "WHERE status_id IN ('SS-26-0001','SS-26-0007') ORDER BY 1"),
       [("SS-26-0001", "344", "4900000001", "unrestricted", "blocked", "QC-26-0001", "QD-26-0001"),
        ("SS-26-0007", "343", "4900000007", "blocked", "unrestricted", "QC-26-0001", "QD-26-0003")])


def worked_C(ex, q, R, S):
    """Worked rows of alarm C's world only (spec section 7.6). The ids are what the generator produces."""
    LM, QA = "Listeria monocytogenes", "QA technician"
    ex("C: pack run L263051A", q("SELECT order_no, product_code, line_id, hall, slicer_id, shift, t_start, t_end, packs, rate_per_h, pack_g, best_before, "
                                 "t_recorded_start, t_recorded_end FROM mes_pack_runs WHERE lot_id='L263051A'"),
       [("4307", "0000001000016", "LN-1", "A", "SL-1", "A", "2026-11-01T06:00", "2026-11-01T14:00", 28960, 4080, 150, "2026-12-12",
         "2026-11-01T06:00", "2026-11-01T14:00")])
    ex("C: consumption L263051A", q("SELECT input_lot_id FROM mes_consumption WHERE lot_id='L263051A' ORDER BY 1"), [("M2609-08",), ("M2609-09",), ("M2609-10",)])
    ex("C: hand clean SL-1", q("SELECT t_start, t_end, pre_start_check, t_pre_start_check FROM cip_manual_cleans WHERE clean_id='CIP-26303-SL1-1'"),
       [("2026-10-30T22:30", "2026-10-31T00:10", "visual and surface hygiene test: pass", "2026-10-31T05:45")])
    ex("C: S-26-1159 (product, L263051A)", S("S-26-1159"), [("routine", "product", None, None, None, None, "L263051A", None, LM, QA,
                                                              "2026-11-01T13:30", "2026-11-01T13:40")])
    ex("C: SUB-26-1159", q("SELECT sample_id, t_sent, analysis, priority FROM lims_submissions WHERE submission_id='SUB-26-1159'"),
       [("S-26-1159", "2026-11-01T16:00", LM + " detection", "routine")])
    ex("C: 26-01159/v1", R("26-01159/v1"), [("26-01159", 1, "S-26-1159", "presumptive", "detected", None, "rapid screen", "2026-11-01T16:45", 4.3,
                                             "2026-11-03T15:00", "2026-11-03T15:00", None)])
    ex("C: 26-01159/v2", R("26-01159/v2"), [("26-01159", 2, "S-26-1159", "confirmed", "detected", None, "ISO 11290-1 culture", "2026-11-01T16:45", 4.3,
                                             "2026-11-05T15:00", "2026-11-05T15:00", "26-01159/v1")])
    # in this world the routine set of slicer 3 of Day 0 is an ordinary negative, reported 08:00 on the second day
    ex("C: 26-01151..26-01153 (slicer 3 set of Day 0, negative)", [(x[0], x[2], x[3], x[4], x[5], x[7], x[8], x[9]) for r_ in ("26-01151/v1", "26-01152/v1", "26-01153/v1") for x in R(r_)],
       [("26-01151", "S-26-1153", "screen", "not_detected", "not_detected", "2026-11-01T16:45", 4.0, "2026-11-03T08:00"),
        ("26-01152", "S-26-1154", "screen", "not_detected", "not_detected", "2026-11-01T16:45", 3.9, "2026-11-03T08:00"),
        ("26-01153", "S-26-1155", "screen", "not_detected", "not_detected", "2026-11-01T16:45", 3.6, "2026-11-03T08:00")])
    ex("C: S-26-1153 has one report, not detected", q("SELECT COUNT(*), MAX(result) FROM lims_results WHERE sample_id='S-26-1153'"), [(1, "not_detected")])
    ex("C: 26-01158 (L263053A product test)", [x[2:6] + x[9:11] for x in R("26-01158/v1")],
       [("S-26-1158", "screen", "not_detected", None, "2026-11-03T11:40", "2026-11-03T11:40")])
    # the new swabs of hall A at the alarm: SL-2, LN-1, LN-2, both HALL-A drains, SL-1 (blade detected)
    ex("C: swabs at the alarm", q("SELECT equipment_id, COUNT(*), SUM(r.result='detected') FROM lims_samples s JOIN lims_results r USING (sample_id) "
                                  "WHERE s.context='at_alarm' GROUP BY 1 ORDER BY 1"),
       [("HALL-A", 2, 0), ("LN-1", 1, 0), ("LN-2", 1, 0), ("SL-1", 3, 1), ("SL-2", 3, 0)])
    ex("C: S-26-1183..S-26-1192, SUB-26-1170..SUB-26-1179, reports 26-01183..26-01192",
       q("SELECT MIN(s.sample_id), MAX(s.sample_id), MIN(u.submission_id), MAX(u.submission_id), MIN(r.report_id), MAX(r.report_id), COUNT(*) FROM lims_samples s "
         "JOIN lims_submissions u USING (sample_id) JOIN lims_results r USING (sample_id) WHERE s.context='at_alarm'"),
       [("S-26-1183", "S-26-1192", "SUB-26-1170", "SUB-26-1179", "26-01183", "26-01192", 10)])
    ex("C: 26-01190 (SL-1 blade at the alarm)", [(x[0], x[2], x[3], x[4], x[5], x[9]) for x in R("26-01190/v1")],
       [("26-01190", "S-26-1190", "presumptive", "detected", "detected", "2026-11-05T15:00")])
    ex("C: SL-1 sites at the alarm", [(x[3], x[5], x[10], x[11]) for s_ in ("S-26-1190", "S-26-1191", "S-26-1192") for x in S(s_)],
       [(site, "at_alarm", "2026-11-03T15:10", "2026-11-03T15:20") for site in ("blade", "infeed belt", "outfeed chute")])
    ex("C: product evidence row", q("SELECT subject_type, subject_id, kind, value, stage, report_id, version, linked_record, detail, source, source_table, "
                                    "source_record_id, t_event, t_recorded FROM trk_evidence WHERE source_record_id='26-01159/v1'"),
       [("lot", "L263051A", "product_result", "detected", "presumptive", "26-01159", 1, None,
         '{"sample":"S-26-1159","programme":"routine","sample_type":"product","lab_sample_no":"CL-26-105159","t_received":"2026-11-01T16:45","t_analysis_start":"2026-11-01T17:15","method_ref":"alternative method validated to ISO 16140-2 (rapid screen)","result_text":"Listeria monocytogenes: presumptive positive in 25 g (screen), confirmation to follow"}', "Lab system", "lims_results", "26-01159/v1", "2026-11-01T13:30", "2026-11-03T15:00")])
    ex("C: stock rows", q("SELECT status_id, lot_id, status, packs, reason, t_effective FROM erp_stock_status ORDER BY 1"),
       [("SS-26-0001", "L263071A", "hold", 31960, "hall A stock at alarm; report 26-01159 v1", "2026-11-03T15:00"),
        ("SS-26-0002", "L263071B", "hold", 2040, "hall A stock at alarm; report 26-01159 v1", "2026-11-03T15:00"),
        ("SS-26-0003", "L263072A", "hold", 32900, "hall A stock at alarm; report 26-01159 v1", "2026-11-03T15:00"),
        ("SS-26-0004", "L263072B", "hold", 1400, "hall A stock at alarm; report 26-01159 v1", "2026-11-03T15:00"),
        ("SS-26-0005", "L263072A", "release", 32900, "released; swab reports of 2026-11-05T15:00 reviewed", "2026-11-05T15:35"),
        ("SS-26-0006", "L263072B", "release", 1400, "released; swab reports of 2026-11-05T15:00 reviewed", "2026-11-05T15:35")])
    ex("C: deliveries of L263051A", q("SELECT d.delivery_id, d.truck_id, d.customer_gln, l.packs, d.t_goods_issue, d.t_delivered FROM erp_deliveries d "
                                      "JOIN erp_delivery_lines l USING (delivery_id) WHERE l.lot_id='L263051A' ORDER BY d.t_goods_issue"),
       [("80091", "TR-306-8", "4012345200027", 4340, "2026-11-02T04:22", "2026-11-02T05:04"),
        ("80094", "TR-306-1", "4012345000030", 17380, "2026-11-02T05:11", "2026-11-02T07:31"),
        ("80096", "TR-306-6", "4012345100037", 4340, "2026-11-02T05:21", "2026-11-02T07:56"),
        ("80097", "TR-306-10", "4012345300024", 2900, "2026-11-02T05:52", "2026-11-05T05:52")])
    ex("C: pallets of L263051A", q("SELECT truck_id, MIN(pallet_id), MAX(pallet_id), COUNT(*), SUM(packs) FROM wms_pallets WHERE lot_id='L263051A' GROUP BY truck_id ORDER BY 2"),
       [("TR-306-8", "P102185", "P102188", 4, 4340), ("TR-306-1", "P102260", "P102274", 15, 17380),
        ("TR-306-6", "P102326", "P102329", 4, 4340), ("TR-306-10", "P102359", "P102361", 3, 2900)])
    # timeline C: hall A stops, hall B keeps packing; released lots ship the next morning
    ex("C: pack runs cut or kept", q("SELECT lot_id, t_end, packs FROM mes_pack_runs WHERE lot_id IN ('L263071B','L263073B','L263081A','L263083A') ORDER BY 1"),
       [("L263071B", "2026-11-03T15:00", 2040), ("L263073B", "2026-11-03T22:30", 32080), ("L263083A", "2026-11-04T14:00", 31320)])
    ex("C: a truck of timeline C", q("SELECT d.delivery_id, d.t_goods_issue, group_concat(l.lot_id || ':' || l.packs) FROM erp_deliveries d JOIN erp_delivery_lines l "
                                     "USING (delivery_id) WHERE d.truck_id='TR-308-7' GROUP BY 1"),
       [("80108", "2026-11-04T04:34", "L263075A:500,L263073B:19240,L263074B:17680")])
    ex("C: released lots ship Day +5", q("SELECT DISTINCT substr(d.t_goods_issue,1,10) FROM erp_delivery_lines l JOIN erp_deliveries d USING (delivery_id) "
                                         "WHERE l.lot_id IN ('L263072A','L263072B')"), [("2026-11-06",)])
    # the quality system (spec 7.7): the second scope is a new version that supersedes the first, same 8 lots
    ex("C: decisions", q("SELECT decision_id, decision_type, version, t_signed, supersedes, (SELECT COUNT(*) FROM qms_decision_lots l "
                         "WHERE l.decision_id=d.decision_id) FROM qms_decisions d ORDER BY 1"),
       [("QD-26-0001", "hold", 1, "2026-11-03T15:00", None, 4), ("QD-26-0002", "recall", 1, "2026-11-03T15:35", None, 8),
        ("QD-26-0003", "recall", 2, "2026-11-05T15:35", "QD-26-0002", 8), ("QD-26-0004", "release", 1, "2026-11-05T15:35", None, 2)])
    ex("C: decision lots of L263051A and L263041A", q("SELECT decision_id, lot_id, basis_ref, basis_more, supersedes FROM qms_decision_lots "
                                                      "WHERE lot_id IN ('L263051A','L263041A') ORDER BY lot_id, decision_id"),
       [("QD-26-0002", "L263041A", "cip_manual_cleans:CIP-26303-SL1-1", None, None),
        ("QD-26-0003", "L263041A", "cip_manual_cleans:CIP-26303-SL1-1", '["lims_results:26-01190/v1"]', "QD-26-0002|L263041A"),
        ("QD-26-0002", "L263051A", "lims_results:26-01159/v1", None, None),
        ("QD-26-0003", "L263051A", "cip_manual_cleans:CIP-26303-SL1-1", '["lims_results:26-01190/v1","lims_results:26-01159/v2"]', "QD-26-0002|L263051A")])
    ex("C: notices, replies, recall lines, public notice", (q("SELECT COUNT(*) FROM qms_notices")[0][0], q("SELECT COUNT(*) FROM qms_replies")[0][0],
                                                            q("SELECT COUNT(*) FROM qms_recall_lines")[0][0],
                                                            q("SELECT group_concat(notice_id) FROM qms_notices WHERE recipient_type='public'")[0][0]),
       (12, 13, 24, "QN-26-0012"))


def asof_checks(ck, conn, W):
    al = ALARMS[W.alarm]
    smp, rep = W.alarm_sample, W.alarm_report

    def has(t, sample):
        return [r for r in as_of(conn, "trk_evidence", t, "r.source_table='lims_results'") if ('"sample":"%s"' % sample) in (r["detail"] or "")]
    tb = add_min(al["t_v1"], -1)
    a, b = has(tb, smp), has(al["t_v1"], smp)
    m, c = has("2026-11-04T15:00", smp), has(al["t_v2"], smp)
    sampled = [r for r in as_of(conn, "trk_events", tb, "r.event_type IN ('sample_taken','sample_sent') AND r.subject_id=?", (smp,))]
    ok = (not a and len(sampled) == 2 and len(b) == 1 and b[0]["source_record_id"] == rep + "/v1" and b[0]["value"] == "detected"
          and b[0]["stage"] == "presumptive" and len(m) == 1 and m[0]["source_record_id"] == rep + "/v1"
          and len(c) == 1 and c[0]["source_record_id"] == rep + "/v2" and c[0]["stage"] == "confirmed")
    ck.line("A  positive %s (%s): at %s taken and sent, no result; %s v1 presumptive; 2026-11-04T15:00 still v1; %s only v2 confirmed" % (
                smp, W.keyed[al["positive"]]["sample_type"], tb, al["t_v1"], al["t_v2"]), ok,
            "%d / %s / %s / %s" % (len(a), [r["source_record_id"] for r in b], [r["source_record_id"] for r in m], [r["source_record_id"] for r in c]))
    # 20: the new swabs at the alarm: taken at 15:10 and registered at 15:20, so not in the records at 15:00; taken but without a
    # result at 15:30 and on 2026-11-05T14:59; with their result at 2026-11-05T15:00
    ids = [r[0] for r in conn.execute("SELECT sample_id FROM lims_samples WHERE context='at_alarm' ORDER BY sample_id")]

    def state(t):
        taken = {r["subject_id"] for r in as_of(conn, "trk_events", t, "r.event_type='sample_taken'") if r["subject_id"] in ids}
        got = {}
        for r in as_of(conn, "trk_evidence", t, "r.kind='swab_result'"):
            sid = json.loads(r["detail"])["sample"]
            if sid in ids:
                got[sid] = r["value"]
        return len(taken), got
    s0, s1, s2, s3 = state("2026-11-03T15:00"), state("2026-11-03T15:30"), state("2026-11-05T14:59"), state("2026-11-05T15:00")
    det = sorted(W.keyed["alm:%s:%s" % es]["sample_id"] for es in al["new_detected"])
    ok20 = (len(ids) == len(al["new_swabs"]) and s0 == (0, {}) and s1 == (len(ids), {}) and s2 == (len(ids), {}) and s3[0] == len(ids)
            and len(s3[1]) == len(ids) and sorted(k for k, v in s3[1].items() if v == "detected") == det)
    ck.line("20 the %d new swabs: not yet registered at 2026-11-03T15:00; taken, no result at 15:30 and at 2026-11-05T14:59; all with a result at "
            "2026-11-05T15:00 (%s detected: %s)" % (len(ids), " and ".join("%s %s" % es for es in al["new_detected"]), ", ".join(det)), ok20,
            "%s / %s / %s / %d results" % (s0[0], s1[0], s2[0], len(s3[1])))
    # 3: non-interference: delete every row recorded after t from a copy, as_of(t) must not change
    mem = sqlite3.connect(":memory:")
    conn.backup(mem)
    bad = 0
    times = ["2026-10-29T00:10", "2026-11-01T08:00", "2026-11-03T14:59", "2026-11-03T15:00", "2026-11-03T15:30", "2026-11-05T14:59",
             "2026-11-05T15:00", "2026-11-06T18:00"]
    for t in times:
        for tab in L2:
            full = [r["row_id"] for r in as_of(conn, tab, t)]
            mem.execute("BEGIN")
            mem.execute("DELETE FROM %s WHERE t_recorded > ?" % tab, (t,))
            part = [r["row_id"] for r in as_of(mem, tab, t)]
            mem.execute("ROLLBACK")
            if full != part:
                bad += 1
    mem.close()
    ck.line("3  as_of(t) is unchanged by any row recorded after t (%d times, 5 tables)" % len(times), bad == 0, "%d differences" % bad)
    # 4: as_of hides v1 once v2 is recorded
    vis = {t: [r["source_record_id"] for r in as_of(conn, "trk_evidence", t, "r.report_id=?", (rep,))] for t in
           (add_min(al["t_v2"], -1), al["t_v2"])}
    ck.line("4  as_of hides a row once its replacement is recorded", vis == {add_min(al["t_v2"], -1): [rep + "/v1"], al["t_v2"]: [rep + "/v2"]}, str(vis))


def evidence_checks(ck, conn, W):
    """8: every evidence line of the alarm in sim-events.js (every scope version) has a source record behind it; every
    delivery line matches a truck of the alarm's timeline."""
    sim = W.sim
    al = ALARMS[W.alarm]
    sa = sim["scenarios"][al["scenario"]]
    MINUS = "−"
    def rel(s):
        s = s.replace(MINUS, "-")
        return 0 if s == "0" else int(s)
    q = lambda sql, p=(): conn.execute(sql, p).fetchall()
    miss = []
    chan_name = {"retailer": "retailer", "wholesaler": "wholesaler", "manufacturer": "food manufacturer", "export": "export importer"}
    sl = al["slicer"]
    sl_no = sl[3:]
    clean_s = {day_of_iso(r[0]): r for r in q("SELECT t_start, clean_id FROM cip_manual_cleans WHERE equipment_id=? AND clean_type='deep'", (sl,))}
    pos_t = one(conn, "SELECT MIN(r.t_issued) FROM lims_results r JOIN lims_samples s USING (sample_id) WHERE s.equipment_id=? AND r.result='detected' AND r.version=1", (sl,))
    pos_day = day_of_iso(pos_t)
    others_z1 = sorted({eq for eq, _, z in al["new_swabs"] if z == 1 and eq != sl})
    run = lambda lid: q("SELECT slicer_id, hall, t_start, t_end FROM mes_pack_runs WHERE lot_id=?", (lid,))[0]
    mk = lambda lid: {r[0] for r in q("SELECT input_lot_id FROM mes_consumption WHERE lot_id=? AND input_type='make_lot'", (lid,))}

    def verified(c):
        return bool(q("SELECT 1 FROM lims_samples s JOIN lims_results r USING (sample_id) WHERE s.linked_cleaning_id=? AND r.result='not_detected'", (c[1],)))
    P = sa["trigger"].get("lot")          # the positive lot of a product alarm (none for a swab alarm)

    def shares_nothing(lid):
        """No make-lot and no offcut sheet in common with the positive lot; not on its slicer since its last verified clean."""
        if mk(lid) & mk(P):
            return False
        if q("SELECT 1 FROM forms_offcut_sheets WHERE (grated_lot_id=? AND source_lot_id=?) OR (grated_lot_id=? AND source_lot_id=?)", (lid, P, P, lid)):
            return False
        a, b = run(lid), run(P)
        if a[0] and a[0] == b[0]:
            cl = q("SELECT t_start, clean_id FROM cip_manual_cleans WHERE equipment_id=? AND clean_type='deep' AND t_start <= ? ORDER BY t_start DESC LIMIT 1", (b[0], b[2]))
            return bool(cl) and verified(cl[0]) and a[3] is not None and a[3] <= cl[0][0]
        return True

    lines = set()
    versions = [(s["groups"], s["signT"], i == len(sa["scopes"]) - 1) for i, s in enumerate(sa["scopes"])] + [(sa["groups"], sa["signT"], True)]
    for groups, signT, final in versions:
        st = m2iso(signT)
        for lid, g in groups.items():
            for e in g["evidence"]:
                lines.add((lid, e["text"], st, final, e["system"]))
    product_alarm = sa["trigger"].get("type") == "product"
    for lid, tx, st, final, system in sorted(lines):
        ok = False
        m = re.match(r"Line (\d) ran on slicer (\d) on Day ([^,]+), shift (\w)", tx)
        m_h = re.match(r"Line (\d) ran in hall (\w) on slicer (\d) on Day ([^,]+), shift (\w)", tx)
        m_g = re.match(r"Line 5 \(grater\) ran in hall (\w) on Day", tx)
        if m:
            ok = bool(q("SELECT 1 FROM mes_pack_runs WHERE lot_id=? AND slicer_id=? AND line_id=?", (lid, "SL-" + m.group(2), "LN-" + m.group(1))))
        elif m_h:
            ok = bool(q("SELECT 1 FROM mes_pack_runs WHERE lot_id=? AND slicer_id=? AND line_id=? AND hall=?",
                        (lid, "SL-" + m_h.group(3), "LN-" + m_h.group(1), m_h.group(2))))
        elif re.match(r"Line 5 grated on Day", tx):
            ok = bool(q("SELECT 1 FROM mes_pack_runs WHERE lot_id=? AND slicer_id IS NULL AND line_id='LN-5'", (lid,)))
        elif m_g:
            ok = bool(q("SELECT 1 FROM mes_pack_runs WHERE lot_id=? AND slicer_id IS NULL AND line_id='LN-5' AND hall=?", (lid, m_g.group(1))))
        elif tx.startswith("Slicer %s swabbed positive" % sl_no):
            ok = bool(q("SELECT 1 FROM lims_results r JOIN lims_samples s USING (sample_id) WHERE s.equipment_id=? AND r.result='detected'", (sl,))) \
                and (run(lid)[0] or "") != sl
        elif "checked clean on Day" in tx and "after this lot ran" in tx:
            d = rel(re.search(r"Day ([^,;]+)", tx).group(1))
            c = clean_s.get(d)
            ok = tx.startswith("Slicer %s:" % sl_no) and bool(c) and verified(c) and bool(q("SELECT 1 FROM mes_pack_runs WHERE lot_id=? AND t_start < ?", (lid, c[0])))
        elif "last cleaning checked clean on Day" in tx:
            m2 = re.search(r"checked clean on Day ([^;]+); (.*)$", tx)
            c = clean_s.get(rel(m2.group(1)))
            rest = m2.group(2)
            ok = tx.startswith("Slicer %s:" % sl_no) and bool(c) and verified(c) and \
                bool(q("SELECT 1 FROM mes_pack_runs WHERE lot_id=? AND slicer_id=? AND t_start > ?", (lid, sl, c[0])))
            m3 = re.match(r"positive on Day (\S+)$", rest)
            m4 = re.match(r"swab taken Day ([^,]+), positive Day (\S+)$", rest)
            if m3:
                ok = ok and rel(m3.group(1)) == pos_day
            elif m4:
                ok = ok and rel(m4.group(2)) == pos_day and bool(q(
                    "SELECT 1 FROM lims_samples s JOIN lims_results r USING (sample_id) WHERE s.equipment_id=? AND s.context='at_alarm' "
                    "AND r.result='detected' AND substr(s.t_taken,1,10)=?", (sl, cdate(rel(m4.group(1))).isoformat())))
            elif rest == "source not confirmed":
                ok = ok and pos_t > st       # no positive swab of the slicer was recorded when this scope was signed
            else:
                ok = False
        elif tx == "No shared slicer, make-lot or offcuts with the positive lot":
            ok = bool(P) and lid != P and shares_nothing(lid)
        elif tx == "Other hall: no shared slicer, make-lot or offcuts with the positive lot":
            ok = bool(P) and run(lid)[1] != run(P)[1] and shares_nothing(lid)
        elif product_alarm and system == "Lab system" and lid == P and not tx.startswith("Slicer"):
            # the alarm lot's own product test. Matched on stable facts (a product alarm, the lab system, the trigger lot), not on
            # the wording, which the simulator changes: the analysis is done by the contract lab, the sample is ours
            ok = bool(q("SELECT 1 FROM lims_results r JOIN lims_samples s USING (sample_id) WHERE s.lot_id=? AND s.sample_type='product' "
                                     "AND r.result='detected' AND r.t_recorded <= ?", (lid, st)))
        elif tx.startswith("Despatched Day"):
            d = rel(re.match(r"Despatched Day ([^ ]+) to (.*)", tx).group(1))
            names = re.match(r"Despatched Day ([^ ]+) to (.*)", tx).group(2).split(", ")
            got = q("SELECT DISTINCT c.channel FROM erp_delivery_lines l JOIN erp_deliveries d USING (delivery_id) JOIN erp_customers c USING (customer_gln) "
                    "WHERE l.lot_id=? AND substr(d.t_goods_issue,1,10)=?", (lid, cdate(d).isoformat()))
            ok = sorted(chan_name[c[0]] for c in got) == sorted(names)
        elif tx.startswith("Record missing"):
            ok = not q("SELECT 1 FROM forms_offcut_sheets WHERE grated_lot_id=?", (lid,)) and bool(q("SELECT 1 FROM mes_pack_runs WHERE lot_id=?", (lid,)))
        elif tx.startswith("Record present"):
            srcs = re.findall(r"(L\d{6}[AB]) \(", tx)
            ok = sorted(x[0] for x in q("SELECT source_lot_id FROM forms_offcut_sheets WHERE grated_lot_id=?", (lid,))) == sorted(srcs)
        elif tx.startswith("Lines 3 and 4 feed the grater"):
            d, sh = W.lot[lid]["day"], W.lot[lid]["shift"]
            ok = all(q("SELECT 1 FROM mes_pack_runs WHERE lot_id=?", (lot_code(d, ln, sh),)) for ln in (3, 4))
        elif tx.startswith("Held in our cold store since the alarm"):
            # as of that scope's signature: held at the alarm and not released (the final scope: never released)
            ok = bool(q("SELECT 1 FROM erp_stock_status WHERE lot_id=? AND status='hold' AND t_effective=?", (lid, m2iso(sa["alarmT"])))) and \
                not q("SELECT 1 FROM erp_stock_status WHERE lot_id=? AND status='release'" + ("" if final else " AND t_recorded <= ?"),
                      (lid,) if final else (lid, st))
        elif tx.startswith("Held at the alarm"):
            ok = bool(q("SELECT 1 FROM erp_stock_status WHERE lot_id=? AND status='hold' AND t_effective=?", (lid, m2iso(sa["alarmT"])))) and \
                bool(q("SELECT 1 FROM erp_stock_status WHERE lot_id=? AND status='release' AND t_effective='2026-11-05T15:35'", (lid,))) and \
                "released Day +4 15:35" in tx and bool(others_z1) and all(q(
                    "SELECT 1 FROM lims_results r JOIN lims_samples s USING (sample_id) WHERE s.context='at_alarm' "
                    "AND r.result='not_detected' AND r.t_issued='2026-11-05T15:00' AND s.equipment_id=?", (eq,)) for eq in others_z1)
        if not ok:
            miss.append((lid, tx))
    n = len(lines)
    # every delivery line matches a simulator truck
    lines = {(d, lid, p) for d, lid, p in q("SELECT d.truck_id, l.lot_id, l.packs FROM erp_delivery_lines l JOIN erp_deliveries d USING (delivery_id)")}
    sim_lines = {(t["id"], lid, p) for t in W.sim_trucks if t["depart"] <= W.END for lid, p in t["lots"]}
    in_db = {x for x in lines if x[0] in {t["id"] for t in W.sim_trucks}}
    # after-cleaning samples
    nmiss = one(conn, "SELECT COUNT(*) FROM lims_samples WHERE context='after_cleaning' AND (linked_cleaning_id IS NULL OR linked_cleaning_id != 'missing' AND linked_cleaning_id NOT IN (SELECT clean_id FROM cip_manual_cleans))")
    ck.line("8  every alarm %s evidence line (%d scope version(s), %d distinct lines) has a source record; every delivery line matches a truck "
            "of the timeline; every after-cleaning sample has a cleaning id" % (W.alarm, len(sa["scopes"]), n),
            not miss and in_db == sim_lines and nmiss == 0, "%d lines without source %s; %d simulator truck lines, %d differences" % (
                len(miss), miss[:2], len(sim_lines), len(in_db ^ sim_lines)))


def part2_checks(ck, conn, W):
    """Records part 2 (15 Nov 2026): transport (T), identifiers (B), daily cleans (C), lab receipt and wording (D), milk
    collection and history (E), small real structures (F). Both worlds."""
    q = lambda sql, p=(): conn.execute(sql, p).fetchall()
    END = W.END_ISO
    A = W.A
    # ---- T1: transport times in order and consistent with ERP
    probs = []
    dl = {r[0]: r for r in q("SELECT delivery_id, truck_id, t_goods_issue, t_delivered FROM erp_deliveries")}
    sh = {r[0]: r for r in q("SELECT shipment_id, delivery_id, t_load_start, t_depart, t_planned_depart, t_planned_arrive, t_recorded_plan, "
                             "t_recorded_depart FROM tms_shipments")}
    st = {r[1]: r for r in q("SELECT stop_id, shipment_id, delivery_id, t_planned_arrive, t_arrive, t_unload_end, temp_at_door_c FROM tms_stops")}
    pod = {r[0]: r for r in q("SELECT shipment_id, t_signed, cases_delivered, cases_received, exceptions, note FROM tms_pod")}
    if len(sh) != len(dl) or len(st) != len(dl):
        probs.append("%d deliveries, %d shipments, %d stops" % (len(dl), len(sh), len(st)))
    n_transit = 0
    for did, truck, gi, tdel in dl.values():
        s = sh.get(truck)
        p = st.get(truck)
        if not s or not p or s[1] != did or p[2] != did:
            probs.append("%s: no shipment or stop" % truck)
            continue
        if s[3] != gi or not (s[6] < s[2] < s[3]) or s[7] != s[3]:
            probs.append("%s: departure %s / goods issue %s / load %s / planned %s" % (truck, s[3], gi, s[2], s[6]))
        if not (1 <= abs(iso2m(s[4]) - iso2m(s[3])) <= 15 and 1 <= abs(iso2m(p[3]) - iso2m(tdel or p[3])) <= 30 or tdel is None):
            probs.append("%s: planned times %s %s against %s %s" % (truck, s[4], p[3], s[3], tdel))
        if tdel is None:
            n_transit += 1
            if p[4] is not None or truck in pod:
                probs.append("%s: in transit at the end but has an arrival or a proof of delivery" % truck)
            continue
        if p[4] != tdel or not (s[3] < p[4] < p[5]):
            probs.append("%s: arrival %s against ERP delivered %s, unload end %s" % (truck, p[4], tdel, p[5]))
        if truck in pod and not pod[truck][1] > p[5]:
            probs.append("%s: proof of delivery %s before the unload end %s" % (truck, pod[truck][1], p[5]))
    ck.line("T1 transport: one trip and one stop per ERP delivery (%d); departure = goods issue, after the load start and the plan; arrival = ERP "
            "delivered time, before the unload end, before the proof of delivery; planned times differ from the actual by 1 to 15 minutes "
            "(departure) and up to 30 (arrival); %d trips still on the road at the end, with no arrival and no proof of delivery"
            % (len(dl), n_transit), not probs, "; ".join(probs[:4]))
    # ---- T2: proof of delivery cases
    probs = []
    cases = {r[0]: r[1] for r in q("SELECT d.truck_id, SUM(l.cases) FROM erp_delivery_lines l JOIN erp_deliveries d USING (delivery_id) GROUP BY 1")}
    n_exc = 0
    for truck, (_, ts, cd, cr, exc, note) in pod.items():
        if cd != cases[truck]:
            probs.append("%s: %d cases on the POD, %d delivered" % (truck, cd, cases[truck]))
        if exc == "none" and cr != cd or exc != "none" and not (cr < cd and note):
            probs.append("%s: %s, %d of %d received" % (truck, exc, cr, cd))
        n_exc += exc != "none"
    delivered = sum(1 for r in dl.values() if r[3])
    n_pod_late = sum(1 for r in dl.values() if r[3] and r[1] not in pod)
    ck.line("T2 proof of delivery: cases delivered = the cases of the ERP delivery lines; cases received equal them unless an exception says "
            "otherwise (%d with an exception, all before the simulator week); %d of %d delivered trips have a signed POD (%d unload or sign after the end)"
            % (n_exc, len(pod), delivered, n_pod_late), not probs and n_pod_late <= 3, "; ".join(probs[:4]))
    # ---- T3: temperatures
    probs = []
    logs = {}
    for sid, tr, v, door in q("SELECT shipment_id, t_reading, temp_c, door_open FROM tms_temp_log ORDER BY shipment_id, t_reading"):
        logs.setdefault(sid, []).append((tr, v, door))
    for sid, s in sh.items():
        L_ = logs.get(sid, [])
        if not L_:
            probs.append("%s: no reading" % sid)
            continue
        if any(iso2m(b[0]) - iso2m(a[0]) != TEMP_EVERY for a, b in zip(L_, L_[1:])):
            probs.append("%s: a gap in the 15-minute log" % sid)
        p = st[sid]
        for tr, v, door in L_:
            at_dock = s[2] <= tr < s[3] or (p[4] is not None and p[4] <= tr <= p[5])
            if door and (not at_dock or v > DOOR_MAX) or not door and not BAND[0] <= v <= BAND[1]:
                probs.append("%s %s: %.1f C, door %d" % (sid, tr, v, door))
                break
    rep = q("SELECT report_id, shipment_id, t_from, t_to, readings, temp_min_c, temp_max_c, result, kind FROM tms_temp_reports")
    for rid, sid, a, b, n, mn, mx, res, kd in rep:
        seg = [x for x in logs.get(sid, []) if a <= x[0] <= b]
        if len(seg) != n or min(x[1] for x in seg) != mn or max(x[1] for x in seg) != mx or res != "in_range":
            probs.append("%s: summary does not match its readings" % rid)
    done = {r[0] for r in rep if r[8] == "at_delivery"}
    n_done = sum(1 for p in st.values() if p[5] is not None)
    n_open = one(conn, "SELECT COUNT(*) FROM tms_temp_log WHERE door_open=1")
    ck.line("T3 trailer temperature: a reading every 15 minutes from the load start to the end of unloading; door closed always within %.0f to %.0f C, "
            "door open only at the dock and at most %.0f C (%d door-open readings); %d summaries equal their readings, all in range; one at "
            "delivery for each of the %d unloaded trips" % (BAND[0], BAND[1], DOOR_MAX, n_open, len(rep), n_done),
            not probs and len(done) == n_done, "; ".join(probs[:4]))
    # ---- T4: tracking rows and the export trip of the worked lot at the alarm
    n_dep = one(conn, "SELECT COUNT(*) FROM trk_events WHERE event_type='departed' AND source_table='tms_shipments'")
    n_arr = one(conn, "SELECT COUNT(*) FROM trk_events WHERE event_type='arrived' AND source_table='tms_stops'")
    n_pod = one(conn, "SELECT COUNT(*) FROM trk_events WHERE event_type='pod_signed' AND source_table='tms_pod'")
    n_del = one(conn, "SELECT COUNT(*) FROM trk_events WHERE event_type='delivered' AND source_table='erp_deliveries'")
    n_tt = one(conn, "SELECT COUNT(*) FROM trk_evidence WHERE kind='transport_temperature'")
    ta = ALARMS[W.alarm]["t_v1"]
    trip = "TR-306-10"
    vis = lambda t, w: as_of(conn, "trk_events", t, "r.subject_id=? AND r.event_type=?", (trip, w))
    rv = as_of(conn, "trk_evidence", ta, "r.kind='transport_temperature' AND r.subject_id=?", (trip,))
    ok = (n_dep == len(sh) and n_arr == sum(1 for p in st.values() if p[4]) and n_pod == len(pod) and n_del == delivered and n_tt == len(rep)
          and len(vis(ta, "departed")) == 1 and not vis(ta, "arrived") and not vis(ta, "pod_signed") and rv and rv[-1]["t_recorded"] <= ta
          and len(vis("2026-11-05T18:00", "arrived")) == 1 and len(vis("2026-11-05T18:00", "pod_signed")) == 1)
    ck.line("T4 synced: %d departed, %d arrived, %d pod_signed events and %d temperature summaries; ERP's %d delivered events unchanged; the "
            "export trip %s of L263053A at the alarm: departed, not arrived, last temperature summary %s; arrived and signed by 2026-11-05T18:00"
            % (n_dep, n_arr, n_pod, n_tt, n_del, trip, rv[-1]["t_recorded"] if rv else "-"), ok)
    # ---- B: identifiers
    probs = []
    pre = DAIRY_PLANT[2]
    ss = q("SELECT pallet_id, sscc FROM wms_pallets")
    for pid, code in ss:
        if not (len(code) == 18 and gs1_valid(code) and code[1:8] == pre and int(code[8:17]) == int(pid[1:])):
            probs.append("%s %s" % (pid, code))
    if len({c for _, c in ss}) != len(ss):
        probs.append("SSCCs not unique")
    mats = {r[0]: r for r in q("SELECT material_no, gtin, case_gtin, pack_g, packs_per_case FROM erp_materials")}
    for mno, g13, g14, pg, ppc in mats.values():
        if g13 and not (len(g13) == 13 and gs1_valid(g13) and g13.startswith(pre) and len(g14) == 14 and gs1_valid(g14) and g14[1:13] == g13[:12]):
            probs.append("material %s GTIN %s %s" % (mno, g13, g14))
    g13s = [m[1] for m in mats.values() if m[1]]
    if len(set(g13s)) != len(g13s):
        probs.append("GTINs not unique")
    bad_l = q("SELECT l.delivery_id, l.line_no FROM erp_delivery_lines l LEFT JOIN erp_materials m USING (material_no) WHERE m.material_no IS NULL "
              "OR l.cases * m.packs_per_case != l.packs OR abs(l.net_kg - l.packs * m.pack_g / 1000.0) > 0.001 OR l.unit != 'CS'")
    dn = [r[0] for r in q("SELECT delivery_no FROM erp_deliveries")]
    po = [r[0] for r in q("SELECT process_order_no FROM mes_make_orders UNION ALL SELECT process_order_no FROM mes_pack_runs")]
    nb = one(conn, "SELECT COUNT(*) FROM erp_batches b LEFT JOIN erp_materials m USING (material_no) WHERE m.material_no IS NULL")
    ok = (not probs and not bad_l and len(set(dn)) == len(dn) and all(len(x) == 8 for x in dn) and len(set(po)) == len(po)
          and all(len(x) == 7 for x in po) and nb == 0)
    ck.line("B  identifiers: %d SSCCs of 18 digits on the dairy's prefix %s, check digit valid, unique, serial = the pallet number; %d materials, "
            "GTIN-13 and case GTIN-14 check digits valid; every delivery line names its material, unit CS, cases x packs per case = packs, kg = packs "
            "x pack weight; delivery numbers (8 digits) and process order numbers (7 digits) unique; every batch's material exists"
            % (len(ss), pre, len(mats)), ok, "; ".join(probs[:3]) + str(bad_l[:2]))
    # ---- C: daily cleans and the cut-short clean
    probs = []
    cl = {r[0]: r for r in q("SELECT clean_id, equipment_id, clean_type, t_start, t_end, signed_by_role, planned_minutes FROM cip_manual_cleans")}
    steps = {}
    for cid, n, stp, done, by, td in q("SELECT clean_id, step_no, step, done, signed_by_role, t_done FROM cip_clean_steps ORDER BY clean_id, step_no"):
        steps.setdefault(cid, []).append((stp, done, by, td))
    unsigned = {cid: [s[0] for s in v if not s[1]] for cid, v in steps.items() if any(not s[1] for s in v)}
    swab = one(conn, "SELECT t_taken FROM lims_samples WHERE sample_id='S-26-1153'")
    cut = list(unsigned)
    if not (len(cut) == 1 and unsigned[cut[0]] == ["disinfect"]):
        probs.append("cleans with an unsigned step: %s" % unsigned)
    else:
        c = cl[cut[0]]
        if not (c[1] == "SL-3" and c[2] == "daily_full" and c[3][:10] == cdate(CUT_SHORT[1]).isoformat() and c[4] < swab
                and iso2m(c[4]) - iso2m(c[3]) < c[6]):
            probs.append("the cut-short clean %s" % (c,))
    for cid, c in cl.items():
        v = steps.get(cid, [])
        if [s[0] for s in v] != [x[0] for x in STEPS[c[2]]]:
            probs.append("%s: steps %s" % (cid, [s[0] for s in v]))
            continue
        times = [s[3] for s in v if s[1]]
        if times != sorted(times) or times[-1] != c[4] or any(s[1] and s[2] != c[5] for s in v):
            probs.append("%s: step times or signatures" % cid)
        if c[2] == "short" and "disinfect" in [s[0] for s in v]:
            probs.append("%s: a short clean with a disinfection step" % cid)
    daily = [c for c in cl.values() if c[2] in ("daily_full", "short")]
    over = []
    line_of = {("SL-%d" % L["slicer"]) if L["slicer"] else ("GR-%d" % L["line"]): "LN-%d" % L["line"] for L in A["plant"]["lines"]}
    for c in daily:
        if q("SELECT 1 FROM mes_pack_runs WHERE line_id=? AND t_start < ? AND COALESCE(t_end, '9999') > ?", (line_of[c[1]], c[4], c[3])):
            over.append(c[0])
    nf = sum(1 for c in daily if c[2] == "daily_full")
    ok = not probs and not over and nf > 400
    ck.line("C  daily cleans: %d daily full cleans after the last shift and %d short cleans between the shifts, none overlapping a run on its line; "
            "every hand clean has its steps in the sheet's order, signed by its role, the last at its end; exactly one clean has an unsigned step: "
            "%s, slicer 3, after the last shift of Day -1 (%s to %s), disinfection not signed, ended %d minutes early, before the Day 0 swab "
            "S-26-1153 (%s); short cleans have no disinfection step"
            % (nf, len(daily) - nf, cut[0] if cut else "-", cl[cut[0]][3] if cut else "-", cl[cut[0]][4] if cut else "-",
               (cl[cut[0]][6] - iso2m(cl[cut[0]][4]) + iso2m(cl[cut[0]][3])) if cut else 0, swab), ok, "; ".join(probs[:3]) + str(over[:3]))
    # ---- D: lab receipt follows the courier, analysis time, wording
    probs = []
    drive = load_map_assume()["courier"]["drive_minutes"]
    rows = q("SELECT r.result_id, r.version, r.stage, r.result, r.listeria_spp, r.t_received, r.t_analysis_start, r.t_issued, r.method_ref, r.test_portion, "
             "r.result_text, s.sample_type, u.t_sent FROM lims_results r JOIN lims_samples s USING (sample_id) JOIN lims_submissions u USING (sample_id)")
    min_h = 1e9
    for rid, ver, stg, res, spp, rx, an, iss, mref, tp, txt, stype, sent in rows:
        if rx != add_min(sent, drive) or an != add_min(rx, LAB_REGISTER_MIN) or not (rx < an < iss):
            probs.append("%s: sent %s, received %s, analysis %s, issued %s" % (rid, sent, rx, an, iss))
        h = (iso2m(iss) - iso2m(an)) / 60
        min_h = min(min_h, h)
        if h < 27:
            probs.append("%s: %.1f h from the start of the analysis to the report" % (rid, h))
        unit = "in 25 g" if stype == "product" else "per sponge"
        if unit not in txt or (ver == 1) != (mref == METHOD_SCREEN) or tp != ("25 g" if stype == "product" else "one sponge"):
            probs.append("%s: wording %s / %s / %s" % (rid, txt, mref, tp))
    al = ALARMS[W.alarm]
    t_alarm = [(r[0], r[1]) for r in q("SELECT version, t_issued FROM lims_results WHERE report_id=? ORDER BY version", (W.alarm_report,))]
    t_new = {r[0] for r in q("SELECT r.t_issued FROM lims_results r JOIN lims_samples s USING (sample_id) WHERE s.context='at_alarm'")}
    ok = not probs and t_alarm == [(1, al["t_v1"]), (2, al["t_v2"])] and t_new == {al["t_new_reports"]}
    ck.line("D  lab: every report's receipt = the courier van's arrival (sent + %d min), the analysis starts %d min later, at least %.1f hours "
            "before the report (24 to 26 hours of enrichment plus the run); results read 'in 25 g' (product) or 'per sponge' (swab), screens on the "
            "ISO 16140-2 validated method, confirmations ISO 11290-1; the alarm report %s at %s (v1) and %s (v2) and the new swabs' reports at %s did not move"
            % (drive, LAB_REGISTER_MIN, min_h, W.alarm_report, al["t_v1"], al["t_v2"], al["t_new_reports"]), ok, "; ".join(probs[:3]))
    # ---- E: milk collection and history
    probs = []
    up = A["upstream"]
    mo = q("SELECT make_lot_id, substr(t_start,1,10), substr(t_start,12,5), kg FROM mes_make_orders")
    per_day = {}
    for mid, d, hm, kg in mo:
        per_day.setdefault(d, []).append(kg)
        if not "06:00" <= hm <= "17:30":
            probs.append("%s starts %s" % (mid, hm))
    first = min(per_day)
    d = date.fromisoformat(first)
    last_full = cdate(5 - 1).isoformat()
    while d.isoformat() <= last_full:
        if len(per_day.get(d.isoformat(), [])) != W.mpd:
            probs.append("%s: %d make orders" % (d, len(per_day.get(d.isoformat(), []))))
        d += timedelta(days=1)
    milk = {r[0]: r[1] for r in q("SELECT run_date, SUM(litres) FROM mc_tanker_runs GROUP BY 1")}
    ratios = []
    run_in = cdate(min(m["day"] for m in W.sim["makeLots"])).isoformat()     # Day -8: the simulator's run-in day, not checked by it
    W.run_in_ratio = milk.get(run_in, 0) / sum(per_day.get(run_in, [1]))
    for dd, kgs in per_day.items():
        if len(kgs) == W.mpd and dd in milk and dd <= last_full and dd != run_in:
            r_ = milk[dd] / sum(kgs)
            ratios.append(r_)
            if not 9.5 <= r_ <= 10.5:
                probs.append("%s: %.2f L/kg" % (dd, r_))
    lp = q("SELECT p.make_lot_id, p.litres, m.kg FROM mes_pasteurisation p JOIN mes_make_orders m USING (make_lot_id)")
    bad_lp = [x for x in lp if not 9.5 <= x[1] / x[2] <= 10.5]
    runs = {r[0]: r for r in q("SELECT run_id, tanker_id, run_date, run_no, litres, t_depart, t_arrive, t_unload_end FROM mc_tanker_runs")}
    by_day = {}
    for r in runs.values():
        by_day.setdefault(r[2], []).append(r)
    for dd, rs in by_day.items():
        if dd < first or dd > last_full:
            continue
        per_tk = {}
        for r in rs:
            per_tk[r[1]] = per_tk.get(r[1], 0) + 1
        if len(rs) != up["tankers_per_day"] or len(per_tk) != len(up["tanker_ids"]) or max(per_tk.values()) > 2 or \
                any(not up["tanker_litres_min"] <= r[4] <= up["tanker_litres_max"] for r in rs):
            probs.append("%s: %d runs, %s" % (dd, len(rs), per_tk))
    iv = sorted((r[6], r[7]) for r in runs.values() if r[7])
    if any(sum(1 for a, b in iv if a <= t < b) > up["tanker_bays"] for t, _ in iv):
        probs.append("more tankers unloading than bays")
    pk = q("SELECT run_id, SUM(litres), MIN(t_pickup), MAX(t_pickup), MAX(temp_c), MIN(temp_c), COUNT(DISTINCT farm_sample_id), COUNT(*) "
           "FROM mc_farm_pickups GROUP BY 1")
    for rid, lit, a, b, tmax, tmin, nsid, n in pk:
        r = runs[rid]
        if lit != r[4] or not (r[5] < a <= b < r[6]) or tmax > 8.0 or tmin < 0 or nsid != n:
            probs.append("%s: pickups %s L, %s..%s, %s..%s C" % (rid, lit, a, b, tmin, tmax))
    nsamp = one(conn, "SELECT COUNT(DISTINCT farm_sample_id) FROM mc_farm_pickups")
    npick = one(conn, "SELECT COUNT(*) FROM mc_farm_pickups")
    it = q("SELECT run_id, COUNT(*), SUM(test='antibiotic' AND result='negative'), MAX(CASE WHEN test='temperature' THEN value END) FROM mc_intake_tests GROUP BY 1")
    bad_it = [x for x in it if x[1] != len(INTAKE_TESTS) or x[2] != 1 or x[3] > 10.0]
    links = q("SELECT x.lot_id, m.t_start, t.t_unload_end FROM mes_consumption x JOIN mes_make_orders m ON m.make_lot_id=x.lot_id "
              "JOIN mc_tanker_runs t ON t.run_id=x.input_lot_id WHERE x.input_type='tanker_run'")
    bad_ln = [x for x in links if not x[2] or x[2] > x[1]]
    m14 = q("SELECT m.kg, p.litres FROM mes_make_orders m JOIN mes_pasteurisation p USING (make_lot_id) WHERE m.make_lot_id='M2609-14'")
    m14r = [r[0] for r in q("SELECT input_lot_id FROM mes_consumption WHERE lot_id='M2609-14' AND input_type='tanker_run' ORDER BY 1")]
    ok = (not probs and not bad_lp and not bad_it and not bad_ln and nsamp == npick and m14 == [(2030, 20300)]
          and m14r == ["T-1031/2026-09-20/1", "T-1053/2026-09-20/1"])
    ck.line("E  milk: %d make orders, %d a day on every day from %s to %s, all starting 06:00 to 17:30; milk a day %.2f to %.2f L per kg of cheese "
            "made (the simulator's run-in Day -8: %.3f), every make-lot heated %.1f to %.1f L per kg; 16 runs a day by 9 tankers (2 at most each), at most 2 unloading at once; farm "
            "litres metered and summing to the run, tank at most %.1f C, %d distinct sample bottles; 4 intake tests a run, antibiotics negative; "
            "every make-lot made from runs unloaded before it; M2609-14 2,030 kg from 20,300 L of T-1031/2026-09-20/1 and T-1053/2026-09-20/1"
            % (len(mo), W.mpd, first, last_full, min(ratios), max(ratios), W.run_in_ratio, min(x[1] / x[2] for x in lp), max(x[1] / x[2] for x in lp),
               max(p[4] for p in pk), nsamp), ok, "; ".join(probs[:4]) + str(bad_lp[:1] + bad_it[:1] + bad_ln[:1]) + str(m14) + str(m14r))
    # ---- F: equipment master, work orders, drain findings confirmed
    eqs = {r[0] for r in q("SELECT equipment_id FROM cmms_equipment")}
    used = {r[0] for r in q("SELECT slicer_id FROM mes_pack_runs WHERE slicer_id IS NOT NULL UNION SELECT line_id FROM mes_pack_runs "
                             "UNION SELECT vat_id FROM mes_make_orders UNION SELECT pasteuriser_id FROM mes_pasteurisation UNION SELECT equipment_id "
                             "FROM cip_manual_cleans UNION SELECT equipment_id FROM lims_samples WHERE equipment_id IS NOT NULL UNION SELECT equipment_id "
                             "FROM cmms_work_orders UNION SELECT equipment_id FROM cip_cycles")}
    wo = q("SELECT wo_type, notification_type, order_type FROM cmms_work_orders")
    wo_ok = all((t, nt, ot) in (("repair", "M2", "PM01"), ("inspection", "M1", "PM03")) for t, nt, ot in wo)
    vats = {r[0] for r in q("SELECT equipment_id FROM cmms_work_orders WHERE equipment_id LIKE 'VAT-%'")}
    fv2 = q("SELECT r.stage, r.result, r.listeria_spp, r.species, r.t_issued > v1.t_issued FROM lims_results r JOIN lims_results v1 "
            "ON v1.result_id=r.supersedes JOIN lims_samples s ON s.sample_id=r.sample_id WHERE s.zone=3 AND r.version=2")
    week_wo = q("SELECT wo_no, equipment_id, wo_type, note, t_opened, t_closed FROM cmms_work_orders WHERE t_opened >= ? ORDER BY wo_no", (WEEK0,))
    wo_ok = wo_ok and [r[1:] for r in week_wo] == [tuple(x) for x in WEEK_WO] and [r[0] for r in week_wo] == ["%04d" % n for n in range(61, 70)]
    ok = (used <= eqs and wo_ok and len(fv2) == len(FINDINGS) and all(x == ("confirmed", "not_detected", "detected", DRAIN_SPECIES, 1) for x in fv2))
    ck.line("F  equipment master of %d items covers every machine, line, hall, vat and pasteuriser used; work orders carry a notification and order "
            "type (M2/PM01 repair, M1/PM03 inspection) and the planner uses %d of the 8 vats; the 9 jobs of the simulator week are "
            "0061 to 0069 as before, none on slicer 3 or line 3; the %d drain findings are confirmed two days later "
            "as %s, L. monocytogenes not detected" % (len(eqs), len(vats), len(fv2), DRAIN_SPECIES), ok, str(sorted(used - eqs)) + str(fv2[:1]))


def rec_time(conn, ref):
    """The recorded time of the layer 1 record a reference names ('table:id'), or None when it does not exist."""
    t, _, rid = ref.partition(":")
    if t not in SRC_ID:
        return None
    r = conn.execute("SELECT %s FROM %s WHERE %s = ?" % (",".join(REC_COLS[t]), t, SRC_ID[t]), (rid,)).fetchone()
    return max(x for x in r if x) if r else None


def qms_checks(ck, conn, W):
    """Q: the quality system and the batch status (spec 5.9, 15 Nov 2026). Store decisions, never calculated answers."""
    al = ALARMS[W.alarm]
    sc = W.sim["scenarios"][al["scenario"]]
    q = lambda sql, p=(): conn.execute(sql, p).fetchall()
    vers = sc["notice"]["versions"]
    t_alarm = m2iso(sc["alarmT"])
    first_sign = m2iso(min(v["signT"] for v in vers))
    # Q1: the decisions are copies of the scenario: each signed scope version (lots, time), the hold at the alarm and the
    # releases; the hold and release decisions equal the erp_stock_status rows, which carry the SAP movement types
    probs = []
    recs = q("SELECT decision_id, decision_type, version, t_signed, supersedes FROM qms_decisions WHERE decision_type IN ('withdraw','recall') ORDER BY version")
    if len(recs) != len(vers):
        probs.append("%d scope decisions for %d scope versions" % (len(recs), len(vers)))
    prev = None
    for (did, typ, ver, ts, sup), v, s in zip(recs, vers, sc["scopes"]):
        lots = sorted(x[0] for x in q("SELECT lot_id FROM qms_decision_lots WHERE decision_id=?", (did,)))
        signed = sorted(l for l, g in s["groups"].items() if g["g"] != "clear")
        if lots != sorted(v["lots"]) or lots != signed:
            probs.append("%s v%d: %d lots, the scenario signed %d" % (did, ver, len(lots), len(signed)))
        if ts != m2iso(v["signT"]) or ts != m2iso(s["signT"]) or sup != prev:
            probs.append("%s: signed %s, supersedes %s" % (did, ts, sup))
        prev = did
    hold = q("SELECT l.lot_id, d.t_signed, d.decision_id FROM qms_decisions d JOIN qms_decision_lots l USING (decision_id) WHERE d.decision_type='hold' ORDER BY 1")
    ss_h = q("SELECT lot_id, t_effective, decision_id, movement_type, stock_type_from, stock_type_to, case_id FROM erp_stock_status WHERE status='hold' ORDER BY 1")
    rel = q("SELECT l.lot_id, d.t_signed, d.decision_id FROM qms_decisions d JOIN qms_decision_lots l USING (decision_id) WHERE d.decision_type='release' ORDER BY 1")
    ss_r = q("SELECT lot_id, t_effective, decision_id, movement_type, stock_type_from, stock_type_to, case_id FROM erp_stock_status WHERE status='release' ORDER BY 1")
    ok_h = hold == [x[:3] for x in ss_h] and all(x[3:] == ("344", "unrestricted", "blocked", CASE_ID) for x in ss_h) \
        and [x[0] for x in hold] == sorted(sc["held"]) and all(x[1] == t_alarm for x in hold)
    ok_r = rel == [x[:3] for x in ss_r] and all(x[3:] == ("343", "blocked", "unrestricted", CASE_ID) for x in ss_r) \
        and [x[0] for x in rel] == sorted(l for l, v in sc["held"].items() if v == "released")
    acts = {x[0] for x in q("SELECT DISTINCT action FROM qms_decision_lots")}
    mism = one(conn, "SELECT COUNT(*) FROM qms_decision_lots l JOIN qms_decisions d USING (decision_id) WHERE l.action != d.decision_type OR l.t_recorded != d.t_signed")
    ck.line("Q1 decisions copied from the scenario: %d scope version(s) (%s), the hold of %d lots at %s and %d release(s) equal the erp_stock_status rows "
            "(344 unrestricted to blocked, 343 back); actions used: %s" % (len(recs), ", ".join("%s v%d %s %d lots" % (r[0], r[2], r[3], len(v["lots"])) for r, v in zip(recs, vers)),
                                                                          len(hold), t_alarm, len(rel), ", ".join(sorted(acts))),
            not probs and ok_h and ok_r and acts <= set(DECISION_ACTIONS) and mism == 0, "; ".join(probs[:3]) + " hold %s release %s" % (ok_h, ok_r))
    # Q2: every decision lot has an action from the fixed list and a basis that names an existing record recorded at or
    # before the signature; so do the decision's evidence list and the records an action or a non-conformance names
    bad = []
    for did, lot, b, more, ts in q("SELECT l.decision_id, l.lot_id, l.basis_ref, l.basis_more, d.t_signed FROM qms_decision_lots l JOIN qms_decisions d USING (decision_id)"):
        for rf in [b] + json.loads(more or "[]"):
            t = rec_time(conn, rf)
            if t is None or t > ts:
                bad.append((did, lot, rf, t))
    for did, refs, ts in q("SELECT decision_id, evidence_refs, t_signed FROM qms_decisions"):
        for rf in json.loads(refs):
            t = rec_time(conn, rf)
            if t is None or t > ts:
                bad.append((did, rf, t))
    for sid, refs, tr in q("SELECT status_id, refs, t_recorded FROM qms_action_status WHERE refs IS NOT NULL"):
        for rf in json.loads(refs):
            t = rec_time(conn, rf)
            if t is None or t > tr:
                bad.append((sid, rf, t))
    for sid, rf, tr in q("SELECT status_id, ref, t_recorded FROM qms_nc_status UNION ALL SELECT nc_id, source_ref, t_recorded FROM qms_nonconformances "
                         "UNION ALL SELECT case_id, trigger_ref, t_recorded FROM qms_cases"):
        t = rec_time(conn, rf)
        if t is None or t > tr:
            bad.append((sid, rf, t))
    kinds = q("SELECT substr(basis_ref, 1, instr(basis_ref, ':') - 1), COUNT(*) FROM qms_decision_lots GROUP BY 1 ORDER BY 1")
    ck.line("Q2 every decision lot has an action from %s and a basis record that exists and was recorded at or before the signature (%s); so do evidence "
            "lists, action records and non-conformance records" % ("/".join(DECISION_ACTIONS), ", ".join("%s %d" % k for k in kinds)),
            not bad and one(conn, "SELECT COUNT(*) FROM qms_decision_lots WHERE action NOT IN (%s)" % ",".join("'%s'" % a for a in DECISION_ACTIONS)) == 0,
            str(bad[:3]))
    # Q3: the as-of rule. Before the first scope signature the case system shows only the case, its first statuses, the
    # stock hold decision, the actions taken at the alarm and the first notice to the authority (which names no lot);
    # no decision, decision lot, restricted batch, notice or reply is visible before its own recorded time
    srcs = "(r.source_table LIKE 'qms_%' OR r.source_table = 'erp_batch_status')"
    before = add_min(first_sign, -1)
    seen = {}
    bad3 = []
    for r in as_of(conn, "trk_events", before, srcs + " AND r.t_recorded >= ?", (t_alarm,)):
        d = json.loads(r["detail"]) if r["detail"] else {}
        et = r["event_type"]
        ok = (et in ("case_opened", "batch_unrestricted", "action_opened", "action_status")
              or (et == "case_status" and d.get("status") in ("open", "contained"))
              or (et == "decision_signed" and d.get("decision_type") == "hold")
              or (et == "authority_notified" and d.get("lots") == []))
        if et == "action_opened" and d.get("kind") not in ("containment", "correction"):
            ok = False
        seen[et] = seen.get(et, 0) + 1
        if not ok:
            bad3.append((et, r["source_record_id"]))
    for r in as_of(conn, "trk_evidence", before, srcs):
        if (r["kind"], r["value"]) not in (("decision", "hold"), ("batch_status", "unrestricted")):
            bad3.append((r["kind"], r["value"], r["source_record_id"]))
    watched = ("qms_decisions", "qms_decision_lots", "qms_notices", "qms_replies", "qms_recall_lines", "qms_recall_line_status")
    rows = [r for t in ("trk_events", "trk_evidence") for r in conn.execute(
        "SELECT source_table, source_record_id, t_recorded, row_id FROM %s WHERE source_table IN (%s) OR (source_table='erp_batch_status' AND "
        "source_record_id IN (SELECT status_id FROM erp_batch_status WHERE status='restricted'))" % (t, ",".join("'%s'" % x for x in watched)))]
    for t in sorted({r[2] for r in rows}):
        early = {(r["source_table"], r["source_record_id"]) for tab in ("trk_events", "trk_evidence") for r in as_of(conn, tab, add_min(t, -1), srcs)}
        for st, sid, tr, _ in rows:
            if tr == t and (st, sid) in early:
                bad3.append(("visible early", st, sid))
            if tr == t and rec_time(conn, "%s:%s" % (st, sid)) != tr:
                bad3.append(("recorded time differs", st, sid))
    ck.line("Q3 as of %s (one minute before the first scope signature) the case system shows only %s; no decision, decision lot, restricted batch, notice, "
            "reply or recall line is visible before its own recorded time (%d rows, %d times)" % (
                before, ", ".join("%s %d" % kv for kv in sorted(seen.items())), len(rows), len({r[2] for r in rows})),
            not bad3 and seen.get("case_opened") == 1 and seen.get("decision_signed") == 1, str(bad3[:4]))
    # Q4: notices and replies. Every customer that received a lot acted on by the signature has one notice for that
    # version, listing exactly its delivery lines; no notice names a lot the customer did not receive; packs and trucks per
    # customer equal the scenario's notice version; the authority and public notices sit at the scenario's step times.
    # No reply precedes its notice; a reported quantity never exceeds the packs delivered on that line.
    probs = []
    for (did, typ, ver, ts, _), v in zip(recs, vers):
        want = {}
        for g, dl, ln, lot, packs, truck in q("SELECT d.customer_gln, l.delivery_id, l.line_no, l.lot_id, l.packs, d.truck_id FROM erp_delivery_lines l "
                                             "JOIN erp_deliveries d USING (delivery_id) WHERE d.t_goods_issue <= ? AND l.lot_id IN (SELECT lot_id FROM "
                                             "qms_decision_lots WHERE decision_id=?)", (ts, did)):
            want.setdefault(g, set()).add((dl, ln, lot, packs, truck))
        got = {}
        for nid, g, tsent in q("SELECT notice_id, recipient_gln, t_sent FROM qms_notices WHERE decision_id=? AND recipient_type='customer'", (did,)):
            if g in got or tsent != ts:
                probs.append("%s: second notice or wrong time for %s" % (nid, g))
            got[g] = {(r[0], r[1], r[2], r[3], one(conn, "SELECT truck_id FROM erp_deliveries WHERE delivery_id=?", (r[0],)))
                      for r in q("SELECT delivery_id, delivery_line_no, lot_id, packs FROM qms_notice_lines WHERE notice_id=?", (nid,))}
        if got != want:
            probs.append("%s: notices for %s, deliveries to %s" % (did, sorted(got), sorted(want)))
        for c in v["customers"]:
            g = c["location"]
            if sum(x[3] for x in got.get(g, ())) != c["packs"] or {x[4] for x in got.get(g, ())} != set(c["trucks"]):
                probs.append("%s %s: packs or trucks differ from the scenario" % (did, g))
    steps = [(m2iso(s["t"]), s["to"]) for s in sc["notice"]["steps"] if s["to"] in ("Food authority", "The public")]
    auth = q("SELECT t_sent, CASE recipient_type WHEN 'authority' THEN 'Food authority' ELSE 'The public' END FROM qms_notices "
             "WHERE recipient_type IN ('authority','public') ORDER BY t_sent, notice_id")
    if sorted(auth) != sorted(steps):
        probs.append("authority and public notices %s, scenario steps %s" % (auth, steps))
    first = q("SELECT t_sent, (SELECT COUNT(*) FROM qms_notice_lines l WHERE l.notice_id=n.notice_id) FROM qms_notices n WHERE recipient_type='authority' ORDER BY t_sent LIMIT 1")
    if first != [(t_alarm, 0)]:
        probs.append("first authority notice %s" % first)
    for (did, typ, ver, ts, _), v in zip(recs, vers):
        lots = sorted(x[0] for x in q("SELECT l.lot_id FROM qms_notice_lines l JOIN qms_notices n USING (notice_id) WHERE n.decision_id=? AND n.recipient_type='authority'", (did,)))
        if lots != sorted(v["lots"]):
            probs.append("%s: the authority update names %d lots" % (did, len(lots)))
    early = one(conn, "SELECT COUNT(*) FROM qms_replies r JOIN qms_notices n USING (notice_id) WHERE r.t_received < n.t_sent OR r.from_gln != n.recipient_gln")
    over = one(conn, "SELECT COUNT(*) FROM qms_reply_lines y JOIN qms_replies r USING (reply_id) LEFT JOIN qms_notice_lines n ON n.notice_id=r.notice_id "
                     "AND n.line_no=y.line_no WHERE n.notice_id IS NULL OR n.delivery_id != y.delivery_id OR n.lot_id != y.lot_id OR y.packs_on_hand > n.packs "
                     "OR y.packs_on_hand > (SELECT packs FROM erp_delivery_lines e WHERE e.delivery_id=y.delivery_id AND e.line_no=y.delivery_line_no)")
    cn = q("SELECT n.notice_id, (SELECT COUNT(*) FROM qms_replies r WHERE r.notice_id=n.notice_id AND r.reply_type='acknowledged'), "
           "(SELECT COUNT(*) FROM qms_replies r WHERE r.notice_id=n.notice_id AND r.reply_type='stock_report') FROM qms_notices n WHERE recipient_type='customer'")
    miss_ack = [x[0] for x in cn if x[1] == 0]
    miss_rep = [x[0] for x in cn if x[2] == 0]
    # recall lines: one per delivery line of a lot acted on, issued by the first decision that names it; statuses point to
    # the notice or reply that moved them, at its time; no delivery of a restricted lot after the restriction
    want_rl = {r for r in q("SELECT l.delivery_id, l.line_no FROM erp_delivery_lines l JOIN erp_deliveries d USING (delivery_id) JOIN qms_decision_lots x "
                           "ON x.lot_id=l.lot_id JOIN qms_decisions y USING (decision_id) WHERE y.decision_type IN ('withdraw','recall') AND d.t_goods_issue <= y.t_signed")}
    got_rl = q("SELECT delivery_id, delivery_line_no FROM qms_recall_lines")
    bad_st = one(conn, "SELECT COUNT(*) FROM qms_recall_line_status s LEFT JOIN qms_notices n ON n.notice_id=s.ref_id LEFT JOIN qms_replies r ON r.reply_id=s.ref_id "
                       "WHERE COALESCE(n.t_sent, r.t_received) IS NULL OR COALESCE(n.t_sent, r.t_received) != s.t_recorded "
                       "OR (s.status='notified') != (n.notice_id IS NOT NULL)")
    late = one(conn, "SELECT COUNT(*) FROM erp_delivery_lines l JOIN erp_deliveries d USING (delivery_id) JOIN erp_batch_status b ON b.batch=l.lot_id "
                     "AND b.status='restricted' WHERE d.t_goods_issue > b.t_effective")
    ck.line("Q4 every customer that received a lot acted on has one notice per decision version listing exactly its delivery lines (packs and trucks "
            "as in the scenario); authority and public notices at the scenario's step times, the first one naming no lot; no reply before its "
            "notice; on hand never above delivered; %d recall lines, one per delivery line; no delivery of a restricted lot after the restriction" % len(got_rl),
            not probs and early == 0 and over == 0 and set(got_rl) == want_rl and len(got_rl) == len(want_rl) and bad_st == 0 and late == 0,
            "; ".join(probs[:3]) + " early %s over %s lines %d/%d status %s late %s" % (early, over, len(got_rl), len(want_rl), bad_st, late))
    ck.line("Q5 replies at the end of the data (%s): %d of %d customer notices acknowledged, %d with a stock report; still missing: acknowledgement %s, "
            "stock report %s" % (W.END_ISO, len(cn) - len(miss_ack), len(cn), len(cn) - len(miss_rep), ", ".join(miss_ack) or "none",
                                 ", ".join(miss_rep) or "none"),
            len(miss_ack) == 0 and len(miss_rep) < len(cn))
    # Q6: the non-conformances are the routine findings (lims.findings), each raised at its report and closed by the
    # negative re-swab report; its correction (the re-clean) is done by that clean and verified by that re-swab
    fr = findings_of(conn)
    ncs = q("SELECT nc_id, source_ref, equipment_id, site, t_raised FROM qms_nonconformances ORDER BY t_raised")
    bad6 = []
    for f, n in zip(fr, ncs):
        rs = f["reswabs"][0] if f["reswabs"] else {}
        cl = f["recleans"][0] if f["recleans"] else {}
        st = q("SELECT status, ref, t_effective FROM qms_nc_status WHERE nc_id=? ORDER BY seq", (n[0],))
        acs = q("SELECT s.status, s.refs, s.t_effective FROM qms_actions a JOIN qms_action_status s USING (action_id) WHERE a.parent_id=? ORDER BY s.seq", (n[0],))
        if n[1:] != (rref("lims_results", f["report_id"] + "/v1"), f["equipment_id"], f["site"], f["t_issued"]) or \
                st != [("open", n[1], f["t_issued"]), ("closed", rref("lims_results", rs.get("report_id", "") + "/v1"), rs.get("t_issued"))] or \
                [(a[0], a[2]) for a in acs] != [("open", f["t_issued"]), ("done", cl.get("t_end")), ("verified", rs.get("t_issued"))] or \
                json.loads(acs[1][1]) != [rref("cip_manual_cleans", cl.get("clean_id", ""))]:
            bad6.append(n[0])
    ck.line("Q6 the %d non-conformances are the routine findings of lims.findings, each raised at its report and closed by the negative re-swab report; "
            "the re-clean is the correction, verified by that re-swab" % len(ncs), len(fr) == len(ncs) == 3 and not bad6, str(bad6))
    # Q7: batch master and batch status: every pack run is a batch, unrestricted from its start; a withdraw or recall
    # decision sets it restricted at the signature (superseding the unrestricted row); nothing else is restricted
    nb = one(conn, "SELECT COUNT(*) FROM erp_batches b JOIN mes_pack_runs r ON r.lot_id=b.batch AND r.t_start=b.t_produced AND r.best_before=b.best_before")
    nu = one(conn, "SELECT COUNT(*) FROM erp_batch_status s JOIN mes_pack_runs r ON r.lot_id=s.batch AND r.t_start=s.t_effective WHERE s.status='unrestricted' AND s.supersedes IS NULL")
    want_r = {(l, t, d) for l, t, d in q("SELECT l.lot_id, MIN(d.t_signed), d.decision_id FROM qms_decision_lots l JOIN qms_decisions d USING (decision_id) "
                                        "WHERE d.decision_type IN ('withdraw','recall') GROUP BY l.lot_id HAVING d.t_signed = MIN(d.t_signed)")}
    got_r = {(l, t, d) for l, t, d in q("SELECT batch, t_effective, decision_id FROM erp_batch_status WHERE status='restricted'")}
    sup_ok = one(conn, "SELECT COUNT(*) FROM erp_batch_status s JOIN erp_batch_status u ON u.status_id=s.supersedes AND u.batch=s.batch AND u.status='unrestricted' "
                       "WHERE s.status='restricted'") == len(got_r)
    nruns = one(conn, "SELECT COUNT(*) FROM mes_pack_runs")
    ck.line("Q7 %d batches, one per pack run, unrestricted from the start of production; %d restricted at the signature of the first withdraw or recall "
            "decision that names them, each superseding its unrestricted row" % (nb, len(got_r)),
            nb == nruns == nu == one(conn, "SELECT COUNT(*) FROM erp_batches") and got_r == want_r and sup_ok, "%d %d %d" % (nb, nu, nruns))


# ---------------------------------------------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--days", type=int, default=90, help="days of history before Day -7 (default 90)")
    ap.add_argument("--alarm", default="all", choices=["A", "C", "all"], help="alarm world to build (default: all)")
    ap.add_argument("--check", action="store_true", help="build each world twice into a temp folder and run the checks")
    ap.add_argument("--out", default=None, help="database path (one alarm only; default deck/data/records/<the alarm's file>)")
    ap.add_argument("--js", default=str(OUT_JS), help="tracking.js path (written from alarm A's world only)")
    a = ap.parse_args()
    alarms = ["A", "C"] if a.alarm == "all" else [a.alarm]
    if a.out and len(alarms) > 1:
        ap.error("--out needs a single --alarm")
    if a.check:
        n = run_checks(a.days, alarms)
        print("\n%s" % ("all checks passed" if n == 0 else "%d check(s) FAILED" % n))
        return 1 if n else 0
    for al in alarms:
        out = a.out or str(OUT_DIR / ALARMS[al]["file"])
        conn, W = build_db(out, a.days, al)
        print("alarm %s: %s (%d bytes), content hash %s" % (al, out, os.path.getsize(out), content_hash(conn)))
        for t in list(L1) + list(L2) + ["trk_dictionary"]:
            print("  %-22s %7d" % (t, one(conn, "SELECT COUNT(*) FROM %s" % t)))
        if al == "A":
            # tracking.js is alarm A's world (spec section 2); alarm C has no extract
            write_tracking_js(conn, W, a.js)
            print("tracking.js: %s (%d bytes), sha256 %s" % (a.js, os.path.getsize(a.js),
                                                             hashlib.sha256(Path(a.js).read_bytes()).hexdigest()))
        conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
