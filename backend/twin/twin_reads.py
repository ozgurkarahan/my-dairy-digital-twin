"""twin_reads (moved from twin_server.py, #142 step 9b)."""
from contextlib import closing
from datetime import date
from datetime import datetime
from datetime import timedelta
import importlib
import json
import os
import sqlite3
import sys
try:
    from . import twin_paths as paths
except ImportError:
    import twin_paths as paths
import query_records as records
try:
    from . import twin_rules as rules
except ImportError:
    import twin_rules as rules
try:
    from . import twin_engine as engine
except ImportError:
    import twin_engine as engine
try:
    from .twin_state import APIError, LOG, _connect
except ImportError:
    from twin_state import APIError, LOG, _connect


def _sort(rows):
    return sorted(rows, key=lambda r: json.dumps(r, sort_keys=True, ensure_ascii=True))


def dictionary(as_of):
    """Schema metadata has no as-of dimension (stage 1 decision 3)."""
    records._check_asof(as_of)
    return _sort([dict(r) for r in records._conn().execute("SELECT * FROM trk_dictionary")])


def events(from_, to, as_of, subject=None):
    where, params = "t_event >= ? AND t_event <= ?", [from_, to]
    if subject:
        where += " AND subject_id = ?"
        params.append(subject)
    return _sort(rules._visible("trk_events", as_of, where, params))


# Stage 7 agent readings: the hand cleans of one machine, and a short form of the scope.
CLEANS_MAX_DAYS = 14
VERIFIED_BY = "calculated by rule: twin_rules exact clean test at as_of (the same test the scope uses)"
SCOPE_ASSUMPTIONS = [
    "The affected window starts at the end of the last verified deep clean completed before the sample "
    "was taken (swab) or before the named pack lot's run started (pack).",
    "Whether a clean is verified is fixed as known at the trigger's first report; later evidence that "
    "would narrow the scope is only offered in narrowing_available.",
    "A verified clean: deep, completed, signed, every step signed, pre-start visual and surface hygiene "
    "checks passed, and an exact negative check swab after the clean at every required site.",
    "The window ends at as_of, or at the earliest production hold on the machine, its line or hall "
    "effective at or after the first report and not lifted.",
    "Offcuts from an affected lot make every lot grated on that grater affected until its next verified "
    "clean; grated lots with a missing offcut sheet are uncertain.",
]


def _minutes(start, end):
    if not start or not end:
        return None
    return int((datetime.strptime(end, "%Y-%m-%dT%H:%M") -
                datetime.strptime(start, "%Y-%m-%dT%H:%M")).total_seconds() // 60)


def cleans(equipment, from_, to, as_of):
    """Hand cleans of one machine whose start lies in [from_, to], as visible at as_of."""
    out = []
    for c in records.cip_cleans(equipment, from_, to, as_of):
        if not c["t_start"] or not from_ <= c["t_start"] <= to:
            continue
        detail = (c.get("clean") or {}).get("detail") or {}
        verdict = rules.clean_verification(c, as_of)
        out.append({
            "clean_id": c["clean_id"], "equipment": c["equipment"], "clean_type": c["clean_type"],
            "t_start": c["t_start"], "t_end": c["t_end"],
            "t_recorded_start": c["t_recorded_start"], "t_recorded_end": c["t_recorded_end"],
            "planned_minutes": c["planned_minutes"], "actual_minutes": _minutes(c["t_start"], c["t_end"]),
            "signed_by": c["signed_by"], "reason": detail.get("reason"),
            "steps": c["steps"], "steps_not_signed": c["steps_not_signed"],
            "pre_start_checks": _sort([{"value": r["value"], "t_event": r["t_event"], "t_recorded": r["t_recorded"],
                                        "record": r["source_record_id"]} for r in c["pre_start_checks"]]),
            "check_swabs": _sort([{
                "sample": (s.get("detail") or {}).get("sample"), "site": (s.get("detail") or {}).get("site"),
                "result": s["value"], "listeria_spp": (s.get("detail") or {}).get("listeria_spp"),
                "stage": s.get("stage"), "report_id": s["report_id"], "t_taken": s["t_event"],
                "t_recorded": s["t_recorded"]} for s in c["linked_swab_results"]]),
            "verification": {"verified": verdict["verified"], "reasons": verdict["reasons"],
                             "known_at": verdict["known_at"], "by": VERIFIED_BY},
        })
    return sorted(out, key=lambda c: (c["t_start"], c["clean_id"]))


def _brief_clean(clean):
    if not clean:
        return None
    return {key: clean.get(key) for key in ("clean_id", "clean_type", "t_start", "t_end", "signed_by",
                                            "steps_not_signed", "verified_known_at", "verification_evidence")}


def scope_brief(full):
    """The same scope decision without per-lot evidence (stage 7, for agents)."""
    trigger = full.get("trigger") or {}
    evidence = trigger.get("evidence") or {}
    detail = evidence.get("detail") or {}
    groups = full.get("groups") or {}
    return {
        "brief": True,
        "note": "Short form of the rule's scope: the same lots and windows, without per-lot evidence and "
                "without the clear lots. Ask without brief for the full answer.",
        "as_of": full.get("as_of"), "phase": full.get("phase"), "counts": full.get("counts"),
        "layout_source": full.get("layout_source"),
        "trigger": {key: trigger.get(key) for key in (
            "sample_id", "report_id", "classification", "kind", "equipment", "lot_id", "zone",
            "product_contact", "contact_basis", "notes", "t_recorded")} | {
            "site": detail.get("site"), "t_taken": evidence.get("t_event"), "result": evidence.get("value")},
        "assumptions": SCOPE_ASSUMPTIONS,
        "windows": [{key: w.get(key) for key in ("machine", "from", "to", "cutoff", "from_basis", "running",
                                                  "stop_basis")} | {"clean": _brief_clean(w.get("clean"))}
                    for w in full.get("windows") or []],
        "grater_windows": full.get("grater_windows"),
        "uncertainty_windows": full.get("uncertainty_windows"),
        "named_pack_offcut_bound": full.get("named_pack_offcut_bound"),
        "narrowing_available": full.get("narrowing_available"),
        "clearance_available": full.get("clearance_available"),
        "confirmation": full.get("confirmation"),
        "groups": {group: [{"lot": lot, "why": (groups.get(lot) or {}).get("why")} for lot in full.get(group) or []]
                   for group in ("affected", "uncertain", "suspect")},
    }


def pallet_location(pallet, as_of):
    """Last recorded chain to a customer door, never an inferred GPS position."""
    links = rules._visible(
        "trk_links", as_of, "link_type='on_pallet' AND to_id=?", (pallet,))
    lots = sorted({r["from_id"] for r in links})
    pallets = [p for lot in lots for p in records.wms_pallets(lot, as_of)
               if p["pallet_id"] == pallet]
    trucks = sorted({p["truck_id"] for p in pallets if p["truck_id"]})
    return {
        "pallet_id": pallet, "as_of": as_of, "pallets": pallets,
        "transport": [records.tms_shipment(t, as_of) for t in trucks],
        "deliveries": _sort([d for lot in lots for d in records.erp_deliveries(lot, as_of)
                             if d["truck_id"] in trucks]),
    }


def _plant_equipment(as_of):
    """The equipment master is newer than _visible's fixed table allow-list."""
    conn = records._conn()
    if not conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='trk_equipment'").fetchone():
        return None
    return _sort([records._row(r) for r in conn.execute(
        "SELECT r.* FROM trk_equipment r LEFT JOIN "
        "(SELECT DISTINCT source_table, supersedes FROM trk_equipment "
        "WHERE supersedes IS NOT NULL AND t_recorded <= ?) s "
        "ON s.source_table=r.source_table AND s.supersedes=r.source_record_id "
        "WHERE r.t_recorded <= ? AND s.supersedes IS NULL "
        "AND r.valid_from <= ? AND (r.valid_to IS NULL OR r.valid_to > ?)",
        (as_of, as_of, as_of, as_of))])


def _plant_runs(lot_type, lots, events, as_of):
    grouped = {}
    for row in lots:
        if row["lot_type"] == lot_type:
            grouped.setdefault(row["lot_id"], {"lot": None, "events": []})["lot"] = row
    for row in events:
        if row["subject_type"] == lot_type and row["event_type"] in ("run_start", "run_end", "stop"):
            grouped.setdefault(row["subject_id"], {"lot": None, "events": []})["events"].append(row)
    out = []
    for lot_id, group in sorted(grouped.items()):
        by_kind = {kind: _sort([r for r in group["events"] if r["event_type"] == kind])
                   for kind in ("run_start", "run_end", "stop")}
        ends = [r for r in group["events"] if r["event_type"] == "run_end"
                and r["t_event"] <= as_of and r["qty"] is not None]
        end = max(ends, key=lambda r: (r["t_event"], r["t_recorded"], r["source_record_id"]),
                  default=None)
        # No tracking field records a production rate. In particular, a later
        # completion must not be used to manufacture a rate for an earlier clock.
        progress = {
            "qty": end["qty"] if end else None,
            "unit": end["unit"] if end else None,
            "basis": "recorded" if end else "unknown",
            "reason": "Visible run_end quantity." if end else
                      "No completed quantity or production rate is recorded at this clock.",
        }
        out.append({"lot_id": lot_id, "lot": group["lot"],
                    "run_start": by_kind["run_start"], "run_end": by_kind["run_end"],
                    "stops": by_kind["stop"], "progress": progress})
    return out


def _minus_days(as_of, days):
    return (datetime.strptime(as_of, "%Y-%m-%dT%H:%M") - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M")


def plant(as_of, window_days=None):
    """Named screen reading: visible tracking facts, never simulator answers.

    window_days (parity build): the heavy lists only hold rows whose t_event lies in the last n days
    before as_of (lot groups: the lot or one of its run events). stock and equipment stay whole."""
    records._check_asof(as_of)
    if window_days is None:
        lots = rules._visible("trk_lots", as_of,
                                "lot_type IN ('pack_lot','make_lot','tanker_run')")
        pickups = rules._visible("trk_links", as_of, "link_type='collected_from'")
        event_rows = rules._visible(
            "trk_events", as_of,
            "subject_type IN ('pack_lot','make_lot','delivery','shipment') "
            "OR event_type='production_hold'")
        stock_rows = event_rows
        deliveries = rules._visible("trk_deliveries", as_of)
    else:
        cutoff = _minus_days(as_of, window_days)
        margin = _minus_days(cutoff, 2)  # a lot that started before the window but has events in it
        lots = rules._visible("trk_lots", as_of,
                                "lot_type IN ('pack_lot','make_lot','tanker_run') AND t_event>=?", (margin,))
        pickups = rules._visible("trk_links", as_of, "link_type='collected_from' AND t_event>=?", (cutoff,))
        event_rows = rules._visible(
            "trk_events", as_of,
            "(subject_type IN ('pack_lot','make_lot','delivery','shipment') "
            "OR event_type='production_hold') AND t_event>=?", (margin,))
        stock_rows = rules._visible(
            "trk_events", as_of, "event_type IN ('stock_in','stock_out','hold','release') AND "
            "(subject_type IN ('pack_lot','make_lot','delivery','shipment') OR event_type='production_hold')")
        deliveries = rules._visible("trk_deliveries", as_of, "t_event>=?", (cutoff,))
    equipment = _plant_equipment(as_of)
    if window_days is not None:
        def recent(group):
            rows = [group["lot"]] if group["lot"] else []
            rows += group["run_start"] + group["run_end"] + group["stops"]
            return any(r["t_event"] >= cutoff for r in rows)
        pack_runs = [g for g in _plant_runs("pack_lot", lots, event_rows, as_of) if recent(g)]
        make_runs = [g for g in _plant_runs("make_lot", lots, event_rows, as_of) if recent(g)]
        lots = [r for r in lots if r["lot_type"] != "tanker_run" or r["t_event"] >= cutoff]
        event_rows = [r for r in event_rows if r["t_event"] >= cutoff]
    else:
        pack_runs = _plant_runs("pack_lot", lots, event_rows, as_of)
        make_runs = _plant_runs("make_lot", lots, event_rows, as_of)
    gaps = ["Running quantities are unknown: tracking records contain no production rate.",
            "Collection runs are known at intake; pickups do not record a route or GPS position.",
            "No recorded observations beyond the customer's door."]
    if equipment is None:
        gaps.append("This database has no tracking equipment master.")
    return {
        "lots": pack_runs,
        "equipment": equipment if equipment is not None else [],
        "tankers": {
            "runs": _sort([r for r in lots if r["lot_type"] == "tanker_run"]),
            "pickups": _sort(pickups),
        },
        "make_lots": make_runs,
        "stock": _sort([r for r in stock_rows if r["event_type"] in
                        ("stock_in", "stock_out", "hold", "release")]),
        "shipments": _sort([r for r in event_rows if r["subject_type"] == "shipment"]),
        "deliveries": _sort(deliveries),
        "events": _sort([r for r in event_rows if r["subject_type"] in
                         ("pack_lot", "delivery", "shipment")
                         or r["event_type"] == "production_hold"]),
        "gaps": gaps,
    }


def parties(as_of):
    """Effective customer master through the authorized tracking connection."""
    at = records._check_asof(as_of)
    conn = records._conn()
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='trk_parties'").fetchone():
        glns = {r["customer_gln"] for r in rules._visible("trk_deliveries", at)}
        return [{"gln": gln, "name": None, "kind": None, "town": None, "country": None,
                 "gap": "Customer name is not in these records; town and country are not recorded."}
                for gln in sorted(glns)]
    rows = conn.execute(
        "SELECT r.* FROM trk_parties r LEFT JOIN "
        "(SELECT DISTINCT source_table,supersedes FROM trk_parties "
        "WHERE supersedes IS NOT NULL AND t_recorded<=?) s "
        "ON s.source_table=r.source_table AND s.supersedes=r.source_record_id "
        "WHERE r.t_recorded<=? AND s.supersedes IS NULL "
        "AND r.valid_from<=? AND (r.valid_to IS NULL OR r.valid_to>?) "
        "ORDER BY r.gln,r.source_record_id", (at, at, at, at))
    result = []
    seen = set()
    for row in rows:
        if row["gln"] in seen:
            raise sqlite3.IntegrityError("Overlapping party master rows for " + row["gln"])
        seen.add(row["gln"])
        data = records._row(row)
        missing = [field for field in ("name", "town", "country") if not data[field]]
        data["gap"] = (", ".join(missing).capitalize() + " not recorded in the customer master."
                       if missing else None)
        result.append(data)
    return result


def farms(as_of):
    """Effective farm master (stage 2b): herd size, place, collection round. The two old
    fixtures have no farm master; their farms are only the IDs on collection links."""
    at = records._check_asof(as_of)
    conn = records._conn()
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='trk_farms'").fetchone():
        ids = {r["from_id"] for r in rules._visible("trk_links", at, "link_type='collected_from'")}
        return [{"farm_id": farm, "name": None, "herd_size": None, "village": None, "municipality": None,
                 "lat": None, "lon": None, "round_id": None,
                 "gap": "No farm master in these records: herd size and place are not recorded."}
                for farm in sorted(ids)]
    rows = conn.execute(
        "SELECT r.* FROM trk_farms r LEFT JOIN "
        "(SELECT DISTINCT source_table,supersedes FROM trk_farms "
        "WHERE supersedes IS NOT NULL AND t_recorded<=?) s "
        "ON s.source_table=r.source_table AND s.supersedes=r.source_record_id "
        "WHERE r.t_recorded<=? AND s.supersedes IS NULL "
        "AND r.valid_from<=? AND (r.valid_to IS NULL OR r.valid_to>?) "
        "ORDER BY r.farm_id,r.source_record_id", (at, at, at, at))
    result, seen = [], set()
    for row in rows:
        if row["farm_id"] in seen:
            raise sqlite3.IntegrityError("Overlapping farm master rows for " + row["farm_id"])
        seen.add(row["farm_id"])
        data = records._row(row)
        data["gap"] = None
        result.append(data)
    return result


def _customer_places():
    """Customer place data by GLN from the twin's assumptions (twin_assumptions.json "customers"): place id,
    channel and the map position of the delivery address. Master data of places, not records; a GLN that is
    not in the list gets nulls."""
    try:
        listed = json.loads(engine.TWIN_ASSUMPTIONS.read_text(encoding="utf-8")).get("customers") or []
    except (OSError, ValueError):
        listed = []
    out = {}
    for c in listed:
        prefix = engine.schema.GLN_PREFIX.get(c.get("channel"))
        if prefix and isinstance(c.get("gln_ref"), int):
            out[engine.schema.gln(prefix, c["gln_ref"])] = c
    return out


def customers(as_of):
    """parties rows plus place_id, lat, lon and channel (parity build); served for customers and its alias parties."""
    places = _customer_places()
    rows = []
    for row in parties(as_of):
        c = places.get(row["gln"], {})
        rows.append(dict(row, place_id=c.get("place_id"), lat=c.get("lat"), lon=c.get("lon"),
                         channel=row.get("kind") or c.get("channel")))
    return rows


# Vehicle trips (parity build): a fixed, named reading of these source tables only, through its own
# authorizer on a read-only, query-only connection. No other table can be read by this call.
MOVES_TABLES = ("mc_tanker_runs", "mc_farm_pickups", "tms_shipments", "tms_stops", "wms_pallets", "trk_deliveries",
                "mc_farms")   # s2: mc_farms gives the round of a tanker run known only by its pickups


def _moves_authorizer(action, arg1, arg2, dbname, source):
    if action == sqlite3.SQLITE_READ and arg1 and arg1 not in MOVES_TABLES and not arg1.startswith("sqlite_"):
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


def _stamp(table, record_id):
    return {"source_table": table, "source_record_id": record_id}


# w1: `moves` obeys "as of" on every records file, the published history included. Each table it reads is seen as
# it stood at as_of: a row exists once its first recorded time has come, and a field written later (the end of an
# unloading, a truck's departure, an arrival at a customer) is null until its own recorded time has come.
# table: (the column that says the row exists, {a later recorded time: the fields written with it})
W1_ASOF = {
    "mc_tanker_runs": ("t_recorded_start", {"t_recorded_end": ("litres", "t_unload_end")}),
    "mc_farm_pickups": ("t_recorded", {}),
    "tms_shipments": ("t_recorded_plan", {"t_recorded_depart": ("t_depart",)}),
    "tms_stops": ("t_recorded_plan", {"t_recorded_arrive": ("t_arrive", "temp_at_door_c"),
                                      "t_recorded_end": ("t_unload_end",)}),
    "wms_pallets": ("t_recorded", {}),
    "trk_deliveries": ("t_recorded", {}),
    "mc_farms": ("t_recorded", {}),
}


def _w1_asof(conn):
    """For each table of W1_ASOF that the records have: a subquery giving the table as it stood at :at.
    Used in place of the table's name in every statement of `moves`; the statements bind :at (as_of)."""
    views = {}
    for table, (exists, later) in W1_ASOF.items():
        columns = [r[1] for r in conn.execute("PRAGMA table_info(%s)" % table)]
        if not columns:
            continue
        masked = {}
        for recorded, fields in later.items():
            if recorded in columns:
                masked.update({c: recorded for c in fields + (recorded,)})
        select = ",".join("CASE WHEN %s<=:at THEN %s END AS %s" % (masked[c], c, c) if c in masked else c
                          for c in columns)
        views[table] = "(SELECT %s FROM %s%s)" % (select, table, " WHERE %s<=:at" % exists if exists in columns else "")
    return views


def _s2_open_tanker_runs(conn, first, last, as_of, views):
    """Tanker runs still on the road (s2). The tanker-run record is written when the tanker arrives at the dairy
    (its departure time with it), so until then a run is known only by its pickups, each recorded at its own
    time. Each one is returned with its recorded pickups; t_depart and t_arrive are calculated from the latest
    finished run of the same round (same lead time to the first pickup, same trip time) and named in
    `calculated`. A tanker that has left but has no pickup recorded yet is not in the records at all.
    w1: the same on the published history as on a run copy (the tables are read as they stood at as_of)."""
    if "mc_farms" not in views:
        return []               # older records without a farm master: nothing to add
    rows = conn.execute(
        "SELECT p.*,f.round_id FROM %(mc_farm_pickups)s p LEFT JOIN %(mc_farms)s f ON f.farm_id=p.farm_id "
        "WHERE substr(p.t_pickup,1,10) BETWEEN :first AND :last AND NOT EXISTS "
        "(SELECT 1 FROM %(mc_tanker_runs)s r WHERE r.run_id=p.run_id) ORDER BY p.run_id,p.stop_no,p.pickup_id"
        % views, {"first": first, "last": last, "at": as_of}).fetchall()
    by_run = {}
    for p in rows:
        by_run.setdefault(p["run_id"], []).append(p)
    out = []
    for run_id, picks in by_run.items():
        parts = run_id.split("/")
        route = picks[0]["round_id"]
        if len(parts) != 3 or not parts[2].isdigit() or not route:
            continue
        before = conn.execute(
            "SELECT r.run_id,r.t_depart,r.t_arrive FROM %(mc_tanker_runs)s r WHERE r.route=:route "
            "AND r.t_depart IS NOT NULL AND r.t_arrive IS NOT NULL AND r.t_depart<:before "
            "ORDER BY r.t_depart DESC LIMIT 1" % views,
            {"route": route, "before": picks[0]["t_pickup"], "at": as_of}).fetchone()
        if before:      # its first pickup, asked for this one run only (w1: not once per earlier run of the round)
            before = dict(before, t_first=conn.execute(
                "SELECT MIN(t_pickup) FROM %(mc_farm_pickups)s q WHERE q.run_id=:run" % views,
                {"run": before["run_id"], "at": as_of}).fetchone()[0])
        if not before or not before["t_first"]:
            continue            # no earlier run of this round to calculate from: not returned
        t0, t1, tf = (datetime.fromisoformat(before[k]) for k in ("t_depart", "t_arrive", "t_first"))
        depart = datetime.fromisoformat(picks[0]["t_pickup"]) - (tf - t0)
        arrive = max(depart + (t1 - t0), datetime.fromisoformat(as_of) + timedelta(minutes=1),
                     datetime.fromisoformat(picks[-1]["t_pickup"]) + timedelta(minutes=1))
        out.append({
            "run_id": run_id, "tanker_id": parts[0], "route": route, "run_date": parts[1], "run_no": int(parts[2]),
            "bay": None, "litres": None, "t_depart": depart.isoformat(timespec="minutes"),
            "t_arrive": arrive.isoformat(timespec="minutes"), "t_unload_end": None,
            "stops": [{"farm_id": p["farm_id"], "stop_no": p["stop_no"], "t_pickup": p["t_pickup"],
                       "litres": p["litres"], "temp_c": p["temp_c"], **_stamp("mc_farm_pickups", p["pickup_id"])}
                      for p in picks],
            "open": True, "litres_collected": sum(p["litres"] or 0 for p in picks),
            "calculated": {"fields": ["t_depart", "t_arrive", "litres_collected"],
                           "basis": "the run has no tanker-run record yet (it is written at arrival): departure and "
                                    "arrival from run %s, the latest finished run of round %s; litres collected is "
                                    "the sum of the recorded pickups" % (before["run_id"], route)},
            **_stamp("mc_farm_pickups", picks[0]["pickup_id"])})
    return sorted(out, key=lambda r: (r["t_depart"], r["run_id"]))


def _s2_unloading(conn, tanker_runs, as_of, views):
    """A tanker at its bay whose unloading is not finished in the records (s2): the run's row has no t_unload_end
    and no litres until the unloading ends. Such a row keeps both as recorded (null) and gets
    t_unload_end_calculated (the unloading time of the latest finished run of the same round, never before
    as_of) and litres_collected (the sum of its recorded pickups), named in `calculated`. Rows with a recorded
    t_unload_end are left as they are. w1: the same on the published history as on a run copy."""
    for run in tanker_runs:
        if run.get("open") or run["t_unload_end"] or not run["t_arrive"]:
            continue
        before = conn.execute(
            "SELECT run_id,t_arrive,t_unload_end FROM %(mc_tanker_runs)s WHERE route=:route "
            "AND t_unload_end IS NOT NULL AND t_arrive IS NOT NULL AND t_arrive<:before "
            "ORDER BY t_arrive DESC LIMIT 1" % views,
            {"route": run["route"], "before": run["t_arrive"], "at": as_of}).fetchone()
        if not before:
            continue
        took = datetime.fromisoformat(before["t_unload_end"]) - datetime.fromisoformat(before["t_arrive"])
        end = max(datetime.fromisoformat(run["t_arrive"]) + took, datetime.fromisoformat(as_of) + timedelta(minutes=1))
        run["t_unload_end_calculated"] = end.isoformat(timespec="minutes")
        run["litres_collected"] = sum(s["litres"] or 0 for s in run["stops"])
        run["calculated"] = {"fields": ["t_unload_end_calculated", "litres_collected"],
                             "basis": "unloading is not finished in the records: its end from run %s, the latest "
                                      "finished run of round %s; litres collected is the sum of the recorded pickups"
                                      % (before["run_id"], run["route"])}


def moves(path, as_of, days=2):
    """Tanker runs and customer trucks whose departure day is one of the last `days` days up to and including
    the day of as_of, as the records stood at as_of (w1): on the published history as on a run copy, nothing
    recorded later than as_of is read. A truck is known from its recorded plan (written when loading starts):
    until its departure or its arrival is recorded, t_depart or t_arrive is the planned time and is named in
    `planned`. A tanker run is known from its first recorded pickup: see _s2_open_tanker_runs."""
    last = date.fromisoformat(as_of[:10])
    first = (last - timedelta(days=days - 1)).isoformat()
    last = last.isoformat()
    places = _customer_places()
    span_ = {"first": first, "last": last, "at": as_of}
    with closing(_connect(path)) as conn:
        conn.execute("PRAGMA query_only=ON")
        conn.set_authorizer(_moves_authorizer)
        views = _w1_asof(conn)
        runs = conn.execute(
            "SELECT * FROM %(mc_tanker_runs)s WHERE substr(COALESCE(t_depart,t_arrive),1,10) "
            "BETWEEN :first AND :last ORDER BY COALESCE(t_depart,t_arrive),run_id" % views, span_).fetchall()
        stops = {}
        if runs:
            for p in conn.execute(
                    "SELECT p.* FROM %(mc_farm_pickups)s p JOIN %(mc_tanker_runs)s r ON r.run_id=p.run_id "
                    "WHERE substr(COALESCE(r.t_depart,r.t_arrive),1,10) BETWEEN :first AND :last "
                    "ORDER BY p.run_id,p.stop_no,p.pickup_id" % views, span_):
                stops.setdefault(p["run_id"], []).append(
                    {"farm_id": p["farm_id"], "stop_no": p["stop_no"], "t_pickup": p["t_pickup"],
                     "litres": p["litres"], "temp_c": p["temp_c"], **_stamp("mc_farm_pickups", p["pickup_id"])})
        tanker_runs = [{
            "run_id": r["run_id"], "tanker_id": r["tanker_id"], "route": r["route"], "run_date": r["run_date"],
            "run_no": r["run_no"], "bay": r["bay"], "litres": r["litres"], "t_depart": r["t_depart"],
            "t_arrive": r["t_arrive"], "t_unload_end": r["t_unload_end"], "stops": stops.get(r["run_id"], []),
            **_stamp("mc_tanker_runs", r["run_id"])} for r in runs]
        tanker_runs += _s2_open_tanker_runs(conn, first, last, as_of, views)
        _s2_unloading(conn, tanker_runs, as_of, views)
        ships = conn.execute(
            "SELECT s.*,t.stop_id,t.customer_gln,t.t_planned_arrive AS stop_planned_arrive,t.t_arrive,"
            "t.t_unload_end FROM %(tms_shipments)s s LEFT JOIN %(tms_stops)s t ON t.shipment_id=s.shipment_id "
            "AND t.stop_no=1 WHERE substr(COALESCE(s.t_depart,s.t_planned_depart),1,10) BETWEEN :first AND :last "
            "ORDER BY COALESCE(s.t_depart,s.t_planned_depart),s.shipment_id" % views, span_).fetchall()
        ids = [s["shipment_id"] for s in ships]
        pallets, channels = {}, {}
        for i in range(0, len(ids), 500):
            part = {"k%d" % n: sid for n, sid in enumerate(ids[i:i + 500])}
            marks = ",".join(":" + k for k in part)
            part["at"] = as_of
            for p in conn.execute("SELECT truck_id,lot_id,packs,pallet_id FROM %s WHERE truck_id IN (%s) "
                                  "ORDER BY truck_id,lot_id,pallet_id" % (views["wms_pallets"], marks), part):
                pallets.setdefault(p["truck_id"], []).append(p)
            for d in conn.execute("SELECT DISTINCT truck_id,channel FROM %s WHERE truck_id IN (%s)"
                                  % (views["trk_deliveries"], marks), part):
                channels.setdefault(d["truck_id"], d["channel"])
    trucks = []
    for s in ships:
        sid, gln = s["shipment_id"], s["customer_gln"]
        place = places.get(gln, {})
        lots = {}
        for p in pallets.get(sid, []):
            lots[p["lot_id"]] = lots.get(p["lot_id"], 0) + (p["packs"] or 0)
        channel = channels.get(sid) or place.get("channel")
        truck = {
            "truck_id": sid, "channel": channel, "customer_gln": gln,
            "place_id": "importer" if channel == "export" else place.get("place_id"),
            "exit": None,  # the records do not say which way out an export truck leaves Denmark
            "t_load_start": s["t_load_start"], "t_depart": s["t_depart"] or s["t_planned_depart"],
            "t_arrive": s["t_arrive"] or s["stop_planned_arrive"] or s["t_planned_arrive"],
            "t_unload_end": s["t_unload_end"], "pallets": len(pallets.get(sid, [])),
            "packs": sum(lots.values()), "lots": [{"lot_id": k, "packs": v} for k, v in sorted(lots.items())],
            **_stamp("tms_shipments", sid)}
        planned = [k for k, recorded in (("t_depart", s["t_depart"]), ("t_arrive", s["t_arrive"]))
                   if not recorded and truck[k]]
        if planned:   # w1: a time not yet recorded is the plan recorded when loading started, and is named
            truck["planned"] = planned
        trucks.append(truck)
    return {"tanker_runs": tanker_runs, "trucks": trucks}


# Laboratory (lab build): a fixed, named reading of the lab's source tables only, through its own authorizer on a
# read-only, query-only connection, as moves. Only rows recorded at or before as_of.
LAB_TABLES = ("lims_samples", "lims_submissions", "lims_results", "mc_intake_tests")
LAB_PLACES = paths.LEGACY_MAP_INFO
LAB_PENDING_DAYS = 30   # a sample with no result yet is listed when taken within this many days


def _lab_authorizer(action, arg1, arg2, dbname, source):
    if action == sqlite3.SQLITE_READ and arg1 and arg1 not in LAB_TABLES and not arg1.startswith("sqlite_"):
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


def _lab_place():
    """The contract laboratory's place: the records hold only its id (lims_submissions.lab_id), so name, town and
    position come from the map's assumptions, the same source the simulator page uses (data/map-info.js)."""
    try:
        listed = json.loads(LAB_PLACES.read_text(encoding="utf-8")).get("labs") or []
    except (OSError, ValueError):
        listed = []
    for lab in listed:
        if all(isinstance(lab.get(k), (int, float)) for k in ("lat", "lon")) and lab.get("name"):
            return {"name": lab["name"], "town": lab.get("town"), "lat": lab["lat"], "lon": lab["lon"],
                    "tests": list(lab.get("tests") or []),
                    "source": "deck/sim/map_info_assumptions.json labs (map assumption, not a record)"}
    return None


def _sample_kind(sample_type):
    text = (sample_type or "").lower()
    return "swab" if "swab" in text else "product" if "product" in text else "other"


def lab(path, as_of, days=3):
    """Lab samples, their dispatch and receipt, lab results and milk intake tests known at as_of.
    samples: taken in the last `days` days up to the as_of day, or whose result is listed, or still without a
    result (taken within LAB_PENDING_DAYS). results: recorded by the dairy in the last `days` days.
    intake_tests: tested at milk intake in the last `days` days. Every row has t_recorded <= as_of."""
    last = date.fromisoformat(as_of[:10])
    first = (last - timedelta(days=days - 1)).isoformat()
    pend = (last - timedelta(days=LAB_PENDING_DAYS)).isoformat()
    last = last.isoformat()
    place = _lab_place()
    with closing(_connect(path)) as conn:
        conn.execute("PRAGMA query_only=ON")
        conn.set_authorizer(_lab_authorizer)
        have = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        gaps = ["%s is not in these records" % t for t in LAB_TABLES if t not in have]
        res_rows, smp_rows, subs, all_res, tests = [], [], {}, {}, []
        if "lims_results" in have and "lims_samples" in have:
            res_rows = conn.execute(
                "SELECT * FROM lims_results WHERE t_recorded<=? AND substr(t_recorded,1,10)>=? "
                "ORDER BY t_recorded,result_id", (as_of, first)).fetchall()
            smp_rows = conn.execute(
                "SELECT s.* FROM lims_samples s WHERE s.t_recorded<=? AND (substr(s.t_taken,1,10) BETWEEN ? AND ? "
                "OR s.sample_id IN (SELECT sample_id FROM lims_results WHERE t_recorded<=? AND substr(t_recorded,1,10)>=?) "
                "OR (substr(s.t_taken,1,10)>=? AND NOT EXISTS (SELECT 1 FROM lims_results r "
                "WHERE r.sample_id=s.sample_id AND r.t_recorded<=?))) ORDER BY s.t_taken,s.sample_id",
                (as_of, first, last, as_of, first, pend, as_of)).fetchall()
            ids = [s["sample_id"] for s in smp_rows]
            for i in range(0, len(ids), 500):
                part = ids[i:i + 500]
                marks = ",".join("?" for _ in part)
                for r in conn.execute("SELECT sample_id,t_received FROM lims_results WHERE t_recorded<=? AND "
                                      "sample_id IN (%s) ORDER BY t_recorded,result_id" % marks, [as_of] + part):
                    if r["t_received"] and (r["sample_id"] not in all_res or r["t_received"] < all_res[r["sample_id"]]):
                        all_res[r["sample_id"]] = r["t_received"]
                if "lims_submissions" in have:
                    for b in conn.execute("SELECT * FROM lims_submissions WHERE t_recorded<=? AND sample_id IN (%s) "
                                          "ORDER BY t_sent,submission_id" % marks, [as_of] + part):
                        subs.setdefault(b["sample_id"], b)   # the first dispatch known
        if "mc_intake_tests" in have:
            tests = conn.execute(
                "SELECT * FROM mc_intake_tests WHERE t_recorded<=? AND substr(t_tested,1,10) BETWEEN ? AND ? "
                "ORDER BY t_tested,test_id", (as_of, first, last)).fetchall()
    lab_ids = sorted({b["lab_id"] for b in subs.values() if b["lab_id"]})
    samples = []
    for s in smp_rows:
        b = subs.get(s["sample_id"])
        samples.append({
            "sample_id": s["sample_id"], "kind": _sample_kind(s["sample_type"]), "sample_type": s["sample_type"],
            "programme": s["programme"], "equipment_id": s["equipment_id"], "site": s["site"], "zone": s["zone"],
            "lot_id": s["lot_id"], "context": s["context"], "t_taken": s["t_taken"], "t_recorded": s["t_recorded"],
            "lab_id": b["lab_id"] if b else None, "t_sent": b["t_sent"] if b else None,
            "sent_how": b["sent_how"] if b else None, "priority": b["priority"] if b else None,
            "submission_id": b["submission_id"] if b else None,
            "t_lab_received": all_res.get(s["sample_id"]),
            **_stamp("lims_samples", s["sample_id"])})
    results = [{
        "result_id": r["result_id"], "report_id": r["report_id"], "version": r["version"], "sample_id": r["sample_id"],
        "stage": r["stage"], "result": r["result"], "listeria_spp": r["listeria_spp"], "result_text": r["result_text"],
        "t_received": r["t_received"], "t_issued": r["t_issued"], "t_recorded": r["t_recorded"],
        "supersedes": r["supersedes"], **_stamp("lims_results", r["result_id"])} for r in res_rows]
    intake = [{
        "test_id": t["test_id"], "run_id": t["run_id"], "tanker_id": (t["run_id"] or "").split("/")[0] or None,
        "test": t["test"], "method": t["method"], "value": t["value"], "unit": t["unit"], "result": t["result"],
        "t_tested": t["t_tested"], "t_recorded": t["t_recorded"], **_stamp("mc_intake_tests", t["test_id"])}
        for t in tests]
    if place:
        place = dict(place, lab_id=lab_ids[0] if lab_ids else None)
    else:
        gaps.append("no place for the laboratory (deck/sim/map_info_assumptions.json labs)")
    return {"lab": place, "samples": samples, "results": results, "intake_tests": intake, "gaps": gaps}


# Cleaning sheets (screen lane S5): every machine's hand cleans of the last days as the paper sheet holds them,
# for the page's badges, cards, sheets and slider marks in one call. A fixed, named reading of these source tables
# only, through its own authorizer on a read-only, query-only connection, as moves and lab. Only rows recorded at
# or before as_of. The verdict is not decided here: it is the rule's (twin_rules.clean_verification), as in cleans.
SHEETS_TABLES = ("cip_manual_cleans", "cip_clean_steps", "lims_samples", "lims_submissions", "lims_results")
SHEETS_DAYS = 14
SHEETS_MAX_DAYS = 31
SHEETS_CALCULATED = ["actual_minutes", "cut_short", "verification"]


def _sheets_authorizer(action, arg1, arg2, dbname, source):
    if action == sqlite3.SQLITE_READ and arg1 and arg1 not in SHEETS_TABLES and not arg1.startswith("sqlite_"):
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


def clean_sheets(path, as_of, days=SHEETS_DAYS):
    """Hand cleans of every machine started in the last `days` days before as_of, grouped by machine, each with
    its steps (done or not, who signed, when), its pre-start check, the check swabs linked to it (taken, sent,
    result) and the rule's verdict. A fact not yet recorded at as_of is absent or null."""
    first = (datetime.strptime(as_of, "%Y-%m-%dT%H:%M") - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M")
    rows, steps, swabs = [], {}, {}
    with closing(_connect(path)) as conn:
        conn.execute("PRAGMA query_only=ON")
        conn.set_authorizer(_sheets_authorizer)
        have = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        gaps = ["%s is not in these records" % t for t in SHEETS_TABLES if t not in have]
        if "cip_manual_cleans" in have:
            rows = conn.execute(
                "SELECT * FROM cip_manual_cleans WHERE t_recorded_start<=? AND t_start BETWEEN ? AND ? "
                "ORDER BY equipment_id,t_start,clean_id", (as_of, first, as_of)).fetchall()
        ids = [r["clean_id"] for r in rows]
        lims = {"lims_samples", "lims_submissions", "lims_results"} <= have
        for i in range(0, len(ids), 500):
            part = ids[i:i + 500]
            marks = ",".join("?" for _ in part)
            if "cip_clean_steps" in have:
                for s in conn.execute("SELECT * FROM cip_clean_steps WHERE t_recorded<=? AND clean_id IN (%s) "
                                      "ORDER BY clean_id,step_no" % marks, [as_of] + part):
                    steps.setdefault(s["clean_id"], []).append({
                        "step_no": s["step_no"], "step": s["step"], "chemical": s["chemical"], "done": bool(s["done"]),
                        "signed_by": s["signed_by_role"], "t_done": s["t_done"], "t_recorded": s["t_recorded"],
                        **_stamp("cip_clean_steps", "%s#%s" % (s["clean_id"], s["step_no"]))})
            if not lims:
                continue
            for s in conn.execute("SELECT * FROM lims_samples WHERE t_recorded<=? AND linked_cleaning_id IN (%s) "
                                  "ORDER BY t_taken,sample_id" % marks, [as_of] + part):
                swab = {"sample_id": s["sample_id"], "site": s["site"], "programme": s["programme"],
                        "t_taken": s["t_taken"], "t_recorded": s["t_recorded"], "t_sent": None,
                        "result": None, "listeria_spp": None, "stage": None, "report_id": None,
                        "t_result_recorded": None, **_stamp("lims_samples", s["sample_id"])}
                sent = conn.execute("SELECT t_sent FROM lims_submissions WHERE t_recorded<=? AND sample_id=? "
                                    "ORDER BY t_sent,submission_id LIMIT 1", (as_of, s["sample_id"])).fetchone()
                if sent:
                    swab["t_sent"] = sent["t_sent"]
                got = conn.execute("SELECT * FROM lims_results WHERE t_recorded<=? AND sample_id=? "
                                   "ORDER BY t_recorded DESC,version DESC,result_id DESC LIMIT 1",
                                   (as_of, s["sample_id"])).fetchone()   # the latest version known
                if got:
                    swab.update(result=got["result"], listeria_spp=got["listeria_spp"], stage=got["stage"],
                                report_id=got["report_id"], t_result_recorded=got["t_recorded"])
                swabs.setdefault(s["linked_cleaning_id"], []).append(swab)
    verdicts = {}
    if rows:
        for c in records.cip_cleans(None, first, as_of, as_of):
            if c["clean_type"] == "deep":   # any other kind is not verified by the rule's first test
                verdict = rules.clean_verification(c, as_of)
                verdicts[c["clean_id"]] = {"verified": verdict["verified"], "reasons": verdict["reasons"],
                                           "known_at": verdict["known_at"], "by": VERIFIED_BY}
    machines = {}
    for r in rows:
        ended = bool(r["t_recorded_end"]) and r["t_recorded_end"] <= as_of
        checked = bool(r["t_recorded_check"]) and r["t_recorded_check"] <= as_of and bool(r["pre_start_check"])
        actual = _minutes(r["t_start"], r["t_end"]) if ended else None
        deep = r["clean_type"] == "deep"
        machines.setdefault(r["equipment_id"], []).append({
            "clean_id": r["clean_id"], "equipment": r["equipment_id"], "clean_type": r["clean_type"],
            "t_start": r["t_start"], "t_end": r["t_end"] if ended else None,
            "t_recorded_start": r["t_recorded_start"], "t_recorded_end": r["t_recorded_end"] if ended else None,
            "planned_minutes": r["planned_minutes"], "actual_minutes": actual,
            "cut_short": bool(ended and r["planned_minutes"] and actual is not None and actual < r["planned_minutes"]),
            "signed_by": r["signed_by_role"] if ended else None, "site": r["site"], "reason": r["reason"],
            "steps": steps.get(r["clean_id"], []),
            "pre_start_check": ({"value": r["pre_start_check"], "t_check": r["t_pre_start_check"],
                                 "t_recorded": r["t_recorded_check"]} if checked else None),
            "check_swabs": swabs.get(r["clean_id"], []),
            "verification": verdicts.get(r["clean_id"]) if deep else {
                "verified": False, "reasons": ["not a deep clean"], "known_at": None, "by": VERIFIED_BY},
            **_stamp("cip_manual_cleans", r["clean_id"])})
    if any(c["clean_type"] == "deep" and c["verification"] is None for cs in machines.values() for c in cs):
        gaps.append("a deep clean is not in the tracking evidence: no verdict for it")
    return {"from": first, "to": as_of, "days": days, "calculated": SHEETS_CALCULATED,
            "machines": [{"equipment": k, "cleans": machines[k]} for k in sorted(machines)], "gaps": gaps}


# Inside the dairy (screen lane S1, 16 November 2026): a fixed, named reading of the production records only,
# through its own authorizer on a read-only, query-only connection, as moves and lab. A row is listed once its
# start is recorded (t_recorded_start <= as_of); what the record only holds at the end of the span is null until
# the end is recorded (t_recorded_end <= as_of). Values worked out from recorded facts say "basis": "calculated".
DAIRY_TABLES = ("mes_make_orders", "mes_pasteurisation", "mes_pack_runs", "mes_stops", "mes_consumption",
                "forms_offcut_sheets", "mes_equipment")
DAIRY_AT_END = {
    "mes_make_orders": ("kg", "t_end"),
    "mes_pasteurisation": ("litres", "t_end", "temp_min_c", "temp_max_c", "hold_s", "flow_diversions", "result",
                           "checked_by_role"),
    "mes_pack_runs": ("t_end", "packs"),
    "mes_stops": ("t_end",),
}


def _dairy_authorizer(action, arg1, arg2, dbname, source):
    if action == sqlite3.SQLITE_READ and arg1 and arg1 not in DAIRY_TABLES and not arg1.startswith("sqlite_"):
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


def _dairy_spans(conn, table, as_of, where="", args=(), order="t_start"):
    """The rows of a span table known at as_of, with the fields recorded at the end hidden until then."""
    out = []
    for r in conn.execute("SELECT * FROM %s WHERE t_recorded_start<=? %s ORDER BY %s" % (table, where, order),
                          (as_of, *args)):
        row = dict(r)
        if not row["t_recorded_end"] or row["t_recorded_end"] > as_of:
            for name in DAIRY_AT_END[table]:
                row[name] = None
            row["t_recorded_end"] = None
        out.append(row)
    return out


def _dairy_packs(run, stops, as_of):
    """Packs of one pack run at as_of: the recorded count once the run has ended, else worked out from the
    recorded rate and the minutes run (minutes since the start less the recorded stops)."""
    if run["t_end"] and run["packs"] is not None:
        return {"qty": run["packs"], "basis": "recorded", "reason": "mes_pack_runs.packs, recorded at the run's end."}
    rate, since = run["rate_per_h"], _minutes(run["t_start"], as_of)
    if not rate or since is None:
        return {"qty": None, "basis": "unknown", "reason": "No rate is recorded for this run."}
    since = max(0, since)
    stopped = 0
    for s in stops:
        a, b = max(s["t_start"], run["t_start"]), min(s["t_end"] or as_of, as_of)
        stopped += max(0, _minutes(a, b) or 0)
    ran = max(0, since - stopped)
    return {"qty": rate * ran // 60, "basis": "calculated", "rate_per_h": rate, "minutes_since_start": since,
            "minutes_stopped": stopped, "minutes_run": ran,
            "reason": "rate_per_h x minutes_run / 60, rounded down; minutes_run = minutes since t_start less the "
                      "recorded stops. The counted packs are recorded only at the run's end."}


def dairy(path, as_of, days=2):
    """What the production records hold of the inside of the dairy at as_of: the vats and their make orders,
    the pasteuriser's records, the pack runs with their rate, stops and inputs (all three started in the last
    `days` days up to the as_of day), and the cheese made and not yet sliced."""
    last = date.fromisoformat(as_of[:10])
    first = (last - timedelta(days=days - 1)).isoformat()
    last = last.isoformat()
    span = "AND substr(t_start,1,10) BETWEEN ? AND ?"
    vats, pasteurisers, makes, past, runs = [], [], [], [], []
    usual = {"minutes": None, "basis": "calculated", "orders": 0,
             "reason": "Median length (t_start to t_end) of the make orders completed at as_of."}
    ripening = {"kg": None, "make_lots": None, "basis": "calculated",
                "reason": "mes_make_orders.kg of the make-lots completed at as_of with no mes_consumption scan "
                          "yet: made and not yet sliced. Brine bath or ripening room is not recorded; nor is "
                          "the weight lost while ripening."}
    today = {"date": last, "basis": "recorded", "qty": 0, "halls": {},
             "reason": "Sum of packs over the pack runs started on the as_of day; calculated as soon as one of "
                       "them is still running."}
    with closing(_connect(path)) as conn:
        conn.execute("PRAGMA query_only=ON")
        conn.set_authorizer(_dairy_authorizer)
        have = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        gaps = ["%s is not in these records" % t for t in DAIRY_TABLES if t not in have]
        for t in DAIRY_AT_END:
            if t in have and "t_recorded_start" not in {c[1] for c in conn.execute("PRAGMA table_info(%s)" % t)}:
                have.discard(t)
                gaps.append("%s has no recording times in these records" % t)
        used = set()
        if "mes_consumption" in have:
            used = {r[0] for r in conn.execute(
                "SELECT DISTINCT input_lot_id FROM mes_consumption WHERE t_recorded<=?", (as_of,))}
        if "mes_make_orders" in have:
            vats = [r[0] for r in conn.execute(
                "SELECT DISTINCT vat_id FROM mes_make_orders WHERE t_recorded_start<=? ORDER BY vat_id", (as_of,))]
            done = conn.execute("SELECT make_lot_id,kg,t_start,t_end FROM mes_make_orders WHERE t_recorded_end<=? "
                                "AND t_end IS NOT NULL", (as_of,)).fetchall()
            lengths = sorted(m for m in (_minutes(r["t_start"], r["t_end"]) for r in done) if m is not None)
            if lengths:
                usual.update(minutes=lengths[len(lengths) // 2], orders=len(lengths))
            if "mes_consumption" in have:
                left = [r["kg"] for r in done if r["make_lot_id"] not in used and r["kg"] is not None]
                ripening.update(kg=round(sum(left), 1), make_lots=len(left))
            makes = _dairy_spans(conn, "mes_make_orders", as_of, span, (first, last), "t_start,make_lot_id")
        if "mes_pasteurisation" in have:
            pasteurisers = [r[0] for r in conn.execute(
                "SELECT DISTINCT pasteuriser_id FROM mes_pasteurisation WHERE t_recorded_start<=? "
                "ORDER BY pasteuriser_id", (as_of,))]
            past = _dairy_spans(conn, "mes_pasteurisation", as_of, span, (first, last), "t_start,record_id")
        if "mes_pack_runs" in have:
            runs = _dairy_spans(conn, "mes_pack_runs", as_of, span, (first, last), "t_start,lot_id")
        ids = [r["lot_id"] for r in runs]
        marks = ",".join("?" for _ in ids)
        stops, inputs, offcuts, feeders = {}, {}, {}, {}
        if ids and "mes_stops" in have:
            for s in _dairy_spans(conn, "mes_stops", as_of, "AND lot_id IN (%s)" % marks, ids, "t_start,stop_id"):
                stops.setdefault(s["lot_id"], []).append(s)
        if ids and "mes_consumption" in have:
            for c in conn.execute("SELECT * FROM mes_consumption WHERE t_recorded<=? AND lot_id IN (%s) "
                                  "ORDER BY lot_id,input_lot_id" % marks, [as_of] + ids):
                inputs.setdefault(c["lot_id"], []).append(c)
        if ids and "forms_offcut_sheets" in have:
            for o in conn.execute("SELECT * FROM forms_offcut_sheets WHERE t_recorded<=? AND grated_lot_id IN (%s) "
                                  "ORDER BY grated_lot_id,source_lot_id" % marks, [as_of] + ids):
                offcuts.setdefault(o["grated_lot_id"], []).append(o)
        if "mes_equipment" in have:
            for e in conn.execute("SELECT * FROM mes_equipment WHERE valid_from<=? AND (valid_to IS NULL OR "
                                  "valid_to>?) ORDER BY line_id,valid_from", (as_of, as_of)):
                try:
                    feeders[e["line_id"]] = list(json.loads(e["offcut_feeders"] or "[]"))
                except ValueError:
                    feeders[e["line_id"]] = []
    litres = {p["make_lot_id"]: p for p in past}
    make_orders = [{
        "make_lot_id": m["make_lot_id"], "vat_id": m["vat_id"], "product": m["product"], "t_start": m["t_start"],
        "t_end": m["t_end"], "kg": m["kg"], "litres": (litres.get(m["make_lot_id"]) or {}).get("litres"),
        "t_milk_start": (litres.get(m["make_lot_id"]) or {}).get("t_start"),
        "t_milk_end": (litres.get(m["make_lot_id"]) or {}).get("t_end"),
        "t_recorded": m["t_recorded_end"] or m["t_recorded_start"],
        **_stamp("mes_make_orders", m["order_no"])} for m in makes]
    pasteurisation = [{
        "record_id": p["record_id"], "pasteuriser_id": p["pasteuriser_id"], "make_lot_id": p["make_lot_id"],
        "vat_id": p["vat_id"], "litres": p["litres"], "t_start": p["t_start"], "t_end": p["t_end"],
        "temp_min_c": p["temp_min_c"], "temp_max_c": p["temp_max_c"], "temp_limit_c": p["temp_limit_c"],
        "hold_s": p["hold_s"], "hold_limit_s": p["hold_limit_s"], "flow_diversions": p["flow_diversions"],
        "result": p["result"], "checked_by_role": p["checked_by_role"],
        "t_recorded": p["t_recorded_end"] or p["t_recorded_start"],
        **_stamp("mes_pasteurisation", p["record_id"])} for p in past]
    pack_runs = []
    for r in runs:
        mine = stops.get(r["lot_id"], [])
        packs = _dairy_packs(r, mine, as_of)
        pack_runs.append({
            "lot_id": r["lot_id"], "line_id": r["line_id"], "hall": r["hall"], "slicer_id": r["slicer_id"],
            "shift": r["shift"], "t_start": r["t_start"], "t_end": r["t_end"], "packs": r["packs"],
            "rate_per_h": r["rate_per_h"], "packs_so_far": packs,
            "stops": [{"stop_id": s["stop_id"], "t_start": s["t_start"], "t_end": s["t_end"], "reason": s["reason"],
                       **_stamp("mes_stops", s["stop_id"])} for s in mine],
            "make_lots": [{"make_lot_id": c["input_lot_id"], "qty_kg": c["qty_kg"], "t_scanned": c["t_scanned"],
                           **_stamp("mes_consumption", "%s|%s" % (c["lot_id"], c["input_lot_id"]))}
                          for c in inputs.get(r["lot_id"], []) if c["input_type"] == "make_lot"],
            "offcut_sources": [{"lot_id": o["source_lot_id"], "t_written": o["t_written"],
                                **_stamp("forms_offcut_sheets", "%s|%s" % (o["grated_lot_id"], o["source_lot_id"]))}
                               for o in offcuts.get(r["lot_id"], [])],
            "offcut_feeders": feeders.get(r["line_id"], []),
            "t_recorded": r["t_recorded_end"] or r["t_recorded_start"],
            **_stamp("mes_pack_runs", r["lot_id"])})
        if r["t_start"][:10] == last and packs["qty"] is not None:
            hall = today["halls"].setdefault(r["hall"], {"qty": 0, "basis": "recorded"})
            for total in (today, hall):
                total["qty"] += packs["qty"]
                if packs["basis"] == "calculated":
                    total["basis"] = "calculated"
    return {"vats": vats, "make_usual": usual, "make_orders": make_orders, "pasteurisers": pasteurisers,
            "pasteurisation": pasteurisation, "pack_runs": pack_runs, "packs_today": today, "ripening": ripening,
            "gaps": gaps}


# Cold store (s2): every pallet in our cold store at as_of, from these source tables only, through its own
# authorizer on a read-only, query-only connection, as moves and lab. Only rows recorded at or before as_of.
COLD_TABLES = ("wms_handling_units", "wms_pallets", "erp_stock_status", "mes_pack_runs")
COLD_STOCK_TYPES = {"hold": "quality hold", "blocked": "blocked"}


def _cold_authorizer(action, arg1, arg2, dbname, source):
    if action == sqlite3.SQLITE_READ and arg1 and arg1 not in COLD_TABLES and not arg1.startswith("sqlite_"):
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


def cold_pallets(path, as_of):
    """The pallets in our cold store at as_of, one item per pallet with its bin (the whole store; `cold-store`
    answers for one lot). A pallet is in the store from its recorded put-away until its loading is recorded
    (the same rule as `cold-store`). stock_type is the lot's latest stock-status record (hold: quality hold,
    blocked: blocked, else unrestricted): a hold is by lot. line_id and hall are the lot's packing run."""
    with closing(_connect(path)) as conn:
        conn.execute("PRAGMA query_only=ON")
        conn.set_authorizer(_cold_authorizer)
        have = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        gaps = ["%s is not in these records" % t for t in COLD_TABLES if t not in have]
        rows, status, runs = [], {}, {}
        if "wms_handling_units" in have:
            loaded = ("AND NOT EXISTS (SELECT 1 FROM wms_pallets w WHERE w.pallet_id=h.pallet_id "
                      "AND w.t_recorded<=? AND w.t_load_start<=?) " if "wms_pallets" in have else "")
            rows = conn.execute(
                "SELECT h.* FROM wms_handling_units h WHERE h.t_recorded<=? AND h.t_put_away<=? " + loaded +
                "ORDER BY h.bin,h.pallet_id", (as_of, as_of) + ((as_of, as_of) if loaded else ())).fetchall()
        lots = sorted({r["lot_id"] for r in rows})
        for i in range(0, len(lots), 500):
            part = lots[i:i + 500]
            marks = ",".join("?" for _ in part)
            if "erp_stock_status" in have:
                for s in conn.execute("SELECT lot_id,status,status_id FROM erp_stock_status WHERE t_recorded<=? AND "
                                      "t_effective<=? AND lot_id IN (%s) ORDER BY t_effective,t_recorded,status_id"
                                      % marks, [as_of, as_of] + part):
                    status[s["lot_id"]] = s          # the latest one stays
            if "mes_pack_runs" in have:
                for m in conn.execute("SELECT lot_id,line_id,hall FROM mes_pack_runs WHERE t_recorded_start<=? AND "
                                      "lot_id IN (%s)" % marks, [as_of] + part):
                    runs[m["lot_id"]] = m
    pallets, by_type = [], {}
    for r in rows:
        word = status.get(r["lot_id"])
        stock = COLD_STOCK_TYPES.get(word["status"], "unrestricted") if word else "unrestricted"
        run = runs.get(r["lot_id"])
        cut = (r["bin"] or "").split("-")
        by_type[stock] = by_type.get(stock, 0) + 1
        pallets.append({
            "pallet_id": r["pallet_id"], "sscc": r["sscc"], "lot_id": r["lot_id"], "packs": r["packs"],
            "cases": r["cases"], "customer_gln": r["customer_gln"], "channel": r["channel"], "bin": r["bin"],
            "aisle": cut[1] if len(cut) == 4 else None,
            "bay": int(cut[2]) if len(cut) == 4 and cut[2].isdigit() else None,
            "level": int(cut[3]) if len(cut) == 4 and cut[3].isdigit() else None,
            "t_put_away": r["t_put_away"], "line_id": run["line_id"] if run else None,
            "hall": run["hall"] if run else None, "stock_type": stock,
            "stock_status_id": word["status_id"] if word and stock != "unrestricted" else None,
            **_stamp("wms_handling_units", r["pallet_id"])})
    return {"pallets": pallets, "count": len(pallets), "packs": sum(p["packs"] or 0 for p in pallets),
            "held": sum(n for k, n in by_type.items() if k != "unrestricted"),
            "pallets_by_stock_type": by_type, "lots": len({p["lot_id"] for p in pallets}), "gaps": gaps}


# Raw-milk silos (#224, for the 3D page): the silo lots, the tanker loads received into them and the draws into the
# vats, from these three source tables only, through its own authorizer on a read-only, query-only connection, as
# dairy. Only rows recorded at or before as_of. A silo lot's emptying fields are null until its end is recorded.
SILO_TABLES = ("mc_silo_receipts", "mes_silo_lots", "mes_silo_draws")
SILO_LOT_AT_END = ("t_emptied", "litres_in", "litres_out", "clean_cycle_id")
SILO_LEVEL_REASON = (
    "The silo's current lot is its latest mes_silo_lots row with t_recorded_start <= as_of, if its emptying is not "
    "recorded at as_of (t_recorded_end null or later); else the silo is empty (0 L, no lot). Level = litres of that "
    "lot's mc_silo_receipts recorded at or before as_of less litres of its mes_silo_draws recorded at or before "
    "as_of. A receipt is recorded when its unloading ends and a draw when it ends: the level steps at those times. "
    "The window (days) does not change it.")


def _silo_authorizer(action, arg1, arg2, dbname, source):
    if action == sqlite3.SQLITE_READ and arg1 and arg1 not in SILO_TABLES and not arg1.startswith("sqlite_"):
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


def silos(path, as_of, days=2, silo_lot=None):
    """The raw-milk silos at as_of: each silo's calculated level and current lot, and the silo lots, receipts
    (tanker loads unloaded) and draws (milk drawn into a make-lot's vat) started in the last `days` days up to the
    as_of day, or, with silo_lot, that lot's receipts and draws whatever their day."""
    last = date.fromisoformat(as_of[:10])
    first = (last - timedelta(days=days - 1)).isoformat()
    last = last.isoformat()
    try:
        count = json.loads(paths.TWIN_ASSUMPTIONS.read_text(encoding="utf-8"))["silos"]["count"]
    except (OSError, ValueError, KeyError):
        count = 0
    names = {"SILO-%d" % n for n in range(1, count + 1)}
    lots, current, rec_rows, draw_rows, levels = {}, {}, [], [], {}
    with closing(_connect(path)) as conn:
        conn.execute("PRAGMA query_only=ON")
        conn.set_authorizer(_silo_authorizer)
        have = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        gaps = ["%s is not in these records" % t for t in SILO_TABLES if t not in have]
        if "mes_silo_lots" in have:
            for r in conn.execute("SELECT * FROM mes_silo_lots WHERE t_recorded_start<=? "
                                  "ORDER BY t_first_in,silo_lot_id", (as_of,)):
                row = dict(r)
                if not row["t_recorded_end"] or row["t_recorded_end"] > as_of:
                    for name in SILO_LOT_AT_END:
                        row[name] = None
                    row["t_recorded_end"] = None
                lots[row["silo_lot_id"]] = row
                current[row["silo_id"]] = row       # the latest one stays
                names.add(row["silo_id"])
            current = {s: r for s, r in current.items() if r["t_recorded_end"] is None}
        missing = bool(gaps)      # a level needs all three tables: null without one
        if not missing:
            for s, lot in current.items():
                got = conn.execute("SELECT COALESCE(SUM(litres),0) FROM mc_silo_receipts WHERE t_recorded<=? "
                                   "AND silo_lot_id=?", (as_of, lot["silo_lot_id"])).fetchone()[0]
                out = conn.execute("SELECT COALESCE(SUM(litres),0) FROM mes_silo_draws WHERE t_recorded<=? "
                                   "AND silo_lot_id=?", (as_of, lot["silo_lot_id"])).fetchone()[0]
                levels[s] = got - out
        if silo_lot:
            where, args = "AND silo_lot_id=?", (silo_lot,)
        else:
            where, args = "AND substr(t_start,1,10) BETWEEN ? AND ?", (first, last)
        if "mc_silo_receipts" in have:
            rec_rows = conn.execute("SELECT * FROM mc_silo_receipts WHERE t_recorded<=? %s "
                                    "ORDER BY t_start,receipt_id" % where, (as_of, *args)).fetchall()
        if "mes_silo_draws" in have:
            draw_rows = conn.execute("SELECT * FROM mes_silo_draws WHERE t_recorded<=? %s "
                                     "ORDER BY t_start,draw_id" % where, (as_of, *args)).fetchall()
    if silo_lot:
        named = {silo_lot} & set(lots)
        if not named:
            gaps.append("silo lot %s has no record at as_of" % silo_lot)
    else:
        named = ({r["silo_lot_id"] for r in rec_rows} | {r["silo_lot_id"] for r in draw_rows}
                 | {r["silo_lot_id"] for r in current.values()})
    gaps.append("no record or master holds a silo's capacity: it is not given (the engine's assumption is "
                "silos.capacity_litres in the assumptions read)")
    receipts = [{
        "receipt_id": r["receipt_id"], "run_id": r["run_id"], "tanker_id": (r["run_id"] or "").split("/")[0] or None,
        "silo_id": r["silo_id"], "silo_lot_id": r["silo_lot_id"], "litres": r["litres"], "t_start": r["t_start"],
        "t_end": r["t_end"], "t_recorded": r["t_recorded"], **_stamp("mc_silo_receipts", r["receipt_id"])}
        for r in rec_rows]
    draws = [{
        "draw_id": r["draw_id"], "silo_lot_id": r["silo_lot_id"], "silo_id": r["silo_id"],
        "make_lot_id": r["make_lot_id"], "order_no": r["order_no"], "litres": r["litres"], "t_start": r["t_start"],
        "t_end": r["t_end"], "t_recorded": r["t_recorded"], **_stamp("mes_silo_draws", r["draw_id"])}
        for r in draw_rows]
    silo_lots = [{
        "silo_lot_id": r["silo_lot_id"], "silo_id": r["silo_id"], "collection_date": r["collection_date"],
        "t_first_in": r["t_first_in"], "t_emptied": r["t_emptied"], "litres_in": r["litres_in"],
        "litres_out": r["litres_out"], "clean_cycle_id": r["clean_cycle_id"],
        "t_recorded": r["t_recorded_end"] or r["t_recorded_start"], **_stamp("mes_silo_lots", r["silo_lot_id"])}
        for r in lots.values() if r["silo_lot_id"] in named]

    def order(name):
        tail = name.rsplit("-", 1)[-1]
        return (int(tail) if tail.isdigit() else 0, name)

    tanks = [{
        "silo_id": s, "level_litres": None if missing else levels.get(s, 0),
        "level_basis": "calculated", "silo_lot_id": (current.get(s) or {}).get("silo_lot_id"),
        "receipts_in_window": sum(1 for r in receipts if r["silo_id"] == s),
        "draws_in_window": sum(1 for r in draws if r["silo_id"] == s)} for s in sorted(names, key=order)]
    return {"from": None if silo_lot else first, "to": as_of, "days": None if silo_lot else days,
            "silo_lot": silo_lot, "silos": tanks, "silo_lots": silo_lots, "receipts": receipts, "draws": draws,
            "level_reason": SILO_LEVEL_REASON, "gaps": gaps}


# Notice facts (lane S6): what a notice for a given list of lots would hold, calculated from the records.
# A fixed, named reading of these source tables only, as moves and lab. Nothing is sent or written by it.
NOTICE_TABLES = ("mes_pack_runs", "erp_materials", "erp_batches", "wms_handling_units", "wms_pallets",
                 "erp_deliveries", "erp_delivery_lines", "tms_shipments", "tms_stops", "erp_customers")
NOTICE_MAX_LOTS = 400


def _notice_authorizer(action, arg1, arg2, dbname, source):
    if action == sqlite3.SQLITE_READ and arg1 and arg1 not in NOTICE_TABLES and not arg1.startswith("sqlite_"):
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


def s6_notice(path, as_of, lots):
    """For the given pack lots, from rows recorded at or before as_of: the product, barcode and best-before date
    of each lot; each customer's deliveries, packs, cases and pallets, truck by truck with the pallet numbers;
    what is still in our cold store and on our trucks; and whether the parts add up to the packs made.
    Calculated by rule from the records. No notice exists in the records and none is sent by this read."""
    lots = sorted(set(lots))
    places = _customer_places()
    basis = ("Calculated from the records visible at as_of. Packs made: finished packing runs (MES). Cold store: "
             "put-away pallets (WMS) not yet loaded. Customer: despatch lines (ERP). On our trucks: despatch lines "
             "of trucks with no recorded arrival (TMS). Pallets: pallets loaded on those trucks (WMS).")
    out = {"calculated": True, "sent": False, "basis": basis, "lots": [], "products": [], "customers": [],
           "totals": None, "gaps": []}
    if not lots:
        out["gaps"].append("no lots given: the answer is empty (give lots=<lot>,<lot>,...)")
        return out
    with closing(_connect(path)) as conn:
        conn.execute("PRAGMA query_only=ON")
        conn.set_authorizer(_notice_authorizer)
        have = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        out["gaps"] += ["%s is not in these records" % t for t in NOTICE_TABLES if t not in have]

        def rows(table, sql, column_values, params=()):
            """table: the tables the query needs, joined by +. sql has one %s for the IN list; params come first."""
            found = []
            if any(t not in have for t in table.split("+")):
                return found
            values = sorted(column_values)
            for i in range(0, len(values), 500):
                part = values[i:i + 500]
                found += conn.execute(sql % ",".join("?" for _ in part), tuple(params) + tuple(part)).fetchall()
            return found

        runs = rows("mes_pack_runs", "SELECT * FROM mes_pack_runs WHERE t_recorded_start<=? AND lot_id IN (%s) "
                    "ORDER BY lot_id", lots, (as_of,))
        materials = {m["material_no"]: m for m in rows(
            "erp_materials", "SELECT * FROM erp_materials WHERE t_recorded<=? AND material_no IN (%s)",
            {r["material_no"] for r in runs if r["material_no"]}, (as_of,))}
        batches = {b["batch"]: b for b in rows(
            "erp_batches", "SELECT * FROM erp_batches WHERE t_recorded<=? AND batch IN (%s)", lots, (as_of,))}
        stored = rows("wms_handling_units", "SELECT pallet_id,lot_id,packs,cases FROM wms_handling_units "
                      "WHERE t_recorded<=? AND lot_id IN (%s) ORDER BY pallet_id", lots, (as_of,))
        loaded = rows("wms_pallets", "SELECT pallet_id,lot_id,packs,truck_id FROM wms_pallets "
                      "WHERE t_recorded<=? AND truck_id IS NOT NULL AND lot_id IN (%s) ORDER BY pallet_id",
                      lots, (as_of,))
        lines = rows("erp_delivery_lines+erp_deliveries",
                     "SELECT l.delivery_id,l.line_no,l.lot_id,l.packs,l.cases,d.customer_gln,d.truck_id "
                     "FROM erp_delivery_lines l JOIN erp_deliveries d ON d.delivery_id=l.delivery_id "
                     "WHERE l.t_recorded<=? AND l.lot_id IN (%s) ORDER BY l.delivery_id,l.line_no", lots, (as_of,))
        trucks = {t["shipment_id"]: t for t in rows(
            "tms_shipments+tms_stops",
            "SELECT s.shipment_id,s.t_planned_depart,s.t_planned_arrive,"
            "CASE WHEN s.t_recorded_depart<=? THEN s.t_depart END AS t_depart,"
            "CASE WHEN t.t_recorded_arrive<=? THEN t.t_arrive END AS t_arrive,"
            "t.t_planned_arrive AS stop_planned_arrive FROM tms_shipments s LEFT JOIN tms_stops t "
            "ON t.shipment_id=s.shipment_id AND t.stop_no=1 WHERE s.t_recorded_plan<=? AND s.shipment_id IN (%s)",
            {l["truck_id"] for l in lines if l["truck_id"]}, (as_of, as_of, as_of))}
        masters = {c["customer_gln"]: c for c in rows(
            "erp_customers", "SELECT * FROM erp_customers WHERE t_recorded<=? AND customer_gln IN (%s)",
            {l["customer_gln"] for l in lines if l["customer_gln"]}, (as_of,))}

    gone = {p["pallet_id"] for p in loaded}
    on_truck = {}
    for p in loaded:
        on_truck.setdefault((p["truck_id"], p["lot_id"]), []).append(p["pallet_id"])
    by_lot = {lot: {"put": 0, "cold": 0, "cold_pallets": 0, "sent": 0} for lot in lots}
    for p in stored:
        by_lot[p["lot_id"]]["put"] += p["packs"] or 0
        if p["pallet_id"] not in gone:
            by_lot[p["lot_id"]]["cold"] += p["packs"] or 0
            by_lot[p["lot_id"]]["cold_pallets"] += 1
    for l in lines:
        by_lot[l["lot_id"]]["sent"] += l["packs"] or 0

    products = {}
    for r in runs:
        m = materials.get(r["material_no"])
        done = r["t_recorded_end"] is not None and r["t_recorded_end"] <= as_of
        batch = batches.get(r["lot_id"])
        own = by_lot[r["lot_id"]]
        out["lots"].append({
            "lot_id": r["lot_id"], "material_no": r["material_no"], "line_id": r["line_id"],
            "product": m["description"] if m else None, "pack_g": m["pack_g"] if m else r["pack_g"],
            "barcode": m["gtin"] if m else None, "best_before": r["best_before"],
            "best_before_batch": batch["best_before"] if batch else None,
            "t_start": r["t_start"], "t_end": r["t_end"] if done else None,
            "state": "packed" if done else "packing", "packs_made": r["packs"] if done else None,
            "packs_put_away": own["put"], "packs_in_cold_store": own["cold"],
            "pallets_in_cold_store": own["cold_pallets"], "packs_despatched": own["sent"],
            **_stamp("mes_pack_runs", r["lot_id"])})
        if m:
            p = products.setdefault(r["material_no"], {
                "material_no": r["material_no"], "product": m["description"], "pack_g": m["pack_g"],
                "barcode": m["gtin"], "packs_per_case": m["packs_per_case"], "lots": [],
                **_stamp("erp_materials", r["material_no"])})
            p["lots"].append({"lot_id": r["lot_id"], "best_before": r["best_before"],
                              **_stamp("mes_pack_runs", r["lot_id"])})
    out["products"] = [products[k] for k in sorted(products)]
    known = {r["lot_id"] for r in runs}
    if set(lots) - known:
        out["gaps"].append("no packing run visible at as_of for: " + ", ".join(sorted(set(lots) - known)))

    customers, road = {}, {"trucks": set(), "packs": 0, "pallets": 0}
    at_door = {}
    for l in lines:
        gln, tid = l["customer_gln"], l["truck_id"]
        master, place, t = masters.get(gln), places.get(gln, {}), trucks.get(tid)
        channel = (master["channel"] if master else None) or place.get("channel")
        c = customers.setdefault(gln, {
            "customer_gln": gln, "name": master["name"] if master else None, "channel": channel,
            "town": master["town"] if master else None,
            "place_id": "importer" if channel == "export" else place.get("place_id"),
            "lots": set(), "deliveries": set(), "packs": 0, "cases": 0, "pallets": 0,
            "packs_arrived": 0, "pallets_arrived": 0,
            "on_road": {"trucks": 0, "packs": 0, "pallets": 0}, "t_first_arrive": None, "t_last_arrive": None,
            "trucks": {}, **_stamp("erp_customers", gln)})
        arrived = bool(t and t["t_arrive"])
        expected = t and (t["t_arrive"] or t["stop_planned_arrive"] or t["t_planned_arrive"])
        truck = c["trucks"].setdefault(tid, {
            "truck_id": tid, "delivery_id": l["delivery_id"],
            "t_depart": t["t_depart"] if t else None, "t_arrive": t["t_arrive"] if t else None,
            "t_planned_arrive": (t["stop_planned_arrive"] or t["t_planned_arrive"]) if t else None,
            "arrived": arrived, "packs": 0, "pallets": 0, "lines": [], **_stamp("tms_shipments", tid)})
        ids = on_truck.get((tid, l["lot_id"]), [])
        truck["lines"].append({
            "lot_id": l["lot_id"], "packs": l["packs"], "cases": l["cases"], "pallets": len(ids),
            "pallet_first": ids[0] if ids else None, "pallet_last": ids[-1] if ids else None, "pallet_ids": ids,
            **_stamp("erp_delivery_lines", "%s/%s" % (l["delivery_id"], l["line_no"]))})
        packs = l["packs"] or 0
        truck["packs"] += packs
        truck["pallets"] += len(ids)
        c["lots"].add(l["lot_id"])
        c["deliveries"].add(l["delivery_id"])
        c["packs"] += packs
        c["cases"] += l["cases"] or 0
        c["pallets"] += len(ids)
        if arrived:
            c["packs_arrived"] += packs
            c["pallets_arrived"] += len(ids)
            at_door[channel] = at_door.get(channel, 0) + packs
        else:
            c["on_road"]["packs"] += packs
            c["on_road"]["pallets"] += len(ids)
            road["trucks"].add(tid)
            road["packs"] += packs
            road["pallets"] += len(ids)
        if expected:
            c["t_first_arrive"] = min(c["t_first_arrive"] or expected, expected)
            c["t_last_arrive"] = max(c["t_last_arrive"] or expected, expected)
    for c in customers.values():
        c["lots"] = sorted(c["lots"])
        c["deliveries"] = len(c["deliveries"])
        c["trucks"] = sorted(c["trucks"].values(), key=lambda t: (t["t_depart"] or "", t["truck_id"]))
        c["on_road"]["trucks"] = sum(not t["arrived"] for t in c["trucks"])
    order = {"retailer": 0, "wholesaler": 1, "manufacturer": 2, "export": 3}
    out["customers"] = sorted(customers.values(), key=lambda c: (order.get(c["channel"], 9), c["customer_gln"]))

    made = sum(l["packs_made"] or 0 for l in out["lots"])
    cold = sum(v["cold"] for v in by_lot.values())
    arrived = sum(c["packs_arrived"] for c in customers.values())
    out["totals"] = {
        "lots": len(out["lots"]), "lots_packing": sum(l["state"] == "packing" for l in out["lots"]),
        "packs_made": made, "packs_put_away": sum(v["put"] for v in by_lot.values()),
        "packs_in_cold_store": cold, "pallets_in_cold_store": sum(v["cold_pallets"] for v in by_lot.values()),
        "packs_on_trucks": road["packs"], "pallets_on_trucks": road["pallets"], "trucks_on_road": len(road["trucks"]),
        "packs_at_customers": arrived, "packs_at_customers_by_channel": {k: at_door[k] for k in sorted(at_door, key=str)},
        "packs_despatched": sum(c["packs"] for c in customers.values()),
        "pallets_despatched": sum(c["pallets"] for c in customers.values()),
        "customers": len(customers),
        "difference": made - cold - road["packs"] - arrived,
        "difference_basis": "packs made less cold store, on our trucks and at customers; 0 when the records add up",
    }
    return out


# The quality system's record of a recall case (Dynamics trial, docs/plan-dynamics-case-trial.md step 5). It is
# not in a run's database: the mock quality system is the alarm A records file, read through query_records.qms;
# Dynamics 365 Customer Service is read through backend.dynamics.case_source (same functions, same return
# values). The answer does not depend on run or db; it never names its source (the log does), so both give the
# same bytes on the same data.
CASE_LOT_REPEATS = ("decision_id", "decision_type", "version", "t_signed", "signed_by",
                    "source", "source_table", "source_record_id", "t_event", "t_recorded")


def case_source(env=None):
    """(label, reader with cases, decisions, notices and replies) from an environment variable.

    TWIN_CASE_SOURCE   mock (default, also when unset or empty): the mock quality system in
                       deck/data/records/records.sqlite, read through query_records.qms
                       dynamics: Dynamics 365 Customer Service, read through backend.dynamics.case_source
    Dynamics only:
    DYNAMICS_URL       the environment's URL (required). backend.dynamics is imported here, and only then.
    """
    env = os.environ if env is None else env
    label = (env.get("TWIN_CASE_SOURCE") or "").strip() or "mock"
    if label == "mock":
        return label, records.qms
    if label != "dynamics":
        raise ValueError("TWIN_CASE_SOURCE must be mock or dynamics, not %r" % label)
    if not env.get("DYNAMICS_URL"):
        raise ValueError("TWIN_CASE_SOURCE=dynamics needs DYNAMICS_URL")
    if str(paths.ROOT) not in sys.path:
        sys.path.append(str(paths.ROOT))
    return label, importlib.import_module("backend.dynamics.case_source")


def case_record(as_of, case=None, part=None):
    """The case with its status history, the signed decisions with their lots, the notices sent and the replies
    received, recorded at or before as_of. Without part, each notice and reply gives line_count instead of its lines;
    with part (a notice or reply id) only that one is given, with its lines."""
    try:
        label, source = case_source()
    except ValueError as exc:
        raise APIError(500, str(exc)) from None
    if label == "mock":
        records.use_db(paths.RECORDS_A)
    LOG.info("case-record read from %s at %s", label, as_of)
    notices, replies = source.notices(case, as_of), source.replies(case, as_of)
    if part:
        notices = [x for x in notices if x["notice_id"] == part]
        replies = [x for x in replies if x["reply_id"] == part]
        if not notices and not replies:
            raise APIError(404, "No notice or reply %s is recorded at or before %s." % (part, as_of))
        for x in notices + replies:
            x["line_count"] = len(x["lines"])
        return {"notices": notices, "replies": replies}
    decisions = source.decisions(case, as_of)
    for d in decisions:
        d["lots"] = [{k: v for k, v in lot.items() if k not in CASE_LOT_REPEATS} for lot in d["lots"]]
    for x in notices + replies:
        x["line_count"] = len(x.pop("lines"))
    return {"cases": [c for c in source.cases(as_of) if not case or c["case_id"] == case],
            "decisions": decisions, "notices": notices, "replies": replies}
