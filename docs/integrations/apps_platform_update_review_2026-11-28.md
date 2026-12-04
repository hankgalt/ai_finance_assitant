# Apps Platform update review — 2026-11-28

Status: **Supporting primary-source findings that informed PR-018, ADR-031 through ADR-033, M12
through M14, and EVAL-21; this review authorizes no implementation, registration, cloud operation,
or cleanup**

## Baseline and method

This review compares the current Finance-owned
[migration implementation plan](app_platform_migration_implementation_plan.md) and
[earlier primary-source review](apps_platform_primary_source_review.md) with the current canonical
[`comfforts/apps-platform`](https://github.com/comfforts/apps-platform) repository.

The upstream review revision is
[`b408bdfbc496de9d992c75b1e3f983748b7d573f`](https://github.com/comfforts/apps-platform/commit/b408bdfbc496de9d992c75b1e3f983748b7d573f),
committed 2026-11-28T20:43:47-08:00. A clean local checkout and a direct `git ls-remote` read of
`refs/heads/main` both resolved to that revision on 2026-11-28. It is two commits newer than the
Finance documents' `2dc261a6a373b2c96514f0358cf2d408c1cbde9e` platform baseline.

Only primary sources in the upstream repository were used: official requirements, accepted ADRs,
system design, runbooks, lifecycle schemas and validators, operator source, tests, and the exact
revision history. The focused upstream contract/operator suite was also run at `b408bdf...`:

```text
FIXTURES_PROJECT_ID=comfforts-fixtures-nonprod \
FIXTURES_PROJECT_NAME='Comfforts Fixtures Non-Prod' \
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest \
  tests.test_lifecycle_contracts \
  tests.test_application_handoff \
  tests.test_registration_lifecycle \
  tests.test_generation_provider_commands \
  tests.test_local_generation_status

Ran 61 tests in 0.823s — OK
```

That deterministic result supports repository-behavior findings only. It is not cloud, route,
Finance Application Adoption, or production evidence.

## Executive finding

The Finance plan correctly anticipated the platform's major direction: a Version 3 lifecycle
handoff, one Registered Application containing separate `web` and `api` targets, every-target
readback, and atomic activation into the existing Version 2 Registration Set. That platform
prerequisite is now implemented, accepted through ADR-017, and qualified for the platform and four
fixtures. The former single-target and fixture-only-label blockers in the earlier Finance review
are closed at the repository/platform-fixture level
([ADR-017 decision](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/docs/adr/017-exchange-complete-application-attachment-sets.md#L32-L90),
[W12 status](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/docs/plans/ap_m9/w12_real_application_staging_adoption.md#L3-L13)).

The implemented handoff is not the exact shape proposed by the Finance plan. Finance must return
one **Version 1 Application Handoff Request** containing a required root and the complete optional
additional set. Apps Platform's generic compiler derives and publishes the Version 3 Application
Attachment Bundle and Version 3 Registration Intent. The implemented Version 3 documents preserve
their singular root fields and add optional additional arrays; they do not replace the root with
the Finance plan's all-inclusive `attachments[]` and `attachment_bindings[]` arrays
([contract authority](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/contracts/README.md#L96-L132),
[handoff runbook](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/docs/runbooks/application_adoption.md#L250-L303)).

Finance is still not selected or authorized by App Platform, and no real-application Candidate or
Accepted Source qualification has run. W12 remains open at application-owned Slice 7 and joint
release Slice 8. Current `main` is `b408bdf...`, while the platform/fixture Accepted Source release
result named by upstream authority is the earlier
`366c7bfe4a126869a867498acc282da834958ec1`; adoption must bind the exact operated revision and its
readable qualification rather than treating current `main` as implicitly qualified
([readiness boundary](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/docs/runbooks/application_adoption.md#L26-L73)).

## Confirmed upstream changes

### 1. Version 3 multi-attachment handoff is implemented

ADR-017 is Accepted. One application now has one required root target at `/` and zero through
fifteen additional targets. A frontend/backend product remains one application, route, lifecycle,
catalogue entry, Admission Mode, Identity Delivery policy, and assertion audience. Longest
segment-bounded attachment selection remains the core route rule
([ADR-017](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/docs/adr/017-exchange-complete-application-attachment-sets.md#L17-L67),
[system design](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/docs/03_system_design.md#L558-L604)).

The implemented cross-owner documents are:

| Artifact | Producer | Implemented shape and role |
| --- | --- | --- |
| Platform Integration Bundle v3 | App Platform | One application/project/environment binding; declares `root_attachment_required=true` and `maximum_additional_attachments=15`. |
| Application Handoff Request v1 | Finance | Required `root_attachment`; optional complete `additional_attachments`; owns source revision, attachment revision, catalogue choices, resource references, mounts, and forwarding modes. |
| Application Attachment Bundle v3 | App Platform compiler | Required singular root `target`; optional `additional_attachments[]`, each with `attachment_id` and closed `target`. |
| Registration Intent v3 | App Platform compiler | Required singular root `attachment_id`, `mount_path=/`, and `forwarding_mode`; optional `additional_attachment_bindings[]`. |
| Registration Set / generation v2 | App Platform registration | Existing 1–16 attachment application model; the valid V3 family is projected into one complete immutable V2 generation. |

The exact schemas are the
[Platform Integration Bundle v3](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/contracts/lifecycle/schemas/platform-integration-bundle.v3.schema.json),
[Application Handoff Request v1](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/contracts/lifecycle/schemas/application-handoff-request.v1.schema.json),
[Application Attachment Bundle v3](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/contracts/lifecycle/schemas/application-attachment-bundle.v3.schema.json),
and [Registration Intent v3](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/contracts/lifecycle/schemas/registration-intent.v3.schema.json).
For reproducibility, their raw repository-file SHA-256 values at `b408bdf...` are respectively
`2d7b225688baa2b9be5e5c71bd1cc3340bf6ec7a9e6ec3d2853d1f6d96bbc844`,
`5689c0eee50861f11cb61edd3d3b7d81822507f2dbdb3531c2e06af8731c9c2b`,
`16557c7d67e1174f28a8f11bd0da2e76e938d932cb6ced899cd5f17cf4bc2266`, and
`103eb0dd40a371a01a187eef453828d2276d6386c9ebad93b3e3bcaca90ec774`.
These are source-file hashes, not instance bundle digests or operation authority.

For the Finance topology, the request therefore uses `web` as `root_attachment` at `/` and `api`
as one entry in `additional_attachments` at `/api`. The platform compiler derives the two V3
documents. The route `/finance_assistant`, `web` forwarding mode `preserve`, and `api` forwarding
mode `strip_application_prefix` remain schema-valid; the upstream `/finance-assistant` example is
illustrative and does not select Finance values
([runbook example](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/docs/runbooks/application_adoption.md#L305-L330)).

### 2. Validation, readback, and activation are complete-set atomic

The lifecycle layer rejects mixed versions, missing or mismatched optional ID sets, root-ID reuse,
non-root root mounts, duplicate or ambiguous mounts, stale digests, and non-canonical bytes. The
operator then reads every target independently, aggregates redacted attachment-specific failures,
and produces no registration publication when any relationship or target fails
([lifecycle contract](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/contracts/lifecycle/README.md#L79-L108),
[operator validation](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/infrastructure/operator/integration.py#L800-L905)).

Only a fully valid V3 family is projected into the V2 `attachments` array and published as one
immutable generation. Publication is read back and requires an exact whole-generation activation
confirmation; a target failure activates no subset
([projection](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/infrastructure/operator/integration.py#L950-L1015),
[activation](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/infrastructure/operator/integration.py#L1180-L1260)).
Upstream tests cover root-only projection, the two-attachment application, all sixteen attachments,
full-set replacement, preservation of unrelated applications, whole-app detachment, and aggregated
target failures
([tests](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/tests/test_registration_lifecycle.py#L369-L665)).

### 3. Target-stage validation is no longer fixture-only

For the staging Platform Environment, Cloud Run provider readback now accepts exactly
`environment=qualification` for a candidate target or `environment=staging` for a release target,
regardless of whether the project is a fixture or real application project. A label is posture,
not qualification evidence
([provider source](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/infrastructure/operator/provider_commands.py#L775-L879),
[design rule](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/docs/03_system_design.md#L1646-L1659)).

The exact integration-branch revision
`efd0d009490821e7d15bab067d32e6431068c493` passed platform/fixture Candidate qualification, and
main revision `366c7bfe4a126869a867498acc282da834958ec1` passed platform/fixture release qualification.
Those results cover the original three fixtures plus the separate two-target
`fixture-multi-attachment` qualifier. They do not qualify Finance or any other real application
([W12 qualification status](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/docs/plans/ap_m9/w12_real_application_staging_adoption.md#L134-L155),
[fixture boundary](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/docs/runbooks/environment_lifecycle.md#L895-L925)).

### 4. Identity assertion and authorization boundaries are unchanged

Each identity-consuming attachment must independently validate the Version 2
`X-Comfforts-Verified-Identity` assertion: schema, ES256 signature, exact issuer, exact application
audience, time bounds/skew, and key selection/refresh. Invalid identity fails closed; immutable
Finance Principal identity remains verified issuer plus subject, never email. Platform membership
is not a Finance role, provider right, or Feature Entitlement
([adoption runbook](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/docs/runbooks/application_adoption.md#L353-L413)).

The `web` and `api` targets share the application-scoped audience but must satisfy identity posture
and direct-origin denial independently. The Finance plan's shared verifier, verifying frontend
runtime, backend verification, Principal mapping, and independent application authorization remain
aligned. App Platform neither creates Finance Principals nor grants Finance permissions.

### 5. Project, network, and resource ownership are unchanged

The platform owns the Shared VPC host network, regional application subnet, router/NAT, project
connection lifecycle, edge caller, hostname edge, routing, admission, sessions, and assertion
signing. Finance owns its new GCP project, Cloud Run services and service accounts, images, target
IAM, database, Qdrant, secrets, providers, Terraform state, Principal mapping, permissions, releases,
rollback, and destruction. A project connection or target reference transfers no runtime, data,
billing, IAM-policy, or state ownership
([Cloud Run topology](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/docs/03_system_design.md#L185-L207),
[exclusive ownership](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/docs/03_system_design.md#L728-L747)).

Every returned target must independently pass exact project/region, Shared VPC/subnet,
all-traffic Direct VPC egress, internal ingress, readiness, application ownership labels,
edge-caller Viewer/Invoker grants, and assertion-audience readback. Per-attachment project, region,
network, Admission Mode, Identity Delivery, or audience is unsupported
([V3 target posture](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/docs/03_system_design.md#L580-L591)).

### 6. Detachment is application-wide; destruction remains owner-separated

`platform-detach` suspends the whole Registered Application and all of its attachments, removes its
catalogue/routing projection, and preserves its ID, route, and complete attachment set.
`platform-retire` is terminal. Finance may destroy or replace Finance-owned targets only after
detachment is read back, and later reactivation supplies a new complete set. Platform destruction
never destroys Application State
([application lifecycle](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/docs/runbooks/application_adoption.md#L456-L472),
[environment destruction](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/docs/runbooks/environment_lifecycle.md#L947-L970)).

Whole-generation rollback retains and restores the complete reviewed predecessor without mutating
Application State. Provider partial failure stops for inspection; there is no automatic target
deletion, state push, unlock, or DNS change
([generation rollback](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/docs/03_system_design.md#L681-L712)).

## Applied deltas to the Finance migration plan

The 2026-11-28 reconciliation of the
[Finance migration plan](app_platform_migration_implementation_plan.md) applies the review findings
as follows. The plan remains proposed and inactive; applying a documentation delta is not adoption
authority.

1. **Platform baseline and qualification are separated.** The plan records `b408bdf...` as this
   documentation review's canonical source revision and `366c7bf...` separately as the last
   platform/fixture Accepted Source qualification named by upstream authority. The eventual
   operation must still bind its exact deployed source, active generation, and readable platform
   plus fourth-fixture results; `b408bdf...` is not described as provider-qualified.

2. **The implemented Version 3 shapes replace the speculative arrays.** The plan keeps the root as
   the singular `target` and singular intent fields and places only `api` in
   `additional_attachments` and `additional_attachment_bindings`.

3. **Finance's deliverable is now the Application Handoff Request.** Finance validates the exact
   Platform Integration Bundle and emits one canonical Application Handoff Request v1 from
   Finance-owned deployment/provider readback. Apps Platform owns `application-handoff-check` and
   `application-handoff`, derives platform posture, and publishes the canonical V3 bundle and
   intent. Finance does not become a second V3 compiler.

4. **The plan uses the current command split and order.** It runs `application-integration-check`
   with explicit `HANDOFF_VERSION=3`, then `platform-outputs`; after Finance returns its request, it
   runs `application-handoff-check`, `application-handoff`, inspection, and finally
   `platform-register`
   ([ordered runbook](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/docs/runbooks/environment_lifecycle.md#L350-L367)).

5. **Candidate and release qualification are separate.** The exact Finance Candidate Source deploys
   both targets with `environment=qualification`, registers and exercises the complete set, records
   joint Candidate Qualification in both repositories, and restores the predecessor before merge.
   After that exact candidate is Accepted Source, both targets reconcile to `environment=staging`
   and repeat the complete release gate
   ([Slice 7 and Slice 8](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/docs/plans/ap_m9/w12_real_application_staging_adoption.md#L308-L370)).

6. **Historical review conclusion — superseded by the current ADR-034.** This review correctly
   placed first-owner bootstrap after route activation, but the first accepted ADR-034 wording
   briefly moved it before handoff generation. Current Finance authority restores the post-route
   ordering with a stricter mechanism: Finance emits a handoff request with no owner state, App
   Platform activates the candidate route, and
   `make bootstrap-owner DEPLOYMENT_ID=<candidate-deployment-id>` validates that generation and
   arms deployed Cloud SQL through a dedicated Finance job using one temporary secret-backed
   challenge. Terraform supplies only its non-secret resource path; the dedicated job retrieves and
   integrity-checks the operator-created version at execution. The secret version is destroyed
   before the Platform logout/login journey. Only the
   signed assertion returned to the dedicated Finance bootstrap route supplies the immutable owner
   issuer and subject; generation-bound operator readback then gates Candidate Qualification.

7. **The former label blocker is closed.** `environment=qualification` is required posture for the
   candidate stage and `environment=staging` for release; neither label is itself qualification
   evidence.

### Confirmed plan content that can remain

- One `finance-assistant` Registered Application with `web` at `/` and `api` at `/api` is compatible
  with the implemented V3 seam.
- Shared application/project/region/network/admission/identity/audience values and distinct
  Finance-owned service accounts, images, probes, scaling, and target IAM are correct.
- The `restricted` + `required` pair and `unlisted` catalogue choice are contract-valid, subject to
  joint owner selection.
- Independent web/API assertion verification, Finance-owned roles and Feature Entitlements,
  issuer-plus-subject Principal identity, unknown-subject denial, and provider-rights gates remain
  correct.
- Fresh Finance-owned state in a new project, no former Principal/data migration, no platform state
  reads, exact cross-project readback, and detach-before-destroy remain aligned.
- Staging evidence must not claim production, former deployment continuity, old-project cleanup, or
  broader access.

## Delta to the earlier primary-source review

The earlier review remains useful for the platform/application ownership boundary, identity
assertion rules, admission matrix, Cloud Run posture, lifecycle states, and the separation of
application release rollback from platform generation rollback. Its revision-specific readiness
findings now change as follows:

| Earlier `2dc261a...` finding | Current `b408bdf...` finding |
| --- | --- |
| The V2 cross-owner handoff is singular and conflicts with Finance's two-target topology. | Resolved at the platform seam by Accepted ADR-017 and the implemented V3 complete-set handoff. |
| The operator always constructs one attachment. | V3 reads and projects the required root plus up to fifteen additional attachments atomically; V2 remains a root-only compatibility path. |
| Target readback requires fixture-only `environment=qualification`. | Resolved for staging: both `qualification` candidate and `staging` release stages are accepted independent of project type. |
| W12 platform correction and fourth-fixture qualification are future prerequisites. | Platform Slices 1–6 and separate fourth-fixture Candidate/release qualification are complete at the exact revisions named above. |
| The application returns a V2 attachment bundle and V2 registration intent. | Finance returns a V1 Application Handoff Request; the platform compiler emits the explicitly selected V3 family. |
| Version 2 vocabulary and singular artifacts are the current adoption interface. | V3 is mandatory for an additional attachment; the core Registration Set, Shared Edge, and Verified Identity Context remain V2. |
| Finance topology must wait for a platform-owned multi-attachment answer. | The topology is representable, but Finance selection, implementation, Candidate Qualification, and Accepted Source release qualification remain open. |

The earlier review's project-disconnect, general rollback-entry-point, production, joint-authority,
and real-application evidence gaps remain open.

## Remaining gaps and stop conditions

1. **No matching selection authority.** W12 still says no real application is selected until both
   repositories accept matching authority. The proposed Finance PR-018/ADR-031/M12/EVAL-21
   identifiers and this review do not select Finance
   ([selection gate](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/docs/plans/ap_m9/w12_real_application_staging_adoption.md#L64-L87)).

2. **No real-application qualification.** Platform/fixture Slices 1–6 are complete, but application
   Slice 7 Candidate Qualification and joint Slice 8 release qualification have not run. No source
   supports a claim that Finance is adopted or that AP-EVAL-M9-10/EVAL-21 passed.

3. **Exact adopted platform source is unresolved.** Current canonical `main` is `b408bdf...`; the
   named Accepted Source platform/fixture release result is `366c7bf...`. The selected deployed
   source, generation, integration-bundle digest, fourth-fixture result, and whether a newer-source
   qualification rerun is required must be read back before Finance consumes a bundle.

4. **No versioned cross-owner detachment receipt.** The detach command returns outcome,
   environment, generation, and generation digest, but not a schema-bound complete attachment list
   or application-facing receipt
   ([CLI output](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/infrastructure/operator/cli.py#L1496-L1521)).
   The Finance plan's exact destruction guard therefore still needs an accepted evidence/readback
   contract or an explicitly approved alternative; Finance must not read Platform State.

5. **No general standalone rollback command.** Whole-generation rollback is implemented inside
   controlled qualification and described by design, but the public Make/CLI surface still has no
   general `platform-rollback` operation. The exact supported entry point, confirmation,
   predecessor selection, restoration, and evidence procedure remains an owner decision. Finance
   application-release rollback remains separately Finance-owned
   ([Make command surface](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/Makefile#L28-L61),
   [CLI operation choices](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/infrastructure/operator/cli.py#L79-L113)).

6. **Application-project disconnect remains backlog.** Platform connection, app-wide detach, retire,
   and destruction exist, but no bounded project-disconnect workflow is implemented. Ordinary
   platform destruction may leave the Shared VPC network/subnet and connected application project
   association
   ([official backlog](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/docs/07_back_log.md#L170-L217)).

7. **Production is not ready.** The production profile remains disabled with
   `OWNERSHIP_TRANSFER_REQUIRED`, and the current Cloud Run provider reader accepts only the staging
   environment. W12 qualifies only one named staging adoption and explicitly excludes production
   and application destruction
   ([environment profiles](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/contracts/lifecycle/README.md#L20-L31),
   [staging-only provider read](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/infrastructure/operator/provider_commands.py#L794-L810)).
   The Finance plan's production activation and old-project cleanup must remain separately
   authorized, later work rather than implied W12 outcomes.

8. **W13 lifecycle work is later.** Upstream W13, not the open W12 adoption result, owns
   application-wide detachment, retained real-application state/targets, fixture cleanup, platform
   destruction/redeployment, complete-set reattachment, and requalification
   ([W12 completion boundary](https://github.com/comfforts/apps-platform/blob/b408bdfbc496de9d992c75b1e3f983748b7d573f/docs/plans/ap_m9/w12_real_application_staging_adoption.md#L411-L441)).
   Finance lifecycle evidence may prove refusal while active and app-wide suspension, but it must
   not describe real destruction, disconnection, or production recovery as already qualified.

## Recommended next planning action

Revise the Finance-owned plan only after owner review to consume the accepted upstream interface:
pin the chosen platform deployment and qualification, replace the speculative V3 shapes with the
implemented request/compiler flow, insert the pre-merge Candidate gate, reorder owner bootstrap,
and keep detachment receipt, general rollback, disconnect, production, and cleanup as explicit
unresolved dependencies. No cloud operation is the next step from this review.
