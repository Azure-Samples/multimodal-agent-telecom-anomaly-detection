# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Data management abstraction.

This module centralizes dataset and result persistence for local workflows
while providing minimal hooks for Azure AI Foundry integration. The remote
behaviour intentionally remains lightweight—just enough to bridge gaps
between local files and remote datasets without introducing heavy coupling.
"""

from __future__ import annotations

import json
import logging
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from azure.ai.projects import AIProjectClient
from azure.core.exceptions import ResourceExistsError, ResourceNotFoundError
from azure.identity import DefaultAzureCredential
from azure.storage.blob import ContainerClient

from experimentation_cli.config import get_app_config
from experimentation_cli.models import EvaluationDataSet
from experimentation_cli.services.models.data_models import ArtifactMetadata, DatasetMetadata

from .dataset_loader import load_dataset_jsonl

from azure.ai.projects import AIProjectClient as ProjectClientType

logger = logging.getLogger(__name__)


class DataManager:
    """Facade for dataset retrieval and result publishing.

    The class remains intentionally small: local file handling is always
    available while Azure interactions are guarded behind optional client
    dependencies. If a project client is provided, the manager will attempt
    to fetch missing datasets from the remote workspace before failing.
    """

    def __init__(
        self,
        *,
        foundry_enabled: bool = False,
        project_client: ProjectClientType | None = None,
        remote_base_path: str = "",
        connection_name: str | None = None,
        endpoint: str | None = None,
    ) -> None:
        """Initialize the manager.

        Args:
            foundry_enabled: Retained for backwards compatibility; no behaviour
                change currently tied to this flag.
            project_client: Optional Azure AI Projects client used for remote
                dataset operations.
            remote_base_path: Optional prefix prepended to dataset names when
                interacting with the remote workspace.
            connection_name: Optional storage connection name used during
                uploads.
            endpoint: Optional Azure AI Project endpoint URL. If provided,
                used to extract project metadata for evaluate() API.
        """
        self.foundry_enabled = foundry_enabled
        self.project_client = project_client
        self._remote_base_path = remote_base_path.strip("/")
        self._connection_name = connection_name
        self._endpoint = endpoint
        self._azure_ai_project_dict: Optional[Dict[str, str]] = None

    @property
    def azure_ai_project(self) -> Optional[Dict[str, str]]:
        """Get Azure AI Project dict for evaluate() API.

        Returns:
            Dict with endpoint URL wrapped for evaluate() API, or None if no endpoint configured.
        """
        if self._azure_ai_project_dict is None and self._endpoint:
            logger.info("Using Azure AI Project endpoint URL for evaluate() API: %s", self._endpoint)
            self._azure_ai_project_dict = {"url": self._endpoint}
        return self._azure_ai_project_dict

    # ------------------------------------------------------------------
    # Dataset Loading
    # ------------------------------------------------------------------
    def load_dataset(
        self,
        path: Path | str,
        dataset_name: str,
        dataset_version: str,
    ) -> EvaluationDataSet:
        """Load evaluation dataset.

        The manager first attempts to read the dataset from the local
        filesystem. When the file is absent and a project client is
        configured, it will request the dataset from Azure AI Foundry and
        materialise it locally before loading.
        """
        file_path = Path(path)
        if file_path.exists():
            return load_dataset_jsonl(file_path, dataset_name, dataset_version)

        if self.project_client is None:
            raise FileNotFoundError(file_path)

        logger.info(
            "Dataset %s@%s missing locally. Attempting download from Azure AI Foundry.",
            dataset_name,
            dataset_version,
        )

        download_path = self._download_dataset_from_foundry(dataset_name, dataset_version, file_path)
        return load_dataset_jsonl(download_path, dataset_name, dataset_version)

    # ------------------------------------------------------------------
    # Results Publishing
    # ------------------------------------------------------------------
    def upload_results(
        self,
        dataset: EvaluationDataSet,
        artifact_dir: Path,
        *,
        include_rows: bool = True,
    ) -> Optional[str]:
        """Persist experiment outputs locally (remote upload pending)."""
        artifact_dir.mkdir(parents=True, exist_ok=True)
        exp_id = dataset.metadata.get("experiment_id", "exp_unknown")

        (artifact_dir / "dataset.json").write_text(
            json.dumps(dataset.model_dump(), indent=2),
            encoding="utf-8",
        )

        if include_rows:
            with (artifact_dir / "rows.jsonl").open("w", encoding="utf-8") as f_rows:
                for row in dataset.rows:
                    f_rows.write(json.dumps(row.model_dump()) + "\n")

        summary = {
            "experiment_id": exp_id,
            "dataset": dataset.dataset,
            "row_count": len(dataset.rows),
        }
        (artifact_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

        return None

    # ------------------------------------------------------------------
    # Dataset Upload (remote workspace)
    # ------------------------------------------------------------------
    def upload_dataset(
        self,
        name: str,
        version: str,
        data: List[Dict[str, Any]],
        *,
        artifacts_path: Optional[str] = None,
        description: Optional[str] = None,
        tags: Optional[Dict[str, str]] = None,
        data_format: str = "jsonl",
        **kwargs: Any,
    ) -> Any:
        """Upload dataset records (and optional artifacts) to Azure AI Foundry."""
        client = self._ensure_project_client()
        remote_name = self._build_remote_dataset_name(name)

        try:
            client.datasets.get(name=remote_name, version=version)
        except ResourceNotFoundError:  # type: ignore[arg-type]
            pass  # dataset version does not yet exist – proceed with upload
        except Exception as exc:  # pragma: no cover - defensive
            raise RuntimeError(f"Failed to verify dataset '{remote_name}'@'{version}': {exc}") from exc
        else:
            raise ResourceExistsError(f"Dataset '{remote_name}' version '{version}' already exists")

        artifacts_metadata: List[ArtifactMetadata] = []
        if artifacts_path:
            artifacts_metadata = self._process_artifacts(artifacts_path)

        metadata = DatasetMetadata(
            name=remote_name,
            version=version,
            description=description or f"Dataset {remote_name} version {version}",
            tags=tags or {},
            data_format=data_format,
            record_count=len(data),
            artifacts=artifacts_metadata,
        )

        with tempfile.TemporaryDirectory() as dir_path:
            self._create_json_file(dir_path, metadata.model_dump(), "metadata.json")
            self._create_jsonl_file(dir_path, data, "data.jsonl")

            if artifacts_path and Path(artifacts_path).exists():
                shutil.copytree(artifacts_path, Path(dir_path) / "artifacts", dirs_exist_ok=True)

            result = client.datasets.upload_folder(
                name=remote_name,
                version=version,
                folder=dir_path,
                connection_name=self._connection_name,
                **kwargs,
            )

        return result

    # ------------------------------------------------------------------
    # Experiment Results Upload (remote workspace)
    # ------------------------------------------------------------------
    def upload_experiment_results(
        self,
        name: str,
        version: str,
        experiment_id: str,
        experiment_results: List[Dict[str, Any]],
        experiment_config: Dict[str, Any],
        metrics_results: Dict[str, Any],
        *,
        description: Optional[str] = None,
        tags: Optional[Dict[str, str]] = None,
        **kwargs: Any,
    ) -> Any:
        """Upload experiment artefacts to Azure AI Foundry.

        The implementation mirrors the earlier alex_data_manager behaviour but
        remains deliberately small—remote upload is only attempted when a
        project client is available.
        """
        client = self._ensure_project_client()

        remote_name = self._build_remote_dataset_name(name)
        try:
            client.datasets.get(name=remote_name, version=version)
        except ResourceNotFoundError:
            raise ResourceNotFoundError(f"Dataset '{remote_name}' version '{version}' not found")
        except Exception as exc:  # pragma: no cover - defensive
            raise RuntimeError(
                f"Failed to verify dataset '{remote_name}'@'{version}' before uploading results: {exc}"
            ) from exc

        with tempfile.TemporaryDirectory() as dir_path:
            self._create_json_file(dir_path, experiment_config, "config.json")
            self._create_jsonl_file(dir_path, experiment_results, "results.jsonl")
            self._create_json_file(dir_path, metrics_results, "metrics.json")

            result = client.datasets.upload_folder(
                name=f"experiment-{remote_name}",
                version=experiment_id,
                folder=dir_path,
                connection_name=self._connection_name,
                description=description,
                tags=tags,
                **kwargs,
            )

        return result

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _ensure_project_client(self) -> ProjectClientType:
        if self.project_client is None:
            raise RuntimeError("Azure AI Project client is not configured for DataManager")
        return self.project_client

    def _build_remote_dataset_name(self, name: str) -> str:
        if self._remote_base_path:
            return f"{self._remote_base_path}/{name}".strip("/")
        return name

    def _download_blobs_from_container(self, container_client: ContainerClient, tmp_path: Path) -> None:
        """Download all blobs from container to temporary directory."""
        logger.debug("Downloading blobs from container")
        for blob_name in container_client.list_blob_names():
            blob_client = container_client.get_blob_client(blob_name)

            file_path = tmp_path / blob_name
            file_path.parent.mkdir(parents=True, exist_ok=True)

            logger.debug("Downloading blob: %s", blob_name)
            with open(file_path, "wb") as f:
                f.write(blob_client.download_blob().readall())

    def _find_data_jsonl(self, tmp_path: Path, remote_name: str, dataset_version: str) -> Path:
        """Locate data.jsonl file in downloaded content."""
        logger.debug("Locating data.jsonl file in downloaded content")
        data_file = None
        for candidate in tmp_path.rglob("data.jsonl"):
            data_file = candidate
            break

        if data_file is None or not data_file.exists():
            logger.error("Downloaded dataset missing data.jsonl file for %s@%s",
                         remote_name, dataset_version)
            raise FileNotFoundError(
                f"Downloaded dataset missing expected 'data.jsonl' file "
                f"for {remote_name}@{dataset_version}"
            )

        return data_file

    def _copy_dataset_item_to_artifacts(self, item: Path, target_path: Path) -> None:
        """Copy a dataset item (file or directory) to artifacts folder."""
        artifacts_dest = target_path.parent / "artifacts"

        if item.name == "artifacts" and item.is_dir():
            # Copy artifacts folder contents directly
            logger.debug("Copying artifacts folder contents")
            shutil.copytree(item, artifacts_dest, dirs_exist_ok=True)
        elif item.is_file():
            # Copy file to artifacts
            logger.debug("Copying file to artifacts: %s", item.name)
            artifacts_dest.mkdir(exist_ok=True)
            shutil.copy2(item, artifacts_dest / item.name)
        elif item.is_dir():
            # Copy directory to artifacts
            logger.debug("Copying directory to artifacts: %s", item.name)
            artifacts_dest.mkdir(exist_ok=True)
            dest_subdir = artifacts_dest / item.name
            shutil.copytree(item, dest_subdir, dirs_exist_ok=True)

    def _download_dataset_from_foundry(
        self,
        dataset_name: str,
        dataset_version: str,
        target_path: Path,
    ) -> Path:
        client = self._ensure_project_client()
        remote_name = self._build_remote_dataset_name(dataset_name)

        logger.info("Downloading dataset '%s' version '%s' from Azure AI Foundry",
                    remote_name, dataset_version)

        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)

            try:
                # Get dataset credentials to access blob storage
                logger.debug("Retrieving dataset credentials from Azure AI Foundry")
                dataset_credential = client.datasets.get_credentials(
                    name=remote_name,
                    version=dataset_version
                )

                # Create container client from SAS URI
                logger.debug("Creating container client from SAS URI")
                container_client = ContainerClient.from_container_url(
                    container_url=dataset_credential.blob_reference.credential.sas_uri
                )

                # Download all blobs
                self._download_blobs_from_container(container_client, tmp_path)

            except Exception as exc:  # pragma: no cover - defensive
                raise RuntimeError(
                    f"Failed to download dataset '{remote_name}'@'{dataset_version}': {exc}"
                ) from exc

            # Find and copy data.jsonl
            data_file = self._find_data_jsonl(tmp_path, remote_name, dataset_version)

            logger.debug("Copying data.jsonl to target: %s", target_path)
            target_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(data_file, target_path)

            # Process all files in the same directory as data.jsonl
            logger.debug("Processing artifacts and additional files")
            data_dir = data_file.parent
            for item in data_dir.iterdir():
                if item.name == "data.jsonl":
                    continue  # Already copied
                self._copy_dataset_item_to_artifacts(item, target_path)

        logger.info("Successfully downloaded dataset to: %s", target_path)
        return target_path

    def _process_artifacts(self, artifacts_path: str) -> List[ArtifactMetadata]:
        artifacts: List[ArtifactMetadata] = []
        artifact_dir = Path(artifacts_path)

        if not artifact_dir.exists():
            raise FileNotFoundError(f"Artifacts directory does not exist: {artifact_dir}")

        for file_path in artifact_dir.rglob("*"):
            if file_path.is_file():
                relative_path = file_path.relative_to(artifact_dir)
                artifact = ArtifactMetadata(
                    filename=file_path.name,
                    file_path=str(relative_path),
                    file_type=file_path.suffix.lstrip(".") or "unknown",
                    file_size=file_path.stat().st_size,
                )
                artifacts.append(artifact)

        return artifacts

    def _create_json_file(self, dir_path: str, data: Dict[str, Any], file_name: str) -> None:
        target_dir = Path(dir_path)
        target_dir.mkdir(exist_ok=True)
        full_path = target_dir / file_name
        full_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def _create_jsonl_file(self, dir_path: str, data: List[Dict[str, Any]], file_name: str) -> None:
        target_dir = Path(dir_path)
        target_dir.mkdir(exist_ok=True)
        full_path = target_dir / file_name
        with full_path.open("w", encoding="utf-8") as handle:
            for item in data:
                handle.write(json.dumps(item, ensure_ascii=False))
                handle.write("\n")

    def _legacy_local_persist(self, ds: EvaluationDataSet, base_output: Path) -> Path:  # pragma: no cover
        base_output.mkdir(parents=True, exist_ok=True)
        dataset_name = ds.dataset["name"]
        dataset_version = ds.dataset["version"]
        exp_id = ds.metadata.get("experiment_id", "exp_unknown")
        exp_dir = base_output / dataset_name / dataset_version / exp_id
        self.upload_results(ds, exp_dir)
        return exp_dir

    # ------------------------------------------------------------------
    # Convenience Constructors
    # ------------------------------------------------------------------
    @classmethod
    def from_endpoint(
        cls,
        endpoint: str,
        *,
        credential: Any | None = None,
        remote_base_path: str = "",
        connection_name: str | None = None,
    ) -> "DataManager":
        """Construct a DataManager from an Azure AI Project endpoint."""
        credential = credential or DefaultAzureCredential()
        project_client = AIProjectClient(endpoint=endpoint, credential=credential)
        return cls(
            project_client=project_client,
            remote_base_path=remote_base_path,
            connection_name=connection_name,
            endpoint=endpoint,
        )

    @classmethod
    def from_config(cls, config: Any) -> "DataManager":
        """Construct a DataManager from an EvaluationConfig.

        If the config specifies an azure_ai_project_endpoint, builds a DataManager
        with Azure AI Project integration. Otherwise returns a local-only instance.

        Args:
            config: EvaluationConfig instance with optional azure_ai_project_endpoint.

        Returns:
            Configured DataManager instance.
        """
        endpoint = getattr(config, "azure_ai_project_endpoint", None)
        if not endpoint:
            # No endpoint in config, check AppConfig for fallback
            app_config = get_app_config()
            endpoint = app_config.azure_ai_project_endpoint

        if endpoint:
            app_config = get_app_config()
            return cls.from_endpoint(
                endpoint=endpoint,
                remote_base_path=app_config.azure_remote_base_path,
            )

        # Local-only mode
        return cls()


__all__ = ["DataManager"]
