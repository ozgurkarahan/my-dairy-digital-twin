# How it works

How the solution turns a laboratory result into a signed list of lots, pallets and customers, and where
people decide. The second half follows the same steps in this repository's proof of concept, click by
click, with the reads of the API each step makes. Every figure is synthetic.

## From a laboratory result to a signed list

| Step | What happens | Who decides |
|---|---|---|
| 1. The result | A laboratory e-mail reports a result for a sample. A free-text e-mail is first screened by Prompt shields, then the Quality Signal agent proposes the sample it is about | A person confirms or corrects the match before the result is registered |
| 2. The list | The trace engine detects the alarm, sets the scope in three groups and traces every listed lot back to farms and silos and forward to pallets, trucks and customers | Code; nobody edits the list |
| 3. The hold | The listed stock in the dairy's own cold store goes on an automatic, reversible hold, and the QA manager is told at once | A person confirms the hold or releases the stock |
| 4. The investigation | The first notice to the authority is drafted; Lot Scoping challenges the list and Root-Cause looks for the cause | A person confirms its start; nothing runs before |
| 5. The scope version | The list with the assumptions it rests on, the data snapshot and the engine version | The QA manager signs it as a hold, a withdrawal or a recall |
| 6. The actions | The notice to the authority and its update, the customer notices and instructions, a consumer notice for a recall | One named approval per kind of action, every recipient listed |
| 7. New evidence | A later result, or a scanned sheet once read | Code sets the list again; evidence from free text or a scan can add lots, never remove them, until a person confirms it |

In the solution's architecture ([README, Architecture](../README.md#architecture)), the result arrives
through Fabric Activator and Prompt shields, the trace engine and the Incident Supervisor (a Microsoft
Agent Framework workflow whose gates are code) run on Azure Container Apps, the agents run in Foundry
Agent Service, people sign and approve in Microsoft Teams after Microsoft Entra sign-in, and each signed
scope version is written once to immutable storage for Azure Blob Storage (WORM). This repository runs
the same steps on one machine, with its own limits: names are typed, nothing is sent, and no Prompt
shields screen the e-mail ([README, Where it stops](../README.md#where-it-stops)).

## The three groups and the window

The trace engine (`backend/twin/twin_rules.py`) is deterministic: the same records at the same minute
give the same answer. It puts every lot in one group, and the groups are never merged:

| Group | In domain words | What it means here |
|---|---|---|
| Affected | Presumed unsafe | Ran on the alarm machine inside the window, or was grated from the offcuts of an affected lot or while the grater counts as contaminated |
| Uncertain | Under assessment | The records cannot settle it, for example a grated lot with no offcut sheet inside the window that feeds the grater |
| Clear | No evidence against it | Nothing in the records ties it to the alarm: no shared machine inside the window, no recorded offcuts; documented, and signed with the rest |

**The window, for a swab of a machine.** It opens at the end of the last deep clean of that machine that
was verified before the sample was taken, and stays open until now or until a production hold on the
machine, its line or its hall. A deep clean counts as verified only when it is complete and signed step
by step, its pre-start checks are recorded, and its check swabs at every required site (for a slicer:
blade, infeed belt, outfeed chute) are each an explicit negative for *Listeria* spp. Daily cleans never
count. This is a convention: a negative swab after cleaning does not prove that the machine was clean.
The person who signs the list signs the convention with it.

**Grated cheese.** The grater takes offcuts from the slicers. A lot grated from the offcuts of an affected
lot is affected; a grated lot with no offcut sheet, inside the window that feeds the grater, is
uncertain.

**A positive finished pack.** The pack names its lot but not the machine. The lot is affected; the lots
the records tie to it (the other lots of the same machine since its last verified deep clean, and the
lots its offcut sheet names) go on automatic hold as *suspect*, and the engine proposes a follow-up swab
of the machine. Suspect lots stay on hold and are part of the scope a person signs; they become affected only
when a swab of the machine comes back positive.

**What the engine never does by itself.** When later evidence would allow a narrower list (a clean
verified after the alarm) or a clearance (every follow-up sample of a suspect lot back negative), the
engine says so and a person decides. Clear lots made on the alarm machine before the window are marked
"under review by the QA manager".

## The scope version

What a person signs is a scope version: the assumptions, the data snapshot, the engine version and the
resulting lots.

- Each time the scope is set, the case keeps a snapshot: the engine's answer with its windows and their
  stated basis, the trace and the holds, at the minute the records were read (`snapshot_at`). Every read
  is "as known at" that minute, so the snapshot can be read again exactly as it was signed.
- A signature names that snapshot (`scope_version`) and stores a mark, a hash of the lot ids of each
  group.
- A signature stays in force until a lot joins, leaves or changes group, or a later signature replaces
  it; the `decisions` read then says `in_force: false` and why ("the list of lots changed at ...").
- A signature on an old version is refused ("The scope changed at ...; read it again and sign the new
  version").

## Signature and approvals

- **Three steps.** `hold` keeps the stock on hold and asks nothing of customers; `withdrawal` asks the
  customers to block and return; `recall` also tells consumers. Every signature is kept; a later one may
  change the step on the same version.
- **The first notice to the authority** is approved by a named person at the first reason to believe,
  before any signature; it does not wait for the scope.
- **Planned actions after a signature.** The update to the authority, the customer notices and the
  customer instructions; for a recall, the consumer notice. One approval per kind of action, bound to the
  signed version, with every recipient listed.
- **The engine's proposals** (start the investigation, stop the line that carries the alarm machine, take
  a follow-up swab, block lots, confirm the hold of our own stock) wait in "Waits for you": one line and
  one "Approve" per kind.
- **Who decided.** Each decision row holds the action, the target, the name, the role, the time and the
  door it came through (`page`, `teams` or `copilot`). In the solution the name is an authenticated
  Microsoft Entra identity; in this repository names and roles are typed, not authenticated.

## The agents' place

- **Advice and drafts, after a person.** The investigation (the draft of the first notice to the
  authority, skipped when no lot has left the dairy or the scope was signed first; Lot Scoping; then
  Root-Cause) cannot start until a person has confirmed it. Approving "Start the investigation" in
  "Waits for you" records that decision (`POST /api/actions`, action `start-investigation`) and starts
  nothing. The chain is a separate call: `POST /api/agent-jobs` with exactly
  `{"run": "demo-A", "as_of": "2026-11-03T15:00", "agent": "incident-run", "case_id": "CASE/S-26-1159"}`
  and the server's own `Origin`; until the decision exists it is refused with 409 "Nothing is started:
  a person has not confirmed the start of the investigation of this case (RP-01 §4.3)." Like every agent
  job, it needs your own Foundry deployment and an Azure CLI sign-in to its tenant in the server's window
  ([README, Run the agents](../README.md#run-the-agents)).
- **Where the page sends that call.** "Confirm the match and start the investigation", on a free-text
  laboratory e-mail, records the match and the start, then starts the chain; after a signature, "Start
  the drafts" starts it again for the notices and the customer instructions. A free-text e-mail goes
  first to the Quality Signal agent, whose proposed match a person confirms before any result is
  registered.
- **One job at a time.** The Incident Supervisor, which is code, starts each agent; one job runs at a time
  and a job is stopped after 660 s. While an agent reads, the run's clock waits: a call that would move
  it is refused.
- **Read only.** Agents read through the named reads of the MCP server (`backend/twin/twin_mcp.py`); the
  exploratory query tools of that server are never given to them, and no tool writes.
- **Evidence.** Every statement cites the tool calls it rests on. The Supervisor refuses a statement that
  quotes a time, date, number or id absent from those readings, records what it refused, and gives Lot
  Scoping and Root-Cause one chance to correct a refused quote.
- **Recorded whole.** Each run keeps its prompt, every tool call and its answer, the raw answer, the kept
  findings and the refusals, and can be shown again without a model. Contracts:
  [agents/README.md](../agents/README.md); the runs on the 50 mock recalls: [evaluation.md](evaluation.md).
- **One lead in the records.** The synthetic history holds one planted lead for alarm A's cause: the daily
  full clean of slicer 3 on the evening of 31 October stopped early, with its disinfection step not done
  and not signed (`cleaning.deviations` in `backend/twin/twin_assumptions.json`). No agent is told of it.
  It does not change the list: daily cleans never count as verified.

## Nothing leaves without a named approval

- In the solution, a notice or an instruction leaves only after the approval of its kind, bound to the
  signed scope version; customer notices follow each signed version.
- In this repository nothing is sent at all. The API has no notify, recall or delete call: its six record
  writes are `runs`, `intake`, `inbox`, `advance`, `actions` and `agent-runs`, and `agent-jobs` starts or
  stops an agent job. Holds, blocks, releases and new swabs exist only as named-person actions.
- A draft notice is a record in the run's ledger. Under each draft the page shows the engine's own list
  per customer; the records hold no contact point for a customer or a consumer, and no e-mail leaves.
- The Teams door has one write: the approval "start the investigation".

## Follow it in this repository: the demo path

The demo path calls no model and needs no Azure sign-in. Run `python -B tools/bootstrap.py` once and
start the server (`python -B backend/twin/twin_server.py --port 8766`), as in the
[README](../README.md#quick-start). Then make a run with the laboratory result of alarm A:

```powershell
python -B tests/twin/agents/make_alarm_run.py --base http://127.0.0.1:8766 --run demo-A --sample S-26-1159
```

The script makes two calls:

- `POST /api/runs` with `run` and `as_of` `2026-11-03T15:00`: a copy of the history at that minute,
  with its own ledger. Making a run takes tens of seconds.
- `POST /api/intake` with the laboratory's e-mail in three labelled lines: the sample, the result
  ("detected") and one fixed report sentence. The engine runs inside this call: it opens the case, sets
  the lots, traces them and holds the listed lots still in our cold store, awaiting a person.

It prints the case and the counts, `{"affected": 20, "clear": 976, "suspect": 0, "uncertain": 4}`, and
the seconds of each call (the intake took 1.1 to 2.7 s in nine runs on one developer machine on
21 November 2026). Then open <http://localhost:8766/twin.html?run=demo-A&as_of=2026-11-03T15:00&view=customers>
in a window of at least 1600 × 900. Every read carries the run and its clock (`run=demo-A`,
`as_of=2026-11-03T15:00`) and answers with what the records held at that minute, never later. The calls
are described in [backend/TWIN-API.md](../backend/TWIN-API.md).

### 0. The history, then the run

![The history on the map of Denmark before any alarm: the dairy near Fredericia, its member farms and milk rounds, the trucks on the road and the customers](assets/screenshots/01-map.png)

**You open** <http://localhost:8766/twin.html>, without a run. **You see** the synthetic history on the
map of Denmark, in the view "Whole chain": the dairy near Fredericia, its member farms and their milk
rounds, the trucks on the road and the customers, and at the foot the clock and "Synthetic records · No
alarm. 5 findings. No case opened." The history holds no alarm: an alarm exists only when a laboratory
result arrives, as in the run you made.

**You open** the run's address above. The clock shows "Alarm + 0 min", and three tiles sit at the top:
"What was found", "How far" and "Waits for you".

**Reads.** At load of the run, in parallel: `plant`, `alarms`, `customers`, `cases`, `proposals`,
`decisions`, `farms`, `moves`, `lab`, `agent-runs`, `cold-pallets`, `clean-sheets` and `dairy`. Then, for
the alarm: `scope` with the alarm's sample as trigger, `trace` of the affected lots and of every listed
lot, `notice` of the listed lots, and `inbox`.

### 1. What was found

![What was found: Listeria monocytogenes on the blade of slicer 3, sample S-26-1159, the five earlier findings in a drain of hall A, and "What the agents say" with no agent run yet](assets/screenshots/02-alarm.png)

**You click** the tile "What was found".

**You see** "Listeria monocytogenes detected on slicer 3 (blade)", "Sample S-26-1159" and "The 5 earlier
findings were all in drain 2 of hall A". The swab was taken on 1 November at 10:30; the result arrived on
3 November at 15:00. That result is the alarm: nothing about it was prepared by hand. At the foot,
"What the agents say" lists Lot Scoping and Root-Cause, each with "Run live", and "No agent has looked
at this case yet": the demo path runs no agent, and those buttons call a model.

**Reads.** None new: the sheet is drawn from the reads of the load (`alarms`, `lab`, `cases`).

### 2. How far

![How far: the list of 24 lots in their groups, with where the packs are](assets/screenshots/03-lots.png)

**You click** the tile "How far", then "Show the 12 lots" under one of the engine's reasons.

**You see** "24 lots: 20 affected, 4 uncertain" and "The rule's list: 24 lots (20 affected, 4
uncertain)", with the words "Not a signed recall decision". Below: where the packs are (in our cold
store, on our trucks, at customers), the customers, and the reasons grouped, each with its lots.

**Reads.** None new: `scope` gives the groups, each lot's reason and the windows; `notice` gives where
the packs are, in total and per customer; `trace` gives the pallets, the customers and the farms.

### 3. The pallets of one lot

![Follow a lot: the 27 pallet IDs of lot L263023A and where its 31,520 packs are now, customer by customer, with the balance that adds up](assets/screenshots/04-pallets.png)

**You click** the lot `L263023A`, then "Pallet IDs".

**You see** "Lot L263023A", "31,520 packs = 27 pallets" and the 27 pallet IDs, the places they were
delivered to (for example the retailer's distribution centre in Køge), and the balance: "The parts add
up: 31,520 made = 0 in our cold store + 0 on our trucks + 31,520 delivered".

**Reads.** `trace`, `lot-status` and `cold-store` for that lot.

### 4. The customers

![The customers who received the lots, with the packs at their doors](assets/screenshots/05-customers.png)

**You click** "‹ Back to How far", then the first customer of the list.

**You see** "Sent to 9 customers": four retailer distribution centres, two wholesaler warehouses, two
food manufacturers and an importer, with 360,480 packs at customers, 18,800 on our trucks (to call back)
and 37,860 held in our cold store. The click shows that customer on the map: the retailer distribution
centre in Hasselager received 73,960 packs of the listed lots in 3 deliveries, on 63 pallets. The dairy
follows its product to the customer's door, not to the consumer.

**Reads.** None new: `notice` and `customers` from the load.

### 5. Sign the scope

**You click** the tile "Waits for you"; under "Sign the scope" you choose "Withdrawal", type a name
(the pictures use "Quality manager (demo)"; the role offered is QA manager) and click "Sign".

**You see** "Scope signed: Withdrawal by Quality manager (demo), 3 Nov 15:00" on the tile and
"Withdrawal · signed by Quality manager (demo) (QA manager), 3 Nov 15:00" in the sheet, with the list it
signs: "20 affected, 4 uncertain, 0 suspect".

**Write.** `POST /api/actions` with `action` `sign_scope`, the case as `target`, `step` `withdrawal`,
`scope_version` (the case's snapshot time), `name`, `role` and a `request_id`. The page then reads
`decisions` again.

### 6. Approve one kind of action

![After the signature and one approval: the scope signed as a withdrawal by a named person, the own-stock hold on 2 lots approved, and the procedures they follow](assets/screenshots/06-sign-and-approve.png)

**You click** "Approve 2" on "Keep our 2 lots held in the cold store", type a name and a role, and
confirm.

**You see** "Confirm own-stock hold on 2 lots · approved by Quality manager (demo) (QA manager)" under
"Recorded decisions", and the tile counts "26 proposed actions in 4 kinds".

**Write.** One `POST /api/actions` per lot, with the proposal's action, target and id, the name, the role
and a `request_id`.

### 7. Optional: alarm C

Make a second run with `--run demo-C --sample S-26-1164` and open it the same way. The alarm is a
positive finished pack of lot `L263051A`: "8 lots: 1 affected, 7 suspect", "Sent to 8 customers". The
pack's lot is affected; the seven lots the production records tie to it are held as suspect until a swab
of the machine decides.

### The dairy in 3D

![The dairy in 3D at the alarm's clock: the alarm on slicer 3, the 20 affected and 4 uncertain lots in scope, 34 pallets still in the cold store and 347 already gone to 9 customers](assets/screenshots/07-dairy-3d.png)

While the dairy's drawing is in view, a 2D | 3D switch at the top left of the stage shows
`frontend/twin-dairy.html` in its place: the plant drawn with three.js from the same records, on the same
clock. The picture is that page on its own,
<http://localhost:8766/twin-dairy.html?run=demo-A&as_of=2026-11-03T15:00>. It only reads.

### What not to click on the demo path, and how to start again

- These buttons start an agent job that calls a model, for minutes: "Run live", "Draft the first
  notice", "Draft the notices", "Prepare the customer instructions", "Start the drafts" and "Ask", and
  on a laboratory e-mail "Confirm the match and start the investigation". Without a model set up
  ([README, Run the agents](../README.md#run-the-agents)), the job fails and the page says why.
- "Approve" on "Start the investigation" calls no model: it records the decision, and the chain is the
  separate call of [The agents' place](#the-agents-place).
- "Approve 22" on "Block 22 lots" sends one request per lot and records 20: the two lots still being
  packed, `L263073B` and `L263075B`, are refused with "Lot is not visible at this clock". A known limit.
- A signature and an approval write into the run, and no call deletes a run. To start again, stop the
  server, delete the folder `data/runs/demo-A` and make the run again.
- The automated walkthrough of these steps, with one screenshot per step (it needs Playwright with
  Chromium and starts its own server on `TWIN_TEST_PORT`):
  `python -B tests/twin/demo/demo_script_rehearsal.py --shots <folder>`.
