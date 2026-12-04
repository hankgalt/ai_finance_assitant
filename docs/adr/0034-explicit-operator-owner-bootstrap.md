---
status: accepted
---

# ADR-034: Bootstrap the initial owner through an operator-armed Platform login

For greenfield App Platform Application State, create the initial Finance owner only after the
candidate route is registered. The public operator interface is
`make bootstrap-owner DEPLOYMENT_ID=<candidate-deployment-id>`. It resolves the exact source,
project, Platform Integration Bundle, applied foundation, backend image, and bootstrap job from one
immutable Candidate transaction. It refuses a dirty or Release transaction, a different active
gcloud account, a mismatched image or job, or an already enabled challenge-secret version. Exact
registration verification is an independent Candidate-qualification gate and is not an input to
the one-time owner lifecycle.

The operator laptop cannot reach the PSC-only Cloud SQL database and must not fall back to local
SQLite. Finance therefore provisions a dedicated `aifa-staging-bootstrap-owner` Cloud Run job on
the same Shared VPC and Cloud SQL Auth Proxy path as the deployed application. The job has its own
`finance-owner-bootstrap` service account, Cloud SQL IAM database user, and grants limited to the
two Principal-bootstrap tables plus read-only schema-version inspection of `schema_migrations`.
It has no mutation privilege on `schema_migrations`. Only that identity may read the
`finance-staging-owner-bootstrap-challenge` secret; the ordinary backend identity cannot. The
local operator adds one temporary secret version through gcloud stdin, starts the exact
source-image-bound job, and waits for its non-secret armed marker. Finance destroys that exact
secret version before opening the browser and also attempts destruction on every failed path. The
job definition contains only the exact non-secret Secret Manager resource path and therefore does
not require a version to exist when Terraform creates the Cloud Run job. At execution, the job
uses its dedicated service-account Application Default Credentials to access `latest`, verifies
the Secret Manager CRC32C response, constrains the challenge format, and never logs or records the
payload. Execution is permitted only when operator readback proves that no enabled version existed
before the operator created the single transaction version.

The schema-version read is installed by the normal approved migration job for every new deployment
transaction and declared in its immutable migration readback. A completed legacy transaction whose
immutable migration readback predates that proof is not rewritten and does not require a replacement
Deployment Intent. Instead, an explicit
`app-platform-owner-bootstrap-prerequisites` operation presents the exact additive `SELECT` grant,
requires separate operator approvals, temporarily enables the same bounded Data API and operator
database identity used by the base privilege workflow, verifies both positive and negative grants,
removes the temporary capability, and appends digest-linked amendment evidence beneath that
deployment. Owner bootstrap accepts either a current migration readback that declares this grant or
a legacy migration readback plus the verified amendment result.

After the job has written the short-lived, one-use challenge to deployed Cloud SQL, the operator
opens an App Platform logout journey whose validated return path is the Finance bootstrap route.
The intended owner then completes App Platform login. Finance independently verifies the
application-bound assertion and atomically stores its issuer and subject as the immutable owner
identity while consuming the challenge and durable bootstrap marker. The in-network job polls the
same database and emits only bounded result fields; the local operator binds those fields and the
exact Finance execution, source, integration-bundle, and foundation digests into mode-0600
`qualification/owner-bootstrap.v1.json` evidence. The challenge, assertion, issuer, subject,
email, session material, database configuration, and secret version payload are not recorded.

The operator does not configure an owner subject or email, and Finance does not call a Platform
identity-lookup API. The expected issuer, audience, and JWKS URI remain bundle-derived trust
configuration; the presented issuer and subject arrive only through the verified assertion. Email
is optional display metadata. The durable database record links the resulting Principal to its
consumption time, `app_platform_authenticated_login` method, exact integration-bundle digest, and
identity-contract version. The operator record binds the Finance deployment and job execution,
records only whether display email exists, and proves that the challenge version was destroyed. It
does not bind the durable owner to a transient Platform generation, copy current Platform
Membership, retain the assertion, or store OAuth/session material.

The Application Handoff Request therefore precedes owner bootstrap and excludes bootstrap state.
Candidate Qualification cannot pass until the deployed job and browser ceremony complete, the
immutable owner-bootstrap evidence is included in the prior-evidence set, and subsequent
restricted-route requests resolve the same owner. App Platform registration verification
separately proves the Candidate route and complete attachment generation without becoming an
owner-bootstrap prerequisite. An exact bootstrap rerun returns existing local evidence;
if the local record was lost after database consumption, the in-network job may recover bounded
durable readback without rearming ownership. Ordinary application requests remain resolution-only:
only the exact bootstrap route with an unexpired operator-created challenge can create the initial
owner. Replay, a wrong or expired challenge, a populated store, a consumed marker, incompatible
schema, invalid assertion, collision, residual enabled secret version, or failed readback refuses
without reopening ownership.

This supersedes ADR-032's request-driven bootstrap lifecycle and ADR-034's earlier pre-handoff
configuration-driven form while preserving their Platform Identity and Finance authorization
boundary. The earlier form was rejected because App Platform cannot deliver an application-bound
assertion before registration, and operator-entered subjects bypass the deliberate authenticated
Visitor ceremony. Later `principal-add` administration remains separate unscheduled backlog work.
