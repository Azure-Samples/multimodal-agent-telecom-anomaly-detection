# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Register the best AutoML model to MLflow Model Registry.

Reads the AutoML output model, registers it to the Model Registry,
extracts metrics, and creates model_metadata.json for downstream tagging.
"""
import argparse
import json
import logging
import os

import mlflow
from azureml.core import Run
from mlflow.tracking.client import MlflowClient

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Register AutoML model to MLflow Model Registry"
    )

    parser.add_argument(
        "--model-input-path",
        type=str,
        required=True,
        help="Path to input model from AutoML (MLflow model)"
    )
    parser.add_argument(
        "--model-base-name",
        type=str,
        required=True,
        help="Base name for registered model"
    )
    parser.add_argument(
        "--model-metadata-path",
        type=str,
        required=True,
        help="Output path for model metadata JSON"
    )
    parser.add_argument(
        "--build-source",
        type=str,
        default="azure-ml-pipeline",
        help="Build source identifier"
    )
    parser.add_argument(
        "--build-id",
        type=str,
        default="",
        help="Build ID for tracking"
    )

    return parser.parse_args()


def extract_run_id_from_mlmodel(model_path: str) -> str:
    """Extract run ID from MLmodel file.

    Args:
        model_path: Path to the model directory containing MLmodel file.

    Returns:
        Run ID string.

    Raises:
        FileNotFoundError: If MLmodel file not found.
        ValueError: If run_id not found in MLmodel file.
    """
    mlmodel_path = os.path.join(model_path, "MLmodel")

    if not os.path.exists(mlmodel_path):
        raise FileNotFoundError(f"MLmodel file not found at {mlmodel_path}")

    logger.info(f"Reading MLmodel file: {mlmodel_path}")

    with open(mlmodel_path, 'r') as f:
        for line in f:
            if "run_id" in line:
                run_id = line.split(":")[1].strip()
                logger.info(f"✓ Extracted run_id: {run_id}")
                return run_id

    raise ValueError("run_id not found in MLmodel file")


def main(
    model_input_path: str,
    model_base_name: str,
    model_metadata_path: str,
    experiment_name: str,
    tracking_uri: str,
    build_source: str,
    build_id: str
):
    """Register model and create metadata.

    Args:
        model_input_path: Path to AutoML output model.
        model_base_name: Name for registered model.
        model_metadata_path: Output path for metadata JSON.
        experiment_name: MLflow experiment name.
        tracking_uri: MLflow tracking URI.
        build_source: Build source identifier.
        build_id: Build ID for tracking.
    """
    logger.info("=" * 80)
    logger.info("REGISTER MODEL TO MLFLOW MODEL REGISTRY")
    logger.info("=" * 80)

    # Set MLflow tracking
    logger.info(f"Setting tracking URI: {tracking_uri}")
    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment(experiment_name)

    # Extract run ID from model
    logger.info(f"Model input path: {model_input_path}")
    run_id = extract_run_id_from_mlmodel(model_input_path)

    # Construct model URI
    model_uri = f"runs:/{run_id}/outputs/mlflow-model/"
    logger.info(f"Model URI: {model_uri}")

    # Register the model
    logger.info(f"Registering model as: {model_base_name}")
    model_version = mlflow.register_model(model_uri, model_base_name)
    version = model_version.version
    logger.info(f"✓ Model registered successfully as version: {version}")

    # Get metrics from the AutoML run
    logger.info("Extracting metrics from AutoML run...")
    run = mlflow.get_run(run_id=run_id)

    mean_average_precision = run.data.metrics.get('mean_average_precision', 0.0)
    precision = run.data.metrics.get('precision', 0.0)
    recall = run.data.metrics.get('recall', 0.0)

    logger.info(f"  mean_average_precision: {mean_average_precision}")
    logger.info(f"  precision: {precision}")
    logger.info(f"  recall: {recall}")

    # Tag the model version with metrics and metadata
    logger.info("Tagging model version with metrics...")
    client = MlflowClient()

    tags_to_set = {
        "mean_average_precision": str(mean_average_precision),
        "precision": str(precision),
        "recall": str(recall),
        "best_model": "false",  # Will be updated by tag component
        "build_source": build_source,
        "build_id": build_id
    }

    for key, value in tags_to_set.items():
        client.set_model_version_tag(
            name=model_base_name,
            version=version,
            key=key,
            value=value
        )
        logger.info(f"  ✓ Set tag: {key} = {value}")

    # Create model metadata JSON for tag component
    logger.info("Creating model metadata JSON...")
    metadata = {
        "name": model_base_name,
        "version": str(version),
        "mean_average_precision": mean_average_precision
    }

    os.makedirs(model_metadata_path, exist_ok=True)
    metadata_file = os.path.join(model_metadata_path, "model_metadata.json")

    with open(metadata_file, 'w') as f:
        json.dump(metadata, f, indent=2)

    logger.info(f"✓ Model metadata written to: {metadata_file}")
    logger.info("=" * 80)
    logger.info("MODEL REGISTRATION COMPLETE")
    logger.info("=" * 80)


if __name__ == "__main__":
    args = parse_args()

    # Get Azure ML context for experiment name and tracking URI
    aml_context = Run.get_context()

    if hasattr(aml_context, 'experiment'):
        experiment_name = aml_context.experiment.name
        tracking_uri = aml_context.experiment.workspace.get_mlflow_tracking_uri()
        logger.info(f"Running in Azure ML - Experiment: {experiment_name}")
    else:
        # Local testing fallback
        experiment_name = 'local-experiment'
        tracking_uri = "http://localhost:5000"
        logger.warning("Running locally - using default tracking URI")

    main(
        model_input_path=args.model_input_path,
        model_base_name=args.model_base_name,
        model_metadata_path=args.model_metadata_path,
        experiment_name=experiment_name,
        tracking_uri=tracking_uri,
        build_source=args.build_source,
        build_id=args.build_id
    )
