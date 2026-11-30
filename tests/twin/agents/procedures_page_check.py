"""The dairy's procedures on the twin page (plan: docs/plan-incident-supervisor.md, "The layout is picked", "The interface",
wave 2a, tasks 2I and 2J), in a scripted browser. Written from the plan's sentences, not from the page's code.

    python -B tests/twin/agents/procedures_page_check.py --base http://127.0.0.1:8971 [--out tests/_out/procedures-page]
    python -B tests/twin/agents/procedures_page_check.py [--port 8971]       # starts a server of its own, stops it at the end

It makes a fresh run with alarm A and opens the sheet "Waits for you" as a person does (TWIN.ly.open('waits')). The places are
#ly-slot-sup-head (div.sv-head: p.sv-head-who, p.sv-head-proc with the opener a.sv-doc-open) and #ly-slot-docs (div.sv-docs: h4.sv-docs-title,
ul.sv-docs-list > li.sv-doc[data-doc] with .sv-doc-open, .sv-doc-version, .sv-doc-dates); the reader is #ly-reader (title, body, close), its body
starts with div.sv-docread[data-doc] (.sv-docread-meta, .sv-docread-pdf, .sv-docread-word, a data-section on each section heading);
TWA.openDoc(number, section) opens a document at a section and gives it the class sv-section-on.
Prints PASS/FAIL lines and a last line "PROCEDURES PAGE CHECKS: N passed, M failed". Python Playwright, Chromium, headless.
"""
import argparse
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tests" / "twin" / "page"))   # the helpers of the layout switch
import _page  # noqa: E402

AT = "2026-11-03T15:00"
SAMPLE = "S-26-1159"
CHECKS = []

WHO = "= Incident Supervisor · code, not a model. It does not set the list of lots."
PROC = "It follows the recall procedure RP-01, version %d (open the document)."
INJECT = "<img src=x onerror=window.__x=1> and <script>window.__x=2</script>"


def check(name, ok, detail=None):
    CHECKS.append({"check": name, "pass": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + ("" if ok or detail is None else " | " + json.dumps(detail, default=str)[:500]), flush=True)


def squash(text):
    return re.sub(r"\s+", " ", text or "").strip()


def nospace(text):
    """Text with every space and line end removed: the page shows block elements (a heading, then a paragraph) that a range reads with no space between."""
    return re.sub(r"\s+", "", text or "")


def call(base, method, endpoint, body=None, **params):
    url = base + "/api/" + endpoint + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=900) as r:
            return json.loads(r.read())["data"]
    except urllib.error.HTTPError as exc:
        raise SystemExit("%s %s answered %s: %s" % (method, endpoint, exc.code, exc.read().decode("utf-8", "replace")[:500]))


def listening(port):
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def start_server(port, out):
    """A twin server of this script's own (runs under out/runs; no agent command, so no model can start)."""
    if listening(port):
        raise SystemExit("Port %d is already in use; give --port a free one." % port)
    runs = out / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, TWIN_RUNS=str(runs), PYTHONIOENCODING="utf-8")
    env.pop("TWIN_AGENT_COMMAND", None)
    log = (out / "server.log").open("w", encoding="utf-8")
    process = subprocess.Popen([sys.executable, "-B", str(_page._support.SERVER_SCRIPT), "--port", str(port)],
                               cwd=str(ROOT), env=env, stdout=log, stderr=subprocess.STDOUT)
    base = "http://127.0.0.1:%d" % port
    for _ in range(400):
        try:
            urllib.request.urlopen(base + "/api/dictionary?as_of=" + AT, timeout=5).read()
            return process, base
        except OSError:
            if process.poll() is not None:
                break
            time.sleep(0.5)
    process.terminate()
    raise SystemExit("The server did not come up on port %d (see %s)" % (port, out / "server.log"))


def master_sections(number):
    """The numbered sections of a Markdown master, read from the file: '## 4. Title' -> '4', '### 4.3 Title' -> '4.3'."""
    path = next((ROOT / "procedures").glob(number + "-*.md"))
    return re.findall(r"^#{2,3} (\d+(?:\.\d+)?)\.?\s", path.read_text(encoding="utf-8"), flags=re.M)


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--base", default=None, help="a twin server already running; without it one is started on --port")
    p.add_argument("--port", type=int, default=8971)
    p.add_argument("--out", default="tests/_out/procedures-page")
    a = p.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    process = None
    if a.base:
        base = a.base
    else:
        process, base = start_server(a.port, out)
    try:
        return run_checks(base, out)
    finally:
        if process:
            process.terminate()
            try:
                process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                process.kill()


def run_checks(base, out):
    t0 = time.monotonic()
    run = "prp-" + time.strftime("%m%d-%H%M%S")
    call(base, "POST", "runs", {"run": run, "as_of": AT})
    intake = call(base, "POST", "intake", {"run": run, "as_of": AT, "email": _page.EMAIL % SAMPLE})
    if not (intake.get("cases") or []):
        raise SystemExit("No case opened for %s" % SAMPLE)
    run_empty = run + "e"
    call(base, "POST", "runs", {"run": run_empty, "as_of": AT})      # a run with no case
    docs = call(base, "GET", "procedure-docs")
    by_number = {d["number"]: d for d in docs}
    full = {n: call(base, "GET", "procedure-doc", doc=n) for n in by_number}
    print("run %s, %d documents read, ready in %.0f s" % (run, len(docs), time.monotonic() - t0), flush=True)
    url = "%s/twin.html?run=%s&as_of=%s&panel=alarm" % (base, run, AT)
    errors = []

    def watch(page, sink, ignore=None):
        page.on("pageerror", lambda e: sink.append(str(e)))
        page.on("console", lambda m: sink.append(m.text) if m.type == "error"
                and not (ignore and ignore in (m.location.get("url") or "")) else None)
        page.on("dialog", lambda d: (sink.append("dialog: " + d.message), d.dismiss()))

    def ready(page):
        page.wait_for_function("at => window.TWIN && TWIN.ready && !TWIN.busy && !TWIN.error && TWIN.as_of===at", arg=AT, timeout=300000)
        try:
            page.wait_for_load_state("networkidle", timeout=20000)
        except Exception:  # noqa: BLE001  (map tiles may keep the network busy)
            pass
        page.wait_for_timeout(1000)

    def open_waits(page):
        page.evaluate("() => TWIN.ly.open('waits')")
        page.wait_for_function("() => document.querySelector('#simdrawer').getAttribute('data-ly-sheet') === 'waits'", timeout=10000)
        page.wait_for_timeout(1000)

    def reader_open(page):
        return page.evaluate("() => { const r = document.getElementById('ly-reader'); return !!r && !r.hidden && r.getBoundingClientRect().width > 2 }")

    def wait_reader(page, number):
        page.wait_for_selector('#ly-reader-body .sv-docread[data-doc="%s"]' % number, state="attached", timeout=15000)
        page.wait_for_timeout(300)

    def close_reader(page):
        if reader_open(page):
            page.click("#ly-reader-close")
            page.wait_for_function("() => document.getElementById('ly-reader').hidden", timeout=10000)

    def sheet_state(page):
        return page.evaluate("""() => ({kinds: !!document.querySelector('#ly-kinds'),
            sign: document.querySelectorAll('#simdrawer [data-twd-sign]').length,
            head: document.querySelectorAll('#ly-slot-sup-head .sv-head').length,
            docs: document.querySelectorAll('#ly-slot-docs .sv-docs-list > li.sv-doc').length})""")

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        _new_page = browser.new_page
        browser.new_page = lambda **kw: (lambda pg: (pg.set_default_timeout(5000), pg)[1])(_new_page(**kw))   # a missing part fails a check fast
        try:
            # ---------------------------------------------------------------- the new layout (the page's default), a case open
            page = browser.new_page(viewport={"width": 1680, "height": 1050})
            watch(page, errors)
            page.goto(_page.with_layout(url))
            ready(page)
            open_waits(page)
            head = page.locator("#ly-slot-sup-head div.sv-head")
            rp = by_number["RP-01"]
            check("the head of the sheet 'Waits for you': the first line says, exactly, 'Incident Supervisor, code, not a model. It does not set the list of lots.'",
                  head.count() == 1 and squash(head.locator("p.sv-head-who").inner_text()) == WHO,
                  [head.count(), head.locator("p.sv-head-who").all_inner_texts()])
            proc_line = head.locator("p.sv-head-proc")
            check("the head's second line says, exactly, 'It follows the recall procedure RP-01, version N (open the document).' with N the version the read gives",
                  proc_line.count() == 1 and squash(proc_line.inner_text()) == PROC % rp["version"], [proc_line.all_inner_texts(), rp["version"]])
            check("'open the document' in the head is one opener a.sv-doc-open for RP-01",
                  proc_line.locator('a.sv-doc-open[data-doc="RP-01"]').count() == 1, proc_line.all_inner_texts())

            docs_box = page.locator("#ly-slot-docs div.sv-docs")
            rows = docs_box.locator("ul.sv-docs-list > li.sv-doc")
            shown = [r.get_attribute("data-doc") for r in rows.all()]
            check("the foot of the sheet lists 'The procedures': a heading and exactly the documents of the read procedure-docs (eight), one line each",
                  docs_box.count() == 1 and squash(docs_box.locator("h4.sv-docs-title").inner_text()) == "The procedures"
                  and len(docs) == 8 and sorted(shown) == sorted(by_number) and len(shown) == len(set(shown)), [shown, sorted(by_number)])
            bad = []
            for r in rows.all():
                d = by_number.get(r.get_attribute("data-doc"))
                text = squash(r.inner_text())
                if not d or d["title"] not in text or d["number"] not in text or d["effective_date"] not in text or d["review_date"] not in text \
                        or r.locator(".sv-doc-open[data-doc]").count() < 1:
                    bad.append([r.get_attribute("data-doc"), text[:200]])
            check("each line holds its document's number, title, effective date and review date as the read gives them, and an opener", rows.count() == 8 and not bad, bad)
            bad = []
            for r in rows.all():
                d = by_number.get(r.get_attribute("data-doc"))
                v, t = squash(r.locator(".sv-doc-version").first.inner_text()) if r.locator(".sv-doc-version").count() else "", \
                    squash(r.locator(".sv-doc-dates").first.inner_text()) if r.locator(".sv-doc-dates").count() else ""
                if not d or not re.search(r"(?<!\d)%d(?!\d)" % d["version"], v) or d["effective_date"] not in t:
                    bad.append([r.get_attribute("data-doc"), v, t])
            check("each line's .sv-doc-version holds the version of the read and its .sv-doc-dates the effective date of the read", rows.count() == 8 and not bad, bad)
            page.screenshot(path=str(out / "sheet.png"))

            # -- a click on each of the eight
            opens, metas, links, sections = [], [], [], []
            for number, d in sorted(by_number.items()):
                try:
                    page.locator('#ly-slot-docs .sv-doc[data-doc="%s"] .sv-doc-open' % number).first.click()
                    wait_reader(page, number)
                except Exception as exc:  # noqa: BLE001
                    opens.append([number, "did not open: " + str(exc)[:100]])
                    close_reader(page)
                    continue
                body = page.locator("#ly-reader-body")
                if not reader_open(page) or body.locator("div.sv-docread").first.get_attribute("data-doc") != number \
                        or not squash(page.locator("#ly-reader-title").inner_text()):
                    opens.append([number, "reader or title wrong"])
                meta = squash(body.locator(".sv-docread-meta").first.inner_text()) if body.locator(".sv-docread-meta").count() else ""
                if number not in meta or d["hash"][:12] not in meta or d["effective_date"] not in meta \
                        or not re.search(r"(?<!\d)%d(?!\d)" % d["version"], meta.replace(d["effective_date"], "").replace(number, "")):
                    metas.append([number, meta])
                for cls, key in ((".sv-docread-pdf", "pdf"), (".sv-docread-word", "word")):
                    el = body.locator(cls)
                    href = el.first.get_attribute("href") if el.count() else None
                    status = None
                    if href:
                        status = page.request.get(urllib.parse.urljoin(base + "/", href)).status
                    if not href or status != 200 or not d[key] or urllib.parse.urlparse(href).path != d[key]:
                        links.append([number, cls, href, status, d[key]])
                present = page.evaluate("() => [...document.querySelectorAll('#ly-reader-body [data-section]')].map(e => e.getAttribute('data-section'))")
                want = master_sections(number)
                readsec = [s["id"] for s in full[number]["sections"]]
                missing = [s for s in want if s not in present]
                if missing or want != readsec:
                    sections.append([number, "missing", missing, "master vs read", want == readsec])
                if number == "RP-01":
                    page.screenshot(path=str(out / "reader-RP-01.png"))
                close_reader(page)
            check("a click on each of the eight opens the reader with that document (div.sv-docread[data-doc], a title)", not opens, opens)
            check("the reader's meta line agrees with the read for each of the eight: number, version, effective date, first 12 characters of the hash", not metas, metas)
            check("the PDF and Word links of each of the eight are the read's addresses and the server answers 200", not links, links)
            check("every numbered section of each Markdown master is a data-section element in the reader (and the master's sections are the read's)", not sections, sections)

            # -- the text of one chosen section equals the read
            number = "RP-01"
            leaf = next((s["id"] for i, s in enumerate(full[number]["sections"][:-1]) if s["level"] == 2), None)
            sec = call(base, "GET", "procedure-doc", doc=number, section=leaf) if leaf else {"text": ""}
            try:
                page.locator('#ly-slot-docs .sv-doc[data-doc="%s"] .sv-doc-open' % number).first.click()
                wait_reader(page, number)
            except Exception:  # noqa: BLE001
                pass
            shown_text = page.evaluate("""sec => { const b = document.getElementById('ly-reader-body');
                const els = [...b.querySelectorAll('[data-section]')]; const i = els.findIndex(e => e.getAttribute('data-section') === sec);
                if (i < 0) return null; const r = document.createRange(); r.setStartBefore(els[i]);
                if (i + 1 < els.length) r.setEndBefore(els[i + 1]); else r.setEndAfter(b.lastChild); return r.toString() }""", leaf)
            check("the text of section %s of RP-01 in the reader equals the read procedure-doc for that section (exact text, spaces ignored, the heading's # marks shown as a heading)" % leaf,
                  shown_text is not None and nospace(shown_text) == nospace(re.sub(r"^#+ ", "", sec["text"])), [leaf, squash(shown_text or "")[:700], squash(sec["text"])[:700]])
            close_reader(page)

            # -- the opener of the head, TWA.openDoc
            try:
                page.locator('#ly-slot-sup-head a.sv-doc-open[data-doc="RP-01"]').first.click()
                wait_reader(page, "RP-01")
            except Exception:  # noqa: BLE001
                pass
            check("'open the document' in the head opens RP-01 in the reader",
                  reader_open(page) and page.locator('#ly-reader-body div.sv-docread[data-doc="RP-01"]').count() == 1, [reader_open(page)])
            close_reader(page)
            try:
                page.evaluate("() => window.TWA.openDoc('RP-01', '4')")
                wait_reader(page, "RP-01")
            except Exception:  # noqa: BLE001
                pass
            page.wait_for_timeout(400)
            marked = page.evaluate("() => [...document.querySelectorAll('#ly-reader-body .sv-section-on')].map(e => e.getAttribute('data-section'))")
            check("TWA.openDoc('RP-01','4') opens RP-01 and marks section 4 (class sv-section-on, that section alone)",
                  reader_open(page) and marked == ["4"], [reader_open(page), marked])
            close_reader(page)

            # -- the proposals and the signature stay
            state = sheet_state(page)
            check("with the places drawn the sheet still holds its proposals (#ly-kinds) and a way to sign, and both places are there",
                  state["kinds"] and state["sign"] >= 1 and state["head"] == 1 and state["docs"] == 8, state)
            try:
                page.evaluate("() => window.TWA.openDoc('RP-01', '4')")
            except Exception:  # noqa: BLE001
                pass
            page.wait_for_timeout(500)
            close_reader(page)
            page.wait_for_timeout(300)
            state = sheet_state(page)
            check("after a reader was opened and closed the sheet still holds its proposals (#ly-kinds), a way to sign, and both places",
                  state["kinds"] and state["sign"] >= 1 and state["head"] == 1 and state["docs"] == 8 and not reader_open(page), state)
            check("the new layout: no page error and no console error", not errors, errors[:5])
            page.close()

            # ---------------------------------------------------------------- a document's text is shown as text
            errors_x = []
            xss = browser.new_page(viewport={"width": 1680, "height": 1050})
            watch(xss, errors_x)

            def serve_hostile(route):
                resp = route.fetch()
                try:
                    body = resp.json()
                    d = body["data"]
                    if isinstance(d.get("text"), str):
                        text = re.sub(r"(\n## 1\. [^\n]*\n)", lambda m: m.group(1) + "\n" + INJECT + "\n", d["text"], count=1)
                        d["text"] = text + "\n" + INJECT + "\n"
                    route.fulfill(response=resp, body=json.dumps(body), content_type="application/json")
                except Exception:  # noqa: BLE001
                    route.fulfill(response=resp)
            xss.route("**/api/procedure-doc?*", serve_hostile)
            xss.goto(_page.with_layout(url))
            ready(xss)
            open_waits(xss)
            try:
                xss.locator('#ly-slot-docs .sv-doc[data-doc="RP-01"] .sv-doc-open').first.click()
                wait_reader(xss, "RP-01")
            except Exception:  # noqa: BLE001
                pass
            xss.wait_for_timeout(800)
            made = xss.evaluate("""() => ({img: document.querySelectorAll('#ly-reader img, #ly-reader script, #ly-reader [onerror]').length,
                ran: window.__x === undefined ? 0 : 1, text: document.getElementById('ly-reader-body').textContent})""")
            check("a document whose text holds '<img src=x onerror=...>' and '<script>': no element is made in the reader",
                  reader_open(xss) and made["img"] == 0, [reader_open(xss), made["img"]])
            check("the same document: nothing ran, and the markup is in the reader as visible text",
                  made["ran"] == 0 and "<img src=x onerror=window.__x=1>" in made["text"] and "<script>" in made["text"], [made["ran"], made["text"][:200]])
            xss.close()

            # ---------------------------------------------------------------- a server without the reads
            errors_404 = []
            nore = browser.new_page(viewport={"width": 1680, "height": 1050})
            watch(nore, errors_404, ignore="/api/procedure")
            gone = []

            def not_found(route):
                gone.append(route.request.url)
                route.fulfill(status=404, content_type="application/json", body=json.dumps({"error": "Not found."}))
            nore.route("**/api/procedure-doc*", not_found)
            nore.route("**/api/procedure?*", not_found)
            nore.route("**/api/procedure", not_found)
            nore.goto(_page.with_layout(url))
            ready(nore)
            open_waits(nore)
            nore.wait_for_timeout(1000)
            state = sheet_state(nore)
            check("on a server without the reads (404): neither the head nor the list of procedures draws anything (%d requests answered 404)" % len(gone),
                  len(gone) >= 1 and state["head"] == 0 and state["docs"] == 0
                  and nore.locator("#ly-slot-sup-head, #ly-slot-docs").evaluate_all("els => els.map(e => e.textContent.trim()).join('')") == "",
                  [len(gone), state])
            check("on a server without the reads: no page error and no console error", not errors_404, errors_404[:5])
            nore.close()

            # ---------------------------------------------------------------- the history with no run, a run with no case
            errors_h = []
            hist = browser.new_page(viewport={"width": 1680, "height": 1050})
            watch(hist, errors_h)
            hist.goto(_page.with_layout("%s/twin.html?as_of=%s" % (base, AT)))
            ready(hist)
            try:
                open_waits(hist)
            except Exception:  # noqa: BLE001
                pass
            check("the history with no run: no head in the sheet, no page error and no console error",
                  hist.locator(".sv-head").count() == 0 and not errors_h, [hist.locator(".sv-head").count(), errors_h[:5]])
            hist.close()
            errors_e = []
            empty = browser.new_page(viewport={"width": 1680, "height": 1050})
            watch(empty, errors_e)
            empty.goto(_page.with_layout("%s/twin.html?run=%s&as_of=%s" % (base, run_empty, AT)))
            ready(empty)
            try:
                open_waits(empty)
            except Exception:  # noqa: BLE001
                pass
            check("a run with no case: no head in the sheet, no page error and no console error",
                  empty.locator(".sv-head").count() == 0 and not errors_e, [empty.locator(".sv-head").count(), errors_e[:5]])
            empty.close()

            # ---------------------------------------------------------------- today's page (layout=0)
            errors_old = []
            old = browser.new_page(viewport={"width": 1680, "height": 1050})
            watch(old, errors_old)
            old.goto(url + "&layout=0")
            old.wait_for_function("at => window.TWIN && TWIN.ready && !TWIN.busy && !TWIN.error && TWIN.as_of===at", arg=AT, timeout=300000)
            old.wait_for_timeout(1500)
            old.wait_for_timeout(1000)
            check("the old page (?layout=0) loads: the old layout is on, no page error and no console error",
                  not _page.layout_on(old) and not errors_old, errors_old[:5])
            old.close()
        finally:
            browser.close()
    (out / "procedures-page.json").write_text(json.dumps(CHECKS, indent=2) + "\n", encoding="utf-8")
    failed = [c["check"] for c in CHECKS if not c["pass"]]
    print("PROCEDURES PAGE CHECKS:", len(CHECKS) - len(failed), "passed,", len(failed), "failed")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
