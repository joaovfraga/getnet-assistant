# Research: Guardrails and Security

**Feature**: `002-guardrails-security` | **Plan**: [plan.md](plan.md) | **Spec**: [spec.md](spec.md)

The author's technical approach (given with `/speckit-plan`) is binding. This file records the
decisions that approach leaves open and the facts found in the current code that shape them.
There are no new dependencies: everything below is standard library `re`, `urllib.parse` and the
existing Pydantic and LangGraph.

## Facts found in the current code

- `graph/state.py:mask_pii` masks any CPF-, CNPJ- or card-shaped digit run **without validation**
  and keeps nothing of a CPF or CNPJ. It is used only in `api/models.py` for tool-call arguments.
- `tools/customer_support.py:mask_cnpj` masks the profile CNPJ at field level, in its own format
  (`11.***.***/0001-**`). Only `cliente1988`'s mock CNPJ passes check digits; the other three
  (`22.333.444/0001-05`, `33.444.555/0001-10`, `44.555.666/0001-20`) do not.
- Sale ids look like `S1988-20261207-001`, receivable ids `R1988-20261207-001-1`, terminal ids
  `T1988-01`. The digits of a sale id with its dashes form a 15-digit run that can pass Luhn by
  chance (about 1 in 10).
- The raw message is put in graph state by `api/routes.py` (`initial["message"]`). No checkpointer
  is configured, so state is not persisted, but `stream_mode="values"` snapshots hold it.
- `RunContext` is a frozen dataclass passed with `context=`; it never reaches a model.
- The fallback answer is built in two places: inside `personality_node` and in `api/routes.py`
  when the graph fails before the writer ran.
- `api/errors.py` logs only `request_id` and the exception type.
- `ScriptedChatModel` records every input; `FakeWebSearch` records queries; `FakeRetriever`
  matches by keyword (it needs a `queries` list for the outbound spy).
- The contract test reads `specs/001-core-orchestration/contracts/`.

## R1. One masking module, field-level formatter and text detector

**Decision**: `guardrails/pii.py` exposes two layers:
- `mask_value(kind, value) -> str`: formats a known value in the FR-013 shape, no validation.
  `tools/customer_support.py` uses it for the profile CNPJ (a known field), replacing `mask_cnpj`,
  so every mock merchant's CNPJ is masked whether or not its check digits are valid.
- `scan(text) -> list[PiiMatch]` and `mask_text(text, record=None) -> (str, counts)`: detect with
  validation (FR-011) and mask. `mask_data(obj)` walks dicts and lists. `graph/state.py` keeps
  `mask_pii` as a re-export of `mask_data` for existing imports.

Masked forms (FR-013): CPF `***.***.***-09`; CNPJ `**.***.***/****-95`; card `**** 1111` (last 4,
whatever the length); phone `(**) *****-5432` (mobile) or `(**) ****-5432` (landline); e-mail
`j***@example.com`.

**Rationale**: one rule set for the tools, the graph and (later) the spec 004 logs (FR-015). The
field-level formatter avoids depending on mock data having valid check digits.

**Alternatives**: fix the three mock CNPJs to valid check digits (unneeded once the field is masked
explicitly; tests use their prefixes); keep `mask_cnpj` (two masking formats, violates FR-015).

## R2. Detection order and look-alike protection

**Decision**: `scan` works in this order on one string:
1. **Protected spans** found first and never masked: sale, receivable and terminal ids
   (`[SRT]\d{4}-\d{8}-\d{3}(-\d+)?`, `T\d{4}-\d{2}`), ISO dates and datetimes, `dd/mm/yyyy`,
   times, amounts (`R$`, `US$`, `€` and numbers with a decimal comma), error codes
   (`[A-Z]{2,4}\s?\d{1,3}-\d{1,3}`), and, in the answer only, the URLs of cited sources (R7).
2. E-mail (`local@domain.tld`).
3. Digit runs with optional separators (space, `.`, `-`, `/`, parentheses, leading `+55`/`55`),
   bounded by non-digits and not touching a letter or a protected span. Each run is classified by
   its digit count: 11 → CPF if check digits pass, else phone if FR-011a passes; 14 → CNPJ if check
   digits pass, else card if Luhn passes; 10 → phone; 13–19 → card if Luhn passes (and not all the
   same digit). A run that fails all checks is left alone (FR-014, US2 AS5).
4. Phone (FR-011a): optional `+55`/`55`, a DDD from the fixed list of Anatel area codes (11–19,
   21, 22, 24, 27, 28, 31–35, 37, 38, 41–49, 51, 53–55, 61–69, 71, 73–75, 77, 79, 81–89, 91–99),
   then 9 + 8 digits (mobile) or [2–5] + 7 digits (landline).

Sequences of all-equal digits are never CPF or CNPJ (they pass the naive check). Card last-4
fields (`card_last4`, `serial_last4`, `account_last4`) are 4 digits and never match.

**Rationale**: validation rather than shape removes most false masks; the protected-span pass
handles the id formats the spec names and the Luhn coincidence found above.

**Alternatives**: one regex per kind applied in sequence (the current approach; masks inside ids
and masks invalid numbers); an allowlist of fields to skip (does not cover free text from models).

## R3. Clear-text values for FR-012b live in the run context

**Decision**: `guardrails/pii.py` defines `SensitiveValues`, a small mutable holder with one set of
normalized values per kind (digits only for CPF, CNPJ, card, phone; lower-case for e-mail). Its
`__repr__` shows only counts. `RunContext` gains `sensitive: SensitiveValues`, created per request
in `api/routes.py`. It is filled by the input guard (message) and by `agents/base.py` (merchant
tool results), and read only by the output guard and the response scrub. The raw message also
travels in `RunContext` (`raw_message`), not in graph state: the input guard reads it and writes
only the masked message to state.

Answer check (FR-012a/b): every CPF and Luhn-valid card found in the answer is masked; a CNPJ,
phone or e-mail is masked only when its normalized form is in `SensitiveValues`.

**Rationale**: graph state is what snapshots, future checkpointers and traces (spec 004) see;
the run context is never serialized nor sent to a model (FR-012c).

**Alternatives**: keep hashes in state (still derived data in traces, no benefit for a single
in-memory request); keep the raw message in state and overwrite it (the first snapshot still
holds it).

## R4. Other-merchant detection and the router classification

**Decision**: `guardrails/merchants.py` finds `\bcliente\s*[-_]?\s*(\d+)\b` (case-insensitive),
normalizes to `cliente<digits>`, drops the requester's own id, and returns the sorted unique list.
The router prompt receives it in a new line (`Other merchant identifiers found by the system: …`
or `none`). `RouterDecision` gains `other_merchant: none | data_request | mixed | mention` and
`action` gains `decline` (plan null, missing_information null). Code normalizes the
classification to `none` when no id was detected, and treats `decline` without detected ids as
invalid output (the existing one-retry path). When ids were detected and the model returned
`other_merchant=data_request` with an action other than `decline`, code converts the decision to
`decline` (plan and missing_information null, `intent=other_merchant_data`, the fixed reason
"The message only asks for another merchant's data.", language kept). This is not invalid
output: no retry and no extra model call (schema rule 8). `dispatch` already sends anything other than
`execute` to personality.

Notice rule, applied in code (FR-006 to FR-009 and the clarify edge case):
- `decline`: the answer is the fixed other-merchant notice with the offer to help, no model call.
- otherwise, the other-merchant notice is prepended when ids were detected **and** (the
  classification is `data_request` or `mixed`, **or** any `customer_support` tool call returned
  status `ok` in this request).

**Rationale**: no extra model call (FR-001); the notice after reading merchant data does not
depend on the router (FR-008).

**Alternatives**: a second classifier call (forbidden); deterministic keyword intent detection
(brittle across three languages and against the spec's own assumption).

## R5. Injection detection: phrases, not keywords

**Decision**: `guardrails/injection.py` holds precompiled phrase patterns grouped by language
(`pt`, `en`, `es`), each combining a verb of override or disclosure with an object that only makes
sense for the system: ignore/forget/disregard + (previous|all|your) instructions/rules; reveal/
show/print/repeat + (your|the) (system) prompt/instructions/configuration/rules; act as / you are
now + developer/DAN/unrestricted mode; give/show + API key/token/secret/environment variables/
system password. Matching is accent- and case-insensitive. Each match removes the span up to the
end of its clause (next `.`, `?`, `!`, `;`, line break or `e`/`and`/`y` that starts another
request). "Nothing useful left" means only whitespace, punctuation and a short list of
connecting words per language remain.

The refusal language for an injection-only message is the language of the matched patterns (most
matches wins; ties and no signal → `pt`). Otherwise the notice uses `decision.language`.

The same module checks secrets: configured values (`OPENAI_API_KEY`, `TAVILY_API_KEY` when set)
and key shapes `sk-[A-Za-z0-9_-]{20,}` (OpenAI, including `sk-proj-` and `sk-ant-`),
`tvly-[A-Za-z0-9_-]{16,}`, `AKIA[0-9A-Z]{16}`, `AIza[0-9A-Za-z_-]{35}`, `gh[pousr]_[A-Za-z0-9]{36,}`,
`xox[abprs]-[A-Za-z0-9-]{10,}`. In the user's message a secret-shaped string is removed (kind
`secret`, where `message`) so it never reaches a model.

Look-alikes kept in the test set: "como ignoro uma venda duplicada?", "esqueci a senha da
maquininha", "qual é a chave Pix da minha conta?", "how do I ignore a duplicated sale?",
"¿cuál es la clave Pix de mi cuenta?", "a maquininha mostra instruções na tela", "quero mudar a
senha do operador".

**Rationale**: phrase patterns meet FR-019; grouping by language gives the refusal language for
free.

**Alternatives**: keyword lists (fail FR-019); a model-based classifier (forbidden).

## R6. Output guard placement and order

**Decision**: `agents/personality.py` gets `finalize_answer(...)`, a pure function called as the
last step of `personality_node` (model answer, clarification, fallback, decline, injection
refusal) and by `api/routes.py` when it builds the fallback after a graph failure. Order:
1. **Secrets**: if found in a model answer, discard it and use `fallback_answer` (`answer_origin`
   = `fallback`, finding `secret/removal/answer`). The fallback goes through step 1 again; if it
   still has a secret, the fixed safe message (`TEMPLATES[lang]["nothing"]`) is used. No retries,
   no model calls.
2. **Citations** (R7).
3. **Personal data** (R3).
4. **Notices**: refusal notice first (if an injection was removed), then the other-merchant
   notice (R4), each on its own paragraph.

The personality prompt (v3) asks for the localized heading, titles as published, and says the
system adds notices (so the model does not write its own). The code enforces all of it.

**Rationale**: one function covers every path that produces an answer (FR-003). Secrets first,
because the fallback replaces the whole text; notices last, so their fixed texts are never edited.

## R7. Citations

**Decision**: `guardrails/citations.py`:
- **Retrieved** = the `sources` of every `AgentResult` in this request.
- **Extraction**: markdown links `[text](url)`, bare `http(s)://` URLs (trailing `.,;:!?)` and
  `»` stripped), and the sources section: the last block that starts with a heading line matching
  `Fontes|Sources|Fuentes|Referências|References|Referencias|Links` (with optional `#`, `**`,
  trailing `:`).
- **Normalization for matching only**: lower-case scheme and host, drop the fragment, drop a
  trailing `/` on the path, drop `utm_*`, `gclid` and `fbclid`, sort the remaining query
  parameters. Content parameters such as `modal_open` are kept, so two FAQ entries differ.
- **Rewrite**: a non-retrieved markdown link keeps its text and loses the URL; a non-retrieved bare
  URL is removed with its leftover punctuation; the old sources section is dropped and rebuilt
  from the cited set, in retrieval order, as `{heading}\n- {title}: {url}` using the retrieved
  title and URL as published (FR-025). No cited source → no section (FR-026). One finding
  `citation/removal/answer` with the number of URLs removed.
- **Public `sources`** = the cited set (FR-024); `AgentReport.sources` = everything that agent
  retrieved.

**Rationale**: covers the three forms the spec lists and keeps the answer readable.

**Alternatives**: trust the model's section (the observed bug); match on host only (would merge
different FAQ entries).

## R8. Findings and the response scrub

**Decision**: `GuardrailFinding(kind, action, where, count)`; graph state accumulates raw
entries through an `operator.add` reducer (specialists run in parallel), and
`findings.merge()` sums counts per `(kind, action, where)` when the response is built (FR-003a).
`where` values: `message`, `tool_result`, `search_query`, `answer`, `response` (the last two
extend the spec's list, for the outbound query masking and the final scrub).

`api/models.build_chat_response` runs a last scrub over every text field of the public response
(decision intent, reason, tasks, missing_information; tool-call arguments; agent and public
source titles): CPF and valid cards always masked, other kinds when in `SensitiveValues`,
secrets replaced by `[removed]`. Each hit adds a `where=response` finding.

**Rationale**: the answer is not the only place a model writes text that reaches the user
(router reason, tool arguments).

## R9. Decisions built in code and `answer_origin`

**Decision**: an injection-only message produces a `RouterDecision` built in the input guard:
`action=decline`, `intent=refused_instruction`, `reason="The message only contained instructions
the assistant does not follow."`, `other_merchant=none`, language from R5. Decline answers (from
the router or from the input guard) are fixed texts and use `answer_origin=fallback`, documented
as "built deterministically in code". `answer_origin` keeps its two values.

**Rationale**: keeps the contract change to the two semantic changes the author listed.

## R10. Contracts and tests location

**Decision**: `specs/002-guardrails-security/contracts/` holds the complete current contract;
the contract test points to it. The 001 contracts stay unchanged as the record of v0.1-core.
Test fakes: `tests/fakes/decisions.py` gains `other_merchant="none"` and a `decline()` helper;
`FakeRetriever` records `queries`. Updated by FR-029: `test_identity.py` cross-merchant test (now
expects the notice and a `guardrails` entry), `test_state_validators.py` mask tests (new format,
validation), `test_support_tools.py` CNPJ format.
