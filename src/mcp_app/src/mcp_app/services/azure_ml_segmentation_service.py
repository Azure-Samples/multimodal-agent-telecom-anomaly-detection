# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Azure ML SAM Segmentation Service.

This service handles communication with the Azure ML online endpoint for SAM
(Segment Anything Model) segmentation. Uses Azure credentials to authenticate
and call the deployed segmentation model.
"""

import base64
import json
import logging
import os
from typing import List, Optional
from io import BytesIO

import numpy as np
import requests
from azure.identity import DefaultAzureCredential
from PIL import Image

from mcp_app.utils.dns_config import apply_corporate_network_workarounds
from mcp_app.utils.azure_ml_auth import get_azure_ml_endpoint_token
from mcp_app.services.file_service import create_file_service

logger = logging.getLogger(__name__)

# Apply DNS and SSL workarounds for local development (corporate network compatibility)
apply_corporate_network_workarounds()


class AzureMLSegmentationService:
    """Service for calling Azure ML SAM segmentation endpoint."""

    def __init__(
        self,
        endpoint_url: str = None,
        subscription_id: str = None,
        resource_group: str = None,
        workspace_name: str = None,
    ):
        """Initialize the Azure ML segmentation service.

        Args:
            endpoint_url: Azure ML SAM endpoint scoring URI
            subscription_id: Azure subscription ID
            resource_group: Azure resource group name
            workspace_name: Azure ML workspace name
        """
        self.endpoint_url = endpoint_url or os.getenv("AZURE_ML_SAM_ENDPOINT")
        self.subscription_id = subscription_id or os.getenv("AZURE_ML_SUBSCRIPTION_ID")
        self.resource_group = resource_group or os.getenv("AZURE_ML_RESOURCE_GROUP")
        self.workspace_name = workspace_name or os.getenv("AZURE_ML_WORKSPACE_NAME")

        if not all([self.endpoint_url, self.subscription_id, self.resource_group, self.workspace_name]):
            raise ValueError(
                "Azure ML configuration incomplete. Required: "
                "AZURE_ML_SAM_ENDPOINT, AZURE_ML_SUBSCRIPTION_ID, "
                "AZURE_ML_RESOURCE_GROUP, AZURE_ML_WORKSPACE_NAME"
            )

        self.credential = DefaultAzureCredential()

        logger.info(
            f"Initialized AzureMLSegmentationService with endpoint: {self.endpoint_url}"
        )

    def segment_region(
        self,
        image_path: str,
        bbox: List[float],
    ) -> Optional[np.ndarray]:
        """Segment a region in an image using SAM.

        Args:
            image_path: Path to the image file
            bbox: Bounding box [x1, y1, x2, y2] in pixel coordinates

        Returns:
            Binary mask as numpy array (height x width) with 0/1 values,
            or None if segmentation fails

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

        return self._segment_region_from_image(image, bbox)

    def _segment_region_from_image(
        self,
        image: Image.Image,
        bbox: List[float],
    ) -> Optional[np.ndarray]:
        """Internal method to segment a region in a PIL Image using SAM.

        Args:
            image: PIL Image object
            bbox: Bounding box [x1, y1, x2, y2] in pixel coordinates

        Returns:
            Binary mask as numpy array (height x width) with 0/1 values,
            or None if segmentation fails

        Raises:
            RuntimeError: If endpoint call fails
        """
        try:
            # Convert image to base64
            buffered = BytesIO()
            image.save(buffered, format="JPEG")
            image_b64 = base64.b64encode(buffered.getvalue()).decode("utf-8")

            # Convert bbox to SAM format: [[x1, y1, x2, y2]]
            # SAM expects input_boxes as JSON string of nested list
            input_boxes = json.dumps([[bbox]])

            # Prepare request payload
            # SAM expects: columns with image, input_points, input_boxes, input_labels, multimask_output
            payload = {
                "input_data": {
                    "columns": ["image", "input_points", "input_boxes", "input_labels", "multimask_output"],
                    "data": [[image_b64, "[]", input_boxes, "[]", False]]
                }
            }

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

            logger.info(f"Calling Azure ML SAM endpoint: {self.endpoint_url}")
            logger.debug(f"Bbox for segmentation: {bbox}")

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
            logger.debug(f"SAM response type: {type(result)}")

            # Parse SAM response structure
            # Expected: [{"response": {"predictions": [{"masks_per_prediction": [...]}]}}]
            if isinstance(result, list) and len(result) > 0:
                response_obj = result[0]

                if isinstance(response_obj, dict) and "response" in response_obj:
                    predictions = response_obj["response"].get("predictions", [])

                    if predictions and len(predictions) > 0:
                        masks_per_pred = predictions[0].get("masks_per_prediction", [])

                        if masks_per_pred and len(masks_per_pred) > 0:
                            # Get the first (best) mask
                            mask_data = masks_per_pred[0]

                            if isinstance(mask_data, dict) and "encoded_binary_mask" in mask_data:
                                # Decode base64 PNG mask
                                mask_b64 = mask_data["encoded_binary_mask"]
                                mask_bytes = base64.b64decode(mask_b64)
                                mask_image = Image.open(BytesIO(mask_bytes))

                                # Convert to numpy array and ensure binary (0/1)
                                mask_array = np.array(mask_image)

                                # If grayscale, take first channel
                                if len(mask_array.shape) == 3:
                                    mask_array = mask_array[:, :, 0]

                                # Convert to binary (threshold at 127)
                                mask_binary = (mask_array > 127).astype(np.uint8)

                                # Resize to original image size if needed
                                if mask_binary.shape != (image.size[1], image.size[0]):
                                    mask_pil = Image.fromarray(mask_binary * 255)
                                    mask_pil = mask_pil.resize(image.size, Image.NEAREST)
                                    mask_binary = (np.array(mask_pil) > 0).astype(np.uint8)

                                logger.info(
                                    f"SAM segmentation successful. Mask shape: {mask_binary.shape}, "
                                    f"Score: {mask_data.get('score', 'N/A')}"
                                )

                                return mask_binary

            logger.warning("SAM endpoint returned no valid masks")
            return None

        except requests.exceptions.RequestException as e:
            error_msg = f"Azure ML SAM endpoint call failed: {str(e)}"
            logger.error(error_msg, exc_info=True)
            raise RuntimeError(error_msg)
        except Exception as e:
            error_msg = f"SAM segmentation failed: {str(e)}"
            logger.error(error_msg, exc_info=True)
            raise RuntimeError(error_msg)


# Singleton instance
_segmentation_service = None


def get_segmentation_service() -> AzureMLSegmentationService:
    """Get or create singleton segmentation service instance.

    Returns:
        AzureMLSegmentationService instance
    """
    global _segmentation_service
    if _segmentation_service is None:
        _segmentation_service = AzureMLSegmentationService()
    return _segmentation_service
