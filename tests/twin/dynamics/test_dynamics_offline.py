"""Offline tests of the Dynamics case trial (backend/dynamics), against a fake Dataverse in memory.

    python -B tests/twin/dynamics/test_dynamics_offline.py

The fake speaks enough OData for the trial: metadata reads and creates (publisher, solution, tables,
columns, lookups, keys whose index turns Active on the second poll, PublishAllXml), PATCH upsert by
alternate key with @odata.bind resolved by alternate key or id, refused key characters, GET of an entity
set with $select, simple $filter and paging by @odata.nextLink.

Checks: (a) the loader's payloads and order; (b) a second load (and a second schema run) creates nothing;
(c) parity: case_source.* == query_records.qms.* on the whole structures at three "as of" times, with
case=None and case='QC-26-0001'; (d) the reader sends only GET requests.
Nothing here touches the network.
"""
import json
from pathlib import Path
import re
import sys
import unittest
import urllib.parse
import uuid

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend" / "twin"))
import twin_paths  # noqa: E402,F401  (puts the frozen deck/sim on the import path, like backend/twin)
import query_records as q  # noqa: E402

from backend.dynamics import spec, schema, load_case, case_source  # noqa: E402
from backend.dynamics.client import DataverseClient, DataverseError  # noqa: E402

URL = "https://fake-recall.crm4.dynamics.invalid"
BASE = URL + "/api/data/v9.2/"
AS_OF = ["2026-11-03T14:59", "2026-11-04T09:00", "2026-11-06T00:00"]
CASE = "QC-26-0001"
STANDARD_NAVS = {"incident": {"customerid_account": "account", "subjectid": "subject"}}


def _resp(status, body=None, headers=None):
    return status, dict(headers or {}), json.dumps(body) if body is not None else ""


def _err(status, message):
    return _resp(status, {"error": {"code": "0x0", "message": message}})


class FakeDataverse:
    """An in-memory Dataverse, called as the client's HTTP layer: (method, url, headers, body) -> response."""

    def __init__(self, page_size=10):
        self.page_size = page_size
        self.log = []                       # (method, path after /api/data/v9.2/, body dict or None)
        self.rows = {}                      # entity set -> {guid: row}
        self.meta = {"account": {"set": "accounts", "attrs": {"accountid", "name"}, "keys": {}, "navs": {}},
                     "incident": {"set": "incidents", "attrs": {"incidentid", "title", "customerid", "subjectid"},
                                  "keys": {}, "navs": {}},
                     "subject": {"set": "subjects", "attrs": {"subjectid", "title"}, "keys": {}, "navs": {}}}
        self.publishers, self.solutions = {}, {}

    # -- plumbing -------------------------------------------------------------------------------------------
    def __call__(self, method, url, headers, body):
        assert url.startswith(BASE), url
        assert headers.get("OData-Version") == "4.0" and headers.get("Accept") == "application/json"
        assert headers.get("Authorization", "").startswith("Bearer ")
        parts = urllib.parse.urlsplit(url[len(BASE):])
        path, query = parts.path, {k: v[0] for k, v in urllib.parse.parse_qs(parts.query).items()}
        data = json.loads(body) if body else None
        self.log.append((method, urllib.parse.unquote(path), data))
        return self.route(method, path, query, data, headers)

    def _entity_of_set(self, es):
        for logical, m in self.meta.items():
            if m["set"] == es:
                return logical
        return None

    @staticmethod
    def _key_ref(raw):
        """'set(col='v')' or 'set(guid)' -> (set, col or None, value), with the URL encoding undone."""
        m = re.match(r"^/?([A-Za-z_]+)\((.*)\)$", raw)
        if not m:
            return None
        es, inside = m.group(1), m.group(2)
        km = re.match(r"^([a-z_]+)='(.*)'$", inside)
        if km:
            return es, km.group(1), urllib.parse.unquote(km.group(2)).replace("''", "'")
        return es, None, inside

    def _find(self, es, col, value):
        for gid, row in self.rows.get(es, {}).items():
            if (col is None and gid == value) or (col is not None and row.get(col) == value):
                return gid
        return None

    # -- routes ---------------------------------------------------------------------------------------------
    def route(self, method, path, query, data, headers):
        m = re.match(r"^EntityDefinitions\(LogicalName='([a-z_]+)'\)(/(Attributes|Keys))?$", path)
        if m:
            return self.metadata(method, m.group(1), m.group(3), data)
        if path == "EntityDefinitions" and method == "POST":
            return self.create_table(data)
        if path == "RelationshipDefinitions" and method == "POST":
            return self.create_relationship(data)
        if path == "PublishAllXml" and method == "POST":
            return _resp(204)
        if path == "WhoAmI":
            return _resp(200, {"UserId": "00000000-0000-0000-0000-000000000001"})
        if path in ("publishers", "solutions"):
            store = self.publishers if path == "publishers" else self.solutions
            if method == "GET":
                want = re.match(r"uniquename eq '(.*)'", query.get("$filter", "")).group(1)
                return _resp(200, {"value": [{path[:-1] + "id": v} for k, v in store.items() if k == want]})
            gid = str(uuid.uuid4())
            store[data["uniquename"]] = gid
            return _resp(204, headers={"OData-EntityId": BASE + "%s(%s)" % (path, gid)})
        ref = self._key_ref(path)
        if ref and method == "PATCH":
            return self.upsert(ref, data)
        if re.match(r"^[a-z_]+$", path) and self._entity_of_set(path):
            if method == "GET":
                return self.query(path, query)
            if method == "POST":
                gid = str(uuid.uuid4())
                self.rows.setdefault(path, {})[gid] = dict(data, **{self._entity_of_set(path) + "id": gid})
                return _resp(204, headers={"OData-EntityId": BASE + "%s(%s)" % (path, gid)})
        return _err(404, "fake: no route for %s %s" % (method, path))

    def metadata(self, method, entity, sub, data):
        m = self.meta.get(entity)
        if m is None:
            return _err(404, "Could not find an entity with name %s" % entity)
        if sub is None and method == "GET":
            return _resp(200, {"LogicalName": entity, "EntitySetName": m["set"]})
        if sub == "Attributes" and method == "GET":
            return _resp(200, {"value": [{"LogicalName": a} for a in sorted(m["attrs"])]})
        if sub == "Attributes" and method == "POST":
            assert data["@odata.type"] in ("Microsoft.Dynamics.CRM.StringAttributeMetadata",
                                           "Microsoft.Dynamics.CRM.MemoAttributeMetadata",
                                           "Microsoft.Dynamics.CRM.IntegerAttributeMetadata"), data
            m["attrs"].add(data["SchemaName"].lower())
            return _resp(204)
        if sub == "Keys" and method == "GET":
            out = []
            for k in m["keys"].values():
                out.append({"LogicalName": k["LogicalName"], "KeyAttributes": k["KeyAttributes"],
                            "EntityKeyIndexStatus": k["status"]})
                k["status"] = "Active"          # the index turns Active after the first poll
            return _resp(200, {"value": out})
        if sub == "Keys" and method == "POST":
            assert data["@odata.type"] == "Microsoft.Dynamics.CRM.EntityKeyMetadata"
            assert all(a in m["attrs"] for a in data["KeyAttributes"]), data
            m["keys"][data["SchemaName"].lower()] = {"LogicalName": data["SchemaName"].lower(),
                                                     "KeyAttributes": data["KeyAttributes"], "status": "Pending"}
            return _resp(204)
        return _err(405, "fake: %s on %s/%s" % (method, entity, sub))

    def create_table(self, data):
        assert data["@odata.type"] == "Microsoft.Dynamics.CRM.EntityMetadata"
        prim = [a for a in data["Attributes"] if a.get("IsPrimaryName")]
        assert len(prim) == 1
        logical = data["SchemaName"].lower()
        es = spec.BY_NAME[[t["name"] for t in spec.TABLES if t["entity"] == logical][0]]["set"]
        self.meta[logical] = {"set": es, "attrs": {logical + "id", prim[0]["SchemaName"].lower()}, "keys": {}, "navs": {}}
        return _resp(204)

    def create_relationship(self, data):
        assert data["@odata.type"] == "Microsoft.Dynamics.CRM.OneToManyRelationshipMetadata"
        assert data["Lookup"]["@odata.type"] == "Microsoft.Dynamics.CRM.LookupAttributeMetadata"
        child = self.meta[data["ReferencingEntity"]]
        assert data["ReferencedEntity"] in self.meta
        child["attrs"].add(data["Lookup"]["SchemaName"].lower())
        child["navs"][data["ReferencingEntityNavigationPropertyName"]] = data["ReferencedEntity"]
        return _resp(204)

    def upsert(self, ref, data):
        es, col, value = ref
        entity = self._entity_of_set(es)
        if entity is None:
            return _err(404, "Resource not found for the segment '%s'" % es)
        m = self.meta[entity]
        if not any(k["KeyAttributes"] == [col] and k["status"] == "Active" for k in m["keys"].values()):
            return _err(400, "no active alternate key on %s.%s" % (entity, col))
        if set(value) & spec.REFUSED - {"~"}:
            return _err(400, "refused character in key value %r" % value)
        row = {}
        for k, v in data.items():
            if k.endswith("@odata.bind"):
                nav = k[:-len("@odata.bind")]
                target = (STANDARD_NAVS.get(entity, {}).get(nav) or m["navs"].get(nav))
                if target is None:
                    return _err(400, "An undeclared property '%s' which only has property annotations" % nav)
                tref = self._key_ref(v)
                tes = tref[0]
                assert self._entity_of_set(tes) == target, (nav, v)
                gid = self._find(tes, tref[1], tref[2])
                if gid is None:
                    return _err(404, "%s With Ids = %s Does Not Exist" % (target, v))
                row["_%s_value" % nav.lower()] = gid
            else:
                if k not in m["attrs"]:
                    return _err(400, "Invalid property '%s' was found in entity '%s'" % (k, entity))
                if k == col:
                    return _err(400, "fake: the key column is sent in the body")
                row[k] = None if v == "" else v
        gid = self._find(es, col, value)
        if gid is None:
            gid = str(uuid.uuid4())
            self.rows.setdefault(es, {})[gid] = {entity + "id": gid, col: value}
        self.rows[es][gid].update(row)
        return _resp(204, headers={"OData-EntityId": BASE + "%s(%s)" % (es, gid)})

    def query(self, es, query):
        rows = list(self.rows.get(es, {}).values())
        f = query.get("$filter")
        if f:
            m = re.match(r"^([a-z_]+) (eq|ne) (null|'(.*)')$", f)
            assert m, f
            col, op, lit, sval = m.groups()
            val = None if lit == "null" else sval.replace("''", "'")
            rows = [r for r in rows if (r.get(col) == val) == (op == "eq")]
        sel = query.get("$select")
        if sel:
            cols = sel.split(",")
            rows = [{c: r.get(c) for c in cols} for r in rows]
        start = int(query.get("$skiptoken", 0))
        page = rows[start:start + self.page_size]
        out = {"value": page}
        if start + self.page_size < len(rows):
            nq = dict(query, **{"$skiptoken": str(start + self.page_size)})
            out["@odata.nextLink"] = BASE + es + "?" + urllib.parse.urlencode(nq)
        return _resp(200, out)


def new_client(fake):
    return DataverseClient(URL, http=fake, token_provider=lambda: "test-token")


def schema_and_load(fake):
    c = new_client(fake)
    schema.create(c, wait_every=0)
    load_case.load(new_client(fake))
    return c


class Quiet:
    """Silence the scripts' step lines during a test."""

    def __enter__(self):
        import io
        self.old, sys.stdout = sys.stdout, io.StringIO()

    def __exit__(self, *a):
        sys.stdout = self.old


class TestDynamicsOffline(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        q.use_db(None)
        cls.fake = FakeDataverse()
        with Quiet():
            schema_and_load(cls.fake)
        case_source.use_client(new_client(cls.fake))

    def test_00_safe_keys(self):
        for v in ["QC-26-0001/1", "QD-26-0001|L263073A", "a~b:c?d+e#f", "plain"]:
            self.assertEqual(v, spec.unsafe_key(spec.safe_key(v)))
            self.assertFalse(set(spec.safe_key(v)) & (spec.REFUSED - {"~"}))
        self.assertEqual("QC-26-0001~2F1", spec.safe_key("QC-26-0001/1"))
        self.assertEqual("QD-26-0001|L263073A", spec.safe_key("QD-26-0001|L263073A"))

    def test_01_schema_payloads_and_second_run(self):
        fake = FakeDataverse()
        with Quiet():
            schema.create(new_client(fake), wait_every=0)
        posts = [(p, d) for m, p, d in fake.log if m == "POST"]
        self.assertEqual(["publishers", "solutions"], [p for p, _d in posts[:2]])
        self.assertEqual("rcl", posts[0][1]["customizationprefix"])
        self.assertEqual(27110, posts[0][1]["customizationoptionvalueprefix"])
        self.assertEqual(5, sum(1 for p, _d in posts if p == "EntityDefinitions"))
        self.assertEqual(7, sum(1 for p, _d in posts if p.endswith("/Keys")))
        self.assertEqual(7, sum(1 for p, _d in posts if p == "RelationshipDefinitions"))
        self.assertEqual("PublishAllXml", posts[-1][0])
        memo = [d for p, d in posts if p.endswith("/Attributes") and d["SchemaName"] == "rcl_lines"]
        self.assertTrue(memo and all(d["MaxLength"] == 1048576 for d in memo))
        n = len(fake.log)
        with Quiet():
            schema.create(new_client(fake), wait_every=0)
        again = [p for m, p, _d in fake.log[n:] if m != "GET"]
        self.assertEqual(["PublishAllXml"], again, "a second schema run created something")

    def test_02_loader_payloads_and_order(self):
        fake = FakeDataverse()
        with Quiet():
            schema.create(new_client(fake), wait_every=0)
            n = len(fake.log)
            load_case.load(new_client(fake))
        log = fake.log[n:]
        writes = [(m, p, d) for m, p, d in log if m != "GET"]
        self.assertEqual(("POST", "subjects"), writes[0][:2])
        self.assertEqual({"title": "Recall"}, writes[0][2])
        sets = [p.split("(")[0] for m, p, _d in writes[1:]]
        self.assertTrue(all(m == "PATCH" for m, _p, _d in writes[1:]))
        expected = (["accounts"] * 6 + ["incidents"] + ["rcl_casestatuses"] * 3 + ["rcl_recalldecisions"] * 3 +
                    ["rcl_decisionlots"] * 40 + ["rcl_recallnotices"] * 7 + ["rcl_noticereplies"] * 7)
        self.assertEqual(expected, sets)
        by_path = {p: d for _m, p, d in writes}
        self.assertEqual({"name": "The dairy (synthetic)"}, by_path["accounts(rcl_partyid='DAIRY')"])
        case = by_path["incidents(rcl_caseid='QC-26-0001')"]
        self.assertEqual("/accounts(rcl_partyid='DAIRY')", case["customerid_account@odata.bind"])
        self.assertTrue(case["subjectid@odata.bind"].startswith("/subjects("))
        self.assertNotIn("rcl_caseid", case)
        self.assertNotIn("statecode", case)                   # the case is never resolved
        st = by_path["rcl_casestatuses(rcl_statusid='QC-26-0001~2F1')"]
        self.assertEqual("QC-26-0001/1", st["rcl_recordid"])
        self.assertEqual("/incidents(rcl_caseid='QC-26-0001')", urllib.parse.unquote(st["rcl_Case@odata.bind"]))
        lot = by_path["rcl_decisionlots(rcl_lotkey='QD-26-0001|L263073A')"]
        self.assertEqual("/rcl_recalldecisions(rcl_decisionid='QD-26-0001')", lot["rcl_Decision@odata.bind"])
        public = by_path["rcl_recallnotices(rcl_noticeid='QN-26-0007')"]
        self.assertNotIn("rcl_RecipientAccount@odata.bind", public)
        authority = by_path["rcl_recallnotices(rcl_noticeid='QN-26-0001')"]
        self.assertEqual("/accounts(rcl_partyid='AUTHORITY')", authority["rcl_RecipientAccount@odata.bind"])
        self.assertNotIn("rcl_Decision@odata.bind", authority)
        customer = by_path["rcl_recallnotices(rcl_noticeid='QN-26-0003')"]
        self.assertEqual(34, len(json.loads(customer["rcl_lines"])))
        self.assertEqual("/accounts(rcl_partyid='4012345000030')", customer["rcl_RecipientAccount@odata.bind"])
        reply = by_path["rcl_noticereplies(rcl_replyid='QR-26-0007')"]
        self.assertEqual("/rcl_recallnotices(rcl_noticeid='QN-26-0003')", reply["rcl_Notice@odata.bind"])
        self.assertEqual(34, len(json.loads(reply["rcl_lines"])))

    def test_03_second_load_creates_nothing(self):
        fake = FakeDataverse()
        with Quiet():
            schema_and_load(fake)
            before = {es: sorted(rows) for es, rows in fake.rows.items()}
            snapshot = json.dumps(fake.rows, sort_keys=True)
            n = len(fake.log)
            load_case.load(new_client(fake))
        self.assertEqual(before, {es: sorted(rows) for es, rows in fake.rows.items()})
        self.assertEqual(snapshot, json.dumps(fake.rows, sort_keys=True))
        self.assertNotIn("POST", [m for m, _p, _d in fake.log[n:]], "the second load created a row")
        with Quiet():
            self.assertEqual({"case": 1, "status": 3, "decision": 3, "lot": 40, "notice": 7, "notice_lines": 164,
                              "reply": 7, "reply_lines": 94}, load_case.counts(new_client(fake)))

    def test_04_parity_with_the_mock(self):
        for as_of in AS_OF + ["2099-01-01T00:00"]:
            self.assertEqual(q.qms.cases(as_of), case_source.cases(as_of), as_of)
            for case in (None, CASE):
                for fn in ("decisions", "notices", "replies"):
                    want = getattr(q.qms, fn)(case, as_of)
                    got = getattr(case_source, fn)(case, as_of)
                    self.assertEqual(want, got, "%s(%r, %s)" % (fn, case, as_of))
                    self.assertEqual(json.dumps(want), json.dumps(got), "key order of %s(%r, %s)" % (fn, case, as_of))
        self.assertEqual([], case_source.decisions("QC-99-9999", AS_OF[2]))
        sizes = [(len(case_source.decisions(None, a)), len(case_source.notices(None, a)), len(case_source.replies(None, a)))
                 for a in AS_OF]
        self.assertEqual([(0, 0, 0), (2, 7, 4), (3, 7, 7)], sizes, "the three times do not cover before/between/after")

    def test_05_same_as_of_error(self):
        for bad in (None, "2026-11-04 09:00", "2026-11-04"):
            with self.assertRaises(ValueError) as want:
                q.qms.notices(None, bad)
            with self.assertRaises(ValueError) as got:
                case_source.notices(None, bad)
            self.assertEqual(str(want.exception), str(got.exception))

    def test_06_reader_sends_no_write_and_uses_its_cache(self):
        fake = self.fake
        case_source.use_client(new_client(fake))
        n = len(fake.log)
        for a in AS_OF:
            case_source.cases(a)
            case_source.decisions(CASE, a)
            case_source.notices(None, a)
            case_source.replies(CASE, a)
        methods = {m for m, _p, _d in fake.log[n:]}
        self.assertEqual({"GET"}, methods)
        paths = [p for _m, p, _d in fake.log[n:]]
        self.assertEqual(4, paths.count("rcl_decisionlots"), "40 lots in pages of 10: one fetch, nextLink followed")
        self.assertEqual(1, paths.count("incidents"), "the reader refetched within its cache time")
        case_source.clear_cache()

    def test_07_errors_carry_the_service_message(self):
        c = new_client(self.fake)
        with self.assertRaises(DataverseError) as e:
            c.upsert("accounts", "rcl_partyid", "A/B", {"name": "x"})
        self.assertIn("refused character", str(e.exception))
        self.assertEqual(400, e.exception.status)

    def test_08_supersedes_rule(self):
        """Alarm A has no superseding row, so parity alone never exercises the rule: add a version 2 of the recall
        decision (recorded 2026-11-05T10:00) to a separate fake and read before and after it."""
        fake = FakeDataverse()
        with Quiet():
            c = schema_and_load(fake)
        t = spec.BY_NAME["decision"]
        row = {"decision_id": "QD-26-0004", "case_id": CASE, "decision_type": "recall", "version": 2,
               "signed_by_role": "quality manager", "t_signed": "2026-11-05T10:00", "evidence_refs": "[]",
               "note": "scope version 2", "t_recorded": "2026-11-05T10:00", "supersedes": "QD-26-0002"}
        c.upsert(c.entity_set(t["entity"]), t["key"], "QD-26-0004", load_case.body_of(t, row, load_case.Binder(c)))
        case_source.use_client(new_client(fake))
        try:
            ids = lambda a: [d["decision_id"] for d in case_source.decisions(CASE, a)]
            self.assertEqual(["QD-26-0001", "QD-26-0002"], ids("2026-11-05T09:59"))
            self.assertEqual(["QD-26-0001", "QD-26-0004"], ids("2026-11-05T10:00"))
        finally:
            case_source.use_client(new_client(self.fake))


if __name__ == "__main__":
    unittest.main(verbosity=2)
