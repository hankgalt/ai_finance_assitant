# AI Finance Assistant product backlog

Status: **Supporting backlog — not implementation authority or current work status**

This document records useful future work that has not been adopted into a milestone. A backlog
item does not authorize implementation, external mutation, deployment, release, or a change to the
current work item. The [milestone dashboard](plans/README.md) remains the source of truth for
repository work status and sequencing.

Before implementation, promote an item through the applicable Finance-owned requirement,
architecture decision, milestone, and evaluation gate. Resolve its open decisions there rather
than treating the recommendation below as an accepted design.

## BL-001 — Finance Principal administration command

Status: **Deferred — not scheduled**

Trigger: before a managed App Platform environment needs to admit a second Finance Principal or
otherwise manage Principals outside the explicit initial-owner bootstrap.

### Context

M12 deliberately keeps initial owner creation as an explicit, separate `bootstrap-owner` operator
step after runtime deployment and before handoff-request generation. The command atomically
consumes the durable database marker, which makes successful bootstrap single-use and prevents it
from reopening. Normal requests cannot create the owner. This backlog item does not remove,
automate, or merge that step.

App Platform Membership and a Finance Application Principal are separate controls. App Platform
owns its Platform Member Directory and restricted-route admission. Finance owns its Principal
records, roles, status, entitlements, provider rights, and resource authorization. Adding a
Platform Member must never create a Finance Principal implicitly, and a Finance command must never
mutate App Platform membership.

The Slice 2 repository layer provides an explicit later-Principal provisioning seam, but Finance
does not yet expose a reviewed operator command for it. Until this item is promoted and delivered,
unknown platform subjects remain denied.

### Recommended scope

- Add a typed backend administration CLI and a `make principal-add` wrapper for explicit Finance
  Principal creation.
- Derive the issuer from validated environment configuration. Require the immutable platform
  subject and an explicit Finance role; accept display email only as optional metadata.
- Refuse an existing issuer/subject, principal-ID collision, implicit upsert, role replacement, or
  reactivation. Adding a Principal must not become an undeclared update operation.
- Perform exact database readback before reporting success. Return a bounded, redacted operator
  result suitable for evidence without emitting assertions, credentials, database secrets, or
  unnecessary personal data.
- Use the approved managed-database administration path. Do not add a public HTTP administration
  endpoint or expose the operation through the normal application runtime.
- Add a read-only `principal-list` command or equivalent exact readback surface needed to review
  the result. Keep disablement, role changes, deletion, ownership transfer, and data reassignment
  outside this item unless separately designed and accepted.
- Cover SQLite and PostgreSQL behavior, duplicate and collision refusal, optional display metadata,
  role validation, transaction rollback, readback failure, and safe operator output with
  deterministic tests.
- Document the two required operator actions: App Platform separately activates the subject as a
  Platform Member, and Finance separately creates the Application Principal. Neither action alone
  grants usable Finance access.

An illustrative interface is:

```text
make principal-add \
  PRINCIPAL_SUBJECT=<platform-subject> \
  PRINCIPAL_ROLE=viewer \
  PRINCIPAL_DISPLAY_EMAIL=<optional-display-email>
```

The final command shape, allowed roles, secure execution mechanism, subject source/readback,
personal-data handling, and evidence format remain open until the item is promoted.

### Promotion and acceptance gates

Before scheduling this work:

1. select the owning milestone and map the change to the applicable requirement, ADR, and
   evaluation case;
2. decide whether later Principal creation is viewer-only or may create another owner;
3. define how an operator obtains and verifies the exact platform issuer/subject without reading
   or mutating Platform State from Finance automation;
4. define the managed PostgreSQL execution identity, connectivity, audit, and redaction boundary;
5. prove that duplicate execution cannot change an existing Principal, role, or status; and
6. qualify the complete two-control experience: platform admission plus Finance authorization,
   including denial when either control is absent or revoked.

