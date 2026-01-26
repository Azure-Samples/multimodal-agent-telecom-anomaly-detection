# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Abstract runner base class with shared persistence utilities."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Protocol

from experimentation_cli.models import EvaluationConfig, EvaluationDataSet
from experimentation_cli.services.data_manager import DataManager


class SupportsConfig(Protocol):  # pragma: no cover - structural typing only
    """Protocol for objects exposing an EvaluationConfig via `config` attribute."""

    config: EvaluationConfig


class BaseRunner(ABC):
    """Base contract for executing an evaluation run.

    Lifecycle handled by concrete runners:
        1. Load configuration
        2. Prepare execution environment (paths, deps)
        3. Load dataset
        4. Execute system-under-test across rows
        5. Apply evaluators (future)
        6. Persist results / metrics

    A `data_manager` MUST be injected (dependency inversion); BaseRunner never
    instantiates its own to keep testability and remove hidden coupling.
    """

    def __init__(self, *, data_manager: DataManager):
        """Initialize the runner.

        Args:
            data_manager: Object responsible for dataset IO and result
                persistence. Must implement the methods used by concrete
                runners (duck-typed), typically `load_dataset` and
                `upload_results`.

        Raises:
            ValueError: If `data_manager` is None.
        """
        if data_manager is None:  # explicit enforcement
            raise ValueError("BaseRunner requires a data_manager instance (dependency injection)")
        self._data_manager = data_manager

    @property
    def data_manager(self) -> DataManager:  # pragma: no cover - trivial accessor
        """Return injected data manager (read-only)."""
        return self._data_manager

    @abstractmethod
    def run(self) -> EvaluationDataSet:  # noqa: D401
        """Execute the evaluation and return populated dataset."""
        raise NotImplementedError
