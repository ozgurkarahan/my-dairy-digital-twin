"""Tests of doors/core/twin_client.py against a stub twin that records every call."""
import json
import unittest
import urllib.error
import urllib.request
from unittest import mock

from doors.core.twin_client import READS, TwinClient, TwinError
from doors.tests.stub_twin import FIXTURES, free_port, serve

FIXTURE_NAMES = ("alarm-A", "mail")


def snapshot_of(name):
    return json.loads((FIXTURES / name / "snapshot.json").read_text(encoding="utf-8"))


def client_for(stub, fixture):
    return TwinClient(base=stub.base, run=snapshot_of(fixture)["run"], timeout=10)


class GatherTests(unittest.TestCase):
    # Contract: "gather() -> the snapshot above, every read at one cursor read first".
    def test_gather_returns_the_fixture_snapshot_key_for_key(self):
        for name in FIXTURE_NAMES:
            with self.subTest(fixture=name), serve(FIXTURES / name) as stub:
                expected = snapshot_of(name)
                got = client_for(stub, name).gather()
                self.assertEqual(set(got), set(expected))
                for key in expected:
                    self.assertEqual(got[key], expected[key], "key " + key)

    # Plan: "A stub twin that records every call: only listed reads, whatever is typed".
    def test_every_recorded_request_is_a_get_of_a_listed_read(self):
        for name in FIXTURE_NAMES:
            with self.subTest(fixture=name), serve(FIXTURES / name) as stub:
                client_for(stub, name).gather()
                self.assertTrue(stub.requests)
                for r in stub.requests:
                    self.assertEqual(r["method"], "GET")
                    self.assertTrue(r["path"].startswith("/api/"), r["path"])
                    self.assertIn(r["path"][len("/api/"):], READS)

    # Contract: "`scope` is always sent with `brief=1`".
    def test_scope_always_carries_brief_1(self):
        with serve(FIXTURES / "alarm-A") as stub:
            client_for(stub, "alarm-A").gather()
            scopes = [r for r in stub.requests if r["path"] == "/api/scope"]
            self.assertTrue(scopes, "gather read no scope for a fixture with a case")
            for r in scopes:
                self.assertEqual(r["query"].get("brief"), ["1"])

    # Contract: "cursor() -> the run's clock, read now".
    def test_cursor_is_read_now_and_equals_the_runs_clock(self):
        with serve(FIXTURES / "alarm-A") as stub:
            self.assertEqual(client_for(stub, "alarm-A").cursor(), stub.cursor)

    # Contract: READS is "the whole list of calls of wave 1".
    def test_reads_is_the_fixed_list_of_wave_1(self):
        self.assertEqual(set(READS), {"cases", "inbox", "proposals", "decisions", "scope", "notice",
                                      "agent-runs", "agent-jobs"})


class RefusalTests(unittest.TestCase):
    # Contract: "name not in READS: ValueError before any network call".
    def test_unknown_read_name_raises_and_nothing_is_sent(self):
        with serve(FIXTURES / "mail") as stub:
            c = client_for(stub, "mail")
            before = len(stub.requests)
            for bad in ("procedure", "supervisor-log", "actions", "runs", "advance", "intake",
                        "", "cases/../x", "CASES", "cases?x=1", None, 5):
                with self.subTest(name=bad), self.assertRaises(ValueError):
                    c.read(bad)
            self.assertEqual(len(stub.requests), before)

    # Contract: "an unknown parameter is refused before any network call".
    def test_unknown_parameter_raises_and_nothing_is_sent(self):
        with serve(FIXTURES / "mail") as stub:
            c = client_for(stub, "mail")
            before = len(stub.requests)
            for name in READS:
                for bad in ({"sql": "1"}, {"email": "x"}, {"db": "A"}, {"method": "POST"}):
                    with self.subTest(name=name, params=bad), self.assertRaises(ValueError):
                        c.read(name, **bad)
            self.assertEqual(len(stub.requests), before)

    # Contract: "Only GET is ever sent in wave 1: the class has no method that could POST".
    def test_no_public_method_sends_anything_but_get(self):
        with serve(FIXTURES / "alarm-A") as stub:
            c = client_for(stub, "alarm-A")
            for attr in sorted(a for a in dir(c) if not a.startswith("_")):
                member = getattr(c, attr)
                if not callable(member):
                    continue
                try:
                    if attr == "read":
                        member("cases")
                    else:
                        member()
                except (TypeError, ValueError, TwinError):
                    pass
            self.assertTrue(stub.requests)
            for r in stub.requests:
                self.assertEqual(r["method"], "GET", r)

    # Contract: "the class has no method that could POST" (names).
    def test_no_write_named_member_exists(self):
        public = [a.lower() for a in dir(TwinClient) if not a.startswith("_")]
        for a in public:
            for word in ("post", "put", "delete", "patch", "write", "advance", "intake", "send", "sign",
                         "confirm", "submit", "action", "create"):
                self.assertNotIn(word, a, "public member " + a)

    # Contract: "`base` must be http://127.0.0.1:<port> or http://localhost:<port>; anything else
    # is refused in __init__".
    def test_bad_bases_are_refused(self):
        for bad in ("https://127.0.0.1:8871", "https://localhost:8871", "http://example.com:8871",
                    "http://example.com", "http://127.0.0.1.evil.test:80", "http://localhost.evil.test:8871",
                    "http://user@127.0.0.1:8871", "http://user:pw@127.0.0.1:8871",
                    "http://127.0.0.1:8871/api", "http://127.0.0.1:8871?x=1",
                    "http://127.0.0.1:8871#f", "ftp://127.0.0.1:8871", "http://0.0.0.0:8871",
                    "http://[::1]:8871", "http://127.0.0.1:8871@evil.test:80", "", None):
            with self.subTest(base=bad), self.assertRaises(ValueError):
                TwinClient(base=bad)

    # Contract: the two forms of base that are allowed.
    def test_good_bases_are_accepted(self):
        for ok in ("http://127.0.0.1:8871", "http://localhost:8871", "http://127.0.0.1:%d" % free_port()):
            with self.subTest(base=ok):
                TwinClient(base=ok)


class ErrorTests(unittest.TestCase):
    # Contract: "An HTTP error becomes TwinError with the server's status and its `error` sentence".
    def test_404_and_409_become_twin_error_with_status_and_sentence(self):
        for status, sentence in ((404, "Unknown run: doors-Z"),
                                 (409, "This run has only been generated up to 2026-11-03T15:00.")):
            with self.subTest(status=status), serve(FIXTURES / "mail", force={"cases": (status, sentence)}) as stub:
                with self.assertRaises(TwinError) as cm:
                    client_for(stub, "mail").read("cases")
                self.assertEqual(cm.exception.status, status)
                self.assertIn(sentence, cm.exception.message)

    # TWIN-API "Shared contract": an unknown run is 404; the door turns it into TwinError.
    def test_unknown_run_is_a_404_twin_error(self):
        with serve(FIXTURES / "mail") as stub:
            c = TwinClient(base=stub.base, run="no-such-run", timeout=10)
            with self.assertRaises(TwinError) as cm:
                c.gather()
            self.assertEqual(cm.exception.status, 404)

    # Contract: "a refused connection becomes TwinError(None, ...)". A real refused connect takes 2 s on
    # Windows (the SYN is retried), so the refusal is simulated at the opener; the mapping is the same code.
    def test_closed_port_becomes_twin_error_with_no_status(self):
        c = TwinClient(base="http://127.0.0.1:%d" % free_port(), run="doors-A", timeout=3)
        refused = urllib.error.URLError(ConnectionRefusedError(10061, "refused"))
        with mock.patch.object(urllib.request.OpenerDirector, "open", side_effect=refused):
            with self.assertRaises(TwinError) as cm:
                c.cursor()
        self.assertIsNone(cm.exception.status)
        self.assertTrue(cm.exception.message)

    # Contract: "Redirects are not followed".
    def test_redirect_is_not_followed(self):
        with serve(FIXTURES / "mail", redirect={"cases": "/api/elsewhere"}) as stub:
            c = client_for(stub, "mail")
            try:
                c.read("cases")
            except TwinError:
                pass
            self.assertFalse([r for r in stub.requests if r["path"] == "/api/elsewhere"])
            self.assertEqual(len([r for r in stub.requests if r["path"] == "/api/cases"]), 1)


class StubSelfCheck(unittest.TestCase):
    # The stub itself: POST/PUT/DELETE and unknown paths are recorded and refused (so tests can trust it).
    def test_stub_records_and_refuses_writes(self):
        with serve(FIXTURES / "mail") as stub:
            for method, path, code in (("POST", "/api/advance", 404), ("POST", "/api/cases", 405),
                                       ("PUT", "/api/cases", 405), ("DELETE", "/api/cases", 405),
                                       ("GET", "/nothing", 404)):
                req = urllib.request.Request(stub.base + path, method=method,
                                             data=b"{}" if method in ("POST", "PUT") else None)
                with self.assertRaises(urllib.error.HTTPError) as cm:
                    urllib.request.urlopen(req, timeout=5)
                self.assertEqual(cm.exception.code, code)
            self.assertEqual([r["method"] for r in stub.requests], ["POST", "POST", "PUT", "DELETE", "GET"])


if __name__ == "__main__":
    unittest.main()
