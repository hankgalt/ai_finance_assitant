---
status: accepted
---

# ADR-010: Read-only MCP adapter after core product modules

For the completed coursework release, expose approved education, quote, portfolio-analysis, and
goal-projection interfaces through a read-only MCP adapter backed by the same modules as FastAPI.
It cannot bypass validation, authorization, provenance, or secret handling. M9 resolved the
ambiguous rubric status conservatively for that release; the interpretation is preserved in the
historical coursework baseline and is not a current work gate.

M9 validated the decision with official-SDK in-memory and external stdio clients, bounded schemas,
read-only/non-destructive annotations, deterministic shared-module results, provider provenance, and
an explicit absence of persistence, administration, credential, Session, deletion, and trade tools.
