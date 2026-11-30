# Decision note: the Foundry version of the Incident Supervisor comes later

Decided on 17 November 2026: parked, not cancelled. Nothing of it is built, and nothing was created in Azure for it. Every figure about the dairy is synthetic.

## Decision in one paragraph

The Foundry version of the Incident Supervisor is parked. It was meant to run in Microsoft Foundry (Microsoft's service for building and hosting AI agents), be reachable from Teams and Microsoft 365 Copilot, and use a knowledge base. For now the process documents stay in the folder `procedures/`, every approval stays on the twin's page, and everything runs on the local machine. I decide on a proper cloud architecture once the local version is fixed. This note keeps the facts that were checked, so they are not looked up again. It is input for that later work and decides nothing about it.

## My four answers

| Question | My answer | What it means |
|---|---|---|
| Where the process documents live | The folder for the first version, as PDF, Word and Markdown files under `procedures/`; later, check whether Work IQ is enough to find documents in SharePoint | The documents stay in `procedures/`, as Markdown, Word and PDF. No SharePoint library and no Foundry IQ knowledge base now. One check is kept for later: is Work IQ enough to find documents in SharePoint |
| Where I approve | Everything on the page for now; decided at the move to the cloud | Every approval stays on the twin's page. Where approvals happen in the cloud version is decided at the move |
| How Azure reaches the records | Local for now; a proper cloud architecture once there is a fixed version | No hosting and no remote door now |
| Mail | Switch Work IQ on | The choice is made. Switching it on was separate work, described next |

Since then a Teams door was built: status cards and one approval, "start the investigation", reached through a dev tunnel from the developer machine; it is not for production. Every other approval stays on the twin's page.

## Work IQ

Work IQ is the Microsoft 365 service that lets an agent search a person's mail, meetings and Teams messages, as that person. These facts come from Microsoft Learn and from a read-only check of the demonstration tenant used for this project.

- It was not switched on in the tenant: its entry in the tenant's directory did not exist when this was read on 16 and 17 November 2026.
- Switching it on needs three things. The pages do not agree in every detail, so whoever does it reads them again first:
  - that directory entry (a service principal). The page "Enable Work IQ" has an administrator create it; the Work IQ MCP overview says it can also appear by itself at first use;
  - an administrator's consent (a tenant administrator agrees on behalf of all users) for the permission `WorkIQAgent.Ask` (named on the Foundry tool page, not on "Enable Work IQ");
  - a billing plan called Copilot Credits, tied to an Azure subscription and a resource group ("Enable Work IQ" lists it as a prerequisite). A spending policy that includes the Work IQ API is asked for the `retrieve` tool and for custom applications.
- It is paid by use. Microsoft Learn gives no rate on the pages read.
- Release status, from the Foundry tool page: the built-in Foundry tool `work_iq_preview` is in preview; the standard MCP path is generally available; the `retrieve` tool is in public preview.
- It reads as the signed-in person. The rule "synthetic data only" still holds: the tenant is a demonstration tenant, and any lab e-mails must be our own synthetic ones.

Later on 17 November 2026 the two tenant steps were done: billing was found already set up, and the Work IQ directory entry was created. Nothing in the twin uses Work IQ.

## Input to the later architecture. Not a decision

The architecture comes later. The table shows what each piece would create, as read on 16 and 17 November 2026, and what is not known.

| Piece | What it would create | Status on Microsoft Learn, and what is not known |
|---|---|---|
| Process documents in a SharePoint library with version history and an approval step | One site, one library | Microsoft 365 Copilot's semantic index lists Word, PowerPoint, PDF, web pages and OneNote, not Markdown ([semantic index](https://learn.microsoft.com/microsoftsearch/semantic-index-for-copilot)). Not documented: whether Copilot or search read a draft or only the approved (published) version of a file |
| A Foundry IQ knowledge base (a search layer over documents that agents can query), only if Work IQ or Copilot on the library is not enough | One Azure AI Search service, an application in the directory with an administrator's consent, a model deployment for search | Some parts are generally available and others are preview. It needs an Azure AI Search service. Stable REST version is 2026-04-01 ([Foundry IQ](https://learn.microsoft.com/azure/foundry/agents/concepts/what-is-foundry-iq), [agentic retrieval](https://learn.microsoft.com/azure/search/agentic-retrieval-overview), [knowledge sources](https://learn.microsoft.com/azure/search/agentic-knowledge-source-overview)). Indexed and remote SharePoint sources are preview. No notion of a document version was found. The free tier allows 3 knowledge bases, 3 knowledge sources and 50 MB ([limits](https://learn.microsoft.com/azure/search/search-limits-quotas-capacity)). An indexed SharePoint source needs a Microsoft Entra application with delegated or application permissions ([how to](https://learn.microsoft.com/azure/search/agentic-knowledge-source-how-to-sharepoint-indexed)); application permissions need a tenant administrator's consent ([SharePoint indexer](https://learn.microsoft.com/azure/search/search-how-to-index-sharepoint-online)) |
| The twin's API, the rule and the agents' reading door hosted in Azure | A container app with its environment, a container registry, a storage account | Foundry's MCP tool reaches a public remote server, or a private one only with the standard agent setup and a virtual network. Azure Container Apps is the tested host ([MCP tool](https://learn.microsoft.com/azure/foundry/agents/how-to/tools/model-context-protocol)). The repository facts below show what the door and server were on 17 November 2026 |
| The Supervisor as a hosted agent in Foundry Agent Service | A hosted agent with its own identity in the directory; monitoring | Hosted agents are generally available. The Python hosting package `agent-framework-foundry-hosting` is prerelease. Sweden Central is a supported region. Billing is by CPU and memory of active sessions, with no price on the page ([hosting package](https://learn.microsoft.com/agent-framework/hosting/foundry-hosted-agent), [hosted agents](https://learn.microsoft.com/azure/foundry/agents/concepts/hosted-agents)). Foundry's own workflows are preview and retire on 1 December 2026. The replacement is Microsoft Agent Framework ([workflow](https://learn.microsoft.com/azure/foundry/agents/concepts/workflow)) |
| A step that asks a person, in Microsoft Agent Framework | Nothing in Azure by itself | A step asks a person with `request_info` and a response handler. Checkpoints keep pending requests ([human in the loop](https://learn.microsoft.com/agent-framework/workflows/human-in-the-loop), [checkpoints](https://learn.microsoft.com/agent-framework/workflows/checkpoints)) |
| Published to Teams and Microsoft 365 Copilot, "Just you" first | A Teams app package for me only and a generated Microsoft Entra application. Foundry handles the Teams bot registration, so no separate Azure Bot Service resource | "Just you" needs no administrator approval. "People in your organization" needs approval in the Microsoft 365 admin center ([publish](https://learn.microsoft.com/azure/foundry/agents/how-to/publish-copilot)). A published agent does not support streaming responses or citations ([limitations](https://learn.microsoft.com/azure/foundry/agents/how-to/publish-copilot-virtual-network#limitations)) |
| An agent identity, and possibly a mailbox | A Foundry agent gets an agent identity in Microsoft Entra when it is created | The identity is described on the [agent identity page](https://learn.microsoft.com/azure/foundry/agents/concepts/agent-identity). An agent with its own mailbox and Teams presence (an "agent user") is a preview that needs enrolment ([Agent 365](https://learn.microsoft.com/azure/foundry/agents/how-to/agent-365)) |

### What the repository showed on 17 November 2026

| Fact | Where |
|---|---|
| The agents' door speaks only through standard input and output (stdio), so only to a process on the same machine, and exposes reading tools only | `backend/twin/twin_mcp.py` |
| The server binds to 127.0.0.1, so it answers only on this machine | `backend/twin/twin_server.py` |
| The server checks the Host header against localhost names and has no sign-in | `backend/twin/twin_server.py` |
| The `decisions` table has name and role typed in, and no field for where a decision came from (page or Teams) | `backend/twin/twin_server.py` |
| One run folder is 105 to 125 MB: `run.sqlite` 104.6 to 112.6 MB, plant state 1 MB, ledger 0.2 to 11.4 MB | `data/runs` |
| Writes use a rollback journal, not WAL (write-ahead logging, the mode that suits several readers) | `backend/twin/twin_server.py` |

### What the Azure subscription held on 17 November 2026

Read with my `az` sign-in, read-only.

- One resource group held the Foundry resource and its project in Sweden Central (`swedencentral`), and nothing else.
- `az provider show` gave NotRegistered for `Microsoft.App`, `Microsoft.ContainerRegistry`, `Microsoft.Storage`, `Microsoft.Search` and `Microsoft.BotService`. It gave Registered for `Microsoft.OperationalInsights`.

## Rules that stay

These hold whatever the architecture.

- Only the rule sets the lot list.
- No model derives the steps from the documents.
- Agents read through named tools and write nothing.
- Every run is recorded.
- The screen says who speaks.
- A person signs before anything leaves the dairy.

## Open points

- Whether an approval shows in Teams. The troubleshooting page says to approve a pending MCP request in the conversation and speaks of an "approval card" ([troubleshooting](https://learn.microsoft.com/azure/foundry/agents/how-to/troubleshoot-publish-copilot)). The pages read say nothing about a Microsoft Agent Framework workflow's own request to a person (`request_info`) shown in Teams. It would be tried with a throwaway agent before any building.
- Where a decision came from. The record of decisions has no field for the place or for a signed-in identity.
- Whether Work IQ is enough to find the process documents in SharePoint. It needs Work IQ switched on first.
- Whether Copilot or search read a draft or only the approved version of a SharePoint file.
- Where the approvals happen in the cloud version. I decide it at the move.

## Not known

- Any price: a container app, a container registry, storage, a hosted agent, Azure AI Search above the free tier, the Copilot Credits rate. None was looked up, and the pages read give none.
- Whether the Foundry IQ knowledge base can carry a document version.
- The cost and effort of the move. No cloud plan existed then.

## What was checked and where

Microsoft Learn pages were read on 16 and 17 November 2026. The base address is https://learn.microsoft.com.

| Fact | Source |
|---|---|
| Hosted agents are generally available; the Python hosting package is prerelease; Sweden Central is supported | /agent-framework/hosting/foundry-hosted-agent and /azure/foundry/agents/concepts/hosted-agents |
| Foundry's own workflows are preview and retire on 1 December 2026 | /azure/foundry/agents/concepts/workflow |
| Publishing to Teams and Microsoft 365 Copilot: approval rules, bot registration, generated application | /azure/foundry/agents/how-to/publish-copilot |
| A published agent has no streaming and no citations | /azure/foundry/agents/how-to/publish-copilot-virtual-network#limitations |
| "Approval card" for a pending MCP request | /azure/foundry/agents/how-to/troubleshoot-publish-copilot |
| MCP tool: public server, or private with the standard setup and a virtual network | /azure/foundry/agents/how-to/tools/model-context-protocol |
| `request_info` and checkpoints | /agent-framework/workflows/human-in-the-loop and /agent-framework/workflows/checkpoints |
| Foundry IQ status, REST version, SharePoint sources preview, free-tier limits, application permissions and consent | /azure/foundry/agents/concepts/what-is-foundry-iq, /azure/search/agentic-retrieval-overview, /azure/search/agentic-knowledge-source-overview, /azure/search/search-limits-quotas-capacity, /azure/search/agentic-knowledge-source-how-to-sharepoint-indexed |
| Semantic index file types | /microsoftsearch/semantic-index-for-copilot |
| Work IQ: service principal, billing plan | /microsoft-365/copilot/extensibility/work-iq/enable-work-iq |
| Work IQ: consent for `WorkIQAgent.Ask`, spending policy, release status of each part | /azure/foundry/agents/how-to/tools/work-iq |
| Work IQ `retrieve` tool in public preview | /microsoft-365/copilot/extensibility/work-iq/mcp/overview |
| Foundry tool for Work IQ (preview) | /azure/foundry/agents/how-to/tools/work-iq |
| Agent identity; agent user preview with enrolment | /azure/foundry/agents/concepts/agent-identity and /azure/foundry/agents/how-to/agent-365 |
| Work IQ not switched on in the tenant | `az ad sp list`, filtered on Work IQ's application id, returned nothing on 16 and 17 November 2026 |
| Provider registration state | `az provider show -n <name> --query registrationState`, 17 November 2026 |
| Contents of the resource group | The Foundry resource and project in `swedencentral`, nothing else |
| Door, server, decisions table, run size, journal mode | Repository files named above, and `data/runs`, 17 November 2026 |
| Not documented: draft versus approved version in Copilot or search | Not found on the semantic index page nor on the SharePoint versioning pages read; not searched further |
