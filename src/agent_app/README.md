# Agent App - Azure Functions

This is an Azure Functions app providing conversational AI agent endpoints with health monitoring capabilities.

## Overview

The agent_app is built using Azure Functions Python v2 programming model with a blueprint-based
architecture for clean separation of concerns.

### Components

```text
src/agent_app/
├── src/                             # Source code
│   ├── models/                      # Pydantic models for requests/responses
│   ├── routes/                      # Blueprint endpoints
│   ├── services/                    # Business logic
│   └── tools/                       # Agent tools
├── requirements.txt                 # Python dependencies
└── README.md                        # This file

tests/agent_app/
└── routes/                          # Unit tests for endpoints

documentation/api/
└── agent_app.http                   # HTTP API test file
```

## Prerequisites

1. **Python 3.10** (primary/recommended version)
1. **Azure Functions Core Tools** v4.x
   - Install: `npm install -g azure-functions-core-tools@4 --unsafe-perm true`
   - Or: Download from [Azure Functions Core Tools releases](https://github.com/Azure/azure-functions-core-tools/releases)
1. **Virtual environment** activated (`.venv`)
1. **Dependencies installed**: `task deps:install` or `task deps:install:component COMPONENT=agent_app`

## Quick Start

### 1. Set Up Configuration

Create `local.settings.json` in `src/agent_app/src/` with your Azure OpenAI credentials:

```json
{
  "IsEncrypted": false,
  "Values": {
    "FUNCTIONS_WORKER_RUNTIME": "python",
    "AzureWebJobsStorage": "",
    "AZURE_OPENAI_ENDPOINT": "https://your-endpoint.cognitiveservices.azure.com/",
    "AZURE_OPENAI_DEPLOYMENT": "your-deployment-name",
    "AZURE_OPENAI_API_VERSION": "2024-12-01-preview",
    "USE_DEFAULT_CREDENTIAL": "false",
    "LOG_LEVEL": "INFO"
  }
}
```

**Note**: `local.settings.json` is gitignored and will not be committed.

### 2. Authenticate with Azure CLI

For local development with Azure OpenAI:

```shell
az login
```

### 3. Run the Functions App

Using the Taskfile (recommended):

```shell
task func:agent_app:run
```

Or manually:

```shell
cd src/agent_app/src
func start
```

The Functions host will start on `http://localhost:7071`

### 4. Test the Endpoints

Once running, you can test the endpoints using:

#### Option 1: HTTP Test File (Recommended)

Use the REST Client extension in VS Code with the HTTP test file:

- Open `documentation/api/agent_app.http`
- Click "Send Request" above any `###` separator
- See [API Testing Guide](../../documentation/api/README.md) for details

#### Option 2: Command Line

```shell
# Test with curl
curl http://localhost:7071/api/readiness
curl http://localhost:7071/api/health

# Test anomaly endpoint
curl -X POST http://localhost:7071/api/anomaly \
  -H "Content-Type: application/json" \
  -d '{"site_id":"SITE001","anomaly_id":"ANOM1"}'
```

## Available Endpoints

### 1. Readiness Check - `/api/readiness`

**Purpose**: Simple endpoint for Kubernetes/container readiness probes

- **Method**: GET
- **Auth**: Anonymous
- **Response**:

  ```json
  {
    "status": "ready"
  }
  ```

**Example**:

```shell
curl http://localhost:7071/api/readiness
```

### 2. Health Check - `/api/health`

**Purpose**: Health monitoring endpoint

- **Method**: GET
- **Auth**: Anonymous
- **Response**:

  ```json
  {
    "status": "healthy"
  }
  ```

**Example**:

```shell
curl http://localhost:7071/api/health
```

### 3. Anomaly Detection - `/api/anomaly`

**Purpose**: Analyze anomalies using AI agent

**Method**: POST

**Auth**: Function (requires function key)

**Request Body**:

```json
{
  "site_id": "SITE001",
  "anomaly_id": "ANOM001",
  "message": "Detected unusual pattern in metrics"
}
```

**Request Fields**:

- `site_id` (required): Unique identifier for the site
- `anomaly_id` (required): Unique identifier for the anomaly
- `message` (optional): Additional context or message for the anomaly detection

**Response**:

```json
{
  "site_id": "SITE001",
  "anomaly_id": "ANOM1",
  "result": "Anomaly detected: network traffic spike at 14:30 UTC; bandwidth 300% above baseline with unknown destinations.",
  "confidence": 0.85,
  "metadata": {
    "severity": "high",
    "anomaly_type": "network_traffic_spike",
    "priority": "high",
    "recommendations": "Investigate traffic source and review firewall rules"
  },
  "agent_interaction": {
    "interaction_id": "550e8400-e29b-41d4-a716-446655440000",
    "framework": "agent_framework",
    "messages": [
      {
        "role": "user",
        "content": "Analyze anomaly ANOM001 for site SITE001",
        "timestamp": "2025-11-04T10:30:00Z",
        "agent_id": null,
        "tool_calls": [],
        "metadata": {}
      },
      {
        "role": "assistant",
        "content": "Anomaly detected: network traffic spike...",
        "timestamp": null,
        "agent_id": "anomaly_detector_agent",
        "tool_calls": [],
        "metadata": {}
      }
    ],
    "total_tokens": 1250,
    "total_cost": null,
    "duration_ms": 3450,
    "metadata": {
      "final_state": "complete",
      "event_count": 5
    }
  }
}
```

**Response Fields**:

- `site_id`: Echo of the request site_id
- `anomaly_id`: Echo of the request anomaly_id
- `result`: Detailed AI-generated analysis of the anomaly
- `confidence`: Confidence score (0.0 to 1.0)
- `metadata`: Structured metadata including severity, type, priority, and recommendations
- `agent_interaction`: (Optional) Detailed trace of the agent execution (see Agent Interaction Trace section below)

**Example**:

```shell
curl -X POST http://localhost:7071/api/anomaly \
  -H "Content-Type: application/json" \
  -d '{
    "site_id": "SITE001",
    "anomaly_id": "ANO1",
    "message": "High CPU usage detected on primary server"
  }'
```

## Agent Interaction Trace

The `/api/anomaly` endpoint now includes detailed execution traces in the `agent_interaction` field of responses. This enables evaluation frameworks to measure agent behavior, analyze conversation patterns, and track execution metrics.

### What is Captured

The `agent_interaction` object contains:

- **`interaction_id`**: Unique identifier for this execution (UUID format)
- **`framework`**: Agent framework used (currently `"agent_framework"` for Microsoft Agent Framework)
- **`messages`**: Full conversation history between user and assistant, including:
  - `role`: Message role (user, assistant, system, tool, function)
  - `content`: Message text content
  - `timestamp`: Message timestamp (when available)
  - `agent_id`: Agent that generated the message (for assistant messages)
  - `tool_calls`: List of tool invocations (currently empty - see Limitations below)
  - `metadata`: Additional message-level metadata
- **`total_tokens`**: Total token count for the execution (when available from the framework)
- **`duration_ms`**: Total execution time in milliseconds
- **`metadata`**: Additional execution metadata:
  - `final_state`: Workflow completion state (e.g., "complete", "failed")
  - `event_count`: Number of workflow events processed

### Example Agent Interaction

```json
{
  "interaction_id": "550e8400-e29b-41d4-a716-446655440000",
  "framework": "agent_framework",
  "messages": [
    {
      "role": "user",
      "content": "Analyze anomaly ANOM1 for site SITE001",
      "timestamp": "2025-11-04T10:30:00Z",
      "agent_id": null,
      "tool_calls": [],
      "metadata": {}
    },
    {
      "role": "assistant",
      "content": "Based on the anomaly data, I detected a network traffic spike...",
      "timestamp": null,
      "agent_id": "anomaly_detector_agent",
      "tool_calls": [],
      "metadata": {}
    }
  ],
  "total_tokens": 1250,
  "total_cost": null,
  "duration_ms": 3450,
  "metadata": {
    "final_state": "complete",
    "event_count": 5
  }
}
```

### Known Limitations

The current implementation has the following limitations due to Microsoft Agent Framework's API:

1. **`total_cost`**: Always `null`
   - **Reason**: The framework doesn't expose model pricing information
   - **Workaround**: Would require manual calculation using token count × model pricing rates (requires knowing the actual model behind each deployment)

1. **Tool call results**: May be incomplete
   - **Reason**: Tool results are captured from subsequent tool messages, but format depends on framework event structure
   - **Current**: Tool invocations with arguments are captured; results may not always be linked

1. **`metadata`**: Contains only basic execution information
   - **Current**: `final_state` and `event_count`
   - **Potential Enhancement**: Could include model name, temperature, prompt tokens vs completion tokens breakdown if framework exposes these details

### Use Cases

The agent interaction trace enables:

- **Evaluation Frameworks**: Measure agent performance, conversation quality, and tool usage patterns
- **Debugging**: Review full conversation history to diagnose issues
- **Analytics**: Track token usage, execution times, and success rates
- **Audit Trails**: Maintain records of agent decisions and reasoning
- **Model Comparison**: Compare different agent configurations or models

### Implementation Details

The trace is captured using the `WorkflowTracer` service class, which:

1. Iterates through `WorkflowRunResult` events to extract the complete execution trace
1. Parses `event.data.messages[]` arrays to capture all agent communication
1. Extracts tool calls from message `tool_calls` attributes
1. Constructs conversation messages (user prompt + assistant responses)
1. Captures token usage and execution metadata when available
1. Returns a structured `AgentInteraction` object conforming to the experimentation framework data model

For more technical details, see:

- `src/agent_app/src/agent_app/models/agent_interaction.py` - AgentInteraction model definition
- `src/agent_app/src/agent_app/services/workflow_tracer.py` - Trace extraction implementation
- `tests/agent_app/services/test_workflow_tracer.py` - Unit tests
- `tests/agent_app/routes/test_anomaly.py` - Integration tests

**Note:** The AgentInteraction model is defined locally in agent_app to maintain project independence.
It follows the same schema as the model in experimentation_cli for evaluation framework compatibility.

### local.settings.json

This file contains local development settings and should be placed in `src/agent_app/src/`:

```json
{
  "IsEncrypted": false,
  "Values": {
    "FUNCTIONS_WORKER_RUNTIME": "python",
    "AzureWebJobsStorage": "",
    "AZURE_OPENAI_ENDPOINT": "https://your-endpoint.cognitiveservices.azure.com/",
    "AZURE_OPENAI_DEPLOYMENT": "your-deployment-name",
    "AZURE_OPENAI_API_VERSION": "2024-12-01-preview",
    "USE_DEFAULT_CREDENTIAL": "false",
    "LOG_LEVEL": "INFO",
    "USE_JSON_LOGGING": "true",
    "APPLICATIONINSIGHTS_CONNECTION_STRING": "",
    "ENABLE_SENSITIVE_DATA": "false"
  }
}
```

**Important settings**:

- `AzureWebJobsStorage`: Set to `""` for HTTP-only functions (no storage needed)
- `USE_DEFAULT_CREDENTIAL`: Set to `"false"` for local dev (uses Azure CLI credentials)
- Azure OpenAI settings: Required for anomaly detection endpoint
- **Application Insights**: See Observability section below for telemetry configuration

**Important**: Never commit `local.settings.json` with secrets!

## Observability & Telemetry

The agent_app leverages the Microsoft Agent Framework's built-in observability features with Azure Application Insights integration for comprehensive production monitoring.

### Features

- **Structured JSON Logging**: All logs output as JSON with correlation tracking via `operation_id`
- **OpenTelemetry Integration**: Automatic tracking of agent invocations, LLM calls, and tool executions
- **Request Correlation**: Each request assigned unique `operation_id` for distributed tracing
- **Agent Execution Traces**: Complete conversation history and token usage captured for analysis
- **Workflow Events**: Custom business events for workflow lifecycle tracking

### Configuration

Set these in `local.settings.json`:

| Variable | Description | Default |
|----------|-------------|---------|
| `APPLICATIONINSIGHTS_CONNECTION_STRING` | App Insights connection string from Azure Portal | None (console exporter only) |
| `ENABLE_SENSITIVE_DATA` | Include prompts/responses in telemetry spans | `false` (recommended) |
| `USE_JSON_LOGGING` | Use structured JSON logs | `true` |
| `PYTHON_APPLICATIONINSIGHTS_ENABLE_TELEMETRY` | Prevent duplicate host-level logging | `true` (required) |

**Microsoft Agent Framework Pattern**: Observability is **always enabled** following Microsoft's recommended approach:

- **Local Development** (no connection string): Console exporter for debugging - you'll see detailed telemetry JSON in terminal output
- **Production** (connection string set): Application Insights exporter - telemetry sent to Azure Monitor

This ensures full Agent Framework auto-tracking (spans, metrics, token usage) in all environments.

**To enable Application Insights in production:**

1. Create an Application Insights resource in Azure Portal
1. Copy the connection string from **Overview > Connection String**
1. Add to `local.settings.json`: `"APPLICATIONINSIGHTS_CONNECTION_STRING": "InstrumentationKey=..."`

### Preventing Duplicate Logging in Azure Functions

When deploying to Azure Functions with Application Insights, both the Functions host and the Python worker process emit telemetry. To prevent duplicate log entries:

**Required Configuration:**

Add this to your `local.settings.json` (and Azure Function App settings):

```json
"PYTHON_APPLICATIONINSIGHTS_ENABLE_TELEMETRY": "true"
```

**Why this is needed:**

- Azure Functions host auto-instruments when `APPLICATIONINSIGHTS_CONNECTION_STRING` is set
- Our code calls `setup_observability()` which also emits telemetry via OpenTelemetry
- Without this setting: Same events logged twice in Application Insights
- With this setting: Clean telemetry from worker process only (host defers to worker)

**Environment impact:**

- **Local Development**: Not required (no duplicate logging without Application Insights connection string)
- **Production Deployment**: Essential for clean telemetry in Azure Monitor

**Reference**: [Azure Functions OpenTelemetry Documentation](https://learn.microsoft.com/en-us/azure/azure-functions/opentelemetry-howto)

### Console Logging

Console log level is set to **Warning** in `host.json` for clean local development output. Application Insights receives all telemetry (INFO+) regardless of console settings.

**Custom Events Tracked**:
- `WorkflowStarted`, `WorkflowCompleted`, `WorkflowFailed` - Workflow lifecycle with business metadata
- `AgentInteractionCompleted` - Full execution trace for evaluation framework

**Agent Framework Auto-Tracking** (no code required):
- Spans: `invoke_agent`, `chat`, `execute_tool`
- Metrics: Token usage, operation duration
- Exceptions: All unhandled errors with stack traces

### Querying Telemetry in Application Insights

```kusto
// Workflow executions by site
customEvents
| where name == "WorkflowCompleted"
| where customDimensions.site_id == "SITE001"
| project timestamp, customDimensions.anomaly_id

// Trace request by operation_id
union traces, customEvents
| where operation_Id == "550e8400-e29b-41d4-a716-446655440000"
| order by timestamp asc

// Token usage metrics
customMetrics
| where name == "gen_ai.client.token.usage"
| summarize avg(value) by bin(timestamp, 1h)
```

### Environment Variables

Set these in `local.settings.json` under the `Values` section:

| Variable | Description | Required |
|----------|-------------|----------|
| `FUNCTIONS_WORKER_RUNTIME` | Set to `python` | Yes |
| `AzureWebJobsStorage` | Storage for Functions runtime (use `""` for HTTP-only) | Yes |
| `AZURE_OPENAI_ENDPOINT` | Azure OpenAI endpoint URL | Yes (for anomaly detection) |
| `AZURE_OPENAI_DEPLOYMENT` | Azure OpenAI deployment name | Yes (for anomaly detection) |
| `AZURE_OPENAI_API_VERSION` | Azure OpenAI API version | Yes (for anomaly detection) |
| `USE_DEFAULT_CREDENTIAL` | Use Azure CLI credentials when `"false"` | No (default: `"false"`) |
| `LOG_LEVEL` | Logging level (DEBUG, INFO, WARNING, ERROR) | No (default: INFO) |
| `USE_JSON_LOGGING` | Use structured JSON logging | No (default: `"true"`) |
| `APPLICATIONINSIGHTS_CONNECTION_STRING` | Application Insights connection string | No (observability disabled if not set) |
| `ENABLE_SENSITIVE_DATA` | Enable sensitive data in telemetry | No (default: `"false"`) |

## Development Workflow

### Testing with HTTP Requests

Test the API endpoints using the REST Client extension in VS Code:

1. **Open the test file**: `documentation/api/agent_app.http`
1. **Start the Functions app**: `task func:agent_app:run`
1. **Click "Send Request"** above any `###` separator
1. **View response** in a new tab

The HTTP test file includes examples for all endpoints with various scenarios (success, validation errors, etc.).

For more information, see [API Documentation](../../documentation/api/README.md).

### Running Tests

Run unit tests for the endpoints:

```shell
# All tests
task test:quick

# Only agent_app tests
task test:quick -- tests/agent_app

# Specific test file
task test:quick -- tests/agent_app/routes/test_health.py
```

### Linting

```shell
# Python linting
task lint:python

# All linting (Python + Markdown)
task lint:all
```

### Adding New Endpoints

1. **Create a new blueprint file** in `routes/`:

   ```python
   """New endpoint blueprint."""
   
   import azure.functions as func
   
   bp = func.Blueprint()
   
   @bp.route(route="myendpoint", methods=["GET"])
   def my_endpoint(req: func.HttpRequest) -> func.HttpResponse:
       """Handle my endpoint requests."""
       return func.HttpResponse("Hello from my endpoint!", status_code=200)
   ```

1. **Register the blueprint** in the main app file

1. **Add tests** in `tests/agent_app/routes/test_myendpoint.py`

### Adding Business Logic

1. **Create service modules** in `services/`
1. **Import and use** in route handlers
1. **Add unit tests** for service logic

### Adding Agent Tools

1. **Create tool modules** in `tools/`
1. **Register with agent** in `services/agent.py`
1. **Add unit tests** for tool functionality

## Task Commands

Available task commands for agent_app:

| Command | Description |
|---------|-------------|
| `task func:agent_app:run` | Run the Functions app locally |
| `task func:agent_app:test` | Test endpoints (requires app running) |
| `task deps:install:component COMPONENT=agent_app` | Install agent_app dependencies |
| `task test:quick -- tests/agent_app` | Run agent_app unit tests |
| `task lint:python` | Lint Python code |

## Architecture

### Blueprint Pattern

The app uses Azure Functions blueprints for modular endpoint organization:

- **routes/**: Individual blueprint files, each with one or more endpoints
- **models/**: Pydantic models for request/response validation
- **services/**: Business logic and agent orchestration
- **tools/**: Agent capabilities and utilities

### Benefits

- ✅ Clean separation of concerns
- ✅ Easy to add/remove endpoints
- ✅ Testable in isolation
- ✅ Scalable architecture

## Deployment

### Azure Functions Deployment

```shell
# Deploy to Azure (requires Azure Functions app created)
cd src/agent_app/src
func azure functionapp publish <your-function-app-name>
```

### Configuration in Azure

1. Set application settings in Azure Portal
1. Use Key Vault references for secrets
1. Configure authentication/authorization
1. Set up monitoring and Application Insights

## Troubleshooting

### Functions Host Won't Start

**Problem**: Port 7071 already in use

**Solution**:

```shell
# Find process using port
netstat -ano | findstr :7071  # Windows
lsof -i :7071                 # Unix

# Kill the process and restart
```

### Import Errors

**Problem**: Module not found errors

**Solution**:

```shell
# Ensure PYTHONPATH is set correctly
# The Taskfile handles this automatically

# Or set manually:
export PYTHONPATH="$(pwd)/src/agent_app/src"  # Unix
$env:PYTHONPATH="$(pwd)/src/agent_app/src"    # PowerShell
```

### Dependencies Not Found

**Problem**: Missing packages

**Solution**:

```shell
# Reinstall dependencies
task deps:install:component COMPONENT=agent_app

# Or manually
pip install -r src/agent_app/requirements.txt
```

### local.settings.json Not Found

**Problem**: Functions host complains about missing settings

**Solution**:

```shell
# Create local.settings.json in src/agent_app/src
# See Configuration section above for template
```

## Resources

- [Azure Functions Python Developer Guide](https://learn.microsoft.com/en-us/azure/azure-functions/functions-reference-python)
- [Azure Functions Python v2 Programming Model](https://learn.microsoft.com/en-us/azure/azure-functions/functions-reference-python?tabs=asgi%2Capplication-level)
- [Azure Functions Blueprints](https://learn.microsoft.com/en-us/azure/azure-functions/functions-reference-python?tabs=asgi%2Capplication-level#blueprints)
- [Debugging Guide](./DEBUGGING.md) - VS Code debugging setup
