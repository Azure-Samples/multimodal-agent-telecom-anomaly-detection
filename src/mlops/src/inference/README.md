# Antenna Object Detection - Online Endpoint Deployment

Custom scoring script and deployment for the AutoML antenna object detection model on Azure ML Online Endpoints.

## Files

- `score.py` - Custom scoring script with init() and run() functions (handles GPU-to-CPU model loading)
- `conda.yaml` - Environment specification with AutoML dependencies
- `deploy_endpoint.py` - Script to deploy the antenna detection model to an online endpoint
- `README.md` - This file

## Base Image

**Current:** `mcr.microsoft.com/azureml/minimal-ubuntu20.04-py39-cpu-inference:latest`

This image is used because:
- ✓ Compatible with Azure AutoML 1.60.0
- ✓ Works in VNet-isolated workspaces
- ✓ Python 3.9 base (matches conda environment)
- ✓ Supports CPU inference deployments
- ✓ Pre-configured for Azure ML inference server

## Deployment

### Prerequisites

1. Azure ML workspace configured
1. Model registered in Azure ML (e.g., `antenna-detection-model-mlops`)
1. Environment version created (e.g., version 4 with AutoML 1.60.0)
1. Virtual environment activated: `source .venv/Scripts/activate`

### Step 1: Deploy the Endpoint

#### Option A: Fixed Instance Count (No Autoscaling)

```bash
cd src/mlops/src/inference

python deploy_endpoint.py \
  --endpoint-name <your-endpoint-name> \
  --deployment-name <your-deployment-name> \
  --model-name <your-model-name> \
  --model-version 1 \
  --environment-version 4 \
  --instance-type Standard_DS3_v2 \
  --instance-count 1
```

#### Option B: Autoscaling (Recommended for Variable Load)

```bash
python deploy_endpoint.py \
  --endpoint-name <your-endpoint-name> \
  --deployment-name <your-deployment-name>-autoscale \
  --model-name <your-model-name> \
  --model-version 1 \
  --environment-version 4 \
  --instance-type Standard_DS3_v2 \
  --enable-autoscale \
  --min-instances 1 \
  --max-instances 5 \
  --target-utilization 70
```

#### Option C: GPU with Autoscaling

```bash
python deploy_endpoint.py \
  --endpoint-name <your-endpoint-name> \
  --deployment-name <your-deployment-name>-gpu \
  --model-name <your-model-name> \
  --model-version 1 \
  --environment-version 4 \
  --instance-type Standard_NC6s_v3 \
  --enable-autoscale \
  --min-instances 1 \
  --max-instances 3 \
  --target-utilization 80
```

**Key Parameters:**
- `--environment-version 4` - Uses existing environment (Python 3.9, AutoML 1.60.0)
- `--instance-type` - CPU (Standard_DS3_v2) or GPU (Standard_NC6s_v3)
- `--enable-autoscale` - Enable autoscaling based on utilization metrics
- `--min-instances` - Minimum instances (must be >= 1, Azure limitation)
- `--max-instances` - Maximum instances during peak load
- `--target-utilization` - Target utilization % (default: 70)
- `--scale-up-time` - Scale up window (default: PT1M = 1 minute)
- `--scale-down-time` - Scale down window (default: PT5M = 5 minutes)

**Autoscaling Metrics:**
- **CPU instances** (DS3_v2, DS4_v2): Uses `CpuUtilizationPercentage`
- **GPU instances** (NC6s_v3, NC12s_v3, ND series): Uses `GpuUtilizationPercentage`

The script automatically detects the instance type and uses the appropriate metric.

**Note:** Azure Monitor autoscale requires minimum >= 1 instance. Scale-to-zero is not supported for Azure ML online endpoints.

**Instance Type Options:**
- `Standard_DS3_v2` - CPU (4 vCPUs, 14GB RAM) - Cost-effective
- `Standard_DS4_v2` - CPU (8 vCPUs, 28GB RAM) - Higher performance
- `Standard_NC6s_v3` - GPU (6 vCPUs, 1 GPU, 112GB RAM) - For GPU inference
- `Standard_NC12s_v3` - GPU (12 vCPUs, 2 GPUs, 224GB RAM) - Multi-GPU

### Step 2: Get Endpoint Credentials

```bash
az ml online-endpoint get-credentials \
  -n <your-endpoint-name> \
  -g <resource-group> \
  -w <workspace-name>
```

Save the returned API key for testing.

### Step 3: Test the Endpoint

Test the endpoint with a sample image:

```python
import base64
import json
import requests

# Read and encode image
with open("datasets/images/0.0.5/IMG_001.jpg", "rb") as f:
    image_b64 = base64.b64encode(f.read()).decode("utf-8")

# Prepare request
payload = {"data": image_b64}
headers = {
    "Content-Type": "application/json",
    "Authorization": f"Bearer {api_key}"
}

# Call endpoint
response = requests.post(
    "https://<your-endpoint-name>.<region>.inference.ml.azure.com/score",
    headers=headers,
    json=payload
)
print(response.json())
```

## API Usage

### Request Format

The endpoint expects a JSON payload with base64-encoded image data:

```json
{
  "data": "<base64_encoded_image>"
}
```

### Response Format

AutoML object detection returns bounding boxes, labels, and confidence scores:

```json
{
  "boxes": [[x1, y1, x2, y2], ...],
  "labels": ["antenna", "antenna", ...],
  "scores": [0.95, 0.87, ...]
}
```

### Python Example

```python
import base64
import json
import requests

# Encode image
with open("antenna_image.jpg", "rb") as f:
    image_b64 = base64.b64encode(f.read()).decode("utf-8")

# Prepare request
payload = {
    "data": image_b64
}

headers = {
    "Content-Type": "application/json",
    "Authorization": f"Bearer {api_key}",
}

# Call endpoint
response = requests.post(scoring_uri, headers=headers, json=payload)
result = response.json()

print(f"Detected {len(result['boxes'])} antennas")
for i, (box, label, score) in enumerate(zip(result['boxes'], result['labels'], result['scores'])):
    print(f"  Antenna {i+1}: {label} at {box} (confidence: {score:.2f})")
```

## Environment Details

The `conda.yaml` specifies:
- **Python 3.9** (compatible with AutoML 1.60.0 and base image)
- **Azure AutoML 1.60.0** (azureml-automl-dnn-vision, azureml-automl-core)
- **PyTorch** (unbound version, installs compatible with AutoML)
- **MLflow** (for AutoML model loading)
- **Azure ML inference server** (required for online endpoints)

### Key Configuration

```yaml
name: antenna-detection-env
channels:
  - conda-forge
dependencies:
  - python=3.9
  - pip
  - pip:
    - azureml-automl-dnn-vision>=1.60.0
    - azureml-automl-core>=1.60.0
    - mlflow
    - azureml-inference-server-http
```

**Note:** Unbound requirements allow conda/pip to resolve compatible versions automatically.

## Troubleshooting

### GPU Model on CPU Instance

**Problem:** Model was trained on GPU but deployment uses CPU instance.

**Solution:** The `score.py` script includes automatic device mapping:

```python
# Monkey-patch torch.load to force CPU mapping
original_torch_load = torch.load
torch.load = lambda *args, **kwargs: original_torch_load(
    *args, **{**kwargs, 'map_location': torch.device('cpu')}
)
```

This ensures GPU-trained models load correctly on CPU instances.

### Container Initialization Errors

**Problem:** Container fails to start with dependency errors.

**Solution:**
1. Verify environment version exists and is built successfully
1. Check AutoML version compatibility (use 1.60.0+)
1. Use unbound requirements to avoid version conflicts
1. Ensure base image matches Python version (3.9)

### Model Loading Errors

Check the registered model:

```bash
az ml model show --name antenna-detection-model-mlops --version 1 \
  -g <resource-group> -w <workspace-name>
```

The `score.py` tries MLflow loading first, then falls back to AutoML model loading.

## Performance Tuning

### Instance Types

| Instance Type | vCPUs | RAM | Use Case | Notes |
|---------------|-------|-----|----------|-------|
| Standard_DS3_v2 | 4 | 14GB | Dev/test | Current deployment |
| Standard_DS4_v2 | 8 | 28GB | Production | Better for concurrent requests |
| Standard_F4s_v2 | 4 | 8GB | Cost-optimized | Compute-focused, less RAM |

**Current:** Standard_DS3_v2 (CPU-only, sufficient for AutoML object detection)

**Note:** GPU instances not required as model runs efficiently on CPU for inference.

## SAM (Segment Anything Model) Deployment

The repository includes deployment scripts for Meta's Segment Anything Model (SAM) from Azure ML's model catalog.

### Available SAM Variants

| Variant | Model Size | Best For | GPU Recommended |
|---------|-----------|----------|-----------------|
| Base | Smallest | Fast inference, cost-effective | Standard_NC6s_v3 |
| Large | Medium | Balanced performance | Standard_NC12s_v3 |
| Huge | Largest | Highest accuracy | Standard_NC24s_v3 |

### Deploy SAM Endpoint

Deploy SAM model with GPU autoscaling:

```bash
python deploy_sam_endpoint.py \
  --endpoint-name <your-sam-endpoint> \
  --deployment-name sam-base-v1 \
  --sam-variant base \
  --instance-type Standard_NC6s_v3 \
  --enable-autoscale \
  --min-instances 1 \
  --max-instances 3 \
  --target-utilization 70
```

**Parameters:**

- `--sam-variant`: Choose `base`, `large`, or `huge`
- `--instance-type`: GPU instance (NC series recommended)
- `--enable-autoscale`: Enable automatic scaling based on GPU utilization
- `--min-instances`: Minimum instances (must be >= 1, Azure requirement)
- `--max-instances`: Maximum instances for autoscaling
- `--target-utilization`: Target GPU utilization percentage for scaling

**Model Registry References:**

- Base: `azureml://registries/azureml/models/facebook-sam-vit-base/versions/6`
- Large: `azureml://registries/azureml/models/facebook-sam-vit-large/versions/6`
- Huge: `azureml://registries/azureml/models/facebook-sam-vit-huge/versions/6`

### GPU Instance Types for SAM

| Instance Type | GPUs | vCPUs | Memory | Best For |
|--------------|------|-------|--------|----------|
| Standard_NC6s_v3 | 1x V100 | 6 | 112GB | SAM Base |
| Standard_NC12s_v3 | 2x V100 | 12 | 224GB | SAM Large |
| Standard_NC24s_v3 | 4x V100 | 24 | 448GB | SAM Huge |

### Test SAM Endpoint

```bash
python test_sam_endpoint.py \
  --scoring-uri https://<your-endpoint-name>.<region>.inference.ml.azure.com/score \
  --api-key <your-api-key> \
  --image path/to/image.jpg \
  --use-google-dns
```

### SAM Autoscaling Behavior

When autoscaling is enabled:

- **Scale Out**: When GPU utilization > target (e.g., 70%) for 5 minutes, add 1 instance
- **Scale In**: When GPU utilization < 50% of target (e.g., 35%) for 5 minutes, remove 1 instance
- **Cooldown**: 5-minute wait between scaling operations
- **Limits**: Scales between min and max instances
- **Metric**: Uses `GpuUtilizationPercentage` for NC/ND instances, `CpuUtilizationPercentage` for others

**Note:** Azure ML requires `min_instances >= 1`. Scale-to-zero requires additional configuration.

### SAM vs Antenna Detection Comparison

| Feature | Antenna Detection | SAM |
|---------|------------------|-----|
| Model Source | Custom AutoML training | Azure ML Model Catalog |
| Task | Object detection | Image segmentation |
| Scoring Script | Custom (`score.py`) | Pre-packaged with model |
| Deployment | Requires environment setup | Registry reference only |
| GPU Requirement | Optional (runs on CPU) | Recommended for performance |
| Autoscaling | Supported | Supported |

## References

- [Azure ML Online Endpoints](https://learn.microsoft.com/azure/machine-learning/concept-endpoints)
- [Custom Scoring Scripts](https://learn.microsoft.com/azure/machine-learning/how-to-deploy-online-endpoints)
- [AutoML for Images](https://learn.microsoft.com/azure/machine-learning/how-to-auto-train-image-models)
- [Segment Anything Model (SAM)](https://segment-anything.com/)
- [Azure ML Model Catalog](https://learn.microsoft.com/azure/machine-learning/concept-model-catalog)
