# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Azure Function App for MCP (Model Context Protocol) server.

This module serves as the main entry point for the MCP Function App.
It registers blueprints containing modular MCP tools organized by functionality.
"""
import logging
import os
from typing import List

import azure.functions as func
from mcp_app.routes.analyze_image_with_prompt_tool import \
    bp as analyze_image_with_prompt_bp
from mcp_app.routes.anomaly_definition_retrieval_tool import \
    bp as anomaly_rule_bp
from mcp_app.routes.bbox_3d_tool import bp as bbox_3d_bp
from mcp_app.routes.cd_indexing_tool import bp as cd_indexing_bp
from mcp_app.routes.detect_antennas_tool import bp as detect_antennas_bp
from mcp_app.routes.get_tower_view_image_by_azimuth_tool import \
    bp as get_tower_view_bp
from mcp_app.routes.site_info_tool import bp as site_info_bp


def configure_logging() -> None:
    """Configure application logging.

    Sets up logging level from environment variable or defaults to INFO.
    Configures format for structured logging.
    """
    log_level = os.getenv("LOG_LEVEL", "INFO").upper()
    logging.basicConfig(
        level=getattr(logging, log_level, logging.INFO),
        format="[%(asctime)s] %(levelname)s - %(name)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )


def get_blueprints() -> List[func.Blueprint]:
    """Get all blueprints to register with the function app.

    Returns:
        List of Azure Functions blueprints to register.
    """
    return [
        cd_indexing_bp,
        site_info_bp,
        anomaly_rule_bp,
        get_tower_view_bp,
        analyze_image_with_prompt_bp,
        detect_antennas_bp,
        bbox_3d_bp,
    ]


def initialize_app() -> func.FunctionApp:
    """Initialize and configure the Azure Function App.

    Sets up logging, creates the function app instance, and registers
    all route blueprints.

    Returns:
        Configured FunctionApp instance ready to handle requests.
    """
    logger = logging.getLogger(__name__)

    # Configure logging
    configure_logging()
    logger.info("Starting Azure Function App initialization...")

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

    return app


# Initialize the function app at module level for Azure Functions runtime
app = initialize_app()
