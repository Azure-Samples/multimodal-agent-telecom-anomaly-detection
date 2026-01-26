# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""A service class responsible for performing image analysis using Azure OpenAI GPT-5 vision."""

import base64
import io
import logging

from PIL import Image

from mcp_app.models import ImageAnalysisResponse

from .content_understanding_client import ContentUnderstandingClient
from .file_service import create_file_service
from .llm_request_manager import LLMRequestManager

logger = logging.getLogger(__name__)


class ImageAnalysisService:
    """Service for performing image analysis using Azure OpenAI GPT-5 vision."""

    def __init__(self):
        """Initialize the ImageAnalysisService."""
        self.file_service = create_file_service()

    def analyze_single_image(
            self,
            image_path: str,
            analysis_prompt: str,
            site_id: str | None = None,
            ocr_enabled: bool = False,
            image_size: tuple[int, int] = (5100, 3300),
            model_key: str = "AZURE_OPENAI_MODEL_IMAGE_ANALYSIS") -> ImageAnalysisResponse:
        """Analyze a single image using AI vision capabilities based on a custom prompt.

        Args:
            image_path (str): Full path to the image file to be analyzed.
                              Must be a valid path to a PNG, JPG, or JPEG file.
            analysis_prompt (str): Custom prompt describing what specific aspects
                                   of the image should be analyzed (e.g., "Identify
                                   objects", "Detect anomalies", "Count items").
            site_id (str | None): Optional identifier for the site where the image
                                  was captured. Currently not used in processing
                                  but may be used for logging/tracking purposes.
                                  Defaults to None.
            ocr_enabled (bool): Enable OCR text extraction using Azure Content Understanding
                               before performing image analysis. If True, extracted text
                               will be included in the analysis prompt. Defaults to False.
            model_key (str): Environment variable key for the Azure OpenAI model
                            to use for image analysis. Defaults to
                            "AZURE_OPENAI_MODEL_IMAGE_ANALYSIS".

        Returns:
            ImageAnalysisResponse: Response object containing:
                - status (str): "success" if analysis completed, "error" if failed
                - final_analysis (str | None): Detailed analysis results from the AI,
                                               or None if analysis failed
                - error (str | None): Error message if analysis failed, None on success

        Example:
            >>> response = service.analyze_single_image(
            ...     image_path="/path/to/image.jpg",
            ...     analysis_prompt="Identify all objects in this image",
            ...     site_id="site_001",
            ...     ocr_enabled=True
            ... )
            >>> if response.status == "success":
            ...     print(response.final_analysis)
        """
        try:
            logger.info(f"Starting analysis for image for site_id '{site_id}' at path: {image_path}")
            logger.info(f"Analysis prompt: {analysis_prompt}")

            # Validate image file exists
            if not self.file_service.exists_at_path(image_path):
                logger.error(f"Image file not found at path: {image_path}")
                return ImageAnalysisResponse(
                    status="error",
                    final_analysis=None,
                    error="Image file not found."
                )

            # Validate image file extension
            if not image_path.lower().endswith(('.png', '.jpg', '.jpeg')):
                logger.error(f"Unsupported image file format for file: {image_path}")
                return ImageAnalysisResponse(
                    status="error",
                    final_analysis=None,
                    error="Unsupported image file format. Please use JPG, JPEG, or PNG."
                )

            # Read image bytes (needed for both OCR and vision analysis)
            try:
                image_bytes = self.file_service.get_file(image_path)
                img = Image.open(io.BytesIO(image_bytes))

                # Resize if image exceeds maximum dimensions while preserving aspect ratio
                if img.size[0] > image_size[0] or img.size[1] > image_size[1]:
                    # Calculate scaling factor to fit within max dimensions
                    scale_width = image_size[0] / img.size[0]
                    scale_height = image_size[1] / img.size[1]
                    scale_factor = min(scale_width, scale_height)

                    # Calculate new dimensions
                    new_width = int(img.size[0] * scale_factor)
                    new_height = int(img.size[1] * scale_factor)

                    logger.info(
                        f"Resizing image from {img.size[0]}x{img.size[1]}px to {new_width}x{new_height}px "
                        f"(scale factor: {scale_factor:.3f})"
                    )

                    # Resize image
                    resized_img = img.resize((new_width, new_height), Image.Resampling.LANCZOS)

                    # Convert back to bytes
                    output = io.BytesIO()
                    resized_img.save(output, format=img.format)
                    image_bytes = output.getvalue()
            except Exception as e:
                logger.error(f"Failed to read image file: {e}")
                return ImageAnalysisResponse(
                    status="error",
                    final_analysis=None,
                    error="Failed to read image file."
                )

            # Extract OCR text if enabled (with caching support)
            ocr_text = self._extract_ocr_text(image_bytes, image_path) if ocr_enabled else None

            # Convert image bytes to base64 data URI
            try:
                data_uri = self._convert_image_bytes_to_base64(image_bytes, image_path)
                image_data_uris = [data_uri]
            except Exception as e:
                logger.error(f"Failed to convert image to base64: {e}")
                return ImageAnalysisResponse(
                    status="error",
                    final_analysis=None,
                    error="Failed to process image file."
                )

            # Construct the system prompt
            system_prompt = (
                "You are an expert image analysis assistant with advanced visual recognition capabilities. "
                "Analyze the provided image according to the user's specific requirements and provide "
                "detailed, accurate, and relevant insights. Focus on the specific aspects mentioned in "
                "the user prompt and provide structured, comprehensive results."
            )

            # Enhance user prompt with OCR text if available
            enhanced_prompt = analysis_prompt
            if ocr_text:
                enhanced_prompt = (
                    f"{analysis_prompt}\n\n"
                    f"OCR-extracted text content from the image:\n"
                    f"---\n{ocr_text}\n---\n\n"
                    f"Use this extracted text along with the visual content of the image to provide your analysis."
                )

            # Prepare messages for GPT-5 vision
            try:
                llm_manager = LLMRequestManager.from_environment(model_key=model_key)
                analysis_response = llm_manager.complete_with_multiple_images(
                    user_message=enhanced_prompt,
                    image_data_uris=image_data_uris,
                    system_message=system_prompt,
                )
            except Exception as e:
                logger.error(f"LLM request failed: {e}")
                return ImageAnalysisResponse(
                    status="error",
                    final_analysis=None,
                    error="Failed to perform image analysis."
                )

            logger.info(f"Image analysis completed successfully for image at path: '{image_path}'")
            return ImageAnalysisResponse(
                status="success",
                final_analysis=analysis_response,
                error=None
            )
        except Exception as e:
            logger.error(f"Error during image analysis: {e}")
            return ImageAnalysisResponse(
                status="error",
                final_analysis=None,
                error=str(e)
            )

    def _extract_ocr_text(self, image_bytes: bytes, image_path: str) -> str | None:
        """Extract text from image using Azure Content Understanding OCR with caching.

        This method first checks if a cached OCR markdown file exists in blob storage.
        If found, it loads and returns the cached content. Otherwise, it performs OCR
        extraction and caches the result for future use.

        Args:
            image_bytes (bytes): The raw image bytes to extract text from.
            image_path (str): The original image path, used to determine cache file location.

        Returns:
            str | None: Extracted markdown text if successful, None otherwise.
        """
        # Determine cache file path by replacing image extension with .md
        cache_path = self._get_ocr_cache_path(image_path)

        # Try to load cached OCR text
        cached_text = self._load_cached_ocr_text(cache_path)
        if cached_text is not None:
            logger.info(f"Loaded cached OCR text from {cache_path} ({len(cached_text)} characters)")
            return cached_text

        # No cache found - perform OCR extraction
        logger.info("OCR enabled - extracting text from image using Azure Content Understanding")
        try:
            cu_client = ContentUnderstandingClient()
            ocr_result = cu_client.analyze_image_bytes(image_bytes)
            ocr_text = cu_client.extract_markdown(ocr_result)

            if ocr_text:
                logger.info(f"OCR extraction successful - extracted {len(ocr_text)} characters")
                # Cache the extracted text for future use
                self._cache_ocr_text(cache_path, ocr_text)
            else:
                logger.warning("OCR extraction returned no text content")

            return ocr_text
        except Exception as e:
            logger.error(f"OCR extraction failed: {e}")
            # Continue with analysis even if OCR fails
            logger.info("Continuing with image analysis without OCR text")
            return None

    def _get_ocr_cache_path(self, image_path: str) -> str:
        """Get the cache file path for OCR markdown content.

        Args:
            image_path (str): The original image file path.

        Returns:
            str: The cache file path with .md extension.
        """
        # Replace the image extension with .md
        import os
        base_path = os.path.splitext(image_path)[0]
        return f"{base_path}.md"

    def _load_cached_ocr_text(self, cache_path: str) -> str | None:
        """Load cached OCR text from blob storage if it exists.

        Args:
            cache_path (str): The path to the cached markdown file.

        Returns:
            str | None: Cached text if found and readable, None otherwise.
        """
        try:
            if self.file_service.exists_at_path(cache_path):
                logger.info(f"Found cached OCR file at {cache_path}")
                cached_bytes = self.file_service.get_file(cache_path)
                return cached_bytes.decode('utf-8')
        except Exception as e:
            logger.warning(f"Failed to load cached OCR text from {cache_path}: {e}")
        return None

    def _cache_ocr_text(self, cache_path: str, ocr_text: str) -> None:
        """Save OCR text to blob storage for future use.

        Args:
            cache_path (str): The path where the markdown file should be saved.
            ocr_text (str): The OCR text content to cache.
        """
        try:
            ocr_bytes = ocr_text.encode('utf-8')
            self.file_service.save_file(ocr_bytes, 'md', cache_path)
            logger.info(f"Cached OCR text to {cache_path}")
        except Exception as e:
            logger.warning(f"Failed to cache OCR text to {cache_path}: {e}")
            # Don't fail the analysis if caching fails

    def _convert_image_to_base64(self, image_path: str) -> str:
        """Convert an image file to a base64-encoded data URI string.

        Args:
            image_path (str): The file path to the image to be converted. Should be a
                             valid path to a PNG, JPG, or JPEG file.

        Returns:
            str: A data URI string in the format `data:{mime_type};base64,{encoded_data}`
                 where mime_type is either `image/png` or `image/jpeg`.

        Raises:
            Exception: If there's an error reading the file or during the conversion
                      process. The original exception is re-raised after logging.
        """
        logger.info("Converting image to base64 data URI.")
        try:
            image_bytes = self.file_service.get_file(image_path)
            return self._convert_image_bytes_to_base64(image_bytes, image_path)
        except Exception as e:
            logger.error(f"Error converting image to base64: {e}")
            raise e

    def _convert_image_bytes_to_base64(self, image_bytes: bytes, image_path: str) -> str:
        """Convert image bytes to a base64-encoded data URI string.

        Args:
            image_bytes (bytes): The raw image bytes to be converted.
            image_path (str): The file path (used only to determine MIME type from extension).

        Returns:
            str: A data URI string in the format `data:{mime_type};base64,{encoded_data}`
                 where mime_type is either `image/png` or `image/jpeg`.
        """
        image_base64 = base64.b64encode(image_bytes).decode('utf-8')

        # Determine file format from path extension
        if image_path.lower().endswith('.png'):
            mime_type = 'image/png'
        elif image_path.lower().endswith('.jpg') or image_path.lower().endswith('.jpeg'):
            mime_type = 'image/jpeg'
        else:
            mime_type = 'image/jpeg'  # Default to jpeg if unknown

        data_uri = f"data:{mime_type};base64,{image_base64}"
        return data_uri
