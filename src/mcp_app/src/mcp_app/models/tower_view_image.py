# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Tower view image models for azimuth-based image retrieval."""

from pydantic import BaseModel, Field, ConfigDict, field_validator
from typing import Optional


class TowerViewImageQuery(BaseModel):
    """Model representing a query for tower view images by azimuth.

    Attributes:
        reference_lat: Latitude of the reference point (tower location) in decimal degrees.
        reference_lon: Longitude of the reference point (tower location) in decimal degrees.
        target_azimuth: Target azimuth in degrees (0-360) from the reference point.
        site_id: Site identifier used to filter images (e.g., SITE001).
        construction_phase: Construction phase filter (preconstruction or postconstruction).
        folder_name: Full folder path to filter images (matches the beginning of image_path).
    """

    reference_lat: float = Field(
        ...,
        description="Latitude of the reference point (tower location) in decimal degrees",
        ge=-90.0,
        le=90.0
    )
    reference_lon: float = Field(
        ...,
        description="Longitude of the reference point (tower location) in decimal degrees",
        ge=-180.0,
        le=180.0
    )
    target_azimuth: float = Field(
        ...,
        description="Target azimuth in degrees (0-360) from the reference point",
        ge=0.0,
        le=360.0
    )
    site_id: str = Field(
        ...,
        description="Site identifier used to filter images",
        min_length=1
    )
    construction_phase: str = Field(
        ...,
        description="Construction phase filter: preconstruction or postconstruction",
        pattern="^(preconstruction|postconstruction)$"
    )
    folder_name: str = Field(
        ...,
        description="Full folder path to filter images (matches the beginning of image_path)",
        min_length=1
    )

    @field_validator("folder_name")
    @classmethod
    def validate_folder_name(cls, v: str) -> str:
        """Validate and clean folder name.

        Args:
            v: Folder name value.

        Returns:
            Cleaned folder name without trailing slash.

        Raises:
            ValueError: If folder name is empty after cleaning.
        """
        cleaned = v.rstrip("/")
        if not cleaned:
            raise ValueError("folder_name must include at least one path segment")
        return cleaned

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "reference_lat": 12.3456,
                "reference_lon": -98.7654,
                "target_azimuth": 45.0,
                "site_id": "SITE001",
                "construction_phase": "postconstruction",
                "folder_name": "Sites/SITE001/Images/postconstruction/Center Out"
            }
        }
    )


class TowerViewImageResult(BaseModel):
    """Model representing a tower view image result from the database.

    Attributes:
        id: Database record ID.
        site_id: Site identifier.
        image_path: Full path to the image file.
        latitude: Image location latitude.
        longitude: Image location longitude.
        azimuth_degrees: Computed azimuth from reference point to image location.
        distance_meters: Distance from reference point in meters.
        distance_feet: Distance from reference point in feet.
        azimuth_tolerance: Angular difference between target and actual azimuth.
    """

    id: int = Field(..., description="Database record ID")
    site_id: str = Field(..., description="Site identifier")
    image_path: str = Field(..., description="Full path to the image file")
    latitude: float = Field(..., description="Image location latitude")
    longitude: float = Field(..., description="Image location longitude")
    azimuth_degrees: float = Field(
        ...,
        description="Computed azimuth from reference point to image location"
    )
    distance_meters: float = Field(
        ...,
        description="Distance from reference point in meters"
    )
    distance_feet: float = Field(
        ...,
        description="Distance from reference point in feet"
    )
    azimuth_tolerance: float = Field(
        ...,
        description="Angular difference between target and actual azimuth"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "id": 1,
                "site_id": "SITE001",
                "image_path": "Sites/SITE001/Images/postconstruction/Center Out/IMG_001.jpg",
                "latitude": 12.3460,
                "longitude": -98.7650,
                "azimuth_degrees": 45.5,
                "distance_meters": 150.0,
                "distance_feet": 492.1,
                "azimuth_tolerance": 0.5
            }
        }
    )


class TowerViewImageResponse(BaseModel):
    """Model representing the response from a tower view image query.

    Attributes:
        status: Response status ('success', 'no_match', or 'error').
        image: The matching image result (if found).
        query_parameters: The original query parameters.
        message: Optional message (used for no_match or error cases).
        error: Optional error message.
    """

    status: str = Field(
        ...,
        description="Response status",
        pattern="^(success|no_match|error)$"
    )
    image: Optional[TowerViewImageResult] = Field(
        None,
        description="The matching image result (if found)"
    )
    query_parameters: TowerViewImageQuery = Field(
        ...,
        description="The original query parameters"
    )
    message: Optional[str] = Field(
        None,
        description="Optional message (used for no_match or error cases)"
    )
    error: Optional[str] = Field(
        None,
        description="Optional error message"
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example_success": {
                "status": "success",
                "image": {
                    "id": 1,
                    "site_id": "SITE001",
                    "image_path": "Sites/SITE001/Images/postconstruction/Center Out/IMG_001.jpg",
                    "latitude": 12.3460,
                    "longitude": -98.7650,
                    "azimuth_degrees": 45.5,
                    "distance_meters": 150.0,
                    "distance_feet": 492.1,
                    "azimuth_tolerance": 0.5
                },
                "query_parameters": {
                    "reference_lat": 12.3456,
                    "reference_lon": -98.7654,
                    "target_azimuth": 45.0,
                    "site_id": "SITE001",
                    "construction_phase": "postconstruction",
                    "folder_name": "Sites/SITE001/Images/postconstruction/Center Out"
                }
            },
            "example_no_match": {
                "status": "no_match",
                "image": None,
                "query_parameters": {
                    "reference_lat": 12.3456,
                    "reference_lon": -98.7654,
                    "target_azimuth": 45.0,
                    "site_id": "SITE001",
                    "construction_phase": "postconstruction",
                    "folder_name": "Sites/SITE001/Images/postconstruction/Center Out"
                },
                "message": (
                    "No images found for azimuth 45.0 in site SITE001 (postconstruction) "
                    "folder Sites/SITE001/Images/postconstruction/Center Out"
                )
            }
        }
    )


__all__ = [
    "TowerViewImageQuery",
    "TowerViewImageResult",
    "TowerViewImageResponse",
]
