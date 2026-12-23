# M14 — Former-project residual cleanup

Sequence: `019`

[Implementation plan index](../04_implementation_plan.md) · Required predecessor:
[M12](016_M12_app_platform_staging_adoption.md) · Independent of:
[M13](017_M13_app_platform_production_activation.md) and
[M13.1](018_M13_1_app_platform_rollback_restoration_qualification.md)

Status: **Planned — not implemented; dependency-ready after completed M12 and independent of M13
and M13.1. Preliminary M12 inventory and draft manifest are supporting input only.**

Scope: PR-018; ADR-031, ADR-033; destructive-operation extension to EVAL-21

## Outcome

Independently of M13 and M13.1, reconcile the owner-reported destruction of former project
`comfforts-369117` and the absent `apps.comfforts.com` DNS record without making the old project a
runtime or rollback dependency. Refresh the preliminary inventory, classify every observed item,
and delete only confirmed Finance-owned residue named by a separately owner-approved exact
manifest.

M14 does not qualify App Platform rollback/restoration, implement or test Feature Entitlement,
change provider access by Principal, or create a credential-free production profile. M13 and
M13.1 are not entry gates and authorize no audit finding, cleanup manifest, or mutation.

## Dependencies and entry gates

- M12 staging adoption is complete. M13 production activation and M13.1 App Platform
  whole-generation rollback/restoration qualification may be incomplete, in progress, or complete
  without changing M14 eligibility.
- The former project is not the selected M12 or M13 destination and no active staging or production
  App Platform Registration Generation references its resources.
- Protected historical M11 evidence and any required recovery material are inventoried.
- The operator has read-only access sufficient to compare provider state, Terraform state, GitHub
  configuration, external Qdrant references, registrar state, and public DNS.
- Any destructive phase has a versioned manifest, one exclusive owner per target, impact and
  billing review, recovery/retention disposition, exact commands, and explicit owner approval.

No cleanup command is authorized by this plan alone. Whole-project deletion remains prohibited
unless the project is proven Finance-only and the owner explicitly approves that exact outcome.

## Execution phases

1. **Fresh read-only inventory:** enumerate the former project and external references, compare
   them with M11 contracts, Terraform state, and the preliminary M12 snapshot, and classify every
   observed target.
2. **Exact cleanup manifest:** record only confirmed Finance-owned residue, impact, billing,
   recovery/retention disposition, dependency order, and exact commands. Shared, ambiguous,
   unresolved, or already absent targets are excluded.
3. **Authorized cleanup:** execute only the exact approved manifest, stop on drift or an unexpected
   dependency, and record post-action readback. Approval of the audit or this plan is not approval
   of the manifest.

The current inventory and cleanup results belong in capability-owned deployment evidence, not in
ADR-033. The ADR records the stable ownership decision; the evidence records mutable provider
state.

The preliminary M12 supporting inventory is
[`former-project-residual-audit-2026-11-30.v1.json`](../../backend/artifacts/release/deployment/former-project-residual-audit-2026-11-30.v1.json).
Its paired
[`former-project-cleanup-manifest-2026-11-30.v1.json`](../../backend/artifacts/release/deployment/former-project-cleanup-manifest-2026-11-30.v1.json)
is a draft, has not been approved, and authorizes no mutation. These files record the reviewed GCP
snapshot and known external limitations, but they are not M14 execution evidence. The dated draft's
M13-completion guardrail reflects the superseded combined sequencing and is not current authority.
M14 must refresh GCP, GitHub, Qdrant, registrar, and public-DNS state when M14 execution begins
before compiling an approvable exact manifest.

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

The fresh read-only inventory records provider time, identity, project, target identifiers,
ownership rationale, Terraform comparison, classification, and limitations without secret values
under `backend/artifacts/release/deployment/`. Completion of that inventory is a separately
reportable M14 phase and does not claim cleanup.

If cleanup is separately approved, record the exact manifest and commands, pre/post readback,
failures, warnings, skips, retained items, recovery status, and billing result. Historical M11
evidence and the preliminary M12 snapshot stay in Git regardless of live-resource disposition.
