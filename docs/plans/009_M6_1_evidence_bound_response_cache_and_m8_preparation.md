# M6.1 — Evidence-bound response cache and M8 preparation

Sequence: `009`

[Implementation plan index](../04_implementation_plan.md) · Previous: [M6](008_M6_react_product_experiences.md) · Next: [M7](010_M7_agent_execution_inspector.md)

This milestone implements ADR-028 for QR-001, QR-004, QR-006, QR-007, QR-010, QR-012, QR-014, and QR-015. It prepares the latency, cost, privacy, and trace-fidelity evidence that M8 will qualify; it does not claim that a cache hit is automatically safe or that the M8 release gate has passed.

**Deliverables**

- An application-owned `ModelResponseCache` port and versioned eligibility/key/fingerprint policy, with disabled and deterministic in-memory adapters plus a Redis 8/RedisVL private-demo adapter. Do not route the custom `ModelAdapter` through a framework-global cache.
- Explicitly selected local infrastructure: loopback-only Redis, pinned container/dependency versions, persistence disabled, a maximum 24-hour TTL, bounded lookup timeout, administrative purge, and readiness that distinguishes an optional unavailable accelerator from a required product dependency.
- Exact route reuse only for previously qualified standalone public Finance Q&A or U.S. Tax Education requests, and semantic reuse only for successful schema-validated generation from the same RAG domain after corresponding current Qdrant retrieval. Tax reuse additionally requires an exact U.S. federal jurisdiction and resolved tax-year match. Semantic matching uses a pinned local embedding adapter, initially the existing `BAAI/bge-small-en-v1.5` FastEmbed model if calibration accepts it, without an external embedding request.
- Exact invalidation filters for an opaque server-derived Session scope, agent, model/provider, prompt, workflow, response schema, cache-policy version, locale/jurisdiction, and the active evidence fingerprint of collection version, retrieved chunk identifiers, and content hashes. A hit creates a new Run and rebuilds citations from the current Evidence; it never replays a cached Run or cached citations, and another Session cannot reuse it.
- A deny-by-default eligibility policy allowing only standalone public Finance Q&A and U.S. Tax Education while excluding context references, checkpoint-dependent follow-ups, multi-agent requests, Portfolio, Market, Goal, News, personalized inputs, errors, partial/no-evidence results, and unqualified messages. Stored values contain only an opaque Session scope, the normalized policy-qualified public education query, and the validated structured response, never system prompts, raw Session/Run identifiers, or financial/provider payloads. Session archival/permanent deletion and administrative purge remove the applicable namespace.
- Keyed request coalescing for identical in-flight eligible misses within the same Session scope and documented process boundary, plus fail-open bypass for Redis timeout, outage, corruption, or schema incompatibility.
- Privacy-filtered RunEvents, OpenTelemetry spans/metrics, and optional LangSmith correlation for lookup outcome, bypass reason, entry age, policy version, bounded similarity-distance bucket, avoided model request/token availability, and actual model calls. Cache hits must not emit model-started/model-completed events for work that did not occur.
- A frozen exact/paraphrase/near-miss/adversarial evaluation set and shadow-mode report used to calibrate the semantic threshold before serving semantic hits. The threshold, encoder identity, TTL, and eligibility rules are versioned configuration.

**Dependencies:** Completed M1 collection/version contracts, M4/M4.1 structured routing and generation seams, M5 API/RunEvent/telemetry foundations, M6 product journeys, and the M7 Inspector's generic persisted-event rendering seam. M6.1 adds response-cache events through the existing tool-event contract after M7; it does not require an Inspector-specific cache representation. Redis and RedisVL compatibility, image digest, package pin, local resource use, and license/security review must be recorded before implementation.

**Acceptance:** Within one Active Session, a second identical eligible Finance or Tax question creates a distinct Run, executes current domain retrieval, rebuilds current citations, and avoids both routing and generation model calls; a calibrated paraphrase executes routing and current retrieval but may avoid generation only when all exact filters and the evidence fingerprint match. Tax-year or jurisdiction changes cannot reuse an entry. The same input in another Session, a frozen near-miss, or a changed collection/chunk/model/prompt/workflow/policy/schema value cannot reuse the entry. Archival and permanent deletion remove the Session namespace. Excluded or ambiguous requests always execute the normal path. A Redis outage or malformed entry is visible as a bounded bypass and produces the same functional result as cache-disabled mode. Cache events, model-call counts, usage availability, and latency are truthful and reconcilable across RunEvents and operational traces. On the same recorded fixture and hardware, exact and qualified semantic hits demonstrate lower end-to-end latency than cache-disabled runs. Semantic serving remains disabled unless the frozen Finance-and-Tax near-miss/adversarial set has zero critical false hits and every proposed semantic hit in the calibration set has recorded human review; the selected threshold favors precision over hit rate.

**Tests:** Port/adapter contracts; deterministic exact and semantic hit/miss behavior; route-only versus generation reuse; schema validation; evidence-fingerprint and every version-filter invalidation; cross-Session non-reuse; archive/delete/administrative purge; TTL/expiry; deny-by-default eligibility; privacy/redaction canaries; paraphrase/near-miss/adversarial fixtures; disabled/shadow/serving modes; Redis absence, timeout, corruption, and incompatible-index handling; same-Session concurrent identical-miss coalescing; Run/SSE/RunEvent identity and ordering; model-call/event truth; deterministic clean-environment behavior without Redis or credentials; and an opt-in real-Redis integration suite excluded from ordinary unit runs.

**Evidence:** ADR-028 implementation record; response-cache schema and policy versions; pinned Redis/RedisVL/encoder manifest; threat/privacy data-flow review; purge and outage transcripts; fixed-set threshold calibration with false-hit review; cache-disabled/exact-hit/semantic-hit/near-miss benchmark including p50/p95 latency, model-call/token availability, and answer/citation comparison; correlated RunEvent/OpenTelemetry/LangSmith samples; actual commands/results/skips; known limitations; and the consolidated delivery record below. M8 consumes these artifacts and independently reruns the release qualification.

## Supporting authorities and evidence

- [Response-cache dependency research](../research/response_cache/dependency_and_infrastructure.md)
- [Response-cache benchmark evidence](../evidence/M6_1_response_cache_benchmark.md)
- [Semantic calibration evidence](../evidence/M6_1_semantic_calibration.md)

## Consolidated delivery record

This section contains the complete milestone-owned delivery record alongside the plan it fulfills.

### M6.1 delivery report — Evidence-bound response cache

Status: Implementation complete; semantic serving remains review-gated | 2026-10-31

#### Scope and decisions

This slice implements ADR-028 for QR-001, QR-004, QR-006, QR-007, QR-010, QR-012, QR-014, and QR-015. Per the approved scope change, eligibility covers both standalone public Finance Q&A and U.S. Tax Education. Portfolio, Market, News, Goals, multi-agent, context-bearing, checkpoint-dependent, personalized, unsuccessful, and unqualified requests bypass the response cache.

Tax reuse requires an exact resolved tax year and U.S. federal jurisdiction. Both RAG agents perform current retrieval before generation lookup, and a hit requires the current evidence fingerprint. Exact route reuse is possible only after a prior classifier result explicitly marked that same single-agent request `public_rag`; semantic matching never bypasses the classifier.

#### Delivered implementation

- Deep application-owned `ModelResponseCache` seam with disabled, unavailable/fail-open, deterministic in-memory, and Redis 8/RedisVL adapters.
- Versioned cache policy `public-rag-evidence-bound-v2`, schema `1`, maximum 24-hour TTL, and configurable minimum cosine similarity `0.92`.
- Opaque SHA-256 Session scope; normalized query; exact agent/provider/model/prompt/workflow/schema/policy/locale/jurisdiction/tax-year/evidence filters.
- Evidence fingerprint over active collection versions and ordered chunk identifiers, document/content versions, hashes, and rank. Citations always come from current retrieval, never from the cached payload.
- Exact route and generation reuse, shadow/serving semantic modes, schema revalidation, corruption/outage bypass, and process-local keyed coalescing.
- Loopback-only non-persistent Redis Compose service pinned by tag and digest, with 256 MiB memory bound and LRU eviction.
- Session archive, permanent deletion, expiry, and token-protected administrative purge integration.
- Privacy-filtered `model_response_cache` RunEvents and OpenTelemetry measurements. Hits suppress model lifecycle events only for the provider work actually avoided.
- Frozen Finance-and-Tax calibration set, deterministic workflow benchmark, opt-in Redis integration suite, and safe test defaults in `.test.env`.

#### Verification results

| Command/check | Actual result |
|---|---|
| `.venv/bin/ruff format --check src tests` | 128 files formatted |
| `.venv/bin/ruff check src tests` | passed |
| `.venv/bin/mypy` | passed for 128 source/test files |
| `.venv/bin/pytest -q` | 256 passed, 1 skipped, 4 deselected in 2.93 s |
| `UV_CACHE_DIR=/tmp/aifa-uv-cache UV_NO_SYNC=1 make m6-1-check` | static gates passed; 59 tests passed in 1.74 s |
| Real RedisVL integration test with `AIFA_TEST_REDIS_URL` | 1 passed in 0.26 s |
| `uv pip check --python .venv/bin/python` | 112 packages compatible |
| Redis runtime configuration inspection | `save` empty; `appendonly no`; 256 MiB; `allkeys-lru`; loopback-published port |
| FastEmbed calibration at `0.92` | 23 cases; 15 eligible; 2 proposed hits; 0 critical false hits; 2 awaiting review; serving gate false |
| Deterministic full-workflow benchmark | exact p50/p95 8.23/9.10 ms; semantic 21.55/22.68 ms; disabled 33.32/34.03 ms; near miss 34.73/34.99 ms |

The first `make m6-1-check` attempt could not initialize uv's user cache because the managed sandbox denied `/Users/tvishal/.cache/uv`; an isolated empty cache then could not reach PyPI. This was an environment permission/network failure, not a quality-gate failure. The target passed with the existing synchronized environment, `UV_NO_SYNC=1`, and a writable temporary cache. The ordinary suite's one skip and four deselections are the intended opt-in external integration/live markers; the Redis-marked test passed separately.

#### Acceptance evidence

- Finance and Tax workflow tests prove that a second exact qualified request creates a new Run, repeats current retrieval, preserves evidence/citations, and makes no routing or generation model call.
- Cross-Session, context, checkpoint, multi-agent, Portfolio, Market, News, Goal, Tax-year, jurisdiction, evidence, provider/model/prompt/workflow/policy/schema/encoder, and instruction changes cannot reuse an entry.
- Below-cutoff candidates miss. Shadow hits expose no payload and do not suppress generation.
- Malformed payload and unavailable-adapter tests return bounded cache errors while the workflow retains its normal model path.
- Concurrent identical same-scope misses are coalesced in the documented process boundary.
- Archive/delete/admin/TTL tests remove the applicable namespace.
- Event tests reconcile cache hit status, current retrieval, and the absence of fabricated model-start/model-complete events.
- The benchmark shows equivalent deterministic summaries and current citations across disabled, exact, semantic, and near-miss paths, with model-call counts matching the expected work.

#### Security and privacy impact

The cache adds a short-lived copy of a normalized public education query and schema-validated model output. It does not store raw Session/Run identifiers, prompts, context references, portfolio/provider payloads, retrieved evidence, or citations. Session scope is one-way and cross-Session reuse is prohibited. Redis is local, non-persistent, bounded, purgeable, and optional; its failure cannot alter financial results. Cache contents and retrieved/model text remain untrusted and are validated outside prompts.

#### Limitations and unresolved release work

- Semantic serving is intentionally **not enabled**. Two expected paraphrases crossed `0.92` and still require recorded human approval. The safe example configuration uses `shadow`; exact qualified reuse can operate in that mode.
- The benchmark uses deterministic model latency and test vectors. M8 must repeat it with the selected live model, active collections, representative hardware, and cost methodology.
- LangSmith correlation was not exercised with credentials in this slice. RunEvent and in-memory OpenTelemetry behavior are covered; M8 owns correlated live evidence.
- Coalescing is process-local. A multi-worker/public deployment would need an approved distributed strategy.
- Redis is not an authentication or durable record system. Public/managed hosting and production retention remain undecided.
- A container/dependency vulnerability scanner was unavailable; M8 must scan the pinned artifacts before release qualification.

#### Artifacts

- [ADR-028](../adr/0028-evidence-bound-response-cache.md)
- [Dependency and infrastructure record](../research/response_cache/dependency_and_infrastructure.md)
- [Semantic calibration report](../evidence/M6_1_semantic_calibration.md)
- [Deterministic workflow benchmark](../evidence/M6_1_response_cache_benchmark.md)
- `backend/data/response-cache/semantic-calibration.v1.json`
- `backend/src/ai_finance_assistant/response_cache/`
- `backend/tests/test_response_cache*.py`
- `.env.example`, `backend/.test.env`, `compose.yaml`, and `Makefile`
