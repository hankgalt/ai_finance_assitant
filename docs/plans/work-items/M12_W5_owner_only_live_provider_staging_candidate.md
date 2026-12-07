# M12-W5 — Owner-only live-provider staging Candidate

Parent milestone: [M12 — App Platform staging adoption](../016_M12_app_platform_staging_adoption.md#m12-w5--owner-only-live-provider-staging-candidate)

Branch: `feat/platform-adoption-qualification`

Status: **current — all six implementation checkpoints completed and deterministically tested;
stepwise live Candidate deployment and qualification pending**.

This file owns the detailed implementation order, checkpoint status, operational dependencies, and
exit gate for M12-W5. The parent M12 plan owns the Work-Item outcome, scope, dependencies,
qualification semantics, and relationship to M12-W4 and M12-W6.

## Ordered implementation plan

M12-W5 extends the successful credential-free execution in place. It does not add a parallel
live-provider deployment workflow or a top-level stage between preflight and Platform bundle
acquisition. The implementation checkpoints are ordered as follows:

Implementation status on 2026-12-07: all six checkpoints are implemented and deterministically
tested on the M12-W5 work branch. Stage 1 resolves the profile before profile-specific checks, reads the closed
version-controlled configuration-only contract from `contracts/deployment/`, resolves the exact
eligible credential-free predecessor through a file selector or prompt, performs only
metadata-level Secret Manager inspection, requires current operator rights confirmation, and emits
a no-overwrite mode-0600 result. The single `app-platform-registration-verify` command creates or
exactly reuses the prerequisite after registration and complete target readback without requiring
qualification. Stage 3.1 discovers the newest approved durable preflight record for the requested
qualification kind, validates it against the current source and Finance project, displays its
relevant non-secret values for approval, and binds an exact canonical copy and digest into the
immutable live intent/profile transaction. Foundation now derives the stable provider IDs from the
version-controlled configuration, cross-checks a live transaction's copied preflight binding, and
declares three regional, deletion-protected Secret Manager containers with durable labels and
non-secret output readback. The post-migration capability operator binds the exact intent,
preflight requirements, foundation output, current repository policy/configuration, and migration
readback; pauses for direct Secret Manager payload entry only when a version is absent; verifies
three positive enabled versions without payload access; reconfirms provider-specific rights and
limits; displays the closed record; and writes it only after approval. It creates no runtime
binding or IAM grant. Checkpoint 5 creates a release-specific resolution, attaches the exact
backend-only provider projection, and proves the applied complete set. Checkpoint 6 selects the
existing qualification journey from the immutable profile, requires the Candidate's own activation
proof, verifies live capability/runtime state and live model/market/news outcomes, writes one
least-data Candidate result, and keeps dirty success non-persistent. No successful live Candidate
is yet claimed because the external stepwise deployment and qualification run remains pending. A
stepwise operator may now exercise the complete chain through qualification.

1. **Stage 1 profile resolution and preflight additions.** At the start of deployment execution,
   resolve the profile before running any profile-specific preflight check. Expose no provider or
   model Make parameter; read optional `AIFA_PROVIDER_MODE`, `AIFA_MODEL_PROVIDER`,
   `AIFA_MODEL_MODE`, `AIFA_MODEL`, and `AIFA_PREDECESSOR_DEPLOYMENT_ID` selectors from
   `.env/.finance.env`, then interactively resolve missing mode selectors. An empty response to
   `Select live model mode (openai_live)` selects that displayed default. Display the complete
   result. Preflight then validates that resolved selection. For `live`, validate the complete
   model, selected market, and news configuration; current rights, terms, display/retention and
   outbound-data policy; request budgets and cost limits; and an eligible credential-free
   Application Activation Record whose recorded source exists and whose registration and target
   validation passed. Read provider selection baseline, fixed policies, workload limits, cost
   ceilings, and stable secret IDs from version-controlled
   `contracts/deployment/live-provider-configuration.v1.json`; overlay supplied model-provider,
   model-mode, and model selectors before validation and review. The contract owns neither target
   environment nor secret replication placement. Validate its active policy digest and inherit
   neither historical qualification nor historical cloud state. Use the predecessor selector only
   when its deterministic Candidate or Release path contains a successful credential-free
   Application Activation Record. Prompt once for an exact deployment ID when the selector is
   absent, malformed, record-missing, or belongs to another project. Use an existing record
   unchanged; when the prompted transaction lacks one, verify its successful credential-free
   Candidate qualification and every bound local Finance artifact, create the same closed
   `application-activation.v1.json` schema used by registration verification, and continue. This
   historical fallback reads no App Platform repository or cloud state. Accept neither a record
   path nor an implicit newest activation. Inspect only Secret Manager metadata. Record an absent
   resource or resource without an enabled version as `not_materialized`, derive one unambiguous
   enabled numeric version, or require explicit selection among multiple enabled versions. Never
   invent a planned version. For the first capability install, keep not-yet-materialized versions
   as a post-foundation prerequisite rather than inventing a second preflight workflow. Preflight
   emits one bounded private resolution result for Stage 3.1. Render the exact bounded non-secret
   record before the preservation decision. After displaying that result, an explicit preflight
   command asks whether to preserve it as a new owner-private historical record under
   `.operator-records/staging/preflight/`; the complete Candidate wizard preserves it without a
   second prompt. A negative answer on a standalone run creates no new record and therefore gives
   Stage 3.1 no new input. A dirty result remains operational history, not qualification. No
   temporary preflight-result path or Make parameter exists.
2. **Stage 3.1 live intent/profile additions.** Consume the exact successful Stage 1 resolution
   result without applying defaults or resolving the profile again. For the requested qualification
   kind, discover all canonical owner-private append-only preflight records, validate their closed
   contracts and deterministic paths, and select the unique newest record by embedded
   `resolved_at`, never filesystem modification time. Do not fall back to an older record when the
   newest is stale or incompatible. Require its exact qualification kind, source revision and dirty
   snapshot when applicable, project ID, and project number to match current readback. Display the
   selected relative path, canonical digest, source/project/profile, live providers, rights review,
   budgets/cost limits, predecessor, secret metadata status, and effects; require explicit approval
   to use that record, followed by the existing exact-intent approval. Persist a canonical copy
   under the transaction's `inputs/preflight-result.json` and bind its digest in both the
   Deployment Intent and runtime profile. Persist that fully resolved profile,
   configuration-contract and predecessor-activation digests, complete
   non-secret provider requirements, exact secret identifiers, verified existing numeric selectors
   or `not_materialized` states, and displayed foundation/runtime/IAM effects in the immutable
   transaction. The intent records what must be activated; it does not claim activation success.
   An independently invoked `app-platform-deployment-intent` uses the same discovery and approval
   path. Stage 2 Platform bundle acquisition remains unchanged.
3. **Foundation secret-metadata additions.** Extend the existing foundation state with durable
   Secret Manager resource metadata for the required model, market, and news providers. Foundation
   owns stable containers, labels, replication, lifecycle, and capability-management policy, but
   no secret payload, Secret Manager version, release-specific reference, or profile-specific
   runtime access. These resources persist across later live releases and an explicit
   credential-free attachment. **Implemented:** every new bound profile declares the same three
   contract-derived containers, while a live transaction additionally must match its immutable
   preflight configuration digest and IDs. Terraform uses the selected foundation region,
   deletion protection, and `prevent_destroy`; plan and output policy require the exact metadata
   and retain only non-secret resource identifiers. The layer adds no provider-specific prompt.
4. **One capability-activation step before attachment resolution.** After schema migration and
   before resolution, allow a first install to pause for owner entry of provider payloads through
   the approved Secret Manager path. Then verify each selected positive numeric version is enabled
   without reading its payload, revalidate current rights/budgets/policy, bind the exact intent and
   foundation readback, and write one immutable
   `records/live-provider-capability-activation.v1.json` record. This record is distinct from the
   attachment resolution because it proves durable environment capability rather than one
   Application Release's runtime projection. **Implemented:**
   `app-platform-live-provider-capability-activate` is a resumable shared-sequence and standalone
   operator entry point. Credential-free intent skips without provider access. Live intent requires
   exact current policy/configuration digests, complete foundation metadata/output evidence, and a
   successful schema-v6 migration. For a first install it pauses once per missing provider and
   instructs the owner to enter the payload directly in Google Secret Manager, then rechecks only
   metadata. A preselected version must remain enabled; one enabled version is derived; multiple
   enabled versions require an exact operator selection. OpenAI, selected-market, and Tavily rights
   and limits receive separate confirmations. The complete non-secret activation record is shown
   before approval and created mode `0600` without overwrite. Exact replay redescribes all three
   versions and returns unchanged. The live-aware attachment resolver consumes this immutable
   prerequisite without rereading provider payloads.
5. **Live-aware resolution, attachment apply, and readback.** Create a versioned successor
   resolution for the new deployment ID and bind the capability-activation digest; never modify the
   predecessor's immutable resolution. The attachments layer owns the backend's live environment,
   exact numeric secret references, and runtime `secretAccessor` grants. Complete-set readback
   proves both targets, exact live selectors/bindings/IAM, and no missing, partial, unexpected, or
   payload-bearing configuration. A later explicit credential-free attachment removes those
   bindings and runtime grants without deleting foundation-owned metadata. **Implemented:** the
   successor `attachment-resolution.v1.json` binds the capability-activation digest, foundation
   container IDs, complete non-secret runtime projection, and exact three positive numeric secret
   versions. The shared attachments state conditionally projects the closed live literal set and
   exact secret references onto the backend only, creates exactly three backend
   `secretAccessor` members, and never grants the frontend. Terraform policy rejects partial or
   unexpected resources and permits the inverse credential-free transition only as a complete
   three-grant removal. Fresh readback inspects both Cloud Run targets plus all three secret IAM
   policies, rejects mixed/extra/payload-bearing provider configuration, and retains only selectors,
   access booleans, the activation digest, and `secret_payloads_recorded=false`.
6. **Stage 7 live qualification.** **Implemented.** Extend the existing qualification interface with live-specific
   model, market, news, rights, budget, provenance, attribution, usage, redaction, readiness, and
   cleanup outcomes. Require the live successor's own successful registration and target
   validation. Candidate success writes one immutable least-data result; dirty execution may run
   the same journey diagnostically but writes no qualification record and satisfies no baseline.
   The shared Application Activation Record now represents either the paired credential-free
   profile or the complete live profile while the predecessor selector remains explicitly
   credential-free. Qualification rereads the active Platform registration, complete target/runtime
   posture, capability activation, all three enabled numeric versions, knowledge/schema and
   temporary-capability cleanup before and after the headed owner journey. The browser proves
   ready model/market/news dependencies, measured live-model usage, selected-market non-synthetic
   provenance, attributed news sources, privacy-filtered RunEvents, product parity, accessibility,
   and deletion of every created Session. The immutable Candidate result retains only exact
   revisions/digests, bounded outcomes, limitations, timestamps, and false payload/identity/browser
   retention flags. A dirty pass returns `diagnostic_passed` in memory and never calls the result
   persistence seam.

Each checkpoint is independently implementable, deterministically testable, and reviewable in
sequence, but it is not independently deployable. Checkpoints 2 through 6 consume the contracts or
records produced by their predecessors. Stage 2, image creation/publication, knowledge release,
database privilege setup, migration, handoff compilation, App Platform registration, and owner
bootstrap otherwise retain their existing sequence and ownership.

## Exit gate

M12-W5 exits only after the complete owner-only staging live-provider Candidate has been prepared,
registered, target-validated, and successfully qualified through this chain, with the durable
capability retained and `live` left as the desired staging profile.
