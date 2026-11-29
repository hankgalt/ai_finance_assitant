---
status: accepted
---

# ADR-024: Conditional Alpha Vantage and Tavily adapters with a deterministic default

Implement Alpha Vantage as the initial live MarketDataProvider adapter for symbol search, end-of-day quotes, and raw daily history, and Tavily as the initial live NewsProvider discovery adapter for attributed links and bounded snippets. These adapters are production-shaped but remain disabled unless the exact account terms, market-data entitlement, display/cache rights, credentials, and per-workflow budgets are approved. Credential-free deterministic adapters are the default for development, CI, and demonstrations without approved live access. Provider mode is selected before a workflow; a readiness failure never changes a running workflow from live to synthetic. yfinance is excluded because its software license does not establish product rights to Yahoo Finance data. A future public release requires a new rights review and may replace either adapter without changing the application ports.
