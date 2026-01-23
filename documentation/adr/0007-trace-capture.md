# 7. Agent Execution Trace Capture Using WorkflowTracer Pattern

- Status: accepted
- Deciders: Development Team
- Date: 2025-11-04

Technical Story: Issue #14 - Expose agentic communication and tool calling to enable evaluation framework to measure
agent behavior.

## Context and Problem Statement

The evaluation framework requires detailed traces of agent executions to measure performance systematically. This
includes conversation history, token usage, and tool invocations. The agent endpoint must capture and expose this
execution data in a structured format compatible with the evaluation framework.

## Decision Drivers

- Must integrate with existing Microsoft Agent Framework implementation
- Need structured trace data compatible with evaluation framework requirements
- Should capture conversation messages, token usage, and execution timing
- Must be backward compatible with existing API responses
- Framework API constraints limit accessible data
- Type safety required while avoiding circular dependencies
- Must maintain project independence between agent_app and experimentation_cli

## Considered Options

1. WorkflowTracer pattern using get_outputs() API
1. Custom event streaming and parsing
1. Direct framework event iteration and filtering

## Decision Outcome

Chosen option: "WorkflowTracer pattern using get_outputs() API", because it provides the cleanest integration with
Microsoft Agent Framework's recommended API while maintaining separation of concerns and type safety.

### Positive Consequences

- Clean service class abstraction (WorkflowTracer) separates trace extraction logic
- Uses framework's official get_outputs() API for stable, forward-compatible implementation
- Type-safe with Optional[Any] avoiding circular import issues
- Backward compatible (agent_interaction field is optional in AnomalyResponse)
- Comprehensive test coverage (16 unit tests, 5 integration tests)
- Maintains architectural independence between agent_app and experimentation_cli components
- Ensures evaluation framework compatibility through standardized data schema

### Negative Consequences

- get_outputs() API limitations prevent capturing detailed tool call execution traces
- Cost calculation not available from framework (total_cost always None)
- Cannot access internal event-level details (tool_calls arrays remain empty)
- Metadata limited to basic execution information (final_state, event_count)

## Pros and Cons of the Options

### WorkflowTracer pattern using get_outputs()

Uses WorkflowRunResult.get_outputs() to extract final workflow outputs and metadata, constructs AgentInteraction
from available data.

- Good, because uses official framework API (stable, documented)
- Good, because clean separation of concerns (single-responsibility tracer class)
- Good, because type-safe implementation with Optional[Any] for cross-package references
- Good, because easy to test (simple mock structure)
- Good, because backward compatible (optional field in response)
- Bad, because get_outputs() doesn't provide event-level tool call details
- Bad, because framework doesn't expose cost calculation
- Bad, because limited metadata (only what get_outputs() provides)

### Custom event streaming and parsing

Implement custom event listener to capture all workflow events and parse tool invocations.

- Good, because could potentially capture more detailed execution data
- Good, because more control over what data is extracted
- Bad, because requires understanding framework's internal event model
- Bad, because tightly coupled to framework's event structure (fragile to changes)
- Bad, because complex implementation and testing
- Bad, because event streaming API may not be publicly documented
- Bad, because no guarantee framework exposes all needed details via events

### Direct framework event iteration and filtering

Iterate WorkflowRunResult events directly and filter for relevant data.

- Good, because direct access to event stream
- Bad, because get_outputs() supersedes direct event iteration (framework recommendation)
- Bad, because events may contain internal implementation details not meant for external use
- Bad, because harder to maintain as framework evolves
- Bad, because testing requires mocking complex event structures

## Implementation Details

### AgentInteraction Model

Created `src/agent_app/src/agent_app/models/agent_interaction.py`:

- Defines `AgentInteraction`, `AgentMessage`, `MessageRole`, `ToolCall`, and supporting enums
- Implements local data model following standardized schema
- Enables architectural independence while maintaining evaluation framework compatibility

### WorkflowTracer Class

Created `src/agent_app/src/agent_app/services/workflow_tracer.py`:

- `trace_workflow_result()`: Main entry point accepting WorkflowRunResult
- `_parse_workflow_events()`: Extracts outputs using get_outputs()
- `_add_user_message()`, `_add_assistant_message()`: Build conversation history
- Returns populated AgentInteraction model from local agent_app.models

### Service Integration

Modified `AgentOrchestrationService.run_workflow()`:

- Changed return signature to `Tuple[str, Optional[AgentInteraction]]`
- Instantiates WorkflowTracer and captures trace before returning
- Returns both output text and interaction trace

### API Response

Extended `AnomalyResponse` model:

- Added `agent_interaction: Optional[Any] = None` field
- Used Optional[Any] to avoid circular imports (agent_app → experimentation_cli)

Updated anomaly endpoint:

- Unpacks tuple from run_workflow()
- Includes trace in response when available

### Testing Strategy

Unit tests (`tests/agent_app/services/test_workflow_tracer.py`):

- 16 tests covering all WorkflowTracer functionality
- Mock WorkflowRunResult.get_outputs() for controlled testing
- Test edge cases (empty results, special characters, token capture)

Integration tests (`tests/agent_app/routes/test_anomaly.py`):

- 5 tests verifying end-to-end trace exposure
- Test missing trace handling, JSON serialization
- Verify service integration and error scenarios

## Known Limitations

Due to Microsoft Agent Framework API constraints:

1. **total_cost**: Always None (framework doesn't expose; would require manual token × pricing calculation)
1. **tool_calls**: Always empty (get_outputs() provides final outputs only, not event-level execution details)
1. **metadata**: Limited to basic info (final_state, event_count; no prompt/completion token breakdown)

These limitations are documented in user-facing README and design documentation.

## Links

- Refined by agent-design.md "Agent Execution Trace Capture" section
- Implements standardized AgentInteraction schema for evaluation framework compatibility
- Related to [ADR-0003](0003-use-microsoft-agent-framework.md) (Microsoft Agent Framework adoption)
- Related to [ADR-0004](0004-use-pydantic-for-data-validation.md) (Pydantic data models)
