"""Tier quick: what a person waits for, and whether the lot list is still right. No model is called.

1. Server start: seconds until a fresh server answers (warm-up + measured starts).
2. Fresh runs: POST runs, then the lab e-mail of alarm A and of alarm C (POST intake), the e-mail until the
   lots and customers are visible on the page, and POST advance by five minutes. Each measure is taken on its own
   fresh run (never on a run already changed); the first run of each alarm is a warm-up, kept unchanged for 3-5.
3. Correctness on the warm-up runs, against the pinned truth of tests/twin/demo/demo_path_expected.json: the
   case, the lot groups, every lot's pallets and customers, the trace, the notice's totals. Plus, compared with
   the baseline: lots whose packs do not add up, and pallets of the case found neither on a truck nor in store.
4. Page loads (headless Chromium, map tiles blocked so the internet does not enter the numbers): DOM, records
   ready, and the moment the expected lots and customers are on screen, in a fresh browser context each time.
5. Every read the page made, timed over HTTP; after the server is stopped, the same reads in process
   (probes/inproc_reads.py), which leaves out HTTP and the server's queue.
"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from datetime import datetime, timedelta
from urllib.parse import parse_qsl, urlencode, urlsplit

from benchmarks import core
from benchmarks.probes import server as srv

sys.path.insert(0, str(core.ROOT / "tests" / "twin"))
import browser_gl  # noqa: E402

AT = "2026-11-03T15:00"
ADVANCE_TO = (datetime.fromisoformat(AT) + timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M")
ALARMS = {"A": "S-26-1159", "C": "S-26-1164"}
EMAIL = "Sample: %s\nResult: detected\nReport: Synthetic lab report: Listeria monocytogenes detected."
TILES = "**/tiles.openfreemap.org/**"
CHROMIUM = browser_gl.CHROMIUM               # SwiftShader, or the GPU with TWIN_TEST_GPU=1 (#282)
DEMO = core.ROOT / "tests" / "twin" / "demo" / "demo_path_check.py"
EXPECTED = core.ROOT / "tests" / "twin" / "demo" / "demo_path_expected.json"
INPROC = Path(__file__).resolve().parent / "inproc_reads.py"
QUIET = ("Map ground off", "Failed to load resource")
# (warm-up, measured) for each kind of measure
PROTOCOL = {"starts": (1, 5), "writes": (1, 4), "reads": (2, 15), "pages": (2, 7), "paths": (1, 5)}
PROBE_VERSION = 2       # 2: every page path (21 Nov 2026). A new version starts a new series: never compared with the old
# the browser names its drawing mode: a GPU run (TWIN_TEST_GPU=1) is its own series, never compared with SwiftShader
SERIES = {"browser": browser_gl.LABEL, "viewport": "1600x1000", "probe_version": PROBE_VERSION,
          "cache": "fresh browser context each load (browser cold, server warm)"}

VISIBLE_JS = """([lots, customers]) => { try {
  if (!(window.TWIN && TWIN.ready && !TWIN.busy && !TWIN.error)) return false;
  if (lots === null) return true;
  const m = TWIN.ly.model(); if (m.state !== 'case' || !m.far) return false;
  const t = (document.getElementById('ly-tile-far') || {}).innerText || '';
  return t.includes(lots + ' lot') && t.includes(customers + ' customer');
} catch (e) { return false } }"""
MAP_JS = "() => document.body.getAttribute('data-ground') === 'map'"
HISTORY_AT = "2026-11-02T10:00"
# A small read over HTTP on Windows lands on steps of the 15.6 ms timer tick (16 ms or 30 ms for the same read):
# a change below one tick is not a regression.
HTTP_FLOOR_MS = 16
VIEWS = ("whole", "farms", "cheese", "halls", "cold", "customers")     # every view of the page (05-core.js PRE)


def page_paths(keep):
    """Every address of the page that is measured: name -> (path, alarm tag or None, feature, protocol key).
    The first five keep their names of the first records; the others are every view, panel and form of the page."""
    a, c = keep["A"], keep["C"]
    run_a = "/twin.html?run=%s&as_of=%s" % (a, AT)
    hist = "/twin.html?as_of=%s" % HISTORY_AT
    paths = {
        "history_whole": (hist + "&view=whole", None, "page-map", "pages"),
        "history_halls": (hist + "&view=halls", None, "page-map", "pages"),
        "run_A_old_layout": (run_a + "&view=customers&layout=0", None, "page-layout", "pages"),
        "run_A_alarm": (run_a + "&view=customers&panel=alarm", "A", "page-layout", "pages"),
        "run_C_alarm": ("/twin.html?run=%s&as_of=%s&view=customers&panel=alarm" % (c, AT), "C", "page-layout", "pages"),
        "bare_page": ("/twin.html", None, "page-map", "paths"),
        "history_drawn_ground": (hist + "&view=whole&ground=drawn", None, "page-map", "paths"),
        "history_assumptions": (hist + "&view=whole&panel=assumptions", None, "page-map", "paths"),
    }
    for v in VIEWS:
        if v not in ("whole", "halls"):
            paths["history_view_%s" % v] = (hist + "&view=" + v, None, "page-map", "paths")
        paths["run_A_view_%s" % v] = (run_a + "&view=" + v, None, "page-map", "paths")
    for panel in ("notice", "ask", "assumptions"):
        paths["run_A_panel_%s" % panel] = (run_a + "&view=customers&panel=" + panel, None, "page-agents"
                                           if panel == "ask" else "page-layout", "paths")
    return paths


MAPS = {"plain": {"map": "plain local style (TWIN_PLAIN_MAP=1, #97)", "tiles": "blocked"},
        "online": {"map": "online tiles, as a person gets the page (TWIN_PLAIN_MAP=0)", "tiles": "internet"}}


def series(map_mode="plain"):
    return dict(SERIES, **MAPS[map_mode])


def protocol_of(repeats=None):
    return {k: list(v) for k, v in protocol(repeats).items()}


def protocol(repeats=None):
    return {k: (w, repeats or n) for k, (w, n) in PROTOCOL.items()}


def endpoint_features():
    if not core.FEATURES_FILE.exists():          # a copy without the feature map: the reads carry no feature
        return {}
    data = json.loads(core.FEATURES_FILE.read_text(encoding="utf-8"))
    out = {}
    for f in data["features"]:
        if f["id"].startswith(("page-", "door-", "helper-")):
            continue
        for ep in f["endpoints"]:
            if ep.startswith("GET /api/"):
                out.setdefault(ep[len("GET /api/"):], f["id"])
    return out


def read_key(path):
    """A stable metric id for one read: its endpoint and a short hash of its query."""
    parts = urlsplit(path)
    name = parts.path.removeprefix("/api/")
    query = urlencode(sorted((k, v) for k, v in parse_qsl(parts.query) if k not in ("_", "t")))
    return name, query, "%s.%s" % (name.replace("/", "_"), hashlib.sha256(query.encode()).hexdigest()[:6])


def load_demo(port, out):
    """demo_path_check as a module, its server address set to ours (it reads TWIN_TEST_PORT at import)."""
    os.environ["TWIN_TEST_PORT"] = str(port)
    os.environ["TWIN_TEST_OUT"] = str(out)
    spec = importlib.util.spec_from_file_location("bench_demo_path_check", DEMO)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def open_and_wait(browser, url, want, block=True, map_wait=False):
    """One load in a fresh context: seconds to DOMContentLoaded, to records ready, to the content visible, and
    (map_wait) to the map ground drawn (None when it never comes within 20 s); and the /api reads the page made,
    the console errors, and the page's own figures."""
    ctx = browser.new_context(viewport={"width": 1600, "height": 1000})
    page = ctx.new_page()
    errors, reads = [], []
    page.on("console", lambda m: errors.append(m.type + " " + m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append("pageerror " + str(e)))
    page.on("request", lambda r: reads.append(urlsplit(r.url).path + ("?" + urlsplit(r.url).query if urlsplit(r.url).query else ""))
            if "/api/" in r.url else None)
    if block:
        page.route(TILES, lambda route: route.abort())
    t0 = time.perf_counter()
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=120000)
        dom = time.perf_counter() - t0
        page.wait_for_function("['ready','error'].includes(document.body.dataset.twinState)", timeout=180000, polling=50)
        ready = time.perf_counter() - t0
        page.wait_for_function(VISIBLE_JS, arg=list(want) if want else [None, None], timeout=180000, polling=50)
        visible = time.perf_counter() - t0
        far = page.evaluate("() => { try { return TWIN.ly.model().far } catch (e) { return null } }") if want else None
        ground = None
        if map_wait:
            try:
                page.wait_for_function(MAP_JS, timeout=20000, polling=50)
                ground = time.perf_counter() - t0
            except Exception:              # noqa: BLE001  (no map ground: reported as a failed check by the caller)
                ground = None
    finally:
        ctx.close()
    bad = [e for e in errors if not any(q in e for q in QUIET)]
    return {"dom": dom, "ready": ready, "visible": visible, "map": ground, "reads": reads, "errors": bad, "far": far}


def safe_open(rec, cid, feature, browser, url, want, block=True, map_wait=False):
    """open_and_wait, but a page that never shows its content is a failed check, not a crashed run."""
    try:
        return open_and_wait(browser, url, want, block, map_wait)
    except Exception as exc:                # noqa: BLE001  (Playwright's timeout and a closed page alike)
        rec.check(cid, feature, False, str(exc)[:300])
        return None


def helper_page(rec, browser, base, run, prot, log):
    """twin-helper.html, the page that sends the lab e-mails: open it on a run, then "Load" (step the run to its
    clock, which writes nothing at the run's own cursor, and list the samples waiting) until it says ready."""
    log("page helper: %d + %d loads" % tuple(prot))
    dom, load = [], []
    for i in range(sum(prot)):
        ctx = browser.new_context(viewport={"width": 1600, "height": 1000})
        try:
            page = ctx.new_page()
            t0 = time.perf_counter()
            page.goto("%s/twin-helper.html?run=%s&as_of=%s" % (base, run, AT), wait_until="domcontentloaded", timeout=60000)
            d = time.perf_counter() - t0
            t1 = time.perf_counter()
            page.click("#load")
            page.wait_for_function("['ready','error'].includes(document.body.dataset.helperState)", timeout=120000,
                                   polling=50)
            state = page.evaluate("document.body.dataset.helperState")
            took = time.perf_counter() - t1
        except Exception as exc:          # noqa: BLE001
            rec.check("page.helper.loads", "helper-page", False, str(exc)[:300])
            return
        finally:
            ctx.close()
        if i >= prot[0]:
            dom.append(d * 1000)
            load.append(took * 1000)
        rec.check("page.helper.load_ready", "helper-page", state == "ready", state)
    rec.timing("page.helper.dom_ms", "helper-page", dom, "ms", 100)
    rec.timing("page.helper.load_samples_ms", "helper-page", load, "ms", 100,
               label="click Load until the waiting samples are listed")


def expected_far(found):
    tot = found["notice_totals"]
    return {"lots": len(found["affected"]) + len(found["uncertain"]) + len(found["suspect"]),
            "affected": len(found["affected"]), "uncertain": len(found["uncertain"]), "suspect": len(found["suspect"]),
            "packs": tot["packs_made"], "customers": tot["customers"], "held": tot["packs_in_cold_store"],
            "trucks": tot["packs_on_trucks"], "atCustomers": tot["packs_at_customers"]}


def correctness(rec, demo, base, runs):
    """The demo path's server checks against the pinned truth, then mass balance and pallets unaccounted."""
    expected = json.loads(EXPECTED.read_text(encoding="utf-8"))
    found = {}
    for tag, run in runs.items():
        got = demo.fingerprint(run)
        found[tag] = got
        want = expected["found"][tag]
        for k in ("cases", "case_id", "counts", "affected", "uncertain", "suspect", "trace_lots_equal_scope"):
            rec.check("demo.%s.%s" % (tag, k), "rule", got[k] == want[k], {"got": got[k], "want": want[k]})
        rec.check("demo.%s.by_lot" % tag, "rule", got["by_lot"] == want["by_lot"],
                  sorted(lot for lot in set(got["by_lot"]) | set(want["by_lot"]) if got["by_lot"].get(lot) != want["by_lot"].get(lot)))
        for k in ("customers", "pallets", "pallets_sha256", "farms", "silo_lots", "link_kinds", "edges_sha256"):
            rec.check("demo.%s.trace_%s" % (tag, k), "rule", got[k] == want[k], {"got": got[k], "want": want[k]})
        rec.check("demo.%s.notice_totals" % tag, "notice-read", got["notice_totals"] == want["notice_totals"],
                  {"got": got["notice_totals"], "want": want["notice_totals"]})
        lots = got["affected"] + got["uncertain"] + got["suspect"]
        notice = srv.get(base, "notice", run=run, as_of=AT, lots=",".join(lots))
        lines = {}
        for c in notice["customers"]:
            for truck in c.get("trucks", []):
                for line in truck.get("lines", []):
                    lines[line["lot_id"]] = lines.get(line["lot_id"], 0) + (line.get("packs") or 0)
        unbalanced = [x["lot_id"] for x in notice["lots"] if x.get("packs_made") is not None
                      and x["packs_made"] - (x.get("packs_in_cold_store") or 0) - lines.get(x["lot_id"], 0) != 0]
        rec.value("mass_balance.%s.lots_unbalanced" % tag, "notice-read", len(unbalanced), "lots",
                  label="lots whose packs made differ from packs in store + packs on delivery lines")
        rec.value("mass_balance.%s.total_difference" % tag, "notice-read", abs(notice["totals"].get("difference") or 0),
                  "packs")
        trace = demo.get("cases", run=run, as_of=AT)["cases"][0]["trace"]
        loaded = {link["from_id"] for link in trace["links"] if link["link_type"] == "loaded_on"}
        in_store = {x["lot_id"]: x.get("pallets_in_cold_store") or 0 for x in notice["lots"]}
        missing = 0
        for lot in lots:
            pallets = {link["to_id"] for link in trace["links"] if link["link_type"] == "on_pallet" and link["from_id"] == lot}
            missing += max(0, len(pallets) - len(pallets & loaded) - in_store.get(lot, 0))
        rec.value("trace.%s.pallets_unaccounted" % tag, "rule", missing, "pallets",
                  label="pallets of the case's lots neither loaded on a truck nor counted in the cold store")
    return found


def run_quick(rec, raw, port, data, repeats=None, log=print, map_mode="plain"):
    prot = protocol(repeats)
    runs_dir = raw / "runs"
    server_log = raw / "server.log"
    srv_obj = srv.Server(port, runs_dir, data, server_log, plain_map=map_mode != "online")
    feats = endpoint_features()

    log("server starts: %d + %d" % prot["starts"])
    starts = []
    for i in range(sum(prot["starts"])):
        try:
            s = srv_obj.start()
        finally:
            srv_obj.stop()
        if i >= prot["starts"][0]:
            starts.append(s * 1000)
    rec.timing("server.start_ms", core.NO_FEATURE, starts, "ms", 100, label="process start until a read answers")

    from playwright.sync_api import sync_playwright
    pages, reads_by_page = {}, {}
    try:
        srv_obj.start()
        base = srv_obj.base
        demo = load_demo(port, raw / "demo-out")
        with sync_playwright() as p:
            browser = p.chromium.launch(args=CHROMIUM)
            try:
                creates, keep, refused = [], {}, []
                for tag, sample in ALARMS.items():
                    intake, e2e, advance = [], [], []
                    for i in range(sum(prot["writes"])):
                        run = "bench-%s-%d" % (tag, i)
                        log("alarm %s, run %s" % (tag, run))
                        try:
                            dt, _ = srv.timed_post(base, "runs", {"run": run, "as_of": AT})
                        except OSError as exc:      # HTTPError is an OSError: a refused creation is a finding
                            refused.append("%s: %s" % (run, exc))
                            run += "-again"
                            log("POST runs refused (%s); once more as %s" % (exc, run))
                            dt, _ = srv.timed_post(base, "runs", {"run": run, "as_of": AT})
                        t0 = time.perf_counter()
                        di, d = srv.timed_post(base, "intake", {"run": run, "as_of": AT, "email": EMAIL % sample})
                        if i == 0:
                            keep[tag] = run
                            rec.check("intake.%s.classified_alarm" % tag, "lab-intake",
                                      d.get("classification") == "alarm" and bool(d.get("cases")), d.get("classification"))
                            continue
                        creates.append(dt * 1000)
                        intake.append(di * 1000)
                        want = expected_far(json.loads(EXPECTED.read_text(encoding="utf-8"))["found"][tag])
                        if safe_open(rec, "e2e.%s.visible" % tag, "lab-intake", browser,
                                     "%s/twin.html?run=%s&as_of=%s&view=customers&panel=alarm" % (base, run, AT),
                                     (want["lots"], want["customers"])):
                            e2e.append((time.perf_counter() - t0) * 1000)
                        da, _ = srv.timed_post(base, "advance", {"run": run, "as_of": ADVANCE_TO})
                        advance.append(da * 1000)
                    rec.timing("intake.%s.email_to_list_ms" % tag, "lab-intake", intake, "ms", 50,
                               label="POST intake of the lab e-mail: alarm, case, scope, trace, holds")
                    rec.timing("e2e.%s.email_to_visible_ms" % tag, "lab-intake", e2e, "ms", 100,
                               label="lab e-mail sent until its lots and customers are visible on a fresh page")
                    rec.timing("advance.%s.five_minutes_ms" % tag, "engine", advance, "ms", 50,
                               label="POST advance by 5 minutes with the case open")
                rec.timing("runs.create_ms", "runs", creates, "ms", 50, label="POST runs: a fresh private copy")
                rec.check("runs.create_never_refused", "runs", not refused, refused)

                log("correctness on %s" % ", ".join(keep.values()))
                found = correctness(rec, demo, base, keep)

                addresses = page_paths(keep)
                block = map_mode != "online"
                for name, (path, tag, feature, pkey) in addresses.items():
                    want = expected_far(found[tag]) if tag else None
                    drawn = "ground=drawn" in path
                    log("page %s: %d + %d loads" % ((name,) + prot[pkey]))
                    got = [safe_open(rec, "page.%s.visible" % name, feature, browser, base + path,
                                     (want["lots"], want["customers"]) if want else None, block, not drawn)
                           for _ in range(sum(prot[pkey]))][prot[pkey][0]:]
                    got = [g for g in got if g]
                    if not got:
                        continue
                    for what in ("dom", "ready", "visible"):
                        rec.timing("page.%s.%s_ms" % (name, what), feature, [g[what] * 1000 for g in got], "ms", 100)
                    if not drawn:
                        maps = [g["map"] * 1000 for g in got if g["map"] is not None]
                        rec.check("page.%s.map_ground" % name, "page-map", len(maps) == len(got),
                                  "%d of %d loads drew no map ground within 20 s" % (len(got) - len(maps), len(got)))
                        if maps:
                            rec.timing("page.%s.map_ms" % name, "page-map", maps, "ms", 100,
                                       label="load until the map ground is drawn")
                    last = got[-1]
                    rec.timing("page.%s.api_reads" % name, feature, [len(last["reads"])], "reads", 2, kind="size")
                    rec.check("page.%s.no_console_error" % name, feature, not any(g["errors"] for g in got),
                              sorted({e for g in got for e in g["errors"]})[:5])
                    if want:
                        rec.check("page.%s.figures_as_server" % name, feature, last["far"] and all(
                            last["far"].get(k) == v for k, v in want.items()), {"page": last["far"], "server": want})
                    pages[name] = feature
                    reads_by_page[name] = sorted(set(last["reads"]))
                helper_page(rec, browser, base, keep["A"], prot["paths"], log)
            finally:
                browser.close()

        log("reads over HTTP: %d + %d each" % prot["reads"])
        unique = {}
        for name, paths in reads_by_page.items():
            for path in paths:
                unique.setdefault(path, name)
        sums = {name: 0.0 for name in reads_by_page}
        for path, first_page in sorted(unique.items()):
            ep, query, key = read_key(path)
            samples, size = [], 0
            for i in range(sum(prot["reads"])):
                dt, size = srv.get_raw(base, path)
                if i >= prot["reads"][0]:
                    samples.append(dt * 1000)
            m = rec.timing("read.http.%s" % key, feats.get(ep, core.NO_FEATURE), samples, "ms", HTTP_FLOOR_MS, label=query[:200])
            rec.timing("read.bytes.%s" % key, feats.get(ep, core.NO_FEATURE), [size], "bytes", 1024, kind="size")
            for name, paths in reads_by_page.items():
                if path in paths:
                    sums[name] += m["median"]
        for name, total in sums.items():
            rec.timing("read.http.page_%s.sum_of_medians_ms" % name, pages[name], [total], "ms", 50,
                       label="sum of the medians of every read this page makes")
    finally:
        srv_obj.stop()

    log("reads in process")
    reads_file = raw / "reads.json"
    reads_file.write_text(json.dumps(sorted(unique)), encoding="utf-8")
    out_file = raw / "inproc.json"
    done = subprocess.run([sys.executable, "-B", str(INPROC), "--runs", str(runs_dir), "--data", str(data),
                           "--reads", str(reads_file), "--warm", str(prot["reads"][0]), "--n", str(prot["reads"][1]),
                           "--out", str(out_file)], cwd=str(core.ROOT), capture_output=True, text=True, timeout=3600)
    if done.returncode != 0:
        rec.check("read.inproc.ran", core.NO_FEATURE, False, done.stderr[-500:])
    else:
        for path, item in json.loads(out_file.read_text(encoding="utf-8")).items():
            ep, query, key = read_key(path)
            if item.get("error"):
                rec.raw.setdefault("read.inproc.not_answered", []).append("%s: %s" % (path, item["error"][:200]))
                continue
            rec.timing("read.inproc.%s" % key, feats.get(ep, core.NO_FEATURE), item["answer_ms"], "ms", 2,
                       label=query[:200])
            rec.timing("read.encode.%s" % key, feats.get(ep, core.NO_FEATURE), item["encode_ms"], "ms", 2)
    return dict(SERIES), {k: list(v) for k, v in prot.items()}
