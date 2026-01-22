# Dataset Registration - Azure ML

Register and manage datasets in Azure Machine Learning workspace using Python SDK v2.

## Overview

This module provides scripts and utilities for dataset management in Azure ML, enabling:

- **Create Mode**: Register new datasets or create initial versions
- **Append Mode**: Add files to existing dataset versions without creating new versions
- Dataset versioning and tracking
- Metadata management (tags, descriptions)
- Multiple source support (local, blob storage, datastore)
- Secure authentication via DefaultAzureCredential

## Prerequisites

1. **Azure ML Workspace**: Create workspace in Azure portal
1. **Python 3.10+**: Ensure Python is installed
1. **Azure Authentication**: Configure credentials
   - Managed Identity (Azure-hosted resources)
   - Service Principal (CI/CD pipelines)
   - Interactive browser (local development)

## Installation

```shell
# Install required packages from mlops root
pip install -r ../requirements.txt
```

## Configuration

Copy the template and edit with your settings:

```shell
cp config/dataset_config.template.yaml config/dataset_config.yaml
```

Edit `config/dataset_config.yaml`:

```yaml
workspace:
  subscription_id: "YOUR_SUBSCRIPTION_ID"
  resource_group: "YOUR_RESOURCE_GROUP"
  workspace_name: "YOUR_WORKSPACE_NAME"

datasets:
  - name: "antenna-construction-images"
    path: "datasets/sample/0.0.1"
    asset_type: "uri_folder"
    description: "Antenna construction site images"
    version: "1"
    tags:
      project: "ads_anomaly_detection"
```

## Usage

### Two Operation Modes

The script supports two primary modes:

#### 1. Create Mode

Creates a new dataset or registers the first version. Use this when:

- Setting up a new dataset for the first time
- The dataset name doesn't exist in the workspace yet

```shell
python register_dataset.py \
    --config config/dataset_config.yaml \
    --mode create \
    --dataset-name "antenna-construction-images"
```

#### 2. Append Mode

Adds files directly to an existing dataset version without creating a new version. Use this when:

- You want to add more data to an existing dataset version
- You need to incrementally update a dataset without version proliferation
- You want to maintain the same version number while expanding the dataset

```shell
python register_dataset.py \
    --config config/dataset_config.yaml \
    --mode append \
    --dataset-name "antenna-construction-images" \
    --base-version 1 \
    --source-path "datasets/images/0.0.3" \
    --force
```

**How Append Mode Works:**

1. **Retrieves Existing Dataset**: Fetches the specified version (or latest if not specified)
1. **Parses Storage Path**: Extracts the blob storage container and path from the dataset URI
1. **Uploads New Files**: Uploads files from your local source directory directly to the existing dataset's blob storage location
1. **Updates Metadata**: Adds tags tracking the append operation (timestamp, file count)
1. **Preserves Version**: The dataset version number stays the same
1. **Skips Duplicates**: Files with the same name are skipped (unless overwrite is enabled)

**Result**: The dataset version now contains both the original files AND the newly uploaded files.

### Command-Line Arguments

| Argument | Required | Description |
|----------|----------|-------------|
| `--config` | Yes | Path to YAML configuration file |
| `--mode` | Yes | Operation mode: `create` or `append` |
| `--dataset-name` | Yes | Name of the dataset |
| `--base-version` | No | Specific version to append to (defaults to latest) |
| `--source-path` | No | Local directory path containing files to upload |
| `--force` | No | Skip confirmation prompts |

### Examples

#### Example 1: Create a New Dataset

```shell
# First time setup - creates version 1
python register_dataset.py \
    --config config/dataset_config.yaml \
    --mode create \
    --dataset-name "antenna-images"
```

#### Example 2: Append to Latest Version

```shell
# Adds files to the latest version
python register_dataset.py \
    --config config/dataset_config.yaml \
    --mode append \
    --dataset-name "antenna-images" \
    --source-path "datasets/new_images" \
    --force
```

#### Example 3: Append to Specific Version

```shell
# Adds files to version 1 specifically
python register_dataset.py \
    --config config/dataset_config.yaml \
    --mode append \
    --dataset-name "antenna-images" \
    --base-version 1 \
    --source-path "datasets/additional_data" \
    --force
```

#### Example 4: Using Configuration File Only

Update `config/dataset_config.yaml`:

```yaml
workspace:
  subscription_id: "YOUR_SUBSCRIPTION_ID"
  resource_group: "YOUR_RESOURCE_GROUP"
  workspace_name: "YOUR_WORKSPACE_NAME"

datasets:
  - name: "antenna-construction-images"
    path: "datasets/sample/0.0.1"
    asset_type: "uri_folder"
    description: "Antenna construction site images"
    version: "1"
    tags:
      project: "ads_anomaly_detection"
```

Then run:

```shell
python register_dataset.py --config config/dataset_config.yaml --mode create
```

### Register Dataset from Azure Blob Storage

Update config with azureml:// path:

```yaml
datasets:
  - name: "my-dataset"
    path: "azureml://datastores/workspaceblobstore/paths/my_data/"
    asset_type: "uri_folder"
```

### Programmatic Usage

#### Creating Datasets

```python
from register_dataset import DatasetRegistrar

# Initialize
registrar = DatasetRegistrar(
    subscription_id="xxx",
    resource_group="my-rg",
    workspace_name="my-ws"
)

# Create new dataset (version 1)
dataset = registrar.create_dataset_if_missing(
    name="antenna-images",
    path="datasets/antenna_images",
    description="Construction site images",
    tags={"project": "ads", "status": "raw"}
)

print(f"Created: {dataset.name} v{dataset.version}")
```

#### Appending to Datasets

```python
from register_dataset import DatasetRegistrar

# Initialize
registrar = DatasetRegistrar(
    subscription_id="xxx",
    resource_group="my-rg",
    workspace_name="my-ws"
)

# Append files to existing dataset version
dataset = registrar.append_to_dataset(
    name="antenna-images",
    new_data_path="datasets/new_images",
    base_version="1",  # Optional - defaults to latest
    additional_tags={"updated": "2025-11-04"}
)

print(f"Appended to: {dataset.name} v{dataset.version}")
print(f"Files uploaded: {dataset.tags.get('append_1_files_added', 'N/A')}")
```

### List Datasets

```python
# List all datasets
datasets = registrar.list_datasets()

# Filter by name
antenna_datasets = registrar.list_datasets(name_filter="antenna")

for ds in antenna_datasets:
    print(f"{ds.name} v{ds.version}: {ds.description}")
```

### Retrieve Dataset

```python
# Get latest version
dataset = registrar.get_dataset(name="antenna-images")

# Get specific version
dataset = registrar.get_dataset(name="antenna-images", version="2")

# Use in training script
print(f"Dataset path: {dataset.path}")
```

## Asset Types

- **uri_folder**: Directory of files (most common for images)
- **uri_file**: Single file
- **mltable**: MLTable format with schema (for labeled data)

## Authentication

The module uses `DefaultAzureCredential` which automatically tries:

1. **Managed Identity** (when running in Azure)
1. **Azure CLI** (az login)
1. **Visual Studio Code** (signed in account)
1. **Interactive Browser** (fallback)

### Setup Azure CLI Authentication

```shell
# Login
az login

# Set default subscription
az account set --subscription YOUR_SUBSCRIPTION_ID
```

## Best Practices

### When to Use Create vs. Append

**Use Create Mode When:**
- Setting up a dataset for the first time
- You want to maintain strict version control with immutable versions
- Creating distinct snapshots of data at different points in time
- Need to track lineage between dataset versions

**Use Append Mode When:**
- Incrementally collecting data over time
- Working with continuously growing datasets (e.g., construction site photos)
- Want to avoid version proliferation for minor additions
- Need all data under a single version for consistency

### Dataset Management Tips

1. **Version Control**: Use create mode for major dataset changes, append mode for incremental updates
1. **Descriptive Names**: Use clear, consistent naming conventions (e.g., "antenna-construction-images")
1. **Rich Metadata**: Add tags and descriptions for discoverability
1. **Track Appends**: The script automatically adds tags tracking append operations:
   - `append_count`: Number of times files were appended
   - `append_N_timestamp`: When the Nth append occurred
   - `append_N_files_added`: How many files were added in the Nth append
1. **Datastore Paths**: Prefer azureml:// paths for datasets in blob storage
1. **Security**: Never hardcode credentials - use DefaultAzureCredential
1. **File Naming**: Use unique filenames to avoid conflicts when appending

## Example Workflows

### Workflow 1: Initial Dataset Setup

```shell
# 1. Create dataset version 1 with initial data
python register_dataset.py \
    --config config/dataset_config.yaml \
    --mode create \
    --dataset-name "antenna-construction-images" \
    --source-path "datasets/images/batch_1"

# Result: Version 1 created with batch_1 files
```

### Workflow 2: Incremental Data Collection

```shell
# 1. Create initial dataset
python register_dataset.py \
    --config config/dataset_config.yaml \
    --mode create \
    --dataset-name "antenna-images"

# 2. Add more data as it becomes available (week 2)
python register_dataset.py \
    --config config/dataset_config.yaml \
    --mode append \
    --dataset-name "antenna-images" \
    --source-path "datasets/week2_images" \
    --force

# 3. Continue adding data (week 3)
python register_dataset.py \
    --config config/dataset_config.yaml \
    --mode append \
    --dataset-name "antenna-images" \
    --source-path "datasets/week3_images" \
    --force

# Result: Version 1 now contains week1 + week2 + week3 data
```

### Workflow 3: Upload and Register Local Data

```shell
# 1. Create dataset pointing to local files
python register_dataset.py \
    --config config/dataset_config.yaml \
    --mode create \
    --dataset-name "my-dataset" \
    --source-path "./local_data"

# 2. Later, append additional local files
python register_dataset.py \
    --config config/dataset_config.yaml \
    --mode append \
    --dataset-name "my-dataset" \
    --source-path "./more_local_data" \
    --force
```

### Workflow 4: Register Training/Validation/Test Splits

```yaml
datasets:
  - name: "antenna-train"
    path: "datasets/labeled/train"
        tags: {split: "train"}

  - name: "antenna-val"
    path: "datasets/labeled/validation"
    tags: {split: "validation"}

  - name: "antenna-test"
    path: "datasets/labeled/test"
    tags: {split: "test"}
```

Create each split:

```shell
python register_dataset.py \
    --config config/train_split_config.yaml \
    --mode create \
    --dataset-name "antenna-train"

python register_dataset.py \
    --config config/val_split_config.yaml \
    --mode create \
    --dataset-name "antenna-val"

python register_dataset.py \
    --config config/test_split_config.yaml \
    --mode create \
    --dataset-name "antenna-test"
```

## How It Works Internally

### Create Mode Flow

1. **Check Existence**: Verifies if dataset name already exists
1. **Skip if Exists**: If dataset exists, logs message and exits
1. **Upload Files**: If source path provided, uploads files to blob storage
1. **Create Dataset**: Registers dataset in Azure ML with metadata
1. **Return Result**: Returns dataset object with version info

### Append Mode Flow

1. **Retrieve Dataset**: Fetches specified version (or latest)
1. **Parse URI**: Extracts datastore name and blob storage path
1. **Get Container Client**: Obtains blob storage container client
1. **Upload Files**: Uploads files from source path to dataset's existing blob location
1. **Update Metadata**: Adds tags tracking the append operation
1. **Update Dataset**: Updates dataset metadata (same version, new tags)
1. **Return Result**: Returns updated dataset object

### Key Components

- **`DatasetRegistrar`**: Main class coordinating all operations
- **`create_dataset_if_missing()`**: Creates new dataset if it doesn't exist
- **`append_to_dataset()`**: Adds files to existing dataset version
- **`_upload_directory()`**: Recursively uploads local files to blob storage
- **`_parse_azureml_path()`**: Parses azureml:// URIs to extract storage info
- **`_get_container_client()`**: Creates authenticated blob container client

### Authentication Chain

Uses `DefaultAzureCredential` which tries methods in this order:

1. **Environment Variables** (Service Principal: AZURE_CLIENT_ID, AZURE_TENANT_ID, AZURE_CLIENT_SECRET)
1. **Managed Identity** (When running in Azure resources)
1. **Azure CLI** (az login credentials)
1. **Visual Studio Code** (Signed-in VS Code account)
1. **Interactive Browser** (Fallback for local development)

## Troubleshooting

### Common Issues

#### Authentication Failed

**Problem**: `DefaultAzureCredentialError: No credential available`

**Solution**:

```shell
# Ensure Azure CLI is logged in
az login
az account show

# Set the correct subscription
az account set --subscription YOUR_SUBSCRIPTION_ID

# Or set service principal environment variables
export AZURE_CLIENT_ID="xxx"
export AZURE_TENANT_ID="xxx"
export AZURE_CLIENT_SECRET="xxx"
```

#### Permission Denied on Blob Storage

**Problem**: `AuthorizationPermissionMismatch` when appending files

**Solution**: Ensure you have "Storage Blob Data Contributor" role on the storage account:

```shell
# Get storage account name from workspace
az ml workspace show \
    --name YOUR_WORKSPACE \
    --resource-group YOUR_RG \
    --query storage_account -o tsv

# Assign role
az role assignment create \
    --assignee YOUR_USER_EMAIL \
    --role "Storage Blob Data Contributor" \
    --scope /subscriptions/YOUR_SUB_ID/resourceGroups/YOUR_RG/providers/Microsoft.Storage/storageAccounts/YOUR_STORAGE_ACCOUNT
```

Wait 5-10 minutes for the role assignment to propagate, then retry.

#### Dataset Not Found

**Problem**: `Dataset 'xyz' not found` when using append mode

**Solution**:
1. Verify dataset exists:

```shell
az ml data list --workspace-name YOUR_WS --resource-group YOUR_RG
```

1. Check dataset name spelling
1. Ensure you have read permissions on the workspace

#### Source Path Does Not Exist

**Problem**: `FileNotFoundError: New data path does not exist`

**Solution**: Verify the local path exists and contains files:

```shell
# PowerShell
Test-Path "datasets/images/0.0.3"
Get-ChildItem "datasets/images/0.0.3"

# Bash
ls -la datasets/images/0.0.3
```

#### Files Already Exist (Skipped)

**Behavior**: Files with the same name in the target location are skipped by default

**Solution**: This is normal behavior to prevent overwrites. If you need to replace files:
1. Use unique filenames for new data
1. Or delete the old files from blob storage first

### Required Azure Permissions

For the script to work, you need:

1. **Azure ML Workspace**:
   - Role: "AzureML Data Scientist" or "Contributor"
   - Permissions: Read/Write datasets

1. **Storage Account**:
   - Role: "Storage Blob Data Contributor" (for append mode)
   - Permissions: List, Read, Write blobs

1. **Subscription/Resource Group**:
   - Role: "Reader" (minimum)
   - Permissions: List resources

## Next Steps

1. Register your datasets using the provided scripts
1. Verify registration in Azure ML Studio: [Azure ML Studio data view](https://ml.azure.com/data)
1. Use registered datasets in training pipelines
1. Set up [data labeling projects](../../docs/DATA_LABELING_GUIDE.md)

## References

- [Azure ML Datasets Documentation](https://learn.microsoft.com/en-us/azure/machine-learning/how-to-manage-models)
- [Python SDK v2 Reference](https://learn.microsoft.com/en-us/python/api/overview/azure/ai-ml-readme)
- [Data Asset Management](https://learn.microsoft.com/en-us/azure/machine-learning/how-to-create-data-assets)
