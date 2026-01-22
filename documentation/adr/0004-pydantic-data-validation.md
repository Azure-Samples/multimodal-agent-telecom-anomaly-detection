# Use Pydantic for Data Validation and Modeling

- Status: accepted
- Deciders: Development Team
- Date: 2025-10-09

Technical Story: Selection of data validation and modeling approach for the ADS Anomaly Detection
project

## Context and Problem Statement

The project requires a robust solution for data validation, serialization, and type safety across
multiple components (agent_app, mcp_app, experimentation_cli). We need to decide between Python's
built-in dataclasses and Pydantic for defining data models, configuration objects, API schemas, and
validation logic.

Key requirements:

- Runtime data validation with clear error messages
- Type safety and IDE support
- JSON serialization/deserialization
- Configuration management (YAML, JSON, environment variables)
- API request/response validation
- Schema generation for documentation
- Performance acceptable for production workloads
- Integration with Azure Functions and FastAPI (if used)

## Decision Drivers

- **Runtime Validation**: Must validate data at runtime, not just static type checking
- **Error Messages**: Clear, actionable validation errors for debugging and user feedback
- **Serialization**: Easy conversion to/from JSON, YAML, and other formats
- **Azure Integration**: Compatible with Azure Functions, Azure OpenAI SDK, and other Azure services
- **Configuration**: Support for loading configuration from multiple sources (files, env vars)
- **Schema Generation**: Ability to generate JSON Schema for API documentation
- **Developer Experience**: Good IDE support, intuitive API, minimal boilerplate
- **Ecosystem**: Wide adoption and integration with popular libraries
- **Performance**: Acceptable overhead for validation operations

## Considered Options

1. **Pydantic** - Data validation library using Python type annotations
1. **Dataclasses** - Python's built-in data class decorator (3.7+)
1. **attrs** - Third-party library for class generation with validation

## Decision Outcome

Chosen option: **"Pydantic"**, because it provides:

- **Runtime Validation**: Automatic validation of data types, constraints, and custom validators at
  runtime
- **Clear Error Messages**: Detailed validation errors with field paths and human-readable messages
- **JSON Schema**: Built-in JSON Schema generation for API documentation and OpenAPI specs
- **Serialization**: Native support for JSON, dict, and custom serialization formats
- **Settings Management**: `BaseSettings` for environment variable and configuration file loading
- **Type Safety**: Full type annotation support with IDE autocomplete and static type checking
- **Azure Compatibility**: Works seamlessly with Azure Functions, Azure OpenAI SDK, and FastAPI
- **Ecosystem Integration**: Native integration with FastAPI, LangChain, Agent Framework, and many
  other libraries
- **Performance**: V2 (Pydantic 2.x) uses Rust core for high-performance validation
- **Documentation**: Extensive documentation, examples, and community resources

### Positive Consequences

- **Data Quality**: Runtime validation catches data errors early in development and production
- **API Safety**: Request/response validation prevents invalid data from reaching business logic
- **Configuration Validation**: Environment variables and config files validated on startup
- **Documentation**: JSON Schema generation enables automatic API documentation
- **Developer Productivity**: Type hints and IDE support reduce errors and improve coding speed
- **Maintainability**: Self-documenting models with clear validation rules
- **Testing**: Easy to create valid/invalid test data with clear validation feedback
- **Framework Integration**: Native support in FastAPI, Agent Framework, and other tools

### Negative Consequences

- **Dependency**: Adds external dependency (though widely adopted and stable)
- **Learning Curve**: Team needs to learn Pydantic patterns and best practices
- **Migration**: Requires migrating any existing dataclass-based code
- **Overhead**: Slight performance overhead for validation (mitigated in Pydantic V2)

## Pros and Cons of the Options

### Pydantic

- Good, because it provides automatic runtime validation with type annotations
- Good, because it generates clear, actionable error messages with field paths
- Good, because it supports JSON Schema generation for API documentation
- Good, because it has native integration with FastAPI and other frameworks
- Good, because it supports environment variable loading via BaseSettings
- Good, because it handles complex serialization/deserialization automatically
- Good, because it has excellent performance with Rust-based V2 implementation
- Good, because it's widely adopted with large community and ecosystem
- Good, because it supports custom validators and field constraints
- Good, because it provides immutable models via `frozen=True` for safety
- Bad, because it adds an external dependency
- Bad, because it requires learning Pydantic-specific patterns
- Bad, because V1 to V2 migration may be needed for older projects

### Dataclasses

- Good, because it's built into Python standard library (no dependencies)
- Good, because it has simple, clean syntax with minimal boilerplate
- Good, because it integrates with standard library typing module
- Good, because it has zero performance overhead (no validation)
- Good, because it's familiar to most Python developers
- Bad, because it provides no runtime validation (only static type hints)
- Bad, because it requires manual serialization/deserialization logic
- Bad, because it has no built-in JSON Schema generation
- Bad, because it has no environment variable loading support
- Bad, because validation requires external libraries or custom code
- Bad, because error handling requires manual implementation

### attrs

- Good, because it provides more features than dataclasses (validators, converters)
- Good, because it has been stable and widely used for years
- Good, because it supports both slots and frozen instances
- Good, because it has good performance characteristics
- Bad, because it requires manual JSON serialization logic
- Bad, because it has no built-in JSON Schema generation
- Bad, because it has smaller ecosystem compared to Pydantic
- Bad, because it's less common in modern Python projects
- Bad, because it lacks native framework integration (FastAPI, etc.)
- Bad, because validation is less comprehensive than Pydantic

## Implementation Guidelines

### Basic Model Definition

```python
from pydantic import BaseModel, Field, field_validator
from typing import Optional


class EvaluationConfig(BaseModel):
    """Configuration for evaluation run."""
    
    dataset_name: str = Field(..., description="Name of dataset to evaluate")
    dataset_version: str = Field(..., description="Dataset version")
    evaluator_names: list[str] = Field(default_factory=list, description="Evaluators to run")
    output_path: Optional[str] = Field(None, description="Output directory for results")
    
    @field_validator('dataset_name')
    @classmethod
    def validate_dataset_name(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Dataset name cannot be empty")
        return v.strip()
```

### Settings and Configuration

```python
from pydantic_settings import BaseSettings


class AgentSettings(BaseSettings):
    """Agent application settings loaded from environment."""
    
    azure_openai_endpoint: str
    azure_openai_deployment: str
    azure_openai_api_version: str = "2024-10-01-preview"
    
    class Config:
        env_prefix = "AGENT_"  # Load from AGENT_* environment variables
        case_sensitive = False
```

### JSON Schema Generation

```python
# Generate JSON Schema for API documentation
schema = EvaluationConfig.model_json_schema()
```

### Validation in Practice

```python
# Automatic validation on instantiation
try:
    config = EvaluationConfig(
        dataset_name="",  # Invalid!
        dataset_version="1.0"
    )
except ValidationError as e:
    print(e.json())  # Clear error messages with field paths
```

## Links

- [Pydantic Documentation](https://docs.pydantic.dev/)
- [Pydantic V2 Migration Guide](https://docs.pydantic.dev/latest/migration/)
- [Python Dataclasses](https://docs.python.org/3/library/dataclasses.html)
- [attrs Documentation](https://www.attrs.org/)
- Related ADR: [0001-use-madr-format.md](0001-use-madr-format.md)
