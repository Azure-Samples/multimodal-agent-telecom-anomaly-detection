# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Request models for agent_app API endpoints."""

from pydantic import BaseModel, Field


class AnomalyRequest(BaseModel):
    """Request model for anomaly detection endpoint.

    Attributes:
        site_id: Unique identifier for the site
        anomaly_id: Unique identifier for the anomaly rule (e.g., ANOM1)
    """

    site_id: str = Field(..., description="Unique identifier for the site")
    anomaly_id: str = Field(
        ...,
        description="Unique identifier for the anomaly rule (e.g., ANOM1)"
    )

    class Config:
        """Pydantic configuration."""

        json_schema_extra = {
            "example": {
                "site_id": "site-001",
                "anomaly_id": "anomaly-12345"
            }
        }
