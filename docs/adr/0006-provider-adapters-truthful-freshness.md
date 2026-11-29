---
status: accepted
---

# ADR-006: Provider adapters with truthful freshness

Define MarketDataProvider and NewsProvider ports at true external seams. Production adapters and deterministic fake adapters satisfy the same interfaces. Every result carries provenance and timing; bounded caching, quota handling, retry with jitter, and stale/unavailable outcomes are part of the interface. Provider selection and licensing remain open through M3.
