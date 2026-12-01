# M12 — App Platform staging adoption

Sequence: `016`

[Implementation plan index](../04_implementation_plan.md) · Previous deployment track:
[M11](015_M11_iap_protected_gcp_private_multi_user_deployment.md) · Next:
[M13](017_M13_app_platform_production_activation.md)

Status: **In progress — Slices 0 through 3 are complete on the protected integration branch at
revision `6aa98b2`. Slice 4 is credential-free compatibility qualified on
`feat/platform-application-attachments` and awaits integration. Its package seam, `web`/`api`
definitions, migration gate, all-or-none provider readback, and readback-derived handoff path pass.
No Terraform apply, Cloud Run attachment deployment, App Platform registration, DNS/OAuth
operation, or former-project cleanup occurred. M12 exits only after Accepted Source qualification
evidence is accepted on Finance `main`.**

Scope: PR-018; QR-001–QR-015; ADR-031, ADR-032, ADR-033, ADR-034, ADR-035; EVAL-21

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

Slice 3 explicitly authorizes the bounded `make gcp-project-bootstrap` external operation after:

1. the exact helper revision is reviewed and accepted into the protected integration branch;
2. the owner selects the destination project ID/name, organization/folder, billing account, and
   project-creation operator; and
3. the operator separately approves read-only `gcloud` identity/resource inspection,
   `make gcp-project-bootstrap-check` passes for that exact authenticated operator and selections,
   and a second prompt confirms the same resolved identity and scope before mutation.

This authorization covers only creation or repair of the Finance-owned project boundary, billing
link, and minimum bootstrap APIs. It does not authorize Terraform state, Application State,
connectivity, workload, App Platform, registration, or route mutation. The provider-assigned
project number must pass `make gcp-project-check` before any later infrastructure action.

Before Candidate Source Qualification or any external operation other than that bounded project
bootstrap:

1. the exact current App Platform revision, applicable platform/fixture generation, absence of any
   predecessor Finance generation, Version 3 schema digests, platform qualification, and separate
   multi-attachment fixture qualification must be readable and pinned;
2. the owner must confirm the provider-assigned destination project number and select the region,
   budget, and remaining foundation inputs;
3. the exact destination project and live Platform Shared VPC permissions must pass readback for
   the ADR-035 topology before an apply or Candidate deployment; Slice 3 credential-free evidence
   selects the design but does not assert those external prerequisites;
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
- After App Platform activates the candidate route, a separate `bootstrap-owner` operator step
  consumes the exact integration bundle and digest, opens a logout/login journey, and creates the
  initial owner from the independently verified assertion. Only its short-lived one-use challenge
  may enter the bootstrap route; ordinary runtime requests never bootstrap a Principal. Unknown
  later subjects remain denied until Finance explicitly provisions them.
- The Candidate-created owner Principal is retained into Accepted Source staging while
  qualification-created product data is deleted.
- Platform logout owns Platform Session termination. Finance Session archive/delete behavior
  remains application-owned and distinct.

## Handoff and lifecycle contract

Finance consumes Platform Integration Bundle v3 and creates one Application Handoff Request v1
from exact Terraform/provider readback of both targets. The request contains no owner-bootstrap
state and always contains root `web` and the complete desired additional set containing `api`; it
is never a patch. Finance does not generate the platform-owned Application Attachment Bundle v3 or
Registration Intent v3. The resulting candidate route must be active before the authenticated
owner-bootstrap ceremony can run; its exact readback gates Candidate Qualification instead of
handoff construction.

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
targets passing Finance provider readback. Finance generates the complete Application Handoff
Request without owner-bootstrap state. Neither target is registered yet. App Platform may have
connected the project and supplied the validated integration bundle; runtime ownership remains
Finance-owned.

### Candidate Source Qualification

Under separately approved joint operator authority, App Platform compiles and registers the exact
Candidate request at the staging route. Any clean, pushed non-`main` branch may qualify only its
latest exact revision; work-branch evidence does not transfer to a later integration revision.
Finance then runs `make bootstrap-owner` with the exact bundle and digest, completes the
logout/login journey, and requires atomic provenance readback before EVAL-21 can pass. EVAL-21
exercises real Platform login/session/membership, assertion/JWKS verification, Shared VPC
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

Current delivery state: **complete on the protected integration branch**. The repository has a
credential-free digest-bound consumer and complete-request builder, pinned compatibility and
ownership contracts, synthetic `web`/`api` and detachment fixtures, Finance-normalized
detachment/expectation schemas, and a guard that refuses before a substituted Terraform command.
The platform-to-Finance producer mapping for normalized detachment evidence remains an external
Candidate-operation entry decision; the guard does not read Platform State or authorize external
destruction.

### Slice 2 — Platform Identity and empty-store Principal

Branch: `feat/platform-identity-bootstrap`

Implement the platform assertion adapter, shared verifier, verifying frontend runtime, schema v6
optional display metadata and bootstrap provenance, explicit browser-authenticated single-use
owner-bootstrap operator, resolution-only ordinary runtime, explicit later-Principal provisioning
seam, and the complete identity/authorization negative matrix.

Current delivery state: **complete on the protected integration branch**.

Delivered in this slice:

- one shared Version 2 ES256 assertion verifier with exact issuer/audience, positive restricted
  membership, time/lifetime/skew, canonical JWS, bounded same-origin JWKS, 15-minute cache, and one
  unknown-key refresh rules;
- independent verification at the backend and a replacement non-root frontend ASGI runtime before
  React shell or asset service, with an unauthenticated health probe and no missed-API SPA fallback;
- Application Principal schema v6 with optional display email, immutable issuer/subject identity,
  an explicit `make bootstrap-owner` command that consumes the exact bundle and opens a
  logout/login ceremony, a short-lived one-use challenge, atomic empty-store creation, durable
  method/bundle/version provenance, resolution-only ordinary runtime requests, explicit later-
  Principal provisioning, and upgrade refusal against reopening a populated legacy store;
- current application-access v2 and pinned Verified Identity Context v2 compatibility contracts,
  App Platform logout UI, nullable browser display metadata, and updated runtime/container policy;
- negative coverage for malformed/non-canonical assertions, invalid signature, wrong
  issuer/audience/version/membership/time/lifetime, unavailable and rotating keys, missing identity,
  unknown and disabled Principals, wrong/expired challenge, concurrent operator bootstrap, replay,
  populated-store refusal, and provisioning collisions.

Verification performed on 2026-11-30:

| Command or check | Actual result |
|---|---|
| `.venv/bin/ruff format --check src tests` and `.venv/bin/ruff check src tests` from `backend/` | passed; 180 Python files formatted and no lint findings |
| `.venv/bin/mypy src` from `backend/` | passed; 120 source files checked |
| `.venv/bin/pytest --cov=ai_finance_assistant --cov-report=term-missing` from `backend/` | 543 passed, 10 skipped, 4 deselected; 87% aggregate coverage |
| PostgreSQL-marked `tests/test_managed_persistence.py` against the disposable loopback PostgreSQL 17 fixture | 9 passed, 4 deselected; includes schema 4-to-6 preservation, browser-authenticated owner bootstrap provenance, and replay refusal |
| `pnpm format:check`, `pnpm lint`, `pnpm typecheck`, `pnpm test`, and `pnpm build` | passed; 14 test files and 73 tests passed; production build succeeded |
| `pnpm test:coverage` | passed; 93.14% statements and 94% lines |
| `terraform fmt -check -recursive infrastructure/terraform` | passed |
| backend and frontend `docker build` with digest-pinned bases and frozen dependency sets | passed; backend installed the synchronized declared dependency set, frontend retained its dedicated 28-package verifier environment, and both images used non-root UID/GID 10001 |
| local container smoke: `/finance_assistant/healthz`, missing-assertion `/finance_assistant/`, and outside-mount `/` | returned 200, generic 401, and 404 respectively |

Verification recovery and warnings: the first concurrent frontend check invocation stopped before
project scripts because pnpm detected a stale local modules layout, could not fetch registry metadata
inside the sandbox, and refused an interactive purge without a TTY. A frozen-lockfile install with
non-interactive purge confirmation reported the workspace already up to date; every frontend gate
then passed serially. That repair exposed an inherited mismatch between the already-merged backend
dependency declarations and `uv.lock`; the lock was synchronized, `uv lock --check` passed, and the
backend image installed the declared versions. The frontend production build retained the existing
third-party `react-compiler-runtime` warning that its `"use no memo"` module directive may not be
preserved by the bundler. The backend image's public FastEmbed cache warm-up emitted an expected
unauthenticated Hugging Face rate-limit warning; no credential was supplied or required. Neither
warning failed a gate.

Security and privacy impact: the frontend no longer relies on an unauthenticated static origin;
both attachments fail closed independently and return generic client errors. Email is removed from
the identity/authorization key, JWKS retrieval is HTTPS-only, same-origin, redirect-free, streamed,
and size bounded, and no assertion, key, Principal subject, credential, or user data is committed in
the contracts or image configuration. The bootstrap route independently constrains a cookie-bound
challenge to its exact URL-safe alphabet and length before cookie construction, then the repository
revalidates the pending digest. Ordinary visitor traffic cannot create an owner; only the
operator-armed bootstrap route can consume the challenge. The bootstrap cannot reopen after
successful use or after upgrading a populated schema-v4 store, and Finance does not cache current
Platform Membership as application authority.

Limitations and next permitted work: this is Compatibility Qualification only. It did not select or
create a project, fetch live platform keys, deploy either target, register Finance, exercise the
Shared Edge, or establish Candidate/Accepted Source evidence. Live key rotation, visitor-header
replacement, candidate route activation followed by execution of `bootstrap-owner` and exact
provenance readback, later-login resolution of that same owner through the real restricted route,
direct-origin denial, and retained Principal readback remain Candidate and Accepted Source gates.
Slice 3 may now implement only the Finance-owned new-project foundation and its unresolved entry
decisions.

### Slice 3 — new-project foundation

Branch: `feat/platform-project-foundation`

Current delivery state: **implementation and Compatibility Qualification complete on the protected
integration branch at revision `6aa98b2`**.

Implement project-parameterized bootstrap/state/WIF/registry/identity/budget/secret/Cloud SQL/
migration/retention modules and the selected private-connectivity topology. Reviewed plans must
contain only Finance-owned resources and no Platform State mutation.

The integrated Slice 3 delivery implements the reviewed, bounded project-creation action and the
credential-free foundation prerequisites:

- `FA_GCP_PROJECT_ID` and, after provider assignment, `FA_GCP_PROJECT_NUMBER` are required operator
  inputs for every relevant script; active Terraform roots have no former-project identifier
  defaults;
- `make gcp-project-bootstrap` creates or repairs only the exact project, selected parent, billing
  link, and minimum APIs needed to hand off to Terraform, then returns Google's project number. It
  requires explicit project ID/name, billing-account ID, and exactly one organization/folder ID;
  missing process values may come from strict, Git-ignored `.env/.gcp.env`, while
  explicitly exported values—including empty values—take precedence;
  before approval it uses the active authenticated `gcloud` account to resolve and validate the
  exact selected resources without inferring any selection. Billing identifiers, display names,
  and provider state are redacted from prompts and JSON; only a constant validation marker is
  emitted. When
  Google conflates an inaccessible project ID with an unused ID, the confirmation labels existence
  unconfirmed and project creation must succeed before any billing or API mutation. A collision,
  authorization rejection, or other provider failure returns bounded operator-facing corrective
  detail rather than requiring access to local `gcloud` logs. A nested Cloud Billing project-link
  quota failure explains the quota-increase/alternate-account recovery and preserves the created
  project for idempotent `Repair` on rerun;
- `make gcp-project-bootstrap-check` runs that same configuration, identity, parent, billing, and
  readable project-posture preflight without mutation and reports whether the bootstrap would
  create, repair, or make no change. It cannot prove global ID availability or the parent-level
  create permission until the confirmed create is attempted. It requires local approval before
  reading the active `gcloud` identity or any selected provider resource;
- `make gcp-project-check` requires the operator-supplied ID and number and verifies exact active
  project, parent, billing, and minimum-service readback;
- the shared shell adapter rejects missing, malformed, inactive, or mismatched project identity and
  passes the validated values to Terraform without reading or changing the active `gcloud` project;
  and
- former M11/M14 evidence retains its historical project identifiers while active scripts,
  workflows, Terraform defaults, registry paths, state-bucket paths, and IAP sentinels no longer
  select that project.

Project bootstrap is a separate, Slice 3-authorized operator action after the exact helper revision
and selected inputs satisfy the entry gate above. It creates no Terraform state bucket, WIF
identity, registry, service account, secret, database, VPC, App Platform project connection, route,
attachment, or registration. Because Google assigns the number only after creation, an initial
bootstrap may omit `FA_GCP_PROJECT_NUMBER`; its returned number must then be recorded in
`.env/.gcp.env` or exported and pass `gcp-project-check` before any later infrastructure action.

ADR-035 selects a Finance-owned manual Cloud SQL Private Service Connect endpoint and private DNS
zone cross-project bound to the exact Shared VPC network/subnet references in a digest-validated
Platform Integration Bundle. The Cloud SQL instance has no public IPv4, requires
`ENCRYPTED_ONLY` connections, and allow-lists only the Finance project. Finance declares no VPC,
subnet, peering, private-services-access connection, service connection policy, public DNS record,
or platform resource. Direct VPC egress and the Cloud SQL Auth Proxy PSC path are explicit. The
proxy-to-database leg is encrypted and certificate-verified; `sslmode=disable` is confined to local
application-to-proxy loopback. A later apply requires the live service-project association and
least-privilege subnet/DNS-binding grants; Slice 3 does not claim those prerequisites exist.

The delivered roots and interfaces are:

- `app-platform-bootstrap/`, containing only the protected staging Terraform-state bucket;
- `environments/app-platform-staging-foundation/`, composing the Finance-owned API enablement,
  immutable registry, staging WIF, service identities and IAM, budget, secret metadata, Cloud SQL,
  PSC/private DNS, and migration/qualification/retention jobs behind isolated foundation state;
- `qualification/app-platform-foundation-plan/`, composing state plus foundation without a backend
  for refresh-disabled credential-free plan qualification;
- `contracts/deployment/app-platform-foundation.v1.json`, pinning the exact 56-resource type/count
  allow-list, selected topology, exclusions, and negative claims;
- a validated bundle-to-Terraform adapter and `make app-platform-foundation-check`, which use only
  temporary expanded variables/provider data and retain a secret-free review summary; and
- `make app-platform-infrastructure-check`, which qualifies only the current M12 roots, plan, and
  contracts; `make historical-infrastructure-check`, which preserves M11 regression coverage; and
  aggregate `make infrastructure-check`, which runs both without making M11 part of the M12 gate;
- separate current and historical steps in the required Terraform `static-validation` job; and
- CI/static tests that reject non-Finance projects, arbitrary Platform references, later-slice
  Cloud Run services, destructive actions, public or non-TLS Cloud SQL, topology drift, and
  resource drift.

Running `make gcp-project-bootstrap-check`, `make gcp-project-bootstrap`, or
`make gcp-project-check` during Slice 3 testing is permitted under its explicit prompts and bounded
authority. None is required to satisfy the Slice 3 exit; a real project, Terraform apply, and live
provider readback are intentionally not evidence for this credential-free gate.

Slice 3 exits when the Finance-owned foundation is reproducible, its reviewed credential-free plan
contains only Finance resources, and the private-connectivity topology is selected and structurally
validated. At exit, no Terraform apply is required; no Cloud Run attachment is deployed; no App
Platform registration exists; no DNS or OAuth operation occurs; and no former-project
cleanup occurs. The inherited M11 private VPC and IAP roots remain historical implementation inputs
and cannot qualify as the ADR-033/ADR-035 foundation.

Slice 3 delivery evidence recorded on 2026-12-01:

| Command or check | Actual result |
|---|---|
| `terraform fmt -check -recursive infrastructure/terraform` | passed |
| `terraform init -backend=false -input=false && terraform validate` in `app-platform-bootstrap/`, `environments/app-platform-staging-foundation/`, and `qualification/app-platform-foundation-plan/` | passed for all three roots with Terraform 1.17-compatible configuration and pinned Google provider 8.9.0 |
| `.venv/bin/python -m ai_finance_assistant.deployment.foundation_plan` from `backend/` | passed; reviewed 56 create-only Finance resources with manual PSC, required database TLS, private DNS, exact bundle references, reviewed IAM roles, protected state/registry posture, and all 12 policy assertions |
| `make backend-check` | passed; all 198 Python files formatted, no lint findings, 185 source files type-checked, and 590 tests passed with 10 skipped and 4 deselected |
| `.venv/bin/pytest -q tests/test_app_platform_foundation.py` from `backend/` | 14 passed |
| `make app-platform-infrastructure-check` | passed; the three current M12 Terraform roots validated, the 56-resource credential-free plan passed all 12 assertions, and the scoped App Platform/deployment tests passed |
| `make historical-infrastructure-check` | passed; the five retained M11 Terraform roots and their historical regression contracts validated independently of the M12 gate |
| `make infrastructure-check` | passed; aggregate maintenance target ran both scoped gates without treating historical M11 resources as current M12 qualification |
| Trivy v0.76.2 filesystem scan (`vuln,secret,misconfig`; `HIGH,CRITICAL`) | passed with the ignored developer-only `backend/.env` excluded to reproduce a clean CI checkout: zero lockfile vulnerabilities, repository secrets, and Terraform misconfigurations; no source exception or ignore rule was added |

The retained compatibility record is
`backend/artifacts/release/deployment/app-platform-foundation-plan.synthetic.v1.json`. It contains
synthetic non-secret inputs and plan-policy results only. It is not project/bootstrap readback,
cloud permission, quota, apply, live connectivity, attachment, registration, Candidate, or Accepted
Source evidence. No credential, expanded variable file, binary plan, provider state, secret payload,
billing identifier, Platform Identity assertion, or user data is retained. Live cross-project IAM,
Qdrant selection/release, exact destination values, detachment mapping, and remaining Candidate
inputs stay gated before the applicable external operation; they do not reopen the Slice 3 design.

### Slice 4 — two Finance-owned attachments

Branch: `feat/platform-application-attachments`

Current delivery state: **complete on the Slice 4 work branch and awaiting integration; branch
created from protected integration revision `6aa98b2`; credential-free compatibility qualification
passed without a Terraform apply, live attachment, registration, or App Platform mutation**.

Build and test-deploy separate frontend/backend definitions with exact network, audience, caller
grants, identity verification, base-path/API behavior, migrations, policy tests, and provider
readback. Here, **test-deploy** means deterministic local/container execution, credential-free
Terraform qualification, and an explicitly approved disposable smoke deployment when needed. A
Slice 4 deployment is non-authoritative: it is not the exact Candidate Source deployment, cannot
carry Candidate evidence, and must not be registered or retained as though it had passed Candidate
Qualification. Slice 5 first qualifies fresh Finance/Tax knowledge, then deploys and qualifies the
exact clean, committed, and pushed Candidate revision.

Slice 4 implements the Application Handoff Request path and emits a synthetic or disposable test
request only when both test targets pass exact readback. Owner bootstrap is not a request input, and
neither target is registered at this slice's exit.

Slice 4 splits the former mixed `backend/src/ai_finance_assistant/deployment/` package at the
Finance application/infrastructure seam before adding attachment execution code:

- retain App Platform bundle validation, handoff construction, and other application-owned
  integration behavior under `backend/src/ai_finance_assistant/platform_integration/`, behind a
  narrowly named Finance application interface rather than an infrastructure namespace;
- move GCP project operation, Terraform plan qualification, detachment execution, and their CLIs
  into a dedicated, independently installable and testable Finance infrastructure package under
  `infrastructure/python/`, with its own package metadata, dependency declarations, tests, and
  entry points;
- permit the infrastructure package to consume only the narrow application-integration interface;
  the application package emits a digest-bound, versioned, non-secret infrastructure-input
  document and consumes a separately versioned attachment-readback document, so the infrastructure
  package never imports the backend or duplicates Platform bundle/handoff validation; and
- complete the ADR-029 path migration atomically across imports, code defaults, Make targets,
  scripts, workflows, fixtures, manifests, checksums, tests, documentation, and release audits.

The refactor must preserve the existing project-bootstrap, credential-free plan-review, and
fail-before-destruction behavior and authority boundaries. Infrastructure tooling must be runnable
and testable without installing the FastAPI/LangGraph application dependency set; the backend must
not import infrastructure execution code. No cloud mutation, attachment deployment, registration,
DNS operation, OAuth operation, or former-project cleanup is authorized by the package move.

The infrastructure package manages only greenfield M12 Finance Application State. It must not
import former Terraform state, move historical resources, migrate Principals or application data,
reuse former project/network/OAuth/DNS identifiers, query the former project as a normal execution
dependency, or perform cleanup. Retained M11 roots may be regression-tested only; M14 remains the
sole future authority for a refreshed former-project audit and any exact approved cleanup.

#### Package-seam checkpoint — 2026-12-01

The current branch has completed the package-seam portion of Slice 4:

- application-owned Platform bundle validation, infrastructure-input projection, and handoff
  construction reside in `backend/src/ai_finance_assistant/platform_integration/`;
- GCP project operation, Terraform plan qualification, detachment enforcement, and their CLIs and
  tests reside in the independently installable `infrastructure/python/` package;
- the packages do not import one another. They exchange the closed, digest-bound
  `finance-infrastructure-integration-input.v1` JSON document; a separately versioned exact target
  readback remains the required return seam for the attachment work;
- active Make targets and Terraform CI install and test the infrastructure package independently;
  retained M11 Terraform remains a regression-only gate; and
- package-boundary tests reject backend imports and former-deployment identifiers or source paths
  in the infrastructure package.

| Check | Actual result |
|---|---|
| `make verify` | passed; backend Ruff/mypy and 539 tests with 10 documented skips and 4 deselections, frontend formatting/lint/type checks and 73 tests plus production build, and independent infrastructure formatting/lint/mypy and 56 tests; Vite retained its non-failing third-party `use no memo` directive warning |
| `make app-platform-contracts-check` | passed; 21 application handoff tests and 5 independent detachment tests |
| `make app-platform-infrastructure-check` | passed; infrastructure package format/lint/type/tests (56 passed), all current M12 Terraform roots, the 56-resource credential-free foundation plan with all 12 assertions, and scoped application contract tests |
| `make infrastructure-check` | passed; retained M11 regression roots and current M12 infrastructure gates remain independently valid |
| `git diff --check` | passed |

This checkpoint was not Slice 4 completion evidence. It created no workload, target readback,
handoff request for deployed targets, registration, Candidate route, Principal, or cloud mutation.
The two workload definitions and deterministic test-deployment/readback gates were the next work.

#### Slice 4 delivery record — 2026-12-01

The work branch now satisfies the Slice 4 credential-free exit:

- `.env/.gcp.env` remains project/bootstrap input while strict ignored `.env/.finance.env` accepts
  only non-secret diagnostic/observability runtime overrides; source/stage/attachment revisions,
  images, identities, data-service outputs, document paths, and digests are derived or generated
  records rather than ambient deployment variables;
- an operator-approved Deployment Intent freezes the exact clean pushed source, project, staging
  Candidate/Release kind, derived `qualification`/`staging` label, monotonic attachment revision,
  and credential-free runtime profile in an atomic owner-private transaction under
  `.operator-records/staging/{candidate|release}/<deployment-id>/`; separate prompts authorize
  provider inspection and record creation, while M12 rejects production intent;
- `finance-deployment-operator-records.v1` closes the secret-free intent, runtime profile,
  generated attachment resolution, validated Terraform-plan, and exact-plan apply-result records;
  private Platform/handoff documents plus `plan.tfplan`/`plan.json` remain ignored transaction
  assets, and Slice 5—not this credential-free slice—owns their live production and execution;
- `app_platform_attachments` defines exactly `finance-backend` (`api`) and `finance-frontend`
  (`web`) with digest-pinned Finance images, separate service identities, direct all-traffic Shared
  VPC egress, shared-edge-only ingress, disabled default origins, independent App Platform
  assertion configuration, bounded scaling/probes, and only the exact edge invoker grant;
- the backend service depends on a successful schema-v6 migration readback bound to the same
  project, region, stage, source revision, and backend image;
- the infrastructure package validates project identity against one exact immutable transaction
  and its digest-bound infrastructure/migration documents, policy-reviews the refresh-free
  five-resource plan, and normalizes read-only Cloud Run/IAM provider data only when both exact
  targets pass;
- `finance-migration-readback.v1` and `finance-attachment-readback.v1` are closed Finance contracts.
  The application package constructs its complete handoff request from the normalized pair plus
  application-level intent, so an operator cannot restate or partially patch target posture; and
- CI and Make gates validate both new Terraform roots, plan policy, package independence, runtime
  identity behavior at both targets, base-path behavior, complete-set failures, handoff generation,
  and retained M11 regression scope.

| Check | Actual result |
|---|---|
| `make app-platform-attachments-check` | passed; both Terraform roots validated, 21 focused infrastructure tests passed, the five-resource attachment plan passed all 12 assertions, and 63 handoff/runtime/identity tests passed |
| `make app-platform-infrastructure-check` | passed; independent infrastructure format/lint/type gates and 73 tests passed, all five current M12 roots validated, both credential-free plans passed, and 83 scoped backend tests passed |
| `make container-build` | passed; rebuilt the non-root backend image and the independently verifying frontend image locally from their pinned base images; Vite retained its non-failing third-party `use no memo` warning |
| `make verify` | passed after narrowing one historical M11 invoker-count assertion to recognize the separate M12 attachment module; backend Ruff/mypy and 539 tests passed with 10 documented skips and 4 deselections, frontend formatting/lint/type checks and 73 tests plus production build passed, and infrastructure Ruff/mypy plus 73 tests passed; Vite retained its non-failing third-party `use no memo` warning |
| `make infrastructure-check` | passed; 39 historical M11 regression tests and all current M12 gates passed independently |
| `git diff --check` | passed |

Security/privacy impact: neither environment file accepts secret payloads; `.finance.env` also
rejects provider modes, credentials, deployment selectors, generated outputs, and document
bindings. Private transaction directories and documents are owner-only and ignored; provider reads
are bounded, and public invokers/origins fail policy/readback. Limitations: all target/provider
documents are synthetic, no live intent transaction was created, no saved plan was retained or
applied, no image was deployed, no live Shared VPC connectivity was observed, and no App Platform
registration, route, owner bootstrap, Candidate evidence, release evidence, DNS/OAuth action, or
former-project cleanup occurred. Slice 5 must produce the build/foundation/knowledge/migration
records and implement the separately approved exact-plan apply path before Candidate deployment.

Slice 4 has exited on its work branch: the package seam and both workload definitions are
independently testable, both synthetic attachments pass deterministic policy/runtime/readback
checks, and the complete request is generated only from two passing readbacks. No App Platform
registration, active candidate route, owner bootstrap, Candidate Qualification, staging Release
Qualification, production operation, or former-project cleanup occurred. After this branch merges
to the protected integration branch, Slice 5 is the next permitted implementation slice.

### Slice 5 — knowledge and Candidate Source Qualification

Branch: `feat/platform-adoption-qualification`

Release fresh knowledge, deploy the exact committed Candidate revision, execute joint registration,
run the browser-authenticated owner-bootstrap ceremony against the active candidate route, require
its exact provenance readback, and execute EVAL-21. Exercise failure cases and whole-generation
rollback/restoration, and retain separate secret-free Finance and platform Candidate evidence.
Candidate success permits that exact revision to proceed toward `main`; it is not staging Release
Qualification.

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
- a retained, reread owner Principal with exact login/bootstrap provenance and denial of
  unknown/disabled identities;
- exact project/network/audience/IAM/readiness posture and denied direct origin;
- product parity for browser, REST, SSE, uploads, Assistant, Portfolio, Market, Goal, History,
  Inspector, accessibility, telemetry, and cleanup;
- fresh ready Finance/Tax collections and credential-free provider posture;
- whole-generation and application rollback/restoration plus active-registration destruction
  refusal; and
- revision-scoped, secret-free EVAL-21 and AP-EVAL-M9-10 evidence.

Production activation, broader users/provider rights, backup/PITR/HA/SLO hardening, and old-project
cleanup remain outside M12.
