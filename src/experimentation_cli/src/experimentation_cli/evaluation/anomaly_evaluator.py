# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Evaluator for antenna anomaly detection agent results.

This module evaluates agent outputs that contain free-text narratives with embedded
JSON evidence blocks. It performs deterministic validation and groundedness checks.
"""

import asyncio
import json
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

try:
    from azure.ai.evaluation._evaluators._common import EvaluatorBase
except Exception as exc:
    raise ImportError(
        "azure-ai-evaluation package is required for AnomalyEvaluator; "
        "install with 'pip install azure-ai-evaluation'"
    ) from exc

from experimentation_cli.models.data_models import AgentInteraction


@dataclass
class EvidenceBlock:
    """Parsed evidence block from agent response."""

    findings: List[Dict[str, Any]]
    evidence_catalog: Dict[str, Any]
    planned_antenna_count: Optional[int] = None
    actual_antenna_count: Optional[int] = None
    gap_count: Optional[int] = None
    severity: Optional[str] = None
    raw_json: Optional[str] = None


@dataclass
class EvaluationMetrics:
    """Evaluation metrics for agent response."""

    # Anomaly detection metrics (primary evaluation)
    anomaly_detection_accuracy: Optional[float] = None  # 1.0 if agent correctly identified anomaly, 0.0 otherwise
    expected_anomaly: Optional[bool] = None  # True if planned != actual count
    predicted_anomaly: Optional[bool] = None  # Value from agent's anomaly_detected field

    # Ground truth metrics (require labels)
    planned_count_accuracy: Optional[float] = None
    actual_count_accuracy: Optional[float] = None
    severity_accuracy: Optional[float] = None

    # Groundedness metrics (intrinsic)
    gap_precision: Optional[float] = None
    citation_coverage: float = 0.0
    evidence_completeness: float = 0.0

    # Parsing metrics
    json_parse_success: bool = False
    json_extraction_success: bool = False
    required_fields_present: bool = False

    # Detailed findings
    missing_required_fields: List[str] = None
    uncited_evidence_ids: List[str] = None
    invalid_citations: List[str] = None
    parsing_errors: List[str] = None

    def __post_init__(self):
        """Initialize mutable default fields."""
        if self.missing_required_fields is None:
            self.missing_required_fields = []
        if self.uncited_evidence_ids is None:
            self.uncited_evidence_ids = []
        if self.invalid_citations is None:
            self.invalid_citations = []
        if self.parsing_errors is None:
            self.parsing_errors = []


class AnomalyEvaluator(EvaluatorBase):
    """Evaluator for antenna anomaly detection agent results.

    Supports free-text string results with embedded JSON blocks using delimiters:
    - EVIDENCE_JSON_BEGIN / EVIDENCE_JSON_END
    - Explicit variable markers like PLANNED_ANTENNA_COUNT=N

    Inherits from EvaluatorBase for compatibility with Azure AI evaluation framework.
    """

    id = "anomaly_evaluator"

    # JSON block delimiters
    JSON_BEGIN_MARKERS = [
        "EVIDENCE_JSON_BEGIN",
        "```json",
        "```JSON",
        "{",
    ]
    JSON_END_MARKERS = [
        "EVIDENCE_JSON_END",
        "```",
        "}",
    ]

    # Required fields in evidence JSON
    REQUIRED_FIELDS = ["findings", "evidence_catalog"]

    def __init__(
        self,
        ground_truth: Optional[Dict[str, Any]] = None,
        strict_mode: bool = True
    ):
        """Initialize evaluator.

        Args:
            ground_truth: Optional ground truth data for accuracy metrics.
                NOTE: This parameter is kept for backward compatibility but is IGNORED.
                Ground truth is now extracted per-row from data_input in __call__()
                to avoid state pollution when Azure AI reuses evaluator instances.
            strict_mode: If True, fail evaluation on missing required fields.
        """
        # NOTE: We do NOT store ground_truth as instance state to prevent
        # state pollution when Azure AI reuses evaluator instances for multiple rows.
        if ground_truth:
            import warnings
            warnings.warn(
                "ground_truth in __init__ is deprecated. Use data_input in __call__().",
                DeprecationWarning,
                stacklevel=2
            )
        self.strict_mode = strict_mode

    def __call__(
        self,
        *,
        agent_result: Optional[str] = None,
        response: Optional[str] = None,
        predicted: Optional[str] = None,
        data_input: Optional[Any] = None,
        **kwargs: Any
    ) -> Dict[str, Any]:
        """Evaluate agent result (Azure AI evaluation framework compatible).

        Args:
            agent_result: String or bytes result from agent (free text or JSON string).
            response: Alternative parameter name for agent_result (for compatibility).
            predicted: Alternative parameter name for agent_result (Azure AI column mapping).
            data_input: Dict or JSON string containing ground truth fields.
            **kwargs: Additional arguments passed to evaluation.

        Returns:
            Dict containing evaluation metrics including anomaly_detection_accuracy.
        """
        # Try to get data_input from kwargs if not passed directly
        if data_input is None and "data_input" in kwargs:
            data_input = kwargs.pop("data_input")

        # Accept agent_result, response, or predicted parameter
        result_input = agent_result or response or predicted

        if result_input is None:
            raise ValueError("agent_result, response, or predicted must be provided")

        # Handle dict input
        if isinstance(result_input, dict):
            result_input = result_input.get("result", json.dumps(result_input))

        # Extract anomaly_detected from the response (handles dict, JSON string, or raw value)
        predicted_anomaly = self._extract_anomaly_detected(result_input)

        # Convert bytes to string if needed for text processing
        if isinstance(result_input, bytes):
            result_input = result_input.decode("utf-8")
        elif isinstance(result_input, dict):
            # If it's a dict (AnomalyResponse), extract the result field for text analysis
            result_input = result_input.get("result", str(result_input))
        elif not isinstance(result_input, str):
            result_input = str(result_input)

        # Extract ground truth from data_input for THIS ROW ONLY
        # CRITICAL: Use local variable to avoid state pollution
        current_ground_truth = {}
        data_input_debug = {
            "received_type": type(data_input).__name__,
            "is_none": data_input is None,
        }

        planned_count = 0
        actual_count = 0

        if data_input:
            if isinstance(data_input, str):
                data_input_debug["parse_mode"] = "json_string"
                try:
                    parsed_input = json.loads(data_input)
                    data_input_debug["parse_success"] = True
                except json.JSONDecodeError as e:
                    parsed_input = {}
                    data_input_debug["parse_success"] = False
                    data_input_debug["parse_error"] = str(e)
            else:
                data_input_debug["parse_mode"] = "dict_direct"
                parsed_input = data_input if isinstance(data_input, dict) else {}

            if parsed_input:
                data_input_debug["has_final_antenna_count"] = "final_antenna_count" in parsed_input
                data_input_debug["has_drone_antenna_count"] = "drone_antenna_count" in parsed_input
                data_input_debug["final_antenna_count_value"] = parsed_input.get("final_antenna_count")
                data_input_debug["drone_antenna_count_value"] = parsed_input.get("drone_antenna_count")

                planned_count = int(float(parsed_input.get("final_antenna_count", 0)))
                actual_count = int(float(parsed_input.get("drone_antenna_count", 0)))
                current_ground_truth = {
                    "planned_antenna_count": planned_count,
                    "actual_antenna_count": actual_count,
                }

        # Calculate expected anomaly: anomaly exists if planned != actual
        expected_anomaly = planned_count != actual_count

        # Calculate anomaly detection accuracy
        anomaly_detection_accuracy = None
        if predicted_anomaly is not None:
            anomaly_detection_accuracy = 1.0 if predicted_anomaly == expected_anomaly else 0.0

        # Remove ground_truth from kwargs if present (to prevent it from overwriting our current_ground_truth)
        # This can happen when Azure AI passes an empty ground_truth via column mapping
        kwargs.pop("ground_truth", None)

        # Prepare inputs for _do_eval - pass ground_truth and debug info explicitly
        eval_input = {
            "agent_result": result_input,
            "ground_truth": current_ground_truth,
            "data_input_debug": data_input_debug,
            "predicted_anomaly": predicted_anomaly,
            "expected_anomaly": expected_anomaly,
            "anomaly_detection_accuracy": anomaly_detection_accuracy,
            **kwargs
        }

        # Call _do_eval via asyncio
        metrics = asyncio.run(self._do_eval(eval_input))
        return metrics

    def _extract_anomaly_detected(self, result: Any) -> Optional[bool]:
        """Extract anomaly_detected boolean from agent response.

        Args:
            result: Agent response - can be dict, JSON string, or other format.

        Returns:
            Boolean value of anomaly_detected, or None if not found.
        """
        # If it's already a dict with anomaly_detected
        if isinstance(result, dict):
            if "anomaly_detected" in result:
                return bool(result["anomaly_detected"])
            return None

        # If it's bytes, decode first
        if isinstance(result, bytes):
            result = result.decode("utf-8")

        # If it's a string, try to parse as JSON
        if isinstance(result, str):
            # Try to parse the entire string as JSON
            try:
                parsed = json.loads(result)
                if isinstance(parsed, dict) and "anomaly_detected" in parsed:
                    return bool(parsed["anomaly_detected"])
            except (json.JSONDecodeError, TypeError):
                pass

            # Try to find anomaly_detected in the text using regex
            # Matches patterns like: "anomaly_detected": true, "anomaly_detected":false
            pattern = r'"anomaly_detected"\s*:\s*(true|false)'
            match = re.search(pattern, result, re.IGNORECASE)
            if match:
                return match.group(1).lower() == "true"

        return None

    async def _do_eval(self, eval_input: Dict[str, Any]) -> Dict[str, Any]:
        """Internal async evaluation logic.

        Args:
            eval_input: Dict containing 'agent_result', 'ground_truth', and other parameters.

        Returns:
            Dict containing evaluation metrics with parsed and expected values.
        """
        agent_result = eval_input.get("agent_result", "")
        # Get ground_truth from eval_input (passed explicitly to avoid state pollution)
        ground_truth = eval_input.get("ground_truth", {})
        # Get debug info
        data_input_debug = eval_input.get("data_input_debug", {})

        metrics, evidence_block = self.evaluate(agent_result, ground_truth=ground_truth, interaction=None)

        # Build result with accuracy metrics and parsed/expected values
        result = {
            "planned_count_accuracy": metrics.planned_count_accuracy,
            "actual_count_accuracy": metrics.actual_count_accuracy,
            "severity_accuracy": metrics.severity_accuracy,
        }

        # Add anomaly detection metrics from eval_input
        result["anomaly_detection_accuracy"] = eval_input.get("anomaly_detection_accuracy")
        result["expected_anomaly"] = eval_input.get("expected_anomaly")
        result["predicted_anomaly"] = eval_input.get("predicted_anomaly")

        # Add parsed values (what was extracted from agent response)
        if evidence_block:
            result["parsed_planned_count"] = evidence_block.planned_antenna_count
            result["parsed_actual_count"] = evidence_block.actual_antenna_count

        # ALWAYS add expected values (ground truth) - even if None/0 for debugging
        # Fallback to parsed data_input debug values if ground_truth is missing
        def _coerce_to_int(value: Any) -> Optional[int]:
            try:
                return int(float(value))
            except (TypeError, ValueError):
                return None

        expected_planned = ground_truth.get("planned_antenna_count") if ground_truth else None
        expected_actual = ground_truth.get("actual_antenna_count") if ground_truth else None

        if expected_planned is None:
            expected_planned = _coerce_to_int(data_input_debug.get("final_antenna_count_value"))

        if expected_actual is None:
            expected_actual = _coerce_to_int(data_input_debug.get("drone_antenna_count_value"))

        result["expected_planned_count"] = expected_planned
        result["expected_actual_count"] = expected_actual

        # Add parsing errors if any
        if metrics.parsing_errors:
            result["parsing_errors"] = metrics.parsing_errors

        return result

    def evaluate(
        self,
        agent_result: str,
        ground_truth: Optional[Dict[str, Any]] = None,
        interaction: Optional[AgentInteraction] = None
    ) -> Tuple[EvaluationMetrics, Optional[EvidenceBlock]]:
        """Evaluate agent result string.

        Args:
            agent_result: String result from agent (free text or JSON string).
            ground_truth: Ground truth data for accuracy metrics (passed per-row).
            interaction: Optional AgentInteraction object for additional context.

        Returns:
            Tuple of (EvaluationMetrics, EvidenceBlock or None).
        """
        # Ensure agent_result is a string
        if isinstance(agent_result, bytes):
            agent_result = agent_result.decode("utf-8")
        elif not isinstance(agent_result, str):
            agent_result = str(agent_result)

        metrics = EvaluationMetrics()

        # Step 1: Extract JSON block or parse if entire input is JSON
        evidence_block, extraction_errors = self._extract_evidence_block(agent_result)
        metrics.parsing_errors.extend(extraction_errors)
        metrics.json_extraction_success = evidence_block is not None

        if not evidence_block:
            if self.strict_mode:
                metrics.parsing_errors.append("Failed to extract evidence JSON block")
            return metrics, None

        metrics.json_parse_success = True

        # Step 2: Validate required fields
        missing_fields = self._validate_required_fields(evidence_block)
        metrics.missing_required_fields = missing_fields
        metrics.required_fields_present = len(missing_fields) == 0

        if not metrics.required_fields_present and self.strict_mode:
            return metrics, evidence_block

        # Step 3: Compute groundedness metrics
        self._compute_groundedness_metrics(evidence_block, metrics)

        # Step 4: Compute accuracy metrics (if ground truth available)
        if ground_truth:
            self._compute_accuracy_metrics(evidence_block, metrics, ground_truth)

        return metrics, evidence_block

    def _extract_evidence_block(
        self,
        result_text: str
    ) -> Tuple[Optional[EvidenceBlock], List[str]]:
        """Extract antenna counts from result text.

        Looks for patterns: PLANNED_ANTENNA_COUNT=N and ACTUAL_ANTENNA_COUNT=N

        Args:
            result_text: Agent result string.

        Returns:
            Tuple of (EvidenceBlock or None, list of error messages).
        """
        errors = []

        # Extract the two variables we care about
        planned_count = self._extract_variable(result_text, "PLANNED_ANTENNA_COUNT")
        actual_count = self._extract_variable(result_text, "ACTUAL_ANTENNA_COUNT")

        if planned_count is None:
            errors.append("PLANNED_ANTENNA_COUNT not found")

        if actual_count is None:
            errors.append("ACTUAL_ANTENNA_COUNT not found")

        if planned_count is None and actual_count is None:
            return None, errors

        # Build minimal evidence block with just the counts
        evidence_block = EvidenceBlock(
            findings=[],  # Not needed for count comparison
            evidence_catalog={},  # Not needed for count comparison
            planned_antenna_count=planned_count,
            actual_antenna_count=actual_count,
            gap_count=None,
            severity=None,
            raw_json=None
        )

        return evidence_block, errors

    def _extract_with_delimiters(
        self,
        text: str,
        begin_marker: str,
        end_marker: str
    ) -> Optional[str]:
        """Extract text between delimiters.

        Args:
            text: Source text.
            begin_marker: Start delimiter.
            end_marker: End delimiter.

        Returns:
            Extracted text or None.
        """
        pattern = re.escape(begin_marker) + r"\s*(.*?)\s*" + re.escape(end_marker)
        match = re.search(pattern, text, re.DOTALL | re.IGNORECASE)
        return match.group(1).strip() if match else None

    def _extract_first_json_object(self, text: str) -> Optional[str]:
        """Extract first valid JSON object from text.

        Args:
            text: Source text.

        Returns:
            JSON string or None.
        """
        # Find potential JSON object start
        for i, char in enumerate(text):
            if char == '{':
                # Try to parse from this position
                depth = 0
                for j in range(i, len(text)):
                    if text[j] == '{':
                        depth += 1
                    elif text[j] == '}':
                        depth -= 1
                        if depth == 0:
                            candidate = text[i:j + 1]
                            try:
                                json.loads(candidate)
                                return candidate
                            except json.JSONDecodeError:
                                continue
        return None

    def _extract_variable(self, text: str, var_name: str) -> Optional[int]:
        """Extract integer variable from text.

        Looks for patterns like: VARIABLE_NAME=123 or VARIABLE_NAME: 123

        Args:
            text: Source text.
            var_name: Variable name to search for.

        Returns:
            Integer value or None.
        """
        pattern = re.escape(var_name) + r"\s*[=:]\s*(\d+)"
        match = re.search(pattern, text, re.IGNORECASE)
        return int(match.group(1)) if match else None

    def _validate_required_fields(self, evidence_block: EvidenceBlock) -> List[str]:
        """Validate required fields are present.

        Args:
            evidence_block: Parsed evidence block.

        Returns:
            List of missing field names.
        """
        missing = []

        if evidence_block.planned_antenna_count is None:
            missing.append("planned_antenna_count")

        if evidence_block.actual_antenna_count is None:
            missing.append("actual_antenna_count")

        return missing

    def _compute_groundedness_metrics(
        self,
        evidence_block: EvidenceBlock,
        metrics: EvaluationMetrics
    ) -> None:
        """Compute groundedness metrics (intrinsic evaluation).

        Metrics:
        - citation_coverage: % of evidence catalog items cited in findings
        - evidence_completeness: % of findings with valid evidence citations
        - gap_precision: If gap_count provided, check against findings count

        Args:
            evidence_block: Parsed evidence block.
            metrics: Metrics object to update.
        """
        # Extract all evidence IDs from catalog
        catalog_ids = set(evidence_block.evidence_catalog.keys())

        # Extract all cited evidence IDs from findings
        cited_ids = set()
        findings_with_citations = 0

        for finding in evidence_block.findings:
            if "evidence_ids" in finding and finding["evidence_ids"]:
                findings_with_citations += 1
                cited_ids.update(finding["evidence_ids"])

        # Citation coverage: % of catalog used
        if catalog_ids:
            metrics.citation_coverage = len(cited_ids) / len(catalog_ids)
            metrics.uncited_evidence_ids = list(catalog_ids - cited_ids)
        else:
            metrics.citation_coverage = 0.0

        # Evidence completeness: % of findings with citations
        if evidence_block.findings:
            metrics.evidence_completeness = findings_with_citations / len(evidence_block.findings)
        else:
            metrics.evidence_completeness = 0.0

        # Check for invalid citations (cited but not in catalog)
        invalid = cited_ids - catalog_ids
        if invalid:
            metrics.invalid_citations = list(invalid)

        # Gap precision: check if gap_count matches findings count
        if evidence_block.gap_count is not None and evidence_block.findings:
            expected_gaps = len(evidence_block.findings)
            if evidence_block.gap_count == expected_gaps:
                metrics.gap_precision = 1.0
            else:
                # Compute ratio of correct to stated
                metrics.gap_precision = min(expected_gaps, evidence_block.gap_count) / max(
                    expected_gaps, evidence_block.gap_count
                )

    def _compute_accuracy_metrics(
        self,
        evidence_block: EvidenceBlock,
        metrics: EvaluationMetrics,
        ground_truth: Dict[str, Any]
    ) -> None:
        """Compute accuracy metrics against ground truth.

        All metrics use exact match (binary): 1.0 if exact match, 0.0 otherwise.

        Metrics:
        - planned_count_accuracy: 1.0 if exact match, 0.0 otherwise
        - actual_count_accuracy: 1.0 if exact match, 0.0 otherwise
        - severity_accuracy: 1.0 if exact match (case-insensitive), 0.0 otherwise

        Args:
            evidence_block: Parsed evidence block.
            metrics: Metrics object to update.
            ground_truth: Ground truth data for accuracy comparison (passed per-row).
        """
        # Planned count accuracy (exact match)
        if "planned_antenna_count" in ground_truth:
            gt_planned = ground_truth["planned_antenna_count"]
            pred_planned = evidence_block.planned_antenna_count

            if pred_planned is not None:
                metrics.planned_count_accuracy = 1.0 if gt_planned == pred_planned else 0.0

        # Actual count accuracy (exact match)
        if "actual_antenna_count" in ground_truth:
            gt_actual = ground_truth["actual_antenna_count"]
            pred_actual = evidence_block.actual_antenna_count

            if pred_actual is not None:
                metrics.actual_count_accuracy = 1.0 if gt_actual == pred_actual else 0.0

        # Severity accuracy (exact match, case-insensitive)
        if "severity" in ground_truth:
            gt_severity = ground_truth["severity"].lower()
            pred_severity = evidence_block.severity

            if pred_severity is not None:
                metrics.severity_accuracy = 1.0 if gt_severity == pred_severity.lower() else 0.0
