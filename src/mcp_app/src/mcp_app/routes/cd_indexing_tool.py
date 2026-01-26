# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""This is a CD page indexing MCP tool by LLM."""
import json
import logging
from typing import Any, Dict

import azure.functions as func
from mcp_app.models import ToolProperty
from mcp_app.services.cd_analyze_service import CDAnalyzeService

bp = func.Blueprint()
logger = logging.getLogger(__name__)

_PDF_PATH_PROPERTY_NAME = "pdf_path"
_SITE_ID_PROPERTY_NAME = "site_id"

tool_properties_site_info_object = [
    ToolProperty(
        propertyName=_PDF_PATH_PROPERTY_NAME,
        propertyType="string",
        description="PDF path of CD",
        required=True
    ),
    ToolProperty(
        propertyName=_SITE_ID_PROPERTY_NAME,
        propertyType="string",
        description="Site ID",
        required=False
    )]


tool_properties_cd_indexing_json = json.dumps(
    [prop.model_dump(by_alias=True) for prop in tool_properties_site_info_object]
)


@bp.generic_trigger(
    arg_name="context",
    type="mcpToolTrigger",
    toolName="get_construction_design_pdf_drawing_index",
    description="Indexes the CD PDF pages with LLM.",
    toolProperties=tool_properties_cd_indexing_json,
)
def get_construction_design_pdf_drawing_index(context) -> Dict[str, Any]:
    """Index the CD pages to categories with LLM.

    This MCP tool analyzes a construction design PDF and categorizes each page
    using Azure OpenAI's vision capabilities.

    Args:
        context: JSON string with structure:
            {
                "arguments": {
                    "pdf_path": str,  # Path to PDF file (required)
                    "site_id": str    # Site identifier (optional, can be empty)
                }
            }

    Returns:
        Dict[str, Any]: On success:
            {
                "drawing_index": [
                    {
                        "page_number": 1,
                        "sheet_number": "T-1",
                        "category": "Title Page"
                    },
                    ...
                ],
                "warnings": [...]  # Optional, if some pages failed
            }

            On error:
            {
                "error": "Error message"
            }

    Examples:
        Basic usage with site ID:
        >>> context = json.dumps({
        ...     "arguments": {
        ...         "pdf_path": "C:/sites/SITE001/CD.pdf",
        ...         "site_id": "SITE001"
        ...     }
        ... })
        >>> result = get_construction_design_pdf_drawing_index(context)
        >>> print(result["drawing_index"][0]["category"])
        Title Page

        Error handling:
        >>> if "error" in result:
        ...     print(f"Failed: {result['error']}")
    """
    try:
        # Parse context JSON
        content = json.loads(context)
        arguments = content["arguments"]

        pdf_path = arguments[_PDF_PATH_PROPERTY_NAME]

        if not isinstance(pdf_path, str) or not pdf_path.strip():
            error_msg = f"'{_PDF_PATH_PROPERTY_NAME}' must be a non-empty string"
            logger.error(error_msg)
            return {"error": error_msg}

        pdf_path = pdf_path.strip()

        site_id = arguments[_SITE_ID_PROPERTY_NAME]

        if not isinstance(site_id, str):
            error_msg = f"'{_SITE_ID_PROPERTY_NAME}' must be a string"
            logger.error(error_msg)
            return {"error": error_msg}

        site_id = site_id.strip()

        # Log inputs
        logger.info(f"CD indexing: pdf_path='{pdf_path}', site_id='{site_id}'")

        # Create analyzer instance per request (avoids DI container lifecycle issues)
        cd_analyzer = CDAnalyzeService()

        # Process the PDF
        result = cd_analyzer.get_CD_pdf_drawing_index(pdf_path, site_id)

        logger.info(f"CD indexing completed for: {pdf_path}")
        return result

    except json.JSONDecodeError as e:
        error_msg = f"Invalid JSON context: {str(e)}"
        logger.error(error_msg)
        return {"error": error_msg}

    except Exception as e:
        error_msg = f"CD pdf drawing pages indexing failed: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return {"error": error_msg}
