---
status: accepted
---

# ADR-018: Imported, enriched, and calculated portfolio data stay separate

Keep user-imported portfolio records immutable as evidence, attach provider-enriched security reference records with provenance, and create time-specific calculated Portfolio Snapshots. This avoids silently rewriting user data, makes conflicts visible, and lets calculations be reproduced against an exact quote set. The tradeoff is explicit joining and lifecycle management across three record types.
