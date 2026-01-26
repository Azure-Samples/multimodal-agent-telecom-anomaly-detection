# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Tests for agent configuration Pydantic models."""

from __future__ import annotations

import pytest
from datetime import datetime, timezone

from agent_app.models.agent_config import (
    AgentConfiguration,
    AgentDefinition,
    InstructionBlock,
    LLMDeploymentConfig,
    RuntimeLimits,
    WorkflowConfig,
    WorkflowEdge,
)


def _ts() -> datetime:
    return datetime(2025, 10, 10, 12, 0, 0, tzinfo=timezone.utc)


def _agent(role: str, agent_id: str | None = None) -> AgentDefinition:
    return AgentDefinition(
        agent_id=agent_id or f"{role}-v1",
        display_name=f"Role {role}",
        role=role,
        status="active",
        llm_deployment=LLMDeploymentConfig(deployment_name="gpt-5", api_version="2025-09-01-preview"),
        instructions=InstructionBlock(format="markdown", content="Do X", version="v1"),
        allowed_tool_names=[],
        runtime_limits=RuntimeLimits(
            max_tokens=1000, max_tool_invocations=10, max_concurrent_tools=1, timeout_seconds=60
        ),
    )


def test_agent_configuration_valid():
    cfg = AgentConfiguration(
        config_name="production",
        config_version="1.0.0",
        description="test",
        created_at_utc=_ts(),
        updated_at_utc=_ts(),
        checksum="sha256:" + ("0" * 64),
        agents=[_agent("detector"), _agent("reviewer")],
        workflow=WorkflowConfig(
            start_role="detector", edges=[WorkflowEdge(from_role="detector", to_role="reviewer")]
        ),
    )
    assert cfg.workflow.start_role == "detector"
    assert set(cfg.role_index().keys()) == {"detector", "reviewer"}


def test_agent_configuration_invalid_start_role():
    with pytest.raises(ValueError, match="start_role 'ghost'"):
        AgentConfiguration(
            config_name="prod",
            config_version="1.0.0",
            description="test",
            created_at_utc=_ts(),
            updated_at_utc=_ts(),
            checksum="sha256:" + ("1" * 64),
            agents=[_agent("detector")],
            workflow=WorkflowConfig(start_role="ghost", edges=[]),
        )


def test_agent_configuration_invalid_edge():
    with pytest.raises(ValueError, match="edges reference undefined roles"):
        AgentConfiguration(
            config_name="prod",
            config_version="1.0.0",
            description="test",
            created_at_utc=_ts(),
            updated_at_utc=_ts(),
            checksum="sha256:" + ("2" * 64),
            agents=[_agent("detector")],
            workflow=WorkflowConfig(
                start_role="detector", edges=[WorkflowEdge(from_role="detector", to_role="reviewer")]
            ),
        )


def test_agent_configuration_duplicate_roles():
    with pytest.raises(ValueError, match="roles must be unique"):
        AgentConfiguration(
            config_name="prod",
            config_version="1.0.0",
            description="test",
            created_at_utc=_ts(),
            updated_at_utc=_ts(),
            checksum="sha256:" + ("3" * 64),
            agents=[_agent("detector"), _agent("detector", agent_id="detector-v2")],
            workflow=WorkflowConfig(start_role="detector", edges=[]),
        )


def test_agent_configuration_rejects_placeholder_checksum():
    with pytest.raises(ValueError, match="checksum digest must be exactly 64 lowercase hex characters"):
        AgentConfiguration(
            config_name="prod",
            config_version="1.0.0",
            description="test",
            created_at_utc=_ts(),
            updated_at_utc=_ts(),
            checksum="sha256:REPLACEME",
            agents=[_agent("detector")],
            workflow=WorkflowConfig(start_role="detector", edges=[]),
        )
