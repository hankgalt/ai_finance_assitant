---
status: accepted
---

# ADR-036: Separate live-provider capability, deployment profile, and application release

## Context

M12 first deployed Finance Assistant with a `credential_free` environment profile because the
owner-only live-provider accounts, rights, secrets, IAM, budgets, and cloud assets required a
separate approval and activation boundary. That ordering made the initial App Platform adoption
testable without provider credentials. It did not make `credential_free` and `live` equal,
permanent production profiles or require every later application release to repeat both modes.

The earlier M12 wording also bound live-provider activation to the exact r35 source revision. That
conflated an immutable qualification result with later staging development. Documentation updates,
squash merges, operator implementation, and ordinary runtime changes can produce successor Git
revisions without rewriting or invalidating r35. Exact-source rigidity is required for the runtime
selected for production activation, not as a cross-operation restriction on development, dirty,
Candidate, or staging Release work.

Finance does not yet implement per-Principal Feature Entitlements or feature hiding. App Platform
admission and the retained Finance owner Principal are therefore the current access boundary. In a
live deployment the admitted owner can use the complete implemented feature set. A future Finance
permission will gate only market-data-backed features; model and news providers are not governed by
that future market-data permission. Feature Entitlement implementation and evaluation are outside
M12, M13, M13.1, and M14.

## Decision

Finance distinguishes four identities:

1. The **Environment Foundation** is the durable Finance-owned project, Application State,
   connectivity, knowledge, identities, and service boundary that outlives an application release.
2. The **Live Provider Capability** is the durable environment setup for all required live
   providers: current account approvals and rights, positive numeric Secret Manager versions, IAM,
   budgets, adapter configuration, outbound-data policy, and readiness.
3. A **Deployment Environment Profile** is the immutable `credential_free` or `live` selection for
   one deployment execution.
4. An **Application Release** binds one exact source identity, image set, environment profile,
   runtime requirements, attachment readback, handoff, and App Platform registration.

The `credential_free` profile is a one-time pre-live testing and Candidate-baseline posture. The
initial live transition installs the Live Provider Capability, deploys and registers a live-profile
Application Release, validates it, and qualifies it for the owner. After that qualification,
`live` is the desired staging and production profile. Later application releases normally reuse
the qualified capability and remain live; they do not rerun or restore the credential-free profile.
Rollback after live qualification normally selects a retained live-enabled Application Release.

An explicit later profile change to `credential_free` is still representable. It detaches live
runtime environment bindings and runtime IAM access as required by the selected profile, but it
does not implicitly destroy the durable Live Provider Capability. Destroying that capability is a
separate, explicitly approved destructive operation. No request or provider failure may trigger an
automatic live-to-synthetic fallback.

Terraform ownership follows those lifetimes. The `foundation` state owns durable Secret Manager
resource metadata for the required model, market, and news providers, including their stable
identifiers, labels, replication, and capability-management policy; it never owns a provider
payload or a Secret Manager version. The `attachments` state owns the selected Application
Release's runtime environment, exact numeric `secret_key_ref` bindings, and runtime
`secretAccessor` grants. An explicit credential-free attachment therefore removes live runtime
bindings and access without deleting the provider secret containers.

Live Provider Capability activation remains a separate evidence operation between foundation and
attachment resolution. It verifies the selected positive numeric versions are enabled without
reading their payloads, revalidates the approved rights and limits, and writes one immutable
activation record. Attachment resolution references that record by digest and projects only the
exact runtime bindings needed by the selected deployment. It does not duplicate the capability
record or edit a predecessor deployment's immutable resolution.

### Source and evidence lineage

Every deployment and qualification records the exact source and artifact identities it evaluated,
but staging operations may select successors:

- development and `dirty` executions bind their local source snapshot and grant no qualification;
- Candidate and staging Release executions bind their own exact source and artifacts without
  inheriting or invalidating predecessor results;
- a live-provider activation requires a successful, immutable `credential_free` predecessor
  activation record whose recorded source revision exists, plus successful predecessor registration
  and validation; predecessor qualification and source-revision equality are not required;
- the live successor must itself register and validate before its qualification journey begins;
- before production activation, the selected live runtime lineage must contain successful
  `credential_free` and live-provider Candidate baselines; and
- production activation pins the exact selected runtime, image, capability, registration, and
  Candidate-baseline record digests. A material change requires a new production qualification.

Qualification-neutral documentation and integration commits do not inherit a result, but they also
do not invalidate or replace its exact historical source. Squash-merge identity is not evidence
inheritance. Each later operation creates its own source-bound record.

Application Release qualification and App Platform whole-generation rollback/restoration
qualification are separate results. M12 qualifies the accepted live staging Application Release,
and M13 separately qualifies production activation, without requiring either release gate to
mutate the active generation. M13.1 owns the later App Platform rollback/restoration exercise and
its platform evidence. Passing M12 or M13 does not imply that lifecycle result; passing the M13.1
lifecycle result does not retroactively qualify an Application Release.

A dirty execution may run the same registration, validation, and qualification journey to expose
defects. It must not persist a qualification result, satisfy a Candidate baseline, become a live
activation predecessor, or authorize production.

### Profile resolution

Make accepts no provider or model parameter. The strict `.env/.finance.env` data file may carry
`AIFA_PROVIDER_MODE`, `AIFA_MODEL_PROVIDER`, `AIFA_MODEL_MODE`, `AIFA_MODEL`, optional exact
`AIFA_PREDECESSOR_DEPLOYMENT_ID`, and optional positive numeric selectors for existing enabled
provider-secret versions; when the modes are absent or incomplete, the deployment executor resolves
the missing mode selection interactively in this order:

1. provider/model selectors present in `.env/.finance.env`;
2. interactive deployment-profile prompts for unresolved selectors; and
3. `credential_free` only when the prompt asks whether to configure live mode and the operator
   declines or accepts the empty negative default.

The resolver never takes these modes from Make or a general process-environment override. The
live-model prompt displays the only currently supported value, `openai_live`; an empty answer
accepts that displayed default, while a non-empty unsupported value fails closed. The
executor displays the complete resolved profile and terminal-safe provider, binding, IAM, and
cloud-asset effects before approval and immutable Deployment Intent creation. Before asking
whether to preserve a standalone preflight result, it renders a terminal-safe projection of the
bounded private record that approval would write. That projection redacts provider account
references, Secret Manager IDs, and exact numeric selectors while preserving their configured
status; the mode-0600 record retains the complete protected metadata. An approved result is an
append-only Stage 3.1 input rather than review-only history. Intent execution discovers the unique
newest canonical record for its qualification kind by embedded `resolved_at`, validates it against
current source/snapshot and Finance project readback, displays the same terminal-safe projection,
and requires approval to use that exact digest. It neither accepts a result path nor falls back to
an older record. The complete Candidate wizard and independent intent command use this same
discovery path; no temporary result transport or Make parameter exists.

Live resolution reads its configuration-only baseline from the version-controlled
`contracts/deployment/live-provider-configuration.v1.json`. That contract binds the active
provider policy, current workload selection baseline/limits, fixed owner-only constraints, cost
ceilings, and stable secret IDs while explicitly inheriting neither a historical qualification nor
historical cloud state. It owns neither target environment nor secret replication placement.
Optional `AIFA_MODEL_PROVIDER`, `AIFA_MODEL_MODE`, and `AIFA_MODEL` values override its model
selection before validation and review. The executor resolves an eligible predecessor activation
from the exact `AIFA_PREDECESSOR_DEPLOYMENT_ID` only when its deterministic operator-record path
contains a successful credential-free Application Activation Record. An absent, malformed,
record-missing, or wrong-project selector causes one exact deployment-ID prompt; the prompted
transaction uses an existing record unchanged or, when the record is absent, locally normalizes it
from that transaction's successful credential-free Candidate qualification and exact bound
Finance artifacts. That historical normalization reads no App Platform repository or cloud state,
uses the same closed Application Activation Record contract as registration verification, and
fails when successful local proof is unavailable. The executor accepts neither an operator-
selected record path nor an implicit newest activation and requires a fresh rights/terms
confirmation. The single `app-platform-registration-verify` operator command remains the normal
producer: it validates durable Platform state and idempotently writes the same Finance-owned
activation record; no separate activation-record Make task exists.
Absence of an enabled provider-secret version is a valid `not_materialized` first-install state,
not a different configuration; exact enabled versions become mandatory at capability activation
before attachment resolution.

`AIFA_PROVIDER_MODE` currently accepts only `credential_free` or `live`.
`AIFA_MODEL_MODE=credential_free` is valid and required only when
`AIFA_PROVIDER_MODE=credential_free`. A live profile requires
`AIFA_PROVIDER_MODE=live`, one supported live model mode such as `openai_live`, Tavily news, exactly
one selected market adapter, and every required live-provider value. `AIFA_MODEL_MODE` may gain
additional explicit live-model values without changing the two provider-mode values. Missing,
partial, mixed, or contradictory live configuration is an error; it is not another supported
profile and never falls back to credential-free.

The application may retain a safe credential-free default for local startup. Deployment execution
must distinguish an absent selector from an explicitly approved credential-free profile and must
not treat an application default as deployment intent.

### Feature access

M12 through M14, including M13.1, keep App Platform membership restricted to the intended owner and
additionally
require the retained active Finance owner Principal. The owner receives all implemented features
in a live deployment. These milestones do not implement, infer, or test Feature Entitlements or
feature hiding.

Future application authorization may gate market-data-backed features using a Finance-owned market
permission on the logged-in Principal. That runtime permission is independent of deployment
profile and does not remove the market provider from a live environment. Model and news providers
remain available to every otherwise authorized Principal unless a later accepted decision changes
their access policy.

## Consequences

- r35 remains exact historical evidence for the initial credential-free Candidate; it is not
  mandatory source authority for the live transition.
- M12-W5 may implement and qualify a successor live-profile Application Release after validating
  its credential-free predecessor activation lineage.
- Successful M12-W5 leaves live capability installed and the live profile active; credential-free
  restoration is not an exit condition.
- Later staging releases normally change application runtime while reusing the live capability.
- Durable provider secret metadata belongs to foundation; release-specific secret references and
  runtime access belong to attachments.
- M13 production activates an exact live runtime only after both Candidate baselines exist in its
  validated lineage.
- M13.1 separately qualifies App Platform whole-generation rollback/restoration; it is not an M12
  or M13 Application Release exit condition.
- Feature Entitlement implementation and evaluation remain future work outside M12–M14, including
  M13.1.

## Rejected alternatives

- **Require the same SHA for credential-free and live activation:** rejected because staging is a
  development and qualification environment whose successor records remain independently truthful.
- **Restore credential-free after live qualification:** rejected because live becomes the desired
  environment posture and credential-free was the bounded pre-live test profile.
- **Default an omitted Make parameter immediately:** rejected because it prevents the deployment
  executor from resolving explicit environment input and operator intent.
- **Treat missing live configuration as credential-free:** rejected because a selected live profile
  requires the complete model, market, and news provider configuration.
- **Implement Feature Entitlements in M12–M14, including M13.1:** rejected because the current
  owner-only application
  exposes its complete feature set and only future market-data access needs that permission.

## Primary references

- [PR-018 App Platform adoption](../01_requirements_specification.md)
- [M12 App Platform staging adoption](../plans/016_M12_app_platform_staging_adoption.md)
- [M13 App Platform production activation](../plans/017_M13_app_platform_production_activation.md)
- [M13.1 App Platform rollback/restoration qualification](../plans/018_M13_1_app_platform_rollback_restoration_qualification.md)
- [M14 former-project residual cleanup](../plans/019_M14_former_project_residual_cleanup.md)
- [EVAL-21 App Platform adoption gate](../05_evaluation_strategy.md#eval-21-app-platform-adoption-gate)
- [Provider activation policy](../policies/provider_activation.md)
