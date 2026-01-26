# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""A service class responsible for retrieving anomaly rule information."""

import logging
from .file_service import LocalFileService
from mcp_app.models import AnomalyRuleResponse

logger = logging.getLogger(__name__)
file_service = LocalFileService()


class AnomalyRetrievalService:
    """A service class responsible for retrieving anomaly rule information."""

    def __init__(self):
        """Constructor for AnomalyRetrievalService."""

    def get_anomaly_rule_content(self, anomaly_rule_id: str) -> AnomalyRuleResponse:
        """Retrieves the content of an anomaly rule markdown file.

        Args:
            anomaly_rule_id (str): The unique identifier for the anomaly rule (e.g., "ANOM1").

        Returns:
            AnomalyRuleResponse: Response object containing status and either markdown content or error.

        Example:
            >>> service = AnomalyRetrievalService()
            >>> response = service.get_anomaly_rule_content("ANOM1")
            >>> response.status
            'success'
        """
        # Construct path to anomaly rule markdown file (files are stored directly in data directory)
        anomaly_file_path = f"{anomaly_rule_id}.md"

        try:
            # Retrieve the markdown file as bytes
            markdown_bytes = file_service.get_file(anomaly_file_path)

            # Convert bytes to string (markdown is text)
            markdown_content = markdown_bytes.decode('utf-8')

            return AnomalyRuleResponse.success_response(
                anomaly_id=anomaly_rule_id,
                content=markdown_content
            )

        except FileNotFoundError:
            logger.error(f"Anomaly rule file not found: {anomaly_rule_id}")
            return AnomalyRuleResponse.error_response(
                error_message=f"Anomaly rule '{anomaly_rule_id}' not found",
                anomaly_id=anomaly_rule_id
            )
        except UnicodeDecodeError as e:
            logger.error(f"Invalid UTF-8 encoding in anomaly rule {anomaly_rule_id}: {str(e)}")
            return AnomalyRuleResponse.error_response(
                error_message=f"Invalid encoding in anomaly rule file '{anomaly_rule_id}'",
                anomaly_id=anomaly_rule_id
            )
        except IOError as e:
            logger.error(f"Error reading anomaly rule {anomaly_rule_id}: {str(e)}")
            return AnomalyRuleResponse.error_response(
                error_message=f"Error reading anomaly rule '{anomaly_rule_id}'",
                anomaly_id=anomaly_rule_id
            )
        except Exception:
            logger.exception(f"Unexpected error retrieving anomaly rule {anomaly_rule_id}")
            return AnomalyRuleResponse.error_response(
                error_message=f"Unexpected error retrieving anomaly rule '{anomaly_rule_id}'",
                anomaly_id=anomaly_rule_id
            )
