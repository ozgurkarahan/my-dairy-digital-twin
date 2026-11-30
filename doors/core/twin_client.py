"""The door's only way to the twin: a fixed list of reads, and one write (wave 4).

The client talks to one twin server on this computer (127.0.0.1 or localhost),
for one run. Every read is a GET built from a name in READS and that name's fixed
parameters. The one write is act(): POST /api/actions for an action of ACTIONS, through
the door "teams", with the door token read from the environment variable TWIN_DOOR_TOKEN
at the moment of the call (never from a file, never logged, never in an error).
Standard library only.
"""
import datetime
import http.client
import json
import os
import re
import socket
import urllib.error
import urllib.parse
import urllib.request

READS = ("cases", "inbox", "proposals", "decisions", "scope", "notice", "agent-runs", "agent-jobs")
# The whole list of calls of wave 1. "procedure" and "supervisor-log" join when the server has them.

PARAMS = {
    "cases": (),
    "inbox": (),
    "proposals": (),
    "decisions": (),
    "scope": ("trigger",),       # the client always adds brief=1
    "notice": ("lots",),
    "agent-runs": ("id",),
    "agent-jobs": (),            # run only, no as_of
}
# What a caller may give per read, besides as_of. The client sets run itself.

NO_AS_OF = ("agent-jobs",)

# Wave 4: the one write. The actions the door may decide, the token's variable, its least length (the server's).
ACTIONS = ("start-investigation",)
TOKEN_ENV = "TWIN_DOOR_TOKEN"
TOKEN_MIN = 32
_REQUEST_ID = re.compile(r"teams-[A-Za-z0-9_-]{1,42}")

EARLY = "2026-07-24T00:00"       # a minute at or before every run's clock; only used to learn the cursor
MAX_BYTES = 16 * 1024 * 1024     # a larger answer is refused
ATTEMPTS = 3                     # gather() tries this many times in all when the clock moves

_BASE = re.compile(r"http://(127\.0\.0\.1|localhost):([0-9]{1,5})/?")
_RUN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,47}")
_DEVICES = {"CON", "PRN", "AUX", "NUL", *("COM" + str(i) for i in range(10)), *("LPT" + str(i) for i in range(10))}
_TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}")


class TwinError(Exception):
    """The twin refused a read, could not be reached, or gave an answer the door cannot use.

    status is the HTTP status, or None when there was no usable HTTP answer.
    message is one plain sentence, never a traceback or a file path.
    """

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message

    def __str__(self):
        return self.message if self.status is None else "%s (status %d)" % (self.message, self.status)


class _ClockMoved(Exception):
    """Inside gather(): the run's clock moved between two reads."""


class TwinClient:
    """Reads one run of one local twin server. GET only, names from READS only."""

    def __init__(self, base="http://127.0.0.1:8871", run="doors-A", timeout=30):
        m = _BASE.fullmatch(base) if isinstance(base, str) else None
        if not m or not 1 <= int(m.group(2)) <= 65535:
            raise ValueError("base must be http://127.0.0.1:<port> or http://localhost:<port>.")
        if not isinstance(run, str) or not _RUN.fullmatch(run) or run.upper() in _DEVICES:
            raise ValueError("run must be 1-48 letters, digits, _ or -, starting with a letter or digit.")
        if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or timeout <= 0:
            raise ValueError("timeout must be a positive number of seconds.")
        self.base = "http://%s:%d" % (m.group(1), int(m.group(2)))
        self.run = run
        self.timeout = timeout
        # Only plain HTTP and the error handlers: no proxy, no redirect, no other scheme.
        self._opener = urllib.request.OpenerDirector()
        for handler in (urllib.request.HTTPHandler(), urllib.request.HTTPDefaultErrorHandler(),
                        urllib.request.HTTPErrorProcessor()):
            self._opener.add_handler(handler)

    def cursor(self):
        """The run's clock now, learnt from the envelope of a cheap read at an early time."""
        return self._envelope("cases", {}, EARLY)["cursor"]

    def read(self, name, **params):
        """One read from READS at the run's cursor (or at as_of if given); returns the envelope's data.

        For agent-jobs it returns the whole answer ({"job": ..., "busy": ...}).
        """
        as_of = params.pop("as_of", None)
        self._check(name, params, as_of)
        if name in NO_AS_OF:
            return self._get(name, params, None)
        if as_of is None:
            as_of = self.cursor()
        return self._envelope(name, params, as_of)["data"]

    def gather(self):
        """The snapshot of doors/docs/contract.md: the cursor read once, then every read at that cursor.

        If the clock moves between the reads, it starts again; after ATTEMPTS tries it gives up.
        """
        last = TwinError(409, "The run's clock kept moving while the door was reading it; try again.")
        for _ in range(ATTEMPTS):
            try:
                return self._gather_once()
            except _ClockMoved:
                continue
            except TwinError as e:
                if e.status != 409:
                    raise
                last = e
        raise last

    def act(self, action, target, request_id, name, role, signed_in_as, as_of, proposal_id=None):
        """The one write (wave 4): POST /api/actions through the door "teams"; returns the envelope's data
        ({"duplicate": bool, "decision": {...}}). The token is read from TWIN_DOOR_TOKEN now; without one of
        at least 32 characters nothing is sent. Every value is checked before any network call."""
        if action not in ACTIONS:
            raise ValueError("The door decides only %s." % ", ".join(ACTIONS))
        if not isinstance(request_id, str) or not _REQUEST_ID.fullmatch(request_id):
            raise ValueError("request_id must be teams- followed by 1-42 letters, digits, _ or -.")
        _check_time(as_of)
        body = {"run": self.run, "as_of": as_of, "request_id": request_id, "action": action, "target": target,
                "name": name, "role": role, "channel": "teams", "signed_in_as": signed_in_as}
        if proposal_id is not None:
            body["proposal_id"] = proposal_id
        for key, value in body.items():
            if not isinstance(value, str) or not value.strip() or len(value) > 240:
                raise ValueError("%s must be nonempty text of at most 240 characters." % key)
        token = os.environ.get(TOKEN_ENV, "")
        if len(token) < TOKEN_MIN:
            raise TwinError(None, "The door has no twin door token (TWIN_DOOR_TOKEN): nothing was written.")
        request = urllib.request.Request(
            self.base + "/api/actions", data=json.dumps(body).encode("utf-8"), method="POST",
            headers={"Accept": "application/json", "Content-Type": "application/json",
                     "Authorization": "Bearer " + token})
        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                answer = json.loads(_read_bounded(response).decode("utf-8"))
        except urllib.error.HTTPError as e:
            raise TwinError(e.code, _error_sentence(e)) from None
        except urllib.error.URLError as e:
            raise _unreachable(self.base, e.reason, self.timeout) from None
        except (OSError, http.client.HTTPException) as e:
            raise _unreachable(self.base, e, self.timeout) from None
        except ValueError:
            raise TwinError(None, "The twin's answer to actions is not valid JSON.") from None
        data = answer.get("data") if isinstance(answer, dict) and answer.get("run") == self.run else None
        if not isinstance(data, dict) or not isinstance(data.get("decision"), dict):
            raise TwinError(None, "The twin's answer to actions is not the expected envelope for run %s." % self.run)
        return data

    # -- inside ---------------------------------------------------------------------------------

    def _gather_once(self):
        cursor = self.cursor()

        def at(name, **params):
            envelope = self._envelope(name, params, cursor)
            if envelope["cursor"] != cursor:
                raise _ClockMoved()
            return envelope["data"]

        snap = {"run": self.run, "cursor": cursor, "scope_brief": {}, "notice": {}}
        for name in ("cases", "proposals", "decisions", "inbox", "agent-runs"):
            snap[name.replace("-", "_")] = at(name)
        snap["job"] = self._get("agent-jobs", {}, None)
        cases = snap["cases"].get("cases", []) if isinstance(snap["cases"], dict) else []
        for case in cases:
            brief = at("scope", trigger=case["sample_id"])
            snap["scope_brief"][case["case_id"]] = brief
            groups = brief.get("groups", {})
            lots = [x["lot"] for g in ("affected", "uncertain", "suspect") for x in groups.get(g, [])]
            if lots:
                snap["notice"][case["case_id"]] = at("notice", lots=",".join(lots))
        return snap

    def _check(self, name, params, as_of):
        """Refuse an unknown name, parameter or value before any network call."""
        if name not in READS:
            raise ValueError("Unknown read %r: the door reads only %s." % (name, ", ".join(READS)))
        for key, value in params.items():
            if key not in PARAMS[name]:
                raise ValueError("Read %r takes no parameter %r." % (name, key))
            if not isinstance(value, str) or not value:
                raise ValueError("Parameter %r must be a nonempty string." % key)
        if as_of is not None:
            if name in NO_AS_OF:
                raise ValueError("Read %r takes no as_of." % name)
            _check_time(as_of)

    def _envelope(self, name, params, as_of):
        """A record read at as_of; returns the envelope, checked to belong to this run."""
        envelope = self._get(name, params, as_of)
        if (not isinstance(envelope, dict) or "data" not in envelope
                or envelope.get("run") != self.run or not isinstance(envelope.get("cursor"), str)):
            raise TwinError(None, "The twin's answer to %s is not the expected envelope for run %s." % (name, self.run))
        return envelope

    def _get(self, name, params, as_of):
        """Send one GET and return the decoded JSON answer."""
        self._check(name, params, as_of)
        query = {"run": self.run}
        if as_of is not None:
            query["as_of"] = as_of
        query.update(params)
        if name == "scope":
            query["brief"] = "1"
        url = self.base + "/api/" + name + "?" + urllib.parse.urlencode(query)
        request = urllib.request.Request(url, method="GET", headers={"Accept": "application/json"})
        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                body = _read_bounded(response)
        except urllib.error.HTTPError as e:
            raise TwinError(e.code, _error_sentence(e)) from None
        except urllib.error.URLError as e:
            raise _unreachable(self.base, e.reason, self.timeout) from None
        except (OSError, http.client.HTTPException) as e:
            raise _unreachable(self.base, e, self.timeout) from None
        try:
            return json.loads(body.decode("utf-8"))
        except ValueError:
            raise TwinError(None, "The twin's answer to %s is not valid JSON." % name) from None


def _check_time(value):
    """as_of must be a story minute YYYY-MM-DDTHH:MM."""
    try:
        if not isinstance(value, str) or not _TIME.fullmatch(value):
            raise ValueError
        datetime.datetime.strptime(value, "%Y-%m-%dT%H:%M")
    except ValueError:
        raise ValueError("as_of must be a story time YYYY-MM-DDTHH:MM.") from None


def _read_bounded(response):
    """The body, refused when it is larger than MAX_BYTES."""
    length = response.headers.get("Content-Length")
    if length and length.isdigit() and int(length) > MAX_BYTES:
        raise TwinError(None, "The twin's answer is larger than 16 MB; the door does not read it.")
    body = response.read(MAX_BYTES + 1)
    if len(body) > MAX_BYTES:
        raise TwinError(None, "The twin's answer is larger than 16 MB; the door does not read it.")
    return body


def _error_sentence(error):
    """The server's own error sentence, or a plain one when there is none."""
    try:
        answer = json.loads(error.read(65536).decode("utf-8"))
        text = answer.get("error") if isinstance(answer, dict) else None
    except (ValueError, OSError, http.client.HTTPException):
        text = None
    if not isinstance(text, str) or not text.strip():
        return "The twin refused the read with status %d." % error.code
    text = " ".join(text.split())   # one line, no control characters
    return text if len(text) <= 500 else text[:497] + "..."


def _unreachable(base, reason, timeout):
    """A plain sentence for a refused connection, a time-out or a broken answer."""
    if isinstance(reason, (TimeoutError, socket.timeout)):
        return TwinError(None, "The twin at %s did not answer within %s seconds." % (base, timeout))
    if isinstance(reason, ConnectionRefusedError):
        return TwinError(None, "The twin at %s refused the connection: is the server running?" % base)
    return TwinError(None, "The twin at %s could not be reached." % base)
