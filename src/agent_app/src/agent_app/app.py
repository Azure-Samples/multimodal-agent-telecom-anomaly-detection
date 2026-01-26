# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Azure Function App - Main entry point setup with blueprint registration."""

import logging
import os
from typing import List

import azure.functions as func
from azure.monitor.opentelemetry import configure_azure_monitor
from agent_framework.observability import create_resource, enable_instrumentation
from agent_app.config import get_app_config
from agent_app.credential_manager import initialize_credential
from agent_app.logging_config import configure_logging as configure_structured_logging
from agent_app.routes.anomaly import bp as anomaly_bp
from agent_app.routes.health import bp as health_bp
from agent_app.routes.readiness import bp as readiness_bp
from agent_app.services.config_loaders import (
    AgentConfigLoaderError,
    AgentConfigNotFoundError,
    AgentConfigValidationError,
    get_default_loader,
)


def configure_logging() -> None:
    """Configure application logging with structured JSON format.

    Sets up logging level from environment variable or defaults to INFO.
    Uses structured JSON logging for better observability in Application Insights.
    """
    log_level = os.getenv("LOG_LEVEL", "INFO").upper()
    use_json_format = os.getenv("USE_JSON_LOGGING", "true").lower() == "true"

    # Use structured logging configuration
    configure_structured_logging(level=log_level, use_json_format=use_json_format)


def get_blueprints() -> List[func.Blueprint]:
    """Get all blueprints to register with the function app.

    Returns:
        List of Azure Functions blueprints to register.
    """
    return [
        health_bp,      # GET  /api/health
        readiness_bp,   # GET  /api/readiness
        anomaly_bp,     # POST /api/anomaly (supports multi-agent orchestration)
    ]


def initialize_app() -> func.FunctionApp:
    """Initialize and configure the Azure Function App.

    Sets up logging, creates the function app instance, pre-initializes
    the agent orchestration service (synchronously), and registers all
    route blueprints.

    This function will crash the app if:
    - Required agent configuration is not found
    - Agent configuration is invalid
    - Agent service initialization fails

    Returns:
        Configured FunctionApp instance ready to handle requests.

    Raises:
        RuntimeError: If configuration loading or agent initialization fails
    """
    logger = logging.getLogger(__name__)

    # Configure logging
    configure_logging()
    logger.info("Starting Azure Function App initialization...")

    # Configure Agent Framework observability (Microsoft's recommended pattern)
    # Observability is always enabled: console exporter for local debugging,
    # Application Insights exporter for production when connection string provided
    enable_sensitive_data = os.getenv("ENABLE_SENSITIVE_DATA", "false").lower() == "true"
    app_insights_conn_string = os.getenv("APPLICATIONINSIGHTS_CONNECTION_STRING")

    configure_azure_monitor(
        connection_string=app_insights_conn_string,
        resource=create_resource(),
        enable_live_metrics=True,
    )
    enable_instrumentation(enable_sensitive_data=enable_sensitive_data)

    exporter_mode = "Application Insights" if app_insights_conn_string else "console"
    logger.info(
        f"Observability enabled (exporter: {exporter_mode}, "
        f"sensitive data tracking: {enable_sensitive_data})"
    )

    # Get default configuration
    app_config = get_app_config()
    config_name = app_config.default_config_name
    config_version = app_config.default_config_version

    if not config_name or not config_version:
        logger.error(
            "FATAL: DEFAULT_CONFIG_NAME and DEFAULT_CONFIG_VERSION must be set. "
            "Cannot start without default configuration."
        )
        raise RuntimeError(
            "DEFAULT_CONFIG_NAME and DEFAULT_CONFIG_VERSION environment variables are required"
        )

    logger.info(f"Loading default configuration: {config_name} v{config_version}")

    # Load configuration - this will crash if config doesn't exist or is invalid
    loader = get_default_loader()
    try:
        config = loader.load(config_name, config_version)
        logger.info(
            f"Successfully loaded configuration: {config.config_name} "
            f"v{config.config_version} with {len(config.agents)} agents"
        )
    except AgentConfigNotFoundError as e:
        logger.error(
            f"FATAL: Agent configuration not found: {config_name} v{config_version}"
        )
        raise RuntimeError(
            f"Required agent configuration '{config_name}' version '{config_version}' "
            f"not found. Ensure the configuration file exists. Error: {e}"
        ) from e
    except AgentConfigValidationError as e:
        logger.error(
            f"FATAL: Agent configuration validation failed: {config_name} v{config_version}"
        )
        raise RuntimeError(
            f"Agent configuration '{config_name}' version '{config_version}' "
            f"is invalid. Fix validation errors. Error: {e}"
        ) from e
    except AgentConfigLoaderError as e:
        logger.error(
            f"FATAL: Failed to load agent configuration: {config_name} v{config_version}"
        )
        raise RuntimeError(
            f"Failed to load agent configuration '{config_name}' "
            f"version '{config_version}'. Error: {e}"
        ) from e

    # Initialize Azure credential for application services
    initialize_credential()

    logger.info("Agent config loaded and validated successfully")
    logger.info(
        f"Service instances will be created per request: "
        f"{config.config_name} v{config.config_version}"
    )

    # Create function app with authentication level
    app = func.FunctionApp(http_auth_level=func.AuthLevel.FUNCTION)
    logger.info("Function app instance created")

    # Register all blueprints
    blueprints = get_blueprints()
    logger.info(f"Registering {len(blueprints)} blueprints...")

    for blueprint in blueprints:
        app.register_functions(blueprint)
        logger.info(f"Registered blueprint: {blueprint}")

    logger.info("Function app initialization complete")
    logger.info("Available endpoints:")
    logger.info("  - GET  /api/health          - Health check endpoint")
    logger.info("  - GET  /api/readiness       - Readiness probe endpoint")
    logger.info("  - POST /api/anomaly         - Anomaly detection (single or multi-agent)")

    return app


# Initialize the function app at module level for Azure Functions runtime
app = initialize_app()
