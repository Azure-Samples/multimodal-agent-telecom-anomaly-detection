# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Correlation tracking implementation for Azure Functions.

This module provides correlation ID generation and context management
for tracing requests across the agent application.
"""

import uuid
from typing import Optional

import azure.functions as func

from agent_app.logging_config import CorrelationJsonFormatter


def generate_operation_id() -> str:
    """Generate a unique operation ID for request tracing.

    Returns:
        A UUID4 string for tracking the operation.

    Example:
        >>> operation_id = generate_operation_id()
        >>> print(len(operation_id))
        36
    """
    return str(uuid.uuid4())


def extract_operation_id(req: func.HttpRequest) -> str:
    """Extract or generate operation ID from request.

    Checks for existing operation ID in headers (X-Operation-ID,
    X-Correlation-ID, traceparent) before generating a new one.

    Args:
        req: The Azure Functions HTTP request object.

    Returns:
        Operation ID string.

    Example:
        >>> # With existing header
        >>> operation_id = extract_operation_id(request)
        >>> # Without header - generates new UUID
        >>> operation_id = extract_operation_id(request)
    """
    # Try to extract from headers
    operation_id = req.headers.get('X-Operation-ID')

    if not operation_id:
        operation_id = req.headers.get('X-Correlation-ID')

    if not operation_id:
        # Check for W3C Trace Context traceparent header
        traceparent = req.headers.get('traceparent')
        if traceparent:
            # traceparent format: version-trace_id-parent_id-flags
            parts = traceparent.split('-')
            if len(parts) >= 2:
                operation_id = parts[1]  # Use trace_id

    # Generate new if not found
    if not operation_id:
        operation_id = generate_operation_id()

    return operation_id


def extract_user_principal(req: func.HttpRequest) -> Optional[str]:
    """Extract user principal from Azure Functions authentication headers.

    When Azure App Service Authentication is enabled, this function extracts
    the authenticated user's identity from the request headers. Tries multiple
    headers in order of preference.

    Args:
        req: The Azure Functions HTTP request object.

    Returns:
        User principal (email/UPN) if available, None otherwise.

    Example:
        >>> user_principal = extract_user_principal(request)
        >>> # Returns: 'user@example.com' or None
    """
    # Try X-MS-CLIENT-PRINCIPAL-NAME first (contains user's email/UPN)
    user_principal = req.headers.get('X-MS-CLIENT-PRINCIPAL-NAME')

    if not user_principal:
        # Fallback to X-MS-CLIENT-PRINCIPAL-ID (contains object ID)
        user_principal = req.headers.get('X-MS-CLIENT-PRINCIPAL-ID')

    return user_principal


class CorrelationMiddleware:
    """Middleware for managing correlation context in Azure Functions.

    This middleware extracts or generates an operation ID for each request
    and maintains correlation context throughout request processing.

    Example:
        >>> middleware = CorrelationMiddleware()
        >>> middleware.before_request(request, site_id="12345")
        >>> # Process request...
        >>> middleware.after_request()
    """

    def __init__(self) -> None:
        """Initialize correlation middleware."""
        self.current_operation_id: Optional[str] = None

    def before_request(
        self,
        req: func.HttpRequest,
        site_id: Optional[str] = None,
        anomaly_id: Optional[str] = None,
        **additional_context
    ) -> str:
        """Set up correlation context before request processing.

        Extracts operation ID and user principal from request headers,
        then sets up correlation context for logging and telemetry.

        Args:
            req: The Azure Functions HTTP request object.
            site_id: Site ID from request body (for correlation).
            anomaly_id: Anomaly ID from request body (for correlation).
            **additional_context: Additional context key-value pairs.

        Returns:
            The operation ID for this request.

        Example:
            >>> operation_id = middleware.before_request(
            ...     request,
            ...     site_id="12345",
            ...     anomaly_id="anomaly_67890"
            ... )
        """
        # Extract or generate operation ID
        self.current_operation_id = extract_operation_id(req)

        # Extract user principal from authentication headers
        user_principal = extract_user_principal(req)

        # Build correlation context
        context = {
            'operation_id': self.current_operation_id,
            'site_id': site_id,
            'anomaly_id': anomaly_id,
            'user_principal': user_principal,
            **additional_context
        }

        # Remove None values
        context = {k: v for k, v in context.items() if v is not None}

        # Set correlation context for logging
        CorrelationJsonFormatter.set_correlation_context(**context)

        return self.current_operation_id

    def after_request(self) -> None:
        """Clean up correlation context after request processing.

        Example:
            >>> middleware.after_request()
        """
        CorrelationJsonFormatter.clear_correlation_context()
        self.current_operation_id = None

    def get_operation_id(self) -> Optional[str]:
        """Get the current operation ID.

        Returns:
            Current operation ID or None if not in request context.

        Example:
            >>> operation_id = middleware.get_operation_id()
        """
        return self.current_operation_id


# Global middleware instance
_correlation_middleware: Optional[CorrelationMiddleware] = None


def get_correlation_middleware() -> CorrelationMiddleware:
    """Get the singleton CorrelationMiddleware instance.

    Returns:
        The singleton CorrelationMiddleware instance.

    Example:
        >>> middleware = get_correlation_middleware()
        >>> operation_id = middleware.before_request(request)
    """
    global _correlation_middleware
    if _correlation_middleware is None:
        _correlation_middleware = CorrelationMiddleware()
    return _correlation_middleware
