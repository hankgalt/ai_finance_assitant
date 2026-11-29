---
status: accepted
---

# ADR-029: Product capabilities own durable repository assets

Organize committed data, generated artifacts, machine contracts, and tests by the durable product
capability or interface they describe. Cross-product verification belongs to `quality`,
`qualification`, or `release`; milestone identifiers remain only in planning, delivery reports, and
historical evidence. This keeps a module's implementation inputs, interface evidence, and tests at a
stable seam after the delivery sequence has ended, so maintainers do not need milestone history to
find or change current behavior.

Machine-readable paths are part of the reproducibility interface. A layout migration therefore
updates CLI defaults, Make targets, manifests, checksums, tests, documentation links, and release
audits atomically. Compatibility Make targets may retain milestone names while existing delivery
reports depend on them, but new durable targets use capability or release terminology. Runtime
state remains ignored and is not moved by this decision because changing its location requires a
separate data-migration and rollback design.

Keeping milestone directories as the permanent repository taxonomy was rejected because one
capability then spans several unrelated delivery folders. Duplicating or symlinking artifacts into
both taxonomies was rejected because it creates competing sources of truth and weakens path and
checksum validation.
