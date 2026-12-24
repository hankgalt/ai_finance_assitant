# M14 manual GCP cleanup

Target project `comfforts-369117` (`730340912967`). This runbook covers the Finance-owned
resources listed in [manifest review 4](former-project-cleanup-manifest-2026-12-23.review.v4.json).
The owner retired the legacy smoke check in both environments, approved discarding the 19
images and Terraform state, and approved retirement of the empty production bucket and legacy
IAP credential. The owner runs the commands and records the results.

The former Terraform roots are retired. Keep their historical source and M11 evidence in Git.
The commands address the live provider resources directly. Reapplying those old roots could
recreate deleted resources. GitHub, DNS, Qdrant, the billing alert, and shared GCP controls are
outside the mutation scope.

Run the blocks in order in a fresh Bash session with `gcloud`, `jq`, and `shasum`. Start with the
read-only block. A failed command or assertion stops the session. If a group stops partway
through, retain the successful results and refresh the remaining target inventory before retrying.
Avoid running the retired Terraform roots and smoke workflow during cleanup.

## 1. Read-only preflight

```bash
set -euo pipefail
readonly M14_PROJECT=comfforts-369117
readonly M14_NUMBER=730340912967
readonly M14_REGION=us-west1
readonly M14_STAGE_SA="aifa-staging-deploy@$M14_PROJECT.iam.gserviceaccount.com"
readonly M14_PROD_SA="aifa-production-deploy@$M14_PROJECT.iam.gserviceaccount.com"
readonly M14_POOL_ROOT="projects/$M14_NUMBER/locations/global/workloadIdentityPools"
readonly M14_REPOSITORY="projects/$M14_PROJECT/locations/$M14_REGION/repositories/aifa-containers"
readonly M14_IMAGE_ROOT="$M14_REGION-docker.pkg.dev/$M14_PROJECT/aifa-containers"
readonly M14_SECRET=aifa-staging-iap-oauth-client-secret

m14_gcloud() {
  gcloud "$@" --project="$M14_PROJECT" --quiet
}

m14_sha256() {
  shasum -a 256 | awk '{print $1}'
}

m14_check_identity() {
  local account=$1 unique_id=$2 pool=$3
  m14_gcloud iam service-accounts describe "$account" --format=json |
    jq -e --arg account "$account" --arg id "$unique_id" '
      .email == $account and .uniqueId == $id and (.disabled != true)
    '
  m14_gcloud iam service-accounts keys list --iam-account="$account" --format=json |
    jq -e 'type == "array" and all(.[]; .keyType == "SYSTEM_MANAGED")'
  m14_gcloud iam service-accounts get-iam-policy "$account" --format=json |
    jq -e --arg member "principalSet://iam.googleapis.com/$M14_POOL_ROOT/$pool/attribute.repository_id/1435001816" '
      [.bindings[]? | {role, members, condition}] ==
      [{role:"roles/iam.workloadIdentityUser", members:[$member], condition:null}]
    '
  m14_gcloud iam workload-identity-pools describe "$pool" --location=global --format=json |
    jq -e --arg name "$M14_POOL_ROOT/$pool" '.name == $name and .state == "ACTIVE"'
  m14_gcloud iam workload-identity-pools providers list \
    --location=global --workload-identity-pool="$pool" --show-deleted --format=json |
    jq -e --arg name "$M14_POOL_ROOT/$pool/providers/github" '
      [.[] | select(.state != "DELETED") | {name, state}] == [{name:$name, state:"ACTIVE"}]
    '
}

m14_check_project_grants() {
  m14_gcloud projects get-iam-policy "$M14_PROJECT" --format=json |
    jq -e --arg stg "serviceAccount:$M14_STAGE_SA" --arg prod "serviceAccount:$M14_PROD_SA" '
      ([.bindings[]? as $binding | $binding.members[]? |
        select(. == $stg or . == $prod) | [$binding.role, ., $binding.condition]] | sort) ==
      ([
        ["roles/iap.viewer", $stg, null],
        ["roles/serviceusage.serviceUsageConsumer", $stg, null],
        ["roles/viewer", $stg, null],
        ["roles/serviceusage.serviceUsageConsumer", $prod, null],
        ["roles/viewer", $prod, null]
      ] | sort)
    '
}

m14_check_registry() {
  local digest
  m14_gcloud artifacts repositories describe aifa-containers --location="$M14_REGION" --format=json |
    jq -e --arg name "$M14_REPOSITORY" '
      .name == $name and .format == "DOCKER" and .labels.application == "finance-assistant"
    '
  m14_gcloud artifacts packages list --repository=aifa-containers --location="$M14_REGION" --format=json |
    jq -e '[.[].name | split("/") | last] | sort ==
      ["cloud-sql-proxy", "finance-assistant-backend", "finance-assistant-frontend"]'
  digest=$(
    m14_gcloud artifacts docker images list "$M14_IMAGE_ROOT" --format=json |
      jq -ce '[.[] | {package:(.package | split("/") | last), digest:.version}] |
        sort_by(.package, .digest) | select(length == 19)' |
      m14_sha256
  )
  test "$digest" = 1e113d395b46ed23c39386563bd00383d420a7fecc3475ebb318c5ddc89229a5
}

m14_check_secret() {
  m14_gcloud secrets describe "$M14_SECRET" --format=json |
    jq -e --arg name "projects/$M14_NUMBER/secrets/$M14_SECRET" '
      .name == $name and .labels.application == "finance-assistant"
      and (.topics // [] | length) == 0 and .rotation == null
    '
  m14_gcloud secrets versions list "$M14_SECRET" --format=json |
    jq -e --arg name "projects/$M14_NUMBER/secrets/$M14_SECRET/versions/1" '
      [.[] | {name,state}] == [{name:$name,state:"ENABLED"}]
    '
  m14_gcloud secrets get-iam-policy "$M14_SECRET" --format=json |
    jq -e --arg member "serviceAccount:$M14_STAGE_SA" \
      --arg deleted "deleted:serviceAccount:$M14_STAGE_SA?uid=114421806550180254191" '
      [.bindings[]? | {role, members, condition}] as $bindings |
      ($bindings == []
        or $bindings == [{role:"roles/secretmanager.secretAccessor", members:[$member], condition:null}]
        or $bindings == [{role:"roles/secretmanager.secretAccessor", members:[$deleted], condition:null}])
    '
}

m14_state_versions() {
  m14_gcloud storage ls --json --all-versions --recursive "gs://$1" |
    jq -er --arg prefix "gs://$1/" '
      [.[] | select(.type == "cloud_object") | .url] | sort |
      select(all(.[]; startswith($prefix) and test("#[0-9]+$"))) | join("\n")
    '
}

m14_check_bucket() {
  local stage=$1 bucket="$M14_PROJECT-aifa-tf-$1"
  m14_gcloud storage buckets list --format=json |
    jq -e --arg bucket "$bucket" 'any(.[]; .name == $bucket)'
  m14_gcloud storage buckets describe "gs://$bucket" --format=json |
    jq -e --arg bucket "$bucket" --arg stage "$stage" '
      .name == $bucket and .labels.application == "finance-assistant"
      and .labels.capability == "terraform-state" and .labels.environment == $stage
      and .versioning_enabled == true
      and (.soft_delete_policy.retentionDurationSeconds | tostring) == "604800"
      and .retention_policy == null
    '
  m14_gcloud storage ls --json --recursive "gs://$bucket" |
    jq -e 'all(.[]; .type != "cloud_object" or (.url | test("/default\\.tflock(#[0-9]+)?$") | not))'
}

m14_check_state_snapshot() {
  local digest
  digest=$(m14_state_versions "$M14_PROJECT-aifa-tf-$1" | m14_sha256)
  test "$digest" = "$2"
}

m14_gcloud projects describe "$M14_PROJECT" --format=json |
  jq -e --arg number "$M14_NUMBER" '
    .projectId == "comfforts-369117" and (.projectNumber | tostring) == $number
    and .lifecycleState == "ACTIVE"
  '
m14_check_identity "$M14_STAGE_SA" 114421806550180254191 aifa-stg-github
m14_check_identity "$M14_PROD_SA" 112544203662897917374 aifa-prod-github
m14_check_project_grants
m14_check_registry
m14_check_secret
for stage in bootstrap staging production; do
  m14_check_bucket "$stage"
done
m14_check_state_snapshot bootstrap 3146f84ab5c91f8a17af81e371c5ecebe96e8b583d8b59d1d26c1fecca044ea3
m14_check_state_snapshot staging 137d733386afdc6eceac38c7eaef1c061efcd60f8060ac67f39b6799f403cec9
m14_check_state_snapshot production 01ba4719c80b6fe911b091a7c05124b64eeece964e09c058ef8f9805daca546b
printf '%s\n' 'M14 read-only preflight passed'
```

## 2. Remove the retired federation providers, pools, and identities

This block removes the two exact service-account impersonation grants and five unconditional
project role grants. The old bucket and secret grants belong to resources removed below and
disappear with those resources. Terraform’s historical delivery configuration remains in Git.

```bash
m14_check_identity "$M14_STAGE_SA" 114421806550180254191 aifa-stg-github
m14_check_identity "$M14_PROD_SA" 112544203662897917374 aifa-prod-github
m14_check_project_grants

for environment in staging production; do
  case "$environment" in
    staging)
      account="$M14_STAGE_SA"
      pool=aifa-stg-github
      roles=(roles/iap.viewer roles/serviceusage.serviceUsageConsumer roles/viewer)
      ;;
    production)
      account="$M14_PROD_SA"
      pool=aifa-prod-github
      roles=(roles/serviceusage.serviceUsageConsumer roles/viewer)
      ;;
  esac
  principal="principalSet://iam.googleapis.com/$M14_POOL_ROOT/$pool/attribute.repository_id/1435001816"
  m14_gcloud iam service-accounts remove-iam-policy-binding "$account" \
    --member="$principal" --role=roles/iam.workloadIdentityUser --condition=None >/dev/null
  m14_gcloud iam service-accounts get-iam-policy "$account" --format=json |
    jq -e --arg principal "$principal" 'all(.bindings[]?.members[]?; . != $principal)'

  m14_gcloud iam workload-identity-pools providers delete github \
    --location=global --workload-identity-pool="$pool"
  m14_gcloud iam workload-identity-pools providers list \
    --location=global --workload-identity-pool="$pool" --show-deleted --format=json |
    jq -e --arg name "$M14_POOL_ROOT/$pool/providers/github" '
      [.[] | select(.name == $name) | .state] == ["DELETED"]
    '

  m14_gcloud iam workload-identity-pools delete "$pool" --location=global
  m14_gcloud iam workload-identity-pools list --location=global --show-deleted --format=json |
    jq -e --arg name "$M14_POOL_ROOT/$pool" '[.[] | select(.name == $name) | .state] == ["DELETED"]'

  for role in "${roles[@]}"; do
    m14_gcloud projects remove-iam-policy-binding "$M14_PROJECT" \
      --member="serviceAccount:$account" --role="$role" --condition=None >/dev/null
  done
  m14_gcloud projects get-iam-policy "$M14_PROJECT" --format=json |
    jq -e --arg member "serviceAccount:$account" 'all(.bindings[]?.members[]?; . != $member)'

  m14_gcloud iam service-accounts delete "$account"
  m14_gcloud iam service-accounts list --format=json |
    jq -e --arg account "$account" 'type == "array" and all(.[]; .email != $account)'
  printf 'Verified delivery identity removal for %s\n' "$environment"
done
```

Google Cloud retains deleted pools, providers, and service accounts for up to 30 days for
recovery. Their deleted or absent states above verify removal from active use. [Federation lifecycle](https://docs.cloud.google.com/iam/docs/manage-workload-identity-pools-providers) · [Service-account lifecycle](https://docs.cloud.google.com/iam/docs/service-accounts-delete-undelete)

## 3. Delete the legacy IAP secret and check the OAuth client

This permanently deletes the exact Secret Manager container and its sole enabled version.
The reviewed readback covered metadata only. [Secret Manager deletion](https://docs.cloud.google.com/secret-manager/docs/delete-secrets)

```bash
m14_check_secret
etag=$(m14_gcloud secrets describe "$M14_SECRET" --format='value(etag)')
test -n "$etag"
m14_gcloud secrets delete "$M14_SECRET" --etag="$etag"
m14_gcloud secrets list --format=json |
  jq -e --arg name "projects/$M14_NUMBER/secrets/$M14_SECRET" '
    type == "array" and all(.[]; .name != $name)
  '
printf '%s\n' 'Verified absence of the former IAP secret and its versions'
```

The legacy OAuth client is a separate object. In
[Google Auth Platform Clients for the former project](https://console.cloud.google.com/auth/clients?project=comfforts-369117),
look for this exact historical client ID.

```text
730340912967-3mmv7ritucn7uq4e6pd6em4q74d647a3.apps.googleusercontent.com
```

If the Clients page has loaded successfully and the exact ID is absent, record that result.
If it is present and the console offers deletion, select only that client, delete it, and
reload the active Clients list to verify absence. Record a permissions error or unavailable
Delete control as unresolved. The IAP OAuth Admin API was shut down and the retired
`gcloud iap oauth-clients` path cannot verify or delete that client. [IAP API retirement](https://docs.cloud.google.com/iap/docs/deprecations/migrate-oauth-client) · [OAuth client management](https://support.google.com/cloud/answer/15549257)

## 4. Delete the former Artifact Registry repository

```bash
m14_check_registry
m14_gcloud artifacts repositories delete aifa-containers --location="$M14_REGION"
m14_gcloud artifacts repositories list --location="$M14_REGION" --format=json |
  jq -e --arg name "$M14_REPOSITORY" 'type == "array" and all(.[]; .name != $name)'
printf '%s\n' 'Verified absence of the former registry and its 19 image digests'
```

The repository deletion includes its contents. The inventory retains the reviewed image
identifiers. Treat the images as irrecoverable. [Artifact Registry deletion](https://docs.cloud.google.com/artifact-registry/docs/repositories/delete-repos)

## 5. Delete the former Terraform state buckets last

The production bucket has zero object versions. The staging and bootstrap buckets have
167 and 73 generation-qualified versions respectively. The block uses a nonrecursive bucket
delete. Its two object deletes use the exact reviewed generation lists, so an unexpected object
leaves the bucket delete blocked.

```bash
m14_confirm_bucket_absent() {
  m14_gcloud storage buckets list --format=json |
    jq -e --arg bucket "$1" 'type == "array" and all(.[]; .name != $bucket)'
}

m14_delete_state_bucket() {
  local stage=$1 expected_digest=$2 expected_count=$3
  local bucket="$M14_PROJECT-aifa-tf-$1" versions digest count
  m14_check_bucket "$stage"
  versions=$(m14_state_versions "$bucket")
  digest=$(printf '%s\n' "$versions" | m14_sha256)
  test "$digest" = "$expected_digest"
  count=$(printf '%s\n' "$versions" | awk 'NF {count++} END {print count+0}')
  test "$count" = "$expected_count"
  if (( count > 0 )); then
    printf '%s\n' "$versions" | m14_gcloud storage rm --read-paths-from-stdin
  fi
  m14_gcloud storage buckets delete "gs://$bucket"
  m14_confirm_bucket_absent "$bucket"
  printf 'Verified absence of live bucket %s\n' "$bucket"
}

m14_delete_state_bucket production 01ba4719c80b6fe911b091a7c05124b64eeece964e09c058ef8f9805daca546b 0
m14_delete_state_bucket staging 137d733386afdc6eceac38c7eaef1c061efcd60f8060ac67f39b6799f403cec9 167
m14_delete_state_bucket bootstrap 3146f84ab5c91f8a17af81e371c5ecebe96e8b583d8b59d1d26c1fecca044ea3 73
```

The buckets have seven-day soft delete. Successful absence from the live list verifies active
removal, even while Google retains soft-deleted data. To inspect the provider's hard-deletion
times, run this read-only command after the bucket deletions. [Cloud Storage soft-delete lifecycle](https://docs.cloud.google.com/storage/docs/use-soft-deleted-buckets)

```bash
m14_gcloud storage ls --buckets --soft-deleted --full \
  "gs://$M14_PROJECT-aifa-tf-production" \
  "gs://$M14_PROJECT-aifa-tf-staging" \
  "gs://$M14_PROJECT-aifa-tf-bootstrap"
```

## Record the result

Record the UTC execution time, manifest ID, per-target success or error, verification
outputs, and the separate OAuth console result. The old registry and state bucket deletions
remove live storage. Soft-deleted storage may remain billable through its retention window.
The budget alert and shared project stay in place. Record actual billing changes separately
from estimated savings.
