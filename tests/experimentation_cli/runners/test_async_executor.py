# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Async executor test ensuring LocalRunner awaits coroutine results."""

from __future__ import annotations

from pathlib import Path
import sys
import textwrap
import json

from experimentation_cli.runners import LocalRunner
from experimentation_cli.services.data_manager import DataManager


def _write_dataset(path: Path) -> None:
    rows = [
        {"id": "1", "input": {"value": 2}, "expected_output": 4},
        {"id": "2", "input": {"value": 5}, "expected_output": 10},
    ]
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")


def test_local_runner_with_async_module_executor(tmp_path: Path) -> None:
    mod_dir = tmp_path / "mods"
    mod_dir.mkdir()
    module_file = mod_dir / "async_exec.py"
    module_file.write_text(
        textwrap.dedent(
            """
            import asyncio

            async def run(payload):
                '''Executor that doubles nested input.value.

                The experimentation framework now passes the FULL JSONL line
                as `payload` (including id, input, expected_output). We
                therefore drill into payload["input"]["value"].
                '''
                await asyncio.sleep(0.01)
                v = payload.get("input", {}).get("value")
                return {"doubled": v * 2}
            """
        ),
        encoding="utf-8",
    )
    sys.path.insert(0, str(mod_dir))

    ds_dir = tmp_path / "test" / "1"
    ds_dir.mkdir(parents=True)
    dataset_file = ds_dir / "data.jsonl"
    _write_dataset(dataset_file)

    # Create results directory for test output
    results_dir = tmp_path / "results"
    results_dir.mkdir()

    config_yaml = tmp_path / "config.yaml"
    config_yaml.write_text(
        textwrap.dedent(
            f"""
            dataset:
              name: test
              version: '1'
            evaluators: []
            executable:
              type: module
              path: async_exec
              processor: run
            output_path: {results_dir}
            """
        ),
        encoding="utf-8",
    )

    runner = LocalRunner(
        config_path=config_yaml,
        dataset_path=dataset_file,
        data_manager=DataManager(endpoint="https://test.ai.azure.com")
    )
    ds = runner.run()
    outputs = [r.data_output for r in ds.rows]
    assert outputs[0]["doubled"] == 4
    assert outputs[1]["doubled"] == 10
