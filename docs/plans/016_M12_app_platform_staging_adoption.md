# M12 — App Platform staging adoption

Sequence: `016`

[Implementation plan index](../04_implementation_plan.md) · Previous deployment track:
[M11](015_M11_iap_protected_gcp_private_multi_user_deployment.md) · Next:
[M13](017_M13_app_platform_production_activation.md)

Status: **In progress — Finance authority adopted; implementation and external operations have not
started. Acceptance of this authority on Finance `main` is the Slice 0 exit gate.**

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

Before Finance implementation begins, this authority must be merged to `main` and the integration
branch must be resynchronized from that accepted revision. Slice 0 requires no App Platform source,
plan, selection, registration, or infrastructure change. The current accepted platform interfaces
and qualification evidence are external inputs that Finance implements against.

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
Candidate request at the staging route. EVAL-21 exercises real Platform login/session/membership,
assertion/JWKS verification, Shared VPC and caller IAM, longest-mount routing, direct-origin denial,
product journeys, failure isolation, complete-generation rollback, and restoration. This is the
first gate that may claim App Platform Candidate compatibility. Passing it is a prerequisite for
Finance release qualification and for merging that Candidate revision to `main`; it is not a Slice
0 prerequisite.

### Accepted Source Qualification

After the qualified integration revision merges to `main`, Finance reconciles both targets to
`environment=staging`, emits a monotonic request bound to the accepted Finance revision, and repeats
the complete joint gate. Application adoption is qualified only by this revision-scoped result.

## Integration-branch workflow

The protected integration branch is `feat/app-platform-migration`.

1. `docs/app-platform-adoption-authority` targets the integration branch.
2. The authority-only integration revision targets `main` before any cloud or registration action.
3. Resynchronize the integration branch from that accepted authority.
4. Slices 1–5 start sequentially from the latest clean integration branch and target it by pull
   request; each preceding slice merges before the next branch is created.
5. Commit and push one exact clean integration revision after the implementation slices and
   Compatibility Qualification pass.
6. Candidate Source Qualification runs only against that committed revision. A tracked source
   change invalidates the affected qualification and blocks Finance release qualification.
7. Only the Candidate-qualified integration revision may target `main`; the main ruleset reruns its
   required checks and produces the accepted Finance release revision.
8. Slice 6 starts from that clean accepted `main` revision and records Accepted Source staging
   evidence without changing implementation. The exact main revision is mandatory Slice 6 evidence.
   A defect returns to a new implementation slice and invalidates the affected evidence.

## Ordered Finance slices

### Slice 0 — authority and destination decisions

Branch: `docs/app-platform-adoption-authority`

Adopt PR-018, ADR-031 through ADR-033, M12 through M14, and EVAL-21; preserve M11 as historical
truth; establish the access, ownership, staging, production, and cleanup boundaries; and record the
remaining entry decisions above. Exit requires this authority on Finance `main`. It requires no App
Platform repository or external-system change, and no cloud operation occurs.

### Slice 1 — handoff contracts and lifecycle guards

Branch: `feat/app-platform-handoff-contracts`

Implement the integration-bundle consumer, Application Handoff Request builder, compatibility
manifest/schema digests, synthetic fixtures, ownership/adoption manifests, accepted detachment
evidence adapter, and fail-before-mutation destruction guards.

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
secret-free Finance and platform Candidate evidence. Candidate success is required before Finance
release qualification or merge to `main`.

### Slice 6 — Accepted Source staging evidence

Branch: `evidence/platform-staging-adoption`

From the exact accepted Finance `main` revision produced after Candidate qualification, reconcile
the staging labels, publish a new monotonic request, repeat EVAL-21, and record exact Finance and
platform revisions, bundle/request/target/image digests, generation, results, failures, warnings,
skips, and limitations. Slice 6 cannot exit without evidence bound to that main revision. No
implementation changes are permitted.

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
