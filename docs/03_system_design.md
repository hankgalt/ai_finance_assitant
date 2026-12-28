# AI Finance Assistant — System design

Version 1.52 | Status: Product baseline, completed M12 staging adoption, active M13 production
design, and independent planned M13.1/M14 successors | 2026-12-21

## 1. Architecture principles

- Keep the web client behind a versioned FastAPI interface; business rules do not run in the browser.
- Use LangGraph to route and coordinate exactly six specialist agents.
- Put financial calculations, import validation, retrieval, and provider behavior in deep modules with small typed interfaces. Agents interpret results; they do not own arithmetic or persistence.
- Treat external content and uploaded files as untrusted data.
- Keep imported user data, provider enrichment, and calculated outputs separate and traceable.
- Build and evaluate knowledge collections offline; runtime connects to an activated persistent Qdrant collection.
- Emit measured execution events as work happens; never reconstruct a trace from the final answer.
- Make local-demo and production security postures explicit.

## 2. Runtime topology and orchestration

~~~mermaid
flowchart TD
  UI[React application] -->|versioned REST and SSE| API[FastAPI]
  API --> AUTH[Session and access checks]
  AUTH --> GRAPH[LangGraph workflow]
  GRAPH --> ROUTER[Router and safety policy]
  ROUTER --> QA[Finance Q&A]
  ROUTER --> PORT[Portfolio Analysis]
  ROUTER --> MARKET[Market Analysis]
  ROUTER --> GOAL[Goal Planning]
  ROUTER --> NEWS[News Synthesizer]
  ROUTER --> TAX[Tax Education]

  QA --> RET[Retrieval module]
  TAX --> RET
  RET --> QD[(Persistent Qdrant)]
  ROUTER -. qualified exact-route reuse .-> RC[ModelResponseCache]
  QA -. evidence-bound generation reuse .-> RC
  TAX -. year-and-evidence-bound generation reuse .-> RC
  RC --> REDIS[(Loopback Redis)]

  PORT --> PM[Portfolio analysis module]
  PORT --> MDP[Market-data adapter]
  MARKET --> MDP
  GOAL --> GP[Goal projection module]
  NEWS --> NP[News-provider adapter]

  GRAPH --> CP[(Checkpoint store)]
  GRAPH --> EVENTS[Run-event recorder]
  EVENTS --> RS[(Run-event store)]
  RS -->|REST history and SSE| API

  INGEST[Offline ingestion and evaluation] --> CANDIDATE[(Candidate Qdrant collection)]
  CANDIDATE -->|validate and activate alias| QD

  MCP[Read-only MCP adapter] --> AUTH
  MCP --> RET
  MCP --> PM
  MCP --> GP
  MCP --> MDP
~~~

One Run follows: normalize and validate request → apply access and safety policy → classify intent → reject unrelated general knowledge or select one or more agents → check required authorized context → execute independent agents concurrently where safe → synthesize structured results → validate citations, provenance, and safety → persist terminal state. Dependent work remains ordered; for example, a portfolio must be validated before enrichment and valued before a news question can be contextualized to its holdings.

Intent classification uses the Run's fixed ModelAdapter and a closed `RoutingModelOutput` schema containing only allowed Agent identifiers and a bounded reason category. The classifier is the normal graph entry path: it routes only explicit financial education, U.S. investment-tax education, financial news, saved-Portfolio, market-data, and financial-goal requests. Unrelated weather, politics, sports, entertainment, geography, and general-knowledge questions return `out_of_scope` with no specialist execution; an explicit financial connection is required before such a subject can route. The router supplies the untrusted user message and prior selected agents as data, enables no tools, records model identity/usage separately from the route outcome, and fails closed when the provider or schema is unavailable. Credential-free tests use scripted routing outputs at the same seam; they do not claim to measure live-model semantic accuracy.

Under ADR-028, M6.1 may reuse an exact route only for a previously qualified standalone public Finance Q&A or U.S. Tax Education request in the same opaque authorized Session scope and with no authorized context references. For a semantically similar question, normal routing still runs. Each eligible agent performs current retrieval before a generation-cache lookup; Tax also resolves the applicable year first. A generation hit is valid only when its Session scope, exact agent/version/locale/jurisdiction/tax-year filters, and active-evidence fingerprint match, and citations are rebuilt from the current Evidence. Thus a cache can avoid model work without becoming routing authority, knowledge authority, conversation memory, or the source of a Run's citations.

Execution has maximum graph hops, per-tool timeouts, an overall deadline, and model/token budgets. An independent agent failure can yield a partial result with structured warnings. Missing required user input yields a clarification result, not guessed data.

## 3. Six-agent interfaces and interaction limits

All agents accept an AgentRequest containing Run, Session, Workflow, user-message, authorized context references, locale/jurisdiction, and deadline. All return AgentResult with agent identifier, status, summary, structured facts, evidence, visualization data where applicable, as-of fields, warnings, and typed errors.

| Agent | Domain input | Output | Allowed tools/modules | Dependencies | Failure behavior | Interaction boundary |
|---|---|---|---|---|---|---|
| Finance Q&A | Educational question, declared experience level, conversation context | Grounded explanation, definitions, examples, risks, citations, uncertainty | Finance Education retrieval and grounded-response adapter | Active Finance KB, LLM adapter | No relevant evidence → say evidence is insufficient; incompatible collection → unavailable | Does not value portfolios, project goals, interpret personal taxes, or issue buy/sell instructions |
| Portfolio Analysis | Authorized Portfolio identifier or validated import; analysis options; valuation time | Portfolio Snapshot, allocation/concentration/expense results, cost-basis unrealized gain/return with coverage, coverage, provenance, warnings, explanation | Portfolio import/validation, security enrichment, MarketDataProvider, deterministic portfolio analysis | Portfolio data, provider adapter/cache, calculation policy | Invalid rows → validation report; missing usable prices → partial coverage; optional enrichment unavailable with complete saved-price coverage → completed with provenance warning; provider and saved prices both unavailable → partial | Does not invent data, predict returns, make suitability decisions, or overwrite imports |
| Market Analysis | Security identifiers, date range, requested statistics | Current/historical observations, descriptive statistics, provenance, freshness, limitations | MarketDataProvider and deterministic time-series statistics | Provider adapter/cache | Rate limit/timeout → bounded retry then stale cache or unavailable; invalid symbol → typed error | Describes history and context; does not turn performance into a guaranteed forecast or own goal assumptions |
| Goal Planning | Goal amount/date, starting resources, contribution schedule, inflation/return scenarios, declared risk tolerance; optional authorized summaries | Deterministic scenarios, contributions/growth decomposition, shortfall/surplus, assumptions, warnings | Goal projection module; read-only Portfolio Snapshot and future CashFlowSummary access | Calculation policy and authorized summaries | Missing fields → clarification; invalid horizon/rate → validation error; incomplete summary → labeled partial scenario | Remains separate from Market Analysis; market history may inform education but does not silently set future-return assumptions |
| News Synthesizer | Topic, security identifiers, time window, optional authorized portfolio summary | Dated attributed story summaries, fact/interpretation labels, relevance, limitations | NewsProvider; optional Market Analysis result supplied through graph | News provider and LLM adapter | Authorized context → use its query/window; uppercase ticker without context → construct a minimized ticker query; explicit broad financial-news intent → use the fixed `latest financial news` query; both defaults use a labeled seven-day window; no safe public topic → clarify; no recent stories → explicit empty state; provider failure → unavailable | Does not treat news as price prediction, retrieve unapproved sources, or expose portfolio records or raw user prompts to the provider |
| Tax Education | U.S. federal tax-education question, requested tax year, account/investment concept, jurisdiction | Educational explanation, applicable year/jurisdiction, authoritative citations, caveats | Tax Education retrieval and grounded-response adapter | Active Tax KB and LLM adapter | Explicit year → exact-year evidence only; omitted year → select the best-supported year from ranked matching evidence, use unique-document and chunk coverage as tie-breakers, use the latest year only for a remaining tie, then retrieve that exact year and label the choice; no authoritative evidence → abstain; unsupported jurisdiction → out-of-scope | Does not calculate an individual return, make elections, provide legal advice, or silently apply current law to historical years |

Multi-domain requests are decomposed by the router. Agents never call one another recursively; the graph supplies another agent’s structured result when composition is required. Goal Planning and Market Analysis always remain separate nodes and authorities. When at least two selected specialists return usable `ok` or `partial` results, the graph's synthesis node makes one bounded structured-model call over their summaries, warnings, and source identities. The synthesis prompt may organize only claims already present in those results and must preserve domain, tax-year, jurisdiction, freshness, provenance, and limitation boundaries. It cannot invent citations, recalculate deterministic facts, or act as a seventh agent. The original `AgentResult` objects remain authoritative and separately available. If synthesis fails, the Run becomes `partial`, retains every specialist result and typed failure, and returns their ordered summaries with an explicit fallback warning. Single-specialist Runs make no synthesis call.

## 4. Core modules and seams

| Module | Interface responsibility | Adapters or implementation notes |
|---|---|---|
| PortfolioImport | Parse manual/JSON/CSV/XLSX input and return imported records plus all safe validation findings | Format parsers remain internal; tests exercise the common interface |
| SecurityEnrichment | Resolve allowed identifiers and return provenance-bearing reference fields without mutating input | External reference providers and deterministic fakes |
| PortfolioAnalysis | Convert imported records, enrichment, and a consistent quote set into a Portfolio Snapshot | Pure deterministic implementation |
| GoalProjection | Produce inflation-aware, recurring-contribution scenarios and decompositions | Pure deterministic implementation |
| KnowledgeRetrieval | Search one logical KB with filters and an explicit retrieval strategy; return ranked Evidence or no-evidence | Qdrant adapter and in-test adapter |
| MarketDataProvider | Return standardized Quote and historical series results with freshness/error state | One or more external adapters plus fakes |
| NewsProvider | Return attributed NewsItems for a query/time range | External adapter plus fake |
| CheckpointRepository | Load and save workflow state by authorized Session and Workflow version | In-memory test adapter and durable runtime adapter |
| RunEventRepository | Append ordered events and read authorized run history/replay | In-memory fixture adapter and durable adapter where restart replay is required |
| LLM | Return schema-validated model output and measured usage metadata when provided | Configured provider adapter plus deterministic fake |
| ModelResponseCache | Reuse eligible schema-validated route/generation outputs under exact policy and evidence filters; never cache a complete Run | Disabled and deterministic in-memory adapters; loopback Redis 8/RedisVL private-demo adapter |

Ports exist only at seams that genuinely vary, normally production and test adapters. Internal helpers are not exposed just to make tests easier; observable behavior is tested through each module’s interface.

M4.1 selects OpenAI `gpt-6.1-sol` as the conditional live adapter and keeps the deterministic
adapter as the credential-free default. `WorkflowApplication` creates one fixed model adapter per
Run and shares its eight-attempt budget across one routing decision, up to six specialist
responses, and one conditional multi-agent synthesis response. The live adapter uses Responses
structured output with `store=False`, no tools, bounded untrusted input assembly, deadline-aware
timeout, and typed failures. Routing and the four non-grounded specialists use low reasoning
effort; Finance, Tax, and multi-agent synthesis use medium. Generated output is limited to
explanation and warnings: agents return deterministic module facts and provider
provenance from their original code-owned values, never model-restated arithmetic. Model and
prompt identifiers plus provider-reported token usage are allow-listed on measured events; model
cost remains unavailable until an approved versioned calculator exists. See the
[model selection record](research/models/openai_model_selection.md).

M6.1 places `ModelResponseCache` at the structured model boundary rather than wrapping the whole
workflow or configuring a framework-global cache. Exact-route keys use the normalized qualified
request, opaque server-derived Session scope, and routing contract versions. Finance Q&A and U.S.
Tax Education semantic lookup happens only after corresponding current retrieval and uses a pinned
local encoder plus exact filters for agent, model/provider, prompt, Workflow, response
schema, cache policy, locale/jurisdiction, and an evidence fingerprint over the active collection
version and ordered chunk identifiers/content hashes; Tax also requires an exact resolved tax year.
The initial Redis policy is loopback-only,
non-persistent, administratively purgeable, and bounded to a 24-hour maximum TTL. It stores only a
normalized policy-qualified public education query and validated structured response; raw Session
identifiers are not stored and cross-Session reuse is prohibited. Portfolio, Market, News, Goal,
multi-agent requests, context-dependent follow-ups, personalized inputs, and unsuccessful
results bypass reuse. Redis failure is a bounded cache bypass, not a workflow failure.

User-facing model summaries use a separate 4,000-character narrative contract across structured
model output, Agent results, Workflow results, durable Run records, REST, and SSE. The 512-character
`ShortText` contract remains for labels, warnings, errors, and bounded execution-event metadata;
it must not be reused to clip an otherwise successful answer. Model warnings contain only
user-relevant domain limitations or missing evidence. Provider incompleteness and generation
failures remain typed application failures rather than model-authored warnings.

## 5. Portfolio model and data flow

### 5.1 Imported records

Portfolio:

- portfolio_id, label, base_currency, imported_at, source_kind, source_file_hash;
- Accounts.

Account:

- account_id, portfolio_id, account_type, optional institution_label;
- Holdings.

Holding:

- holding_id, account_id, source_row, identifier_type/value;
- quantity, currency;
- optional asset_class, cost_basis_amount, cost_basis_basis, acquisition_date/lots;
- optional user_price, user_price_as_of, user_price_provenance;
- optional expense_ratio and sector;
- explicit missing fields and accepted warnings.

Imported records preserve raw field values needed for diagnostics, but unsafe formulas or executable content are neutralized. A source-file hash supports duplicate detection without becoming a permanent copy of the upload.

### 5.2 Provider-enriched records

SecurityReference contains holding_id, canonical identifiers, display name, verified asset class/sector, trading currency, expense ratio, field-level provider provenance, retrieved_at, and conflict flags. Quote contains identifier, price, currency, market_as_of, retrieved_at, provider, delay status, stale status, and cache status.

Enrichment is additive. Conflicts with imported fields become warnings with both sources retained.

### 5.3 Calculated records

PortfolioSnapshot contains snapshot_id, portfolio_id, calculated_at, calculation_policy_version, quote-set identifier, per-holding values, total by currency/base currency when supported, allocations, classification concentrations, expense metrics and covered allocation, diversification heuristic/version, valuation coverage, and warnings.

The flow is:

~~~text
uploaded bytes → safe parser → imported records + validation report
imported records → enrichment adapters → security references + quotes
imported records + enrichment + one quote set → deterministic analysis → Portfolio Snapshot
Portfolio Snapshot → agent explanation and UI charts
~~~

Original uploaded files are deleted after parsing under the configured local retention mode unless the user explicitly chooses a supported retained-artifact mode. Deleting a Portfolio also deletes its imported records, enrichment, and snapshots according to the retention policy.

## 6. Deterministic financial calculations

Portfolio value for holding i is quantity_i × price_i using a single identified quote set. Total and allocation exclude holdings without usable prices and report both priced and unpriced coverage. Mixed currencies require explicit conversion provenance; otherwise totals remain partitioned by currency. Weighted expense ratios always report the percentage of portfolio value with a known ratio. Asset and sector concentration are calculated only over classified coverage. A diversification value is a transparent versioned heuristic, never an objective or personalized risk rating.

GoalProjection accepts starting amount, contribution amount/frequency/timing, horizon, nominal return assumption, inflation assumption, fees when modeled, and scenario labels. It special-cases zero return, documents compounding and rounding, and returns nominal value, inflation-adjusted value, total contributions, modeled growth, and shortfall/surplus. Scenarios are user-controlled illustrations, not predictions. Declared risk tolerance is explanatory context and cannot authorize a suitability recommendation.

Use Decimal or another approved explicit precision policy for monetary operations. Golden examples, properties, and metamorphic relations validate the interface; an LLM output is never an arithmetic oracle.

## 7. Offline knowledge ingestion and activation

The ingestion application is a separate administrative workflow:

1. **Discover and register sources.** Add a SourceRegistry entry with authority, URL, use/redistribution notes, logical KB, review cadence, jurisdiction, and effective/tax years.
2. **Fetch documents.** Retrieve only approved content and record response metadata, source version, and raw content hash.
3. **Extract and normalize.** Convert permitted content to normalized text while preserving headings, tables where meaningful, document identifiers, and source anchors.
4. **Validate.** Check required provenance, readable content, supported jurisdiction/year, use policy, extraction quality, and quarantine/error state.
5. **Detect duplicates and changes.** Compare canonical source identifiers and hashes; skip unchanged content idempotently, relate duplicates, and create a new document version for changes.
6. **Chunk by document structure.** Preserve section paths, page/anchor references, effective dates, tax years, and sufficient standalone context.
7. **Generate representations.** Create version-identified dense vectors and sparse representations where the collection policy requires them.
8. **Persist to Qdrant.** Write candidate collection points with stable chunk IDs and payload schema; never write directly over the active version.
9. **Evaluate retrieval.** Run schema checks and the fixed logical-KB test set, compare against the active baseline, inspect failures, and record metrics/configuration.
10. **Activate a validated version.** Atomically move the logical active alias after approval. Keep the prior collection for a bounded rollback period.

Each point payload includes logical_kb, collection_version, document_id, document_version, chunk_id, title, publisher, canonical_url, source_type, section_path, effective dates, tax_year, jurisdiction, content_hash, fetched_at, reviewed_at, permitted_use, and status. Model identifiers and payload schema version belong to collection metadata and the ingestion manifest.

Application readiness checks both Finance and Tax active aliases, required named vectors/sparse fields, payload schema, model versions, and a collection-ready marker. Failure produces a specific not-ready health result. Runtime never fetches the corpus or embeds content during startup.

## 8. Retrieval and knowledge lifecycle

KnowledgeRetrieval accepts logical KB, query, filters, top_k, relevance policy, and strategy:

- dense semantic search for conceptual queries;
- sparse lexical search for exact terms, form numbers, or identifiers;
- dense/sparse search fused with Reciprocal Rank Fusion for query classes shown to benefit;
- metadata filters for source, category, date, document version, status, and, for Tax, tax year and jurisdiction.

The module returns ranked Evidence with score type, rank, stable source identifiers, source anchor, collection/model versions, and attribution fields. Results below the calibrated relevance policy are discarded. Agents receive bounded excerpts and metadata; a citation validator confirms that cited evidence came from the Run.

Maintenance separates checks from indexing:

| Content | Source-change check | Human review | Re-index trigger |
|---|---|---|---|
| Financial fundamentals | Quarterly | Quarterly or on material change | Validated content hash changed |
| Investment products/regulatory guidance | Monthly | On material change | Validated content hash changed |
| Tax publications/guidance | Monthly and event-driven | On new/revised guidance | New document/tax year or changed hash |
| Representation models | On planned model change | Comparative retrieval review | Always build a new collection version |

Historical Tax collection content remains queryable by year. Superseded guidance is marked, not destroyed, unless use rights require removal.

## 9. External providers and failure behavior

Provider results use a common envelope: status, provider, requested identifier/query, data, market/published timestamp, retrieved_at, delay, cache age/hit, license/entitlement label when needed, warnings, and typed error.

The provider policy defines rate limits, concurrency, timeout, retry eligibility, exponential backoff with jitter, circuit state, and cache TTL by endpoint. Authentication and invalid requests are not retried as transient failures. On timeout, quota, or outage, the module may return a valid cached result only with its original timestamp and stale state; otherwise it returns unavailable. Demo fixtures and fallback providers are always labeled.

News preserves publisher and publication time and distinguishes source text from generated interpretation. Market statistics are computed from returned structured series rather than model guesses.

M3 implements the application ports with deterministic credential-free adapters, conditional Alpha
Vantage and Massive market adapters, and a conditional Tavily news adapter under ADR-024/025.
`AIFA_PROVIDER_MODE` has exactly two current values, `credential_free|live`, and
`AIFA_MARKET_DATA_PROVIDER` selects one live market adapter before workflow execution.
`AIFA_MODEL_MODE=credential_free` is valid and required exactly when the provider mode is
`credential_free`; live model modes are extensible and currently include `openai_live`. Each bundle
uses one provider profile and one market adapter. A live deployment requires the complete selected
model, market, and news configuration; missing credentials, rights approval, budget, or readiness is
an error and never silently selects a fake provider, another live provider, or a partial live
profile. The initial bounded in-memory cache is scoped to the provider process/workflow and is not a
durable user record.

The M11 deployed live-mode contract selects the existing `openai_live` ModelAdapter, Massive, and
Tavily together only for the owner Principal. It adds no application setting name and does not
change model routing, specialist generation, synthesis, or measured RunEvent token usage. Cloud Run
receives each credential from an enabled numeric Secret Manager version; Terraform owns metadata and
IAM but never a payload. The live workload uses ten model requests per Run, five market requests per
operation and minute, five news requests per Run, ten news requests per minute, and a 180-second Run
deadline. The durable provider cache is disabled because Massive Basic retention/display rights do
not permit a shared deployment posture; existing bounded process-local caches remain. Readiness now
fails closed when the selected live model lacks a key, terms approval, or request budget. The
credential-free workload remains the default and is restored before live secrets are removed.

M5 implements ADR-026 as a two-tier durable provider cache. The memory tier serves hot exact requests; the database tier stores normalized daily bars independently by provider, canonical instrument, interval, trading date, currency, adjustment basis, and schema/policy version. A range read reports complete, partial, stale, or missing coverage, fetches only provider-specific gaps plus a configurable recent refresh window, and upserts without combining providers. Every returned series retains the source provider, original market and retrieval timestamps, freshness, cache state, and applicable entitlement/retention label. Raw provider payloads, credentials, user portfolio context, and news article bodies are not stored in this cache. Current quotes and news keep short endpoint-specific retention unless a later decision approves a different lifecycle.

Owner-only local mode may explicitly opt into long-term historical-bar retention under the ADR-026 risk exception when cache permission has not been confirmed. The setting and resulting records must state that permission is unverified, support administrative purge, and cannot satisfy readiness for a shared demonstration or public deployment. This local product-owner risk acceptance does not amend provider terms or establish redistribution rights.

Alpha Vantage quote currency is caller-supplied because the selected quote/daily endpoints do not return a currency. Massive uses the previous-day and raw daily-aggregate endpoints; its quote currency is likewise caller-supplied, and Basic data remains end-of-day with a rolling history window. Neither adapter presents these responses as realtime. Massive individual-plan data is owner-only and cannot be shown to testers or viewers without approved Business/commercial rights. Tavily is a discovery provider, not a publisher: the adapter disables generated answers and raw content, preserves the source URL/host, and labels `published_date` as provider-estimated or unavailable. Only a bounded public query may leave the backend; holdings, transactions, credentials, and user-specific financial context are prohibited.

## 10. FastAPI and React interfaces

The React application contains:

- **Conversational Assistant:** streamed response, citations, uncertainty, follow-up continuity, and partial/failure states. A completed Run renders each agent narrative once; the Workflow summary is a fallback only when no agent result exists. Chunk-level evidence is grouped by canonical source URL for display, and supplemental agent/Workflow messages are shown once by first occurrence without changing stored provenance.
- **Portfolio Dashboard:** manual/file import, validation review, snapshot selector, provenance, allocations/concentrations/expenses, warnings, and accessible tables.
- **Market Overview:** security search, timestamped current/historical data, descriptive statistics, and stale/unavailable states.
- **Goal Planning:** inputs, assumptions, deterministic scenario curves, contribution/growth decomposition, and accessible table.
- **Agent Execution Inspector:** authorized Run selector, event timeline, React Flow graph, details, sources, and measurement availability.

TanStack Query owns remote server state; frontend state is limited to interaction and view preferences. Recharts visualizations always have text/table equivalents. The browser never receives provider credentials or performs authoritative calculations.

Versioned interface groups:

- health/readiness and configuration capabilities;
- Active and Archived Sessions, history, archive, and permanent deletion;
- chat Runs, final results, event history, and SSE;
- portfolio import/validation, Portfolios, and Snapshots;
- market query;
- goal projection;
- authorized trace retrieval.

REST returns authoritative resources and terminal Run status. SSE carries typed conversation chunks and RunEvents. A client reconnects with the last event identifier when replay is supported; otherwise it reloads authorized event history and final state over REST. OpenAPI is the contract source and generated or contract-tested TypeScript types prevent drift.

M5 implements these interfaces under `/api/v1`. Artifact-creating requests accept bounded idempotency keys; reused keys return the original resource only when the request hash matches. RunEvents are persisted before replay, use stable sequence-derived event identifiers, and can be resumed with `Last-Event-ID`; the terminal conversational chunk has its own stable identifier. Every history, stream, Portfolio, Snapshot, and context lookup checks the requested Session scope. Clearing the Active Session archives it as read-only and opens a new Active Session. Archived Sessions can be listed and read; writes fail with a stable conflict. Permanent deletion requires an Archived Session and removes its owned records plus checkpoint thread. The local demo remains unauthenticated and loopback-only, so Session identifiers are isolation keys rather than proof of identity.

Assistant portfolio questions use a graph context gate after model routing. When Portfolio Analysis
is selected without an authorized Portfolio context, trusted application code may resolve one only
when the message contains an explicitly quoted label that exactly matches one saved Portfolio in the
active Session after Unicode, case, and whitespace normalization. The label is never treated as an
opaque identifier or resolved by the model. Zero matches, duplicate labels, multiple quoted matches,
or a label that exists only in another Session fail closed to the typed `portfolio_selection`
requirement; the graph does not start a specialist. React then loads the Session-scoped list and
renders an explicit single-Portfolio or “all saved Portfolios — compare separately” choice inside
that Run when at least one saved Portfolio exists. An empty authorized list renders import guidance
without the generic selection prompt, selector fieldset, or continuation action. Submitting a valid
choice creates a linked continuation Run through the context gate,
preserving the classifier's selected agents without paying for or risking a second classification.
FastAPI re-authorizes every opaque context identifier against the source Run's Session. Portfolio
Analysis calculates a separate deterministic Snapshot for every supplied Portfolio and gives the
model bounded Snapshot facts for explanation; it never silently chooses the first ambiguous
reference or combines totals across Portfolios or currencies. The original clarification and linked
result remain separately visible in history.

After a Portfolio continuation or direct authorized Portfolio Run completes, the graph records the
selected opaque context identifiers as active Portfolio scope in the existing Session-plus-Workflow
checkpoint. A later message that the model routes to Portfolio Analysis re-authorizes that scope
against the current Session and reuses it without asking the user to select again. The scope is not
injected into non-Portfolio specialist requests, is never reconstructed from raw chat text, and does
not cross Session or Workflow checkpoint keys. Missing, deleted, or cross-Session references clear
the active scope and return typed Portfolio selection instead of falling back to stale data. An
explicitly supplied authorized context list, including the Assistant's contextual Change Portfolio
control, replaces the active scope for the next Portfolio Run; a unique explicitly quoted saved
label remains a second deterministic replacement path. `WorkflowRunResult` exposes only the active
opaque Portfolio context identifiers so React can label the current scope from an authorized
Session-scoped Portfolio-list response. The control appears only after Portfolio scope exists and
opens a focus-contained modal offering one Portfolio or an explicit separately reported
multi-Portfolio comparison. Closing the modal does not alter pending context; confirmation stages
the selected opaque references for the next Portfolio question.

FastAPI and outbound HTTPX calls are OpenTelemetry-instrumented with W3C propagation. JSON logs add request, trace, span, Session, and Run identifiers when available without bodies or headers. The optional loopback OTLP HTTP Collector receives traces and metrics and currently exports only to its debug sink. Bounded operational measurements cover HTTP status class/route, workflow status, retrieval strategy, provider operation/status/retry/rate-limit, cache outcome, and persistence operation/status. Health endpoints are excluded and protected or unbounded identifiers are not metric attributes. Export failure is isolated from product behavior; RunEvents remain the authoritative execution record.

## 11. Agent Execution Inspector contract

RunEvent schema version 1 contains:

| Field group | Required content |
|---|---|
| Identity | schema_version, event_id, execution_id, trace_id, session_id, workflow_id, workflow_version, sequence |
| Subject | node_id; optional agent_id, tool_call_id, tool_name, parent_event_id |
| Lifecycle | event_type, status, started_at, completed_at when observed, duration_ms when measured |
| Routing | selected agent/node identifiers, decision outcome, sanitized reason category; never hidden chain-of-thought |
| Tool result | safe result status, provider, record counts, cache/freshness metadata, sanitized error reference |
| Error | stable error_code, safe message, retryable flag, attempt count; no credential or sensitive payload |
| Usage | input/output/total tokens and monetary cost only when supplied or calculated by an identified method; availability and method fields |
| Retrieval | logical KB, collection/version, query strategy, source/chunk identifiers, ranks and score types; excerpts omitted by default |
| Presentation | short sanitized summary and safe_metadata constrained by an allow-list |

Event types include run started/completed/partial/failed, route selected, node started/completed/failed/skipped, tool started/completed/failed, retrieval started/completed/failed, model started/completed/failed, and response chunk. Status values are pending, running, completed, partial, failed, and skipped.

Sequence is monotonically increasing within execution_id; event_id is stable for deduplication. started_at and completed_at are timezone-aware. duration_ms is derived only when both observations use a suitable clock. Missing token, cost, duration, or trace data is represented as unavailable with a reason, not zero. Each graph node lists the exact persisted sequence positions of its aggregated events. Only consecutive positions for that node are compressed into a range; gaps remain explicit because parallel or nested operations can interleave. Sequence positions never create graph edges or imply measured node duration.

Instrumentation records events at LangGraph and module execution points. The event recorder redacts before persistence. M6.1 records response-cache access using the existing tool lifecycle events with the allow-listed `model_response_cache` tool name and hit, miss, bypass, or error outcome metadata; it emits model lifecycle events only for an actual provider/model invocation. The Inspector builds dynamic nodes and edges only from recorded identifiers and relationships. A static workflow-design overlay, if shown, is visually labeled as design rather than execution.

Staged delivery remains:

- M0: schema, redaction policy, and versioned synthetic fixtures;
- M4: actual LangGraph and module instrumentation;
- M7: timeline, details, and React Flow views;
- M6.1: response-cache tool events through the generic M7 rendering seam, actual-model-call truth, and calibration fixtures;
- M8: fidelity, streaming, isolation, accessibility, and redaction evaluation.

## 12. Persistence, privacy, and security

Data classes and initial local policy:

| Data | Purpose | Initial persistence/retention requirement | Access and deletion |
|---|---|---|---|
| Uploaded file bytes | Parse portfolio | Ephemeral; delete after safe parse or failure | Parser only; cleanup tested |
| Imported Portfolio records | User analysis | Durable local store only when user saves; policy/version recorded | Owning Session/user context; delete cascades to derived user artifacts |
| Enrichment and Snapshots | Reproducible analysis | Bounded by Portfolio retention and provider terms | Same owner; deletable |
| Conversation checkpoints | Follow-up context | Durable local mode with documented retention | Owning Session; preserve on archive and delete with permanent Session deletion |
| Run records/events/traces | Conversation history, Inspector, and audit | New Run records retain the submitted request message and terminal result; legacy records may have no message; events/traces remain privacy-filtered and time-bounded | Owning Session; read-only after archive and deletion supported |
| Knowledge sources/collections | Shared education evidence | Versioned according to source rights and rollback policy | Administrative ingestion role; user deletion does not remove shared sources |
| Durable provider cache | Reliability, quota control, and reusable historical ranges | Normalized historical bars survive restart; recent bars are revalidated; quote/news retention stays endpoint-specific; local owner-only long retention requires explicit unverified-rights risk acceptance | Server only; provider/schema/policy scoped, administratively purgeable, and never presented without provenance |
| Model response cache | Reduce repeated model latency/cost for qualified standalone public Finance Q&A and U.S. Tax Education | Optional non-persistent loopback Redis; maximum 24-hour TTL; current domain evidence is rechecked before generation reuse; Tax is exactly year/jurisdiction partitioned | Server only; opaque Session/version/evidence scoped; purged on archive/deletion or administratively; no raw Session/Run identifiers, context references, or financial/provider payloads |

The local demo uses a synthetic development Principal only when explicitly configured and bound to
loopback. It is not external authentication. Opaque identifiers are not authentication. Every
resource lookup and stream checks Principal and Session scope to prevent cross-user or cross-session
leakage. Any non-loopback multi-user or public deployment requires the ADR-019 production controls
before release.

### Private multi-user identity and authorization boundary

M11 implemented and qualified the application boundary for the former internet-routable but
non-public deployment behind
Google IAP. IAP performs browser
authentication and coarse allow-list admission; it is not the resource-authorization layer. FastAPI
validates `x-goog-iap-jwt-assertion` for the configured audience and derives an immutable Application
Principal from the verified issuer and subject. Unsigned identity headers, email addresses, Session
identifiers, and frontend state are not proof of identity. The owner and each approved viewer have a
separate Principal and role; an email change does not transfer ownership. Owner and viewer roles
have full read/write access only to their own product resources; only the owner role has application
administrative access. A disabled Principal is denied at the next request boundary. An existing
in-flight request is not force-cancelled, and revocation neither reassigns nor automatically deletes
retained data.

Every Session, checkpoint, Run, RunEvent, Portfolio, enrichment, Snapshot, Goal, authorized context,
idempotency record, stream cursor, History operation, and Inspector lookup is owned or explicitly
shared by policy and checked against the current Principal. Missing ownership and cross-Principal
lookups fail closed without revealing whether another Principal's resource exists. Shared Finance and
Tax knowledge collections remain read-only product data. Caches may be shared only when their policy
contains no user context and provider/content rights allow it; the existing response-cache policy
remains Principal-and-Session scoped. Viewer live-provider access is denied until the provider-rights
decision explicitly permits that role. Local development uses the fixed, visibly labeled
loopback-development owner Principal and cannot be enabled in production or on a non-loopback host.
Both local and deployed browser navigation use `/finance_assistant`.

This IAP flow remains the historical M11 design and evidence boundary. ADR-031 supersedes it as the
active external deployment direction. The App Platform authentication and Finance authorization
boundary for M12 is defined in §15; neither design permits unsigned headers, email, or platform
admission alone to authorize Finance resources.

Local persistence uses application schema version 6 in SQLite with foreign keys, WAL for
file-backed databases, a five-second busy timeout, and transactional migrations. Version 2 adds
nullable `archived_at` state to Sessions; version 3 adds nullable `request_message` to Runs; version
4 adds Application Principals and Principal ownership to Sessions, Runs, privacy-filtered RunEvents,
Portfolios, Snapshots, authorized agent contexts, and idempotency. Legacy local rows and checkpoint
threads migrate only to the fixed loopback-development Principal. Version 5 separates optional
display email from immutable issuer/subject identity and adds the durable single-use App Platform
owner-bootstrap marker; upgrading a populated version-4 store permanently consumes that bootstrap
path. This local upgrade is not a cloud-data migration: the App Platform store starts empty. The
official LangGraph SQLite saver uses a
dedicated connection to the same local file and strict allow-listed checkpoint deserialization.
Startup rejects a newer schema, purges expired application/cache records, and removes expired
Principal/Session checkpoint threads. Archiving preserves Principal-owned records and checkpoints;
permanent Archived Session deletion cascades user artifacts, including submitted Run messages, and
explicitly deletes its checkpoint thread. Local provider-cache purge remains token-protected; under
a strong deployed identity adapter, administrative purge additionally requires the owner role.

Default local retention is 30 days for Sessions and RunEvents and 365 days for saved Portfolios. Historical cache retention is at most 3,650 days, with a seven-day recent tail revalidated after six hours and a 128-entry/five-minute memory tier. These are private-demo defaults, not public legal-policy approval. The M11 private-demo store requires ADR-030, authentication/authorization, protected storage, explicit retention jobs, and migration qualification. Backup/recovery and availability qualification remain required before a later production-readiness claim, not before the disposable private-demo MVP.

Logs and traces use allow-listed fields, pseudonymous correlation identifiers, and field-level redaction. Raw prompts, raw portfolio rows, transactions, credentials, hidden reasoning, and unrestricted tool payloads are excluded. Secrets remain server-side. File parsing enforces content and resource limits and cannot execute formulas, macros, or embedded objects.

Health distinguishes liveness from readiness for Qdrant collections, storage migrations, and required provider configuration without exposing secrets. Writes use idempotency identifiers where duplicate requests could create artifacts. Failure taxonomy covers validation, authorization, not-ready, no-evidence, upstream unavailable/rate-limited, conflict, timeout, internal, and partial.

## 13. Planned CashFlowAnalysisService

CashFlowAnalysisService remains outside the initial end-user release but gets a stable conceptual interface:

Input:

- versioned provider-independent JSON or CSV import plus a Cash-flow import profile that maps source columns and date/amount/sign conventions to canonical rows;
- authorized import_id, account_id, source type (bank or credit card), schema/version, currency;
- transaction rows with date, posted date, description, amount/direction, optional merchant/category, and source-row identifier;
- optional user category overrides and reconciliation hints.

Output:

- normalized transactions with original-row references;
- categories with rule/model version, confidence, and override state;
- income/spending summaries by month/category;
- recurring-expense candidates and evidence;
- reconciled transfers and credit-card payments with matched identifiers;
- monthly surplus and trend series;
- coverage, unresolved duplicates/transfers, and warnings;
- CashFlowSummary safe for authorized Goal Planning consumption.

Normalization, categorization rules, recurrence detection, and reconciliation are deterministic or explicitly versioned analytical implementations. Transfer/card-payment pairs are excluded from spending totals exactly once. Raw transactions never enter general graph state; the graph receives a reference or minimized summary.

M10 implements the JSON/CSV path without requiring a financial-data provider. A future provider adapter may emit the same canonical rows, but live bank connections, automatic transactions, PDF statements, and a seventh LLM agent remain excluded. Adding any of them requires a new decision and security review.

## 14. Logical repository layout and deployment posture

~~~text
backend/
  api/                 FastAPI routes, access checks, REST/SSE adapters
  workflow/            LangGraph state, routing, graph, synthesis, instrumentation
  agents/              six agent modules
  portfolio/           import, validation, enrichment models, deterministic analysis
  planning/            deterministic goal projection; future cash-flow interface
  knowledge/           retrieval interface, Qdrant adapter, readiness
  providers/           market/news/LLM ports and adapters, cache policy
  response_cache/      eligibility, fingerprints, and optional Redis/in-memory adapters
  persistence/         checkpoints, portfolios, run events
  safety/              validation, redaction, policy, errors
  evaluation/          fixtures, runners, reports
frontend/
  features/            chat, portfolio, market, goals, inspector
  shared/              generated contracts, accessible UI, query client
ingestion/
  registry/            governed source manifest
  pipeline/            fetch, extraction, validation, chunking, representations
  evaluation/          retrieval test set, activation and rollback records
knowledge/
  manifests/           versioned non-secret ingestion metadata
  fixtures/            permitted small test content
docs/
infrastructure/
  terraform/           capability-owned GCP modules and environment composition
.github/workflows/      CI, security qualification, plan, deploy, and rollback workflows
~~~

The layout is conceptual and can be refined without changing the interfaces. Durable implementation,
infrastructure, contracts, tests, and evidence are capability-owned under ADR-029; milestone names
appear only in plans and historical delivery records. The current development topology uses separate
Vite, FastAPI, Qdrant, Redis, and ingestion commands/processes and remains the qualified local
private-demo release.

ADR-030 and M11 selected and qualified the former GCP/IAP/base-path direction. That material is
historical truth, not a claim that the former edge still serves or that its resources remain
present. ADR-031 supersedes it only as the active external deployment direction. Protected
Terraform state, immutable Artifact Registry, environment-specific WIF, protected GitHub
environments, and the budget were recorded as provisioned by M11 evidence. Whether any of them
remain is an M14 read-only audit question. The earlier private staging
managed-state foundation was drift-free before teardown. Its digest-pinned non-HTTP Cloud Run jobs
successfully executed migration, synthetic preparation, and retention/cleanup before the partial
teardown removed them. Recovered-target verification and complete backup/PITR qualification remain
pending as deferred post-MVP hardening, not as a private-demo cutover gate.
The separate-state frontend/backend workload and migration-first lifecycle were applied and
verified before a reviewed teardown, then recreated for shared-knowledge qualification. Read-only
reconciliation on 2026-11-12 found the `db-g1-small` Cloud SQL instance `RUNNABLE`, both services
`Ready`, internal/load-balancer ingress, disabled default Cloud Run URLs, and no anonymous IAM. The
repository-defined load balancer/IAP edge and its reviewed cutover procedure were live-qualified:
the owner-only IAP policy, OAuth client, managed certificate, DNS record, exact base-path routing,
and direct-origin denial have revision-scoped evidence. The assembled owner browser/API/SSE product
journey passed for merged revision `e66751dc36ed1cd342b0480248ce772c64896834`, including the
critical deployed experiences, final identity/boundary readback, accessibility checks, and cleanup.
That evidence first qualified the owner-only `credential_free` private-demo MVP. The separate
owner-approved live-provider contract used reversible Terraform and Secret Manager operator paths.
Its merged-main run for revision `9f9c9c88b15139ebb19ed93dd76f8510ea5f9b20` subsequently qualified
OpenAI measured usage, Massive provenance, Tavily attribution, readiness, owner-only IAP, and
direct-origin denial without retaining provider payloads or prompts.
The selected M11 region was `us-west1`; its billable staging runtime was active and disposable at
the recorded qualification. The owner now reports that the cloud resources and DNS are destroyed,
subject to M14 read-only verification. The M11 topology used separate application, checkpoint, and
provider-cache persistence boundaries, kept deployed response caching disabled, and used a Qdrant
Managed Cloud Free cluster in `us-central1` for shared knowledge only. Its approved values remain
versioned in `contracts/deployment/managed-state.v1.json` as historical reproducibility input, not
current resource inventory.

M11 evidence qualified the adapter, workload destroy/recreate lifecycle, shared-knowledge release,
and focused runtime-key rotation. The private edge used separate frontend and backend IAP-enabled
backend services, an external managed HTTPS load balancer, a Google-managed certificate, exact
base-path routes, an API-only rewrite from `/finance_assistant/api` to FastAPI's `/api` origin
contract, an HTTP-to-HTTPS redirect, and an owner-only IAP binding. Only the IAP service agent could
invoke the Cloud Run services. The backend service's generated numeric ID was the signed-JWT
audience; the pre-edge sentinel remained fail-closed until that value was propagated. The OAuth
client secret entered Secret Manager through Terraform's ephemeral/write-only path and was never a
repository, workflow, state, plan, or ordinary variable payload. The owner-only
`credential_free` and separate live-provider qualification results remain valid only for their
recorded revisions and former deployment; they do not claim a current runtime. Anonymous public
access remained outside the accepted decision.

The M11 demo runtime was intentionally on demand. Its reviewed Terraform can create the empty
Cloud SQL store and application/edge resources, run migration and readiness checks, and destroy the
runtime after an explicit data-loss acknowledgement. Protected Terraform state, immutable images,
short-lived delivery identity, non-secret reproducibility configuration, and private networking may
persist so the environment can be recreated. This lifecycle is distinct from backup/restore:
teardown discards demo application data rather than promising its recovery.

The up entry point targets `db-g1-small` with backups, PITR, final backup, retained backups, and
deletion guards disabled. The down entry point first reviews a non-destructive transition that
removes any historical live guards without changing the observed database tier, then reviews a
staging-only destroy plan and requires the exact `DESTROY EMPTY-DEMO-RUNTIME` phrase. The first down
run removed the `aifa` database before its IAM users after the corrected dependency was merged, and
the billable runtime was absent after that run. Google can retain deleted Cloud SQL producer
networking for up to four days, so the Service Networking connection may not be removable
immediately. The down entry
point now recognizes success only when Terraform state contains exactly the VPC, allocated internal
range, and Service Networking connection and an independent Cloud SQL inventory is empty; any other
residue fails closed. That acceptance path executed against the live staging teardown; its
invalid empty-inventory filter and confusing expected-residue messaging are corrected. Schema/grant
initialization and the browser-facing workload were also exercised before teardown and again during
the final recorded recreation.

Repository-side delivery controls are versioned in
`contracts/deployment/delivery-policy.v1.json`. Pull requests and main-branch changes are configured
to run locked backend/frontend checks plus security scanning; main-branch image publication is
configured to use Git-revision tags and build-provenance attestations. The deployable backend and
frontend images use digest-pinned base
images and non-root runtime identities. GCP authentication is limited to a manual,
protected-environment, read-only Workload Identity Federation smoke. M11 Slice 5 provisioned the
environment-specific trust, service accounts, environment variables, and reviewer gates. The trust
uses GitHub's immutable `OWNER@OWNER-ID/REPO@REPO-ID` subject form in addition to independent
repository-ID, owner-ID, branch, and environment checks. The initial staging smoke failed closed on
the legacy subject condition; the zero-destroy remediation is drift-free. After required review,
both the staging retry and production smoke passed short-lived exchange and read-only project access.
No automated cloud deployment is enabled by this contract, and repository files contain neither a
service-account key nor another credential payload.

The M11 managed-state operator jobs connected from Cloud Run through Direct VPC egress to Cloud
SQL's private address. A digest-pinned Cloud SQL Auth Proxy sidecar performed automatic IAM database
authentication; the application container used a loopback, passwordless DSN and did not require a
database secret. All containers in each job resolved from the approved `us-west1` Artifact Registry;
source manifests from GHCR/GCR are mirrored without changing their reviewed digests because Cloud
Run rejects mixed registry hosts in one multi-container job. Runtime, migration, and retention retain separate service-account/database-user
identities. Temporary owner IAM database elevation may be used only to install the reviewed base
schema/database grants and must be deleted immediately. Default object privileges are installed by
the migration identity itself before it creates application and checkpoint objects, so the design
does not assume unrestricted PostgreSQL superuser semantics. Cloud SQL Data API access is enabled
only while the reviewed grant script runs and is disabled on success or interruption; it is not a
durable path around the private workload boundary.

M12 retains this database privilege boundary as an explicit transaction rather than hiding it in
Terraform or the migration job. After foundation output and knowledge qualification,
`app-platform-database-privileges` derives the exact database and three service-account roles,
binds the application-rendered SQL by digest, obtains separate scope and SQL approvals, temporarily
reuses or enables the Data API, reuses or creates the intent-bound operator's exact
`cloudsqlsuperuser` IAM database identity, applies and read-verifies the grants, and removes both
temporary capabilities in a mandatory cleanup path. A partial operation reuses any surviving
capability on its next run instead of requiring a clean initial posture; an exact operator identity
that lacks the required role set is replaced within the approved operation. Fresh cleanup readback is
part of success evidence. `app-platform-migrate` consumes that evidence by digest and rejects a
concurrent exact execution. For a new durable database it retains the explicit mutation approval,
runs the idempotent migration job, and records a bounded failed attempt or successful schema-v6
result. For an existing database it may discover prior successful evidence only for the same
project, region, Cloud SQL instance/database, schema version, and fixed job. After separate
approval it executes the current backend image's strict read-only schema verifier; only exact
application-schema-v6 and checkpoint-schema readiness may reach a second approval to reuse. The
transaction then writes `migration/readback.v2.json` with the stable Finance schema-contract
digest, current image/privilege/job/execution binding, `migrated|reused` result mode, and for reuse
the source deployment/readback digest. A failed verifier stops without silently executing
migration. Historical v1 records remain readable evidence but are never copied as the current
transaction result. Candidate qualification redescribes the execution and requires its image and
`migrate|verify` command to agree with the result mode. Failure never becomes schema success
evidence, and no database value, DSN, SQL, provider log, identity, or secret enters the record.

The qualification command writes only namespaced synthetic state for two Principals, proves
cross-Principal denial and restart durability, leaves an expired retention probe, and can verify
that marker independently on a recovered target. The source retention job and final verification
then prove expiry and remove all synthetic qualification records. The deferred recovery policy requires both
an on-demand-backup restore and a point-in-time clone, exact-target cleanup, measured RPO/RTO, a
drift-free final Terraform plan, and a secret-free result artifact. These are executable contracts,
not MVP gates or operational claims. If post-MVP recovery qualification resumes, the RTO measurement is conservative:
it spans the start of backup restore through sequential validation of both temporary targets.

The M11 Qdrant runtime key and offline release key used separate standard Secret Manager resources
with one `us-west1` replica. Cloud Run could access only a positive numeric runtime-secret version;
`latest` was rejected, and the release key was never injected into an application workload.
Terraform owned only metadata and least-privilege runtime accessor IAM, never a payload or version.
The secrets were part of the disposable runtime and required direct re-entry after clean recreation.
The versioned knowledge-release
contract transfers the current and rollback Finance/Tax collections by temporary snapshots,
revalidates manifests, point counts, indexes, models, and fixed qrels, proves alias rollback and
restoration, requires runtime writes to fail, and requires release-key revocation. Revision
`a737f8e9e935f8afc05e16fc7148e3a185b32086` passed that live release: four snapshots and both fixed
qrel suites qualified, runtime mutation returned HTTP 403, current aliases were restored after
rollback, and the revoked release key plus Secret Manager version were removed. The Cloud SQL jobs
used passwordless IAM authentication and no DSN secrets. Neither secret pattern
authorizes a live provider or broadens provider rights.

Web-process startup verifies the application and checkpoint schemas without applying DDL. It also
reconciles a persisted `running` Run only when its last update is older than the configured API Run
deadline: that Run becomes an immutable `failed` terminal resource with safe
`RUN_INTERRUPTED` evidence. A fresh `running` Run remains untouched so rollout overlap does not
silently fail work owned by another instance. Scheduled retention evaluates application and
provider expiry against one observed timestamp, removes expired Session cascades and checkpoint
threads, and is safe to rerun. These adapter guarantees do not constitute Cloud SQL backup/PITR or
regional-disaster-recovery evidence.

## 15. App Platform adoption topology

M12 adopts App Platform staging for one `finance-assistant` Registered Application at
`/finance_assistant`. This section is an accepted design and not an implementation or operational
claim. No project, workload, registration, DNS record, or platform generation is created by this
documentation change.

### 15.1 Ownership and attachment routing

Finance provisions a new Finance-owned project and retains Terraform state, images, service
accounts, scaling, probes, secrets, Cloud SQL, Qdrant, provider configuration, data lifecycle,
deployment, rollback, and destruction. App Platform owns the Shared VPC host and project
connection, shared OAuth and Platform Sessions, Platform Member admission, shared edge and
DNS/TLS, assertion signing and JWKS, target validation, routing metadata, Registration
Generations, and Platform State. Neither side imports or mutates the other's state.

ADR-035 selects a Finance-owned manual Private Service Connect endpoint for Cloud SQL. Finance
creates its internal address, forwarding rule, private DNS zone, and `A` record in the application
project, using only the exact network and regional subnet from the validated Platform Integration
Bundle. Cloud SQL has no public IPv4 and requires `ENCRYPTED_ONLY` connections. Clients use direct
VPC egress and the Cloud SQL Auth Proxy PSC path; the proxy-to-database leg is encrypted and
certificate-verified, while `sslmode=disable` is confined to application-to-proxy loopback. Finance
creates no VPC, subnet, peering, private-services-access connection, service connection policy, or
public DNS record. The eventual apply requires App Platform's live Shared VPC service-project and
least-privilege subnet/DNS-binding grants; the credential-free plan does not claim those external
prerequisites are already operational.

One complete desired attachment set contains:

| Attachment | Target | Mount | Forwarding behavior |
|---|---|---|---|
| Root `web` | Finance-owned `finance-frontend` Cloud Run service | `/` | Preserve the path below the application route |
| Additional `api` | Finance-owned `finance-backend` Cloud Run service | `/api` | Strip the application prefix before forwarding to the existing `/api` origin contract |

The Shared Edge selects the longest matching mount. App Platform validates both target postures and
activates or restores them as one immutable generation. If either target is absent, stale,
incorrectly owned, publicly invokable, on the wrong network/audience/stage, or otherwise invalid,
neither activates. The frontend must therefore be a verifying runtime, not static Nginx alone.
Each target carries the platform-readable `application_id=finance-assistant` and
`state_owner=application` labels, permits internal ingress only with the Invoker IAM check enabled,
retains its provider-derived HTTPS `run.app` URI for Shared Edge resolution,
exposes the exact assertion audience through both the service-level
`comfforts.com/identity-audience` annotation and `APP_PLATFORM_ASSERTION_AUDIENCE` environment
variable, and grants the exact edge caller both `roles/run.viewer` and `roles/run.invoker`.
The retained target URI does not permit ordinary direct access; internal ingress and exact Invoker
IAM remain the access boundary. Finance readback rejects a disabled, absent, or malformed URI.
Revision-template annotations do not satisfy platform target readback. Finance's
`AIFA_APP_PLATFORM_*` runtime values remain present independently for application verification.

### 15.2 Identity and authorization flow

The staging application is `restricted` and requires Identity Delivery. Catalogue visibility
follows [ADR-031](adr/0031-app-platform-shared-edge-adoption.md). App Platform
authenticates a Platform Member, owns the Platform Session, strips visitor-controlled identity
input, and sends a short-lived ES256 Verified Identity Context in
`X-Comfforts-Verified-Identity`. Both `web` and `api` independently verify the exact issuer,
application audience, contract version, subject, signature, key identifier, issued/expiry times,
and clock bounds. JWKS is cached for at most 15 minutes; an unknown key causes one refresh and any
unavailable or stale verification material fails closed.

Finance derives the Application Principal from the verified platform issuer and subject. Platform
Membership is coarse admission only; Finance remains authoritative for Principal status,
owner/viewer roles, provider rights, ownership, and resource authorization. The current product has
no Feature Entitlement or feature-hiding behavior: through M12–M14, including M13.1, the only
admitted owner receives
the complete implemented live feature set. A future Finance permission may gate only
market-data-backed features; model and news provider use is outside that future boundary.
Email is optional display metadata, never identity or authority. Finance first emits the complete
Application Handoff Request from bundle-bound target readback and App Platform activates the
candidate route. Finance then runs the standalone one-time application operation
`make bootstrap-owner`. It validates the configured Finance project, active gcloud identity, live
backend posture, schema v6, existing singleton bootstrap row, and empty Principal store. After
explicit approvals it temporarily enables the Cloud SQL Data API and creates that operator as an
IAM database user with only the roles needed to inspect and atomically arm the application-owned
bootstrap tables. It generates a short-lived challenge in memory, stores only its digest and
expiry in PostgreSQL, and opens the App Platform logout/login journey. It creates no Cloud Run job,
Secret Manager payload, durable bootstrap service account, deployment amendment, or Platform
operation.
The intended owner completes login through the Finance bootstrap route. Finance independently
verifies the resulting assertion, requires bootstrap protocol version 2, an empty Principal table,
and an unused durable marker. The authenticated GET atomically creates the owner and consumes the
challenge and marker; it requires no second browser confirmation or application-cookie round trip.
The operator polls every three seconds, reports bounded progress, and reads back the owner Principal
plus method, time, and identity-contract version. The operator writes a
mode-0600 standalone approval/result pair, then removes the temporary database user and disables
the Data API on every exit path. It stores no challenge, assertion, issuer, subject, email, session
material, database configuration, or durable copy of current Platform Membership. The durable
singleton is the idempotency authority: a valid already-consumed owner returns `unchanged` without
another browser ceremony, while invalid state or another live challenge fails closed. Ordinary
runtime requests never bootstrap a Principal; later subjects are denied until a Finance Principal
is explicitly provisioned. Platform logout ends the Platform Session; Finance Session archive and
deletion remain separate application operations.
An interrupted attempt reuses an existing Data API posture or the exact active operator IAM
database user, creates only a missing prerequisite, re-verifies the complete capability, and
guarantees the same final cleanup. Verified cleanup always appends a digest-bound record to the
current attempt and also records recovery against a matching incomplete prior attempt when one
exists; that prior record is provenance rather than permission to reuse temporary capability.

### 15.3 Handoff and lifecycle

Finance consumes one application-scoped Platform Integration Bundle v3. After exact
Terraform/provider readback validates both targets, Finance emits Application Handoff Request v1
containing the complete `web` and `api` set. It contains no owner-bootstrap state. Finance does not
compile or edit the platform-owned Application Attachment Bundle v3 or Registration Intent v3. App
Platform compiles those documents,
requires equal unique attachment identifiers, canonicalizes the set, and projects it atomically
into one Version 2 Registration Generation. Candidate route activation then enables the
browser-authenticated owner-bootstrap ceremony, whose exact Finance readback gates Candidate
Qualification rather than request construction.

The application/infrastructure seam is document-based. Application-owned bundle validation,
infrastructure-input projection, exact target-readback consumption, and handoff construction live
under `backend/src/ai_finance_assistant/platform_integration/`. GCP project operation, Terraform
qualification, project/target readback, and detachment execution live in the independently
installable `infrastructure/python/` package. The application package emits a closed, digest-bound,
non-secret Finance infrastructure-input document; infrastructure emits a closed
attachment-readback document only after the complete target set validates.
Neither package imports the other, and infrastructure never reimplements Platform bundle or
handoff validation.

The repeatable Candidate operation is one private immutable Finance transaction, not a set of
ambient deployment variables. The application validates the Platform bundle and compiles the
complete handoff. The infrastructure package persists only that narrow projection, derives all
four Terraform layers, verifies and mirrors exact image digests, binds fresh-knowledge and
schema-migration evidence, reads both targets, and returns one complete attachment readback. The
operator wizard sequences those interfaces and retains owner-private inputs, plans, records,
readbacks, handoff documents, and qualification evidence under the target environment and
qualification kind. It never persists Qdrant or provider credential payloads.
Deployment-intent presentation output is not a machine contract: the end-to-end wizard supplies a
private caller-owned result path, and the deployment CLI writes the bounded intent result there at
mode 0600 after durable creation. The wizard parses only that document, so interactive prompts and
Make output cannot alter transaction selection. Standalone intent creation continues to print the
same bounded result for the human operator without requiring a result path.

Knowledge release has one resumable staged/end-to-end operator interface:
`make finance-knowledge-release DEPLOYMENT_ID=<id>`. It derives Candidate, Release, or dirty-test
posture, deployment stage, source revision, project, runtime profile, and completed foundation from
the immutable transaction. It accepts either valid profile selected by the intent, including
`live/openai_live`, without activating or accessing application-provider credentials; the
knowledge release contract retains its credential-free provider-execution boundary. Application
revision is release provenance, not knowledge identity. A
stable knowledge-artifact digest covers the ordered collection contract, current and rollback
manifests, qrels, baseline evaluation result, and qualification policy while excluding the
evaluation rerun timestamp. Before building, the wizard searches only the same Finance project for
a directly published release with that digest and complete rollback, runtime-write-denial,
release-key-revocation, and Secret Manager destruction evidence. It never chains reuse records.

When the operator approves reuse, Finance requires the exact recorded runtime Secret Manager
version to remain enabled and the prior release-key version to remain destroyed. Runtime-key-only
readback then verifies the target Qdrant version, both current and rollback collection manifests,
point counts and compatibility, and every active alias. The current transaction records the live
readback and the source contract/evidence digests; it does not rebuild collections, access a
release-key payload, or claim that the prior transfer and rollback operations ran again. A missing,
declined, stale, drifted, partially cleaned, or differently digested release falls back to the full
publication flow.

For full publication, the operator creates the read-only runtime key and short-lived manage/write
release key in Qdrant, then pastes each payload directly into its separate GCP Secret Manager
resource; the wizard displays and requires approval for the static names
`finance-staging-qdrant-runtime-api-key` and `finance-staging-qdrant-release-api-key` rather than
asking the operator to provide names. Finance never asks for either payload in the terminal. The
transaction binds only exact positive numeric versions and non-secret identifiers, runs the local
Finance/Tax build and validation interfaces, transfers and evaluates collections, proves alias
rollback/restoration and runtime write denial, and immediately requires Qdrant release-key
revocation plus Secret Manager version destruction. Final application qualification verifies that
cleanup evidence; it does not defer or perform the cleanup. Database migration remains a separate,
subsequently approved operator action. The Candidate wizard delegates to this same interface.

Handoff construction has one operator interface for staged and end-to-end operation:
`make app-platform-handoff-create DEPLOYMENT_ID=<id>`. It resolves the transaction kind and exact
intent, bundle, recorded bundle digest, and complete attachment readback; compiles the expected
request in an owner-private temporary directory; and displays the Finance revision, attachment
revision, catalogue visibility, Platform posture, generation, and input/output digests. The optional
`CATALOGUE_VISIBILITY` parameter selects the visibility for first creation, which requires explicit
`y/N` approval and uses no-overwrite publication. A rerun with no selection uses the existing
request's visibility. An exact rerun returns `unchanged` without rewriting or prompting, while a
conflicting durable request fails closed. Registration and qualification verify that the Platform
Registration Intent matches the Finance handoff's catalogue metadata.
`make app-platform-candidate` accepts the same optional `CATALOGUE_VISIBILITY` selection. The wizard
validates it before preflight and passes it to the same handoff approval after target readback.
The handoff remains a local operation, with registration handled separately by App Platform.

Finance qualification kind and App Platform source posture are independent facts. A Candidate
Deployment Intent may consume a staging bundle whose `platform_source_authority` is `candidate`
and whose `qualification_status` is `unqualified`, because the joint deployment is the work being
qualified. It may also consume stronger Platform posture, but records the exact values without
promotion. A Release Deployment Intent requires `accepted` plus `qualified`. Bundle import derives
this rule from the immutable Deployment Intent, retains both Platform values in the Finance
infrastructure projection and Platform-integration record, and rechecks Release admission at the
infrastructure persistence seam. The Finance handoff-preparation wizard accepts the qualification
kind when it performs source/project preflight and creates the immutable Deployment Intent. Bundle
import then derives its admissible Platform posture from that intent; an operator parameter cannot
create or promote Release authority.

The read-only Finance staging status task derives its Cloud Run service pair from the configured
Finance project and local deployment intents, publications, and attachment readbacks. It matches
both ordinary-traffic revisions and their resolved images to one Finance deployment. It shows that
deployment's recorded qualification and the generation covered by its evidence. Current shared-edge
routing and Platform registration generation require separate App Platform evidence. The
[operator instructions](../infrastructure/python/README.md) describe the task and its refusal cases.

Registration and Application Release qualification are not rollback evidence. Candidate
qualification requires exact complete-generation activation and failure isolation, but neither
Candidate qualification nor M12/M13 Release qualification mutates the active generation to prove
rollback. M12-W6 may qualify the distinct accepted-main live staging Release without an App
Platform rollback/restoration result. M13 may separately qualify production activation without
claiming that lifecycle result.

After M13, M13.1 uses App Platform's canonical `platform-qualify` operator command as a separate
whole-generation rollback/restoration gate. That command binds the exact accepted Platform source
and active Registration Generation digest, activates the reviewed live-enabled predecessor only
after exact confirmation, exercises it, requires a second exact confirmation to restore the
selected generation, and verifies restoration through provider readback. Its accepted result must
validate as `qualification-evidence.v1`, name `source_authority=accepted`, bind the exact
`source_revision` and `registration_generation_digest`, record a provider-verified passing
`lifecycle-rollback` check, and return `verdict=qualified`. Finance accepts schema digest
`sha256:d011f1442b426d3728aa8c2e674667252fe8b3aa635af9b21f53805aa8fb24dd`
for that M13.1 boundary. Passing it does not retroactively qualify the staging or production
Application Release.

Finance does not import or call App Platform internal modules to bypass the public ownership
boundary, and it does not accept an arbitrary operator-supplied file as rollback evidence. The
evidence remains in App Platform's private operator root under the accepted staging qualification
family and is referenced by canonical digest. Finance retains the exact prerequisite Platform
Integration Bundle and its independently returned digest as transaction input. Platform handoff,
registration, active-generation, and platform-qualification results remain authoritative in the
App Platform repository; Finance reads them in place through the documented operator surfaces
when the M13.1 lifecycle gate is required. The bundle digest must match the received bytes before
Finance projects or imports the document.

Project setup and application deployment both load only the operator-selected project identity,
billing account, and bounded monthly budget from strict `.env/.gcp.env` data (with explicit process
overrides). `.env/.finance.env` is a separate strict non-secret profile. It may contain
`AIFA_PROVIDER_MODE`, `AIFA_MODEL_PROVIDER`, `AIFA_MODEL_MODE`, `AIFA_MODEL`, optional exact
`AIFA_PREDECESSOR_DEPLOYMENT_ID`, optional positive numeric existing provider-secret version
selectors, and the allow-listed diagnostic/observability runtime overrides; it cannot select a
project, target environment, qualification kind, stage,
source or attachment revision, image, secret identifier or payload, data service, document path, or
digest. Make exposes no provider or model parameter. Deployment execution first reads the optional
mode pair from `.env/.finance.env`, then interactively resolves any missing mode selector. If
provider mode remains absent, the prompt asks whether to configure live mode; only a negative or
empty-negative answer resolves the deployment to `credential_free`. A live answer displays the
only currently supported live model mode, `openai_live`, and an empty response accepts that shown
default; a non-empty unsupported value fails closed. Optional
model-provider, model-mode, and model values from the file override the corresponding selection
baseline in the version-controlled live-provider configuration before validation and operator
review.
The operator sees the complete resolved profile and effects before immutable intent creation.
Application-local safe defaults remain distinct from this deployment decision. Neither environment
file is executed as shell code or committed, and local developer credentials in `backend/.env`
never enter cloud deployment tooling.

ADR-036 separates four identities: Environment Foundation, durable Live Provider Capability,
source-bound Application Release, and resolved Deployment Environment Profile. The one-time
credential-free release carries no live secret attachment. M12-W5 may select a clean successor
release after validating an immutable successful credential-free predecessor activation whose
recorded source exists and whose registration and validation passed. Predecessor qualification and
source equality are not required. Live capability holds reviewed accounts, positive secret
versions, IAM, rights, budgets, and readiness inputs without becoming source qualification. An
explicit later credential-free profile may detach live bindings and runtime IAM but never
implicitly destroys that capability; destruction is a separately approved operation.

Profile support does not create qualification inheritance. A successful credential-free Candidate
or Release registration may create the `application-activation.v1.json` selected by a later live
transaction, but only that activation record—not its qualification result—is a live predecessor
input. M12-W6 therefore reuses the valid r35 credential-free activation and deploys the accepted
Finance source directly with the `live` profile. It does not insert another credential-free Release
qualification before the independent live Release gate.

M12-W5 extends the existing credential-free execution rather than adding a parallel deployment
workflow or an intermediate top-level stage. Its changes have these exact positions:

| Execution position | M12-W5 change and produced dependency |
|---|---|
| **Stage 1 — profile resolution, then preflight** | Deployment execution first resolves one profile from optional `AIFA_PROVIDER_MODE`/`AIFA_MODEL_MODE` values in `.env/.finance.env` and then interactive prompts for missing mode selectors; Make supplies neither mode. An empty answer to `Select live model mode (openai_live)` accepts that displayed default, while a non-empty unsupported value fails. For `live`, it reads the version-controlled `contracts/deployment/live-provider-configuration.v1.json` baseline and overlays optional `AIFA_MODEL_PROVIDER`, `AIFA_MODEL_MODE`, and `AIFA_MODEL` values before validation and review. The contract owns neither target environment nor secret replication placement. A valid `AIFA_PREDECESSOR_DEPLOYMENT_ID` selects the exact deterministic Candidate or Release Application Activation Record; an absent, malformed, record-missing, or wrong-project value causes one deployment-ID prompt. The prompted transaction uses an existing record unchanged or, when absent, locally normalizes the same closed record schema from a successful credential-free Candidate qualification and its exact bound Finance artifacts; this fallback reads no App Platform repository or cloud state. Preflight accepts neither a record path nor an implicit newest activation. It validates the active provider-policy digest and displays the complete resolved configuration and terminal-safe effects for current operator rights/terms confirmation. The extracted contract inherits neither historical qualification nor historical cloud state. Preflight validates the complete model, selected market, and news configuration; display/retention and outbound-data policy; request budgets and cost limits; existence of the predecessor's recorded source; and successful predecessor registration and target validation. It inspects Secret Manager metadata without reading payloads: no enabled version is a valid `not_materialized` first-install result, one enabled numeric version is derived, and multiple enabled versions require explicit selection. Attachment resolution remains forbidden until capability activation proves exact enabled versions. Before asking whether to preserve history, the command renders a terminal-safe projection of the bounded private record it would write. The projection proves whether protected provider-account and secret metadata are configured while redacting provider account references, Secret Manager IDs, and exact numeric selectors; the owner-private record retains the complete values. An explicit preflight run then asks whether to preserve it as a new owner-private record under `.operator-records/staging/preflight/`; the complete Candidate wizard inherits that approval and does not repeat the prompt. Stage 1 creates no temporary transport copy and exposes no result-file Make parameter. A dirty preflight record remains operational history rather than qualification. |
| **Stage 2 — Platform bundle** | No change. Finance connects using only the App Platform gcloud configuration and obtains the same independently digest-bound Platform Integration Bundle. |
| **Stage 3.1 — Candidate intent** | Discover the newest canonical durable Stage 1 record for the requested qualification kind by its validated embedded `resolved_at`, never modification time. Refuse missing, malformed, ambiguous, stale-source, dirty-snapshot-mismatched, wrong-project, or wrong-kind input without falling back to an older result. Display its relative path, digest, resolved profile, provider selections, rights-review time, budgets/cost limits, predecessor proof, protected-metadata status, and terminal-safe expected effects, then require explicit approval to use that exact result. Provider account references, Secret Manager IDs, and exact numeric selectors remain redacted from terminal output. Apply no profile default and perform no profile-resolution prompt. Freeze a canonical copy at `inputs/preflight-result.json`, bind its digest in the Deployment Intent and runtime profile, and persist its configuration-contract digest, complete private provider requirements, eligible predecessor-activation digest, exact provider secret identifiers, verified existing numeric versions or explicit `not_materialized` states, and complete foundation/IAM/runtime effects in the immutable transaction. Independent intent execution and the complete wizard use the same discovery path. Intent records requirements; it is not proof that the cloud capability is active. |
| **Stage 3.4 foundation apply** | Extend the existing foundation state with durable model, market, and news Secret Manager metadata. Foundation creates no provider payload or version and grants no profile-specific runtime access. Its stable outputs supply the secret identifiers required by later verification. Existing project, delivery, state, database, knowledge, identity, and connectivity assets remain reused and reconciled through their current layers. |
| **Existing Stage 3.4.7 migration evidence (Phase 7)** | Keep `app-platform-migrate` in its existing sequence. Bind the version-controlled Finance schema contract and create v2 transaction evidence. When a compatible prior readback identifies the same durable Cloud SQL database, require approval for the current image's read-only schema/checkpoint verifier, display its successful execution, and require a second approval before recording `result_mode=reused` with source provenance. Missing or declined reuse retains the explicit idempotent migration prompt; failed verification stops without automatic migration. Candidate qualification freshly validates the recorded execution image and command against `reused|migrated`. |
| **After Stage 3.4.7 migration and before attachment resolution** | Run `app-platform-live-provider-capability-activate`. Credential-free intent skips without provider access. For each absent live-provider version, name the provider and require approval before opening its exact GCP Secret Manager versions page; after the owner creates an enabled version there, require separate approval before metadata recheck. A declined or failed browser opening stops without recheck, and protected URLs remain absent from terminal output. The operation then verifies the exact selected versions are enabled without reading them, separately reconfirms model/market/news rights and limits, binds current policy/configuration plus exact preflight, foundation, intent, and migration digests, displays a terminal-safe projection, and writes the complete private `records/live-provider-capability-activation.v1.json` only after approval. Provider account references, Secret Manager IDs, and exact numeric selectors remain redacted from terminal output. Replay redescribes all three versions and returns unchanged. It creates no runtime binding or IAM grant. No live attachment may be resolved without that immutable success record. |
| **Stage 3.4.8 resolution, attachment apply, and readback** | Generate a versioned live-aware attachment resolution that references the capability-activation digest, rather than modifying a predecessor resolution. Attachments project `AIFA_PROVIDER_MODE`, the selected live model/market/news settings, exact Secret Manager version references, and runtime `secretAccessor` grants into the backend only. Complete-set provider readback must prove both Cloud Run targets, the resolved profile, exact bindings, IAM, and absence of unexpected or partial live configuration. |
| **Stage 7 — qualification** | Select credential-free or live outcomes from the immutable runtime profile. Live Candidate qualification requires the successful capability record, the successor's own registration and target validation, complete live runtime readback, owner-only model/market/news journeys, rights/budget/readiness evidence, redaction, and cleanup. A dirty transaction may run the same checks diagnostically but persists no qualification result. |

Stages 3.2 through 3.4.7 otherwise retain their current sequence. Handoff compilation, App Platform
generation registration, and owner bootstrap retain their existing interfaces and ownership; they
consume the new source-bound readback and digests without becoming provider-capability owners.
Each listed change is an independently reviewable implementation phase with deterministic tests,
but phases are not independently deployable outcomes: every later runtime step consumes the
immutable output of the earlier one, and only the complete chain can satisfy the M12-W5 exit gate.
Phase 7 was approved after the original six phases and changes the existing migration producer and
qualification consumer without moving that runtime seam.

Before App Platform connects the Finance project, the Finance-owned project lifecycle requires
Resource Manager, Compute, IAM, Cloud Run, and Service Usage APIs; the exact project-number-derived
Google-managed Cloud Run service identity; and that identity's normal additive
`roles/run.serviceAgent` binding in the Finance project. `enable-platform-connect` performs one
read-only inspection approval, displays only missing prerequisite labels, and obtains a separate
repair approval before enabling missing APIs, materializing the missing identity, or ensuring the
role. Because Google-managed service agents do not reside in the customer project and cannot be
[accessed directly](https://cloud.google.com/iam/docs/service-account-types#service_agents)
through the IAM service-account API, readback uses the exact unconditional project-policy binding
that Google documents for
[Cloud Run Shared VPC readiness](https://cloud.google.com/run/docs/configuring/shared-vpc-direct-vpc).
Approved repair uses Service Usage's idempotent
[identity materialization command](https://cloud.google.com/sdk/gcloud/reference/beta/services/identity/create)
and validates its returned email before ensuring that binding. App Platform does not repair this
posture: it owns the later Shared VPC association and host-network/subnet grants. Every live
Finance transaction entry point consumes the same strict project-prerequisite validator;
credential-free compatibility and plan-policy targets remain provider-independent.

One approved operation creates an immutable **Deployment Intent** and runtime profile under ignored
`.operator-records/staging/{candidate|release|dirty}/<deployment-id>/`. Before any provider read, the
operator approves inspection of the active `gcloud` identity and exact project. Git/project
readback derives the exact source snapshot and publication posture; intent execution then discovers
and validates the newest durable preflight record, displays its relevant values, and requires
approval to bind it. It derives the monotonic attachment revision and workload label, and the
operator separately approves the displayed intent. A changed input creates a new transaction; no
record is promoted or edited. Production intent remains M13 authority and cannot be created by the
M12 entry point.

`qualification_kind=dirty` is a staging-only testing posture, not qualification authority. It
accepts `main` or any other branch with either a clean or modified worktree and binds an exact
digest of that local source snapshot while excluding generated knowledge evidence. It records
whether `HEAD` currently equals its upstream but does not make publication a dirty-intent or
preflight eligibility rule. Every later local operator step rechecks the immutable branch,
revision, clean posture, and snapshot digest. Dirty transactions may exercise the same
plan/apply/readback/handoff machinery, but cannot satisfy Candidate or Release gates, cannot count
as the Candidate predecessor of a Release intent, and cannot be promoted. The GitHub image builder
can run only when exact `HEAD` is available on the selected branch's upstream; uncommitted
backend/frontend runtime changes are outside those images and require a normal pushed Candidate to
be qualification evidence.

Subsequent private transaction directories segregate bounded records from Terraform assets and
from imported/generated inputs. Platform bundles, Finance integration inputs, migration and target
readbacks, handoff/compiled registration documents, saved `plan.tfplan`, rendered `plan.json`, and
apply/readback records stay outside Git. A validated-plan record binds both private-plan digests,
the exact intent and input-record digests, tool versions, action counts, and policy result. Apply
must later consume that exact saved plan without replanning and append a separate result. Provider
readback—not the local record alone—establishes current cloud state; committed EVAL-21 evidence
retains only the least-data revision/digest/generation/result links required for qualification.
Destructive replacements remain refused except for one recovery case: the exact
`owner_bootstrap` Cloud Run job may be replaced only when Terraform marks that stable
project/location/name identity as tainted, provider readback reports zero executions, and the
replacement preserves the identity. The validated-plan record counts that replacement as one
delete and one create, and the operator must still approve the exact saved plan before apply.
The operator supplies the externally produced Platform bundle path and independent digest, but
never supplies a Finance integration-input path. Bundle import application-validates the source,
derives Candidate, Release, or nonqualifying dirty-test admission from the selected immutable
Deployment Intent,
generates the deterministic least-data projection in an owner-private temporary directory, imports
the canonical projection into the fixed transaction path, and removes the temporary artifact on
success or failure.

The live Finance transaction is layered `bootstrap` → `delivery` → `foundation` → `attachments`.
`bootstrap` first reads the exact bucket and `bootstrap/default.tfstate`. A first deployment records
the absent posture, creates the protected state bucket through transaction-local state, checkpoints
the applied plan/state identity, pushes it into that bucket's own prefix, and requires exact
readback. A successor transaction with valid managed state records remote reuse and plans directly
against it; a bucket without the exact managed state fails closed. `delivery` enables the reviewed
APIs and creates the immutable Artifact Registry plus keyless delivery identity before any image publication. The intent-bound source-image
operation derives the exact clean pushed branch and revision from Git, requires them to match the
Deployment Intent, and reuses, resumes, or explicitly dispatches the existing GitHub workflow. The
workflow applies the same High/Critical scan and provenance attestation as automatic `main`
publication while publishing revision-tagged source images to GHCR. Pull requests targeting either
protected `main` or `feat/app-platform-migration` must emit the read-only `build-scan` job, and the
shared active branch ruleset requires that exact check before merge. Finance separately verifies
the backend/frontend attestations against both the intent revision and source branch, promotes
those manifests and the pinned Cloud SQL proxy into the Finance registry without digest change,
and freezes the three readbacks in the transaction. A publication replay rereads source provenance
and every target tag, returns `unchanged` without copy or record rewrite only for exact agreement,
and refuses rather than repairs a missing or conflicting recorded target. Only then may
`foundation` create Finance state, identities, durable secret metadata, jobs, and private
connectivity. For a live profile, the post-migration capability-activation operation must succeed
before attachment resolution. Every layer
uses its own remote-state prefix, private derived variable file,
reviewed saved plan, exact-plan apply, and non-sensitive output binding. Plan policy permits only
creates, no-ops, and layer-specific allow-listed in-place updates; it rejects deletes,
replacements, unsafe updates, and resource-family drift. No Terraform `-target`, ambient image
variable, mutable tag, or replan-at-apply is an accepted shortcut.

All four layers expose one resumable operator interface:
`make app-platform-layer-deploy DEPLOYMENT_ID=<id> TERRAFORM_LAYER=<layer>`. It recomputes the exact
record-derived input, validates every existing input/plan/apply/output artifact and digest, skips
only stages that still match, and refuses partial or contradictory evidence. Planning and apply
remain separate internal operations with separate approval; apply consumes the displayed saved-plan
digest without replanning, and output readback follows only a successful apply. Delivery requires
validated bootstrap output. Foundation additionally requires the source-bound immutable image
publication and validated delivery output before creating input. After migration,
`app-platform-live-provider-capability-activate` validates the live intent, copied preflight,
foundation output, exact current policy/configuration, and migration readback; verifies enabled
positive provider-secret versions without reading payloads; reconfirms current rights; and writes
the immutable capability record. Credential-free execution skips that operation without provider
access. Attachments require completed foundation, migration and knowledge resolution, and the
complete two-target input contract; live attachment projection additionally consumes the
capability-record digest.
`deploy-prepare-finance`, which is also the Candidate wizard's sole Finance-preparation delegate,
calls this same interface once for each layer. It checks for an outstanding staging cleanup
reservation before bootstrap and uses the standalone task's shared retention execution after
verified publication, before foundation. See the
[BL-004 work-item](plans/work-items/BL-004-artifact-registry-image-retention-review.md#operator-execution-flow)
for approval, repository exclusion, and recovery. The individual input, plan, apply, and output
tasks—and the specialized attachment input tasks—use the same idempotent stage
implementation: create only when absent, return unchanged after exact validation, and fail closed
on partial or mismatched evidence. Normal failures retain a bounded redacted provider diagnostic;
development debug mode additionally reports redacted command/root/timing context without process
environments, Terraform stdout, credentials, or unbounded provider output.

Finance infrastructure execution has one global debug control: `FA_DEBUG`. Its persistent
non-secret selection belongs in ignored `.env/.operator.env`. The top-level Makefile gives an
explicit Make parameter or exported value precedence, then reads `.env/.operator.env`, then falls
back to `.env/.gcp.env` if the operator file has no `FA_DEBUG` key. It reads file values as data and
injects only that key into supported infrastructure operator recipes. Verification and application
test processes have their own inputs. Backend tests use tracked `backend/.test.env`, and
infrastructure tests use explicit fixtures. A command-local `--debug` flag can enable the same
behavior for a direct invocation. Operator modules share the `FA_DEBUG` environment variable.
The shared diagnostics interface emits static phase
messages and, only in debug mode, bounded exit codes, output sizes, response shapes, retry states,
allow-listed provider error codes, and exception types. It never emits raw provider streams,
document keys or values, commands containing SQL, identities, environment values, credentials, or
secret payloads. Terraform/layer deployment, database-privilege initialization, and database
migration are the initial consumers; other execution flows adopt the same interface whenever they
are next modified.

M12-W4 implements the record contracts, intent confirmation flow, record-derived attachment input,
canonical readback placement, build/foundation/knowledge/migration producers, and separately
confirmed exact-plan execution for one exact pushed Candidate revision. It then registers and
qualifies that revision in the credential-free profile at the live App Platform staging route.
M12-W5 may select a successor revision, validates its credential-free predecessor activation,
creates the separate durable Live Provider Capability, registers and validates the live-enabled
successor, and then qualifies it. A dirty execution may run that journey diagnostically but writes
no qualification result. M12-W6 runs one live-enabled Release gate for the distinct accepted
`main` revision. That gate requires its own owner-approved operator entry point and immutable
Release result while reusing the Candidate journey's readback, provider, product, privacy, and
cleanup behavior. `app-platform-release-qualify` accepts only the exact live Release and writes
`qualification/release-result.v1.json`; the Candidate operator and result contract continue to
accept only `candidate|dirty` and are never relabeled. The Release operator does not invoke App
Platform rollback/restoration or mutate the active generation.

The infrastructure package owns only greenfield M12 Finance Application State. Former M11 roots
remain historical regression inputs and are never imported, migrated, reconciled, queried as an
execution dependency, or cleaned by the active package. Former-project work remains gated by M14.

Target destruction fails before Terraform initialization or mutation unless Finance receives
current detachment evidence bound to the environment, application, generation, integration-bundle
digest, and both resource references. Missing, active, stale, partial, or mismatched evidence is a
hard refusal. Finance never reads Platform State as a substitute.

### 15.4 Qualification and environment progression

Compatibility Qualification is credential-free and non-mutating; it proves schemas, fixtures,
adapters, policies, identity verification, and lifecycle guards without registering Finance.
M12-W4 then qualifies fresh Finance/Tax knowledge, creates both targets from one exact committed, clean,
pushed non-`main` revision, and registers the complete set through App Platform staging. Its exit
requires owner access at `/finance_assistant`, real shared-edge identity, routing, network, IAM,
product, failure-isolation, detachment-refusal, cleanup, and truthful-evidence results while
provider/model mode remains `credential_free`; it does not exercise whole-generation rollback.
M12-W5 may select a clean successor Application Release. Before activation it requires an
immutable successful credential-free predecessor activation, proves the recorded predecessor source
exists, and proves predecessor registration and validation succeeded. It does not require
predecessor qualification or source equality. The live successor independently registers and
validates before its provider-specific product/readiness gate. A dirty execution may run the same
journey to diagnose issues but persists no qualification result and satisfies no Candidate or
production baseline. Successful live qualification leaves the durable capability installed and
`live` as the desired staging profile. A post-qualification Qualification-neutral Documentation
Change may record the observed result, but its descendant revision neither runs nor inherits the
result. After the Candidate source merges, M12-W6 binds the distinct accepted `main` revision,
reconciles it to staging, and runs one live Release gate. Candidate evidence does not qualify the
Accepted Source, and the Release gate does not claim App Platform rollback/restoration.

M13 follows the completed M12 Accepted Source staging adoption and separately gates greenfield
production activation. Non-`main` M13 revisions can produce only production Candidate evidence;
production Release Qualification binds an exact Finance `main` revision and its exact artifact,
capability, registration, and qualification-record digests. Before production activation, that
selected runtime lineage must have successful credential-free and live Candidate baselines.
Staging or Candidate evidence never by itself qualifies production or authorizes production DNS.
M13.1 begins only after M13 completes and separately qualifies App Platform whole-generation
rollback/restoration. M14 is independently dependency-ready after M12, refreshes any preliminary
former-project inventory when its execution begins, and permits deletion only from an exact
owner-approved manifest. M13 and M13.1 neither gate nor authorize M14. No M12/M13 Application
Release evidence or M13.1 lifecycle evidence authorizes cleanup.
