#!/usr/bin/env python
"""Read-only query layer over the records database of one alarm world (spec docs/records-spec.md, sections 3, 6, 7.6, 9.5, 11):
deck/data/records/records.sqlite (alarm A, the default) or deck/data/records/records-C.sqlite (alarm C).

Rules kept here:
- The database is opened read-only (URI mode=ro, PRAGMA query_only) and an authorizer refuses every read of a
  layer 1 table: only the trk_ tables (layer 2) are read.
- Every function takes as_of (ISO text YYYY-MM-DDTHH:MM, required) and applies the as-of rule of spec section 3,
  implemented once in _visible(): rows with t_recorded <= as_of, minus every row that has a superseding row
  (same source_table, supersedes = its source_record_id) recorded at or before as_of.
- Nothing here computes or returns a scope. No function returns a verdict word. A reader works out the scope from
  the records. The decisions a person signed are records (qms); the status of a lot is worked out from them on demand. "No result" is returned as None / an empty list / a gap day, never as a word that means clean.

Namespaces (calls read like the spec): mes, cip, lims, erp, wms, mc, cmms, forms, trace, qms (the quality system:
cases, decisions, notices, replies, actions, nonconformances). trace.lot carries a computed status block of the lot
(trace.status alone), built only from stored records; its words are factual states, never a verdict.

CLI:
  python deck/sim/query_records.py trace.lot L263053A --as-of 2026-11-03T14:00 [--summary]
  python deck/sim/query_records.py lims.routine SL-2 2026-10-25 2026-11-03 --as-of 2026-11-03T15:00
  python deck/sim/query_records.py --alarm C trace.lot L263051A --as-of 2026-11-03T15:00 --summary
  python deck/sim/query_records.py mes.pasteurisation M2609-14 - - --as-of 2026-11-03T15:00 --summary
  python deck/sim/query_records.py lims.findings - 2026-07-27 2026-10-24 --as-of 2026-11-03T15:00 --summary
  python deck/sim/query_records.py --db path/to/other.sqlite trace.lot L263053A --as-of 2026-11-03T15:00
  python deck/sim/query_records.py qms.decisions - --as-of 2026-11-06T18:00 --summary
  python deck/sim/query_records.py --alarm C trace.status L263051A --as-of 2026-11-05T15:36 --summary
  python deck/sim/query_records.py --check          (checks both files: alarm A, then alarm C)
Positional arguments after the function name map to its parameters, as_of excluded ("-" means None).
"""
import argparse
import datetime as dt
import hashlib
import inspect
import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
DB_PATH = HERE.parent / "data" / "records" / "records.sqlite"
DB_PATHS = {"A": DB_PATH, "C": HERE.parent / "data" / "records" / "records-C.sqlite"}   # one file per alarm world

_ASOF_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$")
_LOT_RE = re.compile(r"^L\d+[A-Z]$")
_state = {"path": DB_PATH, "conn": None}

# Layer 2 tables: the only ones this module reads.
TRK_TABLES = ("trk_lots", "trk_links", "trk_events", "trk_evidence", "trk_deliveries")


# ---------------------------------------------------------------------------------------------------------------
# connection and the as-of rule

def _authorizer(action, arg1, arg2, dbname, source):
    if action == sqlite3.SQLITE_READ and arg1 and not (arg1.startswith("trk_") or arg1.startswith("sqlite_")):
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


def use_db(path=None):
    """Point the layer at another database file (tests use a trimmed copy). None restores the default."""
    if _state["conn"] is not None:
        _state["conn"].close()
        _state["conn"] = None
    _state["path"] = Path(path) if path else DB_PATH


def _conn():
    if _state["conn"] is None:
        uri = Path(_state["path"]).resolve().as_uri() + "?mode=ro"
        c = sqlite3.connect(uri, uri=True)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA query_only = ON")
        c.set_authorizer(_authorizer)
        _state["conn"] = c
    return _state["conn"]


def _check_asof(as_of):
    if not isinstance(as_of, str) or not _ASOF_RE.match(as_of):
        raise ValueError("as_of is required, ISO text YYYY-MM-DDTHH:MM (got %r)" % (as_of,))
    return as_of


def _row(r):
    d = dict(r)
    d.pop("row_id", None)
    det = d.get("detail")
    if isinstance(det, str):
        try:
            d["detail"] = json.loads(det)
        except ValueError:
            pass
    return d


def _visible(table, as_of, where="", params=()):
    """THE as-of rule (spec section 3). Used by every function in this module."""
    _check_asof(as_of)
    if table not in TRK_TABLES:
        raise ValueError("not a layer 2 table: %s" % table)
    sql = ("SELECT r.* FROM %(t)s r LEFT JOIN "
           "(SELECT DISTINCT source_table AS s_tab, supersedes AS s_sup FROM %(t)s WHERE supersedes IS NOT NULL AND t_recorded <= ?) s "
           "ON s.s_tab = r.source_table AND s.s_sup = r.source_record_id "
           "WHERE r.t_recorded <= ? AND s.s_sup IS NULL" % {"t": table})
    if where:
        sql += " AND (%s)" % where
    sql += " ORDER BY r.t_event, r.t_recorded, r.row_id"
    return [_row(r) for r in _conn().execute(sql, (as_of, as_of) + tuple(params))]


def _in(col, values):
    values = list(values)
    return "%s IN (%s)" % (col, ",".join("?" * len(values))) if values else "0", values


# ---------------------------------------------------------------------------------------------------------------
# small helpers

def _lo(x):
    if x is None or x == "":
        return ""
    return x + "T00:00" if len(x) == 10 else x


def _hi(x):
    if x is None or x == "":
        return "9999-12-31T23:59"
    return x + "T23:59" if len(x) == 10 else x


def _in_window(t, from_, to):
    return t is not None and _lo(from_) <= t <= _hi(to)


def _days(from_, to):
    a = dt.date.fromisoformat(_lo(from_)[:10])
    b = dt.date.fromisoformat(_hi(to)[:10])
    out = []
    while a <= b:
        out.append(a.isoformat())
        a += dt.timedelta(days=1)
    return out


def _pair(events, start_type, end_type):
    """Pair start and end event rows of the same (source_table, source_record_id). Returns a list of dicts."""
    out = {}
    order = []
    for e in events:
        k = (e["source_table"], e["source_record_id"], e["subject_id"])
        if k not in out:
            out[k] = {"start": None, "end": None}
            order.append(k)
        if e["event_type"] == start_type:
            out[k]["start"] = e
        elif e["event_type"] == end_type:
            out[k]["end"] = e
    return [(k, out[k]) for k in order]


def _common(r):
    return {k: r.get(k) for k in ("source", "source_table", "source_record_id", "t_event", "t_recorded")}


# ---------------------------------------------------------------------------------------------------------------
# mes

def _lot_rows(ids, as_of):
    if not ids:
        return {}
    w, p = _in("lot_id", ids)
    return {r["lot_id"]: r for r in _visible("trk_lots", as_of, w, p)}


def _equipment_of(ids, as_of):
    if not ids:
        return {}
    w, p = _in("from_id", ids)
    out = {}
    for r in _visible("trk_links", as_of, "link_type='ran_on' AND " + w, p):
        out.setdefault(r["from_id"], []).append(r["to_id"])
    return out


def _runs_for_ids(ids, as_of):
    ids = sorted(set(ids))
    if not ids:
        return []
    w, p = _in("subject_id", ids)
    ev = _visible("trk_events", as_of, "event_type IN ('run_start','run_end','stop') AND " + w, p)
    lots = _lot_rows(ids, as_of)
    eq = _equipment_of(ids, as_of)
    by_subject = {}
    for e in ev:
        by_subject.setdefault(e["subject_id"], []).append(e)
    runs = []
    for sid, rows in by_subject.items():
        main = [e for e in rows if e["event_type"] in ("run_start", "run_end")]
        stops = [e for e in rows if e["event_type"] == "stop"]
        starts = [e for e in main if e["event_type"] == "run_start"]
        ends = [e for e in main if e["event_type"] == "run_end"]
        s = starts[0] if starts else None
        en = ends[0] if ends else None
        base = s or en
        lot = lots.get(sid)
        stop_list = []
        sp = {}
        for e in stops:
            sp.setdefault(e["source_record_id"], {})[e["status"]] = e
        for stop_id, d in sorted(sp.items(), key=lambda kv: (kv[1].get("started") or kv[1].get("ended"))["t_event"]):
            a, b = d.get("started"), d.get("ended")
            stop_list.append({"stop_id": stop_id, "t_start": a["t_event"] if a else None,
                              "t_end": b["t_event"] if b else None,
                              "t_recorded_start": a["t_recorded"] if a else None,
                              "t_recorded_end": b["t_recorded"] if b else None,
                              **_common(a or b)})
        runs.append({
            **_common(base),
            "lot_id": sid, "lot_type": base["subject_type"], "location_id": base["location_id"],
            "equipment": eq.get(sid, []),
            "product": lot["product"] if lot else None,
            "t_start": s["t_event"] if s else None, "t_end": en["t_event"] if en else None,
            "t_recorded_start": s["t_recorded"] if s else None, "t_recorded_end": en["t_recorded"] if en else None,
            "qty": en["qty"] if en else None, "unit": en["unit"] if en else None,
            "stops": stop_list,
            "lot": lot,
        })
    runs.sort(key=lambda r: (r["t_start"] or r["t_end"] or "", r["lot_id"]))
    return runs


def mes_runs(line, from_, to, as_of):
    """Pack and make runs (and their stops) on a line, vat or slicer, overlapping the period."""
    _check_asof(as_of)
    if line:
        ids = {e["subject_id"] for e in _visible("trk_events", as_of,
                                                 "event_type IN ('run_start','run_end','stop') AND location_id=?", (line,))}
        ids |= {r["from_id"] for r in _visible("trk_links", as_of, "link_type='ran_on' AND to_id=?", (line,))}
    else:
        ids = {e["subject_id"] for e in _visible("trk_events", as_of, "event_type IN ('run_start','run_end')")}
    out = []
    for r in _runs_for_ids(ids, as_of):
        a, b = r["t_start"] or r["t_end"], r["t_end"]
        if a is not None and a > _hi(to):
            continue
        if b is not None and b < _lo(from_):
            continue
        out.append(r)
    return out


def mes_pasteurisation(make_lot_or_pasteuriser, from_, to, as_of):
    """Pasteuriser records (spec 5.1): one per make-lot, kept in MES per make order, the values from the process control
    historian. Give a make-lot (M...) for its record, or a pasteuriser (PAST-n) for its runs in the period. Each row has
    the start and end events and, once the run has ended, the proof row (trk_evidence kind pasteurisation) with the
    heating temperature, the holding time, their limits, the flow diversions, the result and who checked it."""
    _check_asof(as_of)
    key = make_lot_or_pasteuriser
    if key and key.startswith("M"):
        ev = _visible("trk_events", as_of, "event_type='pasteurisation' AND subject_id=?", (key,))
        proof = _visible("trk_evidence", as_of, "kind='pasteurisation' AND subject_id=?", (key,))
    else:
        w, p = ("event_type='pasteurisation' AND location_id=?", (key,)) if key else ("event_type='pasteurisation'", ())
        ev = _visible("trk_events", as_of, w, p)
        recs = sorted({e["source_record_id"] for e in ev})
        wi, pi = _in("source_record_id", recs)
        proof = _visible("trk_evidence", as_of, "kind='pasteurisation' AND " + wi, pi) if recs else []
    by_proof = {r["source_record_id"]: r for r in proof}
    out = []
    pairs = {}
    for e in ev:
        pairs.setdefault(e["source_record_id"], {})[e["status"]] = e
    for rid, d in pairs.items():
        a, b = d.get("started"), d.get("ended")
        base = a or b
        if not (_in_window(a["t_event"] if a else None, from_, to) or _in_window(b["t_event"] if b else None, from_, to)):
            continue
        pr = by_proof.get(rid)
        det = (pr or {}).get("detail") or {}
        out.append({**_common(base), "record_id": rid, "make_lot": base["subject_id"], "pasteuriser": base["location_id"],
                    "vat": (base.get("detail") or {}).get("vat"), "order_no": (base.get("detail") or {}).get("order_no"),
                    "t_start": a["t_event"] if a else None, "t_end": b["t_event"] if b else None,
                    "litres": b["qty"] if b else None,
                    "result": pr["value"] if pr else None,
                    "temp_min_c": det.get("temp_min_c"), "temp_max_c": det.get("temp_max_c"), "temp_limit_c": det.get("temp_limit_c"),
                    "hold_s": det.get("hold_s"), "hold_limit_s": det.get("hold_limit_s"),
                    "flow_diversions": det.get("flow_diversions"), "checked_by": det.get("checked_by"),
                    "proof": pr, "events": [x for x in (a, b) if x]})
    out.sort(key=lambda r: (r["t_start"] or r["t_end"] or "", r["record_id"]))
    return out


# ---------------------------------------------------------------------------------------------------------------
# cip

def cip_cycles(equipment, from_, to, as_of):
    """CIP cycles (vats and lines), each with its start and end."""
    where = "source_table='cip_cycles' AND event_type IN ('clean_start','clean_end')"
    params = ()
    if equipment:
        where += " AND location_id=?"
        params = (equipment,)
    out = []
    for _, d in _pair(_visible("trk_events", as_of, where, params), "clean_start", "clean_end"):
        a, b = d["start"], d["end"]
        base = a or b
        if not (_in_window(a["t_event"] if a else None, from_, to) or _in_window(b["t_event"] if b else None, from_, to)):
            continue
        det = (a or b).get("detail") or {}
        out.append({**_common(base), "cycle_id": base["source_record_id"], "equipment": base["location_id"],
                    "t_start": a["t_event"] if a else None, "t_end": b["t_event"] if b else None,
                    "t_recorded_start": a["t_recorded"] if a else None, "t_recorded_end": b["t_recorded"] if b else None,
                    "programme": det.get("programme"), "result": det.get("result"),
                    "events": [x for x in (a, b) if x]})
    return out


def _swab_results_by_sample(as_of, extra_where="", params=()):
    """Latest visible version of each lab report, grouped by sample id."""
    rows = _visible("trk_evidence", as_of, "kind IN ('swab_result','product_result')" + extra_where, params)
    best = {}
    for r in rows:
        k = (r["report_id"])
        if k not in best or (r["version"] or 0) >= (best[k]["version"] or 0):
            best[k] = r
    out = {}
    for r in best.values():
        sid = (r.get("detail") or {}).get("sample")
        r = dict(r)
        r["result"] = r["value"]
        out.setdefault(sid, []).append(r)
    for v in out.values():
        v.sort(key=lambda x: (x["t_recorded"], x["report_id"]))
    return out


def cip_cleans(equipment, from_, to, as_of):
    """Hand cleans with their pre-start check and the check swabs linked to them."""
    where = "source_table='cip_manual_cleans' AND event_type IN ('clean_start','clean_end')"
    params = ()
    if equipment:
        where += " AND location_id=?"
        params = (equipment,)
    pairs = _pair(_visible("trk_events", as_of, where, params), "clean_start", "clean_end")
    ev_where = "kind IN ('cleaning','cleaning_check')"
    ev_params = ()
    if equipment:
        ev_where += " AND subject_id=?"
        ev_params = (equipment,)
    evidence = _visible("trk_evidence", as_of, ev_where, ev_params)
    swabs = _visible("trk_evidence", as_of, "kind='swab_result' AND linked_record IS NOT NULL")
    out = []
    for _, d in pairs:
        a, b = d["start"], d["end"]
        base = a or b
        cid = base["source_record_id"]
        if not (_in_window(a["t_event"] if a else None, from_, to) or _in_window(b["t_event"] if b else None, from_, to)):
            continue
        mine = [e for e in evidence if e["source_record_id"] == cid]
        full = [e for e in mine if e["kind"] == "cleaning"]
        checks = [e for e in mine if e["kind"] == "cleaning_check"]
        linked = [dict(s, result=s["value"]) for s in swabs if s["linked_record"] == cid]
        cdet = ((full[0].get("detail") or {}) if full else {})
        steps = [{"step": s[0], "done": bool(s[1]), "signed_by": s[2], "t_done": s[3]} for s in cdet.get("steps") or []]
        out.append({**_common(base), "clean_id": cid, "equipment": base["location_id"],
                    "clean_type": full[0]["value"] if full else None, "planned_minutes": cdet.get("planned_minutes"),
                    "steps": steps, "steps_not_signed": [s["step"] for s in steps if not s["done"]],
                    "t_start": a["t_event"] if a else None, "t_end": b["t_event"] if b else None,
                    "t_recorded_start": a["t_recorded"] if a else None, "t_recorded_end": b["t_recorded"] if b else None,
                    "clean": full[0] if full else None,
                    "signed_by": ((full[0].get("detail") or {}).get("signed_by") if full else None),
                    "pre_start_checks": checks,
                    "linked_swab_results": linked})
    return out


# ---------------------------------------------------------------------------------------------------------------
# lims

def _build_samples(taken, as_of):
    if not taken:
        return []
    sids = [t["subject_id"] for t in taken]
    w, p = _in("subject_id", sids)
    sent = {}
    for e in _visible("trk_events", as_of, "event_type='sample_sent' AND " + w, p):
        sent[e["subject_id"]] = e
    results = _swab_results_by_sample(as_of)
    out = []
    for t in taken:
        det = t.get("detail") or {}
        res = results.get(t["subject_id"], [])
        out.append({**_common(t),
                    "sample_id": t["subject_id"], "equipment": t["location_id"], "lot_id": t["ref_id"],
                    "programme": det.get("programme"), "sample_type": det.get("sample_type"),
                    "site": det.get("site"), "zone": det.get("zone"), "context": det.get("context"),
                    "linked_cleaning": det.get("linked_cleaning"),
                    "t_taken": t["t_event"], "t_registered": t["t_recorded"],
                    "sent": sent.get(t["subject_id"]),
                    "results": res,
                    "latest_result": res[-1] if res else None,
                    "result_recorded": bool(res)})
    return out


def lims_samples(equipment, from_, to, as_of, lot=None):
    """Samples (taken events) of a machine in the period, with context, sending and the visible results."""
    where = "event_type='sample_taken'"
    params = []
    if equipment:
        where += " AND location_id=?"
        params.append(equipment)
    if lot:
        where += " AND ref_id=?"
        params.append(lot)
    taken = [t for t in _visible("trk_events", as_of, where, params) if _in_window(t["t_event"], from_, to)]
    return _build_samples(taken, as_of)


def lims_results(sample, as_of):
    """Latest visible version of each report of one sample (or of one report id)."""
    _check_asof(as_of)
    if sample.startswith("S-"):
        out = _swab_results_by_sample(as_of).get(sample, [])
    else:
        out = [r for v in _swab_results_by_sample(as_of).values() for r in v if r["report_id"] == sample]
    return out


def lims_routine(equipment_or_lot, from_, to, as_of):
    """Routine, check and follow-up samples of a machine (or the product tests of a lot) in the period, each with
    its latest visible result; the samples still waiting; and, for a machine, the days of the period on which no
    result is recorded (a day is covered when a sample taken that day has a visible result). A gap means not known.
    Days after the as_of date are not listed."""
    _check_asof(as_of)
    is_lot = bool(_LOT_RE.match(equipment_or_lot))
    if is_lot:
        samples = [s for s in lims_samples(None, from_, to, as_of, lot=equipment_or_lot) if s["sample_type"] == "product"]
    else:
        samples = lims_samples(equipment_or_lot, from_, to, as_of)
    with_result = [s for s in samples if s["result_recorded"]]
    waiting = [s for s in samples if not s["result_recorded"]]
    gaps = covered = None
    if not is_lot and from_ and to:
        last = min(_hi(to)[:10], as_of[:10])
        days = _days(from_, last) if _lo(from_)[:10] <= last else []
        covered = sorted({s["t_taken"][:10] for s in with_result})
        gaps = [d for d in days if d not in set(covered)]
    return {"query": {"equipment_or_lot": equipment_or_lot, "kind": "lot" if is_lot else "equipment",
                      "from": from_, "to": to, "as_of": as_of},
            "samples": samples, "samples_with_result": with_result, "samples_waiting": waiting,
            "covered_days": covered, "gap_days": gaps}


def lims_findings(equipment, from_, to, as_of):
    """Swab results visible as of as_of that found Listeria (any species, or L. monocytogenes) on a machine, line or hall
    (all of them when equipment is None), for samples taken in the period. Each comes with what was recorded after it
    on the same equipment and site: the hand cleans that started after the report (a re-clean of a drain names its site)
    and the follow-up swabs taken after the report, with their latest visible result. Nothing here says whether a
    finding is closed: the reader sees the rows."""
    _check_asof(as_of)
    where, params = "kind='swab_result'", ()
    if equipment:
        where, params = where + " AND subject_id=?", (equipment,)
    latest = {}
    for r in _visible("trk_evidence", as_of, where, params):
        if r["report_id"] not in latest or (r["version"] or 0) >= (latest[r["report_id"]]["version"] or 0):
            latest[r["report_id"]] = r
    # the first report of a finding (version 1) is when the dairy learnt of it: what was done after it counts from there.
    # The as-of rule hides a superseded version, so its recorded time is read through the supersedes link (records part 2:
    # a drain finding gets a confirmed v2 two days later), and only when it was recorded by as_of
    sup_times = {}
    for r in latest.values():
        if r.get("supersedes"):
            prev = _conn().execute("SELECT t_recorded FROM trk_evidence WHERE source_table='lims_results' AND source_record_id=?",
                                   (r["supersedes"],)).fetchone()
            if prev and prev[0] <= as_of:
                sup_times[r["report_id"]] = prev[0]
    hits = [r for r in latest.values() if _in_window(r["t_event"], from_, to)
            and (r["value"] == "detected" or (r.get("detail") or {}).get("listeria_spp") == "detected")]
    hits.sort(key=lambda r: (r["t_event"], r["report_id"]))
    out = []
    for h in hits:
        d = h.get("detail") or {}
        eq, site = h["subject_id"], d.get("site")
        t0 = sup_times.get(h["report_id"], h["t_recorded"])
        cleans = [c for c in cip_cleans(eq, t0, None, as_of)
                  if c["t_start"] and c["t_start"] > t0 and ((c["clean"] or {}).get("detail") or {}).get("site") in (None, site)]
        fups = [s for s in lims_samples(eq, t0, None, as_of)
                if s["programme"] == "follow_up" and s["site"] == site and s["t_taken"] > t0]
        out.append({**_common(h), "sample_id": d.get("sample"), "equipment": eq, "site": site, "zone": d.get("zone"), "t_first_report": t0,
                    "species": d.get("species"),
                    "programme": d.get("programme"), "t_taken": h["t_event"], "report_id": h["report_id"], "version": h["version"],
                    "stage": h["stage"], "l_monocytogenes": h["value"], "listeria_spp": d.get("listeria_spp"),
                    "cleans_after": cleans, "follow_up_swabs_after": fups})
    return out


# ---------------------------------------------------------------------------------------------------------------
# erp, wms, mc, cmms, forms

def erp_deliveries(lot, as_of):
    """Deliveries of a lot, to the door: the delivery line, the despatch event and the delivered event."""
    lines = _visible("trk_deliveries", as_of, "lot_id=?", (lot,))
    ids = sorted({l["delivery_id"] for l in lines})
    ev = {}
    if ids:
        w, p = _in("subject_id", ids)
        for e in _visible("trk_events", as_of, "event_type IN ('despatched','delivered') AND " + w, p):
            ev[(e["subject_id"], e["event_type"])] = e
    out = []
    for l in lines:
        d, a = ev.get((l["delivery_id"], "despatched")), ev.get((l["delivery_id"], "delivered"))
        out.append({**l, "despatched": d, "delivered": a,
                    "t_delivered": a["t_event"] if a else None})
    out.sort(key=lambda r: (r["t_depart"] or "", r["delivery_id"]))
    return out


def erp_stock(lot, as_of):
    """Hold and release rows of a lot (events and evidence), each tagged with the layer 2 table it came from."""
    rows = []
    for e in _visible("trk_events", as_of, "event_type IN ('hold','release') AND subject_id=?", (lot,)):
        rows.append(dict(e, layer2_table="trk_events"))
    for e in _visible("trk_evidence", as_of, "kind='hold' AND subject_id=?", (lot,)):
        rows.append(dict(e, layer2_table="trk_evidence"))
    rows.sort(key=lambda r: (r["t_event"], r["t_recorded"], r["layer2_table"]))
    return rows


def wms_pallets(lot, as_of):
    """Pallets of a lot, each with its truck and load time."""
    on = _visible("trk_links", as_of, "link_type='on_pallet' AND from_id=?", (lot,))
    pids = [r["to_id"] for r in on]
    if not pids:
        return []
    w, p = _in("from_id", pids)
    trucks = {r["from_id"]: r for r in _visible("trk_links", as_of, "link_type='loaded_on' AND " + w, p)}
    w2, p2 = _in("lot_id", pids)
    lots = {r["lot_id"]: r for r in _visible("trk_lots", as_of, "lot_type='pallet' AND " + w2, p2)}
    w3, p3 = _in("subject_id", pids)
    loaded = {r["subject_id"]: r for r in _visible("trk_events", as_of, "event_type='loaded' AND " + w3, p3)}
    out = []
    for r in on:
        pid = r["to_id"]
        out.append({**_common(r), "pallet_id": pid, "lot_id": lot, "packs": r["qty"],
                    "truck_id": trucks[pid]["to_id"] if pid in trucks else None,
                    "t_load_start": loaded[pid]["t_event"] if pid in loaded else None,
                    "t_load_confirmed": loaded[pid]["t_recorded"] if pid in loaded else None,
                    "pallet": lots.get(pid), "loaded_on": trucks.get(pid), "loaded_event": loaded.get(pid)})
    out.sort(key=lambda r: r["pallet_id"])
    return out


def mc_runs(make_lot, as_of):
    """Tanker runs and farms behind a make-lot."""
    made = _visible("trk_links", as_of, "link_type='made_from' AND to_id=?", (make_lot,))
    rids = [r["from_id"] for r in made]
    if not rids:
        return []
    w, p = _in("lot_id", rids)
    lots = {r["lot_id"]: r for r in _visible("trk_lots", as_of, "lot_type='tanker_run' AND " + w, p)}
    w2, p2 = _in("to_id", rids)
    farms = {}
    for r in _visible("trk_links", as_of, "link_type='collected_from' AND " + w2, p2):
        farms.setdefault(r["to_id"], []).append({**_common(r), "farm_id": r["from_id"], "litres": r["qty"],
                                                  "t_pickup": r["t_event"]})
    out = []
    for r in made:
        rid = r["from_id"]
        lot = lots.get(rid)
        out.append({**_common(r), "tanker_run": rid, "make_lot": make_lot,
                    "litres": lot["qty"] if lot else None,
                    "t_arrive": lot["t_event"] if lot else None, "t_unload_end": lot["t_recorded"] if lot else None,
                    "tanker_lot": lot, "farms": farms.get(rid, [])})
    out.sort(key=lambda r: r["tanker_run"])
    return out


def cmms_orders(equipment, as_of, from_=None, to=None):
    """Repair work orders of a machine: opened and closed rows grouped by work order."""
    rows = _visible("trk_evidence", as_of, "kind='repair' AND subject_id=?", (equipment,))
    by = {}
    for r in rows:
        by.setdefault((r["detail"] or {}).get("wo") or r["source_record_id"], {})[r["value"]] = r
    out = []
    for wo, d in by.items():
        a, b = d.get("opened"), d.get("closed")
        base = a or b
        if not (_in_window(a["t_event"] if a else None, from_, to) or _in_window(b["t_event"] if b else None, from_, to)):
            continue
        det = dict(base.get("detail") or {})
        out.append({**_common(base), "wo_no": wo, "equipment": equipment,
                    "wo_type": det.get("type"), "note": det.get("note"),
                    "t_opened": a["t_event"] if a else None, "t_closed": b["t_event"] if b else None,
                    "rows": [x for x in (a, b) if x]})
    out.sort(key=lambda r: (r["t_opened"] or r["t_closed"] or "", r["wo_no"]))
    return out


def forms_offcuts(grated_lot, as_of):
    """Offcut links and sheets that name this lot, as the grated lot or as a source lot. Empty when no sheet is
    recorded (a missing sheet is not a record)."""
    links = _visible("trk_links", as_of, "link_type='offcut_from' AND (to_id=? OR from_id=?)", (grated_lot, grated_lot))
    sheets = _visible("trk_evidence", as_of, "kind='offcut_sheet' AND (subject_id=? OR detail LIKE ?)",
                      (grated_lot, '%"source_lot":"' + grated_lot + '"%'))
    sheets = [s for s in sheets if s["subject_id"] == grated_lot or (s.get("detail") or {}).get("source_lot") == grated_lot]
    out = []
    for l in links:
        out.append({**l, "role": "grated_lot" if l["to_id"] == grated_lot else "source_lot",
                    "grated_lot": l["to_id"], "source_lot": l["from_id"], "layer2_table": "trk_links"})
    for s in sheets:
        out.append({**s, "role": "grated_lot" if s["subject_id"] == grated_lot else "source_lot",
                    "grated_lot": s["subject_id"], "source_lot": (s.get("detail") or {}).get("source_lot"),
                    "layer2_table": "trk_evidence"})
    return out


# ---------------------------------------------------------------------------------------------------------------
# qms: the quality system (spec 5.9). Read from the trk_ rows its sync wrote. A decision is a person's signed act; a
# later version supersedes the earlier one, so as of a time after it only the later version is visible.

def _det(r):
    return r.get("detail") or {}


def _case_filter(case, col="ref_id"):
    return ("%s=?" % col, (case,)) if case else ("1", ())


def qms_cases(as_of):
    """Recall cases with their status over time (open, contained, notified, ...) and the latest status."""
    out = {}
    for e in _visible("trk_events", as_of, "event_type IN ('case_opened','case_status')"):
        c = out.setdefault(e["subject_id"], {"case_id": e["subject_id"], "title": None, "hazard": None, "hall": None, "trigger": None,
                                             "t_opened": None, "statuses": [], "status": None})
        d = _det(e)
        if e["event_type"] == "case_opened":
            c.update(title=d.get("title"), hazard=d.get("hazard"), hall=d.get("hall"), trigger=e["ref_id"], t_opened=e["t_event"],
                     opened_by=d.get("opened_by"), record=_common(e))
        else:
            c["statuses"].append({"status": d.get("status"), "seq": d.get("seq"), "t": e["t_event"], "by": d.get("by"), **_common(e)})
    for c in out.values():
        c["statuses"].sort(key=lambda s: s["seq"])
        c["status"] = c["statuses"][-1]["status"] if c["statuses"] else None
    return sorted(out.values(), key=lambda c: c["case_id"])


def _decision_lots(as_of, where="1", params=()):
    out = {}
    for r in _visible("trk_evidence", as_of, "kind='decision' AND (%s)" % where, params):
        d = _det(r)
        out.setdefault(d.get("decision"), []).append({
            "lot_id": r["subject_id"], "action": r["value"], "decision_id": d.get("decision"), "decision_type": d.get("decision_type"),
            "version": d.get("version"), "t_signed": d.get("t_signed"), "signed_by": d.get("signed_by"), "basis": d.get("basis"),
            "basis_more": d.get("basis_more") or [], "basis_note": d.get("basis_note"), **_common(r)})
    return out


def qms_decisions(case, as_of):
    """Signed decisions (hold, withdraw, recall, release) of a case, or of all cases, each with the lots it names, the
    action and the basis record of each lot. Nothing is shown before its signature."""
    w, p = _case_filter(case)
    lots = _decision_lots(as_of)
    out = []
    for e in _visible("trk_events", as_of, "event_type='decision_signed' AND " + w, p):
        d = _det(e)
        out.append({"decision_id": e["subject_id"], "case_id": e["ref_id"], "decision_type": d.get("decision_type"),
                    "version": d.get("version"), "signed_by": d.get("signed_by"), "t_signed": e["t_event"],
                    "supersedes": d.get("supersedes"), "note": d.get("note"), "evidence_refs": d.get("evidence_refs") or [],
                    "lots": sorted(lots.get(e["subject_id"], []), key=lambda x: x["lot_id"]), **_common(e)})
    out.sort(key=lambda x: (x["t_signed"], x["decision_id"]))
    return out


def qms_notices(case, as_of):
    """Notices sent: to the food authority, to each customer (with its delivery lines) and to the public."""
    out = []
    for e in _visible("trk_events", as_of, "event_type IN ('authority_notified','customer_notified','public_notified')"):
        d = _det(e)
        if case and d.get("case") != case:
            continue
        out.append({"notice_id": e["subject_id"], "case_id": d.get("case"), "decision_id": d.get("decision"), "recipient_type": d.get("recipient_type"),
                    "recipient_gln": e["location_id"], "recipient_name": d.get("recipient_name"), "channel": d.get("channel"),
                    "address": d.get("address"), "version": d.get("version"), "previous_notice": d.get("previous_notice"), "t_sent": e["t_event"],
                    "document": d.get("document"), "text": d.get("text"), "lots": d.get("lots") or [],
                    "lines": [dict(zip(("delivery_id", "line_no", "lot_id", "packs", "pallets", "t_goods_issue"), x)) for x in d.get("lines") or []],
                    **_common(e)})
    out.sort(key=lambda x: (x["t_sent"], x["notice_id"]))
    return out


def qms_replies(case, as_of):
    """Replies received: acknowledgements and stock reports (quantity on hand per line of the notice)."""
    out = []
    for e in _visible("trk_events", as_of, "event_type IN ('customer_acknowledged','stock_reported')"):
        d = _det(e)
        if case and d.get("case") != case:
            continue
        out.append({"reply_id": e["subject_id"], "case_id": d.get("case"), "notice_id": e["ref_id"], "from_gln": e["location_id"],
                    "reply_type": d.get("reply_type"), "channel": d.get("channel"), "t_received": e["t_event"], "text": d.get("text"),
                    "lines": [dict(zip(("delivery_id", "line_no", "lot_id", "packs_on_hand"), x)) for x in d.get("lines") or []],
                    **_common(e)})
    out.sort(key=lambda x: (x["t_received"], x["reply_id"]))
    return out


def qms_actions(case_or_nc, as_of):
    """Actions of a case or a non-conformance (containment, correction, corrective, preventive) with their status over
    time and the records that show or verify it."""
    w, p = _case_filter(case_or_nc)
    acts = {}
    for e in _visible("trk_events", as_of, "event_type='action_opened' AND " + w, p):
        d = _det(e)
        acts[e["subject_id"]] = {"action_id": e["subject_id"], "parent_type": d.get("parent_type"), "parent_id": e["ref_id"], "kind": d.get("kind"),
                                 "text": d.get("text"), "owner": d.get("owner"), "due": d.get("due"), "t_opened": e["t_event"], "statuses": [],
                                 "status": None, **_common(e)}
    if acts:
        w2, p2 = _in("subject_id", acts)
        for e in _visible("trk_events", as_of, "event_type='action_status' AND " + w2, p2):
            d = _det(e)
            acts[e["subject_id"]]["statuses"].append({"status": d.get("status"), "seq": d.get("seq"), "t": e["t_event"], "refs": d.get("refs") or [],
                                                      "t_recorded": e["t_recorded"]})
    for a in acts.values():
        a["statuses"].sort(key=lambda s: s["seq"])
        a["status"] = a["statuses"][-1]["status"] if a["statuses"] else None
    return sorted(acts.values(), key=lambda a: a["action_id"])


def qms_nonconformances(equipment, from_, to, as_of):
    """Non-conformances raised in the period (on a hall or machine, or all), each with its status over time, the record
    that closed it, and its actions."""
    w, p = ("location_id=?", (equipment,)) if equipment else ("1", ())
    out = []
    for e in _visible("trk_events", as_of, "event_type='nc_raised' AND " + w, p):
        if not _in_window(e["t_event"], from_, to):
            continue
        d = _det(e)
        st = [{"status": _det(s).get("status"), "seq": _det(s).get("seq"), "t": s["t_event"], "record": s["ref_id"]}
              for s in _visible("trk_events", as_of, "event_type='nc_status' AND subject_id=?", (e["subject_id"],))]
        st.sort(key=lambda s: s["seq"])
        out.append({"nc_id": e["subject_id"], "equipment": e["location_id"], "site": d.get("site"), "text": d.get("text"),
                    "source_record": e["ref_id"], "t_raised": e["t_event"], "statuses": st, "status": st[-1]["status"] if st else None,
                    "actions": qms_actions(e["subject_id"], as_of), **_common(e)})
    out.sort(key=lambda x: (x["t_raised"], x["nc_id"]))
    return out


def lot_status(lot_id, as_of):
    """The status of a lot as of a time, computed from stored records only (spec 5.9): the ERP batch status, the stock at
    the dairy by stock type, the decisions that name the lot, and per delivery line what the dairy sent and received.
    The words are factual states (unrestricted, restricted, blocked, delivered, in transit, notified, acknowledged,
    stock reported). A lot that no decision names shows only its batch status and stock; nothing says more."""
    _check_asof(as_of)
    bs = _visible("trk_evidence", as_of, "kind='batch_status' AND subject_id=?", (lot_id,))
    batch = bs[-1] if bs else None
    ev = _visible("trk_events", as_of, "(subject_id=? AND event_type IN ('stock_in','hold','release')) OR (event_type='loaded' AND ref_id=?)",
                  (lot_id, lot_id))
    put = [e for e in ev if e["event_type"] == "stock_in"]
    on_hand = None
    stock = None
    if put:
        on_hand = sum(e["qty"] or 0 for e in put) - sum(e["qty"] or 0 for e in ev if e["event_type"] == "loaded")
        blocked = sum(e["qty"] or 0 for e in ev if e["event_type"] == "hold") - sum(e["qty"] or 0 for e in ev if e["event_type"] == "release")
        blocked = max(0, min(blocked, on_hand))
        free = on_hand - blocked
        restricted = batch is not None and batch["value"] == "restricted"
        stock = {"packs_at_dairy": on_hand, "unrestricted": 0 if restricted else free, "restricted": free if restricted else 0,
                 "blocked": blocked}
    decs = []
    for lst in _decision_lots(as_of, "subject_id=?", (lot_id,)).values():
        decs.extend(lst)
    decs.sort(key=lambda x: (x["t_signed"] or "", x["decision_id"] or ""))
    lines = []
    lev = _visible("trk_events", as_of, "event_type IN ('recall_line','line_notified','line_acknowledged','line_stock_reported') AND ref_id=?", (lot_id,))
    by_line = {}
    for e in lev:
        d = _det(e)
        by_line.setdefault((d.get("delivery"), d.get("line_no")), []).append(e)
    for dl in erp_deliveries(lot_id, as_of):
        ln = int(dl["source_record_id"].split("/")[1])
        es = by_line.get((dl["delivery_id"], ln), [])
        rl = next((e for e in es if e["event_type"] == "recall_line"), None)
        nt = [{"t": e["t_event"], "notice": _det(e).get("record")} for e in es if e["event_type"] == "line_notified"]
        ak = [{"t": e["t_event"], "reply": _det(e).get("record")} for e in es if e["event_type"] == "line_acknowledged"]
        sr = [{"t": e["t_event"], "reply": _det(e).get("record"), "packs_on_hand": e["qty"]} for e in es if e["event_type"] == "line_stock_reported"]
        lines.append({"delivery_id": dl["delivery_id"], "line_no": ln, "truck_id": dl["truck_id"], "customer_gln": dl["customer_gln"],
                      "channel": dl["channel"], "packs": dl["packs"], "t_despatched": dl["t_depart"], "t_delivered": dl["t_delivered"],
                      "state": "delivered" if dl["delivered"] else "in transit", "recall_line": rl["subject_id"] if rl else None,
                      "notified": nt, "acknowledged": ak, "stock_reported": sr})
    return {"lot_id": lot_id, "as_of": as_of,
            "batch_status": batch["value"] if batch else None,
            "batch_status_since": batch["t_event"] if batch else None,
            "batch_status_decision": _det(batch).get("decision") if batch else None,
            "stock": stock, "decisions": decs, "lines": lines}


# ---------------------------------------------------------------------------------------------------------------
# trace

def _last_clean_before(equipment, t, as_of):
    """The last weekly deep clean before t (records part 2: the daily cleans do not open an evidence window)."""
    rows = _visible("trk_evidence", as_of, "kind='cleaning' AND value='deep' AND subject_id=? AND t_event<=?", (equipment, t))
    return rows[-1] if rows else None


# ---------------------------------------------------------------------------------------------------------------
# tms: the transport system (spec 5.10). A trip of one truck with one stop; ERP keeps its own despatch and delivery.

def tms_shipment(shipment_id, as_of):
    """One trip as known at as_of: departure (with the planned times, vehicle, trailer, seal and set point), the arrival
    at the customer (geofence), the end of unloading, the proof of delivery, and the trailer temperature summaries
    recorded so far. state is a fact of the records: not departed, in transit, arrived, delivered (POD signed)."""
    _check_asof(as_of)
    ev = _visible("trk_events", as_of, "subject_type='shipment' AND subject_id=?", (shipment_id,))
    dep = next((e for e in ev if e["event_type"] == "departed"), None)
    arr = next((e for e in ev if e["event_type"] == "arrived"), None)
    unl = next((e for e in ev if e["event_type"] == "unloaded"), None)
    pod = next((e for e in ev if e["event_type"] == "pod_signed"), None)
    temps = _visible("trk_evidence", as_of, "kind='transport_temperature' AND subject_id=?", (shipment_id,))
    tl = [{"report": _det(t)["report"], "kind": _det(t)["kind"], "from": _det(t)["from"], "to": _det(t)["to"], "readings": _det(t)["readings"],
           "min_c": _det(t)["min_c"], "max_c": _det(t)["max_c"], "door_openings": _det(t)["door_openings"], "door_max_c": _det(t)["door_max_c"],
           "result": t["value"], **_common(t)} for t in temps]
    d = _det(dep) if dep else {}
    state = "delivered, POD signed" if pod else "arrived" if arr else "in transit" if dep else "not departed"
    return {"shipment_id": shipment_id, "as_of": as_of, "state": state, "delivery_id": dep["ref_id"] if dep else None,
            "planned_depart": d.get("planned_depart"), "t_depart": dep["t_event"] if dep else None,
            "planned_arrive": d.get("planned_arrive"), "t_arrive": arr["t_event"] if arr else None,
            "t_unload_end": unl["t_event"] if unl else None, "temp_at_door_c": _det(unl).get("temp_at_door_c") if unl else None,
            "vehicle": d.get("vehicle"), "trailer": d.get("trailer"), "seal": d.get("seal"), "setpoint_c": d.get("setpoint_c"), "band_c": d.get("band_c"),
            "pod": ({"pod_id": _det(pod)["pod"], "cmr": _det(pod)["cmr"], "t_signed": pod["t_event"], "signed_by": _det(pod)["signed_by"],
                     "cases_delivered": _det(pod)["cases_delivered"], "cases_received": pod["qty"], "exceptions": _det(pod)["exceptions"],
                     "note": _det(pod)["note"], **_common(pod)} if pod else None),
            "temperature": tl, "last_temperature": tl[-1] if tl else None,
            "temperature_in_range": (all(t["result"] == "in_range" for t in tl) if tl else None),
            "events": ev}


def tms_shipments(lot, as_of):
    """The trips that carry a lot (one per delivery line), as known at as_of."""
    return [dict(tms_shipment(d["truck_id"], as_of), delivery_line=d["source_record_id"], packs=d["packs"], channel=d["channel"])
            for d in erp_deliveries(lot, as_of)]


def _add_min(t, mins):
    return (dt.datetime.strptime(t, "%Y-%m-%dT%H:%M") + dt.timedelta(minutes=mins)).strftime("%Y-%m-%dT%H:%M")


def _shift(t, days):
    return (dt.datetime.strptime(t, "%Y-%m-%dT%H:%M") + dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M")


def trace_lot(lot_id, as_of):
    """Back and forward trace of one lot with its product tests and the routine results of the machines it ran on
    (spec 7.4, 9.5). The evidence window of a machine runs from its last cleaning before the run to as_of; that is
    a convenience filter, not a scope rule."""
    _check_asof(as_of)
    runs = _runs_for_ids([lot_id], as_of)
    run = runs[0] if runs else None
    links = [l for l in _visible("trk_links", as_of, "(from_id=? OR to_id=?) AND link_type<>'on_pallet'", (lot_id, lot_id))]
    events = _visible("trk_events", as_of, "subject_id=?", (lot_id,))
    upstream = []
    make_ids = [l["from_id"] for l in links if l["link_type"] == "cut_from" and l["to_id"] == lot_id]
    make_runs = {r["lot_id"]: r for r in _runs_for_ids(make_ids, as_of)}
    for m in sorted(make_ids):
        upstream.append({"make_lot": m, "run": make_runs.get(m), "tanker_runs": mc_runs(m, as_of),
                         "pasteurisation": mes_pasteurisation(m, None, None, as_of)})
    pallets = wms_pallets(lot_id, as_of)
    equip = {}
    machines = [l["to_id"] for l in links if l["link_type"] == "ran_on" and l["from_id"] == lot_id]
    run_start = run["t_start"] if run and run["t_start"] else None
    run_end = run["t_end"] if run else None
    for eq in sorted(machines):
        last = _last_clean_before(eq, run_start, as_of) if run_start else None
        w_from = last["t_event"] if last else (_shift(run_start, -7) if run_start else None)
        equip[eq] = {"equipment": eq, "window": {"from": w_from, "to": as_of, "last_cleaning_before_run": last},
                     "cleans": cip_cleans(eq, w_from, as_of, as_of),
                     "cycles": cip_cycles(eq, w_from, as_of, as_of),
                     "routine": lims_routine(eq, w_from, as_of, as_of),
                     "repairs": cmms_orders(eq, as_of, w_from, as_of)}
    others = {}
    w_from_all = min([v["window"]["from"] for v in equip.values() if v["window"]["from"]] or [None]) if equip else None
    if w_from_all:
        sampled = {e["location_id"] for e in _visible("trk_events", as_of, "event_type='sample_taken' AND location_id IS NOT NULL")}
        for eq in sorted(sampled - set(machines)):
            others[eq] = lims_routine(eq, w_from_all, as_of, as_of)
    return {"lot_id": lot_id, "as_of": as_of,
            "lot": next(iter(_lot_rows([lot_id], as_of).values()), None),
            "status": lot_status(lot_id, as_of),
            "run": run, "events": events, "links": links,
            "upstream": upstream,
            "pallets": pallets,
            "deliveries": erp_deliveries(lot_id, as_of),
            "transport": tms_shipments(lot_id, as_of),
            "stock": erp_stock(lot_id, as_of),
            "offcuts": forms_offcuts(lot_id, as_of),
            "product_tests": lims_routine(lot_id, None, None, as_of),
            "equipment": equip,
            "other_machines_routine": others}


def trace_equipment(equipment_id, from_, to, as_of):
    """Everything recorded on one machine in the period: runs, CIP cycles, hand cleans, samples with results
    (routine ones included), repairs, and the days with no result recorded."""
    _check_asof(as_of)
    return {"equipment": equipment_id, "from": from_, "to": to, "as_of": as_of,
            "runs": mes_runs(equipment_id, from_, to, as_of),
            "cycles": cip_cycles(equipment_id, from_, to, as_of),
            "cleans": cip_cleans(equipment_id, from_, to, as_of),
            "routine": lims_routine(equipment_id, from_, to, as_of),
            "repairs": cmms_orders(equipment_id, as_of, from_, to)}


mes = SimpleNamespace(runs=mes_runs, pasteurisation=mes_pasteurisation)
cip = SimpleNamespace(cycles=cip_cycles, cleans=cip_cleans)
lims = SimpleNamespace(samples=lims_samples, results=lims_results, routine=lims_routine, findings=lims_findings)
erp = SimpleNamespace(deliveries=erp_deliveries, stock=erp_stock)
wms = SimpleNamespace(pallets=wms_pallets)
mc = SimpleNamespace(runs=mc_runs)
cmms = SimpleNamespace(orders=cmms_orders)
forms = SimpleNamespace(offcuts=forms_offcuts)
trace = SimpleNamespace(lot=trace_lot, equipment=trace_equipment, status=lot_status)
tms = SimpleNamespace(shipment=tms_shipment, shipments=tms_shipments)
qms = SimpleNamespace(cases=qms_cases, decisions=qms_decisions, notices=qms_notices, replies=qms_replies, actions=qms_actions,
                      nonconformances=qms_nonconformances)

NAMESPACES = {"mes": mes, "cip": cip, "lims": lims, "erp": erp, "wms": wms, "mc": mc, "cmms": cmms,
              "forms": forms, "trace": trace, "qms": qms, "tms": tms}


# ---------------------------------------------------------------------------------------------------------------
# summaries (human tables)

def _t(x):
    return x if x else "-"


def _status_lines(s):
    """The computed status block of a lot, a few short lines of factual states."""
    L = []
    st = s["stock"]
    stock = ("at the dairy %d packs: unrestricted %d, restricted %d, blocked %d" % (st["packs_at_dairy"], st["unrestricted"], st["restricted"], st["blocked"])
             if st else "at the dairy: no put-away recorded")
    L.append("status   batch %s%s; %s" % (s["batch_status"] or "not recorded",
                                          (" since %s%s" % (s["batch_status_since"], " (%s)" % s["batch_status_decision"] if s["batch_status_decision"] else ""))
                                          if s["batch_status"] else "", stock))
    for d in s["decisions"]:
        L.append("decision %s signed v%s %s %s (%s); basis %s%s" % (d["action"], d["version"], d["decision_id"], d["t_signed"], d["signed_by"], d["basis"],
                                                                 (" + %d more" % len(d["basis_more"])) if d["basis_more"] else ""))
    if not s["decisions"]:
        L.append("decision none recorded")
    for l in s["lines"]:
        parts = ["delivered %s" % l["t_delivered"] if l["state"] == "delivered" else "in transit since %s" % l["t_despatched"]]
        parts += ["notified %s %s" % (x["notice"], x["t"]) for x in l["notified"]]
        parts += ["acknowledged %s" % x["t"] for x in l["acknowledged"][-1:]]
        parts += ["stock reported %d packs %s" % (x["packs_on_hand"], x["t"]) for x in l["stock_reported"][-1:]]
        L.append("line     %s/%d %-12s %6d packs  %s" % (l["delivery_id"], l["line_no"], l["channel"], l["packs"], "; ".join(parts)))
    return L


def _summary_lot(o):
    L = []
    L.append("trace.lot %s  as of %s" % (o["lot_id"], o["as_of"]))
    L.extend(_status_lines(o["status"]))
    r = o["run"]
    if r:
        L.append("run      %s -> %s on %s, qty %s %s (run_end recorded %s)" % (
            _t(r["t_start"]), _t(r["t_end"]), "+".join([r["location_id"] or "?"] + [e for e in r["equipment"] if e != r["location_id"]]),
            r["qty"] if r["qty"] is not None else "-", r["unit"] or "", _t(r["t_recorded_end"])))
    else:
        L.append("run      none recorded")
    for l in o["links"]:
        L.append("link     %-10s %s (%s) -> %s (%s)" % (l["link_type"], l["from_id"], l["from_type"], l["to_id"], l["to_type"]))
    for u in o["upstream"]:
        ps = u.get("pasteurisation") or []
        if not ps:
            L.append("heated   %s  no pasteuriser record visible" % u["make_lot"])
        for p in ps:
            L.append("heated   " + _past_line(p))
        kg = ((u.get("run") or {}).get("qty"))
        lit = ps[0]["litres"] if ps and ps[0]["litres"] else None
        runs = ", ".join("%s (%s L, %d farms)" % (r["tanker_run"], "{:,}".format(int(r["litres"])) if r["litres"] else "-", len(r["farms"]))
                         for r in u.get("tanker_runs") or [])
        L.append("milk     %s %s kg made from %s L of milk%s; silo milk of %s" % (
            u["make_lot"], "{:,}".format(int(kg)) if kg else "-", "{:,}".format(int(lit)) if lit else "-",
            " (%.1f L per kg)" % (lit / kg) if lit and kg else "", runs or "no tanker run visible"))
    L.append("")
    packs = sum(p["packs"] or 0 for p in o["pallets"])
    L.append("pallets  %d, %d packs" % (len(o["pallets"]), packs))
    L.append("deliveries (%d lines, %d packs)" % (len(o["deliveries"]), sum(d["packs"] or 0 for d in o["deliveries"])))
    L.append("  %-7s %-10s %-14s %7s  %-16s %-16s" % ("deliv.", "truck", "customer", "packs", "despatched", "delivered"))
    for d in o["deliveries"]:
        L.append("  %-7s %-10s %-14s %7s  %-16s %-16s" % (d["delivery_id"], d["truck_id"], d["channel"], d["packs"],
                                                          _t(d["t_depart"]), _t(d["t_delivered"]) if d["delivered"] else "not recorded"))
    for s in o.get("transport", []):
        L.append("transport " + _transport_line(s))
    for e in o["stock"]:
        L.append("stock    %s %s %s" % (e["t_event"], e["layer2_table"], e.get("event_type") or e.get("value")))
    for f in o["offcuts"]:
        L.append("offcut   %s %s -> %s (recorded %s)" % (f["layer2_table"], f["source_lot"], f["grated_lot"], f["t_recorded"]))
    L.append("")
    pt = o["product_tests"]
    L.append("product tests of this lot")
    for s in pt["samples"]:
        L.append("  " + _sample_line(s))
    if not pt["samples"]:
        L.append("  none recorded")
    for eq, e in o["equipment"].items():
        w = e["window"]
        L.append("")
        L.append("machine %s, window %s .. %s" % (eq, _t(w["from"]), w["to"]))
        for c in e["cleans"]:
            ck = c["pre_start_checks"][0]["value"] if c["pre_start_checks"] else "-"
            sw = ", ".join("%s v%s %s %s" % (x["report_id"], x["version"], x["stage"], x["value"]) for x in c["linked_swab_results"]) or "none recorded"
            stp = ("; steps %d of %d signed%s" % (sum(1 for s in c["steps"] if s["done"]), len(c["steps"]),
                                                   " (not signed: %s)" % ", ".join(c["steps_not_signed"]) if c["steps_not_signed"] else "")) if c["steps"] else ""
            L.append("  clean %s %s %s -> %s signed %s%s; pre-start check %s; linked swab: %s" % (
                c["clean_id"], c["clean_type"] or "-", _t(c["t_start"]), _t(c["t_end"]), _t(c["signed_by"]), stp, ck, sw))
        for s in e["routine"]["samples"]:
            L.append("  " + _sample_line(s))
        for q in e["repairs"]:
            L.append("  repair %s %s opened %s closed %s" % (q["wo_no"], q["wo_type"], _t(q["t_opened"]), _t(q["t_closed"])))
    if o["other_machines_routine"]:
        L.append("")
        L.append("other machines, latest routine / check results visible")
        for eq, rr in o["other_machines_routine"].items():
            hv = [s for s in rr["samples_with_result"]]
            if hv:
                L.append("  %s  %s" % (eq, _sample_line(hv[-1])))
            for s in rr["samples_waiting"]:
                L.append("  %s  %s" % (eq, _sample_line(s)))
    return "\n".join(L)


def _past_line(p):
    if p["result"] is None:
        return "%s  %s from %s into %s, no result recorded" % (p["make_lot"], p["pasteuriser"], p["t_start"], p["vat"])
    return "%s  %s %s-%s into %s: %s L, %.1f-%.1f C (limit %.1f), held %.1f s (limit %.1f), %d diversions, %s (%s)" % (
        p["make_lot"], p["pasteuriser"], p["t_start"], p["t_end"][11:], p["vat"], "{:,}".format(int(p["litres"])), p["temp_min_c"], p["temp_max_c"],
        p["temp_limit_c"], p["hold_s"], p["hold_limit_s"], p["flow_diversions"], p["result"], p["checked_by"])


def _transport_line(s):
    """One trip in a few words: departed, arrived, proof of delivery, temperature in range yes or no."""
    if s["state"] == "not departed":
        return "%s not departed" % s["shipment_id"]
    parts = ["departed %s (planned %s)" % (s["t_depart"], s["planned_depart"][11:])]
    if s["t_arrive"]:
        parts.append("arrived %s (planned %s)" % (s["t_arrive"], s["planned_arrive"][11:] if s["planned_arrive"][:10] == s["t_arrive"][:10] else s["planned_arrive"]))
    else:
        parts.append("in transit, planned arrival %s" % s["planned_arrive"])
    p = s["pod"]
    if p:
        parts.append("POD %s %d of %d cases%s" % (p["t_signed"], p["cases_received"], p["cases_delivered"],
                                               "" if p["exceptions"] == "none" else ", " + p["exceptions"]))
    lt = s["last_temperature"]
    if lt:
        parts.append("temperature in range %s (%d summaries to %s, %.1f-%.1f C)" % ("yes" if s["temperature_in_range"] else "no",
                                                                                 len(s["temperature"]), lt["to"], min(x["min_c"] for x in s["temperature"]),
                                                                                 max(x["max_c"] for x in s["temperature"])))
    else:
        parts.append("temperature: no summary yet")
    return "%-10s %s" % (s["shipment_id"], "; ".join(parts))


def _summary_findings(o):
    L = ["lims.findings: %d" % len(o)]
    for f in o:
        L.append("  %s %s %s taken %s: report %s v%s %s, L. monocytogenes %s, Listeria spp. %s (recorded %s)" % (
            f["sample_id"], f["equipment"], f["site"], f["t_taken"], f["report_id"], f["version"], f["stage"], f["l_monocytogenes"],
            f["listeria_spp"], f["t_recorded"]))
        for c in f["cleans_after"][:2]:
            L.append("    clean %s %s %s -> %s, signed %s" % (c["clean_id"], (c["clean"] or {}).get("value"), c["t_start"], _t(c["t_end"]), _t(c["signed_by"])))
        for s in f["follow_up_swabs_after"][:2]:
            L.append("    re-swab " + _sample_line(s))
    return "\n".join(L)


def _sample_line(s):
    r = s["latest_result"]
    spp = (r.get("detail") or {}).get("listeria_spp") if r else None
    rx = (r.get("detail") or {}).get("t_received") if r else None
    res = ("%s v%s %s %s%s (lab received %s, recorded %s)" % (r["report_id"], r["version"], r["stage"], r["value"],
                                                               (", Listeria spp. " + spp) if spp else "", rx[11:] if rx else "-", r["t_recorded"])
           if r else "no result recorded")
    return "%-11s %-17s %-18s taken %s  %s" % (s["sample_id"], s["programme"], s["equipment"] or s["lot_id"] or "-", s["t_taken"], res)


def _summary_routine(o):
    q = o["query"]
    L = ["lims.routine %s %s..%s as of %s" % (q["equipment_or_lot"], q["from"], q["to"], q["as_of"])]
    for s in o["samples"]:
        L.append("  " + _sample_line(s))
    L.append("  waiting for a result: %s" % (", ".join(s["sample_id"] for s in o["samples_waiting"]) or "none"))
    if o["gap_days"] is not None:
        L.append("  days with no result recorded (%d): %s" % (len(o["gap_days"]), ", ".join(o["gap_days"]) or "none"))
    return "\n".join(L)


def _summary_qms(name, out):
    L = ["%s: %d" % (name, len(out))]
    for x in out:
        if name == "qms.decisions":
            acts = sorted({l["action"] for l in x["lots"]})
            L.append("  %s %s v%s signed %s by %s: %d lots (%s)%s" % (x["decision_id"], x["decision_type"], x["version"], x["t_signed"], x["signed_by"],
                                                                     len(x["lots"]), ", ".join(acts), "; supersedes %s" % x["supersedes"] if x["supersedes"] else ""))
            L.append("      lots: %s" % " ".join(l["lot_id"] for l in x["lots"]))
            bases = {}
            for l in x["lots"]:
                k = l["basis"].split(":")[0]
                bases[k] = bases.get(k, 0) + 1
            L.append("      basis records: %s" % ", ".join("%s %d" % kv for kv in sorted(bases.items())))
        elif name == "qms.notices":
            L.append("  %s %s %-9s %-28s %-24s v%s %3d lots %3d lines%s" % (x["notice_id"], x["t_sent"], x["recipient_type"], x["recipient_name"], x["channel"],
                                                                         x["version"] if x["version"] is not None else "-", len(x["lots"]), len(x["lines"]),
                                                                         " (after %s)" % x["previous_notice"] if x["previous_notice"] else ""))
        elif name == "qms.replies":
            L.append("  %s %s %-12s from %s on %s%s" % (x["reply_id"], x["t_received"], x["reply_type"], x["from_gln"], x["notice_id"],
                                                     ": %d lines, %d packs on hand" % (len(x["lines"]), sum(y["packs_on_hand"] for y in x["lines"])) if x["lines"] else ""))
        elif name == "qms.cases":
            L.append("  %s %s, opened %s; status %s (%s)" % (x["case_id"], x["title"], x["t_opened"], x["status"],
                                                           ", ".join("%s %s" % (s["status"], s["t"]) for s in x["statuses"])))
        elif name == "qms.actions":
            L.append("  %s %-11s %-10s %s; %s" % (x["action_id"], x["kind"], x["status"], x["text"], ", ".join("%s %s" % (s["status"], s["t"]) for s in x["statuses"])))
        elif name == "qms.nonconformances":
            L.append("  %s %s %s raised %s on %s; %s" % (x["nc_id"], x["equipment"], x["site"], x["t_raised"], x["source_record"],
                                                       ", ".join("%s %s (%s)" % (s["status"], s["t"], s["record"]) for s in x["statuses"])))
    return "\n".join(L)


def summary(name, out):
    if name == "trace.lot":
        return _summary_lot(out)
    if name == "tms.shipment":
        L = ["tms.shipment %s  as of %s: %s" % (out["shipment_id"], out["as_of"], out["state"]), "  " + _transport_line(out),
             "  vehicle %s, trailer %s, seal %s, set point %s C (band %s)" % (out["vehicle"], out["trailer"], out["seal"], out["setpoint_c"], out["band_c"])]
        for x in out["temperature"]:
            L.append("  temperature %s %-11s %s..%s %3d readings %.1f-%.1f C, door opened %d%s: %s" % (
                x["report"], x["kind"], x["from"], x["to"][11:], x["readings"], x["min_c"], x["max_c"], x["door_openings"],
                " (max %.1f C)" % x["door_max_c"] if x["door_max_c"] is not None else "", x["result"]))
        return "\n".join(L)
    if name == "tms.shipments":
        return "\n".join(["tms.shipments: %d" % len(out)] + ["  " + _transport_line(s) for s in out])
    if name == "trace.status":
        return "\n".join(["trace.status %s  as of %s" % (out["lot_id"], out["as_of"])] + _status_lines(out))
    if name.startswith("qms."):
        return _summary_qms(name, out)
    if name == "lims.routine":
        return _summary_routine(out)
    if name == "lims.findings":
        return _summary_findings(out)
    if name == "mes.pasteurisation":
        return "\n".join(["mes.pasteurisation: %d" % len(out)] + ["  " + _past_line(p) for p in out])
    if isinstance(out, dict):
        return "\n".join("%-22s %s" % (k, (("%d rows" % len(v)) if isinstance(v, list) else (str(v)[:80]))) for k, v in out.items())
    L = ["%s: %d rows" % (name, len(out))]
    for r in out[:40]:
        L.append("  " + " | ".join("%s=%s" % (k, r[k]) for k in list(r)[:6] if not isinstance(r[k], (dict, list))))
    return "\n".join(L)


# ---------------------------------------------------------------------------------------------------------------
# checks (--check)

def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _walk(o):
    if isinstance(o, dict):
        for k, v in o.items():
            yield k
            yield from _walk(v)
    elif isinstance(o, (list, tuple)):
        for v in o:
            yield from _walk(v)
    else:
        yield o


def _rows_with(o, record_id):
    """Rows (dicts) whose own source_record_id is record_id. A 'supersedes' field naming it does not count."""
    found = []

    def rec(x):
        if isinstance(x, dict):
            if x.get("source_record_id") == record_id:
                found.append(x)
            for v in x.values():
                rec(v)
        elif isinstance(x, list):
            for v in x:
                rec(v)
    rec(o)
    return found


def _find_sample(o, sample_id, eq="SL-3"):
    for s in o["equipment"].get(eq, {}).get("routine", {}).get("samples", []):
        if s["sample_id"] == sample_id:
            return s
    return None


def run_checks():
    """Both worlds: alarm A's file with its worked lot L263053A, then alarm C's file with its worked lot L263051A."""
    results = []

    def line(name, ok, info=""):
        results.append(ok)
        print("%s  %s%s" % ("OK  " if ok else "FAIL", name, ("  [" + info + "]") if info and not ok else ""))

    for alarm, fn in (("A", _checks_A), ("C", _checks_C)):
        path = DB_PATHS[alarm]
        print("== alarm %s world: %s" % (alarm, path.name))
        if not path.exists():
            line("0  database file exists (run python deck/sim/gen_records.py)", False, str(path))
            continue
        use_db(path)
        try:
            fn(line, path)
        finally:
            use_db(None)
    fails = results.count(False)
    print("%d checks, %d failed" % (len(results), fails))
    return 1 if fails else 0


def _noninterference(line, base, probes, probe_times):
    """3: as_of(t) equals the result on a copy of the file with every trk row recorded after t deleted."""
    tmp = tempfile.mkdtemp(prefix="qr_check_")
    try:
        bad = []
        full = {t: json.dumps(probes(t), sort_keys=True) for t in probe_times}
        n_fn = len(probes(probe_times[0]))
        for t in probe_times:
            cp = os.path.join(tmp, "copy_%s.sqlite" % t.replace(":", ""))
            shutil.copyfile(base, cp)
            w = sqlite3.connect(cp)
            for tab in TRK_TABLES:
                w.execute("DELETE FROM %s WHERE t_recorded > ?" % tab, (t,))
            w.commit()
            w.close()
            use_db(cp)
            try:
                part = json.dumps(probes(t), sort_keys=True)
            finally:
                use_db(base)
            if part != full[t]:
                a, b = json.loads(full[t]), json.loads(part)
                bad.append("%s: %s" % (t, ",".join(k for k in a if a[k] != b[k])))
        line("3  as_of(t) equals the result on a copy with every trk row recorded after t deleted (%d times, %d functions)" % (len(probe_times), n_fn), not bad, "; ".join(bad))
    finally:
        use_db(base)
        shutil.rmtree(tmp, ignore_errors=True)


def _readonly(line, base, probe):
    """4: the file is opened read-only, is unchanged by queries, and layer 1 cannot be read."""
    h0 = _sha(base)
    m0 = os.path.getmtime(base)
    probe()
    raised = False
    try:
        _conn().execute("CREATE TABLE zz_test (a)")
    except sqlite3.Error:
        raised = True
    raised2 = False
    try:
        _conn().execute("DELETE FROM trk_events")
    except sqlite3.Error:
        raised2 = True
    line("4a opening is read-only (CREATE and DELETE raise)", raised and raised2)
    line("4b database file unchanged after all queries (sha256 and mtime)", _sha(base) == h0 and os.path.getmtime(base) == m0)
    denied = False
    try:
        _conn().execute("SELECT count(*) FROM lims_results").fetchone()
    except sqlite3.Error:
        denied = True
    line("4c layer 1 tables cannot be read through this layer", denied)


def _no_verdict(line, outs, label):
    pat = re.compile(r"\b(affected|uncertain|suspect|clear)\b", re.I)
    hits = []
    for t, o in outs.items():
        for x in _walk(o):
            if isinstance(x, str) and pat.search(x):
                hits.append((t, x))
    line("5  no output for %s contains affected, uncertain, suspect or clear (keys and values, %d times)" % (label, len(outs)), not hits, str(hits[:3]))


def _checks_pasteur(line, tr, lot, make_lots):
    """7: the pasteuriser record of each make-lot in trace.lot (and its summary) at every time asked; mes.pasteurisation by
    make-lot and by pasteuriser; the as-of rule on the record (start known at its start, the proof only from its end)."""
    ok, info = True, []
    for t, o in tr.items():
        got = {u["make_lot"]: u["pasteurisation"] for u in o["upstream"]}
        cond = sorted(got) == sorted(make_lots) and all(len(v) == 1 for v in got.values())
        for v in got.values():
            p = v[0] if v else {}
            cond = cond and p.get("result") == "passed" and p["temp_min_c"] >= p["temp_limit_c"] == 72.0 and p["temp_max_c"] <= 74.0 \
                and p["hold_s"] >= p["hold_limit_s"] == 15.0 and p["flow_diversions"] == 0 and p["proof"]["source_table"] == "mes_pasteurisation" \
                and p["t_start"] < p["t_end"] and p["proof"]["t_recorded"] == p["t_end"]
        heated = [x for x in _summary_lot(o).splitlines() if x.startswith("heated ")]
        cond = cond and len(heated) == len(make_lots) and all(" passed " in x for x in heated)
        if not cond:
            ok = False
            info.append(t)
    line("7a trace.lot %s: one pasteuriser record per make-lot (%s), passed, 72.0 C and 15 s or more, no diversion; one 'heated' line each in --summary"
         % (lot, ", ".join(make_lots)), ok, ",".join(info))
    m = make_lots[0]
    rec = mes_pasteurisation(m, None, None, "2026-11-06T18:00")
    ok = len(rec) == 1
    if ok:
        r = rec[0]
        before_end = mes_pasteurisation(m, None, None, _add_min(r["t_end"], -1))
        at_start = mes_pasteurisation(m, None, None, r["t_start"])
        before = mes_pasteurisation(m, None, None, _add_min(r["t_start"], -1))
        by_p = mes_pasteurisation(r["pasteuriser"], r["t_start"][:10], r["t_start"][:10], "2026-11-06T18:00")
        ok = (before == [] and len(at_start) == 1 and at_start[0]["result"] is None and at_start[0]["t_end"] is None
              and len(before_end) == 1 and before_end[0]["result"] is None
              and m in [x["make_lot"] for x in by_p] and all(x["pasteuriser"] == r["pasteuriser"] for x in by_p)
              and all(a["t_end"] < b["t_start"] for a, b in zip(by_p, by_p[1:])))
    line("7b mes.pasteurisation %s: unknown the day before, started without a result at its start, the proof only from its end; "
         "by pasteuriser: its runs of that day, one vat at a time" % m, ok, json.dumps(rec)[:300])


def _checks_findings(line):
    """8: lims.findings over the history: the routine findings (zone 3, Listeria spp. only), each with a re-clean of that drain
    after the report and a negative re-swab after the re-clean; a finding is not listed before its report."""
    f = lims_findings(None, "2026-07-27", "2026-10-24", "2026-11-03T15:00")
    ok = 3 <= len(f) <= 5 and sorted({x["equipment"] for x in f}) == ["HALL-A", "HALL-B"]
    for x in f:
        rc = [c for c in x["cleans_after"] if (c["clean"] or {}).get("value") == "re_clean"]
        fu = x["follow_up_swabs_after"]
        ok = ok and x["zone"] == 3 and x["l_monocytogenes"] == "not_detected" and x["listeria_spp"] == "detected" and x["t_taken"] < "2026-10-11" \
            and len(rc) >= 1 and rc[0]["t_start"] > x["t_first_report"] and x["report_id"] in ((rc[0]["clean"] or {}).get("detail") or {}).get("reason", "") \
            and len(fu) >= 1 and fu[0]["t_taken"] > rc[0]["t_end"] and fu[0]["latest_result"] and fu[0]["latest_result"]["value"] == "not_detected" \
            and fu[0]["latest_result"]["detail"]["listeria_spp"] == "not_detected"
        # records part 2: by the end the lab has confirmed it and named the species (v2); before its first report nothing is listed
        ok = ok and x["version"] == 2 and x["stage"] == "confirmed" and x["species"] == "Listeria innocua" and x["t_recorded"] > x["t_first_report"]
        early = lims_findings(x["equipment"], x["t_taken"][:10], x["t_taken"][:10], _add_min(x["t_first_report"], -1))
        mid = lims_findings(x["equipment"], x["t_taken"][:10], x["t_taken"][:10], x["t_first_report"])
        ok = ok and early == [] and len(mid) == 1 and mid[0]["stage"] == "presumptive" and mid[0]["species"] is None
    line("8  lims.findings over the history: %d routine findings on hall drains (Listeria spp., not L. monocytogenes), each with a re-clean after "
         "the report and a negative re-swab after it; none listed before its report" % len(f), ok,
         json.dumps([(x["sample_id"], x["equipment"], x["site"], x["t_taken"]) for x in f]))


def _qms_probes(t, lots):
    out = {"qms.cases": qms_cases(t), "qms.decisions": qms_decisions(None, t), "qms.notices": qms_notices(None, t),
           "qms.replies": qms_replies(None, t), "qms.actions": qms_actions(None, t),
           "qms.nonconformances": qms_nonconformances(None, None, None, t)}
    for l in lots:
        out["trace.status " + l] = lot_status(l, t)
    return out


def _checks_qms_common(line, first_sign, alarm_t, lots):
    """9: the quality system as seen through the query layer: nothing of the case before the alarm; before the first scope
    signature only the case, the hold decision, the actions at the alarm and the first notice to the authority (no
    lot); no reply before its notice; the three non-conformances open until their re-swab report; no verdict word."""
    before = _add_min(first_sign, -1)
    pre = _qms_probes(_add_min(alarm_t, -1), [])
    ok = not pre["qms.cases"] and not pre["qms.decisions"] and not pre["qms.notices"] and not pre["qms.replies"] \
        and all(a["parent_type"] == "nonconformance" for a in pre["qms.actions"])
    b = _qms_probes(before, [])
    ok = ok and [d["decision_type"] for d in b["qms.decisions"]] == ["hold"] and len(b["qms.notices"]) == 1 \
        and b["qms.notices"][0]["recipient_type"] == "authority" and b["qms.notices"][0]["lots"] == [] and not b["qms.replies"] \
        and [c["status"] for c in b["qms.cases"]] == ["contained"]
    line("9a qms as of %s: nothing of the case; as of %s: the case (contained), only the hold decision, the first notice to the authority (no lot), "
         "no reply" % (_add_min(alarm_t, -1), before), ok)
    end = "2026-11-06T18:00"
    e = _qms_probes(end, lots)
    nt = {n["notice_id"]: n["t_sent"] for n in e["qms.notices"]}
    ok = all(r["notice_id"] in nt and r["t_received"] >= nt[r["notice_id"]] for r in e["qms.replies"])
    sent = {(n["notice_id"], l["delivery_id"], l["line_no"]): l["packs"] for n in e["qms.notices"] for l in n["lines"]}
    ok = ok and all(y["packs_on_hand"] <= sent[(r["notice_id"], y["delivery_id"], y["line_no"])] for r in e["qms.replies"] for y in r["lines"])
    ok = ok and all(l["action"] in ("hold", "withdraw", "recall", "release") and l["basis"] for d in e["qms.decisions"] for l in d["lots"])
    line("9b qms as of %s: %d decisions, %d notices, %d replies; every reply after its notice, on hand never above the packs of the line; every decision "
         "lot has an action from the fixed list and a basis record" % (end, len(e["qms.decisions"]), len(e["qms.notices"]), len(e["qms.replies"])), ok)
    ncs = e["qms.nonconformances"]
    ok = len(ncs) == 3 and all(n["status"] == "closed" and [s["status"] for s in n["statuses"]] == ["open", "closed"] for n in ncs)
    for n in ncs:
        tc = n["statuses"][-1]["t"]
        mid = [x for x in qms_nonconformances(None, None, None, _add_min(tc, -1)) if x["nc_id"] == n["nc_id"]]
        early = [x for x in qms_nonconformances(None, None, None, _add_min(n["t_raised"], -1)) if x["nc_id"] == n["nc_id"]]
        acts = n["actions"]
        ok = ok and len(mid) == 1 and mid[0]["status"] == "open" and not early and len(acts) == 1 \
            and [s["status"] for s in acts[0]["statuses"]] == ["open", "done", "verified"] \
            and acts[0]["statuses"][1]["refs"][0].startswith("cip_manual_cleans:") and acts[0]["statuses"][2]["refs"] == [n["statuses"][-1]["record"]]
    line("9c qms.nonconformances: the 3 routine findings, not listed before their report, open until the re-swab report, then closed by it; the re-clean "
         "done by its clean record and verified by the re-swab", ok, json.dumps([(n["nc_id"], n["equipment"], n["site"]) for n in ncs]))
    _no_verdict(line, {t: _qms_probes(t, lots) for t in (before, first_sign, end)}, "the qms namespace and the status of %s" % ", ".join(lots))


def _checks_part2(line, lot, alarm_t):
    """11 (records part 2): transport, the daily cleans and the cut-short clean, the milk of a make-lot, the lab receipt."""
    end = "2026-11-06T18:00"
    # 11a: every delivery line of the lot has its trip; a trip's state follows its records
    tr = trace_lot(lot, alarm_t)
    sm = [x for x in _summary_lot(tr).splitlines() if x.startswith("transport ")]
    ok = len(tr["transport"]) == len(tr["deliveries"]) == len(sm) and all(
        (s["state"] == "delivered, POD signed") == bool(d["delivered"] and s["pod"]) for s, d in zip(tr["transport"], tr["deliveries"])) \
        and all(s["t_depart"] == d["t_depart"] for s, d in zip(tr["transport"], tr["deliveries"]))
    exp = [s for s in tr["transport"] if s["channel"] == "export"]
    e0, e1 = tms_shipment(exp[0]["shipment_id"], alarm_t), tms_shipment(exp[0]["shipment_id"], end)
    ok2 = (e0["state"] == "in transit" and e0["t_arrive"] is None and e0["pod"] is None and e0["last_temperature"]
           and e0["last_temperature"]["t_recorded"] <= alarm_t and e0["temperature_in_range"] and e0["planned_arrive"] > alarm_t
           and e1["state"] == "delivered, POD signed" and e1["pod"]["cases_received"] == e1["pod"]["cases_delivered"]
           and e1["temperature"][-1]["kind"] == "at_delivery" and tms_shipment(exp[0]["shipment_id"], _add_min(e1["t_depart"], -1))["state"] == "not departed")
    line("11a trace.lot %s as of %s: one transport line per delivery line (%d), departure = ERP goods issue; the export trip %s in transit (last "
         "temperature summary %s, in range, planned arrival %s), delivered with a signed POD by %s; not departed one minute before"
         % (lot, alarm_t, len(sm), exp[0]["shipment_id"], e0["last_temperature"]["to"] if e0["last_temperature"] else "-", e0["planned_arrive"], end),
         ok and ok2, "\n".join(sm))
    # 11b: the daily cleans of the lot's slicer; the evidence window opens at its last deep clean, not at a daily clean
    eq = next(e for e in tr["equipment"] if e.startswith("SL-"))
    w = tr["equipment"][eq]["window"]
    kinds = sorted({c["clean_type"] for c in tr["equipment"][eq]["cleans"]})
    unsigned = [(c["clean_id"], c["steps_not_signed"]) for c in cip_cleans(None, "2026-07-01", end, end) if c["steps_not_signed"]]
    ok = (w["last_cleaning_before_run"]["value"] == "deep" and "daily_full" in kinds and "short" in kinds
          and unsigned == [("CIP-26304-SL3-F", ["disinfect"])])
    cs = [c for c in cip_cleans("SL-3", "2026-10-31", "2026-11-01", end) if c["clean_id"] == "CIP-26304-SL3-F"]
    ok = ok and len(cs) == 1 and cs[0]["clean_type"] == "daily_full" and cs[0]["t_end"] < "2026-11-01T06:00" and cs[0]["planned_minutes"] > \
        (int(cs[0]["t_end"][11:13]) * 60 + int(cs[0]["t_end"][14:16]) + 1440 - 22 * 60 - 45)
    line("11b the window of %s opens at its last deep clean %s; the window shows daily full and short cleans; one clean of the whole history has "
         "an unsigned step: CIP-26304-SL3-F (slicer 3, Day -1 evening, disinfection not signed, ended before its planned minutes)"
         % (eq, w["last_cleaning_before_run"]["source_record_id"]), ok, json.dumps(unsigned))
    # 11c: the milk of each make-lot: about 10 litres a kg through the pasteuriser, from runs unloaded before it started
    ok = True
    for u in tr["upstream"]:
        p = u["pasteurisation"][0]
        kg = u["run"]["qty"]
        ok = ok and 9.5 <= p["litres"] / kg <= 10.5 and len(u["tanker_runs"]) == 2 and all(r["t_unload_end"] <= u["run"]["t_start"] for r in u["tanker_runs"])
    line("11c the make-lots of %s: 9.5 to 10.5 L of milk per kg through the pasteuriser, each from the two runs unloaded before it started" % lot, ok)
    # 11d: lab receipt and wording on the evidence rows
    pt = [s for s in tr["product_tests"]["samples"] if s["latest_result"]]
    ok = bool(pt) and all(s["latest_result"]["detail"]["t_received"] == _add_min(s["sent"]["t_event"], 45) and "in 25 g" in s["latest_result"]["detail"]["result_text"]
                          for s in pt)
    line("11d the lot's product test: received by the lab 45 minutes after it was sent (the courier van), the result 'in 25 g'", ok)


def _checks_status_A(line):
    """10: the computed status of lots in alarm A's world (spec 5.9)."""
    LOT = "L263053A"
    T = ("2026-11-03T14:59", "2026-11-03T15:00", "2026-11-03T15:34", "2026-11-03T15:35", "2026-11-05T18:00")
    s = {t: lot_status(LOT, t) for t in T}
    ok = all(s[t]["batch_status"] == "unrestricted" and s[t]["decisions"] == [] and all(not l["notified"] for l in s[t]["lines"])
             and s[t]["stock"]["packs_at_dairy"] == 0 for t in T[:3])
    ok = ok and [l["state"] for l in s[T[0]]["lines"]] == ["delivered"] * 4 + ["in transit"]
    a = s[T[3]]
    ok2 = (a["batch_status"] == "restricted" and a["batch_status_decision"] == "QD-26-0002"
           and [(d["action"], d["version"], d["decision_id"], d["basis"]) for d in a["decisions"]] == [("recall", 1, "QD-26-0002", "cip_manual_cleans:CIP-26301-SL3-1")]
           and all([x["notice"] for x in l["notified"]] and not l["acknowledged"] for l in a["lines"]))
    e = s[T[4]]
    ok3 = (all(l["state"] == "delivered" and len(l["notified"]) == 1 and len(l["acknowledged"]) == 1 for l in e["lines"])
           and [bool(l["stock_reported"]) for l in e["lines"]] == [True, True, True, True, False]
           and all(x["packs_on_hand"] <= l["packs"] for l in e["lines"] for x in l["stock_reported"]))
    line("10a status of L263053A: batch unrestricted, no decision, 4 lines delivered and 1 in transit until 15:34; from 15:35 batch restricted, recall "
         "signed v1 (QD-26-0002, basis the deep clean CIP-26301-SL3-1), 5 lines notified; at 2026-11-05T18:00 all delivered, acknowledged, 4 stock reports",
         ok and ok2 and ok3, json.dumps([s[t]["batch_status"] for t in T]))
    h0, h1 = lot_status("L263073A", "2026-11-03T15:00"), lot_status("L263073A", "2026-11-03T15:35")
    r0, r1 = lot_status("L263074A", "2026-11-05T15:34"), lot_status("L263074A", "2026-11-05T15:35")
    ok = (h0["batch_status"] == "unrestricted" and h0["stock"] == {"packs_at_dairy": 31100, "unrestricted": 0, "restricted": 0, "blocked": 31100}
          and [d["action"] for d in h0["decisions"]] == ["hold"] and h1["batch_status"] == "restricted" and [d["action"] for d in h1["decisions"]] == ["hold", "recall"]
          and h1["stock"]["blocked"] == 31100 and r0["stock"]["blocked"] == 30800 and [d["action"] for d in r0["decisions"]] == ["hold"]
          and r1["stock"] == {"packs_at_dairy": 30800, "unrestricted": 30800, "restricted": 0, "blocked": 0} and [d["action"] for d in r1["decisions"]] == ["hold", "release"]
          and r1["batch_status"] == "unrestricted")
    line("10b held lot L263073A: 31,100 packs blocked at 15:00 (hold), batch restricted at 15:35 (hold, recall); released lot L263074A: blocked until "
         "2026-11-05T15:34, then 30,800 unrestricted (hold, release), batch never restricted", ok)
    o = trace_lot(LOT, "2026-11-03T15:35")
    sm = _summary_lot(o).splitlines()
    ok = o["status"] == lot_status(LOT, "2026-11-03T15:35") and sm[1].startswith("status   batch restricted") and sm[2].startswith("decision recall signed v1 QD-26-0002") \
        and sum(1 for x in sm if x.startswith("line     ")) == 5
    line("10c trace.lot carries the status block; --summary shows it in a few short lines (status, decision, one line per delivery line)", ok, "\n".join(sm[:3]))


def _checks_status_C(line):
    """10: the computed status in alarm C's world: the second scope supersedes the first; a lot no decision names."""
    LOT = "L263051A"
    a, b, c = (lot_status(LOT, t) for t in ("2026-11-03T15:36", "2026-11-05T15:34", "2026-11-05T15:36"))
    ok = ([(d["decision_id"], d["version"], d["basis"]) for d in a["decisions"]] == [("QD-26-0002", 1, "lims_results:26-01159/v1")]
          and [(d["decision_id"], d["version"]) for d in b["decisions"]] == [("QD-26-0002", 1)]
          and [(d["decision_id"], d["version"], d["basis"]) for d in c["decisions"]] == [("QD-26-0003", 2, "cip_manual_cleans:CIP-26303-SL1-1")]
          and "lims_results:26-01190/v1" in c["decisions"][0]["basis_more"] and a["batch_status"] == c["batch_status"] == "restricted"
          and a["batch_status_decision"] == "QD-26-0002" and all(len(l["notified"]) == 1 for l in a["lines"]) and all(len(l["notified"]) == 2 for l in c["lines"]))
    line("10a status of L263051A: recall v1 (QD-26-0002, basis its product report 26-01159 v1) from 2026-11-03T15:35; from 2026-11-05T15:35 only v2 "
         "(QD-26-0003, basis the deep clean CIP-26303-SL1-1 and the positive swab 26-01190); batch restricted since v1; each line notified twice", ok)
    d0, d1 = qms_decisions(None, "2026-11-05T15:34"), qms_decisions(None, "2026-11-05T15:35")
    ok = [x["decision_id"] for x in d0] == ["QD-26-0001", "QD-26-0002"] and [x["decision_id"] for x in d1] == ["QD-26-0001", "QD-26-0003", "QD-26-0004"] \
        and d1[1]["supersedes"] == "QD-26-0002" and [len(x["lots"]) for x in d1] == [4, 8, 2]
    line("10b qms.decisions: at 2026-11-05T15:34 hold and scope v1; at 15:35 hold, scope v2 (supersedes v1, same 8 lots) and the release of 2 lots", ok)
    n = lot_status("L263083A", "2026-11-05T18:00")
    ok = n["batch_status"] == "unrestricted" and n["decisions"] == [] and all(not l["notified"] for l in n["lines"]) and n["stock"]["blocked"] == 0
    sm = _status_lines(n)
    line("10c a hall B lot no decision names (L263083A): batch unrestricted and its stock, no decision, no notice; the summary says only that",
         ok and sm[1] == "decision none recorded", "\n".join(sm[:2]))


def _checks_A(line, base):
    LOT = "L263053A"
    times = ["2026-11-03T14:00", "2026-11-03T14:59", "2026-11-03T15:00", "2026-11-05T15:00"]
    tr = {}
    for t in times:
        try:
            tr[t] = trace_lot(LOT, t)
        except Exception as e:  # pragma: no cover
            line("1  trace.lot at %s runs" % t, False, repr(e))
            return 1
    t1, t2, t3, t4 = times

    # 1 the worked lot at four times
    for t in (t1, t2):
        s = _find_sample(tr[t], "S-26-1153")
        line("1a no result for S-26-1153 at %s (sample known, result None)" % t, s is not None and s["results"] == [] and s["latest_result"] is None,
             str(s and s["results"]))
    s = _find_sample(tr[t3], "S-26-1153")
    line("1b %s: report 26-01159 v1 presumptive, detected" % t3,
         bool(s) and len(s["results"]) == 1 and (s["results"][0]["report_id"], s["results"][0]["version"], s["results"][0]["stage"], s["results"][0]["value"]) == ("26-01159", 1, "presumptive", "detected"),
         str(s and s["results"]))
    s = _find_sample(tr[t4], "S-26-1153")
    line("1c %s: only v2 confirmed, v1 hidden" % t4,
         bool(s) and len(s["results"]) == 1 and (s["results"][0]["version"], s["results"][0]["stage"]) == (2, "confirmed")
         and not _rows_with(tr[t4], "26-01159/v1") and _rows_with(tr[t4], "26-01159/v2"), str(s and s["results"]))
    ok = all(not _rows_with(tr[t], "26-01159/v1") and not _rows_with(tr[t], "26-01159/v2") for t in (t1, t2))
    line("1d no row of report 26-01159 anywhere before 15:00", ok)
    ok = True
    info = []
    for t in times:
        o = tr[t]
        r = o["run"] or {}
        ev = {e["event_type"]: e for e in o["events"]}
        cond = (r.get("t_start") == "2026-11-01T06:05" and r.get("t_end") == "2026-11-01T14:00" and r.get("qty") == 32760
                and "run_start" in ev and "run_end" in ev and ev["run_end"]["qty"] == 32760)
        lk = {(l["link_type"], l["from_id"], l["to_id"]) for l in o["links"]}
        need = {("cut_from", "M2609-14", LOT), ("cut_from", "M2609-15", LOT), ("cut_from", "M2609-16", LOT), ("ran_on", LOT, "SL-3"), ("ran_on", LOT, "LN-3")}
        cond = cond and need <= lk
        pal = o["pallets"]
        cond = cond and len(pal) == 30 and sum(p["packs"] for p in pal) == 32760 and all(p["truck_id"] for p in pal)
        dl = o["deliveries"]
        cond = cond and len(dl) == 5 and sum(d["packs"] for d in dl) == 32760
        late = [d for d in dl if d["truck_id"] == "TR-306-10"]
        others = [d for d in dl if d["truck_id"] != "TR-306-10"]
        cond = cond and len(late) == 1 and all(d["delivered"] for d in others) and all(d["despatched"] for d in dl)
        cond = cond and (bool(late[0]["delivered"]) == (t == t4))
        pt = [s for s in o["product_tests"]["samples"] if s["sample_id"] == "S-26-1158"]
        cond = cond and len(pt) == 1 and pt[0]["latest_result"] and (pt[0]["latest_result"]["report_id"], pt[0]["latest_result"]["value"], pt[0]["latest_result"]["stage"]) == ("26-01157", "not_detected", "screen")
        if not cond:
            ok = False
            info.append(t)
    line("1e run, 5 links, 30 pallets, 5 deliveries = 32,760 packs, product test S-26-1158 visible; TR-306-10 delivered only at %s" % t4, ok, "failed at " + ",".join(info))
    def _ver(t):
        cs = [c for c in tr[t]["equipment"]["SL-3"]["cleans"] if c["clean_id"] == "CIP-26301-SL3-1"]
        return cs and sorted((x["report_id"], x["value"], x["t_recorded"]) for x in cs[0]["linked_swab_results"]) == [
            ("26-01114", "not_detected", "2026-10-31T08:00"), ("26-01115", "not_detected", "2026-10-31T08:00"),
            ("26-01116", "not_detected", "2026-10-31T08:00")] and cs[0]["clean"]["value"] == "deep" and \
            [e["value"] for e in cs[0]["pre_start_checks"]] == ["visual_and_surface_hygiene_test_pass"]
    line("1f deep clean CIP-26301-SL3-1, its pre-start check and its three verification swabs (reports 26-01114 to 26-01116, recorded 2026-10-31T08:00) visible at all four",
         all(_ver(t) for t in times))
    line("1g offcut link to L263055A (typed 2026-11-02T08:00) visible at all four",
         all(any(f["layer2_table"] == "trk_links" and f["grated_lot"] == "L263055A" and f["t_recorded"] == "2026-11-02T08:00" for f in tr[t]["offcuts"]) for t in times))
    _checks_pasteur(line, tr, LOT, ["M2609-14", "M2609-15", "M2609-16"])  # data version 13: cut from 3 make-lots
    _checks_findings(line)
    _checks_qms_common(line, "2026-11-03T15:35", "2026-11-03T15:00", [LOT, "L263073A", "L263074A"])
    _checks_status_A(line)
    _checks_part2(line, LOT, "2026-11-03T15:00")

    # 2 lims.routine for the other machines as of the alarm: the latest sampling (three sites) with its results, and what waits
    P0, P1, A = "2026-10-25", "2026-11-03", "2026-11-03T15:00"
    expected = {"SL-1": (["S-26-1147", "S-26-1148", "S-26-1149"], "2026-10-31T12:45", "2026-11-02T08:00", ["S-26-1178", "S-26-1179", "S-26-1181"]),
                "SL-2": (["S-26-1144", "S-26-1145", "S-26-1146"], "2026-10-31T11:55", "2026-11-02T08:00", []),
                "SL-4": (["S-26-1128", "S-26-1129", "S-26-1131"], "2026-10-30T11:30", "2026-11-01T08:00", []),
                "GR-5": (["S-26-1133", "S-26-1136", "S-26-1137"], "2026-10-30T12:15", "2026-11-01T08:00", ["S-26-1167", "S-26-1168", "S-26-1169"])}
    for eq, (sids, taken, rec, waiting) in expected.items():
        o = lims_routine(eq, P0, P1, A)
        hit = [s for s in o["samples_with_result"] if s["sample_id"] in sids]
        ok = [h["sample_id"] for h in hit] == sids and hit[0]["t_taken"] == taken
        ok = ok and all(h["latest_result"]["t_recorded"] == rec and h["latest_result"]["value"] == "not_detected" and h["latest_result"]["stage"] == "screen"
                        and h["latest_result"]["detail"]["listeria_spp"] == "not_detected" for h in hit)
        # gaps: the period days minus the days of visible results; every covered day is not a gap
        days = _days(P0, P1)
        cov = {s["t_taken"][:10] for s in o["samples_with_result"]}
        ok = ok and o["gap_days"] == [d for d in days if d not in cov] and taken[:10] in cov and not (set(o["gap_days"]) & cov)
        ok = ok and [x["sample_id"] for x in o["samples_waiting"]] == waiting and all(s["t_taken"] <= A for s in o["samples"])
        line("2  lims.routine %s %s..%s as of %s: %s %s.. not_detected (recorded %s), waiting %d, gaps %d days" % (eq, P0, P1, A, sids[0], taken, rec, len(o["samples_waiting"]), len(o["gap_days"])), ok,
             json.dumps(o["gap_days"]))
    # a result recorded after as_of is not used: SL-1 sample S-26-1147 not visible before 2026-11-02T08:00
    o = lims_routine("SL-1", P0, P1, "2026-11-02T07:59")
    s = [x for x in o["samples"] if x["sample_id"] == "S-26-1147"]
    line("2b result of S-26-1147 not visible at 2026-11-02T07:59 (sample listed, waiting, day 2026-10-31 is a gap)",
         len(s) == 1 and not s[0]["result_recorded"] and "2026-10-31" in o["gap_days"])
    # 2c the new swabs at the alarm: taken and waiting at 15:30; with their results at 2026-11-05T15:00
    for eq, n, det in (("SL-4", 3, []), ("GR-5", 3, []), ("SL-3", 3, ["S-26-1194", "S-26-1195"]), ("HALL-B", 2, [])):
        o0 = lims_routine(eq, "2026-11-03", "2026-11-03", "2026-11-03T15:00")
        o1 = lims_routine(eq, "2026-11-03", "2026-11-03", "2026-11-03T15:30")
        o2 = lims_routine(eq, "2026-11-03", "2026-11-03", "2026-11-05T14:59")
        o3 = lims_routine(eq, "2026-11-03", "2026-11-03", "2026-11-05T15:00")
        alarm0 = [x for x in o0["samples"] if x["context"] == "at_alarm"]
        alarm1 = [x for x in o1["samples"] if x["context"] == "at_alarm"]
        alarm2 = [x for x in o2["samples"] if x["context"] == "at_alarm"]
        alarm3 = [x for x in o3["samples"] if x["context"] == "at_alarm"]
        ok = (not alarm0 and len(alarm1) == n and all(not x["result_recorded"] and x["programme"] == "follow_up" for x in alarm1)
              and len(alarm2) == n and all(not x["result_recorded"] for x in alarm2)
              and len(alarm3) == n and all(x["result_recorded"] and x["latest_result"]["t_recorded"] == "2026-11-05T15:00" for x in alarm3)
              and sorted(x["sample_id"] for x in alarm3 if x["latest_result"]["value"] == "detected") == det
              and all(x["latest_result"]["detail"]["listeria_spp"] == ("detected" if x["sample_id"] in det else "not_detected") for x in alarm3))
        line("2c the %d new swabs of %s: none known at 2026-11-03T15:00, taken without a result at 15:30 and 2026-11-05T14:59, with results at 2026-11-05T15:00%s"
             % (n, eq, " (%s detected)" % ", ".join(det) if det else ", not detected"), ok)

    # 3 non-interference on a trimmed copy
    probe_times = ["2026-11-02T06:00", "2026-11-03T14:59", "2026-11-03T15:00", "2026-11-03T15:30", "2026-11-03T15:35", "2026-11-04T00:00", "2026-11-05T14:59",
                   "2026-11-05T15:00", "2026-11-05T15:35", "2026-11-06T18:00"]

    def probes(t):
        return {
            "trace.lot": trace_lot(LOT, t),
            "trace.equipment SL-3": trace_equipment("SL-3", "2026-10-25", "2026-11-05", t),
            "lims.routine SL-2": lims_routine("SL-2", "2026-10-25", "2026-11-05", t),
            "lims.routine SL-4": lims_routine("SL-4", "2026-10-25", "2026-11-05", t),
            "lims.routine HALL-B": lims_routine("HALL-B", "2026-10-25", "2026-11-05", t),
            "lims.routine lot": lims_routine(LOT, None, None, t),
            "lims.results": lims_results("S-26-1153", t),
            "lims.samples": lims_samples("SL-3", "2026-10-25", "2026-11-05", t),
            "erp.deliveries": erp_deliveries(LOT, t),
            "erp.stock": erp_stock("L263073A", t),
            "erp.stock L263074A": erp_stock("L263074A", t),
            "wms.pallets": wms_pallets(LOT, t),
            "mc.runs": mc_runs("M2609-14", t),
            "mes.pasteurisation M2609-14": mes_pasteurisation("M2609-14", None, None, t),
            "mes.pasteurisation PAST-1": mes_pasteurisation("PAST-1", "2026-10-25", "2026-11-06", t),
            "lims.findings": lims_findings(None, "2026-07-27", "2026-11-06", t),
            "mes.runs LN-3": mes_runs("LN-3", "2026-10-30", "2026-11-03", t),
            "cip.cleans": cip_cleans("SL-3", "2026-10-25", "2026-11-05", t),
            "cip.cycles": cip_cycles(None, "2026-10-30", "2026-11-03", t),
            "cmms.orders": cmms_orders("LN-3", t),
            "forms.offcuts": forms_offcuts("L263055A", t),
            "tms.shipment TR-306-10": tms_shipment("TR-306-10", t),
            "tms.shipments": tms_shipments(LOT, t),
            **_qms_probes(t, ["L263073A", "L263074A"]),
        }
    _noninterference(line, base, probes, probe_times)

    # 4 file unchanged, read-only
    _readonly(line, base, lambda: [trace_lot(LOT, "2026-11-05T15:00"), trace_equipment("SL-3", "2026-10-25", "2026-11-05", "2026-11-05T15:00")])

    # 5 no verdict label
    _no_verdict(line, tr, "the worked lot")

    # as-of required
    try:
        trace_lot(LOT, None)
        okreq = False
    except ValueError:
        okreq = True
    line("6  as_of is required and checked", okreq)


def _checks_C(line, base):
    """Alarm C's world (spec 7.6): the named lot's own product test is the alarm; new swabs of the hall A machines."""
    LOT, SMP, REP = "L263051A", "S-26-1159", "26-01159"
    times = ["2026-11-03T14:59", "2026-11-03T15:00", "2026-11-04T15:00", "2026-11-05T15:00"]
    tr = {t: trace_lot(LOT, t) for t in times}
    t1, t2, t3, t4 = times

    def ptest(t):
        return [x for x in tr[t]["product_tests"]["samples"] if x["sample_id"] == SMP]
    # 1 the product test of the named lot at four times
    p = ptest(t1)
    line("1a %s: product sample %s of %s taken and sent, no result (no row of report %s anywhere)" % (t1, SMP, LOT, REP),
         len(p) == 1 and p[0]["t_taken"] == "2026-11-01T13:30" and p[0]["sent"] and p[0]["results"] == [] and p[0]["latest_result"] is None
         and not _rows_with(tr[t1], REP + "/v1") and not _rows_with(tr[t1], REP + "/v2"), str(p and p[0]["results"]))
    for t in (t2, t3):
        p = ptest(t)
        line("1b %s: report %s v1, presumptive, detected (Listeria spp. not asked on a product)" % (t, REP),
             len(p) == 1 and len(p[0]["results"]) == 1 and (p[0]["latest_result"]["report_id"], p[0]["latest_result"]["version"],
                                                              p[0]["latest_result"]["stage"], p[0]["latest_result"]["value"]) == (REP, 1, "presumptive", "detected")
             and p[0]["latest_result"]["t_recorded"] == "2026-11-03T15:00" and "listeria_spp" not in (p[0]["latest_result"]["detail"] or {}),
             str(p and p[0]["results"]))
    p = ptest(t4)
    line("1c %s: only v2 confirmed, v1 hidden" % t4,
         len(p) == 1 and len(p[0]["results"]) == 1 and (p[0]["latest_result"]["version"], p[0]["latest_result"]["stage"]) == (2, "confirmed")
         and not _rows_with(tr[t4], REP + "/v1") and _rows_with(tr[t4], REP + "/v2"), str(p and p[0]["results"]))
    # 1d run, links, pallets, deliveries; the importer truck arrives on Day +4 05:52
    ok, info = True, []
    for t in times:
        o = tr[t]
        r = o["run"] or {}
        lk = {(l["link_type"], l["from_id"], l["to_id"]) for l in o["links"]}
        need = {("cut_from", m, LOT) for m in ("M2609-08", "M2609-09", "M2609-10")} | {("ran_on", LOT, "SL-1"), ("ran_on", LOT, "LN-1")}
        dl = o["deliveries"]
        cond = (r.get("t_start") == "2026-11-01T06:00" and r.get("qty") == 28960 and need <= lk and len(o["pallets"]) == 26
                and sum(x["packs"] for x in o["pallets"]) == 28960 and len(dl) == 4 and sum(d["packs"] for d in dl) == 28960
                and all(d["despatched"] for d in dl)
                and all(bool(d["delivered"]) == (d["truck_id"] != "TR-306-10" or t >= "2026-11-05T05:52") for d in dl))
        if not cond:
            ok = False
            info.append(t)
    line("1d run 28,960 packs on SL-1 and LN-1, 3 make-lots, 26 pallets, 4 deliveries; TR-306-10 delivered only from 2026-11-05T05:52", ok, ",".join(info))
    # 1e the new swabs of slicer 1 (the lot's slicer) inside the trace
    def alarm_sw(t):
        return [x for x in tr[t]["equipment"]["SL-1"]["routine"]["samples"] if x["context"] == "at_alarm"]
    a1, a3, a4 = alarm_sw(t2), alarm_sw(t3), alarm_sw(t4)
    det = sorted(x["sample_id"] for x in a4 if x["latest_result"] and x["latest_result"]["value"] == "detected")
    line("1e new swabs of SL-1: not in the records at 15:00; taken and sent without a report at 2026-11-04T15:00; reports at 2026-11-05T15:00 (blade S-26-1190 detected)",
         not a1 and len(a3) == 3 and all(x["sent"] and not x["result_recorded"] for x in a3) and len(a4) == 3
         and all(x["result_recorded"] and x["latest_result"]["t_recorded"] == "2026-11-05T15:00" for x in a4) and det == ["S-26-1190"],
         "%d / %d / %s" % (len(a1), len(a3), det))
    # 1f the routine set of SL-1 of Day +2 (taken 12:50 before the alarm) and the verification swabs of its deep clean
    o = tr[t2]["equipment"]["SL-1"]
    cs = [c for c in o["cleans"] if c["clean_id"] == "CIP-26303-SL1-1"]
    rt = [x for x in o["routine"]["samples"] if x["sample_id"] in ("S-26-1178", "S-26-1179", "S-26-1181")]
    line("1f SL-1 at the alarm: deep clean CIP-26303-SL1-1 with three negative verification swabs (26-01143 to 26-01145); routine set S-26-1178.. waiting",
         len(cs) == 1 and sorted(x["report_id"] for x in cs[0]["linked_swab_results"]) == ["26-01143", "26-01144", "26-01145"]
         and all(x["value"] == "not_detected" for x in cs[0]["linked_swab_results"]) and len(rt) == 3 and not any(x["result_recorded"] for x in rt))
    _checks_pasteur(line, tr, LOT, ["M2609-08", "M2609-09", "M2609-10"])
    _checks_findings(line)
    _checks_qms_common(line, "2026-11-03T15:35", "2026-11-03T15:00", [LOT, "L263071A", "L263072A", "L263083A"])
    _checks_status_C(line)
    _checks_part2(line, LOT, "2026-11-03T15:00")
    # 2 the other hall A machines at the alarm: new swabs taken at 15:10, results 48 hours later, all negative
    for eq, n in (("SL-2", 3), ("LN-1", 1), ("LN-2", 1), ("HALL-A", 2)):
        o0, o1, o2, o3 = (lims_routine(eq, "2026-11-03", "2026-11-03", t) for t in ("2026-11-03T15:00", "2026-11-03T15:30", "2026-11-05T14:59", "2026-11-05T15:00"))
        al = [[x for x in o["samples"] if x["context"] == "at_alarm"] for o in (o0, o1, o2, o3)]
        ok = (not al[0] and len(al[1]) == n and all(not x["result_recorded"] and x["programme"] == "follow_up" for x in al[1])
              and len(al[2]) == n and all(not x["result_recorded"] for x in al[2]) and len(al[3]) == n
              and all(x["result_recorded"] and x["latest_result"]["value"] == "not_detected" and x["latest_result"]["detail"]["listeria_spp"] == "not_detected"
                      and x["latest_result"]["t_recorded"] == "2026-11-05T15:00" for x in al[3]))
        line("2  the %d new swabs of %s: none known at 2026-11-03T15:00, taken without a result at 15:30 and 2026-11-05T14:59, not detected at 2026-11-05T15:00" % (n, eq), ok)
    # 2b in this world the slicer 3 blade swab of Day 0 is an ordinary negative, reported 2026-11-03T08:00
    r0, r1 = lims_results("S-26-1153", "2026-11-03T07:59"), lims_results("S-26-1153", "2026-11-03T15:00")
    line("2b S-26-1153 (slicer 3 blade, Day 0): no result at 07:59, one negative screen report (26-01151) from 2026-11-03T08:00",
         r0 == [] and len(r1) == 1 and (r1[0]["report_id"], r1[0]["stage"], r1[0]["value"]) == ("26-01151", "screen", "not_detected"))
    # 2c holds and releases
    st = {lid: [(e["event_type"], e["t_event"]) for e in erp_stock(lid, "2026-11-06T18:00") if e["layer2_table"] == "trk_events"]
          for lid in ("L263071A", "L263071B", "L263072A", "L263072B")}
    line("2c hall A stock: four holds at the alarm; L263072A and L263072B released at 2026-11-05T15:35; nothing before the alarm",
         st == {"L263071A": [("hold", "2026-11-03T15:00")], "L263071B": [("hold", "2026-11-03T15:00")],
                "L263072A": [("hold", "2026-11-03T15:00"), ("release", "2026-11-05T15:35")],
                "L263072B": [("hold", "2026-11-03T15:00"), ("release", "2026-11-05T15:35")]}
         and erp_stock("L263072A", "2026-11-03T14:59") == [] and len(erp_stock("L263072A", "2026-11-05T15:34")) == 2, str(st))
    # 3 non-interference
    probe_times = ["2026-11-02T06:00", "2026-11-03T14:59", "2026-11-03T15:00", "2026-11-03T15:30", "2026-11-03T15:35", "2026-11-04T15:00", "2026-11-05T14:59",
                   "2026-11-05T15:00", "2026-11-05T15:35", "2026-11-06T18:00"]

    def probes(t):
        return {
            "trace.lot": trace_lot(LOT, t),
            "trace.equipment SL-1": trace_equipment("SL-1", "2026-10-25", "2026-11-05", t),
            "lims.routine SL-2": lims_routine("SL-2", "2026-10-25", "2026-11-05", t),
            "lims.routine HALL-A": lims_routine("HALL-A", "2026-10-25", "2026-11-05", t),
            "lims.routine lot": lims_routine(LOT, None, None, t),
            "lims.results": lims_results(SMP, t),
            "lims.samples": lims_samples("SL-1", "2026-10-25", "2026-11-05", t),
            "erp.deliveries": erp_deliveries(LOT, t),
            "erp.stock L263071A": erp_stock("L263071A", t),
            "erp.stock L263072A": erp_stock("L263072A", t),
            "wms.pallets": wms_pallets(LOT, t),
            "mc.runs": mc_runs("M2609-08", t),
            "mes.pasteurisation PAST-2": mes_pasteurisation("PAST-2", "2026-10-25", "2026-11-06", t),
            "lims.findings": lims_findings(None, "2026-07-27", "2026-11-06", t),
            "mes.runs LN-1": mes_runs("LN-1", "2026-10-30", "2026-11-03", t),
            "cip.cleans": cip_cleans("SL-1", "2026-10-25", "2026-11-05", t),
            "cmms.orders": cmms_orders("LN-1", t),
            "forms.offcuts": forms_offcuts("L263055A", t),
            "tms.shipments": tms_shipments(LOT, t),
            **_qms_probes(t, ["L263071A", "L263072A"]),
        }
    _noninterference(line, base, probes, probe_times)
    # 4, 5
    _readonly(line, base, lambda: [trace_lot(LOT, "2026-11-05T15:00"), trace_equipment("SL-1", "2026-10-25", "2026-11-05", "2026-11-05T15:00")])
    _no_verdict(line, tr, "the named lot " + LOT)


# ---------------------------------------------------------------------------------------------------------------
# CLI

def main(argv=None):
    ap = argparse.ArgumentParser(description="Read-only query layer over the records database of one alarm world (layer 2 only).")
    ap.add_argument("func", nargs="?", help="e.g. trace.lot, trace.equipment, lims.routine, erp.deliveries")
    ap.add_argument("args", nargs="*", help="function arguments, as_of excluded ('-' = None)")
    ap.add_argument("--as-of", dest="as_of", help="YYYY-MM-DDTHH:MM")
    ap.add_argument("--summary", action="store_true", help="short human table instead of JSON")
    ap.add_argument("--check", action="store_true", help="run the tests (both worlds) and exit non-zero on failure")
    ap.add_argument("--alarm", choices=sorted(DB_PATHS), default="A", help="alarm world to read: A = records.sqlite (default), C = records-C.sqlite")
    ap.add_argument("--db", help="path of a records database file (overrides --alarm)")
    ns = ap.parse_args(argv)
    if ns.check:
        return run_checks()
    use_db(ns.db or DB_PATHS[ns.alarm])
    if not ns.func or "." not in ns.func:
        ap.error("give a function such as trace.lot")
    space, name = ns.func.split(".", 1)
    fn = getattr(NAMESPACES.get(space), name, None) if space in NAMESPACES else None
    if fn is None:
        ap.error("unknown function %s" % ns.func)
    if not ns.as_of:
        ap.error("--as-of is required")
    params = [p for p in inspect.signature(fn).parameters if p != "as_of"]
    vals = [None if a == "-" else a for a in ns.args]
    if len(vals) > len(params):
        ap.error("too many arguments (%s takes %s, then --as-of)" % (ns.func, ", ".join(params)))
    out = fn(**dict(zip(params, vals)), as_of=ns.as_of)
    print(summary(ns.func, out) if ns.summary else json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
