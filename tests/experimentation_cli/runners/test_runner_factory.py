# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Tests for runner factory selection logic."""

from __future__ import annotations

from pathlib import Path

import pytest

from experimentation_cli.runners import get_runner, LocalRunner, AzureRunner
from experimentation_cli.models import EvaluationConfig, DatasetConfig, ExecutableConfig
from experimentation_cli.services.config_service import save_config


def _config(local: bool) -> EvaluationConfig:
    return EvaluationConfig(
        dataset=DatasetConfig(name="sample", version="0.0.1", config={}, artifacts=None),
        evaluators=[],
        executable=ExecutableConfig(type="module", path="dummy.exec", processor="run"),
        local_mode=local,
    )


def test_runner_factory_local(tmp_path: Path) -> None:
    cfg = _config(True)
    cfg_path = tmp_path / "cfg.yaml"
    save_config(cfg, cfg_path)
    # dataset path need not exist for instantiation, only for run; but create folder structure for consistency
    ds_dir = tmp_path / "sample" / "0.0.1"
    ds_dir.mkdir(parents=True)
    ds_path = ds_dir / "data.jsonl"
    ds_path.write_text("{ }\n")
    runner = get_runner(cfg, config_path=cfg_path, dataset_path=ds_path)
    assert isinstance(runner, LocalRunner)


def test_runner_factory_azure(tmp_path: Path) -> None:
    cfg = _config(False)
    cfg_path = tmp_path / "cfg.yaml"
    save_config(cfg, cfg_path)
    ds_dir = tmp_path / "sample" / "0.0.1"
    ds_dir.mkdir(parents=True)
    ds_path = ds_dir / "data.jsonl"
    ds_path.write_text("{ }\n")
    runner = get_runner(cfg, config_path=cfg_path, dataset_path=ds_path)
    assert isinstance(runner, AzureRunner)
    with pytest.raises(NotImplementedError):
        runner.run()
