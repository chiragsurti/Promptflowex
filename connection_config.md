# Azure OpenAI Connection Configuration
# This file should be used to configure your Azure OpenAI connection
# You can create this connection using the Azure ML Studio or Azure CLI

# Connection details (set these in your environment or Azure ML workspace)
AZURE_OPENAI_ENDPOINT=your-azure-openai-endpoint
AZURE_OPENAI_API_KEY=your-azure-openai-api-key
AZURE_OPENAI_API_VERSION=2024-02-15-preview
AZURE_OPENAI_DEPLOYMENT_NAME=gpt-4o

# To create the connection via Azure CLI:
# az ml connection create -f azure_openai_connection.yaml -g <resource-group> -w <workspace-name>

# Or use the connection.yaml format below and create via Azure ML Studio