---
status: accepted
---

# ADR-014: Versioned REST plus Server-Sent Events

Use versioned REST for ordinary operations and authoritative final state. Use Server-Sent Events for one-way conversational tokens and execution events where streaming improves the experience. Stable execution, event, Session, and Workflow identifiers plus per-run sequence enable correlation and reconnection. WebSockets remain unnecessary until bidirectional run control is approved.
