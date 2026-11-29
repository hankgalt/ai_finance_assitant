# M4.1 — Production LLM adapter and live-model qualification

Sequence: `006`

[Implementation plan index](../04_implementation_plan.md) · Previous: [M4](005_M4_langgraph_orchestration_and_all_six_agents.md) · Next: [M5](007_M5_fastapi_integration_and_persistence.md)

**Deliverables**

- Evaluation-based selection of the initial production model/provider under ADR-008, including capability, structured-output, privacy, retention/training, regional, latency, context-limit, availability, and cost considerations.
- A production ModelAdapter implementing the same versioned structured request/result contract as the deterministic adapter; all six agents continue to use the shared seam and never call a vendor SDK directly.
- Environment-owned credentials and explicit credential-free versus live-model modes. One Run fixes its model/provider/model-version selection before execution and uses it for routing plus selected-agent responses; it never silently substitutes fake output.
- Versioned system instructions and response schemas, bounded evidence/context assembly, model and prompt identifiers on measured events, and schema-validation/repair behavior that does not accept arbitrary malformed output.
- Deadline-aware timeout, bounded retry/backoff, concurrency and per-Run token/request budgets, typed provider failures, measured provider token usage where supplied, and clearly unavailable cost when no approved calculation method exists.
- Privacy-safe OpenTelemetry and optional LangSmith instrumentation. Prompts, retrieved excerpts, financial records, credentials, provider payloads, and model responses remain excluded from RunEvents and operational telemetry; LangSmith inputs and outputs stay hidden unless a later approved privacy decision changes that policy.
- Opt-in live-model qualification tests and a credential-free deterministic suite. Ordinary CI loads the tracked `backend/.test.env`, requires no model credential, performs no external model call, and never reads the developer's `backend/.env`; live targets opt into that file explicitly.

**Dependencies:** Completed M4 seam; an approved model/provider decision satisfying ADR-008; account credentials and terms suitable for the private demonstration; documented data-use, retention, and training controls. Missing approval or credentials blocks live-model activation rather than triggering an automatic provider or fake fallback.

**Acceptance:** Each of the six agents completes at least one distinct, schema-valid live-model case through the shared adapter; Finance and Tax remain grounded in supplied Run evidence; Portfolio and Goal explain deterministic outputs without changing arithmetic; Market and News preserve provider provenance and attribution; model/prompt/version and measured usage correlate with RunEvents and OpenTelemetry; timeout, quota, malformed output, refusal, and provider outage return typed safe states; credential-free behavior remains reproducible; no raw prompt, evidence excerpt, financial payload, credential, unrestricted response, or hidden reasoning appears in persisted events, logs, or exported operational attributes.

**Tests:** Production-adapter contract tests with permitted recorded or hand-authored fixtures; deterministic tests for structured success, refusal, malformed/extra/truncated output, timeout, authentication, quota/rate limit, transient retry exhaustion, context/token/request budget, deadline, cancellation propagation where supported, usage availability, redaction, prompt-injection boundaries, and fake/live separation. Explicitly marked live tests exercise one bounded request per representative agent behavior or an approved lower-call matrix that still covers all six output contracts; ordinary suites exclude the marker.

**Evidence:** Model/provider selection record, account terms/privacy review, model and prompt/version inventory, structured-output and failure matrix, token/request budget, privacy data-flow review, captured redacted RunEvent/OpenTelemetry correlation, optional hidden-input/output LangSmith sample, opt-in live qualification report with actual request count and cost/usage availability, credential-free regression report, limitations, and the consolidated delivery record below.

## Supporting authorities and evidence

- [OpenAI model-selection research](../research/models/openai_model_selection.md)

## Consolidated delivery record

This section contains the complete milestone-owned delivery record alongside the plan it fulfills.

### M4.1 delivery report — production LLM adapter and live-model qualification

Date: 2026-10-28  
Status: Complete  
Scope: PR-001, PR-002, PR-004, PR-006, PR-007, PR-008; QR-004, QR-005, QR-007,
QR-010, QR-012, QR-014, QR-015; EV-01, EV-02, EV-05–EV-11; ADR-001, ADR-002,
ADR-005, ADR-008, ADR-009, ADR-011, ADR-012, ADR-018, ADR-023

Maintenance update: 2026-10-29 — the shared OpenAI adapter now produces both specialist
`ModelOutput` and router `RoutingModelOutput`; ordinary tests are isolated in `backend/.test.env`.
The 4,000-character summary contract and user-relevant warning policy introduced by
`openai-agent-system-v2` remain in force.

Maintenance update: 2026-10-31 — `openai-agent-system-v3` gives grounded agents explicit source
document identity, title, publisher, and section metadata. It prohibits identifying or recommending
a publication merely because an untrusted excerpt refers to it; the publication must itself be
supplied as evidence. Credential-free regressions cover this contract. No new external model call
was made for this maintenance update.

Maintenance update: 2026-10-31 — `openai-multi-agent-synthesis-v1` adds a separate structured
schema for the graph synthesis node. It receives only the user question plus already-grounded
specialist summaries, warnings, and source identities; it may not add facts, recalculate values,
invent citations, or erase tax-year, jurisdiction, freshness, provenance, and limitation
boundaries. The maximum all-six path is now eight attempts: routing, six specialists, and one
conditional synthesis call. Credential-free adapter and workflow regressions pass; this new live
synthesis operation has not been externally requalified.

#### Outcome

M4.1 implements the shared conditional OpenAI adapter selected in the
[model-selection record](../research/models/openai_model_selection.md). OpenAI `gpt-6.1-sol` uses the
Responses API with Pydantic `ModelOutput`, `RoutingModelOutput`, and `SynthesisModelOutput` v1 parsing, `store=False`, no
tools, fixed per-operation reasoning effort, deadline-aware timeouts, bounded backoff, and a
thread-safe per-Run attempt budget. Credential-free mode remains the default and ordinary CI
loads `backend/.test.env`, performs no external model call, and does not read `backend/.env`.

`WorkflowApplication` constructs one model adapter per Run and supplies it to the workflow, which
shares it across routing, selected specialists, and conditional multi-agent synthesis, just as it
constructs one provider bundle per Run. A failed live readiness
gate returns a typed model error and never substitutes the deterministic adapter. Specialist
model output contains only summary and warning fields. All authoritative
facts—especially Portfolio and Goal arithmetic plus Market and News provenance—remain the exact
code-owned facts passed to the model for explanation.

The implementation and deterministic regression gates pass. Eighteen approved external requests
returned HTTP 200 and structured output across three six-call approvals. The second aggregate run
proved all six live agent contracts, deterministic facts, model identity, and measured usage, then
its final privacy assertion exposed a terminal RunEvent copying the synthesized user-facing model
summary. The terminal event now records only workflow status, and a workflow-level regression test
proves that the response remains in `WorkflowRunResult` while every RunEvent excludes it. The third
approved aggregate run passed every live assertion, including the corrected privacy check. M4.1 is
complete and its dependency no longer blocks M5.

Post-completion maintenance corrected a response-contract defect that clipped successful model
output at 512 characters and could surface a model-authored generation warning. The narrative
contract now remains intact through the model adapter, Agent result, Workflow result, persistence,
REST, and SSE. A one-call live Finance QA replay produced a complete 1,547-character answer with
terminal punctuation and no internal-generation warning.

#### Interfaces and files changed

- `ai_finance_assistant.llm.openai.OpenAIModelAdapter`: Responses structured-output adapter.
- `ai_finance_assistant.llm.factory.model_adapter_from_settings`: credential-free/live selection
  and fail-closed readiness behavior.
- `ModelRequest`/`ModelOutput`: deadline-aware request; explanation-only response schema.
- `RoutingModelRequest`/`RoutingModelOutput`: prior-agent context and a closed set of selected
  agents plus reason categories; no free-form reasoning.
- `SynthesisModelRequest`/`SynthesisModelOutput`: minimized successful specialist results and one
  grounded combined narrative; original typed results remain available and authoritative.
- `ModelProviderError`: stable not-ready, authentication, rate-limit, timeout, unavailable,
  refusal, incomplete, malformed, deadline, size, and request-budget states.
- `AgentRuntime`: safe error mapping plus provider/model/prompt identity and measured usage events.
- `WorkflowApplication`: one selected model adapter per Run.
- Settings and `.env.example`: OpenAI controls and current/legacy LangSmith aliases.
- `live_model` marker, `make m4-1-check`, and `make model-live-check`.
- `docs/research/models/openai_model_selection.md` and `backend/artifacts/models/` evidence.

The original M4.1 slice added no FastAPI workflow route, SSE interface, durable checkpoint/event
adapter, or frontend feature. The 2026-10-31 maintenance keeps the API contract unchanged and only
updates the existing M6 `RunCard` consumer to present the combined summary while retaining each
specialist's sources, warnings, and collapsible original response.

#### Behavior and failure evidence

| Behavior | Evidence |
|---|---|
| Structured success and provider-reported token usage | `test_structured_success_uses_responses_parse_without_storage_or_fact_rewrite` |
| Complete narrative preservation and warning semantics | `test_structured_success_preserves_a_complete_educational_narrative`, `test_generation_prompt_keeps_internal_mechanics_out_of_user_warnings`, and the M5 API persistence/SSE regression |
| Structured LLM routing without a lexical table | `test_routing_uses_model_structured_output_without_lexical_classification` and the 44-case scripted contract suite, including explicit out-of-scope decisions |
| Grounded multi-agent synthesis | adapter test proves the separate schema, untrusted-data boundary, supplied-source identity, medium reasoning, and `store=False`; workflow tests prove success, event truth, single-agent bypass, and typed fallback |
| Fixed reasoning policy for all six agents | `test_reasoning_policy_is_fixed_by_agent` |
| Authentication, rate limit, timeout, and outage mapping | adapter parameterized failure tests |
| Refusal, incomplete, malformed, extra, or missing output | structured non-success tests; all fail closed |
| Retry and backoff | connection failure recovers only within attempt and deadline budgets |
| Per-Run request budget and concurrency | sequential and concurrent budget tests; attempts cannot exceed the cap |
| Deadline and input budget | provider is not called for expired or oversized requests |
| Fake/live separation | factory tests and one model adapter construction per Run |
| Deterministic authority | agents return original code-owned facts; response schema has no facts field |
| Privacy | hostile evidence remains data; prompts/evidence/responses/keys are absent from RunEvents and operational span attributes |
| Optional LangSmith isolation | inputs/outputs hidden; client failure does not change product behavior |

The live target defaults to one aggregate Run and fixes `model_maximum_attempts=1`. The current
external-call ceiling is eight: one structured routing decision, one response for each of six
selected agents, and one conditional synthesis response. This post-maintenance path has not been externally requalified; the historical
qualification below predates model-backed routing and used six calls per aggregate Run. The internal
`AIFA_LIVE_MODEL_ONLY_AGENT` diagnostic selector exists only to isolate a failed agent without
repeating the other five calls.

#### Observability and privacy impact

~~~text
untrusted user/evidence/facts
           |
           v
bounded JSON envelope ----> OpenAI Responses (`store=false`) ----> ModelOutput v1
           |                                                    summary/warnings only
           |
           +--> RunEvents: provider/model/prompt version/status/usage only
           +--> OpenTelemetry: allow-listed correlation and model identity only
           +--> optional LangSmith: graph trace with inputs/outputs hidden
~~~

OpenAI credentials are loaded only from environment settings and are never written to an artifact.
Qualification used synthetic evidence, portfolio, goal, market, and news fixtures. OpenAI's
documented default abuse-monitoring retention can be up to 30 days; the owner accepted that posture
for this synthetic test. `store=False` prevents ordinary Responses application-state storage but
is not represented as Zero Data Retention.

LangSmith is optional. A later synthetic workflow verification confirmed privacy-hidden delivery
to the configured project and the explicit workflow root name; it made no OpenAI call and is not
live-model qualification. Current `LANGSMITH_TRACING`, `LANGSMITH_API_KEY`, and
`LANGSMITH_PROJECT` variables are supported, along with the requested legacy
`LANGCHAIN_TRACING_V2`, `LANGCHAIN_API_KEY`, and `LANGCHAIN_PROJECT` names. RunEvents remain
authoritative regardless of LangSmith availability.

#### Verification results

Offline gates:

- `make m4-1-check` — passed: formatting, lint, mypy, and 49 focused tests.
- `make backend-check` — passed: 117 files formatted, lint clean, mypy passed for 109 source/test
  files, 174 tests passed, 1 Qdrant integration test skipped, 3 live tests deselected, and 87% total
  coverage. The live-model and live-provider markers were excluded.

The 2026-10-31 conditional-synthesis maintenance reran the current gates:

- `UV_CACHE_DIR=/tmp/aifa-uv-cache make m4-1-check` — 67 focused tests passed after formatting,
  Ruff, and strict mypy.
- `UV_CACHE_DIR=/tmp/aifa-uv-cache make backend-check` — 210 tests passed, 1 Qdrant integration
  test skipped, 3 live tests deselected, and 88% coverage.
- Frontend Prettier, ESLint, TypeScript, 31 Vitest tests, and the production build passed.
- No external call was made; the new synthesis prompt remains live-unqualified as stated above.

Live calls total exactly nineteen: eighteen historical calls across three explicit six-call
approvals before model-backed routing, plus one post-completion narrative replay:

1. Aggregate six-agent command — five HTTP 200 responses; the former deterministic router stopped
   because “market history” did not match its “historical price” keyword. That lexical router has
   since been removed; this entry is retained only as historical evidence of requests actually made.
2. Market-only diagnostic command — one HTTP 200 response and all model/agent assertions passed;
   the final assertion expected `fake-market` instead of the real fixture identifier
   `fake_market_data_v1`. The assertion is corrected.
3. Corrected aggregate command — six HTTP 200 responses; all six agents, structured outputs,
   deterministic facts, model identity, and usage assertions passed. The final privacy assertion
   then found the terminal RunEvent response leak. The event summary is now status-only, and the
   credential-free regression test passes.
4. Final corrected aggregate command — six HTTP 200 responses and `1 passed in 6.46s`; all six
   live agent contracts, deterministic authority, metadata/usage, credential exclusion, and
   RunEvent response-exclusion assertions passed.
5. Post-completion Finance QA replay — one HTTP 200 response using five retrieved evidence items;
   2,051 input tokens and 392 output tokens produced a 1,547-character, terminally punctuated
   answer under `openai-agent-system-v2`, with no internal-generation warning. No raw response was
   recorded in the evidence artifact.

The exact commands and machine-readable outcomes are recorded in
`backend/artifacts/quality/model-adapter-test-results.json`.

#### Limitations and unresolved decisions

- No external LangSmith trace sample exists yet. Adding the key and tracing/project variables may
  qualify one later, but is not required for model correctness and must preserve hidden inputs and
  outputs.
- Monetary model cost is deliberately unavailable. Provider token counts are measured, but a
  versioned price/service-tier calculator is deferred rather than applying mutable web pricing at
  runtime.
- The synchronous SDK path has deadline and timeout enforcement but no independent cooperative
  cancellation hook. M5/M8 must revisit cancellation when request lifecycle integration exists.
- Standard API processing was qualified; regional processing, Zero Data Retention, organization
  controls, and public-deployment privacy requirements remain unqualified.
- The rolling `gpt-6.1-sol` identifier can change behavior. M8 must re-run fixed quality, safety,
  latency, and cost evaluations and reconsider a dated snapshot if one becomes available.
- Live LLM routing and multi-agent synthesis have adapter-level contract coverage but have not been
  externally requalified after their maintenance changes. An eight-call aggregate rerun requires an explicit live-call
  approval; ordinary test success is not represented as semantic routing evidence.

#### Evidence paths

- `docs/research/models/openai_model_selection.md`
- `backend/artifacts/models/model-prompt-inventory.v1.json`
- `backend/artifacts/quality/model-adapter-test-results.json`
- `backend/tests/test_openai_model_adapter.py`
- `backend/tests/test_model_factory.py`
- `backend/tests/test_live_model_adapter.py`

M4.1 has satisfied its acceptance gate. M5 is the next permitted milestone; the remaining items
above are explicit later qualification or production-hardening work, not M4.1 blockers.
