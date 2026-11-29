# M0 — Repository, development environment, and contracts

Sequence: `000`

[Implementation plan index](../04_implementation_plan.md) · Previous: none · Next: [M1](001_M1_persistent_qdrant_and_offline_knowledge_ingestion.md)

**Deliverables**

- Reproducible backend/frontend project foundations and documented local commands.
- FastAPI liveness/readiness interface and React application shell for Chat, Portfolio, Market, Goals, and Inspector.
- Shared versioned schemas for AgentResult, provider provenance, Portfolio identifiers, typed errors, and RunEvent v1.
- Configuration and secret-loading seam, structured correlation logging, redaction policy, and local-demo mode labeling.
- Qdrant collection expectation/readiness configuration only; no corpus ingestion or startup embedding.
- Versioned synthetic RunEvent fixtures clearly marked as synthetic.

**Dependencies:** Accepted documentation only.

**Acceptance:** Both foundations start in mock/local mode; frontend reads health; schema validation rejects invalid identifiers/timestamps/status; no real agent, fake live data, SSE server, corpus, or finance calculation is represented as complete.

**Tests:** Backend schema/health tests; frontend navigation, contract, and accessibility smoke tests; lint/typecheck; secret/redaction fixtures.

**Evidence:** The consolidated delivery record below contains the command log, generated schema snapshot results, and labeled empty/synthetic-state verification. The original M0 outcome contract is included in this plan.

## M0 outcome

Create a maintainable foundation with contracts and honest placeholders:

### Backend

- Python 3.11+ FastAPI foundation with separate liveness and structured readiness. Readiness represents expected Qdrant collection compatibility and configured dependencies without creating a collection, fetching sources, or embedding content.
- Versioned Pydantic contracts for AgentRequest/AgentResult, stable typed errors, provider provenance/freshness, core Portfolio/Account/Holding identifiers, and RunEvent v1 from system design §11.
- RunEvent covers execution/trace/Session/Workflow identity, sequence, node/agent/tool subject, event/status, start/completion/duration availability, safe route/result/error metadata, token/cost availability, and retrieval source metadata.
- Configuration and secret-loading seam, request/execution correlation, privacy-safe structured logging, and allow-list redaction behavior.
- Named identifiers/contracts for all six agents without implementing agent behavior or placeholder agents that appear operational.
- Small interface foundations only where M0 needs them. Financial calculations, import parsers, provider adapters, LangGraph execution, persistence implementations, and the CashFlowAnalysisService belong to later milestones.

### Frontend

- React, TypeScript, Vite, Tailwind CSS, shadcn/ui-compatible foundation, and TanStack Query.
- Accessible navigation shells for Conversational Assistant, Portfolio Dashboard, Market Overview, Goal Planning, and Agent Execution Inspector.
- Typed health/readiness client, disconnected/not-ready states, and contract-verified RunEvent types.
- Inspector placeholder with a clearly labeled, versioned synthetic event timeline fixture. React Flow may render the same fixture if lightweight, but it must be labeled synthetic and must not imply LangGraph ran.
- Recharts and React Flow can be prepared as dependencies for their documented roles; do not create invented portfolio, market, goal, or execution results.

### Development and evidence

- Credential-free deterministic tests for backend health/contracts/redaction and frontend navigation/fixture/accessibility basics.
- Lint, format, typecheck, test, and local run commands; safe local CORS/bind settings; environment template containing no secrets; reproducible package/dependency configuration.
- A concise repository README explaining the product posture, local/demo limitations, and the separate FastAPI, React, and future Qdrant/ingestion processes.
- A consolidated delivery record in this plan with files changed, requirement/ADR mapping, exact commands/results, failures/skips, deviations, privacy/security notes, evidence paths, open decisions, and recommendation for M1.

M0 is complete only when the foundations start locally in the documented mock/local mode, the frontend reports backend health/readiness truthfully, contracts and synthetic fixtures pass their tests, and every later-milestone feature remains visibly unimplemented.

## Historical M0 execution constraints

The retired M0-only execution prompt imposed the following constraints while this milestone was in
progress. They are retained here for delivery-history reproducibility and do not select or constrain
current repository work beyond the durable authorities that remain in force:

- inspect and preserve existing repository work before editing, map every change to M0's
  PR/QR/ADR scope, and exclude later-milestone behavior;
- stop rather than assume when an ambiguity affects data loss, security posture, a public
  interface, or a hard-to-reverse technology choice;
- keep FastAPI as the trust seam, deterministic Python as the numerical authority, Qdrant
  collection construction outside startup, and the six agent identities distinct without
  presenting placeholders as operational;
- protect credentials, financial records, prompts, hidden reasoning, and sensitive payloads, and
  label synthetic, stale, unavailable, and unmeasured states truthfully;
- run the repository's actual format, lint, type, test, and local health checks and record exact
  outcomes, including failures and skips;
- do not install global software, use paid credentials, mutate external services, or commit unless
  explicitly authorized; and
- stop after M0 delivery and request architecture review before beginning M1.

## Consolidated delivery record

This section contains the complete milestone-owned delivery record alongside the plan it fulfills.

### M0 delivery report

Date: 2026-10-27
Status: Complete

#### Scope and traceability

M0 implements the foundation described by PR-010 and PR-014; QR-005, QR-007, QR-012, QR-013, and QR-015; and ADR-007, ADR-011, ADR-013, ADR-014, ADR-015, ADR-016, and ADR-019.

It deliberately does not implement Qdrant ingestion/validation, LangGraph workflows, working agents, finance calculations, provider adapters, persistence, SSE, MCP, or live execution inspection.

#### Delivered

- FastAPI application, health/readiness interfaces, configuration, request correlation, safe logging, and redaction.
- Pydantic contracts for six agent identifiers, AgentRequest/AgentResult, safe errors, provider provenance/Quote, portfolio identities, and RunEvent v1.
- React/TypeScript/Vite/Tailwind foundation with five navigation shells, health display, shadcn/ui-compatible tokens, and synthetic Inspector timeline.
- Backend/frontend tests, lint/typecheck/format/build commands, local run documentation, and credential-free configuration. pnpm is used for the frontend after npm 10.9.7 failed internally while resolving Vitest peer dependencies.

#### Verification evidence

The repository-level verification command completed successfully:

~~~text
UV_CACHE_DIR=/private/tmp/aifa-uv-cache make verify
Backend: Ruff format/check, strict mypy, and pytest with coverage passed.
Frontend: Prettier, ESLint, TypeScript, Vitest, and Vite production build passed.
~~~

Detailed results:

- Backend: 10 tests passed; 96% statement coverage; 23 source files passed strict mypy; Ruff reported no formatting or lint errors.
- Frontend: 3 component tests passed; ESLint, TypeScript, and Prettier checks passed; Vite 8.3.5 built 66 modules successfully.
- Runtime: direct API and Vite-proxied `GET /api/health` returned HTTP 200 with `degraded`; `GET /api/health/ready` returned the intentional HTTP 503 `not_ready` state.
- Browser QA: all five destinations were exposed as accessible buttons; the Inspector rendered the labeled synthetic RunEvent v1 timeline; the health badge reported `API live · M0 not ready`.
- Contract fixture: the same versioned synthetic RunEvent JSON is imported by the frontend and validated by the backend test suite.

#### Security and privacy

- Development hosts default to 127.0.0.1.
- No authentication or persistent user data exists; the UI labels local M0 limitations.
- Request logs contain method, path, status, duration, and correlation identifier only.
- Redaction protects credential, prompt, holding, and transaction keys; trace metadata uses an allow-list.
- Synthetic events contain no raw financial data, credentials, prompts, hidden reasoning, or measured provider/model usage.

#### Deviations and limitations

- Qdrant readiness is intentionally not ready in M0. The backend reports the expected aliases and schema but performs no network connection or collection creation.
- React Flow and Recharts are dependency foundations only; no graph or financial chart is rendered.
- Playwright was not added because M0 browser behavior is covered by component tests and there is not yet an end-to-end product workflow.
- pnpm 11.25.0 is used for frontend installation because the available npm 10.9.7 client failed internally while resolving the dependency graph. The resulting pnpm lockfile is checked in.
- Production authentication, protected storage, retention enforcement, and public deployment controls remain unimplemented.

#### Open decisions before M1

- Select Qdrant hosting mode for local development and evaluation.
- Select and version dense and sparse representation models.
- Approve the Qdrant payload schema, chunk policy, relevance gates, and fixed retrieval set.
- Approve source registry entries and permitted-use treatment for the initial Finance and Tax content.

#### M1 entry recommendation

M0's executable foundation is ready. Begin M1 after the open Qdrant, representation-model, payload-schema, and source-registry decisions have owners or approved experiment plans.
