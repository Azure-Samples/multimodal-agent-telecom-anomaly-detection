# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Configuration data models for the experimentation CLI.

These Pydantic models represent the YAML schema described in the
`experimentation-framework-design.md` design document. They provide
structured validation, defaults, and helper utilities for loading an
evaluation configuration file.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator
from experimentation_cli.constants import DEFAULT_OUTPUT_DIR

__all__ = [
    "PythonPathConfig",
    "DatasetArtifactsConfig",
    "DatasetConfig",
    "EvaluatorConfig",
    "ExecutableConfig",
    "EvaluationConfig",
    "load_evaluation_config",
]


class PythonPathConfig(BaseModel):
    """Additional python path entry for dynamic module loading.

    Attributes:
        path: Filesystem path to add to sys.path.
        requirements: Optional path to a requirements.txt file whose
            dependencies should be installed prior to import resolution.
    """

    path: Path
    requirements: Optional[Path] = None

    @field_validator("path")
    def _ensure_path_not_empty(cls, v: Path) -> Path:  # noqa: D401
        """Validate path is non-empty (exists check deferred to runtime)."""
        if not str(v).strip():  # empty string / whitespace
            raise ValueError("python_paths.path cannot be empty")
        return v


class DatasetArtifactsConfig(BaseModel):
    """Configuration for dataset artifacts injection (optional section)."""

    enabled: bool = False
    base_path: Optional[Path] = Field(
        default=None, description="Base directory containing artifact files"
    )
    files: Optional[List[str]] = Field(
        default=None, description="Explicit list of artifact filenames to include"
    )

    @model_validator(mode="after")
    def _validate_when_enabled(self) -> "DatasetArtifactsConfig":  # noqa: D401
        """Validate base_path provided if artifacts enabled.

        We do not enforce existence here to keep model pure; runtime loader
        can perform IO checks.
        """
        if self.enabled and not self.base_path:
            raise ValueError(
                "dataset.artifacts.base_path must be provided when artifacts are enabled"
            )
        return self


class DatasetConfig(BaseModel):
    """Dataset identification and configuration block."""

    name: str
    version: str
    config: Dict[str, Any] = Field(
        default_factory=dict, description="Arbitrary dataset-specific config values"
    )
    artifacts: Optional[DatasetArtifactsConfig] = None

    @field_validator("name", "version")
    def _non_empty(cls, v: str) -> str:  # noqa: D401
        """Ensure string fields are non-empty."""
        if not v or not v.strip():
            raise ValueError("Value cannot be empty")
        return v


class EvaluatorConfig(BaseModel):
    """A single evaluator definition."""

    name: str
    module: str
    class_name: str = Field(alias="class")
    parameters: Dict[str, Any] = Field(default_factory=dict)
    data_mapping: Dict[str, str] = Field(
        default_factory=dict,
        description=(
            "Mapping from source field names (raw result keys) to evaluator input names. "
            "Example: {'predicted': 'response', 'expected': 'ground_truth'}"
        ),
    )

    @model_validator(mode="after")
    def _validate_names(self) -> "EvaluatorConfig":  # noqa: D401
        """Basic sanity checks for evaluator naming.

        - name used for metric prefixing should be simple (no spaces).
        - module path should use dot notation.
        - class name should be CamelCase-ish (basic check only).
        """
        if " " in self.name:
            raise ValueError("evaluator.name should not contain spaces")
        if "/" in self.module:
            raise ValueError("evaluator.module must be a Python dotted path (no '/')")
        if not self.class_name[:1].isalpha():
            raise ValueError("evaluator class must start with a letter")
        return self

    class Config:
        """Pydantic configuration for alias handling."""
        populate_by_name = True  # allow using either 'class' or 'class_name'


class ExecutableConfig(BaseModel):
    """Definition of the system-under-test execution target."""

    type: str = Field(description="Execution type: module | script | endpoint | ...")
    path: str = Field(description="Module path or script path")
    processor: str = Field(description="Function/class entrypoint to invoke")
    config: Dict[str, Any] = Field(
        default_factory=dict, description="Arbitrary executable configuration"
    )

    @field_validator("type", "path", "processor")
    def _not_blank(cls, v: str) -> str:  # noqa: D401
        """Ensure required string fields are non-empty."""
        if not v or not v.strip():
            raise ValueError("Value cannot be blank")
        return v


class EvaluationConfig(BaseModel):
    """Top-level evaluation configuration model.

    Mirrors the YAML structure documented in the design doc.
    """

    python_paths: List[PythonPathConfig] = Field(
        default_factory=list, description="Additional module search paths"
    )
    dataset: DatasetConfig
    evaluators: List[EvaluatorConfig] = Field(
        default_factory=list, description="List of evaluators to apply"
    )
    executable: ExecutableConfig
    local_mode: bool = True
    output_path: Path = Field(default=DEFAULT_OUTPUT_DIR)
    expected_output: Any | None = Field(
        default=None,
        description="Global expected output applied to all rows (overrides per-row values if provided)",
    )

    @model_validator(mode="after")
    def _ensure_evaluators_unique(self) -> "EvaluationConfig":  # noqa: D401
        """Ensure evaluator names are unique (prevents metric overwrite)."""
        names = [e.name for e in self.evaluators]
        if len(names) != len(set(names)):
            raise ValueError("Evaluator names must be unique")
        return self


def load_evaluation_config(path: Path | str) -> EvaluationConfig:
    """Load an evaluation configuration from a YAML file.

    Args:
        path: Path to a YAML configuration file.

    Returns:
        Parsed `EvaluationConfig` instance.
    """
    path_obj = Path(path)
    if not path_obj.exists():  # pragma: no cover - defensive
        raise FileNotFoundError(path_obj)
    text = path_obj.read_text(encoding="utf-8")
    raw = yaml.safe_load(text) or {}
    return EvaluationConfig.model_validate(raw)
