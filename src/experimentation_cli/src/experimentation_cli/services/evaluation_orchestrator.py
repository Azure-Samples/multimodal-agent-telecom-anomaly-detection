# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Evaluation orchestrator integrating local datasets with Azure AI Evaluation.

This module provides a high-level `run_evaluation` function that:
    1. Accepts an `EvaluationDataSet` instance (already loaded via `DataManager`).
    2. Writes a temporary JSONL file representing rows with mapped columns.
    3. Invokes `azure.ai.evaluation.evaluate` with provided evaluator instances.
    4. Optionally links results to an Azure AI Foundry project (if supplied).
    5. Optionally persists the evaluation output bundle to a specified output path.

Column Mapping:
    The caller passes `column_mapping` where values may be either plain dataset row keys
    OR template expressions of the form `${data.<path>}`. The orchestrator resolves
    these expressions against the row dict (supporting dotted paths into nested dicts).

Example:
    from azure.ai.evaluation import GroundednessEvaluator
    from experimentation_cli.services.evaluation_orchestrator import run_evaluation

    result = run_evaluation(
        dataset=my_dataset,
        evaluators={"grounded": GroundednessEvaluator(),},
        evaluator_config={
            "grounded": {
                "column_mapping": {
                    "query": "${data.input.query}",
                    "context": "${data.input.context}",
                    "response": "${data.output.text}"
                }
            }
        },
    )
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Mapping
import json
import tempfile
from azure.ai.evaluation import evaluate

from experimentation_cli.models import EvaluationDataSet

__all__ = ["run_evaluation"]


def _resolve_path(row: Dict[str, Any], path: str) -> Any:
    """Resolve dotted path in row dict returning None if any segment missing."""
    parts = path.split(".")
    cur: Any = row
    for part in parts:
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def _evaluate_column_value(row: Dict[str, Any], expr: str) -> Any:
    """Interpret mapping expression; supports `${data.<path>}` templates or raw keys."""
    if expr.startswith("${") and expr.endswith("}"):
        inner = expr[2:-1]
        if inner.startswith("data."):
            return _resolve_path(row, inner[len("data."):])
    # Fallback treat as direct top-level key
    return row.get(expr)


def _dataset_rows_to_jsonl(dataset: EvaluationDataSet, column_mapping: Mapping[str, str]) -> Path:
    """Materialize a temp JSONL file with only mapped columns for each row."""
    tmp_dir = Path(tempfile.mkdtemp(prefix="eval_ds_"))
    jsonl_path = tmp_dir / "data.jsonl"
    with jsonl_path.open("w", encoding="utf-8") as f:
        for row in dataset.rows:
            source = row.model_dump()
            mapped: Dict[str, Any] = {}
            for target, expr in column_mapping.items():
                mapped[target] = _evaluate_column_value(source, expr)
            f.write(json.dumps(mapped, ensure_ascii=False) + "\n")
    return jsonl_path


def run_evaluation(
    *,
    dataset: EvaluationDataSet,
    evaluators: Mapping[str, Any],
    evaluator_config: Mapping[str, Dict[str, Any]] | None = None,
    azure_ai_project: Any | None = None,
    output_path: Path | str | None = None,
) -> Dict[str, Any]:
    """Execute evaluation using Azure AI Evaluation `evaluate` API.

    Args:
        dataset: Loaded evaluation dataset instance.
        evaluators: Mapping of evaluator name -> evaluator instance.
        evaluator_config: Optional per-evaluator config (e.g., column_mapping).
        azure_ai_project: Optional Azure AI Foundry project client or identifier.
        output_path: Optional path to write evaluation JSON bundle (metrics + rows).

    Returns:
        Dict containing evaluation summary plus row-level data per Azure API.
    """
    # Build superset mapping and transform evaluator_config to reference dataset columns with ${data.column} format.
    superset_mapping: Dict[str, str] = {}
    transformed_config: Dict[str, Dict[str, Any]] = {}
    if evaluator_config:
        for ev_name, cfg in evaluator_config.items():
            col_map = cfg.get("column_mapping", {})
            new_map: Dict[str, str] = {}
            for target, expr in col_map.items():
                # Record expression in superset mapping; key remains target
                if target not in superset_mapping:
                    superset_mapping[target] = expr
                # For evaluator_config passed to azure evaluate, reference the JSONL column using ${data.column} format.
                new_map[target] = f"${{data.{target}}}"
            # Copy other evaluator-specific settings except original column_mapping
            new_cfg = {k: v for k, v in cfg.items() if k != "column_mapping"}
            new_cfg["column_mapping"] = new_map
            transformed_config[ev_name] = new_cfg
    if not superset_mapping:
        raise ValueError("At least one evaluator must define column_mapping for automatic dataset projection")

    jsonl_path = _dataset_rows_to_jsonl(dataset, superset_mapping)

    # Invoke Azure evaluation API
    result = evaluate(
        data=str(jsonl_path),
        evaluators=evaluators,
        evaluator_config=transformed_config,
        azure_ai_project=azure_ai_project,
        output_path=str(output_path) if output_path else None,
    )

    # Guarantee a summary key for downstream code/tests.
    if isinstance(result, dict) and "summary" not in result:
        result["summary"] = {"status": "Unknown"}
    return result
