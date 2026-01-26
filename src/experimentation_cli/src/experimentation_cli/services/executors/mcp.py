# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""MCP Executor - Execute MCP tool calls via JSON-RPC protocol.

This executor handles the Model Context Protocol (MCP) JSON-RPC format
and Server-Sent Events (SSE) responses.
"""
import json
import logging
from typing import Any, Dict

import aiohttp

from experimentation_cli.services.executors.base import BaseExecutor

logger = logging.getLogger(__name__)


class McpExecutor(BaseExecutor):
    """Executor for MCP (Model Context Protocol) tool calls.

    Handles JSON-RPC 2.0 requests to MCP servers and parses SSE responses.

    Attributes:
        endpoint: MCP server endpoint URL.
        timeout: Request timeout in seconds.
        headers: HTTP headers for requests.
    """

    def __init__(self, config):
        """Initialize MCP executor.

        Args:
            config: ExecutableConfig instance with:
                - path: MCP server endpoint URL
                - config.timeout: Request timeout (default: 60)
                - config.headers: Optional HTTP headers
                - config.tool_name: MCP tool name to call (optional)
                - config.tool_arguments: Default tool arguments (optional)
        """
        super().__init__(config)
        self.endpoint = config.path
        self.timeout = config.config.get("timeout", 60) if config.config else 60
        self.headers = config.config.get("headers", {}) if config.config else {}
        self.tool_name = config.config.get("tool_name") if config.config else None
        self.tool_arguments = config.config.get("tool_arguments", {}) if config.config else {}
        self.argument_mapping = config.config.get("argument_mapping", {}) if config.config else {}

        # Ensure proper headers for MCP
        if "Content-Type" not in self.headers:
            self.headers["Content-Type"] = "application/json"
        if "Accept" not in self.headers:
            self.headers["Accept"] = "application/json, text/event-stream"

        logger.info(
            f"McpExecutor initialized: {self.endpoint} (timeout={self.timeout}s, tool={self.tool_name})"
        )

    def _resolve_template(self, template: str, data_input: Dict[str, Any]) -> str:
        """Resolve a template string with field values from data_input.

        Supports {field_name} syntax for field substitution.

        Args:
            template: Template string like "C:/sites/{site}/{CD_filename}"
            data_input: Data dictionary with field values

        Returns:
            Resolved string with fields substituted

        Example:
            template = "C:/sites/{site}/CD.pdf"
            data_input = {"site": "SITE001"}
            returns "C:/sites/SITE001/CD.pdf"
        """
        import re

        def replace_field(match):
            field_name = match.group(1)
            if field_name in data_input:
                return str(data_input[field_name])
            else:
                logger.warning(f"Template field '{field_name}' not found in data_input")
                return match.group(0)  # Keep original if not found

        return re.sub(r'\{([^}]+)\}', replace_field, template)

    async def execute_async(self, data_input: Dict[str, Any]) -> Dict[str, Any]:  # noqa: C901
        """Execute MCP tool call asynchronously.

        Args:
            data_input: Dictionary containing JSON-RPC request fields:
                - jsonrpc: "2.0" (optional, defaults to "2.0")
                - method: "tools/call" (optional, defaults to "tools/call")
                - params: {name: tool_name, arguments: {...}}
                - id: request ID (optional, defaults to 1)

                If params is missing, tool_name and tool_arguments from config will be used.
                Data from data_input will be merged into tool_arguments.

        Returns:
            Parsed MCP response as dictionary.

        Raises:
            RuntimeError: If request fails or returns error.
        """
        # Add default JSON-RPC fields if missing
        if "jsonrpc" not in data_input:
            data_input["jsonrpc"] = "2.0"
        if "method" not in data_input:
            data_input["method"] = "tools/call"
        if "id" not in data_input:
            data_input["id"] = 1

        # Build params if missing
        if "params" not in data_input:
            # Use tool_name from config if available
            tool_name = self.tool_name or ""

            # Start with config tool_arguments
            tool_arguments = dict(self.tool_arguments)

            # Apply argument mapping if configured
            if self.argument_mapping:
                # Map data_input fields to tool argument names
                for tool_arg_name, data_field_name in self.argument_mapping.items():
                    # Check if it's a template (contains {})
                    if isinstance(data_field_name, str) and '{' in data_field_name:
                        # Resolve template with field substitution
                        tool_arguments[tool_arg_name] = self._resolve_template(
                            data_field_name, data_input
                        )
                    elif data_field_name in data_input:
                        # Simple field mapping
                        tool_arguments[tool_arg_name] = data_input[data_field_name]
            else:
                # No mapping: add all data_input fields (except json-rpc fields) as arguments
                for key, value in data_input.items():
                    if key not in ["jsonrpc", "method", "id", "params"]:
                        tool_arguments[key] = value

            data_input["params"] = {
                "name": tool_name,
                "arguments": tool_arguments
            }

        logger.info(
            f"Executing MCP tool: {data_input.get('params', {}).get('name', 'unknown')}"
        )

        try:
            timeout = aiohttp.ClientTimeout(total=self.timeout)

            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.post(
                    self.endpoint,
                    json=data_input,
                    headers=self.headers
                ) as response:
                    response.raise_for_status()

                    # Get response content
                    content = await response.text()

                    # Parse SSE format if needed
                    if content.startswith('event:'):
                        result = self._parse_sse_response(content)
                    else:
                        result = json.loads(content)

                    # Check for JSON-RPC error
                    if "error" in result:
                        error_msg = result["error"].get("message", "Unknown error")
                        logger.error(f"MCP tool returned error: {error_msg}")
                        raise RuntimeError(f"MCP error: {error_msg}")

                    logger.info("MCP tool execution successful")

                    # Extract text content from MCP response
                    text_content = None
                    if "result" in result and "content" in result["result"]:
                        for content_item in result["result"]["content"]:
                            if content_item.get("type") == "text":
                                text_content = content_item.get("text")
                                break

                    # Return text as data_output, with full_response for metadata storage
                    return {
                        "text": text_content,
                        "mcp_full_response": result
                    }

        except aiohttp.ClientError as e:
            error_msg = f"MCP request failed: {type(e).__name__}: {str(e)}"
            logger.error(error_msg)
            raise RuntimeError(error_msg) from e
        except json.JSONDecodeError as e:
            error_msg = f"Failed to parse MCP response: {type(e).__name__}: {str(e)}"
            logger.error(error_msg)
            raise RuntimeError(error_msg) from e
        except Exception as e:
            error_msg = f"Unexpected error in MCP executor: {type(e).__name__}: {str(e) or 'No error message'}"
            logger.error(error_msg, exc_info=True)
            raise RuntimeError(error_msg) from e

    def _parse_sse_response(self, sse_content: str) -> Dict[str, Any]:
        """Parse Server-Sent Events (SSE) response format.

        Args:
            sse_content: Raw SSE content string.

        Returns:
            Parsed JSON data from SSE data field.

        Raises:
            ValueError: If no valid JSON found in SSE content.
        """
        lines = sse_content.split('\n')
        for line in lines:
            if line.startswith('data:'):
                json_str = line[5:].strip()
                return json.loads(json_str)

        raise ValueError("No data field found in SSE response")

    def execute(self, data_input: Dict[str, Any]) -> Dict[str, Any]:
        """Synchronous wrapper for execute_async.

        Args:
            data_input: JSON-RPC request data.

        Returns:
            MCP response dictionary.
        """
        import asyncio
        return asyncio.run(self.execute_async(data_input))


# Register executor
__all__ = ["McpExecutor"]
