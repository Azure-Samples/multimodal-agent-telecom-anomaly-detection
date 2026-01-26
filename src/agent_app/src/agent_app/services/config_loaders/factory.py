# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Factory for agent configuration loaders."""

from __future__ import annotations

import os
from typing import Any, Optional
from azure.cosmos import CosmosClient

from agent_app.config import (
    CosmosLoaderConfig,
    get_cosmos_loader_config,
    get_local_loader_config,
)

from .base import AgentConfigLoader
from .local_file import LocalFileAgentConfigLoader
from .cosmos import CosmosAgentConfigLoader


LOCAL_BACKEND = "LOCAL"
COSMOS_BACKEND = "COSMOS"


def create_config_loader(backend: str, **kwargs: Any) -> AgentConfigLoader:
    """Create an agent configuration loader instance.

    Args:
        backend: Backend type ('local' or 'cosmos').
        **kwargs: Backend-specific parameters:
            - For 'local': base_dir (optional)
            - For 'cosmos': container (required), default_partition_key (optional)

    Returns:
        AgentConfigLoader instance.

    Raises:
        ValueError: If backend is unsupported or required parameters are missing.

    Examples:
        >>> # Local file loader
        >>> loader = create_config_loader('local', base_dir='./configs')

        >>> # Cosmos DB loader
        >>> from azure.cosmos import CosmosClient
        >>> client = CosmosClient(endpoint, key)
        >>> container = client.get_database_client('db').get_container_client('configs')
        >>> loader = create_config_loader('cosmos', container=container)
    """
    backend_upper = backend.upper().strip()

    if backend_upper == LOCAL_BACKEND:
        base_dir = kwargs.get('base_dir')
        if base_dir is None:
            base_dir = get_local_loader_config().base_dir
        else:
            base_dir = str(base_dir)
            if not os.path.isabs(base_dir):
                base_dir = os.path.abspath(
                    os.path.join(os.path.dirname(__file__), "..", "..", base_dir)
                )

        return LocalFileAgentConfigLoader(base_dir=base_dir)

    if backend_upper == COSMOS_BACKEND:
        return _build_cosmos_loader(
            kwargs.get('container'),
            kwargs.get('default_partition_key'),
        )

    raise ValueError(
        f"Unsupported backend: '{backend}'. Use '{LOCAL_BACKEND}' or '{COSMOS_BACKEND}'."
    )


def _build_cosmos_loader(
    container: Any | None,
    partition_key: str | None,
) -> CosmosAgentConfigLoader:
    cfg: CosmosLoaderConfig | None = None

    if container is None or partition_key is None:
        try:
            cfg = get_cosmos_loader_config()
        except ValueError:
            if container is None:
                raise

    if container is None:
        if cfg is None:
            raise ValueError("Cosmos configuration is required when no container is provided.")
        client = CosmosClient(cfg.endpoint, cfg.key)
        db_client = client.get_database_client(cfg.database)
        container = db_client.get_container_client(cfg.container)

    if partition_key is None and cfg is not None:
        partition_key = cfg.partition_key

    return CosmosAgentConfigLoader(
        container,
        default_partition_key=partition_key,
    )


def create_loader_from_env() -> AgentConfigLoader:
    """Create an agent configuration loader by reading process environment variables."""
    backend = os.environ.get('DOCUMENT_STORAGE_LOCATION', LOCAL_BACKEND).upper()

    if backend == LOCAL_BACKEND:
        get_local_loader_config(reset=True)
        return create_config_loader(LOCAL_BACKEND)

    if backend == COSMOS_BACKEND:
        cfg = get_cosmos_loader_config(reset=True)
        return create_config_loader(COSMOS_BACKEND, default_partition_key=cfg.partition_key)

    raise ValueError(
        f"Unsupported backend in DOCUMENT_STORAGE_LOCATION: '{backend}'"
    )


# Simple singleton cache for the default loader
_default_loader: Optional[AgentConfigLoader] = None


def get_default_loader(reset: bool = False) -> AgentConfigLoader:
    """Get or create the default configuration loader.

    This function maintains a singleton loader instance created from
    environment variables. Use 'reset=True' to force recreation.

    Args:
        reset: If True, force creation of a new loader instance.

    Returns:
        The default AgentConfigLoader instance.

    Example:
        >>> loader = get_default_loader()
        >>> config = loader.load("production", "1.0.0")
    """
    global _default_loader

    if reset or _default_loader is None:
        _default_loader = create_loader_from_env()

    return _default_loader
