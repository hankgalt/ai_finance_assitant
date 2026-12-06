---
status: accepted
---

# ADR-036: Separate durable environment capability from application releases

## Context

M12-W4 delivered a one-time credential-free App Platform staging Candidate because provider
credentials and account rights could not be part of the initial adoption path. That posture proved
the application, identity, route, data, and deterministic product journeys before Finance created
the additional cloud assets and configuration needed by live providers. It was never intended to
be a synthetic-data fallback for live-provider failure.

The operator journey also grew across Make targets, Python commands, Terraform layers, immutable
private records, live GCP readbacks, and a manual App Platform handoff. Its combined contract is
still expressed mainly by procedural ordering. Credential-free and live are real deployment
environment profiles, but allowing independent low-level mode values or incidental file contents to
select them would conflate runtime selection, durable provider capability, and a source-derived
application release.

Finance does not currently implement the per-Principal market-data Feature Entitlement or hide
features according to the logged-in Principal. M12 through M14 therefore retain restricted App
Platform admission and the single owner Principal as the access boundary. A live-enabled deployment
exposes the complete implemented feature set to that admitted owner. The future market-data
Feature Entitlement and broader Principal access remain separately designed work; model and
news-provider access is not governed by that future permission.

## Decision

Finance models App Platform operation with four separate identities:

1. The **Environment Foundation** is the durable Finance-owned project, infrastructure, Application
   State, knowledge, connectivity, identities, and service boundary that outlives an individual
   application release.
2. The **Live Provider Capability** is the durable environment-level provider setup: current account
   approvals and rights, Secret Manager versions, IAM, budgets, adapter configuration, outbound-data
   policy, and readiness. M12 installs it after the credential-free Candidate. It may remain
   installed while the active runtime detaches its bindings.
3. A **Deployment Environment Profile** is the immutable `credential_free` or `live` selection for
   one deployment. `credential_free` requires both `AIFA_PROVIDER_MODE=credential_free` and
   `AIFA_MODEL_MODE=credential_free`. `live` requires `AIFA_PROVIDER_MODE=live`, one supported live
   `AIFA_MODEL_MODE` value—currently `openai_live`—Tavily news, exactly one selected market adapter
   (Alpha Vantage or Massive), and every input required by those selected adapters. Finance rejects
   partial, missing, or mixed live configuration.
4. An **Application Release** binds one exact source, images, Deployment Environment Profile,
   runtime requirements, attachment posture, handoff, and App Platform registration. Later releases
   may reuse the qualified Environment Foundation and Live Provider Capability while changing
   source artifacts, profile, or both.

The deployment operator resolves the intended profile in this order: an explicitly supplied single
profile selection, then compatible mode selectors from `.env/.finance.env`, then an interactive
prompt for every unresolved value. Supplied selectors are constraints, not lower-precedence values
that a parameter or prompt may overwrite:

| Supplied mode selector | Required resolution |
|---|---|
| neither | Ask whether to configure `live`; a negative or empty answer selects both credential-free modes. |
| `AIFA_PROVIDER_MODE=credential_free` only | `AIFA_MODEL_MODE` is necessarily `credential_free`; any `live` parameter or prompt selection fails. |
| `AIFA_PROVIDER_MODE=live` only | `AIFA_MODEL_MODE` cannot be `credential_free`; the operator selects a supported live model mode at the prompt, and any `credential_free` parameter or prompt selection fails. |
| `AIFA_MODEL_MODE=credential_free` only | `AIFA_PROVIDER_MODE` is necessarily `credential_free`; any `live` parameter or prompt selection fails. |
| a supported live `AIFA_MODEL_MODE` only | `AIFA_PROVIDER_MODE` is necessarily `live`; any `credential_free` parameter or prompt selection fails. |
| both | The pair must already describe one valid profile; a contradictory pair fails rather than being repaired by a prompt. |

The prompt displays and confirms a forced complementary value when only one valid resolution
exists. A live selection must explicitly resolve every selector with more than one supported value.
The current complete live set requires a supported live model mode—currently `openai_live`—Tavily
for news, and exactly one market adapter: Alpha Vantage or Massive. It does not require both market
adapters. The operator then displays the complete derived environment, provider inputs, secret
bindings, IAM effects, and cloud-asset changes and obtains final approval before creating the
immutable Deployment Intent. The intent, not the parameter, environment file, or prompt state, is
authoritative afterward.

The credential-free deployment is a **Credential-Free Qualification Posture** when used by the
initial M12 gate. If initial live-provider enablement fails, Finance must leave or recover the last
valid predecessor without partially exposing the new capability. Once the live-provider Candidate
passes, `live` is the desired M12 staging profile and later M12/M13 release gates qualify
live-enabled Application Releases. A later explicit deployment may nevertheless select either
profile. Switching to `credential_free` creates a successor Application Release that removes live
runtime configuration, secret references, and runtime access bindings; it need not destroy the
durable Live Provider Capability. Switching back to `live` may reuse capability only after exact
readback. Neither direction is an automatic request-time fallback.

For M12 through M14, App Platform Membership is restricted to the intended owner and Finance
additionally requires the retained active owner Principal. An admitted owner receives all
implemented features in either profile; an unknown, disabled, or non-owner identity is denied at
the application boundary. These milestones do not implement, infer, or qualify per-feature access.
A future Feature Entitlement applies only to market-data-backed features; model and news providers
remain available to every otherwise admitted Principal when the `live` profile is active.

Every operational transition must declare and enforce its immutable inputs, authority and approval
boundary, permitted mutation, immutable output, required live readback, exact replay behavior,
interrupted-operation recovery, and successor-release semantics. Records form a digest-linked,
append-only graph; no mutable "current deployment" document may rewrite historical intent or
evidence. Provider readback remains authoritative for current cloud state, and qualification
evidence remains authoritative only for the exact Application Release, Deployment Environment
Profile, and capability posture it evaluated.

Finance provides one canonical read-only state inspection and transition projection over this
graph. Aggregate wizards and granular operator targets delegate to shared transition
implementations rather than infer lifecycle state independently. A transition may skip only after
its immutable output and required live readback both agree; stale, missing, or contradictory state
fails closed with bounded recovery instructions.

The Finance/App Platform boundary remains manual and asymmetric. Finance produces a complete
Application Handoff Request for an Application Release and stops. App Platform independently
registers and activates the complete attachment generation. Finance may then verify durable
Platform-owned registration state, but Finance automation does not execute App Platform mutations
or import Platform State as Finance authority.

Owner bootstrap remains the standalone one-time Application State operation governed by ADR-034.
It requires a routed authenticated application and temporary Finance database capability, but it
is not an Environment Foundation, Live Provider Capability, Deployment Environment Profile,
Application Release, or recurring deployment transition.

M12-W5 implements and deterministically verifies this operational contract, then deploys,
registers, verifies, and qualifies one successor credential-free staging Candidate through the
aligned transition interfaces before M12-W6 begins. That bounded exit qualification may reconcile
Finance-owned credential-free resources and use the manual App Platform handoff, but it neither
installs nor calls a live provider, reopens owner bootstrap, changes DNS/OAuth, or cleans the former
project. M12-W6 separately installs and qualifies the Live Provider Capability.

## Consequences

- M12-W6 ends with a live-enabled staging Candidate as the desired environment state; successful
  qualification does not require credential-free restoration, but the state machine supports a
  later explicitly approved profile transition.
- M12-W7 qualifies one live-enabled staging Release from `main`, not separate credential-free and
  live-provider Release profiles.
- M13 production activation requires an exact qualified live-enabled production release; it does
  not deploy or qualify a credential-free production profile.
- Later application releases reuse live-provider assets when their exact capability requirements
  and live readback remain valid. Profile changes and capability changes receive distinct immutable
  transitions and readback.
- M12, M13, and M14 remain owner-only and test the complete feature set for that owner. They do not
  implement or qualify market-data Feature Entitlements, feature hiding, ordinary-user access, or
  a multi-Principal authorization matrix.
- Credential-free adapters remain valid for deterministic CI, local development, explicitly
  bounded pre-live qualification, and a separately approved credential-free Application Release.
  They are never an automatic fallback after live qualification.
- Existing private operator records remain historical facts. M12-W5 may add versioned adapters or
  projections but does not rewrite completed M12-W4 transactions or the r35 result.
- The r35 result proves the M12-W4 implementation only. M12-W5 requires a successor
  credential-free Candidate result bound to the aligned record graph and transition execution; the
  successor neither replaces nor inherits r35 evidence.
- Deterministic tests cover profile-resolution precedence, every valid and invalid mode pair,
  complete live-provider requirements, binding attachment/detachment, stale capability readback,
  partial failure, retry, cleanup, successor release, and evidence non-inheritance.

## Rejected alternatives

- **Make live mode irreversible after qualification:** rejected because profile selection is a
  deployment concern distinct from retaining or destroying durable provider capability.
- **Let independent mode variables select a partial or hybrid profile:** rejected because a live
  deployment requires one complete configured model/market/news provider bundle, while
  credential-free requires both mode selectors to agree.
- **Use credential-free as automatic live-provider fallback:** rejected because a profile change
  requires an explicit deployment transaction, readback, and profile-bound evidence.
- **Treat future Feature Entitlements as an M12–M14 requirement:** rejected because the current
  product exposes its complete feature set to the admitted owner and these milestones do not admit
  or qualify broader users.
- **Treat every application release as a full environment rebuild:** rejected because durable
  infrastructure/provider capability and source-derived runtime artifacts have different
  identities, permissions, and change rates.
- **Use one mutable current-deployment record:** rejected because it would erase provenance and let
  later configuration appear to inherit earlier qualification.
- **Bind owner bootstrap to every release:** rejected because the consumed singleton and retained
  owner Principal are durable Application State.
- **Let Finance orchestration call App Platform registration:** rejected because the repositories
  have distinct operator identities, authority, state, and approval boundaries.

## Primary references

- [PR-018 App Platform adoption requirements](../01_requirements_specification.md)
- [M12 App Platform staging adoption](../plans/016_M12_app_platform_staging_adoption.md)
- [EVAL-21 App Platform adoption gate](../05_evaluation_strategy.md#eval-21-app-platform-adoption-gate)
- [Provider activation policy](../policies/provider_activation.md)
- [ADR-031 App Platform shared-edge adoption](0031-app-platform-shared-edge-adoption.md)
- [ADR-032 Platform Identity and Finance authorization](0032-platform-identity-finance-authorization.md)
- [ADR-034 explicit operator owner bootstrap](0034-explicit-operator-owner-bootstrap.md)
