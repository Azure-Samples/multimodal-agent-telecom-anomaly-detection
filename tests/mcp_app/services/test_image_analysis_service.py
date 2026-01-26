# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Unit tests for ImageAnalysisService."""

import base64
import unittest
from unittest.mock import MagicMock, Mock, patch

from mcp_app.models import ImageAnalysisResponse
from mcp_app.services import ImageAnalysisService


class TestImageAnalysisService(unittest.TestCase):
    """Test suite for ImageAnalysisService class."""

    @patch('mcp_app.services.image_analysis_service.create_file_service')
    def setUp(self, mock_create_file_service):
        """Set up test fixtures."""
        # Mock file service for all tests
        self.mock_file_service = Mock()
        mock_create_file_service.return_value = self.mock_file_service

        self.service = ImageAnalysisService()

        self.test_image_path = "/path/to/test_image.jpg"
        self.test_analysis_prompt = "Identify all objects in this image"
        self.test_site_id = "site_001"
        self.test_image_bytes = b"fake_image_data"
        self.test_base64_encoded = base64.b64encode(self.test_image_bytes).decode('utf-8')
        self.test_data_uri = f"data:image/jpeg;base64,{self.test_base64_encoded}"
        self.test_llm_response = "Analysis complete: 6 antennas detected on tower"

    @patch('mcp_app.services.image_analysis_service.Image')
    @patch('mcp_app.services.llm_request_manager.LLMRequestManager.from_environment')
    def test_analyze_single_image_success(self, mock_llm_manager_class, mock_image_class):
        """Test successful image analysis."""
        # Arrange
        mock_llm_manager = mock_llm_manager_class.return_value
        self.mock_file_service.exists_at_path.return_value = True
        self.mock_file_service.get_file.return_value = self.test_image_bytes

        # Mock PIL Image
        mock_img = MagicMock()
        mock_img.size = (1000, 800)  # Smaller than default image_size
        mock_img.format = 'JPEG'
        mock_image_class.open.return_value = mock_img

        mock_llm_manager.complete_with_multiple_images.return_value = self.test_llm_response

        # Act
        result = self.service.analyze_single_image(
            self.test_image_path,
            self.test_analysis_prompt,
            self.test_site_id
        )

        # Assert
        self.assertIsInstance(result, ImageAnalysisResponse)
        self.assertEqual(result.status, "success")
        self.assertEqual(result.final_analysis, self.test_llm_response)
        self.assertIsNone(result.error)

        # Verify file service calls
        self.mock_file_service.exists_at_path.assert_called_once_with(self.test_image_path)
        self.mock_file_service.get_file.assert_called_once_with(self.test_image_path)

        # Verify LLM manager call
        mock_llm_manager.complete_with_multiple_images.assert_called_once()
        call_args = mock_llm_manager.complete_with_multiple_images.call_args
        self.assertEqual(call_args.kwargs['user_message'], self.test_analysis_prompt)
        self.assertEqual(len(call_args.kwargs['image_data_uris']), 1)
        self.assertIn('data:image/jpeg;base64,', call_args.kwargs['image_data_uris'][0])

    @patch('mcp_app.services.llm_request_manager.LLMRequestManager.from_environment')
    def test_analyze_single_image_file_not_found(self, mock_llm_manager_class):
        """Test image analysis when file does not exist."""
        # Arrange
        self.mock_file_service.exists_at_path.return_value = False

        # Act
        result = self.service.analyze_single_image(
            self.test_image_path,
            self.test_analysis_prompt,
            self.test_site_id
        )

        # Assert
        self.assertIsInstance(result, ImageAnalysisResponse)
        self.assertEqual(result.status, "error")
        self.assertIsNone(result.final_analysis)
        self.assertEqual(result.error, "Image file not found.")

        # Verify only exists check was called
        self.mock_file_service.exists_at_path.assert_called_once_with(self.test_image_path)
        self.mock_file_service.get_file.assert_not_called()

    @patch('mcp_app.services.llm_request_manager.LLMRequestManager.from_environment')
    def test_analyze_single_image_unsupported_format(self, mock_llm_manager_class):
        """Test image analysis with unsupported file format."""
        # Arrange
        unsupported_path = "/path/to/image.gif"

        # Act
        result = self.service.analyze_single_image(
            unsupported_path,
            self.test_analysis_prompt,
            self.test_site_id
        )

        # Assert
        self.assertIsInstance(result, ImageAnalysisResponse)
        self.assertEqual(result.status, "error")
        self.assertIsNone(result.final_analysis)
        self.assertEqual(result.error, "Unsupported image file format. Please use JPG, JPEG, or PNG.")

    @patch('mcp_app.services.llm_request_manager.LLMRequestManager.from_environment')
    def test_analyze_single_image_file_read_error(self, mock_llm_manager_class):
        """Test image analysis when file read fails."""
        # Arrange
        self.mock_file_service.exists_at_path.return_value = True
        self.mock_file_service.get_file.side_effect = IOError("Permission denied")

        # Act
        result = self.service.analyze_single_image(
            self.test_image_path,
            self.test_analysis_prompt,
            self.test_site_id
        )

        # Assert
        self.assertIsInstance(result, ImageAnalysisResponse)
        self.assertEqual(result.status, "error")
        self.assertIsNone(result.final_analysis)
        self.assertEqual(result.error, "Failed to read image file.")

    @patch('mcp_app.services.llm_request_manager.LLMRequestManager.from_environment')
    def test_analyze_single_image_llm_error(self, mock_llm_manager_class):
        """Test image analysis when LLM request fails."""
        # Arrange
        mock_llm_manager = mock_llm_manager_class.return_value
        self.mock_file_service.exists_at_path.return_value = True
        self.mock_file_service.get_file.return_value = self.test_image_bytes
        mock_llm_manager.complete_with_multiple_images.side_effect = Exception("API timeout")

        # Act
        result = self.service.analyze_single_image(
            self.test_image_path,
            self.test_analysis_prompt,
            self.test_site_id
        )

        # Assert
        self.assertIsInstance(result, ImageAnalysisResponse)
        self.assertEqual(result.status, "error")
        self.assertIsNone(result.final_analysis)
        self.assertEqual(result.error, "Failed to read image file.")

    @patch('mcp_app.services.llm_request_manager.LLMRequestManager.from_environment')
    def test_analyze_single_image_unexpected_error(self, mock_llm_manager_class):
        """Test image analysis when unexpected error occurs."""
        # Arrange
        self.mock_file_service.exists_at_path.side_effect = Exception("Unexpected error")

        # Act
        result = self.service.analyze_single_image(
            self.test_image_path,
            self.test_analysis_prompt,
            self.test_site_id
        )

        # Assert
        self.assertIsInstance(result, ImageAnalysisResponse)
        self.assertEqual(result.status, "error")
        self.assertIsNone(result.final_analysis)
        self.assertEqual(result.error, "Unexpected error")

    @patch('mcp_app.services.image_analysis_service.Image')
    @patch('mcp_app.services.llm_request_manager.LLMRequestManager.from_environment')
    def test_analyze_single_image_with_none_site_id(self, mock_llm_manager_class, mock_image_class):
        """Test image analysis with None site_id."""
        # Arrange
        mock_llm_manager = mock_llm_manager_class.return_value
        self.mock_file_service.exists_at_path.return_value = True
        self.mock_file_service.get_file.return_value = self.test_image_bytes

        # Mock PIL Image
        mock_img = MagicMock()
        mock_img.size = (1000, 800)  # Smaller than default image_size
        mock_img.format = 'JPEG'
        mock_image_class.open.return_value = mock_img

        mock_llm_manager.complete_with_multiple_images.return_value = self.test_llm_response

        # Act
        result = self.service.analyze_single_image(
            self.test_image_path,
            self.test_analysis_prompt,
            None
        )

        # Assert
        self.assertIsInstance(result, ImageAnalysisResponse)
        self.assertEqual(result.status, "success")
        self.assertEqual(result.final_analysis, self.test_llm_response)
        self.assertIsNone(result.error)

    def test_convert_image_to_base64_jpg(self):
        """Test base64 conversion for JPG image."""
        # Arrange
        jpg_path = "/path/to/image.jpg"
        self.mock_file_service.get_file.return_value = self.test_image_bytes

        # Act
        result = self.service._convert_image_to_base64(jpg_path)

        # Assert
        expected_data_uri = f"data:image/jpeg;base64,{self.test_base64_encoded}"
        self.assertEqual(result, expected_data_uri)
        self.mock_file_service.get_file.assert_called_once_with(jpg_path)

    def test_convert_image_to_base64_jpeg(self):
        """Test base64 conversion for JPEG image."""
        # Arrange
        jpeg_path = "/path/to/image.jpeg"
        self.mock_file_service.get_file.return_value = self.test_image_bytes

        # Act
        result = self.service._convert_image_to_base64(jpeg_path)

        # Assert
        expected_data_uri = f"data:image/jpeg;base64,{self.test_base64_encoded}"
        self.assertEqual(result, expected_data_uri)

    def test_convert_image_to_base64_png(self):
        """Test base64 conversion for PNG image."""
        # Arrange
        png_path = "/path/to/image.png"
        self.mock_file_service.get_file.return_value = self.test_image_bytes

        # Act
        result = self.service._convert_image_to_base64(png_path)

        # Assert
        expected_data_uri = f"data:image/png;base64,{self.test_base64_encoded}"
        self.assertEqual(result, expected_data_uri)

    def test_convert_image_to_base64_unknown_extension(self):
        """Test base64 conversion for unknown file extension defaults to jpeg."""
        # Arrange
        unknown_path = "/path/to/image.unknown"
        self.mock_file_service.get_file.return_value = self.test_image_bytes

        # Act
        result = self.service._convert_image_to_base64(unknown_path)

        # Assert
        expected_data_uri = f"data:image/jpeg;base64,{self.test_base64_encoded}"
        self.assertEqual(result, expected_data_uri)

    def test_convert_image_to_base64_file_error(self):
        """Test base64 conversion when file read fails."""
        # Arrange
        self.mock_file_service.get_file.side_effect = IOError("File read error")

        # Act & Assert
        with self.assertRaises(IOError):
            self.service._convert_image_to_base64(self.test_image_path)

    @patch('mcp_app.services.image_analysis_service.Image')
    @patch('mcp_app.services.llm_request_manager.LLMRequestManager.from_environment')
    def test_analyze_single_image_system_prompt_construction(self, mock_llm_manager_class, mock_image_class):
        """Test that the system prompt is correctly constructed."""
        # Arrange
        mock_llm_manager = mock_llm_manager_class.return_value
        self.mock_file_service.exists_at_path.return_value = True
        self.mock_file_service.get_file.return_value = self.test_image_bytes

        # Mock PIL Image
        mock_img = MagicMock()
        mock_img.size = (1000, 800)
        mock_img.format = 'JPEG'
        mock_image_class.open.return_value = mock_img

        mock_llm_manager.complete_with_multiple_images.return_value = self.test_llm_response

        expected_system_prompt = (
            "You are an expert image analysis assistant with advanced visual recognition capabilities. "
            "Analyze the provided image according to the user's specific requirements and provide "
            "detailed, accurate, and relevant insights. Focus on the specific aspects mentioned in "
            "the user prompt and provide structured, comprehensive results."
        )

        # Act
        self.service.analyze_single_image(
            self.test_image_path,
            self.test_analysis_prompt,
            self.test_site_id
        )

        # Assert
        mock_llm_manager.complete_with_multiple_images.assert_called_once()
        call_args = mock_llm_manager.complete_with_multiple_images.call_args
        self.assertEqual(call_args.kwargs['system_message'], expected_system_prompt)

    @patch('mcp_app.services.image_analysis_service.Image')
    @patch('mcp_app.services.llm_request_manager.LLMRequestManager.from_environment')
    def test_analyze_single_image_supported_formats(self, mock_llm_manager_class, mock_image_class):
        """Test analysis with all supported image formats."""
        # Arrange
        mock_llm_manager = mock_llm_manager_class.return_value
        self.mock_file_service.exists_at_path.return_value = True
        self.mock_file_service.get_file.return_value = self.test_image_bytes

        # Mock PIL Image
        mock_img = MagicMock()
        mock_img.size = (1000, 800)
        mock_img.format = 'JPEG'
        mock_image_class.open.return_value = mock_img

        mock_llm_manager.complete_with_multiple_images.return_value = self.test_llm_response

        supported_formats = [".png", ".jpg", ".jpeg", ".PNG", ".JPG", ".JPEG"]

        for format_ext in supported_formats:
            with self.subTest(format=format_ext):
                # Reset mocks
                self.mock_file_service.reset_mock()
                mock_llm_manager_class.reset_mock()
                mock_image_class.reset_mock()

                mock_llm_manager = mock_llm_manager_class.return_value
                self.mock_file_service.exists_at_path.return_value = True
                self.mock_file_service.get_file.return_value = self.test_image_bytes

                mock_img = MagicMock()
                mock_img.size = (1000, 800)
                mock_img.format = 'JPEG'
                mock_image_class.open.return_value = mock_img

                mock_llm_manager.complete_with_multiple_images.return_value = self.test_llm_response

                test_path = f"/path/to/image{format_ext}"

                # Act
                result = self.service.analyze_single_image(
                    test_path,
                    self.test_analysis_prompt,
                    self.test_site_id
                )

                # Assert
                self.assertEqual(result.status, "success")
                self.assertEqual(result.final_analysis, self.test_llm_response)
                self.assertIsNone(result.error)

    @patch('mcp_app.services.image_analysis_service.Image')
    @patch('mcp_app.services.image_analysis_service.ContentUnderstandingClient')
    @patch('mcp_app.services.llm_request_manager.LLMRequestManager.from_environment')
    def test_analyze_single_image_with_ocr_enabled_success(
        self, mock_llm_manager_class, mock_cu_client_class, mock_image_class
    ):
        """Test image analysis with OCR enabled and successful text extraction."""
        # Arrange
        mock_llm_manager = mock_llm_manager_class.return_value
        mock_cu_client = mock_cu_client_class.return_value

        # Mock PIL Image
        mock_img = MagicMock()
        mock_img.size = (1000, 800)
        mock_img.format = 'JPEG'
        mock_image_class.open.return_value = mock_img

        # Image exists, but cache (.md) does not
        self.mock_file_service.exists_at_path.side_effect = lambda path: not path.endswith('.md')
        self.mock_file_service.get_file.return_value = self.test_image_bytes

        ocr_text = "# Title\n\nExtracted text from document"
        mock_ocr_result = {"result": {"contents": [{"markdown": ocr_text}]}}
        mock_cu_client.analyze_image_bytes.return_value = mock_ocr_result
        mock_cu_client.extract_markdown.return_value = ocr_text

        mock_llm_manager.complete_with_multiple_images.return_value = self.test_llm_response

        # Act
        result = self.service.analyze_single_image(
            self.test_image_path,
            self.test_analysis_prompt,
            self.test_site_id,
            ocr_enabled=True
        )

        # Assert
        self.assertEqual(result.status, "success")
        self.assertEqual(result.final_analysis, self.test_llm_response)
        self.assertIsNone(result.error)

        # Verify OCR client was called
        mock_cu_client.analyze_image_bytes.assert_called_once()
        mock_cu_client.extract_markdown.assert_called_once_with(mock_ocr_result)

        # Verify prompt was enhanced with OCR text
        call_args = mock_llm_manager.complete_with_multiple_images.call_args
        enhanced_prompt = call_args.kwargs['user_message']
        self.assertIn(self.test_analysis_prompt, enhanced_prompt)
        self.assertIn("OCR-extracted text content from the image:", enhanced_prompt)
        self.assertIn(ocr_text, enhanced_prompt)

    @patch('mcp_app.services.image_analysis_service.Image')
    @patch('mcp_app.services.image_analysis_service.ContentUnderstandingClient')
    @patch('mcp_app.services.llm_request_manager.LLMRequestManager.from_environment')
    def test_analyze_single_image_with_ocr_enabled_no_text(
        self, mock_llm_manager_class, mock_cu_client_class, mock_image_class
    ):
        """Test image analysis with OCR enabled but no text extracted."""
        # Arrange
        mock_llm_manager = mock_llm_manager_class.return_value
        mock_cu_client = mock_cu_client_class.return_value

        # Mock PIL Image
        mock_img = MagicMock()
        mock_img.size = (1000, 800)
        mock_img.format = 'JPEG'
        mock_image_class.open.return_value = mock_img

        # Image exists, but cache (.md) does not
        self.mock_file_service.exists_at_path.side_effect = lambda path: not path.endswith('.md')
        self.mock_file_service.get_file.return_value = self.test_image_bytes

        mock_ocr_result = {"result": {"contents": []}}
        mock_cu_client.analyze_image_bytes.return_value = mock_ocr_result
        mock_cu_client.extract_markdown.return_value = None

        mock_llm_manager.complete_with_multiple_images.return_value = self.test_llm_response

        # Act
        result = self.service.analyze_single_image(
            self.test_image_path,
            self.test_analysis_prompt,
            self.test_site_id,
            ocr_enabled=True
        )

        # Assert
        self.assertEqual(result.status, "success")
        self.assertEqual(result.final_analysis, self.test_llm_response)

        # Verify prompt was NOT enhanced (no OCR text)
        call_args = mock_llm_manager.complete_with_multiple_images.call_args
        user_message = call_args.kwargs['user_message']
        self.assertEqual(user_message, self.test_analysis_prompt)
        self.assertNotIn("OCR-extracted text content", user_message)

    @patch('mcp_app.services.image_analysis_service.Image')
    @patch('mcp_app.services.image_analysis_service.ContentUnderstandingClient')
    @patch('mcp_app.services.llm_request_manager.LLMRequestManager.from_environment')
    def test_analyze_single_image_with_ocr_failure_continues(
        self, mock_llm_manager_class, mock_cu_client_class, mock_image_class
    ):
        """Test that image analysis continues even if OCR fails."""
        # Arrange
        mock_llm_manager = mock_llm_manager_class.return_value
        mock_cu_client = mock_cu_client_class.return_value

        # Mock PIL Image
        mock_img = MagicMock()
        mock_img.size = (1000, 800)
        mock_img.format = 'JPEG'
        mock_image_class.open.return_value = mock_img

        # Image exists, but cache (.md) does not
        self.mock_file_service.exists_at_path.side_effect = lambda path: not path.endswith('.md')
        self.mock_file_service.get_file.return_value = self.test_image_bytes

        # OCR fails with exception
        mock_cu_client.analyze_image_bytes.side_effect = Exception("OCR service unavailable")

        mock_llm_manager.complete_with_multiple_images.return_value = self.test_llm_response

        # Act
        result = self.service.analyze_single_image(
            self.test_image_path,
            self.test_analysis_prompt,
            self.test_site_id,
            ocr_enabled=True
        )

        # Assert - analysis should still succeed
        self.assertEqual(result.status, "success")
        self.assertEqual(result.final_analysis, self.test_llm_response)
        self.assertIsNone(result.error)

        # Verify LLM was still called with original prompt
        call_args = mock_llm_manager.complete_with_multiple_images.call_args
        user_message = call_args.kwargs['user_message']
        self.assertEqual(user_message, self.test_analysis_prompt)

    @patch('mcp_app.services.image_analysis_service.Image')
    @patch('mcp_app.services.image_analysis_service.ContentUnderstandingClient')
    @patch('mcp_app.services.llm_request_manager.LLMRequestManager.from_environment')
    def test_analyze_single_image_with_ocr_disabled(
        self, mock_llm_manager_class, mock_cu_client_class, mock_image_class
    ):
        """Test image analysis with OCR explicitly disabled."""
        # Arrange
        mock_llm_manager = mock_llm_manager_class.return_value

        # Mock PIL Image
        mock_img = MagicMock()
        mock_img.size = (1000, 800)
        mock_img.format = 'JPEG'
        mock_image_class.open.return_value = mock_img

        self.mock_file_service.exists_at_path.return_value = True
        self.mock_file_service.get_file.return_value = self.test_image_bytes
        mock_llm_manager.complete_with_multiple_images.return_value = self.test_llm_response

        # Act
        result = self.service.analyze_single_image(
            self.test_image_path,
            self.test_analysis_prompt,
            self.test_site_id,
            ocr_enabled=False
        )

        # Assert
        self.assertEqual(result.status, "success")

        # Verify OCR client was never instantiated
        mock_cu_client_class.assert_not_called()

    @patch('mcp_app.services.image_analysis_service.ContentUnderstandingClient')
    def test_extract_ocr_text_success(self, mock_cu_client_class):
        """Test successful OCR text extraction when no cache exists."""
        # Arrange
        mock_cu_client = mock_cu_client_class.return_value
        self.mock_file_service.exists_at_path.return_value = False  # No cache
        ocr_text = "# Document Title\n\nContent here"
        mock_ocr_result = {"result": {"contents": [{"markdown": ocr_text}]}}
        mock_cu_client.analyze_image_bytes.return_value = mock_ocr_result
        mock_cu_client.extract_markdown.return_value = ocr_text

        # Act
        result = self.service._extract_ocr_text(self.test_image_bytes, self.test_image_path)

        # Assert
        self.assertEqual(result, ocr_text)
        mock_cu_client.analyze_image_bytes.assert_called_once_with(self.test_image_bytes)
        mock_cu_client.extract_markdown.assert_called_once_with(mock_ocr_result)
        # Verify caching was attempted (save_file should be called with data, type, and path)
        expected_cache_path = "/path/to/test_image.md"
        self.mock_file_service.save_file.assert_called_once_with(
            ocr_text.encode('utf-8'), 'md', expected_cache_path
        )

    @patch('mcp_app.services.image_analysis_service.ContentUnderstandingClient')
    def test_extract_ocr_text_no_text_found(self, mock_cu_client_class):
        """Test OCR extraction when no text is found."""
        # Arrange
        mock_cu_client = mock_cu_client_class.return_value
        self.mock_file_service.exists_at_path.return_value = False  # No cache
        mock_ocr_result = {"result": {"contents": []}}
        mock_cu_client.analyze_image_bytes.return_value = mock_ocr_result
        mock_cu_client.extract_markdown.return_value = None

        # Act
        result = self.service._extract_ocr_text(self.test_image_bytes, self.test_image_path)

        # Assert
        self.assertIsNone(result)

    @patch('mcp_app.services.image_analysis_service.ContentUnderstandingClient')
    def test_extract_ocr_text_exception_returns_none(self, mock_cu_client_class):
        """Test that OCR extraction returns None on exception."""
        # Arrange
        mock_cu_client = mock_cu_client_class.return_value
        self.mock_file_service.exists_at_path.return_value = False  # No cache
        mock_cu_client.analyze_image_bytes.side_effect = Exception("Service error")

        # Act
        result = self.service._extract_ocr_text(self.test_image_bytes, self.test_image_path)

        # Assert
        self.assertIsNone(result)

    def test_extract_ocr_text_uses_cache_when_available(self):
        """Test that cached OCR text is loaded when available."""
        # Arrange
        cached_text = "# Cached Document\n\nThis is cached content"
        self.mock_file_service.exists_at_path.return_value = True
        self.mock_file_service.get_file.return_value = cached_text.encode('utf-8')

        # Act
        result = self.service._extract_ocr_text(self.test_image_bytes, self.test_image_path)

        # Assert
        self.assertEqual(result, cached_text)
        # Verify cache path was checked
        expected_cache_path = "/path/to/test_image.md"
        self.mock_file_service.exists_at_path.assert_called_once_with(expected_cache_path)
        self.mock_file_service.get_file.assert_called_once_with(expected_cache_path)

    def test_get_ocr_cache_path(self):
        """Test OCR cache path generation."""
        # Test with .jpg
        result = self.service._get_ocr_cache_path("/path/to/image.jpg")
        self.assertEqual(result, "/path/to/image.md")

        # Test with .png
        result = self.service._get_ocr_cache_path("/path/to/document.png")
        self.assertEqual(result, "/path/to/document.md")

        # Test with .jpeg
        result = self.service._get_ocr_cache_path("/path/to/photo.jpeg")
        self.assertEqual(result, "/path/to/photo.md")

    def test_convert_image_bytes_to_base64_jpg(self):
        """Test converting image bytes to base64 data URI for JPG."""
        # Arrange
        jpg_path = "/path/to/image.jpg"

        # Act
        result = self.service._convert_image_bytes_to_base64(self.test_image_bytes, jpg_path)

        # Assert
        expected_data_uri = f"data:image/jpeg;base64,{self.test_base64_encoded}"
        self.assertEqual(result, expected_data_uri)

    def test_convert_image_bytes_to_base64_png(self):
        """Test converting image bytes to base64 data URI for PNG."""
        # Arrange
        png_path = "/path/to/image.png"

        # Act
        result = self.service._convert_image_bytes_to_base64(self.test_image_bytes, png_path)

        # Assert
        expected_data_uri = f"data:image/png;base64,{self.test_base64_encoded}"
        self.assertEqual(result, expected_data_uri)


if __name__ == '__main__':
    unittest.main()
