# Data Model: Getnet Agent Studio (005)

Backend entities (§1–§3) extend the 004 contract additively; the full schema is in
[contracts/openapi.yaml](contracts/openapi.yaml). Studio entities (§4–§8) live only in browser
memory or in build-time files.

## 1. ChatRequest (changed, additive)

| Field | Type | Rule |
|---|---|---|
| `include_retrieval` | boolean, default `false` | Optional. Changes only the response (§2, §3). `extra="forbid"` stays. |

## 2. Retrieval detail (new, response only)

Attached as `retrieval` to each `agents[].tool_calls[]` entry whose `name` is
`search_knowledge_base` or `web_search`, only when `include_retrieval` is true.

`RetrievalDetail`: `{ kind: "knowledge" | "web", results: KnowledgeHit[] | WebResult[] }`.
`results` is empty for a call that failed, was refused (`budget_exceeded`) or found nothing.

`KnowledgeHit` (in the order the retriever returned them, up to `KB_TOP_K`):

| Field | Type | Source in the tool result | Rule |
|---|---|---|---|
| `rank` | int ≥ 1 | position in `hits` | 1-based |
| `score` | number | `score` | as returned (rounded to 4 places by the tool) |
| `title` | string, optional | `title` (already `clean_title`) | omitted when empty |
| `url` | string | `url` | |
| `source_site` | `getnet_br` \| `getnet_global` | `source_site` | |
| `section` | string, optional | `section` | omitted when null or empty, never invented |
| `text` | string | `text` | sanitized, then truncated (§3) |
| `below_threshold` | boolean | `score < min_relevant_score` | same rule as `_kb_sources` |
| `source_cited` | boolean | — | `normalize_url(url)` ∈ normalized URLs of response `sources` |
| `truncated` | boolean | — | true when `text` was cut |

`WebResult` (in returned order): `rank`, `title`, `url`, `snippet` (from `content`, sanitized
and truncated), `truncated`.

No field states that a chunk was "used" (FR-022).

## 3. Retrieval findings and limits (new, response only)

`retrieval_findings: RetrievalFinding[]`, top-level, present only when `include_retrieval` is true
(empty list when nothing was found). `RetrievalFinding = { kind: "personal_data" | "secret",
action: "mask" | "removal", count: int ≥ 1 }`. Never merged into `guardrails`; never logged.

Limits (constants in `api/models.py`): `RETRIEVAL_RESULT_MAX_CHARS = 2000`,
`RETRIEVAL_TOTAL_MAX_CHARS = 30000`, `TRUNCATION_MARKER = "[…truncated]"`. URLs are passed as
returned (as in `sources` today). Order of operations per text string: secrets removed →
personal data masked → (text/snippet only) truncated. Both limits include the marker and are
never exceeded: `allowed = min(2000, remaining)`; a text longer than `allowed` becomes its first
`allowed − len(marker)` characters plus the marker; if `allowed < len(marker)` it becomes `""`.
Either way `truncated: true` and the result's other fields are kept. Budget consumption order:
agents as in the response, calls in order, results by rank. Invariant: the sum of all
`text`/`snippet` lengths ≤ 30,000 and each ≤ 2,000.

## 4. Internal capture (backend, not in the response schema)

`RetrievalCapture = { call_index: int, tool: str, result: dict }` on `LoopOutcome.retrieval` and
`AgentResult.retrieval` (default `[]`). `call_index` points into `tool_calls`. Captured for every
executed search call regardless of the flag; never read by prompts, sources, digest or logs.

## 5. Customer (Studio, build time)

`studio/src/generated/merchants.json` (gitignored), produced by `scripts/project-merchants.mjs`:

```text
[{ id, trade_name, segment, account_status, products_enabled, pix_enabled, advance_active,
   receivables_plan: { debit_days, credit_days, pix_days, business_days },
   deposit_banks: [bank],
   terminals: [{ terminal_id, model, connection, signal, online,
                 recent_errors: [{ code, description, offset_minutes }] }],
   declined_sales: [{ sale_id, terminal_id, offset_minutes, amount, payment_method,
                      installments, card_brand, decline_code, decline_reason, decline_origin }] }]
```

Excluded: `cnpj`, `legal_name`, branch and account digits, `serial_last4`, `card_last4`,
`sales_pattern`, `advanced_ratio`, `fee_rates`, the file `note` and `version`. A field absent in
the fixture is absent in the projection.

`CustomerOption = { kind: "merchant" | "nonexistent" | "free", id }`. Resolution: exact,
case-sensitive match on `id` → merchant; otherwise "unknown account". `cliente2024` is the
`nonexistent` preset. A free-text ID must match `^[A-Za-z0-9_.-]{1,64}$` (the API's `user_id`
rule); otherwise an inline message is shown and sending is disabled (never a 422).

## 6. Conversation, Turn and Execution (Studio, memory)

- `Conversation = { id, customer: CustomerOption, turns: Turn[], pending: boolean,
  scenario?: { id, nextIndex } }`. Changing customer or running a scenario creates a new one.
- `Turn = { message, execution }`.
- `Execution = { id, conversationId, customerId, sentAt, elapsedMs, outcome }`, where
  `outcome` is `{ type: "ok", response }` or `{ type: "unreachable" | "validation" |
  "internal" | "timeout", httpStatus?, requestId?, details? }`. Any non-JSON response, whatever
  its status, is `unreachable` (contracts/studio.md §2); `validation`, `internal` and `timeout`
  come only from JSON 422, 500 and 504 bodies.
- History for a send (outgoing copy only; the turns on screen are never changed): from `ok`
  turns only, `user` (message) and `assistant` (answer) items, oldest first; content stripped,
  `user` cut to 2,000 and `assistant` to 8,000 characters; empty items dropped; last 20 kept.
- Session handoff observations: `{ customerId, protocol, created }` from `response.handoff`.

State: `idle → pending → idle` (one in flight per conversation; send disabled while pending).

## 7. Trace view model (Studio, derived)

`toTrace(response)` → `{ decision, steps: [{ step, agents: [{ agent, status, latency_ms,
usage, toolCalls: [{ name, arguments, status, latency_ms, attempts, retrieval? }] }] }],
guardrails, retrievalFindings?, handoff, answerOrigin, timings, latency_ms, usage, request_id,
trace_id }`. Agents grouped by `step` (same step = parallel). Missing optional data renders as
"not run" or is omitted.

## 8. Scenario, reports, session metrics (Studio)

- `Scenario` (`studio/src/data/scenarios.json`): `{ id, title, customer, messages: string[],
  expected, capabilities: string[], recommended: boolean, challenge: boolean,
  golden_case_id? }`. 18 entries; the 10 with `challenge: true` carry `golden_case_id`
  (`s01-…` to `s10-…`) and their exact message.
- Evaluation reports: `@reports/baseline.json`, `@reports/final.json`, read only (fields in
  research R8). Corrections are shown in their own section, apart from the baseline-versus-final
  comparison (agent changes).
- `SessionMetrics(executions)`: requests (all attempts), ok count, error rate (errors / requests),
  latency `{ p50, max, n }` over `ok` responses' `latency_ms` (p50 nearest-rank:
  `sorted[ceil(0.5·n) − 1]`, as in the evaluation reports), per-agent latency, token totals,
  agent and tool usage counts, guardrail event counts, recent executions (newest first). Empty
  state when there are no executions.
