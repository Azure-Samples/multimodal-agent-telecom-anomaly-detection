# Experimentation Framework Design <!-- omit in toc -->

## Table of Contents <!-- omit in toc -->

- [Overview](#overview)
- [Design Goals](#design-goals)
- [System Architecture](#system-architecture)
  - [Component Overview](#component-overview)
- [Core Components](#core-components)
  - [1. Orchestrator](#1-orchestrator)
  - [2. Execution Layer](#2-execution-layer)
  - [3. Azure Foundry Integration](#3-azure-foundry-integration)
  - [4. Storage Structure (Managed by Azure Foundry)](#4-storage-structure-managed-by-azure-foundry)
- [Extensibility Model](#extensibility-model)
  - [Custom Evaluators](#custom-evaluators)
    - [Evaluator Structure](#evaluator-structure)
    - [Implementation File (Python)](#implementation-file-python)
    - [Local Evaluator Execution](#local-evaluator-execution)
    - [Evaluator Interface Contract](#evaluator-interface-contract)
    - [Best Practices](#best-practices)
    - [Evaluator Implementation Open Questions](#evaluator-implementation-open-questions)
- [Data Flow](#data-flow)
- [CLI Interface](#cli-interface)
- [Configuration Schema](#configuration-schema)
- [Data Model](#data-model)
  - [Dataset Structure](#dataset-structure)
  - [DataModelRow Structure](#datamodelrow-structure)
    - [Architectural Decision: Agent Interaction Placement](#architectural-decision-agent-interaction-placement)
    - [When NOT to include agent\_interaction](#when-not-to-include-agent_interaction)
    - [Design Rationale](#design-rationale)
    - [Minimal Example (only required field)](#minimal-example-only-required-field)
    - [Flexible Input Example (data can be in any shape)](#flexible-input-example-data-can-be-in-any-shape)
    - [Full Evaluation Structure (after processing)](#full-evaluation-structure-after-processing)
  - [Agent Interaction Structure](#agent-interaction-structure)
  - [Tool Call Details](#tool-call-details)
  - [Conversation History](#conversation-history)
  - [Evaluation Result Structure](#evaluation-result-structure)
  - [Supported Enumerations](#supported-enumerations)
- [Open Questions](#open-questions)
  - [Technical Decisions](#technical-decisions)
  - [Integration Decisions](#integration-decisions)

## Overview

![Experimentation Framework Design](./assets/evaluation-framework-design.drawio.png)

This document outlines the design for an extensible CLI-based experimentation platform for evaluating
AI agents and models. The framework enables data scientists to run evaluations locally or as Azure
AML jobs, register custom evaluators and metrics, and track results in a centralized leaderboard.

## Design Goals

1. **Extensibility**: Support custom evaluators defined outside the core project and registered to Azure Foundry
1. **Flexibility**: Run evaluations locally or as AML jobs
1. **Modularity**: Clear separation between orchestration, evaluation, and storage concerns
1. **Reproducibility**: Track datasets, experiments, and evaluation runs systematically
1. **User Experience**: Simple CLI interface for common workflows

## System Architecture

### Component Overview

The system consists of three primary layers:

1. **Orchestrator Layer**: CLI entry point for running evaluations locally or as AML jobs
1. **Execution Layer**: Custom agent/model logic that processes inputs and generates outputs
   - User-defined agents, models, or processing logic
   - Can be local scripts, modules, or endpoints
   - Consumes dataset rows and produces outputs for evaluation
1. **Azure Foundry Layer**: Cloud-based evaluation services that encapsulate storage
   - Evaluators: Registered custom and built-in evaluation logic
   - Datasets: Managed dataset storage and versioning
   - Leaderboard: Results tracking and comparison
   - AI Red Teaming: Security and safety evaluation
   - Storage: Persistent storage for datasets, artifacts, and experiment results (managed by Foundry)

## Core Components

### 1. Orchestrator

**Purpose**: Coordinates the evaluation workflow from dataset loading to result registration.
Can run locally or as an Azure Machine Learning (AML) job for scalable cloud execution.

**Responsibilities**:

- Load dataset from storage or local filesystem
- Execute evaluation endpoint or local script via Execution Layer
- Run evaluation logic (invoke evaluator)
- Register results with Azure Foundry
- Push metrics to leaderboard

**Execution Modes**:

- **Local Mode**: Run as standalone Python script on developer machine
- **AML Job Mode**: Run as AML job for scalable cloud execution

**Implementation Questions**:

- How should the orchestrator handle authentication to Azure services?
  - A: Use Managed Identity or Foundry Connections as much as possible.
- What retry/error handling strategy should be used for cloud service calls?
  - A: Implement exponential backoff for retries and log failures for later analysis.
- How does the orchestrator communicate with the Execution Layer (function calls, REST API, message queue)?
  - A: The orchestrator will communicate with the Execution Layer via REST API calls.
- Should the orchestrator support parallel execution across dataset rows?
  - A: For now, there is no plan to create an asynchronous/batch processing capability.

### 2. Execution Layer

**Purpose**: Execute user-defined custom logic (agents, models, processing pipelines) to generate
outputs from dataset inputs. This layer represents the system under evaluation.

**Responsibilities**:

- Accept dataset rows as input (via function call, API request, or file)
- Execute custom agent/model logic to process inputs
- Generate outputs (predictions, responses, decisions)
- Optionally capture execution metadata (latency, token usage, tool calls, conversation history)
- Return results to Orchestrator for evaluation

**Supported Execution Types**:

- **Module/Function**: Python module with callable function/method
- **Script**: Standalone Python script that reads input and writes output
- **Endpoint**: REST API endpoint (local or remote)

**Configuration Example**:

```yaml
executable:
  type: "module"
  path: "my_agent.processing"
  processor: "process_input"
  config:
    model_name: "gpt-4"
    temperature: 0.7
    max_tokens: 1000
```

**Implementation Questions**:

- Should the execution layer support asynchronous/batch processing?
  - A: For now, there is no plan to create an asynchronous/batch processing capability.
- How should execution failures be handled (retry, skip, fail entire run)?
  - A: Implement exponential backoff for retries and log failures for later analysis.
- How should execution layer capture and return agent interactions and tool calls?
  - A: The processor should handle some light weight post processing to get the results.
- Should the execution layer support streaming outputs?
  - A: Yes, it's possible, but the processor should wait for the streaming results to finish

### 3. Azure Foundry Integration

**Purpose**: Leverage Azure's AI evaluation infrastructure for evaluators, dataset management, and
storage. Foundry encapsulates all storage concerns, providing a unified interface for data access.

**Components**:

- **Evaluators**: Registered custom and built-in evaluation logic applied to agent/model outputs
- **Datasets**: Managed dataset storage, versioning, and artifact management
- **Leaderboard**: Results tracking and comparison across experiments
- **AI Red Teaming**: Security and safety evaluation module

**Implementation Questions**:

- What authentication/authorization model should be used?
  - A: Use Azure Active Directory (AAD) for user authentication and role-based access control (RBAC) for authorization.

### 4. Storage Structure (Managed by Azure Foundry)

**Purpose**: Organize datasets and experimental results in a structured hierarchy. Storage is
encapsulated within Azure Foundry, which provides managed access to datasets, artifacts, and results.

**Dataset Format Requirements**:

- **Format**: JSONL (JSON Lines) - one JSON object per line
- **Required Field**: Each row must have an `id` field for unique identification
- **Schema**: Flexible - data can be in any shape beyond the `id` requirement
- **Organization**: Data will typically be organized by site ID, but the structure does not matter
  - Common pattern: datasets grouped by site/location for testing controlled environments
  - Structure is not enforced - organize data in whatever way makes sense for your use case
- **Example Row**:

```jsonl
{"id": "row-001", "prompt": "What is the weather?", "expected_output": "sunny", "metadata": {}}
{"id": "row-002", "prompt": "Hello", "expected_output": "Hi there!", "metadata": {"context": "greeting"}}
{"id": "row-003", "prompt": "Translate to French", "expected_output": "Bonjour", "metadata": {}}
{"id": "row-004", "prompt": "Check status", "expected_output": "OK", "metadata": {"site_id": "site-123"}}
{"id": "row-005", "prompt": "Analyze", "expected_output": "result", "metadata": {"site_id": "site-456", "location": "NYC"}}
```

**Dataset Artifacts**:

Artifacts provide additional context for evaluation runs to ensure repeatable results in controlled
environments. Artifacts can include:

- **Documents**: PDF, Word, text files that provide context (policies, manuals, reference documents)
- **Images**: Screenshots, diagrams, charts used in multimodal evaluations
- **Data files**: CSV, JSON, or other structured data for reference
- **Configuration files**: Environment-specific settings or parameters
- **Any supplementary materials**: Audio files, videos, or other context needed for evaluation

Artifacts are stored alongside the dataset and can be referenced by evaluation runs to maintain
consistency and reproducibility.

**Azure Foundry Storage Structure** (Current Implementation):

The framework uses Azure AI Foundry's dataset API for managed storage. All datasets and experiment
results are stored as versioned datasets in Foundry.

**Input Dataset Structure** (uploaded via `upload-dataset` command):

```text
Azure Foundry Dataset: <dataset-name>@<version>
├── metadata.json          # Auto-generated: dataset info, tags, artifact metadata
├── data.jsonl             # User-provided: dataset rows (required)
└── artifacts/             # User-provided: optional supporting files
    ├── document-001.pdf
    ├── image-001.png
    ├── reference-data.csv
    └── context-file.json
```

**Experiment Result Dataset Structure** (auto-uploaded after evaluation):

```text
Azure Foundry Dataset: <dataset-name>-<version>:<experiment-id>
├── metadata.json          # Auto-generated: Foundry dataset metadata
├── data.jsonl             # Auto-generated: evaluation results (flattened metrics)
└── artifacts/             # Auto-generated: experiment metadata and outputs
    ├── dataset.json       # Source dataset reference, experiment metadata
    ├── rows.jsonl         # Full evaluation results with all metrics
    ├── summary.json       # Experiment summary (config, evaluators, execution info)
    ├── <config>.yaml      # Original YAML configuration file
    └── <other-files>      # Additional experiment output files
```

**Local Storage Structure** (experiment outputs before upload):

```text
experiment_results/
└── <dataset-name>/
    └── <version>/
        └── <experiment-id>/
            ├── summary.json
            ├── config.yaml (copy)
            └── <evaluator-outputs>
```

**Key Implementation Details**:

1. **Naming Conventions**:
   - Input datasets: `<name>@<version>` (e.g., `sample@0.0.2`)
   - Result datasets: `<name>-<version>:<experiment-id>` (e.g., `sample-0-0-2:exp_ABC123`)
   - Version dots replaced with dashes for Azure compatibility (0.0.2 → 0-0-2)

1. **Evaluation Upload Tags** (for traceability in Azure AI Foundry):
   - `experiment_id`: Unique experiment identifier
   - `dataset_name`: Source dataset name
   - `dataset_version`: Source dataset version  
   - `runner`: Execution mode (currently "local")
   - `result_dataset`: Combined identifier (e.g., "sample-0-0-2:exp_ABC123")

1. **Artifact Handling**:
   - Input artifacts: Uploaded with dataset, available during evaluation
   - Result artifacts: Include experiment metadata, config, and output files
   - Auto-download: Missing datasets auto-download from Foundry during evaluation

**Artifact Storage Implementation Status**:

| Feature | Status | Notes |
|---------|--------|-------|
| Upload artifacts with dataset | ✅ Implemented | Via `--artifacts-dir` flag in `upload-dataset` command |
| Download artifacts with dataset | ✅ Implemented | Auto-downloaded to `artifacts/` subdirectory |
| Artifact versioning | ✅ Implemented | Artifacts stored in versioned Foundry datasets |
| Reference artifacts in rows | ⚠️ Supported | `artifact_refs` field supported but not enforced |
| Global `get_artifact()` helper | ❌ Not implemented | Processor artifact injection pattern pending |
| Result dataset artifacts | ✅ Enhanced | Includes dataset.json, rows.jsonl, summary.json, config YAML |

**Questions & Decisions**:

- What metadata should be captured in `metadata.json` and `config.json`?
  - A: `metadata.json` auto-generated by Foundry. Custom metadata in `artifacts/dataset.json` and `artifacts/summary.json`.
- Should large datasets be split into multiple JSONL files (e.g., one per site)?
  - A: No, keep all in one file for now.
- How should artifacts be referenced in the dataset rows (file paths, URIs, inline)?
  - A: Optional `artifact_refs` field in rows. Full DI pattern for loaders pending.
- Should artifacts be versioned alongside datasets in Foundry?
  - A: Yes, artifacts stored in same versioned dataset.
- How are artifacts accessed during evaluation runs via AML Job (download, streaming, mount)?
  - A: Datasets will be mounted when AML job mode implemented.
- Can local datasets be uploaded to Foundry for managed storage?
  - A: Yes, fully implemented via `upload-dataset` command.

## Extensibility Model

### Custom Evaluators

**Purpose**: Allow users to define domain-specific evaluation logic outside the core framework and
register them with Azure Foundry for use in evaluations.

**Execution Model**: Custom evaluators run **locally** within the evaluation framework. They are
dynamically loaded from Python modules and instantiated at runtime. No registration to Azure Foundry
is required for the current implementation.

**Note**: In future iterations, evaluators may optionally be registered to Azure Foundry for
centralized management, versioning, and sharing across teams.

#### Evaluator Structure

Custom evaluators are simple Python classes or functions. No additional configuration files are required.

```text
evaluators/
└── response_length.py         # Implementation logic
```

**Structure Requirements**:
- Python file with evaluator class or function
- Dependencies managed through the main project requirements

#### Implementation File (Python)

The Python file contains the core evaluation logic. It should define a callable function or class
that accepts evaluation inputs and returns results.

**Simple Example** (`response_length.py`):

```python
"""Simple response length evaluator."""

from typing import Dict, Any


class ResponseLengthEvaluator:
    """Evaluates if response length is within acceptable range.
    
    This is a minimal example showing the basic structure of a custom evaluator.
    It checks if the response length falls within min/max bounds.
    """

    def __init__(self):
        """Initialize the evaluator."""
        pass

    def __call__(
        self,
        *,
        response: str,
        min_length: int = 10,
        max_length: int = 500,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Evaluate response length.

        Args:
            response: The model's generated response
            min_length: Minimum acceptable length (characters)
            max_length: Maximum acceptable length (characters)
            **kwargs: Additional arguments (ignored)

        Returns:
            Dictionary containing:
            - score: 1.0 if within range, 0.0 otherwise
            - passed: Boolean indicating if length is acceptable
            - actual_length: The actual response length
            - reasoning: Explanation of the evaluation
        """
        actual_length = len(response)
        within_range = min_length <= actual_length <= max_length
        
        if within_range:
            reasoning = f"Response length {actual_length} is within range [{min_length}, {max_length}]"
        else:
            if actual_length < min_length:
                reasoning = f"Response too short: {actual_length} < {min_length}"
            else:
                reasoning = f"Response too long: {actual_length} > {max_length}"
        
        return {
            "score": 1.0 if within_range else 0.0,
            "passed": within_range,
            "actual_length": actual_length,
            "reasoning": reasoning
        }
```

**Key Requirements**:

- Must be callable (function or class with `__call__` method)
- Type hints for all parameters and return values
- Comprehensive docstrings (Google style)
- Return structured results (dict with consistent keys: `score`, `passed`, reasoning/notes)
- Handle edge cases gracefully (empty inputs, None values, type mismatches)

#### Local Evaluator Execution

Evaluators run **locally** and are referenced directly by their Python module and class path.
No registration to Azure Foundry is required for the initial implementation.

**Evaluator Reference Format**:

```text
<module_path>:<ClassName>
```

**Example References**:

```text
evaluators.response_length:ResponseLengthEvaluator
evaluators.relevance:RelevanceEvaluator
my_package.custom_eval:CustomEvaluator
```

**Using Evaluator Class References in Configuration**:

```yaml
evaluators:
  - name: "response_length"
    module: "evaluators.response_length"
    class: "ResponseLengthEvaluator"
    parameters:
      min_length: 10
      max_length: 500
  - name: "relevance"
    module: "evaluators.relevance"
    class: "RelevanceEvaluator"
    parameters:
      threshold: 0.85
```

**Implementation Details**:

- Evaluators are loaded dynamically using Python's import system
- The orchestrator imports the specified module and instantiates the class
- Each evaluator instance is called with the appropriate input data
- Results are collected and stored in the flattened format: `<EvaluatorName>.<metric>`

**Future: Azure Foundry Registration**:

In future iterations, evaluators may be registered to Azure Foundry for:
- Centralized evaluator management and versioning
- Sharing evaluators across teams
- Cloud-based evaluation execution
- Integration with Azure AI services

When Foundry registration is implemented, evaluators will use Azure ML model IDs:

```text
azureml://locations/<region>/workspaces/<workspace-id>/models/<evaluator-name>/versions/<version>
```

#### Evaluator Interface Contract

All custom evaluators must implement the following contract:

**Input Requirements**:

- Accept inputs as defined in `flow.flex.yaml`
- Handle missing or malformed inputs gracefully
- Support optional parameters with sensible defaults

**Output Requirements**:

- Return structured dict/object matching `flow.flex.yaml` outputs

**Error Handling**:

- Raise clear exceptions for invalid inputs
- Log warnings for edge cases
- Return error status in output dict when appropriate

#### Best Practices

1. **Modularity**: Keep evaluation logic separate from infrastructure code
1. **Documentation**: Comprehensive docstrings and inline comments
1. **Validation**: Validate inputs before processing
1. **Error Handling**: Graceful degradation, never crash silently
1. **Versioning**: Increment versions for any logic changes
1. **Testing**: Unit tests for all evaluation paths
1. **Performance**: Optimize for batch evaluation scenarios
1. **Reproducibility**: Pin dependencies, document randomness sources

#### Evaluator Implementation Open Questions

- How should evaluators access Azure services (managed identity, connection strings)?
  - A: Use Foundry connections as much as possible to mitigate security concerns.

## Data Flow

**Evaluation Execution Flow**:

1. User invokes CLI command with dataset and configuration
1. Orchestrator loads dataset from storage (via Azure Foundry)
1. For each dataset row:
   - Orchestrator invokes Execution Layer with input data
   - Execution Layer processes input through custom agent/model logic
   - Execution Layer returns output and optional metadata (agent interactions, tool calls)
1. Registered evaluators (from Azure Foundry) are applied to execution outputs
1. Results are stored in experiment-specific storage location
1. Evaluation results are pushed to leaderboard for tracking
1. Summary report is generated for user

**Implementation Questions**:

- How should partial results be handled if evaluation fails mid-run?  
  - A: The error handling is handled out of the box in Foundry Eval.
- Should the orchestrator parallelize execution across dataset rows?
  - A: For now sequential is fine.
- How should execution layer failures be distinguished from evaluation failures?
  - A: The execution layer will denote the row as failed during processing which would then not be used
    for eval (tagged as eval error).
- What observability/logging should be built into the flow?
  - A: Data Model state build up.

## CLI Interface

**Implemented Commands**:

### 1. Run Evaluation

Executes an evaluation experiment using a YAML configuration file.

```bash
# Basic usage
python -m experimentation_cli.cli run --config <config-file>

# Example
python -m experimentation_cli.cli run --config experiments/sample/sample_v002.yaml
```

**Features**:
- Loads dataset from local file or auto-downloads from Azure Foundry
- Executes configured evaluators
- Uploads evaluation results to Azure AI Foundry with metadata tags
- Creates local experiment results directory
- Uploads result dataset as `<name>-<version>:<experiment-id>` to Foundry

### 2. Upload Dataset

Uploads a dataset with optional artifacts to Azure AI Foundry.

```bash
# Basic upload
python -m experimentation_cli.cli upload-dataset \
  --name <dataset-name> \
  --version <version> \
  --data-file <path-to-jsonl>

# With artifacts
python -m experimentation_cli.cli upload-dataset \
  --name sample \
  --version 0.0.1 \
  --data-file datasets/sample/0.0.1/data.jsonl \
  --artifacts-dir datasets/sample/0.0.1/artifacts \
  --description "Sample dataset with supporting files"

# With endpoint override
python -m experimentation_cli.cli upload-dataset \
  --name sample \
  --version 0.0.1 \
  --data-file datasets/sample/0.0.1/data.jsonl \
  --endpoint "https://your-project.eastus.inference.ai.azure.com"
```

**Options**:
- `--name`: Dataset name identifier (required)
- `--version`: Dataset version identifier (required)
- `--data-file`: Path to JSONL file containing dataset rows (required)
- `--artifacts-dir`: Optional directory containing artifact files
- `--description`: Optional dataset description
- `--endpoint`: Azure AI Project endpoint URL (overrides environment config)

**Configuration Priority**:
1. `--endpoint` flag (highest)
1. `AZURE_AI_PROJECT_ENDPOINT` environment variable
1. `.env` file in repository root
1. Error if none configured

### 3. Download Dataset

Downloads a dataset with artifacts from Azure AI Foundry.

```bash
# Basic download
python -m experimentation_cli.cli download-dataset \
  --name <dataset-name> \
  --version <version>

# With custom output directory
python -m experimentation_cli.cli download-dataset \
  --name sample \
  --version 0.0.2 \
  --output-dir ./my-datasets

# With endpoint override
python -m experimentation_cli.cli download-dataset \
  --name sample \
  --version 0.0.2 \
  --endpoint "https://your-project.eastus.inference.ai.azure.com"
```

**Options**:
- `--name`: Dataset name identifier (required)
- `--version`: Dataset version identifier (required)
- `--output-dir`: Base directory for download (default: `datasets/`)
- `--endpoint`: Azure AI Project endpoint URL (overrides environment config)

**Output Structure**:

```text
<output-dir>/<name>/<version>/
├── data.jsonl
└── artifacts/
    ├── document.pdf
    └── image.png
```

### PowerShell Examples

```powershell
# Set environment variable
$env:AZURE_AI_PROJECT_ENDPOINT = "https://your-project.eastus.inference.ai.azure.com"

# Run evaluation
python -m experimentation_cli.cli run --config .\experiments\sample\sample_v002.yaml

# Upload dataset
python -m experimentation_cli.cli upload-dataset `
  --name sample `
  --version 0.0.1 `
  --data-file datasets\sample\0.0.1\data.jsonl `
  --artifacts-dir datasets\sample\0.0.1\artifacts

# Download dataset
python -m experimentation_cli.cli download-dataset `
  --name sample `
  --version 0.0.2 `
  --output-dir .\datasets
```

**Commands Not Yet Implemented**:

- `eval list evaluators` - List available evaluators
- `eval results --experiment <experiment-id>` - View experiment results

**CLI Framework**: Click (as specified)

## Configuration Schema

**Evaluation Configuration**:

```yaml
# evaluation_config.yaml
python_paths:
  - path: "/path/to/external/evaluators"
    requirements: "/path/to/external/evaluators/requirements.txt"
  - path: "../shared-components"
    requirements: "../shared-components/requirements.txt"

dataset:
  name: "hello-world"
  version: "1.0"
  config:
    expected_output_field: expected_output

evaluators:
  - name: "response_length"
    module: "evaluators.response_length"
    class: "ResponseLengthEvaluator"
    parameters:
      min_length: 10
      max_length: 500
  - name: "accuracy_checker"
    module: "evaluators.accuracy"
    class: "AccuracyChecker"
    parameters:
      threshold: 0.8
  - name: "relevance"
    module: "evaluators.relevance"
    class: "RelevanceEvaluator"
    parameters:
      min_score: 3.0

executable:
  type: "module"
  path: "simple_echo_module"
  processor: "run"
  config: {}

local_mode: true
output_path: "results/"
```

**Configuration Fields**:

- `python_paths`: List of additional Python paths for loading external modules (optional)
  - `path`: Absolute or relative path to add to `sys.path` for module discovery
  - `requirements`: Path to requirements.txt file containing dependencies for modules in this path
  - **Purpose**: Enables loading evaluators or executables from external repositories, shared libraries, or mounted volumes
  - **Installation**: Framework installs requirements before adding path to `sys.path`
  - **Order**: Paths are processed in order; earlier paths take precedence for module resolution

- `dataset`: Dataset identification and configuration
  - `name`: Dataset identifier
  - `version`: Dataset version for reproducibility
  - `config`: Dataset-specific configuration (e.g., expected output field mappings)
  - `artifacts`: Artifact configuration (optional)
    - `enabled`: Whether to load artifacts for this run
    - `base_path`: Base path to artifact directory
    - `files`: List of specific artifact files to include (optional - if omitted, all artifacts loaded)

- `evaluators`: List of evaluators to apply (supports multiple evaluators per run)
  - `name`: Display name for this evaluator (used as prefix in flattened results)
  - `module`: Python module path containing the evaluator class
  - `class`: Evaluator class name to instantiate
  - `parameters`: Parameters to pass to the evaluator's `__call__` method

- `executable`: The code/module to evaluate
  - `type`: Execution type ("module", "script", "endpoint", etc.)
  - `path`: Module path or script location
  - `processor`: Function/method to invoke
  - `config`: Executable-specific configuration

- `local_mode`: Boolean flag for local vs. cloud execution
- `output_path`: Directory for storing evaluation results

**Python Paths Use Cases**:

The `python_paths` configuration enables several important scenarios:

1. **Shared Evaluator Libraries**: Load evaluators from a shared repository used across multiple projects

   ```yaml
   python_paths:
     - path: "/shared/ml-evaluators"
       requirements: "/shared/ml-evaluators/requirements.txt"
   
   evaluators:
     - name: "shared_toxicity"
       module: "evaluators.toxicity"  # Loaded from /shared/ml-evaluators
       class: "ToxicityEvaluator"
   ```

1. **External Dependencies**: Load custom agents or processors from separate repositories

   ```yaml
   python_paths:
     - path: "../agent-library"
       requirements: "../agent-library/requirements.txt"
   
   executable:
     type: "module"
     path: "agents.custom_agent"  # Loaded from ../agent-library
     processor: "run"
   ```

**Implementation Notes**:

- Paths are resolved relative to the configuration file location
- Requirements are installed using `pip install -r <requirements_file>` before module loading
- Framework validates that paths exist and are accessible
- If requirements installation fails, framework raises error with pip output
- Paths are added to `sys.path` in order, allowing precedence control

**Executable with Artifact Injection Example**:

Executables can leverage artifacts to provide additional context for processing. The framework injects
artifact data through the processor's initialization and invocation.

```yaml
# Configuration with artifacts enabled
dataset:
  name: "policy-qa"
  version: "1.0"
  config:
    expected_output_field: expected_output
  artifacts:
    enabled: true
    base_path: "artifacts/"

executable:
  type: "module"
  path: "processors.rag_agent"
  processor: "RAGProcessor"
  config:
    model: "gpt-4"
    temperature: 0.7
```

**Conceptual Processor Implementation**:

```python
# processors/rag_agent.py
from framework.artifacts import get_artifact  # Global helper function

class RAGProcessor:
    """Processor that uses artifacts for context injection."""
    
    def __init__(self, config: dict):
        """Initialize processor with configuration.
        
        Args:
            config: Executable configuration from YAML
        """
        self.model = config.get("model")
        self.temperature = config.get("temperature")
        # Initialize any model clients, embedding services, etc.
    
    def __call__(self, row: dict) -> str:
        """Process a single row with artifact access via global helper.
        
        Args:
            row: Dataset row containing prompt and metadata
        
        Returns:
            Generated response string
        """
        prompt = row.get("prompt")
        
        # Access artifacts using global helper function based on row information
        context = ""
        artifact_refs = row.get("artifact_refs", [])
        for artifact_ref in artifact_refs:
            # Use global helper function to access artifact content
            artifact_content = get_artifact(artifact_ref)
            if artifact_content:
                context += f"\n--- Context from {artifact_ref} ---\n{artifact_content}\n"
        
        # Build final prompt with injected context
        full_prompt = f"{context}\n\nQuestion: {prompt}\nAnswer:"
        
        # Generate response using model (implementation details omitted)
        response = self._generate(full_prompt)
        
        return response
    
    def _generate(self, prompt: str) -> str:
        """Generate response using configured model."""
        # Model invocation logic here
        pass
```

**Key Concepts**:

- **Initialization**: Processor receives `config` dict during instantiation for setup
- **Artifact Access**: Global `get_artifact()` helper function available for retrieving artifact content on-demand
- **Context Building**: Processor uses row information (`artifact_refs`) to determine which artifacts to access
- **State Management**: Processor maintains state (model client, config) across all row invocations
- **Lazy Loading**: Artifacts are accessed via global helper function only when needed, based on row metadata
- **Module Access**: Processors can import and use modules from paths specified in `python_paths` configuration

This pattern allows processors to:

- Access configuration-time settings (model, parameters)
- Inject row-specific artifact content into prompts
- Maintain stateful connections (API clients, databases)
- Build context dynamically based on row metadata

**Implementation Questions**:

- Should configuration support environment variable substitution?
  - A: No any environment variables should be handled outside the config file (.env file).
- How should secrets (API keys, connection strings) be managed?
  - A: Use Managed Identity or Foundry Connections as much as possible.

## Data Model

The framework uses structured data models to represent datasets, evaluation rows, agent interactions,
and results. This ensures consistency across evaluators and enables rich metadata capture.

**Dataset Format**:

- **Format**: JSONL (JSON Lines) - one JSON object per line
- **Required Field**: Each row MUST include an `id` field (string) for unique identification
- **Schema**: Flexible - rows can contain any additional fields in any structure
- **Organization**: Data is typically organized by site ID, but any structure is acceptable
- **Loading**: Framework loads JSONL files and validates the presence of `id` field

**Example JSONL Dataset**:

```jsonl
{"id": "row-001", "prompt": "What is 2+2?", "expected_output": "4", "metadata": {}}
{"id": "row-002", "prompt": "Hello", "expected_output": "Hi there!", "metadata": {"context": "greeting"}}
{"id": "row-003", "prompt": "Weather today?", "expected_output": "Sunny", "metadata": {"source": "test"}}
{"id": "row-004", "prompt": "Check status", "expected_output": "OK", "metadata": {"site_id": "site-001"}}
{"id": "row-005", "prompt": "Analyze data", "expected_output": "Complete", "metadata": {"site_id": "site-002"}}
{"id": "row-006", "prompt": "Summarize policy", "expected_output": "Summary", "artifact_refs": ["policy.pdf"]}
```

**Note**: While the framework supports flexible schemas (each row can have different fields), it's
recommended to use a consistent schema within a single dataset for clarity and easier evaluation
configuration.

**Dataset Artifacts**:

Artifacts provide additional context for evaluation runs. They can be referenced in dataset rows
or made available globally for all rows in the dataset.

Example artifact references in data:

```jsonl
{"id": "img-001", "prompt": "Describe this image", "expected_output": "Description of image", "artifact_refs": ["artifacts/image-001.png"]}
{"id": "doc-001", "prompt": "Summarize this document", "expected_output": "Document summary", "artifact_refs": ["artifacts/report.pdf"]}
{"id": "code-001", "prompt": "Review this code", "expected_output": "Code review results", "artifact_refs": ["artifacts/sample.py"]}
```

**Note**: The `artifact_refs` field can list multiple artifact files that provide context for the evaluation.

### Dataset Structure

**Flattened Evaluation Results**: The dataset structure uses a flat format for evaluation metrics.
Each evaluator's results are prefixed with the evaluator name and stored at the row level.

```json
{
  "dataset": {
    "name": "string",
    "version": "string"
  },
  "rows": [
    {
      "id": "string",
      "data_input": {},
      "expected_output": "any",
      "data_output": "any",
      "error": {
        "message": "string",
        "code": 0
      },
      "EvaluatorName.metric1": 0.0,
      "EvaluatorName.metric2": "value",
      "EvaluatorName.metric3": true,
      "agent_interaction": {},
      "tool_calls": [],
      "conversation_history": [],
      "metadata": {}
    }
  ],
  "metadata": {}
}
```

**Note**: Evaluation results follow the pattern `<EvaluatorName>.<metric_name>` and are flattened
at the row level (no nested `evaluation_results` object).

### DataModelRow Structure

Core structure for a single evaluation row. Note that the input data structure is flexible - only
the `id` field is required. All other fields can be present or absent based on the evaluation needs.

#### Architectural Decision: Agent Interaction Placement

The `agent_interaction` field is **optional** and should be included in each row when:

1. **Agent-based evaluation**: The Execution Layer uses conversational agents that produce multi-turn interactions
1. **Tool usage tracking**: Need to capture which tools/functions were called during execution
1. **Debugging/analysis**: Detailed conversation flow helps diagnose agent behavior
1. **Framework-specific tracing**: Capturing Semantic Kernel, LangChain, or AutoGen traces

#### When NOT to include agent_interaction

1. **Simple model inference**: Single prediction without conversation history
1. **Non-agent systems**: Traditional ML models, rule-based systems

#### Design Rationale

- **Per-row placement**: Allows each evaluation row to have its own interaction history
- **Optional field**: Supports both agent-based and non-agent evaluation use cases
- **Flexible schema**: Can accommodate different agent frameworks (Semantic Kernel, LangChain, AutoGen)
- **Evaluator access**: Evaluators can inspect conversation flow, tool usage, and token costs

#### Minimal Example (only required field)

```json
{
  "id": "unique-row-identifier"
}
```

#### Flexible Input Example (data can be in any shape)

```json
{
  "id": "row-001",
  "prompt": "Simple string input",
  "expected": "output"
}
```

```json
{
  "id": "row-002",
  "input": {
    "nested": "structure",
    "with": ["multiple", "fields"]
  },
  "custom_field": "any value",
  "metadata": {"source": "test"}
}
```

#### Full Evaluation Structure (after processing)

**Evaluation Results Format**: Evaluation results use a flattened structure with dot notation.
Each evaluator's metrics are prefixed with the evaluator name for easy querying and analysis.

```json
{
  "id": "unique-row-identifier",
  "data_input": {
    "prompt": "User question or input",
    "context": "Additional context",
    "parameters": {}
  },
  "expected_output": "Expected response or outcome",
  "data_output": "Actual agent/model output",
  "agent_interaction": {
    "// NOTE: This field is OPTIONAL - include only for agent-based evaluations": "",
    "// See 'Agent Interaction Structure' section below for full schema": ""
  },
  "error": {
    "message": "Error description if execution failed",
    "code": 500
  },
  "Relevance.relevance": 5.0,
  "Relevance.gpt_relevance": 5.0,
  "Relevance.relevance_reason": "The response thoroughly addresses the query...",
  "Relevance.relevance_result": "pass",
  "Relevance.relevance_threshold": 3,
  "ResponseLength.length": 256,
  "ResponseLength.passed": true,
  "ResponseLength.reasoning": "Response length is within acceptable range",
  "metadata": {
    "execution_time_ms": 1250,
    "timestamp": "2025-10-07T12:34:56Z"
  }
}
```

**Evaluation Results Naming Convention**:
- Format: `<EvaluatorName>.<metric_name>`
- Example: `Relevance.relevance`, `Relevance.relevance_reason`, `ResponseLength.passed`
- Each evaluator gets its own namespace (evaluator name prefix)
- Metrics are flattened at the top level of the row object

**Benefits**:
- Easy to query and filter in DataFrame/SQL operations
- Simple column-based analysis in data tools
- Consistent dot notation for all metrics
- Direct mapping to CSV/Parquet formats

### Agent Interaction Structure

**OPTIONAL FIELD** - Include this field in a DataModelRow when evaluating agent-based systems that
produce conversational interactions, tool calls, or multi-turn dialogues. For simple model inference
or non-agent systems, this field can be omitted.

For agent-based evaluations, captures conversation flow and tool usage:

```json
{
  "agent_interaction": {
    "interaction_id": "unique-interaction-id",
    "framework": "enum: semantic_kernel | langchain | autogen | unknown",
    "messages": [
      {
        "role": "enum: user | assistant | system | tool | function",
        "content": "Message content",
        "timestamp": "2025-10-07T12:34:56Z",
        "agent_id": "agent-identifier",
        "tool_calls": [],
        "metadata": {}
      }
    ],
    "total_tokens": 1500,
    "total_cost": 0.025,
    "duration_ms": 2500,
    "semantic_kernel_trace": {
      "kernel_id": "sk-kernel-id",
      "plugin_name": "SearchPlugin",
      "function_name": "search",
      "invocation_id": "invocation-123",
      "execution_settings": {},
      "prompt_tokens": 1000,
      "completion_tokens": 500,
      "total_tokens": 1500,
      "model_name": "gpt-4",
      "temperature": 0.7,
      "filters_applied": [],
      "planners_used": ["SequentialPlanner"]
    },
    "metadata": {}
  }
}
```

### Tool Call Details

Captures individual tool/function invocations:

```json
{
  "tool_calls": [
    {
      "tool_name": "SearchTool",
      "function_name": "search",
      "arguments": {
        "query": "search terms",
        "max_results": 10
      },
      "result": {
        "results": []
      },
      "status": "enum: success | failed | timeout | cancelled",
      "execution_time_ms": 450.0,
      "error_message": null,
      "metadata": {
        "api_version": "v1",
        "cache_hit": false
      }
    }
  ]
}
```

### Conversation History

Individual messages in agent conversations:

```json
{
  "conversation_history": [
    {
      "role": "user",
      "content": "What is the weather today?",
      "timestamp": "2025-10-07T12:34:56Z",
      "agent_id": null,
      "tool_calls": [],
      "metadata": {}
    },
    {
      "role": "assistant",
      "content": "Let me check the weather for you.",
      "timestamp": "2025-10-07T12:34:57Z",
      "agent_id": "weather-agent",
      "tool_calls": [
        {
          "tool_name": "WeatherAPI",
          "function_name": "get_current_weather",
          "arguments": {"location": "current"},
          "result": {"temp": 72, "conditions": "sunny"},
          "status": "success",
          "execution_time_ms": 125.0
        }
      ],
      "metadata": {
        "model": "gpt-4",
        "tokens": 50
      }
    }
  ]
}
```

### Evaluation Result Structure

**Flattened Format**: Evaluation metrics are stored at the top level of each row using dot notation
with the evaluator name as a prefix. This format enables efficient querying and analysis.

```json
{
  "id": "row-001",
  "ResponseQuality.score": 0.92,
  "ResponseQuality.rubric": "5-point scale",
  "ResponseQuality.confidence": 0.88,
  "ResponseQuality.evaluator_version": "1.0.0",
  "ResponseQuality.evaluation_timestamp": "2025-10-07T12:35:00Z"
}
```

**Format Convention**:
- Pattern: `<EvaluatorName>.<metric_name>`
- Each evaluator creates its own namespace
- All metrics are flattened at the row level
- No nested `evaluation_results` object

### Supported Enumerations

Agent Frameworks:

- `agent_framework`: Microsoft Agent Framework
- `unknown`: Framework not identified

Agent Roles:

- `user`: User/human input
- `assistant`: AI agent response
- `system`: System-level messages
- `tool`: Tool/function output
- `function`: Function call representation

Tool Call Status:

- `success`: Tool executed successfully
- `failed`: Tool execution failed
- `timeout`: Tool execution timed out
- `cancelled`: Tool execution was cancelled

Data Types:

- `JSONL`: JSON Lines format

## Open Questions

### Technical Decisions

1. **Orchestrator Implementation**:
   - Standalone Python script and Azure Foundry/AML pipeline?
     - A: Python script for local, AML pipeline for cloud.

1. **Execution Environment for Cloud Jobs**:
   - Should evaluations run as AML jobs or Databricks jobs?
     - A: AML
   - **Azure Foundry/AML Considerations**:
     - Azure Foundry jobs are implemented as AML jobs under the hood
     - Native integration with Azure Foundry and Azure AI services
     - Built-in experiment tracking and model management
     - Compute cluster management and autoscaling
     - Cost: Pay-per-use compute instances
   - **Databricks Considerations**:
     - Unified analytics platform with Spark integration
     - Better support for large-scale data processing
     - Collaborative notebooks and workspace
     - Cost: Databricks Units (DBU) + compute costs
   - **Decision Criteria**:
     - Scale of data processing required (row-by-row vs. batch Spark processing)
     - Integration requirements with existing data pipelines
     - Team expertise and existing infrastructure
     - Cost considerations for compute resources

### Integration Decisions

1. **Evaluator Management**:
   - Can evaluators be updated after registration?
     - A: Yes, updates create new versions. Each version is immutable once registered. Experiments can pin
       to specific versions or use "latest" for development workflows.
   - How are evaluator dependencies managed?
     - A: Dependencies are specified in the evaluator's `requirements.txt` file. Azure Foundry manages
       dependency installation when evaluators are registered and executed.
   - What happens to running experiments when an evaluator is updated?
     - A: Running experiments continue using their pinned evaluator version. New runs can opt into the
       updated version.

---

**Document Status**: Ready for Review - Design complete, all questions answered, implementation pending
