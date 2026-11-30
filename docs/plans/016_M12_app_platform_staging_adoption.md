# M12 — App Platform staging adoption

Sequence: `016`

[Implementation plan index](../04_implementation_plan.md) · Previous deployment track:
[M11](015_M11_iap_protected_gcp_private_multi_user_deployment.md) · Next:
[M13](017_M13_app_platform_production_activation.md)

Status: **In progress — Slice 0 authority is complete and Slice 1 credential-free implementation is
in progress; external mutations have not started. M12 exits only after Accepted Source
qualification evidence is accepted on Finance `main`.**

Scope: PR-018; QR-001–QR-015; ADR-031, ADR-032, ADR-033; EVAL-21

## Outcome

Adopt Finance Assistant at `https://apps-staging.comfforts.com/finance_assistant` as one restricted,
unlisted Registered Application with required Identity Delivery and one complete attachment set:

| Attachment | Finance-owned Cloud Run service | Mount | Forwarding |
|---|---|---|---|
| Root `web` | `finance-frontend` | `/` | `preserve` |
| Additional `api` | `finance-backend` | `/api` | `strip_application_prefix` |

Finance provisions and owns both workloads and all Application State in a new Finance-owned GCP
project. App Platform owns shared login/session/member admission, Shared Edge routing, the Shared VPC
host and project connection, registration/generation lifecycle, and Platform State. App Platform
validates and routes to the targets; it does not create, update, scale, secure, deploy, destroy, or
roll back them.

M12 ends only after the exact accepted Finance revision passes joint Accepted Source staging
qualification. It does not activate production DNS, claim production readiness, migrate former
Principal-owned data, or authorize former-project cleanup.

## Dependencies and entry decisions

Before Slice 1 begins, this authority must pass the required checks and be accepted into the
protected `feat/app-platform-migration` integration branch. Slice 0 requires no App Platform source,
plan, selection, registration, deployment, or infrastructure change. The current accepted platform
interfaces and qualification evidence are external inputs that Finance implements against.

Before Candidate Source Qualification or another external operation:

1. the exact current App Platform revision, applicable platform/fixture generation, absence of any
   predecessor Finance generation, Version 3 schema digests, platform qualification, and separate
   multi-attachment fixture qualification must be readable and pinned;
2. the owner must select the destination project ID/number, organization/folder, billing account,
   region, budget, and project-creation owner;
3. a credential-free Terraform prototype must validate the selected Cloud SQL private-connectivity
   topology; Private Service Connect is preferred but not pre-approved by file presence;
4. the owner must select the fresh Qdrant destination and approve the catalogue summary;
5. Finance and App Platform must agree on the least-data detachment evidence accepted by Finance
   destructive guards and the whole-generation rollback/restoration entry point; and
6. frontend verifying-runtime dependencies, exact platform contract digests, and minimum
   predecessor retention must be reviewed.

Missing or stale inputs block external work. They do not block credential-free contract,
identity, policy, or Terraform-prototype implementation.

The preliminary former-project inventory and draft cleanup manifest committed with this authority
are M12 supporting documents only. They record a reviewable future cleanup boundary, do not start
M14, and must be refreshed after M13 before any M14 action can be proposed or approved.

## Identity and access contract

- The App Platform route uses `restricted` admission and required Identity Delivery.
- Platform Membership is coarse route admission only. Finance retains Principal provisioning,
  owner/viewer roles, disabled status, Feature Entitlements, provider rights, and resource
  authorization.
- The Shared Edge replaces visitor-controlled identity input with a short-lived application-bound
  assertion. Both attachments independently verify it using the exact issuer, audience, time,
  algorithm, contract-version, key, and JWKS rules in ADR-032.
- The frontend is a verifying runtime; static Nginx alone is not a valid protected attachment.
- The empty store uses one single-use owner bootstrap. Unknown later subjects remain denied until
  Finance explicitly provisions them.
- The Candidate-created owner Principal is retained into Accepted Source staging while
  qualification-created product data is deleted.
- Platform logout owns Platform Session termination. Finance Session archive/delete behavior
  remains application-owned and distinct.

## Handoff and lifecycle contract

Finance consumes Platform Integration Bundle v3 and creates one Application Handoff Request v1
only from exact Terraform/provider readback of both targets. The request always contains root
`web` and the complete desired additional set containing `api`; it is never a patch. Finance does
not generate the platform-owned Application Attachment Bundle v3 or Registration Intent v3.

App Platform compiles the Version 3 family and projects it atomically into one Version 2
Registration Generation. It reads back every target and activates neither if either is missing,
stale, incorrectly owned, public, on the wrong network/audience/stage, or otherwise invalid.

Every Finance target-destruction entry point must require current detachment evidence bound to the
environment, application ID, generation, integration-bundle digest, and both resource references.
Missing, active, stale, partial, or mismatched evidence exits before Terraform initialization or
mutation. Finance never reads Platform State directly.

## Qualification layers

### Compatibility Qualification

Credential-free and non-mutating. It covers synthetic Version 3 bundles and request fixtures,
schema digests, canonical attachment ordering/completeness, fake provider readback, assertion/JWKS
verification, Principal bootstrap/authorization, browser/API/base-path contracts, Terraform
format/validation and mocked policy plans, lifecycle guards, and the platform's credential-free
handoff compiler. It does not register Finance and is not Candidate evidence.

### Finance Candidate deployment

Finance deploys one exact, committed, clean, and pushed integration-branch revision to the new
project with `environment=qualification`, an empty database, fresh knowledge collections, and both
targets passing Finance provider readback. Neither target is registered yet. App Platform may have
connected the project and supplied the validated integration bundle; runtime ownership remains
Finance-owned.

### Candidate Source Qualification

Under separately approved joint operator authority, App Platform compiles and registers the exact
Candidate request at the staging route. Any clean, pushed non-`main` branch may qualify only its
latest exact revision; work-branch evidence does not transfer to a later integration revision.
EVAL-21 exercises real Platform login/session/membership, assertion/JWKS verification, Shared VPC
and caller IAM, longest-mount routing, direct-origin denial, product journeys, failure isolation,
complete-generation rollback, and restoration. This gate may claim App Platform Candidate
compatibility only. Passing it is a prerequisite for merging that exact revision toward `main`, but
it is neither staging release qualification nor a Slice 0 prerequisite. Candidate evidence is
never release evidence.

### Accepted Source Qualification

After the Candidate-qualified cumulative integration revision merges to `main`, the merge result is
a distinct Accepted Source revision with no inherited release claim. Finance reconciles both
targets to `environment=staging`, emits a monotonic request bound to that exact `main` revision, and
repeats the complete joint gate. Staging Release Qualification and application adoption are
established only by this revision-scoped `main` result.

## Integration-branch workflow

The protected integration branch is `feat/app-platform-migration`.

1. `docs/app-platform-adoption-authority` targets the integration branch.
2. Required checks and review pass, the authority revision merges into the protected integration
   branch, and Slice 0 exits without a deployment, registration, or cloud mutation.
3. Slices 1–5 start sequentially from the latest clean integration branch and target it by pull
   request; each preceding slice merges before the next branch is created.
4. Commit and push one exact clean integration revision after the implementation slices and
   Compatibility Qualification pass.
5. Any clean pushed non-`main` revision may run Candidate Qualification for only its exact latest
   SHA. This remains true for a work branch targeting the integration branch and for the integration
   branch or another work branch targeting `main`; a pull request's base branch does not make its
   head revision a `main` revision. The cumulative pre-merge gate runs against the latest committed
   integration revision; a source change invalidates the affected Candidate evidence.
6. After that exact integration revision passes Candidate Qualification, its pull request may merge
   to `main`. The merge and main ruleset produce a distinct Accepted Source SHA; Candidate evidence
   does not qualify it for release.
7. Slice 6 invokes staging Release Qualification from that exact clean `main` revision—not from an
   evidence branch. After the run completes, an evidence-only branch based on that revision records
   the Accepted Source result. Its branch SHA is not release-qualified. A defect returns to a new
   implementation slice and invalidates the affected evidence. M12 exits only when the resulting
   evidence is accepted on `main`.

## Ordered Finance slices

### Slice 0 — authority and destination decisions

Branch: `docs/app-platform-adoption-authority`

Adopt PR-018, ADR-031 through ADR-033, M12 through M14, and EVAL-21; preserve M11 as historical
truth; establish the access, ownership, staging, production, and cleanup boundaries; and record the
remaining entry decisions above. Exit requires this authority to pass required checks and merge into
the protected integration branch. It requires no App Platform repository change, registration,
deployment, cleanup, or cloud mutation.

### Slice 1 — handoff contracts and lifecycle guards

Branch: `feat/app-platform-handoff-contracts`

Implement the integration-bundle consumer, Application Handoff Request builder, compatibility
manifest/schema digests, synthetic fixtures, ownership/adoption manifests, accepted detachment
evidence adapter, and fail-before-mutation destruction guards.

Current delivery state: **implementation in progress on the named Slice 1 branch**. The repository
now has a credential-free digest-bound consumer and complete-request builder, pinned compatibility
and ownership contracts, synthetic `web`/`api` and detachment fixtures, Finance-normalized
detachment/expectation schemas, and a guard that refuses before a substituted Terraform command.
The platform-to-Finance producer mapping for the normalized detachment evidence remains an external
Candidate-operation entry decision; the guard does not read Platform State or authorize external
destruction. Slice 1 exits only after its required checks and review pass and the branch merges into
the protected integration branch.

### Slice 2 — Platform Identity and empty-store Principal

Branch: `feat/platform-identity-bootstrap`

Implement the platform assertion adapter, shared verifier, verifying frontend runtime, schema v5
optional display metadata, single-use owner bootstrap, explicit later-Principal provisioning seam,
and the complete identity/authorization negative matrix.

### Slice 3 — new-project foundation

Branch: `feat/platform-project-foundation`

Implement project-parameterized bootstrap/state/WIF/registry/identity/budget/secret/Cloud SQL/
migration/retention modules and the selected private-connectivity topology. Reviewed plans must
contain only Finance-owned resources and no Platform State mutation.

### Slice 4 — two Finance-owned attachments

Branch: `feat/platform-application-attachments`

Build and deploy separate frontend/backend definitions with exact network, audience, caller grants,
identity verification, base-path/API behavior, migrations, policy tests, and provider readback.
Emit the request only when both targets pass. Neither target is registered at this slice's exit.

### Slice 5 — knowledge and Candidate Source Qualification

Branch: `feat/platform-adoption-qualification`

Release fresh knowledge, deploy the exact committed Candidate revision, execute joint registration
and EVAL-21, exercise failure cases and whole-generation rollback/restoration, and retain separate
secret-free Finance and platform Candidate evidence. Candidate success permits that exact revision
to proceed toward `main`; it is not staging Release Qualification.

### Slice 6 — Accepted Source staging evidence

Branch: `evidence/platform-staging-adoption`

From the exact accepted Finance `main` revision produced after Candidate qualification, reconcile
the staging labels, publish a new monotonic request, and run staging Release Qualification by
repeating EVAL-21. Only after that main-revision run completes, create the evidence branch from the
qualified revision and record exact Finance and platform revisions, bundle/request/target/image
digests, generation, results, failures, warnings, skips, and limitations. The evidence-branch SHA
is not release-qualified and cannot substitute for the recorded `main` SHA. Slice 6 cannot exit
without evidence bound to that main revision. No implementation changes are permitted.

## Acceptance and evidence

M12 is complete only when EVAL-21 passes for Accepted Source staging with:

- one complete atomically active `web`/`api` generation and successful longest-mount routing;
- independent identity verification and Finance authorization at both targets;
- a retained, reread owner Principal and denial of unknown/disabled identities;
- exact project/network/audience/IAM/readiness posture and denied direct origin;
- product parity for browser, REST, SSE, uploads, Assistant, Portfolio, Market, Goal, History,
  Inspector, accessibility, telemetry, and cleanup;
- fresh ready Finance/Tax collections and credential-free provider posture;
- whole-generation and application rollback/restoration plus active-registration destruction
  refusal; and
- revision-scoped, secret-free EVAL-21 and AP-EVAL-M9-10 evidence.

Production activation, broader users/provider rights, backup/PITR/HA/SLO hardening, and old-project
cleanup remain outside M12.
