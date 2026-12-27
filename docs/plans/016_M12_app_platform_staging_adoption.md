# M12 — App Platform staging adoption

Sequence: `016`

[Implementation plan index](../04_implementation_plan.md) · Previous deployment track:
[M11](015_M11_iap_protected_gcp_private_multi_user_deployment.md) · Next:
[M13](017_M13_app_platform_production_activation.md)

Status: **Complete — Work-Items M12-W0 through M12-W6 passed. Candidate r35
(`20261205T070416Z-ab52a1bfca82-r35`, source
`ab52a1bfca82e6119ca3ecac3f9654f9431e5677`) remains the exact owner-only credential-free staging
baseline, and Candidate r42 (`20261208T012152Z-8b6a26586457-r42`, source
`8b6a2658645700f6825c9b744464c1c71c3db680`) remains the exact owner-only live-provider staging
baseline. Release r44 (`20261208T220513Z-1781e071ae32-r44`) independently qualified accepted
Finance `main` source `1781e071ae32f67e479e8c46bc8bf4f1add4f61d` against accepted and qualified
App Platform source `1a1aa06204e70b9493821d07d6d94bd64f553696` and registration generation 32
(`app-platform-edge-g32-f39a3b31a70b`). All 20 required live Release outcomes and cleanup passed
with no failures, warnings, or skips. Live remains the desired staging profile. This
qualification-neutral documentation descendant does not inherit the r35, r42, or r44 result.
Production activation remains separately gated by M13, and App Platform whole-generation
rollback/restoration remains separately gated by M13.1.**

Scope: PR-018; QR-001–QR-015; ADR-024, ADR-025, ADR-031, ADR-032, ADR-033, ADR-034,
ADR-035, ADR-036; EVAL-21

Planning follow-up (2026-12-21): the formerly combined M14 plan was split without changing M12's
qualified results. M13.1 now owns App Platform whole-generation rollback/restoration qualification,
and M14 independently owns only former-project residual cleanup. M12 completion makes M14
dependency-ready; M13 and M13.1 neither gate nor authorize it. Dated M12 Work-Item and delivery
records below retain their original M14 wording as historical evidence; the current status and
successor plans control future work.

## Outcome

Adopt Finance Assistant at `https://apps-staging.comfforts.com/finance_assistant` as one restricted,
Registered Application with required Identity Delivery and one complete attachment set. M12 used
`unlisted` catalogue visibility. Subsequent handoffs follow
[ADR-031](../adr/0031-app-platform-shared-edge-adoption.md).

| Attachment | Finance-owned Cloud Run service | Mount | Forwarding |
|---|---|---|---|
| Root `web` | `finance-frontend` | `/` | `preserve` |
| Additional `api` | `finance-backend` | `/api` | `strip_application_prefix` |

Finance provisions and owns both workloads and all Application State in a new Finance-owned GCP
project. App Platform owns shared login/session/member admission, Shared Edge routing, the Shared VPC
host and project connection, registration/generation lifecycle, and Platform State. App Platform
validates and routes to the targets; it does not create, update, scale, secure, deploy, destroy, or
roll back them.

M12 is owner-only. M12-W4 qualified the one-time deterministic `credential_free` pre-live
Candidate. M12-W5 installs the durable Live Provider Capability, deploys and registers a complete
owner-only `live` Application Release, and qualifies the model, market, news, and product journeys.
That release may select a successor source and must reference a successful registered and validated
credential-free predecessor activation; it does not inherit predecessor qualification. Successful
M12-W5 leaves live capability installed and `live` as the desired staging profile. M12-W6 runs one
live-enabled staging Release Qualification from an accepted `main` revision and does not repeat or
restore credential-free. M12 does not attempt request-time profile fallback, admit additional
Finance Principals, implement the future market-data Feature Entitlement, activate production DNS,
claim production readiness, migrate former Principal-owned data, or authorize former-project
cleanup.

A Qualification-neutral Documentation Change may record a completed M12 qualification without
changing its exact result. The descendant documentation revision is not qualified and cannot alter
the historical evidence or evaluated runtime, but it does not prevent a later staging operation
from selecting a successor source. Every deployment and qualification binds its own exact source,
profile, artifacts, registration, and capability posture without inheriting or invalidating a
predecessor result.

The owner accepted this staging-successor and profile-lifecycle clarification after r35 qualified.
It changes no r35 input, required outcome, runtime behavior, security control, or machine result;
r35 remains truthful M12-W4 evidence rather than mandatory M12-W5 source authority.

## Dependencies and entry decisions

Before M12-W1 begins, this authority must pass the required checks and be accepted into the
protected `feat/app-platform-migration` integration branch. M12-W0 requires no App Platform source,
plan, selection, registration, deployment, or infrastructure change. The current accepted platform
interfaces and qualification evidence are external inputs that Finance implements against.

M12-W3 explicitly authorizes the bounded `make gcp-project-bootstrap` external operation after:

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

M12-W4 additionally authorizes Finance-owned repair of the prerequisites that must exist before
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
   the ADR-035 topology before an apply or Candidate deployment; M12-W3 credential-free evidence
   selects the design but does not assert those external prerequisites;
4. the owner must select the fresh Qdrant destination and approve the catalogue summary;
5. Finance and App Platform must agree on the least-data detachment evidence accepted by Finance
   destructive guards; and
6. frontend verifying-runtime dependencies, exact platform contract digests, and minimum
   predecessor retention must be reviewed.

Missing or stale inputs block external work. They do not block credential-free contract,
identity, policy, or Terraform-prototype implementation.

Before M12-W5 live-provider activation, the owner must additionally select the exact supported
live model mode and model, market provider, and news provider accounts; re-confirm current terms,
display/retention rights, request and cost limits, and outbound-data minimization; and place
positive numeric secret versions in Finance-owned Secret Manager through a separately approved
activation path. Historical M11 provider evidence is design input only and does not qualify the new
project, App Platform route, selected source, secrets, or current account rights. M12-W5 may start
only after an immutable successful credential-free predecessor activation record is readable, its
recorded source revision exists, and its registration and validation passed. Predecessor
qualification and source-revision equality are not required. The live successor must itself pass
registration and validation before qualification. A live selection requires every configured model,
market, and news provider input; missing or mixed live configuration is an error and never selects
credential-free automatically.

For M12-W6, Finance requires an accepted and qualified Platform source through the Platform
Integration Bundle, but Finance Application Release qualification does not exercise App Platform
whole-generation rollback/restoration. Candidate and Release qualification continue to prove
activation, failure isolation, and destruction refusal without mutating the active generation.
M13.1 owns the later canonical `platform-qualify` lifecycle exercise and accepted
`qualification-evidence.v1`; that result does not retroactively qualify M12.

The r42-tested target-audience readback and project-IAM corrections remain unmerged from App
Platform `docs/edge-hardening-backlog`. Those corrections are Release-relevant independently of
rollback, so M12-W6 external execution still stops until equivalent changes merge into App
Platform `main` and both repositories select clean current Accepted Source revisions.

The preliminary former-project inventory and draft cleanup manifest committed with this authority
are M12 supporting documents only. They record a reviewable future cleanup boundary, do not start
M14, and must be refreshed when M14 execution begins before any action can be proposed or approved.

## Identity and access contract

- The App Platform route uses `restricted` admission and required Identity Delivery.
- Platform Membership is coarse route admission only. Finance retains Principal provisioning,
  owner/viewer roles, disabled status, and resource authorization. M12 through M14, including
  M13.1, restrict
  membership to the intended owner and additionally require the retained active Finance owner
  Principal. The current product has no Feature Entitlement or feature-hiding behavior; the owner
  receives the complete implemented feature set in live mode. A future Finance permission may gate
  only market-data-backed features without changing the deployed live profile. Model and news
  providers are not governed by that future permission.
- The Shared Edge replaces visitor-controlled identity input with a short-lived application-bound
  assertion. Both attachments independently verify it using the exact issuer, audience, time,
  algorithm, contract-version, key, and JWKS rules in ADR-032.
- The frontend is a verifying runtime; static Nginx alone is not a valid protected attachment.
- After App Platform activates the candidate route, Finance may run
  `make app-platform-registration-verify` against durable artifacts that remain in the App
  Platform repository. The command is read-only with respect to Platform and cloud state and
  idempotently creates or reuses the Finance-owned
  `records/application-activation.v1.json`; it is not an owner-bootstrap prerequisite.
  `make bootstrap-owner` independently obtains a temporary operator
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
read-only Platform-validation step that appends or reuses the bounded Finance Application
Activation Record, and separately runs
`make bootstrap-owner` to complete the standalone logout/login journey against deployed Finance
state. Neither operation mutates or copies Platform-owned artifacts; only registration verification
may write the closed Finance-owned activation result,
and owner bootstrap does not depend on the registration-verification result. Both must succeed
before the credential-free layer of EVAL-21 can pass. The exact route
`https://apps-staging.comfforts.com/finance_assistant` must be owner-accessible with both mounts,
real Platform login/session/membership, assertion/JWKS verification, Shared VPC and caller IAM,
longest-mount routing, direct-origin denial, product journeys, failure isolation, complete-
generation activation, and invalid-target refusal. Model and data-provider modes remain
`credential_free` and no live provider secret is present. This is the M12-W4 exit gate.

After this gate passes, a Qualification-neutral Documentation Change may update the delivery record,
milestone dashboard, links, or non-executable prose. It does not become a Candidate Source, inherit
the result, or change the exact source bound to that historical result. M12-W5 may independently
select a clean successor source under its own activation, registration, validation, and
qualification rules.

The explicit operator handoff is:

```sh
make app-platform-registration-verify \
  DEPLOYMENT_ID=<candidate-deployment-id> \
  APPS_PLATFORM_REPOSITORY=<absolute-app-platform-checkout>
make bootstrap-owner
```

The first command performs no provider, network, registration, generation, or copy operation. It
verifies the exact Finance request, current handoff family, attachment bundle, registration intent,
registration record, compiled generation, provider readback, and stable active generation directly
from durable App Platform-owned state, then creates or exactly reuses the mode-0600 Finance
Application Activation Record through the shared closed schema. The two commands are independent
after the candidate route is active; the displayed ordering is convenient, not a bootstrap
dependency.

### Live Provider Capability Candidate Qualification

M12-W5 may select a successor source at the same staging route. A separate immutable capability
activation record selects the reviewed model, market, and news providers, current rights and
budgets, positive Secret Manager versions, IAM, adapter configuration, and outbound-data policy.
It names and digest-binds an immutable successful credential-free predecessor activation whose
recorded source revision exists and whose registration and validation passed; predecessor
qualification and source-revision equality are not required. It never edits the predecessor
Deployment Intent or places a credential in an environment file, Terraform plan/state, handoff,
evidence, or operator output.

Finance reconciles both services as one complete live-enabled Application Release. App Platform
validates and atomically registers the complete set, Finance validates the resulting registration,
and only then may the owner run the provider-specific readiness and critical product journeys.
Evidence records measured model usage, market provenance, news attribution,
rights/budget/readiness results, owner-only admission, and direct-origin denial without prompts,
provider payloads, application values, or secrets. A dirty execution may run the same journey
diagnostically but persists no qualification result and cannot satisfy a Candidate baseline.
Successful Candidate qualification leaves the Live Provider Capability installed and `live` as
the desired staging profile. The result is bound to its exact source and capability posture and is
not staging Release Qualification.

### Accepted Source Qualification

After live Candidate qualification merges, the `main` result is a distinct Accepted Source with no
inherited release claim. Finance selects one clean `main` source whose Application Release requires
the qualified Live Provider Capability, reconciles both targets to `environment=staging`, and emits
a monotonic complete request. Finance then runs one live-enabled staging Release gate. It does not
redeploy or requalify credential-free and does not run App Platform whole-generation
rollback/restoration. Staging adoption is established only when that exact live Release result and
current capability readback pass.

## Integration-branch workflow

The protected integration branch is `feat/app-platform-migration`.

1. `docs/app-platform-adoption-authority` targets the integration branch.
2. Required checks and review pass, the authority revision merges into the protected integration
   branch, and M12-W0 exits without a deployment, registration, or cloud mutation.
3. Work-Items M12-W1 through M12-W5 start sequentially from the latest clean integration branch
   and target it by pull request; each preceding Work-Item merges before the next branch is created.
4. M12-W4 freezes one exact clean, committed, pushed non-`main` revision after Compatibility
   Qualification and runs the credential-free Candidate deployment and joint route gate. A later
   source revision does not inherit or invalidate that historical result. A pull request's base
   branch does not make its head revision Accepted Source or release-qualified.
5. M12-W5 may select a successor source. It requires a successful registered and validated
   credential-free predecessor activation, installs the complete Live Provider Capability,
   registers and validates the live-enabled successor, and then qualifies it. Predecessor
   qualification and SHA equality are not required. A dirty execution may run the journey but
   persists no qualification result.
6. Only after the selected live-enabled Candidate passes may its pull request merge to `main`.
   The merge and main ruleset produce a distinct Accepted Source identity; Candidate evidence does
   not qualify it for release. Candidate evidence is never release evidence.
7. M12-W6 selects clean current Accepted Source revisions in both repositories, creates and
   registers the live Finance Release transaction, and runs its owner-only live staging Release
   Qualification from the selected clean Finance `main` revision—not from a documentation or
   evidence branch. An evidence-only branch may record that result. Its branch SHA is not
   release-qualified. A defect requires a successor result; it does not rewrite earlier evidence.
   M12 exits only when the live Release record is accepted on `main`. App Platform
   whole-generation rollback/restoration qualification remains a separate M14 operation.

## Ordered Finance Work-Items

### M12-W0 — authority and destination decisions

Branch: `docs/app-platform-adoption-authority`

Adopt PR-018, ADR-031 through ADR-033, M12 through M14, and EVAL-21; preserve M11 as historical
truth; establish the access, ownership, staging, production, and cleanup boundaries; and record the
remaining entry decisions above. Exit requires this authority to pass required checks and merge into
the protected integration branch. It requires no App Platform repository change, registration,
deployment, cleanup, or cloud mutation.

### M12-W1 — handoff contracts and lifecycle guards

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

### M12-W2 — Platform Identity and empty-store Principal

Branch: `feat/platform-identity-bootstrap`

Authority: PR-018; ADR-032 and ADR-034; credential-free Compatibility Qualification.

#### Outcome and boundary

Status: **complete on the protected integration branch**.

M12-W2 established independent Platform Identity verification at both Finance attachments and the
Application Principal schema/lifecycle required for an empty new store. It delivered the
application-owned challenge and atomic owner-creation seam later orchestrated by the standalone
ADR-034 M12-W4 operator flow; it did not deploy a target, activate a route, contact live Platform
keys, or create a live owner.

#### Delivered identity and Principal model

| Capability | Settled behavior |
|---|---|
| Assertion verification | One shared Version 2 ES256 verifier requires exact issuer/audience, positive restricted membership, time/lifetime/skew, canonical JWS, bounded same-origin JWKS, a 15-minute cache, and one unknown-key refresh. |
| Independent targets | Backend verification and a non-root frontend ASGI verifier run before API, React shell, or asset service. The frontend retains an unauthenticated health probe and never converts a missed API route into SPA fallback. |
| Principal schema v6 | Optional display email is metadata; immutable issuer/subject is identity. The schema records durable bootstrap method/bundle/version provenance, performs atomic empty-store owner creation, refuses bootstrap reopening after populated legacy-store upgrade, resolves ordinary runtime requests without creation, and exposes a separate later-Principal provisioning seam. |
| Browser and contract integration | Application-access v2 and pinned Verified Identity Context v2 contracts, App Platform logout UI, nullable browser display metadata, and runtime/container policy are aligned. |
| Negative matrix | Covers malformed/non-canonical assertions, invalid signatures, wrong issuer/audience/version/membership/time/lifetime, unavailable or rotating keys, missing identity, unknown/disabled Principals, wrong/expired challenges, concurrent bootstrap, replay, populated-store refusal, and provisioning collision. |

#### Exit evidence and delivery notes

Evidence recorded on 2026-11-30:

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

Recovery and warnings:

- The first concurrent frontend check stopped before project scripts because pnpm found a stale
  modules layout, lacked sandbox registry metadata, and could not perform an interactive purge.
  Frozen-lockfile non-interactive recovery reported the workspace current; all frontend gates then
  passed serially.
- That recovery exposed an inherited backend declaration/`uv.lock` mismatch. The lock was
  synchronized, `uv lock --check` passed, and the backend image installed the declared versions.
- The existing third-party `react-compiler-runtime` `"use no memo"` bundler warning and the public
  FastEmbed warm-up's unauthenticated Hugging Face rate-limit warning remained non-failing; neither
  required a credential.

Security and privacy impact: both attachments fail closed independently with generic client errors;
the frontend is no longer an unauthenticated static origin. Email is excluded from the identity and
authorization key. JWKS retrieval is HTTPS-only, same-origin, redirect-free, streamed, and bounded.
No assertion, key, Principal subject, credential, or user data enters contracts or image
configuration. The bootstrap route validates the one-use cookie challenge's exact URL-safe shape
before construction and revalidates its pending digest. Visitor traffic cannot create an owner,
successful or populated-store bootstrap cannot reopen, and Platform Membership is never cached as
Finance authority.

Retained limitations: this evidence is Compatibility Qualification only. Project selection,
live-key rotation, visitor-header replacement, deployment, Shared Edge registration, direct-origin
denial, the M12-W4 standalone `bootstrap-owner` ceremony, later-login owner resolution, retained
Principal readback, and Candidate/Accepted Source evidence remained later gates. M12-W3 was the
next permitted work and was limited to the Finance-owned project foundation and its entry decisions.

### M12-W3 — new-project foundation

Branch: `feat/platform-project-foundation`

Authority: PR-018; ADR-033 and ADR-035; credential-free Compatibility Qualification.

#### Outcome and boundary

Status: **complete on the protected integration branch at revision `6aa98b2`**.

M12-W3 made the Finance-owned project foundation reproducible and project-parameterized. Its
reviewed credential-free plan contains only Finance resources, and ADR-035 selects and structurally
validates the private-connectivity topology. The Work-Item authorized one optional, bounded project
creation/repair operation. No real project is required as M12-W3 completion evidence.

At exit, no Terraform apply is required; no Cloud Run attachment is deployed; no App Platform
registration exists; no DNS/OAuth or former-project cleanup operation occurs; and no Platform State
mutation is permitted. The historical M11 VPC/IAP roots cannot qualify as the ADR-033/ADR-035
foundation.

#### Project operator contract

| Interface | Settled behavior |
|---|---|
| Project inputs | `FA_GCP_PROJECT_ID` and the provider-assigned `FA_GCP_PROJECT_NUMBER` are mandatory where applicable. Strict Git-ignored `.env/.gcp.env` values fill missing process values; explicit exports, including empty values, take precedence. Active paths contain no former-project default. |
| `gcp-project-bootstrap-check` | After approval, reads the authenticated `gcloud` identity and selected parent, billing, and readable project posture without mutation; reports `Create`, `Repair`, or no change. Global ID availability and parent-level create permission remain unproven until an approved create attempt. |
| `gcp-project-bootstrap` | After a second scope confirmation, creates or repairs only the exact project, selected organization/folder parent, billing link, and minimum bootstrap APIs, then returns the Google-assigned project number. An initial run may omit that number; the result must be recorded or exported and pass `gcp-project-check` before later infrastructure work. |
| `gcp-project-check` | Verifies the operator-supplied project ID/number, parent, billing, and minimum services. The shared adapter rejects missing, malformed, inactive, or mismatched identity without reading or changing the active `gcloud` project. |
| Privacy and recovery | Prompts and JSON redact billing identifiers, display names, and provider state. Inaccessible-versus-unused project IDs remain explicitly unconfirmed until creation. Provider failures return bounded recovery detail; a billing-link quota failure preserves the project for idempotent `Repair`. |

The bootstrap authority creates no Terraform state bucket, WIF identity, registry, service account,
secret, database, VPC, App Platform connection, route, attachment, or registration. Running the
three project targets during M12-W3 was permitted behind their approvals, but none was an exit
requirement.

#### Foundation and connectivity model

ADR-035 selects a Finance-owned manual Cloud SQL Private Service Connect endpoint and private DNS
zone bound cross-project to exact Shared VPC network/subnet references from a digest-validated
Platform Integration Bundle. Cloud SQL has no public IPv4, requires `ENCRYPTED_ONLY`, and
allow-lists only the Finance project. Finance declares no VPC, subnet, peering,
private-services-access connection, service connection policy, public DNS record, or Platform
resource. Direct VPC egress and the Cloud SQL Auth Proxy PSC path are explicit; TLS protects and
verifies the proxy-to-database leg, while `sslmode=disable` is local application-to-proxy loopback
only. A later apply still requires live service-project association and least-privilege subnet/DNS
grants.

| Delivered interface | Responsibility |
|---|---|
| `app-platform-bootstrap/` | Protected staging Terraform-state bucket only. |
| `environments/app-platform-staging-foundation/` | Finance APIs, immutable registry, staging WIF, service identities/IAM, budget, secret metadata, Cloud SQL, PSC/private DNS, and migration/qualification/retention jobs in isolated foundation state. |
| `qualification/app-platform-foundation-plan/` | Backend-free, refresh-disabled credential-free state-plus-foundation plan qualification. |
| `contracts/deployment/app-platform-foundation.v1.json` | Pinned foundation policy; the historical M12-W3 plan contained 56 resources, while the current M12-W5 policy contains 59 after adding three durable live-provider secret-metadata containers without a payload, version, runtime binding, or runtime IAM grant. |
| Bundle adapter and `app-platform-foundation-check` | Validate bundle-to-Terraform expansion using temporary provider data and retain only a secret-free review summary. |
| Infrastructure gates | `app-platform-infrastructure-check` owns current M12 roots/contracts; `historical-infrastructure-check` preserves M11 regression coverage; `infrastructure-check` aggregates them without making M11 part of M12. CI keeps current and historical Terraform validation separate. |

Static policy rejects non-Finance projects, arbitrary Platform references, Cloud Run services owned
by a later Work-Item, destructive actions, public or non-TLS Cloud SQL, topology drift, and resource
drift.

#### Exit evidence and retained limitations

Evidence recorded on 2026-12-01:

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

The retained record,
`backend/artifacts/release/deployment/app-platform-foundation-plan.synthetic.v1.json`, contains only
synthetic non-secret inputs and plan-policy results. It is not live project/bootstrap, permission,
quota, apply, connectivity, attachment, registration, Candidate, or Accepted Source evidence. No
credential, expanded variable file, binary plan, provider state, secret payload, billing identifier,
assertion, or user data is retained. Live cross-project IAM, Qdrant release/selection, destination
values, detachment mapping, and Candidate inputs remain later external-operation gates rather than
reopening M12-W3.

### M12-W4 — credential-free live staging Candidate

Branch: `feat/platform-application-attachments`

Authority: PR-018; ADR-024, ADR-025, ADR-031–ADR-035; EVAL-21-01 through EVAL-21-08 as
assigned to Candidate qualification.

#### Outcome and boundary

Qualify one exact clean, committed, pushed non-`main` Finance revision as the owner-only
`credential_free` staging Candidate at
`https://apps-staging.comfforts.com/finance_assistant`. The complete result must bind:

- one immutable Finance transaction with reviewed `bootstrap`, `delivery`, `foundation`, and
  `attachments` applies and provider readbacks;
- the exact backend/frontend image digests, fresh Finance/Tax knowledge, schema-v6 migration, and
  complete `web`/`api` target set;
- one Finance Application Handoff Request and the matching active App Platform generation;
- the retained active owner Principal created through the standalone ADR-034 ceremony; and
- the Candidate-applicable EVAL-21 registration, route, identity, origin, product, cleanup, and
  least-data evidence.

M12-W4 does not activate live providers, admit another Finance Principal, qualify an ordinary
Google account, exercise App Platform whole-generation rollback/restoration, establish Accepted
Source staging qualification, mutate DNS/OAuth, or clean the former project. M12-W5 owns the
live-provider Candidate and durable Live Provider Capability. M12-W6 does not depend on the
separate App Platform rollback/restoration interface or evidence contract assigned to M14.

#### Completion status

Status: **complete**.

Candidate r35 (`20261205T070416Z-ab52a1bfca82-r35`, source
`ab52a1bfca82e6119ca3ecac3f9654f9431e5677`, attachment revision 35) completed the Finance
transaction, atomic App Platform registration, read-only registration verification, and the
credential-free Candidate qualification at the staging route. Generation 30
(`app-platform-edge-g30-a4eac891e397`, digest
`sha256:a4eac891e39756fcbdc5431444a0c183172ad6db30f4aa7d43e4d273cb53e719`) remained active through
the run. The private immutable result was created at `2026-12-05T07:16:51.193145Z` and records all
14 required outcomes as passed, complete synthetic-state cleanup, and no failures, warnings, or
skips.

The latest standalone owner-bootstrap observation at `2026-12-05T07:21:41.988603Z` reread the
original active owner whose singleton was consumed at `2026-12-05T03:55:19.412751Z`. It did not
create or replace a Principal. It confirmed the App Platform authenticated-login method, active
owner role, consumed challenge, removed temporary IAM database user, disabled Cloud SQL Data API,
and absence of recorded secret payloads. The owner remains durable application state and is not
bound to a deployment transaction.

The operator reported one reliability limitation outside the immutable result: initial shell
loading sometimes required a manual browser refresh before the qualification journey continued.
The refreshed journey then passed. M12-W5 preserves the r35 result as historical evidence while
allowing a successor to improve the interaction; that successor receives no inherited
credential-free or live qualification claim.

#### Implemented operator and ownership model

| Capability | Canonical interface | Current invariant |
|---|---|---|
| Project selection and prerequisites | `.env/.gcp.env`, `gcp-project-check`, `enable-platform-connect` | Exact project ID/number and provider readback; minimum APIs and the normal Cloud Run service-agent role; no ambient `gcloud` project dependency |
| Application/infrastructure seam | `backend/src/ai_finance_assistant/platform_integration/` and `infrastructure/python/` | Closed digest-bound documents; neither package imports or reimplements the other |
| Deployment identity | `app-platform-deployment-intent` and `finance-deployment-operator-records.v1` | The newest compatible approved durable preflight result is displayed, approved, copied, and digest-bound with exact source, project, qualification kind, attachment revision, and credential-free or live profile; generated values remain records rather than environment variables |
| Source images | `app-platform-source-images-create`, `app-platform-images-publish` | Exact pushed revision, successful scan/attestation, digest-preserving Artifact Registry copy, and idempotent provider readback |
| Terraform reconciliation | `app-platform-layer-deploy` for `bootstrap`, `delivery`, `foundation`, and `attachments` | Private input, reviewed saved plan, separate apply approval, no replan, digest-bound output, exact replay or fail-closed drift handling |
| Finance asset preparation | `deploy-prepare-finance` | Images, foundation, knowledge, database privileges, migration, live-provider capability activation, attachment resolution/apply, and all-or-none target readback run in one resumable sequence; granular tasks remain available |
| Knowledge | `finance-knowledge-release` | Stable knowledge-artifact identity, same-project qualified reuse only after live readback, or full publish/evaluate/rollback/restore; release key revoked and destroyed before migration |
| Database privileges and schema | `app-platform-database-privileges`, `app-platform-migrate` | Temporary Data API/IAM capability is reused or created, behaviorally verified, and removed on every exit; schema handling consumes exact privilege evidence and writes v2 evidence for either an approved current-image read-only verification of compatible durable schema or the explicit idempotent migration job. Failed verification never silently mutates the database |
| Live-provider capability | `app-platform-live-provider-capability-activate` | Credential-free intent skips; live intent binds exact policy/configuration, preflight, foundation, and migration evidence. For each absent version it names the provider, requires approval before opening that provider's exact GCP Secret Manager versions page, and separately confirms metadata recheck after direct payload entry. It verifies three enabled numeric versions without payload access, reconfirms provider-specific rights/limits, and writes or exactly reuses one immutable non-secret record; no runtime binding or IAM grant is created |
| Target posture | `app-platform-attachment-resolution`, `app-platform-layer-deploy ... attachments`, `app-platform-attachments-readback` | Complete `web`/`api` set; internal ingress; exact edge viewer/invoker; service-level audience plus runtime audience; private direct VPC egress; no public invoker |
| Finance handoff | `app-platform-handoff-create` | Complete request from exact target readback; first creation is approved and immutable; exact replay is `unchanged`; owner-bootstrap state is absent |
| Platform registration proof | `app-platform-registration-verify` | Read-only comparison of Finance request with durable Platform family, bundle, intent, registration, proposal, provider record, and stable active pointer; no copied Platform artifact; create or exactly reuse one closed Finance Application Activation Record |
| Initial owner | `bootstrap-owner` | Standalone one-time ADR-034 operation; durable singleton is the idempotency authority; later valid runs return `unchanged`; temporary database capability is always cleaned |
| Candidate qualification and dirty diagnostics | `app-platform-candidate-qualify` | Immutable-profile-selected credential-free or live checks; Candidate-only activation proof and private least-data result; dirty diagnostic success is never persisted; live capability, exact versions/bindings/grants, rights/budgets, readiness, usage, provenance, attribution, redaction, and cleanup; stable post-journey reread; no Platform or infrastructure mutation |
| Diagnostics | `FA_DEBUG=1` through the shared infrastructure diagnostics boundary | Normal output is bounded and redacted; raw exception/provider detail is development-terminal-only and never enters immutable evidence |

`make app-platform-candidate` remains a Finance-only handoff-preparation wizard. It performs
preflight, creates the Deployment Intent, imports the validated Platform Integration Bundle,
creates exact-source images, delegates to `deploy-prepare-finance`, and creates the Application
Handoff Request. It stops before every App Platform repository operation, registration
verification, owner bootstrap, and product qualification.

The original six ordered M12-W5 implementation phases and the later approved Phase 7
durable-schema-reuse addition were implemented and deterministically tested for the granular
operator flow. Phase 7 changes the existing migration/evidence seam without moving it in the
deployment sequence. Candidate r42 then executed that complete flow and satisfied the M12-W5 exit
gate. The detailed order, produced dependencies, completed phase status, and exit record are
consolidated in the
[M12-W5 work-item plan](work-items/M12_W5_owner_only_live_provider_staging_candidate.md).

App Platform separately connects the project, compiles the Finance handoff, validates both targets,
and atomically activates the generation. Finance then verifies that durable state without copying
it and stores only the bounded activation result. App Platform registration and Finance owner
bootstrap are independent after route activation.

#### Candidate qualification entry point

The implemented `app-platform-candidate-qualify` Make target requires `DEPLOYMENT_ID` and
`APPS_PLATFORM_REPOSITORY`. It must use shared implementation rather than shelling out to another
Make target or duplicating registration logic. One approved run must:

1. require a Candidate transaction whose exact source is clean, pushed, and still matches the
   deployed images and active handoff;
2. run the read-only registration-verification common flow and bind its source, handoff, attachment,
   generation, and active-revision result;
3. freshly read both Cloud Run targets and require exact images, readiness, audience, internal
   ingress, edge-only IAM, Shared VPC posture, and anonymous/direct-origin denial;
4. validate the credential-free runtime profile, ready Finance/Tax collections, destroyed release
   key, schema-v6 migration, retained active owner, and cleaned temporary Data API/IAM capability;
5. run the deployed Playwright journey with
   `AIFA_DEPLOYMENT_TARGET_ORIGIN=https://apps-staging.comfforts.com` and
   `AIFA_DEPLOYMENT_IDENTITY_MODE=app_platform`;
6. prove frontend navigation and longest-mount API routing, owner identity, readiness, Assistant/RAG
   and SSE replay, portfolio import/analysis, credential-free market provenance, goal projection,
   History, Inspector, accessibility, and deletion of every qualification-created Session and
   product artifact; and
7. write one mode-0600 immutable result beneath the exact transaction's `qualification/` directory,
   containing only required revisions/digests/generation, bounded outcomes, timestamps, cleanup,
   failures, warnings, skips, and limitations.

The target performs no App Platform mutation, provider-profile change, infrastructure apply,
owner creation, or generation rollback. It fails without a successful result when any input drifts,
the active generation changes, either target fails, cleanup is incomplete, or evidence would contain
a secret, assertion, browser state, provider payload, prompt, or application value.

#### M12-W4 exit gate

M12-W4 is complete only when one exact successor Candidate satisfies all of the following:

- the private transaction contains reviewed applies and fresh successful output/readback for all
  four Terraform layers, knowledge, database privileges, migration, and both attachments;
- App Platform atomically registers the exact complete `web`/`api` handoff and
  `app-platform-registration-verify` passes against its stable active generation;
- `bootstrap-owner` rereads exactly one retained active owner and returns `unchanged` with verified
  temporary-capability cleanup;
- `app-platform-candidate-qualify` passes every Candidate-applicable EVAL-21 group at the staging
  route and records complete qualification cleanup; and
- Finance and App Platform retain mutually consistent, source-bound, secret-free Candidate evidence.

No App Platform whole-generation rollback/restoration evidence is required for M12-W4 or M12-W5.

Candidate r35 satisfied this gate. A Qualification-neutral Documentation Change may record that
completion without changing or inheriting the r35 result; the immutable result remains the source
of truth for its exact evaluated SHA and outcomes.

#### Consolidated delivery record

The M12-W4 implementation established:

- schema v6 with immutable Platform issuer/subject Principal identity and one consumed
  `principal_bootstrap_state` singleton;
- `finance-deployment-operator-records.v1`, `finance-infrastructure-integration-input.v1`,
  `finance-migration-readback.v1`, and `finance-attachment-readback.v1` as closed machine contracts;
- independent infrastructure packaging, six Terraform roots, four live state prefixes, exact-plan
  policy/apply, source-image provenance, knowledge reuse/publication, managed database migration,
  complete attachment readback, and Finance-only handoff preparation; and
- the standalone ADR-034 owner lifecycle with protocol version 2, query-free production access
  logging, bounded polling, recovery-safe cleanup, and durable idempotency.
- the Finance-owned `app-platform-candidate-qualify` flow with direct shared registration/readback
  composition, fresh pre/post target and runtime checks, anonymous/direct-origin denial,
  in-memory detachment-refusal proof, a headed App Platform product journey, mandatory synthetic
  cleanup, and a mode-0600 least-data result contract.

Selected failure and correction lineage is retained here because failed immutable transactions are
part of the operator model:

| Candidate or phase | Observed stop | Settled behavior |
|---|---|---|
| Early privilege trials (`20c439e`, `f4c0a46`, `2461cb6`, `c65e1fc`) | Missing base grants, premature control-plane role reads, and incorrect PostgreSQL IAM role/status interpretation | Behaviorally verify the exact IAM database caller and roles, inspect embedded database status, use actual suffix-trimmed PostgreSQL roles, and clean Data API/user capability on every failure |
| r18 (`dc8aacccd8d4`) | Existing Artifact Registry revision tags were one-child manifest indexes rather than the attested child digests | Carbon-copy single manifests; accept only an exact one-child legacy wrapper with addressable attested child; reject every other immutable mismatch |
| r20 (`c5044beb2d31`) | Registration succeeded, but the original owner command targeted local SQLite rather than deployed Cloud SQL | Separate read-only registration verification from the standalone deployed owner lifecycle |
| r22/r23 | Bootstrap-job Secret Manager `latest` dependency blocked apply; the failed job then required a narrowly reviewed tainted replacement | Removed by the later ADR-034 standalone owner design; exact historical replacement/retirement safeguards remain fail-closed |
| r24 | Registration verification passed, while the deployment-bound bootstrap job lacked schema-history read privilege and its amendment path proved the wrong lifecycle seam | ADR-034 superseded the job, secret, service account, database user, and deployment amendment |
| r26 | Legacy bootstrap retirement partially applied before Cloud SQL refused a role with residual dependencies | Recovery accepts only the identity-validated surviving retirement subset after explicit dependency cleanup and fresh planning |
| r27 | Historical migration readback contained a retired owner-bootstrap proof rejected by the closed current model | Producer and consumer share one closed model; only the historical literal-true field is normalized for replay |
| r28 (`d21b3470e60a`) | Login returned through a two-step cookie protocol, no owner was created, and an interrupted cleanup left Data API enabled | Protocol v2 atomically consumes the operator challenge on authenticated return; later operations reuse residual temporary capability and always verify cleanup |
| r29 (`ae1c9447385f`) | Database privileges incorrectly required temporary capability to start absent | Reuse and verify present Data API/user capability, create only missing capability, then clean both |
| r30 (`fbf1c9fadbee`) | Backend exited before Uvicorn because Cloud Run string `"2"` could not satisfy integer `Literal[2]` | Runtime contract uses exact string `Literal["2"]` |
| r31 (`5f2e0fa1babc`) | Finance deployment, atomic registration, registration verification, and owner bootstrap succeeded; Candidate product evidence remains absent | Preserve the owner; the implemented qualifier must evaluate a newly deployed successor source revision |
| r31 end-to-end wrapper | Deployment Intent succeeded, but presentation output from nested Make and its approval prompt was piped into `jq`; the operator completed r31 through the unchanged granular tasks | The deployment CLI now writes a separate private mode-0600 machine result when requested; the wizard parses only that file and leaves human output unparsed |
| r32 (`8854fcf6dc2f`) | The product journey assumed Platform Identity supplied an email and looked for `null · owner` | Treat email as optional display metadata; qualify the immutable issuer/subject-derived Principal and owner role |
| r33 (`a3a087b2c7de`) | The market quote passed, but the workstation-relative history window did not include the credential-free fixture's dated observations | Derive a bounded fixture-compatible date window for the deterministic Candidate journey |
| r34 (`2095cbdd0a9d`) | Playwright's broad `getByLabel("To")` matched navigation and region labels as well as the date input | Use exact role/name selectors for the market date inputs |
| r35 (`ab52a1bfca82`) | Registration verification and all 14 credential-free Candidate outcomes passed; cleanup passed with no failures, warnings, or skips | Preserve r35 as the exact historical M12-W4 Candidate Source; a later M12-W5 successor may reference a successful credential-free predecessor activation but does not inherit r35 qualification |

Latest deterministic verification for the qualification implementation:

| Check | Actual result |
|---|---|
| `make app-platform-infrastructure-check` | Passed: 236 infrastructure tests, formatting/lint/typing, all six Terraform roots, both plan-policy checks, and 87 scoped backend tests |
| `make verify` | Passed after the M12-W4 status update: 577 backend tests, 10 documented skips, 4 deselections, 73 frontend tests plus production build, and 237 infrastructure tests; the known non-failing Vite `use no memo` warning remained |
| focused registration and application-contract tests after the lifecycle-gate resequencing | Passed: 4 infrastructure registration tests and 44 backend delivery/handoff tests |
| r31 `app-platform-registration-verify` | Passed read-only: source `5f2e0fa1babc703eb6e2af05d81d34fe2e4106c3`, attachment revision 31, active generation 30 |
| r31 `bootstrap-owner` | Passed: one active owner created, singleton consumed, temporary IAM database user removed, Data API disabled, no secret payload recorded |
| PR #110 required checks at r31 | Passed: deterministic backend/PostgreSQL and frontend, Terraform static validation, container build/scan, dependency review/audit, secret scan, repository scan, and Python/JavaScript CodeQL |
| r35 `app-platform-candidate-qualify` | Passed: source `ab52a1bfca82e6119ca3ecac3f9654f9431e5677`, attachment revision 35, active generation 30, all 14 outcomes, and cleanup; no failures, warnings, or skips |
| post-r35 `bootstrap-owner` readback | Passed unchanged: original consumed singleton and active owner reread; temporary IAM database user removed; Data API disabled; no secret payload recorded |

Security and privacy impact: runtime secret values remain only in Finance Secret Manager; private
operator inputs, saved plans, and evidence remain ignored and mode 0600; no challenge, assertion,
issuer, subject, email, browser state, provider payload, prompt, application value, or Terraform
state enters review artifacts. Direct origins remain non-public, both attachments verify Platform
Identity independently, and diagnostic output follows the repository redaction standard.

M12-W4 limitations at completion: the qualified route was owner-only; live providers were not
activated;
ordinary-user Finance access is not qualified; initial shell loading required one operator browser
refresh during the successful journey; App Platform whole-generation rollback/restoration is
intentionally deferred to M14; and backup/PITR, HA, load/soak, SLO/alerting,
incident rehearsal, production activation, and former-project cleanup remain outside M12-W4.


### M12-W5 — owner-only live-provider staging Candidate

Branch: `feat/platform-adoption-qualification`

Status: **complete — Candidate r42 passed the owner-only live-provider staging gate**.

#### Settled scope and behavior

The [M12-W5 work-item plan](work-items/M12_W5_owner_only_live_provider_staging_candidate.md) owns
the completed seven-phase implementation order, operational dependencies, deterministic checks,
and exit gate. The parent record retains only these settled Work-Item semantics:

- r35 remains the historical one-time credential-free Candidate baseline and owner Principal.
  M12-W5 could select a successor source after binding a successful credential-free predecessor
  activation whose source exists and whose registration and target validation passed; it required
  neither predecessor qualification nor source equality.
- Deployment execution—not Make—resolved optional `AIFA_PROVIDER_MODE`, `AIFA_MODEL_PROVIDER`,
  `AIFA_MODEL_MODE`, and `AIFA_MODEL` selectors from `.env/.finance.env`, then prompted for missing
  mode selectors. `AIFA_PROVIDER_MODE` accepted only `credential_free|live`;
  `AIFA_MODEL_MODE=credential_free` was required only for the credential-free profile. A negative
  or empty-negative live answer selected `credential_free`, while an empty response to the
  displayed `openai_live` prompt accepted that live default. Any unsupported or incomplete live
  selection failed.
- Before approval, the operator saw the complete resolved profile and terminal-safe binding, IAM,
  cloud-asset, rights, budget, and cost effects. Provider account references, Secret Manager IDs,
  and exact numeric versions remained only in mode-0600 private records.
- Live activation required the complete model, market, and news configuration; current rights,
  terms, display/retention and outbound-data policy; budgets and cost limits; durable provider
  secret metadata; positive enabled Secret Manager versions; an immutable Live Provider Capability
  activation; and complete attachment registration/readback before the owner journey could qualify.
- Candidate success wrote least-data immutable evidence and left `live` as the desired staging
  profile. Dirty execution could run the same journey diagnostically but wrote no qualification
  result. Feature Entitlement, broader-user access, and staging Release Qualification were outside
  M12-W5.
- A later explicit credential-free deployment may remove live runtime bindings and IAM without
  deleting the durable capability; capability destruction remains a distinct destructive action.

#### Consolidated delivery record

| Binding | Recorded value |
|---|---|
| Candidate | `20261208T012152Z-8b6a26586457-r42` |
| Finance source | `8b6a2658645700f6825c9b744464c1c71c3db680` |
| App Platform source | `a2b789ad52db18caf034db569e88cae36c20e824` |
| Registration | generation 30; `app-platform-edge-g30-a4eac891e397` |
| Qualification time | `2026-12-08T01:41:44.484250Z` |
| Private result | `.operator-records/staging/candidate/20261208T012152Z-8b6a26586457-r42/qualification/candidate-result.v1.json` |
| Result file digest | `sha256:0ca975352d5ed82871f570eb02e7decbaf20f10496c223d20ecfd5dfeed76f80` |

The operator used the granular Finance path rather than the convenience wizard: preflight and
intent; bundle import and exact images; bootstrap, delivery, publication, and foundation; knowledge,
database privileges, and migration; live capability activation; attachment resolution, apply, and
readback; handoff creation; registration verification; and Candidate qualification. App Platform
separately compiled and registered the complete handoff before Finance validation. Operator-local
bundle and checkout arguments remained private.

Qualification results:

- `provider_mode=live` and `model_mode=openai_live` remained active with no synthetic fallback.
- All 20 source/transaction, registration, attachment, origin-denial, detachment-refusal,
  live-capability, provider-rights/budget/readiness, model-usage, market-provenance,
  news-attribution, redaction, knowledge/schema, temporary-capability-cleanup, owner-identity,
  routing, product, accessibility, and synthetic-cleanup outcomes passed.
- Failures, warnings, and skips were empty; cleanup passed.
- Schema version 6 was reused only after the r42 current backend image completed the approved
  read-only verifier against the durable database. The transaction-local v2 migration result binds
  digest `sha256:c7bd2a96ca6f7b0a39c9a0ea0830dbd85a0a95ed3604b41a5328dbd5aa5fe955`
  and identifies dirty r40 only as prior readback provenance, not inherited qualification.

| Evidence | Digest |
|---|---|
| Platform Integration Bundle | `sha256:a56f272643010e9dc9441e06238d64f03b474f72e214f6528f9821c464d93218` |
| Handoff request | `sha256:346df58a3422710645f7b283939f7894797333d583319afd961f2b3bc4621980` |
| Deployment Intent | `sha256:a0490cbebd29d76b7a177b990f2d948b9033e27c3d5b8c3d51755eaa40d0d0e0` |
| Attachment readback | `sha256:eaac1e68ac9c5f929479aa948424866ccf6b5af10bfabfed38040462afabdea3` |
| Live Provider Capability activation | `sha256:357e889b2d239da8c3ad812c8b32c8a9c55df746ad2ea98cd825cfcc4fae383c` |
| Application Activation Record | `sha256:04a594bfc6df667f77f4701b15728baf8de70f078d45e9f994a9c6535ec1d998` |
| Active generation | `sha256:a4eac891e39756fcbdc5431444a0c183172ad6db30f4aa7d43e4d273cb53e719` |

Security and privacy impact: the result records no provider or secret payload, identity value,
browser state, prompt, application value, or Terraform state. Runtime secret values remain in
Finance Secret Manager; exact positive versions and private provider metadata remain only in
mode-0600 ignored operator records. Both targets remain restricted behind App Platform Identity,
direct origins remain denied, and temporary database/provider qualification capability plus all
qualification-created product state passed cleanup.

Known limitations are explicit: r42 qualifies only the owner; ordinary-user admission remains
unqualified; the future market-data Feature Entitlement is neither implemented nor qualified; and
whole-generation rollback/restoration remains a separate M14 gate. Backup/PITR, HA, load/soak,
SLO/alerting, incident rehearsal, production activation, and former-project cleanup remain outside
M12-W5. The qualification-neutral documentation revision that first recorded this result did not
inherit it or change a machine contract. At M12-W5 completion, M12-W6 became the next permitted
Work-Item and later produced the separately qualified accepted-main Release recorded below.

### M12-W6 — Accepted Source staging evidence

Implementation branch: `docs/m12-w6-release-qualification`

Qualification-neutral completion branch: `docs/m12-completion-evidence`

Status: **complete — Release r44 passed the exact accepted-main owner-only live staging gate**.

#### Settled scope and behavior

- The manifest refresh recorded r42 as the exact historical live Candidate baseline and updated
  the active Finance schema and policy inputs. Because that refresh changed a contract, neither its
  revision nor the later accepted source inherited r42 qualification. M12-W6 independently created,
  registered, validated, and qualified an accepted-main live Release.
- `QUALIFICATION_KIND=release` required clean pushed Finance `main`, a prior local Candidate
  transaction for intent creation, and an accepted and qualified App Platform source for bundle
  import. The distinct `app-platform-release-qualify` entry point accepted only a complete
  `live/openai_live` Release transaction, displayed exact source, bundle, provider, and budget
  bindings for approval, and wrote a mode-0600 `qualification/release-result.v1.json`.
- Candidate and dirty qualification retained their existing entry point and result. The Release
  journey could reuse Candidate behavior but inherited no Candidate result. Historical r35 and r42
  records remained readable.
- Profile selection supported either `credential_free` or `live` for Candidate and Release
  transactions without making their qualifications transferable. M12-W6 reused the valid r35
  credential-free Application Activation Record and kept `live` as the desired profile; it did not
  create an unnecessary credential-free Release. A future registered and validated credential-free
  Release could provide a predecessor Application Activation Record, but its qualification would
  not be an input to or inherited by a later live Release.
- The Release operator neither called `platform-qualify` nor mutated the active generation.
  Whole-generation rollback/restoration and its positive evidence remain a separate M14 gate.

The initial interface review correctly produced no staging evidence and left M12-W6 open. The
required App Platform target-audience and project-IAM fixes later merged to App Platform `main`.
The Finance Release operator fix passed the protected workflow and merged unchanged to Finance
`main`; reviewed fix `d89f7eca8a19f7ae67057292768dca70eb4aba07` and accepted source
`1781e071ae32f67e479e8c46bc8bf4f1add4f61d` share tree
`45508f04cddd903d9a30705a88901e7d8ccdb922`.

#### Consolidated delivery record

| Binding | Recorded value |
|---|---|
| Release | `20261208T220513Z-1781e071ae32-r44` |
| Finance source | `1781e071ae32f67e479e8c46bc8bf4f1add4f61d` |
| App Platform source | `1a1aa06204e70b9493821d07d6d94bd64f553696` |
| Platform Integration Bundle | `sha256:afa0ecaa4feb4c13f7278cb7e40d7fad7238af3dcdfae441d3bf36c18d3a3b2e` |
| Registration | generation 32; `app-platform-edge-g32-f39a3b31a70b` |
| Qualification time | `2026-12-08T22:19:42.928943Z` |
| Private result | `.operator-records/staging/release/20261208T220513Z-1781e071ae32-r44/qualification/release-result.v1.json` |
| Result file digest | `sha256:8a6fbfeafed03b6cfa2224b0456ad0141739f3040905c38d64c86ff49e9b7064` |

The owner ran `app-platform-release-qualify` against the registered r44 transaction with the
deployment ID and an absolute operator-local App Platform checkout. That private checkout path
remained outside review artifacts. The immutable result recorded `status=qualified`,
`provider_mode=live`, `model_mode=openai_live`, and `cleanup=passed`.

All 20 source/transaction, registration, attachment, origin-denial, detachment-refusal,
live-capability, provider-rights/budget/readiness, model-usage, market-provenance, news-attribution,
redaction, knowledge/schema, temporary-capability-cleanup, owner-identity, routing, product,
accessibility, and synthetic-cleanup outcomes passed. Failures, warnings, and skips were empty.

| Evidence | Digest |
|---|---|
| Deployment Intent | `sha256:24ec0a8aac5927fe07203782501d9a02f7a26e17b051aec2e71227d14d86da14` |
| Runtime profile | `sha256:50e0eff50889e078f45881dc2b52e0e0c11f96cc08be4872fc5f3ab0854af029` |
| Image publication | `sha256:4fe960d504896616054926a5a68e7bc130ead29ebe14f7f5b66c18ef253ff64e` |
| Backend image | `sha256:f7275eed366f0738585f695066ba1c96baf4befb621a34af5711d8634ac48515` |
| Frontend image | `sha256:1db9982d4debc3bfb90d8ae94b670c096d9ff4fabf0a1d1a1e0a0f9fe694a689` |
| Handoff request | `sha256:0dd8a75d2ebfc831614bb41151dc7b2725dff21ffd0ffc68011e476196124ef5` |
| Handoff | `sha256:1fe27dd49b83b9aad6a5232be0af34529512d7d2fd67d2528f9ca5e206cbcc48` |
| Target readback | `sha256:eced9278c4984aa8db8bea94cf765728ea3402fc167ba8d27054de7aafa3b2f1` |
| Application Activation Record | `sha256:11661a948d66725e02bddd9a3f5bd7eabfd4f44b5f8e0558768dadb4271b0a5e` |
| Live Provider Capability activation | `sha256:97559b30d6e478279066815d4218f9a60b3155273566837ebb65e44eac7565d4` |
| Provider policy | `sha256:c16ba4647e42e41c3fbd14ae8995bc049c1b1f2a612257d7d73cf81af2e4bb44` |
| Live-provider configuration | `sha256:c40200cbb753860b55a642d77876d706f4c2a9d4505c326eaf2c1def96f82b69` |
| Knowledge evidence | `sha256:2e573a6ed3754f4383f4452966d81b3caef1e5da341e0add513db2fd9848fd90` |
| Migration readback | `sha256:49d8a3759cd912f99bd2a4f361175701293373309b730be88abe3a85663c3886` |
| Database-privilege result | `sha256:498fbc2b281cf1ceeffd6190ba980a19ccfd2af1fbdd4b3fcc8b4cc2b6296893` |
| Active generation | `sha256:f39a3b31a70b5573e5bc0ecc669baab8ce7880b5c537105d550e07db937a0554` |

The reviewed Release fix passed `make app-platform-infrastructure-check` with 318 infrastructure
tests, all six Terraform validations, the credential-free/live plan-policy checks, and 87 scoped
backend tests. `make verify` passed 591 backend tests with 10 documented skips and 4 deselections,
73 frontend tests plus typecheck/build, and 318 infrastructure tests. The known non-failing Vite
`use no memo` bundling warning remained.

Security and privacy impact: the Release result records no secret payload, provider payload,
identity value, or browser state. Direct origins remained denied, both attachments retained the
complete restricted posture, temporary capability and synthetic product state cleanup passed, and
the operator made no App Platform generation mutation or rollback/restoration claim.

Known limitations are explicit: the Release is owner-only; ordinary-user admission remains
unqualified; the future market-data Feature Entitlement is neither implemented nor qualified;
staging does not qualify production; and App Platform whole-generation rollback/restoration
remains deferred to M14. This qualification-neutral documentation branch records but does not
inherit r44. M13 production activation and qualification are the next permitted milestone.

## Acceptance and evidence

Release r44 satisfies the M12 EVAL-21 Accepted Source staging completion gate:

- one complete atomically active `web`/`api` generation and successful longest-mount routing;
- independent identity verification and Finance authorization at both targets;
- a retained, reread owner Principal with exact login/bootstrap provenance and denial of
  unknown/disabled identities;
- exact project/network/audience/IAM/readiness posture and denied direct origin;
- product parity for browser, REST, SSE, uploads, Assistant, Portfolio, Market, Goal, History,
  Inspector, accessibility, telemetry, and cleanup;
- fresh ready Finance/Tax collections, the retained one-time credential-free Candidate baseline,
  and a passing durable Live Provider Capability with current rights/budget/readiness evidence;
- one live-enabled Accepted Source staging Release, owner access to the complete implemented
  feature set, whole-application denial for unknown or disabled identities, and no synthetic
  fallback or broader-user rights claim;
- complete-generation failure isolation and active-registration destruction refusal without
  claiming positive whole-generation rollback/restoration; and
- revision-scoped, secret-free EVAL-21 and AP-EVAL-M9-10 evidence.

Production activation, App Platform whole-generation rollback/restoration qualification, broader
users, the future market-data Feature Entitlement, feature hiding, backup/PITR/HA/SLO hardening,
and old-project cleanup remain outside M12.
