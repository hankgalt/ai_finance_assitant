---
status: superseded by ADR-031
---

# ADR-030: IAP-protected GCP private multi-user deployment

Superseded by ADR-031 only as the active external deployment direction. This record and its M11
qualification remain immutable historical truth.

The first accepted outcome of this decision is a private-demo MVP: the existing locally qualified
product is usable by the owner at the target URL with equivalent product capabilities. It is not a
production-readiness decision, availability commitment, disaster-recovery claim, or approval for
anonymous/general-public access. Controls needed to protect identity, Principal-owned data,
secrets, and the workload origin remain mandatory even for the demo.

Deploy the Finance Assistant as an internet-routable but non-public application at
`https://apps.comfforts.com/finance_assistant`, with Google Cloud as the target platform and Google
Identity-Aware Proxy as the only browser authentication flow. IAP admits only the owner and
explicitly approved Google Workspace or consumer Google accounts. FastAPI independently validates
the signed IAP assertion, maps its issuer and subject to an immutable Application Principal, and
authorizes every Session, Portfolio, Snapshot, Goal, Run, stream, History record, and Inspector view
against that Principal. Email is admission and display metadata, not a resource-ownership key.
Anonymous access, trusting unsigned IAP headers, frontend-only authorization, and adding a second
`@react-oauth/google` login to this application are rejected because they either weaken the boundary
or create competing identities.

The application-access decisions are approved as follows. The initial owner admission email is
`vtalwar.w@comfforts.com`; additional consumer-Google viewers are admitted only by explicit
allow-list. Owner and viewer Principals may read and mutate only their own product resources. Only
the owner role may invoke application administrative operations. A disabled Principal has no
application access. Removing the edge IAP grant blocks a viewer at the edge; setting the application
Principal to disabled is enforced at the next HTTP request or SSE reconnect. Revocation does not
cancel a request already executing, reassign data, or silently delete retained data. Live-provider
use by viewers stays denied until role-specific rights are approved under ADRs 024–026.

The application remains available locally through a separately configured, explicitly labeled
loopback-development Principal (`urn:ai-finance-assistant:identity:loopback-development`, subject
`owner`, display email `local-owner@example.invalid`, owner role). Local and deployed navigation
both use `/finance_assistant`. The deployed application store starts empty; existing local product
data is not copied to the owner Principal, and current RAG collections are transferred by the
separate knowledge-release workflow. The deployed path is served through an HTTPS load balancer
with HTTP redirect, IAP, and
no direct workload bypass. Application workloads are stateless with respect to authoritative user
state; managed persistence, deployed Qdrant, response-cache topology, encryption, region, and cost
controls must be selected and the MVP identity, migration, readiness, and destroy/recreate paths
must be qualified before this ADR can be accepted. Backup/PITR, HA, disaster recovery, load/soak,
formal SLO/alert rehearsal, and production capacity qualification are deferred hardening work and
cannot be inferred from MVP acceptance. Finance and Tax collections continue to be built, evaluated, and activated by the
offline knowledge workflow rather than application startup. Provider access remains governed by
ADRs 024–026 and must be entitlement-aware for each Application Principal; this deployment decision
does not create display, caching, or redistribution rights.

The load balancer maps the exact `/finance_assistant` path and its descendants to a dedicated
IAP-protected backend policy. API requests remove only that public base-path prefix before reaching
FastAPI's `/api` origin contract; frontend paths are not rewritten. Unmatched paths fail closed. A
future application on another path must
use its own backend and authentication decision and cannot infer or reuse the Finance Assistant
Principal. Because paths on one hostname share a browser origin, such an application also shares a
browser trust boundary unless it moves to a separate hostname; that future application is outside
M11.

The repository implementation uses separate IAP-enabled frontend and backend backend services so
the API routes can derive the signed-assertion audience from the backend service's immutable
generated identifier. Before that identifier exists, workloads retain a deliberately invalid
fail-closed audience. Only the Google-managed IAP service agent receives Cloud Run invocation; the
workloads retain internal-and-load-balancer ingress with their default URLs disabled. The OAuth
client secret is entered directly into the dedicated regional Secret Manager secret and consumed by
Terraform through an ephemeral/write-only value. It must not appear in repository files, ordinary
Terraform variables, saved plans, state, workflow configuration, evidence, or operator logs. The
external address and edge are applied before the owner creates the registrar record. The reviewed
live edge now qualifies IAP, origin denial, routing, TLS, owner admission, unmatched-path denial,
and drift. The assembled owner browser/API/SSE qualification for merged revision
`e66751dc36ed1cd342b0480248ce772c64896834` subsequently passed the critical deployed product
journeys, final identity and boundary readback, accessibility checks, and qualification-created
Session cleanup. Its secret-free evidence is
`backend/artifacts/release/deployment/private-demo-e66751dc36ed1cd342b0480248ce772c64896834.v1.json`.
ADR-030 is therefore Accepted only for the owner-only `credential_free` private-demo MVP.

The owner has separately approved a reversible live-provider posture for the same owner-only edge:
OpenAI `gpt-6.1-sol`, Massive Stocks Basic personal use, and Tavily Researcher. Viewer admission and
viewer provider use remain disabled; Massive output must not be shown to another person under the
selected individual plan. The deployed durable provider cache stays disabled, while the existing
bounded process-local adapter caches remain unchanged. OpenAI may receive real application prompts,
retrieved Finance/Tax context, and authorized Portfolio/Goal facts under the accepted account data
posture; Responses storage remains disabled. Per-Run/request limits are ten model calls, five market
calls, five news calls, a five-per-minute Massive limit, and a 180-second Run deadline. A USD 20
monthly OpenAI hard limit is an owner-attested provider-account control, not an application
currency-cost calculator or GCP budget. Numeric-version Secret Manager injection, activation,
readback, evidence, and credential-free rollback are implemented. The merged-main operator run for
revision `9f9c9c88b15139ebb19ed93dd76f8510ea5f9b20` qualified that bounded owner-only live posture with
OpenAI measured usage, Massive provenance, Tavily attribution, readiness, and direct-origin denial.
This result does not broaden viewer admission, Massive display/redistribution rights, ADR-030's
accepted MVP scope, or production-readiness claims.

The corrected owner-approved MVP managed-state target uses single-zone Cloud SQL for PostgreSQL 17
Enterprise in `us-west1` on `db-g1-small` with the service-minimum 10 GiB SSD. It holds distinct
application, LangGraph checkpoint, and purgeable provider-cache boundaries; local development
continues to use SQLite. The deployed response cache is disabled and no managed Redis service is
provisioned. Each created demo store starts empty. Destroying the demo runtime intentionally
discards its Principal-owned application data; no local data migration, backup, PITR, RPO, or RTO
guarantee is part of the MVP. Session/Run/checkpoint and RunEvent retention remains 30 days while an
instance exists, saved Portfolio and Snapshot retention remains 365 days while an instance exists,
and provider observations require provider-specific approved rights and TTLs. Google-managed
encryption and standard Secret Manager with user-managed replication restricted to `us-west1` are
selected initially; CMEK is not selected. Cloud Run receives the Qdrant runtime key through native
environment injection pinned to a positive numeric secret version, never `latest`. Terraform owns
only secret metadata and IAM. A clean runtime destroy removes the secret and its versions, so the
owner enters the value directly in Secret Manager again on recreation. This replaces the earlier
regional-secret proposal because Cloud Run cannot natively inject regional secrets; adding an
application-side secret client was rejected as unnecessary private-demo complexity.

The demo runtime is created and destroyed on demand through reviewed Terraform workflows rather
than kept live continuously. The reproducibility foundation needed to recreate it—protected
Terraform state, immutable images, short-lived delivery identity, non-secret configuration, and
the private VPC, allocated internal range, and Service Networking connection—may remain. [Google
Cloud can retain deleted Cloud SQL producer networking for up to four
days](https://docs.cloud.google.com/vpc/docs/configure-private-services-access); teardown therefore accepts only
that exact three-resource networking residue after independently confirming that Cloud SQL and all
other staging runtime resources are absent. The lifecycle contract must make data loss explicit
before destroy and prove clean recreation, schema migration, readiness, and application smoke. The
previously provisioned
`db-f1-micro`, backup, and PITR settings remain truthful historical staging evidence; they are not
the corrected MVP target and do not make recovery qualification an MVP gate.

Staging and the protected demo share project `comfforts-369117` as an accepted private-demo
limitation, but use separate Terraform state, workload identities, secrets, database roles, and
synthetic data; restore qualification uses an ephemeral database instance. The public GitHub Pro
repository `hankgalt/ai_finance_assitant` has `hankgalt` as its sole deployment approver. Self-review
therefore remains permitted and is recorded as a single-operator control rather than independent
review. The combined soft monthly budget is USD 100 with 50%, 80%, and 100% alerts; it is not a hard
spending cap.

The selected Qdrant Free cluster `finance-assistant-demo` is a single-node GCP service in
`us-central1`, because the free tier did not offer `us-west1`. This cross-region, no-SLA topology is
an explicit private-demo exception. It stores only shared immutable knowledge collections and never
Application-Principal-owned data. Its runtime key and offline release key remain separate secrets.
Broader availability or regional-residency claims require a paid topology or a separately approved
decision.

Terraform owns reproducible GCP resources, while GitHub Actions uses short-lived Workload Identity
Federation rather than stored service-account keys for validated plan, build, and approval-gated
deployment workflows. DNS changes at the external registrar may remain a documented operator step.
Implementation assets and evidence are organized under durable identity/access, persistence,
knowledge, infrastructure, observability, quality, and release ownership in accordance with
ADR-029; `M11` appears only in planning and historical delivery evidence. Acceptance for the
private-demo MVP required cross-Principal denial across every product experience, IAP-bypass and
direct-origin resistance, clean empty-store creation, schema migration, retention/deletion while
deployed, active-collection readiness, provider gates, destroy/recreate, and local-feature-parity
smoke at the protected URL. The deterministic EVAL-19 matrix and reviewed EVAL-20 live evidence
satisfy those bounded gates. Backup/restore, PITR,
application/infrastructure/collection rollback rehearsal, capacity/soak, production monitoring,
and disaster recovery remain explicit post-MVP hardening gates for any later production-readiness
claim.

The selected deployment inputs are GCP project `comfforts-369117` (project number
`730340912967`) in the `comfforts.com` organization, region `us-west1`, a single-region/low-traffic
posture, and the owner-approved managed-state contract in
`contracts/deployment/managed-state.v1.json`. Secret values are entered directly in Google
Secret Manager and never committed or passed as Terraform variables. The owner retains Squarespace
DNS control and will add the reviewed record after a load-balancer address exists. These selections
do not authorize infrastructure provisioning in the application-access slice.
