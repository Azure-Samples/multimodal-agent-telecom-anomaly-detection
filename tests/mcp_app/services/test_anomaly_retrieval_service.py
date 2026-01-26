# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Unit tests for AnomalyRetrievalService."""

import unittest
from unittest.mock import patch

from mcp_app.models import AnomalyRuleResponse
from mcp_app.services import AnomalyRetrievalService


class TestAnomalyRetrievalService(unittest.TestCase):
    """Test suite for AnomalyRetrievalService class."""

    def setUp(self):
        """Set up test fixtures."""
        self.service = AnomalyRetrievalService()
        self.anomaly_rule_id = "ANOM1"

    @patch("mcp_app.services.anomaly_retrieval_service.file_service")
    def test_get_anomaly_rule_content_success(self, mock_file_service):
        """Test successful retrieval of anomaly rule content."""
        markdown_content = "# Anomaly Rule 1\nThis is the content."
        mock_file_service.get_file.return_value = markdown_content.encode('utf-8')

        result = self.service.get_anomaly_rule_content(self.anomaly_rule_id)

        self.assertIsInstance(result, AnomalyRuleResponse)
        self.assertEqual(result.status, "success")
        self.assertEqual(result.content, markdown_content)
        self.assertEqual(result.anomaly_id, self.anomaly_rule_id)
        self.assertIsNone(result.error)
        mock_file_service.get_file.assert_called_once_with("ANOM1.md")

    @patch("mcp_app.services.anomaly_retrieval_service.file_service")
    def test_get_anomaly_rule_content_file_not_found(self, mock_file_service):
        """Test error handling when anomaly rule file is not found."""
        mock_file_service.get_file.side_effect = FileNotFoundError("File not found")

        result = self.service.get_anomaly_rule_content(self.anomaly_rule_id)

        self.assertIsInstance(result, AnomalyRuleResponse)
        self.assertEqual(result.status, "error")
        self.assertIsNone(result.content)
        self.assertEqual(result.anomaly_id, self.anomaly_rule_id)
        self.assertIn("not found", result.error)

    @patch("mcp_app.services.anomaly_retrieval_service.file_service")
    def test_get_anomaly_rule_content_invalid_encoding(self, mock_file_service):
        """Test error handling for invalid UTF-8 encoding."""
        mock_file_service.get_file.return_value = b'\xff\xfe'  # Invalid UTF-8

        result = self.service.get_anomaly_rule_content(self.anomaly_rule_id)

        self.assertIsInstance(result, AnomalyRuleResponse)
        self.assertEqual(result.status, "error")
        self.assertIsNone(result.content)
        self.assertEqual(result.anomaly_id, self.anomaly_rule_id)
        self.assertIn("encoding", result.error)

    @patch("mcp_app.services.anomaly_retrieval_service.file_service")
    def test_get_anomaly_rule_content_io_error(self, mock_file_service):
        """Test error handling for IO errors."""
        mock_file_service.get_file.side_effect = IOError("Read error")

        result = self.service.get_anomaly_rule_content(self.anomaly_rule_id)

        self.assertIsInstance(result, AnomalyRuleResponse)
        self.assertEqual(result.status, "error")
        self.assertIsNone(result.content)
        self.assertEqual(result.anomaly_id, self.anomaly_rule_id)
        self.assertIn("Error reading", result.error)

    @patch("mcp_app.services.anomaly_retrieval_service.file_service")
    def test_get_anomaly_rule_content_unexpected_error(self, mock_file_service):
        """Test error handling for unexpected exceptions."""
        mock_file_service.get_file.side_effect = RuntimeError("Unexpected error")

        result = self.service.get_anomaly_rule_content(self.anomaly_rule_id)

        self.assertIsInstance(result, AnomalyRuleResponse)
        self.assertEqual(result.status, "error")
        self.assertIsNone(result.content)
        self.assertEqual(result.anomaly_id, self.anomaly_rule_id)
        self.assertIn("Unexpected error", result.error)

    @patch("mcp_app.services.anomaly_retrieval_service.file_service")
    def test_get_anomaly_rule_content_constructs_correct_path(self, mock_file_service):
        """Test that the correct file path is constructed."""
        mock_file_service.get_file.return_value = b"# Test"

        self.service.get_anomaly_rule_content("ANOM2")

        mock_file_service.get_file.assert_called_once_with("ANOM2.md")


if __name__ == "__main__":
    unittest.main()
