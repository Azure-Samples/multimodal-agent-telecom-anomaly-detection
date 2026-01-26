# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""HTTP endpoint executor tests."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from experimentation_cli.models import ExecutableConfig
from experimentation_cli.services.executors.factory import get_executor
from experimentation_cli.services.executors.http_endpoint import HttpEndpointExecutor


def test_http_endpoint_executor_creation():
    """Test that HTTP endpoint executor can be created via factory."""
    config = ExecutableConfig(
        type="endpoint",
        path="http://localhost:8000/api/test",
        processor="post",
        config={
            "headers": {"Content-Type": "application/json"},
            "timeout": 30,
        }
    )

    executor = get_executor(config)
    assert isinstance(executor, HttpEndpointExecutor)
    assert executor._endpoint_url == "http://localhost:8000/api/test"
    assert executor._method == "POST"
    assert executor._timeout == 30


def test_http_endpoint_executor_alias():
    """Test that 'http' type works as alias for 'endpoint'."""
    config = ExecutableConfig(
        type="http",
        path="http://localhost:8000/api/test",
        processor="get"
    )

    executor = get_executor(config)
    assert isinstance(executor, HttpEndpointExecutor)


def test_input_mapping():
    """Test input field mapping functionality."""
    config = ExecutableConfig(
        type="endpoint",
        path="http://localhost:8000/api/test",
        processor="post",
        config={
            "input_mapping": {
                "site_id": "site_id",
                "anomaly_id": "anomaly_id"
            }
        }
    )

    executor = get_executor(config)

    # Test with dict input
    input_data = {"site_id": "SITE_001", "anomaly_id": "ANOM_001", "extra": "ignored"}
    mapped = executor._map_input(input_data)

    assert mapped == {"site_id": "SITE_001", "anomaly_id": "ANOM_001"}
    assert "extra" not in mapped


def test_output_field_extraction():
    """Test output field extraction from response."""
    config = ExecutableConfig(
        type="endpoint",
        path="http://localhost:8000/api/test",
        processor="post",
        config={
            "output_field": "result"
        }
    )

    executor = get_executor(config)

    # Test basic field extraction
    response_data = {
        "result": "Success message",
        "metadata": {"timestamp": "2025-11-03"},
        "other": "data"
    }
    extracted = executor._extract_output(response_data)
    assert extracted == "Success message"

    # Test nested field extraction
    config.config["output_field"] = "metadata.timestamp"
    executor = HttpEndpointExecutor(config)
    extracted = executor._extract_output(response_data)
    assert extracted == "2025-11-03"


def test_environment_variable_expansion():
    """Test environment variable expansion in config."""
    import os
    os.environ["TEST_API_KEY"] = "secret123"

    config = ExecutableConfig(
        type="endpoint",
        path="http://localhost:8000/api/test",
        processor="post",
        config={
            "headers": {
                "Authorization": "Bearer ${TEST_API_KEY}",
                "X-Static": "static-value"
            }
        }
    )

    executor = get_executor(config)

    assert executor._headers["Authorization"] == "Bearer secret123"
    assert executor._headers["X-Static"] == "static-value"

    # Cleanup
    del os.environ["TEST_API_KEY"]


@pytest.mark.asyncio
async def test_http_endpoint_executor_execute_async():
    """Test async HTTP request execution."""
    config = ExecutableConfig(
        type="endpoint",
        path="http://localhost:8000/api/test",
        processor="post",
        config={
            "input_mapping": {"site_id": "site_id"},
            "output_field": "result"
        }
    )

    executor = get_executor(config)

    # Mock the aiohttp response
    mock_response = AsyncMock()
    mock_response.status = 200
    mock_response.json = AsyncMock(return_value={
        "result": "Test successful",
        "metadata": {}
    })
    mock_response.raise_for_status = MagicMock()
    mock_response.__aenter__ = AsyncMock(return_value=mock_response)
    mock_response.__aexit__ = AsyncMock()

    # Mock the session
    mock_session = AsyncMock()
    mock_session.request = MagicMock(return_value=mock_response)
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock()

    # Patch ClientSession to return our mock
    with patch('aiohttp.ClientSession') as mock_client_session_class:
        mock_client_session_class.return_value = mock_session

        result = await executor.execute_async({"site_id": "SITE_001"})

        assert result == "Test successful"
        mock_session.request.assert_called_once()


def test_http_endpoint_executor_sync_execute():
    """Test synchronous wrapper for execute."""
    config = ExecutableConfig(
        type="endpoint",
        path="http://localhost:8000/api/test",
        processor="post",
        config={"output_field": "result"}
    )

    executor = get_executor(config)

    # Mock the async execution
    async def mock_execute_async(data):
        return "Mocked result"

    executor.execute_async = mock_execute_async

    # Test sync wrapper
    result = executor.execute({"test": "data"})
    assert result == "Mocked result"


def test_default_content_type_header():
    """Test that Content-Type is set to application/json by default for POST/PUT."""
    # POST should get default Content-Type
    config = ExecutableConfig(
        type="endpoint",
        path="http://localhost:8000/api/test",
        processor="post"
    )
    executor = get_executor(config)
    assert executor._headers["Content-Type"] == "application/json"

    # GET should not get default Content-Type
    config = ExecutableConfig(
        type="endpoint",
        path="http://localhost:8000/api/test",
        processor="get"
    )
    executor = get_executor(config)
    assert "Content-Type" not in executor._headers
