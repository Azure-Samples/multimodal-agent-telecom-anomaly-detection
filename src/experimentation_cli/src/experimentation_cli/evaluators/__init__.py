# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Evaluator package.

Canonical home for:
* `EvaluatorBase`
* Built-in evaluators (e.g. `ExactLabelMatch`)
* Factory: `load_evaluators`

Deprecated path: `experimentation_cli.services.evaluators.factory` (shim).
"""

from .basic import F1Score, Precision, Recall  # noqa: F401
from .exact_label import ExactLabelMatch  # noqa: F401
from .factory import load_evaluators  # noqa: F401

__all__ = ["load_evaluators", "ExactLabelMatch", "Recall", "Precision", "F1Score"]
