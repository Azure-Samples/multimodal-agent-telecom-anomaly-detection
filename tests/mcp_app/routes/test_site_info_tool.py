# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

import json
import unittest
from unittest.mock import MagicMock, patch

from mcp_app.models import SiteInfo
from mcp_app.routes.site_info_tool import _SITE_ID_PROPERTY_NAME, get_site_information


class TestGetSiteInfo(unittest.TestCase):

    def setUp(self):
        self.valid_site_id = "SITE001"
        self.invalid_site_id = ""
        self.valid_context = json.dumps({
            "arguments": {
                _SITE_ID_PROPERTY_NAME: self.valid_site_id
            }
        })
        self.invalid_context = json.dumps({
            "arguments": {
                _SITE_ID_PROPERTY_NAME: self.invalid_site_id
            }
        })

    @patch("mcp_app.routes.site_info_tool.site_info_retrieval_service.get_site_information")
    def test_get_site_info_success(self, mock_get_info):
        mock_result = MagicMock()
        mock_result.status = "success"
        mock_result.model_dump_json.return_value = SiteInfo(
            site_id=self.valid_site_id,
            construction_design_path="some/path",
            drone_image_folders=None,
            status="success",
            error=None
        ).model_dump_json()
        mock_get_info.return_value = mock_result
        response = get_site_information(self.valid_context)
        data = json.loads(response)
        self.assertEqual(data["status"], "success")
        self.assertEqual(data["site_id"], self.valid_site_id)

    def test_get_site_info_missing_site_id(self):
        response = get_site_information(self.invalid_context)
        data = json.loads(response)
        self.assertEqual(data["status"], "error")
        self.assertEqual(data["error"], "No 'site_id' provided")

    @patch("mcp_app.routes.site_info_tool.site_info_retrieval_service.get_site_information")
    def test_get_site_info_service_error(self, mock_get_info):
        mock_result = MagicMock()
        mock_result.status = "error"
        mock_result.error = "Site not found"
        mock_result.model_dump_json.return_value = SiteInfo(
            site_id=self.valid_site_id,
            construction_design_path="some/path",
            drone_image_folders=None,
            status="error",
            error="Site configuration not found for site 'SITE001'"
        ).model_dump_json()
        mock_get_info.return_value = mock_result

        response = get_site_information(self.valid_context)
        data = json.loads(response)
        self.assertEqual(data["status"], "error")
        self.assertEqual(data["error"], "Site configuration not found for site 'SITE001'")


if __name__ == "__main__":
    unittest.main()
