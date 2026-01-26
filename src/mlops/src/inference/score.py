# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Custom scoring script for AutoML object detection model online endpoint.

This script handles model loading and inference for AutoML trained object detection models
deployed as an Azure ML online endpoint.
"""

import base64
import json
import logging
import os
from io import BytesIO

from PIL import Image

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def init():
    """Initialize the model and any required resources.

    This function is called when the container is initialized/started.
    Load your model here and store it in a global variable.
    """
    global model

    try:
        import torch

        # Get the model path from environment variable
        model_path = os.getenv("AZUREML_MODEL_DIR")
        logger.info(f"Model directory: {model_path}")

        # Check if CUDA is available
        device = "cuda" if torch.cuda.is_available() else "cpu"
        logger.info(f"Using device: {device}")

        # Set environment variable to force CPU loading for PyTorch models
        if device == "cpu":
            logger.info("Setting torch to load models on CPU")
            os.environ["CUDA_VISIBLE_DEVICES"] = ""

        # List contents of model directory for debugging
        if model_path and os.path.exists(model_path):
            logger.info(f"Contents of model directory: {os.listdir(model_path)}")

            # Try to find MLmodel file
            mlmodel_path = os.path.join(model_path, "MLmodel")
            if os.path.exists(mlmodel_path):
                logger.info("Found MLmodel file, loading as MLflow model with CPU mapping")
                import mlflow.pyfunc

                # Monkey-patch torch.load to force CPU mapping
                original_torch_load = torch.load

                def cpu_torch_load(*args, **kwargs):
                    kwargs['map_location'] = torch.device('cpu')
                    return original_torch_load(*args, **kwargs)

                torch.load = cpu_torch_load
                try:
                    model = mlflow.pyfunc.load_model(model_path)
                finally:
                    torch.load = original_torch_load
            else:
                logger.info("No MLmodel file found, attempting AutoML model loading")
                # Try loading as AutoML model
                from azureml.automl.dnn.vision.common.model_export_utils import load_model
                model = load_model(model_path)
        else:
            logger.error(f"Model path does not exist: {model_path}")
            raise ValueError(f"Model path not found: {model_path}")

        logger.info("Model loaded successfully")

    except Exception as e:
        logger.error(f"Error during model initialization: {str(e)}", exc_info=True)
        raise


def run(raw_data: str) -> str:
    """Run inference on the input data.

    Args:
        raw_data: JSON string containing the input data.
            Expected format:
            {
                "image": "<base64_encoded_image>"
            }
            or
            {
                "image_url": "http://example.com/image.jpg"
            }

    Returns:
        JSON string containing detected objects with bounding boxes, labels, and scores.
    """
    try:
        logger.info("Processing inference request")

        # Parse input JSON
        data = json.loads(raw_data)

        # Handle base64 encoded image
        if "image" in data:
            image_data = base64.b64decode(data["image"])
            image = Image.open(BytesIO(image_data)).convert("RGB")
        elif "image_url" in data:
            import requests
            response = requests.get(data["image_url"])
            image = Image.open(BytesIO(response.content)).convert("RGB")
        else:
            raise ValueError("Input must contain either 'image' (base64) or 'image_url'")

        # Run inference using MLflow model
        # AutoML models expect binary image data in a dictionary format
        import io
        img_bytes = io.BytesIO()
        image.save(img_bytes, format='JPEG')
        img_bytes.seek(0)

        # Create input in the format MLflow expects
        input_data = {"image": img_bytes.read()}
        predictions = model.predict(input_data)

        # Format the output - Convert DataFrame/dict to JSON-serializable format
        if hasattr(predictions, 'to_dict'):
            # If it's a DataFrame, convert to dict
            predictions_dict = predictions.to_dict(orient='records')
        elif isinstance(predictions, dict):
            predictions_dict = predictions
        else:
            predictions_dict = {"raw": str(predictions)}

        result = {
            "predictions": predictions_dict,
            "success": True
        }

        logger.info("Inference completed successfully")
        return json.dumps(result)

    except Exception as e:
        logger.error(f"Error during inference: {str(e)}")
        error_result = {
            "error": str(e),
            "success": False
        }
        return json.dumps(error_result)
