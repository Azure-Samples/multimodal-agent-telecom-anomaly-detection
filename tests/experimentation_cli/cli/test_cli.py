# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""CLI command tests (reorganized under cli/)."""

from __future__ import annotations

import pytest
from click.testing import CliRunner

from experimentation_cli.cli import eval_group


@pytest.fixture()
def runner() -> CliRunner:
    return CliRunner()


def test_eval_help(runner: CliRunner) -> None:
    result = runner.invoke(eval_group, ["--help"])
    assert result.exit_code == 0
    assert "Experimentation framework" in result.output
