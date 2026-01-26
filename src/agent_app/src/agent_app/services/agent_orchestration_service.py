# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Agent orchestration service for multi-agent workflows.

This module provides the AgentOrchestrationService which dynamically creates
and manages multiple agents based on configuration, establishing workflow
connections between them using Agent Framework's WorkflowBuilder.
"""

from __future__ import annotations

import logging
import os
from contextlib import AsyncExitStack
from typing import TYPE_CHECKING, Dict, Optional, Tuple

from agent_app.models.agent_config import (
    AgentConfiguration,
    AgentDefinition,
    AgentStatus,
    load_agent_config,
)
from agent_app.models.constants import AgentRole
from agent_app.models.mcp_config import MCPServerConfig
from agent_app.models.reviewer_decision import ReviewerDecision
from agent_app.models.detector_report import DetectorReport
from agent_app.services.workflow_tracer import WorkflowTracer
from agent_framework import (
    AgentExecutor,
    ChatAgent,
    MCPStreamableHTTPTool,
    WorkflowBuilder,
)
from agent_framework.azure import AzureOpenAIChatClient
from azure.identity import AzureCliCredential, DefaultAzureCredential

if TYPE_CHECKING:
    from agent_app.models.agent_interaction import AgentInteraction

logger = logging.getLogger(__name__)


# Configure SSL certificates for corporate networks
try:
    import certifi
    os.environ["SSL_CERT_FILE"] = certifi.where()
    logger = logging.getLogger(__name__)
    logger.debug(f"SSL_CERT_FILE set to: {certifi.where()}")
except ImportError:
    logger = logging.getLogger(__name__)
    logger.warning(
        "certifi package not found. SSL certificate verification may fail "
        "in corporate environments. Install with: pip install certifi"
    )


class AgentOrchestrationService:
    """Service for managing multi-agent workflows based on configuration.

    This service reads agent configuration files and dynamically creates
    ChatAgent instances with their associated LLM deployments, instructions,
    tools, and runtime limits. It uses Agent Framework's WorkflowBuilder to
    establish agent connections based on the workflow edges defined in config.

    Implements singleton pattern per configuration to reuse agents across requests.

    Environment Variables:
        AZURE_OPENAI_ENDPOINT: Base Azure OpenAI endpoint URL
        AZURE_OPENAI_API_VERSION: API version (default: 2024-10-21)
        USE_DEFAULT_CREDENTIAL: Use DefaultAzureCredential instead of
            AzureCliCredential (default: false)

    Example:
        >>> async with AgentOrchestrationService.from_config_file(
        ...     "agent_config.json"
        ... ) as service:
        ...     result = await service.run_workflow("Analyze this anomaly...")
    """

    # Class-level singleton cache: config_key -> service instance
    _instances: Dict[str, "AgentOrchestrationService"] = {}
    _instances_lock = None  # Will be set to asyncio.Lock on first use

    @classmethod
    def _get_config_key(cls, config: AgentConfiguration) -> str:
        """Generate unique key for a configuration."""
        return f"{config.config_name}:{config.config_version}"

    @classmethod
    async def get_or_create(
        cls,
        config: AgentConfiguration,
        endpoint: Optional[str] = None,
        api_version: Optional[str] = None,
        use_default_credential: bool = False,
        mcp_config: Optional[MCPServerConfig] = None,
    ) -> "AgentOrchestrationService":
        """Get existing service instance or create new one (singleton pattern).

        Args:
            config: Validated agent configuration
            endpoint: Azure OpenAI endpoint URL
            api_version: Azure OpenAI API version
            use_default_credential: Whether to use DefaultAzureCredential
            mcp_config: MCP server configuration

        Returns:
            Initialized AgentOrchestrationService instance

        Example:
            >>> config = load_agent_config("config.json")
            >>> service = await AgentOrchestrationService.get_or_create(config)
            >>> result = await service.run_workflow("Analyze...")
        """
        # Lazy initialize lock
        if cls._instances_lock is None:
            import asyncio
            cls._instances_lock = asyncio.Lock()

        config_key = cls._get_config_key(config)

        async with cls._instances_lock:
            if config_key not in cls._instances:
                logger.info(f"Creating new service instance for {config_key}")
                service = cls(
                    config=config,
                    endpoint=endpoint,
                    api_version=api_version,
                    use_default_credential=use_default_credential,
                    mcp_config=mcp_config,
                )
                await service._initialize()
                cls._instances[config_key] = service
            else:
                logger.debug(f"Reusing existing service instance for {config_key}")

            return cls._instances[config_key]

    @classmethod
    def initialize_sync(
        cls,
        config: AgentConfiguration,
        endpoint: Optional[str] = None,
        api_version: Optional[str] = None,
        use_default_credential: bool = False,
        mcp_config: Optional[MCPServerConfig] = None,
    ) -> None:
        """Synchronously initialize service instance (for startup).

        This creates and caches the service instance without requiring an async context.
        Uses asyncio.run() in a separate thread to avoid event loop conflicts.

        Args:
            config: Validated agent configuration
            endpoint: Azure OpenAI endpoint URL
            api_version: Azure OpenAI API version
            use_default_credential: Whether to use DefaultAzureCredential
            mcp_config: MCP server configuration

        Example:
            >>> # In app.py startup
            >>> config = load_agent_config("config.json")
            >>> AgentOrchestrationService.initialize_sync(config)
        """
        import asyncio
        import threading

        config_key = cls._get_config_key(config)

        # Check if already initialized
        if config_key in cls._instances:
            logger.info(f"Service already initialized for {config_key}")
            return

        logger.info(f"Synchronously initializing service for {config_key}")

        # Use a thread to run async initialization (avoids event loop conflicts)
        exception_holder = []

        def init_in_thread():
            try:
                # Create new event loop in this thread
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                try:
                    # Create and initialize service
                    service = cls(
                        config=config,
                        endpoint=endpoint,
                        api_version=api_version,
                        use_default_credential=use_default_credential,
                        mcp_config=mcp_config,
                    )
                    loop.run_until_complete(service._initialize())

                    # Cache the instance
                    cls._instances[config_key] = service
                    logger.info(f"Service successfully initialized for {config_key}")
                finally:
                    loop.close()
            except Exception as e:
                exception_holder.append(e)

        # Run initialization in thread and wait for completion
        thread = threading.Thread(target=init_in_thread)
        thread.start()
        thread.join()

        # Re-raise any exception that occurred in thread
        if exception_holder:
            raise exception_holder[0]

    @classmethod
    def get_cached(cls, config: AgentConfiguration) -> Optional["AgentOrchestrationService"]:
        """Get cached service instance without initializing (returns None if not found).

        Args:
            config: Agent configuration to lookup

        Returns:
            Cached service instance or None if not initialized

        Example:
            >>> config = load_agent_config("config.json")
            >>> service = AgentOrchestrationService.get_cached(config)
            >>> if service:
            ...     result = await service.run_workflow("Analyze...")
        """
        config_key = cls._get_config_key(config)
        return cls._instances.get(config_key)

    @classmethod
    async def clear_cache(cls) -> None:
        """Clear all cached service instances (useful for testing/reloading)."""
        async with cls._instances_lock:
            logger.info(f"Clearing {len(cls._instances)} cached service instances")
            for service in cls._instances.values():
                await service.close()
            cls._instances.clear()

    def __init__(
        self,
        config: AgentConfiguration,
        endpoint: Optional[str] = None,
        api_version: Optional[str] = None,
        use_default_credential: bool = False,
        mcp_config: Optional[MCPServerConfig] = None,
        credential=None,
    ):
        """Initialize the orchestration service.

        Args:
            config: Validated agent configuration
            endpoint: Azure OpenAI endpoint URL. If None, reads from
                AZURE_OPENAI_ENDPOINT environment variable.
            api_version: Azure OpenAI API version. If None, reads from
                AZURE_OPENAI_API_VERSION or defaults to "2024-10-21".
            use_default_credential: If True, uses DefaultAzureCredential
                instead of AzureCliCredential. Can also be set via
                USE_DEFAULT_CREDENTIAL environment variable.
                Ignored if credential parameter is provided.
            mcp_config: MCP server configuration. If None, attempts to
                load from environment variables.
            credential: Pre-initialized Azure credential instance.
                If provided, this credential will be used for authentication.

        Raises:
            ValueError: If required configuration is missing
        """
        self.config = config
        self.endpoint = endpoint or os.getenv("AZURE_OPENAI_ENDPOINT")
        self.api_version = api_version or os.getenv(
            "AZURE_OPENAI_API_VERSION", "2024-10-21"
        )

        # Store provided credential if given
        self._provided_credential = credential

        # Check for use_default_credential from env if not explicitly set
        if not use_default_credential:
            use_default_credential = os.getenv(
                "USE_DEFAULT_CREDENTIAL", "false"
            ).lower() in ("true", "1", "yes")

        self.use_default_credential = use_default_credential

        # Initialize MCP configuration
        if mcp_config is None:
            try:
                self.mcp_config = MCPServerConfig.from_env()
                logger.info(f"Loaded MCP config from environment: {self.mcp_config.url}")
            except ValueError as e:
                logger.warning(f"MCP configuration not available: {e}")
                self.mcp_config = None
        else:
            self.mcp_config = mcp_config
            logger.info(f"Using provided MCP config: {self.mcp_config.url}")

        # Validate base configuration
        if not self.endpoint:
            raise ValueError(
                "Azure OpenAI endpoint not configured. Set AZURE_OPENAI_ENDPOINT "
                "environment variable or pass endpoint parameter."
            )

        # Store for async context management
        self._stack = AsyncExitStack()
        self._credential = None
        self._agents: Dict[str, ChatAgent] = {}
        self._executors: Dict[str, AgentExecutor] = {}
        self._initialized = False

        logger.info(
            f"Initialized AgentOrchestrationService with config: "
            f"{config.config_name} v{config.config_version}"
        )

    async def __aenter__(self):
        """Async context manager entry - initialize agents and workflow."""
        await self._initialize()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit - cleanup resources."""
        await self.close()

    async def _initialize(self) -> None:
        """Initialize credential, agents, and workflow.

        This must be called before using the service, either explicitly
        or via async context manager.
        """
        if self._initialized:
            return

        logger.info("Initializing service with async resources...")

        # Use provided credential if available, otherwise create new one
        if self._provided_credential is not None:
            self._credential = self._provided_credential
            logger.debug("Using provided shared credential instance")
        elif self.use_default_credential:
            self._credential = DefaultAzureCredential()
            logger.debug("Using DefaultAzureCredential")
        else:
            self._credential = AzureCliCredential()
            logger.debug("Using AzureCliCredential")

        # Initialize all active agents
        await self._initialize_agents()

        self._initialized = True
        logger.info("Service initialization complete")

    @classmethod
    async def from_config_file(
        cls,
        config_path: str,
        endpoint: Optional[str] = None,
        api_version: Optional[str] = None,
        use_default_credential: bool = False,
        mcp_config: Optional[MCPServerConfig] = None,
    ) -> "AgentOrchestrationService":
        """Create and initialize service from configuration file.

        Args:
            config_path: Path to agent configuration JSON file
            endpoint: Azure OpenAI endpoint URL
            api_version: Azure OpenAI API version
            use_default_credential: Whether to use DefaultAzureCredential
            mcp_config: MCP server configuration

        Returns:
            Initialized AgentOrchestrationService instance

        Example:
            >>> async with AgentOrchestrationService.from_config_file(
            ...     "configs/agent_config.json"
            ... ) as service:
            ...     result = await service.run_workflow("Analyze...")
        """
        config = load_agent_config(config_path)
        service = cls(
            config=config,
            endpoint=endpoint,
            api_version=api_version,
            use_default_credential=use_default_credential,
            mcp_config=mcp_config,
        )
        await service._initialize()
        return service

    async def _initialize_agents(self) -> None:
        """Initialize all active agents from configuration.

        Creates ChatAgent instances for each active agent definition,
        configuring them with their LLM deployments, instructions, tools,
        and runtime limits. Wraps agents in AgentExecutor for workflow use.
        """
        logger.info(f"Initializing {len(self.config.agents)} agents")

        for agent_def in self.config.agents:
            if agent_def.status != AgentStatus.ACTIVE:
                logger.info(
                    f"Skipping inactive agent: {agent_def.role} "
                    f"({agent_def.agent_id})"
                )
                continue

            try:
                agent = await self._create_agent(agent_def)
                self._agents[agent_def.role] = agent

                # Wrap agent in AgentExecutor for workflow
                # Set output_response=True for detector to yield responses as workflow outputs
                # Set output_response=False for reviewer to hide its validation output
                output_response = agent_def.role != AgentRole.REVIEWER
                executor = AgentExecutor(
                    agent,
                    id=agent_def.role,
                    output_response=output_response
                )
                self._executors[agent_def.role] = executor

                logger.info(
                    f"Created agent executor: {agent_def.role} ({agent_def.display_name}), "
                    f"output_response={output_response}"
                )
            except Exception as e:
                logger.error(
                    f"Failed to create agent {agent_def.role}: {e}",
                    exc_info=True,
                )
                raise

    async def _create_agent(self, agent_def: AgentDefinition) -> ChatAgent:
        """Create a ChatAgent from agent definition.

        Args:
            agent_def: Agent definition from configuration

        Returns:
            Configured ChatAgent instance
        """
        # Create chat client for this agent's LLM deployment
        chat_client = AzureOpenAIChatClient(
            endpoint=self.endpoint,
            deployment_name=agent_def.llm_deployment.deployment_name,
            api_version=agent_def.llm_deployment.api_version,
            credential=self._credential,
        )

        # Configure MCP tools if MCP is enabled and agent has tools configured
        tools = None
        if agent_def.allowed_tool_names and self.mcp_config:
            logger.info(
                f"Configuring MCP tools for {agent_def.role}: "
                f"url={self.mcp_config.url}, "
                f"timeout={self.mcp_config.timeout}s, "
                f"api_key={'***' if self.mcp_config.api_key else 'None'}, "
                f"allowed_tools={agent_def.allowed_tool_names}"
            )

            # Prepare headers for MCP server authentication
            headers = {}
            if self.mcp_config.api_key:
                headers["x-functions-key"] = self.mcp_config.api_key
                logger.debug("Added x-functions-key header for MCP authentication")

            # Use Agent Framework's built-in MCP support
            # The framework will connect and load tools automatically on first use
            tools = MCPStreamableHTTPTool(
                name=f"MCP_Tools_{agent_def.role}",
                url=self.mcp_config.url,
                allowed_tools=agent_def.allowed_tool_names,
                load_prompts=False,  # Disable prompt loading (not supported by this MCP server)
                request_timeout=int(self.mcp_config.timeout),  # Default timeout for all requests
                timeout=float(self.mcp_config.timeout),  # HTTP operations timeout
                sse_read_timeout=float(self.mcp_config.timeout),  # SSE read timeout (MCP uses SSE internally)
                headers=headers if headers else None,  # Azure Functions authentication header
            )

        elif agent_def.allowed_tool_names and not self.mcp_config:
            logger.warning(
                f"Agent {agent_def.role} has tool names configured "
                f"({agent_def.allowed_tool_names}) but no MCP configuration available. "
                f"Set MCP_SERVER_URL environment variable."
            )

        # Configure structured output for detector and reviewer agents
        response_format = None
        if agent_def.role == AgentRole.REVIEWER:
            logger.info(f"Configuring structured output for reviewer agent: {agent_def.role}")
            response_format = ReviewerDecision
        elif agent_def.role == AgentRole.DETECTOR:
            logger.info(f"Configuring structured output for detector agent: {agent_def.role}")
            response_format = DetectorReport

        # Create agent with configuration
        agent = ChatAgent(
            chat_client=chat_client,
            instructions=agent_def.instructions.content,
            name=agent_def.role,
            tools=tools,
            response_format=response_format,
        )

        logger.debug(
            f"Created agent '{agent_def.role}' with deployment "
            f"'{agent_def.llm_deployment.deployment_name}'"
        )

        return agent

    async def _build_workflow(self) -> None:
        """Build the workflow graph from configuration using WorkflowBuilder.

        Constructs a workflow by connecting agent executors based on the edges
        defined in the configuration.
        """
        logger.info("Building workflow from configuration...")

        # Create workflow builder
        builder = WorkflowBuilder()

        # Set start agent executor
        start_role = self.config.workflow.start_role
        if start_role not in self._executors:
            raise ValueError(
                f"Start role '{start_role}' not found in initialized executors. "
                f"Available: {list(self._executors.keys())}"
            )

        start_executor = self._executors[start_role]
        builder.set_start_executor(start_executor)
        logger.info(f"Set workflow start executor: {start_role}")

        # Add edges based on configuration
        for edge in self.config.workflow.edges:
            from_executor = self._executors.get(edge.from_role)
            to_executor = self._executors.get(edge.to_role)

            if not from_executor:
                logger.error(
                    f"Edge from_role '{edge.from_role}' not found in executors"
                )
                continue

            if not to_executor:
                logger.error(
                    f"Edge to_role '{edge.to_role}' not found in executors"
                )
                continue

            builder.add_edge(from_executor, to_executor)
            logger.info(f"Added workflow edge: {edge.from_role} -> {edge.to_role}")

        # Build the workflow
        workflow = builder.build()
        logger.info(
            f"Workflow built with {len(self._executors)} executors "
            f"and {len(self.config.workflow.edges)} edges"
        )

        return workflow

    def get_agent(self, role: str) -> ChatAgent:
        """Retrieve agent by role name.

        Args:
            role: Agent role identifier from configuration

        Returns:
            ChatAgent instance for the specified role

        Raises:
            KeyError: If role not found or agent not initialized

        Example:
            >>> from agent_app.models import AgentRole
            >>> detector = service.get_agent(AgentRole.DETECTOR)
            >>> result = await detector.run("Analyze anomaly...")
        """
        if role not in self._agents:
            raise KeyError(
                f"Agent with role '{role}' not found. "
                f"Available roles: {list(self._agents.keys())}"
            )
        return self._agents[role]

    def get_workflow(self):
        """Get the built workflow instance.

        Returns:
            Built workflow instance from WorkflowBuilder

        Raises:
            RuntimeError: If workflow not initialized

        Example:
            >>> workflow = service.get_workflow()
            >>> events = workflow.run_stream("Analyze...")
        """
        if not self._workflow:
            raise RuntimeError(
                "Workflow not initialized. Call _initialize() or use async context manager."
            )
        return self._workflow

    def list_agent_roles(self) -> list[str]:
        """List all initialized agent roles.

        Returns:
            List of agent role identifiers

        Example:
            >>> roles = service.list_agent_roles()
            >>> print(roles)
            ['detector', 'reviewer', 'finalizer']
        """
        return list(self._agents.keys())

    def get_agent_metadata(self, role: str) -> AgentDefinition:
        """Get agent definition metadata for a role.

        Args:
            role: Agent role identifier

        Returns:
            AgentDefinition with configuration details

        Raises:
            KeyError: If role not found
        """
        role_index = self.config.role_index()
        if role not in role_index:
            raise KeyError(f"Role '{role}' not found in configuration")
        return role_index[role]

    async def run_workflow(
        self, prompt: str
    ) -> Tuple[Optional[DetectorReport], Optional["AgentInteraction"]]:
        """Execute workflow with the given prompt and capture execution trace.

        Args:
            prompt: Input prompt to start the workflow

        Returns:
            Tuple of (detector_report, agent_interaction_trace)
            - detector_report: Structured DetectorReport from the workflow, or None if no output
            - agent_interaction_trace: Detailed trace of agent communication and tool calls,
              or None if tracing is unavailable

        Example:
            >>> report, trace = await service.run_workflow(
            ...     "Analyze anomaly ANOM1 at site-001"
            ... )
            >>> print(f"Anomaly detected: {report.anomaly_detected}")
            >>> print(f"Captured {len(trace.messages)} messages")
        """
        workflow = await self._build_workflow()

        logger.info(f"Running workflow with prompt: {prompt[:100]}...")

        # Capture workflow start time for accurate duration measurement
        from datetime import datetime
        workflow_start = datetime.utcnow()

        try:
            # Execute workflow and retrieve complete result
            # Note: ChatAgent executors do not emit WorkflowOutputEvent in stream,
            # therefore run() method is used to return WorkflowRunResult with get_outputs()
            result = await workflow.run(prompt)

            # Calculate total workflow execution duration
            workflow_end = datetime.utcnow()
            workflow_duration_ms = int((workflow_end - workflow_start).total_seconds() * 1000)

            logger.info(
                f"Workflow completed with state: {result.get_final_state()}, "
                f"total events: {len(result)}"
            )

            # Extract outputs from result
            outputs = result.get_outputs()

            if not outputs:
                logger.warning(
                    f"No workflow outputs produced. Workflow reached "
                    f"{result.get_final_state()} with {len(result)} events. "
                    f"Config: {self.config.config_name} v{self.config.config_version}"
                )

                return None, None

            # Get the last output (final result from detector after all review cycles)
            final_output = outputs[-1]

            # Extract execution trace early so we can return it even if output validation fails
            interaction_trace = None
            try:
                tracer = WorkflowTracer()
                interaction_trace = tracer.trace_workflow_result(
                    result=result,
                    initial_prompt=prompt,
                    interaction_id=f"workflow_{result.get_final_state()}_{len(result)}",
                    workflow_duration_ms=workflow_duration_ms  # Provide measured workflow duration
                )
                logger.info(
                    f"Captured interaction trace: {len(interaction_trace.messages)} messages, "
                    f"{interaction_trace.total_tokens or 'unknown'} tokens"
                )

            except Exception as trace_error:
                logger.error(
                    f"Failed to capture interaction trace: {trace_error}. "
                    f"Config: {self.config.config_name} v{self.config.config_version}",
                    exc_info=True
                )
                interaction_trace = None

            # Validate that output has the expected structure
            if not hasattr(final_output, 'value'):
                logger.error(
                    f"Workflow output has unexpected structure - missing 'value' attribute. "
                    f"Output type: {type(final_output)}. "
                    f"Config: {self.config.config_name} v{self.config.config_version}"
                )
                return None, interaction_trace

            # Extract the detector report from the output value
            detector_report = final_output.value

            # Validate that the detector returned a DetectorReport
            if not isinstance(detector_report, DetectorReport):
                logger.error(
                    f"Detector did not return DetectorReport. Got type: {type(detector_report)}. "
                    f"Expected DetectorReport with anomaly_detected and report fields. "
                    f"Config: {self.config.config_name} v{self.config.config_version}"
                )
                return None, interaction_trace

            logger.info(
                f"Workflow produced structured DetectorReport: "
                f"anomaly_detected={detector_report.anomaly_detected}"
            )

            return detector_report, interaction_trace

        except Exception as workflow_error:
            logger.error(
                f"Workflow execution failed. Config: {self.config.config_name} "
                f"v{self.config.config_version}, Error: {workflow_error}",
                exc_info=True
            )
            raise

    async def close(self) -> None:
        """Clean up resources including credential, agents, and workflow."""
        logger.info("Closing AgentOrchestrationService")

        # Close async context stack
        await self._stack.aclose()

        # Clean up credential if it was created (synchronous close)
        if self._credential is not None and hasattr(self._credential, "close"):
            try:
                if callable(self._credential.close):
                    self._credential.close()
                    logger.debug("Credential closed")
            except Exception as cleanup_error:
                logger.warning(f"Failed to close credential: {cleanup_error}")

        # Clear references
        self._agents.clear()
        self._executors.clear()
        self._credential = None
        self._initialized = False

        logger.debug("Service closed successfully")
