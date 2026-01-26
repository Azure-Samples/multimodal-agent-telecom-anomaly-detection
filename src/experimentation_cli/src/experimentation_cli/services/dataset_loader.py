# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Dataset loading utilities.

Currently provides a single helper for reading a JSONL dataset file into an
`EvaluationDataSet`. Each line must be a JSON object with at minimum an `id`
field plus optional `input` and `expected_output` objects.
"""

from __future__ import annotations

from pathlib import Path
import json

from experimentation_cli.models import EvaluationDataSet, DataModelRow


def load_dataset_jsonl(
    path: Path | str,
    dataset_name: str,
    dataset_version: str,
) -> EvaluationDataSet:
    """Load a JSON Lines dataset file.

    Args:
        path: Path to the JSONL file.
        dataset_name: Logical dataset name for metadata.
        dataset_version: Version string for metadata.

    Returns:
        EvaluationDataSet instance populated with rows.

    Raises:
        FileNotFoundError: If the path does not exist.
        ValueError: If any line is invalid or missing required fields.
    """
    file_path = Path(path)
    if not file_path.exists():  # pragma: no cover - defensive
        raise FileNotFoundError(file_path)

    rows: list[DataModelRow] = []
    with file_path.open("r", encoding="utf-8") as f:
        for line_number, line in enumerate(f, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                obj = json.loads(stripped)
            except json.JSONDecodeError as exc:  # pragma: no cover - rare
                raise ValueError(f"Invalid JSON on line {line_number}: {exc}") from exc

            if "id" not in obj:
                raise ValueError(f"Missing 'id' field at line {line_number}")

            # Use the entire JSON object as the data_input for richer executor context.
            # Retain per-line expected_output if present; a global config-level expected_output
            # (EvaluationConfig.expected_output) will override later in the runner.
            rows.append(
                DataModelRow(
                    id=str(obj["id"]),
                    data_input=obj,  # full original line object
                    expected_output=obj.get("expected_output"),
                )
            )

    return EvaluationDataSet(dataset={"name": dataset_name, "version": dataset_version}, rows=rows)
