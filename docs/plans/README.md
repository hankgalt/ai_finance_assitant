# Milestone plans

This directory contains the detailed, sequenced milestone plans for AI Finance Assistant. The
[implementation-plan index](../04_implementation_plan.md) owns shared delivery rules, milestone
ordering, dependencies, release sequencing, and stop conditions. Each file here owns the complete
specification and delivery history for one milestone.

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
- Milestone identifiers are permitted here because these files describe delivery sequencing and
  history. Implementation, test, contract, infrastructure, and generated-evidence paths remain
  capability-owned under [the repository layout](../repository_layout.md).
- Update a plan and its consumers together when a milestone changes a public interface, domain
  term, machine contract, evidence path, or hard-to-reverse decision.
- Preserve historical results. Add a dated follow-up when later maintenance changes paths or
  terminology rather than rewriting an earlier command result as though it happened originally.
- Follow the authority and conflict precedence in the [documentation index](../README.md).

## Plans

| Sequence | Milestone | Plan |
|---:|---|---|
| 000 | M0 | [Repository, development environment, and contracts](000_M0_repository_dev_environ_and_contracts.md) |
| 001 | M1 | [Persistent Qdrant and offline knowledge ingestion](001_M1_persistent_qdrant_and_offline_knowledge_ingestion.md) |
| 002 | M2 | [Deterministic financial calculation modules](002_M2_deterministic_financial_calculation_modules.md) |
| 003 | M2.1 | [Cost-basis unrealized performance](003_M2_1_cost_basis_unrealized_performance.md) |
| 004 | M3 | [External market and news integrations](004_M3_external_market_and_news_integrations.md) |
| 005 | M4 | [LangGraph orchestration and all six agents](005_M4_langgraph_orchestration_and_all_six_agents.md) |
| 006 | M4.1 | [Production LLM adapter and live-model qualification](006_M4_1_production_llm_adapter_and_live_model_qualification.md) |
| 007 | M5 | [FastAPI integration and persistence](007_M5_fastapi_integration_and_persistence.md) |
| 008 | M6 | [React product experiences](008_M6_react_product_experiences.md) |
| 009 | M6.1 | [Evidence-bound response cache and M8 preparation](009_M6_1_evidence_bound_response_cache_and_m8_preparation.md) |
| 010 | M7 | [Agent Execution Inspector](010_M7_agent_execution_inspector.md) |
| 011 | M8 | [Evaluation, security, observability, and reliability](011_M8_evaluation_security_observability_and_reliability.md) |
| 012 | M9 | [Documentation, coursework packaging, demonstration, and release](012_M9_product_documentation_coursework_packaging_demonstration_and_release.md) |
| 013 | M9.1 | [Product-oriented repository layout maintenance](013_M9_1_product_oriented_repository_layout_maintenance.md) |
| 014 | M10 | [Provider-independent bank and credit-card cash-flow import](014_M10_provider_independent_bank_and_credit_card_cash_flow_import.md) |
| 015 | M11 | [IAP-protected GCP private multi-user deployment](015_M11_iap_protected_gcp_private_multi_user_deployment.md) |
