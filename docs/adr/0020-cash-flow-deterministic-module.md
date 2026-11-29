---
status: accepted
---

# ADR-020: Cash flow is a planned deterministic module, not a seventh agent

Reserve a CashFlowAnalysisService interface for normalized transaction imports, categorization, reconciliation, summaries, surplus, and trends. Goal Planning can later consume an authorized summary through this seam; raw transactions stay outside unrelated agent state. This preserves the six-agent model and makes future bank and card support possible without putting reconciliation arithmetic in an LLM.

Implementation tracking: this record's accepted status establishes an architectural constraint; it
does not indicate implementation delivery. Delivery state is tracked by
[M2](../plans/002_M2_deterministic_financial_calculation_modules.md) and
[M10](../plans/014_M10_provider_independent_bank_and_credit_card_cash_flow_import.md).
