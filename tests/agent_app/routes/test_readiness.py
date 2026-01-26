# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Minimal tests for the readiness endpoint."""

import json
from unittest.mock import Mock

from agent_app.routes.readiness import readiness


def test_readiness_returns_200():
    """Test that readiness endpoint returns 200 status code."""
    mock_request = Mock()
    response = readiness(mock_request)
    assert response.status_code == 200


def test_readiness_returns_ready_status():
    """Test that readiness endpoint returns ready status."""
    mock_request = Mock()
    response = readiness(mock_request)
    response_data = json.loads(response.get_body().decode())
    assert response_data["status"] == "ready"


def test_readiness_returns_json():
    """Test that readiness endpoint returns JSON content type."""
    mock_request = Mock()
    response = readiness(mock_request)
    assert response.mimetype == "application/json"
