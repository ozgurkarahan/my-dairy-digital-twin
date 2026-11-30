"""The one declarative spec of the Dynamics trial: tables, columns, keys and lookups.

schema.py creates what is listed here, load_case.py writes it, case_source.py reads it. No other
file names a Dataverse column.

Kinds of column:
    key    the table's one text alternate key (String, 100), its value is safe_key(record id)
    text   single line of text (String, 200): ids, roles, labels, and every mock time as ISO text
    int    whole number (Integer)
    memo   multiple lines of text (Memo, 1048576): free text and JSON lists
    std    a standard column of a standard table (not created by schema.py)

Every mock time (t_recorded, t_signed, t_sent, ...) and `supersedes` is stored as plain text exactly
as in the mock, so the reader applies the mock's own "as of" rule. Dynamics' created-on is never used.

Entity set names of the custom tables are what Dataverse is expected to generate; the client asks
the metadata for the real name (DataverseClient.entity_set), so a different plural does no harm.
"""

PUBLISHER = {"uniquename": "recallcase", "friendlyname": "Recall case (trial)", "customizationprefix": "rcl",
             "customizationoptionvalueprefix": 27110,
             "description": "Publisher of the recall case trial (synthetic data only)."}
SOLUTION = {"uniquename": "RecallCase", "friendlyname": "Recall case", "version": "1.0.0.0",
            "description": "Recall case trial: the alarm A case of the mock quality system. Synthetic data."}

SOURCE = "Quality system"          # the mock's `source` label of every qms row (a constant of the reader)
SUBJECT_TITLE = "Recall"           # the case subject, found by title (subject has no alternate key)
DAIRY = ("DAIRY", "The dairy (synthetic)")       # the case's customer: the dairy itself
AUTHORITY = "AUTHORITY"            # party id of the food authority

RECORD_COL = "rcl_recordid"        # the original mock record id, on every custom table
NAME_COL = "rcl_name"              # the primary name column of every custom table

# Characters Dataverse refuses in an alternate key value used in a URL (GET, PATCH upsert), from Microsoft
# Learn ("Work with alternate keys" and "Define alternate keys to reference rows"), plus "~", the escape.
REFUSED = set('/<>*%&:\\?+#~')


def safe_key(value):
    """The alternate key value of a mock id: every refused character c becomes ~XX (XX its hex code).
    Reversible (unsafe_key) and the identity for ids without such characters. Examples:
    'QC-26-0001/1' -> 'QC-26-0001~2F1'; 'QD-26-0001|L263073A' stays as it is ('|' is accepted)."""
    return "".join("~%02X" % ord(c) if c in REFUSED else c for c in value)


def unsafe_key(value):
    """The original mock id of a safe key (the inverse of safe_key)."""
    out, i = [], 0
    while i < len(value):
        if value[i] == "~":
            out.append(chr(int(value[i + 1:i + 3], 16)))
            i += 3
        else:
            out.append(value[i])
            i += 1
    return "".join(out)


def _custom(name, entity, set_, display, plural, mock, id_cols, key, t_event, columns, lookups):
    return {"name": name, "entity": entity, "set": set_, "standard": False, "display": display, "plural": plural,
            "mock": mock, "id_cols": id_cols, "key": key, "key_schema": key + "_key", "t_event": t_event,
            "columns": [("_record_id", RECORD_COL, "text")] + columns, "lookups": lookups}


# Lookups: (navigation property = lookup SchemaName, target table name, mock column holding the target's id,
#           relationship SchemaName). The lookup's logical name is the SchemaName in lower case.
TABLES = [
    {"name": "party", "entity": "account", "set": "accounts", "standard": True, "mock": None, "id_cols": None,
     "key": "rcl_partyid", "key_schema": "rcl_partyid_key", "t_event": None,
     "columns": [("name", "name", "std")], "lookups": []},
    {"name": "case", "entity": "incident", "set": "incidents", "standard": True, "mock": "qms_cases",
     "id_cols": ("case_id",), "key": "rcl_caseid", "key_schema": "rcl_caseid_key", "t_event": "t_opened",
     "columns": [("title", "title", "std"), ("case_type", "rcl_casetype", "text"), ("hazard", "rcl_hazard", "text"),
                 ("hall", "rcl_hall", "text"), ("trigger_ref", "rcl_triggerref", "text"),
                 ("opened_by_role", "rcl_openedbyrole", "text"), ("t_opened", "rcl_topened", "text"),
                 ("t_recorded", "rcl_trecorded", "text")],
     "lookups": []},       # customerid_account and subjectid are standard: set by load_case.py
    _custom("status", "rcl_casestatus", "rcl_casestatuses", "Case status", "Case statuses", "qms_case_status",
            ("status_id",), "rcl_statusid", "t_effective",
            [("case_id", "rcl_caseid", "text"), ("seq", "rcl_seq", "int"), ("status", "rcl_status", "text"),
             ("by_role", "rcl_byrole", "text"), ("t_effective", "rcl_teffective", "text"),
             ("t_recorded", "rcl_trecorded", "text")],
            [("rcl_Case", "case", "case_id", "rcl_incident_rcl_casestatus")]),
    _custom("decision", "rcl_recalldecision", "rcl_recalldecisions", "Recall decision", "Recall decisions",
            "qms_decisions", ("decision_id",), "rcl_decisionid", "t_signed",
            [("case_id", "rcl_caseid", "text"), ("decision_type", "rcl_decisiontype", "text"),
             ("version", "rcl_version", "int"), ("signed_by_role", "rcl_signedbyrole", "text"),
             ("t_signed", "rcl_tsigned", "text"), ("evidence_refs", "rcl_evidencerefs", "memo"),
             ("note", "rcl_note", "memo"), ("t_recorded", "rcl_trecorded", "text"),
             ("supersedes", "rcl_supersedes", "text")],
            [("rcl_Case", "case", "case_id", "rcl_incident_rcl_recalldecision")]),
    _custom("lot", "rcl_decisionlot", "rcl_decisionlots", "Decision lot", "Decision lots", "qms_decision_lots",
            ("decision_id", "lot_id"), "rcl_lotkey", "t_recorded",
            [("decision_id", "rcl_decisionid", "text"), ("lot_id", "rcl_lotid", "text"), ("action", "rcl_action", "text"),
             ("basis_ref", "rcl_basisref", "text"), ("basis_more", "rcl_basismore", "memo"),
             ("basis_note", "rcl_basisnote", "memo"), ("t_recorded", "rcl_trecorded", "text"),
             ("supersedes", "rcl_supersedes", "text")],
            [("rcl_Decision", "decision", "decision_id", "rcl_recalldecision_rcl_decisionlot")]),
    _custom("notice", "rcl_recallnotice", "rcl_recallnotices", "Recall notice", "Recall notices", "qms_notices",
            ("notice_id",), "rcl_noticeid", "t_sent",
            [("case_id", "rcl_caseid", "text"), ("decision_id", "rcl_decisionid", "text"),
             ("recipient_type", "rcl_recipienttype", "text"), ("recipient_gln", "rcl_recipientgln", "text"),
             ("recipient_name", "rcl_recipientname", "text"), ("contact_role", "rcl_contactrole", "text"),
             ("address", "rcl_address", "memo"), ("channel", "rcl_channel", "text"), ("version", "rcl_version", "int"),
             ("previous_notice", "rcl_previousnotice", "text"), ("t_sent", "rcl_tsent", "text"),
             ("document_ref", "rcl_documentref", "text"), ("text", "rcl_text", "memo"),
             ("sent_by_role", "rcl_sentbyrole", "text"), ("t_recorded", "rcl_trecorded", "text"),
             ("lots", "rcl_lots", "memo"), ("lines", "rcl_lines", "memo")],
            [("rcl_Case", "case", "case_id", "rcl_incident_rcl_recallnotice"),
             ("rcl_Decision", "decision", "decision_id", "rcl_recalldecision_rcl_recallnotice"),
             ("rcl_RecipientAccount", "party", "recipient_party", "rcl_account_rcl_recallnotice")]),
    _custom("reply", "rcl_noticereply", "rcl_noticereplies", "Notice reply", "Notice replies", "qms_replies",
            ("reply_id",), "rcl_replyid", "t_received",
            [("notice_id", "rcl_noticeid", "text"), ("case_id", "rcl_caseid", "text"), ("from_gln", "rcl_fromgln", "text"),
             ("reply_type", "rcl_replytype", "text"), ("channel", "rcl_channel", "text"),
             ("t_received", "rcl_treceived", "text"), ("text", "rcl_text", "memo"),
             ("t_recorded", "rcl_trecorded", "text"), ("lines", "rcl_lines", "memo")],
            [("rcl_Notice", "notice", "notice_id", "rcl_recallnotice_rcl_noticereply")]),
]
BY_NAME = {t["name"]: t for t in TABLES}
LOAD_ORDER = ["party", "case", "status", "decision", "lot", "notice", "reply"]
CASE_TABLES = ["case", "status", "decision", "lot", "notice", "reply"]

TEXT_MAX, KEY_MAX, MEMO_MAX = 200, 100, 1048576

# Standard navigation properties of incident (Customer Service).
CASE_CUSTOMER_NAV = "customerid_account"
CASE_SUBJECT_NAV = "subjectid"


def record_id(table, row):
    """The mock's source_record_id of a row: its id, or for a decision lot 'decision_id|lot_id'."""
    return "|".join(row[c] for c in table["id_cols"])


def created_columns(table):
    """The columns schema.py creates on a table (all but standard ones)."""
    return [(logical, kind) for _m, logical, kind in table["columns"] if kind != "std"]
