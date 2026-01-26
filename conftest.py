# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Pytest configuration to add component source directories to sys.path.

This avoids needing an editable install during early scaffolding.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent
# Match actual layout: src/<component>/src/<package>
for rel in ("src/agent_app/src", "src/mcp_app/src", "src/experimentation_cli/src"):
    path = ROOT / rel
    if path.exists():  # pragma: no branch
        sys.path.insert(0, str(path))


@pytest.fixture(autouse=True)
def mock_azure_endpoint(monkeypatch):
    """Automatically set mock Azure endpoint for all tests.

    This allows tests to run without requiring actual Azure configuration.
    Tests can override this by setting their own environment variable.
    """
    if "AZURE_AI_PROJECT_ENDPOINT" not in os.environ:
        monkeypatch.setenv(
            "AZURE_AI_PROJECT_ENDPOINT",
            "https://test-project.services.ai.azure.com/api/projects/TestProject"
        )
