"""Re-run the Supervisor's check on saved agent records (no model, no server; files are only read).

    python -B tests/twin/agents/_tools/recheck_saved_runs.py [folder ...] [--reasons]

Each record (JSON with agent_run.answer, tool_calls, prompt) under the folders (default agents/_out)
goes through supervisor.check_answer again with the code of this checkout. Prints per file: the
findings and refusals saved in the record, then the findings kept and refusals now. --reasons
also prints each refusal's reason.
"""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[4]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agents.twin_agents import supervisor as sv  # noqa: E402


def subject_of(ar):
    """What the Supervisor passed as the subject, rebuilt from the record where it can be."""
    agent = ar.get("agent")
    if agent == "regulatory-notification":
        return {"case_id": ar.get("case_id"), "prompt": ar.get("prompt") or ""}
    if agent == "chat":
        titles = [f.get("title") for f in ar.get("findings") or []]
        return {"question": titles[0] if titles else None, "known": ""}
    return None          # recall-coordination looks the case up in its twin_cases answer; quality-signal: no e-mail


def result_of(ar):
    """What check_answer is given, rebuilt from a saved record: with the second chance (wave 6, issue #15) when the
    record holds one, so that the turn is replayed with the agent's own second answer and the code of this checkout."""
    result = {"answer": ar.get("answer"), "tool_calls": ar.get("tool_calls") or [], "prompt": ar.get("prompt")}
    for row in ar.get("refused") or []:
        if isinstance(row, dict) and row.get("second_chance") in ("asked", "not asked"):
            result["_second"] = {k: row.get(k) for k in ("second_chance", "statements", "message", "answer", "why")}
            if row.get("answer_cut"):
                print("      (the record keeps only part of the second answer: %s)" % row["answer_cut"])
            break
    return result


def main(argv):
    show = "--reasons" in argv
    folders = [Path(a) for a in argv if not a.startswith("--")] or [ROOT / "agents" / "_out"]
    sv._register_case_agents()
    print("%-62s %-24s %6s %6s | %6s %6s" % ("file", "agent", "saved", "refus.", "kept", "refus."))
    for folder in folders:
        for path in sorted(folder.rglob("AR-*.json")):
            try:
                ar = json.loads(path.read_text(encoding="utf-8"))["agent_run"]
            except (ValueError, KeyError, OSError) as exc:
                print("%s: unreadable (%s)" % (path, exc))
                continue
            module = sv.AGENTS.get(ar.get("agent"))
            name = str(path.relative_to(folder.parent))
            saved = (len(ar.get("findings") or []), len(ar.get("refused") or []))
            if ar.get("agent") == "quality-signal":     # its check needs the e-mail, which the record lacks
                print("%-62s %-24s %6s %6s | skipped (the check needs the e-mail; quality_signal.to_findings "
                      "uses no Supervisor grounding)" % (name, ar.get("agent"), *saved))
                continue
            if module is None or ar.get("status") != "completed":
                print("%-62s %-24s %6s %6s | skipped (%s)" % (name, ar.get("agent"), *saved,
                                                              "unknown agent" if module is None else ar.get("status")))
                continue
            result = result_of(ar)
            try:
                status, findings, refusals, _ = sv.check_answer(module, result, subject_of(ar))
            except Exception as exc:        # noqa: BLE001 - one record must not stop the table
                print("%-62s %-24s %6s %6s | error %s: %s" % (name, ar.get("agent"), *saved, type(exc).__name__, exc))
                continue
            harness_refused = len([r for r in ar.get("refused") or [] if "finding" not in r and "lot" not in r
                                   and "second_chance" not in r])
            print("%-62s %-24s %6s %6s | %6s %6s   (%s; + %d refusals of the harness in the record)"
                  % (name, ar.get("agent"), *saved, len(findings), len(refusals), status, harness_refused))
            if show:
                for r in refusals:
                    print("      - %s: %s" % (str(r.get("finding") or r.get("lot") or "")[:60], r.get("reason")))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
