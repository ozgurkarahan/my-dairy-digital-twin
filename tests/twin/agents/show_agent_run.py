"""Print what one saved agent run says, for the notes (no model, no server).

    python -B tests/twin/agents/show_agent_run.py tests/_out/g2/records/g2-A1/AR-root-cause-CASE-S-26-1159-1.json [--raw]

For a Root-Cause run it also says at which rank the hypothesis citing the clean given by --clean stands.
--recheck runs the Supervisor's check of today on the saved raw answer and tool answers (no model).
"""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))      # the repository, for agents.twin_agents


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("file")
    p.add_argument("--clean", default="2026-10-31/SL-3/daily_full")
    p.add_argument("--raw", action="store_true", help="also print the agent's raw answer")
    p.add_argument("--recheck", action="store_true", help="check the saved raw answer again with today's Supervisor")
    a = p.parse_args(argv)
    ar = json.loads(Path(a.file).read_text(encoding="utf-8"))["agent_run"]
    if a.recheck:
        from agents.twin_agents import supervisor
        status, findings, refused, _ = supervisor.check_answer(supervisor.AGENTS[ar["agent"]], ar)
        ar = dict(ar, status=status + " (rechecked)", findings=findings,
                  refused=[r for r in ar["refused"] if "finding" not in r] + refused)
    print("%s | %s | %s | %s tool calls | tokens %s in, %s out | %s s" % (
        ar["agent_run_id"], ar["status"], ar["model"], len(ar["tool_calls"]), ar["input_tokens"],
        ar["output_tokens"], ar["wall_seconds"]))
    for c in ar["tool_calls"]:
        args = {k: v for k, v in c["args"].items() if k not in ("run", "as_of")}
        print("  seq %d %s %s -> %d characters" % (c["seq"], c["tool"], json.dumps(args), len(c["answer"])))
    rank = None
    for n, f in enumerate(ar["findings"], 1):
        if rank is None and any(e["record"].startswith(a.clean) for e in f["evidence"]) and f["title"].startswith("Likely"):
            rank = n
        print("\nF%d %s" % (n, f["title"]))
        print("   " + f["text"].replace("\n", "\n   "))
        for e in f["evidence"]:
            print("   - seq %d: %s" % (e["seq"], e["record"]))
    print("\nThe clean %s is cited by the hypothesis at rank: %s" % (a.clean, rank or "none"))
    print("Refused or dropped: %d" % len(ar["refused"]))
    for r in ar["refused"]:
        print("  - " + json.dumps(r, ensure_ascii=False)[:600])
    if a.raw:
        print("\nRaw answer:\n" + ar["answer"])


if __name__ == "__main__":
    sys.exit(main())
