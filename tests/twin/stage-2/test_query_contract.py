"""Generic checks of the unchanged query contract over the published history.

Run: python -B tests/twin/stage-2/test_query_contract.py (or the group tests/twin/groups/query.py)
The history is read-only. The original noninterference helper makes disposable
tracking-trimmed copies exclusively below the output folder tests/_out/query.
"""

import argparse
from datetime import date, timedelta
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402  (puts backend/twin and the frozen deck/sim on the import path)

STAGE = _support.out("query")   # scratch copies and temporary folders go here
import query_records as q  # noqa: E402


TIMES = (
    "2026-07-26T23:59",  # before packing starts
    "2026-08-26T12:01",  # day 30, production in progress
    "2026-11-03T15:00",  # prepared intake clock, ordinary samples still pending
    "2026-11-06T18:00",  # end, five open shift-B runs
)


def lot_code(day, line):
    return "L%02d%03d%dA" % (day.year % 100, day.timetuple().tm_yday, line)


def contexts(base):
    out = {}
    with sqlite3.connect(base.resolve().as_uri() + "?mode=ro", uri=True) as conn:
        for t in TIMES:
            now = date.fromisoformat(t[:10])
            if t >= "2026-11-01T00:00":
                packed = date(2026, 11, 1)
            elif t < "2026-07-27T00:00":
                packed = date(2026, 7, 27)
            else:
                packed = now - timedelta(days=1)
            lot = lot_code(packed, 3)
            # Test identifiers come from the full tracking contract, never from
            # simulator answer keys or an alarm/case. Each probe still uses as_of.
            made = conn.execute("SELECT from_id FROM trk_links WHERE link_type='cut_from' "
                                "AND to_id=? ORDER BY from_id LIMIT 1", (lot,)).fetchone()[0]
            shipment = conn.execute("SELECT truck_id FROM trk_deliveries WHERE lot_id=? "
                                   "AND channel='export' ORDER BY truck_id LIMIT 1", (lot,)).fetchone()[0]
            sample = conn.execute("SELECT subject_id FROM trk_events WHERE event_type='sample_taken' "
                                  "AND ref_id=? AND location_id IS NULL ORDER BY subject_id", (lot,)).fetchone()[0]
            swab = conn.execute("SELECT subject_id FROM trk_events WHERE event_type='sample_taken' "
                                "AND location_id='SL-3' AND substr(t_event,1,10)=? "
                                "AND json_extract(detail,'$.site')='blade'", (packed.isoformat(),)).fetchone()
            if swab is None:
                swab = conn.execute("SELECT subject_id FROM trk_events WHERE event_type='sample_taken' "
                                    "AND location_id='SL-3' ORDER BY t_event,subject_id LIMIT 1").fetchone()
            out[t] = dict(lot=lot, make=made, shipment=shipment,
                          grated=lot_code(packed, 5), sample=sample,
                          swab=swab[0],
                          lo=(now - timedelta(days=2)).isoformat(),
                          hi=(now + timedelta(days=2)).isoformat())
    return out


def specs(c):
    period = dict(from_=c["lo"], to=c["hi"])
    return {
        "mes.runs": dict(line="LN-3", **period),
        "mes.pasteurisation": dict(make_lot_or_pasteuriser=c["make"], from_=None, to=None),
        "cip.cycles": dict(equipment="VAT-1", **period),
        "cip.cleans": dict(equipment="SL-3", **period),
        "lims.samples": dict(equipment="SL-3", **period),
        "lims.results": dict(sample=c["sample"]),
        "lims.routine": dict(equipment_or_lot="SL-3", **period),
        "lims.findings": dict(equipment=None, from_="2026-07-27", to="2026-11-06"),
        "erp.deliveries": dict(lot=c["lot"]),
        "erp.stock": dict(lot=c["lot"]),
        "wms.pallets": dict(lot=c["lot"]),
        "mc.runs": dict(make_lot=c["make"]),
        "cmms.orders": dict(equipment="LN-3", **period),
        "forms.offcuts": dict(grated_lot=c["grated"]),
        "trace.lot": dict(lot_id=c["lot"]),
        "trace.equipment": dict(equipment_id="SL-3", **period),
        "trace.status": dict(lot_id=c["lot"]),
        "tms.shipment": dict(shipment_id=c["shipment"]),
        "tms.shipments": dict(lot=c["lot"]),
        "qms.cases": {},
        "qms.decisions": dict(case=None),
        "qms.notices": dict(case=None),
        "qms.replies": dict(case=None),
        "qms.actions": dict(case_or_nc=None),
        "qms.nonconformances": dict(equipment=None, from_=None, to=None),
    }


def function(name):
    namespace, name = name.split(".")
    return getattr(q.NAMESPACES[namespace], name)


def main():
    # Every check runs unchanged; only the page cache of the connections the query layer opens is larger.
    with _support.page_cache(q):
        return run_contract()


def run_contract():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=_support.paths.HISTORY)
    args = parser.parse_args()
    base = args.db.resolve()
    before = q._sha(base)
    temporary_before = set(STAGE.glob("qr_check_*"))
    checks = []

    def line(name, ok, info=""):
        checks.append(bool(ok))
        print(("PASS " if ok else "FAIL ") + name + ((": " + info) if info else ""), flush=True)

    cases = contexts(base)
    expected_names = {space + "." + name for space, namespace in q.NAMESPACES.items()
                      for name in vars(namespace)}
    line("all 25 public named APIs are represented",
         set(specs(cases[TIMES[0]])) == expected_names and len(expected_names) == 25)
    cache = {}

    def probes(t):
        output = {name: function(name)(**params, as_of=t) for name, params in specs(cases[t]).items()}
        c = cases[t]
        # Additional variants exercise product routines, the pending machine
        # swab, pasteuriser lookup, and a known-present offcut record.
        output["lims.routine product"] = q.lims_routine(c["lot"], None, None, t)
        output["lims.results swab"] = q.lims_results(c["swab"], t)
        output["mes.pasteurisation unit"] = q.mes_pasteurisation("PAST-1", c["lo"], c["hi"], t)
        output["forms.offcuts present"] = q.forms_offcuts("L263055A", t)
        if Path(q._state["path"]).resolve() == base:
            cache[t] = output
        return output

    try:
        q.use_db(base)
        # Preserve the helper unchanged, including its creation/trimming/removal
        # of copies. Only its stdlib temporary-directory root is scoped locally.
        with patch.object(tempfile, "tempdir", str(STAGE)):
            q._noninterference(line, base, probes, list(TIMES))
        q._no_verdict(line, cache, "all 29 public-API probes")
        for equipment, lot, site in (
            (None, "L263051A", None),
            ("SL-3", None, "blade"),
        ):
            samples = q.lims_samples(equipment, "2026-11-01", "2026-11-01", TIMES[-1], lot=lot)
            matching = [s for s in samples if s["site"] == site]
            assert len(matching) == 1, matching
            sample = matching[0]
            sid = sample["sample_id"]
            expected = sample["results"]
            by_sample = q.lims_results(sid, TIMES[-1])
            by_report = q.lims_results("REP/" + sid, TIMES[-1])
            line("lims.results resolves an engine sample ID " + sid,
                 bool(expected) and by_sample == expected == by_report,
                 "lims.samples=%d, by-sample=%d, by-report=%d" %
                 (len(expected), len(by_sample), len(by_report)))
        # Original check 6, verbatim behavior, followed by every public API.
        try:
            q.trace_lot("L263053A", None)
            required = False
        except ValueError:
            required = True
        line("6  as_of is required and checked (original trace.lot check)", required)
        failures = []
        invalids = (None, "", "2026-11-03", "2026-11-03T15:00:00", "not-a-story-time")
        for name, params in specs(cases[TIMES[-1]]).items():
            for value in invalids:
                try:
                    function(name)(**params, as_of=value)
                except ValueError:
                    continue
                except Exception as exc:
                    failures.append((name, repr(value), type(exc).__name__))
                else:
                    failures.append((name, repr(value), "accepted"))
        line("25 APIs reject five missing/malformed as_of values (125 calls)",
             not failures, json.dumps(failures))
        q._readonly(line, base, lambda: q.mes_runs("LN-3", "2026-11-01", "2026-11-03", TIMES[-1]))
        for t in TIMES:
            for table in q.TRK_TABLES:
                rows = q._visible(table, t)
                line("visible timestamps %s %s" % (t, table),
                     all(r["t_recorded"] <= t for r in rows))
        line("all outputs remain deterministic on repeated reads",
             cache[TIMES[-1]] == probes(TIMES[-1]))
    finally:
        q.use_db()
    line("noninterference scratch directories removed",
         set(STAGE.glob("qr_check_*")) == temporary_before)
    line("published database checksum unchanged", q._sha(base) == before)
    print("PUBLISHED_SHA256", before, flush=True)
    print("SCRATCH_DATABASES", json.dumps(sorted(p.name for p in STAGE.rglob("*.sqlite"))), flush=True)
    print("%d checks, %d failed" % (len(checks), checks.count(False)), flush=True)
    return int(not all(checks))


if __name__ == "__main__":
    sys.exit(main())
