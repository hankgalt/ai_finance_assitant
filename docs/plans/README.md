# Milestone plans

This file is the canonical repository-wide work-status dashboard for AI Finance Assistant. It owns
the current milestone selection, the next milestone, the next work item, and the summary status of
every adopted milestone. The [implementation-plan index](../04_implementation_plan.md) separately
owns shared delivery rules, milestone ordering, dependencies, release sequencing, and stop
conditions. Each sequenced file in this directory owns the complete specification and delivery
history for its listed milestone or consolidated parent/extension milestone group. Consolidation
does not merge milestone identities, status, dependencies, acceptance gates, or delivery records.

## Current repository work status

Status snapshot: 2026-12-05

- **Milestone in progress:** M12 — App Platform staging adoption. M12-W0 through M12-W4 are
  complete; M12-W5 is current. Candidate r35
  (`20261205T070416Z-ab52a1bfca82-r35`, source
  `ab52a1bfca82e6119ca3ecac3f9654f9431e5677`) passed the owner-only credential-free staging gate
  against App Platform generation 30 (`app-platform-edge-g30-a4eac891e397`). Its immutable result
  records all 14 registration, attachment, identity, origin-denial, credential-free runtime,
  knowledge/schema, owner, routing, product, accessibility, cleanup, and evidence outcomes as
  passed, with no failures, warnings, or skips. The latest standalone `bootstrap-owner` observation
  reread the original active owner and consumed bootstrap singleton unchanged, removed the
  temporary IAM database user, and left the Cloud SQL Data API disabled.
- **Current work item:** Complete M12-W5 by implementing ADR-036's explicit operational state
  machine. Separate Environment Foundation, Live Provider Capability, Deployment Environment
  Profile, and Application Release; give every transition one shared implementation, immutable
  input/output graph, live-readback contract, idempotent replay/recovery behavior, and successor
  semantics. Preserve the App Platform handoff and standalone owner-bootstrap boundaries. After
  deterministic verification, deploy, register, verify, and qualify one successor owner-only
  credential-free staging Candidate through the aligned interfaces. Do not install or call live
  providers or rerun owner bootstrap.
- **Immediate next step:** Specify and deterministically test the transition matrix and canonical
  read-only state inspector, then make aggregate and granular operator entry points delegate to the
  shared transition implementations. Implement deterministic profile resolution and validate the
  complete credential-free/live mode matrix. Use synthetic failure injection for partial execution,
  stale readback, retry, cleanup, profile transitions, successor release, owner-only access denial,
  and evidence non-inheritance; do not rewrite r35 records or qualification evidence. Then select
  one exact pushed non-`main` successor, execute the aligned credential-free preparation and manual
  handoff, verify its active registration and retained owner, and pass Candidate qualification.
- **Next implementation item:** M12-W6 — after operational-contract alignment, install and
  qualify the durable Live Provider Capability and one owner-only live-enabled staging Candidate
  from a successful registered and validated credential-free predecessor Application Release.
  Leave the capability active and `live` selected as the desired staging profile. A later profile
  change is an explicit successor deployment, never automatic fallback. A dirty staging run may
  execute diagnostically but must persist no qualification result.
- **Following M12 item:** M12-W7 runs one live-enabled staging Release Qualification, beginning
  with the required whole-generation rollback/restoration interface and evidence contract and
  proving rollback between live-enabled generations. M13 separately qualifies and activates an
  exact live-enabled production release.
- **Following milestones:** M13 activates a separately qualified production environment after M12.
  M14 begins only after M13 completes, refreshes the preliminary former-project inventory, and may
  clean only a newly validated and separately approved exact manifest.
- **Independent planned work:** M10 remains planned and dependency-ready, but it is not the current
  milestone. Its first work item still begins by resolving Cash-flow import profiles and delivering
  the v1 contract/parser/fixture foundation.

## Status meanings

- **Complete:** The milestone acceptance gates passed and its consolidated delivery record is in
  the detailed plan.
- **Qualified:** The plan records evidence for its explicitly bounded accepted outcome; the label
  does not imply separately gated hardening or broader availability.
- **In progress:** An adopted milestone has started but has not passed all acceptance gates.
- **Planned — not implemented:** The milestone is adopted and sequenced, but no implementation
  delivery record exists.
- **Next:** Repository work should begin here when no adopted milestone is in progress.
- **Supporting review:** Analysis retained as design input after its decisions have been adopted or
  superseded by current requirements, ADRs, design, plans, and evaluation gates.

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
- A Milestone Work Item uses the milestone-scoped `M<n>-W<n>` form, such as `M12-W5`. Use “work
  item” in prose and the full identifier in cross-document references. Work-item identifiers are
  planning metadata and must not be embedded in reusable machine transitions, contracts, operator
  records, or evidence identities. Preserve superseded terminology only in immutable historical
  evidence, quoted external source language, and completed older milestone records.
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
| 014 | M10 | Planned — not implemented | Independent backlog | Provider-independent bank and credit-card cash-flow import. Resolve initial profiles, then deliver the v1 contract/parser/fixture foundation. | [M10 plan](014_M10_provider_independent_bank_and_credit_card_cash_flow_import.md) |
| 015 | M11 | Qualified — credential-free MVP and owner-only live-provider posture | No active work | IAP-protected GCP private deployment. Production hardening and broader availability remain separately gated. | [M11 plan](015_M11_iap_protected_gcp_private_multi_user_deployment.md) |
| 016 | M12 | In progress — M12-W0 through M12-W4 complete; M12-W5 current | **Current** | Candidate r35 passed the initial credential-free gate; align the operational state machine and qualify a credential-free successor before durable live-provider capability installation. | [M12 plan](016_M12_app_platform_staging_adoption.md) |
| 017 | M13 | Planned — not implemented | After M12 | Separately qualify and activate App Platform production publication. | [M13 plan](017_M13_app_platform_production_activation.md) |
| 018 | M14 | Planned — not implemented; preliminary M12 inventory and draft manifest only | After M13 | Refresh all former-project and external state after M13, then compile and separately approve any exact cleanup manifest. | [M14 plan](018_M14_former_project_residual_audit_and_cleanup.md) |

## Adopted App Platform migration authority

PR-018, ADR-031 through ADR-036, M12 through M14, and EVAL-21 are the Finance-owned authority for
App Platform adoption. The [migration handoff](../integrations/app_platform_migration_handoff.md)
and [review plan](../integrations/app_platform_migration_implementation_plan.md) remain supporting
review inputs; they do not override the adopted documents. M12-W3 separately authorizes only
the bounded, twice-confirmed project-bootstrap helper under its named gate; running it is optional
testing and not an M12-W3 exit requirement. Documentation alone authorizes no registration,
attachment deployment, DNS/OAuth mutation, production activation, cleanup, or deletion.
