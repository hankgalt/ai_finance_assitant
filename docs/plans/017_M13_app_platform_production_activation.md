# M13 — App Platform production activation

Sequence: `017`

[Implementation plan index](../04_implementation_plan.md) · Previous:
[M12](016_M12_app_platform_staging_adoption.md) · Next:
[M14](018_M14_former_project_residual_audit_and_cleanup.md)

Status: **Planned — not implemented**

Scope: PR-018; QR-001–QR-015; ADR-031 through ADR-036; EVAL-21 production extension

## Outcome

Activate Finance Assistant through a separately qualified App Platform production environment as a
greenfield production publication. There is no assumed legacy Finance edge or DNS record to cut
over or restore. Finance retains Application State and both workloads; App Platform owns the
production shared edge, OAuth/session/member boundary, registration, DNS, and TLS.

## Dependencies and entry gates

- M12 Accepted Source live staging adoption is complete at exact Finance and platform revisions.
- The selected production runtime lineage has successful immutable Candidate baselines for both
  the one-time credential-free profile and the complete live-provider profile. Each baseline keeps
  its own exact source and record identity; source equality is not required.
- App Platform has accepted and qualified its production ownership/readiness authority.
- Production project, state, database, knowledge, secrets, provider rights, budget, retention,
  backup/recovery, availability, and incident objectives are separately selected.
- Production Platform Integration Bundle, target posture, suspension/recovery procedure, and DNS
  publication gates are current and independently reviewed. Passing App Platform
  whole-generation rollback/restoration is deliberately deferred to M14 and is not a production
  Application Release qualification condition.

Staging evidence never qualifies production. M13 stops when any production-hardening decision
required for the claimed release posture is absent.

Production is the first deployment gate that rigidly pins the selected runtime, artifacts, Live
Provider Capability, registration, and successful qualification-record digests. Production uses
the complete `live` profile; it does not create a credential-free production variant. Missing any
required model, market, or news provider input is an activation error. Feature Entitlement and
feature-hiding behavior remain future work outside M13; the owner receives the complete implemented
feature set.

Any M13 work-branch or integration-branch revision may run only production Candidate Qualification
for its exact latest SHA, regardless of whether its pull request targets the integration branch or
`main`. After the exact Candidate-qualified cumulative revision merges, production Release
Qualification runs only from the resulting exact Finance `main` revision. Candidate evidence never
qualifies the merged revision or production release. An evidence-only branch may record the
completed main-revision result, but its own SHA is not production-qualified.

## Deliverables

- distinct production Finance Application State and immutable images;
- production `web`/`api` attachment readback and Application Handoff Request;
- complete-generation registration before DNS publication;
- owner journey, identity/authorization, isolation, provider-rights, readiness, accessibility,
  observability, and direct-origin qualification;
- production DNS/TLS creation by App Platform only after the route passes pre-publication readback;
  and
- an exact Finance suspension/recovery procedure that remains available until M14 separately
  qualifies App Platform whole-generation rollback/restoration.

## Acceptance and evidence

Record separate Candidate and Release Qualification evidence. Production release evidence must bind
the exact accepted Finance `main` revision and platform revision, production
bundle/request/target/image/capability/qualification-record digests, generation, DNS/TLS and route
readback, identity and product results, failures, warnings, skips, limitations, and the retained
suspension/recovery posture. It must also reference the successful credential-free and live
Candidate baselines for the selected runtime lineage. Anonymous or broader availability remains
prohibited unless a separate release accepts it. M13 completion opens the M14 lifecycle and audit
entry gate, but it does not claim rollback/restoration qualification or authorize cleanup or any
external mutation.
