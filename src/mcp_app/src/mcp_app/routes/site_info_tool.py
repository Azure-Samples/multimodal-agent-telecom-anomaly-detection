# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Site Info Tool blueprint for retrieving site information."""

import json
import logging

import azure.functions as func

from mcp_app.models import SiteInfo, ToolProperty
from mcp_app.services import SiteInfoRetrievalService

logger = logging.getLogger(__name__)

bp = func.Blueprint()
site_info_retrieval_service = SiteInfoRetrievalService()

_SITE_ID_PROPERTY_NAME = "site_id"

tool_properties_site_info_object = [
    ToolProperty(
        propertyName=_SITE_ID_PROPERTY_NAME,
        propertyType="string",
        description="Site ID",
        required=True
    )]

tool_properties_site_info_json = json.dumps(
    [prop.model_dump(by_alias=True) for prop in tool_properties_site_info_object]
)


@bp.generic_trigger(
    arg_name="context",
    type="mcpToolTrigger",
    toolName="get_site_information",
    description="""Retrieve site information including construction design and drone image folders organized by "
                construction phase.""",
    toolProperties=tool_properties_site_info_json,
)
def get_site_information(context) -> str:
    """Retrieve site information including construction design and drone image folders organized by construction phase.

    Args:
        site_id: The ID of the site (e.g., "SITE001", "SITE002")

    Returns:
        JSON string containing site information
    """
    content = json.loads(context)
    site_id = content["arguments"][_SITE_ID_PROPERTY_NAME]

    if not site_id:
        return SiteInfo(
            site_id=None,
            construction_design_path=None,
            drone_image_folders=None,
            status="error",
            error=("No 'site_id' provided")
        ).model_dump_json()

    logger.info("Retrieving site information: %s", site_id)

    result = site_info_retrieval_service.get_site_information(site_id)
    if result.status == "success":
        logger.info(f"Site information retrieved successfully for {site_id}")
    else:
        logger.error(f"Site information could not be retrieved for {site_id}")
        logger.error(f"Error: {result.error}")

    return result.model_dump_json()
