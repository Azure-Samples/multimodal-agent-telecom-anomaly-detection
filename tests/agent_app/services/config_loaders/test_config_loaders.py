# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Tests for agent configuration loader implementations."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from agent_app.models.agent_config import (
    AgentConfiguration,
    AgentDefinition,
    InstructionBlock,
    LLMDeploymentConfig,
    RuntimeLimits,
    WorkflowConfig,
    WorkflowEdge,
)
from agent_app.services.config_loaders import (
    AgentConfigNotFoundError,
    AgentConfigValidationError,
    CosmosAgentConfigLoader,
    LocalFileAgentConfigLoader,
)

VALID_CHECKSUM = "sha256:" + ("0" * 64)


def _example_config() -> AgentConfiguration:
    now = datetime.now(timezone.utc)
    agent = AgentDefinition(
        agent_id="a1",
        display_name="Detector",
        role="detector",
        status="active",
        llm_deployment=LLMDeploymentConfig(deployment_name="gpt4", api_version="2024-05-01"),
        instructions=InstructionBlock(format="markdown", content="Do detection", version="v1"),
        allowed_tool_names=["t1"],
        runtime_limits=RuntimeLimits(
            max_tokens=1000,
            max_tool_invocations=5,
            max_concurrent_tools=1,
            timeout_seconds=30,
        ),
    )
    wf = WorkflowConfig(
        start_role="detector",
        edges=[WorkflowEdge(from_role="detector", to_role="detector")],
        review_policy={"max_review_rounds": 0},  # allow single-role workflow
    )
    return AgentConfiguration(
        config_name="sample",
        config_version="1.0.0",
        description="sample config",
        created_at_utc=now,
        updated_at_utc=now,
        checksum=VALID_CHECKSUM,
        agents=[agent],
        workflow=wf,
    )


class TestLocalFileLoader:
    """Tests for local file loader functionality."""

    def test_load_success(self, tmp_path: Path):
        cfg = _example_config()
        path = tmp_path / "cfg-1.0.0.json"
        path.write_text(cfg.model_dump_json(indent=2), encoding="utf-8")

        loader = LocalFileAgentConfigLoader(base_dir=tmp_path)
        loaded = loader.load("cfg", "1.0.0")
        assert loaded.config_name == cfg.config_name
        assert loaded.agents[0].role == "detector"

    def test_not_found(self, tmp_path: Path):
        loader = LocalFileAgentConfigLoader(base_dir=tmp_path)
        with pytest.raises(AgentConfigNotFoundError):
            loader.load("missing", "1.0.0")

    def test_invalid_schema(self, tmp_path: Path):
        # Remove required field 'agents'
        invalid = {
            "config_name": "bad",
            "config_version": "1",
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "updated_at_utc": datetime.now(timezone.utc).isoformat(),
            "checksum": VALID_CHECKSUM,
            "workflow": {"start_role": "x", "edges": []},
        }
        path = tmp_path / "bad-1.0.0.json"
        path.write_text(__import__("json").dumps(invalid), encoding="utf-8")
        loader = LocalFileAgentConfigLoader(base_dir=tmp_path)
        with pytest.raises(AgentConfigValidationError):
            loader.load("bad", "1.0.0")


class StubContainer:
    """Simple in-memory stub mimicking Cosmos container read_item API."""

    def __init__(self, docs: dict[str, Any]):
        """Initialize stub with in-memory documents."""
        self._docs = docs

    def read_item(self, item: str, partition_key: str | None):  # noqa: D401
        if item not in self._docs:
            raise KeyError(item)
        return self._docs[item]


class TestCosmosLoader:
    """Tests for Cosmos DB loader using stub container."""

    def test_load_success(self):
        cfg = _example_config()
        stub = StubContainer({"sample-1.0.0": cfg.model_dump()})
        loader = CosmosAgentConfigLoader(stub)
        loaded = loader.load("sample", "1.0.0")
        assert loaded.config_version == cfg.config_version

    def test_not_found(self):
        stub = StubContainer({})
        loader = CosmosAgentConfigLoader(stub)
        with pytest.raises(AgentConfigNotFoundError):
            loader.load("missing", "1.0.0")

    def test_validation_error(self):
        stub = StubContainer({"bad-1.0.0": {"foo": "bar"}})
        loader = CosmosAgentConfigLoader(stub)
        with pytest.raises(AgentConfigValidationError):
            loader.load("bad", "1.0.0")
