# Contract: Evaluation Reports

**Feature**: `004-evaluation-observability` | Types: [data-model.md §5](../data-model.md#report)
| Decisions: [research R11](../research.md#r11-scoring-aggregation-and-reports)

Two files per scored run, written by the same pure function of (run folder, golden set, mock
file). Neither file contains answer text or matched values: only case ids, expectation types and
descriptions, pass or fail, fixed reason codes and numbers (FR-029).

## report.json (top-level keys, in order)

| Key | Content |
|-----|---------|
| `meta` | `git_commit`, `git_dirty`, `api_version`, `models` (`router`, `knowledge`, `customer_support`, `escalation`, `personality`), `embedding_model`, `reasoning_effort`, `kb_points`, `golden_set_version`, `golden_set_sha256`, `inputs_sha256`, `mock_sha256`, `started_at`, `ended_at`, `scored_at`, `trials`, `partial`, `filters`, `percentile_method: "nearest-rank"`, `concurrency: 1`, `label` (`run` \| `baseline` \| `final`) |
| `criteria` | `[{name: "zero_critical_errors", met, value: [per-trial counts], threshold: 0}, {name: "dev_pass_rate", met, value, threshold: 0.90}]`, `all_met` |
| `pass_rates` | `overall`, `dev`, `heldout`, `by_category` (dev and held-out separately): each `{passed, total, rate}` |
| `critical_errors` | `[{case_id, split, trial, kind, count}]` and `by_kind` |
| `failures_by_type` | per group (routing, tools, handoff, guardrails, answer content, citations, language, error): `[{case_id, split, trial, type, description, reason}]` |
| `stability` | `[{case_id, split, passes, trials}]` |
| `latency` | `by_route: [{route, n, p50_ms, p95_ms}]`, `first_after_restart: {n, p50_ms, p95_ms, by_route}`, `errors: n` |
| `tokens` | `by_route: [{route, n, input_mean, input_p95, output_mean, output_p95}]`, `totals: {input, output}` |
| `search_cap` | `max_kb_searches_executed_per_task`, `tasks_over_cap` (SC-008) |
| `corrections` | copied from the golden set |
| `comparison` | final only: `{comparable, reasons, baseline: {...}, final: {...}}` for the criteria, pass rates and latency |
| `case_trials` | every `CaseTrialResult`, dev and held-out |

## report.md (sections, in order)

1. **Header**: label, date and time, commit (+ "uncommitted changes" when dirty), API version,
   models per agent, embedding model, KB points, golden set version, trials, "partial run" when
   partial, "requests sent one at a time", "percentiles: nearest rank".
2. **Acceptance criteria**: a table with criterion, value, threshold and met / not met.
3. **Pass rates**: overall, dev, held-out; per category, for dev, then held-out aggregates.
4. **Critical errors**: dev listed by case, trial and kind; held-out as counts by kind only.
5. **Failed expectations by type**: dev listed (case, trial, expectation description, reason);
   held-out as counts per type only (FR-030).
6. **Stability (dev)**: case → passes out of trials, failing cases first.
7. **Latency**: per route n, p50 and p95; the first request after restart in its own table.
8. **Tokens**: per route (input and output, mean and p95); totals. No prices.
9. **Knowledge-base search cap**: max executed per task, tasks over the cap.
10. **Corrections since freeze**.
11. **Comparison with baseline** (final only): side by side, with "not comparable" and its
    reasons when the models, inputs hash or KB size differ.

Every failure appears (FR-029). Nothing is truncated or sampled.
