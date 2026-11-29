---
status: accepted
---

# ADR-023: The initial release is a private demonstration release

Build and qualify the initial release with production-oriented interfaces, security boundaries, failure behavior, and evidence, but operate it only in a controlled local or private environment for the owner and approved viewers; it is not a public launch. A live demonstration may call approved providers only within an explicit entitlement-aware request budget, while a separately selected credential-free mode uses clearly labeled deterministic adapters and never silently mixes synthetic and live results. This makes the full feature set reproducibly demonstrable without implying public-production readiness; public deployment still requires ADR-019 hardening and approved commercial provider rights.
