# Milestone plans

This file is the canonical repository-wide work-status dashboard for AI Finance Assistant. It owns
the current milestone selection, the next milestone, the next work item, and the summary status of
every adopted milestone. The [implementation-plan index](../04_implementation_plan.md) separately
owns shared delivery rules, milestone ordering, dependencies, release sequencing, and stop
conditions. Each sequenced file in this directory owns the complete specification and delivery
history for its listed milestone or consolidated parent/extension milestone group. A milestone may
delegate one active Work-Item's detailed implementation order and phase status to a single
file under `work-items/` when the milestone links that file as the sole implementation-plan
authority. Consolidation or delegation does not merge milestone identities, status, dependencies,
acceptance gates, or delivery records.

## Current repository work status

Status snapshot: 2026-12-07

- **Milestone in progress:** M12 — App Platform staging adoption. Work-Items M12-W0 through M12-W5
  are complete; M12-W6 is current. Candidate r35
  (`20261205T070416Z-ab52a1bfca82-r35`, source
  `ab52a1bfca82e6119ca3ecac3f9654f9431e5677`) passed the owner-only credential-free staging gate
  against App Platform generation 30 (`app-platform-edge-g30-a4eac891e397`). Its immutable result
  records all 14 registration, attachment, identity, origin-denial, credential-free runtime,
  knowledge/schema, owner, routing, product, accessibility, cleanup, and evidence outcomes as
  passed, with no failures, warnings, or skips. The latest standalone `bootstrap-owner` observation
  reread the original active owner and consumed bootstrap singleton unchanged, removed the
  temporary IAM database user, and left the Cloud SQL Data API disabled. Candidate r42
  (`20261208T012152Z-8b6a26586457-r42`, source
  `8b6a2658645700f6825c9b744464c1c71c3db680`) then passed the owner-only live-provider staging
  gate against the same active generation. Its immutable result records all 20 source,
  registration, attachment, identity, origin-denial, capability, provider, privacy,
  knowledge/schema, routing, product, accessibility, and cleanup outcomes as passed with no
  failures, warnings, or skips. Live remains the desired staging profile.
- **Current Work-Item:** M12-W6 — the qualified live-provider changes and successor deployment
  manifests have passed the protected integration workflow and merged to Finance `main`. The exact
  live-enabled Finance `main` revision must still pass one staging Release; it inherits no r42
  qualification. App Platform whole-generation rollback/restoration qualification is a separate
  M14 gate, not an M12-W6 prerequisite. Finance preflight, intent, deployment, registration, and
  validation support `release`, but the current `app-platform-candidate-qualify` operator and its
  result contract intentionally accept only `candidate|dirty`; no Finance Release-result producer
  exists yet.
- **Immediate next step:** Implement and deterministically test the M12-W6 owner-only live Release
  qualification operator and its distinct immutable result without App Platform generation
  mutation. Also merge the r42-tested App Platform operator fixes from
  `docs/edge-hardening-backlog` (`a2b789ad52db18caf034db569e88cae36c20e824`) into App Platform
  `main`. Then select clean current `main` revisions in both repositories, create and register the
  Finance live Release transaction, and run the new Finance gate. No Accepted Source staging
  qualification has run yet. The App Platform fixes remain Release-relevant because they correct
  target-audience readback and the required project IAM grant, independently of the deferred
  rollback exercise.
- **Next milestone:** M13 — after M12-W6 completes M12, activate and separately qualify App Platform
  production.
- **Following milestone:** M14 begins only after M13 completes, separately qualifies App Platform
  whole-generation rollback/restoration, refreshes the preliminary former-project inventory, and
  may clean only a newly validated and separately approved exact manifest.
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

An active Work-Item file under `work-items/` may own only the detailed phase order, phase status,
operational dependencies, and Work-Item exit gate delegated by its parent milestone. The
parent milestone continues to own scope, exclusions, milestone dependencies, qualification
semantics, acceptance, and consolidated delivery history. The parent and Work-Item file must link
each other and must not duplicate the delegated plan.

A planned milestone must not contain invented completion evidence. A completed milestone keeps its
delivery record in the same file rather than creating a separate milestone report. Current product
policies, research, machine contracts, and evidence artifacts remain in their capability-owned
locations and are linked rather than copied.

## Naming and maintenance

- Three-digit prefixes provide a stable presentation order. The dependency graph in the
  implementation-plan index remains authoritative when execution order differs.
- Active delegated Work-Item files use `<milestone>_W<number>_<short_scope>.md` under
  `docs/plans/work-items/` and are linked from their parent milestone and this dashboard while
  current. They are not separate milestones or delivery records.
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
| 016 | M12 | In progress — M12-W0–M12-W5 complete; M12-W6 current | **Current** | Candidates r35 and r42 are the exact credential-free and live-provider baselines; implement the distinct Release-result producer, then qualify the accepted `main` live staging Release without inheriting either Candidate result. | [M12 plan](016_M12_app_platform_staging_adoption.md) |
| 017 | M13 | Planned — not implemented | After M12 | Separately qualify and activate App Platform production publication. | [M13 plan](017_M13_app_platform_production_activation.md) |
| 018 | M14 | Planned — not implemented; rollback/restoration and cleanup remain pending | After M13 | Separately qualify App Platform whole-generation rollback/restoration, then refresh former-project state and separately approve any exact cleanup manifest. | [M14 plan](018_M14_former_project_residual_audit_and_cleanup.md) |

## Adopted App Platform migration authority

PR-018, ADR-031 through ADR-036, M12 through M14, and EVAL-21 are the Finance-owned authority for
App Platform adoption. The [migration handoff](../integrations/app_platform_migration_handoff.md)
and [review plan](../integrations/app_platform_migration_implementation_plan.md) remain supporting
review inputs; they do not override the adopted documents. M12-W3 separately authorizes only
the bounded, twice-confirmed project-bootstrap helper under its named gate; running it is optional
testing and not an M12-W3 exit requirement. Documentation alone authorizes no registration,
attachment deployment, DNS/OAuth mutation, production activation, cleanup, or deletion.
