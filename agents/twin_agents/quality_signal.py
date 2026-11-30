"""The Quality Signal agent: its instructions, its task for one e-mail, the shape of its answer
and the Supervisor's checks of that answer.

Its job (docs/decision-twin-agents.md, section 2, and the owner's choice 2 in
docs/decision-twin-agents-runtime.md): read one laboratory e-mail of the run's inbox and PROPOSE
which waiting sample it is about and what the result is. It registers nothing. A person confirms
or corrects the proposal (POST /api/actions, action confirm_match); only then is there a result.
"""
import json
from pathlib import Path
import re
import sys

AGENT = "quality-signal"

# Door (a) readings this agent is shown: the e-mails, the waiting samples, and two narrow reads to
# check one sample or one lot. Nothing else is needed to match an e-mail.
TOOLS = ("twin_inbox", "twin_samples", "twin_results", "twin_lot_status")

VERDICTS = ("detected", "not_detected", "presumptive")
SAMPLE_ID = re.compile(r"S-\d{2}-\d{4,}")

SYSTEM = """You read one e-mail from an outside laboratory for the quality team of a dairy.
Your job: say which of the dairy's WAITING samples the e-mail is about, and what result it reports.
You only propose. A person confirms or corrects your proposal before anything is registered.

You read the records only through the tools of the 'twin' server. Every tool needs `run` and `as_of`
(use the values in the task; never pass `db`). Each tool answer is followed by the line
"This tool answer is evidence seq N".

How to work:
1. Call twin_samples once (run, as_of). It lists every sample still waiting for a result: sample_id,
   sample_type (environmental swab or product), equipment (for example SL-3 is slicer 3, GR-5 is
   grater 5, LN-4 is line 4, HALL-A is hall A), site (blade, infeed belt, outfeed chute, drum, frame,
   drain), zone, lot_id, t_taken (when it was taken) and programme.
2. Match the e-mail to ONE waiting sample:
   - If the e-mail gives the dairy's sample number and that sample is waiting, that is the match;
     still compare what else the e-mail says (site, lot, sampling date and time) with the record
     and list every difference in `conflicts`.
   - If it gives no sample number, match on what it does give: machine or place and site, lot,
     product or swab, sampling date and time. Propose a sample only if exactly one waiting sample
     fits everything the e-mail states. The laboratory's own report number is not the dairy's
     sample number.
   - If no waiting sample fits, or several fit equally, answer "no match": sample_id null, and in
     `candidates` the nearest waiting samples with why each does not fit. Never guess. A sampling
     date or time that differs from the record is a reason not to match, not a detail to overlook.
3. Read the result the e-mail reports, as one of:
   - "detected": Listeria monocytogenes found (detected, positive, confirmed);
   - "not_detected": not found (not detected, negative, absent);
   - "presumptive": a first screen is positive and the confirmation is still to come.
4. Optional, only when it helps: twin_results with `sample` for one sample, twin_lot_status with
   `lot` for one lot, twin_inbox to read the e-mail again with its time of arrival.

Rules:
- State only what the e-mail and the tool answers show. Never invent a value.
- `sample_quote` is the exact words of the e-mail your match rests on, copied letter for letter
  (one passage, not stitched together). `verdict_quote` is the exact words that state the result.
  Both are checked against the e-mail; a quote that is not in it makes your answer void.
- Your quotes must also say what your match says, or your answer is void:
  - If the e-mail gives one or more of the dairy's sample numbers (S-26-0000), propose only one of them (or "no
    match"), and quote the words that hold it.
  - If it gives none, `sample_quote` must hold the proposed sample's machine or place (its code such as GR-5 or its
    name such as grater 5), its lot, or its sampling date. A site alone (blade, drum) is not enough.
  - `verdict_quote` must hold the result words themselves: "detected", "positive" or "presumptive" for a positive
    or presumptive result; "not detected", "negative" or "absent" for not detected.
- `conflicts` lists every statement of the e-mail that disagrees with the record of the proposed
  sample (a date or time that does not fit, a site the sample was not taken at, another lot). Empty
  when there is none.
- `confidence`: "high" when the sample number and everything else agree, or when everything the
  e-mail states fits exactly one sample; "medium" when it fits one sample but with a conflict or
  with little to go on; "low" otherwise.
- `reason`: one to three plain sentences for a quality manager. Write dates and times as in the
  records (YYYY-MM-DDTHH:MM) when you compare them.
- `evidence_seq` is the evidence number of your twin_samples call.

Your final message is ONLY a JSON object of this shape, with no text around it:
{"message_id": "...", "sample_id": "S-26-0000" or null, "sample_quote": "..." or null,
 "verdict": "detected" or "not_detected" or "presumptive", "verdict_quote": "...",
 "confidence": "high" or "medium" or "low", "reason": "...", "conflicts": ["..."],
 "candidates": [{"sample_id": "S-26-0000", "why_not": "..."}], "evidence_seq": 1}
"""

ANSWER_SCHEMA = {
    "type": "object",
    "required": ["message_id", "sample_id", "sample_quote", "verdict", "verdict_quote", "confidence",
                 "reason", "conflicts", "candidates", "evidence_seq"],
    "additionalProperties": False,
    "properties": {
        "message_id": {"type": "string", "minLength": 1, "maxLength": 60},
        "sample_id": {"type": ["string", "null"]},
        "sample_quote": {"type": ["string", "null"]},
        # The three verdicts are checked by the Supervisor, not here, so that a fourth word is
        # counted as a dropped finding and not as an unreadable answer.
        "verdict": {"type": "string", "minLength": 1, "maxLength": 40},
        "verdict_quote": {"type": "string", "minLength": 1, "maxLength": 500},
        "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
        "reason": {"type": "string", "minLength": 1, "maxLength": 1000},
        "conflicts": {"type": "array", "maxItems": 10, "items": {"type": "string", "minLength": 1, "maxLength": 500}},
        "candidates": {
            "type": "array", "maxItems": 10,
            "items": {"type": "object", "required": ["sample_id", "why_not"], "additionalProperties": False,
                      "properties": {"sample_id": {"type": "string", "minLength": 1},
                                     "why_not": {"type": "string", "minLength": 1, "maxLength": 500}}},
        },
        "evidence_seq": {"type": "integer", "minimum": 1},
    },
}


def build_prompt(run, as_of, message):
    """The task for one e-mail of the inbox (an item of GET /api/inbox)."""
    return "\n".join([
        "E-mail %s in the inbox of run %s, received at %s. Story clock (as_of): %s."
        % (message["message_id"], run, message["received_at"], as_of),
        "Use run=%s and as_of=%s in every tool call." % (run, as_of),
        "The e-mail, exactly as received, between the two lines of dashes:",
        "-----",
        message["email"],
        "-----",
        "Propose the waiting sample it is about and the result it reports. Answer with the JSON object only.",
    ])


def _server():
    """The twin server's module, for its match rules (one copy; the harness imports it the same way). The server
    never imports this module, so there is no import cycle."""
    folder = str(Path(__file__).resolve().parents[2] / "backend" / "twin")
    if folder not in sys.path:
        sys.path.append(folder)
    import twin_server
    return twin_server


def quoted(quote, email):
    """The quoted words are in the e-mail, letter for letter. Only line breaks and runs of spaces
    count as one space, because an e-mail wraps its lines. (The server applies the same test.)"""
    words = " ".join(str(quote or "").split())
    return bool(words) and words in " ".join(email.split())


def waiting_samples(tool_calls):
    """sample_id -> (seq, the sample's record) for every sample a twin_samples answer of this run
    listed as waiting. Answers that cannot be read list nothing."""
    found = {}
    for call in tool_calls:
        if call.get("tool") != "twin_samples":
            continue
        try:
            data = json.loads(call.get("answer") or "").get("data")
        except (ValueError, AttributeError):
            continue
        for sample in data if isinstance(data, list) else ():
            if isinstance(sample, dict) and isinstance(sample.get("sample_id"), str) \
                    and not sample.get("result_recorded"):
                found.setdefault(sample["sample_id"], (call["seq"], sample))
    return found


def _describe(sample):
    parts = [sample.get("sample_type"), sample.get("equipment"), sample.get("site"),
             ("lot " + sample["lot_id"]) if sample.get("lot_id") else None,
             ("taken " + sample["t_taken"]) if sample.get("t_taken") else None]
    return ", ".join(str(p) for p in parts if p)


def one_line(text):
    return " ".join(str(text).split())


def to_findings(answer, message, tool_calls):
    """The Supervisor's checks of one answer. Returns (findings, refusals).

    The finding is dropped, and the refusal counted in the record, when:
    1. the proposed sample is not one a twin_samples answer of this run listed as waiting;
    2. a quoted passage is not literally in the e-mail;
    3. the verdict is not detected, not_detected or presumptive;
    4. (issue #121) the match is not tied to the e-mail's words: twin_server._match_tie_problems, the same rules the
       server applies when the record is posted. (a) When the e-mail gives sample numbers, the proposed sample is one
       of them. (b) When it gives none, sample_quote holds a value of the proposed sample's record (equipment code or
       name, lot, sampling date). (c) verdict_quote reads positive for detected or presumptive, and holds a negative
       wording without reading positive for not_detected; (c) applies to "no match" too.
    A dropped finding leaves a completed run with no finding: the mail check counts it as a failed reading of the
    e-mail (twin_server._mail_failures), which stays waiting, then becomes unreadable for a person.
    Otherwise one finding comes back: kind "proposal" with the match (proposed by an agent), or kind
    "finding" for "no match". Its evidence is built here from the tool answer, not taken from the agent.
    """
    title = "E-mail %s" % message["message_id"]
    refused = []
    if answer["message_id"] != message["message_id"]:
        refused.append({"finding": title, "reason": "the answer is about %r, not this e-mail" % answer["message_id"]})
    verdict = answer["verdict"]
    if verdict not in VERDICTS:
        refused.append({"finding": title, "reason": "verdict %r is not detected, not_detected or presumptive" % verdict})
    if not quoted(answer["verdict_quote"], message["email"]):
        refused.append({"finding": title, "quote": answer["verdict_quote"],
                        "reason": "the words quoted for the verdict are not in the e-mail"})
    waiting = waiting_samples(tool_calls)
    sample_id = answer["sample_id"]
    seqs = [c["seq"] for c in tool_calls if c.get("tool") == "twin_samples"]
    if not seqs:
        refused.append({"finding": title, "reason": "the agent did not read the waiting samples (twin_samples)"})
    if sample_id is not None:
        if sample_id not in waiting:
            refused.append({"finding": title, "sample": sample_id,
                            "reason": "the proposed sample is not listed as waiting in a twin_samples answer of this run"})
        if not quoted(answer["sample_quote"], message["email"]):
            refused.append({"finding": title, "quote": answer["sample_quote"],
                            "reason": "the words quoted for the sample are not in the e-mail"})
    if not refused:
        # Issue #121: the quoted words must also say what the match says (the server's own rules, one copy).
        sample = waiting[sample_id][1] if sample_id is not None else None
        for reason in _server()._match_tie_problems(answer, message["email"], sample):
            refused.append({"finding": title, "sample": sample_id, "reason": reason})
    if refused:
        return [], [dict(r, action="finding dropped") for r in refused]
    candidates = []
    for item in answer["candidates"]:
        if item["sample_id"] in waiting and item["sample_id"] != sample_id:
            candidates.append({"sample_id": item["sample_id"], "why_not": one_line(item["why_not"])})
        else:
            refused.append({"finding": title, "candidate": item["sample_id"],
                            "reason": "candidate left out: not a waiting sample of this run, or the proposed one"})
    match = {"message_id": message["message_id"], "sample_id": sample_id, "verdict": verdict,
             "sample_quote": answer["sample_quote"] if sample_id is not None else None,
             "verdict_quote": answer["verdict_quote"], "confidence": answer["confidence"],
             "reason": answer["reason"], "conflicts": [one_line(c) for c in answer["conflicts"]],
             "candidates": candidates}
    words = {"detected": "detected", "not_detected": "not detected", "presumptive": "presumptive positive"}[verdict]
    if sample_id is not None:
        seq, sample = waiting[sample_id]
        finding = {
            "kind": "proposal",
            "title": "E-mail %s is about sample %s: %s" % (message["message_id"], sample_id, words),
            "text": answer["reason"], "lots": [sample["lot_id"]] if sample.get("lot_id") else [],
            "evidence": [{"seq": seq, "record": "%s is waiting for its result: %s" % (sample_id, _describe(sample))}],
            "proposed_change": "Register the result of sample %s as %s, once a person has confirmed the match."
                               % (sample_id, words),
            "match": match}
    else:
        finding = {
            "kind": "finding",
            "title": "E-mail %s fits no waiting sample (it reports: %s)" % (message["message_id"], words),
            "text": answer["reason"], "lots": [],
            "evidence": [{"seq": seqs[0], "record": "%d samples are waiting; none fits the e-mail" % len(waiting)}],
            "proposed_change": None, "match": match}
    return [finding], refused
