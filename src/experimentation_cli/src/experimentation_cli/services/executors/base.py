# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Base executor abstraction for running the system-under-test.

Executors are responsible for taking an input payload (row.data_input) and
producing an output (row.data_output) according to the execution strategy
described in `ExecutableConfig` (module import, script, endpoint, etc.).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Protocol

from experimentation_cli.models import ExecutableConfig

__all__ = ["BaseExecutor"]


class SupportsExecutableConfig(Protocol):  # pragma: no cover - structural typing helper
    """Protocol subset for objects providing an executable configuration."""

    executable: ExecutableConfig


class BaseExecutor(ABC):
    """Abstract base class for execution strategies."""

    def __init__(self, config: ExecutableConfig):
        """Store executable configuration instance."""
        self.config = config

    @abstractmethod
    def execute(self, data_input: Any) -> Any:
        """Execute on a single row input and return the output.

        Args:
            data_input: Arbitrary row input structure.

        Returns:
            Arbitrary output object (will be assigned to row.data_output).
        """
        raise NotImplementedError
