"""Make a fresh run with one lab e-mail taken in, on a twin server that is already running.

    python -B tests/twin/agents/g2_run.py --base http://127.0.0.1:8875 --run g2-A1 --sample S-26-1159

Prints the case and the rule's counts. It starts no server and calls no model.
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.request

AT = "2026-11-03T15:00"


def post(base, endpoint, body):
    req = urllib.request.Request(base + "/api/" + endpoint, data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.loads(r.read())["data"]
    except urllib.error.HTTPError as exc:
        raise SystemExit("POST %s answered %s: %s" % (endpoint, exc.code, exc.read().decode("utf-8", "replace")))


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--base", required=True)
    p.add_argument("--run", required=True)
    p.add_argument("--sample", default="S-26-1159")
    p.add_argument("--at", default=AT)
    a = p.parse_args(argv)
    t0 = time.monotonic()
    created = post(a.base, "runs", {"run": a.run, "as_of": a.at})
    t1 = time.monotonic()
    intake = post(a.base, "intake", {"run": a.run, "as_of": a.at, "email":
                                     "Sample: %s\nResult: detected\nReport: Synthetic lab report: "
                                     "Listeria monocytogenes detected." % a.sample})
    t2 = time.monotonic()
    cases = intake.get("cases") or []
    print("run %s created=%s in %.1f s; intake of %s: %s in %.1f s" % (
        a.run, created.get("created"), t1 - t0, a.sample, intake.get("classification"), t2 - t1))
    for c in cases:
        print("case %s counts %s" % (c.get("case_id"), json.dumps((c.get("scope") or {}).get("counts"))))
    return 0 if cases else 1


if __name__ == "__main__":
    sys.exit(main())
