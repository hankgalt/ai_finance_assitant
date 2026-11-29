---
status: accepted
---

# ADR-022: Cash-flow import is provider-independent

Implement the planned cash-flow capability first through versioned user-controlled JSON and CSV imports plus Cash-flow import profiles that map source-specific columns and conventions to canonical transactions. A financial-data provider or live bank connection may later be an optional adapter to the same canonical seam, but it is not a dependency or acceptance requirement. This preserves local reproducibility, avoids making personal analysis contingent on credentials, commercial terms, or account aggregation, and keeps the security scope bounded; the tradeoff is explicit mapping review and user-managed exports.
