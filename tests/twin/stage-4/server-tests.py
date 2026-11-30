"""Stage 4 named readings; no listening socket or running server required."""

from contextlib import closing
import hashlib
from http.client import parse_headers
from io import BytesIO
import importlib.util
import json
from pathlib import Path
import shutil
import sqlite3
import sys
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402  (puts backend/twin and deck/sim on the import path)
paths = _support.paths
# Evidence and scratch copies go to the reads group's output folder; the group sets it too.
STAGE = _support.out("reads")
import query_records as q
import twin_server as server

EARLY = "2026-11-03T07:00"
LATE = "2026-11-06T18:00"


def digest():
    return {key: {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                  "mtime_ns": path.stat().st_mtime_ns}
            for key, path in server.DATABASES.items()}


def reading(db, at):
    return server.answer("plant", {"as_of": at, "db": db})["data"]


def wire_request(path, method="GET", body=None):
    """Exercise the actual HTTP handler with in-memory streams, not a port."""
    handler = server.Handler.__new__(server.Handler)
    handler.path = path
    handler.directory = str(server.DECK)
    handler.command = method
    handler.request_version = "HTTP/1.1"
    handler.requestline = method + " " + path + " HTTP/1.1"
    handler.client_address = ("127.0.0.1", 0)
    handler.close_connection = False
    body = body or b""
    handler.rfile = BytesIO(body)
    handler.wfile = BytesIO()
    handler.headers = parse_headers(BytesIO(
        ("Content-Length: " + str(len(body)) + "\r\n\r\n").encode("ascii")))
    handler.connection = type("Connection", (), {"settimeout": lambda self, value: None})()
    getattr(handler, "do_" + method)()
    response = BytesIO(handler.wfile.getvalue())
    status = int(response.readline().split()[1])
    headers = parse_headers(response)
    return status, response.read(), headers


def visible_tree(test, value, at):
    if isinstance(value, dict):
        if value.get("t_recorded"):
            test.assertLessEqual(value["t_recorded"], at)
        for item in value.values():
            visible_tree(test, item, at)
    elif isinstance(value, list):
        for item in value:
            visible_tree(test, item, at)


class PlantReadingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = digest()

    @classmethod
    def tearDownClass(cls):
        q.use_db()
        after = digest()
        (STAGE / "server-integrity.json").write_text(json.dumps(
            {"before": cls.before, "after": after, "unchanged": cls.before == after},
            indent=2) + "\n", encoding="utf-8")
        if after != cls.before:
            raise AssertionError("A published database changed")

    def test_raw_tracking_parity_all_databases(self):
        for db in server.DATABASES:
            with self.subTest(db=db):
                data = reading(db, EARLY)
                q.use_db(server.DATABASES[db])
                try:
                    lots = q._visible("trk_lots", EARLY)
                    events = q._visible("trk_events", EARLY)
                    links = q._visible("trk_links", EARLY)
                    operational = [r for r in events if r["subject_type"] in
                                   ("pack_lot", "delivery", "shipment")
                                   or r["event_type"] == "production_hold"]
                    self.assertEqual(data["events"], server._sort(operational))
                    self.assertEqual(data["deliveries"], server._sort(q._visible("trk_deliveries", EARLY)))
                    self.assertEqual(data["tankers"]["runs"],
                                     server._sort([r for r in lots if r["lot_type"] == "tanker_run"]))
                    self.assertEqual(data["tankers"]["pickups"],
                                     server._sort([r for r in links if r["link_type"] == "collected_from"]))
                    self.assertEqual(data["shipments"], server._sort(
                        [r for r in events if r["subject_type"] == "shipment"]))
                    self.assertEqual(data["stock"], server._sort(
                        [r for r in events if r["event_type"] in ("stock_in", "stock_out", "hold", "release")]))
                    for kind, key in (("pack_lot", "lots"), ("make_lot", "make_lots")):
                        stored = [r for r in lots if r["lot_type"] == kind]
                        runs = [r for r in events if r["subject_type"] == kind
                                and r["event_type"] in ("run_start", "run_end", "stop")]
                        self.assertEqual({r["lot_id"] for r in data[key]},
                                         {r["lot_id"] for r in stored} | {r["subject_id"] for r in runs})
                        self.assertEqual(server._sort([r["lot"] for r in data[key] if r["lot"]]),
                                         server._sort(stored))
                        actual = [r for group in data[key]
                                  for event in ("run_start", "run_end", "stops") for r in group[event]]
                        self.assertEqual(server._sort(actual), server._sort(runs))
                    visible_tree(self, data, EARLY)
                    if db != "twin":
                        self.assertEqual(data["equipment"], [])
                        self.assertTrue(any("no tracking equipment" in gap for gap in data["gaps"]))
                finally:
                    q.use_db()

    def test_rewind_no_future_rows_or_completion_rate(self):
        for db in server.DATABASES:
            with self.subTest(db=db):
                early = reading(db, EARLY)
                late = reading(db, LATE)
                self.assertEqual(early, reading(db, EARLY))
                visible_tree(self, late, LATE)
                self.assertGreater(len(late["events"]), len(early["events"]))
                running = [r for r in early["lots"] if r["run_start"] and not r["run_end"]]
                self.assertTrue(running)
                for run in running:
                    self.assertIsNone(run["progress"]["qty"])
                    self.assertEqual(run["progress"]["basis"], "unknown")
                completed = [r for r in late["lots"] if r["run_end"]]
                self.assertTrue(completed)
                for run in completed:
                    end = max(run["run_end"], key=lambda r: (r["t_event"], r["t_recorded"], r["source_record_id"]))
                    self.assertEqual(run["progress"]["qty"], end["qty"])
                    self.assertEqual(run["progress"]["basis"], "recorded")
                # A stop end is not pre-attached to its already visible start.
                started = [r for r in late["events"] if r["event_type"] == "stop" and r["status"] == "started"]
                stop = next(r for r in started if any(
                    e["event_type"] == "stop" and e["status"] == "ended"
                    and e["source_record_id"] == r["source_record_id"] and e["t_recorded"] > r["t_recorded"]
                    for e in late["events"]))
                at_stop = reading(db, stop["t_recorded"])
                observed = [r for group in at_stop["lots"] for r in group["stops"]
                            if r["source_record_id"] == stop["source_record_id"]]
                self.assertTrue(observed)
                self.assertFalse(any(r["status"] == "ended" for r in observed))

    def test_future_row_deletion_is_irrelevant(self):
        copy = STAGE / "server-trimmed.sqlite"
        try:
            for db, path in server.DATABASES.items():
                with self.subTest(db=db):
                    expected = reading(db, EARLY)
                    shutil.copyfile(path, copy)
                    with closing(sqlite3.connect(copy)) as conn:
                        with conn:
                            tables = [r[0] for r in conn.execute(
                                "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'trk_%'")]
                            for table in tables:
                                if table != "trk_dictionary":
                                    conn.execute('DELETE FROM "' + table + '" WHERE t_recorded > ?', (EARLY,))
                    with patch.dict(server.DATABASES, {db: copy}):
                        self.assertEqual(reading(db, EARLY), expected)
                    q.use_db()
                    copy.unlink()
        finally:
            q.use_db()
            copy.unlink(missing_ok=True)

    def test_equipment_supersession_and_validity(self):
        copy = STAGE / "server-equipment.sqlite"
        try:
            shutil.copyfile(server.DATABASES["twin"], copy)
            q.use_db(copy)
            original = q._row(q._conn().execute(
                "SELECT * FROM trk_equipment WHERE line_id='LN-1'").fetchone())
            q.use_db()
            with closing(sqlite3.connect(copy)) as conn:
                with conn:
                    conn.execute(
                        "INSERT INTO trk_equipment "
                        "(source,source_table,source_record_id,t_event,t_recorded,supersedes,"
                        "line_id,hall,kind,machine_id,offcut_feeders,valid_from,valid_to) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (original["source"], original["source_table"], "LN-1/correction",
                         "2026-11-03T08:00", "2026-11-03T08:00", original["source_record_id"],
                         "LN-1", "TEST", "sliced", "SL-1", "[]",
                         "2026-11-03T08:00", "2026-11-03T09:00"))
            with patch.dict(server.DATABASES, {"twin": copy}):
                early = reading("twin", EARLY)["equipment"]
                during = reading("twin", "2026-11-03T08:30")["equipment"]
                after = reading("twin", "2026-11-03T09:00")["equipment"]
                self.assertEqual(next(r for r in early if r["line_id"] == "LN-1")["hall"], original["hall"])
                self.assertEqual(next(r for r in during if r["line_id"] == "LN-1")["hall"], "TEST")
                self.assertFalse(any(r["line_id"] == "LN-1" for r in after))
        finally:
            q.use_db()
            copy.unlink(missing_ok=True)

    def test_http_validation_and_write_refusal_without_server(self):
        base = "/api/plant?" + urlencode({"as_of": EARLY})
        bad = ["/api/plant", "/api/plant?as_of=", "/api/plant?as_of=2026-02-30T12:00",
               base + "&as_of=" + EARLY]
        bad += [base + "&" + urlencode({key: value}) for key, value in (
            ("db", "../records.sqlite"), ("db", "a"), ("run", "../new"),
            ("table", "trk_lots"), ("sql", "DELETE FROM trk_lots"),
            ("lot", "L263071A"), ("from", EARLY))]
        for path in bad:
            self.assertEqual(wire_request(path)[0], 400, path)
        for method in ("POST", "PUT", "PATCH", "DELETE", "OPTIONS", "TRACE", "CONNECT"):
            status, body, _ = wire_request(base, method, b'{"sql":"DELETE FROM trk_lots"}')
            self.assertEqual(status, 405)
            self.assertIn("Method not allowed", json.loads(body)["error"])
        early = "/api/plant?as_of=2026-01-01T00:00"
        first = wire_request(early)
        self.assertEqual(first[0], 200)
        self.assertEqual(first[1], wire_request(early)[1])
        head = wire_request(early, "HEAD")
        self.assertEqual(head[:2], (200, b""))
        self.assertEqual(head[2]["Content-Length"], str(len(first[1])))
        self.assertEqual(first[2]["Cache-Control"], "no-store")
        for db, path in server.DATABASES.items():
            q.use_db(path)
            try:
                self.assertEqual(q._conn().execute("PRAGMA query_only").fetchone()[0], 1)
                for sql in ("DELETE FROM trk_lots", "CREATE TABLE forbidden(x)",
                            "SELECT * FROM mes_pack_runs"):
                    with self.assertRaises(sqlite3.DatabaseError):
                        q._conn().execute(sql)
            finally:
                q.use_db()


def stage3_suite():
    """Run unchanged stage 3 cases against Handler, keeping all artifacts here."""
    spec = importlib.util.spec_from_file_location(
        "stage3_api_tests", _support.stage("stage-3") / "test_api.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.STAGE = STAGE / "server-stage3"
    module.STAGE.mkdir(parents=True, exist_ok=True)
    module.request = wire_request
    return unittest.defaultTestLoader.loadTestsFromTestCase(module.APIAcceptance)


if __name__ == "__main__":
    suite = unittest.TestSuite([
        unittest.defaultTestLoader.loadTestsFromTestCase(PlantReadingTests),
        stage3_suite(),
    ])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(not result.wasSuccessful())
