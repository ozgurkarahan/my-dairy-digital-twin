"""The dairy's controlled documents (the folder procedures/): read, check and quote them.

Markdown is the master. Each document has a fixed form (see
tests/_out/supervisor/briefs/procedures-format.md): a first line "# <Number> <Title>", a header
table of eight fields, numbered sections "## N. Title" and subsections "### N.M Title", and a
last section "## Change log". This module reads that form strictly and refuses anything else
with a plain sentence, so that the server, the loader of the executable definition and the
agents' reading tool all see the same document.

Standard library only. Every function takes an optional folder= that replaces the default
folder, for tests.
"""
import hashlib
import os
import re
from datetime import date
from pathlib import Path

try:
    from . import twin_paths as _paths
except ImportError:
    import twin_paths as _paths

FOLDER = _paths.PROCEDURES      # procedures/ under the twin's root, or TWIN_PROCEDURES

FIELDS = ("Number", "Title", "Version", "Status", "Owner", "Approver",
          "Effective date", "Review date")

NUMBER_PATTERN = re.compile(r"[A-Z]{2}-[0-9]{2}")
SECTION_PATTERN = re.compile(r"[0-9]{1,3}(\.[0-9]{1,3})?")     # review 2K F3: bounded, ASCII digits
_DATE_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_FIRST_LINE = re.compile(r"# (\S+) (\S.*)")
_HEADING = re.compile(r"#{1,6}(\s|$)")
_SECTION = re.compile(r"## ([0-9]+)\. (\S.*)")
_SUBSECTION = re.compile(r"### ([0-9]+)\.([0-9]+) (\S.*)")
_TABLE_ROW = re.compile(r"\|(.*)\|")
_CROSS_REF = re.compile(r"\b([A-Z]{2}-[0-9]{2}) §([0-9]+(?:\.[0-9]+)?)(?![0-9])")


class ProcedureError(ValueError):
    """A document that does not have the fixed form, or a reference that does not resolve."""


def _normalise(text):
    """The text with every line end written as "\\n"."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _cells(line):
    """The cells of one table row, stripped, or None when the line is not a table row."""
    match = _TABLE_ROW.fullmatch(line.strip())
    if not match:
        return None
    return [cell.strip() for cell in match.group(1).split("|")]


def _read_header(lines, start):
    """Read the header table that starts at or after line `start`; return (fields, next line)."""
    i = start
    while i < len(lines) and not lines[i].strip():
        i += 1
    if i >= len(lines) or _cells(lines[i]) != ["Field", "Value"]:
        raise ProcedureError("The header table is missing: after the first line a table "
                             "'| Field | Value |' is expected.")
    i += 1
    if i >= len(lines) or not re.fullmatch(r"\|\s*:?-+:?\s*\|\s*:?-+:?\s*\|", lines[i].strip()):
        raise ProcedureError("The header table has no separator line '|---|---|' under "
                             "'| Field | Value |'.")
    i += 1
    rows = []
    while i < len(lines) and lines[i].strip().startswith("|"):
        cells = _cells(lines[i])
        if cells is None or len(cells) != 2:
            raise ProcedureError(f"The header table has a row that is not two cells: "
                                 f"'{lines[i].strip()}'.")
        rows.append(cells)
        i += 1
    names = [name for name, _ in rows]
    for field in FIELDS:
        if field not in names:
            raise ProcedureError(f"The header table lacks the field '{field}'.")
    for name in names:
        if name not in FIELDS:
            raise ProcedureError(f"The header table has a field that is not allowed: '{name}'.")
        if names.count(name) > 1:
            raise ProcedureError(f"The header table has the field '{name}' twice.")
    if tuple(names) != FIELDS:
        raise ProcedureError("The header table has its fields in another order; the order is: "
                             + ", ".join(FIELDS) + ".")
    values = dict(rows)
    for field in FIELDS:
        if not values[field]:
            raise ProcedureError(f"The header field '{field}' is empty.")
    return values, i


def parse(text):
    """Read one document and check its form.

    Returns {number, title, version (int), status, owner, approver, effective_date,
    review_date, sections, change_log}. Each section is {id: "4" or "4.3", level: 1 or 2,
    title, text}; its text runs from its heading line to just before the next heading of the
    same or a higher level (so "4" holds its subsections, "4.3" is that subsection alone),
    with trailing blank lines left out. change_log is the text under "## Change log".
    Raises ProcedureError with a plain sentence when the form is not kept.
    """
    if not isinstance(text, str):
        raise ProcedureError("A document must be given as text.")
    if text.startswith("﻿"):
        raise ProcedureError("The document starts with a byte order mark; save it as UTF-8 "
                             "without one.")
    lines = _normalise(text).split("\n")

    first = _FIRST_LINE.fullmatch(lines[0].rstrip())
    if not first:
        raise ProcedureError("The first line is not '# <Number> <Title>'.")
    number, title = first.group(1), first.group(2).strip()
    if not NUMBER_PATTERN.fullmatch(number):
        raise ProcedureError(f"The number '{number}' on the first line is not two capital "
                             f"letters, a hyphen and two digits (for example RP-01).")

    header, body_start = _read_header(lines, 1)
    if header["Number"] != number:
        raise ProcedureError(f"The number differs between the first line ('{number}') and the "
                             f"header table ('{header['Number']}').")
    if header["Title"] != title:
        raise ProcedureError(f"The title differs between the first line ('{title}') and the "
                             f"header table ('{header['Title']}').")
    if not re.fullmatch(r"[0-9]+", header["Version"]):
        raise ProcedureError(f"The version '{header['Version']}' is not a whole number.")
    for field in ("Effective date", "Review date"):
        value = header[field]
        try:
            if not _DATE_PATTERN.fullmatch(value):
                raise ValueError
            date.fromisoformat(value)
        except ValueError:
            raise ProcedureError(f"The {field.lower()} '{value}' is not a date written "
                                 f"YYYY-MM-DD.") from None

    # Find the headings, outside fenced blocks.
    headings = []        # (line index, level, id, title)
    fence = None
    for i in range(body_start, len(lines)):
        line = lines[i]
        stripped = line.lstrip()
        marker = stripped[:3]
        if marker in ("```", "~~~"):
            if fence is None:
                fence = marker
            elif marker == fence:
                fence = None
            continue
        if fence is not None or not _HEADING.match(line):
            continue
        heading = line.rstrip()
        sec = _SECTION.fullmatch(heading)
        sub = _SUBSECTION.fullmatch(heading)
        if sec:
            headings.append((i, 1, sec.group(1), sec.group(2).strip()))
        elif sub:
            headings.append((i, 2, f"{sub.group(1)}.{sub.group(2)}", sub.group(3).strip()))
        elif heading == "## Change log":
            headings.append((i, 0, None, "Change log"))
        else:
            raise ProcedureError(f"The heading '{heading}' is not of an allowed form: "
                                 f"'## N. Title', '### N.M Title' or '## Change log'.")
    if fence is not None:
        raise ProcedureError("A fenced block (```) is opened and never closed.")

    logs = [h for h in headings if h[1] == 0]
    if not logs:
        raise ProcedureError("The section '## Change log' is missing.")
    if len(logs) > 1:
        raise ProcedureError("The section '## Change log' appears more than once.")
    if headings[-1][1] != 0:
        raise ProcedureError(f"The section '## Change log' is not the last section: "
                             f"'{lines[headings[-1][0]].rstrip()}' comes after it.")

    # Check the numbering: 1, 2, 3 ... and N.1, N.2 ... under section N.
    expected_section, expected_sub = 1, 1
    for _, level, ident, _ in headings[:-1]:
        if level == 1:
            if int(ident) != expected_section:
                raise ProcedureError(f"The section numbers have a gap or a wrong order: "
                                     f"section {ident} comes where section {expected_section} "
                                     f"was expected.")
            expected_section += 1
            expected_sub = 1
        else:
            major, minor = (int(part) for part in ident.split("."))
            current = expected_section - 1
            if current == 0 or major != current or minor != expected_sub:
                wanted = f"{current}.{expected_sub}" if current else "a section '## 1.'"
                raise ProcedureError(f"The section numbers have a gap or a wrong order: "
                                     f"subsection {ident} comes where {wanted} was expected.")
            expected_sub += 1

    sections = []
    for k, (start, level, ident, heading_title) in enumerate(headings[:-1]):
        end = next(h[0] for h in headings[k + 1:] if h[1] <= level)
        sections.append({
            "id": ident,
            "level": level,
            "title": heading_title,
            "text": "\n".join(lines[start:end]).rstrip(),
        })

    return {
        "number": number,
        "title": title,
        "version": int(header["Version"]),
        "status": header["Status"],
        "owner": header["Owner"],
        "approver": header["Approver"],
        "effective_date": header["Effective date"],
        "review_date": header["Review date"],
        "sections": sections,
        "change_log": "\n".join(lines[logs[0][0] + 1:]).strip(),
    }


def doc_hash(text):
    """SHA-256 (hex) of the text as UTF-8, with line ends written as "\\n" and no other change.

    A checkout that writes CRLF line ends gives the same hash as one that writes LF.
    """
    return hashlib.sha256(_normalise(text).encode("utf-8")).hexdigest()


def _folder(folder):
    return Path(folder) if folder is not None else FOLDER


def _read_text(path):
    with open(path, encoding="utf-8", newline="") as handle:
        return handle.read()


def _real(path):
    """The real path (links and junctions followed) as a comparable string: no \\\\?\\ prefix, case folded."""
    text = os.path.realpath(path)
    if text.startswith("\\\\?\\UNC\\"):
        text = "\\\\" + text[8:]
    elif text.startswith("\\\\?\\"):
        text = text[4:]
    return os.path.normcase(text)


def contained_file(path, folder=None):
    """True when path (written as the folder plus a relative part) is a regular file that is not a link and
    whose real path is the folder's real path plus that same relative part: no symbolic link or junction on
    the way, so nothing outside the folder (review 2K F4)."""
    place, path = _folder(folder), Path(path)
    try:
        relative = path.relative_to(place)
        if path.is_symlink() or not path.is_file():
            return False
        return _real(path) == os.path.normcase(os.path.join(_real(place), *relative.parts))
    except (OSError, ValueError):
        return False


def _load_all(folder):
    """Every document of the folder as (row, parsed, text), sorted by number."""
    place = _folder(folder)
    if not place.is_dir():
        raise ProcedureError(f"The folder of procedures '{place}' does not exist.")
    found = {}
    for path in sorted(place.glob("*.md")):
        if not path.is_file() and not path.is_symlink():
            continue
        if not contained_file(path, place):
            raise ProcedureError(f"{path.name}: the file is a link, or not a regular file inside the folder "
                                 f"of procedures; it is not read.")
        text = _read_text(path)
        try:
            parsed = parse(text)
        except ProcedureError as fault:
            raise ProcedureError(f"{path.name}: {fault}") from None
        number = parsed["number"]
        if number in found:
            raise ProcedureError(f"Two files carry the number {number}: "
                                 f"{found[number][0]['file']} and {path.name}.")
        row = {key: parsed[key] for key in ("number", "title", "version", "status", "owner",
                                            "approver", "effective_date", "review_date")}
        row["hash"] = doc_hash(text)
        row["file"] = path.name
        found[number] = (row, parsed, text)
    return [found[number] for number in sorted(found)]


def list_docs(folder=None):
    """One row per document of the folder, sorted by number.

    Each row: {number, title, version, status, owner, approver, effective_date, review_date,
    hash, file}; file is the file name only. Raises ProcedureError when a file does not
    parse (the sentence names the file) or when two files carry the same number.
    """
    return [row for row, _, _ in _load_all(folder)]


def _check_number(number):
    if not isinstance(number, str) or not NUMBER_PATTERN.fullmatch(number):
        raise ProcedureError("The document number is not two capital letters, a hyphen and two "
                             "digits (for example RP-01).")      # the value is not repeated (F3)


def read_doc(number, folder=None):
    """One document: the parsed document plus its hash and its whole text.

    The number is checked against a strict pattern before any file is touched, and the file
    is found by listing the folder, never by building a path from the number, so no value
    can reach a file outside the folder. Raises ProcedureError for an unknown number.
    """
    _check_number(number)
    for row, parsed, text in _load_all(folder):
        if row["number"] == number:
            return dict(parsed, hash=row["hash"], file=row["file"], text=text)
    raise ProcedureError(f"There is no document {number} in the folder of procedures.")


def read_section(number, section, folder=None):
    """One section or subsection of one document, exact text.

    Returns {number, title, version, hash, section, section_title, text}. The section id is
    "4" or "4.3". Raises ProcedureError for an id of another form, an unknown document or an
    unknown section.
    """
    _check_number(number)
    if not isinstance(section, str) or not SECTION_PATTERN.fullmatch(section):
        raise ProcedureError("The section is not a section number: '4' or '4.3' is expected, at most "
                             "three digits a part.")             # the value is not repeated (F3)
    doc = read_doc(number, folder)
    for item in doc["sections"]:
        if item["id"] == section:
            return {
                "number": doc["number"],
                "title": doc["title"],
                "version": doc["version"],
                "hash": doc["hash"],
                "section": item["id"],
                "section_title": item["title"],
                "text": item["text"],
            }
    raise ProcedureError(f"Document {number} has no section {section}.")


_WORDING = re.compile(r"Wording `([A-Z][A-Z0-9_]*)`:")


def wordings(number="NT-01", folder=None):
    """The named fixed wordings of one document (wave 5, task 5D: the notices' fixed words are read from NT-01 by
    code, no longer written in code). Each is a fenced block right after a line "Wording `NAME`:" (blank lines
    between allowed); its text is the block's lines, joined by a line end, exactly. Returns {name: text} in the
    document's order. Raises ProcedureError for a fenced block without its name line, an unclosed block, or a name
    given twice: a program must read the whole document, or nothing."""
    lines = _normalise(read_doc(number, folder)["text"]).split("\n")
    found, i = {}, 0
    while i < len(lines):
        if lines[i].startswith("```"):
            j = i - 1
            while j >= 0 and not lines[j].strip():
                j -= 1
            named = _WORDING.fullmatch(lines[j]) if j >= 0 else None
            if not named:
                raise ProcedureError(f"{number}: the fenced block at line {i + 1} has no line 'Wording `NAME`:' "
                                     f"before it.")
            k = i + 1
            while k < len(lines) and not lines[k].startswith("```"):
                k += 1
            if k == len(lines):
                raise ProcedureError(f"{number}: the fenced block at line {i + 1} is not closed.")
            if named.group(1) in found:
                raise ProcedureError(f"{number}: the wording {named.group(1)} is given twice.")
            found[named.group(1)] = "\n".join(lines[i + 1:k])
            i = k
        i += 1
    return found


def cross_refs(text):
    """Every reference written "XX-01 §N" or "XX-01 §N.M" in a text, as (number, section) pairs,
    in the order they appear (a reference written twice is listed twice)."""
    return [(m.group(1), m.group(2)) for m in _CROSS_REF.finditer(text)]
