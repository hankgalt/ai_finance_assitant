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
        environment-foundation.v1.json
        transitions/<operation-id>/
          transition-request.v1.json
          transition-result.v1.json
    provider-capabilities/
      <capability-id>/
        live-provider-capability.v1.json
        transitions/<operation-id>/
          transition-request.v1.json
          transition-result.v1.json
    candidate/
      <deployment-id>/
        records/deployment-intent.v2.json
        records/deployment-environment-profile.v1.json
        records/application-release.v1.json
        transitions/<operation-id>/
    dirty/
      <deployment-id>/
        records/deployment-intent.v2.json
        records/deployment-environment-profile.v1.json
        records/application-release.v1.json
        transitions/<operation-id>/
    release/
      <deployment-id>/
        records/deployment-intent.v2.json
        records/deployment-environment-profile.v1.json
        records/application-release.v1.json
        transitions/<operation-id>/
    owner-bootstrap/
      <operation-id>/
```

`application-release.v1.json` is absent while a native transaction is still preparing and is
appended only by `release.handoff.create`. Each release transition directory uses the same
`transition-request.v1.json` and optional terminal `transition-result.v1.json` filenames shown for
the durable nodes. Existing low-level transaction directories and filenames remain in place beside
these native graph records.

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

The filenames and contract versions above are the closed Version 1 graph interface. An
implementation may use private helper files, but no second filename may represent one of these
authoritative documents and no `latest` or `current` alias may be introduced.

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

## 16. Closed record contracts and identities

M12-W5 introduces a Version 2 deployment transaction and a Version 1 operational graph. Existing
Version 1 deployment transactions remain byte-for-byte historical inputs. A native graph
transaction is identified by `records/deployment-intent.v2.json`; a legacy transaction is
identified by `records/deployment-intent.v1.json`. A transaction may contain exactly one version.
After the native cutover, legacy transactions are readable through `legacy_v1.py` but cannot be
mutated through the new executor.

The implementation must publish one closed schema family at
`contracts/deployment/finance-operational-contract-graph.v1.schema.json`. Frozen Pydantic models are
the implementation source for that schema, and a deterministic contract test must prove that the
committed schema matches the generated model. Every document forbids additional fields and carries
`contract_version`, `document_kind`, the applicable identity, a timezone-aware recorded timestamp,
and `secret_payloads_recorded=false` where the document could otherwise be mistaken for a secret
carrier.

### 16.1 Required document family

| Document | Required content and role |
|---|---|
| `finance-deployment-intent.v2` | Existing exact source, project, qualification kind, stage, monotonic attachment revision, operator approval, and transaction locator plus the approved profile reference and operational-contract version. It initiates work but is not itself an Application Release. |
| `deployment-environment-profile.v1` | Complete immutable credential-free or live selection, non-secret provider choices and bindings, backend overrides, live-capability requirement digest, optional explicitly selected reusable capability reference, and the final operator approval. |
| `environment-foundation.v1` | Environment/project/region identity and digest references to accepted state-backend, delivery, core infrastructure, database-schema/grant, knowledge, connectivity, identity, and service-boundary results. |
| `live-provider-capability.v1` | Exact compatible foundation reference; selected model, news, and market adapters; terms/rights and budget policy digests; positive numeric secret-version references; IAM/configuration/outbound-data policy digests; and readiness result. No payload is permitted. |
| `application-release.v1` | Deployment transaction, predecessor release when present, exact source and image set, profile, foundation and optional capability references, required schema and knowledge versions, attachment revision/resolution/readback, complete handoff digest, and expected registration identity. Registration verification and qualification are later result edges rather than mutable fields. |
| `transition-request.v1` | Unique operation, stable semantic transition, target identity, predecessor projection digest, complete ordered input references, requested phase when granular execution stops early, permitted mutation summary, authority class, approval, and approval time. |
| `transition-result.v1` | Request digest, semantic outcome, ordered output references, deployment-state and live-readback references, post-transition projection digest, bounded failure/recovery decision when applicable, and completion time. |
| Typed normalized readbacks | Asset-specific closed facts produced by deployment-state and live adapters. A generic provider payload or arbitrary `dict[str, Any]` is not a readback contract. |
| `operational-transition-output.v1` | A bounded machine-result envelope for a CLI caller. It reports the operation, transition, outcome, target, resulting projection digest, valid successors, and safe recovery summary but is not graph authority. |

`GraphReference` is one embedded closed shape containing `document_kind`, `contract_version`, the
referenced semantic identity, repository-root-relative private path, and canonical document digest.
Absolute paths, timestamps used only for presentation, and ambient “latest” pointers are not graph
references.

The closed field groups are:

```text
GraphReferenceV1
  document_kind, contract_version, identity, relative_path, digest

DeploymentEnvironmentProfileV1
  contract_version=1, document_kind, profile_id, target_environment,
  provider_mode, model_mode, market_provider?, news_provider?,
  capability_requirement_digest?, requested_capability_reference?,
  runtime_binding_names, backend_overrides, approved_at, approved=true,
  secret_payloads_recorded=false

EnvironmentFoundationV1
  contract_version=1, document_kind, foundation_id, target_environment,
  application_id, project_id, project_number, region, predecessor_foundation_reference?,
  platform_compatibility_digest, project_readback_reference,
  platform_prerequisite_result_reference, state_backend_result_reference,
  delivery_result_reference, core_result_reference, knowledge_result_reference,
  database_grant_result_reference, schema_result_reference,
  composed_at, secret_payloads_recorded=false

LiveProviderCapabilityV1
  contract_version=1, document_kind, capability_id, target_environment,
  foundation_reference, predecessor_capability_reference?, capability_requirement_digest,
  model_provider, model_mode, news_provider, market_provider,
  terms_and_rights_digest, budget_policy_digest, secret_version_references,
  iam_policy_digest, adapter_configuration_digest, outbound_data_policy_digest,
  readiness_result_reference, accepted_at, secret_payloads_recorded=false

ApplicationReleaseV1
  contract_version=1, document_kind, release_id, deployment_id,
  deployment_intent_reference, predecessor_release_reference?, qualification_kind,
  deployment_stage, source_revision, source_snapshot_digest?, source_image_reference,
  image_publication_reference, profile_reference, foundation_reference,
  capability_reference?, knowledge_result_reference, schema_result_reference,
  attachment_revision, attachment_resolution_reference, attachment_state_reference,
  target_readback_reference, handoff_reference, expected_application_id,
  expected_route_intent, materialized_at, secret_payloads_recorded=false

TransitionRequestV1
  contract_version=1, document_kind, operation_id, transition_id,
  target_identity, authority_class, predecessor_projection_digest,
  input_references, requested_phase?, permitted_mutations,
  approved_at, approved=true, secret_payloads_recorded=false

TransitionResultV1
  contract_version=1, document_kind, operation_id, transition_id,
  target_identity, request_digest, outcome, output_references,
  deployment_state_references, live_readback_references,
  resulting_projection_digest?, recovery_decision?, safe_diagnostic_id?,
  completed_at, secret_payloads_recorded=false
```

Question-mark fields are the only nullable fields in their containing model. A credential-free
profile has no market/news selection, capability requirement, or capability reference. A live
profile always has one model mode, Tavily, exactly one market adapter, and a capability requirement.
It may omit `requested_capability_reference` only when the approved transaction intends to install
a new capability. Before a live Application Release can materialize, it must bind an accepted
capability whose requirement digest and provider selection exactly match the profile. Qualification
kind and deployment stage belong to the intent/release, not to profile identity.

### 16.2 Canonical bytes, digests, and identifiers

All new graph documents reuse the repository's existing canonical JSON rule: UTF-8, sorted keys,
compact separators, Unicode preserved, and non-finite numbers prohibited. A document digest is the
lowercase `sha256:<64 hex>` digest of those complete canonical bytes.

Semantic identity uses a separately defined closed identity payload. Presentation timestamps,
operator account display values, approvals, execution outcomes, and diagnostics never participate
in an identity payload. The Version 1 identifiers are:

| Identity | Derivation |
|---|---|
| `profile_id` | `profile-<64 hex>` from the complete approved non-secret profile identity payload. |
| `foundation_id` | `foundation-<64 hex>` from environment/project/region plus every accepted foundation-component reference and compatibility requirement. |
| `capability_id` | `capability-<64 hex>` from its exact foundation compatibility reference, selected providers, rights/budget/configuration/IAM/outbound-policy digests, and non-secret secret-version references. |
| `release_id` | `release-<64 hex>` from the exact source/image/profile/foundation/optional-capability/attachment/handoff identity payload. |
| `deployment_id` | Retains the existing timestamp/source-prefix/attachment-revision transaction locator. It is not substituted for `release_id`. |
| `operation_id` | `op-<32 lowercase random hex>` generated once per transition request. Retry of the same interrupted request retains the operation; a new approved attempt receives a new operation. |
| `transition_id` | One stable semantic identifier from §19. A milestone or work-item identifier is prohibited. |

Attachment revision allocation scans valid legacy and native intents under the selected environment,
requires global uniqueness, and allocates exactly the preceding maximum plus one while holding the
single-writer lock in §21. Timestamps never select a graph head. Full digests remain in records and
references even when the operator display uses a short prefix.

### 16.3 Node construction and graph heads

A Deployment Intent reserves a transaction before all release artifacts exist. The transaction's
transition results accumulate immutable preparation facts. `release.handoff.create` materializes
the `ApplicationRelease` node only after source images, profile, accepted foundation, optional
capability, schema, knowledge, both target readbacks, and the complete handoff are known. Later
registration, owner-readback, lifecycle, and qualification results point to that exact release.

An Environment Foundation is similarly composed only from accepted component results. A compatible
successor release may reference the same foundation. A changed component creates a new foundation
identity rather than editing F1. A Live Provider Capability always names one exact foundation
identity. Any foundation successor F2 therefore requires a new capability record C2 before a live
release may bind F2, even when the provider assets themselves remain unchanged. In that case the
capability transition may return `unchanged` for the live assets while creating C2 with fresh
compatibility/readiness evidence; it never edits C1 or silently treats C1 as bound to F2.

The foundation's `platform_compatibility_digest` contains only the validated application project,
region, Shared VPC network/subnet, egress posture, target adapter/ingress requirements, issuer,
JWKS URI, audience, and edge-caller reference that affect Finance infrastructure or runtime trust.
It excludes the Platform source revision/authority, Platform qualification status, bundle instance
digest, and active generation because those are release inputs. A new bundle with identical
compatibility facts may therefore reuse F1 after exact validation; changed compatibility facts
compose F2.

The accepted head for an identity family is the only digest-valid node reachable through accepted
successor results that has no accepted successor. Zero heads means absent; more than one head means
conflicting history and blocks mutation. The current release is additionally required to match the
Finance target deployment state and, after registration, the active Platform generation. Directory
order, modification time, and the greatest timestamp never resolve a conflict.

## 17. Asset allocation and deployment-manager authority

The graph must assign every current asset to exactly one state identity or standalone lifecycle.
The following allocation is normative for the M12-W5 implementation and the future adapters it
models:

| Asset or fact | Owning identity | Responsible deployment-manager view | Successor behavior |
|---|---|---|---|
| Existing GCP project, organization/folder, billing, and initial project creation approval | Standalone project bootstrap prerequisite | GCP Resource Manager, Billing, and Service Usage | `gcp-project-bootstrap` remains a separately approved pre-graph procedure. The graph consumes fresh project readback and never recreates a selected existing project. |
| Required project APIs and Cloud Run service-agent posture | Environment Foundation prerequisite | GCP Service Usage and project IAM policy | Reconcile through `environment.platform-prerequisites.reconcile`; reuse only after fresh readback. |
| Protected Terraform state bucket and bootstrap lineage | Environment Foundation | Bootstrap Terraform state plus GCS object/version posture | Reused by all releases in the environment; a different project or invalid lineage creates or requires a different foundation. |
| Artifact Registry repository, WIF/delivery identity, immutable-tag policy | Environment Foundation | Delivery Terraform state and registry/IAM readback | Repository and identity persist; release image manifests remain release-owned. |
| Runtime/migration/retention service accounts, budget, Cloud SQL, PSC address/rule/private DNS, database, runtime secret metadata, and managed jobs | Environment Foundation | Foundation Terraform state, GCP readback, and database manager ledgers | Compatible releases reuse them. An approved component change composes F2. |
| Base database grants and schema version | Environment Foundation component | Privilege operation/result, migration ledger/job result, and database readback | An unchanged requirement is reused after readback. A schema or grant change composes a successor foundation. Temporary Data API and operator identity are never foundation assets. |
| Finance/Tax collection versions, active aliases, runtime-key version reference, and readiness | Environment Foundation component | Knowledge release/activation records and bounded Qdrant readback | Reuse requires exact collection/alias/runtime-key posture. A changed knowledge identity composes a successor foundation. |
| Provider account approvals, terms/rights, selected adapters, provider secret versions, accessor IAM, provider budgets, outbound-data policy, and readiness | Live Provider Capability | Capability Terraform state when introduced, Secret Manager metadata/IAM, policy records, and provider readiness adapters | C1 may serve many compatible live releases. Credential-free releases detach runtime bindings but do not destroy C1. Adapter or rights changes create C2. |
| Source images and attestations in GitHub/GHCR | Application Release preparation | GitHub workflow result, provenance attestation, and registry manifest readback | Reuse is permitted only for the exact source and manifest digests; evidence is rebound to the new transaction without qualification inheritance. |
| Backend/frontend/proxy manifests in Finance Artifact Registry | Application Release stored in Foundation-owned registry | Publication record and Artifact Registry manifest/tag readback | The immutable release tags/digests are release-owned. A conflicting immutable tag blocks rather than overwrites. |
| Stable Cloud Run service names, service accounts, network boundary, and caller class | Environment Foundation service boundary | Foundation outputs plus attachments Terraform state and GCP readback | Names and privilege boundaries may persist; the exact revision and runtime configuration are release-owned. |
| Cloud Run image, profile environment, secret references, scaling/probes, revision, target annotations, IAM binding, and attachment resolution | Application Release | Attachments Terraform-state lineage/serial plus Cloud Run/IAM readback | A successor release advances the shared attachment-state lineage and records its exact serial/configuration. Credential-free removes live bindings without destroying capability. |
| Platform Integration Bundle imported into Finance | Application Release input | Finance application validation record; Platform remains source owner | Exact bytes and digest are release inputs, not Platform State and not an Environment Foundation fact. |
| Application Handoff Request, target set, registration verification, and qualification | Application Release | Finance handoff/result records plus read-only Platform registration interface | Every release has its own handoff and verification. Evidence never transfers to a successor. |
| Platform registration, active generation, Shared Edge, membership, OAuth/session/signing, Shared VPC host, and project connection | Platform State, never a Finance graph node | App Platform durable state exposed only through the accepted verification interface | Finance records a read-only verification result. Finance transitions never mutate or import this state. |
| Consumed owner-bootstrap singleton and retained owner Principal | Standalone Finance Application State | PostgreSQL schema/singleton/Principal readback | `bootstrap-owner` remains separate. Releases require only a fresh retained-owner readback. |

The attachments Terraform state is environment-scoped deployment-manager state even though its
desired workload configuration belongs to one release. Each accepted release result therefore binds
the exact state lineage and serial it advanced. It must not imply that the release owns the state
bucket or may discard predecessor history.

## 18. Qualification-kind and mutation authority

Qualification kind controls source and evidence authority, not a separate staging environment.
All three kinds may reference the same converged F1 and, when applicable, C1.

| Authority | Source constraint | Environment mutation | Foundation/capability reuse | Registration and product journey | Persisted qualification |
|---|---|---|---|---|---|
| `dirty` | Any branch; clean or modified exact local snapshot | May execute approved staging transitions for testing and must retain truthful operation records | May create or reconcile durable assets. Candidate or Release may later reuse them only through fresh native reconciliation; the dirty release itself is never a predecessor gate or evidence source. | May register and run the journey diagnostically when separately authorized | Prohibited. No qualification-result document may be written. |
| `candidate` | Clean, pushed, non-`main` exact source | May create or update approved staging Foundation, Capability, and Release state | May accept/reuse converged durable nodes after exact graph, manager, and live readback | May produce Candidate registration, verification, and qualification for its exact release | Candidate result only; never Release or production evidence. |
| `release` | Clean, pushed `main` source | May create or update approved staging Foundation, Capability, and Release state | Reuse requires its own fresh reconciliation; Candidate qualification is irrelevant to environment-asset reuse | May produce staging Release registration and qualification under M12-W7 | Release result only for the exact selected release; never production evidence. |

A durable Environment Foundation or Live Provider Capability is environment state rather than
qualification evidence. It may have first been created during a dirty operation, but Candidate or
Release use requires a new transition result that independently reconciles its exact request,
deployment-manager state, and live state. That result does not promote the dirty Application
Release. A dirty Application Release can never satisfy the registered-and-validated credential-free
predecessor required for live capability installation.

M12-W5 implements credential-free Candidate authority. It implements the live-capability and
Release rules as pure models, fixtures, planner decisions, and fake adapters only. Provider-mutating
live adapters remain M12-W6 authority; App Platform rollback/restoration execution remains App
Platform/M12-W7 authority; production adapters remain M13 authority.

## 19. Semantic transition catalogue

The stable Version 1 transition identifiers are listed below. A `*.reconcile` transition may expose
`input`, `plan`, `apply`, and `readback` phases to existing granular commands, but those are phases
of one semantic transition, not independent lifecycle authorities. A successful transition result
is appended only after its required final readback converges. A request that stops after an earlier
phase remains incomplete and exposes that same transition as the only ordinary successor.

| Transition identifier | Target and prerequisites | Accepted result and current adapter |
|---|---|---|
| `environment.project.verify` | Selected project identity and approved project input | Fresh project/number/parent/billing/service posture; `gcp_project.py`. Read-only. |
| `environment.platform-prerequisites.reconcile` | Verified project; explicit repair approval when anything is missing | Required APIs, Cloud Run service identity, and exact service-agent binding; `gcp_project.py`. |
| `release.intent.create` | Resolved approved profile, source/project preflight, single-writer attachment allocation | Version 2 Deployment Intent and profile references; `deployment_cli.py` plus `profile_resolution.py`. Local append only. |
| `release.platform-input.bind` | Native intent and exact independently supplied bundle/digest | Validated application projection and integration record; existing bundle import seam. Local append only. |
| `release.source-images.ensure` | Exact source intent and GitHub authentication | Exact workflow/attestation/manifest result; `source_images.py`. |
| `foundation.state-backend.reconcile` | Verified project and bound platform input | Valid bootstrap state bucket/lineage and normalized readback; current `bootstrap` layer implementation. |
| `foundation.delivery.reconcile` | Accepted state backend | Registry, delivery identity/IAM, APIs, Terraform lineage/serial, and provider readback; current `delivery` layer. |
| `release.images.publish` | Accepted delivery and exact source images | Exact backend/frontend/proxy manifests in Finance registry; `image_publication.py`. |
| `foundation.core.reconcile` | Accepted backend/delivery, published images when jobs require them, and platform network input | Foundation Terraform result plus project/network/database/identity/job readback; current `foundation` layer. |
| `foundation.knowledge.reconcile` | Core data services and exact knowledge contract | Published or reused collection/alias/runtime-key result and live readiness; current knowledge operator. |
| `foundation.database-grants.reconcile` | Core database and approved SQL/policy digest | Verified persistent grants with temporary Data API/IAM capability absent on exit; `database_privileges_operator.py`. |
| `foundation.schema.reconcile` | Accepted grants and exact migration requirement | Schema/migration ledger and live readback with no concurrent/incomplete execution; `migration_operator.py`. |
| `foundation.compose` | All required foundation components converged | One immutable Environment Foundation node. Local append only; no external mutation. |
| `capability.live-providers.reconcile` | Compatible accepted foundation; successful registered and validated non-dirty credential-free predecessor; complete approved live selection | Live Provider Capability, secret metadata/IAM/budget/configuration/readiness, and cleanup-safe result. Model/fake only in M12-W5; live adapter begins in M12-W6. |
| `release.attachments.resolve` | Exact images, accepted foundation, profile, optional compatible capability, schema, and knowledge | Complete non-secret attachment resolution; `resolution_cli.py`. Local append only. |
| `release.attachments.reconcile` | Exact resolution and approved attachments saved plan | Complete `web`/`api` workload configuration, attachments-state lineage/serial, and all-or-none live posture; current `attachments` layer. |
| `release.targets.verify` | Successful attachment reconciliation | Closed Finance attachment readback for both targets; `attachment_cli.py` and `cloud_run_readback.py`. Read-only provider operation plus local append. |
| `release.handoff.create` | Verified complete targets and all immutable release inputs | Application Handoff Request plus materialized Application Release node; current application handoff seam. Local append only. |
| `release.registration.verify` | Independently completed App Platform registration for the exact handoff | Stable active generation and target comparison through `registration_verification.py`. No Finance or Platform mutation. |
| `release.owner.verify` | Registered route and live schema | Retained active owner and consumed singleton readback. It never calls `bootstrap-owner`. |
| `release.candidate.qualify` | Candidate authority, registration and owner verification, stable target/runtime posture | Exact Candidate result or, for dirty, ephemeral diagnostics only; `candidate_qualification.py`. |
| `release.generation-lifecycle.verify` | M12-W7 release authority and canonical App Platform rollback/restoration evidence | Read-only Finance verification bound to the restored selected generation. Model/fake only in M12-W5. |
| `release.staging.qualify` | Clean `main` release, live capability, registration, lifecycle verification, retained owner | Exact staging Release result. Model/fake only in M12-W5; execution begins in M12-W7. |

The manual App Platform registration step is deliberately absent from this catalogue because it is
not a Finance transition. `bootstrap-owner` is also absent because it is a standalone one-time
Application State operation. Project creation remains the separately authorized
`gcp-project-bootstrap` prerequisite; the recurring graph begins by verifying the selected project.

Every catalogue entry is implemented as data in `transitions.py`, not as a separate conditional
tree in each caller. Its declaration includes required identity kinds, allowed authority classes,
input and readback types, permitted action adapter, mutation summary, approval policy, success
outcomes, recovery policy, and successors. Registration of an entry without all of those fields is
a contract-test failure.

The exact ordinary-predecessor matrix is:

| Transition | Required accepted predecessors or procedure |
|---|---|
| `environment.project.verify` | Selected project configuration and inspection approval |
| `environment.platform-prerequisites.reconcile` | `environment.project.verify` |
| `release.intent.create` | `resolve_profile` plus `environment.project.verify` |
| `release.platform-input.bind` | `release.intent.create` plus exact bundle/digest input |
| `release.source-images.ensure` | `release.intent.create` and `release.platform-input.bind` |
| `foundation.state-backend.reconcile` | `environment.platform-prerequisites.reconcile` and `release.platform-input.bind` |
| `foundation.delivery.reconcile` | `foundation.state-backend.reconcile` |
| `release.images.publish` | `foundation.delivery.reconcile` and `release.source-images.ensure` |
| `foundation.core.reconcile` | `foundation.delivery.reconcile`, `release.images.publish`, and `release.platform-input.bind` |
| `foundation.knowledge.reconcile` | `foundation.core.reconcile` |
| `foundation.database-grants.reconcile` | `foundation.core.reconcile` |
| `foundation.schema.reconcile` | `foundation.database-grants.reconcile` |
| `foundation.compose` | `foundation.core.reconcile`, `foundation.knowledge.reconcile`, and `foundation.schema.reconcile` |
| `capability.live-providers.reconcile` | `foundation.compose` plus exact credential-free predecessor `release.targets.verify` and `release.registration.verify` from a non-dirty release |
| `release.attachments.resolve` | `release.images.publish`, `foundation.compose`, approved profile, and matching `capability.live-providers.reconcile` only for live |
| `release.attachments.reconcile` | `release.attachments.resolve` |
| `release.targets.verify` | `release.attachments.reconcile` |
| `release.handoff.create` | `release.targets.verify` and every identity reference needed to materialize the release |
| manual App Platform registration | Complete handoff; outside Finance execution |
| `release.registration.verify` | `release.handoff.create` plus independently completed Platform registration |
| `release.owner.verify` | `release.registration.verify` and live Application State readback |
| `release.candidate.qualify` | `release.registration.verify`, `release.owner.verify`, `release.targets.verify`, accepted foundation, and Candidate or diagnostic dirty authority |
| `release.generation-lifecycle.verify` | Live `release.registration.verify` plus independently produced canonical App Platform rollback/restoration evidence |
| `release.staging.qualify` | `release.generation-lifecycle.verify`, `release.owner.verify`, accepted live capability, and Release authority |

An accepted compatible predecessor may satisfy a durable environment dependency with `unchanged`;
the engine need not manufacture a new mutation result for every release. It still performs fresh
three-way reconciliation and records the new release's exact references. A recovery decision may
temporarily replace one ordinary predecessor edge only when the catalogue entry names that exact
recovery; callers cannot supply an arbitrary bypass.

## 20. Inspection adapters and normalized comparison

`inspection.py` depends on typed protocols rather than invoking provider commands directly. The
minimum internal seams are:

```python
class DeploymentStateReader(Protocol):
    def read(self, request: DeploymentReadRequest) -> DeploymentStateFacts: ...

class LiveStateReader(Protocol):
    def read(self, request: LiveReadRequest) -> LiveStateFacts: ...

class TransitionAction(Protocol):
    def execute(self, request: ActionRequest) -> ActionReceipt: ...
```

These are internal seams behind the four-function external interface in §4. A protocol is added
only where M12-W5 has at least a production adapter and a deterministic fake. Action receipts are
not accepted state; they merely trigger mandatory manager/live readback.

| Asset family | Normalized deployment-manager facts | Normalized live facts |
|---|---|---|
| Project/prerequisites | Selected configuration and prior project-operation result | Project ID/number, lifecycle, parent, billing-enabled boolean, required services, service-agent binding |
| Terraform layers | Backend bucket/key, state lineage, serial, exact resource-address/type/identity projection, non-sensitive output digests | Allow-listed GCP resource identity, ownership labels, IAM, network, database, job, and readiness posture |
| Images | Workflow run/provenance subject and registry manifest binding | Exact GHCR/Artifact Registry digest, immutable tag target, attestation subject/source revision |
| Database | Privilege result, migration ledger, job execution identity/result | Schema version, required roles/grants, temporary-user absence, Data API disabled posture |
| Knowledge | Knowledge operation/activation ledger and contract digest | Collection/alias/version/digest/point-count/readiness and key-version posture through a bounded application-owned reader |
| Attachments | Attachments-state lineage/serial and expected release configuration | Exact Cloud Run revision, image digest, environment/profile, secret references by version only, network, ingress, IAM, URI, audience, labels, and readiness |
| Registration | Expected handoff/application/release identity | Accepted Finance verification projection of durable App Platform family, generation, active pointer, and target results |
| Owner | Schema/bootstrap policy requirement | Consumed singleton plus active owner status/role/method/version; issuer/subject and email are not returned to the graph |

Terraform state is parsed in memory through a read-only Terraform interface and immediately reduced
to the allow-listed projection. Raw state, sensitive values, and provider payloads are never written
to operator records or diagnostics. Knowledge/provider adapters may use an existing runtime identity
or secret reference internally, but the inspector never receives, returns, compares, or persists a
secret payload.

A readback is fresh only when it is produced during the current inspection invocation. A pre-action
fact must be observed after the command starts; a post-action fact must be observed after the action
receipt. A historical readback document is provenance, never a substitute for fresh acceptance or
`unchanged`. Adapter results carry contract version, observation time, target identity, and a
canonical normalized digest. Provider timestamps and unrelated generated metadata are excluded
from equality by the typed model rather than stripped from arbitrary payloads.

The inspector returns these projection classifications:

| Classification | Meaning |
|---|---|
| `absent` | No accepted node or managed/live asset exists. |
| `converged` | Graph, deployment-manager, and live facts agree for one accepted node. |
| `successor-planned` | Accepted predecessor still converges and one explicit desired successor differs. |
| `interrupted` | A request exists without a terminal accepted result and exact ownership permits its declared recovery. |
| `drifted` | An accepted node disagrees with manager or live state. |
| `recovery-required` | A declared safe recovery exists but ordinary successor work is locked. |
| `blocked` | Authority, ownership, prerequisite, graph integrity, or a safe recovery path is missing. |

`plan_transition` consumes only this projection and one typed command. It cannot perform an
additional provider read, reinterpret an environment file, or infer success from a path.

## 21. Concurrency, atomic persistence, and selection

M12 Version 1 is explicitly a single-operator-host, single-writer system for one target environment.
It is not a distributed controller. Before allocating a revision, appending a request, or running a
transition, `record_graph.py` obtains an exclusive operating-system advisory lock at
`.operator-records/<environment>/.operational-contract.lock`. The lock is held across inspection,
plan display, approval, predecessor recheck, action, post-readback, and result append. Inspection
without a planned mutation may use a shared lock. The lock file is synchronization metadata, not a
state record or current-deployment pointer; process termination releases the lock.

Separate-host concurrent writers are unsupported in M12 and must be stated by the operator
preflight. Terraform's remote locking continues to protect Terraform state, immutable registries
protect image tags, database/Qdrant operations use their own exact-operation guards, and the
mandatory immediate pre-mutation reread detects changes made outside the local writer. A future
controller may replace the single-host lock with a distributed lease behind the same interface;
that is not required for M12-W5.

Every private directory is mode `0700`; every record is mode `0600`. Record append uses a temporary
file in the destination directory, flush plus file `fsync`, atomic `os.replace`, and parent-directory
`fsync`. Existing paths are never overwritten. An exact duplicate write returns `unchanged` only
when canonical bytes match; different bytes at a claimed immutable path are corruption and block
the environment.

The transition request is durable before mutation. If the process exits afterward, its absence of
a terminal result projects as interrupted rather than success. Results are append-only and bind the
request digest. A failed result does not authorize a retry by itself; the transition catalogue
selects either resume of the same operation, an explicit recovery operation, or a new approved
request after cleanup.

Native scanners enumerate only their declared roots and filenames. Legacy scanners enumerate only
candidate/dirty/release Version 1 paths. The new `foundations/`, `provider-capabilities/`, and lock
paths can therefore never be parsed as Deployment Intents by a broad glob. Malformed files,
duplicate identities/revisions, missing references, digest mismatch, cycles, multiple accepted
heads, and references escaping the operator-record root fail before an external command.

## 22. Recovery, replay, and adoption decisions

The catalogue supplies an asset-specific recovery policy, but every policy starts from these rules:

| Posture | Required decision |
|---|---|
| Exact result, manager state, and fresh live state agree | Return `unchanged`; append no replacement result. |
| Request exists, result is absent, and manager/live state prove the exact requested mutation completed | Permit only that transition's `resumed` completion path and append a result bound to the original request. |
| Request exists and a temporary capability or partial mutation remains | Expose only its declared cleanup, repair, or resume action. Ordinary successors remain locked. |
| Manager and live state agree but no request or legacy ownership projection exists | Block as unowned/unrecorded state. M12-W5 adds no general import or silent adoption path. |
| Graph and manager state agree but live state differs | Report drift; expose only the transition's approved reconciliation or recovery. |
| Graph and live state agree but manager state is absent/stale | Block normal apply. State recovery/import requires separate authority not created by this proposal. |
| Result claims success but a required asset is absent | `recovery-required`; never `unchanged`. |
| Any subset of an atomic family differs | Block the complete family; never accept the passing member. |

Specific policies are:

- Terraform transitions may resume only from the exact saved plan/request and validated current
  state. A stale plan is discarded as an execution artifact and requires a fresh approved request;
  it is never applied. A partial apply is re-inspected and may produce only an allow-listed
  non-destructive recovery plan under the existing layer policy.
- Immutable image-tag disagreement is blocked. A new release/tag identity is required; overwrite is
  not recovery.
- Knowledge reuse requires exact contract/evidence digest and fresh collection, alias, runtime-key,
  rollback, and cleanup posture. Otherwise the approved full publication transition runs; it does
  not synthesize reuse evidence.
- Database temporary Data API/IAM capability is safe to reuse only inside the matching approved
  operation, is always removed on exit, and leaves the transition recovery-required until cleanup
  readback passes.
- Attachment recovery validates the complete `web`/`api` set and attachments-state lineage. A
  partial target posture can be repaired only through one reviewed complete-set plan.
- Registration disagreement is blocked for Finance. The operator returns to App Platform; Finance
  does not repair Platform State.
- Qualification interruption or failure never becomes evidence. Qualification-created product
  data must be cleaned before a new attempt, and the exact release is freshly reconciled first.
- `legacy_v1.py` is the only M12-W5 adoption path for existing M12-W4 records. It emits a read-only
  projection with source references and digests and never fabricates a native transition result.

## 23. Operator interface and compatibility cutover

Human presentation goes to the terminal. Machine output goes only to an explicitly selected private
result file or to a stdout mode that emits one JSON document and no Make echo/prompt text. The
Version 1 result envelope contains no provider payload, identity value, command, SQL, Terraform
output, environment contents, or secret-bearing path.

CLI outcome semantics are:

- exit `0` for `created`, `updated`, `unchanged`, or `resumed`;
- exit `2` for a typed validation refusal, `recovery-required`, or `blocked` decision;
- exit `130` for an operator interrupt after bounded interrupted/cleanup recording when execution
  had started; and
- another nonzero exit only for an unexpected failure handled under the repository diagnostic
  standard with a safe diagnostic identifier. Raw exception/provider detail is terminal-only when
  `FA_DEBUG=1` and never enters a record.

Aggregate journeys repeatedly inspect and execute the next valid transition. Existing granular
targets construct the same command with an optional requested stopping phase. The Makefile remains
a presentation and composition surface; it contains no lifecycle-success inference. In particular:

- `deploy-prepare-finance` delegates until the release is target-verified;
- `app-platform-candidate` resolves a profile, creates the native transaction, delegates Finance
  transitions, creates the handoff, and stops;
- App Platform registration remains a separate operator action with separate identity;
- `app-platform-registration-verify` and Candidate qualification resume the exact release after
  the manual seam; and
- `bootstrap-owner` remains independent and returns `unchanged` for the retained valid owner.

Cutover is selected by the intent contract, not an environment flag. Version 1 transactions remain
read-only legacy graphs. Version 2 transactions use the operational engine for every converted
transition and may not fall back to the former module-local completion logic. Existing action and
readback modules remain behind adapters, but their callers stop making lifecycle decisions. Once a
transition family converts, tests must prove that deleting the engine would force its ordering,
reuse, and recovery logic back into multiple callers; a pass-through wrapper is not accepted.

## 24. Proposed M12-W5 implementation plan

Implementation is contract-first and incremental. Each phase is independently reviewable and must
pass its focused deterministic gate before the next phase begins. Phases 1 through 10 are
credential-free and perform no external mutation.

### Phase 1 — contract models and fixtures

1. Add the `operational_contract` package and frozen models from §16.
2. Add the committed closed schema and generation-equality test.
3. Add canonical identifier/digest fixtures, invalid-reference/cycle fixtures, and transition
   catalogue fixtures.
4. Prove no model accepts a secret payload, absolute path, unknown field, work-item identifier, or
   non-canonical digest.

**Gate:** focused model/schema tests pass; no existing CLI or Make behavior changes.

### Phase 2 — record graph, locking, and legacy projection

1. Implement atomic private append, graph loading, reference validation, unique-head selection, and
   the single-writer lock.
2. Implement Version 1 transaction discovery and read-only projection for representative synthetic
   M12-W4 graphs.
3. Update attachment-revision allocation to scan legacy and native intents without broad globs.
4. Add corruption, duplicate, cycle, escape, interrupted-request, concurrency, and crash-point
   failure injection.

**Gate:** synthetic legacy bytes remain unchanged; native and legacy scans cannot consume each
other's paths; no external adapter is reachable.

### Phase 3 — standalone profile resolution and native intent

1. Implement every selector/parameter/prompt combination in ADR-036.
2. Move profile choice out of `deployment_cli.py`; keep that CLI as the presentation adapter.
3. Write Version 2 intent plus profile atomically under the environment lock.
4. Keep current Version 1 models available only to the legacy reader.

**Gate:** complete profile matrix, approval, cancellation, and monotonic revision tests pass;
credential-free remains the default only after unresolved selection reaches the prompt.

### Phase 4 — canonical inspection and planner

1. Implement typed fake deployment/live adapters for every §20 asset family.
2. Implement graph/manager/live normalization, projection classifications, unique accepted heads,
   and permitted-next-transition calculation.
3. Encode the §19 transition catalogue as data and validate every declaration is complete.
4. Test every mismatch row, deliberate successor versus drift, F1/C1 reuse, incompatible F2/C2,
   dirty/Candidate/Release authority, and non-inheritance.

**Gate:** inspection and planning are pure/read-only; exhaustive table-driven tests pass without
credentials, subprocesses, or private r35 files.

### Phase 5 — executor and recovery protocol

1. Implement request append, approval handoff, immediate predecessor recheck, action invocation,
   mandatory post-readback, result append, reprojection, and result envelope.
2. Add deterministic action fakes that fail before mutation, after partial mutation, after action
   success, during readback, during cleanup, and during result persistence.
3. Prove aggregate and granular requested phases return the same projection and recovery decision.
4. Adopt the repository error/diagnostic standard at each touched external seam.

**Gate:** all outcome, retry, cleanup, interruption, locking, and unexpected-error tests pass; no
production action adapter is enabled.

### Phase 6 — Environment Foundation adapters

1. Adapt project/prerequisite, bootstrap, delivery, foundation, knowledge, database-grant, and
   migration implementations behind catalogue actions/readers.
2. Make existing granular Make targets call the same planner/executor with a requested phase.
3. Compose F1 only after every required component converges; prove an unchanged successor source
   reuses it and a changed component creates F2.
4. Remove environment-completion decisions from the adapted callers while retaining their bounded
   action implementations and public Make names.

**Gate:** current deterministic Terraform policy tests plus new environment transition,
state-lineage, partial-apply, temporary-capability, knowledge-reuse, and aggregate/granular tests
pass.

### Phase 7 — Application Release adapters

1. Adapt bundle binding, source images, image publication, attachment resolution, attachment apply,
   target readback, and handoff creation.
2. Materialize the Application Release only at handoff readiness and bind every required digest.
3. Prove a profile change changes release identity; credential-free detaches live bindings in fake
   capability scenarios without deleting C1.
4. Preserve the manual Platform seam and exact complete-set behavior.

**Gate:** a synthetic fresh environment and an F1-reusing successor both reach handoff-ready through
aggregate and granular paths with identical projections.

### Phase 8 — registration, retained owner, and qualification adapters

1. Adapt registration verification and retained-owner readback as nonmutating transitions.
2. Keep `bootstrap-owner` standalone while sharing typed Application State readers where useful.
3. Adapt Candidate qualification to require the exact native release and post-journey
   reconciliation; dirty runs remain diagnostic and write no result.
4. Model W6 live capability and W7 lifecycle/Release transitions with fakes only.

**Gate:** exact-release Candidate, dirty non-persistence, owner non-bootstrap, registration drift,
cleanup, active-generation change, and successor non-inheritance tests pass.

### Phase 9 — aggregate cutover and duplicate-logic removal

1. Convert `deploy-prepare-finance` and `app-platform-candidate` into presentation loops over the
   shared projection and executor.
2. Remove nested command-order/file-presence success decisions from shell and Make recipes while
   retaining every current granular target.
3. Make Version 2 transactions fail rather than call legacy lifecycle logic.
4. Add interface tests that run the same fixture through every granular phase and the aggregate
   journey and compare final graph, action calls, prompts, and machine result.

**Gate:** one lifecycle authority remains for native transactions; legacy transactions remain
readable and byte-identical.

### Phase 10 — repository and security qualification

1. Run focused infrastructure, backend handoff/identity, frontend deployment, Terraform, workflow,
   contract, and security tests.
2. Run the complete repository gate required by M12.
3. Inspect the change for secrets, protected state, unsafe diagnostics, raw Terraform/provider
   output, private-record fixtures, and undocumented external interactions.
4. Update affected module README/docstrings, system-design consumers, Make help, and M12 status
   truthfully without claiming external qualification.

**Gate:** deterministic M12-W5 implementation is accepted on a clean pushed revision. No cloud or
App Platform mutation has occurred merely because this gate passes.

### Phase 11 — bounded credential-free exit qualification

Under the explicit M12-W5 operator approvals, create one new clean pushed non-`main`
`credential_free` transaction. Run the aligned Finance flow, cross the manual App Platform handoff,
verify registration in place, reread the retained owner, and run Candidate qualification. Capture
the complete immutable private graph and least-data EVAL-21 result. Do not install or call live
providers, rerun owner bootstrap, exercise Platform rollback, change DNS/OAuth, or clean the former
project.

If the live path fails, retain the failed/interrupted records, collect all transition and readback
disagreements, return to the earliest affected implementation phase, and fix the coherent contract
before another qualification attempt. Do not patch only the last surfaced symptom.

**Gate:** every M12-W5 exit condition in the owning plan passes for the exact successor. Only then
may M12-W6 live-provider-capability implementation begin.

## 25. Implementation readiness boundary

With §§16–24 accepted, implementation may begin at Phase 1 without inventing state identity,
authority, ordering, persistence, reconciliation, recovery, or cutover policy in code. Code-level
helper names and private composition may change when they improve module depth, but any change to a
document shape, semantic transition, asset owner, authority matrix, recovery decision, operator
outcome, or phase gate requires this proposal and its authoritative consumers to change first.

The following later adapters are intentionally not implementation blockers for M12-W5:

- live Secret Manager/provider-rights/readiness mutation for
  `capability.live-providers.reconcile` belongs to M12-W6;
- App Platform whole-generation rollback/restoration remains an App Platform operation whose
  Finance verification adapter belongs to M12-W7; and
- production project/profile/activation behavior belongs to M13.

M12-W5 still models those interfaces with closed types and deterministic fakes so the
credential-free implementation cannot create an incompatible state model. It does not make the
later operations executable or authorized.
