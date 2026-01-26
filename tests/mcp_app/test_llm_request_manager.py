# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Tests for LLMRequestManager class.

This module contains unit tests for the LLMRequestManager class,
including basic initialization, method calls, and response parsing.
"""

from unittest.mock import Mock, patch

import pytest
from mcp_app.services.llm_request_manager import LLMRequestManager


class TestLLMRequestManagerInitialization:
    """Test suite for LLMRequestManager initialization."""

    def test_initialization_success(self):
        """Test successful initialization with valid parameters."""
        credential = Mock()
        manager = LLMRequestManager(
            endpoint="https://test.openai.azure.com/",
            api_version="2024-12-01-preview",
            credential=credential
        )

        assert manager.endpoint == "https://test.openai.azure.com/"
        assert manager.api_version == "2024-12-01-preview"
        assert manager.credential is credential
        assert manager._default_params == {}

    def test_initialization_with_model_params(self):
        """Test initialization with model parameters."""
        credential = Mock()
        model_params = {"temperature": 0.7, "max_tokens": 1000}
        manager = LLMRequestManager(
            endpoint="https://test.openai.azure.com/",
            api_version="2024-12-01-preview",
            credential=credential,
            model_params=model_params
        )

        assert manager._default_params == model_params

    def test_initialization_empty_endpoint_raises_error(self):
        """Test that empty endpoint raises ValueError."""
        credential = Mock()
        with pytest.raises(ValueError, match="Azure OpenAI endpoint not configured"):
            LLMRequestManager(endpoint="", api_version="2024-12-01-preview", credential=credential)

    def test_initialization_empty_api_version_raises_error(self):
        """Test that empty API version raises ValueError."""
        credential = Mock()
        with pytest.raises(ValueError, match="Azure OpenAI API version not configured"):
            LLMRequestManager(
                endpoint="https://test.openai.azure.com/",
                api_version="",
                credential=credential
            )

    @patch("mcp_app.services.llm_request_manager.load_llm_config")
    @patch.dict("os.environ", {
        "AZURE_OPENAI_ENDPOINT": "https://test.openai.azure.com/",
        "AZURE_OPENAI_API_VERSION": "2024-12-01-preview",
        "AZURE_OPENAI_MODEL_DEFAULT": "gpt-5"
    })
    def test_from_environment_success(self, mock_load_config):
        """Test creation from environment variables."""
        mock_load_config.return_value = {"temperature": 0.7, "max_tokens": 2000}
        credential = Mock()
        manager = LLMRequestManager.from_environment(credential)

        assert manager.endpoint == "https://test.openai.azure.com/"
        assert manager.api_version == "2024-12-01-preview"
        assert manager._default_params == {"temperature": 0.7, "max_tokens": 2000}
        mock_load_config.assert_called_once_with("gpt-5")

    @patch.dict("os.environ", {}, clear=True)
    def test_from_environment_missing_endpoint_raises_error(self):
        """Test that missing endpoint environment variable raises ValueError."""
        credential = Mock()
        with pytest.raises(ValueError, match="Azure OpenAI endpoint not configured"):
            LLMRequestManager.from_environment(credential)

    @patch.dict("os.environ", {
        "AZURE_OPENAI_ENDPOINT": "https://test.openai.azure.com/",
        "AZURE_OPENAI_API_VERSION": "",  # Explicitly empty to test missing API version
    }, clear=False)
    def test_from_environment_missing_api_version_raises_error(self):
        """Test that missing API version environment variable raises ValueError."""
        credential = Mock()
        # Remove API version if set by other tests
        import os
        os.environ.pop("AZURE_OPENAI_API_VERSION", None)
        with pytest.raises(ValueError, match="API version not configured"):
            LLMRequestManager.from_environment(credential)

    @patch("mcp_app.services.llm_request_manager.load_llm_config")
    @patch("mcp_app.services.llm_request_manager.DefaultAzureCredential")
    @patch.dict("os.environ", {
        "AZURE_OPENAI_ENDPOINT": "https://test.openai.azure.com/",
        "AZURE_OPENAI_API_VERSION": "2024-12-01-preview",
        "AZURE_OPENAI_MODEL_DEFAULT": "gpt-5"
    })
    def test_from_environment_auto_credential_default(self, mock_default_cred, mock_load_config):
        """Test auto credential creation with DefaultAzureCredential."""
        mock_load_config.return_value = {}
        mock_default_cred.return_value = Mock()
        manager = LLMRequestManager.from_environment()

        assert manager.endpoint == "https://test.openai.azure.com/"
        assert manager.api_version == "2024-12-01-preview"
        mock_default_cred.assert_called_once()

    @patch("mcp_app.services.llm_request_manager.load_llm_config")
    @patch("mcp_app.services.llm_request_manager.DefaultAzureCredential")
    @patch.dict("os.environ", {
        "AZURE_OPENAI_ENDPOINT": "https://test.openai.azure.com/",
        "AZURE_OPENAI_API_VERSION": "2024-12-01-preview",
        "AZURE_OPENAI_MODEL_DEFAULT": "gpt-5"
    })
    def test_from_environment_auto_credential_type(self, mock_default_cred, mock_load_config):
        """Test that auto-created credential is DefaultAzureCredential."""
        mock_load_config.return_value = {}
        mock_default_cred.return_value = Mock()
        manager = LLMRequestManager.from_environment()

        assert manager.endpoint == "https://test.openai.azure.com/"
        assert manager.api_version == "2024-12-01-preview"
        mock_default_cred.assert_called_once()

    @patch.dict("os.environ", {
        "AZURE_OPENAI_ENDPOINT": "https://test.openai.azure.com/"
    }, clear=True)
    def test_from_environment_auto_credential_missing_api_version_raises_error(self):
        """Test that missing API version env var raises error with auto credential."""
        with pytest.raises(ValueError, match="AZURE_OPENAI_API_VERSION"):
            LLMRequestManager.from_environment()

    @patch.dict("os.environ", {
        "AZURE_OPENAI_API_VERSION": "2024-12-01-preview"
    }, clear=True)
    def test_from_environment_auto_credential_missing_endpoint_raises_error(self):
        """Test that missing endpoint env var raises error with auto credential."""
        with pytest.raises(ValueError, match="Azure OpenAI endpoint not configured"):
            LLMRequestManager.from_environment()

    @patch("mcp_app.services.llm_request_manager.load_llm_config")
    @patch("mcp_app.services.llm_request_manager.DefaultAzureCredential")
    @patch.dict("os.environ", {
        "AZURE_OPENAI_ENDPOINT": "https://test.openai.azure.com/",
        "AZURE_OPENAI_API_VERSION": "2024-12-01-preview",
        "AZURE_OPENAI_MODEL_DEFAULT": "gpt-5"
    })
    def test_from_environment_auto_credential_creation_failure(self, mock_default_cred, mock_load_config):
        """Test that credential creation failures are properly wrapped."""
        mock_load_config.return_value = {}
        mock_default_cred.side_effect = Exception("Authentication failed")

        with pytest.raises(RuntimeError, match="Failed to create DefaultAzureCredential"):
            LLMRequestManager.from_environment()

    @patch.dict("os.environ", {
        "AZURE_OPENAI_ENDPOINT": "https://test.openai.azure.com",
        "AZURE_OPENAI_API_VERSION": "2024-12-01-preview"
    }, clear=True)
    def test_from_environment_missing_model_raises_error(self):
        """Test that missing model env var raises error."""
        credential = Mock()
        with pytest.raises(ValueError, match="Azure OpenAI model not configured"):
            LLMRequestManager.from_environment(credential)

    @patch("mcp_app.services.llm_request_manager.load_llm_config")
    @patch.dict("os.environ", {
        "AZURE_OPENAI_ENDPOINT": "https://test.openai.azure.com/",
        "AZURE_OPENAI_API_VERSION": "2024-12-01-preview",
        "AZURE_OPENAI_MODEL_IMAGE_ANALYSIS": "gpt-5"
    })
    def test_from_environment_custom_model_key(self, mock_load_config):
        """Test creation from environment with custom model key."""
        mock_load_config.return_value = {"temperature": 0.5}
        credential = Mock()
        manager = LLMRequestManager.from_environment(
            credential,
            model_key="AZURE_OPENAI_MODEL_IMAGE_ANALYSIS"
        )

        assert manager._default_params == {"temperature": 0.5}
        mock_load_config.assert_called_once_with("gpt-5")


class TestLLMRequestManagerResponseParsing:
    """Test suite for response parsing utilities."""

    def test_extract_text_content_string_response(self):
        """Test extraction of text from string content."""
        mock_response = Mock()
        mock_response.choices = [Mock()]
        mock_response.choices[0].message.content = "Hello, world!"

        result = LLMRequestManager.extract_text_content(mock_response)
        assert result == "Hello, world!"

    def test_extract_text_content_list_response(self):
        """Test extraction of text from list content."""
        mock_response = Mock()
        mock_response.choices = [Mock()]
        mock_response.choices[0].message.content = [
            {"type": "text", "text": "Hello"},
            {"type": "text", "text": ", world!"},
            {"type": "image", "data": "..."}  # Should be ignored
        ]

        result = LLMRequestManager.extract_text_content(mock_response)
        assert result == "Hello, world!"

    def test_extract_text_content_empty_choices(self):
        """Test extraction with no choices returns empty string."""
        mock_response = Mock()
        mock_response.choices = []

        result = LLMRequestManager.extract_text_content(mock_response)
        assert result == ""

    def test_extract_json_direct_parsing(self):
        """Test JSON extraction with direct valid JSON."""
        content = '{"key": "value", "number": 42}'
        result = LLMRequestManager.extract_json_from_response(content)

        assert result == {"key": "value", "number": 42}

    def test_extract_json_with_code_fence(self):
        """Test JSON extraction with markdown code fence."""
        content = '```json\n{"key": "value"}\n```'
        result = LLMRequestManager.extract_json_from_response(content)

        assert result == {"key": "value"}

    def test_extract_json_with_extra_text(self):
        """Test JSON extraction with surrounding text."""
        content = 'Here is the result: {"key": "value"} and that is all.'
        result = LLMRequestManager.extract_json_from_response(content)

        assert result == {"key": "value"}

    def test_extract_json_invalid_content_returns_none(self):
        """Test JSON extraction with invalid content returns None."""
        content = "This is not JSON at all"
        result = LLMRequestManager.extract_json_from_response(content)

        assert result is None

    def test_extract_json_empty_content_returns_none(self):
        """Test JSON extraction with empty content returns None."""
        result = LLMRequestManager.extract_json_from_response("")

        assert result is None


class TestLLMRequestManagerMethods:
    """Test suite for LLMRequestManager completion methods."""

    @pytest.fixture
    def mock_manager(self):
        """Create a mock LLMRequestManager for testing."""
        credential = Mock()
        manager = LLMRequestManager(
            endpoint="https://test.openai.azure.com/",
            api_version="2024-12-01-preview",
            credential=credential
        )
        manager.client = Mock()
        return manager

    @pytest.fixture
    def mock_manager_with_params(self):
        """Create a mock LLMRequestManager with default model parameters."""
        credential = Mock()
        model_params = {"temperature": 0.7, "max_tokens": 2000}
        manager = LLMRequestManager(
            endpoint="https://test.openai.azure.com/",
            api_version="2024-12-01-preview",
            credential=credential,
            model_params=model_params
        )
        manager.client = Mock()
        return manager

    def test_complete_simple(self, mock_manager):
        """Test simple completion method."""
        mock_response = Mock()
        mock_response.choices = [Mock()]
        mock_response.choices[0].message.content = "Response text"
        mock_manager.client.complete.return_value = mock_response

        result = mock_manager.complete_simple(
            user_message="Hello",
            system_message="You are helpful"
        )

        assert result == "Response text"
        mock_manager.client.complete.assert_called_once()
        call_args = mock_manager.client.complete.call_args
        assert len(call_args[1]["messages"]) == 2  # system + user

    def test_complete_with_model_params_merged(self, mock_manager_with_params):
        """Test that model parameters are merged into complete calls."""
        mock_response = Mock()
        mock_response.choices = [Mock()]
        mock_response.choices[0].message.content = "Response text"
        mock_manager_with_params.client.complete.return_value = mock_response

        result = mock_manager_with_params.complete_simple(user_message="Hello")

        assert result == "Response text"
        call_kwargs = mock_manager_with_params.client.complete.call_args[1]
        # Model params should be merged
        assert call_kwargs["temperature"] == 0.7
        assert call_kwargs["max_tokens"] == 2000

    def test_complete_kwargs_override_model_params(self, mock_manager_with_params):
        """Test that kwargs override model parameters."""
        mock_response = Mock()
        mock_response.choices = [Mock()]
        mock_response.choices[0].message.content = "Response text"
        mock_manager_with_params.client.complete.return_value = mock_response

        # Override model params with kwargs
        result = mock_manager_with_params.complete_simple(
            user_message="Hello",
            temperature=0.9,  # Override default 0.7
            max_tokens=500   # Override default 2000
        )

        assert result == "Response text"
        call_kwargs = mock_manager_with_params.client.complete.call_args[1]
        # Kwargs should override model params
        assert call_kwargs["temperature"] == 0.9
        assert call_kwargs["max_tokens"] == 500

    def test_typed_model_message_with_string(self):
        """Test typed model creation with string content."""
        from azure.ai.inference.models import (AssistantMessage, SystemMessage,
                                               UserMessage)

        # Test UserMessage
        user_msg = UserMessage("Hello")
        assert isinstance(user_msg, UserMessage)
        assert user_msg.content == "Hello"

        # Test SystemMessage
        system_msg = SystemMessage("You are helpful")
        assert isinstance(system_msg, SystemMessage)
        assert system_msg.content == "You are helpful"

        # Test AssistantMessage
        assistant_msg = AssistantMessage("I can help")
        assert isinstance(assistant_msg, AssistantMessage)
        assert assistant_msg.content == "I can help"

    def test_typed_model_message_with_complex_content(self):
        """Test typed model creation with complex content (text + images)."""
        from azure.ai.inference.models import (ImageContentItem, ImageUrl,
                                               TextContentItem, UserMessage)

        content_list = [
            TextContentItem(text="Hello"),
            ImageContentItem(image_url=ImageUrl(url="data:image/jpeg;base64,...")),
        ]
        msg = UserMessage(content=content_list)

        assert isinstance(msg, UserMessage)
        assert isinstance(msg.content, list)
        assert len(msg.content) == 2
        assert isinstance(msg.content[0], TextContentItem)
        assert msg.content[0].text == "Hello"
        assert isinstance(msg.content[1], ImageContentItem)
        assert msg.content[1].image_url.url == "data:image/jpeg;base64,..."


class TestLLMRequestManagerCompleteWithJsonResponse:
    """Test suite for JSON response completion."""

    @pytest.fixture
    def mock_manager(self):
        """Create a mock LLMRequestManager for testing."""
        credential = Mock()
        manager = LLMRequestManager(
            endpoint="https://test.openai.azure.com/",
            api_version="2024-12-01-preview",
            credential=credential
        )
        manager.client = Mock()
        return manager

    def test_complete_with_json_response_success(self, mock_manager):
        """Test successful JSON response completion."""
        mock_response = Mock()
        mock_response.choices = [Mock()]
        mock_response.choices[0].message.content = '{"result": "success"}'
        mock_manager.client.complete.return_value = mock_response

        result = mock_manager.complete_with_json_response(
            user_message="Give me JSON"
        )

        assert result == {"result": "success"}

    def test_complete_with_json_response_invalid_json_raises_error(self, mock_manager):
        """Test that invalid JSON response raises ValueError."""
        mock_response = Mock()
        mock_response.choices = [Mock()]
        mock_response.choices[0].message.content = "Not JSON"
        mock_manager.client.complete.return_value = mock_response

        with pytest.raises(ValueError, match="Could not extract valid JSON"):
            mock_manager.complete_with_json_response(user_message="Give me JSON")


class TestLLMRequestManagerCompleteWithStructuredOutput:
    """Test suite for structured output completion with JSON schema."""

    @pytest.fixture
    def mock_manager(self):
        """Create a mock LLMRequestManager for testing."""
        credential = Mock()
        manager = LLMRequestManager(
            endpoint="https://test.openai.azure.com/",
            api_version="2024-12-01-preview",
            credential=credential
        )
        manager.client = Mock()
        return manager

    def test_complete_with_structured_output_success(self, mock_manager):
        """Test successful structured output completion."""
        # Mock the response with valid JSON matching a schema
        mock_response = Mock()
        mock_response.choices = [Mock()]
        mock_response.choices[0].message.content = '{"title": "Chocolate Cake", "servings": 8}'
        mock_manager.client.complete.return_value = mock_response

        # Example schema (simplified)
        json_schema = {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "servings": {"type": "integer"}
            },
            "required": ["title", "servings"]
        }

        result = mock_manager.complete_with_structured_output(
            user_message="Give me a recipe",
            json_schema=json_schema,
            schema_name="Recipe_Schema",
            schema_description="A simple recipe schema"
        )

        assert result == {"title": "Chocolate Cake", "servings": 8}

        # Verify that complete was called with response_format parameter
        call_kwargs = mock_manager.client.complete.call_args[1]
        assert "response_format" in call_kwargs
        assert call_kwargs["response_format"].name == "Recipe_Schema"
        assert call_kwargs["response_format"].schema == json_schema
        assert call_kwargs["response_format"].description == "A simple recipe schema"
        assert call_kwargs["response_format"].strict is True

    def test_complete_with_structured_output_with_system_message(self, mock_manager):
        """Test structured output completion with system message."""
        mock_response = Mock()
        mock_response.choices = [Mock()]
        mock_response.choices[0].message.content = '{"color": "blue"}'
        mock_manager.client.complete.return_value = mock_response

        json_schema = {
            "type": "object",
            "properties": {"color": {"type": "string"}},
            "required": ["color"]
        }

        result = mock_manager.complete_with_structured_output(
            user_message="Pick a color",
            json_schema=json_schema,
            schema_name="Color_Schema",
            schema_description="A color schema",
            system_message="You are a color picker assistant."
        )

        assert result == {"color": "blue"}

    def test_complete_with_structured_output_invalid_json_raises_error(self, mock_manager):
        """Test that invalid JSON response raises ValueError."""
        mock_response = Mock()
        mock_response.choices = [Mock()]
        mock_response.choices[0].message.content = "Not valid JSON"
        mock_manager.client.complete.return_value = mock_response

        json_schema = {"type": "object", "properties": {}}

        with pytest.raises(ValueError, match="Model returned invalid JSON despite schema constraint"):
            mock_manager.complete_with_structured_output(
                user_message="Test",
                json_schema=json_schema,
                schema_name="Test_Schema",
                schema_description="Test schema"
            )

    def test_complete_with_structured_output_strict_false(self, mock_manager):
        """Test structured output with strict=False."""
        mock_response = Mock()
        mock_response.choices = [Mock()]
        mock_response.choices[0].message.content = '{"name": "test"}'
        mock_manager.client.complete.return_value = mock_response

        json_schema = {
            "type": "object",
            "properties": {"name": {"type": "string"}}
        }

        result = mock_manager.complete_with_structured_output(
            user_message="Test",
            json_schema=json_schema,
            schema_name="Test_Schema",
            schema_description="Test schema",
            strict=False
        )

        assert result == {"name": "test"}

        # Verify strict parameter was passed correctly
        call_kwargs = mock_manager.client.complete.call_args[1]
        assert call_kwargs["response_format"].strict is False


class TestLLMRequestManagerCompleteWithMultipleImagesWithStructuredOutput:
    """Test suite for complete_with_multiple_images_with_structured_output method."""

    @pytest.fixture
    def mock_manager(self):
        """Create a mock LLMRequestManager for testing."""
        credential = Mock()
        manager = LLMRequestManager(
            endpoint="https://test.openai.azure.com/",
            api_version="2024-12-01-preview",
            credential=credential
        )
        manager.client = Mock()
        return manager

    def test_complete_with_multiple_images_with_structured_output_success(self, mock_manager):
        """Test successful completion with multiple images and structured output."""
        mock_response = Mock()
        mock_response.choices = [Mock()]
        mock_response.choices[0].message.content = '{"pages": [{"number": 1, "title": "Page 1"}]}'
        mock_manager.client.complete.return_value = mock_response

        json_schema = {
            "type": "object",
            "properties": {
                "pages": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "number": {"type": "integer"},
                            "title": {"type": "string"}
                        }
                    }
                }
            }
        }

        result = mock_manager.complete_with_multiple_images_with_structured_output(
            user_message="Analyze these images",
            image_data_uris=["data:image/jpeg;base64,abc123", "data:image/jpeg;base64,def456"],
            json_schema=json_schema,
            schema_name="PageAnalysis_Schema",
            schema_description="Analysis of pages",
            system_message="You are an image analyzer."
        )

        assert result == {"pages": [{"number": 1, "title": "Page 1"}]}
        mock_manager.client.complete.assert_called_once()
