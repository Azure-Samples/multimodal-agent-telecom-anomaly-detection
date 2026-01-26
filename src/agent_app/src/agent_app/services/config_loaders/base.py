# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Base abstractions and exceptions for agent configuration loaders."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from ...models.agent_config import AgentConfiguration


class AgentConfigNotFoundError(Exception):
    """Raised when a configuration cannot be found.

    This exception is raised when a requested configuration doesn't exist
    in the underlying storage (file system, database, etc.).

    Attributes:
        message: Detailed error message describing what configuration was not found.

    Example:
        >>> raise AgentConfigNotFoundError("Configuration 'production-1.0.0' not found")
    """

    def __init__(self, message: str = "Configuration not found") -> None:
        """Initialize the AgentConfigNotFoundError.

        Args:
            message: Detailed error message. Defaults to "Configuration not found".
        """
        self.message = message
        super().__init__(self.message)


class AgentConfigValidationError(Exception):
    """Raised when a configuration fails validation.

    This exception is raised when a configuration exists but contains
    invalid data (malformed JSON, schema violations, invalid references, etc.).

    Attributes:
        message: Detailed error message describing the validation failure.

    Example:
        >>> raise AgentConfigValidationError("Invalid JSON: Expected string at line 10")
    """

    def __init__(self, message: str = "Configuration validation failed") -> None:
        """Initialize the AgentConfigValidationError.

        Args:
            message: Detailed error message. Defaults to "Configuration validation failed".
        """
        self.message = message
        super().__init__(self.message)


class AgentConfigLoaderError(Exception):
    """Base exception for all configuration loader errors.

    This is the base class for all exceptions raised by configuration loaders.
    It can be used to catch all configuration-related errors in a single handler.

    Attributes:
        message: Detailed error message.

    Example:
        >>> try:
        ...     loader.load("config", "1.0.0")
        ... except AgentConfigLoaderError as e:
        ...     print(f"Configuration error: {e}")
    """

    def __init__(self, message: str = "Configuration loader error") -> None:
        """Initialize the AgentConfigLoaderError.

        Args:
            message: Detailed error message. Defaults to "Configuration loader error".
        """
        self.message = message
        super().__init__(self.message)


class AgentConfigLoader(ABC):
    """Abstract loader returning validated ``AgentConfiguration`` instances.

    Implementations should:
        * Convert *expected* backend exceptions (e.g., file not found or document
          missing) into ``AgentConfigNotFoundError``.
        * Wrap unexpected exceptions into ``AgentConfigLoaderError``.
        * Catch Pydantic ``ValidationError`` and raise ``AgentConfigValidationError``.
    """

    @abstractmethod
    def load(self, name: str, version: str, **kwargs: Any) -> AgentConfiguration:  # noqa: D401
        """Load and return the configuration identified by ``name`` and ``version``."""

    @staticmethod
    def sanitize_identifier(value: str) -> str:
        """Return a sanitized configuration identifier.

        The sanitization protects against basic path traversal attempts by
        replacing directory separators and parent directory tokens with
        underscores. The transformation is intentionally conservative so that
        alphanumeric characters and dashes remain unchanged.

        Args:
            value: Raw identifier segment to sanitize.

        Returns:
            Sanitized identifier segment safe for file paths or document IDs.
        """
        sanitized = value.strip()
        sanitized = sanitized.replace("/", "_").replace("\\", "_")

        # Replace parent directory references until none remain.
        while ".." in sanitized:
            sanitized = sanitized.replace("..", "_")

        return sanitized

    @classmethod
    def sanitize_name_version(cls, name: str, version: str) -> tuple[str, str]:
        """Sanitize configuration name and version components.

        Args:
            name: Raw configuration name.
            version: Raw configuration version.

        Returns:
            Tuple containing sanitized name and version strings.
        """
        return cls.sanitize_identifier(name), cls.sanitize_identifier(version)

    @classmethod
    def build_identifier(cls, name: str, version: str) -> str:
        """Return a sanitized ``name-version`` identifier string."""
        safe_name, safe_version = cls.sanitize_name_version(name, version)
        return f"{safe_name}-{safe_version}"
