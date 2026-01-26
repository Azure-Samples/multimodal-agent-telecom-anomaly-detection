# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Centralized constants for the experimentation CLI package.

This module consolidates common constant values to avoid scattering
string literals and magic values across the codebase.
"""

from __future__ import annotations

from pathlib import Path
import secrets

# ---------------------------------------------------------------------------
# Configuration / File Handling
# ---------------------------------------------------------------------------

# Supported configuration file extensions
CONFIG_FILE_EXTENSIONS: set[str] = {".yaml", ".yml"}

# Default output directory for evaluation results
DEFAULT_OUTPUT_DIR: Path = Path("results")

# Default name of a scaffolded configuration file
DEFAULT_CONFIG_FILENAME: str = "evaluation_config.yaml"

# ---------------------------------------------------------------------------
# CLI / Command Names
# ---------------------------------------------------------------------------

CLI_ROOT_COMMAND: str = "eval"
CLI_COMMAND_RUN: str = "run"

# ---------------------------------------------------------------------------
# Misc / Keys
# ---------------------------------------------------------------------------

EVALUATOR_CLASS_FIELD: str = "class"
EVALUATOR_PARAMETERS_FIELD: str = "parameters"

# Experiment / metadata keys
EXPERIMENT_ID_KEY: str = "experiment_id"
RUNNER_KEY: str = "runner"
DEFAULT_EVALUATOR_SCAN_DIR: str = "evaluators"

# ---------------------------------------------------------------------------
# Experiment ID generation
# ---------------------------------------------------------------------------

# Restricted alphabet (omits ambiguous characters like 0,O,1,I,L) for readable IDs
EXPERIMENT_ID_ALPHABET: str = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
EXPERIMENT_ID_PREFIX: str = "exp_"
EXPERIMENT_ID_LENGTH: int = 8  # number of random symbols after prefix


def generate_experiment_id() -> str:
    """Generate a short, human-friendly experiment identifier.

    Returns:
        Experiment id string of the form 'exp_<RANDOM>' where RANDOM is
        EXPERIMENT_ID_LENGTH characters drawn from EXPERIMENT_ID_ALPHABET.
    """
    return EXPERIMENT_ID_PREFIX + "".join(secrets.choice(EXPERIMENT_ID_ALPHABET) for _ in range(EXPERIMENT_ID_LENGTH))


__all__ = [
    "CONFIG_FILE_EXTENSIONS",
    "DEFAULT_OUTPUT_DIR",
    "DEFAULT_CONFIG_FILENAME",
    "CLI_ROOT_COMMAND",
    "CLI_COMMAND_RUN",
    "EVALUATOR_CLASS_FIELD",
    "EVALUATOR_PARAMETERS_FIELD",
    "EXPERIMENT_ID_KEY",
    "RUNNER_KEY",
    "DEFAULT_EVALUATOR_SCAN_DIR",
    "EXPERIMENT_ID_ALPHABET",
    "EXPERIMENT_ID_PREFIX",
    "EXPERIMENT_ID_LENGTH",
    "generate_experiment_id",
]
