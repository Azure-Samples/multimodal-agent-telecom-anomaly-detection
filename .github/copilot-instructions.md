# GitHub Copilot Instructions - ADS Anomaly Detection

## Project Overview

This is a monorepo-style Python project for anomaly detection experiments with multiple component packages.

## Repository Structure

```text
ads_anomaly_detection/
├── .github/
│   ├── copilot-instructions.md          # Main Copilot instructions (this file)
│   └── instructions/
├── documentation/
│   └── adr/                             # Architecture Decision Records
├── src/
│   ├── agent_app/                       # Agent logic component
│   ├── mcp_app/                         # MCP server integration
│   └── experimentation_cli/             # CLI utilities
├── tests/                               # Root tests directory
│   ├── agent_app/
│   ├── mcp_app/
│   └── experimentation_cli/
├── requirements-dev.txt                 # Root development dependencies
├── Taskfile.yml                         # Task automation (go-task)
├── .flake8                              # Python linting configuration
├── .pymarkdown.json                     # Markdown linting configuration
└── README.md                            # Main project documentation
```

## Component Packages

1. **agent_app** - Agent logic (placeholder for future AI agent implementation)
1. **mcp_app** - Model Context Protocol server integration
1. **experimentation_cli** - Command-line utilities for experiments

Each component has its own `requirements.txt` and source code in `src/<component>/src/<component>/`.
Tests are organized in a root `tests/` directory with subdirectories matching each component.

## Development Workflow

```bash
# Setup
task env:create          # Create virtual environment
# Activate: .venv\Scripts\Activate.ps1 (PowerShell) or source .venv/bin/activate (Bash)
task deps:install        # Install all dependencies

# Development
task test:quick          # Run tests
task lint:all            # Run all linters
```

Run `task --list` to see all available tasks.

## Coding Standards

When generating or modifying code:

1. **Follow Python guidelines**: See [instructions/python.md](instructions/python.md)
1. **Follow documentation guidelines**: See [instructions/documentation.md](instructions/documentation.md)
1. **Always run linters** before committing: `task lint:all`
1. **Run tests** to validate changes: `task test:quick`

## Key Conventions

1. **Python version**: 3.10 (primary/recommended version)
1. **Dependency management**: pip with `requirements.txt` files per component
1. **Virtual environment**: `.venv` directory (must be activated before running tasks)
1. **Testing framework**: pytest
1. **Linting**: flake8 (Python), pymarkdown (Markdown)
1. **Task automation**: go-task via `Taskfile.yml`

## Terminal Command Requirements

**IMPORTANT**: All Python-related commands (python, pytest, flake8, pymarkdown, pip, task, func) require the
virtual environment to be activated first. When running commands in a new terminal:

**Bash:**

```bash
source ./.venv/Scripts/activate
```

**PowerShell:**

```powershell
.\.venv\Scripts\Activate.ps1
```

Always activate the virtual environment at the repository root before executing any project commands.
Failure to do so will result in "command not found" errors or use of incorrect Python/package versions.

## Navigation Tips

1. **Source code**: `src/<component>/src/<component>/`
1. **Tests**: `tests/<component>/`
1. **Documentation**: `README.md`, `src/<component>/README.md`, `documentation/adr/`
1. **Configuration**: Root directory (`.flake8`, `.pymarkdown.json`, `Taskfile.yml`)

## Additional Resources

- [Python Coding Guidelines](instructions/python.md)
- [Documentation Guidelines](instructions/documentation.md)
- [Main README](../README.md)
- [ADR Template](../documentation/adr/0000-madr-template.md)
