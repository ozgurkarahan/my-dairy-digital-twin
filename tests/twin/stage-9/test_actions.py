"""Focused standard-library tests for stage-9 confirmations and ledger reads."""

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
import gc
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support
STAGE = _support.out("actions")   # everything this suite writes (its runs folder)
import twin_server as api
import twin_state
import twin_run

AT = "2026-11-03T15:00"


class Actions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = twin_state.RUNS
        twin_state.RUNS = STAGE / "action-test-runs"
        api._create_run("base", AT)
        api.write("intake", {"run": "base", "as_of": AT,
                            "email": "Sample: S-26-1159\nResult: detected\nReport: Synthetic positive"})

    @classmethod
    def tearDownClass(cls):
        api.records.use_db()
        gc.collect()
        shutil.rmtree(twin_state.RUNS)
        twin_state.RUNS = cls.original

    def setUp(self):
        shutil.copytree(twin_state.RUNS / "base", twin_state.RUNS / "test")

    def tearDown(self):
        api.records.use_db()
        gc.collect()
        shutil.rmtree(twin_state.RUNS / "test")

    def read(self, endpoint, at=AT, **args):
        return api.answer(endpoint, {"run": "test", "as_of": at, **args})["data"]

    def decide(self, action, target, request="test-action", **extra):
        return api.write("actions", {"run": "test", "as_of": AT, "request_id": request,
                                    "action": action, "target": target,
                                    "name": "Alex Example", "role": "QA director", **extra})["data"]

    def refused(self, action, target, text):
        with self.assertRaisesRegex(api.APIError, text):
            self.decide(action, target)

    def test_proposals_are_only_ledger_rows_and_time_filtered(self):
        proposals = self.read("proposals")
        self.assertTrue({"stop", "swab", "confirm-hold", "block"} <= {p["action"] for p in proposals})
        self.assertEqual(self.read("proposals", "2026-11-03T14:59"), [])
        self.assertEqual(self.read("decisions"), [])
        with closing(_cws(api._run_paths("test")[0])) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM mes_production_holds").fetchone()[0], 0)
        self.assertEqual(proposals, self.read("proposals"))

    def test_confirmation_exactly_one_source_row_and_duplicate(self):
        p = next(p for p in self.read("proposals") if p["action"] == "confirm-hold")
        result = self.decide(p["action"], p["target"], proposal_id=p["proposal_id"])
        self.assertFalse(result["duplicate"])
        self.assertTrue(self.decide(p["action"], p["target"],
                                    proposal_id=p["proposal_id"])["duplicate"])
        self.assertTrue(self.decide(p["action"], p["target"], request="retry-id",
                                    proposal_id=p["proposal_id"])["duplicate"])
        with closing(_cws(api._run_paths("test")[0])) as conn:
            self.assertEqual(conn.execute(
                "SELECT count(*) FROM erp_stock_status WHERE status_id='ACTION/test-action'").fetchone()[0], 1)
            self.assertEqual(conn.execute(
                "SELECT set_by_role,t_recorded FROM erp_stock_status WHERE status_id='ACTION/test-action'"
            ).fetchone(), ("Alex Example (QA director)", AT))
            self.assertGreater(conn.execute(
                "SELECT count(*) FROM trk_events WHERE source_record_id='ACTION/test-action'").fetchone()[0], 0)
        self.assertEqual(len(self.read("decisions")), 1)
        self.assertEqual(self.read("decisions", "2026-11-03T14:59"), [])
        self.assertNotIn(p["proposal_id"], {p["proposal_id"] for p in self.read("proposals")})
        self.refused("block", p["target"], "already used")

    def test_release_refuses_affected_and_pending_machine(self):
        self.refused("release", self.read("scope", trigger="S-26-1159")["affected"][0], "affected")
        # A routine sample on LN-1 is still waiting, independently of alarm A.
        pending = self.read("samples")
        lot = next(s["lot_id"] for s in pending if s["lot_id"] and s["equipment"] == "SL-1")
        self.refused("release", lot, "pending")
        self.assertEqual(self.read("decisions"), [])

    def test_new_swab_waits_and_helper_can_report(self):
        p = next(p for p in self.read("proposals") if p["action"] == "swab")
        result = self.decide("swab", p["target"], proposal_id=p["proposal_id"])
        sid = result["decision"]["source_record_id"]
        self.assertIn(sid, {s["sample_id"] for s in self.read("samples")})
        result = api.write("intake", {"run": "test", "as_of": AT, "email":
            "Sample: " + sid + "\nResult: not_detected\nReport: Synthetic follow-up"})["data"]
        self.assertIsNone(result["classification"])
        self.assertNotIn(sid, {s["sample_id"] for s in self.read("samples")})

    def test_release_and_lift_after_linked_results_are_reported(self):
        scope = self.read("scope", trigger="S-26-1159")
        lot = next(lot for lot in scope["clear"] if lot.endswith("1A"))
        with closing(api._connect(api._run_paths("test")[0])) as conn:
            equipment = set(conn.execute(
                "SELECT slicer_id,line_id FROM mes_pack_runs WHERE lot_id=?", (lot,)).fetchone())
        for sample in self.read("samples"):
            if sample["lot_id"] == lot or sample["equipment"] in equipment:
                api.write("intake", {"run": "test", "as_of": AT, "email":
                    "Sample: " + sample["sample_id"] +
                    "\nResult: not_detected\nReport: Synthetic result"})
        self.decide("block", lot, request="block-clear")
        self.decide("lift-hold", lot, request="lift-clear")
        self.decide("release", lot, request="release-clear")
        self.assertEqual([d["action"] for d in self.read("decisions")],
                         ["block", "lift-hold", "release"])

    def test_stop_one_record_bounds_scope_and_ends_running_lots(self):
        p = next(p for p in self.read("proposals") if p["action"] == "stop")
        # Stage 9 proposes the smallest stop: the alarm machine's line (SL-3 on LN-3).
        self.assertEqual(p["target"], "LN-3")
        self.decide("stop", p["target"], proposal_id=p["proposal_id"])
        # The alarm line's stop is no longer proposed. The grater line's stop
        # stays proposed: the grater took offcuts of an affected lot and has
        # had no verified clean since (lead's fix after the end-to-end test).
        self.assertEqual({q["target"] for q in self.read("proposals") if q["action"] == "stop"},
                         {"LN-5"})
        api.write("advance", {"run": "test", "as_of": "2026-11-04T06:00"})
        with closing(_cws(api._run_paths("test")[0])) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM mes_production_holds").fetchone()[0], 1)
            rows = conn.execute("SELECT t_end FROM mes_pack_runs WHERE line_id=? AND t_start<=?",
                                (p["target"], AT)).fetchall()
            self.assertTrue(rows)
            self.assertTrue(all(r[0] and r[0] <= AT for r in rows))
            self.assertEqual(conn.execute("SELECT count(*) FROM mes_pack_runs WHERE line_id=? "
                                          "AND t_start>?", (p["target"], AT)).fetchone()[0], 0)
            # Other lines keep packing.
            self.assertGreater(conn.execute("SELECT count(*) FROM mes_pack_runs WHERE line_id<>? "
                                            "AND t_start>?", (p["target"], AT)).fetchone()[0], 0)
        scope = self.read("scope", "2026-11-04T06:00", trigger="S-26-1159")
        self.assertTrue(all(w["to"] <= AT for w in scope["windows"]))

    def test_presumptive_result_still_counts_as_pending_for_release(self):
        # S-26-0078: presumptive 2026-08-05T08:51, confirmation 2026-08-07T15:36 (read-only history, stage 2b).
        api.records.use_db(api.DATABASES["twin"])
        try:
            between = {s["sample_id"] for s in api._awaiting_result("2026-08-06T12:13")}
            after = {s["sample_id"] for s in api._awaiting_result("2026-08-07T15:36")}
            plain = {s["sample_id"] for s in api._pending("2026-08-06T12:13")}
        finally:
            api.records.use_db()
        self.assertIn("S-26-0078", between)
        self.assertNotIn("S-26-0078", plain)
        self.assertNotIn("S-26-0078", after)

    def test_long_jump_holds_suspect_stock_at_put_away(self):
        # Nobody stops LN-3. Lots finishing after the alarm enter the cold store
        # at 22:30; one jump to the next morning must still hold them at once.
        api.write("advance", {"run": "test", "as_of": "2026-11-04T06:00"})
        cases = self.read("cases", "2026-11-04T06:00")
        scope = cases["cases"][0]["scope"]
        held = {h["lot_id"]: h["placed_at"] for h in cases["holds"]}
        self.assertEqual(held.get("L263073B"), "2026-11-03T22:30")
        self.assertIn("L263073B", scope["affected"])
        self.assertIn("L263075B", held)
        with closing(_cws(api._run_paths("test")[0])) as conn:
            shipped = {r[0] for r in conn.execute(
                "SELECT DISTINCT lot_id FROM erp_delivery_lines WHERE t_recorded>?", (AT,))}
        self.assertTrue(shipped, "ordinary stock still leaves at 04:00")
        self.assertFalse(set(held) & shipped)
        nonclear = set(scope["affected"] + scope["uncertain"] + scope["suspect"])
        self.assertFalse(nonclear & shipped, "no affected or uncertain lot reaches a truck")

    def test_invalid_confirmation_does_not_change_logical_records(self):
        for field in ("name", "role"):
            with self.assertRaises(api.APIError):
                self.decide("stop", "HALL-A", **{field: " "})
        self.refused("stop", "HALL-X", "recorded line or hall")
        self.refused("block", "unknown", "not visible")
        for at in ("2026-11-03T14:59", "2026-11-03T15:01"):
            with self.assertRaisesRegex(api.APIError, "current run clock"):
                self.decide("stop", "HALL-A", as_of=at)
        with self.assertRaises(api.APIError):
            self.decide("stop", "HALL-A", db="twin")
        proposal = next(p for p in self.read("proposals") if p["action"] == "stop")
        with self.assertRaisesRegex(api.APIError, "does not match"):
            self.decide("stop", "LN-1", proposal_id=proposal["proposal_id"])
        self.assertEqual(self.read("decisions"), [])

    def test_action_and_ledger_roll_back_together(self):
        target = self.read("scope", trigger="S-26-1159")["clear"][0]
        with patch.object(twin_run, "_refresh", side_effect=sqlite3.IntegrityError("forced refresh failure")):
            with self.assertRaisesRegex(sqlite3.IntegrityError, "forced"):
                self.decide("block", target)
        with closing(_cws(api._run_paths("test")[0])) as conn:
            self.assertEqual(conn.execute(
                "SELECT count(*) FROM erp_stock_status WHERE status_id='ACTION/test-action'").fetchone()[0], 0)
        self.assertEqual(self.read("decisions"), [])
        self.decide("block", target)
        self.assertEqual(len(self.read("decisions")), 1)

    # --- sign_scope: a named person signs one scope version of a case ---------------------------

    def case(self, at=AT):
        return self.read("cases", at)["cases"][0]

    def sign(self, step, request, version=None, at=AT, **extra):
        case = self.case(at)
        body = {"run": "test", "as_of": at, "request_id": request, "action": "sign_scope",
                "target": case["case_id"], "step": step,
                "scope_version": version or case["snapshot_at"],
                "name": "Alex Example", "role": "QA manager", **extra}
        return api.write("actions", body)["data"]

    def signatures(self, at=AT):
        return [d for d in self.read("decisions", at) if d["action"] == "sign_scope"]

    def test_sign_scope_each_step_latest_in_force_and_retry(self):
        case = self.case()
        first = self.sign("hold", "sign-1")["decision"]
        self.assertEqual({k: first[k] for k in ("action", "target", "step", "scope_version", "name", "role",
                                                "decided_at", "request_id", "in_force")},
                         {"action": "sign_scope", "target": case["case_id"], "step": "hold",
                          "scope_version": case["snapshot_at"], "name": "Alex Example", "role": "QA manager",
                          "decided_at": AT, "request_id": "sign-1", "in_force": True})
        self.sign("withdrawal", "sign-2")
        self.sign("recall", "sign-3")
        rows = self.signatures()
        self.assertEqual([(d["step"], d["in_force"], d.get("not_in_force_because")) for d in rows],
                         [("hold", False, "a later signature replaces it"),
                          ("withdrawal", False, "a later signature replaces it"), ("recall", True, None)])
        self.assertEqual({d["request_id"]: d["lots_signed"] for d in rows},
                         {r: {k: len(case["scope"][k]) for k in ("affected", "uncertain", "suspect")}
                          for r in ("sign-1", "sign-2", "sign-3")})
        # Back to withdrawal: every signature is kept, the latest is in force.
        self.sign("withdrawal", "a-back")       # sorts before the others: in force by the order written
        self.assertEqual([d["request_id"] for d in self.signatures() if d["in_force"]], ["a-back"])
        # Idempotent retry, and a used request_id with another body.
        again = self.sign("withdrawal", "a-back")
        self.assertTrue(again["duplicate"])
        self.assertEqual(again["decision"]["request_id"], "a-back")
        with self.assertRaisesRegex(api.APIError, "already used"):
            self.sign("recall", "a-back")
        self.assertEqual(len(self.signatures()), 4)
        # Hidden before its time; other decisions read null in the new fields.
        self.assertEqual(self.signatures("2026-11-03T14:59"), [])
        self.decide("stop", "LN-3", request="stop-1")
        stop = next(d for d in self.read("decisions") if d["action"] == "stop")
        self.assertEqual((stop["step"], stop["scope_version"], stop["in_force"]), (None, None, None))

    def test_sign_scope_refusals_write_nothing(self):
        case = self.case()
        for step in ("withdraw", "Recall", "release"):
            with self.assertRaisesRegex(api.APIError, "step must be hold") as cm:
                self.sign(step, "bad-step")
            self.assertEqual(cm.exception.status, 409)
        with self.assertRaisesRegex(api.APIError, "The scope changed at %s; read it again" % case["snapshot_at"]):
            self.sign("withdrawal", "old-version", version="2026-11-03T14:00")
        with self.assertRaisesRegex(api.APIError, "No open case"):
            self.sign("withdrawal", "no-case", target="CASE/S-26-9999")
        with self.assertRaisesRegex(api.APIError, "current run clock"):
            api.write("actions", {
                "run": "test", "as_of": "2026-11-03T14:59", "request_id": "early", "action": "sign_scope",
                "target": case["case_id"], "step": "hold", "scope_version": case["snapshot_at"],
                "name": "Alex Example", "role": "QA manager"})
        for extra in ({"name": " "}, {"role": ""}, {"proposal_id": "x"}):
            with self.assertRaises(api.APIError) as cm:
                self.sign("hold", "bad-body", **extra)
            self.assertEqual(cm.exception.status, 400)
        self.assertEqual(self.read("decisions"), [])

    def test_sign_scope_records_its_stage_and_plans_actions_and_changes_nothing_else(self):
        # Wave 5 (issue #63) rewrote this test on purpose: a signature now also writes the case's new stage, one
        # row of the Supervisor's log, and makes the rule plan the actions of its signed step (the read
        # `procedure`). Nothing else changes: no lot list, hold, proposal, clock or tracking row.
        run, ledger = api._run_paths("test")

        def fingerprint():
            out = {}
            with closing(_cws(run)) as conn:
                for (name,) in _all_tables2b(conn):
                    rows = sorted(map(repr, conn.execute('SELECT * FROM "%s"' % name)))
                    out["run." + name] = hashlib.sha256("\n".join(rows).encode()).hexdigest()
            with closing(sqlite3.connect(ledger)) as conn:
                for (name,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table'"):
                    if name not in ("decisions", "supervisor_log"):
                        rows = sorted(map(repr, conn.execute('SELECT * FROM "%s"' % name)))
                        out["ledger." + name] = hashlib.sha256("\n".join(rows).encode()).hexdigest()
            return out

        def stages():
            with closing(sqlite3.connect(ledger)) as conn:
                if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='supervisor_log'").fetchone():
                    return []
                return conn.execute("SELECT event,signature,state,at,written_by FROM supervisor_log "
                                    "ORDER BY write_order").fetchall()

        def lots():
            case = self.case()
            scope = self.read("scope", trigger=case["trigger_id"])
            return ({k: sorted(case["scope"][k]) for k in ("affected", "uncertain", "suspect")},
                    sorted(h["lot_id"] for h in self.read("cases")["holds"]),
                    {k: sorted(scope[k]) for k in ("affected", "uncertain", "suspect", "clear")},
                    self.read("proposals"))
        before, lots_before = fingerprint(), lots()
        self.assertEqual(stages(), [])
        self.sign("withdrawal", "sign-1")
        self.sign("recall", "sign-2")
        self.assertEqual(fingerprint(), before)
        self.assertEqual(lots(), lots_before)
        self.assertEqual(stages(), [("stage", "sign-1", api.STAGE_SIGNED % "withdrawal", AT, "Incident Supervisor"),
                                    ("stage", "sign-2", api.STAGE_SIGNED % "recall", AT, "Incident Supervisor")])
        case = next(c for c in api.supervisor_procedure({"run": "test", "as_of": AT})["data"]["cases"])
        planned = [(r["kind"], r["signature"], r["state"]) for r in case["next"]["planned"]]
        self.assertEqual([p for p in planned if p[1] == "sign-1"],
                         [(k, "sign-1", "no_longer_in_force") for k in
                          ("authority_update", "customer_notices", "customer_instructions")])
        self.assertEqual([p for p in planned if p[1] == "sign-2"],
                         [(k, "sign-2", "being_drafted") for k in
                          ("authority_update", "customer_notices", "consumer_notice", "customer_instructions")])
        with closing(sqlite3.connect(ledger)) as conn:
            self.assertEqual(conn.execute("SELECT value FROM meta WHERE key='cursor'").fetchone()[0], AT)

    def edit_snapshot(self, at, change):
        """Rewrite the case snapshot at `at` (a list change the synthetic history does not make by itself)."""
        _, ledger = api._run_paths("test")
        case_id = self.case(at)["case_id"]
        with closing(sqlite3.connect(ledger)) as conn:
            payload = json.loads(conn.execute("SELECT payload FROM snapshots WHERE case_id=? AND as_of=?",
                                              (case_id, at)).fetchone()[0])
            change(payload)
            conn.execute("UPDATE snapshots SET payload=? WHERE case_id=? AND as_of=?",
                         (json.dumps(payload), case_id, at))
            conn.commit()

    def test_sign_scope_stays_in_force_while_the_lots_do_not_change(self):
        old = self.case()["snapshot_at"]
        signed = self.case()["scope"]
        self.sign("withdrawal", "sign-1")
        # A second lab result and a clock advance write new snapshots; not one lot changes.
        sample = next(s["sample_id"] for s in self.read("samples"))
        later, last = "2026-11-03T15:10", "2026-11-03T15:40"
        api.write("intake", {"run": "test", "as_of": later, "email":
                             "Sample: " + sample + "\nResult: not_detected\nReport: Synthetic later result"})
        api.write("advance", {"run": "test", "as_of": last})
        for at in (later, last):
            case = self.case(at)
            self.assertEqual(case["snapshot_at"], at)
            self.assertEqual({k: sorted(case["scope"][k]) for k in ("affected", "uncertain", "suspect")},
                             {k: sorted(signed[k]) for k in ("affected", "uncertain", "suspect")})
            self.assertEqual([(d["in_force"], d["scope_version"], "not_in_force_because" in d)
                              for d in self.signatures(at)], [(True, old, False)])
        # Pack counts and holds are not the list: changing them leaves the signature in force.
        def packs_and_holds(p):
            self.assertTrue(p["holds"])
            for h in p["holds"]:
                h["packs"] = (h.get("packs") or 0) + 1
            p["holds"] = p["holds"][1:]
        self.edit_snapshot(last, packs_and_holds)
        self.assertEqual([d["in_force"] for d in self.signatures(last)], [True])
        # The person still signs what is on the screen now.
        with self.assertRaisesRegex(api.APIError, "The scope changed at %s" % last):
            self.sign("withdrawal", "sign-old", version=old, at=last)
        self.assertEqual(self.signatures("2026-11-03T14:59"), [])

    def test_sign_scope_goes_out_of_force_when_the_list_of_lots_changes(self):
        self.sign("withdrawal", "sign-1")
        sample = next(s["sample_id"] for s in self.read("samples"))
        later, last = "2026-11-03T15:10", "2026-11-03T15:40"
        api.write("intake", {"run": "test", "as_of": later, "email":
                             "Sample: " + sample + "\nResult: not_detected\nReport: Synthetic second result"})
        api.write("advance", {"run": "test", "as_of": last})

        def move(p):                                     # one lot moves from affected to uncertain
            p["scope"]["uncertain"].append(p["scope"]["affected"].pop(0))
        self.edit_snapshot(later, move)
        self.edit_snapshot(last, move)
        self.assertEqual([(d["in_force"], d.get("not_in_force_because")) for d in self.signatures(last)],
                         [(False, "the list of lots changed at %s" % later)])
        self.assertEqual([d["in_force"] for d in self.signatures(AT)], [True])        # as of its own time
        # A new signature on the new list replaces it.
        self.sign("recall", "sign-2", at=last)
        rows = self.signatures(last)
        self.assertEqual([(d["step"], d["in_force"], d.get("not_in_force_because")) for d in rows],
                         [("withdrawal", False, "a later signature replaces it"), ("recall", True, None)])
        self.assertEqual(rows[1]["lots_signed"]["affected"] + 1, rows[0]["lots_signed"]["affected"])
        # A lot leaving the list at the same clock (the snapshot replaced without changing its time).
        self.edit_snapshot(last, lambda p: p["scope"]["uncertain"].pop())
        self.assertEqual([(d["in_force"], d.get("not_in_force_because")) for d in self.signatures(last)],
                         [(False, "a later signature replaces it"),
                          (False, "the list of lots changed at %s" % last)])

    def test_sign_scope_on_a_ledger_made_before_it(self):
        _, ledger = api._run_paths("test")
        old = ("request_id TEXT PRIMARY KEY,proposal_id TEXT UNIQUE,action TEXT,target TEXT,"
               "name TEXT,role TEXT,decided_at TEXT,source_table TEXT,source_record_id TEXT,request TEXT")
        with closing(sqlite3.connect(ledger)) as conn:
            conn.execute("DROP TABLE decisions")
            conn.execute("CREATE TABLE decisions (" + old + ")")
            conn.execute("INSERT INTO decisions VALUES ('old-1',NULL,'stop','LN-3','A','B',?,"
                         "'mes_production_holds','ACTION/old-1','{}')", (AT,))
            conn.commit()
        self.assertEqual([(d["action"], d["step"], d["scope_version"], d["in_force"])
                          for d in self.read("decisions")], [("stop", None, None, None)])
        self.sign("hold", "sign-1")
        self.assertEqual([(d["action"], d["step"], d["in_force"]) for d in self.read("decisions")],
                         [("stop", None, None), ("sign_scope", "hold", True)])

    # --- wave 5b (#64): through which door a decision came ------------------------------------------

    def door(self, action, target, request, door=True, **mark):
        return api.write("actions", {"run": "test", "as_of": AT, "request_id": request, "action": action,
                                     "target": target, "name": "Alex Example", "role": "QA director", **mark},
                         door)["data"]

    def test_door_mark_is_true_and_needs_the_door(self):
        teams = {"channel": "teams", "signed_in_as": "alex.example@dairy.example"}
        # Without the door token a channel other than the page is refused, and nothing is written.
        with self.assertRaises(api.APIError) as caught:
            self.door("swab", "SL-3", "teams-1", door=False, **teams)
        self.assertEqual((caught.exception.status, str(caught.exception)), (403, api.DOOR_NEEDED))
        self.assertEqual(self.read("decisions"), [])
        for bad, text in (({"channel": "email", "signed_in_as": "a"}, api.DOOR_CHANNEL),
                          ({"channel": "teams"}, api.DOOR_SIGNED_IN),
                          ({"channel": "teams", "signed_in_as": " "}, api.DOOR_SIGNED_IN),
                          ({"channel": "teams", "signed_in_as": "a\nb"}, api.DOOR_SIGNED_IN),
                          ({"channel": "page", "signed_in_as": "a"}, api.DOOR_SIGNED_IN),
                          ({"signed_in_as": "a"}, api.DOOR_SIGNED_IN)):
            with self.assertRaises(api.APIError) as caught:
                self.door("swab", "SL-3", "bad", **bad)
            self.assertEqual((caught.exception.status, str(caught.exception)), (400, text))
        self.assertEqual(self.read("decisions"), [])
        # With it: the decision keeps its door and who was signed in; the page's own decision reads "page".
        made = self.door("swab", "SL-3", "teams-1", **teams)["decision"]
        self.assertEqual((made["channel"], made["signed_in_as"]), ("teams", "alex.example@dairy.example"))
        self.decide("stop", "LN-3", "page-1")
        case = self.case()
        sign = api.write("actions", {"run": "test", "as_of": AT, "request_id": "copilot-1", "action": "sign_scope",
                                     "target": case["case_id"], "step": "hold", "scope_version": case["snapshot_at"],
                                     "name": "Sam Example", "role": "QA manager", "channel": "copilot",
                                     "signed_in_as": "sam.example@dairy.example"}, True)["data"]
        self.assertEqual(sign["decision"]["channel"], "copilot")
        self.assertEqual({d["request_id"]: (d["channel"], d["signed_in_as"]) for d in self.read("decisions")},
                         {"teams-1": ("teams", "alex.example@dairy.example"), "page-1": ("page", None),
                          "copilot-1": ("copilot", "sam.example@dairy.example")})
        _, ledger = api._run_paths("test")
        with closing(sqlite3.connect(ledger)) as conn:
            self.assertEqual(conn.execute("SELECT request_id,channel,signed_in_as FROM decisions ORDER BY request_id"
                                          ).fetchall(),
                             [("copilot-1", "copilot", "sam.example@dairy.example"), ("page-1", "page", None),
                              ("teams-1", "teams", "alex.example@dairy.example")])
            self.assertNotIn("channel", json.loads(conn.execute(
                "SELECT request FROM decisions WHERE request_id='teams-1'").fetchone()[0]))
        # Given again: through the same door it is the same decision; through another door it is refused.
        self.assertTrue(self.door("swab", "SL-3", "teams-1", **teams)["duplicate"])
        for again in ({}, {"channel": "copilot", "signed_in_as": "alex.example@dairy.example"},
                      {"channel": "teams", "signed_in_as": "someone.else@dairy.example"}):
            with self.assertRaisesRegex(api.APIError, "already used"):
                self.door("swab", "SL-3", "teams-1", **again)
        with self.assertRaisesRegex(api.APIError, "already used"):
            self.door("stop", "LN-3", "page-1", **teams)
        self.assertEqual(len(self.read("decisions")), 3)

    def test_door_mark_on_a_ledger_made_before_it(self):
        _, ledger = api._run_paths("test")
        self.decide("stop", "LN-3", "old-1")
        with closing(sqlite3.connect(ledger)) as conn:              # the decisions table as it was before wave 5b
            conn.execute("ALTER TABLE decisions DROP COLUMN channel")
            conn.execute("ALTER TABLE decisions DROP COLUMN signed_in_as")
            conn.commit()
        self.assertEqual([(d["request_id"], d["channel"], d["signed_in_as"]) for d in self.read("decisions")],
                         [("old-1", "page", None)])
        self.assertEqual(self.decide("stop", "LN-3", "old-1")["decision"]["channel"], "page")   # a retry, migrated
        self.door("swab", "SL-3", "teams-1", channel="teams", signed_in_as="alex.example@dairy.example")
        self.assertEqual([(d["request_id"], d["channel"], d["signed_in_as"]) for d in self.read("decisions")],
                         [("old-1", "page", None), ("teams-1", "teams", "alex.example@dairy.example")])
        with closing(sqlite3.connect(ledger)) as conn:
            self.assertEqual(conn.execute("SELECT channel FROM decisions WHERE request_id='old-1'").fetchone(), (None,))


if __name__ == "__main__":
    unittest.main(verbosity=2)
