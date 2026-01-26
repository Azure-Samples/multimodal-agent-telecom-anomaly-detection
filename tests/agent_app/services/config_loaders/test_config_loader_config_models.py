# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Tests for environment-driven loader creation and caching."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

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
    AgentConfigLoader,
    AgentConfigValidationError,
    LocalFileAgentConfigLoader,
    create_loader_from_env,
    get_default_loader,
)

VALID_CHECKSUM = "sha256:" + ("0" * 64)


def _write_sample_config(base_dir: Path) -> None:
    now = datetime.now(timezone.utc)
    agent = AgentDefinition(
        agent_id="a1",
        display_name="Detector",
        role="detector",
        status="active",
        llm_deployment=LLMDeploymentConfig(
            deployment_name="gpt4",
            api_version="2024-05-01",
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
    workflow = WorkflowConfig(
        start_role="detector",
        edges=[WorkflowEdge(from_role="detector", to_role="detector")],
        review_policy={"max_review_rounds": 0},
    )
    config = AgentConfiguration(
        config_name="sample",
        config_version="1.0.0",
        created_at_utc=now,
        updated_at_utc=now,
        checksum=VALID_CHECKSUM,
        agents=[agent],
        workflow=workflow,
    )
    base_dir.mkdir(parents=True, exist_ok=True)
    (base_dir / "sample-1.0.0.json").write_text(
        config.model_dump_json(indent=2),
        encoding="utf-8",
    )


def test_create_loader_from_env_local(monkeypatch, tmp_path):  # noqa: D401
    _write_sample_config(tmp_path)
    monkeypatch.setenv("DOCUMENT_STORAGE_LOCATION", "LOCAL")
    monkeypatch.setenv("AGENT_CONFIG_DIR", str(tmp_path))

    loader = create_loader_from_env()
    loaded = loader.load("sample", "1.0.0")

    assert loaded.config_name == "sample"
    assert isinstance(loader, LocalFileAgentConfigLoader)


def test_create_loader_from_env_cosmos_missing(monkeypatch):  # noqa: D401
    monkeypatch.setenv("DOCUMENT_STORAGE_LOCATION", "COSMOS")
    for key in (
        "COSMOS_ENDPOINT",
        "COSMOS_KEY",
        "COSMOS_DATABASE",
        "COSMOS_CONTAINER",
    ):
        monkeypatch.delenv(key, raising=False)
    with pytest.raises(ValueError):
        create_loader_from_env()


def test_get_default_loader_caches(monkeypatch, tmp_path):  # noqa: D401
    _write_sample_config(tmp_path)
    monkeypatch.setenv("DOCUMENT_STORAGE_LOCATION", "LOCAL")
    monkeypatch.setenv("AGENT_CONFIG_DIR", str(tmp_path))

    first = get_default_loader(reset=True)
    second = get_default_loader()

    assert isinstance(first, AgentConfigLoader)
    assert first is second


def test_get_default_loader_reset(monkeypatch, tmp_path):  # noqa: D401
    _write_sample_config(tmp_path)
    monkeypatch.setenv("DOCUMENT_STORAGE_LOCATION", "LOCAL")
    monkeypatch.setenv("AGENT_CONFIG_DIR", str(tmp_path))

    get_default_loader(reset=True)
    # Corrupt the config file to force validation failure on next reset
    (tmp_path / "sample-1.0.0.json").write_text("{}", encoding="utf-8")

    with pytest.raises(AgentConfigValidationError):
        get_default_loader(reset=True).load("sample", "1.0.0")

    # Restore valid file for future tests
    _write_sample_config(tmp_path)
    get_default_loader(reset=True)
