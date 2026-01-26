# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Click-based experimentation CLI.

This module provides the command-line interface for running experiments,
uploading datasets, and downloading datasets.

Commands:
    * eval run              - Run an evaluation experiment locally or with Azure upload
    * eval evaluate         - Run evaluators on existing experiment results
    * eval upload-dataset   - Upload a dataset to Azure AI Foundry
    * eval download-dataset - Download a dataset from Azure AI Foundry
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Optional

import click

from experimentation_cli.config import get_app_config
from experimentation_cli.constants import (
    CLI_COMMAND_RUN,
    CLI_ROOT_COMMAND,
    DEFAULT_OUTPUT_DIR,
    EXPERIMENT_ID_KEY,
)
from experimentation_cli.runners import get_runner
from experimentation_cli.services.config_service import load_config
from experimentation_cli.services.data_manager import DataManager


# Root group (alias 'eval' based on design doc examples)
@click.group(name=CLI_ROOT_COMMAND)
@click.version_option(package_name="experimentation_cli", prog_name="experimentation-cli")
def eval_group() -> None:
    """Experimentation framework commands (stub implementation)."""


# ---------------------------------------------------------------------------
# `eval run` command
# ---------------------------------------------------------------------------
@eval_group.command(CLI_COMMAND_RUN)
@click.option(
    "--config",
    "config_file",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    required=True,
    help="Path to evaluation configuration file (YAML).",
)
def run_command(
    config_file: Path,
) -> None:
    """Run an evaluation (stub only).

    At this stage the command validates arguments and prints a JSON blob
    representing the intended run. Later this will orchestrate loading
    the dataset, dynamic evaluator discovery, and execution routing.
    """
    # Load configuration first (YAML is authoritative by default)
    eval_config = load_config(config_file)
    # Determine effective output path from YAML (falls back to default if missing)
    effective_output = getattr(eval_config, "output_path", DEFAULT_OUTPUT_DIR)
    effective_output.mkdir(parents=True, exist_ok=True)

    # Construct expected dataset path by convention
    ds_dir = Path("datasets") / eval_config.dataset.name / eval_config.dataset.version

    # Try to find existing JSONL file locally first
    if ds_dir.exists():
        jsonl_files = list(ds_dir.glob("*.jsonl"))
        if len(jsonl_files) == 1:
            dataset_path = jsonl_files[0]
        elif len(jsonl_files) > 1:
            # Multiple files - prefer data.jsonl by convention
            data_jsonl = ds_dir / "data.jsonl"
            if data_jsonl.exists():
                dataset_path = data_jsonl
                click.echo(
                    f"⚠ Warning: Multiple .jsonl files found in {ds_dir}. Using data.jsonl by convention."
                )
            else:
                raise click.ClickException(
                    f"Multiple .jsonl files found in {ds_dir} but no data.jsonl. "
                    "Please rename one file to data.jsonl or remove extras."
                )
        else:
            # Directory exists but no JSONL - default to data.jsonl and let DataManager download
            dataset_path = ds_dir / "data.jsonl"
    else:
        # Directory doesn't exist - use data.jsonl convention and let DataManager download from Foundry
        dataset_path = ds_dir / "data.jsonl"

    try:
        runner = get_runner(eval_config, config_path=config_file, dataset_path=dataset_path)
        ds = runner.run()

        exp_id = ds.metadata.get(EXPERIMENT_ID_KEY) or "exp_unknown"

        # Success
        click.echo(f"Experiment {exp_id} completed successfully")
        click.echo(f"  Rows processed: {len(ds.rows)}")
        click.echo(f"  Results: {effective_output}")
    except NotImplementedError as exc:
        raise click.ClickException(str(exc))


# ---------------------------------------------------------------------------
# `eval upload dataset` command
# ---------------------------------------------------------------------------


@eval_group.command("upload-dataset")
@click.option(
    "--name",
    required=True,
    help="Dataset name identifier.",
)
@click.option(
    "--version",
    required=True,
    help="Dataset version identifier.",
)
@click.option(
    "--data-file",
    "data_file",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    required=True,
    help="Path to dataset JSONL file.",
)
@click.option(
    "--artifacts-dir",
    "artifacts_dir",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    default=None,
    help="Optional path to directory containing artifact files.",
)
@click.option(
    "--description",
    default=None,
    help="Optional description for the dataset.",
)
@click.option(
    "--endpoint",
    default=None,
    help="Azure AI Project endpoint URL (overrides environment configuration).",
)
def upload_dataset_command(
    name: str,
    version: str,
    data_file: Path,
    artifacts_dir: Optional[Path],
    description: Optional[str],
    endpoint: Optional[str],
) -> None:
    """Upload a dataset to Azure AI Foundry.

    Reads a JSONL file and uploads it along with optional artifacts to the
    configured Azure AI Project workspace. Requires AZURE_AI_PROJECT_ENDPOINT
    to be set in environment or .env file, or provided via --endpoint flag.
    """
    try:
        # Load data from JSONL file
        data = []
        with data_file.open("r", encoding="utf-8") as f:
            for line_num, line in enumerate(f, start=1):
                line = line.strip()
                if not line:
                    continue
                try:
                    data.append(json.loads(line))
                except json.JSONDecodeError as e:
                    raise click.ClickException(
                        f"Invalid JSON on line {line_num} in {data_file}: {e}"
                    )

        if not data:
            raise click.ClickException(f"No data found in {data_file}")

        # Initialize DataManager
        app_config = get_app_config()

        endpoint_url = endpoint or app_config.azure_ai_project_endpoint
        if not endpoint_url:
            raise click.ClickException(
                "Azure AI Project endpoint not configured. "
                "Set AZURE_AI_PROJECT_ENDPOINT in .env file or use --endpoint flag."
            )

        dm = DataManager.from_endpoint(
            endpoint=endpoint_url,
            remote_base_path=app_config.azure_remote_base_path,
        )

        # Upload dataset
        dm.upload_dataset(
            name=name,
            version=version,
            data=data,
            artifacts_path=str(artifacts_dir) if artifacts_dir else None,
            description=description,
        )

        click.echo(f"Dataset {name}@{version} uploaded successfully")
        click.echo(f"  Records: {len(data)}")
        if artifacts_dir:
            click.echo(f"  Artifacts: {artifacts_dir}")

    except Exception as exc:
        raise click.ClickException(f"Upload failed: {exc}")


# ---------------------------------------------------------------------------
# `eval download-dataset` command
# ---------------------------------------------------------------------------
@eval_group.command("download-dataset")
@click.option(
    "--name",
    required=True,
    help="Dataset name identifier.",
)
@click.option(
    "--version",
    required=True,
    help="Dataset version identifier.",
)
@click.option(
    "--output-dir",
    "output_dir",
    type=click.Path(file_okay=False, path_type=Path),
    default=Path("datasets"),
    show_default=True,
    help="Base directory where dataset will be downloaded (creates <name>/<version>/ structure).",
)
@click.option(
    "--endpoint",
    default=None,
    help="Azure AI Project endpoint URL (overrides environment configuration).",
)
def download_dataset_command(
    name: str,
    version: str,
    output_dir: Path,
    endpoint: Optional[str],
) -> None:
    """Download a dataset from Azure AI Foundry.

    Downloads a dataset and organizes it into the local filesystem. All files
    except data.jsonl will be placed in an artifacts/ subdirectory.

    Creates directory structure: <output-dir>/<name>/<version>/
    """
    try:
        # Initialize DataManager
        app_config = get_app_config()

        endpoint_url = endpoint or app_config.azure_ai_project_endpoint
        if not endpoint_url:
            raise click.ClickException(
                "Azure AI Project endpoint not configured. "
                "Set AZURE_AI_PROJECT_ENDPOINT in .env file or use --endpoint flag."
            )

        dm = DataManager.from_endpoint(
            endpoint=endpoint_url,
            remote_base_path=app_config.azure_remote_base_path,
        )

        # Prepare target path
        dataset_dir = output_dir / name / version
        dataset_path = dataset_dir / "data.jsonl"

        # Check if dataset already exists
        if dataset_path.exists():
            if not click.confirm(
                f"Dataset {name}@{version} already exists at {dataset_dir}. Overwrite?"
            ):
                click.echo("Download cancelled.")
                return

        # Download dataset
        dm._download_dataset_from_foundry(name, version, dataset_path)

        # Count artifacts
        artifacts_dir = dataset_dir / "artifacts"
        artifact_count = 0
        if artifacts_dir.exists():
            artifact_count = sum(1 for _ in artifacts_dir.rglob("*") if _.is_file())

        click.echo(f"Dataset {name}@{version} downloaded successfully")
        click.echo(f"  Location: {dataset_dir}")
        if artifact_count > 0:
            click.echo(f"  Artifacts: {artifact_count}")

    except Exception as exc:
        raise click.ClickException(f"Download failed: {exc}")


# ---------------------------------------------------------------------------
# `eval evaluate` command - Run evaluators on existing experiment results
# ---------------------------------------------------------------------------
@eval_group.command("evaluate")
@click.option(
    "--config",
    "config_file",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    required=True,
    help="Path to evaluation configuration file (YAML) with evaluator definitions.",
)
@click.option(
    "--results-dir",
    "results_dir",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    required=True,
    help="Path to experiment results directory containing dataset.json.",
)
@click.option(
    "--output-dir",
    "output_dir",
    type=click.Path(path_type=Path),
    default=None,
    help="Output directory for evaluation results (defaults to results-dir).",
)
def evaluate_command(  # noqa: C901
    config_file: Path,
    results_dir: Path,
    output_dir: Optional[Path],
) -> None:
    r"""Run evaluators on existing experiment results.

    This command allows you to re-run evaluators on already-collected
    experiment data without re-executing the agent/endpoint. Useful for:
    - Testing new evaluators on existing data
    - Re-evaluating with different ground truth
    - Debugging evaluator logic

    Example:
        experimentation_cli evaluate \
            --config sample.yaml \
            --results-dir results/e2e-training-sample/0.0.0/exp_TH4NR7SV
    """
    try:
        from experimentation_cli.evaluators.factory import load_evaluators

        # Load config to get evaluator definitions
        config = load_config(config_file)

        # Check if evaluators are defined
        if not hasattr(config, 'evaluators') or not config.evaluators:
            raise click.ClickException("No evaluators defined in config file")

        # Load existing dataset.json
        dataset_json_path = results_dir / "dataset.json"
        if not dataset_json_path.exists():
            raise click.ClickException(
                f"dataset.json not found in {results_dir}. "
                "Ensure results-dir points to an experiment results directory."
            )

        with dataset_json_path.open("r", encoding="utf-8") as f:
            dataset_data = json.load(f)

        rows = dataset_data.get("rows", [])
        if not rows:
            raise click.ClickException("No rows found in dataset.json")

        # Load evaluators from config
        evaluators = load_evaluators(config.evaluators)
        click.echo(f"Loaded {len(evaluators)} evaluator(s)")

        # Determine output directory
        out_dir = output_dir if output_dir else results_dir
        out_dir.mkdir(parents=True, exist_ok=True)

        # Process each row
        click.echo(f"Processing {len(rows)} row(s) from {dataset_json_path}")

        for idx, row in enumerate(rows):
            row_id = row.get("id", idx)
            data_input = row.get("data_input", {})
            data_output = row.get("data_output", {})

            # Skip rows with errors or no output
            if row.get("error") or not data_output:
                click.echo(f"  Row {row_id}: Skipped (error or no output)")
                continue

            # Extract response (agent result)
            response = data_output.get("result", "")
            if not response:
                click.echo(f"  Row {row_id}: Skipped (no result field)")
                continue

            # Run each evaluator
            row_metrics = {}
            for evaluator in evaluators:
                try:
                    # Build kwargs for evaluator
                    eval_kwargs = {
                        "response": response,
                        "agent_result": response,
                        "ground_truth": data_input,  # Ground truth from dataset
                        "data_input": data_input,
                        "data_output": data_output,
                    }

                    # Call evaluator
                    metrics = evaluator(**eval_kwargs)

                    # Merge metrics
                    if isinstance(metrics, dict):
                        row_metrics.update(metrics)

                except Exception as e:
                    click.echo(f"  Row {row_id}: Evaluator error - {e}")
                    continue

            # Update row with evaluation metrics
            if row_metrics:
                row["evaluation_metrics"] = row_metrics
                click.echo(f"  Row {row_id}: Evaluated ({len(row_metrics)} metrics)")
            else:
                click.echo(f"  Row {row_id}: No metrics computed")

        # Update metadata
        dataset_data["metadata"]["evaluator_count"] = len(evaluators)
        dataset_data["metadata"]["evaluated_offline"] = True

        # Save updated dataset.json
        output_json_path = out_dir / "dataset_evaluated.json"
        with output_json_path.open("w", encoding="utf-8") as f:
            json.dump(dataset_data, f, indent=2, ensure_ascii=False)

        click.echo("\nEvaluation complete!")
        click.echo(f"  Output: {output_json_path}")
        click.echo(f"  Rows evaluated: {sum(1 for r in rows if 'evaluation_metrics' in r)}")

    except Exception as exc:
        raise click.ClickException(f"Evaluation failed: {exc}")


def main(argv: Optional[list[str]] = None) -> int:
    """Programmatic entrypoint for invocation/testing."""
    argv = argv if argv is not None else sys.argv[1:]
    try:
        eval_group.main(args=list(argv), prog_name=CLI_ROOT_COMMAND, standalone_mode=False)
        return 0
    except SystemExit as exc:  # Click uses sys.exit internally
        return int(exc.code)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
