# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Full training pipeline following Azure MLOps Manufacturing pattern.

This pipeline:
1. Aggregates images with MLTable labels
2. Splits data into train/test/validation
3. Registers each split as a dataset
4. Optionally runs AutoML training
"""
import argparse
import logging
from datetime import datetime
from pathlib import Path

import yaml
from azure.ai.ml import Input, MLClient, Output, dsl, load_component
from azure.ai.ml.automl import image_object_detection
from azure.ai.ml.constants import AssetTypes
from azure.identity import DefaultAzureCredential

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


def load_config(config_path: str = None) -> dict:
    """Load pipeline configuration from YAML file.

    Resolution strategy:
    1. If a path is provided and exists as-is, use it.
    2. If provided path is relative and does not exist, try script-relative.
    3. If no path provided, use script-relative default: <script_dir>/config/pipeline_config.yaml.
    Raises FileNotFoundError if none of the candidate paths exist.
    """
    candidates: list[Path] = []
    script_dir = Path(__file__).parent

    if config_path:
        provided = Path(config_path)
        candidates.append(provided)
        if not provided.is_absolute():
            candidates.append(script_dir / provided)
    else:
        candidates.append(script_dir / "config" / "pipeline_config.yaml")

    for candidate in candidates:
        if candidate.exists():
            with open(candidate, "r", encoding="utf-8") as config_stream:
                return yaml.safe_load(config_stream)

    formatted = ", ".join(str(c) for c in candidates)
    raise FileNotFoundError(f"Config file not found. Tried: {formatted}")


def get_ml_client(
    subscription_id: str,
    resource_group: str,
    workspace_name: str
) -> MLClient:
    """Create Azure ML client for workspace."""
    logger.info(f"Connecting to workspace: {workspace_name}")
    credential = DefaultAzureCredential()
    return MLClient(
        credential=credential,
        subscription_id=subscription_id,
        resource_group_name=resource_group,
        workspace_name=workspace_name
    )


def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Run full training pipeline with data aggregation, split, and registration"
    )
    parser.add_argument(
        "--config",
        type=str,
        default="config/pipeline_config.yaml",
        help="Path to pipeline configuration YAML"
    )
    parser.add_argument(
        "--image-dataset-name",
        type=str,
        default="antenna-construction-images-test",
        help="Name of image dataset (uri_folder)"
    )
    parser.add_argument(
        "--image-dataset-version",
        type=str,
        default="1",
        help="Version of image dataset"
    )
    parser.add_argument(
        "--label-dataset-name",
        type=str,
        default="test_20251104_235719",
        help="Name of label dataset (MLTable with JSONL)"
    )
    parser.add_argument(
        "--label-dataset-version",
        type=str,
        default="1",
        help="Version of label dataset"
    )
    parser.add_argument(
        "--compute",
        type=str,
        default=None,
        help="Compute target name (default from config)"
    )
    parser.add_argument(
        "--display-name",
        type=str,
        default="Antenna Anomaly Detection Pipeline",
        help="Display name for pipeline run"
    )
    parser.add_argument(
        "--skip-automl",
        action="store_true",
        help="Skip AutoML training step (data prep only)"
    )
    parser.add_argument(
        "--build-id",
        type=str,
        default=None,
        help="Build ID for tracking model lineage (auto-generated if not provided)"
    )
    parser.add_argument(
        "--build-source",
        type=str,
        default="azure-ml-pipeline",
        help="Build source identifier"
    )

    return parser.parse_args()


def main():
    """Main execution function."""
    # Parse arguments
    args = parse_args()

    # Generate build_id dynamically if not provided
    if args.build_id is None:
        timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        args.build_id = f"build-{timestamp}"
        logger.info(f"Generated build ID: {args.build_id}")

    # Load configuration
    logger.info(f"Loading configuration from: {args.config}")
    config = load_config(args.config)

    # Get workspace configuration
    ws_cfg = config['workspace']
    data_split_cfg = config.get('data_split', {})
    automl_cfg = config.get('automl', {})

    # Create ML client
    ml_client = get_ml_client(
        ws_cfg['subscription_id'],
        ws_cfg['resource_group'],
        ws_cfg['workspace_name']
    )

    # Determine compute targets
    compute_cfg = config.get('compute', {})

    # GPU compute for training
    gpu_compute = (
        args.compute
        or compute_cfg.get('training_compute')
        or automl_cfg.get('compute_target')
    )
    if not gpu_compute:
        raise ValueError(
            "GPU compute cluster not specified. "
            "Set 'training_compute' in pipeline_config.yaml or use --compute argument."
        )

    # CPU compute for data processing steps
    cpu_compute = compute_cfg.get('cpu_compute')
    if not cpu_compute:
        raise ValueError(
            "CPU compute cluster not specified. "
            "Set 'cpu_compute' in pipeline_config.yaml."
        )

    logger.info(f"Using GPU compute for training: {gpu_compute}")
    logger.info(f"Using CPU compute for data processing: {cpu_compute}")

    # Load components
    component_dir = Path(__file__).parent / "component_specs"

    logger.info("Loading pipeline components...")
    data_agg_component = load_component(
        source=component_dir / "data_aggregation_component.yaml"
    )
    split_component = load_component(
        source=component_dir / "mltable_split_component.yaml"
    )
    register_component = load_component(
        source=component_dir / "register_data_asset_component.yaml"
    )
    register_model_component = load_component(
        source=component_dir / "register_model_component.yaml"
    )
    tag_component = load_component(
        source=component_dir / "tag_component.yaml"
    )
    logger.info("Components loaded successfully")

    # Get image dataset to extract its path dynamically
    logger.info(f"Retrieving image dataset: {args.image_dataset_name}:{args.image_dataset_version}")
    image_dataset = ml_client.data.get(
        name=args.image_dataset_name,
        version=args.image_dataset_version
    )

    # Extract the path from the dataset
    # The dataset.path format is: azureml://subscriptions/.../datastores/.../paths/...
    # We need the full azureml:// URI for the data aggregation component
    if not image_dataset.path:
        raise ValueError(
            f"Could not extract path from image dataset '{args.image_dataset_name}:{args.image_dataset_version}'. "
            "The dataset must have a valid path property."
        )

    images_absolute_path = image_dataset.path
    logger.info(f"✓ Using dynamic image dataset path: {images_absolute_path}")

    # Get AutoML configuration
    automl_cfg = config.get('automl', {})

    # Define data preparation pipeline (without AutoML)
    @dsl.pipeline(
        name="antenna_data_preparation",
        description="Data pipeline: aggregate, split, register datasets",
        compute=cpu_compute  # CPU compute for data processing
    )
    def data_prep_pipeline(
        image_dataset,
        label_dataset,
        images_absolute_path: str,
        train_ratio: float = 0.8,
        test_ratio: float = 0.2,
        create_validation: bool = True,
        validation_ratio: float = 0.1,
        random_seed: int = 42
    ):
        """Data preparation pipeline (no training).

        Args:
            image_dataset: Input images (uri_folder)
            label_dataset: Input labels (MLTable with JSONL)
            images_absolute_path: Absolute path to images
            train_ratio: Training set ratio
            test_ratio: Test set ratio
            create_validation: Create validation set
            validation_ratio: Validation set ratio (from train)
            random_seed: Random seed for reproducibility
        """
        # Step 1: Data Aggregation
        agg_step = data_agg_component(
            input_image_data_path=image_dataset,
            input_label_data_path=label_dataset,
            input_images_string_absolute_path=images_absolute_path
        )
        agg_step.name = "data_aggregation"

        # Step 2: Split Data
        split_step = split_component(
            input_mltable=agg_step.outputs.output_path,
            train_ratio=train_ratio,
            test_ratio=test_ratio,
            create_validation=create_validation,
            validation_ratio=validation_ratio,
            random_seed=random_seed
        )
        split_step.name = "data_split"

        # Step 3a: Register Training Dataset
        register_train = register_component(
            input_data=split_step.outputs.train_output,
            dataset_name="antenna-train-mltable",
            dataset_description="Training dataset for antenna anomaly detection"
        )
        register_train.name = "register_train_dataset"

        # Step 3b: Register Test Dataset
        register_test = register_component(
            input_data=split_step.outputs.test_output,
            dataset_name="antenna-test-mltable",
            dataset_description="Test dataset for antenna anomaly detection"
        )
        register_test.name = "register_test_dataset"

        # Step 3c: Register Validation Dataset
        register_val = register_component(
            input_data=split_step.outputs.validation_output,
            dataset_name="antenna-validation-mltable",
            dataset_description="Validation dataset for antenna anomaly detection"
        )
        register_val.name = "register_validation_dataset"

        return {
            "aggregated_mltable": agg_step.outputs.output_path,
            "train_data": split_step.outputs.train_output,
            "test_data": split_step.outputs.test_output,
            "validation_data": split_step.outputs.validation_output,
            "train_registered": register_train.outputs.output_data,
            "test_registered": register_test.outputs.output_data,
            "validation_registered": register_val.outputs.output_data,
        }

    # Define full training pipeline (with AutoML)
    @dsl.pipeline(
        name="antenna_full_training_pipeline",
        description="Full pipeline: aggregate, split, register, and train with AutoML",
        compute=cpu_compute  # CPU compute for data processing steps
    )
    def full_training_pipeline(
        image_dataset,
        label_dataset,
        images_absolute_path: str,
        train_ratio: float = 0.8,
        test_ratio: float = 0.2,
        create_validation: bool = True,
        validation_ratio: float = 0.1,
        random_seed: int = 42,
        max_trials: int = 10,
        max_concurrent_trials: int = 2,
        build_source: str = "azure-ml-pipeline",
        build_id: str = "local-build"
    ):
        """Full training pipeline with AutoML.

        Args:
            image_dataset: Input images (uri_folder)
            label_dataset: Input labels (MLTable with JSONL)
            images_absolute_path: Absolute path to images
            train_ratio: Training set ratio
            test_ratio: Test set ratio
            create_validation: Create validation set
            validation_ratio: Validation set ratio (from train)
            random_seed: Random seed for reproducibility
            max_trials: Maximum number of AutoML trials
            max_concurrent_trials: Max concurrent AutoML trials
            build_source: Build source identifier
            build_id: Build ID for tracking
        """
        # Step 1: Data Aggregation
        agg_step = data_agg_component(
            input_image_data_path=image_dataset,
            input_label_data_path=label_dataset,
            input_images_string_absolute_path=images_absolute_path
        )
        agg_step.name = "data_aggregation"

        # Step 2: Split Data
        split_step = split_component(
            input_mltable=agg_step.outputs.output_path,
            train_ratio=train_ratio,
            test_ratio=test_ratio,
            create_validation=create_validation,
            validation_ratio=validation_ratio,
            random_seed=random_seed
        )
        split_step.name = "data_split"

        # Step 3a: Register Training Dataset
        register_train = register_component(
            input_data=split_step.outputs.train_output,
            dataset_name="antenna-train-mltable",
            dataset_description="Training dataset for antenna anomaly detection"
        )
        register_train.name = "register_train_dataset"

        # Step 3b: Register Test Dataset
        register_test = register_component(
            input_data=split_step.outputs.test_output,
            dataset_name="antenna-test-mltable",
            dataset_description="Test dataset for antenna anomaly detection"
        )
        register_test.name = "register_test_dataset"

        # Step 3c: Register Validation Dataset
        register_val = register_component(
            input_data=split_step.outputs.validation_output,
            dataset_name="antenna-validation-mltable",
            dataset_description="Validation dataset for antenna anomaly detection"
        )
        register_val.name = "register_validation_dataset"

        # Step 4: AutoML Training (uses GPU compute)
        train_step = image_object_detection(
            training_data=register_train.outputs.output_data,
            validation_data=register_test.outputs.output_data,
            target_column_name="label",
            primary_metric=automl_cfg.get('primary_metric', 'mean_average_precision'),
            compute=gpu_compute,  # GPU compute for training
            outputs={"best_model": Output(type=AssetTypes.MLFLOW_MODEL)}
        )

        # Set training limits (only max_trials and max_concurrent_trials supported for image tasks)
        train_step.set_limits(
            max_trials=max_trials,
            max_concurrent_trials=max_concurrent_trials
        )
        train_step.name = "automl_training"

        # Step 5: Register Model to MLflow Model Registry
        register_model_step = register_model_component(
            model_input_path=train_step.outputs.best_model,
            model_base_name="antenna-anomaly-detection-model",
            build_source=build_source,
            build_id=build_id
        )
        register_model_step.name = "register_model"

        # Step 6: Tag Best Model
        tag_step = tag_component(
            model_metadata_path=register_model_step.outputs.model_metadata_path,
            model_base_name="antenna-anomaly-detection-model"
        )
        tag_step.name = "tag_best_model"

        return {
            "aggregated_mltable": agg_step.outputs.output_path,
            "train_data": split_step.outputs.train_output,
            "test_data": split_step.outputs.test_output,
            "validation_data": split_step.outputs.validation_output,
            "train_registered": register_train.outputs.output_data,
            "test_registered": register_test.outputs.output_data,
            "validation_registered": register_val.outputs.output_data,
            "best_model": train_step.outputs.best_model,
            "model_metadata": register_model_step.outputs.model_metadata_path,
            "best_model_metadata": tag_step.outputs.best_model_metadata_path
        }

    # Create pipeline inputs
    image_input = Input(
        type=AssetTypes.URI_FOLDER,
        path=f"azureml:{args.image_dataset_name}:{args.image_dataset_version}"
    )

    label_input = Input(
        type=AssetTypes.MLTABLE,
        path=f"azureml:{args.label_dataset_name}:{args.label_dataset_version}"
    )

    # Choose pipeline based on skip_automl flag and set training params
    if args.skip_automl:
        pipeline_func = data_prep_pipeline
        pipeline_type = "Data Preparation Only"
    else:
        pipeline_func = full_training_pipeline
        pipeline_type = "Full Training with AutoML"

        # Set AutoML training limits from configuration (removed fast-training override)
        automl_max_trials = automl_cfg.get('max_trials', 10)
        automl_concurrent_trials = automl_cfg.get('max_concurrent_trials', 1)

    # Create pipeline instance with appropriate parameters
    pipeline_params = {
        "image_dataset": image_input,
        "label_dataset": label_input,
        "images_absolute_path": images_absolute_path,
        "train_ratio": data_split_cfg.get('train_ratio', 0.8),
        "test_ratio": data_split_cfg.get('test_ratio', 0.2),
        "create_validation": data_split_cfg.get('create_validation', True),
        "validation_ratio": data_split_cfg.get('validation_ratio', 0.1),
        "random_seed": data_split_cfg.get('random_seed', 42)
    }

    # Add AutoML parameters if not skipping
    if not args.skip_automl:
        pipeline_params.update({
            "max_trials": automl_max_trials,
            "max_concurrent_trials": automl_concurrent_trials,
            "build_source": args.build_source,
            "build_id": args.build_id
        })

    pipeline_job = pipeline_func(**pipeline_params)

    # Set pipeline properties
    pipeline_job.display_name = args.display_name
    pipeline_job.experiment_name = "antenna-anomaly-detection-training"

    # Submit pipeline
    logger.info("=" * 80)
    logger.info(f"Submitting {pipeline_type} pipeline to Azure ML")
    logger.info("=" * 80)
    logger.info(f"Image dataset: {args.image_dataset_name}:{args.image_dataset_version}")
    logger.info(f"Label dataset: {args.label_dataset_name}:{args.label_dataset_version}")
    logger.info(f"Images absolute path: {images_absolute_path}")
    logger.info(f"GPU Compute (training): {gpu_compute}")
    logger.info(f"CPU Compute (data processing): {cpu_compute}")
    logger.info(f"Skip AutoML: {args.skip_automl}")
    if not args.skip_automl:
        logger.info(f"Build source: {args.build_source}")
        logger.info(f"Build ID: {args.build_id}")
    logger.info(f"Train ratio: {data_split_cfg.get('train_ratio', 0.8)}")
    logger.info(f"Test ratio: {data_split_cfg.get('test_ratio', 0.2)}")
    logger.info(f"Create validation: {data_split_cfg.get('create_validation', True)}")
    logger.info("=" * 80)

    returned_job = ml_client.jobs.create_or_update(pipeline_job)

    logger.info("Pipeline submitted successfully!")
    logger.info(f"Job name: {returned_job.name}")
    logger.info(f"Job URL: {returned_job.studio_url}")
    logger.info("=" * 80)
    logger.info("Pipeline Steps:")
    logger.info("  1. Data Aggregation - Combine images with MLTable labels")
    logger.info("  2. Data Split - Create train/test/validation sets")
    logger.info("  3. Register Datasets - Register each split as versioned dataset")
    if not args.skip_automl:
        logger.info("  4. AutoML Training - Train object detection model")
    logger.info("=" * 80)


if __name__ == "__main__":
    main()
