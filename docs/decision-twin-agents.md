# Decision: the agents of the twin (stage 7)

Written on 15 November 2026 as a proposal, before anything was built. Every figure is synthetic.

**Decided on 15 November 2026 (evening):** the agents run on Foundry from the beginning (option A in point 5, not the recommended option C), in a new Azure subscription. The solution gets a new folder structure (infrastructure, agents, back end, front end) before the agents are built. [How the twin's agents run](decision-twin-agents-runtime.md) made this precise the same day: the agents run on the local machine on the GitHub Copilot SDK, read only through the MCP door, have no writing tool (the Supervisor, which is code, writes their findings to the ledger), and call one model deployed in Microsoft Foundry; hosting them in Foundry Agent Service is a later step. It also proposed answers to the two other choices of point 6.

Since then both slices were built: the Supervisor (code, not a model) and six agents, Quality Signal, Lot Scoping, Root-Cause, Regulatory Notification, Recall Coordination and a Chat agent ([architecture](architecture.md)).

## 1. What already exists for the agents

- **Their door**: the MCP server, now `backend/twin/twin_mcp.py` (stage 6). Fourteen named reading tools that call the same functions as the screen, one tool for free questions marked "not checked", and no writing tool.
- **Their meeting point**: the case, kept in the run's ledger (stage 5). It holds the trigger, the scope, the trace and the holds.
- **The proposals**: stage 9 writes proposals "by rule" into the ledger and the screen lists them with a Confirm button. Agents will write into the same place, with the mark "proposed by an agent".

## 2. The agents and their jobs

The names and autonomy levels are those of the first design. The lot list is never theirs: only the rule sets it.

| Agent | Job in the twin | Reads | Writes (ledger only) | Slice |
|---|---|---|---|---|
| **Incident Supervisor** | Opens the incident when a signal is raised, starts the others, holds the state, enforces the human gates | Case, proposals | Run log | 1 (as code, no model) |
| **Quality Signal** | Reads the lab's e-mail, matches it to the sample, registers the result. Says why a combination of records is a signal | E-mail inbox, samples, cleaning and maintenance events | The matched result (a person can correct the match); a signal with its reasons | 1 |
| **Lot Scoping** | Challenges the rule's scope: is the last verified clean really verified, are records missing or in conflict, should the window be wider | Scope, trace, events, lot status, free questions | Findings with links to records; a proposal to widen the assumptions, which a person signs before the rule reruns | 1 |
| **Root-Cause** | Proposes likely causes and corrective actions from deviations and trends | Events, cleaning, maintenance, earlier findings | Hypotheses, each with its evidence. Recommends only | 1 |
| **Regulatory Notification** | Drafts the first notice to the authority and the customer notices from one scope version | Case, scope version, parties | Drafts. Nothing is sent | 2 |
| **Recall Coordination** | After approval, prepares instructions per customer by product code, lot and pallet | Trace, deliveries, parties | Draft instructions. The customers' own agents are mocked | 2 |

Slice 1 is enough to show the idea: the rule calculates, three agents judge, a person decides. Slice 2 adds the two agents that write to the outside world, as drafts only.

## 3. Rules that hold for every agent

1. Agents read through door (a). An answer from the free-question door never enters a scope or an action without a check through door (a).
2. Agents write only to the ledger: findings and proposals, each time-stamped with the story clock and linked to the records that support it.
3. Evidence an agent read from free text can add lots to the uncertain group, never remove a lot, until a person confirms it.
4. Every run is recorded: the prompt, the tool calls, the answers, the model and its version, the cost. A replay shows the recorded run; "run again live" starts a new one and keeps both.
5. The screen always shows who is speaking: calculated by rule, proposed by an agent, decided by a person.

## 4. What the screen gains

- In the case panel: each agent's findings and proposals under its name, with evidence links that set the clock and highlight lots.
- A chat beside the map, using the same tools. It answers; it does not act.
- A correction form for the e-mail match, which records who corrected it and when.

## 5. The choice of model service

| Option | What it is | Cost and setup | Fit |
|---|---|---|---|
| **A. Foundry Agent Service** | The target architecture of the first design: agents hosted in a Foundry project, orchestrated with Microsoft Agent Framework, tools through MCP | Needs an Azure subscription, a Foundry project and model deployments. Pay per token. Product names and limits to be checked on Microsoft Learn before use | Closest to the architecture document. Most setup |
| **B. GitHub Copilot command line as the agent runner** | Each agent is a prompt run by the Copilot command line with the twin's MCP server registered; its output is written to the ledger | Uses the Copilot credits already available. No new service | Fastest way to get recorded runs. Not the target runtime, and must be said so on the page |
| **C. B first, then A** | Record the first runs with B to settle prompts, tools and the case panel; move the same prompts and tools to Foundry once authorised | Low cost now, Azure cost later | **Recommended.** The MCP door and the ledger do not change between the two |

## 6. The three choices

1. Which option in point 5.
2. Slice 1 only, or slices 1 and 2.
3. Whether the Quality Signal agent may register a matched result on its own, or only propose the match for a person to confirm. The first design gives it autonomy with a rule floor; the twin's rule so far is that only what a person confirmed becomes a record.

## 7. Checks once built

- Replaying twice shows identical findings; a finding is hidden before its time.
- No agent output changes the lot list set by the rule.
- A wrong e-mail match can be corrected by a person, and the correction is a record with who and when.
- The three marks can be told apart on a screenshot in grey scale.
- Each recorded run states its model, its tool calls and its cost.
