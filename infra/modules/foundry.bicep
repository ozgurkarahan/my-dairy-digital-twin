// Microsoft Foundry for the recall-agents prototype: one Foundry resource, one project,
// one model deployment, one role assignment. Nothing else.
// Sources and the date each fact was read: infra/README.md, section "What was verified".

@description('Azure region of the Foundry resource and its project.')
param location string

@description('Tags put on every resource that accepts tags.')
param tags object

@description('Name of the Foundry resource. It is also the subdomain of its endpoints, so it must be unique in Azure.')
@minLength(2)
@maxLength(64)
param foundryName string

@description('Name of the Foundry project.')
@minLength(2)
@maxLength(64)
param projectName string

@description('Model format (publisher), as listed for the region, for example by `az cognitiveservices model list`.')
param modelFormat string

@description('Model name, as listed for the region.')
param modelName string

@description('Model version, as listed for the region.')
param modelVersion string

@description('Name of the model deployment. Clients send this name as the model of a request.')
param deploymentName string

@description('Deployment type (SKU name), as listed for the model in the region. A per-token type is expected.')
param deploymentSkuName string

@description('Deployment capacity in the unit of the SKU. For per-token types it is a rate limit, not a purchase.')
@minValue(1)
param deploymentCapacity int

@description('Object id of the principal that may call the model with Microsoft Entra ID: the signed-in user.')
@minLength(36)
@maxLength(36)
param principalId string

@description('Type of that principal.')
@allowed([
  'User'
  'Group'
  'ServicePrincipal'
])
param principalType string

@description('Role definition id (GUID) of the built-in role given to the principal on the Foundry resource.')
@minLength(36)
@maxLength(36)
param inferenceRoleDefinitionId string

// A Foundry resource is a Cognitive Services account of kind AIServices with project management enabled.
resource foundry 'Microsoft.CognitiveServices/accounts@2025-09-01' = {
  name: foundryName
  location: location
  tags: tags
  kind: 'AIServices'
  sku: {
    name: 'S0'
  }
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    allowProjectManagement: true
    customSubDomainName: foundryName
    // No keys: only Microsoft Entra ID tokens are accepted.
    disableLocalAuth: true
    // The agents run on the owner's machine, so the endpoint has to be reachable from the internet.
    publicNetworkAccess: 'Enabled'
  }
}

resource project 'Microsoft.CognitiveServices/accounts/projects@2025-09-01' = {
  parent: foundry
  name: projectName
  location: location
  tags: tags
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    displayName: projectName
    description: 'Prototype: agents of the dairy twin. Synthetic data only.'
  }
}

resource modelDeployment 'Microsoft.CognitiveServices/accounts/deployments@2025-09-01' = {
  parent: foundry
  name: deploymentName
  tags: tags
  sku: {
    name: deploymentSkuName
    capacity: deploymentCapacity
  }
  properties: {
    model: {
      format: modelFormat
      name: modelName
      version: modelVersion
    }
  }
  // Not a real dependency: it only makes the two child resources of the account be created one after the other.
  dependsOn: [
    project
  ]
}

// Role assignments accept no tags.
resource inferenceRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  scope: foundry
  name: guid(foundry.id, principalId, inferenceRoleDefinitionId)
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', inferenceRoleDefinitionId)
    principalId: principalId
    principalType: principalType
  }
}

@description('Name of the Foundry resource.')
output foundryName string = foundry.name

@description('Name of the Foundry project.')
output projectName string = project.name

@description('Endpoint of the Foundry resource as Azure reports it.')
output foundryEndpoint string = foundry.properties.endpoint

@description('Resource host for the harness with provider type "azure".')
output resourceHostUrl string = 'https://${foundryName}.openai.azure.com'

@description('OpenAI v1 base URL for the harness with provider type "openai".')
output openAiV1BaseUrl string = 'https://${foundryName}.openai.azure.com/openai/v1/'

@description('Name of the model deployment.')
output deploymentName string = modelDeployment.name

@description('Name of the deployed model.')
output modelName string = modelName

@description('Version of the deployed model.')
output modelVersion string = modelVersion
