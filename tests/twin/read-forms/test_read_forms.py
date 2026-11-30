"""The rule's read forms give exactly what the frozen read gives (lane P2, 16 November 2026).

twin_rules._visible asks query_records._visible for the same rows, named by their row_id, so
that SQLite does not find them through the t_recorded index. twin_rules._rows_in makes a
choice of lots in SQL instead of in Python. Both must return the same rows in the same
order as the plain forms; trace must no longer fetch whole tables to follow a few lots.
"""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402
import query_records as q  # noqa: E402
import twin_rules as rules  # noqa: E402

TWIN = _support.paths.HISTORY
# Between the first and the second version of report REP/S-26-0078 (recorded 5 and 7 August):
# the as-of rule hides the later version here and the earlier one from 7 August on.
BETWEEN, END = "2026-08-06T00:00", "2026-11-06T18:00"
READS = [
    ("trk_events", "", ()),
    ("trk_events", "event_type IN (?,?)", ("run_start", "run_end")),
    ("trk_events", "(ref_id=? AND event_type='loaded') OR (subject_id=? AND event_type='stock_in')",
     ("L262144A", "L262144A")),
    ("trk_evidence", "kind IN ('swab_result','product_result')", ()),
    ("trk_evidence", "report_id=?", ("REP/S-26-0078",)),
    ("trk_links", "link_type='ran_on' AND from_type='pack_lot'", ()),
    ("trk_lots", "lot_type='pack_lot'", ()),
    ("trk_deliveries", "", ()),
]


class ReadForms(unittest.TestCase):
    def tearDown(self):
        q.use_db()

    def test_row_id_form_returns_the_frozen_read(self):
        for db in (TWIN, q.DB_PATHS["A"]):
            q.use_db(db)
            q._conn().execute("PRAGMA cache_size=-262144")   # as the server gives its connections
            for at in (BETWEEN, END):
                for table, where, params in READS:
                    with self.subTest(db=db.name, at=at, table=table, where=where):
                        self.assertEqual(rules._visible(table, at, where, params),
                                         q._visible(table, at, where, params))
        q.use_db(TWIN)
        versions = [[r["version"] for r in rules._visible("trk_evidence", at, "report_id=?", ("REP/S-26-0078",))]
                    for at in (BETWEEN, END)]
        self.assertEqual(versions, [[1], [2]])   # the as-of rule is still applied

    def test_choice_in_sql_equals_choice_in_python(self):
        q.use_db(q.DB_PATHS["A"])
        lots = sorted({r["lot_id"] for r in q._visible("trk_lots", END, "lot_type='pack_lot'")})
        many = lots[:rules.IN_CHUNK + 5]                       # two statements
        self.assertGreater(len(lots), rules.IN_CHUNK)
        pallets = sorted({r["lot_id"] for r in q._visible("trk_lots", END, "lot_type='pallet'")})
        too_many = pallets[:rules.IN_CHUNK * rules.IN_CHUNKS + 1]   # past the limit: chosen in Python
        self.assertGreater(len(too_many), rules.IN_CHUNK * rules.IN_CHUNKS)
        for values in (lots[-3:], [], ["NO-SUCH-LOT"], lots[:2] + [None], lots[:2] + [17], many):
            with self.subTest(values=len(values)):
                wanted = set(values)
                expected = [r for r in rules._rows("trk_links", END, "link_type='on_pallet'")
                            if r["from_id"] in wanted]
                self.assertEqual(rules._rows_in("trk_links", END, "link_type='on_pallet'", "from_id", values),
                                 expected)
        expected = [r for r in rules._rows("trk_lots", END) if r["lot_id"] in set(too_many)]
        self.assertEqual(rules._rows_in("trk_lots", END, "", "lot_id", too_many), expected)
        self.assertEqual(len(expected), len(too_many))

    def test_trace_and_own_stock_fetch_only_what_they_follow(self):
        q.use_db(q.DB_PATHS["A"])
        whole = sum(len(q._visible(t, END)) for t in ("trk_links", "trk_lots", "trk_deliveries"))
        stock = len(q._visible("trk_events", END, "event_type IN ('stock_in','stock_out','loaded')"))
        fetched, visible = [], q._visible

        def counting(*a, **k):
            rows = visible(*a, **k)
            fetched.append(len(rows))
            return rows
        with patch.object(q, "_visible", side_effect=counting):
            traced = rules.trace(["L263053A"], END)
            for_trace = sum(fetched)
            del fetched[:]
            kept = rules.own_stock(["L263053A", "L263043A"], END)
            for_stock = sum(fetched)
        self.assertTrue(traced["farms"] and traced["pallets"] and traced["customers"])
        self.assertIsInstance(kept, list)
        # The trace of one lot used to fetch every link, lot and delivery; the stock of two
        # lots every stock move and loading of the history.
        self.assertLess(for_trace, whole / 4)
        self.assertLess(for_stock, stock / 20)

    def test_grated_lot_trace_follows_its_offcut_sheet_and_nothing_else(self):
        # #67: a grated lot reaches its farms only through its paper offcut sheet. The history keeps
        # in the alarm week only the sheets of 31 Oct and 1 Nov (offcut_sheets.kept_pattern), so
        # L263075B (line 5, 3 Nov, still being packed at 15:00) has no farm, by the records.
        q.use_db(TWIN)
        at = "2026-11-03T15:00"
        grated = rules.trace(["L263055A"], at)
        sources = sorted(e["from_id"] for e in grated["links"]
                         if e["link_type"] == "offcut_from" and e["to_id"] == "L263055A")
        self.assertEqual(sources, ["L263053A", "L263054A"])
        upstream = [rules.trace([s], at) for s in sources]
        self.assertTrue(grated["farms"] and grated["silo_lots"])
        self.assertEqual(grated["farms"], sorted(set().union(*(t["farms"] for t in upstream))))
        self.assertEqual(grated["silo_lots"], sorted(set().union(*(t["silo_lots"] for t in upstream))))
        packing = rules.trace(["L263075B"], at)
        self.assertEqual((packing["farms"], packing["silo_lots"], packing["nodes"]), ([], [], []))
        later = rules.trace(["L263075B"], END)
        self.assertTrue(later["pallets"] and later["customers"])     # the lot is known by then
        self.assertEqual((later["farms"], later["silo_lots"]), ([], []))
        self.assertFalse(any(e["link_type"] == "offcut_from" for e in later["links"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
