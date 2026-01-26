# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Detector agent structured output models.

This module defines the structured output format for the detector agent's
analysis results. The detector produces a structured report that includes
a boolean detection flag and the full markdown report.
"""

from pydantic import BaseModel, ConfigDict, Field


class DetectorReport(BaseModel):
    """Structured output from the detector agent.

    The detector performs anomaly analysis and returns a structured result
    containing the detection outcome and detailed markdown report.

    Attributes:
        anomaly_detected: Boolean indicating whether an anomaly was detected
        anomaly_detected_reasoning: Brief explanation of the anomaly_detected determination
        report: Full markdown report following the standard format
    """

    anomaly_detected: bool = Field(
        description=(
            "A boolean flag whose value is usually provided as a part of the report "
            "under the section of Overall Anomaly Detection Result"
        )
    )
    anomaly_detected_reasoning: str = Field(
        description=(
            "Brief explanation (1-3 sentences) of why anomaly_detected was set to its value. "
            "Clearly state the key evidence or criteria that led to the true/false determination. "
        )
    )
    report: str = Field(
        description="Full markdown report following the standard report format with all required sections"
    )

    model_config = ConfigDict(
        extra="forbid",
        json_schema_mode="validation",  # Use validation mode for OpenAI compatibility
        json_schema_extra={
            # Required by Azure OpenAI structured output (response_format parameter)
            "additionalProperties": False,
            "examples": [
                {
                    "anomaly_detected": True,
                    "anomaly_detected_reasoning": (
                        "True, because planned antenna count (12) does not match "
                        "actual count (10), indicating 2 missing antennas."
                    ),
                    "report": "# Anomaly Detection Report - <Site ID>\n\n## Summary\nAnomaly detected..."
                },
                {
                    "anomaly_detected": False,
                    "anomaly_detected_reasoning": (
                        "False, because all planned antennas (12) are present in "
                        "post-construction images with no discrepancies identified."
                    ),
                    "report": "# Anomaly Detection Report - <Site ID>\n\n## Summary\nNo anomalies detected..."
                },
                {
                    "anomaly_detected": True,
                    "anomaly_detected_reasoning": (
                        "True, because evidence gap was recorded during image analysis due to occlusion."
                    ),
                    "report": "# Anomaly Detection Report - <Site ID>\n\n## Summary\nAnomaly detected..."
                }
            ]
        }
    )
