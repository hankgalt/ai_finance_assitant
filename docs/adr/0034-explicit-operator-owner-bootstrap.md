---
status: accepted
---

# ADR-034: Bootstrap the initial owner through an operator-armed Platform login

For greenfield App Platform Application State, create the initial Finance owner only after the
candidate route is registered. `make bootstrap-owner` consumes the exact Platform Integration
Bundle and digest, writes a short-lived one-use challenge to the empty Finance Principal store,
opens an App Platform logout journey whose validated return path is the Finance bootstrap route,
and waits for bounded readback. The intended owner then completes App Platform login. Finance
independently verifies the application-bound assertion and atomically stores its issuer and subject
as the immutable owner identity while consuming the challenge and durable bootstrap marker.

The operator does not configure an owner subject or email, and Finance does not call a Platform
identity-lookup API. The expected issuer, audience, and JWKS URI remain bundle-derived trust
configuration; the presented issuer and subject arrive only through the verified assertion. Email
is absent. The durable bootstrap record links the resulting Principal to its consumption time,
`app_platform_authenticated_login` method, exact integration-bundle digest, and identity-contract
version. It does not copy current Platform Membership, retain the assertion, or store OAuth/session
material.

The Application Handoff Request therefore precedes owner bootstrap and excludes bootstrap state.
Candidate Qualification cannot pass until the bootstrap command completes, its provenance is read
back, and subsequent restricted-route requests resolve the same owner. Ordinary application
requests remain resolution-only: only the exact bootstrap route with an unexpired operator-created
challenge can create the initial owner. Replay, a wrong or expired challenge, a populated store, a
consumed marker, incompatible schema, invalid assertion, collision, or failed readback refuses
without reopening ownership.

This supersedes ADR-032's request-driven bootstrap lifecycle and ADR-034's earlier pre-handoff
configuration-driven form while preserving their Platform Identity and Finance authorization
boundary. The earlier form was rejected because App Platform cannot deliver an application-bound
assertion before registration, and operator-entered subjects bypass the deliberate authenticated
Visitor ceremony. Later `principal-add` administration remains separate unscheduled backlog work.
