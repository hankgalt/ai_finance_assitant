# Milestone plans

This file is the canonical repository-wide work-status dashboard for AI Finance Assistant. It owns
the current milestone selection, the next milestone, the next work item, and the summary status of
every adopted milestone. The [implementation-plan index](../04_implementation_plan.md) separately
owns shared delivery rules, milestone ordering, dependencies, release sequencing, and stop
conditions. Each sequenced file in this directory owns the complete specification and delivery
history for its listed milestone or consolidated parent/extension milestone group. Consolidation
does not merge milestone identities, status, dependencies, acceptance gates, or delivery records.

## Current repository work status

Status snapshot: 2026-12-04

- **Milestone in progress:** M12 — App Platform staging adoption. Slices 0 through 3 are complete on
  the protected integration branch at revision `6aa98b2`. Slice 4 is in progress on
  `feat/platform-application-attachments`. The operator reports that Candidate r20
  (`20261204T060026Z-c5044beb2d31-r20`) deployed and App Platform successfully registered/read back
  its complete generation. No owner was bootstrapped. Review then found that the prior
  `bootstrap-owner` Make target ran a local persistence CLI and could select SQLite even though the
  deployed Cloud SQL database is PSC-only. The correction replaces that seam with a dedicated
  Finance Cloud Run job, temporary Secret Manager challenge version, exact generation/transaction
  validation, and immutable bootstrap evidence. It changes both source and foundation posture, so
  r20 remains immutable registered history and cannot satisfy Candidate Qualification. Candidate
  r22 then reached foundation apply, where Cloud Run refused the owner-bootstrap job because its
  environment referenced Secret Manager `latest` before the operator-created temporary version
  existed. The current correction removes that apply-time dependency: Terraform supplies only a
  non-secret resource path and the dedicated job retrieves and integrity-checks the temporary
  version at execution. Candidate r23 then stopped before foundation apply because Terraform
  correctly marked the failed, never-executed r22 owner-bootstrap job tainted while Finance plan
  policy rejected every replacement indiscriminately. The bounded correction permits only that
  exact stable-identity, zero-execution tainted-job recovery and retains explicit saved-plan apply
  approval. Candidate r24 (`20261204T164159Z-9f68f2172eb2-r24`) subsequently reached successful
  App Platform registration and application-status readback. No owner was bootstrapped. Registration
  verification is a read-only Candidate-qualification check over durable App Platform-owned state;
  owner bootstrap independently uses the already imported Platform Integration Bundle and durable
  Finance database.
- The first r24 owner-bootstrap job execution failed before arming because its dedicated database
  role could not read `schema_migrations`, which the job must inspect before using the two mutable
  bootstrap tables. The correction adds that read-only grant to every future migration execution
  and provides an append-only, separately approved amendment for r24 without changing its
  Deployment Intent or rewriting its completed privilege evidence.
- **Current work item:** Complete M12 Slice 4 by deploying one exact clean pushed non-`main`
  revision as the owner-only credential-free staging Candidate, atomically registering `web` and
  `api`, and passing the route, identity, product, rollback, and evidence gate at
  `apps-staging.comfforts.com/finance_assistant`.
- **Immediate next step:** Merge and push the corrected owner-bootstrap privilege boundary. Then,
  for r24, run
  `make app-platform-registration-verify DEPLOYMENT_ID=<r24-id>
  APPS_PLATFORM_REPOSITORY=<absolute-checkout>` as Candidate qualification and independently run
  `make app-platform-owner-bootstrap-prerequisites DEPLOYMENT_ID=<r24-id>` and then
  `make bootstrap-owner DEPLOYMENT_ID=<r24-id>`, followed by the credential-free EVAL-21 product
  gate. Future deployment transactions install and prove the grant in their normal approved
  migration execution and skip the amendment task.
  App Platform must also expose its reviewed whole-generation rollback/restoration lifecycle
  through a supported operator interface; that evidence remains required for the final Slice 4
  gate.
- **Next implementation item:** M12 Slice 5 — against the same exact Candidate SHA, separately
  activate and qualify the owner-only live-provider profile, retain least-data provider evidence,
  and prove credential-free restoration before the revision may proceed toward `main`.
- **Following milestones:** M13 activates a separately qualified production environment after M12.
  M14 begins only after M13 completes, refreshes the preliminary former-project inventory, and may
  clean only a newly validated and separately approved exact manifest.
- **Independent planned work:** M10 remains planned and dependency-ready, but it is not the current
  milestone. Its first slice still begins by resolving Cash-flow import profiles and delivering the
  v1 contract/parser/fixture foundation.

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
| 016 | M12 | In progress — Slices 0–3 integrated; Slice 4 compatibility checkpoint complete and live Candidate gate in progress | **Current** | Deploy and qualify the exact pushed owner-only credential-free staging Candidate; Slice 5 then qualifies live providers on the same SHA. | [M12 plan](016_M12_app_platform_staging_adoption.md) |
| 017 | M13 | Planned — not implemented | After M12 | Separately qualify and activate App Platform production publication. | [M13 plan](017_M13_app_platform_production_activation.md) |
| 018 | M14 | Planned — not implemented; preliminary M12 inventory and draft manifest only | After M13 | Refresh all former-project and external state after M13, then compile and separately approve any exact cleanup manifest. | [M14 plan](018_M14_former_project_residual_audit_and_cleanup.md) |

## Adopted App Platform migration authority

PR-018, ADR-031 through ADR-035, M12 through M14, and EVAL-21 are the Finance-owned authority for
App Platform adoption. The [migration handoff](../integrations/app_platform_migration_handoff.md)
and [review plan](../integrations/app_platform_migration_implementation_plan.md) remain supporting
review inputs; they do not override the adopted documents. M12 Slice 3 separately authorizes only
the bounded, twice-confirmed project-bootstrap helper under its named gate; running it is optional
testing and not a Slice 3 exit requirement. Documentation alone authorizes no registration,
attachment deployment, DNS/OAuth mutation, production activation, cleanup, or deletion.
