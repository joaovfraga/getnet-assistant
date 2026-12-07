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
