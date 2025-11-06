# PowerShell deployment script for Windows
# Azure PromptFlow Function App Deployment Script

param(
    [string]$ResourceGroup = "rg-promptflow",
    [string]$Location = "eastus",
    [string]$FunctionAppName = "func-promptflow-$((Get-Date).ToString('yyyyMMddHHmm'))",
    [string]$StorageAccountName = "stpromptflow$((Get-Date).ToString('yyyyMMddHHmm'))",
    [string]$AppInsightsName = "promptflow-insights"
)

Write-Host "🚀 Starting Azure PromptFlow Function App deployment..." -ForegroundColor Green

# Check if Azure CLI is installed
try {
    az --version | Out-Null
} catch {
    Write-Host "❌ Azure CLI is not installed. Please install it first." -ForegroundColor Red
    exit 1
}

# Check Azure login
Write-Host "🔐 Checking Azure login status..." -ForegroundColor Blue
try {
    az account show | Out-Null
} catch {
    Write-Host "Please login to Azure:" -ForegroundColor Yellow
    az login
}

# Create resource group
Write-Host "📦 Creating resource group: $ResourceGroup" -ForegroundColor Blue
az group create --name $ResourceGroup --location $Location

# Create storage account
Write-Host "💾 Creating storage account: $StorageAccountName" -ForegroundColor Blue
az storage account create `
    --name $StorageAccountName `
    --resource-group $ResourceGroup `
    --location $Location `
    --sku Standard_LRS

# Get storage connection string
Write-Host "🔗 Getting storage connection string..." -ForegroundColor Blue
$StorageConnectionString = az storage account show-connection-string `
    --name $StorageAccountName `
    --resource-group $ResourceGroup `
    --query connectionString `
    --output tsv

# Create Application Insights
Write-Host "📊 Creating Application Insights: $AppInsightsName" -ForegroundColor Blue
az monitor app-insights component create `
    --app $AppInsightsName `
    --location $Location `
    --resource-group $ResourceGroup

# Get Application Insights connection string
Write-Host "🔗 Getting Application Insights connection string..." -ForegroundColor Blue
$AppInsightsConnectionString = az monitor app-insights component show `
    --app $AppInsightsName `
    --resource-group $ResourceGroup `
    --query connectionString `
    --output tsv

# Create Function App
Write-Host "⚡ Creating Function App: $FunctionAppName" -ForegroundColor Blue
az functionapp create `
    --resource-group $ResourceGroup `
    --consumption-plan-location $Location `
    --runtime python `
    --runtime-version 3.9 `
    --functions-version 4 `
    --name $FunctionAppName `
    --storage-account $StorageAccountName `
    --app-insights $AppInsightsName

# Prompt for Azure OpenAI configuration
Write-Host ""
Write-Host "🤖 Azure OpenAI Configuration Required" -ForegroundColor Yellow
$AzureOpenAIEndpoint = Read-Host "Azure OpenAI Endpoint (e.g., https://your-resource.openai.azure.com/)"
$AzureOpenAIAPIKey = Read-Host "Azure OpenAI API Key" -MaskInput
$AzureOpenAIDeploymentName = Read-Host "Azure OpenAI Deployment Name (default: gpt-4o)"
if ([string]::IsNullOrEmpty($AzureOpenAIDeploymentName)) {
    $AzureOpenAIDeploymentName = "gpt-4o"
}

# Configure application settings
Write-Host "⚙️ Configuring application settings..." -ForegroundColor Blue
az functionapp config appsettings set `
    --name $FunctionAppName `
    --resource-group $ResourceGroup `
    --settings `
    "AzureWebJobsStorage=$StorageConnectionString" `
    "APPLICATIONINSIGHTS_CONNECTION_STRING=$AppInsightsConnectionString" `
    "AZURE_OPENAI_ENDPOINT=$AzureOpenAIEndpoint" `
    "AZURE_OPENAI_API_KEY=$AzureOpenAIAPIKey" `
    "AZURE_OPENAI_API_VERSION=2024-02-15-preview" `
    "AZURE_OPENAI_DEPLOYMENT_NAME=$AzureOpenAIDeploymentName" `
    "OTEL_SERVICE_NAME=promptflow-entity-extraction" `
    "OTEL_SERVICE_VERSION=1.0.0" `
    "PYTHON_ENABLE_WORKER_EXTENSIONS=1" `
    "PYTHON_ISOLATE_WORKER_DEPENDENCIES=1"

# Deploy the function
Write-Host "🚀 Deploying function code..." -ForegroundColor Blue
try {
    func azure functionapp publish $FunctionAppName
} catch {
    Write-Host "⚠️ Azure Functions Core Tools not found. Please install and run:" -ForegroundColor Yellow
    Write-Host "func azure functionapp publish $FunctionAppName" -ForegroundColor White
}

# Get subscription ID for URLs
$SubscriptionId = az account show --query id --output tsv

# Output important information
Write-Host ""
Write-Host "✅ Deployment completed successfully!" -ForegroundColor Green
Write-Host ""
Write-Host "📋 Deployment Summary:" -ForegroundColor Blue
Write-Host "  Resource Group: $ResourceGroup" -ForegroundColor White
Write-Host "  Function App: $FunctionAppName" -ForegroundColor White
Write-Host "  Storage Account: $StorageAccountName" -ForegroundColor White
Write-Host "  Application Insights: $AppInsightsName" -ForegroundColor White
Write-Host ""
Write-Host "🌐 Function URLs:" -ForegroundColor Blue
Write-Host "  Process Text: https://$FunctionAppName.azurewebsites.net/api/process_text" -ForegroundColor White
Write-Host "  Health Check: https://$FunctionAppName.azurewebsites.net/api/health" -ForegroundColor White
Write-Host ""
Write-Host "📊 Monitoring:" -ForegroundColor Blue
Write-Host "  Application Insights: https://portal.azure.com/#resource/subscriptions/$SubscriptionId/resourceGroups/$ResourceGroup/providers/Microsoft.Insights/components/$AppInsightsName" -ForegroundColor White
Write-Host ""
Write-Host "🧪 Test your deployment:" -ForegroundColor Blue
Write-Host @"
Invoke-RestMethod -Uri "https://$FunctionAppName.azurewebsites.net/api/process_text" `
  -Method Post `
  -ContentType "application/json" `
  -Body '{"text": "John Smith from Microsoft will visit New York on December 15th, 2024."}'
"@ -ForegroundColor White
Write-Host ""
Write-Host "Happy coding! 🎉" -ForegroundColor Green