# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""LLM Configuration Loader.

This module loads model-specific parameters from YAML configuration files
to customize LLM behavior (temperature, max_tokens, reasoning modes, etc.)
based on the selected model.
"""

import logging
import os
from pathlib import Path
from typing import Any, Dict, Optional

import yaml

logger = logging.getLogger(__name__)


def load_llm_config(model_name: Optional[str] = None) -> Dict[str, Any]:
    """Load and validate LLM configuration for a specified model.

    This function loads model-specific configuration parameters from a YAML file
    (llm_config.yaml) located in the same directory as this module. It validates
    that a configuration exists for the specified model.

    Args:
        model_name (Optional[str], optional): Name of the LLM model to load configuration for.
            If None or empty string, defaults to the value of the AZURE_OPENAI_MODEL_DEFAULT
            environment variable. Configuration must exist in llm_config.yaml for this model.

    Returns:
        Dict[str, Any]: Dictionary containing the configuration parameters for the specified
            model, with types coerced appropriately.

    Raises:
        ValueError: If the model_name is not provided and AZURE_OPENAI_MODEL_DEFAULT is not set,
            if the YAML file cannot be parsed, if the YAML doesn't contain a dictionary,
            or if the specified model is not found in the configuration file.
        FileNotFoundError: If the llm_config.yaml file does not exist at the expected location.

    Example:
        >>> config = load_llm_config("gpt-5")
        >>> print(config)
        {'temperature': 0.7, 'max_tokens': 2000, ...}
    """
    # Treat empty string same as None
    if not model_name:
        model_name = os.environ.get("AZURE_OPENAI_MODEL_DEFAULT")

    # Ensure we have a model name
    if not model_name:
        raise ValueError(
            "No model name provided and AZURE_OPENAI_MODEL_DEFAULT environment variable is not set"
        )

    # Resolve config file path relative to this module
    module_dir = Path(__file__).parent
    config_path = module_dir / "llm_config.yaml"

    # Check if config file exists
    if not config_path.exists():
        raise FileNotFoundError(
            f"LLM configuration file not found at {config_path}. "
            "Ensure config/llm_config.yaml exists."
        )

    # Load YAML configuration
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            config = yaml.safe_load(f)
    except yaml.YAMLError as e:
        raise ValueError(f"Failed to parse LLM configuration YAML: {e}") from e

    if not isinstance(config, dict):
        raise ValueError("LLM configuration YAML must contain a dictionary")

    # Get model-specific parameters
    models_section = config.get("models", {})
    if not isinstance(models_section, dict):
        models_section = {}

    if model_name not in models_section:
        raise ValueError(
            f"Model '{model_name}' not found in LLM configuration. "
            f"Available models: {', '.join(models_section.keys())}"
        )

    model_params = models_section.get(model_name, {})
    if not isinstance(model_params, dict):
        model_params = {}

    logger.info(f"Loading LLM configuration for model {model_name}: {model_params}")
    return _coerce_types(model_params)


def _coerce_types(params: Dict[str, Any]) -> Dict[str, Any]:
    """Coerce parameter values to appropriate types.

    Converts string representations to proper types (int, float, list).
    Does not validate parameter values - lets Azure SDK handle validation.

    Args:
        params: Dictionary of parameters.

    Returns:
        Dictionary with type-coerced parameters.
    """
    coerced = {}
    for key, value in params.items():
        if value is None:
            continue

        # Skip if already correct type
        if isinstance(value, (int, float, bool, list, dict)):
            coerced[key] = value
            continue

        # Try to coerce strings
        if isinstance(value, str):
            value = value.strip()

            # Try float conversion (handles int too)
            try:
                # Check if it's a whole number
                float_val = float(value)
                if float_val.is_integer():
                    coerced[key] = int(float_val)
                else:
                    coerced[key] = float_val
                continue
            except ValueError:
                pass

            # Try boolean conversion
            if value.lower() in ("true", "yes", "on", "1"):
                coerced[key] = True
                continue
            elif value.lower() in ("false", "no", "off", "0"):
                coerced[key] = False
                continue

            # Keep as string
            coerced[key] = value
        else:
            # Keep other types as-is
            coerced[key] = value

    return coerced
