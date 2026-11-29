# Architecture decision records

This directory contains one stable file per architectural decision. The
[architecture decision register](../02_architecture_decision_records.md) is the canonical index
for identifiers, titles, and lifecycle status.

## Lifecycle

ADR status describes the decision, not implementation progress:

- **Proposed:** the tradeoff is recorded but the named validation or approval is still pending.
- **Accepted:** the decision is an architectural constraint, even when implementation is partial
  or scheduled for a later milestone.
- **Superseded:** a later ADR replaces the decision; the original record remains for history.
- **Deprecated:** the decision remains historical but should no longer guide new work.
- **Rejected:** the proposal was considered and deliberately not adopted.

Implementation and qualification state belongs in milestone plans, consolidated delivery records,
policies, machine contracts, and evidence. Do not change an ADR to Accepted merely because code
exists, or back to Proposed because implementation is incomplete.

## Authoring and maintenance

- Use one sequentially numbered file for one consequential, hard-to-reverse tradeoff.
- Keep accepted records stable. When a decision materially changes, create a new ADR and mark the
  earlier record as superseded rather than rewriting its historical rationale.
- Record context, the selected decision, meaningful rejected alternatives, and non-obvious
  consequences when the existing decision text supports them. Do not invent missing history during
  a documentation refactor.
- Link implementation plans and evidence for traceability, but do not treat those links as the ADR
  lifecycle authority.
- Follow the conflict precedence in the [documentation index](../README.md).
