"""The Recall Coordination agent: its instructions, its task for one case, the shape of its answer
and the Supervisor's checks of that answer.

Its job (docs/design-brief.md, Recall Coordination; docs/records-spec.md, job word "hold"): AFTER a
person has signed the scope, draft the instructions each customer receives: what to block and hold
for return, what is still on the road to them and what to do at arrival, and from whom the
instruction comes. It also drafts the reconciliation of the quantities and, when the records show
it, what our own cold store must do.

DRAFTS ONLY. Nothing is sent, no customer system and no carrier is called (the dairy does not call
the carrier for pallets that left the gate: the customer notice covers them,
docs/decision-write-back-actions.md), and it never changes the lot list. The agent writes the
WORDS; the rule supplies the LISTS: the page joins the per-customer list of the `notice` reading
under each draft. A draft does not retype lot lists or pallet numbers.

The signature (backend/TWIN-API.md, sign_scope; constants SIGN_*). A signature is one row of the
`decisions` read, shaped like the other named decisions (request_id, proposal_id, action, target,
name, role, decided_at, source_table, source_record_id) with these fields:

    action        = "sign_scope"
    target        = the case id it signs                    (CASE/S-26-1159)
    step          = "hold" | "withdrawal" | "recall"
    in_force      = true for the one signature that counts: the latest of its case, while the
                    list of lots it signed has not changed (the server decides; not this module)
    not_in_force_because = plain words when in_force is false
    scope_version = the time of the list the person read (shown in a draft's title only)
    name, role, decided_at: as for every decision

Without a signature of the case in force in the cited reading, or when its step is "hold"
(nothing leaves our store: nothing to coordinate with customers), no draft is kept and one finding
says why.
"""
import json
import re

from agents.twin_agents import supervisor as sv
from agents.twin_agents.wording import NT01, TITLES

AGENT = "recall-coordination"

# Door (a) readings this agent is shown (all in harness.DOOR_A_TOOLS since 16 November 2026). Not
# twin_cases: its answer is far over the harness limit and was withheld on every live run; a task that
# gives no lot list reads the non-clear lots from twin_scope brief=1. twin_results: the trigger sample's
# lab report, which names what was found.
TOOLS = ("twin_decisions", "twin_notice", "twin_trace", "twin_cold_pallets", "twin_moves", "twin_scope",
         "twin_results")

# ---- the signature contract (one place to change when the signature lands) -------------------
SIGN_ACTION = "sign_scope"
SIGN_FIELD_ACTION = "action"
SIGN_FIELD_CASE = "target"             # the case id, as `target` names a lot or a line in other decisions
SIGN_FIELD_STEP = "step"
SIGN_FIELD_VERSION = "scope_version"   # the time of the list the person read: display only
SIGN_FIELD_IN_FORCE = "in_force"       # the server's answer: this is the signature that counts
SIGN_FIELD_WHY = "not_in_force_because"
SIGN_FIELD_NAME = "name"
SIGN_FIELD_ROLE = "role"
SIGN_FIELD_TIME = "decided_at"
SIGN_FIELD_ID = "request_id"
STEPS = ("hold", "withdrawal", "recall")
CUSTOMER_STEPS = ("withdrawal", "recall")
SCOPE_GROUPS = ("affected", "uncertain", "suspect")     # the non-clear lots, as the case refresh lists them


def scope_lots(scope):
    """The non-clear lots of a rule scope, sorted (the lots the notice is read for)."""
    return sorted({lot for group in SCOPE_GROUPS for lot in ((scope or {}).get(group) or [])})


# ---- the ledger's limits (backend/twin/twin_server.py, _agent_record) --------------------------
MAX_FINDINGS = 30
TITLE_LIMIT = 200
TEXT_LIMIT = 2000
EVIDENCE_LIMIT = 30
MAX_DRAFTS = MAX_FINDINGS - 2          # room for the reconciliation and our own store
MAX_LOTS_QUOTED = 3                    # more lot ids in one draft is a retyped list
PALLET_ID = re.compile(r"\bP\d{5,}\b")
SSCC = re.compile(r"\b\d{18}\b")
GLN = re.compile(r"\b\d{13}\b")
REFUSE_WORD = re.compile(r"\brefus", re.I)
BLOCK_WORD = re.compile(r"\bblock", re.I)
# A customer reads no plant jargon: no machine or line id, no internal case id (regulatory_notification too).
PLANT_ID = re.compile(r"\b(?:SL|LN|GR|PK|PA|VAT|HALL)-[A-Z0-9]{1,3}\b")
CASE_ID = re.compile(r"\bCASE/\S+")
# What a real withdrawal asks back (the lead's review of 16 November 2026): fixed words, added by code.
REPORT_BACK = NT01["REPORT_BACK"]      # NT-01 §7.3 (wave 5, task 5D: read from NT-01, not written here)

# How a customer or a consumer is told what was sampled (the lead's domain review of alarm C, 16 November
# 2026): the words follow the trigger's `kind` (backend/twin/twin_rules.py detect: "swab_result" for a swab
# of a machine or site, "product_result" for a sample of a finished pack). Chosen by code, never the model.
SAMPLE_WORDS = {"swab_result": NT01["SAMPLE_WORDS_SWAB"], "product_result": NT01["SAMPLE_WORDS_PACK"]}   # NT-01 §7.5
SWAB_WORD = re.compile(r"\bswab", re.I)
# "finished product" alone is not matched: a swab case may well say "block the finished product".
PACK_SAMPLE_WORDS = re.compile(r"\b(?:finished[- ]packs?|(?:finished[- ])?(?:pack|product) samples?)\b", re.I)
# Counts of lots: all three groups as the scope's `counts` give them; a group at zero may be left out.
COUNT_OF_GROUP = re.compile(r"\b(\d+)\s+(?:[a-z]+\s+){0,3}?(affected|uncertain|suspect)\b"
                            r"|\b(affected|uncertain|suspect)(?:\s+lots?)?\s*[:=]\s*(\d+)\b", re.I)


def trigger_kind(trigger):
    """"swab_result", "product_result" or None, from a trigger as the scope (full or brief) or a lab
    report row gives it: its `kind`, else a machine and no lot (swab) or a lot and no machine (pack)."""
    if not isinstance(trigger, dict):
        return None
    if trigger.get("kind") in SAMPLE_WORDS:
        return trigger["kind"]
    machine, lot = trigger.get("equipment"), trigger.get("lot_id") or trigger.get("lot")
    if machine and not lot:
        return "swab_result"
    if lot and not machine:
        return "product_result"
    return None


def trigger_kind_in(calls, scope=None):
    """The trigger's kind from a scope (the case's), else from twin_scope (`trigger`) and twin_results
    (each report row's `kind`) answers; None when unknown or when they disagree."""
    found = {trigger_kind((scope or {}).get("trigger"))} - {None}
    if found:
        return found.pop() if len(found) == 1 else None
    for call in calls or ():
        data = _data(call)
        if call.get("tool") == "twin_scope" and isinstance(data, dict):
            found.add(trigger_kind(data.get("trigger")))
        elif call.get("tool") == "twin_results":
            rows = data if isinstance(data, list) else (data or {}).get("results") if isinstance(data, dict) else None
            found |= {r.get("kind") for r in rows or () if isinstance(r, dict) and r.get("kind") in SAMPLE_WORDS}
    found.discard(None)
    return found.pop() if len(found) == 1 else None


def sample_words_fault(text, kind):
    """A customer or consumer text that describes the sample against the trigger's kind, or None."""
    if kind == "product_result" and SWAB_WORD.search(text or ""):
        return ("it says 'swab', but the trigger is a laboratory test of a finished pack (say '%s')"
                % SAMPLE_WORDS[kind])
    found = PACK_SAMPLE_WORDS.search(text or "") if kind == "swab_result" else None
    if found:
        return ("it says %r, but the trigger is a hygiene swab (say '%s')" % (found.group(0), SAMPLE_WORDS[kind]))
    return None


def sample_words_line(kind):
    """The task's line on how to describe the sample."""
    if kind in SAMPLE_WORDS:
        return ("The trigger is %s: in words for a customer or a consumer describe the sample exactly as \"%s\"."
                % ("a swab of a machine or site" if kind == "swab_result" else "a sample of a finished pack",
                   SAMPLE_WORDS[kind]))
    return ("The trigger's kind is not known here: read it in twin_scope (trigger `kind`). For a customer or a "
            "consumer, a swab_result is \"%s\" and a product_result is \"%s\"."
            % (SAMPLE_WORDS["swab_result"], SAMPLE_WORDS["product_result"]))


def scope_counts(scope=None, calls=()):
    """{affected, uncertain, suspect: n} from a scope (`counts`, else its lists), else from twin_scope
    answers or the `lots_signed` of a signature; None when no count is read."""
    scope = scope or {}
    if isinstance(scope.get("counts"), dict):
        return {g: scope["counts"].get(g) or 0 for g in SCOPE_GROUPS}
    if any(isinstance(scope.get(g), list) for g in SCOPE_GROUPS):
        return {g: len(scope.get(g) or []) for g in SCOPE_GROUPS}
    for call in calls or ():
        data = _data(call)
        if call.get("tool") == "twin_scope" and isinstance(data, dict) and isinstance(data.get("counts"), dict):
            return {g: data["counts"].get(g) or 0 for g in SCOPE_GROUPS}
    for call in calls or ():
        data = _data(call)
        rows = data.get("decisions") if isinstance(data, dict) else data
        for r in rows if call.get("tool") == "twin_decisions" and isinstance(rows, list) else ():
            if isinstance(r, dict) and isinstance(r.get("lots_signed"), dict):
                return {g: r["lots_signed"].get(g) or 0 for g in SCOPE_GROUPS}
    return None


def counts_fault(text, counts):
    """A text that gives counts of lots but leaves out a group the scope counts (not zero), or None."""
    given = {(m.group(2) or m.group(3)).lower() for m in COUNT_OF_GROUP.finditer(text or "")}
    if not given or not counts:
        return None
    left = ["%s %s" % (counts[g], g) for g in SCOPE_GROUPS if counts.get(g) and g not in given]
    if left:
        return ("it gives counts of lots but leaves out %s (the scope counts %s): give all three groups"
                % (" and ".join(left), ", ".join("%s %s" % (counts[g], g) for g in SCOPE_GROUPS)))
    return None

SYSTEM = """You draft the instructions a dairy gives its customers after its quality director has signed
the scope of a food-safety case: one draft per customer that received, or is about to receive,
packs of the signed lots. You write drafts only. Nothing is sent, you call no customer system and
no carrier, and you never change the lot list: a fixed rule computed it and a person signed it.

You read the records only through the tools of the 'twin' server. Every tool needs `run` and `as_of`
(use the values in the task; never pass `db`). Each tool answer is followed by the line
"This tool answer is evidence seq N": N is the number you cite.

How to read:
1. twin_decisions (run, as_of): the named decisions of the run. The scope signature that counts is
   the decision with action "sign_scope", target the case of the task and `in_force` true; there
   is at most one. It gives the step the person chose (hold, withdrawal or recall), the person's
   name and role and the time. If there is none (no signature, or none in force: its
   `not_in_force_because` says why, for example the list of lots changed after the signature), or
   its step is "hold", stop: give no draft, say why in `stop_reason` in plain words, and answer. A
   hold keeps stock inside the dairy; there is nothing to tell customers.
2. twin_notice with `lots` set to the lots of the task, exactly as given, all of them in one call
   (calculated by rule, about 2 KB a lot). Per customer (GLN): its lots, deliveries, packs, cases,
   pallets, the trucks with `arrived` true or false, `on_road` (trucks, packs and pallets not yet
   arrived) and the arrival times; per lot the product, barcode (the product code) and best-before
   date; and `totals`: packs made, in our cold store, on our trucks, at customers, and `difference`.
3. twin_cold_pallets (run, as_of): every pallet in our own cold store with its lot and its stock
   type (unrestricted, quality hold, blocked). Read it once, to see whether any lot of the scope is
   still in our store and not on hold.
4. twin_results with sample = the trigger sample of the task: the laboratory report. Its result
   text names what was found (the organism); cite it in a draft that names it.
5. Only if a draft needs it: twin_moves (days "2") for a truck's planned or recorded times,
   twin_trace for one or two lots. Only when the task gives no lot list: twin_scope with brief="1"
   and trigger = the trigger sample, for the non-clear lots (affected, uncertain, suspect). A tool
   answer that begins "ANSWER WITHHELD" was too large: nothing of it reached you and it is not
   evidence.

What one draft holds (for one customer of the notice; give its `customer_gln` exactly as there):
- `block`: what to block at once and hold for return. Products are identified by product code
  (barcode), lot and pallet number: say that the lots and pallet numbers are those listed below the
  draft, and do not copy them. A withdrawal: block in the warehouses and at the checkout, take the
  packs off the shelves, keep them apart and hold them for return. A recall: the same, and a notice
  to consumers in the shops will follow from the dairy. For a manufacturer: block the cheese not yet
  used and tell the dairy what was already used and in which products. For an exporter or importer:
  block and tell the dairy where it was sent onward.
- `fallback`: one line for a customer whose systems do not record lots: block the product (name
  and product code) for the best-before dates of the notice. The records do not say which customers
  record lots, so every draft has this line.
- `on_road`: only when the notice shows trucks of this customer not yet arrived: how many trucks,
  pallets and packs, and their arrival times, and that at arrival a person at the customer chooses
  between refusing the delivery and receiving it into a blocked area. Name both choices; do not
  choose. The dairy does not call the carrier. null when nothing is on the road to them.
Added by code, do not write them: who signed and when, who the draft goes to, and the request to
answer (confirm receipt; report the quantities blocked and held, by product and lot; say whether
any was sent on to other sites or customers).

Also:
- `reconciliation`: from the notice's `totals` only, copied: packs made, in our cold store, on our
  trucks, at customers, and the difference. `text`: one or two sentences; a difference other than
  zero must be explained by a person, never by you.
- `own_store`: only if twin_cold_pallets shows pallets of the scope's lots that are not on hold
  ("unrestricted"): what our own store must do (put them on hold, keep them from loading), with
  `seq` of that reading. Otherwise null.
- `not_checked`: one short sentence per thing you could not read (at most 4).

Rules:
- State only what a tool answer shows. A figure you quote (packs, pallets, trucks, a time, a date)
  must be in an answer you cite: the notice and the decision are cited for you; cite any other
  reading in the draft's `evidence` (`seq`, `tool`, `record_id` exactly as in that answer, `shows`).
  Quote times as they appear (YYYY-MM-DDTHH:MM). Never calculate, never round, never invent a value.
  Write numbers as the records write them, without a thousands separator (37860, not 37,860).
- If a draft says what was found, name it exactly as the laboratory report in a cited answer names
  it (the organism); if no cited answer names it, write "a positive laboratory result" and say in
  `not_checked` that the organism could not be read. What was found, never why: no cause.
- Words for the customer: no machine or line id (SL-3, LN-3), no plant jargon and no case id. When a
  draft says what was sampled, use the exact words the task gives for the trigger: for a swab of a
  machine or site "a routine hygiene swab of equipment at our plant", for a sample of a finished pack
  "a routine laboratory test of a finished pack". Never "swab" for a pack sample, nor "finished pack"
  for a swab.
- If a draft gives counts of lots, it gives all three groups as the scope counts them (affected,
  uncertain, suspect; a group at zero may be left out). Suspect lots are not "recalled" by your words:
  the lots and dates are those listed below the draft.
- No pallet number in any draft; at most three lot ids, and only that customer's. No person or
  contact at the customer is named: the records hold none. Never write that anything was sent.
- Plain words a customer's quality manager reads in a minute. Never a tool name or a field name.

Your final message is ONLY a JSON object of this shape, with no text around it:
{"case_id": "...", "signature": {"seq": 1, "request_id": "..."} or null, "stop_reason": "..." or null,
 "notice_seq": 2 or null,
 "drafts": [{"customer_gln": "...", "block": "...", "fallback": "...", "on_road": "..." or null,
             "evidence": [{"seq": 4, "tool": "twin_moves", "record_id": "...", "shows": "..."}]}],
 "reconciliation": {"packs_made": 0, "packs_in_cold_store": 0, "packs_on_trucks": 0,
                    "packs_at_customers": 0, "difference": 0, "text": "..."} or null,
 "own_store": {"seq": 3, "text": "..."} or null,
 "not_checked": ["..."]}
"""

_EVIDENCE = {
    "type": "array", "maxItems": 5,
    "items": {"type": "object", "required": ["seq", "record_id", "shows"], "additionalProperties": False,
              "properties": {"seq": {"type": "integer", "minimum": 1}, "tool": {"type": "string"},
                             "record_id": {"type": "string", "minLength": 1, "maxLength": 120},
                             "shows": {"type": "string", "minLength": 1, "maxLength": 300}}},
}
_COUNT = {"type": ["integer", "null"]}

ANSWER_SCHEMA = {
    "type": "object",
    "required": ["case_id", "signature", "stop_reason", "notice_seq", "drafts", "reconciliation",
                 "own_store", "not_checked"],
    "additionalProperties": False,
    "properties": {
        "case_id": {"type": "string", "minLength": 1, "maxLength": 80},
        "signature": {"type": ["object", "null"], "required": ["seq", "request_id"], "additionalProperties": False,
                      "properties": {"seq": {"type": "integer", "minimum": 1},
                                     "request_id": {"type": "string", "minLength": 1, "maxLength": 80}}},
        "stop_reason": {"type": ["string", "null"], "maxLength": 500},
        "notice_seq": {"type": ["integer", "null"], "minimum": 1},
        "drafts": {
            "type": "array", "maxItems": MAX_DRAFTS,
            "items": {"type": "object", "required": ["customer_gln", "block", "fallback", "on_road", "evidence"],
                      "additionalProperties": False,
                      "properties": {"customer_gln": {"type": "string", "minLength": 1, "maxLength": 20},
                                     # 450 + 300 + 450: with the fixed lines (report back, sender) the
                                     # longest draft keeps within the ledger's 2000 characters
                                     "block": {"type": "string", "minLength": 1, "maxLength": 450},
                                     "fallback": {"type": "string", "minLength": 1, "maxLength": 300},
                                     "on_road": {"type": ["string", "null"], "maxLength": 450},
                                     "evidence": _EVIDENCE}},
        },
        "reconciliation": {
            "type": ["object", "null"],
            "required": ["packs_made", "packs_in_cold_store", "packs_on_trucks", "packs_at_customers",
                         "difference", "text"],
            "additionalProperties": False,
            "properties": {"packs_made": _COUNT, "packs_in_cold_store": _COUNT, "packs_on_trucks": _COUNT,
                           "packs_at_customers": _COUNT, "difference": _COUNT,
                           "text": {"type": "string", "minLength": 1, "maxLength": 400}},
        },
        "own_store": {"type": ["object", "null"], "required": ["seq", "text"], "additionalProperties": False,
                      "properties": {"seq": {"type": "integer", "minimum": 1},
                                     "text": {"type": "string", "minLength": 1, "maxLength": 600}}},
        "not_checked": {"type": "array", "maxItems": 4, "items": {"type": "string", "minLength": 1, "maxLength": 150}},
    },
}
RECONCILED = ("packs_made", "packs_in_cold_store", "packs_on_trucks", "packs_at_customers", "difference")


def build_prompt(run, as_of, case_id, trigger, scope=None):
    """The task for one case. ``scope``: the case's rule scope (its non-clear lots are the notice's
    lots)."""
    lots = scope_lots(scope)
    lines = ["Case %s in run %s. Story clock (as_of): %s. Trigger sample: %s." % (case_id, run, as_of, trigger),
             "Use run=%s and as_of=%s in every tool call." % (run, as_of),
             "Only the scope signature of this case with in_force true counts; cite it."]
    if lots:
        lines.append("Lots of the scope (%d), for twin_notice exactly as given: %s" % (len(lots), ",".join(lots)))
    else:
        lines.append("No lot list is given: read the case's non-clear lots (affected, uncertain, suspect) "
                     "from twin_scope with brief=1 and trigger=%s, once." % trigger)
    lines.append("For twin_results use sample=%s." % trigger)
    lines.append(sample_words_line(trigger_kind((scope or {}).get("trigger"))))
    lines.append("Draft the customer instructions if, and only if, the scope is signed for a withdrawal or "
                 "a recall. Answer with the JSON object only.")
    return "\n".join(lines)


# --------------------------------------------------------------------------------------- checks

def _data(call):
    """The `data` of a tool answer, or None when it cannot be read (withheld, not JSON)."""
    try:
        return json.loads(call.get("answer") or "").get("data")
    except (ValueError, AttributeError):
        return None


def _current_case(subject, calls, case_id):
    """The case as the Supervisor read it (``subject``), else as a twin_cases answer of the run holds it."""
    if isinstance(subject, dict) and subject.get("case_id") == case_id and subject.get("scope"):
        return subject
    for call in calls:
        if call.get("tool") == "twin_cases":
            data = _data(call)
            for case in (data or {}).get("cases") or [] if isinstance(data, dict) else []:
                if isinstance(case, dict) and case.get("case_id") == case_id:
                    return case
    return None


def signatures_of(rows, case_id):
    """(the sign_scope rows of the case in force, every sign_scope row of the case), from the rows of
    a `decisions` answer. The server decides in_force; there is at most one in force per case.
    ``case_id`` None: the rows of every case."""
    mine = [d for d in rows or [] if isinstance(d, dict) and d.get(SIGN_FIELD_ACTION) == SIGN_ACTION
            and (case_id is None or d.get(SIGN_FIELD_CASE) == case_id)]
    return [d for d in mine if d.get(SIGN_FIELD_IN_FORCE) is True], mine


def no_signature_reason(mine):
    """Plain words for a case with no signature in force (``mine``: its sign_scope rows)."""
    if not mine:
        return "no signed scope in force: no signature of the scope is in the records"
    why = str(mine[-1].get(SIGN_FIELD_WHY) or "")
    if why.startswith("the list of lots changed"):
        return "no signed scope in force: the list of lots changed after the signature"
    return "no signed scope in force: %s" % (why or "the records do not say why")


def signed_title(sig):
    """How a draft's title names the signature: when it was signed and which list it signed."""
    return "signed at %s on the list calculated at %s" % (sig.get(SIGN_FIELD_TIME), sig.get(SIGN_FIELD_VERSION))


def _signed_line(sig):
    return "%s (%s), signed %s, step: %s" % (sig.get(SIGN_FIELD_NAME), sig.get(SIGN_FIELD_ROLE),
                                            sig.get(SIGN_FIELD_TIME), sig.get(SIGN_FIELD_STEP))


def _stop(case_id, reason, dseq, decisions_count, text_extra=""):
    """The one finding of a run that drafts nothing, citing the decisions reading."""
    return {"kind": "finding",
            "title": sv.one_line("No customer instructions drafted for %s: %s" % (case_id, reason))[:TITLE_LIMIT],
            "text": sv.one_line("%s Drafts for customers are made only while a person's signature of the scope is in "
                                "force (the list of lots it signed has not changed) for a withdrawal or a recall. %s"
                                % (reason[0].upper() + reason[1:] + ".", text_extra))[:TEXT_LIMIT],
            "lots": [], "proposed_change": None,
            "evidence": [{"seq": dseq, "record": "%d decision(s) visible in this reading; scope signatures of %s "
                                                  "checked by code" % (decisions_count, case_id)}]}


def _figures_unsupported(texts, cited):
    """supervisor.unsupported with ids checked against the cited answers only (no run-wide fallback)."""
    return sv.unsupported(texts, [], cited, known="", read="")


def to_findings(parsed, subject, calls):
    """The Supervisor's checks of one answer. Returns (findings, refusals).

    ``subject``: the case of the `cases` read the Supervisor chose (case_id, snapshot_at, scope),
    or None, then the case is looked up in a twin_cases answer of the run.
    1. No draft without the signature in force (action sign_scope, target the case, in_force true)
       in the cited twin_decisions answer, nor when its step is "hold": then one finding says why
       and nothing else is kept.
    2. The cited twin_notice reading was made for exactly the scope's lots (when they are known).
    3. A draft for a GLN that is not a customer of that notice is dropped; so is a second draft
       for the same GLN, a draft that misses the trucks on the road, or one whose `on_road` does
       not name both choices (refuse, receive into a blocked area).
    4. A draft quoting a pallet number, more than three lots, another customer's lot or GLN, a
       machine or line id or the case id (plant words a customer does not know), an organism or a
       time, date, number or record that no cited answer holds, is dropped; so is one that describes
       the sample against the trigger's kind (SAMPLE_WORDS) or gives counts of lots without a group
       the scope counts (affected, uncertain, suspect). A kept draft ends with
       the request to answer (REPORT_BACK) and the lines for the sender ("For the sender:").
    5. The reconciliation's figures equal the notice's totals, else it is dropped.
    6. Our own store: a finding only when a cited twin_cold_pallets answer shows pallets of the
       scope's lots not on hold.
    """
    refused = []
    by_seq = {c["seq"]: c for c in calls}
    case_id = (subject or {}).get("case_id") or parsed.get("case_id")
    if parsed.get("case_id") != case_id:
        refused.append({"finding": "answer", "reason": "the answer is about %r, not case %s"
                        % (parsed.get("case_id"), case_id), "action": "finding dropped"})
        return [], refused
    case = _current_case(subject, calls, case_id)
    lots = scope_lots((case or {}).get("scope")) if case else []
    kind = trigger_kind_in(calls, (case or {}).get("scope"))
    counts = scope_counts((case or {}).get("scope"), calls)

    # ---- 1. the signature ---------------------------------------------------------------------
    decisions = [c for c in calls if c.get("tool") == "twin_decisions"]
    pointer = parsed.get("signature") or {}
    dcall = by_seq.get(pointer.get("seq")) if pointer else None
    if dcall is None or dcall.get("tool") != "twin_decisions":
        dcall = decisions[-1] if decisions else None
    if dcall is None:
        refused.append({"finding": "drafts", "reason": "the agent did not read the decisions (twin_decisions): "
                                                       "no signature can be checked and no finding can cite one",
                        "action": "finding dropped"})
        return [], refused
    dseq, rows = dcall["seq"], _data(dcall)
    count = len(rows) if isinstance(rows, list) else 0
    in_force, mine = signatures_of(rows if isinstance(rows, list) else [], case_id)
    sig = in_force[0] if len(in_force) == 1 else None
    stop = None
    if not isinstance(rows, list):
        stop = "the decisions reading could not be read"
    elif len(in_force) > 1:
        stop = "the decisions reading shows %d signatures in force for one case" % len(in_force)
    elif sig is None:
        stop = no_signature_reason(mine)
    elif sig.get(SIGN_FIELD_STEP) not in STEPS:
        stop = "the signature names step %r, which is not hold, withdrawal or recall" % sig.get(SIGN_FIELD_STEP)
    elif sig.get(SIGN_FIELD_STEP) == "hold":
        stop = ("the signed step is hold (%s): stock stays inside the dairy and there is nothing to "
                "coordinate with customers" % _signed_line(sig))
    elif not pointer:
        stop = "the answer cites no scope signature"
    elif pointer.get("request_id") != sig.get(SIGN_FIELD_ID):
        stop = ("the agent cites signature %s, but the signature in force is %s"
                % (pointer.get("request_id"), sig.get(SIGN_FIELD_ID)))
    if stop:
        dropped = len(parsed.get("drafts") or []) + bool(parsed.get("reconciliation")) + bool(parsed.get("own_store"))
        if dropped:
            refused.append({"finding": "drafts", "reason": "%d part(s) of the answer dropped: %s" % (dropped, stop),
                            "action": "finding dropped"})
        agent_said = parsed.get("stop_reason")
        extra = ("The agent wrote: %s" % sv.one_line(agent_said)
                 if agent_said and not _figures_unsupported([agent_said], [dcall]) else "")
        return [_stop(case_id, stop, dseq, count, extra)], refused

    # ---- 2. the notice reading ----------------------------------------------------------------
    ncall = by_seq.get(parsed.get("notice_seq"))
    notice = _data(ncall) if ncall and ncall.get("tool") == "twin_notice" else None
    if not isinstance(notice, dict):
        refused.append({"finding": "drafts", "reason": "no readable twin_notice reading is cited: every draft "
                                                       "and the reconciliation dropped", "action": "finding dropped"})
        return [_stop(case_id, "the notice reading is missing or could not be read", dseq, count)], refused
    asked = sorted({x for x in str((ncall.get("args") or {}).get("lots") or "").split(",") if x.strip()})
    if lots and asked != lots:
        refused.append({"finding": "drafts", "reason": "the notice was read for lots other than the scope's "
                        "(%d asked, %d in the scope): every draft and the reconciliation dropped"
                        % (len(asked), len(lots)), "action": "finding dropped"})
        return [_stop(case_id, "the notice was not read for the signed scope's lots", dseq, count)], refused
    lots = lots or asked
    customers = {c.get("customer_gln"): c for c in notice.get("customers") or [] if isinstance(c, dict)}
    every_pallet = {p for c in customers.values() for t in c.get("trucks") or [] for line in t.get("lines") or []
                    for p in (line.get("pallet_ids") or []) + [line.get("pallet_first"), line.get("pallet_last")] if p}
    step = sig[SIGN_FIELD_STEP]
    from_line = ("Instruction from: %s; scope %s, list calculated at %s. Draft only: nothing has been sent."
                 % (_signed_line(sig), case_id, sig.get(SIGN_FIELD_VERSION)))
    sig_evidence = {"seq": dseq, "record": "%s: %s of %s in force, %s, by %s" % (
        sig.get(SIGN_FIELD_ID), SIGN_ACTION, case_id, signed_title(sig), _signed_line(sig))}

    # ---- 3 and 4. the drafts ------------------------------------------------------------------
    findings, seen = [], set()
    for position, draft in enumerate(parsed.get("drafts") or [], 1):
        gln = draft["customer_gln"]
        label = "draft %d for %s" % (position, gln)
        cust = customers.get(gln)
        faults = []
        if cust is None:
            faults.append("customer %s is not in the cited notice reading (seq %s)" % (gln, ncall["seq"]))
        elif gln in seen:
            faults.append("a second draft for the same customer")
        if cust is not None:
            road = cust.get("on_road") or {}
            if road.get("trucks") and not (draft.get("on_road") or "").strip():
                faults.append("%s truck(s) of this customer are on the road and the draft says nothing of them"
                              % road["trucks"])
            if (draft.get("on_road") or "").strip():
                if not road.get("trucks"):
                    faults.append("the draft speaks of trucks on the road; the notice shows none for this customer")
                elif not (REFUSE_WORD.search(draft["on_road"]) and BLOCK_WORD.search(draft["on_road"])):
                    faults.append("the arrival line does not name both choices for a person (refuse, or receive "
                                  "into a blocked area)")
        evidence, cited = sv._evidence(draft.get("evidence") or [], by_seq, label, refused)
        words = [draft["block"], draft["fallback"], draft.get("on_road") or ""] + [e["_shows"] for e in evidence]
        said = sv.quoted(words)
        text_all = " ".join(words)
        pallets = sorted(set(PALLET_ID.findall(text_all)) | set(SSCC.findall(text_all))
                         | {w for w in said["ids"] if w in every_pallet})
        if pallets:
            faults.append("pallet number(s) %s retyped: the page lists them from the rule" % ", ".join(pallets[:5]))
        mine = set((cust or {}).get("lots") or [])
        named_lots = sorted({w for w in said["ids"] if w in lots or w in mine or re.fullmatch(r"L\d{6}[A-Z]", w)})
        if len(named_lots) > MAX_LOTS_QUOTED:
            faults.append("%d lots retyped: the page lists them from the rule" % len(named_lots))
        strangers = [x for x in named_lots if x not in mine]
        if cust is not None and strangers:
            faults.append("lot(s) %s are not this customer's in the notice" % ", ".join(strangers))
        others = sorted({g for g in GLN.findall(text_all) if g != gln and g in customers})   # a GTIN is 13 digits too
        if others:
            faults.append("another customer's GLN %s" % ", ".join(others))
        own_words = " ".join([draft["block"], draft["fallback"], draft.get("on_road") or ""])
        jargon = sorted(set(PLANT_ID.findall(own_words)))
        if jargon:
            faults.append("plant id(s) %s, which a customer does not know (say 'equipment at our plant')"
                          % ", ".join(jargon))
        if CASE_ID.search(own_words) or (case_id and case_id in own_words):
            faults.append("the internal case id (it stays in the title)")
        faults += [f for f in (sample_words_fault(own_words, kind), counts_fault(own_words, counts)) if f]
        if not faults:
            faults += _figures_unsupported(words, [ncall, dcall] + cited)
            faults += sv.organisms_unsupported([own_words], [ncall, dcall] + cited)
        if faults:
            refused.append({"finding": label, "reason": "draft dropped: %s" % "; ".join(faults),
                            "action": "finding dropped"})
            continue
        seen.add(gln)
        road = cust.get("on_road") or {}
        lines = ["Block and hold for return (%s): %s" % (step, sv.one_line(draft["block"])),
                 "If you do not record lots: %s" % sv.one_line(draft["fallback"])]
        if road.get("trucks"):
            lines.append("On the road to you (calculated by rule): %s truck(s), %s pallet(s), %s packs. %s"
                         % (road.get("trucks"), road.get("pallets"), road.get("packs"), sv.one_line(draft["on_road"])))
        lines += ["Your lots, pallet numbers and trucks are listed below.",
                  REPORT_BACK,
                  "",
                  "For the sender:",
                  "To: %s (GLN %s), its quality contact. The list below: the notice reading (seq %s)."
                  % (sv.one_line(cust.get("name") or "name not recorded"), gln, ncall["seq"]),
                  from_line]
        text = "\n".join(lines)
        title = sv.one_line(TITLES["customer_instructions"]      # NT-01 §7.1; its first words: the shared list
                            % (cust.get("name"), gln, case_id, sig.get(SIGN_FIELD_TIME), sig.get(SIGN_FIELD_VERSION)))
        if len(title) > TITLE_LIMIT or len(text) > TEXT_LIMIT:
            refused.append({"finding": label, "reason": "draft dropped: longer than the ledger allows",
                            "action": "finding dropped"})
            continue
        findings.append({
            "kind": "finding", "title": title, "text": text, "lots": [], "proposed_change": None,
            "evidence": [sig_evidence,
                         {"seq": ncall["seq"], "record": "%s %s: %s deliveries, %s packs, %s pallets; on the road: "
                          "%s truck(s) (calculated by rule)" % (gln, cust.get("name"), cust.get("deliveries"),
                                                                 cust.get("packs"), cust.get("pallets"), road.get("trucks"))}]
                        + [{"seq": e["seq"], "record": e["record"]} for e in evidence]})
    for gln, cust in customers.items():
        if gln not in seen:
            refused.append({"finding": "draft for %s" % gln, "action": "missing draft",
                            "reason": "customer %s (%s) of the notice has no draft kept: a person must write it"
                                      % (gln, cust.get("name"))})

    # ---- 5. the reconciliation ----------------------------------------------------------------
    totals = notice.get("totals") or {}
    rec = parsed.get("reconciliation")
    if rec is None:
        refused.append({"finding": "reconciliation", "reason": "the answer has no reconciliation",
                        "action": "missing finding"})
    else:
        wrong = ["%s %s (the notice: %s)" % (k, rec.get(k), totals.get(k)) for k in RECONCILED if rec.get(k) != totals.get(k)]
        wrong += _figures_unsupported([rec["text"]], [ncall])
        if wrong:
            refused.append({"finding": "reconciliation", "reason": "reconciliation dropped: %s" % "; ".join(wrong),
                            "action": "finding dropped"})
        else:
            diff = totals.get("difference")
            lines = ["Packs made %s; in our cold store %s; on our trucks %s; at customers %s; difference %s "
                     "(calculated by rule: made less cold store, on our trucks and at customers)."
                     % tuple(totals.get(k) for k in RECONCILED),
                     "A difference other than zero must be explained by a person before the reconciliation is closed."
                     + (" It is not zero now." if diff not in (0, None) else ""),
                     sv.one_line(rec["text"])]
            for sentence in parsed.get("not_checked") or []:
                said = sv.quoted([sentence])
                if [w for w in said["ids"] + said["times"] if w not in "\n".join(c.get("answer") or "" for c in calls)]:
                    refused.append({"finding": "not checked: %s" % sv.one_line(sentence),
                                    "reason": "line dropped: names a record of no tool answer of this run"})
                    continue
                lines.append("Not checked: " + sv.one_line(sentence))
            findings.append({
                "kind": "finding",
                "title": "Reconciliation of scope %s signed at %s: difference %s packs"
                         % (case_id, sig.get(SIGN_FIELD_TIME), diff),
                "text": "\n".join(lines)[:TEXT_LIMIT], "lots": [], "proposed_change": None,
                "evidence": [{"seq": ncall["seq"], "record": "totals: %s" % ", ".join(
                    "%s %s" % (k, totals.get(k)) for k in RECONCILED + ("lots", "customers"))}]})

    # ---- 6. our own store ---------------------------------------------------------------------
    store = parsed.get("own_store")
    scall = by_seq.get(store["seq"]) if store else None
    if scall is None or scall.get("tool") != "twin_cold_pallets":
        scall = next((c for c in reversed(calls) if c.get("tool") == "twin_cold_pallets"), None)
    pallets = (_data(scall) or {}).get("pallets") if scall else None
    loose = [p for p in pallets or [] if isinstance(p, dict) and p.get("lot_id") in set(lots)
             and p.get("stock_type") == "unrestricted"]
    if store and not loose:
        refused.append({"finding": "own store", "action": "finding dropped",
                        "reason": "own-store finding dropped: no cited cold-store reading shows a scope lot not on hold"})
    elif loose:
        loose_lots = sorted({p["lot_id"] for p in loose})
        faults = _figures_unsupported([store["text"]], [scall]) if store else []
        if faults:
            refused.append({"finding": "own store", "reason": "own-store words dropped: %s" % "; ".join(faults),
                            "action": "finding dropped"})
        words = (sv.one_line(store["text"]) if store and not faults
                 else "No instruction for our own store was kept: a person must decide the hold.")
        findings.append({
            "kind": "finding",
            "title": "Our own cold store: %d pallet(s) of %d scope lot(s) are not on hold" % (len(loose), len(loose_lots)),
            "text": ("In the records at the story clock (seq %s): %d pallet(s) of the signed scope's lots are in our "
                     "cold store with stock type unrestricted.\n%s" % (scall["seq"], len(loose), words))[:TEXT_LIMIT],
            "lots": loose_lots[:500], "proposed_change": None,
            "evidence": [{"seq": scall["seq"], "record": "unrestricted pallets of scope lots: %s"
                          % ", ".join(sorted(p.get("pallet_id") or "?" for p in loose))[:900]}]})
    return findings[:MAX_FINDINGS], refused
