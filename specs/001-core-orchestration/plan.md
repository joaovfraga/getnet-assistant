# Implementation Plan: Core Multi-Agent Orchestration

**Branch**: `001-core-orchestration` | **Date**: 2026-12-07 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/001-core-orchestration/spec.md`, plus the author's
binding technical decisions in [planning-input.md](planning-input.md). Every decision there is
followed; deviations found necessary in Phase 0 are listed in Complexity Tracking.

## Summary

Build a FastAPI service (`POST /v1/chat`) whose request runs a LangGraph 1.x graph:

- A **router** loads the merchant context deterministically, then produces a strictly typed
  `RouterDecision` (execute with a 1–2 step plan, or clarify).
- A **dispatch** conditional edge fans out to the agents of the current step in parallel
  (`knowledge`, `customer_support`). An **advance** node runs once per step.
- A **personality** node, the only writer, produces the answer in the user's language with
  citations. A deterministic fallback covers writer failure.
- Knowledge comes from a Qdrant collection (`getnet_kb`) built by a one-shot, idempotent ingestion
  of Getnet Brazil pages, the help center, Get Ajuda articles, 5 manuals and getnet.net/en.
- Account data comes from a seeded, date-relative JSON merchant simulator through 4 read-only
  tools that are bound to the request's `user_id`.
- Limits (tool budget, per-tool timeout, request deadline, retries) are enforced by one runtime
  helper.
- Docker Compose brings up `qdrant` → `ingest` → `api`. Integration tests run with scripted fake
  models and fake services, without keys or network.

## Technical Context

**Language/Version**: Python 3.12 (uv 0.13.13; `uv.lock` committed; Docker uses `uv sync --locked`)

**Primary Dependencies**: FastAPI 0.165, Pydantic 2.14, pydantic-settings 2.16, LangGraph 1.2.25,
LangChain 1.5.2 (`init_chat_model`), langchain-core 1.9.2, langchain-openai 1.8.7, qdrant-client
1.20, tavily-python 0.8.5, httpx 0.29, BeautifulSoup4 4.15 + lxml 6.2, PyMuPDF 2.2, PyYAML, tzdata
(full pins and rationale: [research.md §R1](research.md))

**Models**: `openai:gpt-6-luna` with `reasoning_effort=none` for all four agents by default
(configurable per agent); embeddings `text-embedding-3-small` (1,536 dimensions) ([research.md §R2](research.md))

**Storage**: Qdrant v1.20.3 (collection `getnet_kb`, cosine, payload indexes on `source_url` and
`source_site`); simulated merchants in `data/mock/merchants.json` (sales and receivables generated
in memory at startup); raw-download cache in `data/cache/` (Docker volume, git-ignored)

**Testing**: pytest 9 + pytest-asyncio; `tests/unit`, `tests/integration`; scripted fake chat
model, fake retriever, fake web search, real JSON repository with a frozen clock; sockets blocked
in tests; ruff for lint and format

**Target Platform**: Linux containers (Docker Compose v2); local development on macOS/Linux with uv

**Project Type**: Single Python web service (API + one-shot ingestion job sharing one image)

**Performance Goals**: median ≤ 10 s for one-step plans, ≤ 15 s for two-step plans (SC-007,
measured by spec 004); integration suite < 2 min (SC-006); ready in < 10 min from a clean clone
(SC-005)

**Constraints**: 45 s per request; 10 s per tool; 5 tool calls per agent; 2 retries on transient
errors, within the remaining deadline; at most 2 plan steps; no secrets or raw corpus in git;
São Paulo time for every date

**Scale/Scope**: challenge demo; about 170 sources / about 2k chunks; 4 simulated merchants; 10
challenge scenarios; one request at a time is acceptable (no load target in this spec)

No item remains NEEDS CLARIFICATION. Phase 0 resolved model IDs, versions, site selectors, PDF
reachability and the decline choice.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Gate | Pre-research | Post-design | How the design satisfies it |
|-----------|------|--------------|-------------|------------------------------|
| I. Spec Before Code | Spec + plan + tasks committed before code; every acceptance scenario → test/eval | PASS | PASS | Plan artifacts committed before `/speckit-tasks`; [quickstart.md](quickstart.md) V7 maps US1–US6 and the edge cases to integration tests; SC-002/003/007 go to the eval suite (spec 004). **Risk**: the 60-minute core session is tight for this scope; `/speckit-tasks` must order tasks so a working vertical slice (scenarios 3, 5, 1) lands first |
| II. One Agent, One Responsibility | Router plans only; specialists return `AgentResult`; personality is the only writer; communication only via state; minimal agent set | PASS | PASS | `AgentResult.content` is evidence, not prose; `final_answer` is written only by `personality` (or its deterministic fallback inside the same node); specialists read step-1 findings from `GraphState.findings`, never call each other; FR-006 is enforced by the `RoutePlan` validator (no repeats) and the router prompt |
| III. Grounded Answers | Facts from same-request evidence with citations; nothing invented; live data timestamped; account facts from tools | PASS | PASS | `sources` come from tool outputs, not model text ([research.md §R10](research.md)); `partial` below `KB_MIN_SCORE`; `web_search` returns `retrieved_at`; channels cited only from retrieved chunks; Tavily unavailable ⇒ explicit "could not retrieve" |
| IV. Security & Privacy (NON-NEGOTIABLE) | `user_id` injected by backend; read-only tools; PII masked; retrieved text is data; no secrets/corpus/passwords in repo | PASS | PASS | Tools close over `user_id` (never a parameter); repository methods take `user_id` from the closure; the simulator stores card `last4` only and tools mask CNPJ; retrieved text is wrapped in `<retrieved_content>` and declared untrusted in every prompt; default passwords stripped before chunking (unit tests use synthetic digits); `data/cache/` and `.env` git-ignored. Full PII/injection guardrails arrive in spec 002 under the constitution's milestone exception |
| V. Testable Without Keys | Fake LLM + fake services; assertions on plans, step order, tools, inter-step data | PASS | PASS | `RunContext` injection ([research.md §R7](research.md)); `ScriptedChatModel` records inputs, so tests assert that step 2 saw step 1's findings; an `advance` counter asserts once per step |
| VI. Observable & Measurable | `request_id`, `trace_id`; response exposes route, agents, tools, sources, latency, tokens; JSON logs | PASS (with milestone exception) | PASS (with milestone exception) | Response contract carries everything ([contracts/openapi.yaml](contracts/openapi.yaml)). Structured JSON logs and Phoenix traces are deferred to spec 004, which the constitution's milestone exception allows for `v0.1-core` |
| VII. Simplicity & Bounded Execution | ≤ 2 steps, parallel within a step; explicit configurable limits; degrade instead of crash; YAGNI | PASS | PASS | `call_with_limits` helper ([research.md §R6](research.md)); nodes never raise; deterministic fallback; no checkpointer, no conversation memory, no extra collections, no `langchain-qdrant`/`langchain-tavily` |
| Technical constraints | Py 3.12/uv, FastAPI/Pydantic v2, LangGraph 1.x, OpenAI default + per-agent + swappable, Qdrant, `docker compose up --build`, English code | PASS | PASS | `init_chat_model("<provider>:<model>")` per agent; Compose dependency chain `qdrant (healthy) → ingest (completed) → api` |

**Result**: no unjustified violations. The deviations from planning-input.md (not from the
constitution) are listed below.

## Architecture

### Request flow

```text
POST /v1/chat ─► validate (422) ─► request_id, trace_id, now=clock(), deadline=now+45s
  └─► graph.astream(state, context=RunContext(...), stream_mode="values")  [outer guard 47 s]
        START ─► router ─► dispatch ─┬─ clarify ──────────────────────────────► personality ─► END
                                     ├─ step i agents (parallel) ─► advance ─► dispatch …
                                     └─ no more steps ────────────────────────► personality
  └─► build ChatResponse from final state (or deterministic fallback from last snapshot)
```

### Node responsibilities

| Node | Reads | Writes | Notes |
|------|-------|--------|-------|
| `router` | `message`, `user_id`, `now` | `merchant_context`, `decision`, `router_usage`, `step_index=0` | Deterministic `repository.get_context(user_id)`; model with `with_structured_output(RouterDecision, method="json_schema", strict=True)`; Pydantic validators; 1 retry with the validation error appended; then the clarify fallback. Prompt includes today's date (São Paulo) and the merchant context summary (exists / status only) |
| `dispatch` (edge fn) | `decision`, `step_index` | — | Returns `"personality"` or the list of the step's agent node names |
| `knowledge` | `decision.plan.tasks`, prior-step `findings` (content + sources) | `findings += [AgentResult]` | Bounded tool loop with `search_knowledge_base` and `web_search`; KB query in Portuguese; status per [data-model.md §2](data-model.md) |
| `customer_support` | task, prior-step findings, `now` | `findings += [AgentResult]` | Bounded tool loop with 4 tools bound to `user_id`; relative dates resolved against `now` (São Paulo), with today's date in the prompt |
| `advance` | `step_index` | `step_index + 1` | Runs once per step (verified, [research.md §R1](research.md)) |
| `personality` | `decision`, all `findings`, `now`, `merchant_context` | `final_answer`, `answer_origin`, `personality_usage` | Writes in `decision.language`; cites used sources; states retrieval time for web facts; says what could not be checked; channels only from evidence; on failure or insufficient time ⇒ deterministic template in the same language |

### Specialist loop (shared, `agents/base.py`)

`run_tool_loop(model, tools, system_prompt, task, prior_findings, ctx)`: call model with bound tools
→ execute requested tool calls (each via `call_with_limits`, recorded as `ToolCallRecord`) → feed
results back → repeat until the model answers without tool calls, the budget
(`MAX_TOOL_CALLS_PER_AGENT`) is used or the specialist deadline is reached. The final model text
becomes `content`; `sources` are collected from tool results. The whole node is wrapped in
try/except and returns `failed` on any error.

### Ingestion (`python -m getnet_assistant.rag.ingest`)

`sources.yaml` → expand (sitemap index → page sitemap with include/exclude; `/duvidas/` →
categories) → fetch (cache, delay, UA) → clean (selectors in [research.md §R3](research.md);
password removal §R3.6) → chunk (FAQ item / section / error-table row, forward-fill) → metadata →
source hash compare → skip, or embed + upsert, then delete obsolete chunks of that source →
summary → exit code.

## Project Structure

### Documentation (this feature)

```text
specs/001-core-orchestration/
├── spec.md
├── planning-input.md     # author's binding decisions (input to this plan)
├── plan.md               # this file
├── research.md           # Phase 0: versions, model, site selectors, PDFs, decline choice
├── data-model.md         # Phase 1: types, state, KB payload, simulator, config
├── quickstart.md         # Phase 1: validation guide
├── contracts/
│   ├── openapi.yaml
│   └── router-decision.schema.json
├── checklists/requirements.md
└── tasks.md              # Phase 2 (/speckit-tasks; not created here)
```

### Source Code (repository root)

```text
src/getnet_assistant/
├── __init__.py
├── config.py                  # Settings (pydantic-settings), see data-model.md §5
├── clock.py                   # SAO_PAULO tz, now(), relative-date helpers
├── api/
│   ├── app.py                 # FastAPI app factory, lifespan (repository, models, retriever)
│   ├── routes.py              # POST /v1/chat, GET /healthz, GET /readyz
│   ├── models.py              # ChatRequest, ChatResponse, ErrorResponse, views
│   └── errors.py              # 422/500/504 handlers, X-Request-ID
├── graph/
│   ├── state.py               # AgentName, AgentTask, RoutePlan, RouterDecision, Source,
│   │                          # ToolCallRecord, TokenUsage, AgentResult, MerchantContext, GraphState
│   ├── context.py             # RunContext
│   ├── router.py              # router node + guess_language()
│   ├── dispatch.py            # dispatch edge fn + advance node
│   ├── builder.py             # build_graph()
│   └── limits.py              # call_with_limits(), transient error classification
├── agents/
│   ├── base.py                # run_tool_loop(), prompt assembly, findings formatting
│   ├── knowledge.py
│   ├── customer_support.py
│   └── personality.py         # writer + deterministic fallback
├── tools/
│   ├── knowledge.py           # search_knowledge_base, web_search tool
│   ├── web.py                 # WebSearch protocol + TavilyWebSearch
│   └── customer_support.py    # build_support_tools(user_id, repository, clock, settings)
├── rag/
│   ├── sources.py             # SourcesFile model, loader, sitemap/help-center expansion
│   ├── fetchers.py            # polite httpx fetcher + cache
│   ├── cleaners.py            # HTML cleaning, PDF text/table extraction, remove_default_passwords
│   ├── chunker.py             # FAQ/section/table chunking, metadata, hashes, ids
│   ├── indexer.py             # Qdrant collection setup, skip/replace per source
│   ├── retriever.py           # Retriever protocol + QdrantRetriever
│   └── ingest.py              # CLI entry: run + summary + exit code
├── backend/
│   ├── repository.py          # MerchantRepository protocol, NotFound, entities
│   ├── json_repository.py     # JsonMerchantRepository
│   └── generator.py           # seeded, now-relative sales/receivables
└── prompts/
    ├── router.md              # versioned (front matter `version:`), rules + examples
    ├── knowledge.md
    ├── customer_support.md
    └── personality.md
data/
├── sources.yaml
├── mock/merchants.json
└── cache/                     # git-ignored, Docker volume
tests/
├── conftest.py                # frozen clock, socket block, fixtures
├── fakes/                     # ScriptedChatModel, FakeRetriever, FakeWebSearch
├── unit/                      # validators, dates, passwords, chunker, tools validation
├── contract/                  # app OpenAPI vs contracts/
└── integration/               # scenarios 1–10, clarify, invalid router x2, unknown user,
                               # cross-merchant, parallel failure, personality fallback
Dockerfile
docker-compose.yml
Makefile                       # up, down, ingest, test, lint
pyproject.toml
uv.lock
.env.example
README.md
```

**Structure Decision**: a single Python package under `src/getnet_assistant/`, as in the planning
input §2, with these refinements: `graph/limits.py` and `graph/context.py` (runtime enforcement
and dependency injection), `clock.py` (São Paulo time in one place) and `tests/fakes/` (test
doubles shared by the integration tests). `guardrails/` and `observability/` arrive with specs
002 and 004.

## Implementation Notes for `/speckit-tasks`

- Suggested order for the focused core session: config/clock/state models → simulator + support
  tools → graph skeleton with fakes + scenario 3 test → knowledge tools + retriever + ingestion →
  personality + fallback → remaining scenario tests → Docker/Makefile/README.
- Prompts are files, loaded once; each carries `version:` front matter, and the version shows up
  in nothing user-facing (it is for spec 004).
- Test data for the KB fake must mirror the real content found in research (ADQ 1-18 / ADQ 4-91
  rows, crediário 48x + issuer footnote, Pix key/domicílio, Link de Pagamento via WhatsApp).

## Complexity Tracking

> Deviations from [planning-input.md](planning-input.md) found necessary in Phase 0. No
> constitution violations.

| Deviation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| GetMini manual URL `.../2024/01/Manul_GetMini.pdf` replaced by `.../2026/06/getnet_12_06-26_Manul_GetMini_V2.pdf` | The original URL returns 404 (checked 2026-12-07); the new one is linked from Getnet's official manuals page | Keeping a dead URL would just log `failed` on every run and lose the Get Mini manual |
| Added the Get Clássica manual (`.../2026/06/getnet_12_06-26_Manul_GetClassica_V2.pdf`) | Scenario 1 compares Get Clássica with Get Smart; without it only Get Smart has a manual | Relying on the product page alone gives prices and revenue bands but few technical differences |
| Included the sitemap's `get-ajuda-*` pages (105 help articles) | They hold the per-error-code pages (`erro-adq-1-18`, `erro-adq-4-91`) and the Wi-Fi setup article used by scenarios 5 and 8 | Manuals alone lose the merged-cell grouping in plain text and miss Get Smart error guidance |
| Sitemap read via Yoast `sitemap_index.xml` → `page-sitemap.xml` | `wp-sitemap.xml` 301-redirects to the Yoast index; posts (blog) are excluded | Hard-coding page URLs would rot silently |
| `/duvidas/pos-digital/` not ingested | Returns 404 | — |
| Decline for `cliente1988` has origin `terminal` (`ADQ 4-91`) | No issuer-decline guidance exists in the collected Getnet content; ADQ 4-91 has a documented fix in two places | An issuer decline would only exercise the "not found" path (kept for `cliente3003`) |
| Extra env vars beyond the list in planning input §8: `MODEL_REASONING_EFFORT`, `EMBEDDING_MODEL`, `QDRANT_URL`, `QDRANT_COLLECTION`, `KB_TOP_K`, `KB_MIN_SCORE`, `PERSONALITY_RESERVE_SECONDS`, `INGEST_DELAY_SECONDS`, `INGEST_CACHE_TTL_HOURS`, `MOCK_DATA_PATH`, `SOURCES_PATH` | FR-023 requires all configuration from env; `gpt-6-luna` needs `reasoning_effort=none` for tool calling on Chat Completions; the threshold is required by planning input §4 | Hard-coded constants would violate FR-023 |
| `GraphState` adds `router_usage`, `personality_usage`, `answer_origin`; `AgentResult` adds `error`; KB payload adds `source_url`, `chunk_index`, `source_hash` | FR-002 totals and `answer_origin`; per-source skip/delete needs a key distinct from the FAQ deep-link `url` | Recomputing usage outside the graph loses router/personality metrics; deleting by `url` misses FAQ chunks |
| `get_receivables_schedule` adds `date_basis` (`sale_date` by default, or `expected_date`) | US2 requires the tool to be called "with yesterday's date" for yesterday's sales; merchants also ask what they will receive on a given day | Filtering only by sale date cannot answer "what do I receive this week?"; filtering only by expected date would force the agent to guess future windows for scenario 3 |
| Constitution milestone exception used for `v0.1-core`: the user's message reaches the router model without PII masking, and JSON logs/Phoenix traces are absent | The constitution allows guardrails (spec 002) and full observability (spec 004) to be deferred for the core milestone, which runs only on simulated merchant data | Building the guardrails inside the 60-minute core would push mandatory requirements out of the session |
