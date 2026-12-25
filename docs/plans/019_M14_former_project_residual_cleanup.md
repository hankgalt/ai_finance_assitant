# M14 — Former-project residual cleanup

Sequence: `019`

[Implementation plan index](../04_implementation_plan.md) · Required predecessor:
[M12](016_M12_app_platform_staging_adoption.md) · Independent of:
[M13](017_M13_app_platform_production_activation.md) and
[M13.1](018_M13_1_app_platform_rollback_restoration_qualification.md)

Status: **In progress — active GCP removals verified. M14 is independent of M13 and M13.1 and
follows completed M12. The owner confirmed deletion of the historical OAuth client.
Provider retention follow-up remains open.**

Scope: PR-018, ADR-031, ADR-033, EVAL-21-07, and EVAL-21-08.

## Outcome

Independently of M13 and M13.1, inventory and remove confirmed Finance-owned GCP assets from the
former `finance-assistant-demo` deployment inside `comfforts-369117`. Verify removal against the
provider and preserve historical evidence. Every deletion requires a separately owner-approved
exact manifest. The project is shared.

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
- The operator has read-only access sufficient for the owner-selected phase, including each
  provider and configuration surface needed to establish the proposed targets' ownership,
  dependencies, and recovery.
- Any destructive phase has a versioned manifest, one exclusive owner per target, impact and
  billing review, recovery/retention disposition, exact commands, and explicit owner approval.

No cleanup command is authorized by this plan alone. The shared project and its project-wide
controls are outside the cleanup scope.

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
Refresh the inventory for the owner-selected cleanup scope before compiling an approvable
manifest. The December 23 scope excludes GitHub mutations, DNS and registrar work, Qdrant,
billing-account resources, and other GCP projects. External readbacks support dependency checks.

## Audit scope

- Terraform backends, keys, locks, state lineages, and protected recovery material;
- Cloud Run services and jobs, Cloud SQL, networks and private connectivity, load-balancer
  residue, addresses, and certificates;
- service accounts, IAM, Workload Identity Federation, and delivery identities, with read-only
  GitHub configuration evidence for consumer checks;
- Artifact Registry, Secret Manager metadata and versions, logs, and evidence stores.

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

## Phase 1 audit record

The owner selected the read-only audit on December 23, 2026 Pacific time. The first readback
confirmed an active, shared former project with Finance residue. Staging generation 35 has zero
former-project attachment references. The owner confirmed that no production edge is deployed.
The accepted disabled production profile specifies no provider project. Organization-level
inventory access was unavailable to the operator.

Review 3 limited cleanup to Finance-owned assets in the former GCP project. For Review 4, the
owner retired the legacy smoke check, approved discarding the 19 images and old Terraform state,
and chose to retire legacy IAP. Review 5 presents the same targets as standalone `gcloud`
commands for the owner, with Terraform state buckets last.

[Fresh read-only findings](../../backend/artifacts/release/deployment/former-project-residual-audit-2026-12-23.md)
· [GCP cleanup manifest, review 5](../../backend/artifacts/release/deployment/former-project-cleanup-manifest-2026-12-23.review.v5.json)
· [GCP cleanup preflight](../../backend/artifacts/release/deployment/former-project-gcp-cleanup-preflight-2026-12-23.md)
· [Standalone gcloud cleanup sequence](../../backend/artifacts/release/deployment/former-project-gcp-cleanup-commands-2026-12-23.v1.md)

## Phase 3 post-cleanup audit

The owner reported running the GCP commands. On December 24 Pacific time, provider readbacks
verified removal from active use of the former registry, IAP secret, delivery identities and
grants, and all three Terraform state buckets. Cloud Audit Logs corroborated the provider
deletes. The audit records the Storage soft-delete and IAM recovery windows and conflicting
asset-index entries. The owner confirmed deletion of the historical OAuth client after the
verification account encountered the Clients access blocker.

[Post-cleanup findings](../../backend/artifacts/release/deployment/former-project-residual-audit-2026-12-24.md)
