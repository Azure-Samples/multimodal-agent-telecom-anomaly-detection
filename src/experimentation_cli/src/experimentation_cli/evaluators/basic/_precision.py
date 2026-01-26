# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Implementation of the Precision evaluator.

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
        "azure-ai-evaluation package is required for Precision evaluator; "
        "install with 'pip install azure-ai-evaluation'"
    ) from exc


class Precision(EvaluatorBase):
    """Precision evaluator for binary, multi-class, and multi-label classification.

    Precision = True positives / (True positives + False positives)
    Precision measures the proportion of positive predictions that were correct.

    Supports:
        - Binary classification: Single values (0/1, True/False, or class labels)
        - Multi-class classification: Single class per sample
        - Multi-label classification: Multiple classes per sample (lists/arrays)

    For multi-class/multi-label, computes:
        - Macro-average: Unweighted mean of per-class precisions
        - Micro-average: Global precision across all classes
        - Per-class precisions (optional)
    """

    id = "precision"

    def __call__(
        self,
        *,
        predicted: Any = None,
        expected: Any = None,
        average: str = "binary",
        labels: Optional[List[Any]] = None,
        threshold: Optional[float] = None,
        **kwargs: Any
    ) -> Dict[str, Any]:
        """Calculate precision between predicted and expected values.

        Args:
            predicted: The predicted/output value(s) to evaluate.
                Can be: scalar, list, array, or nested lists for multi-label.
            expected: The expected/ground truth value(s) to compare against.
                Must match the structure of predicted.
            average: Averaging strategy. Options:
                - 'binary': Binary classification (default)
                - 'micro': Calculate globally across all classes
                - 'macro': Unweighted mean of per-class precisions
                - 'weighted': Weighted mean by support (number of predicted instances per class)
                - None: Return per-class precisions only
            labels: List of class labels to include. If None, inferred from data.
            threshold: Optional threshold for converting probabilities to class labels.
            **kwargs: Additional arguments (ignored for compatibility).

        Returns:
            Dict containing precision metrics based on averaging strategy.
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
            Dict containing evaluation metrics with precision scores.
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
            # return self._calculate_binary_precision(predicted, expected)
            return {
                "precision_score": 0.0,  # Primary metric
            }

        # Handle multi-class/multi-label classification
        return self._calculate_multiclass_precision(predicted, expected, str(average), labels)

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

    def _calculate_binary_precision(
        self,
        predicted: np.ndarray,
        expected: np.ndarray
    ) -> Dict[str, Any]:
        """Calculate precision for binary classification.

        Args:
            predicted: Predicted values.
            expected: Expected/ground truth values.

        Returns:
            Dict with precision_score and component metrics.
        """
        # Flatten arrays for binary classification
        predicted_flat = predicted.flatten()
        expected_flat = expected.flatten()

        positive_class = max(np.unique(expected_flat))

        # Calculate true positives and false positives
        true_positives = np.sum((predicted_flat == positive_class) & (expected_flat == positive_class))
        false_positives = np.sum((predicted_flat == positive_class) & (expected_flat != positive_class))
        # Total predicted positives
        total_predicted_positives = true_positives + false_positives

        precision = true_positives / total_predicted_positives if total_predicted_positives > 0 else 0.0

        # Use _score suffix for metrics to be properly recognized by Azure AI Foundry
        return {
            "precision_score": float(precision),  # Primary metric
            "true_positives_score": int(true_positives),
            "false_positives_score": int(false_positives),
        }

    def _calculate_multiclass_precision(
        self,
        predicted: np.ndarray,
        expected: np.ndarray,
        average: str,
        labels: Optional[List[Any]]
    ) -> Dict[str, Any]:
        """Calculate precision for multi-class or multi-label classification.

        Args:
            predicted: Predicted class labels or multi-label arrays.
            expected: Expected class labels or multi-label arrays.
            average: Averaging strategy ('micro', 'macro', 'weighted', or None).
            labels: List of class labels to include. If None, inferred from data.

        Returns:
            Dict with precision_score and optional per-class metrics.
        """
        # Flatten to 1D for single-label multi-class
        if predicted.ndim == 1:
            predicted_flat = predicted
            expected_flat = expected
        else:
            # Multi-label: keep 2D shape (samples × classes)
            predicted_flat = predicted
            expected_flat = expected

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
        per_class_precisions = {}
        per_class_tp = {}
        per_class_fp = {}
        per_class_predicted = {}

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
            fp = np.sum((pred_label == 1) & (exp_label == 0))
            predicted_count = tp + fp

            precision = tp / predicted_count if predicted_count > 0 else 0.0

            per_class_precisions[str(label)] = float(precision)
            per_class_tp[str(label)] = int(tp)
            per_class_fp[str(label)] = int(fp)
            per_class_predicted[str(label)] = int(predicted_count)

        # Calculate averaged precision based on strategy
        result: Dict[str, Any] = {}

        if average == "micro":
            # Micro-average: global TP / (TP + FP)
            total_tp = sum(per_class_tp.values())
            total_fp = sum(per_class_fp.values())
            total_predicted = total_tp + total_fp
            precision = total_tp / total_predicted if total_predicted > 0 else 0.0
            result["precision_score"] = float(precision)
            result["true_positives_score"] = int(total_tp)
            result["false_positives_score"] = int(total_fp)

        elif average == "macro":
            # Macro-average: unweighted mean of per-class precisions
            precision = np.mean(list(per_class_precisions.values())) if per_class_precisions else 0.0
            result["precision_score"] = float(precision)

        elif average == "weighted":
            # Weighted average by predicted count (support)
            total_predicted = sum(per_class_predicted.values())
            if total_predicted > 0:
                weighted_precision = sum(
                    per_class_precisions[label] * per_class_predicted[label]
                    for label in per_class_precisions
                ) / total_predicted
            else:
                weighted_precision = 0.0
            result["precision_score"] = float(weighted_precision)

        elif average is None:
            # Return only per-class precisions
            result["precision_score"] = per_class_precisions

        else:
            raise ValueError(
                f"Invalid average parameter: {average}. "
                "Must be one of: 'binary', 'micro', 'macro', 'weighted', or None."
            )

        # Always include per-class details
        result["per_class_precision"] = per_class_precisions
        result["per_class_true_positives"] = per_class_tp
        result["per_class_false_positives"] = per_class_fp
        result["per_class_predicted"] = per_class_predicted

        return result


__all__ = ["Precision"]
