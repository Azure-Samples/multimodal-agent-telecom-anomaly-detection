# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Workflow execution tracer for capturing agent communication and tool calls.

This module provides the WorkflowTracer class which extracts execution traces
from Microsoft Agent Framework workflow results and converts them into the
standardized AgentInteraction model for evaluation and analysis.
"""

import logging
from datetime import datetime
from typing import Dict, List, Optional

from agent_app.models.agent_interaction import (
    AgentFramework,
    AgentInteraction,
    AgentMessage,
    MessageRole,
    ToolCall,
    ToolCallStatus,
)

logger = logging.getLogger(__name__)


class WorkflowTracer:
    """Extracts and structures execution traces from workflow results.

    This class processes workflow execution results and converts the raw event
    stream into a structured AgentInteraction model that captures:
    - Agent-to-agent communication (messages)
    - Tool invocations with inputs/outputs
    - Execution metadata (tokens, cost, duration)

    The resulting trace can be used for:
    - Evaluation framework analysis
    - Debugging and troubleshooting
    - Performance monitoring
    - Compliance auditing

    Example:
        >>> tracer = WorkflowTracer()
        >>> result = await workflow.run(prompt)
        >>> interaction = tracer.trace_workflow_result(result, prompt)
        >>> print(f"Captured {len(interaction.messages)} messages")
    """

    def __init__(self):
        """Initialize the workflow tracer."""
        self._reset()

    def _reset(self):
        """Reset internal state for a new trace."""
        self._messages: List[AgentMessage] = []
        self._total_tokens: Optional[int] = None
        self._total_cost: Optional[float] = None
        self._start_time: Optional[datetime] = None
        self._end_time: Optional[datetime] = None
        # Dictionary mapping tool call IDs to ToolCall objects for result matching
        self._tool_calls_by_id: Dict[str, ToolCall] = {}
        # Dictionary tracking tool call start times for execution duration calculation
        self._tool_call_start_times: Dict[str, datetime] = {}

    def trace_workflow_result(
        self,
        result,
        initial_prompt: str,
        interaction_id: Optional[str] = None,
        workflow_duration_ms: Optional[int] = None,
    ) -> AgentInteraction:
        """Extract interaction trace from workflow execution result.

        Processes the WorkflowRunResult to extract all agent messages and tool
        calls, preserving their chronological order and execution context.

        Args:
            result: WorkflowRunResult from workflow.run()
            initial_prompt: The user prompt that started the workflow
            interaction_id: Optional unique identifier for this interaction

        Returns:
            AgentInteraction model with complete execution trace

        Example:
            >>> workflow = await orchestration_service._build_workflow()
            >>> result = await workflow.run("Analyze anomaly ANOM1")
            >>> trace = tracer.trace_workflow_result(result, "Analyze anomaly ANOM1")
            >>> assert trace.framework == AgentFramework.AGENT_FRAMEWORK
        """
        self._reset()

        try:
            # Add initial user message
            self._add_user_message(initial_prompt)

            # Parse workflow result events to extract timing, messages, and tokens
            self._parse_workflow_events(result)

            # Use provided workflow duration if available, otherwise calculate from events
            duration_ms = workflow_duration_ms
            if duration_ms is None and self._start_time and self._end_time:
                duration_ms = int((self._end_time - self._start_time).total_seconds() * 1000)

            # Build and return AgentInteraction
            return AgentInteraction(
                interaction_id=interaction_id,
                framework=AgentFramework.AGENT_FRAMEWORK,
                messages=self._messages,
                total_tokens=self._total_tokens,
                total_cost=self._total_cost,
                duration_ms=duration_ms,
                metadata={
                    "final_state": result.get_final_state() if hasattr(result, "get_final_state") else "unknown",
                    "event_count": len(result) if hasattr(result, "__len__") else 0,
                },
            )

        except Exception as e:
            logger.error(f"Error tracing workflow result: {e}", exc_info=True)
            # Return minimal trace on error
            return AgentInteraction(
                interaction_id=interaction_id,
                framework=AgentFramework.AGENT_FRAMEWORK,
                messages=self._messages if self._messages else [],
                metadata={"error": str(e)},
            )

    def _add_user_message(self, content: str):
        """Add initial user message to trace."""
        self._messages.append(
            AgentMessage(
                role=MessageRole.USER,
                content=content,
                timestamp=datetime.utcnow(),
                metadata={"source": "initial_prompt"},
            )
        )

    def _parse_workflow_events(self, result):  # noqa: C901
        """Parse workflow result events to extract messages and tool calls.

        Iterates through workflow events and extracts:
        - Agent responses (assistant messages)
        - Tool/function calls
        - System messages

        Args:
            result: WorkflowRunResult object with event stream
        """
        try:
            # Iterate through all events in the WorkflowRunResult
            # The result object is iterable and contains all workflow events
            event_count = 0
            # Track the currently active agent/executor across events
            current_agent_id = "unknown"

            for event in result:
                event_count += 1

                # Identify which agent/executor is currently active by monitoring ExecutorInvokedEvent
                # This event is emitted when a new agent begins execution in the workflow
                event_type = type(event).__name__
                if event_type == "ExecutorInvokedEvent":
                    # Extract executor identifier to track agent attribution for subsequent messages
                    if hasattr(event, 'executor_id'):
                        current_agent_id = str(event.executor_id)

                # Extract timestamps from events to calculate workflow execution duration
                event_data = getattr(event, "data", None)
                if event_data and hasattr(event_data, "created_at"):
                    event_time = getattr(event_data, "created_at", None)
                    # Validate that the timestamp is a datetime object before using for calculations
                    if event_time and hasattr(event_time, 'year'):
                        # Record the first and last event timestamps for duration calculation
                        if self._start_time is None:
                            self._start_time = event_time
                        self._end_time = event_time

                # Skip events without data payload
                if not event_data:
                    continue

                # Skip WorkflowOutputEvent to prevent duplicate messages
                # AgentRunEvent contains the same message content with additional context
                if event_type == "WorkflowOutputEvent":
                    continue

                # Check if event has messages array
                if hasattr(event_data, "messages"):
                    messages = event_data.messages

                    # Process each message in the event
                    for msg_idx, msg in enumerate(messages):
                        role = getattr(msg, "role", None)

                        # Convert role to string for comparison
                        role_str = str(role).lower() if role else None

                        # Skip user messages (initial prompt already added)
                        if role_str == "user":
                            continue

                        # Extract content and tool calls from message contents
                        text_content = ""
                        tool_calls = []

                        contents = getattr(msg, "contents", [])

                        for content_idx, content_obj in enumerate(contents):
                            content_type = type(content_obj).__name__

                            # TextContent - regular text response
                            if content_type == "TextContent":
                                text = getattr(content_obj, "text", "")
                                text_content += text

                            # FunctionCallContent - tool invocation request
                            elif content_type == "FunctionCallContent":
                                func_name = getattr(content_obj, "name", None)
                                func_args = getattr(content_obj, "arguments", None)
                                # Extract call_id attribute for matching with results
                                func_id = getattr(content_obj, "call_id", None)

                                if func_name:

                                    # Parse arguments from JSON string format if applicable
                                    import json
                                    try:
                                        if isinstance(func_args, str):
                                            arguments = json.loads(func_args)
                                        else:
                                            arguments = func_args or {}
                                    except (json.JSONDecodeError, TypeError):
                                        arguments = {"raw": str(func_args)}

                                    # Create ToolCall model object for tracking
                                    tool_call_id = func_id or f"call_{msg_idx}_{content_idx}"
                                    tool_call_obj = ToolCall(
                                        tool_name=func_name,
                                        function_name=func_name,
                                        arguments=arguments,
                                        result=None,  # Result will be populated when FunctionResultContent is processed
                                        status=ToolCallStatus.SUCCESS,
                                        metadata={
                                            "tool_call_id": tool_call_id
                                        },
                                    )
                                    tool_calls.append(tool_call_obj)
                                    # Store tool call by ID for result matching
                                    self._tool_calls_by_id[tool_call_id] = tool_call_obj
                                    # Record start time for execution duration calculation
                                    if event_data and hasattr(event_data, "created_at"):
                                        self._tool_call_start_times[tool_call_id] = event_data.created_at

                        # Process and record assistant or tool messages
                        try:
                            if role_str == "assistant":
                                # Assign agent identity based on tracked executor context
                                agent_id = current_agent_id

                                # Ensure message content is non-empty as required by AgentMessage model
                                # Provide descriptive placeholder for tool-only messages
                                message_content = text_content or ""
                                if not message_content.strip() and tool_calls:
                                    tool_names = ', '.join(tc.tool_name for tc in tool_calls)
                                    message_content = f"[Tool calls: {tool_names}]"

                                self._add_assistant_message(
                                    content=message_content,
                                    agent_id=agent_id,
                                    tool_calls=tool_calls,
                                )
                            elif role_str == "tool":
                                # Process tool result messages and update corresponding tool calls
                                tool_content = ""
                                tool_call_id = None

                                for content_obj in contents:
                                    if type(content_obj).__name__ == "FunctionResultContent":
                                        # Extract tool result from FunctionResultContent structure
                                        # The result attribute may contain a list of TextContent objects
                                        # or a plain value depending on the framework's response format
                                        raw_result = getattr(content_obj, "result", "")
                                        tool_call_id = getattr(content_obj, "call_id", None)

                                        # Parse result based on its type
                                        # List format requires extraction of text from TextContent objects
                                        if isinstance(raw_result, list):
                                            text_parts = []
                                            for item in raw_result:
                                                if hasattr(item, "text"):
                                                    text_parts.append(str(item.text))
                                                else:
                                                    text_parts.append(str(item))
                                            tool_content = "".join(text_parts)
                                        else:
                                            tool_content = str(raw_result) if raw_result else ""

                                        # Match result with the corresponding tool call using call_id
                                        if tool_call_id and tool_call_id in self._tool_calls_by_id:
                                            # Store tool result as plain text
                                            # Tool outputs are preserved without JSON transformation
                                            self._tool_calls_by_id[tool_call_id].result = tool_content

                                            # Calculate tool execution duration from start to completion
                                            if tool_call_id in self._tool_call_start_times:
                                                start_time = self._tool_call_start_times[tool_call_id]
                                                if event_data and hasattr(event_data, "created_at"):
                                                    end_time = event_data.created_at
                                                    # Verify both timestamps are datetime objects
                                                    # before calculation
                                                    if hasattr(end_time, 'year') and hasattr(start_time, 'year'):
                                                        duration_ms = (
                                                            (end_time - start_time).total_seconds() * 1000
                                                        )
                                                        self._tool_calls_by_id[tool_call_id].execution_time_ms = (
                                                            duration_ms
                                                        )
                                        else:
                                            logger.warning(
                                                f"Tool result call_id '{tool_call_id}' not found in tracked calls. "
                                                f"Available IDs: {list(self._tool_calls_by_id.keys())}"
                                            )

                                # Tool results are attached to assistant messages via tool_calls
                                # No separate tool role message needed to avoid duplication
                        except Exception as e:
                            logger.warning(f"Error processing message: {e}")

                # Extract token usage statistics from event data
                # Microsoft Agent Framework stores token counts in usage_details.total_token_count
                if hasattr(event_data, "usage_details"):
                    usage = event_data.usage_details
                    if hasattr(usage, "total_token_count"):
                        tokens = getattr(usage, "total_token_count", 0)
                        if isinstance(tokens, int) and tokens > 0:
                            self._total_tokens = (self._total_tokens or 0) + tokens

            # Fallback mechanism: extract outputs if no messages were found in events
            if len(self._messages) <= 1:  # Only initial user message present
                logger.warning(
                    f"No messages extracted from {event_count} events in event.data.messages. "
                    "Falling back to workflow outputs for trace construction."
                )
                outputs = result.get_outputs() if hasattr(result, "get_outputs") else []
                for idx, output in enumerate(outputs):
                    self._add_assistant_message(
                        content=str(output),
                        agent_id=f"agent_{idx}",
                    )

            if self._total_tokens is None:
                logger.warning("Token usage information not available in workflow result")

            # Log execution trace statistics for monitoring
            token_summary = f"{self._total_tokens} tokens" if self._total_tokens else "unknown tokens"
            logger.info(
                f"Traced workflow execution: {len(self._messages)} messages, {token_summary}"
            )

        except Exception as e:
            logger.warning(f"Could not fully parse workflow events: {e}")

    def _add_assistant_message(
        self,
        content: str,
        agent_id: Optional[str] = None,
        tool_calls: Optional[List[ToolCall]] = None,
    ):
        """Add assistant (agent) message to trace."""
        self._messages.append(
            AgentMessage(
                role=MessageRole.ASSISTANT,
                content=content,
                timestamp=datetime.utcnow(),
                agent_id=agent_id,
                tool_calls=tool_calls or [],
                metadata={},
            )
        )

    def _parse_tool_call_from_message(self, tool_call_data) -> Optional[ToolCall]:
        """Parse a tool call from a message's tool_calls array.

        Args:
            tool_call_data: Tool call object from message.tool_calls[]

        Returns:
            ToolCall model or None if parsing fails
        """
        try:
            # Extract function details if present
            function_data = getattr(tool_call_data, "function", None)
            function_name = None
            arguments = {}

            if function_data:
                function_name = getattr(function_data, "name", None)
                args_str = getattr(function_data, "arguments", None)
                # Arguments might be JSON string, try to parse
                if args_str:
                    try:
                        import json
                        arguments = json.loads(args_str) if isinstance(args_str, str) else args_str
                    except (json.JSONDecodeError, TypeError):
                        arguments = {"raw": args_str}

            return ToolCall(
                tool_name=getattr(tool_call_data, "id", function_name or "unknown"),
                function_name=function_name,
                arguments=arguments,
                result=None,  # Result may come in a separate event
                status=ToolCallStatus.SUCCESS,  # Default, update based on actual status
                execution_time_ms=None,  # May not be available in message
                error_message=None,
                metadata={"tool_call_id": getattr(tool_call_data, "id", None)},
            )
        except Exception as e:
            logger.warning(f"Failed to parse tool call from message: {e}")
            return None
