# Decision: write-back actions in the twin (from reading to acting)

Plan approved on 15 November 2026, and parked the same day before anything was built: the gateway was judged too much for this stage, as it only earns its place once an agent (or a live demonstration) proposes actions. A first build stage was started and stopped before it wrote any file. This note stays as a design for a real deployment. In the digital twin the gateway was replaced by plain action calls on the twin's API, one record per confirmation ([from simulator to digital twin](decision-digital-twin.md)); nothing is sent to any outside system. The four recommendations at the end were accepted the same day. Sources, unverified points and the two reviews are in a research note (not published). Every figure is synthetic.

**Reviewed (15 November):** two independent reviews, one by a food-safety and quality-systems expert, one by a solution architect. Both kept the main idea and found errors, now corrected here. The main ones: a hold is one stock movement, not two mechanisms; an automatic block must be confirmed by a named person; swabs must not wait for an approval; "usage decision" was the wrong word for a release; the live copy as first written would not have worked with the generator; five stages were too many for the time available.

## Context

Until then the design only read: source systems are synced into Microsoft Fabric, a tracking layer sits on top, and a read-only query layer answers "as of" a time. The new point: after an alarm, people and agents must also **act** in the source systems. A wrong read gives a wrong answer; a wrong write changes the plant. This plan says which actions exist, who may trigger each, how a write travels and comes back into the read path, how the twin mocks it, and a small first slice.

**Decided on 15 November:** every write goes to a mock system through a mock API shaped like the real one; nothing real is ever called. The dairy does not call the carrier for pallets that have left the gate: they are covered by the customer notice.

## The idea in one picture

**Propose → approve → write → read back.**

1. **Propose.** An agent or a person asks for an action. The proposal is kept in an **action ledger**, a separate audited store. It is not a record of any source system ("what an agent proposes stays outside the database").
2. **Approve.** A named person with the right role signs on the screen. The signature is a decision: a record in the quality system at the signature time.
3. **Write.** One gateway sends the action to the source system through that system's own interface. The source system writes its own record (for example a stock movement with its document number).
4. **Read back.** The new record returns through the normal sync into the tracking layer. The action is **confirmed** only when it is seen there.

## 1. Action catalogue (real practice, in the order of a real event)

| No. | Action | System and real interface | Who | Undo | What goes wrong |
|---|---|---|---|---|---|
| 1 | Stop the line | A person stops it on the floor. The production system records a hold on the order. No plant stops a line remotely on a quality alarm | Shift lead alone | Restart after clearance | Not recorded |
| 2 | Open the recall case | Quality system: quality notification (SAP type Q3, internal problem) with tasks | Agent alone | Close only | Duplicate case |
| 3 | Block own stock | ERP: **one** stock movement, 344 (unrestricted to blocked), with a material document. Covers finished packs in the cold store **and** offcuts, rework and half-finished product of the hall. Plus a goods-issue block on open deliveries and pallets waiting at the dock | Agent alone, under a signed standing procedure; a named person confirms within 60 minutes (see section 2) | Yes: movement 343 | Pallet already picked: pull it back from the dock. Already past the gate: action 8 |
| 4 | Tag out the machine | Maintenance: equipment status "not available" until the deep clean is verified | Agent alone (same procedure) | Yes, on verified clean | Restart on a tagged machine |
| 5 | Follow-up swabs | The sampling plan after a positive is in the written procedure. Staff take the swabs; the system registers the urgent order at the contract lab | Agent alone registers; people take the swabs | Not needed | Wrong sites; order not received |
| 6 | First notice to the food authority | Contact form on the authority's site, duty phone out of hours. No API | Person alone; agent drafts | No; a later notice corrects | Late; incomplete |
| 7 | Sign the scope: withdraw or recall | Quality system: decision with its lots, bound to one scope version. The batch status goes to **restricted** here, not at the hold | Named signature. Agent prepares | New version only | Signing a stale scope |
| 8 | Customer notices, authority update | E-mail following the GS1 recall data set; receipt logged per customer. Includes pallets on the road or delivered | Agent sends **after** signature 7, same scope version | No; a new version corrects | No receipt: phone follow-up |
| 9 | Order a deep clean or a repair | Maintenance work order; sanitation order | Agent proposes; sanitation or maintenance lead approves | Cancel before work starts | Clean not verified by a swab |
| 10 | Release held stock | ERP: movement 343 (blocked to unrestricted). The gateway refuses it while any linked lab result is pending or presumptive | Named signature. Agent may propose, with the evidence | Only until the stock ships | Released too early |
| 11 | Tell the certification body | Within three working days. No API | Person alone | — | Forgotten |

The transport system is read only: it tells which trucks carry which pallets.

## 2. Who acts: four levels, in a table, enforced in code

| Level | Rule | Actions |
|---|---|---|
| **A. Agent alone** | Only inside the dairy, reversible, makes things safer, and written in a signed standing procedure | 2, 3, 4, 5 |
| **B. Agent proposes, a manager approves** | Costs money; can be cancelled | 9 |
| **C. Named signature** | Leaves the dairy, or makes stock sellable again | 7, 8, 10 |
| **D. Person only** | Physical acts, phone calls, forms. The system records that they happened | 1, 6, 11 |

- The level of each action is a row in a **policy table**, not a sentence in a prompt. An agent has **no tool** that executes a level C action.
- **Blocking is easy, releasing is hard.** That is the safety argument.
- **Level A is not "unsigned".** The agent posts the block as a containment action of the case. A named person must then sign the hold decision within 60 minutes. If nobody signs, it goes up the line; the stock **stays blocked**. What an auditor will ask for is kept: the procedure, the version of the rule that ran, the lab result that triggered it, the lots and kilograms touched, when the person was told, when they confirmed.
- **A signature records:** the person (a synthetic user id and name), the role held at that time (with deputies for nights and weekends), a fresh login at the moment of signing, the server time, the meaning ("approved"), and a fingerprint of exactly what was shown (action, lots, quantities, scope version). A rejection needs a reason. If the content changes after signing, nothing is sent.

## 3. Architecture

**One action gateway; behind it one small adapter per source system.** Agents and the screen both go through the gateway. Nothing else writes.

- **One gateway:** one place for the policy table, approvals, limits, the ledger and the stop switch. **One adapter per system:** narrow named tools ("block lot"), never "run SQL".
- **Beside the read path.** The gateway never writes to Fabric or the tracking layer. The sync brings the change back; in real life that takes seconds to minutes with no guarantee, so the screen shows **sent**, then **confirmed**. If the confirmation never arrives, the action goes to a person; it is not retried blindly.
- **Time.** The source record has its event time and recorded time as today, so "as of" queries work unchanged. The ledger adds: proposed, approved, sent, confirmed.
- **No double writes.** The action key is worked out from the content (action, lots, scope version). The same action sent twice returns the first document.
- **Fresh proposals only.** A proposal names the data time it was built on and expires. Before sending, the gateway checks the world again.
- **Two people click at once:** the first wins; the second sees "already approved".
- **Partial failure.** Never undo a safety action automatically. Keep what worked, mark the action "partly done", raise the rest for a person. Each action has its stated way back (block: 343; notice: a corrected version).
- **Identity.** The agent always calls with its own identity. An approval travels with the call as a signed proof that the adapter checks. The agent never borrows the signer's rights.
- **Ledger that cannot be quietly edited:** each row carries the fingerprint of the row before.
- **Limits for level A:** own sites only, block direction only, a cap per alarm, a stop switch. Every proposal shows what it would touch before anything is sent.

**In a real deployment** (checked on Microsoft Learn on 15 November 2026; the current target architecture is in [architecture](architecture.md)):

| Need | Piece | Status on 15 November 2026 |
|---|---|---|
| Agent runtime, approval of tool calls | Foundry Agent Service; Microsoft Agent Framework 1.0 | GA |
| Orchestration, retries, waiting for a signature | Durable Functions (Azure Functions), Azure Service Bus | GA |
| Gateway (per-tool limits, token checks) | Azure API Management exposing the adapters as MCP servers | Status to re-check |
| ERP adapter | Dynamics 365 ERP MCP server, or SAP OData services | Preview / not verified |
| Agent identity | Microsoft Entra Agent ID | GA, some parts preview, licence needed |
| Screen | Microsoft Teams approvals and the incident cockpit | As in the first design |
| Audit, agent registry, stop switch | Microsoft Purview, Microsoft Agent 365 | GA |
| Read back | Mirroring in Microsoft Fabric: near real time, no guarantee | GA |

Microsoft Fabric has no product that writes into an ERP for you; its data agent is read-only. The twin mocks all of this with one local Python process and SQLite.

## 4. The prototype of that time (the plant simulator)

- **Replay** (default, static files, no server): the scripted story, unchanged.
- **Live** (opt-in, needs a small local server): the story runs to the alarm; then the acts of the slice are not scripted and the viewer triggers them. Everything else still arrives on the clock.
- **The built databases are never written.** Live mode works on a copy holding only the source tables, with the slice's own rows removed (the hold rows at the alarm, the release rows on Day +4), not "all acts". After each write the gateway rebuilds the tracking tables by calling the generator's existing sync step as a library. The generators and their checks stay as they are.
- **Clock and numbers.** A live write is stamped with the **story clock** of the page, not today's date. New ids and document numbers continue from the highest existing one.
- **Who proposes while no agent exists:** a fixed stand-in script that copies the lot list from the story. Labelled as a stand-in on screen.
- **Query layer:** unchanged and read-only; it already takes `--db`. The server reopens it after each write. It never reads the ledger.

## 5. The screen

- One **Actions** tray on the simulator's map page. One card per action: what, where, how much, the evidence, who must sign, **Approve** / **Reject**.
- After approval the card goes sent → confirmed and shows the document number. On the map the pallets change badge. Clicking a lot shows the new record (served by the local server from the query layer).
- Dairy's side only: for a notice, the card shows what the dairy sent and the receipt it got back.
- One new picture explains it: the loop "propose → approve → write → read back". No figures.

## 6. The first slice

**Alarm A, one adapter, two actions of opposite levels.**

1. Day +4, swabs back negative: **release** the two line 4 lots. Proposed, signed on the screen, movement 343 written, read back. Built first: it is the full loop.
2. At the alarm: **block** the six hall B lots. Done at once by the system, then confirmed by a named person.

It shows the loop, the asymmetry, a double click that writes once, a release refused while a result is pending, and a "before / after" from the query layer.

**After that:** the pallet-at-the-dock failure; the lab order; notices bound to the signed scope; replay cards for the scripted story; the gateway's tools as an MCP server; alarm C.

**Needed a separate decision:** the agent prototype (any model calling the gateway's tools), and any Azure resource beyond the one Foundry project.

## 7. Checks planned for the first stage

A command-line check of the gateway: release, then query before and after; the same action twice gives one document; a release without signature is refused; a release with a pending result is refused; content changed after signing is refused; a "do it as scripted" live run gives the same tracking rows as the built database; every existing `--check` still passes.

Unverified points: whether GS1 recall messages are used in Denmark; the exact wording of the certification deadline.

## Four recommendations, accepted on 15 November 2026

1. **Who signs.** The first design said the QA director signs the scope and alone releases. The records being built said: hold by the quality manager, scope by the quality manager and the plant manager. Accepted: the quality manager confirms the hold; the QA director signs scope and release, with the plant manager as second signer on a release. The records then follow the first design.
2. **A small local server for live mode.** Accepted: yes, opt-in; replay stays the default.
3. **A stand-in proposer until the agent is authorised.** Accepted: yes, labelled.
4. **The 60-minute confirmation of an automatic block.** Accepted: yes; it does not delay the block (the decision of 11 November stands), it adds the named person an auditor expects.
