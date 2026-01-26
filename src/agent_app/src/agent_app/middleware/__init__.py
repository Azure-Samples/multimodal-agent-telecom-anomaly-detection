# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Middleware for correlation tracking in Azure Functions.

This module provides correlation ID generation and context management
for tracing requests across the agent application.
"""

from agent_app.middleware.correlation import (
    CorrelationMiddleware,
    extract_operation_id,
    extract_user_principal,
    generate_operation_id,
    get_correlation_middleware,
)

__all__ = [
    'CorrelationMiddleware',
    'extract_operation_id',
    'extract_user_principal',
    'generate_operation_id',
    'get_correlation_middleware',
]
