"""The "status", "what waits for me" and "help" cards of the door.

Pure functions over the snapshot described in doors/docs/contract.md: standard
library only, no network, no clock, no randomness. Every number is copied from
the snapshot (group counts from the brief scope's `counts`, customers and packs
from the notice's `totals`); nothing is recalculated. Every statement is a
`cardbase.line` with the mark of who speaks. No button writes by itself: the
actions are `Action.Submit` asking for another reading, and (wave 4, only when the
door may write) "Approve" on a proposal to start the investigation, which asks for
a confirmation card; only that card's "Yes, approve" makes the door write.
"""
import re

from . import cardbase
from .cardbase import MARK_AGENT, MARK_PERSON, MARK_PROPOSED, MARK_RULE, line, text
from .cards_case import CUSTOMERS_SOURCE, state_mark

INTENTS = ("status", "waiting", "scope", "mail", "help")

AGENT_NAMES = {
    "lot-scoping": "Lot Scoping",
    "quality-signal": "Quality Signal",
    "root-cause": "Root Cause",
    "chat": "Chat",
    "regulatory-notification": "Regulatory Notification",
    "recall-coordination": "Recall Coordination",
}

# The rule's proposal actions in a quality manager's words (TWIN-API.md, stage 9).
ACTION_WORDS = {
    "block": "block stock of a lot",
    "confirm-hold": "confirm a hold",
    "stop": "stop a line",
    "swab": "take a follow-up swab",
    "lift-hold": "lift a hold",
    "release": "release a lot",
    "start-investigation": "start the investigation",
}
APPROVABLE = ("start-investigation",)     # wave 4: the proposals the door can approve
ACTION_ORDER = ("stop", "block", "confirm-hold", "swab", "lift-hold", "release")

STEP_WORDS = {
    "hold": "keep the stock on hold",
    "withdrawal": "withdrawal (customers block and return)",
    "recall": "recall (consumers are told too)",
}

MAIL_STATES = (
    # (state, words for n e-mails). Each line is a count of the inbox records by state, so it is
    # calculated by rule ("="), whoever the state is about.
    ("proposed", "with a match proposed by an agent, not yet confirmed by a person"),
    ("no_match", "where an agent found no waiting sample that fits"),
    ("waiting", "waiting, nothing proposed yet"),
    ("confirmed", "confirmed by a person"),
    ("corrected", "corrected by a person"),
)

NO_SIGNATURE = "No signature is recorded for this list: it waits for a person to sign it."

MAX_RUNS_SHOWN = 8
MAX_HOLDS_LISTED = 8

_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_ISO_MINUTE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::\d{2})?\b")


# ---------------------------------------------------------------- small helpers

def _d(x):
    return x if isinstance(x, dict) else {}


def _l(x):
    return x if isinstance(x, list) else []


def _story(value):
    """'2026-11-03T15:00' -> '3 Nov 15:00', as the page shows story times."""
    if not isinstance(value, str):
        return "an unknown time"
    m = _ISO_MINUTE.fullmatch(value.strip())
    if not m:
        return value
    month = int(m.group(2))
    if not 1 <= month <= 12:
        return value
    return "%d %s %s:%s" % (int(m.group(3)), _MONTHS[month - 1], m.group(4), m.group(5))


def _story_in(sentence):
    """The server's sentence with its ISO story times shown as the page shows them."""
    return _ISO_MINUTE.sub(lambda m: _story(m.group(0)), str(sentence))


def _n(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return "?"
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return "{:,}".format(value)


def _plural(count, one, many):
    return "%s %s" % (_n(count), one if count == 1 else many)


def _agent(name):
    return AGENT_NAMES.get(name, str(name or "an agent"))


def _button(title, intent):
    if intent not in INTENTS:
        raise ValueError("unknown intent")
    return {"type": "Action.Submit", "title": title, "data": {"door": intent}}


def _approve_button(title, intent, proposal_id):
    if intent not in ("approve", "approve_confirm"):
        raise ValueError("unknown intent")
    return {"type": "Action.Submit", "title": title, "data": {"door": intent, "proposal": str(proposal_id)}}


def _footer():
    return [
        text(cardbase.LEGEND, size="Small", isSubtle=True, spacing="Medium", separator=True),
        text(cardbase.SYNTHETIC, size="Small", isSubtle=True, spacing="None"),
    ]


def _header(title, snapshot, part=None):
    run = snapshot.get("run")
    cursor = snapshot.get("cursor")
    head = title if part is None else "%s (%d of %d)" % (title, part[0], part[1])
    where = "Run %s, clock %s (story time)" % (run or "not named", _story(cursor) if cursor else "not read")
    return [text(head, weight="Bolder", size="Medium"), text(where, isSubtle=True, spacing="None")]


def _pack(title, snapshot, sections, actions):
    """Sections (lists of blocks) packed into as few cards as stay under the limit.
    A section is never split unless it alone is too big; then block by block."""
    def build(blocks, part=None):
        return cardbase.card(_header(title, snapshot, part) + blocks + _footer(), actions)

    # Room for the "(n of m)" in the title and a little margin.
    limit = cardbase.MAX_CARD_BYTES - 64
    pieces = []
    for sec in sections:
        if cardbase.card_bytes(build(sec)) <= limit:
            pieces.append(sec)
        else:
            pieces.extend([b] for b in sec)
    groups, cur = [], []
    for sec in pieces:
        if cur and cardbase.card_bytes(build(cur + sec)) > limit:
            groups.append(cur)
            cur = []
        cur = cur + sec
    if cur or not groups:
        groups.append(cur)
    if len(groups) == 1:
        return [build(groups[0])]
    return [build(g, (i + 1, len(groups))) for i, g in enumerate(groups)]


def _cases(snapshot):
    return [c for c in _l(_d(snapshot.get("cases")).get("cases")) if isinstance(c, dict)]


def _inbox(snapshot):
    return [m for m in _l(snapshot.get("inbox")) if isinstance(m, dict)]


def _signatures(snapshot, case_id):
    rows = [r for r in _l(snapshot.get("decisions"))
            if isinstance(r, dict) and r.get("action") == "sign_scope" and r.get("target") == case_id]
    # Latest by decided_at, then the order written (sorted() is stable).
    return sorted(rows, key=lambda r: str(r.get("decided_at") or ""))


def _signature_line(row):
    who = str(row.get("name") or "someone")
    if row.get("role"):
        who += " (%s)" % row.get("role")
    step = STEP_WORDS.get(row.get("step"), str(row.get("step") or "no step given"))
    words = "Signed by %s at %s: %s, on the list of %s" % (
        who, _story(row.get("decided_at")), step, _story(row.get("scope_version")))
    signed = _d(row.get("lots_signed"))
    if signed:
        words += " (%s affected, %s uncertain, %s suspect at signing)" % (
            _n(signed.get("affected")), _n(signed.get("uncertain")), _n(signed.get("suspect")))
    if row.get("in_force") is True:
        words += ". In force."
    else:
        why = row.get("not_in_force_because")
        words += ". Not in force" + (": " + _story_in(why) if why else "") + "."
    return line(MARK_PERSON, words)


def _run_line(r):
    who = _agent(r.get("agent"))
    about = r.get("case_id")
    about = (" on e-mail %s" % about) if r.get("agent") == "quality-signal" and about else ""
    when = _story(r.get("recorded_at"))
    if r.get("status") == "completed":
        # The agent has answered: its findings are what it says, "~".
        found = len(_l(r.get("findings")))
        return line(MARK_AGENT, "%s%s: completed at %s, %s kept" % (
            who, about, when, _plural(found, "finding", "findings")))
    # A run that did not complete said nothing: its state is read from the records, "=".
    return line(MARK_RULE, "%s%s: %s at %s, no finding kept" % (
        who, about, str(r.get("status") or "state unknown"), when))


def _runs_lines(runs):
    out = []
    shown = runs[-MAX_RUNS_SHOWN:]
    if len(runs) > len(shown):
        out.append(line(MARK_RULE, "%s recorded; the latest %d:" % (
            _plural(len(runs), "agent run", "agent runs"), len(shown))))
    out.extend(_run_line(r) for r in shown)
    return out


# ---------------------------------------------------------------- status

def _holds_lines(snapshot, case):
    holds = [h for h in _l(case.get("holds")) if isinstance(h, dict)]
    if "holds" not in case:
        cid = case.get("case_id")
        holds = [h for h in _l(_d(snapshot.get("cases")).get("holds"))
                 if isinstance(h, dict) and h.get("case_id") == cid]
    if not holds:
        return [line(MARK_RULE, "No stock held for this case.")]
    groups = {}
    for h in holds:
        groups.setdefault((h.get("status") or "", h.get("confirmation") or ""), []).append(h)
    out = []
    for (status, confirmation), rows in groups.items():
        state = "On hold" if status == "hold" else "Stock %s" % (status or "of unknown state")
        if len(rows) <= MAX_HOLDS_LISTED:
            lots = ", ".join("%s (%s packs)" % (h.get("lot_id"), _n(h.get("packs"))) for h in rows)
            words = "%s: %s" % (state, lots)
        else:
            words = "%s: %s" % (state, _plural(len(rows), "lot", "lots"))
        if confirmation:
            words += "; " + confirmation
        out.append(line(MARK_RULE, words + "."))
    return out


def _packs_made_words(notice, totals):
    """'Packs made of these 24 lots: 417,140; 2 lots are still packing and not counted yet.'
    The lots not counted are the notice's `totals.lots_packing`, or, when that is not given,
    the notice's lots whose `packs_made` is null."""
    words = "Packs made of these %s: %s" % (_plural(totals.get("lots"), "lot", "lots"),
                                            _n(totals.get("packs_made")))
    lots = [x for x in _l(_d(notice).get("lots")) if isinstance(x, dict)]
    not_counted = sum(1 for x in lots if "packs_made" in x and x.get("packs_made") is None)
    packing = totals.get("lots_packing")
    if isinstance(packing, bool) or not isinstance(packing, int):
        packing = not_counted
    if packing:
        words += "; %s still packing and not counted yet" % (
            "1 lot is" if packing == 1 else "%s lots are" % _n(packing))
    if not_counted > packing:
        words += "; %s with no count in the records" % _plural(not_counted - packing, "more lot", "more lots")
    return words + "."


def _notice_lines(notice, say_source=True):
    totals = _d(_d(notice).get("totals"))
    if not totals:
        return [line(MARK_RULE, "Customers and packs: the notice was not read for this case.")]
    out = [line(MARK_RULE, "At customers: %s packs at %s." % (
        _n(totals.get("packs_at_customers")), _plural(totals.get("customers"), "customer", "customers")))]
    out.append(line(MARK_RULE, "On our trucks: %s packs on %s. In our cold store: %s packs." % (
        _n(totals.get("packs_on_trucks")), _plural(totals.get("trucks_on_road"), "truck", "trucks"),
        _n(totals.get("packs_in_cold_store")))))
    out.append(line(MARK_RULE, _packs_made_words(notice, totals)))
    diff = totals.get("difference")
    if isinstance(diff, (int, float)) and not isinstance(diff, bool) and diff != 0:
        out.append(line(MARK_RULE, "The records do not add up: a difference of %s packs." % _n(diff)))
    if say_source:
        out.append(line(MARK_RULE, CUSTOMERS_SOURCE))
    return out


def _case_section(snapshot, case, say_source=True):
    cid = case.get("case_id")
    blocks = [text("Case %s: sample %s, opened %s" % (
        cid, case.get("sample_id") or "not named", _story(case.get("opened_at"))),
        weight="Bolder", spacing="Medium", separator=True)]
    brief = _d(_d(snapshot.get("scope_brief")).get(cid))
    counts = _d(brief.get("counts"))
    if counts:
        blocks.append(line(MARK_RULE, "Lots by the rule: %s affected, %s uncertain, %s suspect (list of %s)." % (
            _n(counts.get("affected")), _n(counts.get("uncertain")), _n(counts.get("suspect")),
            _story(case.get("snapshot_at") or brief.get("as_of")))))
    else:
        blocks.append(line(MARK_RULE, "Lots by the rule: the scope was not read for this case."))
    blocks.extend(_holds_lines(snapshot, case))
    blocks.extend(_notice_lines(_d(snapshot.get("notice")).get(cid), say_source))
    sigs = _signatures(snapshot, cid)
    in_force = [r for r in sigs if r.get("in_force") is True]
    if sigs:
        blocks.append(_signature_line(in_force[-1] if in_force else sigs[-1]))
    else:
        blocks.append(line(MARK_RULE, NO_SIGNATURE))
    runs = [r for r in _l(snapshot.get("agent_runs")) if isinstance(r, dict) and r.get("case_id") == cid]
    blocks.extend(_runs_lines(runs) if runs else [line(MARK_RULE, "No agent run is recorded for this case.")])
    return blocks


def _job_lines(snapshot):
    # The server's record of the agent job: read, so "=" (no agent has said anything here).
    jobd = _d(snapshot.get("job"))
    job = _d(jobd.get("job"))
    if job.get("state") == "running":
        about = (" on %s" % job.get("case_id")) if job.get("case_id") else ""
        return [line(MARK_RULE, "Running now: %s%s, %s s so far." % (
            _agent(job.get("agent")), about, _n(job.get("seconds"))))]
    out = []
    if job.get("state") == "ended" and job.get("ok") is False:
        out.append(line(MARK_RULE, "Last agent job, %s: %s" % (
            _agent(job.get("agent")), job.get("reason") or "it failed.")))
    if jobd.get("busy") is True:
        out.append(line(MARK_RULE, "An agent is running on another run of this server."))
    return out


def _inbox_lines(mails):
    out = []
    by_state = {}
    for m in mails:
        by_state[m.get("state")] = by_state.get(m.get("state"), 0) + 1
    out.append(line(MARK_RULE, "E-mails in the inbox: %s." % _n(len(mails))))
    known = set()
    for state, words in MAIL_STATES:
        known.add(state)
        if by_state.get(state):
            out.append(line(MARK_RULE, "%s %s." % (_plural(by_state[state], "e-mail", "e-mails"), words)))
    other = sum(n for s, n in by_state.items() if s not in known)
    if other:
        out.append(line(MARK_RULE, "%s in another state." % _plural(other, "e-mail", "e-mails")))
    positives = sum(1 for m in mails if _d(m.get("unconfirmed_positive")))
    if positives:
        out.append(line(MARK_RULE, "%s read by an agent, not yet confirmed by a person." % (
            _plural(positives, "positive result", "positive results"))))
    return out


def status_cards(snapshot):
    """'status': where the run stands, per open case, agents, the inbox."""
    snapshot = _d(snapshot)
    cases = _cases(snapshot)
    mails = _inbox(snapshot)
    sections = []
    if not cases and not mails:
        sections.append([line(MARK_RULE, "No case is open and no e-mail is in the inbox.")])
    else:
        if not cases:
            sections.append([line(MARK_RULE, "No case is open.")])
        said = False    # where the customers come from is said once, on the first case that shows them
        for case in cases:
            sections.append(_case_section(snapshot, case, say_source=not said))
            said = said or bool(_d(_d(_d(snapshot.get("notice")).get(case.get("case_id"))).get("totals")))
    tail = []
    case_ids = {c.get("case_id") for c in cases}
    other_runs = [r for r in _l(snapshot.get("agent_runs"))
                  if isinstance(r, dict) and r.get("case_id") not in case_ids]
    if other_runs:
        tail.append(text("Agent runs", weight="Bolder", spacing="Medium", separator=True))
        tail.extend(_runs_lines(other_runs))
    job = _job_lines(snapshot)
    if job:
        tail.extend(job)
    if mails:
        tail.append(text("Laboratory e-mails", weight="Bolder", spacing="Medium", separator=True))
        tail.extend(_inbox_lines(mails))
    if tail:
        sections.append(tail)
    actions = []
    if cases:
        actions.append(_button("Show the scope", "scope"))
    if mails:
        actions.append(_button("Show the e-mail", "mail"))
    actions.append(_button("What waits for me", "waiting"))
    return _pack("Status", snapshot, sections, actions)


# ---------------------------------------------------------------- what waits for me

def _mail_section(m):
    blocks = [text("Laboratory e-mail %s, received %s" % (
        m.get("message_id") or "without id", _story(m.get("received_at"))),
        weight="Bolder", spacing="Medium", separator=True)]
    proposal = _d(m.get("proposal"))
    if m.get("state_text"):
        # The server's words for the e-mail's state: they state an agent's sample and verdict ("~"),
        # a person's decision ("!") or that nothing is proposed yet ("="), so the mark is who speaks.
        blocks.append(line(state_mark(m.get("state")), _story_in(m.get("state_text"))))
    elif proposal:
        # The agent's proposal itself: "~".
        blocks.append(line(MARK_AGENT, "Match proposed by %s: sample %s, %s; not yet confirmed by a person" % (
            proposal.get("by") or "an agent", proposal.get("sample_id"), proposal.get("verdict"))))
    positive = _d(m.get("unconfirmed_positive"))
    if positive.get("text"):
        # The server's "not yet confirmed by a person" sentence: "=".
        blocks.append(line(MARK_RULE, _story_in(positive.get("text")), weight="Bolder"))
    return blocks


def _proposal_lines(proposals):
    """'27 proposals of the rule wait for a person: 2 stop a line; 22 block ...'. The total is the
    number of proposals in the list; every proposal is counted under exactly one action (one with
    no action under "another action"), so the counts add up to the total."""
    total = len(proposals)
    counts = {}
    for p in proposals:
        a = str(p.get("action") or "another action")
        counts[a] = counts.get(a, 0) + 1
    if sum(counts.values()) != total:     # cannot happen: one count per proposal above
        raise ValueError("proposal counts do not add up")
    order = [a for a in ACTION_ORDER if a in counts] + sorted(a for a in counts if a not in ACTION_ORDER)
    parts = ["%s %s" % (_n(counts[a]), ACTION_WORDS.get(a, a)) for a in order]
    return [line(MARK_PROPOSED, "%s of the rule wait for a person: %s." % (
        _plural(total, "proposal", "proposals"), "; ".join(parts)))]


def waiting_cards(snapshot, can_approve=False):
    """'what waits for me': what needs a person now. can_approve (real mode with the door token only): an
    "Approve" button for each open proposal to start an investigation."""
    snapshot = _d(snapshot)
    cases = _cases(snapshot)
    mails = _inbox(snapshot)
    proposals = [p for p in _l(snapshot.get("proposals")) if isinstance(p, dict)]
    sections = []

    pending = [m for m in mails if not m.get("decision") and m.get("state") in ("proposed", "no_match")]
    # A positive not yet confirmed comes first.
    pending.sort(key=lambda m: 0 if _d(m.get("unconfirmed_positive")) else 1)
    for m in pending:
        sections.append(_mail_section(m))
    untouched = [m for m in mails if not m.get("decision") and m.get("state") == "waiting"]
    if untouched:
        sections.append([line(MARK_RULE, "%s waiting, nothing proposed yet." % (
            _plural(len(untouched), "laboratory e-mail", "laboratory e-mails")))])

    case_ids = []
    for case in cases:
        cid = case.get("case_id")
        case_ids.append(cid)
        blocks = [text("Case %s: sample %s" % (cid, case.get("sample_id") or "not named"),
                       weight="Bolder", spacing="Medium", separator=True)]
        sigs = _signatures(snapshot, cid)
        if any(r.get("in_force") is True for r in sigs):
            blocks.append(_signature_line([r for r in sigs if r.get("in_force") is True][-1]))
        elif sigs:
            # That none is in force is read from the records, "=" (no person is named on this line).
            blocks.append(line(MARK_RULE, "No signature in force; the latest is not in force%s." % (
                ": " + _story_in(sigs[-1].get("not_in_force_because"))
                if sigs[-1].get("not_in_force_because") else "")))
        else:
            blocks.append(line(MARK_RULE, NO_SIGNATURE))
        mine = [p for p in proposals if p.get("case_id") == cid]
        if mine:
            blocks.extend(_proposal_lines(mine))
        else:
            blocks.append(line(MARK_RULE, "No proposal of the rule waits for this case."))
        sections.append(blocks)
    orphans = [p for p in proposals if p.get("case_id") not in case_ids]
    if orphans:
        sections.append([text("Other proposals", weight="Bolder", spacing="Medium", separator=True)]
                        + _proposal_lines(orphans))

    if not sections:
        if not cases and not mails:
            sections.append([line(MARK_RULE, "Nothing waits for you: no case is open and no e-mail is in the inbox.")])
        else:
            sections.append([line(MARK_RULE, "Nothing waits for you now.")])
    actions = []
    if pending or untouched:
        actions.append(_button("Show the e-mail", "mail"))
    if cases:
        actions.append(_button("Show the scope", "scope"))
    actions.append(_button("Status", "status"))
    if can_approve:
        for p in proposals:
            if p.get("action") in APPROVABLE and isinstance(p.get("proposal_id"), str):
                actions.insert(0, _approve_button("Approve: start the investigation of %s" % (
                    p.get("target") or p.get("case_id")), "approve", p["proposal_id"]))
    return _pack("What waits for you", snapshot, sections, actions)


# ---------------------------------------------------------------- approve (wave 4)

def _lot_counts(snapshot, case_id):
    counts = _d(_d(_d(snapshot.get("scope_brief")).get(case_id)).get("counts"))
    nums = [counts.get(g) for g in ("affected", "uncertain", "suspect")]
    if any(isinstance(n, bool) or not isinstance(n, int) for n in nums):
        return None, counts
    return sum(nums), counts


def approve_ask_card(snapshot, proposal):
    """The confirmation asked before any write: what is approved, for how many lots, at which clock."""
    snapshot, proposal = _d(snapshot), _d(proposal)
    case_id = proposal.get("target") or proposal.get("case_id")
    total, counts = _lot_counts(snapshot, case_id)
    lots = ("%s (%s affected, %s uncertain, %s suspect by the rule)" % (
        _plural(total, "lot", "lots"), _n(counts.get("affected")), _n(counts.get("uncertain")),
        _n(counts.get("suspect"))) if total is not None else "the lots of the case (the scope was not read)")
    words = ACTION_WORDS.get(proposal.get("action"), str(proposal.get("action")))
    body = _header("Approve", snapshot) + [
        line(MARK_PROPOSED, "Proposed by the rule: %s." % _story_in(proposal.get("reason") or words)),
        text("You approve: %s of case %s, for %s?" % (words, case_id, lots), weight="Bolder", spacing="Medium"),
        text("Only \"Yes, approve\" writes. It records one decision in the twin, in your name, through Teams, "
             "as QA manager. Nothing is sent, no agent is started, the lot list does not change.", isSubtle=True),
    ] + _footer()
    return cardbase.card(body, [_approve_button("Yes, approve", "approve_confirm", proposal.get("proposal_id")),
                                _button("Cancel", "waiting")])


def approve_done_card(decision, run=None, cursor=None):
    """What the twin recorded, read back from the decisions read (who, as what, when, through which door)."""
    d = _d(decision)
    words = ACTION_WORDS.get(d.get("action"), str(d.get("action")))
    who = "%s (%s)" % (d.get("name") or "someone", d.get("role") or "no role")
    door = ("through Teams, signed in as %s" % d.get("signed_in_as") if d.get("channel") == "teams"
            else "through %s" % (d.get("channel") or "the page"))
    body = _header("Recorded by the twin", {"run": run, "cursor": cursor}) + [
        line(MARK_PERSON, "Decided by %s at %s: %s of %s, %s." % (
            who, _story(d.get("decided_at")), words, d.get("target"), door)),
        text("Request %s." % d.get("request_id"), isSubtle=True, size="Small"),
    ] + _footer()
    return cardbase.card(body, [_button("What waits for me", "waiting"), _button("Status", "status")])


# ---------------------------------------------------------------- help

def help_card():
    """The closed list of commands. Nothing on this card reads or writes the twin."""
    commands = (
        ("status", "where the run stands: cases, lots, stock held, customers, agents, e-mails"),
        ("what waits for me", "what needs a person: e-mails to confirm, scopes to sign, proposals"),
        ("scope", "every lot of the open case, by group, with its customers"),
        ("mail (or inbox)", "the laboratory e-mails and the match an agent proposed"),
        ("paste a laboratory e-mail", "shown back to you; nothing is written, nothing is sent to an agent"),
        ("help", "this list"),
    )
    body = [text("What you can ask", weight="Bolder", size="Medium")]
    for cmd, what in commands:
        body.append(text("%s: %s" % (cmd, what)))
    body.append(text("This door only reads. Nothing you type here confirms, signs or sends anything. "
                     "Times on the cards are story times: the twin's clock, not today's.", isSubtle=True))
    body.extend(_footer())
    return cardbase.card(body, [_button("Status", "status"), _button("What waits for me", "waiting")])
