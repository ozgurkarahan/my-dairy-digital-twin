# Alarm figures for the Denmark map, taken from the plant simulator's data (deck/data/sim-events.js).
#
# Writes deck/data/map-alarms.js: for each prepared alarm, and for each version of its list of lots,
# how many trucks and pallets of the listed lots went to each place on the map, and how many are still on the road.
# Nothing is invented here except one thing: the simulator has ONE export customer, and the map has FOUR ways
# out of Denmark, so export trucks are spread over the four exits in turn (by truck number).
#
# Run from the repository root:  python deck/sim/gen_map_alarms.py
import json, math, os

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")
t = open(os.path.join(DATA, "sim-events.js"), encoding="utf-8").read()
sim = json.loads(t[t.index("{"):t.rindex("}") + 1])
EXITS = ["x_uk", "x_de", "x_se", "x_gulf"]
PACKS_PER_PALLET = 1200


def timeline(name):
    """Truck list and lot ids of one timeline (A is the base list)."""
    trucks = {x["id"]: x for x in sim["trucks"]}
    lot_id = {i: l["id"] for i, l in enumerate(sim["lots"])}
    st = (sim.get("scenarioTrucks") or {}).get(name)
    if st:
        for d in st["drop"]:
            trucks.pop(d, None)
        for x in st["trucks"]:
            trucks[x["id"]] = x
    sl = (sim.get("scenarioLots") or {}).get(name)
    if sl:
        for k, rec in sl.items():
            if rec and "id" in rec:
                lot_id[int(k)] = rec["id"]
    return trucks, lot_id


# one exit per export truck, the same in every timeline
all_export = set(x["id"] for x in sim["trucks"] if x["dest"] == "importer")
for name in ("C", "none"):
    st = (sim.get("scenarioTrucks") or {}).get(name)
    if st:
        all_export |= set(x["id"] for x in st["trucks"] if x["dest"] == "importer")


def truck_key(i):
    a = i.split("-")          # TR-297-1 -> (297, 1)
    return (int(a[1]), int(a[2]))


exit_of = {tid: EXITS[n % 4] for n, tid in enumerate(sorted(all_export, key=truck_key))}


def by_place(trucks, lot_id, lots, sign_t, only=None):
    """Trucks and pallets of the given lots, per place, for trucks loaded by sign_t."""
    out = {}
    for tid, x in trucks.items():
        if x["depart"] > sign_t or (only is not None and tid not in only):
            continue
        pal = sum(math.ceil(p / PACKS_PER_PALLET) for i, p in x["lots"] if lot_id[i] in lots)
        if pal == 0:
            continue
        place = exit_of[tid] if x["dest"] == "importer" else x["dest"]
        o = out.setdefault(place, {"trucks": 0, "pallets": 0, "onRoadTrucks": 0, "onRoadPallets": 0})
        o["trucks"] += 1
        o["pallets"] += pal
        if x["arrive"] > sign_t:
            o["onRoadTrucks"] += 1
            o["onRoadPallets"] += pal
    return out


alarms = []
for s in sim["scenarios"]:
    trucks, lot_id = timeline(s.get("timeline", "A"))
    window = set(s["groups"].keys())
    versions = []
    for i, v in enumerate(s["notice"]["versions"]):
        lots = set(v["lots"])
        only = set(tid for c in v["customers"] for tid in c["trucks"])
        bp = by_place(trucks, lot_id, lots, v["signT"], only)
        # check against the simulator's own customer lists
        for c in v["customers"]:
            mine = sum(o["pallets"] for k, o in bp.items() if ((k in EXITS) if c["id"] == "importer" else (k == c["id"])))
            assert mine == c["pallets"], (s["id"], i, c["id"], mine, c["pallets"])
        cnt = s["scopes"][i]["counts"]
        n = {k: cnt[k]["lots"] for k in ("affected", "uncertain", "suspect") if k in cnt and isinstance(cnt[k], dict) and "lots" in cnt[k]}
        versions.append({
            "signT": v["signT"],
            "lots": {"listed": len(lots), "affected": n.get("affected", 0), "uncertain": n.get("uncertain", 0),
                     "suspect": n.get("suspect", 0), "released": len(v["released"])},
            "withUsPacks": v["own"].get("withUs", 0) if v["own"].get("unit") != "kg" else 0,
            "byPlace": bp,
        })
    first_sign = s["notice"]["versions"][0]["signT"]
    a = {
        "id": s["id"], "title": s["title"], "door": s["door"], "alarmT": s["alarmT"], "alarm72T": s["alarm72T"],
        "afterAlarm": s["afterAlarm"], "windowLots": len(window), "versions": versions,
        # "without the solution": no list for 72 hours, so every lot of the window is suspect
        "blanket": {"lots": len(window), "byPlace": by_place(trucks, lot_id, window, first_sign)},
    }
    alarms.append(a)
    print(s["id"], "|", s["title"])
    for v in versions:
        print("   list signed at", v["signT"], v["lots"], "| pallets", sum(o["pallets"] for o in v["byPlace"].values()),
              "trucks", sum(o["trucks"] for o in v["byPlace"].values()),
              "| on the road", sum(o["onRoadPallets"] for o in v["byPlace"].values()), "pallets | places", sorted(v["byPlace"]))
    print("   without the solution:", a["blanket"]["lots"], "lots, pallets", sum(o["pallets"] for o in a["blanket"]["byPlace"].values()),
          "trucks", sum(o["trucks"] for o in a["blanket"]["byPlace"].values()))

doc = {
    "note": "Alarm figures for the Denmark map, from the plant simulator's data. Synthetic. Export trucks are spread over four exits in turn: a map assumption.",
    "simVersion": sim["meta"]["version"],
    "exitOf": exit_of,
    "alarms": alarms,
}
path = os.path.join(DATA, "map-alarms.js")
with open(path, "w", encoding="utf-8") as fo:
    fo.write("/* Alarm figures for the Denmark map. Generated by deck/sim/gen_map_alarms.py from sim-events.js. */\n")
    fo.write("window.MAP_ALARMS = " + json.dumps(doc, separators=(",", ":"), ensure_ascii=False) + ";\n")
print("simulator version", sim["meta"]["version"], "| written", os.path.getsize(path) // 1024, "KB")
