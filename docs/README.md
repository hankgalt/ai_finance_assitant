# AI Finance Assistant documentation

Version 3.37 | Repository work status: [milestone dashboard](plans/README.md) | 2026-12-25

This directory is the design authority for AI Finance Assistant. The product mission is to provide
an intelligent, trustworthy, and accessible financial education and analysis platform for U.S.
users and U.S. markets. The completed coursework capstone is preserved as historical M9 release
evidence; it does not define current product requirements or repository work.

## Related project authority

[`comfforts/apps-platform`](https://github.com/comfforts/apps-platform) is the canonical repository
for the separately governed App Platform. Finance has adopted PR-018, ADR-031 through ADR-036,
M12, M13, M13.1, M14, and EVAL-21 as its application-adoption authority. App Platform documents
remain
external inputs: they take effect for Finance only through those Finance-owned requirements,
decisions, designs, plans, contracts, and evidence gates. For migration work, read the
[M12 plan](plans/016_M12_app_platform_staging_adoption.md), then use the
[migration handoff](integrations/app_platform_migration_handoff.md) and its indexed review material
as supporting input. No platform or cloud operation is operational merely because it is documented.

## Authority router

Read this page completely before modifying the repository. Then follow the branch below that
matches the requested work; read every named document and every additional authority linked by the
owning plan. Do not load unrelated policies, research, completed plans, or historical evidence.

The [milestone dashboard](plans/README.md) is the source of truth for repository work status, the
current and next milestone, and the next work item. Consult it for every behavior, milestone, or
release-status change. Documentation-only maintenance outside an active milestone must state that
boundary and must not imply implementation progress.

### Task-specific reading routes

| Task | Required route before editing |
|---|---|
| Product behavior, public interface, domain model, or hard-to-reverse technology | [Requirements](01_requirements_specification.md) → [decision register](02_architecture_decision_records.md) and relevant accepted/proposed ADRs → [system design](03_system_design.md) → [milestone dashboard](plans/README.md), [sequencing index](04_implementation_plan.md), and owning plan → [evaluation strategy](05_evaluation_strategy.md) → relevant glossary terms |
| Milestone implementation, status, dependency, or delivery evidence | [Milestone dashboard](plans/README.md) → [sequencing index](04_implementation_plan.md) → owning milestone plan → every requirement, ADR, design, evaluation, policy, research, contract, and evidence source linked by that plan |
| Capability policy, provider, model, source-use, or dependency decision | Product-behavior route → relevant [policy index](policies/README.md) and [research index](research/README.md); research informs a decision but does not replace accepted authority |
| Security, identity, deployment, infrastructure, or operator action | Product-behavior route → relevant threat/security material named by the owning plan → [repository layout](repository_layout.md) → deployment contracts and [release/operator documentation](release/README.md); external mutation requires its documented operator entry point and approval boundary |
| Exception handling, external interactions, diagnostic logging, or debug behavior | Owning task route → [engineering standards index](engineering/README.md) → [error-handling and diagnostic-logging standard](engineering/error_handling_and_diagnostic_logging.md) → affected entry-point and boundary tests |
| App Platform adoption or cross-project integration | Finance product-behavior route first → [M12 staging-adoption plan](plans/016_M12_app_platform_staging_adoption.md) → [App Platform migration handoff](integrations/app_platform_migration_handoff.md) and its indexed supporting reviews; external App Platform documents never override Finance authority |
| Repository layout, path ownership, or durable artifact placement | [ADR-029](adr/0029-capability-owned-repository-assets.md) → [repository layout](repository_layout.md) → owning capability index and every affected path consumer |
| Documentation governance, plan organization, or evidence maintenance | Owning document and directory index → [milestone dashboard](plans/README.md) when work status could change → current authorities whose meaning or links are affected; historical evidence is read only when the maintenance task names it |

### Documentation catalog

- [Requirements specification](01_requirements_specification.md) owns product capabilities,
  quality attributes, release scope, and planned enhancements.
- [Architecture decision register](02_architecture_decision_records.md) owns decision identifiers
  and lifecycle status; the [ADR guide](adr/README.md) links the individual records.
- [System design](03_system_design.md) owns module interfaces, runtime flows, data contracts,
  responsibilities, and failure behavior.
- [Implementation plan index](04_implementation_plan.md) owns shared delivery rules, dependency and
  release sequencing, and links to each detailed milestone plan.
- [Evaluation strategy](05_evaluation_strategy.md) owns current product release gates and identifies
  completed coursework evaluation as historical evidence.
- [Product backlog](06_backlog.md) records candidate work and links selected entries to their
  governing plans. The milestone dashboard owns work selection.
- [Engineering standards](engineering/README.md) own mandatory cross-cutting implementation rules
  and their incremental-adoption boundaries.
- [Domain glossary](../GLOSSARY.md) owns canonical product terminology.
- [Repository layout](repository_layout.md) owns capability placement for committed data,
  artifacts, contracts, tests, infrastructure, and cross-product evidence.
- The [policy](policies/README.md), [research](research/README.md), [evidence](evidence/README.md),
  and [release](release/README.md) indexes route their respective task branches; the
  [App Platform migration handoff](integrations/app_platform_migration_handoff.md) supports the
  adopted M12–M14 cross-project integration track, including M13.1.

Directory conventions and complete local indexes are maintained by the
[milestone-plan](plans/README.md), [policy](policies/README.md), [research](research/README.md), and
[evidence](evidence/README.md) guides.

Milestone specifications and their actual delivery records are consolidated in the sequenced files
under [docs/plans/](plans/). A parent milestone may delegate one active Work-Item's detailed phase
plan to a linked file under `docs/plans/work-items/`; the milestone retains scope,
acceptance, and delivery-history ownership. The implementation-plan index may also select
delivery maintenance under its backlog ID and link its detailed plan in `docs/plans/work-items/`.
Use the [milestone dashboard](plans/README.md) to
identify current and next repository work, then use the
[implementation plan index](04_implementation_plan.md) for dependency and release sequencing. Each
completed or qualified milestone retains its detailed delivery record in its own plan.
Independent policies, research, reusable runbooks, machine contracts, and evidence artifacts remain
in their capability-owned documents and are linked from the relevant plan instead of being copied.

The runnable release documentation is indexed by the [private-demo release
bundle](release/README.md); independently inspectable M6–M9 evidence is indexed by the
[central evidence guide](evidence/README.md).

If current documents conflict, use this precedence: product requirements, accepted ADRs, system
design, implementation plan, then evaluation strategy. Completed milestone records and historical
evidence—including the M0 execution constraints and M9 coursework baseline—do not override current
authority or select current work.

## Scope labels

- **Initial release:** the completed first product release unless a requirement explicitly says otherwise.
- **Private demonstration release:** production-oriented initial release operated only for the owner and approved viewers in a controlled local or private environment; it is not a public launch.
- **Coursework release:** the completed M9 submission-specific deliverables and grading evidence;
  retained as history rather than an ongoing product constraint.
- **Planned enhancement:** architecturally acknowledged work that is not part of the initial release.
- **Private multi-user deployment:** an internet-routable deployment protected by strong identity,
  an explicit allow-list, and per-Principal authorization; it is not anonymous public access. M11
  implemented and qualified the former IAP application-access boundary. Its bounded outcome was a
  revocable, owner-operated private-demo MVP at the documented URL, not a production-ready service.
  The MVP was first qualified for the owner-only `credential_free` posture; the workload, shared
  knowledge, runtime-key rotation, private edge, direct-origin controls, and final integrated
  product journeys have revision-scoped evidence. The separately approved owner-only
  OpenAI/Massive/Tavily posture
  was also qualified by a merged-main operator run and provider-owned revision-scoped evidence. It
  does not enable viewers, broaden provider rights, or establish production readiness.
- **App Platform staging adoption:** the M12 non-production integration of Finance-owned `web` and
  `api` workloads with the App Platform staging shared edge, identity, admission, network, and
  registration lifecycle. Documentation or compatibility tests alone do not establish adoption.
- **App Platform production activation:** the separately qualified M13 publication through App
  Platform production. M12 staging evidence does not establish production readiness or authorize
  production DNS.
- **App Platform rollback/restoration qualification:** the separate M13.1 lifecycle exercise for an
  exact accepted Platform source and Registration Generation. It is not an M12 staging or M13
  production Application Release condition and does not retroactively qualify either release.
- **Production hardening:** controls beyond the private-demo MVP that are required before claiming
  production readiness or broader availability, including tested backup/recovery, availability,
  capacity/SLO, alerting, and incident-response objectives. Proposed or documented controls are not
  represented as implemented.
- **Out of scope:** excluded unless separately approved.

All controls and capabilities in these documents are requirements or designs until supported by completion evidence from the implementation plan. Documentation must not describe an unimplemented control as operational.

## Traceability convention

Product requirements use PR and QR identifiers. Historical M9 coursework criteria use CA
identifiers. Decisions use ADR identifiers. Milestones use M0 through M14, with M4.1, M6.1, and
M13.1 as explicitly sequenced intermediate gates. M10 remains independent; M12–M14, including
M13.1, form the adopted App Platform migration track while M11 remains historical deployment truth.
Evaluation cases use EV identifiers. The requirements specification contains the cross-document
traceability matrix; the [historical M9 coursework baseline](evidence/m9/coursework-acceptance-baseline.md)
preserves the completed release's source-to-product mapping.

Numbered Finance delivery increments use **Work-Item** identifiers in the form
`<milestone>-W<number>`, such as `M12-W5`. Historical records that were delivered under Slice
terminology and externally owned App Platform Slice identifiers retain their original names; they
must not be silently relabeled as current Finance Work-Items.

