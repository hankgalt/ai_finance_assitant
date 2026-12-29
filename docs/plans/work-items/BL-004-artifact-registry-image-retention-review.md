# BL-004 — Operator-reviewed Artifact Registry image retention

**Status** — Complete for staging as of December 29, 2026. See the
[staging completion record](#staging-completion-record). Production adoption is a
[follow-on under M13](../017_M13_app_platform_production_activation.md#dependencies-and-entry-gates).

**Delivery** — [PR #156](https://github.com/hankgalt/ai_finance_assistant/pull/156) merged into
`main` at `d3f528184d52be2192a63f0d294cf7bce9eef5b4`.

[Backlog entry](../../06_backlog.md#bl-004--operator-reviewed-artifact-registry-image-retention) ·
[Delivery scope and sequencing](../../04_implementation_plan.md#selected-delivery-maintenance) ·
[Milestone dashboard](../README.md)

## Scope and entry conditions

The standalone staging cleanup task and eligible Finance staging deployments use the same
review and removal flow. Deployment runs it after publishing or revalidating the exact images
and before applying the foundation layer. The Human Operator (HO) approves the exact removal
plan before the task removes images. Image publication, shared protection publication or renewal,
saving the report, and removal have separate approval boundaries.
[Finance deployment entry points](../../../Makefile) · [Image publication](../../../infrastructure/python/src/finance_assistant_infrastructure/image_publication.py)

The design follows PR-018 and QR-015, Finance ownership under ADR-033, and exact Candidate, Release,
and rollback bindings under ADR-036. Use EVAL-21-07 and EVAL-21-08 for lifecycle safety and evidence
traceability. The staging completion record links each exit gate to its verification evidence.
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

Once protection and retention are verified, select up to five of the oldest eligible digests per
package for each cleanup plan. The HO can change the per-package limit with `MAX_REMOVALS` in
`.env/.operator.env` or with a Make parameter that takes precedence. Break upload-time ties within
each package by digest. Show extra eligible digests as deferred for this run. Withheld proposals
still indicate unverified removal eligibility. Bind the effective limit and selected digests to
the same approval plan and recheck them under the staging lock.

| Protect | Required readback |
| --- | --- |
| Images just published or revalidated | The exact staging intent and successful image-publication record, corroborated by current registry digests and source-tag bindings. |
| Active or callable images | Current Cloud Run traffic, including split traffic and tagged zero-traffic revisions, plus configured Jobs and pending or running Executions that use either package. Resolve each reference to its digest. |
| Rollback and recovery images | The selected retained Application Releases and Registration Generations, corroborated by Finance records and provider target readback. Keep the reviewed image until explicitly retired. |
| In-flight and still-eligible Candidates | Exact source, deployment, and image bindings, including Candidate baselines still required for production selection. Retain a version until the applicable recovery or qualification authority releases its use. |
| Explicit operator pins | Exact Finance publication, verified backend and frontend digests, and their revision tag bindings. An explicit pin can protect a diagnostic publication. |
| Dependencies of retained images | Registry manifest and index relationships, including shared child manifests and required provenance references. Keep child manifests out of independent removal proposals. |

Prove protection coverage for the environment across operator sessions and worktrees. The owner
publishes a reviewed declaration to the dedicated staging bucket as a versioned protection
generation. The generation binds the declared Finance publications, registration references,
operator pins, exact registry inventory and tag bindings, and current Cloud Run image references.
Readback changes invalidate the declaration independently of elapsed time. For changes invisible
to provider readback, including rollback selections and Candidate eligibility, invalidate the
shared generation before changing the reference set. See the
[operator workflow](../../../infrastructure/python/README.md#shared-staging-protection-review)
for the draft, publish, and invalidation steps.
Missing evidence, ambiguous tags or manifests, or changed generation or traffic results block
removal proposals for the affected package. A first deployment can report
no live protection only when provider and lifecycle evidence agree. The standalone review marks
otherwise eligible tagged versions as blocked while tags are immutable. The staging cleanup task
can propose those versions subject to the explicitly approved temporary policy change and the same
retention and protection checks.
[Artifact Registry tag rules](https://docs.cloud.google.com/artifact-registry/docs/docker/names#container_image_versions)

## Make tasks and module responsibilities

| Make task | Behavior |
| --- | --- |
| `app-platform-images-publish DEPLOYMENT_ID=<id>` | Existing entry point. Publish or reuse exact images, verify provider readback, and preserve the existing publication result and output. |
| `deploy-prepare-finance DEPLOYMENT_ID=<id>` | Check for an outstanding cleanup reservation before bootstrap. Invoke staging cleanup after publication and before foundation. A declined removal approval skips cleanup and continues deployment. |
| `app-platform-image-retention-review` | Report current staging retention for the serving deployment or the selected ID. Offer any needed protection update for approval and read back the shared generation before displaying the report. Saving the report is optional. |
| `app-platform-image-retention-cleanup` | Use a valid published staging Candidate or Release to derive scope. Resolve protection approval and verify the stored generation before displaying the report. Ask for separate approval of the exact proposed removals. |
| `app-platform-image-retention-guard` | Check the selected staging registry for an outstanding reservation and verify immutable tags when the cleanup policy is configured. Deployment supplies its own transaction before publication. |
| `app-platform-image-retention-protection-publish` | Reconcile the local draft with current registry, runtime and lifecycle references. On explicit approval, conditionally publish the shared generation under the staging lock. |
| `app-platform-image-retention-protection-refresh` | Carry forward the reviewed generation after one verified publication. Under the staging lock, prove the publication accounts for the entire registry change set and add its pending reference. Unexpected changes require a new reviewed snapshot. |
| `app-platform-image-retention-protection-invalidate` | Conditionally replace the shared review with an invalidation generation before a lifecycle change that other operators cannot observe in registry or runtime readback. |
| `app-platform-image-retention-recover` | Review the exact outstanding reservation and require HO confirmation before restoring tag immutability. Verify retained digests and tags before releasing the reservation. |
| `app-platform-deployment-status` | Identify the Finance staging deployment serving on Cloud Run while reviewing protection. Derive its target pair from local Finance operator records and match both serving revisions and images to one transaction. Report its source, acceptance, and recorded qualification. The task supplies a deployment ID for review and creates no registry-wide protection declaration. |
| `app-platform-image-retention-check` | Credential-free verification for the planner, provider adapters, operator flow, and Make integration. Run alongside existing `infrastructure-python-check` and `delivery-check`. |

Review defaults to the local deployment matched to both currently serving Cloud Run revisions
using the deployment-status readback. Cleanup, guard, and recovery default to the local published
staging Candidate or Release with the latest intent approval time, breaking ties by numeric
attachment revision. Use `DEPLOYMENT_ID=<id>` to select a specific transaction, including recovery
for an older reservation. The standalone tasks validate publication and integration records
independently of the current Git checkout. The deployment path passes its own exact transaction to
the guard and cleanup.

The cleanup flow verifies its own protection coverage. Finance operator records provide the
deployment identity, source, acceptance, and qualification generation. The status task adds live
Finance Cloud Run readback to identify the deployment serving both Finance targets. A claim about
the current shared-edge route or Platform registration generation requires current App Platform
evidence from a separate operator surface.

| Module or existing seam | Responsibility |
| --- | --- |
| `infrastructure/python/src/finance_assistant_infrastructure/image_retention.py` | Calculate one deterministic preview from normalized inventory and protection facts. Own ranking, manifest dependencies, overflow, and per-package blocked results. |
| `infrastructure/python/src/finance_assistant_infrastructure/image_retention_readback.py` | Adapt the read-only registry and Cloud Run interfaces. Consume complete pages, validate scope and references, and project only the metadata used by the planner. |
| `infrastructure/python/src/finance_assistant_infrastructure/image_retention_operator.py` | Load the deployment context, resolve any needed protection approval and readback for both entry points, and display and optionally save the standalone report. |
| `infrastructure/python/src/finance_assistant_infrastructure/image_retention_cleanup.py` | Own the shared removal flow and dispatch protection-only operations. Bind removal approval to the shared generation verified for the report and recheck it under the cleanup reservation. |
| `infrastructure/python/src/finance_assistant_infrastructure/image_retention_cleanup_provider.py` | Use the approved staging cleanup identity for conditional Cloud Storage lock and protection operations and exact Artifact Registry writes. |
| Existing `image_publication.py`, `cloud_run_readback.py`, and `operator_records.py` | Reuse publication verification, provider command and diagnostics conventions, and private record storage. Keep retention evidence separate from immutable publication and qualification records. |

The read-only `preview` interface accepts the exact deployment context and injectable record store,
provider readback, diagnostics, and clock. It returns a `RetentionPreview` containing
the verified scope and source, observation time, coverage, and per-package results. Each result
shows protected and retained digests with reasons, remaining capacity or overflow, exact proposed
removals, and any provider blockers. The standalone preview prints the reference deployment ID and
registry on stdout. For each package, its reference image comes first, followed by protected
images, dependencies, and remaining groups. Each group shows the tags, full `package@sha256:...`
label, and upload time in a borderless table, ordered by newest upload first. The cleanup review
presents the proposed removals first in its grouped tables.
The later mutation interface takes one single-use approval bound to the canonical plan digest and
the current operator session. The plan identifies the staging project, region, repository, package,
digest, and every affected tag. It records the starting policy and the planned temporary change
for a tagged batch. Publication approval and preview acknowledgement grant no removal authority.

## Provider APIs

| API | Use in staging |
| --- | --- |
| Artifact Registry `repositories.get` | Verify ownership labels, location, format, and immutable-tag posture on the exact repository. [Repository readback](https://docs.cloud.google.com/artifact-registry/docs/reference/rest/v1/projects.locations.repositories/get) |
| Artifact Registry repository update | Slice 4 only. Use `gcloud artifacts repositories update REPOSITORY --project=PROJECT --location=LOCATION` with `--no-immutable-tags` before an approved tagged batch and `--immutable-tags` during restoration. Read back `dockerConfig.immutableTags` on the exact repository after each change. [Update repository settings](https://docs.cloud.google.com/artifact-registry/docs/repositories/update-repo-settings) |
| Artifact Registry `dockerImages.list`, `dockerImages.get`, and package `tags.list` | Follow every page token. Read digests, upload times, media types, manifest relationships, and complete tag-to-version bindings. Resolve manifest gaps through the existing digest-pinned registry readback path where possible. Fail closed on an unresolved relationship. [Image listing](https://docs.cloud.google.com/artifact-registry/docs/reference/rest/v1/projects.locations.repositories.dockerImages/list) · [Image metadata](https://docs.cloud.google.com/artifact-registry/docs/reference/rest/v1/projects.locations.repositories.dockerImages) · [Tag listing](https://docs.cloud.google.com/artifact-registry/docs/reference/rest/v1/projects.locations.repositories.packages.tags/list) |
| Cloud Run Services, Revisions, Jobs, and Executions read APIs | Enumerate the approved consumer scope, inspect current traffic and revision tags, and bind each relevant runtime container to its exact image digest. Include configured Jobs and nonterminal Executions. Resolve provider fields to the actual deployed digest before comparing them with registry bindings. [Revisions](https://docs.cloud.google.com/run/docs/managing/revisions) · [Revision readback](https://docs.cloud.google.com/run/docs/reference/rest/v2/projects.locations.services.revisions/get) · [Executions](https://docs.cloud.google.com/run/docs/reference/rest/v2/projects.locations.jobs.executions/list) |
| Existing Finance records and accepted App Platform readbacks | Verify active and retained Registration Generation, workload targets, rollback selection, and pending or eligible Candidate references. Consume bounded readback results, with App Platform using its own operator identity for Platform-owned state. |
| Artifact Registry image version deletion and operation readback | Slice 4 only. Pass the fully qualified `LOCATION-docker.pkg.dev/PROJECT/REPOSITORY/IMAGE@sha256:DIGEST` to `gcloud artifacts docker images delete`. Use `--delete-tags` for a tagged digest only when every affected tag is approved and the mutable policy is verified. Wait for completion and verify the exact digest and tags are absent. [Image deletion](https://docs.cloud.google.com/sdk/gcloud/reference/artifacts/docker/images/delete) |
| Cloud Storage object preconditions | Use the dedicated Finance staging coordination bucket. Create a single live lock per repository with a generation-zero precondition, read back the exact generation and approved plan, and release conditionally after verified restoration. Read and update the separate protection object with generation preconditions. Abort cleanup if its approved protection generation is displaced. [Cloud Storage preconditions](https://docs.cloud.google.com/storage/docs/request-preconditions) |

Use the existing operator adapters where they expose complete, exact metadata. Use an approved
scoped API adapter when those commands omit required fields or pagination. Keep authenticated
provider payloads and credentials out of terminal output and operator evidence. Follow the
[diagnostic logging standard](../../engineering/error_handling_and_diagnostic_logging.md) for
expected refusals and correlation of unexpected provider errors.

## Operator execution flow

Standalone review and both cleanup entry points collect fresh evidence and follow the same
protection approval flow before displaying the report. If coverage needs an update, verify the
repository and carry the baseline forward only when the selected publication accounts for the
entire registry change. Check the saved digest and tag membership, permit only exact publication
tags and linked manifests, preserve reviewed lifecycle references and pins, and add the selected
publication as pending when absent. A legacy baseline without matching membership or other drift
requires a verified local draft of the complete protection scope.

Ask separately to publish the first baseline or renew the existing baseline. After approval,
recheck the same evidence, conditionally write under a protection-only staging reservation, and
verify the stored generation. Re-read the live facts before displaying the report. On decline,
refusal, or a non-interactive run, show the inventory with any remaining coverage blockers.
Saving the standalone report in the selected deployment's private records is a separate decision.

Both cleanup entry points use the same sequence when the reviewed staging cleanup policy
is installed. See the [operator setup](../../../infrastructure/python/README.md#approval-gated-staging-image-cleanup)
for the dedicated bucket and scoped identity. The setup is independent of Terraform state storage.

1. **Resolve scope.** The standalone task uses the latest published staging transaction by default
   or the exact transaction selected by `DEPLOYMENT_ID`. The deployment path uses its own successful
   publication or revalidation before foundation. A failed or disproven publication stops
   deployment before its next mutation.
   Resolve protection approval as described above using the same selected transaction.
2. **Show the grouped review and ask for removal approval.** Use the verified shared generation
   to present the retained, proposed, and withheld versions. Each group has a table with complete
   tags, full image digests, and upload times. Show any temporary policy change in the plan.
   With no verified proposals, finish without asking for deletion approval. Approval defaults to
   No. With an empty plan, a decline, end of input, or a non-interactive invocation, preserve the
   registry settings and images. Any separately approved protection update remains in effect.
   The standalone task exits successfully. The deployment path resumes at its next normal gate.
3. **Reserve the repository and revalidate.** After approval, acquire a shared staging repository
   lock before the final readback. The lock must cover image publication, repository configuration,
   deployment image selection, Candidate qualification references, and rollback operations across
   sessions. The deployment gate checks the shared lock before bootstrap. The HO must pause any
   path outside the lock, including separately owned App Platform registration and rollback
   operations, until cleanup or recovery finishes. Withhold removal if an actor cannot honor
   exclusion or if an automatic registry cleanup policy is active.
   Recheck repository settings, tag bindings, protected references, manifest dependencies, and
   the exact shared protection generation against the approved plan. Any unplanned change
   invalidates the approval and requires a fresh preview and approval.
4. **Open the tagged-deletion window.** Record enough recovery state to restore the repository
   policy before applying a tagged batch. With the shared lock held, display the disabling phase,
   temporarily disable immutable tags on the exact approved repository, and read back the setting.
   Confirm the expected policy change and unchanged target bindings before deletion. An untagged-only
   batch uses the existing immutable posture.
5. **Delete and verify the approved versions.** Use their digests and the approved tag lists.
   Wait for each provider operation and verify the exact versions and tags are absent. Verify
   that retained versions, tag bindings, and required manifests remain intact. During the batch,
   compare against the inventory minus verified approved removals and keep the same protection
   generation. The resulting inventory mismatch makes that generation unusable for later cleanup.
   On a partial or uncertain result, stop the batch and preserve its verified outcomes.
6. **Restore and verify the repository.** After any attempted policy change, display the restoration
   phase, restore immutability, and independently verify it before releasing the lock, including
   after a failure. An interrupted run must leave a recoverable record visible to the next session.
   The recovery flow restores and verifies policy before allowing ordinary mutations. If restoration or the
   deployment's required images cannot be verified, stop before the next deployment mutation and
   report the unresolved result. Any later deletion attempt needs a fresh preview and approval.

Record the deployment and source, verified scope and protected references, approval or skip,
provider outcomes, and verified final policy as least-data private evidence. Preserve the
publication and qualification records and append outcomes per attempt.

## Staging completion record

| Exit gate | Completion evidence |
| --- | --- |
| 1. Staging preview implementation | The planner, read-only adapters, and standalone review merged into `main` through PR #156. [Credential-free checks](#slice-4-deterministic-verification) exercised retention, changed or incomplete coverage, and skip behavior. |
| 2. Staging Candidate preview | [Candidate r45](#slice-2-staging-candidate-preview-evidence) passed the pre-merge preview gate with verified registry-wide protection and consistent image, tag, settings, and runtime readbacks. [Candidate r50](#pre-merge-candidate-qualification) subsequently passed live staging qualification. |
| 3. Staging coordination and recovery design | The staging bucket, scoped IAM, cleanup identity, and conditional reservation passed the [coordination setup check](#staging-coordination-setup). The [shared protection generation](#shared-protection-generation-verification) passed live readback. |
| 4. Approval-gated staging cleanup | [Four approved tagged and untagged batches](#slice-4-live-staging-cleanup-evidence) verified removal of 40 distinct digests and immutable tags at completion. [Deterministic checks](#slice-4-deterministic-verification) covered separate approvals, drift, restoration, and interruption recovery. |
| Accepted-main staging Release check | [Release r52](#post-merge-staging-release-check) qualified at merged `main`. The read-only retention report verified immutable tags and withheld proposals after runtime references changed. Earlier approved batches supplied the deletion evidence. |

Production adoption, originally planned as Slice 5, is deferred to
[M13](../017_M13_app_platform_production_activation.md#dependencies-and-entry-gates) for separate
review and approval.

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
profile prompt. This preview run stopped after the acknowledgement, before foundation and workload
activation. It supplied retention preview evidence for EVAL-21-07/08.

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
The evidence applies to its exact source, publication, and preview.

### Pre-merge Candidate qualification

Staging Candidate `20261228T035205Z-5a5bf244dc91-r50` qualified at
`2026-12-28T04:15:52.015863Z` on Finance branch source
`5a5bf244dc91cd70b5d1389377fc06ed377749d8` with the owner-only `live/openai_live` profile.
Its bundle bound App Platform source `7cbe9e3353109d69d5ac8f4c3c8aff39b1679947` at generation 40
with `accepted` and `unqualified` posture, which the Candidate gate permits. Its handoff used
`listed` catalogue visibility. All 20 required outcomes and qualification cleanup passed with
zero failures, warnings, or skips. The private r50 transaction retains the validated
`qualification/candidate-result.v1.json` record.

## Post-merge staging Release check

Staging Release `20261229T012943Z-d3f528184d52-r52` qualified at
`2026-12-29T01:46:10.587467Z` on accepted Finance `main` source
`d3f528184d52be2192a63f0d294cf7bce9eef5b4` with the owner-only `live/openai_live` profile.
Its bundle bound accepted and qualified App Platform source
`266076edf18c2798a3c573f2ca8572a5b548681b`. Registration generation 42 bound digest
`sha256:065a2c3bfb0a6e2d0a0c2313abcd14879ef210334424678fb9466d66f70d863b`.
The handoff used `listed` catalogue visibility. All 20 required outcomes and qualification
cleanup passed with zero failures, warnings, or skips. The record loader rebound
`qualification/release-result.v1.json` to r52's immutable intent, publication, activation,
and other bound inputs.

On December 29, 2026 UTC, `make app-platform-deployment-status FA_DEBUG=0` matched both live
Finance Cloud Run targets to r52 and reported `accepted`, `qualified`, and generation 42.
App Platform's local `make platform-generation-status ENVIRONMENT=staging` also reported
generation 42. Its registration pointer matched r52's recorded generation digest.

The post-merge retention check ran
`make app-platform-image-retention-review DEPLOYMENT_ID=20261229T012943Z-d3f528184d52-r52 FA_DEBUG=0`
without terminal input. Artifact Registry readback showed immutable tags enabled and 32
deployable versions per package. The report showed five protected and 26 withheld digests
per package, with zero proposed removals. Live runtime references had changed since the shared
protection review, so the report correctly withheld proposals. A future removal requires verified
protection coverage and separate removal approval.

The r50 and r52 cleanup records report `declined` and `skipped` for image removal. The
[four earlier approved staging batches](#slice-4-live-staging-cleanup-evidence) supply the
removal and immutable-tag verification. This closes the accepted-main staging Release check.

## Verification and evidence

- The retention, infrastructure, and delivery checks covered shared generation reuse, publication
  carry-forward, refusal on registry or runtime drift, report ordering, optional evidence saving,
  active deployment discovery, and retention and removal limits across both packages. The
  fixtures included manifest dependencies, protected overflow, Cloud Run traffic, Jobs, and
  Candidate references.
- Standalone and deployment cleanup tests exercised separate renewal and removal approvals,
  successful exits on decline, preservation of approved renewal, exact batch revalidation,
  tagged and untagged deletion, retained digest and tag verification, and restoration or refusal
  after failures. Unverified restoration blocks the next deployment mutation.
- The Slice 2 record binds r45's deployment, source, registry scope, acknowledged preview, and
  provider readback. The bracketing registry and protection readbacks verified consistent evidence
  with complete coverage for the preview.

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

The later worktree at `527f39404e3ccd3c746aa17c801a8de34b9fff91` passed the following checks.
The renewal tests verify that the stored generation is available before the report, that removal
requires its own approval, and that a changed generation invalidates an approved removal plan.

| Command | Result |
| --- | --- |
| `make app-platform-image-retention-check` | 104 passed. |
| `make infrastructure-python-check` | Formatting, lint, and type checks passed. 597 tests passed. |
| `make delivery-check` | 52 passed. |
| `make app-platform-contracts-check` | 24 handoff and 5 detachment tests passed. |

At that PR head, GitHub reported 11 successful checks and skipped `build-scan-publish`.
All four commands in the later table also passed on merged `main` at `d3f5281` with the same counts.

### Slice 4 live staging cleanup evidence

The private cleanup results under each staging Candidate's
`records/image-retention-cleanup.<attempt-id>.v1.json` bind the deployment ID, Finance source,
publication, approved plan, and verified result. Each of the four results recorded HO approval,
verified the exact approved digest removals, and verified that immutable tags were enabled at
completion. The batches removed 40 distinct digests across the two Finance packages.

| Staging Candidate | Finance source | Recorded UTC | Backend removed | Frontend removed | Tagged digests in batch |
| --- | --- | --- | ---: | ---: | ---: |
| `20261227T001225Z-dee4a9a20420-r45` | `dee4a9a2042001b8d555631a7b2a7376b8c3315c` | 2026-12-27 21:35 | 5 | 5 | 10 |
| `20261228T013244Z-0c0a248eadfe-r47` | `0c0a248eadfe7b4c118723bd3dee1efeab415c7d` | 2026-12-28 01:40 | 5 | 5 | 0 |
| `20261228T024115Z-bf172f7e6188-r48` | `bf172f7e618867ec8058614c8bdd6dc7a3ee0504` | 2026-12-28 02:48 | 5 | 5 | 10 |
| `20261228T031555Z-527f39404e3c-r49` | `527f39404e3ccd3c746aa17c801a8de34b9fff91` | 2026-12-28 03:23 | 5 | 5 | 0 |

The tagged batches exercised temporary tag mutability and verified restoration. The untagged
batches used the existing immutable posture. Candidate r49 reached the Finance handoff with
`catalogue_visibility=listed`. Its cleanup result and handoff establish Finance preparation
evidence. Platform registration and Candidate qualification have separate records and gates.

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

### Shared protection generation verification

The worktree at base `a9396e3` passed `make app-platform-image-retention-check` (68 tests),
`make infrastructure-python-check` (545 tests plus formatting, lint, and types),
`make delivery-check` (52 tests), and `make app-platform-contracts-check` (29 tests). The test
adapters verified generation-conditional writes, invalidation, registry and runtime drift,
protection replacement after plan approval, and reuse of unchanged evidence after time elapsed.

The HO approved extending the dedicated staging bucket's conditional IAM to the exact shared
protection object. Readback verified that both the operator and the cleanup service account could
look up its live generation and that the original lock grants remained in place. A live read-only
capture verified the draft's Finance publication and registration bindings. The HO confirmed the
scope and approved publishing generation `1798404612861677`. A subsequent
`make app-platform-image-retention-review` selected serving staging Release r44 and verified that
generation with 36 deployable versions per package, zero withheld, and 29 blocked by immutable tags
per package. Immutable tags remained enabled. The reservation guard passed after publication.
