"""A stand-in for agents.twin_agents.supervisor, for tests/twin/agents/test_agent_jobs.py. No model.

It takes the Supervisor's arguments. The mode comes from the environment variable TWIN_STUB_MODE:
  post        post a small valid record (runner "stub") to --base, exit 0
  sleep:N     sleep N seconds, then post, exit 0
  fail:N      sleep N seconds, exit 2 without posting (not in the ledger)
  failrec     post a record with status "failed", exit 1 (failed, recorded)
  forever     sleep until killed
For a chain (agent "incident-run", one child a step), TWIN_STUB_MODE_<AGENT> (the agent's id in
capitals, "-" written "_", e.g. TWIN_STUB_MODE_LOT_SCOPING) gives that agent its own mode.
TWIN_STUB_AS_OF is the story time of the record (the run's cursor). The record's prompt is the
question file's content (chat), and its system names that file, so the test can check both.
Quality Signal with --message (the check of the laboratory mail, task 4A): the record's case_id is the
message id and its one finding carries a match whose verdict_quote and sample_quote are the e-mail's last
line (read from GET inbox, so the server finds it word for word). Issue #121: the server also checks that those
words say what the match says, so the e-mail's last line must name the proposed sample (its number, or its
equipment, lot or sampling date) and read as the verdict: tests/twin/agents/test_mail_check.py ends its e-mails
with "Swab of slicer 3 (SL-3): Listeria monocytogenes not detected." (S-26-1159 is a swab of SL-3). post (and sleep:N) posts "no match": the e-mail's state
becomes no_match. match:<sample_id>:<verdict> posts a proposal of that sample and verdict: state proposed.
Wave 5 (tests/twin/agents/test_planned_actions.py): TWIN_STUB_DRAFTS_<AGENT>, a JSON list of titles, makes the
posted record carry one finding (a draft) per title, each resting on one stub tool call.
TWIN_STUB_DRAFTS_<AGENT>_SIGNED, when set, replaces that list while the case has a signature in force (read from
GET decisions at --base): one server gives the first notice's titles before a signature and the later kinds after.
"""
import argparse
from datetime import datetime, timezone
import json
import os
import sys
import time
import urllib.parse
import urllib.request

MARKER = "STUB-CHILD-OUTPUT-7f3a"


def signed(args):
    """True when the case has a sign_scope decision in force at the stub's clock."""
    url = "%s/api/decisions?run=%s&as_of=%s" % (args.base, urllib.parse.quote(args.run),
                                                 urllib.parse.quote(os.environ["TWIN_STUB_AS_OF"]))
    with urllib.request.urlopen(url, timeout=60) as answer:
        rows = json.loads(answer.read())["data"]
    return any(d["action"] == "sign_scope" and d["target"] == args.case and d["in_force"] for d in rows)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base", required=True)
    p.add_argument("--run", required=True)
    p.add_argument("--agent", required=True)
    p.add_argument("--case")
    p.add_argument("--message")
    p.add_argument("--again", action="store_true")
    p.add_argument("--timeout")
    p.add_argument("--out")
    p.add_argument("--question-file")
    args = p.parse_args()
    print(MARKER, "argv", json.dumps(sys.argv[1:]), flush=True)
    print(MARKER, "stderr line", file=sys.stderr, flush=True)
    mode = os.environ.get("TWIN_STUB_MODE_" + args.agent.upper().replace("-", "_"),
                          os.environ.get("TWIN_STUB_MODE", "post"))
    name, _, number = mode.partition(":")
    if name == "forever":
        time.sleep(3600)
        return 0
    match = None
    if name == "match":                               # match:<sample_id>:<verdict>
        sample, _, verdict = number.partition(":")
        match, number = (sample, verdict), None
    if number:
        time.sleep(float(number))
    if name == "fail":
        return 2
    question = None
    if args.question_file:
        with open(args.question_file, encoding="utf-8", newline="") as f:
            question = f.read()
    record = {
        "agent_run_id": "AR-stub-%s-%d" % (args.agent, time.time_ns()), "agent": args.agent,
        "case_id": args.case, "status": "failed" if name == "failrec" else "completed", "runner": "stub", "provider": "none", "model": "stub",
        "system": "question file: %s" % args.question_file, "prompt": question or "stub prompt", "answer": "",
        "input_tokens": None, "output_tokens": None, "cost": None, "cost_note": "No model was called.",
        "wall_started": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "wall_seconds": 0.0,
        "tool_calls": [], "refused": [], "findings": []}
    var = "TWIN_STUB_DRAFTS_" + args.agent.upper().replace("-", "_")
    drafts = os.environ.get(var)
    if os.environ.get(var + "_SIGNED") and args.case and signed(args):
        drafts = os.environ[var + "_SIGNED"]
    if drafts and name != "failrec":                  # wave 5: drafts whose titles the test gives (JSON list)
        record["tool_calls"] = [{"seq": 1, "tool": "twin_notice", "args": {}, "answer": "stub reading"}]
        record["findings"] = [{"kind": "finding", "title": title, "text": "Stub draft text: %s" % title,
                               "lots": [], "evidence": [{"seq": 1, "record": "stub"}], "proposed_change": None}
                              for title in json.loads(drafts)]
    if args.agent == "quality-signal" and args.message:
        record["case_id"] = args.message
        if name != "failrec":                         # a failed run has no findings
            record.update(mail_findings(args, match))
    body = {"run": args.run, "as_of": os.environ["TWIN_STUB_AS_OF"], "agent_run": record}
    if os.environ.get("TWIN_STEP_TOKEN"):             # a chain's step: send its secret back, as the Supervisor does
        body["step_token"] = os.environ["TWIN_STEP_TOKEN"]
    body = json.dumps(body).encode()
    request = urllib.request.Request(args.base + "/api/agent-runs", data=body, method="POST",
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=60) as answer:
        print(MARKER, "posted", answer.status, answer.read().decode()[:200], flush=True)
    return 1 if name == "failrec" else 0


def mail_findings(args, match):
    """The smallest quality-signal record the server accepts for one e-mail: one tool call, one finding."""
    url = "%s/api/inbox?run=%s&as_of=%s" % (args.base, args.run, os.environ["TWIN_STUB_AS_OF"])
    with urllib.request.urlopen(url, timeout=60) as answer:
        mails = json.loads(answer.read())["data"]
    quote = next(m["email"] for m in mails if m["message_id"] == args.message).strip().splitlines()[-1]
    sample, verdict = match if match else (None, "not_detected")
    finding = {
        "kind": "proposal" if sample else "finding", "title": "E-mail %s" % args.message,
        "text": "stub", "lots": [], "evidence": [{"seq": 1, "record": "stub"}],
        "proposed_change": "Confirm the match." if sample else None,
        "match": {"message_id": args.message, "sample_id": sample, "verdict": verdict,
                  "sample_quote": quote if sample else None, "verdict_quote": quote, "confidence": "low",
                  "reason": "stub", "conflicts": [], "candidates": []}}
    return {"tool_calls": [{"seq": 1, "tool": "twin_samples", "args": {}, "answer": ""}], "findings": [finding]}


if __name__ == "__main__":
    sys.exit(main())
