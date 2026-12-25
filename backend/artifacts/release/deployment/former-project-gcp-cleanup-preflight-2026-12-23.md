# Former Finance deployment GCP cleanup preflight

Read-only checkpoint on December 23, 2026 Pacific time
(`2026-12-24T02:22Z`–`02:25Z`). Target project `comfforts-369117` (`730340912967`).
Finance worktree base `d81e158c849c08a06164f0145453c8d98fd36133`; audited accepted Finance source
`85b252ffc9ef84b23448d0e1963d7eef73c77ef8`. The governing slice is M14 under PR-018, ADR-031,
ADR-033, EVAL-21-07, and EVAL-21-08.

The [cloud inventory](former-project-residual-audit-2026-12-23.md#former-deployment-cloud-asset-inventory)
identifies the former deployment's surviving GCP resources. This checkpoint tests their
eligibility for removal. The project is shared. The owner limited cleanup to Finance assets
from the former deployment inside this project. GitHub is read-only dependency evidence for
those assets. DNS and Qdrant are outside this scope.
Cleanup actions executed **0**.

## Current dependencies and disposition

| Target | Readback | Requirement before a GCP delete step |
|---|---|---|
| Deploy accounts `aifa-staging-deploy`, `aifa-production-deploy`, pools `aifa-stg-github`, `aifa-prod-github`, and their `github` providers | Both GitHub environments' `GCP_DEPLOY_SERVICE_ACCOUNT` and `GCP_WORKLOAD_IDENTITY_PROVIDER` values match these exact resources. Accepted `main` still reads them in the manually dispatched cloud-identity smoke workflow. The project has five direct role grants to the two identities. | Retarget or retire the workflow dependency and verify the resulting delivery path. Reconcile the exact IAM and Terraform identity bindings before removal. |
| Registry `aifa-containers`, `us-west1` | The serving Finance revisions `finance-frontend-00016-6tj` and `finance-backend-00017-qgx` have zero old-registry references among their three containers. The App Platform nonproduction Cloud Run service list had one service and zero old-registry references in its service template. The old repository has no direct IAM bindings. | Agree on the disposition of 19 historical image digests and reconcile the Terraform `prevent_destroy` ownership. The scoped reads cover the listed workloads. Repository-level IAM alone cannot establish the full consumer set because project and inherited grants may also apply. |
| Terraform buckets `comfforts-369117-aifa-tf-bootstrap`, `comfforts-369117-aifa-tf-staging`, and `comfforts-369117-aifa-tf-production` | The staging deploy account has direct `roles/storage.objectAdmin` on bootstrap and staging. The production deploy account has that role on production. Prior readback found versioned state in bootstrap and staging and zero objects, including retained versions and soft-deleted objects, in production. All three buckets are declared with `prevent_destroy`. | Resolve state recovery and former Terraform ownership, including the empty production bucket. Preserve required state until dependent resources have verified post-action readbacks. |
| Secret `aifa-staging-iap-oauth-client-secret`, enabled version `1` | The staging deploy account retains direct `roles/secretmanager.secretAccessor`. Terraform sets deletion protection. | Resolve the legacy OAuth client's status and the secret retention and protection disposition. |
| Budget `b4b6cd85-fdfe-4d5b-8cf2-a03dc6fa4c02` | The previously verified USD 100 alert still covers the shared billing-enabled project. | Excluded. The budget is owned by the billing account and is outside the project resource boundary. |

The scoped API and CLI reads exited zero. They included the four exact GitHub environment-variable
GETs, live Finance Cloud Run service and serving revision describes, the Platform nonproduction
Cloud Run service list, and IAM policy reads for the old project, registry, buckets, and IAP
secret. Only resource metadata and projected identity and container counts were retained.

## App Platform production check

The owner confirmed on December 23 Pacific time that no production edge is deployed. The accepted
App Platform production profile is disabled and selects no project. The previous bounded lookup
found zero Cloud Run services in the former project and the expected staging edge in project
`455651441682`. On the final readback, staging generation 35 still had zero former-project
references among nine active attachments. Its serving revision was
`app-platform-edge-g35-172bce9c782f` and its registration generation digest was
`sha256:172bce9c782fa2fe8eee7a394aa8354d63789f60d7ec32c572d77ff6c9a181ef`.

The following organization-scoped query previously returned permission denied. The production
absence finding is based on the owner's confirmation and the accepted disabled profile. An
organization-wide provider inventory was unavailable to the operator.

```bash
gcloud asset search-all-resources \
  --scope=organizations/348938150223 \
  --billing-project=comfforts-369117 \
  --asset-types=run.googleapis.com/Service \
  --query='displayName="app-platform-edge"' \
  --format='table(name,project,location)'
```

## Manual cleanup status

The GCP execution list is empty pending the per-target dependency, retention, and ownership
decisions above. Each eligible step then needs an exact precheck, deletion command,
independently successful readback of absence, and any recovery instructions. An already absent
runtime or shared resource has no deletion step.
