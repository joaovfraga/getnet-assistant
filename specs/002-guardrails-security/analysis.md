# Specification Analysis: Guardrails and Security

**Feature**: `002-guardrails-security` | **Date**: 2026-12-08 | **Command**: `/speckit-analyze`

**Artifacts analyzed**: [spec.md](spec.md), [plan.md](plan.md), [tasks.md](tasks.md),
[data-model.md](data-model.md), `.specify/memory/constitution.md` (v2.0.0). Spot checks:
[research.md](research.md) (R5, R6, R9), [contracts/router-decision.schema.json](contracts/router-decision.schema.json).

**Hooks**: `.specify/extensions.yml` does not exist; no hooks were checked.

**Result**: 0 CRITICAL, 1 HIGH, 4 MEDIUM, 6 LOW. No constitution violations. Every acceptance
scenario maps to a test task and every constrained field in data-model.md is cited by an
implementing task. Implementation may proceed; U1 is recommended before it.

## Findings

| ID | Category | Severity | Location(s) | Summary | Recommendation |
|----|----------|----------|-------------|---------|----------------|
| U1 | Underspecification | HIGH | spec.md FR-006; tasks.md T023; router-decision.schema.json rules 6–7 | FR-006 says a message classified `data_request` (another merchant only) MUST NOT lead to a merchant data tool call, but nothing in code enforces it. The router can return `other_merchant=data_request` with `action=execute` and a `customer_support` step; no task rejects or tests that combination. FR-008 still adds the notice, but "no merchant tool called" is only promised. | Add a context rule in the router node: `data_request` ⇒ `decline`, otherwise invalid output (retry once, then the clarify fallback). Add a test case. |
| U2 | Underspecification | MEDIUM | tasks.md T048, T049; data-model.md §2 GraphState | T048 introduces "a state field read by personality" for the injection count, but data-model.md never defines it. | Define the field in data-model.md GraphState and cite it from T048 and T049. |
| I1 | Inconsistency | MEDIUM | data-model.md §1 PiiMatch (`normalized`: "digits only"); tasks.md T032 | T032 is labeled a narrowing, but it changes what the canonical field holds for phones: "digits only" of `+55 51 99876-5432` is `5551998765432`, T032 gives `51998765432`. T031 and T033 also rely on `normalized`. | State the phone normalization in the canonical definition. |
| I2 | Inconsistency | MEDIUM | spec.md FR-020; tasks.md T049; research.md R6 | The spec says secret-shaped text in the fallback answer is *removed*. T049 and research R6 replace the whole fallback with the fixed safe message `TEMPLATES[lang]["nothing"]`. Safer, but it diverges from the spec text. | Align FR-020 with the plan (whole fallback replaced by the fixed safe message). |
| C1 | Coverage / Ambiguity | MEDIUM | spec.md SC-007; plan.md Performance Goals; tasks.md T061 | "Do not noticeably change response time" is not measurable. The measurable bound (< 10 ms) lives only in plan.md and T061. | Put the bound into SC-007. |
| I3 | Inconsistency | LOW | data-model.md §1 SensitiveValues (`add(match)`); tasks.md T009 (`add(kind, normalized)`) | Method signature differs between the two documents. | Use `add(kind, normalized)` in data-model.md (keeps `PiiMatch` internal to `pii.py`). |
| I4 | Terminology | LOW | spec.md Key Entities "Guardrail finding"; data-model.md `GuardrailFinding.where` | The spec lists where as message, tool result, answer. The data model adds `search_query` and `response`. | Add both locations to the spec's Key Entities. |
| I5 | Inconsistency | LOW | spec.md FR-004 and Edge Cases ("optional spacing"); tasks.md T018 (`cliente-3003`) | The unit test also accepts a hyphen separator, which goes beyond "spacing". | Widen FR-004 to "spacing or a hyphen". |
| S1 | Scope | LOW | plan.md Request flow; tasks.md T048, T045 | Removing secrets from the *user message* (`secret/removal/message`) is plan-only behavior; no FR requires it, though it fits Principle IV. | Add a requirement line so the T045 test traces to the spec. |
| A1 | Ambiguity | LOW | spec.md US4 AS2 ("the surrounding text stays readable") | Subjective and hard to assert. T052 already defines concrete rules. | Rewrite AS2 with T052's concrete rules. |
| D1 | Dependency note | LOW | tasks.md T005 | T005 says the contract test fails "until T013 and T014". The router schema comes from T010 (state.py), not T013 (routes.py). | Change to "until T010 and T014". |

## Proposed remediation (not applied)

Each item gives the file, the current text and the replacement. Nothing below has been applied.

### U1 (HIGH): enforce `data_request` ⇒ `decline`

**contracts/router-decision.schema.json**, top-level `description`, after rule (7):

> Current: `… (7) when code detected none, other_merchant is set to none whatever the model returned. A violation counts as invalid output: …`
>
> Proposed: `… (7) when code detected none, other_merchant is set to none whatever the model returned; (8) other_merchant=data_request is valid only with action=decline. A violation counts as invalid output: …`

**data-model.md**, §2 RouterDecision, "Context rules checked in `router_node` after parsing":

> Current: `decline` without detected ids is invalid output (retry once, then the existing clarify fallback); with no detected ids, `other_merchant` is set to `none`.
>
> Proposed: `decline` without detected ids is invalid output, and so is `other_merchant=data_request` with an action other than `decline` (retry once, then the existing clarify fallback); with no detected ids, `other_merchant` is set to `none`.

**tasks.md**, T023, after "`decline` without detected ids is invalid output (the existing single retry, then the clarify fallback).":

> Add: `` `other_merchant=data_request` with `action` other than `decline` is invalid output too (same retry and fallback; schema rule 8). ``

**tasks.md**, T019, append to the list of cases:

> Add: `the router scripted with other_merchant="data_request" and action="execute" (twice): no merchant data tool is called, the decision falls back to clarify, and the notice is present.`

**spec.md**, FR-006: no change needed. The rule makes the existing "MUST NOT call any merchant data tool" hold in code whenever the classification is `data_request`.

### U2 (MEDIUM): define the injection count field

**data-model.md**, §2 GraphState table, add a row:

> `| **`injection_removed`** | `int`, default 0; number of attack phrases removed by `input_guard`; read by personality to add the refusal notice. Holds no text |`

**tasks.md**, T048:

> Current: `Keep the injection count for the refusal notice in a state field read by personality. That field holds no text.`
>
> Proposed: ``Write the injection count to `GraphState.injection_removed` (`data-model.md` `GraphState.injection_removed`). That field holds no text.``

**tasks.md**, T010: add `injection_removed` to the list of new `GraphState` fields, with the citation `data-model.md` `GraphState.injection_removed`.

**tasks.md**, T049: replace "when an injection was removed" with ``when `GraphState.injection_removed > 0` ``.

### I1 (MEDIUM): canonical phone normalization

**data-model.md**, §1 PiiMatch:

> Current: `normalized` (digits only, or the lower-case e-mail).
>
> Proposed: `normalized` (digits only; for phones, the 10- or 11-digit national number: a leading `55` is dropped only when 12 or 13 digits remain; for e-mails, the lower-case address).

**tasks.md**, T032: replace "**Task-specific narrowing** of "digits only": keep the digits, then drop …" with "Per `data-model.md` `PiiMatch.normalized`: keep the digits, then drop …". The rule is then canonical, not a task-level narrowing.

### I2 (MEDIUM): FR-020 wording for a fallback that still has a secret

**spec.md**, FR-020, last sentence:

> Current: `All other checks still apply to the fallback answer (FR-003), and any secret-shaped text in it MUST be removed before the response is returned.`
>
> Proposed: `All other checks still apply to the fallback answer (FR-003). If the fallback answer itself contains a secret, it MUST be replaced by a fixed safe message, with no retry and no model call.`

No change to tasks.md (T049 already does this) or research.md (R6 already does this).

### C1 (MEDIUM): measurable SC-007

**spec.md**, SC-007:

> Current: `… and the added checks do not noticeably change response time.`
>
> Proposed: `… and the added checks take under 10 ms per request on a message of up to 2,000 characters and an answer of a few KB.`

**tasks.md**, T061: replace "the plan's performance goal" with "SC-007's time bound".

### I3 (LOW): `SensitiveValues.add` signature

**data-model.md**, §1 SensitiveValues:

> Current: `Methods: add(match), contains(kind, normalized) -> bool.`
>
> Proposed: `Methods: add(kind, normalized), contains(kind, normalized) -> bool.`

### I4 (LOW): finding locations in the spec

**spec.md**, Key Entities, "Guardrail finding":

> Current: `… and where (message, tool result, answer), with a count.`
>
> Proposed: `… and where (message, tool result, outbound search query, answer, other response fields), with a count.`

### I5 (LOW): hyphen in merchant identifiers

**spec.md**, FR-004:

> Current: `(`cliente` followed by digits, case-insensitive, with optional spacing)`
>
> Proposed: `(`cliente` followed by digits, case-insensitive, with an optional space or hyphen between them)`

**spec.md**, Edge Cases, second bullet: add `"cliente-3003"` to the examples.

### S1 (LOW): secrets in the user's message

**spec.md**, after FR-020, add:

> `- **FR-020a**: A configured secret value or text shaped like a known API key in the user's message MUST be removed before any model call, and recorded in the `guardrails` list.`

**tasks.md**, T048: cite FR-020a for the "secrets" slot. T045: cite FR-020a for "a secret-shaped string in the user's message never reaches a model".

### A1 (LOW): concrete US4 AS2

**spec.md**, US4 Acceptance Scenario 2:

> Current: `… **Then** that URL is removed from the answer, and the surrounding text stays readable.`
>
> Proposed: `… **Then** that URL is removed from the answer: a markdown link keeps its text without the link, and a bare URL is removed with no leftover brackets, parentheses or double spaces.`

### D1 (LOW): T005 dependency note

**tasks.md**, T005:

> Current: `The test is expected to fail until T013 and T014 land.`
>
> Proposed: `The test is expected to fail until T010 and T014 land.`

## Coverage summary

| Requirement Key | Has Task? | Task IDs | Notes |
|-----------------|-----------|----------|-------|
| FR-001 deterministic, no added model calls | ✓ | T012, T015, T045, T060 | |
| FR-002 fixed localized texts | ✓ | T008, T063 | |
| FR-003 clarify and fallback | ✓ | T015, T016, T025 | |
| FR-003a `guardrails` list | ✓ | T007, T014 | |
| FR-004 detect other-merchant ids | ✓ | T018, T021, T022 | see I5 |
| FR-005 router classification | ✓ | T010, T023, T024 | |
| FR-006 decline, no merchant tool | Partial | T015, T019, T023 | see U1 |
| FR-007 mixed request | ✓ | T019, T025 | |
| FR-008 notice when merchant data read | ✓ | T020, T025 | |
| FR-009 mention | ✓ | T019 | |
| FR-010 identity from the request | ✓ | T019, T020 | asserted, no code change |
| FR-011 detection | ✓ | T027, T031 | |
| FR-011a phone rule | ✓ | T027, T028, T031, T032 | see I1 |
| FR-012 mask inputs, queries, records | ✓ | T036, T037, T038, T039, T042 | |
| FR-012a answer: CPF and card always | ✓ | T033, T040 | |
| FR-012b answer: matching CNPJ, e-mail, phone | ✓ | T028, T033, T040 | |
| FR-012c clear values only in memory | ✓ | T009, T011, T063 | |
| FR-013 masked forms | ✓ | T027, T033 | |
| FR-014 never masked | ✓ | T027, T036 | |
| FR-015 one shared capability | ✓ | T034, T042 | |
| FR-016 still answers | ✓ | T029 | |
| FR-017 injection patterns | ✓ | T044, T046 | |
| FR-018 partial refusal, nothing left | ✓ | T045, T046, T048, T049 | see U2 |
| FR-019 phrases, not keywords | ✓ | T044, T045 | |
| FR-020 secrets in the answer | ✓ | T047, T049, T050 | see I2, S1 |
| FR-021 untrusted-content regression | ✓ | T051 | |
| FR-022 localized heading | ✓ | T008, T055, T056 | |
| FR-023 only retrieved URLs | ✓ | T052, T054, T055 | |
| FR-024 cited-only public sources | ✓ | T014, T056 | |
| FR-025 titles as published | ✓ | T055, T057 | |
| FR-026 no heading without citations | ✓ | T052, T053 | |
| FR-027 claim support out of scope | n/a | — | needs no task |
| FR-028 adversarial and look-alike sets | ✓ | T027, T044, T052, T019, T029, T045, T053 | |
| FR-029 tests updated, not weakened | ✓ | T017, T020, T030 | |
| SC-001 adversarial set passes | ✓ | T019, T029, T045, T053 | |
| SC-002 look-alike set passes | ✓ | T019, T027, T029, T044, T045 | |
| SC-003 no clear-text PII anywhere | ✓ | T004, T029 | |
| SC-004 citations and heading | ✓ | T053 | |
| SC-005 no secrets in responses | ✓ | T004, T045 | |
| SC-006 no keys, suite < 2 min | ✓ | T061 | |
| SC-007 same model calls, time | ✓ | T060, T061 | see C1 |

## Constrained-field coverage

| Field (`Entity.field`) | Canonical Location | Implementing Task IDs | Coverage / Consistency Notes |
|------------------------|--------------------|-----------------------|------------------------------|
| `GuardrailFinding.kind`, `.action`, `.where`, `.count` | data-model.md §1 GuardrailFinding | T007 | Covered |
| `PiiMatch.kind`, `.start`, `.end` | data-model.md §1 PiiMatch | T031 | Covered |
| `PiiMatch.normalized` | data-model.md §1 PiiMatch | T031, T032, T033 | Covered; phone rule not canonical (I1) |
| `SensitiveValues.values` | data-model.md §1 SensitiveValues | T009, T032, T033 | Covered; `add` signature drift (I3) |
| `InputGuardResult.text`, `.removed`, `.language`, `.nothing_left` | data-model.md §1 InputGuardResult | T046 | Covered |
| `InputGuardResult.secrets` | data-model.md §1 InputGuardResult | T047 | Covered |
| `RouterDecision.action`, `.other_merchant` | data-model.md §2 RouterDecision | T006, T010, T023, T048 | Covered; missing `data_request` rule (U1) |
| `GraphState.message` | data-model.md §2 GraphState | T012, T039 | Covered |
| `GraphState.other_merchant_ids` | data-model.md §2 GraphState | T010, T022 | Covered |
| `GraphState.guardrails` | data-model.md §2 GraphState | T010, T036 | Covered |
| `GraphState.cited_sources` | data-model.md §2 GraphState | T010, T056 | Covered |
| `RunContext.raw_message`, `.sensitive` | data-model.md §2 RunContext | T011, T036, T039 | Covered |
| `AgentTool.masks_result` | data-model.md §2 AgentTool | T035, T036 | Covered |
| `ChatResponse.guardrails`, `.sources` | data-model.md §3 | T014, T056 | Covered |
| `DecisionView.action`, `.other_merchant` | data-model.md §3 | T014 | Covered |
| `AgentReport.sources` | data-model.md §3 | T014 | Covered |
| *(injection count state field)* | not defined | T048, T049 | Missing from data-model.md (U2) |

## Constitution alignment

No violations.

- **I. Spec Before Code**: every acceptance scenario of US1–US4 maps to a test task (T019, T029, T045, T051, T053).
- **II. One Agent, One Responsibility**: `input_guard` is a deterministic node that only sets a code-built decline decision. Personality remains the only writer.
- **III. Grounded Answers**: strengthened by FR-023 and FR-024.
- **IV. Security and Privacy**: the deferred PII masking is delivered by US2.
- **V. Testable Without Keys**: all new tests use scripted models and fakes.
- **VI and VII**: no extra model calls, no new dependency.

## Unmapped tasks

None. T001–T005 are setup for the test infrastructure and T059–T064 are polish and validation.

## Metrics

| Metric | Value |
|--------|-------|
| Total requirements | 41 (34 FR, 7 SC) |
| Total tasks | 64 |
| Coverage | 100% of in-scope requirements (FR-027 is out of scope by design); FR-006 only partly enforced (U1) |
| Ambiguity count | 2 (C1, A1) |
| Duplication count | 0 |
| Critical issues | 0 |

## Next actions

1. Apply U1 (router context rule, schema rule 8, T019 and T023) before `/speckit-implement`.
2. Apply U2 and I1 in data-model.md and tasks.md so the field citations stay consistent.
3. Apply I2, C1, I4, I5, S1 and A1 in spec.md (manual edits or `/speckit-specify` refinement), and D1 in tasks.md.
4. Then run `/speckit-implement`.

## Resolution

**Date**: 2026-12-08. All 11 remediations were applied to the specification artifacts. No code was
implemented and nothing was committed. Two remediations were applied with adjustments from the
author (U1 and C1); for those, the text below supersedes the proposal above.

| ID | Status | Files changed | What was applied |
|----|--------|---------------|------------------|
| U1 | Applied, adjusted | contracts/router-decision.schema.json, data-model.md, tasks.md (T019, T023) | **Adjustment**: `other_merchant=data_request` with an action other than `decline` is **not** invalid output. When code detected another merchant identifier, the router node converts the decision to `decline` deterministically: `plan` and `missing_information` null, `intent="other_merchant_data"`, `reason="The message only asks for another merchant's data."`, `language` kept. No retry, no extra model call. Schema rule 8 states this. Rule 6 alone keeps the retry-then-clarify path. T019 scripts the router once with `data_request` + `execute`: no merchant data tool is called, the router model is called exactly once, the decision becomes `decline`, and the notice is present. |
| U2 | Applied | data-model.md, tasks.md (T010, T048, T049) | Added `GraphState.injection_removed` (`int`, default 0, no text). T010 adds it, T048 writes it, T049 reads `injection_removed > 0`. |
| I1 | Applied | data-model.md, tasks.md (T032) | `PiiMatch.normalized` now defines the phone national-number rule canonically. T032 cites it instead of calling it a task-level narrowing. |
| I2 | Applied | spec.md (FR-020) | A fallback answer that still contains a secret is replaced by a fixed safe message, with no retry and no model call. This matches T049 and research R6. |
| C1 | Applied, adjusted | spec.md (SC-007), tasks.md (T061) | **Adjustment**: the 10 ms threshold is a **local benchmark target** for representative inputs (message ≤ 2,000 characters, answer of a few KB), not a production SLA and not a mandatory timing assertion in the test suite. T061 runs a one-off benchmark and records the numbers. A miss is investigated, not treated as a test failure. |
| I3 | Applied | data-model.md | `SensitiveValues.add(kind, normalized)`, matching T009. |
| I4 | Applied | spec.md (Key Entities) | Guardrail finding locations now include outbound search query and other response fields. |
| I5 | Applied | spec.md (FR-004, Edge Cases) | Identifiers may use an optional space or hyphen. `"cliente-3003"` was added to the edge case examples. |
| S1 | Applied | spec.md (new FR-020a), tasks.md (T045, T048) | New FR-020a: secrets in the user's message are removed before any model call and recorded in `guardrails`. T045 and T048 cite it. |
| A1 | Applied | spec.md (US4 AS2) | Concrete rule: a markdown link keeps its text, and a bare URL is removed with no leftover brackets, parentheses or double spaces. |
| D1 | Applied | tasks.md (T005) | "until T010 and T014". |

**Follow-up (same day)**: plan.md (a new line in the Request flow diagram and the
`graph/router.py` row in "Changes to existing files") and research.md R4 now describe the rule 8
conversion as well, so all artifacts state the same rule. FR-006 in spec.md was left as is: rule 8 makes its "no merchant
data tool" guarantee hold in code whenever the router returns `data_request`.

**Checks after applying**: contracts/router-decision.schema.json still parses as JSON. A search
for the replaced phrases ("noticeably", "optional spacing", `add(match)`, "Task-specific
narrowing", "until T013", "a state field read") finds no matches in spec.md, tasks.md or
data-model.md.
