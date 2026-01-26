# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Application configuration helpers for the agent app."""

import logging
import os


class AppConfig:
    """Application configuration sourced from environment variables."""

    _default_config_name: str
    _default_config_version: str

    def __init__(self) -> None:
        """Load configuration values from environment variables."""
        default_config_name = os.environ.get("DEFAULT_CONFIG_NAME")
        default_config_version = os.environ.get("DEFAULT_CONFIG_VERSION")

        if not default_config_name or not default_config_version:
            logging.getLogger(__name__).warning(
                "DEFAULT_CONFIG_NAME and DEFAULT_CONFIG_VERSION are not set. "
                "Requests must supply config_name and config_version explicitly."
            )

        self._default_config_name = default_config_name or ""
        self._default_config_version = default_config_version or ""

    @property
    def default_config_name(self) -> str | None:
        """Return the default configuration name if configured."""
        return self._default_config_name or None

    @property
    def default_config_version(self) -> str | None:
        """Return the default configuration version if configured."""
        return self._default_config_version or None


class LocalLoaderConfig:
    """Local file loader configuration sourced from environment variables."""

    _base_dir: str

    def __init__(self) -> None:
        """Load local loader settings from environment variables."""
        base_dir = os.environ.get("AGENT_CONFIG_DIR")
        if not base_dir:
            logging.getLogger(__name__).warning(
                "AGENT_CONFIG_DIR is not set. Defaulting to './agent_configs'."
            )
            base_dir = "agent_configs"

        if not os.path.isabs(base_dir):
            base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), base_dir))

        self._base_dir = base_dir

    @property
    def base_dir(self) -> str:
        """Return the resolved base directory for local configurations."""
        return self._base_dir


class CosmosLoaderConfig:
    """Cosmos DB loader configuration sourced from environment variables."""

    _endpoint: str
    _key: str
    _database: str
    _container: str
    _partition_key: str | None

    def __init__(self) -> None:
        """Load Cosmos loader settings from environment variables."""
        endpoint = os.environ.get("COSMOS_ENDPOINT")
        key = os.environ.get("COSMOS_KEY")
        database = os.environ.get("COSMOS_DATABASE")
        container = os.environ.get("COSMOS_CONTAINER")

        missing = [
            name
            for name, value in (
                ("COSMOS_ENDPOINT", endpoint),
                ("COSMOS_KEY", key),
                ("COSMOS_DATABASE", database),
                ("COSMOS_CONTAINER", container),
            )
            if not value
        ]
        if missing:
            raise ValueError(
                f"Missing required environment variables: {', '.join(missing)}"
            )

        self._endpoint = endpoint or ""
        self._key = key or ""
        self._database = database or ""
        self._container = container or ""
        self._partition_key = os.environ.get("COSMOS_PARTITION_KEY") or None

    @property
    def endpoint(self) -> str:
        """Return the Cosmos DB endpoint."""
        return self._endpoint

    @property
    def key(self) -> str:
        """Return the Cosmos DB access key."""
        return self._key

    @property
    def database(self) -> str:
        """Return the Cosmos DB database name."""
        return self._database

    @property
    def container(self) -> str:
        """Return the Cosmos DB container name."""
        return self._container

    @property
    def partition_key(self) -> str | None:
        """Return the default Cosmos DB partition key if configured."""
        return self._partition_key


app_config: AppConfig | None = None
local_loader_config: LocalLoaderConfig | None = None
cosmos_loader_config: CosmosLoaderConfig | None = None


def get_app_config() -> AppConfig:
    """Return a cached ``AppConfig`` instance."""
    global app_config
    if app_config:
        return app_config
    app_config = AppConfig()
    return app_config


def get_local_loader_config(reset: bool = False) -> LocalLoaderConfig:
    """Return a cached ``LocalLoaderConfig`` instance."""
    global local_loader_config
    if reset or local_loader_config is None:
        local_loader_config = LocalLoaderConfig()
    return local_loader_config


def get_cosmos_loader_config(reset: bool = False) -> CosmosLoaderConfig:
    """Return a cached ``CosmosLoaderConfig`` instance."""
    global cosmos_loader_config
    if reset or cosmos_loader_config is None:
        cosmos_loader_config = CosmosLoaderConfig()
    return cosmos_loader_config
