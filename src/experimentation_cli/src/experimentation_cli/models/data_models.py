# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Core evaluation data model structures.

implements the dataset / row / interaction schemas described in the
experimentation framework design document. The structure favors a
flexible row model (only `id` required) with optional rich agent
interaction. Evaluator metrics are attached as additional top-level
fields on each row (prefixed with the evaluator class name) to satisfy
the requirement for root-level visibility.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field, field_validator, model_validator

__all__ = [
    "AgentFramework",
    "MessageRole",
    "ToolCallStatus",
    "ToolCall",
    "AgentMessage",
    "AgentInteraction",
    "ErrorInfo",
    "DataModelRow",
    "EvaluationDataSet",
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
    """Captures an agent execution interaction (optional per row)."""

    interaction_id: Optional[str] = None
    framework: AgentFramework = AgentFramework.UNKNOWN
    messages: List[AgentMessage] = Field(default_factory=list)
    total_tokens: Optional[int] = None
    total_cost: Optional[float] = None
    duration_ms: Optional[int] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ErrorInfo(BaseModel):
    """Represents an execution error for a row (non-evaluator failure)."""

    message: str
    code: Optional[int] = None

    @field_validator("message")
    def _non_empty(cls, v: str) -> str:  # noqa: D401
        if not v or not v.strip():
            raise ValueError("error.message cannot be empty")
        return v


class DataModelRow(BaseModel):
    """Single evaluation row (flexible schema)."""

    id: str
    data_input: Optional[Dict[str, Any]] = None
    expected_output: Optional[Any] = None
    data_output: Optional[Any] = None
    error: Optional[ErrorInfo] = None
    agent_interaction: Optional[AgentInteraction] = None
    # Arbitrary auxiliary data (no longer used for evaluator metrics which are
    # now written as root-level fields with <EvaluatorClass>_<metric> names)
    metadata: Dict[str, Any] = Field(default_factory=dict)

    class Config:  # noqa: D401
        """Pydantic configuration allowing dynamic evaluator metric fields."""
        extra = "allow"

    @field_validator("id")
    def _id_not_blank(cls, v: str) -> str:  # noqa: D401
        if not v or not v.strip():
            raise ValueError("row id cannot be blank")
        return v


class EvaluationDataSet(BaseModel):
    """Top-level container for a dataset and its processed rows."""

    dataset: Dict[str, Any]
    rows: List[DataModelRow] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _dataset_has_name_version(self) -> "EvaluationDataSet":  # noqa: D401
        name = self.dataset.get("name") if isinstance(self.dataset, dict) else None
        version = self.dataset.get("version") if isinstance(self.dataset, dict) else None
        if not name or not version:
            raise ValueError("dataset must contain 'name' and 'version' fields")
        return self
