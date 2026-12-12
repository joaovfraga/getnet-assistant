# Development history

Records moved out of the README: how the first milestone was validated against the Docker
stack, and where the implementation deviated from the original plan. The current state of the
system is described in the [README](../README.md) and in each spec under [`specs/`](../specs/).

## Validation of the first milestone (v0.1-core)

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
  [Evaluation](../README.md#evaluation-and-observability)).
- Model output varies: the plans and statuses above were stable across runs, but wording and
  the number of sources vary.
- Scenario 10: the answer mentions WhatsApp Business's discontinuation date without the year,
  because the source page omits it.
- Not part of this milestone (deferred by the constitution's milestone exception):
  - PII masking before the router model and other guardrails (spec 002, now delivered: see
    [Security and privacy](../README.md#guardrails-and-security)).
  - JSON logs and tracing (spec 004).

## Deviations from the original plan

From [plan.md, Complexity Tracking](../specs/001-core-orchestration/plan.md#complexity-tracking),
plus choices made during implementation:

- **Sources**:
  - The Get Mini manual URL was replaced (the old one returns 404).
  - The Get Clássica manual and the `get-ajuda-*` help articles were added.
  - `/duvidas/pos-digital/` is not ingested (404).
- **Decline scenario**: `cliente1988`'s decline is `ADQ 4-91` from the terminal, which has
  documented guidance; the issuer decline (`cliente3003`) exercises the "not found" path.
- **Extra settings**: `MODEL_REASONING_EFFORT`, `EMBEDDING_MODEL`, `KB_MIN_SCORE`,
  `PERSONALITY_RESERVE_SECONDS` and the other variables in [`.env.example`](../.env.example).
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
