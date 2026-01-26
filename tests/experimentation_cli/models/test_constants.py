# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Constants module tests (relocated)."""

from __future__ import annotations

from experimentation_cli import constants


def test_constants_values():
    assert ".yaml" in constants.CONFIG_FILE_EXTENSIONS
    assert constants.DEFAULT_OUTPUT_DIR.name == "results"
    assert constants.CLI_ROOT_COMMAND == "eval"
    assert constants.CLI_COMMAND_RUN == "run"
