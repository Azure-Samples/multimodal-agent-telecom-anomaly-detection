# Python Coding Guidelines - ADS Anomaly Detection

This file contains Python-specific coding standards for the ADS Anomaly Detection project.

**Python Version**: This project uses **Python 3.10** as the primary and recommended version.

## Code Style

### General Principles

1. **Follow PEP 8** - Python's official style guide
1. **Use Google-style docstrings** - Required for all public functions, classes, and modules
1. **Type hints** - Use type hints for function signatures
1. **Meaningful names** - Use descriptive variable and function names

### Flake8 Configuration

The project uses flake8 for linting with the following configuration (`.flake8`):

- **Line length**: 120 characters maximum
- **Docstring style**: Google convention (via flake8-docstrings)
- **Exclude**: `.venv/`, `venv/`, `__pycache__/`, `.git/`, `build/`, `dist/`

### Always Run Linter

Before committing Python code, run:

```bash
task lint:python
```

Or manually:

```bash
python -m flake8
```

## Docstring Format (Google Style)

### Module Docstring

```python
"""Module for anomaly detection utilities.

This module provides functions and classes for detecting anomalies
in time series data using various statistical methods.
"""
```

### Function Docstring

```python
def detect_anomalies(data: list[float], threshold: float = 2.0) -> list[int]:
    """Detect anomalies in the given data.

    Args:
        data: List of numerical values to analyze.
        threshold: Standard deviation threshold for anomaly detection.
            Defaults to 2.0.

    Returns:
        List of indices where anomalies were detected.

    Raises:
        ValueError: If data is empty or threshold is negative.

    Example:
        >>> data = [1.0, 2.0, 10.0, 2.5, 1.8]
        >>> detect_anomalies(data, threshold=2.0)
        [2]
    """
    if not data:
        raise ValueError("Data cannot be empty")
    if threshold < 0:
        raise ValueError("Threshold must be non-negative")
    
    # Implementation here
    return []
```

### Class Docstring

```python
class AnomalyDetector:
    """Detector for identifying anomalies in time series data.

    This class implements multiple anomaly detection algorithms
    including statistical methods and machine learning approaches.

    Attributes:
        threshold: Standard deviation threshold for detection.
        model_type: Type of detection model ('statistical' or 'ml').
        trained: Whether the detector has been trained on data.

    Example:
        >>> detector = AnomalyDetector(threshold=2.5)
        >>> detector.fit(training_data)
        >>> anomalies = detector.predict(test_data)
    """

    def __init__(self, threshold: float = 2.0, model_type: str = 'statistical'):
        """Initialize the anomaly detector.

        Args:
            threshold: Standard deviation threshold. Defaults to 2.0.
            model_type: Detection model type. Defaults to 'statistical'.

        Raises:
            ValueError: If model_type is not supported.
        """
        self.threshold = threshold
        self.model_type = model_type
        self.trained = False
```

## Import Organization

Follow this import order:

```python
"""Module docstring here."""

# Standard library imports
import os
import sys
from pathlib import Path

# Third-party imports
import numpy as np
import pandas as pd
import pytest

# Local application imports
from agent_app.core import BaseAgent
from agent_app.utils import load_config
```

## Type Hints

Use type hints for all function signatures:

```python
from typing import Optional, Union, List, Dict, Any

def process_data(
    data: List[float],
    config: Dict[str, Any],
    output_path: Optional[Path] = None
) -> Union[List[float], None]:
    """Process the input data according to configuration.

    Args:
        data: Input data points to process.
        config: Configuration dictionary with processing parameters.
        output_path: Optional path to save results. Defaults to None.

    Returns:
        Processed data if successful, None otherwise.
    """
    pass
```

## Testing Standards

### Test File Naming

- Test files must start with `test_`
- Example: `test_anomaly_detector.py`

### Test Function Naming

- Test functions must start with `test_`
- Use descriptive names: `test_detector_raises_error_on_empty_data`

### Test Structure

```python
"""Tests for anomaly detection module."""

import pytest
from agent_app.detector import AnomalyDetector


class TestAnomalyDetector:
    """Test suite for AnomalyDetector class."""

    def test_detector_initialization(self):
        """Test that detector initializes with correct defaults."""
        detector = AnomalyDetector()
        assert detector.threshold == 2.0
        assert detector.model_type == 'statistical'
        assert not detector.trained

    def test_detector_raises_error_on_empty_data(self):
        """Test that detector raises ValueError for empty data."""
        detector = AnomalyDetector()
        with pytest.raises(ValueError, match="Data cannot be empty"):
            detector.fit([])

    @pytest.mark.parametrize("threshold,expected", [
        (1.0, [2]),
        (2.0, [2]),
        (3.0, []),
    ])
    def test_detector_with_various_thresholds(
        self, threshold: float, expected: list[int]
    ):
        """Test detector with different threshold values."""
        detector = AnomalyDetector(threshold=threshold)
        data = [1.0, 2.0, 10.0, 2.5, 1.8]
        detector.fit(data)
        result = detector.predict(data)
        assert result == expected
```

## Common Patterns

### Exception Handling

Be specific with exceptions:

```python
def load_model(model_path: Path) -> AnomalyDetector:
    """Load a trained model from disk.

    Args:
        model_path: Path to saved model file.

    Returns:
        Loaded detector instance.

    Raises:
        FileNotFoundError: If model file doesn't exist.
        ValueError: If model file is corrupted.
    """
    if not model_path.exists():
        raise FileNotFoundError(f"Model not found: {model_path}")
    
    try:
        with open(model_path, 'rb') as f:
            model = pickle.load(f)
    except (pickle.UnpicklingError, EOFError) as e:
        raise ValueError(f"Corrupted model file: {model_path}") from e
    
    return model
```

## Project-Specific Guidelines

### Component Structure

Each component follows this structure:

```text
src/<component>/
├── src/<component>/
│   ├── __init__.py      # Package initialization, exports
│   ├── core.py          # Core functionality
│   ├── utils.py         # Utility functions
│   └── config.py        # Configuration handling
├── requirements.txt     # Component dependencies
└── README.md            # Component documentation

tests/<component>/
├── __init__.py
├── test_core.py
└── test_utils.py
```

**Note**: Tests are organized in a root `tests/` directory with subdirectories matching each component.

## Validation Checklist

Before committing Python code, ensure:

- [ ] All public functions/classes have Google-style docstrings
- [ ] Type hints are present for all function signatures
- [ ] Imports are organized (stdlib → third-party → local)
- [ ] Line length ≤ 120 characters
- [ ] No unused imports or variables
- [ ] Exception handling is specific and documented

## Running Checks

```bash
# Lint Python code
task lint:python

# Run tests
task test:quick          # Quick run
task test:verbose        # Detailed output

# Run all checks
task lint:all
task test:all
```

## References

- [PEP 8 - Style Guide for Python Code](https://pep8.org/)
- [Google Python Style Guide](https://google.github.io/styleguide/pyguide.html)
- [flake8 Documentation](https://flake8.pycqa.org/)
- [pytest Documentation](https://docs.pytest.org/)
