# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Register Depth Anything Model (DAM) environment in Azure ML.

This script creates and registers the GPU-enabled environment for DAM inference.
"""

import argparse
import logging
import os
from pathlib import Path

from azure.ai.ml import MLClient
from azure.ai.ml.entities import Environment
from azure.identity import DefaultAzureCredential

# Increase Azure CLI timeout for slow networks
os.environ["AZURE_CLI_CREDENTIAL_TIMEOUT"] = "60"  # 60 seconds


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Register Depth Anything Model environment in Azure ML"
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
        "--environment-name",
        type=str,
        default="depth-anything-inference-env",
        help="Name for the environment (default: depth-anything-inference-env)",
    )
    parser.add_argument(
        "--conda-file",
        type=str,
        default=None,
        help="Path to conda.yaml file (default: ./conda_dam.yaml)",
    )
    return parser.parse_args()


def main():
    """Register the DAM environment."""
    args = parse_args()

    logger.info("=" * 60)
    logger.info("Registering DAM Environment")
    logger.info("=" * 60)

    # Authenticate to Azure
    logger.info("Authenticating to Azure...")
    credential = DefaultAzureCredential()

    # Connect to Azure ML workspace
    logger.info("Connecting to Azure ML workspace...")
    ml_client = MLClient(
        credential=credential,
        subscription_id=args.subscription_id,
        resource_group_name=args.resource_group,
        workspace_name=args.workspace_name,
    )
    logger.info(f"✓ Connected to workspace: {args.workspace_name}")

    # Get the conda file path
    inference_dir = Path(__file__).parent
    conda_file = args.conda_file or str(inference_dir / "conda_dam.yaml")

    if not Path(conda_file).exists():
        raise FileNotFoundError(f"Conda file not found: {conda_file}")

    logger.info(f"Environment name: {args.environment_name}")
    logger.info(f"Conda file: {conda_file}")
    logger.info("Base image: mcr.microsoft.com/azureml/openmpi4.1.0-cuda11.8-cudnn8-ubuntu22.04")

    # Create environment
    environment = Environment(
        name=args.environment_name,
        description="GPU-enabled environment for Depth Anything V2 inference with CUDA 11.8",
        image="mcr.microsoft.com/azureml/openmpi4.1.0-cuda11.8-cudnn8-ubuntu22.04",
        conda_file=conda_file,
    )

    # Register the environment
    logger.info("Registering environment in Azure ML workspace...")
    environment = ml_client.environments.create_or_update(environment)

    logger.info("=" * 60)
    logger.info("Environment registered successfully!")
    logger.info("=" * 60)
    logger.info(f"Environment name: {environment.name}")
    logger.info(f"Environment version: {environment.version}")
    logger.info(f"Environment ID: {environment.id}")
    logger.info("")
    logger.info("To use this environment in deployment:")
    logger.info(f"  --environment-name {environment.name}")
    logger.info(f"  --environment-version {environment.version}")
    logger.info("")
    logger.info(f"Environment reference: {environment.name}:{environment.version}")


if __name__ == "__main__":
    main()
