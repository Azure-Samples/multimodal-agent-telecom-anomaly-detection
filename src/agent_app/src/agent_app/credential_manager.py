# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Azure credential management for application services.

Provides Azure authentication credentials for service requests. Credentials are
created per request to ensure token freshness and prevent expiry issues in
long-running operations.
"""

import logging

from azure.identity import DefaultAzureCredential

logger = logging.getLogger(__name__)


def initialize_credential() -> None:
    """Initialize credential configuration.

    Logs credential initialization status. Actual credential instances are
    created per request by get_shared_credential().
    """
    logger.info(
        "Credential configuration initialized. "
        "Credentials will be created per request."
    )


def get_shared_credential() -> DefaultAzureCredential:
    """Get Azure credential instance for authentication.

    Creates a fresh credential instance for each request. The Azure Identity SDK
    internally caches and reuses tokens, ensuring efficient token management
    without manual intervention.

    This approach prevents token expiry issues by ensuring each service request
    uses a credential capable of obtaining fresh tokens when needed.

    Returns:
        DefaultAzureCredential instance that automatically tries multiple
        authentication methods (Azure CLI, managed identity, environment vars, etc.).
    """
    logger.debug("Creating DefaultAzureCredential instance")
    return DefaultAzureCredential()
