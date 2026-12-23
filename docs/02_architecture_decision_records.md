# AI Finance Assistant — Architecture decision register

Version 2.9 | Status: 34 accepted decisions and two superseded decisions | 2026-12-21

This file is the canonical register for architecture decision identifiers and lifecycle status.
Decision bodies live in stable numbered files under [docs/adr/](adr/README.md). Accepted ADRs are
architectural constraints; Proposed ADRs require their named validation or approval. ADR status
records decision lifecycle, not whether implementation is complete, partial, or planned.

| ADR | Status | Decision |
|---|---|---|
| ADR-001 | Accepted | [LangGraph StateGraph for orchestration](adr/0001-langgraph-stategraph-orchestration.md) |
| ADR-002 | Accepted | [Six agent interfaces over shared deep modules](adr/0002-six-agent-interfaces.md) |
| ADR-003 | Accepted | [Durable conversation checkpoints with explicit deployment modes](adr/0003-durable-conversation-checkpoints.md) |
| ADR-004 | Superseded by ADR-016 | [FAISS local vector retrieval plus metadata catalog](adr/0004-faiss-local-vector-retrieval.md) |
| ADR-005 | Accepted | [Evaluation-driven hybrid retrieval](adr/0005-evaluation-driven-hybrid-retrieval.md) |
| ADR-006 | Accepted | [Provider adapters with truthful freshness](adr/0006-provider-adapters-truthful-freshness.md) |
| ADR-007 | Accepted | [React and FastAPI application architecture](adr/0007-react-fastapi-application-architecture.md) |
| ADR-008 | Accepted | [Configurable LLM adapter and no mandatory fine-tuning](adr/0008-configurable-llm-adapter.md) |
| ADR-009 | Accepted | [Deterministic finance modules are numerical authority](adr/0009-deterministic-finance-authority.md) |
| ADR-010 | Accepted | [Read-only MCP adapter after core product modules](adr/0010-read-only-mcp-adapter.md) |
| ADR-011 | Accepted | [Observability and evaluation are product features](adr/0011-observability-evaluation-product-features.md) |
| ADR-012 | Accepted | [External and retrieved content is untrusted data](adr/0012-external-retrieved-content-untrusted.md) |
| ADR-013 | Accepted | [React Flow Inspector renders measured execution](adr/0013-inspector-renders-measured-execution.md) |
| ADR-014 | Accepted | [Versioned REST plus Server-Sent Events](adr/0014-versioned-rest-sse.md) |
| ADR-015 | Accepted | [Recharts for financial charts and React Flow for traces](adr/0015-recharts-react-flow.md) |
| ADR-016 | Accepted | [Qdrant is the initial persistent vector database](adr/0016-qdrant-persistent-vector-database.md) |
| ADR-017 | Accepted | [Offline, versioned ingestion with explicit activation](adr/0017-offline-versioned-ingestion.md) |
| ADR-018 | Accepted | [Imported, enriched, and calculated portfolio data stay separate](adr/0018-separate-portfolio-data-layers.md) |
| ADR-019 | Accepted | [Security posture is deployment-mode explicit](adr/0019-deployment-mode-security-posture.md) |
| ADR-020 | Accepted | [Cash flow is a planned deterministic module, not a seventh agent](adr/0020-cash-flow-deterministic-module.md) |
| ADR-021 | Accepted | [Conservative M2 calculation and portfolio policy](adr/0021-conservative-calculation-policy.md) |
| ADR-022 | Accepted | [Cash-flow import is provider-independent](adr/0022-provider-independent-cash-flow-import.md) |
| ADR-023 | Accepted | [The initial release is a private demonstration release](adr/0023-private-demonstration-release.md) |
| ADR-024 | Accepted | [Conditional Alpha Vantage and Tavily adapters with a deterministic default](adr/0024-alpha-vantage-tavily-adapters.md) |
| ADR-025 | Accepted | [Explicit Alpha Vantage or Massive live market-adapter selection](adr/0025-explicit-live-market-adapter-selection.md) |
| ADR-026 | Accepted | [Two-tier durable provider cache with an owner-only retention exception](adr/0026-two-tier-durable-provider-cache.md) |
| ADR-027 | Accepted | [Archive before permanent Session deletion](adr/0027-archive-before-session-deletion.md) |
| ADR-028 | Accepted | [Evidence-bound Redis response cache](adr/0028-evidence-bound-response-cache.md) |
| ADR-029 | Accepted | [Product capabilities own durable repository assets](adr/0029-capability-owned-repository-assets.md) |
| ADR-030 | Superseded by ADR-031 for active external deployment; retained as M11 history | [IAP-protected GCP private multi-user deployment](adr/0030-iap-protected-gcp-deployment.md) |
| ADR-031 | Accepted | [Adopt App Platform shared edge with one complete attachment set](adr/0031-app-platform-shared-edge-adoption.md) |
| ADR-032 | Accepted; owner-bootstrap lifecycle superseded by ADR-034 | [Platform Identity authenticates; Finance Principals authorize](adr/0032-platform-identity-finance-authorization.md) |
| ADR-033 | Accepted | [Provision greenfield Finance Application State](adr/0033-greenfield-finance-application-state.md) |
| ADR-034 | Accepted | [Bootstrap the initial owner through an operator-armed Platform login](adr/0034-explicit-operator-owner-bootstrap.md) |
| ADR-035 | Accepted | [Use a Finance-owned Cloud SQL Private Service Connect endpoint](adr/0035-finance-owned-cloud-sql-private-service-connect.md) |
| ADR-036 | Accepted | [Separate live-provider capability, deployment profile, and application release](adr/0036-separate-environment-capability-from-application-release.md) |

## Decision register still open

The following are not silently decided by these records: the exact M12 destination project and
billing inputs; fresh Qdrant destination; exact platform
contract, generation, and qualification digests; minimum predecessor retention; accepted
detachment evidence; post-MVP backup/recovery, availability, capacity, and production operations;
commercial market-data rights for later Finance Principals; and initial institution-specific
Cash-flow import profiles. Authoritative coursework rubric interpretations remained externally
unconfirmed when M9 closed and are preserved only as historical release evidence.

M1 resolved the initial representation and ranking experiment; ADR-021 resolves initial
multi-currency behavior, short positions, and the diversification heuristic; ADR-022 resolves that
cash-flow import does not depend on a provider; ADR-023 resolves the initial private demonstration
posture; ADRs 024–026 resolve provider adapters and private-demo cache policy without granting shared
market-data rights; ADR-027 resolves the local Session lifecycle without approving indefinite
retention; ADR-028 resolves only the bounded private-demo response-cache policy; and ADR-029 makes
capability ownership durable. ADR-030 records the qualified former IAP deployment. ADRs 031–033
replace it only as the active deployment direction and resolve the App Platform ownership,
identity/authorization, attachment-set, and greenfield-state boundaries. ADR-034 replaces only the
request-driven portion of ADR-032's owner-bootstrap lifecycle with an operator-armed,
browser-authenticated ceremony after candidate route activation and before Candidate Qualification.
ADR-035 resolves the M12 Cloud SQL connectivity decision as a Finance-owned manual Private Service
Connect endpoint and private DNS zone bound to the exact bundle network, without accepting live
cross-project permission or connectivity as already qualified.
ADR-036 resolves staging source succession, the one-time credential-free baseline, durable
live-provider capability, deployment-profile resolution, production-only exact-runtime activation,
and the future market-data-only Feature Entitlement boundary.
M12, M13, M13.1, and M14 retain separate staging, production, lifecycle, and cleanup gates. M12
completion gates M13 and independently makes M14 dependency-ready; M13 completion gates M13.1.
M13.1 owns App Platform whole-generation rollback/restoration qualification separately from
Application Release qualification. M14 independently owns the former-project audit and possible
cleanup; neither M13 nor M13.1 gates or authorizes it. Remaining decisions require evidence in
their owning capability and milestone acceptance gate.
