# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Site information model for representing construction and drone image data."""

from pydantic import BaseModel, Field, ConfigDict
from typing import Optional


class ImageCategory(BaseModel):
    """Model representing a single image category with its path and explanation.

    Attributes:
        path: File system path to the image folder.
        explanation: Description of the image category.
    """
    path: str = Field(..., description="File system path to the image folder")
    explanation: str = Field(..., description="Description of the image category")


class DroneImageSet(BaseModel):
    """Model representing a set of drone image categories for a construction phase.

    Attributes:
        access_road: Images of access leading up to the site/tower/equipment location(s).
        cable_run: Images of the cable runs from the cabinets to the antennas.
        center_in: Images of the antennas from the centerline looking at the antenna.
        center_out: Images of Antenna Centerline looking out from the tower.
        civil: Images of Civil construction close-out (Equipment, cabling, tags, serial numbers, etc.)
        compound_flights: Images of flight looking down on the site equipment compound area.
        downlook: Images above the antenna centerline looking at the antennas.
        overall: Overall view of the site/tower/compound/equipment typically from above.
        tower_flight: Flight of the overall tower without specific objectives beyond complete structure capture.
        uplook: Pictures below the antenna centerline looking up at the antennas or other equipment.
        tso: Tower Structural Overview.
        bsm: Building Images.
        csm: Compound Images.
        drone_punch_photos: Photos from drone for close-out package punch list.
        wws: Images of Walking Working Surfaces.
    """
    access_road: Optional[ImageCategory] = None
    cable_run: Optional[ImageCategory] = None
    center_in: Optional[ImageCategory] = None
    center_out: Optional[ImageCategory] = None
    civil: Optional[ImageCategory] = None
    compound_flights: Optional[ImageCategory] = None
    downlook: Optional[ImageCategory] = None
    overall: Optional[ImageCategory] = None
    tower_flight: Optional[ImageCategory] = None
    uplook: Optional[ImageCategory] = None
    tso: Optional[ImageCategory] = None
    bsm: Optional[ImageCategory] = None
    csm: Optional[ImageCategory] = None
    drone_punch_photos: Optional[ImageCategory] = None
    wws: Optional[ImageCategory] = None


class DroneImageFolders(BaseModel):
    """Model representing drone image folders for different construction phases.

    Attributes:
        preconstruction: Drone images taken before construction.
        postconstruction: Drone images taken after construction.
    """
    preconstruction: Optional[DroneImageSet] = None
    postconstruction: DroneImageSet


class SiteInfo(BaseModel):
    """Model representing site information including design and drone imagery.

    Attributes:
        site_id: Unique identifier for the site.
        construction_design_path: Path to the construction design file.
        drone_image_folders: Drone image folders organized by phase.
        status: Status of the site information retrieval (e.g., 'success').
    """

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "site_id": "SITE001",
                "construction_design_path": "/path/to/data/sites/SITE001/CDs.pdf",
                "drone_image_folders": {
                    "preconstruction": None,
                    "postconstruction": {
                        "access_road": {
                            "path": "/path/to/images/postconstruction/Access Road",
                            "explanation": "Images of the access road leading to the tower site"
                        },
                        "cable_run": {
                            "path": "/path/to/images/postconstruction/Cable Run",
                            "explanation": "Images showing cable routing and installation paths"
                        },
                        "center_in": {
                            "path": "/path/to/images/postconstruction/Center In",
                            "explanation": "Interior views of the tower center and internal equipment"
                        },
                        "center_out": {
                            "path": "/path/to/images/postconstruction/Center Out",
                            "explanation": "Exterior views of the tower center structure"
                        },
                        "civil": {
                            "path": "/path/to/images/postconstruction/Civil",
                            "explanation": "Civil engineering and foundation documentation images"
                        },
                        "compound_flights": {
                            "path": "/path/to/images/postconstruction/Compound Flights",
                            "explanation": "Aerial views of the entire compound and surrounding area"
                        },
                        "downlook": {
                            "path": "/path/to/images/postconstruction/Downlook",
                            "explanation": "Downward-looking drone images showing ground installations"
                        },
                        "overall": {
                            "path": "/path/to/images/postconstruction/Overall",
                            "explanation": "General overview images of the complete site"
                        },
                        "tower_flight": {
                            "path": "/path/to/images/postconstruction/Tower Flight",
                            "explanation": "Aerial images of the tower structure and antennas"
                        },
                        "uplook": {
                            "path": "/path/to/images/postconstruction/Uplook",
                            "explanation": "Upward-looking images showing tower heights and antenna configurations"
                        }
                    }
                },
                "status": "success",
                "error": None
            }
        }
    )

    site_id: Optional[str] = Field(..., description="Unique identifier for the site")
    construction_design_path: Optional[str] = Field(..., description="Path to the construction design file")
    drone_image_folders: Optional[DroneImageFolders] = Field(..., description="Drone image folders organized by phase")
    status: str = Field(..., description="Status of the site information retrieval")
    error: Optional[str] = Field(default=None, description="Error Message")
