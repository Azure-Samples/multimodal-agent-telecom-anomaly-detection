# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Implementation of the Recall evaluator.

Separated from the package __init__ so that additional helpers or variants
can be added without cluttering the import surface.
"""
from __future__ import annotations

import asyncio
from typing import Any, Dict, List, Optional

import numpy as np

try:
    from azure.ai.evaluation._evaluators._common import EvaluatorBase
except Exception as exc:
    raise ImportError(
        "azure-ai-evaluation package is required for Recall evaluator; "
        "install with 'pip install azure-ai-evaluation'"
    ) from exc


class Recall(EvaluatorBase):
    """Recall evaluator for binary, multi-class, and multi-label classification.

    Recall = True positives / (True positives + False negatives)
    Recall measures the proportion of actual positives that were correctly identified.

    Supports:
        - Binary classification: Single values (0/1, True/False, or class labels)
        - Multi-class classification: Single class per sample
        - Multi-label classification: Multiple classes per sample (lists/arrays)

    For multi-class/multi-label, computes:
        - Macro-average: Unweighted mean of per-class recalls
        - Micro-average: Global recall across all classes
        - Per-class recalls (optional)
    """

    id = "recall"

    def __call__(
        self,
        *,
        predicted: Any = None,
        expected: Any = None,
        average: str = "macro",
        labels: Optional[List[Any]] = None,
        threshold: Optional[float] = None,
        **kwargs: Any
    ) -> Dict[str, Any]:
        """Calculate recall between predicted and expected values.

        Args:
            predicted: The predicted/output value(s) to evaluate.
                Can be: scalar, list, array, or nested lists for multi-label.
            expected: The expected/ground truth value(s) to compare against.
                Must match the structure of predicted.
            average: Averaging strategy. Options:
                - 'binary': Binary classification (default)
                - 'micro': Calculate globally across all classes
                - 'macro': Unweighted mean of per-class recalls
                - 'weighted': Weighted mean by support (number of true instances per class)
                - None: Return per-class recalls only
            labels: List of class labels to include. If None, inferred from data.
            threshold: Optional threshold for converting probabilities to class labels.
            **kwargs: Additional arguments (ignored for compatibility).

        Returns:
            Dict containing recall metrics based on averaging strategy.
        """
        # Prepare inputs for _do_eval
        eval_input = {
            "predicted": predicted,
            "expected": expected,
            "average": average,
            "labels": labels,
            "threshold": threshold,
        }

        # Call _do_eval directly
        result = asyncio.run(self._do_eval(eval_input))
        return result

    async def _do_eval(self, eval_input: Dict[str, Any]) -> Dict[str, Any]:  # noqa: D401
        """Internal evaluation logic.

        Args:
            eval_input: Dict containing 'predicted', 'expected', 'average', and 'labels' keys.

        Returns:
            Dict containing evaluation metrics with recall scores.
        """
        predicted = eval_input.get("predicted")
        expected = eval_input.get("expected")
        average = eval_input.get("average")
        labels = eval_input.get("labels")
        threshold = eval_input.get("threshold")

        # Convert inputs to numpy arrays
        predicted = np.array(predicted)
        expected = np.array(expected)

        # Validate inputs
        if predicted.shape != expected.shape:
            raise ValueError(
                f"Predicted and expected must have the same shape. "
                f"Got predicted: {predicted.shape}, expected: {expected.shape}"
            )

        # Handle regression with threshold
        if threshold is not None:
            predicted = (predicted >= threshold).astype(int)
            expected = (expected >= threshold).astype(int)

        # Handle binary classification
        if average == "binary":
            return self._calculate_binary_recall(predicted, expected)

        # Handle multi-class/multi-label classification
        return self._calculate_multiclass_recall(predicted, expected, str(average), labels)

    def _extract_values(self, data: np.ndarray) -> list:
        """Extract values from array of dicts or return values as-is.

        Args:
            data: Array that may contain dicts or scalar values.

        Returns:
            List of extracted values.
        """
        values = []
        for item in data:
            if isinstance(item, dict):
                value = item.get('prediction', item.get('label', item))
            else:
                value = item
            values.append(value)
        return values

    def _calculate_binary_recall(
        self,
        predicted: np.ndarray,
        expected: np.ndarray
    ) -> Dict[str, Any]:
        """Calculate recall for binary classification.

        Args:
            predicted: Predicted values.
            expected: Expected/ground truth values.

        Returns:
            Dict with recall_score and component metrics.
        """
        # Flatten arrays for binary classification
        predicted_flat = predicted.flatten()
        expected_flat = expected.flatten()

        positive_class = max(np.unique(expected_flat))

        # Calculate true positives and false negatives
        true_positives = np.sum((predicted_flat == positive_class) & (expected_flat == positive_class))
        false_negatives = np.sum((predicted_flat != positive_class) & (expected_flat == positive_class))
        # Total actual positives
        total_positives = true_positives + false_negatives

        recall = true_positives / total_positives if total_positives > 0 else 0.0

        # Use _score suffix for metrics to be properly recognized by Azure AI Foundry
        return {
            "recall_score": float(recall),  # Primary metric
            "true_positives_score": int(true_positives),
            "false_negatives_score": int(false_negatives),
        }

    def _calculate_multiclass_recall(
        self,
        predicted: np.ndarray,
        expected: np.ndarray,
        average: str,
        labels: Optional[List[Any]]
    ) -> Dict[str, Any]:
        """Calculate recall for multi-class or multi-label classification.

        Args:
            predicted: Predicted class labels or multi-label arrays.
            expected: Expected class labels or multi-label arrays.
            average: Averaging strategy ('micro', 'macro', 'weighted', or None).
            labels: List of class labels to include. If None, inferred from data.

        Returns:
            Dict with recall_score and optional per-class metrics.
        """
        # Flatten to 1D for single-label multi-class
        if predicted.ndim == 1:
            predicted_flat = predicted
            expected_flat = expected
        else:
            # Multi-label: keep 2D shape (samples × classes)
            predicted_flat = np.atleast_1d(predicted)
            expected_flat = np.atleast_1d(expected)

        # Determine unique labels if not provided
        if labels is None:
            # Extract values from dicts if needed
            pred_values = self._extract_values(predicted_flat)
            exp_values = self._extract_values(expected_flat)

            # Get unique labels from extracted values
            all_values = pred_values + exp_values
            unique_labels = np.unique(all_values)
        else:
            unique_labels = np.array(labels)

        # Calculate per-class metrics
        per_class_recalls = {}
        per_class_tp = {}
        per_class_fn = {}
        per_class_support = {}

        for label in unique_labels:
            # Extract values from dicts for comparison
            pred_values = self._extract_values(predicted_flat)
            exp_values = self._extract_values(expected_flat)

            pred_array = np.array(pred_values)
            exp_array = np.array(exp_values)

            if predicted.ndim == 1:
                # Single-label multi-class
                pred_label = (pred_array == label).astype(int)
                exp_label = (exp_array == label).astype(int)
            else:
                # Multi-label: each column is a binary classification
                label_idx = int(label) if isinstance(label, (int, np.integer)) else label
                pred_label = pred_array[:, label_idx] if pred_array.ndim > 1 else pred_array
                exp_label = exp_array[:, label_idx] if exp_array.ndim > 1 else exp_array

            tp = np.sum((pred_label == 1) & (exp_label == 1))
            fn = np.sum((pred_label == 0) & (exp_label == 1))
            support = tp + fn

            recall = tp / support if support > 0 else 0.0

            per_class_recalls[str(label)] = float(recall)
            per_class_tp[str(label)] = int(tp)
            per_class_fn[str(label)] = int(fn)
            per_class_support[str(label)] = int(support)

        # Calculate averaged recall based on strategy
        result: Dict[str, Any] = {}

        if average == "micro":
            # Micro-average: global TP / (TP + FN)
            total_tp = sum(per_class_tp.values())
            total_fn = sum(per_class_fn.values())
            total_support = total_tp + total_fn
            recall = total_tp / total_support if total_support > 0 else 0.0
            result["recall_score"] = float(recall)
            result["true_positives_score"] = int(total_tp)
            result["false_negatives_score"] = int(total_fn)

        elif average == "macro":
            # Macro-average: unweighted mean of per-class recalls
            recall = np.mean(list(per_class_recalls.values())) if per_class_recalls else 0.0
            result["recall_score"] = float(recall)

        elif average == "weighted":
            # Weighted average by support
            total_support = sum(per_class_support.values())
            if total_support > 0:
                weighted_recall = sum(
                    per_class_recalls[label] * per_class_support[label]
                    for label in per_class_recalls
                ) / total_support
            else:
                weighted_recall = 0.0
            result["recall_score"] = float(weighted_recall)

        elif average is None:
            # Return only per-class recalls
            result["recall_score"] = per_class_recalls

        else:
            raise ValueError(
                f"Invalid average parameter: {average}. "
                "Must be one of: 'binary', 'micro', 'macro', 'weighted', or None."
            )

        # Always include per-class details
        result["per_class_recall"] = per_class_recalls
        result["per_class_true_positives"] = per_class_tp
        result["per_class_false_negatives"] = per_class_fn
        result["per_class_support"] = per_class_support

        return result


__all__ = ["Recall"]
