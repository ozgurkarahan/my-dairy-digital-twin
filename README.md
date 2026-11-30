[03 · Context, what an agent can read before it answers](https://ozgurkarahan.com/#context)

# My Dairy Digital Twin

**Better records, not better models: follow every pack of cheese from the farms to the customers, so that a dairy knows which packs to call back, and why.**

A proof of concept on synthetic records: the dairy is fictional, the map of Denmark is real. Not a Microsoft product.

## What I am doing, and why

I am building a digital twin of a dairy: a copy, in software, of a fictional cheese plant on the real map
of Denmark, fed with the kind of records a real dairy keeps. In it, every pack of cheese can be followed
back to the farms its milk came from, and forward to the customers who received it.

Why? Because when a food may be unsafe, a dairy has to answer two questions quickly: which packs went the
same way, and which ones it can leave out, with evidence. The answer is in its records, but they are
scattered: cleaning sheets on paper, laboratory results by e-mail, sheets that say where the trimmings went.
When they cannot be joined, the dairy has to withdraw far more than it needs to, or it can miss some. A
better AI model does not fix that; better records do. So I joined the records, let a fixed rule propose the
list, let AI agents read the evidence, and left the decision to a named person.

## One pack of cheese

Take one pack of sliced cheese. The lot code printed on it fits under your thumb. It does not say which
farms filled the tanker, which machine cut the block, or where the trimmings went. Yet that pack has
travelled: from farms, through a dairy, onto pallets and trucks, to the dairy's customers: retailer
distribution centres, wholesalers, food manufacturers and an importer. Where has it been, and which other
packs went the same way?

The film follows one such lot, `L263063A`, through my fictional dairy: from 25 farms, through 12 tanker
runs, 2 silo lots and 3 make-lots, to 26 pallets, 4 trucks and 4 customers.

https://github.com/user-attachments/assets/66883c1e-9707-4fad-b380-f986ee559bc1

> 115 s, silent, captions on screen. Every figure in it is read from the twin's records; the tanker round
> shown is the morning of 2 November, not the round that brought this lot's milk on 20 September.
> Synthetic records, real map (OpenFreeMap, OpenMapTiles, data from OpenStreetMap). Full quality and what
> the film adds to the records: [docs/film/](docs/film/README.md).

## When something is wrong with the cheese

Now suppose, in this fictional example, that a laboratory detects *Listeria monocytogenes* in a swab from
the blade of the slicer that cut it. The dairy must identify the potentially affected lots, including
cheese made from their trimmings, find their customers, and justify every lot it leaves out. But the
laboratory result arrives days after the sampling; production went on meanwhile, and most packs on the
resulting list have already left the dairy.

<p align="center">
  <img src="docs/assets/readme/problem.png" width="100%" alt="The problem, demo alarm A on slicer 3, synthetic records. A timeline: on 29 October at 00:10 the deep clean of slicer 3 ends, signed on a paper sheet; after waiting for the laboratory, on 31 October at 08:00 the negative swab reports arrive and the clean counts as verified; on 1 November at 10:30 a blade swab is taken during production; after waiting for the laboratory again, on 3 November at 15:00 the report says Listeria monocytogenes detected: the alarm. The slicer runs all along, so every lot made on it since the clean is in question. Below, the packs of the 24 listed lots at the alarm: 37,860 in the dairy's cold store, held at once; 18,800 on the dairy's trucks, to call back; 360,480 delivered to 9 customers. These are where the packs are, from the dairy's records, not where contamination was confirmed.">
</p>

The evidence that could narrow the list exists, but not in one place: the cleaning sheet of the machine is
paper, the laboratory's results come by e-mail, the offcut sheet says which trimmings went into which
grated lot. Without those links, the dairy may have to withdraw or recall a much wider range of products,
because it cannot reliably leave any out. Stock still at the dairy is held; a withdrawal stops the products
in the supply chain, and a recall also reaches consumers.

## What I built: better records, a fixed rule, a person who signs

The twin joins those records, and a recall solution on Microsoft Azure runs on top of it. When a laboratory
result raises an alarm, a fixed rule lists the impacted lots, the pallets that carry them and the customers
that received them, in seconds; AI agents read the same evidence and draft; a person signs.

<p align="center">
  <img src="docs/assets/readme/who-decides.png" width="100%" alt="Who decides. Records, as known at a time (cleaning, laboratory, production, despatch), feed the rule, in code, calculated by rule: it lists every lot with its reason. The list goes to the QA manager, decided by a person, who signs each version of the list; a changed list needs a new signature. Six agents, proposed by an agent, read the same records only; they challenge and draft, and their advice goes to the person, never into the list. Four things wait for a named person: what the laboratory's mail says, the first notice to the authority, the signature of the list, and each kind of action, notices included.">
</p>

> [!NOTE]
> **What this is, and what it is not.** Synthetic records: the dairy, its farms, lots, trucks, customers
> and alarms are invented. This repository runs the twin, the rule, the page, the signatures and (with a
> model you choose) the agents on one machine; names are typed and nothing is sent. Microsoft Fabric,
> Teams sign-off and Dynamics 365 recall cases belong to the target design. The rule has a known miss,
> shown [below](#what-the-synthetic-tests-show-and-miss). Not food-safety advice, and not a Microsoft product.

**Read the story:** [the article](https://ozgurkarahan.com/dairy-digital-twin/) (why recalls grow, a real
case, what it is worth) · **See it:** [how a decision is made](#how-a-decision-is-made) ·
[the demo alarm](#the-demo-alarm) · **Check it:** [what the tests show, and miss](#what-the-synthetic-tests-show-and-miss) ·
[architecture](#architecture) · [run it, no model needed](#quick-start)

## How a decision is made

**The groups.** Every lot is *affected* (presumed unsafe), *uncertain* (under assessment) or *clear*: no
evidence against it in the records under the rule, which is not a declaration that the lot is safe. The
three groups are never merged, and the clear lots are documented and signed with the rest. For a positive
swab of a machine, the affected window opens at the last cleaning of that machine verified by negative
swabs: a convention, not proof that the machine was clean, which the person who signs the list signs with
it. For a positive finished pack, the pack's lot is affected, and the lots the records tie to it are held
as *suspect*: on hold and in the scope a person signs, but not listed as affected or uncertain until a swab of the
machine decides. That is the current rule's behaviour, and where it misses
([the known miss](#what-the-synthetic-tests-show-and-miss)).

**What the QA manager signs: a scope version.** The lots in each group, together with the assumptions,
the data snapshot and the engine version behind them. When a lot joins, leaves or changes group, the
signature is no longer in force and the new version has to be signed. Every figure a person sees and every
reading an agent cites is the records as known at a given minute, so a decision can always be shown again
with what its author saw.

<details>
<summary>The six human gates, step by step</summary>

The trace engine proposes; a named person decides. Each gate is code, not an
instruction to a model.

1. **The laboratory e-mail.** Quality Signal proposes the sample a free-text e-mail is about; a person
   confirms or corrects it before any result is registered. A negative not yet confirmed releases nothing.
2. **The hold.** As soon as there is reason to believe a listed lot may be unsafe, its stock in the dairy's
   own cold store goes on an automatic hold: reversible, the QA manager told at once, released only by a
   person.
3. **The investigation** (the first notice, Lot Scoping, then Root-Cause) cannot start until a person
   confirms it.
4. **The scope version** is signed by the QA manager as a hold, a withdrawal or a recall.
5. **The first notice to the authority** goes out at that first reason to believe, after a named approval,
   without waiting for the signed scope. **Every other kind of action** (the update to the authority, the
   customer notices and instructions, for a recall the consumer notice) needs its own named approval, bound
   to the signed version, with every recipient listed.
6. **New evidence** read from free text or a scan can add lots, never remove them, until a person confirms
   it.

No notice or instruction leaves the dairy without a named approval. In this repository nothing is sent at
all: an approval is a recorded decision, and names and roles are typed, not authenticated. Click by click,
with each step's reads: [docs/how-it-works.md](docs/how-it-works.md).

</details>

<details>
<summary>The same steps as a sequence diagram</summary>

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

</details>

<details>
<summary>The six agents and the Incident Supervisor: what each may and may not do</summary>

Six agents advise; the Incident Supervisor, which is code, starts them one job at a time and checks what
they say. Agents read only the named reads of the MCP server: no query tool, no writing tool. A statement
that quotes a value absent from the readings it cites is refused and recorded as refused. Each run is
recorded whole (prompt, tool calls and answers, raw answer, kept findings, refusals) and can be shown again
without a model ([agents/README.md](agents/README.md)).

| Agent | What it may do | What it may not do | Guardrail |
|---|---|---|---|
| **Incident Supervisor** (code, not a model) | Start one agent job at a time when a person asks for it; follow the recall procedure's steps; record every run whole | Change a lot list, send anything, decide for a person | Its checks are the guardrail: a statement quoting a value absent from its cited readings is refused and recorded as refused |
| Quality Signal | Read one free-text laboratory e-mail; propose which waiting sample it is about and the result | Register a result, open a case, hold stock | A person confirms or corrects; dropped unless the sample was listed as waiting and each quote is in the e-mail letter for letter |
| Lot Scoping | Challenge the list with findings; propose a change of assumption for a person to sign | Change the list | Every finding cites its tool calls; its lots, ids, times and numbers must be in those readings |
| Root-Cause | Propose likely causes and corrective actions | Touch the lot list | The same checks; an empty answer is valid |
| Regulatory Notification | Draft the first notice to the authority; after a signed withdrawal or recall, the update, one notice per customer and, for a recall, a consumer notice | Send anything; draft for customers or consumers without a signature in force | Dropped when it quotes a number, lot, GLN, date or organism absent from its readings, states a cause, or names a machine or case to customers or consumers |
| Recall Coordination | After a signed withdrawal or recall, draft the instructions per customer and a reconciliation | Send anything; act on a hold | The trace engine's own list per customer is shown under each draft; the same checks |
| Chat (ask the twin) | Answer one question about an open case from the records and the procedures | Change anything; read more than 8 times per question | An answer quoting a time, date, number or record id absent from its cited readings is refused |

</details>

## The demo alarm

Demo alarm A, synthetic: *Listeria monocytogenes* on the blade of slicer 3, sample `S-26-1159`, recorded
on 3 November at 15:00. The same alarm in the dairy in 3D, then on the twin's page, step by step
([play it yourself](#try-the-demo)):

<p align="center">
  <img src="docs/assets/screenshots/07-dairy-3d.png" width="100%" alt="The dairy in 3D at the alarm's clock: the alarm on slicer 3, the 20 affected and 4 uncertain lots in scope, 34 pallets still in the cold store and 347 already gone to 9 customers">
</p>

<table>
<tr>
<td width="50%" valign="top"><img src="docs/assets/readme/panel-what-was-found.png" width="100%" alt="What was found: a swab of the blade of slicer 3, taken on 1 November at 10:30 during production; Listeria monocytogenes detected, first lab test, not confirmed yet; the five earlier findings were all in drain 2 of hall A, not on a machine that touches product"><br><b>1 · What was found.</b> The result, the sample, and the earlier findings: all in a drain.</td>
<td width="50%" valign="top"><img src="docs/assets/readme/panel-how-far.png" width="100%" alt="How far: 24 lots, 20 affected and 4 uncertain, calculated by rule; 37,860 packs held in our cold store, 18,800 on our trucks, 360,480 at customers; sent to 9 customers, with the packs sent to each"><br><b>2 · How far.</b> 24 of 1,000 lots, where their packs are, and the 9 customers.</td>
</tr>
<tr>
<td valign="top"><img src="docs/assets/readme/panel-one-lot.png" width="100%" alt="One lot, L263023A: where its packs are now, from the dairy's own records: 31,520 packs on 27 pallets, all delivered to four customers; the parts add up"><br><b>3 · One lot.</b> <code>L263023A</code>: 31,520 packs on 27 pallets, and where they went.</td>
<td valign="top"><img src="docs/assets/readme/panel-sign-and-approve.png" width="100%" alt="Sign and approve: decided by a person, the scope signed as a withdrawal by the quality manager (demo) at 3 November 15:00; own stock held at once, calculated by rule, with 2 lots holding a hold record"><br><b>4 · Sign and approve.</b> The list signed as a withdrawal; the own-stock hold.</td>
</tr>
</table>

<details>
<summary>The same steps on the map, animated (20 s)</summary>

![The twin's page on the map of Denmark at the alarm: what was found on slicer 3, the 24 lots in their groups, one lot's pallets and where its packs are, the nine customers, then the scope signed as a withdrawal](docs/assets/demo.gif)

Red marks the alarm and where the packs of the listed lots are: in the dairy's cold store, on its trucks and
at its customers' doors. It is not a map of confirmed contamination. Map: OpenFreeMap © OpenMapTiles, data
from OpenStreetMap.

</details>

## What the synthetic tests show, and miss

<p align="center">
  <img src="docs/assets/readme/mock-recalls.png" width="100%" alt="50 mock recalls, synthetic: what the rule caught at the first positive, and what it missed. Swab alarms, 37 of 50 cases: 256 of 256 contaminated lots in the list, 0 missed. Pack alarms, 13 of 50 cases, 82 contaminated lots: 15 in the list, 55 held as suspect in the scope a person signs, 12 classed clear and not held: the miss. Inset: the cause sat on a slicer whose offcuts fed the grater that made the positive grated pack; the rule looked at the grater and the lots its offcut sheet names, not forward on the slicer, so the slicer's other lots were classed clear. Lot Scoping named none of the 12.">
</p>

50 mock recalls (16 November 2026): synthetic histories with a hidden cause, played through the same API
and rule with nobody acting, then compared with the truth.

- **The known miss.** In 3 of the 13 pack alarms the positive pack was grated cheese and the cause sat on
  the slicer that fed the grater. The rule looks at the grater and at the sliced lots named by the pack's
  offcut sheet, not forward on that slicer, so the slicer's other lots were classed clear and not held until
  a swab of the slicer came back positive, 23.4 to 71.9 hours later. Later positives listed 61 of the 67
  contaminated lots not listed at first.
- **The lists are wide.** On swab alarms a median 69 % of the listed lots were not contaminated (37 lists of
  12 to 46 lots, median 24).
- **Cost.** The lot list calls no model. One alarm's agent chain cost a median $0.053 (0.036 to 0.083) over
  11 recorded chains, at list price: not a bill ([docs/evaluation.md](docs/evaluation.md)).
- **What this does not prove.** The contamination model and the rule are both mine, on synthetic data from
  the same model: not detection rates, not field rates. I read the drafts; no food-safety expert did.

Every change passes a gate, and the demo path is checked lot by lot in a browser ([Tests](#tests)).

<details>
<summary>Every figure, with its denominator and its file</summary>

Measured on synthetic data, one model, one developer machine: the demo alarm's timing on 21 November 2026,
the mock recalls on 16 (rule) and 18 November 2026 (agents), the prices at the list price of 21 November 2026.

| What | Figure | Out of | Public file |
|---|---|---|---|
| Demo alarm A, the list | 24 lots: 20 affected, 4 uncertain | 1,000 lots in the records at 3 November 15:00 | `tests/twin/demo/demo_path_expected.json` |
| Alarm A taken in, case opened, list set | 1.1 to 2.7 s | nine runs | printed by `tests/twin/agents/make_alarm_run.py` |
| Contaminated lots missed, swab alarms | 0 of 256 | 37 of 50 mock recalls | `docs/twin-mock-recalls/results-rule-only.json` |
| Not listed as affected or uncertain, pack alarms | 67 of 82 contaminated lots: 55 held as suspect (in the scope a person signs), 12 classed clear | 13 of 50 mock recalls | same file |
| Listed later by another positive | 61 of the 67, after 0.1 to 96 hours (median 24); 6 never | 13 pack alarms | same file |
| Listed lots not contaminated, swab alarms | median 69 % | 37 lists of 12 to 46 lots (median 24) | same file |
| Rule's calculation per mock recall | median 0.73 s (0.25 to 10.7), the machine busy with other work; a quieter run, not kept, gave a median of 0.6 s (0.2 to 2.0) | 50 cases | same file; [docs/evaluation.md](docs/evaluation.md) |
| Lot Scoping, one run | median 154 s (86 to 294), 125,000 input tokens | 50 runs, all completed | `docs/twin-mock-recalls/results-agents.json` |
| Root-Cause, one run | median 115 s (57 to 196), 78,000 input tokens | 50 runs, all completed | same file |
| Rule's misses named by Lot Scoping | 14 of 67, all among the held suspects; 0 of the 12 classed clear | 13 pack alarms | same file |
| Root-Cause's first kept cause names the right machine | 22 of 37 swab alarms, 7 of 13 pack alarms | 50 runs | same file |
| One alarm's agent chain at list price | median $0.053 (0.036 to 0.083); billing every input token as a cache write would bring the highest to $0.099 | 11 chains, from 111 runs recorded 16 to 21 November 2026 | [docs/evaluation.md](docs/evaluation.md) |

The list price was read from the Azure Retail Prices API for the deployment's model (Global Standard,
short context): $0.10 input, $0.01 cached input and $0.50 output per million tokens, before tax and
discounts. The model deployment's capacity is a rate limit, not a purchase; assumed, not verified: the
Foundry resource and project cost nothing when idle.

</details>

## If you are an architect: eight lines worth copying

Wherever a person must sign a list that a system prepared, not only in food:

1. Name the one output a person signs.
2. Write its rule from the written procedure, with a reason for every item.
3. Put two clocks on every row: when it happened, and when it was recorded.
4. Store decisions; calculate answers.
5. Give the agents reading tools only.
6. Check every quotation of an agent against the readings it cites, and show how many you dropped.
7. Keep the steps as data, each with a named role, and tie the signature to a mark of the list.
8. Test with a hidden truth, and count the misses first.

---

## For architects and developers

The rest of this page is the technical path: what runs here and what is the target design, then how to
run the demo, the agents and the tests.

### Architecture

The solution is designed to run on Azure, above the dairy's existing systems: one drawing shows how a decision is made, the other how the records come in and are kept. Product names
and status come from Microsoft Learn; "(preview)" marks a product in preview, and the per-feature status
(some parts of a generally available product are preview) is in
[docs/architecture.md, section 12](docs/architecture.md#12-product-status-microsoft-learn-read-30-november-2026).

#### Decisions, with code and people in charge

<p align="center">
  <img src="docs/assets/architecture-target-decisions.png" width="100%" alt="Decisions in the target design: a rule on each laboratory result starts the Incident Supervisor, which is code; the deterministic trace engine alone sets the list; six agents advise through read-only tools; the QA manager signs each scope version in Teams and approves each kind of action">
</p>

#### In this repository and in the target design

| Part | In the target design | In this repository |
|---|---|---|
| Records, as known at a time | OneLake (Microsoft Fabric), fed by mirroring, copy jobs, streams and scans; a history keeper keeps every version | SQLite records with the time of each event and the time it was recorded; corrections as new rows; a run is a copy of the history with its own ledger |
| The twin | Map and 3D pages over the base, same records, same clock | `frontend/twin.html` on the real map of Denmark; in 3D, `frontend/twin-dairy.html` |
| Trace engine | Deterministic code on Azure Container Apps, the only part that sets lot membership | `backend/twin/twin_rules.py`, behind a Python standard-library API on 127.0.0.1 ([backend/TWIN-API.md](backend/TWIN-API.md)) |
| Read tools for agents | An MCP server of named read tools on Azure Container Apps | A local stdio MCP server, `backend/twin/twin_mcp.py` |
| Incident Supervisor and its gates | A Microsoft Agent Framework workflow on Azure Container Apps | Python code in `agents/twin_agents/` and `backend/twin/` |
| Agents | Foundry Agent Service, each with its own Microsoft Entra Agent ID | `agents/twin_agents/` on the GitHub Copilot SDK for Python, against a model deployment in your own Foundry project (`infra/`), citing the controlled documents of `procedures/` |
| Signature and approvals | Microsoft Teams with Adaptive Cards after Microsoft Entra sign-in | The page, with typed names and roles. Optional: a Teams door (`doors/`, Microsoft 365 Agents SDK, an agent identity blueprint of Microsoft Agent 365, a dev tunnel in preview; not for production) with status cards and one approval, "start the investigation" |
| Recall case | Dynamics 365 Customer Service, written through the Dataverse MCP server | Optional: a reader of one synthetic case in a Dynamics 365 Customer Service sandbox (`backend/dynamics/`), for the chat agent |
| Notices to partners | Azure API Management and the Agent2Agent (A2A) tool | Drafts only; nothing is sent |
| Signed scope versions | Written once to immutable storage for Azure Blob Storage (WORM) | Each run's ledger |
| Screening of the laboratory e-mail | Prompt shields (Azure AI Content Safety) | None; a person confirms every match |

Also in the target design: Fabric Activator reaches the Incident Supervisor through Power Automate or a
Fabric item; Foundry tracing and evaluations, Foundry monitoring (preview) and Azure Monitor Application
Insights watch it run. A part with no code in this repository is design only; the demo needs neither of the
optional connections. The full mapping, with the code paths:
[docs/architecture.md, section 13](docs/architecture.md#13-the-prototype-in-this-repository).

#### Records, as known at any time

![Data: the dairy's systems flow through mirroring, copy jobs, streams and scans into one append-only traceability base in OneLake, which the twin, the trace engine and the MCP server read as known at a time](docs/assets/architecture-target-data.png)

- **The dairy's systems stay where they are.** Their records come to OneLake (Microsoft Fabric) through
  Mirroring for SAP via SAP Datasphere, Link to Microsoft Fabric for Dynamics 365, Mirroring for other
  databases and Data Factory pipelines.
- **Plant events** come from Azure IoT Operations through Azure IoT Hub or Azure Event Hubs into
  Eventstream and Eventhouse; Azure Content Understanding in Foundry Tools reads scanned sheets.
- **A history keeper.** Mirroring keeps only the current state, so change data capture into append-only
  tables, with the time each row was recorded, keeps every version, and every read can be "as known at a
  time". Whether the candidate features on Learn keep the recorded time this design needs is not known
  ([docs/architecture.md, section 3](docs/architecture.md#3-data)).
- **The traceability base** is GS1 EPCIS 2.0 events plus time-keyed tables for cleaning, environmental
  monitoring, maintenance and laboratory results; Graph in Microsoft Fabric holds the genealogy, and Fabric
  IQ ontology (preview) and Digital twin builder (preview) are options to model it.

Every component, its Learn status, the failure domains and the scaling path:
[docs/architecture.md](docs/architecture.md).

### Quick start

You need Git and Python 3.12; tested on Windows 11. The page, the trace engine and the records use the Python standard library only; only the agents call a model.

```powershell
git clone https://github.com/ozgurkarahan/my-dairy-digital-twin; cd my-dairy-digital-twin
python -B tools/bootstrap.py
python -B backend/twin/twin_server.py --port 8766
```

Then open <http://localhost:8766/twin.html>. `tools/bootstrap.py` unpacks the two alarm databases of
`deck/data/records/` after checking their `SHA256SUMS` and builds the synthetic history in `data/twin/`
(several minutes, once); it calls no model and needs no Azure sign-in. The server listens on 127.0.0.1
only. Map tiles come from the internet; without them the page draws the chain alone and says so.

### Try the demo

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

### Run the agents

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
GitHub Copilot account signed in on the machine ([agents/README.md](agents/README.md)). "Run live", "Ask"
and the draft buttons of the page start one agent each. Approving "Start the investigation" records the
person's decision and starts nothing; the chain (the first notice, Lot Scoping, then Root-Cause) is one more
call, refused until that decision exists
([docs/how-it-works.md](docs/how-it-works.md#the-agents-place)).

### Tests

```powershell
python -m pip install -r requirements-dev.txt
python -m playwright install chromium
$env:TWIN_TEST_OUT = "$HOME\twin-test-out"                # outside any synced folder
python -B tests/gate.py fast                              # every change
python -B tools/bootstrap.py --test-fixtures              # once: the fixture databases of the merge gate
python -B tests/gate.py reads record                      # once, on a known-good tree
python -B tests/gate.py merge                             # before a merge
```

`fast` runs the patch guard, compile, lint, the page build check and the quick groups, the trace engine's
among them. `merge` adds the server and agent groups, a byte-for-byte comparison of the page's reads with a
recorded set, and `tests/twin/demo/demo_path_check.py`, which follows alarm → lots → pallets → customers in
a browser and compares every lot, pallet and customer with `tests/twin/demo/demo_path_expected.json`, never
recorded again to make a check pass. Ports, groups and what each mode runs: [tests/README.md](tests/README.md).

## Where it stops

- **The approach.** The window rests on a signed convention: a negative swab after cleaning does not
  prove that the machine was clean. On pack alarms of grated cheese the rule can class contaminated lots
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

## About

**Real places, fictional dairy.** The map, its towns and its roads are real: OpenStreetMap data served by
OpenFreeMap, road lines from OpenStreetMap through the public OSRM routing service, farm sites from
OpenStreetMap near the centres of real villages found with Nominatim. Everything placed on that map is
fictional: the dairy, its farms, their names and herds, the milk, the lots, the trucks, the customers and
the alarms. The dairy is placed near Fredericia for the map and is not any company's plant; the customers
are generic and no real company is named ([THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md)).

**References in code.** Comments in the code cite issue numbers (a hash sign and a number) and working
notes of the private repository where this was developed; that tracker and those notes are not public. I
kept the comments as they are, so that the published code is the code that was tested.

<details>
<summary>Repository map</summary>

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

</details>

**Related work.**

- **[DocWiki](https://github.com/ozgurkarahan/docwiki)**: messy documents turned into a wiki humans can browse and agents can trust, cited to the page.
- **[Salesforce meta-tool identity propagation](https://github.com/ozgurkarahan/salesforce-meta-tool-identity-propagation)**:
  one Microsoft Foundry agent in Teams acts across systems of record, always as the signed-in user.
- **[Oz Radio](https://github.com/ozgurkarahan/oz-radio)**: AI avatars that present, narrate and podcast your decks.

**Licence and notices.** Code and documents: [MIT](LICENSE). Libraries, 3D models, textures, map data and
road lines keep their own terms ([THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md)); what derives from
OpenStreetMap is under the Open Database License. Trademarks belong to their owners, who do not endorse
this project.

---

Created by [Ozgur Karahan](https://github.com/ozgurkarahan), an AI Solution Engineer at Microsoft, as a
personal project. I filed it under [03 · Context](https://ozgurkarahan.com/#context), one of five building
blocks for enterprise agents on [ozgurkarahan.com](https://ozgurkarahan.com/): here the agents read the
same records as the trace engine, as known at the same minute.

Personal open-source sample, not a Microsoft product.
