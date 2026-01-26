# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Unit tests for ContentUnderstandingClient."""

import os
from pathlib import Path
from unittest.mock import Mock, patch, mock_open

import pytest
import requests

from mcp_app.services.content_understanding_client import ContentUnderstandingClient


class TestContentUnderstandingClientInit:
    """Test suite for ContentUnderstandingClient initialization."""

    def test_init_with_explicit_credentials(self):
        """Test initialization with explicitly provided credentials."""
        client = ContentUnderstandingClient(
            endpoint="https://test.services.ai.azure.com",
            subscription_key="test-key-123"
        )

        assert client._endpoint == "https://test.services.ai.azure.com"
        assert client._subscription_key == "test-key-123"
        assert client._api_version == "2025-05-01-preview"
        assert client._timeout == 30

    def test_init_with_environment_variables(self):
        """Test initialization using environment variables."""
        with patch.dict(os.environ, {
            "AZURE_AI_CONTENT_UNDERSTANDING_ENDPOINT": "https://env-test.services.ai.azure.com",
            "AZURE_AI_CONTENT_UNDERSTANDING_KEY": "env-test-key"
        }):
            client = ContentUnderstandingClient()

            assert client._endpoint == "https://env-test.services.ai.azure.com"
            assert client._subscription_key == "env-test-key"

    def test_init_strips_trailing_slash_from_endpoint(self):
        """Test that trailing slashes are removed from endpoint URL."""
        client = ContentUnderstandingClient(
            endpoint="https://test.services.ai.azure.com/",
            subscription_key="test-key"
        )

        assert client._endpoint == "https://test.services.ai.azure.com"

    def test_init_with_custom_api_version(self):
        """Test initialization with custom API version."""
        client = ContentUnderstandingClient(
            endpoint="https://test.services.ai.azure.com",
            subscription_key="test-key",
            api_version="2024-01-01"
        )

        assert client._api_version == "2024-01-01"

    def test_init_with_custom_timeout(self):
        """Test initialization with custom timeout."""
        client = ContentUnderstandingClient(
            endpoint="https://test.services.ai.azure.com",
            subscription_key="test-key",
            timeout=60
        )

        assert client._timeout == 60

    def test_init_missing_endpoint_raises_error(self):
        """Test that missing endpoint raises ValueError."""
        with patch.dict(os.environ, {}, clear=True):
            with pytest.raises(ValueError, match="endpoint is required"):
                ContentUnderstandingClient(subscription_key="test-key")

    def test_init_missing_subscription_key_raises_error(self):
        """Test that missing subscription key raises ValueError."""
        with patch.dict(os.environ, {}, clear=True):
            with pytest.raises(ValueError, match="subscription key is required"):
                ContentUnderstandingClient(endpoint="https://test.services.ai.azure.com")

    def test_init_sets_headers_correctly(self):
        """Test that headers are set correctly with subscription key."""
        client = ContentUnderstandingClient(
            endpoint="https://test.services.ai.azure.com",
            subscription_key="test-key-123"
        )

        assert client._headers == {
            "Ocp-Apim-Subscription-Key": "test-key-123"
        }


class TestContentUnderstandingClientAnalyzeUrl:
    """Test suite for URL building methods."""

    def test_get_analyze_url_default_analyzer(self):
        """Test analyze URL construction with default analyzer."""
        client = ContentUnderstandingClient(
            endpoint="https://test.services.ai.azure.com",
            subscription_key="test-key"
        )

        url = client._get_analyze_url("prebuilt-documentAnalyzer")

        assert url == (
            "https://test.services.ai.azure.com/contentunderstanding/analyzers/"
            "prebuilt-documentAnalyzer:analyze?api-version=2025-05-01-preview"
        )

    def test_get_analyze_url_custom_analyzer(self):
        """Test analyze URL construction with custom analyzer."""
        client = ContentUnderstandingClient(
            endpoint="https://test.services.ai.azure.com",
            subscription_key="test-key"
        )

        url = client._get_analyze_url("custom-analyzer-123")

        assert url == (
            "https://test.services.ai.azure.com/contentunderstanding/analyzers/"
            "custom-analyzer-123:analyze?api-version=2025-05-01-preview"
        )

    def test_get_analyze_url_custom_api_version(self):
        """Test analyze URL construction with custom API version."""
        client = ContentUnderstandingClient(
            endpoint="https://test.services.ai.azure.com",
            subscription_key="test-key",
            api_version="2024-01-01"
        )

        url = client._get_analyze_url("prebuilt-documentAnalyzer")

        assert "api-version=2024-01-01" in url


class TestContentUnderstandingClientAnalyzeImage:
    """Test suite for analyze_image method."""

    @patch('mcp_app.services.content_understanding_client.Path')
    @patch.object(ContentUnderstandingClient, '_submit_analysis')
    @patch.object(ContentUnderstandingClient, '_poll_for_result')
    def test_analyze_image_success(self, mock_poll, mock_submit, mock_path_class):
        """Test successful image analysis."""
        # Setup mocks
        mock_path_instance = Mock()
        mock_path_instance.exists.return_value = True
        mock_path_class.return_value = mock_path_instance

        mock_submit.return_value = "https://operation-location"
        mock_result = {"status": "Succeeded", "result": {"contents": []}}
        mock_poll.return_value = mock_result

        client = ContentUnderstandingClient(
            endpoint="https://test.services.ai.azure.com",
            subscription_key="test-key"
        )

        result = client.analyze_image("test_image.png")

        assert result == mock_result
        mock_path_instance.exists.assert_called_once()
        mock_submit.assert_called_once()
        mock_poll.assert_called_once_with(
            "https://operation-location",
            polling_interval=2,
            timeout=180
        )

    @patch('mcp_app.services.content_understanding_client.Path')
    def test_analyze_image_file_not_found(self, mock_path_class):
        """Test that FileNotFoundError is raised for missing file."""
        mock_path_instance = Mock()
        mock_path_instance.exists.return_value = False
        mock_path_class.return_value = mock_path_instance

        client = ContentUnderstandingClient(
            endpoint="https://test.services.ai.azure.com",
            subscription_key="test-key"
        )

        with pytest.raises(FileNotFoundError, match="Image file not found"):
            client.analyze_image("nonexistent.png")

    @patch('mcp_app.services.content_understanding_client.Path')
    @patch.object(ContentUnderstandingClient, '_submit_analysis')
    @patch.object(ContentUnderstandingClient, '_poll_for_result')
    def test_analyze_image_custom_analyzer(self, mock_poll, mock_submit, mock_path_class):
        """Test image analysis with custom analyzer ID."""
        mock_path_instance = Mock()
        mock_path_instance.exists.return_value = True
        mock_path_class.return_value = mock_path_instance

        mock_submit.return_value = "https://operation-location"
        mock_poll.return_value = {"status": "Succeeded"}

        client = ContentUnderstandingClient(
            endpoint="https://test.services.ai.azure.com",
            subscription_key="test-key"
        )

        client.analyze_image("test.png", analyzer_id="custom-analyzer")

        mock_submit.assert_called_once()
        call_args = mock_submit.call_args
        assert call_args[0][1] == "custom-analyzer"

    @patch('mcp_app.services.content_understanding_client.Path')
    @patch.object(ContentUnderstandingClient, '_submit_analysis')
    @patch.object(ContentUnderstandingClient, '_poll_for_result')
    def test_analyze_image_custom_timeouts(self, mock_poll, mock_submit, mock_path_class):
        """Test image analysis with custom polling and timeout values."""
        mock_path_instance = Mock()
        mock_path_instance.exists.return_value = True
        mock_path_class.return_value = mock_path_instance

        mock_submit.return_value = "https://operation-location"
        mock_poll.return_value = {"status": "Succeeded"}

        client = ContentUnderstandingClient(
            endpoint="https://test.services.ai.azure.com",
            subscription_key="test-key"
        )

        client.analyze_image(
            "test.png",
            polling_interval=5,
            operation_timeout=300
        )

        mock_poll.assert_called_once_with(
            "https://operation-location",
            polling_interval=5,
            timeout=300
        )


class TestContentUnderstandingClientAnalyzeImageBytes:
    """Test suite for analyze_image_bytes method."""

    @patch.object(ContentUnderstandingClient, '_submit_analysis_bytes')
    @patch.object(ContentUnderstandingClient, '_poll_for_result')
    def test_analyze_image_bytes_success(self, mock_poll, mock_submit):
        """Test successful image bytes analysis."""
        mock_submit.return_value = "https://operation-location"
        mock_result = {"status": "Succeeded", "result": {"contents": []}}
        mock_poll.return_value = mock_result

        client = ContentUnderstandingClient(
            endpoint="https://test.services.ai.azure.com",
            subscription_key="test-key"
        )

        image_data = b"fake-image-data"
        result = client.analyze_image_bytes(image_data)

        assert result == mock_result
        mock_submit.assert_called_once_with(image_data, "prebuilt-documentAnalyzer")
        mock_poll.assert_called_once()

    @patch.object(ContentUnderstandingClient, '_submit_analysis_bytes')
    @patch.object(ContentUnderstandingClient, '_poll_for_result')
    def test_analyze_image_bytes_custom_analyzer(self, mock_poll, mock_submit):
        """Test image bytes analysis with custom analyzer."""
        mock_submit.return_value = "https://operation-location"
        mock_poll.return_value = {"status": "Succeeded"}

        client = ContentUnderstandingClient(
            endpoint="https://test.services.ai.azure.com",
            subscription_key="test-key"
        )

        client.analyze_image_bytes(b"data", analyzer_id="custom-analyzer")

        mock_submit.assert_called_once_with(b"data", "custom-analyzer")


class TestContentUnderstandingClientSubmitAnalysis:
    """Test suite for _submit_analysis and _submit_analysis_bytes methods."""

    @patch('mcp_app.services.content_understanding_client.requests.post')
    def test_submit_analysis_bytes_success(self, mock_post):
        """Test successful submission of analysis request."""
        mock_response = Mock()
        mock_response.headers = {"Operation-Location": "https://operation-url"}
        mock_post.return_value = mock_response

        client = ContentUnderstandingClient(
            endpoint="https://test.services.ai.azure.com",
            subscription_key="test-key"
        )

        image_data = b"fake-image-data"
        operation_location = client._submit_analysis_bytes(image_data, "prebuilt-documentAnalyzer")

        assert operation_location == "https://operation-url"
        mock_post.assert_called_once()
        call_kwargs = mock_post.call_args[1]
        assert call_kwargs["headers"]["Content-Type"] == "application/octet-stream"
        assert call_kwargs["headers"]["Ocp-Apim-Subscription-Key"] == "test-key"
        assert call_kwargs["data"] == image_data

    @patch('mcp_app.services.content_understanding_client.requests.post')
    def test_submit_analysis_bytes_missing_operation_location(self, mock_post):
        """Test that ValueError is raised when Operation-Location header is missing."""
        mock_response = Mock()
        mock_response.headers = {}
        mock_post.return_value = mock_response

        client = ContentUnderstandingClient(
            endpoint="https://test.services.ai.azure.com",
            subscription_key="test-key"
        )

        with pytest.raises(ValueError, match="Operation-Location header not found"):
            client._submit_analysis_bytes(b"data", "prebuilt-documentAnalyzer")

    @patch('mcp_app.services.content_understanding_client.requests.post')
    def test_submit_analysis_bytes_http_error(self, mock_post):
        """Test that HTTP errors are raised properly."""
        mock_response = Mock()
        mock_response.raise_for_status.side_effect = requests.exceptions.HTTPError("500 Server Error")
        mock_post.return_value = mock_response

        client = ContentUnderstandingClient(
            endpoint="https://test.services.ai.azure.com",
            subscription_key="test-key"
        )

        with pytest.raises(requests.exceptions.HTTPError):
            client._submit_analysis_bytes(b"data", "prebuilt-documentAnalyzer")

    @patch.object(ContentUnderstandingClient, '_submit_analysis_bytes')
    def test_submit_analysis_reads_file(self, mock_submit_bytes):
        """Test that _submit_analysis reads file and calls _submit_analysis_bytes."""
        mock_submit_bytes.return_value = "https://operation-location"

        client = ContentUnderstandingClient(
            endpoint="https://test.services.ai.azure.com",
            subscription_key="test-key"
        )

        # Create a mock Path object with proper file handle
        mock_file_handle = mock_open(read_data=b"file-content")()
        image_path = Mock(spec=Path)
        image_path.open.return_value = mock_file_handle

        result = client._submit_analysis(image_path, "prebuilt-documentAnalyzer")

        assert result == "https://operation-location"
        image_path.open.assert_called_once_with("rb")
        mock_submit_bytes.assert_called_once_with(b"file-content", "prebuilt-documentAnalyzer")


class TestContentUnderstandingClientPollForResult:
    """Test suite for _poll_for_result method."""

    @patch('mcp_app.services.content_understanding_client.requests.get')
    @patch('mcp_app.services.content_understanding_client.time.sleep')
    def test_poll_for_result_immediate_success(self, mock_sleep, mock_get):
        """Test polling that succeeds immediately."""
        mock_response = Mock()
        mock_response.json.return_value = {
            "status": "Succeeded",
            "result": {"contents": []}
        }
        mock_get.return_value = mock_response

        client = ContentUnderstandingClient(
            endpoint="https://test.services.ai.azure.com",
            subscription_key="test-key"
        )

        result = client._poll_for_result(
            "https://operation-location",
            polling_interval=2,
            timeout=180
        )

        assert result["status"] == "Succeeded"
        mock_get.assert_called_once()
        mock_sleep.assert_not_called()

    @patch('mcp_app.services.content_understanding_client.requests.get')
    @patch('mcp_app.services.content_understanding_client.time.sleep')
    def test_poll_for_result_after_multiple_attempts(self, mock_sleep, mock_get):
        """Test polling that succeeds after multiple attempts."""
        responses = [
            {"status": "Running"},
            {"status": "Running"},
            {"status": "Succeeded", "result": {"contents": []}}
        ]

        mock_response = Mock()
        mock_response.json.side_effect = responses
        mock_get.return_value = mock_response

        client = ContentUnderstandingClient(
            endpoint="https://test.services.ai.azure.com",
            subscription_key="test-key"
        )

        result = client._poll_for_result(
            "https://operation-location",
            polling_interval=1,
            timeout=180
        )

        assert result["status"] == "Succeeded"
        assert mock_get.call_count == 3
        assert mock_sleep.call_count == 2

    @patch('mcp_app.services.content_understanding_client.requests.get')
    @patch('mcp_app.services.content_understanding_client.time.sleep')
    def test_poll_for_result_failure(self, mock_sleep, mock_get):
        """Test polling when operation fails."""
        mock_response = Mock()
        mock_response.json.return_value = {
            "status": "Failed",
            "error": {"message": "Analysis failed", "code": "InvalidImage"}
        }
        mock_get.return_value = mock_response

        client = ContentUnderstandingClient(
            endpoint="https://test.services.ai.azure.com",
            subscription_key="test-key"
        )

        with pytest.raises(RuntimeError, match="Analysis operation failed"):
            client._poll_for_result(
                "https://operation-location",
                polling_interval=1,
                timeout=180
            )

    @patch('mcp_app.services.content_understanding_client.requests.get')
    @patch('mcp_app.services.content_understanding_client.time.sleep')
    @patch('mcp_app.services.content_understanding_client.time.time')
    def test_poll_for_result_timeout(self, mock_time, mock_sleep, mock_get):
        """Test polling timeout."""
        # Simulate time passing
        mock_time.side_effect = [0, 0, 91, 182]  # Start, check1, check2 (exceeds 180s timeout)

        mock_response = Mock()
        mock_response.json.return_value = {"status": "Running"}
        mock_get.return_value = mock_response

        client = ContentUnderstandingClient(
            endpoint="https://test.services.ai.azure.com",
            subscription_key="test-key"
        )

        with pytest.raises(TimeoutError, match="did not complete within 180 seconds"):
            client._poll_for_result(
                "https://operation-location",
                polling_interval=1,
                timeout=180
            )

    @patch('mcp_app.services.content_understanding_client.requests.get')
    def test_poll_for_result_http_error(self, mock_get):
        """Test polling when HTTP request fails."""
        mock_response = Mock()
        mock_response.raise_for_status.side_effect = requests.exceptions.HTTPError("404 Not Found")
        mock_get.return_value = mock_response

        client = ContentUnderstandingClient(
            endpoint="https://test.services.ai.azure.com",
            subscription_key="test-key"
        )

        with pytest.raises(requests.exceptions.HTTPError):
            client._poll_for_result(
                "https://operation-location",
                polling_interval=1,
                timeout=180
            )


class TestContentUnderstandingClientExtractMarkdown:
    """Test suite for extract_markdown method."""

    def test_extract_markdown_success(self):
        """Test successful markdown extraction."""
        client = ContentUnderstandingClient(
            endpoint="https://test.services.ai.azure.com",
            subscription_key="test-key"
        )

        result = {
            "status": "Succeeded",
            "result": {
                "contents": [
                    {
                        "markdown": "# Test Document\n\nThis is test content.",
                        "fields": {}
                    }
                ]
            }
        }

        markdown = client.extract_markdown(result)

        assert markdown == "# Test Document\n\nThis is test content."

    def test_extract_markdown_empty_contents(self):
        """Test markdown extraction with empty contents array."""
        client = ContentUnderstandingClient(
            endpoint="https://test.services.ai.azure.com",
            subscription_key="test-key"
        )

        result = {
            "status": "Succeeded",
            "result": {
                "contents": []
            }
        }

        markdown = client.extract_markdown(result)

        assert markdown is None

    def test_extract_markdown_missing_markdown_field(self):
        """Test markdown extraction when markdown field is missing."""
        client = ContentUnderstandingClient(
            endpoint="https://test.services.ai.azure.com",
            subscription_key="test-key"
        )

        result = {
            "status": "Succeeded",
            "result": {
                "contents": [
                    {
                        "fields": {}
                    }
                ]
            }
        }

        markdown = client.extract_markdown(result)

        assert markdown is None

    def test_extract_markdown_missing_result_key(self):
        """Test markdown extraction when result key is missing."""
        client = ContentUnderstandingClient(
            endpoint="https://test.services.ai.azure.com",
            subscription_key="test-key"
        )

        result = {
            "status": "Succeeded"
        }

        markdown = client.extract_markdown(result)

        assert markdown is None

    def test_extract_markdown_invalid_structure(self):
        """Test markdown extraction with completely invalid structure."""
        client = ContentUnderstandingClient(
            endpoint="https://test.services.ai.azure.com",
            subscription_key="test-key"
        )

        result = None

        markdown = client.extract_markdown(result)

        assert markdown is None
