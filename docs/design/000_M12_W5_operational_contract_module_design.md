# M12-W5 operational-contract module design — proposed

Status: **Proposed — not implemented**

Date: 2026-12-05

Authority: PR-018; ADR-031 through ADR-036; EVAL-21; M12-W5

## 1. Purpose and authority

This proposal gives the M12-W5 operational-contract alignment a reviewable implementation target.
It refines the four identities accepted by
[ADR-036](../adr/0036-separate-environment-capability-from-application-release.md)—Environment
Foundation, Live Provider Capability, Deployment Environment Profile, and Application Release—into
module seams, record relationships, transition precedence, reuse rules, and compatibility behavior.

The [system design](../03_system_design.md) remains authoritative for Finance architecture, and the
[M12 plan](../plans/016_M12_app_platform_staging_adoption.md) remains authoritative for delivery
sequence and exit gates. If this proposal conflicts with requirements, an accepted ADR, system
design, or the M12 plan, that higher-precedence authority controls. The proposal does not authorize
cloud mutation, App Platform mutation, live-provider installation, qualification, or historical
record migration.

## 2. Objectives

The design must:

- replace command-order and file-presence inference with one canonical record-and-readback state
  projection;
- preserve granular Make targets and aggregate operator journeys while making both delegate to the
  same transition implementations;
- model durable environment assets separately from successive Application Releases;
- let an accepted Environment Foundation be reused by both Application Releases and a Live Provider
  Capability;
- skip established durable work only when immutable results and fresh live readback agree;
- preserve all existing M12-W4 operator records byte-for-byte at their canonical paths;
- retain Finance/App Platform's manual asymmetric handoff and standalone owner-bootstrap operation;
- fail closed on missing, stale, contradictory, partially mutated, or incorrectly owned state; and
- expose small typed interfaces suitable for deterministic failure injection and adapter tests.

The design does not create a mutable current-deployment document, move current operator records,
make credential-free an automatic runtime fallback, put App Platform mutations inside Finance, or
bring Feature Entitlements into M12 through M14.

## 3. State identities and dependency graph

The four ADR-036 identities have different lifetimes and ownership:

| Identity | Lifetime and ownership | Required relationships |
|---|---|---|
| Environment Foundation | Durable Finance-owned project, Terraform state, delivery, Application State, knowledge, connectivity, identities, data services, and runtime boundary | Belongs to one target environment and exact project; may be referenced by many releases and capabilities |
| Live Provider Capability | Durable environment-level provider accounts, rights, secret versions, IAM, budgets, adapter configuration, outbound-data policy, and readiness | References one compatible Environment Foundation and its digest; may be referenced by many live releases |
| Deployment Environment Profile | Immutable non-secret `credential_free` or `live` selection for one release | Credential-free has no capability dependency; live names the required capability posture and selected model, news, and exactly one market adapter |
| Application Release | Exact source, images, profile, runtime requirements, attachment posture, handoff, and registration identity | References one foundation, one profile, an optional live capability, and an optional predecessor release |

The intended graph is:

~~~mermaid
flowchart TD
  F1[Environment Foundation F1]
  C1[Live Provider Capability C1]
  PCF[Credential-free Profile]
  PL[Live Profile]
  R1[Credential-free Release R1]
  R2[Aligned Credential-free Release R2]
  R3[Live Release R3]
  V2[Registration Verification]
  Q2[Candidate Qualification]

  F1 --> C1
  F1 --> R1
  F1 --> R2
  F1 --> R3
  PCF --> R1
  PCF --> R2
  C1 --> R3
  PL --> R3
  R2 --> V2
  V2 --> Q2
  R1 -. predecessor .-> R2
  R2 -. predecessor .-> R3
~~~

`C1` reuses and explicitly digest-binds `F1`. It does not duplicate or take ownership of F1's
project, network, data services, runtime identities, or Terraform state. A later compatible release
may reference both F1 and C1. An incompatible foundation successor F2 requires a separately
validated compatible capability version; C1 is never silently reinterpreted as compatible with F2.

Owner bootstrap is not a node in this recurring graph. The consumed singleton and retained active
owner remain durable Application State. A release or qualification transition may require an exact
owner readback, but it does not create, amend, or reopen owner bootstrap.

## 4. Proposed package and module seams

The implementation should add an internal `operational_contract` package under
`infrastructure/python/src/finance_assistant_infrastructure/`. Names remain proposed until the
implementation change adopts them.

| Module | Interface and responsibility |
|---|---|
| `models.py` | Closed versioned types for identities, graph references, transition commands/plans/results, readback facts, recovery decisions, and the canonical projection. Performs no I/O. |
| `profile_resolution.py` | Standalone profile-selection procedure. Resolves explicit selection, compatible non-secret selectors, implied values, prompts, and final approval into one immutable Deployment Environment Profile. It performs no infrastructure mutation. |
| `record_graph.py` | Loads, digest-validates, and appends owner-private graph records. Resolves relationships without a mutable `latest` or `current` pointer. |
| `legacy_v1.py` | Read-only adapters from existing M12-W4 records into graph nodes. It never moves, upgrades, or rewrites the source records. |
| `inspection.py` | Performs three-way reconciliation across graph-derived state, deployment-manager state, and normalized live readback through injected adapters. Returns one canonical projection and the permitted next transitions without mutation or secret reads. |
| `transitions.py` | Declares stable semantic transition identifiers, prerequisites, approvals, permitted mutations, outputs, replay rules, recovery rules, and successor semantics. Work-item identifiers never become transition identifiers. |
| `execution.py` | Rechecks a planned transition, invokes existing action adapters, requires post-mutation readback, appends the immutable result, and returns the newly projected state. |

The proposed external interface is intentionally small:

```python
resolve_profile(inputs, prompt) -> ResolvedProfile
inspect_state(environment, graph, deployment_readers, live_readers) -> OperationalProjection
plan_transition(command, projection) -> TransitionPlan
execute_transition(plan, actions, deployment_readers, live_readers, approvals) -> TransitionResult
```

Callers and tests use the same interface. GCP, filesystem, subprocess, database, browser, and App
Platform access enter through injected adapters at real seams. Internal helpers do not become
public merely to simplify tests.

## 5. Three-way reconciliation and precedence

The design deliberately avoids one shared writable state object. The canonical inspector
reconciles three distinct views:

1. **Graph-derived state** establishes what Finance specified, approved, attempted, completed, and
   evidenced. It is derived from immutable profiles, intents, transition requests/results, artifact
   digests, readback records, registrations, and exact-release qualification records.
2. **Deployment-manager state** establishes what the responsible deployment mechanism currently
   believes it manages. Depending on the asset, this includes Terraform remote state, image
   manifest and attestation bindings, database migration/privilege ledgers, knowledge-release
   records, or durable App Platform registration state.
3. **Observed live state** establishes what currently exists and is configured in GitHub, GCP,
   Finance Application State, Qdrant, Finance runtime targets, and App Platform.

The **canonical projection** is the derived result of reconciliation, not a fourth writable source
of truth. It reports accepted current nodes, a deliberately different desired successor, drift,
interrupted work, unowned assets, stale deployment state, required recovery, and valid next
transitions.

For an already accepted node, these normalized views must converge:

```text
graph-derived state
        =
deployment-manager state
        =
observed live state
```

Equality is contractual rather than byte-for-byte provider-payload equality. Each asset contract
selects the security posture, ownership, identity, resource reference, version, digest, binding,
and readiness fields that must agree while excluding provider timestamps and unrelated generated
metadata.

Precedence is contextual rather than last-writer-wins:

| Question | Authority |
|---|---|
| What did the operator approve? | Immutable transition request or Deployment Intent |
| What artifacts and results were produced? | Digest-bound immutable output records |
| What does the deployment mechanism believe it owns? | Current deployment-manager state read through the responsible adapter |
| What cloud assets exist and how are they configured now? | Fresh normalized provider readback |
| What schema, knowledge, bootstrap, or Principal state exists now? | Fresh Finance-owned data/runtime readback |
| What registration is active now? | Durable App Platform readback obtained through Finance's verification interface |
| What exact release passed a gate? | Qualification evidence for that release/profile/capability only |
| What may run next? | Canonical projection after all applicable record and readback checks |

A record never overrides contradictory deployment or live state. Neither deployment nor live state
rewrites historical intent or qualification. A transition is accepted or skipped only when its
graph-derived result, responsible deployment-manager state, and required live readback agree.
Contradiction yields `recovery-required` or `blocked`, not an implicit repair.

### 5.1 Asset-specific deployment state

Deployment-manager state is not synonymous with Terraform state for every asset:

| Asset family | Graph-derived state | Deployment-manager state | Observed live state |
|---|---|---|---|
| Terraform-managed project resources | Intent, variables, reviewed plan, apply/output records, foundation or capability reference | Exact remote Terraform state lineage and resource instances | GCP resource, IAM, network, service, database, job, and configuration readback |
| Runtime images | Source/image policy, provenance, and publication records | Attestation and registry manifest bindings | Exact GHCR and Artifact Registry manifest/tag digests |
| Database privileges and schema | Privilege request/result, policy digest, migration operation/result | Migration ledger and managed job execution identity/result | Database roles/grants, schema version, temporary-identity absence, and Data API posture |
| Knowledge | Knowledge operation, release evidence, collection/version references | Knowledge-release and activation records | Qdrant collection, alias, digest, readiness, and key-version posture |
| Cloud Run attachments | Application Release, resolution, Terraform plan/apply/output, target-readback record | Attachments Terraform state | Cloud Run revision/configuration, image digest, environment, secret references, ingress, IAM, URL, and audience readback |
| App Platform registration | Finance handoff and expected exact attachment generation | Platform-owned durable registration/generation state | Active-generation and target readback through Finance's verification interface |
| Owner bootstrap | Standalone request, cleanup, and result records | Finance database singleton protocol state | Schema, singleton consumption, Principal identity/status, temporary-identity absence, and Data API posture |

Where no separate deployment manager exists, the asset-specific adapter exposes the closest durable
manager-owned ledger and the proposal defines which two views are independently available. It must
not manufacture a third copy merely to satisfy the model.

### 5.2 Successor intent versus drift

A deliberately different successor is not drift. Before R2 is applied, the projection may validly
contain:

```text
accepted current: F1 + R1
desired successor: F1 + R2
deployment/live state: F1 + R1
```

The transition plan describes the delta from accepted R1 to desired R2. R2 becomes accepted only
after its result, deployment-manager state, and live readback converge. The inspector distinguishes
this planned difference from an unapproved difference in an already accepted F1, C1, or R1.

### 5.3 Reconciliation points

Three-way reconciliation runs:

1. before planning any transition;
2. immediately before mutation, so state changes after approval cannot silently pass;
3. immediately after mutation, before a success result is accepted;
4. before returning `unchanged` or reusing F1/C1;
5. before unlocking each successor transition;
6. before handoff compilation;
7. before registration verification and qualification; and
8. after qualification cleanup, to prove the evaluated posture remains stable.

### 5.4 Mismatch decisions

| Observed relationship | Decision |
|---|---|
| Graph, deployment-manager, and live state agree | Accept current state; `unchanged` or reuse may be permitted |
| Desired successor differs while the accepted predecessor still converges | Permit only the reviewed successor transition |
| Graph and deployment-manager state agree but live state differs | Report drift; require the transition's approved reconciliation or recovery |
| Graph and live state agree but deployment-manager state is missing or stale | Block normal apply; require explicit state recovery rather than risking duplicate creation |
| Deployment-manager and live state agree but the immutable result is absent | Treat as interrupted/unrecorded execution; expose only defined recovery or exact ownership adoption |
| Live assets exist without exact ownership/state evidence | Block; never silently adopt them |
| A result claims success but required live assets are absent | `recovery-required` |
| Only part of an atomic resource family agrees | Block successor activation and expose the all-or-none recovery transition |

Qualification evidence is not a source of current deployment state. It consumes an already
reconciled exact Application Release and records what passed; it cannot repair drift, complete an
interrupted transition, or make unreconciled state valid.

## 6. Profile selection is a standalone procedure

Profile selection precedes release-intent creation and is not an infrastructure mutation
transition. Its input precedence is:

1. an explicitly supplied single profile selection, when present;
2. allow-listed mode selectors loaded from `.env/.finance.env`, with the existing explicit
   process-over-file behavior inside that configuration source;
3. forced complementary values implied by a supplied selector; and
4. interactive selection for values that remain genuinely unresolved.

The sequence does not mean that an earlier source may overwrite a later constraint. A supplied
selector remains a hard compatibility constraint. Contradictory explicit selection, selector pair,
or prompt result fails. The procedure displays the complete resolved profile, selected providers,
secret bindings by non-secret identifier, IAM effects, and expected asset changes before approval.

After approval, the immutable Deployment Environment Profile and the release intent become
authoritative. Subsequent transitions do not reread `.finance.env` to reinterpret that release.

## 7. Transition precedence and asset initialization

Ordering is encoded as graph prerequisites, not remembered Make-target order. Each transition
declares exact input identities and digests plus the live readbacks that must pass before planning
or mutation.

The Finance preparation dependency graph is:

~~~mermaid
flowchart TD
  P[Project prerequisites accepted]
  B[Bootstrap state accepted]
  D[Delivery registry and identity accepted]
  S[Source images and attestations accepted]
  I[Finance image publication accepted]
  F[Environment Foundation accepted]
  K[Knowledge release accepted]
  DBP[Database privileges accepted]
  M[Schema migration accepted]
  AR[Attachment resolution accepted]
  A[Atomic web and api attachments accepted]
  T[Target readbacks accepted]
  H[Application Handoff Request created]
  PR[App Platform registers independently]
  RV[Finance registration verification accepted]
  O[Retained owner readback accepted]
  Q[Qualification accepted]

  P --> B --> D
  S --> I
  D --> I
  I --> F
  D --> F
  F --> K
  F --> DBP --> M
  K --> AR
  M --> AR
  I --> AR
  AR --> A --> T --> H
  H --> PR --> RV
  RV --> O --> Q
~~~

Source-image production in GitHub/GHCR may occur after exact source intent because it does not
mutate the Finance project. Publication into Finance Artifact Registry cannot occur until project,
bootstrap, delivery, registry, provenance, and digest prerequisites pass.

Database-privilege initialization cannot be inferred from the presence of a SQL file. Schema
migration requires the exact privilege-operation and result digests plus fresh readback proving the
intended migration grants, removal of temporary elevation, and the required disabled Cloud SQL Data
API posture. Attachments require the successful migration, knowledge release, immutable images,
foundation outputs, and complete attachment resolution.

The manual App Platform seam remains explicit. Finance execution stops after handoff creation. App
Platform registration uses App Platform authority and identity. Finance later verifies the active
registration but does not call a Platform mutation or import Platform State as Finance authority.

## 8. Transition execution protocol

Every mutating transition follows the same protocol:

1. Load and validate the complete relevant graph-derived state.
2. Read the minimum current deployment-manager state and fresh live posture required for the
   requested transition.
3. Perform three-way reconciliation and produce a canonical projection.
4. Plan the transition or return a typed refusal/recovery decision.
5. Display exact inputs, permitted mutations, expected outputs, and recovery implications.
6. Obtain the transition-specific approval.
7. Append an immutable transition request.
8. Re-read all three views and compare the predecessor projection immediately before mutation.
9. Invoke the existing action adapter.
10. Perform mandatory post-mutation deployment-state and live readback.
11. Append an immutable transition result only after the required views converge, or append the
    bounded failed/interrupted outcome required by that transition.
12. Reproject and return current state and valid successors.

The engine returns one of these semantic outcomes:

| Outcome | Meaning |
|---|---|
| `created` | Required state was absent and the approved transition created and verified it |
| `updated` | An approved versioned environment change completed and was read back; prior records remain immutable |
| `unchanged` | Exact immutable result, deployment-manager state, and fresh required live readback agree, so no mutation occurred |
| `resumed` | An identified interrupted operation safely completed through its defined recovery path |
| `recovery-required` | Live and recorded state disagree or cleanup is incomplete; normal successors are unavailable |
| `blocked` | Authority, prerequisites, ownership, or a safe recovery path is missing |

File presence or Terraform state alone never produces `unchanged`. An absent output with
matching-looking deployment/live assets does not prove ownership; the transition may adopt only
when its explicit contract permits exact ownership recovery. Otherwise it fails closed.

## 9. Granular and aggregate operator interfaces

Granular Make targets and aggregate journeys remain supported, but neither owns separate lifecycle
logic.

- A granular command constructs one semantic transition command and calls the shared planner and
  executor.
- An aggregate journey repeatedly asks the inspector for the next valid transition and delegates
  to the same executor.
- Each mutating transition retains its own approval; an aggregate command does not convert several
  mutation boundaries into one broad approval.
- Calling a granular command out of order returns the same prerequisite or recovery decision that
  the aggregate journey would observe.

For example, delivery reconciliation requires accepted project and bootstrap state, including live
state-backend readback. Database migration requires accepted database-privilege posture. Attachment
reconciliation requires accepted foundation, images, knowledge, migration, and resolution. Direct
invocation cannot bypass those relationships.

## 10. Record layout and compatibility

Existing release-scoped records remain at their current canonical paths:

```text
.operator-records/
  staging/
    candidate/<deployment-id>/
    dirty/<deployment-id>/
    release/<deployment-id>/
```

They are already immutable and release-named, so no staging-directory archival or reset is needed.
Moving them would break current canonical-path validation, obscure r35 lineage, and make the local
record posture disagree with still-present GCP and App Platform state.

`staging` is the environment root for both durable nodes and release transactions. Candidate,
dirty, and Release describe source/evidence authority within that one environment; they are not
separate infrastructure environments. Durable nodes therefore live beside those transaction
classes under the same owner-private staging root:

```text
.operator-records/
  staging/
    foundations/
      <foundation-id>/
        transitions/<operation-id>/
    provider-capabilities/
      <capability-id>/
        transitions/<operation-id>/
    candidate/
      <deployment-id>/
        transitions/<operation-id>/
    dirty/
      <deployment-id>/
        transitions/<operation-id>/
    release/
      <deployment-id>/
        transitions/<operation-id>/
    owner-bootstrap/
      <operation-id>/
```

Transitions are colocated with the identity they mutate rather than placed in one ambiguous global
operation directory. Foundation creation, amendment, recovery, and readback belong to the selected
foundation. Provider-capability installation, amendment, recovery, and readback belong to the
selected capability. Image, migration, attachment, handoff, registration-verification, and
qualification transitions belong to the exact Application Release transaction.

`owner-bootstrap/<operation-id>/` remains the separate ADR-034 Application State operation. Its
placement under `staging` identifies the Application State it inspects, but it is not a foundation,
capability, profile, release, or recurring release transition.

Candidate, dirty, and Release transactions may reference the same F1 and, when their selected
profile requires it, the same compatible C1. That physical reuse grants no evidence inheritance:
each Application Release retains its own exact source, profile, images, attachments, registration,
and qualification posture; dirty execution persists no qualification result; and Candidate
evidence never becomes Release evidence. References are accepted only after digest validation,
compatibility checks, and fresh readback.

Production uses an independent environment root with its own durable nodes and transactions:

```text
.operator-records/
  staging/
    ...
  production/
    foundations/
    provider-capabilities/
    candidate/
    release/
```

The exact filenames and contract versions are implementation decisions, but the graph requires
equivalents of:

- `environment-foundation.v1.json`;
- `live-provider-capability.v1.json`;
- `deployment-environment-profile.v1.json`;
- `application-release.v1.json`;
- `transition-request.v1.json`; and
- `transition-result.v1.json`.

Existing low-level specifications remain useful and should be referenced rather than recopied:
Terraform inputs/plans/apply/output records, image publication, knowledge release, database
privileges, migration readback, attachment resolution/readback, handoff documents, registration
verification, and qualification results. New graph records bind those artifacts by identity and
digest.

`legacy_v1.py` projects existing M12-W4 record families into read-only historical nodes. It does not
change their bytes, canonical paths, status, or qualification meaning. The aligned credential-free
M12-W5 successor is the first release expected to use the native graph representation end to end.

## 11. Durable reuse and successor behavior

An Application Release may reuse an Environment Foundation when:

- the foundation record and every referenced result remain digest-valid;
- fresh project, Terraform-state, data-service, identity, connectivity, and required runtime
  readbacks agree;
- the successor's requirements are compatible with that foundation version; and
- no incomplete or conflicting foundation transition exists.

A Live Provider Capability may reuse F1 only when it explicitly references F1 and F1 satisfies the
capability's prerequisites. A live Application Release may reuse C1 only when both F1 and C1 pass
exact readback and the release's selected provider requirements match C1. An incompatible
foundation or capability change appends a new version; it never alters the identity referenced by
an earlier release.

Selecting a credential-free successor detaches live runtime configuration, secret references, and
runtime access bindings from that release. It does not destroy C1. Selecting live again may reuse C1
only after exact capability and F1 readback. Neither transition is an automatic response-time
fallback.

## 12. Existing-module adoption

The operational-contract package coordinates existing implementations rather than replacing them:

| Existing module or package | Planned role |
|---|---|
| `environment.py` | Strict non-secret configuration loader; profile resolution moves to the standalone resolver |
| `operator_records.py` | Existing v1 model/store compatibility and low-level immutable persistence; graph relationships move behind `record_graph.py` |
| `deployment_cli.py` | Operator presentation adapter for profile and release-intent creation |
| `gcp_project.py` | Project configuration, prerequisite, identity, billing, service-agent, and provider readback adapter |
| `source_images.py`, `image_publication.py` | Source-image and Finance-registry action/readback adapters |
| `layer_inputs.py`, `layer_deployment.py`, `terraform_operator.py` | Terraform specification, plan, apply, output, and provider-readback adapters |
| `database_privileges_operator.py`, `migration_operator.py` | Temporary database-capability and schema-transition adapters |
| `resolution_cli.py`, `attachments.py`, `attachment_plan.py` | Application Release attachment resolution and reconciliation adapters |
| `cloud_run_readback.py` | Exact target-posture readback adapter |
| `platform_inputs.py`, `integration_input.py` | Application-owned Platform bundle projection adapters |
| `registration_verification.py` | Read-only App Platform registration verification adapter |
| `candidate_qualification.py` | Exact-release qualification adapter after graph and registration prerequisites pass |
| backend `platform_integration` package | Application Handoff Request compiler at the manual Finance/App Platform seam |
| `owner_bootstrap_operator.py` | Unchanged standalone one-time Application State operation; never a recurring transition |

Current modules may keep compatibility interfaces during adoption, but completion, reuse, recovery,
and successor decisions move to the canonical inspector and transition implementation. Aggregate
and granular callers must not retain parallel state inference.

## 13. Deterministic verification

The implementation test surface is the proposed public interface. Tests use synthetic record graphs
and fake action/readback adapters to cover:

- every valid and invalid profile-resolution combination;
- project, bootstrap, delivery, image, foundation, database, knowledge, attachment, handoff,
  registration, owner-readback, and qualification precedence;
- exact replay and `unchanged` without mutation;
- durable F1 reuse by credential-free releases, C1, and live releases;
- incompatible F1/F2 and C1/C2 relationships;
- stale live readback, missing output, partial mutation, interrupted execution, failed cleanup, and
  safe retry;
- aggregate/granular equivalence;
- credential-free detachment without capability destruction;
- successor releases without qualification inheritance;
- App Platform and owner-bootstrap ownership boundaries; and
- read-only projection of representative existing M12-W4 record families.

No deterministic test requires credentials or the local r35 private record family. The final M12-W5
exit qualification separately exercises one exact clean pushed credential-free successor through
the implemented interfaces under the M12 plan.

## 14. Current and proposed execution examples

These examples distinguish reuse of existing action adapters from replacement of distributed
lifecycle inference. They describe the proposed interfaces, not implemented behavior.

### Example 1 — `make bootstrap-owner`

#### Current execution

The current Make target directly invokes `owner_bootstrap_operator.py`. That operator owns one
standalone procedure:

1. load and validate the selected GCP project;
2. read the deployed backend revision and database context;
3. identify an incomplete prior bootstrap attempt that may need cleanup recovery;
4. create one private owner-bootstrap operation directory;
5. ask before obtaining the temporary database capability;
6. enable or reuse the Cloud SQL Data API and temporary operator database identity;
7. read schema v6, the singleton bootstrap state, and Principal count;
8. return `unchanged` when a valid consumed singleton and active owner already exist;
9. otherwise ask before arming the one-use challenge, open the routed Platform login, and poll for
   atomic challenge consumption and owner creation;
10. clear any unconsumed challenge, remove temporary elevation and database identity, disable the
    Data API, and verify cleanup; and
11. append the immutable cleanup and owner result records.

The operation accepts no deployment ID, does not read a Deployment Intent, invokes no App Platform
mutation, and does not use the current Candidate wizard. Its idempotency is based on Finance
Application State plus cleanup readback rather than an Application Release.

#### Proposed execution

The Make interface and standalone semantics remain. `bootstrap-owner` does **not** become an
`operational_contract` release transition and is not scheduled by `app-platform-candidate`.

The proposed change is limited to shared readback semantics:

- the operator may reuse the same typed Application State readers that the canonical inspector
  uses for schema, singleton, Principal, and retained-owner facts;
- its request, cleanup, and result remain under
  `.operator-records/staging/owner-bootstrap/<operation-id>/`;
- the canonical release projection may later consume a fresh `retained-owner=valid` readback as a
  prerequisite for registration verification or qualification; and
- no release, profile, foundation, or capability record may claim that it created, owns, or can
  reopen the owner singleton.

This example demonstrates that the operational contract centralizes recurring deployment state,
not every operator procedure. A successful first bootstrap establishes durable Application State;
successor releases observe that state without rerunning the operation.

### Example 2 — `make app-platform-candidate`

#### Current execution

The current shell wizard controls six presentation stages:

1. run repository, project, source, authentication, and infrastructure preflight;
2. create the immutable Deployment Intent and credential-free runtime profile;
3. import and application-validate the supplied Platform Integration Bundle;
4. create or reuse exact source images through GitHub;
5. call `deploy-prepare-finance`; and
6. compile the Finance Application Handoff Request and stop at the App Platform seam.

`deploy-prepare-finance` then encodes this nested order in Make:

```text
bootstrap layer
  → delivery layer
  → Finance image publication
  → foundation layer
  → knowledge release
  → database privileges
  → schema migration
  → attachment resolution
  → attachments layer
  → target readback
```

Each called module validates its own bounded records and prerequisites, and several stages are
already resumable. However, overall progress is still inferred procedurally by the wizard, nested
Make order, transaction-local files, and separate module checks. There is no single projection that
explains whether F1 is reusable, a database operation needs recovery, or only release-specific
attachments remain. Aggregate and granular commands can therefore acquire overlapping but not
identical lifecycle knowledge.

The current wizard correctly stops after Finance handoff creation. App Platform registration,
Finance registration verification, owner bootstrap, and Candidate qualification remain separate
operator operations.

#### Proposed execution

The top-level operator experience remains recognizable, but the wizard becomes a presentation
adapter over shared interfaces:

```text
preflight
  → standalone profile resolution and approval
  → Application Release intent and graph references
  → Platform bundle projection
  → source-image readiness
  → inspect canonical state
  → plan and execute the next permitted Finance transition
  → reinspect after every result
  → compile handoff when the release becomes handoff-ready
  → stop for independent App Platform registration
```

Conceptually, the aggregate flow becomes:

```python
profile = resolve_profile(inputs, prompt)
release = create_release_intent(profile, source, environment_references)

while True:
    projection = inspect_state("staging", graph, deployment_readers, live_readers)
    next_step = projection.next_finance_transition(release.id)
    if next_step == "handoff-ready":
        create_handoff(release.id)
        break
    plan = plan_transition(next_step, projection)
    execute_transition(plan, actions, readers, approvals)
```

The pseudocode illustrates interface ownership; it does not prescribe final function names or
permit one approval to cover several mutations.

For an established compatible F1, the inspector may return `unchanged` for project, bootstrap,
delivery, and foundation after exact records and fresh live readbacks agree. The successor still
creates or verifies its own source images, image binding, profile, database/knowledge compatibility,
attachment generation, target readback, and handoff. If schema and knowledge are already compatible,
their transitions append or reference truthful reuse results rather than rerunning work merely
because a new source revision exists.

For a fresh environment, the same aggregate interface exposes project, bootstrap, delivery,
foundation, database, knowledge, and release transitions in dependency order. For interrupted or
contradictory state, it exposes only the defined recovery action and blocks ordinary successors.

Granular Make targets remain available, but they construct the same semantic transition commands.
Calling delivery before bootstrap, migration before database privileges, or attachments before
resolution therefore receives the same refusal and recovery information as the aggregate flow.
The shell wizard no longer owns an independent definition of completion.

After handoff, App Platform still registers independently. Finance then runs standalone
registration verification and qualification against the exact Application Release. If no owner
exists, the operator may run the separate one-time `bootstrap-owner` procedure; when the retained
owner already exists, qualification only performs fresh owner readback and never reruns bootstrap.

#### Observable difference

| Concern | Current flow | Proposed flow |
|---|---|---|
| Ordering | Encoded by shell/Make call sequence plus module-local checks | Encoded once as transition prerequisites and projected after every result |
| Durable reuse | Determined inside individual layer/knowledge/image implementations | F1/C1 compatibility and readback are visible in one canonical projection; existing adapters still perform the work |
| Granular commands | Validate their bounded local prerequisites | Delegate to the same planner/executor as the aggregate journey |
| Partial execution | Recovered by the affected module when it recognizes its local posture | Canonical projection exposes only the permitted recovery transition across the complete graph |
| Specifications | Existing low-level immutable records under one deployment | Existing records retained and digest-linked by environment, profile, release, request, and result graph records |
| Owner bootstrap | Separate one-time operation | Remains separate; only retained-owner readback participates in later release gates |
| App Platform mutation | Outside the Finance wizard | Remains outside the Finance wizard |

## 15. Adoption sequence

Implementation should proceed in this order:

1. Adopt closed graph models, stable transition identifiers, and synthetic fixtures.
2. Implement profile resolution as a standalone procedure.
3. Implement legacy v1 read-only projection and graph validation.
4. Implement the canonical inspector with fake deployment-state and live-readback adapters.
5. Encode transition prerequisites, plans, outcomes, and recovery decisions.
6. Adapt existing granular commands to shared transitions without removing their interfaces.
7. Adapt aggregate journeys to the same transitions.
8. Add failure-injection, successor, reuse, and aggregate/granular equivalence suites.
9. Pass the repository gate without external mutation.
10. Execute the bounded M12-W5 credential-free successor deployment, manual handoff, registration
    verification, retained-owner readback, and Candidate qualification required by the plan.

Until these steps and the M12-W5 exit gate pass, the design remains proposed and must not be
described as operational.
