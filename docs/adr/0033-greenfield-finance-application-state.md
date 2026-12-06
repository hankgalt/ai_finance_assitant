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
is already feasible. Fresh knowledge collections and the Credential-Free Qualification Posture
qualify first. Live providers remain a separate Finance rights and capability-installation gate;
after that capability qualifies, the `live` Deployment Environment Profile becomes the desired
deployed state. A later deployment may explicitly select `credential_free` as a new immutable
Application Release; that transition detaches live runtime bindings without automatically deleting
the reusable Live Provider Capability. No runtime error or missing provider may silently change the
selected profile or fall back to synthetic data.

Old-project work is a separate M14 read-only residual audit followed, if explicitly authorized, by
an exact deletion manifest. M14 begins only after M13 production activation is complete. M12 may
retain a preliminary read-only inventory and draft manifest as supporting planning input, but those
artifacts neither start M14 nor authorize cleanup; M14 must refresh provider and external-system
state after its entry gate opens. Neither M12 staging adoption nor M13 production activation itself
authorizes cleanup or whole-project deletion. Reusing the former project was rejected because the
owner chose a new project and accepted loss of the former Principal and data; importing former edge
resources was rejected because the old DNS and deployment are unavailable and no continuity
outcome is required.
