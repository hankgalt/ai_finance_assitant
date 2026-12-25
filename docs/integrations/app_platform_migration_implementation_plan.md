# App Platform migration implementation plan

Status: **Supporting review — superseded as authority by PR-018, ADR-031 through ADR-036,
M12 through M14 including M13.1, and EVAL-21**

Reviewed: 2026-11-28

## 1. Purpose, authority, and changed assumptions

This review reconciled the Finance migration packet with the then-current Finance and App Platform
baselines and the owner's 2026-11-27 and 2026-11-28 direction. Its analysis informed the adopted
Finance authority, but this file no longer owns implementation sequencing or acceptance. Use
[M12](../plans/016_M12_app_platform_staging_adoption.md) for staging adoption,
[M13](../plans/017_M13_app_platform_production_activation.md) for production activation,
[M13.1](../plans/018_M13_1_app_platform_rollback_restoration_qualification.md) for separate App
Platform rollback/restoration qualification, and
[M14](../plans/019_M14_former_project_residual_cleanup.md) for the former-project audit
and separately authorized cleanup. No cloud operation is authorized by this review.

This superseded review retains its original Finance Slice labels as historical source terminology.
They are not current Finance Work-Item identifiers. Current M12 delivery increments use `M12-Wn`
and are defined only by the adopted M12 plan.

The governing Finance source baseline is revision
`697257933b46db121b05dcd9df29a396fb6d0249`. Existing `PR-017`, `ADR-030`, `M11`, `EVAL-19`, and
`EVAL-20` remain historical truth for the formerly qualified IAP deployment. The subsequently
adopted authority is:

- `PR-018` — Finance Assistant Application Adoption;
- `ADR-031` — App Platform shared edge and complete attachment set;
- `ADR-032` — Platform Identity authentication and Finance authorization;
- `ADR-033` — greenfield Finance Application State;
- `ADR-034` — standalone, operator-armed, browser-authenticated initial-owner bootstrap after
  candidate route activation;
- `ADR-035` — Finance-owned manual Cloud SQL Private Service Connect endpoint and private DNS
  binding to exact Platform Integration Bundle network references;
- `M12` — new-project staging adoption and qualification;
- `M13` — separately qualified production activation;
- `M13.1` — post-M13 App Platform rollback/restoration qualification;
- `M14` — former-project residual audit and separately authorized cleanup, independently
  dependency-ready after M12; and
- `EVAL-21` — App Platform adoption and migration gate.

Existing `QR-001` through `QR-015` continue to apply. Completed M11 delivery reports and evidence
remain immutable historical evidence and must not be rewritten as current deployment evidence. Any
later conflict or stale identifier in this review is resolved by the adopted documents above.

The current platform documentation review is pinned to
[`b408bdfbc496de9d992c75b1e3f983748b7d573f`](https://github.com/comfforts/apps-platform/tree/b408bdfbc496de9d992c75b1e3f983748b7d573f)
in the [2026-11-28 update review](apps_platform_update_review_2026-11-28.md). App Platform accepted
ADR-017 and implemented the Version 3 complete attachment-set handoff at revision
[`366c7bfe4a126869a867498acc282da834958ec1`](https://github.com/comfforts/apps-platform/tree/366c7bfe4a126869a867498acc282da834958ec1).
That implementation passed platform and separate multi-attachment fixture release qualification;
the later `b408bdf...` revision reconciles the application-neutral live-adoption documentation.
The earlier [primary-source review](apps_platform_primary_source_review.md) remains a historical
snapshot of the pre-ADR-017 interface.

App Platform has not selected or qualified a real application. Finance-owned implementation and
Candidate Qualification are AP-M9-W12 Slice 7; joint Accepted Source staging qualification is
Slice 8. This plan consumes the implemented platform interface rather than proposing a replacement.

The owner has supplied these new facts and decisions:

- the former Finance cloud resources have already been destroyed, subject to a possible residual
  cleanup audit;
- the former `apps.comfforts.com` DNS record is absent and the application is not serving there;
- Finance Assistant will move to a different GCP project;
- loss of the former owner Principal and Principal-owned data is acceptable; and
- Finance will use separate `web` and `api` Cloud Run attachments under one Registered
  Application.

Cloud and DNS absence are owner-reported facts until a read-only inventory confirms them. The plan
therefore contains no legacy cutover, state transfer, data migration, or IAP rollback dependency.

## 2. Direct answer: what changes for Finance

With App Platform's multi-attachment handoff now implemented, the Finance migration plan changes in
these material ways:

| Previous recommendation | Revised plan |
| --- | --- |
| One combined platform entry runtime | Keep separate Finance frontend and backend Cloud Run targets. |
| Preserve the old IAP deployment during staging | No legacy runtime is assumed available; rollback is to a prior platform generation/application release. |
| Preserve existing owner Principal and data | Start with an empty application store and create a new platform-derived owner Principal. |
| Add identity-link migration and PSC access to the old database | Remove identity linking and old-database continuity; provision fresh Finance-owned state in the new project. |
| Move production traffic by DNS cutover from the Finance edge | App Platform creates the future production edge and DNS as a greenfield activation. |
| Transfer or replace legacy edge resources | No edge transfer; audit and clean only confirmed residual Finance resources. |
| Finance returns an attachment bundle and registration intent | Finance returns one canonical Application Handoff Request v1; the platform compiler derives the Version 3 attachment bundle and registration intent. |
| One staging qualification after merge | Qualify the exact Finance Candidate Source with `environment=qualification` before merge, then repeat from Accepted Source with `environment=staging`. |

The parts that do not change are application-side assertion verification, Finance-owned roles and
per-Principal authorization, Finance-owned Application State, exact
cross-project IAM/network readback, product-parity qualification, provider-rights gates, and
detach-before-destroy lifecycle safety.

ADR-036 and the current M12 plan additionally clarify that Feature Entitlement is not implemented
or evaluated in M12 through M14, including M13.1. The only planned entitlement boundary is future
Finance-owned
permission for market-data-backed features; model and news providers are outside it. They also
replace this review's single-revision credential-free/live assumption with independently
source-bound staging successors and production-only exact-runtime pinning.

## 3. Recommended target

### Staging registration

| Field | Proposed value |
| --- | --- |
| Host | `apps-staging.comfforts.com` |
| Application ID | `finance-assistant` |
| Route intent | `/finance_assistant` |
| Admission Mode | `restricted` |
| Identity Delivery | `required` |
| Catalogue visibility | `unlisted` |
| Assertion audience | `urn:comfforts:app-platform:audience:finance-assistant` from the exact bundle |
| Application project | New owner-approved Finance GCP project; exact ID/number not yet selected |

### Attachments

| Attachment | Cloud Run target | Mount | Forwarding | Origin behavior |
| --- | --- | --- | --- | --- |
| `web` | `finance-frontend` | `/` | `preserve` | Receives `/finance_assistant/...`; serves only the React application and static health path. |
| `api` | `finance-backend` | `/api` | `strip_application_prefix` | Receives `/api/...`; serves FastAPI REST, SSE, health, and product operations. |

Longest segment-bounded mount selection sends `/finance_assistant/api` and descendants to `api`;
all other Finance paths select `web`. The frontend must continue returning `404` for API paths as a
defense against a routing regression. Unknown, malformed, suspended, and retired paths fail closed
at the Shared Edge.

Both attachments share one application ID, route, project, region, network/subnet, Admission Mode,
Identity Delivery policy, and assertion audience. They remain distinct application-owned runtime
resources with distinct service accounts, scaling, images, probes, and least-privilege IAM.

An attachment is only a platform routing reference to an application-owned target. Registration
does not transfer the target or any part of its workload lifecycle into Platform State. Finance
alone builds and promotes the images; creates and updates the Cloud Run services and service
accounts; selects scaling, concurrency, probes, runtime identities, and secrets; configures target
ingress and IAM; and deploys or rolls back application releases. App Platform selects the longest
registered mount and forwards the request to the already validated target.

## 4. Adopted App Platform handoff

App Platform has implemented the platform-owned prerequisite. Finance must consume its accepted
contracts exactly and must not substitute the earlier proposed `attachments[]` and
`attachment_bindings[]` shapes.

### 4.1 Version and ownership boundaries

The adopted cross-owner flow uses four documents across three independently versioned interfaces:

- Platform Integration Bundle v3: one platform-owned, application-scoped bundle declaring one
  required root and at most fifteen optional additional attachments;
- Application Handoff Request v1: the only canonical document Finance creates and returns;
- Application Attachment Bundle v3 and Registration Intent v3: compiled and privately published by
  App Platform from the exact integration bundle and Finance request; and
- Application Registration and immutable Registration Generation v2: the existing core
  multi-attachment representation activated by `platform-register`.

Handoff Version 3 is mandatory for Finance because it returns an additional `api` attachment.
Version 2 remains a readable single-target compatibility path and must not be mixed with the
Version 3 family. Handoff and Registration Generation major versions are intentionally independent.

### 4.2 Finance-owned Application Handoff Request v1

Finance emits this shape only after it has deployed and read back both Cloud Run services:

```json
{
  "contract_version": 1,
  "document_kind": "application-handoff-request",
  "environment": "staging",
  "application_id": "finance-assistant",
  "application_source_revision": "<40-character Finance revision>",
  "attachment_revision": 1,
  "catalogue_visibility": "unlisted",
  "catalogue_title": "Finance Assistant",
  "catalogue_summary": "<owner-approved summary>",
  "root_attachment": {
    "attachment_id": "web",
    "resource_reference": "urn:comfforts:app-platform:gcp:cloud-run:<project-number>:<region>:finance-frontend",
    "mount_path": "/",
    "forwarding_mode": "preserve"
  },
  "additional_attachments": [
    {
      "attachment_id": "api",
      "resource_reference": "urn:comfforts:app-platform:gcp:cloud-run:<project-number>:<region>:finance-backend",
      "mount_path": "/api",
      "forwarding_mode": "strip_application_prefix"
    }
  ]
}
```

The request owns Finance source and attachment revisions, catalogue choices, exact Cloud Run
resource references, stable attachment IDs, mounts, and forwarding modes. It does not repeat
platform-owned project, network, ingress, edge caller, audience, Admission Mode, or Identity
Delivery posture. The additional array is the complete desired additional set, not a patch. Every
update includes the root and every desired additional attachment, including unchanged entries.

### 4.3 Platform-compiled Version 3 family

The platform compiler preserves a singular root in both compiled documents:

- the Application Attachment Bundle v3 carries the root `target` plus an optional canonical
  `additional_attachments` array containing `attachment_id` and `target`;
- the Registration Intent v3 carries the root `attachment_id`, `mount_path=/`, and
  `forwarding_mode` plus an optional canonical `additional_attachment_bindings` array; and
- the two optional arrays must both be absent or contain exactly the same unique additional IDs;
  neither may repeat the root ID.

Every compiled target contains the exact platform-derived owner application, project, network,
subnet, egress, ingress, caller grant, and audience posture. Finance must not hand-author or edit
either compiled document. `application-handoff-check` runs the credential-free compiler without
writing files; `application-handoff` repeats the compiler and publishes the canonical Version 3
family beneath private platform operator state.

### 4.4 Provider validation and atomic activation

Only `platform-register` reads the live Cloud Run services. It validates the current generation,
complete same-version relationships, root and additional bindings, unique mounts and resource
references, and every target's project, region, Shared VPC, ingress, egress, labels, caller IAM,
audience, and readiness. It accumulates ordered target-specific violations and publishes no
successor when any target fails.

A valid Version 3 handoff is projected into one complete Version 2 Application Registration and
one immutable Version 2 Registration Generation. Activation means activation of routing metadata
only. App Platform does not create, update, scale, secure, deploy, destroy, or roll back either
Cloud Run service. Registration replacement and rollback operate on the complete `web`/`api`
routing pair; Finance separately owns coordinated workload deployment and application-release
rollback.

### 4.5 Current platform readiness and remaining gate

ADR-017, the Version 3 schemas, generic request compiler, explicit V3 output selection,
environment-derived target-stage validation, every-target readback, atomic V2 projection, plural
fixture, and fixture-scoped qualification are implemented. Platform and fixture Candidate and
Accepted Source qualification passed at the revisions recorded above.

The open prerequisite is selected-application evidence, not more generic platform implementation.
Finance Slice 0 and credential-free implementation do not require an App Platform change. Before
Finance starts Candidate Qualification or another external operation:

1. Finance must record the new project, `finance-assistant`, route, policies, root `web`, additional
   `api`, and exact contract versions, then supply those values through the platform's existing
   application-adoption operator interface;
2. the exact active platform revision, Registration Generation, platform qualification, and
   separate multi-attachment fixture qualification must remain readable;
3. `application-integration-check` and `platform-outputs` must explicitly use
   `HANDOFF_VERSION=3`; and
4. Finance Candidate Source must pass before merge with both targets labelled
   `environment=qualification`, followed after merge by the Accepted Source release gate with both
   targets labelled `environment=staging`.

Neither target label is qualification evidence by itself. AP-M9-W12 remains incomplete until the
joint live-application release qualification records the exact Finance and platform revisions,
handoff and target digests, generation, results, failures, skips, and limitations in both
repositories.

## 5. Ownership after migration

| Concern | App Platform owns | Finance Assistant owns |
| --- | --- | --- |
| Host and edge | DNS/TLS, redirect, load balancer, catalogue, longest-mount routing, proxy limits | Product base-path behavior and browser/API compatibility |
| Google identity | OAuth client/secret, PKCE, callback, Platform Session, logout, membership | Assertion verification in both attachments, Principal mapping, roles, status, authorization |
| Network | Shared VPC host, application subnet, NAT, project connection, edge caller | Cloud Run services, target IAM grants, database connectivity, application service accounts |
| Runtime and data | Target reference/readback only | Frontend/backend images, Cloud SQL, Qdrant, secrets, providers, retention, deletion |
| Lifecycle | Registration, generation activation/rollback, detach, retire | Application deploy/rollback, migrations, data lifecycle, runtime destruction |
| Evidence | Platform AP-EVAL-M9-10 | Finance EVAL-21 product, identity, rights, state, and lifecycle evidence |

Finance is no longer responsible for platform Google login, OAuth secret custody, Platform Session
storage, membership, shared hostname routing, shared-edge limits, assertion signing/JWKS, shared
DNS/TLS, or Platform State. Platform admission and `platform_member: true` never grant a Finance
role, provider right, or Feature Entitlement.

## 6. Finance modules and adapters

### 6.1 Handoff consumer module

Create a deep Finance module with this Interface:

```text
load_platform_bundle(path, expected_digest) -> ValidatedPlatformBundle
build_application_handoff_request(bundle, attachment_readbacks, catalogue_choices)
  -> ApplicationHandoffRequestV1
```

It validates the exact platform version, schema digests, application, project, environment, route,
policy, source, generation, qualification, network, caller, issuer, JWKS, and audience. It emits
one canonical mode-`0600` request outside Git. It generates the root and additional target URNs
only from Terraform and provider readback, never from caller-supplied URLs. It never constructs the
Version 3 Application Attachment Bundle or Registration Intent and never derives platform-owned
posture; the platform compiler owns those operations.

The canonical schemas remain platform-owned. Finance keeps only a compatibility manifest, schema
digests, and deterministic synthetic fixtures required for offline CI. Compatibility tests cover
the required root, complete additional set, stable IDs, canonical ordering, duplicate resources or
mounts, source revision, monotonic attachment revision, and exact forwarding modes.

### 6.2 Verified identity module

Retain a provider-neutral verified-identity Interface with:

- the historical IAP Adapter for historical/local compatibility tests;
- an App Platform Version 2 assertion Adapter used by both deployed attachments; and
- a deterministic fake Adapter.

The assertion contract remains Version 2 unless App Platform separately changes identity. Each
attachment independently validates the closed claims, ES256 signature, exact issuer/audience,
issued/expiry times, 30-second maximum skew, and key ID. JWKS caching is at most 15 minutes with one
unknown-key refresh. Missing, visitor-supplied, malformed, expired, future, wrong-issuer,
wrong-audience, cross-application, unknown-key, or unavailable-key cases fail closed.

The frontend cannot remain an unauthenticated static Nginx target. Replace its origin implementation
with a small frontend runtime that verifies the platform assertion before serving the React shell or
assets. A suitable deep module Interface is:

```text
create_frontend_app(frontend_settings, identity_verifier) -> ASGI application
```

The backend uses the same verification implementation before FastAPI authorization. Neither
attachment trusts the other to perform verification, and neither calls the other merely to validate
identity.

### 6.3 New owner Principal

Current authority note: ADR-034 supersedes this supporting review's route-triggered bootstrap
recommendation. The accepted flow now emits the handoff request without owner state, activates the
candidate route, and then uses an explicit Finance operator command to arm a short-lived challenge
and open a Platform logout/login journey. The immutable issuer and subject come only from the
signed Platform assertion presented to the dedicated Finance bootstrap route.

No identity-link or retained-data migration is required. The new store starts empty. Schema version
6 makes display email optional, separates immutable issuer/subject identity from display metadata,
and records bounded bootstrap provenance without storing an assertion, session, challenge value,
subject, or email in bootstrap state.

The first-owner bootstrap must:

1. run only after the candidate route is active and the same Candidate transaction contains exact
   registration and active-generation readback;
2. use a dedicated in-network Finance Cloud Run job against deployed Cloud SQL rather than a local
   persistence default;
3. require the operator-armed, short-lived, one-use Finance challenge and an empty Principal table;
4. permit only the dedicated bootstrap service account to read the temporary challenge version,
   destroy that version before browser login, and retain no payload;
5. force a Platform logout/login ceremony before the dedicated Finance route can consume the
   challenge;
6. atomically create the owner Principal from the assertion's verified issuer/subject and consume
   the durable marker; and
7. return only bounded readback containing the Principal ID, consumed time, bootstrap method,
   bundle digest, and identity-contract version, then bind it to the exact source, execution,
   generation, and transaction-document digests in immutable operator evidence.

Unknown later subjects are denied until Finance explicitly provisions them. Email remains optional
display metadata and never selects or transfers a Principal.

The recommended staging flow retains this newly created platform-derived owner Principal from the
passing Candidate gate into the Accepted Source release while deleting qualification-created
product data. The release gate rereads issuer/subject identity and authorization. If Finance
authority instead selects a full state reset between gates, it must define a second safe,
post-activation bootstrap and prove that the reset cannot transfer ownership or admit an unknown
subject.

### 6.4 Application lifecycle guard

Every Finance destructive entry point for registered targets must require current platform
detachment readback for the exact environment, application ID, generation, bundle digest, and both
target references. Missing, active, stale, partial, or mismatched status exits before Terraform
initialization or mutation.

The official runbook requires `platform-detach` followed by readback before application-owned
destruction, but the reviewed platform command surface does not define a canonical cross-owner
detachment receipt. Finance Slice 0 must select the exact least-data operator evidence that its
destructive guard will accept. Until that Finance authority and adapter exist, target destruction
remains blocked. Finance must never read Platform State directly or treat a verbal assertion as
detachment evidence.

## 7. New GCP project design

The exact destination project ID, project number, organization/folder, billing account, and budget
are owner decisions. Do not reuse the old project identifiers in a bundle, Terraform default, IAM
condition, registry path, evidence record, or target URN.

### Finance-owned foundations

The new project contains only Finance Application State:

- protected Terraform backend and distinct bootstrap/foundation/workload state keys;
- short-lived Finance delivery identity and protected deployment environment;
- Artifact Registry and digest-pinned frontend/backend images;
- frontend/backend runtime service accounts;
- migration and retention identities;
- Secret Manager entries for Qdrant and separately approved live providers;
- a fresh Cloud SQL PostgreSQL instance and empty application database;
- two Cloud Run services and their exact platform edge-caller grants; and
- application-owned evidence and budgets.

App Platform attaches this existing project as a Shared VPC service project. Finance consumes the
network/subnet references in the Platform Integration Bundle and does not manage the connection,
host network, subnet, router, or NAT.

### Database connectivity

Use a fresh Finance-owned Cloud SQL instance. The preferred design is Private Service Connect with
the endpoint/address in the Finance service project using the platform host subnet, because the
endpoint remains Finance-owned while the host network remains platform-owned. The backend Cloud
Run target connects through a pinned Cloud SQL Auth Proxy and the PSC DNS name. Public Cloud SQL
IP, broad authorized networks, or cross-state management are prohibited.

This topology still requires a credential-free Terraform prototype and reviewed plan before
selection. If platform subnet permissions cannot support a Finance-owned endpoint, stop and decide
the smallest jointly owned network addition; do not improvise a second VPC or peering path.

### Knowledge and providers

Data loss approval applies to former Principal-owned application data, not to product readiness.
Finance must build or promote fresh active Finance and Tax Qdrant collections through the offline
versioned release workflow, create new least-privilege keys, and pass collection readiness and
retrieval gates. The platform never builds or owns those collections.

Qualify `credential_free` first. Owner-only OpenAI, Massive, and Tavily activation remains a
separate Finance provider-rights gate with new-project secrets and exact account approvals.

## 8. Cloud Run attachment posture

Both services must satisfy the adopted `gcp-cloud-run-v1` readback:

- exact new Finance project number and bundle region;
- exact Shared VPC network/subnet and `ALL_TRAFFIC` egress;
- internal ingress and enabled Invoker IAM checks;
- no `allUsers` or `allAuthenticatedUsers` Invoker grant;
- exact platform edge caller granted unconditional `roles/run.viewer` and `roles/run.invoker` on
  each selected service only;
- labels `state_owner=application`, `application_id=finance-assistant`, and
  `environment=qualification` for Candidate Source or `environment=staging` for Accepted Source;
- exact `comfforts.com/identity-audience` annotation and
  `APP_PLATFORM_ASSERTION_AUDIENCE` value on both services;
- provider-ready serving revisions and provider-derived `run.app` targets; and
- Finance-owned deletion protection, scaling, runtime identity, secrets, and release controls.

Both target URIs must remain provider-visible for edge invocation; direct ordinary-visitor access
is denied by internal ingress and IAM. The frontend has no database or provider-secret access. The
backend alone receives Cloud SQL, Qdrant, and approved provider permissions.

The label transition is an application-owned workload reconciliation, not evidence promotion. The
project identity does not select the label, and neither allowed value proves its corresponding
Candidate or Accepted Source qualification.

## 9. Ordered delivery slices

Slice 0 starts from updated clean `main`, establishes Finance authority, and exits when that
authority is accepted into the protected integration branch. Slices 1–5 then land there in order,
remain credential-free except for the explicitly approved Candidate Qualification, and produce one
clean committed and pushed candidate revision. Any non-`main` revision can produce only Candidate
evidence for its exact latest SHA. The cumulative integration revision must pass Candidate
Qualification before it may merge to `main`; the merge produces a distinct Accepted Source SHA
that inherits no release claim. Slice 6 runs staging Release Qualification only from that exact
clean `main` revision. An evidence branch is created only after that run to record the result and is
not itself release-qualified. M12 closes only when the evidence is accepted on `main`. Every branch
follows the repository's semantic naming convention.

### Platform capability — implemented; live-application gate remains open

Repository: App Platform

- ADR-017 and the Version 3 root-plus-additional handoff are accepted and implemented;
- target-stage validation, generic request compilation, every-target readback, atomic activation,
  plural fixture behavior, and fixture qualification have passed platform-owned release gates; and
- Finance Candidate Qualification and joint Accepted Source release qualification remain open.

**Gate consumed by Finance:** exact platform interfaces and fixture results remain readable. No App
Platform repository change or selection is a Finance Slice 0 prerequisite, and no new generic
platform implementation is a Finance implementation prerequisite. Registration/operator
coordination begins only when the committed Finance Candidate revision reaches its qualification
gate.

### Finance Slice 0 — authority and destination decisions

Branch: `docs/app-platform-adoption-authority`

- add `PR-018`, accept `ADR-031`, add `M12`, and define `EVAL-21`;
- record that the former deployment is unavailable and data continuity is not required;
- select the new project, multi-attachment mapping, fresh Principal bootstrap, network/database
  topology, cleanup boundary, Candidate/Accepted Source procedure, and production non-goals; and
- pin Application Handoff Request v1, the Version 3 lifecycle schemas, Version 2 generation
  projection, exact platform revision, schema digests, generation, and qualification evidence.

**Exit:** the Finance authority passes required checks and is accepted into the protected
`feat/app-platform-migration` branch; no App Platform change, registration, deployment, cleanup, or
cloud mutation has occurred.

### Finance Slice 1 — contracts and lifecycle guards

Branch: `feat/app-platform-handoff-contracts`

- implement the Version 3 integration-bundle consumer and Application Handoff Request v1 builder;
- emit required root `web` plus complete additional `api` data from exact Finance target readback;
- validate canonical order, unique IDs/resources/mounts, forwarding modes, source and monotonic
  attachment revisions, and exact bundle binding;
- add ownership/adoption manifests and detachment guards; and
- add command-substitution tests proving active or partial registration blocks destruction before
  mutation.

**Exit:** Finance cannot emit an invalid or partial request or permit teardown without accepted
detachment evidence; it does not generate platform-owned compiled documents.

### Finance Slice 2 — platform identity and empty-store Principal

Branch: `feat/platform-identity-bootstrap`

- implement the platform assertion Adapter and shared verifier;
- add the verifying frontend runtime;
- update backend identity access and schema version 6 for optional display metadata and bounded
  bootstrap provenance;
- implement the short-lived, browser-authenticated, single-use empty-store owner bootstrap after
  candidate route activation; and
- retain the complete EVAL-19 authorization matrix with new platform fixtures.

**Exit:** both targets independently reject invalid identity; the new owner has a fresh Principal
and no former data.

### Finance Slice 3 — new-project foundation

Branch: `feat/platform-project-foundation`

- add project-parameterized bootstrap, state, WIF, registry, identities, budget, secrets, Cloud SQL,
  migration, retention, and PSC modules;
- remove old project IDs from active deployment configuration;
- consume platform network facts only from the validated bundle; and
- prove reviewed plans contain only Finance-owned resources and no Platform State mutation.

**Exit:** the new project foundation and empty managed state are reproducible and isolated.

### Finance Slice 4 — two attachment workloads

Branch: `feat/platform-application-attachments`

- split the mixed backend deployment package so application bundle/handoff behavior remains under
  `backend/src/ai_finance_assistant/platform_integration/` and provider/Terraform/lifecycle tooling
  becomes an independently installable package under `infrastructure/python/`;
- exchange only digest-bound versioned Finance documents across that seam; the infrastructure
  package never imports the backend and never manages the former M11 deployment;
- build and test-deploy `finance-frontend` and `finance-backend` through separate Finance-owned
  definitions; test deployment is local, synthetic, or disposable and is not Candidate evidence;
- apply exact shared audience/network and per-target caller grants;
- preserve web `/finance_assistant` and backend `/api` origin contracts;
- run schema migrations before backend traffic; and
- generate one Application Handoff Request v1 only from two passing Finance provider readbacks.

**Exit:** the package seam and both attachments pass deterministic policy, runtime, and
application-side readback tests; a complete test request can be produced only from both passing
readbacks. Neither target is registered, Candidate-qualified, or treated as the exact Candidate
deployment.

### Finance Slice 5 — knowledge and Candidate Qualification

Branch: `feat/platform-adoption-qualification`

- release and qualify fresh Finance/Tax collections and keys before workload deployment;
- deploy the exact clean committed and pushed Candidate Source targets with
  `environment=qualification`;
- produce the Candidate Source Application Handoff Request and use the platform compiler and
  registration path under separately approved joint authority;
- qualify longest-mount routing, static assets, REST, SSE, uploads, product journeys, identity,
  authorization, direct-origin denial, failure isolation, accessibility, and redaction;
- test frontend absent/backend present, backend absent/frontend present, one wrong audience, one
  public Invoker grant, stale source, incomplete additional set, duplicate mounts, and reversed
  input ordering;
- exercise complete-generation rollback and restore the reviewed predecessor; and
- emit separate secret-free Candidate EVAL-21 and AP-EVAL-M9-10 evidence for exact revisions,
  generation, bundle/request/target/image digests, results, failures, skips, and limitations.

**Exit:** every credential-free prerequisite passes and the exact Candidate Source revision passes
joint Candidate Qualification before its cumulative implementation merges to `main`. This is
Candidate evidence only, not staging Release Qualification.

### Finance Slice 6 — Accepted Source staging adoption evidence

Branch: `evidence/platform-staging-adoption`

From the exact clean merged Finance `main` revision produced after Candidate Qualification,
reconcile both targets to `environment=staging`, emit a new request bound to that Accepted Source
revision, and run staging Release Qualification by repeating the complete joint gate. After that
main-revision run completes, create the evidence branch from the qualified revision and record
AP-EVAL-M9-10 and Finance EVAL-21 release evidence at the same revisions and digests. The evidence
branch itself is not release-qualified. Slice 6 cannot exit without the exact Finance main revision.
Exercise and restore whole-generation rollback. Do not change implementation during qualification;
a defect returns to a new reviewed implementation slice and invalidates the affected
candidate/release evidence.

## 10. Staging adoption sequence

### Candidate Source gate before Finance merge

1. Read back the accepted platform qualification, separate multi-attachment fixture qualification,
   active platform revision and Version 2 Registration Generation, owner-only member baseline, and
   absence of a Finance registration.
2. Create and qualify the new Finance project foundation through Finance authority. From App
   Platform, connect that existing project once; this creates no Finance runtime or route.
3. Run `application-integration-check` with the exact project, `finance-assistant`,
   `/finance_assistant`, `restricted`, `required`, the active source/generation, and
   `HANDOFF_VERSION=3`.
4. Run `platform-outputs` with the same values and privately transfer the exact canonical Platform
   Integration Bundle v3 and its digest without editing it.
5. Finance validates the bundle, applies the fresh database and both Candidate Source workloads,
   labels both targets `environment=qualification`, migrates the empty schema, releases knowledge,
   and reads back both targets.
6. Finance emits one canonical Application Handoff Request v1 containing root `web` and complete
   additional `api` entries.
7. The Platform Operator runs `application-handoff-check`, then `application-handoff`, inspects the
   compiled Version 3 attachment bundle and registration intent, and runs `platform-register`.
   Registration independently reads both targets and activates neither mapping unless both pass.
8. Run standalone `make bootstrap-owner`, require the operator to validate the live backend and
   schema-v6 singleton, use and remove its temporary Data API/IAM database capability, complete the
   Platform logout/login ceremony, consume the challenge through the dedicated route, and read back
   the atomically created owner plus immutable application-operation evidence; then qualify login,
   restricted admission, both application-side verifiers,
   longest-mount routing, product parity, direct-origin denial, data isolation, provider gates,
   failure isolation, accessibility, redaction, and application permissions.
9. Exercise whole-generation rollback and restore the reviewed predecessor. Preserve separate
   least-data Candidate Qualification evidence in both repositories.
10. Merge the exact Finance candidate revision only after that gate passes. Any source change after
    qualification requires the affected candidate checks to run again.

### Accepted Source release gate after Finance merge

1. From clean accepted Finance source, reconcile both services to `environment=staging` without
   transferring their runtime or state ownership.
2. Rerun integration readiness and generate a current Version 3 integration bundle bound to the
   active platform revision and generation.
3. Finance emits a new Application Handoff Request v1 with the accepted Finance source revision and
   a monotonic attachment revision; App Platform recompiles and atomically registers the complete
   `web`/`api` set.
4. Repeat the complete posture, route, identity, application-authorization, isolation, product,
   direct-origin, failure, rollback, and restoration gate.
5. Record AP-EVAL-M9-10 and Finance EVAL-21 release evidence at the same exact revisions, request,
   bundles, target/image digests, and active generation. Leave Finance active only if the accepted
   plan selects that final state.

Stop before operation if Finance is not selected under matching W12 and Finance authority; either
platform or multi-attachment fixture qualification is absent or stale; the integration bundle is
not Version 3 or names a different project, policy, source, or generation; either target uses the
wrong stage label or fails readback; the request is incomplete; the platform compiler changes its
published family unexpectedly; or the exact candidate/release rollback and restoration entry point
is unavailable.

## 11. EVAL-21 gates

| Gate | Required evidence |
| --- | --- |
| 21-01 authority and contracts | Matching Finance/platform authority, exact revisions, Application Handoff Request v1 and lifecycle v3 schema digests, Version 2 generation, no mixed handoff versions |
| 21-02 attachment atomicity | Required root `web`, complete additional `api`, canonical ordering, compiler-derived optional-ID equality, every-target readback, longest-mount routing, no output/activation when either target is invalid |
| 21-03 identity and authorization | Independent web/API assertion verification, JWKS failure/rotation, owner bootstrap, unknown-subject denial, membership not treated as Finance role |
| 21-04 project and network | Exact new project, state isolation, Shared VPC/all egress, caller IAM per target, direct-origin denial, private database path |
| 21-05 product parity | Browser/static navigation, REST, SSE replay/reconnect, uploads, Assistant, Portfolio, Market, Goal, History, Inspector, accessibility, telemetry |
| 21-06 knowledge, privacy, and rights | Fresh active collections, no secret/assertion/session/member/data in evidence, credential-free pass, separately bounded live-provider pass if requested |
| 21-07 lifecycle and rollback | Candidate `qualification` gate before merge, Accepted Source `staging` gate after merge, whole-pair generation rollback/restoration, application rollback, predecessor retention, detach readback, destruction refusal while active |
| 21-08 truthful status | No claim of old data continuity, production readiness, old-project cleanup, or production activation from staging evidence |

Any partial activation, identity bypass, public origin, cross-Principal access, wrong target owner,
wrong project/network/audience, provider-rights expansion, stale bundle, state-owner conflict,
failed rollback, or prohibited evidence data blocks adoption.

## 12. Production activation

Production is greenfield platform work, not a cutover from a live Finance edge:

1. App Platform completes its production ownership/readiness authority and creates the production
   environment in Platform State.
2. Finance creates distinct production Application State in the new project or an explicitly
   selected production project; staging bundles and evidence never qualify it.
3. App Platform emits a production Version 3 integration bundle, Finance returns its production
   Application Handoff Request, and the platform compiler produces and qualifies the complete
   `web`/`api` family before DNS creation.
4. App Platform creates `apps.comfforts.com` DNS/TLS only after the shared edge and Finance route
   pass pre-publication readback.
5. Qualify the owner journey and provider-rights posture at the production route.
6. On failure, roll back the whole Registration Generation or suspend Finance. There is no assumed
   legacy IAP edge or old DNS record to restore.

Production remains owner-only/private until a separate Finance release approves broader access and
provider rights. Backup/PITR, HA, disaster recovery, load/soak, SLOs, and incident rehearsal remain
separate production-hardening gates.

## 13. Old-project cleanup audit

Cleanup is separate from adoption and begins read-only. For the former project
`comfforts-369117`, inventory:

- Terraform backend buckets, keys, locks, saved recovery material, and state lineages;
- Cloud Run services/jobs, Cloud SQL, VPC/subnets, service networking, PSC/NEG/load-balancer
  residue, addresses, certificates, and DNS-related configuration;
- service accounts, IAM bindings, Workload Identity Federation, GitHub variables/environments, and
  deploy identities;
- Artifact Registry images, Secret Manager metadata/versions, budgets, logs, and evidence buckets;
- Qdrant keys/aliases and other external resources referenced by the old project; and
- registrar readback proving `apps.comfforts.com` is absent.

Compare provider readback to protected Terraform state and the M11 inventory. Classify every item as
absent, retained evidence, shared/non-Finance, safe-to-delete Finance residue, or unresolved. No
cleanup command is authorized by this plan.

Destruction requires a separate exact owner-approved manifest and should remove only confirmed
Finance residue. Whole-project deletion is prohibited unless the project is proven Finance-only,
all protected evidence/rollback obligations are resolved, billing/IAM impacts are reviewed, and
the owner explicitly authorizes deletion. Historical M11 evidence remains in Git even when live
resources are gone.

## 14. Non-goals

- No migration of former Principal-owned data or identity.
- No import or transfer of former Finance edge resources into Platform State.
- No anonymous or generally available launch.
- No platform role/membership as a Finance role or provider right.
- No shared Terraform backend, dual state ownership, public database IP, or Finance mutation of
  Platform State.
- No seventh LangGraph agent or change to deterministic financial arithmetic.
- No cloud cleanup, project deletion, DNS creation, registration, deployment, or teardown from an
  implementation pull request.

## 15. Owner decisions still required

1. Exact destination GCP project ID/number, organization/folder, billing, region, budget, and
   project-creation owner.
2. Exact App Platform W12 selection, operated platform revision/generation, Version 3 schema
   digests, and readable platform/fixture qualification records.
3. Final catalogue title/summary and confirmation of `restricted`, `required`, and `unlisted`.
4. Final service names and the proposed `web`/`api` mounts and forwarding modes.
5. Frontend verification implementation family and its dependency/runtime policy.
6. Fresh Cloud SQL PSC topology and whether staging and production share a project.
7. Fresh Qdrant cluster/key/collection destination or an explicitly approved existing external
   cluster.
8. Single-use owner bootstrap procedure and optional display metadata.
   Decide explicitly whether the Candidate-created owner Principal is retained into the Accepted
   Source staging release or reset and re-bootstrapped.
9. Candidate Source branch/merge procedure, platform rollback/restoration entry point, accepted
   detachment evidence shape, and minimum predecessor retention.
10. Exact old-project cleanup scope and whether whole-project deletion may later be proposed.

Until Finance adoption authority is accepted into the protected integration branch and a committed
Candidate revision implements the required decisions, the correct work remains Finance
documentation and deterministic compatibility implementation—not registration or cloud mutation.
App Platform operator coordination starts at Candidate Qualification, not at Finance Slice 0.
