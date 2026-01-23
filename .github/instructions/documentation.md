# Documentation Guidelines - ADS Anomaly Detection

This file contains Markdown documentation standards for the ADS Anomaly Detection project.

## Markdown Style

### General Principles

1. **Clarity first** - Write for developers who are new to the project
1. **Consistent formatting** - Follow the rules below for all Markdown files
1. **Keep it updated** - Documentation should reflect current code state
1. **Examples matter** - Include code examples where appropriate

### PyMarkdown Configuration

The project uses PyMarkdown for linting with the following configuration (`.pymarkdown.json`):

- **Line length**: 120 characters maximum
- **Code blocks**: Must have language specifiers
- **Heading style**: ATX style with blank lines
- **List style**: Use dashes (`-`) for unordered lists
- **Scanned directories**: `README.md`, `documentation/`, `src/`

### Always Run Linter

Before committing documentation, run:

```bash
task lint:docs
```

Or manually:

```bash
python -m pymarkdown --config .pymarkdown.json scan -r README.md documentation src
```

## Markdown Rules (MD)

### MD013: Line Length

Maximum line length: 120 characters

❌ Bad:

```markdown
This is a very long line that exceeds the maximum line length of 120 characters
and should be split into multiple lines for better readability.
```

✅ Good:

```markdown
This is a very long line that exceeds the maximum line length of 120 characters and should be
split into multiple lines for better readability.
```

Note: Code blocks and tables are exempt from this rule.

### MD022: Blank Lines Around Headings

Headings must have blank lines before and after them

❌ Bad:

```markdown
Some text here.
## Heading
More text here.
```

✅ Good:

```markdown
Some text here.

## Heading

More text here.
```

### MD040: Code Block Language

All fenced code blocks must specify a language

❌ Bad:

````markdown
```
def hello():
    print("Hello")
```
````

✅ Good:

````markdown
```python
def hello():
    print("Hello")
```
````

Common language identifiers:

- `python` - Python code
- `bash` - Bash/shell commands
- `powershell` - PowerShell commands
- `shell` - Generic shell (when same for bash/PowerShell)
- `json` - JSON data
- `yaml` - YAML files
- `markdown` - Markdown examples
- `text` - Plain text output

### MD032: Blank Lines Around Lists

Lists must have blank lines before and after them

❌ Bad:

```markdown
Some text here.
- Item 1
- Item 2
More text here.
```

✅ Good:

```markdown
Some text here.

- Item 1
- Item 2

More text here.
```

### MD004: List Style

Use dashes (`-`) for unordered lists consistently

❌ Bad:

```markdown
* Item 1
+ Item 2
- Item 3
```

✅ Good:

```markdown
- Item 1
- Item 2
- Item 3
```

### MD029: Ordered List Numbering

Use `1.` for all items in ordered lists (auto-numbering)

❌ Bad:

```markdown
1. First item
2. Second item
3. Third item
```

✅ Good:

```markdown
1. First item
1. Second item
1. Third item
```

This allows easy reordering without renumbering.

## Document Structure

### README Files

Every component should have a README.md with this structure:

```markdown
# Component Name

Brief description of what this component does.

## Overview

Detailed description of the component's purpose and functionality.

## Installation

```shell
pip install -r requirements.txt
```

## Usage

Basic usage examples:

```python
from component_name import SomeClass

# Example code here
instance = SomeClass()
result = instance.do_something()
```

## API Reference

### `SomeClass`

Description of the class.

**Methods:**

- `do_something()` - Does something useful

## Development

```shell
# Run tests
task test:quick

# Run linters
task lint:all
```bash
task lint:all
```

## License

See [LICENSE](../../LICENSE) for details.

### Architecture Decision Records (ADRs)

ADRs should follow the MADR template in `documentation/adr/0000-madr-template.md`:

```markdownmarkdown
# [ADR Number]. [Title]

Date: YYYY-MM-DD

## Status

[Proposed | Accepted | Deprecated | Superseded]

## Context

Describe the issue motivating this decision.

## Decision

Describe the decision and rationale.

## Consequences

What becomes easier or more difficult due to this decision.
```

## Code Examples in Documentation

### Python Examples

Always include import statements:

````markdown
```python
from agent_app.detector import AnomalyDetector

# Initialize detector
detector = AnomalyDetector(threshold=2.0)

# Fit on training data
detector.fit(training_data)

# Predict anomalies
anomalies = detector.predict(test_data)
print(f"Found {len(anomalies)} anomalies")
```
````

### Command-Line Examples

Show both input and output when helpful:

````markdown
```bash
$ task test:quick
task: [test:quick] python -m pytest -q
...........                                                    [100%]
11 passed in 0.23s
```
````

### Configuration Examples

Include comments to explain options:

````markdown
```json
{
  "plugins": {
    "md013": {
      "line_length": 120,           // Maximum line length
      "ignore_code_blocks": true,   // Don't check code blocks
      "ignore_tables": true          // Don't check tables
    }
  }
}
```
````

## Tables

Keep tables simple and readable:

```markdown
| Command | Description |
|---------|-------------|
| `task env:create` | Create virtual environment |
| `task deps:install` | Install all dependencies |
| `task test:quick` | Run quick test suite |
```

For long descriptions, use multiple lines:

```markdown
| Command | Description |
|---------|-------------|
| `task env:create` | Create a Python virtual environment in `.venv/` directory. |
|                   | Skips if environment already exists. |
| `task deps:install` | Install all project dependencies from requirements files. |
|                     | Includes dev dependencies and all component dependencies. |
```

## Links

### Internal Links

Use relative paths:

```markdown
See [Python Guidelines](.github/instructions/python.md) for coding standards.
```

### External Links

Include descriptive text:

```markdown
Follow the [PEP 8 Style Guide](https://pep8.org/) for Python code formatting.
```

## Blockquotes

Use for important notes:

```markdown
> **Note**: The virtual environment must be activated before running tasks.
> Use `.venv\Scripts\Activate.ps1` on Windows or `source .venv/bin/activate` on Unix.
```

## Emphasis

- **Bold** for UI elements, file names, commands: `**Taskfile.yml**`
- *Italic* for emphasis: `*must* be activated`
- `Code` for inline code, commands, variables: `` `python -m pytest` ``

## Common Documentation Patterns

### Installation Instructions

````markdown
## Installation

1. **Clone the repository**:

   ```bash
   git clone https://github.com/username/ads_anomaly_detection.git
   cd ads_anomaly_detection
   ```

1. **Create virtual environment**:

   ```shell
   task env:create
   ```

1. **Activate the environment**:

   **PowerShell:**

   ```powershell
   .\.venv\Scripts\Activate.ps1
   ```

   **Bash:**

   ```bash
   source .venv/bin/activate
   ```

1. **Install dependencies**:

   ```shell
   task deps:install
   ```
````

### Troubleshooting Section

````markdown
## Troubleshooting

### Virtual Environment Not Found

**Problem**: `task` commands fail with "python: command not found"

**Solution**: Ensure the virtual environment is activated:

```bash
# Check if activated (should show .venv in prompt)
which python  # Unix
where python  # Windows

# If not activated, run:
source .venv/bin/activate  # Unix
.\.venv\Scripts\Activate.ps1  # Windows
```

### Linting Errors

**Problem**: `task lint:python` shows flake8 errors

**Solution**: Fix the errors or run:

```bash
# See detailed error descriptions
python -m flake8 --show-source
```
````

### API Documentation

````markdown
## API Reference

### `AnomalyDetector`

Detector for identifying anomalies in time series data.

**Constructor:**

```python
AnomalyDetector(threshold: float = 2.0, model_type: str = 'statistical')
```

**Parameters:**

- `threshold` (float): Standard deviation threshold for detection. Default: 2.0
- `model_type` (str): Type of detection model. Options: 'statistical', 'ml'. Default: 'statistical'

**Methods:**

#### `fit(data: List[float]) -> None`

Train the detector on the given data.

**Parameters:**

- `data` (List[float]): Training data points

**Raises:**

- `ValueError`: If data is empty

**Example:**

```python
detector = AnomalyDetector(threshold=2.5)
detector.fit([1.0, 2.0, 1.5, 2.2, 1.8])
```
````

## Project-Specific Documentation

### Component README Template

Each component in `src/<component>/README.md` should include:

1. Component name and brief description
1. Overview - Detailed purpose
1. Installation - Component-specific dependencies
1. Usage - Code examples
1. API Reference - If applicable
1. Testing - How to run tests for this component
1. Contributing - Guidelines for this component

### Root README Sections

The main `README.md` should have:

1. Project title and description
1. Component packages - Links to each component
1. Prerequisites - Required tools and versions
1. Project setup - Installation steps
1. **Repository layout** - Directory structure
1. **Running tests** - Test commands
1. **Linting** - Linting commands
1. **Dependencies** - How to manage requirements
1. **Development workflow** - Common tasks
1. **Task runner** - Available tasks
1. **Architecture decisions** - Link to ADRs
1. **License** - License information

## Validation Checklist

Before committing documentation, ensure:

- [ ] All lines ≤ 120 characters (except code blocks/tables)
- [ ] All code blocks have language specifiers
- [ ] Blank lines before and after headings
- [ ] Blank lines before and after lists
- [ ] Consistent list style (dashes for unordered)
- [ ] Links are valid and relative where appropriate
- [ ] `task lint:docs` passes with no errors
- [ ] Examples are tested and work
- [ ] No typos or grammatical errors

## Running Checks

```shell
# Lint documentation
task lint:docs

# Auto-fix some issues
task docs:fix

# List all markdown files
task docs:list

# Verify documentation
task docs:verify
```

## Fixing Common Issues

### Line Too Long

Split long lines in paragraphs or lists:

```markdown
<!-- Before -->
This is a very long line that exceeds the maximum line length and needs to be wrapped.

<!-- After -->
This is a very long line that exceeds the maximum line length and needs to be
wrapped.
```

### Missing Code Block Language

Add language identifier:

````markdown
<!-- Before -->
```
task test:quick
```

<!-- After -->
```shell
task test:quick
```
````

### Missing Blank Lines

Add blank lines around headings and lists:

```markdown
<!-- Before -->
## Heading
Some text
- Item

<!-- After -->
## Heading

Some text

- Item
```

## References

- [Markdown Guide](https://www.markdownguide.org/)
- [PyMarkdown Documentation](https://github.com/jackdewinter/pymarkdown)
- [GitHub Flavored Markdown Spec](https://github.github.com/gfm/)
- [Writing on GitHub](https://docs.github.com/en/get-started/writing-on-github)
