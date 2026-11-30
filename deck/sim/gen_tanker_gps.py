# Simulated GPS and temperature data for the milk tankers of the Denmark map.
#
# Reads the tanker runs of the plant simulator (deck/data/sim-events.js), the real places
# (deck/data/geo-places.js) and the real road sections (deck/sim/geo-legs.json), and writes
#   deck/data/tanker-gps.js          every run as a track of position reports
#   deck/data/tanker-gps-sample.csv  one run as a plain table, to show what the feed looks like
#
# What is taken from the simulator: tanker number, round, farms visited, litres, arrival time at the dairy.
# What is invented here (seeded, repeatable): order of the farms, driving and pumping times, departure time,
# litres per farm, milk temperature, sample numbers. Everything is synthetic.
#
# Run from the repository root:  python deck/sim/gen_tanker_gps.py
import json, math, os, random, itertools, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")
SEED = 12
import sys
sys.path.insert(0, HERE)
from real_roads import TRUCK_FACTOR, PUMP_L_PER_MIN, HOOKUP_MIN, leg, best_order   # the same road times as the simulator
PING_MIN = 1.5            # a position report at least this often while driving
STOP_PING_MIN = 5         # and this often while standing at a farm
WARMING_C_PER_HOUR = 0.12 # an insulated tank warms slowly on the road


def load_js(path):
    t = open(path, encoding="utf-8").read()
    return json.loads(t[t.index("{"):t.rindex("}") + 1])


sim = load_js(os.path.join(DATA, "sim-events.js"))
geo = load_js(os.path.join(DATA, "geo-places.js"))
P = {p["id"]: p for p in geo["places"]}
rnd = random.Random(SEED)
DAY0 = datetime.date.fromisoformat(sim["meta"]["day0_date"])
FIRST_DAY = sim["meta"]["firstDay"]
T_END = sim["meta"]["tEnd"]


def hav(p, q):
    r = 6371.0
    a = math.radians(q[1] - p[1])
    b = math.radians(q[0] - p[0])
    h = math.sin(a / 2) ** 2 + math.cos(math.radians(p[1])) * math.cos(math.radians(q[1])) * math.sin(b / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


farm_temp = {p["id"]: round(3.3 + rnd.random() * 0.9, 2) for p in geo["places"] if p["type"] == "farm"}
farm_size = {p["id"]: 0.8 + rnd.random() * 0.5 for p in geo["places"] if p["type"] == "farm"}


def clock(t):
    day = math.floor(t / 1440) + FIRST_DAY
    m = t - (day - FIRST_DAY) * 1440
    s = int(round(m * 60))
    return day, "%02d:%02d:%02d" % (s // 3600 % 24, s // 60 % 60, s % 60)


runs = []
for r in sorted(sim["tankers"], key=lambda x: x["arrive"]):
    if r["arrive"] < 0 or r["arrive"] > T_END:
        continue
    farms = r["farms"]
    best = best_order(farms)
    w = [farm_size[f] * (0.9 + 0.2 * rnd.random()) for f in best]
    lit = [int(round(r["litres"] * x / sum(w) / 10) * 10) for x in w]
    lit[-1] = r["litres"] - sum(lit[:-1])
    # build the run forward from minute 0, then shift it so that it ends at the simulator's arrival time
    t = 0.0
    pings = []   # [minute, lon, lat, km/h, temperature or None]
    stops = []
    on_board, temp = 0, None
    km_total = 0.0
    seq = ("dairy",) + best + ("dairy",)
    for i in range(len(seq) - 1):
        g, line = leg(seq[i], seq[i + 1])
        drive = g["car_min"] * TRUCK_FACTOR
        cum = [0.0]
        for a, b in zip(line, line[1:]):
            cum.append(cum[-1] + hav(a, b))
        tot = cum[-1] or 1e-9
        kmh = g["km"] / (drive / 60)
        marks = sorted(set([c / tot for c in cum] + [k * PING_MIN / drive for k in range(1, int(drive / PING_MIN) + 1)]))
        last = -1
        for f in marks:
            if f > 1:
                break
            tt = t + f * drive
            if tt - last < 0.25 and f not in (0.0, 1.0):
                continue
            d = f * tot
            j = max(k for k in range(len(cum)) if cum[k] <= d + 1e-12)
            if j >= len(line) - 1:
                x, y = line[-1]
            else:
                u = (d - cum[j]) / ((cum[j + 1] - cum[j]) or 1e-9)
                x = line[j][0] + (line[j + 1][0] - line[j][0]) * u
                y = line[j][1] + (line[j + 1][1] - line[j][1]) * u
            v = 0 if f in (0.0, 1.0) else max(8, kmh * (0.9 + 0.2 * rnd.random()))
            tc = None if temp is None else temp + WARMING_C_PER_HOUR * (tt - temp_t) / 60
            pings.append([tt, x, y, v, tc])
            last = tt
        t += drive
        km_total += g["km"]
        if temp is not None:
            temp = temp + WARMING_C_PER_HOUR * (t - temp_t) / 60
            temp_t = t
        if seq[i + 1] != "dairy":
            f_id = seq[i + 1]
            n = len(stops)
            stay = HOOKUP_MIN + lit[n] / PUMP_L_PER_MIN
            milk = farm_temp[f_id] + (rnd.random() - 0.5) * 0.5
            new_temp = milk if temp is None else (temp * on_board + milk * lit[n]) / (on_board + lit[n])
            k = 1
            while k * STOP_PING_MIN < stay:
                frac = min(1.0, max(0.0, (k * STOP_PING_MIN - HOOKUP_MIN) / (stay - HOOKUP_MIN)))
                part = lit[n] * frac
                tc = temp if part == 0 else (milk if temp is None else (temp * on_board + milk * part) / (on_board + part))
                pings.append([t + k * STOP_PING_MIN, P[f_id]["lon"], P[f_id]["lat"], 0, tc])
                k += 1
            stops.append({"farm": f_id, "arr": t, "dep": t + stay, "litres": lit[n], "temp": round(milk, 1)})
            on_board += lit[n]
            temp, temp_t = new_temp, t + stay
            t += stay
    shift = r["arrive"] - t
    for p in pings:
        p[0] += shift
    day_arr = clock(r["arrive"])[0]
    date = DAY0 + datetime.timedelta(days=day_arr)
    for n, s in enumerate(stops):
        s["arr"] = round(s["arr"] + shift, 2)
        s["dep"] = round(s["dep"] + shift, 2)
        s["sample"] = "S%s-%s-%d" % (date.strftime("%y%m%d"), r["id"][2:], n + 1)
    runs.append({"id": r["id"], "day": r["day"], "run": r["run"], "route": r["route"], "bay": r["bay"],
                 "depart": round(shift, 2), "arrive": r["arrive"], "litres": r["litres"], "km": round(km_total, 1),
                 "arriveTemp": round(pings[-1][4], 1), "stops": stops, "_p": pings})

# ---------- checks ----------
overlaps = 0
by_tanker = {}
for r in runs:
    by_tanker.setdefault(r["id"], []).append(r)
unload = {(x["id"], x["day"], x["run"]): x["unloadEnd"] for x in sim["tankers"]}
for tid, rs in by_tanker.items():
    rs.sort(key=lambda x: x["depart"])
    for a, b in zip(rs, rs[1:]):
        if b["depart"] < unload[(a["id"], a["day"], a["run"])]:
            # On real roads this round takes longer than the plant simulator's schedule allows:
            # the tanker would have to leave before it has finished unloading its previous load.
            b["clash"] = True
            overlaps += 1
n_pings = sum(len(r["_p"]) for r in runs)
print("runs", len(runs), "| position reports", n_pings)
print("same tanker out twice at once:", overlaps)
sim_dep = {(x["id"], x["day"], x["run"]): x["depart"] for x in sim["tankers"]}
print("largest gap between the simulator's departure minute and the GPS track's start: %.1f minutes"
      % max(abs(r["depart"] - sim_dep[(r["id"], r["day"], r["run"])]) for r in runs))
print("km per run min/max:", min(r["km"] for r in runs), max(r["km"] for r in runs))
print("minutes per run min/max:", round(min(r["arrive"] - r["depart"] for r in runs)), round(max(r["arrive"] - r["depart"] for r in runs)))
print("top speed reported:", round(max(p[3] for r in runs for p in r["_p"])), "km/h")
print("tank temperature on arrival min/max:", min(r["arriveTemp"] for r in runs), max(r["arriveTemp"] for r in runs))
print("earliest departure hour:", min(clock(r["depart"])[1] for r in runs), "| first departure minute:", min(r["depart"] for r in runs))
assert all(sum(s["litres"] for s in r["stops"]) == r["litres"] for r in runs)

# ---------- one run as a plain table ----------
ex = next(r for r in runs if r["route"] == "west" and r["day"] == 0 and len(r["stops"]) == 3)
with open(os.path.join(DATA, "tanker-gps-sample.csv"), "w", encoding="utf-8", newline="") as fo:
    fo.write("tanker,day,time,latitude,longitude,speed_kmh,tank_temp_c,litres_on_board,event\n")
    prev_ev = None
    for p in ex["_p"]:
        day, hms = clock(p[0])
        ob = sum(s["litres"] for s in ex["stops"] if s["dep"] <= p[0] + 1e-6)
        ev = ""
        if p is ex["_p"][0]:
            ev = "left the dairy"
        elif p is ex["_p"][-1]:
            ev = "arrived at the dairy"
        else:
            for s in ex["stops"]:
                if abs(p[0] - s["arr"]) < 0.02:
                    ev = "arrived at farm " + s["farm"]
                elif abs(p[0] - s["dep"]) < 0.02:
                    ev = "left farm %s with %d L at %.1f C, sample %s" % (s["farm"], s["litres"], s["temp"], s["sample"])
                elif s["arr"] < p[0] < s["dep"]:
                    ev = "pumping at farm " + s["farm"]
        if ev == prev_ev and ev.startswith(("arrived", "left")):
            continue
        prev_ev = ev
        fo.write("%s,%d,%s,%.5f,%.5f,%d,%s,%d,%s\n" % (ex["id"], day, hms, p[2], p[1], round(p[3]),
                                                     "" if p[4] is None else "%.1f" % p[4], ob, ev))
print("sample table:", ex["id"], "day", ex["day"], "run", ex["run"], "reports", len(ex["_p"]))

# ---------- compact file for the map ----------
out = []
for r in runs:
    p = r.pop("_p")
    t0 = p[0][0]
    T, X, Y, V, C = [], [], [], [], []
    px = py = 0
    for q in p:
        xi, yi = int(round(q[1] * 1e5)), int(round(q[2] * 1e5))
        T.append(int(round((q[0] - t0) * 60)))
        X.append(xi - px)
        Y.append(yi - py)
        px, py = xi, yi
        V.append(int(round(q[3])))
        C.append(-1 if q[4] is None else int(round(q[4] * 10)))
    r.update({"t": T, "x": X, "y": Y, "v": V, "c": C})
    out.append(r)
doc = {
    "note": "Simulated position reports of the milk tankers. Synthetic data. Generated by deck/sim/gen_tanker_gps.py from the plant simulator's tanker runs and real road sections.",
    "fields": "per run: depart and arrive in simulator minutes (0 = Day -7 00:00); t = seconds since depart; x, y = longitude and latitude x 100000, first value absolute then differences; v = km/h; c = tank temperature x 10, -1 = tank empty",
    "assumptions": {"truckFactor": TRUCK_FACTOR, "pumpLitresPerMinute": PUMP_L_PER_MIN, "hookupMinutes": HOOKUP_MIN,
                    "reportEveryMinutes": PING_MIN, "warmingCPerHour": WARMING_C_PER_HOUR, "seed": SEED},
    "meta": {"day0": sim["meta"]["day0_date"], "firstDay": FIRST_DAY, "tEnd": T_END},
    "trucks": [{"id": x["id"], "depart": x["depart"], "arrive": x["arrive"], "dest": x["dest"], "pallets": x["pallets"]}
               for x in sim["trucks"] if x["depart"] >= 0],
    "runs": out,
}
path = os.path.join(DATA, "tanker-gps.js")
with open(path, "w", encoding="utf-8") as fo:
    fo.write("/* Simulated tanker GPS and temperature data. Synthetic. See deck/sim/gen_tanker_gps.py. */\n")
    fo.write("window.TANKER_GPS = " + json.dumps(doc, separators=(",", ":")) + ";\n")
print("written", os.path.getsize(path) // 1024, "KB")
