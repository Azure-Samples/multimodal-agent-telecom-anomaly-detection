# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Scoring script for Depth Anything Model (DAM) inference with GPU support.

This script handles initialization and inference for the Depth Anything V2 Model
on GPU-enabled Azure ML online endpoints.

The depth map response is gzip compressed and base64 encoded to reduce response size.
"""

import base64
import gzip
import json
import logging
import os
from io import BytesIO

import cv2
import matplotlib
import numpy as np
import torch
from PIL import Image

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Compression settings
GZIP_COMPRESSION_LEVEL = 6  # 0-9, where 9 is max compression (slower), 6 is good balance


def init():  # noqa: C901
    """Initialize the Depth Anything V2 Model with GPU support.

    This function is called when the endpoint is created or updated.
    It loads the model and prepares it for inference.
    """
    global model
    global device
    global cmap

    logger.info("=" * 60)
    logger.info("INITIALIZING DEPTH ANYTHING V2 MODEL")
    logger.info("=" * 60)

    # Check for GPU availability
    device = "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"
    logger.info(f"Device: {device}")

    if device == "cuda":
        logger.info(f"GPU: {torch.cuda.get_device_name(0)}")
        logger.info(f"CUDA Version: {torch.version.cuda}")
        logger.info(f"GPU Memory: {torch.cuda.get_device_properties(0).total_memory / 1e9:.2f} GB")
    else:
        logger.warning("GPU not available - falling back to CPU (this will be slower)")

    # Get model path from environment
    model_path = os.environ.get("AZUREML_MODEL_DIR")
    logger.info(f"Model path: {model_path}")

    # Log directory contents for debugging
    if model_path:
        try:
            if os.path.isdir(model_path):
                contents = os.listdir(model_path)
                logger.info(f"Model directory contents ({len(contents)} items): {contents}")
            elif os.path.isfile(model_path):
                logger.info(f"Model path is a file: {os.path.basename(model_path)}")
            else:
                logger.warning(f"Model path does not exist: {model_path}")
        except Exception as e:
            logger.error(f"Error listing model path: {e}")

    try:
        # Import Depth Anything V2
        from model import FlexibleDepthAnythingV2

        # Model configurations
        model_configs = {
            'vits': {'encoder': 'vits', 'features': 64, 'out_channels': [48, 96, 192, 384]},
            'vitb': {'encoder': 'vitb', 'features': 128, 'out_channels': [96, 192, 384, 768]},
            'vitl': {'encoder': 'vitl', 'features': 256, 'out_channels': [256, 512, 1024, 1024]},
            'vitg': {'encoder': 'vitg', 'features': 384, 'out_channels': [1536, 1536, 1536, 1536]}
        }

        # Default to vitb encoder - can be configured via environment variable
        encoder = os.environ.get("DAM_ENCODER", "vitb")
        metric_dataset = os.environ.get("DAM_METRIC_DATASET", "vkitti")
        logger.info(f"Using encoder: {encoder}")

        # Initialize the model
        logger.info("Loading Depth Anything V2 Model...")
        model = FlexibleDepthAnythingV2(**model_configs[encoder])

        # Find checkpoint file - handle both single file and directory structure
        checkpoint_filename = f'depth_anything_v2_metric_{metric_dataset}_{encoder}.pth'

        # Check multiple possible locations
        possible_paths = [
            os.path.join(model_path, checkpoint_filename),  # Direct file
            os.path.join(model_path, 'checkpoints', checkpoint_filename),  # In checkpoints subdirectory
        ]

        # Also check if model_path itself is the checkpoint file
        if model_path and os.path.isfile(model_path) and model_path.endswith('.pth'):
            possible_paths.insert(0, model_path)

        # Find any .pth file in model directory
        if model_path and os.path.isdir(model_path):
            for file in os.listdir(model_path):
                if file.endswith('.pth'):
                    possible_paths.append(os.path.join(model_path, file))

        checkpoint_path = None
        for path in possible_paths:
            if os.path.exists(path):
                checkpoint_path = path
                break

        if not checkpoint_path:
            raise FileNotFoundError(
                f"No checkpoint file found. Searched locations: {possible_paths}"
            )

        logger.info(f"Loading checkpoint from: {checkpoint_path}")
        model.load_state_dict(torch.load(checkpoint_path, map_location='cpu'))

        # Move model to device and set to eval mode
        model = model.to(device).eval()

        logger.info("✓ Model loaded successfully")
        logger.info(f"Model type: {type(model).__name__}")
        logger.info(f"Encoder: {encoder}")
        logger.info(f"Model device: {device}")

        # Initialize colormap for visualization
        cmap = matplotlib.colormaps.get_cmap('Spectral_r')

    except Exception as e:
        logger.error(f"Failed to load model: {e}", exc_info=True)
        raise

    logger.info("=" * 60)
    logger.info("INITIALIZATION COMPLETE")
    logger.info("=" * 60)


def run(raw_data: str) -> str:
    """Run inference on input images using Depth Anything V2.

    Args:
        raw_data: JSON string containing either:
            - Single image as base64 string: {"image": "base64_data"}
            - Batch of images: {"images": ["base64_1", "base64_2", ...]}
            - Image URL: {"url": "https://..."}
            - Options: {"input_size": 518, "grayscale": false, "max_depth": 40.0, "return_visualization": true}

    Returns:
        JSON string with gzip-compressed depth predictions. The response is compressed
        to reduce payload size for large depth maps.

        Outer response structure:
            {
                "status": "success",
                "compressed": true,
                "compression": "gzip",
                "uncompressed_size_bytes": int,
                "compressed_size_bytes": int,
                "compression_ratio": float,
                "data": "<base64-encoded-gzip-data>"
            }

        Inner data (after base64 decode + gzip decompress):
            {
                "depth_map": [[...]], // 2D array of depth values in meters
                "min_depth": float,   // Minimum depth value
                "max_depth": float,   // Maximum depth value
                "mean_depth": float,  // Mean depth value
                "shape": [height, width],
                "device": "cuda/cpu",
                "image_index": int,
                "input_size": int,
                "depth_visualization": "base64_png"  // Optional, if return_visualization=true
            }

        To decompress:
            compressed_bytes = base64.b64decode(response["data"])
            decompressed = gzip.decompress(compressed_bytes)
            depth_data = json.loads(decompressed)
    """
    logger.info("Processing inference request...")

    try:
        # Parse input
        data = json.loads(raw_data)

        # Get options
        input_size = data.get("input_size", 518)
        grayscale = data.get("grayscale", False)
        return_visualization = data.get("return_visualization", False)
        max_depth = data.get("max_depth", 40.0)

        # Handle different input formats
        if "image" in data:
            # Single base64 image
            images = [_decode_base64_image(data["image"])]
        elif "images" in data:
            # Batch of base64 images
            images = [_decode_base64_image(img) for img in data["images"]]
        elif "url" in data:
            # Download from URL
            import requests
            response = requests.get(data["url"])
            images = [Image.open(BytesIO(response.content)).convert("RGB")]
        else:
            raise ValueError("Input must contain 'image', 'images', or 'url' field")

        # Process images
        logger.info(f"Processing {len(images)} image(s) on {device}")

        results = []
        for idx, pil_image in enumerate(images):
            # Convert PIL image to OpenCV format (BGR)
            raw_image = cv2.cvtColor(np.array(pil_image), cv2.COLOR_RGB2BGR)

            # Run inference using Depth Anything V2
            depth = model.infer_image(raw_image, input_size, max_depth=max_depth)

            # Normalize depth to 0-255
            depth_normalized = (depth - depth.min()) / (depth.max() - depth.min()) * 255.0
            depth_normalized = depth_normalized.astype(np.uint8)

            # Prepare result
            result = {
                "depth_map": depth.tolist(),
                "min_depth": float(depth.min()),
                "max_depth": float(depth.max()),
                "mean_depth": float(depth.mean()),
                "shape": list(depth.shape),
                "device": device,
                "image_index": idx,
                "input_size": input_size
            }

            # Generate visualization if requested
            if return_visualization:
                if grayscale:
                    depth_vis = np.repeat(depth_normalized[..., np.newaxis], 3, axis=-1)
                else:
                    depth_vis = (cmap(depth_normalized)[:, :, :3] * 255)[:, :, ::-1].astype(np.uint8)

                # Convert to base64
                _, buffer = cv2.imencode('.png', depth_vis)
                depth_vis_base64 = base64.b64encode(buffer).decode('utf-8')
                result["depth_visualization"] = depth_vis_base64

            results.append(result)

        # Return single result or batch
        if len(results) == 1:
            output_data = results[0]
        else:
            output_data = {"predictions": results, "batch_size": len(results)}

        # Compress response with gzip
        logger.info("Compressing response with gzip...")
        output_json = json.dumps(output_data)
        uncompressed_size = len(output_json.encode('utf-8'))

        # Gzip compress the JSON
        compressed_data = gzip.compress(output_json.encode('utf-8'), compresslevel=GZIP_COMPRESSION_LEVEL)
        compressed_size = len(compressed_data)
        compression_ratio = uncompressed_size / compressed_size if compressed_size > 0 else 0

        # Base64 encode for JSON transport
        compressed_b64 = base64.b64encode(compressed_data).decode('utf-8')

        logger.info(
            f"Compression: {uncompressed_size / 1024 / 1024:.2f} MB -> "
            f"{compressed_size / 1024 / 1024:.2f} MB ({compression_ratio:.1f}x)"
        )

        # Prepare response with compressed data
        response = {
            "status": "success",
            "compressed": True,
            "compression": "gzip",
            "uncompressed_size_bytes": uncompressed_size,
            "compressed_size_bytes": compressed_size,
            "compression_ratio": round(compression_ratio, 2),
            "data": compressed_b64,
        }

        logger.info(f"✓ Inference complete - processed {len(images)} image(s)")
        return json.dumps(response)

    except Exception as e:
        error_msg = f"Inference failed: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return json.dumps({"error": error_msg})


def _decode_base64_image(base64_str: str) -> Image.Image:
    """Decode base64 string to PIL Image.

    Args:
        base64_str: Base64 encoded image string.

    Returns:
        PIL Image object.
    """
    # Remove data URL prefix if present
    if "," in base64_str:
        base64_str = base64_str.split(",")[1]

    # Decode and open image
    image_data = base64.b64decode(base64_str)
    image = Image.open(BytesIO(image_data)).convert("RGB")

    return image
