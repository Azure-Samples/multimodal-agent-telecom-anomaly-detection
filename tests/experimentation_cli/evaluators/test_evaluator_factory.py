# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Tests for evaluator factory dynamic loading and tagging support."""

from __future__ import annotations

from experimentation_cli.evaluators import load_evaluators
try:  # pragma: no cover
    from azure.ai.evaluation._evaluators._common import EvaluatorBase  # type: ignore
except Exception as exc:  # noqa: BLE001
    raise ImportError(
        "azure-ai-evaluation package is required for evaluator tests; install with 'pip install azure-ai-evaluation'"
    ) from exc
from experimentation_cli.models import EvaluatorConfig
import types


class _SimpleEval(EvaluatorBase):
    def __init__(self):
        """Initialize with singleton input signatures."""
        super().__init__()
        # Declare that this evaluator can accept response and ground_truth (or query) as inputs
        self._singleton_inputs = [["response", "ground_truth"], ["response", "query"]]

    async def _do_eval(self, eval_input):  # type: ignore[override]
        """Async eval implementation required by EvaluatorBase."""
        response = eval_input.get("response", "")
        ground_truth = eval_input.get("ground_truth", "")
        # Fallback to query if ground_truth is empty (common for conversation-based calls)
        if not ground_truth:
            ground_truth = eval_input.get("query", "")
        return {"ok": True, "len_response": len(response), "len_ground_truth": len(ground_truth)}


def test_load_evaluators_preserves_class_name(monkeypatch):
    # Create a fake module
    mod = types.ModuleType("fake_mod")
    mod.Simple = _SimpleEval
    monkeypatch.setitem(globals(), "fake_mod", mod)
    import sys
    sys.modules["fake_mod"] = mod
    cfg = [EvaluatorConfig(name="simple", module="fake_mod", **{"class": "Simple"}, parameters={})]
    evaluators = load_evaluators(cfg)
    assert len(evaluators) == 1
    wrapper = evaluators[0]
    orig = getattr(wrapper, "__original_class_name__")
    assert orig in {"_SimpleEval", "Simple"}
    conversation = [
        {"role": "user", "content": "bar"},
        {"role": "assistant", "content": "foo"},
    ]
    result = wrapper(conversation=conversation)
    assert result["ok"] is True
    assert result["len_response"] == 3
    assert result["len_ground_truth"] == 3


def test_load_evaluators_missing_class():
    cfg = [EvaluatorConfig(name="bad", module="math", **{"class": "DoesNotExist"}, parameters={})]
    try:
        load_evaluators(cfg)
    except ImportError as exc:
        assert "Evaluator class" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("Expected ImportError for missing evaluator class")
