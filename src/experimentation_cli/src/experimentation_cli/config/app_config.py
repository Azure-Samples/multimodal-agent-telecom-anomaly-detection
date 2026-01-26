# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Application configuration management with environment variable support.

This module provides a lazy singleton for loading application settings from
environment variables and .env files. Configuration is loaded once on first
access and cached for subsequent calls.
"""

from __future__ import annotations

import os
from typing import Optional

from dotenv import load_dotenv


class AppConfig:
    """Application configuration singleton.

    Loads environment variables from .env file and provides typed access to
    configuration values. Uses lazy initialization - configuration is loaded
    on first property access.
    """

    _instance: Optional[AppConfig] = None
    _initialized: bool = False

    def __new__(cls) -> AppConfig:
        """Ensure only one instance exists (singleton pattern)."""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self) -> None:
        """Initialize configuration (only runs once due to singleton pattern)."""
        if not AppConfig._initialized:
            self._load_env()
            self._validate_required_config()
            AppConfig._initialized = True

    def _load_env(self) -> None:
        """Load environment variables from .env file if present."""
        load_dotenv(override=False)

    def _validate_required_config(self) -> None:
        """Validate that required configuration values are present.

        Raises:
            ValueError: If required configuration is missing.
        """
        endpoint = self.azure_ai_project_endpoint
        if endpoint and not endpoint.strip():
            raise ValueError(
                "AZURE_AI_PROJECT_ENDPOINT is set but empty. "
                "Please provide a valid endpoint URL or remove the variable."
            )

    @property
    def azure_ai_project_endpoint(self) -> Optional[str]:
        """Azure AI Project endpoint URL for remote dataset operations.

        Returns:
            Endpoint URL if configured, None otherwise.
        """
        return os.getenv("AZURE_AI_PROJECT_ENDPOINT")

    @property
    def azure_remote_base_path(self) -> str:
        """Base path prefix for remote dataset storage.

        Returns:
            Base path string, defaults to empty string.
        """
        return os.getenv("AZURE_REMOTE_BASE_PATH", "")

    @classmethod
    def get_instance(cls) -> AppConfig:
        """Get the singleton AppConfig instance.

        Returns:
            The singleton AppConfig instance.
        """
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    @classmethod
    def reset(cls) -> None:
        """Reset the singleton instance (primarily for testing).

        This allows reloading configuration in test scenarios.
        """
        cls._instance = None
        cls._initialized = False


# Convenience function for quick access
def get_app_config() -> AppConfig:
    """Get the application configuration singleton.

    Returns:
        The singleton AppConfig instance.
    """
    return AppConfig.get_instance()


__all__ = ["AppConfig", "get_app_config"]
