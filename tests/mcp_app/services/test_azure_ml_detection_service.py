# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Tests for Azure ML detection service."""

import json
from io import BytesIO
from unittest.mock import Mock, patch

import pytest
from PIL import Image

from mcp_app.services.azure_ml_detection_service import (
    save_annotated_image_to_storage,
    save_detections_to_storage,
    load_detections_from_storage,
)


@pytest.fixture
def sample_detections():
    """Sample detection results."""
    return [
        {
            "id": 1,
            "bbox": [100.5, 200.3, 300.7, 400.9],
            "confidence": 0.95,
            "class_name": "antenna"
        },
        {
            "id": 2,
            "bbox": [150.0, 250.0, 350.0, 450.0],
            "confidence": 0.87,
            "class_name": "antenna"
        }
    ]


@pytest.fixture
def sample_image():
    """Create a sample RGB image for testing."""
    image = Image.new("RGB", (800, 600), color=(255, 255, 255))
    return image


@pytest.fixture
def sample_image_bytes(sample_image):
    """Convert sample image to bytes."""
    buffered = BytesIO()
    sample_image.save(buffered, format="JPEG")
    return buffered.getvalue()


class TestSaveAnnotatedImageToStorage:
    """Test suite for save_annotated_image_to_storage function."""

    @patch('mcp_app.services.azure_ml_detection_service.create_file_service')
    def test_saves_annotated_image_with_bboxes(
        self,
        mock_create_file_service,
        sample_detections,
        sample_image_bytes
    ):
        """Test that annotated image is saved with bounding boxes drawn."""
        # Setup mock file service
        mock_file_service = Mock()
        mock_file_service.get_file.return_value = sample_image_bytes
        mock_create_file_service.return_value = mock_file_service

        # Call function
        result_path = save_annotated_image_to_storage(
            image_path="Sites/test-site/images/test.jpg",
            site_id="test-site",
            detections=sample_detections,
            model_name="antenna-model",
            model_version="v1.0"
        )

        # Verify file service was called correctly
        mock_file_service.get_file.assert_called_once_with("Sites/test-site/images/test.jpg")
        mock_file_service.save_file.assert_called_once()

        # Verify save parameters
        call_args = mock_file_service.save_file.call_args
        saved_bytes = call_args[0][0]
        assert isinstance(saved_bytes, bytes)
        assert call_args[1]['type'] == 'jpg'
        assert call_args[1]['path'] == 'Sites/test-site/detection_cache/antenna-model/v1.0/test_bbox.jpg'

        # Verify returned path
        assert result_path == "Sites/test-site/detection_cache/antenna-model/v1.0/test_bbox.jpg.jpg"

    @patch('mcp_app.services.azure_ml_detection_service.create_file_service')
    def test_handles_detections_without_labels(
        self,
        mock_create_file_service,
        sample_image_bytes
    ):
        """Test that function handles detections with missing class_name or confidence."""
        # Setup mock file service
        mock_file_service = Mock()
        mock_file_service.get_file.return_value = sample_image_bytes
        mock_create_file_service.return_value = mock_file_service

        # Detections with missing fields
        detections = [
            {
                "id": 1,
                "bbox": [100, 200, 300, 400],
                # Missing class_name and confidence
            }
        ]

        # Should not raise exception
        result_path = save_annotated_image_to_storage(
            image_path="Sites/test-site/images/test.jpg",
            site_id="test-site",
            detections=detections,
            model_name="model",
            model_version="v1"
        )

        # Verify save was called
        assert mock_file_service.save_file.called
        assert "test_bbox.jpg" in result_path

    @patch('mcp_app.services.azure_ml_detection_service.create_file_service')
    def test_skips_invalid_bboxes(
        self,
        mock_create_file_service,
        sample_image_bytes
    ):
        """Test that detections with invalid bboxes are skipped."""
        # Setup mock file service
        mock_file_service = Mock()
        mock_file_service.get_file.return_value = sample_image_bytes
        mock_create_file_service.return_value = mock_file_service

        # Detections with invalid bboxes
        detections = [
            {"id": 1, "bbox": None},
            {"id": 2, "bbox": [100, 200]},  # Only 2 coordinates
            {"id": 3, "bbox": [100, 200, 300, 400], "confidence": 0.9},  # Valid
        ]

        # Should process without error
        result_path = save_annotated_image_to_storage(
            image_path="Sites/test-site/images/test.jpg",
            site_id="test-site",
            detections=detections,
            model_name="model",
            model_version="v1"
        )

        # Verify completed successfully
        assert mock_file_service.save_file.called
        assert result_path is not None

    @patch('mcp_app.services.azure_ml_detection_service.create_file_service')
    def test_handles_empty_detections_list(
        self,
        mock_create_file_service,
        sample_image_bytes
    ):
        """Test that function handles empty detections list."""
        # Setup mock file service
        mock_file_service = Mock()
        mock_file_service.get_file.return_value = sample_image_bytes
        mock_create_file_service.return_value = mock_file_service

        # Empty detections
        detections = []

        # Should still save image (no bboxes drawn)
        result_path = save_annotated_image_to_storage(
            image_path="Sites/test-site/images/test.jpg",
            site_id="test-site",
            detections=detections,
            model_name="model",
            model_version="v1"
        )

        # Verify save was called
        assert mock_file_service.save_file.called
        assert result_path is not None

    @patch('mcp_app.services.azure_ml_detection_service.ImageFont.load_default')
    @patch('mcp_app.services.azure_ml_detection_service.create_file_service')
    def test_handles_font_loading_failure(
        self,
        mock_create_file_service,
        mock_load_default,
        sample_detections,
        sample_image_bytes
    ):
        """Test that function continues when font loading fails."""
        # Setup mock file service
        mock_file_service = Mock()
        mock_file_service.get_file.return_value = sample_image_bytes
        mock_create_file_service.return_value = mock_file_service

        # Simulate font loading failure
        mock_load_default.side_effect = Exception("Font not found")

        # Should continue without font
        result_path = save_annotated_image_to_storage(
            image_path="Sites/test-site/images/test.jpg",
            site_id="test-site",
            detections=sample_detections,
            model_name="model",
            model_version="v1"
        )

        # Verify completed successfully
        assert mock_file_service.save_file.called
        assert result_path is not None

    @patch('mcp_app.services.azure_ml_detection_service.create_file_service')
    def test_uses_correct_path_structure(
        self,
        mock_create_file_service,
        sample_detections,
        sample_image_bytes
    ):
        """Test that annotated image uses correct path structure with model info."""
        # Setup mock file service
        mock_file_service = Mock()
        mock_file_service.get_file.return_value = sample_image_bytes
        mock_create_file_service.return_value = mock_file_service

        # Call with specific model info
        result_path = save_annotated_image_to_storage(
            image_path="Sites/site-001/images/tower_view.jpg",
            site_id="site-001",
            detections=sample_detections,
            model_name="yolov8-antenna",
            model_version="v2.5"
        )

        # Verify path structure
        call_args = mock_file_service.save_file.call_args
        saved_path = call_args[1]['path']

        assert saved_path == "Sites/site-001/detection_cache/yolov8-antenna/v2.5/tower_view_bbox.jpg"
        assert result_path == "Sites/site-001/detection_cache/yolov8-antenna/v2.5/tower_view_bbox.jpg.jpg"


class TestSaveDetectionsToStorage:
    """Test suite for save_detections_to_storage function."""

    @patch('mcp_app.services.azure_ml_detection_service.create_file_service')
    def test_saves_detections_with_metadata(
        self,
        mock_create_file_service,
        sample_detections
    ):
        """Test that detections and metadata are saved correctly."""
        # Setup mock file service
        mock_file_service = Mock()
        mock_create_file_service.return_value = mock_file_service

        metadata = {
            "detection_model": "antenna-model",
            "model_version": "v1.0",
            "timestamp": "2025-12-10T10:00:00Z"
        }

        # Call function
        result_path = save_detections_to_storage(
            detections=sample_detections,
            image_path="Sites/test-site/images/test.jpg",
            site_id="test-site",
            metadata=metadata
        )

        # Verify save_file was called
        mock_file_service.save_file.assert_called_once()
        call_args = mock_file_service.save_file.call_args

        # Verify saved data structure
        saved_data = json.loads(call_args[1]['data'].decode('utf-8'))
        assert "detections" in saved_data
        assert "metadata" in saved_data
        assert saved_data["detections"] == sample_detections
        assert saved_data["metadata"] == metadata

        # Verify path
        assert call_args[1]['type'] == 'json'
        assert call_args[1]['path'] == 'Sites/test-site/detection_cache/antenna-model/v1.0/test_detections'
        assert result_path == "Sites/test-site/detection_cache/antenna-model/v1.0/test_detections.json"


class TestLoadDetectionsFromStorage:
    """Test suite for load_detections_from_storage function."""

    @patch('mcp_app.services.azure_ml_detection_service.get_antenna_model_info')
    @patch('mcp_app.services.azure_ml_detection_service.create_file_service')
    def test_loads_cached_detections(
        self,
        mock_create_file_service,
        mock_get_model_info,
        sample_detections
    ):
        """Test loading cached detections from storage."""
        # Setup mocks
        mock_get_model_info.return_value = ("antenna-model", "v1.0")

        mock_file_service = Mock()
        cached_data = {
            "detections": sample_detections,
            "metadata": {"timestamp": "2025-12-10T10:00:00Z"}
        }
        mock_file_service.exists_at_path.return_value = True
        mock_file_service.get_file.return_value = json.dumps(cached_data).encode('utf-8')
        mock_create_file_service.return_value = mock_file_service

        # Call function
        result = load_detections_from_storage(
            image_path="Sites/test-site/images/test.jpg",
            site_id="test-site"
        )

        # Verify results
        assert result is not None
        assert result["detections"] == sample_detections
        assert "metadata" in result

    @patch('mcp_app.services.azure_ml_detection_service.get_antenna_model_info')
    @patch('mcp_app.services.azure_ml_detection_service.create_file_service')
    def test_returns_none_when_cache_missing(
        self,
        mock_create_file_service,
        mock_get_model_info
    ):
        """Test that function returns None when cache file doesn't exist."""
        # Setup mocks
        mock_get_model_info.return_value = ("antenna-model", "v1.0")

        mock_file_service = Mock()
        mock_file_service.exists_at_path.return_value = False
        mock_create_file_service.return_value = mock_file_service

        # Call function
        result = load_detections_from_storage(
            image_path="Sites/test-site/images/test.jpg",
            site_id="test-site"
        )

        # Verify None returned
        assert result is None

    @patch('mcp_app.services.azure_ml_detection_service.get_antenna_model_info')
    @patch('mcp_app.services.azure_ml_detection_service.create_file_service')
    def test_handles_corrupted_cache_file(
        self,
        mock_create_file_service,
        mock_get_model_info
    ):
        """Test that function handles corrupted cache file gracefully."""
        # Setup mocks
        mock_get_model_info.return_value = ("antenna-model", "v1.0")

        mock_file_service = Mock()
        mock_file_service.exists_at_path.return_value = True
        mock_file_service.get_file.return_value = b"invalid json data"
        mock_create_file_service.return_value = mock_file_service

        # Call function (should not raise exception)
        result = load_detections_from_storage(
            image_path="Sites/test-site/images/test.jpg",
            site_id="test-site"
        )

        # Should return None on error
        assert result is None
