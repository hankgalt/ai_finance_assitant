# Milestone plans

This file is the canonical repository-wide work-status dashboard for AI Finance Assistant. It owns
the current milestone selection, the next milestone, the next work item, and the summary status of
every adopted milestone. The [implementation-plan index](../04_implementation_plan.md) separately
owns shared delivery rules, milestone ordering, dependencies, release sequencing, and stop
conditions. Each sequenced file in this directory owns the complete specification and delivery
history for its listed milestone or consolidated parent/extension milestone group. Consolidation
does not merge milestone identities, status, dependencies, acceptance gates, or delivery records.

## Current repository work status

Status snapshot: 2026-11-29

- **Milestone in progress:** None. No adopted milestone currently has implementation work recorded
  as started.
- **Next milestone:** M10 — Provider-independent bank and credit-card cash-flow import. Its
  dependencies are satisfied, but the milestone is planned and not implemented.
- **Next work item:** Resolve the initial Cash-flow import-profile scope, then deliver the first M10
  contract-and-parser slice: `CashFlowImport` v1, its canonical JSON schema, a versioned profile
  registry, bounded UTF-8 JSON/CSV parsing, and valid/adversarial equivalence fixtures.
- **Entry decision:** Initial institution-specific profiles remain open. The first M10 change must
  either select reviewed profiles and fixtures or explicitly scope v1 to generic synthetic bank and
  credit-card profiles; parser behavior must not guess unsupported mappings.
- **Not current work:** The proposed App Platform adoption identifiers PR-018, ADR-031, M12, and
  EVAL-21 are inactive reservations. They are not an adopted milestone or authorized implementation
  work.

## Status meanings

- **Complete:** The milestone acceptance gates passed and its consolidated delivery record is in
  the detailed plan.
- **Qualified:** The plan records evidence for its explicitly bounded accepted outcome; the label
  does not imply separately gated hardening or broader availability.
- **In progress:** An adopted milestone has started but has not passed all acceptance gates.
- **Planned — not implemented:** The milestone is adopted and sequenced, but no implementation
  delivery record exists.
- **Next:** Repository work should begin here when no adopted milestone is in progress.
- **Inactive proposal:** Candidate future work that has not been adopted into repository authority
  and must not be implemented from its proposal alone.

## Document contract

Every milestone plan records:

- deliverables and explicit exclusions;
- dependencies and unresolved entry gates;
- observable acceptance criteria and tests;
- evidence requirements and supporting authorities;
- a consolidated delivery record after completion, including actual commands, results, failures,
  skips, security/privacy impact, limitations, and the next permitted work.

A planned milestone must not contain invented completion evidence. A completed milestone keeps its
delivery record in the same file rather than creating a separate milestone report. Current product
policies, research, machine contracts, and evidence artifacts remain in their capability-owned
locations and are linked rather than copied.

## Naming and maintenance

- Three-digit prefixes provide a stable presentation order. The dependency graph in the
  implementation-plan index remains authoritative when execution order differs.
- A completed `.1` extension may share its parent's sequenced file when the dashboard links directly
  to a stable section anchor and both milestone records remain complete. Keep the historical
  sequence rows and identifiers; do not renumber later files to close filename gaps.
- Update this dashboard and the owning milestone plan in the same change whenever a milestone
  starts, completes, becomes blocked, or changes its next permitted work. Do not maintain a
  competing repository-wide status table elsewhere.
- Milestone identifiers are permitted here because these files describe delivery sequencing and
  history. Implementation, test, contract, infrastructure, and generated-evidence paths remain
  capability-owned under [the repository layout](../repository_layout.md).
- Update a plan and its consumers together when a milestone changes a public interface, domain
  term, machine contract, evidence path, or hard-to-reverse decision.
- Preserve historical results. Add a dated follow-up when later maintenance changes paths or
  terminology rather than rewriting an earlier command result as though it happened originally.
- Follow the authority and conflict precedence in the [documentation index](../README.md).

## Milestone dashboard

| Sequence | Milestone | Delivery status | Work position | Brief scope and next action | Detailed plan |
|---:|---|---|---|---|---|
| 000 | M0 | Complete | Closed | Repository, development environment, and contracts. | [M0 plan](000_M0_repository_dev_environ_and_contracts.md) |
| 001 | M1 | Complete | Closed | Persistent Qdrant and offline knowledge ingestion. | [M1 plan](001_M1_persistent_qdrant_and_offline_knowledge_ingestion.md) |
| 002 | M2 | Complete | Closed | Deterministic financial calculation modules and the types-only cash-flow seam. | [M2 plan](002_M2_deterministic_financial_calculation_modules.md) |
| 003 | M2.1 | Complete | Closed | Cost-basis unrealized performance. | [M2.1 plan](002_M2_deterministic_financial_calculation_modules.md#m2-1-cost-basis-unrealized-performance) |
| 004 | M3 | Complete | Closed | External market and news integrations. | [M3 plan](004_M3_external_market_and_news_integrations.md) |
| 005 | M4 | Complete | Closed | LangGraph orchestration and all six agents. | [M4 plan](005_M4_langgraph_orchestration_and_all_six_agents.md) |
| 006 | M4.1 | Complete | Closed | Production LLM adapter and live-model qualification. | [M4.1 plan](006_M4_1_production_llm_adapter_and_live_model_qualification.md) |
| 007 | M5 | Complete | Closed | FastAPI integration and persistence. | [M5 plan](007_M5_fastapi_integration_and_persistence.md) |
| 008 | M6 | Complete | Closed | React product experiences. | [M6 plan](008_M6_react_product_experiences.md) |
| 009 | M6.1 | Complete | Closed | Evidence-bound response cache and M8 preparation. | [M6.1 plan](009_M6_1_evidence_bound_response_cache_and_m8_preparation.md) |
| 010 | M7 | Complete | Closed | Agent Execution Inspector. | [M7 plan](010_M7_agent_execution_inspector.md) |
| 011 | M8 | Complete | Closed | Evaluation, security, observability, and reliability. | [M8 plan](011_M8_evaluation_security_observability_and_reliability.md) |
| 012 | M9 | Complete | Closed | Product documentation, coursework packaging, demonstration, and release. | [M9 plan](012_M9_product_documentation_coursework_packaging_demonstration_and_release.md) |
| 013 | M9.1 | Complete | Closed | Product-oriented repository-layout maintenance. | [M9.1 plan](012_M9_product_documentation_coursework_packaging_demonstration_and_release.md#m9-1-product-oriented-repository-layout-maintenance) |
| 014 | M10 | Planned — not implemented | **Next** | Provider-independent bank and credit-card cash-flow import. Resolve initial profiles, then deliver the v1 contract/parser/fixture foundation. | [M10 plan](014_M10_provider_independent_bank_and_credit_card_cash_flow_import.md) |
| 015 | M11 | Qualified — credential-free MVP and owner-only live-provider posture | No active work | IAP-protected GCP private deployment. Production hardening and broader availability remain separately gated. | [M11 plan](015_M11_iap_protected_gcp_private_multi_user_deployment.md) |

## Inactive proposals

The [App Platform migration implementation plan](../integrations/app_platform_migration_implementation_plan.md)
reserves PR-018, ADR-031, M12, and EVAL-21 for a possible Finance-owned adoption. Its status is
**inactive proposal**: it authorizes no implementation, project creation, registration, cloud or
DNS mutation, residual-resource cleanup, or production activation. If adopted, its authority slice
must first update the requirements, ADR register, system design, implementation sequencing,
evaluation strategy, and this dashboard together.
