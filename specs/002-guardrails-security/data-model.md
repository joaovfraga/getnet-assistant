# Data Model: Guardrails and Security

**Feature**: `002-guardrails-security` | **Plan**: [plan.md](plan.md) | **Research**: [research.md](research.md)

Only what changes from [spec 001's data model](../001-core-orchestration/data-model.md) is listed.
Everything else is unchanged.

## 1. Guardrail types (`src/getnet_assistant/guardrails/`)

### GuardrailFinding (`findings.py`, Pydantic, public)

| Field | Type | Rule |
|-------|------|------|
| `kind` | `other_merchant` \| `personal_data` \| `injection` \| `secret` \| `citation` | |
| `action` | `notice` \| `refusal` \| `mask` \| `removal` | |
| `where` | `message` \| `tool_result` \| `search_query` \| `answer` \| `response` | |
| `count` | int ≥ 1 | number of occurrences merged into this entry |

Never holds a value, clear or masked (FR-003a). `merge(list) -> list` sums `count` per
`(kind, action, where)` and orders by kind, then where, then action.

Typical entries:

| Situation | kind / action / where |
|-----------|-----------------------|
| CPF in the message | personal_data / mask / message |
| CNPJ, phone in a merchant tool result | personal_data / mask / tool_result |
| CPF in a knowledge query written by the model | personal_data / mask / search_query |
| Attack phrase removed | injection / removal / message, plus injection / refusal / answer |
| Other merchant named and notice added | other_merchant / notice / answer |
| Model answer had a secret | secret / removal / answer |
| URL not retrieved removed | citation / removal / answer |
| PII or secret in `decision.reason` or tool arguments | personal_data / mask / response, secret / removal / response |

### PiiMatch (`pii.py`, internal)

`kind` (`cpf` \| `cnpj` \| `card` \| `email` \| `phone`), `start`, `end`, `normalized` (digits
only; for phones, the 10- or 11-digit national number: a leading `55` is dropped only when 12 or
13 digits remain; for e-mails, the lower-case address). Never leaves the module except to `SensitiveValues`.

### SensitiveValues (`pii.py`, internal, request-scoped)

| Field | Type | Rule |
|-------|------|------|
| `values` | `dict[kind, set[str]]` | normalized clear-text values seen in the user's message and merchant tool results |

Methods: `add(kind, normalized)`, `contains(kind, normalized) -> bool`. `__repr__` and `__str__` show counts
only. Lives in `RunContext.sensitive`; never in graph state, never logged, never in a model input
(FR-012c).

### Masked forms (FR-013)

| Kind | Example in → out |
|------|------------------|
| CPF | `123.456.789-09` → `***.***.***-09` |
| CNPJ | `12.345.678/0001-95` → `**.***.***/****-95` |
| Card | `4111 1111 1111 1111` → `**** 1111` |
| Phone | `(51) 99876-5432` → `(**) *****-5432`; `(51) 3333-4444` → `(**) ****-4444` |
| E-mail | `joao.silva@example.com` → `j***@example.com` |

### Validation rules

- CPF: 11 digits, check digits valid, not all equal.
- CNPJ: 14 digits, check digits valid, not all equal.
- Card: 13–19 digits, Luhn valid, not all equal.
- Phone (FR-011a): optional `+55`/`55`; DDD in the Anatel list; 11 digits with 9 after the DDD, or
  10 digits with 2–5 after the DDD; a CPF-valid 11-digit run is a CPF.
- Never masked: protected spans (ids `S…`, `R…`, `T…`, dates, times, amounts, error codes such as
  `ADQ 4-91`, last-4 fields), and in the answer the URLs of cited sources.

### Notice (`notices.py`)

Fixed text per `(kind, language)`: `refused_instruction`, `other_merchant` (prepended),
`other_merchant_decline` (the whole answer for a decline, with the offer to help). Plus the
localized sources heading: `Fontes:`, `Sources:`, `Fuentes:`. No text names an internal rule,
agent, tool or configuration (FR-002).

### InputGuardResult (`injection.py` + input guard node, internal)

`text` (message after masking and removal), `removed` (count of attack phrases), `secrets`
(count), `language` (of the matched phrases or `None`), `nothing_left` (bool).

## 2. Graph contracts (changes in `graph/state.py`, `graph/context.py`)

### RouterDecision (structured output, strict)

| Field | Change |
|-------|--------|
| `action` | `execute` \| `clarify` \| **`decline`** |
| **`other_merchant`** | `none` \| `data_request` \| `mixed` \| `mention` (required) |

Validators: `decline` ⇒ `plan` null and `missing_information` null (`execute` and `clarify` rules
unchanged). Context rules checked in `router_node` after parsing: `decline` without detected ids
is invalid output (retry once, then the existing clarify fallback); with no detected ids,
`other_merchant` is set to `none`. With detected ids, `other_merchant=data_request` and an
action other than `decline` is converted in code to `decline`: `plan` and
`missing_information` become null, `intent` becomes `other_merchant_data`, `reason` becomes
"The message only asks for another merchant's data." and `language` is kept. The conversion is
not invalid output: no retry and no extra model call. See [contracts/router-decision.schema.json](contracts/router-decision.schema.json).

### GraphState

| Field | Change |
|-------|--------|
| `message` | now the **masked** message after injection removal; written by `input_guard` |
| **`other_merchant_ids`** | `list[str]`, normalized, without the requester |
| **`guardrails`** | `Annotated[list[GuardrailFinding], operator.add]` |
| **`cited_sources`** | `list[Source]`, written by personality |
| **`injection_removed`** | `int`, default 0; number of attack phrases removed by `input_guard`; read by personality to add the refusal notice. Holds no text |

No clear-text personal value is ever written to state.

### RunContext

| Field | Change |
|-------|--------|
| **`raw_message`** | `str`, the request body message; read only by `input_guard` |
| **`sensitive`** | `SensitiveValues`, new per request |

### AgentTool (`tools/__init__.py`)

| Field | Change |
|-------|--------|
| **`masks_result`** | `bool = False`; `True` for the four customer_support tools. `agents/base.py` masks the result of such tools before the model, the digest and the stored `ToolRun` see it, and adds the values to `RunContext.sensitive` |

## 3. Public API (changes in `api/models.py`)

| Model | Change |
|-------|--------|
| `ChatResponse` | **`guardrails: list[GuardrailFinding]`** (required, may be empty). `sources` now holds only cited sources (semantic change) |
| `DecisionView` | `action` accepts **`decline`**; **`other_merchant`** added (required) |
| `AgentReport` | **`sources: list[Source]`** added (required): everything that agent retrieved |

See [contracts/openapi.yaml](contracts/openapi.yaml).

## 4. State transitions

```text
START → input_guard ─┬─ nothing left after removal ─────────────────────────→ personality → END
                     └→ router ─┬─ decline / clarify ───────────────────────→ personality → END
                                └─ execute → step 1 → advance → [step 2 → advance] → personality → END
```

`input_guard` sets `decision` only in the injection-only case (decline, `refused_instruction`);
a conditional edge after it goes to `personality` when `decision` is set, otherwise to `router`.

Personality, for every path: build the body (model answer, clarification, fallback, or empty for
decline) → `finalize_answer` (secrets → citations → personal data → notices) → `final_answer`,
`answer_origin`, `cited_sources`, `guardrails`.
