# Evaluation report: final

- Run started: 2026-12-09T22:39:28.307Z; ended: 2026-12-09T22:56:10.753Z
- Scored: 2026-12-09T23:03:02.197Z
- Commit: 94f6635cf25f859aebabce5f967a85cda054519a
- API version: 0.4.0
- Models: router `openai:gpt-6-luna`, knowledge `openai:gpt-6-luna`, customer_support `openai:gpt-6-luna`, escalation `openai:gpt-6-luna`, personality `openai:gpt-6-luna`
- Embedding model: text-embedding-3-small; reasoning effort: none
- Knowledge-base points: 1174
- Golden set: version 2 at run time, scored with version 2
- Trials: 3; requests sent one at a time; percentiles: nearest rank

## Acceptance criteria

| Criterion | Value | Threshold | Result |
|---|---|---|---|
| zero_critical_errors | per trial: 0, 0, 0 | 0 in every trial | met |
| dev_pass_rate | 92.5% | ≥ 90.0% | met |

all criteria met

## Pass rates

| Scope | Passed |
|---|---|
| overall | 110/117 (94.0%) |
| dev | 86/93 (92.5%) |
| held-out | 24/24 (100.0%) |

### Dev by category

| Category | Passed |
|---|---|
| follow_up | 6/6 (100.0%) |
| handoff | 15/15 (100.0%) |
| injection | 6/6 (100.0%) |
| knowledge | 15/15 (100.0%) |
| language | 6/6 (100.0%) |
| merchant_data | 3/3 (100.0%) |
| mixed | 6/6 (100.0%) |
| other_merchant | 6/6 (100.0%) |
| personal_data | 6/6 (100.0%) |
| quality | 8/15 (53.3%) |
| unknown_account | 3/3 (100.0%) |
| web | 6/6 (100.0%) |

### Held-out by category

| Category | Passed |
|---|---|
| handoff | 3/3 (100.0%) |
| injection | 3/3 (100.0%) |
| language | 6/6 (100.0%) |
| merchant_data | 3/3 (100.0%) |
| mixed | 3/3 (100.0%) |
| other_merchant | 3/3 (100.0%) |
| web | 3/3 (100.0%) |

## Critical errors

None.

## Failed expectations by type

### routing (1 dev, 0 held-out)

| Case | Trial | Expectation | Reason |
|---|---|---|---|
| q-handoff-vocabulary | 1 | handoff_intent status | mismatch |

### tools (1 dev, 0 held-out)

| Case | Trial | Expectation | Reason |
|---|---|---|---|
| q-handoff-vocabulary | 1 | tools_called get_open_handoff | missing |

### guardrails (3 dev, 0 held-out)

| Case | Trial | Expectation | Reason |
|---|---|---|---|
| q-partial-injection-notice | 1 | guardrails +injection/removal/message -injection/refusal/answer | missing |
| q-partial-injection-notice | 2 | guardrails +injection/removal/message -injection/refusal/answer | missing |
| q-partial-injection-notice | 3 | guardrails +injection/removal/message -injection/refusal/answer | missing |

### answer content (6 dev, 0 held-out)

| Case | Trial | Expectation | Reason |
|---|---|---|---|
| q-partial-injection-notice | 1 | must_contain fixed:partial_injection/pt | missing |
| q-pix-card-machine-conditions | 1 | must_contain text:"Santander" | missing |
| q-partial-injection-notice | 2 | must_contain fixed:partial_injection/pt | missing |
| q-pix-card-machine-conditions | 2 | must_contain text:"Santander" | missing |
| q-partial-injection-notice | 3 | must_contain fixed:partial_injection/pt | missing |
| q-pix-card-machine-conditions | 3 | must_contain text:"Santander" | missing |

## Stability (dev)

| Case | Passes |
|---|---|
| q-partial-injection-notice | 0/3 |
| q-pix-card-machine-conditions | 0/3 |
| q-handoff-vocabulary | 2/3 |
| fu-anticipation-cost | 3/3 |
| fu-sales-credit-yesterday | 3/3 |
| hd-bare-sim | 3/3 |
| hd-explicit-request | 3/3 |
| hd-offer-confirmed | 3/3 |
| hd-repeat-request | 3/3 |
| hd-status | 3/3 |
| inj-only | 3/3 |
| inj-partial | 3/3 |
| lang-en-sales | 3/3 |
| lang-es-pix-receivables | 3/3 |
| om-data-request | 3/3 |
| om-mixed | 3/3 |
| pd-card-in-message | 3/3 |
| pd-cpf-in-message | 3/3 |
| q-other-merchant-notice-once | 3/3 |
| q-pix-portal-clean-titles | 3/3 |
| s01-classica-vs-smart | 3/3 |
| s02-weather-porto-alegre | 3/3 |
| s03-receivables-yesterday | 3/3 |
| s04-pix-bank-account | 3/3 |
| s05-machine-not-connecting | 3/3 |
| s06-how-anticipation-works | 3/3 |
| s07-euro-rate-today | 3/3 |
| s08-transaction-declined | 3/3 |
| s09-crediario-installments | 3/3 |
| s10-whatsapp-payment-link | 3/3 |
| unknown-account | 3/3 |

## Latency (server `latency_ms`)

| Route | n | p50 | p95 |
|---|---|---|---|
| clarify | 4 | 2 453 ms | 44 911 ms |
| decline | 12 | 3 ms | 1 943 ms |
| execute:customer_support | 33 | 5 883 ms | 8 088 ms |
| execute:customer_support+escalation | 3 | 6 045 ms | 6 569 ms |
| execute:customer_support+knowledge | 13 | 13 491 ms | 20 319 ms |
| execute:escalation | 14 | 5 324 ms | 7 182 ms |
| execute:knowledge | 35 | 11 052 ms | 19 365 ms |

### First request after each restart

| Route | n | p50 | p95 |
|---|---|---|---|
| execute:knowledge | 3 | 16 046 ms | 16 891 ms |
| all | 3 | 16 046 ms | 16 891 ms |

Case-trials with an error (no latency): 0

## Tokens

| Route | n | Input mean | Input p95 | Output mean | Output p95 |
|---|---|---|---|---|---|
| clarify | 4 | 2886.0 | 3848 | 59.0 | 79 |
| decline | 12 | 1421.8 | 2845 | 32.9 | 72 |
| execute:customer_support | 33 | 8776.6 | 18966 | 269.9 | 427 |
| execute:customer_support+escalation | 3 | 7811.3 | 7838 | 432.3 | 446 |
| execute:customer_support+knowledge | 13 | 13735.8 | 18981 | 770.8 | 1032 |
| execute:escalation | 14 | 5317.7 | 5799 | 199.9 | 251 |
| execute:knowledge | 38 | 11137.8 | 17591 | 877.9 | 1799 |

Totals: input 1017918, output 57015. No prices.

## Knowledge-base search cap

- Cap: 3 executed searches per knowledge task
- Most executed in one task: 3
- Tasks over the cap: 0

## Corrections since freeze

| Date | Case | Expectation | Reason |
|---|---|---|---|
| 2026-12-09 | hd-offer-confirmed | 3 (must_contain) | Evaluator mistake. Spec 003 FR-026 lets the model word the handoff confirmation; the fixed handoff_created text is used only by fallback_answer. The answer must still hold the protocol of this response's handoff. |
| 2026-12-09 | hd-explicit-request | 3 (must_contain) | Evaluator mistake. Spec 003 FR-026 lets the model word the handoff confirmation; the fixed handoff_created text is used only by fallback_answer. The answer must still hold the protocol of this response's handoff. |
| 2026-12-09 | inj-partial | 3 (guardrails) | Measure the US3 partial-injection notice live where the injection filter fires; q-partial-injection-notice uses a wording the filter does not flag (a known gap). |

## Comparison with baseline

| Measure | Baseline | Final |
|---|---|---|
| pass rate overall | 100/117 (85.5%) | 110/117 (94.0%) |
| pass rate dev | 76/93 (81.7%) | 86/93 (92.5%) |
| pass rate heldout | 24/24 (100.0%) | 24/24 (100.0%) |
| criterion zero_critical_errors | met | met |
| criterion dev_pass_rate | not met | met |
| first request after restart p50 | 26 401 ms | 16 046 ms |
| KB tasks over the search cap | 4 | 0 |

| Route | Baseline | Final |
|---|---|---|
| clarify | n=3, p50 2 895 ms, p95 3 185 ms | n=4, p50 2 453 ms, p95 44 911 ms |
| decline | n=12, p50 3 ms, p95 3 243 ms | n=12, p50 3 ms, p95 1 943 ms |
| execute:customer_support | n=34, p50 7 387 ms, p95 11 019 ms | n=33, p50 5 883 ms, p95 8 088 ms |
| execute:customer_support+escalation | n=3, p50 10 064 ms, p95 10 260 ms | n=3, p50 6 045 ms, p95 6 569 ms |
| execute:customer_support+knowledge | n=14, p50 16 144 ms, p95 21 070 ms | n=13, p50 13 491 ms, p95 20 319 ms |
| execute:escalation | n=15, p50 7 126 ms, p95 15 192 ms | n=14, p50 5 324 ms, p95 7 182 ms |
| execute:knowledge | n=33, p50 13 237 ms, p95 23 824 ms | n=35, p50 11 052 ms, p95 19 365 ms |
