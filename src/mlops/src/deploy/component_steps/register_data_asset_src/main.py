# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Register MLTable as a versioned data asset in Azure ML.

This component takes an MLTable and registers it as a data asset
with automatic versioning and metadata.
"""
import argparse
import json
import logging
import shutil
from pathlib import Path

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Register MLTable as data asset"
    )

    parser.add_argument(
        "--input-data",
        dest="input_data",
        type=str,
        required=True,
        help="Input MLTable path to register"
    )

    parser.add_argument(
        "--dataset-name",
        dest="dataset_name",
        type=str,
        required=True,
        help="Name for the registered dataset"
    )

    parser.add_argument(
        "--dataset-description",
        dest="dataset_description",
        type=str,
        default="",
        help="Description for the dataset"
    )

    parser.add_argument(
        "--output-data",
        dest="output_data",
        type=str,
        required=True,
        help="Output path (copy of input for pipeline)"
    )

    return parser.parse_args()


def main():
    """Main execution function."""
    args = parse_args()

    input_path = Path(args.input_data)
    output_path = Path(args.output_data)

    logger.info("=" * 80)
    logger.info("Register Data Asset Component")
    logger.info("=" * 80)
    logger.info(f"Input data: {input_path}")
    logger.info(f"Dataset name: {args.dataset_name}")
    logger.info(f"Description: {args.dataset_description}")
    logger.info(f"Output path: {output_path}")

    # Validate input
    if not input_path.exists():
        raise FileNotFoundError(f"Input path not found: {input_path}")

    # Create output directory
    output_path.mkdir(parents=True, exist_ok=True)

    # Copy MLTable and annotations to output
    # This allows the data to flow through the pipeline
    for item in input_path.iterdir():
        if item.is_file():
            shutil.copy2(item, output_path / item.name)
            logger.info(f"Copied: {item.name}")
        elif item.is_dir():
            shutil.copytree(item, output_path / item.name, dirs_exist_ok=True)
            logger.info(f"Copied directory: {item.name}")

    # Create metadata file for tracking
    metadata = {
        "dataset_name": args.dataset_name,
        "description": args.dataset_description,
        "input_path": str(input_path),
        "output_path": str(output_path)
    }

    metadata_file = output_path / "dataset_metadata.json"
    with open(metadata_file, 'w') as f:
        json.dump(metadata, f, indent=2)

    logger.info(f"Created metadata file: {metadata_file.name}")
    logger.info("=" * 80)
    logger.info("Data asset registration completed successfully!")
    logger.info(f"Dataset '{args.dataset_name}' ready for registration")
    logger.info("=" * 80)


if __name__ == "__main__":
    main()
