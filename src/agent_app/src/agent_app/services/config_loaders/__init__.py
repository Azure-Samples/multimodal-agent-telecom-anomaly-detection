# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Agent configuration loader implementations.

This package provides an extensible abstraction for loading
``AgentConfiguration`` documents from different backends (local files,
databases, cloud config stores, etc.).

Design goals:
* Unified exception hierarchy so callers can handle (not found, validation
  failure, backend error) consistently regardless of source.
* Minimal abstract base requiring a single ``load`` method that returns a
  fully validated ``AgentConfiguration`` instance.
* Optional keyword arguments allow backend‑specific parameters without
  polluting the base interface.
* Implementations wrap Pydantic ``ValidationError`` into a domain specific
  ``AgentConfigValidationError`` so higher layers need not depend on
  Pydantic types.

Two concrete loaders are included:
* ``LocalFileAgentConfigLoader`` – reads JSON (and optionally YAML) files.
* ``CosmosAgentConfigLoader`` – reads documents from an Azure Cosmos DB
  container (dependency is optional; tests use a stub container object so
  the azure-cosmos package is not strictly required).
"""

from .base import (
    AgentConfigLoader,
    AgentConfigLoaderError,
    AgentConfigNotFoundError,
    AgentConfigValidationError,
)
from .local_file import LocalFileAgentConfigLoader
from .cosmos import CosmosAgentConfigLoader
from .factory import (
    create_config_loader,
    create_loader_from_env,
    get_default_loader,
)


__all__ = [
    "AgentConfigLoader",
    "AgentConfigLoaderError",
    "AgentConfigNotFoundError",
    "AgentConfigValidationError",
    "LocalFileAgentConfigLoader",
    "CosmosAgentConfigLoader",
    "create_config_loader",
    "create_loader_from_env",
    "get_default_loader",
]
