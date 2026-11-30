# Lab, courier, cleaning and info-card data for the Denmark map, from the records database and the simulator's data.
#
# Writes deck/data/map-info.js (window.MAPINFO): the contract laboratory, the chilled sample runs dairy -> lab,
# the lab reports as they reach the dairy, the farm milk samples of each tanker run, the cleaning sheets
# (slicers, grater, vats), the tanker washes and the figures for the click-to-open info cards.
#
# Read (never written): deck/data/sim-events.js (SIM), tanker-gps.js (TANKER_GPS), geo-places.js (GEO),
# map-alarms.js (MAP_ALARMS, only to check the exit split), deck/data/records/records.sqlite (alarm A world,
# opened read-only), deck/sim/map_info_assumptions.json (the values invented here).
#
# Time: every time is an integer minute since Day -7 00:00 (SIM.meta.day0_date minus 7 days, 2026-10-25T00:00).
# The database stores ISO local text 'YYYY-MM-DDTHH:MM' (plant wall clock, no clock change), so
#   minute = (date - 2026-10-25) in days * 1440 + hour * 60 + minute.
# The mapping is checked against the simulator: every tanker run of the window has the same arrive and unload-end
# minute in mc_tanker_runs and in SIM.tankers, and lab report 26-01159 v1 lands on the alarm marker.
#
# Invented here (flagged in the output with "invented": true): the lab place, the drive time, the report channel,
# the tanker washes and the farm sizes. Since records part 2 (15 Nov 2026) the milk intake test, the farm sample bottles,
# the lab receipt and every cleaning sheet (deep, daily full, short, with their steps) are read from the records.
#
# Run from the repository root:  python deck/sim/gen_map_info.py          (writes the file)
#                                python deck/sim/gen_map_info.py --check  (all assertions and the summary, writes nothing)
import argparse, datetime as dt, json, os, random, sqlite3, sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")
DB = os.path.join(DATA, "records", "records.sqlite")
OUT = os.path.join(DATA, "map-info.js")
GEN = "deck/sim/gen_map_info.py"
EXITS = ["x_uk", "x_de", "x_se", "x_gulf"]          # the order used by gen_map_alarms.py
CUSTOMERS = [("dc", "retailer"), ("wh", "wholesaler"), ("cg", "manufacturer"), ("importer", "export")]

ap = argparse.ArgumentParser()
ap.add_argument("--check", action="store_true", help="run all assertions and print the summary; write nothing")
args = ap.parse_args()

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass


def load_js(name):
    """The JSON object of a 'window.X = {...};' data file (the same approach as gen_map_alarms.py)."""
    t = open(os.path.join(DATA, name), encoding="utf-8").read()
    return json.loads(t[t.index("{", t.index("window.")):t.rindex("}") + 1])


SIM = load_js("sim-events.js")
GPS = load_js("tanker-gps.js")
GEO = load_js("geo-places.js")
MAPAL = load_js("map-alarms.js")
ASM = json.load(open(os.path.join(HERE, "map_info_assumptions.json"), encoding="utf-8"))

META = SIM["meta"]
T_END = META["tEnd"]
DAY0 = dt.date.fromisoformat(META["day0_date"])
BASE = dt.datetime.combine(DAY0 - dt.timedelta(days=7), dt.time(0, 0))     # Day -7 00:00 = minute 0
FIRST_DAY = META["firstDay"]
FULL_DAYS = [d for d in range(FIRST_DAY, META["lastDay"] + 1) if (d - FIRST_DAY + 1) * 1440 <= T_END]   # whole 24 h inside [0, tEnd]
ALARM_A = next(s for s in SIM["scenarios"] if s["id"] == "A")
PRE_ALARM_DAYS = [d for d in FULL_DAYS if (d - FIRST_DAY + 1) * 1440 <= ALARM_A["alarmT"]]


def mins(iso):
    """Database ISO local text -> simulator minute."""
    return int((dt.datetime.strptime(iso, "%Y-%m-%dT%H:%M") - BASE).total_seconds() // 60)


def iso_date(day):
    return (DAY0 + dt.timedelta(days=day)).isoformat()


def hhmm_min(s):
    h, m = s.split(":")
    return int(h) * 60 + int(m)


def in_window(t):
    return t is not None and 0 <= t <= T_END


def mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else 0


def r1(x):
    return round(x, 1)


def kind_of(sample_type):
    return "swab" if sample_type == "environmental swab" else "product"


CHECKS = []      # (name, ok, detail)


def check(name, ok, detail=""):
    CHECKS.append((name, bool(ok), detail))
    if not ok:
        print("CHECK FAILED:", name, detail)
        sys.exit("gen_map_info: assertion failed: " + name)


# ---------------------------------------------------------------- database (read-only)
con = sqlite3.connect("file:" + DB.replace("\\", "/") + "?mode=ro", uri=True)
con.row_factory = sqlite3.Row
q = lambda sql, *a: con.execute(sql, a).fetchall()

samples = {r["sample_id"]: dict(r) for r in q("SELECT * FROM lims_samples")}
subs = [dict(r) for r in q("SELECT * FROM lims_submissions ORDER BY t_sent, submission_id")]
results = [dict(r) for r in q("SELECT * FROM lims_results ORDER BY t_issued, result_id")]

# time mapping check: tanker runs in the database = tanker runs in the simulator
sim_tk = {(t["id"], iso_date(t["day"]), t["run"]): t for t in SIM["tankers"]}
n_tk = 0
for r in q("SELECT * FROM mc_tanker_runs"):
    a = mins(r["t_arrive"])
    if not in_window(a):
        continue
    t = sim_tk.get((r["tanker_id"], r["run_date"], r["run_no"]))
    check("DB tanker run exists in SIM.tankers", t is not None, r["run_id"])
    check("DB tanker arrive/unload minutes = SIM.tankers", t["arrive"] == a and t["unloadEnd"] == mins(r["t_unload_end"]),
          (r["run_id"], t["arrive"], a, t["unloadEnd"], mins(r["t_unload_end"])))
    n_tk += 1
check("tanker runs compared", n_tk > 150, n_tk)

# ---------------------------------------------------------------- labs
labs = []
for L in ASM["labs"]:
    labs.append({"id": L["id"], "name": L["name"], "town": L["town"], "lat": L["lat"], "lon": L["lon"],
                 "tests": L["tests"], "provisional": L.get("provisional", True), "invented": True, "note": L.get("note", "")})

# ---------------------------------------------------------------- courier: one run per send time of lims_submissions
CA = ASM["courier"]
first_v1 = {}
for r in results:
    if r["version"] == 1:
        first_v1[r["sample_id"]] = r
runs = defaultdict(list)
for b in subs:
    t = mins(b["t_sent"]) if b["t_sent"] else None
    if t is None:      # no time in the records: the default departure on the day the sample was taken
        s = samples[b["sample_id"]]
        t = mins(s["t_taken"][:10] + "T" + CA["default_depart"])
    if in_window(t):
        runs[t].append(b)
courier = []
courier_ids = set()
for t in sorted(runs):
    bs = runs[t]
    cnt = Counter(kind_of(samples[b["sample_id"]]["sample_type"]) for b in bs)
    rec = [mins(first_v1[b["sample_id"]]["t_received"]) for b in bs if b["sample_id"] in first_v1]
    d = BASE + dt.timedelta(minutes=t)
    for b in bs:      # note: submission numbers are their own counter (SUB-26-1170 carries S-26-1183), so ids are not derived
        courier_ids.add(b["sample_id"])
    courier.append({
        "id": "CR-" + d.strftime("%y%m%d-%H%M"),
        "depart": t, "arrive": t + CA["drive_minutes"],
        "priority": "urgent" if all(b["priority"] == "urgent" for b in bs) else ("routine" if all(b["priority"] == "routine" for b in bs) else "mixed"),
        "sentHow": sorted(set(b["sent_how"] for b in bs))[0] if len(set(b["sent_how"] for b in bs)) == 1 else "mixed",
        "counts": {"swab": cnt.get("swab", 0), "product": cnt.get("product", 0)},
        "samples": [b["sample_id"] for b in bs],
        # when the lab registered the samples (lims_results.t_received of the first report version), first and last
        "labReceived": [min(rec), max(rec)] if rec else None,
    })
    # records part 2: the lab's receipt time in the records is the van's arrival
    check("lab receipt in the records = the courier van's arrival", not rec or (min(rec) == max(rec) == t + CA["drive_minutes"]),
          (courier[-1]["id"], rec[:3]))
check("every courier sample id exists in lims_samples", all(i in samples for i in courier_ids), len(courier_ids))

# ---------------------------------------------------------------- reports: lab results grouped by issue time (and corrected or not)
channel = ASM["report_channel"]["value"]
groups = defaultdict(list)
for r in results:
    t = mins(r["t_issued"])
    if in_window(t):
        groups[(t, r["version"] > 1)].append(r)
reports = []
for (t, corrected) in sorted(groups):
    rs = groups[(t, corrected)]
    pos = [r for r in rs if r["result"] == "detected" or r["listeria_spp"] == "detected"]
    kinds = Counter(kind_of(samples[r["sample_id"]]["sample_type"]) for r in rs)
    d = BASE + dt.timedelta(minutes=t)
    e = {
        "id": "RP-" + d.strftime("%y%m%d-%H%M") + ("-c" if corrected else ""),
        "t": t, "samples": len(rs), "positives": len(pos), "negatives": len(rs) - len(pos),
        "kinds": {"swab": kinds.get("swab", 0), "product": kinds.get("product", 0)},
        "organism": " | ".join(sorted(set(samples[r["sample_id"]]["organism_target"] for r in rs))),
        "stages": sorted(set(r["stage"] for r in rs)),
        "channel": channel, "channelInvented": True,
        "corrected": corrected,
        "reports": [r["result_id"] for r in rs],
    }
    if corrected:
        e["supersedes"] = [r["supersedes"] for r in rs]
    if pos:
        e["positive"] = [{"result": r["result_id"], "sample": r["sample_id"], "equipment": samples[r["sample_id"]]["equipment_id"],
                          "stage": r["stage"], "lMonocytogenes": r["result"], "listeriaSpp": r["listeria_spp"]} for r in pos]
    reports.append(e)

mk = {m["type"]: m["t"] for m in ALARM_A["markers"]}
pos_t = mk["swab_result"]
neg_t = mk["swab_result_negative"]
alarm_rep = [e for e in reports if e["t"] == pos_t and e["positives"] > 0 and not e["corrected"]]
check("alarm A positive report at the swab_result marker", len(alarm_rep) == 1 and pos_t == ALARM_A["alarmT"] == 13860,
      (pos_t, [e["id"] for e in alarm_rep]))
check("alarm A positive is the slicer 3 swab",
      any(p["equipment"] == "SL-%d" % ALARM_A["trigger"]["slicer"] for p in alarm_rep[0]["positive"]))
neg_rep = [e for e in reports if e["t"] == neg_t and not e["corrected"] and e["negatives"] > 0]
check("negative report at the swab_result_negative marker", len(neg_rep) == 1 and neg_t == 16740, (neg_t, [e["id"] for e in neg_rep]))
other_pos = [p for p in neg_rep[0].get("positive", []) if p["equipment"] != "SL-%d" % ALARM_A["trigger"]["slicer"]]
check("other hall B machines all negative at 16740", not other_pos, other_pos)
check("no positive report before the alarm", all(e["positives"] == 0 for e in reports if e["t"] < pos_t))

# ---------------------------------------------------------------- milk samples per tanker run (from TANKER_GPS)
MT = ASM["milk_intake_test"]
# records part 2: the antibiotic intake test and the farm sample bottles are in the records (mc_intake_tests, mc_farm_pickups)
abx = {r["run_id"]: dict(r) for r in q("SELECT * FROM mc_intake_tests WHERE test = 'antibiotic'")}
bottles_db = {r[0]: r[1] for r in q("SELECT run_id, COUNT(farm_sample_id) FROM mc_farm_pickups GROUP BY run_id")}
milk = []
for r in sorted(GPS["runs"], key=lambda r: (r["arrive"], r["id"])):
    run_id = "%s/%s/%d" % (r["id"], iso_date(r["day"]), r["run"])
    arr = int(round(r["arrive"]))
    s = sim_tk[(r["id"], iso_date(r["day"]), r["run"])]
    check("GPS run arrive = SIM arrive", arr == s["arrive"], run_id)
    bottles = sum(1 for st in r["stops"] if st.get("sample"))
    check("farm sample bottles of a run: tanker-gps.js = mc_farm_pickups", bottles_db.get(run_id) == bottles, (run_id, bottles, bottles_db.get(run_id)))
    a = abx.get(run_id)
    if a is None:          # a run whose test falls after the end of the data
        milk.append([run_id, r["id"], bottles, arr, arr + MT["minutes"], None])
        continue
    check("intake test from the records: arrival + %d min" % MT["minutes"], mins(a["t_tested"]) == arr + MT["minutes"], run_id)
    milk.append([run_id, r["id"], bottles, arr, mins(a["t_tested"]), a["result"]])

# ---------------------------------------------------------------- cleans
res_by_sample = defaultdict(list)
for r in results:
    res_by_sample[r["sample_id"]].append(r)
cleans = []
for c in q("SELECT * FROM cip_manual_cleans WHERE clean_type = 'deep' ORDER BY t_start, clean_id"):   # the weekly deep cleans (records part 2: the daily cleans are in the records too)
    s0, s1 = mins(c["t_start"]), mins(c["t_end"])
    if not (in_window(s0) and in_window(s1)):
        continue
    ver = sorted(sid for sid, s in samples.items() if s["linked_cleaning_id"] == c["clean_id"])
    vres = [max(res_by_sample[sid], key=lambda r: r["version"]) for sid in ver if res_by_sample[sid]]
    ok = (c["clean_type"] == "deep" and (c["pre_start_check"] or "").endswith("pass") and len(ver) == 3 and len(vres) == 3
          and all(r["result"] == "not_detected" and r["listeria_spp"] in (None, "not_detected") for r in vres))
    verified = max(mins(r["t_issued"]) for r in vres) if ok else None
    cleans.append({
        "id": c["clean_id"], "equipment": c["equipment_id"], "kind": c["clean_type"],
        "start": s0, "end": s1, "signedByRole": c["signed_by_role"],
        "preStartCheck": c["pre_start_check"], "preStartCheckT": mins(c["t_pre_start_check"]) if c["t_pre_start_check"] else None,
        "recorded": mins(c["t_recorded_end"]) if c["t_recorded_end"] else None,
        "verificationSamples": ver,
        "verificationTaken": [mins(samples[s]["t_taken"]) for s in ver],
        "verified": verified,
    })

vat_cleans = []
for c in q("SELECT * FROM cip_cycles ORDER BY t_start, cycle_id"):
    s0, s1 = mins(c["t_start"]), mins(c["t_end"])
    if in_window(s0) and in_window(s1):
        vat_cleans.append([int(c["equipment_id"].split("-")[1]), s0, s1, c["duration_min"], c["temp_c"], c["result"]])
vat_prog = sorted(set(r["programme"] for r in q("SELECT programme FROM cip_cycles")))

plant = SIM["params"]["plant"]
slicer = ALARM_A["trigger"]["slicer"]
sl3 = [c for c in cleans if c["equipment"] == "SL-%d" % slicer]
alarm_sample = alarm_rep[0]["positive"][0]["sample"]
CUT = ASM["clean_sheets"]["cut_short"]
daily_rows = [dict(r) for r in q("SELECT * FROM cip_manual_cleans WHERE clean_type IN ('daily_full', 'short') ORDER BY t_start, clean_id")]
steps_of = defaultdict(list)
for r in q("SELECT * FROM cip_clean_steps ORDER BY clean_id, step_no"):
    steps_of[r["clean_id"]].append(dict(r))
cut_rec = [c for c in daily_rows if any(not s["done"] for s in steps_of[c["clean_id"]])]
check("one clean in the records has an unsigned step, and it is the cut_short record of map_info_assumptions.json",
      len(cut_rec) == 1 and cut_rec[0]["clean_id"] == CUT["record"] and cut_rec[0]["equipment_id"] == CUT["machine"]
      and mins(cut_rec[0]["t_start"]) // 1440 + FIRST_DAY == CUT["day"], [c["clean_id"] for c in cut_rec])
clean_schedule = {
    "inRecords": True,
    "source": "cip_manual_cleans, clean_type daily_full (after the last shift) and short (between the shifts), with their steps in cip_clean_steps",
    "full": "%02d:%02d" % (22, 45), "short": plant["slicer_clean_short"], "verified": False,
    "machines": ["SL-%d" % l["slicer"] for l in plant["lines"] if l["slicer"]] + ["GR-%d" % l["line"] for l in plant["lines"] if l["product"] == "grated"],
    "note": "Every day a machine runs: a full wet clean after the last shift (not on the evening of its weekly deep clean) and a short clean "
            "between the shifts. Neither is a verified cleaning. assumptions.json still names a 05:30 full clean; the records do not hold one.",
}
story = {
    "equipment": "SL-%d" % slicer,
    "lastVerifiedClean": sl3[-1]["id"] if sl3 else None,
    "deepCleanStart": sl3[-1]["start"] if sl3 else None,
    "verified": sl3[-1]["verified"] if sl3 else None,
    "cutShortClean": {"id": cut_rec[0]["clean_id"], "start": mins(cut_rec[0]["t_start"]), "end": mins(cut_rec[0]["t_end"]),
                      "plannedMin": cut_rec[0]["planned_minutes"], "stepsNotSigned": [s["step"] for s in steps_of[cut_rec[0]["clean_id"]] if not s["done"]],
                      "verified": False, "inRecords": True},
    "alarmSwab": {"sample": alarm_sample, "taken": mins(samples[alarm_sample]["t_taken"]), "reported": pos_t},
}
check("the cut-short clean ends before the alarm swab is taken", story["cutShortClean"]["end"] < story["alarmSwab"]["taken"], story["cutShortClean"])
check("slicer 3 deep clean Day -4 22:30", story["deepCleanStart"] == (-4 - FIRST_DAY) * 1440 + 22 * 60 + 30, story["deepCleanStart"])
check("slicer 3 clean verified Day -1 08:00", story["verified"] == (-1 - FIRST_DAY) * 1440 + 8 * 60, story["verified"])

# ---------------------------------------------------------------- cleaning sheets: one time-ordered list per slicer and the grater
# Records part 2 (15 Nov 2026): every sheet is read from the records. Deep cleans from cip_manual_cleans (clean_type 'deep'), with
# their pre-start check, verification swabs, send time and report time. Daily full cleans (after the last shift) and short cleans
# (between the shifts) from cip_manual_cleans too, the steps of every clean from cip_clean_steps. The cut-short clean is the one
# record with an unsigned step: slicer 3 after the last shift of Day -1.
CSA = ASM["clean_sheets"]
sent_of = {}
for b in subs:
    sent_of[b["sample_id"]] = mins(b["t_sent"]) if b["t_sent"] else mins(samples[b["sample_id"]]["t_taken"][:10] + "T" + CA["default_depart"])
MACHINES = ["SL-%d" % l["slicer"] for l in plant["lines"] if l["slicer"]] + ["GR-%d" % l["line"] for l in plant["lines"] if l["product"] == "grated"]
line_of = {("SL-%d" % l["slicer"] if l["slicer"] else "GR-%d" % l["line"]): l["line"] for l in plant["lines"]}
hall_of = {l["line"]: l["hall"] for l in plant["lines"]}
check("five cleaning machines: four slicers and the grater", MACHINES == ["SL-1", "SL-2", "SL-3", "SL-4", "GR-5"], MACHINES)
stop_t = ALARM_A["alarmT"] if ALARM_A.get("stoppedHall") else None
role = lambda r: CSA["role_label"].get(r, r)
ticks = lambda cid: [[s["step"], 1 if s["done"] else 0] for s in steps_of[cid]]
sheets = {m: [] for m in MACHINES}
deep_rows = [dict(r) for r in q("SELECT * FROM cip_manual_cleans WHERE clean_type = 'deep' ORDER BY t_start, clean_id")]
for c in deep_rows:
    s0, s1 = mins(c["t_start"]), mins(c["t_end"])
    if not (in_window(s0) and in_window(s1)):
        continue
    ver = sorted(sid for sid, s in samples.items() if s["linked_cleaning_id"] == c["clean_id"])
    vres = [max(res_by_sample[sid], key=lambda r: r["version"]) for sid in ver if res_by_sample[sid]]
    ok = (c["pre_start_check"] or "").endswith("pass") and len(ver) == 3 and len(vres) == 3 and \
        all(r["result"] == "not_detected" and r["listeria_spp"] in (None, "not_detected") for r in vres)
    rep = max(mins(r["t_issued"]) for r in vres) if vres else None
    swabs = [{"sample": sid, "site": samples[sid]["site"], "taken": mins(samples[sid]["t_taken"]),
              "result": max(res_by_sample[sid], key=lambda r: r["version"])["result"] if res_by_sample[sid] else None} for sid in ver]
    sent = sorted(set(sent_of[sid] for sid in ver if sid in sent_of))
    chk_t = mins(c["t_pre_start_check"]) if c["t_pre_start_check"] else None
    e = {"id": c["clean_id"], "kind": "deep", "start": s0, "end": s1, "steps": ticks(c["clean_id"]), "stepsFromAssumptions": False,
         "signedByRole": role(c["signed_by_role"]),
         "preStart": {"t": chk_t, "result": "pass" if (c["pre_start_check"] or "").endswith("pass") else (c["pre_start_check"] or None),
                      "text": c["pre_start_check"]},
         "swabs": swabs, "sent": sent[0] if sent else None, "report": rep, "verified": bool(ok), "fromAssumptions": False}
    sheets[c["equipment_id"]].append(e)
    check("deep clean swabs taken after the pre-start check and before the report",
          all(chk_t <= w["taken"] < rep for w in swabs) and e["sent"] is not None and swabs[-1]["taken"] <= e["sent"] < rep, c["clean_id"])
    check("deep clean steps from the records, all signed", e["steps"] and all(s[1] for s in e["steps"]), c["clean_id"])
check("one deep clean per machine in the window", all(sum(1 for x in sheets[m] if x["kind"] == "deep") == 1 for m in MACHINES),
      {m: sum(1 for x in sheets[m] if x["kind"] == "deep") for m in MACHINES})
check("deep cleans equal MAPINFO.cleans", sorted(x["id"] for m in MACHINES for x in sheets[m] if x["kind"] == "deep") == sorted(c["id"] for c in cleans))
n_daily = 0
for c in daily_rows:
    s0, s1 = mins(c["t_start"]), mins(c["t_end"])
    if c["equipment_id"] not in sheets or not (in_window(s0) and in_window(s1)):
        continue
    kind = "full" if c["clean_type"] == "daily_full" else "short"         # the page's words for the two daily cleans
    st = ticks(c["clean_id"])
    e = {"id": c["clean_id"], "kind": kind, "start": s0, "end": s1, "steps": st, "signedByRole": role(c["signed_by_role"]),
         "verified": False, "fromAssumptions": False}
    if c["pre_start_check"]:
        e["preStart"] = {"t": mins(c["t_pre_start_check"]), "result": "pass" if c["pre_start_check"].endswith("pass") else c["pre_start_check"],
                         "text": c["pre_start_check"]}
    if any(not s[1] for s in st):
        e.update({"cutShort": True, "plannedMin": c["planned_minutes"], "actualMin": s1 - s0})
    sheets[c["equipment_id"]].append(e)
    n_daily += 1
for m in MACHINES:
    sheets[m].sort(key=lambda x: (x["start"], x["kind"]))
cuts = [(m, x) for m in MACHINES for x in sheets[m] if x.get("cutShort")]
check("exactly one cut-short clean: slicer 3, Day -1 after the last shift, the record's id and times",
      len(cuts) == 1 and cuts[0][0] == CUT["machine"] and cuts[0][1]["id"] == CUT["record"] and cuts[0][1]["kind"] == CUT["kind"]
      and cuts[0][1]["start"] == story["cutShortClean"]["start"] and cuts[0][1]["end"] == story["cutShortClean"]["end"]
      and cuts[0][1]["start"] // 1440 + FIRST_DAY == CUT["day"], [(m, x["id"], x["start"]) for m, x in cuts])
check("the cut-short clean leaves disinfect unticked", [s for s in cuts[0][1]["steps"] if not s[1]] == [[s, 0] for s in CUT["steps_not_done"]], cuts[0][1]["steps"])
check("the cut-short clean's minutes come from the record: ended before its planned minutes",
      cuts[0][1]["plannedMin"] is not None and cuts[0][1]["actualMin"] < cuts[0][1]["plannedMin"], (cuts[0][1]["plannedMin"], cuts[0][1]["actualMin"]))
check("the cut-short clean is before the alarm swab", cuts[0][1]["end"] < story["alarmSwab"]["taken"])
check("sheets time-ordered and inside the window", all(all(0 <= x["start"] < x["end"] <= T_END for x in sheets[m]) and
      all(a["start"] <= b["start"] for a, b in zip(sheets[m], sheets[m][1:])) for m in MACHINES))
check("daily cleans never verified, read from the records", all(not x["verified"] and not x["fromAssumptions"] for m in MACHINES for x in sheets[m] if x["kind"] != "deep"))
check("short cleans have no disinfect step", all("disinfect" not in [s[0] for s in x["steps"]] for m in MACHINES for x in sheets[m] if x["kind"] == "short"))
check("slicer 3 deep clean of Day -4 verified at the report", next(x for x in sheets["SL-3"] if x["kind"] == "deep")["report"] == story["verified"])
sl3_after = [x for x in sheets["SL-3"] if x["start"] >= stop_t] if stop_t else []
check("hall B machines have no daily clean after the alarm stop", not any(x for m in MACHINES if hall_of[line_of[m]] == ALARM_A["stoppedHall"]
      for x in sheets[m] if x["kind"] != "deep" and x["start"] >= stop_t), len(sl3_after))
check("daily cleans built", n_daily > 100, n_daily)

# ---------------------------------------------------------------- pasteurisation: one row per make-lot in the window (mes_pasteurisation)
PF = ["makeLot", "pasteuriser", "vat", "litres", "start", "end", "tempMinC", "tempMaxC", "holdS", "diversions", "result"]
mk_by_id = {m["id"]: m for m in SIM["makeLots"]}
past = []
past_off = []   # make-lots whose pasteurisation start differs from SIM.makeLots start (an open point, not an error)
lim = set()
for r in q("SELECT * FROM mes_pasteurisation ORDER BY t_start, record_id"):
    s0, s1 = mins(r["t_start"]), mins(r["t_end"])
    if not (in_window(s0) and in_window(s1)):
        continue
    m = mk_by_id.get(r["make_lot_id"])
    check("pasteurisation make-lot exists in SIM.makeLots with the same vat, starting within 30 min of it",
          m is not None and abs(m["start"] - s0) <= 30 and "VAT-%d" % m["vat"] == r["vat_id"], r["record_id"])
    if m["start"] != s0:
        past_off.append(r["make_lot_id"])
    lim.add((r["temp_limit_c"], r["hold_limit_s"], r["checked_by_role"]))
    past.append([r["make_lot_id"], r["pasteuriser_id"], int(r["vat_id"].split("-")[1]), r["litres"], s0, s1,
                 r["temp_min_c"], r["temp_max_c"], r["hold_s"], r["flow_diversions"], r["result"]])
check("one pasteurisation row per make-lot", len(set(p[0] for p in past)) == len(past), len(past))
check("every make-lot of the window pasteurised (and no other: a row past the window only when the vat ends after tEnd)",
      set(m["id"] for m in SIM["makeLots"] if in_window(m["start"]) and in_window(m["end"])) <= set(p[0] for p in past) and
      all(in_window(mk_by_id[p[0]]["end"]) or mk_by_id[p[0]]["end"] > T_END for p in past),
      len(past))
check("one temperature and holding limit", len(lim) == 1, lim)
LIMC, LIMS, PROLE = next(iter(lim))
check("a row passed exactly when it met both limits", all((p[10] == "passed") == (p[6] >= LIMC and p[8] >= LIMS) for p in past))
pasteurisation = {"fields": PF, "startDiffersFromMakeLot": len(past_off), "limitC": LIMC, "limitHoldS": LIMS, "checkedByRole": PROLE, "source": "mes_pasteurisation", "rows": past}

# ---------------------------------------------------------------- tanker washes (invented)
TW = ASM["tanker_wash"]
wash = []
tk_sorted = sorted(SIM["tankers"], key=lambda t: (t["id"], t["depart"]))
next_dep = {}
for a, b in zip(tk_sorted, tk_sorted[1:]):
    if a["id"] == b["id"]:
        next_dep[(a["id"], a["day"], a["run"])] = b["depart"]
for t in sorted(SIM["tankers"], key=lambda t: (t["unloadEnd"], t["id"])):
    s0 = t["unloadEnd"] + TW["offset_minutes"]
    s1 = s0 + TW["duration_minutes"]
    if not (in_window(t["arrive"]) and in_window(s1)):
        continue
    nd = next_dep.get((t["id"], t["day"], t["run"]))
    check("wash ends before the tanker leaves again", nd is None or s1 <= nd, (t["id"], t["day"], t["run"], s1, nd))
    wash.append(["%s/%s/%d" % (t["id"], iso_date(t["day"]), t["run"]), t["id"], t["run"], s0, s1])

# ---------------------------------------------------------------- info cards
info = {}
FA = ASM["farms"]
stops_by_farm = defaultdict(list)
for r in GPS["runs"]:
    if r["day"] in FULL_DAYS:
        for st in r["stops"]:
            stops_by_farm[st["farm"]].append(st)
nd = len(FULL_DAYS)
for p in GEO["places"]:
    if p["type"] != "farm":
        continue
    rng = random.Random(FA["seed"] + ":" + p["id"])
    cows = rng.randint(FA["cows_min"], FA["cows_max"])
    lpd = int(round(cows * FA["litres_per_cow_per_day"] / FA["round_litres_to"]) * FA["round_litres_to"])
    st = stops_by_farm.get(p["id"], [])
    collected = mean([0]) if not st else sum(s["litres"] for s in st) / nd
    info[p["id"]] = {
        "kind": "farm", "name": p["name"], "town": p["town"], "round": p["round"],
        "cows": cows, "litresPerDay": lpd, "invented": ["cows", "litresPerDay"],
        "pickupsPerDay": r1(len(st) / nd), "collectedLitresPerDay": int(round(collected / 100) * 100),
        "standsFor": "One map point for the member farms near %s on the %s round. The data collects about %s litres a day here, "
                     "the milk of about %d farms of this size." % (p["town"], p["round"], format(int(round(collected / 100) * 100), ","),
                                                                  max(1, round(collected / lpd))),
    }

mv = SIM["params"]["movement"]
names = {p["id"]: p["name"] for p in SIM["places"]}
geo_town = {p["id"]: p.get("town") for p in GEO["places"]}
trucks_full = [x for x in SIM["trucks"] if x["day"] in FULL_DAYS]
for cid, ch in CUSTOMERS:
    tx = [x for x in trucks_full if x["dest"] == cid]
    pre = [x for x in tx if x["day"] in PRE_ALARM_DAYS]
    m = mv[ch]
    e = {
        "kind": "customer", "name": names.get(cid, cid), "town": geo_town.get(cid) or m.get("town"), "channel": ch,
        "trucksPerDay": r1(len(tx) / nd), "palletsPerDay": r1(sum(x["pallets"] for x in tx) / nd),
        "packsPerDay": int(round(sum(x["packs"] for x in tx) / nd)),
        "beforeAlarm": {"days": len(PRE_ALARM_DAYS), "trucksPerDay": r1(len(pre) / len(PRE_ALARM_DAYS)),
                        "palletsPerDay": r1(sum(x["pallets"] for x in pre) / len(PRE_ALARM_DAYS))},
        "totals": {"days": nd, "trucks": len(tx), "pallets": sum(x["pallets"] for x in tx), "packs": sum(x["packs"] for x in tx)},
        "driveHours": m.get("drive_hours"), "roadKm": m.get("road_km"),
    }
    if ch == "export":
        e["roadDays"] = m.get("road_days")
        e["note"] = "No drive hours or road km in SIM.params.movement.export: only road_days. Leaves Denmark through four exits."
        e["exits"] = EXITS
    check("customer pallet total = sum over SIM.trucks",
          e["totals"]["pallets"] == sum(x["pallets"] for x in SIM["trucks"] if x["dest"] == cid and x["day"] in FULL_DAYS), cid)
    info[cid] = e
check("the four customers cover every truck pallet of the full days",
      sum(info[c]["totals"]["pallets"] for c, _ in CUSTOMERS) == sum(x["pallets"] for x in trucks_full))

# exits: the same split as gen_map_alarms.py (export trucks of all timelines, sorted by truck number, in turn)
all_export = set(x["id"] for x in SIM["trucks"] if x["dest"] == "importer")
for name in ("C", "none"):
    st = (SIM.get("scenarioTrucks") or {}).get(name)
    if st:
        all_export |= set(x["id"] for x in st["trucks"] if x["dest"] == "importer")
tkey = lambda i: (int(i.split("-")[1]), int(i.split("-")[2]))
exit_of = {tid: EXITS[n % 4] for n, tid in enumerate(sorted(all_export, key=tkey))}
check("exit split equals map-alarms.js exitOf", exit_of == MAPAL["exitOf"], len(exit_of))
exmeta = {x["id"]: x for x in GEO["exits"]}
exp_tx = [x for x in trucks_full if x["dest"] == "importer"]
tot = 0
for xid in EXITS:
    tx = [x for x in exp_tx if exit_of[x["id"]] == xid]
    pal = sum(x["pallets"] for x in tx)
    tot += pal
    info[xid] = {"kind": "exit", "name": next(p["name"] for p in GEO["places"] if p["id"] == xid), "town": geo_town[xid],
                 "to": exmeta[xid]["to"], "mode": exmeta[xid]["mode"],
                 "trucksPerDay": r1(len(tx) / nd), "palletsPerDay": r1(pal / nd), "totals": {"days": nd, "trucks": len(tx), "pallets": pal},
                 "split": "export trucks in turn over the four exits by truck number (gen_map_alarms.py): a map assumption"}
check("exit pallets sum to the importer total", tot == info["importer"]["totals"]["pallets"], (tot, info["importer"]["totals"]["pallets"]))

days_full = [d for d in SIM["days"] if d["day"] in FULL_DAYS]
info["dairy"] = {
    "kind": "dairy", "name": next(p["name"] for p in GEO["places"] if p["id"] == "dairy"), "town": geo_town["dairy"],
    "milkLitresPerDay": int(round(mean(d["milkL"] for d in days_full))),
    "lotsPerDay": r1(sum(1 for l in SIM["lots"] if l["day"] in FULL_DAYS) / nd),
    "trucksOutPerDay": r1(mean(d["trucksOut"] for d in days_full)),
    "tankersPerDay": r1(mean(d["tankers"] for d in days_full)),
    "beforeAlarm": {"days": len(PRE_ALARM_DAYS),
                    "lotsPerDay": r1(sum(1 for l in SIM["lots"] if l["day"] in PRE_ALARM_DAYS) / len(PRE_ALARM_DAYS)),
                    "trucksOutPerDay": r1(mean(d["trucksOut"] for d in SIM["days"] if d["day"] in PRE_ALARM_DAYS))},
}

taken_full = [s for s in samples.values() if (mins(s["t_taken"]) - 0) // 1440 + FIRST_DAY in FULL_DAYS and mins(s["t_taken"]) >= 0]
tat = defaultdict(list)
for s in samples.values():
    t0 = mins(s["t_taken"])
    r = first_v1.get(s["sample_id"])
    if in_window(t0) and r:
        tat[kind_of(s["sample_type"])].append((mins(r["t_issued"]) - t0) / 60)
milk_full = sum(1 for r in GPS["runs"] if r["day"] in FULL_DAYS for st in r["stops"] if st.get("sample"))
kc = Counter(kind_of(s["sample_type"]) for s in taken_full)
info["lab"] = {
    "kind": "lab", "name": labs[0]["name"], "town": labs[0]["town"], "provisional": labs[0]["provisional"],
    "samplesPerDay": {"swab": r1(kc.get("swab", 0) / nd), "product": r1(kc.get("product", 0) / nd), "farmMilk": r1(milk_full / nd)},
    "turnaroundHours": {k: r1(mean(v)) for k, v in sorted(tat.items())},
    "note": "swab and product from lims_samples and lims_results (taken to first report); farmMilk = farm sample bottles of tanker-gps.js, the same bottles as mc_farm_pickups.farm_sample_id in the records.",
}

# ---------------------------------------------------------------- all times inside the window
times = []
times += [c["depart"] for c in courier] + [c["arrive"] for c in courier]
times += [e["t"] for e in reports]
times += [m[3] for m in milk] + [m[4] for m in milk]
for c in cleans:
    times += [c["start"], c["end"]] + [x for x in (c["preStartCheckT"], c["recorded"], c["verified"]) if x is not None] + c["verificationTaken"]
times += [v[1] for v in vat_cleans] + [v[2] for v in vat_cleans]
times += [w[3] for w in wash] + [w[4] for w in wash]
for m in sheets:
    for x in sheets[m]:
        times += [x["start"], x["end"]] + [v for v in (x.get("sent"), x.get("report"), (x.get("preStart") or {}).get("t")) if v is not None] + [w["taken"] for w in x.get("swabs", [])]
times += [p[4] for p in past] + [p[5] for p in past]
check("all times inside [0, tEnd]", all(0 <= t <= T_END for t in times), (min(times), max(times), T_END))

# ---------------------------------------------------------------- document
doc = {
    "meta": {
        "generator": GEN, "simVersion": META["version"], "scenario": "A",
        "scenarioNote": "Built from alarm A's world: deck/data/records/records.sqlite and the alarm A timeline of sim-events.js.",
        "unit": "minute since Day -7 00:00 (%s)" % BASE.strftime("%Y-%m-%dT%H:%M"),
        "window": [0, T_END], "fullDays": [FULL_DAYS[0], FULL_DAYS[-1]],
        "timeMapping": "database ISO local text -> minute = (date - %s) days * 1440 + hh * 60 + mm; checked against SIM.tankers and the alarm markers"
                       % BASE.date().isoformat(),
        "build": "Synthetic. Lab place, drive time, report channel, tanker washes and farm sizes are invented here "
                 "(deck/sim/map_info_assumptions.json); everything else is read from the records or the simulator.",
        "invented": {
            "labs": "place and town (provisional)", "courier.arrive": "drive time %d min" % CA["drive_minutes"],
            "reports.channel": "not stored in lims_results",
            "tankerWash": "the whole list", "info.<farm>.cows/litresPerDay": "seeded plausible single-farm values",
            "cleanSheets.<machine>[].signedByRole": "the role words of the sheet (map_info_assumptions.json role_label); the role is in the records",
        },
        "fromRecords": {
            "milkSamples.result": "mc_intake_tests, the antibiotic test of each tanker run (records part 2)",
            "milkSamples.bottles": "equal to the farm sample bottles of mc_farm_pickups",
            "courier.labReceived": "lims_results.t_received = the van's arrival",
            "cleanSheets": "every sheet: cip_manual_cleans (deep, daily_full shown as full, short) and its steps in cip_clean_steps",
            "cleanSheets cut-short clean": "the one record with an unsigned step: %s, slicer 3 after the last shift of Day -1, disinfection not signed" % CUT["record"],
        },
    },
    "fields": {
        "milkSamples": ["runId", "tankerId", "bottles", "arrive", "testEnd", "result"],
        "vatCleans": ["vat", "start", "end", "durationMin (as stored)", "tempC", "result"],
        "tankerWash": ["runId", "tankerId", "run", "start", "end"],
    },
    "constants": {
        "milkIntakeTest": {"name": MT["name"], "minutes": MT["minutes"], "source": "mc_intake_tests", "invented": False},
        "tankerWash": {"programme": TW["programme"], "washTempC": TW["wash_temp_c"], "finalRinseTempC": TW["final_rinse_temp_c"],
                       "durationMin": TW["duration_minutes"], "afterUnloadMin": TW["offset_minutes"], "invented": True},
        "vatClean": {"programme": vat_prog, "source": "cip_cycles",
                     "note": "duration_min is stored as 20 while t_end - t_start is 45: both are given"},
        "courier": {"driveMinutes": CA["drive_minutes"], "vehicle": CA["vehicle"], "lab": labs[0]["id"], "invented": ["arrive"]},
    },
    "labs": labs,
    "courier": courier,
    "reports": reports,
    "milkSamples": milk,
    "cleans": cleans,
    "cleanSchedule": clean_schedule,
    "slicerStory": story,
    "cleanSheets": {"machines": MACHINES, "sheets": sheets,
                    "notes": {"steps": CSA["note"], "cutShort": CUT["source"],
                              "world": "Alarm A's world: on the days the machine's line packs; hall B gets no daily clean after the alarm stop."}},
    "pasteurisation": pasteurisation,
    "vatCleans": vat_cleans,
    "tankerWash": wash,
    "info": info,
}
text = ("/* Lab, courier, cleaning and info-card data for the Denmark map. Generated by " + GEN +
        " from sim-events.js, tanker-gps.js, geo-places.js and records.sqlite; do not edit by hand. Synthetic. */\n" +
        "window.MAPINFO = " + json.dumps(doc, separators=(",", ":"), ensure_ascii=False) + ";\n")
check("output under about 200 KB", len(text.encode("utf-8")) < 200 * 1024, len(text))

# ---------------------------------------------------------------- summary

print("%-28s %8s" % ("section", "rows"))
for k in ("labs", "courier", "reports", "milkSamples", "cleans", "vatCleans", "tankerWash", "info"):
    print("%-28s %8d" % (k, len(doc[k])))
print("reports positive at", [e["t"] for e in reports if e["positives"]], "| corrected", [e["id"] for e in reports if e["corrected"]])
print("slicer story", json.dumps(story))
print("clean sheets", {m: len(sheets[m]) for m in MACHINES}, "| daily", n_daily, "| pasteurisation rows", len(past))
agg = Counter(n for n, ok, _ in CHECKS)
print()
print("%-58s %6s  %s" % ("assertion", "times", "result"))
for n in agg:
    print("%-58s %6d  %s" % (n, agg[n], "pass"))
print("all %d assertions passed (%d distinct; tanker runs compared: %d)" % (len(CHECKS), len(agg), n_tk))
size = len(text.encode("utf-8"))
if args.check:
    same = os.path.exists(OUT) and open(OUT, encoding="utf-8").read() == text
    print("--check: nothing written | size would be %.1f KB | existing file up to date: %s" % (size / 1024, same))
else:
    import time
    for _i in range(40):          # the file can be held for a moment by another process on this machine (Errno 22 on open)
        try:
            with open(OUT, "w", encoding="utf-8", newline="\n") as fo:
                fo.write(text)
            break
        except OSError:
            if _i == 39:
                raise
            time.sleep(0.5)
    print("simulator version", META["version"], "| written", OUT, "| %.1f KB" % (os.path.getsize(OUT) / 1024))
