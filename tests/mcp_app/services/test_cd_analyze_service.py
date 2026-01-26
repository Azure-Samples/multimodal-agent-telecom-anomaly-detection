# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Tests for CDAnalyzeService class.

This module contains unit tests for the CDAnalyzeService class,
including initialization, error handling, retry logic, and one integration test.
"""

# import time
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from mcp_app.services.cd_analyze_service import (MAX_RETRIES_PER_PAGE,
                                                 CDAnalyzeService)


class TestCDAnalyzeServiceInitialization:
    """Test suite for CDAnalyzeService initialization."""

    def test_initialization_success(self):
        """Test successful initialization of CDAnalyzeService."""
        service = CDAnalyzeService()
        assert service is not None
        assert isinstance(service, CDAnalyzeService)
        assert service.file_service is not None


class TestGetPageImageDirectory:
    """Test suite for _get_page_image_directory method."""

    def test_get_page_image_directory_with_site_id(self):
        """Test directory path generation with valid site ID."""
        service = CDAnalyzeService()
        site_id = "SITE001"
        result = service._get_page_image_directory(site_id)

        assert isinstance(result, str)
        assert "Sites" in result
        assert site_id in result
        assert "cd_page_images" in result


class TestExtractPageInfoWithRetry:
    """Test suite for _extract_page_info_with_retry method."""

    @patch("mcp_app.services.cd_analyze_service.LLMRequestManager.from_environment")
    def test_extract_success_first_attempt(self, mock_llm_from_env):
        """Test successful extraction on first attempt."""
        service = CDAnalyzeService()
        service.file_service.get_file = Mock(return_value=b"fake_image_bytes")

        mock_manager = Mock()
        mock_manager.complete_with_multiple_images_with_structured_output.return_value = {
            "sheet_number": "T-1",
            "category": "Title Page"
        }
        mock_llm_from_env.return_value = mock_manager

        result = service._extract_page_info_with_retry(
            page_index=0,
            image_path=Path("/tmp/test/page.png"),
            system_message="test system",
            user_message="test user"
        )

        assert result is not None
        assert result["sheet_number"] == "T-1"
        assert mock_manager.complete_with_multiple_images_with_structured_output.call_count == 1

    @patch("mcp_app.services.cd_analyze_service.time.sleep")
    @patch("mcp_app.services.cd_analyze_service.LLMRequestManager.from_environment")
    def test_extract_success_after_retry(self, mock_llm_from_env, mock_sleep):
        """Test successful extraction after one retry."""
        service = CDAnalyzeService()
        service.file_service.get_file = Mock(return_value=b"fake_image_bytes")

        mock_manager = Mock()
        # Simulate first attempt failure (None) then success dict
        mock_manager.complete_with_multiple_images_with_structured_output.side_effect = [
            None,
            {"sheet_number": "A-1", "category": ["Antenna Plan Diagram", "Mounting Details"]}
        ]
        mock_llm_from_env.return_value = mock_manager

        result = service._extract_page_info_with_retry(
            page_index=1,
            image_path=Path("/tmp/test/page.png"),
            system_message="test system",
            user_message="test user"
        )

        assert result is not None
        assert result["sheet_number"] == "A-1"
        assert mock_manager.complete_with_multiple_images_with_structured_output.call_count == 2
        mock_sleep.assert_called_once_with(1)

    @patch("mcp_app.services.cd_analyze_service.time.sleep")
    @patch("mcp_app.services.cd_analyze_service.LLMRequestManager.from_environment")
    def test_extract_fails_all_retries(self, mock_llm_from_env, mock_sleep):
        """Test extraction fails after all retries exhausted."""
        service = CDAnalyzeService()
        service.file_service.get_file = Mock(return_value=b"fake_image_bytes")

        mock_manager = Mock()
        mock_manager.complete_with_multiple_images_with_structured_output.return_value = None  # Always fails
        mock_llm_from_env.return_value = mock_manager

        result = service._extract_page_info_with_retry(
            page_index=2,
            image_path=Path("/tmp/test/page.png"),
            system_message="test system",
            user_message="test user"
        )

        assert result is None
        assert mock_manager.complete_with_multiple_images_with_structured_output.call_count == MAX_RETRIES_PER_PAGE + 1
        assert mock_sleep.call_count == MAX_RETRIES_PER_PAGE

    @patch("mcp_app.services.cd_analyze_service.LLMRequestManager.from_environment")
    def test_extract_multi_category_success(self, mock_llm_from_env):
        """Test extraction returns multiple categories as a list."""
        service = CDAnalyzeService()
        service.file_service.get_file = Mock(return_value=b"fake_image_bytes")

        mock_manager = Mock()
        mock_manager.complete_with_multiple_images_with_structured_output.return_value = {
            "sheet_number": "E-5",
            "category": ["Electrical Details", "Grounding Details"]
        }
        mock_llm_from_env.return_value = mock_manager

        result = service._extract_page_info_with_retry(
            page_index=3,
            image_path=Path("/tmp/test/page.png"),
            system_message="test system",
            user_message="test user"
        )

        assert result is not None
        assert isinstance(result["category"], list)
        assert "Electrical Details" in result["category"]
        assert mock_manager.complete_with_multiple_images_with_structured_output.call_count == 1


class TestGetCDPdfDrawingIndex:
    """Test suite for get_CD_pdf_drawing_index method."""

    def test_empty_pdf_path_raises_error(self):
        """Test that ValueError is raised when pdf_path is empty."""
        service = CDAnalyzeService()

        with pytest.raises(ValueError, match="pdf_path is required"):
            service.get_CD_pdf_drawing_index("", "TEST_SITE")

    def test_empty_site_id_raises_error(self):
        """Test that ValueError is raised when site_id is empty."""
        service = CDAnalyzeService()

        with pytest.raises(ValueError, match="site_id is required"):
            service.get_CD_pdf_drawing_index("/tmp/test/cd.pdf", "")

    def test_none_path_raises_error(self):
        """Test that ValueError is raised when path is None."""
        service = CDAnalyzeService()

        with pytest.raises(ValueError, match="pdf_path is required"):
            service.get_CD_pdf_drawing_index(None, "TEST_SITE")  # type: ignore

    def test_file_not_found_raises_error(self):
        """Test that FileNotFoundError is raised when PDF doesn't exist."""
        service = CDAnalyzeService()
        non_existent_path = "/tmp/nonexistent/path/to/file.pdf"

        # Mock file_service to raise FileNotFoundError
        with patch.object(service.file_service, 'get_temp_local_path') as mock_get_path:
            mock_get_path.side_effect = FileNotFoundError(f"File not found: {non_existent_path}")

            with pytest.raises(FileNotFoundError, match="PDF file cannot be found"):
                service.get_CD_pdf_drawing_index(non_existent_path, "TEST_SITE")

    @patch("mcp_app.services.cd_analyze_service.fitz.open")
    def test_pdf_open_failure_raises_runtime_error(self, mock_fitz_open):
        """Test that RuntimeError is raised when PDF cannot be opened."""
        mock_fitz_open.side_effect = Exception("Corrupted PDF")

        service = CDAnalyzeService()
        # Mock file_service to return a valid path
        with patch.object(service.file_service, 'get_temp_local_path') as mock_get_path:
            mock_get_path.return_value = "/tmp/test/corrupted.pdf"

            with patch.object(service.file_service, 'cleanup_temp_file'):
                with pytest.raises(RuntimeError, match="Failed to open PDF file"):
                    service.get_CD_pdf_drawing_index("/tmp/test/corrupted.pdf", "TEST_SITE")

    @patch("mcp_app.services.cd_analyze_service.fitz.open")
    def test_empty_pdf_returns_empty_index(self, mock_fitz_open):
        """Test that empty PDF (0 pages) returns empty drawing index."""
        mock_pdf = Mock()
        mock_pdf.__len__ = Mock(return_value=0)
        mock_pdf.close = Mock()
        mock_fitz_open.return_value = mock_pdf

        service = CDAnalyzeService()
        # Mock file_service methods
        with patch.object(service.file_service, 'get_temp_local_path') as mock_get_path:
            mock_get_path.return_value = "/tmp/test/empty.pdf"

            with patch.object(service.file_service, 'cleanup_temp_file'):
                # Mock the cache check to return False
                with patch.object(service, '_get_index_cache_path') as mock_cache_path:
                    mock_cache_path.return_value = ("/tmp/test/cache.json", False)

                    result = service.get_CD_pdf_drawing_index("/tmp/test/empty.pdf", "TEST_SITE")

                    assert "drawing_index" in result
                    assert len(result["drawing_index"]) == 0

    @patch("mcp_app.services.cd_analyze_service.fitz.open")
    @patch("mcp_app.services.cd_analyze_service.convert_pdf_page_to_image")
    def test_logs_timing_information(
        self,
        mock_convert,
        mock_fitz_open,
        caplog
    ):
        """Test that timing information is logged."""
        mock_pdf = Mock()
        mock_pdf.__len__ = Mock(return_value=1)
        mock_pdf.close = Mock()
        mock_fitz_open.return_value = mock_pdf

        mock_convert.return_value = Path("/tmp/test/page.png")

        service = CDAnalyzeService()

        # Mock file_service methods
        with patch.object(service.file_service, 'get_temp_local_path') as mock_get_path:
            mock_get_path.return_value = "/tmp/test/cd.pdf"

            with patch.object(service.file_service, 'cleanup_temp_file'):
                # Mock the cache check to return False so we actually process the PDF
                with patch.object(service, '_get_index_cache_path') as mock_cache_path:
                    mock_cache_path.return_value = ("/tmp/test/cache.json", False)

                    with patch.object(service, '_extract_page_info_with_retry') as mock_extract:
                        mock_extract.return_value = {"sheet_number": "T-1", "category": ["Title Page", "General Notes"]}

                        with patch.object(service.file_service, 'save_file'):  # Mock cache save
                            with caplog.at_level("INFO"):
                                _ = service.get_CD_pdf_drawing_index("/tmp/test/cd.pdf", "TEST_SITE")

                        # Check logs contain timing info
                        assert any("Starting CD PDF indexing" in record.message for record in caplog.records)
                        assert any("CD PDF indexing completed" in record.message for record in caplog.records)
                        assert any("Time elapsed:" in record.message for record in caplog.records)
