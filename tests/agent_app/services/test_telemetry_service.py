# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Tests for TelemetryService.

This module tests the telemetry service including Application Insights integration,
custom events, metrics, exceptions, and dependency tracking.
"""

import logging
from unittest.mock import MagicMock, patch

import pytest

from agent_app.models.agent_interaction import (
    AgentFramework,
    AgentInteraction,
    AgentMessage,
    MessageRole,
    ToolCall,
    ToolCallStatus,
)
from agent_app.services.telemetry_service import TelemetryService, get_telemetry_service


class TestTelemetryService:
    """Test suite for TelemetryService class."""

    @pytest.fixture(autouse=True)
    def reset_singleton(self):
        """Reset singleton instance before each test."""
        TelemetryService._instance = None
        # Clear any existing telemetry service
        import agent_app.services.telemetry_service
        agent_app.services.telemetry_service._telemetry_service = None
        yield
        TelemetryService._instance = None
        agent_app.services.telemetry_service._telemetry_service = None

    @pytest.fixture
    def mock_env_disabled(self, monkeypatch, caplog):
        """Mock environment with telemetry disabled."""
        monkeypatch.delenv("APPLICATIONINSIGHTS_CONNECTION_STRING", raising=False)
        monkeypatch.setenv("TELEMETRY_ENABLED", "false")
        caplog.set_level(logging.INFO)

    @pytest.fixture
    def mock_env_enabled(self, monkeypatch, caplog):
        """Mock environment with telemetry enabled."""
        monkeypatch.setenv(
            "APPLICATIONINSIGHTS_CONNECTION_STRING",
            "InstrumentationKey=test-key;IngestionEndpoint=https://test.in.applicationinsights.azure.com/"
        )
        monkeypatch.setenv("TELEMETRY_ENABLED", "true")
        monkeypatch.setenv("TELEMETRY_SAMPLE_RATE", "1.0")
        caplog.set_level(logging.INFO)

    def test_singleton_pattern(self, mock_env_disabled):
        """Test that TelemetryService follows singleton pattern."""
        service1 = TelemetryService()
        service2 = TelemetryService()
        assert service1 is service2

    def test_get_telemetry_service_singleton(self, mock_env_disabled):
        """Test that get_telemetry_service returns singleton instance."""
        service1 = get_telemetry_service()
        service2 = get_telemetry_service()
        assert service1 is service2

    def test_initialization_no_connection_string(self, mock_env_disabled, caplog):
        """Test initialization without Application Insights connection string."""
        service = TelemetryService()

        assert service.enabled is False
        assert service.tracer is None
        assert service.meter is None
        assert "APPLICATIONINSIGHTS_CONNECTION_STRING not set" in caplog.text

    @patch('agent_app.services.telemetry_service.trace.get_tracer')
    @patch('agent_app.services.telemetry_service.metrics.get_meter')
    def test_initialization_with_connection_string(
        self, mock_get_meter, mock_get_tracer, mock_env_enabled, caplog
    ):
        """Test initialization with Application Insights connection string.

        Note: configure_azure_monitor is NOT called here because the Agent Framework
        already calls setup_observability() in app.py. We only use the existing
        OpenTelemetry providers.
        """
        mock_tracer = MagicMock()
        mock_meter = MagicMock()
        mock_get_tracer.return_value = mock_tracer
        mock_get_meter.return_value = mock_meter

        service = TelemetryService()

        assert service.enabled is True
        assert service.tracer is mock_tracer
        assert service.meter is mock_meter
        assert "Telemetry service initialized using Agent Framework's OpenTelemetry providers" in caplog.text

    def test_track_event_disabled(self, mock_env_disabled, caplog):
        """Test track_event when telemetry is disabled (fallback to console)."""
        service = TelemetryService()

        service.track_event(
            "TestEvent",
            properties={"key": "value"},
            measurements={"metric": 42.0}
        )

        assert "Event: TestEvent" in caplog.text
        assert "key" in caplog.text
        assert "metric" in caplog.text

    @patch('agent_app.services.telemetry_service.trace.get_tracer')
    @patch('agent_app.services.telemetry_service.metrics.get_meter')
    def test_track_event_enabled(
        self, mock_get_meter, mock_get_tracer, mock_env_enabled
    ):
        """Test track_event when telemetry is enabled."""
        mock_span = MagicMock()
        mock_tracer = MagicMock()
        mock_tracer.start_as_current_span.return_value.__enter__.return_value = mock_span
        mock_get_tracer.return_value = mock_tracer
        mock_get_meter.return_value = MagicMock()

        service = TelemetryService()

        service.track_event(
            "TestEvent",
            properties={"site_id": "12345"},
            measurements={"duration_ms": 150.5}
        )

        mock_tracer.start_as_current_span.assert_called_once_with("TestEvent")
        mock_span.set_attribute.assert_any_call("event.site_id", "12345")
        mock_span.set_attribute.assert_any_call("measurement.duration_ms", 150.5)
        mock_span.add_event.assert_called_once()

    def test_track_metric_disabled(self, mock_env_disabled, caplog):
        """Test track_metric when telemetry is disabled."""
        service = TelemetryService()

        service.track_metric(
            "test_metric",
            42.5,
            properties={"category": "performance"}
        )

        assert "Metric: test_metric = 42.5" in caplog.text
        assert "category" in caplog.text

    @patch('agent_app.services.telemetry_service.trace.get_tracer')
    @patch('agent_app.services.telemetry_service.metrics.get_meter')
    def test_track_metric_enabled(
        self, mock_get_meter, mock_get_tracer, mock_env_enabled
    ):
        """Test track_metric when telemetry is enabled."""
        mock_counter = MagicMock()
        mock_meter = MagicMock()
        mock_meter.create_counter.return_value = mock_counter
        mock_get_meter.return_value = mock_meter
        mock_get_tracer.return_value = MagicMock()

        service = TelemetryService()

        service.track_metric(
            "test_metric",
            42.5,
            properties={"category": "performance"}
        )

        mock_meter.create_counter.assert_called_once()
        mock_counter.add.assert_called_once_with(42.5, attributes={"category": "performance"})

    def test_track_exception_disabled(self, mock_env_disabled, caplog):
        """Test track_exception when telemetry is disabled."""
        service = TelemetryService()
        exception = ValueError("Test error")

        service.track_exception(
            exception,
            properties={"site_id": "12345"},
            severity="ERROR"
        )

        assert "Exception: ValueError: Test error" in caplog.text
        assert "site_id" in caplog.text

    @patch('agent_app.services.telemetry_service.trace')
    @patch('agent_app.services.telemetry_service.metrics.get_meter')
    def test_track_exception_enabled(
        self, mock_get_meter, mock_trace, mock_env_enabled
    ):
        """Test track_exception when telemetry is enabled."""
        mock_span = MagicMock()
        mock_trace.get_current_span.return_value = mock_span
        mock_trace.get_tracer.return_value = MagicMock()
        mock_get_meter.return_value = MagicMock()

        service = TelemetryService()
        exception = ValueError("Test error")

        service.track_exception(
            exception,
            properties={"site_id": "12345"},
            severity="ERROR"
        )

        mock_span.record_exception.assert_called_once_with(exception)
        mock_span.set_attribute.assert_any_call("exception.site_id", "12345")
        mock_span.set_attribute.assert_any_call("exception.severity", "ERROR")

    def test_track_dependency_disabled(self, mock_env_disabled, caplog):
        """Test track_dependency when telemetry is disabled."""
        service = TelemetryService()

        service.track_dependency(
            dependency_type="MCP",
            target="localhost:7070",
            name="get_anomaly_rule",
            duration_ms=150.5,
            success=True,
            result_code="SUCCESS"
        )

        assert "Dependency: MCP | get_anomaly_rule" in caplog.text
        assert "localhost:7070" in caplog.text
        assert "150.5ms" in caplog.text
        assert "Success: True" in caplog.text

    @patch('agent_app.services.telemetry_service.trace.get_tracer')
    @patch('agent_app.services.telemetry_service.metrics.get_meter')
    def test_track_dependency_enabled(
        self, mock_get_meter, mock_get_tracer, mock_env_enabled
    ):
        """Test track_dependency when telemetry is enabled."""
        mock_span = MagicMock()
        mock_tracer = MagicMock()
        mock_tracer.start_as_current_span.return_value.__enter__.return_value = mock_span
        mock_get_tracer.return_value = mock_tracer
        mock_get_meter.return_value = MagicMock()

        service = TelemetryService()

        service.track_dependency(
            dependency_type="MCP",
            target="localhost:7070",
            name="get_anomaly_rule",
            duration_ms=150.5,
            success=True,
            result_code="SUCCESS",
            properties={"tool_id": "tool_123"}
        )

        mock_tracer.start_as_current_span.assert_called_once_with("MCP: get_anomaly_rule")
        mock_span.set_attribute.assert_any_call("dependency.type", "MCP")
        mock_span.set_attribute.assert_any_call("dependency.target", "localhost:7070")
        mock_span.set_attribute.assert_any_call("dependency.name", "get_anomaly_rule")
        mock_span.set_attribute.assert_any_call("dependency.duration_ms", 150.5)
        mock_span.set_attribute.assert_any_call("dependency.success", True)
        mock_span.set_attribute.assert_any_call("dependency.result_code", "SUCCESS")
        mock_span.set_attribute.assert_any_call("dependency.tool_id", "tool_123")

    def test_track_agent_interaction(self, mock_env_disabled):
        """Test track_agent_interaction method."""
        service = TelemetryService()

        # Create sample interaction
        interaction = AgentInteraction(
            interaction_id="test-123",
            framework=AgentFramework.AGENT_FRAMEWORK,
            messages=[
                AgentMessage(
                    role=MessageRole.USER,
                    content="Test prompt",
                    timestamp="2025-11-17T10:00:00Z"
                ),
                AgentMessage(
                    role=MessageRole.ASSISTANT,
                    content="Test response",
                    timestamp="2025-11-17T10:00:01Z",
                    tool_calls=[
                        ToolCall(
                            tool_name="test_tool",
                            arguments={"arg": "value"},
                            result={"result": "data"},
                            status=ToolCallStatus.SUCCESS,
                            execution_time_ms=100.0
                        )
                    ]
                )
            ],
            total_tokens=150,
            duration_ms=1000
        )

        with patch.object(service, 'track_event') as mock_track_event, \
             patch.object(service, '_track_tool_call_dependency') as mock_track_dep:
            service.track_agent_interaction(
                interaction,
                site_id="12345",
                anomaly_id="anomaly_67890",
                config_name="production",
                config_version="1.0.0"
            )

            # Verify event tracking
            mock_track_event.assert_called_once()
            call_args = mock_track_event.call_args
            # track_event is called with positional args: (event_name, properties, measurements)
            assert call_args.args[0] == "AgentInteractionCompleted"
            properties = call_args.args[1]
            measurements = call_args.args[2]
            assert properties['site_id'] == "12345"
            assert properties['anomaly_id'] == "anomaly_67890"
            assert measurements['total_tokens'] == 150.0
            assert measurements['duration_ms'] == 1000.0

            # Verify tool call tracking
            mock_track_dep.assert_called_once()

    def test_track_tool_call_dependency_success(self, mock_env_disabled):
        """Test _track_tool_call_dependency for successful tool call."""
        service = TelemetryService()

        tool_call = ToolCall(
            tool_name="get_anomaly_rule_information",
            arguments={"site_id": "12345"},
            result={"status": "success"},
            status=ToolCallStatus.SUCCESS,
            execution_time_ms=150.5
        )

        with patch.object(service, 'track_dependency') as mock_track_dep:
            service._track_tool_call_dependency(
                tool_call,
                site_id="12345",
                anomaly_id="anomaly_67890"
            )

            mock_track_dep.assert_called_once()
            call_args = mock_track_dep.call_args.kwargs
            assert call_args['dependency_type'] == "MCP"
            assert call_args['name'] == "get_anomaly_rule_information"
            assert call_args['duration_ms'] == 150.5
            assert call_args['success'] is True
            assert call_args['result_code'] == "success"  # ToolCallStatus.SUCCESS.value is lowercase

    def test_track_tool_call_dependency_failure(self, mock_env_disabled):
        """Test _track_tool_call_dependency for failed tool call."""
        service = TelemetryService()

        tool_call = ToolCall(
            tool_name="analyze_image",
            arguments={"image_id": "img123"},
            result=None,
            status=ToolCallStatus.FAILED,
            execution_time_ms=50.0,
            error_message="Connection timeout"
        )

        with patch.object(service, 'track_dependency') as mock_track_dep:
            service._track_tool_call_dependency(
                tool_call,
                site_id="12345",
                anomaly_id="anomaly_67890"
            )

            mock_track_dep.assert_called_once()
            call_args = mock_track_dep.call_args.kwargs
            assert call_args['success'] is False
            assert call_args['result_code'] == "failed"  # ToolCallStatus.FAILED.value is lowercase
            assert call_args['properties']['error'] == "Connection timeout"
