# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Page to Image Conversion Utility.

This module provides functionality to convert individual PDF pages to PNG images
for construction design document processing and vision-based extraction.

Usage:
    from pdf_to_image_converter import convert_pdf_page_to_image

    # Convert a single page
    output_path = convert_pdf_page_to_image(
        pdf_path="SITE001_CDs.pdf",
        page_number=4,
        output_dir="./output"
    )
"""

import logging
import time
from pathlib import Path

import fitz  # PyMuPDF
from mcp_app.services.file_service import create_file_service

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def _check_file_exists(output_path: Path) -> bool:
    """Check if output file already exists.

    Args:
        output_path: Path to check.

    Returns:
        bool: True if file exists, False otherwise.
    """
    file_service = create_file_service()
    return file_service.exists_at_path(str(output_path))


def _load_pdf_bytes(pdf_path: str, pdf_path_obj: Path) -> bytes:
    """Load PDF file as bytes, handling both absolute and relative paths.

    This function supports two path types:
    1. Absolute paths (e.g., temp files from blob downloads): Read directly from filesystem
    2. Relative paths: Use file_service to handle storage-specific logic
       - Local storage: Joins with base_dir and reads
       - Blob storage: Reads from blob container

    Args:
        pdf_path: PDF path string (absolute filesystem path or relative storage path).
        pdf_path_obj: Path object for the PDF.

    Returns:
        bytes: PDF file content.

    Example:
        Absolute: "/tmp/tmpXXX.pdf" -> Read directly (temp file from blob download)
        Relative: "Sites/SITE001/CDs.pdf" -> file_service handles it (works for both local/blob)
    """
    # Absolute paths: Read directly from filesystem (e.g., temp files)
    if pdf_path_obj.is_absolute():
        with open(pdf_path, 'rb') as f:
            return f.read()

    # Relative paths: Delegate to file_service (handles both local and blob storage)
    file_service = create_file_service()
    return file_service.get_file(pdf_path)


def _prepare_output_path(
    pdf_path: str,
    output_dir: str,
    page_number: int,
    image_format: str,
    original_filename: str = None
) -> tuple[Path, Path, str]:
    """Prepare output directory and file paths.

    Args:
        pdf_path: Path to the PDF file.
        output_dir: Directory where the output image will be saved.
        page_number: Page number being converted.
        image_format: Output image format.
        original_filename: Optional original filename to use.

    Returns:
        tuple: (output_dir_path, output_path, output_filename)

    Raises:
        FileNotFoundError: If PDF path is empty.
    """
    # Convert to Path object for easier manipulation
    pdf_path_obj = Path(pdf_path)

    # Check if PDF path is provided
    if pdf_path == "":
        raise FileNotFoundError("PDF file path is empty")

    # Determine output directory
    if output_dir == "":
        output_dir_path = pdf_path_obj.parent
    else:
        output_dir_path = Path(output_dir)

    # For local storage, create output directory if it doesn't exist
    if output_dir_path.is_absolute():
        output_dir_path.mkdir(parents=True, exist_ok=True)
        logger.info(f"Output directory ready: {output_dir_path}")
    else:
        logger.info(f"Output path prefix: {output_dir_path}")

    # Generate output filename
    if original_filename:
        pdf_filename = original_filename
    else:
        pdf_filename = pdf_path_obj.stem

    output_filename = f"{pdf_filename}_page_{page_number}.{image_format}"
    output_path = output_dir_path / output_filename

    return output_dir_path, output_path, output_filename


def convert_pdf_page_to_image(
    pdf_path: str,
    page_number: int,
    output_dir: str = "",
    dpi: int = 300,
    image_format: str = "png",
    overwrite: bool = True,
    original_filename: str = None,
) -> str:
    """Convert a single PDF page to a PNG image file.

    This function rasterizes a specified page from a PDF document and saves it
    as a PNG image to the local file system. It's designed for technical drawings
    and construction design documents where image quality is critical.

    Args:
        pdf_path (str): Path to the PDF file. Can be absolute or relative path.
        page_number (int): Page number to convert (1-indexed, i.e., first page is 1).
        output_dir (str, optional): Directory where the output image will be saved.
                                   If None, uses the same directory as the PDF.
                                   Directory will be created if it doesn't exist.
        dpi (int, optional): Resolution in dots per inch for the output image.
                            Default is 300 DPI (suitable for technical drawings).
                            Higher values produce larger, higher-quality images.
        image_format (str, optional): Output image format. Default is "png".
                                     PNG is recommended for lossless quality.
        overwrite (bool, optional): Whether to overwrite existing files. Default is True.
        original_filename (str, optional): Original filename to use for output naming
                                          (without extension). If None, uses pdf_path's stem.
                                          Useful when pdf_path is a temporary file but you
                                          want the output named after the original file.

    Returns:
        str: Absolute path to the generated image file.

    Raises:
        FileNotFoundError: If the PDF file does not exist.
        InvalidPageNumberError: If page_number is less than 1 or greater than
                               the total number of pages in the PDF.

    File Naming Convention:
        Output files are named: {pdf_filename}_page_{page_number}.{format}
        Example: "SITE001_CDs_page_4.png"

    Performance Notes:
        - Rendering time and output file size are logged for monitoring
        - Typical rendering time: 0.5-2 seconds per page at 300 DPI
        - File sizes vary based on content complexity (typically 1-10 MB)

    Example:
        >>> output_path = convert_pdf_page_to_image(
        ...     pdf_path="drawings/SITE001_CDs.pdf",
        ...     page_number=4,
        ...     output_dir="output/images",
        ...     dpi=300
        ... )
        >>> print(output_path)
        '/absolute/path/to/output/images/SITE001_CDs_page_4.png'
    """
    start_time = time.time()

    # Prepare output paths
    output_dir_path, output_path, output_filename = _prepare_output_path(
        pdf_path, output_dir, page_number, image_format, original_filename
    )

    # Check if output already exists
    if _check_file_exists(output_path) and not overwrite:
        logger.info(
            f"Output image already exists, skipping conversion: "
            f"{output_path}"
        )
        return str(output_path)

    # Open PDF and convert page
    try:
        # Load PDF bytes from local or blob storage
        pdf_path_obj = Path(pdf_path)
        pdf_bytes = _load_pdf_bytes(pdf_path, pdf_path_obj)

        # Always create file service (needed for saving images)
        file_service = create_file_service()

        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        logger.info(
            f"Opened PDF: {pdf_path_obj.name} "
            f"({len(doc)} pages)"
        )

        # Validate page number (convert to 0-indexed)
        page_index = page_number - 1
        if page_index < 0 or page_index >= len(doc):
            doc.close()
            raise ValueError(
                f"Page number {page_number} out of range. "
            )

        # Load the specific page
        page = doc.load_page(page_index)

        # Get page dimensions
        page_rect = page.rect
        page_width_in = page_rect.width / 72.0  # Convert points to inches
        page_height_in = page_rect.height / 72.0
        page_aspect_ratio = page_rect.width / page_rect.height

        logger.info(
            f"Page size: {page_rect.width:.1f} x {page_rect.height:.1f} points "
            f"({page_width_in:.2f} x {page_height_in:.2f} inches) | "
            f"Aspect ratio: {page_aspect_ratio:.3f}"
        )

        # Target maximum dimensions (to keep file size reasonable)
        max_width_px = 5100
        max_height_px = 3300

        # Calculate what the output dimensions would be at current DPI
        output_width_at_dpi = int(page_width_in * dpi)
        output_height_at_dpi = int(page_height_in * dpi)

        # Adjust DPI if output would exceed target dimensions
        adjusted_dpi = dpi
        if output_width_at_dpi > max_width_px or output_height_at_dpi > max_height_px:
            # Calculate scaling factor needed to fit within max dimensions
            scale_for_width = max_width_px / output_width_at_dpi
            scale_for_height = max_height_px / output_height_at_dpi
            scale_factor = min(scale_for_width, scale_for_height)
            adjusted_dpi = int(dpi * scale_factor)

            logger.info(
                f"Original DPI {dpi} would produce {output_width_at_dpi}x{output_height_at_dpi}px | "
                f"Adjusting to DPI {adjusted_dpi} to fit within {max_width_px}x{max_height_px}px"
            )
        else:
            logger.info(
                f"Using DPI {dpi} → Output will be {output_width_at_dpi}x{output_height_at_dpi}px "
                f"(within {max_width_px}x{max_height_px}px limit)"
            )

        # Calculate zoom factor based on adjusted DPI
        # PyMuPDF default is 72 DPI, so zoom = desired_dpi / 72
        zoom = adjusted_dpi / 72.0
        mat = fitz.Matrix(zoom, zoom)

        # Render page to pixmap
        logger.info(
            f"Rendering page {page_number} at {adjusted_dpi} DPI "
            f"(zoom factor: {zoom:.2f})"
        )
        pix = page.get_pixmap(matrix=mat)

        bytes_data = pix.tobytes("png")
        # Save to file
        file_service.save_file(bytes_data, "png", str(output_path))
        doc.close()

        # Calculate metrics
        elapsed_time = time.time() - start_time
        # Use byte data length instead of file stat (works for both local and blob storage)
        file_size = len(bytes_data)
        file_size_mb = file_size / (1024 * 1024)

        logger.info(
            f"Successfully rendered page {page_number} → {output_filename} | "
            f"Time: {elapsed_time:.2f}s | "
            f"Size: {file_size_mb:.2f} MB | "
            f"Dimensions: {pix.width}x{pix.height}px"
        )

        # Return the path as string (may be absolute local path or relative blob path)
        return str(output_path) if not output_path.is_absolute() else str(output_path.absolute())

    except fitz.FileDataError as e:
        raise Exception(f"Invalid or corrupted PDF file: {e}")
    except ValueError:
        raise
    except Exception as e:
        raise Exception(
            f"Failed to render page {page_number} from {pdf_path}: {e}"
        )
