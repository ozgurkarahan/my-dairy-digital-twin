"""Stage 7 agent readings: `cleans` (one machine's hand cleans) and the brief scope (`scope&brief=1`).

Reads only: the frozen history (db=twin) and the two old fixtures (A, C). The HTTP checks use a
server in this process on a free port (port 0). Nothing is written except evidence under
tests/_out/agentreads.

Run from the repository root:
    python -B tests/run_all.py agentreads
"""
import json
from pathlib import Path
import sys
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402
OUT = _support.out("agentreads")
import twin_mcp  # noqa: E402
import twin_rules as rules  # noqa: E402
import twin_server as api  # noqa: E402

AT = "2026-11-03T15:00"
FIXTURE_AT = "2026-11-03T15:35"
CLEAN = "2026-10-31/SL-3/daily_full"            # started 22:45; cut short at 23:21 (the planted deviation), planned to 23:45
EVIDENCE = {}


def cleans(as_of, equipment="SL-3", from_="2026-10-28T00:00", to="2026-11-01T10:30", db="twin"):
    return api.answer("cleans", {"db": db, "as_of": as_of, "equipment": equipment, "from": from_, "to": to})


def first_alarm(db):
    return next(a for a in api.answer("alarms", {"db": db, "as_of": FIXTURE_AT})["data"]
                if a["classification"] == "alarm")


class Cleans(unittest.TestCase):
    def test_01_envelope_interval_and_fields(self):
        answer = cleans(AT)
        self.assertEqual((answer["db"], answer["as_of"], answer["synthetic"]), ("twin", AT, True))
        rows = answer["data"]
        self.assertTrue(rows)
        for c in rows:
            self.assertEqual(c["equipment"], "SL-3")
            self.assertTrue("2026-10-28T00:00" <= c["t_start"] <= "2026-11-01T10:30")
            self.assertLessEqual(c["t_recorded_start"], AT)
            self.assertTrue({"step", "done", "signed_by", "t_done"} >= set(c["steps"][0]))
            self.assertIn("calculated by rule", c["verification"]["by"])
            if c["t_end"]:
                self.assertEqual(c["actual_minutes"], api._minutes(c["t_start"], c["t_end"]))
        self.assertEqual([c["t_start"] for c in rows], sorted(c["t_start"] for c in rows))
        EVIDENCE["cleans"] = [(c["clean_id"], c["actual_minutes"], c["verification"]["verified"]) for c in rows]

    def test_02_verification_is_the_rule_s_own(self):
        rows = {c["clean_id"]: c for c in cleans(AT)["data"]}
        api.records.use_db(api.DATABASES["twin"])
        try:
            verified = {c["clean_id"] for c in rules._verified_cleans("SL-3", AT)}
        finally:
            api.records.use_db()
        self.assertEqual({i for i, c in rows.items() if c["verification"]["verified"]}, verified & set(rows))
        for c in rows.values():
            self.assertEqual(c["verification"]["verified"], not c["verification"]["reasons"])

    def test_03_window_clean_of_the_scope_is_listed_as_verified(self):
        alarm = first_alarm("A")
        scope = api.answer("scope", {"db": "A", "as_of": FIXTURE_AT, "trigger": alarm["sample_id"]})["data"]
        window = next(w for w in scope["windows"] if w["clean"])
        start = window["clean"]["t_start"]
        rows = cleans(FIXTURE_AT, window["machine"], start, start, db="A")["data"]
        self.assertEqual([c["clean_id"] for c in rows], [window["clean"]["clean_id"]])
        self.assertTrue(rows[0]["verification"]["verified"])

    def test_04_visibility_at_as_of(self):
        def find(as_of):
            return next((c for c in cleans(as_of)["data"] if c["clean_id"] == CLEAN), None)
        self.assertIsNone(find("2026-10-31T22:44"))           # before the clean was recorded
        running = find("2026-10-31T23:00")
        self.assertIsNotNone(running)
        self.assertIsNone(running["t_end"])
        self.assertIsNone(running["actual_minutes"])
        self.assertIn("clean not completed", running["verification"]["reasons"])
        ended = find("2026-10-31T23:45")
        # Since the planted deviation (twin_assumptions.json cleaning.deviations) this clean ends after
        # 36 of its 60 minutes: the recorded end is 23:21, not the planned 23:45.
        self.assertEqual(ended["t_end"], "2026-10-31T23:21")
        self.assertEqual(ended["pre_start_checks"], [])          # its check is recorded the next morning
        self.assertTrue(find("2026-11-01T06:00")["pre_start_checks"])

    def test_05_refusals(self):
        base = {"db": "twin", "as_of": AT, "equipment": "SL-3", "from": "2026-10-01T00:00"}
        for params, status in ((dict(base, to="2026-10-15T00:01"), 400),       # more than 14 days
                               (dict(base, to="2026-09-30T00:00"), 400),       # from after to
                               ({k: v for k, v in base.items() if k != "equipment"} | {"to": AT}, 400),
                               (dict(base, to="2026-10-15T00:00", extra="x"), 400),
                               (dict(base, to="2026-10-15T00:00", run="no-such-run", db=None), 404)):
            params = {k: v for k, v in params.items() if v is not None}
            with self.assertRaises(api.APIError) as caught:
                api.answer("cleans", params)
            self.assertEqual(caught.exception.status, status, params)
        self.assertIsInstance(cleans(AT, from_="2026-10-01T00:00", to="2026-10-15T00:00")["data"], list)


class BriefScope(unittest.TestCase):
    def test_06_same_lots_per_group_and_small(self):
        sizes = {}
        for db in ("A", "C"):
            trigger = first_alarm(db)["sample_id"]
            params = {"db": db, "as_of": FIXTURE_AT, "trigger": trigger}
            full = api.answer("scope", params)
            brief = api.answer("scope", dict(params, brief="1"))
            for group in ("affected", "uncertain", "suspect"):
                self.assertEqual([x["lot"] for x in brief["data"]["groups"][group]], full["data"][group], (db, group))
                for item in brief["data"]["groups"][group]:
                    self.assertEqual(item["why"], full["data"]["groups"][item["lot"]]["why"])
            self.assertEqual(brief["data"]["counts"], full["data"]["counts"])
            self.assertEqual([(w["machine"], w["from"], w["to"]) for w in brief["data"]["windows"]],
                             [(w["machine"], w["from"], w["to"]) for w in full["data"]["windows"]])
            self.assertNotIn("clear", brief["data"])
            self.assertEqual(api.answer("scope", params), full)      # the full scope stays the default
            sizes[db] = (len(json.dumps(full)), len(json.dumps(brief)))
        self.assertLess(sizes["A"][1], 15000)
        EVIDENCE["scope_sizes_full_brief"] = sizes

    def test_07_brief_must_be_1(self):
        with self.assertRaises(api.APIError) as caught:
            api.answer("scope", {"db": "A", "as_of": FIXTURE_AT, "trigger": first_alarm("A")["sample_id"],
                                 "brief": "yes"})
        self.assertEqual(caught.exception.status, 400)


class Door(unittest.TestCase):
    def test_08_tool_list(self):
        # twin_procedure: the controlled documents, not a record read (Supervisor plan, task 2N)
        self.assertEqual(set(twin_mcp.TOOLS), {"twin_" + e.replace("-", "_") for e in api.INPUTS}
                         | {"twin_model", "twin_select", "twin_procedure"})
        schema = twin_mcp.TOOLS["twin_cleans"].inputSchema
        self.assertEqual(sorted(schema["required"]), ["as_of", "equipment", "from", "to"])
        self.assertFalse(schema["additionalProperties"])
        self.assertTrue(twin_mcp.TOOLS["twin_cleans"].annotations.readOnlyHint)
        self.assertEqual(twin_mcp.TOOLS["twin_scope"].inputSchema["properties"]["brief"]["enum"], ["1"])
        self.assertNotIn("brief", twin_mcp.TOOLS["twin_scope"].inputSchema["required"])
        sys.path.insert(0, str(_support.ROOT))
        from agents.twin_agents import harness, lot_scoping
        self.assertIn("twin_cleans", harness.DOOR_A_TOOLS)
        # Pinned (16 November 2026): every door (a) reading but twin_assumptions; never door (b).
        # twin_silos (#224) is a read for the 3D page: not given to the agents.
        self.assertEqual(set(harness.DOOR_A_TOOLS),
                         set(twin_mcp.TOOLS) - {"twin_select", "twin_model", "twin_assumptions", "twin_silos"})
        self.assertEqual(len(harness.DOOR_A_TOOLS), len(set(harness.DOOR_A_TOOLS)))
        self.assertIn("twin_cleans", lot_scoping.TOOLS)
        self.assertTrue(set(lot_scoping.TOOLS) <= set(twin_mcp.TOOLS) - {"twin_select", "twin_model"})

    def test_09_http(self):
        server = api.make_server(0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = "http://127.0.0.1:%d/api/" % server.server_port
        try:
            q = {"as_of": AT, "equipment": "SL-3", "from": "2026-10-28T00:00", "to": "2026-11-01T10:30"}
            with urllib.request.urlopen(base + "cleans?" + urllib.parse.urlencode(q), timeout=60) as r:
                self.assertEqual(json.loads(r.read()), cleans(AT))
            with self.assertRaises(urllib.error.HTTPError) as caught:
                urllib.request.urlopen(base + "cleans?" + urllib.parse.urlencode(dict(q, to="2026-11-20T00:00")),
                                       timeout=60)
            self.assertEqual(caught.exception.code, 400)
            self.assertIn("14 days", json.loads(caught.exception.read())["error"])
        finally:
            server.shutdown()
            thread.join(10)
            server.server_close()

    @classmethod
    def tearDownClass(cls):
        (OUT / "evidence.json").write_text(json.dumps(EVIDENCE, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
