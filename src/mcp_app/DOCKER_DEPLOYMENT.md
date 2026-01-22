# MCP App - Docker Deployment Guide

This guide covers building and deploying the MCP App container to Azure Container Registry (ACR).

## Prerequisites

- **Docker** installed and running
- **Azure CLI** installed and logged in (`az login`)
- **ACR access** - Push permissions to the target registry
- **Azure Functions Core Tools** (for local testing)

## Build and Deploy to ACR

### 1. Set Variables

```bash
# Replace with your ACR name
ACR_NAME="your-acr-name"
IMAGE_NAME="mcp-app"
TAG="latest"  # or use version tags like "v1.0.0"

# Full image reference
IMAGE_FULL="${ACR_NAME}.azurecr.io/${IMAGE_NAME}:${TAG}"
```

### 2. Login to ACR

```bash
az acr login --name ${ACR_NAME}
```

### 3. Build Docker Image

From the `src/mcp_app` directory:

```bash
cd src/mcp_app
docker build -t ${IMAGE_FULL} .
```

**Alternative: Build with ACR Tasks** (recommended for CI/CD):

```bash
az acr build \
  --registry ${ACR_NAME} \
  --image ${IMAGE_NAME}:${TAG} \
  --file Dockerfile \
  .
```

### 4. Push Image to ACR

If you built locally:

```bash
docker push ${IMAGE_FULL}
```

> **Note**: ACR Tasks (`az acr build`) automatically pushes the image after building.

### 5. Verify Image in ACR

```bash
az acr repository show --name ${ACR_NAME} --repository ${IMAGE_NAME}
az acr repository show-tags --name ${ACR_NAME} --repository ${IMAGE_NAME}
```

## Local Testing

Test the container locally before deploying:

```bash
# Run container
docker run -p 8080:80 \
  -e AzureWebJobsStorage="UseDevelopmentStorage=true" \
  ${IMAGE_FULL}

# Test health endpoint
curl http://localhost:8080/api/health
```

## Deploy to Azure

### Option A: Azure Container Apps (Recommended)

```bash
RESOURCE_GROUP="your-resource-group"
CONTAINER_APP_NAME="mcp-app"
CONTAINER_APP_ENV="your-environment"

az containerapp create \
  --name ${CONTAINER_APP_NAME} \
  --resource-group ${RESOURCE_GROUP} \
  --environment ${CONTAINER_APP_ENV} \
  --image ${IMAGE_FULL} \
  --target-port 80 \
  --ingress external \
  --registry-server ${ACR_NAME}.azurecr.io \
  --cpu 0.5 \
  --memory 1.0Gi
```

### Option B: Azure Functions on Container

```bash
FUNCTION_APP_NAME="your-function-app"
STORAGE_ACCOUNT="your-storage-account"

# Create Function App with container support
az functionapp create \
  --name ${FUNCTION_APP_NAME} \
  --resource-group ${RESOURCE_GROUP} \
  --storage-account ${STORAGE_ACCOUNT} \
  --deployment-container-image-name ${IMAGE_FULL} \
  --functions-version 4 \
  --os-type Linux
```

### Option C: Azure App Service

```bash
APP_SERVICE_PLAN="your-app-service-plan"
WEB_APP_NAME="your-web-app"

az webapp create \
  --resource-group ${RESOURCE_GROUP} \
  --plan ${APP_SERVICE_PLAN} \
  --name ${WEB_APP_NAME} \
  --deployment-container-image-name ${IMAGE_FULL}
```

## Environment Variables

Configure these environment variables in your Azure service:

```bash
# Required
AzureWebJobsStorage="<connection-string>"
AZURE_CLIENT_ID="<managed-identity-client-id>"
AZURE_TENANT_ID="<tenant-id>"

# Optional
ENABLE_DEBUGPY="0"  # Set to "1" only for debugging
DEBUGPY_PORT="9092"
```

### Setting Environment Variables

**Container Apps:**

```bash
az containerapp update \
  --name ${CONTAINER_APP_NAME} \
  --resource-group ${RESOURCE_GROUP} \
  --set-env-vars \
    AzureWebJobsStorage="<value>" \
    AZURE_CLIENT_ID="<value>"
```

**Function App:**

```bash
az functionapp config appsettings set \
  --name ${FUNCTION_APP_NAME} \
  --resource-group ${RESOURCE_GROUP} \
  --settings \
    AzureWebJobsStorage="<value>" \
    AZURE_CLIENT_ID="<value>"
```

## CI/CD Integration

### GitHub Actions Example

```yaml
name: Build and Deploy MCP App

on:
  push:
    branches: [main]
    paths:
      - 'src/mcp_app/**'

env:
  ACR_NAME: your-acr-name
  IMAGE_NAME: mcp-app

jobs:
  build-and-push:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      
      - name: Login to ACR
        uses: azure/docker-login@v1
        with:
          login-server: ${{ env.ACR_NAME }}.azurecr.io
          username: ${{ secrets.ACR_USERNAME }}
          password: ${{ secrets.ACR_PASSWORD }}
      
      - name: Build and push
        run: |
          cd src/mcp_app
          docker build -t ${{ env.ACR_NAME }}.azurecr.io/${{ env.IMAGE_NAME }}:${{ github.sha }} .
          docker push ${{ env.ACR_NAME }}.azurecr.io/${{ env.IMAGE_NAME }}:${{ github.sha }}
```

## Troubleshooting

### Build Issues

**Problem**: Dependencies fail to install

**Solution**: Ensure `requirements.txt` is complete and compatible with Python 3.10

```bash
# Test locally first
cd src/mcp_app
python -m pip install -r requirements.txt
```

### Runtime Issues

**Problem**: Function app doesn't start

**Solution**: Check logs and verify environment variables

```bash
# Container Apps logs
az containerapp logs show \
  --name ${CONTAINER_APP_NAME} \
  --resource-group ${RESOURCE_GROUP} \
  --follow

# Function App logs
az webapp log tail \
  --name ${FUNCTION_APP_NAME} \
  --resource-group ${RESOURCE_GROUP}
```

### Authentication Issues

**Problem**: Cannot access Azure resources

**Solution**: Enable managed identity and grant appropriate roles

```bash
# Enable system-assigned managed identity
az containerapp identity assign \
  --name ${CONTAINER_APP_NAME} \
  --resource-group ${RESOURCE_GROUP} \
  --system-assigned

# Grant roles (example: Storage Blob Data Contributor)
PRINCIPAL_ID=$(az containerapp identity show \
  --name ${CONTAINER_APP_NAME} \
  --resource-group ${RESOURCE_GROUP} \
  --query principalId -o tsv)

az role assignment create \
  --assignee ${PRINCIPAL_ID} \
  --role "Storage Blob Data Contributor" \
  --scope "/subscriptions/<subscription-id>/resourceGroups/${RESOURCE_GROUP}"
```

## Image Tagging Strategy

Use semantic versioning for production:

```bash
# Development
docker tag ${IMAGE_FULL} ${ACR_NAME}.azurecr.io/${IMAGE_NAME}:dev

# Staging
docker tag ${IMAGE_FULL} ${ACR_NAME}.azurecr.io/${IMAGE_NAME}:staging

# Production releases
docker tag ${IMAGE_FULL} ${ACR_NAME}.azurecr.io/${IMAGE_NAME}:v1.0.0
docker tag ${IMAGE_FULL} ${ACR_NAME}.azurecr.io/${IMAGE_NAME}:v1.0
docker tag ${IMAGE_FULL} ${ACR_NAME}.azurecr.io/${IMAGE_NAME}:v1
docker tag ${IMAGE_FULL} ${ACR_NAME}.azurecr.io/${IMAGE_NAME}:latest
```

## Cleanup

```bash
# Remove local images
docker rmi ${IMAGE_FULL}

# Delete from ACR
az acr repository delete \
  --name ${ACR_NAME} \
  --repository ${IMAGE_NAME} \
  --yes
```

## References

- [Azure Functions Docker Deployment](https://learn.microsoft.com/azure/azure-functions/functions-create-function-linux-custom-image)
- [Azure Container Registry Best Practices](https://learn.microsoft.com/azure/container-registry/container-registry-best-practices)
- [Azure Container Apps Documentation](https://learn.microsoft.com/azure/container-apps/)
