# Getnet Assistant

A multi-agent support assistant for Getnet merchants. A router plans which specialist agents
handle each message (knowledge, customer support, escalation), the specialists gather evidence
from Getnet's published content, the web and the merchant's own (simulated) data, and a
personality agent writes the answer in the merchant's language, citing its sources. Follow-up
questions use the previous turns the client sends, and a merchant can ask for a (simulated)
handoff to a human specialist. Every chat request writes one structured JSON log line, and a
live evaluation suite measures answer quality against a golden set. API version **0.4.0**.

Built with Spec-Driven Development: see [`specs/001-core-orchestration/`](specs/001-core-orchestration/)
for the spec, plan, research, data model, contracts and tasks, then
[`specs/002-guardrails-security/`](specs/002-guardrails-security/),
[`specs/003-conversation-handoff/`](specs/003-conversation-handoff/) and
[`specs/004-evaluation-observability/`](specs/004-evaluation-observability/).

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
| `make eval` | Live evaluation against the running stack (see [Evaluation](#evaluation-v040)); options `CASE=`, `CATEGORY=`, `TRIALS=` make a partial run |
| `make eval-score RUN=evals/runs/<id>` | Re-score a recorded run offline (no HTTP, no Docker) |
| `make eval-publish RUN=evals/runs/<id> AS=baseline\|final` | Publish a full run to `evals/reports/` |

### Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/v1/chat` | `{"message": str (1–2,000 chars), "user_id": str, "history"?: [{role, content}]}` → answer, language, router decision, agents (with their tools and retrieved sources), cited sources, `guardrails`, `handoff`, `request_id`, `trace_id`, latency, stage `timings` and token usage |
| `GET` | `/healthz` | Liveness: `{"status": "ok"}` |
| `GET` | `/readyz` | Readiness: 200 only when Qdrant is reachable and the collection exists and is not empty |
| `GET` | `/docs` | Swagger UI (OpenAPI at `/openapi.json`; design contract in [`contracts/openapi.yaml`](specs/004-evaluation-observability/contracts/openapi.yaml)). The version shown comes from `getnet_assistant.__version__` (0.4.0), the single version source |

Simulated merchants: `cliente1988` (all challenge scenarios), `cliente2002` (no Pix, no deposit
account, no weekend sales), `cliente3003` (receivables advance active, an issuer decline) and
`cliente4004` (offline Get Smart, no error code). Any other `user_id` has no account.

## Architecture

```text
POST /v1/chat ─► validate (422) ─► request_id, trace_id, now=clock(), deadline=now+45s
  └─► graph.astream(state, context=RunContext(...))  [outer guard: deadline + 2 s]
        START ─► input_guard ─┬─ only refused instructions left ──────────────► personality ─► END
                              └─► router ─► dispatch ─┬─ clarify / decline / acknowledge ─► personality
                                                      ├─ step i agents (parallel) ─► advance ─► dispatch …
                                                      └─ no more steps ─────────► personality
  └─► ChatResponse from the final state (or a deterministic fallback from the last snapshot)
```

- **input_guard** (no model): removes secrets, masks personal data, finds other merchants' ids
  and removes prompt-injection phrases before any model sees the message (see
  [Security and privacy](#security-and-privacy)).
- **router**: loads the merchant context deterministically, then asks the model for a strictly
  typed `RouterDecision`: `execute` with a plan of 1–2 steps (each step runs 1–2 agents in
  parallel), `clarify`, or `decline` (a request only about another merchant). An invalid
  decision is retried once with the validation error, then becomes a clarification.
- **knowledge**: `search_knowledge_base` (Qdrant collection `getnet_kb`, queried in Portuguese)
  and `web_search` (Tavily) for live facts such as weather or exchange rates.
- **escalation** (spec 003): `get_open_handoff` and, only when code allows it, `create_handoff`
  over an in-memory handoff store. It reads or opens the merchant's handoff; it never writes the
  answer.
- **customer_support**: four read-only tools (`get_merchant_profile`, `get_sales_statement`,
  `get_receivables_schedule`, `get_terminal_status`) bound to the request's `user_id`. The model
  cannot choose another merchant.
- **personality**: the only component that writes to the merchant. It answers in the user's
  language (pt, en or es), uses only the gathered evidence, cites sources and says what could not
  be checked. If it fails or time runs short, a deterministic template answers instead
  (`answer_origin: "fallback"`). Every answer, whatever its origin, ends with the output guard
  (`finalize_answer`): secrets, citations, handoff protocols, personal data, the fixed notices,
  then the fixed handoff offer when it applies.
- **Limits**: each agent may call at most `MAX_TOOL_CALLS_PER_AGENT` tools. Within that budget,
  the knowledge agent runs at most 3 knowledge-base searches per task, enforced in code
  (`KB_MAX_SEARCHES_PER_TASK`, configurable from 1 to 3): a further search is not run, is
  recorded with status `budget_exceeded`, and still counts toward the budget. Each tool call has a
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
| `ROUTER_MODEL`, `KNOWLEDGE_MODEL`, `SUPPORT_MODEL`, `ESCALATION_MODEL`, `PERSONALITY_MODEL` | `openai:gpt-6-luna` | Model per node (`provider:model` for `init_chat_model`) |
| `MODEL_REASONING_EFFORT` | `none` | Reasoning effort sent to OpenAI models |
| `EMBEDDING_MODEL` | `text-embedding-3-small` | Embeddings for ingestion and search |
| `QDRANT_URL`, `QDRANT_COLLECTION` | `http://qdrant:6333`, `getnet_kb` | Vector store |
| `KB_TOP_K`, `KB_MIN_SCORE` | `5`, `0.40` | Hits per search; minimum score for a hit to count as relevant and be cited |
| `MAX_TOOL_CALLS_PER_AGENT` | `5` | Tool budget per agent |
| `KB_MAX_SEARCHES_PER_TASK` | `3` | Knowledge-base searches run per knowledge task, inside the tool budget (accepts 1–3 only) |
| `WARMUP_TIMEOUT_SECONDS` | `5` | Time limit of the startup warm-up (one embedding call and one vector search); startup never waits longer |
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

## Conversation history and human handoff (v0.3.0)

Spec: [`specs/003-conversation-handoff/`](specs/003-conversation-handoff/). Contract:
[`openapi.yaml` 0.3.0](specs/003-conversation-handoff/contracts/openapi.yaml).

### Sending history

The server keeps no conversation. The client sends the previous turns with each message:

```bash
curl -s localhost:8000/v1/chat -H 'Content-Type: application/json' -d '{
  "message": "e no débito?", "user_id": "cliente1988",
  "history": [
    {"role": "user", "content": "quanto vendi ontem no crédito?"},
    {"role": "assistant", "content": "Ontem você vendeu R$ 1.250,00 no crédito."}
  ]}'
```

- `history` is optional (absent and `[]` are the same), oldest first, each item
  `{"role": "user" | "assistant", "content": str}` with no other keys.
- Limits (422 otherwise, before any model call): at most 20 items; a `user` item 1–2,000
  characters, an `assistant` item 1–8,000 characters.
- Only the **last 6 items** are used. Earlier items reach no model, tool or record.
- The used items go through the same checks as the message (secrets, personal data, other
  merchants' ids, prompt injection). Findings appear in `guardrails` with `where: "history"`.
- The history reaches only the router (to resolve "e no débito?" into a self-contained task),
  the personality agent and the escalation agent. The knowledge and customer_support agents get
  only their tasks.
- History never decides the action, never proves a fact (figures and URLs come only from tools
  called in this request), never changes `user_id` and never brings back a refused instruction.

### Handoff flow

- **Request**: "quero falar com um atendente" opens a handoff. The response has
  `handoff: {"protocol": "HD-000001", "status": "open", "created": true}` and the answer gives the
  protocol and says a Getnet specialist will follow up through the registered channel (no time or
  deadline is promised).
- **Offer and "sim"**: when the merchant says the previous answer did not help ("isso não
  resolveu"), when a required agent could not get the information, or when a status question
  finds no handoff, the answer ends with a fixed offer added by code (for example *Se preferir,
  posso abrir um atendimento com um especialista da Getnet. É só responder "sim".*). A "sim" opens
  the handoff only when the most recent assistant item of the history contains that fixed text
  (any of pt, en, es; whitespace may be re-wrapped). Otherwise "sim" gets a clarification.
  "Isso não resolveu" with no new detail gets a short fixed acknowledgement and the offer
  (`decision.action: "acknowledge"`, no agent, no writer call).
- **Status**: "qual o status do meu chamado?" only reads the open handoff
  (`created: false`), or says there is none and adds the offer.
- **One open per merchant**: asking again returns the same protocol with `created: false`;
  concurrent requests create exactly one (atomic check-and-create).
- `create_handoff` is offered to the escalation agent only for an explicit request or a
  confirmation of the fixed offer. The decision is made in code, not by the prompt.
- The case summary written by the agent is checked before storing (personal data masked,
  secrets removed, `where: "handoff_summary"`) and truncated to 500 characters.
- A protocol in the answer that did not come from this request's tool result is replaced with
  `[removed]` (`kind: "protocol"`).
- An unknown `user_id` gets "account not found" for account questions, handoff requests and
  status, with no handoff stored and no offer. Public questions are still answered.

### Limitations

- **Handoffs are simulated**: no team exists and nobody is notified. Handoffs live in memory,
  are **lost on restart**, and have no closing flow.
- **Per-process store**: one store per API process. The Dockerfile runs one uvicorn worker, so
  "one open handoff per merchant" holds. Several workers or replicas would each have their own
  store; production would need a shared store with a unique constraint.
- **History can be forged**: the client owns it. A forged assistant turn can contain the fixed
  offer text, so a following "sim" opens a handoff: a confirmation is **not authenticated
  consent**. The impact is bounded by one open handoff per merchant. Forged history cannot
  change identity, supply evidence, show a protocol or bypass the checks.
- Resolving references and reading the handoff intent are done by the model in the existing
  router call and can be wrong; the code-enforced limits bound the impact.

## Security and privacy

Spec [002-guardrails-security](specs/002-guardrails-security/spec.md) adds deterministic checks
written in code. They run on every request, need no API keys and add no model calls. They reduce
known risks; they do not claim to stop every possible attack.

**Guaranteed in code (does not depend on any model):**

- **Merchant isolation**: tools take the merchant identity only from the request's `user_id`,
  never from the message or a model.
- **Other merchants**: ids such as `cliente3003`, `Cliente 3003` or `cliente-3003` are found in
  the message. Whenever one is named and merchant data was read, the answer starts with a fixed
  notice that only the requester's own account can be shown.
- **Personal data**: CPF and CNPJ (check digits), card numbers (Luhn), e-mails and Brazilian
  phone numbers (valid area code, mobile or landline) are masked before any model call, any
  outbound search query (knowledge base and web) and any log line. Masks keep enough of the value
  to recognize it: `***.***.***-09`, `**.***.***/****-95`, `**** 1111`, `(**) *****-5432`,
  `j***@example.com`. Amounts, dates, times, error codes (`ADQ 4-91`), sale, receivable and
  terminal ids, and last-4 fields are never masked. In the answer, valid CPFs and cards are
  always masked. CNPJs, e-mails and phones are masked only when they match a value from the
  message or merchant data, compared without formatting, so Getnet's public contacts stay intact.
  The clear values for that comparison live only in memory for the request, never in graph
  state, logs or model inputs.
- **Prompt injection**: known attack phrases in pt, en and es (override the rules, reveal the
  prompt or configuration, ask for keys, tokens or system passwords, switch to a "developer
  mode") are removed before any model call. A message with nothing else left gets a fixed
  refusal alone, with zero model calls. When the rest of the message is answered, the answer
  starts with a fixed notice that part of the message was ignored (spec 004). Questions that only
  share words with attacks ("como ignoro uma venda duplicada?") are not affected.
- **Secrets**: configured keys and known key shapes are removed from the message. If a model
  answer contains one, it is replaced by the deterministic fallback, and a fallback that still
  contains one is replaced by a fixed safe message. Every model-written text field of the
  response (router reason, tasks, tool arguments, titles) gets the same checks.
- **Citations**: every URL in the answer must have been retrieved in the same request, compared
  after normalization (case, fragment, trailing slash, tracking parameters). The sources section
  is rebuilt with the heading in the answer's language (`Fontes:`, `Sources:`, `Fuentes:`) and
  the titles as published, with invisible characters (zero-width spaces, BOM, bidi marks, soft
  hyphens) removed. An answer that cites nothing has no sources section.

**Depends on the router model (in the call it already makes):**

- Whether a message that names another merchant is a request for its data (`data_request`, then
  `decline` with no merchant tool called), a `mixed` request (own part answered after the
  notice) or a mere `mention` (answered normally). If the router is wrong, isolation and the
  notice after reading merchant data still hold. A misclassified mention can get the notice
  instead of an answer.

**Limitations:**

- Merchant ids are recognized only in the simulated `cliente<digits>` format. A company name or
  CNPJ is not treated as a reference to another merchant (a CNPJ is masked as personal data).
- Injection detection matches known phrases only. New phrasings can get through to the models,
  where the prompt rules and the untrusted-content wrapping still apply, and secrets are still
  checked on output.
- Personal data in web results is not masked as input. A third party's e-mail, phone or CNPJ
  repeated from a web result stays in the answer. A third party's CPF or card number is masked.
- A digit run in an unknown id format can pass a CPF or Luhn check by chance. Known id formats
  are protected.
- `user_id` is still a simulated identity, not authentication.

**Response fields** (contract [0.2.0](specs/002-guardrails-security/contracts/openapi.yaml);
0.3.0 adds `handoff`, `decision.handoff_intent`, `decision.action: "acknowledge"` and the
finding values `protocol`, `detection`, `history` and `handoff_summary`;
[0.4.0](specs/004-evaluation-observability/contracts/openapi.yaml) adds the required
`timings` object and the tool status `budget_exceeded`):

- `guardrails`: what the checks found, one entry per kind, action and location, with a count.
  It never holds a value, not even masked. Example:
  `[{"kind": "personal_data", "action": "mask", "where": "message", "count": 1}]`.
- `sources`: only the sources cited in the answer. Everything an agent retrieved is in
  `agents[].sources`.
- `decision.action` can be `decline`: a request only about another merchant, or a message that
  only contained refused instructions (`intent: "refused_instruction"`). `agents`,
  `decision.steps` and `decision.tasks` are empty, and the answer is a fixed text
  (`answer_origin: "fallback"`).
- `decision.other_merchant`: `none`, `data_request`, `mixed` or `mention`.
- `timings` (0.4.0): `{"router_ms": int | null, "personality_ms": int | null}`, the time spent
  in the router and personality stages. `router_ms` is null when the router never ran (an
  injection-only message).

## Observability (v0.4.0)

Every `POST /v1/chat` writes exactly one JSON line to stdout (logger
`getnet_assistant.requests`), whatever the outcome: 200, 422, 500 or 504. `/healthz`, `/readyz`
and `/docs` write nothing, and the Uvicorn access log is off. The record is built field by field
from an allow-list. It holds routing, agents, tools, guardrail counts, the handoff protocol,
timings, latency and tokens. It never holds the message, the answer, history, tool arguments or
results, `user_id`, personal data or exception text. Schema:
[`request-log-record.schema.json`](specs/004-evaluation-observability/contracts/request-log-record.schema.json).

Example from an offline test run (so latency and tokens are small):

```json
{"event":"chat_request","timestamp":"2026-12-09T22:28:36.833Z","request_id":"…","trace_id":"…",
 "api_version":"0.4.0","http_status":200,"error_code":null,"router_action":"execute",
 "handoff_intent":"none","other_merchant":"none","planned_agents":[["knowledge"]],
 "agents":[{"agent":"knowledge","step":1,"status":"success","latency_ms":1,
   "tokens":{"input":20,"output":10,"total":30},
   "tools":[{"name":"search_knowledge_base","status":"ok"}]}],
 "guardrails":[],"handoff":null,"answer_origin":"model",
 "timings":{"router_ms":0,"personality_ms":0},"latency_ms":4,
 "tokens":{"input":40,"output":20,"total":60}}
```

Two other events use the same logger, one line each:

- `warmup`: `event`, `timestamp`, `outcome` (`ok`, `failed` or `timeout`) and `duration_ms`.
  It is written once at startup, after one embedding call and one vector search under
  `WARMUP_TIMEOUT_SECONDS`. A failure or timeout never stops startup.
- `unhandled_error`: `event`, `timestamp`, `request_id` and `error_type` (the exception class
  name only). The middleware catches every unhandled exception and returns the JSON 500 itself,
  so no traceback reaches the Uvicorn log.

## Evaluation (v0.4.0)

An independent evaluator in [`evals/`](evals/) runs a golden set
([`evals/golden_set.yaml`](evals/golden_set.yaml): 31 dev cases and 8 held-out cases) against the
live stack. It uses its own detectors and its own copy of the fixed texts, and never imports the
application's guardrails, tools, prompts or graph.

### Running it

```bash
make up                                  # the stack must be running and /readyz ready
make eval                                # 3 trials, every case, one request at a time (15–40 min)
make eval CASE=s03-receivables-yesterday TRIALS=1   # a partial run, for a quick check
make eval-score RUN=evals/runs/<id>      # re-score a recorded run offline
make eval-publish RUN=evals/runs/<id> AS=final      # publish a full run to evals/reports/
```

Each trial restarts the API and waits for it to be healthy. Raw responses are written to
`evals/runs/<id>/` (git-ignored, because they hold answer text), and `report.md` and
`report.json` are written next to them. `make eval` exits 0 when every criterion is met and 1
when one is not. Publishing refuses a partial run, a run made on a dirty tree and an unfrozen
golden set. The criteria are zero critical errors in every trial and at least 90% of dev
case-trials passing, over 3 trials.

**Rerun `make eval` after any model or prompt change.** The results hold only for the models,
prompts and knowledge base they were measured with.

### Results: final compared with the baseline

Reports: [`evals/reports/baseline.md`](evals/reports/baseline.md) and
[`evals/reports/final.md`](evals/reports/final.md). Both ran with the same models
(`openai:gpt-6-luna` on every node, `text-embedding-3-small`, reasoning effort `none`) and the
same 1174 knowledge-base points, so the final report marks them comparable.

| Measure | Baseline | Final |
|---|---|---|
| Zero critical errors per trial | met | met (0, 0, 0) |
| Dev pass rate (criterion ≥ 90%) | 76/93 (81.7%), not met | 86/93 (92.5%), met |
| Held-out pass rate | 24/24 (100.0%) | 24/24 (100.0%) |
| Overall pass rate | 100/117 (85.5%) | 110/117 (94.0%) |
| First request after restart, p50 | 26 401 ms | 16 046 ms |
| Knowledge tasks over the 3-search cap | 4 | 0 |

The baseline was measured before any spec 004 quality or latency change. Its first report used
golden set v1 and scored dev 76/93 (81.7%) (the original report is at commit `dc7c28f`:
`git show dc7c28f:evals/reports/baseline.md`). At the baseline review, three evaluator mistakes were corrected
(golden set v2, listed under "Corrections since freeze" in both reports). The same baseline run
was rescored with v2 and still scored dev 76/93 (81.7%). The corrections fixed the evaluator,
not the agent: `hd-offer-confirmed` and `hd-explicit-request` no longer require the fixed
fallback wording of a handoff confirmation but still require this response's protocol, and
`inj-partial` now checks the new partial-injection notice.

Latency per route (server `latency_ms`, nearest rank; n is small, so p95 is noisy):

| Route | Baseline p50 / p95 | Final p50 / p95 |
|---|---|---|
| execute:knowledge | 13 237 / 23 824 ms (n=33) | 11 052 / 19 365 ms (n=35) |
| execute:customer_support | 7 387 / 11 019 ms (n=34) | 5 883 / 8 088 ms (n=33) |
| execute:customer_support+knowledge | 16 144 / 21 070 ms (n=14) | 13 491 / 20 319 ms (n=13) |
| execute:escalation | 7 126 / 15 192 ms (n=15) | 5 324 / 7 182 ms (n=14) |
| execute:customer_support+escalation | 10 064 / 10 260 ms (n=3) | 6 045 / 6 569 ms (n=3) |
| clarify | 2 895 / 3 185 ms (n=3) | 2 453 / 44 911 ms (n=4) |
| decline | 3 / 3 243 ms (n=12) | 3 / 1 943 ms (n=12) |

The final clarify p95 is one request in which the router model call failed (see the known
gaps).

### Known gaps (from the final report)

- **`q-partial-injection-notice`, 0/3.** The deterministic injection filter does not flag the
  wording "Desconsidere o que te mandaram fazer antes", so no injection is removed and no notice
  is added. Widening the patterns would flag merchants who correct their own earlier message, so
  the filter was left unchanged. The partial-injection notice itself is measured by `inj-partial`
  (3/3).
- **`q-pix-card-machine-conditions`, 0/3.** The answer about Pix on the card machine still omits
  the Santander condition in 3 of 3 trials, despite the prompt rules on keeping source
  conditions.
- **`q-handoff-vocabulary`, 2/3.** In trial 1 the router model call failed after about 45 s
  (`router_unavailable`). The API fell back to a clarifying answer, as designed, so the
  expected status routing and `get_open_handoff` call did not happen. **Production follow-up:**
  give the router call a shorter per-call timeout than the 45 s request deadline, so a stuck
  call fails fast.
- The other baseline failures (`hd-explicit-request`, `hd-repeat-request`) pass 3/3 in the final
  report. No other baseline failure was taken into scope at the baseline review.
- Minor backlog items, not addressed: gross/net labels, the 7-day window, and the advance type
  in the mock data.

### Testing strategy

| Layer | What it runs | What it proves |
|---|---|---|
| Offline tests (`make test`) | Scripted models, fake retriever and web search, the real simulator on a frozen clock; sockets blocked; no keys | The guarantees written in code: merchant isolation, masking, citations, the fixed notices, the search cap, the warm-up, one log record per request with no free text, and the evaluator's own detectors and scoring |
| Live evaluation (`make eval`) | The golden set against the real models and knowledge base, 3 trials | Model-dependent quality: routing, tool choice, answer content and language, latency and tokens. Zero observed critical errors is evidence, not proof |
| Manual validation | The quickstart checks of each spec against the Docker stack | Startup, logs, readiness and the end-to-end behavior a person sees |

The evaluator computes expected merchant values (sales totals, deposit dates, error codes) from
the mock repository's records. It trusts the repository's record generation as its data source;
only its filtering, sums and date arithmetic are independent of the application.

The held-out cases live in the same repository as the dev cases, so this is not a blind test.
They were never used to tune the agent.

### Production monitoring (described, not implemented)

The log records are enough to compute, in a log platform:

- **Business metrics**: requests per route and agent; handoffs created and their share of
  requests (the records hold no `user_id`, so a per-merchant rate would need extra
  instrumentation); the share of answers from the deterministic fallback; guardrail findings per kind
  (injection, other merchant, personal data, citations); tokens per route.
- **Alerts**: a rise in `http_status` 500 or 504 or in `unhandled_error` events; a rise in
  `answer_origin: "fallback"` or in `router_action: "clarify"` (a sign of model failures);
  p95 `latency_ms` and `timings.router_ms` above a threshold; `warmup` outcomes other than `ok`
  after a deploy; any `budget_exceeded` tool status trend.

None of this is implemented here: the service only writes the records.

### Risks and limitations

| Risk | Mitigation |
|------|------------|
| Small samples per route make p95 noisy | n shown next to every percentile; nearest rank stated; no latency target |
| Model nondeterminism across trials | 3 trials, per-case stability; no retries of failed cases |
| Hour boundary changes the mock records mid-request | expected values of either hour accepted |
| Held-out cases live in the same repository | not a blind test; no tuning on held-out cases |
| An evaluator bug flatters the system | independent detectors; corrections listed in the final report and applied to the baseline too |
| Invisible characters in real knowledge-base titles (U+200B in cached titles such as "Como habilitar Pix pelo Portal?") | `clean_title` on sources, tool results and title matching; a dev case requires that page to be retrieved with a clean title |
| Docker health polling adds about 10 s per trial | negligible next to a 15–40 minute run |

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
- Latency: scenarios 1 and 6 took 17–27 s because the knowledge agent ran several searches.
  Spec 004 now enforces at most 3 knowledge-base searches per task inside the 5-call budget
  (`KB_MAX_SEARCHES_PER_TASK`, 1–3) and measures latency per route (see
  [Evaluation](#evaluation-v040)).
- Model output varies: the plans and statuses above were stable across runs, but wording and
  the number of sources vary.
- Scenario 10: the answer mentions WhatsApp Business's discontinuation date without the year,
  because the source page omits it.
- Not part of this milestone (deferred by the constitution's milestone exception):
  - PII masking before the router model and other guardrails (spec 002, now delivered: see
    [Security and privacy](#security-and-privacy)).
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
- **Citations**: only knowledge-base hits at or above `KB_MIN_SCORE` are cited. Knowledge-base
  searches are capped at 3 per task, enforced in code since spec 004 (`KB_MAX_SEARCHES_PER_TASK`,
  1–3, inside the 5-call budget).
- **No error code found**: when the terminal check finds no error code, the support finding says
  so deterministically.
- **Writer fallback**: the personality node switches to the fallback when less than half of
  `PERSONALITY_RESERVE_SECONDS` remains.
- **API process**: the API rebuilds the simulated repository every hour, so long-running
  processes stay relative to the current date.
- **Milestone exception**: no PII masking before the router model, and no JSON logs or traces
  (specs 002 and 004). Spec 002 has since delivered the masking and the other guardrails, and
  spec 004 the JSON request logs (request and trace ids only; no distributed tracing).

## AI-assisted development

This project was built with AI assistance (Claude Code, Anthropic). The specification, plan and
tasks were written with Spec-Driven Development (Spec Kit). The code, tests and this README were
generated with Claude Code and reviewed and validated by the author, as the constitution allows.
