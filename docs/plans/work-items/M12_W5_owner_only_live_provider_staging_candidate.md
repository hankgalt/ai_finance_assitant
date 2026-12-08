# M12-W5 — Owner-only live-provider staging Candidate

Parent milestone: [M12 — App Platform staging adoption](../016_M12_app_platform_staging_adoption.md#m12-w5--owner-only-live-provider-staging-candidate)

Branch: `feat/platform-adoption-qualification`

Status: **complete — Candidate r42 qualified the seven-phase owner-only live-provider staging
chain on exact source `8b6a2658645700f6825c9b744464c1c71c3db680`**.

This file owns the detailed implementation phase order, phase status, operational dependencies, and
exit gate for M12-W5. The parent M12 plan owns the Work-Item outcome, scope, dependencies,
qualification semantics, and relationship to M12-W4 and M12-W6.

## Consolidated implementation plan

M12-W5 extends the successful credential-free execution in place. It does not add a parallel
live-provider deployment workflow or a top-level stage between preflight and Platform bundle
acquisition. The original six dependent line-items and the later approved durable-schema-reuse
addition are implementation **phases**, not independently deployable outcomes. Phase 7 was added
after the original plan was implemented; its runtime seam remains the existing migration step and
does not reorder Phases 1–6. Their consolidated status on 2026-12-07 is:

| Phase | Execution position | Status | Required output for the next phase |
|---:|---|---|---|
| 1 | Stage 1 profile resolution and preflight | Completed by qualified r42 | Approved durable `preflight-result.json` |
| 2 | Stage 3.1 live intent/profile | Completed by qualified r42 | Immutable intent/profile with copied preflight input and digest |
| 3 | Stage 3.4 foundation apply | Completed by qualified r42 | Durable provider secret metadata and non-secret foundation readback |
| 4 | After migration, before attachment resolution | Completed by qualified r42 | Immutable Live Provider Capability activation record |
| 5 | Stage 3.4.8 resolution, attachment apply, and readback | Completed by qualified r42 | Activation-bound runtime projection and complete target readback |
| 6 | Stage 7 qualification | Completed by qualified r42 | Non-persistent dirty diagnostic or immutable Candidate qualification result |
| 7 | Existing migration step plus Stage 7 evidence consumption | Completed by qualified r42 | Immutable v2 schema evidence proving an executed migration or approved fresh verified reuse |

Dirty transaction `20261207T231016Z-2a74f51c7816-r40` remains diagnostic history only. Clean
Candidate `20261208T012152Z-8b6a26586457-r42` independently created its exact transaction,
registration verification, Application Activation Record, live capability activation, complete
target readback, and immutable qualification result. At `2026-12-08T01:41:44.484250Z`, r42 passed
all 20 required outcomes plus cleanup with no failures, warnings, or skips. Its private result is
bound to Finance source `8b6a2658645700f6825c9b744464c1c71c3db680`, App Platform source
`a2b789ad52db18caf034db569e88cae36c20e824`, registration generation 30, and active revision
`app-platform-edge-g30-a4eac891e397`. The parent M12 plan owns the consolidated delivery record.

### 1. **Phase 1 — Stage 1 profile resolution and preflight additions.**
- At the start of deployment execution, resolve the profile before running any profile-specific preflight check.
- Expose no provider or model Make parameter; read optional `AIFA_PROVIDER_MODE`, `AIFA_MODEL_PROVIDER`, `AIFA_MODEL_MODE`, `AIFA_MODEL`, and `AIFA_PREDECESSOR_DEPLOYMENT_ID` selectors from `.env/.finance.env`, then interactively resolve missing mode selectors.
- An empty response to `Select live model mode (openai_live)` selects that displayed default.
- Display the complete resolved profile and a terminal-safe result projection.
- Preflight then validates that resolved selection.
- For `live`:
   - validate the complete model, selected market, and news configuration; current rights, terms,
   - display/retention and outbound-data policy;
   - request budgets and cost limits; and an eligible credential-free Application Activation Record whose recorded source exists and whose registration and target validation passed.
   - Read provider selection baseline, fixed policies, workload limits, cost ceilings, and stable secret IDs from version-controlled `contracts/deployment/live-provider-configuration.v1.json`;
   - overlay supplied model-provider, model-mode, and model selectors before validation and review.
- The contract owns neither target environment nor secret replication placement.
- Validate its active policy digest and inherit neither historical qualification nor historical cloud state.
- Use the predecessor selector only when its deterministic Candidate or Release path contains a successful credential-free Application Activation Record.
- Prompt once for an exact deployment ID when the selector is absent, malformed, record-missing, or belongs to another project.
- Use an existing record unchanged; when the prompted transaction lacks one, verify its successful credential-free Candidate qualification and every bound local Finance artifact, create the same closed `application-activation.v1.json` schema used by registration verification, and continue.
- This historical fallback reads no App Platform repository or cloud state. Accept neither a record path nor an implicit newest activation. Inspect only Secret Manager metadata.
- Record an absent resource or resource without an enabled version as `not_materialized`, derive one unambiguous enabled numeric version, or require explicit selection among multiple enabled versions. Never invent a planned version.
- For the first capability install, keep not-yet-materialized versions as a post-foundation prerequisite rather than inventing a second preflight workflow.
- Preflight emits one bounded private resolution result for Stage 3.1. Before the preservation decision, render a terminal-safe projection that shows protected provider-account and secret metadata status while redacting provider account references, Secret Manager IDs, and exact numeric selectors. Preserve the complete values only in the mode-0600 private record.
- After displaying that result, an explicit preflight command asks whether to preserve it as a new owner-private historical record under `.operator-records/staging/preflight/`;
- The complete Candidate wizard preserves it without a second prompt. A negative answer on a standalone run creates no new record and therefore gives Stage 3.1 no new input.
- A dirty result remains operational history, not qualification.
- No temporary preflight-result path or Make parameter exists.

### 2. **Phase 2 — Stage 3.1 live intent/profile additions.**
- Consume the exact successful Stage 1 resolution result without applying defaults or resolving the profile again.
- For the requested qualification kind, discover all canonical owner-private append-only preflight records, validate their closed contracts and deterministic paths, and select the unique newest record by embedded `resolved_at`, never filesystem modification time.
- Do not fall back to an older record when the newest is stale or incompatible. Require its exact qualification kind, source revision and dirty snapshot when applicable, project ID, and project number to match current readback.
- Display the selected relative path, canonical digest, source/project/profile, live providers, rights review, budgets/cost limits, predecessor, protected-metadata status, and terminal-safe effects; keep provider account references, Secret Manager IDs, and exact numeric selectors out of terminal output. Require explicit approval to use that record, followed by the existing exact-intent approval.
- Persist a canonical copy under the transaction's `inputs/preflight-result.json` and bind its digest in both the Deployment Intent and runtime profile.
- Persist that fully resolved profile, configuration-contract and predecessor-activation digests, complete private provider requirements, exact secret identifiers, verified existing numeric selectors or `not_materialized` states, and complete foundation/runtime/IAM effects in the immutable transaction.
- The intent records what must be activated; it does not claim activation success.
- An independently invoked `app-platform-deployment-intent` uses the same discovery and approval path.
- Stage 2 Platform bundle acquisition remains unchanged.

### 3. **Phase 3 — Foundation secret-metadata additions.**
- Extend the existing foundation state with durable Secret Manager resource metadata for the required model, market, and news providers.
- Foundation owns stable containers, labels, replication, lifecycle, and capability-management policy, but no secret payload, Secret Manager version, release-specific reference, or profile-specific runtime access.
- These resources persist across later live releases and an explicit credential-free attachment.
- Every new bound profile declares the same three contract-derived containers, while a live transaction additionally must match its immutable preflight configuration digest and IDs.
- Terraform uses the selected foundation region, deletion protection, and `prevent_destroy`; plan and output policy require the exact metadata and retain only non-secret resource identifiers.
- The layer adds no provider-specific prompt.

### 4. **Phase 4 — One capability-activation step before attachment resolution.**
- After schema migration and before resolution, allow a first install to pause for owner entry of provider payloads through the approved Secret Manager path. For each absent version, name the provider and require approval before opening its exact GCP Secret Manager versions page; after the owner creates an enabled version, require separate approval before metadata recheck.
- Then verify each selected positive numeric version is enabled without reading its payload, revalidate current rights/budgets/policy, bind the exact intent and foundation readback, and write one immutable `records/live-provider-capability-activation.v1.json` record.
- This record is distinct from the attachment resolution because it proves durable environment capability rather than one Application Release's runtime projection.
- `app-platform-live-provider-capability-activate` is a resumable shared-sequence and standalone operator entry point. Credential-free intent skips without provider access.
- Live intent requires exact current policy/configuration digests, complete foundation metadata/output evidence, and a successful schema-v6 migration.
- For a first install it opens only the separately approved provider-specific console page and never prints its protected URL or accepts the payload. A declined or failed browser opening stops before metadata recheck.
- A preselected version must remain enabled; one enabled version is derived; multiple enabled versions require an exact operator selection.
- OpenAI, selected-market, and Tavily rights and limits receive separate confirmations. A terminal-safe projection is shown before approval; provider account references, Secret Manager IDs, and exact numeric selectors remain redacted. The complete private activation record is created mode `0600` without overwrite.
- Exact replay redescribes all three versions and returns unchanged.
- The live-aware attachment resolver consumes this immutable prerequisite without rereading provider payloads.

### 5. **Phase 5 — Live-aware resolution, attachment apply, and readback.**
- Create a versioned successor resolution for the new deployment ID and bind the capability-activation digest; never modify the predecessor's immutable resolution.
- The attachments layer owns the backend's live environment, exact numeric secret references, and runtime `secretAccessor` grants.
- Complete-set readback proves both targets, exact live selectors/bindings/IAM, and no missing, partial, unexpected, or payload-bearing configuration.
- A later explicit credential-free attachment removes those bindings and runtime grants without deleting foundation-owned metadata.
- The successor `attachment-resolution.v1.json` binds the capability-activation digest, foundation container IDs, complete private non-payload runtime projection, and exact three positive numeric secret versions.
- The shared attachments state conditionally projects the closed live literal set and exact secret references onto the backend only, creates exactly three backend `secretAccessor` members, and never grants the frontend.
- Terraform policy rejects partial or unexpected resources and permits the inverse credential-free transition only as a complete three-grant removal.
- Fresh readback inspects both Cloud Run targets plus all three secret IAM policies, rejects mixed/extra/payload-bearing provider configuration, and retains only selectors, access booleans, the activation digest, and `secret_payloads_recorded=false`.

### 6. **Phase 6 — Stage 7 live qualification.**
- Extend the existing qualification interface with live-specific model, market, news, rights, budget, provenance, attribution, usage, redaction, readiness, and cleanup outcomes.
- Require the live successor's own successful registration and target validation.
- Candidate success writes one immutable least-data result; dirty execution may run the same journey diagnostically but writes no qualification record and satisfies no baseline.
- The shared Application Activation Record now represents either the paired credential-free profile or the complete live profile while the predecessor selector remains explicitly credential-free.
- Qualification rereads the active Platform registration, complete target/runtime posture, capability activation, all three enabled numeric versions, knowledge/schema and temporary-capability cleanup before and after the headed owner journey.
- The browser proves ready model/market/news dependencies, measured live-model usage, selected-market non-synthetic provenance, attributed news sources, privacy-filtered RunEvents, product parity, accessibility, and deletion of every created Session.
- The immutable Candidate result retains only exact revisions/digests, bounded outcomes, limitations, timestamps, and false payload/identity/browser retention flags.
- A dirty pass returns `diagnostic_passed` in memory and never calls the result
   persistence seam.

### 7. **Phase 7 — Verified durable schema reuse and qualification evidence.**
- Keep `app-platform-migrate` as the single staged and wizard migration interface, while correcting
  its former assumption that every new transaction targets an empty database.
- Bind schema readiness to version-controlled `contracts/deployment/finance-schema.v1.json` and
  write the current closed `migration/readback.v2.json`; retain v1 records as historical evidence.
- Before offering reuse, discover only a prior successful migration readback for the same Finance
  project, region, Cloud SQL instance, database, required schema version, and fixed migration job.
  Select the newest compatible embedded observation time rather than filesystem modification time.
- Require one approval before running the current backend image's strict read-only
  `ai_finance_assistant.persistence.cli verify` command through the existing Cloud Run job. That
  verifier succeeds only when both application schema version 6 and checkpoint schema are ready;
  it applies no DDL, grants, retention, or setup.
- After successful fresh readback, display the verification execution and source transaction and
  require a second approval to reuse. Approval creates a transaction-local v2 result with
  `result_mode=reused`, exact current image/privilege/job/execution bindings, the stable schema
  contract digest, and source readback provenance. It does not copy a predecessor readback.
- Missing prior evidence, operator denial, or an explicit choice to migrate retains the existing
  exact migration prompt and idempotent mutation-capable job. A failed read-only verification
  stops without silently running migration; a rerun may explicitly decline reuse and approve the
  migration path.
- Candidate qualification freshly describes the recorded execution and requires its current image
  and command to agree with `result_mode`, so read-only reuse cannot masquerade as a migration and
  migration cannot masquerade as reuse. Live capability activation, attachment resolution, and
  attachment apply continue to bind the new readback by digest.
- Normal diagnostics retain no database values, provider payloads, logs, identities, DSNs, SQL, or
  secrets. Expected verification refusal remains bounded; unexpected boundary failures receive one
  safe diagnostic identifier.

Phase 7 deterministic verification on 2026-12-07:

| Check | Actual result |
|---|---|
| Focused migration, qualification-consumer, capability, resolution, and attachment tests | Passed: 57 infrastructure tests |
| Focused persistence operator, schema contract, and SQLite behavior tests | Passed: 13 backend tests |
| Python format, lint, and typing for backend and infrastructure packages | Passed with no issues |
| `make app-platform-infrastructure-check` | Passed: 307 infrastructure tests; six Terraform roots initialized and validated; credential-free and live attachment policies passed; 87 cross-package handoff/runtime tests passed |
| `make verify` | Passed: 591 backend tests, 10 documented skips, 4 deselections; 73 frontend tests and production build; 307 infrastructure tests |

The frontend build retained the known non-failing third-party `use no memo` directive warning. No
cloud mutation, schema verification execution, migration execution, registration verification, or
Candidate qualification was performed by these deterministic checks.

Each phase is independently implementable, deterministically testable, and reviewable, but it is
not independently deployable. Phases 2 through 6 consume the contracts or records produced by
their predecessors; Phase 7 changes the evidence producer at the already ordered migration seam
and its qualification consumer without moving that seam. Stage 2, image creation/publication,
knowledge release, database privilege setup, handoff compilation, App Platform registration, and
owner bootstrap otherwise retain their existing sequence and ownership. Knowledge release
validates the intent-selected live runtime profile without activating application providers; its
own release contract remains credential-free with respect to model, market, and news provider
execution.

## Exit gate

**Satisfied by r42.** The complete owner-only staging live-provider Candidate was prepared,
registered, target-validated, and qualified through this chain. The durable capability remains
installed and `live` remains the desired staging profile. This qualification-neutral documentation
revision records, but does not inherit, the exact r42 result. M12-W6 owns the separately qualified
integration-branch and accepted-main staging progression.
