# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Tests for dot-notation data_mapping in evaluator factory."""
from experimentation_cli.evaluators.factory import load_evaluators
from experimentation_cli.models import EvaluatorConfig


class DummyEvaluator:
    """Simple callable evaluator used for mapping tests.

    EvaluatorBase instances are wrapped; plain callables are not. To test mapping we
    simulate an EvaluatorBase-like call signature: response + ground_truth keys expected.
    """

    def __call__(self, response=None, ground_truth=None, **_: dict):  # noqa: D401, ANN001
        return {
            "received_response": response,
            "received_ground_truth": ground_truth,
        }


def test_dot_notation_mapping_simple():
    """Dot notation source should extract nested value into destination key."""
    cfg = EvaluatorConfig(
        name="dummy",
        module="tests.experimentation_cli.test_dot_mapping",  # self module reference
        class_name="DummyEvaluator",
        parameters={},
        data_mapping={"prediction.text": "response", "labels.true": "ground_truth"},
    )
    evaluators = load_evaluators([cfg])
    assert len(evaluators) == 1
    ev = evaluators[0]
    nested_input = {
        "prediction": {"text": "hello world"},
        "labels": {"true": "hello world"},
    }
    metrics = ev(**nested_input)
    assert metrics["received_response"] == "hello world"
    assert metrics["received_ground_truth"] == "hello world"


def test_dot_notation_missing_path_is_ignored():
    """Missing nested path should not raise and simply be skipped."""
    cfg = EvaluatorConfig(
        name="dummy2",
        module="tests.experimentation_cli.test_dot_mapping",
        class_name="DummyEvaluator",
        parameters={},
        data_mapping={"missing.path": "response"},
    )
    evaluators = load_evaluators([cfg])
    ev = evaluators[0]
    metrics = ev(**{"prediction": {"text": "value"}})
    # response not mapped because path absent
    assert metrics["received_response"] is None
