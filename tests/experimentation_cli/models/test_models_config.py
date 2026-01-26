# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Config model tests (reorganized)."""

from __future__ import annotations

from pathlib import Path
import textwrap
import pytest

from experimentation_cli.models import load_evaluation_config, EvaluationConfig


def _write_yaml(tmp_path: Path, content: str, name: str = "config.yaml") -> Path:
    p = tmp_path / name
    p.write_text(textwrap.dedent(content).strip() + "\n", encoding="utf-8")
    return p


def test_minimal_config(tmp_path: Path) -> None:
    cfg_path = _write_yaml(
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


def test_missing_required_dataset(tmp_path: Path) -> None:
    cfg_path = _write_yaml(
        tmp_path,
        """
        evaluators: []
        executable:
          type: module
          path: simple_echo_module
          processor: run
        """,
    )
    with pytest.raises(Exception):
        load_evaluation_config(cfg_path)
