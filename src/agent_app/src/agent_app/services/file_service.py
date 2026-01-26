# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""FileService cloned for agent_app.

Provides local and Azure Blob Storage implementations to read/write files
without depending on mcp_app. Uses environment variables for configuration.
"""

import logging
import os
import time
from abc import ABC, abstractmethod
from typing import Optional

from azure.core.exceptions import (
    ClientAuthenticationError,
    ResourceNotFoundError,
    ServiceRequestError,
)
from azure.identity import DefaultAzureCredential
from azure.storage.blob import BlobServiceClient

logger = logging.getLogger(__name__)


def normalize_path_to_forward_slashes(path: str) -> str:
    """Normalize path separators to forward slashes.

    Args:
        path: Any path string possibly containing backslashes.

    Returns:
        Normalized path using forward slashes.
    """
    return path.replace("\\", "/")


class FileService(ABC):
    """Abstract interface for reading/writing files across backends."""

    @abstractmethod
    def get_file(self, path) -> bytes:
        """Retrieve file bytes from path."""
        pass

    @abstractmethod
    def exists_at_path(self, path) -> bool:
        """Return True if a file exists at the given path."""
        pass

    @abstractmethod
    def ensure_directory(self, path: str) -> str:
        """Ensure directory exists and return normalized path."""
        pass

    @abstractmethod
    def get_temp_local_path(self, remote_path: str) -> str:
        """Return a local path suitable for libraries that need filesystem access."""
        pass

    @abstractmethod
    def cleanup_temp_file(self, path: str) -> None:
        """Cleanup temp file created by get_temp_local_path if needed."""
        pass

    @abstractmethod
    def is_remote_storage(self) -> bool:
        """True if backend is remote (e.g., blob)."""
        pass

    @abstractmethod
    def to_relative_path(self, path: str) -> str:
        """Convert an absolute path to a relative path from backend root."""
        pass


class LocalFileService(FileService):
    """Local filesystem implementation for FileService."""

    def __init__(self):
        """Initialize base directory for local data storage."""
        self.base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "data"))

    def get_file(self, path: str) -> bytes:
        """Read file bytes from local storage.

        Handles absolute and relative paths.
        """
        actual_path = path if os.path.isabs(path) else os.path.join(self.base_dir, path)
        logger.info(f"Retrieving file from path: {actual_path}")
        if not os.path.exists(actual_path):
            raise FileNotFoundError(f"File not found for location: {actual_path}")
        with open(actual_path, 'rb') as file:
            return file.read()

    def save_file(self, data: bytes, type: str, path: str) -> bool:
        """Write bytes to local storage with extension enforcement."""
        if not path.endswith(f".{type}"):
            path = f"{path}.{type}"
        actual_path = path if os.path.isabs(path) else os.path.join(self.base_dir, path)
        os.makedirs(os.path.dirname(actual_path), exist_ok=True)
        with open(actual_path, 'wb') as f:
            f.write(data)
        logger.info(f"File saved successfully to: {actual_path}")
        return True

    def ensure_directory(self, path: str) -> str:
        """Ensure directory exists and return normalized path."""
        actual_path = path if os.path.isabs(path) else os.path.join(self.base_dir, path)
        os.makedirs(actual_path, exist_ok=True)
        return normalize_path_to_forward_slashes(actual_path)

    def get_temp_local_path(self, remote_path: str) -> str:
        """Return actual local path (no download needed)."""
        actual_path = remote_path if os.path.isabs(remote_path) else os.path.join(self.base_dir, remote_path)
        if not os.path.exists(actual_path):
            raise FileNotFoundError(f"File not found: {actual_path}")
        return actual_path

    def cleanup_temp_file(self, path: str) -> None:
        """No-op for local storage."""
        pass

    def is_remote_storage(self) -> bool:
        """Return False (local storage)."""
        return False

    def to_relative_path(self, path: str) -> str:
        """Convert absolute path to relative path from base_dir."""
        normalized_path = normalize_path_to_forward_slashes(str(path))
        normalized_base = normalize_path_to_forward_slashes(self.base_dir)
        if normalized_path.startswith(normalized_base):
            return normalized_path[len(normalized_base):].lstrip('/')
        return normalized_path

    def exists_at_path(self, path: str) -> bool:
        """Check if a file exists at a relative path under base_dir."""
        actual_path = os.path.join(self.base_dir, path)
        return os.path.exists(actual_path)

    def is_folder_empty(self, path: str) -> bool:
        """Return True if the given folder contains no files.

        Args:
            path: Relative path under ``base_dir`` to check.

        Returns:
            True if no files are found in the folder tree, otherwise False.
        """
        actual_path = os.path.join(self.base_dir, path)
        for _, _, files in os.walk(actual_path):
            if files:
                return False
        return True


class BlobStorageFileService(FileService):
    """Azure Blob Storage implementation for FileService."""

    def __init__(
        self,
        account_name: Optional[str] = None,
        container_name: Optional[str] = None,
        credential: Optional[DefaultAzureCredential] = None,
    ):
        """Initialize the blob client with DefaultAzureCredential.

        Args:
            account_name: Optional storage account name (env fallback).
            container_name: Optional container name (env fallback).
            credential: Optional preconfigured credential (created if None).
        """
        self.account_name = account_name or os.getenv("AZURE_STORAGE_ACCOUNT_NAME")
        self.container_name = container_name or os.getenv("AZURE_STORAGE_CONTAINER_NAME")
        if not self.account_name:
            raise ValueError("AZURE_STORAGE_ACCOUNT_NAME is required")
        if not self.container_name:
            raise ValueError("AZURE_STORAGE_CONTAINER_NAME is required")
        if credential is None:
            try:
                credential = DefaultAzureCredential()
                logger.info("Initialized DefaultAzureCredential for Azure Blob Storage")
            except Exception as e:
                raise ClientAuthenticationError(
                    "Failed to initialize Azure credentials. For local development, run 'az login'. "
                    f"Error: {str(e)}"
                )

        account_url = f"https://{self.account_name}.blob.core.windows.net"
        try:
            self.blob_service_client = BlobServiceClient(account_url=account_url, credential=credential)
            logger.info(
                f"Authenticated to storage account '{self.account_name}' container '{self.container_name}'"
            )
        except Exception as e:
            raise ServiceRequestError(f"Failed to connect to Azure Blob Storage: {str(e)}")

    def _normalize_blob_path(self, path: str) -> str:
        """Normalize path to blob-friendly forward-slash format without leading slash."""
        normalized = path.replace("\\", "/").lstrip("/")
        return normalized

    def get_file(self, path: str) -> bytes:
        """Download blob content as bytes."""
        blob_path = self._normalize_blob_path(path)
        try:
            blob_client = self.blob_service_client.get_blob_client(
                container=self.container_name, blob=blob_path
            )
            return blob_client.download_blob().readall()
        except ResourceNotFoundError:
            raise FileNotFoundError(f"Blob not found: {blob_path}")
        except Exception as e:
            raise IOError(f"Failed to download blob: {e}")

    def save_file(self, data: bytes, type: str, path: str) -> bool:
        """Upload bytes to blob storage with overwrite."""
        if not path.endswith(f".{type}"):
            path = f"{path}.{type}"
        blob_path = self._normalize_blob_path(path)
        try:
            blob_client = self.blob_service_client.get_blob_client(
                container=self.container_name, blob=blob_path
            )
            blob_client.upload_blob(data, overwrite=True)
            logger.info(f"Successfully uploaded blob: {blob_path}")
            return True
        except Exception as e:
            raise IOError(f"Failed to upload blob: {e}")

    def exists_at_path(self, path: str) -> bool:
        """Return True if a blob exists at path."""
        blob_path = self._normalize_blob_path(path)
        try:
            blob_client = self.blob_service_client.get_blob_client(
                container=self.container_name, blob=blob_path
            )
            return blob_client.exists()
        except Exception:
            return False

    def is_folder_empty(self, path: str) -> bool:
        """Return True if no blobs exist with the given prefix."""
        blob_prefix = self._normalize_blob_path(path)
        if not blob_prefix.endswith("/"):
            blob_prefix += "/"
        try:
            container_client = self.blob_service_client.get_container_client(self.container_name)
            for _ in container_client.list_blobs(name_starts_with=blob_prefix, results_per_page=1):
                return False
            return True
        except Exception as e:
            raise IOError(f"Failed to list blobs in folder: {e}")

    def list_blobs_in_folder(self, path: str) -> list[str]:
        """List blob names under the virtual folder prefix."""
        blob_prefix = self._normalize_blob_path(path)
        if not blob_prefix.endswith("/"):
            blob_prefix += "/"
        try:
            container_client = self.blob_service_client.get_container_client(self.container_name)
            return [blob.name for blob in container_client.list_blobs(name_starts_with=blob_prefix)]
        except Exception as e:
            raise IOError(f"Failed to list blobs in folder: {e}")

    def ensure_directory(self, path: str) -> str:
        """Normalize and return path (folders are virtual in blob storage)."""
        return normalize_path_to_forward_slashes(path)

    def get_temp_local_path(self, remote_path: str) -> str:
        """Download blob to a temporary file and return its path."""
        import tempfile
        from pathlib import Path
        blob_data = self.get_file(remote_path)
        suffix = Path(remote_path).suffix
        temp_file = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
        temp_file.write(blob_data)
        temp_file.flush()
        temp_file.close()
        return temp_file.name

    def cleanup_temp_file(self, path: str) -> None:
        """Delete temporary file if it exists."""
        if not path or not os.path.exists(path):
            return
        try:
            time.sleep(0.1)
            os.unlink(path)
        except Exception:
            pass

    def is_remote_storage(self) -> bool:
        """Return True (remote storage)."""
        return True

    def to_relative_path(self, path: str) -> str:
        """Normalize separators; paths are already relative for blob storage."""
        return normalize_path_to_forward_slashes(str(path))


def create_file_service() -> FileService:
    """Factory to create Local or Blob file service based on FILE_STORAGE_TYPE."""
    storage_type = os.getenv("FILE_STORAGE_TYPE", "local").lower()
    if storage_type == "local":
        logger.info("Using LocalFileService for file operations")
        return LocalFileService()
    if storage_type == "blob":
        logger.info("Using BlobStorageFileService for file operations")
        return BlobStorageFileService()
    raise ValueError(
        f"Invalid FILE_STORAGE_TYPE: '{storage_type}'. Valid options are: 'local', 'blob'"
    )
