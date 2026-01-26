# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""HTTP endpoint executor implementation.

Calls an HTTP/HTTPS endpoint (like the agent app) with the input data and
returns the response. Supports both synchronous and asynchronous execution.

Example configuration:
    executable:
      type: "endpoint"
      path: "http://localhost:7071/api/anomaly"
      processor: "post"  # HTTP method: get, post, put, delete
      config:
        headers:
          Content-Type: "application/json"
          Authorization: "Bearer ${AZURE_TOKEN}"
        timeout: 120
        input_mapping:
          site_id: "site_id"
          anomaly_id: "anomaly_id"
        output_field: "result"  # Extract this field from response
"""

from __future__ import annotations

import asyncio
import logging
import os
from typing import Any

import aiohttp

from experimentation_cli.models import ExecutableConfig

from .base import BaseExecutor

__all__ = ["HttpEndpointExecutor"]

logger = logging.getLogger(__name__)


class HttpEndpointExecutor(BaseExecutor):
    """Executor that calls an HTTP endpoint with input data.

    Supports:
    - Multiple HTTP methods (GET, POST, PUT, DELETE)
    - Environment variable expansion in headers (${VAR_NAME})
    - Input field mapping (transform input dict before sending)
    - Output field extraction (extract specific field from response)
    - Configurable timeouts
    - Async execution for better performance
    """

    def __init__(self, config: ExecutableConfig):
        """Initialize HTTP endpoint executor.

        Args:
            config: Executable configuration with endpoint details
        """
        super().__init__(config)
        self._endpoint_url = config.path
        self._method = config.processor.upper()  # HTTP method: GET, POST, etc.

        # Extract configuration
        exec_config = config.config or {}
        self._headers = self._expand_env_vars(exec_config.get("headers", {}))
        self._timeout = exec_config.get("timeout", 30)
        self._input_mapping = exec_config.get("input_mapping", {})
        self._static_fields = exec_config.get("static_fields", {})
        self._output_field = exec_config.get("output_field")

        # Set default headers if not specified
        if "Content-Type" not in self._headers and self._method in ["POST", "PUT"]:
            self._headers["Content-Type"] = "application/json"

        logger.info(
            f"HttpEndpointExecutor initialized: {self._method} {self._endpoint_url} "
            f"(timeout={self._timeout}s)"
        )

    def _expand_env_vars(self, obj: Any) -> Any:
        """Recursively expand environment variables in strings.

        Supports ${VAR_NAME} syntax for environment variable expansion.

        Args:
            obj: Object to process (dict, list, str, or other)

        Returns:
            Object with environment variables expanded
        """
        if isinstance(obj, dict):
            return {k: self._expand_env_vars(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [self._expand_env_vars(item) for item in obj]
        elif isinstance(obj, str):
            # Simple ${VAR} expansion
            import re

            def replace_var(match):
                var_name = match.group(1)
                return os.environ.get(var_name, match.group(0))

            return re.sub(r'\$\{([^}]+)\}', replace_var, obj)
        else:
            return obj

    def _map_input(self, data_input: Any) -> dict:
        """Transform input data according to input_mapping configuration.

        Args:
            data_input: Raw input data from dataset row

        Returns:
            Mapped dictionary ready for HTTP request
        """
        if not self._input_mapping:
            # No mapping - use input as-is
            if isinstance(data_input, dict):
                result = data_input.copy()
            else:
                result = {"input": data_input}
        else:
            # Apply field mapping
            mapped = {}
            if isinstance(data_input, dict):
                for target_field, source_field in self._input_mapping.items():
                    if source_field in data_input:
                        mapped[target_field] = data_input[source_field]
                    else:
                        logger.warning(
                            f"Input mapping: source field '{source_field}' not found in input"
                        )
            else:
                logger.warning(
                    f"Input mapping configured but input is not a dict: {type(data_input)}"
                )
                mapped = {"input": data_input}
            result = mapped

        # Add static fields (these override any mapped fields with same name)
        if self._static_fields:
            result.update(self._static_fields)

        return result

    def _extract_output(self, response_data: Any) -> Any:
        """Extract output field from response data.

        Args:
            response_data: Full response data from endpoint

        Returns:
            Extracted output field or full response if no extraction configured
        """
        if not self._output_field:
            return response_data

        if isinstance(response_data, dict):
            # Support nested field access with dot notation
            fields = self._output_field.split('.')
            current = response_data
            for field in fields:
                if isinstance(current, dict) and field in current:
                    current = current[field]
                else:
                    logger.warning(
                        f"Output field '{self._output_field}' not found in response, "
                        "returning full response"
                    )
                    return response_data
            return current
        else:
            logger.warning(
                f"Output field extraction configured but response is not a dict: "
                f"{type(response_data)}"
            )
            return response_data

    def execute(self, data_input: Any) -> Any:
        """Execute HTTP request synchronously.

        Args:
            data_input: Input data from dataset row

        Returns:
            Response data (possibly extracted via output_field)

        Raises:
            RuntimeError: If HTTP request fails
        """
        # Run async execution in sync context
        return asyncio.run(self.execute_async(data_input))

    async def execute_async(self, data_input: Any) -> Any:
        """Execute HTTP request asynchronously.

        Args:
            data_input: Input data from dataset row

        Returns:
            Response data (possibly extracted via output_field)

        Raises:
            RuntimeError: If HTTP request fails
        """
        # Map input data
        request_data = self._map_input(data_input)

        logger.debug(
            f"Executing {self._method} {self._endpoint_url} "
            f"with data: {str(request_data)[:100]}"
        )

        try:
            timeout = aiohttp.ClientTimeout(total=self._timeout)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.request(
                    method=self._method,
                    url=self._endpoint_url,
                    json=request_data,
                    headers=self._headers,
                ) as response:
                    response.raise_for_status()
                    response_data = await response.json()

                    logger.debug(
                        f"Response status: {response.status}, "
                        f"data: {str(response_data)[:100]}"
                    )

                    # Extract output field if configured
                    output = self._extract_output(response_data)
                    return output

        except aiohttp.ClientError as e:
            error_msg = f"HTTP request failed: {type(e).__name__}: {e}"
            logger.error(error_msg)
            raise RuntimeError(error_msg) from e
        except Exception as e:
            error_msg = f"Unexpected error during HTTP request: {type(e).__name__}: {e}"
            logger.error(error_msg)
            raise RuntimeError(error_msg) from e
