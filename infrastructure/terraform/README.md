# Finance Assistant GCP infrastructure

## M12 operator-selected project boundary

M12 removes the former project as an active configuration default. Record the exact Finance-owned
project context in `.env/.gcp.env` or export it explicitly:

```bash
export FA_GCP_PROJECT_ID=<new-finance-project-id>
export FA_GCP_PROJECT_NUMBER=<provider-assigned-project-number>
```

Every relevant script validates both values against provider readback before using them. Scripts
never depend on, or change, the active
`gcloud` project. State bucket names, registry references, service-account names, IAM audiences,
and workflow inputs are derived from the selected context. The selected Finance registry must also
contain the digest-preserving Cloud SQL Auth Proxy mirror resolved into the immutable attachment
record; it is generated deployment data, not an environment variable, and no workload plan may
reuse a mirror from another project.

For a project that may not exist, copy the allow-listed local template, select the exact creation
inputs, and run the separate helper:

```bash
cp .env/.gcp.env.example .env/.gcp.env
# Edit .env/.gcp.env: set project ID/name, billing-account ID, and exactly one parent ID.
make gcp-project-bootstrap-check
make gcp-project-bootstrap
# Add the provider-assigned project number returned above to .env/.gcp.env.
make enable-platform-connect
make gcp-project-check
```

`gcp-project-bootstrap` is idempotent and requires interactive confirmation before a mutation. It
creates or repairs only the exact project, parent, billing link, the Resource Manager, Compute,
IAM, Cloud Run, Service Usage, and Cloud Storage APIs, and the Finance-owned Cloud Run service-agent
posture required before App Platform can connect the project. It creates no state bucket, registry,
workload, database, network connection, App Platform route, or registration. Existing
projects under another parent, number mismatches, inactive lifecycle, and incomplete post-mutation
readback fail closed. Google may intentionally report that a globally unique project ID is either
inaccessible or unused. Only that exact provider response enters a confirmation-labelled
create-only path: project creation must succeed before billing or API mutation, so an inaccessible
existing ID, missing create permission, or global collision stops safely. Other ambiguous read
failures remain closed. `gcp-project-check` is read-only and additionally requires the
operator-supplied project number.

`enable-platform-connect` is the focused idempotent repair path for an already created project. It
first requires approval to read the active gcloud account and exact project. If any prerequisite is
missing, it lists only the missing API, Cloud Run service identity, or normal
`roles/run.serviceAgent` binding and asks for separate installation approval. Approval enables only
the missing `cloudresourcemanager.googleapis.com`, `compute.googleapis.com`,
`iam.googleapis.com`, `run.googleapis.com`, and `serviceusage.googleapis.com` services,
materializes only the project-number-derived Google-managed Cloud Run service agent when absent,
and additively ensures its normal unconditional role inside the Finance project. It performs fresh
readback and creates no Shared VPC association or App Platform resource. `platform-connect-check`
is the non-mutating alias used by later live operator targets. Readback checks the exact
unconditional project-policy binding rather than attempting the unsupported direct IAM lookup of a
Google-managed service agent; approved repair validates the email returned by Service Usage's
idempotent materialization operation before ensuring the binding.

Mutation failures never reflect raw provider output. Known project-ID collisions,
project-creation authorization failures, and billing-link quota exhaustion are translated into
fixed corrective guidance; every unrecognized provider failure collapses to the operation name.
Billing identifiers, account data, local paths, full debug output, and tracebacks are not emitted.

Cloud Billing may reject an otherwise valid link with a project-link quota failure that is not
visible in billing-account `describe` output, so the read-only readiness check cannot pre-prove
that capacity. The helper identifies the nested `QuotaFailure`, gives the provider quota-increase
route, and explains that selecting another eligible billing account is also valid. If project
creation already succeeded, rerunning bootstrap after resolving the quota enters `Repair` and does
not create a second project.

`gcp-project-bootstrap-check` is the non-mutating readiness gate consumed by the actual bootstrap.
It validates the same local configuration, active `gcloud` account, exact parent, billing account,
required services, exact Cloud Run service-agent project-policy binding, and any readable existing
project posture, then reports `Create`, `Repair`, or `No change`. For an
inaccessible-or-unused ID it can prove that the surrounding inputs are ready, but it cannot prove
global ID availability or `resourcemanager.projects.create` permission without attempting the
confirmed create. The actual bootstrap repeats this same readiness path immediately before asking
for approval.

The bootstrap-readiness, bootstrap, and platform-connect repair commands first show the locally
selected project and parent, confirm that a billing account was configured while redacting its
details, and require approval before invoking any `gcloud` read. That first prompt authorizes only
read-only inspection of the active CLI identity and exact selected resources. If bootstrap or
platform-connect preparation would create or repair anything, the command then shows the resolved
scope and action in a separate mutation prompt. Readiness and final JSON output expose only a
billing-validation boolean, never the billing identifier, display name, or provider state.
Declining either applicable prompt exits before the corresponding provider access; a complete
platform-connect rerun has no mutation prompt.

The four creation choices above are explicit operator inputs: project ID, project display name,
billing-account ID, and exactly one organization/folder ID. No organization display-name variable
is required, and `FA_GCP_PROJECT_NUMBER` does not exist until Google assigns it. Before asking for
approval, the helper uses the active authenticated `gcloud` account to resolve and display that
account and the selected parent resource and display name. The helper validates the selected billing
account with the provider but redacts its identifier, display name, and state from terminal and JSON
output. This is confirmation-only discovery: the helper never chooses from the account's accessible
organizations, folders, or billing accounts and never substitutes the active `gcloud` project.
Unreadable, mismatched, inactive, or closed selections fail before confirmation or mutation.

All project helper tasks load repository-local `.env/.gcp.env` when it exists. The parser accepts
only the seven documented `FA_GCP_*` keys, treats the file as data rather than executable shell, and
rejects malformed, unsupported, or duplicate entries. An explicitly exported value takes
precedence over the corresponding file entry, including an explicitly empty value used to clear
one parent choice. The local file is ignored by Git and is never updated automatically. Project
bootstrap and application runtime setup both load this file; an explicit exported value retains
precedence.

## M12 App Platform infrastructure layers

M12-W3 established the credential-free foundation design. M12-W4 separates its live
operation into four independently reviewed state layers:

1. `app-platform-bootstrap/` owns the protected staging Terraform state bucket only;
2. `environments/app-platform-staging-delivery/` owns the required project APIs, immutable
   `finance-containers` Artifact Registry repository, and keyless delivery identity;
3. `environments/app-platform-staging-foundation/` owns the Finance application foundation with a
   GCS backend; and
4. `environments/app-platform-staging-attachments/` owns the complete Finance `web`/`api` Cloud
   Run service family.

`qualification/app-platform-foundation-plan/` composes bootstrap, delivery, and foundation without
a backend so CI can plan and review their complete 59-resource posture without credentials or
cloud state. `qualification/app-platform-attachments-plan/` separately reviews the seven-resource
credential-free or ten-resource live attachment family.

All four layers own only Finance resources. Delivery owns required APIs, immutable Artifact
Registry, and staging Workload Identity Federation. Foundation owns least-privilege application
service accounts and IAM, alert-only budget, secret metadata without payloads, Cloud SQL
PostgreSQL, migration/qualification/retention jobs, and the ADR-035 database endpoint/private DNS
resources. Initial-owner bootstrap uses a temporary operator capability and therefore contributes
no durable foundation job, service account, database user, or challenge-secret resource.
Attachments own exactly the separate private frontend/backend Cloud Run services and
their exact shared-edge viewer/invoker grants. None defines an App Platform registration, Platform
State, public DNS/OAuth, or former-project cleanup.

M12-W5 extends that existing ownership rather than adding another Terraform state layer.
Foundation now owns three durable Secret Manager metadata resources for the required model,
market, and news providers. Their stable IDs come from
`contracts/deployment/live-provider-configuration.v1.json`; replication uses the selected
foundation region, labels identify the provider capability, and deletion protection plus
`prevent_destroy` preserve them across releases and attachment-profile changes. Foundation creates
no provider payload or Secret Manager version and grants no provider runtime access. The attachments
layer adds only the live release's exact Cloud Run secret-version references and three
profile-specific backend `secretAccessor` grants. Complete readback verifies those grants and the
two-target runtime projection. This split allows an explicit
credential-free attachment to remove live runtime bindings and access without deleting the
foundation-owned provider capability.

ADR-035 selects a manual Finance-owned Private Service Connect endpoint. The Cloud SQL instance has
public IPv4 disabled, requires `ENCRYPTED_ONLY` connections, and allow-lists only the Finance
project. Its internal address, forwarding rule, private zone, and `A` record live in the Finance
project while referencing only the exact Shared VPC network and regional subnet in the
digest-validated Platform Integration Bundle. Direct VPC egress and the Cloud SQL Auth Proxy
`--psc` path are selected. The proxy-to-Cloud SQL leg is encrypted and certificate-verified; the
application's passwordless `sslmode=disable` DSN is permitted only for its loopback connection to
that sidecar and is not a direct database path. No Finance VPC, subnet, peering,
private-services-access connection, or platform service-connection policy is declared.

Run the compatibility gate with:

```bash
make app-platform-foundation-check
```

The command validates the committed synthetic application-produced infrastructure input and its
independently pinned digest, writes variables and a binary plan only inside a temporary directory,
sets a non-credential placeholder token, runs
`terraform plan -refresh=false`, policy-reviews the JSON plan, and emits only a secret-free summary.
It rejects resource-type/count drift, non-Finance projects, unapproved Platform references, public
database access, a database that permits unencrypted connections, a non-PSC database, non-private
DNS, or network/subnet drift. It never calls `terraform apply`, reads provider state, or retains
expanded variables or a binary plan.

Use the scoped infrastructure gates according to the authority being checked:

```bash
make app-platform-infrastructure-check  # current M12 roots, plans, and contracts
make historical-infrastructure-check    # retained M11 roots and regression contracts
make infrastructure-check               # both scopes; aggregate maintenance convenience
```

The required Terraform `static-validation` job runs the current and historical scopes as separate
steps, so both remain merge-blocking without conflating their authority. Only
`app-platform-infrastructure-check` qualifies the active App Platform Finance infrastructure. The historical
job prevents accidental breakage of retained M11 implementation and evidence, but passing it does
not make an M11 resource part of the M12 foundation or migration exit gate. All three targets share
one recursive Terraform formatting prerequisite.

Running the separately approved project bootstrap helper during M12-W3 testing is permitted, but
neither that operation nor any Terraform apply is part of the M12-W3 exit gate. The committed
credential-free evidence is
`backend/artifacts/release/deployment/app-platform-foundation-plan.synthetic.v1.json`. Live Shared
VPC association, subnet/DNS-binding permissions, quota, and connectivity remain later readback and
Candidate gates.

## M12 App Platform attachment operation

M12-W4 adds separate attachment roots without merging their state with the foundation:

1. `environments/app-platform-staging-attachments/` composes the Finance-owned
   `finance-frontend` and `finance-backend` services and their exact edge-caller grants; and
2. `qualification/app-platform-attachments-plan/` composes the same module without a backend for
   credential-free, refresh-free policy review.

Both Cloud Run services use internal-only ingress and carry the exact Platform assertion audience
as a service-level `comfforts.com/identity-audience` annotation plus the literal
`APP_PLATFORM_ASSERTION_AUDIENCE` runtime variable. Revision-template annotations and
`internal-and-cloud-load-balancing` ingress do not satisfy App Platform target readback. Each
service retains its provider-derived HTTPS `run.app` URI because Shared Edge resolves that target
at request time; internal ingress and exact Invoker IAM, rather than URI removal, enforce private
access.

Project creation and deployment share `.env/.gcp.env` for project/bootstrap selections and the
global non-secret `FA_DEBUG` operator preference. The top-level Makefile injects only that debug
preference into supported operator recipes—not verification or application test processes—with an
explicit process value taking precedence. Copy
`.env/.finance.env.example` to `.env/.finance.env` for optional non-secret provider/model mode,
model-provider/model overrides, existing numeric provider-secret version selectors, and runtime
diagnostic/observability overrides. It cannot select a stage, source/attachment
revision, image, database/Qdrant output, Platform or migration document, path, digest, project,
billing account, organization, or folder. Those values are derived from the exact repository,
validated Platform input, generated foundation/build/migration records, and target environment.

```bash
cp .env/.finance.env.example .env/.finance.env
make app-platform-candidate-preflight \
  QUALIFICATION_KIND=candidate
make app-platform-deployment-intent QUALIFICATION_KIND=candidate
make app-platform-attachments-check
```

The preflight is read-only and resolves deployment profile before profile-specific checks. Make
accepts no provider-mode or model-mode parameter. Deployment execution reads those optional
selectors from `.env/.finance.env`, then prompts for unresolved selectors. After displaying the
complete successful result, an explicit `app-platform-candidate-preflight` or
`app-platform-candidate-runs-preflight` run asks whether to preserve it under
`.operator-records/staging/preflight/<qualification-kind>/<run-id>/records/preflight-result.json`.
For `live`, resolution reads the version-controlled
`contracts/deployment/live-provider-configuration.v1.json`, verifies its active policy
digest, overlays optional `AIFA_MODEL_PROVIDER`, `AIFA_MODEL_MODE`, and `AIFA_MODEL` selectors from
`.env/.finance.env`, and uses `AIFA_PREDECESSOR_DEPLOYMENT_ID` only when the corresponding
deterministic operator-record path contains a successful credential-free Application Activation
Record. An absent, malformed, record-missing, or wrong-project selector causes one exact
deployment-ID prompt; no record path or implicit newest activation is accepted. Preflight then
inspects only Secret Manager metadata and requires a current operator rights/terms confirmation.
The configuration baseline owns neither the deployment target nor secret replication placement and
reads no historical qualification or historical cloud state. A missing enabled provider-secret
version is a valid `not_materialized` Stage 1 result and must be resolved by capability activation
before live attachments.
Approval writes one new owner-private mode-0600 historical record; a negative answer writes none.
The complete Candidate wizard preserves that record without a second prompt. No temporary
preflight-result copy or `PREFLIGHT_RESULT_FILE` Make parameter exists. Stage 3.1 discovers the
unique newest canonical durable record for the requested qualification kind by embedded
`resolved_at`, validates it against the current source/snapshot and Finance project, displays its
relevant non-secret values, and asks whether to bind that exact digest. Independent intent
execution uses the same path, and no incompatible newest result falls back to an older record.
Preflight requires working
GitHub CLI, active gcloud CLI, an active gcloud
project equal to `FA_GCP_PROJECT_ID`, and application-default authentication; exact GCP project
identity, billing, parent, lifecycle, and bootstrap-service readback against `.env/.gcp.env`; a
clean worktree whose exact `HEAD` equals its configured upstream; a non-`main` branch for
`candidate` or `main` for `release`; and the complete current M12 Terraform and two-attachment
contract gate. It does not print authenticated identities, billing details, access tokens, or raw
provider output and never changes the active gcloud configuration.

`QUALIFICATION_KIND=dirty` is the staging-only testing exception: it accepts `main` or any other
branch with a clean or modified worktree and digest-binds the exact local source snapshot. It does
not require `HEAD` to equal its upstream for preflight or intent creation. The dirty transaction can
exercise infrastructure and handoff machinery but cannot qualify Candidate or Release source,
count as a Release predecessor, or be promoted. The remote source-image stage separately requires
exact `HEAD` on the selected branch's upstream because GitHub cannot build local-only source;
uncommitted runtime changes are not included in its images.

Intent creation requires separate approval before provider inspection and before writing the exact
derived transaction. It creates owner-private mode-0600 records in ignored
`.operator-records/staging/{candidate|release|dirty}/<deployment-id>/`, segregates private Terraform
assets from records and handoff/readback documents, and never creates a mutable `latest` authority.
The attachment gate validates both roots, runs synthetic credential-free and live plans, rejects
partial/public/wrong network or identity posture, tests all-or-none provider normalization and
handoff construction, and exercises the application identity/runtime policy. Neither command
applies Terraform, registers an application, changes DNS/OAuth, or reads the former project.

Bundle import takes the immutable deployment ID, externally received Platform Integration Bundle
path, and App Platform-produced canonical digest. It does not accept an operator-selected Finance
integration-input path. The wrapper generates that versioned least-data projection through the
application package in a mode-0700 temporary directory, passes it to the independent infrastructure
package, persists the canonical mode-0600 transaction inputs, and removes the temporary projection
on success or failure.

Once the later Candidate workflow has populated build, foundation, knowledge, migration, and
integration records, validate the exact transaction rather than restating those values:

```bash
make app-platform-attachment-input-check DEPLOYMENT_ID=<exact-deployment-id>
```

Live transaction entry points first run `platform-connect-check`, which performs exact read-only
Finance project/API/Cloud Run service-agent readback. Their capability-specific validation remains
credential-free after that shared prerequisite gate. Deterministic compatibility targets such as
`app-platform-infrastructure-check`, `app-platform-foundation-check`, and
`app-platform-attachments-check` deliberately do not call a live provider and remain suitable for
CI.

The private `terraform/<plan-kind>/plan.tfplan` and `plan.json` files are Terraform assets. A
separate immutable validated-plan record binds both digests, exact intent/input digests, versions,
action counts, and policy result. The M12-W4 apply entry point rechecks those bindings, displays
the exact selected values and effects, obtains explicit approval, and applies only `plan.tfplan`
without replanning. M12-W4 owns the live credential-free Candidate deployment and its records.
M12-W5 may deploy a clean successor source after validating an eligible credential-free
Application Activation Record; it does not require the r35 SHA and does not restore
credential-free after successful live qualification.

M12-W5 Stage 1 profile resolution, Stage 3.1 immutable live intent, foundation secret metadata, and
post-migration capability activation are implemented and tested. The remaining execution changes
are live-aware resolution/apply/readback and live Candidate qualification. The capability operation
is a Finance Python operator step rather than Terraform ownership: it verifies exact positive
enabled provider versions without reading their payloads, reconfirms current rights, and writes its
own immutable record while creating no runtime binding or IAM grant. Attachment resolution will
reference that record by digest; it does not duplicate capability policy or rewrite a predecessor
resolution. Platform bundle acquisition and the remaining execution stages retain their current
ordering and ownership.

Plan policy refuses replacements by default. The standalone owner lifecycle creates no durable
Terraform bootstrap job, identity, secret, or database user. Existing r24 instances of those
superseded resources are residual managed state. The first successor foundation may retire only
the exact eight-resource set, with no creates, after a separate planning approval and a second
saved-plan apply approval. Before apply, the operator path proves the legacy PostgreSQL role owns
no objects or cross-database dependencies, removes its obsolete grants/settings through temporary
cleanup-verified Data API access, and only then lets Terraform delete its Cloud SQL IAM user. Since
Terraform apply is not atomic, a recovery plan may contain the exact surviving subset after a
partial provider apply. The applied transition verifies that none of the legacy addresses remains
in Terraform state; unrelated deletion still fails closed. This retirement is not performed by
`make bootstrap-owner`, and later deployments do not repeat it.

Bootstrap preserves that plan/apply separation while making the state bucket reusable across
immutable deployment transactions. Before planning, Finance reads the exact bucket and
`bootstrap/default.tfstate`. If both are absent, the transaction records `local_create`,
materializes the reviewed configuration with a local backend, applies once to a protected local
state path, checkpoints the exact plan/state lineage and serial, pushes that state through a
separate GCS backend context, and requires exact remote readback. If valid managed state is already
present, the transaction records `remote_reuse`, materializes a GCS-backed configuration, and plans
directly against the existing bucket. A bucket without its exact managed state, changed state
identity, unexpected state resource family, or changed/added/symbolic-linked configuration fails
closed. The checkpoint resumes an interruption after local apply without applying the plan twice.
`app-platform-layer-plan` and `app-platform-layer-apply` remain distinct expert interfaces. The
normal `app-platform-layer-deploy` interface preserves their separate approvals while sequencing
input, exact plan, apply without replanning, and output readback in one resumable invocation.

After an explicitly authorized later deployment, `make app-platform-attachments-readback` performs
only bounded `gcloud run services describe` and IAM-policy reads for both exact targets. It emits
one `finance-attachment-readback.v1` document only if both services are Ready and match the exact
Finance project, source/image, service account, Shared VPC, identity configuration, private ingress,
and edge caller. Supply `DEPLOYMENT_ID=<exact-deployment-id>`; the command creates canonical
`attachments/readback.v1.json` mode 0600 inside that transaction, refuses to overwrite it, and
reflects no provider values to the terminal. A missing or invalid target yields no partial document.

### Repeatable Candidate transaction

After the M12-W4 implementation revision is committed and pushed, run the owner-driven workflow:

```bash
make app-platform-candidate
```

The ten-stage wizard preflights the exact non-`main` revision; receives and application-validates
the Platform Integration Bundle against the independent digest returned by `platform-outputs`;
creates one immutable Candidate transaction; uses the intent-bound Make task to reuse, resume, or
explicitly dispatch and wait for the exact revision source-image workflow;
creates, reviews, and applies only saved plans for `bootstrap`, `delivery`, `foundation`, and
`attachments`; verifies image provenance and digest-preserving copies; guides a fresh Qdrant
release without persisting key payloads; delegates to the separate approval-gated
`app-platform-database-privileges` transaction; requires its verified grant and cleanup evidence
before executing the exact migration job; compiles the complete
handoff and stops at the App Platform boundary. Platform registration and read-only registration
verification are separate operator steps. After the route is active, `make bootstrap-owner` runs
the standalone one-time application lifecycle with temporary Data API/IAM database access and no
deployment transaction or App Platform task. Each
Terraform operation still presents its selected identity, project, source, layer, and effects and
requires explicit approval before provider access and mutation.

The same layer flow is available without the end-to-end wizard:

```bash
make app-platform-layer-deploy DEPLOYMENT_ID=<id> TERRAFORM_LAYER=bootstrap
make app-platform-layer-deploy DEPLOYMENT_ID=<id> TERRAFORM_LAYER=delivery
make app-platform-images-publish DEPLOYMENT_ID=<id>
make app-platform-layer-deploy DEPLOYMENT_ID=<id> TERRAFORM_LAYER=foundation
make finance-knowledge-release DEPLOYMENT_ID=<id>
make app-platform-database-privileges DEPLOYMENT_ID=<id>
make app-platform-migrate DEPLOYMENT_ID=<id>
make app-platform-attachment-resolution DEPLOYMENT_ID=<id>
make app-platform-layer-deploy DEPLOYMENT_ID=<id> TERRAFORM_LAYER=attachments
```

After the stepwise operator separately creates the handoff and App Platform registers the complete
generation, run `make bootstrap-owner`. The old bundle/digest-parameterized
local backend command is not a deployment interface: it could select SQLite on the operator laptop
and cannot reach the PSC-only Cloud SQL database.

`app-platform-images-publish`—and its singular `app-platform-image-publish` compatibility
alias—owns Artifact Registry Docker-helper readiness. The operator does not
run `gcloud auth configure-docker` separately: when a missing target requires a copy, the task
reuses an exact existing regional `gcloud` helper or asks before configuring and read-verifying it.
New single-manifest copies disable Buildx's index preference and require exact revision-tag
digest readback. A legacy wrapper created by the earlier default is reusable without mutation only
when it contains exactly the attested source manifest and that digest remains readable in the
Finance registry. Multi-child or unrelated wrappers fail closed. An exact publication replay
performs no Docker-configuration mutation.

Each layer invocation validates and skips exact completed stages. The individual
input/plan/apply/output tasks use the same logic: an exact stage reports `unchanged`, an absent stage
is created, and a partial or mismatched stage fails closed instead of being overwritten. Delivery
cannot start without bootstrap output, and foundation cannot start without delivery output and the
exact immutable image publication. Attachments additionally require complete foundation output and
the exact resolved knowledge, migration, image, identity, database, and Platform inputs for both
targets. Plans reconcile remote state with creates, no-ops, and layer-specific allow-listed
in-place updates; any delete, replacement, unsafe update, or resource-family drift is rejected
before apply, except for the separately approved exact legacy owner-bootstrap retirement or its
identity-validated residual recovery described above.

On a Terraform failure, normal mode reports the failed operation, exit code, and a bounded redacted
provider diagnostic. Development operators can add redacted command/root/timing context without
printing environments or Terraform stdout:

```bash
make app-platform-layer-deploy \
  DEPLOYMENT_ID=<id> TERRAFORM_LAYER=<layer>
```

The ignored transaction retains bundle/projection inputs, saved and rendered plans, plan/apply/
output records, Qdrant contract and least-data evidence, migration readback, attachment resolution,
target readback, handoff family, and qualification output under
`.operator-records/staging/candidate/<deployment-id>/`. Run
`make finance-knowledge-release DEPLOYMENT_ID=<id>` after foundation output. It derives the
transaction posture and computes a stable digest over the deployable collection artifacts and
qualification policy; evaluation rerun timestamps do not change that identity. If a directly
published release in the same Finance project has the exact digest and complete qualification and
key-cleanup evidence, the wizard displays its source deployment, endpoint, and runtime version and
asks whether to reuse it. Approval accesses only the enabled runtime-key version, performs exact
read-only target/version/current-and-rollback-collection/alias validation, and writes an explicit
source-evidence binding. It skips `qdrant-up`, `knowledge-finance`, `knowledge-tax`,
`knowledge-validate`, transfer, activation, rollback mutation, and release-key access.

No match, operator denial, drift, or incomplete cleanup follows the full publication flow. The
operator creates each Qdrant key and pastes it directly into the corresponding GCP Secret Manager
page. The wizard displays the static names `finance-staging-qdrant-runtime-api-key` and
`finance-staging-qdrant-release-api-key` and requires approval before opening the consoles; it does
not ask the operator to provide either name. No key payload is entered in the terminal or persisted
in a document. Qualification accesses selected versions through process substitution only. The
runtime key remains one positive enabled Secret Manager version, while every temporary release key
is revoked in Qdrant and its Secret Manager version destroyed immediately after successful
knowledge publication, before database migration and attachment resolution. Final application
qualification verifies rather than performs that cleanup.
`app-platform-candidate` delegates to this same Make interface.

`make app-platform-database-privileges DEPLOYMENT_ID=<id>` is the explicit prerequisite to
`app-platform-migrate`. It ports the M11 security sequence without importing former state: exact
application-owned SQL is displayed, separately approved, installed with a temporary operator IAM
database user and temporarily enabled Cloud SQL Data API. The operator behaviorally verifies the
exact IAM identity and `cloudsqlsuperuser` membership through a read-only Data API query rather
than relying on the Cloud SQL user-list role projection. It then runs the reviewed assertion
script and guarantees deletion/disablement plus provider readback. Immutable private
operation/result records make the task resumable and idempotent. Migration refuses missing or
mismatched result evidence and an active exact execution. For the same durable Cloud SQL database
it may offer the newest compatible successful local readback, but reuse requires separate approval
to run the current image's read-only schema/checkpoint verifier and another approval after its
successful provider readback. Approved reuse writes new transaction-local v2 evidence; missing,
declined, or explicitly bypassed reuse retains the idempotent migration prompt, while failed
verification stops without automatic mutation. Failed migration attempts remain bounded, and an
exact completed v2 result revalidates its provider execution without launching another job.
Set global `FA_DEBUG=1` in `.env/.gcp.env` for bounded phase, provider-exit, allow-listed
error-code, response-shape, and retry diagnostics across Terraform, database-privilege, and
migration operator flows; raw provider output, SQL, identities, environment values, and secrets
remain omitted.

Current App Platform `main` publishes registration and detachment entry points but does not publish
its already-designed reviewed whole-generation rollback/restoration lifecycle through the operator
Make/CLI surface. That limitation does not block credential-free or live-provider Candidate
qualification. It is an M12-W6 entry blocker: Accepted Source staging qualification cannot begin
until App Platform emits exact source- and generation-bound rollback/restoration evidence through a
supported interface and Finance validates that evidence. Finance never accepts an arbitrary
evidence path, treats product evidence as rollback proof, or invokes a Platform-internal module.

## Historical M11 Terraform

The remaining roots and runbooks below record the M11 IAP implementation. Their project inputs are
parameterized, but their Finance-owned VPC, IAP edge, and former lifecycle are historical inputs
and do not implement the M12 ADR-033/ADR-035 foundation.

This capability-owned Terraform implements the M11 staging foundation selected by accepted
ADR-030. It contains no secret payloads, service-account keys, or committed Terraform state. It
defines an on-demand, disposable `db-g1-small` demo runtime, three private non-HTTP Cloud Run
operator jobs, and separate-state private frontend/backend workload definitions. The workloads are
qualified through a reviewed create/deploy/no-direct-origin/destroy cycle and a later recreation;
the current disposable runtime is active for the qualified private-demo MVP. The repository also defines a
separate-state owner-only HTTPS/IAP edge with an API-only public-base-path rewrite. Its live OAuth,
edge, DNS, owner browser, no-bypass controls, and integrated product journeys are qualified for the
owner-only `credential_free` posture. The authoritative machine policy is
`contracts/deployment/infrastructure-policy.v1.json`. A separate owner-only OpenAI/Massive/Tavily
activation and rollback is repository-implemented but remains live-run pending; its machine policy
is `contracts/providers/live-mode.v1.json`.

The bootstrap, shared, and historical `db-f1-micro` staging roots were provisioned on 2026-11-10.
The corrected `db-g1-small` lifecycle and application workloads were applied, verified, destroyed,
and recreated for the qualified shared-knowledge release. The corrected frontend redirect and live
edge were qualified for revision `3327a231fcc197d4a8032de7b8a30523fecc1eda`. See
`docs/plans/015_M11_iap_protected_gcp_private_multi_user_deployment.md` for live
evidence and `backend/artifacts/release/deployment/demo-runtime-lifecycle.v1.json` for the
qualified lifecycle record.

## App Platform target-destruction guard

M12-W1 adds a credential-free pre-mutation guard for future App Platform-registered Finance
targets. `scripts/require-app-platform-detachment.sh` accepts exactly two local JSON documents:

1. short-lived Finance-normalized detachment evidence conforming to
   `contracts/deployment/app-platform-detachment-evidence.v1.schema.json`; and
2. the independently derived exact target/generation expectation conforming to
   `contracts/deployment/app-platform-destruction-expectation.v1.schema.json`.

The guard checks the environment, application, platform revision, generation and digest,
integration-bundle digest, suspended routing state, validity window of no more than ten minutes,
and exact `web`/`api` resource references. A missing, active, stale, partial, malformed, or
mismatched document exits nonzero before a caller can run `terraform init` or another
mutation-capable command. The guard performs no detachment, provider read, Terraform
initialization, cloud mutation, or Platform State access.

The normalized producer mapping still requires Finance/App Platform agreement before an external
Candidate operation. The committed evidence is synthetic; it does not authorize teardown. The M11
scripts below remain historical Finance-owned lifecycle entry points and are not evidence that a
new App Platform target exists.

Apply the roots in this order:

1. `bootstrap/` — import the operator-created bootstrap bucket and create separate staging and
   production state buckets.
2. `shared/` — enable approved APIs, create Artifact Registry, the USD 100 alert-only budget, and
   environment-bound GitHub Workload Identity Federation identities. Trust requires GitHub's
   immutable `OWNER@OWNER-ID/REPO@REPO-ID` subject plus independent numeric repository, owner,
   branch, and protected-environment checks.
3. `environments/staging/` — create the disposable isolated staging VPC, private Cloud SQL instance,
   workload identities, separate runtime/release Qdrant secret metadata with a single `us-west1`
   replica, optional disposable live-provider secret metadata, and digest-pinned managed-state
   operator jobs.
4. `environments/staging-workloads/` — after the grants and migration job pass, create the private,
   digest-pinned frontend and backend Cloud Run services in the separate `workloads` state prefix.
5. `environments/staging-edge/` — after the workloads are private and ready, create the global
   external HTTPS load balancer, managed certificate, exact base-path URL map, IAP policies, and
   IAP-only Cloud Run invoker bindings in the separate `edge` state prefix. Apply this root before
   changing DNS.

Use the reviewed lifecycle entry points from a clean merged `main` checkout:

```bash
make mirror-merged-main-images
make set-deployment-image-variables
export GCP_BACKEND_IMAGE="$(gh variable get GCP_BACKEND_IMAGE --repo hankgalt/ai_finance_assitant --env staging)"
export GCP_FRONTEND_IMAGE="$(gh variable get GCP_FRONTEND_IMAGE --repo hankgalt/ai_finance_assitant --env staging)"
infrastructure/terraform/scripts/demo-runtime-up.sh
make knowledge-release-staging
make rotate-qdrant-runtime-key-staging
make private-edge-up
make qualify-private-demo
make live-providers-staging-up
make live-providers-staging-down
make private-edge-down
infrastructure/terraform/scripts/demo-runtime-down.sh
```

`make qualify-private-demo` is the final assembled MVP gate and does not apply Terraform or mutate
cloud configuration. From clean merged `main`, it rechecks the exact deployed Artifact Registry
digests, private Cloud Run origins, IAP-only invocation, owner-only edge policy, active TLS
certificate, and `credential_free` workload configuration. It then opens a temporary headed Chrome
context for the owner to complete Google/IAP login and runs the critical Assistant/SSE,
Portfolio/Snapshot, Market, Goal, History, Inspector, readiness, and accessibility journeys. The
journey uses only a repository-owned synthetic Portfolio fixture and deletes only the Sessions it
created. It stores no browser authentication state, disables Playwright screenshots and traces, and
writes only a secret-free revision-scoped evidence record after every journey and cleanup check
passes.

`make live-providers-staging-up` is the separate owner-only live cutover. It requires the qualified
runtime and edge, confirms the OpenAI USD 20 provider-side hard limit and the selected account
rights, creates only Secret Manager metadata/IAM through Terraform, and sends the owner to the GCP
console to enter OpenAI, Massive, and Tavily keys. It observes only enabled numeric versions, then
applies the complete live workload and rechecks readiness, IAP admission, direct-origin denial,
OpenAI measured token usage, Massive provenance, and Tavily attribution. `make
live-providers-staging-down` restores credential-free mode before deleting the three disposable
provider secret resources and their versions. Neither path changes DNS, OAuth, IAP membership,
application Principal behavior, or the existing `openai_live` implementation.

`make private-edge-up` requires the disposable runtime to be ready. It refreshes the shared OAuth
secret metadata without a payload, then pauses for the owner to create the external OAuth client and
enter its secret directly in Secret Manager. The procedure observes only the positive numeric
secret version, applies a displayed saved edge plan before DNS, derives the backend service's
generated IAP audience, and restricts the workload update plan to the backend service. It then sets
the non-secret GitHub client-ID, secret-version, and audience variables, asks the owner to add the
single Squarespace A record, and qualifies TLS, redirects, IAP, owner admission, unmatched-path
denial, direct-origin denial, and drift. After Google reports the managed certificate `ACTIVE`, the
procedure allows a bounded 30-minute serving-propagation window and requires an anonymous IAP
challenge before browser verification. The frontend's canonical trailing-slash redirect remains
relative so the public HTTPS origin is preserved behind the load balancer. The procedure writes
only secret-free revision-scoped evidence.

`make private-edge-down` first requires the owner to remove the Squarespace record, restores the
workload's fail-closed audience, verifies the non-secret GitHub audience variable, and destroys only
the edge state after the exact confirmation phrase. It deliberately retains the shared OAuth secret
container and does not destroy the application runtime. Neither procedure reads, prints, exports,
or stores the OAuth secret payload.

Use `make set-deployment-image-variables DEPLOYMENT_ENVIRONMENT=production` for the only other
accepted GitHub environment.

`mirror-merged-main-images.sh` refuses a dirty checkout, fast-forwards `main`, verifies GitHub and
GCP authentication, and mirrors both merged-main GHCR manifests into Artifact Registry without
changing their digests. An already-correct SHA tag is reported and skipped; a conflicting tag is
rejected rather than overwritten. `set-deployment-image-variables.sh [environment]` accepts only
`staging` or `production` and defaults to `staging`; it resolves those mirrored manifests, writes
both non-secret digest references to that GitHub environment, and requires exact readback.
Repeating either script against identical state
performs no branch switch, pull, Docker-authentication update, manifest copy, or GitHub-variable
write. GitHub environment variables do not enter the calling shell automatically, so the explicit
exports remain required before the lifecycle entry point unless the operator chooses to paste both
references at its prompts.

The up wizard checks the exact owner identity and both pinned Artifact Registry images, refreshes the
persistent bootstrap/shared foundation, and applies only displayed saved plans. It creates an empty
`db-g1-small` instance with no automated backups, PITR, final backup, retained backup, or deletion
protection. The operator then enters the Qdrant key directly in Secret Manager. The wizard observes
only its numeric version, installs reviewed least-privilege PostgreSQL grants through a temporary
Data API path, removes the owner elevation, executes the migration job, deploys the separate-state
workloads, and verifies their digest, readiness, ingress, disabled default URL, and absence of an
anonymous invoker.

After the runtime is ready, `make knowledge-release-staging` transfers only missing approved
Finance/Tax current and rollback snapshots, reruns the fixed qrels remotely, activates the current
aliases, proves rollback/restoration, and requires the runtime key's write attempt to return 403.
The temporary manage/write release key is entered only in its separate Secret Manager resource,
revoked in Qdrant after qualification, and then destroyed in Secret Manager. The generated
revision-scoped evidence contains no key payload.

After a qualified knowledge release, `make rotate-qdrant-runtime-key-staging` performs only the
focused runtime-key change. It creates no Cloud SQL, networking, job, frontend, or knowledge
resource. The wizard qualifies a new read-only key from Secret Manager, requires a saved plan whose
only managed difference is the backend's numeric Qdrant secret version, verifies the private
backend and credential-free provider boundary, then updates the non-secret GitHub version variable.
The old key/version remain available for rollback until cutover passes; only then does the operator
revoke the old Qdrant key and separately confirm destruction of the old Secret Manager version.
The live run writes a unique secret-free evidence record under
`backend/artifacts/knowledge/deployment/`.
Revision `86146b6227285015665b84cbfa3f4ce0395cd618` qualified that live path from secret version 1
to version 2: the new key read the active collections and received HTTP 403 on the non-mutating
write probe, Terraform changed only the backend version reference, private/provider controls
remained intact, the GitHub version selector matched, and the revoked old key plus old stored
version were removed. The evidence is
`backend/artifacts/knowledge/deployment/staging-runtime-key-rotation-86146b6227285015665b84cbfa3f4ce0395cd618-v1-to-v2.json`.

The down wizard first applies a displayed non-destructive transition plan that removes any live
deletion guards while preserving the observed database tier. It then displays separate workload and
staging destroy plans and requires the exact phrase `DESTROY EMPTY-DEMO-RUNTIME`. It destroys the
workload state before the managed-state plan. Cloud SQL data, operator jobs, service identities,
both Qdrant secrets/versions, and any live-provider secrets/versions are deleted. Google may
temporarily retain the VPC, allocated
private-service range, and Service Networking connection; the wizard treats this as success only
when those are the exact remaining Terraform resources and Cloud SQL/workload inventories are
empty. Protected Terraform state, Artifact Registry, WIF, the budget, shared non-secret
configuration, and the separately managed Qdrant cluster remain. The script never accepts a
service-account key or secret payload. If live-provider secrets existed, they are destroyed with
the runtime and the four non-secret GitHub live-mode/version selectors are reset to credential-free
and `0` so the next plan cannot reference deleted versions.

`terraform plan` is credentialed through short-lived GitHub OIDC only after the local bootstrap has
created WIF and the protected GitHub environment. No workflow in this slice performs
`terraform apply`. The `staging` GitHub environment must provide `GCP_BACKEND_IMAGE` and
`GCP_FRONTEND_IMAGE` as full merged-main references pinned by `@sha256:` in the approved Artifact
Registry, plus non-secret numeric `GCP_QDRANT_SECRET_VERSION`, before the expanded staging plans run.
When live mode is active, the same environment additionally stores `GCP_LIVE_PROVIDER_MODE=live`
and the positive numeric `GCP_OPENAI_SECRET_VERSION`, `GCP_MASSIVE_SECRET_VERSION`, and
`GCP_TAVILY_SECRET_VERSION` selectors. These are deployment selectors, not credentials or new
application environment names. Rollback sets the mode to `credential_free` and each unused version
selector to `0`.

Cloud Run rejected the first operator-job apply because the multi-container jobs combined a GHCR
backend with a GCR proxy. Backend and frontend merged-main manifests are now mirrored through the
repeatable script above without digest changes into the existing immutable `aifa-containers`
Artifact Registry, and Terraform rejects another mixed-registry input before apply. The pinned
proxy mirror is managed separately and must retain the digest recorded in the staging Terraform
root.

The Cloud SQL jobs and backend workload use Direct VPC egress, private IP, and Cloud SQL Auth Proxy automatic IAM
authentication. Their passwordless DSN is configuration, not a credential, and is not stored in
Secret Manager. The Qdrant runtime and offline release keys instead use separate standard Secret
Manager resources with user-managed replication restricted to `us-west1`; Cloud Run can access
only the pinned numeric runtime version. Terraform, GitHub, plans, logs, and repository artifacts
never receive either payload.

`scripts/qualify-cloud-sql-recovery.sh` is retained as deferred post-MVP hardening evidence. Do not
run it as part of the private-demo create/destroy lifecycle. It does not replace the explicit
destroy confirmation and its incomplete backup/PITR qualification is not an MVP gate.
