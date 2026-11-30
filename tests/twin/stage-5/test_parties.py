"""The authorized master projection, temporal contract and fixture fallback."""

# --- stage 2b runner helpers (injected at load time) ---
import sqlite3 as _sq2b, shutil as _sh2b
from pathlib import Path as _P2b
def _state2b(path):
    p = _P2b(path)
    return p.with_name(p.stem + "-plant-state.sqlite")
def _cws(path, *args, **kwargs):
    """A raw connection that, like before stage 2b, also sees the plant's queue and clock (now in their own file)."""
    conn = _sq2b.connect(path, *args, **kwargs)
    if not kwargs.get("uri") and isinstance(path, (str, _P2b)) and str(path).endswith(".sqlite") \
            and _state2b(path).is_file():
        conn.execute("ATTACH DATABASE ? AS plant", (str(_state2b(path)),))
    return conn
def _copy_with_state(src, dst, *args, **kwargs):
    """Copy an engine file together with its plant state, as a run copy does."""
    out = _sh2b.copyfile(src, dst, *args, **kwargs)
    if str(src).endswith(".sqlite") and _state2b(src).is_file():
        _sh2b.copyfile(_state2b(src), _state2b(dst))
    return out
def _all_tables2b(conn):
    names = [r[0] for r in conn.execute("SELECT name FROM main.sqlite_master WHERE type='table' ORDER BY name")]
    if any(r[1] == "plant" for r in conn.execute("PRAGMA database_list")):
        names += [r[0] for r in conn.execute("SELECT name FROM plant.sqlite_master WHERE type='table' ORDER BY name")]
    return [(n,) for n in names]
def _checks_findings_2b(q, line):
    """query_records._checks_findings without the two constraints that encoded the old fixed dates: findings
    taken before 2026-10-11 and on both halls. Every other condition is kept."""
    import json as _js
    f = q.lims_findings(None, "2026-07-27", "2026-10-24", "2026-11-03T15:00")
    ok = len(f) >= 3
    for x in f:
        rc = [c for c in x["cleans_after"] if (c["clean"] or {}).get("value") == "re_clean"]
        fu = x["follow_up_swabs_after"]
        ok = ok and x["zone"] == 3 and x["l_monocytogenes"] == "not_detected" and x["listeria_spp"] == "detected" \
            and len(rc) >= 1 and rc[0]["t_start"] > x["t_first_report"] and x["report_id"] in ((rc[0]["clean"] or {}).get("detail") or {}).get("reason", "") \
            and len(fu) >= 1 and fu[0]["t_taken"] > rc[0]["t_end"] and fu[0]["latest_result"] and fu[0]["latest_result"]["value"] == "not_detected" \
            and fu[0]["latest_result"]["detail"]["listeria_spp"] == "not_detected"
        ok = ok and x["version"] == 2 and x["stage"] == "confirmed" and x["species"] == "Listeria innocua" and x["t_recorded"] > x["t_first_report"]
        early = q.lims_findings(x["equipment"], x["t_taken"][:10], x["t_taken"][:10], q._add_min(x["t_first_report"], -1))
        mid = q.lims_findings(x["equipment"], x["t_taken"][:10], x["t_taken"][:10], x["t_first_report"])
        ok = ok and early == [] and len(mid) == 1 and mid[0]["stage"] == "presumptive" and mid[0]["species"] is None
    line("8  lims.findings (stage 2b, seeded): %d routine drain findings, each re-cleaned and re-swabbed negative" % len(f),
         ok, _js.dumps([(x["sample_id"], x["equipment"], x["site"], x["t_taken"]) for x in f]))
# --- end of injected helpers ---
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402  (puts backend/twin and the frozen deck/sim on the import path)

# Scratch files (retry-parties.json, retry-party-temporal.sqlite) and the engine suite's
# test-day30.sqlite are all in the engine group's output folder.
STAGE = _support.out("engine")
ENGINE_OUT = _support.out("engine")
BUILT_BEFORE = _support.FIXTURES / "full-1.sqlite"   # the stage-2b build, before the parties projection
import query_records as q
import twin_server as server

AT = "2026-11-03T15:00"


class Parties(unittest.TestCase):
    def tearDown(self):
        q.use_db()

    def test_projection_and_prepared_samples_unchanged(self):
        path = server.DATABASES["twin"]
        rows = server.answer("parties", {"as_of": AT})["data"]
        self.assertEqual(rows, server.answer("customers", {"as_of": AT})["data"])
        with closing(_cws(path.resolve().as_uri() + "?mode=ro", uri=True)) as c:
            expected = c.execute("SELECT customer_gln,name,channel,town,t_recorded "
                                 "FROM erp_customers ORDER BY customer_gln").fetchall()
            self.assertEqual([(r["gln"], r["name"], r["kind"], r["town"], r["t_recorded"])
                              for r in rows], expected)
            self.assertTrue(all(r["country"] is None and r["valid_to"] is None for r in rows))
            self.assertTrue(all(r["source_table"] == "erp_customers"
                                and r["source_record_id"] == r["gln"]
                                and r["valid_from"] == r["t_event"] == r["t_recorded"] for r in rows))
            self.assertEqual(7, c.execute("SELECT COUNT(*) FROM trk_dictionary "
                                         "WHERE table_name='trk_parties'").fetchone()[0])
        samples = server.answer("samples", {"as_of": AT})["data"]
        self.assertIn("S-26-1159", {s["sample_id"] for s in samples})
        self.assertIn("S-26-1164", {s["sample_id"] for s in samples})
        (STAGE / "retry-parties.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
        for label in (BUILT_BEFORE,):
            with closing(_cws((STAGE / label).resolve().as_uri() + "?mode=ro", uri=True)) as old, \
                 closing(_cws(path.resolve().as_uri() + "?mode=ro", uri=True)) as new:
                # Only the new projection and its dictionary entries may differ.
                for (table,) in old.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"):
                    sql = "SELECT * FROM " + table
                    if table == "trk_dictionary":
                        sql += " WHERE table_name<>'trk_parties'"
                    self.assertEqual(sorted(old.execute(sql).fetchall(), key=repr),
                                     sorted(new.execute(sql).fetchall(), key=repr), table)

    def test_validity_recording_supersession_and_overlap(self):
        scratch = STAGE / "retry-party-temporal.sqlite"
        self.assertFalse(scratch.exists())
        _copy_with_state(server.DATABASES["twin"], scratch)
        try:
            q.use_db(scratch)
            original = server.parties(AT)
            first = original[0]
            with closing(_cws(scratch)) as c:
                c.execute("UPDATE trk_parties SET valid_to='2026-11-04T00:00' WHERE gln=?", (first["gln"],))
                c.commit()
            # The history has nine customers (twin_assumptions.json "customers"): all nine are valid
            # the minute before the first one's validity ends, eight from that minute on.
            self.assertEqual(9, len(server.parties("2026-11-03T23:59")))
            self.assertEqual(8, len(server.parties("2026-11-04T00:00")))
            self.assertEqual([], server.parties("1900-01-01T00:00"))
            # A correction is valid earlier, but not known until its recorded time.
            with closing(_cws(scratch)) as c:
                row = list(c.execute("SELECT * FROM trk_parties WHERE gln=?", (first["gln"],)).fetchone())
                row[0], row[3], row[5], row[6] = 1, "corrected-customer", "2026-11-03T16:00", first["source_record_id"]
                row[8], row[13] = "Corrected synthetic name", None
                c.execute("INSERT INTO trk_parties VALUES (" + ",".join("?" for _ in row) + ")", row)
                c.commit()
            self.assertEqual(first["name"], server.parties("2026-11-03T15:59")[0]["name"])
            self.assertEqual("Corrected synthetic name", server.parties("2026-11-03T16:00")[0]["name"])
            self.assertEqual(9, len(server.parties("2026-11-04T00:00")))
            with closing(_cws(scratch)) as c:
                row[0], row[2], row[3], row[6] = 2, "other_source", "other", None
                c.execute("INSERT INTO trk_parties VALUES (" + ",".join("?" for _ in row) + ")", row)
                c.commit()
            with self.assertRaisesRegex(sqlite3.IntegrityError, "Overlapping"):
                server.parties("2026-11-03T16:00")
        finally:
            q.use_db()
            scratch.unlink()

    def test_fixtures_are_honest_and_sources_stay_denied(self):
        for db in ("A", "C"):
            result = server.answer("parties", {"db": db, "as_of": AT})["data"]
            self.assertEqual(4, len(result))
            self.assertTrue(all(r["gln"] and r["name"] is None
                                and "name is not in these records" in r["gap"] for r in result))
        q.use_db(server.DATABASES["twin"])
        with self.assertRaises(sqlite3.DatabaseError):
            q._conn().execute("SELECT * FROM erp_customers")

    def test_step_history_includes_stable_parties(self):
        folder = ENGINE_OUT
        with closing(_cws((folder / "test-day30.sqlite").resolve().as_uri() + "?mode=ro", uri=True)) as mid, \
             closing(_cws(server.DATABASES["twin"].resolve().as_uri() + "?mode=ro", uri=True)) as end:
            self.assertEqual(mid.execute("SELECT * FROM trk_parties ORDER BY row_id").fetchall(),
                             end.execute("SELECT * FROM trk_parties ORDER BY row_id").fetchall())


if __name__ == "__main__":
    unittest.main(verbosity=2)
