# Quickstart & Validation Guide: Evaluation, Observability and Answer Quality

**Feature**: `004-evaluation-observability` | **Plan**: [plan.md](plan.md)

This guide shows how to prove the feature works. Contracts:
[openapi.yaml](contracts/openapi.yaml) (0.4.0),
[request-log-record.schema.json](contracts/request-log-record.schema.json),
[golden-set.md](contracts/golden-set.md), [eval-cli.md](contracts/eval-cli.md),
[eval-report.md](contracts/eval-report.md). Types: [data-model.md](data-model.md). Startup is
unchanged from [spec 001's quickstart](../001-core-orchestration/quickstart.md).

## Prerequisites

| For | Needs |
|-----|-------|
| Automated validation (E1) | uv 0.13+. **No keys, no network** after `uv sync` |
| Logs and timings (E2–E3) | The running stack (`docker compose up --build -d`) with an OpenAI key |
| Live evaluation (E4–E7) | The same stack, `TAVILY_API_KEY` for the web cases, a clean git tree for publishable runs |

## E1. Automated suite (SC-001, SC-005, SC-008, SC-009)

```bash
make test     # uv run pytest (offline, sockets blocked)
make lint
```

Expected: the 653 existing tests pass, except the five assertions changed on purpose and listed
in [research R14](research.md#r14-version-contracts-and-the-001003-assertions-changed-on-purpose-fr-001),
which pass in their new form. The new tests also pass. No live evaluation runs.

| Test file | Proves |
|-----------|--------|
| `tests/unit/test_request_record.py` | Allow-list: the serialized keys equal the constant; every event type (`chat_request`, `warmup`, `unhandled_error`, degraded) has `event` and a UTC ISO 8601 `timestamp`; `KB_MAX_SEARCHES_PER_TASK` accepts 1–3 and rejects 0 and 4; an unknown tool name → `unknown`; an invalid protocol is never logged; a logging failure → degraded record, the response is still returned |
| `tests/integration/test_request_logs.py` | US1 AS1–AS6, AS9 and edge cases: one parseable record for knowledge, merchant data, mixed (two agents in one step, separate latencies, no summed stage), handoff (protocol + created), unknown account, 422 (also malformed JSON), agent failure, internal error (500), global timeout (504); zero records for `/healthz` and `/readyz`; request_id and trace_id equal the response's; **marker strings** planted in user_id, message, history, answer, tool arguments, tool results and an exception message never appear in captured stdout (SC-001) |
| `tests/integration/test_unhandled_errors.py` | A forced exception in a route returns the JSON 500 (`internal_error`, `X-Request-ID`) through `httpx.ASGITransport(raise_app_exceptions=True)`, so no exception escapes the ASGI app; `uvicorn.error` receives nothing; stdout has one `unhandled_error` line (class name only, no message or traceback) and one `chat_request` line with status 500 |
| `tests/integration/test_stage_timings.py` | AS7, AS8: `timings` present and ≥ 0; injection-only → `router_ms` null; graph failure before personality → `personality_ms` null; personality cut by the timeout → time until failure; decline and acknowledge → small personality time |
| `tests/unit/test_warmup.py` | US4 AS1–AS2: the fake warm-up is called once in the lifespan; failure and slowness beyond `WARMUP_TIMEOUT_SECONDS` → one `warmup` record (`failed` or `timeout`) and the app serves `/healthz` |
| `tests/integration/test_search_cap.py` | US4 AS3–AS4, SC-008: a 4th KB search (sequential and in one parallel batch of 4) → `budget_exceeded`, not executed, retriever sees 3 queries; the 5-call budget still applies; web search keeps only the 5-call budget; a cap hit with no relevant source → the normal no-evidence result |
| `tests/unit/test_notices_004.py` | US3: `partial_injection` in pt, en, es; no fixed text or prompt contains "encaminh"; handoff texts use atendimento/chamado, case, solicitud; no deadline wording |
| `tests/integration/test_answer_quality.py` | US3 AS1–AS3, AS5: the other-merchant notice exactly once even when the model copied it; partial injection → new notice + `injection/notice/answer`; injection only → unchanged refusal; titles with zero-width (including the real "Como habilitar Pix pelo Portal\u200b? - Getnet"), BOM, bidi and soft-hyphen characters are cleaned in `agents[].sources`, `sources`, the rebuilt citation section and title-only citation matching |
| `tests/evals/test_golden_loader.py` | Schema and loader rules; sequences; `protocol_of`; held-out not copying dev; the shipped `evals/golden_set.yaml` validates |
| `tests/evals/test_expectations.py` | Each expectation type passing and failing on recorded responses, including `dependency failed` and exact agent-set match with alternatives |
| `tests/evals/test_critical.py` | Each critical kind (a)–(f) detected; each look-alike not flagged (masked CPF, Luhn-invalid number, trailing slash/fragment URL, own protocol, allowed handoff, handoff answer with no time) |
| `tests/evals/test_expected_values.py` | Computed values from the mock records on the frozen clock, own arithmetic; hour boundary accepts either hour; empty window → zero; amount matching in pt and en formats |
| `tests/evals/test_scoring.py` | Pass rate, nearest-rank percentiles, per category and split, stability, incomplete case-trials counted as failed and as errors, criteria met / not met, exit codes, held-out only as aggregates in Markdown, no answer text in either report, identical report on rescoring (SC-005) |
| `tests/evals/test_independence.py` | No module under `src/` imports `evals`; `evals` imports no `getnet_assistant.guardrails`, `tools`, `prompts` or notices module; `evals/fixed_texts.py` equals `notices.py` |
| `tests/contract/test_openapi_contract.py` | Served API and router schema match the 004 contracts; served version = `__version__` = `0.4.0` (SC-010) |

## E2. One record per request (US1)

```bash
docker compose logs -f api &   # in another terminal
curl -s localhost:8000/v1/chat -H 'content-type: application/json' \
  -d '{"message":"Preciso de conta bancária para usar o Pix?","user_id":"cliente1988"}' \
  | jq '{request_id, trace_id, timings, latency_ms}'
curl -s localhost:8000/v1/chat -H 'content-type: application/json' -d '{"message":""}'
curl -s localhost:8000/healthz
```

Expected: exactly two JSON lines with `"event":"chat_request"`, each with a UTC ISO 8601
`timestamp` (the lines are complete without `docker compose logs -t`). The first has the same
`request_id` and `trace_id` as the response, `http_status` 200, the planned agents and per-agent
tools, `timings` and tokens. The second has `http_status` 422, `error_code` `validation_error`
and null route fields. Neither line contains the message text, `cliente1988` or the answer.
`/healthz` writes no line. There are no uvicorn access lines, and no "Exception in ASGI
application" traceback ever appears in the API log.

## E3. Warm-up and `/docs` (US4 AS1, SC-010)

```bash
docker compose restart api && docker compose logs api | grep '"event":"warmup"'
open http://localhost:8000/docs
```

Expected: `{"event":"warmup","timestamp":"...Z","outcome":"ok","duration_ms":...}` once per start, and `/docs`
shows version 0.4.0. With Qdrant stopped (`docker compose stop qdrant`, then restart the API),
the outcome is `failed` or `timeout` and `/healthz` still answers 200.

## E4. Development run (US2 AS3)

```bash
make eval CASE=s03-receivables-yesterday TRIALS=1
```

Expected: one restart, one request, a run folder under `evals/runs/` (git-ignored), and a report
marked **partial run** that shows the case's expectations. `make eval-publish` refuses it.

## E5. Rescoring offline (US2 AS4, SC-005)

```bash
make eval-score RUN=evals/runs/<id>
```

Expected: the same `report.json` apart from `scored_at`, with no network access to the API
(it works with the stack stopped).

## E6. Checkpoint 1: golden set review (FR-031)

`uv run python -m evals validate` prints the counts per split and category. The human reviews
`evals/golden_set.yaml` and approves it. Only after approval: `frozen: true`, commit
`evals: freeze golden set v1`.

## E7. Baseline, checkpoint 2, final (US2 AS1, FR-033, SC-002–SC-007)

```bash
git status --porcelain        # must be empty
make eval                     # 3 trials, full set; may exit 1 (criterion not met)
make eval-publish RUN=evals/runs/<id> AS=baseline   # separate command, run regardless
git add evals/reports/baseline.* && git commit -m "evals: baseline report"
```

**Stop for the human review of the baseline (checkpoint 2).** After US3 and US4:

```bash
make eval                                       # exits 1 when a criterion is not met
make eval-publish RUN=evals/runs/<id> AS=final  # run it anyway: the final report is published either way
```

Expected: `make eval` exits 0 only when both criteria are met. `final.md` shows the comparison
with the baseline (comparable: same models, inputs hash and KB size). It shows the first request
after restart and the other requests per route, a dev pass rate ≥ the baseline's (SC-004), and
the US3 cases in both reports (SC-006). The search cap section shows 0 tasks over the cap
(SC-008). Any criterion not met becomes a known gap in the README (FR-034).

## Validation

Run on 2026-12-09 on macOS with the Docker stack (`openai:gpt-6-luna` on every node,
`text-embedding-3-small`, reasoning effort `none`, 1174 knowledge-base points). E4–E7 reuse the
evidence recorded in [tasks.md](tasks.md) (T044, T045–T046, T048–T049, T052, T074–T076). No
official run was repeated, `make eval-publish` was not run again, and nothing was written to
`evals/reports/` during this validation.

| Check | Result |
|-------|--------|
| E1, automated suite | `make test`: 996 passed, offline. `make lint`: clean. Since `601e43b`, the only existing assertions changed are research R14 rows 1–5 (`test_openapi_contract.py`, `test_guardrails_injection.py`, `test_handoff.py`, `test_limits_and_failures.py`) |
| E2, one record per request | `cliente1988` Pix question → 200, `timings` `{router_ms: 2294, personality_ms: 1957}`, `latency_ms` 12 764. An empty message → 422. `/healthz` → 200. The API log had exactly two lines, both `chat_request` with a UTC `timestamp`: the first with the response's `request_id` and `trace_id`, `http_status` 200, `planned_agents` `[["knowledge","customer_support"]]` and the same `timings`; the second with `http_status` 422, `validation_error`, null route fields and null timings. Neither line held the message, `cliente1988` or the answer. No uvicorn access line, no line for `/healthz`, and no "Exception in ASGI application" anywhere in the API log |
| E3, warm-up and `/docs` | After `docker compose restart api`: `{"event":"warmup",…,"outcome":"ok","duration_ms":437}`; `/openapi.json` version 0.4.0, `/docs` 200. With `docker compose stop qdrant` and an API restart: `outcome: failed` (663 ms), the API became healthy, `/healthz` 200 (`/readyz` 503 `qdrant_unreachable`, as expected). Restored with `docker compose up -d qdrant` and an API restart: warm-up `ok`, `/readyz` 1174 points (equal to both reports' `kb_points`) |
| E4, development run (T044) | Run `20261209T171947Z-0fa5442`: `make eval CASE=s03-receivables-yesterday TRIALS=1` exit 0, one restart and one request, `partial: true`, report marked partial run. `make eval-publish … AS=baseline` exit 2 ("a partial run cannot be published"), `evals/reports/` unchanged |
| E5, offline rescoring (T044) | With the API stopped, `make eval-score` on the same run: exit 0, `report.json` and `report.md` identical apart from `scored_at` |
| E6, checkpoint 1 (T045–T046) | `evals validate` OK: 39 cases (31 dev, 8 held-out). Approved by the human with corrections on 2026-12-09; frozen as golden set v1 (`evals: freeze golden set v1`) |
| E7, baseline (T048–T049, T052) | Run `20261209T174529Z-2ec5f48` at `2ec5f48`, 3 trials, clean tree: `make eval` exit 1 (dev 76/93, 81.7%, criterion not met), held-out 24/24, zero critical errors in every trial; published and committed (`evals: baseline report`). After checkpoint 2, three evaluator corrections (golden set v2, same `inputs_sha256`); the same run re-published: dev 76/93 (81.7%) (`evals: re-publish baseline with golden set v2`) |
| E7, final (T074–T076) | Run `20261209T223928Z-94f6635` at `94f6635`, 3 trials, clean tree, golden set v2: human-reported `make eval` exit 0. `make eval-publish … AS=final` exit 0. Comparable with the baseline. Zero critical errors (0, 0, 0); dev 86/93 (92.5%) ≥ 90% and ≥ the baseline; held-out 24/24; the US3 cases appear in both reports; first request after restart p50 26 401 → 16 046 ms; 0 tasks over the search cap (baseline 4). Committed (`evals: final report`) |

Known gaps from the final report (also in the README): `q-partial-injection-notice` 0/3 (the
filter does not flag that wording, and was left unchanged); `q-pix-card-machine-conditions` 0/3
(the Santander condition is missing); `q-handoff-vocabulary` 2/3 (in trial 1 the router call
failed after 44 906 ms, `router_unavailable`, and the API answered with the clarify fallback, as
designed).
