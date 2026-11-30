"""Group procedurereads: the server's reads of the dairy's controlled documents (plan task 2J, second part).

Written from docs/plan-incident-supervisor.md (the process documents, "Where the work is done", the
verification: "a section read gives the exact text", the three forms of a document, the server refuses
what it cannot read whole, errors are plain sentences) and from the public surface of task 2H:

    GET /api/procedure-docs                        the list
    GET /api/procedure-doc?doc=RP-01[&section=4.3] one document or one section
    GET|HEAD /procedures/<name>.md, /procedures/pdf/<name>.pdf, /procedures/word/<name>.docx

The test starts its own twin servers as processes (TWIN_TEST_PORT, and the two ports after it) with their
own runs folder under tests/_out/procedurereads. The second and third server read a TEMPORARY copy of the
folder (the environment variable TWIN_PROCEDURES). No run is needed: the procedures are not records.

Run from the repository root:
    python -B tests/run_all.py procedurereads
"""
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support
import twin_procedures as procs

OUT = _support.out("procedurereads")
ROOT = _support.ROOT
MASTERS = procs.FOLDER                       # the folder the real server serves (procedures/)
PORT = _support.PORT
NUMBERS = {"RP-01", "AP-01", "NT-01", "SC-01", "EM-01", "HR-01", "IM-01", "TR-01"}
LEAKS = re.compile(r"Traceback|File \"|\.py\b|[A-Za-z]:\\|\\\\|/Users/|/home/|ozgurkarahan|sqlite", re.I)


def up(port):
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def start(port, procedures=None, name="server"):
    """A twin server process; its runs folder is its own. Returns the process."""
    if up(port):
        raise SystemExit("Port %d already has something listening on it" % port)
    runs = OUT / ("runs-" + name)
    runs.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, TWIN_RUNS=str(runs))
    if procedures is not None:
        env["TWIN_PROCEDURES"] = str(procedures)
    log = (OUT / (name + ".log")).open("a", encoding="utf-8")
    process = subprocess.Popen([sys.executable, "-B", str(_support.SERVER_SCRIPT), "--port", str(port)],
                               cwd=str(ROOT), env=env, stdout=log, stderr=subprocess.STDOUT)
    for _ in range(240):
        if up(port):
            return process
        if process.poll() is not None:
            break
        time.sleep(0.25)
    stop(process)
    raise SystemExit("No server came up on port %d (see %s)" % (port, OUT / (name + ".log")))


def stop(process):
    if process and process.poll() is None:
        process.terminate()
        try:
            process.wait(30)
        except subprocess.TimeoutExpired:
            process.kill()


def call(port, method, target, headers=None, body=None):
    """(status, {lower-case header: value}, body bytes). The target is sent exactly as written."""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
    try:
        conn.request(method, target, body=body, headers=headers or {})
        response = conn.getresponse()
        data = response.read()
        return response.status, {k.lower(): v for k, v in response.getheaders()}, data
    finally:
        conn.close()


def get_json(port, target, expect=200, headers=None):
    status, head, data = call(port, "GET", target, headers)
    assert status == expect, (target, status, data[:300])
    return json.loads(data)


def master_text(path):
    with open(path, encoding="utf-8", newline="") as handle:
        return handle.read()


class Reads(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.process = start(PORT, None, "main")

    @classmethod
    def tearDownClass(cls):
        stop(cls.process)

    def get(self, target, expect=200, headers=None):
        return get_json(PORT, target, expect, headers)

    def error(self, target, expect, headers=None, method="GET", sent=None):
        """The answer is `expect`, JSON with one plain sentence, no path, no traceback, not the value sent."""
        status, head, data = call(PORT, method, target, headers)
        self.assertEqual(status, expect, (target, data[:300]))
        if method == "HEAD":
            return head, ""
        body = json.loads(data)
        sentence = body["error"]
        self.assertEqual(set(body), {"error"}, body)
        self.assertRegex(sentence, r"^[A-Za-z].*[.?]$", sentence)
        self.assertNotRegex(sentence, LEAKS, sentence)
        self.assertLess(len(sentence), 300)
        for value in sent or ():
            self.assertNotIn(value, data.decode("utf-8"), "the answer repeats what was sent")
        return head, sentence

    # the list

    def test_01_the_list_has_the_eight_documents_with_the_hashes_of_the_masters(self):
        body = self.get("/api/procedure-docs")
        self.assertIs(body["synthetic"], True)
        rows = body["data"]
        self.assertEqual([r["number"] for r in rows], sorted(NUMBERS))
        masters = {}
        for path in MASTERS.glob("*.md"):
            text = master_text(path)
            masters[re.match(r"# (\S+) ", text).group(1)] = (path, text)
        self.assertEqual(set(masters), NUMBERS)
        for row in rows:
            self.assertEqual(set(row), {"number", "title", "version", "status", "owner", "approver",
                                        "effective_date", "review_date", "hash", "markdown", "pdf", "word"})
            path, text = masters[row["number"]]
            self.assertEqual(row["hash"], procs.doc_hash(text), row["number"])
            self.assertEqual(row["markdown"], "/procedures/" + path.name)
            self.assertEqual(row["pdf"], "/procedures/pdf/" + path.stem + ".pdf")
            self.assertEqual(row["word"], "/procedures/word/" + path.stem + ".docx")
            for key in ("title", "version", "status", "owner", "approver", "effective_date", "review_date"):
                self.assertTrue(str(row[key]).strip(), (row["number"], key))

    def test_02_every_section_of_every_document_equals_the_module_read(self):
        sections = 0
        for number in sorted(NUMBERS):
            whole = self.get("/api/procedure-doc?doc=" + number)["data"]
            expected = procs.read_doc(number)
            self.assertEqual(whole["text"], expected["text"])
            self.assertEqual(whole["hash"], expected["hash"])
            self.assertEqual(whole["version"], expected["version"])
            self.assertEqual(whole["sections"], [{"id": s["id"], "level": s["level"], "title": s["title"]}
                                                 for s in expected["sections"]])
            self.assertTrue(whole["sections"], number)
            for item in whole["sections"]:
                got = self.get("/api/procedure-doc?doc=%s&section=%s" % (number, item["id"]))["data"]
                self.assertEqual(got, procs.read_section(number, item["id"]), (number, item["id"]))
                self.assertEqual(set(got), {"number", "title", "version", "hash", "section", "section_title", "text"})
                sections += 1
        self.assertGreaterEqual(sections, 8 * 5)

    # the three forms

    def test_03_the_three_forms_download_with_their_media_type_and_the_bytes_of_the_files(self):
        front = call(PORT, "GET", "/twin.html")
        self.assertEqual(front[0], 200)
        security = {k: front[1].get(k) for k in ("x-frame-options", "x-content-type-options")}
        self.assertTrue(all(security.values()), security)
        for row in self.get("/api/procedure-docs")["data"]:
            stem = Path(row["markdown"]).stem
            for key, folder, extension, media, disposition in (
                    ("markdown", "", ".md", "text/markdown", "inline"),
                    ("pdf", "pdf/", ".pdf", "application/pdf", "inline"),
                    ("word", "word/", ".docx",
                     "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "attachment")):
                status, head, data = call(PORT, "GET", row[key])
                self.assertEqual(status, 200, row[key])
                self.assertTrue(head["content-type"].startswith(media), (row[key], head["content-type"]))
                self.assertTrue(head["content-disposition"].startswith(disposition), head["content-disposition"])
                self.assertIn(stem + extension, head["content-disposition"])
                self.assertEqual(data, (MASTERS / folder / (stem + extension)).read_bytes(), row[key])
                self.assertEqual(head["content-length"], str(len(data)))
                for name, value in security.items():
                    self.assertEqual(head.get(name), value, (row[key], name))
                if key == "pdf":
                    self.assertTrue(data.startswith(b"%PDF"))
                if key == "word":
                    self.assertTrue(data.startswith(b"PK"))
                if key == "markdown":
                    self.assertEqual(procs.doc_hash(data.decode("utf-8")), row["hash"])

    def test_04_a_master_is_served_with_an_etag_holding_its_hash(self):
        row = self.get("/api/procedure-docs")["data"][0]
        status, head, data = call(PORT, "GET", row["markdown"])
        self.assertEqual(head.get("etag"), '"%s"' % row["hash"])

    def test_05_head_equals_get_without_a_body(self):
        targets = ["/api/procedure-docs", "/api/procedure-doc?doc=RP-01", "/api/procedure-doc?doc=RP-01&section=4.3"]
        for row in self.get("/api/procedure-docs")["data"][:3]:
            targets += [row["markdown"], row["pdf"], row["word"]]
        for target in targets:
            got = call(PORT, "GET", target)
            head = call(PORT, "HEAD", target)
            self.assertEqual(head[0], got[0], target)
            self.assertEqual(head[2], b"", target)
            for name in ("content-type", "content-length", "content-disposition", "etag",
                         "x-frame-options", "x-content-type-options"):
                self.assertEqual(head[1].get(name), got[1].get(name), (target, name))
        # An error is the same on HEAD.
        self.assertEqual(call(PORT, "HEAD", "/procedures/nothing.md")[0], 404)
        self.assertEqual(call(PORT, "HEAD", "/api/procedure-doc?doc=ZZ-99")[0], 404)

    def test_06_other_methods_answer_405(self):
        for target in ("/api/procedure-docs", "/api/procedure-doc?doc=RP-01", "/procedures/pdf/x.pdf",
                       "/procedures/" + procs.list_docs()[0]["file"]):
            for method in ("POST", "PUT", "DELETE", "PATCH"):
                status, head, data = call(PORT, method, target, {"Content-Type": "application/json"}, b"{}")
                self.assertEqual(status, 405, (method, target))
                self.assertNotRegex(data.decode("utf-8"), LEAKS)
        for method in ("POST", "PUT", "DELETE"):
            self.assertEqual(call(PORT, method, "/api/procedure-docs", {"Content-Type": "application/json"}, b"{}")[0], 405)

    # parameters

    def test_07_a_malformed_parameter_answers_400_and_is_never_repeated(self):
        cases = [
            ("/api/procedure-doc?doc=Zq7xrp-01", "Zq7xrp-01"),
            ("/api/procedure-doc?doc=rp-01", "rp-01"),
            ("/api/procedure-doc?doc=RP-1", None),
            ("/api/procedure-doc?doc=RP-001", None),
            ("/api/procedure-doc?doc=RP-01%00", None),
            ("/api/procedure-doc?doc=RP-01%20Zq7x", "Zq7x"),
            ("/api/procedure-doc?doc=..%2F..%2Fpassw0rdZq", "passw0rdZq"),
            ("/api/procedure-doc?doc=%3Cscript%3EZq7x", "Zq7x"),
            ("/api/procedure-doc?doc=RP-01&section=Zq7x", "Zq7x"),
            ("/api/procedure-doc?doc=RP-01&section=4.3.1", "4.3.1"),
            ("/api/procedure-doc?doc=RP-01&section=1234", "1234"),
            ("/api/procedure-doc?doc=RP-01&section=4.12345", "12345"),
            ("/api/procedure-doc?doc=RP-01&section=4.", None),
            ("/api/procedure-doc?doc=RP-01&section=-1", None),
            ("/api/procedure-doc?doc=RP-01&section=%D9%A4", None),     # an Arabic-Indic digit
            ("/api/procedure-doc?doc=RP-01&section=4.3%0a", None),
            ("/api/procedure-doc?doc=RP-01&section=1e3", None),
            ("/api/procedure-doc?doc=RP-01&section=", None),
            ("/api/procedure-doc?doc=", None),
            ("/api/procedure-doc", None),
            ("/api/procedure-doc?section=4.3", None),
            ("/api/procedure-doc?doc=RP-01&doc=AP-01", None),          # repeated
            ("/api/procedure-doc?doc=RP-01&section=4&section=5", None),
            ("/api/procedure-doc?doc=RP-01&Zq7x=1", "Zq7x"),           # unknown parameter
            ("/api/procedure-docs?Zq7x=1", "Zq7x"),
            ("/api/procedure-docs?doc=RP-01", None),
        ]
        for target, sent in cases:
            self.error(target, 400, sent=[sent] if sent else None)

    def test_08_run_as_of_and_db_are_refused(self):
        for target in ("/api/procedure-docs?run=x", "/api/procedure-docs?as_of=2026-11-03T15:00",
                       "/api/procedure-docs?db=twin", "/api/procedure-doc?doc=RP-01&run=x",
                       "/api/procedure-doc?doc=RP-01&as_of=2026-11-03T15:00",
                       "/api/procedure-doc?doc=RP-01&section=4&db=twin",
                       "/api/procedure-doc?doc=RP-01&run=x&as_of=2026-11-03T15:00&db=twin"):
            self.error(target, 400)

    def test_09_an_unknown_document_or_section_answers_404_with_a_plain_sentence(self):
        self.error("/api/procedure-doc?doc=ZZ-99", 404)
        self.error("/api/procedure-doc?doc=ZZ-99&section=4.3", 404)
        self.error("/api/procedure-doc?doc=RP-01&section=99", 404)
        self.error("/api/procedure-doc?doc=RP-01&section=4.99", 404)
        self.error("/api/procedure-doc?doc=RP-01&section=0", 404)
        self.error("/api/procedure-doc?doc=RP-01&section=999.999", 404)

    # files

    def test_10_hostile_file_addresses_answer_404(self):
        name = procs.list_docs()[0]["file"]               # a name that exists
        stem = name[:-3]
        hostile = [
            "/procedures/../AGENTS.md", "/procedures/%2e%2e/AGENTS.md", "/procedures/%252e%252e/AGENTS.md",
            "/procedures/..%2fAGENTS.md", "/procedures/..%5cAGENTS.md", "/procedures/..\\AGENTS.md",
            "/procedures/%5c..%5cAGENTS.md", "/procedures/%2e%2e%2f%2e%2e%2fbackend/twin/twin_server.py",
            "//procedures/" + name, "///procedures/" + name, "/procedures//" + name, "/procedures/./" + name,
            "/procedures/pdf/../" + name, "/procedures/C:/Windows/win.ini", "/procedures/C:\\Windows\\win.ini",
            "/procedures/" + name + ".", "/procedures/" + name + "%20", "/procedures/" + name + "::$DATA",
            "/procedures/" + name + ":stream", "/procedures/" + name.upper(), "/PROCEDURES/" + name,
            "/Procedures/" + name, "/procedures/" + stem + ".txt", "/procedures/" + name + ".bak",
            "/procedures/pdf/" + name, "/procedures/word/" + stem + ".pdf", "/procedures/" + stem + ".pdf",
            "/procedures/AGENTS.md", "/procedures/recall_procedure.json", "/procedures/__init__.py",
            "/procedures", "/procedures/", "/procedures/pdf", "/procedures/pdf/", "/procedures/word/",
            "/procedures/" + name + "?x=1", "/procedures/" + name + "?", "/procedures/" + name + "#a",
            "/procedures/" + name + "%00", "/procedures/RP%2d01" + name[5:], "/procedures/%52" + name[1:],
            "/procedures/*.md", "/procedures/.git/config", "/procedures/_x.md",
        ]
        self.assertGreaterEqual(len(hostile), 25)
        for target in hostile:
            status, head, data = call(PORT, "GET", target)
            self.assertEqual(status, 404, (target, status, data[:120]))
            body = json.loads(data)
            self.assertEqual(set(body), {"error"}, target)
            self.assertNotRegex(body["error"], LEAKS, target)
            self.assertNotIn(b"# RP-01", data)
            self.assertEqual(call(PORT, "HEAD", target)[0], 404, target)
        # The control: the plain address works.
        self.assertEqual(call(PORT, "GET", "/procedures/" + name)[0], 200)

    # cross-site and host

    def test_11_a_cross_site_request_is_refused_as_the_other_reads_are(self):
        other = "/api/dictionary?as_of=2026-11-03T15:00"
        for site in ("cross-site", "same-site"):
            reference = call(PORT, "GET", other, {"Sec-Fetch-Site": site})[0]
            self.assertEqual(reference, 403, "the server's other reads refuse " + site)
            row = self.get("/api/procedure-docs")["data"][0]
            for target in ("/api/procedure-docs", "/api/procedure-doc?doc=RP-01", row["markdown"], row["pdf"],
                           row["word"]):
                self.assertEqual(call(PORT, "GET", target, {"Sec-Fetch-Site": site})[0], reference, (site, target))
                self.assertEqual(call(PORT, "HEAD", target, {"Sec-Fetch-Site": site})[0], reference, (site, target))
        for site in ("same-origin", "none"):
            self.assertEqual(call(PORT, "GET", "/api/procedure-docs", {"Sec-Fetch-Site": site})[0], 200)
        # Another host name (DNS rebinding) is refused too.
        self.assertEqual(call(PORT, "GET", other, {"Host": "evil.example"})[0], 403)
        self.assertEqual(call(PORT, "GET", "/api/procedure-docs", {"Host": "evil.example"})[0], 403)
        self.assertEqual(call(PORT, "GET", "/procedures/" + procs.list_docs()[0]["file"],
                              {"Host": "evil.example"})[0], 403)


class BrokenFolder(unittest.TestCase):
    """A server that reads a temporary folder with one broken master."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="procs-broken-", dir=str(OUT)))
        (cls.tmp / "RP-01-broken.md").write_text("# RP-01 not a controlled document\n\nNo header here.\n", encoding="utf-8")
        cls.port = PORT + 1
        cls.process = start(cls.port, cls.tmp, "broken")

    @classmethod
    def tearDownClass(cls):
        stop(cls.process)
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_12_the_three_addresses_answer_503_and_the_twin_keeps_serving(self):
        for target in ("/api/procedure-docs", "/api/procedure-doc?doc=RP-01", "/api/procedure-doc?doc=RP-01&section=4",
                       "/procedures/RP-01-broken.md", "/procedures/pdf/RP-01-broken.pdf"):
            for method in ("GET", "HEAD"):
                status, head, data = call(self.port, method, target)
                self.assertEqual(status, 503, (method, target, data[:200]))
                if method == "GET":
                    sentence = json.loads(data)["error"]
                    self.assertRegex(sentence, r"^[A-Z].*\.$")
                    self.assertNotRegex(sentence, LEAKS)
                    self.assertNotIn("broken", sentence.lower().replace("cannot", ""))
        status, head, data = call(self.port, "GET", "/api/dictionary?as_of=2026-11-03T15:00")
        self.assertEqual(status, 200, data[:200])
        self.assertEqual(call(self.port, "GET", "/twin.html")[0], 200)
        # A malformed parameter is still a 400, not a 503: it is checked before the folder is opened.
        self.assertEqual(call(self.port, "GET", "/api/procedure-doc?doc=nope")[0], 400)

    def test_13_a_missing_folder_answers_503_too(self):
        port = PORT + 2
        gone = self.tmp / "no-such-folder"
        process = start(port, gone, "missing")
        try:
            self.assertEqual(call(port, "GET", "/api/procedure-docs")[0], 503)
            self.assertEqual(call(port, "GET", "/api/dictionary?as_of=2026-11-03T15:00")[0], 200)
        finally:
            stop(process)


class ChangedMaster(unittest.TestCase):
    """A master changed while the server runs is served with its new hash."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="procs-copy-", dir=str(OUT)))
        shutil.copytree(MASTERS, cls.tmp / "p")
        cls.folder = cls.tmp / "p"
        cls.port = PORT + 1
        cls.process = start(cls.port, cls.folder, "changed")

    @classmethod
    def tearDownClass(cls):
        stop(cls.process)
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_14_a_changed_master_is_served_with_its_new_hash(self):
        port = self.port
        rows = {r["number"]: r for r in get_json(port, "/api/procedure-docs")["data"]}
        old = rows["HR-01"]
        path = next(self.folder.glob("HR-01-*.md"))
        text = master_text(path)
        self.assertEqual(old["hash"], procs.doc_hash(text))
        changed = text.rstrip("\n") + "\n\nA sentence added by the test while the server runs.\n"
        path.write_bytes(changed.encode("utf-8"))
        rows = {r["number"]: r for r in get_json(port, "/api/procedure-docs")["data"]}
        self.assertEqual(rows["HR-01"]["hash"], procs.doc_hash(changed))
        self.assertNotEqual(rows["HR-01"]["hash"], old["hash"])
        self.assertEqual(rows["AP-01"]["hash"], procs.doc_hash(master_text(next(self.folder.glob("AP-01-*.md")))))
        doc = get_json(port, "/api/procedure-doc?doc=HR-01")["data"]
        self.assertEqual((doc["hash"], doc["text"]), (procs.doc_hash(changed), changed))
        last = doc["sections"][-1]["id"]
        section = get_json(port, "/api/procedure-doc?doc=HR-01&section=" + last)["data"]
        self.assertEqual(section["hash"], procs.doc_hash(changed))
        status, head, data = call(port, "GET", rows["HR-01"]["markdown"])
        self.assertEqual(data, changed.encode("utf-8"))
        self.assertEqual(head.get("etag"), '"%s"' % procs.doc_hash(changed))
        # Put it back: the old hash is served again.
        path.write_bytes(text.encode("utf-8"))
        rows = {r["number"]: r for r in get_json(port, "/api/procedure-docs")["data"]}
        self.assertEqual(rows["HR-01"]["hash"], old["hash"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
