# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Data aggregation component - combines images with MLTable annotations.

This component aggregates:
- Image files from a uri_folder dataset
- JSONL annotation files (COCO format or dummy annotations)

Creates an MLTable output with absolute image paths for AutoML training.
"""
import argparse
import json
import logging
import os
from pathlib import Path

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Aggregate images and labels into MLTable format"
    )

    parser.add_argument(
        "--input-image-data-path",
        dest="input_image_data_path",
        type=str,
        required=True,
        help="Path to folder containing images (uri_folder dataset)"
    )

    parser.add_argument(
        "--input-label-data-path",
        dest="input_label_data_path",
        type=str,
        required=True,
        help="Path to MLTable or folder containing JSONL annotation files"
    )

    parser.add_argument(
        "--input-images-string-absolute-path",
        dest="input_images_string_absolute_path",
        type=str,
        required=True,
        help="Absolute AML path to images (azureml://...)"
    )

    parser.add_argument(
        "--output-path",
        dest="output_path",
        type=str,
        required=True,
        help="Output path for aggregated MLTable"
    )

    return parser.parse_args()


def aggregate_label_mltables(
    label_data_path: Path,
    images_absolute_path: str
) -> list[str]:
    """Aggregate JSONL files and set absolute image paths.

    Args:
        label_data_path: Path to MLTable or folder with JSONL files.
        images_absolute_path: Absolute Azure ML path to images.

    Returns:
        List of JSON line strings with absolute image paths.
    """
    json_lines = []

    # Find all JSONL files - check both root and subdirectories
    jsonl_files = list(label_data_path.glob("*.jsonl"))

    # If no JSONL at root, check subdirectories (MLTable export structure)
    if not jsonl_files:
        jsonl_files = list(label_data_path.glob("**/*.jsonl"))

    if not jsonl_files:
        logger.warning(f"No JSONL files found in {label_data_path}")
        return json_lines

    logger.info(f"Found {len(jsonl_files)} JSONL files to process")

    for jsonl_file in jsonl_files:
        logger.info(f"Processing: {jsonl_file.name}")
        with open(jsonl_file, 'r', encoding='utf-8') as f:
            for line in f:
                try:
                    # Parse JSON line
                    json_obj = json.loads(line.strip())

                    # Get image filename (handle both relative and absolute paths)
                    image_url = json_obj.get("image_url", "")
                    image_filename = os.path.basename(image_url)

                    # Set absolute image path for Azure ML
                    absolute_image_url = os.path.join(
                        images_absolute_path,
                        image_filename
                    )
                    json_obj["image_url"] = absolute_image_url

                    # Add to output
                    json_lines.append(json.dumps(json_obj))

                    # (Fast training removed) previously limited to 20 images

                except Exception as exc:
                    logger.error(f"Error parsing line from {jsonl_file.name}: {exc}")
                    logger.error(f"Problematic line: {line[:100]}...")
                    continue

    logger.info(f"Aggregated {len(json_lines)} annotations")
    return json_lines


def create_mltable_file(annotations_filename: str) -> str:
    """Create MLTable file content.

    Args:
        annotations_filename: Name of the JSONL annotations file.

    Returns:
        MLTable file content as string.
    """
    return f"""paths:
  - file: ./{annotations_filename}
transformations:
  - read_json_lines:
        encoding: utf8
        invalid_lines: error
        include_path_column: false
  - convert_column_types:
      - columns: image_url
        column_type: stream_info
"""


def main():
    """Main execution function."""
    args = parse_args()

    # Convert paths to Path objects
    input_image_path = Path(args.input_image_data_path)
    input_label_path = Path(args.input_label_data_path)
    output_path = Path(args.output_path)

    logger.info("=" * 80)
    logger.info("Data Aggregation Component")
    logger.info("=" * 80)
    logger.info(f"Input image path: {input_image_path}")
    logger.info(f"Input label path: {input_label_path}")
    logger.info(f"Images absolute path: {args.input_images_string_absolute_path}")
    logger.info(f"Output path: {output_path}")

    # Validate inputs
    if not input_image_path.exists():
        raise FileNotFoundError(f"Image path not found: {input_image_path}")
    if not input_label_path.exists():
        raise FileNotFoundError(f"Label path not found: {input_label_path}")

    # Create output directory
    output_path.mkdir(parents=True, exist_ok=True)

    # Aggregate labels from JSONL files
    logger.info("Aggregating JSONL annotation files...")
    json_lines = aggregate_label_mltables(
        input_label_path,
        args.input_images_string_absolute_path
    )

    if not json_lines:
        raise ValueError("No annotations found! Check input label path.")

    # Write aggregated annotations file
    annotations_file = output_path / "annotations.jsonl"
    with open(annotations_file, 'w', encoding='utf-8') as f:
        f.write('\n'.join(json_lines))

    logger.info(f"Created annotations file: {annotations_file}")
    logger.info(f"Total annotations: {len(json_lines)}")

    # Create MLTable file
    mltable_content = create_mltable_file(annotations_file.name)
    mltable_path = output_path / "MLTable"
    with open(mltable_path, 'w', encoding='utf-8') as f:
        f.write(mltable_content)

    logger.info(f"Created MLTable file: {mltable_path}")
    logger.info("=" * 80)
    logger.info("Data aggregation completed successfully!")
    logger.info("=" * 80)


if __name__ == "__main__":
    main()
