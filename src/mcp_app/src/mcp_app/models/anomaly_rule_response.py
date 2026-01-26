# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Anomaly rule retrieval response model."""

from pydantic import BaseModel, Field, ConfigDict
from typing import Optional


class AnomalyRuleResponse(BaseModel):
    """Model representing the response from anomaly rule retrieval.

    Attributes:
        status: Status of the retrieval operation ('success' or 'error').
        anomaly_id: The anomaly rule identifier that was requested.
        content: The markdown content of the anomaly rule (only present on success).
        error: Error message if retrieval failed (only present on error).
    """

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "status": "success",
                "anomaly_id": "ANOM1",
                "content": "# Anomaly Rule ANOM1\n\n## Description\n...",
                "error": None
            }
        }
    )

    status: str = Field(..., description="Status of the retrieval operation")
    anomaly_id: Optional[str] = Field(None, description="The anomaly rule identifier")
    content: Optional[str] = Field(None, description="The markdown content of the anomaly rule")
    error: Optional[str] = Field(None, description="Error message if retrieval failed")

    @classmethod
    def success_response(cls, anomaly_id: str, content: str) -> "AnomalyRuleResponse":
        """Create a success response.

        Args:
            anomaly_id: The anomaly rule identifier.
            content: The markdown content of the anomaly rule.

        Returns:
            AnomalyRuleResponse with success status.

        Example:
            >>> response = AnomalyRuleResponse.success("ANOM1", "# Rule content")
            >>> response.status
            'success'
        """
        return cls(
            status="success",
            anomaly_id=anomaly_id,
            content=content,
            error=None
        )

    @classmethod
    def error_response(cls, error_message: str, anomaly_id: Optional[str] = None) -> "AnomalyRuleResponse":
        """Create an error response.

        Args:
            error_message: Description of the error that occurred.
            anomaly_id: Optional anomaly rule identifier if available.

        Returns:
            AnomalyRuleResponse with error status.

        Example:
            >>> response = AnomalyRuleResponse.error("File not found", "ANOM1")
            >>> response.status
            'error'
        """
        return cls(
            status="error",
            anomaly_id=anomaly_id,
            content=None,
            error=error_message
        )
