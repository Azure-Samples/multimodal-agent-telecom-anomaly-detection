# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

import unittest
import os
from unittest.mock import patch
from pydantic import ValidationError

from mcp_app.services import SiteInfoRetrievalService
from mcp_app.models import SiteInfo
from mcp_app.models import SiteInfoConfig, DroneImageFoldersConfig, DroneImageSetConfig, ImageCategoryConfig


class TestInformationRetrievalService(unittest.TestCase):

    def setUp(self):
        self.service = SiteInfoRetrievalService()
        self.site_id = "SITE001"

        # Create mock image categories
        self.mock_category = ImageCategoryConfig(folder="Access Road", explanation="desc")

        # Create mock drone image sets
        self.mock_drone_set = DroneImageSetConfig(
            access_road=self.mock_category,
            cable_run=self.mock_category,
            center_in=self.mock_category,
            center_out=self.mock_category,
            civil=self.mock_category,
            compound_flights=self.mock_category,
            downlook=self.mock_category,
            overall=self.mock_category,
            tower_flight=self.mock_category,
            uplook=self.mock_category,
            tso=self.mock_category,
            bsm=self.mock_category,
            csm=self.mock_category,
            drone_punch_photos=self.mock_category,
            wws=self.mock_category
        )

        # Create full config
        self.mock_config = SiteInfoConfig(
            construction_design_filename="CD.pdf",
            images_folder="Images",
            drone_image_folders=DroneImageFoldersConfig(
                preconstruction=None,
                postconstruction=self.mock_drone_set
            )
        )

    @patch("mcp_app.services.site_info_retrieval_service.file_service")
    @patch("mcp_app.models.site_info_config.SiteInfoConfig.load_from_bytes")
    def test_get_site_information_success(self, mock_load_config, mock_file_service):
        mock_load_config.return_value = self.mock_config
        mock_file_service.get_file.return_value = b"{}"
        mock_file_service.is_folder_empty.return_value = False
        mock_file_service.exists_at_path.return_value = True

        result = self.service.get_site_information(self.site_id)

        self.assertEqual(result.status, "success")
        self.assertIsInstance(result, SiteInfo)
        self.assertEqual(result.site_id, self.site_id)

    @patch("mcp_app.services.site_info_retrieval_service.file_service")
    def test_get_site_information_config_not_found(self, mock_file_service):
        mock_file_service.get_file.side_effect = FileNotFoundError("Not found")

        result = self.service.get_site_information(self.site_id)

        self.assertEqual(result.status, "error")
        self.assertEqual(result.error, "Site configuration not found or could not be loaded for site_id: 'SITE001'")

    @patch("mcp_app.services.site_info_retrieval_service.file_service")
    @patch("mcp_app.models.site_info_config.SiteInfoConfig.load_from_bytes")
    def test_get_site_information_invalid_config(self, mock_load_config, mock_file_service):
        mock_file_service.get_file.return_value = b"{}"
        mock_error = ValidationError.from_exception_data(
            title="SiteInfoConfig",
            line_errors=[
                {
                    "type": "string_type",
                    "loc": ("field_name",),
                    "input": 123,
                }
            ]
        )

        mock_load_config.side_effect = mock_error

        result = self.service.get_site_information(self.site_id)

        self.assertEqual(result.status, "error")
        self.assertEqual(result.error, "Site configuration not found or could not be loaded for site_id: 'SITE001'")

    @patch("mcp_app.services.site_info_retrieval_service.file_service")
    @patch("mcp_app.models.site_info_config.SiteInfoConfig.load_from_bytes")
    def test_get_site_information_missing_design_file(self, mock_load_config, mock_file_service):
        mock_load_config.return_value = self.mock_config
        mock_file_service.get_file.return_value = b"{}"
        mock_file_service.exists_at_path.side_effect = lambda path: "CD.pdf" not in path

        result = self.service.get_site_information(self.site_id)

        self.assertEqual(result.status, "error")
        self.assertEqual(result.error, "Construction design not found.")

    @patch("mcp_app.services.site_info_retrieval_service.file_service")
    @patch("mcp_app.models.site_info_config.SiteInfoConfig.load_from_bytes")
    def test_get_site_information_missing_image_folder(self, mock_load_config, mock_file_service):
        mock_load_config.return_value = self.mock_config
        mock_file_service.get_file.return_value = b"{}"

        def exists_side_effect(path):
            if "CD.pdf" in path:
                return True
            if "Access Road" in path:
                return False
            return True

        mock_file_service.exists_at_path.side_effect = exists_side_effect

        result = self.service.get_site_information(self.site_id)

        self.assertEqual(result.status, "error")
        error_path = os.path.join("postconstruction", "Access Road")
        self.assertEqual(result.error, f"Image Folder '{error_path}' not found or is empty.")

    @patch("mcp_app.services.site_info_retrieval_service.file_service")
    @patch("mcp_app.models.site_info_config.SiteInfoConfig.load_from_bytes")
    def test_get_site_information_empty_image_folder(self, mock_load_config, mock_file_service):
        mock_load_config.return_value = self.mock_config
        mock_file_service.get_file.return_value = b"{}"
        mock_file_service.exists_at_path.return_value = True
        mock_file_service.is_folder_empty.return_value = True

        result = self.service.get_site_information(self.site_id)

        self.assertEqual(result.status, "error")
        error_path = os.path.join("postconstruction", "Access Road")
        self.assertEqual(result.error, f"Image Folder '{error_path}' not found or is empty.")


if __name__ == "__main__":
    unittest.main()
