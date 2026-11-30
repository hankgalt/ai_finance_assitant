---
status: accepted
---

# ADR-034: Bootstrap the initial owner through an explicit Finance operator command

For greenfield App Platform Application State, create the initial Finance owner through a
deliberate `bootstrap-owner` operator command after the Finance database and runtimes are deployed
and before Finance generates its Application Handoff Request. The command consumes the exact
platform issuer and intended owner subject supplied through reviewed operator configuration,
requires schema version 5, an empty Principal table, and an unused durable bootstrap marker, then
atomically creates and reads back the owner while consuming that marker. Its bounded result may
contain the pseudonymous Principal identifier and status but not the raw subject, assertion,
credential, or database secret.

Normal frontend and backend requests only resolve existing Principals. They never bootstrap an
owner, and unknown subjects remain denied. The explicit operator command is itself the bootstrap
boundary, so a separate runtime enablement setting is not used. A replay, populated store, consumed
marker, incompatible schema, invalid issuer/subject, collision, or failed readback refuses without
rearming bootstrap. The first real restricted-route login must resolve the exact pre-created owner
and remains a Candidate and Accepted Source qualification gate.

This supersedes only ADR-032's request-driven bootstrap lifecycle. It preserves ADR-032's Platform
Identity and Finance authorization boundary. Request-driven first-member bootstrap was rejected
because ownership assignment should not be triggered by visitor traffic or depend on route
activation. Automatically reopening the marker was rejected because it could transfer ownership.
Later `principal-add` administration remains separate unscheduled backlog work and must not be
folded into the one-time owner command.

