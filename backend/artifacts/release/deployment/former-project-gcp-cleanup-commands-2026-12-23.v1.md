# M14 standalone gcloud cleanup commands

Project `comfforts-369117` (`730340912967`). This sequence is bound to [manifest review 5](former-project-cleanup-manifest-2026-12-23.review.v5.json) and carries forward the asset and retention decisions from review 4. Run each line separately with an authorized `gcloud` account. Read each verification result before continuing. Stop on a command error or a resource that differs from the inventory.

The former Terraform roots and smoke checks are retired. Preserve their historical source and evidence in Git. The project, its shared controls, the billing account, GitHub configuration, DNS, and Qdrant are outside the mutation scope.

## 1. Confirm the project

Expect `comfforts-369117`, project number `730340912967`, and `ACTIVE`.

```text
gcloud projects describe comfforts-369117 --project=comfforts-369117 --format='table(projectId,projectNumber,lifecycleState)'
```

## 2. Remove the retired federation providers, pools, and identities

Perform the following sequence for staging first, then production. The verification listing uses `--show-deleted` so the provider and pool can be checked before their recovery windows expire. Deleted IAM identities can be eligible for recovery for up to 30 days. [Federation lifecycle](https://docs.cloud.google.com/iam/docs/manage-workload-identity-pools-providers) · [Service-account lifecycle](https://docs.cloud.google.com/iam/docs/service-accounts-delete-undelete)

### Staging

Verify account ID `114421806550180254191`, system-managed keys only, the single unconditional `roles/iam.workloadIdentityUser` grant to `principalSet://iam.googleapis.com/projects/730340912967/locations/global/workloadIdentityPools/aifa-stg-github/attribute.repository_id/1435001816`, and the active pool with its single active `github` provider restricted to repository ID `1435001816`. The project grants should be `roles/iap.viewer`, `roles/serviceusage.serviceUsageConsumer`, `roles/viewer` with no IAM condition.

```text
gcloud iam service-accounts list --project=comfforts-369117 --filter='email="aifa-staging-deploy@comfforts-369117.iam.gserviceaccount.com"' --format='table(email,uniqueId,disabled)'
gcloud iam service-accounts keys list --iam-account=aifa-staging-deploy@comfforts-369117.iam.gserviceaccount.com --project=comfforts-369117 --format='table(keyType)'
gcloud iam service-accounts get-iam-policy aifa-staging-deploy@comfforts-369117.iam.gserviceaccount.com --project=comfforts-369117 --format=json
gcloud iam workload-identity-pools list --location=global --show-deleted --project=comfforts-369117 --filter='name="projects/730340912967/locations/global/workloadIdentityPools/aifa-stg-github"' --format='table(name,state)'
gcloud iam workload-identity-pools providers list --workload-identity-pool=aifa-stg-github --location=global --show-deleted --project=comfforts-369117 --format='table(name,state,attributeCondition)'
gcloud projects get-iam-policy comfforts-369117 --project=comfforts-369117 --flatten='bindings[].members' --filter='bindings.members="serviceAccount:aifa-staging-deploy@comfforts-369117.iam.gserviceaccount.com"' --format='table(bindings.role,bindings.members,bindings.condition.expression)'
```

Remove the exact impersonation grant, then verify that principal is absent from the account policy.

```text
gcloud iam service-accounts remove-iam-policy-binding aifa-staging-deploy@comfforts-369117.iam.gserviceaccount.com --project=comfforts-369117 --member='principalSet://iam.googleapis.com/projects/730340912967/locations/global/workloadIdentityPools/aifa-stg-github/attribute.repository_id/1435001816' --role=roles/iam.workloadIdentityUser --condition=None
gcloud iam service-accounts get-iam-policy aifa-staging-deploy@comfforts-369117.iam.gserviceaccount.com --project=comfforts-369117 --format=json
```

Delete the `github` provider and confirm `DELETED`. Then delete its pool and confirm `DELETED`.

```text
gcloud iam workload-identity-pools providers delete github --workload-identity-pool=aifa-stg-github --location=global --project=comfforts-369117
gcloud iam workload-identity-pools providers list --workload-identity-pool=aifa-stg-github --location=global --show-deleted --project=comfforts-369117 --format='table(name,state,attributeCondition)'
gcloud iam workload-identity-pools delete aifa-stg-github --location=global --project=comfforts-369117
gcloud iam workload-identity-pools list --location=global --show-deleted --project=comfforts-369117 --filter='name="projects/730340912967/locations/global/workloadIdentityPools/aifa-stg-github"' --format='table(name,state)'
```

Remove the former account's 3 project grants. Verify the project grant listing succeeds and returns no rows. Then delete the account and verify its account listing succeeds and returns no rows.

```text
gcloud projects remove-iam-policy-binding comfforts-369117 --project=comfforts-369117 --member='serviceAccount:aifa-staging-deploy@comfforts-369117.iam.gserviceaccount.com' --role=roles/iap.viewer --condition=None
gcloud projects remove-iam-policy-binding comfforts-369117 --project=comfforts-369117 --member='serviceAccount:aifa-staging-deploy@comfforts-369117.iam.gserviceaccount.com' --role=roles/serviceusage.serviceUsageConsumer --condition=None
gcloud projects remove-iam-policy-binding comfforts-369117 --project=comfforts-369117 --member='serviceAccount:aifa-staging-deploy@comfforts-369117.iam.gserviceaccount.com' --role=roles/viewer --condition=None
gcloud projects get-iam-policy comfforts-369117 --project=comfforts-369117 --flatten='bindings[].members' --filter='bindings.members="serviceAccount:aifa-staging-deploy@comfforts-369117.iam.gserviceaccount.com"' --format='table(bindings.role,bindings.members,bindings.condition.expression)'
gcloud iam service-accounts delete aifa-staging-deploy@comfforts-369117.iam.gserviceaccount.com --project=comfforts-369117
gcloud iam service-accounts list --project=comfforts-369117 --filter='email="aifa-staging-deploy@comfforts-369117.iam.gserviceaccount.com"' --format='table(email,uniqueId,disabled)'
```

### Production

Verify account ID `112544203662897917374`, system-managed keys only, the single unconditional `roles/iam.workloadIdentityUser` grant to `principalSet://iam.googleapis.com/projects/730340912967/locations/global/workloadIdentityPools/aifa-prod-github/attribute.repository_id/1435001816`, and the active pool with its single active `github` provider restricted to repository ID `1435001816`. The project grants should be `roles/serviceusage.serviceUsageConsumer`, `roles/viewer` with no IAM condition.

```text
gcloud iam service-accounts list --project=comfforts-369117 --filter='email="aifa-production-deploy@comfforts-369117.iam.gserviceaccount.com"' --format='table(email,uniqueId,disabled)'
gcloud iam service-accounts keys list --iam-account=aifa-production-deploy@comfforts-369117.iam.gserviceaccount.com --project=comfforts-369117 --format='table(keyType)'
gcloud iam service-accounts get-iam-policy aifa-production-deploy@comfforts-369117.iam.gserviceaccount.com --project=comfforts-369117 --format=json
gcloud iam workload-identity-pools list --location=global --show-deleted --project=comfforts-369117 --filter='name="projects/730340912967/locations/global/workloadIdentityPools/aifa-prod-github"' --format='table(name,state)'
gcloud iam workload-identity-pools providers list --workload-identity-pool=aifa-prod-github --location=global --show-deleted --project=comfforts-369117 --format='table(name,state,attributeCondition)'
gcloud projects get-iam-policy comfforts-369117 --project=comfforts-369117 --flatten='bindings[].members' --filter='bindings.members="serviceAccount:aifa-production-deploy@comfforts-369117.iam.gserviceaccount.com"' --format='table(bindings.role,bindings.members,bindings.condition.expression)'
```

Remove the exact impersonation grant, then verify that principal is absent from the account policy.

```text
gcloud iam service-accounts remove-iam-policy-binding aifa-production-deploy@comfforts-369117.iam.gserviceaccount.com --project=comfforts-369117 --member='principalSet://iam.googleapis.com/projects/730340912967/locations/global/workloadIdentityPools/aifa-prod-github/attribute.repository_id/1435001816' --role=roles/iam.workloadIdentityUser --condition=None
gcloud iam service-accounts get-iam-policy aifa-production-deploy@comfforts-369117.iam.gserviceaccount.com --project=comfforts-369117 --format=json
```

Delete the `github` provider and confirm `DELETED`. Then delete its pool and confirm `DELETED`.

```text
gcloud iam workload-identity-pools providers delete github --workload-identity-pool=aifa-prod-github --location=global --project=comfforts-369117
gcloud iam workload-identity-pools providers list --workload-identity-pool=aifa-prod-github --location=global --show-deleted --project=comfforts-369117 --format='table(name,state,attributeCondition)'
gcloud iam workload-identity-pools delete aifa-prod-github --location=global --project=comfforts-369117
gcloud iam workload-identity-pools list --location=global --show-deleted --project=comfforts-369117 --filter='name="projects/730340912967/locations/global/workloadIdentityPools/aifa-prod-github"' --format='table(name,state)'
```

Remove the former account's 2 project grants. Verify the project grant listing succeeds and returns no rows. Then delete the account and verify its account listing succeeds and returns no rows.

```text
gcloud projects remove-iam-policy-binding comfforts-369117 --project=comfforts-369117 --member='serviceAccount:aifa-production-deploy@comfforts-369117.iam.gserviceaccount.com' --role=roles/serviceusage.serviceUsageConsumer --condition=None
gcloud projects remove-iam-policy-binding comfforts-369117 --project=comfforts-369117 --member='serviceAccount:aifa-production-deploy@comfforts-369117.iam.gserviceaccount.com' --role=roles/viewer --condition=None
gcloud projects get-iam-policy comfforts-369117 --project=comfforts-369117 --flatten='bindings[].members' --filter='bindings.members="serviceAccount:aifa-production-deploy@comfforts-369117.iam.gserviceaccount.com"' --format='table(bindings.role,bindings.members,bindings.condition.expression)'
gcloud iam service-accounts delete aifa-production-deploy@comfforts-369117.iam.gserviceaccount.com --project=comfforts-369117
gcloud iam service-accounts list --project=comfforts-369117 --filter='email="aifa-production-deploy@comfforts-369117.iam.gserviceaccount.com"' --format='table(email,uniqueId,disabled)'
```

## 3. Delete the legacy IAP secret and check the OAuth client

Verify the Finance label and ETag `"16601b8a986f58"`, exactly one enabled secret version numbered `1`, and no secret-specific grant other than the old staging account. A deleted-account entry with ID `114421806550180254191` is expected if Google still retains that binding. The deletion uses the verified ETag and permanently removes the secret and its versions. [Secret Manager deletion](https://docs.cloud.google.com/secret-manager/docs/delete-secrets)

```text
gcloud secrets describe aifa-staging-iap-oauth-client-secret --project=comfforts-369117 --format='yaml(name,labels,etag,topics,rotation)'
gcloud secrets versions list aifa-staging-iap-oauth-client-secret --project=comfforts-369117 --format='table(name,state)'
gcloud secrets get-iam-policy aifa-staging-iap-oauth-client-secret --project=comfforts-369117 --format=json
```

After deletion, the project-scoped secret listing must succeed and return no rows.

```text
gcloud secrets delete aifa-staging-iap-oauth-client-secret --project=comfforts-369117 --etag='"16601b8a986f58"'
gcloud secrets list --project=comfforts-369117 --filter='name="projects/730340912967/secrets/aifa-staging-iap-oauth-client-secret"' --format='table(name)'
```

For the separate historical OAuth client, use the [former project's Google Auth Platform Clients page](https://console.cloud.google.com/auth/clients?project=comfforts-369117) and look for `730340912967-3mmv7ritucn7uq4e6pd6em4q74d647a3.apps.googleusercontent.com`. If listed and deletable, delete only that exact ID and reload the Clients list. Record verified absence or the console blocker. Google retired the legacy IAP OAuth Admin CLI API. [IAP API retirement](https://docs.cloud.google.com/iap/docs/deprecations/migrate-oauth-client)

## 4. Delete the former Artifact Registry repository

Confirm `aifa-containers` is the Finance Docker repository in `us-west1`. Match all 19 image digests to the [audit inventory](former-project-residual-audit-2026-12-23.md#artifact-registry-image-digests). The repository deletion includes its contents. [Artifact Registry deletion](https://docs.cloud.google.com/artifact-registry/docs/repositories/delete-repos)

```text
gcloud artifacts repositories describe aifa-containers --location=us-west1 --project=comfforts-369117 --format='yaml(name,format,labels)'
gcloud artifacts packages list --repository=aifa-containers --location=us-west1 --project=comfforts-369117 --format='table(name)'
gcloud artifacts docker images list us-west1-docker.pkg.dev/comfforts-369117/aifa-containers --project=comfforts-369117 --format='csv(package,version)'
```

After deletion, the regional repository listing must succeed and return no rows.

```text
gcloud artifacts repositories delete aifa-containers --location=us-west1 --project=comfforts-369117
gcloud artifacts repositories list --location=us-west1 --project=comfforts-369117 --filter='name="projects/comfforts-369117/locations/us-west1/repositories/aifa-containers"' --format='table(name,format)'
```

## 5. Delete the former Terraform state buckets last

Run these sections in order. For each bucket, check the Finance application and Terraform state labels, the expected environment, and the seven-day soft-delete policy. The live object listing must contain no `default.tflock`. The generation-qualified listing must match the reviewed entries. Each removal command names only reviewed generations. The final bucket delete requires the bucket to be empty. [Cloud Storage bucket deletion](https://docs.cloud.google.com/storage/docs/deleting-buckets)

### Production state bucket

Expected object generations **0**.

```text
gcloud storage buckets describe gs://comfforts-369117-aifa-tf-production --project=comfforts-369117 --format='yaml(name,labels,versioning_enabled,soft_delete_policy,retention_policy)'
gcloud storage ls --recursive gs://comfforts-369117-aifa-tf-production --project=comfforts-369117
gcloud storage ls --all-versions --recursive gs://comfforts-369117-aifa-tf-production --project=comfforts-369117
```

Delete the empty bucket. Verify the active bucket listing succeeds and returns no rows.

```text
gcloud storage buckets delete gs://comfforts-369117-aifa-tf-production --project=comfforts-369117
gcloud storage buckets list --project=comfforts-369117 --filter='name="comfforts-369117-aifa-tf-production"' --format='table(name)'
```

### Staging state bucket

Expected object generations **167**.

```text
gcloud storage buckets describe gs://comfforts-369117-aifa-tf-staging --project=comfforts-369117 --format='yaml(name,labels,versioning_enabled,soft_delete_policy,retention_policy)'
gcloud storage ls --recursive gs://comfforts-369117-aifa-tf-staging --project=comfforts-369117
gcloud storage ls --all-versions --recursive gs://comfforts-369117-aifa-tf-staging --project=comfforts-369117
```

Remove the reviewed object generations one command at a time.

```text
gcloud storage rm 'gs://comfforts-369117-aifa-tf-staging/edge/default.tflock#1794522305581466' 'gs://comfforts-369117-aifa-tf-staging/edge/default.tflock#1794522306979966' 'gs://comfforts-369117-aifa-tf-staging/edge/default.tflock#1794522313328362' 'gs://comfforts-369117-aifa-tf-staging/edge/default.tflock#1794523339146016' 'gs://comfforts-369117-aifa-tf-staging/edge/default.tflock#1794523344970835' 'gs://comfforts-369117-aifa-tf-staging/edge/default.tflock#1794524065084466' 'gs://comfforts-369117-aifa-tf-staging/edge/default.tflock#1794524071940073' 'gs://comfforts-369117-aifa-tf-staging/edge/default.tflock#1794524488964977' 'gs://comfforts-369117-aifa-tf-staging/edge/default.tflock#1794524494975853' 'gs://comfforts-369117-aifa-tf-staging/edge/default.tflock#1794526298830812' 'gs://comfforts-369117-aifa-tf-staging/edge/default.tflock#1794526306790649' 'gs://comfforts-369117-aifa-tf-staging/edge/default.tflock#1794526523721444' 'gs://comfforts-369117-aifa-tf-staging/edge/default.tflock#1795128300490835' 'gs://comfforts-369117-aifa-tf-staging/edge/default.tflock#1795128311935592' 'gs://comfforts-369117-aifa-tf-staging/edge/default.tfstate#1794522305764444' 'gs://comfforts-369117-aifa-tf-staging/edge/default.tfstate#1794522337116225' --project=comfforts-369117
gcloud storage rm 'gs://comfforts-369117-aifa-tf-staging/edge/default.tfstate#1794522359467406' 'gs://comfforts-369117-aifa-tf-staging/edge/default.tfstate#1794522359592219' 'gs://comfforts-369117-aifa-tf-staging/edge/default.tfstate#1794523423577874' 'gs://comfforts-369117-aifa-tf-staging/edge/default.tfstate#1794523457929547' 'gs://comfforts-369117-aifa-tf-staging/edge/default.tfstate#1794523458057824' 'gs://comfforts-369117-aifa-tf-staging/edge/default.tfstate#1794524073183895' 'gs://comfforts-369117-aifa-tf-staging/edge/default.tfstate#1794524496105108' 'gs://comfforts-369117-aifa-tf-staging/edge/default.tfstate#1794526307893028' 'gs://comfforts-369117-aifa-tf-staging/edge/default.tfstate#1795128345528068' 'gs://comfforts-369117-aifa-tf-staging/edge/default.tfstate#1795128388321493' 'gs://comfforts-369117-aifa-tf-staging/edge/default.tfstate#1795128409700259' 'gs://comfforts-369117-aifa-tf-staging/edge/default.tfstate#1795128409809422' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794344193313078' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794344194996666' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794344257225665' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794344266962545' --project=comfforts-369117
gcloud storage rm 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794345370917453' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794346162539710' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794346172918763' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794346174901941' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794346229111112' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794346242038230' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794346252105903' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794348025430049' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794355127774609' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794355470082810' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794355498459968' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794355977075484' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794357287155200' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794357811795854' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794357819330022' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794359579535790' --project=comfforts-369117
gcloud storage rm 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794359587033739' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794360336825278' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794360343355736' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794362658753750' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794362664623837' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794364596584957' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794364602693854' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794412962059291' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794412971471403' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794413158363294' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794413242027566' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794415754713632' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794415758928245' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794415831505212' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794418483527356' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794418602440900' --project=comfforts-369117
gcloud storage rm 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794418608698802' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794439981321722' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794440676334010' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794440684408112' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794441814213710' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794451258930120' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794451266976592' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794451270595026' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794451295623177' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794497100849870' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794497108930352' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794497638071645' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794521275127483' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794521282637138' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794526088980005' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794526095097549' --project=comfforts-369117
gcloud storage rm 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794592010410056' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794592018753095' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794593188965178' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1794593195865973' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1795128468514062' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1795128475526430' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tflock#1795128498927061' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794344193480413' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794344288465277' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794344365960292' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794345330981805' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794345348240679' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794346174247803' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794346251355519' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794355503271123' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794357830836940' --project=comfforts-369117
gcloud storage rm 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794359587581783' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794360343887941' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794362665184918' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794364603267910' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794413154944417' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794413157638594' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794413275113853' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794413275232853' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794415945050122' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794415966834081' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794418640005863' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794418814414353' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794418827691800' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794440706188037' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794440712368042' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794451267543575' --project=comfforts-369117
gcloud storage rm 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794451339289542' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794451409395316' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794451420930787' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794497137756961' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794497325186844' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794497338561678' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794521294054961' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794526106578571' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794592030338535' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1794593207329913' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1795128602940512' 'gs://comfforts-369117-aifa-tf-staging/foundation/default.tfstate#1795128624657353' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tflock#1794439986982410' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tflock#1794439990641172' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tflock#1794441380310915' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tflock#1794441385172854' --project=comfforts-369117
gcloud storage rm 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tflock#1794441822095902' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tflock#1794451268801881' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tflock#1794451283885556' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tflock#1794497448428870' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tflock#1794497455232728' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tflock#1794497646402740' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tflock#1794505375735934' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tflock#1794505387335295' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tflock#1794521355467030' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tflock#1794521359959238' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tflock#1794523463062183' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tflock#1794523486457009' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tflock#1794524078209097' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tflock#1794524501300646' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tflock#1794526191169933' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tflock#1794526195690051' --project=comfforts-369117
gcloud storage rm 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tflock#1794526312752550' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tflock#1794592118951449' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tflock#1794592123812291' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tflock#1794593217853630' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tflock#1794593222708471' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tflock#1795128259784620' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tflock#1795128265221559' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tflock#1795128473771821' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tflock#1795128487289596' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tfstate#1794439987261668' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tfstate#1794441406624016' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tfstate#1794451294936171' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tfstate#1794497477147180' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tfstate#1794505419406391' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tfstate#1794521381608271' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tfstate#1794523518261627' --project=comfforts-369117
gcloud storage rm 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tfstate#1794526217309014' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tfstate#1794592175786080' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tfstate#1794592175947218' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tfstate#1794593264475598' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tfstate#1794593264658867' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tfstate#1795128296979486' 'gs://comfforts-369117-aifa-tf-staging/workloads/default.tfstate#1795128498255668' --project=comfforts-369117
```

Repeat the version listing. Expect an empty bucket before deleting it.

```text
gcloud storage ls --all-versions --recursive gs://comfforts-369117-aifa-tf-staging --project=comfforts-369117
```

Delete the empty bucket. Verify the active bucket listing succeeds and returns no rows.

```text
gcloud storage buckets delete gs://comfforts-369117-aifa-tf-staging --project=comfforts-369117
gcloud storage buckets list --project=comfforts-369117 --filter='name="comfforts-369117-aifa-tf-staging"' --format='table(name)'
```

### Bootstrap state bucket

Expected object generations **73**.

```text
gcloud storage buckets describe gs://comfforts-369117-aifa-tf-bootstrap --project=comfforts-369117 --format='yaml(name,labels,versioning_enabled,soft_delete_policy,retention_policy)'
gcloud storage ls --recursive gs://comfforts-369117-aifa-tf-bootstrap --project=comfforts-369117
gcloud storage ls --all-versions --recursive gs://comfforts-369117-aifa-tf-bootstrap --project=comfforts-369117
```

Remove the reviewed object generations one command at a time.

```text
gcloud storage rm 'gs://comfforts-369117-aifa-tf-bootstrap/bootstrap/default.tflock#1794342921696653' 'gs://comfforts-369117-aifa-tf-bootstrap/bootstrap/default.tflock#1794342934188684' 'gs://comfforts-369117-aifa-tf-bootstrap/bootstrap/default.tflock#1794345359542258' 'gs://comfforts-369117-aifa-tf-bootstrap/bootstrap/default.tflock#1794418549459770' 'gs://comfforts-369117-aifa-tf-bootstrap/bootstrap/default.tflock#1794418554887731' 'gs://comfforts-369117-aifa-tf-bootstrap/bootstrap/default.tflock#1794440643276786' 'gs://comfforts-369117-aifa-tf-bootstrap/bootstrap/default.tflock#1794440648392460' 'gs://comfforts-369117-aifa-tf-bootstrap/bootstrap/default.tflock#1794497079222518' 'gs://comfforts-369117-aifa-tf-bootstrap/bootstrap/default.tflock#1794497083616550' 'gs://comfforts-369117-aifa-tf-bootstrap/bootstrap/default.tflock#1794521245721597' 'gs://comfforts-369117-aifa-tf-bootstrap/bootstrap/default.tflock#1794521249866873' 'gs://comfforts-369117-aifa-tf-bootstrap/bootstrap/default.tflock#1794526067565717' 'gs://comfforts-369117-aifa-tf-bootstrap/bootstrap/default.tflock#1794526071521229' 'gs://comfforts-369117-aifa-tf-bootstrap/bootstrap/default.tfstate#1794342907433375' 'gs://comfforts-369117-aifa-tf-bootstrap/bootstrap/default.tfstate#1794342924481891' 'gs://comfforts-369117-aifa-tf-bootstrap/bootstrap/default.tfstate#1794418555346751' --project=comfforts-369117
gcloud storage rm 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794343250255586' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794343251371157' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794343963474314' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794343974346885' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794344053487797' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794344070337165' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794344091409388' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794344100967816' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794344160117195' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794344170202464' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794344173252031' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794345361013768' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794346054186477' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794346074697609' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794346084138209' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794346578089944' --project=comfforts-369117
gcloud storage rm 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794346598689474' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794346618253288' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794418585321335' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794418600319354' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794440651194141' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794440674089938' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794497086118364' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794497098605987' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794521252433758' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794521264863987' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794521487603236' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794521504383181' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794523272146976' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794523285789599' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794524033827263' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794524055633669' --project=comfforts-369117
gcloud storage rm 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794524469290440' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794524482817506' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794526074308587' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794526086874760' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794526279450881' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tflock#1794526292047245' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tfstate#1794343250421829' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tfstate#1794343999807037' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tfstate#1794344023267198' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tfstate#1794344024997947' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tfstate#1794344071057999' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tfstate#1794344101704727' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tfstate#1794344172444827' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tfstate#1794346083483267' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tfstate#1794346610522690' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tfstate#1794418600835073' --project=comfforts-369117
gcloud storage rm 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tfstate#1794440674578676' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tfstate#1794497099111567' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tfstate#1794521273379976' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tfstate#1794521504897883' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tfstate#1794523286308556' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tfstate#1794524056130764' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tfstate#1794524483408351' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tfstate#1794526087368051' 'gs://comfforts-369117-aifa-tf-bootstrap/shared/default.tfstate#1794526292538206' --project=comfforts-369117
```

Repeat the version listing. Expect an empty bucket before deleting it.

```text
gcloud storage ls --all-versions --recursive gs://comfforts-369117-aifa-tf-bootstrap --project=comfforts-369117
```

Delete the empty bucket. Verify the active bucket listing succeeds and returns no rows.

```text
gcloud storage buckets delete gs://comfforts-369117-aifa-tf-bootstrap --project=comfforts-369117
gcloud storage buckets list --project=comfforts-369117 --filter='name="comfforts-369117-aifa-tf-bootstrap"' --format='table(name)'
```

### Record soft-delete expiry

The active listings verify removal. Google retains soft-deleted data through the provider's hard-deletion time. Record that time for each bucket, alongside the successful deletion and verification output. [Cloud Storage soft-delete lifecycle](https://docs.cloud.google.com/storage/docs/use-soft-deleted-buckets)

```text
gcloud storage ls --buckets --soft-deleted --full gs://comfforts-369117-aifa-tf-production gs://comfforts-369117-aifa-tf-staging gs://comfforts-369117-aifa-tf-bootstrap --project=comfforts-369117
```

## Record the result

Record the UTC time, manifest ID, each completed or failed action, its verification result, and the separate OAuth console outcome. Re-inventory any remaining targets after a partial failure before continuing.
