# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Azure Cosmos DB implementation of the agent configuration loader.

This implementation uses the Azure Cosmos DB SDK to load agent configurations
from a Cosmos DB container. It requires the `azure-cosmos` package to be installed.
"""

from __future__ import annotations

from typing import Any, Optional

from azure.cosmos import ContainerProxy
from azure.cosmos.exceptions import CosmosResourceNotFoundError
from pydantic import ValidationError

from ...models.agent_config import AgentConfiguration
from .base import (
    AgentConfigLoader,
    AgentConfigLoaderError,
    AgentConfigNotFoundError,
    AgentConfigValidationError,
)


class CosmosAgentConfigLoader(AgentConfigLoader):
    """Load agent configurations from Azure Cosmos DB container.

    This loader resolves configuration identifiers by constructing a document ID
    from name and version using the pattern: `{name}-{version}`. Documents are
    retrieved from the specified Cosmos DB container.

    Attributes:
        container: Azure Cosmos DB container client.
        default_partition_key: Default partition key if not specified per load.

    Example:
        >>> loader = CosmosAgentConfigLoader.from_connection_string(
        ...     connection_string="AccountEndpoint=...",
        ...     database_name="configs-db",
        ...     container_name="agent-configs"
        ... )
        >>> config = loader.load("production", "1.0.0")
        >>> print(config.config_name)
        'production'
    """

    def __init__(
        self,
        container: ContainerProxy,
        *,
        default_partition_key: Optional[str] = None,
    ) -> None:
        """Initialize the Cosmos DB configuration loader.

        Args:
            container: Azure Cosmos DB container client from azure.cosmos.ContainerProxy.
            default_partition_key: Default partition key value to use if not
                supplied per invocation. Can be a string value or None to
                use Cosmos DB's cross-partition query.
        """
        self._container = container
        self._default_partition_key = default_partition_key

    def load(self, name: str, version: str, **kwargs: Any) -> AgentConfiguration:
        """Load agent configuration from Cosmos DB.

        Args:
            name: Configuration name (used to construct document ID).
            version: Configuration version (used to construct document ID).
            **kwargs: Additional arguments:
                - partition_key: Override default partition key for this query.

        Returns:
            Loaded and validated agent configuration.

        Raises:
            AgentConfigNotFoundError: If the configuration document doesn't exist.
            AgentConfigValidationError: If the document doesn't match the schema.

        Example:
            >>> config = loader.load("production", "1.0.0")
        """
        # Construct document ID using sanitized name and version
        document_id = self.build_identifier(name, version)

        # Get partition key (use override, default, or None for cross-partition)
        partition_key = kwargs.get("partition_key", self._default_partition_key)

        # Attempt to read the document from Cosmos DB
        try:
            doc = self._container.read_item(
                item=document_id,
                partition_key=partition_key
            )
        except (CosmosResourceNotFoundError, KeyError) as exc:
            raise AgentConfigNotFoundError(
                f"Configuration not found: {document_id}"
            ) from exc
        except Exception as exc:
            # Handle any other Cosmos DB errors
            raise AgentConfigLoaderError(
                f"Error retrieving configuration '{document_id}': {exc}"
            ) from exc

        # Remove Cosmos DB system properties if present
        if isinstance(doc, dict):
            data = {k: v for k, v in doc.items() if not k.startswith('_')}
        else:
            raise AgentConfigLoaderError("Cosmos document is not a JSON object")

        # Validate against schema
        try:
            return AgentConfiguration.model_validate(data)
        except ValidationError as exc:
            raise AgentConfigValidationError(
                f"Configuration validation failed for '{document_id}': {exc}"
            ) from exc
