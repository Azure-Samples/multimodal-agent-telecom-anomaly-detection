# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Tests for anomaly detection endpoint with trace capture."""

import json
from unittest.mock import AsyncMock, Mock, patch

import pytest
import azure.functions as func

from agent_app.models.detector_report import DetectorReport
from agent_app.models.agent_interaction import (
    AgentFramework,
    AgentInteraction,
    AgentMessage,
    MessageRole,
)
from agent_app.routes.anomaly import anomaly


@pytest.fixture
def mock_agent_config():
    """Create a mock agent configuration with proper structure."""
    mock_agent = Mock()
    mock_agent.status = Mock()
    mock_agent.status.value = "active"

    mock_config = Mock()
    mock_config.config_name = "test_config"
    mock_config.config_version = "1.0.0"
    mock_config.agents = [mock_agent]  # List of active agents

    return mock_config


@pytest.fixture
def mock_request():
    """Create a mock HTTP request."""
    request = Mock(spec=func.HttpRequest)
    request.get_json = Mock(return_value={
        "site_id": "test-site-001",
        "anomaly_id": "test-anom-123"
    })
    request.params = {}
    return request


@pytest.fixture
def sample_interaction_trace():
    """Create a sample AgentInteraction trace for testing."""
    return AgentInteraction(
        interaction_id="test-trace-001",
        framework=AgentFramework.AGENT_FRAMEWORK,
        messages=[
            AgentMessage(
                role=MessageRole.USER,
                content="Analyze anomaly test-anom-123 at site test-site-001.",
                metadata={"source": "initial_prompt"}
            ),
            AgentMessage(
                role=MessageRole.ASSISTANT,
                content="Analysis complete: No issues detected",
                agent_id="agent_0"
            )
        ],
        total_tokens=250,
        total_cost=0.005,
        duration_ms=1500,
        metadata={"final_state": "completed", "event_count": 2}
    )


class TestAnomalyEndpointTraceCapture:
    """Test suite for anomaly endpoint with trace capture functionality."""

    @pytest.mark.asyncio
    @patch('agent_app.routes.anomaly.create_file_service')
    @patch('agent_app.routes.anomaly.get_shared_credential')
    @patch('agent_app.routes.anomaly.get_default_loader')
    @patch('agent_app.routes.anomaly.AgentOrchestrationService')
    @patch('agent_app.routes.anomaly.get_app_config')
    async def test_anomaly_endpoint_includes_trace_in_response(
        self,
        mock_get_app_config,
        mock_service_class,
        mock_get_default_loader,
        mock_get_shared_credential,
        mock_create_file_service,
        mock_request,
        mock_agent_config,
        sample_interaction_trace
    ):
        """Test that anomaly endpoint includes interaction trace in response."""
        # Setup mocks
        mock_loader = Mock()
        mock_loader.load.return_value = mock_agent_config
        mock_get_default_loader.return_value = mock_loader

        mock_app_config = Mock()
        mock_app_config.agent_config_name = "test_config"
        mock_app_config.agent_config_version = "1.0.0"
        mock_get_app_config.return_value = mock_app_config

        # Mock credential
        mock_credential = Mock()
        mock_get_shared_credential.return_value = mock_credential

        # Mock service instance to return DetectorReport and trace
        mock_detector_report = DetectorReport(
            anomaly_detected=False,
            anomaly_detected_reasoning="All criteria met, no discrepancies found.",
            report="# Anomaly Detection Report\n\nAnalysis complete: No issues detected"
        )
        mock_service = Mock()
        mock_service._initialize = AsyncMock()
        mock_service.run_workflow = AsyncMock(
            return_value=(mock_detector_report, sample_interaction_trace)
        )
        mock_service_class.return_value = mock_service

        # Call endpoint
        response = await anomaly(mock_request)

        # Verify response
        assert response.status_code == 200
        assert response.mimetype == "application/json"

        response_data = json.loads(response.get_body().decode())

        # Verify basic response fields
        assert response_data["site_id"] == "test-site-001"
        assert response_data["anomaly_id"] == "test-anom-123"
        assert "Analysis complete" in response_data["result"]

        # Verify trace is included
        assert "agent_interaction" in response_data
        assert response_data["agent_interaction"] is not None

        # Verify trace structure
        trace = response_data["agent_interaction"]
        assert trace["interaction_id"] == "test-trace-001"
        assert trace["framework"] == "agent_framework"
        assert len(trace["messages"]) == 2
        assert trace["total_tokens"] == 250
        assert trace["duration_ms"] == 1500

    @pytest.mark.asyncio
    @patch('agent_app.routes.anomaly.create_file_service')
    @patch('agent_app.routes.anomaly.get_shared_credential')
    @patch('agent_app.routes.anomaly.get_default_loader')
    @patch('agent_app.routes.anomaly.AgentOrchestrationService')
    @patch('agent_app.routes.anomaly.get_app_config')
    async def test_anomaly_endpoint_handles_missing_trace(
        self,
        mock_get_app_config,
        mock_service_class,
        mock_get_default_loader,
        mock_get_shared_credential,
        mock_create_file_service,
        mock_request,
        mock_agent_config
    ):
        """Test that endpoint handles case when trace is None."""
        # Setup mocks
        mock_loader = Mock()
        mock_loader.load.return_value = mock_agent_config
        mock_get_default_loader.return_value = mock_loader

        mock_app_config = Mock()
        mock_app_config.agent_config_name = "test_config"
        mock_app_config.agent_config_version = "1.0.0"
        mock_get_app_config.return_value = mock_app_config

        # Mock credential
        mock_credential = Mock()
        mock_get_shared_credential.return_value = mock_credential

        # Mock service instance to return DetectorReport but NO trace
        mock_detector_report = DetectorReport(
            anomaly_detected=False,
            anomaly_detected_reasoning="Analysis complete with no anomalies.",
            report="# Anomaly Detection Report\n\nAnalysis complete"
        )
        mock_service = Mock()
        mock_service._initialize = AsyncMock()
        mock_service.run_workflow = AsyncMock(
            return_value=(mock_detector_report, None)  # No trace
        )
        mock_service_class.return_value = mock_service

        # Call endpoint
        response = await anomaly(mock_request)

        # Verify response
        assert response.status_code == 200
        response_data = json.loads(response.get_body().decode())

        # Trace should be null when not available
        assert "agent_interaction" in response_data
        assert response_data["agent_interaction"] is None

    @pytest.mark.asyncio
    @patch('agent_app.routes.anomaly.create_file_service')
    @patch('agent_app.routes.anomaly.get_shared_credential')
    @patch('agent_app.routes.anomaly.get_default_loader')
    @patch('agent_app.routes.anomaly.AgentOrchestrationService')
    @patch('agent_app.routes.anomaly.get_app_config')
    async def test_trace_includes_messages(
        self,
        mock_get_app_config,
        mock_service_class,
        mock_get_default_loader,
        mock_get_shared_credential,
        mock_create_file_service,
        mock_request,
        mock_agent_config,
        sample_interaction_trace
    ):
        """Test that trace includes message history."""
        # Setup
        mock_loader = Mock()
        mock_loader.load.return_value = mock_agent_config
        mock_get_default_loader.return_value = mock_loader

        mock_app_config = Mock()
        mock_app_config.agent_config_name = "test_config"
        mock_app_config.agent_config_version = "1.0.0"
        mock_get_app_config.return_value = mock_app_config

        # Mock credential
        mock_credential = Mock()
        mock_get_shared_credential.return_value = mock_credential

        mock_detector_report = DetectorReport(
            anomaly_detected=True,
            anomaly_detected_reasoning="Discrepancy found in trace test.",
            report="# Anomaly Detection Report\n\nDone"
        )
        mock_service = Mock()
        mock_service._initialize = AsyncMock()
        mock_service.run_workflow = AsyncMock(
            return_value=(mock_detector_report, sample_interaction_trace)
        )
        mock_service_class.return_value = mock_service

        # Call endpoint
        response = await anomaly(mock_request)
        response_data = json.loads(response.get_body().decode())

        # Verify messages
        messages = response_data["agent_interaction"]["messages"]
        assert len(messages) == 2

        # User message
        assert messages[0]["role"] == "user"
        assert "Analyze anomaly" in messages[0]["content"]

        # Assistant message
        assert messages[1]["role"] == "assistant"
        assert "Analysis complete" in messages[1]["content"]

    @pytest.mark.asyncio
    @patch('agent_app.routes.anomaly.create_file_service')
    @patch('agent_app.routes.anomaly.get_shared_credential')
    @patch('agent_app.routes.anomaly.get_default_loader')
    @patch('agent_app.routes.anomaly.AgentOrchestrationService')
    @patch('agent_app.routes.anomaly.get_app_config')
    async def test_trace_json_serialization(
        self,
        mock_get_app_config,
        mock_service_class,
        mock_get_default_loader,
        mock_get_shared_credential,
        mock_create_file_service,
        mock_request,
        mock_agent_config,
        sample_interaction_trace
    ):
        """Test that AgentInteraction serializes correctly to JSON."""
        # Setup
        mock_loader = Mock()
        mock_loader.load.return_value = mock_agent_config
        mock_get_default_loader.return_value = mock_loader

        # Mock credential
        mock_credential = Mock()
        mock_get_shared_credential.return_value = mock_credential

        mock_app_config = Mock()
        mock_app_config.agent_config_name = "test_config"
        mock_app_config.agent_config_version = "1.0.0"
        mock_get_app_config.return_value = mock_app_config

        mock_detector_report = DetectorReport(
            anomaly_detected=True,
            anomaly_detected_reasoning="Service initialization test - anomaly detected.",
            report="# Anomaly Detection Report\n\nDone"
        )
        mock_service = Mock()
        mock_service._initialize = AsyncMock()
        mock_service.run_workflow = AsyncMock(
            return_value=(mock_detector_report, sample_interaction_trace)
        )
        mock_service_class.return_value = mock_service

        # Call endpoint
        response = await anomaly(mock_request)

        # Should not raise JSON decode errors
        response_data = json.loads(response.get_body().decode())

        # Verify JSON structure is valid
        assert isinstance(response_data, dict)
        assert isinstance(response_data["agent_interaction"], dict)
        assert isinstance(response_data["agent_interaction"]["messages"], list)
        assert isinstance(response_data["agent_interaction"]["metadata"], dict)

    @pytest.mark.asyncio
    @patch('agent_app.routes.anomaly.get_shared_credential')
    @patch('agent_app.routes.anomaly.get_default_loader')
    @patch('agent_app.routes.anomaly.AgentOrchestrationService')
    @patch('agent_app.routes.anomaly.get_app_config')
    async def test_error_when_service_initialization_fails(
        self,
        mock_get_app_config,
        mock_service_class,
        mock_get_default_loader,
        mock_get_shared_credential,
        mock_request,
        mock_agent_config
    ):
        """Test error handling when service initialization fails."""
        # Setup
        mock_loader = Mock()
        mock_loader.load.return_value = mock_agent_config
        mock_get_default_loader.return_value = mock_loader

        mock_app_config = Mock()
        mock_app_config.agent_config_name = "test_config"
        mock_app_config.agent_config_version = "1.0.0"
        mock_get_app_config.return_value = mock_app_config

        # Mock credential
        mock_credential = Mock()
        mock_get_shared_credential.return_value = mock_credential

        # Simulate service initialization failure
        mock_service_class.side_effect = ValueError("Azure OpenAI endpoint not configured")

        response = await anomaly(mock_request)

        # Should return 500 Internal Server Error
        assert response.status_code == 500
        response_data = json.loads(response.get_body().decode())
        assert "error" in response_data
        assert "workflow failed" in response_data["error"].lower()

    @pytest.mark.asyncio
    @patch('agent_app.routes.anomaly.create_file_service')
    @patch('agent_app.routes.anomaly.get_shared_credential')
    @patch('agent_app.routes.anomaly.get_default_loader')
    @patch('agent_app.routes.anomaly.AgentOrchestrationService')
    @patch('agent_app.routes.anomaly.get_app_config')
    async def test_saves_markdown_report_to_storage(
        self,
        mock_get_app_config,
        mock_service_class,
        mock_get_default_loader,
        mock_get_shared_credential,
        mock_create_file_service,
        mock_request,
        mock_agent_config,
        sample_interaction_trace
    ):
        """Test that markdown report is saved to storage after successful analysis."""
        # Setup mocks
        mock_loader = Mock()
        mock_loader.load.return_value = mock_agent_config
        mock_get_default_loader.return_value = mock_loader

        mock_app_config = Mock()
        mock_app_config.agent_config_name = "test_config"
        mock_app_config.agent_config_version = "1.0.0"
        mock_get_app_config.return_value = mock_app_config

        mock_credential = Mock()
        mock_get_shared_credential.return_value = mock_credential

        # Mock file service
        mock_file_service = Mock()
        mock_create_file_service.return_value = mock_file_service

        # Mock service instance to return DetectorReport
        mock_detector_report = DetectorReport(
            anomaly_detected=False,
            anomaly_detected_reasoning="No anomalies found during analysis.",
            report="Analysis complete: No issues detected"
        )
        mock_service = Mock()
        mock_service._initialize = AsyncMock()
        mock_service.run_workflow = AsyncMock(
            return_value=(mock_detector_report, sample_interaction_trace)
        )
        mock_service_class.return_value = mock_service

        # Call endpoint
        response = await anomaly(mock_request)

        # Verify response is successful
        assert response.status_code == 200

        # Verify file service was called to save markdown
        mock_create_file_service.assert_called_once()
        mock_file_service.save_file.assert_called_once()

        # Verify save_file was called with correct parameters
        call_args = mock_file_service.save_file.call_args
        saved_content = call_args[0][0].decode('utf-8')

        # Check markdown content structure
        assert "# Anomaly Detection Report — test-site-001" in saved_content
        assert "Site: test-site-001" in saved_content
        assert "Anomaly: test-anom-123" in saved_content
        assert "Analysis complete: No issues detected" in saved_content

        # Check save parameters
        assert call_args[1]['type'] == 'md'
        assert call_args[1]['path'] == 'Sites/test-site-001/anomaly_results/test-anom-123_result'

    @pytest.mark.asyncio
    @patch('agent_app.routes.anomaly.create_file_service')
    @patch('agent_app.routes.anomaly.get_shared_credential')
    @patch('agent_app.routes.anomaly.get_default_loader')
    @patch('agent_app.routes.anomaly.AgentOrchestrationService')
    @patch('agent_app.routes.anomaly.get_app_config')
    async def test_continues_on_markdown_save_failure(
        self,
        mock_get_app_config,
        mock_service_class,
        mock_get_default_loader,
        mock_get_shared_credential,
        mock_create_file_service,
        mock_request,
        mock_agent_config,
        sample_interaction_trace
    ):
        """Test that endpoint continues successfully even if markdown save fails."""
        # Setup mocks
        mock_loader = Mock()
        mock_loader.load.return_value = mock_agent_config
        mock_get_default_loader.return_value = mock_loader

        mock_app_config = Mock()
        mock_app_config.agent_config_name = "test_config"
        mock_app_config.agent_config_version = "1.0.0"
        mock_get_app_config.return_value = mock_app_config

        mock_credential = Mock()
        mock_get_shared_credential.return_value = mock_credential

        # Mock file service to raise exception
        mock_file_service = Mock()
        mock_file_service.save_file.side_effect = Exception("Storage unavailable")
        mock_create_file_service.return_value = mock_file_service

        # Mock service instance to return DetectorReport
        mock_detector_report = DetectorReport(
            anomaly_detected=False,
            anomaly_detected_reasoning="Analysis completed successfully.",
            report="Analysis complete"
        )
        mock_service = Mock()
        mock_service._initialize = AsyncMock()
        mock_service.run_workflow = AsyncMock(
            return_value=(mock_detector_report, sample_interaction_trace)
        )
        mock_service_class.return_value = mock_service

        # Call endpoint
        response = await anomaly(mock_request)

        # Verify response is still successful despite save failure
        assert response.status_code == 200
        response_data = json.loads(response.get_body().decode())

        # Result should still be present
        assert response_data["result"] == "Analysis complete"
        assert response_data["agent_interaction"] is not None
