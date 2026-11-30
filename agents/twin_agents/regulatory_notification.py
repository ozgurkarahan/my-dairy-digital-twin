"""The Regulatory Notification agent: its instructions, its task for one case, the shape of its answer
and its own checks (to_findings).

Its job (docs/design-brief.md, agent table; docs/records-spec.md, 10.2 `out_authority_notice`): DRAFT
the words of the notices of a case. Nothing is sent and nothing is written; a person signs and sends.
It never changes the lot list: every finding it returns has `lots` empty. The agent writes the WORDS;
the rule supplies the LISTS: the page joins the `notice` read (lots, pallets, quantities per customer)
under each draft, so a draft must not retype them.

Drafts:
- "first notice to the authority": as soon as a case is open, before any signature. The trigger
  without a conclusion on the cause, the products concerned so far, what the dairy has done (holds),
  and that the scope follows as an update. With a signed scope cited, the same recipient gets an
  "update" instead (records-spec line 579: an update follows with the signed list).
- after a signed scope only, and only when the signed step is "withdrawal" or "recall": one draft per
  customer that received lots of the signed scope; only when the signed step is "recall", one consumer
  notice. A signed "hold" keeps stock inside the dairy: no customer draft and no consumer draft; the
  authority update still says the signed step.

The signature (a person's decision, backend/TWIN-API.md sign_scope): one row of the `decisions` read
(twin_decisions). The signature that counts is the one the server marks `in_force` (the latest of the
case, while the list of lots it signed has not changed); this module never decides it by itself.
"""
import json
import re

from agents.twin_agents import recall_coordination as rc, supervisor as sv
from agents.twin_agents.wording import NT01, TITLES

AGENT = "regulatory-notification"

# The `decisions` row of a signed scope (one contract with recall_coordination.SIGN_FIELD_*).
SIGN_ACTION = rc.SIGN_ACTION        # decisions[].action   = "sign_scope"
SIGN_CASE = "target"                # decisions[].target   = the case id, e.g. CASE/S-26-1159
SIGN_STEP = "step"                  # decisions[].step     = one of STEPS
SIGN_IN_FORCE = rc.SIGN_FIELD_IN_FORCE   # decisions[].in_force = true for the one signature that counts
SIGN_VERSION = "scope_version"      # decisions[].scope_version = the time of the list signed (display only)
SIGN_NAME, SIGN_ROLE, SIGN_TIME = "name", "role", "decided_at"
STEPS = ("hold", "withdrawal", "recall")
CUSTOMER_STEPS = ("withdrawal", "recall")     # a hold keeps stock inside the dairy

# Door (a) readings this agent is shown (backend/twin/twin_mcp.py names). Not twin_cases: its answer is
# far over the harness limit and was withheld on every live run (16 November 2026). What the dairy has
# done (holds, blocks, stops) comes from twin_decisions (named decisions) and twin_proposals (an open
# "confirm-hold" proposal exists only for a lot under an automatic own-stock hold): both a few KB.
# The organism comes from twin_results for the trigger sample (the lab report's result_text).
TOOLS = ("twin_scope", "twin_results", "twin_notice", "twin_decisions", "twin_proposals", "twin_lab",
         "twin_customers")

RECIPIENTS = ("authority", "customer", "consumers")

# Destination rules: from this table, not from the model. Each row has its source in docs/.
# Left out (no source in docs/): UK and Gulf destinations (design-brief.md line 40 names them, no rule),
# deadlines in hours, a fixed recall form (research 4.3 line 140: none was found).
DESTINATIONS = {
    "authority": {
        "to": "Fødevarestyrelsen, the Danish food authority",
        "channel": "the contact form on the authority's website; out of office hours also its duty phone "
                   "(Fødevarevagten)",
        "when": "at once; do not wait for all data, send the rest as updates",
        "source": "docs/research/recall-case-management.md lines 134 and 138; docs/records-spec.md line 579",
    },
    "eu_alert": {
        "to": "the EU rapid alert system (RASFF)",
        "channel": "filed by Fødevarestyrelsen, never by the dairy",
        "when": "the authority's step when product went to or came from another EU country",
        "source": "docs/research/recall-case-management.md line 155; docs/domain-primer.md line 30",
    },
    "customer": {
        "to": "each customer that received lots of the signed scope",
        "channel": "e-mail to its quality contact; out of office hours also a phone call",
        "when": "at each signed scope version",
        "source": "docs/records-spec.md line 581; docs/research/recall-case-management.md lines 145 to 147",
    },
    "consumers": {
        "to": "consumers (public notice)",
        "channel": "press release; the authority publishes a news item for recalls of products sold to "
                   "consumers",
        "when": "only when the signed step is recall",
        "source": "docs/design-brief.md line 50; docs/research/recall-case-management.md lines 149 and 156",
    },
}

MAX_LOT_CODES = 3                    # a few may be quoted; a list is the rule's, joined by the page
LOT_CODE = re.compile(r"\bL\d{6}[A-Z]\b")
PALLET_ID = re.compile(r"\bP\d{6}\b")
# The cause check: words that state or explain a cause. Limit: a cause put in other words passes,
# and a draft that only says the cause is still open is kept by taking those phrases out first.
CAUSE_OPEN = re.compile(r"\b(the )?(root )?cause (is|remains) (not (yet )?(known|established|confirmed)|"
                        r"under investigation|being investigated|still open)\b", re.I)
CAUSE_WORDS = re.compile(r"\b(caus(e|es|ed|ing)|because|due to|root[- ]cause|attributed|blame\w*|fault\w*|"
                         r"negligen\w*|contaminated by|came from|originat\w+|source of (the )?contamination)\b",
                         re.I)
# A sentence about the finding or the organism: a cause word beside one of these states why it was there.
CONTAMINATION_WORDS = re.compile(r"\b(contaminat\w*|listeria|monocytogenes|salmonella|organism\w*|positive\w*|"
                                 r"results?|findings?|detected|unsafe|sources?|origins?)\b", re.I)


def cause_stated(text):
    """The cause word found when a sentence holds a cause word AND a contamination word, else None.
    Limit: word lists per sentence; a cause in other words, or split across sentences, passes."""
    for sentence in re.split(r"[.;!?\n]+", CAUSE_OPEN.sub(" ", text)):
        found = CAUSE_WORDS.search(sentence)
        if found and CONTAMINATION_WORDS.search(sentence):
            return found.group(0)
    return None


# A customer or consumer reads no plant jargon: no machine or line id, no internal case id.
PLANT_ID, CASE_ID = rc.PLANT_ID, rc.CASE_ID
# What a customer or consumer is told was sampled follows the trigger's kind (rc.SAMPLE_WORDS, by code).
SAMPLE_WORDS = rc.SAMPLE_WORDS
# "Suspect", explained once in an authority draft that counts suspect lots (the lead's review of alarm C).
SUSPECT_MEANING = NT01["SUSPECT_MEANING"]      # NT-01 §3.4 (wave 5, task 5D: read from NT-01, not written here)

# The risk sentence of a public notice: FIXED words added by code after the consumer draft, chosen by the
# organism the laboratory result names; never written by the model. What a consumer press release holds
# ("reason; risk description; advice to consumers; contact person"): docs/research/recall-case-management.md
# line 149 (section 4.4); a recall when "a sensitive group is at risk": same file, line 126 (section 4.2).
# The WORDING of each row is standard wording, not sourced in docs/: to be confirmed by the owner.
RISK_SENTENCES = (
    {"organism": "Listeria monocytogenes",
     "match": re.compile(r"\b(?:Listeria|L\.)\s?monocytogenes\b", re.I),
     "sentence": NT01["RISK_LISTERIA_MONOCYTOGENES"],      # NT-01 §6.3
     "source": "docs/research/recall-case-management.md lines 126 and 149 (content); wording not sourced"},
)
CONSUMER_CONTACT = NT01["CONSUMER_CONTACT"]    # NT-01 §6.5


def _table():
    return "\n".join("- %s: %s. How: %s. When: %s." % (key, row["to"], row["channel"], row["when"])
                     for key, row in DESTINATIONS.items())


SYSTEM = """You draft the notices of a food-safety case at a dairy that slices and packs cheese, for its
quality director. You only DRAFT: nothing is sent, a person reads, signs and sends. You never change the
lot list and you never decide how far the dairy goes; a person decides that by signing the scope.

You write the WORDS; the rule supplies the LISTS. Under each of your drafts the page shows the rule's own
list (lots, pallets, quantities per customer) from the notice reading. So never retype a list: name at
most three lot codes, no pallet number and no quantity per delivery. You may quote a few figures (a count,
a product name, a barcode, a best-before date), each exactly as it stands in a tool answer you cite.

You read the records only through the tools of the 'twin' server. Every tool needs `run` and `as_of`
(use the values in the task; never pass `db`). Each tool answer is followed by the line
"This tool answer is evidence seq N": N is the number you cite as evidence.

How to read (the case id and the trigger sample are in the task):
1. twin_scope with brief="1" (run, as_of, trigger, brief): the trigger (sample, report, `kind`:
   swab_result for a swab of a machine or site, product_result for a sample of a finished pack; machine
   or lot, site, when taken, when recorded, result), `counts` (how many lots are affected, uncertain
   and suspect) and the groups of lots.
2. twin_results with sample = the trigger sample: the laboratory report of that sample. Its result text
   names what was found (the organism or hazard). Cite this answer in every draft that names it.
3. twin_decisions (run, as_of): the decisions of named persons. The signed scope that counts is the
   decision with action "sign_scope", target the case id and `in_force` true; there is at most one. It
   gives `step` (hold, withdrawal or recall), the person's name and role, `decided_at` and
   `scope_version` (when the signed list was calculated). Without such a decision there is no signed
   scope in force: no signature, or one whose `not_in_force_because` says why (for example the list of
   lots changed after the signature). Then write no customer and no consumer draft and say why in
   plain words in `not_drafted`. The same answer holds what persons decided for the case: holds
   confirmed ("confirm-hold"), stock blocked ("block"), a line or hall stopped ("stop"), a swab taken.
4. twin_proposals (run, as_of): the rule's open proposals of the case. A "confirm-hold" proposal for a
   lot means that lot is under the automatic own-stock hold, not yet confirmed by a person. Steps 3 and
   4 are what the dairy has already done; never say more than they show.
5. twin_notice with `lots` (comma separated, the affected, uncertain and suspect lots of the scope): per lot the
   product, barcode and best-before date; per customer its GLN, name and the lots it received; `totals`
   (customers, packs at customers, in our cold store, on our trucks).
6. Optional: twin_lab with days="3" for the sample's dispatch and the report's times; twin_customers for
   the customer master.

What to draft (each draft is one item of `drafts`):
- recipient "authority": always one.
  With no signed scope it is the FIRST NOTICE: that the dairy has reason to believe product may be
  unsafe; what was found (the organism as the report names it); the sample: what was sampled and
  where, when it was taken and when the result came; the products concerned so far (name, barcode);
  what the dairy has done so far (steps 3 and 4); that the scope and the list of lots follow as an
  update.
  With a signed scope cited it is the UPDATE, each figure from an answer it cites: the signed step and
  who signed it (name, role, time); what was found; the products (name, barcode); how many lots are
  affected, uncertain and suspect (the scope's `counts`, all three groups; a group at zero may be left
  out; explain "suspect" once: lots that share the finished product's history; the rule holds them;
  not yet confirmed); how many customers received them (the
  notice's `totals`) and the totals the rule calculated: packs at customers, in our cold store, on our
  trucks; what the dairy has done; that the detailed list is the rule's list shown below this draft.
  A machine id may follow in brackets in an authority draft only.
- recipient "customer": only after a scope signed with step "withdrawal" or "recall", one per customer of
  the notice reading that received lots, with its `customer_gln`. A signed "hold" keeps the stock inside
  the dairy: then no customer draft and no consumer draft, only the authority update. Say what was found
  (the organism) on the sample in the words the task gives for the trigger ("a routine hygiene swab of
  equipment at our plant" for a swab, "a routine laboratory test of a finished pack" for a pack sample),
  which products, what to
  do: block the product and hold it for return, and pass the notice on to its own customers; the list
  of its deliveries follows. One sentence asks the customer to follow the instructions that come with
  this notice and to answer as they ask: confirm receipt, report the quantities blocked and held by
  product and lot, and say whether any was sent on to other sites or customers.
- recipient "consumers": only when the signed step is "recall", one: the product, its barcode, the lot
  code, the best-before date, what was found (on the sample, in the words the task gives), and what to
  do (do not eat it; return it to the shop or discard it). The lots and dates are those of the list
  below; never call suspect lots "recalled" by your own words. Do not write the risk to health or a
  contact point: the Supervisor adds a fixed risk sentence for the organism, and a person adds the contact.

Rules:
- Name what was found exactly as the laboratory report in a cited answer names it (for example the
  organism's name in its result text). If no answer you cite names it, write "a positive laboratory
  result" and say in `not_drafted` that the organism could not be read.
- State what was found, never why. No cause, no blame: do not write "cause", "because", "due to",
  "came from"; you may write that the investigation continues.
- Words for the reader: in a customer or consumer draft no machine or line id (SL-3, LN-3), no plant
  jargon and no case id; never "swab" for a pack sample, nor "finished pack" for a swab. An authority
  draft describes the sample as the record does.
- When a draft gives counts of lots, it gives all three groups as the scope's `counts` give them
  (affected, uncertain, suspect); a group at zero may be left out.
- Write numbers as the records write them, without a thousands separator (37860, not 37,860).
- A draft is the text the recipient reads. Anything you could not read or verify is a note for the
  person, in `not_drafted`, never inside a draft ("please confirm before sending" is not for the
  authority). Do not write who it goes to or how it is sent: the Supervisor adds that for the sender.
- Name no contact person: the records hold none.
- Every draft cites evidence: `seq`, `tool`, `record_id` (exactly as it appears in that answer) and
  `shows`. A customer or consumer draft cites the twin_decisions answer that holds the signature and the
  twin_notice answer. A figure, date, barcode, lot code or GLN counts only when it is in an answer the
  same draft cites.
- `text` is plain language, at most 1400 characters; `subject` one line.

Destination rules (fixed, not yours to change; the Supervisor adds them for the sender after each draft):
""" + _table() + """

Your final message is ONLY a JSON object of this shape, with no text around it:
{"drafts": [{"recipient": "authority" or "customer" or "consumers", "customer_gln": "..." or null,
   "subject": "...", "text": "...",
   "evidence": [{"seq": 1, "tool": "twin_scope", "record_id": "...", "shows": "..."}]}],
 "not_drafted": ["one sentence: a draft you did not write and why"]}
"""

ANSWER_SCHEMA = {
    "type": "object",
    "required": ["drafts", "not_drafted"],
    "additionalProperties": False,
    "properties": {
        "drafts": {
            "type": "array",
            "maxItems": 20,
            "items": {
                "type": "object",
                "required": ["recipient", "customer_gln", "subject", "text", "evidence"],
                "additionalProperties": False,
                "properties": {
                    # The recipients are checked in to_findings, so a wrong word is a dropped draft.
                    "recipient": {"type": "string", "minLength": 1, "maxLength": 40},
                    "customer_gln": {"type": ["string", "null"]},
                    "subject": {"type": "string", "minLength": 1, "maxLength": 150},
                    "text": {"type": "string", "minLength": 1, "maxLength": 1500},
                    "evidence": {
                        "type": "array", "maxItems": 10,
                        "items": {
                            "type": "object",
                            "required": ["seq", "record_id", "shows"],
                            "additionalProperties": False,
                            "properties": {
                                "seq": {"type": "integer", "minimum": 1},
                                "tool": {"type": "string"},
                                "record_id": {"type": "string", "minLength": 1, "maxLength": 120},
                                "shows": {"type": "string", "minLength": 1, "maxLength": 300},
                            },
                        },
                    },
                },
            },
        },
        "not_drafted": {"type": "array", "maxItems": 6,
                        "items": {"type": "string", "minLength": 1, "maxLength": 200}},
    },
}


def build_prompt(run, as_of, case_id, trigger, scope=None):
    """The task for one case. ``scope``: the case's rule scope; only its trigger's kind is used (the words
    for the sample, rc.SAMPLE_WORDS)."""
    lines = ["Case %s in run %s. Story clock (as_of): %s. Trigger sample: %s." % (case_id, run, as_of, trigger),
             "Use run=%s and as_of=%s in every tool call; for twin_scope use trigger=%s and for twin_results "
             "sample=%s." % (run, as_of, trigger, trigger),
             rc.sample_words_line(rc.trigger_kind((scope or {}).get("trigger"))),
             "Only the scope signature of this case with in_force true counts.",
             "Draft the notices this case allows now and answer with the JSON object only."]
    return "\n".join(lines)


# ------------------------------------------------------------------------------------------ checks

def _data(call):
    try:
        return json.loads(call.get("answer") or "").get("data")
    except (ValueError, AttributeError):
        return None


def signatures(calls, case_id):
    """(the signatures of the case in force, every signature of the case) in the cited twin_decisions
    answers. The server decides in_force (recall_coordination.signatures_of)."""
    in_force, mine = [], []
    for call in calls:
        if call.get("tool") != "twin_decisions":
            continue
        data = _data(call)
        rows = data.get("decisions") if isinstance(data, dict) else data
        now, every = rc.signatures_of(rows if isinstance(rows, list) else [], case_id)
        in_force += now
        mine += every
    return in_force, mine


def notice_customers(calls):
    """customer_gln -> the notice's customer row, from twin_notice answers."""
    found = {}
    for call in calls:
        if call.get("tool") != "twin_notice":
            continue
        data = _data(call)
        for c in (data.get("customers") if isinstance(data, dict) else None) or ():
            if isinstance(c, dict) and c.get("customer_gln") and c.get("lots"):
                found.setdefault(str(c["customer_gln"]), c)
    return found


def trigger_kind(calls, prompt=""):
    """The trigger's kind from the run's twin_scope / twin_results answers, else from the task's line."""
    kind = rc.trigger_kind_in(calls)
    if kind is None:
        kind = next((k for k, words in SAMPLE_WORDS.items() if 'exactly as "%s"' % words in (prompt or "")), None)
    return kind


def suspect_lots(calls):
    """The suspect lots of the scope in twin_scope answers (brief: [{lot, why}]; full: [lot])."""
    found = set()
    for call in calls:
        data = _data(call) if call.get("tool") == "twin_scope" else None
        if isinstance(data, dict):
            group = (data.get("groups") or {}).get("suspect") if isinstance(data.get("groups"), dict) else None
            for x in (group if group is not None else data.get("suspect")) or ():
                found.add(x.get("lot") if isinstance(x, dict) else x)
    return found - {None}


def risk_sentence(cited, calls):
    """(the fixed risk sentence, the organism) for the organism the laboratory result names: the cited
    twin_results answers first, else those of the run. (None, organism or None) when no row fits."""
    for pool in ([c for c in cited if c.get("tool") == "twin_results"],
                 [c for c in calls if c.get("tool") == "twin_results"]):
        hay = "\n".join(c.get("answer") or "" for c in pool)
        if not hay:
            continue
        for row in RISK_SENTENCES:
            if row["match"].search(hay):
                return row["sentence"], row["organism"]
        named = sv.ORGANISM.search(hay)
        return None, named.group(0) if named else None
    return None, None


def _title(recipient, case_id, sign, customer=None):
    """The draft's title from NT-01's title wording of its kind (§3.1, §4.1, §5.1, §6.1), whose first words are the
    shared list (wording.TITLE_WORDS) that the server's rule reads to tell the kind (wave 5, tasks 5A and 5D)."""
    case = case_id or "not named"
    signed = (sign.get(rc.SIGN_FIELD_TIME), sign.get(SIGN_VERSION), sign[SIGN_STEP]) if sign else None
    if recipient == "authority":
        title = TITLES["authority_update"] % ((case,) + signed) if sign else TITLES["first_notice"] % case
        return sv.one_line(title)[:200]
    if sign and recipient == "customer":
        name = sv.one_line(customer.get("name") or "name not recorded")
        return sv.one_line(TITLES["customer_notices"] % ((name, customer["customer_gln"], case) + signed))[:200]
    if sign:
        return sv.one_line(TITLES["consumer_notice"] % ((case,) + signed))[:200]
    # A customer or consumer draft without a signature in force: no NT-01 title (none is made; kept as before)
    version = "no signed scope in force"
    if recipient == "customer":
        head = "notice to customer %s, GLN %s" % (sv.one_line(customer.get("name") or "name not recorded"),
                                                   customer["customer_gln"])
    else:
        head = "notice to consumers (public)"
    return sv.one_line("Draft: %s, case %s, %s" % (head, case_id or "not named", version))[:200]


def to_findings(parsed, subject, calls):
    """The Supervisor's checks of the agent's drafts. Returns (findings, refusals).

    ``subject``: {"case_id": ..., "prompt": ...} (the task), or None. A draft is dropped when:
    - its evidence does not hold (supervisor._evidence: the record id is in the cited answer);
    - the recipient is not authority, customer or consumers, or a second draft for the same recipient;
    - it is a customer or consumer draft and no cited twin_decisions answer holds the case's signature
      in force (in_force true, as the server marks it);
    - it is a consumer draft and the signed step is not "recall";
    - it is a customer draft and the signed step is not "withdrawal" or "recall" (a hold stays inside);
    - it is a customer draft whose GLN is not a customer with lots in a cited twin_notice answer;
    - a lot code, barcode, date, GLN or other number in it is in no answer it cites (supervisor.unsupported);
    - it retypes a list: more than MAX_LOT_CODES lot codes, or any pallet number;
    - it states a cause (CAUSE_WORDS; see its limit above); naming the organism found is not a cause;
    - it names an organism that no answer it cites names (supervisor.organisms_unsupported);
    - it is a customer or consumer draft that names a machine or line id (PLANT_ID) or the case id, or
      describes the sample against the trigger's kind ("swab" for a pack sample, "finished pack" for a
      swab: rc.sample_words_fault);
    - it gives counts of lots and leaves out a group the scope counts (rc.counts_fault);
    - it is a consumer draft that names a suspect lot code.
    Fixed words added by code: SUSPECT_MEANING in an authority draft that names suspect lots without it;
    the risk sentence (RISK_SENTENCES) after a consumer draft and CONSUMER_CONTACT for its sender; with no
    row for the organism, no sentence, a line for the sender and a refusal "missing text".
    Kept drafts are findings of kind "finding", `lots` empty, titled "Draft: ...". The text is the
    subject, the agent's words, then the lines for the sender ("For the sender:" To, How, When, the
    signature), from DESTINATIONS and the decision, never from the model.
    """
    subject = subject or {}
    case_id, known = subject.get("case_id"), subject.get("prompt") or ""
    calls_by_seq = {c["seq"]: c for c in calls}
    kind, suspects = trigger_kind(calls, known), suspect_lots(calls)
    findings, refused, seen = [], [], set()
    for position, d in enumerate(parsed.get("drafts") or [], 1):
        recipient = d.get("recipient")
        label = "draft %d (%s): %s" % (position, recipient, sv.one_line(d.get("subject", "")))

        def drop(reason):
            refused.append({"finding": label, "reason": "draft dropped: " + reason, "action": "finding dropped"})

        if recipient not in RECIPIENTS:
            drop("recipient %r is not authority, customer or consumers" % recipient)
            continue
        evidence, cited = sv._evidence(d.get("evidence") or [], calls_by_seq, label, refused)
        if not evidence:
            drop("no evidence from a tool call of this run")
            continue
        in_force, mine = signatures(cited, case_id)
        sign = in_force[0] if len({s.get("request_id") for s in in_force}) == 1 else None
        if sign is not None and sign.get(SIGN_STEP) not in STEPS:
            sign = None
        customer = None
        if recipient in ("customer", "consumers") and not sign:
            drop("a %s draft needs the signed scope in force (action %s, in_force true) in a twin_decisions "
                 "answer it cites: %s" % (recipient, SIGN_ACTION, rc.no_signature_reason(mine)))
            continue
        if recipient == "consumers" and sign[SIGN_STEP] != "recall":
            drop("a consumer notice only when the signed step is recall (signed: %s)" % sign[SIGN_STEP])
            continue
        if recipient == "customer" and sign[SIGN_STEP] not in CUSTOMER_STEPS:
            drop("a customer draft only when the signed step is withdrawal or recall (signed: %s; a hold keeps "
                 "the stock inside the dairy)" % sign[SIGN_STEP])
            continue
        if recipient == "customer":
            customer = notice_customers(cited).get(str(d.get("customer_gln") or ""))
            if customer is None:
                drop("customer GLN %s is not a customer with lots in a twin_notice answer it cites"
                     % d.get("customer_gln"))
                continue
        key = (recipient, customer["customer_gln"] if customer else None)
        if key in seen:
            drop("a second draft for the same recipient")
            continue
        words = [d["subject"], d["text"]]
        faults = sv.unsupported(words + [e["_shows"] for e in evidence], [], cited, known, "")
        lots = sorted(set(LOT_CODE.findall(" ".join(words))))
        if len(lots) > MAX_LOT_CODES:
            faults.append("it retypes a lot list (%d lot codes; the page joins the rule's list)" % len(lots))
        if PALLET_ID.search(" ".join(words)):
            faults.append("it names pallet numbers (the page joins the rule's list)")
        cause = cause_stated(" ".join(words))
        if cause:
            faults.append("it states a cause (%r)" % cause)
        faults += sv.organisms_unsupported(words, cited)
        counted = rc.counts_fault(" ".join(words), rc.scope_counts(None, cited) or rc.scope_counts(None, calls))
        if counted:
            faults.append(counted)
        if recipient in ("customer", "consumers"):
            jargon = sorted(set(PLANT_ID.findall(" ".join(words))))
            if jargon:
                faults.append("it names plant id(s) %s, which a %s does not know (say 'equipment at our "
                              "plant')" % (", ".join(jargon), recipient))
            if CASE_ID.search(" ".join(words)) or (case_id and case_id in " ".join(words)):
                faults.append("it names the internal case id (it stays in the title)")
            sample = rc.sample_words_fault(" ".join(words), kind)
            if sample:
                faults.append(sample)
        if recipient == "consumers" and set(lots) & suspects:
            faults.append("it names suspect lot(s) %s: a consumer notice refers to the list below and does not "
                          "recall suspect lots by its own words" % ", ".join(sorted(set(lots) & suspects)))
        if faults:
            drop("; ".join(faults) + " (it cites seq %s)" % [e["seq"] for e in evidence])
            continue
        seen.add(key)
        row = DESTINATIONS[recipient]
        to = row["to"]
        if recipient == "customer":
            to = "%s (GLN %s)" % (sv.one_line(customer.get("name") or "name not recorded"), customer["customer_gln"])
        sender = NT01["SENDER_LINE"] % (to, row["channel"], row["when"])      # NT-01 §2.2
        if recipient == "authority":
            alert = DESTINATIONS["eu_alert"]
            sender += "\nEU rapid alert: %s." % alert["channel"]
        if sign:
            sender += "\nScope signed by %s (%s) at %s." % (sign.get(SIGN_NAME), sign.get(SIGN_ROLE),
                                                           sign.get(SIGN_TIME))
        # Fixed words added by code after the agent's text: never cut, never the model's.
        fixed = ""
        if (recipient == "authority" and re.search(r"\bsuspect\b", d["text"], re.I)
                and "not yet confirmed" not in d["text"].lower()):
            fixed = "\n\n" + SUSPECT_MEANING
        if recipient == "consumers":
            sentence, organism = risk_sentence(cited, calls)
            if sentence:
                fixed = "\n\n" + sentence
            else:
                missing = ("no risk sentence for %s: a person must write it (the risk and what to do if the "
                           "product was eaten)" % (organism or "the organism, which could not be read"))
                sender += "\nRisk sentence missing: %s." % missing
                refused.append({"finding": label, "action": "missing text", "reason": missing})
            sender += "\n" + CONSUMER_CONTACT
        head = "Subject: %s\n\n" % sv.one_line(d["subject"])
        body = d["text"].strip()[:max(0, 2000 - len(head) - len(fixed) - len(sender) - 2)] + fixed
        findings.append({
            "kind": "finding",
            "title": _title(recipient, case_id, sign, customer),
            "text": (head + body + "\n\n" + sender)[:2000],
            "lots": [],
            "evidence": [{"seq": e["seq"], "record": e["record"]} for e in evidence][:30],
            "proposed_change": None})
    # `not_drafted` stays in the raw answer only: it is not a refusal of the check.
    return findings[:30], refused
