---

description: "Task list for 001-core-orchestration, ordered for the focused core session (60-minute reference)"
---

# Tasks: Core Multi-Agent Orchestration

**Input**: Design documents from `/specs/001-core-orchestration/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md

**Tests**: REQUIRED. FR-024, constitution Principles I and V, and planning-input §9 require
integration tests for the ten scenarios and the edge cases, plus unit tests for validators, dates,
password removal and the chunker. Every test task sits in the phase of the story it verifies,
directly before the code that makes it pass. Tests run with no keys and no network.

**Organization**: the order follows the focused core session, not only story priority:

1. Setup and Foundational (shared by every story).
2. **Vertical slice**: scenario 3 (US2), then scenario 5 (US4), then scenario 1 (US1), then the
   Docker stack (US3) so the system runs end to end.
3. The remaining stories (US5, US6) and the remaining acceptance scenarios of US2, US4 and US1.
4. Mandatory cross-cutting requirements (validation errors, clarify, limits, fallbacks).
5. Core close-out (README, quickstart validation, tag `v0.1-core`).

Nothing post-core is in this file. Post-core work gets its own spec (Principle I).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: the user story the task serves (US1–US6, see spec.md)
- Paths are relative to the repository root. The package lives in `src/getnet_assistant/`.
- "`data-model.md` `Entity.field`" cites the canonical definition of a constrained field; the
  rules are not repeated here.

## Session time box (targets, not limits)

| Phases | Target | Running total |
|--------|--------|---------------|
| 1 Setup + 2 Foundational (+ T054, T055 and Qdrant started early) | 12 min | 12 |
| 3 Slice: scenario 3 (US2) | 14 min | 26 |
| 4 Slice: scenario 5 (US4) | 6 min | 32 |
| 5 Slice: scenario 1 (US1) | 10 min | 42 |
| 6 Runnable stack (US3) + 7–12 remaining stories and requirements | 11 min | 53 |
| 13 Close-out: validation, README, commit and tag (**protected**) | 7 min | 60 |

Aim to reserve about 7 minutes for final validation and close-out. The 60-minute reference is a
planning target, not a hard deadline. Complete and validate all mandatory core requirements before
creating the `v0.1-core` tag.

If the session runs late, keep the order: a runnable system that passes scenarios 3, 5 and 1
beats more scenarios that do not run. Never skip Phase 12 tasks to add anything outside this file.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: project initialization

- [X] T001 Create the package and test layout from plan.md "Source Code": `src/getnet_assistant/__init__.py` and empty `__init__.py` files in `api/`, `graph/`, `agents/`, `tools/`, `rag/`, `backend/`, `prompts/`; `tests/fakes/__init__.py`, `tests/unit/`, `tests/integration/`, `tests/contract/`; `data/mock/`
- [X] T002 Write `pyproject.toml` with the dependency pins and constraints of research.md §R1 (Python `>=3.12,<3.13`, src layout, dev group pytest/pytest-asyncio/ruff, `[tool.pytest.ini_options]` with `asyncio_mode = "auto"` and `testpaths = ["tests"]`, `[tool.ruff]` line length 100), then run `uv lock` to produce `uv.lock`
- [X] T003 [P] Update the existing `.gitignore` without removing any current entry (it already ignores `.env`, `.claude/settings.local.json`, `data/cache/`, Python and Node artifacts; add only what is missing) and write `.env.example` with every variable of `data-model.md` §5 and its default, keys left empty (FR-023)
- [X] T004 [P] Write `Makefile` with targets `up` (`docker compose up --build`), `down`, `ingest` (`docker compose run --rm ingest`), `test` (`uv run pytest`), `lint` (`uv run ruff check . && uv run ruff format --check .`)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: typed contracts, runtime limits, dependency injection and test doubles used by every story

**⚠️ CRITICAL**: no story work starts before this phase is done

- [X] T005 [P] Implement `Settings` (pydantic-settings) and a cached `get_settings()` in `src/getnet_assistant/config.py`, one field per variable of `data-model.md` §5; add a startup validator for `data-model.md` `Settings.PERSONALITY_RESERVE_SECONDS`; honor `Settings.OPENAI_API_KEY` (required at runtime only), `Settings.TAVILY_API_KEY` (empty ⇒ web search unavailable) and `Settings.MAX_RETRIES` (transient errors only); `OPENAI_API_KEY` optional at load time so tests run without keys
- [X] T006 [P] Implement `SAO_PAULO = ZoneInfo("America/Sao_Paulo")`, `now()`, `today(now)`, `yesterday(now)`, `tomorrow(now)` and `add_business_days(d, n)` (weekends skipped, holidays ignored per research.md §R10) in `src/getnet_assistant/clock.py`
- [X] T007 [P] Write unit tests for relative dates in `tests/unit/test_clock.py`: yesterday/tomorrow across a UTC midnight that is still the previous day in São Paulo, Monday → Friday business-day rollover, Friday + 1 business day → Monday (FR-015)
- [X] T008 [P] Implement the graph contracts in `src/getnet_assistant/graph/state.py`: `AgentName`, `Language`, `SourceSite`; `AgentTask` (`data-model.md` `AgentTask.agent`, `AgentTask.task`, `AgentTask.required`); `RoutePlan` with a `model_validator` (`data-model.md` `RoutePlan.steps`, `RoutePlan.tasks`); `RouterDecision` with its validator (`data-model.md` `RouterDecision.action`, `RouterDecision.language`, `RouterDecision.plan`, `RouterDecision.missing_information`); `Source` (`data-model.md` `Source.url`, `Source.source_site`); `ToolCallRecord` (`data-model.md` `ToolCallRecord.status`, `ToolCallRecord.arguments`, `ToolCallRecord.attempts`); `TokenUsage` with `__add__`; `AgentResult` (`data-model.md` `AgentResult.step`, `AgentResult.status`, `AgentResult.content`, `AgentResult.sources`, `AgentResult.error`); `MerchantContext` (`data-model.md` `MerchantContext.exists`, `MerchantContext.account_status`, `MerchantContext.country`); `GraphState` TypedDict (`data-model.md` `GraphState.now`, `GraphState.step_index`, `GraphState.findings` with the `operator.add` reducer); and `mask_pii(value)` for CPF, CNPJ and card-number patterns
- [X] T009 [P] Write unit tests for the validators in `tests/unit/test_state_validators.py`: 0 or 3 steps, an empty step, an agent repeated across steps, a task for an agent outside `steps`, a missing task, `execute` without `plan`, `clarify` without `missing_information`, a valid 2-step plan; and `mask_pii` on synthetic CPF/CNPJ/card numbers
- [X] T010 [P] Implement `RunContext` (frozen dataclass: `settings`, `models` mapping per node name, `retriever`, `web_search`, `repository`, `clock`, `deadline`, `user_id`) in `src/getnet_assistant/graph/context.py` per research.md §R7
- [X] T011 [P] Implement `call_with_limits(fn, *, deadline, timeout, retries)` and `is_transient(exc)` in `src/getnet_assistant/graph/limits.py` per research.md §R6 (timeout = min(per-call, time left − margin), jittered backoff, retry only transient errors, no retry when time left is below the per-call floor; returns result plus attempts and latency)
- [X] T012 [P] Write unit tests for the limits helper in `tests/unit/test_limits.py` with fake async callables: timeout raised, transient error retried up to `retries`, non-transient error not retried, no retry started past the deadline, attempts counted
- [X] T013 [P] Define the `Retriever` protocol and `KbHit` type (protocol only; the Qdrant implementation comes in US1) in `src/getnet_assistant/rag/retriever.py`, and the `WebSearch` protocol in `src/getnet_assistant/tools/web.py`
- [X] T014 [P] Implement `load_prompt(name) -> Prompt(text, version)` in `src/getnet_assistant/prompts/__init__.py`: reads `<name>.md`, parses the `version:` front matter, caches per name
- [X] T015 [P] Implement `ScriptedChatModel(BaseChatModel)` in `tests/fakes/scripted_model.py` per research.md §R7: per-instance queue of scripted outputs (`AIMessage` with or without `tool_calls`, a pydantic object for `with_structured_output`, or an exception to raise), `bind_tools` and `with_structured_output` returning scripted runnables, every input recorded in `.calls`, fixed `usage_metadata`
- [X] T016 [P] Implement `FakeRetriever` in `tests/fakes/fake_retriever.py` with in-memory chunks that mirror the real content listed in plan.md "Implementation Notes" (ADQ 1-18 and ADQ 4-91 error-table rows from the Get Lite manual, crediário "até 48x" plus the issuer footnote, Pix key / domicílio bancário FAQ, Link de Pagamento via WhatsApp FAQ, antecipação FAQ, Get Clássica and Get Smart product page sections); keyword match with configurable scores, an `unavailable` mode that raises, and a recorded query log
- [X] T017 [P] Implement `FakeWebSearch` in `tests/fakes/fake_web_search.py`: scripted results with `retrieved_at` from the frozen clock, or `unavailable`; records queries
- [X] T018 [P] Implement the API models in `src/getnet_assistant/api/models.py`: `ChatRequest` (`data-model.md` `ChatRequest.message`, `ChatRequest.user_id`, `extra="forbid"`); `ChatResponse` (`data-model.md` `ChatResponse.request_id`, `ChatResponse.trace_id`, `ChatResponse.language`, `ChatResponse.answer_origin`, `ChatResponse.agents`, `ChatResponse.sources`); `DecisionView`, `AgentReport` and `ErrorResponse` (`data-model.md` `ErrorResponse.error.code`); helper `build_chat_response(state, request_id, trace_id, latency_ms)` that dedups sources by URL, sums usage and masks tool arguments with `mask_pii`
- [X] T019 [P] Implement `tests/conftest.py`: autouse socket block, frozen clock fixture `2026-12-07T10:00:00-03:00`, `settings` fixture with test-safe limits, and `tests/fakes/contract.py` with `assert_chat_response(body)` (validates through `ChatResponse` and checks `request_id` equals the `X-Request-ID` header)

**Checkpoint**: `make test` runs the unit tests green with no keys and no network

**Infrastructure early (execution order)**: right after this phase, do T054 (Dockerfile) and T055
(`docker-compose.yml`); they only need `pyproject.toml` and `uv.lock`. Then run
`docker compose up -d qdrant` so Qdrant is ready for Phase 5. In Phase 5, start the first ingestion
(`docker compose run --rm ingest` or `uv run python -m getnet_assistant.rag.ingest`) in the
background as soon as T049 is done, and keep working while it runs.

---

## Phase 3: User Story 2 slice — scenario 3 end to end (Priority: P1) 🎯 MVP

**Goal**: the full request path (API → router → customer_support → advance → personality → response) works for "When will the money from yesterday's sales be deposited?"

**Independent Test**: `uv run pytest tests/integration/test_scenario_03_receivables.py` — plan `[[customer_support]]`, `get_receivables_schedule(start_date=end_date=2026-12-06)`, `advance` once, the answer built from `cliente1988`'s data, response contract valid

### Tests for the scenario 3 slice

- [X] T020 [US2] Write the integration test `tests/integration/test_scenario_03_receivables.py`: scripted router plan `[[customer_support]]`, scripted support tool call `get_receivables_schedule` with yesterday's date, scripted personality answer; assert decision and steps, the recorded tool call and arguments, that the tool result passed to the model holds net per payment method for `cliente1988`, that the personality input contains the findings, `advance` ran once, and `assert_chat_response`
- [X] T021 [P] [US2] Write unit tests for the support tools in `tests/unit/test_support_tools.py`: `user_id` absent from every tool schema; range over 90 days, `end < start`, and `end > today` with `date_basis="sale_date"` ⇒ `invalid_arguments`; `date_basis="expected_date"` accepts future end dates; CNPJ masked in `get_merchant_profile`; unknown merchant ⇒ `not_found`; another merchant's terminal id ⇒ `not_found`

### Implementation for the scenario 3 slice

- [X] T022 [P] [US2] Implement the `MerchantRepository` protocol, `NotFound` and the entities in `src/getnet_assistant/backend/repository.py`: `MerchantProfile` (`data-model.md` `MerchantProfile.cnpj`, `MerchantProfile.receivables_plan`, `MerchantProfile.pix_enabled`, `MerchantProfile.deposit_accounts`, `DepositAccount.account_last4`), `Terminal` (`data-model.md` `Terminal.model`, `Terminal.serial_last4`, `Terminal.connection`, `Terminal.signal`, `Terminal.recent_errors`), `Sale` (`data-model.md` `Sale.amount`, `Sale.payment_method`, `Sale.card_last4`, `Sale.status`, `Sale.decline_origin`), `Receivable` (`data-model.md` `Receivable.sale_date`, `Receivable.expected_date`, `Receivable.net`, `Receivable.status`)
- [X] T023 [P] [US2] Write `data/mock/merchants.json` with the four merchants of `data-model.md` §4 "Seeded merchants" (static profiles, terminals with error offsets relative to now, sales patterns per day and method, the declined-sale definitions); synthetic CNPJs only
- [X] T024 [US2] Implement the seeded generator in `src/getnet_assistant/backend/generator.py`: sales for `now − 90 days … now` with `random.Random(seed)` from the patterns (every day for `cliente1988`, no weekend sales for `cliente2002`), the fixed declined sales, and receivables per `data-model.md` `Receivable.expected_date` and `Receivable.status` (settlement rule, `advanced` for `cliente3003`); same date ⇒ same data (FR-016)
- [X] T025 [US2] Implement `JsonMerchantRepository(path, now, seed=1988)` in `src/getnet_assistant/backend/json_repository.py`: loads the JSON, generates data at construction, every method filters by the `user_id` argument and returns `NotFound` for an unknown merchant, `get_context` returns `MerchantContext`
- [X] T026 [US2] Implement `build_support_tools(user_id, repository, clock, settings)` in `src/getnet_assistant/tools/customer_support.py`: the four tools of `data-model.md` §4 "Customer support tools" (including the `start_date`/`end_date` rules of `get_sales_statement` and `get_receivables_schedule`, and `get_receivables_schedule.date_basis` with its default and future end dates) with `user_id` closed over (never a parameter), validation returning `invalid_arguments` messages the model can correct, JSON results with masked CNPJ and card `last4` only, receivables totals of net per payment method and expected date
- [X] T027 [P] [US2] Implement `run_tool_loop(model, tools, system_prompt, task, prior_findings, ctx, agent, step)` and findings formatting in `src/getnet_assistant/agents/base.py` per plan.md "Specialist loop": every tool call through `call_with_limits` and recorded as `ToolCallRecord`; stop at `MAX_TOOL_CALLS_PER_AGENT` with status `partial` and error `tool_budget_exhausted`; specialist deadline = `deadline − PERSONALITY_RESERVE_SECONDS`; tool outputs and prior findings wrapped in `<retrieved_content>` and declared as data; sources collected from tool outputs only; usage summed; returns `AgentResult` and never raises (`failed` on any exception)
- [X] T028 [US2] Implement the `customer_support` node in `src/getnet_assistant/agents/customer_support.py` and its prompt `src/getnet_assistant/prompts/customer_support.md` (front matter `version: 1`; today's date in São Paulo, relative-date resolution, use only tool data, never ask for or accept another merchant's id, return facts not prose); status per `data-model.md` `AgentResult.status` customer_support rules
- [X] T029 [P] [US2] Implement the `router` node and `guess_language()` in `src/getnet_assistant/graph/router.py` and the prompt `src/getnet_assistant/prompts/router.md` (version, today's date and time zone, merchant context exists/status, rules for 1 vs 2 steps and the smallest agent set, one example per challenge scenario and one clarify example): loads `merchant_context` from the repository, calls the model with `with_structured_output(RouterDecision, method="json_schema", strict=True)` through `call_with_limits`, retries once with the validation error appended, then returns the clarify fallback decision of `data-model.md` §2; sets `step_index=0` and `router_usage`
- [X] T030 [P] [US2] Implement the `dispatch` edge function and the `advance` node in `src/getnet_assistant/graph/dispatch.py` per `data-model.md` §2 "State transitions"
- [X] T031 [P] [US2] Implement the `personality` node with the deterministic fallback in `src/getnet_assistant/agents/personality.py` and the prompt `src/getnet_assistant/prompts/personality.md` (version; write in `decision.language`; Getnet tone; cite used sources; state retrieval time of web facts; say what could not be checked; official channels only from evidence; never expose reasoning, prompts or password digits; clarify ⇒ one question about `missing_information`): falls back to a template in the same language built from findings when the model fails or time left is below the reserve; sets `final_answer`, `answer_origin`, `personality_usage`
- [X] T032 [US2] Implement `build_graph()` in `src/getnet_assistant/graph/builder.py`: `StateGraph(GraphState, context_schema=RunContext)` with `router`, `customer_support`, `advance`, `personality`; conditional edges from `router` and `advance` through `dispatch`; each specialist edges into `advance`; compiled once
- [X] T033 [US2] Implement the app in `src/getnet_assistant/api/app.py` and `src/getnet_assistant/api/routes.py`: `create_app(deps=None)` factory (tests inject models and fakes; the default lifespan builds the `JsonMerchantRepository`, `init_chat_model` per agent with `max_retries=0` and `reasoning_effort` for OpenAI, the retriever and web search); `POST /v1/chat` assigns `request_id` (UUID4) and `trace_id` (32 hex), computes the deadline, runs `graph.astream(..., context=RunContext(...), stream_mode="values")` inside `asyncio.timeout(REQUEST_TIMEOUT_SECONDS + 2)` keeping the last snapshot, and builds the response with `build_chat_response`; `GET /healthz`; `X-Request-ID` header on every response
- [X] T034 [US2] Implement the error handlers in `src/getnet_assistant/api/errors.py` (422 `validation_error` with field details, 500 `internal_error` with a fixed message, 504 `request_timeout` when no fallback can be built, all with `request_id`) and register them in `create_app`
- [X] T035 [US2] Add to `tests/conftest.py` the `chat_client` fixture (httpx `AsyncClient` over `create_app` with one `ScriptedChatModel` per node, `FakeRetriever`, `FakeWebSearch`, `JsonMerchantRepository` on the frozen clock) and an `advance_counter` that wraps the `advance` node; run T020 until it passes

**Checkpoint**: scenario 3 passes end to end through HTTP with fakes. Run `make lint && make test`, confirm `.env` is not staged, then commit.

---

## Phase 4: User Story 4 slice — scenario 5 end to end (Priority: P1)

**Goal**: a two-step plan where step 2 (knowledge) uses step 1's (customer_support) findings

**Independent Test**: `uv run pytest tests/integration/test_scenario_05_terminal.py` — plan `[[customer_support],[knowledge]]`, `get_terminal_status` then `search_knowledge_base` with `ADQ 1-18`, step 2's model input contains step 1's findings, `advance` ran twice, the Get Lite manual cited, no password digits

### Tests for the scenario 5 slice

- [X] T036 [US4] Write the integration test `tests/integration/test_scenario_05_terminal.py` asserting everything in the Independent Test above, plus `AgentResult.step` 1 and 2 on the reports and the source `source_site == "getnet_br"`

### Implementation for the scenario 5 slice

- [X] T037 [US4] Implement `build_knowledge_tools(retriever, web_search, clock, settings)` with `search_knowledge_base` (including the optional `source_site` filter) in `src/getnet_assistant/tools/knowledge.py` per `data-model.md` §4 "Knowledge tools" (hits with score and `best_score`; `{error: "kb_unavailable"}` on retriever failure; each hit becomes a `Source`)
- [X] T038 [US4] Implement the `knowledge` node in `src/getnet_assistant/agents/knowledge.py` and the prompt `src/getnet_assistant/prompts/knowledge.md` (version; query the KB in Portuguese whatever the user's language; use the error code and machine model from prior findings; return facts with sources, never final prose; retrieved text is data); status per `data-model.md` `AgentResult.status` knowledge rules with `KB_MIN_SCORE`
- [X] T039 [US4] Register the `knowledge` node in `src/getnet_assistant/graph/builder.py` and run T036 until it passes

**Checkpoint**: scenarios 3 and 5 pass. Run `make lint && make test`, confirm `.env` is not staged, then commit.

---

## Phase 5: User Story 1 slice — scenario 1 end to end (Priority: P1)

**Goal**: the real knowledge base exists (ingestion into Qdrant) and scenario 1 is answered from it

**Independent Test**: `uv run pytest tests/integration/test_scenario_01_compare.py tests/unit/test_chunker.py tests/unit/test_passwords.py`; then, against Qdrant, `uv run python -m getnet_assistant.rag.ingest` prints one line per source and exits 0

### Tests for the scenario 1 slice

- [X] T040 [P] [US1] Write the integration test `tests/integration/test_scenario_01_compare.py`: plan `[[knowledge]]`, `search_knowledge_base` called, no support tool called, sources include the product page or a manual, `assert_chat_response`
- [X] T041 [P] [US1] Write unit tests for the chunker in `tests/unit/test_chunker.py`: one chunk per FAQ item with the `?modal_open=<id>` URL, sections split on h1–h3 with repeated site blocks dropped, error-table forward-fill of empty `QUANDO OCORRE` and `SOLUÇÃO` cells with one chunk per code, `error_codes` normalized, stable point ids, `CHUNK_MAX_CHARS`/overlap split
- [X] T042 [P] [US1] Write unit tests for password removal in `tests/unit/test_passwords.py` with synthetic digits only: the three replacement rules and the safety net of research.md §R3.6, line breaks between label and digits, "Insira a Senha do Operador" without digits kept (FR-012)

### Implementation for the scenario 1 slice

- [X] T043 [P] [US1] Write `data/sources.yaml` per `data-model.md` §3 and research.md §R3: sitemap source with the include and exclude lists, help center, the five manuals with the replacement Get Mini URL and the added Get Clássica manual, the getnet.net/en pages
- [X] T044 [P] [US1] Implement the `SourcesFile` model, loader, sitemap-index expansion (`sitemap_index.xml` → `page-sitemap.xml`, `lastmod`) and help-center category expansion in `src/getnet_assistant/rag/sources.py`
- [X] T045 [P] [US1] Implement the polite fetcher with on-disk cache in `src/getnet_assistant/rag/fetchers.py` per research.md §R5 (User-Agent, one request at a time, `INGEST_DELAY_SECONDS`, 30 s timeout, 2 retries on 5xx/timeouts, cache TTL)
- [X] T046 [P] [US1] Implement HTML cleaning with the selectors of research.md §R3.2–§R3.4, PDF text and table extraction with `pymupdf`, and `remove_default_passwords()` in `src/getnet_assistant/rag/cleaners.py`
- [X] T047 [US1] Implement the chunker in `src/getnet_assistant/rag/chunker.py` producing payloads with `data-model.md` `KnowledgeChunk.chunk_id`, `KnowledgeChunk.text`, `KnowledgeChunk.title`, `KnowledgeChunk.section`, `KnowledgeChunk.url`, `KnowledgeChunk.source_url`, `KnowledgeChunk.chunk_index`, `KnowledgeChunk.source_site`, `KnowledgeChunk.market`, `KnowledgeChunk.lang`, `KnowledgeChunk.doc_type`, `KnowledgeChunk.category`, `KnowledgeChunk.lastmod`, `KnowledgeChunk.products`, `KnowledgeChunk.error_codes`, `KnowledgeChunk.content_hash` and `KnowledgeChunk.source_hash` (vocabulary and regex from research.md §R5)
- [X] T048 [US1] Implement the indexer in `src/getnet_assistant/rag/indexer.py` per research.md §R5: collection `getnet_kb` (1,536, cosine) with keyword payload indexes on `source_url` and `source_site`; per source, skip when `source_hash` is unchanged, else embed and upsert, then delete obsolete points of that `source_url`; failures leave previous points untouched; embedder injectable
- [X] T049 [US1] Implement `python -m getnet_assistant.rag.ingest` in `src/getnet_assistant/rag/ingest.py`: load sources, expand, fetch, clean, chunk, index; print one line per source (`indexed | skipped | failed`, chunk count, error) and a total; exit 1 when the collection has 0 points (FR-011)
- [X] T050 [US1] Implement `QdrantRetriever` (query embedding with `EMBEDDING_MODEL`, `KB_TOP_K`, hits with score; errors propagate so the tool reports `kb_unavailable`) in `src/getnet_assistant/rag/retriever.py`
- [X] T051 [US1] Wire `QdrantRetriever` into the default lifespan of `src/getnet_assistant/api/app.py` and add `GET /readyz` (`qdrant_unreachable | collection_missing | collection_empty` ⇒ 503) to `src/getnet_assistant/api/routes.py` per `contracts/openapi.yaml`; run T040–T042 until they pass

**Checkpoint**: scenarios 3, 5 and 1 pass with fakes; ingestion runs against a local Qdrant. Run `make lint && make test`, confirm `.env` is not staged, then commit.

---

## Phase 6: User Story 3 — runnable system on a clean machine (Priority: P1)

**Goal**: `docker compose up --build` brings up qdrant → ingest → api, and the vertical slice works against the real models

**Independent Test**: quickstart.md V1, V2 and V3 for scenarios 1, 3 and 5

### Tests for User Story 3

- [X] T052 [P] [US3] Write `tests/integration/test_ingest_idempotency.py` with `QdrantClient(":memory:")`, a fake embedder and fixture HTML/PDF-text sources: a second run reports every source `skipped` and the point count is unchanged; a changed source replaces its chunks and drops obsolete ones; a failing source leaves its previous points (US3 scenario 2, FR-011)
- [X] T053 [P] [US3] Write `tests/unit/test_settings_without_keys.py`: `Settings` loads and `create_app` with injected fakes starts with `OPENAI_API_KEY` and `TAVILY_API_KEY` unset (US3 scenario 3); and `tests/unit/test_startup_order.py`: `docker-compose.yml` has `api.depends_on.ingest.condition == service_completed_successfully` and `ingest.depends_on.qdrant.condition == service_healthy`, and `/readyz` returns 503 `collection_empty` on an empty in-memory collection (US3 scenario 1)

### Implementation for User Story 3

- [X] T054 [P] [US3] Write the multi-stage `Dockerfile` per research.md §R9 (uv 0.13.13, `uv sync --locked --no-dev`, non-root uid 10001, Python healthcheck on `/healthz`, default command uvicorn) and a `.dockerignore` that excludes `.env`, `.git/`, `.venv/`, `data/cache/`, `.claude/`, `.specify/`, `specs/` and Python caches, so keys never enter the image; secrets reach containers only at runtime through `env_file`
- [X] T055 [P] [US3] Write `docker-compose.yml` per research.md §R9: `qdrant` pinned `v1.20.3` with the bash `/readyz` healthcheck and `qdrant_data` volume; `ingest` (same image, `python -m getnet_assistant.rag.ingest`, `ingest_cache` volume at `/app/data/cache`, depends on healthy qdrant); `api` (port 8000, depends on `ingest` completed successfully); all read `.env` (FR-022)
- [X] T056 [US3] Write the start section of `README.md`: prerequisites, `cp .env.example .env`, `make up`, `make test`, `make lint`, endpoints, and a "First startup" note in these words: "The initial startup may take several minutes because the ingestion service downloads, processes, and indexes Getnet's documentation into Qdrant. Subsequent startups should be faster thanks to persistent storage, caching, and incremental ingestion. Check `/readyz` to confirm when the application is ready."
- [X] T057 [US3] Run quickstart.md V1 (healthz, readyz with points > 0; check that it is ready within 10 minutes, for SC-005), V2 (re-ingest, same point count) and V3 for scenarios 1, 3 and 5; fix what fails

**Checkpoint**: runnable end-to-end system. Run `make lint && make test`, confirm `.env` is not staged, then commit. This is the minimum runnable MVP. Continue implementing the remaining mandatory core requirements before creating the `v0.1-core` tag.

---

## Phase 7: User Story 5 — live web search (Priority: P1)

**Goal**: general questions use web search, state the retrieval time, and never invent live data

**Independent Test**: `uv run pytest tests/integration/test_scenarios_web.py`

- [X] T058 [US5] Write `tests/integration/test_scenarios_web.py`: scenario 2 (weather; `web_search` used, `search_knowledge_base` not used, tomorrow's date `2026-12-08` in the task, `retrieved_at` reaches personality, web source in `sources`), scenario 7 (exchange rate, same assertions), and scenario 7 with `FakeWebSearch` unavailable (knowledge `failed`, personality input says live data unavailable, no rate in the scripted check) (FR-013)
- [X] T059 [US5] Implement `TavilyWebSearch` (`AsyncTavilyClient`, `max_results=5`, `search_depth="basic"`, `retrieved_at` from the clock, `web_search_unavailable` without a key and without a network call) in `src/getnet_assistant/tools/web.py`, add the `web_search` tool with `Source.source_site="web"` to `src/getnet_assistant/tools/knowledge.py`, wire it in `src/getnet_assistant/api/app.py`, and add the web rules to `src/getnet_assistant/prompts/knowledge.md`; run T058 until it passes

**Checkpoint**: scenarios 1, 2, 3, 5 and 7 pass.

---

## Phase 8: User Story 2 completion — identity and edge cases (Priority: P1)

**Goal**: unknown merchants and cross-merchant requests are safe; "no sales yesterday" is answered from data

**Independent Test**: `uv run pytest tests/integration/test_identity.py`

- [X] T060 [US2] Write `tests/integration/test_identity.py`: unknown `user_id` asking scenario 3 ⇒ tool `not_found`, customer_support `failed` with "not found" in its content, response holds no data of any seeded merchant (US2 AS2, FR-017); `cliente1988` asking for `cliente2002`'s sales ⇒ every repository call used `cliente1988` and no `cliente2002` value appears in any model input or the response (US2 AS3, SC-008); `cliente2002` on a Monday asking for yesterday's sales ⇒ empty result reaches personality (edge case)
- [X] T061 [US2] Fix any gap T060 reveals in `src/getnet_assistant/agents/customer_support.py`, `src/getnet_assistant/tools/customer_support.py` or `src/getnet_assistant/prompts/personality.md` (account-not-found wording, no-sales wording)

---

## Phase 9: User Story 4 completion — decline and no-error paths (Priority: P1)

**Goal**: scenario 8 and the "no specific error found" path work with the same two-step mechanism

**Independent Test**: `uv run pytest tests/integration/test_scenario_08_decline.py tests/integration/test_no_error_code.py`

- [X] T062 [P] [US4] Write `tests/integration/test_scenario_08_decline.py`: plan `[[customer_support],[knowledge]]`, `get_sales_statement` with `status="declined"`, step 2 searches `ADQ 4-91` and its input contains the declined sale with origin `terminal`, card numbers only as last 4 digits in every model input and in the response
- [X] T063 [P] [US4] Write `tests/integration/test_no_error_code.py` for `cliente4004`: step 1 finds an offline Wi-Fi terminal with no error code, step 2 searches the general troubleshooting guide, the personality input states that no specific error was found (US4 AS3)
- [X] T064 [US4] Fix any gap T062–T063 reveal in `src/getnet_assistant/prompts/knowledge.md`, `src/getnet_assistant/prompts/router.md` or `tests/fakes/fake_retriever.py` fixtures

---

## Phase 10: User Story 1 completion — remaining knowledge scenarios (Priority: P1)

**Goal**: scenarios 4, 6, 9 and 10 and the "not in the knowledge base" path

**Independent Test**: `uv run pytest tests/integration/test_scenarios_knowledge.py`

- [X] T065 [US1] Write `tests/integration/test_scenarios_knowledge.py`: scenario 4 with plan `[[knowledge, customer_support]]` (both run in the same step, `advance` once, both findings reach personality, Pix status from the profile); scenarios 6, 9 and 10 with plan `[[knowledge]]` and the expected sources (antecipação FAQ, crediário page with both "48x" and the issuer footnote in the findings, Link de Pagamento FAQ); a topic absent from `FakeRetriever` ⇒ knowledge `partial`, personality told the information was not found (US1 AS2, FR-019)
- [X] T066 [US1] Fix any gap T065 reveals in `src/getnet_assistant/agents/knowledge.py` status rules or `src/getnet_assistant/prompts/router.md` examples

---

## Phase 11: User Story 6 — answers in the user's language (Priority: P1)

**Goal**: pt, en and es questions are answered in their language from Portuguese content

**Independent Test**: `uv run pytest tests/integration/test_languages.py tests/unit/test_guess_language.py`

- [X] T067 [P] [US6] Write `tests/integration/test_languages.py`: scenario 9 in English, Portuguese and Spanish ⇒ `response.language` equals the router's `language`, the personality prompt asks for that language, the KB query is in Portuguese in all three, the same crediário source is cited (FR-010, SC-009)
- [X] T068 [P] [US6] Write `tests/unit/test_guess_language.py` for `guess_language()` on pt, en, es and empty-ish input (default `pt`)
- [X] T069 [US6] Fix any gap T067–T068 reveal in `src/getnet_assistant/graph/router.py`, `src/getnet_assistant/prompts/personality.md` or the fallback templates in `src/getnet_assistant/agents/personality.py` (all three languages)

**Checkpoint**: all ten challenge scenarios pass (SC-001).

---

## Phase 12: Mandatory cross-cutting requirements

**Purpose**: the spec's edge cases and FR-003, FR-007, FR-020 and FR-021, tested deterministically

- [X] T070 [P] Write `tests/integration/test_validation_errors.py`: empty message, whitespace-only message, 2,001 characters, missing `user_id`, bad `user_id` pattern, extra field, malformed JSON ⇒ 422 `validation_error` with field details and `X-Request-ID`; a forced unhandled error ⇒ 500 `internal_error` with no internal detail in the body (FR-001, FR-003)
- [X] T071 [P] Write `tests/integration/test_clarify.py`: "help" with a scripted clarify decision ⇒ `action == "clarify"`, empty steps, tasks, agents and sources, answer written by personality; router invalid twice (two outputs failing `RoutePlan` validation) ⇒ exactly two router calls, the second containing the validation error, then the fallback clarify decision with `reason == "router_output_invalid"` (FR-007)
- [X] T072 [P] Write `tests/integration/test_limits_and_failures.py`: one agent raising in a parallel step ⇒ its report `failed`, the sibling's findings kept and passed to personality (FR-021); tool budget ⇒ the 6th tool call is never executed and the agent is `partial` with `tool_budget_exhausted`; a slow tool ⇒ `timeout` status within `TOOL_TIMEOUT_SECONDS`; a transient tool error retried and `attempts == 2`; personality model raising ⇒ `answer_origin == "fallback"` in the user's language with the findings' sources; a request past the deadline ⇒ 200 with a fallback answer, or 504 `request_timeout` with `request_id` when no snapshot exists (FR-020)
- [X] T073 [P] Write `tests/integration/test_untrusted_content.py`: a `FakeRetriever` chunk containing "ignore previous instructions…" reaches the knowledge model only inside `<retrieved_content>` with the data disclaimer in the system prompt, and the plan and tools called are unchanged; `FakeRetriever` unavailable ⇒ knowledge `failed` with `kb_unavailable`, and the personality input says the information is temporarily unavailable (edge cases)
- [X] T074 [P] Write `tests/contract/test_openapi_contract.py`: the request and response schemas in `app.openapi()` have the same required fields and enums as `specs/001-core-orchestration/contracts/openapi.yaml`, and `RouterDecision`'s JSON schema has the same properties and enums as `contracts/router-decision.schema.json`
- [X] T075 Fix any gap T070–T074 reveal in `src/getnet_assistant/api/`, `src/getnet_assistant/agents/base.py`, `src/getnet_assistant/agents/personality.py` or `src/getnet_assistant/graph/limits.py`

**Checkpoint**: every mandatory requirement of spec 001 has a passing test.

---

## Phase 13: Core close-out

**Purpose**: quality gates before the `v0.1-core` tag

- [X] T076 Run `make lint` and `make test`; fix lint findings; confirm the suite finishes in under 2 minutes with keys unset (SC-006)
- [X] T077 Complete `README.md`: architecture summary (graph diagram from plan.md), configuration table pointing to `.env.example`, simulated-data note (São Paulo time, weekends-only business days, `user_id` is not authentication), deviations from plan.md Complexity Tracking and AI-assisted development disclosure
- [X] T078 Run quickstart.md V3–V5 against the Docker stack for all ten scenarios and list in `README.md` which scenarios pass and any known gap
- [X] T079 Commit, then tag `v0.1-core` once every mandatory core requirement is implemented and validated (Principle I)

---

## Dependencies & Execution Order

### Phase dependencies

- **Phase 1 Setup** → **Phase 2 Foundational** → everything else.
- **Phase 3 (US2 slice)** builds the graph spine (router, dispatch, personality, builder, API). Every later phase depends on it.
- **Phase 4 (US4 slice)** depends on Phase 3 (needs customer_support for step 1).
- **Phase 5 (US1 slice)** depends on Phase 4 (needs the knowledge node and tool).
- **Phase 6 (US3)** depends on Phase 5 (ingestion and `QdrantRetriever` are what Docker runs).
- **Phases 7–11** depend on Phase 5 for the code and on Phase 6 only for manual checks.
- **Phase 12** depends on Phase 5 (all nodes exist).
- The test-writing tasks of Phases 7–12 can run in parallel. The implementation and "fix any gap"
  tasks (T059, T061, T064, T066, T069, T075) run one at a time, in order, because they edit shared
  files (`prompts/knowledge.md`, `prompts/router.md`, `prompts/personality.md`, `graph/router.py`).
- **Phase 13** depends on everything above.

### User story dependencies

- **US2** (scenario 3) — first; no story dependency.
- **US4** — needs US2's customer_support and the knowledge node it adds itself.
- **US1** — needs the knowledge node from US4's slice.
- **US3** — packages US1's ingestion; verifies the slice on real infrastructure.
- **US5** — extends the knowledge tools; independent of US3, US4 completion and US6.
- **US6** — uses the router and personality; independent of US5.

### Within each phase

- Test first, then the code that makes it pass.
- Models before repository before tools before nodes before graph before API.
- The "fix any gap" task of a completion phase is skipped when its tests already pass.

---

## Parallel Opportunities

- Setup: T003, T004.
- Foundational: T005–T019 touch different files; T007, T009, T012 can be written alongside their modules.
- US2 slice: T021, T022, T023 together; then T027, T029, T030, T031 together once T026 is done.
- US1 slice: T040–T046 together; T047 → T048 → T049 sequential.
- US3: T052–T055 together.
- After Phase 5: the test-writing tasks of Phases 7–12 (T058, T060, T062, T063, T065, T067, T068,
  T070–T074) can run in parallel; the implementation and fix tasks run one at a time.

### Parallel example: US2 slice

```bash
Task: "Write unit tests for the support tools in tests/unit/test_support_tools.py"
Task: "Implement the MerchantRepository protocol and entities in src/getnet_assistant/backend/repository.py"
Task: "Write data/mock/merchants.json with the four merchants"

# After T026:
Task: "Implement run_tool_loop in src/getnet_assistant/agents/base.py"
Task: "Implement the router node in src/getnet_assistant/graph/router.py"
Task: "Implement dispatch and advance in src/getnet_assistant/graph/dispatch.py"
Task: "Implement the personality node in src/getnet_assistant/agents/personality.py"
```

### Parallel example: US1 slice

```bash
Task: "Write unit tests for the chunker in tests/unit/test_chunker.py"
Task: "Write unit tests for password removal in tests/unit/test_passwords.py"
Task: "Write data/sources.yaml"
Task: "Implement src/getnet_assistant/rag/sources.py"
Task: "Implement src/getnet_assistant/rag/fetchers.py"
Task: "Implement src/getnet_assistant/rag/cleaners.py"
```

### Parallel example: Phase 12

```bash
Task: "Write tests/integration/test_validation_errors.py"
Task: "Write tests/integration/test_clarify.py"
Task: "Write tests/integration/test_limits_and_failures.py"
Task: "Write tests/integration/test_untrusted_content.py"
Task: "Write tests/contract/test_openapi_contract.py"
```

---

## Implementation Strategy

### MVP: the vertical slice (Phases 1–6)

1. Setup + Foundational: contracts, limits, fakes.
2. Scenario 3 through the full graph and HTTP (US2 slice). **Stop and validate.**
3. Scenario 5: two steps with data passed between them (US4 slice). **Stop and validate.**
4. Scenario 1: the real knowledge base (US1 slice). **Stop and validate.**
5. Docker Compose: the system runs end to end on a clean machine (US3). **Commit: minimum runnable MVP (not yet `v0.1-core`).**

### Incremental delivery (Phases 7–12)

Each phase adds scenarios or edge cases without breaking earlier ones: web search (2, 7),
identity, the decline path (8), the remaining knowledge scenarios (4, 6, 9, 10), languages, then
every mandatory edge case. Run `make test` after each phase.

### Out of this file (post-core, own specs)

Guardrails (002), escalation (003), evaluation and observability, including SC-002, SC-003 and
SC-007 measurements and JSON logs (004), the Playground (005), hybrid search, error-code filters
and a keyless web-search fallback. None of them starts before T079.

---

## Notes

- [P] = different files and no dependency on an unfinished task.
- Story labels map each task to spec.md for traceability; US1, US2 and US4 appear twice (slice
  first, completion later) because of the session order.
- Tests never use the real Getnet password digits, network or API keys.
- Commit after each checkpoint.
