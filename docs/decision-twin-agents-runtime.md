# Decision note: how the twin's agents run (stage 7)

Proposed on 15 November 2026 and carried out on 16 November 2026 (see "What was done on 16 November 2026"). It completes [the agents of the twin](decision-twin-agents.md) (which agents, which rules). Every figure about the dairy is synthetic. The agents' code is in `agents/twin_agents/`.

## Decision in one paragraph

The agents run on this machine on the **GitHub Copilot harness** (GitHub Copilot SDK for Python), read the twin through its existing MCP door, and call a **model deployed in my Microsoft Foundry project**. Azure holds three things: a Foundry resource, a project and one model deployment. Nothing of the twin is exposed to the network. Hosting the agents inside Foundry Agent Service is a later step, named below with what it needs.

## What was proved on 15 November 2026

A proof script (not published) ran one agent on the harness against the twin, and its run was recorded.

| Point | Result |
|---|---|
| The harness starts the twin's MCP door and calls named tools | Yes: `twin_lot_status` and `twin_cold_store` for lot `L263051A` |
| The answer matches the twin | Yes: I compared it with `/api/lot-status` (unrestricted, 28,960 packs, 26 pallets, four deliveries, one export truck on the road) |
| Shell, file and web tools are out of reach | Yes: in the first run the agent asked for PowerShell and a file viewer and both were refused; in the second run only the twin's tools were shown to it |
| The run can be recorded | Yes: prompt, each tool call with arguments and answer, model, tokens per model call |
| Size of a run | 2 model calls, about 6,000 and 9,000 input tokens, about 500 output tokens |

Two findings from the first run changed the design:

1. **The harness loads the user's own settings unless told not to.** With them it carried twelve other MCP servers and about 168,000 input tokens on every model call. The agents therefore start with an empty settings folder and a fixed list of tools.
2. **Large tool answers are written to a file for the agent to open.** That needs file tools, which we refuse. The agents therefore receive answers whole, and a tool whose answer is too large for that (then `twin_samples`, 75 KB) gets a filter before an agent uses it.

Not yet proved that day: the same run with a model in Foundry, which needed my sign-in. The runs of that day used a model of the GitHub Copilot subscription.

## What was checked in the documentation

Checked on Microsoft Learn and in the installed package (`github-copilot-sdk` 1.0.31) on 15 November 2026:

- Foundry Agent Service accepts only a remote MCP endpoint. Agents hosted there cannot reach a local door.
- The Copilot harness connects to local and remote MCP servers and can send model calls to one's own endpoint (OpenAI, Azure, Anthropic types).
- The package's provider settings accept a key **or a token supplied by the program**. So sign-in without a stored key looks possible with `az login`; this is read from the package, not yet run.
- The harness accepts a schema for the answer, so a finding can come back as fields, not prose.

Not verified: prices, regions and model quota in the new subscription; the exact resource types for infrastructure as code. They are checked when the resources are created.

## Design

| Part | Choice | Why |
|---|---|---|
| Runner | Copilot SDK used directly, in `agents/` | One layer. Microsoft Agent Framework has a wrapper for the same harness; it adds nothing we need now |
| Model | One deployment in my Foundry project; sign-in by token from `az login`, a key in an environment variable only if the token route fails | Cost and data stay in my subscription; no secret in the repository |
| Fallback | The GitHub Copilot subscription's models, same code | Already works; covers a quota problem in the new subscription |
| Reading | Door (a) only: the eighteen named tools. The free-question door (b) is not given to agents in the first version | A named tool's answer can be checked and replayed |
| Writing | **Agents have no writing tool at all.** An agent returns its findings as fields; the Supervisor, which is code, writes them to the run's ledger | "Agents write to the ledger only" becomes impossible to break |
| Supervisor | A Python function: opens the case, runs the agents in order, enforces the gates | As decided: code, no model |
| Record | New ledger tables: agent runs (prompt, model, tokens, cost), tool calls (arguments, answer), findings (with links to records) | A replay shows the recorded run; "run again live" adds a new one |
| Screen | A third mark, "proposed by an agent", beside "calculated by rule" and "decided by a person" | Already required |

## Azure

- One resource group, tagged `project=recall-agents`, `purpose=prototype`.
- Foundry resource, project, one model deployment billed per token.
- A budget on the resource group with an e-mail alert. Proposed: 50 EUR a month.
- Written in Bicep under `infra/`: it needs no extra tool beyond the Azure command line and keeps no state file. Teardown is one command, `az group delete`.
- Region and model are chosen at deployment from what the subscription's quota allows.

Cost, in orders of magnitude and to be confirmed against the price list of the chosen model: no fixed monthly cost for a per-token deployment; a recorded agent run of ten to twenty model calls is in the range of cents to about one euro.

## The two choices still open in [the agents of the twin](decision-twin-agents.md)

1. **Slice 1 only first** (Supervisor as code, Quality Signal, Lot Scoping, Root-Cause). Scope judgement is where the value and the risk are, and notices need a stable scope version before they are drafted.
2. **The Quality Signal agent proposes the match of a lab e-mail to a sample; a person confirms it.** A wrong match could clear a lot that is contaminated. Two safeguards: a positive that is not yet confirmed is shown at once with its time; a negative that is not yet confirmed releases nothing.

The independent reviewer of the plan agreed with both.

## Later, not now

Agents hosted in Foundry Agent Service. It needs: an HTTP transport for the MCP door, authentication, a relaxed host check on the server, a home for the database in Azure, and a network security review.

## What was done on 16 November 2026

The text above is the proposal of 15 November and is left as it was. What happened since, in order:

1. **Azure.** I created the resources from `infra/` with my sign-in, in my subscription: one resource group, one Foundry resource (keys disabled), one project, one model deployment, one role assignment. That is five things, not the three named above. No budget alert: I declined it. The resource provider had to be registered on the new subscription first.
2. **The model.** I chose an OpenAI model: the deployment is `gpt-6-luna` (version 2026-09-22, type GlobalStandard, 200,000 tokens a minute). No Anthropic model was deployed: deploying one by template accepts the Anthropic terms of the Azure Marketplace in the subscriber's name.
3. **The region.** Created first in East US 2 (`eastus2`), then moved the same day to Sweden Central (`swedencentral`), the default region; done and read back at about 10:55 on 16 November 2026. The East US 2 resource group was deleted (68 s), the soft-deleted Foundry resource purged, the old deployment record removed; a what-if in `swedencentral` showed the same five creations; the deployment succeeded in 88 s. Read back: region `swedencentral`, keys disabled, deployment `recall-agents-gpt-6-luna` (`gpt-6-luna`, `2026-09-22`, `GlobalStandard`, 200). Then two agent runs against it on a fresh run with alarm A, both recorded in the ledger: Lot Scoping (7 model calls, 11 tool calls, 207,446 tokens in, 175 s, six findings, among them the incomplete daily clean of 31 October) and Root-Cause (4 model calls, 11 tool calls, 79,818 tokens in, 78 s; the incomplete clean as likely cause 1, confidence medium; one item refused by the Supervisor).
4. **"Not yet proved: the same run with a model in Foundry" is now proved**, first against the East US 2 deployment. The three agents ran on the Foundry model through the same harness, door, Supervisor and ledger, with a token from my `az` sign-in and no key. They were also compared, run by run, with the GitHub Copilot subscription's model.
5. **What had to change in the harness** (`agents/twin_agents/harness.py`):
   - the Responses route is the default for a Foundry OpenAI deployment: it refuses tools on chat completions (HTTP 400, measured);
   - the "key in an environment variable if the token route fails" of the design table above is removed: with keys disabled a key can never work, and the harness refuses to start when one is set;
   - the token is kept in memory until shortly before it expires: the runtime asks for it before every model call and `az` takes 3 to 7 seconds;
   - **a run that could not be recorded.** The first Lot Scoping run on Foundry read one tool answer of 312,052 characters; the ledger takes 300,000. The harness now reads the ledger's limits and withholds, with a refusal the agent can act on, any reading the ledger could not keep. It does not cut an answer and the ledger's limit was not raised;
   - **the runtime summarises a long conversation whatever it is told.** The runtime reports a limit of 128,000 tokens for this model and compacted a run at 154,246 tokens; the agent then read everything again (23 readings, 483,898 tokens). The harness now withholds a reading that would take the conversation past 80 % of that limit and writes in the record when the runtime compacts all the same.
6. **Cost.** "A run is in the range of cents to about one euro" above was an estimate and stays one: no price was looked up then. Measured instead, in tokens: a Lot Scoping run on Foundry used 100,034 to 244,872 tokens in when nothing went wrong (483,898 with a compaction), a Root-Cause run 43,466 to 79,649, a Quality Signal run about 12,100. The price per alarm was measured later; see [evaluation](evaluation.md).

Still open on 16 November: the model's real token limit (not checked on Microsoft Learn); the price; agents hosted in Foundry Agent Service (unchanged, "Later, not now").
