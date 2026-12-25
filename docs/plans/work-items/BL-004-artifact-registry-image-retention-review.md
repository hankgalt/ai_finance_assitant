# BL-004 — Operator-reviewed Artifact Registry image retention

**Status** — Slice 1 implemented on the work branch. Staging Candidate evidence is the Slice 2
exit gate. Accepted-main Release validation follows merge.

**Branch** — Keep BL-004 slice commits on `feat/image-retention-review`, targeting `main`.

[Backlog entry](../../06_backlog.md#bl-004--operator-reviewed-artifact-registry-image-retention) ·
[Delivery scope and sequencing](../../04_implementation_plan.md#selected-delivery-maintenance) ·
[Milestone dashboard](../README.md)

## Scope and entry conditions

Add a retention review to the Finance deployment operator after it publishes or revalidates the
exact image digests and before it applies the foundation layer. The review runs inside each eligible
deployment cycle. The selected delivery uses a staging Candidate on the exact clean, pushed work
branch. Scope the first delivery to an inventory and preview using read-only access. The staging
Release check runs after merge. Publication approval, preview acknowledgement, and approval of an
exact removal plan are distinct operator decisions.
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
no live protection only when provider and lifecycle evidence agree. Mark older tagged versions
blocked by provider policy while the repository uses immutable tags.
[Artifact Registry tag rules](https://docs.cloud.google.com/artifact-registry/docs/docker/names#container_image_versions)

## Make tasks and module responsibilities

| Make task | Planned behavior |
| --- | --- |
| `app-platform-images-publish DEPLOYMENT_ID=<id>` | Existing entry point. Publish or reuse exact images, verify provider readback, and preserve the existing publication result and output. |
| `deploy-prepare-finance DEPLOYMENT_ID=<id>` | Insert the retention review after successful publication or verified reuse and before foundation. Candidate and accepted-main Release reuse the same step. |
| `app-platform-image-retention-review DEPLOYMENT_ID=<id>` | Read-only Make task for the in-cycle review or an exact replay. Validate the existing publication for that deployment and derive the target from the record. Accept no independent registry, package, tag, or digest selector. |
| `app-platform-image-retention-report DEPLOYMENT_ID=<id>` | Standalone read-only report from an existing published staging Candidate or Release. Use its validated publication to select the registry and protect its images. Collect fresh registry, runtime, pin, and lifecycle evidence and print the preview without prompting or writing a record. |
| `app-platform-image-retention-check` | Credential-free verification for the planner, provider adapters, operator flow, and Make integration. Run alongside existing `infrastructure-python-check` and `delivery-check`. |

| Module or existing seam | Responsibility |
| --- | --- |
| `infrastructure/python/src/finance_assistant_infrastructure/image_retention.py` | Calculate one deterministic preview from normalized inventory and protection facts. Own ranking, manifest dependencies, overflow, and per-package blocked results. |
| `infrastructure/python/src/finance_assistant_infrastructure/image_retention_readback.py` | Adapt the read-only registry and Cloud Run interfaces. Consume complete pages, validate scope and references, and project only the metadata used by the planner. |
| `infrastructure/python/src/finance_assistant_infrastructure/image_retention_operator.py` | Load the exact deployment context, collect lifecycle readbacks, check for drift, present the preview, and handle skip or review. Add removal orchestration and its separate permission boundary only in the approved deletion slice. |
| Existing `image_publication.py`, `cloud_run_readback.py`, and `operator_records.py` | Reuse publication verification, provider command and diagnostics conventions, and private record storage. Keep retention evidence separate from immutable publication and qualification records. |

The read-only `preview` interface accepts the exact deployment context and injectable record store,
provider readback, diagnostics, and clock. It returns a `RetentionPreview` containing
the verified scope and source, observation time, coverage, and per-package results. Each result
shows protected and retained digests with reasons, remaining capacity or overflow, exact proposed
removals, and any provider blockers. The in-cycle preview includes the full image reference, tags,
and upload time. The standalone report shows the registry once, groups images by review outcome,
and displays only each image's tags, `package@sha256:...` label, and upload time.
The later mutation interface takes one typed, purpose-bound approval of the canonical removal plan
and returns verified outcomes for that plan. Use a single-use approval limited to the current
operator session. Require a distinct removal confirmation after publication approval or preview
acknowledgement.

## Provider APIs

| API | Planned use |
| --- | --- |
| Artifact Registry `repositories.get` | Verify ownership labels, location, format, and immutable-tag posture on the exact repository. [Repository readback](https://docs.cloud.google.com/artifact-registry/docs/reference/rest/v1/projects.locations.repositories/get) |
| Artifact Registry `dockerImages.list`, `dockerImages.get`, and package `tags.list` | Follow every page token. Read digests, upload times, media types, manifest relationships, and complete tag-to-version bindings. Resolve manifest gaps through the existing digest-pinned registry readback path where possible. Fail closed on an unresolved relationship. [Image listing](https://docs.cloud.google.com/artifact-registry/docs/reference/rest/v1/projects.locations.repositories.dockerImages/list) · [Image metadata](https://docs.cloud.google.com/artifact-registry/docs/reference/rest/v1/projects.locations.repositories.dockerImages) · [Tag listing](https://docs.cloud.google.com/artifact-registry/docs/reference/rest/v1/projects.locations.repositories.packages.tags/list) |
| Cloud Run Services, Revisions, Jobs, and Executions read APIs | Enumerate the approved consumer scope, inspect current traffic and revision tags, and bind each relevant runtime container to its exact image digest. Include configured Jobs and nonterminal Executions. Resolve provider fields to the actual deployed digest before comparing them with registry bindings. [Revisions](https://docs.cloud.google.com/run/docs/managing/revisions) · [Revision readback](https://docs.cloud.google.com/run/docs/reference/rest/v2/projects.locations.services.revisions/get) · [Executions](https://docs.cloud.google.com/run/docs/reference/rest/v2/projects.locations.jobs.executions/list) |
| Existing Finance records and accepted App Platform readbacks | Verify active and retained Registration Generation, workload targets, rollback selection, and pending or eligible Candidate references. Consume bounded readback results, with App Platform using its own operator identity for Platform-owned state. |
| Artifact Registry `packages.versions.delete` and operation readback | Future approved slice only. Delete the exact version by digest using the separately authorized deletion identity. Use the provider's tagged-version option only when the repository permits it and every affected tag is approved. Wait for the returned operation, then verify the exact version and tag state. [Version deletion](https://docs.cloud.google.com/artifact-registry/docs/reference/rest/v1/projects.locations.repositories.packages.versions/delete) · [Immutable-tag constraints](https://docs.cloud.google.com/artifact-registry/docs/docker/names#container_image_versions) |

Use the existing operator adapters where they expose complete, exact metadata. Use an approved
scoped API adapter when those commands omit required fields or pagination. Keep authenticated
provider payloads and credentials out of terminal output and operator evidence. Follow the
[diagnostic logging standard](../../engineering/error_handling_and_diagnostic_logging.md) for
expected refusals and correlation of unexpected provider errors.

## Operator execution flow

1. Admit the deployment through the existing preflight and source checks. Publish or revalidate
   the exact images, then bind the retention review to the successful image-publication record.
   A publication failure remains a deployment stop.
2. Read the registry inventory and all protected references. Recheck scope, traffic, generation,
   and lifecycle bindings across the inventory read. Show retained images and reasons, counts,
   proposed removals, and blocked rows. A blocked or skipped review produces a bounded result.
3. In preview mode, offer the Human Operator (HO) an optional acknowledgement with skip as the
   default. A replay collects fresh evidence. The deployment proceeds through its ordinary gates
   after an acknowledged, skipped, or blocked preview. For an ad hoc review, the standalone
   report can use a previously published deployment without checking out its source or starting a
   deployment. The standalone report has no qualification status.
4. Once deletion is separately enabled, show and require explicit HO approval of the exact
   environment, repository, package, digest and tag list, bound to the plan digest. A non-interactive
   run skips deletion. Establish a shared exclusion mechanism with publication, image selection,
   and rollback operations. Acquire it before the final recheck and hold it through verification.
   A scope, tag, policy, dependency, or protected-reference change invalidates the approval. If the
   deployment actors cannot share that protection, keep deletion disabled.
5. Apply only the approved digest removals with scoped credentials. Wait for each provider result
   and verify the expected absences and retained references. On partial failure, stop the removal
   batch and preserve the verified outcomes. A retry uses a fresh preview and approval. If the
   operator cannot verify an image required for the deployment, stop before its next mutation.
6. Record the source and deployment ID, verified scope, coverage and blockers, protected digests,
   exact plan and approval if applicable, and verified outcomes as least-data private operator
   evidence. Use create-only records per attempt and preserve historical publication and
   qualification records.

## Ordered slices

| Slice | Delivery and exit gate |
| --- | --- |
| 1. Staging preview implementation | Implemented on the work branch. The private protection review supplies cross-session coverage, and the deterministic planner and read-only adapters run after publication. Credential-free tests cover both staging paths, incomplete or changed coverage, and skip. |
| 2. Staging Candidate preview evidence | Before merge, collect separately authorized evidence from a staging Candidate at the exact clean, pushed `feat/image-retention-review` revision. Compare image versions, tag bindings, and repository settings around the preview. Record protection coverage, outcomes, skips, and blockers. Verified Candidate preview evidence closes the selected preview work. |
| 3. Staging tag policy and removal design | Separately approve the repository policy, exact deletion identity, and shared exclusion mechanism. If tagged deletion is selected, review an environment-scoped Terraform plan that permits it while preserving the repository, verified revision-tag bindings, and digest-pinned runtime references. Review any IAM or Terraform apply separately. |
| 4. Approved staging removal | Add and qualify the exact approval, recheck, delete, and post-delete readback path after the preceding decisions. A separate HO confirmation is required for each exact removal plan. |
| 5. Production adoption | After the M13 operator path and environment are authorized, independently qualify the production preview using production records and registry. Keep production in preview mode until it has its own tag-policy, deletion-identity, and removal approvals. |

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
  retention evidence. Cover unchanged publication, preview replay, and standalone reporting
  through their Make paths.
- Before enabling deletion, use deterministic adapters to prove exact approval binding, refusal on
  drift or an unavailable exclusion mechanism, no mutation on skip or ambiguity, protected digest
  survival, and bounded recovery from partial removal and verification errors.
- The Slice 2 Candidate record identifies exact Finance source and deployment, staging environment,
  registry and packages, coverage, counts and reasons, operator decision, and observed provider
  results. After image publication or revalidation, capture the registry baseline before the
  read-only preview and check it again before the next deployment mutation, or bracket an exact
  read-only replay for the same Candidate. Retain the acknowledged preview and record commands,
  warnings, skips, and limitations. A blocked or skipped preview remains useful evidence of refusal.
  The Slice 2 exit requires verified protection coverage and consistent registry readback.
