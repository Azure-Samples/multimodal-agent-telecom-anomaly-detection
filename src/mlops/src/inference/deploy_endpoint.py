# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Deploy antenna detection model to Azure ML online endpoint.

This script creates and deploys the antenna detection model to an Azure ML online endpoint
with a custom scoring script and environment.
"""

import argparse
from pathlib import Path

import datetime

from azure.ai.ml import MLClient
from azure.ai.ml.entities import (
    ManagedOnlineDeployment,
    ManagedOnlineEndpoint,
    CodeConfiguration,
)
from azure.identity import DefaultAzureCredential
from azure.mgmt.monitor import MonitorManagementClient
from azure.mgmt.monitor.models import (
    AutoscaleProfile,
    ScaleRule,
    MetricTrigger,
    ScaleAction,
)


def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Deploy best model from training pipeline to Azure ML online endpoint"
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
        default=None,
        help="Name of the registered model (if not provided, uses best tagged model)",
    )
    parser.add_argument(
        "--model-version",
        type=str,
        default=None,
        help="Version of the registered model (if not provided, uses latest or best tagged)",
    )
    parser.add_argument(
        "--use-best-model",
        action="store_true",
        default=False,
        help="Use the model tagged as 'best' from training pipeline (default: False)",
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
        default="sam-deployment",
        help="Name for the deployment",
    )
    parser.add_argument(
        "--instance-type",
        type=str,
        default="Standard_DS3_v2",
        help="VM instance type (use Standard_NC6s_v3 for GPU)",
    )
    parser.add_argument(
        "--instance-count",
        type=int,
        default=1,
        help="Number of instances (used only if autoscaling is disabled)",
    )
    parser.add_argument(
        "--enable-autoscale",
        action="store_true",
        default=False,
        help="Enable autoscaling for the deployment",
    )
    parser.add_argument(
        "--min-instances",
        type=int,
        default=1,
        help="Minimum number of instances for autoscaling (can be 0 for scale-to-zero)",
    )
    parser.add_argument(
        "--max-instances",
        type=int,
        default=5,
        help="Maximum number of instances for autoscaling",
    )
    parser.add_argument(
        "--target-utilization",
        type=int,
        default=70,
        help="Target CPU utilization percentage for autoscaling (default: 70)",
    )
    parser.add_argument(
        "--scale-up-time",
        type=str,
        default="PT1M",
        help="Time window for scaling up (ISO 8601 duration, e.g., PT1M for 1 minute)",
    )
    parser.add_argument(
        "--scale-down-time",
        type=str,
        default="PT5M",
        help="Time window for scaling down (ISO 8601 duration, e.g., PT5M for 5 minutes)",
    )
    parser.add_argument(
        "--environment-name",
        type=str,
        default="antenna-detection-inference-env",
        help="Name for the environment",
    )
    parser.add_argument(
        "--environment-version",
        type=str,
        default="4",
        help="Version of the environment to use (default: 4)",
    )
    parser.add_argument(
        "--environment-description",
        type=str,
        default="Environment for antenna detection model inference",
        help="Description for the environment",
    )
    parser.add_argument(
        "--base-image",
        type=str,
        default="mcr.microsoft.com/azureml/minimal-ubuntu20.04-py39-cpu-inference:latest",
        help="Base Docker image for the environment",
    )
    parser.add_argument(
        "--endpoint-description",
        type=str,
        default="Online endpoint for antenna detection model",
        help="Description for the endpoint",
    )

    return parser.parse_args()


def get_best_model(ml_client, model_name=None):
    """Find the best model from the workspace.

    Args:
        ml_client: Azure ML client.
        model_name: Optional model name to filter by.

    Returns:
        Tuple of (model_name, model_version).
    """
    print("\nSearching for best model...")

    # If a specific model name is provided, try versions 1-10 to find best
    target_model = model_name if model_name else "antenna-anomaly-detection-model"

    print(f"  Checking versions of model: {target_model}")

    found_models = []
    for version in range(1, 50):  # Check versions 1-50
        try:
            model = ml_client.models.get(target_model, version=str(version))
            found_models.append(model)
            print(f"  Found version {version} - Tags: {model.tags}")
        except Exception:
            # Version doesn't exist, continue checking next version
            continue

    if not found_models:
        raise ValueError(f"No versions found for model: {target_model}")

    # Find models with 'best_model' tag
    best_models = [m for m in found_models if m.tags and m.tags.get("best_model") == "true"]

    if best_models:
        # If multiple, take the latest version
        best_models.sort(key=lambda m: int(m.version), reverse=True)
        selected = best_models[0]
        print(f"[OK] Selected best model: {selected.name} v{selected.version}")
        return selected.name, selected.version

    # If no 'best_model' tag, use the latest version
    print("  No model with 'best_model=true' tag found, using latest version...")
    found_models.sort(key=lambda m: int(m.version), reverse=True)
    selected = found_models[0]
    print(f"[OK] Selected latest model: {selected.name} v{selected.version}")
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
            print("  [OK] Deleted failed deployment")
        else:
            print(f"  Deployment exists with state: {deployment.provisioning_state}")
    except Exception as e:
        if "ResourceNotFound" in str(e):
            print("  No existing deployment found (this is fine)")
        else:
            print(f"  Warning: Could not check deployment: {e}")


def main():
    """Deploy the model to an online endpoint."""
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
    if args.use_best_model or (args.model_name is None and args.model_version is None):
        model_name, model_version = get_best_model(ml_client, args.model_name)
    elif args.model_name and not args.model_version:
        # Get latest version of specified model
        model_name = args.model_name
        _, model_version = get_best_model(ml_client, model_name)
    else:
        # Use explicitly specified model and version
        model_name = args.model_name
        model_version = args.model_version

    print(f"\n{'='*60}")
    print(f"Deploying Model: {model_name} v{model_version}")
    print(f"{'='*60}\n")

    # Get the inference directory path
    inference_dir = Path(__file__).parent

    # Use existing environment version instead of creating new one
    print(f"Using existing environment: {args.environment_name}:{args.environment_version}")
    environment_reference = f"{args.environment_name}:{args.environment_version}"

    print(f"Creating or updating endpoint: {args.endpoint_name}")
    endpoint = ManagedOnlineEndpoint(
        name=args.endpoint_name,
        description=args.endpoint_description,
        auth_mode="aml_token",  # Use "aml_token" for Azure ML token authentication
    )

    # Create or update the endpoint
    endpoint = ml_client.online_endpoints.begin_create_or_update(endpoint).result()
    print(f"Endpoint created: {endpoint.name}")

    print(f"Creating deployment: {args.deployment_name}")

    # Detect if GPU or CPU instance for display purposes
    is_gpu_instance = (args.instance_type.upper().startswith('STANDARD_NC')
                       or args.instance_type.upper().startswith('STANDARD_ND'))
    metric_type = "GPU" if is_gpu_instance else "CPU"

    # Determine instance count based on autoscaling configuration
    if args.enable_autoscale:
        print(f"Autoscaling enabled: {args.min_instances} to {args.max_instances} instances")
        print(f"  Target {metric_type} utilization: {args.target_utilization}%")
        print(f"  Scale up time: {args.scale_up_time}, Scale down time: {args.scale_down_time}")
        # Azure requires at least 1 instance during initial deployment
        # We'll configure scale-to-zero via CLI after deployment is created
        initial_instance_count = max(1, args.min_instances)
        if args.min_instances == 0:
            print("  Note: Starting with 1 instance, will configure scale-to-zero after deployment")
    else:
        print(f"Fixed instance count: {args.instance_count}")
        initial_instance_count = args.instance_count

    deployment = ManagedOnlineDeployment(
        name=args.deployment_name,
        endpoint_name=args.endpoint_name,
        model=f"{model_name}:{model_version}",
        environment=environment_reference,
        code_configuration=CodeConfiguration(
            code=str(inference_dir),
            scoring_script="score.py",
        ),
        instance_type=args.instance_type,
        instance_count=initial_instance_count,
    )

    # Create the deployment
    deployment = ml_client.online_deployments.begin_create_or_update(
        deployment
    ).result()
    print(f"Deployment created: {deployment.name}")

    # Set traffic to 100% for this deployment
    endpoint.traffic = {args.deployment_name: 100}
    ml_client.online_endpoints.begin_create_or_update(endpoint).result()
    print(f"Traffic set to 100% for deployment: {args.deployment_name}")

    # Configure autoscaling if enabled
    if args.enable_autoscale:
        print(f"\nConfiguring autoscaling for deployment: {args.deployment_name}")

        try:
            # Create Monitor Management Client for autoscaling
            mon_client = MonitorManagementClient(credential, args.subscription_id)

            # Get deployment and endpoint details
            deployment = ml_client.online_deployments.get(args.deployment_name, args.endpoint_name)
            endpoint = ml_client.online_endpoints.get(args.endpoint_name)

            # Generate unique autoscale settings name
            import random
            autoscale_settings_name = f"autoscale-{args.endpoint_name}-{args.deployment_name}-{random.randint(0,1000)}"

            # Determine metric based on instance type (GPU vs CPU)
            is_gpu_instance = (
                args.instance_type.upper().startswith('STANDARD_NC')
                or args.instance_type.upper().startswith('STANDARD_ND')
            )
            metric_name = (
                "GpuUtilizationPercentage" if is_gpu_instance
                else "CpuUtilizationPercentage"
            )
            metric_type = "GPU" if is_gpu_instance else "CPU"

            print(f"  Creating autoscale profile: {autoscale_settings_name}")
            print(f"  Using {metric_type} utilization for autoscaling")

            # Create scale-out rule (metric > target_utilization)
            rule_scale_out = ScaleRule(
                metric_trigger=MetricTrigger(
                    metric_name=metric_name,
                    metric_resource_uri=deployment.id,
                    time_grain=datetime.timedelta(minutes=1),
                    statistic="Average",
                    operator="GreaterThan",
                    time_aggregation="Last",
                    time_window=datetime.timedelta(minutes=5),
                    threshold=args.target_utilization
                ),
                scale_action=ScaleAction(
                    direction="Increase",
                    type="ChangeCount",
                    value=1,
                    cooldown=datetime.timedelta(minutes=5)
                )
            )

            # Create scale-in rule (metric < 30%)
            rule_scale_in = ScaleRule(
                metric_trigger=MetricTrigger(
                    metric_name=metric_name,
                    metric_resource_uri=deployment.id,
                    time_grain=datetime.timedelta(minutes=1),
                    statistic="Average",
                    operator="LessThan",
                    time_aggregation="Last",
                    time_window=datetime.timedelta(minutes=5),
                    threshold=30
                ),
                scale_action=ScaleAction(
                    direction="Decrease",
                    type="ChangeCount",
                    value=1,
                    cooldown=datetime.timedelta(minutes=5)
                )
            )

            # Create autoscale profile with rules
            # Note: Azure Monitor requires minimum >= 1 for autoscale settings
            effective_min = max(1, args.min_instances)
            autoscale_profile = AutoscaleProfile(
                name="auto-scale-profile",
                capacity={
                    "minimum": str(effective_min),
                    "maximum": str(args.max_instances),
                    "default": str(effective_min)
                },
                rules=[rule_scale_out, rule_scale_in]
            )

            if args.min_instances == 0:
                print("  Note: Azure Monitor autoscale requires minimum >= 1. Setting minimum to 1 instead of 0.")
                print("  The deployment will scale down to 1 instance (not 0) when idle.")

            # Create or update autoscale settings
            mon_client.autoscale_settings.create_or_update(
                args.resource_group,
                autoscale_settings_name,
                parameters={
                    "location": endpoint.location,
                    "target_resource_uri": deployment.id,
                    "enabled": True,
                    "profiles": [autoscale_profile]
                }
            )

            print("Autoscaling configured successfully!")
            print(f"  Autoscale name: {autoscale_settings_name}")
            print(f"  Min instances: {effective_min}")
            print(f"  Max instances: {args.max_instances}")
            print(f"  Scale-out threshold: {metric_type} > {args.target_utilization}%")
            print(f"  Scale-in threshold: {metric_type} < 30%")
            print("  Time window: 5 minutes")
            print("  Cooldown: 5 minutes")

        except Exception as e:
            print(f"Warning: Autoscaling configuration failed: {str(e)}")
            print("Deployment created but autoscaling not configured.")
            print("You may need to install: pip install azure-mgmt-monitor")
            print("Or manually configure autoscaling using the Azure Portal.")

    # Get endpoint details
    endpoint = ml_client.online_endpoints.get(args.endpoint_name)
    print(f"\n{'='*60}")
    print("Endpoint deployed successfully!")
    print(f"{'='*60}")
    print(f"Endpoint name: {endpoint.name}")
    print(f"Scoring URI: {endpoint.scoring_uri}")
    if hasattr(endpoint, 'swagger_uri') and endpoint.swagger_uri:
        print(f"Swagger URI: {endpoint.swagger_uri}")
    print("\nTo get the endpoint key, run:")
    print(f"az ml online-endpoint get-credentials -n {endpoint.name} \\")
    print(f"  -g {args.resource_group} -w {args.workspace_name}")


if __name__ == "__main__":
    main()
