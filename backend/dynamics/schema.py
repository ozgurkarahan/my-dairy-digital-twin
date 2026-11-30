"""Create, in a Dynamics 365 environment, what the recall case trial needs. Safe to run twice: every step
reads first and skips what already exists.

    python -B backend/dynamics/schema.py                 create (DYNAMICS_URL must be set)
    python -B backend/dynamics/schema.py --remove --yes  remove the trial: rows, tables, columns, keys,
                                                              solution and publisher (asks for nothing more)

Steps, each printed: publisher `recallcase` (prefix rcl, option value prefix 27110); solution `RecallCase`;
then, inside the solution: the key column and text columns on the standard Case (incident), the party key
column on Account, the five custom tables with their columns and lookups, one alternate key per table;
then it waits until every key index is Active and publishes all customisations.

Payload shapes follow Microsoft Learn: "Create and update table definitions using the Web API",
"Create and update column definitions using the Web API", "Create and update table relationships using the
Web API" and "Work with alternate keys". Any refusal stops the run with the service's full message.
"""
import argparse
import os
import sys
import time

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from backend.dynamics import spec  # noqa: E402
from backend.dynamics.client import DataverseClient, DataverseError, entity_id_from  # noqa: E402

LANG = 1033


def say(*a):
    print(*a, flush=True)


def label(text):
    return {"@odata.type": "Microsoft.Dynamics.CRM.Label",
            "LocalizedLabels": [{"@odata.type": "Microsoft.Dynamics.CRM.LocalizedLabel", "Label": text, "LanguageCode": LANG}]}


def _required_none():
    return {"Value": "None", "CanBeChanged": True, "ManagedPropertyLogicalName": "canmodifyrequirementlevelsettings"}


def _display(logical):
    return logical.split("_", 1)[1]


def column_payload(logical, kind):
    """The attribute metadata of one column (key and text: String; memo: Memo; int: Integer)."""
    base = {"SchemaName": logical, "DisplayName": label(_display(logical)), "Description": label("Mock field " + logical),
            "RequiredLevel": _required_none()}
    if kind in ("key", "text"):
        base.update({"@odata.type": "Microsoft.Dynamics.CRM.StringAttributeMetadata", "AttributeType": "String",
                     "AttributeTypeName": {"Value": "StringType"}, "FormatName": {"Value": "Text"},
                     "MaxLength": spec.KEY_MAX if kind == "key" else spec.TEXT_MAX})
    elif kind == "memo":
        base.update({"@odata.type": "Microsoft.Dynamics.CRM.MemoAttributeMetadata", "AttributeType": "Memo",
                     "AttributeTypeName": {"Value": "MemoType"}, "Format": "TextArea", "MaxLength": spec.MEMO_MAX})
    elif kind == "int":
        base.update({"@odata.type": "Microsoft.Dynamics.CRM.IntegerAttributeMetadata", "AttributeType": "Integer",
                     "AttributeTypeName": {"Value": "IntegerType"}, "Format": "None",
                     "MinValue": -2147483648, "MaxValue": 2147483647})
    else:
        raise ValueError(kind)
    return base


def table_payload(t):
    """The entity metadata of a custom table, with its primary name column."""
    return {"@odata.type": "Microsoft.Dynamics.CRM.EntityMetadata", "SchemaName": t["entity"],
            "DisplayName": label(t["display"]), "DisplayCollectionName": label(t["plural"]),
            "Description": label("%s (recall case trial, synthetic data)" % t["display"]),
            "OwnershipType": "UserOwned", "IsActivity": False, "HasActivities": False, "HasNotes": False,
            "Attributes": [{"@odata.type": "Microsoft.Dynamics.CRM.StringAttributeMetadata", "AttributeType": "String",
                            "AttributeTypeName": {"Value": "StringType"}, "SchemaName": spec.NAME_COL,
                            "DisplayName": label("Name"), "Description": label("Readable name of the row"),
                            "RequiredLevel": _required_none(), "FormatName": {"Value": "Text"},
                            "MaxLength": spec.TEXT_MAX, "IsPrimaryName": True}]}


def relationship_payload(t, nav, target):
    """One-to-many relationship with its lookup column (deep insert). Merge must be Cascade when the referenced
    table can be merged (account, incident), NoCascade otherwise (Learn: configure cascading behaviour)."""
    merge = "Cascade" if target["standard"] else "NoCascade"
    rel_schema = [lk[3] for lk in t["lookups"] if lk[0] == nav][0]
    return {"@odata.type": "Microsoft.Dynamics.CRM.OneToManyRelationshipMetadata", "SchemaName": rel_schema,
            "ReferencedEntity": target["entity"], "ReferencedAttribute": target["entity"] + "id",
            "ReferencingEntity": t["entity"], "ReferencingEntityNavigationPropertyName": nav,
            "AssociatedMenuConfiguration": {"Behavior": "UseCollectionName", "Group": "Details",
                                            "Label": label(t["plural"]), "Order": 10000},
            "CascadeConfiguration": {"Assign": "NoCascade", "Delete": "RemoveLink", "Merge": merge,
                                     "Reparent": "NoCascade", "Share": "NoCascade", "Unshare": "NoCascade"},
            "Lookup": {"@odata.type": "Microsoft.Dynamics.CRM.LookupAttributeMetadata", "AttributeType": "Lookup",
                       "AttributeTypeName": {"Value": "LookupType"}, "SchemaName": nav,
                       "DisplayName": label(_display(nav)), "Description": label("Link to the %s" % target["name"]),
                       "RequiredLevel": _required_none()}}


def key_payload(t):
    return {"@odata.type": "Microsoft.Dynamics.CRM.EntityKeyMetadata", "SchemaName": t["key_schema"],
            "DisplayName": label(_display(t["key"]) + " key"), "KeyAttributes": [t["key"]]}


# -- reads ---------------------------------------------------------------------------------------------------

def _one(c, entity_set, filt, select):
    rows = c.get(entity_set, {"$filter": filt, "$select": select}).get("value", [])
    return rows[0] if rows else None


def table_exists(c, entity):
    try:
        c.get("EntityDefinitions(LogicalName='%s')" % entity, {"$select": "LogicalName"})
        return True
    except DataverseError as e:
        if e.status == 404:
            return False
        raise


def attributes(c, entity):
    return {a["LogicalName"] for a in c.get_all("EntityDefinitions(LogicalName='%s')/Attributes" % entity,
                                                {"$select": "LogicalName"})}


def keys(c, entity):
    return {k["LogicalName"]: k for k in c.get_all("EntityDefinitions(LogicalName='%s')/Keys" % entity,
                                                   {"$select": "LogicalName,KeyAttributes,EntityKeyIndexStatus"})}


# -- create --------------------------------------------------------------------------------------------------

def ensure_publisher(c):
    p = spec.PUBLISHER
    row = _one(c, "publishers", "uniquename eq '%s'" % p["uniquename"], "publisherid")
    if row:
        say("publisher %s: exists" % p["uniquename"])
        return row["publisherid"]
    say("publisher %s: create" % p["uniquename"])
    _s, h, _d = c.post("publishers", dict(p))
    return entity_id_from(h) or _one(c, "publishers", "uniquename eq '%s'" % p["uniquename"], "publisherid")["publisherid"]


def ensure_solution(c, publisher_id):
    s = spec.SOLUTION
    if _one(c, "solutions", "uniquename eq '%s'" % s["uniquename"], "solutionid"):
        say("solution %s: exists" % s["uniquename"])
        return
    say("solution %s: create" % s["uniquename"])
    c.post("solutions", dict(s, **{"publisherid@odata.bind": "/publishers(%s)" % publisher_id}))


def ensure_columns(c, t):
    have = attributes(c, t["entity"])
    for logical, kind in [(t["key"], "key")] + spec.created_columns(t):
        if logical in have:
            continue
        say("  column %s.%s (%s): create" % (t["entity"], logical, kind))
        c.post("EntityDefinitions(LogicalName='%s')/Attributes" % t["entity"], column_payload(logical, kind))
    for nav, target, _col, _rel in t["lookups"]:
        if nav.lower() in have:
            continue
        say("  lookup %s.%s -> %s: create" % (t["entity"], nav, spec.BY_NAME[target]["entity"]))
        c.post("RelationshipDefinitions", relationship_payload(t, nav, spec.BY_NAME[target]))


def ensure_key(c, t):
    if t["key_schema"].lower() in keys(c, t["entity"]):
        say("  key %s.%s: exists" % (t["entity"], t["key_schema"]))
        return
    say("  key %s.%s on %s: create" % (t["entity"], t["key_schema"], t["key"]))
    c.post("EntityDefinitions(LogicalName='%s')/Keys" % t["entity"], key_payload(t))


def wait_keys_active(c, timeout=900, every=10):
    """Poll until every key's EntityKeyIndexStatus is Active; stop on Failed or after `timeout` seconds."""
    start = time.time()
    while True:
        states = {}
        for t in spec.TABLES:
            k = keys(c, t["entity"]).get(t["key_schema"].lower())
            states[t["entity"]] = k["EntityKeyIndexStatus"] if k else "missing"
        say("  key index status: " + ", ".join("%s %s" % kv for kv in states.items()))
        if all(v == "Active" for v in states.values()):
            return
        bad = [e for e, v in states.items() if v in ("Failed", "missing")]
        if bad:
            raise RuntimeError("key index not usable on %s (Failed: see ReactivateEntityKey)" % bad)
        if time.time() - start > timeout:
            raise RuntimeError("key indexes not Active after %d s: %s" % (timeout, states))
        time.sleep(every)


def create(c, wait_every=10):
    """Every creation step, in order. `c` is a DataverseClient."""
    say("environment:", c.env_url)
    pub = ensure_publisher(c)
    ensure_solution(c, pub)
    c.solution = spec.SOLUTION["uniquename"]
    for t in spec.TABLES:
        say("table %s (%s)" % (t["entity"], "standard" if t["standard"] else "custom"))
        if not t["standard"]:
            if table_exists(c, t["entity"]):
                say("  table: exists")
            else:
                say("  table: create")
                c.post("EntityDefinitions", table_payload(t))
        ensure_columns(c, t)
        ensure_key(c, t)
    say("waiting for the key indexes")
    wait_keys_active(c, every=wait_every)
    say("publish all customisations")
    c.post("PublishAllXml")
    say("done")


# -- remove --------------------------------------------------------------------------------------------------

def remove(c):
    """Undo the trial: delete the rows (custom tables, the trial's case, accounts and subject), then the custom
    tables (their relationships go with them), the keys and columns added on incident and account, publish,
    then the solution and the publisher. Unmanaged components are not deleted with their solution, hence the
    explicit steps. Run only with --remove --yes."""
    say("environment:", c.env_url)
    for name in ["reply", "notice", "lot", "decision", "status", "case", "party"]:
        t = spec.BY_NAME[name]
        if not t["standard"] and not table_exists(c, t["entity"]):
            continue
        es = c.entity_set(t["entity"])
        rows = c.get_all(es, {"$select": t["key"], "$filter": "%s ne null" % t["key"]})
        say("rows %s: delete %d" % (t["entity"], len(rows)))
        for r in rows:
            c.delete(c.key_path(es, t["key"], r[t["key"]]))
    for s in c.get(  # the subject the loader created
            "subjects", {"$filter": "title eq '%s'" % spec.SUBJECT_TITLE, "$select": "subjectid"}).get("value", []):
        say("subject %s: delete" % spec.SUBJECT_TITLE)
        c.delete("subjects(%s)" % s["subjectid"])
    for name in ["reply", "notice", "lot", "decision", "status"]:
        t = spec.BY_NAME[name]
        if table_exists(c, t["entity"]):
            say("table %s: delete" % t["entity"])
            c.delete("EntityDefinitions(LogicalName='%s')" % t["entity"])
    for name in ["case", "party"]:
        t = spec.BY_NAME[name]
        if t["key_schema"].lower() in keys(c, t["entity"]):
            say("key %s.%s: delete" % (t["entity"], t["key_schema"]))
            c.delete("EntityDefinitions(LogicalName='%s')/Keys(LogicalName='%s')" % (t["entity"], t["key_schema"].lower()))
        have = attributes(c, t["entity"])
        for logical, _kind in [(t["key"], "key")] + spec.created_columns(t):
            if logical in have:
                say("column %s.%s: delete" % (t["entity"], logical))
                c.delete("EntityDefinitions(LogicalName='%s')/Attributes(LogicalName='%s')" % (t["entity"], logical))
    say("publish all customisations")
    c.post("PublishAllXml")
    sol = _one(c, "solutions", "uniquename eq '%s'" % spec.SOLUTION["uniquename"], "solutionid")
    if sol:
        say("solution: delete")
        c.delete("solutions(%s)" % sol["solutionid"])
    pub = _one(c, "publishers", "uniquename eq '%s'" % spec.PUBLISHER["uniquename"], "publisherid")
    if pub:
        say("publisher: delete")
        c.delete("publishers(%s)" % pub["publisherid"])
    say("removed")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--url", help="environment URL (default: DYNAMICS_URL)")
    ap.add_argument("--remove", action="store_true", help="remove the trial (needs --yes)")
    ap.add_argument("--yes", action="store_true", help="confirm --remove")
    a = ap.parse_args(argv)
    c = DataverseClient(a.url)
    try:
        if a.remove:
            if not a.yes:
                ap.error("--remove deletes the trial's rows, tables and solution: add --yes to confirm")
            remove(c)
        else:
            create(c)
    except DataverseError as e:
        say("FAILED:", e)
        if e.body:
            say(e.body)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
