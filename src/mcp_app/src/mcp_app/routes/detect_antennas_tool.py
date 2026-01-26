# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Antenna Detection Tool blueprint (lightweight detection only)."""

import json
import logging
import os

import azure.functions as func

from mcp_app.models import ToolProperty
from mcp_app.services.azure_ml_detection_service import (
    get_antenna_model_info,
    get_detection_service,
    load_detections_from_storage,
    save_annotated_image_to_storage,
    save_detections_to_storage,
)

logger = logging.getLogger(__name__)
bp = func.Blueprint()
_IMAGE_PATH_PROPERTY_NAME = "image_path"
_SITE_ID_PROPERTY_NAME = "site_id"
_SCORE_THRESHOLD_PROPERTY_NAME = "score_threshold"
_AZIMUTH_PROPERTY_NAME = "azimuth"


# Define tool properties (input parameters)
tool_properties = [
    ToolProperty(
        propertyName=_IMAGE_PATH_PROPERTY_NAME,
        propertyType="string",
        description="Path to tower image for antenna detection",
        required=True
    ),
    ToolProperty(
        propertyName=_SITE_ID_PROPERTY_NAME,
        propertyType="string",
        description="Site identifier",
        required=True
    ),
    ToolProperty(
        propertyName=_SCORE_THRESHOLD_PROPERTY_NAME,
        propertyType="number",
        description="Minimum confidence score for detections (0.0-1.0, default: 0.6)",
        required=False
    ),
    ToolProperty(
        propertyName=_AZIMUTH_PROPERTY_NAME,
        propertyType="number",
        description="Expected azimuth/sector orientation in degrees (0-360) for contextual filtering",
        required=True
    )
]

tool_properties_json = json.dumps(
    [prop.model_dump(by_alias=True) for prop in tool_properties]
)


@bp.generic_trigger(
    arg_name="context",
    type="mcpToolTrigger",
    toolName="detect_antennas",
    description="Detect antennas in tower imagery and return bounding boxes with confidence scores",
    toolProperties=tool_properties_json,
)
def detect_antennas(context) -> str:
    """Detect antennas in tower imagery using Azure ML AutoML model.

    This tool performs object detection using a custom-trained AutoML model deployed
    on Azure ML Online Endpoint. Results are filtered by confidence score and aspect
    ratio to ensure high-quality antenna detections.

    Input Example:
        {
            "arguments": {
                "image_path": "Sites/SITE001/images/postconstruction/Center In/IMG_001.JPG",
                "site_id": "SITE001",
                "azimuth": 45.0,
                "score_threshold": 0.6
            }
        }

    Output Example:
        {
            "status": "success",
            "detections": [
                {
                    "id": 1,
                    "bbox": [100, 100, 200, 400],
                    "confidence": 0.95,
                    "class_name": "panel antenna"
                },
                {
                    "id": 2,
                    "bbox": [250, 150, 350, 450],
                    "confidence": 0.88,
                    "class_name": "panel antenna"
                }
            ],
            "metadata": {
                "number_of_detections": 2,
                "score_threshold": 0.6,
                "azimuth": 45.0,
                "detection_model": "antenna-anomaly-detection-model",
                "model_version": "v3",
                "image_path": "Sites/SITE001/images/postconstruction/Center In/IMG_001.JPG",
                "site_id": "SITE001"
            }
        }

    Returns:
        JSON string with detection results containing bounding boxes and confidence scores
    """
    try:
        # Parse and validate input
        content = json.loads(context)
        arguments = content["arguments"]

        # Validate image_path
        image_path = arguments.get(_IMAGE_PATH_PROPERTY_NAME)
        if not isinstance(image_path, str) or not image_path.strip():
            error_msg = "'image_path' must be a non-empty string"
            logger.error(error_msg)
            return json.dumps({"status": "error", "error": error_msg})

        image_path = image_path.strip()

        # Validate site_id
        site_id = arguments.get(_SITE_ID_PROPERTY_NAME)
        if not isinstance(site_id, str) or not site_id.strip():
            error_msg = "'site_id' must be a non-empty string"
            logger.error(error_msg)
            return json.dumps({"status": "error", "error": error_msg})

        site_id = site_id.strip()

        # Optional score threshold (read default from environment)
        default_threshold = float(os.getenv("AZURE_ML_ANTENNA_SCORE_THRESHOLD", "0.6"))
        score_threshold = arguments.get(_SCORE_THRESHOLD_PROPERTY_NAME, default_threshold)
        if not isinstance(score_threshold, (int, float)) or not 0.0 <= score_threshold <= 1.0:
            error_msg = "'score_threshold' must be a number between 0.0 and 1.0"
            logger.error(error_msg)
            return json.dumps({"status": "error", "error": error_msg})

        # Validate azimuth
        azimuth = arguments.get(_AZIMUTH_PROPERTY_NAME)
        if not isinstance(azimuth, (int, float)) or not 0.0 <= azimuth <= 360.0:
            error_msg = "'azimuth' must be a number between 0.0 and 360.0"
            logger.error(error_msg)
            return json.dumps({"status": "error", "error": error_msg})

        logger.info(
            f"Detecting antennas for {site_id}: {image_path} "
            f"(threshold: {score_threshold}, azimuth: {azimuth})"
        )

        # Call detection pipeline
        result = _run_detection(image_path, site_id, score_threshold, azimuth)

        return json.dumps(result)

    except json.JSONDecodeError as e:
        error_msg = f"Invalid JSON context: {str(e)}"
        logger.error(error_msg)
        return json.dumps({"status": "error", "error": error_msg})

    except Exception as e:
        error_msg = f"Antenna detection failed: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return json.dumps({"status": "error", "error": error_msg})


def _run_detection(image_path: str, site_id: str, score_threshold: float, azimuth: float) -> dict:
    """Run lightweight antenna detection pipeline using Azure ML AutoML model.

    Args:
        image_path: Path to input image (e.g., "Sites/SITE001/images/IMG_001.JPG")
        site_id: Site identifier (e.g., "SITE001")
        score_threshold: Minimum confidence threshold for filtering (0.0-1.0,
            default: from AZURE_ML_ANTENNA_SCORE_THRESHOLD env var)
        azimuth: Expected azimuth/sector orientation in degrees (0-360, e.g., 45.0)

    Returns:
        dict with detection results

    Example Return:
        {
            "status": "success",
            "detections": [
                {
                    "id": 1,
                    "bbox": [100, 100, 200, 400],
                    "confidence": 0.95,
                    "class_name": "antenna"
                }
            ],
            "metadata": {
                "number_of_detections": 1,
                "score_threshold": 0.6,
                "azimuth": 45.0,
                "detection_model": "antenna-anomaly-detection-model",
                "model_version": "v3",
                "image_path": "Sites/SITE001/images/IMG_001.JPG",
                "site_id": "SITE001"
            }
        }
    """
    # Get model name and version from environment
    model_name, model_version = get_antenna_model_info()

    # Check if we have cached detections first
    cached_data = load_detections_from_storage(image_path, site_id)

    if cached_data is not None:
        # Return cached results
        logger.info(f"Returning cached detections for {image_path} (from storage cache)")
        return {
            "status": "success",
            "detections": cached_data.get("detections", []),
            "metadata": cached_data.get("metadata", {})
        }

    # No cache found - run detection
    logger.info(f"No cached detections found for {image_path}. Running fresh detection.")
    detection_service = get_detection_service()
    detections = detection_service.detect_antennas_from_path(image_path, score_threshold)

    # Prepare metadata
    metadata = {
        "number_of_detections": len(detections),
        "score_threshold": score_threshold,
        "azimuth": azimuth,
        "detection_model": model_name,
        "model_version": model_version,
        "image_path": image_path,
        "site_id": site_id
    }

    # Save detections JSON to storage
    save_detections_to_storage(detections, image_path, site_id, metadata)

    # Save annotated image and add path to metadata
    try:
        annotated_path = save_annotated_image_to_storage(
            image_path=image_path,
            site_id=site_id,
            detections=detections,
            model_name=model_name,
            model_version=model_version,
        )
        metadata["annotated_image_path"] = annotated_path
    except Exception as e:
        logger.warning(f"Failed to save annotated image: {e}")
    return {
        "status": "success",
        "detections": detections,
        "metadata": metadata
    }
