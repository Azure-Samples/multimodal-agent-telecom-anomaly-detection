# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Anomaly Definition Retrieval Tool blueprint for retrieving anomaly rule markdown files."""

import json
import logging

import azure.functions as func

from mcp_app.models import ToolProperty, AnomalyRuleResponse
from mcp_app.services import AnomalyRetrievalService

logger = logging.getLogger(__name__)

bp = func.Blueprint()
anomaly_retrieval_service = AnomalyRetrievalService()

_ANOMALY_ID_PROPERTY_NAME = "anomaly_id"

tool_properties_anomaly_rule_object = [
    ToolProperty(
        propertyName=_ANOMALY_ID_PROPERTY_NAME,
        propertyType="string",
        description="Identifier of the anomaly rule (e.g., ANOM1, ANOM2)",
        required=True
    )]

tool_properties_anomaly_rule_json = json.dumps(
    [prop.model_dump(by_alias=True) for prop in tool_properties_anomaly_rule_object]
)


@bp.generic_trigger(
    arg_name="context",
    type="mcpToolTrigger",
    toolName="get_anomaly_rule_information",
    description="Retrieve anomaly rule definition and guidelines from markdown documentation.",
    toolProperties=tool_properties_anomaly_rule_json,
)
def get_anomaly_rule_information(context) -> str:
    """Retrieve anomaly rule definition and guidelines from markdown documentation.

    Args:
        context: MCP trigger context containing arguments with anomaly_id.

    Returns:
        JSON string containing the anomaly rule markdown content or error information.
        Always returns valid JSON with status field.

    Example:
        Success: {"status": "success", "anomaly_id": "ANOM1", "content": "# Anomaly Rule..."}
        Error: {"status": "error", "anomaly_id": "ANOM1", "error": "Anomaly rule not found"}
    """
    try:
        content = json.loads(context)
        anomaly_id = content["arguments"][_ANOMALY_ID_PROPERTY_NAME]

        if not anomaly_id:
            logger.error("No anomaly_id provided in request")
            response = AnomalyRuleResponse.error_response(
                error_message="No 'anomaly_id' provided",
                anomaly_id=None
            )
            return response.model_dump_json(indent=2)

        result = anomaly_retrieval_service.get_anomaly_rule_content(anomaly_id)

        if result.status == "success":
            logger.info("Retrieved anomaly rule: %s", anomaly_id)
        else:
            logger.error("Failed to retrieve anomaly rule %s: %s", anomaly_id, result.error)

        return result.model_dump_json(indent=2)

    except json.JSONDecodeError as e:
        logger.error("Invalid JSON in MCP context: %s", str(e))
        response = AnomalyRuleResponse.error_response(
            error_message=f"Invalid request format: {str(e)}",
            anomaly_id=None
        )
        return response.model_dump_json(indent=2)
    except KeyError as e:
        logger.error("Missing required field in context: %s", str(e))
        response = AnomalyRuleResponse.error_response(
            error_message=f"Missing required field: {str(e)}",
            anomaly_id=None
        )
        return response.model_dump_json(indent=2)
    except Exception as e:
        logger.exception("Unexpected error in get_anomaly_rule_information")
        response = AnomalyRuleResponse.error_response(
            error_message=f"Internal error: {str(e)}",
            anomaly_id=None
        )
        return response.model_dump_json(indent=2)
