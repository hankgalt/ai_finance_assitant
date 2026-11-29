# M10 — Provider-independent bank and credit-card cash-flow import

Sequence: `014`

Status: **Planned — not implemented**

M2 delivered only the types-only `CashFlowAnalysisService` and `CashFlowSummary` seam needed to
avoid later Goal Planning rework. M10 has delivered no cash-flow import parser, analysis service,
authorized persistence or REST resource, React experience, or end-user cash-flow capability.
Completion requires every acceptance gate and the consolidated delivery record defined below.

[Implementation plan index](../04_implementation_plan.md) · Previous: [M9.1](012_M9_product_documentation_coursework_packaging_demonstration_and_release.md#m9-1-product-oriented-repository-layout-maintenance) · Next: [M11](015_M11_iap_protected_gcp_private_multi_user_deployment.md)

**Deliverables**

- Versioned `CashFlowImport` interface with safe UTF-8 JSON and CSV parsers for user-exported bank and credit-card transactions; no financial-data provider or live account connection is required.
- Canonical JSON schema plus versioned Cash-flow import profiles that map supported CSV headers, date/amount conventions, debit/credit signs, and source categories into the M2 transaction contracts.
- Deterministic CashFlowAnalysisService implementation for normalization, versioned categorization with user overrides, recurring-expense candidates, monthly/category income and spending, surplus, trends, coverage, and warnings.
- Authorized cross-import reconciliation for duplicates, transfers, and credit-card payments so internal money movement is excluded from spending exactly once, with ambiguous matches left unresolved.
- Versioned REST resources, durable authorized storage, idempotent imports, retention/deletion behavior, and a React import/review/correction experience with accessible summaries.
- Minimized CashFlowSummary access for Goal Planning by identifier; raw rows and descriptions remain outside general LangGraph state, prompts, RunEvents, logs, metrics, and external traces.
- Deterministic fake data and versioned valid/adversarial JSON and CSV fixtures. A future provider adapter may target the same canonical interface but is not an M10 dependency or acceptance requirement.

**Dependencies:** M2 cash-flow contracts plus M5 authorization/persistence/API patterns and the M6 UI foundation. M10 is scheduled after the M9 initial/coursework release and has no dependency on M3 market/news providers or a banking-data provider.

**Acceptance:** Equivalent CSV and JSON inputs produce the same canonical transactions and summaries without network access or paid credentials; unsupported or ambiguous mappings require user review rather than guessed fields; transfers and card payments are not double-counted; category overrides and unresolved matches remain reproducible; mixed currencies are not silently combined; import bytes follow the documented cleanup policy; authorized restart and cascade deletion behavior passes; Goal Planning receives only an authorized minimized summary; no seventh agent is introduced.

**Tests:** Parser schema and mapping-profile contracts; CSV/JSON equivalence; malformed encoding/shape, formula-like cells, size/row/column limits, date/amount/sign conventions, duplicate/idempotent imports, deterministic categorization and overrides, recurring detection, transfer/card-payment reconciliation and ambiguity, multi-account/currency coverage, restart/isolation/deletion, REST/OpenAPI contracts, browser import-correction/accessibility journeys, and log/trace/prompt redaction canaries.

**Evidence:** Cash-flow import and calculation policy versions, profile registry, canonical schema, valid/adversarial fixture manifest, hand-worked reconciliation goldens, API and lifecycle reports, test/coverage results, UI evidence, privacy data-flow review, redaction report, limitations, and a consolidated delivery record added to this plan when M10 is completed.

## Supporting authorities and evidence

- [Requirements specification](../01_requirements_specification.md)
- [System design](../03_system_design.md)
- [Canonical glossary](../../GLOSSARY.md)
- No consolidated delivery record exists because M10 remains planned. Update the status above only
  after every acceptance gate passes and the required delivery record is added to this plan.
