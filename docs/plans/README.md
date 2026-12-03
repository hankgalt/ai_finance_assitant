# Milestone plans

This file is the canonical repository-wide work-status dashboard for AI Finance Assistant. It owns
the current milestone selection, the next milestone, the next work item, and the summary status of
every adopted milestone. The [implementation-plan index](../04_implementation_plan.md) separately
owns shared delivery rules, milestone ordering, dependencies, release sequencing, and stop
conditions. Each sequenced file in this directory owns the complete specification and delivery
history for its listed milestone or consolidated parent/extension milestone group. Consolidation
does not merge milestone identities, status, dependencies, acceptance gates, or delivery records.

## Current repository work status

Status snapshot: 2026-12-03

- **Milestone in progress:** M12 — App Platform staging adoption. Slices 0 through 3 are complete on
  the protected integration branch at revision `6aa98b2`. Slice 4 is in progress on
  `feat/platform-application-attachments`. Pushed implementation checkpoints include the
  qualification-aware bundle and handoff flow plus the exact-source image Make interface. A private
  Candidate transaction has applied bootstrap, delivery, and foundation and completed exact-image
  and knowledge qualification. Its first migration execution failed before attachments; review
  then found that M12 had no step to initialize the required base PostgreSQL grants, the
  high-confidence repository-side cause. Successors `f4c0a46` and `2461cb6` established direct
  IAM-authenticated database verification as the authorization gate. Successor `c65e1fc` reached
  the reviewed grant policy, where full service-account emails disagreed with the suffix-trimmed
  PostgreSQL IAM role names and Cloud SQL returned an embedded failure despite a zero process exit.
  Cleanup still removed the temporary identity and Data API access. The current correction aligns
  role derivation, treats embedded provider status as failure, and adds exact-snapshot `dirty`
  staging transactions for non-qualifying operator-flow testing without repeated commits. Dirty
  now correctly denotes staging test authority rather than Git status: it accepts any branch with
  clean or modified local source and does not require publication for preflight or intent. No
  target, registration, active route, owner bootstrap, or Candidate evidence exists yet.
- **Current work item:** Complete M12 Slice 4 by deploying one exact clean pushed non-`main`
  revision as the owner-only credential-free staging Candidate, atomically registering `web` and
  `api`, and passing the route, identity, product, rollback, and evidence gate at
  `apps-staging.comfforts.com/finance_assistant`.
- **Immediate next step:** Review the current correction, then use an immutable staging-only
  `QUALIFICATION_KIND=dirty` transaction to exercise and, if necessary, refine the corrected
  database-privilege and migration operator flow against an exact clean or modified local source
  snapshot from the current branch. A dirty
  transaction is testing only: it cannot qualify a Candidate or Release, satisfy the Release
  predecessor, or include uncommitted runtime changes in published images. After the flow is
  proven, commit, push, pass protected checks, and create a new clean Candidate transaction for
  that exact revision. The failed `20c439e` migration and the cleaned-up `f4c0a46`, `2461cb6`, and
  `c65e1fc` privilege operations remain immutable history. Reconcile the new Candidate's foundation
  stages, repeat fresh knowledge qualification, establish and clean up base-grant capability, and
  run `app-platform-migrate`; continue only after the exact schema-v6 success readback. The full delivery sequence is Platform
  project connection/bundle → immutable intent → intent-bound source-image workflow → `bootstrap`
  → `delivery` → provenance-verified Artifact Registry publication → `foundation` → fresh
  knowledge → database privileges/cleanup → migration → `attachments` →
  complete handoff/registration → owner bootstrap and credential-free EVAL-21. App Platform must
  also expose its reviewed whole-generation rollback/restoration lifecycle through a supported
  operator interface; its current `main` Make/CLI surface does not yet emit the evidence required
  for the final Slice 4 gate.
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
