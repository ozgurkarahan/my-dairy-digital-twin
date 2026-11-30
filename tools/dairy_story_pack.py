"""Build the "story pack" of one cheese lot for the 3D dairy page (task 1F, issue 225).

Standard library only. Reads the read-only twin API (GET only, a run), keeps ids,
times and figures with the read and as_of each came from, compares the claims of
docs/plan-3d-dairy-panel.md section 5.1 with the records, writes one JSON file and
prints the claim table.

    python -B tools/dairy_story_pack.py --base http://127.0.0.1:8811 --run demo-A \
        --lot L263053A --out frontend/data/dairy-story-L263053A.json

Exit code 0 when all reads worked (also when claims differ: the differences are the
result); non-zero only when a read fails. The JSON holds no wall-clock time and is
written with sorted keys, so two runs on the same records give the same bytes.
"""

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

ALARM_AS_OF = "2026-11-03T15:00"
PLAN_NOTE = "docs/plan-3d-dairy-panel.md section 5.1"


class ReadFailed(Exception):
    pass


class Reader:
    """GET reads of one run, each remembered with its path (so a test can re-read it)."""

    def __init__(self, base, run):
        self.base = base.rstrip("/")
        self.run = run
        self.reads = []
        self.cursor = None

    def path(self, call, as_of, **params):
        q = [("run", self.run), ("as_of", as_of)]
        q += sorted((k, str(v)) for k, v in params.items() if v is not None)
        return "/api/%s?%s" % (call, urllib.parse.urlencode(q, safe=":,/"))

    def get(self, call, as_of, **params):
        path = self.path(call, as_of, **params)
        req = urllib.request.Request(self.base + path, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            err.read()
            raise
        except (urllib.error.URLError, OSError, ValueError) as err:
            raise ReadFailed("%s: %s" % (path, err))
        self.reads.append(path)
        if isinstance(body, dict) and "data" in body:
            self.cursor = body.get("cursor", self.cursor)
            return path, body["data"]
        return path, body

    def must(self, call, as_of, **params):
        try:
            return self.get(call, as_of, **params)
        except urllib.error.HTTPError as err:
            raise ReadFailed("%s: HTTP %s" % (self.path(call, as_of, **params), err.code))


def minutes_between(a, b):
    fmt = "%Y-%m-%dT%H:%M"
    return int((datetime.strptime(b, fmt) - datetime.strptime(a, fmt)).total_seconds() // 60)


def pick(d, keys):
    return {k: d.get(k) for k in keys}


def find_key(node, key):
    """First value of `key` found anywhere in a nested answer, else None."""
    if isinstance(node, dict):
        if key in node and node[key] is not None:
            return node[key]
        for v in node.values():
            found = find_key(v, key)
            if found is not None:
                return found
    elif isinstance(node, list):
        for v in node:
            found = find_key(v, key)
            if found is not None:
                return found
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--base", default="http://127.0.0.1:8811")
    ap.add_argument("--run", default="demo-A")
    ap.add_argument("--lot", default="L263053A")
    ap.add_argument("--out", default="frontend/data/dairy-story-L263053A.json")
    args = ap.parse_args(argv)
    try:
        return build(args)
    except ReadFailed as err:
        print("READ FAILED: %s" % err, file=sys.stderr)
        return 2


def build(args):
    rd = Reader(args.base, args.run)
    lot = args.lot
    gaps = []

    # 1. The trace gives the chain: make lots, silo lot, tanker runs, farms, pallets, trucks, customers.
    p_trace, trace = rd.must("trace", ALARM_AS_OF, lots=lot)
    nodes = {n["id"]: n for n in trace["nodes"]}
    pack_node = nodes[lot]["record"]
    make_lot_ids = sorted(trace["make_lots"])
    silo_lot_ids = sorted(trace["silo_lots"])
    tanker_ids = sorted(trace["tanker_runs"])
    farm_ids = sorted(trace["farms"])
    links = trace["links"]

    run_dates = sorted({r.split("/")[1] for r in tanker_ids})
    day_in = run_dates[0]  # 2026-09-19, the day of the tanker runs
    make_t_start = min(nodes[m]["record"]["t_event"] for m in make_lot_ids)
    day_make = make_t_start[:10]  # 2026-09-20, the day of the make lots
    pack_start = pack_node["t_event"]
    day_pack = pack_start[:10]  # 2026-11-01

    # 2. Tanker runs and their stops (moves), intake tests (lab), farms (farms).
    as_of_in = day_in + "T12:00"
    p_moves_in, moves_in = rd.must("moves", as_of_in, days=1)
    p_lab_in, lab_in = rd.must("lab", as_of_in, days=1)
    p_farms, farms_all = rd.must("farms", as_of_in)

    runs_by_id = {r["run_id"]: r for r in moves_in["tanker_runs"]}
    tests_by_run = {}
    for t in lab_in["intake_tests"]:
        tests_by_run.setdefault(t["run_id"], []).append(t)
    tanker_runs = []
    for rid in tanker_ids:
        r = runs_by_id.get(rid)
        if r is None:
            gaps.append("tanker run %s not in moves at %s" % (rid, as_of_in))
            continue
        tests = sorted(tests_by_run.get(rid, []), key=lambda t: (t["t_tested"], t["test_id"]))
        tanker_runs.append({
            "run_id": rid,
            "tanker_id": r["tanker_id"],
            "route": r["route"],
            "bay": r["bay"],
            "t_depart": r["t_depart"],
            "t_arrive": r["t_arrive"],
            "t_unload_end": r["t_unload_end"],
            "litres": r["litres"],
            "source": {"table": r["source_table"], "record": r["source_record_id"]},
            "stops": [pick(s, ["stop_no", "farm_id", "t_pickup", "litres", "temp_c"]) for s in r["stops"]],
            "intake_tests": [pick(t, ["test_id", "test", "value", "unit", "result", "t_tested"]) for t in tests],
            "intake_tests_all_passed": bool(tests) and all(
                t["result"] in ("passed", "normal", "negative") for t in tests),
            "tests_before_unload_end": bool(tests) and all(
                t["t_tested"] <= r["t_unload_end"] for t in tests),
            "read_moves": p_moves_in,
            "read_lab": p_lab_in,
        })
    farm_rows = {f["farm_id"]: f for f in farms_all}
    farms = []
    for fid in farm_ids:
        f = farm_rows.get(fid)
        if f is None:
            gaps.append("farm %s not in the farm master at %s" % (fid, as_of_in))
            continue
        pickups = [dict(farm_id=fid, run_id=r["run_id"], **pick(s, ["stop_no", "t_pickup", "litres", "temp_c"]))
                   for r in tanker_runs for s in r["stops"] if s["farm_id"] == fid]
        farms.append({
            "farm_id": fid, "name": f["name"], "village": f["village"], "municipality": f["municipality"],
            "lat": f["lat"], "lon": f["lon"], "herd_size": f["herd_size"], "round_id": f["round_id"],
            "pickups": pickups, "read": p_farms,
        })

    # 3. Silo: the trace holds the receipts and draws; the new read `silos` gives the silo id and level.
    silo_lot_id = silo_lot_ids[0]
    silo_node = nodes[silo_lot_id]["record"]
    receipts = sorted(
        ({"run_id": l["from_id"], "litres": l["qty"], "t_event": l["t_event"], "t_recorded": l["t_recorded"],
          "source_table": l["source_table"]} for l in links if l["link_type"] == "unloaded_into"),
        key=lambda x: x["run_id"])
    draws = sorted(
        ({"make_lot_id": l["to_id"], "litres": l["qty"], "t_event": l["t_event"], "t_recorded": l["t_recorded"],
          "source_table": l["source_table"]} for l in links if l["link_type"] == "drawn_from"),
        key=lambda x: x["make_lot_id"])
    silo = {
        "silo_lot_id": silo_lot_id,
        "silo_id": None,
        "litres_total_recorded": silo_node["qty"],
        "t_event": silo_node["t_event"],
        "t_recorded": silo_node["t_recorded"],
        "receipts_from_trace": receipts,
        "receipts_litres_sum": sum(x["litres"] for x in receipts),
        "draws_for_this_lot_from_trace": draws,
        "draws_litres_sum_for_this_lot": sum(x["litres"] for x in draws),
        "read_trace": p_trace,
        "silos_read": {"available": False, "note": "silos read not available", "path": None, "data": None},
    }
    silos_as_of = day_make + "T23:59"
    try:
        p_silos, silos = rd.get("silos", silos_as_of, silo_lot=silo_lot_id)
        silo["silos_read"] = {"available": True, "note": None, "path": p_silos, "data": silos}
        silo["silo_id"] = find_key(silos, "silo_id")
        if silo["silo_id"] is None:
            gaps.append("the silos read answered but holds no silo_id for %s" % silo_lot_id)
    except urllib.error.HTTPError as err:
        if err.code in (400, 404, 405):
            gaps.append("silos read not available (HTTP %s at %s): silo id, level and receipts' silo are null"
                        % (err.code, rd.path("silos", silos_as_of, silo_lot=silo_lot_id)))
        else:
            raise ReadFailed("%s: HTTP %s" % (rd.path("silos", silos_as_of, silo_lot=silo_lot_id), err.code))

    # 4. Make orders and pasteurisation (dairy, two days back from the end of the make day).
    as_of_make = day_make + "T23:59"
    p_dairy_make, dairy_make = rd.must("dairy", as_of_make, days=2)
    mo = {m["make_lot_id"]: m for m in dairy_make["make_orders"]}
    pa = {m["make_lot_id"]: m for m in dairy_make["pasteurisation"]}
    make_lots = []
    for mid in make_lot_ids:
        m, p = mo.get(mid), pa.get(mid)
        if m is None or p is None:
            gaps.append("make lot %s: make order or pasteurisation missing at %s" % (mid, as_of_make))
            continue
        draw = [d for d in draws if d["make_lot_id"] == mid]
        make_lots.append({
            "make_lot_id": mid,
            "vat_id": m["vat_id"], "product": m["product"],
            "litres": m["litres"], "kg": m["kg"],
            "t_start": m["t_start"], "t_end": m["t_end"],
            "t_milk_start": m["t_milk_start"], "t_milk_end": m["t_milk_end"],
            "silo_draw_litres": draw[0]["litres"] if draw else None,
            "silo_draw_t_event": draw[0]["t_event"] if draw else None,
            "pasteurisation": pick(p, ["record_id", "pasteuriser_id", "vat_id", "litres", "t_start", "t_end",
                                       "temp_min_c", "temp_max_c", "temp_limit_c", "hold_s", "hold_limit_s",
                                       "flow_diversions", "result", "checked_by_role"]),
            "read": p_dairy_make,
        })
    ripening_make_day = dairy_make["ripening"]

    # 5. The pack run (dairy at the end of the pack day) and the scanned make lots.
    as_of_pack = day_pack + "T23:00"
    p_dairy_pack, dairy_pack = rd.must("dairy", as_of_pack, days=1)
    runs = [r for r in dairy_pack["pack_runs"] if r["lot_id"] == lot]
    if not runs:
        raise ReadFailed("pack run %s not in dairy at %s" % (lot, as_of_pack))
    pr = runs[0]
    pack_run = {
        "lot_id": lot, "line_id": pr["line_id"], "slicer_id": pr["slicer_id"], "hall": pr["hall"],
        "shift": pr["shift"], "t_start": pr["t_start"], "t_end": pr["t_end"], "packs": pr["packs"],
        "packs_basis": pr["packs_so_far"]["basis"], "rate_per_h": pr["rate_per_h"],
        "stops": [pick(s, ["stop_id", "t_start", "t_end", "reason"]) for s in pr["stops"]],
        "make_lots_scanned": [pick(x, ["make_lot_id", "qty_kg", "t_scanned"]) for x in pr["make_lots"]],
        "read": p_dairy_pack,
    }
    ripening = {
        "basis": "calculated from the records (make orders completed, not yet scanned into a pack run)",
        "plant_wide_kg_at_make_day_end": ripening_make_day["kg"],
        "plant_wide_make_lots_at_make_day_end": ripening_make_day["make_lots"],
        "read_make_day": p_dairy_make,
        "days_make_end_to_pack_start": [
            {"make_lot_id": m["make_lot_id"], "days": minutes_between(m["t_end"], pr["t_start"]) / 1440.0}
            for m in make_lots],
        "days_basis": "arithmetic on two recorded times (make order t_end to pack run t_start)",
        "not_recorded": "brine bath, ripening room, weight lost while ripening",
    }
    for d in ripening["days_make_end_to_pack_start"]:
        d["days"] = round(d["days"], 1)

    # 6. The swab, the result, the alarm, the scope.
    p_lab_alarm, lab_alarm = rd.must("lab", ALARM_AS_OF, days=3)
    p_alarms, alarms = rd.must("alarms", ALARM_AS_OF)
    alarm_items = [a for a in alarms if a.get("lot_id") == lot and a.get("classification") == "alarm"]
    if not alarm_items:
        raise ReadFailed("no alarm on lot %s at %s" % (lot, ALARM_AS_OF))
    al = alarm_items[0]
    sample_id = al["sample_id"]
    sample = [s for s in lab_alarm["samples"] if s["sample_id"] == sample_id][0]
    result = [r for r in lab_alarm["results"] if r["sample_id"] == sample_id][0]
    p_scope, scope = rd.must("scope", ALARM_AS_OF, trigger=sample_id)
    p_clean, clean = rd.must("clean-sheets", ALARM_AS_OF)
    p_dairy_scope, dairy_scope = rd.must("dairy", ALARM_AS_OF, days=6)

    swab = {
        "sample_id": sample_id, "equipment_id": sample["equipment_id"], "site": sample["site"],
        "zone": sample["zone"], "lot_id": sample["lot_id"], "programme": sample["programme"],
        "t_taken": sample["t_taken"], "t_recorded": sample["t_recorded"], "t_sent": sample["t_sent"],
        "sent_how": sample["sent_how"], "lab_id": sample["lab_id"],
        "t_lab_received": sample["t_lab_received"],
        "result": pick(result, ["result_id", "result", "listeria_spp", "stage", "t_received", "t_issued",
                                "t_recorded"]),
        "read": p_lab_alarm,
    }
    ev = al["evidence"]["detail"]
    alarm_rec = {
        "sample_id": sample_id, "report_id": al["report_id"], "kind": al["kind"],
        "classification": al["classification"], "equipment": al["equipment"], "lot_id": al["lot_id"],
        "site": ev["site"], "zone": ev["zone"], "t_recorded": al["t_recorded"],
        "t_swab_taken": al["evidence"]["t_event"], "result_text": ev["result_text"],
        "product_contact": al["product_contact"], "read": p_alarms, "as_of": ALARM_AS_OF,
    }

    sl3 = [m for m in clean["machines"] if m["equipment"] == al["equipment"]]
    last_deep = None
    if sl3:
        deeps = [c for c in sl3[0]["cleans"]
                 if c["clean_type"] == "deep" and c["t_end"] <= swab["t_taken"]]
        if deeps:
            c = sorted(deeps, key=lambda c: c["t_end"])[-1]
            last_deep = {
                "clean_id": c["clean_id"], "t_start": c["t_start"], "t_end": c["t_end"],
                "signed_by": c["signed_by"], "steps_signed": len([s for s in c["steps"] if s.get("done")]),
                "verified": c["verification"]["verified"], "verification_known_at": c["verification"].get("known_at"),
                "check_swabs": [pick(s, ["sample_id", "site", "result"]) if isinstance(s, dict) else s
                                for s in c.get("check_swabs", [])],
                "read": p_clean,
            }
    if last_deep is None:
        gaps.append("no deep clean of %s before the swab in clean-sheets at %s" % (al["equipment"], ALARM_AS_OF))
    cleaning_sheet = {
        "machine": al["equipment"], "last_deep_clean_before_swab": last_deep,
        "cleans_on_run_day_and_after": [
            pick(c, ["clean_id", "clean_type", "t_start", "t_end", "cut_short"])
            for c in (sl3[0]["cleans"] if sl3 else []) if c["t_start"] >= day_pack],
    }

    windows = [{
        "machine": w["machine"], "from": w["from"], "to": w["to"], "cutoff": w["cutoff"],
        "running": w["running"], "from_basis": w["from_basis"],
        "from_clean_id": w["clean"]["clean_id"], "stop_basis": w["stop_basis"],
    } for w in scope["windows"]]
    p_runs = {r["lot_id"]: r for r in dairy_scope["pack_runs"]}
    classes = {}
    for k in ("affected", "uncertain", "suspect"):
        for lid in scope[k]:
            classes[lid] = k
    lots_in_scope = []
    for lid in sorted(classes):
        r = p_runs.get(lid)
        item = {"lot_id": lid, "classification": classes[lid], "why": scope["groups"][lid]["why"]}
        if r:
            item.update(pick(r, ["line_id", "slicer_id", "t_start", "t_end", "packs"]))
        else:
            item.update({"line_id": None, "slicer_id": None, "t_start": None, "t_end": None, "packs": None})
            gaps.append("scope lot %s has no pack run in dairy at %s (days=6)" % (lid, ALARM_AS_OF))
        lots_in_scope.append(item)

    # 7. Cold store: the hero lot's pallets (bins), counts over time, then the in-scope pallets still in store.
    store_times = [day_pack + "T14:00", day_pack + "T20:00", "2026-11-02T05:00", "2026-11-02T06:30",
                   "2026-11-02T07:30", "2026-11-02T08:30", ALARM_AS_OF]
    counts = []
    loaded_at = {}
    for t in store_times:
        p_cs, cs = rd.must("cold-store", t, lot=lot)
        counts.append({
            "as_of": t, "pallets_in_store": len(cs["pallets_in_cold_store"]),
            "pallets_loaded": len(cs["pallets_loaded"]), "packs_in_store": cs["packs_in_cold_store"],
            "stock_by_type": cs["stock_by_type"], "read": p_cs,
        })
        for p in cs["pallets_loaded"]:
            loaded_at[p["pallet_id"]] = pick(p, ["truck_id", "t_load_start"])
    p_cp20, cp20 = rd.must("cold-pallets", day_pack + "T20:00")
    hero_pallets = []
    for p in sorted((p for p in cp20["pallets"] if p["lot_id"] == lot), key=lambda p: p["pallet_id"]):
        row = pick(p, ["pallet_id", "sscc", "bin", "aisle", "bay", "level", "packs", "cases", "customer_gln",
                       "stock_type", "t_put_away"])
        row.update({"truck_id": loaded_at.get(p["pallet_id"], {}).get("truck_id"),
                    "t_load_start": loaded_at.get(p["pallet_id"], {}).get("t_load_start")})
        hero_pallets.append(row)
    p_cp15, cp15 = rd.must("cold-pallets", ALARM_AS_OF)
    in_scope_store = []
    for p in cp15["pallets"]:
        if p["lot_id"] in classes:
            row = pick(p, ["pallet_id", "sscc", "lot_id", "bin", "aisle", "bay", "level", "packs", "cases",
                           "stock_type", "stock_status_id", "t_put_away"])
            row["classification"] = classes[p["lot_id"]]
            in_scope_store.append(row)
    in_scope_store.sort(key=lambda p: p["pallet_id"])
    per_aisle = {}
    for p in in_scope_store:
        a = per_aisle.setdefault(p["aisle"], {"pallets": 0, "quality_hold": 0, "lots": {}})
        a["pallets"] += 1
        a["quality_hold"] += 1 if p["stock_type"] == "quality hold" else 0
        a["lots"][p["lot_id"]] = a["lots"].get(p["lot_id"], 0) + 1

    # 8. Notice: best-before, customers, trucks; moves: the trucks' times.
    p_notice, notice = rd.must("notice", ALARM_AS_OF, lots=lot)
    p_moves_out, moves_out = rd.must("moves", ALARM_AS_OF, days=2)
    lot_row = notice["lots"][0]
    trucks_out = {}
    for t in moves_out["trucks"]:
        mine = [x for x in t.get("lots", []) if x["lot_id"] == lot]
        if mine:
            trucks_out[t["truck_id"]] = (t, mine[0])
    hero_by_truck = {}
    for p in hero_pallets:
        hero_by_truck[p["truck_id"]] = hero_by_truck.get(p["truck_id"], 0) + 1
    trucks, customers = [], []
    for c in notice["customers"]:
        for tr in c["trucks"]:
            t, mine = trucks_out.get(tr["truck_id"], (None, None))
            if t is None:
                gaps.append("truck %s not in moves at %s" % (tr["truck_id"], ALARM_AS_OF))
                continue
            line = [x for x in tr["lines"] if x["lot_id"] == lot][0]
            trucks.append({
                "truck_id": t["truck_id"], "channel": t["channel"], "customer_gln": t["customer_gln"],
                "place_id": t["place_id"], "t_load_start": t["t_load_start"], "t_depart": t["t_depart"],
                "t_arrive": t["t_arrive"], "t_unload_end": t["t_unload_end"],
                "arrival_is_plan": "t_arrive" in t.get("planned", []),
                "delivery_id": tr["delivery_id"],
                "hero_lot_packs": mine["packs"], "hero_lot_pallets": hero_by_truck.get(t["truck_id"]),
                "hero_lot_pallet_ids": line["pallet_ids"],
                "truck_pallets_all_lots": t["pallets"], "truck_packs_all_lots": t["packs"],
                "read_moves": p_moves_out, "read_notice": p_notice,
            })
        customers.append({
            "customer_gln": c["customer_gln"], "name": c["name"], "town": c["town"], "channel": c["channel"],
            "place_id": c["place_id"], "packs": c["packs"], "pallets": c["pallets"], "cases": c["cases"],
            "pallets_arrived": c["pallets_arrived"], "t_first_arrive": c["t_first_arrive"],
            "read": p_notice,
        })
    trucks.sort(key=lambda t: t["t_load_start"])
    customers.sort(key=lambda c: c["customer_gln"])
    lot_info = {
        "lot_id": lot, "product": lot_row["product"], "barcode": lot_row["barcode"],
        "best_before": lot_row["best_before"], "packs_made": lot_row["packs_made"],
        "packs_put_away": lot_row["packs_put_away"], "packs_despatched": lot_row["packs_despatched"],
        "read": p_notice,
    }

    # Check: the two reads of the 30 pallets' bins agree.
    cs20 = [c for c in counts if c["as_of"] == day_pack + "T20:00"][0]
    if cs20["pallets_in_store"] != len(hero_pallets):
        gaps.append("cold-store and cold-pallets disagree on the pallet count at %s" % cs20["as_of"])

    in_scope_total = len(in_scope_store)
    hold_total = sum(1 for p in in_scope_store if p["stock_type"] == "quality hold")
    hero_in_store_alarm = [c for c in counts if c["as_of"] == ALARM_AS_OF][0]["pallets_in_store"]

    # 9. The claim table.
    checks = []

    def check(cid, claim, plan, records):
        verdict = "CONFIRMED" if str(plan) == str(records) else "DIFFERENT"
        checks.append({"id": cid, "claim": claim, "plan": plan, "records": records, "verdict": verdict})

    first_run = [r for r in tanker_runs if r["run_id"] == "T-1031/2026-09-19/1"]
    check("pack-line", "line of the pack run", "LN-3", pack_run["line_id"])
    check("pack-slicer", "slicer of the pack run", "SL-3", pack_run["slicer_id"])
    check("pack-start", "pack run start", "2026-11-01T06:05", pack_run["t_start"])
    check("pack-end", "pack run end", "2026-11-01T14:00", pack_run["t_end"])
    check("pack-packs", "packs of the run", 32760, pack_run["packs"])
    check("pack-stops", "stops of the run (plan: 'the two stops')", 2, len(pack_run["stops"]))
    check("make-lots", "make lots behind the pack lot", "M2665-55,M2665-56,M2665-57", ",".join(make_lot_ids))
    check("make-vats", "vats of the make lots", "VAT-7,VAT-8,VAT-1", ",".join(m["vat_id"] for m in make_lots))
    check("make-day", "day the make lots were made", "2026-09-20", day_make)
    check("pasteuriser-pass", "pasteurisation result of each make lot (plan: PASS)", "passed,passed,passed",
          ",".join(m["pasteurisation"]["result"] for m in make_lots))
    check("silo-lot", "silo lot", "RM-260919-S1", silo_lot_id)
    check("silo-id", "silo of the silo lot", "SILO-1", silo["silo_id"] if silo["silo_id"] else "null (silos read not available)")
    check("silo-loads", "tanker loads in the silo lot (plan: this one plus 6 others)", 7, len(receipts))
    check("tanker-runs", "tanker runs", 7, len(tanker_runs))
    check("tanker-T-1031", "T-1031/2026-09-19/1 among the runs", "yes", "yes" if first_run else "no")
    check("farms", "farms", 12, len(farms))
    check("farm-F-0101", "F-0101 among the farms", "yes", "yes" if "F-0101" in farm_ids else "no")
    check("intake-tests", "intake tests of the 7 runs, in recorded order, all PASS", "all passed",
          "all passed" if all(r["intake_tests_all_passed"] for r in tanker_runs) else "not all passed")
    check("intake-before-unload-end", "tests recorded before the unloading ends", "yes",
          "yes" if all(r["tests_before_unload_end"] for r in tanker_runs) else "no")
    check("pallets", "pallets of the lot", 30, len(hero_pallets))
    check("trucks", "trucks", 4, len(trucks))
    check("customers", "customers", 4, len(customers))
    check("swab-taken", "swab taken at (plan: 10:30)", "10:30", swab["t_taken"][-5:])
    check("swab-sample", "alarm sample", "S-26-1159", sample_id)
    check("alarm-time", "alarm recorded 3 Nov 15:00", "2026-11-03T15:00", alarm_rec["t_recorded"])
    check("alarm-equipment", "alarm equipment", "SL-3", alarm_rec["equipment"])
    check("alarm-lot", "alarm lot", lot, alarm_rec["lot_id"])
    check("scope-affected", "scope: affected lots", 20, scope["counts"]["affected"])
    check("scope-uncertain", "scope: uncertain lots", 4, scope["counts"]["uncertain"])
    check("scope-clear", "scope: clear lots", 976, scope["counts"]["clear"])
    check("scope-window", "one window, on the slicer, to the alarm time", "SL-3 to 2026-11-03T15:00",
          "%s to %s" % (windows[0]["machine"], windows[0]["to"]) if len(windows) == 1 else "%d windows" % len(windows))
    check("hero-left", "hero lot's pallets still in store at the alarm (plan: none, they had left)", 0,
          hero_in_store_alarm)
    check("scope-store", "in-scope pallets still in store at the alarm (plan: no figure)", "not stated",
          "%d pallets (%d with quality hold)" % (in_scope_total, hold_total))
    check("best-before", "best-before date (plan: from notice)", "not stated", lot_info["best_before"])

    # Plan values that the records could not check are marked, not guessed.
    for c in checks:
        if c["plan"] == "not stated":
            c["verdict"] = "RECORDS ONLY"
        if str(c["records"]).startswith("null ("):
            c["verdict"] = "NOT READABLE"

    pack = {
        "lot_id": lot,
        "run": args.run,
        "cursor": rd.cursor,
        "synthetic": True,
        "plan": PLAN_NOTE,
        "alarm_as_of": ALARM_AS_OF,
        "lot": lot_info,
        "journey": {
            "1_2_farms_and_tankers": {"farms": farms, "tanker_runs": tanker_runs},
            "3_4_reception": {"note": "bay and times are in each tanker run; the tests are in its intake_tests",
                              "read_moves": p_moves_in, "read_lab": p_lab_in},
            "5_silo": silo,
            "6_7_pasteurisation_and_vats": {"make_lots": make_lots},
            "8_ripening": ripening,
            "9_pack_run": {"pack_run": pack_run, "cleaning_sheet": cleaning_sheet, "swab": swab},
            "10_cold_store": {
                "pallets": hero_pallets, "pallets_read": p_cp20, "pallets_as_of": day_pack + "T20:00",
                "counts_over_time": counts,
                "best_before": lot_info["best_before"],
            },
            "11_12_trucks_and_customers": {"trucks": trucks, "customers": customers},
        },
        "alarm": {
            "alarm": alarm_rec,
            "swab": swab,
            "scope": {
                "trigger": sample_id, "as_of": ALARM_AS_OF, "read": p_scope,
                "phase": scope["phase"], "counts": scope["counts"], "windows": windows,
                "layout_source": scope["layout_source"],
                "lots": lots_in_scope, "read_pack_runs": p_dairy_scope,
            },
            "in_scope_pallets_in_store": {
                "as_of": ALARM_AS_OF, "read": p_cp15, "count": in_scope_total, "quality_hold": hold_total,
                "per_aisle": per_aisle, "store_total_pallets": cp15["count"], "store_total_held": cp15["held"],
                "pallets": in_scope_store,
            },
            "hero_lot_pallets_still_in_store": hero_in_store_alarm,
            "customers_reached_by_hero_lot": [c["customer_gln"] for c in customers],
        },
        "checks": checks,
        "gaps": sorted(set(gaps + [
            "the records hold no road positions between recorded times (no GPS): drawn lines are estimates",
            "brine bath, ripening room and place in the ripening store are not recorded",
            "the scope lists lots, not pallets: pallets in scope come from cold-pallets by lot",
        ])),
        "reads": sorted(set(rd.reads)),
    }

    out = args.out
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(pack, fh, sort_keys=True, indent=1, ensure_ascii=False)
        fh.write("\n")

    out_stream = sys.stdout
    try:
        out_stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    w = max(len(c["claim"]) for c in checks)
    print("%-*s | %-28s | %-34s | %s" % (w, "claim", "plan", "records", "verdict"))
    for c in checks:
        print("%-*s | %-28s | %-34s | %s" % (w, c["claim"], str(c["plan"])[:28], str(c["records"])[:34],
                                            c["verdict"]))
    print("reads: %d, gaps: %d, written: %s" % (len(set(rd.reads)), len(pack["gaps"]), out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
