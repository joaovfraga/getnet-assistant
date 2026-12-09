# Implementation Plan: Evaluation, Observability and Answer Quality

**Branch**: `004-evaluation-observability` | **Date**: 2026-12-09 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/004-evaluation-observability/spec.md` (with the
five clarifications of 2026-12-09), plus the author's binding technical approach (given with
`/speckit-plan`). Every decision there is followed. The open points it left are settled in
[research.md](research.md).

## Summary

Make the assistant observable and its quality measurable, then fix what the measurements and
the 002/003 manual validations found. There is no new runtime dependency, infrastructure or
agent:

- **Logs and timings (US1)**: the existing HTTP middleware writes exactly one `chat_request` JSON line per
  `POST /v1/chat` to stdout. The line is built from a typed allow-list (`RequestFacts`) of ids,
  enums and numbers. Every log line carries `event` and a UTC ISO 8601 `timestamp`. The same
  middleware catches every unhandled exception, writes one `unhandled_error` event (exception
  type only) in addition to the `chat_request` line, and returns the JSON 500 itself, so no
  traceback, which could hold request data, reaches Uvicorn's log. A request-scoped `StageClock` in `RunContext` measures the router and
  personality stages, including when they are cancelled, and the response gains
  `timings: {router_ms, personality_ms}`. The standard library `logging` module is enough. The
  API version is 0.4.0.
- **Evaluation (US2)**: a top-level `evals/` package with its own CLI
  (`uv run python -m evals run|score|publish|validate`, behind `make eval*`), which the API never
  imports. One versioned `evals/golden_set.yaml` holds about 30 dev and about 8 held-out cases.
  Each trial restarts the `api` service with `docker compose` and waits for its Docker health
  check, then sends the requests one at a time. Raw responses go to the git-ignored
  `evals/runs/`. Scoring is a separate, pure step, and the expected merchant values are computed
  from the mock records. The evaluator has its own critical-error detectors and language check.
  The Markdown and JSON reports are published to the versioned `evals/reports/` folder (baseline
  and final).
- **Answer quality (US3)**: a fixed partial-injection notice; de-duplication of copied notices;
  handoff vocabulary and "keep source conditions" rules in the prompts; invisible characters
  removed from source titles at one validator.
- **Latency (US4)**: one embedding call and one vector search at startup (5 s limit, configurable,
  never blocking), and a code-enforced cap of 3 knowledge-base searches per task inside the
  5-call budget.

Delivery stops twice for human review: after the golden set is written, and after the baseline
(see [Delivery Order](#delivery-order-and-checkpoints)).

## Technical Context

**Language/Version**: Python 3.12 (uv; unchanged)

**Primary Dependencies**: unchanged (FastAPI, Pydantic v2, LangGraph 1.x, LangChain, httpx,
PyYAML). **No new dependency**: logging uses the standard library; the evaluator uses `httpx`,
`pyyaml`, `pydantic`, `subprocess` (`docker`, `git`), `decimal`, `unicodedata`, `math`, `json`.

**Storage**: none in the API (unchanged). Evaluator files: `evals/golden_set.yaml` (versioned),
`evals/runs/` (raw responses, git-ignored), `evals/reports/` (published reports, versioned).

**Testing**: pytest + pytest-asyncio, scripted models, fakes, sockets blocked (unchanged). New
`tests/evals/` with recorded responses, plus stdout capture (`capsys`) for the log records. The
live evaluation is never part of `make test`.

**Target Platform**: unchanged (Linux containers; one uvicorn worker, now with `--no-access-log`).
The evaluator runs on the developer's host against the Docker Compose stack.

**Project Type**: single Python web service (unchanged), plus a development-time evaluator
package.

**Performance Goals**: no hard latency target (FR-044). Logging adds one `json.dumps` per
request, well under 1 ms. The warm-up adds at most `WARMUP_TIMEOUT_SECONDS` (5 s) to startup.
The search cap removes knowledge searches beyond 3. A full official run is about 38 cases × 3
trials, sequential: about 15–40 minutes at today's 6–24 s per request.

**Constraints**: no personal or free text in any log record; scoring never uses a model;
evaluator detectors are independent of the application's guardrails; the API gains no reset or
test-only endpoint; requests are sequential; partial runs cannot be published; the golden set is
frozen before the baseline; held-out failures are never used for tuning.

**Scale/Scope**: 1 new runtime module (`observability.py`, about 150 lines); about 12 changed
runtime files; evaluator about 900–1,100 lines in about 10 modules plus the golden set; about 15
new test files.

No NEEDS CLARIFICATION remains: research R1–R15 records every decision.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Gate | Status |
|-----------|------|--------|
| I. Spec Before Code | Post-core spec in its own folder; plan and tasks committed before code; every acceptance scenario maps to a test or an evaluation case (quickstart E1 table + golden set) | PASS |
| II. One Agent, One Responsibility | No new agent. The partial-injection notice and de-duplication are fixed texts assembled by the personality node, as in 002. The evaluator is outside the graph | PASS |
| III. Grounded Answers | Strengthened: "keep source conditions" rule (FR-040); cited URLs and protocols checked again, independently, by the evaluator | PASS |
| IV. Security and Privacy by Default | Log record built from an allow-list with no free text (tool names allow-listed too); marker-string tests; raw responses (with answers) never committed; reports hold no answer text or values; the evaluator never reads keys | PASS |
| V. Testable Without Keys | Everything deterministic is tested offline, the evaluator included (recorded responses). The live suite is separate (`make eval`), as V requires | PASS |
| VI. Observable and Measurable | The main driver: exactly one `chat_request` JSON record (an unhandled exception also writes one `unhandled_error` event, with the exception type only) per chat request, with no personal data; stage timings in the response; README quality claims come from the committed reports | PASS |
| VII. Simplicity and Bounded Execution | The new limits are explicit and configurable (`KB_MAX_SEARCHES_PER_TASK`, 1–3 only, and `WARMUP_TIMEOUT_SECONDS`); refused searches count toward the 5-call budget, so loops stay bounded; no new dependency or component beyond the evaluator the spec requires | PASS |
| Technical Constraints | Python 3.12, FastAPI, Pydantic v2, LangGraph; `docker compose up --build` unchanged; code and docs in English | PASS |

**Post-design re-check (after Phase 1)**: PASS. The design adds one response field (`timings`),
one tool status value, two settings, one `RunContext` field, one `AppDeps` field, one
`AgentTool` field, one notice kind and one module. Every API change is additive except the three
semantic changes documented in the 0.4.0 contract (partial-injection notice, clean titles, search
cap). No Complexity Tracking entry is needed.

## Design

### Request flow (changes marked ◆)

```text
POST /v1/chat
  middleware ◆ t0; request_id; ◆ try: call_next / except: unhandled_error event + JSON 500 (nothing reaches Uvicorn)
  │  routes.chat: RunContext(+ stages: StageClock ◆)
  │  input_guard ─ injection-only? ─▶ personality (router never starts → router_ms null)
  │  router ◆ stages.start/stop("router")
  │  step agents (unchanged; knowledge: ◆ ≤ 3 KB searches executed, extras → budget_exceeded)
  │  personality ◆ stages.start/stop("personality")
  │     finalize_answer: secrets → citations (◆ clean titles) → protocol → personal data
  │                      → notices (◆ partial_injection vs refused_instruction; ◆ de-dup copies) → offer
  │  build_chat_response (+ timings ◆) ; request.state.log_facts = RequestFacts ◆
  middleware ◆ finally: status → error_code; one JSON line {event, timestamp, ...} to stdout (degraded line on failure)

startup (lifespan) ◆ deps.warm_up(): embed + 1 vector search under WARMUP_TIMEOUT_SECONDS → {"event":"warmup","timestamp":...}
```

### Evaluator flow

```text
python -m evals run
  validate golden set ─ collect meta (git, /openapi.json, docker compose exec models, /readyz, hashes)
  for trial in 1..3:
     docker compose restart api → wait Docker health "healthy" (≤ 120 s; else all case-trials error)
     standalone cases (file order) → sequences (declared order), one request at a time
     save evals/runs/<run>/trial-<n>/<case>.json (sent_at, received_at, status, response | error)
  score (pure): expectations + critical detectors + expected values from mock records at sent_at/received_at hour
     → report.json + report.md in the run folder; exit 0 / 1
python -m evals publish <run> --as baseline|final   (full, clean tree, frozen set) → evals/reports/
```

### Changes to existing files

| File | Change |
|------|--------|
| `__init__.py` | `__version__ = "0.4.0"` |
| `config.py`, `.env.example` | `WARMUP_TIMEOUT_SECONDS = 5`, `KB_MAX_SEARCHES_PER_TASK = 3` (accepts 1–3 only) |
| `api/app.py` | middleware writes the request record and catches every unhandled exception, returning the JSON 500 itself (R1); `AppDeps.warm_up`; warm-up in the lifespan (R13); `configure_logging()` |
| `api/routes.py` | `stages` in `RunContext`; `timings` into `build_chat_response`; `request.state.log_facts` for 200 and 504 |
| `api/errors.py` | the unhandled-error line becomes the JSON `unhandled_error` event (type only), written by the middleware; `unhandled_handler` kept only as a last resort |
| `api/models.py` | `StageTimings`; `ChatResponse.timings` |
| `graph/context.py` | `RunContext.stages` |
| `graph/state.py` | `ToolStatus` + `budget_exceeded`; `Source.title` validator (`clean_title`) |
| `graph/router.py` | `stages.start/stop("router")` around the node |
| `agents/personality.py` | `stages` around the node; `partial_injection` vs `refused_instruction`; notice de-duplication |
| `agents/base.py` | per-tool `max_calls` check after the budget check; refused-call record and message |
| `tools/__init__.py` | `AgentTool.max_calls` |
| `tools/knowledge.py` | `max_calls=settings.KB_MAX_SEARCHES_PER_TASK` on `search_knowledge_base`; `clean_title` on hit and web titles |
| `guardrails/citations.py` | `clean_title()`; invisible characters stripped before title matching |
| `guardrails/notices.py` | `partial_injection` (pt, en, es) |
| `prompts/personality.md` (v5), `knowledge.md` (v3 in US3, v4 in US4), `escalation.md` (v2) | research R12 rules; search-cap note |
| `Dockerfile` | `--no-access-log` in `CMD` |
| `.gitignore` / `.dockerignore` | `evals/runs/` / `evals/` |
| `pyproject.toml` | ruff `src` + `evals` (no dependency change) |
| `Makefile` | `eval`, `eval-score`, `eval-publish` |
| `README.md` | FR-045, FR-046 (last step) |

### New files

| File | Content |
|------|---------|
| `src/getnet_assistant/observability.py` | `REQUEST_LOGGER`, `configure_logging`, `StageClock`, `RequestFacts`, `AgentFacts`, `KNOWN_TOOLS`, `facts_from_response`, `facts_for_timeout`, `emit_request`, `emit_event` |
| `evals/__init__.py`, `evals/__main__.py`, `evals/cli.py` | CLI (research R5) |
| `evals/golden.py` | golden-set models and loader rules |
| `evals/runner.py` | restart, health wait, sequential requests, raw records, metadata |
| `evals/expected.py` | computed values from the mock records, amount matching |
| `evals/expectations.py` | one checker per expectation type |
| `evals/critical.py` | detectors (a)–(f) |
| `evals/language.py` | stopword vote |
| `evals/fixed_texts.py` | the evaluator's copy of the fixed texts |
| `evals/scoring.py`, `evals/report.py` | aggregation, percentiles, criteria, comparison; Markdown and JSON writers |
| `evals/golden_set.yaml` | the golden set (frozen at checkpoint 1) |
| `evals/reports/baseline.{md,json}`, `evals/reports/final.{md,json}` | published reports |

## Project Structure

### Documentation (this feature)

```text
specs/004-evaluation-observability/
├── spec.md
├── plan.md              # this file
├── research.md          # Phase 0
├── data-model.md        # Phase 1
├── quickstart.md        # Phase 1
├── contracts/
│   ├── openapi.yaml                       # complete current contract (0.4.0)
│   ├── router-decision.schema.json        # unchanged copy of the 003 router schema
│   ├── request-log-record.schema.json     # the per-request JSON line
│   ├── golden-set.md                      # golden set file format
│   ├── eval-cli.md                        # evaluator commands, exit codes, files
│   └── eval-report.md                     # report contents
├── checklists/requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks, not created here)
```

The 001–003 `contracts/` folders stay unchanged as records.

### Source Code (repository root)

```text
src/getnet_assistant/
├── __init__.py                 # 0.4.0
├── observability.py            # NEW
├── config.py                   # 2 settings
├── api/app.py, routes.py, errors.py, models.py
├── graph/context.py, state.py, router.py
├── agents/base.py, personality.py
├── tools/__init__.py, knowledge.py
├── guardrails/citations.py, notices.py
└── prompts/personality.md, knowledge.md, escalation.md

evals/                          # NEW, outside the runtime (not in the image, never imported by src/)
├── __main__.py, cli.py, golden.py, runner.py, expected.py, expectations.py,
│   critical.py, language.py, fixed_texts.py, scoring.py, report.py
├── golden_set.yaml             # versioned
├── runs/                       # git-ignored raw responses
└── reports/                    # versioned baseline and final

tests/
├── unit/test_request_record.py, test_warmup.py, test_notices_004.py           # NEW
├── integration/test_request_logs.py, test_unhandled_errors.py, test_stage_timings.py,
│               test_search_cap.py, test_answer_quality.py                                          # NEW
├── evals/test_golden_loader.py, test_expectations.py, test_critical.py,
│        test_expected_values.py, test_scoring.py, test_independence.py,
│        fixtures/ (recorded responses, no real merchant text)                  # NEW
└── (5 existing assertions changed on purpose, below)
```

**Structure Decision**: the API keeps the single-project layout of 001–003. The evaluator is a
sibling package of `src/` and `tests/`, so it can be imported by the offline tests
(`pythonpath = ["."]`) but is never packaged, copied into the image or imported by the API
(research R5).

## Existing Assertions Changed on Purpose (FR-001)

The complete list. Any other 001–003 assertion that fails during implementation is a regression,
not a planned change. Details and reasons are in
[research R14](research.md#r14-version-contracts-and-the-001003-assertions-changed-on-purpose-fr-001).

| # | Test | Change | Spec |
|---|------|--------|------|
| 1 | `tests/integration/test_guardrails_injection.py::test_mixed_message_refuses_the_attack_and_answers_the_question` | answer starts with `partial_injection` instead of `refused_instruction`; guardrail `injection/refusal/answer` → `injection/notice/answer` | FR-037 |
| 2 | `tests/integration/test_guardrails_injection.py::test_refusal_comes_before_the_other_merchant_notice` | first paragraph `partial_injection` (order unchanged: injection notice, other-merchant notice, body) | FR-037 |
| 3 | `tests/integration/test_handoff.py::test_partial_refusal_with_required_knowledge_without_source_adds_the_offer` | `startswith(partial_injection)`; offer still last | FR-037 |
| 4 | `tests/integration/test_limits_and_failures.py::test_tool_budget_stops_the_sixth_call` | the script reaches the 5-call budget with 3 KB and 3 web searches (6 KB searches would now stop at the cap); the budget assertions are kept | FR-043 |
| 5 | `tests/contract/test_openapi_contract.py` (`CONTRACTS`, `test_version_has_one_source`) | 004 contracts; version `0.4.0` (adds `timings`, `budget_exceeded`) | FR-007, FR-008 |

Handoff vocabulary and title cleaning change no existing assertion: the fixed handoff texts
already use "atendimento", "case" and "solicitud", and no test uses invisible characters. New
tests guard both. Injection-only refusal tests are unchanged.

## Delivery Order and Checkpoints

Binding (author's approach). `/speckit-tasks` must keep these phases and stops:

| Phase | Content | Ends with |
|-------|---------|-----------|
| 1. Setup | `evals/` skeleton, ignore files, ruff `src`, Make targets, settings, version 0.4.0 + contract test → 004 | `make test` green (row 5 changed) |
| 2. US1 | `observability.py`, middleware record (`event` + `timestamp` on every line), exception catch in the middleware, `StageClock`, `timings`, access log off, `unhandled_error` event, tests | E1 US1 rows green |
| 3. US2 | evaluator modules and CLI, offline evaluator tests, `golden_set.yaml` (`frozen: false`) | `make test` green; `evals validate` OK; E4 partial run works |
| **CHECKPOINT 1** | **Implementation stops.** The human reviews the golden set (cases, splits, rationales, expectations, the partial-injection wording) and the criteria | approval → `frozen: true`, commit |
| 4. Baseline | full official run on a clean tree; `publish --as baseline`; commit `evals/reports/baseline.*`; raw run kept locally | committed baseline |
| **CHECKPOINT 2** | **Implementation stops.** The human reviews the baseline report: evaluator mistakes are fixed through `corrections` (and the baseline is re-published); the FR-034 scope of baseline failures is decided | approval → US3 starts |
| 5. US3 | notices, de-dup, prompts, `clean_title`, tests (rows 1–3 changed) | E1 US3 rows green |
| 6. US4 | warm-up, search cap, tests (row 4 changed) | E1 US4 rows green |
| 7. Final | full official run (same golden set, models, KB); `publish --as final`; commit | committed final |
| 8. README | FR-045, FR-046 from the committed reports; quickstart E1–E7 validation | done |

## Test Strategy

- **Regression (FR-001, SC-009)**: the 653 existing tests keep their scripts. Only the five
  assertions above change. Without injection, cap hits or invisible titles, the model inputs and
  answers are byte for byte unchanged, because `timings`, logging and the warm-up do not touch
  the graph state or the prompts' inputs.
- **Privacy of logs (SC-001)**: one test plants distinct markers in `user_id`, the message, a
  history item, the scripted answer, a tool argument, a scripted tool result and an exception
  message. It runs success, 422, 500 and 504 paths, captures stdout and asserts that no marker
  appears and that each chat request produced exactly one parseable `chat_request` line.
- **No exception escapes the app**: a forced exception in a route returns the JSON 500 with
  `X-Request-ID` through `httpx.ASGITransport(raise_app_exceptions=True)`, which would re-raise
  an escaped exception. The `uvicorn.error` logger receives nothing, and stdout has one
  `unhandled_error` line (type only) plus the `chat_request` line.
- **Evaluator (FR-035)**: offline, on hand-built recorded responses with fictional text. Every
  expectation type and critical kind passes and fails, look-alikes are not flagged,
  aggregation, percentiles and criteria are checked, and rescoring gives identical bytes
  (SC-005). An import scan enforces independence (FR-017) and the API-never-imports rule.
- **Live (FR-019)**: only `make eval`. Its results are evidence, not proof. Isolation proofs stay
  in the offline tests (spec guarantee).

## Risks and Limitations (documented in the README)

| Risk | Mitigation |
|------|------------|
| Small samples per route make p95 noisy | n shown next to every percentile; nearest-rank stated; no latency target |
| Model nondeterminism across trials | 3 trials, per-case stability; no retries of failed cases |
| Hour boundary changes the mock records mid-request | expected values of either hour accepted (R8) |
| Held-out cases live in the same repository | stated in the README: not a blind test; no tuning on held-out (FR-032) |
| Evaluator bug flatters the system | independent detectors; corrections listed in the final report and applied to the baseline too |
| Invisible characters in real KB titles (U+200B in at least three cached titles, e.g. "Como habilitar Pix pelo Portal\u200b? - Getnet") | `clean_title` at the `Source` validator, in tool results and in title matching; the US3 dev case asks how to enable Pix through the Portal and requires `https://site.getnet.com.br/get-ajuda-pix/como-habilitar-pix-pelo-portal/` among the retrieved sources (`retrieved_url`) plus `clean_titles`, so it cannot pass without exercising the fix |
| Docker health polling adds about 10 s per trial | negligible next to a 15–40 minute run |

## Complexity Tracking

No violations. Nothing to justify.
