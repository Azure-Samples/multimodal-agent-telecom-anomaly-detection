# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Sample execution module for binary classification with recall evaluation.

Provides a simple binary classifier that uses a threshold to predict 0 or 1.
This is designed to test the recall evaluator.
"""
from __future__ import annotations

from typing import Any, Dict


def classify_basic(payload: Dict[str, Any] | None) -> Dict[str, Any]:
    """Binary classification based on threshold.

    Args:
        payload: Input dictionary expected to contain a 'value' key with a float.

    Returns:
        A dict with 'prediction' key containing 0 or 1.
    """
    input_payload = payload.get("input", {})
    if not input_payload or "value" not in input_payload:
        return {"prediction": 0}

    value = float(input_payload["value"])
    threshold = 0.3

    # Predict 1 if value >= threshold, else 0
    prediction = int(value / threshold)

    return {"prediction": prediction}
