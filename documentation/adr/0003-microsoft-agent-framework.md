# Use Microsoft Agent Framework for Agentic System Orchestration

- Status: accepted
- Deciders: Development Team
- Date: 2025-10-09

Technical Story: Selection of orchestration framework for building multi-agent systems in the ADS
Anomaly Detection project

## Context and Problem Statement

The project requires a robust framework for building, orchestrating, and deploying AI agents to handle
anomaly detection workflows. We need a solution that supports multi-agent collaboration, provides
enterprise-grade observability, integrates with Azure AI services, and offers flexibility for both
local development and cloud deployment.

Key requirements:

- Multi-agent orchestration with graph-based workflows
- Support for Python (primary development language for this project)
- Enterprise-grade observability and tracing capabilities
- Integration with Azure AI Foundry and Azure OpenAI
- Support for Model Context Protocol (MCP) for tool integration
- Local development with path to production deployment
- Open-source framework with active Microsoft support

## Decision Drivers

- **Enterprise Readiness**: Framework must provide production-grade reliability, security, and
  governance features required for regulated environments
- **Azure Integration**: Seamless integration with Azure AI Foundry, Azure OpenAI, and other Azure
  services already in use
- **Multi-Agent Support**: Native support for building and orchestrating multiple specialized agents
- **Observability**: Built-in telemetry, tracing, and debugging capabilities using industry standards
  (OpenTelemetry)
- **Flexibility**: Support for local development/testing with clear path to cloud deployment
- **Microsoft Support**: Backed by Microsoft with active development and enterprise support
- **Open Source**: Open-source framework enabling customization and community contributions
- **Tool Integration**: Support for MCP and other tool integration standards
- **Developer Experience**: Clear documentation, samples, and developer tooling

## Considered Options

1. **Microsoft Agent Framework** - Unified framework converging AutoGen and Semantic Kernel
1. **Semantic Kernel** - Microsoft's enterprise-grade AI orchestration framework
1. **LangChain/LangGraph** - Popular open-source framework for building agent workflows

## Decision Outcome

Chosen option: **"Microsoft Agent Framework"**, because it provides:

- **Unified Enterprise Solution**: Converges AutoGen (research-grade multi-agent) and Semantic Kernel
  (enterprise foundations) into a single commercial-grade framework
- **Native Azure Integration**: First-class support for Azure AI Foundry, Azure OpenAI Responses, and
  Azure authentication (Managed Identity, Azure CLI)
- **Graph-Based Workflows**: Built-in workflow engine with streaming, checkpointing,
  human-in-the-loop, and time-travel debugging capabilities
- **Production-Grade Observability**: Native OpenTelemetry integration for distributed tracing,
  monitoring, and debugging across multi-agent systems
- **MCP Integration**: Native support for Model Context Protocol enabling dynamic tool connections
- **Local-to-Cloud Path**: Experiment locally with seamless deployment to Azure AI Foundry with
  built-in durability and compliance
- **Active Development**: Currently in public preview with active Microsoft investment and roadmap
- **Python Support**: Full Python SDK (`agent-framework` package) with comprehensive documentation
- **DevUI**: Interactive developer UI for testing and debugging workflows
- **Open Source**: MIT licensed with active community and contribution opportunities

### Positive Consequences

- **Reduced Complexity**: Single framework eliminates need for integrating multiple libraries
- **Azure Alignment**: Native integration reduces custom authentication and deployment code
- **Future-Proof**: Microsoft's strategic investment ensures long-term support and feature development
- **Enterprise Trust**: Built-in governance, observability, and compliance features address trust gaps
- **Developer Productivity**: DevUI, comprehensive samples, and documentation accelerate development
- **Interoperability**: Agent2Agent (A2A) protocol enables collaboration with other agent platforms
- **Flexible Tool Integration**: MCP support allows dynamic tool connections without code changes
- **Migration Path**: Clear migration guides from both AutoGen and Semantic Kernel if needed

### Negative Consequences

- **Preview Status**: Framework is currently in public preview (not GA), meaning potential breaking
  changes
- **Learning Curve**: New framework requires team to learn new abstractions and patterns
- **Ecosystem Maturity**: Smaller ecosystem compared to more established frameworks like LangChain
- **Microsoft Dependency**: Heavy reliance on Microsoft's roadmap and strategic direction
- **Pre-release Installation**: Requires `--pre` flag for pip installation, indicating pre-release
  status

## Pros and Cons of the Options

### Microsoft Agent Framework

| Good/Bad | Reason |
|----------|--------|
| Good | it converges two proven technologies (AutoGen + Semantic Kernel) into unified framework |
| Good | it provides native Azure AI Foundry integration with managed deployment |
| Good | it includes built-in OpenTelemetry observability for multi-agent tracing |
| Good | it supports graph-based workflows with checkpointing and time-travel debugging |
| Good | it enables local experimentation with clear path to production deployment |
| Good | it supports MCP for dynamic tool integration |
| Good | it's backed by Microsoft with enterprise support and active development |
| Good | it includes DevUI for interactive testing and debugging |
| Bad | it's currently in public preview with potential API changes |
| Bad | it has a smaller community and ecosystem compared to LangChain |
| Bad | it requires learning new framework-specific abstractions |

### Semantic Kernel

| Good/Bad | Reason |
|----------|--------|
| Good | it provides enterprise-grade AI orchestration with Microsoft support |
| Good | it has native Azure integration and authentication patterns |
| Good | it supports plugin-based extensibility for tools and skills |
| Good | it's production-ready with stable API and enterprise adoption |
| Good | it has comprehensive documentation and samples |
| Bad | it lacks native graph-based workflow capabilities |
| Bad | Agent Framework now supersedes it with better multi-agent support |
| Bad | it doesn't include built-in DevUI for workflow visualization |

### LangChain/LangGraph

| Good/Bad | Reason |
|----------|--------|
| Good | it has large community and extensive ecosystem of integrations |
| Good | it provides proven multi-agent orchestration patterns |
| Good | it has mature documentation and many third-party resources |
| Good | it supports multiple LLM providers out of the box |
| Bad | it has less native Azure integration compared to Agent Framework |
| Bad | observability requires additional setup and configuration |
| Bad | deployment to Azure requires custom infrastructure and monitoring |
| Bad | it lacks built-in workflow checkpointing and time-travel debugging |
| Bad | it's not specifically optimized for Azure AI Foundry workflows |

## Links

- [Microsoft Agent Framework GitHub](https://github.com/microsoft/agent-framework)
- [Azure Blog: Introducing Microsoft Agent Framework](https://azure.microsoft.com/en-us/blog/introducing-microsoft-agent-framework/)
- [Agent Framework Documentation](https://learn.microsoft.com/en-us/agent-framework/)
- [Azure AI Foundry](https://azure.microsoft.com/en-us/products/ai-foundry)
- Related ADR: [0001-use-madr-format.md](0001-use-madr-format.md)
