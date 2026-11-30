# Real road times between the places of the Denmark map, for the plant simulator and for the tanker GPS data.
#
# One source for both, so a tanker leaves the dairy at the same minute in the simulator and on the map.
# Inputs (both made from the public OSRM routing service, OpenStreetMap data):
#   deck/sim/geo-legs.json    road sections between the dairy and the farms of each collection round
#   deck/data/geo-routes.js   road lines from the dairy to each customer and each way out of Denmark
#
# The three figures below are estimates, not sourced values.
import json, os, itertools

HERE = os.path.dirname(os.path.abspath(__file__))
TRUCK_FACTOR = 1.2      # a loaded truck or tanker takes 1.2 times the car time
PUMP_L_PER_MIN = 900    # pumping rate at a farm
HOOKUP_MIN = 6          # at each farm: connect the hose, take the sample, paperwork

_legs = json.load(open(os.path.join(HERE, "geo-legs.json"), encoding="utf-8"))["legs"]
_t = open(os.path.join(HERE, "..", "data", "geo-routes.js"), encoding="utf-8").read()
_routes = json.loads(_t[_t.index("{"):_t.rindex("}") + 1])


def leg(a, b):
    """Road section from a to b: (record with km and car_min, line of [lon, lat])."""
    if a + "|" + b in _legs:
        g = _legs[a + "|" + b]
        return g, g["line"]
    g = _legs[b + "|" + a]
    return g, g["line"][::-1]


def best_order(farms):
    """The order of the farms that gives the shortest drive, starting and ending at the dairy."""
    return min(itertools.permutations(farms),
               key=lambda o: sum(leg(a, b)[0]["car_min"] for a, b in zip(("dairy",) + o, o + ("dairy",))))


def round_parts(farms, litres):
    """(order of farms, driving minutes, standing minutes, km) of one collection round."""
    order = best_order(farms)
    seq = ("dairy",) + order + ("dairy",)
    drive = sum(leg(a, b)[0]["car_min"] for a, b in zip(seq, seq[1:])) * TRUCK_FACTOR
    km = sum(leg(a, b)[0]["km"] for a, b in zip(seq, seq[1:]))
    stand = HOOKUP_MIN * len(order) + litres / PUMP_L_PER_MIN
    return order, drive, stand, km


def round_minutes(farms, litres):
    """Minutes from leaving the dairy to arriving back, for a round that collects `litres` at `farms`."""
    _, drive, stand, _ = round_parts(farms, litres)
    return drive + stand


def delivery_minutes(place):
    """Minutes for a delivery truck from the dairy to a customer place id (dc, wh, cg) or an exit (x_uk, ...)."""
    return _routes["truck_" + place]["min"] * TRUCK_FACTOR


def delivery_km(place):
    return _routes["truck_" + place]["km"]


if __name__ == "__main__":
    for p in ("dc", "wh", "cg", "x_uk", "x_de", "x_se", "x_gulf"):
        print("dairy to %-7s %6.1f km  %4.0f minutes" % (p, delivery_km(p), delivery_minutes(p)))
    for farms, litres in ((["F-0388", "F-0436", "F-0488", "F-0519"], 25000), (["F-0412", "F-0457", "F-0503"], 25000),
                          (["F-0526", "F-0557", "F-0579"], 25000), (["F-0412", "F-0457"], 25000)):
        o, d, s, km = round_parts(farms, litres)
        print("round", "-".join(o), "%5.1f km  drive %3.0f + stand %2.0f = %3.0f minutes" % (km, d, s, d + s))
