---
status: accepted
---

# ADR-019: Security posture is deployment-mode explicit

The initial local demonstration may run without authentication only when bound and labeled as local. Session checks, minimization, redaction, deletion, and secure file parsing still apply. A public or multi-user deployment is not permitted until strong identity, per-resource authorization, protected persistence, enforced retention, monitoring, and deployment threat review are implemented and verified.
