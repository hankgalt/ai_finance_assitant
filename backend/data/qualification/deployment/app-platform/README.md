# App Platform adoption fixtures

These files are deterministic M12 inputs and expected outputs. They test Finance Assistant's
consumption of the App Platform Version 3 integration bundle, construction of one complete
Application Handoff Request v1, canonical digest rules, and fail-before-mutation detachment guard.
The fixtures are credential-free by default; the explicitly named live attachment-plan fixture
tests only the live-provider plan-policy boundary with synthetic, non-secret values.

Every project number, service reference, revision, digest binding, and timestamp in this directory
is synthetic. The fixtures do not describe a selected GCP project, deployed Cloud Run service,
active Registration Generation, accepted detachment, Candidate Qualification, or Release
Qualification.

`foundation-plan-input.staging.synthetic.v1.json` supplies deterministic non-secret inputs for the
M12-W3 credential-free Terraform plan. Its referenced
`finance-infrastructure-integration-input.staging.synthetic.v1.json` is the exact digest-bound
application projection of the synthetic Platform bundle; infrastructure never imports the backend
or revalidates the external bundle. The resulting plan may contain only Finance-owned state,
delivery, identity, budget, secret metadata, Cloud SQL PSC, private DNS, migration, and retention
resources. It is never an apply input and authorizes no cloud or platform operation.

`attachment-plan-input.staging.synthetic.v1.json` supplies the complete synthetic M12-W4
attachment configuration, infrastructure input, and successful migration readback. The provider
fixture models the separate `finance-backend` and `finance-frontend` services and their IAM
policies. The expected normalized readback proves that both targets pass together;
`handoff-intent.staging.synthetic.v1.json` adds only application-level catalogue and revision
choices. The expected Application Handoff Request is compiled from that intent plus the complete
readback, never from operator-authored target claims. All files remain synthetic and inactive.

`attachment-plan-input.staging.live.synthetic.v1.json` supplies a deterministic, non-secret live
profile policy case. It is neither M12-W5 qualification evidence nor a permissible Terraform apply
input.

Live M12-W5 operator inputs do not reuse this flat synthetic envelope. They are generated into one
ignored, owner-private transaction under
`.operator-records/staging/{candidate|release|dirty}/<deployment-id>/`. Dirty transactions are
staging-only tests and never become qualification evidence.
The immutable intent, runtime profile, attachment resolution, validated-plan and apply-result
metadata follow `finance-deployment-operator-records.v1`; Platform/integration/handoff/readback
documents and Terraform plan assets remain private files referenced by digest. No fixture here is
an operator record or a permissible live apply input.

The external App Platform schema digests, current Finance deployment schemas, live-provider policy
inputs, and the exact historical M12-W5 r42 Candidate reference are pinned by
`contracts/deployment/app-platform-compatibility.v1.json`. That reference is not inherited by a
successor revision. The Finance-owned adoption, profile progression, and ownership boundary are in
`contracts/deployment/app-platform-adoption.v1.json`.
