# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Tests for correlation middleware and ID generation."""

import uuid
from unittest.mock import MagicMock

import azure.functions as func
import pytest

from agent_app.logging_config import CorrelationJsonFormatter
from agent_app.middleware import (
    CorrelationMiddleware,
    extract_operation_id,
    extract_user_principal,
    generate_operation_id,
    get_correlation_middleware,
)


class TestOperationIdGeneration:
    """Test suite for operation ID generation."""

    def test_generate_operation_id_format(self):
        """Test that generated operation IDs are valid UUIDs."""
        operation_id = generate_operation_id()

        # Verify it's a valid UUID
        uuid.UUID(operation_id)
        assert len(operation_id) == 36
        assert operation_id.count('-') == 4

    def test_generate_operation_id_uniqueness(self):
        """Test that each generated operation ID is unique."""
        ids = [generate_operation_id() for _ in range(100)]
        assert len(ids) == len(set(ids))  # All unique

    def test_extract_operation_id_from_header(self):
        """Test extracting operation ID from X-Operation-ID header."""
        request = MagicMock(spec=func.HttpRequest)
        expected_id = "550e8400-e29b-41d4-a716-446655440000"
        request.headers = {'X-Operation-ID': expected_id}

        operation_id = extract_operation_id(request)
        assert operation_id == expected_id

    def test_extract_operation_id_from_correlation_header(self):
        """Test extracting operation ID from X-Correlation-ID header."""
        request = MagicMock(spec=func.HttpRequest)
        expected_id = "550e8400-e29b-41d4-a716-446655440001"
        request.headers = {'X-Correlation-ID': expected_id}

        operation_id = extract_operation_id(request)
        assert operation_id == expected_id

    def test_extract_operation_id_from_traceparent(self):
        """Test extracting operation ID from W3C traceparent header."""
        request = MagicMock(spec=func.HttpRequest)
        trace_id = "4bf92f3577b34da6a3ce929d0e0e4736"
        traceparent = f"00-{trace_id}-00f067aa0ba902b7-01"
        request.headers = {'traceparent': traceparent}

        operation_id = extract_operation_id(request)
        assert operation_id == trace_id

    def test_extract_operation_id_generates_new(self):
        """Test that a new operation ID is generated if none in headers."""
        request = MagicMock(spec=func.HttpRequest)
        request.headers = {}

        operation_id = extract_operation_id(request)

        # Verify it's a valid UUID
        uuid.UUID(operation_id)
        assert len(operation_id) == 36

    def test_extract_operation_id_priority(self):
        """Test that X-Operation-ID has priority over other headers."""
        request = MagicMock(spec=func.HttpRequest)
        expected_id = "550e8400-e29b-41d4-a716-446655440000"
        request.headers = {
            'X-Operation-ID': expected_id,
            'X-Correlation-ID': 'other-id',
            'traceparent': '00-differentid-00f067aa0ba902b7-01'
        }

        operation_id = extract_operation_id(request)
        assert operation_id == expected_id


class TestUserPrincipalExtraction:
    """Test suite for user principal extraction."""

    def test_extract_user_principal_from_name_header(self):
        """Test extracting user principal from X-MS-CLIENT-PRINCIPAL-NAME header."""
        request = MagicMock(spec=func.HttpRequest)
        expected_principal = "user@example.com"
        request.headers = {'X-MS-CLIENT-PRINCIPAL-NAME': expected_principal}

        user_principal = extract_user_principal(request)
        assert user_principal == expected_principal

    def test_extract_user_principal_from_id_header(self):
        """Test extracting user principal from X-MS-CLIENT-PRINCIPAL-ID header."""
        request = MagicMock(spec=func.HttpRequest)
        expected_principal = "550e8400-e29b-41d4-a716-446655440000"
        request.headers = {'X-MS-CLIENT-PRINCIPAL-ID': expected_principal}

        user_principal = extract_user_principal(request)
        assert user_principal == expected_principal

    def test_extract_user_principal_priority(self):
        """Test that X-MS-CLIENT-PRINCIPAL-NAME has priority over ID."""
        request = MagicMock(spec=func.HttpRequest)
        expected_principal = "user@example.com"
        request.headers = {
            'X-MS-CLIENT-PRINCIPAL-NAME': expected_principal,
            'X-MS-CLIENT-PRINCIPAL-ID': 'object-id-12345'
        }

        user_principal = extract_user_principal(request)
        assert user_principal == expected_principal

    def test_extract_user_principal_returns_none_when_missing(self):
        """Test that extract_user_principal returns None if no headers present."""
        request = MagicMock(spec=func.HttpRequest)
        request.headers = {}

        user_principal = extract_user_principal(request)
        assert user_principal is None


class TestCorrelationMiddleware:
    """Test suite for CorrelationMiddleware class."""

    @pytest.fixture(autouse=True)
    def reset_correlation_context(self):
        """Reset correlation context before each test."""
        CorrelationJsonFormatter.clear_correlation_context()
        yield
        CorrelationJsonFormatter.clear_correlation_context()

    @pytest.fixture
    def middleware(self):
        """Create a fresh middleware instance."""
        return CorrelationMiddleware()

    @pytest.fixture
    def mock_request(self):
        """Create a mock HTTP request."""
        request = MagicMock(spec=func.HttpRequest)
        request.headers = {}
        return request

    def test_before_request_sets_context(self, middleware, mock_request):
        """Test that before_request sets correlation context."""
        operation_id = middleware.before_request(
            mock_request,
            site_id="12345",
            anomaly_id="anomaly_67890"
        )

        # Verify operation ID is valid UUID
        uuid.UUID(operation_id)

        # Verify context is set
        context = CorrelationJsonFormatter.get_correlation_context()
        assert context['operation_id'] == operation_id
        assert context['site_id'] == "12345"
        assert context['anomaly_id'] == "anomaly_67890"

    def test_before_request_uses_existing_operation_id(self, middleware, mock_request):
        """Test that before_request uses existing operation ID from headers."""
        expected_id = "550e8400-e29b-41d4-a716-446655440000"
        mock_request.headers = {'X-Operation-ID': expected_id}

        operation_id = middleware.before_request(
            mock_request,
            site_id="12345"
        )

        assert operation_id == expected_id
        context = CorrelationJsonFormatter.get_correlation_context()
        assert context['operation_id'] == expected_id

    def test_before_request_filters_none_values(self, middleware, mock_request):
        """Test that before_request filters out None values from context."""
        _ = middleware.before_request(
            mock_request,
            site_id="12345",
            anomaly_id=None  # Should be filtered out
        )

        context = CorrelationJsonFormatter.get_correlation_context()
        assert 'operation_id' in context
        assert 'site_id' in context
        assert 'anomaly_id' not in context  # None values excluded

    def test_before_request_with_additional_context(self, middleware, mock_request):
        """Test that before_request handles additional context fields."""
        _ = middleware.before_request(
            mock_request,
            site_id="12345",
            custom_field="custom_value",
            another_field=42
        )

        context = CorrelationJsonFormatter.get_correlation_context()
        assert context['site_id'] == "12345"
        assert context['custom_field'] == "custom_value"
        assert context['another_field'] == 42

    def test_before_request_extracts_user_principal(self, middleware, mock_request):
        """Test that before_request extracts and includes user principal."""
        expected_principal = "user@company.com"
        mock_request.headers = {'X-MS-CLIENT-PRINCIPAL-NAME': expected_principal}

        _ = middleware.before_request(
            mock_request,
            site_id="12345"
        )

        context = CorrelationJsonFormatter.get_correlation_context()
        assert context['user_principal'] == expected_principal
        assert context['site_id'] == "12345"

    def test_before_request_without_user_principal(self, middleware, mock_request):
        """Test that before_request works when user principal is not present."""
        mock_request.headers = {}

        _ = middleware.before_request(
            mock_request,
            site_id="12345"
        )

        context = CorrelationJsonFormatter.get_correlation_context()
        assert 'user_principal' not in context  # Should be filtered out as None
        assert context['site_id'] == "12345"

    def test_after_request_clears_context(self, middleware, mock_request):
        """Test that after_request clears correlation context."""
        # Set context
        _ = middleware.before_request(
            mock_request,
            site_id="12345"
        )

        # Verify context is set
        context = CorrelationJsonFormatter.get_correlation_context()
        assert len(context) > 0

        # Clear context
        middleware.after_request()

        # Verify context is cleared
        context = CorrelationJsonFormatter.get_correlation_context()
        assert len(context) == 0
        assert middleware.current_operation_id is None

    def test_get_operation_id_returns_current(self, middleware, mock_request):
        """Test that get_operation_id returns current operation ID."""
        assert middleware.get_operation_id() is None

        operation_id = middleware.before_request(mock_request, site_id="12345")
        assert middleware.get_operation_id() == operation_id

        middleware.after_request()
        assert middleware.get_operation_id() is None

    def test_request_lifecycle(self, middleware, mock_request):
        """Test complete request lifecycle with correlation middleware."""
        # Before request
        operation_id = middleware.before_request(
            mock_request,
            site_id="12345",
            anomaly_id="anomaly_67890"
        )

        # Simulate request processing
        assert middleware.current_operation_id == operation_id
        context = CorrelationJsonFormatter.get_correlation_context()
        assert context['operation_id'] == operation_id
        assert context['site_id'] == "12345"

        # After request
        middleware.after_request()

        # Verify cleanup
        assert middleware.current_operation_id is None
        context = CorrelationJsonFormatter.get_correlation_context()
        assert len(context) == 0

    def test_get_correlation_middleware_singleton(self):
        """Test that get_correlation_middleware returns singleton instance."""
        middleware1 = get_correlation_middleware()
        middleware2 = get_correlation_middleware()
        assert middleware1 is middleware2


class TestCorrelationJsonFormatter:
    """Test suite for CorrelationJsonFormatter class."""

    @pytest.fixture(autouse=True)
    def reset_correlation_context(self):
        """Reset correlation context before each test."""
        CorrelationJsonFormatter.clear_correlation_context()
        yield
        CorrelationJsonFormatter.clear_correlation_context()

    def test_set_correlation_context(self):
        """Test setting correlation context."""
        CorrelationJsonFormatter.set_correlation_context(
            operation_id="test-123",
            site_id="12345",
            custom_field="value"
        )

        context = CorrelationJsonFormatter.get_correlation_context()
        assert context['operation_id'] == "test-123"
        assert context['site_id'] == "12345"
        assert context['custom_field'] == "value"

    def test_set_correlation_context_updates_existing(self):
        """Test that set_correlation_context updates existing values."""
        CorrelationJsonFormatter.set_correlation_context(operation_id="test-123")
        CorrelationJsonFormatter.set_correlation_context(site_id="12345")

        context = CorrelationJsonFormatter.get_correlation_context()
        assert context['operation_id'] == "test-123"
        assert context['site_id'] == "12345"

    def test_clear_correlation_context(self):
        """Test clearing correlation context."""
        CorrelationJsonFormatter.set_correlation_context(
            operation_id="test-123",
            site_id="12345"
        )

        assert len(CorrelationJsonFormatter.get_correlation_context()) > 0

        CorrelationJsonFormatter.clear_correlation_context()

        context = CorrelationJsonFormatter.get_correlation_context()
        assert len(context) == 0

    def test_get_correlation_context_returns_copy(self):
        """Test that get_correlation_context returns a copy, not reference."""
        CorrelationJsonFormatter.set_correlation_context(operation_id="test-123")

        context1 = CorrelationJsonFormatter.get_correlation_context()
        context1['modified'] = "value"

        context2 = CorrelationJsonFormatter.get_correlation_context()
        assert 'modified' not in context2
        assert context2['operation_id'] == "test-123"
