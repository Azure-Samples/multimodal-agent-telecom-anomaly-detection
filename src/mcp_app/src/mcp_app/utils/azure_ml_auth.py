# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Azure ML endpoint authentication utilities.

This module provides reusable authentication utilities for calling Azure ML
managed online endpoints.
"""

import logging
from typing import Optional

import requests
from azure.identity import DefaultAzureCredential

logger = logging.getLogger(__name__)


def get_azure_ml_endpoint_token(
    endpoint_url: str,
    subscription_id: str,
    resource_group: str,
    workspace_name: str,
    credential: Optional[DefaultAzureCredential] = None,
) -> str:
    """Get authentication token for Azure ML managed online endpoint.

    This function retrieves an endpoint-specific access token using Azure Resource
    Manager API. The token can then be used to authenticate requests to the
    Azure ML scoring endpoint.

    Args:
        endpoint_url: Full URL of the Azure ML endpoint
            (e.g., "https://<your-endpoint-name>.<region>.inference.ml.azure.com/score")
        subscription_id: Azure subscription ID
        resource_group: Azure resource group name
        workspace_name: Azure ML workspace name
        credential: Optional DefaultAzureCredential instance. If not provided,
            a new instance will be created.

    Returns:
        Bearer token string for endpoint authentication

    Raises:
        requests.HTTPError: If token retrieval fails
        ValueError: If endpoint URL format is invalid

    Example:
        >>> token = get_azure_ml_endpoint_token(
        ...     endpoint_url="https://my-endpoint.westus2.inference.ml.azure.com/score",
        ...     subscription_id="12345678-1234-1234-1234-123456789012",
        ...     resource_group="my-rg",
        ...     workspace_name="my-workspace"
        ... )
        >>> headers = {"Authorization": f"Bearer {token}"}
    """
    # Create credential if not provided
    if credential is None:
        credential = DefaultAzureCredential()

    # Extract endpoint name from URL
    # Format: https://endpoint-name.region.inference.ml.azure.com/score
    try:
        endpoint_name = endpoint_url.split("//")[1].split(".")[0]
    except (IndexError, AttributeError) as e:
        raise ValueError(f"Invalid endpoint URL format: {endpoint_url}") from e

    # Get Azure management token
    logger.debug("Requesting Azure management token")
    mgmt_token = credential.get_token("https://management.azure.com/.default")

    # Call Azure ML REST API to get endpoint-specific token
    token_url = (
        f"https://management.azure.com/subscriptions/{subscription_id}/"
        f"resourceGroups/{resource_group}/"
        f"providers/Microsoft.MachineLearningServices/"
        f"workspaces/{workspace_name}/"
        f"onlineEndpoints/{endpoint_name}/"
        f"token?api-version=2025-09-01"
    )

    logger.debug(f"Requesting endpoint token from: {token_url}")

    response = requests.post(
        token_url,
        headers={"Authorization": f"Bearer {mgmt_token.token}"},
        verify=False,  # Corporate network compatibility
        timeout=30,  # 30 second timeout for token request
    )
    response.raise_for_status()

    token_data = response.json()
    auth_token = token_data["accessToken"]

    logger.info(f"Successfully retrieved endpoint token for {endpoint_name}")
    return auth_token
