# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Tests for upload-dataset and download-dataset CLI commands."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from click.testing import CliRunner

from experimentation_cli.cli import eval_group


@pytest.fixture
def runner() -> CliRunner:
    """Create a Click CLI test runner."""
    return CliRunner()


@pytest.fixture
def sample_dataset(tmp_path: Path) -> tuple[Path, Path]:
    """Create a sample dataset for testing."""
    dataset_dir = tmp_path / "datasets" / "test" / "1.0.0"
    dataset_dir.mkdir(parents=True)

    data_file = dataset_dir / "data.jsonl"
    data_file.write_text(
        '{"id": "1", "input": {"text": "hello"}, "expected_output": {"label": "greeting"}}\n'
        '{"id": "2", "input": {"text": "bye"}, "expected_output": {"label": "farewell"}}\n',
        encoding="utf-8"
    )

    artifacts_dir = dataset_dir / "artifacts"
    artifacts_dir.mkdir()
    (artifacts_dir / "metadata.json").write_text('{"version": "1.0.0"}', encoding="utf-8")

    return data_file, artifacts_dir


def test_upload_dataset_help(runner: CliRunner) -> None:
    """Test upload-dataset command help."""
    result = runner.invoke(eval_group, ["upload-dataset", "--help"])
    assert result.exit_code == 0
    assert "upload-dataset" in result.output.lower()
    assert "--name" in result.output
    assert "--version" in result.output


def test_download_dataset_help(runner: CliRunner) -> None:
    """Test download-dataset command help."""
    result = runner.invoke(eval_group, ["download-dataset", "--help"])
    assert result.exit_code == 0
    assert "download-dataset" in result.output.lower()
    assert "--name" in result.output
    assert "--version" in result.output


@patch("experimentation_cli.cli.DataManager")
@patch("experimentation_cli.cli.get_app_config")
def test_upload_dataset_success(
    mock_get_config: MagicMock,
    mock_data_manager_class: MagicMock,
    runner: CliRunner,
    sample_dataset: tuple[Path, Path],
) -> None:
    """Test successful dataset upload."""
    data_file, artifacts_dir = sample_dataset

    # Mock config
    mock_config = MagicMock()
    mock_config.azure_ai_project_endpoint = "https://test.azure.com"
    mock_config.azure_remote_base_path = "datasets"
    mock_get_config.return_value = mock_config

    # Mock DataManager
    mock_dm = MagicMock()
    mock_data_manager_class.from_endpoint.return_value = mock_dm

    result = runner.invoke(
        eval_group,
        [
            "upload-dataset",
            "--data-file", str(data_file),
            "--name", "test-dataset",
            "--version", "1.0.0",
        ],
    )

    assert result.exit_code == 0
    assert "uploaded successfully" in result.output.lower()
    mock_dm.upload_dataset.assert_called_once()


@patch("experimentation_cli.cli.DataManager")
@patch("experimentation_cli.cli.get_app_config")
def test_upload_dataset_missing_file(
    mock_get_config: MagicMock,
    mock_data_manager_class: MagicMock,
    runner: CliRunner,
) -> None:
    """Test upload with missing data file."""
    mock_config = MagicMock()
    mock_config.azure_ai_project_endpoint = "https://test.azure.com"
    mock_config.azure_remote_base_path = "datasets"
    mock_get_config.return_value = mock_config

    result = runner.invoke(
        eval_group,
        [
            "upload-dataset",
            "--data-file", "/nonexistent/file.jsonl",
            "--name", "test-dataset",
            "--version", "1.0.0",
        ],
    )

    assert result.exit_code != 0
    assert "does not exist" in result.output.lower() or "not found" in result.output.lower()


@patch("experimentation_cli.cli.DataManager")
@patch("experimentation_cli.cli.get_app_config")
def test_download_dataset_success(
    mock_get_config: MagicMock,
    mock_data_manager_class: MagicMock,
    runner: CliRunner,
    tmp_path: Path,
) -> None:
    """Test successful dataset download."""
    # Mock config
    mock_config = MagicMock()
    mock_config.azure_ai_project_endpoint = "https://test.azure.com"
    mock_config.azure_remote_base_path = "datasets"
    mock_get_config.return_value = mock_config

    # Mock DataManager
    mock_dm = MagicMock()
    mock_data_manager_class.from_endpoint.return_value = mock_dm
    mock_dm._download_dataset_from_foundry.return_value = tmp_path / "test.jsonl"

    result = runner.invoke(
        eval_group,
        [
            "download-dataset",
            "--name", "test-dataset",
            "--version", "1.0.0",
            "--output-dir", str(tmp_path),
        ],
    )

    assert result.exit_code == 0
    assert "downloaded successfully" in result.output.lower()
    mock_dm._download_dataset_from_foundry.assert_called_once()


@patch("experimentation_cli.cli.get_app_config")
def test_upload_dataset_no_endpoint(
    mock_get_config: MagicMock,
    runner: CliRunner,
    sample_dataset: tuple[Path, Path],
) -> None:
    """Test upload fails without endpoint configuration."""
    data_file, _ = sample_dataset

    mock_config = MagicMock()
    mock_config.azure_ai_project_endpoint = None
    mock_get_config.return_value = mock_config

    result = runner.invoke(
        eval_group,
        [
            "upload-dataset",
            "--data-file", str(data_file),
            "--name", "test",
            "--version", "1.0.0",
        ],
    )

    assert result.exit_code != 0
    assert "endpoint not configured" in result.output.lower()


@patch("experimentation_cli.cli.get_app_config")
def test_download_dataset_no_endpoint(
    mock_get_config: MagicMock,
    runner: CliRunner,
    tmp_path: Path,
) -> None:
    """Test download fails without endpoint configuration."""
    mock_config = MagicMock()
    mock_config.azure_ai_project_endpoint = None
    mock_get_config.return_value = mock_config

    result = runner.invoke(
        eval_group,
        [
            "download-dataset",
            "--name", "test",
            "--version", "1.0.0",
            "--output-dir", str(tmp_path),
        ],
    )

    assert result.exit_code != 0
    assert "endpoint not configured" in result.output.lower()
