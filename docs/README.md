# AI Finance Assistant documentation

Version 3.19 | Repository work status: [milestone dashboard](plans/README.md) | 2026-11-29

This directory is the design authority for AI Finance Assistant. The product mission is to provide an intelligent, trustworthy, and accessible financial education and analysis platform for U.S. users and U.S. markets. The coursework capstone is an important release and evidence obligation, but it does not define the product's long-term identity.

## Related project authority

[`comfforts/apps-platform`](https://github.com/comfforts/apps-platform) is the canonical repository
for the separately governed App Platform. Its documentation and inactive Finance integration draft
are not Finance Assistant authority and do not alter the requirements, decisions, design, plans,
contracts, deployment status, or qualification evidence recorded here. Finance Application
Adoption requires a separately approved Finance-owned migration and release gate. For a migration
task, read the proposed [App Platform migration handoff](integrations/app_platform_migration_handoff.md)
after the current Finance authorities; it indexes the pinned draft, unresolved compatibility gaps,
Finance-owned asset/ownership inventory, teardown safety boundary, and future-chat prompt without
adopting them.

## Reading order and authority

1. [Requirements specification](01_requirements_specification.md) defines product capabilities, quality attributes, release scope, and planned enhancements.
2. [Architecture decision register](02_architecture_decision_records.md) records decision identifiers and lifecycle status; the [`adr/` directory guide](adr/README.md) defines ADR conventions and links to the individual records.
3. [System design](03_system_design.md) defines module interfaces, runtime flows, data contracts, six-agent responsibilities, and failure behavior.
4. The [`plans/` milestone dashboard](plans/README.md) is the source of truth for repository work
   status, the current and next milestone, and the next work item. The [implementation plan
   index](04_implementation_plan.md) separately defines shared delivery rules, dependency and
   release sequencing, and links to each detailed milestone plan.
5. [Evaluation strategy](05_evaluation_strategy.md) defines product release gates and coursework evidence.
6. [Coursework acceptance criteria](coursework_acceptance_criteria.md) preserves capstone and grading obligations separately from product requirements.
7. [Codex M0 starting prompt](06_codex_starting_prompt.md) preserves the foundation milestone's execution guardrails and stop conditions. The M0 outcome contract and actual delivery record are consolidated in the sequenced M0 plan.
8. [Domain glossary](../GLOSSARY.md) provides canonical product terminology.
9. [Repository layout](repository_layout.md) defines capability ownership for committed data,
   artifacts, machine contracts, tests, and cross-product release evidence.
10. [Qdrant representation-model and source-use research](research/knowledge/qdrant_representation_and_source_use.md) records the primary-source evidence used for knowledge-ingestion decisions; it is not itself an ADR.
11. [Finance and Tax corpus-expansion research](research/knowledge/corpus_expansion_sources.md) records the bounded source review and disabled-source decisions.
12. [IRS publication closure research](research/knowledge/irs_publications_2025.md) verifies the requested 2025 editions, applicability, source-use boundaries, and retrieval cases.
13. [Financial calculation policy](policies/financial_calculation.md) records the implemented precision, import, coverage, heuristic, and unrealized-performance rules for deterministic finance modules.
14. [Market and news provider candidate research](research/providers/market_and_news_provider_candidates.md) evaluates Tavily, Alpha Vantage, and yfinance against the provider seam; it is decision input, not an approved provider selection.
15. [Provider activation policy](policies/provider_activation.md) records the implemented adapters, endpoint policies, rights gate, quota budget, and safe fallback behavior.
16. [Observability and redaction policy](policies/observability_and_redaction.md) records the
    authoritative execution surfaces, bounded signal/attribute allow-lists, export-failure
    behavior, and prohibited data.
17. [Massive market-data adapter research](research/providers/massive_market_data.md) evaluates Massive's technical fit, current Basic-plan limits, and owner-only individual-plan rights using official sources.
18. [OpenAI model selection](research/models/openai_model_selection.md) records the approved private-demo model, data controls, limits, cost posture, and revisit triggers.
19. [Response-cache dependency and infrastructure research](research/response_cache/dependency_and_infrastructure.md) records the pinned Redis/RedisVL/encoder set, local security posture, licensing, and integration evidence.
20. [Managed-state service-selection research](research/deployment/managed_state_service_selection.md)
    records the primary-source service research behind the owner-approved deployment contract; the
    machine-readable contract, not the research alternatives, is the selected design authority.

Directory conventions and complete local indexes are maintained by the
[milestone-plan](plans/README.md), [policy](policies/README.md), [research](research/README.md), and
[evidence](evidence/README.md) guides.

Milestone specifications and their actual delivery records are consolidated in the sequenced files
under [docs/plans/](plans/). Use the [milestone dashboard](plans/README.md) to identify current and
next repository work, then use the [implementation plan index](04_implementation_plan.md) for
dependency and release sequencing. Each completed or qualified milestone retains its detailed
delivery record in its own plan.
Independent policies, research, reusable runbooks, machine contracts, and evidence artifacts remain
in their capability-owned documents and are linked from the relevant plan instead of being copied.

The runnable release documentation is indexed by the [private-demo release
bundle](release/README.md); independently inspectable M6–M9 evidence is indexed by the
[central evidence guide](evidence/README.md).

If documents conflict, use this precedence: product requirements, accepted ADRs, system design, implementation plan, evaluation strategy, then the M0 prompt. Coursework criteria remain mandatory for the coursework release even when they do not constrain later product architecture. Resolve source-rubric ambiguities in the coursework criteria rather than weakening product requirements.

## Scope labels

- **Initial release:** required for the first product and coursework release unless a requirement explicitly says otherwise.
- **Private demonstration release:** production-oriented initial release operated only for the owner and approved viewers in a controlled local or private environment; it is not a public launch.
- **Coursework release:** submission-specific deliverables and grading evidence. These are mandatory for submission even if they are not enduring product constraints.
- **Planned enhancement:** architecturally acknowledged work that is not part of the initial release.
- **Private multi-user deployment:** an internet-routable deployment protected by strong identity,
  an explicit allow-list, and per-Principal authorization; it is not anonymous public access. M11
  now implements the application-access boundary. Its first cloud objective is a revocable,
  owner-operated private-demo MVP at the documented URL, not a production-ready service. The MVP is
  first qualified for the owner-only `credential_free` posture; the workload, shared knowledge,
  runtime-key rotation, private edge, direct-origin controls, and final integrated product journeys
  have revision-scoped evidence. The separately approved owner-only OpenAI/Massive/Tavily posture
  is also qualified by a merged-main operator run and provider-owned revision-scoped evidence. It
  does not enable viewers, broaden provider rights, or establish production readiness.
- **Production hardening:** controls beyond the private-demo MVP that are required before claiming
  production readiness or broader availability, including tested backup/recovery, availability,
  capacity/SLO, alerting, and incident-response objectives. Proposed or documented controls are not
  represented as implemented.
- **Out of scope:** excluded unless separately approved.

All controls and capabilities in these documents are requirements or designs until supported by completion evidence from the implementation plan. Documentation must not describe an unimplemented control as operational.

## Traceability convention

Product requirements use PR and QR identifiers. Coursework criteria use CA identifiers. Decisions use ADR identifiers. Milestones use M0 through M11, with M4.1 and M6.1 as explicitly sequenced intermediate gates. M10 and M11 are independent post-release tracks. Evaluation cases use EV identifiers. The requirements specification contains the cross-document traceability matrix; the coursework document contains the source-to-product mapping.

