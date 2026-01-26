# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Azure ML Antenna Detection Service.

This service handles communication with the Azure ML online endpoint for antenna detection.
Uses Azure credentials to authenticate and call the deployed AutoML model.
"""

import base64
import json
import logging
import os
from io import BytesIO
from typing import Any, Dict, List, Optional, Tuple

import requests
from azure.identity import DefaultAzureCredential
from PIL import Image, ImageDraw, ImageFont

from mcp_app.services.file_service import create_file_service
from mcp_app.utils.azure_ml_auth import get_azure_ml_endpoint_token
from mcp_app.utils.dns_config import apply_corporate_network_workarounds

logger = logging.getLogger(__name__)

# Apply DNS and SSL workarounds for local development (corporate network compatibility)
apply_corporate_network_workarounds()


def get_antenna_model_info() -> Tuple[str, str]:
    """Get antenna detection model name and version from environment.

    Reads AZURE_ML_ANTENNA_MODEL environment variable in format "model_name:model_version"
    (e.g., "antenna-anomaly-detection-model:v3")

    Returns:
        Tuple of (model_name, model_version)

    Raises:
        ValueError: If environment variable not set or in invalid format
    """
    model_str = os.getenv("AZURE_ML_ANTENNA_MODEL")
    if not model_str:
        raise ValueError(
            "AZURE_ML_ANTENNA_MODEL environment variable not set. "
            "Expected format: 'model_name:model_version'"
        )

    parts = model_str.split(":", 1)
    if len(parts) != 2:
        raise ValueError(
            f"Invalid AZURE_ML_ANTENNA_MODEL format: '{model_str}'. "
            "Expected format: 'model_name:model_version'"
        )

    model_name, model_version = parts
    return model_name.strip(), model_version.strip()


class AzureMLDetectionService:
    """Service for calling Azure ML antenna detection endpoint."""

    def __init__(
        self,
        endpoint_url: str = None,
        subscription_id: str = None,
        resource_group: str = None,
        workspace_name: str = None,
    ):
        """Initialize the Azure ML detection service.

        Args:
            endpoint_url: Azure ML endpoint scoring URI
            subscription_id: Azure subscription ID
            resource_group: Azure resource group name
            workspace_name: Azure ML workspace name
        """
        self.endpoint_url = endpoint_url or os.getenv("AZURE_ML_ANTENNA_DETECTION_ENDPOINT")
        self.subscription_id = subscription_id or os.getenv("AZURE_ML_SUBSCRIPTION_ID")
        self.resource_group = resource_group or os.getenv("AZURE_ML_RESOURCE_GROUP")
        self.workspace_name = workspace_name or os.getenv("AZURE_ML_WORKSPACE_NAME")

        if not all([self.endpoint_url, self.subscription_id, self.resource_group, self.workspace_name]):
            raise ValueError(
                "Azure ML configuration incomplete. Required: "
                "AZURE_ML_ANTENNA_DETECTION_ENDPOINT, AZURE_ML_SUBSCRIPTION_ID, "
                "AZURE_ML_RESOURCE_GROUP, AZURE_ML_WORKSPACE_NAME"
            )

        self.credential = DefaultAzureCredential()

        logger.info(
            f"Initialized AzureMLDetectionService with endpoint: {self.endpoint_url}"
        )

    def detect_antennas_from_path(
        self,
        image_path: str,
        score_threshold: float = 0.6,
    ) -> List[Dict[str, Any]]:
        """Detect antennas in an image using Azure ML endpoint.

        Args:
            image_path: Path to the image file
            score_threshold: Minimum confidence threshold (0.0-1.0)

        Returns:
            List of detection dictionaries with id, bbox, confidence, class_name

        Raises:
            RuntimeError: If endpoint call fails
            FileNotFoundError: If image file not found
            IOError: If image cannot be loaded
        """
        # Load image from storage
        file_service = create_file_service()
        try:
            image_bytes = file_service.get_file(image_path)
            image = Image.open(BytesIO(image_bytes))
            logger.info(f"Loaded image: {image_path} ({image.size[0]}x{image.size[1]})")
        except FileNotFoundError:
            error_msg = f"Image not found at {image_path}"
            logger.error(error_msg)
            raise FileNotFoundError(error_msg)
        except Exception as e:
            error_msg = f"Failed to load image from {image_path}: {e}"
            logger.error(error_msg)
            raise IOError(error_msg)

        return self._detect_antennas_from_image(image, score_threshold)

    def _detect_antennas_from_image(
        self,
        image: Image.Image,
        score_threshold: float = 0.6,
    ) -> List[Dict[str, Any]]:
        """Internal method to detect antennas in a PIL Image.

        Args:
            image: PIL Image object
            score_threshold: Minimum confidence threshold (0.0-1.0)

        Returns:
            List of detection dictionaries with id, bbox, confidence, class_name

        Raises:
            RuntimeError: If endpoint call fails
        """
        try:
            # Convert image to base64
            buffered = BytesIO()
            image.save(buffered, format="JPEG")
            image_b64 = base64.b64encode(buffered.getvalue()).decode("utf-8")

            # Prepare request payload
            # Endpoint expects "image" key (not "data")
            payload = {"image": image_b64}

            # Get authentication token using shared utility
            auth_token = get_azure_ml_endpoint_token(
                endpoint_url=self.endpoint_url,
                subscription_id=self.subscription_id,
                resource_group=self.resource_group,
                workspace_name=self.workspace_name,
                credential=self.credential,
            )

            # Call endpoint
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {auth_token}",
            }

            logger.info(f"Calling Azure ML endpoint: {self.endpoint_url}")
            response = requests.post(
                self.endpoint_url,
                headers=headers,
                json=payload,
                timeout=120,
                verify=False,  # Corporate network compatibility
            )
            response.raise_for_status()

            # Parse response
            result = response.json()
            logger.info(f"Azure ML detection request successful (status: {response.status_code})")

            # Handle different response formats
            # Azure ML might return the data directly or wrapped in a structure
            if isinstance(result, str):
                # Response might be JSON string, parse again
                result = json.loads(result)

            # Check for success flag
            if not result.get("success", True):
                error_msg = result.get("error", "Unknown error from Azure ML endpoint")
                raise RuntimeError(f"Azure ML endpoint returned error: {error_msg}")

            # Parse predictions structure
            # Format: {"predictions": [{"boxes": [{"box": {...}, "label": "...", "score": ...}]}]}
            predictions = result.get("predictions", [])
            if not predictions:
                logger.warning("No predictions in response")
                return []

            # Get first prediction (single image)
            prediction = predictions[0]
            boxes_data = prediction.get("boxes", [])

            # Get image dimensions for denormalizing coordinates
            img_width, img_height = image.size

            # Convert to standard detection format
            detections = []
            detection_id = 1

            for box_data in boxes_data:
                score = box_data.get("score", 0.0)

                # Apply score threshold
                if score < score_threshold:
                    continue

                label = box_data.get("label", "antenna")
                box = box_data.get("box", {})

                # Convert normalized coordinates (0-1) to pixel coordinates
                # Format: {"topX": ..., "topY": ..., "bottomX": ..., "bottomY": ...}
                x1 = box.get("topX", 0) * img_width
                y1 = box.get("topY", 0) * img_height
                x2 = box.get("bottomX", 0) * img_width
                y2 = box.get("bottomY", 0) * img_height

                bbox = [round(x1, 2), round(y1, 2), round(x2, 2), round(y2, 2)]

                detections.append({
                    "id": detection_id,
                    "bbox": bbox,
                    "confidence": round(score, 3),
                    "class_name": label,
                })
                detection_id += 1

            logger.info(
                f"Azure ML endpoint returned {len(boxes_data)} detections, "
                f"filtered to {len(detections)} after threshold {score_threshold}"
            )

            return detections

        except requests.exceptions.RequestException as e:
            error_msg = f"Azure ML endpoint call failed: {str(e)}"
            logger.error(error_msg, exc_info=True)
            raise RuntimeError(error_msg)
        except Exception as e:
            error_msg = f"Antenna detection failed: {str(e)}"
            logger.error(error_msg, exc_info=True)
            raise RuntimeError(error_msg)


# Singleton instance
_detection_service = None


def get_detection_service() -> AzureMLDetectionService:
    """Get or create singleton detection service instance.

    Returns:
        AzureMLDetectionService instance
    """
    global _detection_service
    if _detection_service is None:
        _detection_service = AzureMLDetectionService()
    return _detection_service


def save_detections_to_storage(
    detections: List[Dict[str, Any]],
    image_path: str,
    site_id: str,
    metadata: Dict[str, Any]
) -> str:
    """Save detection results to blob storage.

    Args:
        detections: List of detection dictionaries
        image_path: Path to the source image
        site_id: Site identifier
        metadata: Additional metadata to store (must include 'detection_model' and 'model_version')

    Returns:
        Path to the saved detection file
    """
    # Get model name and version from metadata
    model_name = metadata.get("detection_model", "unknown-model")
    model_version = metadata.get("model_version", "unknown-version")

    # Generate cache file path with model name and version (without .json extension)
    image_basename = os.path.splitext(os.path.basename(image_path))[0]
    cache_path = f"Sites/{site_id}/detection_cache/{model_name}/{model_version}/{image_basename}_detections"

    # Prepare data to save
    data = {
        "detections": detections,
        "metadata": metadata
    }

    # Save to blob storage using save_file method
    file_service = create_file_service()
    file_service.save_file(
        data=json.dumps(data, indent=2).encode('utf-8'),
        type="json",
        path=cache_path
    )

    logger.info(f"Saved {len(detections)} detections to {cache_path}.json")
    return f"{cache_path}.json"


def save_annotated_image_to_storage(
    image_path: str,
    site_id: str,
    detections: List[Dict[str, Any]],
    model_name: str,
    model_version: str,
) -> str:
    """Render bounding boxes on the image and save annotated copy to storage.

    Draws rectangles for each detection bbox and optional labels with confidence.

    Returns:
        str: Path to saved annotated JPEG in storage.
    """
    file_service = create_file_service()

    # Load original image
    image_bytes = file_service.get_file(image_path)
    image = Image.open(BytesIO(image_bytes)).convert("RGB")
    draw = ImageDraw.Draw(image)

    # Try to load default font; fallback silent if not available
    try:
        font = ImageFont.load_default()
    except Exception:
        font = None

    # Draw bboxes and labels
    for det in detections:
        bbox = det.get("bbox")
        if not bbox or len(bbox) != 4:
            continue
        x1, y1, x2, y2 = bbox
        color = (255, 0, 0)
        width = 3
        draw.rectangle([(x1, y1), (x2, y2)], outline=color, width=width)

        label = det.get("class_name", "antenna")
        conf = det.get("confidence")
        if conf is not None:
            label = f"{label} {conf:.2f}"
        if font and label:
            # Compute text size (handle PIL variations)
            try:
                tw, th = font.getsize(label)
            except Exception:
                tw, th = (0, 0)
            if tw and th:
                text_bg = (255, 255, 255)
                text_fg = (0, 0, 0)
                draw.rectangle([(x1, max(0, y1 - th - 2)), (x1 + tw + 4, y1)], fill=text_bg)
                draw.text((x1 + 2, max(0, y1 - th - 1)), label, fill=text_fg, font=font)

    # Build annotated path next to JSON cache
    image_basename = os.path.splitext(os.path.basename(image_path))[0]
    annotated_rel = f"Sites/{site_id}/detection_cache/{model_name}/{model_version}/{image_basename}_bbox.jpg"

    # Save JPEG to storage
    out = BytesIO()
    image.save(out, format="JPEG", quality=90)
    file_service.save_file(out.getvalue(), type="jpg", path=annotated_rel)

    saved_path = f"{annotated_rel}.jpg"
    logger.info(f"Saved annotated image to {saved_path}")
    return saved_path


def load_detections_from_storage(
    image_path: str,
    site_id: str,
) -> Optional[Dict[str, Any]]:
    """Load detection results from blob storage.

    Args:
        image_path: Path to the source image
        site_id: Site identifier

    Returns:
        Dict with detections and metadata, or None if not found
    """
    # Get model name and version from environment
    model_name, model_version = get_antenna_model_info()

    # Generate cache file path with model name and version
    image_basename = os.path.splitext(os.path.basename(image_path))[0]
    # Note: save_file adds .json extension, so we include it here for existence check
    cache_path = f"Sites/{site_id}/detection_cache/{model_name}/{model_version}/{image_basename}_detections.json"

    # Try to load from blob storage
    file_service = create_file_service()
    try:
        if not file_service.exists_at_path(cache_path):
            logger.info(f"No cached detections found at {cache_path}")
            return None

        cached_data = file_service.get_file(cache_path)
        data = json.loads(cached_data.decode('utf-8'))

        logger.info(f"Loaded {len(data.get('detections', []))} detections from {cache_path}")
        return data
    except Exception as e:
        logger.warning(f"Failed to load cached detections from {cache_path}: {e}")
        return None
