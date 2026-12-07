# Data Model: Core Multi-Agent Orchestration (Phase 1)

**Feature**: `001-core-orchestration` | **Date**: 2026-12-07 | **Plan**: [plan.md](plan.md)

Types are Pydantic v2 models unless noted. Module paths are under `src/getnet_assistant/`.
Contracts generated from these types: [contracts/openapi.yaml](contracts/openapi.yaml) and
[contracts/router-decision.schema.json](contracts/router-decision.schema.json).

---

## 1. API models (`api/models.py`)

### ChatRequest

| Field | Type | Rules |
|-------|------|-------|
| `message` | `str` | Stripped; 1–2,000 characters after stripping (FR-001) |
| `user_id` | `str` | Required; 1–64 characters; `^[A-Za-z0-9_.-]+$`. Simulated identity, not authentication |

Extra fields are rejected (`extra="forbid"`).

### ChatResponse (HTTP 200, FR-002)

| Field | Type | Notes |
|-------|------|-------|
| `request_id` | `str` (UUID4) | Also returned in the `X-Request-ID` header |
| `trace_id` | `str` (32 hex) | |
| `answer` | `str` | Written by personality or by the deterministic fallback |
| `language` | `"pt" \| "en" \| "es"` | `decision.language` |
| `answer_origin` | `"model" \| "fallback"` | `fallback` when the deterministic writer was used (FR-021) |
| `decision` | `DecisionView` | See below |
| `agents` | `list[AgentReport]` | Empty for clarify |
| `sources` | `list[Source]` | Deduplicated by URL, from all findings; empty for clarify |
| `latency_ms` | `int` | Total request time |
| `usage` | `TokenUsage` | Sum of router + specialists + personality |

**DecisionView**: `action` (`execute|clarify`), `intent`, `reason`, `steps: list[list[AgentName]]`
(empty for clarify), `tasks: list[AgentTask]` (empty for clarify), `missing_information: str | None`.

**AgentReport**: `agent`, `step`, `status`, `latency_ms`, `usage: TokenUsage | None`,
`tool_calls: list[ToolCallRecord]`. It is `AgentResult` without `content` (internal evidence is
not exposed; the answer carries what matters).

### ErrorResponse (FR-003)

```text
{ "error": { "code": str, "message": str, "details": [ {"field": str, "message": str} ] },
  "request_id": str }
```

| Status | `code` | When |
|--------|--------|------|
| 422 | `validation_error` | Empty/too-long message, missing `user_id`, bad JSON. `details` lists the fields |
| 500 | `internal_error` | Unhandled failure. Fixed message, no internal details |
| 504 | `request_timeout` | The outer guard fired and no fallback could be built |

---

## 2. Graph contracts (`graph/state.py`)

```python
AgentName = Literal["knowledge", "customer_support"]   # "escalation" added by spec 003
Language  = Literal["pt", "en", "es"]
SourceSite = Literal["getnet_br", "getnet_global", "web"]
```

### AgentTask

| Field | Type | Rules |
|-------|------|-------|
| `agent` | `AgentName` | |
| `task` | `str` | 1–500 characters; written by the router for that agent |
| `required` | `bool` | `true` = required, `false` = complementary (FR-004) |

### RoutePlan

| Field | Type | Rules |
|-------|------|-------|
| `steps` | `list[list[AgentName]]` | 1–2 steps; each step has ≥1 agent; no agent appears twice in the whole plan (FR-006) |
| `tasks` | `list[AgentTask]` | Exactly one task per agent in `steps`, and no task for an agent outside `steps` |

The 1..2 step limit, uniqueness and task/agent matching are enforced by a `model_validator`, not
by the JSON schema sent to the model (strict structured output keeps the schema simple). A
violation counts as invalid router output (retry once, then clarify).

### RouterDecision

| Field | Type | Rules |
|-------|------|-------|
| `action` | `"execute" \| "clarify"` | |
| `intent` | `str` | Short label, for example `product_comparison`, `receivables_query` |
| `language` | `Language` | Language of the user message; also used for a clarification |
| `reason` | `str` | One sentence; never shown as the answer |
| `plan` | `RoutePlan \| None` | |
| `missing_information` | `str \| None` | |

Validator: `execute` ⇒ `plan` set and `missing_information` is `None`; `clarify` ⇒
`missing_information` set and `plan` is `None`.

Fallback decision after 2 invalid outputs: `action="clarify"`, `intent="unknown"`,
`language=guess_language(message)`, `reason="router_output_invalid"`,
`missing_information="what the user needs help with"`.

### Source

| Field | Type |
|-------|------|
| `title` | `str` |
| `url` | `str` (absolute http(s) URL) |
| `source_site` | `SourceSite` |

### ToolCallRecord

| Field | Type | Notes |
|-------|------|-------|
| `name` | `str` | Tool name |
| `arguments` | `dict[str, Any]` | As sent by the model (`user_id` never appears: it is not a parameter). Before leaving the graph (API response, and later logs and traces), string values pass through `mask_pii()` (CPF, CNPJ and card-number patterns). Raw tool outputs are never exposed |
| `status` | `"ok" \| "error" \| "timeout" \| "not_found" \| "invalid_arguments" \| "unavailable"` | |
| `latency_ms` | `int` | Including retries |
| `attempts` | `int` | 1 + retries used |

### TokenUsage

`input_tokens: int`, `output_tokens: int`, `total_tokens: int` (from `AIMessage.usage_metadata`,
summed across the agent's model calls). The sum of two usages is a usage.

### AgentResult

| Field | Type | Notes |
|-------|------|-------|
| `agent` | `AgentName` | |
| `step` | `int` | 1-based; set by the backend from `step_index`, never by the model |
| `status` | `"success" \| "partial" \| "failed"` | See the rules below |
| `content` | `str` | Facts and evidence, never final prose. Empty when failed |
| `sources` | `list[Source]` | From tool outputs only |
| `tool_calls` | `list[ToolCallRecord]` | |
| `usage` | `TokenUsage \| None` | |
| `latency_ms` | `int` | |
| `error` | `str \| None` | Short code (`timeout`, `kb_unavailable`, `tool_budget_exhausted`, `model_error`). Not shown to users |

**Status rules**:
- `knowledge`: `success` if at least one KB hit scores at or above `KB_MIN_SCORE` (or web search
  returned results for a web task); `partial` if hits exist but all are below the threshold, or
  the tool budget ran out; `failed` if every search errored, timed out or was unavailable.
- `customer_support`: `success` if every tool call returned data; `partial` if some failed or
  the budget ran out; `failed` if none succeeded or the merchant does not exist **and** the task
  needed account data (the "not found" outcome is in `content`, so the answer can say so).
- Any uncaught exception in the node ⇒ `failed` (the node never raises).

### MerchantContext

| Field | Type | Notes |
|-------|------|-------|
| `exists` | `bool` | |
| `account_status` | `"active" \| "suspended" \| None` | `None` when `exists=False` |
| `country` | `"BR" \| None` | |

Loaded deterministically by the router node from the repository (no tool, no LLM).

### GraphState (`TypedDict`)

| Key | Type | Reducer | Written by |
|-----|------|---------|------------|
| `request_id` | `str` | replace | API |
| `user_id` | `str` | replace | API |
| `message` | `str` | replace | API |
| `now` | `datetime` (aware, America/Sao_Paulo) | replace | API (from `clock()`) |
| `merchant_context` | `MerchantContext` | replace | router |
| `decision` | `RouterDecision \| None` | replace | router |
| `router_usage` | `TokenUsage \| None` | replace | router |
| `step_index` | `int` (0-based) | replace | API (0), advance (+1) |
| `findings` | `list[AgentResult]` | `operator.add` | knowledge, customer_support |
| `final_answer` | `str \| None` | replace | personality |
| `answer_origin` | `"model" \| "fallback" \| None` | replace | personality |
| `personality_usage` | `TokenUsage \| None` | replace | personality |

`router_usage`, `answer_origin` and `personality_usage` extend the planning-input state so that
FR-002 totals can be computed. They carry metrics only.

### RunContext (runtime context, `graph/context.py`, dataclass, not state)

`settings`, `models` (per node), `retriever`, `web_search`, `repository`, `clock`, `deadline`
(aware datetime), `user_id`. Passed as `graph.astream(..., context=RunContext(...))`. Not
serialized, never sent to a model.

### State transitions

```text
START → router ─┬─ clarify ───────────────────────────────→ personality → END
                └─ execute → dispatch(step 0) → [agents of step 1] → advance(step_index=1)
                                → dispatch: len(steps)==1 → personality
                                            len(steps)==2 → [agents of step 2] → advance(2) → personality
```

`dispatch` is the conditional-edge function on `router` and on `advance`. `advance` runs exactly
once per executed step.

---

## 3. Knowledge base

### Source definition (`data/sources.yaml`)

```yaml
version: 1
defaults: { delay_seconds: 1.0 }
sources:
  - id: br_sitemap            # kind: sitemap → expands to many page sources
    kind: sitemap
    url: https://site.getnet.com.br/sitemap_index.xml
    source_site: getnet_br
    market: BR
    lang: pt
    include: ["/todas-as-maquininhas/", "/crediario/", "/get-ajuda-", ...]
    exclude: ["/sucesso/", "-old/", ...]
  - id: br_help_center        # kind: help_center → /duvidas/ + every linked category
    kind: help_center
    url: https://site.getnet.com.br/duvidas/
    ...
  - id: manual_get_lite
    kind: pdf
    url: https://site.getnet.com.br/wp-content/uploads/2026/07/getnet_19_06-26_Manul_GetLite_V4-1.pdf
    title: Manual Get Lite
    products: [Get Lite]
  - id: global_en
    kind: pages
    urls: [https://www.getnet.net/en/, ...]
    source_site: getnet_global
    market: global
    lang: en
```

Validated by a Pydantic `SourcesFile` model at startup of `ingest`; an invalid file fails fast.

### KnowledgeChunk (Qdrant point payload, collection `getnet_kb`)

Vector: 1,536 floats (`text-embedding-3-small`), cosine distance.

| Field | Type | Notes |
|-------|------|-------|
| `chunk_id` | `str` | Same as the point id: `uuid5(NAMESPACE_URL, f"{source_url}#{chunk_index}")` |
| `text` | `str` | Cleaned text (passwords removed) |
| `url` | `str` | Citation URL (FAQ deep link `?modal_open=<id>` or the page/PDF URL) |
| `source_url` | `str` | The fetched source; deletion/skip key (indexed, keyword) |
| `chunk_index` | `int` | Position within the source |
| `title` | `str` | Page title, question text or manual title |
| `section` | `str \| None` | Heading, FAQ category or manual section |
| `source_site` | `"getnet_br" \| "getnet_global"` | Indexed, keyword |
| `market` | `"BR" \| "global"` | |
| `lang` | `"pt" \| "en"` | From the source definition |
| `doc_type` | `"page" \| "faq" \| "manual"` | |
| `category` | `str \| None` | Help category or Get Ajuda group |
| `products` | `list[str]` | Vocabulary match |
| `error_codes` | `list[str]` | Normalized, for example `ADQ 1-18` |
| `lastmod` | `str \| None` | ISO date from sitemap or `Last-Modified` |
| `content_hash` | `str` | SHA-256 of `text` |
| `source_hash` | `str` | SHA-256 of the whole cleaned source; equal on re-run ⇒ skip |

### Ingestion outcome (per source, printed by `ingest`)

`source_id`, `url`, `outcome: indexed | skipped | failed`, `chunks: int`, `error: str | None`.
Exit code 1 when the collection has 0 points at the end, otherwise 0.

---

## 4. Simulated backend (`backend/`)

### MerchantRepository (Protocol, `backend/repository.py`)

```python
class MerchantRepository(Protocol):
    def get_context(self, user_id: str) -> MerchantContext: ...
    def get_profile(self, user_id: str) -> MerchantProfile | NotFound: ...
    def list_sales(self, user_id: str, start: date, end: date,
                   status: SaleStatus | None, payment_method: PaymentMethod | None) -> list[Sale] | NotFound: ...
    def list_receivables(self, user_id: str, start: date, end: date) -> list[Receivable] | NotFound: ...
    def list_terminals(self, user_id: str, terminal_id: str | None) -> list[Terminal] | NotFound: ...
```

`JsonMerchantRepository(path, now, seed=1988)` loads `data/mock/merchants.json` (static profiles,
terminals and sales patterns) and **generates** sales and receivables for `now - 90 days … now`
at construction, with `random.Random(seed)`. The same `now` (date) gives the same data.

`NotFound`: `{"error": "merchant_not_found"}`. Returned by every method for an unknown `user_id`.
Tools turn it into a `not_found` tool status.

### MerchantProfile

`merchant_id`, `trade_name`, `legal_name`, `cnpj` (stored full, **masked in tool output**),
`segment`, `account_status`, `receivables_plan` (`{debit_days: int, credit_days: int, pix_days:
int, business_days: bool}`), `products_enabled: list[str]` (for example `Pix`, `Antecipação`),
`pix_enabled: bool`, `advance_active: bool`, `deposit_accounts: list[DepositAccount]`
(`bank`, `branch`, `account_last4`).

### Terminal

`terminal_id`, `model` (`Get Lite`, `Get Mini`, `Get Clássica`, `Get Smart`), `serial_last4`,
`connection` (`chip_3g | chip_4g | wifi | bluetooth`), `signal` (`strong | medium | weak | none`),
`online: bool`, `last_seen_at`, `recent_errors: list[{code, description, occurred_at}]`.

### Sale

`sale_id`, `terminal_id`, `occurred_at`, `amount` (Decimal, BRL), `payment_method`
(`credit | debit | pix`), `installments: int`, `card_brand: str | None`, `card_last4: str | None`
(**only the last 4 digits exist in the data**), `status` (`approved | declined | cancelled`),
`decline_code`, `decline_reason`, `decline_origin` (`issuer | terminal | None`).

### Receivable

`receivable_id`, `sale_id`, `sale_date: date`, `payment_method`, `installment: int`, `expected_date: date`,
`gross`, `fee`, `net` (Decimal), `status` (`scheduled | paid | advanced`).

Settlement: `expected_date = sale date + plan days` (business days when
`receivables_plan.business_days`, skipping weekends). `status=paid` when `expected_date <= today`,
`advanced` when the merchant has `advance_active` and the generator marks that receivable as
advanced (the fixed seed decides which). Fees are simulated rates per method and are labeled as
simulated merchant data.

### Seeded merchants (`data/mock/merchants.json`)

| `user_id` | Situation | Scenario coverage |
|-----------|-----------|-------------------|
| `cliente1988` | Get Lite, `chip_3g`, signal `weak`, online, `ADQ 1-18` 2 h before now; Pix enabled; deposit account set; plan debit D+1, credit D+2 business days, Pix D+0; sales **every day** including weekends (credit, debit, Pix); one `declined` sale ~3 h before now: `ADQ 4-91`, "Erro na aprovação da venda", origin `terminal` | 1–10 (3, 5, 8 depend on it) |
| `cliente2002` | No Pix (`pix_enabled=false`), no deposit account; no weekend sales | Scenario 4 variant; "no sales yesterday" edge case |
| `cliente3003` | `advance_active=true`; ~30% of credit receivables `advanced`; one issuer decline (`51`, "Saldo insuficiente", `issuer`) | Advance data; decline without KB guidance |
| `cliente4004` | Get Smart on `wifi`, `online=false`, `last_seen_at` 3 days ago, no error code | Offline terminal; "no specific error found" path (US4 scenario 3) |

### Customer support tools (`tools/customer_support.py`)

All built by `build_support_tools(user_id, repository, clock, settings)`. `user_id` is closed
over. Every result is JSON with masked fields.

| Tool | Parameters (model-visible) | Validation |
|------|----------------------------|------------|
| `get_merchant_profile` | — | — |
| `get_sales_statement` | `start_date: date`, `end_date: date`, `status?: SaleStatus`, `payment_method?: PaymentMethod` | `end >= start`; `end - start <= 90 days`; `end <= today`. Invalid ⇒ `invalid_arguments` with a message the model can correct |
| `get_receivables_schedule` | `start_date: date`, `end_date: date`, `date_basis?: "sale_date" \| "expected_date"` (default `sale_date`) | With `sale_date` (default), the range selects receivables by the date of their sale (so "yesterday's sales" ⇒ `start=end=yesterday`, as US2 requires) and `end <= today`. With `expected_date`, it selects by deposit date ("what do I receive this week?") and `end` may be up to 90 days after today. Each item carries `sale_date` and `expected_date`. `end >= start`; range ≤ 90 days. The result also sums `net` per payment method and expected date |
| `get_terminal_status` | `terminal_id?: str` | Unknown id ⇒ `not_found` (only this merchant's terminals are searched) |

### Knowledge tools (`tools/knowledge.py`)

| Tool | Parameters | Returns |
|------|------------|---------|
| `search_knowledge_base` | `query: str` (Portuguese, per the prompt), `source_site?: "getnet_br" \| "getnet_global"` | `{hits: [{text, title, url, section, source_site, doc_type, score}], best_score}` or `{error: "kb_unavailable"}` |
| `web_search` | `query: str` | `{results: [{title, url, content}], retrieved_at}` or `{error: "web_search_unavailable"}` |

---

## 5. Configuration (`config.py`, pydantic-settings)

| Variable | Default | Notes |
|----------|---------|-------|
| `OPENAI_API_KEY` | — | Required at runtime (not in tests) |
| `TAVILY_API_KEY` | empty | Empty ⇒ web search unavailable |
| `ROUTER_MODEL` / `KNOWLEDGE_MODEL` / `SUPPORT_MODEL` / `PERSONALITY_MODEL` | `openai:gpt-6-luna` | `init_chat_model` strings |
| `MODEL_REASONING_EFFORT` | `none` | OpenAI only |
| `EMBEDDING_MODEL` | `text-embedding-3-small` | |
| `QDRANT_URL` | `http://qdrant:6333` | |
| `QDRANT_COLLECTION` | `getnet_kb` | |
| `KB_TOP_K` / `KB_MIN_SCORE` | `5` / `0.40` | |
| `MAX_TOOL_CALLS_PER_AGENT` | `5` | |
| `TOOL_TIMEOUT_SECONDS` | `10` | |
| `REQUEST_TIMEOUT_SECONDS` | `45` | |
| `MAX_RETRIES` | `2` | Transient errors only |
| `PERSONALITY_RESERVE_SECONDS` | `8` | Time kept for the writer. Validated at startup: must be smaller than `REQUEST_TIMEOUT_SECONDS` |
| `INGEST_DELAY_SECONDS` / `INGEST_CACHE_TTL_HOURS` | `1.0` / `24` | |
| `MOCK_DATA_PATH` / `SOURCES_PATH` | `data/mock/merchants.json` / `data/sources.yaml` | |

Chunking parameters (`CHUNK_MAX_CHARS=1200`, `CHUNK_OVERLAP_CHARS=150`) are algorithm constants in `rag/chunker.py`, not runtime configuration: changing them requires re-ingestion and a code change.
