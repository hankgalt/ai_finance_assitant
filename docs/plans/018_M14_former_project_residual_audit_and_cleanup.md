# M14 — Former-project residual audit and authorized cleanup

Sequence: `018`

[Implementation plan index](../04_implementation_plan.md) · Required predecessor:
[M12](016_M12_app_platform_staging_adoption.md)

Status: **Planned — not implemented**

Scope: PR-018; ADR-031, ADR-033; destructive-operation evidence extension to EVAL-21

## Outcome

Reconcile the owner-reported destruction of former project `comfforts-369117` and the absent
`apps.comfforts.com` DNS record without making the old project a dependency of M12 or M13. Start
read-only, classify every observed item, and delete only confirmed Finance-owned residue named by a
separately owner-approved exact manifest.

## Dependencies and entry gates

- M12 is complete and the current Finance targets have a proven detach/destruction boundary.
- Protected historical M11 evidence and any required recovery material are inventoried.
- The operator has read-only access sufficient to compare provider state, Terraform state, GitHub
  configuration, external Qdrant references, and registrar state.
- Any destructive phase has a versioned manifest, one exclusive owner per target, impact and
  billing review, recovery/retention disposition, exact commands, and explicit owner approval.

No cleanup command is authorized by the plan alone. Whole-project deletion remains prohibited
unless the project is proven Finance-only and the owner explicitly approves that exact outcome.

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
rationale, Terraform comparison, classification, and limitations without secret values. If cleanup
is separately approved, record the exact manifest and commands, pre/post readback, failures,
warnings, skips, retained items, recovery status, and billing result. Historical M11 evidence stays
in Git regardless of live-resource disposition. M14 does not block M13 unless a discovered residue
creates an explicit security, ownership, billing, or DNS conflict.
