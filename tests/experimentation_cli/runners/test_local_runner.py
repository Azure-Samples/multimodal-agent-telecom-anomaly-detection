# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Tests for LocalRunner (reorganized)."""

from __future__ import annotations

from pathlib import Path
import json

from experimentation_cli.runners import LocalRunner
from experimentation_cli.services.data_manager import DataManager
from experimentation_cli.services.config_service import save_config
from experimentation_cli.models import (
    EvaluationConfig,
    DatasetConfig,
    EvaluatorConfig,
    ExecutableConfig,
)


def _minimal_config(tmp: Path) -> EvaluationConfig:
    return EvaluationConfig(
        dataset=DatasetConfig(
            name="sample",
            version="0.0.1",
            config={},
            artifacts=None,
        ),
        evaluators=[
            EvaluatorConfig(
                name="dummy",
                module="dummy.module",
                **{"class": "DummyEvaluator"},
                parameters={},
            )
        ],
        executable=ExecutableConfig(
            type="module",
            path="dummy.exec",
            processor="run",
        ),
    )


def test_local_runner_expected_output_override(tmp_path: Path) -> None:
    """Global expected_output should override per-row expected values."""
    ds_dir = tmp_path / "sample" / "0.0.1"
    ds_dir.mkdir(parents=True)
    dataset_path = ds_dir / "data.jsonl"
    rows = [
        {"id": "1", "input": {"x": 1}, "expected_output": {"x": 10}},
        {"id": "2", "input": {"x": 2}, "expected_output": {"x": 20}},
    ]
    with dataset_path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    cfg = _minimal_config(tmp_path)
    # Apply global override
    cfg.expected_output = {"x": 999}
    # Use tmp_path for output
    cfg.output_path = tmp_path / "results"
    config_path = tmp_path / "config.yaml"
    save_config(cfg, config_path)

    runner = LocalRunner(
        config_path=config_path,
        dataset_path=dataset_path,
        data_manager=DataManager(endpoint="https://test.ai.azure.com")
    )
    ds = runner.run()
    assert all(row.expected_output == {"x": 999} for row in ds.rows)
    assert all(row.data_output == {"x": 999} for row in ds.rows)
