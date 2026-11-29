---
status: accepted
---

# ADR-025: Explicit Alpha Vantage or Massive live market-adapter selection

Add Massive as a second conditional implementation of the existing MarketDataProvider port while retaining Alpha Vantage. `AIFA_MARKET_DATA_PROVIDER` selects exactly one live market adapter before a workflow; a quota, entitlement, or availability failure never triggers automatic mid-workflow failover, so quote-set provenance and approved request budgets remain coherent. Massive uses ticker reference, previous-day aggregate, and raw daily aggregate endpoints with authorization-header credentials and a five-request-per-minute local bound. Its individual-plan data is allowed only for the subscribing owner's personal use under the current published terms; showing data to testers or other viewers requires approved Business/commercial rights. Credential-free mode remains the reproducible default, and a future public release still requires an account-specific commercial data-rights decision.
