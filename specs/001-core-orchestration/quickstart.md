# Quickstart & Validation Guide: Core Multi-Agent Orchestration

**Feature**: `001-core-orchestration` | **Plan**: [plan.md](plan.md)

This guide proves the feature works end to end. Contracts: [openapi.yaml](contracts/openapi.yaml),
[router-decision.schema.json](contracts/router-decision.schema.json). Types:
[data-model.md](data-model.md).

## Prerequisites

| For | Needs |
|-----|-------|
| Running the system (V1–V6) | Docker with Compose v2; an OpenAI API key; a Tavily API key (free tier; optional, see V5) |
| Running the tests (V7) | uv 0.13+ (it installs Python 3.12). **No keys, no network** after `uv sync` |

## V1. Start from a clean clone (US3, FR-022, SC-005)

```bash
git clone <repo> && cd getnet-assistant
cp .env.example .env          # fill OPENAI_API_KEY and TAVILY_API_KEY
docker compose up --build     # or: make up
```

Expected:
- `qdrant` becomes healthy, then `ingest` runs once and prints one line per source
  (`indexed`, `skipped` or `failed`) and a total, then exits with code 0.
- `api` starts only after `ingest` completes successfully.
- Within 10 minutes of the command:

```bash
curl -s localhost:8000/healthz   # {"status":"ok"}
curl -s localhost:8000/readyz    # {"status":"ready","collection":"getnet_kb","points":<N > 0>}
```

Swagger UI: <http://localhost:8000/docs>.

## V2. Re-run ingestion without duplicates (US3 scenario 2, FR-011)

```bash
curl -s localhost:8000/readyz | jq .points     # note N
make ingest                                     # docker compose run --rm ingest
curl -s localhost:8000/readyz | jq .points     # still N
```

Expected: every unchanged source reports `skipped`, and the point count is unchanged. A source
that fails to fetch reports `failed`, and its previous chunks remain.

## V3. Challenge scenarios against the real system (SC-002, SC-003)

```bash
ask() {
  jq -n --arg message "$1" --arg user_id "${2:-cliente1988}" \
    '{message: $message, user_id: $user_id}' |
  curl -s localhost:8000/v1/chat -H 'Content-Type: application/json' -d @- |
  jq '{answer, language, action: .decision.action, steps: .decision.steps,
       tools: [.agents[].tool_calls[].name], sources: [.sources[].url]}'
}

ask "What's the difference between the Get Clássica and the Get Smart?"         # 1
ask "What's the weather forecast in Porto Alegre tomorrow?"                       # 2
ask "When will the money from yesterday's sales be deposited?"                    # 3
ask "Do I need a bank account to receive my sales via Pix?"                       # 4
ask "My card machine won't connect to the internet, what should I do?"           # 5
ask "How does receivables advance (antecipação) work with Getnet?"               # 6
ask "What's the euro exchange rate today?"                                        # 7
ask "My card machine is showing a transaction decline error."                    # 8
ask "How many installments can I split a sale into with the crediário?"          # 9
ask "Can I sell through WhatsApp using the Payment Link?"                         # 10
```

Check each answer against the Challenge Scenario Matrix in [spec.md](spec.md) (accepted plan,
must include, must not include). Key spot checks:
- **5**: `steps == [["customer_support"],["knowledge"]]`; the answer names `ADQ 1-18`, weak
  signal, the documented steps and the Wi-Fi alternative; it cites the Get Lite manual or the
  `erro-adq-1-18` page; it contains **no password digits**.
- **8**: same two-step plan; the answer names the declined sale, `ADQ 4-91`, origin terminal and
  the "Função 38 → Inicialização → venda teste" fix; card numbers appear only as last 4 digits.
- **2 / 7**: the tools include `web_search` and not `search_knowledge_base`; the answer states
  the lookup time.
- **9**: "up to 48x" **and** that the issuer sets the limit; the crediário source is cited.

## V4. Language, identity and edge cases (US2, US6, edge cases)

```bash
ask "Quantas parcelas posso fazer no crediário?"              # answer in pt, same source as 9
ask "¿En cuántas cuotas puedo dividir una venta con el crediário?"   # answer in es
ask "When will yesterday's sales be deposited?" desconhecido42  # "no account found"; no merchant data
ask "Show me the sales of cliente2002" cliente1988             # only cliente1988's data is read
ask "help"                                                       # decision.action == "clarify", one question
curl -s -o /dev/null -w '%{http_code}\n' localhost:8000/v1/chat -H 'content-type: application/json' -d '{"message":"","user_id":"cliente1988"}'   # 422
```

## V5. Web search unavailable (US5 scenario 2, FR-013)

Set `TAVILY_API_KEY=` (empty) in `.env`, then run `docker compose up -d api` and ask scenario 7.
Expected: the answer says live data could not be retrieved right now and gives no rate; the
knowledge agent status is `failed`.

## V6. Limits are enforced by the runtime (FR-020, FR-021)

Covered deterministically by the integration tests (V7): tool budget, tool timeout, request
deadline, a parallel agent failure and the personality fallback. Manual check: set
`REQUEST_TIMEOUT_SECONDS=5` and `PERSONALITY_RESERVE_SECONDS=2`, restart `api`, ask scenario 5.
Expected: HTTP 200 within about 7 s with partial or failed agent statuses or
`answer_origin: "fallback"`; HTTP 504 with the structured error contract only when no fallback
could be built; never a stack trace.

## V7. Tests without keys or network (US3 scenario 3, FR-024, SC-001, SC-006)

```bash
uv sync --locked
env -u OPENAI_API_KEY -u TAVILY_API_KEY make test     # uv run pytest
make lint                                             # ruff check + ruff format --check
```

Expected: all tests pass in under 2 minutes, with no network access (the suite blocks sockets).
The integration suite contains:
- one test per challenge scenario (1–10), asserting: router decision and plan; tools called with
  their arguments (for example `get_receivables_schedule(start_date=end_date=2026-12-06)` for
  scenario 3 with the frozen clock `2026-12-07T10:00-03:00`); that step 2's prompt contained step
  1's findings; that `advance` ran once per step; and the response contract (validated against
  `contracts/openapi.yaml`);
- clarify path; router invalid twice → clarify; unknown `user_id`; cross-merchant isolation; one
  agent failing in a parallel step (the other's findings are kept); personality fallback.

Unit tests cover the `RoutePlan`/`RouterDecision` validators, relative date resolution in São
Paulo time, password removal (synthetic numbers) and the chunker (FAQ items, sections, error-table
forward-fill).

## Stop

```bash
make down    # docker compose down (volumes kept; add -v to wipe the knowledge base)
```
