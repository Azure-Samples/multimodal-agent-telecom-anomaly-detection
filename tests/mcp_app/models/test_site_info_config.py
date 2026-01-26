# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

import unittest
import json
from mcp_app.models.site_info_config import (
    SiteInfoConfig,
    DroneImageFoldersConfig,
    DroneImageSetConfig,
    ImageCategoryConfig
)


class TestSiteInfoConfigFromJson(unittest.TestCase):

    def setUp(self):
        self.config_dict = {
            "construction_design_filename": "CDs.pdf",
            "images_folder": "Images",
            "drone_image_folders": {
                "preconstruction": {
                    "access_road": {
                        "folder": "Access Road",
                        "explanation": "Images of the access road leading to the tower site"
                    },
                    "cable_run": {
                        "folder": "Cable Run",
                        "explanation": "Images showing cable routing and installation paths"
                    },
                    "center_in": {
                        "folder": "Center In",
                        "explanation": "Interior views of the tower center and internal equipment"
                    },
                    "center_out": {
                        "folder": "Center Out",
                        "explanation": "Exterior views of the tower center structure"
                    },
                    "civil": {
                        "folder": "Civil",
                        "explanation": "Civil engineering and foundation documentation images"
                    },
                    "compound_flights": {
                        "folder": "Compound Flights",
                        "explanation": "Aerial views of the entire compound and surrounding area"
                    },
                    "downlook": {
                        "folder": "Downlook",
                        "explanation": "Downward-looking drone images showing ground installations"
                    },
                    "overall": {
                        "folder": "Overall",
                        "explanation": "General overview images of the complete site"
                    },
                    "tower_flight": {
                        "folder": "Tower Flight",
                        "explanation": "Aerial images of the tower structure and antennas"
                    },
                    "uplook": {
                        "folder": "Uplook",
                        "explanation": "Upward-looking images showing tower heights and antenna configurations"
                    }
                },
                "postconstruction": {
                    "access_road": {
                        "folder": "Access Road",
                        "explanation": "Images of the access road leading to the tower site"
                    },
                    "cable_run": {
                        "folder": "Cable Run",
                        "explanation": "Images showing cable routing and installation paths"
                    },
                    "center_in": {
                        "folder": "Center In",
                        "explanation": "Interior views of the tower center and internal equipment"
                    },
                    "center_out": {
                        "folder": "Center Out",
                        "explanation": "Exterior views of the tower center structure"
                    },
                    "civil": {
                        "folder": "Civil",
                        "explanation": "Civil engineering and foundation documentation images"
                    },
                    "compound_flights": {
                        "folder": "Compound Flights",
                        "explanation": "Aerial views of the entire compound and surrounding area"
                    },
                    "downlook": {
                        "folder": "Downlook",
                        "explanation": "Downward-looking drone images showing ground installations"
                    },
                    "overall": {
                        "folder": "Overall",
                        "explanation": "General overview images of the complete site"
                    },
                    "tower_flight": {
                        "folder": "Tower Flight",
                        "explanation": "Aerial images of the tower structure and antennas"
                    },
                    "uplook": {
                        "folder": "Uplook",
                        "explanation": "Upward-looking images showing tower heights and antenna configurations"
                    }
                }
            }
        }

        self.config_bytes = json.dumps(self.config_dict).encode("utf-8")

    def test_load_from_bytes(self):
        config = SiteInfoConfig.load_from_bytes(self.config_bytes)

        self.assertEqual(config.construction_design_filename, "CDs.pdf")
        self.assertEqual(config.images_folder, "Images")

        # Check nested structure
        self.assertIsInstance(config.drone_image_folders, DroneImageFoldersConfig)
        self.assertIsInstance(config.drone_image_folders.preconstruction, DroneImageSetConfig)
        self.assertIsInstance(config.drone_image_folders.preconstruction.access_road, ImageCategoryConfig)

        # Check specific values
        self.assertEqual(
            config.drone_image_folders.preconstruction.access_road.folder,
            "Access Road"
        )
        self.assertEqual(
            config.drone_image_folders.preconstruction.access_road.explanation,
            "Images of the access road leading to the tower site"
        )


if __name__ == "__main__":
    unittest.main()
