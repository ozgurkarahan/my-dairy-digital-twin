"""A small client for the Dataverse Web API (v9.2), standard library only.

Sign-in: a bearer token of the Azure command line (`az login`, done by the owner), asked with
`az account get-access-token --resource <environment URL>`. No secret is stored anywhere; the token
is kept in memory until five minutes before it expires (same idea as agents/twin_agents/harness.py).

The HTTP layer is injectable: http(method, url, headers, body_text) -> (status, headers, body_text).
Tests pass a fake; by default urllib is used.

The environment URL comes from the argument, else from the variable DYNAMICS_URL
(for example https://<name>.crm4.dynamics.com).
"""
import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request

API = "/api/data/v9.2/"


class DataverseError(Exception):
    """A refused request, with the service's own message."""

    def __init__(self, method, url, status, message, code=None, body=None):
        self.method, self.url, self.status, self.code, self.body = method, url, status, code, body
        self.message = message
        super().__init__("%s %s -> HTTP %s%s: %s" % (method, url, status, " [%s]" % code if code else "", message))


def urllib_http(method, url, headers, body):
    """The default HTTP layer (urllib). Returns (status, headers dict, body text), errors included."""
    data = body.encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return resp.status, dict(resp.headers), resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers or {}), e.read().decode("utf-8", "replace")


_TOKENS = {}


def az_token(resource):
    """Bearer token for the environment from `az` (the owner's sign-in), cached until 5 minutes before expiry.
    `az` is asked a second time when it fails to start or does not answer in a minute."""
    cached = _TOKENS.get(resource)
    if cached and time.time() < cached[1]:
        return cached[0]
    az = shutil.which("az") or shutil.which("az.cmd") or "az"
    command = [az, "account", "get-access-token", "--resource", resource,
               "--query", "[accessToken, expires_on]", "-o", "json"]
    for attempt in (1, 2):
        try:
            out = subprocess.run(command, capture_output=True, text=True, timeout=60, check=True)
            break
        except subprocess.CalledProcessError as e:
            if attempt == 2:
                raise RuntimeError("az account get-access-token failed: %s" % (e.stderr or e.stdout).strip()) from e
        except (OSError, subprocess.SubprocessError):
            if attempt == 2:
                raise
    token, expires = json.loads(out.stdout)
    _TOKENS[resource] = (token, (float(expires) if expires else time.time() + 600) - 300)
    return token


def key_literal(value):
    """An OData string literal for a key in a URL: quotes doubled, then percent-encoded."""
    return "'" + urllib.parse.quote(str(value).replace("'", "''"), safe="") + "'"


class DataverseClient:
    """Dataverse Web API client. `solution`, when set, is sent as MSCRM.SolutionUniqueName on writes so that
    created components land in that solution."""

    def __init__(self, env_url=None, http=None, token_provider=None, solution=None):
        env_url = env_url or os.environ.get("DYNAMICS_URL")
        if not env_url:
            raise ValueError("no environment URL: pass env_url or set DYNAMICS_URL")
        self.env_url = env_url.rstrip("/")
        self.base = self.env_url + API
        self.http = http or urllib_http
        self.token_provider = token_provider or (lambda: az_token(self.env_url))
        self.solution = solution
        self._sets = {}

    # -- the one request function -------------------------------------------------------------------------
    def request(self, method, path, params=None, body=None, headers=None):
        """Send one request; return (status, headers, parsed JSON or None). Raises DataverseError on >= 400.
        `path` is relative to /api/data/v9.2/ or an absolute URL (an @odata.nextLink)."""
        url = path if path.startswith("http") else self.base + path.lstrip("/")
        if params:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params, quote_via=urllib.parse.quote, safe="$,'()=")
        h = {"Authorization": "Bearer " + self.token_provider(), "OData-Version": "4.0", "OData-MaxVersion": "4.0",
             "Accept": "application/json"}
        text = None
        if body is not None:
            h["Content-Type"] = "application/json; charset=utf-8"
            text = json.dumps(body)
        if self.solution and method in ("POST", "PATCH", "PUT"):
            h["MSCRM.SolutionUniqueName"] = self.solution
        h.update(headers or {})
        for attempt in range(4):
            status, rheaders, rtext = self.http(method, url, h, text)
            if status != 429 or attempt == 3:
                break
            wait = float({k.lower(): v for k, v in (rheaders or {}).items()}.get("retry-after") or 5)
            time.sleep(min(wait, 30))
        data = None
        if rtext:
            try:
                data = json.loads(rtext)
            except ValueError:
                data = None
        if status >= 400:
            err = (data or {}).get("error") or {}
            raise DataverseError(method, url, status, err.get("message") or (rtext or "")[:2000], err.get("code"), rtext)
        return status, rheaders or {}, data

    # -- verbs ---------------------------------------------------------------------------------------------
    def get(self, path, params=None):
        """GET; returns the parsed JSON."""
        return self.request("GET", path, params)[2]

    def get_all(self, path, params=None):
        """GET an entity set and follow @odata.nextLink; returns the list of all rows."""
        rows = []
        data = self.get(path, params)
        while True:
            rows.extend(data.get("value", []))
            nxt = data.get("@odata.nextLink")
            if not nxt:
                return rows
            data = self.get(nxt)

    def post(self, path, body=None, headers=None):
        """POST; returns (status, headers, parsed JSON or None)."""
        return self.request("POST", path, body=body if body is not None else {}, headers=headers)

    def patch(self, path, body, headers=None):
        """PATCH. Without If-Match this is an upsert when the path names a row by alternate key."""
        return self.request("PATCH", path, body=body, headers=headers)

    def delete(self, path, headers=None):
        """DELETE."""
        return self.request("DELETE", path, headers=headers)

    # -- helpers -------------------------------------------------------------------------------------------
    @staticmethod
    def key_path(entity_set, key_col, value):
        """'accounts(rcl_partyid=%27DAIRY%27)': a row by its alternate key (also used in @odata.bind)."""
        return "%s(%s=%s)" % (entity_set, key_col, key_literal(value))

    def upsert(self, entity_set, key_col, key_value, body):
        """Create or update the row with this alternate key value (PATCH, no If-Match)."""
        return self.patch(self.key_path(entity_set, key_col, key_value), body)

    def entity_set(self, logical_name):
        """The entity set name of a table, read once from its metadata (EntitySetName)."""
        if logical_name not in self._sets:
            data = self.get("EntityDefinitions(LogicalName='%s')" % logical_name, {"$select": "EntitySetName"})
            self._sets[logical_name] = data["EntitySetName"]
        return self._sets[logical_name]

    def whoami(self):
        """The signed-in user, business unit and organisation (read only)."""
        return self.get("WhoAmI")


def entity_id_from(headers):
    """The GUID in an OData-EntityId response header, or None."""
    h = {k.lower(): v for k, v in (headers or {}).items()}
    eid = h.get("odata-entityid") or ""
    if "(" in eid and eid.endswith(")"):
        return eid[eid.rindex("(") + 1:-1]
    return None
