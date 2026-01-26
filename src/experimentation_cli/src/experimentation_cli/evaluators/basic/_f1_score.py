# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Implementation of the F1-score evaluator.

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
        "azure-ai-evaluation package is required for F1Score evaluator; "
        "install with 'pip install azure-ai-evaluation'"
    ) from exc


class F1Score(EvaluatorBase):
    """F1-score evaluator for binary, multi-class, and multi-label classification.

    F1-score = 2 * (Precision * Recall) / (Precision + Recall)
    F1-score is the harmonic mean of precision and recall, balancing both metrics.

    Supports:
        - Binary classification: Single values (0/1, True/False, or class labels)
        - Multi-class classification: Single class per sample
        - Multi-label classification: Multiple classes per sample (lists/arrays)

    For multi-class/multi-label, computes:
        - Macro-average: Unweighted mean of per-class F1-scores
        - Micro-average: Global F1-score across all classes
        - Per-class F1-scores (optional)
    """

    id = "f1_score"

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
        """Calculate F1-score between predicted and expected values.

        Args:
            predicted: The predicted/output value(s) to evaluate.
                Can be: scalar, list, array, or nested lists for multi-label.
            expected: The expected/ground truth value(s) to compare against.
                Must match the structure of predicted.
            average: Averaging strategy. Options:
                - 'binary': Binary classification (default)
                - 'micro': Calculate globally across all classes
                - 'macro': Unweighted mean of per-class F1-scores
                - 'weighted': Weighted mean by support (number of true instances per class)
                - None: Return per-class F1-scores only
            labels: List of class labels to include. If None, inferred from data.
            threshold: Optional threshold for converting probabilities to class labels.
            **kwargs: Additional arguments (ignored for compatibility).

        Returns:
            Dict containing F1-score metrics based on averaging strategy.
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
            Dict containing evaluation metrics with F1-scores.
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
            return self._calculate_binary_f1(predicted, expected)

        # Handle multi-class/multi-label classification
        return self._calculate_multiclass_f1(predicted, expected, str(average), labels)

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

    def _calculate_binary_f1(
        self,
        predicted: np.ndarray,
        expected: np.ndarray
    ) -> Dict[str, Any]:
        """Calculate F1-score for binary classification.

        Args:
            predicted: Predicted values.
            expected: Expected/ground truth values.

        Returns:
            Dict with f1_score and component metrics.
        """
        # Flatten arrays for binary classification
        predicted_flat = predicted.flatten()
        expected_flat = expected.flatten()

        # Convert to binary (assuming 1 as positive, 0 as negative)
        positive_class = max(np.unique(expected_flat))

        # Calculate true positives and false negatives
        positive_class = max(np.unique(expected_flat))

        # Calculate true positives and false negatives
        true_positives = np.sum((predicted_flat == positive_class) & (expected_flat == positive_class))
        false_negatives = np.sum((predicted_flat != positive_class) & (expected_flat == positive_class))
        false_positives = np.sum((predicted_flat == positive_class) & (expected_flat != positive_class))

        # Calculate precision and recall
        total_predicted_positives = true_positives + false_positives
        total_actual_positives = true_positives + false_negatives

        precision = true_positives / total_predicted_positives if total_predicted_positives > 0 else 0.0
        recall = true_positives / total_actual_positives if total_actual_positives > 0 else 0.0

        # Calculate F1-score as harmonic mean
        f1 = 2 * (precision * recall) / (precision + recall) if (precision + recall) > 0 else 0.0

        # Use _score suffix for metrics to be properly recognized by Azure AI Foundry
        return {
            "f1_score": float(f1),  # Primary metric
            "true_positives_score": int(true_positives),
            "false_positives_score": int(false_positives),
            "false_negatives_score": int(false_negatives),
        }

    def _calculate_multiclass_f1(
        self,
        predicted: np.ndarray,
        expected: np.ndarray,
        average: str,
        labels: Optional[List[Any]]
    ) -> Dict[str, Any]:
        """Calculate F1-score for multi-class or multi-label classification.

        Args:
            predicted: Predicted class labels or multi-label arrays.
            expected: Expected class labels or multi-label arrays.
            average: Averaging strategy ('micro', 'macro', 'weighted', or None).
            labels: List of class labels to include. If None, inferred from data.

        Returns:
            Dict with f1_score and optional per-class metrics.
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
        per_class_f1 = {}
        per_class_precision = {}
        per_class_recall = {}
        per_class_tp = {}
        per_class_fp = {}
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
            fp = np.sum((pred_label == 1) & (exp_label == 0))
            fn = np.sum((pred_label == 0) & (exp_label == 1))
            support = tp + fn

            # Calculate precision and recall for this class
            precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
            recall = tp / support if support > 0 else 0.0

            # Calculate F1-score for this class
            f1 = 2 * (precision * recall) / (precision + recall) if (precision + recall) > 0 else 0.0

            per_class_f1[str(label)] = float(f1)
            per_class_precision[str(label)] = float(precision)
            per_class_recall[str(label)] = float(recall)
            per_class_tp[str(label)] = int(tp)
            per_class_fp[str(label)] = int(fp)
            per_class_fn[str(label)] = int(fn)
            per_class_support[str(label)] = int(support)

        # Calculate averaged F1-score based on strategy
        result: Dict[str, Any] = {}

        if average == "micro":
            # Micro-average: calculate global precision and recall first, then F1
            total_tp = sum(per_class_tp.values())
            total_fp = sum(per_class_fp.values())
            total_fn = sum(per_class_fn.values())

            precision = total_tp / (total_tp + total_fp) if (total_tp + total_fp) > 0 else 0.0
            recall = total_tp / (total_tp + total_fn) if (total_tp + total_fn) > 0 else 0.0
            f1 = 2 * (precision * recall) / (precision + recall) if (precision + recall) > 0 else 0.0

            result["f1_score"] = float(f1)
            result["precision_score"] = float(precision)
            result["recall_score"] = float(recall)
            result["true_positives_score"] = int(total_tp)
            result["false_positives_score"] = int(total_fp)
            result["false_negatives_score"] = int(total_fn)

        elif average == "macro":
            # Macro-average: unweighted mean of per-class F1-scores
            f1 = np.mean(list(per_class_f1.values())) if per_class_f1 else 0.0
            precision = np.mean(list(per_class_precision.values())) if per_class_precision else 0.0
            recall = np.mean(list(per_class_recall.values())) if per_class_recall else 0.0

            result["f1_score"] = float(f1)
            result["precision_score"] = float(precision)
            result["recall_score"] = float(recall)

        elif average == "weighted":
            # Weighted average by support
            total_support = sum(per_class_support.values())
            if total_support > 0:
                weighted_f1 = sum(
                    per_class_f1[label] * per_class_support[label]
                    for label in per_class_f1
                ) / total_support
                weighted_precision = sum(
                    per_class_precision[label] * per_class_support[label]
                    for label in per_class_precision
                ) / total_support
                weighted_recall = sum(
                    per_class_recall[label] * per_class_support[label]
                    for label in per_class_recall
                ) / total_support
            else:
                weighted_f1 = 0.0
                weighted_precision = 0.0
                weighted_recall = 0.0

            result["f1_score"] = float(weighted_f1)
            result["precision_score"] = float(weighted_precision)
            result["recall_score"] = float(weighted_recall)

        elif average is None:
            # Return only per-class F1-scores
            result["f1_score"] = per_class_f1
            result["precision_score"] = per_class_precision
            result["recall_score"] = per_class_recall

        else:
            raise ValueError(
                f"Invalid average parameter: {average}. "
                "Must be one of: 'binary', 'micro', 'macro', 'weighted', or None."
            )

        # Always include per-class details
        result["per_class_f1"] = per_class_f1
        result["per_class_precision"] = per_class_precision
        result["per_class_recall"] = per_class_recall
        result["per_class_true_positives"] = per_class_tp
        result["per_class_false_positives"] = per_class_fp
        result["per_class_false_negatives"] = per_class_fn
        result["per_class_support"] = per_class_support

        return result


__all__ = ["F1Score"]
