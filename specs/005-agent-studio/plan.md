# Implementation Plan: Getnet Agent Studio

**Branch**: `005-agent-studio` | **Date**: 2026-12-10 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/005-agent-studio/spec.md` (with the five
clarifications of 2026-12-10), plus the author's decisions given with `/speckit-plan`, recorded
as D1–D6 in [research.md](research.md).

## Summary

A browser UI on the committed `studio/` scaffold, plus one additive, opt-in backend change:

- **US2 (backend, API 0.5.0)**: `ChatRequest.include_retrieval` (default false). The specialist
  loop already holds each search tool's result; it now also keeps it on `AgentResult.retrieval`
  (unconditionally, read-only). Only when the flag is true does `build_chat_response` attach a
  sanitized, length-limited `retrieval` to each `search_knowledge_base`/`web_search` call and a
  separate `retrieval_findings` list. With the flag absent or false the response keeps the 0.4.0
  fields and semantics, with no new key. Logs, `guardrails`, prompts and searches never change.
- **US1 Playground**: customer selector with build-time merchant projection, chat with history
  (every API history limit applied to the outgoing copy), ID validation before sending, one
  request in flight, error states, and a trace built only from the API response.
- **US3 Scenarios**: 18 curated scenarios in JSON; a pytest check against the golden set.
- **US4 Evals & Observability**: the two published reports as static data, plus in-memory
  session metrics.
- **Delivery**: Vite dev proxy on 5173; a `studio` compose service (nginx) on 3000 proxying to
  `api`. API image and Dockerfile unchanged.

## Technical Context

**Language/Version**: Python 3.12 (uv) for the backend; JavaScript (ES modules, JSX) with
React 18 and Vite 6 for the Studio (as scaffolded).

**Primary Dependencies**: backend unchanged. Studio: the scaffold's dependencies (Radix UI,
Tailwind, lucide-react, react-markdown, remark-gfm). Node 22+ for local work (Node 24 LTS
recommended; the image builds on `node:24-alpine`). New dev dependencies only: `vitest`,
`@testing-library/react`, `jsdom` (FR-047). Container web server: the official `nginx:alpine`
image (not a library). No YAML parser, router, state or data-fetching library.

**Storage**: none. Studio state in browser memory only (FR-046).

**Testing**: pytest (existing harness, scripted model, fake retriever and web search, sockets
blocked); Vitest with jsdom and a mocked `fetch`. No browser end-to-end tests.

**Target Platform**: Linux containers (API, Studio/nginx); modern desktop browsers.

**Project Type**: web service (existing) + single-page web app (`studio/`).

**Performance Goals**: retrieval detail adds no search and no model call; response size bounded
by 30,000 characters of result text.

**Constraints**: same-origin proxy, no CORS change, no key in the browser; proxy timeout 60 s >
API 45 s deadline; tab switching keeps state (one React tree, no router library).

**Scale/Scope**: 3 pages, 4 simulated merchants, 18 scenarios, 2 reports; one backend module
group touched (`agents/base.py`, `graph/state.py`, `api/models.py`, `api/routes.py`,
`__init__.py`).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Status | How |
|---|---|---|
| I. Spec before code | Pass | Spec, plan and tasks committed before code; every acceptance scenario maps to a pytest or Vitest test; the quickstart adds manual real-browser checks on top. Post-core work in its own spec. |
| II. One agent, one responsibility | Pass | No agent added or changed; capture is passive in the shared loop. |
| III. Grounded answers | Pass | No claim that a chunk was used; `source_cited` uses existing citation matching. |
| IV. Security and privacy | Pass | Every exposed retrieval text goes through existing secret removal and full masking; findings kept apart; logs untouched; projection excludes CNPJ and legal data; image inputs allow-listed; retrieved text rendered as plain text; no merchant-data endpoint. |
| V. Testable without keys | Pass | Equivalence and leak tests under fakes; Studio tests with mocked API. |
| VI. Observable and measurable | Pass | Log record unchanged; Evals page shows only report numbers; session metrics labeled as such. |
| VII. Simplicity and bounded execution | Pass | No new runtime dependency in the API; limits explicit constants; Studio adds only test dev dependencies. |
| Delivery (`docker compose up --build`) | Pass | Adds a `studio` service; existing services unchanged. |

Post-design re-check: unchanged, all pass. No Complexity Tracking entry.

## Project Structure

### Documentation (this feature)

```text
specs/005-agent-studio/
├── plan.md              # this file
├── research.md          # D1–D6 (given), R1–R8
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── openapi.yaml     # 0.5.0 = 004 contract + additive retrieval schema
│   └── studio.md        # proxy, outcome mapping, scenarios file, build inputs
└── tasks.md             # /speckit-tasks
```

### Source Code (repository root)

```text
src/getnet_assistant/
├── __init__.py              # __version__ = "0.5.0"
├── agents/base.py           # LoopOutcome.retrieval capture; copied to AgentResult
├── graph/state.py           # AgentResult.retrieval (internal)
└── api/
    ├── models.py            # include_retrieval; RetrievalDetail/KnowledgeHit/WebResult/
    │                        # RetrievalFinding; limits; build_chat_response(include_retrieval)
    └── routes.py            # pass the flag; dump without new keys when false

tests/
├── contract/test_openapi_contract.py     # openapi from specs/005, version 0.5.0
├── integration/test_retrieval_detail.py  # shape, order, citations, web, truncation, findings
├── integration/test_retrieval_equivalence.py  # flag on/off identical behavior, 0.4.0 key sets
├── integration/test_request_logs.py      # + no retrieval detail in records
└── unit/test_studio_scenarios.py         # FR-032

studio/
├── Dockerfile                 # node:24-alpine build stage → nginx:alpine
├── Dockerfile.dockerignore    # allow-list of build inputs
├── nginx.conf                 # SPA + proxy /v1 /healthz /readyz → api:8000, 60 s
├── scripts/project-merchants.mjs
├── vite.config.js             # proxy, @reports alias, fs.allow (studio/ + 2 reports), Vitest (jsdom)
├── package.json               # test script, dev deps
└── src/
    ├── App.jsx                # tabs: Playground, Scenarios, Evals & Observability
    ├── api/client.js          # postChat → outcome (studio.md §2)
    ├── lib/                   # customers.js, history.js, trace.js, metrics.js, reports.js
    ├── state/session.js       # conversations, executions (useReducer)
    ├── data/scenarios.json
    ├── generated/merchants.json   # gitignored
    ├── pages/                 # Playground.jsx, Scenarios.jsx, Evals.jsx
    ├── components/            # scaffold components reused; ShareDialog.jsx removed;
    │                          # CustomerSelect, CustomerContext, Trace, RetrievalList, ErrorState
    └── **/*.test.js(x)        # Vitest

docker-compose.yml           # + studio service (build context ., dockerfile studio/Dockerfile, port 3000)
.gitignore                   # remove playground/dist/ line
README.md                    # Studio section, credits
```

**Structure Decision**: existing backend layout, changed in place; the Studio stays a separate
`studio/` app. Pure logic lives in `src/lib/` so Vitest covers it without a DOM; component tests
only where logic tests cannot (FR-047).

## Delivery Order and Checkpoints

Tasks follow this order; commit after each phase. Human review stops are marked ⏸.

1. **Setup**: Vitest, Testing Library and jsdom dev dependencies; Vite proxy and alias;
   projection script; `test` script; remove share dialog and export helper; Studio Dockerfile,
   ignore file, nginx config and compose service (so the Studio builds and starts after any
   later phase, SC-010).
2. **US2 backend** (contract first, tests first): point the contract test at the 005
   contract, write the failing tests, then capture, models, route, version 0.5.0. Full `make test` and `make lint`.
   ⏸ **Checkpoint 1**: stop for approval (the only backend change).
3. **US1 Playground**: client, customers, history, trace, error states, context panel, copy.
   ⏸ **Checkpoint 2**: stop for approval (core UI).
4. **US3 Scenarios**: JSON, page, run and suggestions, pytest golden check.
5. **US4 Evals & Observability**: report parsing, pages, session metrics.
6. **Polish**: README (Studio section, credits), remove the `playground/dist/` line from
   `.gitignore`, run the quickstart.

No official evaluation run: equivalence and regression tests prove the agents and evaluator are
unchanged; the golden set and published reports are not modified.

## Complexity Tracking

None.
