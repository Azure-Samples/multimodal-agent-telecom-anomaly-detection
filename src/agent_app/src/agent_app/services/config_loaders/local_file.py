# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Local filesystem implementation of the agent configuration loader."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ...models.agent_config import AgentConfiguration
from .base import (
    AgentConfigLoader,
    AgentConfigNotFoundError,
    AgentConfigValidationError,
)


class LocalFileAgentConfigLoader(AgentConfigLoader):
    """Load agent configurations from JSON files on local filesystem.

    This loader resolves configuration identifiers to JSON files using a
    naming convention: `{name}-{version}.json`. Files are expected to be
    in the base directory if provided, otherwise paths are treated as absolute.

    Attributes:
        base_dir: Base directory for resolving configuration files.

    Example:
        >>> loader = LocalFileAgentConfigLoader(base_dir="./configs")
        >>> config = loader.load("production", "1.0.0")
        >>> print(config.config_name)
        'production'

    Raises:
        ValueError: If base_dir is provided but doesn't exist.
        AgentConfigNotFoundError: If the configuration file cannot be found.
        AgentConfigValidationError: If the JSON file is invalid or doesn't match schema.
    """

    def __init__(self, base_dir: str | Path | None = None) -> None:
        """Initialize the local file configuration loader.

        Args:
            base_dir: Optional directory for resolving configuration files.
                If None, configuration names are treated as absolute paths.
                If provided, must exist and be a directory.

        Raises:
            ValueError: If base_dir is provided but doesn't exist or isn't a directory.
        """
        if base_dir is not None:
            self._base_dir = Path(base_dir)
            if not self._base_dir.exists():
                raise ValueError(f"Base directory does not exist: {self._base_dir}")
            if not self._base_dir.is_dir():
                raise ValueError(f"Base path is not a directory: {self._base_dir}")
        else:
            self._base_dir = None

    def load(self, name: str, version: str, **kwargs: Any) -> AgentConfiguration:
        """Load agent configuration from a JSON file.

        Args:
            name: Configuration name (used to construct filename).
            version: Configuration version (used to construct filename).
            **kwargs: Additional arguments (ignored for file loader).

        Returns:
            Loaded and validated agent configuration.

        Raises:
            AgentConfigNotFoundError: If the configuration file doesn't exist.
            AgentConfigValidationError: If the file content is invalid JSON or
                doesn't match the AgentConfiguration schema.

        Example:
            >>> loader = LocalFileAgentConfigLoader(base_dir="./configs")
            >>> config = loader.load("production", "1.0.0")
            # Looks for ./configs/production-1.0.0.json
        """
        path = self._resolve(name, version)

        # Check file exists with detailed error
        if not path.exists():
            raise AgentConfigNotFoundError(
                f"Configuration file not found: {path}. "
                f"Looking for {name} version {version}"
            )

        # Load and parse with error handling
        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except json.JSONDecodeError as e:
            raise AgentConfigValidationError(
                f"Invalid JSON in configuration file {path}: {e}"
            ) from e
        except IOError as e:
            raise AgentConfigNotFoundError(
                f"Cannot read configuration file {path}: {e}"
            ) from e

        # Validate against schema
        try:
            return AgentConfiguration.model_validate(data)
        except ValueError as e:
            raise AgentConfigValidationError(
                f"Configuration validation failed for {path}: {e}"
            ) from e

    def _resolve(self, name: str, version: str) -> Path:
        """Resolve configuration name and version to a file path.

        Args:
            name: Configuration name.
            version: Configuration version.

        Returns:
            Resolved path to the configuration file.
        """
        # Sanitize inputs to prevent path traversal and construct identifier
        identifier = self.build_identifier(name, version)
        file_name = f"{identifier}.json"

        if self._base_dir:
            return self._base_dir / file_name
        else:
            # Treat name as direct path when no base_dir
            return Path(file_name)
