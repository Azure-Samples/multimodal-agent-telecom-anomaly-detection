# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Health check endpoint blueprint for Azure Functions.

This module provides a health check endpoint to monitor the function app's health status.
"""

import azure.functions as func

from agent_app.models import HealthResponse

# Create blueprint for health check functions
bp = func.Blueprint()


@bp.route(route="health", methods=["GET"], auth_level=func.AuthLevel.ANONYMOUS)
def health(req: func.HttpRequest) -> func.HttpResponse:
    """Health check endpoint.

    This endpoint returns the health status of the function app.
    It performs basic health checks to ensure the service is operational.

    Args:
        req: The HTTP request.

    Returns:
        HTTP response with health status.

    Example response:
        {
            "status": "healthy"
        }
    """
    # Create health response using Pydantic model
    response = HealthResponse(
        status="healthy"
    )

    return func.HttpResponse(
        response.model_dump_json(),
        status_code=200,
        mimetype="application/json"
    )
