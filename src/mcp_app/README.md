# MCP App - Azure Functions MCP Server

Azure Functions-based Model Context Protocol (MCP) server for anomaly detection experimentation.

## Prerequisites

- **Python 3.10** - Primary/recommended version
- **[Azure Functions Core Tools v4](https://learn.microsoft.com/azure/azure-functions/functions-run-local)** - Required for local development
- **[Azure CLI](https://learn.microsoft.com/cli/azure/install-azure-cli)** - Required for Azure authentication
- **Virtual environment activated** - Required for all commands
- **Azure PostgreSQL Access** (for database tools):
  - **Microsoft Entra Administrator** access to the PostgreSQL Server resource
    - Configure in the Azure Portal under the PostgreSQL resource → **Authentication** section
    - Add your account as a Microsoft Entra Admin
  - **Firewall Rules** configured to allow your client IP address
    - Configure in the Azure Portal under the PostgreSQL resource → **Networking** section
    - Add your client IP to the firewall rules
- **Azure Blob Storage Access** (when using `FILE_STORAGE_TYPE=blob`):
  - **Storage Blob Data Contributor** role on the storage account
    - Required for reading and writing blobs
    - Contact your Azure subscription administrator to assign this role
    - Authenticate locally using `az login` after role assignment

Verify installations:

```bash
python --version    # Should show 3.10.x
func --version      # Should show 4.x.x
```

## Local Development

### 1. Configure Dependencies

From the repository root with virtual environment activated:

```bash
python -m pip install -r src/mcp_app/requirements.txt
```

Or use the task runner:

```bash
task deps:install:component COMPONENT=mcp_app
```

Log into the Azure CLI:

```bash
az login
```

Make sure to select the subscription where your Azure resources are located.

### 2. Configure Local Settings

Copy the sample configuration file and fill in your Azure OpenAI values:

```bash
cd src/mcp_app/src
cp local.settings.json.sample local.settings.json
```

Edit `local.settings.json` and update the following values:

| Setting | Description | Example |
|---------|-------------|---------|
| `AZURE_OPENAI_ENDPOINT` | Full Azure OpenAI endpoint URL including deployment path | `https://<your-unique-resouce-name>.services.ai.azure.com/models` |
| `AZURE_OPENAI_API_VERSION` | API version to use for Azure OpenAI requests | `2024-05-01-preview` |
| `AZURE_OPENAI_MODEL_DEFAULT` | Default model deployment name for general LLM operations (fallback) | `gpt-5` |
| `AZURE_OPENAI_MODEL_IMAGE_ANALYSIS` | Model deployment name for image analysis operations | `gpt-5` |
| `AZURE_OPENAI_MODEL_CD_ANALYZE` | Model deployment name for construction design PDF analysis | `gpt-5` |
| `DB_HOST` | PostgreSQL Flexible Server hostname | `<servername>.postgres.database.azure.com` |
| `DB_PORT` | PostgreSQL server port (default: 5432) | `5432` |
| `DB_NAME` | PostgreSQL database name | `site-gis` |
| `DB_USER` | PostgreSQL username (Microsoft Entra ID format) | `user@example.com` |
| `DB_USE_ENTRA_AUTH` | Enable Microsoft Entra ID passwordless authentication | `true` |
| `FILE_STORAGE_TYPE` | File storage backend: `local` for local filesystem, `blob` for Azure Blob Storage | `local` |
| `AZURE_STORAGE_ACCOUNT_NAME` | Azure Storage account name (required when `FILE_STORAGE_TYPE=blob`) | `mystorageaccount` |
| `AZURE_STORAGE_CONTAINER_NAME` | Azure Blob container name (required when `FILE_STORAGE_TYPE=blob`) | `images` |

**Note**: The other settings (`AzureWebJobsStorage`, `FUNCTIONS_WORKER_RUNTIME`, etc.) can be left as-is for local
development.

#### Azure ML Endpoint Configuration (Optional)

The following environment variables configure Azure ML endpoints for antenna detection, segmentation, and depth
estimation. These are optional and only required if using the `detect_antennas` or `generate_3d_bounding_boxes` MCP
tools:

| Setting | Description | Example |
|---------|-------------|---------|
| `AZURE_ML_SUBSCRIPTION_ID` | Azure subscription ID containing ML workspace | `00000000-0000-0000-0000-000000000000` |
| `AZURE_ML_RESOURCE_GROUP` | Resource group name for ML workspace | `my-resource-group` |
| `AZURE_ML_WORKSPACE_NAME` | Azure ML workspace name | `my-ml-workspace` |
| `AZURE_ML_ANTENNA_DETECTION_ENDPOINT` | Antenna detection model scoring endpoint | `https://<endpoint-name>.westus2.inference.ml.azure.com/score` |
| `AZURE_ML_ANTENNA_MODEL` | Antenna detection model version | `antenna-anomaly-detection-model:v3` |
| `AZURE_ML_ANTENNA_SCORE_THRESHOLD` | Minimum confidence score for detections (0.0-1.0) | `0.6` |
| `AZURE_ML_SAM_ENDPOINT` | SAM segmentation model scoring endpoint | `https://<sam-endpoint>.westus2.inference.ml.azure.com/score` |
| `AZURE_ML_DAM_ENDPOINT` | Depth Anything Model (DAM) scoring endpoint | `https://<dam-endpoint>.westus2.inference.ml.azure.com/score` |
| `AZURE_ML_DEPTH_ENCODER` | Depth model encoder size: `vits` (Small), `vitb` (Base), `vitl` (Large) | `vitb` |
| `AZURE_ML_DEPTH_METRIC` | Depth metric dataset: `vkitti`, `kitti`, `nyu` | `kitti` |
| `AZURE_ML_DEPTH_MAX_DEPTH` | Maximum depth value in meters | `40.0` |

**Note**: Authentication to Azure ML endpoints uses DefaultAzureCredential (same as `az login`). Ensure you're logged
in with `az login` before starting the function app.

### 3. LLM Configuration

The MCP app uses a **two-layer configuration system** for managing LLM requests:

1. **Environment Variables** (in `local.settings.json`) - Select which model deployments to use
1. **YAML Configuration** (in `llm_config.yaml`) - Define model-specific parameters

#### Configuration File Location

The LLM configuration file is located at:

```text
src/mcp_app/src/mcp_app/config/llm_config.yaml
```

#### Available Models

The following models are pre-configured in `llm_config.yaml`:

| Model | Default Parameters |
|-------|----------------|
| `gpt-5` |  |
| `gpt-4o` | `max_tokens: 8192`, `temperature: 0.0`, `top_p: 0.9`, `presence_penalty: 0.0`, `frequency_penalty: 0.0` |
| `mistral-medium-2505` | `max_tokens: 8192`, `temperature: 0.0`, `top_p: 0.9` |
| `Llama-4-Maverick-17B-128E-Instruct-FP8` | `max_tokens: 8192`, `temperature: 0.0`, `top_p: 0.9` |

#### Configuration Parameters Explained

Each model in `llm_config.yaml` can have the following parameters:

| Parameter | Type | Description |
|-----------|------|-------------|
| `model` | string | **Required.** Model identifier matching your Azure OpenAI deployment name. Must exactly match the deployment name in your Azure OpenAI resource. |
| `max_tokens` | integer | Maximum number of tokens the model can generate in the response. Includes both the prompt and completion. Higher values allow longer responses but consume more resources. Typical range: 100-128000 depending on model. |
| `max_completion_tokens` | integer | Maximum tokens for the completion only (excludes prompt tokens). Used by reasoning models like `gpt-5` to control response length separately from reasoning tokens. Allows the model to use additional tokens for internal reasoning. |
| `temperature` | float | Controls output randomness and creativity. **0.0** = deterministic, focused responses (best for factual tasks). **0.7** = balanced creativity. **1.0** = maximum creativity and variation (best for creative writing). Range: 0.0-2.0. |
| `top_p` | float | Nucleus sampling threshold. Controls diversity by considering only tokens whose cumulative probability exceeds this value. **0.1** = very focused, deterministic. **0.9** = diverse outputs. Use either `temperature` or `top_p`, not both. Range: 0.0-1.0. |
| `reasoning_effort` | string | **Reasoning models only** (e.g., `gpt-5`). Controls how much computational effort the model spends on reasoning. **`low`** = faster, simpler reasoning. **`medium`** = balanced. **`high`** = deeper analysis, slower responses. Use `high` for complex problem-solving. |
| `presence_penalty` | float | Penalizes tokens that have already appeared in the text, encouraging topic diversity. **Positive values** (0.0-2.0) discourage repetition. **Negative values** (-2.0-0.0) encourage staying on topic. **0.0** = no penalty. Useful for reducing redundancy. |
| `frequency_penalty` | float | Penalizes tokens based on their frequency in the text so far, reducing verbatim repetition. **Positive values** (0.0-2.0) reduce repetition. **Negative values** (-2.0-0.0) allow more repetition. **0.0** = no penalty. Useful for preventing the model from repeating phrases. |
| `model_extras` | object | Model-specific advanced parameters. Used for reasoning model (`gpt-5`) to specify `max_completion_tokens` and `reasoning_effort`. |

#### Parameter Priority

When making LLM requests, parameters are merged in this order (highest priority last):

1. **YAML defaults** - From `llm_config.yaml` for the selected model
1. **Runtime kwargs** - Parameters passed in code (override YAML defaults)

#### Adding a New Model

To add a new model configuration:

1. **Edit `llm_config.yaml`** and add a new entry under `models:`

   ```yaml
   models:
     my-custom-model:
       model: "my-custom-model"
       max_tokens: 4096
       temperature: 0.5
       top_p: 0.95
   ```

1. **Update `local.settings.json`** to use the new model (if needed):

   ```json
   {
     "Values": {
       "AZURE_OPENAI_MODEL_DEFAULT": "my-custom-model"
     }
   }
   ```

1. **Restart the function app** to load the new configuration

#### Reasoning Model Configuration

For reasoning model like `gpt-5`, configure `reasoning_effort` for the level of reasoning required.

```yaml
models:
  gpt-5:
    model: "gpt-5"
    model_extras:
      max_completion_tokens: 8192
      reasoning_effort: "high"  # Options: "low", "medium", "high"
```

Reasoning effort controls the depth of analysis:

- **`low`** - Faster responses, less thorough reasoning
- **`medium`** - Balanced speed and reasoning depth
- **`high`** - Slower responses, most thorough reasoning

### 4. Start the Function App

Navigate to the function app directory:

```bash
cd src/mcp_app/src
func start
```

The server will start on `http://localhost:7071` with the streamable HTTP endpoint at:

```text
http://localhost:7071/runtime/webhooks/mcp
```

You should see output indicating the function is running:

```text
Azure Functions Core Tools
Core Tools Version:       4.2.1+c3972ebc5fe0738986309e79a6b861828a9812d9 (64-bit)
Function Runtime Version: 4.1041.200.25360

[2025-10-09T21:21:55.779Z] MCP server endpoint: http://localhost:7071/runtime/webhooks/mcp
[2025-10-09T21:21:56.113Z] MCP server legacy SSE endpoint: http://localhost:7071/runtime/webhooks/mcp/sse
[2025-10-09T21:21:56.604Z] Worker process started and initialized.

Functions:

        hello_mcp: mcpToolTrigger

        log_snippet: mcpToolTrigger
```

## Testing the MCP Server locally

### Option 1: Using HTTP Test File

The `tool_call_samples.http` file contains pre-configured curl commands for testing.

**Using VS Code REST Client Extension:**

1. Install the "REST Client" extension (if not already installed)
1. Open `tool_call_samples.http`
1. Click "Send Request" above any `###` section

### Option 2: Using GitHub Copilot with MCP

1. **Ensure the function app is running** (`func start` in `src/mcp_app/src`)

1. **Configure MCP in VS Code** - The `.vscode/mcp.json` file should already be configured and ready to start:

   ```json
    {
        "servers": {
            "anomaly-functions-mcp": {
            "type": "http",
            "url": "http://localhost:7071/runtime/webhooks/mcp",
            }
        }
    }
   ```

1. **Invoke tools via Copilot Chat** - Use the `#` syntax to call tools:

   ```text
   #hello_mcp
   ```

   ```text
   #log_snippet name my_test and content test_data
   ```

1. **Verify tool execution** - Copilot will call the MCP server and display results inline

## MCP Tool - Site Information Retrieval

### 1. Description

Site Information Tool is used by Detector Agent to retrieve site information config using Site ID from a local JSON file.
The site information config file `site_information.json` is used to locate construction design PDF and drone images from `postconstruction` phase. `preconstrunction` phase is not required and is currently out of scope.

### 2. Prerequisites

1. Depending on `FILE_STORAGE_TYPE` setting, site artifacts are present in local `src\mcp_app\src\mcp_app\data` folder or the specified blob storage account.
1. Extension [humao.rest-client](https://marketplace.visualstudio.com/items?itemName=humao.rest-client) is installed.
1. Run `task deps:install` to install all dependencies.

### 3. Local Testing

1. Start MCP Server

```bash
task func:mcp_app:run
```

1. Use `documentation\api\mcp_tool_call_samples.http` to test.

## Available MCP Tools

The following MCP tools are available for anomaly detection workflows:

### Site & Configuration Tools

| Tool Name | Description | Required Parameters |
|-----------|-------------|---------------------|
| `get_site_information` | Retrieve site information including construction design and drone image folder paths | `site_id` (string) |
| `get_anomaly_rule_information` | Retrieve anomaly rule definitions and guidelines from markdown documentation | `anomaly_id` (string) |

### Image Analysis Tools

| Tool Name | Description | Required Parameters |
|-----------|-------------|---------------------|
| `analyze_image_with_prompt` | Perform visual analysis on a single image using Azure OpenAI GPT vision | `image_path` (string), `analysis_prompt` (string) |
| `get_tower_view_image_by_azimuth` | Find the tower image whose azimuth most closely matches the requested angle | `reference_lat` (number), `reference_lon` (number), `target_azimuth` (number), `site_id` (string), `construction_phase` (string), `folder_name` (string) |

### Construction Drawing Tools

| Tool Name | Description | Required Parameters |
|-----------|-------------|---------------------|
| `get_construction_design_pdf_drawing_index` | Index construction design PDF pages by category using LLM vision | `pdf_path` (string) |

### Object Detection & 3D Analysis Tools

| Tool Name | Description | Required Parameters |
|-----------|-------------|---------------------|
| `detect_antennas` | Detect antennas in tower imagery using Azure ML and return bounding boxes with confidence scores | `image_path` (string), `site_id` (string), `azimuth` (number) |
| `generate_3d_bounding_boxes` | Generate 3D bounding boxes with depth estimation, orientation, and clustering from antenna detections | `image_path` (string), `site_id` (string) |

> **Note**: The object detection tools (`detect_antennas`, `generate_3d_bounding_boxes`) require Azure ML endpoint configuration. See [Azure ML Endpoint Configuration](#azure-ml-endpoint-configuration-optional) for setup details.

## References

- See [ADR-0002](../../../documentation/adr/0002-azure-functions-mcp.md
) for more context on
  the choice of Azure Functions for hosting
- [Azure Functions MCP Extension (Preview)](https://learn.microsoft.com/azure/azure-functions/functions-bindings-mcp)
- [Model Context Protocol Specification](https://github.com/modelcontextprotocol/specification)
- [Azure Functions Python Developer Guide](https://learn.microsoft.com/azure/azure-functions/functions-reference-python)
