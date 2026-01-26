# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Sample execution module for the sample classification experiment.

Provides a trivial `classify` function that maps input text to a label.
This is purely illustrative.
"""
from __future__ import annotations

from typing import Any, Dict

KEYWORD_MAP = {
    "hello": "greeting",
    "hi": "greeting",
}


def classify(payload: Dict[str, Any] | None) -> Dict[str, Any]:
    """Classify text payload into a simple label.

    Args:
        payload: Input dictionary expected to contain a 'text' key.

    Returns:
        A dict with a single key 'label'.
    """
    input_payload = payload.get("input", {})
    if not input_payload or "text" not in input_payload:
        return {"label": "unknown"}
    text = str(input_payload["text"]).lower()
    for k, label in KEYWORD_MAP.items():
        if k in text:
            return {"label": label}
    return {"label": "other"}
