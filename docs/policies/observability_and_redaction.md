# Observability and redaction policy

Status: Implemented for the private-demonstration release

Authority: QR-001, QR-005–QR-007, QR-010, QR-012, QR-014; ADR-011, ADR-012, ADR-014,
ADR-019, ADR-028

This policy defines the bounded signals and attributes that application modules may retain or
export. It applies across browser telemetry, FastAPI, persistence, providers, retrieval, model
execution, response caching, and the Agent Execution Inspector.

## Records and failure behavior

The product keeps three distinct observability records:

1. privacy-filtered RunEvents are the authoritative execution record used by history, replay, and
   the Inspector;
2. OpenTelemetry carries operational traces and metrics, with structured logs correlated by
   request, execution, trace, and span identifiers where available;
3. LangSmith is an optional agent/model trace and evaluation adapter whose inputs and outputs remain
   hidden under the approved private-demo posture.

Operational export is optional and environment-controlled. Collector, exporter, or LangSmith
failure cannot fail a product request or corrupt application state. Missing external telemetry is
reported as unavailable and never reconstructed from a final response. Sampling and retention
after export are deployment-owned and must be reviewed before enabling an external destination.

## Signal and attribute allow-list

| Surface | Signals | Allowed dimensions or payload | Explicitly excluded |
|---|---|---|---|
| HTTP | request count, error count, duration | route template, method, status class | URL, query, Session/Run ID, body |
| Persistence | operation count/duration | operation, result status | records, identifiers, SQL |
| Provider/tool | count/duration/failure | provider, operation, result/failure category, cache status | credentials, raw payload, symbol from user context |
| Retrieval | count/duration | strategy, collection version, result status, source count | query text and chunk text |
| Model | lifecycle RunEvents and spans | model ID, prompt version, result status; usage/cost with availability and method | prompt, response, hidden reasoning |
| Response cache | lookup/store count/duration and tool RunEvents | operation, outcome, match kind, policy/semantic mode; bounded age/similarity buckets | raw query, Session/Run ID, reason strings, cached answer |
| Frontend | navigation, Web Vital, API count/duration | allow-listed page, metric, rating, route, method, status class | content, labels, identifiers, URL |
| Inspector | persisted RunEvents | event identity/order, safe routing/tool/retrieval/usage metadata, safe errors | chain of thought, credentials, raw financial/provider payloads |

Metric-series cardinality is bounded by enumerations, route templates, versions, and configured
provider identifiers. Unknown attributes are dropped rather than dynamically promoted. Trace and
request identifiers may correlate logs and spans, but they are excluded from metric dimensions.

## Data minimization and redaction

Prompts, generated answers, hidden reasoning, credentials, holdings, imported financial rows,
transactions, raw provider payloads, retrieved chunk text, unrestricted error text, and arbitrary
tool payloads have no operational telemetry field. Safe RunEvent metadata uses explicit allow-lists
and bounded scalar values; structured values are not expanded merely because an adapter supplied
them.

Browser telemetry never sends holdings, prompts, responses, Session IDs, Run IDs, or complete URLs
as attributes. Response-cache signals exclude the normalized query and cached response even when
the cache entry itself is permitted by ADR-028. Sensitive-field canaries, high-cardinality tests,
and the release qualification verify this policy; passing qualification does not authorize a new
attribute.

## Change control

Adding an exported field, unbounded label, new trace destination, different privacy mode, or longer
retention posture requires updating the owning requirement or ADR when applicable, this policy,
the relevant contracts and adapters, redaction/cardinality tests, operator guidance, and release
qualification evidence together.
