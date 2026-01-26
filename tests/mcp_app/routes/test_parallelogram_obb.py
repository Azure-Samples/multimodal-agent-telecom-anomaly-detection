# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Unit tests for parallelogram OBB fitting in bbox_3d_tool.py."""

import numpy as np
import pytest

try:
    import cv2
    CV2_AVAILABLE = True
except (ImportError, OSError):
    # cv2 unavailable in CI (missing libGL.so.1)
    CV2_AVAILABLE = False
    cv2 = None

try:
    from mcp_app.routes.bbox_3d_tool import _fit_obb_to_mask
    BBOX_TOOL_AVAILABLE = True
except (ImportError, OSError):
    BBOX_TOOL_AVAILABLE = False
    _fit_obb_to_mask = None

pytestmark = pytest.mark.skipif(
    not (CV2_AVAILABLE and BBOX_TOOL_AVAILABLE),
    reason="cv2 unavailable in CI (missing libGL.so.1)"
)


class TestParallelogramOBBFitting:
    """Test suite for parallelogram-based OBB fitting."""

    def test_fit_obb_simple_rectangle(self):
        """Test OBB fitting on a simple axis-aligned rectangle."""
        # Create a 100x100 mask with a 40x60 white rectangle
        mask = np.zeros((100, 100), dtype=np.uint8)
        mask[20:80, 30:70] = 1  # 60 height x 40 width rectangle

        obb = _fit_obb_to_mask(mask)

        assert obb is not None
        assert obb.shape == (4, 2)
        assert obb.dtype == np.int32

        # Check all points are within image bounds
        assert np.all(obb[:, 0] >= 0) and np.all(obb[:, 0] < 100)
        assert np.all(obb[:, 1] >= 0) and np.all(obb[:, 1] < 100)

    def test_fit_obb_rotated_rectangle(self):
        """Test OBB fitting on a rotated rectangle."""
        # Create a rotated rectangle mask
        mask = np.zeros((200, 200), dtype=np.uint8)
        center = (100, 100)
        size = (80, 40)
        angle = 30  # degrees

        # Draw rotated rectangle
        rect = (center, size, angle)
        box = cv2.boxPoints(rect)
        box = box.astype(int)  # numpy 2.x compatible
        cv2.fillPoly(mask, [box], 1)

        obb = _fit_obb_to_mask(mask)

        assert obb is not None
        assert obb.shape == (4, 2)

        # Verify parallelogram property: diagonals bisect each other
        # Calculate midpoints of diagonals
        mid_02 = (obb[0] + obb[2]) / 2
        mid_13 = (obb[1] + obb[3]) / 2

        # Midpoints should be very close (within tolerance due to integer rounding)
        np.testing.assert_allclose(mid_02, mid_13, atol=1.0)

    def test_fit_obb_circular_mask(self):
        """Test OBB fitting on a circular mask."""
        # Create a circular mask
        mask = np.zeros((100, 100), dtype=np.uint8)
        cv2.circle(mask, (50, 50), 30, 1, -1)

        obb = _fit_obb_to_mask(mask)

        assert obb is not None
        assert obb.shape == (4, 2)

        # For a circle, OBB should roughly be a square centered on the circle
        center = obb.mean(axis=0)
        np.testing.assert_allclose(center, [50, 50], atol=5.0)

    def test_fit_obb_parallelogram_constraint(self):
        """Test that fitted OBB satisfies parallelogram constraint."""
        # Create an irregular quadrilateral mask
        mask = np.zeros((150, 150), dtype=np.uint8)
        pts = np.array([[30, 30], [100, 40], [110, 100], [40, 90]], dtype=np.int32)
        cv2.fillPoly(mask, [pts], 1)

        obb = _fit_obb_to_mask(mask)

        assert obb is not None

        # Verify parallelogram property: diagonals bisect each other
        mid_02 = (obb[0] + obb[2]) / 2
        mid_13 = (obb[1] + obb[3]) / 2

        # Midpoints should be identical (or very close due to rounding)
        np.testing.assert_allclose(mid_02, mid_13, atol=0.5)

    def test_fit_obb_empty_mask(self):
        """Test OBB fitting returns None for empty mask."""
        mask = np.zeros((100, 100), dtype=np.uint8)

        obb = _fit_obb_to_mask(mask)

        assert obb is None

    def test_fit_obb_small_mask(self):
        """Test OBB fitting on a small mask."""
        # Create a tiny 3x3 mask
        mask = np.zeros((10, 10), dtype=np.uint8)
        mask[4:7, 4:7] = 1

        obb = _fit_obb_to_mask(mask)

        assert obb is not None
        assert obb.shape == (4, 2)

    def test_fit_obb_elongated_shape(self):
        """Test OBB fitting on an elongated shape (antenna-like)."""
        # Create a tall, narrow rectangle (antenna-like)
        mask = np.zeros((200, 100), dtype=np.uint8)
        mask[20:180, 40:60] = 1  # 160 height x 20 width

        obb = _fit_obb_to_mask(mask)

        assert obb is not None
        assert obb.shape == (4, 2)

        # Calculate width and height of OBB
        # Distance between consecutive points
        side1 = np.linalg.norm(obb[1] - obb[0])
        side2 = np.linalg.norm(obb[2] - obb[1])

        # One dimension should be much larger (elongated)
        aspect_ratio = max(side1, side2) / min(side1, side2)
        assert aspect_ratio > 3.0  # Significantly elongated

    def test_fit_obb_complex_contour(self):
        """Test OBB fitting on a complex L-shaped contour."""
        # Create an L-shaped mask
        mask = np.zeros((100, 100), dtype=np.uint8)
        mask[20:80, 20:40] = 1  # Vertical part
        mask[60:80, 20:70] = 1  # Horizontal part

        obb = _fit_obb_to_mask(mask)

        assert obb is not None
        assert obb.shape == (4, 2)

        # Verify parallelogram constraint still holds
        mid_02 = (obb[0] + obb[2]) / 2
        mid_13 = (obb[1] + obb[3]) / 2
        np.testing.assert_allclose(mid_02, mid_13, atol=1.0)

    def test_fit_obb_preserves_orientation(self):
        """Test that OBB preserves orientation of rotated shapes."""
        # Create two rectangles rotated at different angles
        mask1 = np.zeros((200, 200), dtype=np.uint8)
        mask2 = np.zeros((200, 200), dtype=np.uint8)

        # First rectangle at 0 degrees
        rect1 = ((100, 100), (80, 40), 0)
        box1 = cv2.boxPoints(rect1)
        cv2.fillPoly(mask1, [box1.astype(int)], 1)  # numpy 2.x compatible

        # Second rectangle at 45 degrees
        rect2 = ((100, 100), (80, 40), 45)
        box2 = cv2.boxPoints(rect2)
        cv2.fillPoly(mask2, [box2.astype(int)], 1)  # numpy 2.x compatible

        obb1 = _fit_obb_to_mask(mask1)
        obb2 = _fit_obb_to_mask(mask2)

        assert obb1 is not None
        assert obb2 is not None

        # The orientations should be different
        # Calculate angles from center for both OBBs
        center1 = obb1.mean(axis=0)
        center2 = obb2.mean(axis=0)

        angle1 = np.arctan2(obb1[0, 1] - center1[1], obb1[0, 0] - center1[0])
        angle2 = np.arctan2(obb2[0, 1] - center2[1], obb2[0, 0] - center2[0])

        # Angles should be different (not exactly 45 deg due to fitting, but different)
        assert abs(angle1 - angle2) > 0.1  # At least some rotation difference
