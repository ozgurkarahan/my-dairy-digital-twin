// recall-agents: the one Azure thing this project is allowed to have.
// A resource group holding a Microsoft Foundry resource, one project, one model deployment
// and one role assignment. How to deploy and remove it: infra/README.md.
targetScope = 'subscription'

@description('Azure region. By default the region given to the deployment command with --location.')
param location string = deployment().location

@description('Name of the resource group.')
param resourceGroupName string = 'rg-recall-agents'

@description('Name of the Foundry resource: lowercase letters, numbers and hyphens, unique in Azure.')
@minLength(2)
@maxLength(64)
param foundryName string = 'recall-agents-${uniqueString(subscription().subscriptionId, resourceGroupName)}'

@description('Name of the Foundry project.')
param projectName string = 'recall-agents'

// The model has no default on purpose: model and region are chosen at deployment
// from what the subscription's quota allows (infra/README.md, step 2).
// Models that need a publisher attestation at deployment (Anthropic Claude) are not covered.
@description('Model format (publisher), as listed for the region.')
param modelFormat string

@description('Model name, as listed for the region.')
param modelName string

@description('Model version, as listed for the region.')
param modelVersion string

@description('Name of the model deployment.')
param deploymentName string

@description('Deployment type (SKU name), as listed for the model in the region.')
param deploymentSkuName string

@description('Deployment capacity in the unit of the SKU.')
@minValue(1)
param deploymentCapacity int

@description('Object id of the signed-in user who will call the model: `az ad signed-in-user show --query id -o tsv`.')
@minLength(36)
@maxLength(36)
param principalId string

@description('Type of that principal.')
@allowed([
  'User'
  'Group'
  'ServicePrincipal'
])
param principalType string = 'User'

// Default: Cognitive Services User, the role Microsoft Learn names for calling a deployed model with
// Microsoft Entra ID. The broader alternative is Foundry User, 53ca6127-db72-4b80-b1b0-d745d6d5456d.
@description('Role definition id (GUID) of the built-in role given to the principal on the Foundry resource.')
@minLength(36)
@maxLength(36)
param inferenceRoleDefinitionId string = 'a97b65f3-24c7-4388-baec-2e87135dc908'

var tags = {
  project: 'recall-agents'
  purpose: 'prototype'
}

resource resourceGroup 'Microsoft.Resources/resourceGroups@2025-04-01' = {
  name: resourceGroupName
  location: location
  tags: tags
}

module foundry 'modules/foundry.bicep' = {
  scope: resourceGroup
  name: 'foundry'
  params: {
    location: location
    tags: tags
    foundryName: foundryName
    projectName: projectName
    modelFormat: modelFormat
    modelName: modelName
    modelVersion: modelVersion
    deploymentName: deploymentName
    deploymentSkuName: deploymentSkuName
    deploymentCapacity: deploymentCapacity
    principalId: principalId
    principalType: principalType
    inferenceRoleDefinitionId: inferenceRoleDefinitionId
  }
}

// The three outputs in capitals carry the names agents/twin_agents/harness.py reads from the environment.
@description('TWIN_AGENT_BASE_URL for the harness default (TWIN_AGENT_PROVIDER_TYPE=azure): the resource host.')
output TWIN_AGENT_BASE_URL string = foundry.outputs.resourceHostUrl

@description('TWIN_AGENT_DEPLOYMENT: the deployment name sent on the wire.')
output TWIN_AGENT_DEPLOYMENT string = foundry.outputs.deploymentName

@description('TWIN_AGENT_MODEL: the name of the deployed model.')
output TWIN_AGENT_MODEL string = foundry.outputs.modelName

@description('Base URL to use instead when TWIN_AGENT_PROVIDER_TYPE=openai.')
output openAiV1BaseUrl string = foundry.outputs.openAiV1BaseUrl

@description('Endpoint of the Foundry resource as Azure reports it.')
output foundryEndpoint string = foundry.outputs.foundryEndpoint

@description('Version of the deployed model.')
output modelVersion string = foundry.outputs.modelVersion

@description('Name of the resource group, for teardown.')
output resourceGroupName string = resourceGroup.name

@description('Name of the Foundry resource, for the purge after teardown.')
output foundryName string = foundry.outputs.foundryName

@description('Name of the Foundry project.')
output projectName string = foundry.outputs.projectName

@description('Region of the resources, for the purge after teardown.')
output location string = location
