# M12 — App Platform staging adoption

Sequence: `016`

[Implementation plan index](../04_implementation_plan.md) · Previous deployment track:
[M11](015_M11_iap_protected_gcp_private_multi_user_deployment.md) · Next:
[M13](017_M13_app_platform_production_activation.md)

Status: **In progress — Slices 0 through 3 are complete on the protected integration branch at
revision `6aa98b2`. Slice 4 is current. Candidate r28
(`20261205T013614Z-d21b3470e60a-r28`, source `d21b347`) completed Finance deployment and App
Platform registration, but its failed owner-bootstrap attempt left the Data API enabled. Candidate
r29 (`20261205T023810Z-ae1c9447385f-r29`, source `ae1c944`) applied bootstrap, delivery,
foundation, and knowledge stages, then its database-privilege stage unnecessarily refused to reuse
that residual capability. Candidate r30 (`20261205T032039Z-fbf1c9fadbee-r30`, source `fbf1c9f`)
reached attachment apply after correcting that transaction, but backend revision
`finance-backend-00008-997` failed before Uvicorn startup because Cloud Run's string protocol
marker could not satisfy integer `Literal[2]`. No Principal exists. Registration verification
remains a read-only Candidate-qualification check over durable App Platform state, independent
from the one-time Finance owner lifecycle. Slice 4 exits only when one exact pushed
non-`main` revision is available to the owner at
`https://apps-staging.comfforts.com/finance_assistant` through a credential-free live staging
Candidate deployment.**

Scope: PR-018; QR-001–QR-015; ADR-024, ADR-025, ADR-031, ADR-032, ADR-033, ADR-034,
ADR-035; EVAL-21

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

M12 is owner-only. It qualifies two mutually exclusive runtime profiles sequentially at the same
staging route: deterministic `credential_free` and separately activated owner-only `live`
providers. It does not attempt principal-aware mixed-mode serving. Slice 4 qualifies the
credential-free Candidate, Slice 5 qualifies live providers on the same exact Candidate revision,
and Slice 6 repeats both qualifications sequentially for the distinct exact accepted `main`
revision. M12 ends only after both Accepted Source staging records are accepted. It does not admit
additional Finance Principals, activate production DNS, claim production readiness, migrate former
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

Slice 4 additionally authorizes Finance-owned repair of the prerequisites that must exist before
App Platform can connect that project: enabling the Resource Manager, Compute, IAM, Cloud Run, and
Service Usage APIs; materializing the exact project-number-derived Google-managed Cloud Run service
identity when absent; and additively ensuring its normal `roles/run.serviceAgent` binding in the
Finance project. `make enable-platform-connect` must obtain separate read-only inspection and
missing-asset installation approvals and close with exact readback. It cannot create Terraform
state, a workload, Shared VPC association, platform host/subnet grants, route, or registration.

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

Before Slice 5 live-provider activation, the owner must additionally select the exact OpenAI model,
market provider, and news provider accounts; re-confirm current terms, display/retention rights,
request and cost limits, and outbound-data minimization; and place positive numeric secret versions
in Finance-owned Secret Manager through a separately approved activation path. Historical M11
provider evidence is design input only and does not qualify the new project, App Platform route,
Candidate revision, secrets, or current account rights. Slice 5 may start only after the exact Slice
4 Candidate evidence is readable and current.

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
- After App Platform activates the candidate route, Finance may run the read-only
  `make app-platform-registration-verify` Candidate-qualification check against durable artifacts
  that remain in the App Platform repository. The check writes no Finance record and is not an
  owner-bootstrap prerequisite. `make bootstrap-owner` independently obtains a temporary operator
  database capability, validates and arms the existing singleton state, opens the logout/login
  journey, creates the initial owner from the independently verified assertion, and removes the
  temporary capability. It has no deployment-record or App Platform repository input.
  Only its short-lived one-use challenge may enter the bootstrap route; ordinary runtime requests
  never bootstrap a Principal. Unknown later subjects remain denied until Finance explicitly
  provisions them.
- The Candidate-created owner Principal is retained into Accepted Source staging while
  qualification-created product data is deleted.
- M12 provisions and qualifies no additional Finance Principal. An ordinary Google account gains
  no Finance access merely by authenticating or becoming a Platform Member; explicit member-to-
  Principal provisioning and multi-Principal qualification remain later work.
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

The Platform bundle's source authority and qualification status are App Platform facts, distinct
from the Finance source classification selected by the Deployment Intent. A Candidate transaction
may consume `platform_source_authority=candidate` with `qualification_status=unqualified` (or
stronger posture) and retains those exact values without implying release authority. A Release
transaction requires `accepted` and `qualified`. `app-platform-bundle-import` derives this policy
from the immutable transaction rather than accepting a second operator assertion, and both the
application validator and infrastructure persistence seam enforce it.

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

### Credential-free Candidate Source Qualification

Under separately approved joint operator authority, App Platform compiles and registers the exact
Candidate request at the staging route. Any clean, pushed non-`main` branch may qualify only its
latest exact revision; work-branch evidence does not transfer to a later integration revision.
The App Platform operator retains its produced handoff, registration, generation, and provider
artifacts in App Platform state. Finance runs `make app-platform-registration-verify` as a
read-only Candidate-qualification step and separately runs
`make bootstrap-owner` to complete the standalone logout/login journey against deployed Finance
state. Neither operation creates or copies Platform-owned artifacts,
and owner bootstrap does not depend on the registration-verification result. Both must succeed
before the credential-free layer of EVAL-21 can pass. The exact route
`https://apps-staging.comfforts.com/finance_assistant` must be owner-accessible with both mounts,
real Platform login/session/membership, assertion/JWKS verification, Shared VPC and caller IAM,
longest-mount routing, direct-origin denial, product journeys, failure isolation, complete-
generation rollback, and restoration. Model and data-provider modes remain `credential_free` and
no live provider secret is present. This is the Slice 4 exit gate.

The explicit operator handoff is:

```sh
make app-platform-registration-verify \
  DEPLOYMENT_ID=<candidate-deployment-id> \
  APPS_PLATFORM_REPOSITORY=<absolute-app-platform-checkout>
make bootstrap-owner
```

The first command performs no provider, network, registration, generation, copy, or Finance-record
operation. It verifies the exact Finance request, current handoff family, attachment bundle,
registration intent, registration record, compiled generation, provider readback, and stable active
generation directly from durable App Platform-owned state. The two commands are independent after
the candidate route is active; the displayed ordering is convenient, not a bootstrap dependency.

### Live-provider Candidate Source Qualification

Slice 5 uses the same exact Candidate source revision and route. A separate immutable activation
record selects the reviewed model, market, and news provider profile and positive Secret Manager
versions; it never edits the credential-free Deployment Intent or places a credential in an
environment file, Terraform plan/state, handoff, evidence, or operator output. Finance reconciles
both services as one complete attachment successor, App Platform validates and atomically
registers the complete set when required by the changed service posture, and the owner repeats the
provider-specific readiness and critical product journeys. Evidence records measured model usage,
market provenance, news attribution, rights/budget/readiness results, and direct-origin denial
without prompts, provider payloads, application values, or secrets. The gate must also prove an
explicit restoration to the credential-free profile. Slice 5 exit permits that exact Candidate
revision to proceed toward `main`; it is not staging Release Qualification.

### Accepted Source Qualification

After the Candidate revision has passed both sequential qualifications and merges to `main`, the
merge result is a distinct Accepted Source revision with no inherited release claim. Finance
reconciles both targets to `environment=staging`, emits a monotonic request bound to that exact
`main` revision, and first repeats the complete credential-free joint gate. It then separately
activates and qualifies the owner-only live-provider profile and proves the reviewed profile
transition/rollback. The two least-data records bind the same exact `main` SHA but remain separate;
neither substitutes for the other. Staging Release Qualification and application adoption are
established only when both revision-scoped results pass.

## Integration-branch workflow

The protected integration branch is `feat/app-platform-migration`.

1. `docs/app-platform-adoption-authority` targets the integration branch.
2. Required checks and review pass, the authority revision merges into the protected integration
   branch, and Slice 0 exits without a deployment, registration, or cloud mutation.
3. Slices 1–5 start sequentially from the latest clean integration branch and target it by pull
   request; each preceding slice merges before the next branch is created.
4. Slice 4 freezes one exact clean, committed, pushed non-`main` revision after Compatibility
   Qualification and runs the credential-free Candidate deployment and joint route gate. Any later
   tracked change invalidates that evidence and requires a new Candidate transaction, and a pull
   request's base branch does not make its head revision Accepted Source or release-qualified.
5. Slice 5 activates and qualifies live providers against that same exact Candidate SHA, then
   proves restoration to credential-free. If Slice 5 discovers a required source change, return to
   Slice 4 and repeat both Candidate layers for the successor SHA.
6. Only after the exact revision passes both Candidate layers may its pull request merge to `main`.
   The merge and main ruleset produce a distinct Accepted Source SHA; neither Candidate record
   qualifies it for release. Candidate evidence is never release evidence.
7. Slice 6 runs first credential-free and then owner-only live-provider staging Release
   Qualification from that exact clean `main` revision—not from an evidence branch. After both runs
   complete, an evidence-only branch based on that revision records the Accepted Source results.
   Its branch SHA is not release-qualified. A defect returns to a new implementation slice and
   invalidates the affected evidence. M12 exits only when both records are accepted on `main`.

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
  an explicit owner-bootstrap application seam, a short-lived one-use challenge, atomic
  empty-store creation, durable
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
replacement, candidate route activation followed by the M12 Slice 4 standalone
`bootstrap-owner` operation and exact provenance readback, later-login resolution of that same
owner through the real restricted route,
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
- `contracts/deployment/app-platform-foundation.v1.json`, which pinned the 56-resource Slice 3
  baseline and now pins the current Slice 4 foundation without a durable owner-bootstrap
  job/identity/secret posture, while retaining the selected topology, exclusions, and negative
  claims;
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

### Slice 4 — credential-free live staging Candidate

Branch: `feat/platform-application-attachments`

Current delivery state: **in progress on the Slice 4 work branch. Candidate r28
(`20261205T013614Z-d21b3470e60a-r28`) reached successful Finance deployment and App Platform
registration, but its owner-bootstrap failure left the Data API enabled. Candidate r29
(`20261205T023810Z-ae1c9447385f-r29`) reached database privileges after bootstrap, delivery,
foundation, and knowledge, then refused that reusable Data API posture before creating its
operation record. Candidate r30 (`20261205T032039Z-fbf1c9fadbee-r30`) corrected that path and
reached attachment apply, where the backend failed startup validation because its protocol marker
modeled Cloud Run's string environment value as integer `Literal[2]`. No owner exists. A successor
must load the exact string marker, pass attachment startup/readback, register protocol v2, and
complete Candidate qualification. ADR-034 keeps owner creation a standalone one-time application
operation with no deployment amendment.**

Build, deploy, register, and qualify separate frontend/backend definitions with exact network,
audience, caller grants, identity verification, base-path/API behavior, migrations, policy tests,
and provider readback. The operated source must be one exact clean, committed, pushed non-`main`
revision. Its fresh Finance/Tax knowledge, empty Application State, exact saved plans, applies,
target readback, handoff, complete App Platform registration, owner bootstrap, route journeys,
failure isolation, rollback, restoration, and least-data evidence are Slice 4 deliverables—not a
later slice.

The live operation uses four independently reviewed state layers in this order:

1. `bootstrap` creates the protected Finance Terraform-state bucket and migrates its own local
   bootstrap state to the remote `bootstrap` prefix;
2. `delivery` enables the reviewed project APIs and creates the immutable `finance-containers`
   registry plus keyless delivery identity before image publication;
3. `foundation` consumes only provenance-verified digest-preserving image mirrors and creates the
   Finance identities, budget, secret metadata, Cloud SQL/PSC/DNS state, and operator jobs; and
4. `attachments` consumes successful knowledge and migration records and creates the complete
   `web`/`api` service pair.

Each layer has a private record-derived variable file, rendered and binary plan, plan-policy
record, exact saved-plan apply with no replan, bounded output document, and digest-bound output
record under the same immutable transaction.
`make app-platform-source-images-create DEPLOYMENT_ID=<id>` derives the clean pushed branch and
revision from Git, requires both to equal the immutable Deployment Intent, and then reuses, resumes,
or explicitly offers to dispatch the existing GitHub image workflow. A new dispatch requires
operator approval; the Make task waits for and validates the exact successful run. That workflow
builds, scans, attests, and publishes the backend/frontend revision tags to GHCR. The normal
`main` push remains the Release trigger. The workflow also runs its non-publishing `build-scan` job
for pull requests targeting either protected `main` or `feat/app-platform-migration`; the shared
active branch ruleset requires that check so an integration PR cannot merge without exercising
both container builds and their High/Critical scans. After `delivery` creates the destination registry,
`make app-platform-images-publish DEPLOYMENT_ID=<id>` authenticates from the active GitHub CLI
session, verifies both attestations against the intent's exact source revision and branch, and
copies both manifests plus the pinned Cloud SQL proxy into the Finance Artifact Registry without
digest change. It owns Docker credential-helper readiness: no manual `gcloud auth configure-docker`
prerequisite exists. When a missing target requires a copy, Finance checks the active Docker
configuration, reuses an exact regional `gcloud` helper, or separately asks before configuring and
read-verifying it. An exact rerun requires separate revalidation approval, rereads both source
attestations and all three target tags, and returns `unchanged` without copying, changing Docker
configuration, or rewriting the immutable record only when the intent, stored record, and current
provider state still agree. A missing or conflicting target fails closed and is not silently
repaired. `make source-images-create` exposes the same workflow operation without a Deployment
Intent for development, while `make container-build` remains the local-only build.

Slice 4 emits the Application Handoff Request only when both live Candidate targets pass exact
readback. `make app-platform-handoff-create DEPLOYMENT_ID=<id>` resolves every input from that
immutable transaction, compiles and digest-checks the expected complete request, and requires
explicit `y/N` approval before first creation. An exact rerun returns `unchanged` without prompting
or rewriting; conflicting existing content fails closed. The end-to-end Candidate wizard invokes
this same Make target rather than maintaining a second compile path. Owner bootstrap is not a
request input. App Platform compiles and registers the complete family; the activated route then
permits the explicit browser-authenticated bootstrap and credential-free Candidate gate. Slice 4
cannot exit while either target is unregistered or the owner cannot use
`https://apps-staging.comfforts.com/finance_assistant`.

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

#### Slice 4 implementation checkpoint — 2026-12-01

Commit `46b736a` satisfies the deterministic implementation checkpoint, not the revised live
Candidate exit:

- `.env/.gcp.env` remains project/bootstrap input and also carries the global non-secret
  `FA_DEBUG` operator preference, which top-level Make injects only into supported infrastructure
  operator recipes without shell evaluation or test-environment leakage; strict ignored
  `.env/.finance.env` accepts only non-secret diagnostic/observability runtime overrides;
  source/stage/attachment revisions,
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
  assets; the remaining Slice 4 work must produce and execute them through separately confirmed
  exact-plan operations;
- `app_platform_attachments` defines exactly `finance-backend` (`api`) and `finance-frontend`
  (`web`) with digest-pinned Finance images, separate service identities, direct all-traffic Shared
  VPC egress, internal-only ingress, disabled default origins, service-level identity-audience
  annotations, independent App Platform assertion configuration, bounded scaling/probes, and, at
  that checkpoint, only the exact edge invoker grant; the current compatibility follow-up below
  adds the platform-required viewer grant and readback fields before any live deployment;
- the backend service depends on a successful schema-v6 migration readback bound to the same
  project, region, stage, source revision, and backend image;
- the infrastructure package validates project identity against one exact immutable transaction
  and its digest-bound infrastructure/migration documents, policy-reviews the refresh-free
  seven-resource plan, and normalizes read-only Cloud Run/IAM provider data only when both exact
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
former-project cleanup occurred. The remaining Slice 4 work must produce the
build/foundation/knowledge/migration records, implement and run the separately approved exact-plan
apply path, activate the complete Candidate registration, bootstrap the owner, and retain the
credential-free Candidate result.

#### Current remaining Slice 4 delivery work

The current continuation extends that checkpoint without claiming a live Candidate result:

- `finance-deployment-operator-records.v1` now also closes application-validated Platform
  projections, provenance-verified image publications, four-layer plan/apply kinds, and bounded
  Terraform output bindings;
- `.env/.gcp.env` gains the non-secret bounded monthly-budget selection needed by the Finance
  budget resource and the global non-secret `FA_DEBUG` operator preference; generated images,
  identities, outputs, paths, and digests remain records rather than environment variables;
- the state bucket, API/registry/delivery identity, application foundation, and attachments use
  separate `bootstrap`, `delivery`, `foundation`, and `attachments` state prefixes so the registry
  exists before any image must be published;
- the intent-bound source-image Make task derives its selected ref and revision from clean pushed
  Git state, rejects disagreement with the Deployment Intent, and reuses or waits for an exact run
  before seeking approval for a new workflow dispatch; the existing workflow retains the same
  High/Critical scan and provenance attestations as `main` publication;
- application code exposes pure Platform bundle projection and complete handoff compilation CLIs,
  while infrastructure code persists only the already validated narrow projection; and
- infrastructure code derives private layer variables, verifies exact source attestations, copies
  backend/frontend/proxy manifests without digest change, policy-reviews exact saved plans, applies
  without replanning, migrates bootstrap state to its remote prefix, and binds explicit
  non-sensitive output documents; and
- `make app-platform-layer-deploy DEPLOYMENT_ID=<id> TERRAFORM_LAYER=<layer>` gives bootstrap,
  delivery, foundation, and attachments one shared resumable interface. It validates immutable
  attributes and digests before skipping exact completed input/plan/apply/output stages, refuses
  partial evidence, preserves separate plan and exact-plan-apply approvals, requires bootstrap
  before delivery, and requires both delivery output and the exact image-publication record before
  foundation. The attachments layer additionally requires completed foundation and the exact
  complete-set attachment resolution. The shared Finance preparation flow uses this same interface
  four times rather than privately sequencing the primitives. All individual layer tasks and
  specialized attachment-input tasks use that same idempotent implementation: exact evidence
  returns `unchanged`, only an absent stage is created, and partial or mismatched evidence fails
  closed;
- `make deploy-prepare-finance DEPLOYMENT_ID=<id>` is the single interactive, resumable Finance
  asset-deployment surface after intent, Platform bundle import, and exact source-image creation.
  It orders bootstrap, delivery, Artifact Registry authentication/image publication, foundation,
  knowledge release, temporary database privilege initialization/cleanup, schema migration,
  attachment resolution, complete-set attachment apply, and all-or-none target readback. It stops
  at Platform handoff readiness: it does not create the handoff, contact App Platform registration,
  bootstrap the owner, or claim Candidate qualification. Exact resolution and target-readback
  records are revalidated and return `unchanged`; drift is never overwritten. Every existing
  individual layer, image, knowledge, privilege, migration, resolution, attachment, readback, and
  handoff Make task remains independently available;
- bootstrap planning now records either first-project `local_create` or managed-state
  `remote_reuse` after exact bucket/object/state inspection. First creation checkpoints the applied
  saved-plan/local-state lineage and serial before GCS migration, validates the provider's expected
  serial advance, and can resume that narrow interruption without applying twice. Successor
  transactions plan directly against the exact existing `bootstrap` prefix, while a bucket-only or
  foreign/malformed state posture is rejected;
- delivery, foundation, and attachments plan against their remote state and accept only creates,
  no-ops, and resource-specific safe in-place updates. The only delete exception is the exact
  eight-resource retirement of r24's superseded durable owner-bootstrap infrastructure: it cannot
  accompany creates, and planning and exact-plan apply require separate approvals. Apply first
  proves that the legacy database role owns no object or cross-database dependency, removes its
  obsolete grants/settings through temporary cleanup-verified Data API access, then verifies state
  absence after Terraform. Because provider apply is not atomic, an exact identity-validated
  surviving subset is accepted only for recovery after a partial apply. An unrelated or repeated
  retirement, every replacement, unsafe update, and resource-family drift fail policy review.
  Terraform failures include bounded redacted
  provider detail, and opt-in global `FA_DEBUG=1` adds redacted command/root/timing context without
  process environments or Terraform stdout; and
- current App Platform runbook compatibility requires both exact edge-caller viewer/invoker grants,
  `application_id`/`state_owner` labels, and the assertion audience in both the platform annotation
  and platform environment variable on each target, plus an enabled provider-derived HTTPS
  `run.app` target URI; Finance plan policy and all-or-none readback enforce that posture before
  handoff, while internal ingress and exact Invoker IAM continue to deny ordinary direct access;
- the Finance project lifecycle now includes Compute, IAM, and Cloud Run in its prerequisite set;
  `enable-platform-connect` separately confirms and repairs missing APIs, materializes the exact
  Cloud Run service identity through Service Usage, additively ensures its exact unconditional
  application-project role, and closes with project-policy readback before App Platform
  connection. It does not directly inspect the Google-managed agent through the customer-project
  IAM service-account API. Later live transaction commands consume the same strict validation
  while credential-free compatibility gates remain provider-independent;
- `make app-platform-candidate` now owns one repeatable six-stage Finance-only handoff-preparation
  transaction: exact-source/project preflight, immutable Deployment Intent creation, prerequisite
  Platform Integration Bundle import, intent-bound exact-revision source-image creation, one
  delegation to the shared Finance preparation surface, and Application Handoff Request creation.
  `INTEGRATION_BUNDLE` and its independently supplied `INTEGRATION_BUNDLE_DIGEST` are required
  inputs from a completed Platform-owned bundle-generation step. The wizard validates and copies
  that prerequisite into the Finance transaction, but never runs a task in the App Platform
  repository, changes to a Platform operator identity, compiles Platform attachment/registration
  documents, registers the application, verifies registration, bootstraps the owner, or qualifies
  the product. It stops at the handoff boundary with the exact deployment and document paths;
- bundle import no longer exposes the deterministic Finance infrastructure-projection path as an
  operator input; the operator wrapper creates that least-data document privately, passes it only
  across the application/infrastructure package seam, persists its canonical transaction copy, and
  removes the temporary artifact. It resolves qualification kind from the immutable Deployment
  Intent, accepts candidate/unqualified Platform posture only for Candidate work, requires
  accepted/qualified posture for Release work, and binds the exact observed posture into the
  projection and Platform-integration record;
- the knowledge stage derives a stable digest from the qualified collection contract, manifests,
  qrels, baseline evaluation result, and qualification policy independently from application
  revision and evaluation rerun time. `make finance-knowledge-release DEPLOYMENT_ID=<id>` first
  offers a same-project directly published qualified match, then uses the exact enabled runtime-key
  version to read-verify target version, current and rollback collections, and active aliases. An
  approved match creates an explicit current-transaction binding to the source evidence digest and
  skips collection generation, transfer, mutation, and release-key access. Missing, declined,
  drifted, partially cleaned, or differently digested matches use the existing full resumable flow.
  For that full flow, the operator creates each key in Qdrant and enters its payload directly into
  the separate GCP Secret Manager resource. The wizard displays and requires approval for the names
  `finance-staging-qdrant-runtime-api-key` and `finance-staging-qdrant-release-api-key`; the
  operator does not supply a name. Finance binds only positive numeric versions and those
  non-secret identifiers and accesses payloads through process substitution during qualification.
  The task runs the existing local Finance/Tax build and validation targets, proves runtime
  read-only access and alias rollback/restoration, and requires Qdrant revocation plus destruction
  of the temporary release version before migration and attachment resolution. Application release
  qualification verifies that cleanup and never defers it;
- `make app-platform-database-privileges DEPLOYMENT_ID=<id>` is the explicit, separately approved
  bridge between knowledge and migration. It derives the exact Cloud SQL/database/service roles
  from foundation output; the repository-level wrapper invokes the application-owned SQL renderer
  into private temporary files while the infrastructure package remains independent. It binds both
  apply and verification scripts, reuses or enables the Data API, reuses or creates the exact
  intent-bound operator IAM database user with `cloudsqlsuperuser`, installs and read-verifies the
  base grants, then deletes the user and disables the Data API in a mandatory cleanup path. A
  partial operation reuses surviving capability and retries the work before final cleanup; a new
  operation no longer requires those temporary capabilities to start absent. An exact result
  returns `unchanged` only after fresh cleanup readback. The wrapper requires `HEAD` and its upstream to
  equal the Deployment Intent source and permits only generated knowledge evidence to be dirty, so
  this source-changing remediation requires a successor transaction rather than rebinding the
  failed `20c439e` Candidate;
- `app-platform-migrate` now requires the successful privilege-result digest, refuses a concurrent
  exact execution, reuses an exact successful migration readback, and stores failed executions
  separately with only bounded reason/exit-code/source/image facts. It never promotes a failed
  attempt to success evidence; and
- the qualification variable file is explicitly mode 0600; Secret Manager resource IDs and numeric
  versions remain non-secret Terraform selectors, while the attachment-resolution terminal result
  omits both selectors and key payloads; and
- the existing deployed Playwright journey now accepts an explicit target origin, owner display
  email, and identity mode, preserving the historical IAP defaults while allowing the exact
  `apps-staging.comfforts.com` App Platform Candidate route.

Current continuation verification on 2026-12-01:

| Check | Actual result |
|---|---|
| `make app-platform-infrastructure-check` | passed after an initial sandboxed attempt could not resolve `registry.terraform.io`; the network-enabled rerun passed 89 infrastructure-package tests, validated all six current M12 roots, accepted the 56-resource foundation and seven-resource attachment plans with all assertions, and passed 83 scoped backend tests |
| `make infrastructure-check` | passed after an earlier sandboxed attempt could not resolve the configured GCS authentication endpoint; the network-enabled run passed 39 retained M11 regression tests and all current M12 validation above independently |
| `make verify` | passed; backend formatting/lint/type checks and 553 tests passed with 10 documented skips and 4 deselections, frontend formatting/lint/type checks and 73 tests plus the production build passed, and infrastructure formatting/lint/type checks and 89 tests passed; Vite retained its non-failing third-party `use no memo` warning |
| `make container-build` | passed after the sandboxed attempt could not access the Docker Desktop socket; the approved rerun built both non-root local images, with only the same non-failing Vite third-party directive warning |
| `git diff --check` | passed |

These are implementation prerequisites only. They do not assert that a Platform bundle was
received, an image workflow ran, Terraform was applied, a Qdrant destination was selected,
knowledge or migration completed, targets were registered, or route qualification passed.

Least-data security remediation verification on 2026-12-01:

| Check | Actual result |
|---|---|
| `uv run pytest -q tests/test_attachments.py tests/test_resolution_cli.py` from `infrastructure/python/` | passed; 13 tests proved owner-only immutable qualification inputs and least-data attachment-resolution output |
| `make app-platform-infrastructure-check` | passed after the sandboxed attempt could not resolve `registry.terraform.io`; the network-enabled rerun passed 97 infrastructure-package tests, validated all six M12 roots, accepted both credential-free plans, and passed 83 scoped backend tests |
| `make verify` | passed; backend formatting/lint/type checks and 554 tests passed with 10 documented skips and 4 deselections, frontend formatting/lint/type checks and 73 tests plus production build passed, and infrastructure formatting/lint/type checks and 97 tests passed; Vite retained its non-failing third-party directive warning |
| `git diff --check` | passed |

Platform-connect prerequisite remediation verification on 2026-12-02:

| Check | Actual result |
|---|---|
| `make infrastructure-python-check` | passed; formatting, lint, type checking, and 104 infrastructure-package tests passed |
| `make app-platform-infrastructure-check` | passed; all six M12 Terraform roots validated, the 56-resource foundation and seven-resource attachment plans retained every assertion, and 83 scoped backend tests passed |
| `make gcp-project-check` | expected fail-closed result against the currently selected Finance project: prerequisite services remain incomplete and the operator is directed to `make enable-platform-connect`; no cloud mutation occurred |
| `git diff --check` | passed |

This verification proves the prerequisite detection and credential-free compatibility gates. It
does not claim that the operator approved prerequisite installation, that the Finance project was
mutated, or that `platform-connect-project` subsequently succeeded.

Google-managed service-agent readback correction verification on 2026-12-02:

| Check | Actual result |
|---|---|
| `make gcp-project-check` before correction | reproduced `Cloud Run service identity readback failed`; a minimized redacted probe established that direct IAM service-account access returned `iam.serviceAccounts.get` denied even though the active operator had a direct project Owner grant and could read project IAM policy |
| `uv run pytest -q tests/test_gcp_project_operator.py::test_read_only_check_does_not_directly_access_google_managed_service_agent` before correction | failed at the direct `gcloud iam service-accounts describe` call, proving the regression test was red-capable for the reported failure |
| the same regression test after correction | passed; project-policy readback validates the exact unconditional service-agent binding without directly accessing the Google-managed identity |
| `make gcp-project-check` after correction | passed against the selected Finance project with `outcome: verified`; the prior approved preparation had already enabled the required APIs and established the normal service-agent role, and this diagnostic rerun made no cloud mutation |
| `make infrastructure-python-check` | passed; formatting, lint, type checking, and 104 infrastructure-package tests passed |
| `make app-platform-infrastructure-check` | passed; all six M12 Terraform roots, both plan-policy checks, and 83 scoped backend tests passed |

The correction changes only validation: approved repair still materializes the identity through
Service Usage, validates the returned project-derived email, and ensures the exact unconditional
project-policy binding. It neither weakens the prerequisite nor claims direct ownership of the
Google-managed service agent.

Bundle-import operator-interface verification on 2026-12-02:

| Check | Actual result |
|---|---|
| `bash -n infrastructure/terraform/scripts/import-app-platform-bundle.sh` and Candidate wizard syntax | passed |
| focused infrastructure wrapper/project tests | passed; 42 tests verified internal projection generation, identical seam path consumption, cleanup, project checks, and the simplified Make interface |
| focused Candidate workflow/application projection tests | passed; 10 tests verified the wizard no longer supplies a projection path while retaining full bundle validation |
| `make infrastructure-python-check` | passed; formatting, lint, type checking, and 105 infrastructure-package tests passed |
| `make app-platform-infrastructure-check` | passed; all six M12 Terraform roots, both plan-policy checks, and 83 scoped backend tests passed |
| `git diff --check` | passed |

No live bundle was imported, no operator transaction was created or changed, and no cloud or App
Platform mutation occurred during this interface verification.

Qualification-aware Platform bundle admission verification on 2026-12-02:

| Check | Actual result |
|---|---|
| backend Ruff formatting/lint and `mypy src` | passed for 184 formatted files with no lint or type findings |
| `.venv/bin/pytest -q` from `backend/` | 557 passed, 10 skipped, 4 deselected; includes Candidate acceptance, Release refusal, unknown-kind refusal, Deployment Intent derivation, projection retention, and Candidate wizard policy coverage |
| infrastructure Ruff formatting/lint and `mypy src` | passed for 37 formatted files and 23 source files with no findings |
| `.venv/bin/pytest -q` from `infrastructure/python/` | 107 passed; includes Candidate posture persistence, independent Release admission enforcement, immutable-record binding, and operator-wrapper intent derivation |
| `make app-platform-infrastructure-check` | passed after the sandboxed attempt could not access the existing `uv` cache; the approved rerun passed 107 infrastructure-package tests, validated all six current M12 Terraform roots, retained the 56-resource foundation and seven-resource attachment policy assertions, and passed 85 scoped backend tests |
| Candidate/import shell syntax and `git diff --check` | passed |

These checks establish only local Candidate/Release admission behavior. They imported no live
bundle, created no transaction, contacted no provider, and made no cloud or App Platform mutation.
A Candidate transaction records `candidate`/`unqualified` posture exactly and cannot use it as
Release authority; Release still fails closed unless both Platform values are
`accepted`/`qualified`.

Standalone handoff-creation operator verification on 2026-12-02:

| Check | Actual result |
|---|---|
| backend Ruff formatting/lint and `mypy` | passed for 197 formatted files and 183 source files with no findings |
| `.venv/bin/pytest -q` from `backend/` | 558 passed, 10 skipped, 4 deselected; the Candidate workflow test proves the wizard delegates to the standalone Make target and has no direct compiler path |
| infrastructure Ruff formatting/lint and `mypy` | passed for 39 formatted files and 38 source files with no findings |
| `.venv/bin/pytest -q` from `infrastructure/python/` | 109 passed; two focused operator tests prove refusal without approval, private first creation, content-idempotent unchanged replay, and no-overwrite conflict refusal |
| `make app-platform-infrastructure-check` | passed; 109 infrastructure-package tests, all six M12 Terraform roots, both plan-policy checks, and 85 scoped backend tests passed |
| Candidate/handoff shell syntax and `git diff --check` | passed; `shellcheck` was unavailable and therefore not run |

The new task compiled only synthetic local test transactions. It did not consume a live readback,
create a real handoff request, register or activate Finance, contact a provider, or mutate cloud or
App Platform state.

Exact-source image operator verification on 2026-12-02:

| Check | Actual result |
|---|---|
| infrastructure Ruff formatting/lint and `mypy` | passed for 41 formatted files and 40 source/test files with no findings |
| `.venv/bin/pytest -q` from `infrastructure/python/` | 114 passed; exact intent binding, successful-run reuse, approval-gated dispatch, stdin-only registry authentication, branch-bound provenance, digest-preserving publication, immutable-record replay, and conflicting/missing target refusal passed |
| focused Candidate workflow tests | 6 passed; the wizard delegates source creation and Artifact Registry publication to the same Make interfaces and contains no raw workflow dispatch or token pipe |
| `make app-platform-infrastructure-check` | the earlier sandboxed attempt passed all Python checks but could not resolve `registry.terraform.io`; the final network-enabled run passed 114 infrastructure-package tests, all six Terraform roots, both plan-policy checks, and 85 scoped backend tests |
| Candidate shell syntax and `git diff --check` | passed |

These checks used synthetic provider adapters and static Terraform plans. They did not dispatch a
GitHub workflow, build or publish an image, alter an operator transaction, apply Terraform, or
mutate GCP or App Platform. A previously created Deployment Intent remains bound to its original
source SHA; any source change requires a new transaction rather than rebinding the old one.

Integration-PR image-gate remediation verification on 2026-12-02:

| Check | Actual result |
|---|---|
| exact GitHub run `46985477486` for Finance SHA `ee1468bb56375d9f8c1a1ef63a19a56f528b8b30` | reproduced the operator failure: exact-source validation and both builds passed; backend Trivy found HIGH `CVE-2026-85091` in `zlib1g` `1:1.2.13.dfsg-1`, and frontend scan, publication, and attestations were correctly skipped |
| workflow/ruleset pre-fix readback | PR #110 targeted `feat/app-platform-migration` but emitted no Container images check; `images.yml` listened only for PRs to `main`, and the shared active ruleset omitted `build-scan` |
| focused regression tests before and after correction | both workflow-target and fixed-package tests failed before the change and passed afterward; the committed image policy now pins both protected PR targets and the `build-scan` context |
| active GitHub ruleset `27070820` readback | active for the default branch and `refs/heads/feat/app-platform-migration`; `build-scan` is required with the GitHub Actions integration, and PR #110 is blocked until its next pushed SHA emits the new check |
| `make container-build` and runtime package readback | passed; backend and frontend images both contain fixed `zlib1g` `1:1.2.13.dfsg-1+deb12u1` |
| `make delivery-check` | passed; 49 delivery, release-bundle, and App Platform handoff tests passed |
| `make verify` | passed; backend formatting/lint/type checks and 559 tests passed with 10 documented skips and 4 deselections, frontend formatting/lint/type checks and 73 tests plus production build passed, and infrastructure formatting/lint/type checks and 115 tests passed; Vite retained its non-failing third-party `use no memo` warning |
| `git diff --check` | passed |

This remediation changed the repository ruleset and built local test images. It did not push or
attest an image, alter a deployment transaction, apply Terraform, mutate GCP or App Platform, or
claim that the required GitHub `build-scan` has passed for the not-yet-pushed corrected revision.
Because the correction changes Finance source, the former Deployment Intent remains immutable and
must be replaced by a new transaction after the correction is committed and pushed.

Database-privilege and migration-diagnostic remediation verification on 2026-12-02:

| Check | Actual result |
|---|---|
| exact failed Candidate migration readback | execution `aifa-staging-migrate-4dng2` completed with one failed task, `NonZeroExitCode`, and exit code 1; read-only Cloud SQL, IAM-user, PSC, DNS, job, and image checks were healthy, while repository inspection identified the absent base-grant step as the high-confidence cause before any attachment operation; Cloud Run emitted no retrievable task log for a more specific PostgreSQL exception |
| focused red/green database-policy and operator tests | passed; application-owned apply/verification SQL, package-boundary isolation, exact foundation derivation, immutable operation/result binding, cleanup posture, active-execution refusal, unambiguous failed execution binding, and bounded task detail are covered |
| `make verify` | passed; backend formatting/lint/type checks and 566 tests passed with 10 documented skips and 4 deselections, frontend formatting/lint/type checks and 73 tests plus production build passed, and infrastructure formatting/lint/type checks and 135 tests passed; Vite retained its non-failing third-party `use no memo` warning |
| `make app-platform-infrastructure-check` | passed after the initial sandboxed attempt could not resolve `registry.terraform.io`; the network-enabled rerun passed 135 infrastructure-package tests, validated all six M12 roots, retained the 56-resource foundation and seven-resource attachment plan assertions, and passed 85 scoped backend tests |
| `make infrastructure-check` | passed after the initial sandboxed attempt could not reach the historical GCS authentication endpoint; the network-enabled rerun passed 39 retained M11 regression tests plus the complete current M12 infrastructure gate |
| database-privilege/Candidate shell syntax and `git diff --check` | passed; `shellcheck` was unavailable and therefore not run |

These checks did not enable the Data API, create an operator database user, apply grants, rerun the
migration job, deploy attachments, or contact App Platform. The optional PostgreSQL integration
test remained skipped because `AIFA_TEST_POSTGRES_DSN` was not configured; the deterministic SQL
contract and provider-response paths passed locally, but the new live privilege transaction and
subsequent exact migration retry remain the next operator actions.

Temporary-owner role-readback remediation verification on 2026-12-02:

| Check | Actual result |
|---|---|
| exact `f4c0a46` Candidate privilege attempt | Cloud SQL recorded successful `CREATE_USER` and mandatory `DELETE_USER` operations; the operator's single immediate role readback refused the transaction before SQL execution, and final provider readback confirmed the temporary user absent and the Data API disabled |
| minimized role-visibility reproduction | failed with the exact `temporary database owner creation was not verified` symptom when the first valid IAM-user projection omitted role membership; the settled control with exactly `databaseRoles=["cloudsqlsuperuser"]` passed |
| focused red/green regression | failed before implementation because no bounded role-readback interface existed; passed after the operator retained the exact role requirement while polling at most ten times with one-second intervals |
| `make infrastructure-python-check` | passed after correcting one test-fixture type annotation found by the first run; formatting, lint, strict type checking, and 137 tests passed |
| `make app-platform-infrastructure-check` | passed; 137 infrastructure-package tests, all six M12 Terraform roots, both plan-policy checks, and 85 scoped backend tests passed |

No live privilege retry, SQL execution, migration, attachment deployment, or App Platform mutation
occurred during this remediation. Because the correction changes Finance source, the `f4c0a46`
transaction and its cleaned-up partial operation remain immutable; a new exact pushed Candidate
revision must create a successor transaction before the privilege workflow is retried.

IAM-authenticated database-capability correction on 2026-12-02:

| Check | Actual result |
|---|---|
| exact `2461cb6` Candidate privilege attempt | Cloud SQL completed `CREATE_USER`; ten bounded user-list reads returned HTTP success over roughly 14 seconds but none satisfied the role projection gate, so no grant SQL ran; mandatory `DELETE_USER` and Data API disablement completed |
| post-failure provider readback | passed; the exact temporary operator user was absent, `dataApiAccess` was `DISALLOW_DATA_API`, and both create/delete operations were `DONE` without provider error |
| focused red/green capability regression | the old list-projection seam failed to establish usable database authority; eight focused tests now require the operator to run a read-only IAM-authenticated Data API statement and accept only the exact `current_user` with effective `cloudsqlsuperuser` membership, including bounded transient retries and refusal of false membership |
| secret-safe development diagnostics | `--debug` and global `FA_DEBUG=1` emit phase, provider exit/size/shape, allow-listed error code, attempt, and exception-type metadata while tests prove that the account identity, raw provider error, credential-like value, and SQL statement are absent; `.env/.gcp.env` may persist that one non-secret preference, top-level Make injects it only into supported infrastructure operator recipes without evaluating the file as shell, an explicit process value wins, and verification/application test environments remain isolated; the same shared interface now covers the immediately following migration flow and is the required seam for incrementally touched operator modules |
| local-configuration isolation regression | reproduced the attachment-variable failure when resolved project values caused an implicit reread of repository-local `.env/.gcp.env`; the regression now proves nested attachment derivation consumes only its already validated project mapping, while the strict file parser accepts but does not return `FA_DEBUG` as project configuration |
| `make infrastructure-python-check` | passed; formatting, lint, strict type checking, and 144 tests passed |
| `make app-platform-infrastructure-check` | passed; 144 infrastructure-package tests, all six M12 Terraform roots, both plan-policy checks, and 85 scoped backend tests passed |
| `make verify` | passed on the exact corrected tree; backend formatting/lint/typing and 566 tests passed with 10 documented skips and 4 deselections, frontend formatting/lint/typing and 73 tests plus production build passed, and infrastructure formatting/lint/typing plus 144 tests passed |

Google's [Data API contract](https://docs.cloud.google.com/sql/docs/postgres/admin-api/rest/v1beta4/instances/executeSql)
supports caller-bound automatic IAM authentication, and the
[`gcloud sql instances execute-sql` contract](https://docs.cloud.google.com/sdk/gcloud/reference/sql/instances/execute-sql)
uses IAM database authentication when no password user is supplied. This behavioral query
therefore verifies the same caller that will execute the reviewed grant policy instead of depending
on control-plane role projection. No live privilege retry, SQL grant, migration,
attachment deployment, or App Platform mutation occurred during the correction. The `2461cb6`
transaction remains immutable and cleaned up; a new exact pushed Candidate revision must create a
successor transaction before retry.

Database IAM-role and embedded-status correction on 2026-12-02:

| Check | Actual result |
|---|---|
| exact `c65e1fc` Candidate privilege attempt | the IAM-authenticated capability check passed, but the reviewed grant SQL used full service-account emails and PostgreSQL emitted identifier-truncation notices plus embedded database status code 3 with a missing-role failure while `gcloud` exited zero; because the executor did not inspect that status, it continued to verification, which returned the same embedded failure and surfaced only as invalid readback |
| provider cleanup readback | passed; the exact temporary operator user was deleted, the Data API was changed to `DISALLOW_DATA_API`, and final user/instance reads completed without a cleanup failure; no success result record was written |
| minimized red/green regressions | failed before the correction because `database_context()` returned full service-account emails and the SQL executor accepted an embedded nonzero database status; passed after role derivation matched Terraform's suffix-trimmed Cloud SQL users and the executor rejected nonzero status codes without exposing provider messages or identities |
| `make infrastructure-python-check` | passed; formatting, lint, strict type checking, and 145 infrastructure-package tests passed |
| `make app-platform-infrastructure-check` | passed after the sandboxed attempt could not resolve `registry.terraform.io`; the network-enabled rerun passed 145 infrastructure-package tests, validated all six M12 Terraform roots, retained both plan-policy assertion sets, and passed 85 scoped backend tests |
| `make verify` | passed; backend formatting/lint/typing and 566 tests passed with 10 documented skips and 4 deselections, frontend formatting/lint/typing and 73 tests plus the production build passed, and infrastructure formatting/lint/typing plus 145 tests passed; Vite retained its non-failing third-party directive warning |

The correction preserves the application-owned SQL and least-privilege assertions; it changes only
the infrastructure binding from service-account email to the actual PostgreSQL IAM role created by
the foundation. No live retry, SQL grant, migration, attachment deployment, registration, or App
Platform mutation occurred during the correction. The failed `c65e1fc` transaction remains
immutable and cleaned up; after commit and push, a successor Deployment Intent and transaction are
required before the privilege workflow is retried.

Dirty staging test transactions and exact-source continuation on 2026-12-02:

- `qualification_kind=dirty` is accepted only for M12 staging on a non-`main` branch whose base
  `HEAD` exactly equals its upstream. It records `source_clean=false` and a deterministic digest of
  tracked and untracked local source changes, excluding ignored private operator records and
  generated knowledge evidence;
- every deployment-ID Make stage re-derives and compares the branch, pushed base revision, clean
  posture, and local snapshot digest before provider inspection or mutation. Any source drift
  refuses the transaction rather than silently widening it;
- dirty transactions use the isolated `qualification` workload label and provisional Platform
  bundle posture only to test the staging operator flow. They cannot serve as a Candidate
  predecessor for Release, cannot produce Candidate or Release authority, and are not Slice 4
  acceptance evidence;
- source-image creation remains bound to the pushed base revision and the existing scanned,
  attested workflow. Uncommitted backend or frontend runtime changes are deliberately absent from
  dirty images, so the posture is useful for testing local operator/infrastructure corrections,
  not for qualifying altered application runtime code; and
- the same continuation completes the database-role correction at the shell boundary by supplying
  the suffix-trimmed Cloud SQL IAM role names to the reviewed SQL renderer. The executor now treats
  an embedded nonzero Cloud SQL database status as failure even when `gcloud` exits zero.

| Check | Actual result |
|---|---|
| dirty-source red/green coverage | passed; dirty intent creation requires a non-`main` pushed base plus a local source digest, source drift is refused, generated knowledge evidence does not contaminate clean Candidate checks, and a dirty transaction cannot satisfy the Release predecessor |
| application handoff coverage | passed; provisional dirty bundle consumption is accepted for testing while the strict accepted-and-qualified requirement remains Release-only |
| shell and machine-contract validation | passed; the four changed operator wrappers pass `bash -n`, the JSON contract parses, and both Python models and JSON Schema bind dirty/candidate to the `qualification` workload label while Release alone uses `staging` |
| `make app-platform-infrastructure-check` | passed; 152 infrastructure-package tests passed, all six M12 Terraform roots validated, both policy-plan assertions passed, and 86 scoped backend tests passed |
| `make verify` | passed; backend formatting/lint/typing and 567 tests passed with 10 documented skips and 4 deselections, frontend formatting/lint/typing and 73 tests plus the production build passed, and infrastructure formatting/lint/typing plus 152 tests passed; Vite retained its non-failing third-party directive warning |

No dirty transaction, cloud mutation, SQL grant, migration, attachment deployment, registration,
or App Platform mutation was executed while implementing these controls. A dirty transaction may
now be created explicitly for staging testing, but it does not change the clean pushed Candidate
required by the Slice 4 exit gate.

Dirty-test source eligibility correction on 2026-12-03:

The initial dirty implementation incorrectly treated the transaction label as a Git-worktree
condition. That made preflight require local changes, prohibited `main`, and required exact upstream
publication even though the Finance requirement defines only a non-qualifying staging test
authority. The corrected contract now accepts clean or modified source from `main`, another branch,
or a local branch without an upstream. It always binds a deterministic local-source digest and
records clean and publication posture as facts rather than eligibility gates. Every subsequent
operator step still refuses branch, revision, clean-state, or content drift from that immutable
snapshot. Candidate and Release retain their clean, published, and branch-specific requirements.

GitHub image creation remains a separate operational boundary rather than a dirty eligibility
rule: the trusted remote builder can build only an exact revision available on the selected
branch's upstream, and never includes uncommitted worktree content. A dirty transaction without
that remote revision may run local/pre-image checks but must either publish the exact revision for
image creation or omit the remote image/deployment stages. Neither outcome creates qualification
authority.

| Check | Actual result |
|---|---|
| dirty eligibility and immutable-snapshot regressions | passed; clean and modified source on `main` and non-`main` branches is accepted, a local branch without an upstream is accepted, initial publication posture is retained as a fact, later source drift is refused, and Candidate/Release branch and publication rules remain unchanged |
| knowledge wrapper intent-policy check | passed; both clean/unpublished and modified/published dirty intent shapes are accepted, a qualifying Candidate still requires clean published source, and `bash -n` plus the static Candidate-workflow suite passed |
| `make app-platform-infrastructure-check` | passed; 154 infrastructure-package tests passed, all six M12 Terraform roots validated, both policy-plan assertions passed, and 86 scoped backend tests passed |
| `make verify` | passed; backend formatting/lint/typing and 567 tests passed with 10 documented skips and 4 deselections, frontend formatting/lint/typing and 73 tests plus the production build passed, and infrastructure formatting/lint/typing plus 154 tests passed; Vite retained its non-failing third-party directive warning |

No provider mutation, dirty transaction, image dispatch, Terraform apply, SQL operation, migration,
attachment deployment, registration, or App Platform mutation occurred during this correction.

Canonical infrastructure unexpected-error first adopter on 2026-12-03:

- the independently installable infrastructure package now exposes
  `UnexpectedInfrastructureError` with only an opaque diagnostic ID, component, operation, and
  operator-safe text. Candidate preflight is the first complete entry-point adopter; unrelated
  operator entry points retain their bounded legacy translation until their applicable boundaries
  are next changed;
- candidate preflight supplies the shared diagnostic recorder at its project-environment file,
  Git, GitHub CLI, and gcloud process boundaries. Each adapter handles documented outcomes and
  known exception types first, then catches any remaining `Exception` from the direct external call
  so an unforeseen failure is recorded there—not by `main()`—and raised with native exception
  chaining. Known provider return codes and invalid operator posture remain expected refusals;
  interrupt and intentional-exit signals remain outside the catch-all;
- normal diagnostics contain severity, diagnostic ID, component, operation, safe exception type,
  timestamp, and debug posture, but no raw exception message, stack, provider output, payload,
  absolute path, or local value. In an isolated development terminal, global `FA_DEBUG=1` and the
  direct CLI `--debug` additionally print Python's original chained traceback and raw exception
  message without sanitization. That posture may expose sensitive exception content and is
  prohibited in production, shared terminals, retained CI output, and broadly accessible logs; and
- the entry point returns 2 for expected refusals and 1 for unexpected failures, presents an
  already-recorded error without logging it again, records an otherwise unclassified internal
  exception once, and leaves interrupts on their native control-flow path.

| Check | Actual result |
|---|---|
| focused boundary, diagnostic, entry-point, and regression suite | passed; 76 tests proved expected/unexpected classification, unforeseen-exception capture at the direct boundary, native cause retention, exactly-one records, safe normal output, original unsanitized debug chains, duplicate-log prevention, final safety-net behavior, interrupt propagation, and unchanged behavior for infrastructure callers not yet migrated |
| infrastructure package quality gate | passed; formatting, lint, strict type checking, and all 177 infrastructure-package tests passed |
| `make app-platform-infrastructure-check` | the sandboxed first attempt passed the Python gate and then could not resolve `registry.terraform.io`; the network-enabled rerun passed 177 infrastructure-package tests, validated all six M12 Terraform roots, retained both plan-policy assertion sets, and passed 86 scoped backend tests |
| `make verify` | passed; backend formatting/lint/typing and 567 tests passed with 10 documented skips and 4 deselections, frontend formatting/lint/typing and 73 tests plus the production build passed, and infrastructure formatting/lint/typing plus 177 tests passed; Vite retained its non-failing third-party directive warning |

No provider mutation, operator transaction, image dispatch, Terraform apply, SQL operation,
migration, attachment deployment, registration, or App Platform mutation occurred during this
maintenance change.

Attachment-resolution digest and provider-debug correction on 2026-12-03:

- attachment resolution continues to model-validate the immutable migration readback, but now
  binds the digest of the exact persisted JSON mapping. It no longer hashes Pydantic's normalized
  serialization, which had changed a fractional UTC `+00:00` timestamp to `Z` and caused a false
  `migration readback` disagreement at the final immutable-record write;
- the shared gcloud subprocess adapter now reports the original nonzero stderr—or stdout only when
  stderr is empty—between explicitly unsanitized markers when development `FA_DEBUG=1` is enabled.
  Normal mode remains bounded, successful provider output is never reflected, and callers retain
  their existing expected domain refusal;
- the GCP project bootstrap/readback and attachment-resolution entry points now adopt the canonical
  unexpected-error presentation path and pass the same debug posture into project-file and gcloud
  boundaries. Top-level Make propagates `.env/.gcp.env` `FA_DEBUG` to these direct and nested
  project/attachment targets; and
- the existing private dirty transaction was inspected read-only after the correction. Its newly
  derived migration digest matched the exact persisted migration document; no attachment-resolution
  record or other operator artifact was written or replaced.

| Check | Actual result |
|---|---|
| focused resolution, project, and diagnostic regression suite | passed; 64 tests proved persisted-document digest binding, safe normal provider failures, unsanitized failed-provider debug output, successful-output suppression, CLI debug propagation, single-record unexpected-error presentation, and unchanged resolution/domain refusals |
| infrastructure package quality gate | passed; formatting, lint, strict type checking, and all 183 infrastructure-package tests passed |
| `make app-platform-infrastructure-check` | the sandboxed first attempt passed the Python gate and then could not resolve `registry.terraform.io`; the network-enabled rerun passed 183 infrastructure-package tests, validated all six M12 Terraform roots, retained both plan-policy assertion sets, and passed 86 scoped backend tests |
| `make verify` | passed; backend formatting/lint/typing and 567 tests passed with 10 documented skips and 4 deselections, frontend formatting/lint/typing and 73 tests plus the production build passed, and infrastructure formatting/lint/typing plus 183 tests passed; Vite retained its non-failing third-party directive warning |

No provider mutation, operator-record write, image dispatch, Terraform apply, SQL operation,
migration, attachment deployment, registration, or App Platform mutation occurred during this
correction. The failed transaction remains immutable. A fresh dirty snapshot or committed
successor Deployment Intent must bind this correction before attachment resolution is retried.

Finance handoff-readiness orchestration on 2026-12-03:

- `make deploy-prepare-finance DEPLOYMENT_ID=<id>` now composes the retained individual operator
  tasks in the only accepted order: bootstrap, delivery, exact-image publication, foundation,
  knowledge release, database privileges, migration, attachment resolution, atomic attachment
  apply, and complete target readback. Each subflow retains its own approval and immutable-record
  checks, so an exact rerun revalidates completed state, resumes an absent stage, and refuses
  partial or conflicting evidence;
- the target stops after both Finance-owned runtime targets have passed fresh all-or-none readback.
  It does not create an Application Handoff Request, call App Platform registration, bootstrap an
  owner, or claim Candidate qualification. Every individual layer, image, knowledge, privilege,
  migration, resolution, attachment, readback, and handoff Make target remains available;
- the six-stage Candidate wizard delegates the complete Finance-owned preparation phase to that
  target exactly once, then creates the Finance handoff and stops. Platform handoff compilation,
  registration, registration verification, owner bootstrap, and product qualification remain
  separately invoked operations on their respective side of the ownership boundary. The wizard
  has no second layer/image/knowledge/migration/attachment sequence;
- existing attachment resolution and target readback records are now resumable without weakening
  immutability. A rerun rereads the transaction-bound Qdrant secret or both Cloud Run targets,
  preserves the original observation time, and returns `unchanged` only when the exact record still
  agrees. Provider drift or a conflicting record fails closed rather than being replaced; and
- complete-set Cloud Run readback adopts the shared diagnostic boundary. Normal mode keeps failed
  provider output bounded, while explicit development `FA_DEBUG=1` can reveal the original failed
  provider channel without reflecting successful output.

| Check | Actual result |
|---|---|
| focused Candidate workflow gate | passed; formatting, lint, strict type checking, and 13 tests proved the shared target's exact order, retention of granular tasks, single Candidate delegation, and absence of duplicated direct stages |
| infrastructure package quality gate | passed; formatting, lint, strict type checking, and all 184 infrastructure-package tests passed, including exact resolution/readback replay and safe normal versus raw development provider diagnostics |
| `make app-platform-infrastructure-check` | the sandboxed first attempt passed the Python gate and then could not resolve `registry.terraform.io`; the network-enabled rerun passed 184 infrastructure-package tests, validated all six M12 Terraform roots, retained both credential-free plan assertion sets, and passed 86 scoped backend tests |
| `make verify` | passed; backend formatting/lint/typing and 568 tests passed with 10 documented skips and 4 deselections, frontend formatting/lint/typing and 73 tests plus the production build passed, and infrastructure formatting/lint/typing plus 184 tests passed; Vite retained its non-failing third-party `use no memo` warning |

These checks used synthetic transaction/provider seams and credential-free Terraform validation.
They did not create or change an operator transaction, publish an image, apply Terraform, release
knowledge, alter database privileges, run a migration, deploy or read live targets, create a
handoff, contact App Platform, or claim Slice 4 qualification. The prior transaction remains bound
to its exact source; a fresh dirty snapshot or committed successor must bind this orchestration
before a live retry.

Cloud Run Knative readback correction on 2026-12-03:

- the deployed `api` and `web` services both carried the exact expected identity-audience
  annotation in Knative revision metadata, while every other target-posture assertion passed. The
  readback normalizer selected `spec.template.spec` for Knative services, then incorrectly looked
  there for the sibling `spec.template.metadata.annotations`, producing a false posture failure;
- revision-annotation normalization now reads Cloud Run v2 `template.annotations` or Knative
  `spec.template.metadata.annotations` without weakening the exact audience comparison. A
  Knative-shaped regression proves the valid pair passes and a substituted audience still rejects
  the complete set; and
- a bounded read-only live replay of the corrected parser validated both deployed targets. It did
  not write an operator record, change Cloud Run, apply Terraform, or contact App Platform. This
  was a Finance-local readback result; it did not establish that App Platform's independent target
  adapter accepted revision-template metadata.

| Check | Actual result |
|---|---|
| Knative revision-metadata red/green regression | failed before the correction with `platform audience annotation`; passed afterward together with the existing v2 and complete-set negative cases |
| infrastructure package quality gate | passed; formatting, lint, strict type checking, and all 185 infrastructure-package tests passed |
| read-only live parser replay | passed for both exact Finance Cloud Run targets without creating or replacing an operator record |
| `make app-platform-infrastructure-check` | the sandboxed first attempt passed the Python gate and then could not resolve `registry.terraform.io`; the network-enabled rerun passed 185 infrastructure-package tests, validated all six M12 Terraform roots, retained both credential-free plan assertion sets, and passed 86 scoped backend tests |
| `make verify` | passed; backend formatting/lint/typing and 568 tests passed with 10 documented skips and 4 deselections, frontend formatting/lint/typing and 73 tests plus the production build passed, and infrastructure formatting/lint/typing plus 185 tests passed; Vite retained its non-failing third-party `use no memo` warning |

The correction changed Finance source, so that transaction remained immutable. Later live App
Platform registration proved that the local revision-template interpretation was insufficient; the
service-level target-posture correction below supersedes the earlier conclusion that no repair was
required.

Cloud Run service-posture correction on 2026-12-03:

- the first complete dirty-test handoff passed Finance readback and App Platform document-family
  compilation, but registration activated no generation. Platform target validation reported
  audience, identity-audience, and ingress mismatches for `web` and stopped `api` at provider
  readback;
- bounded live inspection confirmed both services had
  `run.googleapis.com/ingress=internal-and-cloud-load-balancing`, no service-level
  `comfforts.com/identity-audience`, and the expected audience only in revision-template metadata.
  Both IAM policies contained only the exact edge-caller Invoker grant; neither target was public;
- Finance now configures both services for internal-only ingress and puts the exact bundle audience
  in the service-level annotation while retaining the same literal
  `APP_PLATFORM_ASSERTION_AUDIENCE`. Plan policy and provider readback require that exact posture
  and reject the former load-balancer ingress or template-only marker before handoff;
- the backend retains its Secret Manager-backed Qdrant runtime key. App Platform's rejection of an
  unrelated secret-backed environment entry is an independent platform-parser defect; Finance does
  not replace the credential with plaintext or weaken its secret boundary; and
- the failed handoff family and dirty transaction remain immutable non-qualifying history. A fresh
  successor transaction must reconcile and read back both repaired targets, produce a fresh
  application-owned request/family, and rerun atomic registration after the Platform parser fix.

Verification evidence for this correction:

| Check | Actual result |
|---|---|
| redacted live Cloud Run/IAM diagnosis | reproduced both services with `internal-and-cloud-load-balancing`, no service-level audience, the exact template/runtime audience, and only the exact edge-caller Invoker grant; the frontend contract assertion returned false without provider mutation |
| plan-policy red/green regression | the correct service-level/internal-only synthetic plan first failed with `ingress, platform audience annotation`; it passed after the reviewer correction and now rejects both the former load-balancer ingress and template-only marker |
| provider-readback red/green regression | the corrected v2 and Knative fixtures first failed at template annotation and ingress normalization; all 14 focused attachment tests now pass, including explicit rejection of both former postures |
| `make app-platform-attachments-check` | passed; both Terraform roots validated, 32 infrastructure tests passed, the seven-resource attachment plan retained all assertions, and 66 scoped backend tests passed |
| `make app-platform-infrastructure-check` | passed; 189 infrastructure-package tests passed, all six M12 Terraform roots validated, both credential-free plan assertion sets passed, and 86 scoped backend tests passed |
| `make verify` | passed; backend formatting/lint/typing and 568 tests passed with 10 documented skips and 4 deselections, frontend formatting/lint/typing and 73 tests plus the production build passed, and infrastructure formatting/lint/typing plus 189 tests passed; Vite retained its non-failing third-party `use no memo` warning |

Knowledge-release identity reuse correction on 2026-12-03:

- Finance now separates knowledge identity from application-deployment identity. The stable
  `knowledge_artifact_digest` covers the ordered collection contract, current and rollback
  manifests, qrels, normalized baseline evaluations, and qualification policy. Volatile
  evaluation timestamps and the application source revision do not change that digest;
- `finance-knowledge-release` discovers only a directly published, fully qualified release from
  the same Finance project with the exact digest. It does not follow reuse chains. Before binding
  that release to a new deployment, it requires the original temporary release-key version to be
  destroyed, the runtime-key version to remain enabled, and a fresh runtime-key-only readback of
  the target version, aliases, manifests, counts, and compatibility;
- an approved reuse writes a new immutable deployment-local contract, evidence record, and
  operation record that identify the original publication and its contract/evidence digests. It
  neither rebuilds local collections nor requests a release key, transfers data, mutates Qdrant,
  or repeats the release-key revocation ceremony;
- absence, operator denial, stale secrets, live drift, incomplete qualification, a different
  digest, or an invalid source record falls back to the existing full publication flow. A full
  publication still proves runtime-key write denial and rollback, revokes the temporary Qdrant
  release key, and destroys that exact Secret Manager version before database migration or
  attachment resolution; and
- private-record I/O uses the application diagnostic boundary. Normal output redacts unexpected
  provider details; `FA_DEBUG=1` emits the raw exception and traceback for development without
  adding secret payloads to immutable records.

Verification evidence for this correction:

| Gate | Result |
| --- | --- |
| focused identity/reuse/release/workflow/handoff regressions | passed; 67 backend tests covered stable identity, direct-source discovery, live runtime readback, private current-deployment bindings, fresh-publication fallback, cleanup invariants, and rejection of reuse chains; 2 infrastructure resolution tests covered downstream binding validation |
| read-only discovery against local operator records | selected the existing direct published `20261204T012656Z-9eb1f47bfa20-r15` origin for the current digest without contacting Qdrant, changing a secret, or writing inside the repository |
| `make app-platform-infrastructure-check` | passed before the final reporting-only shell adjustment; 189 infrastructure-package tests passed, all six M12 Terraform roots validated, both credential-free plan assertion sets passed, and 86 scoped backend tests passed |
| `make verify` | passed after the final adjustment; backend formatting/lint/typing and 577 tests passed with 10 documented skips and 4 deselections, frontend formatting/lint/typing and 73 tests plus the production build passed, and infrastructure formatting/lint/typing plus 189 tests passed; Vite retained its non-failing third-party `use no memo` warning |

Reuse-source timestamp canonicalization correction on 2026-12-03:

- the first deployment-local reuse binding encoded the qualified source timestamp as an equivalent
  `+00:00` UTC value. Attachment resolution parsed the operation record into a typed model, which
  rendered the same instant as `Z`, then incorrectly compared that normalized document to the raw
  evidence mapping and rejected `reuse source`;
- attachment resolution now validates both copies through the same closed
  `QualifiedKnowledgeReleaseSource` model and compares their typed values. Equivalent UTC
  spellings pass, while a genuinely different instant or any other source field still fails; and
- the existing transaction records remain immutable. A read-only replay of deployment
  `20261204T035750Z-7be2c904878a-r16` resolved successfully without provider access or record
  mutation.

| Gate | Result |
| --- | --- |
| exact regression | failed before the correction with `knowledge-release evidence disagrees: reuse source`; passed afterward for equivalent `Z` and `+00:00` timestamps and retained rejection of a one-second source mismatch |
| read-only real-record replay | passed for the existing r16 transaction without invoking gcloud or writing an attachment-resolution record |
| infrastructure package quality gate | passed; formatting, lint, strict type checking, and all 189 infrastructure-package tests passed |

Artifact Registry Docker-authentication ownership correction on 2026-12-03:

- `app-platform-images-publish`, its singular `app-platform-image-publish` compatibility alias, and
  the shared `deploy-prepare-finance` flow now own the full local Docker-helper prerequisite.
  Operators do not run `gcloud auth configure-docker` separately;
- publication reads only Docker's selected configuration file and accepts the exact regional host
  only when its credential helper is `gcloud`. A configured helper causes no prompt or write. If a
  missing target requires a copy and the helper is absent, Finance identifies the registry host,
  explains the local-only change, requests a separate `y/N` approval, runs the bounded gcloud
  command, and requires configuration-file readback before copying;
- denial, command failure, invalid configuration, or missing post-command readback fails closed.
  Raw Docker configuration is never reflected. An unexpected file-boundary exception uses the
  shared diagnostic interface, and `FA_DEBUG` reaches direct and composed publication flows; and
- an exact publication replay with all three immutable target tags performs provenance/provider
  revalidation without prompting for or rewriting Docker authentication.

Verification evidence for this correction:

| Gate | Result |
| --- | --- |
| focused image-publication and Make-interface tests | passed; 57 tests covered configured-helper reuse, approval-gated configuration, persisted readback, denial and invalid-readback refusal, unexpected file-boundary diagnostics, exact publication replay, and global `FA_DEBUG` propagation |
| `make app-platform-infrastructure-check` | passed with network access to the Terraform provider registry; 189 infrastructure-package tests passed, all six M12 Terraform roots validated, both credential-free plan assertion sets passed, and 86 scoped backend tests passed |
| `make verify` | passed; backend formatting/lint/typing and 568 tests passed with 10 documented skips and 4 deselections, frontend formatting/lint/typing and 73 tests plus the production build passed, and infrastructure formatting/lint/typing plus 189 tests passed; Vite retained its non-failing third-party `use no memo` warning |

Artifact Registry single-manifest wrapper correction on 2026-12-03:

- Candidate transaction `20261204T050646Z-dc8aacccd8d4-r18` stopped at image publication because
  the existing backend and frontend revision tags resolved to Buildx-created manifest-list digests,
  while their sole child manifests were the exact GHCR source digests attested for revision
  `dc8aacccd8d4b09c4d48dd9b4e14b24c8156702d`. This was a representation mismatch left by the
  earlier copy command, not a dirty-versus-Candidate policy difference or rebuilt source image;
- future copies use Buildx carbon-copy mode with `--prefer-index=false`, then require both the
  immutable revision tag and the digest reference to read back as the attested source digest. A
  failed tag readback therefore cannot be hidden by an otherwise-addressable child manifest;
- Finance accepts an existing wrapper without registry mutation only when its raw descriptor is a
  Docker or OCI index with exactly one Docker or OCI image-manifest child equal to the attested
  source digest and that digest remains addressable in the destination repository. A malformed,
  multi-child, or unrelated descriptor fails closed. Finance neither retags nor deletes the prior
  wrapper; and
- r18 remains immutable failed history. Because this correction changes Finance source, r18 cannot
  be repaired or rebound. After this change is committed and pushed, the operator must create a
  clean Candidate successor transaction for that exact new revision.

Verification evidence for this correction:

| Gate | Result |
| --- | --- |
| red/green wrapper regression | failed before the correction with `immutable target tag already has a different digest`; passed afterward for the exact one-child wrapper and retained rejection of a multi-child wrapper |
| focused image-publication tests | passed; all 8 image-publication tests cover carbon-copy creation, exact tag-and-digest readback, exact legacy-wrapper reuse without copying, and immutable mismatch refusal |
| read-only provider replay | passed for the existing backend, frontend, and Cloud SQL proxy tags; each exact attested child manifest resolved without a copy, retag, delete, or operator-record write |
| `make app-platform-infrastructure-check` | passed with network access to the Terraform provider registry; 190 infrastructure-package tests passed, all six M12 Terraform roots validated, both credential-free plan assertion sets passed, and 86 scoped backend tests passed |
| `make verify` | passed; backend formatting/lint/typing and 577 tests passed with 10 documented skips and 4 deselections, frontend formatting/lint/typing and 73 tests plus the production build passed, and infrastructure formatting/lint/typing plus 190 tests passed; Vite retained its non-failing third-party `use no memo` warning |

Deployed owner-bootstrap correction on 2026-12-03:

- the operator reports that Candidate r20
  (`20261204T060026Z-c5044beb2d31-r20`, source
  `c5044beb2d31e1ebcf1adb44c4c23d4147ff6586`) reached successful App Platform registration and
  application-status readback. No owner bootstrap ran and the private transaction contains no
  owner-bootstrap evidence;
- review found that the prior Make target called a backend persistence CLI from the operator
  laptop. With no managed database configuration, that command selected its SQLite default; the
  laptop also cannot reach the PSC-only Cloud SQL address. A successful local command therefore
  could not prove or create the deployed owner;
- `make app-platform-registration-verify` is a read-only Candidate-qualification check. Given the
  exact Finance deployment and App Platform checkout, it verifies durable Platform-owned handoff,
  registration, compiled-generation, provider, and stable active-generation state. It copies no
  artifact, writes no Finance record, invokes no provider, and is not an owner-bootstrap input;
- `make bootstrap-owner DEPLOYMENT_ID=<candidate-deployment-id>` accepts an exact Candidate
  transaction with its validated Platform Integration Bundle, applied foundation, and exact backend
  image. It also requires the active gcloud account frozen in the Deployment Intent, but no
  Platform registration artifact or generation record;
- the foundation adds `aifa-staging-bootstrap-owner`, a dedicated
  `finance-owner-bootstrap` service account and Cloud SQL IAM user, Cloud SQL client/instance-user
  roles, and a standard-replication Secret Manager container. Only that identity can access the
  challenge secret. PostgreSQL grants it CONNECT/schema usage, DML only on
  `application_principals` and `principal_bootstrap_state`, and read-only access to
  `schema_migrations` for the job's compatibility check; it cannot mutate schema history, read
  Sessions, or create schema objects;
- after explicit approval, the operator proves no enabled challenge version exists, adds one value
  through gcloud stdin, starts the exact in-network job, waits for a non-secret armed marker, and
  destroys that version before opening Platform logout/login. The Terraform job carries only the
  non-secret resource path; at execution its dedicated identity retrieves `latest`, verifies the
  Secret Manager CRC32C response, and never logs or records the payload. Cleanup also runs after
  failure. The job polls deployed Cloud SQL and emits only bounded Principal/bootstrap readback; and
- success creates mode-0600 `qualification/owner-bootstrap.v1.json` bound to the source, project,
  job execution, integration bundle, foundation output, Principal ID, method, contract version, and
  consumption time. The challenge, secret payload, assertion,
  issuer, subject, email, session material, and database configuration are absent. Candidate product
  qualification now requires this record in its prior-evidence set.

This correction changes the source image and the applied foundation, so it cannot be attached to
r20 after registration. r20 remains immutable registered history and is not Candidate
Qualification evidence. A clean pushed successor must reconcile the 64-resource reviewed
foundation, migrate/regrant the dedicated bootstrap database role, register the resulting complete
generation, and then run the corrected owner ceremony.

Candidate r22 (`20261204T155057Z-cac97f85e588-r22`) reached the foundation apply but Cloud Run
correctly refused to create the owner-bootstrap job because its environment referenced Secret
Manager `versions/latest` before any temporary version existed. No owner bootstrap ran. The
correction keeps Terraform payload-free and removes that apply-time dependency: the job receives
only the non-secret resource path and accesses the operator-created version at execution through
its dedicated identity. Because that correction changes the source image and job definition, r22
remains failed immutable history and a clean pushed successor is required.

Candidate r23 (`20261204T161959Z-6400b2708eee-r23`) reached foundation planning but did not apply
the foundation. Read-only plan replay proved the failed r22 `owner_bootstrap` job was tainted, had
zero executions, and retained its exact Finance project, `us-west1` location, and
`aifa-staging-bootstrap-owner` name. Terraform proposed only its delete/create recovery plus safe
in-place backend-image updates to the other three jobs. The plan policy nevertheless rejected the
replacement generically. The correction keeps replacement refusal as the default and permits only
this exact stable-identity, zero-execution, provider-tainted owner-bootstrap job; action evidence
records one delete and one create and apply still requires explicit operator approval. Executed or
renamed jobs, other jobs, and every non-job replacement remain refused. Because the correction
changes the source-bound operator, r23 remains failed immutable history and another clean pushed
successor is required.

Verification evidence for this correction:

| Gate | Result |
| --- | --- |
| red/green deployed-state regressions | passed; backend tests prove the in-network job arms and reads the managed repository, consumed state can be recovered without rearming, and the old local browser-bootstrap CLI is absent; infrastructure tests prove stdin-only secret transfer, dedicated job identity/posture, cleanup, browser URL, bounded evidence, exact replay, refusal after evidence-document drift, acceptance of only the zero-execution tainted owner-bootstrap replacement, and continued refusal for executed or identity-changing replacements |
| exact r23 read-only plan replay | passed; the corrected validator accepted `{create: 1, delete: 1, no-op: 37, update: 3}`, where the delete/create pair was solely `owner_bootstrap` with `replace_because_tainted`, zero executions, and unchanged project/location/name; no apply occurred |
| `make app-platform-infrastructure-check` | passed with provider-registry access; 200 infrastructure-package tests passed, all six M12 Terraform roots validated, the 64-resource foundation and seven-resource attachment plans passed every policy assertion, and 86 scoped backend tests passed |
| `make historical-infrastructure-check` | passed; all five retained M11 Terraform roots validated and 39 historical infrastructure tests passed with the optional M12 job-module extension absent from M11 |
| `make verify` | passed; backend formatting/lint/typing and 577 tests passed with 10 documented skips and 4 deselections at 86% coverage, frontend formatting/lint/typing and 73 tests plus the production build passed, and infrastructure formatting/lint/typing plus 200 tests passed; Vite retained its non-failing third-party `use no memo` warning |

No corrected foundation apply, job execution, Secret Manager version, browser ceremony, owner
creation, or Candidate product qualification occurred during this implementation verification.
Those remain external successor-Candidate evidence. Trivy is not installed in the local workspace;
the required repository scan remains a protected PR check rather than an asserted local result.

Registration/owner/wizard boundary correction on 2026-12-04:

- registration verification no longer copies Platform-owned artifacts or creates a Finance
  operator record. `make app-platform-registration-verify` reads the exact deployment request,
  current and immutable handoff family, attachment bundle, registration intent, registration
  record, compiled generation, provider readback, and stable active pointer in the App Platform
  repository;
- owner bootstrap no longer consumes or records attachment, registration, or active-generation
  artifacts. Its immutable evidence remains bound to the Finance source/project, accepted
  integration contract, image/foundation, job execution, and deployed-database Principal result;
- `make app-platform-candidate` now performs only the six Finance-owned stages through Application
  Handoff Request creation. It requires an independently generated Platform Integration Bundle and
  digest, invokes no App Platform repository task, and stops before Platform handoff compilation,
  registration, registration verification, owner bootstrap, and product qualification;
- owner-bootstrap job validation now normalizes both the Cloud Run API service-account field and
  the Kubernetes-style `spec.template.spec.template.spec.serviceAccountName` emitted by
  `gcloud run jobs describe`, while refusing absent, malformed, or disagreeing identities. A
  read-only r24 replay proved the exact live job reaches the approval boundary and was deliberately
  declined before any secret version, job execution, browser ceremony, or database change;
- the read-only verifier passed against actual Candidate r24: attachment revision 24, generation 30,
  generation digest `sha256:a4eac891e39756fcbdc5431444a0c183172ad6db30f4aa7d43e4d273cb53e719`,
  and active revision `app-platform-edge-g30-a4eac891e397`;
- the first r24 owner-bootstrap execution failed before emitting its armed marker. Bounded Cloud SQL
  readback identified the exact cause: the dedicated bootstrap role was denied `SELECT` on
  `schema_migrations`, which the deployed job reads before touching bootstrap state. r24's completed
  base privilege operation is immutable and remains truthful. The corrective operator flow adds
  `make app-platform-owner-bootstrap-prerequisites DEPLOYMENT_ID=<r24-id>` as an append-only legacy
  amendment: it shows and separately approves the exact additive grant, chains the amendment to the
  original result and current clean pushed operator source, verifies the least-privilege posture,
  and proves removal of temporary Data API/elevated-identity access. It does not create a new
  Deployment Intent, image, Terraform apply, handoff, or registration. The then-planned successor
  behavior installed the schema-version read during migration and recorded the proof in migration
  readback. The standalone initial-owner design below supersedes both that plan and the amendment
  path; this paragraph is historical evidence rather than a current operator procedure; and
- the first amendment operation (`001-owner-bootstrap-schema-version-read`) failed safely with
  PostgreSQL `permission denied for table schema_migrations`. Cloud SQL readback confirmed that the
  temporary operator was a `cloudsqlsuperuser` member but neither the table owner nor a member of
  the owning Finance migration role. Cleanup succeeded: the Data API returned to
  `DISALLOW_DATA_API` and the temporary `CLOUD_IAM_USER` was absent. Successor amendment
  `002-owner-bootstrap-schema-version-read-as-migration-owner` is separately approved and chained
  to `001`; it creates the temporary identity with both database roles, verifies both memberships,
  executes the exact grant after `SET ROLE` to the migration owner, and proves deletion of that
  identity and Data API disablement. Normal output remains bounded, while `FA_DEBUG=1` may expose
  the failed embedded database-status object as explicitly labeled unsanitized development output;
  and
- infrastructure formatting, lint, strict typing, and all 215 tests passed; backend formatting,
  lint, strict typing, and 578 tests passed with 10 documented skips and 4 deselections, including
  all 15 focused Finance-only Candidate workflow tests. No owner-bootstrap job, secret version,
  browser ceremony, Principal creation, Platform mutation, or Finance operator-record write
  occurred.

Standalone initial-owner correction on 2026-12-04:

- the deployment-bound job and amendment narrative immediately above is retained only as failed
  historical evidence. It is superseded by ADR-034 and is not an operator procedure;
- `make bootstrap-owner` now has no `DEPLOYMENT_ID`, prior Finance transaction, Platform output,
  or App Platform task. It validates `.env/.gcp.env`, the active gcloud identity, live Finance
  backend posture, migrated schema v6, the existing singleton bootstrap row, and the empty
  Principal store;
- after two explicit approvals it temporarily enables the Cloud SQL Data API, creates the active
  operator as an IAM database user with `cloudsqlsuperuser` and Finance migration-role membership,
  arms only the digest of a ten-minute challenge, opens Platform logout/login, and reads bounded
  consumed-owner state. A `finally` cleanup clears the attempt's unconsumed challenge, removes the
  temporary IAM database user, and disables the Data API;
- the existing `principal_bootstrap_state` row is required and does not conflict. A valid consumed
  row returns an idempotent unchanged result; an invalid consumed row, populated store, or unrelated
  unexpired challenge refuses. A later backend deployment does not reopen ownership;
- standalone mode-0600 approval/result records live below
  `.operator-records/staging/owner-bootstrap/<operation-id>/` and contain no raw challenge,
  assertion, issuer, subject, email, session material, or provider payload; and
- future foundations no longer provision the bootstrap job, service account, Cloud SQL IAM user,
  or challenge secret. r24's existing eight resources are residual managed state until one exact
  successor-foundation plan retires the complete set after dedicated plan/apply approvals and
  verifies state absence. No partial or unrelated deletion is accepted, no prior deployment or
  registration artifact is a bootstrap input, and later foundations do not repeat the transition;
  and
- `make app-platform-infrastructure-check` passed with 208 infrastructure-package tests, all six
  current M12 Terraform roots valid, the 56-resource foundation and seven-resource attachment
  plans passing policy, and 86 scoped backend tests. The retained M11 staging root also validated
  against the changed shared job module from an isolated backend-disabled Terraform data directory.
  `make verify` passed with backend formatting/lint/typing and 574 tests (10 documented skips and
  4 deselections), frontend formatting/lint/typing, 73 tests and production build, and
  infrastructure formatting/lint/typing plus 208 tests. Vite retained its non-failing third-party
  `use no memo` warning. No GCP mutation, browser ceremony, Principal creation, or operator-record
  write occurred during implementation verification.

Legacy owner-bootstrap retirement recovery correction on 2026-12-04:

- r26's separately approved complete retirement plan partially applied six deletes, then Cloud SQL
  correctly refused to delete `finance-owner-bootstrap` because the former privilege workflow had
  left direct database/schema/table dependencies on that PostgreSQL role. Terraform consequently
  invalidated the saved plan after its state serial advanced; retrying that exact plan was neither
  valid nor attempted again;
- live read-only Terraform and Cloud SQL inventory bounded the residual state to the exact
  `finance-owner-bootstrap` service account and Cloud SQL IAM user. A fresh read-only recovery plan
  contains only those two deletes, the three already reviewed operator-job updates, and 30 no-ops;
- successor apply now temporarily gives the authenticated operator the cloud administrator,
  migration-owner, and legacy database-role memberships, refuses object ownership or dependencies
  in another database, removes the obsolete grants and per-database role settings, verifies zero
  remaining dependency/settings rows, and removes the temporary IAM database user plus Data API
  access before Terraform runs;
- the composite layer task forwards both the distinct plan-retirement approval and pre-apply
  database cleanup. Plan policy accepts only the complete exact initial set or an exact
  identity-validated surviving subset after a non-atomic provider apply; unrelated deletes,
  creates, replacements, unsafe updates, and identity drift remain refused; and
- the read-only live recovery plan passed policy as
  `{create: 0, delete: 2, no-op: 30, update: 3}`. No recovery SQL or Terraform apply occurred while
  implementing or validating this correction.

Migration-readback contract correction on 2026-12-04:

- Candidate r27's newly produced version-1 migration readback retained the obsolete
  `owner_bootstrap_schema_version_read_granted=true` proof even though attachment resolution used
  the current closed readback model and correctly rejected the extra field;
- migration production and attachment resolution now share `FinanceMigrationReadback` as their
  single closed contract. New readbacks omit the retired proof. Existing version-1 readbacks accept
  only its historical literal `true` value for replay and normalize it away; `false` and unrelated
  extra fields remain invalid; and
- the exact persisted r27 migration readback and the complete local r27 attachment-resolution build
  passed after the correction. `make app-platform-infrastructure-check` passed with 215
  infrastructure tests, all current Terraform roots and both plan-policy checks, and 86 scoped
  backend tests. `make verify` passed with 574 backend tests (10 skipped and 4 deselected), 73
  frontend tests and production build, and 215 infrastructure tests. The existing non-failing Vite
  `use no memo` warning remained. No migration, provider mutation, or operator-record write
  occurred.

Owner-bootstrap protocol-v2 correction on 2026-12-04:

- Candidate r28 (`20261205T013614Z-d21b3470e60a-r28`, source `d21b347`) deployed and registered
  successfully. Its first standalone owner-bootstrap attempt accepted the valid challenge and
  returned `303`, but the clean follow-up GET returned `409 OWNER_BOOTSTRAP_CHALLENGE_REQUIRED`.
  No Principal or successful bootstrap record was created;
- bounded live readback after the interrupted poll proved the temporary operator IAM database user
  absent but the Cloud SQL Data API still enabled. The captured traceback showed the first
  interrupt entering `finally` cleanup and a later interruption while Data API disablement was in
  progress. Default Uvicorn access output also recorded the query-bearing request, violating the
  least-data challenge contract;
- protocol v2 makes the independently verified authenticated GET consume the one-use challenge and
  create the owner atomically. It has no application-cookie exchange or second browser confirmation,
  and the backend container disables Uvicorn access logs while retaining Finance's query-free
  structured request log. A required live environment marker prevents the corrected operator from
  running against r28;
- polling now occurs every three seconds, prints ordinary progress every ten checks, and stops when
  the ten-minute challenge expires. Successful login should normally be observed on the next one or
  two checks. An interrupt tells the operator to wait for cleanup before returning to the shell;
- a successor run reuses Data API access or the exact active-operator IAM database user whenever
  present. It creates only a missing prerequisite, re-verifies the complete capability, removes
  both on every exit, and appends cleanup evidence to the current attempt after verified cleanup.
  A matching incomplete prior operation receives additional recovery evidence but is not required
  to authorize reuse; and
- focused infrastructure owner-bootstrap/operator-record tests passed (28), and focused backend
  identity, Principal, deployment-contract, and container-policy tests passed (55). The full
  infrastructure gate passed with 223 tests plus all Terraform validations; `make verify` passed
  with 574 backend tests, 10 skipped managed/external cases, 4 deselected tests, 73 frontend tests,
  and the same 223 infrastructure tests. A new clean, pushed Candidate revision, deployment,
  registration, and owner-bootstrap run are required; r28 cannot inherit this correction.

Shared temporary-database-capability correction on 2026-12-04:

- Candidate r29 (`20261205T023810Z-ae1c9447385f-r29`, source `ae1c944`) reused the already-applied
  bootstrap, delivery, foundation, image, and knowledge stages, but
  `app-platform-database-privileges` refused during `initial-posture` because Cloud SQL still
  reported `ALLOW_DATA_API`. Its transaction had no database-privilege operation or result record;
- the initial-absence condition was unnecessary. Both database privileges and owner bootstrap now
  use the same provider seam: reuse enabled Data API access and the exact active-operator
  `CLOUD_IAM_USER`, create only a missing component, verify the operation-specific role set, and
  replace an exact user that lacks that role set. The existing mandatory `finally` cleanup removes
  the exact user plus Data API access;
- a partial database-privilege operation no longer removes surviving capability before retrying.
  It reuses it and repeats the reviewed policy/readback transaction. If cleanup is interrupted, the
  next run repeats the same discovery, reuse, verification, and cleanup sequence;
- verified database-privilege cleanup appends recovery evidence to a matching incomplete
  owner-bootstrap operation when one exists, but neither workflow requires prior local ownership
  evidence before reusing the bounded temporary provider posture; and
- the focused red test initially failed because no shared reuse seam existed. The settled provider
  matrix and exact r29 CLI regression passed five cases covering Data API-only, user-only, both,
  invalid-role replacement, and a new operation over `ALLOW_DATA_API` without another enable call;
- `make app-platform-infrastructure-check` passed with 228 infrastructure tests, all Terraform
  validations and plan-policy checks, and 86 scoped backend tests. `make verify` passed with 574
  backend tests, 10 skipped managed/external cases, 4 deselected tests, 73 frontend tests plus the
  production build, and the same 228 infrastructure tests; and
- the change requires a clean pushed successor Candidate because r29 remains bound to source
  `ae1c944`.

Backend protocol-marker startup correction on 2026-12-04:

- Candidate r30 (`20261205T032039Z-fbf1c9fadbee-r30`, source `fbf1c9f`) completed the corrected
  database-privilege path and reached attachment apply. Cloud Run revision
  `finance-backend-00008-997` failed its startup probe before Uvicorn started;
- exact revision status reported `HealthCheckContainerError`. Bounded redacted logs proved the
  Cloud SQL Proxy was listening and isolated a Pydantic `Settings` validation failure: Cloud Run
  supplied `AIFA_OWNER_BOOTSTRAP_PROTOCOL_VERSION="2"`, while Finance modeled it as integer
  `Literal[2]`;
- the exact local environment-loading reproduction failed with the same literal error. The runtime
  contract now models the marker as string `Literal["2"]`, matching Terraform, Cloud Run, and the
  operator's live environment readback without weakening the exact-version check; and
- the isolated environment-loading loop and focused regression passed after the correction; 63
  focused runtime, delivery, and identity tests passed with backend lint and typing;
- `make app-platform-infrastructure-check` passed with 228 infrastructure tests, all Terraform
  validations and plan-policy checks, and 87 scoped backend tests. `make verify` passed with 575
  backend tests, 10 skipped managed/external cases, 4 deselected tests, 73 frontend tests plus the
  production build, and the same 228 infrastructure tests; and
- r30 cannot inherit changed source, so the corrected runtime requires a clean pushed successor
  Candidate.

External interface limitation discovered during this continuation: App Platform `main` contains
the accepted reviewed-generation rollback lifecycle and test coverage, and exposes registration
and detachment, but its public operator Make/CLI command registry does not expose a
whole-generation rollback/restoration operation for application adoption. Finance does not invoke
an internal Platform module or accept a handwritten assertion in its place. The separate Candidate
qualification flow therefore refuses an arbitrary evidence file and requires exact
Platform-produced rollback/restoration evidence. This limitation does not block Finance handoff
preparation or the Platform-owned registration stages; it does block Slice 4 exit.

Slice 4 exits only when the exact pushed Candidate SHA has a private immutable transaction with
reviewed applies and readbacks; both live targets are atomically registered; the owner bootstrap,
credential-free EVAL-21 groups, complete-generation rollback, and restoration pass at the staging
route; and both repositories retain mutually consistent Candidate evidence. No live-provider
credential or ordinary-user Finance access is part of this gate.

### Slice 5 — owner-only live-provider staging Candidate

Branch: `feat/platform-adoption-qualification`

Use the exact Slice 4 Candidate SHA and owner Principal. Revalidate current account rights and
budgets, create a separate immutable live-provider activation record, inject only positive numeric
Finance Secret Manager versions, reconcile/register the complete attachment successor when its
runtime posture changes, and qualify the owner-only model, market, and news journeys at the same
staging route. Retain separate least-data live-provider evidence and prove restoration to the
credential-free profile. Any source change returns to Slice 4. Only an exact SHA that passed both
Slice 4 and Slice 5 may proceed toward `main`; neither result is staging Release Qualification.

### Slice 6 — Accepted Source staging evidence

Branch: `evidence/platform-staging-adoption`

From the distinct exact accepted Finance `main` revision, reconcile the targets to
`environment=staging`, publish a new monotonic complete request, and first repeat the owner
credential-free gate. Then separately activate and qualify the owner-only live-provider profile
against the same `main` SHA and prove the reviewed profile transition/rollback. Create the evidence
branch only after both main-revision runs complete. Record separate results with exact Finance and
platform revisions, bundle/request/target/image/profile digests, generation, results, failures,
warnings, skips, and limitations. The evidence-branch SHA is not release-qualified and cannot
substitute for the recorded `main` SHA. Slice 6 cannot exit without both records. No implementation
changes are permitted.

## Acceptance and evidence

M12 is complete only when EVAL-21 passes for Accepted Source staging with:

- one complete atomically active `web`/`api` generation and successful longest-mount routing;
- independent identity verification and Finance authorization at both targets;
- a retained, reread owner Principal with exact login/bootstrap provenance and denial of
  unknown/disabled identities;
- exact project/network/audience/IAM/readiness posture and denied direct origin;
- product parity for browser, REST, SSE, uploads, Assistant, Portfolio, Market, Goal, History,
  Inspector, accessibility, telemetry, and cleanup;
- fresh ready Finance/Tax collections, a passing credential-free profile, and a separate passing
  owner-only live-provider profile with current rights/budget/readiness evidence;
- explicit transition and rollback between the two mutually exclusive profiles without claiming
  simultaneous mixed-mode or ordinary-user access;
- whole-generation and application rollback/restoration plus active-registration destruction
  refusal; and
- revision-scoped, secret-free EVAL-21 and AP-EVAL-M9-10 evidence.

Production activation, broader users/provider rights, backup/PITR/HA/SLO hardening, and old-project
cleanup remain outside M12.
