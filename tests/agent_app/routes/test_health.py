# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Minimal tests for the health endpoint."""

import json
from unittest.mock import Mock

from agent_app.routes.health import health


def test_health_returns_200():
    """Test that health endpoint returns 200 status code."""
    mock_request = Mock()
    response = health(mock_request)
    assert response.status_code == 200


def test_health_returns_healthy_status():
    """Test that health endpoint returns healthy status."""
    mock_request = Mock()
    response = health(mock_request)
    response_data = json.loads(response.get_body().decode())
    assert response_data["status"] == "healthy"


def test_health_has_required_fields():
    """Test that health endpoint returns required fields."""
    mock_request = Mock()
    response = health(mock_request)
    response_data = json.loads(response.get_body().decode())
    assert "status" in response_data


def test_health_returns_json():
    """Test that health endpoint returns JSON content type."""
    mock_request = Mock()
    response = health(mock_request)
    assert response.mimetype == "application/json"
