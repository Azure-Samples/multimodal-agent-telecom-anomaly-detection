# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Evaluator factory (canonical location).

This supersedes the legacy module at
`experimentation_cli.services.evaluators.factory` which now acts as a thin
shim emitting a deprecation warning.

Responsibilities:
* Dynamically import evaluator classes from configuration
* Instantiate them with provided parameters
* Accept either subclasses of `EvaluatorBase` OR plain callables that
  follow the `(predicted, expected, row)` signature and return a metrics dict.
"""
from __future__ import annotations

import asyncio
import importlib
import inspect
import json
from typing import Any, Callable, List

from experimentation_cli.models import EvaluatorConfig

try:  # pragma: no cover
    from azure.ai.evaluation._evaluators._common import EvaluatorBase  # type: ignore
except Exception as exc:  # noqa: BLE001
    raise ImportError(
        "azure-ai-evaluation package is required for evaluator factory; install with 'pip install azure-ai-evaluation'"
    ) from exc

__all__ = ["load_evaluators"]


def _is_valid_evaluator(obj: Any) -> bool:
    """Return True if object is an acceptable evaluator instance."""
    return isinstance(obj, EvaluatorBase) or callable(obj)


def _get_nested_value(root: dict[str, Any], path: str) -> Any:
    parts = path.split(".")
    cur: Any = root.get(parts[0])
    for key in parts[1:]:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(key)
        if cur is None:
            return None
    return cur


def _apply_explicit_mapping(kwargs: dict[str, Any], mapping: dict[str, str] | None) -> None:
    if not mapping:
        return
    for src, dest in mapping.items():
        if dest in kwargs:
            continue
        if "." in src:
            val = _get_nested_value(kwargs, src)
            if val is not None:
                kwargs[dest] = val
        elif src in kwargs:
            kwargs[dest] = kwargs[src]


def _apply_legacy_fallback(kwargs: dict[str, Any], mapping: dict[str, str] | None) -> None:
    if mapping:
        return
    # Copy (do not remove) to preserve original keys for evaluators expecting 'predicted'/'expected'.
    if "predicted" in kwargs and "response" not in kwargs:
        kwargs["response"] = kwargs["predicted"]
    if "expected" in kwargs and "ground_truth" not in kwargs:
        kwargs["ground_truth"] = kwargs["expected"]


def _validate_mapped(kwargs: dict[str, Any], mapping: dict[str, str] | None) -> None:
    if not mapping:
        return
    # Only treat destination as required if the source path actually exists/resolves.
    missing: list[str] = []
    for src, dest in mapping.items():
        if dest in kwargs:
            continue
        exists = False
        if "." in src:
            val = _get_nested_value(kwargs, src)
            exists = val is not None
        else:
            exists = src in kwargs
        if exists and dest not in kwargs:
            missing.append(dest)
    if missing:  # pragma: no cover - defensive
        raise ValueError(
            "Data mapping incomplete; missing destination keys after mapping: " + ", ".join(missing)
        )


def _synthesize_response_ground_truth(kwargs: dict[str, Any], conv: list) -> None:
    """Synthesize response and ground_truth from conversation list if not present."""
    if "response" not in kwargs and conv:
        last = conv[-1].get("content")
        if last is not None:
            kwargs["response"] = last
    if "ground_truth" not in kwargs and conv:
        first = conv[0].get("content")
        if first is not None:
            kwargs["ground_truth"] = first


def _enrich_result_metrics(result: dict[str, Any], original_conv_list: list) -> None:
    """Enrich result with length metrics from original conversation."""
    try:
        last = original_conv_list[-1]["content"] if original_conv_list else ""
        first = original_conv_list[0]["content"] if original_conv_list else ""
        result.setdefault("len_response", len(last))
        result.setdefault("len_ground_truth", len(first))
    except Exception:  # pragma: no cover - defensive
        pass


def _process_conversation(evaluator: Any, kwargs: dict[str, Any], conv: Any) -> Any:
    """Process conversation list and convert to expected format."""
    original_conv_list = conv if isinstance(conv, list) else None

    if isinstance(conv, list):
        # Only synthesize for non-EvaluatorBase callables
        if not isinstance(evaluator, EvaluatorBase):
            _synthesize_response_ground_truth(kwargs, conv)
        # Wrap list into expected dict structure for Azure base
        kwargs["conversation"] = {"messages": conv}

    return original_conv_list


def _wrap_evaluator(evaluator: Any, mapping: dict[str, str] | None = None) -> Callable[..., dict[str, Any]]:
    """Wrap any evaluator (EvaluatorBase or plain callable) to apply mapping & normalize conversation."""

    def _wrapper(**kwargs):
        _apply_explicit_mapping(kwargs, mapping)
        _validate_mapped(kwargs, mapping)
        _apply_legacy_fallback(kwargs, mapping)

        conv = kwargs.get("conversation")
        original_conv_list = _process_conversation(evaluator, kwargs, conv)

        # Convert response/agent_result to string for evaluator if needed
        for key in ["response", "agent_result"]:
            if key in kwargs:
                original_value = kwargs[key]
                # Convert to string if not already
                if isinstance(original_value, dict):
                    kwargs[key] = json.dumps(original_value)
                elif isinstance(original_value, bytes):
                    kwargs[key] = original_value.decode("utf-8")
                elif not isinstance(original_value, str):
                    kwargs[key] = str(original_value)

        result = evaluator(**kwargs)

        # Post-process to enrich metrics for EvaluatorBase with conversation
        should_enrich = (
            original_conv_list
            and isinstance(evaluator, EvaluatorBase)
            and isinstance(result, dict)
            and result.get("len_response", 0) in (0, None)
        )
        if should_enrich:
            _enrich_result_metrics(result, original_conv_list)

        if inspect.iscoroutine(result):  # pragma: no cover
            return asyncio.run(result)
        return result

    _wrapper.__original_class_name__ = evaluator.__class__.__name__  # type: ignore[attr-defined]
    return _wrapper


def load_evaluators(configs: List[EvaluatorConfig]) -> List[Callable[..., dict[str, Any]]]:
    """Instantiate evaluator classes from configuration list.

    Args:
        configs: List of evaluator config entries.

    Returns:
        List of callable evaluator instances.
    """
    evaluators: List[Callable[..., dict[str, Any]]] = []
    for cfg in configs:
        module = importlib.import_module(cfg.module)
        try:
            cls = getattr(module, cfg.class_name)
        except AttributeError as exc:  # pragma: no cover - defensive
            raise ImportError(
                f"Evaluator class '{cfg.class_name}' not found in module '{cfg.module}'"
            ) from exc
        inst = cls(**cfg.parameters)  # type: ignore[arg-type]
        if not _is_valid_evaluator(inst):  # pragma: no cover - defensive
            raise TypeError(f"Evaluator '{cfg.name}' is not a valid evaluator (callable or EvaluatorBase)")
        evaluators.append(_wrap_evaluator(inst, getattr(cfg, "data_mapping", None)))
    return evaluators
