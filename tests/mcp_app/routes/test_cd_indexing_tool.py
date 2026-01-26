# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Tests for CD indexing MCP tool.

This module contains unit tests for the get_construction_design_pdf_drawing_index
MCP tool function, including argument parsing, error handling, and service integration.
"""

import json
from unittest.mock import patch

from mcp_app.routes.cd_indexing_tool import (
    _PDF_PATH_PROPERTY_NAME, _SITE_ID_PROPERTY_NAME,
    get_construction_design_pdf_drawing_index,
    tool_properties_cd_indexing_json)


class TestToolPropertiesConfiguration:
    """Test suite for tool properties configuration."""

    def test_tool_properties_configuration(self):
        """Test that tool properties are properly configured."""
        properties = json.loads(tool_properties_cd_indexing_json)
        assert isinstance(properties, list)
        assert len(properties) == 2

        # Verify pdf_path property
        pdf_path_prop = next((p for p in properties if p["propertyName"] == _PDF_PATH_PROPERTY_NAME), None)
        assert pdf_path_prop is not None
        assert pdf_path_prop["required"] is True
        assert pdf_path_prop["propertyType"] == "string"

        # Verify site_id property
        site_id_prop = next((p for p in properties if p["propertyName"] == _SITE_ID_PROPERTY_NAME), None)
        assert site_id_prop is not None
        assert site_id_prop["required"] is False
        assert site_id_prop["propertyType"] == "string"


class TestGetConstructionDesignPdfDrawingIndex:
    """Test suite for get_construction_design_pdf_drawing_index function."""

    @patch("mcp_app.routes.cd_indexing_tool.CDAnalyzeService")
    def test_successful_indexing(self, mock_analyzer_class):
        """Test successful PDF indexing with multi-page results."""
        # Setup mock instance
        mock_analyzer = mock_analyzer_class.return_value
        mock_result = {
            "drawing_index": [
                {"page_number": 1, "sheet_number": "T-1", "category": "Title Page", "confidence_level": 0.95},
                {"page_number": 2, "sheet_number": "A-1", "category": "Antenna Plan Diagram", "confidence_level": 0.90}
            ]
        }
        mock_analyzer.get_CD_pdf_drawing_index.return_value = mock_result

        # Create context JSON
        context_json = json.dumps({
            "arguments": {
                _PDF_PATH_PROPERTY_NAME: "/tmp/test/cd.pdf",
                _SITE_ID_PROPERTY_NAME: "SITE001"
            }
        })

        # Execute
        result = get_construction_design_pdf_drawing_index(context_json)

        # Verify
        assert "drawing_index" in result
        assert len(result["drawing_index"]) == 2
        assert result["drawing_index"][0]["sheet_number"] == "T-1"
        mock_analyzer.get_CD_pdf_drawing_index.assert_called_once_with("/tmp/test/cd.pdf", "SITE001")

    @patch("mcp_app.routes.cd_indexing_tool.CDAnalyzeService")
    def test_partial_failure_with_warnings(self, mock_analyzer_class):
        """Test handling of partial failures with warnings."""
        # Setup mock instance
        mock_analyzer = mock_analyzer_class.return_value
        mock_result = {
            "drawing_index": [
                {"page_number": 1, "sheet_number": "T-1", "category": "Title Page", "confidence_level": 0.95},
                {"page_number": 2, "sheet_number": None, "category": "extraction_failed", "confidence_level": None}
            ],
            "warnings": ["Page 2 marked as extraction_failed"]
        }
        mock_analyzer.get_CD_pdf_drawing_index.return_value = mock_result

        context_json = json.dumps({
            "arguments": {
                _PDF_PATH_PROPERTY_NAME: "/tmp/test/cd.pdf",
                _SITE_ID_PROPERTY_NAME: "TEST_SITE"
            }
        })

        # Execute
        result = get_construction_design_pdf_drawing_index(context_json)

        # Verify
        assert "drawing_index" in result
        assert "warnings" in result
        assert len(result["warnings"]) == 1

    @patch("mcp_app.routes.cd_indexing_tool.CDAnalyzeService")
    def test_service_error_handling(self, mock_analyzer_class):
        """Test error handling when service raises exceptions."""
        # Setup mock instance to raise FileNotFoundError
        mock_analyzer = mock_analyzer_class.return_value
        mock_analyzer.get_CD_pdf_drawing_index.side_effect = FileNotFoundError(
            "PDF file cannot be found: /tmp/nonexistent/cd.pdf"
        )

        context_json = json.dumps({
            "arguments": {
                _PDF_PATH_PROPERTY_NAME: "/tmp/nonexistent/cd.pdf",
                _SITE_ID_PROPERTY_NAME: "TEST_SITE"
            }
        })

        # Execute
        result = get_construction_design_pdf_drawing_index(context_json)

        # Verify error response
        assert "error" in result
        assert "CD pdf drawing pages indexing failed" in result["error"]

    def test_input_validation_errors(self):
        """Test input validation for invalid JSON and missing arguments."""
        # Test invalid JSON
        result = get_construction_design_pdf_drawing_index("not valid json")
        assert "error" in result
        assert "Invalid JSON context" in result["error"]

        # Test missing pdf_path
        context_json = json.dumps({
            "arguments": {
                _SITE_ID_PROPERTY_NAME: "TEST_SITE"
            }
        })
        result = get_construction_design_pdf_drawing_index(context_json)
        assert "error" in result

        # Test malformed context structure
        context_json = json.dumps({
            "pdf_path": "/tmp/test/cd.pdf",
            "site_id": "TEST_SITE"
        })
        result = get_construction_design_pdf_drawing_index(context_json)
        assert "error" in result
