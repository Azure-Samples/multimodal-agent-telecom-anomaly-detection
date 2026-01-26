# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Tests for camera EXIF extraction utilities."""

import pytest
from unittest.mock import Mock, patch

from mcp_app.utils.camera_exif import (
    extract_camera_parameters,
    get_focal_length_from_exif,
    _parse_exif_fraction,
    DJI_CAMERA_SPECS
)


class TestParseExifFraction:
    """Test EXIF fraction parsing utility."""

    def test_parse_integer(self):
        """Test parsing integer value."""
        assert _parse_exif_fraction(42) == 42.0

    def test_parse_float(self):
        """Test parsing float value."""
        assert _parse_exif_fraction(8.8) == 8.8

    def test_parse_fraction_string(self):
        """Test parsing fraction string '44/5'."""
        assert _parse_exif_fraction("44/5") == 8.8

    def test_parse_fraction_string_decimals(self):
        """Test parsing fraction with decimal numerator."""
        result = _parse_exif_fraction("22.0/5.0")
        assert abs(result - 4.4) < 0.001

    def test_parse_string_number(self):
        """Test parsing string number."""
        assert _parse_exif_fraction("3648") == 3648.0

    def test_parse_invalid_fraction(self):
        """Test that invalid fraction raises ValueError."""
        with pytest.raises(ValueError, match="Cannot parse"):
            _parse_exif_fraction("invalid/format/extra")

    def test_parse_division_by_zero(self):
        """Test that division by zero raises ValueError."""
        with pytest.raises(ValueError, match="Cannot parse"):
            _parse_exif_fraction("44/0")

    def test_parse_non_numeric(self):
        """Test that non-numeric string raises ValueError."""
        with pytest.raises(ValueError, match="Cannot parse"):
            _parse_exif_fraction("not_a_number")


class TestExtractCameraParameters:
    """Test camera parameter extraction from EXIF."""

    @patch('mcp_app.utils.camera_exif.create_file_service')
    @patch('mcp_app.utils.camera_exif.exifread.process_file')
    def test_extract_dji_phantom4_pro_parameters(
        self,
        mock_exifread,
        mock_file_service
    ):
        """Test extraction of DJI Phantom 4 Pro parameters from EXIF."""
        # Setup mock file service
        mock_service = Mock()
        mock_service.get_file.return_value = b"fake_image_data"
        mock_file_service.return_value = mock_service

        # Setup mock EXIF tags for DJI Phantom 4 Pro
        mock_tags = {
            'Image Make': Mock(__str__=lambda x: 'DJI'),
            'Image Model': Mock(__str__=lambda x: 'FC6310S'),
            'EXIF FocalLength': Mock(__str__=lambda x: '44/5'),  # 8.8mm
            'EXIF ExifImageWidth': Mock(__str__=lambda x: '5472'),
            'EXIF ExifImageLength': Mock(__str__=lambda x: '3648'),
        }
        mock_exifread.return_value = mock_tags

        # Extract parameters
        params = extract_camera_parameters("test_image.jpg")

        # Verify results
        assert params is not None
        assert params['camera_make'] == 'DJI'
        assert params['camera_model'] == 'FC6310S'
        assert params['focal_length_mm'] == 8.8
        assert params['sensor_width_mm'] == 13.2  # From DJI_CAMERA_SPECS
        assert params['image_width_px'] == 5472
        assert params['image_height_px'] == 3648

        # Verify calculated focal length in pixels
        # Formula: (8.8mm / 13.2mm) * 5472px = 3648px
        expected_focal_length_px = (8.8 / 13.2) * 5472
        assert abs(params['focal_length_px'] - expected_focal_length_px) < 0.01
        assert abs(params['focal_length_px'] - 3648.0) < 0.01

        assert params['description'] == 'DJI Phantom 4 Pro'

    @patch('mcp_app.utils.camera_exif.create_file_service')
    @patch('mcp_app.utils.camera_exif.exifread.process_file')
    def test_extract_dji_mavic_air2_parameters(
        self,
        mock_exifread,
        mock_file_service
    ):
        """Test extraction of DJI Mavic Air 2 parameters (different sensor)."""
        mock_service = Mock()
        mock_service.get_file.return_value = b"fake_image_data"
        mock_file_service.return_value = mock_service

        # Mavic Air 2 has smaller sensor (1/2 inch vs 1 inch)
        mock_tags = {
            'Image Make': Mock(__str__=lambda x: 'DJI'),
            'Image Model': Mock(__str__=lambda x: 'FC3411'),  # Mavic Air 2
            'EXIF FocalLength': Mock(__str__=lambda x: '4.5'),  # 4.5mm
            'EXIF ExifImageWidth': Mock(__str__=lambda x: '4000'),
            'EXIF ExifImageLength': Mock(__str__=lambda x: '3000'),
        }
        mock_exifread.return_value = mock_tags

        params = extract_camera_parameters("mavic_air2.jpg")

        assert params is not None
        assert params['camera_model'] == 'FC3411'
        assert params['focal_length_mm'] == 4.5
        assert params['sensor_width_mm'] == 6.3  # Smaller sensor
        assert params['description'] == 'DJI Mavic Air 2'

        # Calculate expected focal length: (4.5mm / 6.3mm) * 4000px ≈ 2857px
        expected_focal_length_px = (4.5 / 6.3) * 4000
        assert abs(params['focal_length_px'] - expected_focal_length_px) < 1.0

    @patch('mcp_app.utils.camera_exif.create_file_service')
    @patch('mcp_app.utils.camera_exif.exifread.process_file')
    def test_unknown_camera_model_returns_none(
        self,
        mock_exifread,
        mock_file_service
    ):
        """Test that unknown camera model returns None."""
        mock_service = Mock()
        mock_service.get_file.return_value = b"fake_image_data"
        mock_file_service.return_value = mock_service

        mock_tags = {
            'Image Make': Mock(__str__=lambda x: 'UnknownBrand'),
            'Image Model': Mock(__str__=lambda x: 'UnknownModel'),
            'EXIF FocalLength': Mock(__str__=lambda x: '10'),
            'EXIF ExifImageWidth': Mock(__str__=lambda x: '4000'),
            'EXIF ExifImageLength': Mock(__str__=lambda x: '3000'),
        }
        mock_exifread.return_value = mock_tags

        params = extract_camera_parameters("unknown_camera.jpg")

        # Should return None because sensor dimensions are unknown
        assert params is None

    @patch('mcp_app.utils.camera_exif.create_file_service')
    @patch('mcp_app.utils.camera_exif.exifread.process_file')
    def test_missing_focal_length_returns_none(
        self,
        mock_exifread,
        mock_file_service
    ):
        """Test that missing focal length EXIF tag returns None."""
        mock_service = Mock()
        mock_service.get_file.return_value = b"fake_image_data"
        mock_file_service.return_value = mock_service

        mock_tags = {
            'Image Make': Mock(__str__=lambda x: 'DJI'),
            'Image Model': Mock(__str__=lambda x: 'FC6310S'),
            # Missing EXIF FocalLength
            'EXIF ExifImageWidth': Mock(__str__=lambda x: '5472'),
            'EXIF ExifImageLength': Mock(__str__=lambda x: '3648'),
        }
        mock_exifread.return_value = mock_tags

        params = extract_camera_parameters("no_focal_length.jpg")

        assert params is None

    @patch('mcp_app.utils.camera_exif.create_file_service')
    @patch('mcp_app.utils.camera_exif.exifread.process_file')
    @patch('mcp_app.utils.camera_exif.Image')
    def test_fallback_to_pil_for_dimensions(
        self,
        mock_pil_image_class,
        mock_exifread,
        mock_file_service
    ):
        """Test fallback to PIL when EXIF dimensions are missing."""
        mock_service = Mock()
        mock_service.get_file.return_value = b"fake_image_data"
        mock_file_service.return_value = mock_service

        # Mock PIL image
        mock_image = Mock()
        mock_image.width = 5472
        mock_image.height = 3648
        mock_pil_image_class.open.return_value = mock_image

        # EXIF tags without dimension information
        mock_tags = {
            'Image Make': Mock(__str__=lambda x: 'DJI'),
            'Image Model': Mock(__str__=lambda x: 'FC6310S'),
            'EXIF FocalLength': Mock(__str__=lambda x: '44/5'),
            # Missing EXIF ExifImageWidth and ExifImageLength
        }
        mock_exifread.return_value = mock_tags

        params = extract_camera_parameters("no_dimensions.jpg")

        assert params is not None
        assert params['image_width_px'] == 5472  # From PIL
        assert params['image_height_px'] == 3648  # From PIL

    @patch('mcp_app.utils.camera_exif.create_file_service')
    def test_file_not_found_returns_none(self, mock_file_service):
        """Test that FileNotFoundError returns None."""
        mock_service = Mock()
        mock_service.get_file.side_effect = FileNotFoundError("File not found")
        mock_file_service.return_value = mock_service

        params = extract_camera_parameters("nonexistent.jpg")

        assert params is None


class TestGetFocalLengthFromExif:
    """Test convenience function for getting focal length."""

    @patch('mcp_app.utils.camera_exif.extract_camera_parameters')
    def test_returns_focal_length_from_exif(self, mock_extract):
        """Test returns focal length when EXIF extraction succeeds."""
        mock_extract.return_value = {
            'focal_length_px': 3648.0,
            'description': 'DJI Phantom 4 Pro'
        }

        focal_length = get_focal_length_from_exif("test.jpg")

        assert focal_length == 3648.0

    @patch('mcp_app.utils.camera_exif.extract_camera_parameters')
    def test_raises_error_when_exif_fails_strict_mode(self, mock_extract):
        """Test raises ValueError when EXIF extraction fails in strict mode."""
        mock_extract.return_value = None

        with pytest.raises(ValueError, match="Could not extract focal length"):
            get_focal_length_from_exif("test.jpg", require_exif=True)

    @patch('mcp_app.utils.camera_exif.extract_camera_parameters')
    def test_returns_none_when_exif_fails_permissive_mode(self, mock_extract):
        """Test returns None when EXIF extraction fails in permissive mode."""
        mock_extract.return_value = None

        focal_length = get_focal_length_from_exif("test.jpg", require_exif=False)

        assert focal_length is None


class TestDJICameraSpecs:
    """Test that DJI camera specifications are correct."""

    def test_phantom4_pro_specs(self):
        """Test DJI Phantom 4 Pro specifications."""
        specs = DJI_CAMERA_SPECS["FC6310S"]
        assert specs["sensor_width_mm"] == 13.2  # 1 inch sensor
        assert specs["sensor_height_mm"] == 8.8
        assert "Phantom 4 Pro" in specs["description"]

    def test_mavic_air2_specs(self):
        """Test DJI Mavic Air 2 specifications."""
        specs = DJI_CAMERA_SPECS["FC3411"]
        assert specs["sensor_width_mm"] == 6.3  # 1/2 inch sensor
        assert specs["sensor_height_mm"] == 4.7
        assert "Mavic Air 2" in specs["description"]

    def test_mavic_3_specs(self):
        """Test DJI Mavic 3 specifications."""
        specs = DJI_CAMERA_SPECS["FC3582"]
        assert specs["sensor_width_mm"] == 17.3  # 4/3 inch sensor
        assert specs["sensor_height_mm"] == 13.0
        assert "Mavic 3" in specs["description"]
