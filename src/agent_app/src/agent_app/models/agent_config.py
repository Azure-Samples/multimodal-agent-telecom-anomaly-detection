# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Agent configuration data models.

Defines the schema for authoring agent configuration JSON documents that
describe multiple collaborating agents (detector / reviewer, etc.) along with
their workflow transitions and runtime limits.

Validation goals:
* Ensure agent roles are unique.
* Ensure ``workflow.start_role`` references a defined agent role.
* Ensure each workflow edge references defined roles.
* Ensure (optional) review policy only references roles that exist.
* Basic field sanity (non-empty strings, positive integers, checksum prefix).

The models mirror the example schema supplied in the user request and use
Pydantic v2 style validators (``field_validator`` / ``model_validator``).
"""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional, Set
from enum import Enum

from pydantic import BaseModel, Field, field_validator, model_validator


class LLMDeploymentConfig(BaseModel):
    """LLM deployment target (model + API version)."""

    deployment_name: str = Field(..., description="Deployment identifier (e.g. Azure OpenAI deployment name)")
    api_version: str = Field(..., description="Provider / service API version string")

    @field_validator("deployment_name", "api_version")
    @classmethod
    def _non_empty(cls, v: str) -> str:  # noqa: D401
        """Ensure required string fields are not blank."""
        if not v or not v.strip():
            raise ValueError("value cannot be blank")
        return v


class InstructionFormat(str, Enum):
    """Supported instruction content formats."""

    MARKDOWN = "markdown"
    TEXT = "text"


class InstructionBlock(BaseModel):
    """Agent instruction metadata and content block."""

    format: InstructionFormat = Field(
        ..., description="Instruction content format (markdown|text)"
    )
    content: str = Field(..., description="Instruction text / prompt template")
    version: Optional[str] = Field(default=None, description="Instruction content version tag")

    @field_validator("content")
    @classmethod
    def _content_not_blank(cls, v: str) -> str:  # noqa: D401
        if not v or not v.strip():
            raise ValueError("instruction field cannot be blank")
        return v


class RuntimeLimits(BaseModel):
    """Runtime safety / quota limits for an agent invocation window."""

    max_tokens: int = Field(..., ge=1)
    max_tool_invocations: int = Field(..., ge=0)
    max_concurrent_tools: int = Field(..., ge=0)
    timeout_seconds: int = Field(..., ge=1)


class AgentStatus(str, Enum):
    """Operational status for an agent."""

    ACTIVE = "active"
    INACTIVE = "inactive"


class AgentDefinition(BaseModel):
    """Definition of an individual agent participating in a workflow."""

    agent_id: str = Field(..., description="Stable identifier for this agent instance")
    display_name: str = Field(..., description="Human-friendly agent name")
    role: str = Field(..., description="Workflow role / node name (must be unique across agents)")
    status: AgentStatus = Field(..., description="Operational state (active|inactive)")
    llm_deployment: LLMDeploymentConfig
    instructions: InstructionBlock
    allowed_tool_names: List[str] = Field(default_factory=list, description="Whitelisted tool names")
    runtime_limits: RuntimeLimits

    @field_validator("agent_id", "display_name", "role")
    @classmethod
    def _no_blank(cls, v: str) -> str:  # noqa: D401
        if not v or not v.strip():
            raise ValueError("value cannot be blank")
        return v


class WorkflowEdge(BaseModel):
    """Directed workflow transition between roles."""

    from_role: str = Field(alias="from")
    to_role: str = Field(alias="to")

    class Config:
        """Pydantic configuration enabling population by alias (from/to)."""
        populate_by_name = True

    @field_validator("from_role", "to_role")
    @classmethod
    def _edge_role_not_blank(cls, v: str) -> str:  # noqa: D401
        if not v or not v.strip():
            raise ValueError("workflow edge role cannot be blank")
        return v


class ReviewPolicy(BaseModel):
    """Policy controlling review loop semantics."""

    max_review_rounds: int = Field(3, ge=0)


class WorkflowConfig(BaseModel):
    """Workflow graph definition referencing agent roles."""

    start_role: str
    edges: List[WorkflowEdge] = Field(default_factory=list)
    review_policy: ReviewPolicy = Field(default_factory=ReviewPolicy)

    @field_validator("start_role")
    @classmethod
    def _start_role_not_blank(cls, v: str) -> str:  # noqa: D401
        if not v or not v.strip():
            raise ValueError("start_role cannot be blank")
        return v


class AgentConfiguration(BaseModel):
    """Top-level agent configuration document.

    Contains metadata plus agent and workflow definitions. Cross-field
    validation enforces graph consistency with declared agents.
    """

    config_name: str
    config_version: str
    description: Optional[str] = None
    created_at_utc: datetime
    updated_at_utc: datetime
    checksum: str = Field(..., description="sha256:<digest> format")
    agents: List[AgentDefinition]
    workflow: WorkflowConfig

    # ---------------------------- Field Validators -------------------------
    @field_validator("config_name", "config_version")
    @classmethod
    def _cfg_non_empty(cls, v: str) -> str:  # noqa: D401
        if not v or not v.strip():
            raise ValueError("value cannot be blank")
        return v

    @field_validator("checksum")
    @classmethod
    def _checksum_format(cls, v: str) -> str:  # noqa: D401
        if not v.startswith("sha256:"):
            raise ValueError("checksum must start with 'sha256:'")
        digest = v.split(":", 1)[1]
        if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest.lower()):
            raise ValueError("checksum digest must be exactly 64 lowercase hex characters")
        return v

    # ---------------------------- Model Validator -------------------------
    @model_validator(mode="after")
    def _validate_workflow(self) -> "AgentConfiguration":  # noqa: D401
        roles: List[str] = [a.role for a in self.agents]
        unique_roles: Set[str] = set(roles)
        if len(unique_roles) != len(roles):
            raise ValueError("agent roles must be unique")
        # Build index for status checks
        role_map = {a.role: a for a in self.agents}

        if self.workflow.start_role not in unique_roles:
            raise ValueError(
                f"workflow.start_role '{self.workflow.start_role}' not defined in agents"
            )
        if role_map[self.workflow.start_role].status != AgentStatus.ACTIVE:
            raise ValueError("workflow.start_role must reference an active agent")
        undefined: list[str] = []
        inactive_refs: list[str] = []
        for edge in self.workflow.edges:
            if edge.from_role not in unique_roles or edge.to_role not in unique_roles:
                undefined.append(f"{edge.from_role}->{edge.to_role}")
            else:
                # Validate referenced roles are active
                if (
                    role_map[edge.from_role].status != AgentStatus.ACTIVE
                    or role_map[edge.to_role].status != AgentStatus.ACTIVE
                ):
                    inactive_refs.append(f"{edge.from_role}->{edge.to_role}")
        if undefined:
            raise ValueError(
                "workflow edges reference undefined roles: " + ", ".join(undefined)
            )
        if inactive_refs:
            raise ValueError(
                "workflow edges reference inactive roles: " + ", ".join(inactive_refs)
            )
        # Optional review policy semantic: if max_review_rounds > 0 ensure at least one other role
        if self.workflow.review_policy.max_review_rounds > 0 and len(unique_roles) < 2:
            raise ValueError(
                "review policy requires at least two distinct roles when max_review_rounds > 0"
            )
        return self

    # ---------------------------- Convenience -----------------------------
    def role_index(self) -> dict[str, AgentDefinition]:
        """Return mapping of role name to agent definition for quick lookups."""
        return {agent.role: agent for agent in self.agents}


def load_agent_config(path: str | bytes) -> AgentConfiguration:
    """Load an agent configuration JSON file from disk.

    Args:
        path: Filesystem path to JSON configuration.

    Returns:
        Parsed ``AgentConfiguration`` instance.
    """
    import json
    from pathlib import Path

    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return AgentConfiguration(**data)
