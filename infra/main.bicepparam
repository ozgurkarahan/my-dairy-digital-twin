using './main.bicep'

// EXAMPLE ONLY. Nothing here is a real choice.
// Copy this file to main.local.bicepparam (ignored by git) and replace every value below.
// No secret, no subscription id and no tenant id belong in this file.
// The region is not here: it is the --location of the deployment command.

// From the list of models the region offers to this subscription (infra/README.md, step 2).
param modelFormat = '<model format>'
param modelName = '<model name>'
param modelVersion = '<model version>'

// The name the harness sends as the model of each request.
param deploymentName = '<deployment name>'

// A per-token deployment type the model offers in the region, and a capacity within the quota.
param deploymentSkuName = '<sku name>'
param deploymentCapacity = 1

// Object id of the signed-in user: az ad signed-in-user show --query id -o tsv
param principalId = '00000000-0000-0000-0000-000000000000'
