"""twin_assumption_reads (moved from twin_server.py, #142 step 9c)."""
import json
try:
    from . import twin_paths as paths
except ImportError:
    import twin_paths as paths
try:
    from . import twin_engine as engine
except ImportError:
    import twin_engine as engine


# Assumptions (screen lane S3): the figures the plant engine was built with, read at each call from the two files
# the engine itself reads, so the page's tables cannot drift from them. Not records: no database is read and the
# answer is the same at every as_of. Only keys the engine uses are listed. Entries that plant single events in the
# history (cleaning.deviations, offcut_sheets.kept_pattern, sampling_findings.false_screen) are left out: this read
# is also a tool of the agents' door, and those are what the agents have to find in the records.
ASSUMPTION_FILES = {"twin": engine.TWIN_ASSUMPTIONS, "frozen": paths.LEGACY_ASSUMPTIONS}
ASSUMPTION_NAMES = {"twin": "backend/twin/twin_assumptions.json", "frozen": "deck/sim/assumptions.json"}
ASSUMPTIONS_NOT_LISTED = [
    "figures of the frozen simulator that the twin's engine does not use (its tanker rounds, selling beyond the "
    "customer's door, its prepared alarms, recall clock and notice)",
    "entries that place single seeded events in the synthetic history; they are not parameters",
    "the list of villages and the map positions (see the reads farms and customers)",
]
CHANNEL_WORDS = {"retailer": "retailer", "wholesaler": "wholesaler", "manufacturer": "food manufacturer",
                 "export": "export"}


def _n(value):
    """A number as the page writes it: thousands separated, no trailing .0."""
    if isinstance(value, float) and value != int(value):
        return ("%f" % value).rstrip("0").rstrip(".")
    return "{:,}".format(int(value))


def _pct(value):
    return _n(round(value * 100, 1)) + "%"


def _span(pair, unit=""):
    return "%s to %s%s" % (_n(pair[0]), _n(pair[1]), unit and " " + unit)


def _clock(hour):
    return "%02d:00" % hour


def _hours(value):
    hours, minutes = divmod(int(round(value * 60)), 60)
    return " ".join(part for part in (hours and "%d h" % hours, minutes and "%d min" % minutes) if part)


def _product(p):
    return "%s g; %s packs a case; %s cases a pallet; %s packs a pallet" % (
        _n(p["pack_grams"]), _n(p["packs_per_case"]), _n(p["cases_per_pallet"]),
        _n(p["packs_per_case"] * p["cases_per_pallet"]))


def _split(p):
    return "; ".join("%s %s" % (CHANNEL_WORDS[k], _pct(v)) for k, v in p["split_share"].items() if v)


def _season(index):
    low, high = min(index, key=index.get), max(index, key=index.get)
    return "lowest %s (%s), highest %s (%s)" % (_n(index[low]), low, _n(index[high]), high)


# group, label, file, key (dotted), value text from the keyed entry, plain words
ASSUMPTION_ROWS = (
    ("The plant", "Halls and lines", "frozen", "plant.lines",
     lambda v: "; ".join("Hall %s: lines %s" % (h, ", ".join(str(r["line"]) for r in v if r["hall"] == h))
                         for h in sorted({r["hall"] for r in v})),
     "Two packing halls. Lines 1 to 4 slice; line 5 grates the offcuts."),
    ("The plant", "Line speeds", "frozen", "plant.lines",
     lambda v: "; ".join("line %s: %s" % (r["line"], _n(r["packs_per_hour"])) for r in v) + " packs an hour",
     "The average packing speed of each line over a shift."),
    ("The plant", "Start of each line", "frozen", "plant.lines",
     lambda v: "; ".join("line %s: %s" % (r["line"], _n(r["start_minute"])) for r in v)
     + " minutes after the shift starts",
     "The lines do not all start at the same minute."),
    ("The plant", "Shifts", "frozen", "plant.shifts",
     lambda v: "; ".join("%s %s to %s" % (s["id"], s["start"], s["end"]) for s in v),
     "Two shifts a day, every day. One lot is one line in one shift."),
    ("The plant", "Short stops", "frozen", "plant.short_stops",
     lambda v: "%s a lot, %s minutes each" % (_span((v["per_lot_min"], v["per_lot_max"])),
                                              _span((v["minutes_min"], v["minutes_max"]))),
     "A line stops now and then (a film change, a jam, a check). A stopped line packs nothing."),
    ("The plant", "Sliced pack", "frozen", "products.sliced", _product,
     "Sliced semi-hard cheese. A lot is whole cases; its last pallet may be part-full."),
    ("The plant", "Grated bag", "frozen", "products.grated", _product,
     "Grated cheese made from the offcuts of slicing."),
    ("The plant", "Make-lots a day", "frozen", "upstream.make_lots_per_day", _n,
     "Batches of cheese made in a day, one vat each."),
    ("The plant", "Make-lots in a sliced lot", "frozen", "upstream.make_lots_per_sliced_lot",
     lambda v: _n(v[0]) if len(set(v)) == 1 else _span((min(v), max(v))),
     "A sliced lot is cut from this many make-lots."),
    ("The plant", "Vats", "frozen", "upstream",
     lambda v: "%s vats; %s hours a batch; %s minutes wash" % (
         _n(v["vats"]), _n(v["make_lot_vat_hours"]), _n(v["make_lot_wash_minutes"])),
     "Each vat makes several batches a day and is washed after each."),
    ("The plant", "Ripening", "frozen", "upstream.ripening_days", lambda v: _n(v) + " days",
     "The cheese rests this long before it is sliced."),
    ("The plant", "Weight lost in ripening", "frozen", "upstream.cheese_yield.ripening_loss", _pct,
     "The cheese dries a little while it rests."),
    ("The plant", "Share of the cheese that becomes sliced packs", "frozen", "upstream.cheese_yield.packs_share",
     _pct, "The rest is offcuts and cutting loss."),
    ("The plant", "Milk for one kg of cheese", "twin", "cheese.litres_per_kg",
     lambda v: _n(v["value"]) + " litres", "About ten litres of milk make one kg of cheese."),
    ("The plant", "Day-to-day change of that figure", "twin", "cheese.daily_variation",
     lambda v: _pct(v["value"]), "Milk solids and cheese moisture vary from day to day."),
    ("The plant", "Shelf life", "frozen", "movement.shelf_life_days", lambda v: _n(v) + " days",
     "The best-before date is the packing day plus this many days."),
    ("The plant", "Make-lot numbers", "twin", "make_lot_numbering",
     lambda v: "a block of %s days; sequence from %s" % (_n(v["block_days"]), _n(v["first_sequence"])),
     "M, the year, the block, a dash and the sequence number in the block."),
    ("The plant", "Pallet numbers", "twin", "warehouse.first_pallet", lambda v: "from P%s" % v,
     "A pallet gets its number at put-away: P and six digits, in put-away order."),
    ("The plant", "Cold-store bins", "twin", "warehouse.bins",
     lambda v: "aisles %s to %s; %s bays; %s levels" % (v["aisles"][0], v["aisles"][-1], _n(v["bays"]),
                                                       _n(v["levels"])),
     "A bin is aisle, bay and level, taken in turn from the pallet number."),
    ("Milk collection", "Herd size", "twin", "farms.herd_size",
     lambda v: "%s cows; national mean %s" % (_span((v["min"], v["max"])), _n(v["national_mean"])),
     "Farms are drawn with small and large herds round the national mean."),
    ("Milk collection", "Milk per cow", "twin", "farms.yield_litres_per_cow_day",
     lambda v: _n(v["value"]) + " litres a day", "The national average for a recorded cow."),
    ("Milk collection", "From farm to farm", "twin", "farms.farm_factor", lambda v: "x " + _span(v["range"]),
     "Feeding, breed and lactation differ between farms."),
    ("Milk collection", "From day to day", "twin", "farms.day_factor", lambda v: "x " + _span(v["range"]),
     "One farm's milk varies a little each day."),
    ("Milk collection", "Season", "twin", "farms.season_index", lambda v: _season(v["by_month"]),
     "More milk in early summer, less in autumn."),
    ("Milk collection", "Collection", "twin", "farms.collection_every_days",
     lambda v: "every %s days" % _n(v["value"]), "A farm keeps two days of milk in its tank."),
    ("Milk collection", "Milk needed a day", "twin", "farms.target_intake_litres_per_day",
     lambda v: _n(v["value"]) + " litres",
     "Farms are added until their milk covers what the cheese production needs."),
    ("Milk collection", "Tanker size", "twin", "tankers.capacity_litres", lambda v: _n(v["value"]) + " litres",
     "A lorry with a trailer."),
    ("Milk collection", "Planned load of a round", "twin", "tankers.round_plan_litres",
     lambda v: _n(v["value"]) + " litres", "A round is planned below the tanker's size so that the peak still fits."),
    ("Milk collection", "Tankers", "twin", "tankers",
     lambda v: "%s tankers; first leaves %s; %s minutes apart; %s minutes between two runs" % (
         _n(len(v["ids"])), v["first_depart"], _n(v["depart_gap_minutes"]), _n(v["turnaround_minutes"])),
     "Each tanker does one or two runs a day."),
    ("Milk collection", "On the road", "twin", "tankers.speed_kmh", lambda v: _n(v["value"]) + " km/h",
     "Average speed of a loaded tanker on rural roads."),
    ("Milk collection", "Road against straight line", "twin", "tankers.road_factor", lambda v: "x " + _n(v["value"]),
     "The road is longer than the straight line between two places."),
    ("Milk collection", "At a farm", "twin", "tankers",
     lambda v: "%s minutes to connect; %s litres a minute" % (_n(v["hookup_minutes"]["value"]),
                                                             _n(v["pump_litres_per_minute"]["value"])),
     "The time at a farm follows from the milk pumped."),
    ("Milk collection", "Unloading at the dairy", "twin", "tankers",
     lambda v: "%s bays; pumping time plus %s minutes" % (_n(v["bays"]), _n(v["unload_extra_minutes"]["value"])),
     "Hoses, rinse and the intake sample take the extra minutes."),
    ("Milk collection", "Milk temperature on the tanker", "twin", "tankers.temperature_c",
     lambda v: _span(v) + " °C", "Measured at each pickup."),
    ("Milk collection", "Raw-milk silos", "twin", "silos",
     lambda v: "%s silos of %s litres" % (_n(v["count"]), _n(v["capacity_litres"]["value"])),
     "A day's milk fills its own silos; the next day the make-lots draw them empty in fill order."),
    ("Milk collection", "Silo cleaning", "twin", "silos",
     lambda v: "%s minutes, starting %s minutes after the silo is empty" % (
         _n(v["clean_minutes"]), _n(v["clean_start_after_minutes"])),
     "A silo is cleaned each time it has been emptied."),
    ("Movement rules", "Trucks", "frozen", "movement",
     lambda v: "%s pallets; %s minutes to load" % (_n(v["truck_pallets"]), _n(v["truck_load_minutes"])),
     "One truck goes to one customer."),
    ("Movement rules", "Unloading slot at the customer", "twin", "deliveries.slot_minutes",
     lambda v: _n(v["value"]) + " minutes",
     "The first truck of a customer arrives at opening, the next ones a slot later each."),
    ("Movement rules", "Loading bays", "twin", "deliveries.bays", _n, "Trucks loading at the same time."),
    ("Movement rules", "Split of a sliced lot", "frozen", "products.sliced", _split,
     "A lot is shared between the channels in whole cases."),
    ("Movement rules", "Split of a grated lot", "frozen", "products.grated", _split,
     "A lot is shared between the channels in whole cases."),
    ("Movement rules", "Goods-in hours of the customers", "frozen", "movement",
     lambda v: "; ".join("%s %s to %s" % (CHANNEL_WORDS[k], _clock(v[k]["open_hour"]), _clock(v[k]["close_hour"]))
                         for k in CHANNEL_WORDS),
     "A truck is booked to arrive inside these hours."),
    ("Movement rules", "Export", "frozen", "movement.export.road_days", lambda v: _n(v) + " days by road",
     "The importer abroad; the dairy's records stop at its door."),
    ("Laboratory", "Time to a result", "twin", "lab.method_hours", lambda v: _span(v["range"], "hours"),
     "A swab or product screen takes about two days."),
    ("Laboratory", "Checking a result", "twin", "lab.validation_minutes", lambda v: _span(v["range"], "minutes"),
     "The lab checks a result before it issues the report."),
    ("Laboratory", "Lab office hours", "twin", "lab.office",
     lambda v: "%s, %s to %s" % (", ".join(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][d] for d in v["weekdays"]),
                                 v["open"], v["close"]),
     "Reports go out in office hours only."),
    ("Laboratory", "Report ready outside office hours", "twin", "lab.after_hours_minutes",
     lambda v: "sent %s minutes after opening" % _span(v["range"]), "It waits for the next opening."),
    ("Laboratory", "Confirmed result", "twin", "lab.confirm_days", lambda v: _span(v["range"], "more days"),
     "A positive screen is confirmed by a second, slower test."),
    ("Laboratory", "Sample courier", "twin", "lab.courier",
     lambda v: "leaves %s; %s minutes on the road; analysis starts %s minutes later" % (
         v["sent"], _n(v["transit_minutes"]), _n(v["analysis_start_minutes"])),
     "One trip a day takes the samples to the contract laboratory."),
    ("Laboratory", "Floor-drain swabs", "twin", "sampling_findings.drain_listeria_spp_rate",
     lambda v: _pct(v["value"]) + " find Listeria species",
     "Listeria species (not L. monocytogenes) are found now and then in the floor drains of a dairy."),
    ("Cleaning", "Weekly deep clean", "twin", "cleaning.calendar",
     lambda v: "; ".join("%s %s" % (k, d) for k, d in v.items()),
     "One machine a night after the last shift, Monday to Friday."),
    ("Cleaning", "Deep clean", "twin", "cleaning.deep",
     lambda v: "starts %s; %s minutes" % (v["start"], _n(v["minutes"])), "The machine is taken apart."),
    ("Cleaning", "Daily full clean", "twin", "cleaning.daily_full",
     lambda v: "starts %s; %s minutes" % (v["start"], _span(v["minutes"])),
     "The wet clean of each slicer after the last shift."),
    ("Cleaning", "Short clean", "twin", "cleaning.short",
     lambda v: "starts %s; %s minutes" % (v["start"], _span(v["minutes"])),
     "Between the two shifts. It is not a verified clean."),
    ("Cleaning", "Offcut sheets", "twin", "offcut_sheets.missing_share", lambda v: _pct(v["value"]) + " missing",
     "The paper sheet that says which offcuts went into a grated lot is sometimes missing."),
)


# rows keyed at a whole section carry only the keys they show (the frozen file's sections also hold figures the
# engine does not use)
ASSUMPTION_RAW = {
    "Vats": lambda v: {k: v[k] for k in ("vats", "make_lot_vat_hours", "make_lot_wash_minutes")},
    "Trucks": lambda v: {k: v[k] for k in ("truck_pallets", "truck_load_minutes")},
    "Goods-in hours of the customers": lambda v: {c: {k: v[c][k] for k in ("open_hour", "close_hour")}
                                                   for c in CHANNEL_WORDS},
    "Split of a sliced lot": lambda v: {"split_share": v["split_share"]},
    "Split of a grated lot": lambda v: {"split_share": v["split_share"]},
}


def _assumption_row(group, label, name, key, data, text, plain):
    entry = data
    for part in key.split("."):
        entry = entry[part]
    row = {"group": group, "label": label, "value": text(entry), "plain": plain,
           "source": ASSUMPTION_NAMES[name] + " " + key, "url": None,
           "raw": ASSUMPTION_RAW[label](entry) if label in ASSUMPTION_RAW else entry,
           "source_table": ASSUMPTION_NAMES[name], "source_record_id": key}
    if isinstance(entry, dict) and isinstance(entry.get("source"), str):
        row["source"] = entry["source"]
        if isinstance(entry.get("url"), str) and entry["url"].startswith("https://"):
            row["url"] = entry["url"]
    return row


def assumptions():
    """The engine's own assumptions as rows for the page's tables: group, label, value, plain words, source.
    Each row names the file and the key it was read from (source_table, source_record_id) and carries the keyed
    entry itself (raw). A file or key that is missing gives no row and a line in gaps."""
    files, rows, gaps = {}, [], []
    for name, path in ASSUMPTION_FILES.items():
        try:
            files[name] = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            gaps.append(ASSUMPTION_NAMES[name] + " could not be read")
    for group, label, name, key, text, plain in ASSUMPTION_ROWS:
        if name not in files:
            continue
        try:
            rows.append(_assumption_row(group, label, name, key, files[name], text, plain))
        except (KeyError, IndexError, TypeError, ValueError):
            gaps.append("%s %s is not as expected: no row '%s'" % (ASSUMPTION_NAMES[name], key, label))
    twin = files.get("twin", {})
    for i, c in enumerate(twin.get("customers") or []):
        try:
            where = ("%s km, %s by road" % (_n(c["road_km"]), _hours(c["drive_hours"]))
                     if c.get("road_km") is not None and c.get("drive_hours") is not None else
                     "%s days by road" % _n(files["frozen"]["movement"]["export"]["road_days"]))
            rows.append({
                "group": "The customers",
                "label": c["name"] + (", " + c["town"] if c.get("town") and c["town"] not in c["name"] else ""),
                "value": "%s of the %s packs; %s" % (_pct(c["share"]), CHANNEL_WORDS[c["channel"]], where),
                "plain": "A fictional customer of the %s channel." % CHANNEL_WORDS[c["channel"]],
                "source": ASSUMPTION_NAMES["twin"] + " customers", "url": None,
                "raw": {k: c.get(k) for k in ("place_id", "channel", "name", "town", "road_km", "drive_hours", "share")},
                "source_table": ASSUMPTION_NAMES["twin"], "source_record_id": "customers.%d" % i})
        except (KeyError, TypeError, ValueError):
            gaps.append("%s customers.%d is not as expected" % (ASSUMPTION_NAMES["twin"], i))
    return {"rows": rows,
            "files": [{"file": ASSUMPTION_NAMES[name], "version": files[name].get("version")} for name in files],
            "not_listed": ASSUMPTIONS_NOT_LISTED, "gaps": gaps}
