# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Readiness endpoint - Simple check with no dependencies."""

import azure.functions as func

from agent_app.models import HealthResponse

# Create blueprint
bp = func.Blueprint()


@bp.route(route="readiness", methods=["GET"], auth_level=func.AuthLevel.ANONYMOUS)
def readiness(req: func.HttpRequest) -> func.HttpResponse:
    """Simple readiness check - always returns ready status.

    This endpoint has no dependencies and simply returns a 200 OK
    to indicate the function app is ready to accept requests.

    Args:
        req: HTTP request object

    Returns:
        HttpResponse with readiness status

    Example response:
        {
            "status": "ready"
        }
    """
    response = HealthResponse(
        status="ready"
    )

    return func.HttpResponse(
        body=response.model_dump_json(),
        status_code=200,
        mimetype="application/json"
    )
