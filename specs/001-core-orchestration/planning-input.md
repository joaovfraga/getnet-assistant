# Planning Input: 001 Core Orchestration

These are technical decisions the author made before planning. `/speckit-plan` MUST follow them.
Any deviation MUST be justified in the plan's Complexity Tracking table. Do not write application
code during planning.

## 1. Stack

- Python 3.12, managed with uv. Lint with ruff. Tests with pytest.
- FastAPI + Pydantic v2. OpenAPI served at `/docs`.
- LangGraph 1.x (stable) for orchestration. Chat models created through LangChain's
  provider-agnostic factory (`init_chat_model`), so the provider is swappable by configuration.
- Models: OpenAI by default, configurable per agent through environment variables
  (`ROUTER_MODEL`, `KNOWLEDGE_MODEL`, `SUPPORT_MODEL`, `PERSONALITY_MODEL`). In Phase 0, confirm
  the current OpenAI model IDs and pick as default the lowest-latency small model that supports
  structured outputs and tool calling. The evaluation suite (spec 004) decides any upgrade.
- Embeddings: `text-embedding-3-small` (dense). Hybrid search (BM25 + RRF) is post-core.
- Vector store: Qdrant (pinned Docker image) with `qdrant-client`. Collection `getnet_kb`.
- Ingestion: httpx, BeautifulSoup4, PyMuPDF.
- Web search: Tavily. A keyless fallback provider is post-core.
- Phase 0 MUST pick current stable versions that are compatible with each other (LangChain,
  LangGraph and their integrations in particular) and record them in `research.md`. `uv.lock` is
  committed, and Docker builds use `uv sync --locked`.

## 2. Repository layout

```text
src/getnet_assistant/
  api/            # FastAPI app, routes, request/response models, error handlers
  graph/          # state, router node, dispatch, advance, graph builder
  agents/         # knowledge, customer_support, personality
  tools/          # knowledge tools, customer support tools
  rag/            # sources loader, fetchers, cleaners, chunker, indexer, retriever
  backend/        # MerchantRepository protocol + JSON implementation + data generator
  prompts/        # one versioned prompt file per agent (.md), with rules and examples
  config.py       # pydantic-settings
data/
  sources.yaml    # versioned list of sources (no collected content)
  mock/merchants.json
tests/
  unit/
  integration/
Dockerfile
docker-compose.yml
Makefile
.env.example
README.md
```

`guardrails/` and `observability/` arrive with specs 002 and 004.

## 3. Graph and contracts

```python
AgentName = Literal["knowledge", "customer_support"]  # "escalation" is added by spec 003

class AgentTask(BaseModel):
    agent: AgentName
    task: str
    required: bool

class RoutePlan(BaseModel):
    steps: list[list[AgentName]]   # 1..2 steps; each step has 1+ agents; no agent repeated
    tasks: list[AgentTask]         # exactly one task per agent in steps (list, not dict:
                                   # strict structured output)

class RouterDecision(BaseModel):
    action: Literal["execute", "clarify"]
    intent: str
    language: Literal["pt", "en", "es"]  # also used to write a clarification
    reason: str
    plan: RoutePlan | None
    missing_information: str | None
    # validator: execute => plan set; clarify => missing_information set and plan None

class Source(BaseModel):
    title: str
    url: str
    source_site: Literal["getnet_br", "getnet_global", "web"]

class AgentResult(BaseModel):
    agent: AgentName
    step: int                      # set by the backend, not by the model
    status: Literal["success", "partial", "failed"]
    content: str                   # facts and evidence, never final prose
    sources: list[Source] = []
    tool_calls: list[ToolCallRecord] = []
    usage: TokenUsage | None = None
    latency_ms: int

class GraphState(TypedDict):
    request_id: str
    user_id: str
    message: str
    now: datetime                  # current time in America/Sao_Paulo; frozen in tests
    merchant_context: MerchantContext   # exists, account_status, country
    decision: RouterDecision | None
    step_index: int
    findings: Annotated[list[AgentResult], operator.add]
    final_answer: str | None
```

Edges:

```text
START -> router
router -> dispatch (conditional edge)
dispatch: clarify -> personality
          step_index < len(plan.steps) -> list of agent node names of that step (parallel)
          otherwise -> personality
knowledge, customer_support -> advance
advance -> dispatch          # increments step_index; runs once per step
personality -> END
```

- Conditional edges returning a list of node names, not `Send`.
- The router loads the minimal merchant context deterministically (no tool, no LLM), then calls
  the model with structured output. Invalid output: retry once, then the decision becomes clarify.
- The router prompt includes today's date and the America/Sao_Paulo time zone.
- Agents in step 2 receive the findings of step 1 (content and sources only, not raw tool
  payloads).
- `resolution_check`, `escalation` and `output_guardrail` nodes arrive with specs 002 and 003.

## 4. Agents

- **knowledge**: tool-calling loop with `search_knowledge_base(query, source_site?)` and
  `web_search(query)`. Rewrites the query to Portuguese before searching the knowledge base. Uses
  web search only for questions not about Getnet. Returns `partial` when the best score is below a
  configurable threshold.
- **customer_support**: tool-calling loop with 4 tools: `get_merchant_profile()`,
  `get_sales_statement(start_date, end_date, status?, payment_method?)`,
  `get_receivables_schedule(start_date, end_date)`, `get_terminal_status(terminal_id?)`.
  `user_id` is injected by the backend (closure or runtime config), never a tool parameter. Date
  ranges are validated (end >= start, at most 90 days). Card numbers appear only as the last 4
  digits.
- **personality**: the only writer. Answers in `decision.language`, in Getnet's tone, citing the
  sources it used (title + URL). When evidence is missing it says so and points to Getnet's official
  channels, using only channels found in the knowledge base (never invent phone numbers). Web-based
  facts state when they were retrieved. If the model call fails, a deterministic fallback answer is
  built from the findings.
- Prompts live in `src/getnet_assistant/prompts/`, one file per agent.

## 5. Simulated backend

- `MerchantRepository` protocol; JSON implementation over `data/mock/merchants.json`.
- Sales and receivables are generated at startup relative to "now" (America/Sao_Paulo) with a fixed
  seed, so "yesterday" always has data.
- At least 4 merchants:
  - `cliente1988` (all challenge scenarios): Get Lite on a chip connection with weak signal and a
    recent error code ADQ 1-18; sales yesterday on credit, debit and Pix; a recently declined sale
    with code, reason and origin (card issuer or terminal). Phase 0 MUST pick a decline whose
    guidance exists in the collected Getnet content.
  - A merchant without Pix enabled and without a registered deposit account.
  - A merchant with receivables advance active (some receivables marked as advanced).
  - A merchant with an offline terminal.
- Unknown `user_id`: `merchant_context.exists = False`; support tools return a typed "not found".

## 6. Knowledge base and ingestion

Sources for `data/sources.yaml`:

- Getnet Brazil site: `https://site.getnet.com.br/` (product pages from
  `https://site.getnet.com.br/wp-sitemap.xml`, filtered to products and services), including
  `https://site.getnet.com.br/todas-as-maquininhas/` and `https://site.getnet.com.br/crediario/`.
- Help center: `https://site.getnet.com.br/duvidas/` and every category under it (for example
  `antecipacao-de-vendas`, `pix`, `link-de-pagamento`, `get-smart`, `operacional`, `taxas`).
- Manuals (PDF):
  - `https://site.getnet.com.br/wp-content/uploads/2025/09/Manul-GetSmart.pdf`
  - `https://site.getnet.com.br/wp-content/uploads/2026/07/getnet_19_06-26_Manul_GetLite_V4-1.pdf`
  - `https://site.getnet.com.br/wp-content/uploads/2024/01/Manul_GetMini.pdf`
  - `https://site.getnet.com.br/wp-content/uploads/2024/09/Folder_Credirio.pdf`
- Getnet global: `https://www.getnet.net/en` (home and main pages).

Phase 0 MUST inspect the HTML of a help-center category page and a product page, and record in
`research.md` the selectors to extract questions, answers and sections. It MUST also confirm that
each PDF URL resolves.

Pipeline:

- Fetch politely (custom User-Agent, delay between requests); cache raw downloads in
  `data/cache/` (Docker volume, git-ignored). A failing URL is logged and skipped.
- Clean menus and footers. Remove default device passwords from the manuals (operator, merchant,
  technician and chip passwords) before chunking.
- Chunk by structure where cheap: one help-center question with its answer per chunk; product
  pages and manuals by section with a size limit and overlap.
- Metadata per chunk: `chunk_id`, `url`, `title`, `section`, `source_site`, `market`, `lang`,
  `doc_type` (page, faq, manual), `category`, `products`, `error_codes`, `lastmod`,
  `content_hash`.
- Deterministic point ids derived from the source URL and the chunk position (uuid5).
  `content_hash` is stored per chunk and per source for change detection.
- Re-running ingestion: a source whose hash did not change is skipped (no new embeddings). A source
  that changed and was fetched successfully has its old chunks deleted and its new chunks
  upserted, so outdated content never stays next to the current one. A source that fails to
  fetch keeps its previous chunks.

## 7. API

- `POST /v1/chat` with `{message, user_id}`; response per FR-002 and errors per FR-003.
- `GET /healthz` (process alive) and `GET /readyz` (knowledge base ingested and Qdrant reachable).
- Contracts to produce: `contracts/openapi.yaml` and `contracts/router-decision.schema.json`.

## 8. Docker and configuration

- Multi-stage Dockerfile with uv, non-root user, healthcheck.
- `docker-compose.yml` services: `qdrant` (healthcheck, persistent volume), `ingest` (one-shot,
  depends on a healthy Qdrant), `api` (depends on `ingest` completing successfully).
- `ingest` prints a summary per source (indexed, skipped, failed) and exits with an error when the
  collection ends up with no indexed chunks. `/readyz` checks that the collection exists and is not
  empty.
- Makefile targets: `up`, `down`, `ingest`, `test`, `lint`.
- `.env.example`: `OPENAI_API_KEY`, `TAVILY_API_KEY`, the four model variables and the execution
  limits.
- Defaults for limits: 5 tool calls per agent, 10 s per tool, 45 s per request, 2 retries on
  transient errors.
- Limits MUST be enforced in code by the runtime, never only stated in prompts. Retries MUST
  respect the time left before the request deadline. A failure in one parallel agent MUST keep
  the results of the other agents in the same step.

## 9. Tests

- Integration tests run with no keys and no network: a scripted fake chat model per node, a fake
  knowledge retriever, a fake web search and the JSON merchant repository with a frozen "now".
- One integration test per challenge scenario asserting: the router decision and plan, the tools
  called and their arguments, that step 2 received step 1's findings, that `advance` ran once per
  step, and the response contract.
- Also: clarify path, invalid router output twice, unknown `user_id`, cross-merchant isolation,
  an agent failing in a parallel step, and the personality fallback.
- Unit tests: `RoutePlan`/`RouterDecision` validators, relative date resolution, password removal,
  chunker.

## 10. Out of scope for this plan

Guardrails (002), escalation and `resolution_check` (003), evaluation, Phoenix and JSON logs (004),
Getnet Playground (005), hybrid search, error-code filters, the other 4 support tools and the
keyless web search fallback.

## 11. Expected plan outputs

`plan.md`, `research.md` (versions, model IDs, site structure and selectors, decline choice),
`data-model.md`, `contracts/openapi.yaml`, `contracts/router-decision.schema.json` and
`quickstart.md`.
