# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Module-based executor implementation.

Loads a Python module (or attribute path) from `ExecutableConfig.path` and
invokes the callable specified by `ExecutableConfig.processor`.

Minimal viable behavior: import once, call per row.
"""

from __future__ import annotations

import importlib
from typing import Any, Callable

from experimentation_cli.models import ExecutableConfig
from .base import BaseExecutor

__all__ = ["ModuleExecutor"]


class ModuleExecutor(BaseExecutor):
    """Executor that invokes a callable from a Python module."""

    def __init__(self, config: ExecutableConfig):  # noqa: D401
        """Initialize executor and prepare callable cache slot."""
        super().__init__(config)
        self._callable: Callable[[Any], Any] | None = None

    def _resolve_callable(self) -> Callable[[Any], Any]:
        if self._callable is not None:  # cached
            return self._callable
        module = importlib.import_module(self.config.path)
        try:
            func = getattr(module, self.config.processor)
        except AttributeError as exc:  # pragma: no cover - defensive
            raise RuntimeError(
                f"Processor '{self.config.processor}' not found in module '{self.config.path}'"
            ) from exc
        if not callable(func):  # pragma: no cover
            raise TypeError(
                f"Resolved attribute '{self.config.processor}' is not callable"
            )
        self._callable = func
        return func

    def execute(self, data_input: Any) -> Any:  # noqa: D401
        """Execute configured module callable passing row input.

        Args:
            data_input: Input object from dataset row.

        Returns:
            Callable return value.
        """
        func = self._resolve_callable()
        return func(data_input)
