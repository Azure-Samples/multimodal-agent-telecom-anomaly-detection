# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Tests for experimentation_cli.services.config_service."""

from __future__ import annotations

from pathlib import Path
import textwrap

import pytest

from experimentation_cli.models import EvaluationConfig
from experimentation_cli.services.config_service import (
    load_config,
    save_config,
)


def _write(tmp_path: Path, content: str, name: str = "config.yaml") -> Path:
    p = tmp_path / name
    p.write_text(textwrap.dedent(content).strip() + "\n", encoding="utf-8")
    return p


def test_load_config_success(tmp_path: Path) -> None:
    cfg_path = _write(
        tmp_path,
        """
        dataset:
          name: test-ds
          version: "1"
        evaluators: []
        executable:
          type: module
          path: echo_module
          processor: run
        """,
    )
    cfg = load_config(cfg_path)
    assert isinstance(cfg, EvaluationConfig)
    assert cfg.dataset.name == "test-ds"


def test_load_config_invalid_extension(tmp_path: Path) -> None:
    cfg_path = _write(
        tmp_path,
        """
        dataset:
          name: test-ds
          version: "1"
        evaluators: []
        executable:
          type: module
          path: echo_module
          processor: run
        """,
        name="config.txt",
    )
    with pytest.raises(ValueError):
        load_config(cfg_path)


def test_save_and_reload_roundtrip(tmp_path: Path) -> None:
    # Build config programmatically
    cfg = EvaluationConfig(
        dataset={"name": "rt", "version": "1"},
        evaluators=[],
        executable={"type": "module", "path": "m", "processor": "p"},
    )
    out_path = tmp_path / "written.yaml"
    save_config(cfg, out_path)
    reloaded = load_config(out_path)
    assert reloaded.dataset.name == "rt"
    assert reloaded.executable.path == "m"
