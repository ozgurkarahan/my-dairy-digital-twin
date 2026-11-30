# My Dairy Digital Twin

**[03 · Context](https://ozgurkarahan.com/#context)** · one of five building blocks for enterprise agents · [ozgurkarahan.com](https://ozgurkarahan.com/)

**Trace a dairy alarm to its lots, pallets and customers in seconds. Code sets the list; a named person signs.**

Open-source sample · fictional dairy · synthetic records · MCP

When a laboratory result raises an alarm at a dairy, this solution lists the impacted lots, the pallets
that carry them and the customers that received them, in seconds and from the dairy's own records. A
deterministic trace engine sets the list. Agents read the same records through the named read tools of
an MCP server: they challenge the list, look for the cause and draft the notices, but they cannot change
the list. The QA manager signs the list and approves each kind of action, by name. The dairy follows its
product to the customer's door (retailer, wholesaler, food manufacturer, importer), not to the consumer;
for consumers it publishes the product, the barcode, the lot code and the date on the pack (use-by or best-before).

> **Status: proof of concept on synthetic data.** The dairy is fictional and placed near Fredericia on
> the real map of Denmark; its farms, lots, trucks, customers and alarms are invented. This repository
> runs the core of the solution on one Windows machine, tested on Windows 11 with Python 3.12
> ([What you can run here](#what-you-can-run-here)). Not food-safety advice, and not a Microsoft product.

### The film: one lot, from the farms to the customers
<img width="1151" height="732" alt="image" src="https://github.com/user-attachments/assets/8d0007cb-94c8-4b86-89f4-c05372227868" />

<!-- FILM-PLAYER: GitHub plays a video inside the README only from an uploaded attachment (under 10 MB on this plan). Replace this line with the https://github.com/user-attachments/assets/... link GitHub gives when docs/film/voyage-film-web.mp4 is dropped here in the web editor. -->
[![Play the film: one 150 g pack of sliced cheese, lot L263063A, and the question "Where has this pack been?"](docs/film/poster.png)](docs/film/voyage-film.mp4)

One lot of sliced cheese, L263063A, followed from 25 farms through 12 tanker runs, 2 silo lots and
3 make-lots to 26 pallets, 4 trucks and 4 customers: 115 s, silent, captions on screen. Every figure
in it is read from the twin's records; the tanker round shown is the morning of 2 November, not the
round that brought this lot's milk on 20 September. Synthetic records, real map (OpenFreeMap,
OpenMapTiles, data from OpenStreetMap). Full quality, 1920 × 1080, and what the film adds to the
records: [docs/film/](docs/film/README.md).

### The alarm, in 20 seconds

![The twin's page on the map of Denmark at the alarm: what was found on slicer 3, the 24 lots in their groups, one lot's 27 pallet IDs and where its packs are, the nine customers, then the scope signed as a withdrawal](docs/assets/demo.gif)

- **24 of 1,000 lots in under 3 s.** Demo alarm A, a *Listeria monocytogenes* positive on the blade of
  slicer 3: 20 affected and 4 uncertain lots of the 1,000 in the records, listed 1.1 to 2.7 s after the
  result is taken in (nine runs on one developer machine, 21 November 2026; synthetic).
- **0 of 256 missed, 12 of 82 called clear.** 50 mock recalls on synthetic histories (16 November 2026):
  on the 37 swab alarms the list held all 256 contaminated lots; on the 13 pack alarms it called 12 of
  the 82 clear, the known failure mode, and held 55 more as suspect: on hold and in the signed scope, but not listed as affected or uncertain until a swab decides.
  My model, my rule: not a detection rate (`docs/twin-mock-recalls/results-rule-only.json`).
- **$0.053 per alarm for the agents, nothing for the list.** Median list price of one alarm's agent chain
  over 11 recorded chains, 16 to 21 November 2026 (0.036 to 0.083 USD), not a billed amount; the lot
  list calls no model ([docs/evaluation.md](docs/evaluation.md)).

## What it does

**Alarm, lots, pallets, customers.** A laboratory reports a result for a sample. The trace engine
registers it and, in the same step, detects the alarm, sets the scope and traces each lot back to farms
and silos and forward to pallets, trucks and customers. The listed lots still in the dairy's own cold
store go on an automatic, reversible hold, awaiting a person.

**Three groups, never merged.** Every lot is *affected* (presumed unsafe), *uncertain* (under
assessment) or *clear* (no evidence against it, documented and signed with the rest). For a positive
swab of a machine, the affected window opens at the last cleaning of that machine verified by negative
swabs: a convention, not proof that the machine was clean, which the person who signs the list signs
with it. For a positive finished pack, the pack's lot is affected and the lots the records tie to it are
held as *suspect* until a swab of the machine decides.

**A scope version is what a person signs:** the assumptions, the data snapshot, the engine version and
the resulting lots. The signature keeps a mark of the lots in each group; when a lot joins, leaves or
changes group, the signature is no longer in force and the new version has to be signed. Every figure a
person sees and every reading an agent cites is the records as known at a given minute, so a decision
can always be shown again with what its author saw.

## Architecture

The solution is designed to run on Azure, above the dairy's existing systems: one drawing shows how the
records come in and are kept, the other how a decision is made. "Preview" is written where Learn says so.

### Records, as known at any time

![Data: the dairy's systems flow through mirroring, copy jobs, streams and scans into one append-only traceability base in OneLake, which the twin, the trace engine and the MCP server read as known at a time](docs/assets/architecture-target-data.png)

The dairy's systems stay where they are. Their records come to OneLake (Microsoft Fabric) through
Mirroring for SAP via SAP Datasphere, Link to Microsoft Fabric for Dynamics 365, Mirroring for other
databases and Data Factory pipelines; plant events come from Azure IoT Operations through Azure IoT Hub
or Azure Event Hubs into Eventstream and Eventhouse; Azure Content Understanding in Foundry Tools reads
scanned sheets. Mirroring keeps only the current state, so a history keeper (change data capture into
append-only tables, with the time each row was recorded) keeps every version and every read can be "as
known at a time". The traceability base is GS1 EPCIS 2.0 events plus time-keyed tables for cleaning,
environmental monitoring, maintenance and laboratory results; Graph in Microsoft Fabric holds the
genealogy, and Fabric IQ ontology (preview) and Digital twin builder (preview) are options to model it.

### Decisions, with code and people in charge

![Decisions: a rule on each laboratory result starts the Incident Supervisor; code holds the stock and sets the list; six agents advise; the QA manager signs each scope version in Teams, and each kind of action needs its own approval](docs/assets/architecture-target-decisions.png)

Fabric Activator reaches the Incident Supervisor through Power Automate or a Fabric item. The Supervisor
is code: a Microsoft Agent Framework 1.0 workflow on Azure Container Apps, whose gates are code
(Foundry's own Workflows retire on 1 December 2026). The deterministic trace engine, also on Azure
Container Apps, is the only part that sets lot membership. Agents run in Foundry Agent Service and read
only through the trace engine's MCP server; Prompt shields (Azure AI Content Safety) screen the
laboratory e-mail first. People sign and approve in Microsoft Teams with Adaptive Cards after Microsoft
Entra sign-in; each agent has its own identity in Microsoft Entra Agent ID. Each signed scope version is
written once to immutable storage for Azure Blob Storage (WORM). After an approval, the Supervisor writes
the cases in Dynamics 365 Customer Service through the Dataverse MCP server, and notices reach partners
through Azure API Management and the Agent2Agent (A2A) tool. Foundry tracing and evaluations, Foundry
monitoring (preview) and Azure Monitor Application Insights watch it run. Every component, its Learn
status, the failure domains and the scaling path: [docs/architecture.md](docs/architecture.md).

## The agents

| Agent | What it may do | What it may not do | Guardrail |
|---|---|---|---|
| **Incident Supervisor** (code, not a model) | Start one agent job at a time when a person asks for it; follow the recall procedure's steps; record every run whole | Change a lot list, send anything, decide for a person | Its checks are the guardrail: a statement quoting a value absent from its cited readings is refused and recorded as refused |
| Quality Signal | Read one free-text laboratory e-mail; propose which waiting sample it is about and the result | Register a result, open a case, hold stock | A person confirms or corrects; dropped unless the sample was listed as waiting and each quote is in the e-mail letter for letter |
| Lot Scoping | Challenge the list with findings; propose a change of assumption for a person to sign | Change the list | Every finding cites its tool calls; its lots, ids, times and numbers must be in those readings |
| Root-Cause | Propose likely causes and corrective actions | Touch the lot list | The same checks; an empty answer is valid |
| Regulatory Notification | Draft the first notice to the authority; after a signed withdrawal or recall, the update, one notice per customer and, for a recall, a consumer notice | Send anything; draft for customers or consumers without a signature in force | Dropped when it quotes a number, lot, GLN, date or organism absent from its readings, states a cause, or names a machine or case to customers or consumers |
| Recall Coordination | After a signed withdrawal or recall, draft the instructions per customer and a reconciliation | Send anything; act on a hold | The trace engine's own list per customer is shown under each draft; the same checks |
| Chat (ask the twin) | Answer one question about an open case from the records and the procedures | Change anything; read more than 8 times per question | An answer quoting a time, date, number or record id absent from its cited readings is refused |

Agents read only the named reads of the MCP server: no query tool, no writing tool. Each run is recorded
whole (prompt, tool calls and answers, raw answer, kept findings, refusals) and can be shown again
without a model ([agents/README.md](agents/README.md)); their runs on the 50 mock recalls:
[docs/evaluation.md](docs/evaluation.md).

## The human gates

The trace engine proposes; a named person decides. Each gate is code, not an instruction to a model.

1. **The laboratory e-mail.** Quality Signal proposes the sample a free-text e-mail is about; a person
   confirms or corrects it before any result is registered. A negative not yet confirmed releases nothing.
2. **The hold.** At the first reason to believe, the listed stock in the dairy's own cold store goes on
   an automatic hold: reversible, the QA manager told at once, released only by a person.
3. **The investigation** (the first notice, Lot Scoping, then Root-Cause) cannot start until a person
   confirms it.
4. **The scope version** is signed by the QA manager as a hold, a withdrawal or a recall.
5. **The first notice to the authority** goes out at the first reason to believe, after a named
   approval, without waiting for the signed scope. **Every other kind of action** (the update to the
   authority, the customer notices and instructions, for a recall the consumer notice) needs its own named
   approval, bound to the signed version, with every recipient listed.
6. **New evidence** read from free text or a scan can add lots, never remove them, until a person
   confirms it.

Nothing leaves the dairy without a named approval. In this repository nothing is sent at all: an
approval is a recorded decision, and names and roles are typed, not authenticated.

```mermaid
sequenceDiagram
  autonumber
  participant Lab as Laboratory
  participant Engine as Trace engine (code)
  participant Sup as Incident Supervisor (code)
  participant Agents as Agents (model)
  actor QA as QA manager
  Lab->>Engine: result e-mail, positive for a sample
  Engine->>Engine: list the lots in three groups, trace pallets and customers
  Engine->>Engine: hold our own stock, reversible, awaiting a person
  Engine-->>QA: the alarm, the lots and the proposed actions
  QA->>Sup: confirm the start of the investigation
  Sup->>Agents: named read tools only, one job at a time
  Agents-->>Sup: findings and drafts that cite their readings
  Sup-->>QA: kept statements, refused ones named
  QA->>Sup: sign the scope version as a hold, withdrawal or recall
  QA->>Sup: approve each kind of action, by name
  Note over Engine,QA: No agent changes the lot list. Nothing leaves without a named approval.
```

The demo path in this repository runs steps 1 to 4, 9 and 10, and calls no model.

## How we know the list is right

- **A gate on every change, and the demo path recorded.** `python -B tests/gate.py fast` runs the patch
  guard, compile, lint, the page build check and the quick groups, the trace engine's among them;
  `python -B tests/gate.py merge` adds the server and agent groups, a byte-for-byte comparison of the
  page's reads with a recorded set, and `tests/twin/demo/demo_path_check.py`, which follows alarm → lots
  → pallets → customers in a browser and compares every lot, pallet and customer with
  `tests/twin/demo/demo_path_expected.json`, never recorded again to make a check pass.
- **50 mock recalls** (16 November 2026): synthetic histories with a hidden cause, played through the same
  API and rule with nobody acting, then compared with the truth. Swab alarms: 0 of 256 contaminated lots
  missed. Pack alarms: 67 of 82 not listed as affected or uncertain (55 held as suspect and in the signed scope, 12 called clear); a
  later positive listed 61 of the 67. On swab alarms a median 69 % of the listed lots were not
  contaminated: the lists are wide.
- **The known failure mode.** The 12 lots called clear (3 of the 13 pack alarms) were grated cheese
  contaminated through the slicer that fed the grater. The rule looks at the grater and at the sliced
  lots named by the pack's offcut sheet, not forward on that slicer, so those lots were neither listed
  nor held until a swab of the slicer came back positive, 23.4 to 71.9 hours later.
- **What this does not prove.** The model and the rule are both mine, on synthetic data from the same
  model; these are not detection rates. Method and limits: [docs/evaluation.md](docs/evaluation.md).

## Scoreboard

Measured on synthetic data, one model, one developer machine: the demo alarm's timing on 21 November 2026,
the mock recalls on 16 (rule) and 18 November 2026 (agents), the prices at the list price of 21 November 2026.

| What | Figure | Out of | Public file |
|---|---|---|---|
| Demo alarm A, the list | 24 lots: 20 affected, 4 uncertain | 1,000 lots in the records at 3 November 15:00 | `tests/twin/demo/demo_path_expected.json` |
| Alarm A taken in, case opened, list set | 1.1 to 2.7 s | nine runs | printed by `tests/twin/agents/make_alarm_run.py` |
| Contaminated lots missed, swab alarms | 0 of 256 | 37 of 50 mock recalls | `docs/twin-mock-recalls/results-rule-only.json` |
| Not listed as affected or uncertain, pack alarms | 67 of 82 contaminated lots: 55 held as suspect (in the signed scope), 12 called clear | 13 of 50 mock recalls | same file |
| Listed later by another positive | 61 of the 67, after 0.1 to 96 hours (median 24); 6 never | 13 pack alarms | same file |
| Listed lots not contaminated, swab alarms | median 69 % | 37 lists of 12 to 46 lots (median 24) | same file |
| Rule's calculation per mock recall | median 0.6 s (0.2 to 2.0) | 50 cases, the quietest of three runs | [docs/evaluation.md](docs/evaluation.md) |
| Lot Scoping, one run | median 154 s (86 to 294), 125,000 input tokens | 50 runs, all completed | `docs/twin-mock-recalls/results-agents.json` |
| Root-Cause, one run | median 115 s (57 to 196), 78,000 input tokens | 50 runs, all completed | same file |
| Rule's misses named by Lot Scoping | 14 of 67, all among the held suspects; 0 of the 12 called clear | 13 pack alarms | same file |
| Root-Cause's first kept cause names the right machine | 22 of 37 swab alarms, 7 of 13 pack alarms | 50 runs | same file |
| One alarm's agent chain at list price | median $0.053 (0.036 to 0.083) | 11 chains, from 111 runs recorded 16 to 21 November 2026 | [docs/evaluation.md](docs/evaluation.md) |

## Cost

- **The lot list calls no model.** One alarm's agent chain (the e-mail check, the first notice, Lot
  Scoping, Root-Cause, then the notices and instructions after a signature) cost a median $0.053, from
  $0.036 to $0.083, over 11 recorded chains; billing every input token as a cache write would bring the
  highest to $0.099.
- **List price, not a bill:** read on 21 November 2026 from the Azure Retail Prices API for the
  deployment's model (Global Standard, short context): $0.10 input, $0.01 cached input and $0.50 output
  per million tokens, before tax and discounts. Method and limits: [docs/evaluation.md](docs/evaluation.md).
- **Not priced:** the Azure services of the architecture. The model deployment's capacity is a rate
  limit, not a purchase; assumed, not verified: the Foundry resource and project cost nothing when idle.

## What you can run here

This repository is a proof of concept of the solution, on synthetic data, for one Windows machine with
Python and a browser; only the agents call a model, a deployment in your own Microsoft Foundry project.

- **The twin:** one fictional dairy on the real map of Denmark, played from a synthetic history of farms,
  milk, production, cleaning, laboratory results and deliveries (`frontend/twin.html`; in 3D, `frontend/twin-dairy.html`).
- **The trace engine:** `backend/twin/twin_rules.py`, behind a Python standard-library API on 127.0.0.1
  ([backend/TWIN-API.md](backend/TWIN-API.md)); a run is a copy of the history with its own ledger.
- **The agents:** the Incident Supervisor and the agents above (`agents/twin_agents/`) on the GitHub
  Copilot SDK for Python, reading through a local stdio MCP server (`backend/twin/twin_mcp.py`) and
  citing the controlled documents of `procedures/`.
- **The doors:** a Teams door (`doors/`, Microsoft 365 Agents SDK, an agent identity blueprint of
  Microsoft Agent 365, a dev tunnel: preview, not for production) with status cards and one approval,
  "start the investigation"; a reader of one synthetic recall case in Dynamics 365 Customer Service
  (`backend/dynamics/`) for the chat agent. The demo needs neither.
- **The tests:** a gate for every change, the demo path recorded lot by lot, the mock recalls (`tests/`,
  `backend/mock_recalls/`, `backend/mock_recalls_agents/`); the model deployment as code in `infra/`.

## Quick start

You need Git and Python 3.12. The page, the trace engine and the records use the Python standard library only.

```powershell
git clone https://github.com/ozgurkarahan/my-dairy-digital-twin; cd my-dairy-digital-twin
python -B tools/bootstrap.py
python -B backend/twin/twin_server.py --port 8766
```

Then open <http://localhost:8766/twin.html>. `tools/bootstrap.py` unpacks the two alarm databases of
`deck/data/records/` after checking their `SHA256SUMS` and builds the synthetic history in `data/twin/`
(several minutes, once); it calls no model and needs no Azure sign-in. The server listens on 127.0.0.1
only. Map tiles come from the internet; without them the page draws the chain alone and says so.

## Try the demo

About two minutes, no model and no Azure sign-in. With the server running, make a run with alarm A:

```powershell
python -B tests/twin/agents/make_alarm_run.py --base http://127.0.0.1:8766 --run demo-A --sample S-26-1159
```

It must print `created=True` and `"affected": 20, "clear": 976, "suspect": 0, "uncertain": 4`. Open
<http://localhost:8766/twin.html?run=demo-A&as_of=2026-11-03T15:00&view=customers> (window at least
1600 × 900), then:

1. **What was found:** *Listeria monocytogenes* on the blade of slicer 3, sample `S-26-1159`, 3 November 15:00.
2. **How far:** 24 lots, 20 affected and 4 uncertain, each group with its reason; where the packs are.
3. **One lot:** `L263023A`, then "Pallet IDs": 31,520 packs on 27 pallets, their IDs, where the packs are now.
4. **The customers:** "‹ Back to How far": nine customers (four retailer distribution centres, two
   wholesaler warehouses, two food manufacturers, an importer) and the packs at their doors.
5. **Sign:** "Waits for you", "Sign the scope": choose "Withdrawal", type a name, "Sign".
6. **Approve:** on "Keep our 2 lots held in the cold store", "Approve 2", with a name and a role.

A second alarm, `--run demo-C --sample S-26-1164`, is a positive finished pack: 1 affected lot, 7 held
as suspect. A signature changes the run: to start again, stop the server and delete `data/runs/demo-A`.
The agent buttons call a model. Click by click, with each step's reads: [docs/how-it-works.md](docs/how-it-works.md).

## Run the agents

The agents need a model you control: your own Foundry project with one model deployment from `infra/`
([infra/README.md](infra/README.md)), the role Cognitive Services User on it, and an Azure CLI sign-in
to its tenant. In the window that will run the server, with `AZURE_CONFIG_DIR` if you deployed with one:

```powershell
python -m pip install -r requirements.txt                 # the MCP door runs under the python on PATH
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-agents.txt
az login --tenant '<your tenant id>'                      # the harness asks az for a token; it never signs in
az account set --subscription '<the subscription of your Foundry project>'
$env:TWIN_AGENT_PROVIDER   = 'foundry'
$env:TWIN_AGENT_BASE_URL   = '<the TWIN_AGENT_BASE_URL output of your deployment>'
$env:TWIN_AGENT_DEPLOYMENT = '<your deployment name>'
$env:TWIN_AGENT_MODEL      = '<your model name>'
python -B backend/twin/twin_server.py --port 8766
```

The jobs inherit this window's environment; without the four variables the harness falls back to the
GitHub Copilot account signed in on the machine ([agents/README.md](agents/README.md)).

**How the chain starts.** Approving "Start the investigation" in "Waits for you" records the person's
decision and starts nothing. The chain (the first notice, Lot Scoping, then Root-Cause) is one more
call, refused until that decision exists: exactly these four fields, `as_of` the run's clock, `Origin`
the server's own ([docs/how-it-works.md](docs/how-it-works.md#the-agents-place)).

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8766/api/agent-jobs -ContentType 'application/json' `
  -Headers @{ Origin = 'http://127.0.0.1:8766' } `
  -Body '{"run":"demo-A","as_of":"2026-11-03T15:00","agent":"incident-run","case_id":"CASE/S-26-1159"}'
```

It answers 202 with the job, which `GET /api/agent-jobs?run=demo-A` follows. "Run live", "Ask" and the
draft buttons of the page start one agent each.

## Tests

```powershell
python -m pip install -r requirements-dev.txt
python -m playwright install chromium
$env:TWIN_TEST_OUT = "$HOME\twin-test-out"                # outside any synced folder
python -B tests/gate.py fast                              # every change
python -B tools/bootstrap.py --test-fixtures              # once: the fixture databases of the merge gate
python -B tests/gate.py reads record                      # once, on a known-good tree
python -B tests/gate.py merge                             # before a merge
```

Groups use ports from 8811 and the demo path 8925; 8766 is left for the page you look at.
`python -B tests/run_all.py --list` prints the groups; a browser group that fails under load is run again
alone before it is believed. What each mode runs: [tests/README.md](tests/README.md).

## Where it stops

- **The approach.** The window rests on a signed convention: a negative swab after cleaning does not
  prove that the machine was clean. On pack alarms of grated cheese the rule can call contaminated lots
  clear until a swab of the slicer that fed the grater is positive (12 lots in the mock recalls). The
  Supervisor checks quotes, ids, times and numbers, not reasoning; I read the drafts, no food-safety
  expert did. Only *Listeria* results lead to a response.
- **The evaluation.** One model, one run per case, my own histories and assumptions: no field rates.
- **The proof of concept.** One plant, one process, one agent job at a time; two cases open at once were
  not tried. Names and roles are typed, not authenticated, the signature included. Nothing is sent, and
  the records hold no contact point. No Prompt shields screen the e-mail. Nothing starts an agent by
  itself: each job is a call, and the chain is refused until a person has confirmed the start. A hung
  model call is not cut short (the SDK runtime waits up to 600 s per call; the server stops a job at
  660 s). Two servers must not share a runs folder. Map tiles come from the internet. The Teams door
  needs the developer machine and a dev tunnel (preview, not for production).

## Security and responsible AI

- **Synthetic data only** in this repository: no real company, farm or person is a party in the records.
- **Code sets the list.** Agents have no writing tool; the Supervisor, which is code, writes their
  records and refuses a statement that quotes a value absent from the readings it cites.
- **People decide** at every gate above; each decision keeps its name, role, time and door.
- **No keys.** The model is called with a Microsoft Entra ID token; keys are disabled on the Foundry
  resource, and the harness refuses to start when a key is set.
- **Untrusted input.** A person confirms every match of a laboratory e-mail. In one test, a chat question
  asking to remove a lot was refused by the provider's content filter; the case read stayed the same.

To report a vulnerability, and for the limits of this repository that matter for security:
[SECURITY.md](SECURITY.md).

## Real places

The map, its towns and its roads are real: OpenStreetMap data served by OpenFreeMap, road lines from
OpenStreetMap through the public OSRM routing service, farm sites from OpenStreetMap near the centres of
real villages found with Nominatim. Everything placed on that map is fictional: the dairy, its farms,
their names and herds, the milk, the lots, the trucks, the customers and the alarms. The dairy is placed
near Fredericia for the map and is not any company's plant; the customers are generic and no real
company is named ([THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md)).

## Repository map

| Path | Content |
|---|---|
| `backend/twin/` | The trace engine (`twin_rules.py`), the plant engine, the API server (`twin_server.py` and the modules beside it), the jobs that start agents, the MCP door (`twin_mcp.py`), the recall procedure as data, the assumptions |
| `backend/` (other) | `TWIN-API.md`; `mock_recalls/` and `mock_recalls_agents/`; `dynamics/`; `backend/tools/publish_history.py`, which builds the history |
| `agents/twin_agents/` | The harness, the Incident Supervisor and the agents |
| `frontend/` | `twin.html` (its script is built from `frontend/src/twin-page/` by `tools/page_build.py`), `twin-helper.html`, `twin-dairy.html`, the data scripts, `vendor/`, `models/` |
| `procedures/` | The controlled documents, in Markdown, PDF and Word |
| `deck/sim/`, `deck/data/` | The code of an earlier simulator, three modules of which the twin imports; road lines; the two alarm databases, packed |
| `data/` | The history and the runs, made by `tools/bootstrap.py` and the server; not in git |
| `tests/` | `gate.py`, `run_all.py`, the groups and the recorded demo path |
| `infra/`, `doors/`, `benchmarks/` | Bicep for one Foundry project with one model deployment; the Teams door and its tests; a benchmark against an accepted baseline |
| `tools/` | `bootstrap.py`, `page_build.py`, `three_bundle/` (rebuilds the three.js file), the 3D bake tools |
| `docs/` | How it works, the evaluation, the architecture, the domain primer, decision records, drawings, screenshots, the film (`docs/film/`) |

## Related work

- **[DocWiki](https://github.com/ozgurkarahan/docwiki)**: messy documents turned into a wiki humans can browse and agents can trust, cited to the page.
- **[Salesforce meta-tool identity propagation](https://github.com/ozgurkarahan/salesforce-meta-tool-identity-propagation)**:
  one Microsoft Foundry agent in Teams acts across systems of record, always as the signed-in user.
- **[Oz Radio](https://github.com/ozgurkarahan/oz-radio)**: AI avatars that present, narrate and podcast your decks.

## A note on references in code

Comments in the code cite issue numbers (a hash sign and a number) and working notes of the private
repository where this was developed; that tracker and those notes are not public. I kept the comments
as they are, so that the published code is the code that was tested.

## Licence and notices

Code and documents: [MIT](LICENSE). Libraries, 3D models, textures, map data and road lines keep their
own terms ([THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md)); what derives from OpenStreetMap is under the
Open Database License. Trademarks belong to their owners, who do not endorse this project.

---

Created by [Ozgur Karahan](https://github.com/ozgurkarahan), an AI Solution Engineer at Microsoft, as a
personal project; filed under [03 · Context](https://ozgurkarahan.com/#context) on
[ozgurkarahan.com](https://ozgurkarahan.com/).

Personal open-source sample, not a Microsoft product.
