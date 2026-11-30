"""Stage 3 acceptance against an already-running loopback server.

The server's port is read from TWIN_TEST_PORT when this module is loaded (the reads group
starts an in-process server and exports it first); otherwise _support.PORT.
"""

import hashlib
from contextlib import closing
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402  (puts backend/twin and deck/sim on the import path)
paths = _support.paths
# Evidence and scratch copies go to the reads group's output folder; the group sets it too.
STAGE = _support.out("reads")
import query_records as q
import twin_rules as rules
import twin_server as server

BASE = "http://127.0.0.1:" + os.environ.get("TWIN_TEST_PORT", str(_support.PORT))
CLOCKS = ["2026-07-26T23:59", "2026-11-01T10:00",
          "2026-11-03T15:35", "2026-11-06T18:00"]
EXAMPLES = {}


def canonical(rows):
    return sorted(rows, key=lambda r: json.dumps(r, sort_keys=True, ensure_ascii=True))


def request(path, method="GET", body=None):
    req = Request(BASE + path, data=body, method=method)
    try:
        response = urlopen(req, timeout=60)
    except HTTPError as exc:
        response = exc
    with response:
        return response.status, response.read(), response.headers


def call(endpoint, params):
    status, body, headers = request("/api/" + endpoint + "?" + urlencode(params))
    if status != 200:
        raise AssertionError((status, body))
    assert headers["Content-Type"] == "application/json; charset=utf-8"
    assert headers["Cache-Control"] == "no-store"
    return json.loads(body)


def identity(db):
    q.use_db(server.DATABASES[db])
    try:
        alarms = [r for r in rules.detect(CLOCKS[-1]) if r["classification"] == "alarm"]
        return alarms[0]["sample_id"] if alarms else "S-26-1164"
    finally:
        q.use_db()


def probes(trigger):
    return {
        "results": {},
        "alarms": {},
        "scope": {"trigger": trigger},
        "trace": {"lots": "L263051A,L263053A"},
        "lot-status": {"lot": "L263051A"},
        "events": {"from": "2026-11-01T00:00", "to": "2026-11-06T23:59"},
        "pallet": {"pallet": "TR-26306-e-01/P01"},
        "truck": {"truck": "TR-26306-e-01"},
        "dictionary": {},
    }


def direct(endpoint, args, at):
    if endpoint == "results":
        if "sample" in args:
            return q.lims_results(args["sample"], at)
        return canonical(q._visible("trk_evidence", at, "kind IN ('swab_result','product_result')"))
    if endpoint == "alarms":
        return rules.alarms_read(at)
    if endpoint == "scope":
        return rules.scope(args["trigger"], at)
    if endpoint == "trace":
        return rules.trace(args["lots"].split(","), at)
    if endpoint == "lot-status":
        return q.lot_status(args["lot"], at)
    if endpoint == "events":
        return canonical([r for r in q._visible("trk_events", at)
                          if args["from"] <= r["t_event"] <= args["to"]
                          and ("subject" not in args or r["subject_id"] == args["subject"])])
    if endpoint == "truck":
        return q.tms_shipment(args["truck"], at)
    if endpoint == "dictionary":
        return canonical([dict(r) for r in q._conn().execute("SELECT * FROM trk_dictionary")])
    # Independently join the pallet's visible lot, WMS and TMS/ERP answers.
    links = [r for r in q._visible("trk_links", at)
             if r["link_type"] == "on_pallet" and r["to_id"] == args["pallet"]]
    lots = sorted({r["from_id"] for r in links})
    pallets = [p for lot in lots for p in q.wms_pallets(lot, at)
               if p["pallet_id"] == args["pallet"]]
    trucks = sorted({p["truck_id"] for p in pallets if p["truck_id"]})
    return {"pallet_id": args["pallet"], "as_of": at, "pallets": pallets,
            "transport": [q.tms_shipment(t, at) for t in trucks],
            "deliveries": canonical([d for lot in lots for d in q.erp_deliveries(lot, at)
                                     if d["truck_id"] in trucks])}


def assert_visible(test, value, at):
    if isinstance(value, dict):
        if value.get("t_recorded"):
            test.assertLessEqual(value["t_recorded"], at)
        for item in value.values():
            assert_visible(test, item, at)
    elif isinstance(value, list):
        for item in value:
            assert_visible(test, item, at)


class APIAcceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = {name: (hashlib.sha256(path.read_bytes()).hexdigest(), path.stat().st_mtime_ns)
                      for name, path in server.DATABASES.items()}
        cls.addClassCleanup(cls.check_unchanged)
        cls.triggers = {db: identity(db) for db in server.DATABASES}
        print("Fixture triggers:", cls.triggers, flush=True)

    @classmethod
    def check_unchanged(cls):
        q.use_db()
        after = {name: (hashlib.sha256(path.read_bytes()).hexdigest(), path.stat().st_mtime_ns)
                 for name, path in server.DATABASES.items()}
        (STAGE / "database-integrity.json").write_text(
            json.dumps({"before": cls.before, "after": after, "unchanged": cls.before == after},
                       indent=2) + "\n", encoding="utf-8")
        if cls.before != after:
            raise AssertionError("A database hash or modification time changed")
        (STAGE / "examples.json").write_text(
            json.dumps(EXAMPLES, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print("PASS all three database SHA-256 and modification times unchanged", flush=True)

    def test_01_http_equals_direct_modules(self):
        count = 0
        for db in server.DATABASES:
            for at in CLOCKS:
                cases = list(probes(self.triggers[db]).items()) + [
                    ("results", {"sample": "S-26-1164"}),
                    ("events", {"from": "2026-11-01T00:00", "to": "2026-11-06T23:59",
                                "subject": "L263051A"})]
                for endpoint, args in cases:
                    with self.subTest(db=db, at=at, endpoint=endpoint, args=args):
                        actual = call(endpoint, {"db": db, "as_of": at, **args})
                        q.use_db(server.DATABASES[db])
                        try:
                            expected = direct(endpoint, args, at)
                        finally:
                            q.use_db()
                        self.assertEqual(actual, {"synthetic": True, "db": db, "as_of": at,
                                                  "data": expected})
                        assert_visible(self, actual["data"], at)
                        if at == CLOCKS[-1] and not args.get("sample") and not args.get("subject"):
                            EXAMPLES[db + "/" + endpoint] = actual
                        count += 1
        print("PASS HTTP/direct parity and timestamp visibility:", count, "probes", flush=True)

    def test_02_temporal_noninterference_on_trimmed_copies(self):
        count = 0
        with tempfile.TemporaryDirectory(prefix="asof-", dir=STAGE) as folder:
            for db, path in server.DATABASES.items():
                for at in (CLOCKS[1], CLOCKS[2]):
                    copy = Path(folder) / "trim.sqlite"
                    shutil.copyfile(path, copy)
                    with closing(sqlite3.connect(copy)) as conn:
                        with conn:
                            names = [r[0] for r in conn.execute(
                                "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'trk_%'")]
                            for table in names:
                                if table == "trk_dictionary":
                                    continue
                                self.assertIn("t_recorded", [r[1] for r in conn.execute(
                                    'PRAGMA table_info("' + table + '")')])
                                conn.execute('DELETE FROM "' + table + '" WHERE t_recorded > ?', (at,))
                    for endpoint, args in probes(self.triggers[db]).items():
                        with self.subTest(db=db, at=at, endpoint=endpoint):
                            actual = call(endpoint, {"db": db, "as_of": at, **args})["data"]
                            q.use_db(copy)
                            try:
                                expected = direct(endpoint, args, at)
                            finally:
                                q.use_db()
                            self.assertEqual(actual, expected)
                            count += 1
                    copy.unlink()
        print("PASS later tracking rows removed independently:", count, "probes", flush=True)

    def test_03_clock_rewind_hides_observations(self):
        early, late = CLOCKS[1], CLOCKS[-1]
        for db in server.DATABASES:
            base = {"db": db}
            before = call("results", {**base, "as_of": early, "sample": "S-26-1164"})["data"]
            after = call("results", {**base, "as_of": late, "sample": "S-26-1164"})["data"]
            if db == "twin":
                self.assertEqual(before, [])
                self.assertTrue(after)
            for endpoint, args in (("pallet", {"pallet": "TR-26306-e-01/P01"}),
                                   ("truck", {"truck": "TR-26306-e-01"}),
                                   ("trace", {"lots": "L263051A"})):
                a = call(endpoint, {**base, "as_of": early, **args})["data"]
                b = call(endpoint, {**base, "as_of": late, **args})["data"]
                self.assertNotEqual(a, b)
            if db != "twin":
                self.assertFalse(any(r["classification"] == "alarm" for r in call(
                    "alarms", {**base, "as_of": early})["data"]))
                self.assertTrue(any(r["classification"] == "alarm" for r in call(
                    "alarms", {**base, "as_of": late})["data"]))
                self.assertEqual(call("scope", {**base, "as_of": early,
                                                "trigger": self.triggers[db]})["data"]["affected"], [])
        self.assertFalse(any(r["classification"] == "alarm" for r in call(
            "alarms", {"as_of": late})["data"]))
        self.assertEqual(call("dictionary", {"as_of": early})["data"],
                         call("dictionary", {"as_of": late})["data"])
        print("PASS clock rewind; normal history no alarm; dictionary explicitly timeless", flush=True)

    def test_04_validation_and_selection(self):
        at = CLOCKS[2]
        self.assertEqual(call("alarms", {"as_of": at}), call("alarms", {"db": "twin", "as_of": at}))
        bad = [
            "/api/alarms", "/api/alarms?as_of=", "/api/alarms?as_of=2026-02-30T12:00",
            "/api/alarms?as_of=2026-11-03", "/api/alarms?as_of=" + at + "Z",
            "/api/alarms?as_of=" + at + "&as_of=" + at,
            "/api/alarms?as_of=" + at + "&run=../abc",
            "/api/alarms?as_of=" + at + "&sql=DELETE+FROM+trk_lots",
            "/api/trace?as_of=" + at + "&lots=a,,b",
            "/api/events?as_of=" + at + "&from=2026-11-04T00:00&to=2026-11-03T00:00",
            "/api/events?as_of=" + at + "&from=bad&to=bad",
        ]
        bad += ["/api/alarms?" + urlencode({"as_of": at, "db": db})
                for db in ("", "a", "C:\\temp\\other.sqlite", "../records.sqlite",
                           "twin.sqlite", "file:records.sqlite", "A' OR 1=1--")]
        for endpoint, args in probes(self.triggers["A"]).items():
            bad.append("/api/" + endpoint + "?" + urlencode(args))
        for path in bad:
            with self.subTest(path=path):
                status, body, _ = request(path)
                self.assertEqual(status, 400, body)
                self.assertIn("error", json.loads(body))
        self.assertEqual(request("/api/no-such-call?as_of=" + at)[0], 404)
        # IDs are values, never SQL or filesystem paths.
        self.assertEqual(call("results", {"as_of": at, "sample": "'; DELETE FROM trk_lots;--"})["data"], [])
        print("PASS default twin, label-only selection and", len(bad), "invalid calls", flush=True)

    def test_05_writes_and_source_access_refused(self):
        count = 0
        for endpoint, args in probes(self.triggers["A"]).items():
            path = "/api/" + endpoint + "?" + urlencode({"as_of": CLOCKS[2], **args})
            for method in ("POST", "PUT", "PATCH", "DELETE", "OPTIONS", "TRACE", "CONNECT"):
                payload = b'{"sql":"DELETE FROM trk_lots"}' if method in ("POST", "PUT", "PATCH", "DELETE") else None
                status, body, _ = request(path, method, payload)
                self.assertEqual(status, 405, (endpoint, method, body))
                self.assertIn("Method not allowed", json.loads(body)["error"])
                count += 1
        self.assertEqual(request("/twin.html", "PUT", b"overwrite")[0], 405)
        for db in server.DATABASES:
            q.use_db(server.DATABASES[db])
            try:
                conn = q._conn()
                self.assertEqual(conn.execute("PRAGMA query_only").fetchone()[0], 1)
                for sql in ("CREATE TABLE forbidden(x)", "DELETE FROM trk_lots",
                            "SELECT * FROM mes_production_holds"):
                    with self.assertRaises(sqlite3.DatabaseError):
                        conn.execute(sql)
            finally:
                q.use_db()
        print("PASS", count, "HTTP write attempts; static PUT; all DB read-only/source boundaries", flush=True)

    def test_06_static_pages_are_exact_bytes(self):
        # Since the move the server serves frontend/ only (server.DECK is paths.FRONTEND):
        # the twin's pages and their data files. The old simulator pages stay in deck/
        # and are no longer served by the twin server.
        self.assertEqual(server.DECK, paths.FRONTEND)
        paths_ = ["twin.html", "twin-helper.html", "data/chain.js", "data/denmark-outline.js",
                  "data/geo-places.js", "data/geo-routes.js", "data/map-icons.js", "data/twin-routes.js",
                  # the map libraries, served from here since 16 Nov 2026 (no code from the internet)
                  "vendor/README.md", "vendor/maplibre-gl-4.7.1/maplibre-gl.js",
                  "vendor/maplibre-gl-4.7.1/maplibre-gl.css", "vendor/maplibre-gl-4.7.1/LICENSE.txt",
                  "vendor/deck.gl-9.0.41/dist.min.js", "vendor/deck.gl-9.0.41/LICENSE.txt"]
        # The page as a person gets it: without the tests' plain map style (#97; the server runs in this process).
        with mock.patch.object(server, "PLAIN_MAP", False):
            for path in paths_:
                status, body, _ = request("/" + path + "?alarm=C")
                self.assertEqual(status, 200, path)
                self.assertEqual(body, (paths.FRONTEND / Path(path)).read_bytes(), path)
        # The page takes its code from this server only.
        for page in ("twin.html", "twin-helper.html"):
            text = (paths.FRONTEND / page).read_text(encoding="utf-8")
            self.assertNotIn("unpkg.com", text, page)
            self.assertNotIn("cdn.", text, page)
        for path in ("/data/records/twin.sqlite", "/data/records/records.sqlite",
                     "/data/records/records-C.sqlite", "/data/twin/twin.sqlite",
                     "/data/twin/twin-plant-state.sqlite", "/_working/twin/stage-3/report.md",
                     "/data/", "/vendor/", "/vendor/maplibre-gl-4.7.1/", "/%2e%2e/AGENTS.md",
                     "/%2e%2e/data/twin/twin.sqlite", "/%2esecret/notes.md"):
            self.assertEqual(request(path)[0], 403, path)
        for path in ("/index.html", "/plant-on-map.html", "/chain-map.html", "/data/sim-events.js"):
            self.assertEqual(request(path)[0], 404, path)
        self.assertEqual(request("/twin.html", "HEAD")[0:2], (200, b""))
        print("PASS", len(paths_), "static files byte-for-byte; traversal/DB/listing refusal", flush=True)

    def test_07_deterministic_repeats_and_head(self):
        for db in server.DATABASES:
            for endpoint, args in probes(self.triggers[db]).items():
                path = "/api/" + endpoint + "?" + urlencode(
                    {"as_of": CLOCKS[2], "db": db, **args})
                first = request(path)
                self.assertEqual(first[1], request(path)[1])
                head = request(path, "HEAD")
                self.assertEqual(head[0:2], (200, b""))
                self.assertEqual(head[2]["Content-Length"], str(len(first[1])))
        print("PASS repeat bytes and HEAD for every call in every database", flush=True)

    def test_08_silos_levels_and_one_silo_lot(self):
        # #224: the raw-milk silos for the 3D page. Silo lot RM-260919-S1 (SILO-1) is filled on 19 September 2026
        # and drawn on the 20th; its receipts and draws are read here with our own SQL and compared.
        lot, history = "RM-260919-S1", server.DATABASES["twin"]
        with closing(sqlite3.connect(history.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
            got = conn.execute("SELECT t_recorded,litres FROM mc_silo_receipts WHERE silo_lot_id=? "
                               "ORDER BY t_recorded", (lot,)).fetchall()
            out = conn.execute("SELECT t_recorded,litres FROM mes_silo_draws WHERE silo_lot_id=? "
                               "ORDER BY t_recorded", (lot,)).fetchall()
        self.assertEqual(len(got), 7, "the plan expects 7 receipts for " + lot)
        at = "2026-09-19T12:00"            # after the last receipt (07:32), before the first draw (20th, 07:26)
        self.assertTrue(got[-1][0] <= at < out[0][0], "the last receipt ends before the first draw")

        def silo_1(params):
            data = call("silos", params)["data"]
            self.assertEqual([s["silo_id"] for s in data["silos"]], ["SILO-%d" % n for n in range(1, 7)])
            assert_visible(self, data, params["as_of"])
            return data, data["silos"][0]

        data, s1 = silo_1({"as_of": at, "silo_lot": lot})
        self.assertEqual((s1["level_litres"], s1["level_basis"], s1["silo_lot_id"]),
                         (sum(r[1] for r in got), "calculated", lot))
        self.assertEqual(len(data["receipts"]), 7)
        self.assertEqual(sum(r["litres"] for r in data["receipts"]), s1["level_litres"])
        self.assertEqual(data["draws"], [])
        self.assertEqual({r["source_table"] for r in data["receipts"]}, {"mc_silo_receipts"})
        self.assertEqual([x["silo_lot_id"] for x in data["silo_lots"]], [lot])
        self.assertIsNone(data["silo_lots"][0]["t_emptied"], "the emptying is not recorded yet")
        # The level steps when an unloading ends, and does not depend on the window.
        before = (datetime.strptime(got[-1][0], "%Y-%m-%dT%H:%M") - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M")
        self.assertEqual(silo_1({"as_of": before})[1]["level_litres"], sum(r[1] for r in got[:-1]))
        def levels(answer):
            return [(s["silo_id"], s["level_litres"], s["silo_lot_id"]) for s in answer["silos"]]

        for params in ({"as_of": at}, {"as_of": at, "days": "1"}, {"as_of": at, "days": "30"}):
            self.assertEqual(levels(silo_1(params)[0]), levels(data))
        # Half way through the draws: receipts less the draws recorded; once emptied, the silo has no lot.
        middle = out[3][0]
        mid, s1 = silo_1({"as_of": middle, "silo_lot": lot})
        self.assertEqual(s1["level_litres"], sum(r[1] for r in got) - sum(r[1] for r in out[:4]))
        self.assertEqual(len(mid["draws"]), 4)
        self.assertEqual({d["silo_lot_id"] for d in mid["draws"]}, {lot})
        late, s1 = silo_1({"as_of": "2026-11-03T15:35", "silo_lot": lot})
        self.assertNotEqual(s1["silo_lot_id"], lot)
        self.assertEqual((len(late["receipts"]), len(late["draws"])), (7, len(out)))
        self.assertEqual(late["silo_lots"][0]["litres_out"], sum(r[1] for r in out))
        # A fixture without the three tables: empty lists, null levels, one line per table.
        old = call("silos", {"db": "A", "as_of": CLOCKS[2]})["data"]
        self.assertEqual((old["receipts"], old["draws"], old["silo_lots"]), ([], [], []))
        self.assertEqual({s["level_litres"] for s in old["silos"]}, {None})
        self.assertEqual(sum("is not in these records" in g for g in old["gaps"]), 3)
        for path in ("/api/silos?as_of=%s&silo=SILO-1" % at, "/api/silos?as_of=%s&days=0" % at,
                     "/api/silos?as_of=%s&silo_lot=" % at):
            self.assertEqual(request(path)[0], 400, path)
        self.assertEqual(request("/api/silos?as_of=" + at, "POST", b"{}")[0], 405)
        print("PASS silos: SILO-1 at %s holds %d L = its 7 receipts; window-free levels; steps; fixture gaps"
              % (at, sum(r[1] for r in got)), flush=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
