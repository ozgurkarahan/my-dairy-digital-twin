"""A stub twin for the door's tests: serves the saved envelopes of a fixture folder and
records every request it receives (method, path, query). Written from the contract and
backend/TWIN-API.md, not from the door's code.

    with serve(FIXTURES / "alarm-A") as stub:
        ... talk to stub.base ...
        stub.requests   # list of {"method", "path", "query", "body", "authorization"}

Wave 4: POST /api/actions is answered as backend/TWIN-API.md says ("Stage 9", "start-investigation", "Wave 5b"):
the door token (door_token=...) as "Authorization: Bearer", as_of equal to the cursor, request_id replay, the
decision appended to the decisions read; extra_proposals are added to the proposals read until decided.
"""
import contextlib
import json
import pathlib
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

FIXTURES = pathlib.Path(__file__).resolve().parent / "fixtures"
READ_NAMES = ("cases", "proposals", "decisions", "inbox", "agent-runs", "agent-jobs", "scope", "notice")


class StubTwin:
    def __init__(self, folder, force=None, redirect=None, door_token=None, extra_proposals=None):
        self.folder = pathlib.Path(folder)
        self.force = dict(force or {})        # {read name: (status, "error sentence")}
        self.redirect = dict(redirect or {})  # {read name: "/other/path"}
        self.requests = []
        self.door_token = door_token
        self.extra_proposals = list(extra_proposals or [])
        self.extra_cases = []                  # cases added to the cases read (the first message, wave 4)
        self.decisions = []                    # rows written by POST /api/actions
        self._bodies = {}                      # request_id -> (body without the door fields, channel, signed_in_as)
        snap = json.loads((self.folder / "snapshot.json").read_text(encoding="utf-8"))
        self.run = snap["run"]
        self.cursor = snap["cursor"]
        self.sample_to_slug = {c["sample_id"]: c["case_id"].replace("/", "_")
                               for c in snap["cases"].get("cases", [])}
        self._lock = threading.Lock()
        self._server = None
        self._thread = None
        self.base = None

    def file(self, name):
        envelope = json.loads((self.folder / name).read_text(encoding="utf-8"))
        with self._lock:
            if name == "cases.json" and self.extra_cases:
                envelope["data"] = dict(envelope["data"], cases=list(envelope["data"]["cases"]) + [
                    dict(c) for c in self.extra_cases])
            if name == "decisions.json":
                envelope["data"] = list(envelope["data"]) + [dict(d) for d in self.decisions]
            if name == "proposals.json":
                done = {d.get("proposal_id") for d in self.decisions}
                envelope["data"] = list(envelope["data"]) + [p for p in self.extra_proposals
                                                             if p["proposal_id"] not in done]
        return envelope

    def act(self, body, authorization):
        """(status, answer) of POST /api/actions, as the server answers it."""
        if authorization is not None:
            if not self.door_token:
                return 403, {"error": "This twin has no door token: only the page can write here."}
            scheme, _, token = authorization.partition(" ")
            if scheme.lower() != "bearer":
                return 403, {"error": "Send the door token once, as Authorization: Bearer followed by the token."}
            if token.strip() != self.door_token:
                return 403, {"error": "The door token is not accepted."}
        if not isinstance(body, dict):
            return 400, {"error": "Body must be a JSON object."}
        rest = {k: v for k, v in body.items() if k not in ("channel", "signed_in_as")}
        channel, signed = body.get("channel", "page"), body.get("signed_in_as")
        if channel != "page" and authorization is None:
            return 403, {"error": "A decision through Teams or Copilot needs the door token."}
        if rest.get("action") != "start-investigation" or set(rest) - {"proposal_id"} != {
                "run", "as_of", "request_id", "action", "target", "name", "role"}:
            return 400, {"error": "start-investigation uses exactly run, as_of, request_id, action, target (the "
                                  "case), name and role; optional proposal_id."}
        with self._lock:
            before = self._bodies.get(rest["request_id"])
            if before is not None:
                if before != (rest, channel, signed):
                    return 409, {"error": "This confirmation was already used for a different decision."}
                row = next(d for d in self.decisions if d["request_id"] == rest["request_id"])
                return 200, self._envelope({"duplicate": True, "decision": dict(row)})
            if rest["as_of"] != self.cursor:
                return 409, {"error": "Decide at the current run clock. Refresh records first."}
            done = next((d for d in self.decisions if d["action"] == rest["action"]
                         and d["target"] == rest["target"]), None)
            if done:
                return 409, {"error": "The start of the investigation of this case was already confirmed by %s "
                                      "(%s) at %s." % (done["name"], done["role"], done["decided_at"])}
            proposal = next((p for p in self.extra_proposals if p["action"] == rest["action"]
                             and p["target"] == rest["target"]), None)
            if proposal is None or rest.get("proposal_id") not in (None, proposal["proposal_id"]):
                return 409, {"error": "Proposal is no longer current or does not match the action."}
            row = {"action": rest["action"], "target": rest["target"], "name": rest["name"].strip(),
                   "role": rest["role"].strip(), "decided_at": self.cursor, "request_id": rest["request_id"],
                   "proposal_id": proposal["proposal_id"], "source_table": "ledger.proposals",
                   "source_record_id": proposal["proposal_id"], "step": None, "scope_version": None,
                   "in_force": None, "channel": channel, "signed_in_as": signed}
            self.decisions.append(row)
            self._bodies[rest["request_id"]] = (rest, channel, signed)
            return 200, self._envelope({"duplicate": False, "decision": dict(row)})

    def _envelope(self, data):
        return {"synthetic": True, "run": self.run, "cursor": self.cursor, "as_of": self.cursor, "data": data}

    def start(self):
        stub = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"

            def log_message(self, *a):
                pass

            def reply(self, status, obj, headers=()):
                body = json.dumps(obj, sort_keys=True).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                for k, v in headers:
                    self.send_header(k, v)
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(body)

            def handle_any(self):
                parts = urlsplit(self.path)
                query = parse_qs(parts.query, keep_blank_values=True)
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                try:
                    body = json.loads(raw.decode("utf-8")) if raw else None
                except ValueError:
                    body = None
                authorization = self.headers.get("Authorization")
                with stub._lock:
                    stub.requests.append({"method": self.command, "path": parts.path, "query": query,
                                          "body": body, "authorization": authorization,
                                          "content_type": self.headers.get("Content-Type")})
                if parts.path == "/api/actions" and self.command == "POST":
                    status, answer = stub.act(body, authorization)
                    return self.reply(status, answer)
                name = parts.path[len("/api/"):] if parts.path.startswith("/api/") else None
                if name not in READ_NAMES:
                    return self.reply(404, {"error": "Unknown path."})
                if self.command != "GET":
                    return self.reply(405, {"error": "This call does not accept " + self.command + "."})
                if name in stub.redirect:
                    return self.reply(302, {"error": "moved"}, [("Location", stub.base + stub.redirect[name])])
                if name in stub.force:
                    status, sentence = stub.force[name]
                    return self.reply(status, {"error": sentence})
                if "run" in query and query["run"][0] != stub.run:
                    return self.reply(404, {"error": "Unknown run: " + query["run"][0]})
                if name == "agent-jobs":
                    return self.reply(200, stub.file("agent-jobs.json"))
                as_of = query.get("as_of", [None])[0]
                if not as_of:
                    return self.reply(400, {"error": "as_of is required."})
                if as_of > stub.cursor:
                    return self.reply(409, {"error": "This run has only been generated up to %s. Advance it "
                                                     "first (POST advance), or read at or before that time."
                                            % stub.cursor})
                if name == "scope":
                    slug = stub.sample_to_slug.get(query.get("trigger", [""])[0])
                    if not slug:
                        return self.reply(404, {"error": "No such trigger."})
                    if query.get("brief") != ["1"]:
                        return self.reply(400, {"error": "The stub serves only brief=1."})
                    return self.reply(200, stub.file("scope-brief-%s.json" % slug))
                if name == "notice":
                    found = sorted(stub.folder.glob("notice-*.json"))
                    if not found:
                        return self.reply(404, {"error": "No notice."})
                    return self.reply(200, json.loads(found[0].read_text(encoding="utf-8")))
                return self.reply(200, stub.file(name + ".json"))

            do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = do_HEAD = do_OPTIONS = handle_any

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.base = "http://127.0.0.1:%d" % self._server.server_address[1]
        self._thread = threading.Thread(target=lambda: self._server.serve_forever(poll_interval=0.01),
                                        daemon=True)
        self._thread.start()
        return self

    def stop(self):
        if self._server:
            self._server.shutdown()
            self._server.server_close()
            self._thread.join(5)

    def reset(self):
        with self._lock:
            self.requests.clear()


@contextlib.contextmanager
def serve(folder, **options):
    stub = StubTwin(folder, **options).start()
    try:
        yield stub
    finally:
        stub.stop()


def free_port():
    """A port nobody listens on (bound then released)."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]
