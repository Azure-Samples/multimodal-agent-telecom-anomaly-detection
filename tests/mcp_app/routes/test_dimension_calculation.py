# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Unit tests for physical dimension calculation in bbox_3d_tool.py."""

import numpy as np
import pytest

try:
    from mcp_app.routes.bbox_3d_tool import _calculate_physical_dimensions
    BBOX_TOOL_AVAILABLE = True
except (ImportError, OSError):
    # cv2 unavailable in CI (missing libGL.so.1)
    BBOX_TOOL_AVAILABLE = False
    _calculate_physical_dimensions = None

pytestmark = pytest.mark.skipif(
    not BBOX_TOOL_AVAILABLE,
    reason="cv2 unavailable in CI (missing libGL.so.1)"
)


class TestPhysicalDimensionCalculation:
    """Test suite for calculating physical dimensions from OBB and depth."""

    def test_calculate_dimensions_square_antenna(self):
        """Test dimension calculation for a square antenna at known distance."""
        # Square antenna: 100x100 pixels
        obb = [[0, 0], [100, 0], [100, 100], [0, 100]]
        depth_meters = 10.0  # 10 meters away
        focal_length = 3500.0  # pixels

        result = _calculate_physical_dimensions(obb, depth_meters, focal_length)

        # Expected physical size: (100px * 10m) / 3500px = 0.286m = 0.938 feet
        expected_meters = 0.286
        expected_feet = expected_meters * 3.28084

        assert "width_in_feet" in result
        assert "height_in_feet" in result
        assert "depth_in_feet" in result
        assert "width_meters" not in result
        assert "height_meters" not in result

        # Check values (with tolerance for rounding)
        assert abs(result["width_in_feet"] - expected_feet) < 0.05
        assert abs(result["height_in_feet"] - expected_feet) < 0.05
        assert result["depth_in_feet"] == round(10.0 * 3.28084, 2)

    def test_calculate_dimensions_rectangular_antenna(self):
        """Test dimension calculation for a rectangular antenna."""
        # Rectangular antenna: 50px wide x 200px tall
        obb = [[0, 0], [50, 0], [50, 200], [0, 200]]
        depth_meters = 15.0  # 15 meters away
        focal_length = 3500.0

        result = _calculate_physical_dimensions(obb, depth_meters, focal_length)

        # Expected: (50 * 15) / 3500 = 0.214m = 0.70 feet width
        #          (200 * 15) / 3500 = 0.857m = 2.81 feet height
        expected_width_ft = 0.214 * 3.28084
        expected_height_ft = 0.857 * 3.28084

        assert abs(result["width_in_feet"] - expected_width_ft) < 0.05
        assert abs(result["height_in_feet"] - expected_height_ft) < 0.05

    def test_calculate_dimensions_rotated_parallelogram(self):
        """Test dimension calculation for a rotated parallelogram (antenna at angle)."""
        # Rotated parallelogram (antenna viewed at oblique angle)
        obb = [[10, 20], [110, 30], [120, 230], [20, 220]]
        depth_meters = 20.0
        focal_length = 3500.0

        result = _calculate_physical_dimensions(obb, depth_meters, focal_length)

        # Should calculate dimensions from parallel sides
        # Width: average of |p1-p0| and |p2-p3|
        # Height: average of |p2-p1| and |p3-p0|
        points = np.array(obb)
        width_px = (np.linalg.norm(points[1] - points[0]) + np.linalg.norm(points[2] - points[3])) / 2
        height_px = (np.linalg.norm(points[2] - points[1]) + np.linalg.norm(points[3] - points[0])) / 2

        expected_width_m = (width_px * 20.0) / 3500.0
        expected_height_m = (height_px * 20.0) / 3500.0
        expected_width_ft = expected_width_m * 3.28084
        expected_height_ft = expected_height_m * 3.28084

        assert abs(result["width_in_feet"] - expected_width_ft) < 0.05
        assert abs(result["height_in_feet"] - expected_height_ft) < 0.05

    def test_calculate_dimensions_requires_focal_length(self):
        """Test that focal length is required - no defaults."""
        obb = [[0, 0], [100, 0], [100, 100], [0, 100]]
        depth_meters = 10.0

        # With strict mode, None focal length should cause error
        with pytest.raises(TypeError):
            _calculate_physical_dimensions(obb, depth_meters, focal_length_px=None)

    def test_calculate_dimensions_close_antenna(self):
        """Test dimension calculation for antenna very close to camera."""
        obb = [[0, 0], [200, 0], [200, 400], [0, 400]]
        depth_meters = 2.0  # Very close - 2 meters
        focal_length = 3500.0

        result = _calculate_physical_dimensions(obb, depth_meters, focal_length)

        # At 2m, objects appear larger
        # (200 * 2) / 3500 = 0.114m = 0.374 feet
        expected_width_ft = 0.114 * 3.28084

        assert abs(result["width_in_feet"] - expected_width_ft) < 0.05
        assert result["depth_in_feet"] == round(2.0 * 3.28084, 2)

    def test_calculate_dimensions_far_antenna(self):
        """Test dimension calculation for antenna far from camera."""
        obb = [[0, 0], [50, 0], [50, 100], [0, 100]]
        depth_meters = 50.0  # Far away - 50 meters
        focal_length = 3500.0

        result = _calculate_physical_dimensions(obb, depth_meters, focal_length)

        # At 50m, objects appear smaller but physical size scales with distance
        # (50 * 50) / 3500 = 0.714m = 2.34 feet
        expected_width_ft = 0.714 * 3.28084

        assert abs(result["width_in_feet"] - expected_width_ft) < 0.05
        assert result["depth_in_feet"] == round(50.0 * 3.28084, 2)

    def test_meters_to_feet_conversion(self):
        """Test that meters to feet conversion is correct."""
        obb = [[0, 0], [350, 0], [350, 700], [0, 700]]
        depth_meters = 10.0
        focal_length = 3500.0

        result = _calculate_physical_dimensions(obb, depth_meters, focal_length)

        # Width: (350 * 10) / 3500 = 1.0m = 3.28084 feet
        # Height: (700 * 10) / 3500 = 2.0m = 6.56168 feet
        expected_width_feet = 1.0 * 3.28084
        expected_height_feet = 2.0 * 3.28084
        expected_depth_feet = 10.0 * 3.28084

        assert abs(result["width_in_feet"] - expected_width_feet) < 0.01
        assert abs(result["height_in_feet"] - expected_height_feet) < 0.01
        assert abs(result["depth_in_feet"] - expected_depth_feet) < 0.01

    def test_typical_antenna_dimensions(self):
        """Test dimension calculation for typical panel antenna size."""
        # Typical panel antenna: ~0.5m wide x 2m tall
        # At 20m distance with 3500px focal length:
        # width_px = (0.5 * 3500) / 20 = 87.5px
        # height_px = (2.0 * 3500) / 20 = 350px
        obb = [[0, 0], [88, 0], [88, 350], [0, 350]]
        depth_meters = 20.0
        focal_length = 3500.0

        result = _calculate_physical_dimensions(obb, depth_meters, focal_length)

        # Should get back approximately the original dimensions
        # ~0.5m = 1.64 feet, ~2.0m = 6.56 feet
        assert 1.5 < result["width_in_feet"] < 1.8   # ~1.64 feet
        assert 6.2 < result["height_in_feet"] < 6.9  # ~6.56 feet
