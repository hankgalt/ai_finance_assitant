# M14 — Former-project residual audit and authorized cleanup

Sequence: `018`

[Implementation plan index](../04_implementation_plan.md) · Independent of:
[M12](016_M12_app_platform_staging_adoption.md) and
[M13](017_M13_app_platform_production_activation.md)

Status: **In progress — read-only audit complete; exact cleanup manifest awaits owner approval**

Scope: PR-018; ADR-031, ADR-033; destructive-operation evidence extension to EVAL-21

## Outcome

Reconcile the owner-reported destruction of former project `comfforts-369117` and the absent
`apps.comfforts.com` DNS record without making the old project a dependency of M12 or M13. Start
read-only, classify every observed item, and delete only confirmed Finance-owned residue named by a
separately owner-approved exact manifest.

## Dependencies and entry gates

- The former project is not the selected M12 or M13 destination and no candidate or accepted
  App Platform Registration Generation references its resources.
- The read-only inventory may run before, during, or after M12 because it neither mutates the former
  project nor establishes a dependency from the new deployment to it.
- Protected historical M11 evidence and any required recovery material are inventoried.
- The operator has read-only access sufficient to compare provider state, Terraform state, GitHub
  configuration, external Qdrant references, and registrar state.
- Any destructive phase has a versioned manifest, one exclusive owner per target, impact and
  billing review, recovery/retention disposition, exact commands, and explicit owner approval.

No cleanup command is authorized by the plan alone. Whole-project deletion remains prohibited
unless the project is proven Finance-only and the owner explicitly approves that exact outcome.

## Execution phases

1. **Read-only inventory:** enumerate the project and external references, compare them with M11
   contracts and Terraform state, and classify every observed target. This phase may proceed
   independently of M12 and M13.
2. **Exact cleanup manifest:** record only confirmed Finance-owned residue, impact, billing,
   recovery/retention disposition, dependency order, and exact commands. Shared, ambiguous,
   unresolved, or already absent targets are excluded.
3. **Authorized cleanup:** execute only the exact approved manifest, stop on drift or an unexpected
   dependency, and record post-action readback. Approval of the audit or this plan is not approval
   of the manifest.

The current inventory and cleanup results belong in capability-owned deployment evidence, not in
ADR-033. The ADR records the stable ownership decision; the evidence records mutable provider
state.

The completed read-only inventory is
[`former-project-residual-audit-2026-11-30.v1.json`](../../backend/artifacts/release/deployment/former-project-residual-audit-2026-11-30.v1.json).
Its paired
[`former-project-cleanup-manifest-2026-11-30.v1.json`](../../backend/artifacts/release/deployment/former-project-cleanup-manifest-2026-11-30.v1.json)
has not been approved and authorizes no mutation. The audit confirms that the project is shared,
records the live Finance-only residue, and excludes shared resources, the Finance-titled IAP brand,
external Qdrant, and registrar control-plane changes from the proposed cleanup.

## Audit scope

- Terraform backends, keys, locks, state lineages, and protected recovery material;
- Cloud Run services/jobs, Cloud SQL, networks/service networking/PSC, load-balancer residue,
  addresses, certificates, and DNS-related configuration;
- service accounts, IAM, Workload Identity Federation, GitHub variables/environments, and delivery
  identities;
- Artifact Registry, Secret Manager metadata/versions, budgets, logs, and evidence stores;
- Qdrant collections/keys and other external resources referenced by the former deployment; and
- registrar readback confirming the former DNS state.

Classify each target as absent, retained evidence, shared/non-Finance, safe-to-delete Finance
residue, or unresolved. Shared, ambiguously owned, or unresolved targets are never deletion inputs.

## Acceptance and evidence

The read-only inventory records provider time, identity, project, target identifiers, ownership
rationale, Terraform comparison, classification, and limitations without secret values under
`backend/artifacts/release/deployment/`. Completion of that inventory is a separately reportable
M14 phase and does not claim cleanup. If cleanup is separately approved, record the exact manifest
and commands, pre/post readback, failures, warnings, skips, retained items, recovery status, and
billing result. Historical M11 evidence stays in Git regardless of live-resource disposition. M14
does not block M12 or M13 unless a discovered residue creates an explicit security, ownership,
billing, or DNS conflict.
