# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

import unittest
from mcp_app.models import SiteInfo, DroneImageFolders, DroneImageSet, ImageCategory


class TestSiteInfoModel(unittest.TestCase):

    def setUp(self):
        self.site_id = "SITE001"
        self.design_path = "/path/to/data/sites/SITE001/CDs.pdf"
        self.image_category = ImageCategory(
            path="/path/to/images/postconstruction/Access Road",
            explanation="Images of the access road leading to the tower site"
        )
        self.drone_image_set = DroneImageSet(
            access_road=self.image_category,
            cable_run=self.image_category,
            center_in=self.image_category,
            center_out=self.image_category,
            civil=self.image_category,
            compound_flights=self.image_category,
            downlook=self.image_category,
            overall=self.image_category,
            tower_flight=self.image_category,
            uplook=self.image_category
        )
        self.drone_folders = DroneImageFolders(
            preconstruction=self.drone_image_set,
            postconstruction=self.drone_image_set
        )

    def test_site_info_success(self):
        site_info = SiteInfo(
            site_id=self.site_id,
            construction_design_path=self.design_path,
            drone_image_folders=self.drone_folders,
            status="success",
            error=None
        )
        self.assertEqual(site_info.site_id, self.site_id)
        self.assertEqual(site_info.status, "success")
        self.assertIsNone(site_info.error)
        self.assertEqual(site_info.construction_design_path, self.design_path)
        self.assertIsInstance(site_info.drone_image_folders, DroneImageFolders)

    def test_site_info_error_only(self):
        site_info = SiteInfo(
            site_id=None,
            construction_design_path=None,
            drone_image_folders=None,
            status="error",
            error="Missing site ID"
        )
        self.assertEqual(site_info.status, "error")
        self.assertEqual(site_info.error, "Missing site ID")
        self.assertIsNone(site_info.site_id)
        self.assertIsNone(site_info.construction_design_path)
        self.assertIsNone(site_info.drone_image_folders)

    def test_model_dump_json(self):
        site_info = SiteInfo(
            site_id=self.site_id,
            construction_design_path=self.design_path,
            drone_image_folders=self.drone_folders,
            status="success",
            error=None
        )
        json_data = site_info.model_dump_json()
        self.assertIn(self.site_id, json_data)
        self.assertIn("success", json_data)
        self.assertIn("Access Road", json_data)


if __name__ == "__main__":
    unittest.main()
