---
status: accepted
---

# ADR-027: Archive before permanent Session deletion

Treat clearing the Active Session as an `active → archived` transition that preserves its owned artifacts and checkpoint as read-only history and opens a new Active Session. Permanent deletion is a separate, explicitly confirmed action available only for an Archived Session; it cascades owned artifacts and removes the checkpoint thread. Archived Sessions remain subject to the configured retention expiry. This preserves useful history and makes irreversible deletion unambiguous, at the cost of a schema migration and a two-step lifecycle instead of immediate deletion.
