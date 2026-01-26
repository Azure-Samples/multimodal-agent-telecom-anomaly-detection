# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Tests for get_tower_view_image_by_azimuth tool."""

import json
import unittest
from unittest.mock import Mock, patch

from mcp_app.models.tower_view_image import (
    TowerViewImageQuery,
    TowerViewImageResponse,
    TowerViewImageResult,
)
from mcp_app.routes.get_tower_view_image_by_azimuth_tool import (
    get_tower_view_image_by_azimuth,
)


class TestGetTowerViewByAzimuthTool(unittest.TestCase):
    """Test suite for get_tower_view_image_by_azimuth tool."""

    def setUp(self):
        """Set up test fixtures."""
        self.valid_context = json.dumps({
            "arguments": {
                "reference_lat": 12.3456,
                "reference_lon": -98.7654,
                "target_azimuth": 45.0,
                "site_id": "SITE001",
                "construction_phase": "postconstruction",
                "folder_name": "Sites/SITE001/Images/postconstruction/Center Out"
            }
        })

        self.mock_image_result = TowerViewImageResult(
            id=12345,
            site_id="SITE001",
            image_path="Sites/SITE001/Images/postconstruction/Center Out/IMG_001.jpg",
            latitude=12.3459,
            longitude=-98.7651,
            azimuth_degrees=45.5,
            distance_meters=150.0,
            distance_feet=492.126,
            azimuth_tolerance=0.5
        )

        self.mock_query = TowerViewImageQuery(
            reference_lat=12.3456,
            reference_lon=-98.7654,
            target_azimuth=45.0,
            site_id="SITE001",
            construction_phase="postconstruction",
            folder_name="Sites/SITE001/Images/postconstruction/Center Out"
        )

    @patch("mcp_app.routes.get_tower_view_image_by_azimuth_tool.TowerViewImageService")
    def test_get_tower_view_success(self, mock_service_class):
        """Test successful tower view retrieval."""
        # Set up mock service
        mock_service = Mock()
        mock_service_class.return_value = mock_service

        mock_response = TowerViewImageResponse(
            status="success",
            image=self.mock_image_result,
            query_parameters=self.mock_query
        )
        mock_service.get_tower_view_image_by_azimuth.return_value = mock_response

        # Execute tool
        response_json = get_tower_view_image_by_azimuth(self.valid_context)
        response_data = json.loads(response_json)

        # Verify response
        self.assertEqual(response_data["status"], "success")
        self.assertIn("image", response_data)
        self.assertEqual(response_data["image"]["site_id"], "SITE001")
        self.assertEqual(response_data["image"]["id"], 12345)
        self.assertAlmostEqual(response_data["image"]["azimuth_degrees"], 45.5)

        # Verify service was called
        mock_service.get_tower_view_image_by_azimuth.assert_called_once()

    @patch("mcp_app.routes.get_tower_view_image_by_azimuth_tool.TowerViewImageService")
    def test_get_tower_view_no_match(self, mock_service_class):
        """Test tower view retrieval with no matching results."""
        # Set up mock service
        mock_service = Mock()
        mock_service_class.return_value = mock_service

        mock_response = TowerViewImageResponse(
            status="no_match",
            image=None,
            query_parameters=self.mock_query,
            message="No images found for azimuth 45.0 in site SITE001"
        )
        mock_service.get_tower_view_image_by_azimuth.return_value = mock_response

        # Execute tool
        response_json = get_tower_view_image_by_azimuth(self.valid_context)
        response_data = json.loads(response_json)

        # Verify response
        self.assertEqual(response_data["status"], "no_match")
        self.assertIsNone(response_data.get("image"))
        self.assertIn("message", response_data)
        self.assertIn("No images found", response_data["message"])

    def test_get_tower_view_invalid_json(self):
        """Test tool with invalid JSON payload."""
        invalid_context = "not valid json"

        response_json = get_tower_view_image_by_azimuth(invalid_context)
        response_data = json.loads(response_json)

        self.assertEqual(response_data["status"], "error")
        self.assertIn("Invalid JSON payload", response_data["error"])

    def test_get_tower_view_missing_arguments(self):
        """Test tool with missing arguments in payload."""
        context = json.dumps({"not_arguments": {}})

        response_json = get_tower_view_image_by_azimuth(context)
        response_data = json.loads(response_json)

        self.assertEqual(response_data["status"], "error")
        self.assertIn("Missing or invalid arguments", response_data["error"])

    def test_get_tower_view_invalid_latitude(self):
        """Test tool with invalid latitude value."""
        context = json.dumps({
            "arguments": {
                "reference_lat": 91.0,  # Invalid: > 90
                "reference_lon": -98.7654,
                "target_azimuth": 45.0,
                "site_id": "SITE001",
                "construction_phase": "postconstruction",
                "folder_name": "Sites/SITE001/Images"
            }
        })

        response_json = get_tower_view_image_by_azimuth(context)
        response_data = json.loads(response_json)

        self.assertEqual(response_data["status"], "error")
        self.assertIn("Invalid query parameters", response_data["error"])
        self.assertIn("validation_errors", response_data)

    def test_get_tower_view_invalid_azimuth(self):
        """Test tool with invalid azimuth value."""
        context = json.dumps({
            "arguments": {
                "reference_lat": 12.3456,
                "reference_lon": -98.7654,
                "target_azimuth": 361.0,  # Invalid: > 360
                "site_id": "SITE001",
                "construction_phase": "postconstruction",
                "folder_name": "Sites/SITE001/Images"
            }
        })

        response_json = get_tower_view_image_by_azimuth(context)
        response_data = json.loads(response_json)

        self.assertEqual(response_data["status"], "error")
        self.assertIn("Invalid query parameters", response_data["error"])

    def test_get_tower_view_invalid_construction_phase(self):
        """Test tool with invalid construction phase."""
        context = json.dumps({
            "arguments": {
                "reference_lat": 12.3456,
                "reference_lon": -98.7654,
                "target_azimuth": 45.0,
                "site_id": "SITE001",
                "construction_phase": "invalid_phase",  # Invalid
                "folder_name": "Sites/SITE001/Images"
            }
        })

        response_json = get_tower_view_image_by_azimuth(context)
        response_data = json.loads(response_json)

        self.assertEqual(response_data["status"], "error")
        self.assertIn("Invalid query parameters", response_data["error"])

    def test_get_tower_view_missing_required_field(self):
        """Test tool with missing required field."""
        context = json.dumps({
            "arguments": {
                "reference_lat": 12.3456,
                "reference_lon": -98.7654,
                # Missing target_azimuth
                "site_id": "SITE001",
                "construction_phase": "postconstruction",
                "folder_name": "Sites/SITE001/Images"
            }
        })

        response_json = get_tower_view_image_by_azimuth(context)
        response_data = json.loads(response_json)

        self.assertEqual(response_data["status"], "error")
        self.assertIn("Invalid query parameters", response_data["error"])

    @patch("mcp_app.routes.get_tower_view_image_by_azimuth_tool.TowerViewImageService")
    def test_get_tower_view_service_exception(self, mock_service_class):
        """Test tool handling of service exception."""
        # Set up mock service to raise exception
        mock_service = Mock()
        mock_service_class.return_value = mock_service
        mock_service.get_tower_view_image_by_azimuth.side_effect = Exception("Database error")

        # Execute tool
        response_json = get_tower_view_image_by_azimuth(self.valid_context)
        response_data = json.loads(response_json)

        # Verify error response
        self.assertEqual(response_data["status"], "error")
        self.assertIn("error", response_data)
        self.assertIn("Database error", response_data["error"])

    def test_get_tower_view_bytes_context(self):
        """Test tool with context as bytes instead of string."""
        context_bytes = self.valid_context.encode("utf-8")

        # Should handle bytes context gracefully
        with patch("mcp_app.routes.get_tower_view_image_by_azimuth_tool.TowerViewImageService") as mock_service_class:
            mock_service = Mock()
            mock_service_class.return_value = mock_service

            mock_response = TowerViewImageResponse(
                status="success",
                image=self.mock_image_result,
                query_parameters=self.mock_query
            )
            mock_service.get_tower_view_image_by_azimuth.return_value = mock_response

            response_json = get_tower_view_image_by_azimuth(context_bytes)
            response_data = json.loads(response_json)

            self.assertEqual(response_data["status"], "success")


if __name__ == "__main__":
    unittest.main()
