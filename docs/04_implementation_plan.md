# AI Finance Assistant — Incremental implementation plan

Version 4.20 | Repository work status: [milestone dashboard](plans/README.md) | 2026-12-25

## 1. Delivery rules

Each milestone is a bounded, reviewable increment. Before implementation, read [the documentation index](README.md), follow accepted ADRs, and check whether any open decision blocks the milestone. Use fake external adapters in continuous integration and record actual commands and results. A file, class, dependency, or framework import is not completion evidence; acceptance tests must exercise observable behavior through the documented interface.

Every completed milestone plan's consolidated delivery record must include:

1. files and interfaces changed;
2. requirement and ADR mapping;
3. migrations or collection/configuration versions;
4. exact commands and actual results;
5. failing, skipped, quarantined, and manually verified cases;
6. evidence artifact paths;
7. security/privacy impact and known limitations;
8. unresolved decisions and the next permitted milestone.

When an owning plan explicitly permits it, a Qualification-neutral Documentation Change may record
a completed qualification after the exact evaluated revision is frozen. The descendant revision
does not inherit the qualification and must preserve the exact qualified revision in every status
and evidence claim. A deterministic assertion may be synchronized only when it checks those
documentation facts and no product or evaluation behavior. Any change to implementation,
requirements, accepted decisions, evaluation semantics, security controls, contracts,
product/evaluation tests, fixtures, dependencies, build or workflow inputs, infrastructure,
runtime configuration, operator behavior, or machine evidence invalidates the affected result and
requires the owning plan's requalification path.

Milestones sequence delivery; they no longer define repository ownership. New implementation,
Terraform, workflow, contract, fixture, test, and evidence paths use the product capability or
release/quality owner defined by [the repository layout](repository_layout.md). Milestone identifiers
belong only in this index, the sequenced milestone plans, and historical evidence. Do not create
`m10`, `m11`, `m12`, `m13`, `m13.1`, `m14`, or equivalent milestone-owned implementation
directories.

Cash flow remains a planned enhancement: M2 reserves and tests its interface shape, and post-release M10 implements provider-independent CSV/JSON bank and credit-card imports. The initial release prioritizes investment portfolios and complete behavior for all six agents.

The completed initial and coursework releases were production-oriented private demonstration
releases, not public launches. Their historical qualification used a documented live-demo mode with
approved provider calls inside a predeclared entitlement-aware request budget and a separate
credential-free mode with deterministic adapters. Current and future modes remain explicit; a run
never silently changes from live to synthetic data.

Observability has three distinct records that must not be collapsed into one vendor:

1. privacy-filtered RunEvents are the authoritative product execution record used by history, replay, and the Inspector;
2. OpenTelemetry carries operational traces and metrics across the browser, FastAPI, application modules, and external adapters, with structured logs correlated by trace/span and request/execution identifiers;
3. LangSmith is an optional agent/LLM trace and evaluation adapter, not a replacement for RunEvent persistence, operational metrics, or logs.

Telemetry configuration is environment-driven and disabled safely when no exporter credentials or endpoint are configured. Export failure must not fail a product request. Every exporter receives only allow-listed, redacted fields; raw prompts, financial records, transactions, credentials, hidden reasoning, and unrestricted tool payloads are excluded.

## 2. Sequenced milestone plans

This file is authoritative for milestone order, shared delivery rules, dependencies, and release
stop conditions. The [milestone dashboard](plans/README.md) is separately authoritative for current
repository work status, the current and next milestone, and the next work item. The complete
specification for each milestone lives in one sequenced file under `docs/plans/`; those files retain
the milestone's deliverables, dependencies, acceptance criteria, tests, evidence requirements,
consolidated delivery records, and supporting-authority links. Numerical prefixes preserve
presentation order. The dependency graph in §3 remains authoritative when execution order differs.

| Sequence | Milestone | Detailed plan |
|---:|---|---|
| 000 | M0 | [Repository, development environment, and contracts](plans/000_M0_repository_dev_environ_and_contracts.md) |
| 001 | M1 | [Persistent Qdrant and offline knowledge ingestion](plans/001_M1_persistent_qdrant_and_offline_knowledge_ingestion.md) |
| 002 | M2 | [Deterministic financial calculation modules](plans/002_M2_deterministic_financial_calculation_modules.md) |
| 003 | M2.1 | [Cost-basis unrealized performance](plans/002_M2_deterministic_financial_calculation_modules.md#m2-1-cost-basis-unrealized-performance) |
| 004 | M3 | [External market and news integrations](plans/004_M3_external_market_and_news_integrations.md) |
| 005 | M4 | [LangGraph orchestration and all six agents](plans/005_M4_langgraph_orchestration_and_all_six_agents.md) |
| 006 | M4.1 | [Production LLM adapter and live-model qualification](plans/006_M4_1_production_llm_adapter_and_live_model_qualification.md) |
| 007 | M5 | [FastAPI integration and persistence](plans/007_M5_fastapi_integration_and_persistence.md) |
| 008 | M6 | [React product experiences](plans/008_M6_react_product_experiences.md) |
| 009 | M6.1 | [Evidence-bound response cache and M8 preparation](plans/009_M6_1_evidence_bound_response_cache_and_m8_preparation.md) |
| 010 | M7 | [Agent Execution Inspector](plans/010_M7_agent_execution_inspector.md) |
| 011 | M8 | [Evaluation, security, observability, and reliability](plans/011_M8_evaluation_security_observability_and_reliability.md) |
| 012 | M9 | [Product documentation, coursework packaging, demonstration, and release](plans/012_M9_product_documentation_coursework_packaging_demonstration_and_release.md) |
| 013 | M9.1 | [Product-oriented repository layout maintenance](plans/012_M9_product_documentation_coursework_packaging_demonstration_and_release.md#m9-1-product-oriented-repository-layout-maintenance) |
| 014 | M10 | [Provider-independent bank and credit-card cash-flow import](plans/014_M10_provider_independent_bank_and_credit_card_cash_flow_import.md) |
| 015 | M11 | [IAP-protected GCP private multi-user deployment](plans/015_M11_iap_protected_gcp_private_multi_user_deployment.md) |
| 016 | M12 | [App Platform staging adoption](plans/016_M12_app_platform_staging_adoption.md) |
| 017 | M13 | [App Platform production activation](plans/017_M13_app_platform_production_activation.md) |
| 018 | M13.1 | [App Platform rollback/restoration qualification](plans/018_M13_1_app_platform_rollback_restoration_qualification.md) |
| 019 | M14 | [Former-project residual cleanup](plans/019_M14_former_project_residual_cleanup.md) |

The completed M12-W5 implementation order and exit record are owned by the
[M12-W5 work-item plan](plans/work-items/M12_W5_owner_only_live_provider_staging_candidate.md).
That file consolidates the original six dependent implementation phases plus the approved Phase 7
durable-schema-reuse addition, their produced dependencies, and the satisfied Work-Item exit gate.
Candidate r42 (`20261208T012152Z-8b6a26586457-r42`, exact source
`8b6a2658645700f6825c9b744464c1c71c3db680`) completed that gate with all 20 live Candidate
outcomes and cleanup passed and no failures, warnings, or skips. This qualification-neutral
documentation revision does not inherit that result. M12-W6 subsequently completed M12 with live
Release `20261208T220513Z-1781e071ae32-r44`, exact accepted Finance `main` source
`1781e071ae32f67e479e8c46bc8bf4f1add4f61d`, accepted and qualified App Platform source
`1a1aa06204e70b9493821d07d6d94bd64f553696`, and registration generation 32. All 20 Release
outcomes and cleanup passed with no failures, warnings, or skips. M13 is now current and must
separately select, activate, and qualify production; it inherits no staging qualification.

### Selected delivery maintenance

[BL-004](plans/work-items/BL-004-artifact-registry-image-retention-review.md) is the owner-selected
next delivery Work-Item. It covers Finance's frontend and backend images for staging Candidate and
accepted-main Release deployments. After image publication or verified reuse, deployment uses
the same approval-gated cleanup as the standalone cleanup task. Review and both cleanup paths
verify the current shared protection generation before displaying proposals, with separate HO
approval for any renewal. PR-018, QR-015, ADR-033, ADR-036, and the EVAL-21 lifecycle and evidence
rules govern this scope.

The work branch has verified pre-merge staging Candidate preview and
[live cleanup evidence](plans/work-items/BL-004-artifact-registry-image-retention-review.md#slice-4-live-staging-cleanup-evidence)
from approved tagged and untagged batches. Each future removal batch requires its own exact HO
approval. The accepted-main staging Release preview follows merge. Production adoption follows
the M13 entry gates. M13 remains the current milestone, and the dependencies below continue to
govern production, lifecycle qualification, and former-project cleanup.

## 3. Dependency sequence

~~~text
M0 → M1
M0 → M2
M0 → M3
M1 + M2 + M3 → M4
M4 → M4.1 → M5 → M6 → M7 → M6.1
M1–M7 + M4.1 + M6.1 → M8 → M9 → M9.1
M2 + M5 + M6 → M2.1 after M9, independent of M10 and M11
M2 + M5 + M6 → M10 after M9 release approval
M9.1 → M11, independent of M10
M9.1 + accepted PR-018/ADR-031–ADR-036 authority → M12, independent of M10
M12 → M13 → M13.1
M12 → M14, independent of M13 and M13.1
~~~

M1, M2, and provider-contract portions of M3 can proceed in parallel after M0 when staffing allows. M7 renders generic persisted RunEvents first. M6.1 later emits response-cache activity through that existing tool-event contract, and M8 independently qualifies both features for release. Evaluation fixtures begin with their owning milestone and are consolidated in M8. No milestone waits until M8 to add its critical tests. M9.1 changes repository ownership after the release without changing product behavior. M10 is a post-release planned enhancement; its provider-independent import path remains useful even if no live banking provider is ever approved.
M11 is a separate private-demo deployment track rooted in the M9.1 product-oriented layout. It may
be delivered before or in parallel with M10. Security and isolation tests arrive with their owning
M11 slice rather than being deferred to final qualification. Production-hardening depth beyond the
corrected MVP remains explicitly deferred and separately gated.
M12 replaces M11's unavailable IAP edge only as the active external deployment direction; it does
not rewrite M11's historical qualification. M12 first qualifies staging App Platform adoption,
M13 then separately qualifies production activation. After M13 completes, M13.1 separately
qualifies App Platform whole-generation rollback/restoration. M14 is independently dependency-ready
after M12 and may refresh the former-project inventory and consider exact authorized cleanup
without waiting for M13 or M13.1. App Platform lifecycle qualification is not an M12 or M13
Application Release gate and does not gate or authorize M14 cleanup. A preliminary inventory may be
retained during M12 as supporting planning input, but it is not M14 execution or cleanup authority.

## 4. Mapping from the previous milestone plan

| Previous milestone | Revised milestone(s) | Mapping rationale |
|---|---|---|
| Old M0: scaffold, environment, schemas, logger, tests, CI | New M0 | Preserved; adds explicit Qdrant readiness contract, product/coursework separation, and privacy-safe event schema |
| Old M1: corpus and FAISS ingestion | New M1 | Replaced FAISS with persistent Qdrant; splits Finance/Tax KBs; adds offline versioning, evaluation, activation, rollback, and maintenance |
| Old M2: deterministic finance core | New M2 | Expanded portfolio import/domain separation and reserves the future cash-flow interface |
| Old M3: market abstraction | New M3 | Preserved and expanded to news, licensing, quota, and provenance behavior |
| Old M4: orchestrator plus four agents | New M4 and M4.1 | M4 implements all six bounded agent modules and deterministic contracts; M4.1 qualifies the production LLM adapter so a fake-only graph is not mistaken for the release model path |
| Old M5: News and Tax agents | New M1, M3, M4 | Tax knowledge belongs to M1, news provider to M3, and both agents to M4 |
| Old M6: React views plus Inspector | New M6 and M7 | Separates core product journeys from trace fidelity while retaining their shared UI foundation |
| Old M7: observability/safety/evaluation | New M0/M4 and M8 | Contracts/instrumentation move earlier; integrated qualification remains M8 |
| Previously unsequenced response reuse | New M6.1 and M8 | Adds a bounded evidence-bound cache through the Inspector's generic event seam, then independently qualifies latency, privacy, event truth, and false-hit safety in M8 |
| Old M8: MCP tools | New M9 | Kept as a coursework release obligation after validated core modules |
| Old M9: documentation and demo | New M9 | Preserved and broadened into product release packaging |
| Previously unsequenced PR-016 cash-flow implementation | New M10 | Adds a provider-independent JSON/CSV path after the initial/coursework release while preserving the M2 domain seam |
| Previously unsequenced private multi-user GCP deployment | New M11 | Adds IAP identity, per-Principal authorization, managed infrastructure, deployed knowledge, CI/CD, and private-demo release qualification without depending on or reorganizing around M10 |
| Previously inactive App Platform migration review | New M12, M13, M13.1, and M14 | Separates staging adoption, production activation, App Platform rollback/restoration qualification, and former-project cleanup; retains Finance ownership of workloads and Application State while adopting platform routing, identity delivery, and registration lifecycle |
| Old M10: optional hybrid retrieval or voice | New M1 evaluation and [future backlog](06_backlog.md) | Hybrid retrieval is evaluated as a retrieval strategy, not bonus theater; voice remains out of initial scope |

## 5. Release sequencing and stop conditions

The **initial product release** completed M0 through M8, including M4.1 and M6.1, plus the product
documentation and packaging portions of M9, and was released only as a private demonstration. The
**coursework release** additionally completed the submission-specific portions of M9, including
MCP under the stricter preserved rubric interpretation. Its acceptance baseline and qualification
are historical M9 evidence, not current work gates. M10 is the independent post-release cash-flow
implementation and does not require a banking-data provider. M11 is the independent post-release
private multi-user deployment track whose immediate release is the corrected owner-operated demo
MVP and is now historical deployment truth. M12 completed App Platform staging adoption at exact
accepted Finance and Platform revisions. M13 is the current separately gated production successor,
and M13.1 follows completed M13 for App Platform whole-generation rollback/restoration
qualification. M14 is independently dependency-ready after M12 for the former-project audit and
possible cleanup; it does not wait for or qualify M13 or M13.1.
M10 remains independent of M11–M14. Anonymous public availability remains out of scope unless
separately approved.

Stop a milestone when a critical dependency, source-use right, data-integrity policy, security decision, or external authority is missing. Record the blocker rather than substituting invented data, bypassing a gate, or weakening the requirement. Near-complete work is not milestone completion.
