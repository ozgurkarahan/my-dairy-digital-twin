"""Read a report of asof_stable.py (JSON) and print its differences grouped, each counted once.

    python -B tests/twin/asof/asof_summary.py tests/_out/a1/asof-A-before.json
"""
from collections import Counter
import json
from pathlib import Path
import sys


def short(value, limit=170):
    text = json.dumps(value, sort_keys=True)
    return text if len(text) <= limit else text[:limit] + "..."


def main():
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    seen, findings = set(), []
    for f in data["reads"]:
        key = (f["clock"], f["read"], f["path"], f["kind"], short(f["before"], 10 ** 6), short(f["after"], 10 ** 6),
               f["source_record_id"], f["near"])
        if key not in seen:
            seen.add(key)
            findings.append(f)
    print("read differences: %d listed, %d counted once" % (len(data["reads"]), len(findings)))
    groups = Counter((f["action"], f["read"].split()[0], f["path"], f["kind"], str(f["source_table"])) for f in findings)
    for key, count in sorted(groups.items()):
        example = next(f for f in findings if (f["action"], f["read"].split()[0], f["path"], f["kind"], str(f["source_table"])) == key)
        print("%4d  %-22s %-13s %-34s %-17s %s" % (count, key[0], key[1], key[2], key[3], key[4]))
        print("        e.g. %s read at %s: %s -> %s" % (example["source_record_id"] or example["near"], example["clock"],
                                                         short(example["before"]), short(example["after"])))
    print("tracking rows: %d" % len(data["rows"]))
    groups = Counter((r["action"], r["table"], r["kind"], ",".join(r["columns"]), str(r["source_table"])) for r in data["rows"])
    for key, count in sorted(groups.items()):
        example = next(r for r in data["rows"] if (r["action"], r["table"], r["kind"], ",".join(r["columns"]), str(r["source_table"])) == key)
        print("%4d  %-22s %-13s %-12s %-40s %s" % (count, key[0], key[1], key[2], key[3], key[4]))
        columns = example["columns"] or sorted((example["before"] or example["after"]))
        print("        e.g. %s at %s: %s -> %s" % (
            example["source_record_id"], example["at"],
            short({c: (example["before"] or {}).get(c) for c in columns} if example["before"] else None, 400),
            short({c: (example["after"] or {}).get(c) for c in columns} if example["after"] else None, 400)))
    for action, clock, labels in data.get("same_minute", []):
        print("same minute, allowed: after %s the reads at %s changed: %s" % (action, clock, ", ".join(labels)))


if __name__ == "__main__":
    main()
