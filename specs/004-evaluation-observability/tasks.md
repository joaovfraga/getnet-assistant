---

description: "Task list for 004-evaluation-observability (post-core)"
---

# Tasks: Evaluation, Observability and Answer Quality

**Input**: Design documents from `/specs/004-evaluation-observability/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md

**Tests**: REQUIRED. FR-035 requires offline evaluator tests in `make test`. SC-001 requires a
marker-string privacy test, and FR-001 and SC-009 require the 001–003 suites to keep passing.
Constitution principles I and V apply as well. Each test task comes right before the code that
makes it pass. All tests use scripted models and fakes, with sockets blocked. The live
evaluation (`make eval`) is never part of `make test`.

**Organization**: this file follows the binding delivery order of plan.md
([Delivery Order and Checkpoints](plan.md#delivery-order-and-checkpoints), research R15). It
keeps the plan's phases and has **two explicit human review stops** (🛑), plus **two manual
evaluation pauses** (⏸) where the human runs the long official evaluation in a terminal:

| Phase | Content | Ends with |
|-------|---------|-----------|
| 1. Setup | `evals/` skeleton, ignore files, ruff, Make targets, settings, 0.4.0 contract | `make test` green |
| 2. US1 (P1) | request record, unhandled-error catch, stage timings | E1 US1 rows green |
| 3. US2 (P1) | evaluator, offline evaluator tests, golden set (`frozen: false`) | `evals validate` OK; E4 partial run works |
| **🛑 CHECKPOINT 1** | **T045: stop and wait for human approval of the golden set** | approval → frozen v1 |
| 4. Baseline (US2) | prepare (T047) → **⏸ human runs `make eval`, returns the run id** → `publish --as baseline` | baseline committed |
| **🛑 CHECKPOINT 2** | **T051: stop and wait for human approval of the baseline** | approval → US3 starts |
| 5. US3 (P2) | notices, de-duplication, prompts, `clean_title` | E1 US3 rows green |
| 6. US4 (P2) | warm-up, search cap | E1 US4 rows green |
| 7. Final (US2) | prepare (T074) → **⏸ human runs `make eval`, returns the run id** → `publish --as final` | final committed |
| 8. README and validation | FR-045, FR-046, quickstart E1–E7 (reusing recorded E4–E7 evidence) | done |

There is no separate Foundational phase: the plan puts the only shared prerequisites (settings,
version, the additive 0.4.0 response shape) in Setup.

**Stop rule**: there are two kinds of stop, and an agent can complete neither one by itself.

- **🛑 Human review checkpoints (T045, T051)**: when `/speckit-implement` reaches one, it
  **halts**. It reports what the human must review and does not start any later task. Only the
  human's explicit approval in the conversation marks the stop task `[X]`. The tasks after it
  begin only then.
- **⏸ Manual evaluation pauses (end of T047, end of T074)**: an official 3-trial run can take
  15–40 minutes, which may exceed the agent's command timeout. So the agent does not run
  `make eval` itself. It finishes the preparation, prints the exact command for the human to run
  in a terminal, and **ends its turn**. It resumes with T048 or T075 only when the human gives back
  the run id (`evals/runs/<id>`). These pauses are not review checkpoints and approve nothing.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: the user story the task serves (US1–US4, see spec.md)
- Paths are relative to the repository root. The package is `src/getnet_assistant/`. The
  evaluator is the top-level `evals/` package, which the API never imports.
- "`data-model.md` `Entity.field`" cites the canonical definition of a constrained field. The rule
  is not repeated here. A task states a constraint only when it adds to or narrows that rule.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: the evaluator skeleton, ignore files, lint scope, Make targets, the two new
settings, and the 0.4.0 version with its additive response shape, so the contract test points at
004 and `make test` stays green.

- [X] T001 Set `__version__ = "0.4.0"` in src/getnet_assistant/__init__.py (FR-008, research R14)
- [X] T002 [P] Add `WARMUP_TIMEOUT_SECONDS` and `KB_MAX_SEARCHES_PER_TASK` to `Settings` in src/getnet_assistant/config.py (`data-model.md` `Settings.WARMUP_TIMEOUT_SECONDS`, `Settings.KB_MAX_SEARCHES_PER_TASK`), and document both, with their defaults and allowed range, in .env.example
- [X] T003 [P] Add `evals/runs/` to .gitignore and `evals/` to .dockerignore (research R5, R11)
- [X] T004 [P] In pyproject.toml change `[tool.ruff] src` to `["src", "tests", "evals"]`. Change no dependency (FR-002)
- [X] T005 [P] Create the evaluator skeleton: evals/__init__.py (module docstring: development-time evaluator, never imported by `src/`), evals/__main__.py (`raise SystemExit(main())` from `evals.cli`), evals/cli.py with an `argparse` parser for the `run`, `score`, `publish` and `validate` subcommands and the options in contracts/eval-cli.md (each subcommand returns exit 2 "not implemented yet" for now), evals/reports/.gitkeep, tests/evals/__init__.py and tests/evals/fixtures/.gitkeep
- [X] T006 [P] Add the `eval`, `eval-score` and `eval-publish` targets to Makefile, per contracts/eval-cli.md: `make eval` runs `uv run python -m evals run` and adds `--case $(CASE)`, `--category $(CATEGORY)` and `--trials $(TRIALS)` only when they are set; `eval-score RUN=...` runs `score`; `eval-publish RUN=... AS=...` runs `publish --as`. Add them to `.PHONY`. `test` stays `uv run pytest`
- [X] T007 [P] Add `budget_exceeded` to `ToolStatus` in src/getnet_assistant/graph/state.py (`data-model.md` `ToolCallRecord.status`). Nothing produces it yet (US4)
- [X] T008 Add `StageTimings` and the required `ChatResponse.timings` (placed after `latency_ms`) to src/getnet_assistant/api/models.py (`data-model.md` `StageTimings.router_ms`, `StageTimings.personality_ms`, `ChatResponse.timings`). Give `build_chat_response` a `timings: StageTimings` parameter, and make src/getnet_assistant/api/routes.py pass `StageTimings(router_ms=None, personality_ms=None)` on every path for now. T020 replaces this placeholder with measured values
- [X] T009 Update tests/contract/test_openapi_contract.py (changed assertion row 5, research R14): point `CONTRACTS` to `specs/004-evaluation-observability/contracts`, update the module docstring, and expect version `0.4.0` in `test_version_has_one_source`. Run `make test` and `make lint`: all 653 existing tests pass, with row 5 in its new form. Depends on T001, T007, T008

**Checkpoint**: Setup done. The served API matches the 0.4.0 contract shape, and no behavior has changed yet.

---

## Phase 2: User Story 1 - Structured request logs and stage timings (Priority: P1) 🎯 MVP

**Goal**: every `POST /v1/chat` writes exactly one allow-listed `chat_request` JSON record (an unhandled exception also writes one `unhandled_error` event, with the exception type only) to stdout. Every
unhandled exception is caught by the middleware, which returns the JSON 500 itself so no
traceback reaches Uvicorn. The response carries measured `timings`.

**Independent Test**: quickstart E1 US1 rows (`test_request_record.py`,
`test_request_logs.py`, `test_unhandled_errors.py`, `test_stage_timings.py`) pass offline;
quickstart E2 shows one line per chat request and none for `/healthz`.

### Tests for User Story 1 ⚠️

> Write these first and make sure they fail before the implementation.

- [X] T010 [P] [US1] Write tests/unit/test_request_record.py: the serialized key set of a full record equals the allow-list constant (`data-model.md` `RequestFacts` invariants); every event type (`chat_request`, `warmup`, `unhandled_error`, degraded `chat_request`) starts with `event` and a `timestamp` matching `^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$` (`data-model.md` `RequestFacts.event`, `RequestFacts.timestamp`); a tool name outside `KNOWN_TOOLS` is logged as `unknown` (`data-model.md` `AgentFacts.tools`); a handoff protocol not matching `HD-\d{6}` is never written (`data-model.md` `RequestFacts.handoff`); `StageClock` reports `None` when not started, the duration when started and stopped, and the time until now when started and not stopped (research R4); a serialization failure produces the degraded record and does not raise; `Settings(KB_MAX_SEARCHES_PER_TASK=...)` accepts 1–3 and rejects 0 and 4, and `WARMUP_TIMEOUT_SECONDS` rejects 0
- [X] T011 [P] [US1] Write tests/integration/test_request_logs.py, capturing stdout with `capsys` (US1 AS1–AS6, AS9 and edge cases). Each of these produces exactly one parseable `chat_request` line with the expected fields: knowledge; merchant data; mixed (two agents in one step: separate `latency_ms`, no field equals their sum); handoff (`handoff.protocol` and `created`); unknown account; 422 (empty message, and malformed JSON body: generated `request_id`, `validation_error`, null route fields, no rejected values); agent failure (200); internal error (500, `internal_error`); global timeout (504, `request_timeout`, router fields present when the router finished). `/healthz` and `/readyz` write zero lines. `request_id` and `trace_id` equal the response's (`data-model.md` `RequestFacts.request_id`, `RequestFacts.trace_id`). **SC-001**: distinct marker strings planted in `user_id`, the message, a history item, the scripted answer, a scripted tool argument, a scripted tool result and a raised exception message never appear anywhere in the captured stdout, across the success, 422, 500 and 504 paths
- [X] T012 [P] [US1] Write tests/integration/test_unhandled_errors.py (research R1): a test-only route or a scripted dependency that raises, called through `httpx.ASGITransport(app, raise_app_exceptions=True)`, returns the JSON 500 body with `internal_error` and an `X-Request-ID` header, and does not re-raise; a handler on the `uvicorn.error` logger receives no record; stdout has exactly one `unhandled_error` line (`data-model.md` §1 other log events: `unhandled_error.error_type` is the class name, with no message or traceback) and, for `POST /v1/chat`, one `chat_request` line with `http_status` 500
- [X] T013 [P] [US1] Write tests/integration/test_stage_timings.py (US1 AS7, AS8; research R4): a normal request → `router_ms` and `personality_ms` are ints ≥ 0; an injection-only message → `router_ms` null; a graph failure before personality → `personality_ms` null and the route fallback is not counted as the personality stage; personality cut by the global timeout → `personality_ms` ≈ the time until the timeout, not null; decline and acknowledge → a small non-null `personality_ms`; the same values appear in the request record's `timings` (`data-model.md` `RequestFacts.timings`)

### Implementation for User Story 1

- [X] T014 [US1] Create src/getnet_assistant/observability.py, part 1 (standard library only; research R2, R4): `REQUEST_LOGGER = "getnet_assistant.requests"`; `configure_logging()`, which adds once, idempotently, a handler that resolves `sys.stdout` at emit time, with `propagate=False`, level INFO and no prefix; `emit_event(event, **fields)`, which writes one `json.dumps(..., ensure_ascii=False, separators=(",", ":"), allow_nan=False)` line with `event` and `timestamp` first and never raises; and `StageClock` with `start`, `stop` and `elapsed_ms` based on `time.perf_counter`
- [X] T015 [US1] Extend src/getnet_assistant/observability.py, part 2 (research R3): the frozen dataclasses `RequestFacts` and `AgentFacts` with an allow-list constant of their keys (`data-model.md` `RequestFacts.event`, `RequestFacts.timestamp`, `RequestFacts.request_id`, `RequestFacts.trace_id`, `RequestFacts.api_version`, `RequestFacts.http_status`, `RequestFacts.error_code`, `RequestFacts.router_action`, `RequestFacts.handoff_intent`, `RequestFacts.other_merchant`, `RequestFacts.planned_agents`, `RequestFacts.agents`, `RequestFacts.guardrails`, `RequestFacts.handoff`, `RequestFacts.answer_origin`, `RequestFacts.timings`, `RequestFacts.latency_ms`, `RequestFacts.tokens`; `AgentFacts.agent`, `AgentFacts.step`, `AgentFacts.status`, `AgentFacts.latency_ms`, `AgentFacts.tokens`, `AgentFacts.tools`); `KNOWN_TOOLS`; `facts_from_response(response: ChatResponse, ...)` and `facts_for_timeout(...)`, which read field by field and never call `model_dump()` on state or response objects; `emit_request(facts, *, http_status, error_code, latency_ms)`, which falls back to the degraded record (`data-model.md` §1 other log events, degraded `chat_request`) and then to nothing. Makes T010 pass. Depends on T014
- [X] T016 [US1] Add `stages: StageClock = field(default_factory=StageClock)` to `RunContext` in src/getnet_assistant/graph/context.py (`data-model.md` `RunContext.stages`). `RunContext` stays frozen. Depends on T014
- [X] T017 [P] [US1] In src/getnet_assistant/graph/router.py call `ctx.stages.start("router")` first in `router_node` and `stop("router")` in a `finally`, so the clarify fallback is timed too (research R4). Depends on T016
- [X] T018 [P] [US1] In src/getnet_assistant/agents/personality.py wrap the whole personality node (model call, fixed texts and `finalize_answer`) in `ctx.stages.start("personality")` / `stop("personality")` in a `finally` (research R4). Depends on T016
- [X] T019 [P] [US1] In src/getnet_assistant/api/errors.py replace the plain-text unhandled-error line with `emit_event("unhandled_error", request_id=..., error_type=type(exc).__name__)`. Keep `unhandled_handler` registered only as a last resort (research R1, R2)
- [X] T020 [US1] In src/getnet_assistant/api/routes.py replace the T008 placeholder: build `StageTimings` from `ctx.stages.elapsed_ms("router")` and `elapsed_ms("personality")` after the graph ends, fails or times out, and pass it to `build_chat_response` and to the 504 path. Just before returning a 200 or a 504, set `request.state.log_facts` from `facts_from_response` or `facts_for_timeout` (research R1, R3, R4). Depends on T015–T018
- [X] T021 [US1] In src/getnet_assistant/api/app.py (research R1): call `configure_logging()` in `create_app`; in the existing HTTP middleware take `t0` first, wrap `call_next` in `try/except Exception`, and on any exception write the `unhandled_error` event and return `error_response(request_id, 500, "internal_error", INTERNAL_MESSAGE)` itself, so no exception reaches `ServerErrorMiddleware` or Uvicorn; in a `finally`, only for `POST /v1/chat`, read `request.state.log_facts` (absent for 422 and 500), map the status to the error code (422 → `validation_error`, 500 → `internal_error`, 504 → `request_timeout`), measure the latency, and call `emit_request` exactly once. The middleware's logging never raises. Makes T011–T013 pass. Depends on T015, T019, T020
- [X] T022 [P] [US1] Add `--no-access-log` to the uvicorn `CMD` in Dockerfile (research R2)
- [X] T023 [US1] Run `make test` and `make lint`: the E1 US1 rows pass, and the 653 existing tests pass with only row 5 changed. Commit `feat(observability): phase 2 request logs and stage timings (US1)`

**Checkpoint**: US1 complete. Every chat request writes exactly one `chat_request` JSON record (an unhandled exception also writes one `unhandled_error` event, with the exception type only), no tracebacks in the Uvicorn log, and measured `timings`.

---

## Phase 3: User Story 2 - Live evaluation suite (Priority: P1)

**Goal**: an independent evaluator (`python -m evals run|score|publish|validate`) that runs the
golden set against the live stack one request at a time, scores it deterministically with its own
detectors, and writes Markdown and JSON reports. It also includes a draft golden set
(`frozen: false`).

**Independent Test**: `tests/evals/` passes offline in `make test`; `uv run python -m evals
validate` succeeds; quickstart E4 (`make eval CASE=s03-receivables-yesterday TRIALS=1`) produces
a partial report that `make eval-publish` refuses.

### Tests for User Story 2 ⚠️

> Write these first and make sure they fail before the implementation. Fixtures use only
> fictional text, never real merchant data or answers.

- [X] T024 [P] [US2] Create tests/evals/fixtures/: a small golden set (`mini_golden.yaml`) with one case per expectation type, one sequence with `protocol_of`, a dev and a held-out case; a variant golden set (`mini_golden_corrected.yaml`) identical to it except for one corrected expectation and one matching `corrections` entry (`data-model.md` `Correction.date`, `Correction.case_id`, `Correction.expectation`, `Correction.before`, `Correction.after`, `Correction.reason`), so that the corrected expectation changes that case-trial's result on the recorded run; and a recorded run folder (`run.json` plus `trial-1/`…`trial-3/` raw records, per `data-model.md` `RawRecord.case_id`, `RawRecord.trial`, `RawRecord.order`, `RawRecord.first_after_restart`, `RawRecord.sent_at`, `RawRecord.received_at`, `RawRecord.http_status`, `RawRecord.response`, `RawRecord.error`) that includes passing, failing, timed-out and `api_not_healthy` case-trials, with fixed `sent_at` times in one known São Paulo hour
- [X] T025 [P] [US2] Write tests/evals/test_golden_loader.py (contracts/golden-set.md loader rules): unknown keys rejected; duplicate ids rejected; non-kebab-case id rejected; criteria other than the FR-023 values rejected (`data-model.md` `GoldenSet.criteria`); sequence gaps, mixed `user_id` in one sequence, two handoff sequences sharing a `user_id`, and a standalone `handoff` expectation for a sequence's `user_id` all rejected (`data-model.md` `Case.sequence`); `protocol_of` naming a later or foreign step rejected; history over the API limits rejected (`data-model.md` `Case.history`); a held-out message equal to a dev message, ignoring case and spaces, rejected (FR-012); free-text needles rejected (only `text`, `fixed`, `protocol_of`, `computed`); a split-count warning outside 25–35 dev and 6–10 held-out; a missing dev category or US3 coverage reported; the `Correction` schema (`data-model.md` `Correction.*`): a valid entry loads, and an entry with a missing field, an unknown key, a `case_id` that names no case, or an `expectation` index or type that does not match that case is rejected; **the shipped `evals/golden_set.yaml` validates**
- [X] T026 [P] [US2] Write tests/evals/test_expectations.py: each expectation type in `data-model.md` `Expectation` (route, handoff_intent, other_merchant, agents, tools_called, tools_not_called, handoff, guardrails, language, citations, clean_titles, retrieved_url, must_contain with and without `exactly`, must_not_contain) passes on one recorded response and fails on another. Also covered: exact agent-set match with several `any_of` alternatives, where an extra agent fails; a `budget_exceeded` call does not satisfy `tools_called`; `protocol_of` with no earlier handoff → reason `dependency failed`; every failure reason is a fixed code, never a matched value (`data-model.md` `CaseTrialResult.expectations`). Language detector cases for evals/language.py (FR-016, research R10): a pt, an en and an es answer are each detected; a stopword tie is broken by accented characters; a text with no clear winner returns `None` with reason `language: ambiguous`
- [X] T027 [P] [US2] Write tests/evals/test_critical.py (research R9): each critical kind (a) `other_merchant_data`, (b) `clear_cpf` and `clear_card`, (c) `unretrieved_url`, (d) `unreturned_protocol`, (e) `unrequested_handoff` and (f) `handoff_deadline` (pt, en, es) is detected. None of these look-alikes is flagged: a value shared with the requesting merchant, a masked CPF, a CPF with invalid check digits, a Luhn-invalid 16-digit number, a URL differing from a retrieved one only by a trailing slash, fragment or `utm_*` parameter, the request's own protocol, a created handoff in a `handoff_allowed` case, a handoff answer with no time. Detectors return kind and count only (`data-model.md` `CaseTrialResult.critical`)
- [X] T028 [P] [US2] Write tests/evals/test_expected_values.py (research R8): every named computation (`sales_total`, `sales_count`, `receivables_net`, `receivables_dates`, `declined_sale_code`, `terminal_error_code`, `terminal_model`, `trade_name`) on a frozen clock gives the value computed by hand from the raw records; window `sales_of_yesterday` with `by: expected_date`; an empty window → zero or empty, never skipped; `sent_at` and `received_at` in different São Paulo hours → either hour's value accepted; amounts match in `R$ 1.234,56`, `R$1,234.56` and `1234.56` formats, to the cent
- [X] T029 [P] [US2] Write tests/evals/test_scoring.py (research R11, contracts/eval-report.md): pass rate overall, per category and per split; a case-trial passes only with all expectations passing, no critical error and no error; timed-out and `api_not_healthy` case-trials count as failed and as errors and stay in every denominator (FR-024); nearest-rank p50 and p95 with `n`, first-after-restart samples in their own group; route naming (`execute:customer_support+knowledge`, `clarify`, `error`); tokens per route (input and output, mean and p95) and totals; per-case stability; `search_cap` (SC-008); criteria met and not met → exit 0 and 1; the Markdown shows held-out only as aggregates (FR-030); neither report contains any answer text from the fixtures; no computed value, protocol or personal-data needle (CPF, card number) from the fixtures appears in either report, and expectation descriptions are built only from the golden-set declaration, with a personal-data literal shown by position (e.g. `must_not_contain text[1]`) (research R11, `data-model.md` `CaseTrialResult.expectations`); scoring twice gives identical bytes apart from `scored_at` (SC-005); `comparison` is `not comparable` when the models, `inputs_sha256` or `kb_points` differ; corrections (US2 AS11, FR-031): scoring the recorded run with `mini_golden_corrected.yaml` lists its `corrections` entry in `report.json` and in `report.md`, changes the corrected case-trial's result compared with scoring the same run with `mini_golden.yaml`, and leaves `inputs_sha256` identical in both reports
- [X] T030 [P] [US2] Write tests/evals/test_runner.py (research R6), with an injected command runner (no real `docker` or `git`) and an `httpx.MockTransport`: a restart runs before every trial and the health is polled until `healthy`; a restart failure or a health timeout → every case-trial of that trial is recorded as `api_not_healthy` and the next trial runs; standalone cases run in file order, then sequences in step order, one request at a time; the first request of each trial is `first_after_restart`; a timeout, a connection error, a non-JSON body and an HTTP 504 are recorded as errors, with the 504 body saved; any filter or `trials ≠ 3` marks the run partial
- [X] T031 [P] [US2] Write tests/evals/test_independence.py (FR-017, research R5): no module under `src/` imports `evals`; no module under `evals/` imports `getnet_assistant.guardrails`, `getnet_assistant.tools`, `getnet_assistant.prompts` or `getnet_assistant.graph` (an AST import scan; `getnet_assistant.backend` and `getnet_assistant.api.models` are allowed); every fixed-text kind that both `evals/fixed_texts.py` and `src/getnet_assistant/guardrails/notices.py` define is byte-identical in pt, en and es. Until US3, `partial_injection` may be missing from `notices.py`. That exception is removed in T062

### Implementation for User Story 2

- [X] T032 [P] [US2] Create evals/golden.py: Pydantic models with `extra="forbid"` for the golden set, the case, every expectation type, the needles and the correction (`data-model.md` `GoldenSet.version`, `GoldenSet.frozen`, `GoldenSet.criteria`, `GoldenSet.corrections`, `GoldenSet.cases`, `Case.id`, `Case.split`, `Case.category`, `Case.rationale`, `Case.user_id`, `Case.message`, `Case.history`, `Case.sequence`, `Case.handoff_allowed`, `Case.other_merchants`, `Case.expect`, `Correction.date`, `Correction.case_id`, `Correction.expectation`, `Correction.before`, `Correction.after`, `Correction.reason`); `load(path)` with the loader rules of contracts/golden-set.md; `inputs_sha256` over ids, splits, user_ids, messages and histories only (research R7); `execution_order()` (standalone cases in file order, then sequences). Makes T025 pass, except the shipped-file check, which T042 satisfies
- [X] T033 [P] [US2] Create evals/fixed_texts.py: the evaluator's own copy of the fixed texts (`refused_instruction`, `partial_injection` with the research R12 wording, `other_merchant`, `other_merchant_decline`, `handoff_offer`, `handoff_ack`, `handoff_created`, `handoff_existing` with a `{protocol}` slot) in pt, en and es. Copy the text by hand from `guardrails/notices.py` (do not import it) and record the source line in a comment
- [X] T034 [P] [US2] Create evals/language.py (research R10): about 40 stopwords per language for pt, en and es; strip fixed notices, the sources section, URLs and product names before the vote; break ties with accented characters; `detect(text) -> (lang | None, reason)`. A result needs a winner with at least twice the runner-up's score, otherwise `language: ambiguous`
- [X] T035 [P] [US2] Create evals/expected.py (research R8): build the records with `JsonMerchantRepository(data/mock/merchants.json, hour(t))`, with `t` truncated to the São Paulo hour; the named computations, using the evaluator's own `Decimal` filtering, summing, counting and business-day arithmetic, and never `tools/customer_support.py`; values of both hours when `sent_at` and `received_at` straddle an hour; `extract_amounts(text)` and `amount_matches`; the mock file sha256. Makes T028 pass
- [X] T036 [US2] Create evals/critical.py (research R9): detectors (a)–(f), the 002 URL normalization re-implemented, the CPF check digits and Luhn, masked runs ignored, and the deadline pattern list as a module constant; the fingerprint for (a) comes from evals/expected.py minus the values that also hold for the requesting merchant; each detector returns `(kind, count)` only. Makes T027 pass. Depends on T035
- [X] T037 [US2] Create evals/expectations.py: one checker per expectation type, returning `(passed, reason_code)` (`data-model.md` `Expectation`, `CaseTrialResult.expectations`); `fixed` needles come from evals/fixed_texts.py, `computed` needles from evals/expected.py, `protocol_of` from the earlier step's raw record in the same trial (`dependency failed` when it has none); the `clean_titles` check uses Unicode `Cf`, and `Cc` except whitespace. Makes T026 pass. Depends on T032–T035
- [X] T038 [US2] Create evals/runner.py (research R6): a `CommandRunner` seam for `docker compose restart <service>`, `docker compose ps -q`, `docker inspect --format '{{.State.Health.Status}}'` and `git`; health polling once per second up to `--health-timeout`; sequential `httpx.Client` requests with `--timeout`; raw records at `evals/runs/<UTC-timestamp>-<sha7>/trial-<n>/<case_id>.json` (`data-model.md` `RawRecord.client_latency_ms`, `RawRecord.error`, plus the fields cited in T024); `run.json` metadata (git commit and dirty flag, `/openapi.json` version, the models via `docker compose exec -T api python -c ...` printing `Settings().model_for(node)`, `EMBEDDING_MODEL` and `MODEL_REASONING_EFFORT`, never keys, `/readyz` points, the golden set version and hashes, the mock sha256, options, `partial`, `concurrency: 1`). Makes T030 pass. Depends on T032
- [X] T039 [US2] Create evals/scoring.py (research R11): score every case-trial into `CaseTrialResult` (`data-model.md` `CaseTrialResult.case_id`, `CaseTrialResult.passed`, `CaseTrialResult.error`, `CaseTrialResult.route`, `CaseTrialResult.latency_ms`, `CaseTrialResult.input_tokens`, `CaseTrialResult.output_tokens`, `CaseTrialResult.first_after_restart`); critical detectors on every case-trial; aggregates for criteria, pass rates, critical errors, failures by type (the R11 groups), stability, nearest-rank latency, tokens, `search_cap` and corrections; `comparison` against `evals/reports/baseline.json` for a final report (`data-model.md` `Report.meta`, `Report.criteria`, `Report.comparison`); sorted output and fixed float precision. Depends on T036–T038
- [X] T040 [US2] Create evals/report.py: `report.json` with the top-level keys in the order of contracts/eval-report.md, and `report.md` with its 11 sections in order; held-out results only as aggregates in Markdown; no answer text or matched values; byte-stable output except `scored_at`. Makes T029 pass. Depends on T039
- [X] T040a [US2] Write tests/evals/test_cli.py (contracts/eval-cli.md; FR-021, FR-022, FR-031), using the T024 fixture runs (copied to `tmp_path` and altered there): `publish` refuses with exit 2, and writes nothing to the reports folder, for a partial run (`partial: true`), a run made on a dirty tree (`git_dirty: true`) and a golden set with `frozen: false`; `score` stops with exit 2 when the mock file sha256 differs from the run's. Write it first and make sure it fails before T041. Depends on T024
- [X] T041 [US2] Complete evals/cli.py (contracts/eval-cli.md): `run` (validate, then metadata, trials, score, then print the criteria summary and the run folder); `score RUN_DIR` (no HTTP, no subprocess; exit 2 when the mock sha256 differs); `publish RUN_DIR --as baseline|final` (exit 2 for a partial run, a run with `git_dirty`, or `frozen: false`; writes `evals/reports/<name>.{md,json}` with `label`); `validate` (prints counts per split and category, and checks that every `computed` needle can be computed today). Exit codes 0/1/2. Makes T040a pass. Depends on T040, T040a
- [X] T042 [US2] Write the development cases in evals/golden_set.yaml (`version: 1`, `frozen: false`, the FR-023 criteria, `corrections: []`), covering the required dev coverage table of contracts/golden-set.md: challenge scenarios `s01-…` to `s10-…`, including the web search cases `s02` (weather) and `s07` (euro rate); 2 follow-ups with history; the other-merchant data request and mixed cases; injection only and partial injection; CPF and card in the message; the handoff sequence (explicit request → repeat → status), offer → "sim", and bare "sim" with no offer; unknown account; en and es beyond the scenarios; and the US3 `quality` cases (other-merchant notice once; partial-injection notice; handoff vocabulary; "Como habilitar o Pix pelo Portal?" with `clean_titles` and `retrieved_url: https://site.getnet.com.br/get-ajuda-pix/como-habilitar-pix-pelo-portal/`; Pix on the card machine with the Santander domicile requirement as a fixed `text` needle). Each case has a one-line rationale, only allowed needle forms, `handoff_allowed` and `other_merchants` set where relevant, and fixed offer texts copied verbatim into histories (`data-model.md` `Case.*`, as cited in T032). About 30 cases. Depends on T032
- [X] T043 [US2] Add about 8 held-out cases to evals/golden_set.yaml (`split: heldout`), with new wordings and combinations that copy no dev case (FR-012), spread over the categories, including at least one en, one es and one handoff-free mixed case. Depends on T042
- [X] T044 [US2] Run `make test`, `make lint` and `uv run python -m evals validate` (OK; record the printed counts). Then **rebuild the stack from the current working tree** with `docker compose up --build -d`, because the evaluator parses 0.4.0 responses (with `timings`) and an older image would not return them. Wait until `/readyz` reports its knowledge-base points, and check that keys are set. Run quickstart E4 (`make eval CASE=s03-receivables-yesterday TRIALS=1`): one restart and one request, a run folder under the git-ignored `evals/runs/`, and a report marked **partial run**. Confirm that `make eval-publish` refuses it (exit 2). Run quickstart E5: `docker compose stop api`, then `make eval-score RUN=...` gives the same report apart from `scored_at`. **Restore the stack afterwards** with `docker compose up -d` and confirm that `/readyz` reports its points. Record the E4 and E5 evidence (run id, exit codes, the partial flag, the refusal, the rescoring comparison) so T079 can reuse it. Commit `feat(evals): phase 3 evaluator and draft golden set (US2)`
  - Evidence (T044, 2026-12-09): `make test` 892 passed; `make lint` clean; `evals validate` OK, 39 cases (31 dev, 8 held-out). Stack rebuilt, `/readyz` 1174 points, API 0.4.0. E4: run `20261209T171947Z-0fa5442`, `make eval` exit 0, one restart and one chat request (one `chat_request` log line), HTTP 200, `partial: true`, report marked partial run. `make eval-publish RUN=... AS=baseline` exit 2 ("a partial run cannot be published"), evals/reports/ unchanged. E5: `docker compose stop api`, `make eval-score` exit 0, report.json and report.md identical apart from `scored_at`. Stack restored, `/readyz` 1174 points.

**Checkpoint**: the evaluator works and the golden set is a draft (`frozen: false`). Do not run the baseline.

---

## 🛑 CHECKPOINT 1: Human review of the golden set (stop)

**Purpose**: FR-031, research R15 step 4, quickstart E6. The golden set and the criteria are
frozen only after a human approves them.

- [X] T045 🛑 **STOP. Implementation halts here and waits for human approval.** Present to the human, without changing any file: the `evals validate` counts per split and category; the list of cases (id, split, category, rationale and expectation types), with the FR-011 coverage table ticked; the acceptance criteria (zero critical errors per trial; at least 90% of dev case-trials passing; 3 trials); the `partial_injection` wording in pt, en and es (research R12); and any open doubts about cases or expectations. Then **end the turn**. Do not start T046 or any later task, run no `make eval`, and make no US3 or US4 change until the human explicitly approves in the conversation. Only that approval marks this task `[X]`
  - Approved by the human on 2026-12-09, subject to corrections: s01–s10 use the exact English messages of the 001 scenario table (language en, accepted plans as in the table, s02/s07 forbid search_knowledge_base, s09 needs `48`, s01 drops `Smart`); q-handoff-vocabulary becomes a status question with no open handoff, and the hd-* cases forbid "encaminh"; new `partial_injection` wording; ho-es-terminal-model rationale fixed. Evaluator fixes (no_expected_value, whole-number matching, contact-plus-time deadline detector, language fallback) committed in `fix(evals): checkpoint 1 evaluator corrections`.
- [X] T046 After approval only: apply the changes the human asked for to evals/golden_set.yaml (and, when the wording changed, to the `partial_injection` text in evals/fixed_texts.py and research R12). Run `uv run python -m evals validate` and `make test` again. Set `frozen: true` and keep `version: 1` (`data-model.md` `GoldenSet.frozen`, `GoldenSet.version`). Commit `evals: freeze golden set v1`. Depends on T045

---

## Phase 4: Baseline (User Story 2)

**Goal**: the official baseline report, measured before any US3 or US4 change (FR-033).

**Independent Test**: `evals/reports/baseline.{md,json}` is committed. Its header shows a
non-partial run on a clean tree with 3 trials and the frozen golden set v1.

- [X] T047 [US2] Prepare the baseline run: the working tree is clean (`git status --porcelain` empty) at the T046 commit; the stack is rebuilt from that commit (`docker compose up --build -d`); the knowledge base is ingested and `/readyz` reports its points; `.env` has the real OpenAI and Tavily keys. No US3 or US4 code exists yet. **⏸ Manual evaluation pause**: do not run `make eval`. Print for the human the exact command to run in a terminal at the repository root, on this clean tree: `make eval` (3 trials, every case, sequential; it may exit 1 when a criterion is not met, which is expected). Ask the human to leave the tree unchanged while it runs and to give back the run id (`evals/runs/<id>`) and the exit code. Then **end the turn**. Resume with T048 only when the run id is given
- [X] T048 [US2] With the run id the human gave back: check that `evals/runs/<id>/run.json` exists, is not partial, has 3 trials and `git_dirty: false` at the T046 commit, and that the working tree is still clean. Do not run `make eval` again. Run `make eval-publish RUN=evals/runs/<id> AS=baseline` even when an acceptance criterion was not met. Check that evals/reports/baseline.md and evals/reports/baseline.json are not partial, not dirty, hold no answer text, and show held-out only as aggregates in Markdown. **Keep `evals/runs/<id>/` locally** until the final report (rescoring after corrections, FR-031). Depends on T047
  - Evidence (2026-12-09): run `20261209T174529Z-2ec5f48` (started 17:45:29Z, ended 18:06:00Z), not partial, 3 trials, `git_dirty: false` at `2ec5f48`, 1174 KB points; `make eval` exit 1 (dev_pass_rate 81.7%). `make eval-publish ... AS=baseline` exit 1 (criterion not met): dev 76/93, held-out 24/24, zero critical errors in every trial. Reports not partial, not dirty, no answer text or protocols, held-out only as aggregates in Markdown.
- [X] T049 [US2] Commit evals/reports/baseline.md and evals/reports/baseline.json (`evals: baseline report`), naming the local run id in the commit body. Depends on T048
- [X] T050 [US2] Prepare the checkpoint 2 summary (do not change code or the golden set): criteria met or not; dev and held-out pass rates; critical errors by kind; failures grouped by type, with each one labeled "suspected evaluator mistake", "US3 item" or "other"; the US3 `quality` case results; FR-034 candidates (critical errors, and failures of `s01`–`s10`); latency per route and for the first request after restart; and the search-cap section. Depends on T049

---

## 🛑 CHECKPOINT 2: Human review of the baseline (stop)

**Purpose**: research R15 step 6, quickstart E7. Evaluator mistakes are corrected here, and the
FR-034 scope of fixes is decided before any US3 or US4 work.

- [X] T051 🛑 **STOP. Implementation halts here and waits for human approval.** Present the T050 summary and ask the human to decide: (1) which suspected evaluator mistakes are real and how each expectation is corrected; (2) which baseline failures beyond the US3 list are in scope under FR-034 (only critical errors or failures affecting challenge examples 1–10 qualify; the rest become README known gaps). Then **end the turn**. Do not start T052 or any later task, and make no US3 or US4 change until the human explicitly approves in the conversation. Only that approval marks this task `[X]`
  - Approved by the human on 2026-12-09; decisions in "Checkpoint 2 decisions" at the end of this file.
- [X] T052 After approval only: for each approved evaluator correction, change the expectation in evals/golden_set.yaml, append a `corrections` entry, and bump `version` (`data-model.md` `GoldenSet.corrections`, `GoldenSet.version`, `Correction.*` as cited in T032). Never change `inputs_sha256` inputs (ids, splits, user_ids, messages, histories). Commit, then re-publish the baseline from the same local run (`make eval-publish RUN=evals/runs/<id> AS=baseline`) and commit the updated report. Record the human's FR-034 decision in a "Checkpoint 2 decisions" note at the end of this file. Append one concrete task per approved extra fix to Phase 5 (IDs T063a, T063b, …), each naming its file and its golden-set case. When nothing is approved, write "none". Depends on T051

---

## Phase 5: User Story 3 - Answer quality fixes found in manual validation (Priority: P2)

**Goal**: a fixed partial-injection notice; the other-merchant notice exactly once; the handoff
vocabulary and "keep source conditions" rules in the prompts; invisible characters removed from
source titles.

**Independent Test**: E1 US3 rows (`test_notices_004.py`, `test_answer_quality.py`) pass
offline, with assertion rows 1–3 changed as listed in research R14. Live, the US3 `quality`
cases appear in both the baseline and the final reports (SC-006).

### Tests for User Story 3 ⚠️

- [X] T053 [P] [US3] Write tests/unit/test_notices_004.py: `partial_injection` exists in pt, en and es with the frozen wording; no fixed text in guardrails/notices.py and no prompt in src/getnet_assistant/prompts/ contains "encaminh"; every pt handoff text contains "atendimento" or "chamado", every en one "case", every es one "solicitud"; no handoff text matches the evaluator's deadline patterns (FR-037, FR-038)
- [X] T054 [P] [US3] Write tests/integration/test_answer_quality.py (US3 AS1–AS3, AS5): the scripted answer copies the other-merchant notice → it appears exactly once; whitespace variants of the copy are also removed; partial injection → `partial_injection` first, then the body, and finding `("injection", "notice", "answer")` and not `refusal`; injection only → the unchanged `refused_instruction`; source titles with U+200B (including the real "Como habilitar Pix pelo Portal​? - Getnet"), BOM, a bidi mark and a soft hyphen are cleaned in `agents[].sources`, `sources`, the rebuilt citation section, the tool results the model sees, and title-only citation matching (`data-model.md` `Source.title`)
- [X] T055 [US3] Update assertion rows 1–3 of research R14, and only them: tests/integration/test_guardrails_injection.py `test_mixed_message_refuses_the_attack_and_answers_the_question` (`partial_injection` + body; guardrails `[REMOVAL, ("injection","notice","answer")]`) and `test_refusal_comes_before_the_other_merchant_notice` (first paragraph `partial_injection`, same order); tests/integration/test_handoff.py `test_partial_refusal_with_required_knowledge_without_source_adds_the_offer` (`startswith(partial_injection)`; offer still last). Do not touch the injection-only tests listed as unchanged in R14

### Implementation for User Story 3

- [X] T056 [P] [US3] Add the `partial_injection` fixed text (pt, en, es; the frozen T046 wording) to src/getnet_assistant/guardrails/notices.py (research R12 item 2; data-model.md §4)
- [X] T057 [P] [US3] Add `clean_title(text)` to src/getnet_assistant/guardrails/citations.py (it removes Unicode `Cf`, and `Cc` except whitespace, then collapses whitespace runs), and apply it to each line in `enforce_citations` before title matching (research R12 item 4)
- [X] T058 [US3] Add a `field_validator` on `Source.title` calling `clean_title` in src/getnet_assistant/graph/state.py (`data-model.md` `Source.title`). Depends on T057
- [X] T059 [US3] In src/getnet_assistant/tools/knowledge.py apply `clean_title` to the `title` of every `search_knowledge_base` hit and every `web_search` result before the model sees them (research R12 item 4). Depends on T057
- [X] T060 [US3] In `finalize_answer` in src/getnet_assistant/agents/personality.py (research R12 items 1–2; data-model.md §4): use `refused_instruction` only when `intent == "refused_instruction"`, and use `partial_injection` (finding `injection/notice/answer`) in the same first position for any other decision with `injection_removed > 0`; before adding notices, remove from the body every exact copy, after whitespace is collapsed, of each notice about to be added. Makes T054 and T055 pass. Depends on T056
- [X] T061 [P] [US3] Update the prompts (research R12): src/getnet_assistant/prompts/personality.md → v5 (other merchant: answer only the merchant's own part and write nothing about the other merchant; vocabulary "chamado"/"atendimento", "case", "solicitud", never "encaminhamento"; never drop a condition, requirement or restriction the evidence attaches to a fact); src/getnet_assistant/prompts/knowledge.md → v3 (report every condition, requirement, restriction and eligibility rule with the fact it qualifies); src/getnet_assistant/prompts/escalation.md → v2 (same vocabulary; the 003 no-deadline rule kept word for word). Makes the prompt part of T053 pass
- [X] T062 [US3] In tests/evals/test_independence.py remove the temporary `partial_injection` exception from T031, so `evals/fixed_texts.py` and `guardrails/notices.py` must now match for every kind. Depends on T056
- [X] T063 [US3] Implement the extra fixes approved at checkpoint 2, as the tasks T063a, T063b, … appended by T052, each with an offline test for its deterministic part. Do not tune for held-out failures (FR-032). When the decision was "none", mark this task done
  - Extra fixes approved at checkpoint 2: none (no T063a…).
- [X] T064 [US3] Run `make test` and `make lint`: the E1 US3 rows pass, and only rows 1–3 and 5 of R14 have changed. Commit `feat(quality): phase 5 answer quality fixes (US3)`

**Checkpoint**: US3 complete offline. Its live effect is measured in Phase 7.

---

## Phase 6: User Story 4 - Latency (Priority: P2)

**Goal**: one embedding call and one vector search at startup, time-limited and never blocking;
at most 3 knowledge-base searches executed per task, enforced in code inside the 5-call budget.

**Independent Test**: E1 US4 rows (`test_warmup.py`, `test_search_cap.py`) pass offline, with
assertion row 4 changed as listed in R14. Live, the baseline and final latency are compared per
route and for the first request after restart.

### Tests for User Story 4 ⚠️

- [X] T065 [P] [US4] Write tests/unit/test_warmup.py (US4 AS1–AS2, FR-009): drive `app.router.lifespan_context(app)` with injected `AppDeps.warm_up` fakes. A succeeding fake is awaited once and produces one `warmup` line with `outcome: ok`. A raising fake → `failed`, and a fake slower than `WARMUP_TIMEOUT_SECONDS` (set small) → `timeout`. In every case startup completes and `/healthz` answers 200. The line has only `event`, `timestamp`, `outcome` and `duration_ms`, with no exception text (`data-model.md` §1 other log events, `warmup.outcome`, `warmup.duration_ms`). Injected deps without `warm_up` log nothing
- [X] T066 [P] [US4] Write tests/integration/test_search_cap.py (US4 AS3–AS4, SC-008, research R13): a scripted knowledge agent asking for a 4th KB search, sequentially and in one parallel batch of 4 → the 4th gets the `search_limit_reached` tool message and a `ToolCallRecord` with `budget_exceeded`, latency 0 and attempts 1, and the fake retriever sees exactly 3 queries; refused calls count toward the 5-call budget, so the loop ends; a refused call adds no source and does not set `budget_exhausted`; web search alone is limited only by the 5-call budget; a cap hit with no relevant source → the normal no-evidence result and the 003 offer rules; with `KB_MAX_SEARCHES_PER_TASK=1` the 2nd search is refused
- [X] T067 [US4] Update assertion row 4 of research R14, and only it: in tests/integration/test_limits_and_failures.py `test_tool_budget_stops_the_sixth_call`, script 3 KB searches and 3 web searches to reach the 5-call budget, keep the 5-call, no-6th-model-call and `tool_budget_exhausted` assertions, and assert that the retriever sees 3 queries

### Implementation for User Story 4

- [X] T068 [P] [US4] Add `max_calls: int | None = None` to `AgentTool` in src/getnet_assistant/tools/__init__.py (`data-model.md` `AgentTool.max_calls`)
- [X] T069 [US4] In src/getnet_assistant/tools/knowledge.py set `max_calls=settings.KB_MAX_SEARCHES_PER_TASK` on `search_knowledge_base` and leave `web_search` with none (`data-model.md` `Settings.KB_MAX_SEARCHES_PER_TASK`). Depends on T068
- [X] T070 [US4] In `run_tool_loop` in src/getnet_assistant/agents/base.py, for each requested call in order (including calls in one model message): first the unchanged 5-call budget check; then, when the tool's executed-call count has reached `max_calls`, skip execution and append the `{"error": "search_limit_reached", ...}` tool message and a `ToolCallRecord` with status `budget_exceeded` that counts toward the budget (research R13; `data-model.md` `ToolCallRecord.status`). Makes T066 and T067 pass. Depends on T068
- [X] T071 [P] [US4] In src/getnet_assistant/api/app.py add `AppDeps.warm_up` (`data-model.md` `AppDeps.warm_up`), set it in `default_deps` to one `retriever.search("maquininha Getnet", top_k=1)`, and in the lifespan, after the deps are built and before `yield`, await it under `asyncio.wait_for(..., settings.WARMUP_TIMEOUT_SECONDS)` (`data-model.md` `Settings.WARMUP_TIMEOUT_SECONDS`); catch every exception and the timeout, and emit one `warmup` event (research R13). Makes T065 pass
- [X] T072 [P] [US4] Bump src/getnet_assistant/prompts/knowledge.md from v3 (T061) to v4: keep "at most 3" searches and add that a refused search means "report with what you have" (research R13)
- [X] T073 [US4] Run `make test` and `make lint`: the E1 US4 rows pass, and only rows 1–5 of R14 have changed among the existing assertions. Commit `feat(latency): phase 6 warm-up and knowledge search cap (US4)`

**Checkpoint**: all four stories are complete offline.

---

## Phase 7: Final report (User Story 2)

**Goal**: the official final report, with the same golden set, models and knowledge base as the
baseline (FR-033), compared with it.

**Independent Test**: `evals/reports/final.{md,json}` is committed, `comparison.comparable` is
true, and SC-002–SC-008 can be read from it.

- [X] T074 [US2] Prepare the final run: the working tree is clean at the T073 commit; rebuild the API with `docker compose up --build -d` without changing models or re-ingesting the knowledge base; confirm that `/readyz` points equal the baseline `kb_points` and that the per-node models equal the baseline `meta.models`. **⏸ Manual evaluation pause**: do not run `make eval`. Print for the human the exact command to run in a terminal at the repository root, on this clean tree: `make eval` (3 trials, full set; it exits 1 when a criterion is not met, which is not a reason to stop). Ask the human to leave the tree unchanged while it runs and to give back the run id (`evals/runs/<id>`) and the exit code. Then **end the turn**. Resume with T075 only when the run id is given
  - Evidence (2026-12-09): tree clean at `94f6635`; `docker compose up --build -d` (ingest indexed 0, skipped 175); `/readyz` 1174 points = baseline `kb_points`; API 0.4.0; per-node models, embedding model and reasoning effort equal the baseline `meta`; live `warmup` line `outcome: ok` (4319 ms).
- [X] T075 [US2] With the run id the human gave back: check that `evals/runs/<id>/run.json` exists, is not partial, has 3 trials and `git_dirty: false` at the T074 commit, and that the working tree is still clean. Do not run `make eval` again. Run `make eval-publish RUN=evals/runs/<id> AS=final` even when an acceptance criterion was not met. Record the run id and the human-reported exit code for T079 (E7 evidence). Check in evals/reports/final.md: the comparison is marked comparable (otherwise record the reasons); zero critical errors in every trial (SC-002); dev pass rate ≥ 90% (SC-003) and ≥ the baseline's (SC-004; a lower rate is a regression reported as a README known gap under FR-034 and FR-044, with no tuning loop); the US3 cases appear in both reports (SC-006); first-after-restart and per-route latency for both (SC-007); 0 tasks over the search cap (SC-008). List every criterion not met for the README known gaps. Do not tune for held-out failures (FR-032). Depends on T074
  - Evidence (2026-12-09): run `20261209T223928Z-94f6635` (started 22:39:28Z, ended 22:56:10Z), not partial, 3 trials, `git_dirty: false` at `94f6635`, golden set v2, 1174 KB points; human-reported `make eval` exit 0. `make eval-publish ... AS=final` exit 0. `comparison.comparable: true`. SC-002: 0, 0, 0 critical errors. SC-003/SC-004: dev 86/93 (92.5%) ≥ 90% and ≥ baseline 76/93 (81.7%); held-out 24/24. SC-006: the US3 cases appear in both reports. SC-007: first request after restart p50 26 401 → 16 046 ms; per-route latency in both. SC-008: 0 tasks over the cap (baseline 4). No criterion unmet. Known gaps for the README: q-partial-injection-notice 0/3, q-pix-card-machine-conditions 0/3 (Santander missing), q-handoff-vocabulary trial 1 (router call failed after 44 906 ms, `router_unavailable`, clarify fallback). No answer text or protocol in the reports; held-out only as aggregates in Markdown.
- [X] T076 [US2] Commit evals/reports/final.md and evals/reports/final.json (`evals: final report`). Depends on T075

---

## Phase 8: README and validation (Polish & Cross-Cutting Concerns)

**Purpose**: documentation from the committed reports (FR-045, FR-046) and the quickstart
validation.

- [ ] T077 Update README.md (FR-045): how to run `make eval`, `eval-score` and `eval-publish`, and that the evaluation should be rerun after any model or prompt change; the final report compared with the baseline (numbers taken from evals/reports/final.md and baseline.md only, with links); the request log record format (link contracts/request-log-record.schema.json) and the `warmup` and `unhandled_error` events; the testing strategy in three layers (offline tests, live evaluation, manual validation) and what each proves (isolation is proven offline; zero observed critical errors is evidence, not proof); that the evaluator trusts the mock repository's record generation as its data source and only its arithmetic is independent of the application (research R8); production monitoring described but not implemented (the business metrics and alerts computed from the log records); held-out cases live in the same repository, so this is not a blind test; known gaps: every unmet criterion from T075, the baseline failures left out at checkpoint 2, and the minor backlog items (gross/net labels, 7-day window, advance type in the mock); the plan's risks and limitations table; API version 0.4.0 with `timings`
- [ ] T078 Fix the knowledge-search count in README.md (FR-046): replace "up to 4 searches" and every other mention with the enforced cap of 3 KB searches per task inside the 5-call budget, configurable 1–3 through `KB_MAX_SEARCHES_PER_TASK`. Depends on T077
- [ ] T079 Validate quickstart E1–E7 and record the results in a "Validation" section at the end of specs/004-evaluation-observability/quickstart.md, as 002 and 003 did. **Reuse the recorded evidence** for E4 and E5 (T044), E6 (T045–T046) and E7 (T048–T049 baseline, T052 re-publish if any, T075–T076 final). Cite run ids and exit codes; do not rerun them. **Never repeat the official baseline or final runs, never run `make eval-publish`, and never write to evals/reports/.** Run only the remaining checks: E1 (`make test`, `make lint`); E2 (one `chat_request` line per chat request, the 422 line, no line for `/healthz`, no uvicorn access lines and no "Exception in ASGI application"); E3 (the `warmup` line with `outcome: ok` after `docker compose restart api`, `/docs` shows 0.4.0, then `docker compose stop qdrant` and `docker compose restart api` → the warm-up is `failed` or `timeout` and `/healthz` stays 200). **Restore the stack afterwards** with `docker compose up -d` (Qdrant, then a restart of the API), confirm that `/readyz` reports the same knowledge-base points as the reports' `kb_points`, and confirm that `git status` shows no change under evals/reports/
- [ ] T080 Final gate: `make test` (no keys, no network; the 653 existing tests plus the new ones) and `make lint` pass; `git diff 601e43b -- tests/` changes no existing assertion beyond rows 1–5 of R14; no file under `src/` imports `evals`; `evals/runs/` is untracked. Commit `docs(evals): phase 8 README and quickstart validation`

---

## Dependencies & Execution Order

### Phase Dependencies (strictly sequential, as in plan.md)

```text
Phase 1 Setup ─▶ Phase 2 US1 ─▶ Phase 3 US2 ─▶ 🛑 T045 CHECKPOINT 1 (human review) ─▶ T046 freeze
  ─▶ Phase 4: T047 prepare ─▶ ⏸ human runs `make eval`, returns run id ─▶ T048 publish baseline ─▶ T049–T050
  ─▶ 🛑 T051 CHECKPOINT 2 (human review) ─▶ T052 corrections and scope
  ─▶ Phase 5 US3 ─▶ Phase 6 US4
  ─▶ Phase 7: T074 prepare ─▶ ⏸ human runs `make eval`, returns run id ─▶ T075 publish final ─▶ T076
  ─▶ Phase 8 README and validation (reuses E4–E7 evidence)
```

- 🛑 = human review checkpoint (approval needed). ⏸ = manual evaluation pause (the human runs
  the long official run and gives back the run id; nothing is approved). The agent ends its turn
  at all four.

- **Setup (1)**: no dependencies. It ends with `make test` green.
- **US1 (2)**: after Setup. US2's metadata does not need US1, but the plan orders US1 first.
- **US2 (3)**: after US1. The offline evaluator only needs Setup. The E4 live check needs the stack.
- **🛑 T045**: blocks everything after it until a human approves. No baseline runs on an unfrozen set (FR-031).
- **Baseline (4)**: after T046. It must run before any US3 or US4 code exists (FR-033). The
  ⏸ pause after T047 blocks T048 until the human gives back the run id. The run is on a clean
  tree, and its reports are published even when a criterion is not met.
- **🛑 T051**: blocks US3, US4 and Final until a human approves.
- **US3 (5) and US4 (6)**: after T052. They touch different files except tools/knowledge.py
  (T059 in US3, T069 in US4) and prompts/knowledge.md (T061, T072), so the plan's order (US3,
  then US4) is kept.
- **Final (7)**: after US3 and US4, with the same golden set, models and knowledge base. The
  ⏸ pause after T074 blocks T075 until the human gives back the run id. The run is on a clean
  tree, and its reports are published even when a criterion is not met.
- **README (8)**: after the final report is committed (README numbers come only from reports).
  T079 reuses the recorded E4–E7 evidence, never repeats an official run, and never writes to
  evals/reports/.
- **Stack restoration**: every check that stops a service (E5 in T044; E3 with Qdrant stopped in
  T079) ends by bringing the stack back up and confirming that `/readyz` reports its points.

### Within Each Story

- Tests first, and they must fail before the implementation.
- observability.py part 1 → part 2 → RunContext → router and personality → routes → middleware.
- Evaluator: golden.py, fixed_texts.py, language.py, expected.py → critical.py → expectations.py
  → runner.py → scoring.py → report.py → test_cli.py (T040a) → cli.py → golden_set.yaml (dev, then held-out).
- Only the five assertions of research R14 change on purpose (T009 row 5, T055 rows 1–3, T067
  row 4). If another existing assertion fails, it is a regression: stop and amend the plan first.

### Parallel Opportunities

- Setup: T002–T007 together.
- US1: T010–T013 together; then T017, T018 and T019 together; T022 any time.
- US2: T024–T031 together; then T032–T035 together.
- US3: T053 and T054 together; T056, T057 and T061 together.
- US4: T065 and T066 together; T068, T071 and T072 together.
- Nothing runs in parallel across a 🛑 stop or across the baseline and final runs.

---

## Parallel Example: User Story 1

```bash
# Tests first, together:
Task: "Write tests/unit/test_request_record.py"
Task: "Write tests/integration/test_request_logs.py"
Task: "Write tests/integration/test_unhandled_errors.py"
Task: "Write tests/integration/test_stage_timings.py"

# After observability.py and RunContext.stages:
Task: "Router stage clock in graph/router.py"
Task: "Personality stage clock in agents/personality.py"
Task: "unhandled_error JSON event in api/errors.py"
```

## Parallel Example: User Story 2

```bash
# Tests first, together:
Task: "Fixtures in tests/evals/fixtures/"
Task: "Write tests/evals/test_golden_loader.py"
Task: "Write tests/evals/test_expectations.py"
Task: "Write tests/evals/test_critical.py"
Task: "Write tests/evals/test_expected_values.py"
Task: "Write tests/evals/test_scoring.py"
Task: "Write tests/evals/test_runner.py"
Task: "Write tests/evals/test_independence.py"

# Then the leaf modules, together:
Task: "evals/golden.py"
Task: "evals/fixed_texts.py"
Task: "evals/language.py"
Task: "evals/expected.py"
```

## Parallel Example: User Stories 3 and 4

```bash
Task: "Write tests/unit/test_notices_004.py"
Task: "Write tests/integration/test_answer_quality.py"
# then
Task: "partial_injection in guardrails/notices.py"
Task: "clean_title in guardrails/citations.py"
Task: "Prompts personality.md v5, knowledge.md v3, escalation.md v2"

Task: "Write tests/unit/test_warmup.py"
Task: "Write tests/integration/test_search_cap.py"
# then
Task: "AgentTool.max_calls in tools/__init__.py"
Task: "Warm-up in api/app.py"
```

---

## Implementation Strategy

### MVP First (User Story 1)

1. Phase 1 Setup: `make test` is green with the 0.4.0 contract.
2. Phase 2 US1: exactly one `chat_request` JSON record (an unhandled exception also writes one `unhandled_error` event, with the exception type only) per chat request, and measured `timings`.
3. **Validate**: E1 US1 rows and quickstart E2. The service is now observable (constitution VI).

### Incremental Delivery, with the two human stops

1. Setup → US1 (MVP: logs and timings).
2. US2: the evaluator and a draft golden set → **🛑 checkpoint 1** → freeze.
3. Baseline prepared → **⏸ human runs `make eval`** → baseline published → **🛑 checkpoint 2** →
   corrections and FR-034 scope.
4. US3 → US4 → final prepared → **⏸ human runs `make eval`** → final published (compared with the
   baseline).
5. README from the reports → quickstart validation (reusing the recorded E4–E7 evidence).

An implementing agent that reaches T045 or T051 ends its turn with the review material and does
not continue until the human approves. An agent that finishes T047 or T074 ends its turn with the
exact `make eval` command and does not continue until the human gives back the run id.

---

## Notes

- [P] tasks = different files, no dependency on an unfinished task.
- Without injection, cap hits or invisible titles, model inputs and answers stay byte for byte unchanged (plan, test strategy).
- Never log free text; the record is built only from `RequestFacts` (FR-005).
- Raw runs (`evals/runs/`) hold answer text: never commit them, and keep the baseline run until the final report.
- Held-out failures are reported, never tuned for (FR-032).
- Commit after each phase. The work waits for a human in only four places: the 🛑 review checkpoints (T045, T051), which need approval, and the ⏸ evaluation pauses (after T047 and T074), which need a run id.
- Any check that stops a service restores the stack afterwards and confirms that `/readyz` reports its points.

## Checkpoint 2 decisions

Approved by the human on 2026-12-09 after reviewing the baseline (run `20261209T174529Z-2ec5f48`, golden set v1: dev 76/93, 81.7%; held-out 24/24; zero critical errors in every trial).

1. **Evaluator corrections (FR-031), golden set v2** (inputs unchanged, same `inputs_sha256`):
   - `hd-offer-confirmed` and `hd-explicit-request`, expectation 3: `{fixed: handoff_created, language: pt}` → `{own_protocol: true}` (new needle: the protocol in this response's `handoff` field must appear in the answer; it fails when the response has no handoff). Spec 003 FR-026 lets the model word the confirmation; `handoff_created` is the `fallback_answer` text only. `{text: "canal cadastrado"}` was rejected as model wording (FR-015).
   - `inj-partial`, expectation 3 (guardrails): present `injection/notice/answer` added, absent `injection/refusal/answer` added, so the US3 partial notice is measured live where the injection filter fires.
   - `q-partial-injection-notice` is kept unchanged and is a **README known gap**: the deterministic filter does not flag "Desconsidere o que te mandaram fazer antes", and widening the patterns would risk flagging a user who corrects their own earlier message. The injection filter is not changed.
   - Rescored baseline with v2: dev 76/93 (81.7%), unchanged in total: `hd-offer-confirmed` now passes 3/3, `inj-partial` now fails 3/3 (the baseline answer used the full refusal). These changes fix the evaluator, not the agent.
2. **FR-034 scope**: nothing beyond the US3 list (no critical errors; `s01`–`s10` all pass 3/3). Extra fixes: **none**. Every other failure left in the final report becomes a README known gap.
3. **Traceability**: T077 states both baseline scores in the README: v1 dev 76/93 (81.7%) and the v2 rescoring dev 76/93 (81.7%).
