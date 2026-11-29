---
status: accepted
---

# ADR-026: Two-tier durable provider cache with an owner-only retention exception

Add a bounded in-memory front cache and a SQLite-backed cache of normalized historical daily bars behind one application-owned persistence port. Persist bars and successful coverage windows by provider, canonical instrument, one-day interval, trading date, currency, adjustment basis, schema version, and cache-policy version; satisfy ranges from valid stored coverage, fetch only gaps and the configured recent refresh window, and never silently merge observations from different keys. Application migrations are transactional and versioned. SQLite uses WAL, foreign keys, a busy timeout, and keyed in-process request coalescing; this is a local/private-demo concurrency decision, not a distributed-lock design.

The initial policy bounds the exact-request memory tier to 128 entries for five minutes, retains eligible normalized historical bars for at most 3,650 days, treats the latest seven calendar days as a refresh tail, and revalidates that tail after six hours. Provider-specific configuration may shorten those bounds but not extend them silently. Administrative purge can scope deletion by provider and records the affected count. Current quotes and news retain their existing short in-memory endpoint lifecycles.

Stored values remain derived provider data with original market/retrieval timestamps and rights metadata, not an authoritative market-data warehouse. Raw payloads, credentials, news bodies, and user/portfolio context are excluded. Synthetic fixture data may use the durable cache without a rights exception. Live data whose retention permission is unverified requires an explicit owner-only local risk-acceptance setting; the setting and rows carry that label. It is not evidence of contractual permission and makes shared-demo and public-deployment readiness fail until an approved retention/display-rights review changes the status.
