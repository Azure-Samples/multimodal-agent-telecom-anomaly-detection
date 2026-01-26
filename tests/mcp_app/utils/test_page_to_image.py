# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Unit Tests for PDF to Image Converter Utility.

Run tests with:
    python -m pytest test_pdf_to_image_converter.py -v
"""

import os
import shutil
import tempfile

import fitz  # PyMuPDF
import pytest
from mcp_app.utils.page_to_image import convert_pdf_page_to_image


class TestPDFConversion:
    """Test suite for PDF to image conversion functionality."""

    @pytest.fixture
    def temp_dir(self):
        """Create a temporary directory for test outputs."""
        temp_path = tempfile.mkdtemp()

        yield temp_path
        # Cleanup after test
        if os.path.exists(temp_path):
            shutil.rmtree(temp_path)

    @pytest.fixture
    def sample_pdf(self, temp_dir):
        """Create a simple test PDF file."""
        pdf_path = os.path.join(temp_dir, "test_document.pdf")
        doc = fitz.open()

        # Add 3 pages with different content
        for i in range(3):
            page = doc.new_page(width=595, height=842)  # A4 size
            text = f"Test Page {i + 1}"
            page.insert_text((100, 100), text, fontsize=20)

            # Draw a simple shape to make pages distinguishable
            rect = fitz.Rect(50 + i * 50, 50, 150 + i * 50, 150)
            page.draw_rect(rect, color=(0, 0, 0), width=2)

        doc.save(pdf_path)
        doc.close()

        return pdf_path

    def test_valid_page_rendering(self, sample_pdf, temp_dir):
        """Test successful rendering of a valid PDF page."""
        output_dir = os.path.join(temp_dir, "output")

        result = convert_pdf_page_to_image(
            pdf_path=sample_pdf,
            page_number=1,
            output_dir=output_dir,
            dpi=150  # Lower DPI for faster tests
        )

        # Verify output file exists
        assert os.path.exists(result)
        assert result.endswith("test_document_page_1.png")

        # Verify it's a valid PNG
        assert os.path.getsize(result) > 0

    def test_all_pages_rendering(self, sample_pdf, temp_dir):
        """Test rendering all pages in a PDF."""
        output_dir = os.path.join(temp_dir, "output")

        # Render all 3 pages
        for page_num in range(1, 4):
            result = convert_pdf_page_to_image(
                pdf_path=sample_pdf,
                page_number=page_num,
                output_dir=output_dir,
                dpi=150
            )
            assert os.path.exists(result)
            assert f"page_{page_num}.png" in result

    def test_invalid_page_number_too_high(self, sample_pdf, temp_dir):
        """Test handling of page number exceeding PDF page count."""
        with pytest.raises(ValueError) as exc_info:
            convert_pdf_page_to_image(
                pdf_path=sample_pdf,
                page_number=999,  # PDF only has 3 pages
                output_dir=temp_dir
            )

        assert "out of range" in str(exc_info.value).lower()

    def test_invalid_page_number_zero(self, sample_pdf, temp_dir):
        """Test handling of page number 0."""
        with pytest.raises(ValueError) as exc_info:
            convert_pdf_page_to_image(
                pdf_path=sample_pdf,
                page_number=0,
                output_dir=temp_dir
            )

        assert "out of range" in str(exc_info.value).lower()

    def test_missing_pdf_file(self, temp_dir):
        """Test handling of non-existent PDF file."""
        nonexistent_pdf = os.path.join(temp_dir, "does_not_exist.pdf")

        with pytest.raises(Exception) as exc_info:
            convert_pdf_page_to_image(
                pdf_path=nonexistent_pdf,
                page_number=1,
                output_dir=temp_dir
            )

        error_msg = str(exc_info.value).lower()
        assert "not found" in error_msg or "no such file" in error_msg

    def test_output_directory_creation(self, sample_pdf, temp_dir):
        """Test that output directory is created if it doesn't exist."""
        nested_output = os.path.join(temp_dir, "level1", "level2", "level3")

        result = convert_pdf_page_to_image(
            pdf_path=sample_pdf,
            page_number=1,
            output_dir=nested_output,
            dpi=150
        )

        # Verify nested directory was created
        assert os.path.exists(nested_output)
        assert os.path.exists(result)

    def test_filename_convention(self, sample_pdf, temp_dir):
        """Test that output filename follows the naming convention."""
        result = convert_pdf_page_to_image(
            pdf_path=sample_pdf,
            page_number=2,  # Using page 2
            output_dir=temp_dir,
            dpi=150
        )

        filename = os.path.basename(result)
        # Should be: test_document_page_2.png
        assert filename == "test_document_page_2.png"

    def test_custom_dpi(self, sample_pdf, temp_dir):
        """Test rendering with different DPI values."""
        low_dpi_result = convert_pdf_page_to_image(
            pdf_path=sample_pdf,
            page_number=1,
            output_dir=os.path.join(temp_dir, "low"),
            dpi=72
        )

        high_dpi_result = convert_pdf_page_to_image(
            pdf_path=sample_pdf,
            page_number=1,
            output_dir=os.path.join(temp_dir, "high"),
            dpi=300
        )

        # Both should exist
        assert os.path.exists(low_dpi_result)
        assert os.path.exists(high_dpi_result)

        # Higher DPI should produce larger file
        low_size = os.path.getsize(low_dpi_result)
        high_size = os.path.getsize(high_dpi_result)
        assert high_size > low_size

    def test_corrupted_pdf_handling(self, temp_dir):
        """Test handling of corrupted PDF file."""
        corrupted_pdf = os.path.join(temp_dir, "corrupted.pdf")

        # Create a file that's not a valid PDF
        with open(corrupted_pdf, 'w') as f:
            f.write("This is not a PDF file")

        with pytest.raises(Exception) as exc_info:
            convert_pdf_page_to_image(
                pdf_path=corrupted_pdf,
                page_number=1,
                output_dir=temp_dir
            )

        assert "invalid" in str(exc_info.value).lower() or \
               "corrupted" in str(exc_info.value).lower()

    def test_directory_as_pdf_path(self, temp_dir):
        """Test handling when a directory path is provided instead of file."""
        with pytest.raises(Exception) as exc_info:
            convert_pdf_page_to_image(
                pdf_path=temp_dir,  # This is a directory
                page_number=1,
                output_dir=temp_dir
            )

        # Check for error message indicating file issue
        error_msg = str(exc_info.value).lower()
        assert "failed" in error_msg or "permission" in error_msg or "not found" in error_msg

    def test_absolute_path_return(self, sample_pdf, temp_dir):
        """Test that function returns absolute path."""
        result = convert_pdf_page_to_image(
            pdf_path=sample_pdf,
            page_number=1,
            output_dir=temp_dir,
            dpi=150
        )

        assert os.path.isabs(result)

    def test_overwrite_existing_image(self, sample_pdf, temp_dir):
        """Test that existing images are overwritten."""
        output_dir = os.path.join(temp_dir, "overwrite_test")

        # Create first image
        result1 = convert_pdf_page_to_image(
            pdf_path=sample_pdf,
            page_number=1,
            output_dir=output_dir,
            dpi=100
        )
        size1 = os.path.getsize(result1)
        # mtime1 = os.path.getmtime(result1)

        # Wait a moment to ensure different modification time
        import time
        time.sleep(0.1)

        # Create second image with different DPI (should overwrite)
        result2 = convert_pdf_page_to_image(
            pdf_path=sample_pdf,
            page_number=1,
            output_dir=output_dir,
            dpi=200
        )
        size2 = os.path.getsize(result2)
        # mtime2 = os.path.getmtime(result2)

        # Should be same path
        assert result1 == result2

        # Size should be different (different DPI)
        assert size1 != size2

        # Modification time should be different
        # assert mtime2 > mtime1


class TestLoggingAndPerformanceMonitoring:
    """Test logging and performance monitoring features."""

    @pytest.fixture
    def sample_pdf(self, tmp_path):
        """Create a simple test PDF."""
        pdf_path = tmp_path / "test.pdf"
        doc = fitz.open()
        page = doc.new_page()
        page.insert_text((100, 100), "Test")
        doc.save(str(pdf_path))
        doc.close()
        return str(pdf_path)

    def test_logging_output(self, sample_pdf, tmp_path, caplog):
        """Test that appropriate log messages are generated."""
        import logging
        caplog.set_level(logging.INFO)

        convert_pdf_page_to_image(
            pdf_path=sample_pdf,
            page_number=1,
            output_dir=str(tmp_path / "output"),
            dpi=150
        )

        # Check for expected log messages
        log_messages = [rec.message for rec in caplog.records]

        # Should log opening PDF
        assert any("Opened PDF" in msg for msg in log_messages)

        # Should log rendering
        assert any("Rendering page" in msg for msg in log_messages)

        # Should log success with metrics
        assert any("Successfully rendered" in msg and "Time:" in msg
                   for msg in log_messages)


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
