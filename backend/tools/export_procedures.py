"""Make the PDF and the Word copy of each controlled document (procedures/*.md).

    python -B backend/tools/export_procedures.py            make the copies that are missing or stale
    python -B backend/tools/export_procedures.py --force    rewrite every copy
    python -B backend/tools/export_procedures.py --check    write nothing; exit 1 if a copy is missing or stale
    (--folder PATH works on another folder of masters, for tests)

The Markdown file is the master. Every page of each copy carries, in its footer, the stamp
    Copy of <Number> version <Version> · master SHA-256 <hash>
and the Word copy also ends with that line as its last paragraph, so a test can read it as text.
The header is read by twin_procedures.parse and the hash by twin_procedures.doc_hash, never a
second way. A master that does not parse is named with its fault, nothing is written for it,
and the script ends with exit code 1.

The two copies are drawn from one walk over the Markdown blocks (headings, paragraphs, lists,
tables, fenced blocks): HTML printed to PDF by Chromium through Playwright, and Word through
python-docx. The --check reads the PDF text back with pypdf.
Playwright runs in a child process that is ended once it has printed: on this machine its
shutdown (browser.close, the driver's stop) can hang after the PDFs are written.
"""
import argparse
import html
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import tempfile
import threading

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "twin"))
import twin_procedures as tp  # noqa: E402

STAMP_PATTERN = re.compile(r"Copy of (\S+) version ([0-9]+) · master SHA-256 ([0-9a-f]{64})")
FONT = "Arial"
MONO = "Consolas"


def stamp_line(number, version, digest):
    """The stamp every copy carries."""
    return f"Copy of {number} version {version} · master SHA-256 {digest}"


# ---------------------------------------------------------------- the Markdown blocks

_LIST_ITEM = re.compile(r"( *)([-*+]|[0-9]+\.) (.*)")
_TABLE_SEP = re.compile(r"\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?")


def _row_cells(line):
    inner = line.strip()
    if inner.startswith("|"):
        inner = inner[1:]
    if inner.endswith("|"):
        inner = inner[:-1]
    return [cell.strip() for cell in inner.split("|")]


def blocks(text):
    """The Markdown blocks of a document, in order.

    Each block is one of: ("heading", level, text), ("para", text),
    ("list", [(depth, ordered, marker, text), ...]), ("table", [header cells, row cells ...]),
    ("code", text).
    """
    lines = tp._normalise(text).split("\n")
    out = []
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if not stripped:
            i += 1
            continue
        if stripped[:3] in ("```", "~~~"):
            marker = stripped[:3]
            i += 1
            body = []
            while i < len(lines) and not lines[i].strip().startswith(marker):
                body.append(lines[i])
                i += 1
            out.append(("code", "\n".join(body)))
            i += 1
            continue
        heading = re.fullmatch(r"(#{1,6}) (.*)", stripped)
        if heading:
            out.append(("heading", len(heading.group(1)), heading.group(2).strip()))
            i += 1
            continue
        if stripped.startswith("|") and i + 1 < len(lines) and _TABLE_SEP.fullmatch(lines[i + 1].strip()):
            rows = [_row_cells(line)]
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(_row_cells(lines[i]))
                i += 1
            out.append(("table", rows))
            continue
        if _LIST_ITEM.fullmatch(line):
            items = []
            while i < len(lines) and lines[i].strip():
                item = _LIST_ITEM.fullmatch(lines[i])
                if item:
                    depth = min(len(item.group(1)) // 2, 2)
                    marker = item.group(2)
                    items.append([depth, marker[0].isdigit(), marker, item.group(3).strip()])
                elif items:
                    items[-1][3] += " " + lines[i].strip()
                i += 1
            out.append(("list", [tuple(item) for item in items]))
            continue
        para = []
        while i < len(lines) and lines[i].strip():
            nxt = lines[i].strip()
            if para and (nxt.startswith("#") or nxt[:3] in ("```", "~~~") or _LIST_ITEM.fullmatch(lines[i])
                         or nxt.startswith("|")):
                break
            para.append(nxt)
            i += 1
        out.append(("para", " ".join(para)))
    return out


_INLINE = re.compile(r"(`[^`]+`)|(\*\*[^*]+\*\*)|(\*[^*\s][^*]*\*)|(\[[^\]]+\]\([^)]+\))")


def inline_runs(text):
    """Split a line of text into (kind, text) runs: kind is "text", "code", "bold" or "italic"."""
    runs = []
    pos = 0
    for m in _INLINE.finditer(text):
        if m.start() > pos:
            runs.append(("text", text[pos:m.start()]))
        token = m.group(0)
        if m.group(1):
            runs.append(("code", token[1:-1]))
        elif m.group(2):
            runs.append(("bold", token[2:-2]))
        elif m.group(3):
            runs.append(("italic", token[1:-1]))
        else:
            runs.append(("text", token[1:token.index("]")]))
        pos = m.end()
    if pos < len(text):
        runs.append(("text", text[pos:]))
    return runs


# ---------------------------------------------------------------- HTML, printed to PDF

_TAGS = {"text": ("", ""), "code": ("<code>", "</code>"), "bold": ("<strong>", "</strong>"),
         "italic": ("<em>", "</em>")}

CSS = f"""
@page {{ size: A4; }}
body {{ font-family: {FONT}, "Helvetica Neue", Helvetica, sans-serif; font-size: 10.5pt;
       line-height: 1.4; color: #111; margin: 0; }}
h1 {{ font-size: 17pt; margin: 0 0 10pt; }}
h2 {{ font-size: 13pt; margin: 14pt 0 5pt; }}
h3 {{ font-size: 11pt; margin: 10pt 0 4pt; }}
p {{ margin: 0 0 6pt; }}
ul, ol {{ margin: 0 0 6pt; padding-left: 18pt; }}
li {{ margin: 0 0 2pt; }}
table {{ border-collapse: collapse; margin: 4pt 0 10pt; width: 100%; }}
th, td {{ border: 0.6pt solid #888; padding: 3pt 6pt; text-align: left; vertical-align: top; }}
th {{ background: #eee; }}
code, pre {{ font-family: {MONO}, "Courier New", monospace; font-size: 9pt; }}
pre {{ background: #f4f4f4; padding: 6pt; white-space: pre-wrap; margin: 0 0 8pt; }}
h2, h3 {{ break-after: avoid; }}
tr, li {{ break-inside: avoid; }}
"""


def _html_inline(text):
    return "".join(_TAGS[kind][0] + html.escape(part) + _TAGS[kind][1]
                   for kind, part in inline_runs(text))


def to_html(text, title):
    """The whole document as one HTML page."""
    parts = []
    for block in blocks(text):
        kind = block[0]
        if kind == "heading":
            level = min(block[1], 6)
            parts.append(f"<h{level}>{_html_inline(block[2])}</h{level}>")
        elif kind == "para":
            parts.append(f"<p>{_html_inline(block[1])}</p>")
        elif kind == "code":
            parts.append(f"<pre>{html.escape(block[1])}</pre>")
        elif kind == "table":
            rows = block[1]
            head = "".join(f"<th>{_html_inline(c)}</th>" for c in rows[0])
            body = "".join("<tr>" + "".join(f"<td>{_html_inline(c)}</td>" for c in row) + "</tr>"
                           for row in rows[1:])
            parts.append(f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>")
        elif kind == "list":
            parts.append(_html_list(block[1]))
    return (f"<!doctype html><html><head><meta charset='utf-8'><title>{html.escape(title)}</title>"
            f"<style>{CSS}</style></head><body>{''.join(parts)}</body></html>")


def _html_list(items):
    out, open_tags = [], []
    for depth, ordered, _, text in items:
        tag = "ol" if ordered else "ul"
        while len(open_tags) > depth + 1:
            out.append(f"</li></{open_tags.pop()}>")
        if len(open_tags) == depth + 1:
            out.append("</li>")
        while len(open_tags) < depth + 1:
            out.append(f"<{tag}>")
            open_tags.append(tag)
        out.append(f"<li>{_html_inline(text)}")
    while open_tags:
        out.append(f"</li></{open_tags.pop()}>")
    return "".join(out)


def _footer(stamp):
    return (f"<div style='width:100%; font-family:{FONT}, sans-serif; font-size:7.5px; color:#444;"
            f" padding:0 14mm; text-align:center;'>"
            f"<div>{html.escape(stamp)}</div>"
            f"<div>Page <span class='pageNumber'></span> of <span class='totalPages'></span></div></div>")


def _print_jobs(job_file):
    """Child process: print each job {html, pdf, stamp} with Chromium; say "printed <n>" after each.

    It runs in its own process because on this machine Playwright can hang while it shuts
    down (browser.close or the driver's stop), after the PDFs are written; the parent then
    ends this process and its browser.
    """
    from playwright.sync_api import sync_playwright
    jobs = json.loads(Path(job_file).read_text(encoding="utf-8"))
    with sync_playwright() as play:
        browser = play.chromium.launch()
        for n, job in enumerate(jobs):
            page = browser.new_page()
            page.set_content(Path(job["html"]).read_text(encoding="utf-8"), wait_until="load")
            page.pdf(path=job["pdf"], format="A4", print_background=True, display_header_footer=True,
                     header_template="<span></span>", footer_template=_footer(job["stamp"]),
                     margin={"top": "18mm", "bottom": "22mm", "left": "18mm", "right": "18mm"})
            page.close()
            print(f"printed {n}", flush=True)
        print("all printed", flush=True)
        browser.close()


def _end_process_tree(proc):
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
    else:
        proc.kill()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        pass


def print_pdfs(jobs, timeout_per_doc=60):
    """Print the PDFs in a child process; return the set of job indexes that were printed.

    Each job is {html: text, pdf: path, stamp}. The child is ended (with its browser) once it
    has printed everything, or when it says nothing for timeout_per_doc seconds.
    """
    with tempfile.TemporaryDirectory(prefix="export-procedures-") as tmp:
        listed = []
        for n, job in enumerate(jobs):
            page = Path(tmp) / f"{n}.html"
            page.write_text(job["html"], encoding="utf-8")
            listed.append({"html": str(page), "pdf": str(job["pdf"]), "stamp": job["stamp"]})
        job_file = Path(tmp) / "jobs.json"
        job_file.write_text(json.dumps(listed), encoding="utf-8")
        proc = subprocess.Popen([sys.executable, "-B", str(Path(__file__).resolve()), "--print-jobs",
                                 str(job_file)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, encoding="utf-8", errors="replace")
        lines = queue.Queue()
        threading.Thread(target=lambda: [lines.put(l) for l in proc.stdout] + [lines.put(None)],
                         daemon=True).start()
        printed, said = set(), []
        try:
            while True:
                try:
                    line = lines.get(timeout=timeout_per_doc)
                except queue.Empty:
                    said.append(f"(no word from the printer for {timeout_per_doc} s)")
                    break
                if line is None:
                    break
                line = line.strip()
                if line.startswith("printed "):
                    printed.add(int(line.split()[1]))
                elif line == "all printed":
                    try:
                        proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        pass
                    break
                elif line:
                    said.append(line)
        finally:
            _end_process_tree(proc)
        if len(printed) < len(jobs) and said:
            print("The PDF printer said: " + " | ".join(said[-8:]))
        return printed


# ---------------------------------------------------------------- Word

def _docx_runs(paragraph, text, size=None):
    from docx.shared import Pt
    for kind, part in inline_runs(text):
        run = paragraph.add_run(part)
        if kind == "code":
            run.font.name = MONO
        elif kind == "bold":
            run.bold = True
        elif kind == "italic":
            run.italic = True
        if size:
            run.font.size = Pt(size)


def write_docx(text, title, stamp, target):
    """Write the Word copy: the same blocks, the stamp in the footer of every page and as the
    last paragraph of the body."""
    from docx import Document
    from docx.shared import Cm, Pt

    doc = Document()
    doc.core_properties.title = title
    section = doc.sections[0]
    section.page_width, section.page_height = Cm(21.0), Cm(29.7)
    for side in ("left_margin", "right_margin"):
        setattr(section, side, Cm(1.8))
    section.top_margin, section.bottom_margin = Cm(1.8), Cm(2.0)
    normal = doc.styles["Normal"]
    normal.font.name = FONT
    normal.font.size = Pt(10.5)
    for name in ("Title", "Heading 1", "Heading 2", "Heading 3"):
        doc.styles[name].font.name = FONT

    for block in blocks(text):
        kind = block[0]
        if kind == "heading":
            _docx_runs(doc.add_heading(level=min(block[1], 9)), block[2])
        elif kind == "para":
            _docx_runs(doc.add_paragraph(), block[1])
        elif kind == "code":
            para = doc.add_paragraph()
            para.paragraph_format.left_indent = Cm(0.5)
            for k, line in enumerate(block[1].split("\n")):
                run = para.add_run(line)
                run.font.name = MONO
                run.font.size = Pt(9)
                if k < len(block[1].split("\n")) - 1:
                    run.add_break()
        elif kind == "table":
            rows = block[1]
            width = max(len(row) for row in rows)
            table = doc.add_table(rows=len(rows), cols=width)
            table.style = "Table Grid"
            for r, row in enumerate(rows):
                for c in range(width):
                    cell = table.cell(r, c)
                    _docx_runs(cell.paragraphs[0], row[c] if c < len(row) else "")
                    if r == 0:
                        for run in cell.paragraphs[0].runs:
                            run.bold = True
            doc.add_paragraph()
        elif kind == "list":
            for depth, ordered, marker, item in block[1]:
                if ordered:
                    para = doc.add_paragraph()
                    para.paragraph_format.left_indent = Cm(0.63 * (depth + 1))
                    para.paragraph_format.first_line_indent = Cm(-0.63)
                    para.add_run(marker + "\t")
                else:
                    para = doc.add_paragraph(style="List Bullet" if depth == 0 else
                                             f"List Bullet {min(depth + 1, 3)}")
                _docx_runs(para, item)

    footer = section.footer.paragraphs[0]
    footer.text = stamp
    for run in footer.runs:
        run.font.size = Pt(7.5)
    doc.add_paragraph(stamp)
    tmp = target.with_name(target.name + ".tmp")
    doc.save(str(tmp))
    os.replace(tmp, target)


# ---------------------------------------------------------------- reading the stamps back

def pdf_stamps(path):
    """The stamp found on each page of a PDF (None for a page without one)."""
    from pypdf import PdfReader
    found = []
    for page in PdfReader(str(path)).pages:
        match = STAMP_PATTERN.search(page.extract_text() or "")
        found.append(match.group(0) if match else None)
    return found


def docx_stamps(path):
    """(the stamp in each section's footer, the last paragraph of the body) of a Word file."""
    from docx import Document
    doc = Document(str(path))
    footers = []
    for section in doc.sections:
        text = "\n".join(p.text for p in section.footer.paragraphs)
        match = STAMP_PATTERN.search(text)
        footers.append(match.group(0) if match else None)
    last = doc.paragraphs[-1].text if doc.paragraphs else ""
    return footers, last


# ---------------------------------------------------------------- the run

def _masters(folder):
    """Each master as (path, parsed or None, text, fault or None)."""
    out = []
    for path in sorted(Path(folder).glob("*.md")):
        with open(path, encoding="utf-8", newline="") as handle:
            text = handle.read()
        try:
            out.append((path, tp.parse(text), text, None))
        except tp.ProcedureError as fault:
            out.append((path, None, text, str(fault)))
    return out


def _pdf_fault(pdf, want, folder):
    """Why a PDF copy is not current (missing or stale), or None."""
    if not pdf.is_file():
        return f"{pdf.relative_to(folder)}: the PDF copy is missing."
    try:
        stamps = pdf_stamps(pdf)
    except Exception as error:  # a broken file is a fault, not a crash
        stamps = [f"unreadable ({error})"]
    bad = [i + 1 for i, s in enumerate(stamps) if s != want]
    if not stamps or bad:
        return (f"{pdf.relative_to(folder)}: the stamp is not the master's current version "
                f"and hash on page(s) {bad or [1]}.")
    return None


def _word_fault(word, want, folder):
    """Why a Word copy is not current (missing or stale), or None."""
    if not word.is_file():
        return f"{word.relative_to(folder)}: the Word copy is missing."
    try:
        footers, last = docx_stamps(word)
    except Exception as error:
        footers, last = [f"unreadable ({error})"], ""
    if any(f != want for f in footers) or last != want:
        return f"{word.relative_to(folder)}: the stamp is not the master's current version and hash."
    return None


def check(folder):
    """Return the list of faults: a master that does not parse, a copy missing or stale."""
    faults = []
    for path, parsed, text, fault in _masters(folder):
        if fault:
            faults.append(f"{path.name}: the master does not parse: {fault}")
            continue
        want = stamp_line(parsed["number"], parsed["version"], tp.doc_hash(text))
        for fault in (_pdf_fault(folder / "pdf" / (path.stem + ".pdf"), want, folder),
                      _word_fault(folder / "word" / (path.stem + ".docx"), want, folder)):
            if fault:
                faults.append(fault)
    return faults


def export(folder, force=False):
    """Write the copies that are missing or stale (all with force); return the list of faults.

    A copy that already carries the master's current version and hash is left untouched, so
    its bytes (and git) do not change.
    """
    faults = []
    masters = _masters(folder)
    good = [m for m in masters if not m[3]]
    for path, _, _, fault in masters:
        if fault:
            faults.append(f"{path.name}: the master does not parse, nothing written for it: {fault}")
    if not good:
        return faults
    (folder / "pdf").mkdir(exist_ok=True)
    (folder / "word").mkdir(exist_ok=True)
    jobs, current = [], 0
    for path, parsed, text, _ in good:
        stamp = stamp_line(parsed["number"], parsed["version"], tp.doc_hash(text))
        title = f"{parsed['number']} {parsed['title']}"
        pdf = folder / "pdf" / (path.stem + ".pdf")
        word = folder / "word" / (path.stem + ".docx")
        need_pdf = force or _pdf_fault(pdf, stamp, folder) is not None
        need_word = force or _word_fault(word, stamp, folder) is not None
        current += (not need_pdf) + (not need_word)
        if need_word:
            write_docx(text, title, stamp, word)
            print(f"{path.name}: written {word.relative_to(folder)} ({stamp})")
        if need_pdf:
            jobs.append({"path": path, "title": title, "stamp": stamp, "target": pdf,
                         "html": to_html(text, title), "pdf": pdf.with_name(pdf.name + ".tmp")})
    written = len([1 for m in good]) * 2 - current
    printed = print_pdfs(jobs) if jobs else set()
    for n, job in enumerate(jobs):
        path, pdf = job["path"], job["target"]
        if n not in printed:
            Path(job["pdf"]).unlink(missing_ok=True)
            faults.append(f"{path.name}: the PDF copy could not be printed; nothing written for it.")
            written -= 1
            continue
        os.replace(job["pdf"], pdf)
        print(f"{path.name}: written {pdf.relative_to(folder)} ({job['stamp']})")
    print(f"{written} copies written, {current} already current.")
    return faults


def main(argv=None):
    try:
        sys.stdout.reconfigure(errors="replace")
    except AttributeError:
        pass
    parser = argparse.ArgumentParser(description="Make or check the PDF and Word copies of procedures/*.md.")
    parser.add_argument("--check", action="store_true", help="write nothing; exit 1 if a copy is missing or stale")
    parser.add_argument("--force", action="store_true", help="rewrite every copy, even if current")
    parser.add_argument("--folder", default=str(tp.FOLDER), help="the folder of masters (default: procedures/)")
    parser.add_argument("--print-jobs", help=argparse.SUPPRESS)   # the child process that prints PDFs
    args = parser.parse_args(argv)
    if args.print_jobs:
        _print_jobs(args.print_jobs)
        return 0
    folder = Path(args.folder).resolve()
    if not folder.is_dir():
        print(f"The folder of masters {folder} does not exist.")
        return 1
    faults = check(folder) if args.check else export(folder, force=args.force)
    for fault in faults:
        print(fault)
    if args.check and not faults:
        print(f"All copies in {folder} carry the current version and hash of their master.")
    return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
