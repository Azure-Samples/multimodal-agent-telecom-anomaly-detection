# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Tests for the configuration loader factory."""

from __future__ import annotations

import pytest

from agent_app.services.config_loaders import (
    CosmosAgentConfigLoader,
    LocalFileAgentConfigLoader,
    create_config_loader,
)


class StubContainer:
    def read_item(self, item: str, partition_key):  # noqa: D401
        return {"placeholder": True}


def test_factory_local(tmp_path):  # noqa: D401
    loader = create_config_loader("local", base_dir=tmp_path)
    assert isinstance(loader, LocalFileAgentConfigLoader)


def test_factory_cosmos():
    loader = create_config_loader("cosmos", container=StubContainer())
    assert isinstance(loader, CosmosAgentConfigLoader)


def test_factory_invalid_backend():
    with pytest.raises(ValueError):
        create_config_loader("unknown")


def test_factory_cosmos_missing_container():
    with pytest.raises(ValueError):
        create_config_loader("cosmos")
