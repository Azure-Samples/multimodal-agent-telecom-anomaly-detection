# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Tests for experimentation_cli.models.config Pydantic models."""

from __future__ import annotations

from pathlib import Path
import textwrap

import pytest

from experimentation_cli.models import load_evaluation_config, EvaluationConfig


def write_yaml(tmp_path: Path, content: str, name: str = "config.yaml") -> Path:
    path = tmp_path / name
    path.write_text(textwrap.dedent(content).strip() + "\n", encoding="utf-8")
    return path


def test_load_minimal_config(tmp_path: Path) -> None:
    cfg_path = write_yaml(
        tmp_path,
        """
        dataset:
          name: ds
          version: "1.0"
        evaluators: []
        executable:
          type: module
          path: simple_echo_module
          processor: run
        """,
    )
    cfg = load_evaluation_config(cfg_path)
    assert isinstance(cfg, EvaluationConfig)
    assert cfg.dataset.name == "ds"
    assert cfg.local_mode is True  # default
    assert cfg.output_path.name == "results"


def test_full_config_with_artifacts_and_evaluators(tmp_path: Path) -> None:
    cfg_path = write_yaml(
        tmp_path,
        """
        python_paths:
          - path: ../shared
            requirements: ../shared/requirements.txt
        dataset:
          name: hello-world
          version: "2.0"
          config:
            expected_output_field: expected_output
          artifacts:
            enabled: true
            base_path: artifacts/
            files:
              - policy.pdf
        evaluators:
          - name: response_length
            module: evaluators.response_length
            class: ResponseLengthEvaluator
            parameters:
              min_length: 10
              max_length: 500
        executable:
          type: module
          path: simple_echo_module
          processor: run
          config: {}
        local_mode: false
        output_path: custom_results
        """,
    )
    cfg = load_evaluation_config(cfg_path)
    assert cfg.local_mode is False
    assert cfg.output_path.name == "custom_results"
    assert cfg.dataset.artifacts and cfg.dataset.artifacts.enabled is True
    assert cfg.evaluators[0].name == "response_length"


def test_missing_required_field(tmp_path: Path) -> None:
    cfg_path = write_yaml(
        tmp_path,
        """
        # missing dataset
        evaluators: []
        executable:
          type: module
          path: simple_echo_module
          processor: run
        """,
    )
    with pytest.raises(Exception):  # broad; pydantic raises ValidationError
        load_evaluation_config(cfg_path)
