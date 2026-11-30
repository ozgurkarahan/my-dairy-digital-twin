"""Tests of doors/agent/credential.py, from the plan's sentences:

  "No secret in any file our code writes."
  "Any secret lasts one day at most; leftovers are removed at the start."

`az` is a fake runner (the injected `runner`), so nothing touches Azure or Microsoft 365. The fake
plays the part of Graph's addPassword / removePassword / the blueprint's key list.
"""
import contextlib
import datetime as dt
import io
import json
import logging
import os
import pathlib
import subprocess
import sys
import tempfile
import traceback
import unittest
from unittest import mock

from doors.agent import credential as cr

BLUEPRINT = "bbbbbbbb-1111-2222-3333-444444444444"
CLIENT = "cccccccc-1111-2222-3333-444444444444"
TENANT = "11111111-2222-3333-4444-555555555555"
SECRET = "Zq9~sEcReT.value-that-must-never-be-written-7K"
NOW = dt.datetime(2026, 11, 17, 10, 0, 0, tzinfo=dt.timezone.utc)
REPO = pathlib.Path(__file__).resolve().parents[2]


def guid(n):
    return "%08d-0000-4000-8000-%012d" % (n, n)


class FakeGraph:
    """The runner: records every call as (method, path, body); keeps a list of keys."""

    def __init__(self, existing=(), secret=SECRET, fail=None, answer=None):
        self.calls = []
        self.keys = [dict(k) for k in existing]
        self.secret = secret
        self.fail = fail or {}                # {"get"|"add"|"remove": (code, stderr)}
        self.answer = answer                  # override for the add answer (text)
        self.n = 100

    def __call__(self, args, input_text=None):
        method = args[args.index("--method") + 1].lower()
        url = args[args.index("--url") + 1]
        body = json.loads(input_text) if input_text else None
        self.calls.append((method, url, body, list(args), input_text))
        if method == "get":
            kind = "get"
        elif url.endswith("/addPassword"):
            kind = "add"
        else:
            kind = "remove"
        if kind in self.fail:
            code, err = self.fail[kind]
            return code, "", err
        if kind == "get":
            return 0, json.dumps({"passwordCredentials": self.keys}), ""
        if kind == "add":
            if self.answer is not None:
                return 0, self.answer, ""
            self.n += 1
            kid = guid(self.n)
            pc = body["passwordCredential"]
            self.keys.append({"keyId": kid, "displayName": pc["displayName"], "endDateTime": pc["endDateTime"]})
            return 0, json.dumps({"keyId": kid, "displayName": pc["displayName"], "endDateTime": pc["endDateTime"],
                                  "secretText": self.secret}), ""
        kid = body["keyId"]
        before = len(self.keys)
        self.keys = [k for k in self.keys if k["keyId"] != kid]
        if len(self.keys) == before:
            return 1, "", 'Not Found({"error":{"code":"Request_ResourceNotFound","message":"No password credential."}})'
        return 0, "", ""

    def of(self, kind):
        return [c for c in self.calls if (c[0] == "get" and kind == "get") or
                (c[0] == "post" and c[1].endswith("/addPassword") and kind == "add") or
                (c[0] == "post" and c[1].endswith("/removePassword") and kind == "remove")]


def make_cred(graph=None, clock=None, **kw):
    graph = graph or FakeGraph()
    return cr.OneDayCredential(BLUEPRINT, runner=graph, clock=clock or (lambda: NOW), **kw), graph


class LifetimeTests(unittest.TestCase):
    def test_the_end_date_asked_is_at_most_24_hours_ahead(self):
        cred, graph = make_cred()
        cred.make()
        body = graph.of("add")[0][2]["passwordCredential"]
        end = dt.datetime.strptime(body["endDateTime"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
        self.assertGreater(end, NOW)
        self.assertLessEqual(end - NOW, dt.timedelta(hours=24))
        cred.remove()

    def test_the_end_date_with_the_real_clock(self):
        cred, graph = make_cred(clock=cr._utc_now)
        before = dt.datetime.now(dt.timezone.utc)
        cred.make()
        end = dt.datetime.strptime(graph.of("add")[0][2]["passwordCredential"]["endDateTime"],
                                   "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
        self.assertLessEqual(end, before + dt.timedelta(hours=24, seconds=5))
        cred.remove()

    def test_a_longer_lifetime_is_refused_when_building(self):
        for hours in (24.01, 25, 48, 24 * 30, 0, -1, "24", None):
            with self.assertRaises(cr.CredentialError, msg=repr(hours)):
                cr.OneDayCredential(BLUEPRINT, runner=FakeGraph(), lifetime_hours=hours)

    def test_a_lifetime_changed_after_building_is_still_refused_on_make(self):
        cred, graph = make_cred()
        cred.lifetime_hours = 72
        with self.assertRaises(cr.CredentialError):
            cred.make()
        self.assertEqual(graph.of("add"), [])

    def test_the_module_constants_are_not_above_24_hours(self):
        self.assertLessEqual(cr.LIFETIME_HOURS, 24)
        self.assertLessEqual(cr.MAX_LIFETIME_HOURS, 24)

    def test_a_clock_without_a_zone_is_refused(self):
        cred, graph = make_cred(clock=lambda: dt.datetime(2026, 11, 17, 10, 0, 0))
        with self.assertRaises(cr.CredentialError):
            cred.make()
        self.assertEqual(graph.of("add"), [])

    def test_the_key_is_named_with_the_door_prefix(self):
        cred, graph = make_cred()
        cred.make()
        self.assertTrue(graph.of("add")[0][2]["passwordCredential"]["displayName"].startswith("doors-"))
        cred.remove()

    def test_a_second_make_while_holding_a_key_is_refused(self):
        cred, graph = make_cred()
        cred.make()
        with self.assertRaises(cr.CredentialError):
            cred.make()
        self.assertEqual(len(graph.of("add")), 1)
        cred.remove()


class SweepTests(unittest.TestCase):
    def keys(self):
        return [
            {"keyId": guid(1), "displayName": "doors-20261110T090000Z", "endDateTime": "x"},
            {"keyId": guid(2), "displayName": "doors-20261111T090000Z", "endDateTime": "x"},
            {"keyId": guid(3), "displayName": "owner portal key", "endDateTime": "2027-01-01T00:00:00Z"},
            {"keyId": guid(4), "displayName": None, "endDateTime": "2027-02-01T00:00:00Z"},
            {"keyId": guid(5), "displayName": "Doors-upper", "endDateTime": "x"},
            {"keyId": guid(6), "displayName": "my-doors-key", "endDateTime": "x"},
            {"keyId": guid(7), "displayName": "doors", "endDateTime": "x"},
        ]

    def test_sweep_removes_only_keys_named_doors_dash(self):
        cred, graph = make_cred(FakeGraph(existing=self.keys()))
        removed = cred.sweep()
        self.assertEqual(removed, 2)
        asked = sorted(c[2]["keyId"] for c in graph.of("remove"))
        self.assertEqual(asked, [guid(1), guid(2)])
        self.assertEqual(sorted(k["keyId"] for k in graph.keys), [guid(i) for i in (3, 4, 5, 6, 7)])

    def test_sweep_reports_the_foreign_keys_and_warns(self):
        cred, graph = make_cred(FakeGraph(existing=self.keys()))
        cred.sweep()
        self.assertEqual(sorted(str(f["keyId"]) for f in cred.foreign), [guid(i) for i in (3, 4, 5, 6, 7)])
        warning = cred.foreign_warning()
        self.assertIn("owner portal key", warning)
        self.assertIn("will not touch", warning)

    def test_no_foreign_key_no_warning(self):
        cred, _ = make_cred(FakeGraph(existing=self.keys()[:2]))
        cred.sweep()
        self.assertIsNone(cred.foreign_warning())

    def test_sweep_does_not_remove_the_live_key(self):
        cred, graph = make_cred()
        cred.make()
        live = cred.key_id
        self.assertEqual(cred.sweep(), 0)
        self.assertEqual(graph.of("remove"), [])
        self.assertIn(live, [k["keyId"] for k in graph.keys])
        cred.remove()

    def test_a_key_that_cannot_be_read_stops_with_a_sentence(self):
        cred, _ = make_cred(FakeGraph(fail={"get": (1, 'Forbidden({"error":{"code":"Authorization_RequestDenied","message":"No."}})')}))
        with self.assertRaises(cr.CredentialError) as cm:
            cred.sweep()
        self.assertIn("Authorization_RequestDenied", str(cm.exception))

    def test_a_failed_removal_is_said_not_hidden(self):
        g = FakeGraph(existing=self.keys(), fail={"remove": (1, "Boom")})
        cred, _ = make_cred(g)
        with self.assertRaises(cr.CredentialError) as cm:
            cred.sweep()
        self.assertIn("could not be", str(cm.exception))


class SecretNeverWrittenTests(unittest.TestCase):
    def run_all(self, workdir, graph=None, env=None):
        """make, apply, remove inside workdir, capturing every output; returns (captured text, cred)."""
        graph = graph or FakeGraph()
        cred = cr.OneDayCredential(BLUEPRINT, runner=graph, clock=lambda: NOW)
        out, err = io.StringIO(), io.StringIO()
        log = io.StringIO()
        handler = logging.StreamHandler(log)
        root = logging.getLogger()
        old_level = root.level
        root.addHandler(handler)
        root.setLevel(logging.DEBUG)
        old_cwd = os.getcwd()
        env = {} if env is None else env
        try:
            os.chdir(workdir)
            with mock.patch.object(tempfile, "tempdir", str(workdir)), \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                cred.sweep()
                secret = cred.make()
                self.assertEqual(secret, SECRET)
                cred.apply_to_environment(env, CLIENT, TENANT)
                texts = [repr(cred), str(cred)]
                cred.remove()
                cred.remove()
        finally:
            os.chdir(old_cwd)
            root.removeHandler(handler)
            root.setLevel(old_level)
        return (out.getvalue() + err.getvalue() + log.getvalue(), cred, graph, texts, env)

    def test_the_secret_is_in_no_file_no_output_no_log_no_repr(self):
        with tempfile.TemporaryDirectory() as tmp:
            captured, cred, graph, texts, env = self.run_all(tmp)
            self.assertNotIn(SECRET, captured)
            for t in texts:
                self.assertNotIn(SECRET, t)
            # the requests (which go to az) hold no secret either: it comes only in the answer
            for c in graph.calls:
                self.assertNotIn(SECRET, json.dumps(c[3]) + (c[4] or ""))
            files = [p for p in pathlib.Path(tmp).rglob("*") if p.is_file()]
            for p in files:
                self.assertNotIn(SECRET.encode(), p.read_bytes(), str(p))
            self.assertNotIn(SECRET, repr(vars(cred)))        # dropped after remove()
            self.assertNotIn(SECRET, repr(env))               # removed from the mapping at remove()

    def test_repr_while_the_secret_is_held(self):
        cred, graph = make_cred()
        cred.make()
        env = {}
        cred.apply_to_environment(env, CLIENT, TENANT)
        for text in (repr(cred), str(cred), "%s" % cred, "%r" % [cred], format(cred, "")):
            self.assertNotIn(SECRET, text)
        self.assertIn("holds_secret=True", repr(cred))
        cred.remove()
        self.assertIn("holds_secret=False", repr(cred))

    def test_the_secret_is_in_no_exception_message_or_traceback(self):
        answers = {
            "no keyId": json.dumps({"secretText": SECRET}),
            "bad keyId": json.dumps({"keyId": "nope", "secretText": SECRET}),
            "keyId a number": json.dumps({"keyId": 5, "secretText": SECRET}),
            "not json": SECRET + " {not json",
            "json list": json.dumps([SECRET]),
            "no secret": json.dumps({"keyId": guid(9)}),
        }
        for label, answer in answers.items():
            cred, graph = make_cred(FakeGraph(answer=answer))
            with self.assertRaises(cr.CredentialError, msg=label) as cm:
                cred.make()
            text = "".join(traceback.format_exception(cm.exception)) + str(cm.exception) + repr(cm.exception)
            self.assertNotIn(SECRET, text, label)
            self.assertNotIn(SECRET, repr(cred), label)
            self.assertNotIn(SECRET, repr(vars(cred)), label)
            self.assertIsNone(cm.exception.__cause__, label)

    def test_an_az_error_that_echoes_the_request_does_not_leak_the_secret(self):
        for stderr in ('Bad Request({"error":{"code":"X","message":"bad"}})', "plain failure"):
            cred, _ = make_cred(FakeGraph(fail={"add": (1, stderr)}))
            with self.assertRaises(cr.CredentialError) as cm:
                cred.make()
            self.assertNotIn(SECRET, str(cm.exception))

    def test_a_failed_remove_message_has_no_secret(self):
        cred, graph = make_cred()
        cred.make()
        graph.fail = {"remove": (1, 'Forbidden({"error":{"code":"Forbidden","message":"no"}})')}
        with self.assertRaises(cr.CredentialError) as cm:
            cred.remove()
        self.assertNotIn(SECRET, str(cm.exception))
        self.assertNotIn(SECRET, repr(vars(cred)))
        graph.fail = {}
        cred.remove()                       # leave no exit hook behind

    def test_nothing_is_written_to_the_working_folder_by_a_whole_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.run_all(tmp)
            self.assertEqual(list(pathlib.Path(tmp).rglob("*")), [])

    def test_the_real_runner_hides_the_secret_and_the_connection_variables_from_az(self):
        # _AzRunner builds az's environment without CONNECTIONS__* and without the held secret,
        # and with az's own command log off. subprocess.run is faked: az is never started.
        seen = {}

        def fake_run(argv, **kw):
            seen.update(kw, argv=argv)
            return subprocess.CompletedProcess(argv, 0, "{}", "")

        runner = cr._AzRunner(lambda: (SECRET,))
        runner._prefix = [sys.executable, "-c", "pass"]
        env = {cr.SDK_CLIENTSECRET: SECRET, "SOMETHING_ELSE": SECRET, "KEEP": "1"}
        with mock.patch.dict(os.environ, env, clear=False), mock.patch.object(subprocess, "run", fake_run):
            runner(["rest"], None)
        self.assertNotIn(SECRET, seen["env"].values())
        self.assertFalse([k for k in seen["env"] if k.upper().startswith("CONNECTIONS__")])
        self.assertEqual(seen["env"]["AZURE_LOGGING_ENABLE_LOG_FILE"], "false")
        self.assertEqual(seen["env"].get("KEEP"), "1")


class ApplyTests(unittest.TestCase):
    def test_apply_changes_only_the_mapping_given(self):
        snapshot = dict(os.environ)
        cred, _ = make_cred()
        cred.make()
        mine = {"OTHER": "x"}
        cred.apply_to_environment(mine, CLIENT, TENANT)
        self.assertEqual(dict(os.environ), snapshot)
        self.assertEqual(mine[cr.SDK_CLIENTID], CLIENT)
        self.assertEqual(mine[cr.SDK_TENANTID], TENANT)
        self.assertEqual(mine[cr.SDK_AUTHTYPE], "ClientSecret")
        self.assertEqual(mine[cr.SDK_CLIENTSECRET], SECRET)
        self.assertEqual(mine["OTHER"], "x")
        cred.remove()
        self.assertNotIn(cr.SDK_CLIENTSECRET, mine)
        self.assertEqual(dict(os.environ), snapshot)

    def test_apply_to_os_environ_only_when_it_is_the_mapping_given(self):
        cred, _ = make_cred()
        cred.make()
        with mock.patch.dict(os.environ, {}, clear=False):
            cred.apply_to_environment(os.environ, CLIENT, TENANT)
            self.assertEqual(os.environ[cr.SDK_CLIENTSECRET], SECRET)
            cred.remove()
            self.assertNotIn(cr.SDK_CLIENTSECRET, os.environ)

    def test_apply_with_no_key_or_bad_ids_is_refused_and_writes_nothing(self):
        cred, _ = make_cred()
        mine = {}
        with self.assertRaises(cr.CredentialError):
            cred.apply_to_environment(mine, CLIENT, TENANT)
        cred.make()
        for client, tenant in (("x", TENANT), (CLIENT, "common"), (None, TENANT), (CLIENT, "")):
            with self.assertRaises(cr.CredentialError):
                cred.apply_to_environment(mine, client, tenant)
        self.assertEqual(mine, {})
        cred.remove()

    def test_a_secret_changed_by_someone_else_is_not_deleted_by_remove(self):
        cred, _ = make_cred()
        cred.make()
        mine = {}
        cred.apply_to_environment(mine, CLIENT, TENANT)
        mine[cr.SDK_CLIENTSECRET] = "another value"
        cred.remove()
        self.assertEqual(mine[cr.SDK_CLIENTSECRET], "another value")


class RemoveTests(unittest.TestCase):
    def test_remove_asks_for_the_kept_key_and_twice_is_safe(self):
        cred, graph = make_cred()
        cred.make()
        kid = cred.key_id
        self.assertTrue(cred.remove())
        self.assertFalse(cred.remove())
        self.assertEqual([c[2] for c in graph.of("remove")], [{"keyId": kid}])
        self.assertEqual(graph.keys, [])

    def test_remove_with_nothing_made_does_nothing(self):
        cred, graph = make_cred()
        self.assertFalse(cred.remove())
        self.assertEqual(graph.calls, [])

    def test_a_key_already_gone_is_not_an_error(self):
        cred, graph = make_cred()
        cred.make()
        graph.keys = []
        self.assertTrue(cred.remove())

    def test_a_failed_remove_keeps_the_key_id_so_that_it_can_be_tried_again_and_says_when_it_ends(self):
        cred, graph = make_cred()
        cred.make()
        graph.fail = {"remove": (1, "Boom")}
        with self.assertRaises(cr.CredentialError) as cm:
            cred.remove()
        self.assertIn("next start", str(cm.exception))
        self.assertIsNotNone(cred.key_id)
        graph.fail = {}
        self.assertTrue(cred.remove())

    def test_the_context_manager_removes_on_exit_even_after_an_error(self):
        graph = FakeGraph()
        with self.assertRaises(RuntimeError):
            with cr.OneDayCredential(BLUEPRINT, runner=graph, clock=lambda: NOW) as cred:
                cred.make()
                raise RuntimeError("door crashed")
        self.assertEqual(len(graph.of("remove")), 1)
        self.assertEqual(graph.keys, [])

    def test_the_exit_hook_is_registered_by_make_and_removes(self):
        fake_atexit = mock.Mock()
        cred, graph = make_cred()
        with mock.patch.object(cr, "atexit", fake_atexit):
            cred.make()
            fake_atexit.register.assert_called_once()
            hook = fake_atexit.register.call_args[0][0]
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                hook()
                hook()
            self.assertEqual(len(graph.of("remove")), 1)
            self.assertNotIn(SECRET, err.getvalue())

    def test_the_exit_hook_never_raises_and_never_prints_the_secret(self):
        cred, graph = make_cred()
        cred.make()
        graph.fail = {"remove": (1, "Boom")}
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            cred._remove_quietly()
        self.assertNotIn(SECRET, err.getvalue())
        self.assertIn("could not be removed", err.getvalue())
        graph.fail = {}
        cred.remove()

    def test_at_the_real_exit_of_a_process_the_key_is_removed(self):
        # A child process makes a key with a fake runner and ends WITHOUT calling remove():
        # the atexit hook must call removePassword.
        marker = tempfile.mktemp(suffix=".log")
        code = (
            "import json,sys\n"
            "from doors.agent import credential as cr\n"
            "log=%r\n"
            "def runner(args, text=None):\n"
            "    url=args[args.index('--url')+1]\n"
            "    open(log,'a').write(url.rsplit('/',1)[-1]+'\\n')\n"
            "    if url.endswith('addPassword'):\n"
            "        return 0, json.dumps({'keyId':'00000001-0000-4000-8000-000000000001','secretText':'S'}), ''\n"
            "    return 0, '', ''\n"
            "c=cr.OneDayCredential(%r, runner=runner)\n"
            "c.make()\n" % (marker, BLUEPRINT))
        try:
            done = subprocess.run([sys.executable, "-B", "-c", code], cwd=str(REPO), capture_output=True,
                                  text=True, timeout=60)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(pathlib.Path(marker).read_text().split(), ["addPassword", "removePassword"])
            self.assertNotIn("S\n", done.stdout + done.stderr)
        finally:
            if os.path.exists(marker):
                os.remove(marker)


class InputTests(unittest.TestCase):
    def test_a_blueprint_id_must_be_a_guid(self):
        for bad in (None, "", "x", BLUEPRINT + "0", "../../etc", BLUEPRINT + "/addPassword", 5):
            with self.assertRaises(cr.CredentialError, msg=repr(bad)):
                cr.OneDayCredential(bad, runner=FakeGraph())

    def test_only_documented_graph_addresses_on_the_blueprint(self):
        cred, graph = make_cred(FakeGraph(existing=[{"keyId": guid(1), "displayName": "doors-x"}]))
        cred.sweep()
        cred.make()
        cred.remove()
        for method, url, *_ in graph.calls:
            self.assertTrue(url.startswith("https://graph.microsoft.com/v1.0/applications/%s/" % BLUEPRINT), url)
            self.assertIn("microsoft.graph.agentIdentityBlueprint", url)
        for c in graph.calls:
            self.assertNotIn("@-", " ".join(c[3]) if c[4] is None else "")   # a body is only given with @-
        for c in graph.calls:
            if c[4] is not None:
                self.assertEqual(c[3][c[3].index("--body") + 1], "@-")        # on stdin, not in the command line

    def test_main_without_dry_run_does_nothing_and_dry_run_calls_nothing(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(cr.main([]), 2)
        out = io.StringIO()
        with mock.patch.object(subprocess, "run", side_effect=AssertionError("az started")), \
                contextlib.redirect_stdout(out):
            self.assertEqual(cr.main(["--dry-run", BLUEPRINT]), 0)
        self.assertNotIn("secretText", out.getvalue())


if __name__ == "__main__":
    unittest.main()
