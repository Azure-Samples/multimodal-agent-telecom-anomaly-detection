# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Executor factory for creating execution strategy instances."""

from __future__ import annotations

from experimentation_cli.models import ExecutableConfig
from .base import BaseExecutor
from .http_endpoint import HttpEndpointExecutor
from .mcp import McpExecutor
from .module import ModuleExecutor

__all__ = ["get_executor"]


_EXECUTOR_MAP = {
    "module": ModuleExecutor,
    "endpoint": HttpEndpointExecutor,
    "http": HttpEndpointExecutor,  # Alias
    "mcp": McpExecutor,  # MCP JSON-RPC executor
}


def get_executor(config: ExecutableConfig) -> BaseExecutor:
    """Return a concrete executor for the given configuration.

    Args:
        config: Executable configuration instance.

    Returns:
        A `BaseExecutor` implementation.

    Raises:
        ValueError: If the execution type is unsupported.
    """
    exec_type = config.type.lower()
    cls = _EXECUTOR_MAP.get(exec_type)
    if cls is None:
        raise ValueError(f"Unsupported executable type: {config.type}")
    return cls(config)
