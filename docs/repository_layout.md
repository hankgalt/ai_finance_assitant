# Product-oriented repository layout

Status: Authoritative under accepted ADR-029 and ADR-030

Updated: 2026-12-07

The repository is organized by durable product capability and interface. Milestone specifications
and their consolidated delivery records live together in `docs/plans/`; historical and coursework
evidence remains under `docs/evidence/`. Neither is an ownership boundary for current
machine-readable assets.

## External project boundary

[`comfforts/apps-platform`](https://github.com/comfforts/apps-platform) owns all canonical App
Platform files. This repository owns Finance Assistant capabilities only; platform documentation
and inactive integration drafts do not change Finance architecture or deployment ownership.
Finance Application Adoption requires a separately approved Finance-owned integration contract,
migration plan, and release evidence.

## Ownership rules

- `backend/data/` contains committed, versioned inputs and deterministic fixtures. A capability owns
  each directory. Ignored runtime databases are outside this committed-data contract.
- `backend/artifacts/` contains generated or reviewed evidence owned by a capability. Whole-product
  reports belong to `quality/` or `release/`.
- `contracts/` is organized by the interface a caller consumes.
- `backend/tests/` names the behavior or capability under test. A delivery milestone is not a test
  subject.
- `docs/04_implementation_plan.md` is the milestone sequencing index, while `docs/plans/` owns each
  detailed milestone specification and its consolidated delivery record. A parent milestone may
  delegate one active Work-Item's detailed phase plan to `docs/plans/work-items/` without
  moving milestone scope, acceptance, or delivery history out of the parent.
- `docs/evidence/` retains historical and coursework evidence that is independent of a milestone's
  narrative delivery record. Its root `README.md` is the single human-readable index; nested
  evidence directories do not maintain competing milestone indexes.
- `infrastructure/`, `.github/workflows/`, deployment contracts, and their tests are owned by the
  infrastructure, identity/access, delivery, or release capability. They never live under a
  milestone-named implementation directory.
- A path move is complete only when code defaults, Make targets, manifests, checksums, tests,
  documentation, and release audits all resolve to the new path.

## Current capability map

| Path | Owner |
| --- | --- |
| `docs/adr/` | Stable individual architecture decisions indexed by the canonical architecture decision register |
| `docs/engineering/` | Mandatory cross-cutting implementation standards applied incrementally to new and touched execution paths |
| `docs/plans/` | Sequenced milestone specifications and consolidated delivery records linked from the authoritative implementation-plan index; `work-items/` contains only parent-delegated active phase plans |
| `docs/policies/` | Current cross-milestone product policies owned by durable capabilities rather than delivery milestones |
| `docs/research/` | Capability-organized technical, source-use, and service-selection research that supports decisions without becoming product authority |
| `docs/evidence/` | Independently inspectable historical, measured, reviewed, visual, and coursework evidence indexed from one directory guide |
| `docs/integrations/` | Proposed cross-project handoff, asset/ownership, teardown-safety, and future-agent inputs; non-authoritative until incorporated through the owning product's requirements and release process |
| `backend/data/knowledge/` | Finance and Tax knowledge source governance and retrieval cases |
| `backend/data/calculations/` | Portfolio import and Goal Projection deterministic fixtures |
| `backend/data/providers/` | Market-data and news adapter fixtures |
| `backend/data/assistant/` | Assistant routing evaluation inputs |
| `backend/data/response-cache/` | Evidence-bound response-cache calibration |
| `backend/data/qualification/` | Cross-product release and security qualification inputs |
| `backend/artifacts/knowledge/` | Collection manifests, evaluations, activation, and rollback evidence |
| `backend/artifacts/calculations/` | Deterministic calculation goldens and focused evidence |
| `backend/artifacts/providers/` | Provider policy, failure, budget, live-harness, and deployed live-mode evidence |
| `backend/artifacts/assistant/` | Workflow graph, routing, and failure evidence |
| `backend/artifacts/models/` | Model/prompt inventory and adapter qualification evidence |
| `backend/artifacts/persistence/` | Lifecycle, migrations, streaming, and durable-cache evidence |
| `backend/artifacts/observability/` | RunEvent, trace-correlation, and metric evidence |
| `backend/artifacts/quality/` | Cross-product test, coverage, dependency, and JUnit reports |
| `backend/artifacts/release/` | Environment, selected-model review, and qualification decision |
| `backend/src/ai_finance_assistant/platform_integration/` | Application-owned Platform Integration Bundle validation, infrastructure-input projection, exact target-readback consumption, and Application Handoff Request construction |
| `contracts/api/` | Versioned FastAPI/REST interface manifest |
| `contracts/frontend/` | React-to-backend consumption manifest |
| `contracts/inspector/` | Measured Inspector interface manifest |
| `contracts/deployment/` | Version-controlled deployment policy, intent, evidence, and live-provider configuration contracts and schemas; contains no secret payloads or mutable cloud proof |
| `contracts/fixtures/` | Shared versioned contract fixtures |
| `frontend/e2e/` | Behavior-named product-experience and capability browser journeys; generated output stays in ignored test-report directories |
| `infrastructure/python/` | Independently installable Finance project, deployment-intent/operator-record, Terraform qualification, project/attachment readback, and lifecycle-guard execution; owns `.gcp.env` project input, `.finance.env` deployment-profile selectors and runtime overrides, and `.operator.env` shared diagnostics and image-retention preferences, without backend or former-deployment ownership |
| `.operator-records/` | Ignored owner-private append-only deployment transactions and approved preflight records; environment/kind/deployment or preflight-run directories hold private inputs, Terraform assets, handoff artifacts, readbacks, and approved results. Stage 3.1 discovers and digest-binds the newest compatible durable preflight record into a transaction input; no mutable pointer or committed configuration/evidence source lives here. |

Capability directories may contain internal subdirectories when they improve locality, such as one
directory per knowledge base. Do not duplicate an artifact across capability and milestone trees;
the consolidated delivery record links to its single current location.

## Private multi-user deployment ownership

Accepted ADR-030 and M11 use the following capability-owned paths. The table defines ownership; the
presence of a path or artifact is not evidence of qualification. The bounded owner-only
`credential_free` deployment is qualified by its revision-scoped release evidence.

| Path | Owner |
| --- | --- |
| `backend/src/ai_finance_assistant/identity/` | Verified external identity, Application Principal, roles, and per-resource authorization policy |
| `contracts/deployment/` | Base-path, identity-claim, readiness, migration, and deployment interface contracts |
| `contracts/providers/` | Provider account-rights, activation, limit, secret, and rollback contracts |
| `backend/data/qualification/deployment/` | Deterministic identity, isolation, migration, recovery, and deployment qualification inputs |
| `backend/artifacts/quality/security/` | Cross-product identity, isolation, threat, scan, and penetration evidence |
| `backend/artifacts/release/deployment/` | Terraform plans, image attestations, migration/rollback, staging, production, and release-decision evidence |
| `infrastructure/container/` | Digest-pinned, non-root backend and independently verifying frontend runtime image definitions |
| `infrastructure/terraform/` | Reusable GCP infrastructure modules and environment composition without committed secrets or state |
| `.github/workflows/` | Capability checks, supply-chain validation, infrastructure plan, approval-gated deployment, and rollback orchestration |

Tests continue to live under behavior-named backend/frontend/infrastructure test paths. For example,
an IAP assertion test is named for signed-identity validation, not `test_m11`. Terraform state,
runtime databases, credentials, downloaded collections, and environment-specific secret values are
runtime/deployment state and are never committed as capability artifacts.
