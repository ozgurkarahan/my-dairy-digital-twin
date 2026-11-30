"""MCP door (a) reads proposals and decisions of a run; no write tool exists.

Run after browser_checks.py, against its run. Uses the stage-6 stdlib client.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/twin
import _support  # noqa: E402

STAGE = _support.out("browser9")   # the MCP server's stderr log
sys.path.insert(0, str(_support.stage("stage-6")))
import mcp_client  # noqa: E402

mcp_client.LOGS = STAGE
import twin_server as api  # noqa: E402

RUN = sys.argv[1] if len(sys.argv) > 1 else "stage9-browser"
failed = 0


def check(name, ok, detail=""):
    global failed
    failed += not ok
    print(("PASS " if ok else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))


client = mcp_client.Client(log="mcp-actions-stderr.log")
try:
    tools = {t["name"] for t in client.request("tools/list")["tools"]}
    check("twin_proposals and twin_decisions are listed", {"twin_proposals", "twin_decisions"} <= tools)
    writes = {t for t in tools if any(w in t for w in ("action", "confirm", "intake", "advance", "release", "stop", "block"))}
    check("no write or action tool is listed", not writes, sorted(writes))
    for name, endpoint in (("twin_proposals", "proposals"), ("twin_decisions", "decisions")):
        for at in ("2026-11-03T14:59", "2026-11-03T15:00", "2026-11-04T06:00"):
            error, answer = client.call(name, run=RUN, as_of=at)
            direct = api.answer(endpoint, {"run": RUN, "as_of": at})
            check(name + " at " + at + " equals the API answer", not error and answer == direct,
                  len(answer.get("data", [])))
    error, answer = client.call("twin_decisions", run=RUN, as_of="2026-11-03T15:00")
    check("the person's stop decision is readable with name, role and source record",
          [(d["action"], d["target"], d["name"], d["source_table"]) for d in answer["data"]] ==
          [("stop", "LN-3", "Alex Example", "mes_production_holds")], answer["data"])
    error, answer = client.call("twin_proposals", db="twin", as_of="2026-11-03T15:00")
    check("proposals without a run are refused", error, answer.get("error"))
finally:
    client.close()
print("MCP ACTION READS:", "all passed" if not failed else str(failed) + " failed")
sys.exit(1 if failed else 0)
