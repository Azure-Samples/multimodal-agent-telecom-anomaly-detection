# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Get Tower View by Azimuth Tool blueprint for retrieving tower images by azimuth angle."""

import json
import logging

import azure.functions as func
from pydantic import ValidationError

from mcp_app.models.tower_view_image import TowerViewImageQuery
from mcp_app.services.tower_view_image_service import TowerViewImageService

logger = logging.getLogger(__name__)

bp = func.Blueprint()

tool_properties_get_tower_view_json = json.dumps([
    {
        "propertyName": "reference_lat",
        "propertyType": "number",
        "description": "Latitude of the reference point (tower location) in decimal degrees.",
        "required": True,
    },
    {
        "propertyName": "reference_lon",
        "propertyType": "number",
        "description": "Longitude of the reference point (tower location) in decimal degrees.",
        "required": True,
    },
    {
        "propertyName": "target_azimuth",
        "propertyType": "number",
        "description": "Target azimuth in degrees (0-360) from the reference point.",
        "required": True,
    },
    {
        "propertyName": "site_id",
        "propertyType": "string",
        "description": "Site identifier used to filter images (e.g., SITE001).",
        "required": True,
    },
    {
        "propertyName": "construction_phase",
        "propertyType": "string",
        "description": "Construction phase filter: preconstruction or postconstruction.",
        "required": True,
    },
    {
        "propertyName": "folder_name",
        "propertyType": "string",
        "description": "Full folder path to filter images (matches the beginning of image_path).",
        "required": True,
    },
])


@bp.generic_trigger(
    arg_name="context",
    type="mcpToolTrigger",
    toolName="get_tower_view_image_by_azimuth",
    description=(
        "Find the tower image whose azimuth most closely matches the requested angle. "
        "Queries PostGIS database to retrieve tower view images based on azimuth angle "
        "from a reference point (tower location)."
    ),
    toolProperties=tool_properties_get_tower_view_json,
)
def get_tower_view_image_by_azimuth(context: str) -> str:
    """Retrieve tower view images by azimuth angle from PostGIS database.

    This tool queries the PostGIS database to find the site image whose
    azimuth from the reference point most closely matches the target angle.
    It filters by site_id, construction_phase, and folder_name, then calculates
    azimuth and distance for each matching image.

    Args:
        context: MCP trigger context containing query arguments in JSON format.

    Returns:
        JSON string with query results and image information.

    Example:
        Success: {
            "status": "success",
            "image": {
                "id": 12345,
                "site_id": "SITE001",
                "image_path": "Sites/SITE001/Images/postconstruction/Center Out/IMG_001.jpg",
                "latitude": 34.0525,
                "longitude": -118.2440,
                "azimuth_degrees": 45.5,
                "distance_meters": 150.0,
                "distance_feet": 492.126,
                "azimuth_tolerance": 0.5
            },
            "query_parameters": {...}
        }
        No match: {
            "status": "no_match",
            "message": "No images found...",
            "query_parameters": {...}
        }
        Error: {
            "status": "error",
            "error": "connection failed: ...",
            "query_parameters": {...}
        }
    """
    logger.info("Retrieving tower view images by azimuth via MCP tool...")

    try:
        # Parse context to extract arguments
        if isinstance(context, bytes):
            context = context.decode("utf-8")

        try:
            payload = json.loads(context)
        except json.JSONDecodeError:
            logger.warning("Received malformed MCP payload: %s", context)
            return json.dumps({
                "status": "error",
                "error": "Invalid JSON payload"
            }, indent=2)

        arguments = payload.get("arguments")
        if not isinstance(arguments, dict):
            return json.dumps({
                "status": "error",
                "error": "Missing or invalid arguments in payload"
            }, indent=2)

        # Validate and construct query using Pydantic model
        try:
            query = TowerViewImageQuery(**arguments)
        except ValidationError as exc:
            logger.warning("Invalid query parameters: %s", exc)
            return json.dumps({
                "status": "error",
                "error": "Invalid query parameters",
                "validation_errors": exc.errors()
            }, indent=2)

        # Execute query using service
        service = TowerViewImageService()
        response = service.get_tower_view_image_by_azimuth(query)

        # Convert response to JSON
        return response.model_dump_json(indent=2)

    except Exception as exc:
        logger.exception("Tower view query failed")
        return json.dumps({
            "status": "error",
            "error": str(exc),
            "error_type": type(exc).__name__
        }, indent=2)
