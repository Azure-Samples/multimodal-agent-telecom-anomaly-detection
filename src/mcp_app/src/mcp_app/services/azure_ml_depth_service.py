# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Azure ML DAM Depth Estimation Service.

This service handles communication with the Azure ML online endpoint for DAM
(Depth Anything Model). Uses Azure credentials to authenticate and call the
deployed depth estimation model.
"""

import base64
import gzip
import json
import logging
import os
import time
from typing import Optional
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


class AzureMLDepthService:
    """Service for calling Azure ML DAM depth estimation endpoint."""

    def __init__(
        self,
        endpoint_url: str = None,
        subscription_id: str = None,
        resource_group: str = None,
        workspace_name: str = None,
        encoder: str = None,
        metric_depth: str = None,
        max_depth: str = None,
    ):
        """Initialize the Azure ML depth estimation service.

        Args:
            endpoint_url: Azure ML DAM endpoint scoring URI
            subscription_id: Azure subscription ID
            resource_group: Azure resource group name
            workspace_name: Azure ML workspace name
            encoder: Depth model encoder type (vits, vitb, vitl)
            metric_depth: Depth metric dataset (vkitti, kitti, nyu)
            max_depth: Maximum depth value in meters
        """
        self.endpoint_url = endpoint_url or os.getenv("AZURE_ML_DAM_ENDPOINT")
        self.subscription_id = subscription_id or os.getenv("AZURE_ML_SUBSCRIPTION_ID")
        self.resource_group = resource_group or os.getenv("AZURE_ML_RESOURCE_GROUP")
        self.workspace_name = workspace_name or os.getenv("AZURE_ML_WORKSPACE_NAME")
        self.encoder = encoder or os.getenv("AZURE_ML_DEPTH_ENCODER", "vitb")
        self.metric_depth = metric_depth or os.getenv("AZURE_ML_DEPTH_METRIC", "kitti")
        self.max_depth = max_depth or os.getenv("AZURE_ML_DEPTH_MAX_DEPTH", "40.0")

        if not all([self.endpoint_url, self.subscription_id, self.resource_group, self.workspace_name]):
            raise ValueError(
                "Azure ML configuration incomplete. Required: "
                "AZURE_ML_DAM_ENDPOINT, AZURE_ML_SUBSCRIPTION_ID, "
                "AZURE_ML_RESOURCE_GROUP, AZURE_ML_WORKSPACE_NAME"
            )

        self.credential = DefaultAzureCredential()

        logger.info(
            f"Initialized AzureMLDepthService with endpoint: {self.endpoint_url}, "
            f"encoder: {self.encoder}, metric: {self.metric_depth}, max_depth: {self.max_depth}"
        )

    def estimate_depth(
        self,
        image_path: str,
    ) -> Optional[np.ndarray]:
        """Estimate depth map for an image using DAM.

        Args:
            image_path: Path to the image file

        Returns:
            Depth map as numpy array (height x width) in meters,
            or None if depth estimation fails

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

        return self._estimate_depth_from_image(image)

    def _estimate_depth_from_image(
        self,
        image: Image.Image,
    ) -> Optional[np.ndarray]:
        """Internal method to estimate depth for a PIL Image using DAM.

        Args:
            image: PIL Image object

        Returns:
            Depth map as numpy array (height x width) in meters,
            or None if depth estimation fails

        Raises:
            RuntimeError: If endpoint call fails
        """
        try:
            # Convert image to base64
            buffered = BytesIO()
            image.save(buffered, format="JPEG")
            image_b64 = base64.b64encode(buffered.getvalue()).decode("utf-8")

            # Prepare request payload with model parameters
            # DAM requires: image, encoder, metric_depth, max_depth
            payload = {
                "image": image_b64,
                "encoder": self.encoder,
                "metric_depth": self.metric_depth,
                "max_depth": float(self.max_depth)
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

            start_time = time.perf_counter()
            response = requests.post(
                self.endpoint_url,
                headers=headers,
                json=payload,
                timeout=120,
                verify=False,  # Corporate network compatibility
            )
            endpoint_duration = time.perf_counter() - start_time
            logger.info(f"DAM endpoint response time: {endpoint_duration:.3f}s")

            response.raise_for_status()

            # Parse response - DAM returns JSON string that needs to be parsed
            result = response.json()

            # If result is a string, parse it again
            if isinstance(result, str):
                result = json.loads(result)

            # Handle compressed DAM responses (base64 + gzip) when indicated
            if isinstance(result, dict) and result.get("compressed"):
                logger.info("Decoding compressed DAM response")
                result = self._decode_compressed_result(result)

            # Parse DAM response structure
            # Expected format varies - could be direct array or wrapped in dict
            depth_map = None

            if isinstance(result, dict):
                # Check for depth_map key
                if "depth_map" in result:
                    depth_data = result["depth_map"]
                    depth_map = np.array(depth_data, dtype=np.float32)
                elif "predictions" in result:
                    # Alternative format
                    depth_map = np.array(result["predictions"], dtype=np.float32)
                else:
                    logger.warning(
                        f"Unexpected response structure. Available keys: {list(result.keys())}"
                    )
            elif isinstance(result, list):
                # Direct array format
                depth_map = np.array(result, dtype=np.float32)

            if depth_map is not None:
                # Ensure 2D array
                if len(depth_map.shape) == 1:
                    # May need to reshape based on image dimensions
                    # Assume square or use image aspect ratio
                    height, width = image.size[1], image.size[0]
                    depth_map = depth_map.reshape((height, width))

                logger.info(
                    f"Depth estimation successful. Shape: {depth_map.shape}, "
                    f"Range: {depth_map.min():.2f}m - {depth_map.max():.2f}m"
                )

                # Extract depth visualization if available
                depth_viz = result.get('depth_visualization') if isinstance(result, dict) else None

                # Return both depth map and visualization
                return {
                    'depth_map': depth_map,
                    'depth_visualization': depth_viz
                }

            logger.warning("Endpoint returned no valid depth map")
            return None

        except requests.exceptions.RequestException as e:
            error_msg = f"Depth endpoint call failed: {str(e)}"
            logger.error(error_msg, exc_info=True)
            raise RuntimeError(error_msg)
        except Exception as e:
            error_msg = f"Depth estimation failed: {str(e)}"
            logger.error(error_msg, exc_info=True)
            raise RuntimeError(error_msg)

    def _decode_compressed_result(self, result: dict):
        """Decode compressed DAM response that wraps data as base64 gzip.

        Args:
            result: Response dict containing compression metadata and data

        Returns:
            Decoded JSON object from the compressed payload

        Raises:
            RuntimeError: If compression type is unsupported or decoding fails
        """
        compression = result.get("compression")
        if compression != "gzip":
            raise RuntimeError(f"Unsupported compression type: {compression}")

        data_b64 = result.get("data")
        if not data_b64:
            raise RuntimeError("Compressed response missing 'data' field")

        try:
            start_time = time.perf_counter()
            compressed_bytes = base64.b64decode(data_b64)
            decompressed = gzip.decompress(compressed_bytes)
            json_data = json.loads(decompressed.decode("utf-8"))
            decompression_duration = time.perf_counter() - start_time
            logger.info(f"Decompression time: {decompression_duration:.3f}s")
        except Exception as e:
            raise RuntimeError("Failed to base64-decode and decompress compressed data") from e

        return json_data


# Singleton instance
_depth_service = None


def get_depth_service() -> AzureMLDepthService:
    """Get or create singleton depth service instance.

    Returns:
        AzureMLDepthService instance
    """
    global _depth_service
    if _depth_service is None:
        _depth_service = AzureMLDepthService()
    return _depth_service
