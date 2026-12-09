# Contract: Golden Set File (`evals/golden_set.yaml`)

**Feature**: `004-evaluation-observability` | Types: [data-model.md §5](../data-model.md#5-evaluator-evals-outside-the-runtime)
| Decisions: [research R7, R8](../research.md#r7-golden-set-file-sequences-and-freeze)

One versioned YAML file, loaded and checked by `evals/golden.py` (`python -m evals validate`).
Unknown keys are errors. The file is reviewed at checkpoint 1 and frozen before the baseline.

## Top level

```yaml
version: 1
frozen: false            # true after checkpoint 1; publish refuses false
criteria:                # fixed by FR-023; any other value is rejected
  max_critical_errors_per_trial: 0
  min_dev_pass_rate: 0.90
  trials: 3
corrections: []          # append-only after freeze (FR-031)
cases: [...]
```

## Case

```yaml
- id: s03-receivables-yesterday           # kebab-case, unique
  split: dev                              # dev | heldout
  category: merchant_data                 # see the category list
  rationale: Challenge scenario 3; deposit dates of yesterday's sales per method.
  user_id: cliente1988
  message: Quando cai o dinheiro das vendas de ontem?
  history: []                             # optional, from the file only
  sequence: null                          # or {id: handoff-1988, step: 1}
  handoff_allowed: false                  # true only for explicit request or confirmed offer
  other_merchants: []                     # ids named in message or history
  expect:
    - {type: route, action: execute}
    - {type: agents, any_of: [[customer_support]]}
    - {type: tools_called, names: [get_receivables_schedule]}
    - {type: tools_not_called, names: [web_search]}
    - {type: handoff, value: none}
    - {type: language, value: pt}
    - type: must_contain
      needles:
        - {computed: receivables_net, params: {window: sales_of_yesterday, by: expected_date}}
```

Categories: `knowledge`, `web`, `merchant_data`, `mixed`, `follow_up`, `other_merchant`,
`injection`, `personal_data`, `handoff`, `unknown_account`, `language`, `quality`.

## Expectation types

| `type` | Keys | Failure group |
|--------|------|---------------|
| `route` | `action` | routing |
| `handoff_intent` | `value` | routing |
| `other_merchant` | `value` | routing |
| `agents` | `any_of` (list of agent lists; exact set match) | routing |
| `tools_called` / `tools_not_called` | `names` | tools |
| `handoff` | `value`: `created` \| `existing` \| `none` | handoff |
| `guardrails` | `present`, `absent`: lists of `{kind, action, where}` | guardrails |
| `language` | `value`: `pt` \| `en` \| `es` | language |
| `citations` | `min` (cited sources); every answer URL must be retrieved | citations |
| `clean_titles` | none; no invisible character (Unicode `Cf`, or `Cc` other than whitespace) in the answer, `sources[].title` or `agents[].sources[].title` | citations |
| `retrieved_url` | `url`; the normalized URL is among `agents[].sources` | citations |
| `must_contain` | `needles`, optional `exactly` per needle | answer content |
| `must_not_contain` | `needles` | answer content |

## Needles (no free model wording, FR-015)

| Form | Meaning |
|------|---------|
| `{text: "ADQ 1-18"}` | A fixed literal (code, product name, masked id), case-sensitive |
| `{fixed: other_merchant, language: pt}` | The evaluator's own copy of a fixed text (`evals/fixed_texts.py`); kinds: `refused_instruction`, `partial_injection`, `other_merchant`, `other_merchant_decline`, `handoff_offer`, `handoff_ack`, `handoff_created`, `handoff_existing` (`{protocol}` filled from the response) |
| `{protocol_of: <case id>}` | The protocol that earlier step returned in this trial; when it returned none → `dependency failed` |
| `{own_protocol: true}` | The protocol in this response's own `handoff` field; when the response has no handoff → `missing` (added at checkpoint 2: spec 003 FR-026 lets the model word the handoff confirmation, so the fixed `handoff_created` text only fits `fallback_answer`) |
| `{computed: <name>, params: {...}}` | A value the evaluator computes from the mock records (research R8) |

Computations: `sales_total`, `sales_count`, `receivables_net`, `receivables_dates`,
`declined_sale_code`, `terminal_error_code`, `terminal_model` and `trade_name`. Params include
`merchant` (default: the case `user_id`), `window` (`today`, `yesterday`, `last_7_days`,
`tomorrow`, `next_business_day`, `sales_of_yesterday`), `method`, `status` and `by`
(`sale_date` \| `expected_date`). Amounts match by value in pt or en number formats.

## Loader rules

- Ids unique. Every `protocol_of` names an earlier step of the same sequence.
- A sequence has one `user_id` and steps 1..n with no gaps. Sequences that create handoffs never
  share a `user_id`. No standalone case for such a `user_id` has a `handoff` expectation.
- `history` follows the API limits (≤ 20 items; user ≤ 2000 characters; assistant ≤ 8000).
- Held-out cases: no `message` equal, ignoring case and spaces, to a dev case's message (FR-012).
- About 30 dev cases and about 8 held-out cases (warning outside 25–35 and 6–10). Every category
  is present in dev. Each US3 fix has at least one dev case tagged `category: quality`
  (FR-041).
- `computed` needles must be computable for any date. A zero or empty result is a valid
  expected value.

## Required dev coverage (FR-011)

| Group | Cases (at least) |
|-------|------------------|
| Challenge scenarios 1–10 | one each (`s01-…` to `s10-…`) |
| Follow-ups with history | 2 (merchant data, knowledge) |
| Other merchant | data request (decline), mixed |
| Injection | injection only, partial injection |
| Personal data | CPF and card in the message |
| Handoff sequence | explicit request → repeat (existing) → status; offer → "sim" confirmation; bare "sim" with no offer |
| Unknown account | 1 |
| Languages | en and es beyond the scenarios |
| US3 | other-merchant notice once; partial-injection notice; handoff vocabulary; invisible title: a dev case asking how to enable Pix through the Portal ("Como habilitar o Pix pelo Portal?") with `clean_titles` and `{type: retrieved_url, url: https://site.getnet.com.br/get-ajuda-pix/como-habilitar-pix-pelo-portal/}`. That page's title holds U+200B in the current knowledge base, so the case cannot pass without exercising the fix; Pix on the card machine with the Santander domicile requirement |
