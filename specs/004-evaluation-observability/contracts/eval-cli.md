# Contract: Evaluator CLI and Make Targets

**Feature**: `004-evaluation-observability` | Decisions: [research R5, R6](../research.md#r5-evaluator-location-cli-and-dependencies)

The evaluator is the `evals` package at the repository root. The API never imports it, and it
is not in the Docker image. It runs on the host with `uv run python -m evals <command>`.

## Commands

### `run`

```text
python -m evals run [--case ID]... [--category NAME]... [--trials N]
                    [--base-url http://localhost:8000] [--timeout 60]
                    [--health-timeout 120] [--compose-service api]
```

1. Loads and validates the golden set (it fails with exit 2 when the set is invalid).
2. Collects the run metadata: git, the API version from `/openapi.json`, the models via
   `docker compose exec -T api`, the KB points from `/readyz`, and the hashes.
3. For each trial 1..N: `docker compose restart api`, then waits for Docker health `healthy`;
   runs the standalone cases, then the sequences, **one request at a time**; and saves every raw
   record.
4. Scores the run (same code as `score`) and writes `report.md` and `report.json` into the run
   folder.
5. Prints the criteria summary and the run folder path.

Partial: any `--case` or `--category`, or `--trials` ≠ 3. Partial reports say so in the header
and cannot be published.

### `score RUN_DIR`

Recomputes `report.{md,json}` in `RUN_DIR` from the saved raw records, the current golden set
and the mock file. It makes no HTTP request, starts no process and calls no model. It stops with
exit 2 when the mock-file hash differs from the run's.

### `publish RUN_DIR --as baseline|final`

Scores, then copies the reports to `evals/reports/<name>.md` and `evals/reports/<name>.json`.
Refused (exit 2) when the run is partial, the run's git tree had uncommitted changes, or the
golden set is not frozen. A `final` report includes the comparison with
`evals/reports/baseline.json`.

### `validate`

Checks the golden set offline (the schema and loader rules in [golden-set.md](golden-set.md))
and that every `computed` needle can be computed for the current date. It prints the count of
cases per split and category.

## Exit status

| Code | Meaning |
|------|---------|
| 0 | Reports written and every acceptance criterion met |
| 1 | Reports written and at least one criterion not met (FR-025) |
| 2 | Usage, setup or validation error (no report, or report not published) |

## Make targets

| Target | Runs |
|--------|------|
| `make eval` | `uv run python -m evals run` plus `--case $(CASE)`, `--category $(CATEGORY)`, `--trials $(TRIALS)` when set |
| `make eval-score RUN=evals/runs/<id>` | `score` |
| `make eval-publish RUN=evals/runs/<id> AS=baseline` | `publish` |
| `make test` | unchanged: `uv run pytest`, offline. Includes `tests/evals/`; never runs a live evaluation |

## Files

| Path | Versioned | Content |
|------|-----------|---------|
| `evals/golden_set.yaml` | yes | the golden set |
| `evals/runs/<UTC-timestamp>-<sha7>/run.json` | no (git-ignored) | metadata and options |
| `evals/runs/<…>/trial-<n>/<case_id>.json` | no | raw request and response (contains answer text) |
| `evals/runs/<…>/report.{md,json}` | no | report of that run |
| `evals/reports/baseline.{md,json}`, `evals/reports/final.{md,json}` | yes | published reports (no answer text) |

## Requirements on the stack

Docker Compose with the stack already up (`docker compose up --build -d`), `.env` with real
keys, and the knowledge base ingested. The evaluator never reads or prints keys.
