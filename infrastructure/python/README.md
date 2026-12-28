# Finance infrastructure Python package

This independently installable package currently owns Finance GCP project operations,
credential-free Terraform plan qualification, GCP project and Cloud Run target readback, and
fail-before-destruction guards. It also owns the M12-W4 Cloud Run attachment configuration,
all-or-none provider-readback adapter, profile-selected Candidate/dirty qualification operator, and
operator checks. M12-W5 Stage 1 adds deployment-profile resolution, complete private live-provider
requirements validation, credential-free predecessor activation recording/validation, metadata-
only Secret Manager version checks, and one bounded private preflight result. Checkpoint 4 adds the
post-migration live-provider capability operator, provider-specific rights reconfirmation, exact
enabled-version verification, and immutable private non-payload activation evidence. It depends only on
infrastructure-specific libraries and never imports the FastAPI/LangGraph application package.
Attachment plan and provider readback require internal ingress, exact edge-caller IAM, and an
enabled provider-derived HTTPS `run.app` URI. The URI is necessary for Shared Edge resolution and
does not replace the ingress or IAM access boundary.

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
scope, billing account, and bounded monthly-budget selection. The ignored `.env/.operator.env`
holds shared operator preferences, including [`FA_DEBUG`](#terraform-failure-diagnostics) and
`MAX_REMOVALS`. `.env/.finance.env` accepts the
non-secret `AIFA_PROVIDER_MODE`/`AIFA_MODEL_MODE` selector pair, optional
`AIFA_MODEL_PROVIDER`/`AIFA_MODEL` overrides, an optional exact
`AIFA_PREDECESSOR_DEPLOYMENT_ID`, optional positive numeric existing provider-secret version
selectors, and allow-listed diagnostic/observability overrides. Process values may
override only the diagnostic settings; deployment selectors come from this file or the interactive
deployment-profile resolver. Deployment stage,
source/attachment revisions, immutable images, service identities,
database/Qdrant outputs, Platform inputs, migration readback, paths, and digests are derived or
generated into immutable operator records. M12-W5 Stage 1 now resolves provider and model mode
before profile-specific preflight, and Stage 3.1 consumes the newest approved compatible durable
result to create either a credential-free or live immutable intent/profile. Successful future live
qualification leaves `live` as the desired staging profile; credential-free restoration is not an
M12-W5 condition. Provider
credentials and every other secret payload remain outside both files and enter Secret Manager only
through the separately approved path.

### M12-W5 staged extension

M12-W5 extends the existing transaction in seven dependent, independently reviewable phases:
profile resolution followed by profile-aware preflight; immutable live intent/profile;
foundation-owned provider
secret metadata; a post-migration capability-activation operation; live-aware attachment
resolution/apply/readback; profile-aware Candidate qualification; and verified durable schema
reuse at the existing migration/evidence seam. The Platform bundle step and all unrelated
execution stages remain structurally unchanged. All seven phases are implemented and
deterministically tested on the M12-W5 work branch. The granular operator flow may continue
through bundle import, image preparation, foundation deployment, migration, capability activation,
attachment resolution/apply/readback, registration verification, and credential-free or live
qualification. This repository state does not itself satisfy the external live Candidate exit
gate.

Foundation now owns durable model, market, and news Secret Manager containers and their stable
non-secret metadata. Layer input derives the three IDs from the version-controlled live-provider
configuration for every new profile, and a live transaction additionally must match its immutable
preflight contract digest and IDs. The resources use the selected foundation region, durable
labels, deletion protection, and `prevent_destroy`; exact-plan and output policy reject incomplete
or payload/version-bearing metadata. Metadata validation treats GCP resource names containing the
intent-bound textual project ID or canonical numeric project number as the same exact project and
rejects every other project selector. This adds no provider-specific foundation prompt. The
implemented capability-activation operation pauses for direct Secret Manager payload entry only
when necessary. It first names the provider and requires approval to open that provider's exact GCP
Secret Manager versions page, then separately asks the operator to continue after creating an
enabled version. It verifies the resulting exact positive version without reading its payload,
separately reconfirms OpenAI, market, and Tavily rights and limits, displays a terminal-safe
projection of its complete private record, and writes it after approval before attachment
resolution. Account references, Secret Manager IDs, exact console URLs, and exact numeric selectors
remain redacted in terminal output.
Metadata discovery uses only `gcloud secrets versions list SECRET` and
`gcloud secrets versions describe VERSION --secret=SECRET`; it never invokes version access.
Exact replay redescribes the three
versions and returns unchanged; credential-free intent skips without provider access. Attachments
own only the selected release's runtime settings, exact secret-version references, and runtime
access grants. Fresh readback verifies both Cloud Run targets and every provider-secret IAM policy.
A credential-free attachment may therefore remove runtime bindings without deleting the durable
capability.

Before starting Candidate or Release qualification, run the shared preflight. Make accepts no
provider-mode or model-mode parameter. Deployment execution reads optional `AIFA_PROVIDER_MODE` and
`AIFA_MODEL_MODE` selectors from `.env/.finance.env`, then interactively resolves missing selectors:

```bash
make app-platform-candidate-preflight \
  QUALIFICATION_KIND=candidate
```

After the direct command displays the complete resolved profile and a terminal-safe review
projection, it asks whether to preserve that successful result as owner-private history. The
projection shows whether provider accounts and secret selectors are configured, but redacts
provider account references, Secret Manager IDs, and exact numeric selectors. The complete private
record retains those protected metadata values for deterministic Stage 3.1 consumption.
Approval creates a new
mode-0600
`.operator-records/staging/preflight/<qualification-kind>/<run-id>/records/preflight-result.json`;
declining leaves no preflight-history record and does not turn successful preflight checks into a
failure. Historical activation normalization, when needed, remains an independent immutable
transaction record. The
complete Candidate wizard inherits approval to preserve this record and therefore does not repeat
that prompt. No temporary result copy, `PREFLIGHT_RESULT_FILE`, or result-path operator input
exists. `app-platform-deployment-intent` discovers the unique newest canonical durable record for
the requested qualification kind by embedded `resolved_at`, validates the current source/snapshot,
project, and kind without falling back to an older record, displays the same terminal-safe review
projection, and asks whether to use that exact digest. It then stores a canonical copy at
`inputs/preflight-result.json` in the immutable transaction.

Only an empty/negative live-mode prompt answer selects `credential_free`. After a positive live
answer, an empty response to `Select live model mode (openai_live)` accepts that displayed default;
a non-empty unsupported mode or other missing live input is an error. Use
`QUALIFICATION_KIND=release` only for an exact pushed `main`
revision. The externally read-only gate requires a clean worktree, exact `HEAD` at its configured upstream,
working GitHub
CLI authentication, one active gcloud account, an active gcloud project equal to
`FA_GCP_PROJECT_ID`, working application-default credentials, and an exact project-number,
parent, billing, lifecycle, and service readback matching `.env/.gcp.env`, plus the exact Cloud Run
service-agent project-policy binding. It then runs the current M12 Terraform and two-attachment
contract gate. In normal mode, authenticated identities, billing details, tokens, and raw provider
output are not printed.

For `live`, Stage 1 reads the version-controlled
`contracts/deployment/live-provider-configuration.v1.json` baseline. That configuration-only
contract contains the selected OpenAI/Massive/Tavily profile, active provider-policy binding,
owner-only constraints, workload budgets/rates/deadline, cost ceilings, and stable secret IDs. Its
extraction provenance explicitly inherits neither historical qualification nor historical cloud
state. It owns neither target environment nor secret replication placement. Optional
`AIFA_MODEL_PROVIDER`, `AIFA_MODEL_MODE`, and `AIFA_MODEL` values from `.env/.finance.env` override
the baseline selection before validation and review. The operator must confirm current accounts,
terms, rights, policies, budgets, and cost limits during every live preflight. Select the modes in
`.env/.finance.env` and add model overrides only when needed:

```dotenv
AIFA_PROVIDER_MODE=live
AIFA_MODEL_MODE=openai_live
# AIFA_MODEL_PROVIDER=openai
# AIFA_MODEL=gpt-6.1-sol
# AIFA_PREDECESSOR_DEPLOYMENT_ID=20261205T070416Z-ab52a1bfca82-r35
```

Then run preflight without a requirements-file or predecessor-file argument:

```bash
make app-platform-candidate-preflight \
  QUALIFICATION_KIND=candidate
```

Live preflight uses a valid `AIFA_PREDECESSOR_DEPLOYMENT_ID` only when its deterministic Candidate
or Release path contains a successful credential-free Application Activation Record for the
selected project. An omitted, malformed, record-missing, or wrong-project value causes one exact
deployment-ID prompt. The prompted transaction uses an existing record unchanged; if it is absent,
preflight verifies a successful credential-free Candidate qualification and every bound local
Finance artifact, writes the same closed activation schema used by registration verification, and
continues without reading the App Platform repository or cloud state. Preflight verifies the
recorded source exists and never accepts an operator-supplied record path.
For each model, selected market, and news secret, it lists only Secret Manager metadata. An absent
container or a container with no enabled version is recorded as `not_materialized`; one enabled
version is derived, while multiple enabled versions require `.finance.env` or interactive
selection. No planned version is invented and no `secrets versions access` operation is permitted.
Capability activation must later prove exact enabled positive numeric versions before attachment
resolution.

After a credential-free Application Release has complete target readback, verify durable App
Platform registration and create or exactly reuse its predecessor activation record with the one
operator command:

```bash
make app-platform-registration-verify \
  DEPLOYMENT_ID=<credential-free-deployment-id> \
  APPS_PLATFORM_REPOSITORY=/absolute/path/to/apps-platform
```

This command validates the stored canonical `api`/`web` readback and durable Platform registration,
then writes only
`records/application-activation.v1.json` inside the ignored private transaction. It does not call
Terraform, mutate cloud or Platform state, require qualification, or permit a dirty transaction to
become a predecessor.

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

The end-to-end `app-platform-candidate` wizard passes a private temporary
`DEPLOYMENT_INTENT_RESULT_FILE` to that same Make target. The CLI creates the file at mode 0600
after the immutable intent succeeds, and the wizard reads deployment identifiers only from that
dedicated machine document. Interactive prompts, Make recipe output, and the human-readable JSON
copy remain presentation output and are never parsed. Standalone intent creation does not require
the result-file variable.

M12-W5 Stage 1 replaces the fixed credential-free preflight presentation with the resolved profile
and terminal-safe provider, foundation, runtime-binding, and IAM effects. Make does not
synthesize a default for an omitted profile parameter. The bounded no-overwrite mode-0600 result
contains the exact source/project, resolved profile, complete live requirements when applicable,
predecessor activation digest, secret metadata outcomes, current provider-policy digest, and
effects; it contains no secret/provider payload, authenticated identity, prompt, or raw command
output. Stage 3.1 consumes that exact result without another profile default or resolution prompt;
its separate approval prompt confirms which discovered record will be bound into the intent.

Each transaction has separate `records/`, `inputs/`, `terraform/bootstrap/`,
`terraform/delivery/`, `terraform/foundation/`, `terraform/attachments/`, `migration/`,
`knowledge/`, `attachments/`, `handoff/`, and `qualification/`
directories. JSON records and imported documents are mode 0600; directories are mode 0700. No
mutable `latest` pointer is authoritative. `finance-deployment-operator-records.v1` defines intent,
runtime-profile, application-validated Platform projection, provenance-verified image publication,
knowledge-release operation binding, live-provider capability activation, generated
attachment-resolution, bootstrap-backend selection,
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
allow-listed in-place updates appropriate to that layer. The sole delete exception is the
project-scoped retirement of the superseded r24 owner-bootstrap resources with no creates.
Planning displays the exact current set and asks separately; the first plan contains all eight,
while a recovery plan after a partial provider apply may contain only the exact surviving subset.
Apply warns and asks again, temporarily proves and removes the legacy PostgreSQL role's grants and
database settings without permitting it to own objects, cleans the temporary IAM database user and
Data API access, and then verifies none of the legacy Terraform addresses remains. An unrelated
delete, replacement, update of another identity/database/network/secret binding, unexpected
resource type, or prohibited public/legacy material fails policy review. Once retired—or for a
project that never had the legacy set—later deployments follow the ordinary path without an extra
approval.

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

#### Terraform failure diagnostics

Terraform failures always include the operation, exit code, and a bounded redacted provider
diagnostic. `FA_DEBUG` is the single global debug control for Finance infrastructure operator
flows. For persistent development troubleshooting, set `FA_DEBUG=1` in `.env/.operator.env`.
A `FA_DEBUG` Make parameter or exported value takes precedence. If the operator file has no
`FA_DEBUG` key, Make falls back to `.env/.gcp.env` for existing setups. Make reads file values as
data and passes the setting only to supported infrastructure operator recipes. Direct Python CLIs
use the exported value or `--debug` where available. Terraform debug mode adds redacted command,
working-root, duration, output-size, and provider-error context:

```bash
make app-platform-layer-deploy \
  DEPLOYMENT_ID=<id> TERRAFORM_LAYER=<layer>
```

Debug output does not print process environments or Terraform stdout. Disable it for normal operator
runs. Normal and debug output both replace repository and home paths with placeholders. They also
pass provider text through the ordered, tested secret rules in
[`redaction.py`](src/finance_assistant_infrastructure/redaction.py), which hide:

- the values of Finance and operator secret variables present in the environment;
- assignments to those exact names (`SECRET_VARIABLE_NAMES`);
- whole `Authorization` header credentials;
- PEM private keys;
- known provider token formats;
- URL credentials;
- any key whose name ends in a credential word.

Secret references such as `AIFA_*_SECRET_VERSION` stay visible. When you add a secret variable to
`.env.example`, add it to `SECRET_VARIABLE_NAMES` too; `tests/test_redaction.py` fails until you do.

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

[BL-004](../../docs/plans/work-items/BL-004-artifact-registry-image-retention-review.md) provides a
staging retention report with approval-gated renewal of shared protection.

```bash
make app-platform-image-retention-review
```

Use the active gcloud account bound to the selected deployment. Review defaults to the Finance
staging deployment serving Cloud Run traffic, using the same live match as
`app-platform-deployment-status`. Pass `DEPLOYMENT_ID=<id>` to review a specific publication, or
when the current serving deployment cannot be established.

If the shared record is missing or stale, interactive review and cleanup offer an update before
displaying the report. They carry forward protection for one verified publication when it accounts
for all observed changes. Otherwise they require a verified local draft for the same staging scope.
The prompt says `Publish` when establishing a baseline and `Renew` when replacing one. This decision
is separate from image publication and removal approval. After approval, the task writes and
verifies the new generation under the staging lock and rereads live data before displaying the
report. If approval is declined, evidence is unavailable, or the run is non-interactive, the
report shows the current inventory and any remaining reasons proposals were withheld.

The preview prints the reference deployment ID and registry on stdout. Under each package, it
shows the reference image first, followed by protected images, dependencies, and the other groups.
Each group uses a borderless table with tags, the full `package@sha256:...` label, and upload time,
with the newest uploads first.

- **Protected** contains images needed by the reviewed active, rollback, Candidate, or pending
  deployments, operator pins, or runtime workloads. It also includes their required manifests.
- **Dependencies** contains remaining child manifests and provenance artifacts classified as part
  of another image's build.
- **Eligible for removal (Blocked by immutable tags)** contains tagged digests that pass the
  retention and protection checks and fit that package's removal limit. Cleanup requires separate
  approval to remove the digests and their tags.
- **Deferred by removal limit** contains additional eligible digests kept for a later run.
- **Withheld** contains digests for which the review could not establish removal eligibility.
  The reason appears above the groups.

The review asks on stderr, `Save the image retention report? [y/N]`. Enter or a
non-interactive run skips saving. Answer `y` to keep an owner-private snapshot of the observed
inventory and decisions in the deployment's `records/` directory.

The standalone cleanup, guard, recovery, and protection update tasks default to the latest
published staging Candidate or Release in local Finance operator records. They order eligible
deployments by intent approval time, then by numeric attachment revision. Pass
`DEPLOYMENT_ID=<id>` to select an exact transaction. These tasks validate the selected operator
records and publication independently of the current Git checkout. The deployment sequence
supplies its own transaction ID to the guard before bootstrap and to cleanup after publication.

### Shared staging protection review

Prepare the operator's draft at
`.operator-records/staging/image-retention/<project-id>/<region>/protection.v1.json`, with mode
`0600`. The owner prepares it from the reviewed active and retained Registration Generations,
Finance deployment records, and the complete set of pending and eligible deployments across
operator sessions. Use the following fields for the intended registry scope.

```json
{
  "contract_version": 1,
  "environment": "staging",
  "project_id": "<exact project ID>",
  "project_number": "<exact project number>",
  "region": "<exact region>",
  "repository": "finance-containers",
  "reviewed_at": "<RFC3339 time of the review>",
  "complete_registry_scope_reviewed": true,
  "deployments": [
    {
      "deployment_id": "<exact Finance deployment ID>",
      "image_publication_digest": "<canonical SHA-256 of its image-publication record>",
      "purpose": "rollback",
      "registration_generation_digest": "<digest of the reviewed Registration Generation>"
    }
  ]
}
```

Use `active` or `rollback` for reviewed registrations and include their exact generation digest
from the Finance Application Activation Record. Use `candidate` for still-eligible Candidates or
`pending` for in-flight Candidate or Release deployments with a verified publication. Calculate
the canonical publication digest with the existing `integration_input.document_digest` helper on
the validated `ImagePublicationRecord`. The corresponding Finance transaction records must be
accessible to each operator using the shared coverage. A pending publication with no exact digest,
inaccessible records, or an incomplete registry consumer list leaves protection unverified.

Keep explicitly selected publications in the same private directory as `pins.v1.json`. Use the
same `contract_version`, `environment`, `project_id`, `project_number`, `region`, and `repository`
fields. In `deployments`, supply each exact `deployment_id` and `image_publication_digest` without
a lifecycle role. These pins protect the verified backend and frontend digests and any required
revision-tag manifests, including images published for diagnostic runs. When pins exist, set
`pins_digest` in `protection.v1.json` to the canonical `document_digest` of the validated
`RetentionPins` record. A missing or changed pin record blocks proposals when the review binds it.
The preview displays verified pins even when the lifecycle review is incomplete.

Once the scoped IAM below is ready, run the publish task. Approve only after reconciling the draft
and pins across operator sessions and pausing changes that could affect the reviewed references.

```bash
make app-platform-image-retention-protection-publish
```

The task checks live registry bindings and Cloud Run image references and binds them to the
reviewed set of protected deployments. It writes a new generation of
`staging/<project-id>/<region>/finance-containers/protection.v2.json` in the dedicated coordination
bucket. The local draft alone supplies no cleanup approval. The shared generation is valid while
registry digests, tags, and manifest bindings, in-scope Cloud Run image references, reviewed
publication and registration bindings, and the bound pin record still match. `reviewed_at` is
audit metadata. A missing, invalidated, or unreadable record withholds removal proposals. A
generation change during review or after approval invalidates that plan. An approved deletion
changes the registry inventory, so the next review needs an updated shared snapshot.

`deploy-prepare-finance` calls the same cleanup task used for standalone runs after publication.
Both paths resolve protection approval and verify any renewed generation before displaying
the report. Removal approval follows the report. A separately approved renewal stays in effect
if no digests are eligible or the HO declines removal. For a protection-only update outside
review or cleanup, run:

```bash
make app-platform-image-retention-protection-refresh DEPLOYMENT_ID=<id>
```

The refresh proves the entire change set using the approved inventory fingerprint and saved digest
and tag membership. It accepts the exact source revision tags and new manifests linked by digest
to the verified publication. It carries forward the previously reviewed references and pins, checks
that Cloud Run references still match, and adds the publication as pending if it is not already
protected by a reviewed lifecycle role. It rechecks the evidence under the staging lock and
conditionally advances the shared generation. The protection approval in review and cleanup
covers only the replacement shared record and verified evidence. Cleanup approval covers the
exact removal plan bound to the generation verified for the report.

A legacy shared record that already differs from the registry needs a fresh operator-approved
publication of the protection review to seed the membership. Unexpected tags, removed digests,
unrelated manifests, and changed lifecycle references or pins require a new reviewed generation.
Retire superseded pending references during that review when their protection is no longer needed.

Before a change to rollback selection, Candidate eligibility, pending references, or pins that
other sessions cannot see in provider readback, invalidate the shared generation:

```bash
make app-platform-image-retention-protection-invalidate
```

Wait for successful invalidation before making that lifecycle change, including in the separately
owned App Platform workflow. Reconcile the resulting references and publish a new snapshot after
the change settles. Registry and Cloud Run changes visible in readback cause automatic refusal on
mismatch. The invalidation task covers decisions that leave those provider bindings unchanged.
Both protection tasks use the same repository lock and write with a Cloud Storage generation
precondition. Use these tasks and the version-aware review and cleanup code in every participating
operator session. [Cloud Storage request preconditions](https://docs.cloud.google.com/storage/docs/request-preconditions)

### Approval-gated staging image cleanup

Cleanup uses the selected staging Candidate or Release to select the registry and protect its
publication. See the [BL-004 staging evidence](../../docs/plans/work-items/BL-004-artifact-registry-image-retention-review.md#slice-4-live-staging-cleanup-evidence)
for verified tagged and untagged batches.
Before asking the HO to approve the exact removal plan, the cleanup task shows a table under each
image group with tags, the full `package@sha256:...` label, and upload time. Additional tags appear
on continuation lines under the same image. An empty plan, a declined removal prompt, or a
non-interactive run skips deletion. Any separately approved protection renewal remains in effect.

```bash
make app-platform-image-retention-cleanup
```

Review and cleanup default to up to five removals per package in each run. After verifying
protection and retention, the batch selects the oldest eligible frontend and backend uploads
independently, with ties within each package broken by digest. Copy the
[operator env example](../../.env/.operator.env.example) and edit `MAX_REMOVALS` in the local copy
to set your usual limit.

```bash
cp -n .env/.operator.env.example .env/.operator.env
```

```bash
make app-platform-image-retention-review MAX_REMOVALS=3
make app-platform-image-retention-cleanup MAX_REMOVALS=3
```

The Make parameter or exported environment value overrides the file. Direct Python invocations
accept `--max-removals`. Use a nonnegative integer. `0` shows otherwise eligible digests as
deferred and skips removal approval. An approved cleanup plan binds the resolved limit as well as
the exact digests and tags.

Install the reviewed cleanup policy at
`.operator-records/staging/image-retention/<project-id>/<region>/cleanup.v1.json` with mode
`0600`. Use the same policy across participating operator sessions.

```json
{
  "contract_version": 1,
  "environment": "staging",
  "project_id": "<exact staging project ID>",
  "project_number": "<exact staging project number>",
  "region": "<exact staging region>",
  "repository": "finance-containers",
  "coordination_bucket": "<approved staging coordination bucket>",
  "cleanup_service_account": "<approved staging cleanup service account>"
}
```

Provision the dedicated Cloud Storage bucket and scoped IAM through the separately approved
staging setup. The bucket must be in the selected project and region, have uniform bucket-level
access, and use the labels `application=finance-assistant`, `capability=image-retention`, and
`environment=staging`. Leave object lifecycle, bucket retention, and default event-based holds
disabled so the tool can retain and release reservations explicitly. The ordinary
deployment operator needs read access to the bucket metadata, the exact lock object, and the exact
shared protection object. The cleanup service account needs read access to the bucket metadata,
read/create/delete access to those two objects for conditional writes and replacement, and
permission to read and update the exact registry and delete its approved versions and attached
tags. Grant impersonation access to the protection, cleanup, and recovery operators.

Verify the current shared protection generation, then confirm the maintenance window before
approving removals. During the window, pause any other operator session, direct publication,
repository writes, deployment, Candidate qualification, and rollback that could change registry
or protection state. This includes Finance preparations that already passed their startup check
and operations in the App Platform repository. The shared reservation excludes another cleanup
and blocks new configured Finance preparations. If the window cannot be maintained, decline.

After removal approval, the task acquires the lock and checks the same plan and shared protection
generation again before changing registry settings or deleting images. For tagged removals, it
displays progress when disabling and restoring immutable tags, including restoration after a
cleanup failure. It verifies the temporary setting before deleting by digest, verifies each removal,
and verifies the final inventory and protected references before releasing the lock. Cleanup is
withheld if the staging policy is absent or protection coverage is incomplete. A failed or uncertain
mutation stops deployment and leaves the reservation available for recovery, even when tag
immutability was already restored.

If cleanup stops after a mutation or leaves a reservation behind, confirm that the original
process has stopped and its provider operations have settled. Keep the maintenance window in
force while recovering, and enter the exact displayed plan digest when prompted. Recovery requires
the deployment that owns the reservation. Pass its `DEPLOYMENT_ID` if it is older than the default.

```bash
make app-platform-image-retention-recover DEPLOYMENT_ID=<interrupted-deployment-id>
```

Recovery verifies tag immutability and all recorded retained digests and tags before releasing
the reservation. To try any remaining removals, start a new review and approval. Cleanup and
recovery outcomes are appended as `records/image-retention-cleanup.<attempt-id>.v1.json` in the
private deployment directory.
After an interrupted protection update, the same recovery task verifies that immutable tags are
enabled before releasing the protection reservation. Read the current protection generation again
before proceeding with the planned lifecycle change.

### Finance deployment preparation

After the Deployment Intent, Platform bundle import, and exact source-image workflow exist, the
operator may prepare every Finance-owned asset required for handoff through one shared surface:

```bash
make deploy-prepare-finance DEPLOYMENT_ID=<id>
```

The target checks for an outstanding cleanup reservation before bootstrap. It runs the shared
staging cleanup flow after delivery and verified image publication, before applying foundation.
Declining cleanup continues deployment. The remaining stages cover knowledge release, database
privileges, schema migration, attachment resolution, the complete `api`/`web` attachment layer,
and all-or-none target readback.
It stops before Application
Handoff Request creation and never calls App Platform registration or Candidate qualification.
Knowledge release accepts the intent-selected credential-free or live runtime profile without
activating application model, market, or news providers; its collection-release contract retains
the separate credential-free provider-execution boundary.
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
  INTEGRATION_BUNDLE_DIGEST=sha256:<64-lowercase-hex-characters> \
  CATALOGUE_VISIBILITY=listed
```

`CATALOGUE_VISIBILITY` is optional and accepts `listed` or `unlisted`. Omit it to use the `unlisted`
default for a new handoff. Both values keep Finance admission restricted and Identity Delivery
required. The wizard validates the selection before preflight and forwards it to the shared handoff
approval step.

The Platform-produced Integration Bundle and its independently returned digest are prerequisites.
The wizard runs Finance preflight, creates the immutable Deployment Intent, imports the bundle,
creates exact-source images, delegates Finance asset preparation once, and creates the Application
Handoff Request. It invokes no App Platform repository task and stops with the deployment, imported
bundle, and handoff-request paths. The operator must then switch manually to the App Platform
operator identity and repository for Platform-owned handoff compilation and registration.

Verify the complete Candidate or Release registration in place, without copying Platform-owned
artifacts, and create or exactly reuse its bounded Finance activation record:

```bash
make app-platform-registration-verify \
  DEPLOYMENT_ID=<candidate-or-release-deployment-id> \
  APPS_PLATFORM_REPOSITORY=<absolute-app-platform-checkout>
```

This Platform-read-only check accepts Candidate and Release transactions, refuses dirty
transactions, binds the Finance request to the durable current handoff family, registration record,
compiled generation, provider readback, and stable active-generation pointer, then writes
`records/application-activation.v1.json` through the shared closed contract. It is independent of
owner bootstrap.

To discover the Finance staging deployment currently serving through Cloud Run, run:

```bash
make app-platform-deployment-status
```

Use the configured `FA_GCP_PROJECT_ID` and a gcloud account with read access to Finance Cloud Run
services and revisions. The task discovers the service pair from Finance operator records. It
matches both revisions serving ordinary traffic and their resolved image digests to exactly one
local Finance publication and attachment readback. Split traffic, ambiguous service pairs,
missing or ambiguous deployment matches, and traffic changes during readback refuse a result.
The task prints a read-only summary using Finance records and Cloud Run.

The summary shows the exact Finance commit, deployment kind, acceptance and recorded qualification
statuses, and the registration generation covered by the qualification. `accepted` comes from
the selected Release's own verified qualification evidence. A Candidate or dirty deployment
reports `candidate` or `diagnostic` for acceptance. A Release with unavailable or conflicting
evidence reports `release_unverified`. Qualification reports `qualified` for validated Finance
evidence, `not_recorded` for missing evidence, `unverified` for invalid or mismatched evidence,
or `not_applicable` for a dirty deployment. Current shared-edge routing and Platform registration
generation require separate App Platform evidence.

After App Platform registers the complete Candidate generation, bootstrap the initial owner with:

```bash
make bootstrap-owner
```

This is a standalone one-time application operation, not a deployment stage or backend local
persistence CLI. It requires only `.env/.gcp.env`, an authenticated gcloud operator with the shown
permissions, the live registered Finance backend, and migrated Cloud SQL Application State. It
does not accept a deployment ID, read a Deployment Intent, invoke an App Platform command, or use a
permanent bootstrap job, service account, secret, or database user.

The first approval reuses or enables the Cloud SQL Data API and reuses or creates the active gcloud
account as a `CLOUD_IAM_USER` with `cloudsqlsuperuser` plus membership in the Finance migration
role. The operator verifies the exact identity and both memberships. It then reads schema v6, the existing
`principal_bootstrap_state` singleton, and the Principal count. The migration-created unused row is
the required starting posture and is not recreated. A valid already-consumed owner returns an
idempotent `unchanged` result without opening a browser.

No Platform Integration Bundle, digest, registration artifact, Deployment Intent, or earlier
operator record participates in this flow. Registration remains a separate qualification gate. A
later deployment cannot reopen bootstrap or invalidate an otherwise valid existing owner.

The second approval generates a ten-minute challenge in memory, stores only its SHA-256 digest,
opens the Platform logout/login URL, and waits for the protocol-v2 runtime to atomically consume the
marker and create the owner from the verified assertion on the authenticated GET. There is no
second browser confirmation or application-cookie exchange. The task polls every three seconds,
prints progress every ten checks, and stops when the ten-minute challenge expires; successful login
is normally observed on the next one or two polls. On `Ctrl+C`, wait for the printed cleanup result
before returning to the shell.

If the Data API or exact operator IAM database user is present, the next run displays that posture
and asks whether to reuse it. It creates only the missing counterpart, verifies the complete
capability, and continues; a matching prior operation is not required.
Every exit path clears this attempt's unconsumed challenge, deletes the temporary database identity,
and disables the Data API. Every verified cleanup appends `cleanup-recovery.v1.json` to the current
attempt; reuse also appends one to a matching prior interrupted attempt when available. Standalone
mode-0600 approval, cleanup, and successful-result records are written under
`.operator-records/staging/owner-bootstrap/<operation-id>/`. They record no raw challenge,
assertion, issuer, subject, email, session material, database configuration, or provider payload.

The operator does not read or execute r24's residual bootstrap job, challenge secret, service
account, database user, deployment records, or Platform registration artifacts.

After the owner exists and registration verification passes, qualify the exact credential-free or
live Candidate through the App Platform staging route. The same entry point may exercise a dirty
transaction diagnostically:

```bash
make app-platform-candidate-qualify \
  DEPLOYMENT_ID=<candidate-deployment-id> \
  APPS_PLATFORM_REPOSITORY=<absolute-app-platform-checkout>
```

The task derives its profile from the immutable transaction and asks for explicit approval before
provider checks or synthetic application writes. Candidate mode requires an exact clean, pushed
source plus the release's own successful Application Activation Record; dirty mode rebinds its
source snapshot, labels success `diagnostic_passed`, writes no qualification record, and satisfies
no baseline. The operator directly reuses registration verification; freshly rereads both Cloud
Run services, their IAM policies, and the three provider-secret IAM policies when live; proves
anonymous Shared Edge admission and both direct origins are denied; rereads the runtime and
destroyed Qdrant release-key versions, schema-v6 migration execution, and absence of temporary
Cloud SQL Data API/IAM capability; and exercises missing, active, stale, partial, and mismatched
detachment-evidence refusal entirely in memory without invoking a mutation. It then opens headed
Chrome for App Platform login and runs the deployed owner product journey across the root `web`
mount and longest-match `/api` mount. Both profiles use one fixed historical-market window so the
provenance assertion does not drift with the operator workstation date.

Live qualification rebinds the successful Live Provider Capability activation, current
rights/policy/configuration and request-budget requirements, exact enabled numeric model/market/news
secret versions, backend-only runtime bindings and grants, and the release's own registration and
target validation. The browser requires ready model/market/news dependencies, measured OpenAI
usage, non-synthetic selected-market provenance, attributed Tavily sources, privacy-filtered
RunEvents, complete product parity, accessibility, and cleanup. The approval display identifies
the selected providers and budgets and warns that the journey consumes bounded provider quota.

The browser creates only synthetic qualification state and must delete every created Session and
product artifact before it can succeed. Browser media and authentication state are disabled. Its
temporary least-data result is consumed and removed; raw provider documents, URLs, assertions,
identity values, prompts, application values, and browser state are not retained. The operator
rereads both targets, runtime cleanup, and the active registration after the browser journey and
fails if any changed. Only complete Candidate success creates mode-0600
`qualification/candidate-result.v1.json`; an exact later invocation returns that immutable result
as `unchanged` without another approval or browser ceremony. Dirty success always remains in
memory and may be rerun.

This Finance-owned target runs no App Platform command, Terraform plan/apply, provider-profile
transition, owner bootstrap, detachment, destruction, generation rollback, or restoration. A
Candidate result is neither Accepted Source staging evidence nor production qualification.
Successful live qualification leaves the deployed live profile unchanged. Accepted Source Release
qualification remains M12-W6 work; App Platform whole-generation rollback/restoration is a
separate M13.1 gate. Candidate/dirty and Release use distinct entry points and immutable results; no
Candidate result is relabeled or inherited by a Release.

After an exact clean Finance `main` Release is deployed, registered, and validated against an
accepted and qualified App Platform source, run:

```bash
make app-platform-release-qualify \
  DEPLOYMENT_ID=<release-deployment-id> \
  APPS_PLATFORM_REPOSITORY=<absolute-app-platform-checkout>
```

The Release operator accepts only `release` with `live/openai_live`. Before approval it displays
the exact Finance and accepted App Platform source revisions, Platform Integration Bundle digest,
profile, providers, budgets, quota effects, persistence, and non-mutation boundary. It then reuses
the same registration, readback, denial, provider, product, privacy, accessibility, and cleanup
journey and writes mode-0600 `qualification/release-result.v1.json`. An exact rerun returns that
result as `unchanged`. The command never calls `platform-qualify`, changes the active generation,
or proves rollback/restoration; that lifecycle qualification remains M13.1.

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
migration/runtime/retention identities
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

Every run prints bounded phase messages. During development, set `FA_DEBUG=1` in `.env/.operator.env`
and use `make app-platform-database-privileges DEPLOYMENT_ID=<id>` to add
provider-operation labels, exit codes, allow-listed provider error codes, response sizes/shapes,
and bounded verification-attempt results. Normal output never prints provider payloads, SQL text,
environment values, account identities, or secrets. Explicit development debug additionally
prints a failed provider channel or embedded database-status object as labeled unsanitized output;
it may contain SQL or identities and must not be enabled in shared, retained, CI, or production
logs. Successful provider payloads and secret values are never reflected. The equivalent direct
CLI flag is `--debug`.

`app-platform-migrate` refuses to proceed without the successful privilege-result record and binds
its digest into the current `migration/readback.v2.json`. It also refuses while an exact migration
execution is active. Before mutation, it searches owner-private history for the newest successful
readback that identifies the same project, region, Cloud SQL instance/database, schema version, and
fixed migration job. When found, the operator may approve the current backend image's strict
read-only `persistence.cli verify` execution. Only exact application-schema-v6 and checkpoint
readiness reaches a second approval to reuse; approval records `result_mode=reused`, the stable
Finance schema-contract digest, current image/privilege/job/execution bindings, and source
deployment/readback provenance. The prior record is never copied. Missing or declined reuse keeps
the explicit idempotent migration prompt and records `result_mode=migrated`; failed read-only
verification stops without silently running migration. A successful exact v2 readback is
idempotent and returns `unchanged`; a failed migration retry records only the exact execution name,
bounded provider reason, integer task exit codes, source/image, and timestamps under
`migration/attempts/`. Historical v1 records remain readable reuse inputs. Candidate qualification
freshly requires the recorded execution's image and `verify|migrate` command to agree with the
result mode. The operation consumes the shared `FA_DEBUG` control and reports its current phase,
provider exit/output sizes, response shape, and allow-listed provider error codes. Raw provider
messages, logs, environments, database values, DSNs, identities, SQL, and secret payloads are
neither persisted nor reflected. Failed attempts never create success evidence.

For a live intent, activate the durable provider capability after migration and before attachment
resolution:

```bash
make app-platform-live-provider-capability-activate DEPLOYMENT_ID=<id>
```

The operation requires exact live intent/preflight, current policy/configuration digests,
foundation output metadata and output-record evidence, and successful schema-v6 migration. If a
required secret has no enabled version, it pauses once while the owner enters the payload directly
through Google Secret Manager; the process never accepts a payload and then performs only a
metadata recheck. A preflight-selected version must still be enabled, one unambiguous version is
derived, and multiple enabled versions require an exact positive selector. The operator separately
reconfirms current OpenAI, selected-market, and Tavily rights, limits, and cost posture, reviews a
terminal-safe projection, and approves the complete private record's immutable mode-0600 creation at
`records/live-provider-capability-activation.v1.json`. Exact replay redescribes all three versions
and returns `unchanged`. The shared credential-free sequence returns `skipped` without provider
access. This operation creates no runtime binding, runtime IAM grant, attachment, registration, or
qualification result.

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

Every operator CLI `main()` keeps a final unclassified-exception safety net. An exception that no
boundary classified reaches `record_entrypoint_failure` in `operator_diagnostics.py`. It is
recorded once, with an opaque diagnostic ID and no raw message or stack in normal mode, and the CLI
prints the safe `UnexpectedInfrastructureError` message and exits `3`. An error a boundary already
recorded is shown with its existing ID and is not recorded again. Expected refusals keep exit `2`;
candidate preflight keeps its documented exit `1`. `KeyboardInterrupt` and `SystemExit` pass
through unchanged. `FA_DEBUG=1`, or the operator's `--debug` flag where one exists, adds Python's
original traceback.

Before attachment Terraform input is compiled, run
`make app-platform-attachment-resolution DEPLOYMENT_ID=<id>`. The resolver model-validates the
persisted migration readback and binds the digest of that exact stored JSON mapping. It does not
rehash Pydantic's normalized serialization, so equivalent timestamp rendering (for example
`+00:00` versus `Z`) cannot produce a false immutable-record disagreement. The command then checks
the transaction-bound Qdrant runtime-secret version and, for live, all three activation-bound
provider versions by metadata only, and writes the resolution once. An
exact existing resolution is rederived with its original observation time and returns `unchanged`;
a conflicting record is never overwritten. The migration producer and resolver share the same
closed readback model. New readbacks omit the retired owner-bootstrap schema-read proof; a version-1
readback that contains its historical value `true` remains replay-compatible and is normalized
away, while `false` and every unrelated extra field remain invalid.
For live, the resolution binds the capability digest, provider container IDs, closed non-secret
runtime projection, and exact numeric versions. Credential-free resolution contains no live runtime
projection or activation digest.

After M12-W4 producers populate an exact transaction, run
`make app-platform-attachment-input-check DEPLOYMENT_ID=<id>` to validate `.gcp.env`, intent,
runtime profile, generated values, Platform input, and migration readback after the shared
read-only `platform-connect-check` passes. Deterministic document validation itself makes no
provider mutation.
`make app-platform-attachments-readback DEPLOYMENT_ID=<id>` performs read-only `gcloud` service and
IAM reads and, for new checkpoint-5 records, provider-secret IAM reads. It writes the canonical
`attachments/readback.v1.json` only when both `api` and `web` plus the complete provider posture
pass together. Service-level annotations are normalized from both the Cloud Run v2 `annotations`
shape and the Knative `metadata.annotations` shape emitted by `gcloud run services describe`; a
revision-template marker is rejected. Both targets must also retain internal-only ingress. On an
exact rerun the task rereads both targets, preserves the original observation time, and returns
`unchanged` only when the complete normalized provider posture still matches. It never overwrites
drift and reflects no provider values to the terminal. Neither command applies Terraform or
contacts App Platform.

After that readback succeeds, `make app-platform-handoff-create DEPLOYMENT_ID=<id>` resolves the
Candidate, Release, or dirty-test transaction and every handoff input without additional paths or
digests. New handoffs default to `unlisted`. To list Finance in the public catalogue, pass
`CATALOGUE_VISIBILITY=listed`. Both choices retain restricted admission and required Identity Delivery.

```bash
make app-platform-handoff-create DEPLOYMENT_ID=<id> CATALOGUE_VISIBILITY=listed
```

Finance deployment approval prompts are separated from surrounding output by blank lines.
The handoff command shows the selected visibility and Platform posture before asking `y/N` to create
`handoff/application-handoff-request.v1.json`. A rerun without a selection uses the visibility in
the existing request. Matching content reports `unchanged`, and a conflicting selection is refused.
To change visibility after creation, use a new deployment and its reviewed registration generation.
The Candidate wizard calls the same Make task. Handoff creation is local. Registration verification
and both qualification flows check the approved visibility against the Platform Registration Intent.
