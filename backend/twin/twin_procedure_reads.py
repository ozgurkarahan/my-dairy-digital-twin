"""twin_procedure_reads (moved from twin_server.py, #142 step 9d)."""
import re
import threading
try:
    from . import twin_paths as paths
except ImportError:
    import twin_paths as paths
try:
    from . import twin_procedures as procedures
except ImportError:
    import twin_procedures as procedures
try:
    from . import twin_playbook as playbook
except ImportError:
    import twin_playbook as playbook
try:
    from .twin_state import APIError, LOG, _json_text
except ImportError:
    from twin_state import APIError, LOG, _json_text


# Wave 2a: the dairy's controlled documents (procedures/). Not records: no run, no story time, no
# database, never under WORK. Kept out of INPUTS on purpose: the agents read a section through their
# own tool (twin_procedure), not through these reads.
PROCEDURE_READS = {"procedure-docs": (set(), set()), "procedure-doc": ({"doc"}, {"section"})}


# The dairy's controlled documents (wave 2a, task 2H). Every call reads the folder again through
# twin_procedures: eight small files, so a master changed while the server runs is served at once,
# and the hash of an answer is always the hash of the text read for that same answer. A copy (PDF,
# Word) is listed with its address when its file exists; whether it is stale against the master is
# the business of backend/tools/export_procedures.py --check and of the tests, not of this server.
# The files are served by exact name against the list built from the folder, never by joining the
# address to a path.
PROCEDURES = paths.PROCEDURES
PROCEDURE_PREFIX = "/procedures/"
PROCEDURE_FORMS = (   # (field, address and folder, extension, media type, disposition)
    ("markdown", "", ".md", "text/markdown; charset=utf-8", "inline"),
    ("pdf", "pdf/", ".pdf", "application/pdf", "inline"),
    ("word", "word/", ".docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
     "attachment"),
)
PROCEDURE_FILE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*\.md")
PROCEDURES_UNREADABLE = "The dairy's procedures cannot be read now; the server's log says which file and why."
_procedures_fault = {"sentence": None}
_procedures_fault_lock = threading.Lock()


def _procedure_route(decoded_path):
    """True for /procedures and every address below /procedures/ in any case or slash spelling: they go to the
    exact-name lookup, which serves only the known files and answers 404 to the rest. A page file whose name
    only starts with "procedures" (procedures.html) is not captured and is served as a page."""
    path = "/" + decoded_path.replace("\\", "/").lstrip("/").lower()   # review 2K F8: /procedures and below only
    return path == "/procedures" or path.startswith("/procedures/")


def _procedures_state(sentence):
    """Log a fault of the folder once (and once more when it changes or clears)."""
    with _procedures_fault_lock:
        if sentence == _procedures_fault["sentence"]:
            return
        _procedures_fault["sentence"] = sentence
    if sentence:
        LOG.warning("The procedures cannot be served: %s", sentence)
    else:
        LOG.info("The procedures can be read again.")


def _procedure_rows():
    """list_docs of the folder; a folder that is missing or holds a master that does not parse answers 503."""
    try:
        rows = procedures.list_docs(PROCEDURES)
    except procedures.ProcedureError as fault:
        _procedures_state(str(fault))
        raise APIError(503, PROCEDURES_UNREADABLE) from None
    except (OSError, UnicodeError) as fault:
        _procedures_state("%s: %s" % (type(fault).__name__, fault))
        raise APIError(503, PROCEDURES_UNREADABLE) from None
    _procedures_state(None)
    return rows


def _procedure_files(row):
    """{field: (address, file path, media type, disposition)} of the forms of one document whose file exists.
    The path is the folder plus a name read from the folder's own listing, never from an address."""
    if not PROCEDURE_FILE_NAME.fullmatch(row["file"]):
        return {}
    stem = row["file"][:-len(".md")]
    found = {}
    for field, sub, extension, media, disposition in PROCEDURE_FORMS:
        name = stem + extension
        place = PROCEDURES / sub.rstrip("/") / name if sub else PROCEDURES / name
        if procedures.contained_file(place, PROCEDURES):        # a regular file, no link or junction (F4)
            found[field] = (PROCEDURE_PREFIX + sub + name, place, media, disposition)
    return found


def _procedure_header(row, files):
    head = {key: row[key] for key in ("number", "title", "version", "status", "owner", "approver",
                                      "effective_date", "review_date", "hash")}
    for field, *_ in PROCEDURE_FORMS:
        head[field] = files[field][0] if field in files else None
    return head


def procedure_read(endpoint, params):
    """The reads procedure-docs and procedure-doc. Parameters are checked before anything is opened."""
    required, optional = PROCEDURE_READS[endpoint]
    if {"run", "as_of", "db"} & set(params):
        raise APIError(400, "%s takes no run, as_of or db: the procedures are read as they are now, not at "
                            "a story time." % endpoint)
    if set(params) - required - optional:
        raise APIError(400, "Unknown parameter.")
    if required - set(params) or any(not v for v in params.values()):
        raise APIError(400, "Missing or empty parameter.")
    if endpoint == "procedure-docs":
        return {"synthetic": True, "data": [_procedure_header(row, _procedure_files(row))
                                            for row in _procedure_rows()]}
    number, section = params["doc"], params.get("section")
    if not procedures.NUMBER_PATTERN.fullmatch(number):
        raise APIError(400, "doc must be a document number: two capital letters, a hyphen and two digits "
                            "(for example RP-01).")
    if section is not None and not procedures.SECTION_PATTERN.fullmatch(section):
        raise APIError(400, "section must be a section number such as 4 or 4.3, at most three digits a part.")
    try:
        # One read of the folder: the hash and the text of the answer come from the same read.
        doc = (procedures.read_section(number, section, PROCEDURES) if section is not None
               else procedures.read_doc(number, PROCEDURES))
    except (procedures.ProcedureError, OSError, UnicodeError):
        rows = _procedure_rows()                   # 503 when the folder itself cannot be read
        if section is not None and any(row["number"] == number for row in rows):
            raise APIError(404, "Document %s has no section %s." % (number, section)) from None
        raise APIError(404, "There is no document %s in the dairy's procedures." % number) from None
    _procedures_state(None)                        # read_doc read the whole folder without a fault
    if section is not None:
        return {"synthetic": True, "data": doc}
    data = _procedure_header(doc, _procedure_files(doc))
    data["sections"] = [{"id": s["id"], "level": s["level"], "title": s["title"]} for s in doc["sections"]]
    data["text"] = doc["text"]
    return {"synthetic": True, "data": data}


# The Incident Supervisor's procedure (wave 2b, task 2M). The executable definition
# (backend/twin/recall_procedure.json) is loaded once, when the server starts (make_server). A definition that does
# not load does not stop the twin: the sentence is logged once, the read `procedure` and the action
# start-investigation answer 503, and a case that opens then gets no pin and no proposal "Start the investigation".
PLAYBOOK_UNREADABLE = ("The recall procedure cannot be read now; the server's log says why. The rest of the twin "
                       "is served.")
_playbook_state = {"loaded": False, "procedure": None}
_playbook_lock = threading.Lock()


def _playbook():
    """The loaded definition, or None when it could not be read (logged once)."""
    with _playbook_lock:
        if not _playbook_state["loaded"]:
            try:
                _playbook_state["procedure"] = playbook.load()
                LOG.info("Recall procedure %s loaded (definition %s).", _playbook_state["procedure"]["procedure"],
                         _playbook_state["procedure"]["_loaded"]["definition_hash"][:12])
            except (ValueError, OSError) as fault:          # PlaybookError and ProcedureError are ValueErrors
                LOG.warning("The recall procedure cannot be read: %s Nothing of the Supervisor's procedure is "
                            "served (503), and a case that opens now gets no pinned procedure and no proposal "
                            "'Start the investigation'.", fault)
            _playbook_state["loaded"] = True
        return _playbook_state["procedure"]


def _pin_procedure(conn, case_id, at):
    """The case has just opened: one row with the procedure that applies to it, at the case's story time.

    Review 2Q M2: the definition and the documents are read again NOW (twin_playbook.load checks every version
    against its master), so the pin holds what is in force when the case opens, not what was loaded at the
    server's start. A definition that loads becomes the server's definition in use (the read `procedure`
    shows it); one that does not load leaves no pin and no proposal for this case, and the one in use stays."""
    try:
        procedure = playbook.load()
    except (ValueError, OSError) as fault:          # PlaybookError and ProcedureError are ValueErrors
        LOG.warning("Case %s opened while the recall procedure cannot be read (%s): no procedure is pinned and "
                    "no proposal 'Start the investigation' is made for it.", case_id, fault)
        return
    with _playbook_lock:
        _playbook_state.update(loaded=True, procedure=procedure)
    pin = playbook.pin(procedure)
    conn.execute("INSERT OR IGNORE INTO ledger.procedure_pins VALUES (?,?,?,?,?)",
                 (case_id, at, pin["procedure"], pin["definition_hash"], _json_text(pin)))


def procedure_file(target):
    """(file path, media type, disposition) of the one known file whose address is exactly target, the
    request target as sent (not decoded, query included); APIError 404 for anything else."""
    for row in _procedure_rows():
        for address, place, media, disposition in _procedure_files(row).values():
            if target == address:
                return place, media, disposition
    raise APIError(404, "There is no such file among the dairy's procedures.")
