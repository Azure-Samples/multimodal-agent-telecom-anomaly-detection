# MLOps - Azure Machine Learning

MLOps modules for Azure Machine Learning workflows including dataset management, data labeling, and training
pipelines.

## Overview

This directory contains tools and scripts for managing the complete ML lifecycle in Azure ML:

- **dataset_registration/**: Register and version datasets with create/append modes
- **pipelines/**: AML training and validation pipelines (coming soon)

## Quick Start

### 1. Install Dependencies

```shell
# Install MLOps dependencies (shared for all modules)
pip install -r requirements.txt

# Or install all project dependencies
task deps:install
```

### 2. Configure Azure Credentials

#### Option A: Azure CLI (Recommended for Local Development)

```shell
az login
az account set --subscription YOUR_SUBSCRIPTION_ID
```

#### Option B: Service Principal (CI/CD)

```shell
export AZURE_CLIENT_ID="xxx"
export AZURE_TENANT_ID="xxx"
export AZURE_CLIENT_SECRET="xxx"
```

#### Option C: Managed Identity (Azure-Hosted)

No configuration needed - automatically uses assigned identity.

### 3. Setup Configuration Files

Copy and edit configuration templates:

```shell
# Dataset registration
cd src/mlops/src/dataset_registration/config
cp dataset_config.template.yaml dataset_config.yaml
# Edit dataset_config.yaml with your settings
```

Update with your Azure ML workspace details:

```yaml
workspace:
  subscription_id: "YOUR_SUBSCRIPTION_ID"
  resource_group: "YOUR_RESOURCE_GROUP"
  workspace_name: "YOUR_WORKSPACE_NAME"
```

## Modules

### Dataset Registration

Register datasets in Azure ML workspace with versioning and metadata.

#### See Also

[dataset_registration/README.md](dataset_registration/README.md)

#### Quick Example

```shell
cd dataset_registration
python register_dataset.py --config config/dataset_config.yaml
```

Or use the task runner:

```shell
task mlops:dataset:register CONFIG=config/dataset_config.yaml
```

### Model Deployment

Deploy models to Azure ML Managed Online Endpoints.

**See**: [src/inference/README.md](src/inference/README.md)

**Available**: Antenna Detection, SAM (Segment Anything Model)

```shell
# Deploy and test endpoints
cd src/inference
python deploy_endpoint.py
python scripts/test_sam_endpoint.py --image /path/to/image.jpg
```

### Data Labeling (Coming Soon)

Image annotation and labeling workflows using Azure ML Studio.

#### Planned Features (Data Labeling)

- Integration with Azure ML data labeling projects
- Support for image classification and object detection
- ML-assisted labeling capabilities
- Label export and dataset registration

### Pipelines (Coming Soon)

AML training and validation pipelines using Python SDK v2.

#### Planned Features (Pipelines)

- Training pipeline with hyperparameter tuning
- Model validation and evaluation
- Automated retraining workflows
- Model registration and deployment

## Typical Workflow

### 1. Register Dataset

```shell
cd dataset_registration

# Create new dataset
python register_dataset.py \
    --config config/dataset_config.yaml \
    --mode create \
    --dataset-name "antenna-construction-images"

# Or append to existing dataset
python register_dataset.py \
    --config config/dataset_config.yaml \
    --mode append \
    --dataset-name "antenna-construction-images" \
    --source-path "datasets/new_images" \
    --force
```

### 2. Label Data (Manual Process)

Use Azure ML Studio for data labeling:
- Navigate to [Azure ML data labeling portal](https://ml.azure.com/data/labeling)
- Create labeling project
- Assign labelers and complete annotations
- Export labeled dataset

### 3. Register Labeled Dataset

```shell
cd dataset_registration
python register_dataset.py \
    --config config/dataset_config.yaml \
    --mode create \
    --dataset-name "antenna-labeled-images"
```

### 4. Train Model (Coming Soon)

```shell
cd pipelines
python submit_training_pipeline.py \
    --config config/training_config.yaml \
    --dataset "antenna-labeled-images"
```

## Authentication

All modules use `DefaultAzureCredential` which tries authentication methods in order:

1. **Environment Variables** (Service Principal)
1. **Managed Identity** (Azure-hosted resources)
1. **Azure CLI** (az login)
1. **Visual Studio Code** (signed-in account)
1. **Interactive Browser** (fallback)

**Recommended**:

- Local Development: Azure CLI (`az login`)
- CI/CD Pipelines: Service Principal (environment variables)
- Azure Resources: Managed Identity (automatic)

## Security Best Practices

1. **Never Hardcode Credentials**: Use DefaultAzureCredential
1. **Use Managed Identity**: When running in Azure (Functions, VMs, AKS)
1. **Rotate Secrets**: Regular credential rotation for Service Principals
1. **Least Privilege**: Grant minimal required permissions
1. **Audit Access**: Monitor workspace access logs

## Project Structure

```text
src/mlops/
├── requirements.txt              # Shared dependencies
├── src/
│   ├── dataset_registration/
│   │   ├── register_dataset.py
│   │   ├── config/
│   │   │   ├── dataset_config.template.yaml  # Template (tracked)
│   │   │   └── dataset_config.yaml           # User config (gitignored)
│   │   └── README.md
│   ├── inference/
│   │   ├── score.py              # Custom scoring script
│   │   ├── conda.yaml            # Environment spec
│   │   ├── deploy_*.py           # Deployment scripts
│   │   ├── scripts/
│   │   │   └── test_sam_endpoint.py  # Test SAM endpoint
│   │   └── README.md
│   ├── deploy/
│   │   └── (deployment scripts)
│   └── pipelines/
│       └── README.md (coming soon)
├── dataset_registration/         # Dataset registration module
├── docs/                         # MLOps documentation
└── README.md (this file)
```

## Azure ML Resources

### Required Azure Resources

- **Azure Subscription**: Active subscription
- **Resource Group**: Container for Azure resources
- **Azure ML Workspace**: ML workspace with compute
- **Storage Account**: Blob storage for datasets (created with workspace)
- **Key Vault**: Secret management (created with workspace)

### Create Azure ML Workspace

#### Via Azure CLI

```shell
az ml workspace create \
    --name my-aml-workspace \
    --resource-group my-resource-group \
    --location eastus
```

#### Via Azure Portal

1. Navigate to [Azure Portal](https://portal.azure.com)
1. Search for "Machine Learning"
1. Click "Create"
1. Fill in workspace details
1. Review and create

## Troubleshooting

### Authentication Errors

**Problem**: `DefaultAzureCredentialError: No credential available`

**Solution**:

```shell
# Ensure Azure CLI is logged in
az login
az account show

# Verify subscription
az account list --output table
az account set --subscription YOUR_SUBSCRIPTION_ID
```

### Workspace Not Found

**Problem**: `WorkspaceException: Workspace not found`

**Solution**: Verify workspace exists and credentials have access:

```shell
az ml workspace show \
    --name YOUR_WORKSPACE_NAME \
    --resource-group YOUR_RESOURCE_GROUP
```

### Import Errors

**Problem**: `ModuleNotFoundError: No module named 'azure.ai.ml'`

**Solution**:

```shell
pip install azure-ai-ml azure-identity pyyaml
```

## Inference - Managed Online Endpoints

Deploy and test Azure ML Managed Online Endpoints for antenna detection and SAM segmentation.

### Quick Test

```shell
cd src/inference/scripts
python test_sam_endpoint.py
python test_sam_endpoint.py --image /path/to/image.jpg
```

### Endpoint Payload Examples

**SAM Endpoint** - Requires 5 fields for automatic segmentation:

```python
payload = {
    "input_data": {
        "columns": ["image", "input_points", "input_boxes", "input_labels", "multimask_output"],
        "data": [[image_b64, "[]", "[]", "[]", True]]
    }
}
```

**See**: [src/inference/README.md](src/inference/README.md) for complete documentation

## Next Steps

1. **Setup Azure ML Workspace**: Create workspace if needed
1. **Configure Authentication**: Setup Azure CLI or credentials
1. **Register Datasets**: Use dataset_registration module with create or append mode
1. **Label Data**: Use Azure ML Studio for data annotation (manual process)
1. **Register Labeled Datasets**: Use dataset_registration for labeled data
1. **Train Models**: Use pipelines module (coming soon)
1. **Deploy Models**: Use inference module to deploy to managed online endpoints
1. **Test Endpoints**: Use test_endpoint.py to validate deployments

## References

- [Azure ML Documentation](https://learn.microsoft.com/en-us/azure/machine-learning/)
- [Python SDK v2 Guide](https://learn.microsoft.com/en-us/azure/machine-learning/how-to-configure-cli)
- [Data Labeling Guide](https://learn.microsoft.com/en-us/azure/machine-learning/how-to-create-image-labeling-projects)
- [MLOps Best Practices](https://learn.microsoft.com/en-us/azure/machine-learning/concept-model-management-and-deployment)
- [Managed Online Endpoints](https://learn.microsoft.com/en-us/azure/machine-learning/concept-endpoints)
- [Get Endpoint Token API](https://learn.microsoft.com/en-us/rest/api/azureml/online-endpoints/get-token)
