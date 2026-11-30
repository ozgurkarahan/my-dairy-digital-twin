"""The dairy's controlled documents (procedures/) and their reader (backend/twin/twin_procedures.py),
tested from the fact sheet (tests/_out/supervisor/briefs/procedures-format.md) and the plan.
No server, no page, no model.

Run from the repository root:
    python -B -m unittest tests/twin/procedures/test_procedures.py -v
"""
import ast
import builtins
import hashlib
import io
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402  (prints a TIME line after each test)

ROOT = _support.ROOT
import twin_procedures as tp  # noqa: E402

FOLDER = ROOT / "procedures"
EXPORT = ROOT / "backend" / "tools" / "export_procedures.py"

TABLE = {
    "RP-01": ("RP-01-withdrawal-and-recall-procedure.md", "Withdrawal and recall procedure"),
    "AP-01": ("AP-01-approval-matrix.md", "Approval matrix"),
    "NT-01": ("NT-01-notification-templates.md", "Notification templates and fixed wording"),
    "HR-01": ("HR-01-hold-and-release-of-stock.md", "Hold and release of stock"),
    "SC-01": ("SC-01-scope-of-affected-lots.md", "Defining the scope of affected lots"),
    "EM-01": ("EM-01-response-to-a-listeria-finding.md", "Response to a Listeria finding"),
    "IM-01": ("IM-01-incident-team-and-contact-sheet.md", "Incident team and contact sheet"),
    "TR-01": ("TR-01-traceability-test-and-mock-recall.md", "Traceability test and mock recall"),
}
FIELDS = ["Number", "Title", "Version", "Status", "Owner", "Approver", "Effective date", "Review date"]


def norm(text):
    return text.replace("\r\n", "\n").replace("\r", "\n")


def masters():
    """{number: (path, raw text)} of every master in the real folder."""
    out = {}
    for path in sorted(FOLDER.glob("*.md")):
        with open(path, encoding="utf-8", newline="") as handle:
            out[path.name[:5]] = (path, handle.read())
    return out


def header_rows(text):
    """The header table as a list of (field, value), read without the module under test."""
    rows = []
    for line in norm(text).split("\n")[1:]:
        if line.startswith("|"):
            rows.append(tuple(c.strip() for c in line.strip().strip("|").split("|")))
        elif rows:
            break
    return rows[2:]          # drop "Field | Value" and the separator


def good_doc(**over):
    """A small valid document; `over` replaces header values by field name."""
    values = {"Number": "XX-01", "Title": "A test document", "Version": "1", "Status": "In force",
              "Owner": "Quality assurance manager", "Approver": "Managing director",
              "Effective date": "2026-11-17", "Review date": "2027-11-17"}
    values.update(over)
    rows = "\n".join("| %s | %s |" % (f, values[f]) for f in FIELDS)
    return ("# XX-01 A test document\n\n| Field | Value |\n|---|---|\n" + rows + "\n\n"
            "Synthetic document.\n\n## 1. First\n\nText.\n\n### 1.1 Sub\n\nMore.\n\n"
            "## 2. Second\n\nText.\n\n## Change log\n\n| Version | Date | Change |\n|---|---|---|\n"
            "| 1 | 2026-11-17 | First issue. |\n")


class Folder(unittest.TestCase):
    def test_exactly_the_eight_documents(self):
        files = sorted(p.name for p in FOLDER.glob("*.md"))
        self.assertEqual(files, sorted(f for f, _ in TABLE.values()))
        rows = {r["number"]: r for r in tp.list_docs()}
        self.assertEqual(sorted(rows), sorted(TABLE))
        for number, (file, title) in TABLE.items():
            self.assertEqual(rows[number]["file"], file)
            self.assertEqual(rows[number]["title"], title)
            self.assertTrue(file.startswith(number + "-"))


class Header(unittest.TestCase):
    def test_complete_header_and_first_line(self):
        for number, (path, text) in masters().items():
            with self.subTest(doc=number):
                lines = norm(text).split("\n")
                rows = header_rows(text)
                self.assertEqual([r[0] for r in rows], FIELDS)
                values = dict(rows)
                for field in FIELDS:
                    self.assertTrue(values[field], field)
                self.assertEqual(lines[0], "# %s %s" % (values["Number"], values["Title"]))
                self.assertEqual(values["Number"], number)
                self.assertRegex(values["Version"], r"^[0-9]+$")
                for field in ("Effective date", "Review date"):
                    self.assertRegex(values[field], r"^\d{4}-\d{2}-\d{2}$")
                self.assertGreater(values["Review date"], values["Effective date"])
                for field in ("Owner", "Approver"):
                    self.assertFalse(re.search(r"\d", values[field]), field)
                    self.assertNotIn("@", values[field])
                    self.assertTrue(values[field].strip())


class Sections(unittest.TestCase):
    def test_numbering_changelog_and_depth(self):
        for number, (path, text) in masters().items():
            with self.subTest(doc=number):
                headings = [l for l in norm(text).split("\n")
                            if re.match(r"#{1,6}(\s|$)", l) and not l.startswith("# ")]
                self.assertTrue(headings)
                self.assertEqual(headings[-1], "## Change log")
                self.assertEqual(headings.count("## Change log"), 1)
                sec, sub = 0, 0
                for h in headings[:-1]:
                    self.assertFalse(h.startswith("####"), h)
                    m1 = re.fullmatch(r"## (\d+)\. \S.*", h)
                    m2 = re.fullmatch(r"### (\d+)\.(\d+) \S.*", h)
                    if m1:
                        sec += 1
                        sub = 0
                        self.assertEqual(int(m1.group(1)), sec, h)
                    else:
                        self.assertTrue(m2, "heading of a wrong form: " + h)
                        sub += 1
                        self.assertEqual((int(m2.group(1)), int(m2.group(2))), (sec, sub), h)
                self.assertGreaterEqual(sec, 1)

    def test_cross_references_resolve_and_rp01_has_4_1_to_4_9(self):
        ids = {}
        for number, (path, text) in masters().items():
            ids[number] = {s["id"] for s in tp.parse(text)["sections"]}
        for number, (path, text) in masters().items():
            for target, section in tp.cross_refs(text):
                with self.subTest(doc=number, ref="%s §%s" % (target, section)):
                    self.assertIn(target, ids)
                    self.assertIn(section, ids[target])
        for m in range(1, 10):
            self.assertIn("4.%d" % m, ids["RP-01"])

    def test_cross_refs_function(self):
        self.assertEqual(tp.cross_refs("see SC-01 §3.2, and RP-01 §4. Also AP-01 §10 and SC-01 §3.2."),
                         [("SC-01", "3.2"), ("RP-01", "4"), ("AP-01", "10"), ("SC-01", "3.2")])


class Reading(unittest.TestCase):
    def test_section_text_is_exact(self):
        for number, (path, text) in masters().items():
            master = norm(text)
            parsed = tp.parse(text)
            for item in parsed["sections"]:
                with self.subTest(doc=number, section=item["id"]):
                    got = tp.read_section(number, item["id"])
                    body = got["text"]
                    self.assertIn(body, master)
                    if item["level"] == 1:
                        heading = "## %s. %s" % (item["id"], got["section_title"])
                    else:
                        heading = "### %s %s" % (item["id"], got["section_title"])
                    self.assertEqual(body.split("\n")[0], heading)
                    if item["level"] == 1:
                        for other in parsed["sections"]:
                            if other["level"] == 2 and other["id"].startswith(item["id"] + "."):
                                self.assertIn(other["text"], body)
                    else:
                        self.assertNotIn("\n## ", body)
                    self.assertEqual(got["number"], number)
                    self.assertEqual(got["hash"], tp.doc_hash(text))
                    self.assertEqual(got["version"], parsed["version"])

    def test_hash_is_line_end_independent(self):
        for number, (path, text) in masters().items():
            lf = norm(text)
            crlf = lf.replace("\n", "\r\n")
            self.assertEqual(tp.doc_hash(lf), tp.doc_hash(crlf))
            self.assertEqual(tp.doc_hash(text), hashlib.sha256(lf.encode("utf-8")).hexdigest())
            self.assertNotEqual(tp.doc_hash(lf), tp.doc_hash(lf.replace("e", "f", 1)))
            self.assertNotEqual(tp.doc_hash(lf), tp.doc_hash(lf + " "))
        self.assertEqual(tp.parse(good_doc().replace("\n", "\r\n"))["number"], "XX-01")


def _stamp(number, version, digest):
    return "Copy of %s version %s · master SHA-256 %s" % (number, version, digest)


def _squash(text):
    return re.sub(r"\s+", "", text)


class Copies(unittest.TestCase):
    def test_pdf_and_word_carry_the_masters_stamp(self):
        from pypdf import PdfReader
        from docx import Document
        for number, (path, text) in masters().items():
            with self.subTest(doc=number):
                want = _squash(_stamp(number, tp.parse(text)["version"], tp.doc_hash(text)))
                pdf = FOLDER / "pdf" / (path.stem + ".pdf")
                word = FOLDER / "word" / (path.stem + ".docx")
                self.assertTrue(pdf.is_file())
                self.assertTrue(word.is_file())
                pages = PdfReader(str(pdf)).pages
                self.assertTrue(pages)
                for n, page in enumerate(pages, 1):
                    self.assertIn(want, _squash(page.extract_text() or ""), "PDF page %d" % n)
                doc = Document(str(word))
                alltext = "\n".join(p.text for p in doc.paragraphs)
                for s in doc.sections:
                    alltext += "\n" + "\n".join(p.text for p in s.footer.paragraphs)
                self.assertIn(want, _squash(alltext))

    def _check(self, folder=None):
        cmd = [sys.executable, "-B", str(EXPORT), "--check"]
        if folder:
            cmd += ["--folder", str(folder)]
        return subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=300)

    def test_check_passes_on_the_real_folder(self):
        result = self._check()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_check_catches_a_stale_and_a_missing_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "procedures"
            shutil.copytree(FOLDER, work)
            self.assertEqual(self._check(work).returncode, 0)
            # one character of one master changes: its copies are stale
            target = work / TABLE["AP-01"][0]
            text = target.read_text(encoding="utf-8")
            target.write_text(text.replace("Synthetic", "Synthetix", 1), encoding="utf-8", newline="")
            self.assertNotEqual(text, target.read_text(encoding="utf-8"))
            result = self._check(work)
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn(TABLE["AP-01"][0].replace(".md", ""), result.stdout)
            target.write_text(text, encoding="utf-8", newline="")
            self.assertEqual(self._check(work).returncode, 0)
            # one Word copy is deleted
            gone = work / "word" / TABLE["HR-01"][0].replace(".md", ".docx")
            gone.unlink()
            result = self._check(work)
            self.assertEqual(result.returncode, 1, result.stdout)
            self.assertIn(gone.name, result.stdout)


class Refusals(unittest.TestCase):
    def refuses(self, text, *words):
        with self.assertRaises(tp.ProcedureError) as ctx:
            tp.parse(text)
        sentence = str(ctx.exception)
        self.assertTrue(sentence.strip())
        self.assertTrue(sentence.rstrip().endswith((".", ")")), sentence)
        for w in words:
            self.assertIn(w, sentence)

    def test_the_good_document_parses(self):
        doc = tp.parse(good_doc())
        self.assertEqual([s["id"] for s in doc["sections"]], ["1", "1.1", "2"])
        self.assertEqual(doc["version"], 1)

    def test_missing_field(self):
        self.refuses(good_doc().replace("| Approver | Managing director |\n", ""), "Approver")

    def test_fields_in_another_order(self):
        text = good_doc().replace("| Owner | Quality assurance manager |\n| Approver | Managing director |\n",
                                  "| Approver | Managing director |\n| Owner | Quality assurance manager |\n")
        self.refuses(text, "order")

    def test_empty_field(self):
        self.refuses(good_doc(Status=""), "Status")

    def test_version_not_whole(self):
        for bad in ("1.5", "v1", "one", "-1"):
            with self.subTest(version=bad):
                self.refuses(good_doc(Version=bad), "version")

    def test_bad_date(self):
        for bad in ("17/11/2026", "2026-13-01", "2026-11-31", "tomorrow"):
            with self.subTest(date=bad):
                self.refuses(good_doc(**{"Effective date": bad}), "date")
        self.refuses(good_doc(**{"Review date": "2027-1-1"}), "date")

    def test_gap_in_sections(self):
        self.refuses(good_doc().replace("## 2. Second", "## 3. Second"), "gap")
        self.refuses(good_doc().replace("### 1.1 Sub", "### 1.2 Sub"), "gap")

    def test_heading_of_a_wrong_form(self):
        for bad in ("## Unnumbered", "#### 1.1.1 Deep", "## 2 Second", "### Sub"):
            with self.subTest(heading=bad):
                self.refuses(good_doc().replace("## 2. Second", bad))

    def test_no_change_log_and_change_log_not_last(self):
        text = good_doc()
        cut = text.index("## Change log")
        self.refuses(text[:cut], "Change log")
        self.refuses(text + "\n## 3. After\n\nText.\n", "Change log")

    def test_number_or_title_differs(self):
        self.refuses(good_doc().replace("# XX-01 A test", "# XX-02 A test", 1), "number")
        self.refuses(good_doc().replace("# XX-01 A test document", "# XX-01 Another title", 1), "title")

    def test_not_text_and_bom(self):
        self.refuses(None)
        self.refuses("﻿" + good_doc())

    def test_two_files_of_the_same_number(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "XX-01-a.md").write_text(good_doc(), encoding="utf-8")
            (Path(tmp) / "XX-01-b.md").write_text(good_doc(), encoding="utf-8")
            with self.assertRaises(tp.ProcedureError) as ctx:
                tp.list_docs(tmp)
            self.assertIn("XX-01", str(ctx.exception))

    def test_list_docs_names_the_bad_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "XX-01-a.md").write_text(good_doc(Version="x"), encoding="utf-8")
            with self.assertRaises(tp.ProcedureError) as ctx:
                tp.list_docs(tmp)
            self.assertIn("XX-01-a.md", str(ctx.exception))


class Containment(unittest.TestCase):
    BAD = ["../x", "RP-01/../../x", "..\\RP-01", "RP-01\n", "", None, "A" * 300, "rp-01",
           "RP-01 ", "RP-1", 1]
    UNKNOWN = "RP-99"       # well formed: the folder is listed, but only the folder

    def watch(self):
        opened = []
        real_open, real_io_open = builtins.open, io.open
        real_listdir, real_scandir = os.listdir, os.scandir

        def rec(real, label):
            def wrapper(path, *a, **k):
                opened.append((label, str(path)))
                return real(path, *a, **k)
            return wrapper
        patches = [mock.patch.object(builtins, "open", rec(real_open, "open")),
                   mock.patch.object(io, "open", rec(real_io_open, "io.open")),
                   mock.patch.object(os, "listdir", rec(real_listdir, "listdir")),
                   mock.patch.object(os, "scandir", rec(real_scandir, "scandir"))]
        return opened, patches

    def inside(self, opened):
        base = str(FOLDER.resolve()).lower()
        for label, path in opened:
            resolved = str(Path(path).resolve()).lower()
            self.assertTrue(resolved == base or resolved.startswith(base + os.sep),
                            "%s touched %s" % (label, path))

    def test_read_doc_refuses_bad_numbers_without_touching_a_file(self):
        for bad in self.BAD:
            opened, patches = self.watch()
            with patches[0], patches[1], patches[2], patches[3]:
                with self.assertRaises(tp.ProcedureError, msg=repr(bad)):
                    tp.read_doc(bad)
            self.assertEqual(opened, [], repr(bad))

    def test_read_section_refuses_bad_numbers_and_sections(self):
        for bad in self.BAD:
            opened, patches = self.watch()
            with patches[0], patches[1], patches[2], patches[3]:
                with self.assertRaises(tp.ProcedureError, msg=repr(bad)):
                    tp.read_section(bad, "1")
            self.assertEqual(opened, [], repr(bad))
        for bad in ("../x", "4\n", "", None, "4.", ".4", "4.3.2", "A" * 300, "99", "4.99", "x", 4):
            opened, patches = self.watch()
            with patches[0], patches[1], patches[2], patches[3]:
                with self.assertRaises(tp.ProcedureError, msg=repr(bad)):
                    tp.read_section("RP-01", bad)
            self.inside(opened)

    def test_files_come_only_from_the_folder(self):
        opened, patches = self.watch()
        with patches[0], patches[1], patches[2], patches[3]:
            with self.assertRaises(tp.ProcedureError):
                tp.read_doc(self.UNKNOWN)
            with self.assertRaises(tp.ProcedureError):
                tp.read_section(self.UNKNOWN, "1")
            tp.read_section("RP-01", "4.1")
        self.assertTrue(opened)
        self.inside(opened)


class Content(unittest.TestCase):
    def test_wording_rules(self):
        for number, (path, text) in masters().items():
            for n, line in enumerate(norm(text).split("\n"), 1):
                where = "%s line %d: %s" % (path.name, n, line.strip()[:100])
                if re.search(r"positive", line, re.I):
                    self.assertIn("never", line.lower(), where)
                self.assertNotRegex(line, r"(?i)QA director|quality director", where)
                self.assertNotRegex(line, r"@", where)
                stripped = re.sub(r"\d{4}-\d{2}-\d{2}", "", line)
                stripped = re.sub(r"[0-9a-f]{64}", "", stripped)
                self.assertNotRegex(stripped, r"(?<![\w.§])\+?\d[\d ()\-]{6,}\d(?![\w])", where)
                self.assertNotRegex(
                    line, r"\b(?:BRCGS|IFS|FSSC)\b[^.\n]{0,40}?(?:\b(?:clause|section|article)\s+\d|§\s*\d|\b\d+\.\d+)",
                    where)

    def test_the_exact_detected_wording_is_in_rp01(self):
        self.assertIn("detected · first lab test, not confirmed yet", norm(masters()["RP-01"][1]))

    def test_no_master_holds_the_id_of_a_record(self):
        pattern = re.compile(r"S-26-\d+|L26\d{4}[AB]|CASE/|F-0\d{3}|\b(?:SL|LN|GR)-\d|HALL-[A-Z]")
        for key, (_, text) in masters().items():
            text = re.sub(r"```.*?```", "", norm(text), flags=re.S) if key == "NT-01" else norm(text)
            with self.subTest(master=key):
                self.assertIsNone(pattern.search(text), "a record id in %s" % key)
                # the Supervisor's own id finder must agree: only document numbers (XX-01) come out
                sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
                from agents.twin_agents import supervisor as sv
                found = [t for t in sv.record_ids(text) if not re.fullmatch(r"[A-Z]{2}-\d{2}", t)]
                self.assertEqual(found, [], "the Supervisor's id finder sees a record id in %s" % key)


def nt01_wordings():
    """(names in order, {name: block text}) read from NT-01 line by line."""
    lines = norm(masters()["NT-01"][1]).split("\n")
    names, blocks = [], {}
    i = 0
    while i < len(lines):
        if lines[i].startswith("```"):
            j = i - 1
            while j >= 0 and not lines[j].strip():
                j -= 1
            m = re.fullmatch(r"Wording `([A-Za-z0-9_]+)`:", lines[j]) if j >= 0 else None
            if not m:
                raise AssertionError("fenced block at line %d has no 'Wording `NAME`:' line before it" % (i + 1))
            k = i + 1
            while not lines[k].startswith("```"):
                k += 1
            names.append(m.group(1))
            blocks[m.group(1)] = "\n".join(lines[i + 1:k])
            i = k
        i += 1
    return names, blocks


def code_constant(path, name):
    tree = ast.parse(Path(path).read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            try:
                return ast.literal_eval(node.value)
            except ValueError:
                return None
    raise AssertionError("%s not found in %s" % (name, path))


class Wordings(unittest.TestCase):
    def test_nt01_is_readable_by_a_program(self):
        names, blocks = nt01_wordings()
        self.assertEqual(len(names), len(set(names)), "duplicate names")
        for name in names:
            self.assertRegex(name, r"^[A-Z_]+$")
        for need in ("SUSPECT_MEANING", "REPORT_BACK", "CONSUMER_CONTACT", "SENDER_LINE"):
            self.assertIn(need, names)

    def test_blocks_equal_the_constants_in_code(self):
        # Wave 5, task 5D: the agents no longer write these words in code; they read them from NT-01
        # (agents/twin_agents/wording.py). The constants they use are still equal to the blocks read here.
        _, blocks = nt01_wordings()
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        from agents.twin_agents import recall_coordination, regulatory_notification
        for name, module in (("SUSPECT_MEANING", regulatory_notification), ("CONSUMER_CONTACT", regulatory_notification),
                             ("REPORT_BACK", recall_coordination)):
            with self.subTest(name=name):
                value = getattr(module, name)
                self.assertIsInstance(value, str)
                self.assertEqual(blocks[name], value)


if __name__ == "__main__":
    unittest.main()
