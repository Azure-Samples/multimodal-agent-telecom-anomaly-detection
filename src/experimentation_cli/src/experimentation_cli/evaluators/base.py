# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Shim module re-exporting Azure's EvaluatorBase.

Projects should depend on the official Azure implementation for evaluation logic.
If azure-ai-evaluation is not installed, importing this module raises a clear
error guiding installation.
"""

try:  # pragma: no cover - import path
    from azure.ai.evaluation._evaluators._common import EvaluatorBase  # type: ignore
except Exception as exc:  # noqa: BLE001
    raise ImportError(
        "azure-ai-evaluation package is required to use EvaluatorBase; install with 'pip install azure-ai-evaluation'"
    ) from exc

__all__ = ["EvaluatorBase"]
