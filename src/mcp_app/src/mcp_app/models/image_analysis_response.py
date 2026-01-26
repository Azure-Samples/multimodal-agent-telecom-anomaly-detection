# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Pydantic model for image analysis response."""

from typing import Literal, Optional
from pydantic import BaseModel, Field, ConfigDict


class ImageAnalysisResponse(BaseModel):
    """Response model for image analysis operations.

    Attributes:
        status: The status of the analysis operation, either "success" or "error"
        final_analysis: The complete analysis result text when successful
        error: Error message description when the analysis fails

    Example:
        >>> response = ImageAnalysisResponse(
        ...     status="success",
        ...     final_analysis="Observed antennas: 6 visible on upper ring facing east...",
        ...     error=None
        ... )
        >>> print(response.status)
        'success'
    """
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "status": "success",
                "final_analysis": "Observed antennas: 6 visible on upper ring facing east...",
                "error": None
            }
        }
    )

    status: Literal["success", "error"] = Field(
        ...,
        description="Status of the analysis operation"
    )
    final_analysis: Optional[str] = Field(
        None,
        min_length=1,
        description="The complete analysis result text",
    )
    error: Optional[str] = Field(
        None,
        description="Error message if the analysis failed"
    )
