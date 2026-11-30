"""Page snapshot: what the twin page shows and loads in 16 states, so that a change meant to keep the page
as it is (moving its code into several files) can be checked against a record made before it.

    python -B tests/twin/_tools/page_snapshot.py record  --port 8828 [--out DIR]
    python -B tests/twin/_tools/page_snapshot.py compare --port 8828 [--out DIR] [--now DIR] [--no-record]
    options of both: --delay-scripts  same-origin scripts answered late, the later ones first (80 ms steps)
                     --coverage       Chromium function coverage (DevTools Protocol) per state, in DIR/coverage/
    --no-record: compare the record already in --now with --out, without opening the page again.

The tool starts its own twin server on --port (default TWIN_TEST_PORT) with a fresh runs folder, makes
alarm A (S-26-1159) and alarm C (S-26-1164) at 2026-11-03T15:00 as tests/twin/demo/demo_path_check.py does
(runs snap-A and snap-C), then opens each state in a fresh Chromium (its own browser) at 1600 x 900:
  history-<view>   the history at 2026-11-02T09:00 in the six views (whole, farms, cheese, halls, cold, customers)
  A-alarm          alarm A, panel=alarm, as the address opens it
  A-<tab>          alarm A, then each part of the sheet: found, far, waits, notices, ask
  A-lot            alarm A, following the lot L263053A (lot=)
  C-alarm          alarm C, panel=alarm
  A-layout0        alarm A, panel=alarm, the old layout (layout=0)
  A-drawn          alarm A, panel=alarm, ground=drawn (the drawn chain, no map libraries)
The map ground is on in every other state: the tool's twin server gives the page the one-layer local style
frontend/data/map-plain-style.json (TWIN_PLAIN_MAP, set by _support; no source, no glyphs, no sprite), so MapLibre
and deck.gl run with no internet; a request to any other host is a problem of the state.

Barriers before capture: TWIN.ready && !TWIN.busy && !TWIN.error && TWIN.as_of as asked; body[data-ground]
is "map" (or "drawn" for A-drawn); the sheet asked is open; then the capture is taken again every 0.4 s
until three in a row are equal with no /api/ request in flight (20 s at most, else the state fails).
The order is fixed: every /api/ request is held until body[data-ground] is set, so the records are always
applied after the map ground is attached (when the reads came first, the customers' markers were made in
another order and some cards were placed from a passing camera).

Captured per state (DIR/<state>.json, a screenshot DIR/<state>.png that is not compared):
  - dom: the normalized DOM of the top row (#simctl), the strip (#ly-strip), the stage (#stage, without the
    sheet) and the sheet (#simdrawer): one line per element (tag, attributes sorted, form values) or text;
  - head: the order of the <link>, <style> and <script> elements of document.head after load (the MapLibre
    stylesheet is appended when the map starts, before #g1-css and #ly-css), each style's length and hash;
  - body: the attributes of <body> (classes, data-ground, data-twin-state);
  - sentinels: the computed style of a few elements styled by each style block;
  - model: the public model, every key of window.TWIN (functions left out) and TWIN.ly (its own values and
    TWIN.ly.model()); long values as their length and SHA-256;
  - api: every request to /api/... (method, path and query), sorted;
  - checked, not compared with the record: no console error and no page error; the static files asked
    (same origin, not /api) are exactly those of page_assets.json beside this file (map_ground only when the
    map ground is on), each answered 2xx with the content type listed; no other host than the tiles' one.
compare records the page again (into --now) and prints, per state, PASS or the first differences; it exits 1
when a state differs or the new record has a problem above. record exits 1 on such a problem too.

Left out because they change from one load to the next on the same tree (found by recording twice):
  - TWIN.applyMs (how long the last read took to apply) and the field runs of TWIN.w1cards (how many times
    the customers' cards were placed);
  - in the old chain drawing svg#map, hidden under the simulator, the moving dots (#dots: their count is kept)
    and the transform of its trucks and their labels (#trk<n>, #tl<n>);
  - in the drawing's svg#simmap and label layer #simlay while hidden under the map ground (inline opacity 0),
    the page updates their camera only now and then: what follows from it is left out (view box, transform,
    x/y/size attributes, position in the style, the classes simL1-3, simtiny, cull and simcn, the elements
    not displayed); the elements, ids, text, roles and pointer-events are kept;
  - in A-layout0 only, the placement numbers of the customers' cards (their shift, the lead lines' ends, the
    colour key's left and top, the classes geooff and w1off on the map's labels, TWIN.w1cards.rects): the old
    layout places them from where its previous placement left them. Which cards are marked, placed or listed,
    the lead lines and the colour key are kept;
  - class names are compared sorted (their order follows the order of the calls that added them), and so
    are the keys of the model's objects (filled as the page's reads come back).
Two settings of the run itself: the page's 5 s fall-back to the drawn chain is lengthened to 60 s (on a busy
machine the map libraries can take longer to parse), and each state has a browser of its own.
Standard library and Playwright only.
"""
import argparse
import asyncio
import difflib
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
import urllib.parse
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402
import browser_gl  # noqa: E402

for _stream in (sys.stdout, sys.stderr):
    _stream.reconfigure(errors="backslashreplace")

HERE = Path(__file__).resolve().parent
ASSETS = HERE / "page_assets.json"
OUT = _support.OUT_ROOT / "page-snapshot"
AT = "2026-11-03T15:00"
HISTORY_AT = "2026-11-02T09:00"
ALARMS = {"A": "S-26-1159", "C": "S-26-1164"}
EMAIL = "Sample: %s\nResult: detected\nReport: Synthetic lab report: Listeria monocytogenes detected."
VIEWS = ["whole", "farms", "cheese", "halls", "cold", "customers"]
TABS = ["found", "far", "waits", "notices", "ask"]
STRIP = {"found": "#ly-tile-found", "far": "#ly-tile-far", "waits": "#ly-tile-waits",
         "notices": "#ly-b-notices", "ask": "#ly-b-ask"}
CHROMIUM = browser_gl.CHROMIUM               # SwiftShader, or the GPU with TWIN_TEST_GPU=1 (#282)
EXCLUDED_MODEL_KEYS = {"TWIN.applyMs"}
EXCLUDED_MODEL_FIELDS = {"TWIN.w1cards": {"runs"}}
# The old layout places the customers' cards on the map from where its previous placement left them: in these
# states the placement numbers (the cards' shift, the lead lines' ends, TWIN.w1cards.rects) are not compared;
# which cards are marked, placed or listed, the lead lines and the colour key are.
PLACEMENT_FREE = {"A-layout0"}
PLACEMENT_FIELDS = {"TWIN.w1cards": {"rects"}}
# Installed before the page's scripts:
#  - the page falls back to the drawn chain when the map is not up within 5 s; on a busy machine that can happen
#    while the libraries are parsed. Only that timer (5000 ms, set in the same call that adds MapLibre's
#    stylesheet to the head) is lengthened, to 60 s;
#  - __snapGround(value) is called when body[data-ground] is set: the tool holds every /api/ request until then,
#    so that the records are always applied after the map ground is attached (see after_ground).
INIT = r"""(() => {
 let mapLoading = false, ground = null;
 const setT = window.setTimeout;
 window.setTimeout = function (fn, ms, ...rest) {
  if (Number(ms) === 5000 && mapLoading) ms = 60000;
  return setT.call(window, fn, ms, ...rest);
 };
 const append = Node.prototype.appendChild;
 Node.prototype.appendChild = function (node) {
  if (node && node.tagName === 'LINK' && /maplibre-gl[^/]*\.css/.test(node.getAttribute('href') || '')) {
   mapLoading = true; queueMicrotask(() => { mapLoading = false });
  }
  return append.call(this, node);
 };
 new MutationObserver(() => {
  const g = document.body && document.body.getAttribute('data-ground');
  if (g && g !== ground) { ground = g; if (window.__snapGround) window.__snapGround(g) }
 }).observe(document, {subtree: true, attributes: true, attributeFilter: ['data-ground']});
})();"""
LONG = 4000          # a model value longer than this is kept as its length and SHA-256
DELAY_STEP = 0.08    # seconds, --delay-scripts


def states():
    alarm = "run=snap-%s&as_of=" + AT + "&view=customers"
    out = [("history-" + v, "as_of=%s&view=%s" % (HISTORY_AT, v), HISTORY_AT, None, "map") for v in VIEWS]
    out.append(("A-alarm", alarm % "A" + "&panel=alarm", AT, None, "map"))
    out += [("A-" + t, alarm % "A" + "&panel=alarm", AT, t, "map") for t in TABS]
    out.append(("A-lot", alarm % "A" + "&lot=L263053A", AT, None, "map"))
    out.append(("C-alarm", alarm % "C" + "&panel=alarm", AT, None, "map"))
    out.append(("A-layout0", alarm % "A" + "&panel=alarm&layout=0", AT, None, "map"))
    out.append(("A-drawn", alarm % "A" + "&panel=alarm&ground=drawn", AT, None, "drawn"))
    return out


# One evaluate: everything compared, as plain JSON.
CAPTURE = r"""(placementFree) => {
 const REGIONS = [['top', '#simctl'], ['strip', '#ly-strip'], ['stage', '#stage'], ['sheet', '#simdrawer']];
 const SENTINELS = ['body', '#simctl', '#ly-strip', '#ly-clock', '#stage', '#simdrawer', '#geomap', '#geokey',
   '.geolb.geoplace>div', '.geotag', '.maplibregl-map', '.maplibregl-ctrl-bottom-right', '.maplibregl-ctrl-attrib',
   '.maplibregl-marker', '#mibox', '.micard', '.g1-inbox', '.s2c', '#twin-tools', '#ly-b-ask'];
 const PROPS = ['display', 'position', 'visibility', 'z-index', 'color', 'background-color', 'font-family', 'font-size',
   'font-weight', 'line-height', 'border-left', 'border-radius', 'padding', 'margin', 'opacity', 'transform',
   'backdrop-filter', 'box-shadow', 'transition', 'grid-template-columns', 'pointer-events'];
 function hash(s) { let h = 0x811c9dc5; for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 0x01000193) >>> 0 } return h.toString(16) }
 // Inside a drawing layer hidden under the map ground (inline opacity 0) the page updates the camera only now and
 // then: what follows from the camera is left out, the rest (elements, ids, text, roles, pointer-events) is kept.
 const CAMERA_ATTRS = new Set(['viewBox', 'transform', 'x', 'y', 'x1', 'x2', 'y1', 'y2', 'cx', 'cy', 'width', 'height']);
 const CAMERA_CLASSES = /^(simL\d|simtiny|cull|simcn)$/;
 const CAMERA_STYLE = /^(transform|translate|left|top|width|height|font-size)$/;
 function cleanStyle(v, drop) { return v.split(';').map(s => s.trim()).filter(s => s && !drop.test(s.split(':')[0].trim())).join('; ') }
 function lines(root, skip) {
  const out = [];
  (function walk(n, pad, hidden) {
   if (n.nodeType === 3) { const t = n.nodeValue.replace(/\s+/g, ' ').trim(); if (t) out.push(pad + JSON.stringify(t)); return }
   if (n.nodeType !== 1) return;
   const tag = n.tagName.toLowerCase();
   if (skip && n !== root && n.matches(skip)) { out.push(pad + '<' + tag + ' id=' + JSON.stringify(n.id) + '> (captured on its own)'); return }
   if (n.id === 'dots') { out.push(pad + '<g id="dots"> (' + n.childElementCount + ' moving dots, positions not compared)'); return }
   const layer = (n.id === 'simmap' || n.id === 'simlay') && n.style.opacity === '0';
   if (hidden && !layer && n.style && n.style.display === 'none') return;
   const inner = hidden && !layer;
   const moving = /^(trk|tl)\d+$/.test(n.id) && n.closest('svg#map');
   const placed = placementFree && (n.closest('#w1lead') || n.id === 'geokey' || (n.parentElement && n.parentElement.matches('#geomap .w1c')));
   const offOn = placementFree && n.matches('#geomap .geolb');
   const attrs = Array.from(n.attributes)
     .filter(a => !(moving && a.name === 'transform') && !(inner && CAMERA_ATTRS.has(a.name)) && !(layer && a.name === 'viewBox')
                  && !(placed && /^(x1|x2|y1|y2)$/.test(a.name)))
     .map(a => {
      let v = a.value;
      if (a.name === 'class') v = v.split(/\s+/).filter(c => c && !((hidden || layer) && CAMERA_CLASSES.test(c)) && !(offOn && /^(geooff|w1off)$/.test(c))).sort().join(' ');
      else if (a.name === 'style' && inner) v = cleanStyle(v, CAMERA_STYLE);
      else if (a.name === 'style' && placed) v = cleanStyle(v, /^(translate|left|top)$/);
      return a.name + '=' + JSON.stringify(v);
     }).sort();
   if ('value' in n && /^(input|select|textarea)$/.test(tag)) attrs.push('.value=' + JSON.stringify(n.value));
   if ('checked' in n && tag === 'input') attrs.push('.checked=' + n.checked);
   out.push(pad + '<' + tag + (attrs.length ? ' ' + attrs.join(' ') : '') + '>');
   for (const c of n.childNodes) walk(c, pad + ' ', hidden || layer);
  })(root, '', false);
  return out;
 }
 const dom = {};
 for (const [name, sel] of REGIONS) { const e = document.querySelector(sel); dom[name] = e ? lines(e, name === 'stage' ? '#simdrawer' : null) : null }
 const head = Array.from(document.head.children).filter(e => /^(LINK|STYLE|SCRIPT)$/.test(e.tagName)).map(e => {
  const s = e.tagName.toLowerCase() + (e.id ? '#' + e.id : '');
  if (e.tagName === 'STYLE') return s + ' (' + e.textContent.length + ' chars, ' + hash(e.textContent) + ')';
  return s + ' ' + (e.getAttribute('href') || e.getAttribute('src') || '(inline ' + hash(e.textContent) + ')');
 });
 const sentinels = {};
 for (const sel of SENTINELS) {
  const e = document.querySelector(sel);
  if (!e) { sentinels[sel] = null; continue }
  const cs = getComputedStyle(e), o = {};
  for (const p of PROPS) o[p] = cs.getPropertyValue(p);
  sentinels[sel] = o;
 }
 const body = {};
 for (const a of document.body.attributes) body[a.name] = a.value;
 function json(v) {
  const seen = new WeakSet();
  try {
   return JSON.stringify(v, function (k, x) {
    if (typeof x === 'function') return undefined;
    if (x instanceof Node) return '<' + x.nodeName + (x.id ? '#' + x.id : '') + '>';
    if (x instanceof Map) return Array.from(x.entries());
    if (x instanceof Set) return Array.from(x.values());
    if (x && typeof x === 'object') {
     if (seen.has(x)) return '<seen>';
     seen.add(x);
     if (!Array.isArray(x)) { const o = {}; for (const key of Object.keys(x).sort()) o[key] = x[key]; return o }
    }
    return x;
   });
  } catch (e) { return 'unserializable: ' + e.message }
 }
 const T = window.TWIN || {}, model = {};
 for (const k of Object.keys(T).sort()) if (k !== 'ly' && typeof T[k] !== 'function') model['TWIN.' + k] = json(T[k]);
 const ly = T.ly || {};
 for (const k of Object.keys(ly).sort()) if (typeof ly[k] !== 'function') model['TWIN.ly.' + k] = json(ly[k]);
 try { model['TWIN.ly.model()'] = typeof ly.model === 'function' ? json(ly.model()) : null } catch (e) { model['TWIN.ly.model()'] = 'throws: ' + e.message }
 return {dom, head, body, sentinels, model};
}"""

READY = "at => window.TWIN && TWIN.ready && !TWIN.busy && !TWIN.error && TWIN.as_of === at"


def listening(port):
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def start_server(port, runs):
    if listening(port):
        raise SystemExit("Port %d is already in use; give another with --port." % port)
    shutil.rmtree(runs, ignore_errors=True)
    runs.mkdir(parents=True)
    log = (runs.parent / ("server-%d.log" % port)).open("w", encoding="utf-8")
    process = subprocess.Popen([sys.executable, "-B", str(_support.SERVER_SCRIPT), "--port", str(port)],
                               cwd=str(_support.ROOT), env=dict(os.environ, TWIN_RUNS=str(runs)),
                               stdout=log, stderr=subprocess.STDOUT)
    for _ in range(240):
        if listening(port):
            return process
        if process.poll() is not None:
            break
        time.sleep(0.25)
    raise SystemExit("The twin server did not come up on port %d" % port)


def post(base, endpoint, body):
    req = urllib.request.Request(base + "/api/" + endpoint, data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.loads(r.read())["data"]


def make_runs(base):
    for tag, sample in ALARMS.items():
        post(base, "runs", {"run": "snap-" + tag, "as_of": AT})
        intake = post(base, "intake", {"run": "snap-" + tag, "as_of": AT, "email": EMAIL % sample})
        if intake.get("classification") != "alarm" or not intake.get("cases"):
            raise SystemExit("alarm %s: the lab e-mail was not taken in as an alarm (%s)" % (tag, intake.get("classification")))


def expected_assets(ground):
    spec = json.loads(ASSETS.read_text(encoding="utf-8"))
    return spec["page"] + (spec["map_ground"] if ground == "map" else [])


def script_delays():
    spec = json.loads(ASSETS.read_text(encoding="utf-8"))
    scripts = [a["path"] for a in spec["page"] + spec["map_ground"] if a["path"].endswith(".js")]
    return {p: (len(scripts) - i) * DELAY_STEP for i, p in enumerate(scripts)}


def short(model, placement_free=False):
    out = {}
    for key, value in model.items():
        if key in EXCLUDED_MODEL_KEYS:
            continue
        drop = EXCLUDED_MODEL_FIELDS.get(key, set()) | (PLACEMENT_FIELDS.get(key, set()) if placement_free else set())
        if drop and value and value.startswith("{"):
            parsed = json.loads(value)
            value = json.dumps({k: v for k, v in parsed.items() if k not in drop}, sort_keys=True)
        if value is not None and len(value) > LONG:
            value = "%d chars, sha256 %s" % (len(value), hashlib.sha256(value.encode("utf-8")).hexdigest())
        out[key] = value
    return out


async def capture_state(browser, base, state, args, folder):
    name, query, at, tab, ground = state[:5]
    context = await browser.new_context(viewport={"width": 1600, "height": 900})
    await context.add_init_script(INIT)
    page = await context.new_page()
    errors, warnings, api, static, foreign = [], [], [], {}, set()
    inflight = set()
    grounded = asyncio.Event()
    page.on("pageerror", lambda e: errors.append("pageerror " + str(e)))
    page.on("console", lambda m: errors.append("console.error " + m.text) if m.type == "error" else
            warnings.append(m.text) if "Map ground off" in m.text else None)

    def on_request(req):
        url = urllib.parse.urlsplit(req.url)
        if req.url.startswith(base + "/api/"):
            api.append(req.method + " " + url.path + ("?" + url.query if url.query else ""))
            inflight.add(req)
        elif req.url.startswith(base + "/"):
            static.setdefault(url.path, {"status": None, "type": None})
        elif url.scheme in ("http", "https"):
            foreign.add(url.hostname)

    async def on_response(resp):
        url = urllib.parse.urlsplit(resp.url)
        if resp.url.startswith(base + "/") and not resp.url.startswith(base + "/api/"):
            static[url.path] = {"status": resp.status, "type": (resp.headers.get("content-type") or "").split(";")[0].strip()}

    def on_failed(req):
        inflight.discard(req)
        errors.append("request failed " + req.url + " " + str(req.failure))

    page.on("request", on_request)
    page.on("response", on_response)
    page.on("requestfinished", lambda req: inflight.discard(req))
    page.on("requestfailed", on_failed)
    await page.expose_binding("__snapGround", lambda source, value: grounded.set())

    async def after_ground(route):   # READS_AFTER_GROUND
        try:
            await asyncio.wait_for(grounded.wait(), 90)
        except asyncio.TimeoutError:
            pass
        await route.continue_()
    await page.route(base + "/api/**", after_ground)
    if args.delay_scripts:
        delays = script_delays()

        async def late(route):
            await asyncio.sleep(delays.get(urllib.parse.urlsplit(route.request.url).path, 0))
            await route.continue_()
        await page.route(base + "/**/*.js", late)
    cdp = None
    if args.coverage:
        cdp = await context.new_cdp_session(page)
        await cdp.send("Profiler.enable")
        await cdp.send("Profiler.startPreciseCoverage", {"callCount": True, "detailed": False})
    start = time.monotonic()
    phases = {}
    problems, got = [], None
    try:
        await page.goto(base + "/twin.html?" + query, timeout=60000)
        phases["loaded"] = round(time.monotonic() - start, 1)
        await page.wait_for_function(READY, arg=at, timeout=180000)
        phases["ready"] = round(time.monotonic() - start, 1)
        await page.wait_for_function("() => !!document.body.dataset.ground", timeout=60000)
        found = await page.evaluate("() => document.body.dataset.ground")
        if found != ground:
            raise RuntimeError("body[data-ground] is %r, want %r%s" % (found, ground, "".join("; " + w for w in warnings)))
        phases["ground"] = round(time.monotonic() - start, 1)
        if tab:
            if await page.evaluate("t => document.querySelector('#simdrawer').getAttribute('data-ly-sheet') !== t", tab):
                if await page.is_visible(STRIP[tab]):
                    await page.click(STRIP[tab])
                else:
                    await page.evaluate("t => TWIN.ly.open(t)", tab)
            await page.wait_for_function("t => document.querySelector('#simdrawer').getAttribute('data-ly-sheet') === t",
                                         arg=tab, timeout=10000)
            await page.wait_for_function(READY, arg=at, timeout=180000)
            phases["sheet"] = round(time.monotonic() - start, 1)
        last, same = None, 0
        for _ in range(50):
            await page.wait_for_timeout(400)
            got = await page.evaluate(CAPTURE, name in PLACEMENT_FREE)
            got["model"] = short(got["model"], name in PLACEMENT_FREE)
            same = same + 1 if got == last and not inflight else 0
            if same == 2:
                break
            last = got
        else:
            problems.append("the page did not come to rest within 20 s (never three equal captures in a row with no read in flight)")
        phases["rest"] = round(time.monotonic() - start, 1)
    except Exception as e:   # a barrier not met: say which, keep what there is
        problems.append("barrier: %s" % str(e).splitlines()[0])
        got = got or {}
    seconds = time.monotonic() - start
    problems += errors
    api, static = list(api), dict(static)
    try:
        await page.screenshot(path=str(folder / (name + ".png")), timeout=15000)
    except Exception as e:   # the screenshot is for a person; it is not compared
        phases["screenshot"] = "not taken: " + str(e).splitlines()[0]
    if cdp:
        cov = await cdp.send("Profiler.takePreciseCoverage")
        kept = [{"url": s["url"], "functions": [{"name": f["functionName"], "ranges": [[r["startOffset"], r["endOffset"], r["count"]] for r in f["ranges"]]}
                                                 for f in s["functions"]]}
                for s in cov["result"] if s["url"].startswith(base + "/")]
        (folder / "coverage").mkdir(exist_ok=True)
        (folder / "coverage" / (name + ".json")).write_text(json.dumps(kept), encoding="utf-8")
    await context.close()
    want = {a["path"]: a["type"] for a in expected_assets(ground)}
    for path in sorted(set(want) - set(static)):
        problems.append("static file not loaded: " + path)
    for path in sorted(set(static) - set(want)):
        problems.append("static file not in page_assets.json: " + path)
    for path in sorted(set(want) & set(static)):
        s = static[path]
        if not (s["status"] and 200 <= s["status"] < 300) or s["type"] != want[path]:
            problems.append("static file %s answered %s %s, want 2xx %s" % (path, s["status"], s["type"], want[path]))
    if foreign:
        problems.append("requests to other hosts: " + ", ".join(sorted(foreign)))
    record = dict(got, state=name, address="/twin.html?" + query, api=sorted(api), static=sorted(static),
                  timing=phases)
    return record, problems, seconds


async def record_all(args, folder):
    from playwright.async_api import async_playwright
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    base = "http://127.0.0.1:%d" % args.port
    began = time.monotonic()
    server = start_server(args.port, OUT / ("runs-%d" % args.port))
    ok, timings = True, {}
    try:
        make_runs(base)
        timings["runs"] = round(time.monotonic() - began, 1)
        print("runs snap-A and snap-C made in %.0f s" % timings["runs"], flush=True)
        async with async_playwright() as p:
            for state in states():
                # A browser of its own for each state: after the old layout's page was closed, the next page of
                # the same browser sometimes waited a minute to load.
                browser = await p.chromium.launch(args=CHROMIUM)
                version = browser.version
                try:
                    rec, problems, seconds = await capture_state(browser, base, state, args, folder)
                finally:
                    await browser.close()
                timings[state[0]] = round(seconds, 1)
                (folder / (state[0] + ".json")).write_text(json.dumps(rec, indent=1, sort_keys=True), encoding="utf-8")
                print("%-5s %-17s %5.1f s%s" % ("ok" if not problems else "FAIL", state[0], seconds,
                                                 "".join("\n      " + x for x in problems[:8])), flush=True)
                ok &= not problems
    finally:
        server.terminate()
        server.wait(30)
        if not _support.port_closed(args.port):
            print("note: the twin server still listens on port %d" % args.port)
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(_support.ROOT), capture_output=True, text=True).stdout.strip()
    meta = {"commit": head, "chromium": version, "delay_scripts": args.delay_scripts, "coverage": args.coverage,
            "states": [s[0] for s in states()], "seconds": timings, "total_seconds": round(time.monotonic() - began, 1),
            "frontend": os.environ.get("TWIN_FRONTEND") or "frontend/", "clean": ok}
    (folder / "meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print("recorded %d states into %s in %.0f s%s" % (len(states()), folder, meta["total_seconds"],
                                                       "" if ok else " (with problems: see above)"))
    return ok


def first_line_differences(old, new, limit=3):
    """The first places where two line lists differ (lines missing, new or changed), with the element they sit in."""
    def parent(i):
        line = old[i] if i < len(old) else ""
        depth = len(line) - len(line.lstrip())
        return next((old[j].strip()[:160] for j in range(min(i, len(old)) - 1, -1, -1)
                     if old[j].lstrip().startswith("<") and len(old[j]) - len(old[j].lstrip()) < depth), "")

    def show(lines):
        return "".join("\n            " + x.strip()[:300] for x in lines[:3]) + ("\n            ..." if len(lines) > 3 else "")

    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        where = "line %d%s" % (i1 + 1, (" in " + parent(i1)) if parent(i1) else "")
        if op == "delete":
            out.append("%s: %d line(s) recorded, missing now:%s" % (where, i2 - i1, show(old[i1:i2])))
        elif op == "insert":
            out.append("%s: %d new line(s) now:%s" % (where, j2 - j1, show(new[j1:j2])))
        else:
            out.append("%s: changed\n          recorded:%s\n          now:%s" % (where, show(old[i1:i2]), show(new[j1:j2])))
        if len(out) >= limit:
            break
    if len(old) != len(new):
        out.append("%d lines recorded, %d now" % (len(old), len(new)))
    return out


def differences(old, new):
    out = []
    if old.get("head") != new.get("head"):
        out += ["head (order of link, style and script): %s" % d for d in first_line_differences(old.get("head") or [], new.get("head") or [])]
    for key in ("body", "sentinels"):
        a, b = old.get(key) or {}, new.get(key) or {}
        for k in sorted(set(a) | set(b)):
            if a.get(k) != b.get(k):
                if key == "sentinels" and isinstance(a.get(k), dict) and isinstance(b.get(k), dict):
                    props = ["%s %s -> %s" % (p, a[k].get(p), b[k].get(p)) for p in sorted(a[k]) if a[k].get(p) != b[k].get(p)]
                    out.append("computed style of %s: %s" % (k, "; ".join(props)))
                else:
                    out.append("%s %s: recorded %s, now %s" % (key, k, str(a.get(k))[:200], str(b.get(k))[:200]))
    for region in ("top", "strip", "stage", "sheet"):
        a, b = (old.get("dom") or {}).get(region), (new.get("dom") or {}).get(region)
        if a != b:
            if a is None or b is None:
                out.append("dom %s: %s recorded, %s now" % (region, "absent" if a is None else "present", "absent" if b is None else "present"))
            else:
                out += ["dom %s: %s" % (region, d) for d in first_line_differences(a, b)]
    a, b = old.get("model") or {}, new.get("model") or {}
    for k in sorted(set(a) | set(b)):
        if a.get(k) != b.get(k):
            out.append("model %s: recorded %s, now %s" % (k, str(a.get(k))[:200], str(b.get(k))[:200]))
    a, b = old.get("api") or [], new.get("api") or []
    if a != b:
        missing = sorted(set(a) - set(b))
        extra = sorted(set(b) - set(a))
        out.append("api requests: %d recorded, %d now; not asked now: %s; new: %s" % (len(a), len(b), missing[:3], extra[:3]))
    return out


def compare(args):
    folder, now = Path(args.out), Path(args.now)
    if not (folder / "meta.json").exists():
        raise SystemExit("No record in %s: run `record` first." % folder)
    clean = json.loads((now / "meta.json").read_text(encoding="utf-8"))["clean"] if args.no_record else asyncio.run(record_all(args, now))
    bad = 0
    print("== compare %s with the record %s" % (now, folder))
    for name in [s[0] for s in states()]:
        old = json.loads((folder / (name + ".json")).read_text(encoding="utf-8"))
        new = json.loads((now / (name + ".json")).read_text(encoding="utf-8"))
        diff = differences(old, new)
        bad += bool(diff)
        print("%s  %s%s" % ("PASS" if not diff else "FAIL", name, "".join("\n      " + d for d in diff[:12])))
    ok = clean and not bad
    print("RESULT %s: %d of %d states as recorded%s" % ("PASS" if ok else "FAIL", len(states()) - bad, len(states()),
                                                         "" if clean else "; the page had problems (see above)"))
    return ok


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", choices=["record", "compare"])
    parser.add_argument("--port", type=int, default=_support.PORT)
    parser.add_argument("--out", default=str(OUT / "record"), help="the record (written by record, read by compare)")
    parser.add_argument("--now", default=str(OUT / "now"), help="compare: where the new record is written")
    parser.add_argument("--delay-scripts", action="store_true")
    parser.add_argument("--coverage", action="store_true")
    parser.add_argument("--no-record", action="store_true", help="compare: compare the record already in --now")
    args = parser.parse_args()
    ok = asyncio.run(record_all(args, Path(args.out))) if args.what == "record" else compare(args)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
