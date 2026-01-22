# Training Pipeline Deployment

This directory contains the Azure ML pipeline that trains object detection models for anomaly detection scenarios.

## What This Includes

- Azure ML pipeline with six steps: data aggregation, splitting, dataset registration, AutoML training, model registration, and champion tagging.
- Component YAML files live in `component_specs/` with implementations under `component_steps/`.
- Pipeline behavior is configured in `config/pipeline_config.yaml`.

## Pipeline Flow at a Glance

1. **Aggregation (CPU)** - Pulls the registered image and label assets into a working folder.
1. **Split (CPU)** - Creates train/test/validation splits with deterministic ratios and seed.
1. **Dataset Registration (CPU)** - Publishes each split so future runs can reuse or compare.
1. **AutoML Training (GPU)** - Launches object detection trials on the GPU cluster.
1. **Model Registration (CPU)** - Logs artifacts and metrics to MLflow with build metadata.
1. **Champion Tagging (CPU)** - Compares mAP with the existing best model and updates tags.

## Pipeline Phases

- **Data preparation (steps 1-3)** - Collect and partition raw assets, then register reusable datasets.
- **Model training (step 4)** - Execute AutoML trials on the GPU cluster and capture performance metrics.
- **Post-processing (steps 5-6)** - Register the selected model, tag the workspace champion, and archive logs.

## Prerequisites

- Azure ML workspace access (`az login` or service principal).
- Registered datasets: image dataset (uri_folder) and label dataset (MLTable).
- Compute clusters prepared for training and data prep steps
- Python 3.10 environment with project dependencies installed (`python -m pip install -r requirements.txt` from `src/mlops`).

## Getting Started

1. Create the virtual environment.
   - PowerShell:

     ```powershell
     python -m venv .venv
     ```

   - Bash:

     ```bash
     python -m venv .venv
     ```

1. Activate the environment.
   - PowerShell:

     ```powershell
     .\.venv\Scripts\Activate.ps1
     ```

   - Bash:

     ```bash
     source .venv/bin/activate
     ```

1. Install dependencies from the repo root.

   ```powershell
   cd src\mlops
   python -m pip install -r requirements.txt
   ```

1. Sign in to Azure and set the target subscription.

   ```powershell
   az login
   az account set --subscription "<your-subscription-id>"
   ```

1. Update `config/pipeline_config.yaml` with workspace IDs, compute names, data split ratios, and AutoML limits.
1. Run the pipeline once the resources below exist.

   ```powershell
   cd src\mlops\src\deploy
   python training_pipeline.py --image-dataset-name images-prod --label-dataset-name labels-prod
   ```

## Provision Required Azure Resources

1. Create the GPU compute cluster (if it does not exist).

   ```powershell
   az ml compute create --name <your-gpu-cluster> --type amlcompute \
     --min-instances 0 --max-instances 4 --size Standard_NC6s_v3 \
     --resource-group <resource-group> --workspace-name <workspace-name>
   ```

1. Create the CPU compute cluster for non-training steps.

   ```powershell
   az ml compute create --name <your-cpu-cluster> --type amlcompute \
     --min-instances 0 --max-instances 4 --size Standard_D4s_v5 \
     --resource-group <resource-group> --workspace-name <workspace-name>
   ```

1. Register the image dataset (uri_folder).

   ```powershell
   az ml data create --type uri_folder --name images-prod --path azureml://datastores/workspaceblobstore/paths/images-prod/ \
     --resource-group <resource-group> --workspace-name <workspace-name>
   ```

1. Register the label dataset (MLTable). Save the spec below as `labels-prod.yaml` before running the command.

   ```yaml
   $schema: https://azuremlschemas.azureedge.net/latest/data.schema.json
   name: labels-prod
   type: mltable
   path: azureml://datastores/workspaceblobstore/paths/labels-prod/
   ```

   ```powershell
   az ml data create --file labels-prod.yaml --resource-group <resource-group> --workspace-name <workspace-name>
   ```

1. Verify the assets before running the pipeline.

   ```powershell
   az ml data list --resource-group <resource-group> --workspace-name <workspace-name> --output table
   az ml compute list --resource-group <resource-group> --workspace-name <workspace-name> --output table
   ```

### Run Variants

- Quick validation

  ```powershell
  python training_pipeline.py --image-dataset-name images-dev --label-dataset-name labels-dev
  ```

- Data prep only

  ```powershell
  python training_pipeline.py --image-dataset-name images-dev --label-dataset-name labels-dev --skip-automl
  ```

## Handy Flags

| Flag | Purpose |
|------|---------|
| `--image-dataset-name` / `--label-dataset-name` | Select datasets to use. |
| `--image-dataset-version` / `--label-dataset-version` | Pin specific dataset versions (default: latest). |
| `--skip-automl` | Run only data preparation steps. |
| `--build-id`, `--build-source` | Override generated build metadata. |

## Outputs

- Newly registered datasets for each split under the Azure ML workspace.
- AutoML experiment run with metrics (mAP, precision, recall) logged to MLflow.
- Registered model asset tagged with build information and champion status.
- Component logs and intermediate data available through the pipeline run history.

## Monitoring & Troubleshooting

- Track runs in [Azure ML Studio](https://ml.azure.com/) under **Pipelines -> Pipeline jobs**.
- AutoML metrics are logged to MLflow; check the run for precision/recall/mAP.
- If training fails to download weights, ensure `aka.ms`, `*.azureedge.net`, `download.pytorch.org`, and `github.com` are accessible.
- For missing datasets or compute, confirm names and versions with `az ml data list` and check cluster status.
