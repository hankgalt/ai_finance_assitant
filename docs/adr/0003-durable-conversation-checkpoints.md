---
status: accepted
---

# ADR-003: Durable conversation checkpoints with explicit deployment modes

Key checkpoints by Session and Workflow version. Automated unit tests may use an in-memory adapter. The private local demonstration uses the official LangGraph SQLite saver in the same local database as the versioned application schema, with a dedicated connection, WAL, foreign keys, a busy timeout, and strict checkpoint deserialization. React state is not the source of truth. This synchronous store is appropriate only for the bounded local/private demonstration; a public deployment still requires an access-controlled managed store selected through a new decision and migration plan.
