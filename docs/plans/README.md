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

Status snapshot: 2026-12-25

- **Completed milestone:** M12 — App Platform staging adoption. Work-Items M12-W0 through M12-W6
  are complete. Candidate r35 remains the exact one-time credential-free baseline and Candidate r42
  remains the exact live-provider baseline. Release
  `20261208T220513Z-1781e071ae32-r44` independently qualified exact accepted Finance `main` source
  `1781e071ae32f67e479e8c46bc8bf4f1add4f61d` against accepted and qualified App Platform source
  `1a1aa06204e70b9493821d07d6d94bd64f553696` and registration generation 32. All 20 required
  Release outcomes and cleanup passed with no failures, warnings, or skips. Live remains the
  desired staging profile; the result qualifies neither production nor App Platform
  whole-generation rollback/restoration.
- **Milestone in progress:** M13 — App Platform production activation. M12 now satisfies the exact
  staging entry gate, but no production project, state, route, registration, DNS/TLS publication,
  Candidate, or Release has been selected, changed, or qualified by this documentation update.
- **Next Work-Item:** [BL-004 — Operator-reviewed Artifact Registry image retention](work-items/BL-004-artifact-registry-image-retention-review.md).
  Staging review and cleanup offer approval-gated protection renewal before reporting, and
  [Candidate r45 passed the Slice 2 preview gate](work-items/BL-004-artifact-registry-image-retention-review.md#slice-2-staging-candidate-preview-evidence).
  Accepted-main Release validation follows the preview merge. The staging cleanup flow is
  implemented, and [coordination setup passed](work-items/BL-004-artifact-registry-image-retention-review.md#staging-coordination-setup).
  The [shared protection generation](work-items/BL-004-artifact-registry-image-retention-review.md#shared-protection-generation-verification)
  passed live read-only verification. Live removal requires exact HO approval. Production has
  separate approval gates.
- **Current M13 work:** Review and select the production project, state, database, knowledge,
  secrets, provider rights/budgets, retention, backup/recovery, availability, incident objectives,
  Platform readiness, and suspension/recovery posture. No numbered M13 Work-Item has yet been
  approved; do not infer one from the milestone transition.
- **Next M13 step:** Resolve every dependency and entry decision before authorizing any
  production mutation. Staging evidence is input only and cannot qualify production.
- **Next milestone:** M13.1 begins only after M13 completes and separately qualifies App Platform
  whole-generation rollback/restoration.
- **Independent planned work:** M10 remains planned and dependency-ready, but it is not the current
  milestone. Its first slice still begins by resolving Cash-flow import profiles and delivering the
  v1 contract/parser/fixture foundation.
- **Independent milestone in progress:** M14 covers only Finance-owned assets in
  `comfforts-369117`. The owner ran the GCP commands and the post-cleanup audit verified active
  resource removals. The owner confirmed deletion of the historical OAuth client.

## Status meanings

- **Complete:** The milestone acceptance gates passed and its consolidated delivery record is in
  the detailed plan.
- **Qualified:** The plan records evidence for its explicitly bounded accepted outcome; the label
  does not imply separately gated hardening or broader availability.
- **In progress:** An adopted milestone has started but has not passed all acceptance gates.
- **Planned — not implemented:** The milestone is adopted and sequenced, but no implementation
  delivery record exists.
- **Next:** The owner has selected this work for delivery. A work item may be next while a
  milestone remains in progress.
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

For selected delivery maintenance outside a numbered milestone Work-Item, the
[implementation-plan index](../04_implementation_plan.md#selected-delivery-maintenance) records
the authorized scope. Its linked work-item file owns the slices and exit gate. The backlog
entry links to that plan for current details.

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
- Selected maintenance can retain its backlog ID in `BL-<number>-<short-scope>.md` under
  `docs/plans/work-items/`. Link it from the backlog entry, implementation-plan index, and
  this dashboard while it is selected.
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
| 016 | M12 | Complete — M12-W0–M12-W6 and exact accepted-main live staging Release qualified | Closed | Candidates r35/r42 remain the exact credential-free/live baselines; Release r44 qualified Finance `1781e071ae32` against App Platform `1a1aa06204e7`, generation 32, with all 20 outcomes and cleanup passed. | [M12 plan](016_M12_app_platform_staging_adoption.md) |
| 017 | M13 | In progress — production entry-gate review and selection current; no production activation has run | **Current** | Select and review the complete production posture before any mutation, then separately qualify production Candidate and accepted-main Release publication. | [M13 plan](017_M13_app_platform_production_activation.md) |
| 018 | M13.1 | Planned — not implemented; rollback/restoration remains pending | After M13 | Separately qualify App Platform whole-generation rollback/restoration without claiming an Application Release or cleanup result. | [M13.1 plan](018_M13_1_app_platform_rollback_restoration_qualification.md) |
| 019 | M14 | In progress — active GCP removals verified | Independent after M12 | Record provider retention expiry. | [M14 plan](019_M14_former_project_residual_cleanup.md) |

## Adopted App Platform migration authority

PR-018, ADR-031 through ADR-036, M12, M13, M13.1, M14, and EVAL-21 are the Finance-owned authority
for App Platform adoption. The [migration handoff](../integrations/app_platform_migration_handoff.md)
and [review plan](../integrations/app_platform_migration_implementation_plan.md) remain supporting
review inputs; they do not override the adopted documents. M12-W3 separately authorizes only
the bounded, twice-confirmed project-bootstrap helper under its named gate; running it is optional
testing and not an M12-W3 exit requirement. Documentation alone authorizes no registration,
attachment deployment, DNS/OAuth mutation, production activation, cleanup, or deletion.
