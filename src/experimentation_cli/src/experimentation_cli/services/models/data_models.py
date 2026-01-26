# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""DataModels for DataManager."""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, validator


class ArtifactMetadata(BaseModel):
    """Metadata for individual artifacts (files) in a dataset."""

    filename: str = Field(..., description="Name of the artifact file")
    file_path: str = Field(..., description="Relative path to the artifact")
    file_type: str = Field(..., description="Type of file (e.g., pdf, png, csv, json)")
    file_size: Optional[int] = Field(None, description="Size of file in bytes")
    upload_timestamp: str = Field(default=datetime.now().isoformat(), description="When the artifact was uploaded")

    @validator('file_type')
    def validate_file_type(cls, v):
        """Ensure file type is lowercase."""
        return v.lower()


class DatasetMetadata(BaseModel):
    """Metadata structure for datasets stored in Azure AI Foundry."""

    name: str = Field(..., description="Dataset name")
    version: str = Field(..., description="Dataset version")
    description: Optional[str] = Field(None, description="Description of the dataset")
    created_at: str = Field(default=datetime.now().isoformat(), description="Creation timestamp")
    updated_at: str = Field(default=datetime.now().isoformat(), description="Last update timestamp")
    tags: Dict[str, str] = Field(default_factory=dict, description="Custom tags for the dataset")
    data_format: str = Field(default="jsonl", description="Format of the data file (jsonl, csv, etc.)")
    record_count: Optional[int] = Field(None, description="Number of records in the dataset")
    artifacts: List[ArtifactMetadata] = Field(default_factory=list, description="List of artifact files")
    schema_version: str = Field(default="1.0", description="Version of the metadata schema")

    @validator('data_format')
    def validate_data_format(cls, v):
        """Validate supported data formats."""
        supported_formats = ['jsonl', 'csv', 'json', 'parquet']
        if v.lower() not in supported_formats:
            raise ValueError(f"Data format must be one of {supported_formats}")
        return v.lower()


class ExperimentConfig(BaseModel):
    """Configuration for an experiment run."""

    experiment_id: str = Field(..., description="Unique identifier for the experiment")
    dataset_name: str = Field(..., description="Name of the dataset used")
    dataset_version: str = Field(..., description="Version of the dataset used")
    hyperparameters: Dict[str, Any] = Field(default_factory=dict, description="Hyperparameters used")
    created_at: datetime = Field(default_factory=datetime.utcnow, description="Experiment start timestamp")
    created_by: Optional[str] = Field(None, description="User or system that created the experiment")
    tags: Dict[str, str] = Field(default_factory=dict, description="Custom tags for the experiment")
    description: Optional[str] = Field(None, description="Description of the experiment")


class ExperimentResult(BaseModel):
    """Individual result record from an experiment."""

    record_id: str = Field(..., description="Unique identifier for this result record")
    input_data: Dict[str, Any] = Field(..., description="Input data used for this record")
    output_data: Dict[str, Any] = Field(..., description="Output/prediction from the model")
    ground_truth: Optional[Dict[str, Any]] = Field(None, description="Ground truth labels if available")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata")
    timestamp: datetime = Field(default_factory=datetime.utcnow, description="Timestamp of the result")


class ExperimentMetrics(BaseModel):
    """Collection of metrics for an experiment."""

    experiment_id: str = Field(..., description="Associated experiment ID")
    dataset_name: str = Field(..., description="Dataset name")
    dataset_version: str = Field(..., description="Dataset version")
    metrics: List[Dict[str, Any]] = Field(..., description="List of computed metrics")
    summary: Dict[str, Any] = Field(default_factory=dict, description="Summary statistics")
    computed_at: datetime = Field(default_factory=datetime.utcnow, description="Timestamp of metric computation")
