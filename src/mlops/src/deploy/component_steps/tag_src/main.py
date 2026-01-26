# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Tag the best performing model in MLflow Model Registry.

Compares new model with existing best model based on mean_average_precision
and updates the best_model tag accordingly.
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
        description="Tag best model in MLflow Model Registry"
    )

    parser.add_argument(
        "--model-metadata-path",
        type=str,
        required=True,
        help="Path to new model metadata from registration step"
    )
    parser.add_argument(
        "--model-base-name",
        type=str,
        required=True,
        help="Base name of the registered model"
    )
    parser.add_argument(
        "--best-model-metadata-path",
        type=str,
        required=True,
        help="Output path for best model metadata"
    )

    return parser.parse_args()


def write_best_model_file(
    best_model_metadata_path: str,
    model_name: str,
    model_version: str
):
    """Write best model metadata to JSON file.

    Args:
        best_model_metadata_path: Output directory path.
        model_name: Name of the best model.
        model_version: Version of the best model.
    """
    os.makedirs(best_model_metadata_path, exist_ok=True)
    metadata_file = os.path.join(
        best_model_metadata_path,
        "best_model_metadata.json"
    )

    metadata = {
        "name": model_name,
        "version": str(model_version)
    }

    with open(metadata_file, 'w') as f:
        json.dump(metadata, f, indent=2)

    logger.info(f"✓ Best model metadata written to: {metadata_file}")


def main(
    model_metadata_path: str,
    model_base_name: str,
    best_model_metadata_path: str,
    experiment_name: str,
    tracking_uri: str
):
    """Compare models and tag the best one.

    Args:
        model_metadata_path: Path to new model metadata.
        model_base_name: Base name of registered model.
        best_model_metadata_path: Output path for best model metadata.
        experiment_name: MLflow experiment name.
        tracking_uri: MLflow tracking URI.
    """
    logger.info("=" * 80)
    logger.info("TAG BEST MODEL")
    logger.info("=" * 80)

    # Set MLflow tracking
    logger.info(f"Tracking URI: {tracking_uri}")
    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment(experiment_name)

    # Read new model metadata
    metadata_file = os.path.join(model_metadata_path, "model_metadata.json")
    logger.info(f"Reading new model metadata: {metadata_file}")

    if not os.path.exists(metadata_file):
        raise FileNotFoundError(f"Model metadata not found: {metadata_file}")

    with open(metadata_file, 'r') as f:
        model_metadata = json.load(f)

    new_mean_average_precision = model_metadata["mean_average_precision"]
    new_model_version = model_metadata["version"]

    logger.info(f"New model version: {new_model_version}")
    logger.info(f"New model mAP: {new_mean_average_precision}")

    # Search for existing best model
    logger.info(f"Searching for existing best model: {model_base_name}")
    mlflow_client = MlflowClient()

    models = mlflow_client.search_model_versions(
        f"name = '{model_base_name}'"
    )

    # Find current best model
    best_model = None
    for model in models:
        if 'best_model' not in model.tags:
            continue

        best_model_value = model.tags['best_model']
        if best_model_value.lower() == 'true':
            best_model = model
            logger.info(f"Found existing best model: version {model.version}")
            break

    # Case 1: No best model exists yet
    if best_model is None:
        logger.info("No best model found - tagging current model as best")
        mlflow_client.set_model_version_tag(
            name=model_base_name,
            version=new_model_version,
            key="best_model",
            value="true"
        )
        logger.info(f"✓ Tagged version {new_model_version} as best_model=true")
        write_best_model_file(
            best_model_metadata_path,
            model_base_name,
            new_model_version
        )
        logger.info("=" * 80)
        return

    # Case 2: Best model exists - compare performance
    best_model_version = best_model.version
    best_model_mean_average_precision = float(
        best_model.tags["mean_average_precision"]
    )

    logger.info(f"Current best model version: {best_model_version}")
    logger.info(f"Current best model mAP: {best_model_mean_average_precision}")
    logger.info("-" * 80)

    # Compare models
    if best_model_mean_average_precision >= new_mean_average_precision:
        logger.info(
            f"Current best model (mAP={best_model_mean_average_precision:.4f}) "
            f">= new model (mAP={new_mean_average_precision:.4f})"
        )
        logger.info("Keeping existing best model")
        write_best_model_file(
            best_model_metadata_path,
            model_base_name,
            best_model_version
        )
    else:
        logger.info(
            f"New model (mAP={new_mean_average_precision:.4f}) "
            f"> current best (mAP={best_model_mean_average_precision:.4f})"
        )
        logger.info("Updating best model tags...")

        # Tag new model as best
        mlflow_client.set_model_version_tag(
            name=model_base_name,
            version=new_model_version,
            key="best_model",
            value="true"
        )
        logger.info(f"✓ Tagged version {new_model_version} as best_model=true")

        # Untag previous best
        mlflow_client.set_model_version_tag(
            name=model_base_name,
            version=best_model_version,
            key="best_model",
            value="false"
        )
        logger.info(f"✓ Tagged version {best_model_version} as best_model=false")

        write_best_model_file(
            best_model_metadata_path,
            model_base_name,
            new_model_version
        )

    logger.info("=" * 80)
    logger.info("BEST MODEL TAGGING COMPLETE")
    logger.info("=" * 80)


if __name__ == "__main__":
    args = parse_args()

    # Get Azure ML context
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
        model_metadata_path=args.model_metadata_path,
        model_base_name=args.model_base_name,
        best_model_metadata_path=args.best_model_metadata_path,
        experiment_name=experiment_name,
        tracking_uri=tracking_uri
    )
