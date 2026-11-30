"""The benchmark's own tests: synthetic records only, no server, no browser, no model.

    python -B benchmarks/bench.py selftest

Each expected verdict follows from the rule in benchmarks/compare.py: a latency is flagged when its median
rises by more than max(20 % of the baseline median, 3 x 1.4826 x the baseline MAD, the metric's floor).
"""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from benchmarks import bench, compare as cmp, core
from benchmarks.probes import quick

FEATURES = {"rule", "mock-rule", "page-map"}


def metric(median, mad=0.0, floor=2.0, unit="ms", kind="latency", better="lower", feature="page-map"):
    return {"feature": feature, "kind": kind, "unit": unit, "better": better, "floor": floor, "n": 7,
            "median": median, "mad": mad, "min": median, "max": median}


def value(v, better="lower", kind="correctness", feature="mock-rule"):
    return {"feature": feature, "kind": kind, "unit": "lots", "better": better, "value": v}


def record(rid, metrics=None, checks=None, machine="M1", tier="quick", date="2026-11-21T10:00:00", noisy=False,
           series=None):
    return {"schema": core.SCHEMA, "id": rid, "tier": tier, "date": date, "seconds": 1.0,
            "env": {"sha": "abc1234def", "machine": machine, "dirty": False}, "series": series or {"browser": "x"},
            "state": {}, "calibration": {"drift": 0.2 if noisy else 0.01, "noisy": noisy},
            "metrics": metrics or {}, "checks": checks or {}, "raw": "", "notes": {}}


def status(result, rid):
    return next(r["status"] for r in result["rows"] if r["id"] == rid)


class Stats(unittest.TestCase):
    def test_two_groups_are_detected_and_their_means_compared(self):
        run1 = core.stats([1837, 1376, 1872, 1356, 1350, 1856, 1365])     # measured on 21 Nov 2026: 4 low, 3 high
        run2 = core.stats([1345, 1824, 1847, 1357, 1850, 1846, 1336])     # 3 low, 4 high: the median jumps 0.45 s
        self.assertTrue(run1["bimodal"] and run2["bimodal"])
        self.assertFalse(core.stats([100, 101, 99, 100, 102, 98, 160])["bimodal"])    # one outlier is not a group
        b = dict(metric(run1["median"]), **{k: run1[k] for k in ("mean", "bimodal", "mad")}, floor=100)
        c = dict(metric(run2["median"]), **{k: run2[k] for k in ("mean", "bimodal", "mad")}, floor=100)
        self.assertEqual(status(cmp.compare(record("b", {"p": b}), record("c", {"p": c})), "p"), "ok")
        slower = dict(c, mean=c["mean"] * 1.3, median=c["median"] * 1.3)
        self.assertEqual(status(cmp.compare(record("b", {"p": b}), record("c", {"p": slower})), "p"), "flag")

    def test_median_and_mad(self):
        s = core.stats([10, 12, 11, 30, 11])
        self.assertEqual((s["n"], s["median"], s["mad"], s["min"], s["max"]), (5, 11.0, 1.0, 10.0, 30.0))

    def test_empty(self):
        self.assertIsNone(core.stats([])["median"])


class Rule(unittest.TestCase):
    def test_thirty_percent_slower_is_flagged(self):
        base = record("b", {"page.x": metric(100.0, mad=2.0)})        # threshold max(20, 8.9, 2) = 20
        self.assertEqual(status(cmp.compare(base, record("c", {"page.x": metric(130.0)})), "page.x"), "flag")
        self.assertEqual(cmp.compare(base, record("c", {"page.x": metric(130.0)}))["verdict"], "FLAG")

    def test_inside_the_threshold_is_not_flagged(self):
        base = record("b", {"page.x": metric(100.0, mad=2.0)})
        res = cmp.compare(base, record("c", {"page.x": metric(115.0)}))
        self.assertEqual((status(res, "page.x"), res["verdict"]), ("ok", "PASS"))

    def test_a_noisy_baseline_widens_the_threshold(self):
        base = record("b", {"page.x": metric(100.0, mad=10.0)})       # threshold 3 x 1.4826 x 10 = 44.5
        self.assertEqual(status(cmp.compare(base, record("c", {"page.x": metric(140.0)})), "page.x"), "ok")
        self.assertEqual(status(cmp.compare(base, record("c", {"page.x": metric(150.0)})), "page.x"), "flag")

    def test_the_floor_protects_tiny_reads(self):
        base = record("b", {"read.x": metric(1.0, floor=2.0)})        # 1 ms to 2.5 ms: under the 2 ms floor
        self.assertEqual(status(cmp.compare(base, record("c", {"read.x": metric(2.5, floor=2.0)})), "read.x"), "ok")

    def test_faster_is_improved(self):
        base = record("b", {"page.x": metric(100.0)})
        self.assertEqual(status(cmp.compare(base, record("c", {"page.x": metric(70.0)})), "page.x"), "improved")

    def test_a_worse_correctness_value_fails(self):
        base = record("b", {"mock.safety": value(7)})
        res = cmp.compare(base, record("c", {"mock.safety": value(8)}))
        self.assertEqual((status(res, "mock.safety"), res["verdict"]), ("fail", "FAIL"))
        self.assertEqual(status(cmp.compare(base, record("c", {"mock.safety": value(5)})), "mock.safety"), "improved")

    def test_an_info_value_never_fails(self):
        base = record("b", {"mock.over": value(3.5, kind="info")})
        res = cmp.compare(base, record("c", {"mock.over": value(9.0, kind="info")}))
        self.assertEqual((status(res, "mock.over"), res["verdict"]), ("changed", "PASS"))

    def test_checks_fail_known_and_without_baseline(self):
        base = record("b", checks={"demo.A.counts": {"feature": "rule", "ok": True},
                                   "demo.A.old": {"feature": "rule", "ok": False}})
        cand = record("c", checks={"demo.A.counts": {"feature": "rule", "ok": False},
                                   "demo.A.old": {"feature": "rule", "ok": False}})
        res = cmp.compare(base, cand)
        self.assertEqual((status(res, "demo.A.counts"), status(res, "demo.A.old"), res["verdict"]),
                         ("fail", "known", "FAIL"))
        self.assertEqual(cmp.compare(None, cand)["verdict"], "FAIL")
        self.assertEqual(cmp.compare(None, base | {"checks": {}})["verdict"], "NO BASELINE")

    def test_another_machine_tier_or_series_is_not_compared(self):
        base = record("b", {"page.x": metric(100.0)})
        for cand in (record("c", {"page.x": metric(500.0)}, machine="M2"),
                     record("c", {"page.x": metric(500.0)}, tier="full"),
                     record("c", {"page.x": metric(500.0)}, series={"browser": "edge"})):
            res = cmp.compare(base, cand)
            self.assertEqual((res["comparable"], res["verdict"]), (False, "NOT COMPARED"))

    def test_a_noisy_run_keeps_its_flags_unconfirmed(self):
        base = record("b", {"page.x": metric(100.0)})
        res = cmp.compare(base, record("c", {"page.x": metric(200.0)}, noisy=True))
        self.assertEqual((status(res, "page.x"), res["verdict"]), ("flag (unconfirmed: noisy run)", "FLAG"))

    def test_new_and_gone_metrics(self):
        res = cmp.compare(record("b", {"old": metric(1.0)}), record("c", {"new": metric(1.0)}))
        self.assertEqual((status(res, "new"), status(res, "old")), ("new", "gone"))

    def test_a_check_that_was_not_made_fails(self):
        base = record("b", checks={"demo.A.counts": {"feature": "rule", "ok": True}})
        res = cmp.compare(base, record("c", checks={}))
        self.assertEqual((status(res, "demo.A.counts"), res["verdict"]), ("fail", "FAIL"))


class WithResults(unittest.TestCase):
    """Tests that write records: BENCH_RESULTS points at a temporary folder."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(os.environ, {"BENCH_RESULTS": self.tmp.name, "BENCH_OUT": self.tmp.name,
                                                "COMPUTERNAME": "M1"})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def save(self, rec):
        core.write_record(dict(rec, raw=str(Path(self.tmp.name) / rec["id"] / "raw.json")), {})
        return rec

    def test_a_flag_seen_twice_is_confirmed(self):
        base = self.save(record("r1", {"page.x": metric(100.0)}, date="2026-11-21T10:00:00"))
        cmp.accept(base)
        self.save(record("r2", {"page.x": metric(150.0)}, date="2026-11-21T11:00:00"))
        cand = self.save(record("r3", {"page.x": metric(160.0)}, date="2026-11-21T12:00:00"))
        res = cmp.evaluate(cand)
        self.assertEqual((status(res, "page.x"), res["previous"]), ("flag (confirmed)", "r2"))

    def test_the_noise_between_two_baseline_runs_widens_the_threshold(self):
        # measured on 21 Nov 2026: the history page 1.36 s in one run, 1.69 s in the next, same code
        a = self.save(record("a", {"page.h": metric(1358.0, mad=10, floor=100)}, date="2026-11-21T10:00:00"))
        b = self.save(record("b", {"page.h": metric(1694.0, mad=10, floor=100)}, date="2026-11-21T10:30:00"))
        cand = self.save(record("c", {"page.h": metric(1700.0, mad=10, floor=100)}, date="2026-11-21T11:00:00"))
        cmp.accept(a)
        self.assertTrue(status(cmp.evaluate(cand), "page.h").startswith("flag"))    # one run: a false flag (even "confirmed")
        cmp.accept(a, [b])                                                           # noise 336 ms: margin 672 ms
        self.assertEqual(cmp.noise_for(cand), {"page.h": 336.0})
        self.assertEqual(status(cmp.evaluate(cand), "page.h"), "ok")
        worse = self.save(record("d", {"page.h": metric(2100.0, mad=10, floor=100)}, date="2026-11-21T12:00:00"))
        self.assertEqual(status(cmp.evaluate(worse), "page.h"), "flag")               # +742 ms is beyond the noise
        self.assertEqual(bench.main(["list"]), 0)

    def test_report_is_written_from_the_records(self):
        base = self.save(record("r1", {"page.home.ready_ms": metric(100.0), cmp.SAFETY: value(7)}, tier="full",
                                checks={"demo.A.counts": {"feature": "rule", "ok": True}}))
        cmp.accept(base)
        self.save(record("r2", {"page.home.ready_ms": metric(180.0), cmp.SAFETY: value(7)}, tier="full", date="2026-11-21T11:00:00",
                         checks={"demo.A.counts": {"feature": "rule", "ok": True}}))
        text = cmp.report().read_text(encoding="utf-8")
        self.assertIn("Verdict: **FLAG**", text)
        self.assertIn("contaminated lots called clear = 7", text)
        self.assertIn("`page.home.ready_ms`", text)
        self.assertIn("### Results by date", text)
        self.assertIn("### Page loads, every path", text)
        self.assertIn("| baseline |", text)
        self.assertIn("Contaminated lots called clear", text)

    def test_accept_refuses_a_noisy_or_failing_run_without_force(self):
        self.save(record("noisy", {"page.x": metric(1.0)}, noisy=True))
        self.save(record("failing", checks={"demo.A.counts": {"feature": "rule", "ok": False}}))
        for rid in ("noisy", "failing"):
            with self.assertRaises(SystemExit):
                bench.main(["accept", rid])
        self.assertEqual(bench.main(["accept", "failing", "--force"]), 0)
        self.assertEqual(cmp.baselines(), {"M1|quick": "failing"})

    def test_a_run_that_crashes_after_recording_is_compared_and_fails(self):
        from benchmarks.probes import quick as q, server as s

        def good(rec, raw, port, data, repeats, log, map_mode="plain"):
            rec.timing("page.x", "page-map", [100, 100, 100], "ms", 100)
            rec.check("demo.A.counts", "rule", True)

        def crashing(rec, raw, port, data, repeats, log, map_mode="plain"):
            rec.timing("page.x", "page-map", [100, 100, 100], "ms", 100)
            raise RuntimeError("HTTP 500 on intake")

        patches = [mock.patch.object(s, "history_data", return_value=(Path(self.tmp.name), {"twin.sqlite": "0" * 64})),
                   mock.patch.object(core, "machine_state", return_value={}),
                   mock.patch.object(core, "environment", return_value={"sha": "abc1234", "machine": "M1", "dirty": False})]
        for p in patches:
            p.start()
        try:
            with mock.patch.object(q, "run_quick", good):
                self.assertEqual(bench.main(["run", "--no-lock"]), 0)          # first record: no baseline yet
            first = core.records()[-1]["id"]
            cmp.accept(core.load_record(first))
            with mock.patch("time.time", return_value=2e9):                      # a later second: another record id
                with mock.patch.object(q, "run_quick", crashing):
                    self.assertEqual(bench.main(["run", "--no-lock"]), 1)       # FAIL, not "not compared"
        finally:
            for p in patches:
                p.stop()

    def test_an_injected_slowdown_and_wrong_check_travel_to_the_verdict(self):
        def collect():
            rec = core.Recorder(FEATURES)
            rec.timing("read.http.scope.abc", "rule", [10, 11, 10, 12, 10, 11, 10], "ms", 2)
            rec.check("demo.A.counts", "rule", True)
            return rec

        def as_record(rid, rec, date):
            r = record(rid, rec.metrics, rec.checks, date=date)
            return self.save(r)

        base = as_record("r1", collect(), "2026-11-21T10:00:00")
        cmp.accept(base)
        with mock.patch.dict(os.environ, {"BENCH_INJECT": "delay:read.http.scope:20;wrong:demo.A.counts"}):
            cand = as_record("r2", collect(), "2026-11-21T11:00:00")
        res = cmp.evaluate(cand)
        self.assertEqual((status(res, "read.http.scope.abc"), status(res, "demo.A.counts"), res["verdict"]),
                         ("flag", "fail", "FAIL"))


class Recorder(unittest.TestCase):
    def test_an_unknown_feature_is_refused(self):
        with self.assertRaises(ValueError):
            core.Recorder(FEATURES).timing("x", "no-such-feature", [1], "ms", 1)

    @unittest.skipUnless(core.FEATURES_FILE.exists(), "no feature map in this copy")
    def test_every_feature_id_used_by_the_probes_exists(self):
        ids = core.feature_ids()
        for fid in ("runs", "lab-intake", "engine", "rule", "notice-read", "page-map", "page-layout", "mock-rule"):
            self.assertIn(fid, ids)
        self.assertTrue(set(quick.endpoint_features().values()) <= ids)

    def test_without_the_feature_map_no_feature_is_refused(self):
        with mock.patch.object(core, "FEATURES_FILE", core.ROOT / "no-feature-map" / "features.json"):
            self.assertEqual(core.Recorder().timing("x", "any-feature", [1], "ms", 1)["feature"], "any-feature")
            self.assertEqual(quick.endpoint_features(), {})

    def test_a_bad_inject_rule_is_refused(self):
        with mock.patch.dict(os.environ, {"BENCH_INJECT": "slow:everything"}):
            with self.assertRaises(ValueError):
                core.Recorder(FEATURES)


class Attempts(unittest.TestCase):
    def test_a_timeout_then_a_success_are_summed(self):
        total = core.sum_attempts([
            {"status": "timeout", "seconds": 600.0, "input_tokens": 90000, "output_tokens": 0, "model_calls": 3, "tool_calls": 5},
            {"status": "completed", "seconds": 120.0, "input_tokens": 60000, "output_tokens": 9000, "model_calls": 4, "tool_calls": 6}])
        self.assertEqual((total["seconds"], total["input_tokens"], total["model_calls"], total["attempts"], total["final_status"]),
                         (720.0, 150000, 7, 2, "completed"))

    def test_an_unreported_field_is_unknown_not_zero(self):
        total = core.sum_attempts([{"status": "timeout", "seconds": 600.0}, {"status": "completed", "seconds": 10.0,
                                                                               "input_tokens": 5}])
        self.assertIsNone(total["input_tokens"])


class ReadKey(unittest.TestCase):
    def test_every_view_and_panel_of_the_page_is_measured(self):
        paths = quick.page_paths({"A": "ra", "C": "rc"})
        for view in quick.VIEWS:
            self.assertTrue(any(p[0].endswith("view=" + view) and "run=ra" in p[0] for p in paths.values()), view)
            self.assertTrue(any(p[0].endswith("view=" + view) and "run=" not in p[0] for p in paths.values()), view)
        for panel in ("alarm", "notice", "ask", "assumptions"):
            self.assertTrue(any("panel=" + panel in p[0] for p in paths.values()), panel)
        for form in ("ground=drawn", "layout=0"):
            self.assertTrue(any(form in p[0] for p in paths.values()), form)
        self.assertEqual(paths["bare_page"][0], "/twin.html")
        # the names and addresses of the first records are kept, so their history goes on
        self.assertEqual(paths["run_A_alarm"][0], "/twin.html?run=ra&as_of=2026-11-03T15:00&view=customers&panel=alarm")
        self.assertEqual(paths["history_whole"][0], "/twin.html?as_of=2026-11-02T10:00&view=whole")

    def test_the_series_names_the_map_and_the_protocol(self):
        self.assertEqual(quick.series("plain"), {
            "browser": "chromium headless, swiftshader", "map": "plain local style (TWIN_PLAIN_MAP=1, #97)",
            "tiles": "blocked", "viewport": "1600x1000", "probe_version": 2,
            "cache": "fresh browser context each load (browser cold, server warm)"})
        self.assertNotEqual(quick.series("online"), quick.series("plain"))
        # a record made with another protocol is not compared, rather than flagged
        old = record("b", {"page.x": metric(100.0)},
                     series={k: v for k, v in quick.series("plain").items() if k != "probe_version"})
        res = cmp.compare(old, record("c", {"page.x": metric(300.0)}, series=quick.series("plain")))
        self.assertEqual(res["verdict"], "NOT COMPARED")

    def test_the_key_is_stable_and_ignores_cache_busters(self):
        a = quick.read_key("/api/scope?run=bench-A-0&as_of=2026-11-03T15:00&brief=1&_=123")
        b = quick.read_key("/api/scope?brief=1&as_of=2026-11-03T15:00&run=bench-A-0")
        self.assertEqual(a, b)
        self.assertTrue(a[2].startswith("scope."))


class Records(unittest.TestCase):
    def test_a_record_holds_what_compare_needs(self):
        rec = core.Recorder(FEATURES)
        rec.timing("page.x", "page-map", [1, 2, 3], "ms", 100)
        r = core.build_record("id1", "quick", 0, {"sha": "abc", "machine": "M1", "dirty": False}, {"browser": "x"}, rec, {},
                              {"before": {"cpu_ms": 100, "sqlite_ms": 10}, "after": {"cpu_ms": 115, "sqlite_ms": 10}},
                              "raw.json", {})
        self.assertEqual((r["calibration"]["drift"], r["calibration"]["noisy"]), (0.15, True))
        self.assertEqual(r["metrics"]["page.x"]["median"], 2.0)
        json.dumps(r)


if __name__ == "__main__":
    unittest.main()
