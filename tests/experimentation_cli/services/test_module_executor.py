# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Module executor tests (relocated)."""

from __future__ import annotations

from pathlib import Path
import textwrap
import sys

from experimentation_cli.models import ExecutableConfig
from experimentation_cli.services.executors.factory import get_executor


def test_module_executor_invokes_callable(tmp_path: Path) -> None:
    mod_dir = tmp_path / "mods"
    mod_dir.mkdir()
    module_file = mod_dir / "demo_exec.py"
    module_file.write_text(
        textwrap.dedent(
            """
            def run(payload):
                if isinstance(payload, dict):
                    payload = dict(payload)
                    payload["_processed"] = True
                    return payload
                return {"value": payload, "_processed": True}
            """
        ),
        encoding="utf-8",
    )
    sys.path.insert(0, str(mod_dir))
    config = ExecutableConfig(type="module", path="demo_exec", processor="run")
    executor = get_executor(config)
    result = executor.execute({"foo": 1})
    assert result["foo"] == 1
    assert result["_processed"] is True


def test_executor_factory_unknown_type() -> None:
    config = ExecutableConfig(type="unknown", path="x", processor="y")
    try:
        get_executor(config)
    except ValueError as exc:
        assert "Unsupported executable type" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("Expected ValueError for unsupported executor type")
