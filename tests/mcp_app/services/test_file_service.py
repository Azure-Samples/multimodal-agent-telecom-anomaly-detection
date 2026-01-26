# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

import unittest
import os
from unittest.mock import patch, mock_open, Mock
from mcp_app.services.file_service import LocalFileService, BlobStorageFileService, create_file_service
from azure.core.exceptions import ResourceNotFoundError


class TestLocalFileService(unittest.TestCase):

    def setUp(self):
        self.service = LocalFileService()
        self.test_file_name = "test.json"
        self.test_file_path = os.path.join(self.service.base_dir, self.test_file_name)
        self.test_folder_name = "test_folder"

    @patch("os.path.exists")
    def test_exists_at_path_true(self, mock_exists):
        mock_exists.return_value = True
        self.assertTrue(self.service.exists_at_path(self.test_file_name))

    @patch("os.path.exists")
    def test_exists_at_path_false(self, mock_exists):
        mock_exists.return_value = False
        self.assertFalse(self.service.exists_at_path(self.test_file_name))

    @patch("os.path.exists")
    @patch("builtins.open", new_callable=mock_open, read_data=b'{"key": "value"}')
    def test_get_file_success(self, mock_file, mock_exists):
        mock_exists.return_value = True
        content = self.service.get_file(self.test_file_name)
        self.assertEqual(content, b'{"key": "value"}')

    @patch("os.path.exists")
    def test_get_file_not_found(self, mock_exists):
        mock_exists.return_value = False
        with self.assertRaises(FileNotFoundError):
            self.service.get_file(self.test_file_name)

    @patch("os.path.exists")
    @patch("builtins.open", side_effect=IOError("Permission denied"))
    def test_get_file_io_error(self, mock_file, mock_exists):
        mock_exists.return_value = True
        with self.assertRaises(IOError):
            self.service.get_file(self.test_file_name)

    @patch("os.walk")
    def test_is_folder_empty_true(self, mock_walk):
        mock_walk.return_value = [("some/path", [], [])]
        self.assertTrue(self.service.is_folder_empty(self.test_folder_name))

    @patch("os.walk")
    def test_is_folder_empty_false(self, mock_walk):
        mock_walk.return_value = [("some/path", [], ["file.jpg"])]
        self.assertFalse(self.service.is_folder_empty(self.test_folder_name))

    @patch("os.walk", side_effect=Exception("Unexpected error"))
    def test_is_folder_empty_exception(self, mock_walk):
        with self.assertRaises(Exception) as context:
            self.service.is_folder_empty(self.test_folder_name)
        self.assertIn("Unexpected error", str(context.exception))


class TestBlobStorageFileServiceInit(unittest.TestCase):
    """Tests for BlobStorageFileService initialization."""

    @patch("mcp_app.services.file_service.DefaultAzureCredential")
    @patch("mcp_app.services.file_service.BlobServiceClient")
    def test_init_with_env_vars(self, mock_blob_client, mock_credential):
        """Test initialization with environment variables."""
        with patch.dict(
            os.environ,
            {
                "AZURE_STORAGE_ACCOUNT_NAME": "teststorage",
                "AZURE_STORAGE_CONTAINER_NAME": "testcontainer",
            },
        ):
            service = BlobStorageFileService()

            self.assertEqual(service.account_name, "teststorage")
            self.assertEqual(service.container_name, "testcontainer")
            mock_credential.assert_called_once()
            mock_blob_client.assert_called_once()

    @patch("mcp_app.services.file_service.DefaultAzureCredential")
    @patch("mcp_app.services.file_service.BlobServiceClient")
    def test_init_with_explicit_params(self, mock_blob_client, mock_credential):
        """Test initialization with explicit parameters."""
        service = BlobStorageFileService(
            account_name="explicit_account",
            container_name="explicit_container",
        )

        self.assertEqual(service.account_name, "explicit_account")
        self.assertEqual(service.container_name, "explicit_container")

    def test_init_missing_account_name(self):
        """Test that ValueError is raised when account name is missing."""
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(ValueError):
                BlobStorageFileService()

    @patch("mcp_app.services.file_service.DefaultAzureCredential")
    def test_init_missing_container_name(self, mock_credential):
        """Test that ValueError is raised when container name is missing."""
        with patch.dict(
            os.environ, {"AZURE_STORAGE_ACCOUNT_NAME": "test"}, clear=True
        ):
            with self.assertRaises(ValueError):
                BlobStorageFileService()


class TestBlobStorageFileServicePathNormalization(unittest.TestCase):
    """Tests for path normalization."""

    @patch("mcp_app.services.file_service.DefaultAzureCredential")
    @patch("mcp_app.services.file_service.BlobServiceClient")
    def test_normalize_blob_path_windows_to_unix(
        self, mock_blob_client, mock_credential
    ):
        """Test conversion of Windows paths to Unix-style blob paths."""
        service = BlobStorageFileService(
            account_name="test", container_name="test"
        )

        result = service._normalize_blob_path("Sites\\SITE001\\file.pdf")
        self.assertEqual(result, "Sites/SITE001/file.pdf")

    @patch("mcp_app.services.file_service.DefaultAzureCredential")
    @patch("mcp_app.services.file_service.BlobServiceClient")
    def test_normalize_blob_path_removes_leading_slash(
        self, mock_blob_client, mock_credential
    ):
        """Test that leading slashes are removed."""
        service = BlobStorageFileService(
            account_name="test", container_name="test"
        )

        result = service._normalize_blob_path("/Sites/file.pdf")
        self.assertEqual(result, "Sites/file.pdf")


class TestBlobStorageFileServiceGetFile(unittest.TestCase):
    """Tests for get_file method."""

    @patch("mcp_app.services.file_service.DefaultAzureCredential")
    @patch("mcp_app.services.file_service.BlobServiceClient")
    def test_get_file_success(self, mock_blob_client, mock_credential):
        """Test successful file download."""
        # Setup mocks
        mock_blob_data = b"test file content"
        mock_download = Mock()
        mock_download.readall.return_value = mock_blob_data

        mock_blob_instance = Mock()
        mock_blob_instance.download_blob.return_value = mock_download

        mock_service_client = Mock()
        mock_service_client.get_blob_client.return_value = mock_blob_instance
        mock_blob_client.return_value = mock_service_client

        # Create service and test
        service = BlobStorageFileService(account_name="test", container_name="test")
        result = service.get_file("test/file.pdf")

        self.assertEqual(result, mock_blob_data)
        mock_service_client.get_blob_client.assert_called_once()

    @patch("mcp_app.services.file_service.DefaultAzureCredential")
    @patch("mcp_app.services.file_service.BlobServiceClient")
    def test_get_file_not_found(self, mock_blob_client, mock_credential):
        """Test FileNotFoundError when blob doesn't exist."""
        # Setup mocks
        mock_blob_instance = Mock()
        mock_blob_instance.download_blob.side_effect = ResourceNotFoundError(
            "Blob not found"
        )

        mock_service_client = Mock()
        mock_service_client.get_blob_client.return_value = mock_blob_instance
        mock_blob_client.return_value = mock_service_client

        # Create service and test
        service = BlobStorageFileService(account_name="test", container_name="test")

        with self.assertRaises(FileNotFoundError):
            service.get_file("nonexistent.pdf")


class TestBlobStorageFileServiceSaveFile(unittest.TestCase):
    """Tests for save_file method."""

    @patch("mcp_app.services.file_service.DefaultAzureCredential")
    @patch("mcp_app.services.file_service.BlobServiceClient")
    def test_save_file_success(self, mock_blob_client, mock_credential):
        """Test successful file upload."""
        # Setup mocks
        mock_blob_instance = Mock()
        mock_blob_instance.upload_blob.return_value = None

        mock_service_client = Mock()
        mock_service_client.get_blob_client.return_value = mock_blob_instance
        mock_blob_client.return_value = mock_service_client

        # Create service and test
        service = BlobStorageFileService(account_name="test", container_name="test")
        result = service.save_file(b"test data", "png", "test/image.png")

        self.assertTrue(result)
        mock_blob_instance.upload_blob.assert_called_once_with(
            b"test data", overwrite=True
        )


class TestBlobStorageFileServiceExistsAtPath(unittest.TestCase):
    """Tests for exists_at_path method."""

    @patch("mcp_app.services.file_service.DefaultAzureCredential")
    @patch("mcp_app.services.file_service.BlobServiceClient")
    def test_exists_at_path_true(self, mock_blob_client, mock_credential):
        """Test exists_at_path returns True when blob exists."""
        # Setup mocks
        mock_blob_instance = Mock()
        mock_blob_instance.exists.return_value = True

        mock_service_client = Mock()
        mock_service_client.get_blob_client.return_value = mock_blob_instance
        mock_blob_client.return_value = mock_service_client

        # Create service and test
        service = BlobStorageFileService(account_name="test", container_name="test")
        result = service.exists_at_path("test/file.pdf")

        self.assertTrue(result)

    @patch("mcp_app.services.file_service.DefaultAzureCredential")
    @patch("mcp_app.services.file_service.BlobServiceClient")
    def test_exists_at_path_false(self, mock_blob_client, mock_credential):
        """Test exists_at_path returns False when blob doesn't exist."""
        # Setup mocks
        mock_blob_instance = Mock()
        mock_blob_instance.exists.return_value = False

        mock_service_client = Mock()
        mock_service_client.get_blob_client.return_value = mock_blob_instance
        mock_blob_client.return_value = mock_service_client

        # Create service and test
        service = BlobStorageFileService(account_name="test", container_name="test")
        result = service.exists_at_path("test/nonexistent.pdf")

        self.assertFalse(result)


class TestBlobStorageFileServiceIsFolderEmpty(unittest.TestCase):
    """Tests for is_folder_empty method."""

    @patch("mcp_app.services.file_service.DefaultAzureCredential")
    @patch("mcp_app.services.file_service.BlobServiceClient")
    def test_is_folder_empty_true(self, mock_blob_client, mock_credential):
        """Test is_folder_empty returns True when no blobs exist."""
        # Setup mocks - empty iterator
        mock_container_client = Mock()
        mock_container_client.list_blobs.return_value = iter([])

        mock_service_client = Mock()
        mock_service_client.get_container_client.return_value = mock_container_client
        mock_blob_client.return_value = mock_service_client

        # Create service and test
        service = BlobStorageFileService(account_name="test", container_name="test")
        result = service.is_folder_empty("test/folder")

        self.assertTrue(result)

    @patch("mcp_app.services.file_service.DefaultAzureCredential")
    @patch("mcp_app.services.file_service.BlobServiceClient")
    def test_is_folder_empty_false(self, mock_blob_client, mock_credential):
        """Test is_folder_empty returns False when blobs exist."""
        # Setup mocks - iterator with one blob
        mock_blob = Mock()
        mock_blob.name = "test/folder/file.pdf"

        mock_container_client = Mock()
        mock_container_client.list_blobs.return_value = iter([mock_blob])

        mock_service_client = Mock()
        mock_service_client.get_container_client.return_value = mock_container_client
        mock_blob_client.return_value = mock_service_client

        # Create service and test
        service = BlobStorageFileService(account_name="test", container_name="test")
        result = service.is_folder_empty("test/folder")

        self.assertFalse(result)


class TestBlobStorageFileServiceListBlobs(unittest.TestCase):
    """Tests for list_blobs_in_folder method."""

    @patch("mcp_app.services.file_service.DefaultAzureCredential")
    @patch("mcp_app.services.file_service.BlobServiceClient")
    def test_list_blobs_in_folder(self, mock_blob_client, mock_credential):
        """Test listing blobs in a folder."""
        # Setup mocks
        mock_blob1 = Mock()
        mock_blob1.name = "test/folder/file1.pdf"
        mock_blob2 = Mock()
        mock_blob2.name = "test/folder/file2.pdf"
        mock_blob3 = Mock()
        mock_blob3.name = "test/folder/subfolder/file3.pdf"
        mock_blobs = [mock_blob1, mock_blob2, mock_blob3]
        mock_container_client = Mock()
        mock_container_client.list_blobs.return_value = iter(mock_blobs)
        mock_service_client = Mock()
        mock_service_client.get_container_client.return_value = mock_container_client
        mock_blob_client.return_value = mock_service_client

        # Create service and test
        service = BlobStorageFileService(account_name="test", container_name="test")
        result = service.list_blobs_in_folder("test/folder")

        self.assertEqual(len(result), 3)
        self.assertIn("test/folder/file1.pdf", result)
        self.assertIn("test/folder/file2.pdf", result)
        self.assertIn("test/folder/subfolder/file3.pdf", result)


class TestCreateFileServiceFactory(unittest.TestCase):
    """Tests for create_file_service factory function."""

    def test_create_file_service_local(self):
        """Test factory returns LocalFileService for local storage type."""
        with patch.dict(os.environ, {"FILE_STORAGE_TYPE": "local"}):
            service = create_file_service()
            self.assertIsInstance(service, LocalFileService)

    def test_create_file_service_local_default(self):
        """Test factory returns LocalFileService when no env var is set."""
        with patch.dict(os.environ, {}, clear=True):
            service = create_file_service()
            self.assertIsInstance(service, LocalFileService)

    @patch("mcp_app.services.file_service.BlobStorageFileService")
    def test_create_file_service_blob(self, mock_blob_service):
        """Test factory returns BlobStorageFileService for blob storage type."""
        with patch.dict(os.environ, {"FILE_STORAGE_TYPE": "blob"}):
            create_file_service()
            mock_blob_service.assert_called_once()

    def test_create_file_service_invalid_type(self):
        """Test factory raises ValueError for invalid storage type."""
        with patch.dict(os.environ, {"FILE_STORAGE_TYPE": "invalid"}):
            with self.assertRaises(ValueError):
                create_file_service()

    def test_create_file_service_case_insensitive(self):
        """Test factory handles case-insensitive storage type."""
        with patch.dict(os.environ, {"FILE_STORAGE_TYPE": "LOCAL"}):
            service = create_file_service()
            self.assertIsInstance(service, LocalFileService)


if __name__ == "__main__":
    unittest.main()
