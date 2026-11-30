"""Load the alarm A recall case of the mock quality system into Dynamics 365 (upsert by alternate key).

    python -B backend/dynamics/load_case.py              load (DYNAMICS_URL set; schema.py run first)
    python -B backend/dynamics/load_case.py --dry-run    print the payloads in order, send nothing
    python -B backend/dynamics/load_case.py --counts     read the row counts back from Dynamics

Reads the qms_ rows of records.sqlite read only. Order: the "Recall" subject (found by title, created if
missing), the accounts (the dairy, the food authority, the four customers), the case (customer: the dairy;
subject: Recall; it stays Active, it is never resolved), its statuses, decisions, decision lots, notices
(with their lines as JSON) and replies (with their lines as JSON). Every write is a PATCH on the row's
alternate key, so a second run updates the same rows and creates none.

Mock ids with a character Dataverse refuses in a key used in a URL get a safe key (spec.safe_key, reversible)
and keep the original id in rcl_recordid, which the reader returns.
"""
import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from backend.dynamics import spec  # noqa: E402
from backend.dynamics.client import DataverseClient, DataverseError, entity_id_from  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DB = ROOT / "deck" / "data" / "records" / "records.sqlite"


def say(*a):
    print(*a, flush=True)


def read_mock(db=DB):
    """The qms_ rows of the case, as lists of dicts, with the notice and reply lines folded in as JSON text
    (ordered by line number) and the notice's lots (distinct, in line order) as the mock's sync makes them."""
    conn = sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        q = lambda sql: [dict(r) for r in conn.execute(sql)]
        out = {"case": q("SELECT * FROM qms_cases ORDER BY case_id"),
               "status": q("SELECT * FROM qms_case_status ORDER BY status_id"),
               "decision": q("SELECT * FROM qms_decisions ORDER BY decision_id"),
               "lot": q("SELECT * FROM qms_decision_lots ORDER BY decision_id, lot_id"),
               "notice": q("SELECT * FROM qms_notices ORDER BY notice_id"),
               "reply": q("SELECT * FROM qms_replies ORDER BY reply_id")}
        nl, rl = {}, {}
        for r in q("SELECT * FROM qms_notice_lines ORDER BY notice_id, line_no"):
            nl.setdefault(r.pop("notice_id"), []).append(r)
        for r in q("SELECT * FROM qms_reply_lines ORDER BY reply_id, line_no"):
            rl.setdefault(r.pop("reply_id"), []).append(r)
    finally:
        conn.close()
    for n in out["notice"]:
        lines = nl.get(n["notice_id"], [])
        lots = []
        for x in lines:
            if x["lot_id"] not in lots:
                lots.append(x["lot_id"])
        n["lots"] = json.dumps(lots)
        n["lines"] = json.dumps(lines)
        n["recipient_party"] = {"customer": n["recipient_gln"], "authority": spec.AUTHORITY}.get(n["recipient_type"])
    for r in out["reply"]:
        r["lines"] = json.dumps(rl.get(r["reply_id"], []))
    out["counts"] = {"notice_lines": sum(map(len, nl.values())), "reply_lines": sum(map(len, rl.values()))}
    return out


def parties(mock):
    """(party id, name) of every account: the dairy, the food authority and each customer, names from the notices."""
    out = [spec.DAIRY]
    seen = {spec.DAIRY[0]}
    for n in mock["notice"]:
        pid = n["recipient_party"]
        if pid and pid not in seen:
            seen.add(pid)
            out.append((pid, n["recipient_name"]))
    return out


def row_name(table, row):
    """The readable primary name of a custom-table row."""
    n = table["name"]
    if n == "status":
        return "%s %s" % (row["status_id"], row["status"])
    if n == "decision":
        return "%s %s v%s" % (row["decision_id"], row["decision_type"], row["version"])
    if n == "lot":
        return "%s %s %s" % (row["decision_id"], row["lot_id"], row["action"])
    if n == "notice":
        return "%s to %s" % (row["notice_id"], row["recipient_name"])
    return "%s %s" % (row["reply_id"], row["reply_type"])


def check_ids(mock):
    """Refuse a mock id that would not fit the key column; report which ids get a safe key."""
    changed = []
    for name in spec.CASE_TABLES:
        t = spec.BY_NAME[name]
        for r in mock[name]:
            rid = spec.record_id(t, r)
            key = spec.safe_key(rid)
            if len(key) > spec.KEY_MAX:
                raise ValueError("%s id too long for its key: %r" % (name, rid))
            if key != rid:
                if t["standard"]:
                    raise ValueError("%s id %r needs a safe key but the table has no record id column" % (name, rid))
                changed.append((rid, key))
    return changed


class Binder:
    """Builds @odata.bind values from alternate keys: '/<entity set>(<key>=<safe id>)'."""

    def __init__(self, client):
        self.c = client

    def to(self, target_name, mock_id):
        t = spec.BY_NAME[target_name]
        return "/" + self.c.key_path(self.c.entity_set(t["entity"]), t["key"], spec.safe_key(mock_id))


def body_of(table, row, binder):
    """The PATCH body of one mock row: every spec column (the key is in the URL, not the body), lookups by bind."""
    body = {}
    for mock_col, logical, kind in table["columns"]:
        if mock_col == "_record_id":
            value = spec.record_id(table, row)
        else:
            value = row[mock_col]
        if kind in ("text", "std") and value is not None and len(str(value)) > spec.TEXT_MAX:
            raise ValueError("%s.%s longer than %d characters" % (table["entity"], logical, spec.TEXT_MAX))
        body[logical] = value
    if not table["standard"]:
        body[spec.NAME_COL] = row_name(table, row)
    for nav, target, col, _rel in table["lookups"]:
        if row.get(col):
            body[nav + "@odata.bind"] = binder.to(target, row[col])
    return body


def plan(mock, client, subject_ref="/subjects(<the Recall subject>)"):
    """The writes in order: list of (entity set, key column, key value, body)."""
    b = Binder(client)
    out = []
    party = spec.BY_NAME["party"]
    for pid, name in parties(mock):
        out.append((client.entity_set(party["entity"]), party["key"], pid, {"name": name}))
    for name in spec.CASE_TABLES:
        t = spec.BY_NAME[name]
        es = client.entity_set(t["entity"])
        for r in mock[name]:
            body = body_of(t, r, b)
            if name == "case":
                body[spec.CASE_CUSTOMER_NAV + "@odata.bind"] = b.to("party", spec.DAIRY[0])
                body[spec.CASE_SUBJECT_NAV + "@odata.bind"] = subject_ref
            out.append((es, t["key"], spec.safe_key(spec.record_id(t, r)), body))
    return out


def ensure_subject(client):
    """The id of the 'Recall' subject: found by title, created when missing."""
    rows = client.get("subjects", {"$filter": "title eq '%s'" % spec.SUBJECT_TITLE, "$select": "subjectid"}).get("value", [])
    if rows:
        return rows[0]["subjectid"]
    say("subject %s: create" % spec.SUBJECT_TITLE)
    _s, h, _d = client.post("subjects", {"title": spec.SUBJECT_TITLE})
    sid = entity_id_from(h)
    if not sid:
        sid = client.get("subjects", {"$filter": "title eq '%s'" % spec.SUBJECT_TITLE,
                                      "$select": "subjectid"})["value"][0]["subjectid"]
    return sid


def load(client, db=DB, dry_run=False):
    """Load the case. With dry_run, print the payload order and send nothing. Returns the plan."""
    mock = read_mock(db)
    for rid, key in check_ids(mock):
        say("safe key: %s -> %s (original kept in %s)" % (rid, key, spec.RECORD_COL))
    if dry_run:
        steps = plan(mock, client)
        say("GET subjects?$filter=title eq '%s'  (POST subjects when missing)" % spec.SUBJECT_TITLE)
        for es, key, value, body in steps:
            say("PATCH %s" % client.key_path(es, key, value))
            say("      " + json.dumps(body)[:300])
        say("%d upserts planned" % len(steps))
        return steps
    steps = plan(mock, client, "/subjects(%s)" % ensure_subject(client))
    for es, key, value, body in steps:
        client.upsert(es, key, value, body)
    per = {}
    for es, _k, _v, _b in steps:
        per[es] = per.get(es, 0) + 1
    say("upserted: " + ", ".join("%s %d" % kv for kv in per.items()))
    say("notice lines %d, reply lines %d (as JSON on their notice and reply)" %
        (mock["counts"]["notice_lines"], mock["counts"]["reply_lines"]))
    return steps


def counts(client):
    """Row counts of the trial in Dynamics, read back: case, status, decision, lot, notice, reply, and the
    notice and reply lines held as JSON. Expected for alarm A: 1, 3, 3, 40, 7, 7, 164, 94."""
    out = {}
    lines = {"notice": 0, "reply": 0}
    for name in spec.CASE_TABLES:
        t = spec.BY_NAME[name]
        sel = t["key"] + (",rcl_lines" if name in lines else "")
        rows = client.get_all(client.entity_set(t["entity"]), {"$select": sel, "$filter": "%s ne null" % t["key"]})
        out[name] = len(rows)
        if name in lines:
            out[name + "_lines"] = sum(len(json.loads(r.get("rcl_lines") or "[]")) for r in rows)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--url", help="environment URL (default: DYNAMICS_URL)")
    ap.add_argument("--db", default=str(DB), help="records database (default: alarm A)")
    ap.add_argument("--dry-run", action="store_true", help="print the payloads in order, send nothing")
    ap.add_argument("--counts", action="store_true", help="read the counts back from Dynamics")
    a = ap.parse_args(argv)
    if a.dry_run:
        # no network: entity set names from the spec, no token
        client = DataverseClient(a.url or "https://dry-run.invalid", http=_no_http, token_provider=lambda: "")
        client._sets.update({t["entity"]: t["set"] for t in spec.TABLES})
        load(client, a.db, dry_run=True)
        return 0
    client = DataverseClient(a.url)
    try:
        if not a.counts:
            load(client, a.db)
        say("counts in Dynamics:", json.dumps(counts(client)))
    except DataverseError as e:
        say("FAILED:", e)
        return 1
    return 0


def _no_http(method, url, headers, body):
    raise RuntimeError("dry run: no request may be sent (%s %s)" % (method, url))


if __name__ == "__main__":
    sys.exit(main())
