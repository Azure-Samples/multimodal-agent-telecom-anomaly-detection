# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Deploy Depth Anything Model (DAM) to Azure ML online endpoint.

This script creates and deploys the Depth Anything Model to an Azure ML online endpoint
with GPU support for efficient depth estimation inference.
"""

import argparse
import os
from pathlib import Path

from azure.ai.ml import MLClient
from azure.ai.ml.entities import (
    CodeConfiguration,
    ManagedOnlineDeployment,
    ManagedOnlineEndpoint,
    OnlineRequestSettings,
    ProbeSettings,
)
from azure.identity import DefaultAzureCredential

# Increase Azure CLI timeout for slow networks
os.environ["AZURE_CLI_CREDENTIAL_TIMEOUT"] = "60"  # 60 seconds


def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Deploy Depth Anything Model (DAM) to Azure ML online endpoint with GPU support"
    )
    parser.add_argument(
        "--subscription-id",
        type=str,
        required=True,
        help="Azure subscription ID",
    )
    parser.add_argument(
        "--resource-group",
        type=str,
        required=True,
        help="Azure resource group name",
    )
    parser.add_argument(
        "--workspace-name",
        type=str,
        required=True,
        help="Azure ML workspace name",
    )
    parser.add_argument(
        "--model-name",
        type=str,
        default="depth_anything_base",
        help="Name of the registered DAM model (default: depth_anything_base)",
    )
    parser.add_argument(
        "--model-version",
        type=str,
        default=None,
        help="Version of the registered model (if not provided, uses latest)",
    )
    parser.add_argument(
        "--use-best-model",
        action="store_true",
        default=False,
        help="Use the model tagged as 'best' (default: False)",
    )
    parser.add_argument(
        "--endpoint-name",
        type=str,
        required=True,
        help="Name for the online endpoint",
    )
    parser.add_argument(
        "--deployment-name",
        type=str,
        default="dam-gpu-deployment",
        help="Name for the deployment (default: dam-gpu-deployment)",
    )
    parser.add_argument(
        "--instance-type",
        type=str,
        default="Standard_NC6s_v3",
        help="VM instance type for GPU inference (default: Standard_NC6s_v3)",
    )
    parser.add_argument(
        "--instance-count",
        type=int,
        default=1,
        help="Number of instances (default: 1)",
    )
    parser.add_argument(
        "--environment-name",
        type=str,
        default="depth-anything-inference-env",
        help="Name for the environment (default: depth-anything-inference-env)",
    )
    parser.add_argument(
        "--environment-version",
        type=str,
        default="1",
        help="Version of the environment to use (default: 1)",
    )
    parser.add_argument(
        "--environment-description",
        type=str,
        default="GPU environment for Depth Anything Model inference",
        help="Description for the environment",
    )
    parser.add_argument(
        "--base-image",
        type=str,
        default="mcr.microsoft.com/azureml/openmpi4.1.0-cuda11.8-cudnn8-ubuntu22.04",
        help="Base Docker image with GPU support (default: CUDA 11.8 image)",
    )
    parser.add_argument(
        "--endpoint-description",
        type=str,
        default="GPU-enabled online endpoint for Depth Anything Model inference",
        help="Description for the endpoint",
    )
    parser.add_argument(
        "--encoder",
        type=str,
        default="vitb",
        choices=["vits", "vitb", "vitl", "vitg"],
        help="Depth Anything V2 encoder type (default: vitb)",
    )
    parser.add_argument(
        "--metric-dataset",
        type=str,
        default="vkitti",
        choices=["vkitti", "hypersim"],
        help="Dataset for model evaluation metrics (default: vkitti)",
    )

    return parser.parse_args()


def get_best_model(ml_client, model_name):
    """Find the best model from the workspace.

    Args:
        ml_client: Azure ML client.
        model_name: Model name to search for.

    Returns:
        Tuple of (model_name, model_version).
    """
    print(f"\nSearching for model: {model_name}...")

    found_models = []
    for version in range(1, 50):  # Check versions 1-50
        try:
            model = ml_client.models.get(model_name, version=str(version))
            found_models.append(model)
            print(f"  Found version {version} - Tags: {model.tags}")
        except Exception:
            # Version doesn't exist, continue checking next version
            continue

    if not found_models:
        raise ValueError(f"No versions found for model: {model_name}")

    # Find models with 'best_model' tag
    best_models = [m for m in found_models if m.tags and m.tags.get("best_model") == "true"]

    if best_models:
        # If multiple, take the latest version
        best_models.sort(key=lambda m: int(m.version), reverse=True)
        selected = best_models[0]
        print(f"✓ Selected best model: {selected.name} v{selected.version}")
        return selected.name, selected.version

    # If no 'best_model' tag, use the latest version
    print("  No model with 'best_model=true' tag found, using latest version...")
    found_models.sort(key=lambda m: int(m.version), reverse=True)
    selected = found_models[0]
    print(f"✓ Selected latest model: {selected.name} v{selected.version}")
    return selected.name, selected.version


def delete_failed_deployment(ml_client, endpoint_name, deployment_name):
    """Delete a failed deployment if it exists.

    Args:
        ml_client: Azure ML client.
        endpoint_name: Name of the endpoint.
        deployment_name: Name of the deployment to delete.
    """
    try:
        print(f"Checking for existing deployment: {deployment_name}...")
        deployment = ml_client.online_deployments.get(
            name=deployment_name,
            endpoint_name=endpoint_name
        )
        print(f"  Found existing deployment in state: {deployment.provisioning_state}")

        if deployment.provisioning_state == "Failed":
            print(f"  Deleting failed deployment: {deployment_name}")
            ml_client.online_deployments.begin_delete(
                name=deployment_name,
                endpoint_name=endpoint_name
            ).result()
            print("  ✓ Deleted failed deployment")
        else:
            print(f"  Deployment exists with state: {deployment.provisioning_state}")
    except Exception as e:
        if "ResourceNotFound" in str(e):
            print("  No existing deployment found (this is fine)")
        else:
            print(f"  Warning: Could not check deployment: {e}")


def main():
    """Deploy the DAM model to a GPU-enabled online endpoint."""
    args = parse_args()

    print("Authenticating to Azure...")
    credential = DefaultAzureCredential()

    print("Connecting to Azure ML workspace...")
    ml_client = MLClient(
        credential=credential,
        subscription_id=args.subscription_id,
        resource_group_name=args.resource_group,
        workspace_name=args.workspace_name,
    )

    # Delete failed deployment if it exists
    delete_failed_deployment(ml_client, args.endpoint_name, args.deployment_name)

    # Determine which model to deploy
    if args.use_best_model or args.model_version is None:
        model_name, model_version = get_best_model(ml_client, args.model_name)
    else:
        # Use explicitly specified model and version
        model_name = args.model_name
        model_version = args.model_version

    print(f"\n{'='*60}")
    print(f"Deploying DAM Model: {model_name} v{model_version}")
    print(f"GPU Instance Type: {args.instance_type}")
    print(f"{'='*60}\n")

    # Get the inference directory path
    inference_dir = Path(__file__).parent

    # Use existing environment version
    print(f"Using environment: {args.environment_name}:{args.environment_version}")
    environment_reference = f"{args.environment_name}:{args.environment_version}"

    print(f"Creating or updating endpoint: {args.endpoint_name}")
    endpoint = ManagedOnlineEndpoint(
        name=args.endpoint_name,
        description=args.endpoint_description,
        auth_mode="aml_token",  # Use "key" or "aml_token"
    )

    # Create or update the endpoint
    endpoint = ml_client.online_endpoints.begin_create_or_update(endpoint).result(timeout=300)  # 5 minutes
    print(f"Endpoint created: {endpoint.name}")

    print(f"Creating GPU-enabled deployment: {args.deployment_name}")
    deployment = ManagedOnlineDeployment(
        name=args.deployment_name,
        endpoint_name=args.endpoint_name,
        model=f"{model_name}:{model_version}",
        environment=environment_reference,
        code_configuration=CodeConfiguration(
            code=str(inference_dir),
            scoring_script="score_dam.py",
        ),
        instance_type=args.instance_type,
        instance_count=args.instance_count,
        environment_variables={
            "DAM_ENCODER": args.encoder,
            "DAM_METRIC_DATASET": args.metric_dataset,
        },
        request_settings=OnlineRequestSettings(
            request_timeout_ms=180000,  # 180 seconds for image processing
            max_concurrent_requests_per_instance=1
        ),
        liveness_probe=ProbeSettings(
            initial_delay=1200,  # 20 minutes for large model loading
            period=30,
            timeout=10,
            success_threshold=1,
            failure_threshold=3
        ),
        readiness_probe=ProbeSettings(
            initial_delay=600,  # 10 minutes
            period=30,
            timeout=10,
            success_threshold=1,
            failure_threshold=3
        ),
    )

    # Create the deployment (with extended timeout for image build)
    print("Creating deployment (this may take 30-60 minutes for initial image build)...")
    deployment = ml_client.online_deployments.begin_create_or_update(
        deployment
    ).result(timeout=7200)  # 120 minutes timeout
    print(f"Deployment created: {deployment.name}")

    # Set traffic to 100% for this deployment
    endpoint.traffic = {args.deployment_name: 100}
    ml_client.online_endpoints.begin_create_or_update(endpoint).result(timeout=300)  # 5 minutes
    print(f"Traffic set to 100% for deployment: {args.deployment_name}")

    # Get endpoint details
    endpoint = ml_client.online_endpoints.get(args.endpoint_name)
    print(f"\n{'='*60}")
    print("DAM Endpoint deployed successfully!")
    print(f"{'='*60}")
    print(f"Endpoint name: {endpoint.name}")
    print(f"Scoring URI: {endpoint.scoring_uri}")
    print(f"Encoder type: {args.encoder}")
    print(f"Instance type: {args.instance_type} (GPU)")
    print("\nTo get the endpoint key, run:")
    print(f"az ml online-endpoint get-credentials -n {endpoint.name} \\")
    print(f"  -g {args.resource_group} -w {args.workspace_name}")
    print("\nGPU Features:")
    print("  ✓ CUDA support enabled")
    print("  ✓ Optimized for depth estimation inference")
    print("  ✓ Batch processing capable")


if __name__ == "__main__":
    main()
