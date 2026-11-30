"""Builder B test stubs, used only by test_b.py through Playwright request routing (never served to the page otherwise).
Converted from deck/_working/twin/parity/stub_b.py: the history comes from tests/twin/_support.py.

- moves(as_of, days): the contract's /api/moves shape (section 2), built read-only from the published history.
  Some retail, wholesale and manufacturer trucks are given the new customers' place_ids so the page's new-customer path runs.
- customers(rows): the contract's extra fields on /api/customers plus five invented new customers (until builder A adds them).
- routes_js(): a small window.TWIN_ROUTES with a few rounds and one new customer's truck road (wiggled lines through the
  real farm points, so pinning at farms on a many-point line is exercised); every other key is left out to exercise the fallback.
"""
import json
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402

DB = _support.paths.HISTORY
DAIRY = (9.64472, 55.53612)
NEW = [  # place_id, channel, town, lat, lon, gln (invented for the test only)
    ("dc2", "retailer", "Hasselager (Aarhus)", 56.1043, 10.0995, "9521002000207"),
    ("dc3", "retailer", "Ringsted", 55.4436, 11.8013, "9521002000306"),
    ("dc4", "retailer", "Horsens", 55.8586, 9.8712, "9521002000405"),
    ("wh2", "wholesaler", "Aalborg", 57.0318, 9.9393, "9521003000206"),
    ("cg2", "manufacturer", "Herning", 56.1419, 8.9947, "9521004000205"),
]
OLD = {"retailer": "dc", "wholesaler": "wh", "manufacturer": "cg", "export": "importer"}
REASSIGN = {"retailer": ["dc", "dc2", "dc3", "dc4"], "wholesaler": ["wh", "wh2"], "manufacturer": ["cg", "cg2"]}


def _db():
    return sqlite3.connect("file:" + DB.as_posix() + "?mode=ro", uri=True)


def moves(as_of, days=2):
    end = datetime.fromisoformat(as_of[:10])
    first = (end - timedelta(days=days - 1)).strftime("%Y-%m-%d")
    last = end.strftime("%Y-%m-%d")
    c = _db()
    runs = []
    for r in c.execute("select run_id,tanker_id,route,run_date,run_no,bay,litres,t_depart,t_arrive,t_unload_end from mc_tanker_runs "
                       "where substr(t_depart,1,10) between ? and ? order by t_depart", (first, last)):
        stops = [dict(farm_id=s[0], stop_no=s[1], t_pickup=s[2], litres=s[3]) for s in c.execute(
            "select farm_id,stop_no,t_pickup,litres from mc_farm_pickups where run_id=? order by stop_no", (r[0],))]
        runs.append(dict(run_id=r[0], tanker_id=r[1], route=r[2], run_date=r[3], run_no=r[4], bay=r[5], litres=r[6],
                         t_depart=r[7], t_arrive=r[8], t_unload_end=r[9], stops=stops))
    trucks = []
    n = {}
    for s in c.execute("select s.shipment_id,s.t_load_start,s.t_depart,s.t_planned_arrive,p.t_arrive,p.t_unload_end,p.customer_gln "
                       "from tms_shipments s join tms_stops p using(shipment_id) where substr(s.t_depart,1,10) between ? and ? "
                       "order by s.t_depart", (first, last)):
        lots = c.execute("select lot_id,sum(packs),channel from trk_deliveries where truck_id=? group by lot_id,channel", (s[0],)).fetchall()
        ch = lots[0][2] if lots else None
        if not ch:
            continue
        i = n[ch] = n.get(ch, -1) + 1
        place = REASSIGN[ch][i % len(REASSIGN[ch])] if ch in REASSIGN else OLD[ch]
        packs = sum(l[1] for l in lots)
        trucks.append(dict(truck_id=s[0], channel=ch, customer_gln=s[6], place_id=place, exit=(["x_uk", "x_de", "x_se", "x_gulf"][i % 4] if ch == "export" else None),
                           t_load_start=s[1], t_depart=s[2], t_arrive=s[4] or s[3], t_unload_end=s[5], pallets=-(-packs // 1200), packs=packs,
                           lots=[dict(lot_id=l[0], packs=l[1]) for l in lots]))
    return {"as_of": as_of, "data": {"tanker_runs": runs, "trucks": trucks}}


def customers(body):
    rows = body["data"]
    for r in rows:
        r["channel"] = r.get("kind")
        r["place_id"] = OLD.get(r["kind"])
    pos = {"dc": (55.49973, 12.19234), "wh": (55.62475, 12.32523), "cg": (55.35772, 10.33764)}
    for r in rows:
        p = pos.get(r["place_id"])
        r["lat"], r["lon"] = (p if p else (None, None))
    for pid, ch, town, lat, lon, gln in NEW:
        rows.append(dict(gln=gln, kind=ch, channel=ch, place_id=pid, name={"retailer": "Retailer distribution centre", "wholesaler": "Wholesaler warehouse",
                     "manufacturer": "Food manufacturer"}[ch] + " (test)", town=town, lat=lat, lon=lon, source="test stub"))
    return body


def _wiggle(points, k=6):
    out = []
    for a, b in zip(points, points[1:]):
        for j in range(k):
            u = j / k
            out.append([a[0] + (b[0] - a[0]) * u + (0.004 if j % 2 else -0.004) * (j > 0), a[1] + (b[1] - a[1]) * u])
    out.append(list(points[-1]))
    return out


def routes_js(keep=("R01", "R02", "R05", "R11", "R13")):
    c = _db()
    farms = {f[0]: (f[1], f[2]) for f in c.execute("select farm_id,lon,lat from mc_farms")}
    R = {}
    for route in keep:
        row = c.execute("select run_id from mc_tanker_runs where route=? order by t_depart desc limit 1", (route,)).fetchone()
        if not row:
            continue
        order = [s[0] for s in c.execute("select farm_id from mc_farm_pickups where run_id=? order by stop_no", (row[0],))]
        pts = [DAIRY] + [farms[f] for f in order] + [DAIRY]
        R["round_" + route] = {"km": 0, "min": 0, "line": _wiggle(pts)}
    R["truck_wh2"] = {"km": 0, "min": 210, "line": _wiggle([DAIRY, (9.9, 56.3), (9.9393, 57.0318)], 8)}
    return "window.TWIN_ROUTES=" + json.dumps(R) + ";"


if __name__ == "__main__":
    m = moves("2026-11-02T06:30", 2)["data"]
    print(len(m["tanker_runs"]), len(m["trucks"]), json.dumps(m["trucks"][0])[:300])
    print(len(routes_js()))
