# Former-project residual audit

Observed December 23, 2026 Pacific time (`2026-12-24T00:55Z`–`00:59Z`). Finance source
`d81e158c849c08a06164f0145453c8d98fd36133` governed the readback. The authenticated Google Cloud
and GitHub accounts matched the operators in the November audit. This is M14 phase 1 evidence
under PR-018, ADR-031, ADR-033, and EVAL-21-07/08. The latest checkpoint and remaining gate
are recorded below.
Cleanup actions executed: **0**. Cleanup manifest approved: **none**.

## Findings

| Target | Classification | Fresh readback and comparison |
|---|---|---|
| GCP project `comfforts-369117` (`730340912967`) | Shared/non-Finance | `ACTIVE` with billing enabled. Cloud Asset Inventory returned 227 assets, including Google Maps, BigQuery, Pub/Sub, storage and logging resources. The default VPC remains. The project and project-wide controls are excluded. |
| Public `apps.comfforts.com` | Absent in public DNS | All four delegated authoritative servers returned `NXDOMAIN` with the `aa` flag and zero answers for each of `A`, `AAAA`, and `CNAME` (12 queries). Recursive DNS agreed. The `.com` delegation and public registry RDAP both returned the same four Google Cloud DNS servers. The former GCP project has no Cloud DNS managed zones. |
| Former runtime and edge | Absent in checked scopes | Service-specific reads returned zero Cloud Run services, jobs, and domain mappings in `us-west1`, zero Cloud SQL instances, and zero forwarding rules. The project-wide asset scan returned no Cloud Run, Cloud SQL, load-balancer, certificate, or serverless NEG assets. The network list returned only `default`. No former Finance workload accounts appeared in the asset inventory. |
| `gs://comfforts-369117-aifa-tf-{bootstrap,staging,production}` | Retained recovery material pending disposition | All three buckets still exist with versioning and a seven-day soft-delete policy. Bootstrap has 2 current objects and 73 listed versions (836,362 bytes). Staging has 3 current objects and 167 listed versions (2,487,664 bytes). Production has 0 current objects and 0 listed versions. The five current objects are state snapshots. The current listings contained no lock objects. Counts match November. |
| `us-west1` Artifact Registry `aifa-containers` | Confirmed Finance residue, dependency and retention review pending | The repository remains and reports 19 image digests and 1,607,770,975 bytes, approximately 1.61 GB. The shared Terraform root still declares it. Image preservation and current consumers need review before eligibility for a manifest. |
| `aifa-staging-deploy`, `aifa-production-deploy`, `aifa-stg-github`, `aifa-prod-github` | Confirmed Finance residue, dependency review pending | Both service accounts are enabled, with zero user-managed keys on each. Both pools and their `github` providers report `ACTIVE`. Project IAM contains Finance delivery bindings for `roles/iap.viewer`, `roles/serviceusage.serviceUsageConsumer`, and `roles/viewer`. The shared Terraform root still contains the delivery identities and bindings. |
| Finance repository `staging` and `production` environments | Retained controls, former variable references identified | Staging has 13 variables, 7 with direct former-project markers. Production has 3 variables, all with direct markers. `GCP_PROJECT_ID` is the exact former project in both. The active workflow source still consumes `GCP_WORKLOAD_IDENTITY_PROVIDER` in the cloud-identity smoke job. The remaining six staging variables are historical candidates with value semantics that require verification. GitHub reported zero repository variables and zero repository or environment Actions secrets. |
| Legacy IAP OAuth resources | Unresolved | The historical brand still matched. The legacy OAuth client listing returned zero rows and a deprecation warning. Confirm the client's disposition through Google Auth Platform before classifying it as absent. Secret Manager metadata still reports enabled version `1` of `aifa-staging-iap-oauth-client-secret`. Its dependency on the current identity configuration is unresolved. |
| `Finance Assistant private demo` budget | Confirmed Finance residue, billing review pending | The historical budget ID matches, and its filter selects one project, `730340912967`. A separate Google Maps budget also selects this project and belongs outside Finance cleanup. |
| Historical M11 evidence and November snapshot | Retained evidence | The reviewed repository evidence continues to identify the former deployments and the November comparison baseline. The November cleanup draft remains inactive. |

Google Cloud documents the [project scope and fields for Asset Inventory searches](https://docs.cloud.google.com/sdk/gcloud/reference/asset/search-all-resources)
and the [distinction between delegated authoritative DNS and registrar configuration](https://docs.cloud.google.com/dns/docs/update-name-servers).

The live registry, storage and enabled secret version remain potential billable resources. The
billing check verified the enabled state and budget filters. It established neither recent charges
nor savings from cleanup. Routine readbacks can drift. Exact pre-action verification remains
required before any later approved mutation.

For manifest eligibility, each present Finance candidate with an outstanding dependency,
ownership, billing or retention check is classified as unresolved.

## Terraform comparison

Address-only projection of the five current snapshots agreed with November. The filter retained
serials, managed instance counts, and resource address metadata. Snapshot values were excluded
from the evidence.

| State | Serial | Managed instances | Comparison |
|---|---:|---:|---|
| `bootstrap/bootstrap` | 4 | 3 | The three backend buckets still exist. |
| `bootstrap/shared` | 19 | 36 | Registry, budget, IAP secret metadata, state access, delivery identities and project services remain represented. Shared project services are excluded. |
| `staging/foundation` | 37 | 4 | State still lists the Finance VPC, subnet, private-services address and Service Networking connection. The default network was the only live VPC. These are stale address references, with no live Finance VPC in the checked inventory. |
| `staging/workloads` | 14 | 0 | Agrees with the former-region Cloud Run and project Cloud SQL checks. |
| `staging/edge` | 14 | 0 | Agrees with the forwarding-rule and asset checks. |

## Open readbacks at the initial checkpoint

- **Current App Platform references.** The digest-checked M12 release record for generation 32
  binds a project distinct from `comfforts-369117`. M13 authority records production as pending
  selection. The audit still needs current, Platform-owned staging and production readback for the
  target references. The Finance release snapshot and GitHub variables cannot establish that
  current registration check.
- **Registrar and managed-zone account.** Public delegation and authoritative answers establish
  the public DNS result. Authenticated registrar and DNS-zone control-plane readback remains open.
  The zone is absent from the former project's Cloud DNS inventory.
- **External Qdrant.** The November inventory identifies the former `finance-assistant-demo`
  reference. Current account, collection and key-ownership readback remains open. Qdrant is
  excluded from any cleanup candidate list pending that evidence.
- **Serverless VPC Access.** The former-region connector API returned `SERVICE_DISABLED`.
  Cloud Asset Inventory returned no connector and the checked state addresses do not declare one.
  The service-specific gap is unresolved.
- **Retention and dependencies.** Confirm recovery needs for state versions, images and protected
  evidence, review the observed GitHub workflow dependency, and resolve legacy OAuth ownership
  before any eligible target is put in a new manifest. Shared resources and uncertain targets
  remain excluded.

## Reproduction and results

Readbacks used explicit project, region, repository or DNS selectors. The published record keeps
counts and matching identifiers. It excludes credential values, GitHub variable values, raw
provider responses, Terraform state values, and credential or application data.

- `gcloud projects describe comfforts-369117`, `gcloud billing projects describe comfforts-369117`,
  and `gcloud services list --enabled --project=comfforts-369117` succeeded. The initial sandbox
  invocation could not open the CLI credential store. The authorized read-only retry succeeded.
- `gcloud asset search-all-resources --scope=projects/730340912967
  --billing-project=comfforts-369117` succeeded. The first call inherited a different quota
  project and returned `SERVICE_DISABLED`. The retry named the former project explicitly.
- `gcloud run services list`, `gcloud run jobs list`, and `gcloud beta run domain-mappings list`
  with `--project=comfforts-369117 --region=us-west1` succeeded with zero results. `gcloud sql
  instances list`, `gcloud dns managed-zones list`, `gcloud compute networks list`, and
  `gcloud compute forwarding-rules list` used that project and succeeded. `gcloud compute
  networks vpc-access connectors list` for its former region returned `SERVICE_DISABLED`.
- `gcloud artifacts repositories list` for `us-west1` and `gcloud artifacts docker images list`
  for the exact `aifa-containers` repository succeeded. Exact project IAM, both WIF pool/provider
  pairs, user-managed service-account key counts, the IAP secret's version metadata, and the
  project-filtered billing budgets were read successfully. Legacy `gcloud iap oauth-brands list`
  and `gcloud iap oauth-clients list` both exited zero with deprecation warnings.
- `gcloud storage buckets describe` and `gcloud storage ls --long --recursive` with and without
  `--all-versions` succeeded for the three named Finance buckets. `gcloud storage cat` for each
  exact current `default.tfstate` streamed into a `jq` projection of resource addresses and serials.
  Each pipeline exited zero. No Terraform apply or state update was performed.
- `gh api` read the exact repository's environments, variables and secret counts. An initial
  sandboxed GitHub request could not connect. The authorized retry succeeded.
- `dig` for `A`, `AAAA`, and `CNAME` used the local recursive resolver and `+norecurse` against
  `ns-cloud-b1` through `ns-cloud-b4.googledomains.com`. `dig @a.gtld-servers.net` checked `.com`
  delegation. A `curl` GET to `https://rdap.verisign.com/com/v1/domain/comfforts.com` returned
  matching delegation metadata. The initial sandboxed DNS query could not open a socket. All
  authorized retry queries succeeded.

## December 23 follow-up

Supplemental observations began at `2026-12-24T01:49Z` (December 23 Pacific time), using the same
Finance source revision. This section supersedes the corresponding initial observations where
newer evidence is available.

| Check | Result | Effect on cleanup scope |
|---|---|---|
| App Platform staging | The Platform operator's `platform-status ENVIRONMENT=staging` reported `deployed`, with live Shared Edge source `1a1aa06204e70b9493821d07d6d94bd64f553696`. Its `platform-generation-status` reported generation **35** from the local pointer. The Finance r44 verifier stopped with `App Platform registration record is unavailable or invalid`. Generation 32 was the r44 qualification result. | The active staging registration's exact target set still requires a current Platform-owned readback. Provider status proved the serving source, and local status supplied the generation number. Neither supplied the active target list. |
| App Platform production | The operator reported a disabled production profile with `OWNERSHIP_TRANSFER_REQUIRED`. `platform-generation-status` returned `CURRENT_PROGRESS_GENERATION_RECORD_MISSING`. | The checked production configuration has no verified current production generation. The missing local record cannot establish provider-side absence. A bounded Platform-owned readback remains open. |
| Finance staging workloads | GCP confirmed the r44 destination project number `383884906000`, distinct from the former project. `finance-frontend-00016-6tj` and `finance-backend-00017-qgx` received 100% of their respective services' traffic. The serving backend revision's `AIFA_QDRANT_URL` matches `finance-assistant-demo` and its API key is a Secret Manager reference. The r44 knowledge record also targets that cluster and its file digest matches the release result. | The former Qdrant cluster and its keys are excluded. A current Finance staging dependency is confirmed. The Cloud Run checks corroborate the distinct Finance project but do not identify the full App Platform registration set. |
| Public DNS and Squarespace | Fresh A, AAAA and CNAME queries gave **12 authoritative `NXDOMAIN`** responses. Registry RDAP identifies Squarespace Domains II LLC and the same four delegated servers. The pre-refresh Squarespace DNS page displayed `apps-staging` and no exact `apps` record. A refresh required sign-in before the registrar could be checked live. The former project has no matching Cloud DNS zone. | The former hostname is absent from public DNS. Fresh authenticated registrar-side readback remains open. The `apps-staging` record and shared domain settings are excluded. |
| Qdrant Cloud | The authenticated console confirms that the exact `finance-assistant-demo` Free Tier cluster exists and is **suspended**. It lists two active keys, one read-only and one with cluster management access, and one expired key. The cluster dashboard and a credential-free `/collections` request did not connect, so collections, aliases and key-to-client mapping remain unverified. | Preserve the cluster, collections and all keys. The current staging reference rules them out for M14 cleanup. The readback did not test an application retrieval request. |
| Finance budget and GitHub variables | The former project remains active and billing-enabled. The Finance private-demo budget has a USD 100 configured amount with 50%, 80% and 100% current-spend thresholds. Its only project filter is `730340912967`, with default IAM recipients enabled and no Pub/Sub or monitoring destination configured. Fresh GitHub readback again found seven direct former-project markers in staging and three in production. | Removing the budget would remove a spending alert on a shared, billing-enabled project. Retain pending an owner coverage decision. The identity smoke workflow still reads both legacy WIF and service-account variables, so the delivery variables and live identities remain on hold. |
| Legacy OAuth | The Google Auth Platform Clients page for the former project prompted for additional access. | Legacy client status, identity dependency and secret disposition remain unresolved. |

The registrar's default nameserver suffixes can include `.googledomains.com`. The suffix alone
does not identify a Cloud DNS project or authenticate the registrar settings.
[Squarespace nameserver documentation](https://support.squarespace.com/hc/en-us/articles/4404183898125-Review-change-or-reset-your-domain-s-nameservers)

Qdrant distinguishes console and management permissions from cluster-data permissions.
Control-plane key status does not identify which application consumes a key.
[Qdrant authentication documentation](https://qdrant.tech/documentation/cloud/authentication/)

Additional checkpoints and limitations:

- Platform `status` and `generation-status` exited zero for staging and two for production. The
  first staging status invocation could not read the active runtime source in the sandbox. The
  authorized read-only retry resolved it. The exact Finance verifier for r44 exited one after
  locating the local handoff family but failing to resolve the current registration record.
- `gcloud run services describe` for `finance-frontend` and `finance-backend`, and `gcloud run
  revisions describe finance-backend-00017-qgx`, used the r44 project and `us-west1`. The first CLI
  output projection dropped nested environment entries. A second read used a local allow-listed
  output filter and confirmed the Qdrant match without publishing environment values or keys.
- `gcloud billing budgets describe` for the exact Finance budget and `gh api` for the two exact
  GitHub environments returned current values through metadata-only filters. `gcloud dns
  managed-zones list` returned an empty array for the former project and warned that the filter
  field was absent from the empty result.
- Direct `dig` queries and the Verisign RDAP GET succeeded. The Qdrant endpoint curl returned exit
  35 and no HTTP response. The collection inventory and Squarespace authenticated refresh remain
  pending. No credential payload or browser session material was copied into this evidence.

The owner confirmed that the exact `apps.comfforts.com` record had already been deleted. The
authoritative `NXDOMAIN` responses corroborate the report. The former hostname was classified as
absent. The owner subsequently excluded DNS, including the registrar readback, and Qdrant from
the current audit and manifest.

## Scoped App Platform and GitHub readback

Observed from `2026-12-24T02:04Z` through `02:08Z` (December 23 Pacific time). Finance source
`d81e158c849c08a06164f0145453c8d98fd36133` and live GitHub `main`
`85b252ffc9ef84b23448d0e1963d7eef73c77ef8` were checked. The App Platform checkout, GitHub
`main`, and serving staging source all matched `1a1aa06204e70b9493821d07d6d94bd64f553696`.
This checkpoint supersedes the earlier App Platform and GitHub observations. DNS and Qdrant were
outside its scope.

### App Platform staging

The App Platform operator's `GcloudGenerationProvider.read_active_binding("staging")` selected
the Cloud Run revision receiving 100% of Shared Edge traffic,
`app-platform-edge-g35-172bce9c782f` in `comfforts-platform-non-prod`, `us-west1`.
`LocalRegistrationGenerationControl.reviewed("staging", active.generation_digest)` bound the
reviewed proposal to the live revision, source, and immutable object generation. The operator
validated the reviewed compiled configuration against the Version 2 contract, recomputed its
canonical SHA-256, and re-read the live binding to check for drift.

- Registration Generation **35**, generation digest
  `sha256:172bce9c782fa2fe8eee7a394aa8354d63789f60d7ec32c572d77ff6c9a181ef`.
- Compiled configuration digest
  `sha256:dc8cd8c7252c4adaddece6830f74465e94857324fb51a32866cd56c203040029`.
- **Zero** former-project references among **9 active attachments across 6 routes**. The Finance
  `web` and `api` targets point to `finance-frontend` and `finance-backend` in project number
  `383884906000`, region `us-west1`.

The first direct `gcloud storage cat` of the bound object generation failed with provider exit 1
and `GENERATION_SOURCE_UNAVAILABLE`. The reviewed-generation readback and repeated live binding
check succeeded. The published evidence contains only the projected bindings and counts.

### App Platform production

`make platform-status ENVIRONMENT=production` exited 2 with `OWNERSHIP_TRANSFER_REQUIRED` and
no active runtime source. `make platform-generation-status ENVIRONMENT=production` exited 2 with
`CURRENT_PROGRESS_GENERATION_RECORD_MISSING`. The accepted disabled production profile specifies
no production project. The App Platform GitHub repository's environment inventory returned no
`production` environment.

`gcloud run services list --project=comfforts-369117 --platform=managed --format=json` and
`gcloud asset search-all-resources --scope=projects/730340912967 --billing-project=comfforts-369117
--asset-types=run.googleapis.com/Service --format=json` each returned zero services after
correcting an invalid output projection on the first Cloud Run call. The equivalent Cloud Run
list in `comfforts-platform-non-prod` returned one edge service, the staging revision verified
above. These checks cover the two named projects. With no separately selected production
provider project, an independent production registration or provider-absence readback remains
unverified. The cleanup execution gate stays closed.

### GitHub legacy project variables

The owner confirmed that the new deployment uses `FA_GCP_PROJECT_ID` and the legacy
`GCP_PROJECT_ID` is unused. The exact GitHub variable GET and paginated environment-list checks
succeeded for both `staging` and `production`. Each contains one `GCP_PROJECT_ID` matching
`comfforts-369117`, last updated `2026-11-12T23:30:26Z`. `git grep -n -w GCP_PROJECT_ID`
found no executable reference at the audited Finance revisions. The current cloud-identity
workflow reads `FA_GCP_PROJECT_ID` and still uses the existing WIF provider and service account
variables. Other variables, the environments, and their protections are outside the proposal.

The [exact cleanup manifest draft](former-project-cleanup-manifest-2026-12-23.review.v1.json)
contains only the two legacy variable deletions as proposed steps, with exact preflight, removal,
absence checks, and recovery commands. It has zero executable steps and awaits the production
entry-gate readback and separate approval of the eligible manifest. All former-project cloud
resources are held or excluded. No cleanup was executed.

### Repository verification

- `UV_CACHE_DIR=<temporary-directory> UV_NO_SYNC=1 UV_OFFLINE=1 make delivery-check
  app-platform-contracts-check` passed on the audit worktree. The delivery gate passed 52 tests.
  The App Platform contracts gate passed 24 handoff tests and 5 detachment tests. The first
  invocation failed to initialize the default uv cache. The retry used a writable temporary cache.
- `cd infrastructure/python && .venv/bin/pytest -q tests/test_registration_verification.py
  tests/test_detachment.py` passed 16 tests. These tests cover the Finance registration and
  detachment controls.
- `git diff --check` passed. Manifest validation checked the audit digest, approval flags, two
  target identities, and command syntax. Read-only GitHub prechecks passed for both variables.
  The absence selectors were checked against present, absent, malformed, and empty results.

## Former deployment cloud asset inventory

Refreshed from `2026-12-24T02:11Z` through `02:13Z` (December 23 Pacific time) for
`comfforts-369117` (`730340912967`). Cloud Asset Inventory returned **227 project assets**.
The table is the Finance-associated subset corroborated by exact provider reads and the former
Terraform ownership records. The project is active, billing-enabled, and shared. DNS and Qdrant
were outside this check.

| Asset | Resource and observed state | M14 disposition |
|---|---|---|
| Artifact Registry | `projects/comfforts-369117/locations/us-west1/repositories/aifa-containers`. 19 digests across 3 packages, about 1.61 GB. The digest inventory is below. | Hold pending image retention and consumer review. |
| Terraform bootstrap state | `gs://comfforts-369117-aifa-tf-bootstrap`. The earlier same-day inventory recorded 2 current objects and 73 listed versions. | Retain as recovery material. |
| Terraform staging state | `gs://comfforts-369117-aifa-tf-staging`. The earlier same-day inventory recorded 3 current objects and 167 listed versions. | Retain as recovery material. |
| Terraform production state | `gs://comfforts-369117-aifa-tf-production`. Current, noncurrent, and soft-deleted object listings were empty. | Hold for explicit Terraform ownership disposition. The bootstrap resource has `prevent_destroy = true` and the shared root references the bucket. |
| Deploy identities | `aifa-staging-deploy@comfforts-369117.iam.gserviceaccount.com` and `aifa-production-deploy@comfforts-369117.iam.gserviceaccount.com` are enabled. The account-level read showed 1 and 2 system-managed keys respectively, with zero user-managed keys for either account. | Hold. The current cloud-identity smoke workflow consumes the legacy delivery identity variables. |
| Workload Identity Federation | Pools `aifa-stg-github` and `aifa-prod-github` under `projects/730340912967/locations/global/workloadIdentityPools`, each with provider `github`. Both pools and both providers are active. | Hold with deploy identities. |
| Project IAM | The earlier exact IAM read recorded Finance delivery role bindings for `roles/iap.viewer`, `roles/serviceusage.serviceUsageConsumer`, and `roles/viewer`. | Hold with deploy identities. Shared IAM controls are excluded. |
| Legacy IAP secret | `projects/730340912967/secrets/aifa-staging-iap-oauth-client-secret`, version `1` enabled. | Hold for legacy OAuth client and identity disposition. No secret payload was requested. |
| Billing budget | `Finance Assistant private demo`, ID `b4b6cd85-fdfe-4d5b-8cf2-a03dc6fa4c02`. USD 100, with thresholds at 50%, 80%, and 100%, filtered to `730340912967`. | Retain the existing alert until its coverage is resolved. Deleting the budget has no direct savings. |
| Former runtime and network | The provider inventory found zero Cloud Run services across the project. Prior scoped reads found zero former-region Cloud Run jobs, zero project Cloud SQL instances, and no Finance load balancer, Finance VPC, or Finance workload service accounts. The default VPC remains. | Absent resources have no cleanup action. The shared default VPC is excluded. |
| Legacy OAuth brand and client | The prior read found the historical brand, the deprecated client list returned zero, and Google Auth Platform required additional access. | Brand excluded. Client disposition unresolved. |

All three state buckets are versioned with a seven-day soft-delete window. Budget readback first
returned `SERVICE_DISABLED` for the inherited quota project. It succeeded after selecting
`comfforts-369117` explicitly as the billing project. Asset and image metadata, account key types,
bucket metadata and object counts, and secret-version metadata were read with
`gcloud asset search-all-resources`, `gcloud artifacts repositories describe`,
`gcloud artifacts docker images list`, `gcloud iam service-accounts keys list`,
`gcloud storage buckets describe`, `gcloud storage ls --all-versions`,
`gcloud storage ls --soft-deleted`, and `gcloud secrets versions describe`, respectively.

### Artifact Registry image digests

All packages below are in `us-west1-docker.pkg.dev/comfforts-369117/aifa-containers`.

| Package | Digest |
|---|---|
| `cloud-sql-proxy` | `sha256:12a5f46eb95d2d9b688db6d58d0cb3306f336c793be179fcf46381c1b614d9f2` |
| `cloud-sql-proxy` | `sha256:13c19b1d51565be0d8f8a29108f9068f44db663d9c8d3539e9a6c4e3d094278d` |
| `cloud-sql-proxy` | `sha256:398ce227f9e5910f92da86fed2189ad9f821267ee14c3b22326381104d4b607e` |
| `cloud-sql-proxy` | `sha256:7d156a5c466e31596afd6c8ed134f19c207a297418392fdad2686524ca4e7a3c` |
| `cloud-sql-proxy` | `sha256:adcbb6a16e70236f26902b7d986008df118923558839062f6d26832c5f200078` |
| `finance-assistant-backend` | `sha256:120eea362ef13a5220f5a8973bd4d4b150591271e1c02c526c87f533460887c3` |
| `finance-assistant-backend` | `sha256:1d199fd41ffc8a9c02be8cf725b93ecfd3e41d272509296de3113ee13741ab69` |
| `finance-assistant-backend` | `sha256:41dc922b1efe9fedb78b57749702d3388d49e11969b81233f6bc0ae3b614604c` |
| `finance-assistant-backend` | `sha256:4aa1d60309c0c378a501e5c2ea8bd1cdc8d943cf69b14d12847c22c084a2ddc3` |
| `finance-assistant-backend` | `sha256:55c660cb349ad60d089f9cc9e3c4a8cb236b0d6cac8ace0c8e5c6895d492576c` |
| `finance-assistant-backend` | `sha256:654eb7312b01bc2d07ed5bc408b4a96a5ef11246834c8b40d4f2fe96331c4126` |
| `finance-assistant-backend` | `sha256:69a5eb8836a49597c18a1a8b28054398bdd079329504cb76191bf64b5401cab4` |
| `finance-assistant-backend` | `sha256:ba9aed75548c17a1a3a0f6efe5b30ffc023d49a9fb44fe1eafb364f773bfaab1` |
| `finance-assistant-frontend` | `sha256:64ad55a381c1b2cbf997b0021be46ceb10eecea81882d0754d178b966b32f3d4` |
| `finance-assistant-frontend` | `sha256:8b702b14ad0c039c95fe4b7055bd1ae15c03ea5d52c6b7ec21ac7c17936441af` |
| `finance-assistant-frontend` | `sha256:bd27e05ef7d45ff0a6060615472181840f246d77d8f441d6805d64cdda9f8531` |
| `finance-assistant-frontend` | `sha256:ef424caaa534735a9428ec57ccda618b358a1072f86b01418a2a9db54bbe653a` |
| `finance-assistant-frontend` | `sha256:f9f9be196cdd3c87a0af4db81a8b68f047495c1ae8c7bcc98f695031e4a7ad70` |
| `finance-assistant-frontend` | `sha256:fd06f68b2bb6ce3e04154dc181aa23e8c3bce18101a49426c43b7f319e09bd83` |
