# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Unit tests for AzureMLDepthService."""

import pytest
from unittest.mock import patch
from mcp_app.services.azure_ml_depth_service import (
    AzureMLDepthService,
    get_depth_service
)


class TestAzureMLDepthService:
    """Test suite for Azure ML Depth Service."""

    @patch('mcp_app.services.azure_ml_depth_service.os.getenv')
    def test_initialization_with_env_vars(self, mock_getenv):
        """Test service initializes correctly with environment variables."""
        mock_getenv.side_effect = lambda key, default=None: {
            'AZURE_ML_DAM_ENDPOINT': 'https://test-dam-endpoint.ml.azure.com/score',
            'AZURE_ML_SUBSCRIPTION_ID': 'test-sub-id',
            'AZURE_ML_RESOURCE_GROUP': 'test-rg',
            'AZURE_ML_WORKSPACE_NAME': 'test-ws',
            'AZURE_ML_DEPTH_ENCODER': 'vitb',
            'AZURE_ML_DEPTH_METRIC': 'kitti',
            'AZURE_ML_DEPTH_MAX_DEPTH': '40.0'
        }.get(key, default)

        service = AzureMLDepthService()

        assert service.endpoint_url == 'https://test-dam-endpoint.ml.azure.com/score'
        assert service.encoder == 'vitb'
        assert service.metric_depth == 'kitti'
        assert service.max_depth == '40.0'  # String, not float

    @patch('mcp_app.services.azure_ml_depth_service.os.getenv')
    def test_initialization_with_defaults(self, mock_getenv):
        """Test service uses default values when env vars not set."""
        mock_getenv.side_effect = lambda key, default=None: {
            'AZURE_ML_DAM_ENDPOINT': 'https://test-dam-endpoint.ml.azure.com/score',
            'AZURE_ML_SUBSCRIPTION_ID': 'test-sub-id',
            'AZURE_ML_RESOURCE_GROUP': 'test-rg',
            'AZURE_ML_WORKSPACE_NAME': 'test-ws'
        }.get(key, default)

        service = AzureMLDepthService()

        assert service.encoder == 'vitb'  # default
        assert service.metric_depth == 'kitti'  # default
        assert service.max_depth == '40.0'  # default

    @patch('mcp_app.services.azure_ml_depth_service.os.getenv')
    def test_initialization_missing_endpoint_raises_error(self, mock_getenv):
        """Test initialization fails when DAM endpoint is missing."""
        mock_getenv.side_effect = lambda key, default=None: {
            'AZURE_ML_SUBSCRIPTION_ID': 'test-sub-id',
            'AZURE_ML_RESOURCE_GROUP': 'test-rg',
            'AZURE_ML_WORKSPACE_NAME': 'test-ws'
        }.get(key, default)

        with pytest.raises(ValueError, match="AZURE_ML_DAM_ENDPOINT"):
            AzureMLDepthService()

    @patch('mcp_app.services.azure_ml_depth_service.os.getenv')
    def test_get_depth_service_singleton(self, mock_getenv):
        """Test get_depth_service returns singleton instance."""
        mock_getenv.side_effect = lambda key, default=None: {
            'AZURE_ML_DAM_ENDPOINT': 'https://test-dam-endpoint.ml.azure.com/score',
            'AZURE_ML_SUBSCRIPTION_ID': 'test-sub-id',
            'AZURE_ML_RESOURCE_GROUP': 'test-rg',
            'AZURE_ML_WORKSPACE_NAME': 'test-ws'
        }.get(key, default)

        # Clear any existing instance
        import mcp_app.services.azure_ml_depth_service
        mcp_app.services.azure_ml_depth_service._depth_service = None

        service1 = get_depth_service()
        service2 = get_depth_service()

        assert service1 is service2  # Same instance
