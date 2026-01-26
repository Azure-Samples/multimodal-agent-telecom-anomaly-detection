# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Test suite for DataManager class.

Tests all public methods of DataManager using static mock data and mocked Azure clients.
"""

import tempfile
from pathlib import Path

import pytest
from azure.ai.projects import AIProjectClient
# from azure.core.exceptions import ResourceExistsError
from azure.identity import DefaultAzureCredential
from experimentation_cli.services.data_manager import \
    DataManager  # Adjust import path as needed

# from experimentation_cli.services.models.data_models import ArtifactMetadata

# ============================================================================
# Fixtures
# ============================================================================


@pytest.fixture
def mock_project_client():
    """Create a mock project client."""
    project_client = AIProjectClient(
        endpoint="https://test-project.services.ai.azure.com/api/projects/TestProject",
        credential=DefaultAzureCredential()
    )

    return project_client


@pytest.fixture
def data_manager(mock_project_client):
    """Create a DataManager instance with mocked client."""
    manager = DataManager(
        project_client=mock_project_client,
        base_path="test-base"
    )

    return manager


@pytest.fixture
def sample_dataset_data():
    """Sample dataset for testing."""
    return [
        {"id": 1, "text": "Sample text 1", "label": "positive"},
        {"id": 2, "text": "Sample text 2", "label": "negative"},
        {"id": 3, "text": "Sample text 3", "label": "neutral"}
    ]


@pytest.fixture
def sample_experiment_results():
    """Sample experiment results for testing."""
    return [
        {
            "record_id": "001",
            "input_data": {"text": "Sample 1"},
            "output_data": {"prediction": "positive", "confidence": 0.95},
            "ground_truth": {"label": "positive"}
        },
        {
            "record_id": "002",
            "input_data": {"text": "Sample 2"},
            "output_data": {"prediction": "negative", "confidence": 0.88},
            "ground_truth": {"label": "negative"}
        }
    ]


@pytest.fixture
def sample_experiment_config():
    """Sample experiment configuration for testing."""
    return {
        "model_name": "test-model",
        "model_version": "v1.0",
        "hyperparameters": {
            "learning_rate": 0.001,
            "batch_size": 32
        }
    }


@pytest.fixture
def sample_metrics():
    """Sample metrics for testing."""
    return {
        "evulator": "F1",
        "accuracy": 0.92,
        "precision": 0.89,
        "recall": 0.87,
        "f1_score": 0.88
    }


@pytest.fixture
def temp_artifacts_dir():
    """Create a temporary directory with sample artifact files."""
    with tempfile.TemporaryDirectory() as tmpdir:
        artifacts_path = Path(tmpdir) / "artifacts"
        artifacts_path.mkdir()

        # Create sample files
        (artifacts_path / "document.pdf").write_text("PDF content")
        (artifacts_path / "image.png").write_bytes(b"PNG content")
        (artifacts_path / "data.csv").write_text("id,value\n1,100\n2,200")

        yield str(artifacts_path)


# ============================================================================
# Test DataManager Initialization
# ============================================================================

# def test_data_manager_init(mock_project_client):
#     """Test DataManager initialization."""
#     manager = DataManager(
#         project_client=mock_project_client,
#         base_path="test-path",
#         connection_name="test-conn"
#     )

#     assert manager._project_client == mock_project_client
#     assert manager._base_path == "test-path"
#     assert manager._connection_name == "test-conn"


# ============================================================================
# Test Helper Methods
# ============================================================================

# def test_get_full_name_with_base_path(data_manager):
#     """Test _get_full_name with base path."""
#     name, version = data_manager._get_full_name("dataset", "v1.0")

#     assert name == "test-base/dataset"
#     assert version == "v1.0"


# def test_get_full_name_without_base_path(mock_project_client):
#     """Test _get_full_name without base path."""
#     manager = DataManager(project_client=mock_project_client, base_path="")
#     name, version = manager._get_full_name("dataset", "v1.0")

#     assert name == "dataset"
#     assert version == "v1.0"


# def test_process_artifacts_success(data_manager, temp_artifacts_dir):
#     """Test _process_artifacts with valid directory."""
#     artifacts = data_manager._process_artifacts(temp_artifacts_dir)

#     assert len(artifacts) == 3
#     assert all(isinstance(a, ArtifactMetadata) for a in artifacts)

#     # Check file types are captured
#     file_types = {a.file_type for a in artifacts}
#     assert "pdf" in file_types
#     assert "png" in file_types
#     assert "csv" in file_types


# # ============================================================================
# # Test load_dataset
# # ============================================================================

# def test_load_dataset_success(data_manager):
#     """Test successful dataset loading."""
#     result = data_manager.load_dataset("test-dataset", "v1.1.1")

#     assert result.name == "test-dataset"
#     assert result.version == "v1.1.1"


# def test_load_dataset_not_found(data_manager, mock_project_client):
#     """Test loading non-existent dataset."""
#     with pytest.raises(Exception) as exc_info:
#         data_manager.load_dataset("missing-dataset", "v1.0")

#     assert "not found" in str(exc_info.value).lower()


# # ============================================================================
# # Test upload_dataset
# # ============================================================================

# def test_upload_dataset_success(data_manager, temp_artifacts_dir, sample_dataset_data):
#     """Test successful dataset upload."""
#     # with patch('builtins.open', mock_open()) as mock_file:
#     dataset = data_manager.upload_dataset(
#         name="sample-dataset",
#         version="0.0.4",
#         data=sample_dataset_data,
#         artifacts_path=temp_artifacts_dir,
#     )
#     # Verify JSON and JSONL files were written
#     assert dataset.name == "sample-dataset"
#     assert dataset.version == '0.0.5'


# def test_upload_dataset_already_exists(data_manager, sample_dataset_data):


#     """Test uploading dataset that already exists."""
#     with pytest.raises(ResourceExistsError) as exc_info:
#         data_manager.upload_dataset(
#             name="test-dataset",
#             version="v1.0.9",
#             data=sample_dataset_data
#         )

#     assert "already exists" in str(exc_info.value)


# # # ============================================================================
# # # Test upload_experiment_results
# # # ============================================================================

# def test_upload_experiment_results_success(
#         data_manager,
#         sample_metrics,
#         sample_experiment_results,
#         sample_experiment_config
# ):
#     """Test successful experiment results upload."""
#     result = data_manager.upload_experiment_results(
#         name="test-dataset",
#         version="v1.0.9",
#         experiment_results=sample_experiment_results,
#         experiment_id="exp-002",
#         experiment_config=sample_experiment_config,
#         metrics_results=sample_metrics,
#         description="Test experiment"
#     )

#     assert result.name == "experiment-test-dataset"
#     assert result.version == 'exp-002'


# ============================================================================
# Run Tests
# ============================================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
