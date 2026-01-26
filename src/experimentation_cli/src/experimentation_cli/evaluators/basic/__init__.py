# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Basic classification evaluators package.

Exports `Recall`, `Precision`, and `F1Score` evaluators for binary, multi-class,
and multi-label classification tasks.
"""

from ._f1_score import F1Score  # noqa: F401
from ._precision import Precision  # noqa: F401
from ._recall import Recall  # noqa: F401

__all__ = ["Recall", "Precision", "F1Score"]
