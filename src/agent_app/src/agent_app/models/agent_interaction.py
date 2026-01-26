# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Agent interaction data models for capturing execution traces.

These models define the structure for capturing agent execution details including
conversation history, token usage, and execution metadata. They are kept separate
from experimentation_cli to maintain project independence.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field, field_validator

__all__ = [
    "AgentFramework",
    "MessageRole",
    "ToolCallStatus",
    "ToolCall",
    "AgentMessage",
    "AgentInteraction",
]


class AgentFramework(str, Enum):
    """Enumeration of agent frameworks (extensible)."""

    AGENT_FRAMEWORK = "agent_framework"  # Microsoft Agent Framework
    UNKNOWN = "unknown"


class MessageRole(str, Enum):
    """Conversation message roles."""

    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"
    TOOL = "tool"
    FUNCTION = "function"


class ToolCallStatus(str, Enum):
    """Execution outcome for a tool/function call."""

    SUCCESS = "success"
    FAILED = "failed"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"


class ToolCall(BaseModel):
    """Individual tool/function invocation details."""

    tool_name: str
    function_name: Optional[str] = None
    arguments: Dict[str, Any] = Field(default_factory=dict)
    result: Optional[Union[str, Dict[str, Any]]] = None
    status: ToolCallStatus = ToolCallStatus.SUCCESS
    execution_time_ms: Optional[float] = None
    error_message: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)

    @field_validator("tool_name")
    def _non_empty(cls, v: str) -> str:  # noqa: D401
        if not v or not v.strip():
            raise ValueError("tool_name cannot be empty")
        return v


class AgentMessage(BaseModel):
    """Single message in a conversation history."""

    role: MessageRole
    content: str
    timestamp: Optional[datetime] = None
    agent_id: Optional[str] = None
    tool_calls: List[ToolCall] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)

    @field_validator("content")
    def _content_not_blank(cls, v: str) -> str:  # noqa: D401
        if not v.strip():
            raise ValueError("message content cannot be blank")
        return v


class AgentInteraction(BaseModel):
    """Captures an agent execution interaction.

    This model stores detailed information about a single agent workflow execution,
    including the full conversation history, token usage, execution timing, and
    metadata about the workflow state.
    """

    interaction_id: Optional[str] = None
    framework: AgentFramework = AgentFramework.UNKNOWN
    messages: List[AgentMessage] = Field(default_factory=list)
    total_tokens: Optional[int] = None
    total_cost: Optional[float] = None
    duration_ms: Optional[int] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
