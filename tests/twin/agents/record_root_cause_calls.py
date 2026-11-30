"""Record the tool answers the Root-Cause unit tests feed to the Supervisor (no model is called).

    python -B tests/twin/agents/record_root_cause_calls.py --base http://127.0.0.1:8875 --run <run>

The run must hold alarm A (sample S-26-1159 taken in at 2026-11-03T15:00; see make_alarm_run.py).
Writes tests/twin/agents/root_cause_calls.json: four readings exactly as the API answers them, which
is what the agents' door hands to an agent. Run it again only after the history is rebuilt.
"""
import argparse
import json
from pathlib import Path
import urllib.parse
import urllib.request

AT = "2026-11-03T15:00"
OUT = Path(__file__).resolve().parent / "root_cause_calls.json"
READS = [
    ("twin_scope", "scope", {"trigger": "S-26-1159", "brief": "1"}),
    ("twin_cleans", "cleans", {"equipment": "SL-3", "from": "2026-10-28T00:00", "to": "2026-11-01T10:30"}),
    ("twin_alarms", "alarms", {}),
    ("twin_events", "events", {"subject": "SL-3", "from": "2026-10-31T00:00", "to": "2026-11-01T12:00"}),
]


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--base", required=True)
    p.add_argument("--run", required=True)
    a = p.parse_args(argv)
    calls = []
    for seq, (tool, read, own) in enumerate(READS, 1):
        args = {"run": a.run, "as_of": AT, **own}
        with urllib.request.urlopen(a.base + "/api/" + read + "?" + urllib.parse.urlencode(args), timeout=300) as r:
            calls.append({"seq": seq, "tool": tool, "args": args, "answer": r.read().decode("utf-8")})
        print("%d %s %d characters" % (seq, tool, len(calls[-1]["answer"])))
    OUT.write_text(json.dumps(calls, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
