---
status: accepted
---

# ADR-034: Bootstrap the initial owner as a standalone application operation

For greenfield App Platform Application State, create the initial Finance owner only after the
Finance backend, migrated PostgreSQL database, and registered route are live. The public operator
interface is `make bootstrap-owner`. It has no Deployment Intent, deployment ID, candidate source,
App Platform repository, registration-output, foundation-output, migration-record, or earlier
operator-record input. Registration verification remains a separate Candidate-qualification gate.

The operation reads the exact Finance project and project number from `.env/.gcp.env`, verifies the
active gcloud identity, and reads the live `finance-backend` service in `us-west1`. The backend must
use the expected Finance runtime identity, PostgreSQL schema v6, App Platform identity mode, and
staging issuer. It reads no Platform Integration Bundle, registration output, legacy bootstrap job,
or deployment record.

After displaying the exact project, backend revision, active account, database, and temporary
capability, the operator requires approval. It reuses an enabled Cloud SQL Data API path or enables
it when absent, and reuses the active gcloud account's exact `CLOUD_IAM_USER` or creates it with
`cloudsqlsuperuser` plus membership in the Finance migration role that owns the application tables.
It verifies the exact IAM identity and both memberships through the Data API; an existing exact
identity that lacks them is replaced within the approved operation. No service-account key, Cloud
Run job, Secret Manager secret/version, or durable bootstrap service account is created.

The application-owned SQL contract then reads schema v6, the singleton
`principal_bootstrap_state` row, and the Principal count. The migration already created the
singleton row with `owner_bootstrap_consumed = 0`; bootstrap must not insert or replace it. An
unused row and empty Principal store are the required initial posture. A consumed row with one
valid active owner is an idempotent unchanged result. A populated store, invalid consumed state,
incompatible schema, or another unexpired challenge fails closed.

After a second approval, the operator generates a short-lived challenge in memory and sends only
its SHA-256 digest and ten-minute expiry to one atomic database update, clearing the now-unused
legacy integration-bundle provenance field on the unconsumed singleton. It opens the App Platform
logout journey with the raw challenge only in the browser URL.
The intended owner completes App Platform login; Finance independently verifies the signed
application-bound assertion and the authenticated GET atomically stores its immutable issuer and
subject as an active owner Principal while consuming the singleton marker. The login return is the
explicit browser ceremony; there is no second confirmation form or application-cookie exchange.
The deployed backend advertises owner-bootstrap protocol version 2, which the operator must read
back before arming a challenge. The operator polls bounded database result fields every three
seconds, reports periodic progress, and stops when the ten-minute challenge expires. Production
startup disables query-bearing Uvicorn access logs; Finance's structured request log records only
the normalized path and bounded request metadata. The operation never records the challenge,
assertion, issuer, subject, email, session material, database configuration, or provider payload.

Every exit path clears the current attempt's unconsumed challenge digest, removes the temporary IAM
database user, and disables the Data API. Success writes owner-private standalone evidence beneath
`.operator-records/staging/owner-bootstrap/<operation-id>/`: an immutable approval record, a
digest-linked cleanup record on every verified-cleanup path, and on success a result containing the
Principal ID, role/status, consumption time, and verified cleanup claims. These records describe
the one-time application lifecycle;
they are not part of a deployment transaction or Application Handoff Request.

If either temporary prerequisite is already present, a later run displays that posture, obtains
approval, reuses the present capability, creates only a missing counterpart, re-verifies both
roles, and then executes the normal operation. Its final cleanup removes both prerequisites and
appends a digest-bound cleanup record to the current attempt. When a matching incomplete prior
owner-bootstrap approval exists, the verified cleanup also appends recovery evidence to that
attempt; prior ownership is useful provenance but is not a reuse precondition.

No Platform Integration Bundle digest, registration artifact, or prior deployment artifact is an
input or output. Bootstrap proves the live application posture and first-owner database invariant;
registration remains a separate qualification concern. A later backend deployment therefore does
not reopen or rebind initial ownership.

The durable Finance database state, not a local record, is the idempotency authority. If ownership
was already consumed, a later `make bootstrap-owner` obtains temporary read access, validates the
existing owner, records an unchanged observation, and performs no browser ceremony. If a failed
attempt armed but did not consume its own challenge, its guaranteed cleanup clears that challenge;
an unrelated unexpired challenge is never overwritten.

The durable foundation no longer provisions `finance-owner-bootstrap`, a bootstrap Cloud SQL IAM
user, `finance-staging-owner-bootstrap-challenge`, or `aifa-staging-bootstrap-owner`. The standalone
operator neither reads nor executes those existing r24 resources. They are residual managed
resources removed only by one exact successor-foundation retirement. The initial plan names all
eight legacy state addresses and requires separate approval; no resource creation may accompany
them. Before exact-plan apply, Finance temporarily enables the Cloud SQL Data API and creates the
active operator as an IAM database user with the cloud administrator, migration-owner, and legacy
role memberships. It refuses any object ownership or dependency in another database, revokes the
obsolete role's grants and database settings, proves no dependency remains, and removes the
temporary identity and Data API access before Terraform deletes the Cloud SQL IAM user. Apply
requires a second approval and state-absence readback. Because Terraform apply is not atomic, a
successor recovery plan may contain the exact identity-validated surviving subset after a partial
provider apply; unrelated deletion, creation, replacement, unsafe update, or identity drift still
fails closed. New projects and later deployments never repeat that transition.

Ordinary application requests remain resolution-only. Only the exact bootstrap route with an
unexpired operator-armed challenge can create the first owner. Later Principal administration is
separate backlog work. This supersedes ADR-032's request-driven lifecycle and ADR-034's earlier
deployment-bound Cloud Run job and privilege-amendment forms while preserving the Platform Identity
and Finance authorization boundary.
