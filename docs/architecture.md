# Architecture

This page describes the solution as it will be delivered on Azure: the dairy's records feed a deterministic trace engine, agents advise, and named people sign and approve. The dairy is fictional and every figure about it is synthetic. Section 13 maps each part of the architecture to the code in this repository that demonstrates it; a figure measured on that prototype says so and names its file.

Labels on this page: **measured** (from a recorded run or read-back; the file or the tool is named), **derived** (worked out from measured figures), **assumed** (taken as true without a check here) and **not known**. Product names and their status come from Microsoft Learn pages read on 30 November 2026 (section 12); "preview" is written after a product wherever its page says so.

## 1. The solution in one paragraph

When a laboratory result arrives, the solution lists the impacted lots, the pallets that carry them and the customers that received them. The dairy follows its product to the customer's door (a retailer, a wholesaler, a food manufacturer or an importer), not to the consumer; for consumers it publishes the product, its barcode, the lot code and the date. The dairy's systems feed OneLake in Microsoft Fabric, where a history keeper keeps every version of every record, so that every read is "as known at a time". A deterministic trace engine reads that history and is the only part that sets lot membership, in three groups that are never merged: affected, uncertain and clear. An Incident Supervisor, written as code, opens the incident, runs the trace engine, holds the listed lots in the dairy's own warehouses and enforces every human gate. Six agents on Foundry Agent Service read the same records through named read tools and return opinions and drafts; none of them can change the list. A named person, signed in with Microsoft Entra ID, signs each scope version in Microsoft Teams and approves each kind of action; only then does the Supervisor write the cases in Dynamics 365 Customer Service and send the approved messages to partners. How one alarm moves through the prototype is in [How it works](how-it-works.md).

## 2. Design rules

1. **Only the trace engine sets lot membership.** It detects, scopes and traces, deterministically, on Azure Container Apps. Its three groups are never merged: affected (presumed unsafe), uncertain (under assessment) and clear (no evidence, documented and signed). Agents, the graph and the ontology can explain or question a list; they never change it.
2. **Every read is "as known at a time".** Mirroring keeps only the current state of a source, so a history keeper captures every change into append-only tables, each row with the time it was recorded; a correction or a deletion is a new row. A scope version is the assumptions, the data snapshot, the engine version and the resulting lots together, so it can be read again later exactly as it was signed.
3. **One traceability base, on GS1 EPCIS 2.0.** Object, aggregation, transformation, transaction and association events ("shipping" is a business step, not an event type), plus time-keyed tables for cleaning, environmental monitoring, maintenance and laboratory results. Identifiers: GTIN with the lot, SSCC for pallets, GLN for places and parties, GIAI for equipment, and the date on the pack (use-by for a ready-to-eat product that supports Listeria growth).
4. **The Supervisor is code, and so are its gates.** No customer notice without a signed scope version in force; one approval per kind of action, each bound to the exact scope version. Agents read only through an MCP server of named read tools; no agent holds a tool that writes or sends.
5. **At the first reason to believe**, two things happen at once: an automatic internal hold on the listed lots in the dairy's own warehouses (reversible; the QA manager is told at once and alone can release it), and the notice to the food authority with a named sign-off, which does not wait for the scope. Customer notices follow each signed scope version.
6. **Evidence read from free text or a scan can add lots, never remove them,** until a person confirms it.
7. **A person signs in before signing.** The signature and every approval are given in Microsoft Teams with Adaptive Cards (Universal Actions) after Microsoft Entra sign-in, so the name on a decision is an authenticated identity, not typed text.
8. **Nothing leaves the dairy without a person's decision.** The internal hold is the only automatic action, and it stays inside the dairy.

## 3. Data

The dairy's systems stay as they are. Their records reach OneLake through mirroring, copy jobs and streams; the history keeper turns them into an append-only record; the traceability base gives every record one shape and one set of identifiers; the trace engine reads the base as known at a time.

| Part | Building block | What it does here |
|---|---|---|
| Sources | The dairy's existing systems (assumed; which ones it runs is not known): milk intake, SAP S/4HANA, supplier lots (ingredients and packaging), production (MES), CIP logs and slicer cleaning sheets, maintenance (CMMS), the process historian (pasteuriser, cold chain), the laboratory (LIMS), environmental monitoring, the quality management system (holds, deviations, complaints), logistics (WMS, TMS), EDI despatch advice, Dynamics 365 and Dataverse | They stay as they are. Two things are written back: the internal hold, through the warehouse system's own interface (not known which), and the recall cases in Dynamics 365 Customer Service |
| Operational data | Mirroring for SAP via SAP Datasphere (there is no direct S/4HANA connector); Link to Microsoft Fabric for Dynamics 365 and Dataverse; Mirroring for Azure SQL Database, SQL Server, Oracle and Snowflake; open mirroring for other sources; Data Factory pipelines and Copy job for batch copies | Bring each source into OneLake (Microsoft Fabric) without changing it |
| Streams and the plant edge | Azure IoT Operations at the plant; Azure IoT Hub or Azure Event Hubs; Eventstream into Eventhouse | Carry sensor readings and fast events; Fabric Activator rules watch them |
| Scanned sheets | Azure Content Understanding in Foundry Tools | Reads cleaning sheets and other paper records. What it reads is marked as read from a scan, and it can add lots, never remove them, until a person confirms |
| History keeper | Change data capture into append-only tables in a lakehouse in OneLake, each row with the time it was recorded. Candidates on Learn: Copy job change data capture with SCD Type 2, and the mirroring change feeds | Keeps every version. Whether either candidate keeps the recorded time this design needs is not known; Learn lists SCD Type 2 as GA on Fabric's what's-new page and as preview on the CDC page |
| Traceability base | GS1 EPCIS 2.0 events and time-keyed tables | One shape and one set of identifiers for every record |
| Genealogy | Graph in Microsoft Fabric | Lots, pallets, machines and places as nodes; transformations, aggregations and shipments as edges. The trace engine reads it with explicit queries; questions to the graph in natural language through Fabric data agent are preview |
| Business and plant model (options) | Fabric IQ ontology (preview); digital twin builder (Microsoft Fabric) (preview) | Names the entities and draws the plant. The design does not depend on either |
| Questions from people (options) | Fabric data agent; Fabric IQ MCP server | Questions over the base. The Fabric IQ MCP server reads Power BI reports and semantic models only, with the signed-in user's permissions |

```mermaid
flowchart LR
  subgraph SRC["The dairy's existing systems (assumed)"]
    ERP["Milk intake, SAP S/4HANA, supplier lots"]
    PROD["Production (MES), CIP logs, maintenance (CMMS)"]
    HIS["Process historian: pasteuriser, cold chain"]
    QUAL["Laboratory (LIMS), environmental monitoring, quality system"]
    LOG["Logistics (WMS, TMS), EDI despatch advice"]
    SHEETS["Slicer cleaning sheets, on paper"]
    D365["Dynamics 365 and Dataverse"]
    MAIL["Laboratory e-mails"]
  end
  subgraph ING["Into Microsoft Fabric"]
    MIR["Mirroring for SAP via SAP Datasphere, Mirroring, open mirroring"]
    LINK["Link to Microsoft Fabric"]
    CJ["Data Factory pipelines and Copy job"]
    AIO["Azure IoT Operations, then Eventstream"]
    CU["Azure Content Understanding in Foundry Tools"]
  end
  subgraph LAKE["OneLake: the traceability base"]
    HIST[("History keeper: append-only rows, each with the time it was recorded")]
    EH[("Eventhouse")]
    BASE[("GS1 EPCIS 2.0 events and time-keyed tables")]
    GRAPH["Graph in Microsoft Fabric: genealogy"]
    ONT["Fabric IQ ontology and digital twin builder (preview, options)"]
  end
  subgraph READ["Reads the base"]
    TRACE["Trace engine on Azure Container Apps: the only part that sets lot membership"]
    TMCP["MCP server: named read tools for the agents"]
    ACT["Fabric Activator: rules on events"]
    ASK["Fabric data agent, Fabric IQ MCP server (options)"]
  end
  PS["Prompt shields on the e-mail text, then the Incident Supervisor"]

  ERP --> MIR
  PROD --> MIR
  QUAL --> CJ
  LOG --> CJ
  D365 --> LINK
  HIS --> AIO
  SHEETS --> CU
  MIR -->|"change feed or CDC"| HIST
  LINK --> HIST
  CJ --> HIST
  AIO --> EH
  EH --> HIST
  CU -->|"can add lots, never remove them, until confirmed"| HIST
  HIST --> BASE
  BASE --> GRAPH
  BASE -.-> ONT
  BASE -->|"as known at a time"| TRACE
  GRAPH -.->|"genealogy reads"| TRACE
  TRACE --- TMCP
  EH --> ACT
  BASE --> ACT
  BASE -.-> ASK
  MAIL --> PS

  classDef source fill:#f1f3f5,stroke:#868e96,color:#1a1a1a
  classDef preview fill:#fff9db,stroke:#e67700,color:#1a1a1a,stroke-dasharray:2 3
  class ERP,PROD,HIS,QUAL,LOG,SHEETS,D365,MAIL source
  class ONT preview
```

The same flow as a picture: [the data architecture](assets/architecture-target-data.png).

![Data: the dairy's systems flow through mirroring, copy jobs, streams and scans into OneLake, where a history keeper and a GS1 EPCIS 2.0 base keep every version; the trace engine reads the base as known at a time](assets/architecture-target-data.png)

## 4. Decisions

What happens when a laboratory result arrives:

1. **The result reaches the Supervisor.** A result recorded in the laboratory's system arrives as data, and a Fabric Activator rule on it starts a Power Automate flow (or a Fabric item) that calls the Incident Supervisor. The rule has a floor written in code: a positive for any Listeria species on a food-contact surface always raises a signal, whatever an agent says. A result that arrives as an e-mail first passes prompt shields; the Quality Signal agent proposes which waiting sample and result it is about, and a person confirms the match.
2. **The trace engine lists the lots.** The Supervisor opens the incident and asks the trace engine for a first scope version: affected, uncertain and clear lots, the pallets that carry them and the customers that received them.
3. **At once, two things.** The Supervisor places the internal hold on the affected and uncertain lots still in the dairy's own warehouses, and tells the QA manager, who alone can release it. The first notice to the food authority is drafted and goes out after a named sign-off; it does not wait for the scope.
4. **Agents advise.** Lot Scoping challenges the list and names gaps, Root-Cause proposes causes, Regulatory Notification drafts the notices and Recall Coordination drafts the instructions per customer. They read through the MCP server; nothing they return changes the list.
5. **A person signs.** The QA manager signs the scope version in Microsoft Teams after Microsoft Entra sign-in, and chooses how far to go: a hold keeps stock inside the dairy, a withdrawal takes back product that has not reached consumers, and a recall also asks consumers to return or discard it, with a public notice. The signed version is written once to immutable storage.
6. **Each kind of action is approved.** The update to the authority, the customer notices, the instructions to customers and, for a recall, the consumer notice each need their own approval, bound to the signed version.
7. **The Supervisor acts on the approvals.** It writes a parent case for the incident and a child case per customer in Dynamics 365 Customer Service through the Dataverse MCP server, and sends the approved notices and instructions to partners through Azure API Management (A2A). Partners' replies are reconciled lot by lot; a partner that does not record lots works by product and date.
8. **New evidence makes a new version.** A later result or a confirmed scan goes back to the trace engine; the new scope version is signed again, and customer notices follow each signed version.

```mermaid
flowchart TB
  LAB["Laboratory result: Listeria on a food-contact surface, or in a pack"]
  RULE["Fabric Activator rule, then Power Automate"]
  SUP["Incident Supervisor: Agent Framework workflow on Azure Container Apps, gates in code"]
  TRACE["Trace engine: affected, uncertain, clear"]
  SV["Scope version: assumptions, data snapshot, engine version, lots"]
  HOLD["Automatic internal hold on the listed lots in the dairy's own warehouses: reversible, the QA manager told at once"]
  FIRST["Gate: first notice to Fødevarestyrelsen, sent after a named sign-off"]
  AG["Six agents on Foundry Agent Service: opinions and drafts, read only through MCP"]
  SIGN["Gate: the QA manager signs the scope version, Adaptive Card in Microsoft Teams after Microsoft Entra sign-in"]
  WORM[("Signed version written once: immutable storage for Azure Blob Storage")]
  APPR["Gate: one approval per kind of action, bound to that version"]
  CASE["Dynamics 365 Customer Service: parent and child cases, written through the Dataverse MCP server"]
  OUT["Customer notices and partner instructions through Azure API Management and A2A"]
  NEWEV["New evidence: a later result, a confirmed scan"]

  LAB --> RULE --> SUP
  SUP --> TRACE --> SV
  SV -->|"first version, at once"| HOLD
  SUP --> FIRST
  SV --> AG
  AG -.->|"opinions only, never the lot list"| SIGN
  SV --> SIGN
  SIGN -->|"signed"| WORM
  WORM --> APPR
  APPR -->|"approved"| CASE
  APPR -->|"approved"| OUT
  NEWEV --> TRACE

  classDef gate fill:#f3f0ff,stroke:#5f3dc4,color:#1a1a1a,stroke-width:3px
  class FIRST,SIGN,APPR gate
```

The same flow as a picture: [the decision architecture](assets/architecture-target-decisions.png).

![Decisions: a laboratory result reaches the Incident Supervisor, which holds the listed lots, has the first notice signed off and runs the trace engine; agents advise; a signed scope version is stored once, and each kind of action needs its own approval](assets/architecture-target-decisions.png)

| Part | Building block | What it does here |
|---|---|---|
| Rules on events | Fabric Activator, then Power Automate or a Fabric item | Calls the Supervisor when a result meets a rule |
| Incident Supervisor | A Microsoft Agent Framework workflow on Azure Container Apps | Opens the incident, places the hold, runs the trace engine, starts agent runs, checks what they say, holds every gate and acts after approvals. Foundry's own Workflows are preview and retire on 1 December 2026; Learn says to use Microsoft Agent Framework |
| Trace engine | A deterministic service on Azure Container Apps, with an MCP server of named read tools | Sets lot membership and produces scope versions |
| People | Microsoft Teams with Adaptive Cards (Universal Actions) after Microsoft Entra sign-in; a web cockpit behind the same sign-in; agents published to Microsoft 365 Copilot and Teams | The signature and the approvals; questions to the chat agent |
| Signed versions | Immutable storage for Azure Blob Storage (WORM) | Each signed scope version written once |
| Case system | Dynamics 365 Customer Service, written through the Dataverse MCP server | A parent case for the incident and a child case per customer (assumed mapping). A child case cannot have child cases of its own; the Dataverse MCP server's GA tools include `create_record` and `update_record` |
| Partners | Azure API Management (MCP servers, A2A APIs); the Agent2Agent (A2A) tool on Foundry Agent Service | Approved notices and instructions to partners' agents; their replies, reconciled lot by lot. API Management supports A2A agent APIs in its classic and v2 tiers, not in the Consumption tier or in self-hosted and workspace gateways |

## 5. Agents and human gates

Six agents run on Foundry Agent Service (prompt agents or hosted agents) with model deployments in Microsoft Foundry. Each reads only through the trace engine's MCP server.

| Agent | Reads, through the MCP server | Returns | Used by |
|---|---|---|---|
| Quality Signal | One laboratory e-mail, after prompt shields, and the samples waiting for a result | A proposed match: which sample, which result | A person, who confirms or corrects the match |
| Lot Scoping | The scope version and the records it rests on | Findings on the list: gaps, and lots to question, each citing its readings | The QA manager, before signing |
| Root-Cause | The records around the alarm: cleanings, maintenance, earlier findings | Causes and corrective actions to consider; it recommends only | The QA team |
| Regulatory Notification | The scope version, the signed step, and the destination rules, which come from a table, not from the model | Drafts: the first notice and the update to the authority, the customer notices, the consumer notice for a recall | The person who signs each notice off |
| Recall Coordination | The signed scope version and its customers | Drafts of the instructions per customer and of the reconciliation, lot by lot | The approver of instructions; the Supervisor sends them after approval |
| Chat (ask the twin) | An open case's records and the dairy's procedure documents | An answer to one question | People in Microsoft Teams or Microsoft 365 Copilot who may see the case |

Rules for every agent:

- It reads through named read tools only; it holds no tool that writes or sends.
- Every statement names the readings it rests on. The Supervisor refuses a statement that quotes a value, a date, a time or an id absent from the readings it cites.
- Every run is recorded whole with its case: the prompt, every tool call with its answer, the model and the tokens, so it can be shown again without calling a model.
- The screen says who is speaking: calculated by the trace engine, proposed by an agent, or decided by a person.
- Agents work with roles, not names.

Human gates. The Supervisor checks the signed-in person's role against the dairy's approval matrix, a controlled document.

| Gate | Decided by | Bound to | Without it |
|---|---|---|---|
| Confirm the match of a laboratory e-mail | A person in the QA team | The e-mail, and the proposed sample and result | The e-mail waits for a person |
| Release an internal hold | The QA manager alone | The held lots | The stock stays held |
| First notice to the food authority | A named person | The notice text | Nothing goes to the authority |
| Sign a scope version, as a hold, a withdrawal or a recall | The QA manager | The exact scope version | No customer notice, instruction or consumer notice |
| Approve each kind of action | A named approver for that kind | The signed scope version in force | That kind of action is not sent |
| Confirm evidence from free text or a scan that would remove lots | A person | The evidence | The lots stay on the list; such evidence may add lots without confirmation |

## 6. Identity, governance and operations

| Concern | Building block | What it does here |
|---|---|---|
| People | Microsoft Entra ID | Sign-in for Microsoft Teams and the cockpit; every decision carries an authenticated identity and role |
| Agents | Microsoft Entra Agent ID; Microsoft Agent 365 | Each agent has its own agent identity, and Agent 365 lists and governs the agents. Agents with their own user account are a Frontier preview program feature; the design does not use them (assumed to be enough for Teams cards and approvals) |
| Services | Microsoft Entra ID tokens | Keys are disabled on the Foundry resource; services call each other with tokens |
| Secrets | Azure Key Vault | Partner credentials and certificates |
| Signed versions | Immutable storage for Azure Blob Storage (WORM) | A signed scope version cannot be changed or deleted during its retention period |
| Data security | Microsoft Purview (Data Security Posture Management) | Across Microsoft Fabric, Microsoft Foundry and Microsoft 365. Purview's data security policies for Foundry apply to calls made with a user-context token or with explicit user context, so a call the Supervisor makes after an approval carries the approver's context (assumed design) |
| Input safety | Prompt shields (Azure AI Content Safety) | Document-attack detection on the e-mail text, called by the Supervisor; a detected attack goes to a person. Document-attack detection is off by default; guardrails assigned to agents are preview, those on model deployments GA |
| Telemetry | Azure Monitor Application Insights, with OpenTelemetry | The Supervisor, the trace engine, and API Management's MCP traffic |
| Agent quality | Foundry tracing and evaluations; Foundry monitoring (preview) | A trace of every agent run, and evaluations before a new prompt or model goes live. Tracing is preview for workflow agents |

Personal data: operator names on cleaning and maintenance records, named sign-offs and farm data are personal data. Agents work with roles; a name appears only where a sign-off needs it; processing stays in the EU, a requirement of the design: choose a Data Zone (EU) or regional deployment, since a Global Standard deployment may process requests outside the region.

Two more limits from the Learn pages shape the design. Some Foundry features, traces and workflow agents among them, do not yet fully support network isolation, so private networking has to be checked feature by feature. The Fabric IQ MCP server supports neither service principals nor Fabric ontologies and data agents, so the agents keep the trace engine's MCP server as their only read path.

## 7. Scaling path

The unit of work is an incident: one Supervisor workflow with its own state, one trace engine call per scope version, and a few minutes of agent runs.

- **The trace engine** is stateless and reads the history keeper as known at a time, so it scales out on Container Apps. On the prototype's single plant, the calculation took a median of 0.73 s (0.25 to 10.7) over the 50 mock recalls while the machine was busy with other work (`docs/twin-mock-recalls/results-rule-only.json`); a quieter run, not kept in the repository, gave a median of 0.6 s (0.2 to 2.0). Beyond one plant: not measured.
- **Agents take minutes.** On the prototype's 50 mock recalls, Lot Scoping took a median of 154 s (86 to 294) and 125,000 input tokens, and Root-Cause 115 s (57 to 196) and 78,000 (`docs/twin-mock-recalls/results-agents.json`).
- **Model throughput (derived, not measured).** A median Lot Scoping run reads about 49,000 tokens a minute. The prototype's deployment allowed 200,000 tokens a minute, so about four such runs at once would reach its limit. That capacity is a rate limit, not a purchase (`infra/modules/foundry.bicep`); it can be raised within the subscription's quota, or spread over more deployments.
- **Several incidents at once.** Each incident has its own workflow instance; Agent Framework workflows have checkpoint storage, so a stopped instance resumes from its last step (assumed configuration). Agent runs queue per incident. Not measured.

The growth path, each step a design and none measured:

1. **One plant**: its sources mirrored and kept by the history keeper, one trace engine, one Supervisor.
2. **Several incidents at once**: one workflow instance per incident, agent runs queued per incident.
3. **Several plants and countries**: one traceability base for all plants; the destination rules per country in a table; partners connected through API Management.

What does not scale with load: laboratory incubation (about two days to a first presumptive Listeria result; a typical figure, assumed, not measured here), missing shop-floor records, and retailers that do not record lots in their distribution centres. No software shortens the first, no agent can create the second, and the third is why partners can work by product and date.

## 8. Failure domains

| What fails | Effect | What still works |
|---|---|---|
| The model, or Foundry Agent Service | Opinions and drafts arrive late or not at all. A hung model call holds its run until the Supervisor's time limit; on the prototype the runtime waits up to 600 s for one call and tries again up to 5 times, and a job stops at 660 s | The trace engine, the scope versions, the hold, the signature and the approvals: none needs a model |
| A source system, or its mirroring | The history keeper stops receiving changes; a read "as known at" now returns the last recorded state | Each scope version states its data snapshot, so a person sees how old it is; the hold and the first notice do not wait for the scope |
| OneLake or the Fabric capacity | The trace engine cannot read; no new scope version | Signed versions already stored, holds already placed and approvals already given stand |
| Fabric Activator or Power Automate | A laboratory result does not open an incident by itself | A person opens it from the cockpit (assumed design) |
| The Supervisor's container | The incident's workflow pauses | It resumes from its checkpoint (assumed configuration); nothing was sent without an approval |
| Microsoft Teams | Cards and approvals do not reach the QA manager | The web cockpit, behind the same Entra sign-in (assumed second door) |
| Dynamics 365, or the Dataverse MCP server | Cases are not written | Signed versions and decisions stay in immutable storage and in the Supervisor's state; the write is retried with the same key (assumed) |
| API Management, or a partner's agent | An instruction stays pending | A partner that does not record lots works by product and date; the reconciliation shows what is missing |

The design keeps the lot list on the side that has no model: the trace engine reads the history keeper and nothing else.

## 9. Threat model

Two outcomes matter most: a wrong lot list, and an action taken without a person's decision. The controls below aim at those two.

| Threat | Control | What remains |
|---|---|---|
| An agent changes the lot list | No agent holds a tool that writes; only the trace engine sets membership; the Supervisor refuses a statement that quotes a value absent from the readings it cites; evidence can add lots, never remove them, until a person confirms | An opinion can still mislead a person. On the prototype's 13 pack alarms, Lot Scoping's kept findings named 14 of the 67 missed lots, all of them among the held suspects, and none of the 12 the rule called clear (`docs/twin-mock-recalls/results-agents.json`): agent findings inform a decision and never make it |
| An instruction hidden in a laboratory e-mail or a scan | Prompt shields' document-attack detection on the e-mail text, with a detected attack sent to a person; a person confirms every e-mail match; a scan can add lots, never remove them | Learn says the shields are trained and evaluated mainly on English content; how well they work on Danish e-mails is not known |
| A false name signs or approves | Microsoft Entra sign-in for every signature and approval; the role checked against the approval matrix | The dairy has to keep roles current (assumed) |
| A forged message from Teams or from a partner | Token audience, tenant and signature checked; a replayed action carries the same id and is recorded once; partner traffic through API Management with authentication | The sender fields of a channel message are taken as the channel sends them |
| A signed scope version changed afterwards | Immutable storage (WORM) for each signed version; the history keeper only appends | The retention period is a choice the dairy makes (not known) |
| Misuse of the model endpoint | Keys disabled; Microsoft Entra ID tokens only; private networking for each Foundry feature that supports it | Network isolation is partial on Learn's own pages |
| An action sent without a decision | Gates in code; the Supervisor sends only after the approval bound to the exact signed version | A defect in the gate code; the gates have automated tests in the prototype (`tests/`) |
| A partner's acknowledgement is forged | API Management in front of the A2A agent APIs; quantities reconciled lot by lot against what was shipped | The reconciliation is only as good as the partners' own records (not known) |
| Personal data | Microsoft Purview; roles instead of names; processing in the EU | The region is an assumed choice |

## 10. Cost

| Item | Figure | Kind |
|---|---|---|
| One alarm's agent chain on the prototype: the e-mail check, the first notice, Lot Scoping, Root-Cause, then the notices and the instructions after a signature | Median $0.053, from $0.036 to $0.083, over 11 chains and 111 agent runs with tokens, 16 to 21 November 2026 | Measured tokens × list price; not a billed amount |
| The same chains if every input token were billed at the cache-write price | At most $0.099 | Derived ceiling |
| Lot Scoping, one run on each of the prototype's 50 mock recalls | Median 125,000 input tokens and 154 s | Measured (`docs/twin-mock-recalls/results-agents.json`) |
| Root-Cause, one run on each of the 50 mock recalls | Median 78,000 input tokens and 115 s | Measured (same file) |
| The trace engine | No model call, no token | By design; the prototype's demo path calls no model |
| The model deployment | No fixed monthly charge for a per-token (Global Standard) deployment; its capacity is a rate limit, not a purchase | Sourced (`infra/README.md`) |
| The whole architecture, running | Not priced | Not known |

How the price was worked out: the prototype records the input and output tokens of every agent run; the price per million tokens is the list price of the deployment's Global Standard meters, read from the [Azure Retail Prices API](https://learn.microsoft.com/rest/api/cost-management/retail-prices/azure-retail-prices), before tax and without any contract or discount. Output tokens are taken as the runtime reports them, reasoning included (assumed). The cached and written parts of the input are not recorded, so the split is not known: cache reads would lower the figure, cache writes raise it up to the ceiling above. The ledgers of those 111 runs are not in the repository.

What the whole architecture would cost depends on these drivers, none of them priced here:

- Microsoft Fabric capacity. Learn says the compute that mirroring uses to replicate into OneLake is free and mirroring storage is free up to a limit set by the capacity; for SAP, SAP Datasphere Premium Outbound Integration pricing applies on SAP's side. Graph in Microsoft Fabric is billed in capacity units (10 CU-seconds per second of uptime) with a provisioned minimum of 100 GB of storage. Fabric Activator costs only while its rules are running.
- Model tokens in Microsoft Foundry, at the list price per model; Azure Content Understanding in Foundry Tools and prompt shields per call.
- Azure Container Apps for the Supervisor and the trace engine; Azure API Management at a tier that supports A2A agent APIs.
- Dataverse MCP server calls, billed in Copilot Credits; Dynamics 365 Customer Service and Microsoft Agent 365 licences per user.
- Microsoft Purview, Azure Key Vault, Blob storage (Learn says immutable storage adds no capacity charge) and Application Insights ingestion.

## 11. Limits and open points

- The affected window starts at the last cleaning verified by negative swabs at that point. That is a convention a person signs with the scope: a negative swab after cleaning does not prove the machine was clean, and an authority may ask to go further back.
- The rule's known failure mode: on the prototype's 13 pack alarms, it called 12 contaminated lots clear, in 3 of them ([Evaluation](evaluation.md)). A later positive result is new evidence and brings a new scope version.
- The design takes in the environmental monitoring programme, supplier lots, EDI despatch advice and the quality management system as sources; how the dairy records rework and returns is not known.
- The architecture is not priced, and its product choices rest on Learn pages, not on a test of the whole system. The parts that have code are in section 13.
- Several building blocks named here are preview: Fabric IQ ontology, digital twin builder, Foundry monitoring, guardrails assigned to agents, and agents with their own user account. The design does not depend on any of them.

## 12. Product status (Microsoft Learn, read 30 November 2026)

"GA" means the page says generally available; "GA*" means the page carries no preview label.

| Product, as written on this page | Status on Learn | Learn page |
|---|---|---|
| OneLake (Microsoft Fabric) | GA* | https://learn.microsoft.com/fabric/onelake/onelake-overview |
| Lakehouse (Microsoft Fabric) | GA* | https://learn.microsoft.com/fabric/data-engineering/lakehouse-overview |
| Mirroring for SAP via SAP Datasphere | GA; no direct S/4HANA connector | https://learn.microsoft.com/fabric/mirroring/sap |
| Link to Microsoft Fabric (Dynamics 365, Dataverse) | GA | https://learn.microsoft.com/power-apps/maker/data-platform/azure-synapse-link-view-in-fabric |
| Mirroring; open mirroring | GA for the sources named here; some other sources preview | https://learn.microsoft.com/fabric/mirroring/overview ; https://learn.microsoft.com/fabric/mirroring/open-mirroring |
| Data Factory pipelines; Copy job, with change data capture | GA* (pipelines, Copy job); Copy job CDC GA (September 2026); SCD Type 2 GA on the what's-new page, preview on the CDC page | https://learn.microsoft.com/fabric/data-factory/pipeline-overview ; https://learn.microsoft.com/fabric/data-factory/what-is-copy-job ; https://learn.microsoft.com/fabric/data-factory/cdc-copy-job ; https://learn.microsoft.com/fabric/fundamentals/whats-new |
| Eventstream; Eventhouse | GA*; some Eventstream sources preview | https://learn.microsoft.com/fabric/real-time-intelligence/event-streams/overview ; https://learn.microsoft.com/fabric/real-time-intelligence/eventhouse |
| Fabric Activator, with Power Automate | GA* | https://learn.microsoft.com/fabric/real-time-intelligence/data-activator/activator-introduction ; https://learn.microsoft.com/fabric/real-time-intelligence/data-activator/activator-trigger-power-automate-flows ; https://learn.microsoft.com/power-automate/ |
| Graph in Microsoft Fabric | GA (June 2026, announced on the Fabric Updates Blog; no preview label on the overview) | https://learn.microsoft.com/fabric/graph/overview |
| Fabric IQ ontology | Preview | https://learn.microsoft.com/fabric/iq/ontology/overview |
| Digital twin builder (Microsoft Fabric) | Preview | https://learn.microsoft.com/fabric/real-time-intelligence/digital-twin-builder/overview |
| Fabric data agent | GA; graph as a data source and use from Foundry are preview | https://learn.microsoft.com/fabric/data-science/concept-data-agent |
| Fabric IQ MCP server, over Power BI | GA (September 2026); Power BI reports and semantic models only, delegated sign-in only | https://learn.microsoft.com/fabric/iq/connectors/fabric-iq-mcp ; https://learn.microsoft.com/power-bi/ |
| Azure IoT Operations | GA (1.5.x; 1.6.x preview) | https://learn.microsoft.com/azure/iot-operations/overview-iot-operations ; https://learn.microsoft.com/azure/iot-operations/overview-support |
| Azure IoT Hub; Azure Event Hubs | GA* | https://learn.microsoft.com/azure/iot-hub/iot-concepts-and-iot-hub ; https://learn.microsoft.com/azure/event-hubs/event-hubs-about |
| Azure Content Understanding in Foundry Tools | GA (API version 2025-11-01) | https://learn.microsoft.com/azure/ai-services/content-understanding/overview |
| Azure Container Apps | GA* | https://learn.microsoft.com/azure/container-apps/overview |
| Microsoft Agent Framework 1.0, workflows | GA (Python packages released since 1.0.0, April 2026; Go preview). Foundry's own Workflows: preview, retiring on 1 December 2026 | https://learn.microsoft.com/agent-framework/overview/ ; https://learn.microsoft.com/agent-framework/support/upgrade/python-2026-significant-changes ; https://learn.microsoft.com/azure/foundry/agents/concepts/workflow |
| Microsoft Foundry, model deployments (Global Standard) | GA for core scenarios; each feature's status is in Foundry's readiness table | https://learn.microsoft.com/azure/foundry/what-is-foundry ; https://learn.microsoft.com/azure/foundry/concepts/general-availability ; https://learn.microsoft.com/azure/foundry/foundry-models/concepts/deployment-types |
| Foundry Agent Service; hosted agents; MCP tool | GA (agents core, hosted agents); tools GA, each tool with its own label | https://learn.microsoft.com/azure/foundry/agents/overview ; https://learn.microsoft.com/azure/foundry/agents/concepts/hosted-agents ; https://learn.microsoft.com/azure/foundry/agents/how-to/tools/model-context-protocol |
| Agent2Agent (A2A) tool, protocol v1.0 | GA (v1.0); v0.3 preview | https://learn.microsoft.com/azure/foundry/agents/how-to/tools/agent-to-agent |
| Foundry tracing and evaluations; monitoring | Tracing GA for prompt, hosted and external agents, preview for workflow agents; evaluations GA, some evaluators preview; monitoring preview | https://learn.microsoft.com/azure/foundry/observability/concepts/trace-agent-concept ; https://learn.microsoft.com/azure/foundry/how-to/evaluate-generative-ai-app ; https://learn.microsoft.com/azure/foundry/concepts/observability |
| Azure API Management (MCP servers, A2A APIs) | GA; A2A agent APIs in the classic and v2 tiers | https://learn.microsoft.com/azure/api-management/api-management-key-concepts ; https://learn.microsoft.com/azure/api-management/mcp-server-overview ; https://learn.microsoft.com/azure/api-management/agent-to-agent-api |
| Microsoft Teams with Adaptive Cards (Universal Actions) | GA | https://learn.microsoft.com/microsoftteams/ ; https://learn.microsoft.com/microsoftteams/platform/task-modules-and-cards/cards/universal-actions-for-adaptive-cards/overview |
| Publish agents to Microsoft 365 Copilot and Teams | GA (the page now says "Microsoft Copilot") | https://learn.microsoft.com/azure/foundry/agents/how-to/publish-copilot ; https://learn.microsoft.com/copilot/plan/copilot-overview |
| Microsoft Entra ID | GA* | https://learn.microsoft.com/entra/fundamentals/what-is-entra |
| Microsoft Entra Agent ID | GA ("now generally available" on its what's-new page); some features preview | https://learn.microsoft.com/entra/agent-id/what-is-microsoft-entra-agent-id ; https://learn.microsoft.com/entra/agent-id/whats-new-agent-id |
| Microsoft Agent 365 | GA for the Commercial segment (May 2026); agents with their own user account are Frontier preview | https://learn.microsoft.com/microsoft-agent-365/overview ; https://learn.microsoft.com/microsoft-agent-365/developer/identity |
| Dynamics 365 Customer Service and Dataverse, parent and child cases | GA* | https://learn.microsoft.com/dynamics365/customer-service/implement/overview ; https://learn.microsoft.com/dynamics365/customer-service/use/customer-service-hub-user-guide-create-and-manage-parent-and-child-cases |
| Dataverse MCP server | GA tools; preview tools beside them | https://learn.microsoft.com/power-apps/maker/data-platform/data-platform-mcp |
| Microsoft Purview (Data Security Posture Management) | GA* (some setup tasks preview) | https://learn.microsoft.com/purview/data-security-posture-management-learn-about ; https://learn.microsoft.com/purview/ai-azure-foundry |
| Azure Key Vault | GA* | https://learn.microsoft.com/azure/key-vault/general/overview |
| Immutable storage for Azure Blob Storage (WORM) | GA*; no extra capacity charge | https://learn.microsoft.com/azure/storage/blobs/immutable-storage-overview |
| Azure Monitor Application Insights (OpenTelemetry) | GA* | https://learn.microsoft.com/azure/azure-monitor/app/app-insights-overview ; https://learn.microsoft.com/azure/azure-monitor/app/opentelemetry-enable |
| Prompt shields (Azure AI Content Safety) | GA* for user prompt and document attacks; Spotlighting and the tool-response intervention point preview. In Foundry, guardrails on model deployments GA, on agents preview | https://learn.microsoft.com/azure/ai-services/content-safety/concepts/jailbreak-detection ; https://learn.microsoft.com/azure/foundry/guardrails/guardrails-overview |

Named on this page outside the architecture:

| Product | Status on Learn | Page |
|---|---|---|
| Azure Retail Prices API (the source of the list prices) | GA* | https://learn.microsoft.com/rest/api/cost-management/retail-prices/azure-retail-prices |
| Microsoft 365 Agents SDK (the prototype's Teams door) | GA* | https://learn.microsoft.com/microsoft-365/agents-sdk/agents-sdk-overview |
| Dev tunnels (the prototype's Teams door) | Public preview; not for production workloads | https://learn.microsoft.com/azure/developer/dev-tunnels/overview |
| Bicep (the prototype's model deployment as code) | GA* | https://learn.microsoft.com/azure/azure-resource-manager/bicep/overview |
| GitHub Copilot SDK (the prototype's agents) | No product page on Learn. The SDK's repository says it is generally available and is being renamed Microsoft Copilot SDK; Learn has its Agent Framework integration | https://github.com/microsoft/copilot-sdk ; https://learn.microsoft.com/agent-framework/integrations/by-component/agent-services/github-copilot |

Not on Learn (open standards, open-source libraries and other vendors' products): the Model Context Protocol, OpenTelemetry, SQLite, MapLibre GL JS, deck.gl, three.js, OpenFreeMap and OpenStreetMap data, SAP S/4HANA and SAP Datasphere, and the GS1 standards. The licences of what this repository ships are in `THIRD-PARTY-NOTICES.md`.

## 13. The prototype in this repository

The prototype demonstrates the parts that decide the lot list and hold the gates. It runs on one machine over synthetic records, its only Azure resource is one Microsoft Foundry project with one model deployment, and its demo path calls no model. A part of the architecture that has no row below has no code in this repository. The prototype's own limits are in the [README](../README.md), under "Where it stops".

| Part of the architecture | What demonstrates it | Code |
|---|---|---|
| History keeper, reads as known at a time | SQLite records with the time of each event and the time it was recorded; corrections as new rows; every read takes a clock time | `backend/tools/publish_history.py`, `backend/twin/twin_reads.py`, [records-spec.md](records-spec.md) (section 3) |
| Traceability base | Tracking tables with an EPCIS-like shape (what, when, where, why) and GS1 CBV words where one applies; the lot, pallet and machine numbers are the twin's own | `backend/twin/twin_engine.py`, [records-spec.md](records-spec.md) (section 6) |
| Trace engine | The rule: detect, scope, trace | `backend/twin/twin_rules.py` |
| MCP server of named read tools | A stdio MCP server whose tools are the twin's named reads; agents get no other tool | `backend/twin/twin_mcp.py` |
| Incident Supervisor and its gates | Opens the case, follows the recall procedure written as data, starts agent runs, checks every statement against the readings it cites, records every run, holds the gates | `agents/twin_agents/supervisor.py`, `backend/twin/twin_supervisor.py`, `backend/twin/twin_playbook.py`, `backend/twin/recall_procedure.json`, `backend/twin/twin_decisions.py` |
| Scope versions, signatures and decisions | Recorded in each run's ledger with name, role and the door they came through; nothing is sent | `backend/twin/twin_ledger.py`, `backend/TWIN-API.md` |
| Agents | The agents, run locally with the GitHub Copilot SDK against the model deployment; each agent run recorded whole | `agents/twin_agents/`, `agents/README.md`; their runs on the 50 mock recalls: [Evaluation](evaluation.md) |
| Approval matrix and procedures | The dairy's controlled documents | `procedures/` |
| Laboratory e-mail input | A synthetic inbox: the Quality Signal agent proposes the match, a person confirms | `agents/twin_agents/quality_signal.py`, `backend/TWIN-API.md` |
| People in Microsoft Teams | A door on the Microsoft 365 Agents SDK with status cards and one approval; it needs the developer machine and a dev tunnel (preview) | `doors/agent/`, `doors/core/`, `doors/README.md` |
| Case system | A read-only reader of one synthetic recall case in a Dynamics 365 Customer Service sandbox, used by the chat agent when `TWIN_CASE_SOURCE=dynamics` | `backend/dynamics/` |
| Cockpit | The history on the map of Denmark, and the dairy in 3D, from the same records and clock | `frontend/twin.html`, `frontend/twin-dairy.html`, `frontend/README.md` |
| Model deployment as code | One Foundry project with one model deployment, keys disabled | `infra/`, `infra/README.md` |
| Evaluation | Mock recalls on synthetic histories, rule only and with agents | `backend/mock_recalls/`, `backend/mock_recalls_agents/`, [Evaluation](evaluation.md) |
| Tests | The gate before every change and before a merge; the demo path recorded and checked in a browser | `tests/gate.py`, `tests/README.md`, `tests/twin/demo/demo_path_expected.json` |

The decisions behind these choices are recorded in `docs/decision-*.md`.

## 14. Domain basis

These are the rules and facts the design rests on. How recalls work in practice is in the [domain primer](domain-primer.md). This is not food-safety advice.

- **Regulation (EC) No 178/2002** (https://eur-lex.europa.eu/eli/reg/2002/178/oj). Article 18: traceability one step back and one step forward. Article 19: withdrawal, recall and informing the competent authority. Article 14(6): where one item of a batch, lot or consignment is unsafe, the whole of it is presumed unsafe unless a detailed assessment shows otherwise. This is why the trace engine works by lot and why the uncertain group exists.
- **Commission Implementing Regulation (EU) No 931/2011** (https://eur-lex.europa.eu/eli/reg_impl/2011/931/oj): the records each step keeps for food of animal origin. It mandates no GS1 key.
- **Commission Regulation (EC) No 2073/2005** (https://eur-lex.europa.eu/eli/reg/2005/2073/oj), as amended by **Commission Regulation (EU) 2024/2895** (https://eur-lex.europa.eu/eli/reg/2024/2895/oj): from 1 July 2026, Listeria monocytogenes in ready-to-eat food that supports its growth must not be detected in 25 g during the shelf life, unless the producer can demonstrate that 100 cfu/g will not be exceeded.
- **The authority in Denmark.** The notice goes without delay to Fødevarestyrelsen, the Danish Veterinary and Food Administration (its English site, https://www.en.foedevarestyrelsen.dk/, calls it the Danish Veterinary and Food Authority). The authority decides on a notification in the EU's Rapid Alert System for Food and Feed (RASFF, https://food.ec.europa.eu/food-safety/rasff_en).
- **A signal, not proof.** A positive for any Listeria species on a food-contact surface is an indicator, not proof that Listeria monocytogenes is in the product (the Codex Alimentarius guideline CXG 61-2007 on the control of Listeria monocytogenes in foods treats Listeria species as indicators). Slicers are cleaned by hand, not by cleaning in place, so the cleaning sheets are the record.
- **GS1.** EPCIS 2.0 (https://ref.gs1.org/standards/epcis/) and the Core Business Vocabulary 2.0 (https://ref.gs1.org/standards/cbv/); the identifiers GTIN, SSCC, GLN and GIAI are defined in the GS1 General Specifications (https://ref.gs1.org/standards/genspecs/).
- **What a credible design has to take in:** the environmental monitoring programme, ingredient and packaging lots (the suppliers), rework and returns, EDI despatch advice, and the quality management system (holds, deviations, complaints).
