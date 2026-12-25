---
status: accepted
---

# ADR-033: Provision greenfield Finance Application State

Provision the App Platform adoption in a newly selected Finance-owned GCP project with fresh
Terraform state, delivery identity, Artifact Registry, runtime service accounts, Cloud Run
services, Cloud SQL store, secrets, provider configuration, and Finance/Tax Qdrant release. Do not
migrate the former owner Principal, Principal-owned product data, Finance IAP edge, OAuth secret,
DNS record, or Terraform resource ownership. The former deployment is not a runtime or rollback
dependency.

App Platform may connect the existing Finance project to the platform Shared VPC and supply the
validated network, subnet, edge-caller, issuer, JWKS, and audience facts in the Platform Integration
Bundle. Finance consumes those facts but never reads or mutates Platform State. Finance owns its
database connectivity and application resources; App Platform owns the host network and project
connection. Public database access, shared Terraform state, dual resource ownership, and a second
improvised VPC/peering topology are rejected.

The exact project identifiers, billing/budget inputs, and database private-connectivity topology
remain M12 entry decisions. Private Service Connect is the preferred topology but must pass a
credential-free Terraform prototype and reviewed plan before selection; this ADR does not claim it
is already feasible. Fresh knowledge collections and `credential_free` provider mode qualify
first. Live providers remain a separate Finance rights and secret-activation gate.

Old-project work is a separate M14 read-only residual audit followed, if explicitly authorized, by
an exact deletion manifest. M14 becomes dependency-ready when M12 completes and is independent of
M13 production activation and M13.1 App Platform whole-generation rollback/restoration
qualification. M12 may retain a preliminary read-only inventory and draft manifest as supporting
planning input, but those artifacts neither start M14 nor authorize cleanup; M14 must refresh
provider and external-system state when its execution begins. M13 and M13.1 neither gate nor
authorize former-project cleanup. M12 staging adoption, M13 production activation, and M13.1
lifecycle qualification authorize neither cleanup nor whole-project deletion. Reusing the former
project was rejected because the owner chose a new
project and accepted loss of the former Principal and data; importing former edge resources was
rejected because the old DNS and deployment are unavailable and no continuity outcome is required.
