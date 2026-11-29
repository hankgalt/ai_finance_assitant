# M9 — Product documentation, coursework packaging, demonstration, and release

Sequence: `012`

[Implementation plan index](../04_implementation_plan.md) · Previous: [M8](011_M8_evaluation_security_observability_and_reliability.md) · Next: [M9.1](#m9-1-product-oriented-repository-layout-maintenance)

**Completed (2026-10-31):** the release bundle, evidence-path audit, frontend coverage report,
credential-free demo, and four-tool read-only MCP stdio/client validation satisfy PR-014, PR-015,
and CA-01 through CA-13 without changing the owner-only release boundary. The consolidated delivery
record below contains the completion evidence.

**Deliverables**

- User/developer/operator documentation, diagrams, source/license register, sample-data guide, and clean-start instructions.
- Read-only MCP adapter and client setup/evidence if CA-13 remains required.
- Coursework evidence matrix, 5–10 minute demonstration script/recording plan, and React/Qdrant substitution rationale.
- Private-demo runbook with explicit provider mode, readiness preflight, per-journey request budget, cache assumptions, and a separately selected credential-free alternative that remains labeled synthetic.
- Product release notes, limitation/disclaimer review, collection and schema versions, rollback instructions, and signed completion checklist.
- Operator guidance for observability configuration, disabled mode, sampling, privacy filters, retention, Collector/exporter routing, LangSmith setup, dashboards/alerts where deployed, and correlation-based troubleshooting.

**Dependencies:** M8 release recommendation and authoritative coursework confirmation where obtainable.

**Acceptance:** Product gate: a clean environment reproduces the private demonstration release, every initial product requirement has evidence or an explicitly approved exception, and no public-deployment or unimplemented production control is claimed complete. Coursework gate: CA-01 through CA-13 have evidence or an approved instructor clarification; every demo path works with stable fixtures; optional live calls pass preflight, remain within the recorded provider budget, and are separately labeled.

**Tests:** Clean install/start, documentation link/command validation, packaged sample walkthrough, MCP protocol/client test, evidence-path audit, and final regression.

**Evidence:** Release bundle, exact environment/command log, requirement-to-evidence matrix, demonstration artifact, MCP record, known limitations, and approval.

## Supporting authorities and evidence

- [Evidence index — M9](../evidence/README.md#m9--packaging-and-coursework-release)
- [Release documentation index](../release/README.md)
- [Historical M9 coursework acceptance baseline](../evidence/m9/coursework-acceptance-baseline.md)

## Consolidated delivery record

This section contains the complete milestone-owned delivery record alongside the plan it fulfills.

### M9 delivery report — product documentation, coursework packaging, and release

Date: 2026-10-31

Status: Complete; owner-only private-demo and coursework package qualified

Scope: PR-014, PR-015; CA-01 through CA-13; ADR-010, ADR-011

#### Outcome

M9 packages the owner-only private demonstration without widening it into a public release. It adds
a concise user guide, clean-start/developer guide, operator runbook, eight-minute credential-free
demo, source/license and version registers, release notes, limitations, rollback guidance,
coursework evidence matrix, and signed completion checklist.

The official MCP Python SDK exposes four read-only stdio tools backed by the same active retrieval,
provider, deterministic Portfolio, and deterministic Goal modules used by the application. The
adapter stores no Portfolio input and exposes no Session, persistence mutation, administration,
credential, or trade interface. In-memory and external-subprocess clients verify discovery,
annotations, contracts, provenance, and deterministic results.

M9 also installs the Vitest V8 coverage provider. Frontend coverage is now measured at 80.25% lines,
78.43% statements, 64.47% branches, and 73.79% functions. The line result meets only the transcribed
80% fallback target. Backend coverage is 87.28%; neither suite is represented as meeting 90%.

#### Delivered artifacts

- `docs/release/`: operating and demonstration bundle.
- `docs/evidence/m9/`: coursework matrix, clean-start record, MCP evidence, and checklist.
- `backend/data/qualification/release-manifest.v1.json`: machine-audited PR/CA/evidence map.
- `backend/artifacts/quality/frontend-coverage/coverage-summary.json`: measured frontend coverage.
- `ai_finance_assistant.mcp_adapter`: read-only stdio adapter.
- `backend/tests/test_mcp_adapter.py`: in-memory and external protocol/client tests.
- `backend/tests/test_release_bundle.py`: path, requirement, link, checksum, coverage, and MCP
  release-surface audit.
- `make m9-check`: final qualification/package entry point.

#### Verification

Locked Python and frontend dependency synchronization, Compose validation, and both active Qdrant
collection validations passed. `make m9-check` then passed frontend coverage, Ruff, strict mypy,
274 backend tests (1 skipped, 4 opt-in deselected), 35 frontend tests, the production build, nine
Chrome journeys, real Qdrant and Redis integration checks, and seven explicit MCP/release-bundle
tests. The regenerated report passes EVAL-01 through EVAL-18 with zero critical failures and zero
incomplete dimensions.

#### Security, privacy, and release boundary

The MCP boundary reuses validation and deterministic authorities; tool failures are sanitized and
all annotations are read-only/non-destructive. It does not add authorization scope or network
listen sockets. The external-client test uses fake providers and a temporary local store.

The release remains loopback, owner-only, and suitable only for controlled private demonstration.
It does not implement public identity/multi-user authorization, managed storage/backup/HA, public
provider display rights, distributed quotas, WAF, or public capacity/SLO controls. External
telemetry remains optional, privacy-filtered, and operator/vendor-retention dependent.

<a id="m9-1-product-oriented-repository-layout-maintenance"></a>

# M9.1 — Product-oriented repository layout maintenance

Sequence: `013`

[Implementation plan index](../04_implementation_plan.md) · Previous: [M9](#m9--product-documentation-coursework-packaging-demonstration-and-release) · Next: [M10](014_M10_provider_independent_bank_and_credit_card_cash_flow_import.md)

**Completed:** 2026-11-02. The consolidated delivery record below contains the completion evidence.

**Deliverables**

- Capability-owned paths for committed backend data and generated artifacts, with cross-product
  reports under quality, qualification, or release ownership.
- Interface-named machine contracts and behavior-named backend tests without milestone identifiers.
- One current repository-layout reference plus durable agent guidance; milestone delivery records
  remain with their sequenced plans rather than becoming the navigation model for current assets.
- Atomically reconciled CLI defaults, Make targets, JSON path references, hashes, documentation
  links, and release audits.
- Environment-owned workflow, LangSmith-project, and OpenTelemetry-service identities, including
  credential-free backend and frontend test configuration without product-identity literals in
  implementation or test fixtures.

**Dependencies:** Completed M9 release bundle and accepted ADR-029. This maintenance does not change
runtime state locations, product contracts, collection versions, financial calculations, or release
scope.

**Acceptance:** No tracked backend data, artifact, contract, or test path is owned by a milestone
directory or filename; every moved path has one capability/release owner; all machine references and
documentation links resolve; active RAG collection identities and artifact contents remain
unchanged except for path metadata; credential-free backend, frontend, contract, evidence, and
release gates pass.

**Tests:** Formatting, linting, strict typing, full backend and frontend suites, path/reference and
checksum audits, contract reconciliation, release qualification, and documentation-link checks.

**Evidence:** ADR-029, [repository layout](../repository_layout.md), rename map in version control, exact
verification commands/results, security/privacy statement, and unresolved limitations.

## Supporting authorities and evidence

- [Repository layout](../repository_layout.md)

## Consolidated delivery record

This section contains the complete milestone-owned delivery record alongside the plan it fulfills.

### M9.1 product-oriented repository layout delivery report

Status: **complete**

Completed: 2026-11-02

Implements: PR-014, QR-015, ADR-029

#### Outcome

Durable machine assets are now owned by product capabilities and interfaces rather than delivery
milestones. The authoritative ownership map is
[repository_layout.md](../repository_layout.md).

- Committed backend inputs now live under capability directories such as `knowledge/`,
  `calculations/`, `providers/`, `assistant/`, `response-cache/`, and `qualification/`.
- Backend evidence now lives under capability directories plus the cross-product `quality/` and
  `release/` owners. Knowledge artifacts are further separated by Finance and Tax knowledge base.
- Machine contracts are grouped by the consuming interface under `contracts/api/`,
  `contracts/frontend/`, `contracts/inspector/`, and `contracts/fixtures/`.
- Backend test filenames describe behavior or capability. The release-bundle suite rejects a return
  of milestone-owned backend data, artifact, contract, or test paths.
- CLI defaults, Make targets, fixture manifests, qualification inputs, checksums, delivery records,
  and release evidence now resolve to the capability paths. Existing milestone Make targets remain
  compatibility aliases for the capability-named targets.
- Workflow, LangSmith-project, and OpenTelemetry-service identities now come from distinct
  environment settings. API Run creation, checkpoint cleanup, benchmark requests, backend tests,
  and frontend test fixtures consume those settings instead of embedding the release identity.
  Production frontend code contains no workflow-identity literal; it continues to render the
  backend contract value.

No active Qdrant collection identity, runtime database location, financial calculation, public API,
provider policy, or release scope changed. Path metadata in retained evidence was updated so it
continues to resolve from its single current location.

#### Verification

The following commands were run from the repository root unless noted:

- `backend/.venv/bin/pytest -q backend/tests/test_portfolio_import.py
  backend/tests/test_portfolio_analysis.py backend/tests/test_goal_projection.py
  backend/tests/test_provider_adapters.py backend/tests/test_public_http_contract.py
  backend/tests/test_frontend_contract.py backend/tests/test_inspector_contract.py
  backend/tests/test_release_bundle.py backend/tests/test_release_qualification.py
  backend/tests/test_knowledge_pipeline.py` — **104 passed**.
- `UV_CACHE_DIR=/private/tmp/aifa-uv-cache make backend-check` — formatting, lint, and strict typing
  passed; **275 passed, 1 Qdrant test skipped because the ordinary suite omits the opt-in URL, and 4
  live/Redis tests deselected**; measured backend coverage was 87%.
- `make frontend-check` — formatting, lint, type checking, **36 tests**, and production build passed.
- `UV_CACHE_DIR=/private/tmp/aifa-uv-cache make release-check` with approved local service/port
  access — frontend line coverage **80.11%**; **275 backend tests passed, 1 ordinary-suite skip, 4
  ordinary-suite deselections; 36 frontend tests; 9 Playwright journeys; 1 Qdrant integration; 1
  Redis integration; 8 MCP/release-bundle tests**. All EVAL-01 through EVAL-18 dimensions passed,
  with zero critical failures or incomplete dimensions.
- JSON parsing for every file below `backend/data/`, `backend/artifacts/`, and `contracts/`, plus
  `git diff --check`, passed.

The environment-owned identity follow-up was verified with:

- Focused backend tests for configuration, observability, workflow, cache, persistence, agents, and
  qualification — **74 passed**; Ruff and strict mypy also passed.
- Full credential-free backend suite — **277 passed, 1 Qdrant integration skipped, and 4 explicit
  live/Redis tests deselected**; the deterministic response-cache benchmark completed with all four
  scenarios.
- Frontend type checking, linting, **36 unit tests**, production build, and **9 Playwright
  journeys** — all passed.
- Exact-literal audits over `backend/src`, `backend/tests`, `frontend/src`, and `frontend/e2e`, plus
  `git diff --check` — passed with no embedded release workflow ID, LangSmith project default, or
  OpenTelemetry service-name default in implementation or test fixtures.

The first unqualified `make backend-check` attempt could not write the sandboxed default uv cache;
the recorded rerun used the repository-standard temporary cache path. The first coverage attempt
reported 79.52% after the preceding Goals UI changes; a focused Goal form behavior assertion raised
measured coverage to 80.11%. A sandboxed full-qualification attempt also correctly failed local
socket and port access; the final approved local-service run above passed.

#### Security, privacy, and operational impact

- No credentials, prompts, user financial records, raw provider payloads, or new runtime state were
  added or moved.
- Runtime SQLite, Redis, and Qdrant behavior is unchanged. Redis remains an optional response-cache
  accelerator, and Qdrant retains the existing active collection aliases and versions.
- Moving evidence does not broaden source-use rights, provider entitlements, retention, or public
  deployment authorization.
- Historical milestone delivery records are consolidated into their sequenced files under
  `docs/plans/`; they remain evidence rather than current machine-asset ownership boundaries.

#### Limitations and unresolved decisions

The original 2026-11-02 maintenance deliberately did not redesign Python package modules, rename
historical delivery documents or frontend coursework E2E specifications, migrate ignored local
databases, or implement M10. The 2026-11-28 documentation follow-up consolidated those milestone
delivery documents into the sequenced plans without changing runtime behavior. Future assets must
follow ADR-029 and the repository-layout map; a new cross-product asset without a clear owner still
requires an explicit architecture decision.
