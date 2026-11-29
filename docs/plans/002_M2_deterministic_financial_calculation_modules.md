# M2 — Deterministic financial calculation modules

Sequence: `002`

[Implementation plan index](../04_implementation_plan.md) · Previous: [M1](001_M1_persistent_qdrant_and_offline_knowledge_ingestion.md) · Next: [M2.1](#m2-1-cost-basis-unrealized-performance)

**Deliverables**

- Common manual/JSON/CSV/XLSX PortfolioImport interface and safe parsers.
- Imported Portfolio/Account/Holding records, provider-enrichment records, and Portfolio Snapshot model kept separate.
- Deterministic valuation, allocation, expense coverage, classification concentration, and versioned diversification heuristic.
- Deterministic GoalProjection with recurring contributions, inflation, fees when modeled, and multiple user-controlled scenarios.
- Conceptual CashFlowAnalysisService and CashFlowSummary interfaces only, sufficient to prevent later Goal Planning rework.
- Versioned valid and adversarial sample datasets.

**Dependencies:** M0 contracts. Market enrichment remains fake at this milestone.

**Acceptance:** Golden outputs reproduce exactly under the documented precision policy; imports aggregate safe errors; duplicates are reported rather than silently merged; missing prices/classifications reduce coverage; mixed currency is either explicitly converted with a fixture or kept separate; no LLM is involved.

**Tests:** Unit, property, and metamorphic arithmetic tests; all four import modes; malicious formula/macro-like content; size/row limits; duplicate and missing-field fixtures; serialization and deletion lifecycle.

**Evidence:** The consolidated delivery record below, [financial calculation policy/version](../policies/financial_calculation.md), hand-worked golden cases, sample-data manifest, test and coverage reports, and documented heuristic limitations.

## Supporting authorities and evidence

- [Financial calculation policy](../policies/financial_calculation.md)

## Consolidated delivery record

This section contains the complete milestone-owned delivery record alongside the plan it fulfills.

### M2 delivery report — Deterministic financial calculation modules

Status: Complete

Completed: 2026-10-27

Scope: PR-003, PR-005, PR-009, PR-016; QR-001, QR-002, QR-006, QR-009, QR-010, QR-015; EV-03, EV-04, EV-06; CA-07, CA-08; ADR-009, ADR-012, ADR-018, ADR-019, ADR-020, ADR-021

#### Outcome

M2 delivers safe manual, JSON, CSV, and XLSX portfolio import through one interface; immutable imported portfolio contracts; separate provider-enrichment and calculated snapshot contracts; deterministic portfolio analysis; deterministic multi-scenario goal projection; and the types-only cash-flow seam reserved by ADR-020. It uses no LLM and makes no external provider calls.

The implementation resolves the three M2 policy decisions conservatively: negative quantities are rejected until a short-position model is approved, currencies remain partitioned without an identified FX set, and diversification is reported as holding-value HHI plus effective holding count rather than as a risk score. The authoritative formulas, limits, rounding, coverage behavior, and limitations are in the [financial calculation policy](../policies/financial_calculation.md).

#### Delivered interfaces and artifacts

- `PortfolioImport.import_portfolio(PortfolioImportRequest) -> PortfolioImportResult` validates all four input modes through the same domain construction path and returns aggregate, safe findings.
- `PortfolioAnalysis.analyze(PortfolioAnalysisRequest) -> PortfolioSnapshot` performs valuation, allocation, expense coverage, classification concentration, and the versioned diversification heuristic.
- `GoalProjection.project(GoalProjectionRequest) -> GoalProjectionResult` projects explicit, user-controlled scenarios month by month with recurring contributions, inflation, and modeled fees.
- `CashFlowAnalysisService` is a Protocol with request, normalized transaction, categorization, recurring-expense, reconciliation, and minimized `CashFlowSummary` contracts. M2 intentionally supplies no implementation.
- `backend/data/calculations/` contains versioned valid, adversarial, and goal fixtures plus their SHA-256 manifest.
- `examples/portfolios/` contains user-importable synthetic JSON, CSV, and XLSX portfolios plus a checksum manifest and usage guide.
- `backend/artifacts/calculations/` contains calculation goldens, privacy-safe qualification results, and coverage evidence.
- `openpyxl` 3.1.5 is locked for bounded, read-only XLSX parsing.

These interfaces are deliberately deep: callers use one import entry point, one portfolio-analysis entry point, and one goal-projection entry point. File-format parsing, precision, coverage, and partial-result rules remain internal to those modules.

#### Frozen calculation and import versions

| Concern | Version |
| --- | --- |
| Portfolio import | `portfolio-import-v1` |
| Portfolio calculation | `finance-calculation-v1` |
| Diversification heuristic | `diversification-hhi-v1` |
| Goal projection | `goal-projection-v1` |

Any incompatible formula, rounding rule, duplicate interpretation, accepted import representation, or heuristic change requires a new version and new golden evidence.

#### Acceptance evidence

| Acceptance statement | Result and evidence |
| --- | --- |
| Approved goldens reproduce exactly | Portfolio and goal hand-worked cases pass under the Decimal/round-half-even policy. Versioned inputs and expected results are in `backend/artifacts/calculations/portfolio-analysis-goldens.v1.json` and `backend/data/calculations/goal-projection-cases.v1.json`. |
| Four import modes converge | Manual, JSON, CSV, and generated XLSX representations produce the same normalized portfolio in `test_all_four_import_modes_share_one_validated_domain_result`. |
| User-importable examples remain valid | Three synthetic JSON/CSV/XLSX examples pass the real importer and deterministic Portfolio analysis with complete price and classification coverage in `test_example_portfolios.py`. |
| Errors aggregate safely | Adversarial fixtures report multiple row/field findings without echoing formula-like content. A rejected import returns no partial Portfolio. |
| Duplicates are not silently merged | Exact duplicate rows, duplicate Holding IDs, and likely duplicate security positions are blocking findings requiring a corrected import or future explicit merge decision. |
| Missing data remains missing | Missing or currency-mismatched prices produce no market value and reduce valuation coverage. Missing classification reduces classification coverage rather than creating an `unknown` value. |
| Mixed currencies are explicit | Each currency receives independent totals and metrics; `base_currency_total` is unavailable and a warning is returned when another currency is present without FX evidence. |
| Malicious and oversized files fail safely | Tests cover formula-like CSV, XLSX formulas, macro-like archive members, file limits, row limits, and nonfinite values. No formula or embedded content executes. |
| Arithmetic invariants hold | Tests cover quantity scaling, allocation totals, unpriced-Holding coverage, contribution monotonicity, zero-return identity, beginning/end contribution timing, and nominal versus real separation. |
| Import serialization and lifecycle are bounded | Serialized results contain normalized records and a source SHA-256 but no uploaded body. Parsing uses memory only and creates no temporary or durable upload artifact, including on failure, so M2 has no parser-owned file requiring cleanup. Durable Portfolio deletion belongs to the M5 persistence/API lifecycle and is not claimed here. |
| Cash-flow rework seam exists without later scope | Contract tests prove a minimized summary can be serialized without raw transaction descriptions. There is no cash-flow analysis implementation or seventh agent. |

#### Verification record

Final qualification commands:

~~~bash
UV_CACHE_DIR=/private/tmp/aifa-uv-cache make m2-check
UV_CACHE_DIR=/private/tmp/aifa-uv-cache make verify
cd backend && UV_CACHE_DIR=/private/tmp/aifa-uv-cache uv run pytest -q --cov=ai_finance_assistant --cov-report=json:artifacts/quality/calculations-coverage.json --cov-report=term tests
~~~

Final observed results:

- Focused M2 suite: 25 passed.
- Backend formatting, Ruff, and strict mypy: pass.
- Full backend suite: 44 passed and 1 skipped; overall measured coverage 83%.
- The only skip is the existing live-Qdrant integration test because `AIFA_TEST_QDRANT_URL` was not configured; M1 separately records its live pass. It does not exercise M2 behavior.
- Frontend formatting, lint, typecheck, 3 tests, and production build: pass.
- Failing or quarantined M2 cases: none.
- Manually verified M2 cases: none; acceptance evidence is automated.

Machine-readable results are `backend/artifacts/quality/calculations-test-results.json` and `backend/artifacts/quality/calculations-coverage.json`. The JSON test summary deliberately excludes local hostnames and absolute user paths. The sample manifest verifies hashes for all committed source fixtures and the hand-worked golden artifact.

Post-completion example-data verification on 2026-10-30: `uv run pytest tests/test_example_portfolios.py -q` passed 4 tests; Ruff and Ruff formatting checks passed for the new contract test. The example manifest verifies every end-user import file by SHA-256.

#### Security, privacy, and observability impact

- Import bodies are untrusted. JSON and CSV require UTF-8; all file modes enforce byte, row, column, and text limits. XLSX additionally enforces archive member and decompressed-size bounds and rejects path traversal, macros, external links, embedded objects, formulas, and formula-like content.
- Unsafe values are replaced before they can enter diagnostic evidence. Findings contain bounded messages and locations rather than raw executable-looking content.
- Imported records, provider enrichment, and calculated snapshots remain separate and immutable. Provenance identifiers and unavailable states are explicit.
- M2 adds no database, network request, log payload, trace exporter, REST endpoint, authentication behavior, or retention job. Consequently it places no financial rows into RunEvents, OpenTelemetry, or LangSmith. M4 and M5 must instrument the module boundaries using only approved, minimized attributes.
- All committed samples are synthetic. No user financial data or paid credential is required for continuous integration.

#### Limitations and unresolved decisions

- Money currently uses a generic two-decimal quantum; currency-specific minor-unit rules need a future policy version.
- M2 performs no FX conversion, short-position accounting, tax-lot accounting, performance measurement, derivative modeling, or suitability assessment.
- The HHI heuristic observes only holding-value concentration. It does not model correlation, volatility, liquidity, expected return, or personal risk.
- Goal scenarios use nominal monthly rates derived by dividing annual return, inflation, and fees by 12. They are illustrations supplied by the caller, not forecasts or selected investments.
- XLSX import accepts one worksheet and rejects formulas, hyperlinks/external links, macros, and embedded objects. Legacy XLS and macro-enabled XLSM are not supported.
- Market enrichment remains deterministic input at M2; no result is described as live provider data.
- Portfolio persistence, authorization, retention, durable cascade deletion, REST resources, and user-facing import flows belong to M5 and M6.
- Cash-flow analysis remains a planned enhancement; only its types and authorization-minimized summary seam are present.

No unresolved decision blocks M2 completion. M3 external market/news provider work is now permitted. M4 LangGraph and observability implementation remains dependent on completed M1, M2, and M3 provider contracts.

<a id="m2-1-cost-basis-unrealized-performance"></a>

# M2.1 — Cost-basis unrealized performance

Sequence: `003`

[Implementation plan index](../04_implementation_plan.md) · Previous: [M2](#m2--deterministic-financial-calculation-modules) · Next: [M3](004_M3_external_market_and_news_integrations.md)

**Deliverables**

- `finance-calculation-v2` with `unrealized-performance-v1`: per-Holding cost basis total, unrealized gain/loss, return on cost, holding period, and Actual/365 annualized return for holdings held at least one year; per-currency summary with cost-basis value coverage; and top-five Holding concentration.
- Additive Snapshot contract fields so persisted `finance-calculation-v1` Snapshots remain readable.
- Portfolio Analysis facts, read-only MCP output, and a Portfolio Dashboard section with summary metrics, a single-currency bar chart, and an accessible table.
- Hand-worked golden dataset and artifact registered in the calculation fixture manifest.

**Dependencies:** M2 import of cost basis and acquisition date; M5 Snapshot API; M6 Portfolio Dashboard. No provider, history, or ADR change. History-based volatility, drawdown, and risk-adjusted metrics are out of scope because they need per-holding history beyond the private-demo market request budget and a new decision.

**Acceptance:** Goldens reproduce exactly; missing cost basis reduces coverage instead of inventing zero; unpriced, zero-basis, future-acquisition, sub-one-year, total-loss, quote-currency-mismatch, and mixed-currency cases behave as documented; v1 Snapshots deserialize; agents explain but do not recalculate the figures.

**Tests:** Golden, edge-case, currency-partition, and backward-compatibility unit tests; agent fact and MCP regression; frontend component tests for signed values, coverage, missing basis, mixed-currency chart suppression, and v1 Snapshots.

**Evidence:** The consolidated delivery record below, [financial calculation policy §6a](../policies/financial_calculation.md), golden artifact, and test/coverage results.

## Supporting authorities and evidence

- [Financial calculation policy](../policies/financial_calculation.md)

## Consolidated delivery record

This section contains the complete milestone-owned delivery record alongside the plan it fulfills.

### M2.1 cost-basis unrealized performance delivery report

Status: **complete**

Completed: 2026-11-05

Implements: PR-003, PR-009, PR-010, PR-015; QR-001, QR-006; ADR-009, ADR-018, ADR-021

#### Outcome

Portfolio Snapshots now report how priced holdings have moved against their imported cost basis,
using only data the user already imports. The arithmetic is defined in
[financial calculation policy §6a](../policies/financial_calculation.md).

- Per Holding: cost basis total (total or per-unit basis), unrealized gain/loss, return on cost,
  acquisition date, holding period, and Actual/365 annualized return when held at least one year.
- Per currency: combined cost basis, covered market value, unrealized gain/loss, return on cost, and
  cost-basis value coverage. Currencies are never combined.
- Diversification adds the combined share of the five largest priced Holdings. HHI arithmetic is
  unchanged.
- The Portfolio Analysis agent receives the summaries as facts and is instructed to state coverage
  and limitation and not to recalculate or forecast. The read-only MCP `analyze_portfolio` tool
  returns the same Snapshot fields.
- The Portfolio Dashboard adds an "Unrealized gain and loss" section (signed summary metrics,
  coverage, limitation, a single-currency bar chart, and an accessible per-Holding table) and a
  "Top 5 holdings" metric. When several Portfolios are saved, the analyzed one is highlighted in the
  library with a "Shown below" tag and named in both result sections.

All three bundled example portfolios already carry cost basis and acquisition dates, so the demo
shows the new section without data changes. For example, `balanced_multi_account.json` valued at
its synthetic prices reports $30,100.00 cost, $11,496.00 unrealized gain (38.19%), and 100% cost-
basis coverage.

#### Files and interfaces changed

- `backend/src/ai_finance_assistant/finance/models.py`: additive `HoldingValuation` fields,
  `UnrealizedPerformance`, `DiversificationHeuristic.top_five_holding_percent`, and
  `PortfolioSnapshot.performance`. `calculation_policy_version` accepts v1 and v2 and defaults to v2.
- `backend/src/ai_finance_assistant/finance/portfolio_analysis.py` and `precision.py`.
- `backend/src/ai_finance_assistant/agents/specialists.py`: performance facts and instructions.
- `frontend/src/types/contracts.ts`, `frontend/src/features/portfolio/PerformanceSection.tsx`,
  `PortfolioExperience.tsx`, and `frontend/src/styles.css`.
- Data and evidence: `backend/data/calculations/portfolio-performance.v1.json`,
  `backend/artifacts/calculations/portfolio-performance-goldens.v1.json`, and the fixture manifest.
- Authority updates: PR-009, the system-design Portfolio Analysis row, calculation policy, the
  implementation plan, the glossary, the version register, and the example-portfolio guide.

The public `/api/v1` paths are unchanged; the Snapshot response gains optional fields. No migration
is required because Snapshots are stored as validated JSON and the new fields have defaults.

#### Requirement and ADR mapping

- ADR-009: all figures come from the deterministic module; agents only interpret them.
- ADR-018: imported cost basis is read but never rewritten; results live only on the Snapshot.
- ADR-021: Decimal arithmetic, half-even rounding, explicit coverage, and per-currency partitioning
  are preserved. No volatility, correlation, or risk score is introduced.

#### Commands and results

| Command | Result |
|---|---|
| `cd backend && uv run ruff format --check . && uv run ruff check . && uv run mypy` | Passed; 152 files formatted, 142 source files type-checked |
| `cd backend && uv run pytest --cov=ai_finance_assistant` | 334 passed, 1 skipped, 4 opt-in deselected; 6,974/7,625 statements (91.46%) |
| `cd frontend && pnpm format:check && pnpm lint && pnpm typecheck` | Passed |
| `cd frontend && pnpm test:coverage` | 70 passed; lines 93.85%, statements 92.98%, branches 78.53%, functions 92.38% |
| `cd frontend && pnpm build` | Passed |
| `make qualification-check` equivalent, written to a scratch path | `release_gate_passed: true`; 18 of 18 dimensions passed, no checks not run |

The committed `backend/artifacts/release/qualification-report.v1.json` remains the
`private-demo-2026-10-31` record and was not replaced.

#### Tests added

- `backend/tests/test_portfolio_performance.py`: hand-worked golden; top-five concentration;
  one-year annualization boundary; future acquisition date; zero cost basis; total loss; quote-set
  price and quote-currency mismatch; currency partitioning; v1 Snapshot deserialization.
- `backend/tests/test_portfolio_import.py`: the fixture manifest also verifies the performance
  golden checksum.
- `backend/tests/test_agents.py`: Portfolio facts carry `finance-calculation-v2` and performance.
- `frontend/src/features/portfolio/PerformanceSection.test.tsx`: signed values and classes,
  coverage, missing cost basis, mixed-currency chart suppression, no usable price, and v1 Snapshots.
- `frontend/src/features/portfolio/PortfolioImport.test.tsx`: the analyzed Portfolio is marked in
  the saved list (`aria-current`, "Shown below") and named in the Snapshot context, and the mark
  moves when another Portfolio is analyzed.

Not run: Playwright browser journeys (require a running backend) and opt-in live model, live
provider, Qdrant, and Redis tests.

#### Security, privacy, and limitations

No new input, provider call, persistence location, or telemetry attribute is added. Cost basis
already passed through import validation; the new facts sent to the model contain the same class of
user portfolio data the Portfolio agent already received.

- Price return only: dividends, distributions, separately paid fees, taxes, and cash flows are
  excluded, and the figure is neither time-weighted nor money-weighted.
- One cost basis and acquisition date per Holding; lot-level basis is not modeled.
- Holding period is reported in days and is not a tax holding-period determination.
- History-based volatility, drawdown, and risk-adjusted return remain out of scope; they need
  per-holding history beyond the private-demo market request budget and a new ADR.

#### Unresolved decisions and next milestone

Whether to add history-based risk metrics, and under what request budget, is undecided. M10 and M11
remain independently permitted.
