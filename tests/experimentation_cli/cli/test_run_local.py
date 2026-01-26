# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Integration tests for `eval run` local command."""

from __future__ import annotations

import os
import textwrap
from pathlib import Path

from click.testing import CliRunner

from experimentation_cli.cli import eval_group


def test_run_command_minimal(tmp_path: Path) -> None:
    # Arrange: dataset + minimal config
    # The CLI infers dataset path relative to CWD: datasets/<name>/<version>/*.jsonl
    # So we switch into a temp working directory and create that structure.
    orig_cwd = os.getcwd()
    os.chdir(tmp_path)
    try:
        ds_dir = Path("datasets") / "sample" / "0.0.1"
        ds_dir.mkdir(parents=True)
        dataset_path = ds_dir / "sample.jsonl"
        dataset_path.write_text('{"id": "1", "input": {}, "expected_output": {}}\n', encoding="utf-8")
        config = Path("config.yaml")
    except Exception:
        os.chdir(orig_cwd)
        raise
    # Create output directory in tmp_path with absolute path
    output_dir = tmp_path / "results"
    output_dir.mkdir()

    config.write_text(
        textwrap.dedent(
            f"""
            dataset:
              name: sample
              version: 0.0.1
            evaluators: []
            executable:
              type: module
              path: dummy.exec
              processor: run
            local_mode: true
            output_path: {output_dir}
            """
        ).strip(),
        encoding="utf-8",
    )
    runner = CliRunner()
    result = runner.invoke(
        eval_group,
        [
            "run",
            "--config",
            str(config),
        ],
    )
    try:
        assert result.exit_code == 0, result.output
        # CLI now outputs text instead of JSON
        assert "Experiment" in result.output
        assert "completed successfully" in result.output
        assert "Rows processed: 1" in result.output
    finally:
        os.chdir(orig_cwd)
