---
status: accepted
---

# ADR-005: Evaluation-driven hybrid retrieval

Maintain a dense semantic baseline, support sparse retrieval and Reciprocal Rank Fusion, and enable them per query class or collection only when the fixed retrieval set shows value. Hybrid retrieval is a capability, not a requirement for every query. This controls latency and cost while preserving exact-term performance where it matters.
