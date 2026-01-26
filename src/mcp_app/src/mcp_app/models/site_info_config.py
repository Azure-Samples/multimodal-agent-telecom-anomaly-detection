# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Site information Config model for representing construction and drone image data configuration."""

import json
from pydantic import BaseModel
from typing import Optional


class ImageCategoryConfig(BaseModel):
    """Represents configuration for a specific image category folder and its explanation."""
    folder: str
    explanation: str


class DroneImageSetConfig(BaseModel):
    """Defines the structure for drone image categories within a single construction phase."""
    access_road: Optional[ImageCategoryConfig] = None
    cable_run: Optional[ImageCategoryConfig] = None
    center_in: Optional[ImageCategoryConfig] = None
    center_out: Optional[ImageCategoryConfig] = None
    civil: Optional[ImageCategoryConfig] = None
    compound_flights: Optional[ImageCategoryConfig] = None
    downlook: Optional[ImageCategoryConfig] = None
    overall: Optional[ImageCategoryConfig] = None
    tower_flight: Optional[ImageCategoryConfig] = None
    uplook: Optional[ImageCategoryConfig] = None
    tso: Optional[ImageCategoryConfig] = None
    bsm: Optional[ImageCategoryConfig] = None
    csm: Optional[ImageCategoryConfig] = None
    drone_punch_photos: Optional[ImageCategoryConfig] = None
    wws: Optional[ImageCategoryConfig] = None


class DroneImageFoldersConfig(BaseModel):
    """Holds drone image configurations for both preconstruction and postconstruction phases."""
    preconstruction: Optional[DroneImageSetConfig] = None
    postconstruction: DroneImageSetConfig


class SiteInfoConfig(BaseModel):
    """Represents the full configuration for a site."""
    construction_design_filename: str
    images_folder: str
    drone_image_folders: DroneImageFoldersConfig

    @classmethod
    def load_from_bytes(cls, bytes: bytes) -> "SiteInfoConfig":
        """Deserialize a SiteInfoConfig object from a byte stream containing JSON data.

        Args:
            bytes (bytes): Byte stream of JSON-encoded site configuration.

        Returns:
            SiteInfoConfig: Parsed configuration object.
        """
        json_str = bytes.decode('utf-8')
        json_dict = json.loads(json_str)
        return cls(**json_dict)
