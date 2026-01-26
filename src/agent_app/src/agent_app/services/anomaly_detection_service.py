# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Anomaly detection agent service.

This module provides the AnomalyDetectionService for analyzing anomalies
using Agent Framework with structured output.
"""

import json
import logging
import os
from typing import Optional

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

from agent_framework import ChatAgent
from agent_framework.azure import AzureOpenAIChatClient
from azure.identity import AzureCliCredential, DefaultAzureCredential

from agent_app.models import AnomalyResponse
from agent_app.tools import get_anomaly_description


class AnomalyDetectionService:
    """Service for anomaly detection using Agent Framework.

    This service encapsulates the logic for detecting and analyzing anomalies
    using AI agents with structured output via Pydantic models.

    Environment Variables Required:
        AZURE_OPENAI_ENDPOINT: Azure OpenAI endpoint URL
        AZURE_OPENAI_DEPLOYMENT: Azure OpenAI deployment name
        AZURE_OPENAI_API_VERSION: Azure OpenAI API version (default: 2024-10-21)
        USE_DEFAULT_CREDENTIAL: Use DefaultAzureCredential instead of AzureCliCredential
            (default: false)

    Example:
        >>> service = AnomalyDetectionService()
        >>> result = await service.detect_anomaly("site-001", "anomaly-12345")
        >>> print(result.confidence)
        0.85
    """

    def __init__(
        self,
        endpoint: Optional[str] = None,
        deployment: Optional[str] = None,
        api_version: Optional[str] = None,
        use_default_credential: bool = False,
    ):
        """Initialize the anomaly detection service.

        Args:
            endpoint: Azure OpenAI endpoint URL. If None, reads from
                AZURE_OPENAI_ENDPOINT environment variable.
            deployment: Azure OpenAI deployment name. If None, reads from
                AZURE_OPENAI_DEPLOYMENT environment variable.
            api_version: Azure OpenAI API version. If None, reads from
                AZURE_OPENAI_API_VERSION or defaults to "2024-10-21".
            use_default_credential: If True, uses DefaultAzureCredential instead
                of AzureCliCredential. Can also be set via USE_DEFAULT_CREDENTIAL
                environment variable.
        """
        self.endpoint = endpoint or os.getenv("AZURE_OPENAI_ENDPOINT")
        self.deployment = deployment or os.getenv("AZURE_OPENAI_DEPLOYMENT")
        self.api_version = api_version or os.getenv(
            "AZURE_OPENAI_API_VERSION", "2024-10-21"
        )

        # Check for use_default_credential from env if not explicitly set
        if not use_default_credential:
            use_default_credential = os.getenv(
                "USE_DEFAULT_CREDENTIAL", "false"
            ).lower() in ("true", "1", "yes")

        self.use_default_credential = use_default_credential

        # Validate configuration
        if not self.endpoint:
            raise ValueError(
                "Azure OpenAI endpoint not configured. Set AZURE_OPENAI_ENDPOINT "
                "environment variable or pass endpoint parameter."
            )
        if not self.deployment:
            raise ValueError(
                "Azure OpenAI deployment not configured. Set AZURE_OPENAI_DEPLOYMENT "
                "environment variable or pass deployment parameter."
            )

        logger.info(
            f"Initialized AnomalyDetectionService with endpoint: {self.endpoint}, "
            f"deployment: {self.deployment}, api_version: {self.api_version}"
        )

    async def detect_anomaly(
        self, site_id: str, anomaly_id: str
    ) -> AnomalyResponse:
        """Detect and analyze an anomaly using AI agent.

        Args:
            site_id: Site identifier where anomaly occurred
            anomaly_id: Anomaly rule identifier (e.g., ANOM1)

        Returns:
            AnomalyResponse with structured analysis including result,
            confidence score, and metadata.

        Raises:
            ValueError: If required configuration is missing
            Exception: If agent execution fails

        Example:
            >>> service = AnomalyDetectionService()
            >>> result = await service.detect_anomaly(
            ...     "site-001",
            ...     "anomaly-12345"
            ... )
            >>> print(f"Confidence: {result.confidence:.2%}")
            Confidence: 85.00%
        """
        logger.info(
            f"Starting anomaly detection for site_id={site_id}, "
            f"anomaly_id={anomaly_id}"
        )

        # Create credential
        credential = None
        if self.use_default_credential:
            credential = DefaultAzureCredential()
            logger.debug("Using DefaultAzureCredential")
        else:
            credential = AzureCliCredential()
            logger.debug("Using AzureCliCredential")

        try:
            # Create chat client with configuration
            chat_client = AzureOpenAIChatClient(
                endpoint=self.endpoint,
                deployment_name=self.deployment,
                api_version=self.api_version,
                credential=credential,
            )

            # Create agent with structured output via response_format
            agent = ChatAgent(
                chat_client=chat_client,
                instructions=(
                    "You are an anomaly detection specialist. Use the get_anomaly_description "
                    "tool to retrieve detailed information about the anomaly. Analyze the data "
                    "and provide a structured response with:\n"
                    "- Comprehensive analysis in the 'result' field\n"
                    "- Confidence score (0.0-1.0)\n"
                    "- Metadata with severity, type, and priority\n"
                    "Be thorough, factual, and provide actionable insights."
                ),
                name="AnomalyDetector",
                tools=[get_anomaly_description],
            )

            # Build prompt
            prompt = (
                f"Analyze anomaly {anomaly_id} at site {site_id}. "
                f"Use the tool to get full details."
            )

            logger.debug(f"Running agent with prompt: {prompt}")

            # Run agent with response_format for structured output
            reply = await agent.run(prompt, response_format=AnomalyResponse)

            # Extract structured data from response
            if hasattr(reply, "data") and isinstance(reply.data, AnomalyResponse):
                result = reply.data
            else:
                # Fallback: parse from text if data not available
                logger.warning("Agent reply missing .data, parsing from text")
                result_data = json.loads(reply.text)
                result = AnomalyResponse(**result_data)

            logger.info(
                f"Anomaly detection complete for {anomaly_id}: "
                f"confidence={result.confidence:.2f}"
            )

            return result

        except Exception as e:
            logger.error(
                f"Error during anomaly detection for {anomaly_id}: {e}",
                exc_info=True,
            )
            raise

        finally:
            # Clean up credential if it was created
            if credential is not None and hasattr(credential, "close"):
                # Azure credentials have synchronous close(), not async
                try:
                    if callable(credential.close):
                        credential.close()
                        logger.debug("Credential closed")
                except Exception as cleanup_error:
                    logger.warning(
                        f"Failed to close credential: {cleanup_error}"
                    )
