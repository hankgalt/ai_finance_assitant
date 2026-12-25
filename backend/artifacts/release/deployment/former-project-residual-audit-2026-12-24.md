# Former Finance deployment post-cleanup audit

Read-only verification on December 24, 2026 Pacific time
(`2026-12-24T17:57Z`–`18:17Z`). Project `comfforts-369117` (`730340912967`).
Finance worktree base `d81e158c849c08a06164f0145453c8d98fd36133`. The Cloud CLI account matched
the November audit operator. The governing slice is M14 under PR-018, ADR-031, ADR-033,
EVAL-21-07, and EVAL-21-08.

The owner reported running the standalone `gcloud` sequence. This readback is compared with
[manifest review 5](former-project-cleanup-manifest-2026-12-23.review.v5.json), SHA-256
`60d643d7e20f05305f70079a64825fb1bbb73e413aed4fb1e0c956640f92535f`, and its linked
[pre-cleanup inventory](former-project-residual-audit-2026-12-23.md). Cloud Audit Logs corroborate
the successful provider operations below. The owner's exact terminal output was unavailable.
The verification made no external changes. DNS and Qdrant were out of scope.

## Verified removal from active service

| Former Finance asset | Provider result |
|---|---|
| `aifa-containers` in `us-west1`, with 19 reviewed image digests | The exact regional repository was absent from a successful Artifact Registry list, and direct describe returned `NOT_FOUND`. The repository deletion operation completed at `17:21:48Z`. |
| `aifa-staging-iap-oauth-client-secret` and version `1` | The project Secret Manager list excluded the secret. Exact metadata reads of both the secret and version returned `NOT_FOUND`. The first delete at `17:02:36Z` failed its ETag precondition. A successful delete followed at `17:02:56Z`. |
| `aifa-staging-deploy` and `aifa-production-deploy` | The successful active IAM list excluded both accounts. Cloud Audit Logs recorded successful deletes for IDs `114421806550180254191` at `05:41:15Z` and `112544203662897917374` at `16:52:34Z`. Direct account and key-list reads returned `PERMISSION_DENIED` after deletion. |
| Pools `aifa-stg-github` and `aifa-prod-github` and their `github` providers | Both pools returned `DELETED` with `--show-deleted`. Both provider and pool delete operations completed successfully in Cloud Audit Logs. Exact provider describe and provider list returned `NOT_FOUND` with the parent pools deleted. |
| Former delivery IAM grants | The live project policy contained no direct grant to either old service account or federation pool, including deleted-principal entries. Cloud Audit Logs recorded removal of all five exact project grants. A project-scoped IAM asset search returned zero matching bindings. Separate before/after service-account policy output was unavailable. |
| Terraform buckets `comfforts-369117-aifa-tf-production`, `-staging`, and `-bootstrap` | A successful live Storage bucket list excluded all three. Cloud Audit Logs confirmed all three bucket deletions. The preflight pinned 0, 167, and 73 object versions respectively. This readback establishes live bucket removal and does not count individual object delete requests. |
| Previously absent runtime | Project-wide reads returned zero Cloud Run services, zero Cloud SQL instances, and zero forwarding rules. The shared `default` VPC remains. |

Audit event times in this report are UTC on December 24, 2026.

## What remains

### Provider retention

| Soft-deleted Storage bucket | Generation | Provider hard-deletion time, UTC |
|---|---|---|
| `comfforts-369117-aifa-tf-production` | `1794342923398050932` | `2026-12-31T17:43:28Z` |
| `comfforts-369117-aifa-tf-staging` | `1794342923608300018` | `2026-12-31T17:52:43Z` |
| `comfforts-369117-aifa-tf-bootstrap` | `1794342593560781317` | `2026-12-31T17:55:42Z` |

The two federation pool records expire on January 23, 2027 at `05:33:35Z` (staging) and
`16:44:28Z` (production). Deleted service accounts also have a provider recovery window of up
to 30 days. [Cloud Storage soft delete](https://docs.cloud.google.com/storage/docs/use-soft-deleted-buckets) ·
[Federation retention](https://docs.cloud.google.com/iam/docs/manage-workload-identity-pools-providers) ·
[Service-account recovery](https://docs.cloud.google.com/iam/docs/service-accounts-delete-undelete)

### Inventory records and legacy OAuth

- **Asset index.** The project scan returned 197 assets. At `18:17Z`, the targeted index search
  still showed two key records for the deleted service accounts and one record for IAP secret
  version `1` marked `ENABLED`. Asset history had not recorded deletion windows for those
  entries. The Secret Manager API returned `NOT_FOUND` for version `1`, and IAM deletion logs
  and the live service-account list verified the account removals. Individual key presence
  could not be confirmed because the key-list request was denied. These index entries do not
  establish a live credential. [Cloud Asset Inventory consistency](https://docs.cloud.google.com/asset-inventory/docs/asset-inventory-overview)
- **Historical OAuth client.** The owner confirmed on December 24 Pacific time that
  `730340912967-3mmv7ritucn7uq4e6pd6em4q74d647a3.apps.googleusercontent.com` was deleted.
  The earlier Clients page readback required `iam.serviceAccounts.list` and
  `oauthconfig.verification.get`, which the verification account lacked. A follow-up
  `gcloud logging read` on Admin Activity in `comfforts-369117` exited zero with no matching
  deletion events for the exact client ID over seven days.
  [Former project OAuth Clients](https://console.cloud.google.com/auth/clients?project=comfforts-369117)
- **Shared resources and billing.** The project is still `ACTIVE` and billing-enabled. The
  billing-account budget and shared project controls stay outside M14. Actual spending changes
  were not measured. Soft-deleted storage remains subject to provider retention and billing.

## Readback commands and limitations

- `gcloud artifacts repositories list/describe`, `gcloud secrets list/describe`, and
  `gcloud secrets versions describe` were scoped to the former project and the manifest targets.
  The list commands exited zero. The expected exact deleted-resource describes exited one
  with `NOT_FOUND`.
- `gcloud iam service-accounts list`, `gcloud projects get-iam-policy`, and
  `gcloud iam workload-identity-pools list --show-deleted --location=global` exited zero. The
  provider list/describe calls for the deleted pools exited one with `NOT_FOUND`. Direct
  service-account describes and supported key lists exited one with `PERMISSION_DENIED`.
  The initial key metadata attempt used an unsupported CLI subcommand and yielded no evidence.
- `gcloud storage buckets list` and `gcloud storage ls --buckets --soft-deleted` exited zero.
  Their live and retained listings were checked separately against the three bucket names.
- `gcloud asset search-all-resources`, `gcloud asset get-history`, and
  `gcloud asset search-all-iam-policies` exited zero with the scoped projections summarized
  above. An invalid projection on the final resource index retry was corrected.
- `gcloud logging read` used the former project and an Admin Activity filter for the retired
  assets, with successful status and operation-end fields. The evidence retains only resource
  identifiers, state, timestamps, and outcomes.

The planned CLI cleanup is verified against active provider state, and the historical OAuth
client deletion is owner-confirmed. M14 remains in progress for provider retention follow-up.
