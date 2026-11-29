# Product policies

This directory contains current, cross-milestone product policies owned by durable capabilities.
Policies define operational rules that multiple milestones, interfaces, tests, or release gates
must apply consistently. They remain separate from milestone plans because their authority and
maintenance continue after the milestone that first introduced them.

Policies elaborate the product requirements, accepted ADRs, and system design; they do not override
those authorities. If a proposed policy change conflicts with an accepted decision or changes a
hard-to-reverse interface, update or add the owning ADR before changing the policy.

## Policies

- [Financial calculation policy](financial_calculation.md) — versioned arithmetic, precision,
  import safety, coverage, diversification, unrealized performance, Goal projection, and the
  reserved cash-flow interface.
- [Provider activation policy](provider_activation.md) — provider modes, endpoint behavior,
  request budgets, failure handling, rights, privacy constraints, and live-account activation.
- [Observability and redaction policy](observability_and_redaction.md) — authoritative execution
  records, export failure behavior, bounded signal/attribute allow-lists, and prohibited data.

## Maintenance rules

- Version formula, interpretation, activation, or compatibility changes that can alter observable
  behavior, and add corresponding fixtures and qualification evidence.
- Update affected plans, interfaces, tests, configuration guidance, and machine-readable evidence
  paths in the same change.
- Keep external-source analysis and service comparisons in [research](../research/README.md); a
  policy records the selected rule, not every rejected alternative.
- Keep milestone-specific delivery outcomes in [plans](../plans/README.md). Plans summarize the
  policy decision and link here rather than copying the full policy.
- Preserve explicit unavailable, partial, stale, unpriced, unapproved, and unsupported states. Do
  not weaken a policy to make incomplete implementation appear operational.
