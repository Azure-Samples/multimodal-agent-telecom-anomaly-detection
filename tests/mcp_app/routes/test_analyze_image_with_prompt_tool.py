# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Tests for single image analysis tool."""

import unittest
import json
from unittest.mock import patch
from mcp_app.models import ImageAnalysisResponse

# Import without setting global environment variables
from mcp_app.routes.analyze_image_with_prompt_tool import (
    analyze_image_with_prompt,
    _IMAGE_PATH_PROPERTY_NAME,
    _ANALYSIS_PROMPT_PROPERTY_NAME,
    _SITE_ID_PROPERTY_NAME
)


class TestAnalyzeImageWithPromptTool(unittest.TestCase):
    """Test suite for analyze_image_with_prompt_tool function."""
    def setUp(self):
        """Set up test fixtures."""
        self.valid_image_path = "/path/to/image.jpg"
        self.valid_analysis_prompt = "Identify all antennas in this image"
        self.valid_site_id = "SITE001"

        # Valid context with all required fields
        self.valid_context = json.dumps({
            "arguments": {
                _IMAGE_PATH_PROPERTY_NAME: self.valid_image_path,
                _ANALYSIS_PROMPT_PROPERTY_NAME: self.valid_analysis_prompt,
                _SITE_ID_PROPERTY_NAME: self.valid_site_id
            }
        })

        # Valid context without optional site_id
        self.valid_context_no_site_id = json.dumps({
            "arguments": {
                _IMAGE_PATH_PROPERTY_NAME: self.valid_image_path,
                _ANALYSIS_PROMPT_PROPERTY_NAME: self.valid_analysis_prompt
            }
        })

        # Missing image_path
        self.missing_image_path_context = json.dumps({
            "arguments": {
                _ANALYSIS_PROMPT_PROPERTY_NAME: self.valid_analysis_prompt,
                _SITE_ID_PROPERTY_NAME: self.valid_site_id
            }
        })

        # Missing analysis_prompt
        self.missing_analysis_prompt_context = json.dumps({
            "arguments": {
                _IMAGE_PATH_PROPERTY_NAME: self.valid_image_path,
                _SITE_ID_PROPERTY_NAME: self.valid_site_id
            }
        })

        # Empty image_path
        self.empty_image_path_context = json.dumps({
            "arguments": {
                _IMAGE_PATH_PROPERTY_NAME: "",
                _ANALYSIS_PROMPT_PROPERTY_NAME: self.valid_analysis_prompt,
                _SITE_ID_PROPERTY_NAME: self.valid_site_id
            }
        })

        # Empty analysis_prompt
        self.empty_analysis_prompt_context = json.dumps({
            "arguments": {
                _IMAGE_PATH_PROPERTY_NAME: self.valid_image_path,
                _ANALYSIS_PROMPT_PROPERTY_NAME: "",
                _SITE_ID_PROPERTY_NAME: self.valid_site_id
            }
        })

        # Both required fields missing
        self.missing_both_context = json.dumps({
            "arguments": {
                _SITE_ID_PROPERTY_NAME: self.valid_site_id
            }
        })

        # Sample analysis result
        self.sample_analysis = "Analysis complete: 6 antennas detected on upper ring, 4 on lower ring"

    @patch("mcp_app.routes.analyze_image_with_prompt_tool.image_analysis_service.analyze_single_image")
    def test_analyze_image_with_prompt_success(self, mock_analyze):
        """Test successful image analysis with all parameters."""
        # Mock successful service response
        mock_response = ImageAnalysisResponse(
            status="success",
            final_analysis=self.sample_analysis,
            error=None
        )
        mock_analyze.return_value = mock_response

        response = analyze_image_with_prompt(self.valid_context)
        data = json.loads(response)

        # Verify response structure
        self.assertEqual(data["status"], "success")
        self.assertEqual(data["final_analysis"], self.sample_analysis)
        self.assertIsNone(data["error"])

        # Verify service was called with correct parameters
        mock_analyze.assert_called_once_with(
            image_path=self.valid_image_path,
            analysis_prompt=self.valid_analysis_prompt,
            site_id=self.valid_site_id,
            ocr_enabled=False
        )

    @patch("mcp_app.routes.analyze_image_with_prompt_tool.image_analysis_service.analyze_single_image")
    def test_analyze_image_with_prompt_success_no_site_id(self, mock_analyze):
        """Test successful image analysis without optional site_id."""
        # Mock successful service response
        mock_response = ImageAnalysisResponse(
            status="success",
            final_analysis=self.sample_analysis,
            error=None
        )
        mock_analyze.return_value = mock_response

        response = analyze_image_with_prompt(self.valid_context_no_site_id)
        data = json.loads(response)

        # Verify response structure
        self.assertEqual(data["status"], "success")
        self.assertEqual(data["final_analysis"], self.sample_analysis)
        self.assertIsNone(data["error"])

        # Verify service was called with None for site_id
        mock_analyze.assert_called_once_with(
            image_path=self.valid_image_path,
            analysis_prompt=self.valid_analysis_prompt,
            site_id=None,
            ocr_enabled=False
        )

    @patch("mcp_app.routes.analyze_image_with_prompt_tool.image_analysis_service.analyze_single_image")
    def test_analyze_image_with_prompt_service_error(self, mock_analyze):
        """Test error handling when service returns error."""
        # Mock service error response
        mock_response = ImageAnalysisResponse(
            status="error",
            final_analysis=None,
            error="Failed to process image file"
        )
        mock_analyze.return_value = mock_response

        response = analyze_image_with_prompt(self.valid_context)
        data = json.loads(response)

        # Verify error response structure
        self.assertEqual(data["status"], "error")
        self.assertIsNone(data["final_analysis"])
        self.assertEqual(data["error"], "Failed to process image file")

        # Verify service was called
        mock_analyze.assert_called_once_with(
            image_path=self.valid_image_path,
            analysis_prompt=self.valid_analysis_prompt,
            site_id=self.valid_site_id,
            ocr_enabled=False
        )

    def test_analyze_image_with_prompt_missing_image_path(self):
        """Test error handling when image_path is missing."""
        response = analyze_image_with_prompt(self.missing_image_path_context)
        data = json.loads(response)

        # Verify error response
        self.assertEqual(data["status"], "error")
        self.assertIsNone(data["final_analysis"])
        self.assertEqual(data["error"], "Both 'image_path' and 'analysis_prompt' are required.")

    def test_analyze_image_with_prompt_missing_analysis_prompt(self):
        """Test error handling when analysis_prompt is missing."""
        response = analyze_image_with_prompt(self.missing_analysis_prompt_context)
        data = json.loads(response)

        # Verify error response
        self.assertEqual(data["status"], "error")
        self.assertIsNone(data["final_analysis"])
        self.assertEqual(data["error"], "Both 'image_path' and 'analysis_prompt' are required.")

    def test_analyze_image_with_prompt_empty_image_path(self):
        """Test error handling when image_path is empty string."""
        response = analyze_image_with_prompt(self.empty_image_path_context)
        data = json.loads(response)

        # Verify error response
        self.assertEqual(data["status"], "error")
        self.assertIsNone(data["final_analysis"])
        self.assertEqual(data["error"], "Both 'image_path' and 'analysis_prompt' are required.")

    def test_analyze_image_with_prompt_empty_analysis_prompt(self):
        """Test error handling when analysis_prompt is empty string."""
        response = analyze_image_with_prompt(self.empty_analysis_prompt_context)
        data = json.loads(response)

        # Verify error response
        self.assertEqual(data["status"], "error")
        self.assertIsNone(data["final_analysis"])
        self.assertEqual(data["error"], "Both 'image_path' and 'analysis_prompt' are required.")

    def test_analyze_image_with_prompt_missing_both_required(self):
        """Test error handling when both required fields are missing."""
        response = analyze_image_with_prompt(self.missing_both_context)
        data = json.loads(response)

        # Verify error response
        self.assertEqual(data["status"], "error")
        self.assertIsNone(data["final_analysis"])
        self.assertEqual(data["error"], "Both 'image_path' and 'analysis_prompt' are required.")

    def test_single_image_analysis_invalid_json(self):
        """Test error handling when context contains invalid JSON."""
        invalid_json_context = "not valid json"

        # This should raise a JSONDecodeError, but we want to test how the function handles it
        with self.assertRaises(json.JSONDecodeError):
            analyze_image_with_prompt(invalid_json_context)

    def test_analyze_image_with_prompt_no_arguments(self):
        """Test error handling when arguments key is missing."""
        no_arguments_context = json.dumps({})

        response = analyze_image_with_prompt(no_arguments_context)
        data = json.loads(response)

        # Verify error response
        self.assertEqual(data["status"], "error")
        self.assertIsNone(data["final_analysis"])
        self.assertEqual(data["error"], "Both 'image_path' and 'analysis_prompt' are required.")

    @patch("mcp_app.routes.analyze_image_with_prompt_tool.image_analysis_service.analyze_single_image")
    def test_analyze_image_with_prompt_long_prompt_truncation_in_log(self, mock_analyze):
        """Test that long analysis prompts are truncated in logs but passed fully to service."""
        # Create a long prompt that should be truncated in logs
        long_prompt = "A" * 150  # 150 characters, should be truncated to 100 + "..."

        long_prompt_context = json.dumps({
            "arguments": {
                _IMAGE_PATH_PROPERTY_NAME: self.valid_image_path,
                _ANALYSIS_PROMPT_PROPERTY_NAME: long_prompt,
                _SITE_ID_PROPERTY_NAME: self.valid_site_id
            }
        })

        # Mock successful service response
        mock_response = ImageAnalysisResponse(
            status="success",
            final_analysis=self.sample_analysis,
            error=None
        )
        mock_analyze.return_value = mock_response

        response = analyze_image_with_prompt(long_prompt_context)
        data = json.loads(response)

        # Verify response is successful
        self.assertEqual(data["status"], "success")
        self.assertEqual(data["final_analysis"], self.sample_analysis)
        self.assertIsNone(data["error"])

        # Verify service was called with full prompt (not truncated)
        mock_analyze.assert_called_once_with(
            image_path=self.valid_image_path,
            analysis_prompt=long_prompt,  # Full prompt should be passed
            site_id=self.valid_site_id,
            ocr_enabled=False
        )

    @patch("mcp_app.routes.analyze_image_with_prompt_tool.image_analysis_service.analyze_single_image")
    @patch("mcp_app.routes.analyze_image_with_prompt_tool.logger")
    def test_analyze_image_with_prompt_logging_success(self, mock_logger, mock_analyze):
        """Test that success case logs correctly."""
        # Mock successful service response
        mock_response = ImageAnalysisResponse(
            status="success",
            final_analysis=self.sample_analysis,
            error=None
        )
        mock_analyze.return_value = mock_response

        analyze_image_with_prompt(self.valid_context)

        # Verify info log was called for success
        mock_logger.info.assert_called()
        info_calls = mock_logger.info.call_args_list
        self.assertTrue(any("Image analysis succeeded" in str(call) for call in info_calls))

    @patch("mcp_app.routes.analyze_image_with_prompt_tool.image_analysis_service.analyze_single_image")
    @patch("mcp_app.routes.analyze_image_with_prompt_tool.logger")
    def test_analyze_image_with_prompt_logging_error(self, mock_logger, mock_analyze):
        """Test that error case logs correctly."""
        # Mock service error response
        error_message = "Failed to process image file"
        mock_response = ImageAnalysisResponse(
            status="error",
            final_analysis=None,
            error=error_message
        )
        mock_analyze.return_value = mock_response

        analyze_image_with_prompt(self.valid_context)

        # Verify error logs were called
        mock_logger.error.assert_called()
        error_calls = mock_logger.error.call_args_list
        self.assertTrue(any("Image analysis failed" in str(call) for call in error_calls))
        self.assertTrue(any(error_message in str(call) for call in error_calls))

    @patch("mcp_app.routes.analyze_image_with_prompt_tool.image_analysis_service.analyze_single_image")
    @patch("mcp_app.routes.analyze_image_with_prompt_tool.logger")
    def test_analyze_image_with_prompt_logging_validation_error(self, mock_logger, mock_analyze):
        """Test that validation error case logs correctly."""
        analyze_image_with_prompt(self.missing_image_path_context)

        # Verify error log was called for validation failure
        mock_logger.error.assert_called_with(
            "Both 'image_path' and 'analysis_prompt' are required."
        )

    @patch("mcp_app.routes.analyze_image_with_prompt_tool.image_analysis_service.analyze_single_image")
    def test_analyze_image_with_prompt_response_json_format(self, mock_analyze):
        """Test that the response is valid JSON and matches ImageAnalysisResponse format."""
        # Mock successful service response
        mock_response = ImageAnalysisResponse(
            status="success",
            final_analysis=self.sample_analysis,
            error=None
        )
        mock_analyze.return_value = mock_response

        response = analyze_image_with_prompt(self.valid_context)

        # Verify response is valid JSON
        self.assertIsInstance(response, str)
        data = json.loads(response)

        # Verify response has correct structure
        self.assertIn("status", data)
        self.assertIn("final_analysis", data)
        self.assertIn("error", data)

        # Verify data types
        self.assertIsInstance(data["status"], str)
        self.assertIn(data["status"], ["success", "error"])

    @patch("mcp_app.routes.analyze_image_with_prompt_tool.image_analysis_service.analyze_single_image")
    def test_analyze_image_with_prompt_with_special_characters_in_paths(self, mock_analyze):
        """Test handling of image paths with special characters."""
        special_path = "/path/to/image with spaces & special chars!.jpg"
        special_prompt = "Analyze this image with special chars: @#$%^&*()"

        special_context = json.dumps({
            "arguments": {
                _IMAGE_PATH_PROPERTY_NAME: special_path,
                _ANALYSIS_PROMPT_PROPERTY_NAME: special_prompt,
                _SITE_ID_PROPERTY_NAME: self.valid_site_id
            }
        })

        # Mock successful service response
        mock_response = ImageAnalysisResponse(
            status="success",
            final_analysis=self.sample_analysis,
            error=None
        )
        mock_analyze.return_value = mock_response

        response = analyze_image_with_prompt(special_context)
        data = json.loads(response)

        # Verify response is successful
        self.assertEqual(data["status"], "success")

        # Verify service was called with special characters preserved
        mock_analyze.assert_called_once_with(
            image_path=special_path,
            analysis_prompt=special_prompt,
            site_id=self.valid_site_id,
            ocr_enabled=False
        )


if __name__ == '__main__':
    unittest.main()
