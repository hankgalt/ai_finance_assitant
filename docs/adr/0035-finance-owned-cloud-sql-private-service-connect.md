---
status: accepted
---

# ADR-035: Use a Finance-owned Cloud SQL Private Service Connect endpoint

## Context

ADR-033 requires greenfield Finance Application State in a newly selected Finance-owned project,
rejects public database access and an improvised Finance VPC/peering topology, and leaves the exact
Cloud SQL private-connectivity design to M12 validation. App Platform owns the Shared VPC host,
project connection, network, and application subnet. Finance owns Cloud SQL, database access,
runtime configuration, and Application State.

Cloud SQL supports a manually created Private Service Connect endpoint in a Shared VPC service
project. Google also supports a private DNS zone in one project bound to a network in another
project. Automatic endpoint creation would instead require a service connection policy in the
App Platform host project, adding platform-owned infrastructure to the Finance plan.

## Decision

For App Platform staging, Finance enables Private Service Connect on its Cloud SQL PostgreSQL
instance, disables public IPv4, requires `ssl_mode = "ENCRYPTED_ONLY"`, and allow-lists only the
Finance project as an endpoint consumer. Finance creates the regional internal address, forwarding
rule, private DNS zone, and `A` record in the Finance application project. The address and
forwarding rule use the exact Shared VPC network and regional subnet references from a
digest-validated Platform Integration Bundle. The private zone is cross-project bound to that same
network. The forwarding rule enables global access.

Cloud Run database clients use direct VPC egress through the bundle network/subnet and the Cloud
SQL Auth Proxy `--psc` path. The proxy-to-Cloud SQL connection is encrypted and certificate-verified.
The application may use `sslmode=disable` only on the loopback, passwordless connection to its
sidecar proxy; no direct application-to-database path is permitted. Finance does not create a VPC,
subnet, peering, private-services-access range, service-networking connection, service connection
policy, public database address, or public DNS record. It does not enable Cloud SQL automatic
endpoint or DNS creation.

The credential-free qualification root composes the Terraform state and foundation resources,
plans with provider refresh disabled, and rejects any resource outside the Finance allow-list,
non-Finance resource project, unapproved App Platform reference, public database address, non-PSC
database configuration, database connections that do not require TLS, non-private DNS zone, or
network/subnet value that differs from the validated bundle. This qualification never applies
Terraform or reads cloud state.

An eventual apply remains contingent on App Platform completing the Shared VPC service-project
connection and granting the Finance operator/service agents only the cross-project permissions
needed to use the selected subnet and bind the private DNS zone. Credential-free plan qualification
does not claim that those live grants exist.

## Consequences

- Database, endpoint, private zone, and records remain Finance-owned resources while App Platform
  retains ownership of the Shared VPC network and subnet.
- The Finance plan can prove its resource and reference boundary without credentials, an existing
  project, or an App Platform registration.
- Every direct Cloud SQL connection is required to use TLS; the only unencrypted database-protocol
  hop is local loopback between an application container and its Cloud SQL Auth Proxy sidecar.
- The eventual live apply must fail closed if the service-project association, subnet use, DNS
  binding permission, bundle digest, network reference, or subnet reference is missing or stale.
- The private zone affects only the selected Shared VPC network. Shared-edge public DNS and OAuth
  remain App Platform concerns and are not part of this design.
- M12 staging continues to use a zonal, backup-disabled database posture. Backup/PITR, regional HA,
  production sizing, and disaster recovery remain separately gated hardening work.

## Rejected alternatives

- **Cloud SQL public IPv4:** rejected because it weakens the private database boundary.
- **Finance-owned VPC plus private-services-access peering:** rejected because it duplicates the
  platform network topology and conflicts with ADR-033.
- **Cloud SQL automatic PSC endpoint/DNS:** rejected because it depends on a service connection
  policy in the App Platform host project and would blur ownership of the Finance plan.
- **Platform-owned Finance database endpoint or DNS zone:** rejected because Finance owns its
  Application State and database connectivity.

## Primary references

- [Configure Private Service Connect for Cloud SQL for PostgreSQL](https://docs.cloud.google.com/sql/docs/postgres/configure-private-service-connect)
- [Configure server-side SSL for Cloud SQL for PostgreSQL](https://docs.cloud.google.com/sql/docs/postgres/configure-ssl-instance)
- [Configure DNS for Cloud SQL Private Service Connect](https://docs.cloud.google.com/sql/docs/postgres/configure-dns)
- [Use Cloud DNS cross-project binding](https://docs.cloud.google.com/dns/docs/zones/cross-project-binding)
- [Access published services through Private Service Connect endpoints](https://docs.cloud.google.com/vpc/docs/configure-private-service-connect-services)
