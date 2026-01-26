# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Runner factory for selecting execution backend.

Selection logic is intentionally minimal:
    * EvaluationConfig.local_mode = True  -> LocalRunner
    * EvaluationConfig.local_mode = False -> AzureRunner (stub / raises NotImplementedError)

The factory expects the caller to have already loaded the EvaluationConfig.
"""

from __future__ import annotations

from pathlib import Path
from experimentation_cli.models import EvaluationConfig
from .base import BaseRunner
from experimentation_cli.services.data_manager import DataManager
from .local import LocalRunner
from .azure import AzureRunner

__all__ = ["get_runner"]


def get_runner(
    config: EvaluationConfig,
    *,
    config_path: Path | str,
    dataset_path: Path | str,
    data_manager: DataManager | None = None,
) -> BaseRunner:
    """Return a concrete runner implementation based on configuration.

    Args:
        config: Loaded EvaluationConfig.
        config_path: Path to originating configuration file.
        dataset_path: Path to dataset JSONL.
        data_manager: Optional pre-configured DataManager. If not provided,
            will be created from config using DataManager.from_config().

    Returns:
        Instance of BaseRunner.

    Raises:
        ValueError: If Azure AI Project endpoint is not configured.
    """
    dm = data_manager or DataManager.from_config(config)

    # Validate Azure endpoint is configured (required for all runs)
    if not dm.azure_ai_project:
        raise ValueError(
            "Azure AI Project endpoint not configured. "
            "Set AZURE_AI_PROJECT_ENDPOINT environment variable in .env file or "
            "add azure_ai_project_endpoint to your configuration YAML. "
            "Example: AZURE_AI_PROJECT_ENDPOINT=https://your-project.services.ai.azure.com/api/projects/YourProject"
        )

    if config.local_mode:
        return LocalRunner(config_path=config_path, dataset_path=dataset_path, data_manager=dm)
    return AzureRunner(config_path=config_path, dataset_path=dataset_path, config=config, data_manager=dm)
