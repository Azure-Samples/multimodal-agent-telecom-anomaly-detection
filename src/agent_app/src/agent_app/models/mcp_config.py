# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""MCP (Model Context Protocol) configuration models.

This module defines configuration for connecting to and using MCP servers
to dynamically load tools for agents.
"""
import os
from typing import Optional

from pydantic import BaseModel, Field, field_validator


class MCPServerConfig(BaseModel):
    """Configuration for MCP server connection.

    Attributes:
        url: MCP server endpoint URL
        timeout: Request timeout in seconds (used for both HTTP and SSE read timeout)
        api_key: Optional API key for authentication
    """

    url: str = Field(
        ...,
        description="MCP server endpoint URL",
        examples=["http://localhost:7070/runtime/webhooks/mcp"],
    )
    timeout: int = Field(
        default=30,
        description="Request timeout in seconds (HTTP and SSE read timeout)",
    )
    api_key: Optional[str] = Field(
        default=None,
        description="Optional API key for MCP server authentication",
    )

    @field_validator("url")
    @classmethod
    def validate_url(cls, v: str) -> str:
        """Validate MCP server URL format.

        Args:
            v: URL to validate

        Returns:
            Validated URL

        Raises:
            ValueError: If URL is invalid
        """
        if not v:
            raise ValueError("MCP server URL cannot be empty")

        if not v.startswith(("http://", "https://")):
            raise ValueError(
                "MCP server URL must start with http:// or https://"
            )

        return v

    @classmethod
    def from_env(cls) -> "MCPServerConfig":
        """Create MCP configuration from environment variables.

        Environment variables:
            MCP_SERVER_URL: MCP server endpoint URL (required)
            MCP_SERVER_TIMEOUT: Request timeout in seconds (default: 30)
            MCP_SERVER_API_KEY: Optional API key

        Returns:
            MCPServerConfig instance

        Raises:
            ValueError: If required environment variables are missing

        Example:
            >>> config = MCPServerConfig.from_env()
            >>> print(config.url)
            http://localhost:7070/runtime/webhooks/mcp
        """
        url = os.getenv("MCP_SERVER_URL")
        if not url:
            raise ValueError(
                "MCP_SERVER_URL environment variable is required. "
                "Example: http://localhost:7070/runtime/webhooks/mcp"
            )

        return cls(
            url=url,
            timeout=int(os.getenv("MCP_SERVER_TIMEOUT", "30")),
            api_key=os.getenv("MCP_SERVER_API_KEY"),
        )
