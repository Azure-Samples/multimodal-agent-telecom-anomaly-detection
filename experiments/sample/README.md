# Sample Classification Experiment

This example shows how to run a minimal local evaluation using the experimentation CLI.
It uses:

- Dataset: `datasets/sample_classification.jsonl`
- Config: `experiments/sample_classification.yaml`
- Execution module: `experiments/sample_exec.py` (callable: `classify`)

## Prerequisites

1. Python 3.10 virtual environment activated.
1. Project dependencies installed (from repo root):

```powershell
pip install -e .
pip install -r requirements-dev.txt
```

## Files Overview

| File | Purpose |
|------|---------|
| `datasets/sample_classification.jsonl` | Two-row toy dataset with `id`, `input.text`, and `expected_output.label` |
| `experiments/sample_classification.yaml` | Evaluation configuration referencing the dataset and module executor |
| `experiments/sample_exec.py` | Simple keyword-based classifier returning a label dict |

## Run The Sample

From the repository root:

```powershell
python -m experimentation_cli eval run datasets/sample_classification.jsonl --config experiments/sample_classification.yaml --output results/sample_run
```

Or (if you have an entry point script / console script installed) simply:

```powershell
experimentation-cli eval run datasets/sample_classification.jsonl --config experiments/sample_classification.yaml --output results/sample_run
```

Expected JSON output (fields abbreviated):

```json
{
  "action": "run",
  "mode": "local",
  "dataset_rows": 2,
  "dataset": { "name": "sample_classification", "version": "0.0.1" },
  "status": "ok"
}
```

## Inspect / Extend

- Modify `experiments/sample_exec.py` to change classification logic.
- Add more rows to `datasets/sample_classification.jsonl` to test scaling.
- Replace the evaluator block in the YAML with real evaluators once implemented.

## Troubleshooting

| Issue | Cause | Fix |
|-------|-------|-----|
| ImportError for `experiments.sample_exec` | Module path not on `PYTHONPATH` | Ensure running from repo root so relative import works |
| 0 dataset rows | Wrong dataset path passed | Verify file path & contents |
| Output missing | CLI error before run | Re-run with `-ra` pytest or add `--verbose` (future) |

## Next Steps

- Implement real evaluators to compute accuracy vs expected labels.
- Add metrics aggregation and persistence to `results/`.
- Experiment with additional executor types (HTTP, script, etc.).
