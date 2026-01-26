# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Data models package for Evaluation Framekwork.

This package contains Pydantic models for data loading and registering.
"""

from experimentation_cli.services.models.data_models import (ArtifactMetadata,
                                                             DatasetMetadata)

__all__ = [
    "ArtifactMetadata",
    "DatasetMetadata"
]
