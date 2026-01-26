# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Azure AI Content Understanding Client for Document Analysis.

This module provides a simplified client for analyzing images using Azure AI
Content Understanding's prebuilt document analyzer.
"""

import logging
import os
import time
from pathlib import Path
from typing import Optional

import requests


_DEFAULT_API_VERSION = "2025-05-01-preview"
_DEFAULT_ANALYZER_ID = "prebuilt-documentAnalyzer"
_DEFAULT_TIMEOUT_SECONDS = 30
_DEFAULT_POLLING_INTERVAL_SECONDS = 2
_DEFAULT_OPERATION_TIMEOUT_SECONDS = 180


class ContentUnderstandingClient:
    """Client for analyzing images with Azure AI Content Understanding service.

    This client specifically uses the prebuilt document analyzer to extract
    information from images and documents.
    """

    def __init__(
        self,
        endpoint: Optional[str] = None,
        subscription_key: Optional[str] = None,
        api_version: str = _DEFAULT_API_VERSION,
        timeout: int = _DEFAULT_TIMEOUT_SECONDS,
    ):
        """Initialize the Content Understanding client.

        Args:
            endpoint: Azure AI service endpoint URL. If not provided, reads from
                AZURE_AI_CONTENT_UNDERSTANDING_ENDPOINT environment variable.
            subscription_key: Azure AI service subscription key. If not provided,
                reads from AZURE_AI_CONTENT_UNDERSTANDING_KEY environment variable.
            api_version: API version to use. Defaults to 2025-05-01-preview.
            timeout: Request timeout in seconds. Defaults to 30.

        Raises:
            ValueError: If endpoint or subscription_key is not provided and not
                found in environment variables.
        """
        self._endpoint = (endpoint or os.getenv("AZURE_AI_CONTENT_UNDERSTANDING_ENDPOINT", "")).rstrip("/")
        self._subscription_key = subscription_key or os.getenv("AZURE_AI_CONTENT_UNDERSTANDING_KEY")
        self._api_version = api_version
        self._timeout = timeout
        self._logger = logging.getLogger(__name__)

        if not self._endpoint:
            raise ValueError(
                "Azure AI Content Understanding endpoint is required. "
                "Provide 'endpoint' parameter or set AZURE_AI_CONTENT_UNDERSTANDING_ENDPOINT "
                "environment variable."
            )

        if not self._subscription_key:
            raise ValueError(
                "Azure AI Content Understanding subscription key is required. "
                "Provide 'subscription_key' parameter or set AZURE_AI_CONTENT_UNDERSTANDING_KEY "
                "environment variable."
            )

        self._headers = {
            "Ocp-Apim-Subscription-Key": self._subscription_key,
        }

    def _get_analyze_url(self, analyzer_id: str) -> str:
        """Build the analyze endpoint URL.

        Args:
            analyzer_id: The ID of the analyzer to use.

        Returns:
            The full URL for the analyze endpoint.
        """
        return (
            f"{self._endpoint}/contentunderstanding/analyzers/"
            f"{analyzer_id}:analyze?api-version={self._api_version}"
        )

    def analyze_image(
        self,
        image_path: str,
        analyzer_id: str = _DEFAULT_ANALYZER_ID,
        polling_interval: int = _DEFAULT_POLLING_INTERVAL_SECONDS,
        operation_timeout: int = _DEFAULT_OPERATION_TIMEOUT_SECONDS,
    ) -> dict:
        """Analyze an image using the specified analyzer.

        This method submits an image for analysis and polls for the result.

        Args:
            image_path: Path to the image file to analyze.
            analyzer_id: The ID of the analyzer to use. Defaults to prebuilt-documentAnalyzer.
            polling_interval: Seconds to wait between polling attempts. Defaults to 2.
            operation_timeout: Maximum seconds to wait for operation completion.
                Defaults to 180.

        Returns:
            Dictionary containing the analysis result from the service.

        Raises:
            FileNotFoundError: If the image file does not exist.
            requests.exceptions.HTTPError: If the HTTP request fails.
            TimeoutError: If the operation does not complete within the timeout period.
        """
        image_file = Path(image_path)
        if not image_file.exists():
            raise FileNotFoundError(f"Image file not found: {image_path}")

        # Submit the analysis request
        self._logger.info(f"Submitting analysis request for {image_path}")
        operation_location = self._submit_analysis(image_file, analyzer_id)

        # Poll for the result
        self._logger.info(f"Polling for result at {operation_location}")
        result = self._poll_for_result(
            operation_location,
            polling_interval=polling_interval,
            timeout=operation_timeout,
        )

        return result

    def analyze_image_bytes(
        self,
        image_data: bytes,
        analyzer_id: str = _DEFAULT_ANALYZER_ID,
        polling_interval: int = _DEFAULT_POLLING_INTERVAL_SECONDS,
        operation_timeout: int = _DEFAULT_OPERATION_TIMEOUT_SECONDS,
    ) -> dict:
        """Analyze image data using the specified analyzer.

        This method submits raw image bytes for analysis and polls for the result.

        Args:
            image_data: Raw image data as bytes.
            analyzer_id: The ID of the analyzer to use. Defaults to prebuilt-documentAnalyzer.
            polling_interval: Seconds to wait between polling attempts. Defaults to 2.
            operation_timeout: Maximum seconds to wait for operation completion.
                Defaults to 180.

        Returns:
            Dictionary containing the analysis result from the service.

        Raises:
            requests.exceptions.HTTPError: If the HTTP request fails.
            TimeoutError: If the operation does not complete within the timeout period.
        """
        # Submit the analysis request
        self._logger.info("Submitting analysis request for image bytes")
        operation_location = self._submit_analysis_bytes(image_data, analyzer_id)

        # Poll for the result
        self._logger.info(f"Polling for result at {operation_location}")
        result = self._poll_for_result(
            operation_location,
            polling_interval=polling_interval,
            timeout=operation_timeout,
        )

        return result

    def _submit_analysis(self, image_file: Path, analyzer_id: str) -> str:
        """Submit an image file for analysis.

        Args:
            image_file: Path object pointing to the image file.
            analyzer_id: The ID of the analyzer to use.

        Returns:
            Operation location URL for polling the result.

        Raises:
            requests.exceptions.HTTPError: If the HTTP request fails.
        """
        with image_file.open("rb") as f:
            image_data = f.read()

        return self._submit_analysis_bytes(image_data, analyzer_id)

    def _submit_analysis_bytes(self, image_data: bytes, analyzer_id: str) -> str:
        """Submit raw image bytes for analysis.

        Args:
            image_data: Raw image data as bytes.
            analyzer_id: The ID of the analyzer to use.

        Returns:
            Operation location URL for polling the result.

        Raises:
            requests.exceptions.HTTPError: If the HTTP request fails.
        """
        headers = {
            **self._headers,
            "Content-Type": "application/octet-stream",
        }

        response = requests.post(
            url=self._get_analyze_url(analyzer_id),
            headers=headers,
            data=image_data,
            timeout=self._timeout,
        )
        response.raise_for_status()

        operation_location = response.headers.get("Operation-Location")
        if not operation_location:
            raise ValueError(
                "Operation-Location header not found in response. "
                "Analysis request may have failed."
            )

        self._logger.info(f"Analysis request submitted: {operation_location}")
        return operation_location

    def _poll_for_result(
        self,
        operation_location: str,
        polling_interval: int,
        timeout: int,
    ) -> dict:
        """Poll for the analysis operation result.

        Args:
            operation_location: URL to poll for the operation status.
            polling_interval: Seconds to wait between polling attempts.
            timeout: Maximum seconds to wait for completion.

        Returns:
            Dictionary containing the analysis result.

        Raises:
            requests.exceptions.HTTPError: If the HTTP request fails.
            TimeoutError: If the operation does not complete within the timeout.
        """
        start_time = time.time()
        attempt = 0

        while True:
            attempt += 1
            elapsed = time.time() - start_time

            if elapsed > timeout:
                raise TimeoutError(
                    f"Analysis operation did not complete within {timeout} seconds. "
                    f"Last polled: {operation_location}"
                )

            response = requests.get(
                url=operation_location,
                headers=self._headers,
                timeout=self._timeout,
            )
            response.raise_for_status()

            result = response.json()
            status = result.get("status", "").lower()

            self._logger.debug(
                f"Poll attempt {attempt}: status={status}, elapsed={elapsed:.1f}s"
            )

            if status == "succeeded":
                self._logger.info(
                    f"Analysis completed successfully after {elapsed:.1f}s "
                    f"({attempt} attempts)"
                )
                return result

            if status == "failed":
                error_info = result.get("error", {})
                error_message = error_info.get("message", "Unknown error")
                raise RuntimeError(
                    f"Analysis operation failed: {error_message}. "
                    f"Details: {error_info}"
                )

            # Status is running/notStarted - continue polling
            time.sleep(polling_interval)

    def extract_markdown(self, result: dict) -> Optional[str]:
        """Extract markdown content from analysis result.

        Args:
            result: The analysis result dictionary returned by analyze_image or analyze_image_bytes.

        Returns:
            The markdown string if found, None otherwise.
        """
        try:
            contents = result.get("result", {}).get("contents", [])
            if contents and len(contents) > 0:
                return contents[0].get("markdown")
        except (KeyError, IndexError, AttributeError) as e:
            self._logger.warning(f"Failed to extract markdown from result: {e}")
        return None
