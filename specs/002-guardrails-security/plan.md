# Implementation Plan: Guardrails and Security

**Branch**: `002-guardrails-security` | **Date**: 2026-12-08 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/002-guardrails-security/spec.md`, plus the author's
binding technical approach (given with `/speckit-plan`). Every decision there is followed. The
open points it left are settled in [research.md](research.md).

## Summary

Make the assistant safe and honest by default with deterministic checks in code, without new
agents, dependencies or model calls:

- A new pure-Python package `guardrails/` (precompiled regex, no I/O): personal data detection
  with validation and the single masking function, other-merchant ids, injection phrases and
  secrets, citation checks, fixed notices, and findings.
- A new **`input_guard`** node between `START` and the router masks the message, detects other
  merchant ids and removes attack phrases. An injection-only message goes straight to
  personality with a fixed refusal and no model call.
- The **router** gets the detected ids and returns the classification (`other_merchant`) in its
  existing structured output, with a new action `decline`.
- Merchant tool results and outbound search queries are masked before they leave the process
  boundary of a tool. Knowledge base and web results are not (FR-014).
- **Personality** stays the only writer. Its last step, `finalize_answer`, applies in order the
  secret check (fallback on a hit), citations, personal data and notices, on every path.
- A final scrub covers every text field of the public response. The response gains a
  `guardrails` list and per-agent `sources`; the top-level `sources` holds only cited sources.

## Technical Context

**Language/Version**: Python 3.12 (uv; unchanged)

**Primary Dependencies**: unchanged from [spec 001](../001-core-orchestration/plan.md) (FastAPI,
Pydantic v2, LangGraph 1.x, LangChain). **No new dependency**: `re`, `urllib.parse`, `unicodedata`
from the standard library.

**Storage**: none added. Clear-text values for the FR-012b check live only in a request-scoped
holder in `RunContext` (research R3).

**Testing**: pytest + pytest-asyncio; scripted fake models, fake retriever (gains a `queries`
list), fake web search; sockets blocked; ruff

**Target Platform**: unchanged (Linux containers; macOS/Linux with uv for development)

**Project Type**: single Python web service (unchanged)

**Performance Goals**: no added model call (SC-007); the regex checks run in well under 10 ms per
request on messages ≤ 2,000 characters and answers of a few KB; test suite < 2 min (SC-006)

**Constraints**: no extra model calls; no external guardrail frameworks; checks deterministic
and runnable without keys; no clear-text personal value in graph state, logs or model inputs

**Scale/Scope**: 6 small modules (~600 lines), changes in about 17 existing files (code, prompts, README), 8 new test files

No NEEDS CLARIFICATION remain: the four clarifications in the spec and the author's approach
cover every open point; research.md records the details.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Gate | Status |
|-----------|------|--------|
| I. Spec Before Code | Spec 002 is post-core and in its own folder; plan and tasks committed before code; every acceptance scenario maps to a test (quickstart G1 table) | PASS |
| II. One Agent, One Responsibility | No new agent. `input_guard` is a deterministic node, not an agent, and writes no answer. Router still only plans (`decline` is a plan decision). Personality is still the only writer: fixed refusals and notices are assembled inside the personality node. Communication only through graph state | PASS |
| III. Grounded Answers | Strengthened: cited URLs must belong to the sources retrieved in the same request (FR-023); public `sources` lists only what is cited | PASS |
| IV. Security and Privacy by Default | Delivers the deferred PII masking (CPF, CNPJ, cards, plus e-mail and phone) before every model call, outbound query and log line; `user_id` still injected by the backend; untrusted-content regression kept | PASS |
| V. Testable Without Keys | Every check is pure Python; all new tests use scripted models and fakes; orchestration tests assert tools called, model inputs and zero model calls | PASS |
| VI. Observable and Measurable | Response exposes what the checks did (`guardrails`) without values; error logs stay content-free and go through the shared masking (FR-015 prepares spec 004) | PASS |
| VII. Simplicity and Bounded Execution | No dependency, no framework, no extra model call; one node and one package; limits unchanged. A fallback with a secret ends in a fixed message, no retry loop | PASS |
| Technical Constraints | Python 3.12, FastAPI, Pydantic v2, LangGraph; code and docs in English, answers in pt/en/es | PASS |

**Post-design re-check (after Phase 1)**: PASS. The design adds one node, one state reducer, two
`RunContext` fields, one `AgentTool` flag and additive API fields. The only behavior changes are
the two semantic changes the author approved (cited-only `sources`, `decline`), both documented in
[contracts/openapi.yaml](contracts/openapi.yaml). No Complexity Tracking entry is needed.

## Design

### Request flow

```text
POST /v1/chat
  routes.py: RunContext(raw_message, sensitive=SensitiveValues(), ...); state.message is not set
  │
  input_guard (no model)
  │  secrets in message → removed        finding secret/removal/message
  │  pii.mask_text → masked message       finding personal_data/mask/message; values → ctx.sensitive
  │  merchants.find_other_ids             state.other_merchant_ids
  │  injection.strip                      finding injection/removal/message
  │  nothing useful left? → decision = decline/refused_instruction (language of the attack)
  ├─ decision set ───────────────────────────────────────────────┐
  router (1 model call, unchanged count)                          │
  │  prompt gets other_merchant_ids; output has other_merchant     │
  │  decline without detected ids → invalid → retry once           │
  │  ids + data_request + not decline → decline in code, no retry  │
  ├─ clarify / decline ───────────────────────────────────────────┤
  step agents (unchanged loop)                                     │
  │  merchant tools: result masked before model/digest/record      │
  │  knowledge/web tools: query masked before the call             │
  personality ◄────────────────────────────────────────────────────┘
     body: model answer | clarification | fallback | "" for decline (no model call)
     finalize_answer: secrets → citations → personal data → notices
  │
  routes.py → build_chat_response: merge findings, scrub every text field, cited sources
```

### Module responsibilities (`src/getnet_assistant/guardrails/`)

| Module | Public functions | Requirements |
|--------|------------------|--------------|
| `pii.py` | `scan`, `mask_text`, `mask_data`, `mask_value`, `mask_answer`, `SensitiveValues` | FR-011–FR-016 |
| `merchants.py` | `find_other_ids(text, requester)` | FR-004 |
| `injection.py` | `strip_injections(text) -> InputGuardResult`, `find_secrets(text, settings)`, `remove_secrets` | FR-017–FR-020 |
| `citations.py` | `extract_urls`, `normalize_url`, `enforce_citations(answer, retrieved, language) -> (answer, cited, removed)` | FR-022–FR-026 |
| `notices.py` | `NOTICES[kind][language]`, `SOURCES_HEADING[language]` | FR-002 |
| `findings.py` | `GuardrailFinding`, `merge` | FR-003a |

### Changes to existing files

| File | Change |
|------|--------|
| `graph/state.py` | `RouterDecision.action` + `decline`, `other_merchant`; validator for decline; `GraphState` + `other_merchant_ids`, `guardrails` (reducer), `cited_sources`; `mask_pii` re-exports `guardrails.pii.mask_data` |
| `graph/context.py` | `RunContext` + `raw_message`, `sensitive` |
| `graph/input_guard.py` (new node) | the input guard and its conditional edge function |
| `graph/builder.py` | `START → input_guard`, conditional edge to `router` or `personality` |
| `graph/router.py` | ids in the prompt; context rules (decline needs ids, `none` when no ids, `data_request` with ids converted to `decline` in code without retry); fallback decision sets `other_merchant` |
| `prompts/router.md` (v2) | rule 7 rewritten: classification definitions, when to `decline`, tasks never mention other ids |
| `agents/base.py` | mask results of tools with `masks_result=True` and record values in `ctx.sensitive`; return `guardrails` findings |
| `tools/__init__.py`, `tools/customer_support.py` | `AgentTool.masks_result`; profile CNPJ through `pii.mask_value` (replaces `mask_cnpj`) |
| `tools/knowledge.py` | mask the query in both tool functions before `retriever.search` and `web_search.search`; finding `search_query` |
| `tools/web.py` | `TavilyWebSearch.search` masks the query before the network call (defense in depth) |
| `agents/personality.py` | decline body without model call; `finalize_answer`; sources heading from `notices` |
| `prompts/personality.md` (v3) | localized heading, titles as published, notices are added by the system |
| `api/models.py` | `guardrails`, `AgentReport.sources`, `DecisionView.other_merchant`, `decline`; cited sources; response scrub |
| `api/routes.py` | build the per-request holder; no raw message in state; graph-failure fallback through `finalize_answer` |
| `api/errors.py` | any logged text through `pii.mask_text` (today only ids and type names) |
| `README.md` | "Security and privacy" section (guaranteed in code / depends on the router / limitations) and new response fields |

### Where the tool-level masking sits

Both tool functions (`search_knowledge_base` and `web_search`) live in `tools/knowledge.py`: they
mask the query before the call and record the `search_query` finding. `tools/web.py` also masks
the query inside `TavilyWebSearch.search`, right before the network call, so any other caller of
the client is covered too. Masking is idempotent (a masked value no longer validates), so the
second pass changes nothing.

## Project Structure

### Documentation (this feature)

```text
specs/002-guardrails-security/
├── spec.md
├── plan.md              # this file
├── research.md          # Phase 0
├── data-model.md        # Phase 1
├── quickstart.md        # Phase 1
├── contracts/
│   ├── openapi.yaml                 # complete current contract (0.2.0)
│   └── router-decision.schema.json  # complete current router schema
├── checklists/requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks, not created here)
```

### Source Code (repository root)

```text
src/getnet_assistant/
├── guardrails/                 # NEW: pure functions, no I/O
│   ├── __init__.py
│   ├── pii.py
│   ├── merchants.py
│   ├── injection.py
│   ├── citations.py
│   ├── notices.py
│   └── findings.py
├── graph/
│   ├── input_guard.py          # NEW node
│   ├── builder.py, context.py, router.py, state.py   # changed
├── agents/base.py, personality.py                   # changed
├── tools/__init__.py, customer_support.py, knowledge.py, web.py   # changed
├── prompts/router.md, personality.md                # changed (new versions)
└── api/models.py, routes.py, errors.py              # changed

tests/
├── unit/
│   ├── test_pii.py, test_merchants.py, test_injection.py, test_citations.py   # NEW
│   ├── test_state_validators.py, test_support_tools.py                        # updated (FR-029)
├── integration/
│   ├── test_guardrails_merchants.py, test_guardrails_pii.py                   # NEW
│   ├── test_guardrails_injection.py, test_guardrails_citations.py             # NEW
│   ├── test_identity.py                       # cross-merchant test updated (FR-029)
│   └── test_untrusted_content.py              # unchanged (FR-021)
├── contract/test_openapi_contract.py          # points to specs/002 contracts
└── fakes/decisions.py, fake_retriever.py      # other_merchant + decline(); queries list
```

**Structure Decision**: same single-project layout as spec 001. The guardrails are a sibling
package of `graph/`, `agents/` and `tools/`, so they can be reused by spec 004 logs and traces
(FR-015) without importing the graph.

## Test Strategy

- **Unit** (pure functions): the look-alike and adversarial tables of research R2, R5 and R7, each
  as a `pytest.mark.parametrize` table, so the adversarial and look-alike sets of FR-028 are
  explicit lists in the code.
- **Integration** (HTTP harness, scripted models): one file per user story. A shared helper
  serializes the whole response and joins every model input (`ScriptedChatModel.calls`), every
  `FakeRetriever.queries` and `FakeWebSearch.queries`, and `caplog` text, then asserts no
  clear-text value (SC-003) and no secret (SC-005).
- **Model call count**: injection-only and decline tests assert zero calls on the models not
  expected to run; existing scenario tests keep their queues (SC-007).
- **Updated tests (FR-029)**: the spec 001 cross-merchant test now expects the other-merchant
  notice prepended (router scripted with `execute`, the "router wrong" case) and a
  `guardrails` entry; the masking unit tests move to the new masked forms and validation.

## Risks and Limitations (documented in the README)

| Risk | Mitigation |
|------|------------|
| Router misclassifies a mention or a data request | FR-008 notice whenever merchant data was read; isolation in code; look-alike tests; accuracy measured in spec 004 |
| New attack phrasing not in the patterns | Rules in prompts stay; untrusted-content wrapping stays; secrets are still checked on output |
| A third party's e-mail, phone or CNPJ from a web result | Accepted by the spec (FR-012b): only values from the message or merchant data are masked in the answer |
| A digit run in an unknown id format passes CPF or Luhn by chance | Protected spans for known formats; known formats only come from tools |

## Complexity Tracking

No violations. Nothing to justify.
