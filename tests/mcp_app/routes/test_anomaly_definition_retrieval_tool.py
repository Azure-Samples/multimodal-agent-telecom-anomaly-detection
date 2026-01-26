# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Tests for anomaly definition retrieval tool."""

import unittest
import json
from unittest.mock import patch
from mcp_app.routes.anomaly_definition_retrieval_tool import (
    get_anomaly_rule_information,
    _ANOMALY_ID_PROPERTY_NAME
)
from mcp_app.models import AnomalyRuleResponse


class TestGetAnomalyRuleInformation(unittest.TestCase):
    """Test suite for get_anomaly_rule_information function."""

    def setUp(self):
        """Set up test fixtures."""
        self.valid_anomaly_id = "ANOM1"
        self.invalid_anomaly_id = ""
        self.valid_context = json.dumps({
            "arguments": {
                _ANOMALY_ID_PROPERTY_NAME: self.valid_anomaly_id
            }
        })
        self.invalid_context = json.dumps({
            "arguments": {
                _ANOMALY_ID_PROPERTY_NAME: self.invalid_anomaly_id
            }
        })
        self.sample_markdown = "# Anomaly Rule ANOM1\n\nThis is a test rule."

    @patch("mcp_app.routes.anomaly_definition_retrieval_tool.anomaly_retrieval_service.get_anomaly_rule_content")
    def test_get_anomaly_rule_information_success(self, mock_get_content):
        """Test successful retrieval of anomaly rule information."""
        mock_response = AnomalyRuleResponse.success_response(
            anomaly_id=self.valid_anomaly_id,
            content=self.sample_markdown
        )
        mock_get_content.return_value = mock_response

        response = get_anomaly_rule_information(self.valid_context)
        data = json.loads(response)

        self.assertEqual(data["status"], "success")
        self.assertEqual(data["anomaly_id"], self.valid_anomaly_id)
        self.assertEqual(data["content"], self.sample_markdown)
        self.assertIsNone(data["error"])

    def test_get_anomaly_rule_information_missing_id(self):
        """Test error handling when anomaly_id is missing."""
        response = get_anomaly_rule_information(self.invalid_context)
        data = json.loads(response)

        self.assertEqual(data["status"], "error")
        self.assertIsNone(data["anomaly_id"])
        self.assertEqual(data["error"], "No 'anomaly_id' provided")

    @patch("mcp_app.routes.anomaly_definition_retrieval_tool.anomaly_retrieval_service.get_anomaly_rule_content")
    def test_get_anomaly_rule_information_not_found(self, mock_get_content):
        """Test error handling when anomaly rule file is not found."""
        mock_response = AnomalyRuleResponse.error_response(
            error_message=f"Anomaly rule '{self.valid_anomaly_id}' not found",
            anomaly_id=self.valid_anomaly_id
        )
        mock_get_content.return_value = mock_response

        response = get_anomaly_rule_information(self.valid_context)
        data = json.loads(response)

        self.assertEqual(data["status"], "error")
        self.assertEqual(data["anomaly_id"], self.valid_anomaly_id)
        self.assertIsNone(data["content"])
        self.assertIn("not found", data["error"])

    def test_get_anomaly_rule_information_invalid_json(self):
        """Test error handling when context contains invalid JSON."""
        invalid_json_context = "not valid json"

        response = get_anomaly_rule_information(invalid_json_context)
        data = json.loads(response)

        self.assertEqual(data["status"], "error")
        self.assertIsNone(data["anomaly_id"])
        self.assertIn("Invalid request format", data["error"])

    def test_get_anomaly_rule_information_missing_arguments_key(self):
        """Test error handling when 'arguments' key is missing from context."""
        context_without_args = json.dumps({"other_key": "value"})

        response = get_anomaly_rule_information(context_without_args)
        data = json.loads(response)

        self.assertEqual(data["status"], "error")
        self.assertIsNone(data["anomaly_id"])
        self.assertIn("Missing required field", data["error"])


if __name__ == "__main__":
    unittest.main()
