# M14 — App Platform rollback/restoration qualification and former-project residual cleanup

Sequence: `018`

[Implementation plan index](../04_implementation_plan.md) · Required predecessor:
[M13](017_M13_app_platform_production_activation.md)

Status: **Planned — not implemented; M13 is the required predecessor. App Platform
rollback/restoration has not been qualified. Preliminary M12 inventory and draft manifest are
supporting input only.**

Scope: PR-018; ADR-031, ADR-033, ADR-036; lifecycle-recovery and destructive-operation extensions
to EVAL-21

## Outcome

After M13 completes, first qualify App Platform whole-generation rollback and restoration as a
result distinct from the already completed staging and production Application Release
qualifications. Then reconcile the owner-reported destruction of former project
`comfforts-369117` and the absent `apps.comfforts.com` DNS record without making the old project a
runtime or rollback dependency. Refresh the preliminary inventory, classify every observed item,
and delete only confirmed Finance-owned residue named by a separately owner-approved exact
manifest.

M14 does not implement or test Feature Entitlement, change provider access by Principal, or create
a credential-free production profile. Those product behaviors are unrelated to the former-project
inventory and cleanup boundary.

## Dependencies and entry gates

- M13 production activation is complete at exact accepted Finance and platform revisions.
- The owner has selected the exact accepted App Platform source, active generation, retained
  predecessor, target environment, maintenance window, and suspension/recovery posture for the
  lifecycle exercise. Both generations must be live-enabled and independently valid; M14 does not
  restore credential-free.
- App Platform's canonical `platform-qualify` interface and accepted
  `qualification-evidence.v1` contract are available for that selected environment. The operation
  requires its documented exact confirmations and provider readback; M13 evidence is not a
  substitute.
- The former project is not the selected M12 or M13 destination and no active staging or production
  App Platform Registration Generation references its resources.
- Protected historical M11 evidence and any required recovery material are inventoried.
- The operator has read-only access sufficient to compare provider state, Terraform state, GitHub
  configuration, external Qdrant references, and registrar state.
- Any destructive phase has a versioned manifest, one exclusive owner per target, impact and
  billing review, recovery/retention disposition, exact commands, and explicit owner approval.

No cleanup command is authorized by the plan alone. Whole-project deletion remains prohibited
unless the project is proven Finance-only and the owner explicitly approves that exact outcome.

## Execution phases

1. **App Platform rollback/restoration qualification:** bind the exact accepted Platform source,
   active Registration Generation, retained live-enabled predecessor, and target environment; run
   the canonical operator command through both exact confirmations; verify the predecessor during
   rollback and the selected generation after restoration through provider readback; and preserve
   accepted `qualification-evidence.v1`. This platform lifecycle result neither reruns nor
   retroactively qualifies the Finance staging or production Application Release.
2. **Fresh read-only inventory:** after the lifecycle result passes, enumerate the project and
   external references, compare them with M11 contracts, Terraform state, and the preliminary M12
   snapshot, and classify every observed target.
3. **Exact cleanup manifest:** record only confirmed Finance-owned residue, impact, billing,
   recovery/retention disposition, dependency order, and exact commands. Shared, ambiguous,
   unresolved, or already absent targets are excluded.
4. **Authorized cleanup:** execute only the exact approved manifest, stop on drift or an unexpected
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
snapshot and known external limitations, but they are not M14 execution evidence. M14 must refresh
GCP, GitHub, Qdrant, registrar, and public-DNS state after M13 before compiling an approvable exact
manifest.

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

The lifecycle phase passes only when accepted `qualification-evidence.v1` binds the exact selected
source revision and Registration Generation digest, records provider-verified
`lifecycle-rollback=pass`, verifies restoration, and returns `verdict=qualified` without secrets.
The currently selected contract schema digest is
`sha256:d011f1442b426d3728aa8c2e674667252fe8b3aa635af9b21f53805aa8fb24dd`.
Its result is M14 lifecycle evidence, not M12 or M13 Application Release evidence.

After that result passes, the fresh read-only inventory records provider time, identity, project,
target identifiers, ownership rationale, Terraform comparison, classification, and limitations
without secret values under `backend/artifacts/release/deployment/`. Completion of that inventory
is a separately reportable M14 phase and does not claim cleanup. If cleanup is separately approved,
record the exact manifest and commands, pre/post readback, failures, warnings, skips, retained
items, recovery status, and billing result. Historical M11 evidence and the preliminary M12
snapshot stay in Git regardless of live-resource disposition.
