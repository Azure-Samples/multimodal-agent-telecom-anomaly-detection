# Experimentation CLI

Command-line utilities and evaluation framework for agent experimentation.

## Components

### Evaluation Framework

The `evaluation` module provides tools for evaluating agent outputs with embedded JSON evidence blocks.

#### AnomalyEvaluator

Evaluates agent outputs for antenna anomaly detection tasks. Supports:

- **Multiple JSON extraction strategies**: Handles various LLM output formats (explicit delimiters, markdown blocks, first JSON object, variable extraction)
- **Required fields validation**: Ensures `findings` and `evidence_catalog` are present
- **Groundedness metrics**: Citation coverage, evidence completeness, gap precision
- **Accuracy metrics**: Comparison against ground truth (planned/actual counts, severity)
- **Batch evaluation**: Process multiple agent interactions
- **Metric aggregation**: Compute statistics across evaluations

**Example Usage:**

```python
from experimentation_cli.evaluation import AnomalyEvaluator

# Basic evaluation (no ground truth)
evaluator = AnomalyEvaluator(strict_mode=True)
metrics = evaluator.evaluate(agent_result_string)

print(f"Citation Coverage: {metrics.citation_coverage:.2%}")
print(f"Evidence Completeness: {metrics.evidence_completeness:.2%}")

# Evaluation with ground truth
ground_truth = {
    "planned_antenna_count": 10,
    "actual_antenna_count": 8,
    "severity": "critical"
}
evaluator = AnomalyEvaluator(ground_truth=ground_truth)
metrics = evaluator.evaluate(agent_result_string)

print(f"Planned Count Accuracy: {metrics.planned_count_accuracy:.2%}")
print(f"Actual Count Accuracy: {metrics.actual_count_accuracy:.2%}")
print(f"Severity Accuracy: {metrics.severity_accuracy:.2%}")

# Batch evaluation
from experimentation_cli.models.agent_interaction import AgentInteraction

interactions = [
    AgentInteraction(prompt="...", result="...", model="gpt-4", temperature=0.0),
    AgentInteraction(prompt="...", result="...", model="gpt-4", temperature=0.0),
]

metrics_list = evaluator.evaluate_batch(interactions)
aggregated = evaluator.aggregate_metrics(metrics_list)

print(f"Avg Citation Coverage: {aggregated['avg_citation_coverage']:.2%}")
```

**Metrics:**

- `json_extraction_success`: Whether JSON block was found
- `json_parse_success`: Whether JSON parsed successfully
- `required_fields_present`: Whether findings and evidence_catalog present
- `citation_coverage`: Percentage of findings with valid evidence citations
- `evidence_completeness`: Percentage of evidence items cited in findings
- `gap_precision`: Percentage of cited evidence items that are valid
- `planned_count_accuracy`: Accuracy of planned antenna count (vs ground truth)
- `actual_count_accuracy`: Accuracy of actual antenna count (vs ground truth)
- `severity_accuracy`: Accuracy of severity classification (vs ground truth)
- `invalid_citations`: List of cited evidence IDs not in catalog
- `uncited_evidence_ids`: List of evidence IDs in catalog but not cited

**See:**

- `src/experimentation_cli/src/experimentation_cli/evaluation/anomaly_evaluator.py` - Implementation
- `tests/experimentation_cli/test_anomaly_evaluator.py` - Test suite
- `src/experimentation_cli/examples/anomaly_evaluation_example.py` - Usage examples

### Data Models

The `models` module provides Pydantic data classes for structured data:

- `AgentInteraction`: Represents a single agent execution with prompt, result, model, and metadata

## Installation

```shell
pip install -r requirements.txt
```

## CLI Commands

The experimentation CLI provides commands for running experiments, uploading/downloading datasets, and evaluating results.

### Setup

Ensure the virtual environment is activated before running CLI commands:

```shell
# Bash
source .venv/Scripts/activate

# PowerShell
.\.venv\Scripts\Activate.ps1
```

### `eval run`

Run an evaluation experiment with a configuration file.

**Usage:**

```shell
experimentation_cli run --config <config-file>
```

**Arguments:**

- `--config` (required): Path to evaluation configuration YAML file

**Example:**

```shell
experimentation_cli run --config experiments/sample/sample_classification.yaml
```

**Behavior:**

1. Loads configuration from YAML file
1. Looks for dataset locally in `datasets/<name>/<version>/` directory
1. If not found, downloads dataset from Azure AI Foundry (requires `AZURE_AI_PROJECT_ENDPOINT` environment variable)
1. Runs the experiment using configured executor and evaluators
1. Saves results to output directory (default: `results/<dataset-name>/<version>/<experiment-id>/`)

### `eval upload-dataset`

Upload a dataset to Azure AI Foundry.

**Usage:**

```shell
experimentation_cli upload-dataset \
  --name <name> \
  --version <version> \
  --data-file <jsonl-file> \
  [--artifacts-dir <dir>] \
  [--description <text>] \
  [--endpoint <url>]
```

**Arguments:**

- `--name` (required): Dataset name identifier
- `--version` (required): Dataset version identifier (e.g., "1.0.0")
- `--data-file` (required): Path to dataset JSONL file
- `--artifacts-dir` (optional): Path to directory containing artifact files (e.g., images, documents)
- `--description` (optional): Description for the dataset
- `--endpoint` (optional): Azure AI Project endpoint URL (overrides `AZURE_AI_PROJECT_ENDPOINT` environment variable)

**Example:**

```shell
experimentation_cli upload-dataset \
  --name e2e-training \
  --version 1.0.0 \
  --data-file datasets/e2e-training/1.0.0/data.jsonl \
  --artifacts-dir datasets/e2e-training/1.0.0/artifacts \
  --description "End-to-end training dataset with construction images"
```

**Requirements:**

- `AZURE_AI_PROJECT_ENDPOINT` environment variable must be set (or provided via `--endpoint`)
- Azure credentials configured (via Azure CLI or environment variables)

### `eval download-dataset`

Download a dataset from Azure AI Foundry.

**Usage:**

```shell
experimentation_cli download-dataset \
  --name <name> \
  --version <version> \
  [--output-dir <dir>] \
  [--endpoint <url>]
```

**Arguments:**

- `--name` (required): Dataset name identifier
- `--version` (required): Dataset version identifier
- `--output-dir` (optional): Base directory where dataset will be downloaded (default: `datasets/`)
- `--endpoint` (optional): Azure AI Project endpoint URL (overrides environment configuration)

**Example:**

```shell
experimentation_cli download-dataset \
  --name e2e-testing \
  --version 1.0.0 \
  --output-dir datasets
```

**Behavior:**

1. Downloads dataset from Azure AI Foundry
1. Creates directory structure: `<output-dir>/<name>/<version>/`
1. Saves JSONL data to `data.jsonl`
1. Saves artifacts to `artifacts/` subdirectory
1. Prompts for confirmation if dataset already exists locally

**Requirements:**

- `AZURE_AI_PROJECT_ENDPOINT` environment variable must be set (or provided via `--endpoint`)
- Azure credentials configured

### `eval evaluate`

Run evaluators on existing experiment results without re-executing the agent.

**Usage:**

```shell
experimentation_cli evaluate \
  --config <config-file> \
  --results-dir <results-dir> \
  [--output-dir <dir>]
```

**Arguments:**

- `--config` (required): Path to evaluation configuration YAML file with evaluator definitions
- `--results-dir` (required): Path to experiment results directory containing `dataset.json`
- `--output-dir` (optional): Output directory for evaluation results (defaults to `results-dir`)

**Example:**

```shell
experimentation_cli evaluate \
  --config experiments/sample/sample_classification.yaml \
  --results-dir results/e2e-training-sample/0.0.0/exp_TH4NR7SV
```

**Use Cases:**

- Testing new evaluators on existing experiment data
- Re-evaluating with different ground truth or metrics
- Debugging evaluator logic without re-running expensive agent calls

**Behavior:**

1. Loads evaluator definitions from config file
1. Reads existing `dataset.json` from results directory
1. Re-runs evaluators on each row's `data_output.result`
1. Saves updated results to `dataset_evaluated.json` in output directory

## Configuration File Format

Evaluation configuration files are YAML files with the following structure:

```yaml
# Dataset reference
dataset:
  name: "e2e-training-sample"
  version: "0.0.0"

# Runner type (local, azure, etc.)
runner: local

# Output directory for results
output_path: "results"

# Python paths to add to sys.path (for custom modules)
python_paths:
  - path: "experiments"

# Executor configuration
executor:
  module: "sample.sample_executor"
  class: "SampleExecutor"
  # or function: "execute_sample"

# Evaluator configurations
evaluators:
  - name: "AnomalyEvaluator"
    class: "experimentation_cli.evaluation.AnomalyEvaluator"
    config:
      strict_mode: true
```

**See Also:**

- `experiments/sample/sample_classification.yaml` - Example configuration
- `experiments/mcp_tools/analyze_cd_coordinates_cli_config.yaml` - Configuration with python_paths

## Programmatic Usage

Run the example evaluations:

```shell
python src/experimentation_cli/examples/anomaly_evaluation_example.py
```

## Development & Testing

```shell
# Run tests
pytest tests/experimentation_cli -v

# Run linting
flake8 src/experimentation_cli tests/experimentation_cli
```
