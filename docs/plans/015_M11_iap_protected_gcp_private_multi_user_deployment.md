# M11 — IAP-protected GCP private multi-user deployment

Sequence: `015`

[Implementation plan index](../04_implementation_plan.md) · Previous:
[M10](014_M10_provider_independent_bank_and_credit_card_cash_flow_import.md) · Next:
[M12](016_M12_app_platform_staging_adoption.md)

Status: **Qualified historical deployment — superseded by ADR-031 only as the active external
deployment direction**

**2026-11-29 disposition:** The owner reports that the qualified M11 cloud resources and
`apps.comfforts.com` DNS record have been destroyed. This plan preserves exact delivery evidence;
its dated references to a “current” runtime describe the state observed when those records were
written, not present infrastructure. M14 owns the read-only residual audit and any separately
authorized cleanup. M12 starts greenfield and does not depend on M11 resources or data.

M11 is an independent post-release private-demo deployment track. It may proceed before, after, or
in parallel with M10 and must not imply that cash-flow import is implemented. Its first slice is
documentation-only: proposed ADR-030, the requirements/design/evaluation updates, deployment threat
boundaries, open owner decisions, and rollback gates. Later slices may begin only after their
dependencies and ADR-030 validation questions are resolved.

**Corrected MVP boundary:** The immediate goal is a working owner-only application at
`https://apps.comfforts.com/finance_assistant` with the capabilities of the qualified local app,
not a production-ready or generally available service. The mandatory MVP gates are verified IAP
identity, per-Principal isolation, protected managed state and secrets, schema migration, active
Finance/Tax collections, the exact base path, no direct Cloud Run access, and deployed
browser/API/SSE/History/Inspector smoke. The demo runtime uses an empty `db-g1-small` Cloud SQL
store and is created/destroyed on demand; teardown explicitly discards demo application data.
Backup/PITR, HA, disaster recovery, load/soak, formal SLO/alert rehearsal, and full
application/infrastructure/collection rollback qualification are deferred post-MVP hardening and
must not block this private-demo cutover or be represented as operational.

**Deliverables**

- A versioned `/finance_assistant` base-path contract covering React routes and assets, REST,
  replayable SSE, redirects, health/readiness, generated URLs, and reverse-proxy behavior while
  preserving an explicit loopback local-development mode.
- IAP-only browser authentication for the deployed Finance Assistant. FastAPI validates the signed
  IAP assertion and maps its issuer/subject to an immutable Application Principal with owner or
  approved-viewer role; email is not a resource-ownership key.
- Per-Principal authorization and durable ownership for Assistant Sessions/checkpoints, Portfolios,
  enrichments/Snapshots, Market context, Goals, History, Runs/RunEvents, streams, idempotency, cache
  namespaces, deletion, and Inspector access. Shared knowledge remains read-only, and any shared
  provider observation or cache entry requires an approved non-user-specific policy.
- Stateless deployable frontend/backend images plus selected managed application/checkpoint storage,
  deployed Qdrant, secret management, encryption, migrations, retention jobs, readiness, and basic
  cost controls. The deployed response cache remains disabled. The on-demand lifecycle creates an
  empty `db-g1-small` store and destroys demo runtime state only after explicit data-loss review.
  The staging VPC, allocated private-service range, and Service Networking connection persist as
  the no-hourly-charge networking foundation reused by later demo runtimes.
- Capability-owned Terraform for the GCP foundation, workload identity, Artifact Registry,
  workloads, networking, load balancer, IAP, managed data services, Secret Manager, monitoring,
  budgets, HTTPS, and no-direct-workload-bypass controls. Registrar/DNS actions that cannot be owned
  by Terraform remain explicit, reviewable operator steps.
- Capability- and release-owned GitHub Actions for deterministic CI, dependency/secret/container/IaC
  scanning, image publication, Terraform validation/plan, approval-gated apply/deploy, migration,
  smoke verification, and rollback. GCP authentication uses Workload Identity Federation and stores
  no long-lived service-account key in GitHub.
- A deployed knowledge-release workflow that transfers immutable collection artifacts to the
  selected Qdrant service, verifies manifests/schema/models/qrels, activates aliases only after the
  fixed gates pass, and proves rollback. Application startup continues to perform readiness checks
  only and never fetches sources or generates embeddings.
- An HTTPS deployment at `https://apps.comfforts.com/finance_assistant` behind a Google Cloud load
  balancer and IAP custom External OAuth client, with the owner and explicitly approved Workspace or
  Gmail viewers allow-listed. Plain HTTP redirects to HTTPS; anonymous access and direct workload
  URLs are denied.
- An MVP deployment threat review and release-qualification package covering identity,
  cross-Principal isolation, provider entitlements, file handling, privacy/redaction,
  retention/deletion while deployed, clean migration, on-demand destroy/recreate, DNS/TLS/IAP,
  direct-origin denial, and end-to-end feature-parity smoke. Recovery, availability, capacity,
  alerting/incident rehearsal, and rollback-depth qualification remain separately tracked
  post-MVP hardening.

**Dependencies:** Completed M9.1 capability-layout maintenance plus accepted ADR-019 and ADR-029.
The documentation slice creates proposed ADR-030. Application access/isolation requires approval of
the IAP Principal and tenancy model. Managed-state, infrastructure, data-migration, and deployment
slices require the corresponding owner decisions and successful prototypes named in ADR-030. M11
has no dependency on M10, and M10 has no dependency on M11 unless a later decision explicitly adopts
M11 managed persistence for the cash-flow capability.

**Ordered slices and stop gates**

1. Record proposed ADR-030, requirements, design, evaluation, capability ownership, open decisions,
   and promotion/rollback gates. No runtime or cloud control is claimed by this slice.
2. Implement `/finance_assistant`, verified IAP identity, Application Principal mapping, and complete
   per-Principal application authorization. Stop until the two-Principal negative matrix passes.
3. Replace local-only runtime assumptions with selected managed-state, secret, migration, retention,
   readiness, telemetry, and stateless-workload behavior. Stop until migration, restart, retention,
   privacy, and two-Principal tests pass against the real adapter seams. Keep the implemented
   backup/restore procedure as deferred hardening evidence; live recovery is not an MVP stop gate.
4. Establish deterministic GitHub CI, artifact provenance, security scanning, Workload Identity
   Federation, and approval boundaries before permitting automated cloud deployment.
5. Provision and validate staging GCP infrastructure through Terraform, including the on-demand
   `db-g1-small` lifecycle and no-direct-workload-bypass boundary, before the private-demo cutover.
6. Transfer, validate, activate, and roll back the versioned Finance and Tax collections in the
   selected production Qdrant topology.
7. Deploy to staging, then configure HTTPS, external DNS, IAP OAuth branding/allow-list, and
   `apps.comfforts.com/finance_assistant`; promote only the pinned qualified revision.
8. Run the minimum integrated MVP qualification: identity/isolation, privacy, base-path,
   migration/restart/retention, Qdrant readiness, provider gates, direct-origin denial,
   destroy/recreate, accessibility-critical journeys, and deployed feature-parity smoke. Security
   controls and tests are implemented in every earlier slice; this final slice verifies the
   assembled system rather than adding security after deployment. Recovery, load/soak, SLO/alert,
   incident, and full rollback rehearsals remain post-MVP hardening.

Implementation status on 2026-11-12: slices 2 and 4 are implemented. Slice 3's PostgreSQL adapter,
operator configuration, role policy, synthetic migration/recovery/retention harness, recovery
contract, and repeatable operator procedure are implemented and locally qualified. Real-service
Cloud SQL recovery remains pending but is now explicitly deferred from the private-demo MVP. The
slice 5 Terraform state, registry, WIF,
protected GitHub environments, budget, private network, Cloud SQL, service identities, and empty
regional secret containers are provisioned; the last applied foundation plans were drift-free. The
three digest-pinned private Cloud Run operator jobs are provisioned. Migration and synthetic
qualification preparation have executed successfully, and retention/cleanup has removed the
namespaced synthetic source state; recovered-target verification remains pending. Their first
apply failed closed before creating a job because Cloud Run rejected mixed GHCR/GCR container
registries; the obsolete PostgreSQL secret-access bindings were removed as planned. Both image
manifests are now mirrored with unchanged digests into the approved `us-west1` Artifact Registry,
and the corrected Terraform input rejects mixed registries before apply. The corrected plan added
all three jobs without changing or destroying another resource. The recovery wizard then stopped
before any job execution because its post-apply digest inspection used the Terraform API JSON path
instead of the `gcloud` Knative JSON path; the selector is corrected and regression-tested. The
next run installed the reviewed least-privilege grants, then stopped before job execution because
the owner-user delete command supplied a create-only `--type` flag. The exit trap disabled Data API
access, the exact temporary owner user was removed, and both delete paths are corrected and tested.
The following run completed migration and synthetic preparation, then its backup restore was rejected
before instance creation because new-instance configuration overrides were paired with the legacy
numeric backup-run ID. The corrected procedure resolves the unique fully qualified backup name,
uses that name for restore and cleanup, and regression-tests that `--backup-instance` is absent from
the name-based restore. No temporary restore instance was created; the failed run's exact on-demand
backup was deleted after explicit operator confirmation.
The next run again passed migration and synthetic preparation and created a successful on-demand
backup, but stopped before restore because the current named-backup create response exposed no `id`
field. The procedure now treats the fully qualified backup name as authoritative and derives the
legacy numeric run ID, retained only for evidence, from that resource's `backupRun` metadata. No
temporary restore instance was created; this latest exact on-demand backup was deleted after
explicit operator confirmation.
The following run completed the backup restore and started the PITR clone, but the synchronous
`gcloud` client wait expired while the server operation remained `RUNNING`; the wizard exited before
recovered-target validation or cleanup. The corrected procedure launches both long-running recovery
operations asynchronously and polls their authoritative operation resources against the shared
four-hour qualification deadline. It also reapplies and validates temporary-target deletion and
backup protections after restore because live readback showed inherited deletion protection on the
backup target. Recovery validation was deprioritized before completion; after the non-cancellable
PITR operation reached `DONE`, both exact temporary instances and the exact qualification backup
were deleted. Retention and verification executions then removed all namespaced synthetic state
from the protected source. The source instance and durable foundation were not deleted or otherwise
expanded.
The initial staging WIF smoke failed closed on a legacy name-only subject condition; the immutable-ID
subject remediation changed only the two providers in place, destroyed nothing, and is drift-free. The staging retry and
production smoke both passed after required review. The reviewed retry applied database-before-user
ordering and removed the remaining Cloud SQL instance, IAM users, and other billable staging
runtime resources. Only the VPC, allocated private-service range, and Service Networking connection
remain because Google retains deleted Cloud SQL producer networking for up to four days. The
approved exact-residue acceptance subsequently ran against staging and confirmed that the billable
runtime was absent with only the exact networking foundation retained. A later reviewed up run
recreated the empty `db-g1-small` runtime, migrated it, deployed both pinned application services,
and verified internal/load-balancer ingress, disabled default URLs, absent anonymous IAM, and failed
direct-origin requests; the reviewed down run then removed the runtime again. Google normalizes the
configured Cloud Run launch-stage metadata from `BETA` to `GA`, so Terraform now ignores only that
metadata while continuing to manage and verify the security-relevant disabled-URL and ingress
fields. Slice 5's workload/lifecycle boundary is exercised; no internet-facing edge is claimed
operational. A current reviewed create restored the disposable `db-g1-small` runtime and private
services. Slice 6 then uploaded all four contracted snapshots to Qdrant Cloud, passed 17 Finance and
32 Tax qrels through the read-only runtime key, exercised and restored both aliases, proved runtime
mutation denial, verified the credential-free provider boundary, and removed the revoked release
credential. Its qualified evidence is revision-scoped under
`backend/artifacts/knowledge/deployment/`. The focused live runtime-key rotation then qualified a
read-only replacement, changed only the backend's numeric secret version, preserved all private and
provider controls, updated the staging version selector, and removed the revoked old credential.
Real-service recovery is deferred post-MVP hardening.

The repository-controlled private-edge slice defines the global external Application Load
Balancer, Google-managed certificate, HTTP-to-HTTPS redirect, exact frontend/backend base-path
routing with public-to-origin API prefix translation, IAP on both backends, owner-only IAP policy,
IAP-only Cloud Run invocation, and the
generated backend-service audience handoff to the application workloads. Its operator procedure
creates the OAuth secret payload only through Secret Manager, applies the edge before DNS, updates
the workload audience only after the backend service has its immutable generated identifier, and
requires direct-origin, TLS, owner-login, unmatched-path, and drift checks. The reviewed live run
qualified those controls for revision `3327a231fcc197d4a8032de7b8a30523fecc1eda`; its secret-free
evidence is under `backend/artifacts/release/deployment/`. The integrated product journeys have now
passed the final private-demo MVP gate.

The final slice now defines the versioned assembled qualification contract, a read-only operator
preflight, and a headed Playwright journey for the owner IAP identity, managed readiness, Assistant
and SSE replay, Portfolio/Snapshot context, credential-free Market provenance, Goal projection,
History, Inspector, accessibility, and qualification-created Session cleanup. It aggregates the
five prerequisite evidence records without changing infrastructure, IAM, DNS, secrets, or provider
mode. The reviewed live run from clean merged `main` passed for revision
`e66751dc36ed1cd342b0480248ce772c64896834`; EVAL-20's private-demo horizon is qualified and ADR-030
is Accepted for the owner-only `credential_free` MVP. EVAL-19's deterministic two-Principal matrix
remains the isolation evidence because viewer admission was disabled during the live owner run.

**Qualified private-demo MVP result**

1. `make qualify-private-demo` passed from clean merged `main` for revision
   `e66751dc36ed1cd342b0480248ce772c64896834`. Its secret-free record covers the critical deployed
   Assistant, Portfolio, Snapshot, Goal, History, Run/SSE, and Inspector journeys and rechecks the
   prerequisite lifecycle, identity/isolation, and direct-origin evidence. Keep viewer admission,
   live-provider use, authenticated public-member access, and deferred production hardening disabled
   until separately approved.

**Owner-only live-provider activation slice**

The owner has now approved OpenAI `gpt-6.1-sol`, Massive Stocks Basic personal use, and Tavily
Researcher for the owner Principal only. The repository implements an atomic live cutover and
credential-free rollback, Terraform-owned Secret Manager metadata and runtime-only access, numeric
version injection, provider/model readiness, fixed application budgets, provider-account spend
attestation, boundary readback, and secret-free revision evidence. It deliberately adds no new
`AIFA_*` setting name and preserves the existing `openai_live` route/generate/synthesize behavior.
`make live-providers-staging-up` passed from clean merged `main` revision
`9f9c9c88b15139ebb19ed93dd76f8510ea5f9b20`. Its secret-free evidence records the OpenAI `Build`
tier and owner-attested USD 20 limit, exact live configuration, readiness, owner-only IAP,
direct-origin denial, measured OpenAI usage, Massive provenance, and Tavily attribution. The
credential-free posture remains the Terraform default and explicit rollback target. Viewer
admission, viewer live-provider use, Massive Business/redistribution rights, application-level
currency cost calculation, and production hardening remain deferred.

**Owner decisions required before implementation slices**

- Application access/isolation decisions resolved for slice 2: initial owner
  `vtalwar.w@comfforts.com`; owner/viewer/disabled matrix; request-boundary revocation; fixed
  loopback-development owner fixture; empty deployed application store; separate RAG transfer; and
  `/finance_assistant` for local as well as deployed navigation. Viewer live-provider access remains
  denied until ADR-024–026 rights permit it.
- Before managed-state and infrastructure work: identify the GCP organization/project and billing
  owner, preferred region and cost ceiling, selected workload/database/Qdrant/Redis services,
  retention and backup objectives, GitHub environment approvers, and staging/production separation.
  Corrected for the private-demo MVP: same-project staging in `comfforts-369117`; on-demand,
  single-zone Cloud SQL PostgreSQL 17 Enterprise `db-g1-small` with 10 GiB SSD and an empty store on
  every creation; explicit data loss on destroy; no MVP backup/PITR/RPO/RTO claim; deployed response
  cache disabled; the documented `us-central1` Qdrant Free exception; standard Secret Manager with
  user-managed replication restricted to `us-west1`, native numeric-version Cloud Run injection,
  and Google-managed encryption; credential-free deployed providers as the safe default; USD 100
  soft monthly GCP budget; and
  sole public-repository approver `hankgalt` without independent review. The existing provisioned
  `db-f1-micro` plus backup/PITR settings are historical staging state to replace through Terraform,
  not the target or an MVP acceptance gate.
- Before cutover: provide registrar/DNS authority, the final approved-viewer list, OAuth branding and
  public privacy/support URLs, provider modes/entitlements per role, and the maintenance/incident
  contact. Credentials and secret values are supplied only through their approved secret systems,
  never through planning documents or repository files.

**Acceptance:** The internet-facing edge admits only allow-listed Google identities, FastAPI rejects invalid
or bypassed IAP assertions, and two approved viewers cannot read, mutate, stream, resume, inspect,
archive, delete, or infer each other's resources across any product experience. The deployed path
and all generated assets/interfaces work under `/finance_assistant`; direct workload access is
denied. An empty `db-g1-small` store migrates cleanly, authoritative state survives application
restart while the runtime exists, retention/deletion works, and active Finance/Tax collections pass
readiness and fixed retrieval gates. Provider data is selected and displayed only within recorded
rights. The owner can complete the critical Assistant, Portfolio, Snapshot, Goal, History, Run,
SSE, and Inspector journeys at the protected URL, then explicitly destroy and cleanly recreate the
demo runtime. CI/CD uses a pinned reviewed revision and short-lived identity. No control is called
operational until its deployed evidence passes. Backup/PITR, HA, disaster recovery, capacity/soak,
formal SLO/alert rehearsal, and full rollback qualification are not MVP acceptance requirements and
remain visible limitations.

**Tests:** Base-path/static-asset/API/SSE/browser navigation; signed-IAP assertion signature,
issuer/audience/expiry and unsigned-header rejection; owner/viewer/disabled/unknown identities;
cross-Principal matrix tests for every resource and lifecycle operation; guessed identifiers,
idempotency, concurrent Sessions, stream reconnect, Inspector, cache and administrative boundaries;
migration/restart/retention/deletion; clean create/destroy/recreate with explicit data-loss review;
Qdrant transfer, readiness, and active-collection retrieval; provider/telemetry outage and privacy behavior; Terraform
format/validate/plan/policy and URL-map tests; direct-origin bypass, TLS, headers, CSRF/XSS/SSRF,
malicious imports and prompt injection; container/dependency/secret/IaC scans; staging smoke,
supported-browser accessibility, and critical deployed feature-parity journeys. Backup/restore,
PITR, disaster rehearsal, load/soak, formal cost/SLO/alert, and full deploy/rollback tests remain in
the post-MVP hardening backlog.

**Evidence:** Proposed/accepted ADR-030 history; identity and authorization matrix; data inventory and
threat model; migration and rollback transcripts; Terraform plans and drift checks; CI/CD
attestations and image digests; collection manifests/evaluations/activation records; provider-rights
matrix; correlated privacy-filtered telemetry; DNS/TLS/IAP and no-bypass verification; clean
staging deployment, destroy/recreate, and feature-parity records; known limitations; and an explicit
private-demo MVP release recommendation. Backup/restore, load/cost/SLO, incident-response, and full
rollback reports are required only before a later production-readiness claim. Current artifacts live under
their capability, `backend/artifacts/quality/`, or `backend/artifacts/release/`; milestone delivery
reports link to those single sources of truth.

## Supporting authorities and evidence

- [Managed-state service-selection research](../research/deployment/managed_state_service_selection.md)

## Consolidated delivery records

These sections contain the complete milestone-owned slice records alongside the M11 plan they fulfill.

### M11 delivery report — Application access and isolation

Status: Slice 2 implemented and verified; staging foundation later provisioned; workload/edge deployment pending | 2026-11-10

#### Scope and decisions

This slice implements the application-access portion of PR-017 under ADR-019, ADR-029, and proposed
ADR-030. It advances QR-001, QR-003–QR-007, QR-010–QR-011, and QR-014–QR-015 and records slice-level
EVAL-19 evidence with the applicable EVAL-13 and EVAL-18 regressions. It does not claim EVAL-20 or
complete M11 deployment qualification.

The approved initial owner admission email is `vtalwar.w@comfforts.com`. Owner and viewer
Principals may read and mutate only their own product resources; application administrative
operations require the owner role. A disabled Principal is rejected at the next HTTP request or SSE
reconnect. Edge-IAP revocation blocks at the edge when configured; neither revocation path cancels an
in-flight request, transfers ownership, nor deletes retained data.

The cloud application store starts empty. Existing local application data does not migrate to the
deployed owner, and current RAG collections remain a separate knowledge-release concern. Local
development uses the fixed loopback-only owner fixture documented by the deployment contract, and
local and deployed navigation both use `/finance_assistant`.

#### Delivered implementation

- Signed Google IAP JWT validation for the configured issuer, audience, ES256 signature, expiry,
  issued-at time, subject, and email; anonymous, unsigned, invalid, unknown, and disabled identities
  fail closed.
- Immutable Application Principal IDs derived from verified issuer and subject. Email remains
  mutable admission/display metadata and is never a resource-ownership key.
- Persisted owner/viewer/disabled Principal policy and request-boundary authorization middleware.
  The liveness probe is the sole identity-middleware exception for later load-balancer health checks.
- Principal ownership and authorization across Sessions, checkpoints, Runs, RunEvents, SSE,
  Portfolios, Snapshots, Goals, History, Inspector, authorized agent context, idempotency, archive,
  deletion, and response-cache namespaces.
- SQLite application schema version 4. Existing local schema 1–3 rows and checkpoint threads migrate
  only to the explicit loopback-development Principal; this is not a cloud data migration. Runtime
  configuration rejects stale schema-version pins before identity services initialize.
- Owner-only application administration under IAP. Viewer live-provider operations remain denied
  until ADR-024–ADR-026 rights explicitly approve them; credential-free product use remains allowed.
- `/finance_assistant` Vite build, browser navigation, API/SSE URL, telemetry, contract, and test
  behavior. The frontend selects its stored active Session in a Principal-specific namespace.
- Versioned deployment access contract and updated public HTTP, frontend, and Inspector contracts.
  No OAuth library, credential, secret, infrastructure, DNS, or GCP resource was added.

#### Verification record

| Command/check | Actual result |
|---|---|
| `backend/.venv/bin/ruff format --check src tests` | 150 files already formatted |
| `backend/.venv/bin/ruff check src tests` | passed |
| `backend/.venv/bin/mypy` | passed for 150 source/test files |
| `backend/.venv/bin/python -m pytest -q` | 353 passed, 1 skipped, 4 deselected in 6.07 s |
| Focused configuration/identity/persistence/cache/contract suite | 50 passed in 2.01 s |
| `backend/.venv/bin/python -m pytest -q tests/test_release_bundle.py` | 6 passed |
| `UV_CACHE_DIR=/tmp/aifa-uv-cache uv lock --check --offline` | 131 packages resolved; lock current |
| `frontend/pnpm format:check` | passed |
| `frontend/pnpm lint` | passed with zero warnings |
| `frontend/pnpm typecheck` | passed |
| `frontend/pnpm test` | 14 files and 72 tests passed |
| `frontend/pnpm build` | production build passed |
| `frontend/pnpm test:e2e` | 10 Playwright tests passed in 31.2 s |
| `git diff --check` | passed |

The first Playwright attempt could not bind `127.0.0.1:4173` because the managed sandbox denied the
loopback listener. The same suite passed after granting the test process permission to bind that
loopback-only port. The backend skip and four deselections are the existing opt-in integration and
credential-gated live-provider/model tests, not application-access failures.
The first offline lock check could not initialize uv's user cache because the managed sandbox denied
that directory; the identical check passed with the existing writable temporary uv cache.

#### Acceptance evidence

- Cryptographic negative tests cover missing assertions, wrong keys, invalid issuers, audiences,
  expiry, unknown emails, and disabled Principals. Changing an admitted identity's email while
  retaining issuer/subject preserves its Principal ID and ownership.
- The two-Principal matrix proves that owner and viewer can use identical resource and idempotency
  identifiers without collision and cannot enumerate, read, mutate, stream, continue, inspect,
  archive, or delete one another's product resources.
- Persistence and checkpoint tests prove Principal-scoped migration, restart, event, context,
  cache, and thread behavior. Cross-Principal lookups return non-disclosing not-found responses.
- Configuration tests reject loopback identity in production or on a non-loopback host and reject
  incomplete IAP configuration. Browser tests exercise the common base path and Principal-specific
  active-Session storage.
- Public machine contracts record the external base path, signed identity claim, role/revocation
  matrix, local fixture, empty-store decision, and identity endpoint.

#### Security and privacy impact

Application ownership is now bound to a stable cryptographically verified external identity rather
than an email address, browser state, or opaque resource identifier. Authorization is repeated at
each request boundary and at repository lookups, including SSE reconnect and Inspector access.
Logs, events, prompts, and resource records do not use email as an ownership key. Shared knowledge
and existing provider policies are unchanged; viewer live-provider access is conservatively denied.
The fixed development identity is visibly synthetic, cannot be enabled in production, and requires a
loopback host.

#### Limitations and unresolved work

- Proposed ADR-030 remains Proposed. No Google Cloud resource, IAP edge policy, load balancer,
  direct-origin denial, managed state, production Qdrant transfer, Redis topology, Secret Manager
  integration, Terraform, CI/CD, DNS, certificate, backup/restore, or rollback control is operational.
- Application disablement is persisted and enforced by the access layer, but an owner-facing role or
  revocation-management interface is not part of this slice. Operational admission/revocation
  tooling belongs with the selected managed-state and deployment design.
- Removing a viewer from static admission configuration does not mutate an already persisted
  Principal. Revocation uses the edge IAP grant and/or persisted `disabled` status.
- In-flight work is not force-cancelled. Revocation takes effect on the next request boundary or SSE
  reconnect, as approved.
- The liveness probe intentionally contains no product data and bypasses application identity so a
  future load balancer can health-check the workload. M11 infrastructure must still prove that no
  direct workload origin is internet-accessible.
- Viewer market/news live-provider rights remain unresolved under ADR-024–ADR-026. This slice does
  not broaden source, retention, or display rights.
- EVAL-20 and the remaining EVAL-19 edge/bypass and deployed penetration checks await the later M11
  managed-state, infrastructure, staging, and release-qualification slices.

#### Artifacts

- [ADR-030](../adr/0030-iap-protected-gcp-deployment.md)
- [`contracts/deployment/application-access.v1.json`](../../contracts/deployment/application-access.v1.json)
- `backend/src/ai_finance_assistant/identity/`
- `backend/tests/test_identity_access.py`
- `backend/tests/test_deployment_access_contract.py`
- `frontend/src/lib/urls.ts`

### M11 delivery report — Managed-state adapter and operating contract

Status: PostgreSQL adapter, migration, retention, and disposable-runtime lifecycle qualified; the
current `db-g1-small` private-demo runtime is active and Cloud SQL recovery remains deferred |
2026-11-12

#### Scope and decisions

This slice advances the managed-state portion of PR-017 under ADR-019, ADR-029, and proposed
ADR-030. It implements QR-005–QR-007, QR-010–QR-011, and QR-014–QR-015 adapter behavior and adds
EVAL-18/EVAL-20 test seams. The real PostgreSQL adapter, least-privilege role boundary, synthetic
recovery-marker harness, and repeatable recovery procedure now pass local qualification. It does not
claim that the complete M11 slice 3, EVAL-20, Cloud SQL backup/PITR, or the private multi-user
deployment is qualified or operational.

The owner-approved topology is recorded in
[`contracts/deployment/managed-state.v1.json`](../../contracts/deployment/managed-state.v1.json).
The contract records the historical single-zone Cloud SQL PostgreSQL 17 Enterprise `db-f1-micro`
foundation and the corrected/current MVP target: on-demand `db-g1-small`, an empty store on every
creation, explicit data loss
on destroy, and no backup/PITR MVP gate. Deployed response caching remains disabled. Same-project
staging, Google-managed encryption, regional Secret Manager, the Qdrant Free `us-central1`
topology, and the sole GitHub approver remain explicit private-demo limitations.

#### Delivered implementation

- Backend-neutral application database ports and capability-named repositories preserve the
  existing Principal/Session authorization behavior for SQLite and PostgreSQL.
- A bounded Psycopg connection-pool adapter applies the final schema only to an empty PostgreSQL
  deployment, rejects unknown intermediate/newer versions, records persistence telemetry, and
  retains SQLite schema version 4 for loopback development.
- The official LangGraph PostgreSQL saver uses the existing strict serializer allow-list. Its
  schema is initialized by the operator migration command and verified without DDL by production
  startup and readiness.
- Production configuration rejects SQLite, startup DDL, startup retention, a configured response
  cache, a non-HTTPS/missing Qdrant endpoint, and a missing Qdrant runtime key.
- Qdrant clients now accept a runtime API key without exposing it in readiness output or contracts.
- `managed-state-migrate`, `managed-state-status`, and `managed-state-retention` Make targets expose
  explicit operator jobs. Retention runs outside the production web process and deletes expired
  checkpoint threads after application-owned Session cascades.
- The operator CLI now has a persistence-only configuration surface, so migrations, retention, and
  recovery checks do not require Qdrant, IAP, model, or provider configuration. DSNs remain redacted.
- A reviewable PostgreSQL role contract separates owner bootstrap, migration-owned default grants,
  runtime DML, and retention SELECT/DELETE. The owner path never receives or creates a password and
  is designed for immediate removal after the base grants are installed. The Data API used for the
  reviewed SQL is likewise temporary and is disabled on success or interruption.
- The first live privilege-bootstrap run installed the reviewed grants, then failed closed before
  any operator-job execution because `gcloud sql users delete` rejected a create-only `--type`
  option. The exit trap disabled Data API access; the exact temporary owner user was removed, and
  both normal and interrupted cleanup paths now omit the unsupported flag under regression coverage.
- The synthetic qualification command concurrently writes two isolated Principals, same-ID
  principal-owned resources, Runs/RunEvents, and checkpoints; proves restart durability and cross-
  Principal denial; and leaves a namespaced expired retention probe. Separate recovery and
  retention phases verify recovered markers and remove every synthetic source record.
- Digest-pinned private Cloud Run job definitions provide migration, qualification, and retention
  execution through Direct VPC egress and a Cloud SQL Auth Proxy sidecar using automatic IAM
  authentication. Cloud Run requires the multi-container images to use one registry boundary, so
  both reviewed manifests are mirrored without digest changes into the approved `us-west1` Artifact
  Registry. Migration, synthetic preparation, retention, and cleanup executions have passed. Live
  recovered-target verification remains incomplete and is deferred from the private-demo MVP.
- A credential-gated PostgreSQL qualification test creates a randomly named schema, exercises
  Principal-owned application state and checkpoint-schema restart behavior, and drops only that
  generated schema. Ordinary CI skips it without `AIFA_TEST_POSTGRES_DSN`.
- The PostgreSQL suite now drives two signed IAP Principals through Sessions, Portfolios,
  Snapshots, Goal contexts, Runs, RunEvents, History, Inspector traces, SSE, and idempotency before
  and after application reconstruction. Guessed cross-Principal resource paths remain unavailable.
- Startup turns only deadline-expired `running` Runs into immutable `failed` resources with a safe
  `RUN_INTERRUPTED` result. Fresh Runs are preserved for rollout overlap, and late completion cannot
  replace the recovery terminal state.
- The independently invoked retention operation uses one observed timestamp, removes expired
  Session cascades and checkpoint threads, and is idempotent. A separate runtime role proved that
  verify-only startup and ordinary requests require DML but not DDL permission.
- The environment example documents configuration names only. Database DSNs, Qdrant keys, and
  other secret payloads remain absent from Git, Terraform inputs, contracts, and test fixtures.

#### Verification record

| Command/check | Actual result |
| --- | --- |
| `backend/.venv/bin/ruff format src tests` | 155 files unchanged after formatting |
| `backend/.venv/bin/ruff check src tests` | passed |
| `backend/.venv/bin/mypy` | passed for 155 source/test files |
| Focused persistence/managed-state/configuration/identity suite | 27 passed in 1.41 s |
| `AIFA_TEST_POSTGRES_DSN=... pytest -q -m postgres tests/test_managed_persistence.py` against disposable PostgreSQL 17.11 | 5 passed, 2 deselected in 1.97 s |
| Updated `AIFA_TEST_POSTGRES_DSN=... pytest -q tests/test_managed_persistence.py` against disposable PostgreSQL 17 | 11 passed in 2.09 s |
| `pytest -q tests/test_staging_infrastructure.py` | 12 passed in 0.03 s |
| `terraform -chdir=infrastructure/terraform/environments/staging validate` | configuration valid with Google provider 8.9.0 |
| `bash -n infrastructure/terraform/scripts/qualify-cloud-sql-recovery.sh` | passed; `shellcheck` unavailable locally |
| `backend/.venv/bin/python -m pytest -q` | 392 passed, 8 skipped, 4 deselected in 6.16 s |
| `UV_CACHE_DIR=/tmp/aifa-uv-cache uv lock --check --offline` | 136 packages resolved; lock current |
| `docker compose config --quiet` | passed |
| `git diff --check` | passed |

The default credential-free suite skips the seven opt-in PostgreSQL tests, but the same tests passed
separately against the disposable loopback PostgreSQL 17 Compose fixture. That fixture used a
temporary filesystem, loopback-only trust authentication, and was stopped after qualification. It
is not a deployment credential or topology. The other skip and four deselections are
the existing opt-in integration and credential-gated live-provider/model tests. Dependency resolution added
`langgraph-checkpoint-postgres==3.2.0`, Psycopg 3, and its pool/binary packages to the lockfile. The
capability evidence is recorded in
`backend/artifacts/persistence/managed-postgresql-qualification.v1.json`.

#### Security and privacy impact

Production startup can no longer silently create or mutate database schemas. Runtime and checkpoint
connections are bounded, strict checkpoint deserialization remains enforced, and retention is an
explicit independently scheduled operation. The PostgreSQL schema retains Principal ownership and
foreign-key cascades across Sessions, Runs, RunEvents, Portfolios, Snapshots, contexts, and
idempotency. Provider observations remain separately purgeable and live retention remains denied
without provider-specific rights. Readiness and operator output disclose no connection string or
API key.

#### Remaining MVP gates and deferred hardening

- The later staging-foundation slice has provisioned Terraform state, IAM, private Cloud SQL, and
  empty Secret Manager containers. The private migration and synthetic-prepare jobs have now run
  successfully through the Cloud SQL IAM/private-network path. This report still claims no
  successful recovered-target verification, backup restore, or PITR rehearsal. Retention and
  namespaced synthetic-state cleanup have passed through the private Cloud SQL path.
- The locally passing complete two-Principal REST/SSE/History/Inspector matrix remains required at
  the assembled staging workload gate. The reviewed teardown removed the earlier Cloud SQL and
  billable managed-state resources while retaining the approved networking foundation. Clean
  `db-g1-small` recreation and the migration/runtime role boundary subsequently passed; the current
  instance is `RUNNABLE` for the remaining MVP gates.
- Completing the synthetic recovery procedure, seven-backup/three-day-PITR restore, deletion
  reconciliation, timed RPO/RTO, capacity/overlap qualification, and schema/image rollback is
  deferred post-MVP hardening. The targets in the recovery contract are not operational claims.
- The application and checkpoint saver use separate transactions. No whole-Run atomic-commit claim
  is made; deadline-expired interrupted Runs are now reconciled, but more granular crash-point tests
  remain part of Cloud SQL staging recovery.
- Qdrant authenticated readiness, collection transfer, activation, rollback/restoration, runtime
  write denial, and release-key cleanup subsequently passed as a separate shared-knowledge slice.

#### Artifact paths

- `backend/src/ai_finance_assistant/persistence/`
- `backend/tests/test_managed_persistence.py`
- `backend/tests/test_managed_state_contract.py`
- `backend/artifacts/persistence/managed-postgresql-qualification.v1.json`
- `backend/artifacts/release/deployment/demo-runtime-lifecycle.v1.json`
- `contracts/deployment/managed-state.v1.json`
- `contracts/deployment/recovery-policy.v1.json`
- `infrastructure/terraform/modules/managed_state_jobs/`
- `infrastructure/terraform/scripts/qualify-cloud-sql-recovery.sh`
- `docs/research/deployment/managed_state_service_selection.md`

### M11 delivery report — Delivery pipeline and short-lived identity boundary

Status: Slice 4 repository controls, GitHub scans, protected environments, and keyless GCP identity
qualified | 2026-11-10

#### Scope and decisions

This report implements the repository-controlled portion of M11 slice 4 for PR-017 under ADR-019,
ADR-029, and proposed ADR-030. It advances QR-003, QR-005–QR-007, QR-010–QR-011, and
QR-014–QR-015 and adds EVAL-20 evidence. The controls were subsequently exercised on GitHub and the
slice 5 foundation activated WIF and protected environments. The separate
The consolidated staging-infrastructure delivery record in this plan is authoritative for
cloud mutations, Terraform drift, and the remaining workload/no-bypass stop gates. DNS remains
unchanged and no application workload is deployed.

The owner-approved single-operator boundary remains explicit: the public GitHub Pro repository uses
`hankgalt` as the required staging and production reviewer, permits self-review, and has no
independent backup approver. The machine-readable boundary is
[`contracts/deployment/delivery-policy.v1.json`](../../contracts/deployment/delivery-policy.v1.json).

#### Delivered implementation

- Deterministic backend CI uses the locked Python environment, formatting, lint, typing, the
  credential-free suite, and a digest-pinned PostgreSQL 17.11 service for the managed-state
  qualification. Frontend CI runs the frozen pnpm install, formatting, lint, typing, unit tests, and
  the `/finance_assistant` production build. Both pnpm callers use the immutable
  `pnpm/action-setup` v6.1.0 revision, whose action runtime is Node.js 24.
- Every third-party GitHub Action reference is pinned to a full commit SHA. Dependabot covers
  GitHub Actions, Python/uv, pnpm, and both Dockerfiles; delivery paths are owned by `@hankgalt`.
  Docker patch/digest refreshes remain automated, while Python, Node, and NGINX runtime-line
  upgrades are held for explicit compatibility qualification against the supported Python 3.12,
  Node 24, and NGINX 1.30 lines.
- Scheduled and change-triggered security checks cover dependency review/audits, secret scanning,
  CodeQL, and repository vulnerability/secret/misconfiguration scanning. Image publication also
  blocks on high/critical Trivy findings. Repository and image scans use the immutable Trivy Action
  v0.36.0 revision and explicitly pin the Trivy v0.76.2 security-fix release.
- Backend and frontend images use current, digest-pinned base images and explicit non-root
  identities. The backend uses separate builder/runtime stages, preloads its frozen dense/sparse
  embedding models, runs Hugging Face access offline, and excludes uv and its build cache from the
  runtime image. The frontend uses the maintained official `nginx/nginx-unprivileged` namespace,
  serves only `/finance_assistant`, refuses to turn missed API paths into SPA HTML, and returns 404
  at the root path.
- Main-branch image publication uses immutable Git-SHA tags in GHCR and emits GitHub build
  provenance attestations. Manual workflow dispatch builds and scans but does not publish.
- A manual, protected-environment workflow requests a GitHub OIDC token, exchanges it through GCP
  Workload Identity Federation, and performs only `gcloud projects describe`. It accepts no service
  account key or other credential payload.
- All Compose image references are now digest pinned. `delivery-check` and `container-build` expose
  the capability checks without introducing a milestone-owned implementation path.

#### Verification record

| Command/check | Actual result |
| --- | --- |
| Initial `pytest -q -x backend/tests/test_delivery_workflows.py` | expected red: delivery policy did not exist |
| Initial `backend/.venv/bin/python -m pytest -q backend/tests/test_delivery_workflows.py -k trivy` | expected red: workflows used the Trivy Action v0.33.1 default scanner |
| Initial `backend/.venv/bin/python -m pytest -q backend/tests/test_delivery_workflows.py -k pnpm_setup` | expected red: workflows used the Node.js 20-based pnpm Action v4 |
| Initial `backend/.venv/bin/python -m pytest -q backend/tests/test_delivery_workflows.py -k container_builds` after the GitHub image-scan failure | expected red: stale backend/frontend bases and the single-stage backend runtime did not satisfy the repaired image boundary |
| Initial `backend/.venv/bin/python -m pytest -q backend/tests/test_delivery_workflows.py -k supported_runtime_patch_updates` | expected red: the container policy hard-coded qualified patch versions and digests |
| `backend/.venv/bin/python -m pytest -q backend/tests/test_delivery_workflows.py` | 14 passed |
| `backend/.venv/bin/ruff format --check backend/src backend/tests` | 156 files already formatted |
| `backend/.venv/bin/ruff check backend/src backend/tests` | passed |
| `backend/.venv/bin/mypy` | passed for 156 source/test files |
| `backend/.venv/bin/python -m pytest -q` (from `backend/`) | 387 passed, 6 skipped, 4 deselected in 5.91 s |
| Trivy installer URL check for v0.65.0 / v0.76.2 | HTTP 404 / HTTP 200 |
| PostgreSQL 17.11 managed-state qualification | 5 passed, 2 deselected in 1.75 s |
| `UV_CACHE_DIR=/tmp/aifa-uv-cache uv lock --check --offline` | 136 packages resolved; lock current |
| `frontend/pnpm format:check`, `lint`, `typecheck` | passed |
| `frontend/pnpm test` | 14 files and 72 tests passed |
| `frontend/pnpm build` | passed; generated assets use `/finance_assistant` |
| Backend Docker build and network-disabled encoder smoke | passed as UID/GID `10001:10001`; dense vector 384 dimensions; uv and its build cache absent from runtime |
| Trivy v0.76.2 backend image gate (`vuln,secret,misconfig`; HIGH/CRITICAL; ignore unfixed) | passed; Debian 12.15 and Python packages reported zero findings |
| Frontend Docker build and HTTP smoke | passed as UID/GID `101:101`; base path and health returned 200; root returned 404 |
| Trivy v0.76.2 frontend image gate (`vuln,secret,misconfig`; HIGH/CRITICAL; ignore unfixed) | passed; Alpine 3.24.4 reported zero findings |
| `pip-audit==2.9.0` against locked runtime export | no known vulnerabilities |
| `pnpm audit --prod --audit-level high` | no known vulnerabilities |
| `docker compose config --quiet` | passed |
| `git diff --check` | passed |

The 2026-11-12 advisory refresh subsequently identified GHSA-mmhr-3c5m-f64f in the locked
`soupsieve 3.0.4` transitive dependency. The project Python floor is now 3.11.5, matching the
minimum supported by the patched Soup Sieve line, and the lock selects `soupsieve 4.1` for every
supported runtime. The identical pinned `pip-audit` command then reported no known vulnerabilities;
the HTML-selection smoke and complete backend suite remained green.

The first Docker frontend build exposed a missing repository-level `contracts/` build input; the
Dockerfile now copies that shared contract without duplicating it. The first local PostgreSQL test
attempt was denied by the managed sandbox's loopback boundary; the identical test passed after the
test process received loopback permission. The first GitHub dependency-audit run also showed that
`pnpm/action-setup` cannot discover `frontend/package.json` from the repository root; both workflow
callers now pass the locked pnpm version explicitly. The next GitHub-hosted Deterministic CI run
completed successfully but warned that the pnpm Action v4 runtime targeted deprecated Node.js 20;
both callers now pin the Node.js 24-based pnpm Action v6.1.0 revision. The first Gitleaks
pull-request run required GitHub's automatic token to be mapped explicitly; the secret-scan job now
has read-only PR metadata access with commenting disabled. The first repository-scan run then
exposed an upstream installer compatibility failure: the Trivy Action v0.33.1 defaulted to Trivy
v0.65.0, while the installer it
checked out from the current Trivy `main` branch returned HTTP 404 for that release's generated
`get.trivy.dev` binary URL. Repository and image scans now use the immutable Trivy Action v0.36.0
revision and explicitly pin Trivy v0.76.2; the generated binary URL returns HTTP 200. Main-branch
run `42887806684` subsequently passed Gitleaks, Python and JavaScript CodeQL, dependency audits, and
the repository scan at commit `7f880028`; pull-request run `42887435575` also passed dependency
review and the complete security matrix.

The subsequent GitHub Container images run `42758880644` built both images and reached the image
scan, then failed because the digest-pinned runtime bases had aged past the workflow's
HIGH/CRITICAL threshold. The backend scan reported 41 Debian findings (34 HIGH and 7 CRITICAL) and
one critical uv finding; reproducing the gate locally also found 24 Alpine findings (22 HIGH and 2
CRITICAL) in the frontend runtime. The repaired backend uses a clean Python 3.12.16 / Debian 12.15
runtime stage and uv 0.13.4 only in its discarded builder stage. The frontend uses Node 24.22.2 for
the discarded builder and the current official unprivileged NGINX 1.30.6 / Alpine 3.24 runtime.
Both rebuilt artifacts pass the exact Trivy gate locally with zero HIGH/CRITICAL findings. A
replacement GitHub-hosted Container images run (`42761838064`) subsequently passed on main for
commit `ae079ef`, including the push-only GHCR publication and provenance-attestation path.

The later consolidated dependency merge at commit `7f880028` passed Deterministic CI run
`42887806884`, Security checks run `42887806684`, and Container images run `42887806753`. The image
run rebuilt, scanned, published, and attested both immutable-revision images. Staging and production
WIF providers and GitHub environments are now configured without credential payloads. The first
staging identity-smoke run `42903648350` reached the required-reviewer gate, then failed closed when
the name-only subject condition rejected GitHub's immutable-ID subject for this repository. A
reviewed Terraform remediation changed only the two provider conditions in place (`0` add, `2`
change, `0` destroy), using
`repo:OWNER@OWNER-ID/REPO@REPO-ID:environment:ENVIRONMENT`; its final plan was drift-free. After
required review, replacement staging run `42906846762` and production run `42903653548` both
exchanged short-lived credentials, returned `comfforts-369117` from the read-only project check,
cleaned up their temporary credential files, and passed.

Dependabot then opened Python 3.15 and Node 26 runtime-line PRs (`#2` and `#3`). Deterministic CI
correctly exposed that the container-policy test had encoded exact qualified patch versions rather
than the durable boundary. The test now permits patch and digest refreshes within the CI-qualified
Python 3.12, Node 24, Alpine 3.24, and NGINX 1.30 lines, continues to reject unqualified runtime-line
changes, and records that behavior with positive and negative regression fixtures. Dependabot now
suppresses those runtime-line jumps; adopting a later line requires an explicit compatibility and
container qualification change rather than an automated Dockerfile-only PR.

#### Container scan maintenance — 2026-11-29

Main-branch Container images run `46297837206` failed at the backend image gate after reporting
five HIGH Debian findings with published fixes: four PAM packages affected by CVE-2025-6020 and
`libzstd1` affected by CVE-2026-124851. The accompanying Trivy VEX text was an informational notice,
not the failure. Earlier run `44589456582` also showed that the pinned frontend NGINX 1.30.6 runtime
had three HIGH and three CRITICAL findings with fixes. Both failures demonstrate base-image aging,
not an application-code regression.

The repair keeps the qualified Python 3.12 / Debian Bookworm runtime line, explicitly installs the
five fixed Debian package revisions, and advances the qualified frontend runtime within its NGINX
1.30 / Alpine 3.24 line to digest-pinned NGINX 1.30.7. The Container images workflow now builds and
scans both images on pull requests to `main` in a separate read-only job. The publication job does
not run for pull requests, and GHCR write access plus provenance attestation remain limited to
trusted push or manual events; their steps remain guarded to `main` pushes.

The workflow regression test was added first and failed because the prior workflow did not have a
pull-request trigger. After the repair, all 17 delivery-workflow tests passed. Native `linux/arm64`
and GitHub-runner-parity `linux/amd64` builds of both images passed Trivy v0.76.2 with the workflow's
`vuln,secret,misconfig`, fixed HIGH/CRITICAL policy and zero findings. The backend runtime smoke
confirmed UID 10001, absence of uv, the fixed package revisions, and offline dense/sparse encoder
loading; the frontend smoke confirmed `/finance_assistant/healthz`, the base path, and the root 404
boundary. The first backend smoke command was invalid because the host shell expanded its UID
substitution; the corrected no-substitution command passed. The first frontend loopback request was
sandbox-denied; the approved identical retry passed. GitHub pull-request and post-merge
requalification remain pending and are recorded separately from these local results.

This maintenance changes no user data, provider entitlement, retention policy, or source-use right.
No credential or secret payload was used or recorded. Its security effect is to restore the existing
fixed-vulnerability gate earlier in the change lifecycle without granting untrusted pull-request
code any write or OIDC permission.

#### Multi-ecosystem Dependabot maintenance — 2026-11-29

Dependabot opened GitHub Actions PRs `#74`, `#76`, `#77`, and `#79`; backend Python PRs `#75` and
`#78`; and frontend TypeScript PRs `#80` through `#84`. The repository also reported moderate
development-dependency alert `#1`, GHSA-g3hv-75wg-m249 / CVE-2026-118764, for transitive
`minimatch` 10.2.6. The four Action updates are dependency-review-action 5.0.1, setup-uv 10.4.0,
and CodeQL init/analyze 4.39.4. The backend updates widen the supported FastAPI line through 0.165
while retaining locked FastAPI 0.162.0 and advance RedisVL to 0.32.1. The frontend requirements now
admit plugin-react 6.3.0, Tailwind CSS 4.3.5, globals 17.14.0, React Query 5.108.2, and XYFlow
13.0.2; the lock resolves React Query 5.108.4 and XYFlow 13.0.3.

Each dependency fix is isolated in its own commit, except CodeQL init and analyze, which form one
atomic fix because all CodeQL Action steps in a workflow must use the same revision. The individual
CodeQL PR runs `45335519200` and `45335543959` failed with that exact mixed-version configuration
error. The coordinated commit pins both steps to the same immutable revision, and Dependabot now
groups `github/codeql-action/*` as `codeql-actions` to prevent recurrence. The other Action updates
retain immutable SHAs and change no permissions.

The minimatch repair uses pnpm's range-scoped override for vulnerable versions from 7 through
11.0.0, resolving the affected TypeScript-ESLint development path to minimatch 11.0.9 while leaving
the unrelated minimatch 3.x path intact. A full pnpm audit now reports no known vulnerability at
moderate or higher. The original frontend Dependabot PRs all stopped at `pnpm format:check` because
their generated lockfiles did not match repository Prettier formatting; the reconstructed commits
regenerate and format the lockfile with pinned pnpm 11.25.0.

Aggregate local qualification passed: Ruff formatting and linting plus strict mypy across 169
backend source files; 471 backend tests passed, 8 skipped, and 4 deselected; the locked production
Python audit found no known vulnerabilities; frontend formatting, linting, type checking, all 14
files and 72 tests, the production build, and the moderate-or-higher audit passed; and all 18
delivery-workflow tests passed. The initial FastAPI-focused command named obsolete test files and
collected nothing; the corrected HTTP/health suites passed 28 tests. The first local pip-audit mode
aborted while macOS `ensurepip` created a temporary environment; the fully pinned `--no-deps` /
`--disable-pip` retry passed. The first pnpm audit-fix invocation used invalid option syntax; the
corrected override mode produced the qualified lockfile.

PR `#87` Container images run `46309451436` then exposed a Docker-only manifest-boundary defect.
The frontend build copied `package.json` and `pnpm-lock.yaml` before its frozen install but omitted
`pnpm-workspace.yaml`, which owns the minimatch override also recorded in the lockfile. pnpm
therefore compared an empty in-container override configuration with the locked override and failed
with `ERR_PNPM_LOCKFILE_CONFIG_MISMATCH`. The Dockerfile now copies all three dependency manifests
before `pnpm install --frozen-lockfile`, and a regression test fixes that ordering contract. The
exact previously failing builder stage and the complete unprivileged NGINX runtime image now build
successfully. A socket-free Trivy v0.76.2 scan of the exported image tarball passed the workflow's
fixed HIGH/CRITICAL `vuln,secret,misconfig` policy with zero findings. GitHub requalification of the
new commit remains pending.

XYFlow 13 adds a non-fatal production-build warning that the React Compiler runtime's module-level
`"use no memo"` directive may not be preserved by the current bundler. Type checking, Inspector
tests, the complete frontend suite, and the production build still pass; the warning remains an
explicit limitation rather than being suppressed. GitHub-hosted combined-branch and post-merge
requalification remain pending.

This maintenance changes no workflow permission, cloud resource, application data, provider
entitlement, retention policy, or source-use right. No credential or secret payload was used or
recorded.

#### Scheduled security-audit maintenance — 2026-12-14

Scheduled Security checks run `49255703621` failed at exact accepted `main` revision
`b474786cb24b72ba7d230b8ecda0ef8718cc8ae2` for two independent reasons. This is capability-owned
delivery maintenance outside the active M13 production-activation slice; it restores the existing
M11 supply-chain controls without qualifying or authorizing production.

The locked backend runtime contains transitive `orjson==3.13.0` through
`langgraph-checkpoint-postgres`, `langgraph-sdk`, and `langsmith`. The pinned `pip-audit==2.9.0`
query now reports `PYSEC-2026-4403` through `PYSEC-2026-4406`, although PR `#134` had audited the
same lock and command successfully before the advisory database update. No patched or compatible
unaffected modern release was available on PyPI during this maintenance. The repository therefore
records one exact, CI-only exception in
`contracts/deployment/dependency-audit-exceptions.v1.json`. It ignores only those four identifiers
for exact `orjson==3.13.0`, expires on 2027-01-14, and blocks new production qualification while
active. The workflow validates the contract, exact locked version, and UTC expiry before the audit;
any additional advisory remains blocking. A patched dependency must replace the exception rather
than extending it silently.

The Gitleaks failure was not a credential. The scheduled full-history scan found the public former-
project identifier in an inactive draft `gcloud secrets delete` command at GitHub squash commit
`ab0b3b83ff7e8cc17713d184bf7860c0a0b913c5`. The existing `.gitleaksignore` entries named the same
finding only at pre-squash commits, so PR and one-commit push scans passed while the scheduled scan
did not. The repair adds the immutable main-history fingerprint only; it adds no path-wide,
rule-wide, or content-wide exclusion.

Local verification completed with:

- focused delivery regressions — 2 passed, 20 deselected;
- complete delivery-workflow regression module — 22 passed;
- backend formatting and lint — 201 files already formatted and all checks passed;
- strict backend mypy — no issues in 187 source files;
- complete deterministic backend suite — 593 passed, 10 skipped, and 4 deliberately deselected;
- `uv lock --check --offline` — 135 packages resolved and the lock remained current;
- the workflow's exact pinned Python audit with four exact ignores — passed with no unignored known
  vulnerabilities and four ignored;
- frontend production audit at the workflow's high threshold — no known vulnerabilities;
- Gitleaks 8.24.3 full-history detection with redaction — 325 commits scanned and no leaks found.
- `git diff --check` — passed.

The audit exception does not assert that the vulnerabilities are unreachable or fixed. It records
the open exposure, keeps weekly advisory discovery active, and prevents this temporary CI
accommodation from becoming production-qualification evidence.

#### Pillow CI audit exception — 2026-12-24

PR `#153` Security checks run `51655063193` reported `GHSA-rr9w-vmjp-9cg9` for
`pillow==13.0.0`, a transitive dependency of FastEmbed. PyPI had no patched release.
The owner approved a CI-only exception for that exact version and advisory through January 14,
2027 UTC. The [exception contract](../../contracts/deployment/dependency-audit-exceptions.v1.json)
records the approval and open risk. The repository and image scans retain their existing policies.
The [M13 entry gate](017_M13_app_platform_production_activation.md#dependencies-and-entry-gates)
requires resolving the affected advisories before production qualification. Remove the Pillow
exception when a patched release is locked and verified.

#### Weekly Dependabot grouping — 2026-12-25

The [Dependabot configuration](../../.github/dependabot.yml) uses one weekly group for eligible
GitHub Actions, Python, pnpm, and Docker version updates across the existing seven locations.
The group covers both CodeQL steps. Docker ignores still reserve Python major and minor upgrades
and Node major upgrades for explicit compatibility qualification. `make delivery-check` verifies
the schedule, update locations, and runtime restrictions locally. GitHub applies the grouping
from the default branch after merge.

#### Security and privacy impact

CI jobs start with read-only repository permissions and grant write scopes only to the image
publication job. Cloud identity uses short-lived OIDC federation and environment-owned non-secret
resource identifiers; no long-lived GCP credential is accepted by the workflow, contract, or
repository. Images run without root, API fallback fails closed in the static server, model downloads
are excluded from backend runtime, and immutable references reduce dependency substitution risk.
This slice does not broaden any provider entitlement or retention right.

#### Stop gate and remaining evidence

- Merge and run `.github/workflows/terraform.yml`; retain its static-validation and read-only staging
  plan evidence.
- Automated GCP deployment remains disabled. Real-service recovery, workload deployment, IAP,
  no-direct-workload-bypass, promotion, rollback, and production/demo cutover remain later gates.
- Retain final published image digests with the integrated release evidence.
- Proposed ADR-030 remains Proposed until the complete M11 qualification passes.

#### Artifact paths

- `.github/workflows/ci.yml`
- `.github/workflows/security.yml`
- `.github/workflows/images.yml`
- `.github/workflows/cloud-identity-smoke.yml`
- `.github/workflows/terraform.yml`
- `infrastructure/container/backend/Dockerfile`
- `infrastructure/container/frontend/Dockerfile`
- `contracts/deployment/delivery-policy.v1.json`
- `backend/artifacts/release/deployment/delivery-controls.v1.json`
- `backend/artifacts/release/deployment/staging-foundation.v1.json`
- `backend/tests/test_delivery_workflows.py`

### M11 delivery report — Staging infrastructure foundation

Status: Staging and production keyless identity qualified; managed-state migration, retention, and
workload lifecycle passed; the disposable `db-g1-small` runtime is active and live shared knowledge
is qualified; edge qualification remains pending and real-service recovery is deferred | 2026-11-12

#### Scope and decisions

This M11 slice advances PR-017 and QR-003, QR-005–QR-007, QR-010–QR-011, and QR-014–QR-015
under accepted ADR-019/ADR-029 and proposed ADR-030. It implements the approved same-project
staging foundation in GCP project `comfforts-369117`, region `us-west1`. It does not deploy a Cloud
Run workload, configure load balancing/IAP/DNS, transfer Qdrant collections, enter secret payloads,
or broaden any provider entitlement.

Later M11 slices deployed and exercised the workload, destroyed it, recreated the current
disposable runtime, and qualified the shared-knowledge release. Those later outcomes are reconciled
below without changing the historical scope of this foundation slice.

The corrected MVP target is an on-demand `db-g1-small` demo runtime with an empty store on every
creation and explicit data loss on destroy. The provisioned `db-f1-micro`, seven-backup, and
three-day-PITR configuration below remains truthful evidence of the earlier foundation apply, but it
is not the target configuration and its recovery qualification no longer blocks the private-demo
MVP.

The repository implements reviewed `demo-runtime-up.sh` and `demo-runtime-down.sh` entry points.
The down path preserves the current database tier while first removing historical deletion guards,
then applies only a separately reviewed staging destroy plan after the exact
`DESTROY EMPTY-DEMO-RUNTIME` confirmation. The first down run deleted the application database but
failed to delete its IAM users because Terraform scheduled those operations concurrently. The
merged database-before-user dependency corrected that ordering, and the reviewed retry removed the
remaining Cloud SQL instance, users, jobs, service identities, subnetwork, and secret containers.
Google retains deleted Cloud SQL producer networking for up to four days, so the VPC, allocated
internal range, and Service Networking connection remain as the approved foundation. The down entry
point now accepts only that exact residue after an independent empty Cloud SQL inventory; any other
remainder fails closed. The corrected path subsequently executed against staging, verified the
exact residue, and exited successfully; its empty-inventory filter and expected-residue messaging
are now also corrected.

The machine-readable desired-state boundary is
[`contracts/deployment/infrastructure-policy.v1.json`](../../contracts/deployment/infrastructure-policy.v1.json).
The historical foundation qualification record is
[`backend/artifacts/release/deployment/staging-foundation.v1.json`](../../backend/artifacts/release/deployment/staging-foundation.v1.json).

#### Delivered foundation

- Protected, versioned GCS Terraform state is separated across bootstrap, staging, and production
  buckets. Public access prevention, uniform bucket access, seven-day soft deletion, abandon-on-
  state-removal behavior, and Terraform `prevent_destroy` guards are active.
- Shared Terraform enables the required APIs, provisions an immutable-tag Artifact Registry
  repository, and creates a USD 100 alert-only monthly budget with 50/80/100 percent thresholds.
- Staging and production GitHub OIDC providers are separate. Each trust condition requires the
  immutable GitHub repository ID `1435001816`, owner ID `2118128`, `refs/heads/main`, and the exact
  protected-environment subject. Plan identities have read-only project access plus the dedicated
  Service Usage Consumer permission required for quota-project requests. No service-account key was
  created.
- GitHub `staging` and `production` environments require reviewer `hankgalt`, permit the approved
  single-operator self-review model, and accept deployments only from `main`. Each environment
  stores only the project ID, WIF provider identifier, and deploy-service-account identifier.
- The reviewed teardown removed the earlier billable staging runtime and retained exactly the
  `aifa-staging` VPC, allocated private-service internal range, and Service Networking connection.
  The current `db-g1-small` runtime was subsequently recreated from that foundation for shared-
  knowledge qualification. Terraform owns no secret payload.
- Capability-oriented Terraform modules, a non-secret operator wizard, a plan-only GitHub workflow,
  policy tests, and release evidence are committed under their infrastructure, delivery, contract,
  test, and release owners.
- Three non-HTTP Cloud Run jobs were provisioned for migration, synthetic qualification, and
  retention and passed migration, synthetic preparation, retention, and source cleanup. The partial
  teardown removed those jobs. Restored-target validation and the complete recovery procedure did
  not pass and are not represented as recovery-qualified.
- Before teardown, the selected jobs no longer used DSN secret payloads, so the expanded plan
  removed the three PostgreSQL secret-access IAM bindings. The regional secret containers remained
  empty historical metadata until the partial teardown removed them.
- The first reviewed apply removed those three obsolete IAM bindings, then failed closed before
  creating any job because Cloud Run rejected a GHCR backend combined with a GCR proxy. No partial
  job, database, network, service-account, secret-container, or user-data mutation remained. Both
  reviewed manifests were subsequently mirrored with unchanged digests into the existing immutable
  `us-west1` Artifact Registry; the corrected configuration now enforces that single registry.
- A separate staged recovery wizard requires a clean merged `main`, validates exact targets, removes
  temporary owner database elevation, qualifies one backup restore and one PITR clone, deletes the
  temporary instances, checks final Terraform drift, and writes only secret-free evidence.

#### Provisioning and verification record

| Check | Actual result |
| --- | --- |
| Terraform/gcloud/provider versions | Terraform 1.17.1; Google provider 8.9.0; gcloud 593.0.0 |
| Bootstrap reviewed apply | First state bucket imported; 2 added, 1 hardened, 0 destroyed |
| Shared reviewed plans/apply | 31-resource foundation plus 2 quota-project bindings; later immutable-subject remediation was 0 add, 2 in-place changes, 0 destroy |
| Staging reviewed plans/apply | 24-resource foundation, retention IAM user, and dedicated empty retention DSN metadata; one stale empty-secret IAM binding revoked; zero data resources destroyed |
| Final bootstrap/shared/staging plans | All returned `No changes` |
| Infrastructure and delivery contract tests | 23 passed |
| Complete credential-free backend suite | 387 passed, 6 skipped, 4 deselected |
| Expanded operator/recovery regression suite | 392 passed, 8 skipped, 4 deselected; 11 opt-in managed PostgreSQL tests passed separately |
| First on-demand down run | Transition apply disabled legacy guards; destroy removed the application database and other staging resources, then IAM-user deletion failed on database privilege dependencies |
| Reviewed down retry | Database-before-user ordering removed the remaining Cloud SQL instance, IAM users, jobs, service identities, subnetwork, and secret containers; Service Networking deletion returned the documented producer-recovery-window error |
| Live residual inventory | Cloud SQL inventory empty; Terraform state contains exactly the VPC, allocated private-service range, and Service Networking connection |
| Networking-acceptance static qualification | Simulated provider-delay regression passes only for the exact three-resource network residue plus independently absent Cloud SQL and fails on any unexpected fourth resource; Terraform format/validate and shell syntax pass |
| First operator-job apply | failed closed on mixed GHCR/GCR registries; 0 jobs created; 3 obsolete PostgreSQL secret-access bindings removed as planned |
| Artifact Registry mirror | backend and Cloud SQL proxy source manifests retained their reviewed sha256 digests |
| Corrected operator-job apply | 3 jobs added, 0 changed, 0 destroyed; wizard stopped before execution on a post-apply `gcloud` JSON selector defect |
| First privilege-bootstrap run | reviewed grants installed; unsupported delete flag stopped before job execution; Data API disabled and temporary owner user removed |
| First migration/recovery run | migration `aifa-staging-migrate-xrbw9` and prepare `aifa-staging-qualify-gpp85` passed; numeric-ID restore rejected configuration overrides before creating a temporary instance; PITR and retention did not run |
| Second migration/recovery run | migration `aifa-staging-migrate-cldkf` and prepare `aifa-staging-qualify-nxtgm` passed; backup creation succeeded, but the named-backup response exposed no `id` field and restore was not attempted; no temporary instance was created |
| Third migration/recovery run | migration `aifa-staging-migrate-wvsz2`, prepare `aifa-staging-qualify-mw4fs`, and backup restore passed; the PITR clone continued server-side after the synchronous `gcloud` client wait expired, so recovered-target validation and cleanup did not run |
| Cloud SQL live readback after reviewed retry | No instances |
| Retained private networking | `aifa-staging` VPC, `aifa-staging-private-services` allocated range, and `servicenetworking-googleapis-com` connection |
| Artifact Registry live readback | Docker standard repository with immutable tags |
| WIF live readback | Staging and production providers `ACTIVE`; immutable IDs/branch/environment enforced |
| GitHub environments | Staging and production configured with sole reviewer and exact `main` policy |
| Identity smoke runs | Initial staging `42903648350` failed closed on the legacy subject; after remediation and required review, replacement staging `42906846762` and production `42903653548` passed the short-lived exchange and read-only project check |

The first shared apply created every resource except the budget. The initial budget input duplicated
the `billingAccounts/` prefix, then local ADC lacked an explicit quota-project override. The durable
fix accepts a bare billing account ID, validates its shape, and configures every Google provider with
`billing_project = var.project_id` and `user_project_override = true`. Replanning showed one budget
addition and zero changes/destroys; the corrected apply and final drift check passed.

The repository was created after GitHub's immutable-subject cutoff, so its OIDC token uses
`repo:OWNER@OWNER-ID/REPO@REPO-ID:environment:ENVIRONMENT`. The first approved staging smoke
correctly failed at the GCP attribute condition because the initial provider expected the legacy
name-only subject. The reviewed remediation retained the independent repository ID, owner ID,
branch, and environment restrictions while changing only the staging and production subject
conditions in place. It destroyed nothing, its post-apply plan returned `No changes`, and the
replacement staging and production smokes passed after required review. Each returned project
`comfforts-369117` and removed its temporary credential file during job cleanup.

The regional gcloud secret-version listing command incorrectly routed the regional resource to the
global endpoint. This slice did not create or supply a version, the Terraform configuration contains
no secret-version/payload resource, and no secret value appears in its plans or evidence. Cloud Run
also does not natively inject regional Secret Manager versions. The Cloud SQL operator jobs require
no database secret because they use automatic IAM authentication; the later application/Qdrant
workload must select and qualify a regional-secret access pattern before payload entry.

#### Security and privacy impact

The foundation replaces long-lived GitHub credentials with environment-specific short-lived
federation, pins trust to immutable GitHub IDs, and separates staging/production state and delivery
identities. Cloud SQL has no public IPv4 address, secrets are metadata-only, service identities are
least privilege, and durable resources carry deletion guards. Terraform state and secret values are
not committed. The operator wizard made approval boundaries and human-only secret entry explicit;
it did not capture credentials.

This work does not change application authorization or provider rights. Viewer live-provider access
remains denied by the existing identity/provider policy, deployed response caching remains disabled,
and the Qdrant Free cluster remains a separate shared-knowledge exception. Slice 6 transfer,
fixed-qrels, rollback/restoration, read-only runtime-key, and release-key cleanup qualification now
passes without broadening provider rights.

#### Remaining MVP gates and deferred hardening

- The corrected single-registry plan added the three private operator jobs. A post-apply JSON
  selector defect was corrected. The next run installed the reviewed grants but stopped before
  job execution when owner cleanup supplied an unsupported delete flag. Data API access is disabled
  and the temporary owner user is absent. The subsequent run passed migration and synthetic
  preparation but stopped before creating either temporary recovery instance because `gcloud`
  permits new-instance overrides only with the fully qualified backup name, not the numeric backup
  run ID. No temporary instance was created, and the exact on-demand backup was deleted after
  explicit operator confirmation. The corrected wizard resolves and validates the unique backup
  name before restore.
- The subsequent run passed migration and preparation and created a successful on-demand backup,
  but stopped before restore because the named-backup create response had no `id` field. The exact
  backup was deleted after explicit operator confirmation; no temporary instance exists. The
  corrected wizard now derives the evidence-only numeric run ID from the resolved backup resource's
  `backupRun` metadata.
- The following run completed backup restore and started PITR operation
  `68521fda-e842-439a-ad92-72a600000033`, but the client wait expired while Cloud SQL still reported
  `RUNNING`. The wizard exited before validation and cleanup. Recovery validation was deprioritized;
  after the non-cancellable clone reached `DONE`, both exact temporary instances and the exact
  qualification backup were deleted, while the protected source and durable foundation remained
  intact. Retention `aifa-staging-retention-x8gwt` and verification/cleanup
  `aifa-staging-qualify-wmpdz` then passed and removed all namespaced synthetic source state. The
  corrected wizard uses asynchronous operations plus a shared four-hour polling deadline, reapplies
  deletion protection and backup controls after restore, and disables PITR before disabling clone
  backups.
- Recovered-target validation, backup/restore, PITR, measured RPO/RTO, and recovery final-drift
  evidence remain incomplete and are explicitly deferred post-MVP hardening.
- The current on-demand runtime was recreated for shared-knowledge qualification. Read-only
  2026-11-12 inventory found Cloud SQL `RUNNABLE`, all three operator jobs present, and both Cloud
  Run services `Ready`, with internal/load-balancer ingress, disabled default URLs, and no anonymous
  IAM. No external edge exists yet, so IAP, TLS, and URL-map controls remain unqualified.
- Live collection transfer/readiness is qualified by the revision-scoped evidence for
  `a737f8e9e935f8afc05e16fc7148e3a185b32086`: four snapshots, both qrel suites, alias
  rollback/restoration, runtime write denial, credential-free provider readback, and release-key
  cleanup passed.
- Runtime-key rotation, DNS/TLS/IAP cutover, critical feature-parity smoke, and the remaining
  private-demo portion of EVAL-20 are pending MVP gates. Collection rollback depth beyond the
  immediate proof, integrated capacity/soak/SLO/alerting, incident rehearsal, and
  application/infrastructure rollback remain post-MVP hardening.
- Proposed ADR-030 remains Proposed until the corrected private-demo M11 threat and release
  qualification passes; that acceptance will not imply production readiness.

#### Artifact paths

- `contracts/deployment/infrastructure-policy.v1.json`
- `contracts/deployment/delivery-policy.v1.json`
- `infrastructure/terraform/`
- `infrastructure/terraform/scripts/bootstrap-staging.sh`
- `infrastructure/terraform/scripts/demo-runtime-up.sh`
- `infrastructure/terraform/scripts/demo-runtime-down.sh`
- `infrastructure/terraform/scripts/qualify-cloud-sql-recovery.sh`
- `.github/workflows/terraform.yml`
- `backend/tests/test_staging_infrastructure.py`
- `backend/artifacts/release/deployment/staging-foundation.v1.json`
- `backend/artifacts/release/deployment/demo-runtime-lifecycle.v1.json`
- `backend/artifacts/release/deployment/delivery-controls.v1.json`
- `backend/artifacts/knowledge/deployment/staging-release-a737f8e9e935f8afc05e16fc7148e3a185b32086.json`

### M11 application workload implementation report

Status: staging create/deploy/no-direct-origin/destroy lifecycle exercised; current private runtime active and shared knowledge qualified | 2026-11-12

#### Scope and traceability

This slice advances M11 and PR-017 under ADR-019, ADR-029, and proposed ADR-030. It implements the
repository-controlled portion of QR-003, QR-005–QR-007, QR-010–QR-011, and QR-014–QR-015 and adds
partial EVAL-19/EVAL-20 evidence. The staging workload was deployed and verified, removed by a
reviewed on-demand teardown, and subsequently recreated for shared-knowledge qualification. It does
not claim that an edge, DNS record, or IAP policy exists.

#### Implemented interfaces

- `infrastructure/terraform/modules/application_workloads/` defines separate digest-pinned
  frontend and backend Cloud Run services. Both use internal/load-balancer-only ingress, disable
  their default URI, omit anonymous invoker grants, scale from zero to one instance, and expose
  liveness probes rather than treating missing Qdrant collections as a process failure.
- `infrastructure/terraform/environments/staging-workloads/` owns the services in the separate
  `workloads` state prefix. Its explicit inputs are the two image digests and the positive numeric
  Qdrant secret version. The backend uses the runtime identity, Direct VPC egress, and a pinned Cloud
  SQL Auth Proxy sidecar with automatic IAM authentication. The frontend identity has no database,
  network, or secret role.
- `infrastructure/terraform/environments/staging/` owns separate runtime and offline-release
  standard Secret Manager metadata with one user-managed `us-west1` replica. Terraform creates no
  secret version and never receives a payload. Only the runtime identity receives accessor IAM for
  the runtime secret; the release secret is never injected into an application workload. The
  obsolete PostgreSQL DSN secret containers are removed because those connections use passwordless
  IAM.
- `infrastructure/terraform/scripts/bootstrap-staging.sh` is the single lifecycle interface. Create
  order is foundation, direct owner entry of the Qdrant key, reviewed PostgreSQL grants, migration,
  then workloads. Destroy order is workloads first and managed state second after the existing
  exact data-loss confirmation. Interrupted privilege bootstrap attempts to remove the temporary
  owner user and disable Data API access.
- `infrastructure/terraform/scripts/mirror-merged-main-images.sh` idempotently mirrors the exact
  merged-main backend and frontend manifests into Artifact Registry, while
  `set-deployment-image-variables.sh` publishes and verifies their non-secret digest references in
  the selected GitHub environment.
- Before the edge exists, FastAPI uses the deliberately non-matching IAP audience
  `/projects/730340912967/global/backendServices/0`. It fails closed and must be replaced by the
  exact IAP backend-service audience in the edge slice.
- The Terraform workflow statically validates both roots and, when manually dispatched, produces
  separate machine-readable foundation and workload plans. It performs no apply.

The deployed model/provider modes remain `credential_free`, the response cache remains disabled,
and no provider access right is added or broadened.

#### Verification

| Command | Result |
| --- | --- |
| `terraform fmt -check -recursive infrastructure/terraform` | Passed |
| `terraform validate` for modified staging roots | Passed for both roots |
| `bash -n infrastructure/terraform/scripts/bootstrap-staging.sh` | Passed |
| `bash -n` for the image mirroring and GitHub-variable scripts | Passed |
| `shellcheck infrastructure/terraform/scripts/*.sh` | Not run; `shellcheck` is not installed locally |
| `cd backend && .venv/bin/python -m ruff format --check .` | Passed |
| `cd backend && .venv/bin/python -m ruff check .` | Passed |
| `cd backend && .venv/bin/python -m pytest -q` | 406 passed, 8 skipped, 4 deselected |

The machine-readable record is
`backend/artifacts/release/deployment/application-workloads.v1.json`.

#### Security and privacy impact

No credential or secret payload is committed, accepted by the wizard, placed in Terraform input,
or stored in GitHub. The backend alone can read the exact numeric Qdrant version. Cloud SQL remains
private and passwordless. Direct Cloud Run origins were disabled in live readback, had no public
invoker, and rejected the wizard's direct-origin request before the earlier runtime was destroyed.
Read-only reconciliation on the current 2026-11-12 recreation again found both services `Ready`,
their default URLs disabled, internal/load-balancer ingress, and no anonymous IAM. Google
reports the service launch stage as `GA` after accepting the `BETA`-gated disabled-default-URL
field; Terraform therefore ignores only that normalized metadata while continuing to manage and
verify the disabled URL and ingress fields. The workload preserves the
implemented Application Principal and per-resource authorization layer and starts with an empty
deployed store.

#### Remaining MVP gates

The workload and reviewed down/recreate paths have executed successfully; the disposable runtime is
currently active. The separate shared-knowledge release is qualified and the runtime key proved
read-only. Focused runtime-key rotation is also qualified. The load balancer, the real IAP audience
and owner allow-list, HTTPS, DNS, and deployed product journeys remain later MVP gates. Backup/PITR, HA,
capacity, SLO/alerting, incident, and full rollback qualification remain post-MVP hardening.

### M11 shared-knowledge release implementation report

Status: live staging shared-knowledge release qualified; edge integration pending | 2026-11-12

#### Scope and traceability

This slice advances M11 and PR-008/PR-017 under ADR-019, ADR-029, and proposed ADR-030. It records
EVAL-07/EVAL-08 deployed-retrieval evidence and the shared-knowledge portion of EVAL-20 for the
selected Qdrant Cloud cluster. It does not activate a live provider, change an Application Principal
entitlement, or claim that the load-balancer/IAP edge and deployed product journeys are qualified.

#### Implemented interfaces

- `contracts/deployment/knowledge-release.v1.json` pins the Qdrant source/target versions, the
  current and immediate-rollback collection names, committed manifest/qrels/evaluation inputs,
  exact expected point counts, separate credential purposes, and the credential-free provider
  boundary.
- `ai_finance_assistant.knowledge.release` validates both Qdrant versions and all four local
  collections, creates execution-scoped collection snapshots only for missing remote collections,
  uploads with `priority=snapshot`, and fails closed instead of overwriting a conflicting remote
  collection. Snapshot files are deleted with their temporary directory and never become release
  artifacts.
- The release revalidates manifests, point counts, and vector/index compatibility. Every manifest
  field must match except the Git-confirmed `artifacts/m1/<same filename>` to capability-owned
  evaluation-artifact relocation; accepting that relocation is recorded in the release evidence.
  It runs the fixed Finance/Tax qrels through the read-only runtime key before activating either
  current alias, then points each alias to its immediate rollback collection and restores the
  current collection.
- A cluster-wide read-only runtime key and a short-lived cluster-wide manage/write release key have
  separate Secret Manager resources. Only the runtime service account can access the runtime
  secret. The release key is never injected into Cloud Run; the operator verifies Qdrant rejects it
  after revocation and then destroys its Secret Manager version.
- Runtime-key qualification reads the active aliases and attempts to create a uniquely named probe
  collection. HTTP 403 is required. If an over-privileged key accepts the write, the release key
  removes the probe and the release fails.
- Before any Qdrant write, the operator reads back the deployed backend configuration and requires
  both provider and model modes to be `credential_free`. Any OpenAI, Alpha Vantage, Massive, or
  Tavily credential/terms environment name fails the release; the reduced non-secret result is
  included in the release evidence.
- `make knowledge-release-staging` invokes the repeatable operator wizard. Secret payloads are
  entered only in Secret Manager and reach the Python process through file descriptors, never
  command arguments, GitHub variables, Terraform inputs, committed files, or wizard prompts.
- `knowledge.cli` now supports the same file-descriptor API-key input for explicit remote validate,
  activation, or rollback operations.

The deployment remains `credential_free` for market/news providers and models. Live OpenAI,
market, or news credentials and activation flags are neither provisioned nor accepted by this
workflow. Such activation remains a separate owner/provider-rights decision.

#### Security and privacy impact

The target Qdrant cluster contains only shared immutable education knowledge and no
Application-Principal-owned data. Terraform owns secret containers and runtime accessor IAM but no
secret versions or values. The release evidence contains collection identifiers, snapshot
checksums/sizes, evaluation results, alias transitions, bounded HTTP status codes, and cleanup
status; it explicitly records that no secret payload was captured.

The runtime key is limited to reads, the elevated release key is time-bounded and removed after one
qualification, and an existing collection with nonmatching metadata blocks release rather than
being deleted or overwritten. The workflow requires a clean merged `main`, the approved owner GCP
identity, the exact project, and the already-qualified persistent local Qdrant collections.

#### Verification and live qualification

The deterministic suite covers missing and existing target collections, the single approved
evaluation-artifact relocation, refusal of arbitrary paths or substantive conflicts, snapshot
cleanup, fixed-qrels qualification, activation/rollback/restoration, runtime write denial, separate
secret wiring, provider-boundary enforcement, and secret-free operator behavior.

Repository verification completed with these exact results:

- `cd backend && .venv/bin/python -m pytest -q` — 431 passed, 8 skipped, 4 deselected.
- `cd backend && .venv/bin/python -m ruff format --check .` — 175 files already formatted.
- `cd backend && .venv/bin/python -m ruff check .` — passed.
- `cd backend && .venv/bin/python -m mypy src tests` — no issues in 163 source files.
- `terraform fmt -check -recursive infrastructure/terraform` — passed.
- `terraform -chdir=infrastructure/terraform/environments/staging validate` and the equivalent
  `staging-workloads` validation — both configurations valid.
- `bash -n` for the staging bootstrap, runtime up/down, and shared-knowledge release scripts;
  machine-contract `jq` parsing; and `git diff --check` — passed.
- `shellcheck` — skipped because it is not installed locally; Bash syntax and deterministic script
  contract tests passed.

The live operator completed on revision `a737f8e9e935f8afc05e16fc7148e3a185b32086` and wrote
`backend/artifacts/knowledge/deployment/staging-release-a737f8e9e935f8afc05e16fc7148e3a185b32086.json`.
Its contract checksum matches the committed release contract and its status is `qualified`:

- all four current/rollback snapshots uploaded and revalidated at 106, 30, 6,295, and 4,735 points;
- 17 Finance and 32 Tax fixed qrels passed through the read-only runtime credential;
- both current aliases activated, switched to the immediate rollback collection, and restored;
- runtime collection reads succeeded and the mutation probe returned HTTP 403;
- deployed provider and model modes were `credential_free`, with no forbidden live-provider
  credential or approval environment;
- the temporary release key was rejected by Qdrant with HTTP 403 after revocation, and its Secret
  Manager version was destroyed; and
- the evidence records no secret payload.

Read-only GCP reconciliation on 2026-11-12 found the `db-g1-small` Cloud SQL instance `RUNNABLE`,
both application services `Ready`, disabled default URLs, internal/load-balancer-only ingress, and
no anonymous invoker. This current runtime remains disposable and has no external IAP edge.

The separately reviewable runtime-key rotation procedure and its secret-free live staging evidence
are now qualified. Later gates are Terraform plan/readiness confirmation, load
balancing/HTTPS/IAP/DNS, and the critical deployed product and identity-isolation journeys.
Backup/PITR and production hardening remain deferred.

### M11 Qdrant runtime-key rotation implementation and qualification report

Status: live staging rotation qualified | 2026-11-12

#### Scope and traceability

This bounded M11 slice advances PR-008/PR-017 and QR-005/QR-010/QR-015 under ADR-019,
ADR-029, and proposed ADR-030. It implements the separately reviewable runtime-key rotation
procedure required before edge work and adds deterministic EVAL-20 seams. The live run rotated the
staging credential without enabling a provider, modifying shared knowledge, replaying Cloud SQL
provisioning, or claiming that the IAP edge and deployed product journeys are qualified.

#### Implemented procedure

- `contracts/deployment/runtime-key-rotation.v1.json` pins the one runtime secret, read-only Qdrant
  permission, active Finance/Tax aliases and collections, the `staging-workloads` state, the single
  permitted backend resource update, private-origin controls, credential-free provider posture,
  retirement order, and secret-free evidence shape.
- `ai_finance_assistant.knowledge.runtime_key_rotation` validates the replacement key against the
  Qdrant version, contract-compatible committed collection manifests (including the already
  approved artifact-path relocation), exact point counts, active aliases, and vector compatibility.
  Its permission probe first proves a unique collection name is absent, then issues
  a DELETE for that absent name and requires HTTP 403. It never creates probe data; a writable key
  produces a non-403 response and fails qualification.
- Terraform plan validation accepts exactly one in-place update to
  `module.application_workloads.google_cloud_run_v2_service.backend`. After normalizing the new
  numeric secret version back to the old value, the complete before/after resources must be equal.
  An image, environment, ingress, identity, or other workload change therefore fails before apply.
- `make rotate-qdrant-runtime-key-staging` runs the seven-stage operator wizard from clean merged
  `main`. The human creates the read-only key in Qdrant and adds it directly to the existing Secret
  Manager resource. Neither the prompt, shell variables, GitHub, Terraform, nor the repository
  receives the payload.
- The wizard saves and displays the focused plan, applies only after confirmation, and reads back
  the exact secret version, immutable backend image, Ready condition, disabled default URL,
  internal/load-balancer ingress, absent anonymous IAM, and credential-free provider/model modes.
  The old Qdrant key and Secret Manager version remain active until those checks pass. A failed
  readback offers a separately planned backend-only rollback to the old numeric version.
- Only after verified cutover does the wizard update and read back the non-secret staging
  `GCP_QDRANT_SECRET_VERSION` variable. It then requires the operator to revoke only the old Qdrant
  key, proves that old payload receives HTTP 401/403, and asks separately before permanently
  destroying the old Secret Manager version.
- The procedure can resume from its evidence state after an interruption. Each successful rotation
  writes a unique
  `staging-runtime-key-rotation-<revision>-v<old>-to-v<new>.json` record, allowing repeated rotations
  from the same revision without overwriting earlier evidence.

#### Security and privacy impact

The replacement credential is cluster-wide read-only and can access only the Qdrant cluster's
shared education knowledge; the cluster contract forbids Application-Principal-owned data. Secret
payloads move only from Secret Manager file descriptors into the bounded qualifier process. The
evidence records version numbers, HTTP status codes, collection identifiers, deployment readback,
and cleanup state, never a credential value.

The old key remains a working rollback credential through plan, apply, and verification. It is
revoked before its stored version is destroyed. The procedure does not widen provider rights:
OpenAI, market, and news secrets or approval flags fail deployed readback, and both provider and
model modes must remain `credential_free`.

#### Qualification

Deterministic qualification covers collection/alias checks, the non-mutating HTTP 403 probe,
over-privileged-key rejection, secret-version-only Terraform plans, deployed private-origin and
provider readback, anonymous-IAM rejection, contract/script ordering, resume-safe evidence states,
and the capability-owned Make entry point. Local qualification completed with these exact results:

- `cd backend && .venv/bin/python -m pytest -q` — 447 passed, 8 skipped, 4 deselected.
- `cd backend && .venv/bin/python -m ruff format --check .` — 178 files already formatted.
- `cd backend && .venv/bin/python -m ruff check .` — passed.
- `cd backend && .venv/bin/python -m mypy src tests` — no issues in 166 source files.
- `terraform fmt -check -recursive infrastructure/terraform` — passed.
- `terraform -chdir=infrastructure/terraform/environments/staging-workloads validate` —
  configuration valid.
- Bash syntax, JSON parsing, executable-bit, and `git diff --check` checks — passed.
- `shellcheck` — skipped because it is not installed locally; Bash syntax and deterministic script
  contract tests passed.

Two restricted-sandbox Terraform attempts were non-qualifying failures: an `init -backend=false`
attempt inherited the existing remote backend metadata and could not resolve Google OAuth, and the
first direct `validate` could not start the local provider process. Re-running the read-only direct
`validate` with the local provider outside that restriction succeeded as recorded above. No plan or
cloud resource was created or changed by these checks.

The live operator completed on revision `86146b6227285015665b84cbfa3f4ce0395cd618` and wrote
`backend/artifacts/knowledge/deployment/staging-runtime-key-rotation-86146b6227285015665b84cbfa3f4ce0395cd618-v1-to-v2.json`.
Its contract checksum matches the committed procedure and its status is `qualified`:

- replacement secret version 2 read both active collections and the confirmed-absent mutation
  probe returned HTTP 403;
- the saved Terraform plan contained one in-place update to the backend service and changed only
  the numeric Qdrant secret reference from version 1 to version 2;
- deployed readback found the backend `Ready`, digest-pinned, internal/load-balancer-only, with its
  default URL disabled and no anonymous invoker;
- provider and model modes remained `credential_free`, with no forbidden live-provider environment;
- staging `GCP_QDRANT_SECRET_VERSION` read back as version 2;
- Qdrant rejected the revoked old key with HTTP 403 before old Secret Manager version 1 was
  destroyed; and
- the evidence records no credential payload.

The focused live rotation gate is complete. Remaining M11 MVP gates are the load-balancer/HTTPS/IAP
edge and the integrated deployed product and identity-isolation journeys. Later rotations reuse the
same procedure and must write a new version-transition evidence record rather than overwrite this
one.

### M11 private-edge implementation report

Status: live edge qualified; integrated product journeys pending | 2026-11-12

#### Scope and authority

This report records the private-edge implementation slice for M11 under PR-017; QR-003, QR-005,
QR-007, QR-010, QR-014, and QR-015; EVAL-19 and EVAL-20; accepted ADR-019 and ADR-029; and proposed
ADR-030. The load balancer, certificate, OAuth client, IAP policy, DNS record, corrected frontend
redirect, and owner browser acceptance are live-qualified. Provider mode remains `credential_free`;
this slice grants no provider usage, display, caching, or redistribution rights. The assembled
product journeys remain the next M11 slice and are not implied by this edge result.

#### Implemented boundary

- `infrastructure/terraform/modules/private_edge/` defines two serverless network endpoint groups,
  separate IAP-enabled frontend and backend services, exact `/finance_assistant` and API routes, a
  global external managed HTTPS load balancer, Google-managed certificate, HTTP redirect, static
  IPv4 address, owner-only IAP bindings, and IAP-service-agent-only Cloud Run invocation. The API
  rules remove only the public `/finance_assistant` prefix so the origin retains its `/api` route;
  frontend routes are not rewritten.
- `infrastructure/terraform/environments/staging-edge/` owns only the staging edge state. Its
  backend service's generated numeric ID is exported as the FastAPI signed-IAP audience.
- The staging workload root accepts only a numeric backend-service audience or the documented
  pre-edge sentinel. The sentinel is intentionally invalid and therefore fail-closed.
- The persistent shared root owns only the regional OAuth secret container and grants the staging
  deploy identity secret-version access. The edge root consumes a positive numeric version through
  Terraform's ephemeral secret-version data and write-only IAP field. No secret payload is an
  ordinary input or durable Terraform value.
- `.github/workflows/terraform.yml` validates the edge root and produces an edge plan only when the
  non-secret OAuth client ID and numeric secret version are configured in the protected staging
  environment. It never applies infrastructure and never accepts the OAuth secret payload.
- `configure-private-edge.sh`, with `private-edge-up.sh` and `private-edge-down.sh` entry points,
  provides the reviewed operator boundary for the human-only OAuth and Squarespace steps. Up applies
  the edge before DNS, derives and propagates the audience, and verifies the assembled boundary.
  Down removes DNS first, restores the fail-closed audience, and destroys only the edge state.

#### Repository qualification

The capability-owned tests assert exact routes and API prefix translation, TLS redirect, disabled CDN, owner-only IAP policy,
IAP-only invocation, generated audience propagation, secret-safe Terraform and workflow behavior,
edge-before-DNS order, direct-origin checks, and edge-only teardown. Terraform formatting and
validation cover the new module/root and the changed shared/workload roots. Shell syntax and, when
available, ShellCheck cover all three operator entry points. Exact commands and results are reported
with the change handoff rather than copied here as timeless claims.

#### Security and privacy impact

The design removes browser-to-workload access: Cloud Run keeps internal-and-load-balancer ingress,
disabled default URLs, no anonymous invoker, and only the IAP service agent as invoker. IAP provides
edge admission, while FastAPI still validates the signed assertion and authorizes every resource by
immutable Application Principal. Email remains admission/display metadata, never ownership. The
only initial IAP member is `vtalwar.w@comfforts.com`; viewer admission stays disabled. The OAuth
secret and all credentials are excluded from repository files, saved plans, state, workflows, and
qualification evidence.

#### Live acceptance result and remaining gate

The first reviewed live apply created only the dependency-safe subset of edge resources before
Google rejected both backend services because the configuration set `timeoutSec` on serverless NEG
backends. The corrected rerun reconciled that partial state, propagated the generated audience,
created the remaining edge, and reached owner browser verification. Google reported the managed
certificate `ACTIVE` before HTTPS serving had converged, causing a transient TLS handshake failure;
the operator procedure now retries the TLS/IAP challenge every 15 seconds for at most 30 minutes.

Owner login then exposed a frontend redirect defect: Nginx converted the canonical trailing-slash
redirect into an absolute URL using its internal `http://...:8080` listener. The frontend now emits
that redirect as a relative location, preserving the browser's public HTTPS origin and port.

The reviewed rerun for revision `3327a231fcc197d4a8032de7b8a30523fecc1eda` qualified the corrected
edge. Its secret-free evidence records an active certificate, HTTP-to-HTTPS redirect, exact frontend
and API routing, signed-identity boundary, denied anonymous and direct-origin access, successful
owner IAP access, authenticated unmatched-path 404, `credential_free` provider mode, and no
Terraform drift. This closes the private-edge operator gate.

EVAL-19/EVAL-20 integrated identity/isolation and deployed feature-parity journeys remain pending.
ADR-030 therefore remains Proposed and the assembled deployment is not yet described as the
qualified private-demo MVP. Viewer enablement, live providers, backup/recovery, HA, capacity/soak,
formal SLOs, incident response, and production readiness remain outside this slice.

#### Artifact paths

- Machine contract: `contracts/deployment/private-edge.v1.json`
- Infrastructure policy: `contracts/deployment/infrastructure-policy.v1.json`
- Terraform root: `infrastructure/terraform/environments/staging-edge/`
- Terraform module: `infrastructure/terraform/modules/private_edge/`
- Operator procedures: `infrastructure/terraform/scripts/private-edge-up.sh`,
  `infrastructure/terraform/scripts/private-edge-down.sh`, and
  `infrastructure/terraform/scripts/configure-private-edge.sh`
- Tests: `backend/tests/test_private_edge.py` and
  `backend/tests/test_staging_infrastructure.py`
- Qualified live evidence:
  `backend/artifacts/release/deployment/private-edge-3327a231fcc197d4a8032de7b8a30523fecc1eda.v1.json`

### M11 private-demo qualification report

Status: qualified owner-only credential-free private-demo MVP | 2026-11-12

#### Scope and authority

This report records the final assembled private-demo qualification slice for M11 under PR-017;
QR-003, QR-005, QR-007, QR-010, QR-013, QR-014, and QR-015; EVAL-19 and EVAL-20;
accepted ADR-019, ADR-029, and ADR-030. It qualifies only the owner-operated deployment
at `https://apps.comfforts.com/finance_assistant` in `credential_free` provider and model modes.
It does not enable viewers, live providers, broader provider rights, or production-hardening claims.

#### Implemented qualification boundary

- `contracts/deployment/private-demo-qualification.v1.json` defines the exact owner, target,
  provider boundary, prerequisite evidence, live product journeys, synthetic-data cleanup, deferred
  hardening work, and revision-scoped evidence path.
- `infrastructure/terraform/scripts/qualify-private-demo.sh` is the reviewed operator entry point.
  From clean merged `main`, it performs read-only checks of the deployed image digests, private Cloud
  Run origins, IAP-only invocation, owner-only edge admission, active certificate, and
  `credential_free` workload configuration. It makes no infrastructure, IAM, DNS, secret, or
  provider-mode change.
- `frontend/playwright.deployment.config.ts` runs one headed Chrome worker against the public HTTPS
  origin without a development web server. The operator completes Google/IAP authentication in the
  temporary browser context; the repository never receives a password, MFA code, cookie, token, or
  persistent authentication state. Playwright tracing is disabled to avoid retaining authenticated
  request metadata, and screenshots are disabled to avoid retaining identity or application data.
- `frontend/e2e/deployment/private-demo.spec.ts` verifies the owner IAP identity, managed readiness,
  active Finance/Tax aliases, Assistant execution and SSE replay, Portfolio import and Snapshot,
  credential-free Market provenance, Goal projection, History archive/view/delete, Inspector event
  reconciliation and reconnect, and serious/critical accessibility findings on critical views.
  It uses the repository's safe synthetic Portfolio fixture and deletes only Sessions created by the
  qualification before a passing result.
- The default Playwright suite excludes `e2e/deployment/`, so CI and local deterministic tests never
  contact the live deployment or wait for human authentication. `make qualify-private-demo` is the
  explicit live entry point.

#### Evidence and acceptance semantics

The live run aggregates and hashes the already-qualified runtime lifecycle, application workload,
shared-knowledge release, Qdrant runtime-key rotation, and private-edge evidence. A successful run
writes only
`backend/artifacts/release/deployment/private-demo-<merged-main-revision>.v1.json`. The record
contains the deployed image references, result labels, limitations, and prerequisite evidence
hashes; it contains no application values, imported positions, prompts, responses, secret payloads,
tokens, cookies, or browser authentication state.

The operator ran `make qualify-private-demo` from clean merged `main` revision
`e66751dc36ed1cd342b0480248ce772c64896834`. The owner completed IAP authentication; every contracted
journey and final boundary readback passed; qualification-created Sessions were removed; and the
generated record contains no secret payload, browser authentication state, or application values.
EVAL-20's private-demo horizon is therefore qualified and ADR-030 is Accepted for this bounded MVP.

#### Security, privacy, and limitations

The qualification rechecks the deployed boundary but does not replace the complete deterministic
two-Principal negative matrix in EVAL-19. That matrix remains prerequisite evidence because viewer
admission is intentionally disabled for this owner-only run. The live journey creates no provider
credential and calls no live OpenAI, market, or news provider. Backup/PITR, HA, disaster recovery,
load/soak, formal SLO/alert and incident rehearsals, full rollback qualification, viewer admission,
and authenticated public-member access remain deferred. Acceptance is not a production-readiness,
general-public-access, viewer-admission, or live-provider-rights claim.

#### Artifact paths

- Machine contract: `contracts/deployment/private-demo-qualification.v1.json`
- Operator entry point: `infrastructure/terraform/scripts/qualify-private-demo.sh`
- Browser configuration: `frontend/playwright.deployment.config.ts`
- Browser journey: `frontend/e2e/deployment/private-demo.spec.ts`
- Contract tests: `backend/tests/test_private_demo_qualification.py`
- Qualified live evidence:
  `backend/artifacts/release/deployment/private-demo-e66751dc36ed1cd342b0480248ce772c64896834.v1.json`

### M11 live-provider activation report

Status: qualified owner-only live-provider deployment | 2026-11-13

#### Scope and authority

This report records the owner-only live-provider implementation slice for M11 under PR-004,
PR-006, PR-014, and PR-017; QR-005, QR-007, QR-010–QR-012, QR-014, and QR-015; EVAL-17 and
EVAL-20; and accepted ADR-023–ADR-026 and ADR-030. It does not broaden IAP admission, viewer rights,
Massive redistribution rights, or public availability. The merged-main activation operator has now
qualified the separately approved owner-only live posture; `credential_free` remains the default
and explicit rollback target.

#### Approved account and runtime boundary

- OpenAI uses the existing `openai_live` adapter with `gpt-6.1-sol`. The owner approved real
  application prompts, retrieved Finance/Tax context, and authorized Portfolio/Goal facts under the
  selected API project's current data-control and retention posture. Requests remain stateless with
  `store=False`; no vendor tool is enabled. The Run budget is ten model calls and the deadline is
  180 seconds.
- Massive uses Stocks Basic for the subscribing owner's personal use only. Viewer display,
  redistribution, and durable deployed provider caching are disabled. The selected application
  limits are five requests per operation and five requests per minute.
- Tavily uses Researcher with pay-as-you-go disabled. Only minimized public finance-news queries may
  leave the backend; personal Portfolio, Goal, transaction, tax, or raw prompt context is forbidden.
  The plan currently includes 1,000 credits per month; the application budget is five requests per
  Run and ten requests per minute. Only attributed links and bounded snippets are displayed, and no
  durable Tavily cache is enabled.
- The OpenAI API project must have a USD 20 monthly hard limit. This is an owner-attested provider-
  account control. The existing USD 100 GCP budget is separate, and the application has no approved
  monetary-cost calculator.
- Viewer admission and viewer live-provider use remain disabled. Credential-free mode remains the
  Terraform default and explicit rollback target.

The machine authority is `contracts/providers/live-mode.v1.json`. It intentionally introduces no
new application `AIFA_*` setting name and preserves the current OpenAI routing, specialist
generation, synthesis, and measured RunEvent token-usage behavior.

#### Implementation

- `infrastructure/terraform/environments/staging/` conditionally owns three user-managed,
  `us-west1` Secret Manager resources and grants only the runtime service account access. Terraform
  never owns a provider-key payload.
- `infrastructure/terraform/environments/staging-workloads/` selects the complete live bundle,
  exact rights labels and budgets, and enabled positive numeric secret versions. Credential-free is
  the default, and no Alpha Vantage secret is deployed.
- `infrastructure/terraform/scripts/configure-live-providers.sh` is the reviewed human-in-the-loop
  activation/rollback wizard. The activation path confirms provider rights and the OpenAI spend
  control, creates metadata, sends the owner to Secret Manager for payload entry, applies the
  workload, rechecks private-origin and configuration controls, guides browser qualification, sets
  non-secret GitHub plan selectors, and writes secret-free evidence. The rollback path first moves
  the workload to credential-free mode, then removes the now-unused provider secrets.
- `make live-providers-staging-up` and `make live-providers-staging-down` are the operator entry
  points. Activation also requires both GitHub image selectors to resolve to the current merged-main
  SHA in Artifact Registry. The Terraform GitHub workflow consumes the same non-secret mode and
  numeric-version selectors, so later plans reproduce the active posture.
- Readiness now includes the model provider and fails when `openai_live` lacks a credential, terms
  approval, or request budget. It does not call the external provider from a health endpoint.

#### Verification and evidence state

Repository verification covers Terraform formatting/validation, credential-free defaults,
conditional secret metadata and runtime-only access, numeric version pinning, exact live settings,
operator payload non-readback, rollback ordering, health behavior, and existing infrastructure
controls. Deterministic CI still uses fake adapters and requires no paid credential.

The implementation verification run completed with:

- `terraform fmt -check -recursive infrastructure/terraform` — passed;
- `terraform validate` in `bootstrap`, `shared`, `environments/staging`,
  `environments/staging-workloads`, and `environments/staging-edge` — all five passed;
- `bash -n infrastructure/terraform/scripts/*.sh` — passed;
- `cd backend && .venv/bin/ruff format --check . && .venv/bin/ruff check . &&
  .venv/bin/mypy` — 181 files formatted, lint passed, and 169 source files passed mypy;
- `cd backend && .venv/bin/pytest -q` — 467 passed, 8 skipped, and 4 deliberately deselected.

`shellcheck` was unavailable locally, so Bash syntax plus repository contract tests are the local
shell gates; the pinned GitHub workflows remain the authoritative remote security/CI qualification.

The owner ran `make live-providers-staging-up` from clean merged `main` revision
`9f9c9c88b15139ebb19ed93dd76f8510ea5f9b20`. The operator recorded the OpenAI `Build` usage tier and
owner attestation of the USD 20 provider-side hard limit, selected positive numeric versions for all
three provider secrets, passed exact Cloud Run and owner-only IAP readback, and rechecked readiness
and direct-origin denial. The owner-observed journeys recorded measured OpenAI token usage, Massive
live provenance with end-of-day labeling, and Tavily links/attribution. The resulting evidence is
`backend/artifacts/providers/deployment/live-mode-9f9c9c88b15139ebb19ed93dd76f8510ea5f9b20.v1.json`.
It records only numeric secret versions, result labels, and the approved account boundary; it
contains no key, prompt, provider response, Portfolio value, or browser authentication state.

Repository reconciliation completed with:

- `cd backend && .venv/bin/ruff format --check .` — 181 files already formatted;
- `cd backend && .venv/bin/ruff check .` — passed;
- `cd backend && .venv/bin/mypy` — no issues in 169 source files;
- `cd backend && .venv/bin/pytest -q` — 468 passed, 8 skipped, and 4 deliberately deselected;
- `jq -e` parsing for the live-mode, managed-state, infrastructure-policy, and generated evidence
  contracts — passed; and
- `git diff --check` — passed.

#### Security, privacy, and limitations

The qualified posture adds no credential to GitHub, Terraform variables/state, repository files,
or ordinary operator output. Provider secrets are disposable with the demo runtime and must be
entered again after clean recreation. The selected Massive plan is not evidence of Business, viewer-display, or
redistribution rights. OpenAI provider-side spend enforcement may not equal application-observed
token cost, and monetary cost remains unavailable in RunEvents. This one owner-observed run does
not establish a latency, availability, quota-exhaustion, provider-data-quality, or production-
readiness guarantee. Viewer admission and viewer live-provider use remain disabled.

#### Artifact paths

- Machine contract: `contracts/providers/live-mode.v1.json`
- Activation/rollback operator: `infrastructure/terraform/scripts/configure-live-providers.sh`
- Contract tests: `backend/tests/test_live_provider_deployment.py`
- Qualified live evidence:
  `backend/artifacts/providers/deployment/live-mode-9f9c9c88b15139ebb19ed93dd76f8510ea5f9b20.v1.json`
