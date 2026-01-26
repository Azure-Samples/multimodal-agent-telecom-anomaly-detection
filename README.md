# Agentic Anomaly Detection for Cell Tower Infrastructure

An AI-powered anomaly detection platform for identifying equipment installation discrepancies by analyzing construction documentation and field imagery.

## Features

This project provides the following features:

- **Multi-Agent Orchestration**: Coordinates specialized agents for different analysis tasks using Microsoft's Agent Framework
- **MCP Tool Integration**: Standardized tool interface via Model Context Protocol for site queries, image retrieval, and coordinate analysis
- **Execution Trace Capture**: Full conversation history, token usage, and timing metrics for every agent interaction
- **Evaluation Framework**: Pydantic-based data models enabling systematic evaluation and analysis of agent performance

## System Architecture

Cell tower installations require verification that field conditions match engineering specifications. This platform automates that comparison by analyzing construction drawings (CDs) alongside drone and field imagery to detect anomalies - the current implementation is scoped to detecting discrepancies in antenna count and dimensions, but can be extended to other use cases.

The system uses AI agents built on Microsoft's Agent Framework to coordinate multi-step analysis workflows. Each agent can invoke specialized tools exposed through an MCP (Model Context Protocol) server running on Azure Functions. These tools handle tasks like retrieving site metadata, fetching equipment inventories from construction documents, selecting the best camera view for a given azimuth, and running vision models to extract component information from images.

The architecture spans three layers:

- **Multi-Agent System** — Agent orchestration via Azure AI Foundry, MCP tool server on Azure Functions, and ingestion skills that parse documents and extract spatial metadata from images
- **Azure Machine Learning** — Training pipelines for object detection models, experiment tracking, and model deployment for vision capabilities
- **Evaluation Framework** — Benchmarking harness that runs agents against labeled datasets, captures execution traces, and computes accuracy metrics

![ADS architecture and core components and flows](documentation/design/assets/architecture-new.drawio.png)

## Key documentation

| Resource | Description |
| - | - |
| [Agent Design](./documentation/design/agent-design/agent-design.md) | Agent roles, workflows, MCP skills, and output contracts |
| [System Architecture](./documentation/design/architecture.md) | Overall system architecture and Azure infrastructure |
| [Experimentation Framework](./documentation/design/experimentation-framework-design.md) | CLI-based evaluation pipeline design |
| [API Reference](./documentation/api/README.md) | HTTP endpoints and request/response contracts |
| [Architecture Decisions](./documentation/adr/README.md) | ADRs documenting key technical choices |

## Getting Started

### Prerequisites

- **Python 3.10** installed (verify: `python --version`)
  - Note: Python 3.10 is the primary version for this project. Python 3.11-3.12 may work but are not officially tested.
- pip installed (verify: `python -m pip --version`)
- (Optional) Virtual environment tool (venv, virtualenv, or conda)
- Git installed
- [Azure Functions Core Tools v4](https://learn.microsoft.com/en-us/azure/azure-functions/functions-run-local?tabs=v4)

> Note: The project uses `requirements.txt` files for dependency management. Each component has its own
> `requirements.txt`, and there's a root `requirements-dev.txt` for development tools.

### Installation

**PowerShell:**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**Bash:**

```bash
python -m venv .venv
source .venv/bin/activate # or .venv/Scripts/activate
```

From the repository root:

```shell
# Install the project in editable mode
python -m pip install -e .

# Install development dependencies
python -m pip install -r requirements-dev.txt

# Install all component dependencies
python -m pip install -r src/agent_app/requirements.txt
python -m pip install -r src/mcp_app/requirements.txt
python -m pip install -r src/experimentation_cli/requirements.txt
```

Or use the task runner (installs everything):

```shell
task deps:install
```

### Quickstart

1. Clone the repository and install dependencies (see Installation above)
2. Configure environment variables in `src/mcp_app/src/local.settings.json` and `src/agent_app/src/local.settings.json`
3. Start the MCP server: `cd src/mcp_app/src && func start --port 7070`
4. Start the Agent app: `cd src/agent_app/src && func start`
5. Send requests to the agent endpoint at `http://localhost:7071/api/agent`

### Repository Layout

```text
setup.py
requirements-dev.txt
conftest.py
pytest.ini
src/
  agent_app/
    requirements.txt
    src/agent_app/...
  mcp_app/
    requirements.txt
    src/mcp_app/...
  experimentation_cli/
    requirements.txt
    src/experimentation_cli/...
tests/
  agent_app/test_example.py
  mcp_app/test_example.py
  experimentation_cli/test_example.py
```

> Each component has its own `requirements.txt` for production dependencies. Development dependencies
> (testing, linting) are in the root `requirements-dev.txt`.

## Demo

The system uses multi-agent AI orchestration to detect anomalies by comparing:

- **Construction drawings (CDs)** — Engineering specifications showing planned equipment configurations
- **Field imagery** — Photographs captured during site inspections

```text
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│   Agent App     │────▶│    MCP Server   │────▶│  External APIs  │
│ (Orchestration) │     │    (Tools)      │     │  (Azure ML, DB) │
└─────────────────┘     └─────────────────┘     └─────────────────┘
        │                                                │
        ▼                                                ▼
┌─────────────────┐                           ┌─────────────────┐
│  Evaluation CLI │                           │  Azure Storage  │
│   (Analysis)    │                           │   (Images/CDs)  │
└─────────────────┘                           └─────────────────┘
```

### Component Packages

| Component | Description | Documentation |
|-----------|-------------|---------------|
| **agent_app** | Azure Functions app providing AI agent endpoints with anomaly detection and execution trace capture | [README](./src/agent_app/README.md) |
| **mcp_app** | Model Context Protocol server exposing tools for site data, image retrieval, and CD analysis | [README](./src/mcp_app/README.md) |
| **experimentation_cli** | CLI utilities and data models (`AgentInteraction`, `EvaluationResult`) for systematic agent evaluation | [README](./src/experimentation_cli/README.md) |

### Key Concepts

| Term | Definition |
|------|------------|
| **Site** | A physical location with equipment installations identified by a unique site ID |
| **Tower View** | A directional photograph of equipment taken from a specific azimuth (compass bearing) |
| **Construction Drawing (CD)** | Engineering documentation specifying planned equipment configurations |
| **Anomaly** | A discrepancy between documented specifications and observed field conditions |

## Development

### Running Tests

Quick run (full suite):

```shell
python -m pytest -q
```

Verbose with summary:

```shell
python -m pytest -ra
```

Run only agent tests:

```shell
python -m pytest tests/agent_app -q
```

Filter by expression:

```shell
python -m pytest -k greet -q
```

Debug a test in VS Code:

1. Open the Testing panel.
2. Click the debug icon next to a test or use the provided launch configs (`Debug All Tests`, etc.).

### Linting

#### Python Linting

```shell
python -m flake8
```

The shared `.flake8` config enforces line length and ignores selected stylistic warnings.

#### Markdown Linting

```shell
task lint:docs
```

Lints all Markdown files using pymarkdown according to `.pymarkdown.json` configuration.

#### Spell Checking

**Prerequisites**: Node.js and npm must be installed.

Install cspell globally (one-time):

```shell
npm install -g cspell
```

Or use via npx (no installation needed):

```shell
npx cspell "**/*.{md,py,yaml,json}" --no-progress
```

Run spell check via task:

```shell
task lint:spell
```

Configuration is in `.cspell.json`. Add project-specific terms to the `words` array.

#### Run All Linters

```shell
task lint:all
```

This runs Python linting and Markdown linting.

### Adding Code

Add new modules inside the appropriate package directory, for example:

```text
src/agent_app/src/agent_app/new_module.py
```

Then create or extend tests under:

```text
tests/agent_app/test_new_module.py
```

Use unique test file names to avoid pytest import collisions.

### Common Issues

- **Import file mismatch errors**
  Cause: Duplicate test filenames (`test_example.py`) across folders.
  Fix: Ensure unique filenames (e.g., `test_agents_example.py`) and clear caches (`__pycache__`, `.pytest_cache`).
- **Package not importable**
  Cause: Path not yet on `sys.path`.
  Fix: Keep `conftest.py` or run `python -m pip install -e .`.
- **Pip not found**
  Cause: Virtual environment not activated.
  Fix: Activate your virtual environment or use `python -m pip` directly.

### Cleaning Caches

**PowerShell:**

```powershell
Get-ChildItem -Recurse -Filter __pycache__ | Remove-Item -Recurse -Force
Remove-Item .pytest_cache -Recurse -Force -ErrorAction SilentlyContinue
```

**Bash:**

```bash
find . -type d -name __pycache__ -exec rm -rf {} +
find . -type d -name .pytest_cache -exec rm -rf {} +
```

### Task Runner (Taskfile)

This repo ships with a `Taskfile.yml` for the [go-task](https://taskfile.dev/) runner to standardize common developer operations.

#### Install task

Choose one method:

| Platform | Command |
|----------|---------|
| Windows (Scoop) | `scoop install task` |
| Windows (Chocolatey) | `choco install go-task` |
| macOS (Homebrew) | `brew install go-task/tap/go-task` |
| Linux (Snap) | `snap install task --classic` |
| Linux (Homebrew) | `brew install go-task` |
| Manual | Download release binary from GitHub and place on PATH |

Verify:

```shell
task --version
```

#### Common tasks

| Task | Description |
|------|-------------|
| `task` | List all tasks |
| `task deps:install` | Install all project and dev dependencies |
| `task deps:install:component COMPONENT=agent_app` | Install dependencies for a specific component |
| `task deps:freeze` | Generate requirements-freeze.txt with current versions |
| `task env:info` | Show Python and pip version info |
| `task test:quick` | Run fast test suite (-q) |
| `task test:verbose` | Run tests with extra info |
| `task lint:python` | Run flake8 linting |
| `task lint:docs` | Lint Markdown docs |
| `task lint:spell` | Run spell checker on all files |
| `task lint:all` | Run all lint tasks (python + markdown) |
| `task docs:fix` | Auto-fix Markdown issues (where possible) |
| `task project:clean` | Remove caches & pyc files |
| `task project:init` | Bootstrap: install deps then run tests |
| `task all:check` | Run lint:all and test:quick |

#### Example workflow

```shell
task project:init
task lint:python
task test:verbose
```

#### Notes

- Component dependencies are managed in individual `src/<component>/requirements.txt` files.
- Use `task test:quick` for a fast run and `task test:verbose` for extra detail.
- Use `task lint:markdown` to enforce doc style (see `.pymarkdown.json`).
- Use `task docs:fix` before large documentation commits to auto-correct spacing/formatting.
- Run `python -m pip freeze > requirements-freeze.txt` to capture exact versions.

## Project governance

### Code of Conduct

This project has adopted the [Microsoft Open Source Code of Conduct](https://opensource.microsoft.com/codeofconduct/). For more information see the [Code of Conduct FAQ](https://opensource.microsoft.com/codeofconduct/faq/) or contact [opencode@microsoft.com](opencode@microsoft.com) with any additional questions or comments.

### Contributing

For details on contributing guidelines, see [CONTRIBUTING.md](./CONTRIBUTING.md).

### Security

Microsoft takes the security of our software products and services seriously, which includes all source code repositories in our GitHub organizations.

Please do not report security vulnerabilities through public GitHub issues.

For security reporting information, locations, contact information, and policies, please review the latest guidance for Microsoft repositories at [https://aka.ms/SECURITY.md](https://aka.ms/SECURITY.md).

### Trademarks

This project may contain trademarks or logos for projects, products, or services. Authorized use of Microsoft trademarks or logos is subject to and must follow Microsoft’s [Trademark & Brand Guidelines](https://www.microsoft.com/en-us/legal/intellectualproperty/trademarks). Use of Microsoft trademarks or logos in modified versions of this project must not cause confusion or imply Microsoft sponsorship. Any use of third-party trademarks or logos are subject to those third-party’s policies.
