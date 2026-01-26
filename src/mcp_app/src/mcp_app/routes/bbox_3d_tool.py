# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""3D Bounding Box Generation Tool blueprint."""

import json
import logging
import os
import time
from typing import Optional

import azure.functions as func
import cv2
import numpy as np

from mcp_app.models import ToolProperty
from mcp_app.constants import METERS_TO_FEET
from mcp_app.services.file_service import create_file_service
from mcp_app.services.azure_ml_detection_service import (
    get_detection_service,
    get_antenna_model_info,
    load_detections_from_storage,
    save_detections_to_storage
)
from mcp_app.utils.camera_exif import get_focal_length_from_exif
from mcp_app.services.azure_ml_segmentation_service import get_segmentation_service
from mcp_app.services.azure_ml_depth_service import get_depth_service

logger = logging.getLogger(__name__)
bp = func.Blueprint()
_IMAGE_PATH_PROPERTY_NAME = "image_path"
_SITE_ID_PROPERTY_NAME = "site_id"
_AZIMUTH_PROPERTY_NAME = "azimuth"
_SCORE_THRESHOLD_PROPERTY_NAME = "score_threshold"

# File service for blob storage persistence
_file_service = create_file_service()


def _convert_numpy_types(obj):
    """Convert numpy types to Python native types for JSON serialization.

    Args:
        obj: Object that may contain numpy types

    Returns:
        Object with numpy types converted to Python native types
    """
    if isinstance(obj, np.integer):
        return int(obj)
    elif isinstance(obj, np.floating):
        return float(obj)
    elif isinstance(obj, np.ndarray):
        return obj.tolist()
    elif isinstance(obj, dict):
        return {key: _convert_numpy_types(value) for key, value in obj.items()}
    elif isinstance(obj, list):
        return [_convert_numpy_types(item) for item in obj]
    return obj


def _get_bbox_cache_path(image_path: str, site_id: str) -> tuple[str, bool]:
    """Get the cache file path for 3D bbox results and check if it exists.

    Args:
        image_path: Path to the input image.
        site_id: Site ID for organizing cache.

    Returns:
        tuple: (cache_file_path, cache_exists)
    """
    image_basename = os.path.splitext(os.path.basename(image_path))[0]
    cache_path = f"Sites/{site_id}/3d_bbox_cache/{image_basename}_3d_bbox.json"
    cache_exists = _file_service.exists_at_path(cache_path)
    return cache_path, cache_exists


def _load_cached_bbox(cache_path: str, start_time: float) -> Optional[dict]:
    """Load cached 3D bounding box results from blob storage.

    Args:
        cache_path: Path to the cached results file.
        start_time: Start time for elapsed time calculation.

    Returns:
        Dict with cached results or None if loading fails.
    """
    try:
        logger.info(f"Found existing 3D bbox cache at: {cache_path}")
        cached_bytes = _file_service.get_file(str(cache_path))
        cached_result = json.loads(cached_bytes.decode('utf-8'))
        elapsed_time = time.time() - start_time
        logger.info(
            f"Loaded cached 3D bbox results. "
            f"Detections: {len(cached_result.get('detections', []))}, "
            f"Time elapsed: {elapsed_time:.2f}s"
        )
        return cached_result
    except Exception as e:
        logger.warning(
            f"Failed to load cached 3D bbox results from {cache_path}: {e}. "
            f"Will regenerate."
        )
        return None


# Define tool properties (input parameters)
tool_properties = [
    ToolProperty(
        propertyName=_IMAGE_PATH_PROPERTY_NAME,
        propertyType="string",
        description="Path to tower image for 3D box generation",
        required=True
    ),
    ToolProperty(
        propertyName=_SITE_ID_PROPERTY_NAME,
        propertyType="string",
        description="Site identifier",
        required=True
    ),
    ToolProperty(
        propertyName=_AZIMUTH_PROPERTY_NAME,
        propertyType="number",
        description="Expected azimuth/sector orientation in degrees (0-360, required if no cached detections)",
        required=False
    ),
    ToolProperty(
        propertyName=_SCORE_THRESHOLD_PROPERTY_NAME,
        propertyType="number",
        description="Detection confidence threshold (0.0-1.0, default: 0.6, used if no cached detections)",
        required=False
    )
]

tool_properties_json = json.dumps(
    [prop.model_dump(by_alias=True) for prop in tool_properties]
)


@bp.generic_trigger(
    arg_name="context",
    type="mcpToolTrigger",
    toolName="generate_3d_bounding_boxes",
    description="Generate 3D bounding boxes with depth, orientation, and ACL clustering from existing detections",
    toolProperties=tool_properties_json,
)
def generate_3d_bounding_boxes(context) -> str:
    """Generate 3D bounding boxes from antenna detections.

    This tool enriches antenna detections with:
    - Oriented bounding boxes (OBB)
    - Distance estimation
    - 3D visualization

    Behavior:
    - Prefers cached detections from detect_antennas (optimal, avoids LLM hallucination)
    - If no cache exists, runs detection internally (requires azimuth parameter)

    Input Example (using cache):
        {
            "arguments": {
                "image_path": "Sites/SITE001/images/postconstruction/Center In/IMG_001.JPG",
                "site_id": "SITE001"
            }
        }

    Input Example (no cache, runs detection internally):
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
                    "obb": [[100, 100], [200, 100], [200, 400], [100, 400]],
                    "confidence": 0.95,
                    "dimensions": {
                        "height_in_feet": 6.0,
                        "width_in_feet": 1.5,
                        "depth_in_feet": 0.7
                    },
                    "distance": {
                        "median_distance": 53.1,
                        "mean_distance": 53.5,
                        "min_distance": 51.8,
                        "max_distance": 54.8,
                        "std_distance": 0.75
                    },
                    "class_name": "panel antenna"
                }
            ],
            "visualization_path": "Sites/SITE001/intermediate-image-results/3d_boxes_output.jpg",
            "metadata": {
                "num_antennas": 2,
                "model_version": "v1.0",
                "detection_model": "antenna-anomaly-detection-model:v3",
                "segmentation_model": "sam",
                "depth_model": "depth-anything-v2-metric",
                "max_distance_feet": 120
            }
        }

    Returns:
        JSON string with enriched 3D detection results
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

        start_time = time.time()
        logger.info(f"Processing 3D bbox generation for {site_id}: {image_path}")

        # Check blob storage cache first
        cache_path, cache_exists = _get_bbox_cache_path(image_path, site_id)
        if cache_exists:
            cached_result = _load_cached_bbox(cache_path, start_time)
            if cached_result is not None:
                logger.info(f"Returning cached 3D bbox results from {cache_path}")
                return json.dumps(cached_result)

        # Optional parameters for internal detection
        azimuth = arguments.get(_AZIMUTH_PROPERTY_NAME)
        default_threshold = float(os.getenv("AZURE_ML_ANTENNA_SCORE_THRESHOLD", "0.6"))
        score_threshold = arguments.get(_SCORE_THRESHOLD_PROPERTY_NAME, default_threshold)

        # Try to retrieve detections from blob storage (saved by detect_antennas)
        cached_data = load_detections_from_storage(image_path, site_id)

        if cached_data is None:
            # No cache found - run detection internally
            logger.info(f"No cached detections found for {image_path}. Running detection internally.")

            if azimuth is None:
                error_msg = (
                    "No cached detections found and 'azimuth' parameter not provided. "
                    "Either call detect_antennas first, or provide 'azimuth' parameter for internal detection."
                )
                logger.error(error_msg)
                return json.dumps({"status": "error", "error": error_msg})

            # Run detection using service
            # Get model name and version from environment
            model_name, model_version = get_antenna_model_info()

            detection_service = get_detection_service()
            detections = detection_service.detect_antennas_from_path(image_path, score_threshold)

            if not detections:
                error_msg = f"Internal detection returned no antennas for {image_path}"
                logger.error(error_msg)
                return json.dumps({"status": "error", "error": error_msg})

            # Save detections to storage for future use
            metadata = {
                "number_of_detections": len(detections),
                "score_threshold": score_threshold,
                "azimuth": azimuth,
                "detection_model": model_name,
                "model_version": model_version
            }
            save_detections_to_storage(detections, image_path, site_id, metadata)
            logger.info(f"Internal detection found {len(detections)} antennas")
        else:
            # Use cached detections
            detections = cached_data.get("detections", [])
            logger.info(f"Retrieved {len(detections)} cached detections for {image_path}")

        logger.info(f"Generating 3D bboxes for {site_id}: {image_path} ({len(detections)} detections)")

        # Run 2-step enrichment pipeline (detection already done separately)
        result = _run_3d_pipeline(image_path, site_id, detections)

        # Convert numpy types to native Python types for JSON serialization
        result = _convert_numpy_types(result)

        # Save result to blob storage cache
        try:
            result_json = json.dumps(result, indent=2)
            _file_service.save_file(
                result_json.encode('utf-8'),
                "json",
                cache_path.replace('.json', '')  # save_file adds .json extension
            )
            elapsed_time = time.time() - start_time
            logger.info(
                f"Saved 3D bbox results to cache: {cache_path} "
                f"(Time elapsed: {elapsed_time:.2f}s)"
            )
        except Exception as e:
            logger.warning(f"Failed to save 3D bbox cache to {cache_path}: {e}")

        return json.dumps(result)

    except json.JSONDecodeError as e:
        error_msg = f"Invalid JSON context: {str(e)}"
        logger.error(error_msg)
        return json.dumps({"status": "error", "error": error_msg})

    except Exception as e:
        error_msg = f"3D bbox detection failed: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return json.dumps({"status": "error", "error": error_msg})


def _run_3d_pipeline(image_path: str, site_id: str, detections: list) -> dict:
    """Run the 2-step 3D enrichment pipeline on existing detections.

    This pipeline takes detections from the detect_antennas tool and enriches them
    with OBB, depth estimation, and 3D visualization. Designed for single-sector
    Center In views where clustering and ACL assignment are not needed.

    Args:
        image_path: Path to input image (e.g., "Sites/SITE001/images/IMG_001.JPG")
        site_id: Site identifier (e.g., "SITE001")
        detections: List of detection objects from detect_antennas tool
            Example: [
                {"id": 1, "bbox": [100, 100, 200, 400], "confidence": 0.95, "class_name": "panel antenna"},
                {"id": 2, "bbox": [250, 150, 350, 450], "confidence": 0.88, "class_name": "panel antenna"}
            ]

    Returns:
        dict with enriched 3D detection results

    Example Return:
        {
            "status": "success",
            "detections": [
                {
                    "id": 1,
                    "bbox": [100, 100, 200, 400],
                    "obb": [[100, 100], [200, 100], [200, 400], [100, 400]],
                    "confidence": 0.95,
                    "dimensions": {
                        "height_in_feet": 6.0,
                        "width_in_feet": 1.5,
                        "depth_in_feet": 0.7
                    },
                    "distance": {
                        "median_distance": 53.1,
                        "mean_distance": 53.5,
                        "min_distance": 51.8,
                        "max_distance": 54.8,
                        "std_distance": 0.75
                    },
                    "class_name": "panel antenna"
                }
            ],
            "visualization_path": "Sites/SITE001/intermediate-image-results/3d_boxes_IMG_001.JPG",
            "metadata": {"num_antennas": 1, "model_version": "v1.0"}
        }
    """
    logger.info(
        f"Starting 3D bounding box generation for {image_path} "
        f"with {len(detections)} detections"
    )

    # Step 1: Segmentation & OBB Fitting
    detections = _step1_segmentation_and_obb(image_path, detections)

    # Create and save segmentation visualization
    try:
        segmentation_viz = _create_segmentation_visualization(image_path, detections)
        if segmentation_viz:
            image_basename = os.path.splitext(os.path.basename(image_path))[0]
            seg_viz_filename = f"segmentation_viz_{image_basename}"
            seg_viz_path = f"Sites/{site_id}/intermediate-image-results/{seg_viz_filename}.png"

            _file_service.save_file(
                segmentation_viz,
                "png",
                seg_viz_path.replace('.png', '')  # save_file adds extension
            )
            logger.info(f"Saved segmentation visualization to: {seg_viz_path}")
        else:
            seg_viz_path = None
            logger.warning("Segmentation visualization creation failed")
    except Exception as e:
        seg_viz_path = None
        logger.warning(f"Failed to create/save segmentation visualization: {e}")

    # Step 2: Depth Estimation
    detections, depth_visualization, raw_depth_map = _step2_estimate_depth(image_path, detections)

    # Convert masks to compact metadata for response efficiency
    _convert_masks_to_metadata(detections)

    # Create and save raw depth visualization
    raw_depth_viz_path = None
    if raw_depth_map is not None:
        try:
            raw_depth_viz = _create_raw_depth_visualization(raw_depth_map)
            if raw_depth_viz:
                image_basename = os.path.splitext(os.path.basename(image_path))[0]
                raw_depth_filename = f"raw_depth_map_{image_basename}"
                raw_depth_viz_path = f"Sites/{site_id}/intermediate-image-results/{raw_depth_filename}.png"

                _file_service.save_file(
                    raw_depth_viz,
                    "png",
                    raw_depth_viz_path.replace('.png', '')  # save_file adds extension
                )
                logger.info(f"Saved raw depth map visualization to: {raw_depth_viz_path}")
            else:
                logger.warning("Raw depth visualization creation failed")
        except Exception as e:
            logger.warning(f"Failed to create/save raw depth visualization: {e}")

    # Step 3: 3D Visualization
    output = _step3_visualize_3d(image_path, detections, site_id)

    # Add all visualization paths to metadata
    if seg_viz_path:
        output["metadata"]["segmentation_visualization_path"] = seg_viz_path
    if raw_depth_viz_path:
        output["metadata"]["raw_depth_visualization_path"] = raw_depth_viz_path

    # Save depth visualization to blob storage if available
    if depth_visualization:
        try:
            image_basename = os.path.splitext(os.path.basename(image_path))[0]
            depth_viz_filename = f"depth_viz_{image_basename}"
            depth_viz_path = f"Sites/{site_id}/intermediate-image-results/{depth_viz_filename}.png"

            # Decode base64 and save to blob storage
            import base64
            depth_viz_bytes = base64.b64decode(depth_visualization)
            _file_service.save_file(
                depth_viz_bytes,
                "png",
                depth_viz_path.replace('.png', '')  # save_file adds extension
            )
            output["metadata"]["depth_visualization_path"] = depth_viz_path
            logger.info(f"Saved depth visualization to: {depth_viz_path}")
        except Exception as e:
            logger.warning(f"Failed to save depth visualization: {e}")

    return output


def _step1_segmentation_and_obb(image_path: str, detections: list) -> list:
    """Step 1: Generate segmentation masks and fit oriented bounding boxes.

    Takes existing bounding box detections and performs:
    - Segmentation using SAM to get pixel-level masks
    - OBB fitting on masks to create parallelogram representations

    Args:
        image_path: Path to input image (e.g., "Sites/SITE001/images/IMG_001.JPG")
        detections: List of detection objects with bbox and confidence
            Input Example: [
                {"id": 1, "bbox": [100, 100, 200, 400], "confidence": 0.95, "class_name": "panel antenna"}
            ]

    Returns:
        List of detection dictionaries enriched with OBB
        Output Example: [
            {
                "id": 1,
                "bbox": [100, 100, 200, 400],
                "obb": [[100, 100], [200, 100], [200, 400], [100, 400]],
                "confidence": 0.95,
                "class_name": "panel antenna"
            }
        ]
    """
    logger.info(f"Step 1: Segmentation and OBB fitting for {len(detections)} detections")
    logger.info(f"Detections before Step1: {json.dumps(detections, indent=2)}")

    # Get segmentation service
    try:
        segmentation_service = get_segmentation_service()
        logger.info("Segmentation service initialized successfully")
    except Exception as e:
        logger.error(f"Could not initialize segmentation service: {e}. Using bbox as OBB.")
        # Fallback: use bbox as OBB
        for det in detections:
            bbox = det["bbox"]
            det["obb"] = [
                [bbox[0], bbox[1]],
                [bbox[2], bbox[1]],
                [bbox[2], bbox[3]],
                [bbox[0], bbox[3]]
            ]
        return detections

    # Process each detection
    for det in detections:
        bbox = det["bbox"]

        try:
            # Get segmentation mask from SAM
            logger.debug(f"Detection {det['id']}: Requesting segmentation mask")
            mask = segmentation_service.segment_region(image_path, bbox)

            if mask is None:
                logger.warning(
                    f"Segmentation failed for detection {det['id']}. "
                    f"Using bounding box as fallback."
                )
                det["obb"] = [
                    [bbox[0], bbox[1]],
                    [bbox[2], bbox[1]],
                    [bbox[2], bbox[3]],
                    [bbox[0], bbox[3]]
                ]
                continue

            # Fit OBB to mask
            obb = _fit_obb_to_mask(mask)
            logger.debug(f"[STEP1-OBB] Detection {det['id']}: OBB fit result: {obb is not None}")

            if obb is None:
                logger.warning(
                    f"Could not fit OBB for detection {det['id']}. "
                    f"Using bounding box as fallback."
                )
                det["obb"] = [
                    [bbox[0], bbox[1]],
                    [bbox[2], bbox[1]],
                    [bbox[2], bbox[3]],
                    [bbox[0], bbox[3]]
                ]
            else:
                # Convert numpy array to list of [x, y] points
                det["obb"] = obb.tolist()
                logger.debug(
                    f"OBB fitted for detection {det['id']} "
                    f"from mask with {int(np.sum(mask))} pixels"
                )

            # Store mask for downstream processing (OBB fitting, visualization)
            det["mask"] = mask
            logger.debug(
                f"Detection {det['id']}: Mask area ratio: "
                f"{float(np.sum(mask) / (mask.shape[0] * mask.shape[1])):.4f}"
            )

            logger.debug(f"Detection {det['id']}: OBB fitted successfully")

        except Exception as e:
            logger.error(
                f"Segmentation failed for detection {det['id']}: {e}. "
                f"Falling back to bounding box.",
                exc_info=True
            )
            # Fallback to bbox
            det["obb"] = [
                [bbox[0], bbox[1]],
                [bbox[2], bbox[1]],
                [bbox[2], bbox[3]],
                [bbox[0], bbox[3]]
            ]

    logger.info(f"Segmentation complete for {len(detections)} detections")
    return detections


def _fit_obb_to_mask(mask: np.ndarray) -> Optional[np.ndarray]:
    """Fit a parallelogram (4-sided polygon with opposite sides parallel) to a binary mask.

    Uses the approach from reference code: fits a parallelogram by ensuring
    diagonals bisect each other, which is more accurate for antennas viewed
    at oblique angles compared to standard minAreaRect.

    Args:
        mask: Binary segmentation mask (height x width) with 0/1 values

    Returns:
        Array of 4 corner points [[x1,y1], [x2,y2], [x3,y3], [x4,y4]] or None
    """
    # Convert to uint8 for contour detection
    mask_uint8 = (mask * 255).astype(np.uint8)

    # Find contours
    contours, _ = cv2.findContours(
        mask_uint8,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_SIMPLE
    )

    if len(contours) == 0:
        return None

    # Get the largest contour
    largest_contour = max(contours, key=cv2.contourArea)

    # Get convex hull for better corner detection
    hull = cv2.convexHull(largest_contour)

    # Simplify to get main corners
    epsilon = 0.02 * cv2.arcLength(hull, True)
    approx = cv2.approxPolyDP(hull, epsilon, True)

    # If we have 4 points, use them as starting points
    # Otherwise, find the best 4 points
    if len(approx) == 4:
        points = approx.reshape(4, 2).astype(np.float32)
    else:
        # Find 4 corner points using extreme point method
        hull_points = hull.reshape(-1, 2).astype(np.float32)

        # Top-left: minimum x+y
        tl_idx = np.argmin(hull_points.sum(axis=1))
        tl = hull_points[tl_idx]

        # Bottom-right: maximum x+y
        br_idx = np.argmax(hull_points.sum(axis=1))
        br = hull_points[br_idx]

        # Top-right: maximum x-y
        tr_idx = np.argmax(hull_points[:, 0] - hull_points[:, 1])
        tr = hull_points[tr_idx]

        # Bottom-left: minimum x-y
        bl_idx = np.argmin(hull_points[:, 0] - hull_points[:, 1])
        bl = hull_points[bl_idx]

        points = np.array([tl, tr, br, bl], dtype=np.float32)

    # Calculate current center
    center = points.mean(axis=0)

    # Sort points by angle from center to get proper order
    angles = np.arctan2(points[:, 1] - center[1],
                        points[:, 0] - center[0])
    sorted_indices = np.argsort(angles)
    original_points = points[sorted_indices].astype(np.float32)

    # Fit parallelogram:
    # In a parallelogram: diagonals bisect each other (p0+p2)/2 = (p1+p3)/2
    # Minimize: sum of squared distances from original points

    p0, p1, p2, p3 = original_points

    # Current diagonal midpoints
    mid_02 = (p0 + p2) / 2
    mid_13 = (p1 + p3) / 2

    # The common center should be the average of both midpoints
    common_center = (mid_02 + mid_13) / 2

    # Adjust each point to make diagonals intersect at common center
    # This minimizes total squared displacement
    p0_new = p0 + (common_center - mid_02)
    p1_new = p1 + (common_center - mid_13)
    p2_new = p2 + (common_center - mid_02)
    p3_new = p3 + (common_center - mid_13)

    # Create the parallelogram
    parallelogram = np.array([p0_new, p1_new, p2_new, p3_new],
                             dtype=np.int32)

    return parallelogram


def _calculate_physical_dimensions(obb_points, depth_meters, focal_length_px):
    """Calculate physical width and height from OBB and depth.

    Uses the projection formula: physical_size = (pixel_size × distance) / focal_length

    Args:
        obb_points: 4 corner points of parallelogram [[x1,y1], [x2,y2], [x3,y3], [x4,y4]]
        depth_meters: Distance to antenna in meters (median distance)
        focal_length_px: Camera focal length in pixels (from EXIF data)

    Returns:
        dict: {
            "width_in_feet": float,
            "height_in_feet": float,
            "depth_in_feet": float
        }
    """
    # Convert OBB points to numpy array
    points = np.array(obb_points, dtype=np.float32)

    # Calculate OBB width and height in pixels
    # Parallelogram: p0-p1 and p2-p3 are parallel (width sides)
    #                p1-p2 and p3-p0 are parallel (height sides)
    p0, p1, p2, p3 = points

    # Width = average of parallel sides (p0-p1 and p3-p2)
    width_px_1 = np.linalg.norm(p1 - p0)
    width_px_2 = np.linalg.norm(p2 - p3)
    width_px = (width_px_1 + width_px_2) / 2.0

    # Height = average of parallel sides (p1-p2 and p0-p3)
    height_px_1 = np.linalg.norm(p2 - p1)
    height_px_2 = np.linalg.norm(p3 - p0)
    height_px = (height_px_1 + height_px_2) / 2.0

    # Convert pixel dimensions to physical dimensions using projection formula
    # Formula: physical_size_meters = (pixel_size × distance_meters) / focal_length_pixels
    width_meters = (width_px * depth_meters) / focal_length_px
    height_meters = (height_px * depth_meters) / focal_length_px

    # Convert to feet
    width_feet = width_meters * METERS_TO_FEET
    height_feet = height_meters * METERS_TO_FEET
    depth_feet = depth_meters * METERS_TO_FEET

    logger.debug(
        f"Dimension calculation: "
        f"width={width_px:.1f}px → {width_feet:.2f}ft, "
        f"height={height_px:.1f}px → {height_feet:.2f}ft, "
        f"depth={depth_feet:.2f}ft, "
        f"focal_length={focal_length_px:.1f}px"
    )

    return {
        "width_in_feet": round(width_feet, 2),
        "height_in_feet": round(height_feet, 2),
        "depth_in_feet": round(depth_feet, 2)
    }


def _step2_estimate_depth(image_path: str, detections: list) -> tuple:
    """Step 2: Estimate distance and calculate physical dimensions for each detection.

    Returns distance values in feet for consistency with ACL ground truth.
    Calculates physical width and height using depth and camera projection.

    Args:
        image_path: Path to input image
        detections: List with bbox and OBB
            Input Example: [
                {
                    "id": 1,
                    "bbox": [100, 100, 200, 400],
                    "obb": [[100, 100], [200, 100], [200, 400], [100, 400]],
                    "confidence": 0.95
                }
            ]

    Returns:
        Tuple of (enriched_detections, depth_visualization, raw_depth_map):
        - enriched_detections: List with distance and dimensions (all values in feet)
        - depth_visualization: Base64-encoded PNG visualization from Azure ML (or None)
        - raw_depth_map: Raw depth map numpy array (or None) for creating custom visualizations
        Output Example: (
            [
                {
                    "id": 1,
                    "bbox": [100, 100, 200, 400],
                    "obb": [[100, 100], [200, 100], [200, 400], [100, 400]],
                    "confidence": 0.95,
                "distance": {
                    "median_distance": 50.0,  # feet
                    "mean_distance": 50.5,    # feet
                    "min_distance": 48.0,     # feet
                    "max_distance": 52.0,     # feet
                    "std_distance": 1.0,      # feet
                    "reliable": true
                },
                "dimensions": {
                    "width_in_feet": 1.48,
                    "height_in_feet": 6.00,
                    "depth_in_feet": 50.0
                }
            }
        ]
    """
    logger.info(f"Estimating depth and dimensions for {len(detections)} detections")

    # Get depth service
    try:
        depth_service = get_depth_service()
    except Exception as e:
        error_msg = f"Could not initialize depth service: {e}"
        logger.error(error_msg, exc_info=True)
        raise RuntimeError(error_msg) from e

    # Get depth map for entire image (single call)
    depth_visualization = None
    try:
        depth_result = depth_service.estimate_depth(image_path)

        if depth_result is None:
            error_msg = "Depth estimation returned None - depth service failed"
            logger.error(error_msg)
            raise RuntimeError(error_msg)

        # Extract depth map and visualization
        depth_map = depth_result['depth_map']
        depth_visualization = depth_result.get('depth_visualization')

        logger.info(
            f"Depth map obtained. Shape: {depth_map.shape}, "
            f"Range: {depth_map.min():.2f}m - {depth_map.max():.2f}m"
        )

        # Validate depth map has sufficient non-zero values
        non_zero_count = np.count_nonzero(depth_map)
        total_pixels = depth_map.size
        logger.debug(
            f"Depth map stats: {non_zero_count}/{total_pixels} non-zero pixels "
            f"({100 * non_zero_count / total_pixels:.1f}%)"
        )

    except Exception as e:
        error_msg = f"Depth estimation failed: {e}"
        logger.error(error_msg, exc_info=True)
        raise RuntimeError(error_msg) from e

    # Calculate depth statistics for each detection
    for det in detections:
        try:
            # Segmentation mask is required for accurate depth extraction
            if "mask" not in det or not isinstance(det["mask"], np.ndarray):
                error_msg = (
                    f"Detection {det['id']}: No segmentation mask available. "
                    f"Segmentation mask is required for accurate depth measurements."
                )
                logger.error(error_msg)
                raise RuntimeError(error_msg)

            mask = det["mask"]
            logger.debug(
                f"Detection {det['id']}: Using segmentation mask "
                f"with {int(np.sum(mask))} pixels for depth extraction"
            )

            # Extract depth values within the mask
            depth_values = depth_map[mask == 1]

            # Log depth value statistics for validation
            logger.debug(
                f"Detection {det['id']}: Extracted {len(depth_values)} depth values, "
                f"non-zero: {np.count_nonzero(depth_values)}, "
                f"range: [{depth_values.min():.3f}, {depth_values.max():.3f}]"
            )

            if len(depth_values) == 0:
                error_msg = (
                    f"No depth values found for detection {det['id']} - "
                    f"OBB mask extracted no pixels from depth map"
                )
                logger.error(error_msg)
                raise RuntimeError(error_msg)

            # Calculate statistics in meters
            median_m = float(np.median(depth_values))
            mean_m = float(np.mean(depth_values))
            min_m = float(np.min(depth_values))
            max_m = float(np.max(depth_values))
            std_m = float(np.std(depth_values))

            # Convert to feet
            det["distance"] = {
                "median_distance": round(median_m * METERS_TO_FEET, 2),
                "mean_distance": round(mean_m * METERS_TO_FEET, 2),
                "min_distance": round(min_m * METERS_TO_FEET, 2),
                "max_distance": round(max_m * METERS_TO_FEET, 2),
                "std_distance": round(std_m * METERS_TO_FEET, 2),
                "unit": "feet"
            }
            logger.debug(
                f"Detection {det['id']}: Depth median={round(median_m * METERS_TO_FEET, 2)}ft"
            )

            # Calculate physical dimensions (width, height, depth) from OBB and depth
            try:
                focal_length_px = get_focal_length_from_exif(
                    image_path,
                    require_exif=True
                )
                logger.debug(f"Using EXIF focal length: {focal_length_px:.2f}px")
            except ValueError as exif_error:
                logger.error(
                    f"Cannot calculate dimensions for detection {det['id']}: {exif_error}"
                )
                det["dimensions"] = {
                    "error": "Missing camera EXIF data",
                    "message": str(exif_error),
                    "status": "FAILED - Cannot calculate without focal length"
                }
                continue  # Skip dimension calculation for this detection

            # Use median depth for dimension calculation (most representative)
            dimensions = _calculate_physical_dimensions(
                obb_points=det["obb"],
                depth_meters=median_m,
                focal_length_px=focal_length_px  # Use EXIF-extracted focal length
            )
            det["dimensions"] = dimensions

            logger.debug(
                f"Detection {det['id']} dimensions: "
                f"W={dimensions['width_in_feet']:.2f}ft, "
                f"H={dimensions['height_in_feet']:.2f}ft, "
                f"D={dimensions['depth_in_feet']:.2f}ft"
            )

        except Exception as e:
            error_msg = f"Error calculating depth for detection {det['id']}: {e}"
            logger.error(error_msg, exc_info=True)
            raise RuntimeError(error_msg) from e

    logger.info(f"Depth estimation complete for {len(detections)} detections")
    return detections, depth_visualization, depth_map


def _step3_visualize_3d(image_path: str, detections: list, site_id: str) -> dict:
    """Step 3: Generate 3D visualizations and orientation metadata."""
    logger.info(f"Generating 3D visualization for {len(detections)} detections")

    # Extract base filename without extension for unique output naming
    image_basename = os.path.splitext(os.path.basename(image_path))[0]

    # Generate all visualization types
    visualization_paths = {}

    # 1. Oriented Bounding Boxes (parallelograms)
    try:
        oriented_viz = _create_oriented_bbox_visualization(image_path, detections)
        if oriented_viz:
            oriented_filename = f"oriented_boxes_{image_basename}"
            oriented_path = f"Sites/{site_id}/intermediate-image-results/{oriented_filename}.jpg"
            _file_service.save_file(
                oriented_viz,
                "jpg",
                oriented_path.replace('.jpg', '')
            )
            visualization_paths["oriented_boxes"] = oriented_path
            logger.info(f"Saved oriented boxes visualization to: {oriented_path}")
    except Exception as e:
        logger.warning(f"Failed to create oriented bbox visualization: {e}")

    # 2. 3D Perspective Boxes (PRIMARY OUTPUT)
    try:
        boxes_3d_viz = _create_3d_boxes_visualization(image_path, detections)
        if boxes_3d_viz:
            boxes_3d_filename = f"3d_boxes_{image_basename}"
            boxes_3d_path = f"Sites/{site_id}/intermediate-image-results/{boxes_3d_filename}.jpg"
            _file_service.save_file(
                boxes_3d_viz,
                "jpg",
                boxes_3d_path.replace('.jpg', '')
            )
            visualization_paths["3d_boxes"] = boxes_3d_path
            logger.info(f"Saved 3D boxes visualization to: {boxes_3d_path}")
    except Exception as e:
        logger.warning(f"Failed to create 3D boxes visualization: {e}")

    # 3. Detection Boxes (initial detections, optional)
    try:
        detection_viz = _create_detection_boxes_visualization(image_path, detections)
        if detection_viz:
            detection_filename = f"detection_boxes_{image_basename}"
            detection_path = f"Sites/{site_id}/intermediate-image-results/{detection_filename}.jpg"
            _file_service.save_file(
                detection_viz,
                "jpg",
                detection_path.replace('.jpg', '')
            )
            visualization_paths["detection_boxes"] = detection_path
            logger.info(f"Saved detection boxes visualization to: {detection_path}")
    except Exception as e:
        logger.warning(f"Failed to create detection boxes visualization: {e}")

    # Get actual model names
    try:
        detection_model_name, detection_model_version = get_antenna_model_info()
        detection_model = f"{detection_model_name}:{detection_model_version}"
    except Exception:
        detection_model = "unknown"

    result = {
        "status": "success",
        "detections": detections,
        "visualization_path": visualization_paths.get("3d_boxes", ""),  # Primary output
        "visualization_paths": visualization_paths,  # All generated visualizations
        "metadata": {
            "num_antennas": len(detections),
            "model_version": "v1.0",
            "detection_model": detection_model,
            "segmentation_model": "sam",  # SAM (Segment Anything Model) from Azure ML
            "depth_model": "depth-anything-v2-metric",  # Depth Anything V2 from Azure ML
            "max_distance_feet": 120
        }
    }

    logger.info(
        f"3D bounding box generation complete: "
        f"{len(detections)} detections, {len(visualization_paths)} visualizations"
    )
    return result


def _convert_masks_to_metadata(detections: list) -> None:
    """Convert full segmentation masks to compact metadata for response efficiency.

    Replaces numpy mask arrays with lightweight metadata dictionaries containing
    pixel count and area ratio. This significantly reduces response size while
    preserving essential mask information.

    Args:
        detections: List of detection dictionaries with 'mask' keys containing
                   numpy arrays. Modified in-place.
    """
    for det in detections:
        if "mask" in det and isinstance(det["mask"], np.ndarray):
            mask = det["mask"]
            det["mask"] = {
                "has_mask": True,
                "num_pixels": int(np.sum(mask)),
                "area_ratio": float(np.sum(mask) / (mask.shape[0] * mask.shape[1]))
            }


def _create_detection_boxes_visualization(
    image_path: str,
    detections: list
) -> Optional[bytes]:
    """Create visualization of initial detection bounding boxes.

    Shows regular rectangular bounding boxes with ID labels and confidence scores.

    Args:
        image_path: Path to original image
        detections: List of detections with bbox coordinates

    Returns:
        JPEG image bytes showing detection boxes, or None if visualization fails
    """
    try:
        # Load original image
        file_service = create_file_service()
        image_bytes = file_service.get_file(image_path)
        image_array = np.frombuffer(image_bytes, np.uint8)
        image = cv2.imdecode(image_array, cv2.IMREAD_COLOR)

        if image is None:
            logger.error(f"Failed to decode image: {image_path}")
            return None

        # Define color palette (BGR format)
        colors = [
            (255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0),
            (255, 0, 255), (0, 255, 255), (128, 0, 128), (255, 128, 0)
        ]

        # Draw each detection
        for idx, det in enumerate(detections):
            color = colors[idx % len(colors)]

            # Get bbox coordinates
            bbox = det.get('bbox', det.get('box'))
            if bbox is None:
                continue

            x1, y1, x2, y2 = map(int, bbox)

            # Draw rectangle
            cv2.rectangle(image, (x1, y1), (x2, y2), color, 3)

            # Prepare label
            det_id = det.get('id', idx + 1)
            confidence = det.get('confidence', 0.0)
            label = f"#{det_id} {confidence:.1%}"

            # Draw label background
            font = cv2.FONT_HERSHEY_SIMPLEX
            font_scale = 0.8
            thickness = 2
            (text_width, text_height), baseline = cv2.getTextSize(
                label, font, font_scale, thickness
            )

            cv2.rectangle(
                image,
                (x1, y1 - text_height - 10),
                (x1 + text_width + 10, y1),
                color,
                -1
            )

            # Draw label text
            cv2.putText(
                image,
                label,
                (x1 + 5, y1 - 5),
                font,
                font_scale,
                (255, 255, 255),
                thickness
            )

        # Encode as JPEG
        success, buffer = cv2.imencode('.jpg', image, [cv2.IMWRITE_JPEG_QUALITY, 95])
        if not success:
            logger.error("Failed to encode detection boxes visualization")
            return None

        return buffer.tobytes()

    except Exception as e:
        logger.error(f"Error creating detection boxes visualization: {e}", exc_info=True)
        return None


def _create_oriented_bbox_visualization(
    image_path: str,
    detections: list
) -> Optional[bytes]:
    """Create visualization of oriented bounding boxes (parallelograms).

    Shows rotated bounding boxes that match antenna orientation.

    Args:
        image_path: Path to original image
        detections: List of detections with OBB coordinates

    Returns:
        JPEG image bytes showing oriented boxes, or None if visualization fails
    """
    try:
        # Load original image
        file_service = create_file_service()
        image_bytes = file_service.get_file(image_path)
        image_array = np.frombuffer(image_bytes, np.uint8)
        image = cv2.imdecode(image_array, cv2.IMREAD_COLOR)

        if image is None:
            logger.error(f"Failed to decode image: {image_path}")
            return None

        # Define color palette (BGR format)
        colors = [
            (255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0),
            (255, 0, 255), (0, 255, 255), (128, 0, 128), (255, 128, 0)
        ]

        # Draw each oriented box
        for idx, det in enumerate(detections):
            if 'obb' not in det or det['obb'] is None:
                continue

            color = colors[idx % len(colors)]
            obb_points = np.array(det['obb'], dtype=np.int32)

            # Draw parallelogram
            cv2.polylines(image, [obb_points], isClosed=True, color=color, thickness=3)

            # Fill with semi-transparent color
            overlay = image.copy()
            cv2.fillPoly(overlay, [obb_points], color)
            cv2.addWeighted(overlay, 0.15, image, 0.85, 0, image)

            # Add label at center
            det_id = det.get('id', idx + 1)
            center_x = int(obb_points[:, 0].mean())
            center_y = int(obb_points[:, 1].mean())

            label = f"#{det_id}"
            font = cv2.FONT_HERSHEY_SIMPLEX
            font_scale = 1.0
            thickness = 2

            cv2.putText(
                image,
                label,
                (center_x - 20, center_y),
                font,
                font_scale,
                color,
                thickness + 1
            )
            cv2.putText(
                image,
                label,
                (center_x - 20, center_y),
                font,
                font_scale,
                (255, 255, 255),
                thickness
            )

        # Encode as JPEG
        success, buffer = cv2.imencode('.jpg', image, [cv2.IMWRITE_JPEG_QUALITY, 95])
        if not success:
            logger.error("Failed to encode oriented bbox visualization")
            return None

        return buffer.tobytes()

    except Exception as e:
        logger.error(f"Error creating oriented bbox visualization: {e}", exc_info=True)
        return None


def _create_3d_boxes_visualization(
    image_path: str,
    detections: list
) -> Optional[bytes]:
    """Create visualization of 3D perspective bounding boxes.

    PRIMARY OUTPUT: Shows 3D boxes with depth perspective, complete labels with
    ID, distance, and orientation information.

    Args:
        image_path: Path to original image
        detections: List of detections with OBB and depth information

    Returns:
        JPEG image bytes showing 3D boxes, or None if visualization fails
    """
    try:
        # Load original image
        file_service = create_file_service()
        image_bytes = file_service.get_file(image_path)
        image_array = np.frombuffer(image_bytes, np.uint8)
        image = cv2.imdecode(image_array, cv2.IMREAD_COLOR)

        if image is None:
            logger.error(f"Failed to decode image: {image_path}")
            return None

        # Define color palette (BGR format)
        colors = [
            (255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0),
            (255, 0, 255), (0, 255, 255), (128, 0, 128), (255, 128, 0)
        ]

        # Draw each 3D box
        for idx, det in enumerate(detections):
            if 'obb' not in det or det['obb'] is None:
                continue
            if 'distance' not in det:
                continue

            color = colors[idx % len(colors)]
            det_id = det.get('id', idx + 1)
            obb_points = np.array(det['obb'], dtype=np.float32)

            # Get distance information (in feet)
            distance_info = det['distance']
            distance_feet = distance_info.get('median_distance', 10.0)

            # Convert feet to meters for depth calculations
            distance_meters = distance_feet / METERS_TO_FEET

            # Calculate depth factor (normalize to 0-1 range)
            # Typical antenna distance range: 2m (min) to 40m (max)
            # Closer objects (2-10m) have larger offset, farther (10-40m) have smaller
            depth_normalized = min(max((distance_meters - 2) / 38, 0), 1)
            depth_factor = 1.0 - depth_normalized

            # Calculate offset for 3D effect based on depth
            bbox_width = np.max(obb_points[:, 0]) - np.min(obb_points[:, 0])
            bbox_height = np.max(obb_points[:, 1]) - np.min(obb_points[:, 1])

            # Scale offset by depth (closer = bigger offset)
            offset_x = int(bbox_width * 0.15 * depth_factor)
            offset_y = int(bbox_height * 0.15 * depth_factor)

            # Ensure minimum offset for visibility
            offset_x = max(10, min(offset_x, 40))
            offset_y = max(10, min(offset_y, 40))

            # Create back face by offsetting OBB points
            back_points = obb_points.copy()
            back_points[:, 0] += offset_x
            back_points[:, 1] -= offset_y

            # Draw connecting lines from front to back
            for i in range(len(obb_points)):
                pt1 = tuple(obb_points[i].astype(int))
                pt2 = tuple(back_points[i].astype(int))
                cv2.line(image, pt1, pt2, color, 2)

            # Draw back face
            back_pts = back_points.astype(np.int32)
            cv2.polylines(image, [back_pts], isClosed=True, color=color, thickness=2)

            # Draw front face (thicker to emphasize)
            front_pts = obb_points.astype(np.int32)
            cv2.polylines(image, [front_pts], isClosed=True, color=color, thickness=3)

            # Fill faces with semi-transparent color for 3D effect
            overlay = image.copy()

            # Fill back face (darker)
            back_color = tuple(int(c * 0.5) for c in color)
            cv2.fillPoly(overlay, [back_pts], back_color)

            # Fill all 4 connecting side faces (don't assume point ordering)
            # Create each face by connecting consecutive points from front to back
            for i in range(len(obb_points)):
                next_i = (i + 1) % len(obb_points)

                # Create quadrilateral face connecting front edge to back edge
                side_face = np.array([
                    obb_points[i],
                    obb_points[next_i],
                    back_points[next_i],
                    back_points[i]
                ], dtype=np.int32)

                # Vary shade for visual depth (opposite sides get same shade)
                if i % 2 == 0:
                    face_color = tuple(int(c * 0.7) for c in color)
                else:
                    face_color = tuple(int(c * 0.85) for c in color)

                cv2.fillPoly(overlay, [side_face], face_color)

            # Apply transparency
            alpha = 0.25
            cv2.addWeighted(overlay, alpha, image, 1 - alpha, 0, image)

            # Draw label with ID and distance
            center_x = int(obb_points[:, 0].mean())
            center_y = int(obb_points[:, 1].mean())

            # Build label text
            label = f"#{det_id}: {distance_meters:.1f}m"

            # Add dimensions if available
            if 'dimensions' in det:
                dims = det['dimensions']
                width_ft = dims.get('width_in_feet', 0)
                height_ft = dims.get('height_in_feet', 0)
                label += f" | {width_ft:.1f}'x{height_ft:.1f}'"

            # Calculate text size
            font = cv2.FONT_HERSHEY_SIMPLEX
            font_scale = 0.7
            thickness = 2
            (text_width, text_height), _ = cv2.getTextSize(
                label, font, font_scale, thickness
            )

            # Draw background rectangle
            padding = 5
            bg_x1 = center_x - text_width // 2 - padding
            bg_y1 = center_y - text_height - padding
            bg_x2 = center_x + text_width // 2 + padding
            bg_y2 = center_y + padding

            cv2.rectangle(image, (bg_x1, bg_y1), (bg_x2, bg_y2), (0, 0, 0), -1)
            cv2.rectangle(image, (bg_x1, bg_y1), (bg_x2, bg_y2), color, 2)

            # Draw text
            text_x = center_x - text_width // 2
            text_y = center_y
            cv2.putText(
                image, label, (text_x, text_y), font,
                font_scale, color, thickness, cv2.LINE_AA
            )

        # Encode as JPEG
        success, buffer = cv2.imencode('.jpg', image, [cv2.IMWRITE_JPEG_QUALITY, 95])
        if not success:
            logger.error("Failed to encode 3D boxes visualization")
            return None

        return buffer.tobytes()

    except Exception as e:
        logger.error(f"Error creating 3D boxes visualization: {e}", exc_info=True)
        return None


def _create_segmentation_visualization(
    image_path: str,
    detections: list
) -> Optional[bytes]:
    """Create visualization of segmentation masks overlaid on original image.

    Args:
        image_path: Path to original image
        detections: List of detections with masks

    Returns:
        PNG image bytes showing segmentation masks, or None if visualization fails
    """
    try:
        # Load original image
        file_service = create_file_service()
        image_bytes = file_service.get_file(image_path)
        image_array = np.frombuffer(image_bytes, np.uint8)
        image = cv2.imdecode(image_array, cv2.IMREAD_COLOR)

        if image is None:
            logger.error(f"Failed to decode image: {image_path}")
            return None

        # Create overlay image
        overlay = image.copy()

        # Define color palette for masks (BGR format)
        colors = [
            (255, 0, 0),      # Blue
            (0, 255, 0),      # Green
            (0, 0, 255),      # Red
            (255, 255, 0),    # Cyan
            (255, 0, 255),    # Magenta
            (0, 255, 255),    # Yellow
            (128, 0, 128),    # Purple
            (255, 128, 0),    # Orange
        ]

        # Draw each mask with different color
        for idx, det in enumerate(detections):
            if 'mask' not in det:
                continue

            mask = np.array(det['mask'], dtype=np.uint8)

            # Ensure mask is 2D
            if len(mask.shape) > 2:
                mask = mask[:, :, 0]

            # Resize mask to match image dimensions if needed
            if mask.shape[:2] != image.shape[:2]:
                mask = cv2.resize(mask, (image.shape[1], image.shape[0]), interpolation=cv2.INTER_NEAREST)

            # Get color for this detection
            color = colors[idx % len(colors)]

            # Create colored mask
            colored_mask = np.zeros_like(image)
            colored_mask[mask > 0] = color

            # Blend with overlay
            overlay = cv2.addWeighted(overlay, 1.0, colored_mask, 0.4, 0)

            # Draw contours for better visibility
            contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            cv2.drawContours(overlay, contours, -1, color, 2)

            # Add detection ID text
            if 'id' in det:
                # Find centroid of mask
                M = cv2.moments(mask)
                if M["m00"] != 0:
                    cx = int(M["m10"] / M["m00"])
                    cy = int(M["m01"] / M["m00"])
                    cv2.putText(
                        overlay,
                        f"ID: {det['id']}",
                        (cx - 30, cy),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.6,
                        (255, 255, 255),
                        2
                    )

        # Encode as PNG
        success, buffer = cv2.imencode('.png', overlay)
        if not success:
            logger.error("Failed to encode segmentation visualization")
            return None

        return buffer.tobytes()

    except Exception as e:
        logger.error(f"Error creating segmentation visualization: {e}", exc_info=True)
        return None


def _create_raw_depth_visualization(depth_map: np.ndarray) -> Optional[bytes]:
    """Create visualization of raw depth map as heatmap.

    Args:
        depth_map: Depth map array (height x width) in meters

    Returns:
        PNG image bytes showing depth heatmap, or None if visualization fails
    """
    try:
        # Normalize depth map to 0-255 range
        depth_normalized = ((depth_map - depth_map.min()) / (depth_map.max() - depth_map.min()) * 255).astype(np.uint8)

        # Apply colormap (TURBO is good for depth visualization)
        depth_colored = cv2.applyColorMap(depth_normalized, cv2.COLORMAP_TURBO)

        # Add color bar legend
        height, width = depth_colored.shape[:2]
        legend_width = 60
        legend = np.zeros((height, legend_width, 3), dtype=np.uint8)

        # Create gradient for legend
        for i in range(height):
            color_value = int(255 * (1 - i / height))
            legend[i, :, :] = cv2.applyColorMap(np.array([[color_value]], dtype=np.uint8), cv2.COLORMAP_TURBO)[0, 0]

        # Concatenate image and legend
        output = np.hstack([depth_colored, legend])

        # Add text labels
        font = cv2.FONT_HERSHEY_SIMPLEX
        font_scale = 0.5
        font_thickness = 1
        text_color = (255, 255, 255)

        # Max depth at top
        cv2.putText(
            output,
            f"{depth_map.max():.1f}m",
            (width + 5, 20),
            font,
            font_scale,
            text_color,
            font_thickness
        )

        # Min depth at bottom
        cv2.putText(
            output,
            f"{depth_map.min():.1f}m",
            (width + 5, height - 10),
            font,
            font_scale,
            text_color,
            font_thickness
        )

        # Encode as PNG
        success, buffer = cv2.imencode('.png', output)
        if not success:
            logger.error("Failed to encode raw depth visualization")
            return None

        return buffer.tobytes()

    except Exception as e:
        logger.error(f"Error creating raw depth visualization: {e}", exc_info=True)
        return None
