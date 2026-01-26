# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Anomaly detection endpoint blueprint for Azure Functions.

This module provides an anomaly detection endpoint for analyzing anomalies at specific sites.
Supports both single-agent and multi-agent orchestrated workflows based on configuration.
"""

import logging
from datetime import datetime, timezone
from typing import Optional, Tuple

import azure.functions as func
from agent_app.config import get_app_config
from agent_app.credential_manager import get_shared_credential
from agent_app.middleware import get_correlation_middleware
from agent_app.models import (
    AgentConfiguration,
    AnomalyRequest,
    AnomalyResponse,
    ErrorResponse,
)
from agent_app.services import AgentOrchestrationService
from agent_app.services.config_loaders import (
    AgentConfigLoaderError,
    AgentConfigNotFoundError,
    AgentConfigValidationError,
    get_default_loader,
)
from agent_app.services.file_service import create_file_service
from pydantic import ValidationError

# Create blueprint for anomaly functions
bp = func.Blueprint()

logger = logging.getLogger(__name__)
correlation_middleware = get_correlation_middleware()


def _load_agent_configuration(
    config_name: str,
    config_version: str,
) -> Tuple[Optional[AgentConfiguration], Optional[func.HttpResponse]]:
    loader = get_default_loader()
    try:
        config = loader.load(config_name, config_version)
    except AgentConfigNotFoundError:
        logger.warning(
            "Agent configuration not found: %s (%s)", config_name, config_version
        )
        error_response = ErrorResponse(
            error="Configuration not found",
            details={
                "config_name": config_name,
                "config_version": config_version,
            }
        )
        return None, func.HttpResponse(
            error_response.model_dump_json(indent=2),
            status_code=404,
            mimetype="application/json",
        )
    except (AgentConfigValidationError, AgentConfigLoaderError) as load_error:
        logger.error(
            "Failed to load agent configuration %s (%s): %s",
            config_name,
            config_version,
            load_error,
            exc_info=True,
        )
        error_response = ErrorResponse(
            error="Failed to load agent configuration",
            details={"exception": str(load_error)}
        )
        return None, func.HttpResponse(
            error_response.model_dump_json(indent=2),
            status_code=500,
            mimetype="application/json",
        )

    return config, None


@bp.route(route="anomaly", methods=["POST"], auth_level=func.AuthLevel.FUNCTION)
async def anomaly(req: func.HttpRequest) -> func.HttpResponse:
    """Handle anomaly detection requests.

    This endpoint accepts site_id and anomaly_id to analyze specific anomalies
    using the Agent Framework. Uses the AgentOrchestrationService to execute
    multi-agent workflows based on the loaded agent configuration.

    Query Parameters:
        config_name: Optional agent configuration name (defaults to app config)
        config_version: Optional configuration version (defaults to app config)

    Args:
        req: The HTTP request containing the anomaly detection request.

    Returns:
        HTTP response with the anomaly analysis result.

    Example request body:
        {
            "site_id": "site-001",
            "anomaly_id": "anomaly-12345"
        }

    Example response:
        {
            "iterations": 2,
            "final_role": "reviewer",
            "final_response": "Analysis complete...",
            "history": [
                {
                    "iteration": 1,
                    "role": "detector",
                    "prompt": "Analyze anomaly...",
                    "response": "Detector analysis..."
                },
                {
                    "iteration": 2,
                    "role": "reviewer",
                    "prompt": "Detector analysis...",
                    "response": "Analysis complete..."
                }
            ]
        }
    """
    logger.info("Anomaly detection endpoint called")

    operation_id = None

    try:
        # Parse and validate request body using Pydantic
        req_body = req.get_json()
        req_params = req.params

        if not req_body:
            error_response = ErrorResponse(error="Request body is required")
            return func.HttpResponse(
                error_response.model_dump_json(),
                status_code=400,
                mimetype="application/json"
            )

        # Validate request with Pydantic model
        try:
            request = AnomalyRequest(**req_body)
        except ValidationError as ve:
            logger.error(f"Validation error: {ve}")
            error_response = ErrorResponse(
                error="Request validation failed",
                details={"validation_errors": ve.errors()}
            )
            return func.HttpResponse(
                error_response.model_dump_json(indent=2),
                status_code=400,
                mimetype="application/json"
            )

        logger.info(
            f"Processing anomaly - Site: {request.site_id}, "
            f"Anomaly: {request.anomaly_id}"
        )

        app_config = get_app_config()

        config_name = req_params.get("config_name") or app_config.default_config_name
        config_version = req_params.get("config_version") or app_config.default_config_version

        # Set up correlation context for logging and telemetry
        operation_id = correlation_middleware.before_request(
            req,
            site_id=request.site_id,
            anomaly_id=request.anomaly_id,
            config_name=config_name,
            config_version=config_version
        )

        config, error_response = _load_agent_configuration(config_name, config_version)
        if error_response is not None:
            return error_response

        # Log the config
        logger.info(
            f"Loaded agent configuration: {config.config_name} "
            f"version {config.config_version}"
        )

        # Always use orchestration with the loaded agent configuration
        active_agents = [a for a in config.agents if a.status.value == "active"]
        logger.info(
            f"Using orchestration mode with {len(active_agents)} active agent(s)"
        )
        return await _run_orchestrated_workflow(request, config, operation_id)

    except ValueError as e:
        logger.error(f"Invalid JSON in request: {e}")

        error_response = ErrorResponse(
            error="Invalid JSON in request body",
            details={"exception": str(e)}
        )

        headers = {"X-Operation-ID": operation_id} if operation_id else {}
        return func.HttpResponse(
            error_response.model_dump_json(indent=2),
            status_code=400,
            mimetype="application/json",
            headers=headers
        )

    except Exception as e:
        logger.error(f"Error processing anomaly request: {e}", exc_info=True)

        error_response = ErrorResponse(
            error="Internal server error",
            details={"exception": str(e)}
        )

        headers = {"X-Operation-ID": operation_id} if operation_id else {}
        return func.HttpResponse(
            error_response.model_dump_json(indent=2),
            status_code=500,
            mimetype="application/json",
            headers=headers
        )

    finally:
        # Clean up correlation context
        correlation_middleware.after_request()


async def _run_orchestrated_workflow(
    request: AnomalyRequest,
    config: AgentConfiguration,
    operation_id: str
) -> func.HttpResponse:
    """Run multi-agent orchestrated workflow.

    Args:
        request: Validated anomaly request
        config: Agent configuration with multiple agents
        operation_id: Operation ID for correlation tracking

    Returns:
        HTTP response with workflow execution results

    Note:
        Retrieves the pre-initialized agent service from startup cache.
        If service is not cached (shouldn't happen), returns 503 error.
    """
    try:
        # Build prompt for workflow
        prompt = (
            f"Analyze anomaly {request.anomaly_id} at site {request.site_id}. "
            f"Step by step, follow the guidance provided in the anomaly retrieved from the tool. "
            f"First, use the get_anomaly_rule_information tool to get full details. "
            f"Then, carefully follow each step in the anomaly definition and call the proper tools as specified. "
            f"After completing all steps, provide the result."
        )

        # Create service instance with shared credential
        credential = get_shared_credential()
        logger.info(f"Creating service for {config.config_name} v{config.config_version}")
        service = AgentOrchestrationService(config=config, credential=credential)
        await service._initialize()

        # Run workflow and capture execution trace
        detector_report, interaction_trace = await service.run_workflow(prompt)

        # Handle case where workflow produced no output
        if detector_report is None:
            error_response = ErrorResponse(
                error="Workflow produced no output",
                details={
                    "config_name": config.config_name,
                    "config_version": config.config_version,
                    "interaction_trace": interaction_trace.model_dump_json() if interaction_trace else None
                }
            )
            return func.HttpResponse(
                error_response.model_dump_json(indent=2),
                status_code=500,
                mimetype="application/json",
                headers={"X-Operation-ID": operation_id}
            )

        # Create response using AnomalyResponse model with structured detector output
        response = AnomalyResponse(
            site_id=request.site_id,
            anomaly_id=request.anomaly_id,
            anomaly_detected=detector_report.anomaly_detected,
            anomaly_detected_reasoning=detector_report.anomaly_detected_reasoning,
            result=detector_report.report,
            agent_interaction=interaction_trace  # Include captured trace
        )

        # Save markdown report to storage: Sites/<site_id>/anomaly_results/ANOM1_result.md
        try:
            # Save markdown report via FileService (local or blob)
            ts = datetime.now(timezone.utc).isoformat()
            md_lines = [
                f"# Anomaly Detection Report — {request.site_id}",
                "",
                "## Summary",
                "Anomaly analysis result generated by agent workflow.",
                "",
                "## Scope & Context",
                f"- Site: {request.site_id}",
                f"- Date: {ts}",
                f"- Anomaly: {request.anomaly_id}",
                "",
                "## Result",
                detector_report.report or "(empty)",
            ]
            md_content = "\n".join(md_lines) + "\n"

            file_service = create_file_service()
            result_name = f"Sites/{request.site_id}/anomaly_results/{request.anomaly_id}_result"
            file_service.save_file(md_content.encode("utf-8"), type="md", path=result_name)
            logger.info(f"Saved anomaly markdown to {result_name}.md")
        except Exception as e:
            logger.warning(f"Failed to save anomaly markdown: {e}")

        return func.HttpResponse(
            response.model_dump_json(indent=2),
            status_code=200,
            mimetype="application/json",
            headers={"X-Operation-ID": operation_id}
        )

    except Exception as workflow_error:
        logger.error(
            f"Orchestrated workflow error: {workflow_error}",
            exc_info=True
        )

        error_response = ErrorResponse(
            error="Orchestrated workflow failed",
            details={"exception": str(workflow_error)}
        )

        headers = {"X-Operation-ID": operation_id} if operation_id else {}
        return func.HttpResponse(
            error_response.model_dump_json(indent=2),
            status_code=500,
            mimetype="application/json",
            headers=headers
        )
