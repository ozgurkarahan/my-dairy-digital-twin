"""Read the recall case from Dynamics 365 in exactly the shape of the mock reader (deck/sim/query_records.py):

    cases(as_of)                 == query_records.qms.cases(as_of)
    decisions(case, as_of)       == query_records.qms.decisions(case, as_of)
    notices(case, as_of)         == query_records.qms.notices(case, as_of)
    replies(case, as_of)         == query_records.qms.replies(case, as_of)

Read only: this module only sends GET requests. It fetches the whole case (about 60 rows, one paged GET per
table) and applies in Python the mock's "as of" rule (query_records._visible): a row is visible when its
t_recorded <= as_of and no row of the same table recorded at or before as_of supersedes it. Dynamics'
created-on is never used. The fetched rows are kept 60 seconds, so one agent question does not refetch.

The client comes from use_client(), or is made on first use from DYNAMICS_URL.
"""
import json
import os
import re
import sys
import time

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from backend.dynamics import spec  # noqa: E402

TTL = 60.0
_ASOF_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$")
_state = {"client": None, "rows": None, "at": 0.0}


def use_client(client):
    """Read through this DataverseClient (tests pass one with a fake HTTP layer). Clears the cache."""
    _state.update(client=client, rows=None, at=0.0)


def clear_cache():
    _state.update(rows=None, at=0.0)


def _client():
    if _state["client"] is None:
        from backend.dynamics.client import DataverseClient
        _state["client"] = DataverseClient()
    return _state["client"]


def _check_asof(as_of):
    if not isinstance(as_of, str) or not _ASOF_RE.match(as_of):
        raise ValueError("as_of is required, ISO text YYYY-MM-DDTHH:MM (got %r)" % (as_of,))
    return as_of


def _mock_row(t, r):
    """A Dataverse row back into the mock's qms_ row (mock column names), plus the record id."""
    m = {mock_col: r.get(logical) for mock_col, logical, _k in t["columns"] if not mock_col.startswith("_")}
    if t["standard"]:
        m[t["id_cols"][0]] = r.get(t["key"])
        m["_id"] = r.get(t["key"])
    else:
        m["_id"] = r.get(spec.RECORD_COL)
        if len(t["id_cols"]) == 1:
            m[t["id_cols"][0]] = m["_id"]
    return m


def _rows():
    """Every row of the case tables, as mock rows by table name (cached TTL seconds)."""
    if _state["rows"] is not None and time.time() - _state["at"] < TTL:
        return _state["rows"]
    c = _client()
    out = {}
    for name in spec.CASE_TABLES:
        t = spec.BY_NAME[name]
        cols = [t["key"]] + [lg for mc, lg, _k in t["columns"]]
        rows = c.get_all(c.entity_set(t["entity"]), {"$select": ",".join(dict.fromkeys(cols)),
                                                     "$filter": "%s ne null" % t["key"]})
        out[name] = [_mock_row(t, r) for r in rows]
    _state.update(rows=out, at=time.time())
    return out


def _visible(name, as_of):
    """THE as-of rule of the mock, per table; ordered like the mock (t_event, t_recorded, then id)."""
    t = spec.BY_NAME[name]
    rows = _rows()[name]
    sup = {r.get("supersedes") for r in rows if r.get("supersedes") and r["t_recorded"] <= as_of}
    vis = [r for r in rows if r["t_recorded"] <= as_of and r["_id"] not in sup]
    vis.sort(key=lambda r: (r[t["t_event"]], r["t_recorded"], r["_id"]))
    return vis


def _common(name, r):
    t = spec.BY_NAME[name]
    return {"source": spec.SOURCE, "source_table": t["mock"], "source_record_id": r["_id"],
            "t_event": r[t["t_event"]], "t_recorded": r["t_recorded"]}


def _lst(s):
    return json.loads(s) if s else []


def cases(as_of):
    """Recall cases with their status over time and the latest status (as qms.cases)."""
    _check_asof(as_of)
    events = [("case", r) for r in _visible("case", as_of)] + [("status", r) for r in _visible("status", as_of)]
    events.sort(key=lambda e: (e[1][spec.BY_NAME[e[0]]["t_event"]], e[1]["t_recorded"]))
    out = {}
    for name, r in events:
        c = out.setdefault(r["case_id"], {"case_id": r["case_id"], "title": None, "hazard": None, "hall": None,
                                          "trigger": None, "t_opened": None, "statuses": [], "status": None})
        if name == "case":
            c.update(title=r["title"], hazard=r["hazard"], hall=r["hall"], trigger=r["trigger_ref"], t_opened=r["t_opened"],
                     opened_by=r["opened_by_role"], record=_common("case", r))
        else:
            c["statuses"].append({"status": r["status"], "seq": r["seq"], "t": r["t_effective"], "by": r["by_role"],
                                  **_common("status", r)})
    for c in out.values():
        c["statuses"].sort(key=lambda s: s["seq"])
        c["status"] = c["statuses"][-1]["status"] if c["statuses"] else None
    return sorted(out.values(), key=lambda c: c["case_id"])


def decisions(case, as_of):
    """Signed decisions of a case (or of all cases), each with its lots (as qms.decisions)."""
    _check_asof(as_of)
    dec = {r["decision_id"]: r for r in _rows()["decision"]}
    lots = {}
    for r in _visible("lot", as_of):
        d = dec[r["decision_id"]]
        lots.setdefault(r["decision_id"], []).append({
            "lot_id": r["lot_id"], "action": r["action"], "decision_id": r["decision_id"], "decision_type": d["decision_type"],
            "version": d["version"], "t_signed": d["t_signed"], "signed_by": d["signed_by_role"], "basis": r["basis_ref"],
            "basis_more": _lst(r["basis_more"]), "basis_note": r["basis_note"], **_common("lot", r)})
    out = []
    for r in _visible("decision", as_of):
        if case and r["case_id"] != case:
            continue
        out.append({"decision_id": r["decision_id"], "case_id": r["case_id"], "decision_type": r["decision_type"],
                    "version": r["version"], "signed_by": r["signed_by_role"], "t_signed": r["t_signed"],
                    "supersedes": r["supersedes"], "note": r["note"], "evidence_refs": _lst(r["evidence_refs"]),
                    "lots": sorted(lots.get(r["decision_id"], []), key=lambda x: x["lot_id"]), **_common("decision", r)})
    out.sort(key=lambda x: (x["t_signed"], x["decision_id"]))
    return out


def notices(case, as_of):
    """Notices sent: to the food authority, each customer (with its delivery lines) and the public (as qms.notices)."""
    _check_asof(as_of)
    keys = ("delivery_id", "line_no", "lot_id", "packs", "pallets", "t_goods_issue")
    out = []
    for r in _visible("notice", as_of):
        if case and r["case_id"] != case:
            continue
        lines = _lst(r["lines"]) if r["recipient_type"] == "customer" else []
        out.append({"notice_id": r["notice_id"], "case_id": r["case_id"], "decision_id": r["decision_id"],
                    "recipient_type": r["recipient_type"], "recipient_gln": r["recipient_gln"],
                    "recipient_name": r["recipient_name"], "channel": r["channel"], "address": r["address"],
                    "version": r["version"], "previous_notice": r["previous_notice"], "t_sent": r["t_sent"],
                    "document": r["document_ref"], "text": r["text"], "lots": _lst(r["lots"]),
                    "lines": [dict(zip(keys, (x["delivery_id"], x["delivery_line_no"], x["lot_id"], x["packs"], x["pallets"],
                                              x["t_goods_issue"]))) for x in lines],
                    **_common("notice", r)})
    out.sort(key=lambda x: (x["t_sent"], x["notice_id"]))
    return out


def replies(case, as_of):
    """Replies received: acknowledgements and stock reports per line of the notice (as qms.replies)."""
    _check_asof(as_of)
    keys = ("delivery_id", "line_no", "lot_id", "packs_on_hand")
    out = []
    for r in _visible("reply", as_of):
        if case and r["case_id"] != case:
            continue
        lines = _lst(r["lines"]) if r["reply_type"] == "stock_report" else []
        out.append({"reply_id": r["reply_id"], "case_id": r["case_id"], "notice_id": r["notice_id"], "from_gln": r["from_gln"],
                    "reply_type": r["reply_type"], "channel": r["channel"], "t_received": r["t_received"], "text": r["text"],
                    "lines": [dict(zip(keys, (x["delivery_id"], x["delivery_line_no"], x["lot_id"], x["packs_on_hand"])))
                              for x in lines],
                    **_common("reply", r)})
    out.sort(key=lambda x: (x["t_received"], x["reply_id"]))
    return out
