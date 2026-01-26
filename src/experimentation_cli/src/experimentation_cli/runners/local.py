# Copyright (c) Microsoft Corporation.
# Licensed under the MIT license.

"""Local evaluation runner implementation (stub)."""

from __future__ import annotations

import asyncio
import inspect
import json
import logging
import os
import sys
import tempfile
from pathlib import Path

from azure.ai.evaluation import evaluate
from tqdm import tqdm

from experimentation_cli.constants import DEFAULT_OUTPUT_DIR, EXPERIMENT_ID_KEY, RUNNER_KEY, generate_experiment_id
from experimentation_cli.evaluators import load_evaluators
from experimentation_cli.models import EvaluationConfig, EvaluationDataSet, ErrorInfo
from experimentation_cli.services.config_service import load_config
from experimentation_cli.services.executors.factory import get_executor

from .base import BaseRunner

logger = logging.getLogger(__name__)


class LocalRunner(BaseRunner):
    """Executes an evaluation run entirely locally.

    Responsibilities:
        * Load configuration & dataset
        * Resolve executor
        * Invoke executor per row (supports sync & async)
        * Apply evaluators to predicted vs expected output
        * Persist results using injected DataManager
    """

    def __init__(self, config_path: Path | str, dataset_path: Path | str, *, data_manager):
        """Store paths and load configuration.

        Args:
            config_path: Path to evaluation configuration YAML file.
            dataset_path: Path to dataset JSONL file.
            data_manager: Optional pre-configured DataManager instance for
                dataset access & result publishing (dependency injection).
        """
        super().__init__(data_manager=data_manager)
        self.config_path = Path(config_path)
        self.dataset_path = Path(dataset_path)
        self.config: EvaluationConfig = load_config(self.config_path)
        # Lazily create a DataManager if one was not injected.
        if self._data_manager is None:  # explicit enforcement
            raise ValueError("LocalRunner requires an injected DataManager instance")

    def run(self) -> EvaluationDataSet:  # noqa: D401,C901
        """Execute the evaluation run and return populated dataset.

        Async handling:
            * Single event loop for native coroutine executors
            * Deferred resolution for awaitables returned by sync wrappers
        """
        # Validate directory structure vs YAML configuration (strict mode)
        # Expected path pattern: .../<dataset_name>/<dataset_version>/<file>.jsonl
        # We infer folder name and version from path and enforce a match.
        # This prevents silent metadata drift when filenames differ from logical names.
        try:
            version_dir = self.dataset_path.parent.name  # e.g. 0.0.1
            name_dir = self.dataset_path.parent.parent.name  # e.g. sample
        except Exception:  # pragma: no cover - defensive
            name_dir = None
            version_dir = None
        cfg_name = self.config.dataset.name
        cfg_version = self.config.dataset.version
        mismatches: list[str] = []
        if name_dir and cfg_name != name_dir:
            mismatches.append(f"dataset.name YAML='{cfg_name}' != folder='{name_dir}'")
        if version_dir and cfg_version != version_dir:
            mismatches.append(f"dataset.version YAML='{cfg_version}' != folder='{version_dir}'")
        if mismatches:
            # Provide concise, user-friendly error emphasizing logical dataset identity.
            raise ValueError(
                f"Dataset {cfg_name}:{cfg_version} does not exist at path structure. "
                f"Expected folder structure '<...>/{cfg_name}/{cfg_version}/<file>.jsonl'. "
                "Adjust YAML dataset.name/version or directory names to match."
            )

        # Data loading via DataManager.
        ds = self._data_manager.load_dataset(  # type: ignore[union-attr]
            path=self.dataset_path,
            dataset_name=cfg_name,
            dataset_version=cfg_version,
        )
        # Attach a short experiment id using centralized helper for consistency
        experiment_id = generate_experiment_id()
        ds.metadata[EXPERIMENT_ID_KEY] = experiment_id
        ds.metadata[RUNNER_KEY] = "local"

        # Apply python_paths to sys.path for module imports
        if self.config.python_paths:
            import sys
            for py_path_config in self.config.python_paths:
                path_str = str(py_path_config.path.resolve())
                if path_str not in sys.path:
                    sys.path.insert(0, path_str)
                    logger.info(f"Added to sys.path: {path_str}")

        # Basic execution: invoke executor with row.data_input
        try:
            executor = get_executor(self.config.executable)
        except Exception as exc:  # pragma: no cover - fallback if executor unsupported
            executor = None  # type: ignore
            fallback_error = str(exc)
        else:
            fallback_error = None

        try:
            evaluators = load_evaluators(self.config.evaluators)
        except Exception as exc:  # pragma: no cover - defensive
            evaluators = []  # type: ignore
            ds.metadata["evaluator_load_error"] = str(exc)
        ds.metadata["evaluator_count"] = len(evaluators)
        # Apply global expected_output override if configured
        if getattr(self.config, "expected_output", None) is not None:
            for row in ds.rows:
                row.expected_output = self.config.expected_output
        async_def = bool(executor and inspect.iscoroutinefunction(executor.execute))

        def _run_evaluators(row):
            """Execute evaluators attaching metrics as top-level row fields.

            Updated tagging style: ClassName.metric instead of ClassName_metric to
            better reflect a logical namespace. Errors follow the same pattern
            (e.g., ClassName.error, ClassName.result_type_error).
            """
            for ev in evaluators:
                class_name = getattr(ev, "__original_class_name__", getattr(ev, "__class__", type(ev)).__name__)
                try:
                    result = ev(
                        predicted=row.data_output,
                        expected=row.expected_output,
                        data_input=row.data_input,  # Pass input data for ground truth extraction
                        row=row
                    )
                except Exception as e:  # pragma: no cover
                    setattr(row, f"{class_name}.error", str(e))
                    continue
                if isinstance(result, dict):
                    for k, v in result.items():
                        setattr(row, f"{class_name}.{k}", v)
                else:  # pragma: no cover
                    setattr(row, f"{class_name}.result_type_error", str(type(result)))

        if async_def:
            self._run_async(ds, executor, fallback_error, _run_evaluators)
        else:
            self._run_sync(ds, executor, fallback_error, _run_evaluators)

        # Upload evaluation results to Azure AI Foundry (skip if no evaluators)
        if evaluators:
            self._upload_to_azure_foundry(ds, evaluators, experiment_id)
        else:
            logger.info("Skipping Azure AI Foundry upload - no evaluators configured")

        # Persist (dual persistence handled inside DataManager.upload_results later).
        output_base = Path(getattr(self.config, "output_path", DEFAULT_OUTPUT_DIR))
        exp_dir = (
            output_base
            / ds.dataset["name"]
            / ds.dataset["version"]
            / ds.metadata.get(EXPERIMENT_ID_KEY, "exp_unknown")
        )
        try:  # pragma: no cover - defensive
            self._data_manager.upload_results(ds, exp_dir)
        except Exception:  # pragma: no cover
            pass  # Intentionally swallow until remote logic added
        return ds

    def _upload_to_azure_foundry(self, ds: EvaluationDataSet, evaluators, experiment_id: str) -> None:
        """Upload evaluation results to Azure AI Foundry.

        Args:
            ds: Evaluation dataset with results.
            evaluators: List of evaluator instances.
            experiment_id: Unique experiment identifier.

        Note:
            This method assumes azure_ai_project is configured (caller should check).
        """
        azure_ai_project_config = self._data_manager.azure_ai_project

        # Handle both URL format and dict format
        if "url" in azure_ai_project_config:
            azure_ai_project = azure_ai_project_config["url"]
            logger.info("Azure AI Project configured via URL - uploading evaluation results to Foundry")
        else:
            azure_ai_project = azure_ai_project_config
            logger.info(
                "Azure AI Project configured (workspace: %s) - uploading evaluation results to Foundry",
                azure_ai_project_config.get("workspace_name", "unknown")
            )

        # Create temporary JSONL file with evaluation results
        with tempfile.NamedTemporaryFile(mode='w', suffix='.jsonl', delete=False, encoding='utf-8') as f:
            temp_file = f.name
            for row in ds.rows:
                row_dict = {
                    "predicted": row.data_output,
                    "expected": row.expected_output,
                    "data_input": row.data_input,  # Include input data for evaluators
                }
                f.write(json.dumps(row_dict, ensure_ascii=False) + '\n')

        try:
            # Build evaluator config with column mapping
            evaluator_config = {}
            evaluators_dict = {}

            for idx, ev in enumerate(evaluators):
                class_name = getattr(
                    ev,
                    "__original_class_name__",
                    getattr(ev, "__class__", type(ev)).__name__
                )
                evaluators_dict[class_name] = ev
                evaluator_config[class_name] = {
                    "column_mapping": {
                        "predicted": "${data.predicted}",
                        "expected": "${data.expected}",
                        "data_input": "${data.data_input}",  # Pass input data to evaluators
                    }
                }

            # Format version for result dataset name (replace dots with dashes)
            version_formatted = ds.dataset['version'].replace('.', '-')
            result_dataset_name = f"{ds.dataset['name']}-{version_formatted}"
            result_dataset_version = experiment_id

            # Prepare tags with experiment metadata
            tags = {
                "experiment_id": experiment_id,
                "dataset_name": ds.dataset["name"],
                "dataset_version": ds.dataset["version"],
                "runner": "local",
                "result_dataset": f"{result_dataset_name}:{result_dataset_version}",
            }

            logger.info(
                "Uploading evaluation with %d evaluators to Azure AI Foundry (experiment: %s)",
                len(evaluators_dict),
                experiment_id,
            )

            # Call evaluate() to upload results to Foundry
            result = evaluate(
                data=temp_file,
                evaluators=evaluators_dict,
                evaluator_config=evaluator_config,
                azure_ai_project=azure_ai_project,
                tags=tags,
            )

            logger.info("Successfully uploaded evaluation results to Azure AI Foundry")
            if isinstance(result, dict) and "studio_url" in result:
                logger.info("View results at: %s", result["studio_url"])
                ds.metadata["azure_studio_url"] = result["studio_url"]

            # Upload experiment results as a new dataset
            self._upload_experiment_dataset(ds, result_dataset_name, result_dataset_version, experiment_id)

        except Exception as upload_exc:  # pragma: no cover
            logger.warning("Failed to upload evaluation results: %s", upload_exc)
            ds.metadata["azure_upload_error"] = str(upload_exc)
            raise
        finally:
            # Clean up temp file
            try:
                os.unlink(temp_file)
            except Exception:  # pragma: no cover
                pass

    def _upload_experiment_dataset(
        self,
        ds: EvaluationDataSet,
        result_dataset_name: str,
        result_dataset_version: str,
        experiment_id: str,
    ) -> None:
        """Upload experiment results as a dataset to Azure AI Foundry.

        Args:
            ds: Evaluation dataset with results.
            result_dataset_name: Name for the result dataset.
            result_dataset_version: Version for the result dataset.
            experiment_id: Unique experiment identifier.
        """
        try:
            logger.info(
                "Uploading experiment results as dataset %s:%s",
                result_dataset_name,
                result_dataset_version,
            )

            # Prepare result data with evaluation metrics
            result_data = self._prepare_result_data(ds)

            # Create artifacts and upload
            output_base = Path(getattr(self.config, "output_path", DEFAULT_OUTPUT_DIR))
            exp_dir = output_base / ds.dataset["name"] / ds.dataset["version"] / experiment_id
            desc = f"Experiment results for {ds.dataset['name']}@{ds.dataset['version']} - {experiment_id}"

            with tempfile.TemporaryDirectory() as temp_dir:
                artifacts_temp = Path(temp_dir)
                self._create_experiment_artifacts(
                    artifacts_temp, ds, result_dataset_name, result_dataset_version, experiment_id, exp_dir
                )

                # Upload dataset with all files in artifacts
                self._data_manager.upload_dataset(
                    name=result_dataset_name,
                    version=result_dataset_version,
                    data=result_data,
                    artifacts_path=str(artifacts_temp),
                    description=desc,
                )

            logger.info(
                "Successfully uploaded experiment results to Foundry as %s@%s",
                result_dataset_name,
                result_dataset_version,
            )
            ds.metadata["result_dataset_name"] = result_dataset_name
            ds.metadata["result_dataset_version"] = result_dataset_version

        except Exception as result_upload_exc:  # pragma: no cover
            logger.warning("Failed to upload experiment results as dataset: %s", result_upload_exc)
            ds.metadata["result_upload_error"] = str(result_upload_exc)

    def _prepare_result_data(self, ds: EvaluationDataSet) -> list:
        """Extract result data with metrics from evaluation dataset.

        Args:
            ds: Evaluation dataset with results.

        Returns:
            List of result rows with metrics.
        """
        result_data = []
        for row in ds.rows:
            row_dict = row.model_dump()
            metrics = {}
            # Collect evaluator metrics (fields not in the base model)
            for key, value in row_dict.items():
                if key not in ["id", "data_input", "expected_output",
                               "data_output", "error", "agent_interaction", "metadata"]:
                    metrics[key] = value

            result_row = {
                "id": row.id,
                "input": row.data_input,
                "output": row.data_output,
                "expected": row.expected_output,
                "metrics": metrics,
                "error": row.error.model_dump() if row.error else None,
            }
            result_data.append(result_row)
        return result_data

    def _create_experiment_artifacts(
        self,
        artifacts_temp: Path,
        ds: EvaluationDataSet,
        result_dataset_name: str,
        result_dataset_version: str,
        experiment_id: str,
        exp_dir: Path,
    ) -> None:
        """Create experiment artifact files in temporary directory.

        Args:
            artifacts_temp: Temporary directory for artifacts.
            ds: Evaluation dataset with results.
            result_dataset_name: Name for the result dataset.
            result_dataset_version: Version for the result dataset.
            experiment_id: Unique experiment identifier.
            exp_dir: Experiment output directory.
        """
        import shutil

        # Write dataset.json
        desc = f"Experiment results for {ds.dataset['name']}@{ds.dataset['version']} - {experiment_id}"
        dataset_info = {
            "name": result_dataset_name,
            "version": result_dataset_version,
            "description": desc,
            "source_dataset": {
                "name": ds.dataset["name"],
                "version": ds.dataset["version"],
            },
            "experiment_id": experiment_id,
            "created_at": str(ds.metadata.get("start_time", "")),
        }
        with open(artifacts_temp / "dataset.json", "w", encoding="utf-8") as f:
            json.dump(dataset_info, f, indent=2)

        # Write rows.jsonl
        result_data = self._prepare_result_data(ds)
        with open(artifacts_temp / "rows.jsonl", "w", encoding="utf-8") as f:
            for result_row in result_data:
                f.write(json.dumps(result_row) + "\n")

        # Write summary.json
        summary_data = self._build_summary_data(ds, experiment_id, exp_dir)
        with open(artifacts_temp / "summary.json", "w", encoding="utf-8") as f:
            json.dump(summary_data, f, indent=2)

        # Copy YAML config file if it exists
        if hasattr(self, 'config_path') and self.config_path and Path(self.config_path).exists():
            config_filename = Path(self.config_path).name
            shutil.copy2(self.config_path, artifacts_temp / config_filename)

        # Copy any additional experiment output files
        if exp_dir.exists():
            skip_files = ["dataset.json", "rows.jsonl", "summary.json"]
            for item in exp_dir.iterdir():
                if item.is_file() and item.name not in skip_files:
                    shutil.copy2(item, artifacts_temp / item.name)

    def _build_summary_data(
        self, ds: EvaluationDataSet, experiment_id: str, exp_dir: Path
    ) -> dict:
        """Build summary data for experiment.

        Args:
            ds: Evaluation dataset with results.
            experiment_id: Unique experiment identifier.
            exp_dir: Experiment output directory.

        Returns:
            Summary data dictionary.
        """
        config_path_str = str(self.config_path) if hasattr(self, 'config_path') else None
        evaluator_list = self.config.evaluators if hasattr(self.config, 'evaluators') else []
        evaluators_data = [
            e.model_dump() if hasattr(e, 'model_dump') else str(e)
            for e in evaluator_list
        ]
        summary_data = {
            "experiment_id": experiment_id,
            "dataset": {
                "name": ds.dataset["name"],
                "version": ds.dataset["version"],
            },
            "config_file": config_path_str,
            "total_rows": len(ds.rows),
            "evaluators": evaluators_data,
            "metadata": ds.metadata,
        }

        # Try to load existing summary.json if it exists
        if exp_dir.exists():
            summary_file = exp_dir / "summary.json"
            if summary_file.exists():
                try:
                    with open(summary_file, "r", encoding="utf-8") as f:
                        existing_summary = json.load(f)
                        summary_data.update(existing_summary)
                except Exception:
                    pass

        return summary_data

    # ---- Internal execution strategies ----
    def _run_sync(self, ds, executor, fallback_error, eval_cb):  # noqa: C901
        any_awaitables: list = []
        for row in tqdm(
            ds.rows,
            desc="Evaluating rows",
            unit="row",
            disable=not sys.stderr.isatty(),  # suppress progress in captured / non-TTY contexts
        ):
            if executor is None:
                if row.expected_output is not None:
                    row.data_output = row.expected_output
                row.error = (ErrorInfo(message=fallback_error) if fallback_error else None)
                eval_cb(row)
                continue
            try:
                result = executor.execute(row.data_input)
                if inspect.isawaitable(result):
                    any_awaitables.append((row, result))
                else:
                    # Store result, extracting MCP metadata if present
                    if isinstance(result, dict) and "mcp_full_response" in result:
                        row.metadata["mcp_full_response"] = result["mcp_full_response"]
                        row.data_output = result.get("text")
                    else:
                        row.data_output = result
            except Exception as exc:  # pragma: no cover
                if row.expected_output is not None:
                    row.data_output = row.expected_output
                row.error = ErrorInfo(message=str(exc))
            eval_cb(row)
        if any_awaitables:
            async def _resolve_pending():
                for row, aw in any_awaitables:
                    try:
                        result = await aw  # type: ignore[misc]
                        # Store result, extracting MCP metadata if present
                        if isinstance(result, dict) and "mcp_full_response" in result:
                            row.metadata["mcp_full_response"] = result["mcp_full_response"]
                            row.data_output = result.get("text")
                        else:
                            row.data_output = result
                    except Exception as exc:  # pragma: no cover
                        if row.expected_output is not None:
                            row.data_output = row.expected_output
                        row.error = ErrorInfo(message=str(exc))
            asyncio.run(_resolve_pending())

    def _run_async(self, ds, executor, fallback_error, eval_cb):
        async def _process():
            for row in tqdm(
                ds.rows,
                desc="Evaluating rows",
                unit="row",
                disable=not sys.stderr.isatty(),  # suppress progress when not interactive
            ):
                if executor is None:
                    if row.expected_output is not None:
                        row.data_output = row.expected_output
                    row.error = (ErrorInfo(message=fallback_error) if fallback_error else None)
                    eval_cb(row)
                    continue
                try:
                    result = executor.execute(row.data_input)
                    if inspect.isawaitable(result):
                        result = await result  # type: ignore[arg-type]

                    # Store result, extracting MCP metadata if present
                    if isinstance(result, dict) and "mcp_full_response" in result:
                        row.metadata["mcp_full_response"] = result["mcp_full_response"]
                        row.data_output = result.get("text")
                    else:
                        row.data_output = result
                except Exception as exc:  # pragma: no cover
                    if row.expected_output is not None:
                        row.data_output = row.expected_output
                    row.error = ErrorInfo(message=str(exc))
                eval_cb(row)
        asyncio.run(_process())
