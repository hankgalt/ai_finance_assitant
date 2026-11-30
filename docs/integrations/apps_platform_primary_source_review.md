# Apps Platform primary-source review

Status: **Research note for future Finance Assistant adoption planning; not a Finance requirement,
decision, registration, implementation plan, release approval, or authority to operate either
system**

Reviewed: 2026-11-27

Historical snapshot: this review is intentionally pinned to the pre-ADR-017 interface. It is
superseded for current planning by the
[2026-11-28 App Platform update review](apps_platform_update_review_2026-11-28.md); its old blockers
remain useful as change history but are not current platform facts.

## Review baseline and method

This review uses only first-party material in the canonical
[`comfforts/apps-platform`](https://github.com/comfforts/apps-platform) repository. All platform
citations are pinned to current `main` revision
[`2dc261a6a373b2c96514f0358cf2d408c1cbde9e`](https://github.com/comfforts/apps-platform/tree/2dc261a6a373b2c96514f0358cf2d408c1cbde9e)
(`docs(m9): sequence staging adoption and recovery (#31)`). The platform documents say the Accepted
Source staging platform and fixture qualification was performed at the earlier revision
`b43333756b509d0f35cb82938a13f6abc459f7c4`; they do **not** claim that a real application has been
adopted. Current AP-M9-W12 is planned and application-neutral
([documentation status and evidence boundary, lines 1-10](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/README.md#L1-L10),
[W12 status, lines 1-22](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/plans/ap_m9/w12_real_application_staging_adoption.md#L1-L22)).

The Finance-side
[`app_platform_migration_handoff.md`](app_platform_migration_handoff.md),
[`app_platform_migration_assets.md`](app_platform_migration_assets.md), and
[`app_platform_migration_starting_prompt.md`](app_platform_migration_starting_prompt.md) were read
only to identify adoption questions. They are supporting or historical Finance review inputs and
are not used as evidence for a platform claim. In particular, they pin platform revision
`22f32da...`, which is
older than this review baseline; their proposed field mappings and readiness findings must be
revalidated rather than carried forward.

Labels used below:

- **Explicit platform requirement** — stated by an accepted platform authority, current runbook,
  contract, or implementation boundary.
- **Inference for Finance planning** — a conclusion drawn from multiple official sources; it is not
  a Finance decision.
- **Uncertainty / drift** — the official sources expose a gap, incomplete lifecycle, or version
  mismatch that must be resolved before adoption.

## Executive finding

The current platform supplies a qualified **staging platform and cross-project fixture path**, an
active Version 2 contract family, and an application-neutral adoption runbook. It is not yet ready
to accept Finance Assistant unchanged:

1. **Explicit platform requirement:** both repositories must first approve matching adoption and
   rollback authority; the application remains owner of its project, runtime, state, secrets, data,
   principals, permissions, and destruction
   ([adoption readiness and ownership, lines 17-48](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/runbooks/application_adoption.md#L17-L48)).
2. **Explicit current blocker:** real-application target readback still requires the fixture-only
   `environment=qualification` label. W12 must replace that with environment-derived staging
   validation before any real deployment
   ([adoption runbook, lines 24-34](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/runbooks/application_adoption.md#L24-L34),
   [provider implementation, lines 849-867](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/infrastructure/operator/provider_commands.py#L849-L867)).
3. **Uncertainty / drift:** the core Version 2 Registration Set permits 1-16 attachments, but the
   current real-application operator path accepts one attachment bundle and constructs exactly one
   attachment. A two-attachment Finance web/API design cannot be assumed to work through the current
   W12 interface
   ([registration schema, lines 247-255](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/contracts/schemas/registration-set.v2.schema.json#L247-L255),
   [operator construction, lines 666-710](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/infrastructure/operator/integration.py#L666-L710)).
4. **Explicit scope boundary:** production remains disabled until ownership of
   `apps.comfforts.com` and every conflicting resource is reconciled. Current production preparation
   must stop with `OWNERSHIP_TRANSFER_REQUIRED`; W12 is staging adoption, not production-edge
   transfer
   ([system design, lines 934-939](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/03_system_design.md#L934-L939),
   [production runbook, lines 865-877](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/runbooks/environment_lifecycle.md#L865-L877)).

Accordingly, the supported planning posture is a non-production, no-state-transfer adoption after
the platform blocker and application-side authority are closed. This review does not decide whether
Finance should adopt that posture.

## 1. Resource and state ownership

### Shared platform resources

**Explicit platform requirement.** Platform State exclusively owns hostname-level edge resources,
catalogue, routing, admission, and edge-only connectors. The Shared Edge boundary includes
hostname-level DNS intent, addresses, TLS, HTTP-to-HTTPS behavior, load balancing, root catalogue,
reserved platform paths, registration-derived routes, and admission
([Shared Edge boundary, lines 137-152](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/03_system_design.md#L137-L152),
[exclusive ownership table, lines 619-638](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/03_system_design.md#L619-L638)).

The platform project also owns the Shared VPC host network, regional application subnet, Cloud
Router and NAT. An application project is attached as a service project, but that connection does
not transfer ownership of the application's service, IAM policy, billing, data, or Terraform state
([cross-project topology, lines 190-203](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/03_system_design.md#L190-L203)).
Platform-owned identity resources include the OAuth flow and client, Platform Sessions, assertion
signer and JWKS publication, plus Platform Member Directory infrastructure and operational data;
these do not become application users or permissions
([ADR-006, lines 25-47](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/adr/006-edge-managed-google-oidc-and-application-bound-assertions.md#L25-L47),
[ADR-015, lines 31-48](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/adr/015-platform-member-directory-and-explicit-identity-delivery.md#L31-L48)).

### Application-owned resources

**Explicit platform requirement.** The application retains its project, runtime, image, release,
data, secrets, providers, endpoint policy, Terraform state, Application Principal mapping, users,
roles, permissions, Feature Entitlements, rollback, and destruction. Application State must create
and maintain the Cloud Run target and target IAM; the platform receives only non-secret references
and provider readback. Neither side reads or mutates the other's Terraform state
([attachment ownership, lines 154-175](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/03_system_design.md#L154-L175),
[adoption ownership table, lines 36-48](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/runbooks/application_adoption.md#L36-L48)).

The State Ownership Manifest records one canonical resource reference under one owner. Application
attachments are `referenced`, not platform-managed; a reference is not state or management
authority
([manifest schema, lines 89-140](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/contracts/schemas/state-ownership-manifest.v1.schema.json#L89-L140)).

**Inference for Finance planning.** A staging registration should not import or transfer any
Finance runtime, data, provider, or edge state. If a later production plan transfers an existing
shared-edge resource, the platform rule is that it must first leave its current state before a new
state assumes it; dual ownership is prohibited. The platform's current W12 plan does not authorize
that production transfer.

## 2. Google authentication, OAuth, and application identity

### Platform-owned Google flow

**Explicit platform requirement.** The Shared Edge is the sole platform-route Google OIDC boundary.
It uses authorization code with PKCE, validates Google provider tokens, owns callback/failure
behavior and logout, and accepts consumer Google and Google Workspace accounts. The browser receives
an opaque host-only `Secure`, `HttpOnly`, `SameSite=Lax`, `/` cookie backed by minimal Firestore
session state; the session expires absolutely after eight hours. The platform stores no Google
access or refresh token
([ADR-006, lines 25-39](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/adr/006-edge-managed-google-oidc-and-application-bound-assertions.md#L25-L39)).

Each environment has a distinct OAuth client. Deployment handles branding, Web client, and Secret
Manager version as three manual, reviewed checkpoints. It asks for the client ID, never the client
secret, and requires exactly one enabled secret version
([environment isolation, lines 1-19](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/runbooks/environment_lifecycle.md#L1-L19),
[OAuth checkpoint, lines 215-223](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/runbooks/environment_lifecycle.md#L215-L223)).
For Identity Delivery `optional` or `required`, the application-scoped integration bundle contains
the OAuth client identifier, issuer, JWKS URI, redirect URI, application audience, and edge-caller
reference. Public `none` uses null identity values. The bundle never contains the OAuth client
secret or a secret reference
([lifecycle contract, lines 61-75](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/contracts/lifecycle/README.md#L61-L75),
[bundle schema, lines 107-156](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/contracts/lifecycle/schemas/platform-integration-bundle.v2.schema.json#L107-L156)).

The application does not receive the Google authorization code, Google token, or platform OAuth
secret. Authenticated and restricted routes start edge-owned login; a public-optional application
must offer an explicit `/_platform/login?return_to=...` action. Platform logout deletes the Platform
Session but does not promise to log the visitor out of Google
([adoption runbook, lines 185-205](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/runbooks/application_adoption.md#L185-L205)).

### Application assertion verification and authorization

**Explicit platform requirement.** When identity delivery is enabled, the edge removes any
visitor-supplied `X-Comfforts-Verified-Identity` value and supplies a short-lived ES256 assertion
bound to the exact application audience. The application must independently verify the Version 2
contract, signature via HTTPS JWKS, issuer, audience, time bounds, key selection, and refresh. It
then keys its immutable Application Principal by verified issuer plus subject; email is not the
principal key. Platform membership is not an application role, provider permission, or Feature
Entitlement
([adoption verification, lines 207-240](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/runbooks/application_adoption.md#L207-L240),
[verification implementation, lines 149-223](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/edge/verification.py#L149-L223)).

The platform profile uses assertions with at most a 60-second lifetime, at most 30 seconds of clock
skew, 15-minute JWKS caching, a single refresh on an unknown key, a 24-hour public-key overlap, and
rotation at least every 90 days
([system design, lines 402-413](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/03_system_design.md#L402-L413)).

Existing IAP or application-managed Google login may remain on an existing deployment, but it must
be removed or isolated from the platform route before its claims are treated as platform-route
application identity. A public application may retain a separate application-owned OAuth client,
but account linking is a separately reviewed application concern
([system design, lines 415-423](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/03_system_design.md#L415-L423),
[adoption runbook, lines 242-244](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/runbooks/application_adoption.md#L242-L244)).

**Inference for Finance planning.** Finance adoption authority must separately choose Principal
continuity, role provisioning, and coexistence/rollback behavior between its present identity path
and the platform assertion. The platform contract does not make that choice and does not supply
application authorization.

## 3. Registration modes, routes, route intent, and attachments

### Stable identity and exact policy matrix

**Explicit platform requirement.** `application_id` is stable for the application's lifetime,
unique per environment, and reserved through detachment and retirement. It is 3-63 lowercase
letters, digits, or hyphens, beginning with a letter and ending with a letter or digit. It binds
bundle fields, target ownership, service label, audience, and generation ownership
([adoption runbook, lines 50-76](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/runbooks/application_adoption.md#L50-L76)).

Version 2 accepts exactly these pairs:

| Admission Mode | Identity Delivery | Platform behavior |
| --- | --- | --- |
| `public` | `none` | Anonymous; no Platform Identity. |
| `public` | `optional` | Anonymous remains allowed; identity only after deliberate platform login. |
| `authenticated` | `required` | Valid Platform Identity required; platform membership is irrelevant. |
| `restricted` | `required` | Valid Platform Identity plus an active environment member required. |

Every other pair is invalid. Catalogue visibility (`listed` or `unlisted`) is independent of
admission, identity delivery, and application authorization
([adoption matrix, lines 78-90](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/runbooks/application_adoption.md#L78-L90),
[bundle schema enforcement, lines 55-75](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/contracts/lifecycle/schemas/platform-integration-bundle.v2.schema.json#L55-L75)).

### Route intent and forwarding

**Explicit platform requirement.** `route_intent` is an input to handoff check and bundle
generation, not an application-created provider route. It is a single canonical top-level prefix,
2-64 characters, matching `^/[a-z0-9][a-z0-9_-]{0,62}$`
([bundle schema, lines 29-53](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/contracts/lifecycle/schemas/platform-integration-bundle.v2.schema.json#L29-L53)).
The root, `/_platform`, and `/.well-known` families are reserved. Uppercase, trailing slashes,
percent encoding, queries, fragments, dot/empty segments, control characters, and Unicode
lookalikes are rejected. A prefix remains reserved while suspended and after retirement
([route model, lines 271-304](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/03_system_design.md#L271-L304)).

An attachment mount is `/` or a canonical relative segment path. Longest segment-bounded mount
selection is the design rule. The only forwarding modes are `preserve`,
`strip_application_prefix`, and `strip_attachment_mount`; arbitrary rewrites or host selection are
not allowed
([system design, lines 288-300](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/03_system_design.md#L288-L300),
[registration-intent schema, lines 40-54](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/contracts/lifecycle/schemas/registration-intent.v2.schema.json#L40-L54)).

The integration bundle fixes the route and admission/identity pair. The application returns a
separate registration intent containing catalogue fields, one attachment ID, mount, and forwarding
mode; the intent must repeat rather than redefine the bundle's application and identity policy
([Version 2 handoff, lines 516-538](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/03_system_design.md#L516-L538),
[registration-intent schema, lines 8-27](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/contracts/lifecycle/schemas/registration-intent.v2.schema.json#L8-L27)).

### Multi-attachment mismatch to resolve

**Uncertainty / drift.** The core Registration Set schema permits 1-16 attachments, and the route
design describes longest-mount selection. However, the active lifecycle contract has a singular
`attachment_id`, the `platform-register` command accepts one attachment bundle, and the operator
implementation always emits an `attachments` array containing one entry
([registration command, lines 246-262](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/runbooks/application_adoption.md#L246-L262),
[operator implementation, lines 666-710](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/infrastructure/operator/integration.py#L666-L710)).

This is a concrete adoption blocker for any plan that assumes separate web and API attachments.
Before Finance authority names a topology, the Platform Owner should clarify whether W12 will add a
multi-attachment handoff, whether one application-owned gateway attachment is required, or whether
another reviewed contract revision is needed. This review does not select among those options.

### Lifecycle states

**Explicit platform requirement.** Registration lifecycle is only `active`, `suspended`, or
`retired`. A new application is absent until atomic activation; candidate publication is not a
fourth lifecycle state. Detachment maps to reversible suspension. Retirement is terminal, and both
application ID and route remain reserved
([lifecycle rules, lines 547-570](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/03_system_design.md#L547-L570)).

**Uncertainty / drift.** Any older Finance planning value such as `staged` is not a valid current
Version 2 registration lifecycle value and must not be copied into an adoption contract.

## 4. `gcp-cloud-run-v1` adapter expectations

**Explicit platform requirement.** The supported real target is the inert URN
`urn:comfforts:app-platform:gcp:cloud-run:<project-number>:<region>:<service-name>`, never a caller-
supplied URL or Terraform address. Provider readback resolves only that exact service and verifies
readiness, owner, audience, canonical `run.app` URI, and edge-caller invocation grant
([Cloud Run profile, lines 177-203](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/03_system_design.md#L177-L203),
[resolver implementation, lines 307-374](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/edge/_attachments.py#L307-L374)).

The application-owned service must:

- use the exact bundle project number, region, Shared VPC network and subnet;
- use all-traffic Direct VPC egress through platform-owned NAT;
- allow internal ingress only, keep Invoker IAM enabled, and grant neither `allUsers` nor
  `allAuthenticatedUsers`;
- grant the exact edge-caller unconditional `roles/run.viewer` and `roles/run.invoker` on the
  selected service;
- carry `state_owner=application` and the exact `application_id` label; and
- when identity is `optional` or `required`, expose the exact audience in both
  `comfforts.com/identity-audience` and `APP_PLATFORM_ASSERTION_AUDIENCE`; both are absent for
  public `none`.

These requirements and application-owned release controls are stated in the adoption runbook
([service posture, lines 145-171](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/runbooks/application_adoption.md#L145-L171)).
The edge must still independently verify current provider metadata before forwarding; ordinary
visitors must not be able to invoke the `run.app` origin directly
([runtime enforcement, lines 140-164](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/edge/README.md#L140-L164)).

**Current platform blocker.** Operator readback supports only `staging` and currently rejects any
target whose label `environment` is not the fixture value `qualification`. This is implementation,
not merely stale prose
([provider implementation, lines 775-809 and 849-867](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/infrastructure/operator/provider_commands.py#L775-L867)).
W12 explicitly requires an environment-derived correction without weakening project, region,
Shared VPC, ingress, IAM, audience, or owner checks
([W12 platform work, lines 46-57](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/plans/ap_m9/w12_real_application_staging_adoption.md#L46-L57)).

## 5. Deployment, operations, evidence, and rollback boundaries

### Deployment and operation

**Explicit platform requirement.** Repository merge or contract validation never invokes a cloud
operation. Platform preparation/deployment/status, project connection, bundle generation,
registration, detachment, retirement, qualification, and destruction are distinct operator
operations. Destruction, ownership transfer, production cutover, and scope expansion remain
separately governed
([operator interface and operation boundary, lines 913-979](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/03_system_design.md#L913-L979),
[separate governance, lines 1002-1014](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/03_system_design.md#L1002-L1014)).

Platform commands run from the platform repository, and application deployment commands run from
the application repository. Provider commands name their project explicitly. The Platform
Integration Bundle is non-secret but exact, digest-bound, environment-, generation-, application-,
and source-bound; it is transferred without editing
([handoff procedure, lines 92-143](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/runbooks/application_adoption.md#L92-L143)).

### Evidence

**Explicit platform requirement.** W11 evidence qualifies only the staging platform and fixtures at
the named Accepted Source revision. AP-EVAL-M9-10 will qualify one named real application only after
both repositories authorize and execute the exact handoff. It must bind exact platform and
application revisions, bundle/generation data, route, target posture, admission, identity delivery,
independent application authorization, direct-origin denial, failure isolation, rollback, and
exclusive ownership. Each repository keeps its own least-data evidence
([AP-EVAL-M9-10, lines 1849-1860](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/05_evaluation_strategy.md#L1849-L1860),
[W12 completion evidence, lines 99-115](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/plans/ap_m9/w12_real_application_staging_adoption.md#L99-L115)).

Contract validation, fixture evidence, repository implementation, application deployment, route
activation, and Application Adoption are therefore separate claims. No current source supports a
claim that Finance is adopted, that production is ready, or that an app-owned permission/data
journey is qualified.

### Rollback

**Explicit platform requirement.** Platform activation changes the Cloud Run Shared Edge traffic
pointer to one immutable revision. Whole-generation rollback restores the retained predecessor and
repeats readback; it must not change Application State. The platform objective is restored traffic
assignment and readback within 15 minutes after owner approval, with the prior configuration,
revision, and replaced attachment retained at least 24 hours. Provider partial failure stops for
inspection; there is no automatic rollback, target deletion, state push, unlock, or DNS change
([generation activation and rollback, lines 572-603](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/03_system_design.md#L572-L603)).

Application release and target rollback remain application-owned. When a target is replaced, the
application keeps the current target available, deploys the replacement, activates a new complete
generation, and retains the old target through the acceptance/rollback window. Failure before
activation leaves the old generation authoritative
([replacement sequence, lines 227-269](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/03_system_design.md#L227-L269)).

**Uncertainty / drift.** Whole-generation rollback exists in implementation and qualification, but
the current closed public operator command surface has no standalone `rollback` operation
([CLI operation choices, lines 77-109](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/infrastructure/operator/cli.py#L77-L109)).
Before a real-application plan treats rollback as an operator-ready recovery action, the Platform
Owner should identify the exact supported entry point, approval, retained predecessor, and evidence
procedure at the adopted revision.

**Inference for Finance planning.** A useful adoption plan must state separately: application
release rollback, platform generation rollback, staging detachment/reactivation, and any future
production DNS/state rollback. The platform's generation rollback does not by itself restore an
application's former identity mapping, data, IAP configuration, DNS, or Terraform ownership.

## 6. Onboarding and offboarding sequence

### Supported onboarding sequence

**Explicit platform requirement.** The current cross-owner order is:

1. Obtain matching platform and application-repository adoption and rollback authority; select one
   stable application ID, application project, route, admission mode, Identity Delivery, and
   catalogue visibility.
2. Read back the qualified Accepted Source staging platform, active revision and Registration
   Generation.
3. Run `platform-connect-project` once for the existing application project. This attaches it to
   the Shared VPC but creates no runtime or route.
4. Run `application-handoff-check`; resolve all platform, project, network, IAM, service, source,
   generation, and identity blockers.
5. Run `platform-outputs` with the same values and transfer the exact Version 2 integration bundle.
6. The Application Owner deploys and reads back its service and state, implements assertion
   verification and application authorization, and returns a Version 2 attachment bundle and
   registration intent.
7. The Platform Operator inspects the three documents and runs `platform-register`, which validates
   current target posture and atomically activates one complete generation.
8. Verify route/catalogue policy, applicable anonymous/login/member behavior, identity verification,
   application permissions, direct-origin denial, failure isolation, status, and rollback; then
   record separate revision-scoped evidence.

This order is the W12 cross-owner journey
([W12 sequence, lines 59-85](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/plans/ap_m9/w12_real_application_staging_adoption.md#L59-L85))
and is restated by the operator runbook
([connect-an-application sequence, lines 315-341](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/runbooks/environment_lifecycle.md#L315-L341)).

### Supported application removal and recovery

**Explicit platform requirement.** `platform-detach` is reversible suspension: it removes catalogue
and target routing, preserves the application ID and route, invokes no target, and permits later
redeploy/reattach. Application assets may be destroyed only through the application repository
after detachment readback. `platform-retire` is terminal and retains an ID/route tombstone
([adoption runbook, lines 268-281](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/runbooks/application_adoption.md#L268-L281),
[system design, lines 1112-1117](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/03_system_design.md#L1112-L1117)).

Platform environment destruction refuses active attachments and never destroys Application State.
It may leave state backends, evidence, signing/recovery material, and the Shared VPC
host/network/subnet; connected application projects are outside normal platform-destruction scope
([environment destruction, lines 840-863](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/runbooks/environment_lifecycle.md#L840-L863)).

### Full offboarding gap

**Uncertainty / drift.** The implemented Make interface exposes project connection, detach, and
retire but no project-disconnect operation
([Make targets, lines 92-116](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/Makefile#L92-L116)).
The official backlog states that no bounded workflow exists to disconnect an unused fixture project
from the platform network; proposed disconnect/clean commands are backlog only and cannot authorize
an operation
([backlog, lines 170-217](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/07_back_log.md#L170-L217)).

**Inference for Finance planning.** Detach/retire plus Finance-owned runtime destruction is the
currently supported application removal boundary, not complete project/network offboarding. If a
Finance plan requires removal of the service-project association or subnet IAM grants, that needs
new platform authority and implementation; it must not be improvised from the backlog.

## 7. Required closures before a Finance adoption plan can claim readiness

These are findings from platform authority, not decisions about Finance requirements:

1. **Joint authority:** record the exact Finance adoption/rollback authority and the matching
   AP-M9-W12 platform selection. Discussion or this review is insufficient.
2. **Pin exact revisions:** replace the Finance packet's `22f32da...` platform baseline with the
   exact adopted platform revision and separately record the revision whose staging qualification
   is being relied upon. Current `main` (`2dc261a...`) is newer than W11's qualified `b433337...`.
   Until the first real external adoption releases Version 2, the platform permits an atomic,
   compatible Version 2 correction; incompatible changes require a new major version
   ([contract versioning, lines 118-130](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/contracts/README.md#L118-L130)).
3. **Close the target-label blocker:** merge and pass the platform's environment-derived target
   validation slice before generating a real-application bundle.
4. **Resolve attachment topology:** obtain a platform-owned answer for the current single-attachment
   operator path versus the core multi-attachment schema before naming Finance web/API mounts and
   forwarding behavior.
5. **Use current Version 2 vocabulary:** exact admission/Identity Delivery pair, stable application
   ID, canonical route, singular current handoff artifacts, and only `active`/`suspended`/`retired`
   lifecycle values.
6. **Define application-owned identity behavior:** assertion verification, Principal continuity,
   roles/permissions, retained-data ownership, current-login isolation, and application rollback
   remain Finance-owned evidence.
7. **Prove adapter posture:** exact project connection, service readiness, Shared VPC/subnet,
   internal ingress, all-traffic egress, edge-caller IAM, labels, audience, and direct-origin denial.
8. **Keep staging and production separate:** W12 transfers no production edge or Application State.
   Any `apps.comfforts.com` ownership/state/DNS cutover remains a later, separately approved action.
9. **Do not overclaim offboarding:** detachment and retirement exist; application-project
   disconnection does not. State what will remain connected or add separately accepted platform
   work.
10. **Record evidence in both repositories:** pass AP-EVAL-M9-10 at exact revisions without copying
    secrets, sessions, assertions, member data, Terraform state, saved plans, provider payloads, or
    application data into ordinary evidence.

## Source index

The most directly controlling official sources for an adoption review are:

- [Application adoption runbook](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/runbooks/application_adoption.md)
- [System design](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/03_system_design.md)
- [AP-M9-W12 plan](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/plans/ap_m9/w12_real_application_staging_adoption.md)
- [Environment lifecycle runbook](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/runbooks/environment_lifecycle.md)
- [Contract index](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/contracts/README.md)
- [Lifecycle contract index](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/contracts/lifecycle/README.md)
- [Version 2 integration bundle schema](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/contracts/lifecycle/schemas/platform-integration-bundle.v2.schema.json)
- [Version 2 attachment bundle schema](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/contracts/lifecycle/schemas/application-attachment-bundle.v2.schema.json)
- [Version 2 registration-intent schema](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/contracts/lifecycle/schemas/registration-intent.v2.schema.json)
- [Version 2 Registration Set schema](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/contracts/schemas/registration-set.v2.schema.json)
- [Accepted Google OIDC/assertion decision](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/adr/006-edge-managed-google-oidc-and-application-bound-assertions.md)
- [Accepted member-directory/identity-delivery decision](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/adr/015-platform-member-directory-and-explicit-identity-delivery.md)
- [AP-EVAL-M9-10 evidence gate](https://github.com/comfforts/apps-platform/blob/2dc261a6a373b2c96514f0358cf2d408c1cbde9e/docs/05_evaluation_strategy.md#L1849-L1860)
