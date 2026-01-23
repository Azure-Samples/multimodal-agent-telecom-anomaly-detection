# Use Azure Python Function Apps for MCP Server Hosting

- Status: proposed
- Deciders: [Team / Project Maintainers]
- Date: 2025-10-07

Technical Story: Select a hosting platform for the Model Context Protocol (MCP) server
component that balances scalability, cost-effectiveness, and developer experience.

## Context and Problem Statement

The `mcp_app` component needs to be deployed as a server that can handle MCP tool call requests from AI agents
in order to more efficiently discover and use external data sources and tools. We need a hosting solution that
supports Python 3.10, provides HTTP endpoints, scales based on demand, and integrates well with the Azure
ecosystem for potential future expansion. How should we host the MCP server logic?

## Decision Drivers

- **Python 3.10 support** - Must support our primary Python version
- **Serverless/auto-scaling** - Pay-per-use model to minimize costs during experimentation
- **Development velocity** - Fast iteration and deployment cycles
- **Azure ecosystem integration** - Align with existing and planned cloud infrastructure
- **Protocol support** - Must handle HTTP connections
- **Monitoring and observability** - Built-in logging and metrics for debugging

## Considered Options

- Azure Python Function Apps + MCP extension
- Azure Container Apps
- Azure App Service (Web Apps)
- Self-hosted on Azure VMs

## Decision Outcome

We've decided to proceed with
[Python Azure Functions and its MCP extension](https://learn.microsoft.com/en-us/azure/azure-functions/functions-bindings-mcp?pivots=programming-language-python).
It provides the best balance of serverless scalability, built-in Azure integration, and low operational overhead
for our experimentation phase. The MCP extension makes it simple to define new MCP tools and expose them
according to the protocol using the existing Python Functions code conventions, and the Azure Functions runtime
simplifies the actual protocol implementation and hosting considerations. The
[Flex Consumption](https://learn.microsoft.com/en-us/azure/azure-functions/flex-consumption-plan) plan ensures
cost-efficiency during low-traffic periods while maintaining the ability to scale, but could be updated to a
higher tier in the future.

Note that the Azure Functions MCP extension is currently in **public preview** - since we're in early phases of
this project and taking more of an exploratory/POC approach, this is likely an acceptable risk.

### Example tool definition

The extension makes it possible to expose individual functions as tools on the MCP server via the
`mcpToolTrigger` (currently available via the `generic_trigger` decorator). The tool argument metadata specifies
how the tools should be called and will be advertised to MCP clients as part of the protocol; it can be
explicitly defined via the `toolProperties` field. For more details, see the
[Azure documentation](https://learn.microsoft.com/en-us/azure/azure-functions/functions-bindings-mcp?pivots=programming-language-python).

```python
@app.generic_trigger(
    arg_name="context",
    type="mcpToolTrigger",
    toolName="hello_mcp",
    description="Hello world.",
    toolProperties="[]",
)
def hello_mcp(context) -> None:
    """
    A simple function that returns a greeting message.

    Args:
        context: The trigger context (not used in this function).

    Returns:
        str: A greeting message.
    """
    return "Hello I am MCPTool!"
```

Note that the `host.json` file also needs to include the extension bundle reference:

```json
"extensionBundle": {
  "id": "Microsoft.Azure.Functions.ExtensionBundle.Experimental",
  "version": "[4.*, 5.0.0)"
}
```

### Authentication / Authorization

When deployed to an Azure Function App, the remote server is secured with
[function keys](https://learn.microsoft.com/en-us/azure/azure-functions/functions-bindings-mcp?pivots=programming-language-python#connect-to-your-mcp-server)
out of the box.

The recommended pattern for adding additional authorization if needed is to layer Azure API Management as a
gateway in front of Functions and leverage Microsoft Entra credentials -
[this sample repo](https://github.com/Azure-Samples/remote-mcp-apim-functions-python) has more details.

### Mounting storage

Linux Azure Functions also offers the option to
[mount a file share](https://learn.microsoft.com/en-us/azure/azure-functions/storage-considerations?tabs=azure-cli#mount-file-shares)
to allow the functions to access data using local filesystem access without incurring the cost/latency of calling
out to blob storage.

## Hosting options comparison

### Azure Python Function Apps (Flex Consumption Plan) + MCP extension

Azure Functions is a serverless compute service that runs event-driven code without needing to manage infrastructure.

| Pros | Cons |
|------|------|
| Serverless model eliminates infrastructure management | Cold starts can introduce 1-3 second latency |
| Consumption pricing is cost-effective for variable/low traffic | Execution timeout limits may constrain operations |
| Python 3.10 is fully supported | MCP extension is currently in public preview |
| Supports streamable HTTP endpoints | |
| Used on prior enterprise project | |

#### Azure Functions hosting plan tiers

While the **Flex Consumption plan** is recommended for initial deployment, Azure Functions also offers higher-tier
plans that may become necessary as requirements evolve:

**Premium Plan** - Provides pre-warmed instances to eliminate cold starts, extended execution time (up to 60
minutes), and VNet integration. Consider upgrading when cold start latency becomes problematic for user experience
or when longer-running operations exceed the 10-minute Consumption limit.

**Dedicated (App Service) Plan** - Runs on dedicated VMs with predictable pricing and full VM access. Best suited
when compute usage is consistently high enough that per-execution pricing becomes more expensive than fixed monthly
costs, or when specific VM features (custom images, RDP access) are required.

All plans support the same programming model and can be changed without code modifications. For current project
needs (experimentation phase with variable/low traffic), the Flex Consumption plan provides optimal
cost-to-performance ratio.

For more information, see the documentation on
[Azure Functions hosting options](https://learn.microsoft.com/en-us/azure/azure-functions/functions-scale).

### Azure Container Apps

Managed container hosting with automatic scaling and built-in service mesh.

| Pros | Cons |
|------|------|
| Full container flexibility (any runtime, dependencies) | Requires container image building and registry management |
| No cold starts with minimum replica count | More complex deployment pipeline than Functions |
| Supports long-running processes and background tasks | Higher baseline cost even with scale-to-zero |
| | Potential overkill for simple HTTP endpoint hosting |

### Azure App Service (Web Apps)

Traditional platform-as-a-service web hosting with always-on instances.

| Pros | Cons |
|------|------|
| No cold starts - always-warm instances | Always-on pricing is less cost-effective for low traffic |
| Familiar web framework deployment (Flask, FastAPI) | Requires manual scaling configuration |
| | More infrastructure management than serverless options |

### Self-hosted on Azure VMs

Deploy MCP server on virtual machines with full control.

| Pros | Cons |
|------|------|
| Complete control over environment and configuration | Requires manual infrastructure provisioning and management |
| No platform limitations on execution time or resources | Responsible for OS patching, security, and monitoring |
| | Highest operational overhead |
| | Least cost-effective for variable traffic patterns |
| | Slowest deployment and iteration cycles |

## Links

- [Azure Functions Python Developer Guide](https://docs.microsoft.com/azure/azure-functions/functions-reference-python)
  - [Azure Functions MCP extension docs](https://learn.microsoft.com/en-us/azure/azure-functions/functions-bindings-mcp?pivots=programming-language-python)
- [Model Context Protocol Specification](https://github.com/modelcontextprotocol/specification)
