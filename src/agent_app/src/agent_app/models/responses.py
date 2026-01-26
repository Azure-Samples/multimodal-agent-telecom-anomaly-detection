# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Response models for agent_app API endpoints."""

from typing import Optional, Dict, Any
from pydantic import BaseModel, Field, ConfigDict

# Import AgentInteraction for trace data
try:
    from experimentation_cli.models.data_models import AgentInteraction
except ImportError:
    # Fallback for when experimentation_cli is not installed
    AgentInteraction = None


class HealthResponse(BaseModel):
    """Response model for health check endpoint.

    Attributes:
        status: Health status of the service
    """

    status: str = Field(description="Health status of the service")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "status": "healthy"
            }
        }
    )


class AnomalyResponse(BaseModel):
    """Response model for anomaly detection endpoint.

    Attributes:
        site_id: Unique identifier for the site
        anomaly_id: Unique identifier for the anomaly
        anomaly_detected: Boolean indicating whether an anomaly was detected
        anomaly_detected_reasoning: Brief explanation of the anomaly_detected determination
        result: Analysis result or response from the agent (markdown report)
        agent_interaction: Optional detailed trace of agent communication and tool calls
    """

    site_id: str = Field(description="Unique identifier for the site")
    anomaly_id: str = Field(description="Unique identifier for the anomaly")
    anomaly_detected: bool = Field(
        description="Whether an anomaly was detected (true) or not (false)"
    )
    anomaly_detected_reasoning: str = Field(
        description="Brief explanation of why anomaly_detected was set to its value"
    )
    result: str = Field(description="Analysis result or response from the agent (markdown report)")
    agent_interaction: Optional[Any] = Field(
        default=None,
        description="Detailed trace of agent communication and tool calling for evaluation"
    )

    model_config = ConfigDict(
        extra="forbid",
        json_schema_mode="validation",  # Use validation mode for OpenAI compatibility
        json_schema_extra={
            # Required by Azure OpenAI structured output (response_format parameter)
            "additionalProperties": False,
            "example": {
                "site_id": "site-001",
                "anomaly_id": "ANOM1",
                "anomaly_detected": True,
                "anomaly_detected_reasoning": (
                    "Planned antenna count (12) does not match actual count (10), "
                    "indicating 2 missing antennas."
                ),
                "result": "# Anomaly Detection Report — site-001\n\n## Summary\nAntenna count discrepancy detected...",
                "agent_interaction": {
                    "framework": "agent_framework",
                    "messages": [
                        {
                            "role": "user",
                            "content": "Analyze anomaly...",
                            "timestamp": "2025-11-03T10:00:00Z"
                        }
                    ],
                    "total_tokens": 1234,
                    "duration_ms": 5678
                }
            }
        }
    )


class ErrorResponse(BaseModel):
    """Response model for error responses.

    Attributes:
        error: Error message describing what went wrong
        details: Optional additional details about the error (e.g., config_name, validation errors)
    """

    error: str = Field(description="Error message describing what went wrong")
    details: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Optional additional error details"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "error": "Configuration not found",
                    "details": {
                        "config_name": "production",
                        "config_version": "1.0.0"
                    }
                },
                {
                    "error": "Orchestrated workflow failed",
                    "details": {
                        "exception": "ValueError: Invalid configuration"
                    }
                },
                {
                    "error": "Invalid JSON in request body"
                }
            ]
        }
    )
