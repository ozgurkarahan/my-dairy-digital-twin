"""Deterministic, read-only rules over synthetic tracking records.

Select a database with query_records.use_db(path). All times use its minute-ISO
as-of contract. No simulator answers, case decisions or display windows are read.

Review fixes (15 November 2026, decisions of the lead):
1. The affected window starts at the last verified clean completed before the
   sample was taken (swab) or before the named pack lot's run started (pack).
2. A scope never shrinks by itself: whether a clean is verified is fixed as
   known at the trigger's first report time; later evidence that would narrow
   the scope is reported in ``narrowing_available`` for a person to decide.
3. Only a production hold effective at or after the first report time, and not
   lifted, ends the window.
4. A positive grated pack walks back through its offcut links (sources become
   suspect); with no offcut sheet, the feeding lines' lots become uncertain.
5. Offcuts from an affected lot contaminate the grater: every lot grated on it
   from then until its next verified clean is affected.
6. Uncertain grated lots: open upper bound unless the equipment master records
   ``offcut_max_keep_hours``.
7. A verified clean is tested exactly (docs/decision-lab-testing.md section 2).
8. Product contact comes from the equipment master and the site as well as the
   zone; a missing zone on a product-contact machine site counts as contact.
9. Layout source reported; an empty master is an error; deterministic merging;
   ``clearance_available`` for suspects whose follow-ups are all negative.
"""

from collections import defaultdict, deque
from datetime import datetime, timedelta
import json
from pathlib import Path  # noqa: F401  (tests patch twin_rules.Path.open)

try:
    from . import twin_paths as paths
except ImportError:
    import twin_paths as paths
import query_records as records  # frozen old simulator, found through twin_paths


# docs/decision-lab-testing.md section 2: a deep clean, checked before the start
# visually and with a surface hygiene test, then the three-site swab of the
# first run after it, all negative. Exact recorded check values only.
CHECK_PASSES = {
    "visual_and_surface_hygiene_test_pass": frozenset({"visual", "surface_hygiene_test"}),
    "visual_pre_start_check_pass": frozenset({"visual"}),
    "surface_hygiene_test_pass": frozenset({"surface_hygiene_test"}),
}
REQUIRED_CHECKS = frozenset({"visual", "surface_hygiene_test"})
# Section 1 of the same note: three sites on each slicer and on the grater.
REQUIRED_SWAB_SITES = {
    "sliced": ("blade", "infeed belt", "outfeed chute"),
    "grated": ("drum", "infeed belt", "outfeed chute"),
}
# Sites on or next to a machine that do not touch the cheese (zone 2 list).
NON_CONTACT_SITES = frozenset({"frame", "control panel", "underside of infeed belt", "motor housing"})
LAYOUT_FROM_MASTER = "trk_equipment (equipment master in the records)"
LAYOUT_FROM_FALLBACK = ("assumptions.json fallback: this old fixture has no equipment master; "
                        "only the plant layout is read from it")
HOLD_LIFT_EVENTS = ("production_hold_lifted", "production_resumed")


def _has_master():
    return bool(records._conn().execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='trk_equipment'").fetchone())


def plant_layout_source():
    """Say where plant_layout() reads the layout from for the selected database."""
    return LAYOUT_FROM_MASTER if _has_master() else LAYOUT_FROM_FALLBACK


def plant_layout(as_of=None):
    """Read the effective tracking master; older fixtures lack this table.

    An existing master with no row visible at ``as_of`` is an error, never an
    empty layout. ``offcut_max_keep_hours`` is returned only when the master
    (or the fallback) records it.
    """
    at = records._check_asof(as_of or "9999-12-31T23:59")
    conn = records._conn()
    if _has_master():
        # _visible's fixed table allow-list predates this tracking master.
        rows = conn.execute(
            "SELECT r.* FROM trk_equipment r LEFT JOIN "
            "(SELECT DISTINCT source_table, supersedes FROM trk_equipment "
            "WHERE supersedes IS NOT NULL AND t_recorded <= ?) s "
            "ON s.source_table=r.source_table AND s.supersedes=r.source_record_id "
            "WHERE r.t_recorded <= ? AND s.supersedes IS NULL "
            "AND r.valid_from <= ? AND (r.valid_to IS NULL OR r.valid_to > ?) "
            "ORDER BY r.line_id", (at, at, at, at)).fetchall()
        if not rows:
            raise ValueError("The equipment master trk_equipment exists but has no row visible and "
                             "valid at %s; the plant layout cannot be read from these records." % at)
        layout = {}
        for r in rows:
            if r["line_id"] in layout:
                raise ValueError("Overlapping equipment master rows for " + r["line_id"])
            layout[r["line_id"]] = {
                "hall": r["hall"], "kind": r["kind"], "machine": r["machine_id"],
                "feeders": json.loads(r["offcut_feeders"]),
            }
            if "offcut_max_keep_hours" in r.keys() and r["offcut_max_keep_hours"] is not None:
                layout[r["line_id"]]["offcut_max_keep_hours"] = float(r["offcut_max_keep_hours"])
        return layout
    with paths.LEGACY_ASSUMPTIONS.open(encoding="utf-8") as f:
        lines = json.load(f)["plant"]["lines"]
    layout = {}
    for r in lines:
        layout["LN-%s" % r["line"]] = {
            "hall": r["hall"], "kind": r["product"],
            "machine": "SL-%s" % r["slicer"] if r["slicer"] else "GR-%s" % r["line"],
            "feeders": ["LN-%s" % n for n in r.get("offcuts_from_lines", [])],
        }
        if r.get("offcut_max_keep_hours") is not None:
            layout["LN-%s" % r["line"]]["offcut_max_keep_hours"] = float(r["offcut_max_keep_hours"])
    return layout


def _key(row):
    return json.dumps(row, sort_keys=True, ensure_ascii=True, default=sorted)


def _named(table, where=""):
    """``where`` for the frozen as-of read, naming the same rows by their row_id.

    query_records._visible lets SQLite find its rows through the t_recorded index. At a
    clock near the end of the records that is every row of the table, fetched one by one
    in recorded order, whatever the condition (measured in the twin's files: 0.6 to 1.6 s
    for one read of trk_events, even one that returns thirty rows). Asked instead for the
    rows whose row_id meets the same condition, SQLite passes over the table once and
    fetches only those rows. row_id is the primary key of every tracking table, so the
    rows are the same, and the frozen read still applies the as-of rule and its order.
    """
    return "row_id IN (SELECT row_id FROM %s WHERE %s)" % (table, where or "1")


def _visible(table, as_of, where="", params=()):
    """query_records._visible: the same rows in the same order (see _named)."""
    return records._visible(table, as_of, _named(table, where), params)


def _rows(table, as_of, where="", params=()):
    return sorted(_visible(table, as_of, where, params), key=_key)


# Bound values per statement: under 999, the limit of old SQLite builds. Past IN_CHUNKS
# statements one unfiltered read is cheaper than many filtered ones.
IN_CHUNK, IN_CHUNKS = 900, 4


def _parts(values, size=IN_CHUNK):
    """The values in statement-sized parts, or None when the choice cannot be made in SQL.

    Only text is compared in SQL: there SQLite and Python agree exactly; anything
    else (None, a number) is compared in Python as before.
    """
    wanted = set(values)
    if len(wanted) > size * IN_CHUNKS or not all(isinstance(v, str) for v in wanted):
        return None
    ordered = sorted(wanted)
    return [ordered[n:n + size] for n in range(0, len(ordered), size)]


def _rows_in(table, as_of, where, column, values, params=()):
    """The rows of ``_rows(table, as_of, where)`` whose ``column`` is one of ``values``, in the same order.

    The choice is made in SQL, so that following a few lots does not fetch, parse and
    sort a whole table.
    """
    parts = _parts(values)
    if parts is None:
        wanted = set(values)
        return [r for r in _rows(table, as_of, where, params) if r[column] in wanted]
    found = []
    for part in parts:
        found += _visible(
            table, as_of, "(%s) AND %s IN (%s)" % (where or "1", column, ",".join("?" * len(part))),
            tuple(params) + tuple(part))
    return sorted(found, key=_key)


def _detail(row):
    return row.get("detail") or {}


def _plus(t, minutes):
    return (datetime.fromisoformat(t) + timedelta(minutes=minutes)).isoformat(timespec="minutes")


def _hall(value):
    return "HALL-" + str(value).removeprefix("HALL-")


def _reports(as_of):
    latest = {}
    for r in _rows("trk_evidence", as_of, "kind IN ('swab_result','product_result')"):
        sid = _detail(r).get("sample") or r["report_id"]
        rank = (r["t_recorded"], r.get("version") or 0, _key(r))
        if sid not in latest or rank > latest[sid][0]:
            latest[sid] = (rank, r)
    return [v[1] for _, v in sorted(latest.items())]


def _zone(detail):
    """Normalise the recorded zone (1 and "1" are the same); None if missing or unreadable."""
    z = detail.get("zone")
    if z is None or isinstance(z, bool):
        return None
    try:
        return int(str(z).strip())
    except ValueError:
        return None


def _negative(result, product=False):
    """Exact negative: the result and, for a swab, the Listeria spp. field.

    A missing listeria_spp field is not read as not detected.
    """
    if result.get("value", result.get("result")) != "not_detected":
        return False
    return product or _detail(result).get("listeria_spp") == "not_detected"


def _contact(r, machines):
    """Product contact of a swab result from zone, equipment master and site."""
    d = _detail(r)
    zone = _zone(d)
    site = str(d.get("site") or "").strip().lower()
    kind = machines.get(r["subject_id"])
    by_master = bool(kind) and site not in NON_CONTACT_SITES
    notes = []
    if zone is None and by_master:
        notes.append("Zone not recorded; the site is on a product-contact machine (%s), so it is "
                     "treated as product contact (safe side)." % r["subject_id"])
    elif zone is None:
        notes.append("Zone not recorded.")
    elif zone != 1 and by_master:
        notes.append("Recorded zone %s conflicts with the equipment master: %s %s touches the "
                     "product; treated as product contact (safe side)." % (zone, r["subject_id"], site))
    basis = ["zone 1"] if zone == 1 else []
    if by_master:
        basis.append("equipment master: %s is a %s machine, site %s"
                     % (r["subject_id"], "slicer" if kind == "sliced" else "grater", site or "not recorded"))
    return {"product_contact": zone == 1 or by_master, "zone": zone, "zone_missing": zone is None,
            "contact_basis": basis, "notes": notes}


def _classification(r, machines):
    d = _detail(r)
    if r["value"] != "detected" and d.get("listeria_spp") != "detected":
        return None, {}
    if r["kind"] == "product_result":
        return "alarm", {"product_contact": None, "zone": None, "zone_missing": False,
                         "contact_basis": ["finished pack"], "notes": []}
    contact = _contact(r, machines())
    return ("alarm" if contact["product_contact"] else "finding"), contact


def detect(as_of):
    """Return visible positive lab results, marked ``alarm`` or ``finding``.

    Negative/waiting results are omitted. Each item retains the current evidence
    row, sample/report IDs, equipment or lot, and its visible recorded time.
    Superseding negative reports remove a formerly presumptive alarm. A swab is
    product contact when its zone is 1 or the equipment master lists its
    machine (slicer or grater) and the site touches the product; a missing zone
    on such a site is treated as contact and said in ``notes``.
    """
    records._check_asof(as_of)
    cache = {}

    def machines():
        # Read the layout only when a positive swab needs it.
        if "m" not in cache:
            cache["m"] = {e["machine"]: e["kind"] for e in plant_layout(as_of).values()}
        return cache["m"]

    out = []
    for r in _reports(as_of):
        classification, contact = _classification(r, machines)
        if classification:
            d = _detail(r)
            out.append({
                "classification": classification,
                "sample_id": d.get("sample"), "report_id": r["report_id"],
                "kind": r["kind"], "equipment": r["subject_id"] if r["kind"] == "swab_result" else None,
                "lot_id": r["subject_id"] if r["kind"] == "product_result" else d.get("lot"),
                "t_recorded": r["t_recorded"], "evidence": r, **contact,
            })
    return sorted(out, key=lambda x: (x["t_recorded"], x["report_id"], x["sample_id"] or ""))


UNDER_REVIEW_WHY = ("Ran on %s before the window, that is before its last verified deep clean: not tied by the "
                    "records, but not cleared by evidence either; under review by the QA manager")
FINDING_PROPOSAL = ("? Proposed by rule: re-clean %s and take a new swab of it and of the sites around it. "
                    "A person decides. No case and no hold: the site does not touch the product.")


def _under_review(group):
    return group["g"] == "clear" and group["why"].startswith(UNDER_REVIEW_WHY.split("%s")[0])


def finding_follow_up(finding, as_of, reports=None):
    """What a person is asked to do about a finding away from product (#188), from the records only.

    The latest swab of the same machine and site taken after the finding decides the state: none
    yet (re-clean and re-swab proposed), not detected, or detected again (raise it to the QA
    manager). Nothing is held and no scope is drawn.
    """
    detail = _detail(finding["evidence"])
    site, place = detail.get("site"), finding.get("equipment")
    where = " ".join(x for x in (str(site or "the site"), "of " + place if place else "") if x)
    taken = finding["evidence"]["t_event"]
    later = [r for r in (_reports(as_of) if reports is None else reports)
             if r["kind"] == "swab_result" and r["subject_id"] == place
             and _detail(r).get("site") == site and r["t_event"] > taken]
    out = {"proposal": FINDING_PROPOSAL % where, "state": "open", "reswab": None}
    if later:
        last = max(later, key=lambda r: (r["t_event"], r["t_recorded"]))
        out["reswab"] = {"sample_id": _detail(last).get("sample"), "taken": last["t_event"],
                         "t_recorded": last["t_recorded"], "stage": last.get("stage")}
        if _negative(last):
            out["state"] = "re-swabbed: not detected"
        else:
            out["state"] = "re-swabbed: detected again; raise it to the QA manager"
    return out


def alarms_read(as_of):
    """The read ``alarms``: ``detect`` with each finding's ``follow_up`` (#188)."""
    found = detect(as_of)
    reports = _reports(as_of) if any(a["classification"] == "finding" for a in found) else []
    return [dict(a, follow_up=finding_follow_up(a, as_of, reports)) if a["classification"] == "finding" else a
            for a in found]


def _first_report_time(row):
    # Read older snapshots through the same visibility rule, never hidden rows.
    # Only the report's origin time survives; obsolete verdicts are not returned.
    first = row["t_recorded"]
    while row.get("supersedes"):
        before = (datetime.fromisoformat(first) - timedelta(minutes=1)).isoformat(timespec="minutes")
        previous = _rows("trk_evidence", before, "report_id=?", (row["report_id"],))
        if not previous:
            break
        row = max(previous, key=lambda r: (r["t_recorded"], r.get("version") or 0, _key(r)))
        first = row["t_recorded"]
    return first


def _clean_verification(c, required_sites):
    """Exact test of one clean. Returns (reasons it is not verified, known_at, evidence)."""
    reasons = []
    if c["clean_type"] != "deep":
        reasons.append("not a deep clean")
    if not c["t_end"]:
        reasons.append("clean not completed")
    if not c["signed_by"]:
        reasons.append("clean not signed")
    if not c["steps"] or c["steps_not_signed"]:
        reasons.append("cleaning steps missing or not signed")
    passed, evidence, known = set(), [], [c.get("t_recorded_end") or c.get("t_recorded") or ""]
    for r in c["pre_start_checks"]:
        got = CHECK_PASSES.get(r["value"])
        if got is None:
            reasons.append("pre-start check not passed: %s" % r["value"])
        else:
            passed |= got
            evidence.append("check %s: %s" % (r["source_record_id"], r["value"]))
            known.append(r["t_recorded"])
    for need in sorted(REQUIRED_CHECKS - passed):
        reasons.append("required pre-start check missing: %s" % need)
    latest = {}
    for s in c["linked_swab_results"]:
        sid = _detail(s).get("sample") or s["report_id"]
        rank = (s["t_recorded"], s.get("version") or 0, _key(s))
        if sid not in latest or rank > latest[sid][0]:
            latest[sid] = (rank, s)
    negative_sites = set()
    for sid, (_, s) in sorted(latest.items()):
        site = str(_detail(s).get("site") or "").strip().lower()
        if c["t_end"] and s["t_event"] < c["t_end"]:
            reasons.append("check swab %s taken before the clean ended" % sid)
        elif not _negative(s):
            reasons.append("check swab %s at %s is not an exact negative (result %s, Listeria spp. %s)"
                           % (sid, site or "unknown site", s["value"], _detail(s).get("listeria_spp", "missing")))
        else:
            negative_sites.add(site)
            evidence.append("swab %s (%s): not detected" % (sid, site))
            known.append(s["t_recorded"])
    if required_sites is None:
        reasons.append("required swab sites unknown for this machine")
    else:
        for site in required_sites:
            if site not in negative_sites:
                reasons.append("no negative check swab reported at %s" % site)
    return reasons, max(known), sorted(evidence)


class _Context:
    """Per-call cache: the same as_of rule, read once."""

    def __init__(self, as_of, layout):
        self.as_of, self.layout = as_of, layout
        self.kinds = {e["machine"]: e["kind"] for e in layout.values()}
        self._cleans = {}

    def verified_cleans(self, machine, at):
        if (machine, at) not in self._cleans:
            sites = REQUIRED_SWAB_SITES.get(self.kinds.get(machine))
            out = []
            for c in records.cip_cleans(machine, None, None, at):
                for field in ("pre_start_checks", "linked_swab_results"):
                    c[field] = sorted(c[field], key=_key)
                reasons, known_at, evidence = _clean_verification(c, sites)
                if not reasons:
                    out.append(dict(c, verified_known_at=known_at, verification_evidence=evidence))
            self._cleans[(machine, at)] = sorted(out, key=lambda c: (c["t_end"], c["clean_id"]))
        return self._cleans[(machine, at)]


def _verified_cleans(machine, as_of):
    """Verified cleans of one machine as visible at as_of (exact test)."""
    return _Context(as_of, plant_layout(as_of)).verified_cleans(machine, as_of)


def clean_verification(clean, as_of):
    """Public wrapper (stage 7 agent reading): the rule's exact test of one clean from
    ``records.cip_cleans``, as visible at ``as_of``. Same test as the scope uses."""
    kinds = {e["machine"]: e["kind"] for e in plant_layout(as_of).values()}
    c = dict(clean)
    for field in ("pre_start_checks", "linked_swab_results"):
        c[field] = sorted(c[field], key=_key)
    reasons, known_at, evidence = _clean_verification(c, REQUIRED_SWAB_SITES.get(kinds.get(c["equipment"])))
    return {"verified": not reasons, "reasons": reasons, "known_at": known_at if not reasons else None,
            "evidence": evidence}


def _runs(as_of, layout=None):
    """Pack-lot runs. Several start/end records combine by time: earliest start,
    latest end, the line of the earliest start. With a layout, ``machines`` adds
    the machine of each line the lot ran on (line to machine, equipment master)."""
    lots = {r["lot_id"]: r for r in _rows("trk_lots", as_of, "lot_type='pack_lot'")}
    starts, ends, equipment = defaultdict(list), defaultdict(list), defaultdict(set)
    for e in _rows("trk_events", as_of, "subject_type='pack_lot' AND event_type IN ('run_start','run_end')"):
        (starts if e["event_type"] == "run_start" else ends)[e["subject_id"]].append(e)
    for e in _rows("trk_links", as_of, "link_type='ran_on' AND from_type='pack_lot'"):
        equipment[e["from_id"]].add(e["to_id"])
    runs = {}
    # Include open runs: a pack-lot row is not recorded until the run ends.
    for i in sorted(starts):
        first = min(starts[i], key=lambda e: (e["t_event"], _key(e)))
        run = {"start": first["t_event"], "end": max((e["t_event"] for e in ends[i]), default=None),
               "equipment": set(equipment[i]), "line": first["location_id"], "lot": lots.get(i)}
        if layout is not None:
            lines = {e for e in run["equipment"] if e in layout}
            if run["line"] in layout:
                lines.add(run["line"])
            run["lines"] = lines
            run["machines"] = ({e for e in run["equipment"] if e not in layout and not e.startswith("LN-")}
                               | {layout[line]["machine"] for line in lines})
        runs[i] = run
    return runs


def _lifted(hold, lifts, as_of):
    if hold.get("status") not in (None, "stopped"):
        return True
    lifted_at = _detail(hold).get("t_lifted")
    if lifted_at and lifted_at <= as_of:
        return True
    return hold["source_record_id"] in lifts


def _last_before(cleans, cutoff):
    found = [c for c in cleans if c["t_end"] < cutoff]
    return found[-1] if found else None


def _window(ctx, machine, origin, cutoff, has_master):
    as_of, runs = ctx.as_of, ctx.runs
    current = ctx.verified_cleans(machine, as_of)
    still = {c["clean_id"] for c in current}
    # Fixed as known at the first report; later evidence may only widen it: a
    # clean counts if it was verified then and is still verified now.
    clean = _last_before([c for c in current if c["clean_id"] in
                          {k["clean_id"] for k in ctx.verified_cleans(machine, origin)} & still], cutoff)
    now = _last_before(current, cutoff)
    narrowing = now if now and (clean is None or now["t_end"] > clean["t_end"]) else None
    on_machine = [(i, r) for i, r in runs.items() if machine in r["machines"]]
    latest = max(on_machine, key=lambda p: (p[1]["start"], p[0]), default=None)
    targets = {machine}
    for line, equipment in ctx.layout.items():
        if equipment["machine"] == machine:
            targets.update((line, _hall(equipment["hall"])))
    # One read for the holds and their lifts (they were two full reads of the events per machine).
    stops = _rows("trk_events", as_of, "event_type IN (%s)" % ",".join("?" * (1 + len(HOLD_LIFT_EVENTS))),
                  ("production_hold",) + HOLD_LIFT_EVENTS)
    lifts = {r["ref_id"] or r["source_record_id"]
             for r in stops if r["event_type"] in HOLD_LIFT_EVENTS and r["t_event"] <= as_of}
    # Only a hold effective at or after the first report, and not lifted, ends it.
    holds = [r for r in stops if r["event_type"] == "production_hold"
             and r["source_table"] == "mes_production_holds"
             and r["subject_id"] in targets and origin <= r["t_event"] <= as_of
             and not _lifted(r, lifts, as_of)]
    stop = min(holds, key=lambda r: (r["t_event"], _key(r)), default=None)
    # Legacy fixtures have no lasting-stop record: preserve their run-end bound.
    # In the twin, a shift ending is not a lasting stop; only a production hold is.
    end = stop["t_event"] if stop else (
        as_of if has_master else latest[1]["end"] if latest and latest[1]["end"] else as_of)
    basis = ("last verified deep clean completed before %s (%s), verification as known at the "
             "first report %s" % ("the sample was taken" if ctx.named is None else
                                  "the named pack lot's run started", cutoff, origin))
    return {"machine": machine, "from": clean["t_end"] if clean else None,
            "to": min(end, as_of), "running": bool(not stop and latest and not latest[1]["end"]),
            "clean": clean, "from_basis": basis if clean else
            "no verified clean before %s known at the first report %s; lower bound open" % (cutoff, origin),
            "cutoff": cutoff,
            "stop_basis": stop if stop else (
                "latest visible run_end" if not has_master and latest and latest[1]["end"] else None),
            "_narrowing": narrowing}


def _combine(windows):
    """Earliest start (open first), latest end: independent of loop order."""
    froms = [w["from"] for w in windows]
    return {"machines": sorted({w["machine"] for w in windows}),
            "from": None if None in froms else min(froms), "to": max(w["to"] for w in windows)}


def _grater_windows(ctx, affected, narrow):
    """Item 5: a grater that took offcuts of affected lots stays contaminated
    until its next verified clean. A clean verified only after the first report
    ends the automatic window when its verification became known (the scope
    never shrinks); ending it at the clean itself is offered as a narrowing."""
    out = []
    for line, equipment in sorted(ctx.layout.items()):
        if not equipment["feeders"]:
            continue
        machine = equipment["machine"]
        fed = sorted((r["start"], i) for i, r in ctx.runs.items()
                     if machine in r["machines"] and ctx.sources[i] & affected)
        if not fed:
            continue
        start, first = fed[0]
        clean = next((c for c in ctx.verified_cleans(machine, ctx.as_of) if c["t_end"] > start), None)
        entry = {"line": line, "machine": machine, "from": start, "first_lot": first,
                 "offcut_sources": sorted(ctx.sources[first] & affected), "clean_id": None,
                 "clean_end": None, "verified_known_at": None, "to": None}
        if clean:
            late = clean["verified_known_at"] > ctx.origin
            end = clean["t_end"] if (machine in narrow or not late) else max(clean["t_end"], clean["verified_known_at"])
            entry.update(clean_id=clean["clean_id"], clean_end=clean["t_end"],
                         verified_known_at=clean["verified_known_at"], to=end,
                         basis="next verified grater clean %s" % clean["clean_id"] + (
                             "; its verification became known after the first report, so the window "
                             "ends when it became known" if late and machine not in narrow else ""))
            entry["_narrowing"] = clean if late and machine not in narrow and end > clean["t_end"] else None
        else:
            entry.update(basis="no verified grater clean visible after the offcuts; window open to as_of",
                         _narrowing=None)
        out.append(entry)
    return out


def _in_grater(entry, start, as_of):
    return entry["from"] <= start and (start < entry["to"] if entry["to"] else start <= as_of)


def _assign(ctx, windows, narrow=frozenset()):
    """Classify every visible run. Returns groups and the bounds used."""
    runs, layout, sources, as_of = ctx.runs, ctx.layout, ctx.sources, ctx.as_of
    direct = defaultdict(list)
    for i, r in runs.items():
        for w in windows:
            if (w["machine"] in r["machines"] and (not w["from"] or r["start"] > w["from"])
                    and r["start"] <= w["to"]):
                direct[i].append(w)
    reasons = {}
    for i, ws in sorted(direct.items()):
        span = _combine(ws)
        why = "Ran on %s after its last verified deep clean" % " and ".join(span["machines"])
        if any(not w["clean"] for w in ws):
            why += "; no verified clean is visible, so the lower bound is open"
        reasons[i] = (why, sorted({w["clean"]["clean_id"] for w in ws if w["clean"]}))
    graters = []
    while True:
        before = len(reasons)
        changed = True
        while changed:
            changed = False
            for i in sorted(runs):
                if i not in reasons and sources[i] & reasons.keys():
                    reasons[i] = ("Offcut record names affected lots", sorted(sources[i] & reasons.keys()))
                    changed = True
        graters = _grater_windows(ctx, set(reasons), narrow)
        for g in graters:
            for i in sorted(runs):
                if i not in reasons and g["machine"] in runs[i]["machines"] and _in_grater(g, runs[i]["start"], as_of):
                    reasons[i] = ("Grated on %s after offcuts of affected lots went through it (from %s, lot %s), "
                                  "with no verified grater clean in between" % (g["machine"], g["from"], g["first_lot"]),
                                  sorted([g["first_lot"]] + ([g["clean_id"]] if g["clean_id"] else [])))
        if len(reasons) == before:
            break
    # Item 6: grated lots with a missing offcut sheet.
    bounds = []
    for line, equipment in sorted(layout.items()):
        if not equipment["feeders"]:
            continue
        for w in windows:
            if not any(runs[i]["line"] in equipment["feeders"] and any(x["machine"] == w["machine"] for x in direct[i])
                       for i in direct):
                continue
            keep = equipment.get("offcut_max_keep_hours")
            to = _plus(w["to"], int(round(keep * 60))) if keep is not None else None
            bounds.append({
                "line": line, "machine": equipment["machine"], "alarm_machine": w["machine"],
                "from": w["from"], "to": to, "effective_to": min(to, as_of) if to else as_of,
                "basis": ("recorded maximum offcut keeping time of %g hours after the end of the affected "
                          "window (equipment master)" % keep) if keep is not None else
                         ("no maximum offcut keeping time is recorded in the equipment master; upper bound "
                          "open to as_of (a grater clean does not destroy offcuts kept in the cold store)"),
                "clean_id": None,
            })
    uncertain = {}
    for i, r in runs.items():
        if i in reasons or not layout.get(r["line"], {}).get("feeders") or sources[i]:
            continue
        if any(b["line"] == r["line"] and (not b["from"] or r["start"] >= b["from"])
               and r["start"] <= b["effective_to"] for b in bounds):
            uncertain[i] = ("Offcut record missing; made on a grater line at or after the start of the affected "
                            "feeding window and within its upper bound", [])
    named, named_bound, ties = ctx.named, None, set()
    if named:
        # Item 4: walk back from a positive grated pack through its offcut links.
        back, queue = set(), deque(sorted(sources[named]))
        while queue:
            j = queue.popleft()
            if j not in back:
                back.add(j)
                queue.extend(sorted(sources[j]))
        nrun = runs.get(named)
        nline = layout.get(nrun["line"], {}) if nrun else {}
        if nrun and nline.get("feeders") and not sources[named]:
            keep = nline.get("offcut_max_keep_hours")
            low = _plus(nrun["start"], -int(round(keep * 60))) if keep is not None else None
            high = nrun["end"] or as_of
            named_bound = {"lot": named, "feeding_lines": sorted(nline["feeders"]), "from": low, "to": high,
                           "basis": ("recorded maximum offcut keeping time of %g hours before the grated lot's run"
                                     % keep) if keep is not None else
                                    "no maximum offcut keeping time is recorded; lower bound open"}
            for i, r in runs.items():
                if (i != named and i not in reasons and r["line"] in nline["feeders"]
                        and r["start"] <= high and (low is None or r["start"] >= low)):
                    uncertain[i] = ("The positive grated pack %s has no offcut sheet; this lot was made on a "
                                    "feeding line in the period its offcuts could come from" % named, [named])
        ties = (set(reasons) | {i for i in runs if i != named and ctx.makes[i] & ctx.makes[named]} | back) - {named}
    groups = {}
    for i, r in runs.items():
        earlier = sorted(w["machine"] for w in windows
                         if w["from"] and w["machine"] in r["machines"] and r["start"] <= w["from"])
        if ctx.first and i == named:
            g, why, ev = "affected", "Positive finished-pack report names this lot", [ctx.report_id]
        elif ctx.first and i in ties:
            g = "suspect"
            if i in back:
                why, ev = "Offcut sheet of the positive grated pack names this lot as a source; machine source not confirmed", [named]
            else:
                why = "Production records tie this lot to the positive pack; machine source not confirmed"
                ev = sorted((ctx.makes[i] & ctx.makes[named]) or
                            ({w["machine"] for w in direct[i]} if i in direct else sources[i] or reasons.get(i, ("", []))[1]))
        elif i in reasons:
            g, (why, ev) = "affected", reasons[i]
        elif named and i == named:
            g, why, ev = "affected", "Positive finished-pack report names this lot", [ctx.report_id]
        elif i in uncertain:
            g, (why, ev) = "uncertain", uncertain[i]
        elif i in ties:
            g, why = "suspect", ("Tied to the positive pack by production records; not cleared automatically: "
                                 "a person decides on the follow-up evidence")
            ev = sorted(ctx.makes[i] & ctx.makes[named]) or ([named] if i in back else [])
        elif earlier:
            # #178: the last verified clean starts the assessment, it is not a proof that earlier lots are safe.
            g, why, ev = "clear", UNDER_REVIEW_WHY % " and ".join(earlier), []
        elif ctx.first:
            g, why, ev = "clear", "No shared slicer, make-lot or recorded offcuts with the positive lot", []
        elif layout.get(r["line"], {}).get("feeders"):
            if sources[i]:
                g, why, ev = "clear", "Offcut record names only clear lots", sorted(sources[i])
            elif any(b["line"] == r["line"] for b in bounds):
                g, why, ev = "clear", "Production time outside the affected feeding window", []
            else:
                g, why, ev = "clear", "No affected feeding line", []
        else:
            g, why, ev = "clear", "No alarm-machine or recorded offcut tie in the verified-clean window", []
        groups[i] = {"g": g, "why": why, "evidence": list(ev)}
    return groups, bounds, graters, named_bound


def _public(entry):
    return {k: v for k, v in entry.items() if not k.startswith("_")}


def _diff(auto, alt):
    cleared = sorted(i for i, v in auto.items() if v["g"] != "clear" and alt.get(i, {}).get("g") == "clear")
    moved = {i: [v["g"], alt[i]["g"]] for i, v in sorted(auto.items())
             if i in alt and alt[i]["g"] not in (v["g"], "clear")}
    return cleared, moved


def _clearance(ctx, suspects):
    """Item 9d: suspect lots whose every linked follow-up sample is back negative."""
    if not suspects:
        return []
    samples = sorted((s for s in records.lims_samples(None, ctx.origin, ctx.as_of, ctx.as_of)
                      if s["programme"] == "follow_up"), key=lambda s: s["sample_id"])
    out = []
    for i in suspects:
        r = ctx.runs[i]
        linked_to = r["machines"] | r["lines"]
        linked = [s for s in samples if s["equipment"] in linked_to or s["lot_id"] == i]
        if not linked:
            continue
        if all(s["latest_result"] and _negative(s["latest_result"], s["sample_type"] == "product")
               for s in linked):
            out.append({"lot_id": i, "samples": [s["sample_id"] for s in linked],
                        "reports": sorted(s["latest_result"]["report_id"] for s in linked),
                        "equipment": sorted({s["equipment"] for s in linked if s["equipment"]}),
                        "decision": "For a person to decide. The lot stays suspect until a person clears it."})
    return out


def scope(trigger, as_of):
    """Return groups, sorted category lists, counts, evidence and machine windows.

    ``trigger`` is a detect item, sample ID or report ID. It is revalidated at
    as_of; an invisible, cleared or non-alarm trigger gives an empty scope.
    ``suspect`` (unconfirmed source of a pack alarm) remains distinct from
    ``uncertain`` (a missing offcut sheet). Possible narrowing from later
    evidence is reported in ``narrowing_available``, never applied.
    """
    records._check_asof(as_of)
    identity = (trigger.get("sample_id") or trigger.get("report_id")) if isinstance(trigger, dict) else trigger
    alarms = [r for r in detect(as_of) if r["classification"] == "alarm"]
    current = next((r for r in alarms if identity and identity in (r["sample_id"], r["report_id"])), None)
    result = {"as_of": as_of, "trigger": current, "phase": None, "windows": [],
              "uncertainty_windows": [], "grater_windows": [], "named_pack_offcut_bound": None,
              "groups": {}, "affected": [], "uncertain": [], "suspect": [], "clear": [],
              "counts": {g: 0 for g in ("affected", "uncertain", "suspect", "clear")},
              "narrowing_available": [], "clearance_available": [], "under_review": [], "layout_source": None}
    if not current:
        return result
    layout = plant_layout(as_of)
    ctx = _Context(as_of, layout)
    ctx.runs = runs = _runs(as_of, layout)
    ctx.origin = origin = _first_report_time(current["evidence"])
    ctx.report_id = current["report_id"]
    ctx.named = named = current["lot_id"] if current["kind"] == "product_result" else None
    result["layout_source"] = plant_layout_source()
    if named:
        machines = set(runs[named]["machines"]) if named in runs else set()
        cutoff = runs[named]["start"] if named in runs else current["evidence"]["t_event"]
    else:
        machines, cutoff = {current["equipment"]}, current["evidence"]["t_event"]
    followups = [r for r in alarms if r["kind"] == "swab_result" and r["equipment"] in machines
                 and _detail(r["evidence"]).get("programme") == "follow_up"
                 and r["evidence"]["t_event"] >= origin]
    ctx.first = bool(named and not followups)
    result["phase"] = "pack_first" if ctx.first else "machine"
    result["confirmation"] = followups if named else []
    ctx.sources, ctx.makes = defaultdict(set), defaultdict(set)
    for e in _rows("trk_links", as_of, "link_type IN ('offcut_from','cut_from')"):
        (ctx.sources if e["link_type"] == "offcut_from" else ctx.makes)[e["to_id"]].add(e["from_id"])
    has_master = _has_master()
    windows = [_window(ctx, m, origin, cutoff, has_master) for m in sorted(machines)]
    groups, bounds, graters, named_bound = _assign(ctx, windows)
    result["windows"] = [_public(w) for w in windows]
    result["uncertainty_windows"] = bounds
    result["grater_windows"] = [_public(g) for g in graters]
    result["named_pack_offcut_bound"] = named_bound
    # Item 2: narrowing that later evidence would allow, for a person to decide.
    for n, w in enumerate(windows):
        clean = w["_narrowing"]
        if clean:
            alt = [dict(x, **{"from": clean["t_end"]}) if k == n else x for k, x in enumerate(windows)]
            cleared, moved = _diff(groups, _assign(ctx, alt)[0])
            result["narrowing_available"].append({
                "kind": "window start", "machine": w["machine"], "clean_id": clean["clean_id"],
                "clean_end": clean["t_end"], "verified_known_at": clean["verified_known_at"],
                "evidence": clean["verification_evidence"], "applied_from": w["from"],
                "would_be_from": clean["t_end"], "lots_cleared": cleared, "lots_regrouped": moved,
                "decision": "Not applied: the clean was verified after the first report. A person decides."})
    for g in graters:
        clean = g["_narrowing"]
        if clean:
            cleared, moved = _diff(groups, _assign(ctx, windows, frozenset({g["machine"]}))[0])
            result["narrowing_available"].append({
                "kind": "grater window end", "machine": g["machine"], "clean_id": clean["clean_id"],
                "clean_end": clean["t_end"], "verified_known_at": clean["verified_known_at"],
                "evidence": clean["verification_evidence"], "applied_to": g["to"],
                "would_be_to": clean["t_end"], "lots_cleared": cleared, "lots_regrouped": moved,
                "decision": "Not applied: the grater clean was verified after the first report. A person decides."})
    for i in sorted(groups):
        result["groups"][i] = groups[i]
        result[groups[i]["g"]].append(i)
    result["counts"] = {g: len(result[g]) for g in result["counts"]}
    result["under_review"] = [i for i in result["clear"] if _under_review(groups[i])]
    if named:
        result["clearance_available"] = _clearance(ctx, result["suspect"])
    return result


UPSTREAM_LINKS = ("cut_from", "made_from", "collected_from", "offcut_from", "drawn_from", "unloaded_into")


def trace(lots, as_of):
    """Trace selected packs upstream to farms and downstream to customer doors.

    Reverse ingredient traversal never turns forward at a shared ancestor:
    sibling lots, their pallets and their customers cannot enter this graph.
    Upstream offcut packs supply provenance, not additional downstream scope.

    Only what the trace can use is read: the upstream link types, the pallets of
    the selected lots, their loadings, their deliveries and the lot records of the
    nodes found (it used to read and sort every link, lot and delivery).
    """
    records._check_asof(as_of)
    selected = set([lots] if isinstance(lots, str) else lots)
    incoming, ordered = defaultdict(list), {}
    for e in _visible("trk_links", as_of, "link_type IN (%s)" % ",".join("?" * len(UPSTREAM_LINKS)),
                      UPSTREAM_LINKS):
        incoming[e["to_id"]].append(e)

    def into(node):
        # The links into one node, in the order of _rows; sorted when first needed.
        if node not in ordered:
            ordered[node] = sorted(incoming.get(node, ()), key=_key)
        return ordered[node]

    edges, types = {}, {}

    def add(e):
        edges[_key(e)] = e
        types[e["from_id"]] = e["from_type"]
        types[e["to_id"]] = e["to_type"]

    # Stage 2b: a make-lot draws milk from a raw-milk silo lot (drawn_from); the silo lot holds the
    # whole tanker loads unloaded into it since its silo was last emptied and cleaned (unloaded_into).
    # A load counts for a draw only if its unloading started before that draw ended; with several
    # draws reaching one silo lot, the latest such draw bounds it (the union of their loads). The
    # two old fixtures have no silo records: their make-lots link tanker runs directly (made_from).
    draw_end = {}
    queue, seen = deque(sorted(selected)), set(selected)
    while queue:
        node = queue.popleft()
        for e in into(node):
            if e["link_type"] == "unloaded_into" and e["t_event"] > draw_end.get(node, ""):
                continue
            if e["link_type"] == "drawn_from":
                later = max(draw_end.get(e["from_id"], ""), e["t_recorded"])
                if e["from_id"] in seen and later > draw_end.get(e["from_id"], ""):
                    # A later draw widens the silo lot's loads: visit it again.
                    queue.append(e["from_id"])
                draw_end[e["from_id"]] = later
            add(e)
            if e["from_id"] not in seen:
                seen.add(e["from_id"])
                queue.append(e["from_id"])
    on_pallet, loaded_on, pallets = defaultdict(list), defaultdict(list), set()
    for e in _rows_in("trk_links", as_of, "link_type='on_pallet'", "from_id", selected):
        on_pallet[e["from_id"]].append(e)
    for i in sorted(selected):
        for e in on_pallet[i]:
            add(e)
            pallets.add(e["to_id"])
    for e in _rows_in("trk_links", as_of, "link_type='loaded_on'", "from_id", pallets):
        loaded_on[e["from_id"]].append(e)
    for i in sorted(pallets):
        for e in loaded_on[i]:
            add(e)
    deliveries = _rows_in("trk_deliveries", as_of, "", "lot_id", selected)
    for d in deliveries:
        e = dict(d, from_id=d["lot_id"], from_type="pack_lot",
                 to_id=d["customer_gln"], to_type="customer", link_type="delivered_to")
        add(e)
    known = {r["lot_id"]: r for r in _rows_in("trk_lots", as_of, "", "lot_id", selected | types.keys())}
    for i in selected & known.keys():
        # A selected lot that no link names takes its type from its own record.
        types.setdefault(i, known[i]["lot_type"])
    nodes = [{"id": i, "type": t, "record": known.get(i)} for i, t in sorted(types.items())]
    return {"as_of": as_of, "lots": sorted(selected), "nodes": nodes,
            "links": [edges[k] for k in sorted(edges)], "deliveries": deliveries,
            "farms": sorted(i for i, t in types.items() if t == "farm"),
            "customers": sorted({r["customer_gln"] for r in deliveries}),
            "pallets": sorted(pallets),
            "make_lots": sorted(i for i, t in types.items() if t == "make_lot"),
            "silo_lots": sorted(i for i, t in types.items() if t == "silo_lot"),
            "tanker_runs": sorted(i for i, t in types.items() if t == "tanker_run")}


def cold_store(lot, as_of):
    """The pallets of one lot still in our cold store, as recorded at as_of (stage 2b).

    A pallet exists from put-away (tracking table ``trk_pallets``: number, SSCC, bin) and
    leaves the cold store when it is loaded. The lot's stock type comes from the
    ERP goods receipt (unrestricted) and its latest hold or release record; a
    hold is by lot and names the pallets it covered. Older fixtures record a
    pallet only at loading, so their cold store shows no pallets.
    """
    records._check_asof(as_of)
    conn = records._conn()
    stored = []
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='trk_pallets'").fetchone():
        # _visible's fixed table allow-list predates this table: the same as-of rule, written out.
        stored = [records._row(r) for r in conn.execute(
            "SELECT r.* FROM trk_pallets r LEFT JOIN (SELECT DISTINCT source_table,supersedes FROM trk_pallets "
            "WHERE supersedes IS NOT NULL AND t_recorded<=?) s ON s.source_table=r.source_table "
            "AND s.supersedes=r.source_record_id WHERE r.lot_id=? AND r.t_recorded<=? AND s.supersedes IS NULL "
            "AND r.t_event<=? ORDER BY r.pallet_id", (as_of, lot, as_of, as_of))]
    # One pass over the visible events of this lot.
    events = _rows("trk_events", as_of, "(ref_id=? AND event_type='loaded') OR "
                   "(subject_id=? AND event_type IN ('goods_receipt','hold','release'))", (lot, lot))
    loaded = {e["subject_id"]: e for e in events if e["event_type"] == "loaded" and e["t_event"] <= as_of}
    receipts = [e for e in events if e["event_type"] == "goods_receipt" and e["subject_id"] == lot]
    holds = sorted((e for e in events if e["event_type"] in ("hold", "release") and e["subject_id"] == lot
                    and e["t_event"] <= as_of), key=lambda e: (e["t_event"], e["t_recorded"], _key(e)))
    # The stock record's own word (hold, blocked, released) is kept as evidence of kind 'hold'.
    words = sorted((e for e in _rows("trk_evidence", as_of, "kind='hold' AND subject_id=?", (lot,))
                    if e["t_event"] <= as_of), key=lambda e: (e["t_event"], e["t_recorded"], _key(e)))
    status = {"hold": "quality hold", "blocked": "blocked"}.get(words[-1]["value"]) if words else None
    in_store, shipped = [], []
    for e in stored:
        item = {"pallet_id": e["pallet_id"], "sscc": e["sscc"], "bin": e["bin"], "packs": e["packs"],
                "cases": e["cases"], "customer_gln": e["customer_gln"], "t_put_away": e["t_put_away"],
                "source": e["source_table"] + "/" + e["source_record_id"]}
        if e["pallet_id"] in loaded:
            item.update(truck_id=loaded[e["pallet_id"]]["location_id"], t_load_start=loaded[e["pallet_id"]]["t_event"])
            shipped.append(item)
        else:
            item["stock_type"] = status or "unrestricted"
            in_store.append(item)
    packs = sum(p["packs"] or 0 for p in in_store)
    out = {"lot_id": lot, "as_of": as_of, "pallets_in_cold_store": in_store,
           "pallets_loaded": [{k: p[k] for k in ("pallet_id", "sscc", "packs", "truck_id", "t_load_start")}
                              for p in shipped],
           "packs_in_cold_store": packs,
           "stock_by_type": {"unrestricted": 0 if status else packs, "quality hold": packs if status == "quality hold" else 0,
                             "blocked": packs if status == "blocked" else 0},
           "goods_receipts": [{"material_doc": e["source_record_id"], "packs": e["qty"], "t_posted": e["t_event"],
                               **{k: _detail(e).get(k) for k in ("stock_type", "movement_type", "pallets")}}
                              for e in receipts],
           "latest_stock_record": ({"event": holds[-1]["event_type"], "record": holds[-1]["source_record_id"],
                                    "t_effective": holds[-1]["t_event"],
                                    "pallets_named": _detail(holds[-1]).get("pallets")} if holds else None),
           "basis": "WMS put-away records less loadings visible at as_of; stock type from the ERP goods receipt and hold records"}
    if not stored:
        out["gap"] = ("These records hold no put-away pallet: a pallet is known only when it is loaded."
                      if not receipts else "No pallet is recorded for this lot.")
    return out


def own_stock(lots, as_of):
    """Recorded cold-store packs, less recorded loading; never pallet holds."""
    selected = set(lots)
    stock, evidence = defaultdict(float), defaultdict(list)
    # Only the selected lots' movements are read (a loading names its lot in ref_id, a
    # stock move in subject_id); the loop below still checks each row as before.
    parts = _parts(selected, IN_CHUNK // 2)
    if parts is None:
        rows = _rows("trk_events", as_of, "event_type IN ('stock_in','stock_out','loaded')")
    else:
        rows = []
        for part in parts:
            marks = ",".join("?" * len(part))
            rows += _visible(
                "trk_events", as_of, "(event_type='loaded' AND ref_id IN (%s)) OR "
                "(event_type IN ('stock_in','stock_out') AND subject_id IN (%s))" % (marks, marks),
                tuple(part) * 2)
        rows.sort(key=_key)
    for row in rows:
        if row["t_event"] > as_of:
            continue
        lot = row["ref_id"] if row["event_type"] == "loaded" else row["subject_id"]
        if lot not in selected or row["qty"] is None:
            continue
        if row["event_type"] == "stock_in" and row["location_id"] == "COLD":
            stock[lot] += row["qty"]
        elif row["event_type"] == "loaded" or (
                row["event_type"] == "stock_out" and row["location_id"] == "COLD"):
            stock[lot] -= row["qty"]
        else:
            continue
        evidence[lot].append(row["source_table"] + "/" + row["source_record_id"])
    return [{"lot_id": lot, "packs": int(qty), "location": "COLD",
             "basis": "visible stock_in less visible loading/stock_out",
             "evidence": sorted(evidence[lot])}
            for lot, qty in sorted(stock.items()) if qty > 0]
