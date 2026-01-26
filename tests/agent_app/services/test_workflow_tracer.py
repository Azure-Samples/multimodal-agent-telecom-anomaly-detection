# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Tests for WorkflowTracer service."""

from datetime import datetime
from unittest.mock import Mock

from agent_app.models.agent_interaction import (
    AgentFramework,
    MessageRole,
)
from agent_app.services.workflow_tracer import WorkflowTracer


def create_mock_result_with_events(outputs=None, messages_data=None, include_usage=False):
    """Create a mock WorkflowRunResult that supports iteration.

    Args:
        outputs: List of output strings for get_outputs()
        messages_data: List of (role, content, tool_calls) tuples for event.data.messages
        include_usage: If True, add usage_details to events

    Returns:
        Mock result object that can be iterated
    """
    mock_result = Mock()
    mock_result.get_outputs.return_value = outputs or []
    mock_result.get_final_state.return_value = "completed"

    # Create mock events if messages_data provided
    events = []
    if messages_data:
        for idx, (role, content, tool_calls) in enumerate(messages_data):
            event = Mock()
            msg = Mock()
            msg.role = role
            msg.text = content or ""  # Framework uses .text attribute

            # Create contents[] array with proper typed objects
            contents = []

            # Add TextContent if there's text content
            if content:
                text_content = Mock()
                text_content.__class__.__name__ = "TextContent"
                text_content.text = content
                contents.append(text_content)

            # Add FunctionCallContent for each tool call
            if tool_calls:
                for tool_idx, tool_call in enumerate(tool_calls):
                    func_content = Mock()
                    func_content.__class__.__name__ = "FunctionCallContent"
                    func_content.name = tool_call.get("name", "unknown")
                    func_content.arguments = tool_call.get("arguments", {})
                    func_content.call_id = tool_call.get("id", f"call_{idx}_{tool_idx}")  # Use call_id
                    contents.append(func_content)

            msg.contents = contents

            event.data = Mock()
            event.data.messages = [msg]
            event.data.agent_id = f"agent_{idx}"
            event.data.created_at = datetime.utcnow()  # Add timestamp for duration calculation

            # Add usage_details if requested
            if include_usage:
                usage_details = Mock()
                usage_details.total_token_count = 100 * (idx + 1)  # Different tokens per event
                event.data.usage_details = usage_details

            events.append(event)

    # Make result iterable
    mock_result.__iter__ = Mock(return_value=iter(events))
    mock_result.__len__ = Mock(return_value=len(events) if events else len(outputs or []))

    return mock_result


class TestWorkflowTracer:
    """Test suite for WorkflowTracer class."""

    def test_tracer_initialization(self):
        """Test that WorkflowTracer initializes correctly."""
        tracer = WorkflowTracer()
        assert tracer is not None

    def test_trace_empty_workflow_result(self):
        """Test tracing a workflow with no outputs."""
        tracer = WorkflowTracer()

        # Mock empty WorkflowRunResult
        mock_result = create_mock_result_with_events(outputs=[], messages_data=[])

        trace = tracer.trace_workflow_result(
            result=mock_result,
            initial_prompt="Test prompt",
            interaction_id="test-001"
        )

        assert trace.interaction_id == "test-001"
        assert trace.framework == AgentFramework.AGENT_FRAMEWORK
        # Should have 1 message (the initial user prompt)
        assert len(trace.messages) == 1
        assert trace.messages[0].role == MessageRole.USER
        assert trace.messages[0].content == "Test prompt"
        assert trace.metadata["final_state"] == "completed"

    def test_trace_workflow_with_single_output(self):
        """Test tracing workflow with a single output."""
        tracer = WorkflowTracer()

        # Mock WorkflowRunResult with one message event
        mock_result = create_mock_result_with_events(
            outputs=["Analysis complete: No anomalies detected"],
            messages_data=[
                ("assistant", "Analysis complete: No anomalies detected", None)
            ]
        )

        trace = tracer.trace_workflow_result(
            result=mock_result,
            initial_prompt="Analyze anomaly",
            interaction_id="test-002"
        )

        # Should have 2 messages: user prompt + assistant response
        assert len(trace.messages) == 2
        assert trace.messages[0].role == MessageRole.USER
        assert trace.messages[0].content == "Analyze anomaly"
        assert trace.messages[1].role == MessageRole.ASSISTANT
        assert trace.messages[1].content == "Analysis complete: No anomalies detected"

    def test_trace_workflow_with_multiple_outputs(self):
        """Test tracing workflow with multiple agent outputs."""
        tracer = WorkflowTracer()

        # Mock workflow with multiple message events
        mock_result = create_mock_result_with_events(
            outputs=[
                "Detector: Anomaly found at sensor 5",
                "Reviewer: Confirmed - valid anomaly",
                "Finalizer: Report generated"
            ],
            messages_data=[
                ("assistant", "Detector: Anomaly found at sensor 5", None),
                ("assistant", "Reviewer: Confirmed - valid anomaly", None),
                ("assistant", "Finalizer: Report generated", None)
            ]
        )

        trace = tracer.trace_workflow_result(
            result=mock_result,
            initial_prompt="Check sensors",
            interaction_id="test-003"
        )

        # Should have 4 messages: 1 user + 3 assistant
        assert len(trace.messages) == 4
        assert trace.messages[0].role == MessageRole.USER
        assert trace.messages[1].role == MessageRole.ASSISTANT
        assert trace.messages[1].content == "Detector: Anomaly found at sensor 5"
        assert trace.messages[2].role == MessageRole.ASSISTANT
        assert trace.messages[2].content == "Reviewer: Confirmed - valid anomaly"
        assert trace.messages[3].role == MessageRole.ASSISTANT
        assert trace.messages[3].content == "Finalizer: Report generated"

    def test_trace_captures_duration(self):
        """Test that tracer captures workflow execution duration."""
        tracer = WorkflowTracer()

        mock_result = Mock()
        mock_result.get_outputs.return_value = ["Done"]
        mock_result.get_final_state.return_value = "completed"
        mock_result.__len__ = Mock(return_value=1)

        trace = tracer.trace_workflow_result(
            result=mock_result,
            initial_prompt="Test",
            interaction_id="test-004",
            workflow_duration_ms=1234  # Provide duration explicitly
        )

        # Duration should be set (in milliseconds)
        assert trace.duration_ms is not None
        assert trace.duration_ms == 1234

    def test_trace_with_failed_workflow(self):
        """Test tracing handles failed workflows."""
        tracer = WorkflowTracer()

        mock_result = Mock()
        mock_result.get_outputs.return_value = []
        mock_result.get_final_state.return_value = "failed"
        mock_result.__len__ = Mock(return_value=0)

        trace = tracer.trace_workflow_result(
            result=mock_result,
            initial_prompt="Test",
            interaction_id="test-005"
        )

        assert trace.metadata["final_state"] == "failed"
        assert len(trace.messages) == 1  # Only user message

    def test_trace_handles_special_characters(self):
        """Test that tracer handles special characters in content."""
        tracer = WorkflowTracer()

        special_content = 'Output with "quotes", newlines\n, and emoji 🚀'
        mock_result = create_mock_result_with_events(
            outputs=[special_content],
            messages_data=[("assistant", special_content, None)]
        )

        trace = tracer.trace_workflow_result(
            result=mock_result,
            initial_prompt="Test",
            interaction_id="test-006"
        )

        assert len(trace.messages) == 2
        assert trace.messages[1].content == special_content

    def test_trace_handles_very_long_content(self):
        """Test that tracer handles very long message content."""
        tracer = WorkflowTracer()

        long_content = "A" * 10000  # 10k character message
        mock_result = create_mock_result_with_events(
            outputs=[long_content],
            messages_data=[("assistant", long_content, None)]
        )

        trace = tracer.trace_workflow_result(
            result=mock_result,
            initial_prompt="Test",
            interaction_id="test-007"
        )

        assert len(trace.messages) == 2
        assert len(trace.messages[1].content) == 10000

    def test_trace_without_get_outputs_method(self):
        """Test tracer handles result objects without get_outputs method."""
        tracer = WorkflowTracer()

        # Mock result without get_outputs (spec=[] restricts available methods)
        mock_result = Mock(spec=['get_final_state'])
        mock_result.get_final_state = Mock(return_value="unknown")

        trace = tracer.trace_workflow_result(
            result=mock_result,
            initial_prompt="Test",
            interaction_id="test-008"
        )

        # Should still create trace with user message
        assert len(trace.messages) == 1
        assert trace.messages[0].role == MessageRole.USER

    def test_trace_with_token_usage_in_result(self):
        """Test that tracer captures token usage from usage_details."""
        tracer = WorkflowTracer()

        mock_result = create_mock_result_with_events(
            outputs=["Response"],
            messages_data=[("assistant", "Response", None)],
            include_usage=True  # Add usage_details to event
        )

        trace = tracer.trace_workflow_result(
            result=mock_result,
            initial_prompt="Test",
            interaction_id="test-009"
        )

        assert trace.total_tokens == 100  # From usage_details.total_token_count

    def test_trace_with_usage_object(self):
        """Test tracer extracts tokens from usage_details object."""
        tracer = WorkflowTracer()

        mock_result = create_mock_result_with_events(
            outputs=["Response"],
            messages_data=[("assistant", "Response", None)],
            include_usage=True
        )

        trace = tracer.trace_workflow_result(
            result=mock_result,
            initial_prompt="Test",
            interaction_id="test-010"
        )

        assert trace.total_tokens == 100  # From usage_details.total_token_count

    def test_trace_with_empty_prompt_raises_validation_error(self):
        """Test that empty prompt raises validation error."""
        tracer = WorkflowTracer()

        mock_result = Mock()
        mock_result.get_outputs.return_value = []
        mock_result.get_final_state.return_value = "completed"
        mock_result.__len__ = Mock(return_value=0)

        # Empty prompt should raise validation error when creating AgentMessage
        trace = tracer.trace_workflow_result(
            result=mock_result,
            initial_prompt="",
            interaction_id="test-011"
        )

        # Should return trace with error in metadata
        assert "error" in trace.metadata
        assert len(trace.messages) == 0

    def test_trace_preserves_interaction_id(self):
        """Test that interaction ID is preserved."""
        tracer = WorkflowTracer()

        mock_result = Mock()
        mock_result.get_outputs.return_value = ["Done"]
        mock_result.get_final_state.return_value = "completed"
        mock_result.__len__ = Mock(return_value=1)

        custom_id = "workflow_abc123_complete"
        trace = tracer.trace_workflow_result(
            result=mock_result,
            initial_prompt="Test",
            interaction_id=custom_id
        )

        assert trace.interaction_id == custom_id

    def test_trace_without_interaction_id(self):
        """Test trace creation without explicit interaction ID."""
        tracer = WorkflowTracer()

        mock_result = Mock()
        mock_result.get_outputs.return_value = ["Done"]
        mock_result.get_final_state.return_value = "completed"
        mock_result.__len__ = Mock(return_value=1)

        trace = tracer.trace_workflow_result(
            result=mock_result,
            initial_prompt="Test"
            # No interaction_id provided
        )

        assert trace.interaction_id is None  # Optional field
        assert trace.framework == AgentFramework.AGENT_FRAMEWORK

    def test_trace_message_timestamps(self):
        """Test that messages have timestamps."""
        tracer = WorkflowTracer()

        mock_result = create_mock_result_with_events(
            outputs=["Response"],
            messages_data=[("assistant", "Response", None)]
        )

        trace = tracer.trace_workflow_result(
            result=mock_result,
            initial_prompt="Test",
            interaction_id="test-012"
        )

        # Both user and assistant messages should have timestamps
        assert trace.messages[0].timestamp is not None
        assert trace.messages[1].timestamp is not None

    def test_trace_includes_metadata(self):
        """Test that trace includes useful metadata."""
        tracer = WorkflowTracer()

        mock_result = Mock()
        mock_result.get_outputs.return_value = ["Done"]
        mock_result.get_final_state.return_value = "completed"
        mock_result.__len__ = Mock(return_value=5)  # 5 events

        trace = tracer.trace_workflow_result(
            result=mock_result,
            initial_prompt="Test",
            interaction_id="test-013"
        )

        assert "final_state" in trace.metadata
        assert trace.metadata["final_state"] == "completed"
        assert "event_count" in trace.metadata
        assert trace.metadata["event_count"] == 5

    def test_trace_parallel_tool_calls_with_results(self):
        """Test that all parallel tool call results are captured, not just the first one."""
        tracer = WorkflowTracer()

        # Create mock result with multiple parallel tool calls
        num_parallel_calls = 3
        tool_calls = [
            {"name": "analyze_tool", "arguments": {"item": i}, "id": f"call_{i}"}
            for i in range(num_parallel_calls)
        ]

        events = []

        # Event 1: Assistant makes parallel function calls
        event1 = Mock()
        msg1 = Mock()
        msg1.role = "assistant"
        msg1.text = "[Tool calls]"

        # Create FunctionCallContent for each tool call
        contents1 = []
        for tool_call in tool_calls:
            func_content = Mock()
            func_content.__class__.__name__ = "FunctionCallContent"
            func_content.name = tool_call["name"]
            func_content.arguments = tool_call["arguments"]
            func_content.call_id = tool_call["id"]
            contents1.append(func_content)

        msg1.contents = contents1
        event1.data = Mock()
        event1.data.messages = [msg1]
        event1.data.agent_id = "agent"
        event1.data.created_at = datetime.utcnow()
        events.append(event1)

        # Event 2: Tool results for ALL parallel calls in one message
        event2 = Mock()
        msg2 = Mock()
        msg2.role = "tool"
        msg2.text = ""

        # Create FunctionResultContent for each tool result
        contents2 = []
        for tool_call in tool_calls:
            result_content = Mock()
            result_content.__class__.__name__ = "FunctionResultContent"
            result_content.call_id = tool_call["id"]
            result_content.result = f'{{"result":"data_{tool_call["id"]}"}}'
            contents2.append(result_content)

        msg2.contents = contents2
        event2.data = Mock()
        event2.data.messages = [msg2]
        event2.data.agent_id = "agent"
        event2.data.created_at = datetime.utcnow()
        events.append(event2)

        # Create mock result
        mock_result = Mock()
        mock_result.get_outputs.return_value = ["Done"]
        mock_result.get_final_state.return_value = "completed"
        mock_result.__iter__ = Mock(return_value=iter(events))
        mock_result.__len__ = Mock(return_value=len(events))

        trace = tracer.trace_workflow_result(
            result=mock_result,
            initial_prompt="Test",
            interaction_id="test-parallel"
        )

        # Find the assistant message with tool calls
        assistant_msg = None
        for msg in trace.messages:
            if msg.role == MessageRole.ASSISTANT and msg.tool_calls:
                assistant_msg = msg
                break

        assert assistant_msg is not None, "Should have assistant message with tool calls"
        assert len(assistant_msg.tool_calls) == num_parallel_calls

        # Verify ALL tool calls have results populated (not just the first one)
        # This tests the fix for the bug where a break statement caused only
        # the first result to be captured
        for idx, tool_call in enumerate(assistant_msg.tool_calls):
            assert tool_call.result is not None, f"Tool call {idx} should have result"
            assert tool_call.result != "", f"Tool call {idx} result should not be empty"
            assert f"call_{idx}" in tool_call.result, f"Tool call {idx} should have correct result"
