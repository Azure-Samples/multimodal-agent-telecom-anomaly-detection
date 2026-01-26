# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Tests for TowerViewImageService."""

import unittest
from unittest.mock import Mock, patch

from mcp_app.models.tower_view_image import (
    TowerViewImageQuery,
    TowerViewImageResponse,
    TowerViewImageResult,
)
from mcp_app.services.tower_view_image_service import TowerViewImageService
from pydantic import ValidationError


class TestTowerViewImageService(unittest.TestCase):
    """Test suite for TowerViewImageService class."""

    def setUp(self):
        """Set up test fixtures."""
        self.service = TowerViewImageService()
        self.valid_query = TowerViewImageQuery(
            reference_lat=12.3456,
            reference_lon=-98.7654,
            target_azimuth=45.0,
            site_id="SITE001",
            construction_phase="postconstruction",
            folder_name="Sites/SITE001/Images/postconstruction/Center Out"
        )

        self.mock_db_result = {
            "id": 12345,
            "site_id": "SITE001",
            "image_path": "Sites/SITE001/Images/postconstruction/Center Out/IMG_001.jpg",
            "latitude": 12.3459,
            "longitude": -98.7651,
            "azimuth_degrees": 45.5,
            "distance_meters": 150.0,
            "distance_feet": 492.126,
            "azimuth_tolerance": 0.5,
        }

    def test_query_model_validation_success(self):
        """Test that valid query parameters create a valid query model."""
        query = TowerViewImageQuery(
            reference_lat=12.3456,
            reference_lon=-98.7654,
            target_azimuth=45.0,
            site_id="SITE001",
            construction_phase="postconstruction",
            folder_name="Sites/SITE001/Images/postconstruction/Center Out"
        )

        self.assertEqual(query.reference_lat, 12.3456)
        self.assertEqual(query.reference_lon, -98.7654)
        self.assertEqual(query.target_azimuth, 45.0)
        self.assertEqual(query.site_id, "SITE001")
        self.assertEqual(query.construction_phase, "postconstruction")
        # Folder name should have trailing slash removed
        self.assertEqual(
            query.folder_name,
            "Sites/SITE001/Images/postconstruction/Center Out"
        )

    def test_query_model_folder_name_cleaning(self):
        """Test that folder name trailing slashes are removed."""
        query = TowerViewImageQuery(
            reference_lat=12.3456,
            reference_lon=-98.7654,
            target_azimuth=45.0,
            site_id="SITE001",
            construction_phase="postconstruction",
            folder_name="Sites/SITE001/Images/postconstruction/Center Out/"
        )

        self.assertEqual(
            query.folder_name,
            "Sites/SITE001/Images/postconstruction/Center Out"
        )

    def test_query_model_validation_invalid_latitude(self):
        """Test that invalid latitude raises validation error."""
        with self.assertRaises(ValidationError) as context:
            TowerViewImageQuery(
                reference_lat=91.0,  # Invalid: > 90
                reference_lon=-98.7654,
                target_azimuth=45.0,
                site_id="SITE001",
                construction_phase="postconstruction",
                folder_name="Sites/SITE001/Images"
            )

        errors = context.exception.errors()
        self.assertTrue(any(e["loc"] == ("reference_lat",) for e in errors))

    def test_query_model_validation_invalid_azimuth(self):
        """Test that invalid azimuth raises validation error."""
        with self.assertRaises(ValidationError) as context:
            TowerViewImageQuery(
                reference_lat=12.3456,
                reference_lon=-98.7654,
                target_azimuth=361.0,  # Invalid: > 360
                site_id="SITE001",
                construction_phase="postconstruction",
                folder_name="Sites/SITE001/Images"
            )

        errors = context.exception.errors()
        self.assertTrue(any(e["loc"] == ("target_azimuth",) for e in errors))

    def test_query_model_validation_invalid_phase(self):
        """Test that invalid construction phase raises validation error."""
        with self.assertRaises(ValidationError) as context:
            TowerViewImageQuery(
                reference_lat=12.3456,
                reference_lon=-98.7654,
                target_azimuth=45.0,
                site_id="SITE001",
                construction_phase="invalid_phase",  # Invalid phase
                folder_name="Sites/SITE001/Images"
            )

        errors = context.exception.errors()
        self.assertTrue(any(e["loc"] == ("construction_phase",) for e in errors))

    def test_query_model_validation_empty_folder_name(self):
        """Test that empty folder name raises validation error."""
        with self.assertRaises(ValidationError) as context:
            TowerViewImageQuery(
                reference_lat=12.3456,
                reference_lon=-98.7654,
                target_azimuth=45.0,
                site_id="SITE001",
                construction_phase="postconstruction",
                folder_name="/"  # Empty after cleaning
            )

        errors = context.exception.errors()
        self.assertTrue(any(e["loc"] == ("folder_name",) for e in errors))

    @patch("mcp_app.services.tower_view_image_service.PostgreSQLClient")
    def test_get_tower_view_success(self, mock_client_class):
        """Test successful tower view image retrieval."""
        # Set up mock client with context manager support
        mock_client = Mock()
        mock_client.__enter__ = Mock(return_value=mock_client)
        mock_client.__exit__ = Mock(return_value=False)
        mock_client.execute_query.return_value = [self.mock_db_result]
        mock_client_class.from_environment.return_value = mock_client

        # Execute query
        response = self.service.get_tower_view_image_by_azimuth(self.valid_query)

        # Verify response
        self.assertEqual(response.status, "success")
        self.assertIsNotNone(response.image)
        self.assertEqual(response.image.id, 12345)
        self.assertEqual(response.image.site_id, "SITE001")
        self.assertEqual(
            response.image.image_path,
            "Sites/SITE001/Images/postconstruction/Center Out/IMG_001.jpg"
        )
        self.assertAlmostEqual(response.image.azimuth_degrees, 45.5)
        self.assertAlmostEqual(response.image.azimuth_tolerance, 0.5)

        # Verify client was called correctly
        mock_client_class.from_environment.assert_called_once()
        mock_client.__enter__.assert_called_once()
        mock_client.__exit__.assert_called_once()
        mock_client.execute_query.assert_called_once()

    @patch("mcp_app.services.tower_view_image_service.PostgreSQLClient")
    def test_get_tower_view_no_match(self, mock_client_class):
        """Test tower view query with no matching results."""
        # Set up mock client with context manager support
        mock_client = Mock()
        mock_client.__enter__ = Mock(return_value=mock_client)
        mock_client.__exit__ = Mock(return_value=False)
        mock_client.execute_query.return_value = None
        mock_client_class.from_environment.return_value = mock_client

        # Execute query
        response = self.service.get_tower_view_image_by_azimuth(self.valid_query)

        # Verify response
        self.assertEqual(response.status, "no_match")
        self.assertIsNone(response.image)
        self.assertIsNotNone(response.message)
        self.assertIn("No images found", response.message)
        self.assertIn("SITE001", response.message)

    @patch("mcp_app.services.tower_view_image_service.PostgreSQLClient")
    def test_get_tower_view_database_error(self, mock_client_class):
        """Test tower view query with database error."""
        # Set up mock client with context manager support that raises exception
        mock_client = Mock()
        mock_client.__enter__ = Mock(return_value=mock_client)
        mock_client.__exit__ = Mock(return_value=False)
        mock_client.execute_query.side_effect = Exception("Database connection failed")
        mock_client_class.from_environment.return_value = mock_client

        # Execute query
        response = self.service.get_tower_view_image_by_azimuth(self.valid_query)

        # Verify response
        self.assertEqual(response.status, "error")
        self.assertIsNone(response.image)
        self.assertIsNotNone(response.error)
        self.assertIn("Database connection failed", response.error)

    def test_build_image_result(self):
        """Test building image result from database result."""
        result = self.service._build_image_result(self.mock_db_result)

        self.assertIsInstance(result, TowerViewImageResult)
        self.assertEqual(result.id, 12345)
        self.assertEqual(result.site_id, "SITE001")
        self.assertEqual(
            result.image_path,
            "Sites/SITE001/Images/postconstruction/Center Out/IMG_001.jpg"
        )
        self.assertAlmostEqual(result.latitude, 12.3459)
        self.assertAlmostEqual(result.longitude, -98.7651)
        self.assertAlmostEqual(result.azimuth_degrees, 45.5)
        self.assertAlmostEqual(result.distance_meters, 150.0)
        self.assertAlmostEqual(result.distance_feet, 492.126)
        self.assertAlmostEqual(result.azimuth_tolerance, 0.5)

    @patch("mcp_app.services.tower_view_image_service.PostgreSQLClient")
    def test_get_tower_view_with_custom_client(self, mock_client_class):
        """Test tower view query with custom database client."""
        # Create service with custom client
        mock_custom_client = Mock()
        mock_custom_client.execute_query.return_value = [self.mock_db_result]
        service = TowerViewImageService(db_client=mock_custom_client)

        # Execute query
        response = service.get_tower_view_image_by_azimuth(self.valid_query)

        # Verify response
        self.assertEqual(response.status, "success")
        self.assertIsNotNone(response.image)

        # Verify custom client was used (not from_environment)
        mock_client_class.from_environment.assert_not_called()
        mock_custom_client.execute_query.assert_called_once()
        # Custom client should not be connected/disconnected by service
        mock_custom_client.connect.assert_not_called()
        mock_custom_client.disconnect.assert_not_called()

    def test_response_model_serialization(self):
        """Test that response model can be serialized to JSON."""
        response = TowerViewImageResponse(
            status="success",
            image=TowerViewImageResult(**self.mock_db_result),
            query_parameters=self.valid_query
        )

        # Should not raise exception
        json_str = response.model_dump_json(indent=2)
        self.assertIsInstance(json_str, str)
        self.assertIn("success", json_str)
        self.assertIn("SITE001", json_str)


if __name__ == "__main__":
    unittest.main()
