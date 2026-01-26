# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Azure (cloud) runner stub.

Future implementation will submit / orchestrate an Azure AML job. For now this
class acts as a placeholder selected when `EvaluationConfig.local_mode` is False.
"""

from __future__ import annotations

from pathlib import Path
from experimentation_cli.models import EvaluationConfig, EvaluationDataSet
from .base import BaseRunner


class AzureRunner(BaseRunner):
    """Stub Azure runner (cloud execution placeholder).

    Enforces the same DataManager dependency injection contract as other
    runners for interface consistency, even though it is not yet used.
    """

    def __init__(
        self,
        config_path: Path | str,
        dataset_path: Path | str,
        config: EvaluationConfig,
        *,
        data_manager,
    ):
        """Initialize the Azure runner stub.

        Args:
            config_path: Path to evaluation configuration file.
            dataset_path: Path to dataset file.
            config: Pre-loaded evaluation configuration (shared with factory).
            data_manager: Injected DataManager instance (reserved for future use).
        """
        super().__init__(data_manager=data_manager)
        self.config_path = Path(config_path)
        self.dataset_path = Path(dataset_path)
        self.config = config

    def run(self) -> EvaluationDataSet:  # noqa: D401
        """Raise a not-implemented error until cloud execution is added."""
        raise NotImplementedError("Azure runner not yet implemented")
