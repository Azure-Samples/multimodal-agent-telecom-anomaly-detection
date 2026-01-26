# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Tests for core data model structures."""

from __future__ import annotations

import pytest

from experimentation_cli.models import (
    DataModelRow,
    EvaluationDataSet,
    AgentInteraction,
    AgentMessage,
    ToolCall,
    MessageRole,
    ToolCallStatus,
)


def test_minimal_row():
    row = DataModelRow(id="r1")
    assert row.id == "r1"
    dataset = EvaluationDataSet(dataset={"name": "ds", "version": "1"}, rows=[row])
    assert dataset.rows[0].id == "r1"


def test_full_row_with_interaction():
    interaction = AgentInteraction(
        interaction_id="ix-1",
        messages=[
            AgentMessage(
                role=MessageRole.USER,
                content="Hi",
            ),
            AgentMessage(
                role=MessageRole.ASSISTANT,
                content="Hello",
                tool_calls=[
                    ToolCall(tool_name="SearchTool", status=ToolCallStatus.SUCCESS)
                ],
            ),
        ],
        total_tokens=10,
    )
    row = DataModelRow(id="row-2", agent_interaction=interaction)
    assert row.agent_interaction is not None
    assert len(row.agent_interaction.messages) == 2


def test_invalid_empty_id():
    with pytest.raises(Exception):
        DataModelRow(id="  ")


def test_dataset_requires_name_version():
    with pytest.raises(Exception):
        EvaluationDataSet(dataset={"name": "only-name"}, rows=[])
