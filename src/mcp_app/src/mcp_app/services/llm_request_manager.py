# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""LLM Request Manager for Azure OpenAI interactions.

This module provides a centralized interface for making requests to Azure OpenAI
models using the ChatCompletionsClient from azure.ai.inference. It abstracts
common patterns for chat completions, vision analysis, and response parsing.
"""

from __future__ import annotations

import json
import logging
import os
import re
from typing import Any, Dict, List, Optional, Union

# Configure SSL certificates for corporate networks
try:
    import certifi
    os.environ["SSL_CERT_FILE"] = certifi.where()
    logger = logging.getLogger(__name__)
    logger.debug(f"SSL_CERT_FILE set to: {certifi.where()}")
except ImportError:
    logger = logging.getLogger(__name__)
    logger.warning(
        "certifi package not found. SSL certificate verification may fail "
        "in corporate environments. Install with: pip install certifi"
    )

from azure.ai.inference import ChatCompletionsClient
from azure.ai.inference.models import (AssistantMessage, ChatCompletions,
                                       ImageContentItem, ImageUrl,
                                       JsonSchemaFormat, SystemMessage,
                                       TextContentItem, UserMessage)
from azure.identity import DefaultAzureCredential

from mcp_app.config.llm_config_loader import load_llm_config

logger = logging.getLogger(__name__)


class LLMRequestManager:
    """Manager for Azure OpenAI chat completion requests.

    This class provides a centralized interface for interacting with Azure OpenAI
    models through the ChatCompletionsClient. It handles common patterns like
    message formatting, response parsing, JSON extraction, and error handling.

    SSL Certificate Handling:
        Automatically configures SSL certificates for corporate networks using
        certifi package if available. This matches the initialization pattern
        in AnomalyDetectionService.

    Environment Variables (for from_environment method):
        AZURE_OPENAI_ENDPOINT: Azure OpenAI endpoint URL
        AZURE_OPENAI_API_VERSION: Azure OpenAI API version
        AZURE_OPENAI_MODEL_DEFAULT: Default model deployment name (e.g., 'gpt-5')
        AZURE_OPENAI_MODEL_IMAGE_ANALYSIS: Image analysis model deployment name (optional)

    Model Configuration:
        Model-specific parameters (temperature, max_tokens, reasoning_effort, etc.)
        are loaded from config/llm_config.yaml based on the model name.

    Attributes:
        endpoint: Azure AI endpoint URL.
        api_version: Azure OpenAI API version.
        credential: Azure credential for authentication.
        client: Initialized ChatCompletionsClient instance.
        _default_params: Model-specific parameters loaded from YAML configuration.

    Example:
        >>> from shared.azure_ai_token_credential import AzureAITokenCredential
        >>> credential = AzureAITokenCredential()
        >>> manager = LLMRequestManager(
        ...     endpoint="https://your-endpoint.openai.azure.com/",
        ...     api_version="2024-12-01-preview",
        ...     credential=credential
        ... )
        >>> response = manager.complete_simple("What is the capital of France?")
        >>> print(response)
        'Paris is the capital of France.'

        >>> # Or use automatic credential creation with DefaultAzureCredential
        >>> manager = LLMRequestManager.from_environment()
        >>> response = manager.complete_simple("What is 2+2?")
    """

    def __init__(
        self,
        endpoint: str,
        api_version: str,
        credential: Any,
        model_params: Optional[Dict[str, Any]] = None,
    ):
        """Initialize the LLM request manager.

        Args:
            endpoint: Azure AI endpoint URL (full deployment path).
            api_version: Azure OpenAI API version.
            credential: Azure credential instance (e.g., AzureAITokenCredential).
            model_params: Optional model-specific parameters (temperature, max_tokens,
                reasoning_effort, etc.). These are merged with request-specific kwargs,
                with kwargs taking precedence. Typically loaded from YAML configuration.

        Raises:
            ValueError: If endpoint or api_version is empty or configuration is invalid.
        """
        # Validate configuration (similar to AnomalyDetectionService)
        if not endpoint:
            raise ValueError(
                "Azure OpenAI endpoint not configured. Set AZURE_OPENAI_ENDPOINT "
                "environment variable or pass endpoint parameter."
            )
        if not api_version:
            raise ValueError(
                "Azure OpenAI API version not configured. Set AZURE_OPENAI_API_VERSION "
                "environment variable or pass api_version parameter."
            )

        self.endpoint = endpoint
        self.api_version = api_version
        self.credential = credential
        self._default_params = model_params or {}

        self.client = ChatCompletionsClient(
            endpoint=self.endpoint,
            credential=self.credential,
            credential_scopes=["https://cognitiveservices.azure.com/.default"],
            api_version=self.api_version
        )

        logger.info(
            "LLMRequestManager initialized with endpoint=%s, api_version=%s",
            self.endpoint,
            self.api_version
        )

    @classmethod
    def from_environment(
        cls,
        credential: Optional[Any] = None,
        endpoint_key: str = "AZURE_OPENAI_ENDPOINT",
        api_version_key: str = "AZURE_OPENAI_API_VERSION",
        model_key: str = "AZURE_OPENAI_MODEL_DEFAULT",
    ) -> LLMRequestManager:
        """Create an LLMRequestManager from environment variables.

        This method supports two usage patterns:
        1. With provided credential: Traditional pattern for pre-created credentials
        2. Without credential (None): Automatically creates DefaultAzureCredential

        DefaultAzureCredential tries credentials in order: Environment, Workload Identity,
        Managed Identity, Shared Token Cache, Visual Studio Code, Azure CLI,
        Azure PowerShell, and Azure Developer CLI. This covers all common scenarios
        from local development to production deployment.

        Model Configuration:
            The model name from the environment variable is used to load model-specific
            parameters from config/llm_config.yaml. The endpoint URL is used directly
            as provided (should be the full deployment path).

        Args:
            credential: Optional Azure credential instance. If None, creates
            DefaultAzureCredential automatically.
            endpoint_key: Environment variable name for endpoint URL.
            Defaults to "AZURE_OPENAI_ENDPOINT".
            api_version_key: Environment variable name for API version.
            Defaults to "AZURE_OPENAI_API_VERSION".
            model_key: Environment variable name for model name.
            Defaults to "AZURE_OPENAI_MODEL_DEFAULT". The model name is used
            to load YAML configuration parameters.

        Returns:
            Initialized LLMRequestManager instance with model-specific parameters.

        Raises:
            ValueError: If required environment variables are not set or if model
            configuration cannot be loaded.
            RuntimeError: If credential creation fails (e.g., authentication issues).

        Example:
            >>> # Pattern 1: With existing credential
            >>> from azure.identity import DefaultAzureCredential
            >>> credential = DefaultAzureCredential()
            >>> manager = LLMRequestManager.from_environment(credential)
            >>>
            >>> # Pattern 2: Auto-create DefaultAzureCredential (recommended)
            >>> manager = LLMRequestManager.from_environment()
            >>>
            >>> # Pattern 3: Use specific model for image analysis
            >>> manager = LLMRequestManager.from_environment(
            ...     model_key="AZURE_OPENAI_MODEL_IMAGE_ANALYSIS"
            ... )
        """
        endpoint = os.environ.get(endpoint_key)
        if not endpoint:
            raise ValueError(
                f"Azure OpenAI endpoint not configured. Set {endpoint_key} environment variable."
            )

        api_version = os.environ.get(api_version_key)
        if not api_version:
            raise ValueError(
                f"Azure OpenAI API version not configured. Set {api_version_key} "
                "environment variable."
            )

        model_name = os.environ.get(model_key)
        if not model_name:
            raise ValueError(
                f"Azure OpenAI model not configured. Set {model_key} environment variable."
            )

        # Load model-specific configuration from YAML
        # Uses AZURE_OPENAI_MODEL_DEFAULT if no model specified
        model_params = load_llm_config(model_name)

        # Auto-create credential if not provided
        if credential is None:
            try:
                credential = DefaultAzureCredential()
                logger.debug("Auto-created DefaultAzureCredential for LLMRequestManager")
            except Exception as e:
                raise RuntimeError(
                    f"Failed to create DefaultAzureCredential: {str(e)}. "
                ) from e
        else:
            logger.debug("Using provided credential for LLMRequestManager")

        logger.debug(
            f"Creating LLMRequestManager from environment: endpoint={endpoint}, api_version={api_version}"
        )

        return cls(
            endpoint=endpoint,
            api_version=api_version,
            credential=credential,
            model_params=model_params
        )

    def complete(
        self,
        messages: Union[List[Dict[str, Any]], List[Union[SystemMessage, UserMessage, AssistantMessage]]],
        **kwargs: Any,
    ) -> ChatCompletions:
        """Execute a chat completion request.

        Parameters are merged in three steps (later steps override earlier):
        1. Messages from the `messages` parameter
        2. Model-specific defaults from YAML configuration (self._default_params)
        3. Request-specific overrides from **kwargs (highest precedence)

        This allows model configurations (temperature, max_tokens, reasoning_effort)
        to be centralized in YAML while still supporting per-request customization.

        Args:
            messages: List of message objects (SystemMessage, UserMessage, AssistantMessage)
                or message dictionaries with 'role' and 'content' keys.
            **kwargs: Additional parameters to pass to the completion API. These override
                model-specific defaults from YAML configuration.

        Returns:
            ChatCompletions response object.

        Raises:
            Exception: If the API request fails.

        Example:
            >>> # Using typed models (recommended)
            >>> from azure.ai.inference.models import SystemMessage, UserMessage, TextContentItem
            >>> messages = [
            ...     SystemMessage("You are a helpful assistant."),
            ...     UserMessage([TextContentItem(text="Hello!")])
            ... ]
            >>> response = manager.complete(messages)
            >>>
            >>> # Using dictionaries (backward compatible)
            >>> messages = [
            ...     {"role": "system", "content": "You are a helpful assistant."},
            ...     {"role": "user", "content": "Hello!"}
            ... ]
            >>> response = manager.complete(messages)
            >>>
            >>> # Override model defaults with request-specific parameters
            >>> response = manager.complete(messages, temperature=0.9, max_tokens=500)
        """
        # Three-step merge: messages -> YAML params -> kwargs
        params = {"messages": messages}
        params.update(self._default_params)  # Merge YAML configuration
        params.update(kwargs)  # kwargs have highest precedence

        logger.debug("Sending completion request with %d messages", len(messages))
        response = self.client.complete(**params)
        logger.debug("Received completion response")

        return response

    def complete_simple(
        self,
        user_message: str,
        system_message: Optional[str] = None,
        **kwargs: Any,
    ) -> str:
        """Execute a simple chat completion with text-only messages.

        Args:
            user_message: User message content.
            system_message: Optional system message to set context.
            **kwargs: Additional parameters for the completion API

        Returns:
            The text content of the first choice from the response.

        Example:
            >>> response = manager.complete_simple(
            ...     user_message="What is 2+2?",
            ...     system_message="You are a math tutor."
            ... )
            >>> print(response)
            '2+2 equals 4.'
        """
        messages = []
        if system_message:
            messages.append(SystemMessage(system_message))
        messages.append(UserMessage(user_message))

        response = self.complete(messages=messages, **kwargs)

        return self.extract_text_content(response)

    def complete_with_multiple_images(
        self,
        user_message: str,
        image_data_uris: List[str],
        system_message: Optional[str] = None,
        **kwargs: Any,
    ) -> str:
        """Execute a chat completion with multiple images.

        Args:
            user_message: User message/prompt about the images.
            image_data_uris: List of base64-encoded data URIs or HTTPS URLs.
            system_message: Optional system message for context.
            **kwargs: Additional parameters for the completion API.

        Returns:
            The text content of the response.

        Raises:
            ValueError: If any image URI is invalid or empty.

        Example:
            >>> response = manager.complete_with_multiple_images(
            ...     user_message="Compare these images",
            ...     image_data_uris=["data:image/jpeg;base64,...", "data:image/jpeg;base64,..."]
            ... )
        """
        if not image_data_uris:
            raise ValueError("image_data_uris cannot be empty")

        messages = []
        if system_message:
            messages.append(SystemMessage(system_message))

        user_content = [TextContentItem(text=user_message)]
        for image_uri in image_data_uris:
            self.validate_image_uri(image_uri)
            user_content.append(
                ImageContentItem(image_url=ImageUrl(url=image_uri))
            )

        messages.append(UserMessage(content=user_content))

        response = self.complete(messages=messages, **kwargs)

        return self.extract_text_content(response)

    def complete_with_labeled_images(
        self,
        user_message: str,
        images_with_labels: List[tuple[str, str]],
        system_message: Optional[str] = None,
        **kwargs: Any,
    ) -> str:
        """Execute a chat completion with labeled images.

        This method allows interleaving text labels with images, which is useful
        for scenarios like PDF page analysis where each image needs context
        (e.g., "Page 1:", "Page 2:").

        Args:
            user_message: Initial user message/instructions.
            images_with_labels: List of (label, data_uri) tuples. Each label
                appears as text immediately before its corresponding image.
                Data URIs must be base64-encoded or HTTPS URLs.
            system_message: Optional system message for context.
            **kwargs: Additional parameters for the completion API.

        Returns:
            The text content of the response.

        Raises:
            ValueError: If images_with_labels is empty or any image URI is invalid.

        Example:
            >>> images = [
            ...     ("PDF Page 1:", "data:image/jpeg;base64,..."),
            ...     ("PDF Page 2:", "data:image/jpeg;base64,..."),
            ... ]
            >>> response = manager.complete_with_labeled_images(
            ...     user_message="Extract the drawing index from these pages",
            ...     images_with_labels=images,
            ...     system_message="You are a construction document analyst."
            ... )
        """
        if not images_with_labels:
            raise ValueError("images_with_labels cannot be empty")

        messages = []
        if system_message:
            messages.append(SystemMessage(system_message))

        user_content = [TextContentItem(text=user_message)]
        for label, image_uri in images_with_labels:
            self.validate_image_uri(image_uri)
            user_content.append(TextContentItem(text=label))
            user_content.append(ImageContentItem(image_url=ImageUrl(url=image_uri)))

        messages.append(UserMessage(content=user_content))

        response = self.complete(messages=messages, **kwargs)

        return self.extract_text_content(response)

    def complete_with_json_response(
        self,
        user_message: str,
        system_message: Optional[str] = None,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """Execute a completion expecting a JSON response.

        Args:
            user_message: User message requesting JSON output.
            system_message: Optional system message. Should emphasize JSON output.
            **kwargs: Additional parameters for the completion API.

        Returns:
            Parsed JSON dictionary from the response.

        Raises:
            ValueError: If response cannot be parsed as JSON.

        Example:
            >>> response = manager.complete_with_json_response(
            ...     user_message="List 3 colors in JSON format",
            ...     system_message="Respond only with valid JSON."
            ... )
            >>> print(response)
            {'colors': ['red', 'blue', 'green']}
        """
        text_response = self.complete_simple(
            user_message=user_message,
            system_message=system_message,
            **kwargs
        )

        parsed_json = self.extract_json_from_response(text_response)
        if parsed_json is None:
            raise ValueError("Could not extract valid JSON from LLM response")

        return parsed_json

    def complete_with_structured_output(
        self,
        user_message: str,
        json_schema: Dict[str, Any],
        schema_name: str,
        schema_description: str,
        system_message: Optional[str] = None,
        strict: bool = True,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """Execute a completion with structured output using a JSON schema.

        This method enforces that the model's response adheres to a specific JSON
        schema, typically generated from Pydantic models. This is useful for
        ensuring consistent, parseable responses for structured data extraction.

        Note:
            Structured output is only supported by certain models (e.g., GPT-4o)
            and requires API version "2024-08-01-preview" or later.

        Args:
            user_message: User message/prompt for the completion.
            json_schema: JSON schema dictionary (e.g., from Pydantic's model_json_schema()).
            schema_name: Name for the schema (e.g., "Recipe_JSON_Schema").
            schema_description: Description of what the schema represents.
            system_message: Optional system message for context.
            strict: Whether to enforce strict schema adherence. Defaults to True.
            **kwargs: Additional parameters for the completion API.

        Returns:
            Parsed JSON dictionary conforming to the provided schema.

        Raises:
            ValueError: If response cannot be parsed as JSON.
            Exception: If the API request fails or model doesn't support structured output.

        Example:
            >>> from pydantic import BaseModel
            >>> from typing import List
            >>>
            >>> class Recipe(BaseModel):
            ...     title: str
            ...     ingredients: List[str]
            ...     steps: List[str]
            >>>
            >>> schema = Recipe.model_json_schema()
            >>> response = manager.complete_with_structured_output(
            ...     user_message="Give me a recipe for chocolate cake",
            ...     json_schema=schema,
            ...     schema_name="Recipe_Schema",
            ...     schema_description="A cooking recipe with ingredients and steps",
            ...     system_message="You are a helpful cooking assistant."
            ... )
            >>> print(response)
            {'title': 'Chocolate Cake', 'ingredients': [...], 'steps': [...]}
        """
        messages = []
        if system_message:
            messages.append(SystemMessage(system_message))
        messages.append(UserMessage(user_message))

        # Required by API: additionalProperties must be false for response_format schema
        json_schema["additionalProperties"] = False

        response = self.complete(
            messages=messages,
            response_format=JsonSchemaFormat(
                name=schema_name,
                schema=json_schema,
                description=schema_description,
                strict=strict
            ),
            **kwargs
        )

        # Extract and parse the JSON response
        content = self.extract_text_content(response)
        try:
            return json.loads(content)
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse structured output response: {content}")
            raise ValueError(f"Model returned invalid JSON despite schema constraint: {str(e)}") from e

    def complete_with_multiple_images_with_structured_output(
        self,
        user_message: str,
        image_data_uris: List[str],
        json_schema: Dict[str, Any],
        schema_name: str,
        schema_description: str,
        system_message: Optional[str] = None,
        strict: bool = True,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """Execute a completion with multiple images and structured output using a JSON schema.

        This method combines image analysis with structured output, allowing you to
        process multiple images and receive responses that conform to a specific
        JSON schema. This is useful for extracting structured data from visual content.

        Note:
            Structured output is only supported by certain models (e.g., GPT-4o)
            and requires API version "2024-08-01-preview" or later.

        Args:
            user_message: User message/prompt about the images.
            image_data_uris: List of base64-encoded data URIs or HTTPS URLs.
            json_schema: JSON schema dictionary (e.g., from Pydantic's model_json_schema()).
            schema_name: Name for the schema (e.g., "ImageAnalysis_Schema").
            schema_description: Description of what the schema represents.
            system_message: Optional system message for context.
            strict: Whether to enforce strict schema adherence. Defaults to True.
            **kwargs: Additional parameters for the completion API.

        Returns:
            Parsed JSON dictionary conforming to the provided schema.

        Raises:
            ValueError: If image_data_uris is empty, any image URI is invalid,
                or response cannot be parsed as JSON.
            Exception: If the API request fails or model doesn't support structured output.

        Example:
            >>> from pydantic import BaseModel
            >>> from typing import List
            >>>
            >>> class PageAnalysis(BaseModel):
            ...     page_number: int
            ...     title: str
            ...     key_elements: List[str]
            >>>
            >>> schema = PageAnalysis.model_json_schema()
            >>> response = manager.complete_with_multiple_images_with_structured_output(
            ...     user_message="Analyze these PDF pages and extract key information",
            ...     image_data_uris=["data:image/jpeg;base64,...", "data:image/jpeg;base64,..."],
            ...     json_schema=schema,
            ...     schema_name="PageAnalysis_Schema",
            ...     schema_description="Analysis of PDF pages with structured information",
            ...     system_message="You are a document analysis assistant."
            ... )
            >>> print(response)
            {'page_number': 1, 'title': 'Introduction', 'key_elements': [...]}
        """
        if not image_data_uris:
            raise ValueError("image_data_uris cannot be empty")

        messages = []
        if system_message:
            messages.append(SystemMessage(system_message))

        user_content = [TextContentItem(text=user_message)]
        for image_uri in image_data_uris:
            self.validate_image_uri(image_uri)
            user_content.append(
                ImageContentItem(image_url=ImageUrl(url=image_uri))
            )

        messages.append(UserMessage(content=user_content))

        json_schema["additionalProperties"] = False

        response = self.complete(
            messages=messages,
            response_format=JsonSchemaFormat(
                name=schema_name,
                schema=json_schema,
                description=schema_description,
                strict=strict
            ),
            **kwargs
        )

        # Extract and parse the JSON response
        content = self.extract_text_content(response)
        try:
            return json.loads(content)
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse structured output response: {content}")
            raise ValueError(f"Model returned invalid JSON despite schema constraint: {str(e)}") from e

    @staticmethod
    def validate_image_uri(image_uri: str) -> None:
        """Validate that an image URI is in a supported format.

        Args:
            image_uri: The image URI to validate.

        Raises:
            ValueError: If the URI is empty or has an unsupported format.

        Example:
            >>> LLMRequestManager.validate_image_uri("data:image/jpeg;base64,...")
            >>> LLMRequestManager.validate_image_uri("https://example.com/image.jpg")
        """
        if not image_uri or not image_uri.strip():
            raise ValueError("Image URI cannot be empty")

        uri_lower = image_uri.strip().lower()
        if not (uri_lower.startswith("data:") or uri_lower.startswith("https://")):
            raise ValueError(
                f"Invalid image URI format. Must start with 'data:' (base64) "
                f"or 'https://' (hosted image). Got: {image_uri[:50]}..."
            )

    @staticmethod
    def extract_text_content(response: ChatCompletions) -> str:
        """Extract text content from a ChatCompletions response.

        Args:
            response: ChatCompletions response object.

        Returns:
            Concatenated text content from the first choice.

        Example:
            >>> text = LLMRequestManager.extract_text_content(response)
        """
        if not response.choices:
            return ""

        content = response.choices[0].message.content

        if isinstance(content, str):
            return content

        if isinstance(content, list):
            return "".join(
                fragment.get("text", "")
                for fragment in content
                if isinstance(fragment, dict) and fragment.get("type") == "text"
            )

        return str(content)

    @staticmethod
    def extract_json_from_response(content: str) -> Optional[Dict[str, Any]]:
        r"""Extract JSON from an LLM response, handling code fences and extra text.

        This method attempts multiple strategies to extract valid JSON:
        1. Direct JSON parsing
        2. Removing markdown code fences (```json ... ```)
        3. Regex extraction of JSON object

        Args:
            content: Raw text content from the LLM.

        Returns:
            Parsed JSON dictionary if successful, None otherwise.

        Example:
            >>> text = '```json\\n{"key": "value"}\\n```'
            >>> result = LLMRequestManager.extract_json_from_response(text)
            >>> print(result)
            {'key': 'value'}
        """
        if not content:
            return None

        # Try direct parsing
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            pass

        # Remove markdown code fences
        cleaned = re.sub(r"^```json\n?|```$", "", content.strip(), flags=re.MULTILINE)
        if cleaned != content:
            try:
                return json.loads(cleaned)
            except json.JSONDecodeError:
                pass

        # Try regex extraction
        match = re.search(r"\{.*\}", content, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except json.JSONDecodeError:
                pass

        logger.warning("Failed to extract JSON from LLM response")
        return None
