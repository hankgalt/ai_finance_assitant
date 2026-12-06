# AI Finance Assistant product backlog

Status: **Supporting backlog — not implementation authority or current work status**

This document records useful future work that has not been adopted into a milestone. A backlog
item does not authorize implementation, external mutation, deployment, release, or a change to the
current work item. The [milestone dashboard](plans/README.md) remains the source of truth for
repository work status and sequencing.

Before implementation, promote an item through the applicable Finance-owned requirement,
architecture decision, milestone, and evaluation gate. Resolve its open decisions there rather
than treating the recommendation below as an accepted design.

## BL-001 — Finance Principal administration command

Status: **Deferred — not scheduled**

Trigger: before a managed App Platform environment needs to admit a second Finance Principal or
otherwise manage Principals outside the explicit initial-owner bootstrap.

### Context

M12 deliberately keeps initial owner creation as an explicit, separate `bootstrap-owner` operator
step after candidate route activation. The command consumes the exact bundle, arms a one-use
challenge, opens the App Platform logout/login ceremony, and atomically consumes the durable
database marker. Normal requests cannot create the owner. This backlog item does not remove,
automate, or merge that step.

App Platform Membership and a Finance Application Principal are separate controls. App Platform
owns its Platform Member Directory and restricted-route admission. Finance owns its Principal
records, roles, status, provider rights, and resource authorization, and would own any future
market-data Feature Entitlement. Adding a Platform Member must never create a Finance Principal
implicitly, and a Finance command must never mutate App Platform membership.

The M12-W2 repository layer provides an explicit later-Principal provisioning seam, but Finance
does not yet expose a reviewed operator command for it. Until this item is promoted and delivered,
unknown platform subjects remain denied.

### Recommended scope

- Add a typed backend administration CLI and a `make principal-add` wrapper for explicit Finance
  Principal creation.
- Derive expected Platform trust values from the validated bundle. Prefer an explicit,
  browser-authenticated Platform login for the immutable subject rather than operator-entered
  identity; require an explicit Finance role and do not require display email.
- Refuse an existing issuer/subject, principal-ID collision, implicit upsert, role replacement, or
  reactivation. Adding a Principal must not become an undeclared update operation.
- Perform exact database readback before reporting success. Return a bounded, redacted operator
  result suitable for evidence without emitting assertions, credentials, database secrets, or
  unnecessary personal data.
- Use the approved managed-database administration path. Do not add a public HTTP administration
  endpoint or expose the operation through the normal application runtime.
- Add a read-only `principal-list` command or equivalent exact readback surface needed to review
  the result. Keep disablement, role changes, deletion, ownership transfer, and data reassignment
  outside this item unless separately designed and accepted.
- Cover SQLite and PostgreSQL behavior, duplicate and collision refusal, optional display metadata,
  role validation, transaction rollback, readback failure, and safe operator output with
  deterministic tests.
- Document the two required operator actions: App Platform separately activates the subject as a
  Platform Member, and Finance separately creates the Application Principal. Neither action alone
  grants usable Finance access.

An illustrative interface is:

```text
make principal-add \
  PRINCIPAL_ROLE=viewer
```

The final command shape, allowed roles, secure execution mechanism, subject source/readback,
personal-data handling, and evidence format remain open until the item is promoted.

### Promotion and acceptance gates

Before scheduling this work:

1. select the owning milestone and map the change to the applicable requirement, ADR, and
   evaluation case;
2. decide whether later Principal creation is viewer-only or may create another owner;
3. define how an operator obtains and verifies the exact platform issuer/subject without reading
   or mutating Platform State from Finance automation;
4. define the managed PostgreSQL execution identity, connectivity, audit, and redaction boundary;
5. prove that duplicate execution cannot change an existing Principal, role, or status; and
6. qualify the complete two-control experience: platform admission plus Finance authorization,
   including denial when either control is absent or revoked.

## BL-002 — Reusable continuous Terraform reconciliation module

Status: **Feasibility review candidate — not scheduled**

Trigger: before Finance replaces explicit operator-run Terraform entry points with a continuously
running infrastructure manager, exposes Terraform execution through another protocol, or adopts a
Kubernetes controller and Custom Resource Definition (CRD).

### Context

The current Finance Terraform entry points are bounded operator workflows for planning,
qualification, provisioning, readback, and destruction. They are not a continuously running
control plane. Reusing those shell and Make entry points directly from a gRPC server, Kubernetes
controller, Temporal worker, MCP server, or another automation host would duplicate ordering,
policy, locking, redaction, evidence, and failure-recovery behavior across callers.

Review the feasibility of extracting a reusable, independently versioned Go module that owns a
small infrastructure-reconciliation interface and a deep implementation. The module would
coordinate Terraform execution, Finance policy checks, state locking, exact readback, drift
detection, retries, cancellation, and redacted results. Protocol and operator experiences would be
adapters at the module seam rather than alternate implementations of infrastructure policy.

A Kubernetes controller with a Finance-owned CRD is the leading design hypothesis because its
declarative desired state, generation tracking, status conditions, work queue, retry behavior,
leader election, and finalizers align with continuous reconciliation. It is not yet the accepted
design. Finance currently deploys application workloads to Cloud Run and has no accepted
Kubernetes control-plane requirement, so the review must determine whether operating a cluster
solely for Terraform reconciliation is justified.

This item does not authorize automatic apply, a Kubernetes cluster, a CRD, a network service, an
MCP tool, App Platform mutation, or replacement of the current M12 operator gates.

### Feasibility-review scope

- Define continuous infrastructure management precisely: desired-state observation, drift
  detection, credential-free planning where possible, policy evaluation, authorized remediation,
  exact provider readback, durable status, and bounded retry after partial failure. Distinguish
  reconciliation from release deployment, database migration, App Platform registration, and
  former-project cleanup.
- Design the module interface at least twice. Prefer a small interface that hides Terraform CLI or
  library invocation, provider/plugin management, temporary files, state locks, plan parsing,
  redaction, evidence, and retry semantics. Keep the state machine—observe, plan, review policy,
  authorize, apply, read back, and record—inside the module rather than reimplementing it in every
  adapter.
- Separate non-interactive reconciliation authorization from human acknowledgment. A CLI or human
  operator adapter may display a bounded plan summary and collect an explicit acknowledgment; the
  core module must receive authorization bound to the exact plan digest and target. A controller,
  Temporal worker, gRPC service, or MCP adapter must not simulate an interactive prompt or treat a
  transport request as apply authorization.
- Evaluate a Kubernetes controller and CRD as the preferred hypothesis. Cover CRD `spec`/`status`
  separation, `observedGeneration`, conditions, reconciliation ownership, finalizers, deletion and
  App Platform detachment guards, leader election, rate-limited retries, RBAC, admission policy,
  controller upgrades, and recovery when Terraform succeeds but status persistence fails. CRD
  fields and status must not contain credentials, secret payloads, raw plans, or sensitive provider
  output.
- Compare the controller with at least a Temporal worker and a bounded CLI/library host. Include
  operational dependencies, cost, availability, durable execution, concurrency, auditability,
  bootstrap circularity, disaster recovery, and the consequences of running the reconciler inside
  infrastructure it may need to repair. Treat gRPC, MCP, and human scripts primarily as possible
  adapters, not independent sources of infrastructure behavior.
- Determine whether the Go module belongs in this repository, a Finance-owned standalone
  repository, or another versioned package. Define compatibility and release rules for Terraform,
  providers, state schemas, Finance contracts, Platform Integration Bundles, consumers, and stored
  operation records.
- Evaluate Terraform integration choices without granting arbitrary command execution. The module
  must accept allow-listed, typed Finance intents rather than arbitrary repository paths, state
  addresses, Terraform arguments, environment variables, or uploaded configuration. Provider
  credentials must be short-lived and injected at execution time without entering requests,
  plans, status, events, logs, or evidence.
- Preserve the Finance/App Platform ownership seam. The module may reconcile only Finance-owned
  resources selected by accepted Finance requirements and contracts. Platform Integration Bundle
  values remain validated external inputs; the module must not read or mutate Platform State,
  registration, shared edge, DNS, OAuth, Shared VPC ownership, or Platform Member admission.
- Define concurrency and safety invariants for one target: exclusive state lease, idempotent
  request identity, immutable plan digest, stale-plan rejection, cancellation behavior, bounded
  timeouts, crash recovery, no concurrent apply/destroy, exact post-apply readback, and fail-closed
  handling of partial or ambiguous outcomes.
- Produce a threat model for every proposed adapter. In particular, an MCP or gRPC surface must
  not turn model output or a network caller into privileged Terraform intent; destructive changes
  require the accepted detachment, deletion, and acknowledgment policies regardless of adapter.
- Prototype at least two materially different adapters against the same module interface—one
  deterministic human-operated CLI and one reconciliation host such as a Kubernetes controller or
  Temporal worker—before claiming the seam is reusable. Use fake Terraform/provider adapters for
  deterministic failure, retry, locking, cancellation, and readback tests; do not require cloud
  credentials or a live apply for the feasibility result.

### Expected review artifacts

- A Finance-owned research report comparing controller/CRD, Temporal, long-running gRPC, CLI, MCP,
  and operator-script consumption against explicit decision criteria.
- Two alternative module-interface designs, with the selected seam justified by depth, leverage,
  locality, testability, and deletion-test analysis.
- A proposed desired-state and operation state machine, including authorization and irreversible
  transitions.
- A CRD sketch and controller reconciliation sequence if Kubernetes remains preferred, plus the
  minimum cluster, identity, RBAC, persistence, observability, upgrade, and recovery footprint.
- A prototype and deterministic qualification report for at least two adapters, with no cloud
  mutation required.
- A recommendation to adopt, defer, or reject the controller and independent Go module, including
  migration impact on existing Make, shell, Terraform, evidence, and operator interfaces.

### Promotion and acceptance gates

Before scheduling implementation:

1. adopt a Finance requirement that defines continuous infrastructure-management behavior and its
   non-goals;
2. accept an ADR selecting the module seam, package/repository ownership, execution engine, durable
   operation model, and primary reconciliation host;
3. assign a milestone after the active App Platform migration dependencies and define evaluation,
   rollback, migration, and compatibility gates;
4. prove through the two-adapter prototype that infrastructure policy is implemented once inside
   the module and that adapters cannot bypass authorization, target ownership, or readback;
5. establish the trust, credential, state-lock, secret-redaction, audit, and supply-chain model for
   the selected host;
6. demonstrate safe restart, duplicate delivery, stale generation, concurrent request, partial
   apply, provider timeout, status-write failure, and deletion/finalizer behavior; and
7. retain the current reviewed operator paths until the replacement has qualified parity evidence
   and an explicit rollback path.

## BL-003 — Owner-bound GitHub image operator authorization

Status: **Security-policy review candidate — not scheduled**

Trigger: before Finance describes its image creation or publication Make tasks as executable only
by the repository owner, or before another milestone relies on repository-owner identity as an
authorization gate.

### Context

The current `source-images-create` and `app-platform-source-images-create` tasks require a working
GitHub CLI login and confirm that the configured repository is accessible. GitHub separately
enforces repository permissions when a new workflow is dispatched. Finance does not currently
compare the authenticated GitHub user with the repository owner, so an authorized collaborator
may be able to dispatch the workflow, while an authenticated reader may reuse and validate an
existing exact successful run.

`app-platform-images-publish` also requires GitHub CLI authentication, resolves the active login,
and supplies its token to Docker through standard input for GHCR access. It does not prove that
the login belongs to the repository owner. Finance Artifact Registry publication is independently
authorized by the active `gcloud` identity and Finance-project permissions after
`platform-connect-check`; GitHub identity is not the GCP mutation authority. Candidate preflight
currently proves GitHub authentication and exact repository state, not owner identity. App
Platform owner bootstrap and Finance owner Principal identity are unrelated to GitHub repository
ownership and must not be treated as substitutes.

The committed image policy currently pins repository ID `1435001816`, repository owner ID
`2118128`, and full name `hankgalt/ai_finance_assitant`. Numeric IDs are the durable identity
selectors; GitHub login names are display/routing values that may change.

This item records a policy question only. It does not make owner-only execution an M12 requirement
or authorize a new identity restriction.

### Review scope

- Decide whether these operator tasks should require the exact repository owner, an explicit
  allow-list of Finance delivery operators, repository write permission, a protected GitHub
  environment, or another reviewed authorization policy. Document why the selected policy is
  appropriate for both human operation and future automation.
- If exact-owner authorization is selected, create one shared fail-closed verifier used by
  Candidate preflight, `source-images-create`, `app-platform-source-images-create`, and
  `app-platform-images-publish`. Avoid separate identity logic in each command.
- Verify through bounded GitHub API readback that the authenticated numeric user ID equals the
  accepted operator ID, the repository numeric ID equals `1435001816`, the repository owner ID
  equals `2118128`, and the canonical full name is `hankgalt/ai_finance_assitant`. Treat numeric
  IDs as authoritative and handle a renamed owner or repository through an explicit policy update.
- Keep GitHub and GCP authorization independent. GitHub verification may authorize source-workflow
  operation and GHCR access; it must not replace active `gcloud` account, exact project, billing,
  service, service-agent, IAM, Artifact Registry, or provider readback checks.
- Decide whether read-only reuse of an already successful exact workflow should also require the
  owner or whether the stronger restriction applies only to dispatch and Artifact Registry
  mutation. Do not accidentally turn read-only validation into mutation authority.
- Preserve explicit approval prompts after identity verification and immediately before a new
  workflow dispatch, first Artifact Registry publication, or publication revalidation. Identity
  verification alone is not operator acknowledgment.
- Keep GitHub tokens, GCP credentials, registry credentials, assertions, raw API responses, and
  unnecessary personal data out of arguments, logs, records, and evidence. Retain only bounded
  non-secret identity facts if an accepted evidence gate requires them.
- Define automation behavior before adopting owner-only checks. A future GitHub App, bot, workload
  identity, controller, or release service must use an explicitly accepted machine-operator policy
  rather than impersonating the human repository owner or weakening the human path.
- Add deterministic tests for the exact owner, a write-authorized collaborator, an authenticated
  reader, wrong repository or owner IDs, renamed login with stable numeric ID, unavailable or
  malformed API readback, existing-run reuse, dispatch, and Artifact Registry publication.

### Promotion and acceptance gates

Before scheduling implementation:

1. adopt a Finance-owned security requirement defining the authorized operator population and the
   operations to which it applies;
2. accept an ADR for human and machine operator identity, immutable selectors, provider-boundary
   separation, failure behavior, audit evidence, and recovery when the designated owner is
   unavailable;
3. assign the change to a milestone and evaluation case without retroactively claiming that prior
   M12 operation was owner-bound;
4. prove that GitHub owner verification cannot bypass or replace GCP authorization and that GCP
   authorization cannot dispatch a GitHub workflow;
5. prove fail-closed behavior for collaborators and ambiguous identity readback while preserving
   the selected read-only reuse policy; and
6. qualify operator recovery, repository/owner rename handling, and any machine-operator path
   before making owner-only verification a release dependency.

## BL-004 — Principal-aware market-data Feature Entitlement

Status: **Deferred product capability — not scheduled**

Trigger: before Finance admits an ordinary user to market-data-backed features, exposes different
market-data feature sets to different Principals, or claims market feature-level authorization.

### Context

M12 through M14 deliberately use restricted App Platform membership plus the retained active
Finance owner Principal as the application-access boundary. The current product does not implement
the per-Principal market-data Feature Entitlement and does not hide or expose market-data-backed
features according to who is logged in. Once the Live Provider Capability is active and the `live`
Deployment Environment Profile is selected, the admitted owner receives the complete implemented
feature set. Unknown, disabled, and non-owner identities are denied at the application boundary.

The market-data Feature Entitlement therefore is not an M12, M13, or M14 implementation,
evaluation, staging, production, or cleanup requirement. It does not govern model or news-provider
access. Provider configuration and provider-account rights determine environment capability and
lawful provider use; they are not a substitute for future Principal-level market authorization.

### Recommended scope

- Define a typed, persistent market-data Feature Entitlement model independently from Platform
  Membership, Finance role, provider-account right, and Deployment Environment Profile.
- Enforce the resulting authorization at every market-data-backed backend REST, SSE, agent, tool,
  provider, cache, history, and administrative boundary. Default deny market access when
  entitlement state is absent, malformed, stale, or unreadable. Do not apply this permission to
  model or news-provider features.
- Derive market-feature visibility and disabled states from a bounded Finance-authorized frontend
  projection while keeping backend authorization authoritative.
- Define entitlement grant, revocation, expiry, audit, lifecycle, and administrative workflows;
  none may be inferred from login, email, Platform Membership, or owner bootstrap.
- Resolve market-provider budget, account-right, data-retention, cache-isolation, and
  outbound-data-policy interactions without falling back from live providers to synthetic data.
- Add a multi-Principal matrix covering different market grants, revocation during a session,
  disabled Principals, guessed resource identifiers, market streams, caches, history, and
  UI/backend agreement. Prove that model and news-provider behavior is unchanged by the market
  permission.
- Preserve the owner-only M12–M14 deployment as historical evidence rather than retroactively
  describing it as entitlement-aware.

### Promotion and acceptance gates

Before scheduling implementation:

1. adopt a product requirement defining market-data feature identities, Principal populations,
   and the exact access matrix;
2. accept an ADR for entitlement ownership, persistence, administration, enforcement boundaries,
   frontend projection, and failure behavior;
3. assign a milestone after M14 or explicitly revise the dependency plan without rewriting M12–M14
   evidence;
4. extend the threat model for confused-deputy, stale projection, cache, stream, and provider-call
   bypasses;
5. qualify market-backend denial and frontend agreement with at least two Principals holding
   materially different grants, plus non-regression for model and news-provider access; and
6. separately approve broader App Platform membership and Finance Principal administration before
   any ordinary-user release claim.

