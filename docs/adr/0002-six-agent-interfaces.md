---
status: accepted
---

# ADR-002: Six agent interfaces over shared deep modules

Expose six specialist agent interfaces and put retrieval, providers, validation, and financial calculations behind shared deep modules. Agents return a common structured AgentResult and may coordinate only through the graph. This concentrates arithmetic and data-quality rules in one test seam instead of reproducing them in prompts.
