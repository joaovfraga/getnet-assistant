# Specification Quality Checklist: Guardrails and Security

**Purpose**: Validate specification completeness and quality before proceeding to planning
**Created**: 2026-12-08
**Feature**: [spec.md](../spec.md)

## Content Quality

- [x] No implementation details (languages, frameworks, APIs)
- [x] Focused on user value and business needs
- [x] Written for non-technical stakeholders
- [x] All mandatory sections completed

## Requirement Completeness

- [x] No [NEEDS CLARIFICATION] markers remain
- [x] Requirements are testable and unambiguous
- [x] Success criteria are measurable
- [x] Success criteria are technology-agnostic (no implementation details)
- [x] All acceptance scenarios are defined
- [x] Edge cases are identified
- [x] Scope is clearly bounded
- [x] Dependencies and assumptions identified

## Feature Readiness

- [x] All functional requirements have clear acceptance criteria
- [x] User scenarios cover primary flows
- [x] Feature meets measurable outcomes defined in Success Criteria
- [x] No implementation details leak into specification

## Notes

- Revision 2 (2026-12-08): every item re-checked after three changes, and all pass.
  1. Code detects other-merchant identifiers and passes them to the router. The router classifies
     intent in the call it already makes. The guarantees are stated explicitly in User Story 1,
     FR-001, FR-005, FR-006 and the Assumptions.
  2. No allowlist of Getnet contacts. Pattern masking applies to inputs, except retrieved pages
     and web results. In the answer, CPFs and cards are always masked, while CNPJs, e-mails and
     phone numbers are masked only when they match values from the user's message or merchant
     tool results (FR-012 to FR-012c, FR-014). The limitation for web results is documented.
  3. FR-019 now says detection matches known attack phrases, not single keywords.
- Validation checks such as check digits, Luhn and the masking formats are named because they
  are part of the required behavior (they prevent false positives), not implementation choices.
- Public contract changes the plan must record: each agent's retrieved sources are exposed in
  the response (FR-024), and the router decision gains the other-merchant classification
  (FR-005).
- Accepted trade-off: FR-008 is deterministic, so a mention-only message whose plan reads the
  requester's data still gets the notice. Look-alike cases that expect no notice read no
  merchant data (see Edge Cases).
