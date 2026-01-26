# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Split MLTable into train/test/validation sets.

This component reads an MLTable with JSONL annotations and splits them
into separate train, test, and optionally validation MLTables.
"""
import argparse
import json
import logging
import random
from pathlib import Path
from typing import List, Dict, Any

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description="Split MLTable into train/test/validation sets"
    )

    parser.add_argument(
        "--input-mltable",
        dest="input_mltable",
        type=str,
        required=True,
        help="Input MLTable path"
    )

    parser.add_argument(
        "--train-ratio",
        dest="train_ratio",
        type=float,
        default=0.8,
        help="Training set ratio (default: 0.8)"
    )

    parser.add_argument(
        "--test-ratio",
        dest="test_ratio",
        type=float,
        default=0.2,
        help="Test set ratio (default: 0.2)"
    )

    parser.add_argument(
        "--create-validation",
        dest="create_validation",
        type=lambda x: str(x).lower() == 'true',
        default=True,
        help="Create validation set from training data"
    )

    parser.add_argument(
        "--validation-ratio",
        dest="validation_ratio",
        type=float,
        default=0.1,
        help="Validation ratio from training set (default: 0.1)"
    )

    parser.add_argument(
        "--random-seed",
        dest="random_seed",
        type=int,
        default=42,
        help="Random seed for reproducibility"
    )

    parser.add_argument(
        "--train-output",
        dest="train_output",
        type=str,
        required=True,
        help="Output path for training MLTable"
    )

    parser.add_argument(
        "--test-output",
        dest="test_output",
        type=str,
        required=True,
        help="Output path for test MLTable"
    )

    parser.add_argument(
        "--validation-output",
        dest="validation_output",
        type=str,
        required=True,
        help="Output path for validation MLTable"
    )

    return parser.parse_args()


def read_jsonl(jsonl_path: Path) -> List[Dict[str, Any]]:
    """Read JSONL file and return list of JSON objects."""
    jsonl_list = []
    with open(jsonl_path, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    jsonl_list.append(json.loads(line))
                except json.JSONDecodeError as e:
                    logger.warning(f"Failed to parse line: {line[:100]}... Error: {e}")
    return jsonl_list


def create_mltable_file(annotations_filename: str) -> str:
    """Create MLTable file content."""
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


def write_jsonl(jsonl_list: List[Dict[str, Any]], output_path: Path):
    """Write JSONL file."""
    with open(output_path, 'w', encoding='utf-8') as f:
        for item in jsonl_list:
            f.write(json.dumps(item) + '\n')


def main():
    """Main execution function."""
    args = parse_args()

    # Set random seed
    random.seed(args.random_seed)

    # Convert paths
    input_path = Path(args.input_mltable)
    train_output = Path(args.train_output)
    test_output = Path(args.test_output)
    val_output = Path(args.validation_output)

    logger.info("=" * 80)
    logger.info("MLTable Split Component")
    logger.info("=" * 80)
    logger.info(f"Input MLTable: {input_path}")
    logger.info(f"Train ratio: {args.train_ratio}")
    logger.info(f"Test ratio: {args.test_ratio}")
    logger.info(f"Create validation: {args.create_validation}")
    logger.info(f"Validation ratio: {args.validation_ratio}")
    logger.info(f"Random seed: {args.random_seed}")

    # Find JSONL file in input MLTable
    jsonl_files = list(input_path.glob("*.jsonl"))
    if not jsonl_files:
        raise FileNotFoundError(f"No JSONL files found in {input_path}")

    jsonl_file = jsonl_files[0]
    logger.info(f"Reading annotations from: {jsonl_file.name}")

    # Read all annotations
    jsonl_list = read_jsonl(jsonl_file)
    total_count = len(jsonl_list)
    logger.info(f"Total annotations: {total_count}")

    if total_count == 0:
        raise ValueError("No annotations found in JSONL file!")

    # Shuffle data
    random.shuffle(jsonl_list)

    # Calculate split sizes
    test_count = int(total_count * args.test_ratio)
    train_val_count = total_count - test_count

    if args.create_validation:
        val_count = int(train_val_count * args.validation_ratio)
        train_count = train_val_count - val_count
    else:
        train_count = train_val_count
        val_count = 0

    logger.info(f"Split sizes: train={train_count}, test={test_count}, val={val_count}")

    # Split data
    test_data = jsonl_list[:test_count]
    train_val_data = jsonl_list[test_count:]

    if args.create_validation:
        val_data = train_val_data[:val_count]
        train_data = train_val_data[val_count:]
    else:
        train_data = train_val_data
        val_data = []

    # Create output directories
    train_output.mkdir(parents=True, exist_ok=True)
    test_output.mkdir(parents=True, exist_ok=True)
    val_output.mkdir(parents=True, exist_ok=True)

    # Write train MLTable
    train_jsonl = train_output / "annotations.jsonl"
    write_jsonl(train_data, train_jsonl)
    train_mltable = train_output / "MLTable"
    with open(train_mltable, 'w') as f:
        f.write(create_mltable_file("annotations.jsonl"))
    logger.info(f"Created train MLTable with {len(train_data)} annotations")

    # Write test MLTable
    test_jsonl = test_output / "annotations.jsonl"
    write_jsonl(test_data, test_jsonl)
    test_mltable = test_output / "MLTable"
    with open(test_mltable, 'w') as f:
        f.write(create_mltable_file("annotations.jsonl"))
    logger.info(f"Created test MLTable with {len(test_data)} annotations")

    # Write validation MLTable
    if args.create_validation and val_data:
        val_jsonl = val_output / "annotations.jsonl"
        write_jsonl(val_data, val_jsonl)
        val_mltable = val_output / "MLTable"
        with open(val_mltable, 'w') as f:
            f.write(create_mltable_file("annotations.jsonl"))
        logger.info(f"Created validation MLTable with {len(val_data)} annotations")
    else:
        # Create empty validation MLTable
        val_jsonl = val_output / "annotations.jsonl"
        write_jsonl([], val_jsonl)
        val_mltable = val_output / "MLTable"
        with open(val_mltable, 'w') as f:
            f.write(create_mltable_file("annotations.jsonl"))
        logger.info("Created empty validation MLTable")

    logger.info("=" * 80)
    logger.info("MLTable split completed successfully!")
    logger.info("=" * 80)


if __name__ == "__main__":
    main()
