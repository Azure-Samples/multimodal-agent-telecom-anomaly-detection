# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Single image analysis tool for MCP server.

This module provides functionality for single-image visual analysis using Azure OpenAI GPT-5 vision.
This tool accepts an image path and analysis prompt, invokes the vision model, and returns structured analysis text.
"""

import json
import logging

import azure.functions as func

from mcp_app.models.tool_property import ToolProperty
from mcp_app.models import ImageAnalysisResponse
from mcp_app.services import ImageAnalysisService

logger = logging.getLogger(__name__)
image_analysis_service = ImageAnalysisService()

bp = func.Blueprint()

_IMAGE_PATH_PROPERTY_NAME = "image_path"
_ANALYSIS_PROMPT_PROPERTY_NAME = "analysis_prompt"
_SITE_ID_PROPERTY_NAME = "site_id"
_OCR_ENABLED_PROPERTY_NAME = "ocr_enabled"

tool_properties_analyze_image_with_prompt_object = [
    ToolProperty(
        propertyName=_IMAGE_PATH_PROPERTY_NAME,
        propertyType="string",
        description="Path to the image to be analyzed",
        required=True
    ),
    ToolProperty(
        propertyName=_ANALYSIS_PROMPT_PROPERTY_NAME,
        propertyType="string",
        description="Prompt describing the analysis to be performed on the image",
        required=True
    ),
    ToolProperty(
        propertyName=_SITE_ID_PROPERTY_NAME,
        propertyType="string",
        description="Site ID associated with the image",
        required=False
    ),
    ToolProperty(
        propertyName=_OCR_ENABLED_PROPERTY_NAME,
        propertyType="boolean",
        description="Enable OCR text extraction using Azure Content Understanding before image analysis",
        required=False
    )
]

tool_properties_analyze_image_with_prompt_json = json.dumps(
    [prop.model_dump(by_alias=True) for prop in tool_properties_analyze_image_with_prompt_object]
)


@bp.generic_trigger(
    arg_name="context",
    type="mcpToolTrigger",
    toolName="analyze_image_with_prompt",
    description="Perform visual analysis on a single image using Azure OpenAI GPT-5 vision.",
    toolProperties=tool_properties_analyze_image_with_prompt_json,
)
def analyze_image_with_prompt(context) -> str:
    """Analyzes a single image using AI-powered image analysis service.

    Args:
        context (str): JSON string containing the analysis parameters with the following structure:
            - arguments (dict): Dictionary containing analysis parameters
                - image_path (str): Path to the image file to be analyzed (required)
                - analysis_prompt (str): Prompt describing what to analyze in the image (required)
                - site_id (str, optional): Identifier for the site associated with the image
                - ocr_enabled (bool, optional): Enable OCR text extraction before analysis (default: False)

    Returns:
        str: JSON string representation of `ImageAnalysisResponse` containing:
            - status (str): "success" or "error" indicating the analysis result
            - final_analysis (str|None): The analysis result if successful, None if error
            - error (str|None): Error message if analysis failed, None if successful
    """
    content = json.loads(context)
    arguments = content.get("arguments", {})
    image_path = arguments.get(_IMAGE_PATH_PROPERTY_NAME)
    analysis_prompt = arguments.get(_ANALYSIS_PROMPT_PROPERTY_NAME)
    site_id = arguments.get(_SITE_ID_PROPERTY_NAME) or None
    ocr_enabled = arguments.get(_OCR_ENABLED_PROPERTY_NAME, False)

    if not image_path or not analysis_prompt:
        error = "Both 'image_path' and 'analysis_prompt' are required."
        logger.error(error)
        return ImageAnalysisResponse(
            status="error",
            final_analysis=None,
            error=error
        ).model_dump_json()

    response = image_analysis_service.analyze_single_image(
        image_path=image_path,
        analysis_prompt=analysis_prompt,
        site_id=site_id,
        ocr_enabled=ocr_enabled
    )

    analysis_prompt_log = analysis_prompt[:100] + "..." if len(analysis_prompt) > 100 else analysis_prompt
    if response.status == "success":
        logger.info(
            f"Image analysis succeeded for site_id '{site_id}' for image at '{image_path}' "
            f"with prompt: '{analysis_prompt_log}'"
        )
    else:
        logger.error(
            f"Image analysis failed for site_id '{site_id}' for image at '{image_path}' "
            f"with prompt: '{analysis_prompt_log}'"
        )
        logger.error(f"Error: {response.error}")

    return response.model_dump_json()
