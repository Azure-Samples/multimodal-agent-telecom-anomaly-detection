# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""A service that analyze CD pdfs like CD page indexing, image analyzing and so on."""

import base64
import logging
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import fitz

from mcp_app.constants import CD_PAGE_CATEGORIES
from mcp_app.models.cd_page_index_schema import PageIndex
from mcp_app.services.llm_request_manager import LLMRequestManager
from mcp_app.utils.page_to_image import convert_pdf_page_to_image

from .file_service import create_file_service

logger = logging.getLogger(__name__)

# Maximum number of retries per page for LLM extraction
MAX_RETRIES_PER_PAGE = 1


class CDAnalyzeService:
    """A service that analyze CD pdfs with LLM."""

    def __init__(self):
        """Constructor of CD analyzer."""
        self.file_service = create_file_service()

    def _get_page_image_directory(self, site_id: str) -> str:
        """Get the directory path for storing rendered page images.

        Args:
            site_id: Site ID for organizing images (required, non-empty).

        Returns:
            str: Relative directory path for page images (normalized with forward slashes).
                Always returns relative path starting with 'Sites/' regardless of storage type.
        """
        path = f"Sites/{site_id}/cd_page_images"
        # Ensure directory exists (creates it for local storage, no-op for blob)
        self.file_service.ensure_directory(path)
        # Return the relative path (not the absolute path from ensure_directory)
        return path

    def _extract_page_info_with_retry(
        self,
        page_index: int,
        image_path: Path,
        system_message: str,
        user_message: str,
        max_retries: int = MAX_RETRIES_PER_PAGE,
        model_key: str = "AZURE_OPENAI_MODEL_CD_ANALYZE"
    ) -> Optional[Dict[str, Any]]:
        """Extract information from a single page with retry logic.

        Args:
            page_index: Zero-based page index.
            image_path: Path to the rendered page image.
            system_message: System message for LLM.
            user_message: User message for LLM.
            max_retries: Maximum number of retry attempts.

        Returns:
            Dict with extracted information or None if all attempts fail.
        """
        # Load image file with error handling
        try:
            img_bytes = self.file_service.get_file(str(image_path))
            b64 = base64.b64encode(img_bytes).decode("utf-8")
            data_uri = f"data:image/png;base64,{b64}"
        except FileNotFoundError as e:
            logger.error(
                f"Image file not found for page {page_index + 1}: {image_path}. Error: {str(e)}"
            )
            return None
        except Exception as e:
            logger.error(
                f"Error loading image file for page {page_index + 1}: {image_path}. Error: {str(e)}"
            )
            return None

        for attempt in range(max_retries + 1):
            try:
                manager = LLMRequestManager.from_environment(model_key=model_key)

                response = manager.complete_with_multiple_images_with_structured_output(
                    user_message=user_message,
                    image_data_uris=[data_uri],
                    system_message=system_message,
                    json_schema=PageIndex.model_json_schema(),
                    schema_name="PageIndex",
                    schema_description="Information about a CD page including sheet number and category"
                )

                json_result = response

                if json_result is not None:
                    logger.info(f"Successfully extracted info for page {page_index + 1}")
                    return json_result
                else:
                    logger.warning(
                        f"LLM returned invalid JSON for page {page_index + 1}, attempt {attempt + 1}/{max_retries + 1}"
                    )

            except Exception as e:
                logger.error(
                    f"Error extracting page {page_index + 1}, attempt {attempt + 1}/{max_retries + 1}: {str(e)}",
                    exc_info=True
                )

            # Sleep briefly before retry (except on last attempt)
            if attempt < max_retries:
                time.sleep(1)

        # All retries exhausted
        logger.error(f"Failed to extract info for page {page_index + 1} after {max_retries + 1} attempts")
        return None

    def _get_index_cache_path(self, pdf_path: str, site_id: str) -> tuple[str, bool]:
        """Get the cache file path for drawing index and check if it exists.

        Args:
            pdf_path: Path to the PDF file (required, non-empty).
            site_id: Site ID for organizing cache (required, non-empty).

        Returns:
            tuple: (index_file_path, index_exists)
        """
        pdf_stem = Path(pdf_path).stem
        index_file_path = f"Sites/{site_id}/{pdf_stem}_drawing_index.json"
        index_exists = self.file_service.exists_at_path(index_file_path)
        return index_file_path, index_exists

    def _load_cached_index(self, index_file_path: str | Path, start_time: float) -> Optional[Dict[str, Any]]:
        """Load cached drawing index from file.

        Args:
            index_file_path: Path to the cached index file.
            start_time: Start time for elapsed time calculation.

        Returns:
            Dict with cached index or None if loading fails.
        """
        import json
        try:
            logger.info(f"Found existing drawing index at: {index_file_path}")
            index_bytes = self.file_service.get_file(str(index_file_path))
            cached_index = json.loads(index_bytes.decode('utf-8'))
            elapsed_time = time.time() - start_time
            logger.info(
                f"Loaded cached drawing index. "
                f"Total pages: {len(cached_index.get('drawing_index', []))}, "
                f"Time elapsed: {elapsed_time:.2f}s"
            )
            return cached_index
        except Exception as e:
            logger.warning(
                f"Failed to load cached drawing index from {index_file_path}: {e}. "
                f"Will regenerate index."
            )
            return None

    def _load_pdf_for_processing(self, pdf_path: str) -> tuple[fitz.Document, str, str]:
        """Load PDF document for processing.

        For local storage: Opens the file directly.
        For blob storage: Downloads to temp file first.

        Args:
            pdf_path: Path to the PDF file.

        Returns:
            tuple: (document, local_pdf_path, original_pdf_path)

        Raises:
            FileNotFoundError: If PDF not found.
            RuntimeError: If PDF cannot be opened.
        """
        original_pdf_path = pdf_path

        # Get local path (downloads to temp if remote storage)
        try:
            local_pdf_path = self.file_service.get_temp_local_path(pdf_path)
            logger.info(f"Got local path for PDF: {local_pdf_path}")
        except FileNotFoundError as e:
            error_msg = f"PDF file cannot be found: {pdf_path}"
            logger.error(error_msg)
            raise FileNotFoundError(error_msg) from e
        except Exception as e:
            error_msg = f"Failed to access PDF file {pdf_path}: {str(e)}"
            logger.error(error_msg, exc_info=True)
            raise RuntimeError(error_msg) from e

        # Open PDF file with PyMuPDF
        try:
            document = fitz.open(local_pdf_path)
            logger.info(f"PDF opened successfully. Total pages: {len(document)}")
            return document, local_pdf_path, original_pdf_path
        except Exception as e:
            # Cleanup temp file on failure
            self.file_service.cleanup_temp_file(local_pdf_path)
            error_msg = f"Failed to open PDF file {local_pdf_path}: {str(e)}"
            logger.error(error_msg, exc_info=True)
            raise RuntimeError(error_msg) from e

    def _process_pdf_pages(
        self,
        document_length: int,
        local_pdf_path: str,
        pdf_path: str,
        image_dir: str,
        system_message: str,
        user_message: str
    ) -> tuple[List[Dict[str, Any]], List[int]]:
        """Process all pages of a PDF document.

        Args:
            document_length: Number of pages in the document.
            local_pdf_path: Local path to PDF file.
            pdf_path: Original PDF path (for filename generation).
            image_dir: Directory for storing page images.
            system_message: System message for LLM.
            user_message: User message for LLM.

        Returns:
            tuple: (drawing_index, failed_pages)
        """
        drawing_index: List[Dict[str, Any]] = []
        failed_pages: List[int] = []

        for page_index in range(document_length):
            try:
                # Convert page to image and store in organized directory
                output_file = convert_pdf_page_to_image(
                    local_pdf_path,
                    page_index + 1,
                    str(image_dir),
                    overwrite=False,
                    original_filename=Path(pdf_path).stem
                )
                logger.debug(f"Page {page_index + 1} rendered to: {output_file}")

                # Extract with retry logic
                json_result = self._extract_page_info_with_retry(
                    page_index=page_index + 1,
                    image_path=Path(output_file),
                    system_message=system_message,
                    user_message=user_message
                )

                if json_result is not None:
                    # Successfully extracted
                    json_result["page_number"] = page_index + 1
                    json_result["image_path"] = self.file_service.to_relative_path(output_file)
                    drawing_index.append(json_result)
                else:
                    # Mark as extraction_failed
                    failed_entry = {
                        "page_number": page_index + 1,
                        "sheet_number": None,
                        "category": "extraction_failed",
                        "image_path": self.file_service.to_relative_path(output_file)
                    }
                    drawing_index.append(failed_entry)
                    failed_pages.append(page_index + 1)

                logger.info(f"Processed page {page_index + 1}/{document_length}")

            except Exception as e:
                # Unexpected error during page processing
                error_msg = f"Unexpected error processing page {page_index + 1}: {str(e)}"
                logger.error(error_msg, exc_info=True)
                # Try to include image path if it was generated before error
                image_path = output_file if 'output_file' in locals() else ""
                failed_entry = {
                    "page_number": page_index + 1,
                    "sheet_number": None,
                    "category": "extraction_failed",
                    "image_path": self.file_service.to_relative_path(str(image_path)) if image_path else "",
                    "error": str(e)
                }
                drawing_index.append(failed_entry)
                failed_pages.append(page_index + 1)
                logger.warning(error_msg)

        return drawing_index, failed_pages

    def get_CD_pdf_drawing_index(self, pdf_path: str, site_id: str = "") -> Dict[str, Any]:
        """A function that retrieves CD PDF pages and organizes them into JSON category indexes.

        Args:
            pdf_path (str): PDF of construction drawing (relative path for blob storage, absolute for local).
            site_id (str, optional): Site ID of the CD. Defaults to "".

        Returns:
            Dict[str, Any]: JSON object that indexed each page to category.
                Contains 'drawing_index' list and optional 'warnings' list.

        Raises:
            ValueError: If pdf_path or site_id is empty.
            FileNotFoundError: If the PDF file does not exist at the specified path.
            RuntimeError: If all pages fail extraction (hard fail scenario).
        """
        # Validate required parameters
        if not pdf_path or pdf_path.strip() == "":
            raise ValueError("pdf_path is required and cannot be empty")
        if not site_id or site_id.strip() == "":
            raise ValueError("site_id is required and cannot be empty")

        start_time = time.time()
        logger.info(f"Starting CD PDF indexing for: {pdf_path} (Site: {site_id})")

        # Check if drawing index already exists and load from cache
        index_file_path, index_exists = self._get_index_cache_path(pdf_path, site_id)

        if index_exists:
            cached_index = self._load_cached_index(index_file_path, start_time)
            if cached_index is not None:
                return cached_index

        # Load PDF for processing
        document, local_pdf_path, original_pdf_path = self._load_pdf_for_processing(pdf_path)
        document_length = len(document)

        # Get organized directory for page images
        image_dir = self._get_page_image_directory(site_id)
        logger.info(f"Page images will be stored in: {image_dir}")

        # define the system message
        system_message = f"""You are an expert at analyzing construction drawing documents and extracting structured
        information. Your task is to analyze the provided construction drawing page image and extract key information.
        Do not include any markdown formatting, code blocks, or explanatory text.

        Category selection rules:
        - Prefer a single category when one category clearly dominates.
        - Use multiple categories ONLY when distinct sections of the page correspond to different category definitions.
        - Never invent categories; only use the category_name values from this list:
        {CD_PAGE_CATEGORIES}
        - If no category is confidently applicable, do NOT guess arbitrarily; omit that category
        (but prefer at least one when reasonable).
        """

        user_message = """Analyze this construction design page image and extract:
        1. The sheet_number from the title block
        2. The most appropriate category or categories from the provided list

        Look carefully at:
        1. Title blocks (usually bottom right corner) for sheet numbers
        2. The overall content, diagrams, purpose and footers of diagrams and tables to determine the category

        Output strictly as JSON matching the given Schema with no extra commentary."""

        # Process all pages
        try:
            drawing_index, failed_pages = self._process_pdf_pages(
                document_length,
                local_pdf_path,
                original_pdf_path,
                image_dir,
                system_message,
                user_message
            )

        finally:
            # Always close the PDF document to release file handle
            try:
                document.close()
                logger.debug("Closed PDF document")
            except Exception as e:
                logger.warning(f"Error closing PDF document: {e}")

            # Clean up temporary file if remote storage
            # IMPORTANT: Must close document BEFORE deleting temp file (especially on Windows)
            self.file_service.cleanup_temp_file(local_pdf_path)

        # Log completion
        end_time = time.time()
        elapsed_time = end_time - start_time
        logger.info(
            f"CD PDF indexing completed. "
            f"Total pages: {document_length}, "
            f"Successful: {document_length - len(failed_pages)}, "
            f"Failed: {len(failed_pages)}, "
            f"Time elapsed: {elapsed_time:.2f}s"
        )

        # HARD_FAIL: Check if all pages failed
        if len(failed_pages) == document_length and document_length > 0:
            error_msg = (
                f"All {document_length} pages failed extraction. "
                f"No valid data could be extracted from the PDF."
            )
            logger.error(error_msg)
            raise RuntimeError(error_msg)

        result = {"drawing_index": drawing_index}

        # Save the drawing index to cache for future use
        import json
        try:
            index_json = json.dumps(result, indent=2)
            self.file_service.save_file(
                index_json.encode('utf-8'),
                "json",
                str(index_file_path).replace('.json', '')  # save_file will add .json extension
            )
            logger.info(f"Saved drawing index to cache: {index_file_path}")
        except Exception as e:
            logger.warning(f"Failed to save drawing index to cache {index_file_path}: {e}")

        return result
