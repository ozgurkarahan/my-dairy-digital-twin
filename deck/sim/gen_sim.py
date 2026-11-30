#!/usr/bin/env python3
"""Plant simulator, version 3 (data version 13 since 15 November 2026: quantities made coherent): minute-level events, two prepared alarms (A and C).
Generates deck/data/sim-events.js, deck/sim/DATA.md and docs/sim-assumptions.md
from deck/sim/assumptions.json (single source of every figure). Standard library only.

Usage: python deck/sim/gen_sim.py [--seed N] [--check] [--out PATH] [--docs-suffix S]
  --out           output .js (default deck/data/sim-events.js; relative paths are from the project root)
  --docs-suffix   suffix for the two generated documents, e.g. -next gives docs/sim-assumptions-next.md
                  and deck/sim/DATA-next.md
  --check         also compares a second, separate process (different hash seed) byte for byte
Everything added in version 3 draws from a SEPARATE random stream (seed + 1000).
"""
import argparse
import hashlib
import json
import math
import os
import random
import re
import subprocess
import sys
from collections import Counter
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))
import real_roads  # real road times between the places of the Denmark map (version 8)
A_JSON = HERE / "assumptions.json"
OUT_JS = ROOT / "deck" / "data" / "sim-events.js"
OUT_MD = ROOT / "docs" / "sim-assumptions.md"
OUT_DATA = HERE / "DATA.md"
OUT_NAME = ["sim-events.js"]  # file name shown in the generated DATA document (set by main)

CHANNELS = ["retailer", "wholesaler", "manufacturer", "export"]
ROAD = {"retailer": "road_r", "wholesaler": "road_w", "manufacturer": "road_m", "export": "road_x"}
DEST = {"retailer": "dc", "wholesaler": "wh", "manufacturer": "cg", "export": "importer"}
WD = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
MAKE_ANCHOR = ("M2609-14", 0, 3, "A")  # (id, day, line, shift): the first make-lot sliced on line 3, first shift, on Day 0

PLACES = [
    ("cold", "Our cold store", "dairy", "cold"),
    ("cold_held", "Our cold store (held)", "dairy", "cold"),
    ("road_r", "On our trucks to the retailer", "dairy", "dock"),
    ("road_w", "On our trucks to the wholesaler", "dairy", "dock"),
    ("road_m", "On our trucks to the food manufacturer", "dairy", "dock"),
    ("road_x", "On our trucks to the export importer", "dairy", "dock"),
    ("dc", "Retailer distribution centre", "customer", "dc"),
    ("shops", "Retailer shop shelves", "customer", "store"),
    ("homes", "Sold to shoppers (at home)", "nobody", "home"),
    ("wh", "Wholesaler warehouse", "customer", "wh"),
    ("outlets", "Small shops, restaurants and canteens", "customer", "outlets"),
    ("outlets_used", "Sold or served by outlets", "nobody", "outlets"),
    ("cg", "Food manufacturer's store", "customer", "cg"),
    ("cg_used", "Used in other foods", "nobody", "cg"),
    ("importer", "Export importer", "customer", "export"),
    ("export_sold", "Sold abroad", "nobody", "export"),
]
PLACE_IDS = [p[0] for p in PLACES]

LOC_BASES = {  # invented 12-digit bases; check digit added (GS1 mod 10); fictitious
    "retailer_dc": ["401234500001", "401234500002", "401234500003"],
    "wholesaler_wh": ["401234510001", "401234510002", "401234510003"],
    "manufacturer_store": ["401234520001", "401234520002", "401234520003"],
    "importer": ["401234530001", "401234530002", "401234530003"],
}
LOC_KEY = {"retailer": "retailer_dc", "wholesaler": "wholesaler_wh",
           "manufacturer": "manufacturer_store", "export": "importer"}


class CheckFailed(Exception):
    pass


def gln(base):
    s = sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(base))
    return base + str((10 - s % 10) % 10)


def strip_notes(o):
    if isinstance(o, dict):
        return {k: strip_notes(v) for k, v in o.items() if k != "_note"}
    if isinstance(o, list):
        return [strip_notes(v) for v in o]
    return o


def n(x):
    return f"{x:,}"


def dayfmt(d):
    return "Day 0" if d == 0 else (f"Day +{d}" if d > 0 else f"Day −{-d}")


def hhmm(h, m=0):
    return f"{h:02d}:{m:02d}"


def mm2hm(m):
    return f"{m // 60:02d}:{m % 60:02d}"


def amt(m, t):
    t0, t1, p = m[0], m[1], m[6]
    if t1 == t0:
        return p if t >= t0 else 0
    if t <= t0:
        return 0
    if t >= t1:
        return p
    return p * (t - t0) // (t1 - t0)


def state(moves, t):
    d = dict.fromkeys(PLACE_IDS, 0)
    for m in moves:
        if m[0] <= t:
            a = amt(m, t)
            if a:
                if m[4] is not None:
                    d[m[4]] -= a
                d[m[5]] += a
    return d


def split_weighted(total, weights):
    """Largest remainder split of an integer in proportion to weights (Fractions); ties by position."""
    W = sum(weights)
    q, r = [], []
    for w in weights:
        a, b = divmod(Fraction(total) * w, W)
        q.append(int(a))
        r.append(b)
    left = total - sum(q)
    order = sorted(range(len(weights)), key=lambda i: (-r[i], i))
    for i in order[:left]:
        q[i] += 1
    return q


def split_cases(packs, ppc, share):
    assert packs % ppc == 0
    cases = packs // ppc
    w = [Fraction(str(share[c])) for c in CHANNELS]
    q = split_weighted(cases, w)
    return {c: q[i] * ppc for i, c in enumerate(CHANNELS)}


def scope(lots, alarm_slicer, alarm, cleanings, cleanT, stop_hall, offcut_lines):
    """{lot id: (group, why)} for every lot. A general function of (slicer, alarm time)."""
    cl = [(cleanT(c["day"]), c["day"]) for c in cleanings if c["slicer"] == alarm_slicer and cleanT(c["day"]) < alarm]
    last_clean, clean_day = max(cl)
    out = {}
    for l in lots:
        if l["product"] == "sliced" and l["slicer"] == alarm_slicer and last_clean < l["start"] < alarm:
            out[l["id"]] = ("affected", f"Ran on slicer {alarm_slicer} after its last verified cleaning ({dayfmt(clean_day)})")
    aff_lines = {l["line"] for l in lots if l["id"] in out}
    for l in lots:
        if l["id"] in out:
            continue
        if l["product"] == "sliced":
            if l["slicer"] == alarm_slicer:
                out[l["id"]] = ("clear", f"Made before the last verified cleaning of slicer {alarm_slicer}")
            elif l["hall"] != stop_hall:
                out[l["id"]] = ("clear", "Other hall")
            else:
                out[l["id"]] = ("clear", f"Line {l['line']} on its own slicer that day")
        else:
            if l["offcutSources"] is not None:
                if any(out.get(s, ("", ""))[0] == "affected" for s in l["offcutSources"]):
                    out[l["id"]] = ("affected", "Offcut record names affected lots")
                else:
                    out[l["id"]] = ("clear", "Offcut record names only clear lots")
            else:
                if any(x in aff_lines for x in offcut_lines):
                    out[l["id"]] = ("uncertain", "Offcut record missing")
                else:
                    out[l["id"]] = ("clear", "Offcut record missing, but no feeding line has affected lots")
    return out


def build(A, seed):
    cal, plant, prod, mv, rec = A["calendar"], A["plant"], A["products"], A["movement"], A["records"]
    up = A["upstream"]
    first, last = cal["window_first_day"], cal["window_last_day"]
    d_start = first - cal["warmup_days"]
    d_end = cal["sim_end_day"]
    day0 = date.fromisoformat(cal["day0_date"])

    def Tf(day, hour, minute=0):
        return ((day - first) * 24 + hour) * 60 + minute

    def cdate(day):
        return day0 + timedelta(days=day)

    def R(name):
        return random.Random(f"{seed}:{name}")

    t_end = Tf(d_end, cal["sim_end_hour"])
    sc = A["scenarios"][0]
    al = sc["alarm"]
    sg = sc["signed"]
    lines = plant["lines"]
    ppc = prod["sliced"]["packs_per_case"]
    shifts = []
    for s_ in plant["shifts"]:
        (h0, m0), (h1, m1) = [[int(x) for x in s_[k].split(":")] for k in ("start", "end")]
        shifts.append(dict(id=s_["id"], start=h0 * 60 + m0, end=h1 * 60 + m1))
    cleanT = lambda day: Tf(day, 0) + shifts[-1]["end"]  # a verified cleaning is the full cleaning after the last shift of its day
    # The alarm: if a line has packed nothing by the alarm (its start delay), the alarm moves later in that shift.
    a0 = Tf(al["day"], al["hour"], al["minute"])
    ashift = 0
    for L_ in lines:
        for s_ in shifts:
            st0 = Tf(al["day"], 0) + s_["start"]
            if st0 <= a0 < Tf(al["day"], 0) + s_["end"]:
                ashift = max(ashift, st0 + L_["start_minute"] + -(-ppc * 60 // L_["packs_per_hour"]) - a0)
    alarm = a0 + ashift
    signT = Tf(sg["day"], sg["hour"], sg["minute"]) + ashift
    alarm72 = alarm + 72 * 60
    trig_slicer = sc["trigger"]["slicer"]
    stop_hall = next(l["hall"] for l in lines if l["slicer"] == trig_slicer and l["product"] == "sliced")
    offcut = rec["offcut_records"]
    offcut_lines = offcut["source_lines"]
    present = set(offcut["record_present_days"])
    ss = plant["short_stops"]

    ppc = prod["sliced"]["packs_per_case"]
    cpp = prod["sliced"]["cases_per_pallet"]
    assert all(p["packs_per_case"] == ppc and p["cases_per_pallet"] == cpp for p in prod.values() if isinstance(p, dict))
    pallet_packs = ppc * cpp

    def lot_id(day, line, shift):
        d = cdate(day)
        return "L%02d%03d%d%s" % (d.year % 100, d.timetuple().tm_yday, line, shift)

    # make-lot numbering: 24 make-lots a day in start order; a batch block covers 3 days (72 sequence numbers, version 13; it was
    # 4 days of 84), so codes are unique and keep two digits; the numbering is anchored on the first make-lot of line 3, first shift,
    # on Day 0 (M2609-14)
    mpd = up["make_lots_per_day"]
    sliced_lines = [l["line"] for l in lines if l["product"] == "sliced"]
    ripe = up["ripening_days"]
    slots = [(s_["id"], ln) for s_ in shifts for ln in sliced_lines]
    pattern = up["make_lots_per_sliced_lot"]
    assert len(pattern) == len(slots) and sum(pattern) == mpd and min(pattern) >= 2 and max(pattern) <= 3
    slot_j, acc_ = {}, 0
    for slot, k_ in zip(slots, pattern):
        slot_j[slot] = (acc_, k_)
        acc_ += k_
    slot_of_j = {j0_ + q_: (slot, q_) for slot, (j0_, k_) in slot_j.items() for q_ in range(k_)}
    a_id, a_day, a_line, a_shift = MAKE_ANCHOR
    a_date = cdate(a_day - ripe)
    a_blk = int(a_id[3:5])
    blk_days = up["make_lot_block_days"]
    assert a_id[1:3] == "%02d" % (a_date.year % 100)
    seq_off = int(a_id[-2:]) - slot_j[(a_shift, a_line)][0]
    assert 0 <= seq_off and (blk_days - 1) * mpd + mpd - 1 + seq_off < 100, "make-lot sequence numbers need more than two digits"

    def make_id(d, j):
        k_ = (d - a_date).days
        return "M%02d%02d-%02d" % (d.year % 100, (a_blk + k_ // blk_days) % 100, (mpd * (k_ % blk_days) + j + seq_off))

    # version 13: the weight of a make-lot follows from the lot it is cut into (audit, Fix plan b1). The packs of a FULL shift of that
    # lot, divided by what survives ripening and slicing, shared over its make-lots, each within the seeded noise, rounded to 10 kg
    yl = up["cheese_yield"]
    keep = (1 - yl["ripening_loss"]) * yl["packs_share"]
    assert abs(yl["packs_share"] + yl["offcut_share"] + yl["cut_loss_share"] - 1) < 1e-9

    def make_kgs(full_packs, grams, mids):
        total = full_packs * grams / 1000 / keep
        out = []
        for mid in mids:
            u = random.Random(f"{seed}:mkkg:{mid}").uniform(-yl["make_lot_kg_noise"], yl["make_lot_kg_noise"])
            out.append(int(round(total / len(mids) * (1 + u) / 10)) * 10)
        return out

    # locations
    rng = random.Random(seed)
    locs = {}
    for key in sorted(LOC_BASES):
        locs[key] = gln(rng.choice(LOC_BASES[key]))

    # ---- settings of the other alarm (C); since version 9 there are two alarms, A and C
    sc_by = {s_["id"]: s_ for s_ in A["scenarios"]}
    scC = sc_by["C"]
    T_of = lambda d: Tf(d["day"], d["hour"], d["minute"]) + ashift
    for s_ in (scC,):
        assert T_of(s_["alarm"]) == alarm, "all alarms come at the same clock time"
    hall_of_line = {l["line"]: l["hall"] for l in lines}
    hall_of_slicer = lambda sl_: next(l["hall"] for l in lines if l["slicer"] == sl_ and l["product"] == "sliced")
    # alarm C (version 7): the contract lab tests a finished pack for our routine check; the pack names its lot but not the machine
    C_named = lot_id(scC["trigger"]["lot_day"], scC["trigger"]["lot_line"], scC["trigger"]["lot_shift"])
    C_hall = hall_of_line[scC["trigger"]["lot_line"]]
    C_s1, C_s2 = scC["scopes"]
    C_slicer = C_s2["slicer"]
    assert hall_of_slicer(C_slicer) == C_hall, "C: the positive slicer is in the hall of the named lot"
    C_sign1, C_sign2 = T_of(C_s1["signed"]), T_of(C_s2["signed"])
    C_swab_T = alarm + scC["swab_result_hours"] * 60
    # alarm A (version 10): new swabs of slicer 4, the grater and the shared points of hall B are taken at the alarm; they come back
    # negative confirm_swab_result_hours later; the held lots that the scope clears are released 35 minutes after that, not at the signature
    A_swab_T = alarm + sc["confirm_swab_result_hours"] * 60
    A_release_T = A_swab_T + (signT - alarm)
    assert C_sign2 == C_swab_T + (signT - alarm), "C: second signature = swab result + 35 minutes"
    assert C_sign1 == signT
    assert scC["trigger"]["result_day"] == al["day"] and scC["trigger"]["sampled_day"] == scC["trigger"]["lot_day"]
    rc = A["recall_clock"]
    dw0, dw1 = [round(h * 60) for h in mv["dispatch_window_next_day"]]
    ltime = mv["truck_load_minutes"]
    wt = {k: Fraction(str(v)) for k, v in mv["weekday_sales_weight"].items()}
    cleanings = rec["verified_cleanings"]

    def R2(name):  # the SEPARATE random stream for everything added in version 3
        return random.Random(f"{seed + 1000}:{name}")

    # ---- lots (one generator for every timeline): one lot = one line, one shift
    def gen_lots(sh, cutT, days_=None):
        out = []
        for day in (range(d_start, d_end + 1) if days_ is None else days_):
            for shf in shifts:
                for L in lines:
                    rate = L["packs_per_hour"]
                    start = Tf(day, 0) + shf["start"] + L["start_minute"]
                    run_end = Tf(day, 0) + shf["end"]
                    end = run_end
                    cut = False
                    if sh is not None and L["hall"] == sh:
                        if start >= cutT:
                            continue
                        if run_end > cutT:
                            end, cut = cutT, True
                    lr = R(f"lot:{day}:{shf['id']}:{L['line']}")
                    k = lr.randint(ss["per_lot_min"], ss["per_lot_max"])
                    durs = [lr.randint(ss["minutes_min"], ss["minutes_max"]) for _ in range(k)]
                    guard, gap = 10, 5
                    free = (run_end - start) - 2 * guard - sum(durs) - gap * max(0, k - 1)
                    assert free >= 0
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
                    if cut:
                        segs = [[a, min(b, cutT)] for a, b in segs if a < cutT]
                        stops = [[a, min(b, cutT)] for a, b in stops if a < cutT]
                    segs = [[a, b, rate * (b - a) // 60] for a, b in segs]
                    exc = sum(s[2] for s in segs) % ppc
                    for s in reversed(segs):
                        take = min(exc, s[2])
                        s[2] -= take
                        exc -= take
                        if exc == 0:
                            break
                    segs = [s for s in segs if s[2] > 0]
                    packs = sum(s[2] for s in segs)
                    assert packs % ppc == 0 and packs > 0, "a lot would have no pack"
                    sl = L["slicer"]  # no slicer override since version 9 (asserted below)
                    srcs = None
                    if L["product"] == "grated" and day in present:
                        srcs = [lot_id(day + offcut["source_day_offset"], s, shf["id"]) for s in offcut_lines]
                    mk = []
                    if L["product"] == "sliced":
                        j0, kk = slot_j[(shf["id"], L["line"])]
                        md = cdate(day - ripe)
                        mk = [make_id(md, j0 + q) for q in range(kk)]
                    out.append(dict(id=lot_id(day, L["line"], shf["id"]), line=L["line"], hall=L["hall"], day=day,
                                    shift=shf["id"], product=L["product"], packs=packs, window=first <= day <= last,
                                    slicer=sl, own_slicer=L["slicer"], offcutSources=srcs, start=start, end=end,
                                    cut=cut, run_end=run_end, rate=rate, segments=segs, stops=stops, makeLots=mk))
        out.sort(key=lambda l: (l["day"], l["shift"], l["line"]))
        return out

    assert not rec["slicer_overrides"], "slicer overrides were removed in version 9 (docs/decision-two-alarms-no-borrowed-slicer.md)"
    lots = gen_lots(stop_hall, alarm)
    idx = {l["id"]: i for i, l in enumerate(lots)}
    for l in lots:
        if l["offcutSources"]:
            assert all(s in idx for s in l["offcutSources"])
    groups_all = scope(lots, trig_slicer, alarm, cleanings, cleanT, stop_hall, offcut_lines)

    lots_C = gen_lots(C_hall, alarm)
    lots_N = gen_lots(None, None)
    gidx = dict(idx)  # global lot index: version 2 lots keep their index; lots that only exist in another timeline follow
    for l in sorted((x for L_ in (lots_C, lots_N) for x in L_), key=lambda x: (x["day"], x["shift"], x["line"])):
        if l["id"] not in gidx:
            gidx[l["id"]] = len(gidx)
    id_of = {v: k for k, v in gidx.items()}
    groups_C2_all = scope(lots_C, C_slicer, alarm, cleanings, cleanT, C_hall, offcut_lines)
    groups_C_all = groups_C2_all

    def first_scope(lots_x, hall, named, named_why, tied_all):
        # the first scope of a pack alarm (C), from the production records (version 11): the pack names its lot but not the machine.
        # The named lot is affected. Suspect = every other lot the records tie to it: (a) the lots the slicer rule marks affected
        # (same slicer since its last verified deep clean, and the lots that took their offcuts), (b) lots that share a make-lot with it
        # on any line or hall. Everything else is clear by the records; the hold of the hall stock does not change.
        nl = next(l for l in lots_x if l["id"] == named)
        named_mk = set(nl["makeLots"])
        by_id = {l["id"]: l for l in lots_x}
        out = {}
        for l in lots_x:
            tie = None
            if l["id"] != named:
                if tied_all[l["id"]][0] == "affected":
                    if l["product"] == "sliced":
                        tie = f"Ran on slicer {l['slicer']} since its last verified deep clean; the source is not confirmed yet"
                    else:
                        tie = f"Took offcuts of a lot that ran on slicer {C_slicer}; the source is not confirmed yet"
                elif named_mk & set(l["makeLots"]):
                    tie = "Cut from the same make-lot as the positive lot"
            if l["id"] == named:
                out[l["id"]] = ("affected", named_why)
            elif not l["window"]:
                out[l["id"]] = ("clear", "Outside the window")
            elif tie:
                out[l["id"]] = ("suspect", tie)
            elif l["hall"] != hall:
                out[l["id"]] = ("clear", "Other hall")
            else:
                out[l["id"]] = ("clear", "No shared slicer, make-lot or offcuts with the positive lot")
        return out

    groups_C1_all = first_scope(lots_C, C_hall, C_named, "A finished pack tested by the contract lab carries this lot code", groups_C2_all)
    C_mk_added = [i for i, v in groups_C1_all.items() if v[1].startswith("Cut from the same make-lot")]
    assert not C_mk_added, f"C: the make-lot rule adds lots to the first scope: {C_mk_added}"  # make-lots are per line and shift; if this ever adds lots, the headline counts change
    assert groups_C2_all[C_named][0] == "affected", f"C: the named lot {C_named} is not inside the affected window of slicer {C_slicer}"

    def rel_of(g_all, T):
        return {i: T for i, (g, _) in g_all.items() if g == "clear"}

    # tlA0 is alarm A as it was up to version 9 (release at the signature). It is only the base that keeps the trucks of version 9
    # (same random draws); tlA is alarm A since version 10 and is derived from it.
    tlA0 = dict(id="A0", lots=lots, hold=dict(hall=stop_hall, t=alarm, release=rel_of(groups_all, signT)))
    tlA = dict(id="A", lots=lots, hold=dict(hall=stop_hall, t=alarm, release=rel_of(groups_all, A_release_T)))
    _rel_lines = sorted({l["line"] for l in lots if l["id"] in tlA["hold"]["release"] and l["hall"] == stop_hall
                         and Tf(l["day"] + 1, 0) + dw0 > alarm})
    assert len(_rel_lines) == 1, f"A: the held lots that the scope clears are expected on one line, got {_rel_lines}"
    A_held_line = _rel_lines[0]
    _oth = sorted({l["slicer"] for l in lots if l["hall"] == stop_hall and l["product"] == "sliced" and l["slicer"] != trig_slicer})
    assert len(_oth) == 1
    A_new_swab_slicer = _oth[0]
    tlC = dict(id="C", lots=lots_C, hold=dict(hall=C_hall, t=alarm, release=rel_of(groups_C2_all, C_sign2)))
    tlN = dict(id="none", lots=lots_N, hold=None)

    # ---- moves, trucks (one engine for every timeline)
    key = lambda m: (m[0], m[3], m[2], m[1], m[4] or "", m[5], m[6], m[7] or "")
    def pallets_of(packs):
        out_, cases_ = [], packs // ppc
        while cases_ > 0:
            take_ = min(cases_, cpp)
            out_.append(take_ * ppc)
            cases_ -= take_
        return out_

    def ship_moves(ship, mult=Fraction(1), la=None):
        dday, c, li, packs = ship
        D = dday - 1
        r = mv[c]
        out = []

        def addm(t0, t1, typ, f, to, p):
            if p > 0:
                out.append([t0, t1, typ, li, f, to, p, None])

        def sell(d0, nd, hopen, hclose, typ, f, to):
            nd = Fraction(str(nd)) * mult
            ws = [wt[WD[cdate(d0 + k).weekday()]] * min(Fraction(1), nd - k) for k in range(math.ceil(nd))]
            for k, part in enumerate(split_weighted(packs, ws)):
                addm(Tf(d0 + k, hopen), Tf(d0 + k, hclose), typ, f, to, part)

        if c == "export":
            d1 = D + 1 + r["road_days"] + r["importer_stay_days"]
        else:
            d1 = D + 1 + r["stay_days"]
        if la is not None:
            assert Tf(d1, r["open_hour"]) >= la[(li, c)], (c, d1, li, la[(li, c)])
        if c == "retailer":
            addm(Tf(d1, r["open_hour"]), Tf(d1, r["open_hour"]), "shelved", "dc", "shops", packs)
            sell(d1, r["sell_days"], r["open_hour"], r["close_hour"], "sold", "shops", "homes")
        elif c == "wholesaler":
            addm(Tf(d1, r["open_hour"]), Tf(d1, r["open_hour"]), "shelved", "wh", "outlets", packs)
            sell(d1, r["use_days"], r["open_hour"], r["close_hour"], "used", "outlets", "outlets_used")
        elif c == "manufacturer":
            sell(d1, r["use_days"], r["open_hour"], r["close_hour"], "used", "cg", "cg_used")
        else:
            sell(d1, r["sell_days"], r["open_hour"], r["close_hour"], "sold", "importer", "export_sold")
        return out

    def np_of(comp):
        return sum(-(-p // pallet_packs) for p in comp.values())

    def derive_trucks(base, ships, tid):
        rg = R2(f"trucks:{tid}")
        removed, added = Counter(base["ships"]) - Counter(ships), Counter(ships) - Counter(base["ships"])
        trs = []
        for t in base["trucks"]:
            u = dict(t)
            u["comp"] = {li: p for li, p in t["lots"]}
            assert np_of(u["comp"]) == t["pallets"]
            trs.append(u)
        for (dday, c, li, packs) in sorted(removed):
            for u in trs:
                if u["day"] == dday and u["channel"] == c and li in u["comp"]:
                    del u["comp"][li]
        trs = [u for u in trs if u["comp"]]
        nxt = {}
        for t in base["trucks"]:
            nxt[t["day"]] = max(nxt.get(t["day"], 0), int(t["id"].rsplit("-", 1)[1]))
        for (dday, c, li, packs) in sorted(added, key=lambda s_: (s_[0], CHANNELS.index(s_[1]), s_[2])):
            for p in pallets_of(packs):
                tgt = next((u for u in trs if u["day"] == dday and u["channel"] == c
                            and np_of(u["comp"]) < mv["truck_pallets"]), None)
                if tgt is None:
                    for _ in range(500):
                        dep = Tf(dday, 0) + rg.randint(dw0, dw1)
                        ls = dep - ltime
                        free = [b for b in range(1, 6) if not any(
                            u["bay"] == b and u["loadStart"] < dep and ls < u["depart"] for u in trs)]
                        if free:
                            bay = rg.choice(free)
                            break
                    else:
                        raise CheckFailed("6: no free dock bay")
                    nxt[dday] = nxt.get(dday, 0) + 1
                    drive = mv[c]["road_days"] * 1440 if c == "export" else round(mv[c]["drive_hours"] * 60)
                    tgt = dict(id="TR-%03d-%d" % (cdate(dday).timetuple().tm_yday, nxt[dday]), channel=c, bay=bay,
                               day=dday, loadStart=ls, depart=dep, arrive=dep + drive, dest=DEST[c],
                               location=locs[LOC_KEY[c]], comp={})
                    trs.append(tgt)
                tgt["comp"][li] = tgt["comp"].get(li, 0) + p
        out = []
        for u in trs:
            comp = u.pop("comp")
            u["lots"] = [[li, p] for li, p in comp.items()]
            u["pallets"] = np_of(comp)
            u["packs"] = sum(comp.values())
            out.append(u)
        out.sort(key=lambda u: (u["day"], u["depart"], u["id"]))
        return out

    def run_timeline(tl, base):
        lots_t, hold = tl["lots"], tl["hold"]
        mvs, ships, held = [], [], {}

        def add(t0, t1, typ, li, f, to, packs, ref=None):
            if packs > 0:
                mvs.append([t0, t1, typ, li, f, to, packs, ref])

        def plan_ship(li, l, packs, dday):
            ch = split_cases(packs, ppc, prod[l["product"]]["split_share"])
            for c in CHANNELS:
                if ch[c]:
                    ships.append((dday, c, li, ch[c]))

        for l in lots_t:
            li = gidx[l["id"]]
            for a, b, p in l["segments"]:
                add(a, b, "packed", li, None, "cold", p)
            if hold and l["hall"] == hold["hall"] and Tf(l["day"] + 1, 0) + dw0 > hold["t"]:
                cold_now = sum(amt([a, b, "packed", li, None, "cold", p, None], hold["t"]) for a, b, p in l["segments"])
                assert cold_now == l["packs"], "hold expects the hall's lot to be fully packed at the alarm"
                add(hold["t"], hold["t"], "stock_held", li, "cold", "cold_held", cold_now)
                rt = hold["release"].get(l["id"])
                if rt is not None:
                    add(rt, rt, "released", li, "cold_held", "cold", cold_now)
                    dd = l["day"] + 1
                    while Tf(dd, 0) + dw0 <= rt:
                        dd += 1
                    plan_ship(li, l, cold_now, dd)
                    held[l["id"]] = "released"
                else:
                    held[l["id"]] = "held"
            else:
                if hold:
                    assert l["hall"] != hold["hall"] or Tf(l["day"] + 1, 0) + dw1 <= hold["t"], "lot half-loaded at the alarm"
                plan_ship(li, l, l["packs"], l["day"] + 1)

        if base is None:
            tr_rng = R("trucks")
            trucks = []
            by_day = {}
            for s_ in ships:
                by_day.setdefault(s_[0], []).append(s_)
            bay_use = []
            for dday in sorted(by_day):
                doy = cdate(dday).timetuple().tm_yday
                cnt_ = 0
                for c in CHANNELS:
                    pallets = []
                    for (_, ch, li, packs) in sorted((x for x in by_day[dday] if x[1] == c), key=lambda x: x[2]):
                        cases = packs // ppc
                        while cases > 0:
                            take = min(cases, cpp)
                            pallets.append((li, take * ppc))
                            cases -= take
                    for i in range(0, len(pallets), mv["truck_pallets"]):
                        chunk = pallets[i:i + mv["truck_pallets"]]
                        cnt_ += 1
                        comp = {}
                        for li, p in chunk:
                            comp[li] = comp.get(li, 0) + p
                        for _ in range(500):
                            dep = Tf(dday, 0) + tr_rng.randint(dw0, dw1)
                            ls = dep - ltime
                            free = [b for b in range(1, 6) if not any(u[0] == b and u[1] < dep and ls < u[2] for u in bay_use)]
                            if free:
                                bay = tr_rng.choice(free)
                                break
                        else:
                            raise CheckFailed("6: no free dock bay")
                        bay_use.append((bay, ls, dep))
                        drive = mv[c]["road_days"] * 1440 if c == "export" else round(mv[c]["drive_hours"] * 60)
                        trucks.append(dict(id="TR-%03d-%d" % (doy, cnt_), channel=c, bay=bay, day=dday, loadStart=ls,
                                           depart=dep, arrive=dep + drive, pallets=len(chunk),
                                           packs=sum(comp.values()), lots=[[li, p] for li, p in comp.items()],
                                           dest=DEST[c], location=locs[LOC_KEY[c]]))
        else:
            trucks = derive_trucks(base, ships, tl["id"])
        last_arrive = {}
        for tk in trucks:
            for li, p in tk["lots"]:
                add(tk["loadStart"], tk["depart"], "loaded", li, "cold", ROAD[tk["channel"]], p, tk["id"])
                add(tk["arrive"], tk["arrive"], "delivered", li, ROAD[tk["channel"]], tk["dest"], p, tk["id"])
                k_ = (li, tk["channel"])
                last_arrive[k_] = max(last_arrive.get(k_, tk["arrive"]), tk["arrive"])
        for s_ in ships:
            mvs.extend(ship_moves(s_, Fraction(1), last_arrive))
        all_m = sorted(mvs, key=key)
        mvt = [m for m in all_m if m[0] <= t_end]
        bl = {}
        for m in mvt:
            bl.setdefault(m[3], []).append(m)
        return dict(id=tl["id"], lots=lots_t, lot_by_idx={gidx[l["id"]]: l for l in lots_t}, ships=ships,
                    trucks=trucks, all_moves=all_m, moves=mvt, by_lot=bl, held=held, hold=hold)

    trA0 = run_timeline(tlA0, None)
    trA = run_timeline(tlA, trA0)  # alarm A since version 10, derived from the version 9 trucks (same draws for every truck that does not change)

    # ---- pallet numbers: a pallet is numbered when loaded; P + 6 digits; plain integers here
    v0_ = first - 1
    nt_ = A["notice"]
    nxt_pal = nt_["pallet_number_start"]
    for t_ in sorted((t for t in trA["trucks"] if t["day"] >= v0_), key=lambda t: (t["loadStart"], t["id"])):
        t_["pal0"] = nxt_pal
        nxt_pal += t_["pallets"]
    a_pal_end = nxt_pal

    def number_derived(trl):
        # a truck that is the same as in alarm A keeps its numbers; changed or new trucks continue after A's last number
        base = {t["id"]: t for t in trA["trucks"]}
        nx = a_pal_end
        for t in sorted((t for t in trl["trucks"] if t["day"] >= v0_), key=lambda t: (t["loadStart"], t["id"])):
            b = base.get(t["id"])
            if b is not None and all(b[k] == t[k] for k in b if k != "pal0") and set(b) - {"pal0"} == set(t) - {"pal0"}:
                t["pal0"] = b["pal0"]
                continue
            t["pal0"] = nx
            nx += t["pallets"]
    trC = run_timeline(tlC, trA0)
    trN = run_timeline(tlN, trA0)
    for trl_ in (trC, trN):
        number_derived(trl_)
    moves, all_moves, by_lot, trucks, ships, held = (trA["moves"], trA["all_moves"], trA["by_lot"], trA["trucks"],
                                                    trA["ships"], trA["held"])

    groups = {l["id"]: {"g": groups_all[l["id"]][0], "why": groups_all[l["id"]][1]} for l in lots if l["window"]}

    # ---- tankers: 16 runs a day by 9 tankers (7 do two runs); at most 2 unload at the same time (2 tanker bays)
    vis0 = first - 1
    wk0, wk1 = [round(h * 60) for h in up["tanker_arrival_window"]]
    f0, f1 = [round(h * 60) for h in up["first_run_window"]]
    sl0, sl1 = up["second_run_slack_minutes"]
    tk_rng = R("tankers")
    route_of = {t: r for r in up["routes"] for t in r["tankers"]}
    tids = list(up["tanker_ids"])
    n_two = up["two_run_tankers"]
    assert up["tankers_per_day"] == len(tids) + n_two and sorted(route_of) == sorted(tids)
    unl, nbays = up["tanker_unload_minutes"], up["tanker_bays"]
    tankers = []

    def draw_run(tid):
        # version 8: the farms and litres of a run are drawn first, because they decide how long the round takes
        rt_ = route_of[tid]
        lit_ = tk_rng.randint(up["tanker_litres_min"] // 100, up["tanker_litres_max"] // 100) * 100
        farms_ = sorted(tk_rng.sample(rt_["farms"], tk_rng.randint(2, len(rt_["farms"]))))
        return lit_, farms_, math.ceil(real_roads.round_minutes(farms_, lit_))

    for day in range(vis0, d_end + 1):
        for _attempt in range(200000):
            two = set(tk_rng.sample(tids, n_two))
            runs = []
            for tid in tids:
                lit1, farms1, trip1 = draw_run(tid)
                a1 = tk_rng.randint(f0, f1)
                runs.append((a1, tid, trip1, lit1, farms1))
                if tid in two:
                    lit2, farms2, trip2 = draw_run(tid)
                    runs.append((a1 + unl + up["tanker_turnaround_minutes"] + tk_rng.randint(sl0, sl1) + trip2, tid, trip2, lit2, farms2))
            runs.sort(key=lambda x: (x[0], x[1]))
            free_at, bay_of, ok = [-10 ** 9] * nbays, [], runs[0][0] >= wk0 and runs[-1][0] <= wk1
            for a, tid, trip, lit, farms in runs:
                b = next((q for q in range(nbays) if free_at[q] <= a), None)
                if b is None:
                    ok = False
                    break
                free_at[b] = a + unl
                bay_of.append(b + 1)
            if ok:
                break
        else:
            raise CheckFailed("7: no tanker schedule with at most 2 tankers unloading at once")
        seen = {}
        for (a, tid, trip, lit, farms), bay in zip(runs, bay_of):
            rt = route_of[tid]
            seen[tid] = seen.get(tid, 0) + 1
            at = Tf(day, 0) + a
            tankers.append(dict(id=tid, route=rt["id"], farms=farms, day=day, run=seen[tid], depart=at - trip, arrive=at,
                                unloadEnd=at + unl, litres=lit, bay=bay))

    # ---- make lots
    ml_rng = R("makelots")
    vats = up["vats"]
    per_vat = mpd // vats
    assert per_vat * vats == mpd
    vh = round(up["make_lot_vat_hours"] * 60)
    wash = up["make_lot_wash_minutes"]
    ms0, ms1 = [round(h * 60) for h in up["make_lot_start_window"]]
    # version 13: the cheese made on day d is sliced on day d + ripening_days, after the simulated period; its weight follows the
    # full-shift packs of those later lots (the same lot generator, no alarm)
    pk_g = {k: v["pack_grams"] for k, v in prod.items() if isinstance(v, dict)}
    fut = {(l["day"], l["shift"], l["line"]): l for l in gen_lots(None, None, range(vis0 + ripe, d_end + ripe + 1))}
    make_lots = []
    for day in range(vis0, d_end + 1):
        batch = []
        for v in range(1, vats + 1):
            prev = None
            for k in range(per_vat):
                lo = ms0 if prev is None else prev + vh + wash
                hi = min(ms1 - (per_vat - 1 - k) * (vh + wash), lo + 120)
                assert lo <= hi, "the vats cannot fit their batches in the start window"
                s0 = ml_rng.randint(lo, hi)
                prev = s0
                batch.append((s0, v))
        batch.sort()
        kg_of = {}
        for (sh_, ln_), (j0_, k_) in slot_j.items():
            fl = fut[(day + ripe, sh_, ln_)]
            assert fl["makeLots"] == [make_id(cdate(day), j0_ + q_) for q_ in range(k_)]
            for mid, kg in zip(fl["makeLots"], make_kgs(fl["packs"], pk_g["sliced"], fl["makeLots"])):
                kg_of[mid] = kg
        for j, (s0, v) in enumerate(batch):
            mid = make_id(cdate(day), j)
            make_lots.append(dict(id=mid, vat=v, day=day, start=Tf(day, 0) + s0, end=Tf(day, 0) + s0 + vh, kg=kg_of[mid]))

    # ---- milk to cheese (deterministic, no random draw): the two tankers unloaded just before a make-lot started
    for m in make_lots:
        done = sorted((t for t in tankers if t["unloadEnd"] <= m["start"]), key=lambda t: (t["unloadEnd"], t["id"]))
        m["tankers"] = [{"id": t["id"], "day": t["day"], "run": t["run"]} for t in done[-2:]]

    # ---- days, upstream
    pk_g = {k: v["pack_grams"] for k, v in prod.items() if isinstance(v, dict)}
    days = []
    for day in range(first, d_end + 1):
        dl = [l for l in lots if l["day"] == day]
        days.append(dict(day=day, date=cdate(day).isoformat(), weekday=WD[cdate(day).weekday()],
                         milkL=sum(t["litres"] for t in tankers if t["day"] == day),
                         makeKg=sum(m["kg"] for m in make_lots if m["day"] == day),
                         tankers=sum(1 for t in tankers if t["day"] == day),
                         trucksOut=sum(1 for t in trucks if t["depart"] // 1440 + first == day),
                         packedPacks=sum(l["packs"] for l in dl), linesRunning=len({l["line"] for l in dl})))
    avg = lambda xs: round(sum(xs) / len(xs))
    # version 13: the ripening stock is ripening_days x the average cheese MADE a day (it was the average weight of packs a day)
    upstream = dict(avgMilkPerDayL=avg([d["milkL"] for d in days]), avgMakeKgPerDay=avg([d["makeKg"] for d in days]),
                    ripeningTonnes=round(ripe * (sum(d["makeKg"] for d in days) / len(days)) / 1000, 1),
                    tankersPerDay=up["tankers_per_day"], makeLotsPerDay=mpd)

    # ---- counts
    cnt = {g: {"lots": 0, "packs": 0} for g in ("affected", "uncertain", "clear")}
    for l in lots:
        if l["window"]:
            g = groups[l["id"]]["g"]
            cnt[g]["lots"] += 1
            cnt[g]["packs"] += l["packs"]
    recalled_idx = {idx[i] for i, v in groups.items() if v["g"] != "clear"}
    clear_idx = {idx[i] for i, v in groups.items() if v["g"] == "clear"}

    # ---- checkpoints
    def cat(m):
        if m[2] == "packed":
            return "packed"
        if m[2] == "loaded":
            return "loaded"
        if m[2] == "delivered":
            return {"dc": "delivered_dc", "wh": "delivered_wh", "cg": "delivered_cg"}.get(m[5])
        return {"homes": "sold_homes", "outlets_used": "used_outlets", "cg_used": "used_cg",
                "export_sold": "sold_export"}.get(m[5])

    FL = ["packed", "loaded", "delivered_dc", "delivered_wh", "delivered_cg", "sold_homes", "used_outlets",
          "used_cg", "sold_export"]

    def flows(t):
        f = dict.fromkeys(FL, 0)
        for m in moves:
            if m[0] > t:
                continue
            k = cat(m)
            if k:
                f[k] += amt(m, t)
        return f

    lots_dl = {}
    for l in lots:
        lots_dl.setdefault((l["day"], l["line"]), []).append(l)  # in shift order

    def line_states(t):
        day = t // 1440 + first
        out = []
        for L in lines:
            cand = [x for x in lots_dl.get((day, L["line"]), []) if x["start"] <= t]
            l = cand[-1] if cand else None
            sofar = sum(amt([a, b, "packed", 0, None, "cold", p, None], t) for a, b, p in l["segments"]) if l else 0
            if L["hall"] == stop_hall and t >= alarm:
                st, lid = "halted", (l["id"] if l else None)
            elif l is None:
                st, lid = "idle", None
            elif t >= l["end"]:
                st, lid = "idle", l["id"]
            elif any(a <= t < b for a, b in l["stops"]):
                st, lid = "stopped", l["id"]
            else:
                st, lid = "running", l["id"]
            out.append(dict(line=L["line"], state=st, lot=lid, packsSoFar=sofar))
        return out

    def milk_today(t):
        day = t // 1440 + first
        s = 0
        for k in tankers:
            if k["day"] == day:
                if t >= k["unloadEnd"]:
                    s += k["litres"]
                elif t > k["arrive"]:
                    s += k["litres"] * (t - k["arrive"]) // (k["unloadEnd"] - k["arrive"])
        return s

    rec_moves = [m for m in moves if m[3] in recalled_idx]
    cps = []
    for t in (Tf(-1, 9, 30), Tf(0, 10), Tf(2, 5), alarm, alarm72):
        f1, f0 = flows(t), flows(t - 1440)
        pl = state(moves, t)
        cps.append(dict(
            t=t, places=pl, recalledPlaces=state(rec_moves, t), made=f1["packed"],
            flow24={k: f1[k] - f0[k] for k in FL}, milkTodayL=milk_today(t),
            tankersOnRoad=[k["id"] for k in tankers if k["depart"] <= t < k["arrive"]],
            tankersUnloading=[k["id"] for k in tankers if k["arrive"] <= t < k["unloadEnd"]],
            lines=line_states(t),
            trucksLoading=[k["id"] for k in trucks if k["loadStart"] <= t < k["depart"]],
            trucksOnRoad=[k["id"] for k in trucks if k["depart"] <= t < k["arrive"]],
            coldPallets=-(-(pl["cold"] + pl["cold_held"]) // pallet_packs),
            heldPallets=-(-pl["cold_held"] // pallet_packs)))

    st_al = {li: state(by_lot[li], alarm) for li in recalled_idx}
    cold_rec_packs = sum(s["cold"] + s["cold_held"] for s in st_al.values())
    cold_rec_lots = sum(1 for s in st_al.values() if s["cold"] + s["cold_held"] > 0)
    win_packs = sum(l["packs"] for l in lots if l["window"])
    totals = dict(sc["expect"])
    totals.update(window_packs=win_packs, affected_packs=cnt["affected"]["packs"],
                  uncertain_packs=cnt["uncertain"]["packs"],
                  recalled_packs=cnt["affected"]["packs"] + cnt["uncertain"]["packs"],
                  clear_packs=cnt["clear"]["packs"], recalled_packs_in_cold_store_at_alarm=cold_rec_packs,
                  recalled_lots_in_cold_store_at_alarm_computed=cold_rec_lots)

    # ---- meta, places, scenarios
    vis_lo = Tf(vis0, 0)
    meta = dict(version=A["version"], seed=seed, unit="minute", tStart=0, tEnd=t_end, firstDay=first,
                lastDay=d_end, day0_date=cal["day0_date"], locations=locs,
                note="All data is synthetic and illustrative. Location numbers are fictitious.")
    places = [dict(id=i, name=nm, zone=z, mapId=mp) for (i, nm, z, mp) in PLACES]
    n_rec = cnt["affected"]["lots"] + cnt["uncertain"]["lots"]
    lot_keys = ("id", "line", "hall", "day", "shift", "product", "window", "slicer", "offcutSources", "rate", "start", "end",
                "packs", "segments", "stops", "makeLots")
    rec_keys = ("start", "end", "packs", "segments", "stops")
    systems = A["systems"]["items"]
    S_MES, S_LAB, S_MNT, S_OFF, S_WMS, S_ERP, S_MILK = [s_["system"] for s_ in systems]
    tfmt = lambda t: f"{dayfmt(t // 1440 + first)} {mm2hm(t % 1440)}"
    CH_NAME = {"retailer": "retailer", "wholesaler": "wholesaler", "manufacturer": "food manufacturer",
               "export": "export importer"}

    # ---- back to the farm: make-lots of the pack lots, drawn from the SEPARATE random stream
    mh = up["make_history"]
    refs = {}
    for l in lots:
        if l["window"]:
            for mid in l["makeLots"]:
                assert mid not in refs
                refs[mid] = l
    rng_h = R2("makeHistory")
    # version 13: the kg of a make-lot follows the full-shift packs of its lot (no alarm: the cheese was made weeks before)
    full_N = {l["id"]: l for l in lots_N}
    hist_kg = {}
    for l in {x["id"]: x for x in refs.values()}.values():
        fl = full_N[l["id"]]
        assert fl["makeLots"] == l["makeLots"]
        hist_kg.update(zip(l["makeLots"], make_kgs(fl["packs"], pk_g["sliced"], l["makeLots"])))
    hist = []
    for mid in sorted(refs):
        l = refs[mid]
        vat = rng_h.randint(1, up["vats"])
        kg = hist_kg[mid]
        k = rng_h.randint(mh["tankers_min"], mh["tankers_max"])
        force = mh["pinned"]["tanker"] if mid == mh["pinned"]["make_lot"] else None
        while True:
            pick = rng_h.sample(up["tanker_ids"], k)
            if len({route_of[t]["id"] for t in pick}) >= 2 and (force is None or force in pick):
                break
        tks = [dict(id=t, route=route_of[t]["id"], farms=list(route_of[t]["farms"]),
                    litres=rng_h.randint(up["tanker_litres_min"] // 100, up["tanker_litres_max"] // 100) * 100)
               for t in sorted(pick)]
        hist.append(dict(id=mid, madeDate=cdate(l["day"] - ripe).isoformat(), vat=vat, kg=kg, tankers=tks))
    hist_by = {h["id"]: h for h in hist}

    # ---- evidence
    def ship_info(trl):
        out = {}
        for (dd, c, li, p) in trl["ships"]:
            out.setdefault(id_of[li], [dd, []])[1].append(c)
        for v in out.values():
            v[1].sort(key=CHANNELS.index)
        return out

    def evidence(l, ctx):
        ev = []

        def e(s_, text):
            if len(text) >= 90:
                raise CheckFailed(f"14: evidence text too long ({len(text)}): {text}")
            ev.append({"system": s_, "text": text})

        D = dayfmt(l["day"]) + ", shift " + l["shift"]
        Dd_ = dayfmt(l["day"])
        if ctx["mode"] == "records":
            # first scope of alarm C (version 11): the records that tie a lot to the named lot, or do not
            if l["product"] == "sliced":
                e(S_MES, f"Line {l['line']} ran in hall {l['hall']} on slicer {l['slicer']} on {D}")
            else:
                e(S_MES, f"Line {l['line']} (grater) ran in hall {l['hall']} on {D}")
            if l["id"] == ctx["named"]:
                e(S_LAB, ctx["named_text"])
            elif ctx["g"][l["id"]] == "suspect":
                if l["product"] == "sliced" and ctx["slicer_tied"].get(l["id"]):
                    e(S_LAB, f"Slicer {l['slicer']}: last cleaning checked clean on {dayfmt(ctx['clean_day'])}; source not confirmed")
                elif l["product"] != "sliced" and ctx["slicer_tied"].get(l["id"]):
                    e(S_OFF, "Record present: offcuts of " + ", ".join(f"{s_} ({ctx['g2'][s_]})" for s_ in l["offcutSources"]))
                else:
                    e(S_MES, "Cut from the same make-lot as the positive lot: " + ", ".join(sorted(set(l["makeLots"]) & ctx["named_mk"])))
            elif l["hall"] == ctx["hall"]:
                e(S_LAB, "No shared slicer, make-lot or offcuts with the positive lot")
            else:
                e(S_LAB, ctx["other_text"])
        elif ctx["mode"] == "hall":
            if l["product"] == "sliced":
                e(S_MES, f"Line {l['line']} ran in hall {l['hall']} on slicer {l['slicer']} on {D}")
            else:
                e(S_MES, f"Line {l['line']} (grater) ran in hall {l['hall']} on {D}")
            if l["id"] == ctx["named"]:
                e(S_LAB, ctx["named_text"])
            elif l["hall"] == ctx["hall"]:
                e(S_LAB, f"Machine not known yet; new swabs of hall {ctx['hall']} machines taken at the alarm")
            else:
                e(S_LAB, ctx["other_text"])
        else:
            S = ctx["slicer"]
            if l["product"] == "sliced":
                e(S_MES, f"Line {l['line']} ran on slicer {l['slicer']} on {D}")
                if l["slicer"] == S:
                    if l["start"] > cleanT(ctx["clean_day"]):
                        e(S_LAB, f"Slicer {S}: last cleaning checked clean on {dayfmt(ctx['clean_day'])}; {ctx['pos_text']}")
                    else:
                        e(S_LAB, f"Slicer {S}: checked clean on {dayfmt(ctx['clean_day'])}, after this lot ran")
                else:
                    e(S_LAB, f"Slicer {S} swabbed positive; this lot did not run on it")
            else:
                e(S_MES, f"Line {l['line']} grated on {D}")
                feeding = ctx["offcut_lines"]
                names = " and ".join(str(x) for x in feeding)
                if l["offcutSources"] is None:
                    al = [str(x) for x in sorted(ctx["aff_lines"] & set(feeding))]
                    e(S_MES, f"Lines {names} feed the grater; " + (f"affected lots on line {', '.join(al)}" if al else "none has affected lots"))
                    e(S_OFF, f"Record missing for {Dd_}")
                else:
                    e(S_OFF, "Record present: offcuts of " + ", ".join(f"{s_} ({ctx['g'][s_]})" for s_ in l["offcutSources"]))
        hs = ctx["held_state"].get(l["id"])
        if hs == "held":
            e(S_WMS, f"Held in our cold store since the alarm ({tfmt(ctx['hold_t'])})")
        elif hs == "released":
            e(S_WMS, f"Held at the alarm ({tfmt(ctx['hold_t'])}); released {tfmt(ctx['release_t'][l['id']])}{ctx.get('release_why', '')}")
        sh = ctx["ships"].get(l["id"])
        if sh and hs != "held":
            e(S_ERP, f"Despatched {dayfmt(sh[0])} to " + ", ".join(CH_NAME[c] for c in sh[1]))
        return ev

    def scope_block(lots_t, gmap, ctx):
        grp = {}
        cn = {g: {"lots": 0, "packs": 0} for g in ("affected", "uncertain", "suspect", "clear")}
        for l in lots_t:
            if l["window"]:
                g, why = gmap[l["id"]]
                grp[l["id"]] = {"g": g, "why": why, "evidence": evidence(l, ctx)}
                cn[g]["lots"] += 1
                cn[g]["packs"] += l["packs"]
        return dict(groups=grp, counts=cn, held=dict(ctx["held_state"]))

    def ctx_slicer(trl, g_all, slicer, pos_text, tl):
        cl = [c_["day"] for c_ in cleanings if c_["slicer"] == slicer and cleanT(c_["day"]) < alarm]
        return dict(mode="slicer", slicer=slicer, clean_day=max(cl), pos_text=pos_text,
                    g={k: v[0] for k, v in g_all.items()}, offcut_lines=offcut_lines,
                    aff_lines={l["line"] for l in trl["lots"] if l["product"] == "sliced" and g_all[l["id"]][0] == "affected"},
                    held_state=dict(trl["held"]), release_t=tl["hold"]["release"], hold_t=alarm, ships=ship_info(trl),
                    release_why=", new swabs negative" if tl["id"] == "A" else "")

    pos_day = dayfmt(al["day"])
    sbA = scope_block(lots, groups_all, ctx_slicer(trA, groups_all, trig_slicer, f"positive on {pos_day}", tlA))
    sbA["held"] = {k: "held" for k in sbA["held"]}  # as of the signature: the lots it clears stay on hold until the new swabs are back
    ctxC1 = dict(mode="records", hall=C_hall, named=C_named, g={k: v[0] for k, v in groups_C1_all.items()},
                 g2={k: v[0] for k, v in groups_C2_all.items()}, slicer_tied={k: v[0] == "affected" for k, v in groups_C2_all.items()},
                 named_mk=set(next(l for l in lots_C if l["id"] == C_named)["makeLots"]),
                 clean_day=max(c_["day"] for c_ in cleanings if c_["slicer"] == C_slicer and cleanT(c_["day"]) < alarm),
                 held_state={k: "held" for k in trC["held"]}, release_t={}, hold_t=alarm, ships=ship_info(trC),
                 named_text="The contract lab finds listeria in a finished pack with this lot code",
                 other_text="Other hall: no shared slicer, make-lot or offcuts with the positive lot")
    sbC1 = scope_block(lots_C, groups_C1_all, ctxC1)
    sbC2 = scope_block(lots_C, groups_C2_all, ctx_slicer(
        trC, groups_C2_all, C_slicer, f"swab taken {pos_day}, positive {dayfmt(C_swab_T // 1440 + first)}", tlC))
    sbC = sbC2

    # ---- recall clock
    pp = pallet_packs
    REACH = [("at_dairy", ["cold", "cold_held"]), ("on_trucks", ["road_r", "road_w", "road_m", "road_x"]),
             ("customer_store", ["dc", "wh", "cg", "importer"]), ("shops", ["shops", "outlets"]),
             ("sold", ["homes", "outlets_used", "cg_used", "export_sold"])]
    SOLD = REACH[4][1]
    pk = lambda v: {"packs": v, "pallets": -(-v // pp)}

    def reach(ms, total, t):
        s_ = state(ms, t)
        made = sum(amt(m, t) for m in ms if m[2] == "packed")
        o = {k_: sum(s_[p] for p in ps) for k_, ps in REACH}
        o["not_made"] = total - made
        return o

    def block(trl, ids, times):
        S = {gidx[i] for i in ids}
        ms = [m for m in trl["moves"] if m[3] in S]
        total = sum(trl["lot_by_idx"][i]["packs"] for i in S)
        b = {"lots": len(S), "packs": total}
        for nm, t in times:
            b[nm] = {k_: pk(v) for k_, v in reach(ms, total, t).items()}
        return b

    def sold_at(trl, ids, mult, t):
        S = {gidx[i] for i in ids}
        tot = 0
        for ship in trl["ships"]:
            if ship[2] in S:
                tot += sum(amt(m, t) for m in ship_moves(ship, mult) if m[5] in SOLD)
        return tot

    mult_low, mult_high = Fraction(str(rc["slow_multiplier"])), Fraction(str(rc["fast_multiplier"]))

    def clock_for(trl, gmap, signT_f, first_ids=None):
        times = [("t1", alarm + rc["t1_minutes"]), ("tSign", signT_f), ("t72", alarm + rc["t72_minutes"])]
        win_ids = [l["id"] for l in trl["lots"] if l["window"]]
        rec_ids = [i for i in win_ids if gmap[i][0] != "clear"]
        clr_ids = [i for i in win_ids if gmap[i][0] == "clear"]
        ck = {"times": dict(times), "recalled": block(trl, rec_ids, times), "clear": block(trl, clr_ids, times)}
        if first_ids is not None:
            ck["firstScope"] = block(trl, first_ids, times)
        bl_ = {"lots": len(win_ids), "packs": ck["recalled"]["packs"] + ck["clear"]["packs"],
               "clearNotSold": {}, "clearNotMade": {}}
        for nm in ("t1", "t72"):
            c_ = ck["clear"][nm]
            bl_["clearNotSold"][nm] = pk(sum(c_[k_]["packs"] for k_ in ("at_dairy", "on_trucks", "customer_store", "shops")))
            bl_["clearNotMade"][nm] = c_["not_made"]
        ck["blanket"] = bl_
        for nm, mult in (("low", mult_low), ("high", mult_high)):
            ck[nm] = {"multiplier": float(mult)}
            for tn, t in (("t1", times[0][1]), ("t72", times[2][1])):
                ck[nm][tn] = {"sold": pk(sold_at(trl, rec_ids, mult, t))}
        return ck

    ckA = clock_for(trA, groups_all, signT)
    first_ids_C = [i for i, v in groups_C1_all.items() if v[0] != "clear" and any(l["id"] == i and l["window"] for l in lots_C)]
    ckC = clock_for(trC, groups_C2_all, C_sign2, first_ids_C)

    # ---- the other timelines, as differences from SIM.events
    def diff_out(trl):
        keys_ = sorted(set(trA["by_lot"]) | set(trl["by_lot"]))
        drop = [li for li in keys_ if trA["by_lot"].get(li) != trl["by_lot"].get(li)]
        ev = sorted((m for li in drop for m in trl["by_lot"].get(li, [])), key=key)
        lrec = {}
        for gi in sorted(set(trA["lot_by_idx"]) | set(trl["lot_by_idx"])):
            a_, t_ = trA["lot_by_idx"].get(gi), trl["lot_by_idx"].get(gi)
            if t_ is None:
                lrec[str(gi)] = None
            elif a_ is None:
                lrec[str(gi)] = {k_: t_[k_] for k_ in lot_keys}
            elif any(a_[k_] != t_[k_] for k_ in rec_keys):
                lrec[str(gi)] = {k_: t_[k_] for k_ in rec_keys}
        tr_base = {t["id"]: t for t in trA["trucks"]}
        tr_new = {t["id"]: t for t in trl["trucks"]}
        drop_t = sorted(i for i, t in tr_base.items() if t["day"] >= vis0 and tr_new.get(i) != t)
        add_t = [t for t in trl["trucks"] if t["day"] >= vis0 and tr_base.get(t["id"]) != t]
        return drop, ev, lrec, dict(drop=drop_t, trucks=add_t)

    scenarioEvents, scenarioLots, scenarioTrucks = {"A": None}, {}, {"A": None}
    for sid, trl, hall_ in (("C", trC, C_hall), ("none", trN, None)):
        drop, ev, lrec, trd = diff_out(trl)
        scenarioEvents[sid] = dict(stoppedHall=hall_, dropLots=drop, events=ev)
        scenarioLots[sid] = lrec
        scenarioTrucks[sid] = trd

    # ---- markers and scenario records
    markers = [
        dict(t=alarm, type="swab_result", text=f"Swab result back: positive on slicer {trig_slicer}"),
        dict(t=alarm, type="swabs_taken", text=f"New swabs taken on slicer {A_new_swab_slicer}, the grater and shared points of hall {stop_hall}"),
        dict(t=alarm, type="line_stopped", text=f"Hall {stop_hall} stops packing"),
        dict(t=alarm, type="stock_held", text=f"Hall {stop_hall} stock in our cold store is held"),
        dict(t=signT, type="scope_signed", text=f"Scope signed: {n_rec} lots recalled; held lots it clears wait for the new swabs"),
        dict(t=A_swab_T, type="swab_result_negative", text=f"Swabs of the other hall {stop_hall} machines back: negative"),
        dict(t=A_release_T, type="lots_released", text=f"Held line {A_held_line} lots released"),
    ]
    def share_of(cn):
        rl = cn["affected"]["lots"] + cn["uncertain"]["lots"]
        rp = cn["affected"]["packs"] + cn["uncertain"]["packs"]
        tl_ = sum(v["lots"] for v in cn.values())
        tp_ = sum(v["packs"] for v in cn.values())
        return {"lots": round(rl / tl_, 4), "packs": round(rp / tp_, 4)}

    scA = dict(id=sc["id"], door=sc["door"], title=sc["title"], trigger=sc["trigger"], alarmT=alarm,
               signT=signT, alarm72T=alarm72, afterAlarm=sc["after_alarm"], stoppedHall=stop_hall,
               groups=sbA["groups"], counts=dict(cnt, share=share_of(cnt)), held=held, markers=markers,
               timeline=sc["timeline"], scopes=[dict(signT=signT, **sbA)], clock=ckA)
    def pack_alarm(sid, sc_in, hall, trig, alarm_text, sign1, sign2, swab_T, slicer, sb1, sb2, clk, extra=None):
        # C: an alarm raised by a finished pack; the same code path, with the hall, the lot and the wording as parameters
        nrec = sb2["counts"]["affected"]["lots"] + sb2["counts"]["uncertain"]["lots"]
        mk = [
            dict(t=alarm, type=alarm_text[0], text=alarm_text[1]),
            dict(t=alarm, type="swabs_taken", text=f"New swabs taken on the hall {hall} machines"),
            dict(t=alarm, type="line_stopped", text=f"Hall {hall} stops packing"),
            dict(t=alarm, type="stock_held", text=f"Hall {hall} stock in our cold store is held"),
            dict(t=sign1, type="scope_signed", text=f"First scope signed from the records: {sb1['counts']['affected']['lots']} lot recalled, {sb1['counts']['suspect']['lots']} more lots of slicer {slicer} in scope; hall {hall} stock held until the swabs are back"),
            dict(t=swab_T, type="swab_result", text=f"Swab result back: positive on slicer {slicer}"),
            dict(t=sign2, type="scope_signed", text=f"Second scope signed: {nrec} lots recalled, the rest released"),
        ]
        o = dict(id=sid, door=sc_in["door"], title=sc_in["title"], trigger=trig, alarmT=alarm, signT=sign2, alarm72T=alarm72,
                 afterAlarm=sc_in["after_alarm"], stoppedHall=hall, timeline=sid, groups=sb2["groups"],
                 counts=dict(sb2["counts"], share=share_of(sb2["counts"])), held=sb2["held"], markers=mk,
                 scopes=[dict(signT=sign1, **sb1), dict(signT=sign2, **sb2)], clock=clk)
        if extra:
            o.update(extra)
        return o

    ctr = scC["trigger"]
    scC_o = pack_alarm("C", scC, C_hall,
                       dict(type="product", lot=C_named, sampledDay=ctr["sampled_day"], resultDay=ctr["result_day"], by=ctr["by"]),
                       ("own_lab_alarm", f"The contract lab finds listeria in a finished pack of lot {C_named}"),
                       C_sign1, C_sign2, C_swab_T, C_slicer, sbC1, sbC2, ckC, extra=dict(cause=scC["cause"]))
    markersC = scC_o["markers"]
    # ---- the notice: who is told what, from the dairy's own records only
    CH_ORDER = ["retailer", "wholesaler", "manufacturer", "export"]
    NOTICE_CH = {"retailer": "retailer", "wholesaler": "wholesaler", "manufacturer": "manufacturer", "export": "importer"}
    CH_PLACES = {"retailer": ["road_r", "dc", "shops", "homes"], "wholesaler": ["road_w", "wh", "outlets", "outlets_used"],
                 "manufacturer": ["road_m", "cg", "cg_used"], "export": ["road_x", "importer", "export_sold"]}
    CUST_NAME = {"retailer": "Retailer", "wholesaler": "Wholesaler", "manufacturer": "Food manufacturer", "export": "Importer"}
    shelf = mv["shelf_life_days"]
    n_products = [dict(kind=p_["kind"], name=p_["name"], pack=p_["pack"], barcode=gln(p_["barcode_base"])) for p_ in nt_["products"]]

    def pallet_list(t):  # the pallet rule: one lot per pallet, 1,200 packs, a lot's last pallet part-full
        out = []
        for li, p_ in t["lots"]:
            while p_ > 0:
                q_ = min(p_, pallet_packs)
                out.append((li, q_))
                p_ -= q_
        return out

    mixed_diff = sum(1 for t in trA["trucks"] if t["day"] >= v0_ and -(-sum(p_ for _, p_ in t["lots"]) // pallet_packs) != t["pallets"])
    for trl_ in (trA, trC, trN):
        for t in trl_["trucks"]:
            if t["day"] >= v0_ and len(pallet_list(t)) != t["pallets"]:
                raise CheckFailed(f"19: truck {t['id']}: the pallet rule gives {len(pallet_list(t))} pallets, the record {t['pallets']}")

    def notice_steps(s_o, finding, versions, extra, first_text=None):
        steps = []
        k_ = [0]

        def add(t, to, title, text):
            assert len(text) < 160, text
            steps.append((t, k_[0], dict(t=t, to=to, title=title, text=text)))
            k_[0] += 1

        add(alarm, "Food authority", "First notice at once",
            first_text or f"There is reason to believe product may be unsafe ({finding}). This notice does not wait for the list of lots.")
        add(alarm, "Our own plant", "Stop and hold", f"Hall {s_o['stoppedHall']} stops packing. Its stock in our cold store is held.")
        for t, ttl, txt in extra:
            add(t, "The contract lab", ttl, txt)
        for n_, v in enumerate(versions, 1):
            add(v["signT"], "Food authority", f"Update, version {n_}",
                f"Update with the signed list of lots (version {n_}), the customers that received them and the countries.")
            txt = "Each customer gets its own list: lot codes, pallet numbers, delivery dates and quantities."
            if n_ > 1 and v["released"]:
                txt += " Lots released from the earlier list are named."
            add(v["signT"], "Each named customer", f"Customer lists, version {n_}", txt)
        add(versions[-1]["signT"], "The public", "Notice to shoppers",
            "Product, barcode, lot code and best-before date, only for lots that reached shops.")
        steps.sort(key=lambda x: (x[0], x[1]))
        return [x[2] for x in steps]

    def notice_for(trl, s_o, finding, extra=(), first_text=None):
        lot_by_idx = trl["lot_by_idx"]
        trk = sorted((t for t in trl["trucks"] if t["day"] >= v0_), key=lambda t: (t["loadStart"], t["id"]))
        versions, prev = [], []
        for sc_ in s_o["scopes"]:
            T = sc_["signT"]
            ids = sorted((i for i, v in sc_["groups"].items() if v["g"] in ("affected", "uncertain", "suspect")),
                         key=lambda i: (lot_by_idx[gidx[i]]["start"], i))
            S = {gidx[i] for i in ids}
            idset = set(ids)
            released = [i for i in prev if i not in idset]
            st = state([m for m in trl["moves"] if m[3] in S], T)
            made = sum(lot_by_idx[gi]["packs"] for gi in S)
            left = {NOTICE_CH[c_]: sum(st[p_] for p_ in CH_PLACES[c_]) for c_ in CH_ORDER}
            with_us = st["cold"] + st["cold_held"]
            if made != with_us + sum(left.values()):
                raise CheckFailed(f"19: notice {s_o['id']}: made != withUs + left")
            customers = []
            for c_ in CH_ORDER:
                tk_ = [t for t in trk if t["channel"] == c_ and t["depart"] <= T and any(li in S for li, _ in t["lots"])]
                if not tk_:
                    continue
                packs = sum(p_ for t in tk_ for li, p_ in t["lots"] if li in S)
                onr = [t for t in tk_ if t["arrive"] > T]
                customers.append(dict(
                    id=DEST[c_], channel=c_, name=CUST_NAME[c_], location=tk_[0]["location"],
                    lots=len({li for t in tk_ for li, _ in t["lots"] if li in S}), packs=packs, cases=packs // ppc,
                    pallets=sum(1 for t in tk_ for li, _ in pallet_list(t) if li in S), deliveries=len(tk_),
                    firstArrive=min(t["arrive"] for t in tk_), lastArrive=max(t["arrive"] for t in tk_),
                    onRoad=dict(trucks=len(onr), packs=sum(p_ for t in onr for li, p_ in t["lots"] if li in S)),
                    trucks=[t["id"] for t in tk_]))
            lot_lines = {i: dict(bestBefore=(cdate(lot_by_idx[gidx[i]]["day"]) + timedelta(days=shelf)).isoformat(),
                                 product=lot_by_idx[gidx[i]]["product"], packs=lot_by_idx[gidx[i]]["packs"]) for i in ids}
            versions.append(dict(signT=T, lots=ids, released=released, own=dict(made=made, withUs=with_us, left=left),
                                 customers=customers, lotLines=lot_lines))
            prev = ids
        return dict(product=n_products, bestBeforeDays=shelf, steps=notice_steps(s_o, finding, versions, extra, first_text), versions=versions,
                    today72=f"Today the list of lots takes 72 hours: customers get their lists at {tfmt(alarm72)}.")

    mk_txtC = {m_["type"]: (m_["t"], m_["text"]) for m_ in markersC}
    scA["notice"] = notice_for(trA, scA, f"positive swab on slicer {trig_slicer} in hall {stop_hall}")
    scC_o["notice"] = notice_for(trC, scC_o, f"a finished pack of lot {C_named} tested positive at the contract lab",
                                 [(mk_txtC["swabs_taken"][0], "New swabs", f"Hall {C_hall} machines are swabbed again, as the pack does not name the machine."),
                                  (mk_txtC["swab_result"][0], "Swab result", f"Back after {scC['swab_result_hours']} hours: slicer {C_slicer} is positive.")],
                                 first_text=f"Product may be unsafe: a finished pack of lot {C_named} tested positive at the contract lab. This notice does not wait for the list of lots.")
    scen_out = [scA, scC_o]

    # ---- what the page needs to size things (over all timelines)
    def max_cold(trl):
        tot = {}
        for li, ms in trl["by_lot"].items():
            cm = [m for m in ms if m[2] in ("packed", "loaded")]  # holds and releases only move packs inside our cold store
            if not cm:
                continue
            lo, last_t1 = min(m[0] for m in cm), max(m[1] for m in cm)
            D_, ramp = {}, {}
            for m in cm:
                sg_ = 1 if m[2] == "packed" else -1
                t0, t1, p_ = m[0], m[1], m[6]
                if t1 == t0:
                    D_[t0] = D_.get(t0, 0) + sg_ * p_
                else:
                    for t in range(t0 + 1, min(t1, t_end + 1)):
                        ramp[t] = ramp.get(t, 0) + sg_ * (p_ * (t - t0) // (t1 - t0))
                    D_[t1] = D_.get(t1, 0) + sg_ * p_
            cur = 0
            for t in range(lo, t_end + 1):
                cur += D_.get(t, 0)
                v = cur + ramp.get(t, 0)
                if v > 0:
                    tot[t] = tot.get(t, 0) + -(-v // pallet_packs)
                if t >= last_t1 and cur == 0:
                    break
        return max(tot.values())

    def max_overlap(iv):
        cur = best = 0
        for t, d_ in sorted([(a, 1) for a, b in iv] + [(b, -1) for a, b in iv]):
            cur += d_
            best = max(best, cur)
        return best

    mx_cold = {k_: max_cold(trl) for k_, trl in (("A", trA), ("C", trC), ("none", trN))}
    mx_trk = max(max_overlap([(t["loadStart"], t["depart"]) for t in trl["trucks"]]) for trl in (trA, trC, trN))
    mx_tk = max_overlap([(t["arrive"], t["unloadEnd"]) for t in tankers])
    vis_trucks = [t for t in trucks if t["day"] >= vis0]
    ctx = dict(A_swab_T=A_swab_T, A_release_T=A_release_T, A_held_line=A_held_line, A_new_swab_slicer=A_new_swab_slicer, A=A, Tf=Tf, first=first, last=last, d_end=d_end, t_end=t_end, alarm=alarm, signT=signT,
               alarm72=alarm72, lots=lots, idx=idx, moves=moves, all_moves=all_moves, by_lot=by_lot,
               groups=groups, groups_all=groups_all, cnt=cnt, trucks=trucks, tankers=tankers, make_lots=make_lots,
               days=days, upstream=upstream, pallet_packs=pallet_packs, ppc=ppc, cpp=cpp, stop_hall=stop_hall,
               cdate=cdate, lot_id=lot_id, sc=sc, cps=cps, trig_slicer=trig_slicer, held=held, shifts=shifts, ashift=ashift,
               mx_cold=mx_cold, mx_trk=mx_trk, mx_tk=mx_tk, cleanT=cleanT, locs=locs, recalled_idx=recalled_idx, clear_idx=clear_idx, ships=ships,
               cold_rec_packs=cold_rec_packs, cold_rec_lots=cold_rec_lots, win_packs=win_packs, vis0=vis0,
               dw=(dw0, dw1), mpd=mpd, trs=dict(A=trA, C=trC, none=trN), gidx=gidx, id_of=id_of,
               scen=scen_out, hist=hist, hist_by=hist_by, scC=scC,
               C_hall=C_hall, signT_C=C_sign2,
               C_named=C_named, C_sign1=C_sign1, C_sign2=C_sign2, C_swab_T=C_swab_T, C_s2=C_s2,
               groups_C1_all=groups_C1_all, groups_C2_all=groups_C2_all, sbC1=sbC1, sbC2=sbC2,
               systems=systems, rc=rc,
               groups_C_all=groups_C_all,
               sbC=sbC, lots_N=lots_N,
               REACH=REACH, sold_at=sold_at, mult_low=mult_low, mult_high=mult_high, route_of=route_of,
               out_name=OUT_NAME[0], mixed_diff=mixed_diff, pallet_list=pallet_list, ripe=ripe, lot_keys=lot_keys, C_slicer=C_slicer,
               trig=sc["trigger"])
    rows = build_rows(ctx)
    ctx["rows"] = rows
    sim = dict(meta=meta, params=strip_notes(A), assumptions=rows, places=places,
               lots=[{k_: l[k_] for k_ in lot_keys} for l in lots], tankers=[t for t in tankers],
               makeLots=make_lots, trucks=vis_trucks, days=days, upstream=upstream, scenarios=scen_out, events=moves,
               expect=dict(checkpoints=cps, totals=totals, maxColdPallets=max(mx_cold.values()), maxColdPalletsBy=mx_cold,
                           maxTrucksLoading=mx_trk, maxTankersUnloading=mx_tk, vats=up["vats"]), systems=systems, scenarioEvents=scenarioEvents,
               scenarioLots=scenarioLots, scenarioTrucks=scenarioTrucks, makeHistory=hist)
    js = "window.SIM = " + json.dumps(sim, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + ";\n"
    ctx["js"], ctx["md"], ctx["data_md"] = js, build_md(ctx), build_data_md(ctx)
    return ctx




def tfm(c, t):
    return f"{dayfmt(t // 1440 + c['first'])} {mm2hm(t % 1440)}"


def rng_text(lo, hi):
    return n(lo) if lo == hi else f"{n(lo)} to {n(hi)}"


def build_rows(c):
    A, Tf = c["A"], c["Tf"]
    plant, prod, mv, up = A["plant"], A["products"], A["movement"], A["upstream"]
    first, last, pp, ppc, cpp = c["first"], c["last"], c["pallet_packs"], c["ppc"], c["cpp"]
    lots, cnt, upc, sc = c["lots"], c["cnt"], c["upstream"], c["sc"]
    day0 = c["cdate"](0)
    win = [l for l in lots if l["window"]]
    ndays = last - first + 1
    nl = len(plant["lines"])
    sliced, grated = prod["sliced"], prod["grated"]
    ss = plant["short_stops"]
    rec_lots = cnt["affected"]["lots"] + cnt["uncertain"]["lots"]
    rec_packs = cnt["affected"]["packs"] + cnt["uncertain"]["packs"]
    full = [l for l in lots if not l["cut"]]
    rg = {p: (min(l["packs"] for l in full if l["product"] == p), max(l["packs"] for l in full if l["product"] == p))
          for p in ("sliced", "grated")}
    pal = lambda lo, hi: (f"about {round(lo / pp)}" if round(lo / pp) == round(hi / pp) else f"about {round(lo / pp)} to {round(hi / pp)}") + " pallets"
    st = state(c["moves"], c["alarm"])
    cold_all = st["cold"] + st["cold_held"]
    tr_vis = [sum(1 for t in c["trucks"] if t["day"] == d) for d in range(first + 1, last + 1)]
    R_ = []

    def row(g, label, value, plain, source):
        R_.append(dict(group=g, label=label, value=value, plain=plain, source=source))

    G1, G2, G3 = "Fixed by the story", "The plant", "Movement rules"
    row(G1, "Time to find the impacted lots", "72 hours today, under 1 hour with the solution",
        "The customer's own figures. The simulator shows what that gap means in packs that keep moving toward shoppers.", "case")
    nsh = len(c["shifts"])
    row(G1, "Days and lots in the story", f"{ndays} days ({dayfmt(first)} to {dayfmt(last)}), {len(win)} lots",
        f"A lot is one production batch from one line for one shift: {nl} lines x {nsh} shifts x {ndays} days. Day 0 is {day0.day} {day0.strftime('%B %Y')}. "
        "Decision of 12 November 2026 (docs/decision-100-lots.md).", "expert")
    row(G1, "The alarm", f"{tfm(c, c['alarm'])}",
        f"The contract lab reports a positive swab (a wipe test of a machine surface, taken by our quality team) on slicer {c['trig_slicer']} to our quality team. An afternoon result, so that all {len(win)} lots exist"
        + (f" (moved {c['ashift']} minutes later because a hall line had packed nothing)." if c["ashift"] else "."), "expert")
    row(G1, "Scope signed", f"{tfm(c, c['signT'])}",
        f"The list of lots to recall is approved. Held lots that the list clears stay on hold until the new swabs are back ({sc['confirm_swab_result_hours']} hours after the alarm).", "expert")
    row(G1, "Recalled lots", f"{rec_lots} = {cnt['affected']['lots']} affected + {cnt['uncertain']['lots']} uncertain",
        "Affected: made on the contaminated slicer, or from the offcuts (trimmings from slicing) of such lots. "
        "Uncertain: grated lots whose record of which trimmings they used is missing.", "expert")
    row(G1, "Recalled lots still in our cold store at the alarm",
        f"{c['cold_rec_lots']} of the {rec_lots}", f"The other {rec_lots - c['cold_rec_lots']} had already left on trucks or were sold.", "expert")
    row(G1, "Halls and lines", "; ".join(f"Hall {h}: lines " + ", ".join(str(x) for x in v) for h, v in plant["halls"].items()),
        f"Lines 1 to {nl - 1} slice cheese. Line {nl} grates the offcuts of lines " +
        " and ".join(str(x) for x in plant["lines"][-1]["offcuts_from_lines"]) + ".", "map")
    shift_txt = " and ".join(f"{mm2hm(x['start'])} to {mm2hm(x['end'])}" for x in c["shifts"])
    row(G1, "Packing run", f"two shifts, {shift_txt}, every day",
        "The plant works every day of the week, including Saturday and Sunday. The short cleaning at 14:10 falls between the shifts and is not a verified cleaning.", "expert")
    row(G1, "Slicer cleaning times", f"full cleaning {plant['slicer_clean_full']}, short cleaning {plant['slicer_clean_short']}",
        "When a slicer gets its full and its short clean.", "map")
    row(G1, "Sliced pack", f"{sliced['pack_grams']} g", sliced["name"] + ".", "map")
    row(G1, "Cases per pallet", f"{cpp} cases",
        "A case is a carton of packs. A pallet is a wooden base carrying stacked cases, moved by forklift.", "map")
    row(G1, "Lot code", c["lot_id"](0, 3, "A"),
        "Letter L, two-digit year, three-digit day of the year, line number, shift letter: 2026, day 305 (1 November), line 3, first shift (B = second shift).", "expert")
    row(G1, "Shelf life", f"{mv['shelf_life_days']} days", "How long a pack keeps. Not used to remove packs in this simulation.", "map")

    row(G2, "Line speeds", ", ".join(f"line {l['line']}: {n(l['packs_per_hour'])} packs/hour" for l in plant["lines"]),
        "Each line packs at its own steady speed while it runs.", "expert")
    row(G2, "Start times", ", ".join(f"line {l['line']}: +{l['start_minute']} min" for l in plant["lines"]),
        "Lines start a few minutes after the start of each shift and all stop at its end. Same delays in both shifts.", "expert")
    row(G2, "Short stops", f"{ss['per_lot_min']} to {ss['per_lot_max']} per run, {ss['minutes_min']} to {ss['minutes_max']} minutes each",
        "A film change, a jam, a check. A stopped line packs nothing. Stops differ from lot to lot and never fall in the first or last 10 minutes.", "expert")
    row(G2, "Packs per case", f"{ppc} packs", "Same for sliced and grated.", "expert")
    row(G2, "Grated bag", f"{grated['pack_grams']} g", grated["name"] + ".", "expert")
    row(G2, "One pallet", f"{n(pp)} packs = {n(int(pp * sliced['pack_grams'] / 1000))} kg sliced",
        f"{cpp} cases of {ppc} packs. A grated pallet is {n(int(pp * grated['pack_grams'] / 1000))} kg.", "expert")
    row(G2, "Size of a full sliced lot", f"{rng_text(*rg['sliced'])} packs, {pal(*rg['sliced'])}",
        "Depends on the line speed and on that day's stops. Lots are whole cases, not whole pallets: the last pallet is part-full.", "expert")
    row(G2, "Size of a full grated lot", f"{rng_text(*rg['grated'])} packs, {pal(*rg['grated'])}",
        "Line 5 is much slower than the slicing lines.", "expert")
    row(G2, "Packs in the story's lots", n(c["win_packs"]), f"All packs made in the {len(win)} lots.", "expert")
    row(G2, "Packs in the recalled lots", n(rec_packs),
        f"Affected {n(cnt['affected']['packs'])} ({cnt['affected']['lots']} lots) plus uncertain {n(cnt['uncertain']['packs'])} ({cnt['uncertain']['lots']} lots).", "expert")
    row(G2, "Packs in the cleared lots", n(cnt["clear"]["packs"]), f"{cnt['clear']['lots']} lots that the scope clears.", "expert")
    row(G2, "Recalled packs in our cold store at the alarm", n(c["cold_rec_packs"]),
        f"All packs in our cold store at that moment, recalled or not: {n(cold_all)}.", "expert")
    row(G2, "Milk each day", f"{up['tankers_per_day']} tanker runs by {len(up['tanker_ids'])} tankers (a tanker may do two runs), of {n(up['tanker_litres_min'])} to {n(up['tanker_litres_max'])} litres; about {n(round(upc['avgMilkPerDayL'], -3))} litres a day",
        f"A round takes the real road time between the dairy and its farms (about 2 to 4 and a half hours: a tanker drives at 1.2 times the car time, stands 6 minutes at each farm and pumps 900 litres a minute). "
        f"Tankers collect from farms on three routes and unload at the dairy in {up['tanker_unload_minutes']} minutes, at most {up['tanker_bays']} at a time (2 tanker bays). "
        f"{up['litres_milk_per_kg_cheese']} litres of milk make about 1 kg of cheese.", "expert")
    mkg = [m["kg"] for m in c["make_lots"]] + [h["kg"] for h in c["hist"]]
    yl = up["cheese_yield"]
    pct = lambda x: f"{x * 100:g}%"
    row(G2, "Make-lots each day", f"{up['make_lots_per_day']} batches of {n(min(mkg))} to {n(max(mkg))} kg, in {up['vats']} vats; about {n(round(upc['avgMakeKgPerDay'], -2))} kg of cheese a day",
        f"A make-lot is one batch of cheese from one vat, weighed as it goes into ripening after brining. A vat takes {up['make_lot_vat_hours']} hours per batch and a {up['make_lot_wash_minutes']}-minute wash before the next; "
        f"{up['vats']} vats of 3 batches. A sliced lot is cut from 3 make-lots.", "expert")
    row(G2, "Cheese to packs", f"1 kg of sliced packs needs {1 / (1 - yl['ripening_loss']) / yl['packs_share']:.3f} kg of cheese made",
        f"Ripening and handling lose {pct(yl['ripening_loss'])}. Of the ripened cheese, {pct(yl['packs_share'])} ends in packs, {pct(yl['offcut_share'])} is offcuts and {pct(yl['cut_loss_share'])} is cut loss and giveaway. "
        f"The grater keeps {pct(yl['grating_keeps'])} of the offcuts of lines 3 and 4. The weight of a make-lot follows from the packs of a full shift of its lot.", yl["source"])
    row(G2, "Cheese in ripening", f"{upc['ripeningTonnes']:.1f} tonnes ({up['ripening_days']} days)",
        f"Cheese made today is sliced {up['ripening_days']} days later; the ripening stock is a steady figure ({up['ripening_days']} days of cheese made), not followed lot by lot.", "expert")

    r, w, m, x = mv["retailer"], mv["wholesaler"], mv["manufacturer"], mv["export"]
    sp, spg = sliced["split_share"], grated["split_share"]
    pc = lambda d: ", ".join(f"{k} {round(v * 100)}%" for k, v in d.items())
    row(G3, "Trucks", f"{mv['truck_pallets']} pallets per truck; {min(tr_vis)} to {max(tr_vis)} trucks a day",
        f"Pallets are loaded on trucks per customer type, across lots; loading takes {mv['truck_load_minutes']} minutes at one of 5 loading bays.", "expert")
    row(G3, "Departure", f"{mm2hm(c['dw'][0])} to {mm2hm(c['dw'][1])} the day after packing",
        "Each truck leaves at its own minute inside this slot.", "expert")
    row(G3, "Split of a sliced lot", pc(sp), f"In whole cases. A grated lot: {pc(spg)}.", "expert")
    row(G3, "Retailer", f"{round(r['drive_hours'] * 60)} minutes by road to {r['town']} ({r['road_km']} km); shelved {r['stay_days']} day after arrival; sells over {r['sell_days']} days",
        f"Sold to shoppers between {hhmm(r['open_hour'])} and {hhmm(r['close_hour'])}.", "expert")
    row(G3, "Wholesaler", f"{round(w['drive_hours'] * 60)} minutes by road to {w['town']} ({w['road_km']} km); to outlets {w['stay_days']} days after arrival; used over {w['use_days']} days",
        "Outlets are small shops, restaurants and canteens.", "expert")
    row(G3, "Food manufacturer", f"{round(m['drive_hours'] * 60)} minutes by road to {m['town']} ({m['road_km']} km); used from {m['stay_days']} day after arrival, over {m['use_days']} days",
        "The cheese goes into other foods.", "expert")
    row(G3, "Export", f"{x['road_days']} days on the road; importer keeps it {x['importer_stay_days']} days; sold over {x['sell_days']} days",
        "Export deliveries arrive three days after leaving our dock.", "expert")
    row(G3, "Sales rule", "weekday weights: " + ", ".join(f"{k} {v:g}" for k, v in mv["weekday_sales_weight"].items()),
        "A delivery sells (or is used) over its number of days. A busier weekday takes a bigger share. Whole packs, so the delivery is exactly sold out at the end.", "expert")
    row(G3, "After the alarm", f"Hall {c['stop_hall']} stops, its stock is held, then released or kept",
        f"Hall {c['stop_hall']} stops packing for the rest of that run and makes nothing on later days; hall A carries on. "
        f"Its stock in our cold store is held at once. New swabs of the other machines and the shared points of the hall are taken at the alarm. "
        f"When they come back negative, {sc['confirm_swab_result_hours']} hours later, the held lots that the scope clears are released and ship next morning; "
        f"affected and uncertain lots stay held. Everything already out keeps moving and selling.", "expert")
    row(G3, "Not modelled", ", ".join(mv["not_modelled"]), "Left out on purpose.", "expert")

    G4 = "Two alarms, recall clock and records"
    A_ = c["A"]
    scC = c["scC"]
    cc1, cc2 = c["sbC1"]["counts"], c["sbC2"]["counts"]
    row(G4, "Two prepared alarms, same clock time", f"A and C both at {tfm(c, c['alarm'])}",
        "A: our routine check, a swab of slicer 3. C: our routine check, a finished pack. Same time so they can be compared.", "expert")
    row(G4, "Swab result time (alarm A, new swabs)", f"{sc['confirm_swab_result_hours']} hours",
        f"New swabs of slicer {c['A_new_swab_slicer']}, the grater and the shared points of hall {c['stop_hall']} are taken at the alarm. They come back negative this many hours later "
        f"({tfm(c, c['A_swab_T'])}); the held line {c['A_held_line']} lots that the scope clears are released 35 minutes later ({tfm(c, c['A_release_T'])}) and ship the next morning. "
        "The scope itself is signed once, at the signature.", sc["confirm_swab_result_hours_source"])
    row(G4, "Swab result time (alarm C)", f"{scC['swab_result_hours']} hours",
        f"New swabs of the machines of the hall are taken at the alarm (C: hall {c['C_hall']}, result slicer {c['C_s2']['slicer']} positive); the result comes this many hours later.", scC["swab_result_hours_source"])
    row(G4, "Alarm C: our routine check, a finished pack",
        f"first scope signed {tfm(c, c['C_sign1'])}, second {tfm(c, c['C_sign2'])}",
        f"A routine test of a finished pack (lot {c['C_named']}, sampled by our quality team at packing on Day {scC['trigger']['sampled_day']}; the contract lab reported to our quality team on Day {scC['trigger']['result_day']}). "
        f"The pack names its lot but not the machine. First scope at once, from the production records: the named lot ({cc1['affected']['lots']} affected) and the {cc1['suspect']['lots']} suspect lots "
        f"that the records tie to it (same slicer since its last verified deep clean, offcuts taken from such lots, or the same make-lot). The other {cc1['clear']['lots']} lots are clear by the records. "
        f"Hall {c['C_hall']} stops and all its stock in our cold store is held until the swabs are back, even lots the records clear. "
        f"Second scope: {cc2['affected']['lots']} affected, {cc2['uncertain']['lots']} uncertain, {cc2['clear']['lots']} clear; the held stock of cleared lots is released.", "expert")
    row(G4, "Product test result time (alarm C)", f"{scC['product_test_result_hours']} hours",
        f"{scC['product_test_plain'][0].upper() + scC['product_test_plain'][1:]}. The sample is taken at packing; the result for the pack of lot {c['C_named']} arrives at the alarm.", scC["product_test_result_hours_source"])
    row(G4, "Milk to cheese", A_["upstream"]["make_lot_milk"]["rule"],
        "Applied to the make-lots of the simulated days: the two tankers unloaded just before it started.", A_["upstream"]["make_lot_milk"]["source"])
    row(G4, "Recall clock", "alarm + 60 minutes, the final signature, alarm + 72 hours",
        "At each moment the recalled lots are counted in packs and whole-or-part pallets (ceil(packs / 1,200)) by reach class: at the dairy, on trucks, at customer stores, in shops, sold, not yet made.", c["rc"]["source"])
    row(G4, "Slow and fast selling", f"every sell/use duration x {c['rc']['slow_multiplier']:g} (slow) and x {c['rc']['fast_multiplier']:g} (fast)",
        "Only used to compute the low and high case of the sold figure; no extra timeline is written.", c["rc"]["source"])
    mhist = A_["upstream"]["make_history"]
    row(G4, "Back to the farm", f"{mhist['tankers_min']} or {mhist['tankers_max']} tankers per make-lot", mhist["rule"], mhist["source"])
    G5 = "The notice"
    nt = A_["notice"]
    row(G5, "Pallet numbers", "P + 6 digits, from P%d, in loading order" % nt["pallet_number_start"],
        nt["pallet_number_plain"] + " " + nt["pallet_rule"], nt["source"])
    row(G5, "Products and barcodes", "; ".join(f"{p_['name']}: {p_['barcode']}" for p_ in c["scen"][0]["notice"]["product"]),
        nt["barcode_note"], nt["source"])
    row(G5, "Best-before date", f"packing date + {mv['shelf_life_days']} days", "Printed on every pack; it goes in the notice to shoppers with the lot code.", nt["source"])
    row(G5, "The order of telling", nt["order_of_telling"],
        "Built only from the dairy's own records (production, warehouse, despatch). Nothing after the customer's door.", nt["source"])
    nA = c["scen"][0]["notice"]["versions"][-1]
    cust_txt = "; ".join(f"{x['name']}: {x['lots']} lots, {x['pallets']} pallets, {n(x['cases'])} cases, {n(x['packs'])} packs, {x['deliveries']} deliveries" for x in nA["customers"])
    row(G5, "Alarm A: the four customers' lists", cust_txt + f"; still with us: {n(nA['own']['withUs'])} packs",
        "Per customer, for the final scope, from the trucks loaded by the signature. The pallet rule here: one lot per pallet, 1,200 packs, a lot's last pallet part-full "
        f"({c['mixed_diff']} trucks would hold fewer pallets if lots shared pallets, so that rule is not used).", nt["source"])
    row(G4, "Systems of record", ", ".join(s_["system"] for s_ in c["systems"]),
        "Where the evidence for each lot's status comes from.", A_["systems"]["source"])
    return R_


def md_cell(s):
    return str(s).replace("|", "/").replace("\n", " ")


def build_md(c):
    A = c["A"]
    L = ["# Plant simulator: assumptions", "",
         f"Every figure here is synthetic and illustrative (version {A['version']}, 15 November 2026). "
         "This file is generated by `deck/sim/gen_sim.py` from `deck/sim/assumptions.json`; do not edit by hand. "
         "Source: case = a stated fact of the scenario; map = already on the chain map; expert = an assumption made as a dairy expert.", ""]
    for g in ("Fixed by the story", "The plant", "Movement rules", "Two alarms, recall clock and records", "The notice"):
        L += [f"## {g}", "", "| Figure | Value | In plain words | Source |", "|---|---|---|---|"]
        for r in c["rows"]:
            if r["group"] == g:
                L.append(f"| {md_cell(r['label'])} | {md_cell(r['value'])} | {md_cell(r['plain'])} | {r['source']} |")
        L.append("")
    k = A["knowledge"]
    L += ["## What the dairy knows", "",
          f"- **The dairy:** {k['dairy']}", f"- **The customer:** {k['customer']}", f"- **Nobody:** {k['nobody']}", "",
          "## The scope rule", "", A["scope_rule"]["text"], "", f"Source: {A['scope_rule']['source']}.", ""]
    return "\n".join(L)


def build_data_md(c):
    T = """# @OUT@: data shape (generated by gen_sim.py, version @VER@)

`window.SIM = {...}` on one line. Everything is in INTEGER MINUTES since Day -7 00:00:
`T(day, hour, minute) = ((day + 7) * 24 + hour) * 60 + minute`. Warm-up times are negative. Visible range 0 .. @TEND@.
Alarm @ALARM@ (@ALARMHM@, the same for A and C), alarm + 60 min @T1@, alarm + 72 h @A72@. Day D date = `meta.day0_date` + D.
Lot index = position in `lots`; lots that exist only in another timeline continue the numbering (see `scenarioLots`).

## Base part (the timeline of alarm A; version 3 shapes, with the version 4 changes noted)

- `meta`: version, seed, unit "minute", tStart 0, tEnd, firstDay -7, lastDay, day0_date, locations {retailer_dc, wholesaler_wh, manufacturer_store, importer: location number}, note.
- `params`: assumptions.json without notes. `assumptions`: rows `{group, label, value, plain, source}`. `places`: `{id, name, zone, mapId}`.
- `lots[]`: `{id (e.g. L263053A = year, day of year, line, shift letter), line, hall, day, shift ("A" 06:00-14:00 | "B" 14:30-22:30), product, window, slicer, offcutSources (lot ids or null), rate (packs/hour), start, end, packs, segments [[t0,t1,packs]...], stops [[t0,t1]...], makeLots [id, id, id] (the 3 make-lots it is cut from; empty for grated)}`. One lot per line per shift (10 lots a day) from Day -25 to Day 5 (hall @HALL@ stops at the alarm: this is alarm A). `start`/`end` = run start and end (end = alarm for a cut lot).
- `tankers[]` (Day -8..5): `{id, route, farms, day, run, depart, arrive, unloadEnd, litres, bay}`: 16 runs a day by 9 tankers; a tanker may do two runs a day (`run` 1, then 2, in arrival order); from version 8, `arrive` - `depart` is the real road time of the round for its farms and litres (`deck/sim/real_roads.py`), and a second run leaves only after the first is unloaded; `bay` 1|2 = the tanker bay used for unloading; at most 2 tankers unload at the same time.
- `makeLots[]` (Day -8..5): `{id, vat, day, start, end, kg, tankers}`: 24 a day in 8 vats (3 batches a vat, a 75-minute wash between two). `kg` (version 13) follows from the lot it will be cut into, 42 days later, after the simulated period: the packs of a full shift of that lot x 0.15 kg / 0.98 (ripening loss) / 0.837 (share that ends in packs), shared over its 3 make-lots, each within 2% (seeded), rounded to 10 kg (`params.upstream.cheese_yield`). `tankers`: `[{id, day, run}, ...]`, the TWO tankers most recently unloaded (`unloadEnd <= start`) before the make-lot started (may be the previous day's last tankers; fewer than two only at the very start of Day -8). Rule: "a make-lot is made from the silo milk of the two tankers unloaded just before it started". Look the tanker run up by (id, day, run) in `tankers`.
- `trucks[]` (dispatch day >= -8): `{id, channel, bay 1..5, day (dispatch day), loadStart, depart, arrive, pallets, packs, lots [[lotIndex, packs]...], dest (place id), location, pal0}`. This is the truck list of alarm A (`pal0`: see the pallet rule below).
- `days[]` (Day -7..5): `{day, date, weekday, milkL, makeKg, tankers, trucksOut, packedPacks, linesRunning}`.
- `upstream`: `{avgMilkPerDayL, avgMakeKgPerDay, ripeningTonnes, tankersPerDay, makeLotsPerDay}`. `ripeningTonnes` = ripening_days x the average cheese made a day (Day -7..5), in tonnes.
- `events[]` (top level; `scenarios[0].events` is NO LONGER present: the list is stored once, here) = moves `[t0, t1, type, lotIndex, from, to, packs, ref]`, sorted by (t0, lotIndex, type, t1, from, to, packs, ref). It is the timeline of alarm A (hall @HALL@ cut at the alarm, stock held; the held lots that the scope clears are released when the new swabs of the other machines are back, 48 hours after the alarm plus 35 minutes, and ship the next morning). Types: packed (null to cold), stock_held (cold to cold_held), released (cold_held to cold), loaded (cold to road_<c>, ref = truck id), delivered (road_<c> to dc / wh / cg / importer, ref = truck id), shelved, sold, used.
- Amount moved by time t: `0 if t <= t0; packs if t >= t1; else floor(packs * (t - t0) / (t1 - t0))`. If t1 == t0 the move is instant and counts when `t >= t0`. Place content of a lot = sum over moves of +amount to `to`, -amount from `from`.
- `expect.checkpoints[]` at t = @CPS@: `{t, places, recalledPlaces, made (cumulative packed), flow24 {packed, loaded, delivered_dc, delivered_wh, delivered_cg, sold_homes, used_outlets, used_cg, sold_export} (previous 1440 minutes), milkTodayL, tankersOnRoad, tankersUnloading, lines [{line, state running|stopped|idle|halted, lot (id; null before the run starts), packsSoFar}], trucksLoading, trucksOnRoad, coldPallets, heldPallets}`. Alarm A only.
- `expect.totals`: expected lot counts (from assumptions) plus computed pack totals (alarm A).
- `expect` also has sizing figures over ALL timelines (A, C, none): `maxColdPallets` (largest number of pallets in our cold store, cold + held, at any minute, counting ceil(packs / 1200) per lot), `maxColdPalletsBy {A, C, none}`, `maxTrucksLoading` (most trucks loading at once), `maxTankersUnloading` (most tankers unloading at once, at most 2), `vats`.

## `scenarios[]`: two prepared alarms (A, C), in this order

A: our routine check, a positive swab of slicer 3 (hall B), found by the contract lab. C: our routine check, the contract lab finds listeria in a finished pack (hall A; version 7: it was a swab of slicer 1 before). Since version 9 (14 November 2026) there are only these two: the former alarms B (food authority, a shop pack) and D (a farm milk sample) were removed by the owner's decision; the letters A and C are kept so that links and files do not change.

Common keys: `id, door, title, trigger, alarmT, signT (the FINAL signature), alarm72T, afterAlarm, stoppedHall (hall letter or null), timeline ("A" | "C" | "none": which event timeline the alarm uses), groups, counts, held, markers [{t, type, text}], scopes, clock`. (`scenarios[0].events` is no longer present.) The run ends at Day 5 18:00 (`meta.tEnd`) so that alarm + 72 h is inside the data.
- `groups {lotId: {g, why, evidence}}` for the 100 window pack lots (FINAL scope). `g` is affected | uncertain | suspect | clear. `why` is the one-line reason (unchanged from version 2 for A). `evidence` is `[{system, text}]`: the records that decide the status, generated from the same records the rule uses; `system` is one of `SIM.systems[].system`; each text is under 90 characters.
- `counts`: `{affected|uncertain|clear: {lots, packs}, share: {lots, packs}}` (C also has `suspect`); `share` = the recalled share (affected + uncertain) of the window lots and of the window packs, as fractions. `held {lotId: "held"|"released"}` for lots that were in our cold store at the alarm (final state).
- `scopes[]`: one entry per scope version, `{signT, groups, counts {affected, uncertain, suspect, clear: {lots, packs}}, held}` (same shapes as above, as of that signature; evidence reflects that version). A has one entry (alarm A is signed once; its held lots that the scope clears are released later, when the new swabs are back, see `markers`); C has two (first scope, from the production records since version 11: the pack names its lot but not the machine; the named lot is "affected"; "suspect" = every other lot that the records tie to it, that is the lots that ran on the same slicer since its last verified deep clean, the lots that took their offcuts, and the lots that share a make-lot with it; every other lot is "clear", also the hall A lots the records do not tie, which stay held until the second signature (before version 11 every other hall A lot of the window was "suspect"); second scope, signed 48 h later (version 10; it was 24 h before): the rule's answer, the rule on slicer 1; the 7 suspect lots of the first scope become affected).
- A: `trigger {type:"swab", slicer}`, also keeps `events` (same list as `SIM.events`). A `markers` (in this order): `swab_result` (the positive swab), `swabs_taken` (new swabs on the other hall slicer, the grater and the shared points of the hall, at the alarm), `line_stopped`, `stock_held`, `scope_signed` (the one scope), `swab_result_negative` (the new swabs are back, negative, `confirm_swab_result_hours` = 48 h after the alarm, assumptions scenario A), `lots_released` (35 min later: the held lots that the scope clears are released and ship the next morning). Not in A: a second scope or a second notice. C: `trigger {type:"product", lot: lotId, sampledDay, resultDay, by:"our routine check"}` (our quality team samples a finished pack of the line 1 lot of Day 0, first shift, at packing; the contract lab tests it and reports to our quality team; result about 48 hours later at the alarm; `product_test_result_hours` in the assumptions) and `cause` (plain text). C: the pack names its lot but not the machine; first scope at the alarm + 35 min, from the production records (8 lots: 1 affected, 7 suspect); hall A stops and all its stock in our cold store is held (also the lots the first scope clears, as in A); new swabs of the hall A machines are taken at the alarm; the result (slicer 1 positive) comes `swab_result_hours` (48 h since version 10) later; second scope signed 35 min after that result = the scope rule's answer (8 affected, 0 uncertain, 92 clear: hall A has no grater); the held stock of the cleared lots is released and ships the next morning. C `markers` (in this order): `own_lab_alarm`, `swabs_taken`, `line_stopped`, `stock_held`, `scope_signed` (first scope), `swab_result`, `scope_signed` (second scope).
- `clock` for A and C (all counts are packs; pallets = ceil(packs / 1200) per class): `times {t1, tSign, t72}` (minutes); `recalled`, `clear` (and for C `firstScope` = the 8 lots of the first scope) are `{lots, packs, t1|tSign|t72: {at_dairy, on_trucks, customer_store, shops, sold, not_made}}` where each class is `{packs, pallets}`. at_dairy = cold + cold_held (the dairy blocks them itself); on_trucks = road_*; customer_store = dc, wh, cg, importer (one phone call per named customer); shops = shops, outlets; sold = homes, outlets_used, cg_used, export_sold (beyond reach); not_made = packs of those lots not yet packed. The six numbers add up to `packs`. `recalled` = affected + uncertain of the FINAL scope. `blanket {lots, packs, clearNotSold {t1, t72: {packs, pallets}}, clearNotMade {t1, t72: packs}}`: if all window lots were recalled, `clearNotSold` = packs of clear lots that exist and are not sold (at_dairy + on_trucks + customer_store + shops: pulled for nothing); `clearNotMade` = clear packs not yet made at that moment (not counted in clearNotSold). `low` and `high`: `{multiplier, t1: {sold: {packs, pallets}}, t72: {sold: ...}}` = sold packs of the recalled lots if every sell/use duration is multiplied by 1.25 (low = slow selling) or 0.8 (high = fast selling); a fractional last day sells a fractional share. Numbers only: no extra timeline.

## `trucks[].pal0` and the pallet rule

Every truck record (in `trucks` and in `scenarioTrucks.*.trucks`) has `pal0`: the number of its first pallet. Its pallets are `pal0 .. pal0 + pallets - 1`, shown as `P` + 6 digits (for example P104512). A pallet gets its number when it is loaded (in reality an 18-digit code on the pallet label; here a short number). Numbers are plain integers, start at 100001 and run in dispatch order (`loadStart`, then `id`) within a timeline. A truck that is exactly the same in alarm A and in another timeline keeps its numbers; a truck that differs (fewer lots, or new) gets numbers after the last number of alarm A. Numbers are unique within each timeline and consecutive within a truck.
PALLET RULE (the page applies the same rule): walk the truck's `lots` in their stored order; for each `[lotIndex, packs]` fill pallets of 1,200 packs one after another, full pallets first, then ONE part-full pallet for the lot's remainder. A pallet never mixes two lots. Pallets are numbered in that walk order from `pal0`. The number of pallets this gives equals `truck.pallets` for every truck in every timeline. (The other rule, filling 1,200-pack pallets across lot boundaries so that a pallet can carry two lots, would give a smaller count for @MIXED@ trucks of alarm A; it is NOT used, and `truck.pallets` is unchanged.)

## `scenarios[i].notice` (A, C): who is told what, from the dairy's own records

Built only from records the dairy owns (production, warehouse, despatch). Nothing after the customer's door. No number in it is a guess.
`notice = {product, bestBeforeDays, steps, versions, today72}`.
- `product [{kind "sliced"|"grated", name, pack, barcode}]`: generic names, no brand; made-up 13-digit barcodes starting 0000; one barcode per product, the same on every lot. `bestBeforeDays` = shelf life (assumption). A lot's best-before date is its packing date (`meta.day0_date` + `day`) + `bestBeforeDays`.
- `steps [{t, to, title, text}]` in the order of telling, `t` in minutes, `text` under 160 characters: (1) at the alarm, to "Food authority": first notice at once, it does not wait for the list of lots; (2) at the alarm, to "Our own plant": the hall stops and its stock in our cold store is held ; for C, steps to "The contract lab" for the new swabs at the alarm and their result 48 h later (C: the first notice says a finished pack of the lot tested positive at the contract lab); (3) at each signature, to "Food authority": update with the signed list; (4) at each signature, to "Each named customer": its own list (lot codes, pallet numbers, delivery dates, quantities; from version 2 on, released lots are named); (5) at the final signature, to "The public": product, barcode, lot code, best-before date, only for lots that reached shops.
- `today72`: one line: today the list of lots takes 72 hours, so customers get their lists at alarm + 72 h (day and time written out).
- `versions []`, one per entry of `scenario.scopes`, same order: `{signT, lots, released, own, customers, lotLines}`.
  - `lots [lotId]`: affected + uncertain + suspect lots of that scope version, by packing start (`start`, then id). `released [lotId]`: lots in the previous version and not in this one (`[]` for the first).
  - `own {made, withUs, left {retailer, wholesaler, manufacturer, importer}}`, packs of those lots at `signT`: `withUs` = in our cold store (held or not); `left.<c>` = loaded on a truck for that customer by `signT` (on the road, delivered, on shelves or sold). `made == withUs + sum(left)` exactly (lots cut at the alarm have no "not made"); `made` = sum of `lotLines` packs.
  - `customers [{id, channel, name, location, lots, packs, cases, pallets, deliveries, firstArrive, lastArrive, onRoad {trucks, packs}, trucks [truckId]}]`: one entry per customer that has at least one truck loaded by `signT` (`depart <= signT`) carrying at least one of those lots, in the order retailer, wholesaler, manufacturer, export. `id` = the customer's store place id (dc, wh, cg, importer); `channel` = the truck channel value (retailer, wholesaler, manufacturer, export; note: `left` uses "importer" for export); `name` = "Retailer" | "Wholesaler" | "Food manufacturer" | "Importer"; `location` = its location number. `packs` = packs of those lots on those trucks (= the loaded moves of that channel by `signT`); `cases` = packs / 20; `pallets` = number of pallets (by the pallet rule) holding at least one pack of those lots; `deliveries` = number of those trucks; `firstArrive`, `lastArrive` = earliest and latest `arrive` of them; `onRoad` = those with `arrive > signT`; `trucks` = their ids, in loading order. Look the trucks up in `trucks` (alarm A) or in the scenario's timeline (`scenarioTrucks`).
  - `lotLines {lotId: {bestBefore (ISO date), product ("sliced"|"grated"), packs}}`.

## Other timelines: `scenarioEvents`, `scenarioLots`, `scenarioTrucks`

`scenarioEvents = {A: null, C, none}`. For C and `none` (no alarm: all five lines run to the end, nothing held): `{stoppedHall, dropLots [lot indices], events [moves]}`. Build the timeline as: `SIM.events` minus all moves whose lot index is in `dropLots`, plus `events`, re-sorted with the same key as `SIM.events`. `dropLots` = lots whose moves differ from `SIM.events` (including lots that exist only in that timeline, and lots that do not exist in it). In every timeline everything already out keeps moving and selling; nobody downstream is told.
`scenarioLots = {C, none}`, each `{lotIndex (string): record}` for every lot whose record differs: a record with `start, end, packs, segments, stops` replaces that lot's fields; a record with all lot fields is a lot that exists only in that timeline (index >= `lots.length`); `null` means the lot does not exist in that timeline (nothing packed).
`scenarioTrucks = {A: null, C, none}`, each `{drop [truck ids], trucks [truck records]}`: remove the trucks whose id is in `drop` from `SIM.trucks`, then add `trucks` (changed or new trucks; same record shape). Move `ref`s point at these ids.
Conservation holds per lot at every move boundary in every timeline.

## Systems and farm records

`systems [{system, holds}]`: MES (production records), Lab system, Maintenance system, Offcut record (paper), WMS (warehouse), ERP (orders and despatch), Milk collection system (farm pickups, tanker rounds, farm samples).
`makeHistory [{id, madeDate (ISO), vat (1 to the number of vats), kg, tankers [{id, route, farms [farm ids], litres}]}]`: one record for every make-lot id in the `makeLots` of a window pack lot (cheese made about 42 days before it was packed, before the simulated period). `madeDate` = packing date minus ripening_days. `kg` (version 13) follows the same rule as `makeLots[].kg`, from the packs of a full shift of that lot (a lot cut short by an alarm used fewer blocks; the rest go back to the store, not built), so packs kg / cheese kg is about 0.82 for every full lot. 2 or 3 of the nine tankers, from at least two different rounds; `farms` = all the farms of the tanker's round (assumption: a make-lot draws its milk from a silo that held the milk of two or three tankers that day, so it traces back to several tankers and all the farms on their rounds). Drawn from a separate random stream. M2609-14 (line 3, Day 0, shift A: lot L263053A) names tanker T-1031 (west round, which includes farm F-0412). For a grated lot (empty `makeLots`) use the make-lots of lines 3 and 4 of the same day and shift.
"""
    rep = {"@OUT@": c["out_name"], "@VER@": str(c["A"]["version"]), "@TEND@": str(c["t_end"]),
           "@ALARM@": str(c["alarm"]), "@ALARMHM@": tfm(c, c["alarm"]), "@T1@": str(c["alarm"] + c["rc"]["t1_minutes"]),
           "@A72@": str(c["alarm72"]), "@MIXED@": str(c["mixed_diff"]), "@HALL@": c["stop_hall"], "@RIPE@": str(c["ripe"]),
           "@CPS@": ", ".join(str(k["t"]) for k in c["cps"])}
    for k, v in rep.items():
        T = T.replace(k, v)
    return T


# ---------------------------------------------------------------- checks
def run_checks(c, log):
    A = c["A"]
    ex = c["sc"]["expect"]
    lots, by_lot, groups = c["lots"], c["by_lot"], c["groups"]
    t_end, alarm = c["t_end"], c["alarm"]
    up, mv = A["upstream"], A["movement"]

    def fail(msg):
        raise CheckFailed(msg)

    # 1
    nb = 0
    for li, ms in by_lot.items():
        pk = [m for m in ms if m[2] == "packed"]
        ts = set()
        for m in ms:
            for t in (m[0] - 1, m[0], m[1]):
                if t <= t_end:
                    ts.add(t)
        lo, hi = min(ts), min(t_end, max(m[1] for m in ms))
        ts.update(range(lo, hi + 1, 60))
        ts.add(t_end)
        for t in sorted(ts):
            d = state(ms, t)
            made = sum(amt(m, t) for m in pk)
            if sum(d.values()) != made:
                fail(f"1: lot {lots[li]['id']} minute {t}: packed {made} != sum of places {sum(d.values())}")
            for p, v in d.items():
                if v < 0:
                    fail(f"1: lot {lots[li]['id']} minute {t}: place {p} negative ({v})")
            nb += 1
    log(f"1 conservation: {len(by_lot)} lots, {n(nb)} instants (every boundary and full hour to {t_end}): packed == sum of places, no negative place: OK")

    # 2
    win = [l for l in lots if l["window"]]
    g = {k: [l for l in win if groups[l["id"]]["g"] == k] for k in ("affected", "uncertain", "clear")}
    if len(win) != ex["window_lots"]:
        fail(f"2: window lots {len(win)} != {ex['window_lots']}")
    got = (len(g["affected"]) + len(g["uncertain"]), len(g["affected"]), len(g["uncertain"]), len(g["clear"]))
    want = (ex["recalled_lots"], ex["affected_lots"], ex["uncertain_lots"], ex["clear_lots"])
    if got != want:
        fail(f"2: groups (recalled, affected, uncertain, clear) {got} != {want}")
    for l in win:
        d, ln = l["day"], l["line"]
        e = ("affected" if d >= -3 else "clear") if ln == 3 else \
            (("affected" if d in (-1, 0) else "uncertain") if ln == 5 else "clear")
        if groups[l["id"]]["g"] != e:
            fail(f"2: lot {l['id']} (line {ln}, Day {d}) is {groups[l['id']]['g']}, expected {e}")
    log(f"2 scope: {len(win)} window lots, {got[0]} recalled = {got[1]} + {got[2]}, {got[3]} clear, grid matches: OK")

    # 3
    in_cold = {}
    for li in c["recalled_idx"]:
        s = state(by_lot[li], alarm)
        in_cold[li] = s["cold"] + s["cold_held"]
    pos = [li for li, v in in_cold.items() if v > 0]
    if len(pos) != ex["recalled_lots_in_cold_store_at_alarm"]:
        fail(f"3: {len(pos)} recalled lots hold packs in the cold store at the alarm, expected {ex['recalled_lots_in_cold_store_at_alarm']}")
    gone = len(in_cold) - len(pos)
    if gone != ex["recalled_lots_with_customers_at_alarm"]:
        fail(f"3: {gone} recalled lots have left the cold store at the alarm, expected {ex['recalled_lots_with_customers_at_alarm']}")
    log(f"3 cold store at the alarm: {len(pos)} of {len(in_cold)} recalled lots ({n(sum(in_cold.values()))} packs) in our cold store, the other {gone} have left: OK")

    # 4
    rg = {}
    for l in lots:
        if l["packs"] % c["ppc"]:
            fail(f"4: lot {l['id']} is not whole cases")
        if not l["cut"]:
            run_min = l["run_end"] - l["start"]
            hi = l["rate"] * run_min // 60
            ssx = A["plant"]["short_stops"]
            lo = l["rate"] * (run_min - ssx["per_lot_max"] * ssx["minutes_max"]) // 60 - c["ppc"]
            if not lo <= l["packs"] <= hi:
                fail(f"4: lot {l['id']} has {l['packs']} packs outside the sane range {lo}..{hi}")
            rg.setdefault(l["line"], []).append(l["packs"])
    cnt = c["cnt"]
    pk = dict(window=c["win_packs"], recalled=cnt["affected"]["packs"] + cnt["uncertain"]["packs"],
              affected=cnt["affected"]["packs"], uncertain=cnt["uncertain"]["packs"], clear=cnt["clear"]["packs"])
    log("4 whole cases: all lots OK; full lot sizes per line: " + "; ".join(
        f"line {k} {n(min(v))}..{n(max(v))}" for k, v in sorted(rg.items())))
    log("4 packs: window %s, recalled %s, affected %s, uncertain %s, clear %s, recalled in cold at the alarm %s: OK" % (
        tuple(n(pk[k]) for k in ("window", "recalled", "affected", "uncertain", "clear")) + (n(c["cold_rec_packs"]),)))

    # 5
    l = next((x for x in lots if x["id"] == "L263053A"), None)
    if not (l and l["line"] == 3 and l["day"] == 0 and l["shift"] == "A" and l["window"] and groups[l["id"]]["g"] == "affected"
            and l["makeLots"] == ["M2609-14", "M2609-15", "M2609-16"]):
        fail("5: lot L263053A is not line 3, Day 0, shift A, window, affected, makeLots M2609-14/15/16")
    log("5 lot code: L263053A = line 3, Day 0, first shift, window, affected, makeLots [M2609-14, M2609-15, M2609-16]: OK")

    # 6
    dw0, dw1 = c["dw"]
    for t in c["trucks"]:
        if t["pallets"] > mv["truck_pallets"]:
            fail(f"6: truck {t['id']} holds {t['pallets']} pallets")
        if t["packs"] != sum(p for _, p in t["lots"]):
            fail(f"6: truck {t['id']} packs do not add up")
        off = t["depart"] - c["Tf"](t["day"], 0)
        if not dw0 <= off <= dw1 or t["loadStart"] != t["depart"] - mv["truck_load_minutes"]:
            fail(f"6: truck {t['id']} departs outside the dispatch window")
    dl, so = {}, {}
    for m in c["all_moves"]:
        k = (m[3], m[5] if m[2] == "delivered" else None)
        if m[2] == "delivered":
            dl[(m[3], m[5])] = dl.get((m[3], m[5]), 0) + m[6]
        elif m[5] in ("homes", "outlets_used", "cg_used", "export_sold"):
            so[(m[3], m[5])] = so.get((m[3], m[5]), 0) + m[6]
    pair = {"dc": "homes", "wh": "outlets_used", "cg": "cg_used", "importer": "export_sold"}
    for (li, dst), v in dl.items():
        if so.get((li, pair[dst]), 0) != v:
            fail(f"6: lot {lots[li]['id']} delivered {v} to {dst} but {so.get((li, pair[dst]), 0)} sells out")
    for (li, p), v in so.items():
        if not any((li, d) in dl for d, q in pair.items() if q == p):
            fail(f"6: lot {lots[li]['id']} sells {v} with no delivery")
    mx = max(t["pallets"] for t in c["trucks"])
    trk = sorted(c["trucks"], key=lambda t: t["loadStart"])
    for i, a_ in enumerate(trk):
        for b_ in trk[i + 1:]:
            if b_["loadStart"] >= a_["depart"]:
                break
            if a_["bay"] == b_["bay"]:
                fail(f"6: trucks {a_['id']} and {b_['id']} use bay {a_['bay']} at the same time")
    perday = Counter(t["day"] for t in c["trucks"] if c["first"] < t["day"] <= c["last"] + 1)
    log(f"6 trucks: {len(c['trucks'])} trucks ({min(perday.values())} to {max(perday.values())} a day in the story), at most {mx} pallets (limit {mv['truck_pallets']}), "
        f"all depart in the dispatch window, no two share a bay at the same time, {len(dl)} deliveries all sell out exactly: OK")

    # 7
    tk, ml = c["tankers"], c["make_lots"]
    w0, w1 = [round(h * 60) for h in up["tanker_arrival_window"]]
    nbays, mx_un = up["tanker_bays"], 0
    for d in sorted({t["day"] for t in tk}):
        ts = sorted((t for t in tk if t["day"] == d), key=lambda t: t["arrive"])
        if len(ts) != up["tankers_per_day"]:
            fail(f"7: Day {d} has {len(ts)} tanker runs")
        per = {}
        for t in ts:
            per.setdefault(t["id"], []).append(t)
        if len(per) != len(up["tanker_ids"]) or sum(1 for v in per.values() if len(v) == 2) != up["two_run_tankers"] \
                or any(len(v) > 2 for v in per.values()):
            fail(f"7: Day {d}: tanker runs are not 9 tankers with {up['two_run_tankers']} doing two")
        for v in per.values():
            if [x["run"] for x in v] != list(range(1, len(v) + 1)) or (
                    len(v) == 2 and v[1]["depart"] < v[0]["unloadEnd"] + up["tanker_turnaround_minutes"]):
                fail(f"7: Day {d} tanker {v[0]['id']}: second run starts before the first is unloaded")
        for t in ts:
            if not w0 <= t["arrive"] - c["Tf"](d, 0) <= w1 or not up["tanker_litres_min"] <= t["litres"] <= up["tanker_litres_max"] \
                    or t["litres"] % 100 or t["unloadEnd"] - t["arrive"] != up["tanker_unload_minutes"] \
                    or t["bay"] not in range(1, nbays + 1):
                fail(f"7: tanker run {t['id']} Day {d} out of range")
            trip = t["arrive"] - t["depart"]
            if trip != math.ceil(real_roads.round_minutes(t["farms"], t["litres"])):
                fail(f"7: tanker run {t['id']} Day {d}: the round time is not the real road time of its farms")
            mx_un = max(mx_un, sum(1 for u in ts if u["arrive"] <= t["arrive"] < u["unloadEnd"]))
        for b in range(1, nbays + 1):
            bs = [t for t in ts if t["bay"] == b]
            for a_, b_ in zip(bs, bs[1:]):
                if b_["arrive"] < a_["unloadEnd"]:
                    fail(f"7: Day {d} bay {b}: {a_['id']} and {b_['id']} unload at the same time")
    if mx_un > nbays:
        fail(f"7: {mx_un} tankers unload at once, only {nbays} bays")
    s0, s1 = [round(h * 60) for h in up["make_lot_start_window"]]
    vh = round(up["make_lot_vat_hours"] * 60)
    if len({m["id"] for m in ml}) != len(ml):
        fail("7: duplicate make-lot ids")
    for d in sorted({m["day"] for m in ml}):
        ds = [m for m in ml if m["day"] == d]
        if len(ds) != up["make_lots_per_day"]:
            fail(f"7: Day {d} has {len(ds)} make-lots")
        for m in ds:
            if not s0 <= m["start"] - c["Tf"](d, 0) <= s1 or m["end"] - m["start"] != vh or m["kg"] % 10 or m["kg"] <= 0 \
                    or not 1 <= m["vat"] <= up["vats"]:
                fail(f"7: make-lot {m['id']} Day {d} out of range")
        for v in range(1, up["vats"] + 1):
            vs = sorted((m for m in ds if m["vat"] == v), key=lambda m: m["start"])
            for a, b in zip(vs, vs[1:]):
                if b["start"] < a["end"] + up["make_lot_wash_minutes"]:
                    fail(f"7: vat {v} starts a batch before the wash of the last one is done on Day {d}")
    log(f"7 upstream: {len(tk)} tanker runs ({up['tankers_per_day']}/day by {len(up['tanker_ids'])} tankers, {up['two_run_tankers']} doing two; at most {mx_un} unloading at once, bays 1 and 2 never double-booked; litres {n(min(t['litres'] for t in tk))}..{n(max(t['litres'] for t in tk))}), "
        f"{len(ml)} make-lots ({up['make_lots_per_day']}/day in {up['vats']} vats, kg {min(m['kg'] for m in ml)}..{max(m['kg'] for m in ml)}, no vat overlap, {up['make_lot_wash_minutes']}-minute wash between batches): OK")


def parse_js(txt):
    return json.loads(re.sub(r"^\s*window\.SIM\s*=\s*", "", txt).strip().rstrip(";").strip())


MKEY = lambda m: (m[0], m[3], m[2], m[1], m[4] or "", m[5], m[6], m[7] or "")


def tl_events(sim, k):
    se = sim["scenarioEvents"].get(k)
    if se is None:
        return sim["events"]
    drop = set(se["dropLots"])
    return sorted([m for m in sim["events"] if m[3] not in drop] + se["events"], key=MKEY)


def conserve(moves, t_end, label):
    by = {}
    for m in moves:
        by.setdefault(m[3], []).append(m)
    nb = 0
    for li, ms in by.items():
        pk = [m for m in ms if m[2] == "packed"]
        ts = set()
        for m in ms:
            for t in (m[0] - 1, m[0], m[1]):
                if t <= t_end:
                    ts.add(t)
        lo, hi = min(ts), min(t_end, max(m[1] for m in ms))
        ts.update(range(lo, hi + 1, 60))
        ts.add(t_end)
        for t in sorted(ts):
            d = state(ms, t)
            made = sum(amt(m, t) for m in pk)
            if sum(d.values()) != made:
                raise CheckFailed(f"11: {label} lot index {li} minute {t}: packed {made} != sum of places {sum(d.values())}")
            for p, v in d.items():
                if v < 0:
                    raise CheckFailed(f"11: {label} lot index {li} minute {t}: place {p} negative ({v})")
            nb += 1
    return len(by), nb


def alarm_day(c):
    return c["alarm"] // 1440 + c["first"]


def run_checks_v3(c, log):
    def fail(msg):
        raise CheckFailed(msg)

    A = c["A"]
    new = parse_js(c["js"])
    t_end, alarm = c["t_end"], c["alarm"]
    mv = A["movement"]

    # 9: the plant of version 4 (docs/decision-100-lots.md)
    lots_ = new["lots"]
    win_ = [l for l in lots_ if l["window"]]
    if len(win_) != 100 or any(l["packs"] < 1 for l in win_):
        fail("9: the window does not have 100 lots with at least one pack each")
    if any(l["id"][-1] != l["shift"] or l["shift"] not in ("A", "B") for l in lots_) or len({l["id"] for l in lots_}) != len(lots_):
        fail("9: lot codes must be unique and end in the shift letter")
    if Counter((l["day"], l["shift"]) for l in lots_) != Counter({(d, sh): 5 for d in range(-25, 6) for sh in "AB"}) \
            and Counter((l["day"], l["shift"]) for l in lots_ if l["day"] <= 2 and l["day"] >= -7) != Counter({(d, sh): 5 for d in range(-7, 3) for sh in "AB"}):
        fail("9: five lines in two shifts")
    sl_ = [l["packs"] for l in lots_ if l["product"] == "sliced" and l["end"] != c["alarm"]]
    if min(sl_) < 27500 or max(sl_) > 33500:
        fail(f"9: a full sliced lot has {min(sl_)}..{max(sl_)} packs, expected about 28,000 to 33,000")
    ex_ = new["expect"]
    if not all(ex_[k] > 0 for k in ("maxColdPallets", "maxTrucksLoading", "maxTankersUnloading", "vats")):
        fail("9: sizing figures missing")
    if "events" in new["scenarios"][0] or not new["events"]:
        fail("9: the event list must be stored once, in SIM.events")
    log(f"9 plant: 100 window lots (5 lines x 2 shifts x 10 days) each with at least one pack, codes end in the shift letter, full sliced lots {n(min(sl_))}..{n(max(sl_))} packs, "
        f"SIM.events stored once (scenarios[0].events absent), sizing figures present: OK")

    # 10: scopes of A and C (C has two scope versions)
    scs = {s_["id"]: s_ for s_ in new["scenarios"]}
    scC = c["scC"]
    lbi_ = {x["id"]: x for x in c["lots"]}
    pk_ = {}
    for sid, scX, hall, named in (("C", scC, c["C_hall"], c["C_named"]),):
        s1, s2 = scs[sid]["scopes"]
        for nm, got, want in ((f"{sid} scope 1", s1["counts"], scX["expect"]["scope1"]), (f"{sid} scope 2", s2["counts"], scX["expect"]["scope2"])):
            g_ = {k: got[k]["lots"] for k in got}
            for k, v in want.items():
                if g_[k] != v:
                    fail(f"10: {nm}: {k} = {g_[k]}, expected {v}")
            if sum(g_.values()) != 100:
                fail(f"10: {nm} does not add up to 100")
        # version 11: the first scope is made from the records: named lot affected; suspect = the lots the rule on the slicer marks
        # affected (minus the named lot) plus the lots that share a make-lot with the named lot; everything else clear
        aff2 = {i for i, v in s2["groups"].items() if v["g"] == "affected"} - {named}
        mk_named = set(lbi_[named]["makeLots"])
        mk_tied = {i for i in s1["groups"] if i != named and mk_named & set(lbi_[i]["makeLots"])}
        sus1 = {i for i, v in s1["groups"].items() if v["g"] == "suspect"}
        if sus1 != aff2 | mk_tied:
            fail(f"10: {sid} first scope: suspect lots are not the lots the records tie to the named lot")
        for i, v in s1["groups"].items():
            l = lbi_[i]
            if (i == named) != (v["g"] == "affected"):
                fail(f"10: only the named lot is affected in the first scope of {sid}")
            if v["g"] == "uncertain":
                fail(f"10: {sid} first scope has an uncertain lot")
            if v["g"] == "clear" and l["hall"] != hall and v["why"] != "Other hall":
                fail(f"10: {sid} first scope: reason of a clear lot of the other hall: {v['why']}")
            if v["g"] == "clear" and l["hall"] == hall and v["why"] != "No shared slicer, make-lot or offcuts with the positive lot":
                fail(f"10: {sid} first scope: reason of a clear hall {hall} lot: {v['why']}")
            if v["g"] == "suspect" and not ("not confirmed yet" in v["why"] or "same make-lot" in v["why"]):
                fail(f"10: {sid} first scope: reason of a suspect lot: {v['why']}")
        # a suspect lot of the first scope is affected in the second scope (the swab shows the slicer), unless it was tied only by a make-lot
        for i in sus1 - mk_tied:
            if s2["groups"][i]["g"] != "affected":
                fail(f"10: {sid}: suspect lot {i} of the first scope is not affected in the second scope")
        log(f"10 first scope from the records: {len(aff2)} lots tied by slicer or offcuts, {len(mk_tied - aff2)} more by a shared make-lot")
        if s2["groups"][named]["g"] != "affected":
            fail(f"10: {sid}: the named lot {named} is not affected in the second scope")
        if scs[sid]["trigger"]["lot"] != c["lot_id"](scX["trigger"]["lot_day"], scX["trigger"]["lot_line"], scX["trigger"]["lot_shift"]):
            fail(f"10: {sid} trigger lot")
        if len(s1["groups"]) != 100 or s1["signT"] != c["signT"] or s2["signT"] != c[sid + "_sign2"]:
            fail(f"10: {sid} signatures")
        pk_[sid] = (s1["counts"], s2["counts"])
    # C: the rule's answer on slicer 1 (line 1 Days -1..+2 affected), the trigger lot and the test time
    for i, v in scs["C"]["scopes"][1]["groups"].items():
        l = lbi_[i]
        if v["g"] != ("affected" if l["line"] == 1 and l["day"] >= -1 else "clear"):
            fail(f"10: C second scope: lot {i} is {v['g']}")
    tr_ = scs["C"]["trigger"]
    nl_ = lbi_[tr_["lot"]]
    if tr_["type"] != "product" or tr_["by"] != "our routine check" or tr_["sampledDay"] != nl_["day"] or tr_["resultDay"] != alarm_day(c)             or nl_["line"] != 1 or nl_["shift"] != "A" or nl_["day"] != 0:
        fail("10: C trigger")
    ph = scC["product_test_result_hours"]
    if abs((alarm - nl_["end"]) - ph * 60) > 120:
        fail(f"10: C: the result comes {(alarm - nl_['end']) / 60:.1f} h after packing, not about {ph} h")
    c1, c2 = pk_["C"]
    log(f"10 scopes: A 24/16/60; "
        f"C scope 1 {c1['affected']['lots']} + {c1['suspect']['lots']} + {c1['clear']['lots']}, scope 2 {c2['affected']['lots']}/{c2['uncertain']['lots']}/{c2['clear']['lots']} (line 1 Days -1..+2), "
        f"trigger lot {tr_['lot']} (affected, {(alarm - nl_['end']) / 60:.0f} h after packing): OK")

    # 11: timelines
    for k in ("C", "none"):
        trl = c["trs"][k]
        ev = tl_events(new, k)
        if ev != trl["moves"]:
            fail(f"11: timeline {k} rebuilt from SIM.events differs from the direct run")
        nl, nb = conserve(ev, t_end, k)
        tr = {t["id"]: t for t in new["trucks"]}
        st = new["scenarioTrucks"][k]
        for i in st["drop"]:
            tr.pop(i, None)
        for t in st["trucks"]:
            tr[t["id"]] = t
        tr = sorted(tr.values(), key=lambda t: (t["day"], t["depart"], t["id"]))
        direct = sorted((t for t in trl["trucks"] if t["day"] >= c["vis0"]), key=lambda t: (t["day"], t["depart"], t["id"]))
        if tr != direct:
            fail(f"11: trucks of timeline {k} rebuilt from scenarioTrucks differ from the direct run")
        mxp = 0
        dw0, dw1 = c["dw"]
        for t in tr:
            mxp = max(mxp, t["pallets"])
            if t["pallets"] > mv["truck_pallets"] or t["packs"] != sum(p for _, p in t["lots"]) or not t["lots"]:
                fail(f"11: timeline {k} truck {t['id']} pallets or packs wrong")
            if not dw0 <= t["depart"] - c["Tf"](t["day"], 0) <= dw1 or t["loadStart"] != t["depart"] - mv["truck_load_minutes"]:
                fail(f"11: timeline {k} truck {t['id']} departs outside the dispatch window")
        for i, a_ in enumerate(tr):
            for b_ in tr[i + 1:]:
                if a_["bay"] == b_["bay"] and a_["loadStart"] < b_["depart"] and b_["loadStart"] < a_["depart"]:
                    fail(f"11: timeline {k} trucks {a_['id']} and {b_['id']} use bay {a_['bay']} at the same time")
        dl, so_ = {}, {}
        pair = {"dc": "homes", "wh": "outlets_used", "cg": "cg_used", "importer": "export_sold"}
        for m in trl["all_moves"]:
            if m[2] == "delivered":
                dl[(m[3], pair[m[5]])] = dl.get((m[3], pair[m[5]]), 0) + m[6]
            elif m[5] in pair.values():
                so_[(m[3], m[5])] = so_.get((m[3], m[5]), 0) + m[6]
        if dl != so_:
            fail(f"11: timeline {k}: deliveries do not sell out exactly")
        sd = len(new["scenarioEvents"][k]["dropLots"])
        log(f"11 timeline {k}: rebuilt from SIM.events + scenarioEvents == direct run; {sd} lots differ; conservation {nl} lots, {n(nb)} instants OK; "
            f"trucks (max {mxp} pallets, dispatch window, no bay clash) and exact sell-out OK")

    # 13: clock
    pp = c["pallet_packs"]
    cls = ("at_dairy", "on_trucks", "customer_store", "shops", "sold", "not_made")
    nchk = 0
    for sid in ("A", "C"):
        s_ = scs[sid]
        ck = s_["clock"]
        trl = c["trs"][s_["timeline"]]
        gm = s_["groups"]
        win_ids = list(gm)
        winp = sum(trl["lot_by_idx"][c["gidx"][i]]["packs"] for i in win_ids)
        parts = ["recalled", "clear"] + (["firstScope"] if sid == "C" else [])
        for part in parts:
            b = ck[part]
            for t in ("t1", "tSign", "t72"):
                if sum(b[t][k]["packs"] for k in cls) != b["packs"]:
                    fail(f"13: {sid} {part} {t}: classes do not add up to {b['packs']}")
                for k in cls:
                    if b[t][k]["pallets"] != -(-b[t][k]["packs"] // pp):
                        fail(f"13: {sid} {part} {t} {k}: pallets wrong")
                nchk += 1
        if ck["recalled"]["packs"] + ck["clear"]["packs"] != winp or ck["blanket"]["packs"] != winp or ck["blanket"]["lots"] != 100:
            fail(f"13: {sid} blanket does not cover the 100 window lots")
        if sid == "C":
            n1 = len([i for i, v in s_["scopes"][0]["groups"].items() if v["g"] != "clear"])
            if ck["firstScope"]["lots"] != n1 or n1 != 8:
                fail("13: C first scope is not 8 lots")
            if ck["times"]["tSign"] != s_["signT"] or ck["recalled"]["lots"] != s_["scopes"][1]["counts"]["affected"]["lots"] + s_["scopes"][1]["counts"]["uncertain"]["lots"]:
                fail(f"13: {sid} clock tSign or recalled lots")
        rec_ids = [i for i in win_ids if gm[i]["g"] != "clear"]
        if ck["recalled"]["lots"] != len(rec_ids):
            fail(f"13: {sid} recalled lot count")
        for tn in ("t1", "t72"):
            if c["sold_at"](trl, rec_ids, Fraction(1), ck["times"][tn]) != ck["recalled"][tn]["sold"]["packs"]:
                fail(f"13: {sid} sold at {tn} with multiplier 1 differs from the clock")
            if not ck["low"][tn]["sold"]["packs"] <= ck["recalled"][tn]["sold"]["packs"] <= ck["high"][tn]["sold"]["packs"]:
                fail(f"13: {sid} low <= base <= high fails at {tn}")
        for nm in ("t1", "t72"):
            cl = ck["clear"][nm]
            if ck["blanket"]["clearNotSold"][nm]["packs"] != sum(cl[k]["packs"] for k in cls[:4]):
                fail(f"13: {sid} blanket {nm}")
    log(f"13 recall clock: {nchk} blocks (A, C at t1, tSign, t72): five reach classes + not_made add up to the lots' packs, pallets = ceil(packs/1200), "
        f"C first scope (8 lots) too, blanket covers 100 lots, multiplier 1 reproduces sold, low <= base <= high: OK")

    # 14: evidence
    syss = {s_["system"] for s_ in new["systems"]}
    ne = 0
    for sid, s_ in scs.items():
        for sc_ in s_["scopes"]:
            for gm in [sc_["groups"]]:
                for i, v in gm.items():
                    if not v["evidence"] or not v["why"]:
                        fail(f"14: {sid} {i} has no evidence or why")
                    for e_ in v["evidence"]:
                        if e_["system"] not in syss or not e_["text"] or len(e_["text"]) >= 90:
                            fail(f"14: {sid} {i} bad evidence {e_}")
                        ne += 1
            if len(sc_["groups"]) != 100:
                fail(f"14: {sid} scope does not cover the 100 window lots")
    lbi = {x["id"]: x for x in c["lots"]}
    ln = next(i for i in scs["A"]["groups"] if lbi[i]["line"] == 4 and lbi[i]["day"] == -1)
    sample = [f"{e_['system']}: {e_['text']}" for e_ in scs["A"]["groups"][ln]["evidence"]]
    log(f"14 evidence: {ne} records in {sum(len(s_['scopes']) for s_ in scs.values())} scope versions, every lot and make-lot has some, systems valid, all under 90 characters; e.g. {ln}: " + " | ".join(sample))

    # 15: make history
    hb = {h["id"]: h for h in new["makeHistory"]}
    if len(hb) != len(new["makeHistory"]):
        fail("15: duplicate make-history ids")
    route_farms = {r["id"]: r["farms"] for r in A["upstream"]["routes"]}
    nref = 0
    mh = A["upstream"]["make_history"]
    for l in new["lots"]:
        if l["window"]:
            for mid in l["makeLots"]:
                h = hb.get(mid)
                if h is None:
                    fail(f"15: make-lot {mid} of lot {l['id']} has no record")
                nref += 1
                d = date.fromisoformat(new["meta"]["day0_date"]) + timedelta(days=l["day"] - A["upstream"]["ripening_days"])
                if h["madeDate"] != d.isoformat():
                    fail(f"15: {mid} madeDate")
                if not 1 <= h["vat"] <= A["upstream"]["vats"] or h["kg"] % 10 or h["kg"] <= 0:
                    fail(f"15: {mid} vat or kg")
                if not mh["tankers_min"] <= len(h["tankers"]) <= mh["tankers_max"] or len({t["route"] for t in h["tankers"]}) < 2:
                    fail(f"15: {mid} tankers")
                for t in h["tankers"]:
                    if t["farms"] != route_farms[t["route"]] or t["id"] not in A["upstream"]["tanker_ids"] \
                            or not A["upstream"]["tanker_litres_min"] <= t["litres"] <= A["upstream"]["tanker_litres_max"] or t["litres"] % 100:
                        fail(f"15: {mid} tanker {t['id']}")
    pin = mh["pinned"]
    hp = hb[pin["make_lot"]]
    tp = next((t for t in hp["tankers"] if t["id"] == pin["tanker"]), None)
    if tp is None or tp["route"] != "west" or "F-0412" not in tp["farms"]:
        fail("15: M2609-14 does not name T-1031 on the west round with farm F-0412")
    if len(hb) != nref:
        fail("15: make-history has records no window lot references")
    log(f"15 make history: {len(hb)} records cover all {nref} make-lot references of the window lots; 2 or 3 tankers from at least two rounds; M2609-14 names T-1031 (west, F-0412): OK")

    # 16: the make-lots follow the tanker rule (the rule does not depend on any alarm)
    nm = 0
    for m in new["makeLots"]:
        done = sorted((t for t in new["tankers"] if t["unloadEnd"] <= m["start"]), key=lambda t: (t["unloadEnd"], t["id"]))
        if m["tankers"] != [{"id": t["id"], "day": t["day"], "run": t["run"]} for t in done[-2:]]:
            fail(f"16: make-lot {m['id']} tankers do not follow the rule")
        if m["day"] >= -7 and len(m["tankers"]) != 2:
            fail(f"16: make-lot {m['id']} has fewer than two tankers")
        nm += 1
    log(f"16 make-lots: {nm} make-lots, each made from the silo milk of the two tankers unloaded just before it started: OK")


def run_checks_v6(c, log):
    def fail(msg):
        raise CheckFailed(msg)

    new = parse_js(c["js"])
    # 18 (version 13): the coherent quantities of 15 November 2026 (docs/decision-coherent-quantities.md) may move only the upstream:
    # make-lots (ids, kg, count, which lot uses which), tanker runs and their litres, upstream quantities (milk, vats, cheese made,
    # ripening stock), the texts and assumption rows that state those figures, and the version number (12 -> 13).
    # Everything else must equal the raw copy of the live file taken just before the change (version 12): every pack lot (id, line,
    # slicer, day, shift, packs, times, segments, stops), trucks, pallets, deliveries, the move events of all timelines, both alarms'
    # scopes, groups, counts, held lots, markers, notices, clocks and cost figures.
    ref = "before-coherence-2026-11-15"
    v12p = ROOT / "deck" / "_working" / "simulator" / ref / "data" / "sim-events.js"
    if not v12p.exists():
        fail(f"18: deck/_working/simulator/{ref}/data/sim-events.js not found")
    old = parse_js(v12p.read_text(encoding="utf-8"))
    if old["meta"]["version"] != 12 or new["meta"]["version"] != 13 or old["params"]["version"] != 12 or new["params"]["version"] != 13:
        fail("18: the reference must be version 12 and the new data version 13 (meta.version and params.version)")
    ALLOW = [re.compile(x) for x in (
        r"^\$\.makeLots$", r"^\$\.makeHistory$", r"^\$\.tankers$", r"^\$\.upstream$", r"^\$\.params\.upstream$",
        r"^\$\.lots\[\d+\]\.makeLots$", r"^\$\.scenarioLots\.[^.]+\.[^.]+\.makeLots$",
        r"^\$\.days\[\d+\]\.(milkL|makeKg|tankers)$",
        r"^\$\.expect\.(vats|maxTankersUnloading)$",
        r"^\$\.expect\.checkpoints\[\d+\]\.(milkTodayL|tankersOnRoad|tankersUnloading)$",
        r"^\$\.(meta|params)\.version$")]
    # assumption rows that state upstream figures (matched by label); every other row must be equal and in the same order
    UP_ROWS = {"Milk each day", "Make-lots each day", "Cheese to packs", "Cheese in ripening", "Milk to cheese", "Back to the farm"}
    moved = Counter()

    def walk(o, n_, path):
        if any(r_.match(path) for r_ in ALLOW):
            if o != n_:
                moved[re.sub(r"\.\d+\.", ".*.", re.sub(r"\[\d+\]", "[]", path))] += 1
            return
        if type(o) != type(n_):
            fail(f"18: type differs at {path}")
        if isinstance(o, dict):
            if list(o) != list(n_):
                fail(f"18: keys differ at {path}: {sorted(set(o) ^ set(n_))}")
            for k in o:
                walk(o[k], n_[k], f"{path}.{k}")
        elif isinstance(o, list):
            if len(o) != len(n_):
                fail(f"18: list length differs at {path}")
            for i, (x, y) in enumerate(zip(o, n_)):
                walk(x, y, f"{path}[{i}]")
        elif o != n_:
            fail(f"18: a field outside the upstream differs at {path}: {o!r} -> {n_!r}")

    if list(old) != list(new):
        fail(f"18: top-level keys differ: {sorted(set(old) ^ set(new))}")
    for k in old:
        if k != "assumptions":
            walk(old[k], new[k], f"$.{k}")
    ro = [r_ for r_ in old["assumptions"] if r_["label"] not in UP_ROWS]
    rn = [r_ for r_ in new["assumptions"] if r_["label"] not in UP_ROWS]
    if ro != rn:
        bad = next((a_["label"] for a_, b_ in zip(ro, rn) if a_ != b_), "a row was added or removed")
        fail(f"18: an assumption row outside the upstream differs: {bad}")
    up_ch = sorted(r_["label"] for r_ in new["assumptions"] if r_["label"] in UP_ROWS and r_ not in old["assumptions"])
    # explicit, although the walk already asserts them: lots, markers, notices, clocks, scopes
    if [{k: l[k] for k in l if k != "makeLots"} for l in old["lots"]] != [{k: l[k] for k in l if k != "makeLots"} for l in new["lots"]]:
        fail("18: a pack lot differs outside its make-lots")
    for so_, sn_ in zip(old["scenarios"], new["scenarios"]):
        if [(m["t"], m["type"]) for m in so_["markers"]] != [(m["t"], m["type"]) for m in sn_["markers"]]:
            fail("18: marker times or types differ")
        if so_["notice"] != sn_["notice"] or so_["clock"] != sn_["clock"] or so_["scopes"] != sn_["scopes"]:
            fail("18: a notice, clock or scope differs")
    if not moved["$.makeLots"] or not moved["$.tankers"] or not moved["$.lots[].makeLots"]:
        fail("18: the make-lots, tanker runs or the lots' make-lots did not change; the version 13 change is missing")
    log(f"18 version 12 -> 13: only the upstream differs ({', '.join(f'{k} {v}' for k, v in sorted(moved.items()))}; assumption rows changed or new: {', '.join(up_ch)}); "
        f"every pack lot (id, line, slicer, day, shift, packs, times, segments, stops), truck, pallet, delivery, move event of every timeline, scope, group, count, "
        f"held lot, marker, notice, clock and cost figure equals the version 12 copy: OK")


def run_checks_balance(c, log):
    """21 (version 13): the cheese covers the packs. Packs kg / kg of its make-lots inside realistic bounds for every sliced lot of
    a full shift; the grated lots within the offcuts of lines 3 and 4; milk in = about 10 litres per kg of cheese made; the cheese
    made a day covers the cheese packed a day with the stated losses."""
    def fail(msg):
        raise CheckFailed(msg)

    A = c["A"]
    up = A["upstream"]
    yl = up["cheese_yield"]
    new = parse_js(c["js"])
    keep = (1 - yl["ripening_loss"]) * yl["packs_share"]
    LO, HI = 0.75, 0.92                    # audit F1: sliced packs about 80% to 88% of the cheese made (trim up to 12%, little ripening loss)
    MILK_LO, MILK_HI = 9.5, 10.5           # audit F3: semi-hard cheese 9 to 10.5 litres a kg
    g_sl = A["products"]["sliced"]["pack_grams"] / 1000
    g_gr = A["products"]["grated"]["pack_grams"] / 1000
    hk = {h["id"]: h["kg"] for h in new["makeHistory"]}
    full_lots = {l["id"]: l for l in c["lots_N"] if l["window"]}
    ratios, cut = {}, []
    tls = {"A": c["lots"], "C": c["trs"]["C"]["lots"], "none": c["lots_N"]}
    for k, lots_t in tls.items():
        for l in lots_t:
            if not l["window"] or l["product"] != "sliced":
                continue
            if len(l["makeLots"]) != 3 or l["makeLots"] != full_lots[l["id"]]["makeLots"]:
                fail(f"21: {k} {l['id']}: not cut from the same 3 make-lots in every timeline")
            ck = sum(hk[m] for m in l["makeLots"])
            r_ = l["packs"] * g_sl / ck
            if l["end"] != l["run_end"]:          # cut short by the alarm: the make-lots keep the weight of a full shift
                fl = full_lots[l["id"]]
                if not LO <= fl["packs"] * g_sl / ck <= HI:
                    fail(f"21: {k} {l['id']} (cut by the alarm): its make-lots do not match a full shift")
                cut.append((k, l["id"], round(r_, 2)))
                continue
            if not LO <= r_ <= HI:
                fail(f"21: {k} {l['id']}: {l['packs'] * g_sl:.0f} kg of packs from {n(ck)} kg of cheese = {r_:.3f}, outside {LO}..{HI}")
            ratios[(k, l["id"])] = r_
    rs = sorted(ratios.values())
    # grated lots: the bags weigh at most what the grater keeps of the offcuts of lines 3 and 4 of the same day and shift
    src_lines = A["records"]["offcut_records"]["source_lines"]
    off_share = yl["offcut_share"] / yl["packs_share"]
    gr = []
    for k, lots_t in tls.items():
        by = {(l["day"], l["shift"], l["line"]): l for l in lots_t}
        for l in lots_t:
            if not l["window"] or l["product"] != "grated":
                continue
            offc = sum(by[(l["day"], l["shift"], s_)]["packs"] * g_sl * off_share for s_ in src_lines if (l["day"], l["shift"], s_) in by)
            q = l["packs"] * g_gr / (yl["grating_keeps"] * offc)
            if q > 1.0:
                fail(f"21: {k} grated lot {l['id']}: {l['packs'] * g_gr:.0f} kg of bags from {yl['grating_keeps'] * offc:.0f} kg of usable offcuts ({q:.3f})")
            gr.append(q)
    # milk to cheese, per simulated day
    lk = []
    for d in new["days"]:
        q = d["milkL"] / d["makeKg"]
        if not MILK_LO <= q <= MILK_HI:
            fail(f"21: Day {d['day']}: {n(d['milkL'])} L of milk for {n(d['makeKg'])} kg of cheese = {q:.2f} L/kg, outside {MILK_LO}..{MILK_HI}")
        lk.append(q)
    # cheese made a day covers cheese packed a day: the make-lots behind each window day (made 42 days before) against its packs;
    # and the cheese made in the simulated days against the average day of the window
    day_q = []
    for d in range(c["first"], c["last"] + 1):
        dl = [l for l in c["lots_N"] if l["day"] == d]
        made = sum(hk[m] for l in dl for m in l["makeLots"])
        sliced = sum(l["packs"] * g_sl for l in dl if l["product"] == "sliced")
        grated = sum(l["packs"] * g_gr for l in dl if l["product"] == "grated")
        need = sliced / keep
        if abs(made / need - 1) > 0.02:
            fail(f"21: Day {d}: {n(made)} kg made for {n(round(sliced))} kg of sliced packs (needs {n(round(need))} kg)")
        if made * (1 - yl["ripening_loss"]) < sliced + grated:
            fail(f"21: Day {d}: the cheese made does not cover the packs")
        day_q.append(made / need)
    avg_make = sum(d["makeKg"] for d in new["days"]) / len(new["days"])
    avg_need = sum(sum(l["packs"] * g_sl for l in c["lots_N"] if l["day"] == d and l["product"] == "sliced") / keep
                   for d in range(c["first"], c["last"] + 1)) / (c["last"] - c["first"] + 1)
    if abs(avg_make / avg_need - 1) > 0.03:
        fail(f"21: the simulated days make {n(round(avg_make))} kg a day, the window needs {n(round(avg_need))} kg a day")
    lot = lambda i: round(ratios[("A", i)], 3) if ("A", i) in ratios else None
    med = rs[len(rs) // 2] if len(rs) % 2 else (rs[len(rs) // 2 - 1] + rs[len(rs) // 2]) / 2
    log(f"21 cheese balance: {len(rs)} full-shift sliced lots (3 timelines) packs kg / make-lot kg {rs[0]:.3f}..{rs[-1]:.3f}, median {med:.3f} (bounds {LO}..{HI}); "
        f"L263053A {lot('L263053A')}, L263051A {lot('L263051A')}; {len(cut)} lots cut by an alarm keep full-shift make-lots ({', '.join(f'{a}:{b} {r}' for a, b, r in cut)}); "
        f"{len(gr)} grated lots use {min(gr):.2f}..{max(gr):.2f} of the usable offcuts of lines 3 and 4; milk {min(lk):.2f}..{max(lk):.2f} L per kg of cheese made a day; "
        f"cheese made behind each window day {min(day_q):.3f}..{max(day_q):.3f} of the need (1 / 0.98 / 0.837 per kg of sliced packs); simulated days make {n(round(avg_make))} kg a day "
        f"for a need of {n(round(avg_need))}: OK")


def tl_trucks(new, k):
    tr = {t["id"]: t for t in new["trucks"]}
    if k != "A":
        st = new["scenarioTrucks"][k]
        for i in st["drop"]:
            tr.pop(i, None)
        for t in st["trucks"]:
            tr[t["id"]] = t
    return sorted(tr.values(), key=lambda t: (t["day"], t["depart"], t["id"]))


def run_checks_notice(c, log):
    def fail(msg):
        raise CheckFailed(msg)

    new = parse_js(c["js"])
    scs = {s_["id"]: s_ for s_ in new["scenarios"]}
    pp, ppc = c["pallet_packs"], c["ppc"]
    ROADP = {"retailer": "road_r", "wholesaler": "road_w", "manufacturer": "road_m", "export": "road_x"}
    PL = {"retailer": ["road_r", "dc", "shops", "homes"], "wholesaler": ["road_w", "wh", "outlets", "outlets_used"],
          "manufacturer": ["road_m", "cg", "cg_used"], "export": ["road_x", "importer", "export_sold"]}
    SOLDP = ["homes", "outlets_used", "cg_used", "export_sold"]

    def pal_rule(t):
        out = []
        for li, p in t["lots"]:
            while p > 0:
                q = min(p, pp)
                out.append((li, q))
                p -= q
        return out

    # 19: pallet numbers
    ntr = 0
    for k in ("A", "C", "none"):
        trs = [t for t in tl_trucks(new, k) if t["day"] >= c["vis0"]]
        rngs = []
        for t in trs:
            if "pal0" not in t or len(pal_rule(t)) != t["pallets"]:
                fail(f"19: timeline {k} truck {t['id']}: pal0 missing or the pallet rule differs from truck.pallets")
            rngs.append((t["pal0"], t["pal0"] + t["pallets"] - 1, t["id"]))
            ntr += 1
        rngs.sort()
        for a_, b_ in zip(rngs, rngs[1:]):
            if b_[0] <= a_[1]:
                fail(f"19: timeline {k}: pallet numbers of trucks {a_[2]} and {b_[2]} overlap")
        if k == "A":
            order = sorted(trs, key=lambda t: (t["loadStart"], t["id"]))
            if order[0]["pal0"] != c["A"]["notice"]["pallet_number_start"] or any(
                    b["pal0"] != a["pal0"] + a["pallets"] for a, b in zip(order, order[1:])):
                fail("19: alarm A pallet numbers are not consecutive in loading order from the start number")
    log(f"19 pallets: {ntr} truck records in 3 timelines, the pallet rule (one lot per pallet) reproduces truck.pallets for every truck, numbers unique per timeline and "
        f"consecutive per truck (alarm A: from P{c['A']['notice']['pallet_number_start']} in loading order); the mixed-pallet rule would differ for {c['mixed_diff']} trucks of A and is not used: OK")

    # 17: the notice
    lid = {l["id"]: i for i, l in enumerate(new["lots"])}
    for sid in ("A", "C"):
        s_ = scs[sid]
        nt = s_["notice"]
        trs = [t for t in tl_trucks(new, s_["timeline"]) if t["day"] >= c["vis0"]]
        ev = tl_events(new, s_["timeline"])
        if len(nt["versions"]) != len(s_["scopes"]):
            fail(f"17: {sid}: one version per scope")
        if any(len(x["text"]) >= 160 for x in nt["steps"]) or [x["t"] for x in nt["steps"]] != sorted(x["t"] for x in nt["steps"]):
            fail(f"17: {sid}: steps")
        prev = []
        for k, v in enumerate(nt["versions"]):
            sc_ = s_["scopes"][k]
            T = v["signT"]
            want = [i for i, g in sc_["groups"].items() if g["g"] in ("affected", "uncertain", "suspect")]
            if sorted(v["lots"]) != sorted(want) or v["signT"] != sc_["signT"]:
                fail(f"17: {sid} v{k + 1}: lots")
            starts = [new["lots"][lid[i]]["start"] for i in v["lots"]]
            if starts != sorted(starts):
                fail(f"17: {sid} v{k + 1}: lots not by packing start")
            if v["released"] != [i for i in prev if i not in set(v["lots"])]:
                fail(f"17: {sid} v{k + 1}: released")
            S = {lid[i] for i in v["lots"]}
            ms = [m for m in ev if m[3] in S]
            st = state(ms, T)
            o = v["own"]
            if o["made"] != o["withUs"] + sum(o["left"].values()) or o["made"] != sum(x["packs"] for x in v["lotLines"].values()):
                fail(f"17: {sid} v{k + 1}: own.made != withUs + sum(left) or != sum of lotLines")
            if o["withUs"] != st["cold"] + st["cold_held"] or sorted(v["lotLines"]) != sorted(v["lots"]):
                fail(f"17: {sid} v{k + 1}: withUs or lotLines")
            ch2k = {"retailer": "retailer", "wholesaler": "wholesaler", "manufacturer": "manufacturer", "export": "importer"}
            for ch, kk in ch2k.items():
                if o["left"][kk] != sum(st[p] for p in PL[ch]):
                    fail(f"17: {sid} v{k + 1}: left.{kk}")
            tot = 0
            for x in v["customers"]:
                fold = sum(amt(m, T) for m in ms if m[2] == "loaded" and m[5] == ROADP[x["channel"]])
                tk = [t for t in trs if t["channel"] == x["channel"] and t["depart"] <= T and any(li in S for li, _ in t["lots"])]
                pk = sum(p for t in tk for li, p in t["lots"] if li in S)
                if x["packs"] != fold or x["packs"] != pk or [t["id"] for t in tk] != x["trucks"] != [] or x["deliveries"] != len(tk):
                    fail(f"17: {sid} v{k + 1} {x['name']}: packs differ from the fold of loaded moves or the sum over its trucks")
                if x["cases"] * ppc != x["packs"] or x["pallets"] != sum(1 for t in tk for li, _ in pal_rule(t) if li in S):
                    fail(f"17: {sid} v{k + 1} {x['name']}: cases or pallets")
                onr = [t for t in tk if t["arrive"] > T]
                if x["onRoad"] != {"trucks": len(onr), "packs": sum(p for t in onr for li, p in t["lots"] if li in S)} \
                        or x["firstArrive"] != min(t["arrive"] for t in tk) or x["lastArrive"] != max(t["arrive"] for t in tk) \
                        or x["lots"] != len({li for t in tk for li, _ in t["lots"] if li in S}):
                    fail(f"17: {sid} v{k + 1} {x['name']}: arrivals, onRoad or lots")
                tot += x["packs"]
            if tot != sum(o["left"].values()):
                fail(f"17: {sid} v{k + 1}: customers do not add up to what left")
            prev = v["lots"]
        ck = s_["clock"]["recalled"]["tSign"]
        v = nt["versions"][-1]
        if sid in ("A", "C"):
            rec = [i for i, g in s_["groups"].items() if g["g"] != "clear"]
            if sorted(v["lots"]) != sorted(rec) or v["own"]["withUs"] != ck["at_dairy"]["packs"] or \
                    sum(v["own"]["left"].values()) != sum(ck[k]["packs"] for k in ("on_trucks", "customer_store", "shops", "sold")):
                fail(f"17: {sid} final version differs from the recall clock at tSign")
    for sid, s_ in scs.items():
        if any(len(x["text"]) >= 160 for x in s_["notice"]["steps"]) or not s_["notice"]["today72"]:
            fail(f"17: {sid}: notice text")
    for x in scs["C"]["notice"]["steps"]:
        if x["text"].lower().startswith(x["title"].lower().rstrip(".")):
            fail(f"17: C step text repeats its title: {x['title']} / {x['text']}")
    # C has two scope versions, so: first notice, stop and hold, new swabs, swab result, then update + customer lists per version, the public once
    want_c = [("Food authority", "First notice at once"), ("Our own plant", "Stop and hold"), ("The contract lab", "New swabs"),
              ("The contract lab", "Swab result"), ("Food authority", "Update, version 1"), ("Each named customer", "Customer lists, version 1"),
              ("Food authority", "Update, version 2"), ("Each named customer", "Customer lists, version 2"), ("The public", "Notice to shoppers")]
    got_c = [(x["to"], x["title"]) for x in scs["C"]["notice"]["steps"]]
    if sorted(got_c) != sorted(want_c) or len(scs["C"]["notice"]["versions"]) != 2:
        fail("17: C notice does not have the expected steps (nine steps, two versions): " + str(got_c))
    if [x["t"] for x in scs["C"]["notice"]["steps"] if x["to"] == "The contract lab"] != [c["alarm"], c["C_swab_T"]]:
        fail("17: C notice: the laboratory steps are not at the alarm and at the swab result")
    c0 = scs["C"]["notice"]["steps"][0]
    if c0["to"] != "Food authority" or c["C_named"] not in c0["text"] or "contract lab" not in c0["text"]:
        fail("17: C first notice does not say that a finished pack of the lot tested positive at the contract lab")
    log("17 notice: A (1 version), C (2 versions, nine steps, no text repeats its title): own.made == withUs + sum(left) == sum of lotLines; each customer's packs == the fold of loaded moves by the signature == sum over its trucks; "
        "pallets by the pallet rule; customers add up to what left; the final version of A and C == the recalled lots, withUs and left match the recall clock at tSign: OK")

    # 20: held and released stock (alarms A and C). A: released when the new swabs are back (48 hours after the alarm, plus 35 minutes), not at its signature.
    for sid in ("A", "C"):
        s_ = scs[sid]
        ev = tl_events(new, s_["timeline"])
        trs = {t["id"]: t for t in tl_trucks(new, s_["timeline"])}
        by = {}
        for m in ev:
            by.setdefault(m[3], []).append(m)
        signF = s_["signT"]
        if sid == "A":
            rm_ = [m_ for m_ in s_["markers"] if m_["type"] == "lots_released"]
            sw_ = [m_ for m_ in s_["markers"] if m_["type"] == "swab_result_negative"]
            if len(rm_) != 1 or len(sw_) != 1 or len(s_["scopes"]) != 1:
                fail("20: A: one swab result marker, one release marker and one scope are expected")
            if sw_[0]["t"] != s_["alarmT"] + c["sc"]["confirm_swab_result_hours"] * 60 or rm_[0]["t"] != sw_[0]["t"] + (s_["signT"] - s_["alarmT"]):
                fail("20: A: the swabs come back confirm_swab_result_hours after the alarm; the release follows by 35 minutes")
            if rm_[0]["t"] <= s_["signT"]:
                fail("20: A: the held lots must not be released at the signature")
            signF = rm_[0]["t"]
        day_sign = signF // 1440
        nh = nr = 0
        for lid_, hs in s_["held"].items():
            ms = by[lid[lid_]]
            sh = [m for m in ms if m[2] == "stock_held"]
            if len(sh) != 1 or sh[0][0] != s_["alarmT"] or sh[0][4] != "cold" or sh[0][5] != "cold_held":
                fail(f"20: {sid} {lid_}: the hold at the alarm")
            rl = [m for m in ms if m[2] == "released"]
            ld = [m for m in ms if m[2] == "loaded"]
            if hs == "released":
                nr += 1
                if len(rl) != 1 or rl[0][0] != signF or not ld or any(m[0] <= signF for m in ld)                         or any(trs[m[7]]["loadStart"] // 1440 != day_sign + 1 for m in ld)                         or s_["groups"][lid_]["g"] != "clear":
                    fail(f"20: {sid} {lid_}: a released lot must be released at the final signature and ship the next morning")
            else:
                nh += 1
                if rl or ld or s_["groups"][lid_]["g"] == "clear":
                    fail(f"20: {sid} {lid_}: a lot that stays held is released or shipped, or is clear")
        out_ = [m for m in ev if m[2] == "stock_held"]
        if len(out_) != len(s_["held"]):
            fail(f"20: {sid}: stock_held moves differ from the held list")
        sl_ = s_["scopes"][0]["held"]
        if {k: "held" for k in s_["held"]} != sl_:
            fail(f"20: {sid}: the first scope must hold every held lot")
        if sid == "A" and any(g_["g"] != "clear" for i_, g_ in s_["groups"].items() if s_["held"].get(i_) == "released"):
            fail("20: A: a released lot must be clear")
        if sid == "C":
            # version 11: lots that the first scope (the records) clears are still held at the alarm and released at the second signature
            g1_ = s_["scopes"][0]["groups"]
            ch_ = [i_ for i_, hs_ in s_["held"].items() if g1_[i_]["g"] == "clear"]
            if not ch_ or any(s_["held"][i_] != "released" or s_["groups"][i_]["g"] != "clear" for i_ in ch_):
                fail("20: C: lots that the first scope clears must be held at the alarm and released at the second signature")
            if any(g1_[i_]["g"] != "clear" and s_["groups"][i_]["g"] == "clear" for i_ in g1_):
                fail("20: C: a lot of the first scope is clear in the second scope")
            if any(not any(e_["text"].startswith("Held in our cold store since the alarm") for e_ in g1_[i_]["evidence"]) for i_ in ch_):
                fail("20: C: a held lot that the first scope clears must say in its evidence that it is held")
            log(f"20 C: {len(ch_)} lots clear by the records in the first scope are held at the alarm and released at the second signature: OK")
        log(f"20 held stock {sid}: {len(s_['held'])} lots in our cold store at the alarm, all held at the alarm and held in the first scope; {nr} released at "
            f"(Day {signF // 1440 + c['first']} {mm2hm(signF % 1440)}) and loaded only the next morning, {nh} stay held (none shipped): OK")


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--check", action="store_true", help="also compare a second, separate process byte for byte")
    ap.add_argument("--out", default=None, help="output .js (default deck/data/sim-events.js)")
    ap.add_argument("--docs-suffix", default="", help="suffix of the two generated documents, e.g. -next")
    ap.add_argument("--digest", action="store_true", help=argparse.SUPPRESS)
    argv = sys.argv[1:]
    for i, tok in enumerate(argv):  # allow "--docs-suffix -next" (a value that starts with a dash)
        if tok == "--docs-suffix" and i + 1 < len(argv):
            argv[i:i + 2] = ["--docs-suffix=" + argv[i + 1]]
            break
    a = ap.parse_args(argv)
    A = json.loads(A_JSON.read_text(encoding="utf-8"))
    seed = A["seed"] if a.seed is None else a.seed
    out_js = OUT_JS
    if a.out:
        out_js = Path(a.out)
        if not out_js.is_absolute():
            out_js = ROOT / out_js
    out_md = ROOT / "docs" / f"sim-assumptions{a.docs_suffix}.md"
    out_data = HERE / f"DATA{a.docs_suffix}.md"
    for p in (out_js, out_md, out_data):
        if re.search(r"-v\d+\.", p.name):
            print(f"refusing to write a versioned reference file: {p}", file=sys.stderr)
            sys.exit(2)
    OUT_NAME[0] = out_js.name

    def log(s):
        print(s)

    c = build(A, seed)
    digest = hashlib.sha256((c["js"] + "\0" + c["md"] + "\0" + c["data_md"]).encode("utf-8")).hexdigest()
    if a.digest:
        print(digest)
        return
    try:
        run_checks(c, log)
        run_checks_v3(c, log)
        run_checks_v6(c, log)
        run_checks_notice(c, log)
        run_checks_balance(c, log)
        c2 = build(A, seed)
        if (c2["js"], c2["md"], c2["data_md"]) != (c["js"], c["md"], c["data_md"]):
            raise CheckFailed("8: two runs gave different output")
        msg = "8 determinism: two in-process runs are byte-identical"
        if a.check:
            cmd = [sys.executable, str(Path(__file__).resolve()), "--seed", str(seed), "--digest", "--out", str(out_js),
                   "--docs-suffix=" + a.docs_suffix]
            env = dict(os.environ)
            env["PYTHONHASHSEED"] = "random"
            r = subprocess.run(cmd, capture_output=True, text=True, env=env)
            if r.returncode != 0 or r.stdout.strip() != digest:
                raise CheckFailed("8: a separate process gave different output: " + (r.stderr or r.stdout)[-200:])
            msg += " and a separate process (own hash seed) gives the same digest"
        log(msg + f": OK (sha256 {digest[:16]})")
    except CheckFailed as e:
        print("CHECK FAILED: " + str(e), file=sys.stderr)
        sys.exit(1)
    for p, key in ((out_js, "js"), (out_md, "md"), (out_data, "data_md")):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(c[key].encode("utf-8"))
        print(f"wrote {p} ({p.stat().st_size:,} bytes)")
    print(f"lots: {len(c['lots'])}, moves: {len(c['moves'])} (all {len(c['all_moves'])}), trucks: {len(c['trucks'])}, "
          f"tankers: {len(c['tankers'])}, make-lots: {len(c['make_lots'])}, seed: {seed}")
    print_report(c)


def print_report(c):
    for s_ in c["scen"]:
        for k, v in enumerate(s_["notice"]["versions"], 1):
            print(f"notice {s_['id']} v{k}: {len(v['lots'])} lots, released {len(v['released'])}, made {n(v['own']['made'])}, withUs {n(v['own']['withUs'])}, "
                  "left " + ", ".join(f"{a} {n(b)}" for a, b in v["own"]["left"].items()))
            for x in v["customers"]:
                print(f"   {x['name']}: lots {x['lots']}, pallets {x['pallets']}, cases {n(x['cases'])}, packs {n(x['packs'])}, deliveries {x['deliveries']}, "
                      f"onRoad {x['onRoad']['trucks']} trucks / {n(x['onRoad']['packs'])} packs")
    print(f"pallet rule: one lot per pallet; mixed-pallet rule would differ for {c['mixed_diff']} of {sum(1 for t in c['trucks'] if t['day'] >= c['vis0'])} trucks")


if __name__ == "__main__":
    main()
