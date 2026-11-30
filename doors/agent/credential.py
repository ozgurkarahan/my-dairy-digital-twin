"""The door's one-day blueprint key: made at start, held in memory only, removed at exit.

Decision: doors/docs/credential.md, Form 2 ("a secret made at each start, in memory only").
The owner's `az` sign-in adds a client secret to the agent identity blueprint (Graph addPassword,
end date at most one day ahead), the door hands it to the Agents SDK through its own process
environment, and removes it (Graph removePassword) at exit. Leftovers of earlier starts (display
name "doors-...") are removed at the next start by sweep().

Where the secret goes, and where it never goes:
- It arrives on the standard output of `az rest`, read through a pipe; it is never written to a
  file, a log line, an exception message or repr(). Request bodies go to `az rest` on its standard
  input (`--body @-`: az core reads "@-" as sys.stdin, checked in azure-cli 2.93.0), so not even
  the request (which holds no secret) is on the process list.
- `az` is started with AZURE_LOGGING_ENABLE_LOG_FILE=false, so its own command log under
  ~/.azure/commands is not written for these calls, and with the door's connection variables
  stripped from its environment.
- A Python str cannot be wiped in place: remove() drops this object's reference (and the copy it
  put in the mapping given to apply_to_environment), which is all Python allows.

Graph addresses (Microsoft Learn, v1.0; all four are documented, none is guessed):
- addPassword:    POST /applications/{id}/microsoft.graph.agentIdentityBlueprint/addPassword
  https://learn.microsoft.com/graph/api/agentidentityblueprint-addpassword?view=graph-rest-1.0
- removePassword: POST /applications/{id}/microsoft.graph.agentIdentityBlueprint/removePassword
  https://learn.microsoft.com/graph/api/agentidentityblueprint-removepassword?view=graph-rest-1.0
- read the list:  GET  /applications/{id}/microsoft.graph.agentIdentityBlueprint ($select allowed)
  https://learn.microsoft.com/graph/api/agentidentityblueprint-get?view=graph-rest-1.0
{id} is the blueprint's object id (not its app id). Unverified until tried: whether the token
`az` gets for Graph carries AgentIdentityBlueprint.AddRemoveCreds.All (credential.md 3.2).

Standard library only. Usage (by the lead, after the owner's yes):
    with OneDayCredential(blueprint_object_id) as key:
        key.sweep(); key.make(); key.apply_to_environment(os.environ, client_id, tenant_id)
        ... run the door ...
"""
import atexit
import datetime as _dt
import json
import os
import re
import shutil
import subprocess
import sys

LIFETIME_HOURS = 24                     # never more than 24: refused above
MAX_LIFETIME_HOURS = 24
NAME_PREFIX = "doors-"                  # our own secrets; any other name is never touched
GRAPH = "https://graph.microsoft.com/v1.0"
BLUEPRINT_PATH = "/applications/{id}/microsoft.graph.agentIdentityBlueprint"
ADD_PASSWORD_PATH = BLUEPRINT_PATH + "/addPassword"
REMOVE_PASSWORD_PATH = BLUEPRINT_PATH + "/removePassword"
LIST_PATH = BLUEPRINT_PATH + "?$select=id,appId,passwordCredentials"
AZ_TIMEOUT_SECONDS = 120

# Connection variables of the Microsoft 365 Agents SDK for Python 1.9.0, read from the installed
# packages in doors\.venv\Lib\site-packages:
# - microsoft_agents/activity/config/_load_configuration.py: load_configuration_from_env() splits
#   each variable name on "__" into nested keys (CONNECTIONS -> SERVICE_CONNECTION -> SETTINGS -> ...).
# - microsoft_agents/hosting/core/authorization/connection_manager.py: reads CONNECTIONS[name]["SETTINGS"],
#   default connection name "SERVICE_CONNECTION".
# - microsoft_agents/hosting/core/authorization/agent_auth_configuration.py: reads AUTHTYPE (default
#   ClientSecret), CLIENTID, TENANTID, CLIENTSECRET; auth_types.py: AuthTypes.client_secret = "ClientSecret".
# Same names in doors/docs/credential.md 3.4 and who-can-reach.md (Learn: Agent 365 testing page).
# USE_AGENTIC_AUTH, CONNECTIONSMAP__* and AGENTAPPLICATION__* are not credentials: the caller sets them.
SDK_PREFIX = "CONNECTIONS__SERVICE_CONNECTION__SETTINGS__"
SDK_AUTHTYPE = SDK_PREFIX + "AUTHTYPE"
SDK_CLIENTID = SDK_PREFIX + "CLIENTID"
SDK_CLIENTSECRET = SDK_PREFIX + "CLIENTSECRET"
SDK_TENANTID = SDK_PREFIX + "TENANTID"
SDK_AUTHTYPE_CLIENT_SECRET = "ClientSecret"

_GUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


class CredentialError(Exception):
    """A plain sentence for the owner. Never holds the secret, never chained to a traceback."""


def _guid(value, what):
    if not isinstance(value, str) or not _GUID.match(value):
        raise CredentialError("The %s must be a GUID." % what)
    return value.lower()


def _utc_now():
    return _dt.datetime.now(_dt.timezone.utc)


def _iso(moment):
    return moment.astimezone(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _graph_error(stderr):
    """'<code>: <message>' from az rest's error text (az prints e.g. 'Bad Request({"error":{...}})')."""
    text = (stderr or "").strip()
    start = text.find("{")
    while start != -1:
        try:
            body, _ = json.JSONDecoder().raw_decode(text[start:])
        except ValueError:
            start = text.find("{", start + 1)
            continue
        err = body.get("error") if isinstance(body, dict) else None
        if isinstance(err, dict):
            code = str(err.get("code") or "no code")
            message = " ".join(str(err.get("message") or "no message").split())
            return "%s: %s" % (code, message[:300].rstrip(". "))
        break
    last = [line.strip() for line in text.splitlines() if line.strip()]
    return " ".join(last[-1].split())[:300].rstrip(". ") if last else "no error text from az"


# ---------------------------------------------------------------- running az (the real runner)

def _find_az():
    """argv prefix for az, by absolute path, never from the current folder.

    shutil.which on Windows tries the current folder first, so the current folder (and any
    relative PATH entry) is taken out of the search path, and the result is checked again.
    On the MSI install az is wbin\\az.cmd, which only runs ..\\python.exe -IBm azure.cli: that is
    called directly, so no cmd.exe parses our arguments.
    """
    here = os.path.normcase(os.path.abspath(os.getcwd()))
    dirs = [d for d in os.environ.get("PATH", "").split(os.pathsep)
            if d and os.path.isabs(d) and os.path.normcase(os.path.abspath(d)) != here]
    found = shutil.which("az", path=os.pathsep.join(dirs))
    if not found or not os.path.isabs(found) or \
            os.path.normcase(os.path.dirname(os.path.abspath(found))) == here:
        raise CredentialError("The Azure CLI (az) was not found on the PATH, outside the working folder.")
    found = os.path.abspath(found)
    python = os.path.join(os.path.dirname(os.path.dirname(found)), "python.exe")
    if found.lower().endswith(".cmd") and os.path.isfile(python):
        return [python, "-IBm", "azure.cli"]
    return [found]


class _AzRunner:
    """runner(args, input_text) -> (exit code, stdout, stderr); args start after 'az'."""

    def __init__(self, hidden_values=None):
        self._prefix = None
        self._hidden = hidden_values or (lambda: ())

    def __call__(self, args, input_text=None):
        if self._prefix is None:
            self._prefix = _find_az()
        env = {k: v for k, v in os.environ.items()
               if not k.upper().startswith("CONNECTIONS__") and v not in self._hidden()}
        env["AZURE_LOGGING_ENABLE_LOG_FILE"] = "false"   # no ~/.azure/commands log for these calls
        env["AZURE_CORE_ONLY_SHOW_ERRORS"] = "true"
        env["AZ_INSTALLER"] = env.get("AZ_INSTALLER", "MSI")
        try:
            done = subprocess.run(self._prefix + list(args), input=input_text, capture_output=True,
                                  text=True, encoding="utf-8", env=env, timeout=AZ_TIMEOUT_SECONDS,
                                  cwd=os.path.dirname(self._prefix[0]))
        except (OSError, subprocess.TimeoutExpired) as exc:
            return 1, "", "az could not be run (%s)." % type(exc).__name__
        return done.returncode, done.stdout or "", done.stderr or ""


# ---------------------------------------------------------------- the one-day key

class OneDayCredential:
    """One client secret on the agent identity blueprint, for one run of the door."""

    def __init__(self, blueprint_object_id, runner=None, clock=None, lifetime_hours=LIFETIME_HOURS):
        self.blueprint_object_id = _guid(blueprint_object_id, "blueprint object id")
        if not isinstance(lifetime_hours, (int, float)) or not 0 < lifetime_hours <= MAX_LIFETIME_HOURS:
            raise CredentialError("The key lifetime must be more than 0 and at most %d hours."
                                  % MAX_LIFETIME_HOURS)
        self.lifetime_hours = lifetime_hours
        self._runner = runner or _AzRunner(lambda: (self._secret,) if self._secret else ())
        self._clock = clock or _utc_now
        self._secret = None
        self.key_id = None
        self.display_name = None
        self.end_date_time = None
        self.foreign = []           # credentials on the blueprint not made by the door (sweep)
        self._applied = []          # mappings apply_to_environment wrote the secret into
        self._atexit = False

    def __repr__(self):
        return "OneDayCredential(blueprint=%s, key_id=%s, holds_secret=%s)" % (
            self.blueprint_object_id, self.key_id, self._secret is not None)

    __str__ = __repr__

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._remove_quietly()
        return False

    # -- Graph calls through az rest

    def _url(self, path):
        return GRAPH + path.format(id=self.blueprint_object_id)

    def _rest(self, method, path, body=None):
        args = ["rest", "--method", method, "--url", self._url(path),
                "--resource", "https://graph.microsoft.com", "--output", "json"]
        text = None
        if body is not None:
            args += ["--headers", "Content-Type=application/json", "--body", "@-"]
            text = json.dumps(body)
        code, out, err = self._runner(args, text)
        return code, out or "", err or ""

    # -- sweep

    def sweep(self):
        """Remove the door's own leftovers ("doors-*"); list the others in .foreign. Returns how many removed."""
        code, out, err = self._rest("get", LIST_PATH)
        if code != 0:
            raise CredentialError("The blueprint's keys could not be read: %s." % _graph_error(err))
        creds = None
        try:
            creds = json.loads(out).get("passwordCredentials")
        except (ValueError, AttributeError):
            pass
        if not isinstance(creds, list):
            raise CredentialError("The blueprint's keys could not be read: the answer had no passwordCredentials.")
        self.foreign = []
        removed, failures = 0, []
        for cred in creds:
            if not isinstance(cred, dict):
                continue
            name = cred.get("displayName") or ""
            key_id = cred.get("keyId")
            if not name.startswith(NAME_PREFIX):
                self.foreign.append({"keyId": key_id, "displayName": name or None,
                                     "endDateTime": cred.get("endDateTime")})
                continue
            if key_id == self.key_id or not isinstance(key_id, str) or not _GUID.match(key_id):
                continue        # our live key, or nothing we can name safely
            rc, _, rerr = self._rest("post", REMOVE_PASSWORD_PATH, {"keyId": key_id})
            if rc == 0:
                removed += 1
            else:
                failures.append("%s (%s)" % (name, _graph_error(rerr)))
        if failures:
            raise CredentialError("%d old door key(s) removed, %d could not be: %s."
                                  % (removed, len(failures), "; ".join(failures)))
        return removed

    def foreign_warning(self):
        """A sentence for the owner when the blueprint holds secrets the door did not make, else None."""
        if not self.foreign:
            return None
        names = ", ".join("%s (ends %s)" % (c["displayName"] or "no name", c["endDateTime"] or "?")
                          for c in self.foreign)
        return ("The blueprint holds %d secret(s) the door did not make and will not touch: %s."
                % (len(self.foreign), names))

    # -- make

    def make(self):
        """Add a one-day secret named doors-<UTC time>; returns the secret text (kept in memory only)."""
        if self.lifetime_hours > MAX_LIFETIME_HOURS or LIFETIME_HOURS > MAX_LIFETIME_HOURS:
            raise CredentialError("The one-day key could not be made: a lifetime above 24 hours is refused.")
        if self._secret is not None or self.key_id is not None:
            raise CredentialError("The one-day key could not be made: a key is already held; remove it first.")
        now = self._clock()
        if now.tzinfo is None:
            raise CredentialError("The one-day key could not be made: the clock gave a time without a zone.")
        name = NAME_PREFIX + now.astimezone(_dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        end = _iso(now + _dt.timedelta(hours=self.lifetime_hours))
        code, out, err = self._rest("post", ADD_PASSWORD_PATH,
                                    {"passwordCredential": {"displayName": name, "endDateTime": end}})
        out_text, out = out, None
        if code != 0:
            raise CredentialError("The one-day key could not be made: %s." % _graph_error(err))
        answer = None
        try:
            answer = json.loads(out_text)
        except ValueError:
            pass            # the parse error is not chained: it would carry the answer text
        out_text = None
        if not isinstance(answer, dict):
            raise CredentialError("The one-day key could not be made: the answer from Graph was not readable.")
        secret, key_id = answer.pop("secretText", None), answer.get("keyId")
        answer = None
        if not isinstance(key_id, str) or not _GUID.match(key_id):
            secret = None
            raise CredentialError("The one-day key could not be made: the answer had no keyId. "
                                  "Run the sweep at the next start to clear any key named %s." % name)
        self.key_id = key_id.lower()
        self.display_name = name
        self.end_date_time = end
        if not isinstance(secret, str) or not secret:
            self._remove_quietly()
            raise CredentialError("The one-day key could not be made: the answer had no secret text.")
        self._secret = secret
        if not self._atexit:
            atexit.register(self._remove_quietly)
            self._atexit = True
        return secret

    # -- hand-over to the SDK

    def apply_to_environment(self, env, client_id, tenant_id):
        """Set the SDK's client-secret connection variables in env (and in env only)."""
        if self._secret is None:
            raise CredentialError("The door's connection could not be set: no key is held; make one first.")
        client_id = _guid(client_id, "blueprint client id")
        tenant_id = _guid(tenant_id, "tenant id")
        env[SDK_AUTHTYPE] = SDK_AUTHTYPE_CLIENT_SECRET
        env[SDK_CLIENTID] = client_id
        env[SDK_TENANTID] = tenant_id
        env[SDK_CLIENTSECRET] = self._secret
        if not any(m is env for m in self._applied):
            self._applied.append(env)

    # -- remove

    def _forget_secret(self):
        for env in self._applied:
            try:
                if self._secret is not None and env.get(SDK_CLIENTSECRET) == self._secret:
                    del env[SDK_CLIENTSECRET]
            except Exception:       # a mapping we cannot change any more: nothing else to do
                pass
        self._applied = []
        self._secret = None

    def remove(self):
        """removePassword for the kept keyId. True if removed, False if nothing was held. Safe to call twice."""
        self._forget_secret()
        if self.key_id is None:
            return False
        code, _, err = self._rest("post", REMOVE_PASSWORD_PATH, {"keyId": self.key_id})
        if code != 0:
            reason = _graph_error(err)
            if "NotFound" not in reason and "No password credential" not in reason:
                raise CredentialError("The one-day key %s could not be removed: %s. It ends %s; "
                                      "the next start's sweep removes it." % (self.display_name, reason,
                                                                             self.end_date_time))
        self.key_id = None
        if self._atexit:
            atexit.unregister(self._remove_quietly)
            self._atexit = False
        return True

    def _remove_quietly(self):
        try:
            self.remove()
        except CredentialError as exc:
            print("[door] %s" % exc, file=sys.stderr, flush=True)
        except Exception as exc:
            print("[door] The one-day key could not be removed (%s)." % type(exc).__name__,
                  file=sys.stderr, flush=True)


# ---------------------------------------------------------------- dry run only

def _dry_run(blueprint_object_id):
    key = OneDayCredential(blueprint_object_id, runner=lambda *_: (1, "", "dry run"))
    now = _utc_now()
    name = NAME_PREFIX + now.strftime("%Y%m%dT%H%M%SZ")
    print("Dry run: nothing is called.")
    print("1. az rest GET  %s" % key._url(LIST_PATH))
    print("   remove every passwordCredential named %s*; list the others as foreign." % NAME_PREFIX)
    print("2. az rest POST %s" % key._url(ADD_PASSWORD_PATH))
    print("   body (on standard input): displayName=%s, endDateTime=%s"
          % (name, _iso(now + _dt.timedelta(hours=LIFETIME_HOURS))))
    print("3. set %s, %s, %s, %s in the door's process environment only."
          % (SDK_AUTHTYPE, SDK_CLIENTID, SDK_TENANTID, SDK_CLIENTSECRET))
    print("4. at exit: az rest POST %s with the kept keyId." % key._url(REMOVE_PASSWORD_PATH))


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--dry-run" not in argv:
        print("Only --dry-run is available: python -m doors.agent.credential --dry-run <blueprint object id>",
              file=sys.stderr)
        return 2
    rest = [a for a in argv if a != "--dry-run"]
    try:
        _dry_run(rest[0] if rest else "00000000-0000-0000-0000-000000000000")
    except CredentialError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
