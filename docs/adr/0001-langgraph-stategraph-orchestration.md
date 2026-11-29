---
status: accepted
---

# ADR-001: LangGraph StateGraph for orchestration

Use a typed LangGraph StateGraph with an explicit router, conditional edges, specialist nodes, synthesis, and checkpointing. Intent selection is a schema-constrained decision made through the Run's fixed ModelAdapter; a deterministic scripted adapter is permitted only for credential-free tests and demonstrations. A lexical substring table is not routing authority. This provides inspectable workflows, bounded collaboration, and measured model/route events for the Inspector. A single opaque tool-calling agent and CrewAI were rejected because the six responsibilities and routing behavior must remain testable.
