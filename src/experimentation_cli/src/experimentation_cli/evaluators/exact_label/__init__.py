# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Exact label match evaluator package.

Exports `ExactLabelMatch` implemented in `_exact_label.py`.
"""

from ._exact_label import ExactLabelMatch  # noqa: F401

__all__ = ["ExactLabelMatch"]
