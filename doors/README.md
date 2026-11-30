# The Teams door

The door lets one person reach the twin from a chat in Microsoft Teams. It answers a short, closed list of commands
with Adaptive Cards built from the twin's reads, and it can make one decision: approve the start of the investigation
of a case. The twin it reads is the fictional dairy of this repository: synthetic data only.

**Status: a trial.** Local mode runs on one machine with the Microsoft 365 Agents Playground and has no identity. Real
mode answers in Teams as a Microsoft Agent 365 agent user made from a Microsoft Entra Agent ID blueprint, reached
through a dev tunnel from the developer machine (preview, not for production). Neither mode calls a model.

## What is here

| Path | What |
|---|---|
| `core/twin_client.py` | The door's only way to the twin: a fixed list of reads (GET) of one twin server on `127.0.0.1` or `localhost`, for one run, and one write, `act()` |
| `core/intents.py` | Typed words or a card button give one command from a closed list. Code, not a model |
| `core/cardbase.py`, `core/cards_status.py`, `core/cards_case.py` | The cards: plain dicts in the Adaptive Card format 1.5, built from the twin's answers and nothing else |
| `agent/app.py` | Local mode, for the Microsoft 365 Agents Playground |
| `agent/real.py` | Real mode, in Teams, on the Microsoft 365 Agents SDK |
| `agent/auth.py`, `agent/who.py` | What every request must pass in real mode: the token check, and the one person the door answers |
| `agent/credential.py` | The blueprint's one-day secret: made at start, held in memory, removed at exit |
| `agent/approve.py` | The one write |
| `tests/` | `unittest` suites, a stub twin, and saved answers of the twin on a synthetic run (`tests/fixtures/`) |

`core/` imports the Python standard library only. `agent/` needs the Microsoft 365 Agents SDK for Python.

## What it answers

| Command | Answer |
|---|---|
| `status` | Where the run stands: per open case the sample, the lots by group, the stock held, the customers and packs, the latest signature, the agent runs recorded; a job running now; the laboratory e-mails by state |
| `what waits for me` (or `waiting`) | What needs a person: an e-mail whose proposed match is not yet confirmed, a case with no signature in force, the rule's proposals counted by action |
| `scope` | Every lot of the open case, by group, with its customers. When one card would be too large, the answer is several numbered cards; no lot is left out or cut |
| `mail` (or `inbox`) | The laboratory e-mails and the match the Quality Signal agent proposed |
| a pasted laboratory e-mail | Shown back as it would be kept; nothing is written, nothing is sent to an agent |
| `help` | This list |

- Every statement on a card starts with the page's mark of who speaks: `=` calculated by rule, `?` proposed by rule,
  `~` proposed by an agent, `!` decided by a person. Numbers are copied from the twin's answers, never worked out
  again: on alarm A the cards say 20 affected and 4 uncertain lots, as the page does.
- Text that comes from an e-mail or from an agent is shown as plain text: it can put no link, picture or button on a
  card. A card is at most 25,000 bytes.
- A command is the whole message, compared after trimming and lower-casing; anything else gets the help card.

## The one write

Real mode only, and only with `TWIN_DOOR_TOKEN` set: at least 32 characters, the same value in the twin server's
window and in the door's. "What waits for me" then shows "Approve: start the investigation of <case>" on each open
proposal to start one. The click asks for a confirmation card; only its "Yes, approve" writes: `POST /api/actions`,
action `start-investigation`, `channel` `teams`, `signed_in_as` the sender's display name from Teams, the role
`DOORS_OWNER_ROLE` (default "QA manager"), and a `request_id` made from the click's activity id, so a repeated click
is counted once. The door then reads the decision back and shows what the twin recorded. Typed text never writes.
Without the token the button is not shown. How the twin checks the token and marks a decision "through Teams":
`backend/TWIN-API.md`, section "Wave 5b of the Incident Supervisor".

## The first message

In real mode the door keeps, in memory, the one-to-one conversation the person has opened with the agent since the
door started. It reads the twin's cases every `DOORS_ALARM_SECONDS` (default 20). When a case it has not seen before
appears, it sends a sentence and the status cards to that conversation. The first read is the baseline and sends
nothing; after a restart the person writes to the agent once before the door can send anything.

## What it does not do

- It changes no lot list, signs no scope, approves no planned action and confirms no laboratory match: a named person
  does those on the twin's page.
- It sends no e-mail. A mail notification gets one console line and nothing else.
- It calls no model and stores nothing on disk.
- It answers one person, told by a Microsoft Entra object id and a tenant id, never by a display name or a mail
  address. Any other sender gets no reply, and the twin is not read for it.
- It listens on `127.0.0.1` only and reads only a twin server on the same machine. It never uses ports 8765 and 8766:
  it reads a twin server of its own (default port 8871) with its own runs folder, because two servers must not share
  one.

## Run it

The door has its own interpreter, `doors\.venv`, with the Microsoft 365 Agents SDK for Python:
`microsoft-agents-hosting-aiohttp`, `microsoft-agents-hosting-core` and `microsoft-agents-activity` 1.9.0; real mode
also needs `microsoft-agents-authentication-msal` 1.9.0 and `microsoft-agents-a365-notifications` 2.0.0. These are the
versions I used, pinned with aiohttp and msal in `requirements-doors.txt`:

```powershell
python -m venv doors\.venv
doors\.venv\Scripts\pip install -r requirements-doors.txt
```

First the door's twin, from the repository root:

```powershell
$env:TWIN_RUNS = "$PWD\doors\_out\runs"          # its own runs folder (ignored by git)
$env:TWIN_DOOR_TOKEN = '<token>'                 # optional: only for the one write
python -B backend/twin/twin_server.py --port 8871
```

then, in a second window, a run with alarm A:

```powershell
python -B tests/twin/agents/make_alarm_run.py --base http://127.0.0.1:8871 --run doors-A
```

A token can be made with `python -c "import secrets; print(secrets.token_hex(24))"`. Set the same value in the door's
window; never write it to a file.

**Local mode** (reading only, no identity, no sign-in):

```powershell
doors\.venv\Scripts\python.exe -B -m doors.agent.app
npx agentsplayground start -e http://127.0.0.1:3978/api/messages -c msteams   # where @microsoft/m365agentsplayground is installed
```

Settings: `DOORS_PORT` (default 3978), `DOORS_TWIN_BASE` (default `http://127.0.0.1:8871`), `DOORS_RUN` (default
`doors-A`), `DOORS_PLAYGROUND` (default `http://127.0.0.1:56150`, the only address a reply may go to). Local mode
refuses to start when an identity or real-mode setting is present, and never writes: an approval click gets one
sentence.

**Real mode** needs, beforehand: an agent identity blueprint and an agent user in Microsoft Agent 365, made with the
Agent 365 tools (not part of this repository), whose messaging endpoint is `https://<your-tunnel-host>/api/messages`;
a dev tunnel with anonymous access that forwards to `127.0.0.1:<DOORS_PORT>`; and an Azure CLI (`az`) sign-in that may
add and remove the blueprint's credentials. Then, in the door's window:

```powershell
$env:DOORS_REAL                = '1'
$env:DOORS_BLUEPRINT_APP_ID    = '<blueprint-app-id>'
$env:DOORS_BLUEPRINT_OBJECT_ID = '<blueprint-object-id>'
$env:DOORS_TENANT              = '<tenant-id>'
$env:DOORS_PUBLIC_URL          = 'https://<your-tunnel-host>'
$env:DOORS_OWNER_TENANT        = '<tenant-id>'           # the one person the door answers ...
$env:DOORS_OWNER_OBJECT_ID     = '<your-object-id>'      # ... told by these two ids
$env:DOORS_ALLOWED_CALLERS     = '<caller-app-id>'       # empty: every request is refused and its claims are logged
$env:TWIN_DOOR_TOKEN           = '<token>'               # optional, as above
doors\.venv\Scripts\python.exe -B -m doors.agent.real
```

- The ids are GUIDs; the code has no default for any of them. Start once with `DOORS_ALLOWED_CALLERS` empty: the door
  refuses everything and logs the claims of each request, from which the caller's id (and, for `DOORS_AGENT_IDS`, the
  agent's) can be read. Optional: `DOORS_OWNER_ROLE` (default "QA manager"), `DOORS_AGENT_IDS` (the agent ids a
  request may be addressed to), `DOORS_ALLOW_BOTFRAMEWORK_ISSUER=1` (also accept the Bot Framework issuer),
  `DOORS_ALARM_SECONDS`, and the three twin settings of local mode.
- At start, a missing or wrong setting gives one sentence and the door exits. The door then adds to the blueprint a
  client secret that ends within a day (Microsoft Graph `addPassword`, through `az rest`), gives it to the SDK through
  its own process environment only, and removes it at exit (`removePassword`); a secret left by an earlier start is
  removed at the next one. It requires the SDK's token check (no anonymous access, issuer validation on), listens on
  `127.0.0.1:<DOORS_PORT>`, and posts one request without a token to its own public address: unless that request is
  refused, the door stops.
- Every request must then pass the SDK's token check, the issuer (the tenant's Microsoft Entra issuers), the caller
  (`DOORS_ALLOWED_CALLERS`) and, when set, the recipient (`DOORS_AGENT_IDS`), the reply address
  (`smba.trafficmanager.net` only), and the sender's object id and tenant id. A refused request gets no reply, causes
  no read of the twin, and leaves one console line with the reason, never the text.
- Stop it with Ctrl+C.

Tests, from the repository root (a stub twin on a free local port; no twin server, no model, no sign-in):

```powershell
doors\.venv\Scripts\python.exe -B -m unittest discover -s doors/tests -t .
```

## Where it stops

- A trial: it needs the developer machine, a dev tunnel (preview, not for production) and one person's identity.
- The token proves only that a decision came through the door. It is not an access control: any program on the
  machine can still write to the twin as the page does (`backend/TWIN-API.md`, "Known limits of this proof of
  concept").
- `signed_in_as` is the display name Teams sends, not a user principal name.
- One approval only, the start of an investigation. A planned action cannot be approved from Teams: no read of the
  door gives the signature and the exact drafts that approval needs.
- A console closed with its window's close button does not remove the secret: it lasts until its one-day end, and
  the next start removes it.
- Mail notifications reach the door and are dropped.
