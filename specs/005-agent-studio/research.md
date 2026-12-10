# Research: Getnet Agent Studio (005)

Decisions taken before planning (D1 to D6) are recorded as given; R1 to R8 resolve the remaining
design points from the code that exists. No new library is added beyond those named in D6.

## D1. Request field and response shape

- **Decision**: `ChatRequest.include_retrieval: bool = false`. When true, each
  `search_knowledge_base` and `web_search` entry of `agents[].tool_calls[]` carries a `retrieval`
  object, and the response carries a top-level `retrieval_findings` list. When absent or false,
  neither key is serialized (not even as null); every existing field keeps its shape and meaning.
- **Rationale**: per-call detail sits where the trace already shows the call (FR-021, FR-023);
  findings kept apart leave `guardrails` and the logs unchanged (FR-026).
- **Alternatives considered**: a top-level list keyed by call index (harder to read, easy to
  misalign); a separate endpoint (would need the request to be stored).

## D2. Text limits

- **Decision**: 2,000 characters per result text (KB chunk `text`, web `snippet`) and 30,000
  characters of result text per response. Both limits include the truncation marker
  `[…truncated]` and are never exceeded. Sanitization runs first, truncation second. The total
  budget is consumed in response order (agents in their existing order, calls in order, results by
  rank). Each text gets `allowed = min(2000, remaining)`; if it fits, it is kept whole; otherwise
  it is cut to `allowed − len(marker)` characters plus the marker, with `truncated: true`; when
  `allowed` cannot hold the marker, `text`/`snippet` is `""` with `truncated: true` and the result
  keeps its metadata. Limits apply only to retrieval detail, never to `answer` or existing fields.
  The Studio shows truncation visually (a "truncated" badge on the result).
- **Rationale**: top-k 5 × 3 KB searches × 2 agents stays well under 30,000; the cap only bites on
  pathological responses and keeps the Studio and the response small.
- **Alternatives considered**: per-call limit (does not bound the total); dropping results past
  the budget (hides that a call returned them).

## D3. Source of the detail, citation status, findings, logs

- **Decision**: the detail is built from the result dict each search tool already returned and fed
  to the model in the same request (captured in the specialist loop, see R1). No new search, no
  change to the tools, prompts, ranking, top-k, cap or threshold. `source_cited` uses
  `guardrails.citations.normalize_url` against the response's cited `sources`. Retrieval findings
  are a separate list, excluded from `facts_from_response` (which already reads fields one by one,
  never `model_dump()`), so the request log is unchanged.
- **Rationale**: FR-022, FR-025, FR-026, FR-028; principle III (no claim a chunk was used) and VI.
- **Alternatives considered**: re-querying Qdrant at response time (extra search, could differ).

## D4. Studio ports and proxy

- **Decision**: Vite dev server on 5173 with `server.proxy` for `/v1`, `/healthz`, `/readyz` →
  `http://localhost:8000`. In Docker, a `studio` service serves the built app on port 3000 with
  nginx (official `nginx:alpine` image), proxying the same three paths to `http://api:8000` with
  `proxy_read_timeout 60s` (above the API's 45 s deadline + 2 s guard, so a 504 comes from the
  API with its JSON body and `request_id`). No CORS change in the API.
- **Rationale**: same origin in both modes (FR-042); no key in the browser.
- **Alternatives considered**: `vite preview` in the container (not meant for serving); adding
  CORS to the API (forbidden by FR-042).

## D5. Build-time data and Docker build inputs

- **Decision**: `studio/scripts/project-merchants.mjs` (Node, no dependency) reads
  `data/mock/merchants.json` and writes `studio/src/generated/merchants.json` with only the
  allow-listed fields (data-model §5). It runs as the `predev`, `prebuild` and `pretest` npm
  scripts; the generated file is gitignored in `studio/.gitignore`. The reports are imported as
  JSON through a Vite alias `@reports` → `../evals/reports` (`server.fs.allow` is limited to
  `studio/`, `evals/reports/baseline.json` and `evals/reports/final.json`; the merchants fixture
  is read only by the Node projection script, never by the dev server). The Studio image is built from the repo root with `studio/Dockerfile` (build stage
  `node:24-alpine`, Node 24 LTS; Node 20 is end-of-life) and a
  Dockerfile-specific ignore file `studio/Dockerfile.dockerignore` (BuildKit, used by Compose) that
  ignores everything except `studio/` (minus `node_modules`, `dist`, `.env*`),
  `data/mock/merchants.json`, `evals/reports/baseline.json` and `evals/reports/final.json`. The
  root `Dockerfile` and `.dockerignore` are unchanged (a Dockerfile-specific ignore file replaces
  the root one for that build only).
- **Rationale**: simplest supported configuration that keeps the same relative layout in dev and
  in the image, with an allow-list of inputs: no secrets, no `evals/runs/`, no backend source.
- **Alternatives considered**: Compose `additional_contexts` (more moving parts); copying the
  files into `studio/` (duplicates committed data); a Python projection script (no Python in the
  Node build stage).

## D6. Scenarios check and test tools

- **Decision**: scenarios live in `studio/src/data/scenarios.json`. `tests/unit/test_studio_scenarios.py`
  (pytest, `yaml` already a dev dependency) loads it and `evals/golden_set.yaml` and asserts the 10
  challenge messages equal the golden cases `s01`–`s10` (FR-032). Studio tests use Vitest,
  `@testing-library/react` and `jsdom` only, as dev dependencies, with Vitest's own assertions
  (no other matcher library). Backend tests stay pytest.
- **Rationale**: no YAML parser in the Studio; the check runs in `make test`.

## R1. Capturing what the search tools returned

- **Decision**: `run_tool_loop` already holds each executed call's `result` (after `FINDINGS_KEY`
  is popped, exactly what the model saw). For `search_knowledge_base` and `web_search` it appends
  `(call_index, result)` to a new `LoopOutcome.retrieval` list; `AgentResult` gains an internal
  field `retrieval: list[RetrievalCapture]` (default empty) copied from it, also on failure.
  Capture is unconditional and read-only; only `build_chat_response(..., include_retrieval=True)`
  turns it into response detail. Refused (`budget_exceeded`), failed or empty calls get
  `retrieval` with an empty result list.
- **Rationale**: the flag cannot influence anything the agents see, which makes the equivalence
  test (FR-025, SC-004) straightforward: same fakes, same prompts, same calls.
- **Alternatives considered**: capturing only when the flag is set (a branch inside the agent loop
  for no gain); adding the raw result to `ToolCallRecord` (would leak into the existing schema).

## R2. Sanitizing exposed text

- **Decision**: every exposed retrieval text string (title, section, text, snippet) goes through a
  second, dedicated `ResponseScrub(context.sensitive, settings)` instance using its existing
  `arguments()` path (`remove_secrets` then full `mask_data_counted`), then truncation. Its counts
  become `retrieval_findings` entries `{kind: personal_data|secret, action: mask|removal, count}`.
  URLs are exposed as returned, as `sources` already does. The response's own scrub instance, and
  so `guardrails`, is untouched.
- **Rationale**: reuses the existing guardrails with no bypass (FR-026); full masking, since this
  text is not the merchant's own answer.
- **Alternatives considered**: reusing `GuardrailFinding` with a new `where` value (would change
  the existing enum and the contract test).

## R3. Contract and version

- **Decision**: `__version__ = "0.5.0"`; `specs/005-agent-studio/contracts/openapi.yaml` is the
  004 contract plus the additive schema. `tests/contract/test_openapi_contract.py` reads `openapi.yaml` from the
  005 contracts (the router decision schema stays in 004, unchanged) and expects 0.5.0; `required` sets and enums of existing schemas are unchanged
  (the new properties are optional). `ToolCallRecord` keeps its component name; its new
  `retrieval` property is excluded from `required` despite the model's
  `json_schema_serialization_defaults_required` setting (implementation chooses the mechanism; the
  contract test verifies it). The route dumps the response without the new keys when the flag is
  false.
- **Rationale**: FR-029, FR-043 (only version and additive schema change, each documented).

## R4. Equivalence and regression proof (no new official eval run)

- **Decision**: new integration tests run the same scripted requests twice (flag false/true) with
  `ScriptedModel`, `FakeRetriever`, `FakeWebSearch` and compare: model inputs (prompts and tool
  messages), retriever and web query lists, tool call records, sources, citations, answer,
  guardrails and the log record (minus IDs and latencies). A snapshot of a 0.4.0-shape response
  (key sets at every level) asserts flag-false responses are unchanged. The full existing suite
  must pass. Evaluator, golden set and published reports are not touched, so no official run.

## R5. Customer ID resolution and history

- **Decision**: exact, case-sensitive match against the projected merchant IDs (the API keys
  merchants by exact `merchant_id`). A free-text ID is validated before sending with the API's
  `user_id` rule (1–64 characters of letters, digits, `_`, `.`, `-`: `^[A-Za-z0-9_.-]{1,64}$`);
  when invalid, an inline message explains the rule and sending is disabled, so it never causes a
  422. The ID is never altered.
- **History**: the outgoing copy enforces every API history limit: only turns whose outcome is
  `ok` (failed and error turns are excluded, both the message and the error); each item's content
  is whitespace-stripped (as the API does), then `user` items cut to 2,000 and `assistant` items to
  8,000 characters; empty items are dropped; the last 20 items are kept, oldest first. Only the
  outgoing copy is trimmed: the conversation on screen stays complete.

## R6. Request lifecycle in the Studio

- **Decision**: one `fetch` per send, no client timeout (the API's 504 arrives before the proxy's
  60 s). Each conversation has an id; a response whose conversation id is no longer current is
  not appended (it is still recorded in session metrics). States: `unreachable` (network error, or
  any response that is not JSON whatever its status, including the Vite dev proxy's `text/plain`
  500 when the API is down and nginx's HTML 502/503/504), and, for JSON responses only, `422`,
  `500`, `504` (JSON body with `request_id`).

## R7. Rendering untrusted text

- **Decision**: retrieval text, titles and sections render as React text nodes (no Markdown, no
  `dangerouslySetInnerHTML`, no images). A retrieved result URL becomes a link only when the pure
  helper `lib/links.js` `safeHref` accepts it (`new URL()` parses it with `http:` or `https:`);
  the link opens in a new tab with `rel="noopener noreferrer"`, and nothing is loaded from it
  automatically. Any other URL is shown as text (Checkpoint 2 review). The assistant answer keeps
  the scaffold's Markdown component, whose links also open in a new tab with
  `rel="noopener noreferrer"` and are styled as links; `ShareDialog.jsx` and `lib/runExport.js`
  are removed (FR-018).

## R8. Evaluation and session metrics

- **Decision**: the Evals page reads only the fields of the report contract
  (`specs/004-evaluation-observability/contracts/eval-report.md`): `criteria`, `pass_rates`,
  `critical_errors`, `case_trials` counts, `comparison`, `failures_by_type`, `stability` (dev
  rows only; held-out only via `pass_rates.heldout` and category aggregates), `corrections`,
  `latency`, `tokens`, `search_cap`. `case_trials` is used only for counts and failed
  expectation reasons, never answer text. Session metrics are pure functions over the in-memory
  execution list: p50 by the nearest-rank method of the evaluation reports
  (`sorted[ceil(0.5·n) − 1]`, as `evals/scoring.py::percentile`) and max of response
  `latency_ms`, with `n` completed.
