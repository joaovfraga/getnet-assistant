# Getnet Assistant

![Python](https://img.shields.io/badge/Python-3.12-18181b?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-API-18181b?style=flat-square&logo=fastapi&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-orchestration-18181b?style=flat-square&logo=langchain&logoColor=white)
![Qdrant](https://img.shields.io/badge/Qdrant-vector%20store-18181b?style=flat-square)
![OpenAI](https://img.shields.io/badge/OpenAI-models-18181b?style=flat-square&logo=openai&logoColor=white)
![React](https://img.shields.io/badge/React-18-18181b?style=flat-square&logo=react&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-18181b?style=flat-square&logo=docker&logoColor=white)
![Spec Kit](https://img.shields.io/badge/Spec%20Kit-SDD-18181b?style=flat-square&logo=github&logoColor=white)

A multi-agent AI support system for Getnet merchants, built with LangGraph, FastAPI and Qdrant.
A router orchestrates specialized agents that gather evidence from Getnet's documentation, live
web search and simulated merchant data; a personality agent turns that evidence into a grounded,
cited answer in the merchant's language.

It combines guardrails enforced in code, conversation history, a simulated human handoff and an
independent evaluation with the **Getnet Agent Studio**, an interactive environment for
inspecting agent execution, retrieval evidence and performance metrics. API version **0.5.0**.

<img src="docs/images/studio-playground.png" alt="Getnet Agent Studio: a cited answer in the Playground" width="720">

<sub>Getnet Agent Studio Playground: the answer to challenge question s05, in the merchant's language, with its cited sources.</sub>

---

**Overview:** [The challenge](#the-challenge) · [Results](#results) ·
[Getting started](#getting-started) · [Getnet Agent Studio](#getnet-agent-studio)<br>
**Engineering:** [System architecture](#system-architecture) · [Design decisions](#design-decisions) ·
[Spec-Driven Development](#spec-driven-development) · [Knowledge base and RAG](#knowledge-base-and-rag) ·
[Guardrails and security](#guardrails-and-security) ·
[Conversation and human handoff](#conversation-and-human-handoff) ·
[Evaluation and observability](#evaluation-and-observability)<br>
**Reference:** [Testing strategy](#testing-strategy) · [API reference](#api-reference) ·
[Limitations and path to production](#limitations-and-path-to-production)

## The challenge

Getnet asked for a multi-agent system, built with Spec-Driven Development, in which at least
three agents cooperate to answer merchants: a router, a knowledge agent grounded in Getnet's
website (RAG plus web search) and a customer support agent that reads the merchant's data, behind
an HTTP endpoint, containerized and tested. Bonus items: a fourth agent, guardrails, a human
handoff, and an evaluation and observability strategy.

**Required**

| Requirement | Delivered |
|---|---|
| Router Agent | Plans 1–2 steps per message; the agents of a step run in parallel, and findings pass to the next step |
| Knowledge Agent: RAG and web search | `search_knowledge_base` over 1,174 chunks of Getnet content in Qdrant; `web_search` (Tavily) for live facts |
| Customer Support Agent: at least 2 tools | 4 read-only tools, bound to the request's `user_id` |
| `POST` endpoint with a JSON response | `POST /v1/chat` (FastAPI), with an OpenAPI contract |
| Docker | `make up` starts Qdrant, the ingestion, the API and the Studio |
| Testing | 1,195 offline tests and a live golden-set evaluation ([strategy](#testing-strategy)) |
| Spec-Driven Development | 5 incremental specs with GitHub Spec Kit, one per API version |

**Bonus**

| Bonus item | Delivered |
|---|---|
| Fourth agent | Escalation Agent (human handoff), plus a Personality Agent as the single writer: 5 agents in total |
| Guardrails | Input and output guards in code: secrets, personal data, other merchants, prompt injection, citations |
| Human handoff | On request, or offered when an answer did not help; one open handoff per merchant (per API process) |
| Evaluation and observability | 39 golden cases × 3 trials, JSON request logs and live metrics in the Studio |

## Results

| 30/30 | 94.0% | 92.5% | 100% | 0 | 1,195 |
|:-:|:-:|:-:|:-:|:-:|:-:|
| Trials passed on the ten questions of the brief | Overall pass rate | Dev pass rate (criterion ≥ 90%) | Held-out pass rate | Observed critical errors | Automated tests, no keys or network |

From baseline to final, the overall pass rate went from 85.5% to 94.0% and the dev pass rate
from 81.7% to 92.5%; the held-out cases (8 cases never used to tune the agents) and the ten
questions of the brief passed every trial in both runs.

Live evaluation of API 0.4.0: 39 golden cases, 3 trials each. Critical errors are another
merchant's data, a clear CPF or card number, an unretrieved URL, an invented protocol, an
unrequested handoff and a promised handoff deadline. API 0.5.0 adds the Studio and changes no
prompt, model or agent logic (equivalence tests); it was not re-measured. Details in
[Evaluation and observability](#evaluation-and-observability).

## Getting started

### Prerequisites

- Docker and Docker Compose v2
- `make` (included with the Xcode Command Line Tools on macOS and in most Linux distributions;
  without it, run `docker compose up --build` instead of `make up`)
- OpenAI API key
- Tavily API key (optional, for live web search)

### 1. Configure the environment

Create a local environment file from the provided template:

```bash
cp .env.example .env
```

Add your API keys to `.env`:

```env
OPENAI_API_KEY=your_openai_api_key
TAVILY_API_KEY=your_tavily_api_key
```

See [Configuration](#configuration) for additional settings.

### 2. Start the application

```bash
make up
```

Docker Compose starts all four services: Qdrant, the ingestion pipeline, the Assistant API and
Getnet Agent Studio.

The first startup may take several minutes while Getnet's documentation is processed and
indexed. Subsequent startups reuse persistent storage and skip unchanged sources.

### 3. Access the application

| Service | URL |
|---|---|
| Getnet Agent Studio | [localhost:3000](http://localhost:3000) |
| Swagger UI (Assistant API) | [localhost:8000/docs](http://localhost:8000/docs) |
| Readiness check | [localhost:8000/readyz](http://localhost:8000/readyz) |

The readiness endpoint confirms when the knowledge base is available.

> **Note:** the first conversation after a restart may take much longer while the connections
> to the model provider warm up. Before a demo, send one message first.

### 4. Make your first request

Open Getnet Agent Studio, select a simulated merchant, and start a conversation, or run one of
the guided scenarios. Alternatively, call the API directly:

```bash
curl -X POST http://localhost:8000/v1/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "When will the money from yesterday'\''s sales be deposited?",
    "user_id": "cliente1988"
  }'
```

### 5. Development and testing

Local development and testing require [uv](https://docs.astral.sh/uv/) 0.13+ and Node.js 22+.

| Command | Description |
|---|---|
| `make up` | Build and start all services |
| `make down` | Stop all services, preserving persistent data |
| `make ingest` | Run incremental knowledge base ingestion |
| `make test` | Run backend tests |
| `make lint` | Run linting and formatting checks |
| `cd studio && npm ci && npm test` | Run frontend tests |
| `make eval` | Run live golden-set evaluation (15–40 min) |

Automated backend and frontend tests require no API keys or external network access after
dependencies are installed.

## Getnet Agent Studio

An interactive environment for testing, inspecting and evaluating the multi-agent system:
orchestration decisions, tool calls, retrieved evidence, guardrails and performance metrics. It
is a static React app served by nginx, which proxies the API; it has no backend of its own and
holds no keys.

- **Playground**: pick a merchant and chat over several turns. Each answer has an execution
  trace: the router's plan, each agent in step order, every tool call with its arguments, the
  ranked chunks behind each search with score and source, the handoff and the guardrail
  findings.
- **Scenarios**: 18 guided scenarios filterable by capability, including the ten questions of
  the brief. Run opens the Playground with the right merchant.
- **Evals & Observability**: live metrics of the session (requests, errors, latency per agent,
  tools, guardrails) and the two published evaluation reports.

<table>
  <tr>
    <td width="50%" valign="top"><img src="docs/images/studio-playground.png" alt="Playground: the answer with its cited sources" width="100%"><br><sub>Playground: the answer, in the merchant's language, with its cited sources</sub></td>
    <td width="50%" valign="top"><img src="docs/images/studio-execution-trace.png" alt="Playground: the execution trace of a multi-agent answer" width="100%"><br><sub>Execution trace of challenge question s05: Customer Support Agent, then Knowledge Agent</sub></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="docs/images/studio-retrieval.png" alt="Playground: the ranked chunks behind a knowledge-base search" width="100%"><br><sub>Retrieval detail: the chunk behind the answer comes from the cited Get Ajuda page</sub></td>
    <td width="50%" valign="top"><img src="docs/images/studio-scenarios.png" alt="Scenarios: 18 guided scenarios filterable by capability" width="100%"><br><sub>Scenarios: guided cases, including the ten questions of the brief</sub></td>
  </tr>
  <tr>
    <td width="50%" valign="top"><img src="docs/images/studio-session.png" alt="Evals and Observability: metrics of this session" width="100%"><br><sub>This session: latency per agent, tools, guardrails and traces</sub></td>
    <td width="50%" valign="top"><img src="docs/images/studio-evaluation.png" alt="Evaluation: published results of API 0.4.0" width="100%"><br><sub>Evaluation: the published reports (API 0.4.0), with the brief's ten questions at 30/30</sub></td>
  </tr>
</table>

- Studio session data and conversation history are kept in the browser tab and are not
  persisted by the API.
- Retrieved text is rendered as plain text, and the merchant context shown comes from an
  allow-listed projection of the mock data (no CNPJ, legal name, card or account digits).
- For development: `cd studio && npm ci && npm run dev` (<http://localhost:5173>). Built with
  React, Vite, Tailwind CSS, shadcn/ui patterns, Radix UI, Lucide icons and the Geist typeface.

---

## System architecture

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/architecture-dark.svg">
  <img src="docs/images/architecture.svg" alt="Architecture: input guard, router, specialist agents, personality agent and output guard inside the Assistant API" width="880">
</picture>

**How a message flows:**

1. The **input guard** (code) removes secrets and known prompt-injection phrases, masks personal
   data and flags other merchants' ids before any model sees the message.
2. The **router** loads the merchant context and returns a typed decision: `execute` with a plan
   of 1–2 steps, `clarify`, or `decline`. An invalid decision is retried once, then becomes a
   clarification.
3. The **specialist agents** of each step run in parallel and return findings rather than
   user-facing responses. A
   second step receives the first step's findings (for example, the terminal's error code
   before searching for its fix).
4. The **personality agent** writes the only answer, in the merchant's language, from the
   findings, citing its sources. If it fails or time runs short, a deterministic fallback
   answers.
5. The **output guard** (code) checks secrets, citations, handoff protocols and personal data,
   and adds the fixed notices. The response and one JSON log line go out.

**Agents and tools:**

| Agent | Role | Tools |
|---|---|---|
| Router | Plans which agents run, in which order | None (typed output) |
| Knowledge | Getnet's content and live facts | `search_knowledge_base`, `web_search` |
| Customer Support | The merchant's own data, read-only | `get_merchant_profile`, `get_sales_statement`, `get_receivables_schedule`, `get_terminal_status` |
| Escalation | Reads or opens a human handoff | `get_open_handoff`, `create_handoff` (only when code allows) |
| Personality | Writes the answer in pt, en or es | None |

**Limits, enforced in code:** at most 5 tool calls per agent, at most 3 knowledge-base searches
per task, a 10 s timeout per tool call, up to 2 retries for transient errors, and a 45 s deadline
per request that bounds every model call, with 8 s kept for the writer. Retrieved text reaches
the models wrapped as untrusted data. Details: [plan](specs/001-core-orchestration/plan.md) and
[data model](specs/001-core-orchestration/data-model.md).

**Tech stack:**

| Layer | Technology |
|---|---|
| Orchestration | LangGraph, typed state and decisions with Pydantic |
| API | FastAPI, Uvicorn, Python 3.12 (uv) |
| Models | OpenAI `gpt-6-luna` on every model step; `text-embedding-3-small` for embeddings |
| Knowledge base | Qdrant, collection `getnet_kb` |
| Web search | Tavily |
| Studio | React 18, Vite, Tailwind CSS, nginx |
| Packaging | Docker Compose: `qdrant`, `ingest`, `api`, `studio` |

## Design decisions

**Dynamic multi-agent orchestration.** Instead of one agent with every tool, each agent sees only its task and
its tools, so prompts stay small and the merchant's data tools never sit next to web search.
The router chooses sequence or parallelism per message: dependent work runs in order, with
findings passed along; independent work runs at the same time. *Trade-off:* one more model call
per request, and a routing mistake changes the whole answer, which is why the route and agents are checked in
17 golden cases.

**Centralized response generation.** Specialists return findings rather than user-facing
responses; only the personality agent writes to the merchant.
Tone, language and citations stay consistent whatever agents ran. *Trade-off:* the writer is on
the critical path of every answer, so a deterministic fallback covers its failures.

**Deterministic security controls.** Merchant isolation, masking, citation checks, protocols
and the fixed notices are code that runs on every request, with no model call and no keys, and
is tested offline. The prompts still carry the rules, but the guarantees do not depend on them.
*Trade-off:* pattern-based detection misses new phrasings of prompt injection; this is
documented, and the output checks still apply.

**Bounded agent execution.** Tool budgets, a cap on searches, tool timeouts and a request
deadline bound execution time and model and tool usage. *Trade-off:* a hard question can get a partial answer that
says what could not be checked, rather than an open-ended search.

**Stateless conversation management.** The client sends the previous messages with each
request, and only the last 6 are used, checked like the message. Conversation history is not
persisted on the server; simulated handoffs are stored in memory.
*Trade-off:* the client owns the history, so it can be forged; the impact is bounded (it cannot
change identity, prove facts or bypass the checks).

**Independent evaluation.** The evaluator imports none of the application's guardrails, tools,
prompts or graph, computes expected values from the mock records, and keeps held-out cases that
were never used for tuning. *Trade-off:* the held-out cases live in the same repository, so it is
not a blind test.

## Spec-Driven Development

Every feature was specified before it was built, with [Spec Kit](https://github.com/github/spec-kit):

```
constitution → specify → clarify → plan → tasks → implement → validate (quickstart)
```

Each spec has user stories and requirements, clarifications, research, a plan, a data model,
API contracts, tasks and a quickstart validation, under [`specs/`](specs/). The project's
principles are in the [constitution](.specify/memory/constitution.md).

| Phase | Spec | What it delivered | API |
|---|---|---|---|
| 1 | [001-core-orchestration](specs/001-core-orchestration/) | Router, specialist agents, RAG, simulated merchant data, the chat API | 0.1.0 |
| 2 | [002-guardrails-security](specs/002-guardrails-security/) | Isolation, personal data, injection, secrets, citations | 0.2.0 |
| 3 | [003-conversation-handoff](specs/003-conversation-handoff/) | Conversation history and the human handoff | 0.3.0 |
| 4 | [004-evaluation-observability](specs/004-evaluation-observability/) | Golden-set evaluator, request logs, search cap, timings | 0.4.0 |
| 5 | [005-agent-studio](specs/005-agent-studio/) | The Agent Studio and the opt-in retrieval detail | 0.5.0 |

**AI-assisted development.** Claude Code (Anthropic) was used throughout the development
process, generating most of the implementation, tests, and documentation from the project
specifications. The author defined the requirements and specifications, made architectural and
scope decisions, reviewed the generated changes, and validated the implementation against
automated tests, acceptance criteria, and live evaluation results. The validation of the first milestone
and the deviations from the original plan are in
[docs/development-history.md](docs/development-history.md).

## Knowledge base and RAG

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/rag-pipeline-dark.svg">
  <img src="docs/images/rag-pipeline.svg" alt="RAG pipeline: ingestion, storage in Qdrant, retrieval and generation" width="880">
</picture>

- **Ingestion** (`make ingest`, run once by the `ingest` service): Getnet Brazil pages from the
  sitemap, the `/duvidas/` help center, the Get Ajuda articles, the Get Smart, Get Lite, Get Mini
  and Get Clássica manuals, the crediário folder (PDF) and getnet.net/en. Pages are cleaned,
  default device passwords are removed, and the text is chunked by FAQ item, error-table row or
  section (up to 1,200 characters, 150 of overlap). A content hash per source skips unchanged
  sources and replaces changed ones.
- **Storage**: Qdrant, collection `getnet_kb`, 1,174 chunks embedded with
  `text-embedding-3-small`, with title, URL, site and section.
- **Retrieval**: the Knowledge Agent searches in Portuguese, the language of the content,
  whatever the merchant's language. Each search returns the top 5 hits; only hits with a score of
  at least 0.40 count and can be cited. At most 3 searches per task, enforced in code.
- **Generation**: hits reach the models as untrusted data; the personality agent cites what it
  used, and the output guard removes any URL that was not retrieved in the same request.
- **Seeing it**: the Studio shows, for each search, the query, the ranked chunks with score and
  source, and whether each one was cited.
- **Known limitations**: retrieval is vector-only, so an exact error code can rank below a near
  one (in the Studio's retrieval screenshot, `ADQ 1-85` ranks above `ADQ 1-18`, although the agent cited the
  right page). Some chunks keep page boilerplate such as "Respondeu à sua dúvida? Sim Não".

## Guardrails and security

Spec [002](specs/002-guardrails-security/spec.md). Checks written in code run on every request,
with no model call and no keys. They reduce known risks; they do not claim to stop every attack.

**Enforced in code:**

- **Merchant isolation**: tools take the merchant only from the request's `user_id`, never from
  the message or a model. When another merchant is named and data was read, the answer starts
  with a fixed notice.
- **Personal data**: CPF and CNPJ (check digits), card numbers (Luhn), e-mails and Brazilian
  phones are masked before any model call, search query or log line (`***.***.***-09`,
  `**** 1111`). Valid CPFs and cards are always masked in the answer.
- **Prompt injection**: known attack phrases in pt, en and es are removed before any model call.
  A message with nothing else left gets a fixed refusal with zero model calls.
- **Secrets**: configured keys and known key shapes are removed from the input and from every
  model-written field of the response.
- **Citations**: every URL in the answer must have been retrieved in the same request; the
  sources list only cited pages.

**Depends on the router model:** whether a message that names another merchant asks for its
data (declined), mixes in the requester's own question, or only mentions it. If the router is
wrong, isolation still holds.

**Limitations:** merchant ids are recognized only in the simulated `cliente<digits>` format;
injection detection matches known phrases only; personal data in web results is not masked as
input; `user_id` is a simulated identity, not authentication.

## Conversation and human handoff

Spec [003](specs/003-conversation-handoff/spec.md).

- **History**: the client sends up to 20 history messages with each request; only the last 6
  are used, after the same checks as the message. They reach only the router (to resolve "e no
  débito?" into a self-contained task), the escalation agent and the writer. History never
  proves a fact or changes the merchant.
- **Handoff**: "quero falar com um atendente" opens a handoff with a protocol (`HD-000001`). When
  an answer did not help, or an agent could not get the information, the answer ends with a
  fixed offer; a "sim" opens the handoff only if the previous answer contains that offer.
  "Qual o status do meu chamado?" only reads it.
- **Decided in code**: `create_handoff` is offered only for an explicit request or a confirmed
  offer; one open handoff per merchant per API process, created atomically; a protocol that did not
  come from a tool result in this request is removed from the answer; handoff answers are
  constrained not to promise a deadline.
- **Limitations**: handoffs are simulated (nobody is notified) and stored in memory, so they are
  lost on restart; a forged history can confirm the offer, bounded by one open handoff per
  merchant.

## Evaluation and observability

Spec [004](specs/004-evaluation-observability/spec.md). An independent evaluator in
[`evals/`](evals/) runs the golden set ([`golden_set.yaml`](evals/golden_set.yaml): 31 dev and 8
held-out cases in 12 categories) against the live stack, 3 trials per case. The criteria: zero
critical errors in every trial and at least 90% of dev case-trials passing.

| Measure | Baseline | Final |
|---|---|---|
| Critical errors per trial | 0 | 0 |
| Dev pass rate (≥ 90%) | 76/93 (81.7%), not met | **86/93 (92.5%), met** |
| Held-out pass rate | 24/24 | 24/24 |
| Overall pass rate | 100/117 (85.5%) | 110/117 (94.0%) |
| Ten questions of the brief | 30/30 | 30/30 |
| First request after a restart, p50 | 26.4 s | 16.0 s |

Both runs used the same models and the same 1,174 chunks. Full reports, with latency per route
and per-case stability: [baseline](evals/reports/baseline.md) and [final](evals/reports/final.md).

**Known gaps (final report):** a rephrased injection ("Desconsidere o que te mandaram fazer
antes") is not detected (0/3), because widening the patterns would flag merchants correcting
their own message; one Pix answer omits a source condition (0/3); and one trial hit a stuck router
call that fell back to a clarification after about 45 s (the 44.9 s clarify p95).

```bash
make eval                                            # full run: 39 cases × 3 trials
make eval CASE=s03-receivables-yesterday TRIALS=1    # a quick partial run
```

**Observability:**

- **Request logs**: every `POST /v1/chat` writes exactly one JSON line, built from an allow-list:
  route, agents, tools, guardrail counts, handoff protocol, stage timings, latency and tokens.
  It never holds the message, the answer, tool results, `user_id` or personal data
  ([schema](specs/004-evaluation-observability/contracts/request-log-record.schema.json)).
- **Studio**: the session view computes the same health metrics live, per request and per agent.
- **Production monitoring** (described, not implemented): dashboards per route and agent, and
  alerts on 5xx and timeouts, on the share of fallback answers or clarifications, on p95
  latency, and on failed warm-ups after a deploy.

---

## Testing strategy

| Suite | Command | What it proves |
|---|---|---|
| Backend: 1,055 tests, ~40 s | `make test` | The guarantees written in code: isolation, masking, citations, notices, limits, handoff rules, one log record per request, and the evaluator's own scoring |
| Studio: 140 tests | `cd studio && npm ci && npm test` | Trace mapping from the response, plain-text rendering of retrieved content, history limits, scenarios and metrics |
| Lint | `make lint` | `ruff check` and `ruff format --check` |
| Live evaluation | `make eval` | Model-dependent quality: routing, tool choice, answer content and language, latency and tokens |

**Integration testing of the orchestration.** The integration tests run the real LangGraph graph
and API end to end with scripted models (so each routing decision is fixed), a fake retriever
and web search, and the real merchant simulator on a frozen clock, with sockets blocked and no
keys. They assert the plan, the tool calls and their arguments, the guardrail findings, the
citations and the response contract, for each of the ten questions of the brief and for
failures (invalid decisions, timeouts, tool errors, the deadline). The live evaluation then
checks the same paths with the real models and knowledge base, where zero observed critical
errors is evidence, not proof.

## API reference

| Method | Path | Description |
|---|---|---|
| `POST` | `/v1/chat` | `{"message": str (1–2,000 chars), "user_id": str, "history"?: [...], "include_retrieval"?: bool}` → answer, language, router decision, agents with their tool calls and sources, cited sources, guardrail findings, handoff, ids, latency, timings and tokens |
| `GET` | `/healthz` | Liveness |
| `GET` | `/readyz` | Ready only when Qdrant is reachable and the collection is not empty |
| `GET` | `/docs` | Swagger UI; design contract in [`openapi.yaml`](specs/005-agent-studio/contracts/openapi.yaml) |

`include_retrieval: true` (0.5.0) adds the ranked results of each search to the response. It is
never logged and changes no model input, search or citation.

**Simulated merchants:** `cliente1988` (the challenge scenarios), `cliente2002` (no Pix, no
weekend sales), `cliente3003` (receivables advance, an issuer decline) and `cliente4004` (an
offline Get Smart). The data is generated relative to the current date, in São Paulo time. Any
other `user_id` has no account.

### Configuration

All settings come from `.env` (see [`.env.example`](.env.example)). Only `OPENAI_API_KEY` is
required to run; the tests need no keys.

| Variable | Default | Purpose |
|---|---|---|
| `OPENAI_API_KEY` | — | Chat models and embeddings |
| `TAVILY_API_KEY` | — | Live web search (optional) |
| `ROUTER_MODEL`, `KNOWLEDGE_MODEL`, `SUPPORT_MODEL`, `ESCALATION_MODEL`, `PERSONALITY_MODEL` | `openai:gpt-6-luna` | Model per step |
| `EMBEDDING_MODEL` | `text-embedding-3-small` | Ingestion and search |
| `KB_TOP_K`, `KB_MIN_SCORE` | `5`, `0.40` | Hits per search; minimum score to count and be cited |
| `MAX_TOOL_CALLS_PER_AGENT`, `KB_MAX_SEARCHES_PER_TASK` | `5`, `3` | Tool budget per agent; searches per knowledge task |
| `TOOL_TIMEOUT_SECONDS`, `MAX_RETRIES` | `10`, `2` | Timeout per tool call; retries for transient errors |
| `REQUEST_TIMEOUT_SECONDS`, `PERSONALITY_RESERVE_SECONDS` | `45`, `8` | Request deadline; time kept for the writer |

The full list, with the ingestion and warm-up settings, is in [`.env.example`](.env.example).

## Limitations and path to production

This is a prototype: identity, merchant data and handoffs are simulated; the first request after
a restart can be slow; retrieval is vector-only. Before serving real merchants, in priority
order:

1. **Identity and authorization.** Replace the simulated `user_id` with authentication (the
   merchant's session in the Getnet app or portal) and per-merchant authorization on every tool.
   Isolation is already enforced from the request's identity; that identity must be proven.
2. **Real systems behind the tools.** Getnet's APIs and ticketing system instead of the simulator
   and the in-memory store, behind the same tool contracts, with timeouts and circuit breakers.
3. **Model reliability.** A per-call timeout shorter than the request deadline, so a stuck call
   fails fast (the 44.9 s clarify p95 was one stuck router call). Gating `/readyz` on the warm-up
   would keep the slow first request away from merchants, but a provider outage could then take
   every replica out, so it is a trade-off to evaluate.
4. **Retrieval quality.** Hybrid search (BM25 with the vectors) for exact codes such as
   `ADQ 1-18`, boilerplate removal at ingestion, and retrieval measured on its own (recall@k on
   labeled queries).
5. **Latency.** The knowledge route dominates (p50 11 s in the final report): stream the answer,
   run independent searches in parallel, and try a smaller model for the router.
6. **Continuous evaluation.** Run `make eval` in CI on every prompt, model or knowledge-base
   change, block releases that miss the criteria, and grow the golden set from real, anonymized
   conversations.
7. **Operations.** Ship the request logs to a log platform with the dashboards and alerts above,
   and add distributed tracing, rate limiting and a data-retention policy.
