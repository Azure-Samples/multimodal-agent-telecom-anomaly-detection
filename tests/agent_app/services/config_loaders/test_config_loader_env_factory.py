# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Tests for environment-based configuration loader factory."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from agent_app.models.agent_config import (
    AgentConfiguration,
    AgentDefinition,
    LLMDeploymentConfig,
    InstructionBlock,
    RuntimeLimits,
    WorkflowConfig,
    WorkflowEdge,
)
from agent_app.services.config_loaders import create_loader_from_env


VALID_CHECKSUM = "sha256:" + ("0" * 64)


def _write_example_config(dir_path: Path) -> None:
    now = datetime.now(timezone.utc)
    agent = AgentDefinition(
        agent_id="a1",
        display_name="Detector",
        role="detector",
        status="active",
        llm_deployment=LLMDeploymentConfig(
            deployment_name="gpt4", api_version="2024-05-01"
        ),
        instructions=InstructionBlock(format="markdown", content="Do detection"),
        allowed_tool_names=[],
        runtime_limits=RuntimeLimits(
            max_tokens=100,
            max_tool_invocations=1,
            max_concurrent_tools=1,
            timeout_seconds=10,
        ),
    )
    wf = WorkflowConfig(
        start_role="detector",
        edges=[WorkflowEdge(from_role="detector", to_role="detector")],
        review_policy={"max_review_rounds": 0},
    )
    cfg = AgentConfiguration(
        config_name="sample",
        config_version="1.0.0",
        created_at_utc=now,
        updated_at_utc=now,
        checksum=VALID_CHECKSUM,
        agents=[agent],
        workflow=wf,
    )
    dir_path.mkdir(parents=True, exist_ok=True)
    (dir_path / "sample-1.0.0.json").write_text(
        cfg.model_dump_json(indent=2), encoding="utf-8"
    )


def test_env_local(monkeypatch, tmp_path):  # noqa: D401
    cfg_dir = tmp_path / "cfgs"
    _write_example_config(cfg_dir)
    monkeypatch.setenv("DOCUMENT_STORAGE_LOCATION", "LOCAL")
    monkeypatch.setenv("AGENT_CONFIG_DIR", str(cfg_dir))
    loader = create_loader_from_env()
    loaded = loader.load("sample", "1.0.0")
    assert loaded.config_name == "sample"
