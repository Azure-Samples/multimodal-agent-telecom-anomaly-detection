# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Dataset registration utility for Azure Machine Learning workspaces.

The script supports two primary workflows:

* create: register a dataset when it does not yet exist.
* append: produce a new dataset version by cloning existing blobs and uploading
  additional local files to the workspace datastore.
"""

from __future__ import annotations

import argparse
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

import yaml
from azure.ai.ml import MLClient
from azure.ai.ml.constants import AssetTypes
from azure.ai.ml.entities import Data
from azure.core.exceptions import ResourceExistsError
from azure.identity import DefaultAzureCredential
from azure.storage.blob import BlobServiceClient, ContainerClient


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
LOGGER = logging.getLogger(__name__)


class DatasetRegistrar:
    """Coordinate dataset registration and append workflows."""

    def __init__(
        self,
        subscription_id: str,
        resource_group: str,
        workspace_name: str
    ) -> None:
        """Initialize the ML client for the provided workspace context."""
        credential = DefaultAzureCredential()
        self.credential = credential
        self.subscription_id = subscription_id
        self.resource_group = resource_group
        self.workspace_name = workspace_name

        self.ml_client = MLClient(
            credential=credential,
            subscription_id=subscription_id,
            resource_group_name=resource_group,
            workspace_name=workspace_name,
        )

        LOGGER.info(
            "Connected to workspace '%s' in resource group '%s'",
            workspace_name,
            resource_group,
        )

    @staticmethod
    def _resolve_asset_type(asset_type: str) -> AssetTypes:
        mapping = {
            "uri_folder": AssetTypes.URI_FOLDER,
            "uri_file": AssetTypes.URI_FILE,
            "mltable": AssetTypes.MLTABLE,
        }
        return mapping.get(asset_type.lower(), AssetTypes.URI_FOLDER)

    def register_dataset(
        self,
        name: str,
        path: str,
        asset_type: str = "uri_folder",
        description: Optional[str] = None,
        version: Optional[str] = None,
        tags: Optional[Dict[str, Any]] = None,
    ) -> Data:
        """Register or update a dataset asset in the workspace."""
        resolved_type = self._resolve_asset_type(asset_type)
        data_asset = Data(
            path=path,
            type=resolved_type,
            name=name,
            description=description,
            version=version,
            tags=tags or {},
        )
        result = self.ml_client.data.create_or_update(data_asset)
        LOGGER.info(
            "Registered dataset '%s' version %s using path %s",
            result.name,
            result.version,
            path,
        )
        return result

    def get_dataset(self, name: str, version: Optional[str] = None) -> Data:
        """Retrieve a dataset asset, defaulting to the latest version."""
        if version:
            return self.ml_client.data.get(name=name, version=version)
        return self.ml_client.data.get(name=name, label="latest")

    def dataset_exists(self, name: str) -> bool:
        """Return True if a dataset with the provided name exists."""
        try:
            self.get_dataset(name=name)
            return True
        except Exception:
            return False

    def list_dataset_versions(self, name: str) -> list[str]:
        """List available versions for the specified dataset name."""
        versions: list[str] = []
        for asset in self.ml_client.data.list(name=name):
            if asset.version:
                versions.append(asset.version)
        return sorted(versions)

    def _parse_azureml_path(self, uri: str) -> tuple[str, str]:
        if not uri.startswith("azureml://"):
            raise ValueError(f"Expected azureml:// URI, received: {uri}")
        try:
            datastore_segment = uri.split("/datastores/")[1]
            datastore_name, datastore_path = datastore_segment.split("/paths/", 1)
        except (IndexError, ValueError) as exc:
            raise ValueError(f"Unable to parse datastore path from URI: {uri}") from exc
        return datastore_name, datastore_path

    def _build_azureml_path(self, datastore_name: str, datastore_path: str) -> str:
        cleaned_path = datastore_path.lstrip("/")
        return (
            "azureml://subscriptions/"
            f"{self.subscription_id}/resourcegroups/{self.resource_group}/"
            f"workspaces/{self.workspace_name}/datastores/{datastore_name}/"
            f"paths/{cleaned_path}"
        )

    def _get_container_client(self, datastore_name: str) -> ContainerClient:
        datastore = self.ml_client.datastores.get(datastore_name)
        account_name = getattr(datastore, "account_name", None)
        container_name = getattr(datastore, "container_name", None)
        if not account_name or not container_name:
            raise ValueError(
                f"Datastore '{datastore_name}' does not expose storage details"
            )
        blob_service = BlobServiceClient(
            account_url=f"https://{account_name}.blob.core.windows.net",
            credential=self.credential,
        )
        return blob_service.get_container_client(container_name)

    @staticmethod
    def _ensure_trailing_slash(path_value: str) -> str:
        return path_value if path_value.endswith("/") else f"{path_value}/"

    def _copy_blobs(
        self,
        container_client: ContainerClient,
        source_prefix: str,
        destination_prefix: str,
    ) -> int:
        source_prefix = self._ensure_trailing_slash(source_prefix)
        destination_prefix = self._ensure_trailing_slash(destination_prefix)
        copied = 0
        for blob_props in container_client.list_blobs(name_starts_with=source_prefix):
            relative_path = blob_props.name[len(source_prefix) :]
            destination_name = f"{destination_prefix}{relative_path}"
            source_client = container_client.get_blob_client(blob_props.name)
            destination_client = container_client.get_blob_client(destination_name)
            data = source_client.download_blob().readall()
            destination_client.upload_blob(data=data, overwrite=True)
            copied += 1
        return copied

    def _upload_directory(
        self,
        container_client: ContainerClient,
        local_directory: Path,
        destination_prefix: str,
    ) -> tuple[int, int]:
        destination_prefix = self._ensure_trailing_slash(destination_prefix)
        if not local_directory.exists():
            raise FileNotFoundError(f"Local path does not exist: {local_directory}")
        uploaded = 0
        skipped = 0
        for file_path in local_directory.rglob("*"):
            if not file_path.is_file():
                continue
            relative_path = file_path.relative_to(local_directory).as_posix()
            blob_name = f"{destination_prefix}{relative_path}"
            blob_client = container_client.get_blob_client(blob_name)
            try:
                with file_path.open("rb") as data:
                    blob_client.upload_blob(data, overwrite=False)
                uploaded += 1
            except ResourceExistsError:
                skipped += 1
                LOGGER.warning("Blob already exists, skipping: %s", blob_name)
        return uploaded, skipped

    @staticmethod
    def _sanitized_dataset_name(name: str) -> str:
        return name.lower().replace(" ", "-")

    def _generate_target_path(self, name: str, version: str) -> str:
        return f"datasets/{self._sanitized_dataset_name(name)}/version_{version}"

    def _determine_next_version(self, name: str) -> str:
        versions = self.list_dataset_versions(name)
        numeric_versions: list[int] = []
        for version in versions:
            try:
                numeric_versions.append(int(version))
            except ValueError:
                continue
        if not numeric_versions:
            raise ValueError(
                f"Dataset '{name}' has no numeric versions to increment"
            )
        return str(max(numeric_versions) + 1)

    def create_dataset_if_missing(
        self,
        name: str,
        path: str,
        asset_type: str = "uri_folder",
        description: Optional[str] = None,
        version: Optional[str] = None,
        tags: Optional[Dict[str, Any]] = None,
    ) -> Optional[Data]:
        """Create dataset version 1 if the asset does not already exist."""
        if self.dataset_exists(name):
            LOGGER.info("Dataset '%s' already exists. Skipping create.", name)
            return None
        target_version = version or "1"
        LOGGER.info(
            "Dataset '%s' not found. Creating version %s.",
            name,
            target_version,
        )
        return self.register_dataset(
            name=name,
            path=path,
            asset_type=asset_type,
            description=description,
            version=target_version,
            tags=tags,
        )

    def append_to_dataset(
        self,
        name: str,
        new_data_path: str,
        base_version: Optional[str] = None,
        description: Optional[str] = None,
        additional_tags: Optional[Dict[str, Any]] = None,
        target_datastore_path: Optional[str] = None,
    ) -> Data:
        """Upload new files directly to an existing dataset version's storage path.

        This adds files to the existing dataset version without creating a new version.
        The dataset version number stays the same, but the underlying blob storage
        will contain the additional files.
        """
        source_path = Path(new_data_path).expanduser().resolve()
        if not source_path.exists():
            raise FileNotFoundError(f"New data path does not exist: {source_path}")

        # Get the existing dataset version (defaults to latest if not specified)
        base_dataset = self.get_dataset(name=name, version=base_version)
        datastore_name, base_path = self._parse_azureml_path(base_dataset.path)
        container_client = self._get_container_client(datastore_name)

        LOGGER.info(
            "Appending files to existing dataset '%s' version %s at path: %s",
            name,
            base_dataset.version,
            base_path,
        )

        # Upload new files directly to the existing dataset's blob storage path
        uploaded_files, skipped_files = self._upload_directory(
            container_client,
            source_path,
            base_path,
        )

        # Update dataset metadata with append information
        tags: Dict[str, Any] = dict(base_dataset.tags or {})
        if additional_tags:
            tags.update(additional_tags)

        # Track append operations in tags
        append_count = int(tags.get("append_count", 0)) + 1
        tags["append_count"] = str(append_count)
        tags[f"append_{append_count}_timestamp"] = (
            datetime.utcnow().replace(microsecond=0).isoformat() + "Z"
        )
        tags[f"append_{append_count}_files_added"] = str(uploaded_files)

        # Update description if provided
        if description is not None:
            final_description = description
        elif base_dataset.description:
            final_description = (
                f"{base_dataset.description} (Updated with {uploaded_files} new files)"
            )
        else:
            final_description = f"Dataset version {base_dataset.version}"

        # Update the dataset metadata (same version, updated tags/description)
        updated_asset = Data(
            name=name,
            version=base_dataset.version,
            type=base_dataset.type,
            description=final_description,
            path=base_dataset.path,
            tags=tags,
        )
        result = self.ml_client.data.create_or_update(updated_asset)

        LOGGER.info(
            "Appended to dataset '%s' version %s; uploaded=%s, skipped=%s",
            result.name,
            result.version,
            uploaded_files,
            skipped_files,
        )
        LOGGER.info("Dataset path unchanged: %s", base_dataset.path)
        return result


def load_config(config_path: str) -> dict:
    """Load YAML configuration describing workspace and datasets."""
    with Path(config_path).expanduser().open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def main() -> None:
    """Parse CLI arguments and dispatch dataset operations."""
    parser = argparse.ArgumentParser(
        description="Manage dataset registration for Azure ML",
    )
    parser.add_argument(
        "--config",
        required=True,
        help="Path to dataset configuration YAML file",
    )
    parser.add_argument(
        "--mode",
        choices=["create", "append"],
        required=True,
        help="Operation mode to execute",
    )
    parser.add_argument(
        "--dataset-name",
        help="Restrict execution to a single dataset name",
    )
    parser.add_argument(
        "--base-version",
        help="Optional base dataset version for append mode",
    )
    parser.add_argument(
        "--source-path",
        help="Override local path containing data to upload",
    )
    parser.add_argument(
        "--target-path",
        help="Override datastore target path template (supports {version})",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Confirm that Azure resources may be modified",
    )

    args = parser.parse_args()

    if not args.force:
        parser.error(
            "This operation modifies Azure resources. Re-run with --force to confirm."
        )

    config = load_config(args.config)
    workspace_cfg = config.get("workspace", {})
    datasets_cfg = config.get("datasets", [])

    if not workspace_cfg:
        raise ValueError("Workspace configuration is missing from config file")

    registrar = DatasetRegistrar(
        subscription_id=workspace_cfg["subscription_id"],
        resource_group=workspace_cfg["resource_group"],
        workspace_name=workspace_cfg["workspace_name"],
    )

    if args.dataset_name:
        datasets_cfg = [
            ds for ds in datasets_cfg if ds.get("name") == args.dataset_name
        ]

    if not datasets_cfg:
        LOGGER.warning("No datasets matched the requested selection")
        return

    for dataset_cfg in datasets_cfg:
        name = dataset_cfg["name"]
        path = args.source_path or dataset_cfg.get("path")
        if not path:
            raise ValueError(
                f"Dataset '{name}' configuration is missing a 'path' entry"
            )
        description = dataset_cfg.get("description")
        tags = dataset_cfg.get("tags", {})

        if args.mode == "create":
            registrar.create_dataset_if_missing(
                name=name,
                path=path,
                asset_type=dataset_cfg.get("asset_type", "uri_folder"),
                description=description,
                version=dataset_cfg.get("version"),
                tags=tags,
            )
        elif args.mode == "append":
            base_version = args.base_version or dataset_cfg.get("base_version")
            target_template = args.target_path or dataset_cfg.get(
                "target_path_template"
            )
            registrar.append_to_dataset(
                name=name,
                new_data_path=path,
                base_version=base_version,
                description=description,
                additional_tags=tags,
                target_datastore_path=target_template,
            )

    LOGGER.info("All requested operations completed successfully")


if __name__ == "__main__":
    main()
