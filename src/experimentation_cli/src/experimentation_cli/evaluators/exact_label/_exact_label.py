# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Implementation of the ExactLabelMatch evaluator.

Separated from the package __init__ so that additional helpers or variants
can be added without cluttering the import surface.
"""
from __future__ import annotations

import asyncio
from typing import Any, Dict

try:  # pragma: no cover
    from azure.ai.evaluation._evaluators._common import EvaluatorBase  # type: ignore
except Exception as exc:  # noqa: BLE001
    raise ImportError(
        "azure-ai-evaluation package is required for ExactLabelMatch evaluator; "
        "install with 'pip install azure-ai-evaluation'"
    ) from exc


class ExactLabelMatch(EvaluatorBase):
    """Exact equality evaluator for structured outputs.

    Produces binary 'match' plus presence indicators for predicted & expected.
    This evaluator accepts custom inputs (predicted, expected) instead of
    standard Azure evaluation inputs (query, response, etc.).
    """

    id = "exact_label_match"

    def __call__(self, *, predicted: Any = None, expected: Any = None, **kwargs: Any) -> Dict[str, Any]:
        """Evaluate exact match between predicted and expected values.

        Args:
            predicted: The predicted/output value to evaluate.
            expected: The expected/ground truth value to compare against.
            **kwargs: Additional arguments (ignored for compatibility).

        Returns:
            Dict containing match score and presence indicators.
        """
        # Prepare inputs for _do_eval
        eval_input = {
            "predicted": predicted,
            "expected": expected,
        }

        # Call async _do_eval and run it synchronously
        return asyncio.run(self._do_eval(eval_input))

    async def _do_eval(self, eval_input: Dict[str, Any]) -> Dict[str, Any]:  # noqa: D401
        """Internal evaluation logic.

        Args:
            eval_input: Dict containing 'predicted' and 'expected' keys.

        Returns:
            Dict containing evaluation metrics with _score suffix for proper Foundry display.
        """
        predicted = eval_input.get("predicted")
        expected = eval_input.get("expected")

        # Use _score suffix for metrics to be properly recognized by Azure AI Foundry
        # The primary metric should be named "score" or end with "_score"
        return {
            "match_score": int(predicted == expected),  # Primary metric
            "predicted_present_score": int(predicted is not None),
            "expected_present_score": int(expected is not None),
        }


__all__ = ["ExactLabelMatch"]
