# Getnet Assistant

A multi-agent support assistant for Getnet merchants. A router plans which specialist agents
handle each message (knowledge, customer support), the specialists gather evidence from Getnet's
published content, the web and the merchant's own (simulated) data, and a personality agent
writes the answer in the merchant's language, citing its sources.

Built with Spec-Driven Development: see [`specs/001-core-orchestration/`](specs/001-core-orchestration/)
for the spec, plan, research, data model, contracts and tasks.

## Quick start

### Prerequisites

- Docker with Compose v2 (to run the system).
- An OpenAI API key. A Tavily API key is optional (free tier); without it, live web questions
  are answered with "live data could not be retrieved".
- [uv](https://docs.astral.sh/uv/) 0.13+ to run the tests and lint locally (it installs Python
  3.12). No keys and no network are needed for the tests.

### Run

```bash
cp .env.example .env    # then fill OPENAI_API_KEY (and TAVILY_API_KEY)
make up                 # docker compose up --build: qdrant -> ingest -> api
```

**First startup.** The initial startup may take several minutes because the ingestion service downloads, processes, and indexes Getnet's documentation into Qdrant. Subsequent startups should be faster thanks to persistent storage, caching, and incremental ingestion. Check `/readyz` to confirm when the application is ready.

```bash
curl -s localhost:8000/readyz
# {"status":"ready","collection":"getnet_kb","points":1174}

curl -s localhost:8000/v1/chat -H 'Content-Type: application/json' \
  -d '{"message": "When will the money from yesterday'\''s sales be deposited?", "user_id": "cliente1988"}'
```

### Make targets

| Command | What it does |
|---------|--------------|
| `make up` | `docker compose up --build` (Qdrant, then the one-shot ingestion, then the API) |
| `make down` | `docker compose down` (volumes kept; `docker compose down -v` wipes the knowledge base) |
| `make ingest` | Re-run the ingestion (`docker compose run --rm ingest`); unchanged sources are skipped |
| `make test` | `uv run pytest` (no keys, no network) |
| `make lint` | `uv run ruff check . && uv run ruff format --check .` |

### Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/v1/chat` | `{"message": str (1–2,000 chars), "user_id": str}` → answer, language, router decision, agents, tools, sources, `request_id`, `trace_id`, latency and token usage |
| `GET` | `/healthz` | Liveness: `{"status": "ok"}` |
| `GET` | `/readyz` | Readiness: 200 only when Qdrant is reachable and the collection exists and is not empty |
| `GET` | `/docs` | Swagger UI (OpenAPI at `/openapi.json`; design contract in [`contracts/openapi.yaml`](specs/001-core-orchestration/contracts/openapi.yaml)) |

Simulated merchants: `cliente1988` (all challenge scenarios), `cliente2002` (no Pix, no deposit
account, no weekend sales), `cliente3003` (receivables advance active, an issuer decline) and
`cliente4004` (offline Get Smart, no error code). Any other `user_id` has no account.

## Architecture

```text
POST /v1/chat ─► validate (422) ─► request_id, trace_id, now=clock(), deadline=now+45s
  └─► graph.astream(state, context=RunContext(...))  [outer guard: deadline + 2 s]
        START ─► router ─► dispatch ─┬─ clarify ──────────────────────────────► personality ─► END
                                     ├─ step i agents (parallel) ─► advance ─► dispatch …
                                     └─ no more steps ────────────────────────► personality
  └─► ChatResponse from the final state (or a deterministic fallback from the last snapshot)
```

- **router**: loads the merchant context deterministically, then asks the model for a strictly
  typed `RouterDecision`: either `execute` with a plan of 1–2 steps (each step runs 1–2 agents in
  parallel), or `clarify`. An invalid decision is retried once with the validation error, then
  becomes a clarification.
- **knowledge**: `search_knowledge_base` (Qdrant collection `getnet_kb`, queried in Portuguese)
  and `web_search` (Tavily) for live facts such as weather or exchange rates.
- **customer_support**: four read-only tools (`get_merchant_profile`, `get_sales_statement`,
  `get_receivables_schedule`, `get_terminal_status`) bound to the request's `user_id`. The model
  cannot choose another merchant.
- **personality**: the only component that writes to the merchant. It answers in the user's
  language (pt, en or es), uses only the gathered evidence, cites sources and says what could not
  be checked. If it fails or time runs short, a deterministic template answers instead
  (`answer_origin: "fallback"`).
- **Limits**: each agent may call at most `MAX_TOOL_CALLS_PER_AGENT` tools. Each tool call has a
  timeout and up to `MAX_RETRIES` retries, but only for transient errors. The whole request must
  finish within `REQUEST_TIMEOUT_SECONDS`. Retrieved text is wrapped as untrusted data
  (`<retrieved_content>`).
- **Ingestion** (`python -m getnet_assistant.rag.ingest`, run by the `ingest` service):
  - Sources: Getnet Brazil pages (sitemap), the `/duvidas/` help center, the Get Ajuda
    articles, the Get Smart, Get Lite, Get Mini and Get Clássica manuals, the crediário folder
    (PDF) and getnet.net/en.
  - Processing: pages are cleaned and chunked by FAQ item, section or error-table row. Default
    device passwords are removed before indexing.
  - Idempotent: each source has a content hash, so unchanged sources are skipped and changed
    ones are replaced.

Details: [plan.md](specs/001-core-orchestration/plan.md) and
[data-model.md](specs/001-core-orchestration/data-model.md).

## Configuration

All settings come from environment variables (`.env`, see [`.env.example`](.env.example)). Only
`OPENAI_API_KEY` is required to run the system; the tests need no keys.

| Variable | Default | Purpose |
|----------|---------|---------|
| `OPENAI_API_KEY` | — | Chat models and embeddings (required to run) |
| `TAVILY_API_KEY` | — | Live web search (optional; without it web questions say live data is unavailable) |
| `ROUTER_MODEL`, `KNOWLEDGE_MODEL`, `SUPPORT_MODEL`, `PERSONALITY_MODEL` | `openai:gpt-6-luna` | Model per node (`provider:model` for `init_chat_model`) |
| `MODEL_REASONING_EFFORT` | `none` | Reasoning effort sent to OpenAI models |
| `EMBEDDING_MODEL` | `text-embedding-3-small` | Embeddings for ingestion and search |
| `QDRANT_URL`, `QDRANT_COLLECTION` | `http://qdrant:6333`, `getnet_kb` | Vector store |
| `KB_TOP_K`, `KB_MIN_SCORE` | `5`, `0.40` | Hits per search; minimum score for a hit to count as relevant and be cited |
| `MAX_TOOL_CALLS_PER_AGENT` | `5` | Tool budget per agent |
| `TOOL_TIMEOUT_SECONDS`, `MAX_RETRIES` | `10`, `2` | Per tool or model call |
| `REQUEST_TIMEOUT_SECONDS`, `PERSONALITY_RESERVE_SECONDS` | `45`, `8` | Request deadline; time kept for the writer |
| `INGEST_DELAY_SECONDS`, `INGEST_CACHE_TTL_HOURS` | `1.0`, `24` | Polite crawling delay; download cache lifetime |
| `MOCK_DATA_PATH`, `SOURCES_PATH` | `data/mock/merchants.json`, `data/sources.yaml` | Simulated merchants; sources to ingest |

## Simulated merchant data

- The merchant data is **simulated**: a seeded generator builds sales, receivables and terminals
  relative to the current date, so "yesterday" always has data. No real Getnet account is accessed.
- All dates use São Paulo time (`America/Sao_Paulo`). Business days are Monday to Friday; national
  holidays are not modeled.
- `user_id` identifies the merchant for the simulator only. It is **not authentication**: there
  is no login, and anyone who sends a `user_id` gets that simulated merchant's data.

## Validation results (v0.1-core)

Automated: `make lint` is clean. `make test` runs 181 tests in about 12 s without keys or network
(scripted models, fake retriever and web search, the real simulator on a frozen clock). The
tests cover all ten scenarios, pt/en/es, identity isolation, validation errors, clarification,
limits, failures, untrusted content and the OpenAPI contract.

Against the Docker stack with real models (quickstart V3–V5, 2026-12-07, `cliente1988`):

| # | Question | Plan | Result | Latency |
|---|----------|------|--------|---------|
| 1 | Get Clássica vs Get Smart | knowledge | pass: KB comparison, 7 sources | 26.8 s |
| 2 | Weather in Porto Alegre tomorrow | knowledge (web) | pass: web search, retrieval time stated | 6.3 s |
| 3 | When will yesterday's sales be deposited | customer_support | pass: per-method deposit dates | 7.3 s |
| 4 | Bank account needed for Pix | knowledge + customer_support (same step) | pass: Pix key rule + account's Pix status | 10.0 s |
| 5 | Card machine won't connect | customer_support → knowledge | pass: ADQ 1-18 fix and Wi-Fi alternative, no password digits | 14.9 s |
| 6 | How antecipação works | knowledge | pass: app steps, D+1/D-3 window, R$ 50 minimum | 17.4 s |
| 7 | Euro exchange rate today | knowledge (web) | pass: web search, retrieval time stated | 6.8 s |
| 8 | Transaction decline error | customer_support → knowledge | pass: ADQ 4-91 from the terminal, documented fix, card last 4 only | 10.6 s |
| 9 | Crediário installments | knowledge | pass: up to 48x, varies by card issuer | 6.2 s |
| 10 | Sell through WhatsApp with the Payment Link | knowledge | pass: Payment Link shared in WhatsApp | 10.1 s |

Also checked against the stack:
- Scenario 9 in Portuguese and Spanish: answered in the same language.
- An unknown `user_id`: the answer says no account was found and shows no merchant data.
- A request for another merchant's sales: only the requester's own data was read.
- `help`: one clarifying question.
- An empty message: HTTP 422.
- With `TAVILY_API_KEY` unset: the answer says the live rate cannot be retrieved right now, with
  no invented value.

Known gaps:
- Latency: scenarios 1 and 6 take 17–27 s because the knowledge agent makes up to 4 searches.
  Measuring and tuning latency (SC-007) belongs to spec 004.
- Model output varies: the plans and statuses above were stable across runs, but wording and
  the number of sources vary.
- Scenario 10: the answer mentions WhatsApp Business's discontinuation date without the year,
  because the source page omits it.
- Not part of this milestone (deferred by the constitution's milestone exception):
  - PII masking before the router model and other guardrails (spec 002).
  - JSON logs and tracing (spec 004).

## Deviations from the plan

From [plan.md, Complexity Tracking](specs/001-core-orchestration/plan.md#complexity-tracking),
plus choices made during implementation:

- **Sources**:
  - The Get Mini manual URL was replaced (the old one returns 404).
  - The Get Clássica manual and the `get-ajuda-*` help articles were added.
  - `/duvidas/pos-digital/` is not ingested (404).
- **Decline scenario**: `cliente1988`'s decline is `ADQ 4-91` from the terminal, which has
  documented guidance; the issuer decline (`cliente3003`) exercises the "not found" path.
- **Extra settings**: `MODEL_REASONING_EFFORT`, `EMBEDDING_MODEL`, `KB_MIN_SCORE`,
  `PERSONALITY_RESERVE_SECONDS` and the other variables in the table above.
- **Extra state fields**: `router_usage`, `personality_usage`, `answer_origin` in the graph
  state, `error` on agent results, and `source_url`, `chunk_index`, `source_hash` in the KB
  payload.
- **`date_basis` on `get_receivables_schedule`**: by sale date (default) or by expected deposit
  date.
- **Router schema**: the router receives the JSON schema as a dict (strict `json_schema` mode),
  and Pydantic validates the result in our code, so a validation error can trigger the one retry.
- **Citations**: only knowledge-base hits at or above `KB_MIN_SCORE` are cited. The knowledge
  prompt caps searches at 3 per task.
- **No error code found**: when the terminal check finds no error code, the support finding says
  so deterministically.
- **Writer fallback**: the personality node switches to the fallback when less than half of
  `PERSONALITY_RESERVE_SECONDS` remains.
- **API process**: the API rebuilds the simulated repository every hour, so long-running
  processes stay relative to the current date.
- **Milestone exception**: no PII masking before the router model, and no JSON logs or traces
  (specs 002 and 004).

## AI-assisted development

This project was built with AI assistance (Claude Code, Anthropic). The specification, plan and
tasks were written with Spec-Driven Development (Spec Kit). The code, tests and this README were
generated with Claude Code and reviewed and validated by the author, as the constitution allows.
