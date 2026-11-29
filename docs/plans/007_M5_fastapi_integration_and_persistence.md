# M5 — FastAPI integration and persistence

Sequence: `007`

[Implementation plan index](../04_implementation_plan.md) · Previous: [M4.1](006_M4_1_production_llm_adapter_and_live_model_qualification.md) · Next: [M6](008_M6_react_product_experiences.md)

**Deliverables**

- Versioned REST resources for Active and Archived Sessions, archive/history/permanent deletion, chat Runs, Portfolios/import validation, Portfolio Snapshots, market queries, goal projections, and authorized trace history.
- SSE for conversational chunks and RunEvents with documented replay or REST recovery.
- Durable local adapters for checkpoints, saved portfolios, run summaries/events, Session archive/history/permanent deletion, and retention; idempotency for artifact-creating requests.
- An application-owned durable provider-cache port and relational adapter for normalized historical daily bars, with a bounded memory front cache, range-coverage and gap detection, recent-tail revalidation, provider/schema/policy isolation, concurrent-request deduplication, and administrative purge. Current quotes and news retain short endpoint-specific lifecycles unless separately approved.
- OpenAPI-driven or contract-verified frontend types and readiness for storage/Qdrant/providers.
- FastAPI and outbound-client OpenTelemetry instrumentation with W3C trace-context propagation; JSON logs enriched with trace, span, request, execution, and Run identifiers when available.
- OTLP/Collector configuration for enabled signals, with backend request/error/latency, provider/retrieval timing, retry/rate-limit, cache, and persistence metrics using bounded low-cardinality attributes.

**Dependencies:** M1–M4.1. ADR-026 validation must select the concrete local relational store and record provider-specific refresh, retention, migration, and risk-acceptance behavior before implementation.

**Acceptance:** REST is authoritative; reconnect deduplicates events; cross-session reads/streams fail; restart behavior matches configured retention; clearing archives the Active Session without removing history; Archived Sessions are read-only and explicit permanent deletion removes defined user artifacts; partial and not-ready states use stable errors; inbound and outbound trace context correlates with logs and RunEvents; telemetry remains non-blocking and no metric label or exported attribute exposes protected or unbounded identifiers. A complete, fresh historical range survives restart without a provider call; an overlapping or partially stale request fetches only missing/provider-approved refresh coverage; stored observations never cross provider, adjustment, currency, or schema/policy boundaries; and every response truthfully distinguishes memory hit, durable hit, partial hit, stale, and unavailable states. Owner-only unverified-rights retention requires explicit local risk acceptance and cannot pass shared-demo or public-deployment readiness.

**Tests:** OpenAPI snapshots/contracts, REST/SSE framing, last-event/recovery behavior, concurrent Runs, authorization scope, restart, idempotency, Active-to-Archived transitions, read-only history, permanent deletion, schema migration, CORS/local bind, resource limits, W3C context propagation, log/trace correlation, metric cardinality, health-endpoint exclusion, and unavailable Collector/exporter behavior. Provider-cache tests cover exact and overlapping ranges, gap-only fetches, recent-tail refresh, stale fallback, no-call restart reuse, concurrent request coalescing, provider/currency/adjustment/schema isolation, malformed or migrated rows, purge, retention expiry, and owner-only versus shared/public rights gates.

**Evidence:** The consolidated delivery record below contains the interface specification, migration records, contract test results, SSE transcript, lifecycle/isolation evidence, provider call-count and restart-reuse transcripts, cache schema and purge record, retention/rights configuration, correlated FastAPI/module trace sample, metric inventory, Collector/exporter configuration, and documented local security posture.

## Consolidated delivery record

This section contains the complete milestone-owned delivery record alongside the plan it fulfills.

### M5 delivery report — FastAPI integration and durable local persistence

Date: 2026-10-29
Status: Complete for the production-oriented private local demonstration  
Scope: PR-004, PR-006, PR-010–PR-013; QR-001–QR-007, QR-010, QR-011,
QR-014, QR-015; ADR-003, ADR-007, ADR-011, ADR-014, ADR-019, ADR-026, ADR-027

#### Outcome

M5 delivers authoritative versioned FastAPI resources for Sessions, Runs, saved Portfolios,
Portfolio Snapshots, market queries, goal projections, and authorized trace history. Run creation
executes the existing six-agent graph; stable REST resources carry terminal state while replayable
SSE carries persisted RunEvents plus a terminal response chunk. `Last-Event-ID` resumes after a
known event without replaying it, and REST history remains the recovery source.

Application schema version 3 stores local resources and normalized historical daily bars in
SQLite. The official LangGraph SQLite saver persists checkpoints through a dedicated connection to
the same file using strict deserialization. Startup applies transactional migrations, rejects a
newer schema, purges expired records/cache rows, and removes checkpoint threads for expired
Sessions. Schema version 1 upgrades in place by adding Archived Session state, and version 3 adds a
nullable submitted request message to Run records so legacy history remains readable. Clearing an Active
Session archives it as read-only history while preserving owned data and its checkpoint; permanent
deletion is rejected until archive, then cascades owned data and explicitly removes the checkpoint
thread. Archived Sessions remain subject to the configured retention expiry.

The ADR-026 cache uses a bounded exact-request memory tier over a relational range cache. It
isolates provider, instrument, interval, currency, adjustment basis, schema, and policy; reuses
fresh coverage after restart; fetches only gaps and an approved recent-tail refresh window;
coalesces concurrent same-key calls; recovers from malformed rows; preserves stale data only with
truthful warnings; and supports token-protected administrative purge. Unverified live-data
retention is allowed only through explicit owner-only risk acceptance and fails shared/public
readiness.

FastAPI, HTTPX, workflow modules, providers, retrieval, cache, and persistence emit
privacy-filtered OpenTelemetry signals. W3C context correlates inbound requests, module spans,
RunEvents, and outbound calls. JSON logs add bounded correlation fields. An optional loopback OTLP
Collector configuration exports traces and metrics to a debug sink; exporter failure cannot change
product behavior. LangSmith remains an optional agent/LLM backend and is not the source of Run
history or operational metrics.

#### Interfaces and configuration

- `api/routes/v1.py`: versioned resources, stable safe errors, idempotency, authorized history,
  replayable SSE, and administrative cache purge.
- `persistence/`: schema/migrations, repositories, archive/history/deletion/retention behavior, and official
  `SqliteSaver` construction.
- `providers/durable_cache.py`: two-tier historical range cache and provenance transitions.
- `observability/factory.py` and API middleware: OTLP-capable runtime, FastAPI/HTTPX
  instrumentation, bounded metrics, and structured correlation logs.
- `contracts/api/public-http.v1.json` and `frontend/src/types/contracts.ts`: exact `/api/v1`
  manifest plus contract-verified frontend resource/cache types.
- `.env.example`, `compose.yaml`, `ops/otel-collector.yaml`, and `Makefile`: documented local
  storage/cache/telemetry settings and M5/Collector commands.

Default settings are: loopback binding; 30-day Session and RunEvent retention; 365-day Portfolio
retention; 3,650-day maximum eligible historical-bar retention; seven-day recent-tail refresh after
six hours; 128 memory entries for five minutes; OTLP export disabled; local admin purge disabled
until a token is configured. Credential-free mode is deterministic and requires no external call.

#### Acceptance and evidence

| Gate | Result |
| --- | --- |
| API contract, idempotency, errors, CORS, limits, and concurrent Sessions/Runs | Passed |
| Session/history/stream isolation, restart, archive/read-only history, deletion, expiry, and checkpoint cleanup | Passed |
| SSE framing, stable IDs, replay cursor, and REST recovery | Passed |
| Migration compatibility and newer-schema rejection | Passed |
| Exact/overlap/restart cache reuse and gap-only provider calls | Passed |
| Memory/durable/provider/partial/stale/unavailable provenance | Passed |
| Cache concurrency, key isolation, malformed rows, expiry, and purge | Passed |
| Owner-only versus shared/public unverified-rights readiness | Passed |
| Inbound/outbound W3C propagation, route cardinality, health exclusion, and metric inventory | Passed |
| Throwing telemetry/exporter adapter leaves product result unchanged | Passed in the existing M4 regression included by the full backend gate |

Evidence is under `backend/artifacts/persistence/`. The authoritative interface manifest is
`contracts/api/public-http.v1.json`; Collector configuration is `ops/otel-collector.yaml`.

#### Verification record

- `make m5-check` — passed: 109 backend source/test files formatted, Ruff clean, 109 source files
  type-checked, and 32 focused tests passed in 1.35 seconds.
- `make backend-check` — passed: 117 files formatted, Ruff clean, 109 source files type-checked,
  169 tests passed, 1 Qdrant integration test skipped, 3 opt-in live tests deselected, and 87%
  total coverage.
- `make frontend-check` — passed: Prettier, ESLint, TypeScript, 13 Vitest tests, and the Vite
  production build.
- `docker compose --profile observability config --quiet` — passed.

No live provider, OpenAI, LangSmith, Qdrant, or telemetry-backend call was required or made by
these final M5 gates. The Qdrant skip is intentional when no opt-in integration URL is supplied;
M1 records its separate integration evidence. Live provider/model tests remain explicit markers.

Post-completion response-contract maintenance added a distinct 4,000-character user narrative
bound to the M5 interface manifest and FastAPI schemas. A 1,399-character deterministic narrative
regression proves exact preservation through the Agent result, Workflow result, SQLite Run record,
REST recovery, and SSE response chunk; RunEvents remain short and response-free. The current full
offline gate passes 175 backend tests with 87% coverage and 15 frontend tests. The separately
approved one-call OpenAI semantic replay is recorded with M4.1 evidence, not as an M5 gate.

Portfolio lifecycle maintenance qualifies the existing Session-scoped Portfolio delete resource.
Deletion cascades saved Snapshots and authorized agent context, now also removes the corresponding
idempotency record so the same user-controlled Portfolio can be imported again without a stale
reference. The focused API regression verifies cross-Session denial, cascade deletion, an empty
authorized list, and same-key re-import. Eleven focused M5 API tests, Ruff formatting/lint, and mypy
over 110 source files pass.

Run-context maintenance keeps the existing `context_references` API as the authorization seam for
Assistant portfolio questions. The Portfolio specialist now consumes every distinct authorized
Portfolio reference in request order, calculates a separate Snapshot for each, and returns a
clarification when none resolves in the Run's Session. It no longer silently selects the first of
several references. The model receives bounded deterministic facts for explanation and cannot
combine Portfolio or currency totals. Focused agent regressions cover no-context, one-context, and
explicit multi-context behavior without a live provider or model call.

Explicit-label maintenance adds a deterministic server-side convenience before that clarification:
after Portfolio Analysis is selected, one explicitly quoted label can resolve to its opaque context
identifier only when exactly one saved Portfolio in the active Session matches after bounded
normalization. The repository lookup is Session-scoped; duplicate, absent, multi-label, and
cross-Session cases retain explicit selection. The API contract is unchanged, and natural-language
classification remains the model's responsibility rather than a label substring router.

Conditional Portfolio continuation maintenance adds the versioned
`POST /sessions/{session_id}/runs/{execution_id}/continue` resource. It accepts only bounded opaque
context identifiers for a source Run that is waiting on typed Portfolio input, re-authorizes every
identifier in the same Active Session, and creates a separately persisted Run linked to its source.
The continuation preserves the original selected-agent set and enters the graph at the context gate,
so the classifier is not invoked twice. Repeated continuation attempts return the already linked Run;
cross-Session, missing, non-Portfolio, and non-waiting contexts fail closed with safe errors.

Portfolio follow-up maintenance preserves the last successfully authorized Portfolio references as
checkpointed graph state under the existing Session-plus-Workflow thread key. Each later Portfolio
route re-authorizes those opaque identifiers through the Session-scoped context repository before
specialist execution. `WorkflowRunResult.portfolio_context_references` reports the resulting scope
through the additive version-1 response contract; it contains no Portfolio rows or labels. A new
Run may explicitly supply replacement references, which take precedence over the checkpoint only
when every supplied reference is currently authorized. Invalid, deleted, mixed, or cross-Session
replacement lists clear the stale scope and return typed selection rather than silently analyzing
the old Portfolio. The contract manifest verifies the backend array bound and frontend consumer.

#### Security, privacy, and lifecycle impact

- The demo remains unauthenticated and is allowed only on loopback. Session scope prevents
  accidental cross-session access but is not identity or authorization for a public service.
- Request bodies, prompts, portfolio rows, provider payloads, credentials, hidden reasoning, and
  unrestricted results are absent from logs, metric attributes, and operational spans. Persisted
  RunEvents use the existing redaction/allow-list path.
- New Run records persist the submitted request message for authorized conversation history. It
  follows Session retention/archive/deletion, remains absent from logs/metrics/operational traces,
  and is unavailable rather than inferred for pre-migration Runs.
- SQLite is a local private-demo store. It is not encrypted by this application and has no backup,
  disaster recovery, distributed locking, or multi-instance coordination.
- Archive is not indefinite preservation: Archived Sessions follow the same configured 30-day
  Session retention and can be removed by expiry or explicit permanent deletion.
- Provider cache rows contain normalized derived bars and coverage plus provenance, entitlement,
  retention label, and expiry. They exclude raw payloads, credentials, news bodies, and user
  portfolio context.
- Owner-only unverified-rights acceptance does not establish contractual permission. It cannot
  satisfy shared-demo or public readiness.
- Active Portfolio checkpoint state contains only opaque context identifiers. Every reuse or
  replacement is re-authorized against the current Session, and an invalid replacement cannot
  silently fall back to the previously selected Portfolio.

#### Limitations and unresolved decisions

- Strong identity, per-user authorization, a managed public store, encryption/key management,
  backup/recovery, availability objectives, and public threat review remain ADR-019 work.
- SQLite and in-process request coalescing are bounded local-demo choices, not distributed
  concurrency controls. The synchronous FastAPI Run endpoint does not provide cancellation after
  client disconnect; later reliability evaluation must revisit cancellation and scale.
- The supplied Collector uses a local debug exporter. A protected operational backend, sampling,
  retention, dashboards, and alerts remain deployment decisions.
- Current quotes and news keep their existing short in-memory lifecycles. Only normalized daily
  history has approved M5 durable behavior.
- Live cache/display/redistribution rights are still account- and provider-specific. Public or
  shared operation remains blocked until an approved rights decision changes readiness state.
- Frontend product experiences and browser telemetry remain M6; the Inspector remains M7.

M5 remains within its acceptance gate. M6 has since completed; M7 is the next permitted milestone.
