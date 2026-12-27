# BL-004 — Operator-reviewed Artifact Registry image retention

**Status** — Slice 1's read-only preview is implemented, and staging Candidate r45 passed the
[Slice 2 preview gate](#slice-2-staging-candidate-preview-evidence). Accepted-main Release
validation follows the preview merge. The staging cleanup and recovery flow is implemented in
Slices 3 and 4. The dedicated staging bucket and scoped IAM are provisioned and verified.
Live removal awaits HO approval of an exact plan.

**Branch** — Keep BL-004 slice commits on `feat/image-retention-review`, targeting `main`.

[Backlog entry](../../06_backlog.md#bl-004--operator-reviewed-artifact-registry-image-retention) ·
[Delivery scope and sequencing](../../04_implementation_plan.md#selected-delivery-maintenance) ·
[Milestone dashboard](../README.md)

## Scope and entry conditions

Provide a standalone cleanup task and run the same review and execution flow in each eligible
Finance deployment cycle after publishing or revalidating the exact images and before applying the
foundation layer. The first delivery is read-only. It uses a staging Candidate on the exact
clean, pushed work branch, with a staging Release check after merge. A later staging slice enables
removal only after the Human Operator (HO) approves the exact removal plan. Publication approval,
preview acknowledgement, and removal approval are distinct decisions.
[Finance deployment entry points](../../../Makefile) · [Image publication](../../../infrastructure/python/src/finance_assistant_infrastructure/image_publication.py)

The design follows PR-018 and QR-015, Finance ownership under ADR-033, and exact Candidate, Release,
and rollback bindings under ADR-036. Use EVAL-21-07 and EVAL-21-08 for lifecycle safety and evidence
traceability. This work item has its own preview exit gate below. Production adoption follows the
existing M13 entry gates and requires separate approval for removal in production.
[Requirements](../../01_requirements_specification.md) ·
[Repository layout](../../repository_layout.md) ·
[ADR-033](../../adr/0033-greenfield-finance-application-state.md) ·
[ADR-036](../../adr/0036-separate-environment-capability-from-application-release.md) ·
[EVAL-21](../../05_evaluation_strategy.md#eval-21-app-platform-adoption-gate) ·
[M13 entry gates](../017_M13_app_platform_production_activation.md#dependencies-and-entry-gates)

Derive the environment, project ID and number, region, repository, exact source revision, and
packages from the validated Finance deployment intent, Platform integration readback, image policy,
and successful publication record. Scope the review to `finance-assistant-backend` and
`finance-assistant-frontend` in that environment's `finance-containers` repository. The pinned
`cloud-sql-proxy` image follows its existing publication policy. GHCR source images, Platform-owned
registries and fixture packages, and the M14 former project sit outside this scope.
[Finance image policy](../../../contracts/deployment/app-platform-images.v1.json)

## Retention rule

Target five deployable versions per package in each environment's registry. Identify a version by
its full registry path, package, and digest. Count a version once even when multiple tags or
deployment records reference it. Protect the required versions first, then fill the remaining
slots with the newest deployable versions by registry upload time. Break ties by digest. Two
older protected versions leave three slots for recent versions. Keep every protected version if
the protected set exceeds five and report the overflow. Treat manifests required by a retained
image as dependencies. Count a verified legacy wrapper and its child as one deployable build and
keep every digest needed by a retained tag, runtime, or provenance binding.

| Protect | Required readback |
| --- | --- |
| Images just published or revalidated | The exact staging intent and successful image-publication record, corroborated by current registry digests and source-tag bindings. |
| Active or callable images | Current Cloud Run traffic, including split traffic and tagged zero-traffic revisions, plus configured Jobs and pending or running Executions that use either package. Resolve each reference to its digest. |
| Rollback and recovery images | The selected retained Application Releases and Registration Generations, corroborated by Finance records and provider target readback. Keep the reviewed image until explicitly retired. |
| In-flight and still-eligible Candidates | Exact source, deployment, and image bindings, including Candidate baselines still required for production selection. Retain a version until the applicable recovery or qualification authority releases its use. |
| Explicit operator pins | Exact Finance publication, verified backend and frontend digests, and their revision tag bindings. An explicit pin can protect a diagnostic publication. |
| Dependencies of retained images | Registry manifest and index relationships, including shared child manifests and required provenance references. Keep child manifests out of independent removal proposals. |

Prove protection coverage for the environment across operator sessions and worktrees. Slice 1 uses
a current owner-reviewed, registry-scoped protection record because one checkout's immutable Finance
records cannot establish cross-session completeness. The operator validates the named Finance
publications and accepted registration bindings against the exact registry and Cloud Run readback.
See the [operator input and replay instructions](../../../infrastructure/python/README.md) for the
private record formats and freshness rule. Use an independent pin record for explicit owner
selections and bind its canonical digest to the complete lifecycle review before offering proposals.
Missing evidence, ambiguous tags or manifests, or changed generation or traffic results block
removal proposals for the affected package. A first deployment can report
no live protection only when provider and lifecycle evidence agree. The read-only report marks
otherwise eligible tagged versions as blocked while tags are immutable. After staging cleanup is
enabled, its review can propose those versions subject to the explicitly approved temporary
policy change and the same retention and protection checks.
[Artifact Registry tag rules](https://docs.cloud.google.com/artifact-registry/docs/docker/names#container_image_versions)

## Make tasks and module responsibilities

| Make task | Behavior |
| --- | --- |
| `app-platform-images-publish DEPLOYMENT_ID=<id>` | Existing entry point. Publish or reuse exact images, verify provider readback, and preserve the existing publication result and output. |
| `deploy-prepare-finance DEPLOYMENT_ID=<id>` | Check for an outstanding cleanup reservation before bootstrap. Invoke the shared staging cleanup flow after successful publication or verified reuse and before foundation. A declined approval skips cleanup and continues deployment. |
| `app-platform-image-retention-review DEPLOYMENT_ID=<id>` | Read-only Make task for the exact replay and optional evidence acknowledgement. Validate the existing publication for that deployment and derive the target from the record. |
| `app-platform-image-retention-report DEPLOYMENT_ID=<id>` | Standalone read-only report from an existing published staging Candidate or Release. Use its validated publication to select the registry and protect its images. Collect fresh registry, runtime, pin, and lifecycle evidence and print the preview without prompting or writing a record. |
| `app-platform-image-retention-cleanup DEPLOYMENT_ID=<id>` | Standalone task. Use a valid published staging Candidate or Release to derive scope, show the grouped review with the exact proposed removals, then ask for HO approval. On decline, exit successfully with cleanup skipped. On approval, invoke the same deletion and policy-restoration flow as deployment. |
| `app-platform-image-retention-recover DEPLOYMENT_ID=<id>` | Review the exact outstanding reservation and require HO confirmation before restoring tag immutability. Verify retained digests and tags before releasing the reservation. |
| `app-platform-deployment-status` | Identify the Finance staging deployment serving on Cloud Run while reviewing protection. Derive its target pair from local Finance operator records and match both serving revisions and images to one transaction. Report its source, acceptance, and recorded qualification. The task supplies a deployment ID for review and creates no registry-wide protection declaration. |
| `app-platform-image-retention-check` | Credential-free verification for the planner, provider adapters, operator flow, and Make integration. Run alongside existing `infrastructure-python-check` and `delivery-check`. |

Deployment status is optional operator context. The cleanup flow takes the Finance deployment ID
from the operator or the current deployment cycle and verifies its own protection coverage. Finance
operator records provide the recorded deployment identity, source, acceptance, and qualification
generation. The status task adds live Finance Cloud Run readback to identify the deployment
serving both Finance targets. A claim about the current shared-edge route or Platform registration
generation requires current App Platform evidence from a separate operator surface.

| Module or existing seam | Responsibility |
| --- | --- |
| `infrastructure/python/src/finance_assistant_infrastructure/image_retention.py` | Calculate one deterministic preview from normalized inventory and protection facts. Own ranking, manifest dependencies, overflow, and per-package blocked results. |
| `infrastructure/python/src/finance_assistant_infrastructure/image_retention_readback.py` | Adapt the read-only registry and Cloud Run interfaces. Consume complete pages, validate scope and references, and project only the metadata used by the planner. |
| `infrastructure/python/src/finance_assistant_infrastructure/image_retention_operator.py` | Load the exact deployment context, collect lifecycle readbacks, check for drift, present the read-only preview, and handle acknowledgement. |
| `infrastructure/python/src/finance_assistant_infrastructure/image_retention_cleanup.py` | Own one shared flow for plan review, approval, exclusion, verified removal, and policy restoration. |
| `infrastructure/python/src/finance_assistant_infrastructure/image_retention_cleanup_provider.py` | Use the approved staging cleanup identity for conditional Cloud Storage lock operations and exact Artifact Registry writes. |
| Existing `image_publication.py`, `cloud_run_readback.py`, and `operator_records.py` | Reuse publication verification, provider command and diagnostics conventions, and private record storage. Keep retention evidence separate from immutable publication and qualification records. |

The read-only `preview` interface accepts the exact deployment context and injectable record store,
provider readback, diagnostics, and clock. It returns a `RetentionPreview` containing
the verified scope and source, observation time, coverage, and per-package results. Each result
shows protected and retained digests with reasons, remaining capacity or overflow, exact proposed
removals, and any provider blockers. The in-cycle preview includes the full image reference, tags,
and upload time. The standalone report shows the registry once, groups images by review outcome,
and displays only each image's tags, `package@sha256:...` label, and upload time.
The later mutation interface takes one single-use approval bound to the canonical plan digest and
the current operator session. The plan identifies the staging project, region, repository, package,
digest, and every affected tag. It records the starting policy and the planned temporary change
for a tagged batch. Publication approval and preview acknowledgement grant no removal authority.

## Provider APIs

| API | Planned use |
| --- | --- |
| Artifact Registry `repositories.get` | Verify ownership labels, location, format, and immutable-tag posture on the exact repository. [Repository readback](https://docs.cloud.google.com/artifact-registry/docs/reference/rest/v1/projects.locations.repositories/get) |
| Artifact Registry repository update | Slice 4 only. Use `gcloud artifacts repositories update REPOSITORY --project=PROJECT --location=LOCATION` with `--no-immutable-tags` before an approved tagged batch and `--immutable-tags` during restoration. Read back `dockerConfig.immutableTags` on the exact repository after each change. [Update repository settings](https://docs.cloud.google.com/artifact-registry/docs/repositories/update-repo-settings) |
| Artifact Registry `dockerImages.list`, `dockerImages.get`, and package `tags.list` | Follow every page token. Read digests, upload times, media types, manifest relationships, and complete tag-to-version bindings. Resolve manifest gaps through the existing digest-pinned registry readback path where possible. Fail closed on an unresolved relationship. [Image listing](https://docs.cloud.google.com/artifact-registry/docs/reference/rest/v1/projects.locations.repositories.dockerImages/list) · [Image metadata](https://docs.cloud.google.com/artifact-registry/docs/reference/rest/v1/projects.locations.repositories.dockerImages) · [Tag listing](https://docs.cloud.google.com/artifact-registry/docs/reference/rest/v1/projects.locations.repositories.packages.tags/list) |
| Cloud Run Services, Revisions, Jobs, and Executions read APIs | Enumerate the approved consumer scope, inspect current traffic and revision tags, and bind each relevant runtime container to its exact image digest. Include configured Jobs and nonterminal Executions. Resolve provider fields to the actual deployed digest before comparing them with registry bindings. [Revisions](https://docs.cloud.google.com/run/docs/managing/revisions) · [Revision readback](https://docs.cloud.google.com/run/docs/reference/rest/v2/projects.locations.services.revisions/get) · [Executions](https://docs.cloud.google.com/run/docs/reference/rest/v2/projects.locations.jobs.executions/list) |
| Existing Finance records and accepted App Platform readbacks | Verify active and retained Registration Generation, workload targets, rollback selection, and pending or eligible Candidate references. Consume bounded readback results, with App Platform using its own operator identity for Platform-owned state. |
| Artifact Registry image version deletion and operation readback | Slice 4 only. Pass the fully qualified `LOCATION-docker.pkg.dev/PROJECT/REPOSITORY/IMAGE@sha256:DIGEST` to `gcloud artifacts docker images delete`. Use `--delete-tags` for a tagged digest only when every affected tag is approved and the mutable policy is verified. Wait for completion and verify the exact digest and tags are absent. [Image deletion](https://docs.cloud.google.com/sdk/gcloud/reference/artifacts/docker/images/delete) |
| Cloud Storage object preconditions | Use the dedicated Finance staging coordination bucket. Create a single live lock per repository with a generation-zero precondition, read back the exact generation and approved plan, and release conditionally after verified restoration. The bucket contains recovery metadata and protects it against replacement by concurrent sessions. [Cloud Storage preconditions](https://docs.cloud.google.com/storage/docs/request-preconditions) |

Use the existing operator adapters where they expose complete, exact metadata. Use an approved
scoped API adapter when those commands omit required fields or pagination. Keep authenticated
provider payloads and credentials out of terminal output and operator evidence. Follow the
[diagnostic logging standard](../../engineering/error_handling_and_diagnostic_logging.md) for
expected refusals and correlation of unexpected provider errors.

## Operator execution flow

The current preview collects fresh evidence and can ask the HO whether to save it. A declined or
blocked preview leaves deployment to its ordinary gates. The standalone report uses an existing
publication and prints the read-only view without prompting or recording qualification evidence.

Both cleanup entry points use the same sequence when the reviewed staging cleanup policy
is installed. See the [operator setup](../../../infrastructure/python/README.md#approval-gated-staging-image-cleanup)
for the dedicated bucket and scoped identity. The setup is independent of Terraform state storage.

1. **Resolve scope.** The standalone task uses the specified published staging transaction. The
   deployment path uses its own successful publication or revalidation before foundation. A failed
   or disproven publication stops deployment before its next mutation.
2. **Show the grouped review and ask for approval.** Verify coverage and present the retained,
   proposed, and withheld versions. Show the exact digests, complete tag lists, and any temporary
   policy change in the plan. With no verified proposals, finish the review without asking for
   deletion approval. Approval defaults to No. A decline, empty answer, end of input, or
   non-interactive invocation yields `skipped` with no policy change or deletion. The standalone
   task exits successfully. The deployment path resumes at its next normal gate.
3. **Reserve the repository and revalidate.** After approval, acquire a shared staging repository
   lock before the final readback. The lock must cover image publication, repository configuration,
   deployment image selection, Candidate qualification references, and rollback operations across
   sessions. The deployment gate checks the shared lock before bootstrap. The HO must pause any
   path outside the lock, including separately owned App Platform registration and rollback
   operations, until cleanup or recovery finishes. Withhold removal if an actor cannot honor
   exclusion or if an automatic registry cleanup policy is active.
   Recheck repository settings, tag bindings, protected references, and manifest dependencies
   against the approved plan. Any unplanned change invalidates the approval and requires a fresh
   preview and approval.
4. **Open the tagged-deletion window.** Record enough recovery state to restore the repository
   policy before applying a tagged batch. With the shared lock held, temporarily disable immutable
   tags on the exact approved repository and read back the disabled setting. Confirm the expected
   policy change and unchanged target bindings before deletion. An untagged-only batch uses the
   existing immutable posture.
5. **Delete and verify the approved versions.** Use their digests and the approved tag lists.
   Wait for each provider operation and verify the exact versions and tags are absent. Verify
   that retained versions, tag bindings, and required manifests remain intact. On a partial or
   uncertain result, stop the batch and preserve its verified outcomes.
6. **Restore and verify the repository.** After any attempted policy change, restore immutability
   and independently verify it before releasing the lock, including after a failure. An
   interrupted run must leave a recoverable record visible to the next session. The recovery flow
   restores and verifies policy before allowing ordinary mutations. If restoration or the
   deployment's required images cannot be verified, stop before the next deployment mutation and
   report the unresolved result. Any later deletion attempt needs a fresh preview and approval.

Record the deployment and source, verified scope and protected references, approval or skip,
provider outcomes, and verified final policy as least-data private evidence. Preserve the
publication and qualification records and append outcomes per attempt.

## Ordered slices

| Slice | Delivery and exit gate |
| --- | --- |
| 1. Staging preview implementation | Implemented on the work branch. The deterministic planner, read-only adapters, grouped standalone report, and in-cycle review use the same protection inputs. Credential-free tests exercise protected images, incomplete or changed coverage, and skip. |
| 2. Staging Candidate preview evidence | Passed on the exact clean, pushed staging Candidate r45 before merge. The acknowledged preview verified registry-wide protection coverage and consistent image, tag, settings, and runtime readback. See the [Slice 2 evidence](#slice-2-staging-candidate-preview-evidence). |
| 3. Staging mutation, exclusion, and recovery design | Keep immutable tags as the Terraform-managed steady state. The HO selected a dedicated Finance staging Cloud Storage bucket and a maintenance window for operations that cannot honor its lock. The separately approved bucket, IAM, and cleanup identity passed the [coordination setup check](#staging-coordination-setup). |
| 4. Approval-gated staging cleanup | The standalone task and shared deployment flow are implemented. Deterministic tests cover decline, exact approval, drift, deletion, and verified restoration and recovery. Live qualification awaits an exact HO removal approval. |
| 5. Production adoption | After the M13 operator path and environment are authorized, independently qualify production preview with production records and registry. Production deletion requires its own tag-policy, deletion-identity, exclusion, recovery, and exact removal approvals. |

## Slice 2 staging Candidate preview evidence

On December 26, 2026 Pacific time, the Human Operator approved image publication and reviewed the
staging protection scope for Candidate `20261227T001225Z-dee4a9a20420-r45` at exact Finance source
`dee4a9a2042001b8d555631a7b2a7376b8c3315c`. The Candidate used the credential-free preflight
profile for publication and preview. The accepted App Platform bundle bound source
`7cbe9e3353109d69d5ac8f4c3c8aff39b1679947` and generation 39. The source images built, passed
scanning, and were attested and published in the
[Candidate image workflow](https://github.com/hankgalt/ai_finance_assitant/actions/runs/52029626344).
The Finance publication digest was
`sha256:ca4558548b8c714a56631adcd1dcceef0ad66fede22061efba3bf33241e09654`.

The operator ran `make app-platform-candidate-preflight QUALIFICATION_KIND=candidate`,
`make app-platform-deployment-intent QUALIFICATION_KIND=candidate TARGET_ENVIRONMENT=staging`,
and `make source-images-create` for the exact source. For r45, the operator ran
`app-platform-bundle-import`, `app-platform-images-publish`, and
`app-platform-image-retention-review` through Make with its exact deployment ID. The
credential-free preflight was selected interactively after an initial invocation stopped at the
profile prompt. The Candidate stopped after the acknowledged preview, before foundation and
workload activation. It supplied retention preview evidence for EVAL-21-07/08.

The review verified active Release r44, eligible Candidates r35 and r42, pending Candidate r45,
and the five approved operator pins. The registry scope was
`us-west1-docker.pkg.dev/comfforts-aifa-stg-a1b2c3/finance-containers`. The readbacks at
`2026-12-27T00:15:49Z` and `2026-12-27T00:16:34Z` agreed on repository settings, the full
manifest and tag inventory, and Cloud Run bindings. Each Finance package had 46 manifests,
36 deployable versions, and seven protected versions, two above the target. Immutable tags
blocked 29 otherwise eligible versions per package. The preview withheld zero versions for
unverified protection and proposed zero removals.

The Candidate's private `records/` directory retains the acknowledged preview,
`image-retention-slice-2-baseline.v1.json`, and `image-retention-slice-2-verification.v1.json`.
The evidence applies to its exact source, publication, and preview. The accepted-main Release
check remains a separate post-merge gate.

## Post-merge staging Release check

Run the preview through the staging Release path on the exact accepted `main` revision that contains
the change. Apply the existing Release source and operator approval gates and record independent
registry and protection readbacks. Bind the evidence to the accepted source and Release deployment
ID. Record that result on the BL-004 work branch as a post-merge check. The Slice 2 exit gate uses
the pre-merge Candidate result.

## Verification and evidence

- Run the focused retention check and existing infrastructure and delivery gates. Test per-package
  counting and ordering, duplicate tags, wrapper and shared manifests, protected overflow,
  active traffic and tagged revisions, Job and Candidate references, and missing or stale
  retention evidence. Cover unchanged publication, preview replay, standalone reporting, and
  active deployment discovery through their Make paths.
- Before enabling deletion, exercise both entry points with deterministic adapters. Verify that
  decline exits successfully standalone and continues a deployment, without repository writes in
  either case. Test exact approval binding, refusal on drift or unavailable exclusion, an
  untagged-only batch, verified mutability before tagged deletion, deleted digest and tag
  absence, retained manifest and tag survival, and restoration after success, partial failure,
  or interruption. Test that unverified restoration blocks subsequent deployment mutation.
- The Slice 2 Candidate record identifies exact Finance source and deployment, staging environment,
  registry and packages, coverage, counts and reasons, operator decision, and observed provider
  results. After image publication or revalidation, capture the registry baseline before the
  read-only preview and check it again before the next deployment mutation, or bracket an exact
  read-only replay for the same Candidate. Retain the acknowledged preview and record commands,
  warnings, skips, and limitations. A blocked or skipped preview remains useful evidence of refusal.
  The Slice 2 exit requires verified protection coverage and consistent registry readback.

### Slice 4 deterministic verification

The implementation worktree on `feat/image-retention-review` at base `98dacad` passed these
local checks with the cleanup changes present.

| Command | Result |
| --- | --- |
| `make app-platform-image-retention-check` | 45 passed, including both Make flows, approval binding, exact lock and deletion requests, settings drift, restoration, and recovery. |
| `make infrastructure-python-check` | Format, lint, and type checks passed. 522 tests passed. |
| `make delivery-check` | 52 passed. |
| `make app-platform-contracts-check` | 24 handoff and 5 detachment tests passed. |
| `make app-platform-infrastructure-check` | Six Terraform configurations validated with their backends disabled. Three synthetic plans and 89 additional tests passed. |
| `make backend-check` | Format, lint, and type checks passed. 593 tests passed, 10 skipped, and 4 were deselected. |

This verifies implementation with deterministic adapters. Live removal and accepted-main staging
Release validation are pending.

### Staging coordination setup

On December 26, 2026 Pacific time, the HO authorized provisioning in Finance staging. The setup
at implementation commit `ce9b1a8993381c955697e0ef08a57ca3abb3180b` used published Candidate
`20261227T001225Z-dee4a9a20420-r45` to confirm the staging project and `us-west1` scope. The
dedicated bucket has uniform bucket-level access and enforced public access prevention. IAM
conditions restrict the new Storage grants to the bucket metadata and exact lock object. The
cleanup service account's Artifact Registry role is bound on `finance-containers`, and the
staging operator can mint an access token for that account. It has no user-managed keys.

The live setup check verified the six repository permissions through `testIamPermissions`, then
created an empty lock probe, read its generation as the operator, verified duplicate acquisition
was refused, and released the exact generation. Both identities verified the lock was absent.
`make app-platform-image-retention-guard DEPLOYMENT_ID=20261227T001225Z-dee4a9a20420-r45`
passed with the installed mode-0600 policy and immutable tags enabled. The operator's private
`coordination-setup.v1.json` records the scope and outcomes. The check made no registry settings
changes or deletions.
