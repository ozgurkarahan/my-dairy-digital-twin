"""The Incident Supervisor's playbook: the executable definition of the recall procedure and the
pure function that reads it (docs/plan-incident-supervisor.md, task 2L).

The definition is backend/twin/recall_procedure.json, written by a person from RP-01 and AP-01.
This module:

- load(path=None, folder=None) -> dict       reads the definition and refuses anything it cannot
                                             read whole (PlaybookError, one plain sentence).
- pin(procedure) -> dict                     what a run's ledger keeps when a case opens.
- steps(procedure, state) -> list            every step, in the file's order, with its state.
- next_step(procedure, state) -> dict        procedure and ledger state in; due steps, waiting
                                             point and planned actions out.
- draft_kind(procedure, title) -> str|None   the kind of action a draft's title names (the fixed
                                             words that code writes at the start of a title).

No model, no network, no clock: the time never comes from this module; times come in the state.
Nothing in the definition is executed: no eval, no import, no expression. Every word of a closed
list is checked against the lists below. The sentences this module returns (reasons and notes) are
fixed sentences of this module; no text written by an agent is ever returned.

Standard library only.


THE STATE (built by the server from the ledger: waves 2b, 3 and 5; not built yet)
==================================================================================

A plain dict for ONE case. Every key is required; lists may be empty. `order` is a whole number
that grows in the order the ledger wrote the row, across all tables of the run (a decision, an
agent run, a log row). It is needed because the story clock waits while a chain runs: a
signature and the end of a step can carry the same story time, and only the order of writing
tells which came first. `at` is story time (display only; this module never compares times).

    {
      "case": {
        "case_id": "CASE/S-26-1159",
        "opened_at": "2026-11-03T15:00",       # cases[].opened_at
        "opened_by": "mail",                   # "mail": a confirm_match decision opened it
                                               # (RP-01 §4.2); "report": the lab's structured
                                               # report did (RP-01 §4.3)
        "left_dairy": true                     # some lot of the rule's list has left the dairy
                                               # (notice totals: packs at customers or on trucks)
      },
      "start": {"at": "2026-11-03T15:00", "order": 3},   # the person's confirmation of the
                                                         # start (wave 2M), or null
      "signatures": [                          # decisions, action sign_scope, target this case
        {"id": "sign-1", "step": "withdrawal", "at": "2026-11-03T15:00",
         "in_force": true, "order": 9}         # id = the decision's request_id; in_force as the
      ],                                       # `decisions` read gives it
      "approvals": [                           # wave 5B: the decision "approve" on one kind
        {"kind": "first_notice", "signature": null, "at": "2026-11-03T15:00",
         "name": "Alex Example", "role": "QA manager",
         "drafts": ["AR-regulatory-notification-CASE/S-26-1159-1/F01"], "order": 8}
      ],                                       # signature: the request_id of the signature the
                                               # approved action belongs to; null for first_notice
      "runs": [                                # agent-runs of this case (not quality-signal)
        {"id": "AR-regulatory-notification-CASE/S-26-1159-1",
         "agent": "regulatory-notification", "status": "completed",
         "at": "2026-11-03T15:00", "order": 6,
         "purpose": "first_notice",            # "investigation" | "first_notice" |
                                               # "after_signature"
         "signature": null,                    # request_id of the signature it drafted for
         "drafts": {"first_notice": ["AR-regulatory-notification-CASE/S-26-1159-1/F01"]}},
        {"id": "AR-lot-scoping-CASE/S-26-1159-1", "agent": "lot-scoping",
         "status": "completed", "at": "2026-11-03T15:00", "order": 7,
         "purpose": "investigation", "signature": null, "drafts": {}}
      ],
      "log": [                                 # wave 3A: the Supervisor's log of this case
        {"event": "chain_started", "step": null, "agent": null, "signature": null,
         "at": "2026-11-03T15:00", "order": 4},
        {"event": "step_started", "step": "4.4a", "agent": "regulatory-notification",
         "signature": null, "at": "2026-11-03T15:00", "order": 5},
        {"event": "step_ended", "step": "4.4a", "agent": "regulatory-notification",
         "signature": null, "at": "2026-11-03T15:00", "order": 6},
        {"event": "step_started", "step": "4.4b", "agent": "lot-scoping",
         "signature": null, "at": "2026-11-03T15:00", "order": 7}
      ],                                       # optional keys of a log row, kept and not read:
                                               # state, seconds, by, version
      "chains_in_run": 1                       # chains started in the whole run (all cases)
    }

How the server tells the runs apart (all from records it holds; task 3C, review 2Q finding M1):
- A run the chain started (it came back with the running step's secret; the server keeps the tie
  to that step's step_started row in the ledger, review 3F F1) takes the purpose and signature the
  log row says the Supervisor ASKED for, whatever its drafts' titles say.
- Any other run is a run made by hand, also one posted while a step runs; it falls back on titles: lot-scoping and root-cause are
  "investigation"; recall-coordination is "after_signature"; a regulatory-notification run is
  "first_notice" when its drafts' titles start with the first notice's words (draft_kind gives
  "first_notice"), "after_signature" when they start with the words of a later kind; with no draft
  it takes "after_signature" and the signature in force when it was recorded, else "first_notice".
- signature: the draft titles carry "signed at <decided_at> on the list calculated at
  <scope_version>" (NT-01 §4.1, §5.1, §7.1); the log row that started the run names it too.
- drafts: kind -> the finding ids of the run whose title draft_kind() names as that kind.

Log events (closed list): chain_started, step_started, step_ended, step_failed, step_stopped,
chain_ended, stage. A step row names `step` (an investigation step id, or the id of the step
"plan_actions" for the drafts after a signature), `agent`, and `signature` (null for the
investigation). step_stopped closes a step a person's Stop ended (state "stopped": its process was
killed; "stopped_before_start": its process never started): the step is neither done nor failed,
it counts as tried in that chain only, and a new chain ("Run again") may start it. A chain is open
from its chain_started row until a chain_ended row; the server writes chain_ended also when a chain
is stopped or found interrupted after a restart.


THE RULES (docs/plan-incident-supervisor.md, "The path, step by step" and the rules under it)
==============================================================================================
- Nothing is due before a person confirms the start (path rows 2 and 3).
- The investigation runs in the order of the list "investigation" of the file, one step at a time.
- The first notice is skipped with a reason when no lot of the list has left the dairy.
- A step counts as tried once the log says it started: in the same chain it is never due again.
  A failed step does not block the next and is not tried again by that chain; a new chain may.
- A failed agent never blocks the signature. A person may sign before the agents have finished:
  next_step names the steps that had not ended at the time of the signature (signed_before).
- After a signature in force, the actions of its signed step are planned, each tied to it. When it
  is no longer in force, its actions read no_longer_in_force and the new signature's are planned.
- An approval names the drafts it covered; a newer draft after it reads earlier_draft_approved.
  A kind with no draft reads no_draft. The first notice has its own approval, needs no signature.
- The reconciliation is not an action. Limits: steps a chain and chains a run, from the file.
"""
import json
import re
from pathlib import Path

try:
    from . import twin_procedures as procedures
except ImportError:
    import twin_procedures as procedures

PROCEDURE_FILE = Path(__file__).resolve().with_name("recall_procedure.json")
MAX_FILE_BYTES = 1_000_000


class PlaybookError(ValueError):
    """A definition the Supervisor cannot read whole."""


class StateError(ValueError):
    """A state that does not have the documented shape."""


# ------------------------------------------------------------------------- the closed lists
WHO = ("rule", "agent", "person", "code")
MARKS = ("=", "?", "~", "!")
MARKS_OF_WHO = {"rule": ("=", "?"), "agent": ("~",), "person": ("!",), "code": ("=",)}
STEP_KINDS = ("mail_check", "confirm_match", "propose_start", "investigation", "approve_action",
              "sign_scope", "plan_actions", "close")
INVESTIGATION_KIND = "agent_run"
AGENTS = ("quality-signal", "regulatory-notification", "lot-scoping", "root-cause",
          "recall-coordination")
DRAFTING_AGENTS = ("regulatory-notification", "recall-coordination")
PRODUCES = ("proposed_match", "first_notice", "challenge", "likely_causes")
CONDITIONS = ("no_lot_left_dairy", "signed_before_first_notice", "opened_by_report")
NEEDS = ("case_open", "start_confirmed", "signature_in_force", "first_notice_draft", "drafts_ready")
COVERS = ("first_notice", "signed_actions")
ACTION_KINDS = ("first_notice", "authority_update", "customer_notices", "consumer_notice",
                "customer_instructions")
SIGNED_STEPS = ("hold", "withdrawal", "recall")
# AP-01's roles: id -> the words AP-01 uses (checked, ignoring case, in the cited section).
ROLES = {"qa_manager": "QA manager", "on_call_duty_manager": "on-call duty manager",
         "managing_director": "managing director", "logistics_lead": "logistics lead",
         "production_manager": "production manager",
         "laboratory_technician": "laboratory technician"}

STEP_STATES = ("done", "running", "next", "waits_for_you", "skipped", "failed", "no_draft", "later")
ACTION_STATES = ("being_drafted", "drafts_ready", "approved", "earlier_draft_approved",
                 "no_longer_in_force", "no_draft")
WAIT_KINDS = ("start_investigation", "sign_scope", "approve_action")
PURPOSES = ("investigation", "first_notice", "after_signature")
EVENTS = ("chain_started", "step_started", "step_ended", "step_failed", "step_stopped", "chain_ended",
          "stage")
STEP_EVENTS = ("step_started", "step_ended", "step_failed", "step_stopped")   # rows that name a step
RUN_STATUSES = ("completed", "failed")
OPENED_BY = ("mail", "report")

# The fixed sentences. "%d" and "%s" are filled by code with counts and with titles of the file.
REASONS = {
    "not_started": "Nothing is due: the investigation starts when a person confirms it (RP-01 §4.3).",
    "running": "A step is running; the next step is worked out when it ends.",
    "due": "Steps are due; the chain starts them one after the other, in the order of the procedure.",
    "steps_limit": "Nothing more is due in this chain: it has started %d steps, the most a chain may.",
    "chains_limit": "Nothing is due: this run has had %d chains, the most a run may.",
    "tried_all": "The chain has tried every step that was due; 1 step failed. Run again starts "
                 "a new chain.",
    "tried_all_many": "The chain has tried every step that was due; %d steps failed. Run again "
                      "starts a new chain.",
    "waits": "Nothing is due; the case waits for a person.",
    "done": "Nothing is due and nothing waits. Nothing is sent: the twin has no outgoing channel.",
}
NOTES = {
    "opened_by_report": "skipped: the case opened from the laboratory's structured report",
    "no_lot_left_dairy": "skipped: no lot of the list has left the dairy",
    "signed_before_first_notice": "skipped: the scope was signed first; the update to the "
                                  "authority takes its place",
    "failed": "failed; the chain went on. Run again starts a new chain",
    "start": "waits for a person to confirm the start",
    "sign": "you may sign before the agents have finished",
    "sign_again": "the signature is no longer in force: read the new list and sign again",
    "signed_before": "signed before these steps ended: %s",
    "no_draft": "no draft: a person writes it",
    "earlier_draft_approved": "an earlier draft is approved; the newer draft is not",
    "close": "Nothing is sent: the twin has no outgoing channel.",
}

_COMMON = ("id", "title", "who", "mark", "kind", "cite", "also", "skip_when", "needs")
_EXTRA = {"mail_check": ("agent", "produces"), "confirm_match": ("approval",),
          "propose_start": ("approval",), "investigation": (), "plan_actions": (),
          "approve_action": ("approval", "covers"), "sign_scope": ("approval",), "close": (),
          INVESTIGATION_KIND: ("agent", "produces")}
_ALL_STEP_KEYS = set(_COMMON).union(*_EXTRA.values())
_TOP = ("procedure", "title", "about", "documents", "steps", "investigation", "actions", "limits")
_STEP_ID = re.compile(r"[0-9]+\.[0-9]+")
_SUB_ID = re.compile(r"[0-9]+\.[0-9]+[a-z]")


# ------------------------------------------------------------------------------- loading
def _fail(place, sentence):
    raise PlaybookError("%s: %s" % (place, sentence))


def _keys(value, place, required, optional=()):
    if not isinstance(value, dict):
        _fail(place, "an object is expected.")
    for key in value:
        if key not in required and key not in optional:
            _fail(place, "the key '%s' is not allowed." % key)
    for key in required:
        if key not in value:
            _fail(place, "the key '%s' is missing." % key)


def _text(value, place, limit=300):
    if not isinstance(value, str) or not value.strip():
        _fail(place, "a text that is not empty is expected.")
    if "\n" in value or "\r" in value or len(value) > limit:
        _fail(place, "one line of at most %d characters is expected." % limit)
    return value


def _word(value, place, allowed):
    if not isinstance(value, str) or value not in allowed:
        _fail(place, "'%s' is not one of: %s." % (value, ", ".join(allowed)))
    return value


def _words(value, place, allowed):
    if not isinstance(value, list):
        _fail(place, "a list is expected.")
    for i, item in enumerate(value):
        _word(item, "%s[%d]" % (place, i), allowed)
    if len(set(value)) != len(value):
        _fail(place, "a word is listed twice.")
    return value


def _whole(value, place, low):
    if isinstance(value, bool) or not isinstance(value, int) or value < low:
        _fail(place, "a whole number of at least %d is expected." % low)
    return value


class _Docs:
    """The documents of the folder, read once through twin_procedures."""

    def __init__(self, folder):
        self.folder = folder
        try:
            self.rows = {row["number"]: row for row in procedures.list_docs(folder)}
        except procedures.ProcedureError as fault:
            raise PlaybookError("The folder of procedures cannot be read: %s" % fault) from None
        self.sections = {}

    def section(self, number, section):
        if number not in self.sections:
            doc = procedures.read_doc(number, self.folder)
            self.sections[number] = {item["id"]: item["text"] for item in doc["sections"]}
        return self.sections[number].get(section)


def _cite(value, place, docs, listed):
    _keys(value, place, ("doc", "section"))
    number, section = value["doc"], value["section"]
    if not isinstance(number, str) or not procedures.NUMBER_PATTERN.fullmatch(number):
        _fail(place, "'%s' is not a document number such as RP-01." % (number,))
    if not isinstance(section, str) or not procedures.SECTION_PATTERN.fullmatch(section):
        _fail(place, "'%s' is not a section number such as 4 or 4.3." % (section,))
    if number not in listed:
        _fail(place, "the document %s is cited but not listed in 'documents'." % number)
    if number not in docs.rows:
        _fail(place, "the document %s is not in the folder of procedures." % number)
    text = docs.section(number, section)
    if text is None:
        _fail(place, "the citation %s §%s does not resolve: %s has no section %s."
              % (number, section, number, section))
    return text


def _approval(value, place, docs, listed, roles_may_be_empty=False):
    _keys(value, place, ("action", "roles", "cite"))
    action = _text(value["action"], place + ".action", 120)
    roles = _words(value["roles"], place + ".roles", tuple(ROLES))
    if not roles and not roles_may_be_empty:
        _fail(place + ".roles", "at least one role of AP-01 is expected.")
    text = _cite(value["cite"], place + ".cite", docs, listed)
    if action not in text:
        _fail(place + ".action", "the words '%s' are not in %s §%s."
              % (action, value["cite"]["doc"], value["cite"]["section"]))
    for role in roles:
        if ROLES[role].lower() not in text.lower():
            _fail(place + ".roles", "the role '%s' (%s) is not named in %s §%s."
                  % (role, ROLES[role], value["cite"]["doc"], value["cite"]["section"]))


def _step(value, place, docs, listed, kinds):
    if not isinstance(value, dict):
        _fail(place, "an object is expected.")
    for key in value:
        if key not in _ALL_STEP_KEYS:
            _fail(place, "the key '%s' is not allowed." % key)
    if "kind" not in value:
        _fail(place, "the key 'kind' is missing.")
    kind = _word(value["kind"], place + ".kind", kinds)
    expected = _COMMON + _EXTRA[kind]
    for key in expected:
        if key not in value:
            _fail(place, "the key '%s' is missing." % key)
    for key in value:
        if key not in expected:
            _fail(place, "the key '%s' does not belong to a step of kind '%s'." % (key, kind))
    _text(value["title"], place + ".title", 120)
    who = _word(value["who"], place + ".who", WHO)
    mark = _word(value["mark"], place + ".mark", MARKS)
    if mark not in MARKS_OF_WHO[who]:
        _fail(place + ".mark", "the mark '%s' does not fit who '%s' (allowed: %s)."
              % (mark, who, ", ".join(MARKS_OF_WHO[who])))
    _cite(value["cite"], place + ".cite", docs, listed)
    if not isinstance(value["also"], list):
        _fail(place + ".also", "a list is expected.")
    for i, item in enumerate(value["also"]):
        _cite(item, "%s.also[%d]" % (place, i), docs, listed)
    _words(value["skip_when"], place + ".skip_when", CONDITIONS)
    _words(value["needs"], place + ".needs", NEEDS)
    if "agent" in value:
        _word(value["agent"], place + ".agent", AGENTS)
        if who != "agent":
            _fail(place + ".who", "a step with an agent is a step of who 'agent'.")
    if "produces" in value:
        _word(value["produces"], place + ".produces", PRODUCES)
    if "covers" in value:
        _word(value["covers"], place + ".covers", COVERS)
    if "approval" in value:
        _approval(value["approval"], place + ".approval", docs, listed,
                  roles_may_be_empty=value.get("covers") == "signed_actions")
    return value


def _parse_json(raw, place):
    def pairs(items):
        seen = {}
        for key, item in items:
            if key in seen:
                _fail(place, "the key '%s' appears twice in one object." % key)
            seen[key] = item
        return seen

    def constant(name):
        _fail(place, "the value %s is not allowed." % name)

    if raw.startswith(b"\xef\xbb\xbf"):
        _fail(place, "the file starts with a byte order mark; save it as UTF-8 without one.")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        _fail(place, "the file is not UTF-8 text.")
    try:
        data = json.loads(text, object_pairs_hook=pairs, parse_constant=constant)
    except json.JSONDecodeError as fault:
        _fail(place, "the file is not JSON (line %d, column %d)." % (fault.lineno, fault.colno))
    return text, data


def load(path=None, folder=None):
    """Read the executable definition and check it whole. Returns the definition as a dict, plus
    "_loaded": {file, definition_hash, documents: [{number, title, version, hash}]}.

    Refuses (PlaybookError, one sentence naming the place): a file that is not UTF-8 JSON, a key
    twice, NaN; an unknown or a missing key; a wrong type; a word outside its closed list; a
    duplicate id; a citation whose document is not listed or whose section does not exist in the
    folder of procedures; a listed version that differs from the master's; an agent id outside the
    closed list; limits that are not positive whole numbers; approval words or roles that are not in
    the cited section of AP-01; draft title words that are not in the cited section of NT-01.
    """
    path = Path(path) if path is not None else PROCEDURE_FILE
    place = path.name
    try:
        with open(path, "rb") as handle:
            raw = handle.read(MAX_FILE_BYTES + 1)
    except OSError:
        _fail(place, "the file cannot be read.")
    if len(raw) > MAX_FILE_BYTES:
        _fail(place, "the file is larger than %d bytes." % MAX_FILE_BYTES)
    text, data = _parse_json(raw, place)
    _keys(data, place, _TOP)
    _text(data["title"], place + ", title", 200)
    _text(data["about"], place + ", about", 1000)
    docs = _Docs(folder)

    # documents and versions
    if not isinstance(data["documents"], list) or not data["documents"]:
        _fail(place + ", documents", "a list that is not empty is expected.")
    listed = {}
    for i, row in enumerate(data["documents"]):
        where = "%s, documents[%d]" % (place, i)
        _keys(row, where, ("number", "version"))
        number = row["number"]
        if not isinstance(number, str) or not procedures.NUMBER_PATTERN.fullmatch(number):
            _fail(where, "'%s' is not a document number such as RP-01." % (number,))
        version = _whole(row["version"], where + ".version", 1)
        if number in listed:
            _fail(where, "the document %s is listed twice." % number)
        if number not in docs.rows:
            _fail(where, "the document %s is not in the folder of procedures." % number)
        master = docs.rows[number]["version"]
        if version != master:
            _fail(where, "the file was written against %s version %d; the master is version %d."
                  % (number, version, master))
        listed[number] = version
    if not isinstance(data["procedure"], str) or data["procedure"] not in listed:
        _fail(place + ", procedure", "'%s' is not a document listed in 'documents'."
              % (data["procedure"],))

    # steps
    ids = set()

    def take_id(step, where, pattern):
        ident = step["id"]
        if not isinstance(ident, str) or not pattern.fullmatch(ident):
            _fail(where + ".id", "'%s' is not an id of the form %s."
                  % (ident, "4.3" if pattern is _STEP_ID else "4.4a"))
        if ident in ids:
            _fail(where + ".id", "the id '%s' is used twice." % ident)
        ids.add(ident)

    if not isinstance(data["steps"], list) or not data["steps"]:
        _fail(place + ", steps", "a list that is not empty is expected.")
    for i, step in enumerate(data["steps"]):
        where = "%s, steps[%d]" % (place, i)
        _step(step, where, docs, listed, STEP_KINDS)
        take_id(step, where, _STEP_ID)
    counts = {kind: [s for s in data["steps"] if s["kind"] == kind] for kind in STEP_KINDS}
    for kind in STEP_KINDS:
        wanted = 2 if kind == "approve_action" else 1
        if len(counts[kind]) != wanted:
            _fail(place + ", steps", "%d step(s) of kind '%s' are expected; the file has %d."
                  % (wanted, kind, len(counts[kind])))
    if sorted(s["covers"] for s in counts["approve_action"]) != sorted(COVERS):
        _fail(place + ", steps", "one step of kind 'approve_action' covers first_notice and one "
                                 "covers signed_actions.")
    if counts["mail_check"][0]["agent"] != "quality-signal":
        _fail(place + ", steps", "the step of kind 'mail_check' is run by quality-signal.")

    # the investigation: its order is the order of this list
    if not isinstance(data["investigation"], list) or not data["investigation"]:
        _fail(place + ", investigation", "a list that is not empty is expected.")
    agents_seen = set()
    first_notice_steps = []
    for i, step in enumerate(data["investigation"]):
        where = "%s, investigation[%d]" % (place, i)
        _step(step, where, docs, listed, (INVESTIGATION_KIND,))
        take_id(step, where, _SUB_ID)
        if step["agent"] == "quality-signal":
            _fail(where + ".agent", "quality-signal reads e-mails, not a case: it cannot be a step "
                                    "of the investigation.")
        if step["agent"] in agents_seen:
            _fail(where + ".agent", "the agent %s runs twice in the investigation." % step["agent"])
        agents_seen.add(step["agent"])
        if step["produces"] == "proposed_match":
            _fail(where + ".produces", "a step of the investigation does not produce a match.")
        if step["produces"] == "first_notice":
            first_notice_steps.append(step)
        if "start_confirmed" not in step["needs"]:
            _fail(where + ".needs", "an agent step needs start_confirmed: nothing is due before a "
                                    "person confirms the start (RP-01 §4.3).")

    # actions
    actions = data["actions"]
    _keys(actions, place + ", actions", ("cite", "kinds", "after_signature"))
    _cite(actions["cite"], place + ", actions.cite", docs, listed)
    _keys(actions["kinds"], place + ", actions.kinds", ACTION_KINDS)
    titles = []
    for kind in ACTION_KINDS:
        where = "%s, actions.kinds.%s" % (place, kind)
        row = actions["kinds"][kind]
        _keys(row, where, ("title", "drafted_by", "draft_title", "wording", "approval"))
        _text(row["title"], where + ".title", 120)
        _word(row["drafted_by"], where + ".drafted_by", DRAFTING_AGENTS)
        words = row["draft_title"]
        if not isinstance(words, str) or not words.startswith("Draft: ") or len(words) > 120 \
                or "\n" in words:
            _fail(where + ".draft_title", "one line starting 'Draft: ' is expected.")
        wording = _cite(row["wording"], where + ".wording", docs, listed)
        if words not in wording:
            _fail(where + ".draft_title", "the words '%s' are not in %s §%s."
                  % (words, row["wording"]["doc"], row["wording"]["section"]))
        _approval(row["approval"], where + ".approval", docs, listed)
        titles.append((kind, words))
    for kind, words in titles:
        for other, more in titles:
            if kind != other and more.startswith(words):
                _fail(place + ", actions.kinds", "the title words of %s begin the title words of "
                                                 "%s: a draft could not be told apart." % (kind, other))
    after = actions["after_signature"]
    _keys(after, place + ", actions.after_signature", SIGNED_STEPS)
    for step_name in SIGNED_STEPS:
        where = "%s, actions.after_signature.%s" % (place, step_name)
        kinds = _words(after[step_name], where, ACTION_KINDS)
        if not kinds:
            _fail(where, "at least one kind of action is expected.")
        if "first_notice" in kinds:
            _fail(where, "the first notice is not planned by a signature: it has its own approval.")
    if len(first_notice_steps) > 1:
        _fail(place + ", investigation", "only one step may produce the first notice.")
    if first_notice_steps and first_notice_steps[0]["agent"] != \
            actions["kinds"]["first_notice"]["drafted_by"]:
        _fail(place + ", investigation", "the step that produces the first notice must be run by "
                                         "the agent that drafts it (actions.kinds.first_notice).")

    # limits
    limits = data["limits"]
    _keys(limits, place + ", limits", ("steps_per_chain", "chains_per_run", "cite"))
    _whole(limits["steps_per_chain"], place + ", limits.steps_per_chain", 1)
    _whole(limits["chains_per_run"], place + ", limits.chains_per_run", 1)
    _cite(limits["cite"], place + ", limits.cite", docs, listed)

    loaded = dict(data)
    loaded["_loaded"] = {
        "file": path.name,
        "definition_hash": procedures.doc_hash(text),
        "documents": [{"number": number, "title": docs.rows[number]["title"],
                       "version": docs.rows[number]["version"], "hash": docs.rows[number]["hash"]}
                      for number in listed],
    }
    return loaded


def pin(procedure):
    """What a run's ledger keeps when a case opens: the procedure's number, the SHA-256 of the
    definition file's text (line ends written as "\\n"), and the version and hash of each document
    it rests on, as load read them. Pure."""
    loaded = procedure.get("_loaded") if isinstance(procedure, dict) else None
    if not isinstance(loaded, dict):
        raise PlaybookError("pin needs a definition returned by load.")
    return {"procedure": procedure["procedure"],
            "definition_hash": loaded["definition_hash"],
            "documents": [{"number": d["number"], "version": d["version"], "hash": d["hash"]}
                          for d in loaded["documents"]]}


def title_words(path=None):
    """THE ONE LIST of the words code writes at the start of each kind's draft titles (wave 5, task 5A): {kind:
    draft_title} of the definition file's actions.kinds, read as JSON without the whole load (no document is
    checked: the two draft agents call this at import). draft_kind() recognises the same words; the agents build
    their titles from NT-01's TITLE_* wordings and check, when they load, that each begins with these words."""
    raw = json.loads(Path(path or PROCEDURE_FILE).read_text(encoding="utf-8"))
    kinds = raw["actions"]["kinds"]
    return {kind: kinds[kind]["draft_title"] for kind in ACTION_KINDS if kind in kinds}


def draft_kind(procedure, title):
    """The kind of action whose fixed title words begin this draft title, or None."""
    if not isinstance(title, str):
        return None
    for kind, row in procedure["actions"]["kinds"].items():
        if title.startswith(row["draft_title"]):
            return kind
    return None


# ------------------------------------------------------------------------- checking a state
def _state_fail(place, sentence):
    raise StateError("state, %s: %s" % (place, sentence))


def _s_keys(value, place, required, optional=()):
    if not isinstance(value, dict):
        _state_fail(place, "an object is expected.")
    for key in value:
        if key not in required and key not in optional:
            _state_fail(place, "the key '%s' is not allowed." % key)
    for key in required:
        if key not in value:
            _state_fail(place, "the key '%s' is missing." % key)


def _s_text(value, place, may_be_null=False):
    if value is None and may_be_null:
        return
    if not isinstance(value, str) or not value:
        _state_fail(place, "a text is expected.")


def _s_word(value, place, allowed):
    if value not in allowed:
        _state_fail(place, "'%s' is not one of: %s." % (value, ", ".join(allowed)))


def _s_order(value, place):
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        _state_fail(place, "a whole number is expected.")


def _s_list(value, place):
    if not isinstance(value, list):
        _state_fail(place, "a list is expected.")
    return value


def _check_state(procedure, state):
    _s_keys(state, "top", ("case", "start", "signatures", "approvals", "runs", "log",
                           "chains_in_run"))
    case = state["case"]
    _s_keys(case, "case", ("case_id", "opened_at", "opened_by", "left_dairy"))
    _s_text(case["case_id"], "case.case_id")
    _s_text(case["opened_at"], "case.opened_at")
    _s_word(case["opened_by"], "case.opened_by", OPENED_BY)
    if not isinstance(case["left_dairy"], bool):
        _state_fail("case.left_dairy", "true or false is expected.")
    if state["start"] is not None:
        _s_keys(state["start"], "start", ("at", "order"))
        _s_text(state["start"]["at"], "start.at")
        _s_order(state["start"]["order"], "start.order")
    ids = set()
    for i, sig in enumerate(_s_list(state["signatures"], "signatures")):
        where = "signatures[%d]" % i
        _s_keys(sig, where, ("id", "step", "at", "in_force", "order"))
        _s_text(sig["id"], where + ".id")
        if sig["id"] in ids:
            _state_fail(where + ".id", "the signature '%s' is listed twice." % sig["id"])
        ids.add(sig["id"])
        _s_word(sig["step"], where + ".step", SIGNED_STEPS)
        _s_text(sig["at"], where + ".at")
        if not isinstance(sig["in_force"], bool):
            _state_fail(where + ".in_force", "true or false is expected.")
        _s_order(sig["order"], where + ".order")
    if sum(1 for sig in state["signatures"] if sig["in_force"]) > 1:
        _state_fail("signatures", "at most one signature of a case is in force.")
    kinds = tuple(procedure["actions"]["kinds"])
    for i, row in enumerate(_s_list(state["approvals"], "approvals")):
        where = "approvals[%d]" % i
        _s_keys(row, where, ("kind", "signature", "at", "name", "role", "drafts", "order"))
        _s_word(row["kind"], where + ".kind", kinds)
        if row["kind"] == "first_notice":
            if row["signature"] is not None:
                _state_fail(where + ".signature", "the first notice is approved without a "
                                                  "signature: null is expected.")
        elif row["signature"] not in ids:
            _state_fail(where + ".signature", "'%s' is not a signature of the state."
                        % (row["signature"],))
        for key in ("at", "name", "role"):
            _s_text(row[key], where + "." + key)
        for j, draft in enumerate(_s_list(row["drafts"], where + ".drafts")):
            _s_text(draft, "%s.drafts[%d]" % (where, j))
        _s_order(row["order"], where + ".order")
    for i, run in enumerate(_s_list(state["runs"], "runs")):
        where = "runs[%d]" % i
        _s_keys(run, where, ("id", "agent", "status", "at", "order", "purpose", "signature",
                             "drafts"))
        _s_text(run["id"], where + ".id")
        _s_word(run["agent"], where + ".agent", AGENTS)
        _s_word(run["status"], where + ".status", RUN_STATUSES)
        _s_text(run["at"], where + ".at")
        _s_order(run["order"], where + ".order")
        _s_word(run["purpose"], where + ".purpose", PURPOSES)
        _s_text(run["signature"], where + ".signature", may_be_null=True)
        if not isinstance(run["drafts"], dict):
            _state_fail(where + ".drafts", "an object of kind -> draft ids is expected.")
        for kind, drafts in run["drafts"].items():
            _s_word(kind, where + ".drafts", kinds)
            for j, draft in enumerate(_s_list(drafts, "%s.drafts.%s" % (where, kind))):
                _s_text(draft, "%s.drafts.%s[%d]" % (where, kind, j))
    for i, row in enumerate(_s_list(state["log"], "log")):
        where = "log[%d]" % i
        _s_keys(row, where, ("event", "step", "agent", "signature", "at", "order"),
                ("state", "seconds", "by", "version"))
        _s_word(row["event"], where + ".event", EVENTS)
        _s_text(row["step"], where + ".step", may_be_null=True)
        if row["agent"] is not None:
            _s_word(row["agent"], where + ".agent", AGENTS)
        _s_text(row["signature"], where + ".signature", may_be_null=True)
        _s_text(row["at"], where + ".at")
        _s_order(row["order"], where + ".order")
        if row["event"] in STEP_EVENTS and (row["step"] is None or row["agent"] is None):
            _state_fail(where, "a step row names its step and its agent.")
    _s_order(state["chains_in_run"], "chains_in_run")


# ------------------------------------------------------------------------- reading a state
def _by_order(rows):
    return sorted(rows, key=lambda row: row["order"])


class _View:
    """Everything next_step and steps need, worked out once from the procedure and the state."""

    def __init__(self, procedure, state):
        _check_state(procedure, state)
        self.p = procedure
        self.s = state
        self.kinds = procedure["actions"]["kinds"]
        self.limits = procedure["limits"]
        self.step_of_kind = {}
        for step in procedure["steps"]:
            key = step["kind"] if step["kind"] != "approve_action" else "approve:" + step["covers"]
            self.step_of_kind[key] = step
        self.plan_step = self.step_of_kind["plan_actions"]
        self.investigation = list(procedure["investigation"])
        self.first_notice_step = next((s for s in self.investigation
                                       if s["produces"] == "first_notice"), None)
        self.started = state["start"] is not None
        self.signatures = _by_order(state["signatures"])
        self.sig_now = next((s for s in self.signatures if s["in_force"]), None)
        self.runs = _by_order(state["runs"])
        self.approvals = _by_order(state["approvals"])
        self._read_log(_by_order(state["log"]))

    # -- the log and the chain
    def _read_log(self, log):
        self.log = log
        starts = [i for i, row in enumerate(log) if row["event"] == "chain_started"]
        current = log[starts[-1]:] if starts else []
        self.chain_open = bool(current) and not any(r["event"] == "chain_ended" for r in current)
        self.chain_rows = current if self.chain_open else []
        self.steps_started = sum(1 for r in current if r["event"] == "step_started")

    @staticmethod
    def _key(row):
        return (row["step"], row["agent"], row["signature"])

    def tried_in_chain(self, key):
        return any(r["event"] == "step_started" and self._key(r) == key for r in self.chain_rows)

    def running(self, key):
        state = None
        for row in self.chain_rows:
            if self._key(row) == key and row["event"] in STEP_EVENTS:
                state = row["event"]
        return state == "step_started"

    # -- outcomes of a step, from the runs and the log
    def _purpose(self, step_id, agent):
        if step_id == self.plan_step["id"]:
            return "after_signature"
        if self.first_notice_step is not None and step_id == self.first_notice_step["id"]:
            return "first_notice"
        return "investigation"

    def runs_for(self, key):
        step_id, agent, signature = key
        purpose = self._purpose(step_id, agent)
        return [r for r in self.runs if r["agent"] == agent and r["purpose"] == purpose
                and r["signature"] == signature]

    def done(self, key):
        return (any(r["status"] == "completed" for r in self.runs_for(key))
                or any(row["event"] == "step_ended" and self._key(row) == key for row in self.log))

    def failed(self, key):
        if self.done(key):
            return False
        return (any(r["status"] == "failed" for r in self.runs_for(key))
                or any(row["event"] == "step_failed" and self._key(row) == key for row in self.log))

    def ever_tried(self, key):
        return bool(self.runs_for(key)) or any(row["event"] == "step_started"
                                               and self._key(row) == key for row in self.log)

    def ended_order(self, key):
        """The order of the first end of a step (a run recorded, or a step_ended/step_failed row)."""
        orders = [r["order"] for r in self.runs_for(key)]
        orders += [row["order"] for row in self.log
                   if row["event"] in ("step_ended", "step_failed") and self._key(row) == key]
        return min(orders) if orders else None

    # -- conditions and needs
    def inv_key(self, step):
        return (step["id"], step["agent"], None)

    def condition(self, name):
        if name == "opened_by_report":
            return self.s["case"]["opened_by"] == "report"
        if name == "no_lot_left_dairy":
            return not self.s["case"]["left_dairy"]
        if name == "signed_before_first_notice":
            fn = self.first_notice_step
            return (self.sig_now is not None and fn is not None
                    and not self.ever_tried(self.inv_key(fn)))
        raise StateError("unknown condition %s" % name)   # cannot happen after load

    def skipped_by(self, step):
        return next((name for name in step["skip_when"] if self.condition(name)), None)

    def need(self, name):
        if name == "case_open":
            return True
        if name == "start_confirmed":
            return self.started
        if name == "signature_in_force":
            return self.sig_now is not None
        if name == "first_notice_draft":
            row = self.first_notice_row()
            return row is not None and row["state"] in ("drafts_ready", "approved",
                                                        "earlier_draft_approved")
        if name == "drafts_ready":
            return any(row["state"] in ("drafts_ready", "approved", "earlier_draft_approved")
                       for row in self.planned() if self.sig_now is not None
                       and row["signature"] == self.sig_now["id"])
        raise StateError("unknown need %s" % name)          # cannot happen after load

    def needs_met(self, step):
        return all(self.need(name) for name in step["needs"])

    # -- what is due
    def drafting_agents(self, signed_step):
        agents = []
        for kind in self.p["actions"]["after_signature"][signed_step]:
            agent = self.kinds[kind]["drafted_by"]
            if agent not in agents:
                agents.append(agent)
        return agents

    def due_all(self):
        """Every agent step that is not done and may run, in the file's order (before the chain's
        own filters: tried in this chain, a step running, the limits)."""
        if hasattr(self, "_due_all"):
            return self._due_all
        found = []
        if self.started:
            for step in self.p["steps"]:
                if step["kind"] == "investigation" and self.needs_met(step) \
                        and not self.skipped_by(step):
                    for sub in self.investigation:
                        key = self.inv_key(sub)
                        if self.skipped_by(sub) or not self.needs_met(sub) or self.done(key):
                            continue
                        found.append(self._due_item(sub["id"], sub["agent"], None,
                                                    self._purpose(sub["id"], sub["agent"])))
                elif step["kind"] == "plan_actions" and self.needs_met(step) \
                        and not self.skipped_by(step):
                    sig = self.sig_now
                    for agent in self.drafting_agents(sig["step"]):
                        key = (step["id"], agent, sig["id"])
                        if not self.done(key):
                            found.append(self._due_item(step["id"], agent, sig["id"],
                                                        "after_signature"))
        self._due_all = found
        return found

    def _due_item(self, step_id, agent, signature, purpose):
        step = self._step_by_id(step_id)
        return {"step": step_id, "agent": agent, "signature": signature, "purpose": purpose,
                "title": step["title"], "doc": step["cite"]["doc"],
                "section": step["cite"]["section"]}

    def _step_by_id(self, step_id):
        for step in list(self.p["steps"]) + self.investigation:
            if step["id"] == step_id:
                return step
        raise StateError("unknown step %s" % step_id)

    def any_running(self):
        return any(self.running(self._key(r)) for r in self.chain_rows
                   if r["event"] == "step_started")

    # -- planned actions
    def _action_row(self, kind, signature, in_force, key):
        spec = self.kinds[kind]
        runs = self.runs_for(key)
        completed = [r for r in runs if r["status"] == "completed"]
        latest = completed[-1]["drafts"].get(kind, []) if completed else []
        approval = next((a for a in reversed(self.approvals)
                         if a["kind"] == kind and a["signature"] == signature), None)
        if not in_force:
            state = "no_longer_in_force"
        elif approval is not None:
            state = ("approved" if latest and set(approval["drafts"]) == set(latest)
                     else "earlier_draft_approved")
        elif self.running(key):
            state = "being_drafted"
        elif latest:
            state = "drafts_ready"
        elif runs or self.failed(key) or self.done(key):
            state = "no_draft"
        else:
            state = "being_drafted"
        return {"kind": kind, "title": spec["title"], "signature": signature,
                "signed_step": None, "state": state, "drafted_by": spec["drafted_by"],
                "drafts": list(latest), "roles": list(spec["approval"]["roles"]),
                "doc": spec["approval"]["cite"]["doc"],
                "section": spec["approval"]["cite"]["section"],
                "approved": None if approval is None else {
                    "name": approval["name"], "role": approval["role"], "at": approval["at"],
                    "drafts": list(approval["drafts"])}}

    def first_notice_row(self):
        fn = self.first_notice_step
        if fn is None:
            return None
        key = self.inv_key(fn)
        if not (self.ever_tried(key) or (self.started and not self.skipped_by(fn))):
            return None
        return self._action_row("first_notice", None, True, key)

    def planned(self):
        if hasattr(self, "_planned"):
            return self._planned
        rows = []
        first = self.first_notice_row()
        if first is not None:
            rows.append(first)
        for sig in self.signatures:
            for kind in self.p["actions"]["after_signature"][sig["step"]]:
                key = (self.plan_step["id"], self.kinds[kind]["drafted_by"], sig["id"])
                row = self._action_row(kind, sig["id"], sig["in_force"], key)
                row["signed_step"] = sig["step"]
                rows.append(row)
        self._planned = rows
        return rows


# ------------------------------------------------------------------------- the two functions
def next_step(procedure, state):
    """Procedure and ledger state in; due steps, waiting point and planned actions out. Pure.

    Returns {
      due:     [{step, agent, signature, purpose, title, doc, section}] the agent steps that may
               start now, in the file's order; the chain starts the first only;
      waits:   [{kind (start_investigation | sign_scope | approve_action), step, action, signature,
                 roles, doc, section}] what waits for a person;
      planned: [{kind, title, signature, signed_step, state, drafted_by, drafts, roles, doc,
                 section, approved: null | {name, role, at, drafts}}];
      done:    true when nothing is due, nothing waits and nothing runs;
      reason:  a fixed sentence;
      failed:  [{step, agent, signature}] steps whose attempts failed and that are not done;
      skipped: [{step, condition, note}];
      signed_before: null | {signature, steps: [step ids not ended at the signature]};
      chain:   {open, running, steps_started, steps_limit, chains_in_run, chains_limit};
      limit_reached: null | "steps_per_chain" | "chains_per_run"
    }
    """
    v = _View(procedure, state)
    due_all = v.due_all()
    running = v.chain_open and v.any_running()
    limit = None
    if not v.started:
        due = []
    elif running:
        due = []
    elif v.chain_open:
        due = [d for d in due_all if not v.tried_in_chain((d["step"], d["agent"], d["signature"]))]
        if due and v.steps_started >= v.limits["steps_per_chain"]:
            due, limit = [], "steps_per_chain"
    else:
        due = list(due_all)
        if due and state["chains_in_run"] >= v.limits["chains_per_run"]:
            due, limit = [], "chains_per_run"

    waits = []
    planned = v.planned()
    if not v.started:
        step = v.step_of_kind["propose_start"]
        waits.append(_wait("start_investigation", step, None, None, step["approval"]))
    for step in procedure["steps"]:
        if step["kind"] == "sign_scope" and v.sig_now is None and v.needs_met(step):
            waits.append(_wait("sign_scope", step, None, None, step["approval"]))
        if step["kind"] == "approve_action":
            for row in planned:
                mine = (row["signature"] is None) == (step["covers"] == "first_notice")
                if mine and _awaits_approval(row):
                    waits.append(_wait("approve_action", step, row["kind"], row["signature"],
                                       v.kinds[row["kind"]]["approval"]))

    failed = []
    for sub in v.investigation:
        if not v.skipped_by(sub) and v.failed(v.inv_key(sub)):
            failed.append({"step": sub["id"], "agent": sub["agent"], "signature": None})
    if v.sig_now is not None:
        for agent in v.drafting_agents(v.sig_now["step"]):
            key = (v.plan_step["id"], agent, v.sig_now["id"])
            if v.failed(key):
                failed.append({"step": key[0], "agent": agent, "signature": key[2]})

    skipped = []
    for step in list(procedure["steps"]) + v.investigation:
        name = v.skipped_by(step)
        if name and (step["kind"] != "approve_action" or not _has_draft(v, step)):
            skipped.append({"step": step["id"], "condition": name, "note": NOTES[name]})

    done = not due_all and not waits and not running
    if not v.started:
        reason = REASONS["not_started"]
    elif running:
        reason = REASONS["running"]
    elif limit == "steps_per_chain":
        reason = REASONS["steps_limit"] % v.limits["steps_per_chain"]
    elif limit == "chains_per_run":
        reason = REASONS["chains_limit"] % v.limits["chains_per_run"]
    elif due:
        reason = REASONS["due"]
    elif due_all:
        reason = (REASONS["tried_all"] if len(failed) <= 1
                  else REASONS["tried_all_many"] % len(failed))
    elif waits:
        reason = REASONS["waits"]
    else:
        reason = REASONS["done"]

    return {"due": due, "waits": waits, "planned": planned, "done": done, "reason": reason,
            "failed": failed, "skipped": skipped, "signed_before": _signed_before(v),
            "chain": {"open": v.chain_open, "running": running,
                      "steps_started": v.steps_started if v.chain_open else 0,
                      "steps_limit": v.limits["steps_per_chain"],
                      "chains_in_run": state["chains_in_run"],
                      "chains_limit": v.limits["chains_per_run"]},
            "limit_reached": limit}


def _wait(kind, step, action, signature, approval):
    return {"kind": kind, "step": step["id"], "action": action, "signature": signature,
            "roles": list(approval["roles"]), "doc": approval["cite"]["doc"],
            "section": approval["cite"]["section"]}


def _has_draft(v, step):
    if step["covers"] != "first_notice":
        return False
    row = v.first_notice_row()
    return row is not None and bool(row["drafts"])


def _signed_before(v):
    sig = v.sig_now or (v.signatures[-1] if v.signatures else None)
    if sig is None:
        return None
    left = []
    for sub in v.investigation:
        if v.skipped_by(sub):
            continue
        ended = v.ended_order(v.inv_key(sub))
        if ended is None or ended > sig["order"]:
            left.append(sub["id"])
    return {"signature": sig["id"], "steps": left} if left else None


def steps(procedure, state):
    """For the page: every step in the file's order (the step of kind "investigation" is given as
    its steps, in the order of the list "investigation"), each {id, mark, who, title, doc, section,
    state, note}. state is one of STEP_STATES; note is a fixed sentence or null. Pure."""
    v = _View(procedure, state)
    result = next_step(procedure, state)
    due_all = v.due_all()
    nexts = {(d["step"], d["agent"], d["signature"]) for d in due_all
             if not v.tried_in_chain((d["step"], d["agent"], d["signature"]))}
    titles = {s["id"]: s["title"] for s in v.investigation}
    rows = []

    def add(step, state_word, note=None):
        rows.append({"id": step["id"], "mark": step["mark"], "who": step["who"],
                     "title": step["title"], "doc": step["cite"]["doc"],
                     "section": step["cite"]["section"], "state": state_word, "note": note})

    def agent_state(keys):
        if any(v.running(k) for k in keys):
            return "running", None
        if any(k in nexts for k in keys):
            return "next", None
        if any(v.failed(k) for k in keys):
            return "failed", NOTES["failed"]
        if keys and all(v.done(k) for k in keys):
            return "done", None
        return "later", None

    for step in procedure["steps"]:
        kind = step["kind"]
        skip = v.skipped_by(step)
        if kind == "investigation":
            for sub in v.investigation:
                name = v.skipped_by(sub)
                key = v.inv_key(sub)
                if name:
                    add(sub, "skipped", NOTES[name])
                elif v.done(key):
                    add(sub, "done")
                elif v.running(key):
                    add(sub, "running")
                elif v.failed(key):
                    add(sub, "failed", NOTES["failed"])
                elif key in nexts:
                    add(sub, "next")
                else:
                    add(sub, "later")
        elif kind in ("mail_check", "confirm_match"):
            add(step, "skipped", NOTES[skip]) if skip else add(step, "done")
        elif kind == "propose_start":
            add(step, "done") if v.started else add(step, "waits_for_you", NOTES["start"])
        elif kind == "approve_action" and step["covers"] == "first_notice":
            row = v.first_notice_row()
            if row is not None and row["drafts"] or row is not None and row["approved"]:
                add(step, *_approve_state([row]))
            elif skip:
                add(step, "skipped", NOTES[skip])
            elif row is not None and row["state"] == "no_draft":
                add(step, "no_draft", NOTES["no_draft"])
            else:
                add(step, "later")
        elif kind == "sign_scope":
            if v.sig_now is not None:
                before = result["signed_before"]
                note = (NOTES["signed_before"] % ", ".join(titles[i] for i in before["steps"])
                        if before else None)
                add(step, "done", note)
            elif v.needs_met(step):
                add(step, "waits_for_you", NOTES["sign_again"] if v.signatures else NOTES["sign"])
            else:
                add(step, "later")
        elif kind == "plan_actions":
            if v.sig_now is None or not v.needs_met(step):
                add(step, "later")
            else:
                keys = [(step["id"], agent, v.sig_now["id"])
                        for agent in v.drafting_agents(v.sig_now["step"])]
                add(step, *agent_state(keys))
        elif kind == "approve_action":
            if v.sig_now is None:
                add(step, "later")
            else:
                mine = [r for r in result["planned"] if r["signature"] == v.sig_now["id"]]
                add(step, *_approve_state(mine))
        elif kind == "close":
            add(step, "done", NOTES["close"]) if result["done"] else add(step, "later")
    return rows


def _awaits_approval(row):
    """A planned action waits for a person when it has drafts that no approval covers yet. An
    action with no draft cannot be approved (AP-01 §4)."""
    return bool(row["drafts"]) and row["state"] in ("drafts_ready", "earlier_draft_approved")


def _approve_state(rows):
    if any(_awaits_approval(r) for r in rows):
        if any(r["state"] == "earlier_draft_approved" for r in rows if _awaits_approval(r)):
            return "waits_for_you", NOTES["earlier_draft_approved"]
        return "waits_for_you", None
    states = [r["state"] for r in rows]
    if states and all(s == "no_draft" for s in states):
        return "no_draft", NOTES["no_draft"]
    if states and all(s in ("approved", "no_draft", "earlier_draft_approved") for s in states):
        return "done", NOTES["no_draft"] if "no_draft" in states else None
    return "later", None
