# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

r"""Deploy Segment Anything Model (SAM) from Azure ML Model Catalog to online endpoint.

This script deploys SAM models (base, large, huge) from the Azure ML model catalog
to managed online endpoints with configurable GPU autoscaling.

Example usage:
    python deploy_sam_endpoint.py \
        --endpoint-name <your-sam-endpoint> \
        --deployment-name sam-base-v1 \
        --sam-variant base \
        --instance-type Standard_NC6s_v3 \
        --enable-autoscale \
        --min-instances 1 \
        --max-instances 3 \
        --target-utilization 70
"""

import argparse
import logging
from azure.ai.ml import MLClient
from azure.ai.ml.entities import (
    ManagedOnlineEndpoint,
    ManagedOnlineDeployment,
    ProbeSettings,
    OnlineRequestSettings
)
from azure.identity import DefaultAzureCredential
from azure.mgmt.monitor import MonitorManagementClient
from azure.mgmt.monitor.models import (
    AutoscaleProfile,
    ScaleRule,
    MetricTrigger,
    ScaleAction,
    AutoscaleSettingResource
)
from datetime import timedelta
import time

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# SAM model registry references
SAM_MODELS = {
    "base": "azureml://registries/azureml/models/facebook-sam-vit-base/versions/6",
    "large": "azureml://registries/azureml/models/facebook-sam-vit-large/versions/6",
    "huge": "azureml://registries/azureml/models/facebook-sam-vit-huge/versions/6"
}


def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Deploy SAM model to Azure ML online endpoint with GPU autoscaling"
    )

    # Endpoint configuration
    parser.add_argument(
        "--endpoint-name",
        type=str,
        required=True,
        help="Name of the online endpoint"
    )
    parser.add_argument(
        "--deployment-name",
        type=str,
        required=True,
        help="Name of the deployment"
    )

    # SAM model selection
    parser.add_argument(
        "--sam-variant",
        type=str,
        choices=["base", "large", "huge"],
        default="base",
        help="SAM model variant to deploy (default: base)"
    )

    # Compute configuration
    parser.add_argument(
        "--instance-type",
        type=str,
        default="Standard_NC6s_v3",
        help="Azure VM instance type (default: Standard_NC6s_v3)"
    )
    parser.add_argument(
        "--instance-count",
        type=int,
        default=1,
        help="Number of instances (default: 1)"
    )

    # Autoscaling configuration
    parser.add_argument(
        "--enable-autoscale",
        action="store_true",
        help="Enable autoscaling for the deployment"
    )
    parser.add_argument(
        "--min-instances",
        type=int,
        default=1,
        help="Minimum number of instances for autoscaling (default: 1)"
    )
    parser.add_argument(
        "--max-instances",
        type=int,
        default=3,
        help="Maximum number of instances for autoscaling (default: 3)"
    )
    parser.add_argument(
        "--target-utilization",
        type=int,
        default=70,
        help="Target GPU/CPU utilization percentage (default: 70)"
    )

    # Azure configuration
    parser.add_argument(
        "--subscription-id",
        type=str,
        help="Azure subscription ID (uses default if not provided)"
    )
    parser.add_argument(
        "--resource-group",
        type=str,
        help="Resource group name (uses workspace default if not provided)"
    )
    parser.add_argument(
        "--workspace-name",
        type=str,
        help="Azure ML workspace name (uses default if not provided)"
    )

    return parser.parse_args()


def get_ml_client(subscription_id=None, resource_group=None, workspace_name=None):
    """Create and return Azure ML client."""
    credential = DefaultAzureCredential()

    if subscription_id and resource_group and workspace_name:
        ml_client = MLClient(
            credential=credential,
            subscription_id=subscription_id,
            resource_group_name=resource_group,
            workspace_name=workspace_name
        )
    else:
        # Use default workspace
        ml_client = MLClient.from_config(credential=credential)

    logger.info(f"Connected to workspace: {ml_client.workspace_name}")
    logger.info(f"Resource group: {ml_client.resource_group_name}")
    logger.info(f"Subscription: {ml_client.subscription_id}")

    return ml_client


def create_or_get_endpoint(ml_client, endpoint_name):
    """Create endpoint if it doesn't exist, or get existing endpoint."""
    try:
        endpoint = ml_client.online_endpoints.get(endpoint_name)
        logger.info(f"Using existing endpoint: {endpoint_name}")
        return endpoint
    except Exception:
        logger.info(f"Creating new endpoint: {endpoint_name}")
        endpoint = ManagedOnlineEndpoint(
            name=endpoint_name,
            description="Online endpoint for SAM segmentation models",
            auth_mode="aml_token"
        )
        endpoint = ml_client.online_endpoints.begin_create_or_update(endpoint).result()
        logger.info(f"Endpoint created: {endpoint_name}")
        return endpoint


def configure_autoscaling(ml_client, args, deployment_name, endpoint_name):
    """Configure autoscaling for the deployment using Azure Monitor."""
    try:
        # Get subscription and resource group from ml_client
        subscription_id = ml_client.subscription_id
        resource_group = ml_client.resource_group_name
        workspace_name = ml_client.workspace_name

        # Create Monitor client
        credential = DefaultAzureCredential()
        monitor_client = MonitorManagementClient(credential, subscription_id)

        # Resource ID for the deployment
        resource_id = (
            f"/subscriptions/{subscription_id}"
            f"/resourceGroups/{resource_group}"
            f"/providers/Microsoft.MachineLearningServices"
            f"/workspaces/{workspace_name}"
            f"/onlineEndpoints/{endpoint_name}"
            f"/deployments/{deployment_name}"
        )

        # Detect if GPU or CPU instance for metric selection
        is_gpu_instance = (args.instance_type.upper().startswith('STANDARD_NC')
                           or args.instance_type.upper().startswith('STANDARD_ND'))
        metric_name = "GpuUtilizationPercentage" if is_gpu_instance else "CpuUtilizationPercentage"
        metric_type = "GPU" if is_gpu_instance else "CPU"

        logger.info(f"Configuring autoscaling for deployment: {deployment_name}")
        logger.info(f"  Using {metric_type} utilization for autoscaling")

        # Create autoscale profile name with timestamp
        profile_name = f"autoscale-{endpoint_name}-{deployment_name}-{int(time.time() % 1000)}"
        logger.info(f"  Creating autoscale profile: {profile_name}")

        # Define scale rules
        scale_out_rule = ScaleRule(
            metric_trigger=MetricTrigger(
                metric_name=metric_name,
                metric_resource_uri=resource_id,
                time_grain=timedelta(minutes=1),
                statistic="Average",
                operator="GreaterThan",
                time_aggregation="Average",
                time_window=timedelta(minutes=5),
                threshold=args.target_utilization
            ),
            scale_action=ScaleAction(
                direction="Increase",
                type="ChangeCount",
                value="1",
                cooldown=timedelta(minutes=5)
            )
        )

        scale_in_rule = ScaleRule(
            metric_trigger=MetricTrigger(
                metric_name=metric_name,
                metric_resource_uri=resource_id,
                time_grain=timedelta(minutes=1),
                statistic="Average",
                operator="LessThan",
                time_aggregation="Average",
                time_window=timedelta(minutes=5),
                threshold=args.target_utilization * 0.5  # Scale in at 50% of target
            ),
            scale_action=ScaleAction(
                direction="Decrease",
                type="ChangeCount",
                value="1",
                cooldown=timedelta(minutes=5)
            )
        )

        # Ensure min instances is at least 1 (Azure requirement)
        effective_min = max(1, args.min_instances)
        if effective_min != args.min_instances:
            logger.warning(
                f"  Adjusted min_instances from {args.min_instances} to {effective_min} "
                "(Azure requires min >= 1)"
            )

        # Create autoscale profile
        profile = AutoscaleProfile(
            name=profile_name,
            capacity={
                "minimum": str(effective_min),
                "maximum": str(args.max_instances),
                "default": str(effective_min)
            },
            rules=[scale_out_rule, scale_in_rule]
        )

        # Create autoscale setting
        autoscale_setting = AutoscaleSettingResource(
            location=ml_client.workspaces.get(workspace_name).location,
            profiles=[profile],
            enabled=True,
            target_resource_uri=resource_id,
            name=profile_name
        )

        # Apply autoscale setting
        monitor_client.autoscale_settings.create_or_update(
            resource_group_name=resource_group,
            autoscale_setting_name=profile_name,
            parameters=autoscale_setting
        )

        logger.info("  Autoscaling configured successfully")
        logger.info(f"  Min instances: {effective_min}")
        logger.info(f"  Max instances: {args.max_instances}")
        logger.info(f"  Target {metric_type} utilization: {args.target_utilization}%")

    except Exception as e:
        if "SettingAlreadyExists" in str(e):
            logger.warning(
                f"Warning: Autoscaling configuration failed: {e}\n"
                "Deployment created but autoscaling not configured.\n"
                "You may need to install: pip install azure-mgmt-monitor\n"
                "Or manually configure autoscaling using the Azure Portal."
            )
        else:
            logger.error(f"Error configuring autoscaling: {e}")
            raise


def deploy_sam_model(args):
    """Deploy SAM model to online endpoint."""
    # Get ML client
    ml_client = get_ml_client(
        subscription_id=args.subscription_id,
        resource_group=args.resource_group,
        workspace_name=args.workspace_name
    )

    # Create or get endpoint
    endpoint = create_or_get_endpoint(ml_client, args.endpoint_name)

    # Get SAM model reference
    model_reference = SAM_MODELS[args.sam_variant]
    logger.info(f"Using SAM {args.sam_variant} model: {model_reference}")

    # Check for existing deployment
    deployment_name = args.deployment_name
    endpoint_name = args.endpoint_name

    try:
        deployment = ml_client.online_deployments.get(
            name=deployment_name,
            endpoint_name=endpoint_name
        )
        logger.info(f"  Found existing deployment in state: {deployment.provisioning_state}")

        if deployment.provisioning_state == "Failed":
            logger.info(f"  Deleting failed deployment: {deployment_name}")
            ml_client.online_deployments.begin_delete(
                name=deployment_name,
                endpoint_name=endpoint_name
            ).result()
            logger.info("  [OK] Deleted failed deployment")
        else:
            logger.info(f"  Deployment exists with state: {deployment.provisioning_state}")
    except Exception as e:
        if "ResourceNotFound" in str(e):
            logger.info("  No existing deployment found (this is fine)")
        else:
            logger.warning(f"  Warning: Could not check deployment: {e}")

    # Detect if GPU or CPU instance for display purposes
    is_gpu_instance = (args.instance_type.upper().startswith('STANDARD_NC')
                       or args.instance_type.upper().startswith('STANDARD_ND'))
    metric_type = "GPU" if is_gpu_instance else "CPU"

    # Determine instance count based on autoscaling configuration
    if args.enable_autoscale:
        # Use minimum instance count for autoscale
        effective_min = max(1, args.min_instances)
        instance_count = effective_min
        logger.info(f"Creating deployment: {args.deployment_name}")
        logger.info("  Autoscaling enabled:")
        logger.info(f"    Min instances: {effective_min}")
        logger.info(f"    Max instances: {args.max_instances}")
        logger.info(f"    Target {metric_type} utilization: {args.target_utilization}%")
        logger.info(f"  Initial instance count: {instance_count}")
    else:
        instance_count = args.instance_count
        logger.info(f"Creating deployment: {args.deployment_name}")
        logger.info(f"  Instance count: {instance_count} (autoscaling disabled)")

    # Create deployment configuration
    # Note: SAM models from Azure ML catalog are pre-packaged with scoring logic
    deployment = ManagedOnlineDeployment(
        name=args.deployment_name,
        endpoint_name=args.endpoint_name,
        model=model_reference,  # Use model catalog reference directly
        instance_type=args.instance_type,
        instance_count=instance_count,
        request_settings=OnlineRequestSettings(
            request_timeout_ms=90000,  # 90 seconds for image processing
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
            initial_delay=600,
            period=30,
            timeout=10,
            success_threshold=1,
            failure_threshold=3
        )
    )

    logger.info(f"Deploying SAM {args.sam_variant} model...")
    logger.info(f"  Instance type: {args.instance_type}")
    logger.info("  This may take 10-15 minutes for model download and initialization...")

    # Deploy
    try:
        deployment = ml_client.online_deployments.begin_create_or_update(
            deployment
        ).result()

        logger.info(f"Deployment created successfully: {deployment.name}")

        # Configure autoscaling if enabled
        if args.enable_autoscale:
            configure_autoscaling(ml_client, args, args.deployment_name, args.endpoint_name)

        # Update endpoint traffic to route 100% to this deployment
        endpoint.traffic = {args.deployment_name: 100}
        ml_client.online_endpoints.begin_create_or_update(endpoint).result()
        logger.info(f"Updated endpoint traffic: 100% to {args.deployment_name}")

    except Exception as e:
        logger.error(f"Deployment failed: {e}")
        raise

    # Print summary
    logger.info("=" * 60)
    logger.info("Endpoint deployed successfully!")
    logger.info("=" * 60)
    logger.info(f"Endpoint name: {args.endpoint_name}")
    logger.info(f"Scoring URI: {endpoint.scoring_uri}")


def main():
    """Main entry point."""
    args = parse_args()
    deploy_sam_model(args)


if __name__ == "__main__":
    main()
