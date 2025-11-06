#!/bin/bash

# Azure PromptFlow Function App Deployment Script
# This script automates the deployment of the PromptFlow application to Azure

set -e  # Exit on any error

# Configuration - Update these values
RESOURCE_GROUP="rg-promptflow"
LOCATION="eastus"
STORAGE_ACCOUNT="stpromptflow$(date +%s)"  # Add timestamp for uniqueness
APP_INSIGHTS="promptflow-insights"
FUNCTION_APP="func-promptflow-$(date +%s)"  # Add timestamp for uniqueness
PYTHON_VERSION="3.9"

echo "🚀 Starting Azure PromptFlow Function App deployment..."

# Check if Azure CLI is installed
if ! command -v az &> /dev/null; then
    echo "❌ Azure CLI is not installed. Please install it first."
    exit 1
fi

# Login check
echo "🔐 Checking Azure login status..."
if ! az account show &> /dev/null; then
    echo "Please login to Azure:"
    az login
fi

# Create resource group
echo "📦 Creating resource group: $RESOURCE_GROUP"
az group create --name $RESOURCE_GROUP --location $LOCATION

# Create storage account
echo "💾 Creating storage account: $STORAGE_ACCOUNT"
az storage account create \
    --name $STORAGE_ACCOUNT \
    --resource-group $RESOURCE_GROUP \
    --location $LOCATION \
    --sku Standard_LRS

# Get storage connection string
echo "🔗 Getting storage connection string..."
STORAGE_CONNECTION_STRING=$(az storage account show-connection-string \
    --name $STORAGE_ACCOUNT \
    --resource-group $RESOURCE_GROUP \
    --query connectionString \
    --output tsv)

# Create Application Insights
echo "📊 Creating Application Insights: $APP_INSIGHTS"
az monitor app-insights component create \
    --app $APP_INSIGHTS \
    --location $LOCATION \
    --resource-group $RESOURCE_GROUP

# Get Application Insights connection string
echo "🔗 Getting Application Insights connection string..."
APP_INSIGHTS_CONNECTION_STRING=$(az monitor app-insights component show \
    --app $APP_INSIGHTS \
    --resource-group $RESOURCE_GROUP \
    --query connectionString \
    --output tsv)

# Create Function App
echo "⚡ Creating Function App: $FUNCTION_APP"
az functionapp create \
    --resource-group $RESOURCE_GROUP \
    --consumption-plan-location $LOCATION \
    --runtime python \
    --runtime-version $PYTHON_VERSION \
    --functions-version 4 \
    --name $FUNCTION_APP \
    --storage-account $STORAGE_ACCOUNT \
    --app-insights $APP_INSIGHTS

# Prompt for Azure OpenAI configuration
echo ""
echo "🤖 Azure OpenAI Configuration Required"
echo "Please provide your Azure OpenAI details:"
read -p "Azure OpenAI Endpoint (e.g., https://your-resource.openai.azure.com/): " AZURE_OPENAI_ENDPOINT
read -s -p "Azure OpenAI API Key: " AZURE_OPENAI_API_KEY
echo ""
read -p "Azure OpenAI Deployment Name (default: gpt-4o): " AZURE_OPENAI_DEPLOYMENT_NAME
AZURE_OPENAI_DEPLOYMENT_NAME=${AZURE_OPENAI_DEPLOYMENT_NAME:-gpt-4o}

# Configure application settings
echo "⚙️ Configuring application settings..."
az functionapp config appsettings set \
    --name $FUNCTION_APP \
    --resource-group $RESOURCE_GROUP \
    --settings \
    "AzureWebJobsStorage=$STORAGE_CONNECTION_STRING" \
    "APPLICATIONINSIGHTS_CONNECTION_STRING=$APP_INSIGHTS_CONNECTION_STRING" \
    "AZURE_OPENAI_ENDPOINT=$AZURE_OPENAI_ENDPOINT" \
    "AZURE_OPENAI_API_KEY=$AZURE_OPENAI_API_KEY" \
    "AZURE_OPENAI_API_VERSION=2024-02-15-preview" \
    "AZURE_OPENAI_DEPLOYMENT_NAME=$AZURE_OPENAI_DEPLOYMENT_NAME" \
    "OTEL_SERVICE_NAME=promptflow-entity-extraction" \
    "OTEL_SERVICE_VERSION=1.0.0" \
    "PYTHON_ENABLE_WORKER_EXTENSIONS=1" \
    "PYTHON_ISOLATE_WORKER_DEPENDENCIES=1"

# Deploy the function
echo "🚀 Deploying function code..."
if command -v func &> /dev/null; then
    func azure functionapp publish $FUNCTION_APP
else
    echo "⚠️ Azure Functions Core Tools not found. Please install and run:"
    echo "func azure functionapp publish $FUNCTION_APP"
fi

# Output important information
echo ""
echo "✅ Deployment completed successfully!"
echo ""
echo "📋 Deployment Summary:"
echo "  Resource Group: $RESOURCE_GROUP"
echo "  Function App: $FUNCTION_APP"
echo "  Storage Account: $STORAGE_ACCOUNT"
echo "  Application Insights: $APP_INSIGHTS"
echo ""
echo "🌐 Function URLs:"
echo "  Process Text: https://$FUNCTION_APP.azurewebsites.net/api/process_text"
echo "  Health Check: https://$FUNCTION_APP.azurewebsites.net/api/health"
echo ""
echo "📊 Monitoring:"
echo "  Application Insights: https://portal.azure.com/#resource/subscriptions/$(az account show --query id -o tsv)/resourceGroups/$RESOURCE_GROUP/providers/Microsoft.Insights/components/$APP_INSIGHTS"
echo ""
echo "🧪 Test your deployment:"
echo 'curl -X POST "https://'$FUNCTION_APP'.azurewebsites.net/api/process_text" \'
echo '  -H "Content-Type: application/json" \'
echo '  -d '"'"'{"text": "John Smith from Microsoft will visit New York on December 15th, 2024."}'"'"''
echo ""
echo "Happy coding! 🎉"