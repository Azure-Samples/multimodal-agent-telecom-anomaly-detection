# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Unit tests for AzureMLSegmentationService."""

import pytest
from unittest.mock import patch
from mcp_app.services.azure_ml_segmentation_service import (
    AzureMLSegmentationService,
    get_segmentation_service
)


class TestAzureMLSegmentationService:
    """Test suite for Azure ML Segmentation Service."""

    @patch('mcp_app.services.azure_ml_segmentation_service.os.getenv')
    def test_initialization_with_env_vars(self, mock_getenv):
        """Test service initializes correctly with environment variables."""
        mock_getenv.side_effect = lambda key, default=None: {
            'AZURE_ML_SAM_ENDPOINT': 'https://test-sam-endpoint.ml.azure.com/score',
            'AZURE_ML_SUBSCRIPTION_ID': 'test-sub-id',
            'AZURE_ML_RESOURCE_GROUP': 'test-rg',
            'AZURE_ML_WORKSPACE_NAME': 'test-ws'
        }.get(key, default)

        service = AzureMLSegmentationService()

        assert service.endpoint_url == 'https://test-sam-endpoint.ml.azure.com/score'
        assert service.subscription_id == 'test-sub-id'
        assert service.resource_group == 'test-rg'
        assert service.workspace_name == 'test-ws'

    @patch('mcp_app.services.azure_ml_segmentation_service.os.getenv')
    def test_initialization_missing_endpoint_raises_error(self, mock_getenv):
        """Test initialization fails when SAM endpoint is missing."""
        mock_getenv.side_effect = lambda key, default=None: {
            'AZURE_ML_SUBSCRIPTION_ID': 'test-sub-id',
            'AZURE_ML_RESOURCE_GROUP': 'test-rg',
            'AZURE_ML_WORKSPACE_NAME': 'test-ws'
        }.get(key, default)

        with pytest.raises(ValueError, match="AZURE_ML_SAM_ENDPOINT"):
            AzureMLSegmentationService()

    @patch('mcp_app.services.azure_ml_segmentation_service.os.getenv')
    def test_get_segmentation_service_singleton(self, mock_getenv):
        """Test get_segmentation_service returns singleton instance."""
        mock_getenv.side_effect = lambda key, default=None: {
            'AZURE_ML_SAM_ENDPOINT': 'https://test-sam-endpoint.ml.azure.com/score',
            'AZURE_ML_SUBSCRIPTION_ID': 'test-sub-id',
            'AZURE_ML_RESOURCE_GROUP': 'test-rg',
            'AZURE_ML_WORKSPACE_NAME': 'test-ws'
        }.get(key, default)

        # Clear any existing instance
        import mcp_app.services.azure_ml_segmentation_service
        mcp_app.services.azure_ml_segmentation_service._segmentation_service = None

        service1 = get_segmentation_service()
        service2 = get_segmentation_service()

        assert service1 is service2  # Same instance
