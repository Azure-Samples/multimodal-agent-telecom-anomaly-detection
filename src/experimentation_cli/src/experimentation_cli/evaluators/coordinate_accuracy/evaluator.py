# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Coordinate accuracy evaluator for the experimentation CLI.

This evaluator measures the accuracy of extracted coordinates by comparing them
with ground truth values.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List

try:
    from azure.ai.evaluation._evaluators._common import EvaluatorBase
except Exception as exc:
    raise ImportError(
        "azure-ai-evaluation package is required for CoordinateAccuracyEvaluator; "
        "install with 'pip install azure-ai-evaluation'"
    ) from exc

logger = logging.getLogger(__name__)


class CoordinateAccuracyEvaluator(EvaluatorBase):
    """Evaluator for coordinate extraction accuracy.

    Compares extracted latitude/longitude with ground truth values and
    calculates distance differences.
    """

    id = "coordinate_accuracy"

    def __init__(self, tolerance_degrees: float = 0.01, latitude_field: str = "latitude_in_dd",
                 longitude_field: str = "longitude_in_dd"):
        """Initialize the evaluator.

        Args:
            tolerance_degrees: Maximum acceptable difference in degrees (default: 0.01)
            latitude_field: Name of ground truth latitude field (default: "latitude_in_dd")
            longitude_field: Name of ground truth longitude field (default: "longitude_in_dd")
        """
        super().__init__()
        self.tolerance_degrees = tolerance_degrees
        self.latitude_field = latitude_field
        self.longitude_field = longitude_field

    def __call__(
        self,
        *,
        predicted: Dict[str, Any] = None,
        expected: Dict[str, Any] = None,
        data_input: Dict[str, Any] = None,
        **kwargs: Any
    ) -> Dict[str, Any]:
        """Evaluate coordinate extraction accuracy.

        Args:
            predicted: Predicted/output data containing extracted coordinates (from row.data_output)
            expected: Expected/ground truth data (from row.expected_output, not used)
            data_input: Input data containing ground truth coordinates (from row.data_input)
            **kwargs: Additional arguments (ignored for compatibility)

        Returns:
            Dictionary containing evaluation metrics with _score suffix for Azure AI Foundry.
        """
        # Prepare inputs for _do_eval
        # Use predicted as data_output (this is row.data_output)
        # Use data_input for ground truth (this is row.data_input)
        eval_input = {
            "data_input": data_input,
            "data_output": predicted,  # LocalRunner passes row.data_output as 'predicted'
        }

        # Call async _do_eval and run it synchronously
        return asyncio.run(self._do_eval(eval_input))

    async def _do_eval(self, eval_input: Dict[str, Any]) -> Dict[str, Any]:  # noqa: D401
        """Internal evaluation logic.

        Args:
            eval_input: Dict containing 'data_input' and 'data_output' keys.

        Returns:
            Dict containing evaluation metrics with _score suffix for proper Foundry display.
        """
        data_input = eval_input.get("data_input", {})
        data_output = eval_input.get("data_output", {})

        # Get ground truth values
        gt_lat = data_input.get(self.latitude_field)
        gt_lon = data_input.get(self.longitude_field)

        # Get extracted values
        ext_lat = data_output.get("extracted_latitude")
        ext_lon = data_output.get("extracted_longitude")

        # Calculate differences
        lat_diff = None
        lon_diff = None
        within_tolerance = False
        distance_km = None

        if ext_lat is not None and gt_lat is not None:
            lat_diff = abs(ext_lat - gt_lat)

        if ext_lon is not None and gt_lon is not None:
            lon_diff = abs(ext_lon - gt_lon)

        # Check if both are within tolerance
        if lat_diff is not None and lon_diff is not None:
            within_tolerance = (
                lat_diff < self.tolerance_degrees
                and lon_diff < self.tolerance_degrees
            )

            # Calculate approximate distance in km
            # Simple approximation: 1 degree ≈ 111 km at equator
            distance_km = ((lat_diff**2 + lon_diff**2) ** 0.5 * 111)

        # Use _score suffix for metrics to be properly recognized by Azure AI Foundry
        return {
            "latitude_extracted_score": int(ext_lat is not None),
            "longitude_extracted_score": int(ext_lon is not None),
            "latitude_difference_score": lat_diff if lat_diff is not None else -1.0,
            "longitude_difference_score": lon_diff if lon_diff is not None else -1.0,
            "within_tolerance_score": int(within_tolerance),
            "distance_km_score": distance_km if distance_km is not None else -1.0,
        }

    def aggregate(self, evaluations: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Aggregate evaluation results across all rows.

        Args:
            evaluations: List of individual evaluation results

        Returns:
            Dictionary containing aggregate metrics:
                - total_rows: Total number of rows evaluated
                - latitude_extracted_count: Number of rows with extracted latitude
                - longitude_extracted_count: Number of rows with extracted longitude
                - both_extracted_count: Number of rows with both coordinates
                - within_tolerance_count: Number of rows within tolerance
                - accuracy_percentage: Percentage of rows within tolerance
                - average_latitude_difference: Average latitude difference
                - average_longitude_difference: Average longitude difference
                - average_distance_km: Average distance in kilometers
        """
        total_rows = len(evaluations)
        lat_extracted = sum(1 for e in evaluations if e.get("latitude_extracted_score", 0) == 1)
        lon_extracted = sum(1 for e in evaluations if e.get("longitude_extracted_score", 0) == 1)
        both_extracted = sum(
            1
            for e in evaluations
            if e.get("latitude_extracted_score", 0) == 1 and e.get("longitude_extracted_score", 0) == 1
        )
        within_tolerance = sum(1 for e in evaluations if e.get("within_tolerance_score", 0) == 1)

        # Calculate averages (only for rows where values exist and are not -1)
        lat_diffs = [
            e["latitude_difference_score"]
            for e in evaluations
            if e.get("latitude_difference_score") is not None and e.get("latitude_difference_score", -1) >= 0
        ]
        lon_diffs = [
            e["longitude_difference_score"]
            for e in evaluations
            if e.get("longitude_difference_score") is not None and e.get("longitude_difference_score", -1) >= 0
        ]
        distances = [
            e["distance_km_score"]
            for e in evaluations
            if e.get("distance_km_score") is not None and e.get("distance_km_score", -1) >= 0
        ]

        avg_lat_diff = sum(lat_diffs) / len(lat_diffs) if lat_diffs else None
        avg_lon_diff = sum(lon_diffs) / len(lon_diffs) if lon_diffs else None
        avg_distance = sum(distances) / len(distances) if distances else None

        accuracy_pct = (within_tolerance / total_rows * 100) if total_rows > 0 else 0

        return {
            "total_rows": total_rows,
            "latitude_extracted_count": lat_extracted,
            "longitude_extracted_count": lon_extracted,
            "both_extracted_count": both_extracted,
            "within_tolerance_count": within_tolerance,
            "accuracy_percentage": accuracy_pct,
            "average_latitude_difference": avg_lat_diff,
            "average_longitude_difference": avg_lon_diff,
            "average_distance_km": avg_distance
        }
