# M13.1 — App Platform rollback/restoration qualification

Sequence: `018`

[Implementation plan index](../04_implementation_plan.md) · Required predecessor:
[M13](017_M13_app_platform_production_activation.md) · Independent planned milestone:
[M14](019_M14_former_project_residual_cleanup.md)

Status: **Planned — not implemented; M13 is the required predecessor. App Platform
rollback/restoration has not been qualified.**

Scope: PR-018; ADR-031, ADR-036; lifecycle-recovery extension to EVAL-21

## Outcome

After M13 completes, qualify App Platform whole-generation rollback and restoration as a result
distinct from the completed staging and production Application Release
qualifications. Bind the exact accepted Platform source, active Registration Generation, retained
live-enabled predecessor, and target environment; verify the predecessor during rollback and the
selected generation after restoration through provider readback; and preserve accepted
`qualification-evidence.v1`.

M13.1 neither depends on nor audits the former project. It authorizes no former-project cleanup,
does not implement or test Feature Entitlement, does not change provider access by Principal, and
does not create or restore a credential-free production profile.

## Dependencies and entry gates

- M13 production activation is complete at exact accepted Finance and Platform revisions.
- The owner has selected the exact accepted App Platform source, active generation, retained
  predecessor, target environment, maintenance window, and suspension/recovery posture. Both
  generations are live-enabled and independently valid; M13.1 does not restore credential-free.
- App Platform's canonical `platform-qualify` interface and accepted
  `qualification-evidence.v1` contract are available for the selected environment. The operation
  requires its documented exact confirmations and provider readback; M13 evidence is not a
  substitute.
- The retained predecessor and selected generation have the independently valid registration,
  target, runtime, provider, and recovery posture required by the canonical operation.
- The operator has the approved identity and bounded access required by the App Platform entry
  point, and the exact rollback and restoration confirmations are available.

No lifecycle operation is authorized by this plan alone. A selected source, generation,
predecessor, target environment, or maintenance posture that is missing, stale, ambiguous, or
inconsistent stops the milestone before mutation.

## Execution phases

1. **Select and bind the lifecycle operation:** record the exact accepted Platform source, active
   Registration Generation, retained live-enabled predecessor, target environment, maintenance
   window, suspension/recovery posture, canonical command, and evidence-contract digest.
2. **Validate both generations:** prove through the documented read-only surfaces that the active
   and predecessor generations are independently valid and that the operation will not select a
   credential-free or unrelated generation.
3. **Exercise rollback and restoration:** run the canonical operator command through both exact
   confirmations, verify the predecessor after rollback, restore the selected generation, and
   verify restoration through provider readback.
4. **Record the bounded result:** preserve the accepted `qualification-evidence.v1` result and its
   canonical digest without importing App Platform private state or recording secrets.

This platform lifecycle result neither reruns nor retroactively qualifies a Finance staging or
production Application Release. M14 is independently dependency-ready after M12; M13.1 neither
gates, approves, starts, nor provides evidence for its former-project residual audit or cleanup.

## Acceptance and evidence

M13.1 passes only when accepted `qualification-evidence.v1` binds the exact selected source
revision and Registration Generation digest, records provider-verified
`lifecycle-rollback=pass`, verifies restoration, and returns `verdict=qualified` without secrets.
The currently selected contract schema digest is
`sha256:d011f1442b426d3728aa8c2e674667252fe8b3aa635af9b21f53805aa8fb24dd`.

The delivery record must identify the evaluated Finance and Platform revisions, environment,
active and predecessor generations, canonical command and confirmations, provider readback,
contract and result digests, timestamps, failures, warnings, skips, recovery posture, security and
privacy impact, and known limitations. Its result is M13.1 lifecycle evidence, not M12 or M13
Application Release evidence and not M14 cleanup authority.
