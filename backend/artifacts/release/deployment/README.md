# Deployment release evidence

- `delivery-controls.v1.json` records the locally qualified repository-side delivery controls,
  historical GitHub/GCP qualifications, subsequent container and multi-ecosystem Dependabot
  maintenance, and any external requalification gates that remain pending.
- `cloud-sql-recovery.v1.json` is reserved for the live synthetic Cloud SQL migration, retention,
  backup-restore, and point-in-time-recovery result. It is created only after the complete wizard
  passes; its governing interface is `contracts/deployment/recovery-policy.v1.json`.
- `application-workloads.v1.json` records the separate-state frontend/backend Terraform, migration-
  first lifecycle, secret-access decision, and qualified live staging/no-bypass boundary.
- `demo-runtime-lifecycle.v1.json` records the reviewed disposable runtime create/destroy/recreate
  result.
- `private-edge-<revision>.v1.json` records the qualified HTTPS, DNS, IAP, owner admission, route,
  and direct-origin boundary for that merged revision.
- `private-demo-<revision>.v1.json` is created only after the assembled owner-only
  `credential_free` browser/API/SSE qualification passes for that merged revision. Its governing
  interface is `contracts/deployment/private-demo-qualification.v1.json`.
- `private-demo-e66751dc36ed1cd342b0480248ce772c64896834.v1.json` is the reviewed qualified
  owner-only `credential_free` private-demo MVP record.
- `former-project-residual-audit-2026-11-30.v1.json` records M14's read-only comparison of
  former-project provider state, Terraform address state, GitHub configuration, and public DNS.
- `former-project-cleanup-manifest-2026-11-30.v1.json` is the exact Finance-only deletion manifest.
  Its `awaiting_explicit_owner_approval_no_commands_authorized` status means that it is evidence and
  a proposal only; it does not authorize any command.

Published image digests, attestations, Terraform plans, staging results, deployment records, and
rollback evidence belong here when their owning capability runs. Runtime credentials, browser
authentication state, Terraform state, and secret values are never committed.
