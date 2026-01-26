# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Camera EXIF metadata extraction utilities.

Extracts camera parameters from image EXIF data for accurate physical
dimension calculations from pixel measurements.
"""

import logging
from pathlib import Path
from typing import Optional, Dict, Any
from io import BytesIO

import exifread
from PIL import Image

from mcp_app.services.file_service import create_file_service

logger = logging.getLogger(__name__)

# Known DJI camera sensor specifications
# Reference: https://www.dji.com/support
DJI_CAMERA_SPECS = {
    "FC6310S": {  # Phantom 4 Pro
        "sensor_width_mm": 13.2,  # 1 inch sensor
        "sensor_height_mm": 8.8,
        "description": "DJI Phantom 4 Pro"
    },
    "FC6520": {  # Phantom 4 Pro V2.0
        "sensor_width_mm": 13.2,
        "sensor_height_mm": 8.8,
        "description": "DJI Phantom 4 Pro V2.0"
    },
    "FC3411": {  # Mavic Air 2
        "sensor_width_mm": 6.3,  # 1/2 inch sensor
        "sensor_height_mm": 4.7,
        "description": "DJI Mavic Air 2"
    },
    "FC3582": {  # Mavic 3
        "sensor_width_mm": 17.3,  # 4/3 inch sensor
        "sensor_height_mm": 13.0,
        "description": "DJI Mavic 3"
    },
    "FC7303": {  # Mavic 2 Pro
        "sensor_width_mm": 13.2,  # 1 inch sensor
        "sensor_height_mm": 8.8,
        "description": "DJI Mavic 2 Pro"
    },
    "M3E": {  # Mavic 3 Enterprise
        "sensor_width_mm": 18.44,  # Calculated from 35mm equiv (24mm)
        "sensor_height_mm": 13.81,  # Proportional to sensor width
        "description": "DJI Mavic 3 Enterprise"
    },
    "M4E": {  # Mavic 4 Enterprise
        "sensor_width_mm": 18.44,  # Calculated from 35mm equiv (24mm)
        "sensor_height_mm": 13.81,  # Proportional to sensor width
        "description": "DJI Mavic 4 Enterprise"
    },
}

# Known Hasselblad camera sensor specifications
# Used in DJI Mavic 3 series (manufactured by Hasselblad for DJI)
HASSELBLAD_CAMERA_SPECS = {
    "L2D-20c": {  # Mavic 3 / Mavic 3 Cine
        "sensor_width_mm": 17.3,  # 4/3 inch sensor (17.3 x 13.0mm)
        "sensor_height_mm": 13.0,
        "description": "Hasselblad L2D-20c (DJI Mavic 3)"
    },
}


def _parse_exif_fraction(value) -> float:
    """Parse EXIF fraction value (e.g., '44/5') to float.

    Args:
        value: EXIF tag value (can be fraction string, IfdTag, or numeric)

    Returns:
        Float value

    Raises:
        ValueError: If value cannot be parsed
    """
    if isinstance(value, (int, float)):
        return float(value)

    # Handle IfdTag objects from exifread
    value_str = str(value)

    # Handle fraction format "numerator/denominator"
    if '/' in value_str:
        parts = value_str.split('/')
        if len(parts) == 2:
            try:
                return float(parts[0]) / float(parts[1])
            except (ValueError, ZeroDivisionError) as e:
                raise ValueError(f"Cannot parse fraction '{value_str}': {e}") from e

    # Try direct float conversion
    try:
        return float(value_str)
    except ValueError as e:
        raise ValueError(f"Cannot parse value '{value_str}' as float: {e}") from e


def extract_camera_parameters(image_path: str) -> Optional[Dict[str, Any]]:
    """Extract camera parameters from image EXIF metadata.

    Calculates focal length in pixels using EXIF data and known sensor specifications.

    Args:
        image_path: Path to image file (supports blob storage paths)

    Returns:
        Dictionary with camera parameters:
        {
            "focal_length_mm": float,          # Physical focal length
            "focal_length_px": float,          # Focal length in pixels (for dimension calculation)
            "sensor_width_mm": float,          # Sensor width
            "sensor_height_mm": float,         # Sensor height
            "image_width_px": int,             # Image width in pixels
            "image_height_px": int,            # Image height in pixels
            "camera_make": str,                # Camera manufacturer
            "camera_model": str,               # Camera model
            "description": str                 # Human-readable description
        }
        Returns None if EXIF data cannot be extracted or is incomplete.

    Example:
        >>> params = extract_camera_parameters("path/to/DJI_0375.JPG")
        >>> if params:
        ...     print(f"Focal length: {params['focal_length_px']:.2f} pixels")
        ...     # Use params['focal_length_px'] for dimension calculations
    """
    try:
        # Load image from blob storage or local filesystem
        file_service = create_file_service()
        image_bytes = file_service.get_file(image_path)
        image_bytes_io = BytesIO(image_bytes)

        # Extract EXIF tags
        tags = exifread.process_file(image_bytes_io, details=False)

        # Extract required EXIF fields
        camera_make = str(tags.get('Image Make', '')).strip()
        camera_model = str(tags.get('Image Model', '')).strip()

        if not camera_make or not camera_model:
            logger.warning(f"Missing camera make/model in EXIF for {image_path}")
            return None

        # Get focal length in mm
        focal_length_tag = tags.get('EXIF FocalLength')
        if not focal_length_tag:
            logger.warning(f"Missing EXIF FocalLength for {image_path}")
            return None

        focal_length_mm = _parse_exif_fraction(focal_length_tag)

        # Get image dimensions
        width_tag = tags.get('EXIF ExifImageWidth')
        height_tag = tags.get('EXIF ExifImageLength')

        if not width_tag or not height_tag:
            # Fallback to PIL for dimensions
            image_bytes_io.seek(0)
            pil_image = Image.open(image_bytes_io)
            image_width_px = pil_image.width
            image_height_px = pil_image.height
            logger.debug(f"Using PIL for image dimensions: {image_width_px}x{image_height_px}")
        else:
            image_width_px = int(str(width_tag))
            image_height_px = int(str(height_tag))

        # Get sensor dimensions from known specs
        sensor_width_mm = None
        sensor_height_mm = None
        description = f"{camera_make} {camera_model}"

        if camera_make.upper() == "DJI" and camera_model in DJI_CAMERA_SPECS:
            specs = DJI_CAMERA_SPECS[camera_model]
            sensor_width_mm = specs["sensor_width_mm"]
            sensor_height_mm = specs["sensor_height_mm"]
            description = specs["description"]
            logger.info(f"Using known sensor specs for {description}")
        elif camera_model in HASSELBLAD_CAMERA_SPECS:
            specs = HASSELBLAD_CAMERA_SPECS[camera_model]
            sensor_width_mm = specs["sensor_width_mm"]
            sensor_height_mm = specs["sensor_height_mm"]
            description = specs["description"]
            logger.info(f"Using known sensor specs for {description}")
        else:
            # Fallback: Extract sensor dimensions from EXIF FocalPlane fields for non-DJI cameras
            # FocalPlaneXResolution: Pixels per unit on image sensor (horizontal)
            # FocalPlaneYResolution: Pixels per unit on image sensor (vertical)
            # FocalPlaneResolutionUnit: Unit of measurement (EXIF spec: 2=inches, 3=cm, 4=mm, 5=μm)
            focal_plane_x_res_tag = tags.get('EXIF FocalPlaneXResolution')
            focal_plane_y_res_tag = tags.get('EXIF FocalPlaneYResolution')
            focal_plane_unit_tag = tags.get('EXIF FocalPlaneResolutionUnit')

            if focal_plane_x_res_tag and focal_plane_unit_tag:
                try:
                    # Parse resolution values from EXIF tags
                    focal_plane_x_res = _parse_exif_fraction(focal_plane_x_res_tag)
                    if focal_plane_y_res_tag:
                        focal_plane_y_res = _parse_exif_fraction(focal_plane_y_res_tag)
                    else:
                        focal_plane_y_res = focal_plane_x_res

                    # Convert EXIF resolution unit to millimeters (camera internal units)
                    # Note: mm used for camera calculations; output dimensions converted to feet later
                    unit = int(str(focal_plane_unit_tag))
                    unit_to_mm = {
                        2: 25.4,      # EXIF unit 2: inches → mm
                        3: 10.0,      # EXIF unit 3: cm → mm
                        4: 1.0,       # EXIF unit 4: mm → mm
                        5: 0.001      # EXIF unit 5: μm → mm
                    }

                    if unit in unit_to_mm:
                        # Calculate sensor dimensions
                        # Formula: sensor_size_mm = (image_size_px / focal_plane_res) * unit_in_mm
                        sensor_width_mm = (image_width_px / focal_plane_x_res) * unit_to_mm[unit]
                        sensor_height_mm = (image_height_px / focal_plane_y_res) * unit_to_mm[unit]

                        logger.info(
                            f"Calculated sensor dimensions from EXIF FocalPlane fields: "
                            f"{sensor_width_mm:.2f}mm x {sensor_height_mm:.2f}mm "
                            f"(FocalPlaneXRes={focal_plane_x_res:.2f}, Unit={unit})"
                        )
                    else:
                        logger.warning(f"Unknown FocalPlaneResolutionUnit: {unit}")
                        return None

                except (ValueError, ZeroDivisionError) as e:
                    logger.warning(f"Error parsing FocalPlane fields: {e}")
                    return None
            else:
                logger.warning(
                    f"Unknown camera model: {camera_make} {camera_model}. "
                    f"No FocalPlane fields in EXIF. Cannot calculate focal length in pixels."
                )
                return None

        # Calculate focal length in pixels
        # Formula: focal_length_px = (focal_length_mm / sensor_width_mm) * image_width_px
        focal_length_px = (focal_length_mm / sensor_width_mm) * image_width_px

        result = {
            "focal_length_mm": focal_length_mm,
            "focal_length_px": focal_length_px,
            "sensor_width_mm": sensor_width_mm,
            "sensor_height_mm": sensor_height_mm,
            "image_width_px": image_width_px,
            "image_height_px": image_height_px,
            "camera_make": camera_make,
            "camera_model": camera_model,
            "description": description
        }

        logger.info(
            f"Extracted camera parameters from {Path(image_path).name}: "
            f"{description}, focal_length={focal_length_px:.2f}px "
            f"(from {focal_length_mm}mm, {image_width_px}x{image_height_px})"
        )

        return result

    except FileNotFoundError:
        logger.error(f"Image file not found: {image_path}")
        return None
    except Exception as e:
        logger.error(f"Error extracting EXIF from {image_path}: {e}", exc_info=True)
        return None


def get_focal_length_from_exif(
    image_path: str,
    require_exif: bool = True
) -> Optional[float]:
    """Get focal length in pixels from image EXIF.

    Convenience function that returns just the focal length value.
    DOES NOT use fallback defaults - fails if EXIF extraction fails.

    Args:
        image_path: Path to image file
        require_exif: If True (default), returns None if EXIF extraction fails.
            This ensures no assumptions are made about camera parameters.

    Returns:
        Focal length in pixels, or None if EXIF extraction fails

    Raises:
        ValueError: If require_exif=True and EXIF extraction fails

    Example:
        >>> focal_length = get_focal_length_from_exif("DJI_0375.JPG")
        >>> if focal_length is None:
        ...     raise ValueError("Cannot calculate dimensions without camera data")
        >>> dimensions = calculate_dimensions(obb, depth, focal_length)
    """
    params = extract_camera_parameters(image_path)

    if params and params.get("focal_length_px"):
        focal_length_px = params["focal_length_px"]
        logger.info(
            f"Extracted focal length from EXIF: {focal_length_px:.2f}px "
            f"({params['description']})"
        )
        return focal_length_px

    error_msg = (
        f"Could not extract focal length from EXIF for {image_path}. "
        f"Cannot calculate accurate dimensions without camera parameters. "
        f"Ensure image has valid EXIF data with FocalLength tag."
    )

    if require_exif:
        logger.error(error_msg)
        raise ValueError(error_msg)

    logger.warning(error_msg)
    return None
