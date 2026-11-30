"""Shared by the page check scripts in this folder (tests/twin/page).

Every location comes from tests/twin/_support.py; the twin server's port is TWIN_TEST_PORT.
Everything written goes under tests/_out/page/ (screenshots, evidence, logs, and the runs the
checks create: the server a script starts keeps its runs in tests/_out/page/runs).

Two plain file servers stand in for "an address with no records server":
TWIN_TEST_PORT+1 over frontend/ (the twin page without its API) and TWIN_TEST_PORT+2 over deck/
(the frozen simulator, for comparison views). The scripts start and stop them themselves.
"""
import atexit
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402
import browser_gl  # noqa: E402

# The cards hold characters outside the Windows code page: never let a print stop a check.
for _stream in (sys.stdout, sys.stderr):
    _stream.reconfigure(errors="backslashreplace")

ROOT = _support.ROOT
OUT = _support.out("page")
# The runs the checks create. Each lane group (pages1 to pages6, pagew1) keeps its own (TWIN_PAGE_RUNS), so that it can run beside group page.
RUNS = Path(os.environ.get("TWIN_PAGE_RUNS") or OUT / "runs")
PORT = _support.PORT
BASE = _support.BASE                      # http://127.0.0.1:<port>
PAGE = BASE + "/twin.html"
HISTORY = _support.paths.HISTORY          # the published history, opened read only
FRONTEND_PORT = PORT + 1
DECK_PORT = PORT + 2
NO_SERVER_PAGE = "http://127.0.0.1:%d/twin.html" % FRONTEND_PORT
SIMULATOR = "http://127.0.0.1:%d/plant-on-map.html" % DECK_PORT
# #97: the frozen simulator is not served by the twin server, so TWIN_PLAIN_MAP does not reach it; plain_map(page)
# answers its map style request with the same one-layer local style.
PLAIN_STYLE = ROOT / "frontend" / "data" / "map-plain-style.json"
CHROMIUM = browser_gl.CHROMIUM               # SwiftShader, or the GPU with TWIN_TEST_GPU=1 (#282)
EMAIL = "Sample: %s\nResult: detected\nReport: Synthetic lab report for the page checks."


def up(port):
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def plain_map(page):
    page.route("**/tiles.openfreemap.org/**",
               lambda route: route.fulfill(status=200, content_type="application/json", path=str(PLAIN_STYLE)))


def _wait(port, process, seconds=60):
    for _ in range(seconds * 4):
        if up(port):
            return True
        if process.poll() is not None:
            break
        time.sleep(0.25)
    raise SystemExit("No server came up on port %d" % port)


def start_server():
    """The twin server on PORT with its runs under tests/_out/page/runs, unless one already answers
    there (the group starts it once for all scripts). Returns the process to stop, or None."""
    if up(PORT):
        return None
    RUNS.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, TWIN_RUNS=str(RUNS))
    log = (OUT / "server.log").open("a", encoding="utf-8")
    process = subprocess.Popen([sys.executable, "-B", str(_support.SERVER_SCRIPT), "--port", str(PORT)],
                               cwd=str(ROOT), env=env, stdout=log, stderr=subprocess.STDOUT)
    _wait(PORT, process)
    return process


def start_files(port, folder):
    """A plain file server (no API) over one folder. Returns the process to stop."""
    if up(port):
        raise SystemExit("Port %d is already in use (needed for a plain file server)" % port)
    process = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1",
                                "--directory", str(folder)], cwd=str(ROOT),
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    _wait(port, process)
    return process


def stop(process):
    if process and process.poll() is None:
        process.terminate()
        process.wait(30)


def server_for_this_script():
    """Start the twin server when none answers, and stop it when the script ends, however it ends."""
    atexit.register(stop, start_server())


def files_for_this_script(port, folder):
    atexit.register(stop, start_files(port, folder))


def get(path):
    with urllib.request.urlopen(BASE + path, timeout=120) as r:
        return json.loads(r.read())


def post(endpoint, body):
    req = urllib.request.Request(BASE + "/api/" + endpoint, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=900) as r:
        return json.loads(r.read())["data"]


def fresh_run(prefix, as_of, sample=None):
    """A new run at as_of on the server in use, with the lab e-mail of one sample taken in when given.
    The name carries the time, so a script never meets an older run."""
    name = "%s-%s" % (prefix, time.strftime("%m%d-%H%M%S"))
    post("runs", {"run": name, "as_of": as_of})
    intake = post("intake", {"run": name, "as_of": as_of, "email": EMAIL % sample}) if sample else None
    return name, intake


# ---- The new layout (flag layout=b, TWIN.ly.on): helpers that work the same way on both layouts ----
# TWIN_LAYOUT: "" = the page's own default, "b" = force the new layout, "0" = force today's.
LAYOUT = os.environ.get("TWIN_LAYOUT", "")


def drawn(url):
    """The address with plant=2d: these checks look at the DRAWN dairy, and since 25 Nov 2026 the page shows the 3D plant
    model in the dairy box by default (77-plant-in-map.js). Unchanged when the address already has a plant= parameter
    (the checks of the model itself say plant=3d, or plant= with no value for the page's own default)."""
    base, hash_, frag = url.partition("#")
    if any(part.split("=")[0] == "plant" for part in base.partition("?")[2].split("&")):
        return url
    return base + ("&" if "?" in base else "?") + "plant=2d" + (hash_ + frag if hash_ else "")


def with_layout(url):
    """The address with the layout parameter of the switch (layout=b or layout=0); unchanged when the switch
    is empty or the address already has a layout= parameter. A #fragment stays at the end."""
    url = drawn(url)
    value = {"b": "b", "0": "0"}.get(LAYOUT)
    if value is None:
        return url
    base, hash_, frag = url.partition("#")
    query = base.partition("?")[2]
    if any(part.split("=")[0] == "layout" for part in query.split("&")):
        return url
    base += ("&" if "?" in base else "?") + "layout=" + value
    return base + (hash_ + frag if hash_ else "")


def layout_on(page):
    """Ask the page itself whether the new layout is on."""
    return bool(page.evaluate("() => !!(window.TWIN && TWIN.ly && TWIN.ly.on)"))


def _shown(page, selector):
    return bool(page.evaluate(
        "s => {const e = document.querySelector(s); if (!e) return false; const r = e.getBoundingClientRect();"
        " const c = getComputedStyle(e); return r.width > 0 && r.height > 0 && c.visibility !== 'hidden' && c.display !== 'none'}",
        selector))


def jump(page, when):
    """Go to a date and hour as a person does: open the clock's box on the new layout, fill the
    date field, press Go, and return when the page has read the records at that time."""
    if layout_on(page) and not _shown(page, "#twin-jump"):
        page.click("#ly-clock")
        page.wait_for_function("() => document.querySelector('#ly-clock').getAttribute('aria-expanded') === 'true'", timeout=5000)
    if not _shown(page, "#twin-jump"):
        raise AssertionError("jump: the date field #twin-jump is not visible (layout %s)" % ("b" if layout_on(page) else "today's"))
    page.fill("#twin-jump", when)
    page.click("#twin-go")
    page.wait_for_function("at => window.TWIN && TWIN.ready && !TWIN.busy && !TWIN.error && TWIN.as_of === at",
                           arg=when, timeout=150000)
    page.wait_for_timeout(150)


def _open_more(page, selector):
    """Open the menu More when the element is hidden. Returns True when this call opened it."""
    if not layout_on(page) or _shown(page, selector):
        return False
    if not _shown(page, "#ly-morebox"):
        page.click("#ly-more")
        page.wait_for_selector("#ly-morebox", state="visible", timeout=5000)
        return True
    return False


def more(page, selector):
    """Click a control that sits in the top rows today and inside the menu More on the new layout."""
    _open_more(page, selector)
    page.click(selector)


def more_text(page, selector):
    """The text of a control (or status) that may sit inside the menu More, without clicking it;
    the menu is closed again with Escape when this call opened it."""
    opened = _open_more(page, selector)
    text = page.evaluate("s => {const e = document.querySelector(s); return e ? (e.innerText || e.textContent || '') : ''}", selector)
    if opened:
        page.keyboard.press("Escape")
        if _shown(page, "#ly-morebox"):
            page.click("#ly-more")
    return text.strip()


_TABS = {"found": "alarm", "far": "alarm", "waits": "alarm", "notices": "not", "ask": "ask", "lot": "lot"}
_STRIP = {"found": "#ly-tile-found", "far": "#ly-tile-far", "waits": "#ly-tile-waits",
          "notices": "#ly-b-notices", "ask": "#ly-b-ask", "lot": "#simfolb"}


def sheet(page, name):
    """Open one part of the panel and return the drawer's locator. New layout: click the tile or small
    button (the call TWIN.ly.open(name) when the strip is not there). Today's layout: the drawer's tab
    (found, far, waits: The alarm; notices: The notice; ask: Ask; lot: Follow a lot)."""
    if name not in _TABS:
        raise ValueError("sheet: unknown name %r" % name)
    drawer = page.locator("#simdrawer")
    if layout_on(page):
        if page.evaluate("n => document.querySelector('#simdrawer').getAttribute('data-ly-sheet') === n", name):
            return drawer
        if _shown(page, _STRIP[name]):
            page.click(_STRIP[name])
        else:
            page.evaluate("n => TWIN.ly.open(n)", name)
        page.wait_for_function("n => document.querySelector('#simdrawer').getAttribute('data-ly-sheet') === n", arg=name, timeout=10000)
        return drawer
    tab = _TABS[name]
    if not page.evaluate("document.getElementById('simdrawer').classList.contains('on')"):
        page.click("#simfolb" if tab == "lot" else "#simalmb")
        page.wait_for_function("document.getElementById('simdrawer').classList.contains('on')", timeout=10000)
    button = page.locator('#simdrawer .simtabs [data-tab="%s"]' % tab)
    if "sel" not in (button.get_attribute("class") or "").split():
        button.click()
    page.wait_for_function("t => document.querySelector('#simdrawer .simtabs [data-tab=\"' + t + '\"]').classList.contains('sel')", arg=tab, timeout=10000)
    return drawer
