"""Tests of doors/agent/auth.py, from the plan's sentences:

  "The door refuses to start unless the token check is on."
  "At each start it sends itself one message without a token through the tunnel and stops if that
   message is not refused."

No network: the self-test's POST is a fake.
"""
import json
import unittest
import warnings

from aiohttp import web

from doors.agent import auth

warnings.filterwarnings("ignore", category=web.NotAppKeyWarning)

CLIENT = "cccccccc-1111-2222-3333-444444444444"
TENANT = "11111111-2222-3333-4444-555555555555"
P = "CONNECTIONS__SERVICE_CONNECTION__SETTINGS__"


def good(**over):
    s = {P + "CLIENTID": CLIENT, P + "TENANTID": TENANT, P + "VALIDATE_ISSUER": "True",
         P + "ANONYMOUS_ALLOWED": "False"}
    for k, v in over.items():
        key = P + k
        if v is None:
            s.pop(key, None)
        else:
            s[key] = v
    return s


class TokenCheckTests(unittest.TestCase):
    def refuses(self, settings, *words):
        with self.assertRaises(auth.TokenCheckOff) as cm:
            auth.require_token_check(settings)
        text = str(cm.exception)
        for w in words:
            self.assertIn(w, text)
        return text

    def test_a_safe_setting_passes(self):
        self.assertIsNone(auth.require_token_check(good()))
        self.assertIsNone(auth.require_token_check(good(ANONYMOUS_ALLOWED=None)))     # default is False

    def test_the_anonymous_setting_on_stops_the_start(self):
        for value in ("True", "true", "1", True, "TRUE"):
            self.refuses(good(ANONYMOUS_ALLOWED=value), "ANONYMOUS_ALLOWED")

    def test_an_unclear_anonymous_value_stops_the_start(self):
        self.refuses(good(ANONYMOUS_ALLOWED="maybe"), "ANONYMOUS_ALLOWED")

    def test_a_missing_client_id_stops_the_start(self):
        self.refuses(good(CLIENTID=None), "CLIENTID")
        self.refuses(good(CLIENTID=""), "CLIENTID")
        self.refuses(good(CLIENTID="not-a-guid"), "CLIENTID")

    def test_a_missing_tenant_stops_the_start(self):
        self.refuses(good(TENANTID=None), "TENANTID")
        self.refuses(good(TENANTID=""), "TENANTID")

    def test_a_multi_tenant_alias_stops_the_start(self):
        for alias in ("common", "organizations", "consumers"):
            self.refuses(good(TENANTID=alias), "TENANTID")

    def test_issuer_validation_off_or_missing_stops_the_start(self):
        self.refuses(good(VALIDATE_ISSUER="False"), "VALIDATE_ISSUER")
        self.refuses(good(VALIDATE_ISSUER=None), "VALIDATE_ISSUER")           # the SDK default is off
        self.refuses(good(VALIDATE_ISSUER=""), "VALIDATE_ISSUER")
        self.refuses(good(VALIDATE_ISSUER="0"), "VALIDATE_ISSUER")

    def test_the_misspelt_validateissuer_stops_the_start(self):
        # The SDK ignores it silently; the door must not.
        s = good(VALIDATE_ISSUER=None)
        s[P + "VALIDATEISSUER"] = "True"
        self.refuses(s, "VALIDATEISSUER")
        s2 = good()
        s2[P + "VALIDATEISSUER"] = "True"              # even next to the right one
        self.refuses(s2, "VALIDATEISSUER")

    def test_no_connection_at_all_stops_the_start(self):
        self.refuses({}, "SERVICE_CONNECTION")
        self.refuses({"UNRELATED": "x"}, "SERVICE_CONNECTION")

    def test_a_setting_named_like_a_switch_off_stops_the_start(self):
        s = good()
        s["DANGEROUSLY_ALLOW_UNAUTHENTICATED_REQUESTS"] = "true"
        self.refuses(s, "token check")

    def test_the_nested_form_is_read_too(self):
        nested = {"CONNECTIONS": {"SERVICE_CONNECTION": {"SETTINGS": {
            "CLIENTID": CLIENT, "TENANTID": TENANT, "VALIDATE_ISSUER": True, "ANONYMOUS_ALLOWED": True}}}}
        self.refuses(nested, "ANONYMOUS_ALLOWED")
        nested["CONNECTIONS"]["SERVICE_CONNECTION"]["SETTINGS"]["ANONYMOUS_ALLOWED"] = False
        self.assertIsNone(auth.require_token_check(nested))

    def test_the_sdks_own_reader_gives_the_same_verdict(self):
        from microsoft_agents.activity import load_configuration_from_env
        nested = load_configuration_from_env(good())
        self.assertIsNone(auth.require_token_check(nested))
        bad = load_configuration_from_env(good(ANONYMOUS_ALLOWED="True"))
        with self.assertRaises(auth.TokenCheckOff):
            auth.require_token_check(bad)

    def test_a_second_connection_with_anonymous_access_stops_the_start(self):
        s = good()
        s["CONNECTIONS__OTHER__SETTINGS__ANONYMOUS_ALLOWED"] = "True"
        self.refuses(s, "ANONYMOUS_ALLOWED")

    def test_an_authority_of_another_tenant_stops_the_start(self):
        s = good()
        s[P + "AUTHORITY"] = "https://login.microsoftonline.com/common"
        self.refuses(s, "AUTHORITY")

    def test_the_message_names_every_problem_and_holds_no_secret(self):
        s = good(CLIENTID=None, VALIDATE_ISSUER="False")
        s[P + "CLIENTSECRET"] = "s3cret-value-123"
        text = self.refuses(s, "CLIENTID", "VALIDATE_ISSUER")
        self.assertNotIn("s3cret-value-123", text)


class WiredTests(unittest.TestCase):
    def config(self, **kw):
        from microsoft_agents.hosting.core.authorization import AgentAuthConfiguration
        args = dict(client_id=CLIENT, tenant_id=TENANT, validate_issuer=True, anonymous_allowed=False)
        args.update(kw)
        return AgentAuthConfiguration(**args)

    def app(self, middleware=True, config=True):
        from microsoft_agents.hosting.aiohttp import jwt_authorization_middleware
        app = web.Application(middlewares=[jwt_authorization_middleware] if middleware else [])
        if config is not False:
            app["agent_configuration"] = self.config() if config is True else config
        return app

    def test_an_application_without_the_jwt_middleware_is_refused(self):
        with self.assertRaises(auth.TokenCheckOff):
            auth.require_wired(self.app(middleware=False))

    def test_another_middleware_does_not_count(self):
        @web.middleware
        async def mine(req, handler):
            return await handler(req)
        app = web.Application(middlewares=[mine])
        app["agent_configuration"] = self.config()
        with self.assertRaises(auth.TokenCheckOff):
            auth.require_wired(app)

    def test_no_configuration_is_refused(self):
        with self.assertRaises(auth.TokenCheckOff):
            auth.require_wired(self.app(config=False))
        with self.assertRaises(auth.TokenCheckOff):
            auth.require_wired(self.app(config="not a configuration"))

    def test_an_anonymous_or_unvalidated_configuration_is_refused(self):
        for cfg in (self.config(anonymous_allowed=True), self.config(validate_issuer=False),
                    self.config(client_id=None)):
            with self.assertRaises(auth.TokenCheckOff):
                auth.require_wired(self.app(config=cfg))

    def test_a_wired_application_passes(self):
        self.assertIsNone(auth.require_wired(self.app()))


class ServiceUrlTests(unittest.TestCase):
    def test_only_the_teams_public_host_over_https(self):
        self.assertTrue(auth.service_url_allowed("https://smba.trafficmanager.net/teams/"))
        self.assertTrue(auth.service_url_allowed("https://SMBA.trafficmanager.net:443/teams/"))
        for bad in ("http://smba.trafficmanager.net/teams/", "https://evil.example/teams/",
                    "https://smba.trafficmanager.net.evil.example/", "https://smba.trafficmanager.net@evil.example/",
                    "https://evil.example@smba.trafficmanager.net/", "https://smba.trafficmanager.net:8443/",
                    "https://smba.trafficmanager.net/?x=1", "https://smba.trafficmanager.net/#x",
                    "http://localhost:56150", "", None, 5, "https://smba.trafficmanager.net/a b"):
            self.assertFalse(auth.service_url_allowed(bad), repr(bad))


class SelfTestTests(unittest.TestCase):
    URL = "https://abc123.euw.devtunnels.ms"

    def run_with(self, status, url="default"):
        calls = []

        def post(u, body, headers):
            calls.append((u, body, dict(headers)))
            if isinstance(status, BaseException):
                raise status
            return status
        return auth.self_test(self.URL if url == "default" else url, post), calls

    def test_a_refusal_401_or_403_is_a_pass(self):
        for status in (401, 403):
            reason, calls = self.run_with(status)
            self.assertIsNone(reason, status)
            self.assertEqual(len(calls), 1)

    def test_anything_else_stops_the_door_with_a_reason(self):
        for status in (200, 201, 202, 204, 301, 302, 400, 404, 405, 500, 503):
            reason, _ = self.run_with(status)
            self.assertIsInstance(reason, str, status)
            self.assertTrue(reason, status)
            self.assertIn(str(status), reason)

    def test_a_network_error_stops_the_door_with_a_reason(self):
        for exc in (OSError("no route"), TimeoutError("slow"), ConnectionRefusedError(), RuntimeError("x")):
            reason, _ = self.run_with(exc)
            self.assertIsInstance(reason, str, exc)
            self.assertTrue(reason)

    def test_a_status_that_is_not_a_number_stops_the_door(self):
        for status in (None, "401", True, 401.0, [401]):
            reason, _ = self.run_with(status)
            self.assertIsInstance(reason, str, repr(status))

    def test_a_non_https_address_stops_the_door_and_nothing_is_sent(self):
        for url in ("http://abc.devtunnels.ms", "http://127.0.0.1:3978", "ftp://x", "abc.devtunnels.ms", "", None, 5):
            reason, calls = self.run_with(401, url)
            self.assertIsInstance(reason, str, repr(url))
            self.assertEqual(calls, [], repr(url))

    def test_the_message_goes_to_api_messages_without_any_token(self):
        for url in (self.URL, self.URL + "/", self.URL + "/api/messages"):
            _, calls = self.run_with(401, url)
            u, body, headers = calls[0]
            self.assertEqual(u, self.URL + "/api/messages")
            self.assertTrue(all(k.lower() not in ("authorization", "cookie") for k in headers), headers)
            activity = json.loads(body.decode("utf-8"))
            self.assertEqual(activity["type"], "message")
            self.assertTrue(auth.service_url_allowed(activity["serviceUrl"]))
            self.assertNotIn("aadObjectId", activity["from"])

    def test_the_reason_does_not_carry_a_secret_from_the_error(self):
        # An error text is reduced to the address and the error's class.
        reason, _ = self.run_with(OSError("Bearer abc.def.ghi"))
        self.assertNotIn("abc.def.ghi", reason)


if __name__ == "__main__":
    unittest.main()
