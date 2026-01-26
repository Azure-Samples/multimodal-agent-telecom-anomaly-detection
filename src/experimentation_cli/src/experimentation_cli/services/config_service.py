# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Service utilities for loading and saving evaluation configuration YAML.

This module provides thin wrappers around the Pydantic models defined in
`experimentation_cli.models.config` to convert between YAML files and
`EvaluationConfig` instances.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from experimentation_cli.models import EvaluationConfig
from experimentation_cli.constants import CONFIG_FILE_EXTENSIONS

__all__ = ["load_config", "save_config"]


def load_config(path: Path | str) -> EvaluationConfig:
    """Load an `EvaluationConfig` from a YAML file.

    Args:
        path: Path to YAML configuration file (.yaml or .yml).

    Returns:
        Parsed `EvaluationConfig` instance.

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If the file extension is unsupported or YAML is empty.
        ValidationError: If the content does not conform to the schema.
    """
    path_obj = Path(path)
    if not path_obj.exists():  # pragma: no cover - defensive
        raise FileNotFoundError(path_obj)
    if path_obj.suffix.lower() not in CONFIG_FILE_EXTENSIONS:
        raise ValueError(
            f"Unsupported config extension '{path_obj.suffix}'. Expected one of {CONFIG_FILE_EXTENSIONS}"
        )
    raw_text = path_obj.read_text(encoding="utf-8")
    data = yaml.safe_load(raw_text)
    if data is None:
        raise ValueError("Configuration file is empty or invalid YAML")
    try:
        return EvaluationConfig.model_validate(data)
    except ValidationError:
        # Re-raise directly to preserve pydantic details
        raise


def save_config(config: EvaluationConfig, path: Path | str, *, include_defaults: bool = True) -> Path:
    """Serialize an `EvaluationConfig` to a YAML file.

    Args:
        config: The configuration instance to serialize.
        path: Destination file path (will be overwritten if exists).
        include_defaults: Whether to include default-valued fields explicitly.

    Returns:
        Path object referencing the written file.
    """
    path_obj = Path(path)
    obj: dict[str, Any] = config.model_dump(by_alias=True)
    if not include_defaults:
        obj = config.model_dump(by_alias=True, exclude_unset=True)

    def convert(value: Any) -> Any:
        if isinstance(value, Path):
            return str(value)
        if isinstance(value, list):
            return [convert(v) for v in value]
        if isinstance(value, dict):
            return {k: convert(v) for k, v in value.items()}
        return value

    serializable = convert(obj)
    path_obj.write_text(
        yaml.safe_dump(serializable, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    return path_obj
