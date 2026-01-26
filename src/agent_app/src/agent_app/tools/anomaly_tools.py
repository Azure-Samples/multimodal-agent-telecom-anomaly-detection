# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Tools for anomaly detection and analysis.

This module provides tools that agents can use to retrieve anomaly information.
"""

from typing import Annotated

from pydantic import Field


def get_anomaly_description(
    site_id: Annotated[str, Field(description="Unique identifier for the site")],
    anomaly_id: Annotated[str, Field(description="Unique identifier for the anomaly")],
) -> str:
    """Retrieve a description of a specific anomaly.

    This is a mock implementation that returns sample anomaly data.
    In production, this would query a database or API.

    Args:
        site_id: The site identifier where the anomaly occurred
        anomaly_id: The anomaly identifier to retrieve

    Returns:
        A detailed description of the anomaly including metrics and context
    """
    # Mock anomaly database
    anomalies = {
        ("site-001", "anomaly-12345"): (
            "Anomaly Details:\n"
            "- Type: Network Traffic Spike\n"
            "- Severity: High\n"
            "- Detected: 2025-10-09 08:45:32 UTC\n"
            "- Metrics: Traffic increased by 450% over baseline\n"
            "- Duration: 15 minutes\n"
            "- Affected Services: API Gateway, Database Cluster\n"
            "- Root Cause Indicators: Unusual geographic distribution of requests"
        ),
        ("site-002", "anomaly-67890"): (
            "Anomaly Details:\n"
            "- Type: Memory Usage Anomaly\n"
            "- Severity: Medium\n"
            "- Detected: 2025-10-09 10:20:15 UTC\n"
            "- Metrics: Memory consumption at 92% for 20 consecutive minutes\n"
            "- Duration: Ongoing\n"
            "- Affected Services: Application Server Pool\n"
            "- Root Cause Indicators: Memory leak in recent deployment"
        ),
    }

    key = (site_id, anomaly_id)
    if key in anomalies:
        return anomalies[key]
    else:
        return (
            f"No detailed information found for anomaly '{anomaly_id}' at site '{site_id}'. "
            "This may be a new or unrecorded anomaly."
        )
