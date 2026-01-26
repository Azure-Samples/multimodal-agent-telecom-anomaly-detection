# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Tests for agent orchestration service."""

import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

from agent_app.models.agent_config import (
    AgentConfiguration,
    AgentDefinition,
    AgentStatus,
    InstructionBlock,
    InstructionFormat,
    LLMDeploymentConfig,
    RuntimeLimits,
    WorkflowConfig,
    WorkflowEdge,
)
from agent_app.models.detector_report import DetectorReport
from agent_app.services.agent_orchestration_service import AgentOrchestrationService


@pytest.fixture
def sample_agent_config():
    """Create sample agent configuration for testing."""
    return AgentConfiguration(
        config_name="test-config",
        config_version="1.0.0",
        description="Test configuration",
        created_at_utc=datetime.utcnow(),
        updated_at_utc=datetime.utcnow(),
        checksum="sha256:" + "a" * 64,
        agents=[
            AgentDefinition(
                agent_id="detector-001",
                display_name="Detector Agent",
                role="detector",
                status=AgentStatus.ACTIVE,
                llm_deployment=LLMDeploymentConfig(
                    deployment_name="gpt-4",
                    api_version="2024-10-21",
                ),
                instructions=InstructionBlock(
                    format=InstructionFormat.TEXT,
                    content="You are a detector agent.",
                    version="1.0",
                ),
                allowed_tool_names=["get_data", "analyze"],
                runtime_limits=RuntimeLimits(
                    max_tokens=1000,
                    max_tool_invocations=5,
                    max_concurrent_tools=2,
                    timeout_seconds=30,
                ),
            ),
            AgentDefinition(
                agent_id="reviewer-001",
                display_name="Reviewer Agent",
                role="reviewer",
                status=AgentStatus.ACTIVE,
                llm_deployment=LLMDeploymentConfig(
                    deployment_name="gpt-4",
                    api_version="2024-10-21",
                ),
                instructions=InstructionBlock(
                    format=InstructionFormat.TEXT,
                    content="You are a reviewer agent.",
                    version="1.0",
                ),
                allowed_tool_names=["review"],
                runtime_limits=RuntimeLimits(
                    max_tokens=1000,
                    max_tool_invocations=5,
                    max_concurrent_tools=2,
                    timeout_seconds=30,
                ),
            ),
            AgentDefinition(
                agent_id="inactive-001",
                display_name="Inactive Agent",
                role="inactive",
                status=AgentStatus.INACTIVE,
                llm_deployment=LLMDeploymentConfig(
                    deployment_name="gpt-4",
                    api_version="2024-10-21",
                ),
                instructions=InstructionBlock(
                    format=InstructionFormat.TEXT,
                    content="Inactive agent.",
                    version="1.0",
                ),
                allowed_tool_names=[],
                runtime_limits=RuntimeLimits(
                    max_tokens=1000,
                    max_tool_invocations=5,
                    max_concurrent_tools=2,
                    timeout_seconds=30,
                ),
            ),
        ],
        workflow=WorkflowConfig(
            start_role="detector",
            edges=[
                WorkflowEdge(from_role="detector", to_role="reviewer"),
            ],
        ),
    )


@pytest.fixture
def mock_chat_client():
    """Create mock Azure OpenAI chat client."""
    mock_client = MagicMock()
    return mock_client


@pytest.fixture
def mock_credential():
    """Create mock Azure credential."""
    mock_cred = MagicMock()
    mock_cred.close = MagicMock()
    return mock_cred


class TestAgentOrchestrationServiceInit:
    """Tests for AgentOrchestrationService initialization."""

    @patch("agent_app.services.agent_orchestration_service.AzureCliCredential")
    @patch("agent_app.services.agent_orchestration_service.AzureOpenAIChatClient")
    @patch("agent_app.services.agent_orchestration_service.ChatAgent")
    @pytest.mark.asyncio
    async def test_init_with_explicit_params(
        self, mock_agent_class, mock_client_class, mock_cred_class, sample_agent_config
    ):
        """Test initialization with explicit parameters."""
        mock_cred_class.return_value = MagicMock()
        mock_client_class.return_value = MagicMock()
        mock_agent = AsyncMock()
        mock_agent_class.return_value = mock_agent

        service = AgentOrchestrationService(
            config=sample_agent_config,
            endpoint="https://test.openai.azure.com",
            api_version="2024-10-21",
            use_default_credential=False,
        )

        # Initialize the service async
        await service._initialize()

        assert service.endpoint == "https://test.openai.azure.com"
        assert service.api_version == "2024-10-21"
        assert not service.use_default_credential
        assert len(service._agents) == 2  # Only active agents

        await service.close()

    @patch("agent_app.services.agent_orchestration_service.AzureCliCredential")
    @patch("agent_app.services.agent_orchestration_service.AzureOpenAIChatClient")
    @patch("agent_app.services.agent_orchestration_service.ChatAgent")
    @pytest.mark.asyncio
    async def test_init_with_env_vars(
        self, mock_agent_class, mock_client_class, mock_cred_class, sample_agent_config, monkeypatch
    ):
        """Test initialization with environment variables."""
        monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://env.openai.azure.com")
        monkeypatch.setenv("AZURE_OPENAI_API_VERSION", "2024-12-01")

        mock_cred_class.return_value = MagicMock()
        mock_client_class.return_value = MagicMock()
        mock_agent = AsyncMock()
        mock_agent_class.return_value = mock_agent

        service = AgentOrchestrationService(config=sample_agent_config)
        await service._initialize()

        assert service.endpoint == "https://env.openai.azure.com"
        assert service.api_version == "2024-12-01"

        await service.close()

    @patch("agent_app.services.agent_orchestration_service.AzureCliCredential")
    def test_init_missing_endpoint(self, mock_cred_class, sample_agent_config):
        """Test initialization fails without endpoint."""
        mock_cred_class.return_value = MagicMock()

        with pytest.raises(ValueError, match="Azure OpenAI endpoint not configured"):
            AgentOrchestrationService(config=sample_agent_config)

    @patch("agent_app.services.agent_orchestration_service.DefaultAzureCredential")
    @patch("agent_app.services.agent_orchestration_service.AzureOpenAIChatClient")
    @patch("agent_app.services.agent_orchestration_service.ChatAgent")
    @pytest.mark.asyncio
    async def test_init_with_default_credential(
        self, mock_agent_class, mock_client_class, mock_cred_class, sample_agent_config
    ):
        """Test initialization with DefaultAzureCredential."""
        mock_cred_class.return_value = MagicMock()
        mock_client_class.return_value = MagicMock()
        mock_agent = AsyncMock()
        mock_agent_class.return_value = mock_agent

        service = AgentOrchestrationService(
            config=sample_agent_config,
            endpoint="https://test.openai.azure.com",
            use_default_credential=True,
        )
        await service._initialize()

        assert service.use_default_credential
        mock_cred_class.assert_called_once()

        await service.close()

    @patch("agent_app.services.agent_orchestration_service.AzureCliCredential")
    @patch("agent_app.services.agent_orchestration_service.AzureOpenAIChatClient")
    @patch("agent_app.services.agent_orchestration_service.ChatAgent")
    @pytest.mark.asyncio
    async def test_init_only_active_agents(
        self, mock_agent_class, mock_client_class, mock_cred_class, sample_agent_config
    ):
        """Test that only active agents are initialized."""
        mock_cred_class.return_value = MagicMock()
        mock_client_class.return_value = MagicMock()
        mock_agent = AsyncMock()
        mock_agent_class.return_value = mock_agent

        service = AgentOrchestrationService(
            config=sample_agent_config,
            endpoint="https://test.openai.azure.com",
        )
        await service._initialize()

        # Should have 2 active agents (detector, reviewer), not inactive
        assert len(service._agents) == 2
        assert "detector" in service._agents
        assert "reviewer" in service._agents
        assert "inactive" not in service._agents

        await service.close()


class TestAgentOrchestrationServiceFromConfigFile:
    """Tests for creating service from config file."""

    @patch("agent_app.services.agent_orchestration_service.load_agent_config")
    @patch("agent_app.services.agent_orchestration_service.AzureCliCredential")
    @patch("agent_app.services.agent_orchestration_service.AzureOpenAIChatClient")
    @patch("agent_app.services.agent_orchestration_service.ChatAgent")
    @pytest.mark.asyncio
    async def test_from_config_file(
        self, mock_agent_class, mock_client_class, mock_cred_class, mock_load, sample_agent_config
    ):
        """Test creating service from config file."""
        mock_load.return_value = sample_agent_config
        mock_cred_class.return_value = MagicMock()
        mock_client_class.return_value = MagicMock()
        mock_agent = AsyncMock()
        mock_agent_class.return_value = mock_agent

        service = await AgentOrchestrationService.from_config_file(
            config_path="test_config.json",
            endpoint="https://test.openai.azure.com",
        )

        mock_load.assert_called_once_with("test_config.json")
        assert service.config == sample_agent_config

        await service.close()


class TestAgentOrchestrationServiceAgentAccess:
    """Tests for agent retrieval and access methods."""

    @patch("agent_app.services.agent_orchestration_service.AzureCliCredential")
    @patch("agent_app.services.agent_orchestration_service.AzureOpenAIChatClient")
    @patch("agent_app.services.agent_orchestration_service.ChatAgent")
    @pytest.mark.asyncio
    async def test_get_agent_success(
        self, mock_agent_class, mock_client_class, mock_cred_class, sample_agent_config
    ):
        """Test successful agent retrieval."""
        mock_cred_class.return_value = MagicMock()
        mock_client_class.return_value = MagicMock()
        mock_agent = AsyncMock()
        mock_agent_class.return_value = mock_agent

        service = AgentOrchestrationService(
            config=sample_agent_config,
            endpoint="https://test.openai.azure.com",
        )
        await service._initialize()

        agent = service.get_agent("detector")
        assert agent is not None

        await service.close()

    @patch("agent_app.services.agent_orchestration_service.AzureCliCredential")
    @patch("agent_app.services.agent_orchestration_service.AzureOpenAIChatClient")
    @patch("agent_app.services.agent_orchestration_service.ChatAgent")
    @pytest.mark.asyncio
    async def test_get_agent_not_found(
        self, mock_agent_class, mock_client_class, mock_cred_class, sample_agent_config
    ):
        """Test agent retrieval with invalid role."""
        mock_cred_class.return_value = MagicMock()
        mock_client_class.return_value = MagicMock()
        mock_agent = AsyncMock()
        mock_agent_class.return_value = mock_agent

        service = AgentOrchestrationService(
            config=sample_agent_config,
            endpoint="https://test.openai.azure.com",
        )
        await service._initialize()

        with pytest.raises(KeyError, match="Agent with role 'nonexistent' not found"):
            service.get_agent("nonexistent")

        await service.close()

    @patch("agent_app.services.agent_orchestration_service.AzureCliCredential")
    @patch("agent_app.services.agent_orchestration_service.AzureOpenAIChatClient")
    @patch("agent_app.services.agent_orchestration_service.ChatAgent")
    @pytest.mark.asyncio
    async def test_list_agent_roles(
        self, mock_agent_class, mock_client_class, mock_cred_class, sample_agent_config
    ):
        """Test listing all agent roles."""
        mock_cred_class.return_value = MagicMock()
        mock_client_class.return_value = MagicMock()
        mock_agent = AsyncMock()
        mock_agent_class.return_value = mock_agent

        service = AgentOrchestrationService(
            config=sample_agent_config,
            endpoint="https://test.openai.azure.com",
        )
        await service._initialize()

        roles = service.list_agent_roles()
        assert len(roles) == 2
        assert "detector" in roles
        assert "reviewer" in roles

        await service.close()

    @patch("agent_app.services.agent_orchestration_service.AzureCliCredential")
    @patch("agent_app.services.agent_orchestration_service.AzureOpenAIChatClient")
    @patch("agent_app.services.agent_orchestration_service.ChatAgent")
    @pytest.mark.asyncio
    async def test_get_agent_metadata(
        self, mock_agent_class, mock_client_class, mock_cred_class, sample_agent_config
    ):
        """Test getting agent metadata."""
        mock_cred_class.return_value = MagicMock()
        mock_client_class.return_value = MagicMock()
        mock_agent = AsyncMock()
        mock_agent_class.return_value = mock_agent

        service = AgentOrchestrationService(
            config=sample_agent_config,
            endpoint="https://test.openai.azure.com",
        )

        metadata = service.get_agent_metadata("detector")
        assert metadata.agent_id == "detector-001"
        assert metadata.display_name == "Detector Agent"


class TestAgentOrchestrationServiceWorkflow:
    """Tests for workflow navigation and execution."""

    @patch("agent_app.services.agent_orchestration_service.AzureCliCredential")
    @patch("agent_app.services.agent_orchestration_service.AzureOpenAIChatClient")
    @patch("agent_app.services.agent_orchestration_service.ChatAgent")
    @patch("agent_app.services.agent_orchestration_service.WorkflowBuilder")
    @pytest.mark.asyncio
    async def test_run_workflow_complete(
        self, mock_builder_class, mock_agent_class, mock_client_class, mock_cred_class, sample_agent_config
    ):
        """Test complete workflow execution."""
        mock_cred_class.return_value = MagicMock()
        mock_client_class.return_value = MagicMock()
        mock_agent = AsyncMock()
        mock_agent_class.return_value = mock_agent

        # Mock WorkflowBuilder and workflow
        mock_builder = MagicMock()
        mock_workflow = AsyncMock()
        mock_result = MagicMock()

        # Mock output object with DetectorReport as value (matches real workflow behavior)
        mock_detector_report = DetectorReport(
            anomaly_detected=True,
            anomaly_detected_reasoning="Test anomaly detected based on criteria.",
            report="# Anomaly Detection Report\n\nTest report content"
        )
        mock_output = MagicMock()
        mock_output.value = mock_detector_report
        mock_result.get_outputs.return_value = [mock_output]
        mock_result.get_final_state.return_value = "completed"
        mock_result.__len__.return_value = 5
        mock_workflow.run.return_value = mock_result
        mock_builder.build.return_value = mock_workflow
        mock_builder_class.return_value = mock_builder

        service = AgentOrchestrationService(
            config=sample_agent_config,
            endpoint="https://test.openai.azure.com",
        )
        await service._initialize()

        detector_report, interaction_trace = await service.run_workflow("Test prompt")

        # Verify output is a DetectorReport with correct structure
        assert isinstance(detector_report, DetectorReport)
        assert detector_report.anomaly_detected is True
        assert "Test report content" in detector_report.report

        # Verify trace was captured
        assert interaction_trace is not None
        assert interaction_trace.framework.value == "agent_framework"
        assert len(interaction_trace.messages) >= 1  # At least user message

        mock_workflow.run.assert_called_once_with("Test prompt")

        await service.close()

    @patch("agent_app.services.agent_orchestration_service.AzureCliCredential")
    @patch("agent_app.services.agent_orchestration_service.AzureOpenAIChatClient")
    @patch("agent_app.services.agent_orchestration_service.ChatAgent")
    @patch("agent_app.services.agent_orchestration_service.WorkflowBuilder")
    @pytest.mark.asyncio
    async def test_run_workflow_missing_value_attribute(
        self, mock_builder_class, mock_agent_class, mock_client_class, mock_cred_class, sample_agent_config
    ):
        """Test workflow returns trace even when output has no value attribute."""
        mock_cred_class.return_value = MagicMock()
        mock_client_class.return_value = MagicMock()
        mock_agent = AsyncMock()
        mock_agent_class.return_value = mock_agent

        # Mock WorkflowBuilder and workflow
        mock_builder = MagicMock()
        mock_workflow = AsyncMock()
        mock_result = MagicMock()

        # Mock output without value attribute (invalid structure)
        mock_output = "Plain string output without value attribute"
        mock_result.get_outputs.return_value = [mock_output]
        mock_result.get_final_state.return_value = "completed"
        mock_result.__len__.return_value = 5
        mock_workflow.run.return_value = mock_result
        mock_builder.build.return_value = mock_workflow
        mock_builder_class.return_value = mock_builder

        service = AgentOrchestrationService(
            config=sample_agent_config,
            endpoint="https://test.openai.azure.com",
        )
        await service._initialize()

        detector_report, interaction_trace = await service.run_workflow("Test prompt")

        # Verify detector_report is None (invalid output)
        assert detector_report is None

        # Verify trace was still captured
        assert interaction_trace is not None
        assert interaction_trace.framework.value == "agent_framework"
        assert len(interaction_trace.messages) >= 1

        await service.close()

    @patch("agent_app.services.agent_orchestration_service.AzureCliCredential")
    @patch("agent_app.services.agent_orchestration_service.AzureOpenAIChatClient")
    @patch("agent_app.services.agent_orchestration_service.ChatAgent")
    @patch("agent_app.services.agent_orchestration_service.WorkflowBuilder")
    @pytest.mark.asyncio
    async def test_run_workflow_invalid_detector_report_type(
        self, mock_builder_class, mock_agent_class, mock_client_class, mock_cred_class, sample_agent_config
    ):
        """Test workflow returns trace even when value is not a DetectorReport."""
        mock_cred_class.return_value = MagicMock()
        mock_client_class.return_value = MagicMock()
        mock_agent = AsyncMock()
        mock_agent_class.return_value = mock_agent

        # Mock WorkflowBuilder and workflow
        mock_builder = MagicMock()
        mock_workflow = AsyncMock()
        mock_result = MagicMock()

        # Mock output with value but wrong type (not DetectorReport)
        mock_output = MagicMock()
        mock_output.value = {"anomaly_detected": True, "report": "Plain dict"}
        mock_result.get_outputs.return_value = [mock_output]
        mock_result.get_final_state.return_value = "completed"
        mock_result.__len__.return_value = 5
        mock_workflow.run.return_value = mock_result
        mock_builder.build.return_value = mock_workflow
        mock_builder_class.return_value = mock_builder

        service = AgentOrchestrationService(
            config=sample_agent_config,
            endpoint="https://test.openai.azure.com",
        )
        await service._initialize()

        detector_report, interaction_trace = await service.run_workflow("Test prompt")

        # Verify detector_report is None (wrong type)
        assert detector_report is None

        # Verify trace was still captured
        assert interaction_trace is not None
        assert interaction_trace.framework.value == "agent_framework"
        assert len(interaction_trace.messages) >= 1

        await service.close()


class TestAgentOrchestrationServiceCleanup:
    """Tests for resource cleanup."""

    @patch("agent_app.services.agent_orchestration_service.AzureCliCredential")
    @patch("agent_app.services.agent_orchestration_service.AzureOpenAIChatClient")
    @patch("agent_app.services.agent_orchestration_service.ChatAgent")
    @pytest.mark.asyncio
    async def test_close(
        self, mock_agent_class, mock_client_class, mock_cred_class, sample_agent_config
    ):
        """Test cleanup closes credential."""
        mock_cred = MagicMock()
        mock_cred.close = MagicMock()
        mock_cred_class.return_value = mock_cred
        mock_client_class.return_value = MagicMock()
        mock_agent = AsyncMock()
        mock_agent_class.return_value = mock_agent

        service = AgentOrchestrationService(
            config=sample_agent_config,
            endpoint="https://test.openai.azure.com",
        )
        await service._initialize()

        await service.close()

        mock_cred.close.assert_called_once()
        assert len(service._agents) == 0
        assert len(service._executors) == 0

    @patch("agent_app.services.agent_orchestration_service.AzureCliCredential")
    @patch("agent_app.services.agent_orchestration_service.AzureOpenAIChatClient")
    @patch("agent_app.services.agent_orchestration_service.ChatAgent")
    @pytest.mark.asyncio
    async def test_context_manager(
        self, mock_agent_class, mock_client_class, mock_cred_class, sample_agent_config
    ):
        """Test context manager calls close."""
        mock_cred = MagicMock()
        mock_cred.close = MagicMock()
        mock_cred_class.return_value = mock_cred
        mock_client_class.return_value = MagicMock()
        mock_agent = AsyncMock()
        mock_agent_class.return_value = mock_agent

        async with AgentOrchestrationService(
            config=sample_agent_config,
            endpoint="https://test.openai.azure.com",
        ) as service:
            assert service._initialized
            assert len(service._agents) == 2

        mock_cred.close.assert_called_once()


class TestAgentOrchestrationServiceSingleton:
    """Tests for singleton pattern functionality."""

    def setup_method(self):
        """Clear singleton cache before each test."""
        AgentOrchestrationService._instances.clear()

    @patch("agent_app.services.agent_orchestration_service.AzureCliCredential")
    @patch("agent_app.services.agent_orchestration_service.AzureOpenAIChatClient")
    @patch("agent_app.services.agent_orchestration_service.ChatAgent")
    @pytest.mark.asyncio
    async def test_get_or_create_creates_new_instance(
        self, mock_agent_class, mock_client_class, mock_cred_class, sample_agent_config
    ):
        """Test get_or_create creates new instance on first call."""
        mock_cred_class.return_value = MagicMock()
        mock_client_class.return_value = MagicMock()
        mock_agent = AsyncMock()
        mock_agent_class.return_value = mock_agent

        service1 = await AgentOrchestrationService.get_or_create(
            config=sample_agent_config,
            endpoint="https://test.openai.azure.com",
        )

        assert service1 is not None
        assert service1._initialized
        assert len(service1._agents) == 2

        await service1.close()

    @patch("agent_app.services.agent_orchestration_service.AzureCliCredential")
    @patch("agent_app.services.agent_orchestration_service.AzureOpenAIChatClient")
    @patch("agent_app.services.agent_orchestration_service.ChatAgent")
    @pytest.mark.asyncio
    async def test_get_or_create_reuses_instance(
        self, mock_agent_class, mock_client_class, mock_cred_class, sample_agent_config
    ):
        """Test get_or_create returns same instance on subsequent calls."""
        mock_cred_class.return_value = MagicMock()
        mock_client_class.return_value = MagicMock()
        mock_agent = AsyncMock()
        mock_agent_class.return_value = mock_agent

        service1 = await AgentOrchestrationService.get_or_create(
            config=sample_agent_config,
            endpoint="https://test.openai.azure.com",
        )
        service2 = await AgentOrchestrationService.get_or_create(
            config=sample_agent_config,
            endpoint="https://test.openai.azure.com",
        )

        assert service1 is service2
        assert id(service1) == id(service2)

        await service1.close()

    @patch("agent_app.services.agent_orchestration_service.AzureCliCredential")
    @patch("agent_app.services.agent_orchestration_service.AzureOpenAIChatClient")
    @patch("agent_app.services.agent_orchestration_service.ChatAgent")
    def test_initialize_sync_creates_instance(
        self, mock_agent_class, mock_client_class, mock_cred_class, sample_agent_config
    ):
        """Test initialize_sync creates and caches instance synchronously."""
        mock_cred_class.return_value = MagicMock()
        mock_client_class.return_value = MagicMock()
        mock_agent = AsyncMock()
        mock_agent_class.return_value = mock_agent

        # Should not raise exception
        AgentOrchestrationService.initialize_sync(
            config=sample_agent_config,
            endpoint="https://test.openai.azure.com",
        )

        # Verify instance is cached
        service = AgentOrchestrationService.get_cached(config=sample_agent_config)
        assert service is not None
        assert service._initialized

    @patch("agent_app.services.agent_orchestration_service.AzureCliCredential")
    @patch("agent_app.services.agent_orchestration_service.AzureOpenAIChatClient")
    @patch("agent_app.services.agent_orchestration_service.ChatAgent")
    def test_initialize_sync_is_idempotent(
        self, mock_agent_class, mock_client_class, mock_cred_class, sample_agent_config
    ):
        """Test initialize_sync can be called multiple times safely."""
        mock_cred_class.return_value = MagicMock()
        mock_client_class.return_value = MagicMock()
        mock_agent = AsyncMock()
        mock_agent_class.return_value = mock_agent

        AgentOrchestrationService.initialize_sync(
            config=sample_agent_config,
            endpoint="https://test.openai.azure.com",
        )
        service1 = AgentOrchestrationService.get_cached(config=sample_agent_config)

        # Call again - should not create new instance
        AgentOrchestrationService.initialize_sync(
            config=sample_agent_config,
            endpoint="https://test.openai.azure.com",
        )
        service2 = AgentOrchestrationService.get_cached(config=sample_agent_config)

        assert service1 is service2

    def test_get_cached_returns_none_when_not_initialized(self, sample_agent_config):
        """Test get_cached returns None when service not initialized."""
        service = AgentOrchestrationService.get_cached(config=sample_agent_config)
        assert service is None

    @patch("agent_app.services.agent_orchestration_service.AzureCliCredential")
    @patch("agent_app.services.agent_orchestration_service.AzureOpenAIChatClient")
    @patch("agent_app.services.agent_orchestration_service.ChatAgent")
    def test_get_cached_returns_instance_after_init(
        self, mock_agent_class, mock_client_class, mock_cred_class, sample_agent_config
    ):
        """Test get_cached returns instance after initialization."""
        mock_cred_class.return_value = MagicMock()
        mock_client_class.return_value = MagicMock()
        mock_agent = AsyncMock()
        mock_agent_class.return_value = mock_agent

        AgentOrchestrationService.initialize_sync(
            config=sample_agent_config,
            endpoint="https://test.openai.azure.com",
        )

        service = AgentOrchestrationService.get_cached(config=sample_agent_config)
        assert service is not None
        assert service._initialized
        assert len(service._agents) == 2

    @patch("agent_app.services.agent_orchestration_service.AzureCliCredential")
    @patch("agent_app.services.agent_orchestration_service.AzureOpenAIChatClient")
    @patch("agent_app.services.agent_orchestration_service.ChatAgent")
    def test_different_configs_create_different_instances(
        self, mock_agent_class, mock_client_class, mock_cred_class, sample_agent_config
    ):
        """Test different configurations create separate cached instances."""
        mock_cred_class.return_value = MagicMock()
        mock_client_class.return_value = MagicMock()
        mock_agent = AsyncMock()
        mock_agent_class.return_value = mock_agent

        # Create config with different name
        config2 = sample_agent_config.model_copy(deep=True)
        config2.config_name = "different-config"

        AgentOrchestrationService.initialize_sync(
            config=sample_agent_config,
            endpoint="https://test.openai.azure.com",
        )
        AgentOrchestrationService.initialize_sync(
            config=config2,
            endpoint="https://test.openai.azure.com",
        )

        service1 = AgentOrchestrationService.get_cached(config=sample_agent_config)
        service2 = AgentOrchestrationService.get_cached(config=config2)

        assert service1 is not None
        assert service2 is not None
        assert service1 is not service2
