# Infrastructure: one Microsoft Foundry project with one model deployment

This folder is the whole Azure footprint of this project. The agents run on a developer machine
(`agents/twin_agents/harness.py`, GitHub Copilot SDK) and call a model deployed here. Nothing of the
twin is exposed to the network, and no twin data is stored in Azure.

**Status, 16 November 2026: deployed.** The five resources below were created from this folder
with my sign-in, in my own subscription. The default region is **Sweden Central
(`swedencentral`)**, my choice. The section "What was deployed on 16 November 2026" gives
the facts in the order they happened and what was measured. The steps below are the commands as
written before the deployment; where the deployment showed something else, the step says so.

## What was deployed on 16 November 2026

The facts, in order:

1. **Created first in East US 2 (`eastus2`)** on 16 November 2026 (deployment record `recall-agents`:
   `Succeeded`, 08:14 UTC). The table below is what was read back from that deployment.
2. **Every agent run and comparison of 16 November 2026 in `agents/README.md` was made against that
   East US 2 deployment.**
3. **I chose OpenAI models** (16 November 2026): `gpt-6-luna` stands.
4. **I chose Sweden Central as the default region** (16 November 2026). It had been checked,
   read-only, that `swedencentral` offers `gpt-6-luna` version `2026-09-22` with the `GlobalStandard`
   type and the same quota.
5. **Moved to Sweden Central the same day, on my decision.** The East US 2 resource group was
   removed and the same five resources were created in `swedencentral` with the same names, so the
   host and the deployment name did not change.
   Done and read back: 16 November 2026, about 10:55. The East US 2 resource group was deleted (68 s), the soft-deleted Foundry resource purged, the old deployment record removed; a what-if in `swedencentral` showed the same five creations; the deployment succeeded in 88 s. Read back: region `swedencentral`, keys disabled, deployment `<deployment>` (`gpt-6-luna`, `2026-09-22`, `GlobalStandard`, 200). Then two agent runs against it on a fresh run with alarm A, both recorded in the ledger: Lot Scoping (7 model calls, 11 tool calls, 207,446 tokens in, 175 s, six findings, among them the incomplete daily clean of 31 October) and Root-Cause (4 model calls, 11 tool calls, 79,818 tokens in, 78 s; the incomplete clean as likely cause 1, confidence medium; one item refused by the Supervisor).

Two things to know for the move (both from the pages listed below, neither tried here): the Foundry
resource's name is the same in every region because it is made from the subscription and the
resource group name; and a deleted Foundry resource keeps its name for 48 hours unless it is purged
(step 9), so the purge comes before the new deployment. The comparison figures in `agents/README.md` are East US 2 figures; two agent runs were made against
Sweden Central after the move (point 5). The deployment type is
`GlobalStandard`: Microsoft Learn says Global, Data Zone and regional types differ in where a call
is processed (the deployment types page listed below). What that means for a `GlobalStandard`
deployment whose resource is in Sweden Central was not read.

Read back from Azure with read-only commands on 16 November 2026, before the move (`az
cognitiveservices account show`, `account deployment list`, `az deployment sub show`, `az provider
list`, `az role assignment list`). No subscription, tenant or object id is written in this
repository.

| What | Value |
|---|---|
| Subscription | `<subscription>` (mine, new at the time) |
| Resource group | `<resource-group>` |
| Region | `swedencentral` (read back after the move, point 5). Created first in `eastus2` |
| Foundry resource | `<foundry-resource>` (named as in "What gets created"), kind `AIServices`, SKU `S0`, keys disabled (`disableLocalAuth: true`), public network access enabled |
| Foundry project | `recall-agents` |
| Model deployment | `<deployment>`: OpenAI `gpt-6-luna`, version `2026-09-22`, deployment type `GlobalStandard`, capacity 200 = 200,000 tokens per minute and 200 requests per minute |
| Version policy | `OnceNewDefaultVersionAvailable` (the service default): Azure may move the deployment to a newer default version. Each agent run records the model name, not the version |
| Role | Cognitive Services User on the Foundry resource, for my user |
| Resource provider | `Microsoft.CognitiveServices` had to be registered on the new subscription before the deployment (`az provider register --namespace Microsoft.CognitiveServices`). It reads `Registered` now |

**Why an OpenAI model and not a Claude model.** I chose OpenAI models (16 November 2026).
No Claude model had been deployed before that either, for this reason, which stays
true: the agents were built and first measured on `claude-sonnet-5.5` through the GitHub Copilot
subscription, and deploying a Claude model by template accepts the Anthropic terms of the Azure
Marketplace in the name of the person who deploys it. A Claude deployment would need:

1. that person's agreement that the Marketplace terms may be accepted in their name;
2. the organisation name;
3. the two-letter country code;
4. the industry.

These go into a `modelProviderData` block of the deployment, which this template does not have.
Microsoft Learn also asks for an eligible paid subscription; whether my subscription is
eligible was not checked. The endpoint would be
`https://<name>.services.ai.azure.com/anthropic/v1/messages` and the harness's provider type
`anthropic`; that path has never been run.

**What was measured against the deployment** (16 November 2026, in East US 2):

- A direct call with an Entra ID token answers on both routes (`/openai/v1/responses` and
  `/openai/v1/chat/completions`) and with both token audiences (`https://cognitiveservices.azure.com`
  and `https://ai.azure.com`).
- Through the harness, the chat completions route is refused when the agent has tools: "400
  Function tools with reasoning_effort are not supported for <deployment> in
  /v1/chat/completions. To use function tools, use /v1/responses or set reasoning_effort to
  'none'." The harness now uses the Responses route by default for a Foundry deployment.
- The three agents ran on the deployment through the harness: `agents/README.md`, section "Two
  models compared".
- No run was refused or reported a fault by the runtime in these runs (no HTTP 429 seen;
  whether the runtime retried one without saying so is not known). The largest run read 483,898
  tokens in 266 seconds.
- **The price** (21 November 2026): $0.10 input, $0.01 cached input, $0.125 cache writes,
  $0.50 output per 1 million tokens (Global Standard, short context); about $0.053 per alarm, median.
  List price, read from the Azure Retail Prices API; not a billed amount.

| File | What |
|---|---|
| `main.bicep` | Subscription scope: the resource group, the tags, and the module |
| `modules/foundry.bicep` | Foundry resource, project, model deployment, role assignment |
| `main.bicepparam` | Example parameters with placeholders. No secret, no subscription id, no tenant id |
| `.gitignore` | Keeps `*.local.bicepparam` (your real values) and compiled `*.json` out of git |

## What gets created

| # | Resource | Type | Settings |
|---|---|---|---|
| 1 | Resource group (parameter `resourceGroupName`) | `Microsoft.Resources/resourceGroups` | Tags |
| 2 | Foundry resource `recall-agents-<13 characters>` (parameter) | `Microsoft.CognitiveServices/accounts`, kind `AIServices`, SKU `S0` | `allowProjectManagement: true`, system-assigned identity, `disableLocalAuth: true` (no keys, Microsoft Entra ID only), `publicNetworkAccess: Enabled` |
| 3 | Foundry project `recall-agents` (parameter) | `Microsoft.CognitiveServices/accounts/projects` | System-assigned identity |
| 4 | One model deployment | `Microsoft.CognitiveServices/accounts/deployments` | Model format, name, version, deployment name, SKU name and capacity are parameters **without defaults** |
| 5 | One role assignment on the Foundry resource | `Microsoft.Authorization/roleAssignments` | Role **Cognitive Services User** for the principal id you give (yourself) |

- Tags `project=recall-agents`, `purpose=prototype` are on 1 to 4. A role assignment accepts no tags.
- The 13 characters come from the subscription id and the resource group name, so the name is the same
  on every deployment to the same place and no id is written in a file.
- Not created, on purpose: budget alert (declined), key vault, storage, network resources, monitoring.

What "public network access enabled" means here: the endpoint answers from the internet, because the
caller is a developer machine. It accepts no key. It accepts only a Microsoft Entra ID token of a principal that
holds the role on this resource. An IP allow-list is possible later; it is not in this version.

## What it costs, in kind

- The model deployment is meant to be a **per-token ("standard") deployment type**: you pay for the
  tokens of each call. There is **no fixed monthly cost** for it. The capacity parameter is a rate
  limit (for most models, 1 unit = 1,000 tokens per minute), not a purchase.
- The price list of `gpt-6-luna` was read on 21 November 2026 from the Azure Retail Prices API (the
  figures are above).
- Assumed, not verified on Microsoft Learn: the Foundry resource and the project cost nothing by
  themselves when nothing is called.
- If you choose a provisioned or batch SKU instead, the cost is fixed or different. Do not, for this
  prototype.

## Before you start

- Azure CLI. Checked here with 2.92.0. A `.bicepparam` file needs 2.53.0 or later.
- In the target subscription you need to be able to create a resource group and its resources
  **and** to assign a role (Owner, or Contributor plus User Access Administrator). To purge at
  teardown you need Contributor **at subscription level**.
- The template does not cover models that need a publisher attestation at deployment. Microsoft
  Learn describes one case: Anthropic Claude models need a `modelProviderData` block (organisation
  name, country, industry) and an eligible paid subscription. That is not in this template.

## Commands (PowerShell, run by you)

Run everything from the root of the repository, in one PowerShell window.

### 1. Sign in without touching your default sign-in

```powershell
$env:AZURE_CONFIG_DIR = "$HOME\.azure-recall-agents"
$tenant = '<tenant id or domain>'
az login --tenant $tenant
az account list --query "[].{name:name, subscription:id, tenant:tenantId, isDefault:isDefault}" -o table
```

Confirm the tenant and the subscription in that table **before creating anything**. If the default
is not the one you want:

```powershell
$subscription = '<subscription name or id>'
az account set --subscription $subscription
az account show --query "{name:name, subscription:id, tenant:tenantId}" -o table
```

`AZURE_CONFIG_DIR` holds only for this window. Set it again in every new window, **including the
one that runs the agents**: the harness asks `az` for its token, and without the variable `az` uses
your default sign-in, which is another tenant.

**What was done on 16 November 2026:** I signed in on the default Azure CLI configuration,
not in a separate folder, and my subscription is the current one there. So no
`AZURE_CONFIG_DIR` is needed to run the agents today. The harness asks `az` for a token of the
current subscription's tenant: if the current subscription is changed to another tenant, the model
call is refused. Do not change it while agents run.

The first Bicep command in a new configuration folder downloads the Bicep program into
`<that folder>\bin` (about 125 MB). Tried here: it fetched Bicep 0.49.2 and the template compiled.

### 2. See which models and how much quota a region gives you

```powershell
$location = 'swedencentral'     # the default region (my choice, 16 November 2026). Other names: az account list-locations --query "[].name" -o tsv

# Models offered in the region, with their deployment types (SKU names)
$models = az cognitiveservices model list --location $location -o json | ConvertFrom-Json
$models | Where-Object { $_.kind -eq 'AIServices' } | ForEach-Object {
    [pscustomobject]@{
        format    = $_.model.format
        name      = $_.model.name
        version   = $_.model.version
        lifecycle = $_.model.lifecycleStatus
        skus      = ($_.model.skus.name -join ', ')
    }
} | Sort-Object format, name, version | Format-Table -AutoSize

# Quota of the subscription in the region: used and limit, in thousands of tokens per minute
$usage = az cognitiveservices usage list --location $location -o json | ConvertFrom-Json
$usage | Where-Object { $_.limit -gt 0 } |
    Select-Object @{ n = 'quota'; e = { $_.name.value } }, currentValue, limit |
    Format-Table -AutoSize
```

A quota name reads `<provider>.<deployment type>.<model>`. Pick a model whose line has room, and a
per-token deployment type it offers (for example a "Standard" type; the names are in the `skus`
column). If the model table is empty, remove the `Where-Object` filter on `kind`: that field is from
memory, not from Learn.

Optional, for one model you have in mind: where it can be deployed and with how much capacity.

```powershell
$format = '<model format>'; $model = '<model name>'; $version = '<model version>'
az rest --method get `
    --url "/subscriptions/{subscriptionId}/providers/Microsoft.CognitiveServices/modelCapacities" `
    --url-parameters api-version=2024-10-01 modelFormat=$format modelName=$model modelVersion=$version `
    --query "value[].{location:location, sku:properties.skuName, available:properties.availableCapacity}" -o table
```

(`{subscriptionId}` is typed as is: `az rest` replaces it with the current subscription.)

### 3. Write your parameters

```powershell
Copy-Item infra\main.bicepparam infra\main.local.bicepparam
az ad signed-in-user show --query id -o tsv      # your object id, for principalId
```

Edit `infra\main.local.bicepparam`: replace every placeholder with the model, version, deployment
name, SKU name and capacity you chose, and your object id. The file is ignored by git. The region is
not in the file: it is `--location` below.

### 4. Preview (what-if)

```powershell
az deployment sub what-if --name recall-agents --location $location --parameters infra\main.local.bicepparam
```

Expect exactly: one resource group, one `accounts`, one `accounts/projects`, one
`accounts/deployments`, one `roleAssignments`. Anything else, stop.

### 5. Deploy

```powershell
az deployment sub create --name recall-agents --location $location --parameters infra\main.local.bicepparam
```

A role assignment can take up to five minutes to take effect, so a first call made at once can be
refused.

### 6. Read the outputs

```powershell
$out = az deployment sub show --name recall-agents --query properties.outputs -o json | ConvertFrom-Json
$out.PSObject.Properties | ForEach-Object { '{0} = {1}' -f $_.Name, $_.Value.value }
```

| Output | Meaning |
|---|---|
| `TWIN_AGENT_BASE_URL` | `https://<foundry name>.openai.azure.com`: the resource host, for the harness default (`TWIN_AGENT_PROVIDER_TYPE=azure`) |
| `TWIN_AGENT_DEPLOYMENT` | The deployment name, sent as the model of each request |
| `TWIN_AGENT_MODEL` | The name of the deployed model |
| `openAiV1BaseUrl` | `https://<foundry name>.openai.azure.com/openai/v1/`: use it as base URL when `TWIN_AGENT_PROVIDER_TYPE=openai` |
| `foundryEndpoint` | The endpoint as Azure reports it, to compare |
| `modelVersion`, `projectName` | For the record |
| `resourceGroupName`, `foundryName`, `location` | For teardown |

### 7. Check the deployment with one direct call (optional, a few tokens)

This is independent of the harness. It also shows which token audience the endpoint accepts, which
Microsoft Learn states in two ways (see "Differences with harness.py").

```powershell
$body = @{ model = $out.TWIN_AGENT_DEPLOYMENT.value; input = 'Answer with the single word OK.' } | ConvertTo-Json
foreach ($resource in 'https://ai.azure.com', 'https://cognitiveservices.azure.com') {
    $token = az account get-access-token --resource $resource --query accessToken -o tsv
    try {
        $r = Invoke-RestMethod -Method Post -Uri "$($out.openAiV1BaseUrl.value)responses" `
            -Headers @{ Authorization = "Bearer $token" } -ContentType 'application/json' -Body $body
        "$resource : answered, model $($r.model), $($r.usage.total_tokens) tokens"
    } catch {
        "$resource : $($_.Exception.Message)"
    }
}
```

`400 Model not supported` means the model does not offer the Responses API: use the route
`chat/completions` with a `messages` array instead. The token stays in a variable of this window;
it is written nowhere.

### 8. Set the environment variables for the harness

```powershell
$env:TWIN_AGENT_PROVIDER   = 'foundry'
$env:TWIN_AGENT_BASE_URL   = $out.TWIN_AGENT_BASE_URL.value
$env:TWIN_AGENT_DEPLOYMENT = $out.TWIN_AGENT_DEPLOYMENT.value
$env:TWIN_AGENT_MODEL      = $out.TWIN_AGENT_MODEL.value
```

Do **not** set `TWIN_AGENT_API_KEY`: keys are disabled on the resource, so a key can never work.
The harness refuses to start when the variable is set and says why; it takes its token from `az`.
Then run the Supervisor as in `agents/README.md`, in this same window.

The harness sends the calls of a Foundry OpenAI deployment to the Responses route by default
(`TWIN_AGENT_WIRE_API=completions` chooses the other; measured: this deployment refuses tools
there). The default provider type (`azure`, base URL = the resource host) is the one that was run.
The second form below was not needed and was not run:

```powershell
$env:TWIN_AGENT_PROVIDER_TYPE = 'openai'
$env:TWIN_AGENT_BASE_URL      = $out.openAiV1BaseUrl.value
```

### 9. Teardown

Read the names first, then delete. One command removes everything that costs or holds data:

```powershell
$out = az deployment sub show --name recall-agents --query properties.outputs -o json | ConvertFrom-Json
az group delete --name $out.resourceGroupName.value --yes
```

A deleted Foundry resource is kept "soft-deleted". Microsoft Learn: its name cannot be used again
for 48 hours unless it is purged. The name here is the same on every deployment, so **purge if you
want to deploy again within 48 hours**, or simply to leave nothing behind:

```powershell
az cognitiveservices account purge --location $out.location.value --resource-group $out.resourceGroupName.value --name $out.foundryName.value
az cognitiveservices account list-deleted --query "[].name" -o tsv     # must not list it any more
```

Optional housekeeping: the deployment record (no cost), and the separate sign-in.

```powershell
az deployment sub delete --name recall-agents
az logout
Remove-Item -Recurse -Force $env:AZURE_CONFIG_DIR
Remove-Item Env:AZURE_CONFIG_DIR
```

## Validation done (no sign-in)

| Command | Bicep | Result |
|---|---|---|
| `az bicep build --file infra\main.bicep --stdout` | 0.40.2 (installed) | Exit 0, no error, no Bicep warning |
| `az bicep build --file infra\modules\foundry.bicep --stdout` | 0.40.2 | Exit 0, no error, no Bicep warning |
| `az bicep build-params --file infra\main.bicepparam --stdout` | 0.40.2 | Exit 0, no error, no Bicep warning |
| `az bicep build --file infra\main.bicep --stdout` in a fresh `AZURE_CONFIG_DIR` | 0.49.2 (downloaded by the Azure CLI) | Exit 0, no error, no warning |
| `bicep build` of the module, `bicep build-params`, and `bicep lint` on both `.bicep` files, with that downloaded program | 0.49.2 | Exit 0, no error, no warning |

- The only message is the Azure CLI's own notice that a newer Bicep exists. It is not about the template.
- The 0.49.2 runs were made before the last edit, which changed the default role id and one comment in
  `main.bicep`. The 0.40.2 runs are on the final files. The scratch configuration folder was removed.
- `az bicep lint` through the Azure CLI with Bicep 0.40.2 did not return within two minutes. I stopped
  it and ran the linter through the Bicep program directly.
- I read the compiled template: the five resources above and nothing else, the role assignment scoped
  to the Foundry resource, no default on the six model parameters and on `principalId`.
- The PowerShell blocks of this page were checked for syntax, and the three table pipelines were tried
  on made-up JSON shaped like the samples on Learn. They were not run against Azure.

## What was verified on Microsoft Learn

All pages read on 16 November 2026 (the night of 15 to 16 November, CET).

| Fact | Page |
|---|---|
| Product names: Microsoft Foundry, Foundry resource, Foundry project, Foundry portal, Foundry Models, model deployment | https://learn.microsoft.com/azure/foundry/how-to/create-projects and https://learn.microsoft.com/azure/foundry/how-to/create-resource-template |
| A Foundry resource is `Microsoft.CognitiveServices/accounts`, kind `AIServices`, with `allowProjectManagement: true`; the setting cannot be changed after creation; a managed identity is required for projects; the custom subdomain must be globally unique | https://learn.microsoft.com/azure/foundry/how-to/create-projects (Azure CLI tab) and https://learn.microsoft.com/azure/templates/microsoft.cognitiveservices/accounts |
| Project type `Microsoft.CognitiveServices/accounts/projects`; its properties; resource group scope | https://learn.microsoft.com/azure/templates/microsoft.cognitiveservices/accounts/projects |
| Deployment type `Microsoft.CognitiveServices/accounts/deployments`; `sku.name`, `sku.capacity`, `properties.model.format/name/version` | https://learn.microsoft.com/azure/templates/microsoft.cognitiveservices/accounts/deployments |
| API versions listed for the three types: latest stable `2026-09-01`, latest preview `2026-09-15-preview`; `2025-09-01` and `2025-06-01` are stable versions in the list. This template uses **`2025-09-01`** | The three template pages above |
| Microsoft's own Bicep sample for resource + project + deployment (uses `2025-06-01`, system-assigned identity on both) | https://learn.microsoft.com/azure/foundry/how-to/create-resource-template, which points to `foundry-samples/infrastructure/infrastructure-setup-bicep/00-basic/main.bicep` on GitHub |
| Keys are disabled with `disableLocalAuth: true` in Bicep | https://learn.microsoft.com/azure/ai-services/disable-local-auth and https://learn.microsoft.com/azure/foundry/foundry-models/how-to/configure-entra-id |
| Role to call a deployed model with Microsoft Entra ID: **Cognitive Services User**, assigned on the Foundry resource (its built-in id is the default of `inferenceRoleDefinitionId` in `main.bicep`); Owner and Contributor do not give inference access; Cognitive Services OpenAI User covers OpenAI models only; up to five minutes to take effect | https://learn.microsoft.com/azure/foundry/foundry-models/how-to/configure-entra-id |
| Role definitions: Cognitive Services User and Foundry User (formerly Azure AI User; its built-in id is in a comment of `main.bicep`) carry the same data actions, `Microsoft.CognitiveServices/*` | https://learn.microsoft.com/azure/role-based-access-control/built-in-roles/ai-machine-learning |
| Cognitive Services User called "the least-privilege role for keyless model invocation"; Foundry User called broader | https://learn.microsoft.com/azure/developer/ai/how-to/deploy-claude-foundry |
| Inference endpoint: `https://<resource>.openai.azure.com/openai/v1/` (also `https://<resource>.services.ai.azure.com/openai/v1/`); no `api-version` on that route; the deployment name goes in the `model` field | https://learn.microsoft.com/azure/foundry/foundry-models/concepts/endpoints and https://learn.microsoft.com/azure/foundry/openai/api-version-lifecycle |
| Standard deployment types are pay-per-token; Global, Data Zone and regional types differ in where data is processed | https://learn.microsoft.com/azure/foundry/foundry-models/concepts/deployment-types |
| Quota is per subscription, region, model and deployment type, in tokens per minute; capacity 10 gives a 10,000 tokens-per-minute limit; `az cognitiveservices usage list --location`; the model capacities API and its `2024-10-01` version | https://learn.microsoft.com/azure/foundry/openai/how-to/quota |
| `az cognitiveservices model list --location`, and the field `model.lifecycleStatus` | https://learn.microsoft.com/cli/azure/cognitiveservices/model and the troubleshooting table of https://learn.microsoft.com/azure/foundry/how-to/create-resource-template |
| A deleted resource keeps its name for 48 hours unless purged; purge commands; purge needs Contributor at subscription level | https://learn.microsoft.com/azure/ai-services/recover-purge-resources and https://learn.microsoft.com/cli/azure/cognitiveservices/account |
| Projects have no soft delete | https://learn.microsoft.com/azure/foundry/how-to/high-availability-resiliency |
| `AZURE_CONFIG_DIR` moves the Azure CLI configuration and token cache to another folder | https://learn.microsoft.com/cli/azure/use-azure-cli-successfully-tips and https://learn.microsoft.com/cli/azure/azure-cli-configuration |
| A `.bicepparam` file is deployed with `--parameters <file>` alone (no `--template-file`); Azure CLI 2.53.0 or later | https://learn.microsoft.com/azure/azure-resource-manager/bicep/parameter-files |
| Claude models need `modelProviderData` at deployment and an eligible paid subscription; their endpoint is `https://<resource>.services.ai.azure.com/anthropic/v1/messages` | https://learn.microsoft.com/azure/developer/ai/how-to/deploy-claude-foundry and https://learn.microsoft.com/azure/foundry/foundry-models/how-to/use-foundry-models-claude |

### Where Learn does not agree with itself

1. **The role.** The page about calling models with Microsoft Entra ID names *Cognitive Services User*.
   The page about access control in Foundry
   (https://learn.microsoft.com/azure/foundry/concepts/rbac-foundry) says to give *Foundry User* on the
   Foundry resource and not to use roles whose name starts with "Cognitive Services". Both roles carry
   the same data actions, so either should let the call through. I took Cognitive Services User: it is
   the one named for this exact use and it has fewer management permissions. To use the other, set the
   parameter `inferenceRoleDefinitionId` to the built-in id of Foundry User (in a comment of `main.bicep`).
2. **The token audience.** The current Foundry pages say the token "must be issued with scope
   `https://ai.azure.com/.default`". The REST reference of the same route
   (https://learn.microsoft.com/rest/api/microsoft-foundry/azureopenai/models) lists
   `https://cognitiveservices.azure.com/.default`. Step 7 tries both.

### Not verified

Written before the deployment. Settled since: the template was deployed (so it is accepted by
Azure), and the resource provider did need registering on the new subscription. Still open:

- Which of the commands of steps 1 to 9 were run as written, and whether what-if was run: not
  recorded. The teardown (step 9) has not been run. The commands' arguments were read on Learn
  or in the help of the installed Azure CLI 2.92.0.
- Prices in my subscription.
- That the Foundry resource and the project cost nothing when idle.
- The `kind` field in the output of `az cognitiveservices model list` (from memory).
- That a purge works after the resource group is gone. Learn requires the resource group for a
  *recovery*; it does not say for a purge.
- That creating the deployment after the project (the `dependsOn` in the module) is needed. It is a
  precaution against two changes to one resource at the same time; it costs a few seconds.
- The model version policy. The template leaves it at the service default
  (`OnceNewDefaultVersionAvailable`, read back), so Azure may move the deployment to a newer default
  version. The runs of 16 November 2026 were on version `2026-09-22`.

## Differences with `agents/twin_agents/harness.py`: settled on 16 November 2026

These were listed from Microsoft Learn before anything ran. What the runs showed, and
what the harness does now:

| Point | Before | Settled |
|---|---|---|
| Token audience | Harness: `https://cognitiveservices.azure.com/.default`. Foundry pages on Learn: `https://ai.azure.com/.default` | Measured: the deployment accepts both. The harness keeps the first; nothing changed |
| Base URL | "endpoint of the deployment", provider type `azure` by default | Measured: type `azure` with the resource host (`https://<name>.openai.azure.com`) works. The harness's text now says "the resource's host". Type `openai` with the `/openai/v1/` URL was not run |
| Route | Chat completions unless told otherwise | Measured: refused with tools (HTTP 400). The harness now uses the Responses route by default for provider types `azure` and `openai`; `TWIN_AGENT_WIRE_API` still overrides |
| API version | Optional | Agrees: the v1 route takes none. None was set |
| Key fallback (`TWIN_AGENT_API_KEY`) | Possible in the code | Removed. With keys disabled a key can never work; the harness refuses to start when the variable is set |
| Sign-in used for the token | Whatever `az` finds; the steps above use a separate folder | I signed in on the default configuration; no folder variable is needed (step 1). The harness keeps the token in memory for five minutes: measured, the runtime asks for it before every model call, and one `az` call took 2.8 s |
| Model id (`TWIN_AGENT_MODEL=gpt-6-luna`) | Not verified what the runtime does with a name it may not know | Measured: the runtime reports a conversation limit of 128,000 tokens for it. Whether that is the model's real limit was not checked on Learn. See `agents/README.md`, "Every run fits the ledger" |
