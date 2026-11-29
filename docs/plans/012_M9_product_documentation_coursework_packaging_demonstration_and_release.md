# M9 — Product documentation, coursework packaging, demonstration, and release

Sequence: `012`

[Implementation plan index](../04_implementation_plan.md) · Previous: [M8](011_M8_evaluation_security_observability_and_reliability.md) · Next: [M9.1](013_M9_1_product_oriented_repository_layout_maintenance.md)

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
- [Coursework acceptance criteria](../coursework_acceptance_criteria.md)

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
