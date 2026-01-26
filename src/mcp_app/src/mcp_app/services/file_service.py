# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""FileService is a service class.

It can be used to retrieve a file from a source (Local File Service)
or check if the file exists at the given location.
"""

import logging
import os
from abc import ABC, abstractmethod
import time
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
    r"""Normalize path to use forward slashes (cross-platform friendly).

    Converts Windows-style backslashes to forward slashes for consistent
    path representation across platforms and for blob storage compatibility.

    Args:
        path: Path with platform-specific separators.

    Returns:
        str: Path with forward slashes.

    Example:
        >>> normalize_path_to_forward_slashes("Sites\\SITE001\\cd_page_images\\page_1.png")
        'Sites/SITE001/cd_page_images/page_1.png'
    """
    return path.replace("\\", "/")


class FileService(ABC):
    """An abstract base class that defines the interface for file-related operations."""

    @abstractmethod
    def get_file(self, path) -> bytes:
        """Reads the contents of a JSON file from the specified path."""
        pass

    @abstractmethod
    def exists_at_path(self, path) -> bool:
        """Checks whether a file or directory exists at the specified path."""
        pass

    @abstractmethod
    def ensure_directory(self, path: str) -> str:
        """Ensure directory exists and return normalized path.

        For local storage: Creates directory if it doesn't exist.
        For blob storage: Just returns normalized path (no-op).

        Args:
            path: Directory path (relative or absolute).

        Returns:
            str: Normalized path with forward slashes.
        """
        pass

    @abstractmethod
    def get_temp_local_path(self, remote_path: str) -> str:
        """Get a local file path for processing remote files.

        For local storage: Returns the actual file path.
        For blob storage: Downloads to temporary file and returns temp path.

        Args:
            remote_path: Path to the file (relative or absolute).

        Returns:
            str: Local file path that can be opened by libraries like PyMuPDF.

        Raises:
            FileNotFoundError: If file doesn't exist.
            IOError: If download/access fails.
        """
        pass

    @abstractmethod
    def cleanup_temp_file(self, path: str) -> None:
        """Clean up temporary file if needed.

        For local storage: No-op.
        For blob storage: Deletes temporary file.

        Args:
            path: Path to the temporary file.
        """
        pass

    @abstractmethod
    def is_remote_storage(self) -> bool:
        """Check if this is remote storage requiring temporary files.

        Returns:
            bool: True for remote storage (blob), False for local.
        """
        pass

    @abstractmethod
    def to_relative_path(self, path: str) -> str:
        """Convert file path to relative path from storage root.

        For local storage: Strips the base_dir prefix to get relative path.
        For blob storage: Path is already relative, just normalize it.

        Args:
            path: File path (absolute or relative).

        Returns:
            str: Relative path from storage root (normalized with forward slashes).
                For local storage, relative to base_dir.
                For blob storage, path as-is (already relative).
        """
        pass


class LocalFileService(FileService):
    """A file service implementation that interacts with local files stored in a predefined 'data' directory.

    This class provides methods to retrieve and check the existence of files relative to a base directory.
    """

    def __init__(self):
        """Initializes the LocalFileService by setting the base directory path where data files are located."""
        self.base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "data"))

    def get_file(self, path: str) -> bytes:
        """Reads a file from the specified relative path within the base directory and returns its contents as bytes.

        Args:
            path (str): Relative path to the file from the base directory, or absolute path.
                       If absolute, uses it directly; if relative, joins with base_dir.

        Returns:
            bytes: The contents of the file in binary format.

        Raises:
            FileNotFoundError: If the file does not exist at the specified location.
            IOError: If the file exists but cannot be opened or read.
        """
        # Handle both absolute and relative paths
        if os.path.isabs(path):
            actual_path = path
        else:
            actual_path = os.path.join(self.base_dir, path)

        logger.info(f"Retrieving file from path: {actual_path}")

        if not os.path.exists(actual_path):
            logger.error(f"File not found for location: {actual_path}")
            raise FileNotFoundError(f"File not found for location: {actual_path}")

        try:
            with open(actual_path, 'rb') as file:
                file_content = file.read()
        except Exception as e:
            logger.error(f"File found but could not be opened: {str(e)}")
            raise IOError(f"Failed to open or parse file at {actual_path}: {str(e)}")

        return file_content

    def save_file(self, data: bytes, type: str, path: str) -> bool:
        """Save image file to the specific directory.

        Args:
            data (bytes): Bytes data of file
            type (str): File type or extension
            path (str): Path to save the file (relative or absolute).
                       If relative, joins with base_dir.

        Returns:
            bool: boll value of return

        Raises:
            Exception: When occured unexpected error
            IOError: If failed to save file
        """
        try:
            # Ensure the file path has the correct extension
            if not path.endswith(f".{type}"):
                path = f"{path}.{type}"

            # Handle absolute or relative paths
            if os.path.isabs(path):
                actual_path = path
            else:
                actual_path = os.path.join(self.base_dir, path)

            # Create dir if doesn't exist
            directory = os.path.dirname(actual_path)
            os.makedirs(directory, exist_ok=True)

            # Write the bytes to the file
            with open(actual_path, 'wb') as f:
                f.write(data)

            logger.info(f"File saved successfully to: {actual_path}")
        except IOError as e:
            logger.error(f"Failed to save file at {actual_path}: {str(e)}")
            raise IOError(f"Failed to save file at {actual_path}: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error: {e}")
            raise Exception(f"Unexptected Error while saving at {actual_path}: {str(e)}")

        return True

    def ensure_directory(self, path: str) -> str:
        """Ensure directory exists and return normalized path.

        Args:
            path: Directory path (relative or absolute).

        Returns:
            str: Normalized path with forward slashes.
        """
        # Handle absolute or relative paths
        if os.path.isabs(path):
            actual_path = path
        else:
            actual_path = os.path.join(self.base_dir, path)

        # Create directory if it doesn't exist
        os.makedirs(actual_path, exist_ok=True)
        logger.debug(f"Ensured directory exists: {actual_path}")

        # Return normalized path
        return normalize_path_to_forward_slashes(actual_path)

    def get_temp_local_path(self, remote_path: str) -> str:
        """For local storage, return the actual file path.

        Args:
            remote_path: Path to the file (relative or absolute).

        Returns:
            str: Actual file path.

        Raises:
            FileNotFoundError: If file doesn't exist.
        """
        # Handle absolute or relative paths
        if os.path.isabs(remote_path):
            actual_path = remote_path
        else:
            actual_path = os.path.join(self.base_dir, remote_path)

        # Validate file exists
        if not os.path.exists(actual_path):
            raise FileNotFoundError(f"File not found: {actual_path}")

        logger.debug(f"Using local file path: {actual_path}")
        return actual_path

    def cleanup_temp_file(self, path: str) -> None:
        """No-op for local storage - files are not temporary."""
        pass

    def is_remote_storage(self) -> bool:
        """Local storage is not remote.

        Returns:
            bool: False
        """
        return False

    def to_relative_path(self, path: str) -> str:
        """Convert absolute file path to relative path from base_dir.

        Args:
            path: File path (absolute or relative).

        Returns:
            str: Relative path from base_dir (normalized with forward slashes).

        Example:
            >>> # Assuming base_dir is "/app/data"
            >>> service.to_relative_path("/app/data/Sites/SITE001/file.png")
            'Sites/SITE001/file.png'
        """
        # Normalize to forward slashes
        normalized_path = normalize_path_to_forward_slashes(str(path))
        normalized_base = normalize_path_to_forward_slashes(self.base_dir)

        # If path starts with base_dir, strip it
        if normalized_path.startswith(normalized_base):
            # Remove base_dir prefix and leading slash
            relative = normalized_path[len(normalized_base):].lstrip('/')
            return relative

        # Path is already relative or doesn't contain base_dir
        return normalized_path

    def exists_at_path(self, path: str) -> bool:
        """Checks whether a file exists at the given relative path within the base directory.

        Args:
            path (str): Relative path to the file.

        Returns:
            bool: True if the file exists, False otherwise.
        """
        try:
            actual_path = os.path.join(self.base_dir, path)
            logger.info(f"Checking if file exists at path: {actual_path}")
            return os.path.exists(actual_path)
        except Exception as e:
            logger.error(f"Error checking if path exists at {path}: {str(e)}")
            raise e

    def is_folder_empty(self, path: str) -> bool:
        """Checks whether the folder at the given relative path is empty.

        Args:
            path (str): Relative path to the folder from base_dir.

        Returns:
            bool: True if the folder is empty (no files), False otherwise.
        """
        actual_path = os.path.join(self.base_dir, path)
        logger.info(f"Checking if folder is empty at path: {actual_path}")
        try:
            for root, dirs, files in os.walk(actual_path):
                if files:  # If there's at least one file
                    return False
        except Exception as e:
            logger.error(f"Error when checking if folder {actual_path} is empty: {str(e)}")
            raise e
        return True


class BlobStorageFileService(FileService):
    """File service implementation using Azure Blob Storage.

    Provides file operations (read, write, check existence) against Azure Blob Storage
    while maintaining the same interface as LocalFileService.

    Attributes:
        blob_service_client: Azure BlobServiceClient for storage operations
        container_name: Name of the blob container (e.g., 'ads-data')
    """

    def __init__(
        self,
        account_name: Optional[str] = None,
        container_name: Optional[str] = None,
        credential: Optional[DefaultAzureCredential] = None,
    ):
        """Initialize BlobStorageFileService with Azure Storage configuration.

        Uses DefaultAzureCredential for authentication via Entra ID (Azure AD).
        Supports multiple authentication methods in order of precedence:
        1. Environment variables (service principal)
        2. Managed Identity (in Azure Functions)
        3. Azure CLI (for local development - run 'az login')
        4. Visual Studio Code credentials
        5. Azure PowerShell credentials

        Args:
            account_name: Azure Storage account name (from env if not provided)
            container_name: Blob container name (from env if not provided)
            credential: Optional pre-configured DefaultAzureCredential instance
                       (defaults to new DefaultAzureCredential() if not provided)

        Raises:
            ValueError: If required configuration is missing
            ClientAuthenticationError: If no valid authentication method is available
            ServiceRequestError: If connection to blob storage fails
        """
        # Get configuration from environment if not provided
        self.account_name = account_name or os.getenv("AZURE_STORAGE_ACCOUNT_NAME")
        self.container_name = container_name or os.getenv("AZURE_STORAGE_CONTAINER_NAME")

        # Validate required configuration
        if not self.account_name:
            raise ValueError(
                "Azure Storage account name is required. "
                "Set AZURE_STORAGE_ACCOUNT_NAME environment variable."
            )
        if not self.container_name:
            raise ValueError(
                "Azure Storage container name is required. "
                "Set AZURE_STORAGE_CONTAINER_NAME environment variable."
            )

        # Initialize credential
        if credential is None:
            try:
                credential = DefaultAzureCredential()
                logger.info("Initialized DefaultAzureCredential for Azure Blob Storage")
            except Exception as e:
                raise ClientAuthenticationError(
                    "Failed to initialize Azure credentials. "
                    "For local development, run 'az login'. "
                    f"Error: {str(e)}"
                )

        # Initialize blob service client with default retry policy
        # Uses Azure SDK defaults: ExponentialRetry with 15s initial backoff, 3s increment, 3 retries
        account_url = f"https://{self.account_name}.blob.core.windows.net"
        try:
            self.blob_service_client = BlobServiceClient(
                account_url=account_url,
                credential=credential
            )
            logger.info(
                f"Authenticated to storage account '{self.account_name}' "
                f"container '{self.container_name}' using DefaultAzureCredential"
            )
        except Exception as e:
            raise ServiceRequestError(
                f"Failed to connect to Azure Blob Storage: {str(e)}"
            )

    def _normalize_blob_path(self, path: str) -> str:
        """Normalize local path to blob path format (forward slashes, no leading slash).

        Args:
            path: Local path (may contain backslashes)

        Returns:
            str: Normalized blob path with forward slashes
        """
        # Replace backslashes with forward slashes
        normalized = path.replace("\\", "/")

        # Remove leading slash if present
        normalized = normalized.lstrip("/")

        return normalized

    def get_file(self, path: str) -> bytes:
        """Download blob content as bytes.

        Retries are handled automatically by the BlobServiceClient retry policy.

        Args:
            path: Relative path to blob

        Returns:
            bytes: Blob content

        Raises:
            FileNotFoundError: If blob doesn't exist
            IOError: If download fails after retries
        """
        blob_path = self._normalize_blob_path(path)
        logger.info(f"Downloading blob: {blob_path}")

        try:
            blob_client = self.blob_service_client.get_blob_client(
                container=self.container_name, blob=blob_path
            )
            return blob_client.download_blob().readall()
        except ResourceNotFoundError:
            logger.error(f"Blob not found: {blob_path}")
            raise FileNotFoundError(f"Blob not found: {blob_path}")
        except Exception as e:
            logger.error(f"Failed to download blob {blob_path}: {e}")
            raise IOError(f"Failed to download blob: {e}")

    def save_file(self, data: bytes, type: str, path: str) -> bool:
        """Upload bytes to blob storage.

        Retries are handled automatically by the BlobServiceClient retry policy.

        Args:
            data: Bytes data to upload
            type: File type/extension (e.g., 'png', 'pdf')
            path: Relative path for blob

        Returns:
            bool: True if upload succeeded

        Raises:
            IOError: If upload fails after retries
        """
        # Ensure the file path has the correct extension
        if not path.endswith(f".{type}"):
            path = f"{path}.{type}"

        blob_path = self._normalize_blob_path(path)
        logger.info(f"Uploading blob: {blob_path}")

        try:
            blob_client = self.blob_service_client.get_blob_client(
                container=self.container_name, blob=blob_path
            )
            blob_client.upload_blob(data, overwrite=True)
            logger.info(f"Successfully uploaded blob: {blob_path}")
            return True
        except Exception as e:
            logger.error(f"Failed to upload blob {blob_path}: {e}")
            raise IOError(f"Failed to upload blob: {e}")

    def exists_at_path(self, path: str) -> bool:
        """Check if blob exists at path.

        Args:
            path: Relative path to check

        Returns:
            bool: True if blob exists
        """
        blob_path = self._normalize_blob_path(path)

        try:
            blob_client = self.blob_service_client.get_blob_client(
                container=self.container_name, blob=blob_path
            )
            return blob_client.exists()
        except Exception as e:
            logger.warning(f"Error checking blob existence at {blob_path}: {e}")
            return False

    def is_folder_empty(self, path: str) -> bool:
        """Check if virtual folder is empty (no blobs with prefix).

        Args:
            path: Virtual folder path (prefix)

        Returns:
            bool: True if no blobs exist with this prefix
        """
        blob_prefix = self._normalize_blob_path(path)
        # Ensure prefix ends with / for folder-like behavior
        if not blob_prefix.endswith("/"):
            blob_prefix += "/"

        try:
            container_client = self.blob_service_client.get_container_client(
                self.container_name
            )
            # List blobs with the prefix, limit to 1 for efficiency
            blob_list = container_client.list_blobs(name_starts_with=blob_prefix, results_per_page=1)
            # Check if any blob exists
            for _ in blob_list:
                return False  # Found at least one blob
            return True  # No blobs found
        except Exception as e:
            logger.error(f"Error checking if folder {blob_prefix} is empty: {e}")
            raise e

    def list_blobs_in_folder(self, path: str) -> list[str]:
        """List all blob names in virtual folder.

        Args:
            path: Virtual folder path (prefix)

        Returns:
            list[str]: List of blob names (relative paths)
        """
        blob_prefix = self._normalize_blob_path(path)
        # Ensure prefix ends with / for folder-like behavior
        if not blob_prefix.endswith("/"):
            blob_prefix += "/"

        try:
            container_client = self.blob_service_client.get_container_client(
                self.container_name
            )
            blob_names = []
            for blob in container_client.list_blobs(name_starts_with=blob_prefix):
                blob_name = blob.name
                blob_names.append(blob_name)
            return blob_names
        except Exception as e:
            logger.error(f"Error listing blobs in folder {blob_prefix}: {e}")
            raise IOError(f"Failed to list blobs in folder: {e}")

    def ensure_directory(self, path: str) -> str:
        """For blob storage, just normalize and return path (no actual directory creation).

        Args:
            path: Directory path.

        Returns:
            str: Normalized path with forward slashes.
        """
        # Blob storage doesn't have directories, just normalize the path
        normalized = normalize_path_to_forward_slashes(path)
        logger.debug(f"Normalized blob path: {normalized}")
        return normalized

    def get_temp_local_path(self, remote_path: str) -> str:
        """Download blob to temporary file and return local path.

        Args:
            remote_path: Blob path.

        Returns:
            str: Local path to temporary file.

        Raises:
            FileNotFoundError: If blob doesn't exist.
            IOError: If download fails.
        """
        import tempfile
        from pathlib import Path

        logger.info(f"Downloading blob to temp file: {remote_path}")

        try:
            # Download blob data
            blob_data = self.get_file(remote_path)

            # Create temp file with same extension
            suffix = Path(remote_path).suffix
            temp_file = tempfile.NamedTemporaryFile(
                suffix=suffix,
                delete=False
            )
            temp_file.write(blob_data)
            temp_file.flush()
            temp_file.close()

            logger.info(f"Downloaded blob to: {temp_file.name}")
            return temp_file.name

        except FileNotFoundError:
            raise
        except Exception as e:
            error_msg = f"Failed to download blob {remote_path} to temp file: {str(e)}"
            logger.error(error_msg, exc_info=True)
            raise IOError(error_msg) from e

    def cleanup_temp_file(self, path: str) -> None:
        """Delete temporary file with proper error handling.

        Args:
            path: Path to temporary file.
        """
        if not path or not os.path.exists(path):
            return

        try:
            # Small delay to ensure file handle is fully released (Windows)
            time.sleep(0.1)
            os.unlink(path)
            logger.info(f"Cleaned up temporary file: {path}")
        except PermissionError as e:
            logger.warning(
                f"Permission denied deleting temporary file {path}: {e}. "
                f"File may still be in use or locked."
            )
        except Exception as e:
            logger.warning(f"Failed to delete temporary file {path}: {e}")

    def is_remote_storage(self) -> bool:
        """Blob storage is remote storage.

        Returns:
            bool: True
        """
        return True

    def to_relative_path(self, path: str) -> str:
        r"""Convert path to relative blob path (already relative, just normalize).

        For blob storage, paths are always relative to the container root.
        This method just normalizes the path separators.

        Args:
            path: File path (should already be relative for blob storage).

        Returns:
            str: Normalized relative path with forward slashes.

        Example:
            >>> service.to_relative_path("Sites\\SITE001\\file.png")
            'Sites/SITE001/file.png'
        """
        # For blob storage, paths are already relative, just normalize
        return normalize_path_to_forward_slashes(str(path))


def create_file_service() -> FileService:
    """Factory function to create the appropriate FileService based on configuration.

    Returns:
        FileService: Either LocalFileService or BlobStorageFileService based on
                     FILE_STORAGE_TYPE environment variable.

    Raises:
        ValueError: If FILE_STORAGE_TYPE is invalid or required config is missing.
    """
    storage_type = os.getenv("FILE_STORAGE_TYPE", "local").lower()

    if storage_type == "local":
        logger.info("Using LocalFileService for file operations")
        return LocalFileService()
    elif storage_type == "blob":
        logger.info("Using BlobStorageFileService for file operations")
        return BlobStorageFileService()
    else:
        raise ValueError(
            f"Invalid FILE_STORAGE_TYPE: '{storage_type}'. "
            "Valid options are: 'local', 'blob'"
        )
