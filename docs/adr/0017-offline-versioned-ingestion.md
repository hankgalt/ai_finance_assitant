---
status: accepted
---

# ADR-017: Offline, versioned ingestion with explicit activation

Build knowledge collections in a separate ingestion workflow. Each document and chunk carries source/version hashes and model/schema identifiers; unchanged inputs are idempotent, changed documents are incrementally re-indexed, and embedding-model changes create a new collection version. A candidate becomes active only after validation and fixed-set retrieval evaluation, and the previous version remains available for rollback.
