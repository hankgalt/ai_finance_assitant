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

- M12 Accepted Source staging adoption is complete at exact Finance and platform revisions.
- One exact live-enabled production Application Release is selected, and its qualification record
  matches the source, immutable images, `live` Deployment Environment Profile, complete Live
  Provider Capability requirements, knowledge/migration, attachment, handoff, and
  Platform-contract digests. Credential-free staging evidence remains historical pre-live proof
  and is not a production profile or entry requirement.
- App Platform has accepted and qualified its production ownership/readiness authority.
- Production project, state, database, knowledge, secrets, provider rights, budget, retention,
  backup/recovery, availability, and incident objectives are separately selected.
- Production Platform Integration Bundle, target posture, rollback/restoration, and DNS publication
  gates are current and independently reviewed.

Staging evidence never qualifies production. M13 stops when any production-hardening decision
required for the claimed release posture is absent.

Any M13 work-branch or integration-branch revision may run only production Candidate Qualification
for the source and runtime identity it evaluates, regardless of whether its pull request targets
the integration branch or `main`. Before production activation, production Release Qualification
must pass for the one exact selected live-enabled Finance `main` Application Release and production
capability posture. Candidate evidence never qualifies the merged revision or production release.
An evidence-only branch may record the completed main-revision result, but its own SHA is not
production-qualified.

## Deliverables

- distinct production Finance Application State and immutable images;
- separately installed and read-back production Live Provider Capability with no credential-free
  production fallback, plus one immutable `live` Deployment Environment Profile with all required
  live model and Tavily inputs plus exactly one selected market adapter—Alpha Vantage or Massive;
- production `web`/`api` attachment readback and Application Handoff Request;
- complete-generation registration before DNS publication;
- owner journey across the complete implemented feature set, owner-only identity/authorization,
  isolation, provider-rights, readiness, accessibility, observability, and direct-origin
  qualification;
- production DNS/TLS creation by App Platform only after the route passes pre-publication readback;
  and
- complete-generation rollback or Finance suspension with exact restoration evidence.

## Acceptance and evidence

Record separate Candidate and Release Qualification evidence. Before the first production
activation, the exact selected live-enabled Finance `main` Application Release and production Live
Provider Capability must pass. Production neither selects nor automatically falls back to a
credential-free profile. Production release evidence must additionally bind the platform revision,
production Deployment Environment Profile, resolved provider selections,
bundle/request/target/image/capability digests, generation, DNS/TLS and route readback, restricted
owner-only admission, complete owner-visible feature results, identity and product results,
failures, warnings, skips, limitations, and rollback/restoration. The future market-data Feature
Entitlement, feature hiding, ordinary-user admission, and their qualification remain outside M13.
Anonymous or broader availability remains prohibited unless a separate release accepts it. M13
completion opens the M14 entry gate but does not itself authorize cleanup or any external mutation.
