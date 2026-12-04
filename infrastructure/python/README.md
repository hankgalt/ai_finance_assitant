# Finance infrastructure Python package

This independently installable package owns Finance GCP project operations, credential-free
Terraform plan qualification, GCP project and Cloud Run target readback, and
fail-before-destruction guards. It also owns the Slice 4 Cloud Run attachment configuration,
all-or-none provider-readback adapter, and operator checks. It depends only on
infrastructure-specific libraries and never imports the FastAPI/LangGraph application package.

The package manages only the greenfield Finance Application State selected by M12. It does not
import, migrate, reconcile, destroy, or clean resources, Terraform state, Principals, data, OAuth,
DNS, or identifiers from the former M11 deployment. That historical deployment remains regression
input; any former-project operation remains gated by M14.

Application-owned Platform Integration Bundle validation and Application Handoff Request
construction remain under `backend/src/ai_finance_assistant/platform_integration/`. The two
packages exchange only bounded, versioned, non-secret documents under `contracts/deployment/`.

Before App Platform connection, `make enable-platform-connect` uses this package's project
lifecycle to inspect and, after separate approval, repair only Finance-owned prerequisites. The
required services include Resource Manager, Compute, IAM, Cloud Run, and Service Usage. The repair
materializes the exact project-number-derived Google-managed Cloud Run service identity when
absent, additively ensures its normal `roles/run.serviceAgent` project role, and requires fresh
project-policy readback. It does not attempt to describe that service agent through the IAM
service-account API because Google-managed service agents do not reside in the customer project
and cannot be accessed directly. App Platform remains responsible for Shared VPC association and
host/subnet grants; this package never performs those platform mutations.

`.env/.gcp.env` remains the only local source for the operator-selected GCP project, bootstrap
scope, billing account, bounded monthly-budget selection, and the global non-secret `FA_DEBUG`
operator preference. The top-level Makefile safely injects only that diagnostic preference into
infrastructure operator targets; it is not exported into verification or application test
processes, and an explicit process value overrides the file. `.env/.finance.env` now accepts only
allow-listed non-secret diagnostic/observability
overrides. Deployment stage, source/attachment revisions, immutable images, service identities,
database/Qdrant outputs, Platform inputs, migration readback, paths, and digests are derived or
generated into immutable operator records. Provider and model mode are fixed to `credential_free`
for the Slice 4 transaction. Slice 5 uses a separate immutable activation record for the
owner-only live-provider profile and proves restoration to credential-free; provider credentials
and every other secret payload remain outside both files and enter Secret Manager only through
that separately approved path.

Before starting Candidate or Release qualification, run
`make app-platform-candidate-preflight QUALIFICATION_KIND=candidate` for a pushed non-`main`
Candidate revision or use `QUALIFICATION_KIND=release` for an exact pushed `main` revision. The
read-only gate requires a clean worktree, exact `HEAD` at its configured upstream, working GitHub
CLI authentication, one active gcloud account, an active gcloud project equal to
`FA_GCP_PROJECT_ID`, working application-default credentials, and an exact project-number,
parent, billing, lifecycle, and service readback matching `.env/.gcp.env`, plus the exact Cloud Run
service-agent project-policy binding. It then runs the current M12 Terraform and two-attachment
contract gate. In normal mode, authenticated identities, billing details, tokens, and raw provider
output are not printed.

Candidate preflight is the first complete adopter of the repository error-handling and diagnostic
logging standard. Its project-file, Git, GitHub CLI, and gcloud adapters classify process/filesystem
outcomes and known exception types first, then use an `Exception` catch-all around the direct
external call so unforeseen software or dependency exceptions are classified at that boundary
rather than deferred to `main()`. They emit one secret-safe error record with an opaque diagnostic
ID and raise the package-wide
`UnexpectedInfrastructureError` with native exception chaining. The entry point prints that safe
ID without recording it again and returns exit code 1; expected operator refusals remain exit code
2 and are not recorded as unexpected. Normal mode omits exception messages and stacks. In an
isolated development terminal, `FA_DEBUG=1` or the direct CLI's `--debug` additionally prints
Python's original chained traceback and raw exception messages without sanitization. Debug mode may
therefore expose credentials, payloads, provider output, local values, and absolute paths; it must
not be enabled in production, shared terminals, retained CI output, or broadly accessible logs.
Interrupts retain native control flow. Project bootstrap/readback and attachment resolution now use
the same entry-point and gcloud-boundary interface; other operator entry points adopt it only when
their applicable boundaries are next changed.

For staging-only operator and Terraform debugging, use `QUALIFICATION_KIND=dirty` for both
preflight and intent creation. Dirty testing accepts `main` or any other branch with a clean or
modified worktree and records the exact local-source digest under
`.operator-records/staging/dirty/`. Each later operator step rechecks the immutable branch,
revision, clean posture, and digest. It grants no Candidate or Release authority, cannot satisfy an
M12 exit gate or Release predecessor, and cannot be promoted. Intent creation and preflight do not
require `HEAD` to equal its upstream. The GitHub source-image operation necessarily does, because
the trusted remote builder cannot read local commits or worktree changes; uncommitted
backend/frontend runtime changes are not present in those images.

`make app-platform-deployment-intent QUALIFICATION_KIND=candidate` first asks permission to inspect
the active `gcloud` account and exact project, then requires a second `y/yes` approval after it
displays the derived source, clean/dirty and pushed/unpushed posture, staging target, operation kind,
workload label,
project, attachment/predecessor revisions, credential-free posture, and complete attachment set.
Only then does it atomically create owner-private records under
`.operator-records/staging/candidate/<deployment-id>/`. Release intent uses
`QUALIFICATION_KIND=release`, requires exact pushed `main` plus a prior local Candidate transaction,
and writes under the separate `release` directory. Dirty intent writes under `dirty`, accepts any
branch and clean or modified source, binds its exact local snapshot, and is testing-only. M12
rejects production intent.

Each transaction has separate `records/`, `inputs/`, `terraform/bootstrap/`,
`terraform/delivery/`, `terraform/foundation/`, `terraform/attachments/`, `migration/`,
`knowledge/`, `attachments/`, `handoff/`, and `qualification/`
directories. JSON records and imported documents are mode 0600; directories are mode 0700. No
mutable `latest` pointer is authoritative. `finance-deployment-operator-records.v1` defines intent,
runtime-profile, application-validated Platform projection, provenance-verified image publication,
knowledge-release operation binding, generated attachment-resolution, bootstrap-backend selection,
resumable first-bootstrap local-apply checkpoint, validated-plan, exact apply-result, and bounded
Terraform-output shapes. It also closes the approved database-privilege operation, successful
grant/cleanup result, and bounded failed-migration attempt records. Binary saved plans and rendered
plan JSON are Terraform assets referenced
by digest, not record documents. Secret Manager resource IDs and positive numeric versions are
non-secret selectors required by the knowledge-release and attachment records and Terraform
`secret_key_ref`; key payloads never enter these documents. The attachment-resolution terminal
result omits even those selectors, and credential-free qualification writes its temporary variable
file explicitly at mode 0600.

`make app-platform-bundle-import` accepts only the deployment ID, external Platform Integration
Bundle path, and independently supplied bundle digest. Its operator wrapper application-validates
the bundle using Candidate, Release, or Candidate-compatible dirty-test policy derived from the
immutable Deployment Intent,
generates the deterministic Finance infrastructure projection in an owner-private temporary
directory, passes that internal path across the package seam, and always removes the temporary
artifact. Candidate permits candidate/unqualified Platform posture and records it exactly; Release
requires accepted/qualified posture. Infrastructure rechecks that policy before persistence. The
infrastructure CLI retains `--integration-input` as an internal package and test interface; it is
not a human operator input.

Terraform executes in four remote-state prefixes: `bootstrap`, `delivery`, `foundation`, and
`attachments`. The delivery layer must precede image publication because it owns the immutable
Finance registry; foundation consumes only digest-preserving image records. Every plan is rendered,
checked against the exact resource family, and bound by digest before a separate apply operation may
consume that saved plan without replanning. Plans may contain creates, no-ops, and narrowly
allow-listed in-place updates appropriate to that layer. A delete, replacement, update of an
identity/database/network/secret binding, unexpected resource type, or prohibited public/legacy
material fails policy review.

For bootstrap, delivery, foundation, or attachments, use
`make app-platform-layer-deploy DEPLOYMENT_ID=<id> TERRAFORM_LAYER=<layer>`. The package derives and
validates the complete stage posture, creates only missing input/plan/apply/output stages in order,
and returns `created`, `resumed`, or `unchanged`. Existing stages are skipped only after exact
intent, input, file-digest, policy, source-revision, apply, and output bindings pass. Partial assets
fail closed. Planning and exact-plan apply retain separate approvals inside the one operator
interface. Foundation also validates the transaction-bound image-publication record before it can
create or reuse input. Attachments require the complete foundation and exact attachment resolution,
then create and validate the complete `api`/`web` input through the same domain implementation as
the specialized attachment input tasks. The existing individual input, plan, apply, output, and
attachment-input Make tasks use the same idempotent implementation: they return `unchanged` for
exact completed evidence, create only an absent stage, and refuse a partial or mismatched stage
instead of overwriting it.

Bootstrap additionally inspects the exact Finance bucket and `bootstrap/default.tfstate` before
planning. With neither present, it records `local_create`, applies once to protected local state,
checkpoints the exact saved-plan/state lineage and serial, pushes that state to GCS, and requires
provider readback before recording success. With valid managed bootstrap state already present, a
new transaction records `remote_reuse` and plans directly against that state, so the bucket becomes
a no-op or a bounded in-place update instead of a duplicate create. A bucket without the exact
managed state object, an unexpected state resource family, or changed state identity fails closed.
The local checkpoint makes the narrow apply-to-state-push interruption resumable without applying
the saved plan twice.

Terraform failures always include the operation, exit code, and a bounded redacted provider
diagnostic. `FA_DEBUG` is the single global debug control for Finance infrastructure operator
flows. For persistent development troubleshooting, set `FA_DEBUG=1` in `.env/.gcp.env`; the
top-level Makefile injects it only into supported infrastructure operator recipes without shell
evaluation. It does not alter backend, frontend, or infrastructure test environments. An
explicitly exported value overrides the file, and direct Python CLIs accept `--debug`. Debug mode
adds redacted command, working-root, duration, output-size, and provider-error context:

```bash
make app-platform-layer-deploy \
  DEPLOYMENT_ID=<id> TERRAFORM_LAYER=<layer>
```

Debug output does not print process environments or Terraform stdout, and it redacts repository/home
paths, URL credentials, and credential-like assignments. Disable it for normal operator runs.

Image work has three explicit scopes. `make container-build` creates unpushed local development
images. `make source-images-create` derives the current clean pushed branch and exact `HEAD`, then
reuses, resumes, or—after `y/N` approval—dispatches the existing scanned and attested GitHub image
workflow. For a deployment, use
`make app-platform-source-images-create DEPLOYMENT_ID=<id>` instead: it additionally requires that
branch and revision to equal the immutable Deployment Intent. Both source-image tasks wait for an
exact successful publishing run in GHCR. After the `delivery` layer exists, run
`make app-platform-images-publish DEPLOYMENT_ID=<id>` (also exposed through the singular
`app-platform-image-publish` compatibility alias) to verify the source revision and branch
attestations, copy backend/frontend/proxy manifests by digest to the intent-selected Finance
Artifact Registry, read them back, and create the immutable publication record. No prior manual
`gcloud auth configure-docker` command is required. Only when at least one target manifest must be
copied, the task checks `${DOCKER_CONFIG:-$HOME/.docker}/config.json` for the exact regional
`gcloud` credential helper. An existing helper is reused without mutation; a missing helper is
shown to the operator, requires a separate `y/N` approval, is configured through the active gcloud
identity, and must pass file readback before publication continues. Source branch and revision are
never operator parameters. New single-manifest copies use Buildx carbon-copy mode and require the
revision tag itself plus the digest reference to resolve to the attested source digest. Tags
created by the earlier default Buildx behavior may be reused without retagging only when their
descriptor is an exact single-child index whose sole manifest is that attested digest and the
digest reference remains readable; multi-child, malformed, missing, or unrelated descriptors fail
closed. If the publication record already exists, the task presents a distinct
revalidation prompt, rereads both source attestations and all three Artifact Registry tags, and
returns `unchanged` without a copy, Docker-configuration change, or record write only when current
state exactly matches. Missing or conflicting recorded targets fail closed; replay never repairs or
replaces them.

After the Deployment Intent, Platform bundle import, and exact source-image workflow exist, the
operator may prepare every Finance-owned asset required for handoff through one shared surface:

```bash
make deploy-prepare-finance DEPLOYMENT_ID=<id>
```

The target invokes the existing interactive, resumable operations in their required order:
bootstrap, delivery, Artifact Registry authentication and digest-preserving image publication,
foundation, knowledge release, database privileges, schema migration, attachment resolution, the
complete `api`/`web` attachment layer, and all-or-none target readback. It stops before Application
Handoff Request creation and never calls App Platform registration or Candidate qualification.
Every existing approval remains authoritative. An exact rerun revalidates completed provider and
record evidence and returns `unchanged`; a missing stage resumes, while partial, stale, or
conflicting evidence fails closed. The complete Candidate wizard delegates this entire preparation
phase to the same Make target rather than maintaining a second sequence. All individual Make tasks
remain available for stepwise operation and troubleshooting.

The end-to-end Finance-owned preparation wizard composes those same surfaces without assuming an
App Platform operator identity:

```bash
make app-platform-candidate \
  QUALIFICATION_KIND=candidate \
  TARGET_ENVIRONMENT=staging \
  INTEGRATION_BUNDLE=/absolute/path/to/platform-integration-bundle.v3.json \
  INTEGRATION_BUNDLE_DIGEST=sha256:<64-lowercase-hex-characters>
```

The Platform-produced Integration Bundle and its independently returned digest are prerequisites.
The wizard runs Finance preflight, creates the immutable Deployment Intent, imports the bundle,
creates exact-source images, delegates Finance asset preparation once, and creates the Application
Handoff Request. It invokes no App Platform repository task and stops with the deployment, imported
bundle, and handoff-request paths. The operator must then switch manually to the App Platform
operator identity and repository for Platform-owned handoff compilation and registration.

Verify the complete Candidate registration in place, without copying Platform-owned artifacts or
writing a Finance record:

```bash
make app-platform-registration-verify \
  DEPLOYMENT_ID=<candidate-deployment-id> \
  APPS_PLATFORM_REPOSITORY=<absolute-app-platform-checkout>
```

This read-only qualification check binds the Finance request to the durable current handoff family,
registration record, compiled generation, provider readback, and stable active-generation pointer.
It is independent of owner bootstrap.

After App Platform registers the complete Candidate generation, bootstrap the initial owner with:

```bash
make bootstrap-owner DEPLOYMENT_ID=<candidate-deployment-id>
```

For a legacy Candidate whose completed immutable database-privilege operation predates the
owner-bootstrap schema-version read, first run:

```bash
make app-platform-owner-bootstrap-prerequisites DEPLOYMENT_ID=<candidate-deployment-id>
```

This is an append-only compatibility operation, not a new deployment. It displays the exact
read-only `schema_migrations` grant, asks separately before preparing and executing it, temporarily
uses the Data API and operator database identity, verifies the resulting least-privilege posture,
removes both temporary capabilities, and records a digest-linked amendment beside the original
unchanged privilege and migration results. New deployment transactions install the grant through
their ordinary approved `app-platform-migrate` execution, declare it in the migration readback,
and do not need this amendment.

This is an infrastructure operator, not the backend's local persistence CLI. It validates the
Candidate intent, active gcloud account, Platform Integration Bundle, exact foundation output,
backend image, and live `aifa-staging-bootstrap-owner` job. It does not consume or copy Platform
registration artifacts; registration verification is a separate Candidate-qualification check.
The job must use the dedicated
`finance-owner-bootstrap` service account, exact integration-bundle digest, and secret-backed
challenge resource path. The job definition contains no secret-version reference; at execution the
dedicated identity reads and integrity-checks the one operator-created Secret Manager version.
After explicit approval, the operator refuses any enabled residual challenge
version, sends one generated challenge to Secret Manager through gcloud stdin, starts the job, and
waits for its non-secret armed marker. It destroys the exact version before opening the Platform
logout/login URL and repeats cleanup on failed paths. The job uses deployed Cloud SQL through PSC;
the operator laptop never opens or writes a local SQLite database.

Success writes mode-0600 `qualification/owner-bootstrap.v1.json` bound to the source, project,
image/foundation, Platform Integration Bundle, Cloud Run execution, Principal ID, and bounded
database readback. It records no
challenge, secret value, assertion, issuer, subject, email, session material, or database
configuration. An exact local record returns `unchanged`; if only that local record was lost after
database consumption, the deployed job may recover the bounded durable result without rearming the
bootstrap marker. Candidate product qualification includes this record in its prior-evidence set.

After foundation and knowledge qualification, run the database stages separately and in order:

```bash
make app-platform-database-privileges DEPLOYMENT_ID=<id>
make app-platform-migrate DEPLOYMENT_ID=<id>
```

The wrapper requires repository `HEAD` and its configured upstream to equal the immutable
Deployment Intent revision. After knowledge release, only its generated
`backend/artifacts/knowledge/` changes may remain in the worktree; any implementation or other
untracked change fails before provider access. A source-changing remediation therefore requires a
new successor transaction rather than rebinding an older Candidate.

Attachment resolution accepts a newly published or explicitly reused knowledge result. Both modes
must bind the same stable knowledge-artifact digest across the private contract, operation, and
evidence. Reuse additionally requires a direct qualified publication source, its immutable contract
and evidence digests, complete prior release-key cleanup, and current live readback marked passed;
a reuse-of-reuse chain or digest mismatch fails before attachment input can be compiled.

The first task derives the Cloud SQL instance, database, and
migration/owner-bootstrap/runtime/retention identities
from exact foundation output and requires the active gcloud account frozen in the Deployment
Intent. The repository-level operator wrapper asks the application package to render the reviewed
base-grant SQL and a read-only verification script into owner-private temporary files, then passes
them across the package seam; infrastructure never imports or duplicates Finance database policy.
After two explicit approvals, the task writes immutable policy/operation evidence,
temporarily enables the Cloud SQL Data API, creates the exact operator IAM database identity with
`cloudsqlsuperuser`, then uses an IAM-authenticated read-only Data API query to prove the exact
`current_user` can use that role. It does not treat the Cloud SQL user-list role projection as
database authorization evidence. The task applies and verifies the role policy, then deletes that
identity and disables the Data API. Cleanup runs after success or failure and must pass fresh
provider readback.
A partial operation resumes by first removing only its transaction-bound temporary posture; an
exact completed operation returns `unchanged` only after cleanup is re-read.

Every run prints bounded phase messages. During development, set `FA_DEBUG=1` in `.env/.gcp.env`
and use `make app-platform-database-privileges DEPLOYMENT_ID=<id>` to add
provider-operation labels, exit codes, allow-listed provider error codes, response sizes/shapes,
and bounded verification-attempt results. Debug output never prints provider stdout/stderr, SQL
text, environment values, account identities, or secret payloads. The equivalent direct CLI flag
is `--debug`.

`app-platform-migrate` refuses to execute without the successful privilege-result record and binds
its digest into `migration/readback.v1.json`. It also refuses while an exact migration execution is
active. A successful exact readback is idempotent and returns `unchanged`; a failed retry records
only the exact execution name, bounded provider reason, integer task exit codes, source/image, and
timestamps under `migration/attempts/`. Migration also consumes the shared `FA_DEBUG` control and
reports its current phase, provider exit/output sizes, response shape, and allow-listed provider
error codes. Raw provider messages, logs, environments, DSNs, identities, SQL, and secret payloads
are neither persisted nor reflected. Failed attempts never create success evidence.

The shared diagnostics interface is being adopted incrementally as execution flows are changed.
Candidate preflight owns the first canonical unexpected-error presentation path; project
bootstrap/readback, attachment resolution, and complete-set Cloud Run target readback now use the
same error and provider-boundary interface. For those gcloud paths, normal mode keeps provider
failures bounded, while explicit development `FA_DEBUG=1` prints the original failed stderr (or
stdout when stderr is empty) between unsanitized debug markers before returning the same domain
refusal. Successful provider output is never reflected through that interface. Terraform/layer
deployment, database privileges, and database migration currently consume `FA_DEBUG` through their
existing redacted diagnostics; newly touched operator flows must use the shared interface rather
than define a component-specific debug environment variable or copy the preflight entry-point
policy.

Before attachment Terraform input is compiled, run
`make app-platform-attachment-resolution DEPLOYMENT_ID=<id>`. The resolver model-validates the
persisted migration readback and binds the digest of that exact stored JSON mapping. It does not
rehash Pydantic's normalized serialization, so equivalent timestamp rendering (for example
`+00:00` versus `Z`) cannot produce a false immutable-record disagreement. The command then checks
only the transaction-bound Qdrant runtime-secret version state and writes the resolution once. An
exact existing resolution is rederived with its original observation time and returns `unchanged`;
a conflicting record is never overwritten.

After Slice 4 producers populate an exact transaction, run
`make app-platform-attachment-input-check DEPLOYMENT_ID=<id>` to validate `.gcp.env`, intent,
runtime profile, generated values, Platform input, and migration readback after the shared
read-only `platform-connect-check` passes. Deterministic document validation itself makes no
provider mutation.
`make app-platform-attachments-readback DEPLOYMENT_ID=<id>` performs read-only `gcloud` service and
IAM reads and writes the canonical `attachments/readback.v1.json` only when both `api` and `web`
pass together. Service-level annotations are normalized from both the Cloud Run v2 `annotations`
shape and the Knative `metadata.annotations` shape emitted by `gcloud run services describe`; a
revision-template marker is rejected. Both targets must also retain internal-only ingress. On an
exact rerun the task rereads both targets, preserves the original observation time, and returns
`unchanged` only when the complete normalized provider posture still matches. It never overwrites
drift and reflects no provider values to the terminal. Neither command applies Terraform or
contacts App Platform.

After that readback succeeds, `make app-platform-handoff-create DEPLOYMENT_ID=<id>` resolves the
Candidate, Release, or dirty-test transaction and every handoff input without additional paths or
digests. It
compiles the expected request privately and displays the exact local intent and Platform posture
before asking `y/N` permission to create
`handoff/application-handoff-request.v1.json`. An identical rerun reports `unchanged` without
rewriting or prompting; a conflicting existing request is never replaced. The complete Candidate
wizard calls this same Make target. Handoff creation is local and does not register or activate the
application.
