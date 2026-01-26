# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Telemetry service for Application Insights integration.

This module provides centralized telemetry tracking for agent operations,
including custom events, metrics, exceptions, and dependency tracking.
Integrates with Azure Monitor OpenTelemetry for observability.

Note:
    This service uses the OpenTelemetry providers already configured by
    configure_azure_monitor() and enable_instrumentation() in app.py. It does
    not call configure_azure_monitor() in this module to avoid duplicate configuration.
"""

import logging
import os
from typing import Any, Dict, Optional

from opentelemetry import trace, metrics
from opentelemetry.trace import Status, StatusCode

from agent_app.models.agent_interaction import AgentInteraction, ToolCall, ToolCallStatus

logger = logging.getLogger(__name__)


class TelemetryService:
    """Service for tracking telemetry to Application Insights.

    This service provides methods for tracking custom events, metrics,
    exceptions, and dependencies. It integrates with the existing
    AgentInteraction model to send execution traces to Application Insights.

    Attributes:
        enabled: Whether telemetry tracking is enabled.
        tracer: OpenTelemetry tracer for distributed tracing.
        meter: OpenTelemetry meter for metrics collection.
        sample_rate: Sampling rate for telemetry (0.0 to 1.0).

    Example:
        >>> telemetry = TelemetryService()
        >>> telemetry.track_event("WorkflowStarted", {"site_id": "12345"})
        >>> telemetry.track_metric("workflow_duration_ms", 1500)
    """

    _instance: Optional['TelemetryService'] = None

    def __new__(cls) -> 'TelemetryService':
        """Singleton pattern to ensure single telemetry instance.

        Returns:
            The singleton TelemetryService instance.
        """
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self) -> None:
        """Initialize the telemetry service.

        Configures Azure Monitor OpenTelemetry if connection string is provided.
        Falls back to console logging if not configured.
        """
        # Prevent re-initialization for singleton
        if hasattr(self, '_initialized'):
            return

        self._initialized = True
        self.enabled = os.getenv("TELEMETRY_ENABLED", "true").lower() == "true"
        self.sample_rate = float(os.getenv("TELEMETRY_SAMPLE_RATE", "1.0"))

        # Note: Azure Monitor is already configured by configure_azure_monitor() and
        # enable_instrumentation() in app.py. We reuse the existing OpenTelemetry providers
        # instead of calling configure_azure_monitor() again to avoid duplicate configuration.

        connection_string = os.getenv("APPLICATIONINSIGHTS_CONNECTION_STRING")

        if self.enabled and connection_string:
            try:
                # Use existing OpenTelemetry providers configured by Agent Framework
                self.tracer = trace.get_tracer(__name__)
                self.meter = metrics.get_meter(__name__)
                logger.info("Telemetry service initialized using Agent Framework's OpenTelemetry providers")
            except Exception as e:
                logger.warning(
                    f"Failed to initialize telemetry providers: {e}. "
                    "Telemetry will be logged to console only."
                )
                self.enabled = False
                self.tracer = None
                self.meter = None
        else:
            if not connection_string:
                logger.info(
                    "APPLICATIONINSIGHTS_CONNECTION_STRING not set. "
                    "Telemetry will be logged to console only."
                )
            self.enabled = False
            self.tracer = None
            self.meter = None

    def track_event(
        self,
        event_name: str,
        properties: Optional[Dict[str, Any]] = None,
        measurements: Optional[Dict[str, float]] = None
    ) -> None:
        """Track a custom event to Application Insights.

        Args:
            event_name: Name of the event (e.g., "WorkflowStarted").
            properties: Dictionary of string properties associated with the event.
            measurements: Dictionary of numeric measurements associated with the event.

        Example:
            >>> telemetry.track_event(
            ...     "WorkflowCompleted",
            ...     properties={"site_id": "12345", "config_name": "production"},
            ...     measurements={"total_tokens": 1500, "duration_ms": 2000}
            ... )
        """
        properties = properties or {}
        measurements = measurements or {}

        if self.enabled and self.tracer:
            try:
                with self.tracer.start_as_current_span(event_name) as span:
                    # Add properties as span attributes
                    for key, value in properties.items():
                        if value is not None:
                            span.set_attribute(f"event.{key}", str(value))

                    # Add measurements as span attributes
                    for key, value in measurements.items():
                        if value is not None:
                            span.set_attribute(f"measurement.{key}", value)

                    span.add_event(event_name, attributes=properties)
            except Exception as e:
                logger.error(f"Failed to track event '{event_name}': {e}")
        else:
            # Fallback to console logging
            logger.info(
                f"Event: {event_name} | Properties: {properties} | Measurements: {measurements}"
            )

    def track_metric(
        self,
        metric_name: str,
        value: float,
        properties: Optional[Dict[str, Any]] = None
    ) -> None:
        """Track a metric to Application Insights.

        Args:
            metric_name: Name of the metric (e.g., "workflow_duration_ms").
            value: Numeric value of the metric.
            properties: Dictionary of properties for additional context.

        Example:
            >>> telemetry.track_metric(
            ...     "total_tokens_used",
            ...     1500,
            ...     properties={"agent_role": "detector"}
            ... )
        """
        properties = properties or {}

        if self.enabled and self.meter:
            try:
                # Create or get counter for this metric
                counter = self.meter.create_counter(
                    name=metric_name,
                    description=f"Tracks {metric_name} metric",
                )
                counter.add(value, attributes=properties)
            except Exception as e:
                logger.error(f"Failed to track metric '{metric_name}': {e}")
        else:
            # Fallback to console logging
            logger.info(f"Metric: {metric_name} = {value} | Properties: {properties}")

    def track_exception(
        self,
        exception: Exception,
        properties: Optional[Dict[str, Any]] = None,
        severity: str = "ERROR"
    ) -> None:
        """Track an exception to Application Insights.

        Args:
            exception: The exception object to track.
            properties: Dictionary of properties for additional context
                (e.g., site_id, anomaly_id).
            severity: Severity level ("ERROR", "WARNING", "CRITICAL").

        Example:
            >>> try:
            ...     # Some operation
            ...     pass
            ... except ValueError as e:
            ...     telemetry.track_exception(
            ...         e,
            ...         properties={"site_id": "12345", "operation": "workflow"}
            ...     )
        """
        properties = properties or {}

        if self.enabled and self.tracer:
            try:
                span = trace.get_current_span()
                span.record_exception(exception)
                span.set_status(Status(StatusCode.ERROR, str(exception)))

                # Add properties as span attributes
                for key, value in properties.items():
                    if value is not None:
                        span.set_attribute(f"exception.{key}", str(value))

                span.set_attribute("exception.severity", severity)
            except Exception as e:
                logger.error(f"Failed to track exception: {e}")
        else:
            # Fallback to console logging
            logger.error(
                f"Exception: {type(exception).__name__}: {exception} | "
                f"Properties: {properties}",
                exc_info=True
            )

    def track_dependency(
        self,
        dependency_type: str,
        target: str,
        name: str,
        duration_ms: float,
        success: bool,
        result_code: Optional[str] = None,
        properties: Optional[Dict[str, Any]] = None
    ) -> None:
        """Track a dependency call to Application Insights.

        Use this for tracking MCP tool calls, external API calls, etc.

        Args:
            dependency_type: Type of dependency (e.g., "MCP", "HTTP", "Database").
            target: Target of the dependency (e.g., "localhost:7070").
            name: Name of the dependency operation (e.g., "get_anomaly_rule_information").
            duration_ms: Duration of the dependency call in milliseconds.
            success: Whether the dependency call was successful.
            result_code: Result code (e.g., "200", "FAILED", "SUCCESS").
            properties: Dictionary of properties for additional context.

        Example:
            >>> telemetry.track_dependency(
            ...     dependency_type="MCP",
            ...     target="localhost:7070",
            ...     name="get_anomaly_rule_information",
            ...     duration_ms=150.5,
            ...     success=True,
            ...     result_code="SUCCESS",
            ...     properties={"tool_id": "tool_123"}
            ... )
        """
        properties = properties or {}

        if self.enabled and self.tracer:
            try:
                with self.tracer.start_as_current_span(f"{dependency_type}: {name}") as span:
                    span.set_attribute("dependency.type", dependency_type)
                    span.set_attribute("dependency.target", target)
                    span.set_attribute("dependency.name", name)
                    span.set_attribute("dependency.duration_ms", duration_ms)
                    span.set_attribute("dependency.success", success)

                    if result_code:
                        span.set_attribute("dependency.result_code", result_code)

                    # Add properties as span attributes
                    for key, value in properties.items():
                        if value is not None:
                            span.set_attribute(f"dependency.{key}", str(value))

                    if not success:
                        span.set_status(Status(StatusCode.ERROR, f"{name} failed"))
            except Exception as e:
                logger.error(f"Failed to track dependency '{name}': {e}")
        else:
            # Fallback to console logging
            logger.info(
                f"Dependency: {dependency_type} | {name} @ {target} | "
                f"Duration: {duration_ms}ms | Success: {success} | "
                f"Result: {result_code} | Properties: {properties}"
            )

    def track_agent_interaction(
        self,
        interaction: AgentInteraction,
        site_id: Optional[str] = None,
        anomaly_id: Optional[str] = None,
        config_name: Optional[str] = None,
        config_version: Optional[str] = None
    ) -> None:
        """Track agent interaction trace to Application Insights.

        This method sends the complete AgentInteraction model as a custom event,
        enabling analysis of agent conversations, tool usage, and performance.

        Args:
            interaction: The AgentInteraction object containing execution trace.
            site_id: Site ID associated with the request (for correlation).
            anomaly_id: Anomaly ID associated with the request (for correlation).
            config_name: Agent configuration name used.
            config_version: Agent configuration version used.

        Example:
            >>> interaction_trace = workflow_tracer.trace_workflow_result(result)
            >>> telemetry.track_agent_interaction(
            ...     interaction_trace,
            ...     site_id="12345",
            ...     anomaly_id="anomaly_67890",
            ...     config_name="production",
            ...     config_version="1.0.0"
            ... )
        """
        properties = {
            "interaction_id": interaction.interaction_id,
            "framework": interaction.framework.value if interaction.framework else None,
            "message_count": len(interaction.messages),
            "site_id": site_id,
            "anomaly_id": anomaly_id,
            "config_name": config_name,
            "config_version": config_version,
        }

        # Add metadata from interaction
        if interaction.metadata:
            for key, value in interaction.metadata.items():
                properties[f"metadata.{key}"] = value

        measurements = {
            "total_tokens": float(interaction.total_tokens) if interaction.total_tokens else 0.0,
            "duration_ms": float(interaction.duration_ms) if interaction.duration_ms else 0.0,
        }

        # Track overall workflow event
        self.track_event("AgentInteractionCompleted", properties, measurements)

        # Track tool calls as dependencies
        for message in interaction.messages:
            if message.tool_calls:
                for tool_call in message.tool_calls:
                    self._track_tool_call_dependency(tool_call, site_id, anomaly_id)

    def _track_tool_call_dependency(
        self,
        tool_call: ToolCall,
        site_id: Optional[str] = None,
        anomaly_id: Optional[str] = None
    ) -> None:
        """Track a tool call as a dependency.

        Args:
            tool_call: The ToolCall object to track.
            site_id: Site ID for correlation.
            anomaly_id: Anomaly ID for correlation.
        """
        success = tool_call.status == ToolCallStatus.SUCCESS
        result_code = tool_call.status.value if tool_call.status else "UNKNOWN"

        properties = {
            "site_id": site_id,
            "anomaly_id": anomaly_id,
            "arguments": str(tool_call.arguments)[:500] if tool_call.arguments else None,  # Truncate
            "result": str(tool_call.result)[:500] if tool_call.result else None,  # Truncate
            "error": tool_call.error_message if tool_call.error_message else None,
        }

        self.track_dependency(
            dependency_type="MCP",
            target=os.getenv("MCP_SERVER_URL", "unknown"),
            name=tool_call.tool_name,
            duration_ms=float(tool_call.execution_time_ms) if tool_call.execution_time_ms else 0.0,
            success=success,
            result_code=result_code,
            properties=properties
        )


# Global singleton instance
_telemetry_service: Optional[TelemetryService] = None


def get_telemetry_service() -> TelemetryService:
    """Get the singleton TelemetryService instance.

    Returns:
        The singleton TelemetryService instance.

    Example:
        >>> telemetry = get_telemetry_service()
        >>> telemetry.track_event("WorkflowStarted")
    """
    global _telemetry_service
    if _telemetry_service is None:
        _telemetry_service = TelemetryService()
    return _telemetry_service
