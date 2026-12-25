"""Repository-owned delivery, provenance, and short-lived identity controls."""

from __future__ import annotations

import json
import re
import tomllib
from datetime import date, timedelta
from pathlib import Path
from typing import Any, cast

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKFLOW_ROOT = REPO_ROOT / ".github/workflows"
DELIVERY_CONTRACT = REPO_ROOT / "contracts/deployment/delivery-policy.v1.json"
DEPENDENCY_AUDIT_EXCEPTIONS = REPO_ROOT / "contracts/deployment/dependency-audit-exceptions.v1.json"
APP_PLATFORM_IMAGE_POLICY = REPO_ROOT / "contracts/deployment/app-platform-images.v1.json"
DELIVERY_EVIDENCE = REPO_ROOT / "backend/artifacts/release/deployment/delivery-controls.v1.json"
APP_PLATFORM_HANDOFF = REPO_ROOT / "docs/integrations/app_platform_migration_handoff.md"
APP_PLATFORM_ASSETS = REPO_ROOT / "docs/integrations/app_platform_migration_assets.md"
APP_PLATFORM_STARTING_PROMPT = (
    REPO_ROOT / "docs/integrations/app_platform_migration_starting_prompt.md"
)
APP_PLATFORM_M12_PLAN = REPO_ROOT / "docs/plans/016_M12_app_platform_staging_adoption.md"
APP_PLATFORM_M13_PLAN = REPO_ROOT / "docs/plans/017_M13_app_platform_production_activation.md"
APP_PLATFORM_M13_1_PLAN = (
    REPO_ROOT / "docs/plans/018_M13_1_app_platform_rollback_restoration_qualification.md"
)
APP_PLATFORM_M14_PLAN = REPO_ROOT / "docs/plans/019_M14_former_project_residual_cleanup.md"
FORMER_PROJECT_AUDIT = (
    REPO_ROOT
    / "backend/artifacts/release/deployment/former-project-residual-audit-2026-11-30.v1.json"
)
FORMER_PROJECT_CLEANUP_DRAFT = (
    REPO_ROOT
    / "backend/artifacts/release/deployment/former-project-cleanup-manifest-2026-11-30.v1.json"
)
GITLEAKS_IGNORE = REPO_ROOT / ".gitleaksignore"
FORMER_PROJECT_CLEANUP_GITLEAKS_FINGERPRINT = (
    "ab0b3b83ff7e8cc17713d184bf7860c0a0b913c5:"
    "backend/artifacts/release/deployment/"
    "former-project-cleanup-manifest-2026-11-30.v1.json:generic-api-key:113"
)
APP_PLATFORM_REVIEW_REVISION = "22f32da94854bbc265d40c8125f56b4efbbe7558"
ACTION_REF = re.compile(r"^\s*-?\s*uses:\s*([^\s#]+)(?:\s+#.*)?$", re.MULTILINE)
IMMUTABLE_ACTION_REF = re.compile(r"^[^@]+@[0-9a-f]{40}$")
PINNED_PNPM_SETUP = re.compile(
    r"- uses: pnpm/action-setup@73e46992e05b19abd31f2f3c20e0e7370d762115 # v6\.1\.1\n"
    r"\s+with:\n"
    r"\s+version: 11\.25\.0(?:\n|$)"
)
GITLEAKS_WITH_AUTOMATIC_TOKEN = re.compile(
    r"- uses: gitleaks/gitleaks-action@[0-9a-f]{40}[^\n]*\n"
    r"\s+env:\n"
    r"\s+GITHUB_TOKEN: \$\{\{ github\.token \}\}(?:\n|$)"
)
PINNED_TRIVY_ACTION = "aquasecurity/trivy-action@ed142fd0673e97e23eac54620cfb913e5ce36c25 # v0.36.0"
PINNED_TRIVY_VERSION = "version: v0.76.2"


def _contract() -> dict[str, Any]:
    return cast(
        dict[str, Any],
        json.loads(DELIVERY_CONTRACT.read_text(encoding="utf-8")),
    )


def _workflow(name: str) -> str:
    return (WORKFLOW_ROOT / name).read_text(encoding="utf-8")


def _pinned_stage_image(dockerfile: str, image_pattern: str, stage: str) -> str:
    images: list[str] = re.findall(
        rf"^FROM ({image_pattern}@sha256:[0-9a-f]{{64}}) AS {stage}$",
        dockerfile,
        re.MULTILINE,
    )
    assert len(images) == 1, f"expected one digest-pinned {stage} stage on {image_pattern}"
    return images[0]


def _assert_container_image_policy(backend: str, frontend: str) -> None:
    """Assert immutable build stages and explicit runtime security upgrades.

    ``backend`` and ``frontend`` are complete Dockerfile contents. The helper has no
    side effects; it fails when a stage, digest, non-root runtime boundary, copied
    artifact, or repository-qualified Debian security pin is absent. External image
    availability and vulnerability-database state remain the container scan's
    authority rather than this deterministic source-contract check.
    """
    security_upgrades = (
        "bsdutils=1:2.38.1-5+deb12u4",
        "libblkid1=2.38.1-5+deb12u4",
        "libc-bin=2.36-9+deb12u15",
        "libc6=2.36-9+deb12u15",
        "libmount1=2.38.1-5+deb12u4",
        "libsmartcols1=2.38.1-5+deb12u4",
        "libuuid1=2.38.1-5+deb12u4",
        "login=1:4.13.1+dfsg1-0+deb12u1",
        "mount=2.38.1-5+deb12u4",
        "passwd=1:4.13.1+dfsg1-0+deb12u1",
        "util-linux=2.38.1-5+deb12u4",
        "util-linux-extra=2.38.1-5+deb12u4",
    )
    backend_builder = _pinned_stage_image(
        backend,
        r"python:3\.12\.\d+-slim-bookworm",
        "builder",
    )
    backend_runtime = _pinned_stage_image(
        backend,
        r"python:3\.12\.\d+-slim-bookworm",
        "runtime",
    )
    assert backend_builder == backend_runtime
    assert len(re.findall(r"^FROM ", backend, re.MULTILINE)) == 2
    assert re.search(r"^ARG UV_VERSION=\d+\.\d+\.\d+$", backend, re.MULTILINE)
    runtime_stage = backend.split(f"FROM {backend_runtime} AS runtime", maxsplit=1)[1]
    assert "pip install" not in runtime_stage
    assert "uv sync" not in runtime_stage
    assert "COPY --from=builder --chown=10001:10001 /app /app" in runtime_stage
    assert (
        "COPY --from=builder --chown=10001:10001 /opt/fastembed-cache "
        "/opt/fastembed-cache" in runtime_stage
    )
    assert "USER 10001:10001" in backend
    assert "HF_HUB_OFFLINE=1" in backend
    assert "FastEmbedEncoder" in backend
    assert "zlib1g=1:1.2.13.dfsg-1+deb12u1" in runtime_stage
    assert all(package in runtime_stage for package in security_upgrades)

    _pinned_stage_image(
        frontend,
        r"node:24\.\d+\.\d+-alpine3\.24",
        "build",
    )
    frontend_builder = _pinned_stage_image(
        frontend,
        r"python:3\.12\.\d+-slim-bookworm",
        "verifier-builder",
    )
    frontend_runtime = _pinned_stage_image(
        frontend,
        r"python:3\.12\.\d+-slim-bookworm",
        "runtime",
    )
    assert frontend_builder == frontend_runtime
    assert len(re.findall(r"^FROM [^\n]+@sha256:[0-9a-f]{64}", frontend, re.MULTILINE)) == 3
    frontend_runtime_stage = frontend.split(f"FROM {frontend_runtime} AS runtime", maxsplit=1)[1]
    assert "pip install" not in frontend_runtime_stage
    assert "uv sync" not in frontend_runtime_stage
    assert "COPY --from=verifier-builder --chown=10001:10001 /app /app" in frontend
    assert "COPY --from=build --chown=10001:10001 /workspace/frontend/dist /app/frontend" in (
        frontend
    )
    assert "USER 10001:10001" in frontend
    assert "ai_finance_assistant.frontend_runtime:create_live_frontend_runtime" in frontend
    assert "infrastructure/container/frontend/runtime/uv.lock" in frontend
    assert "COPY backend/pyproject.toml" not in frontend
    assert "COPY contracts/ /workspace/contracts/" in frontend
    assert "zlib1g=1:1.2.13.dfsg-1+deb12u1" in frontend_runtime_stage
    assert all(package in frontend_runtime_stage for package in security_upgrades)


def test_frontend_verifier_runtime_has_a_minimal_independent_lock() -> None:
    runtime_root = REPO_ROOT / "infrastructure/container/frontend/runtime"
    project = tomllib.loads((runtime_root / "pyproject.toml").read_text(encoding="utf-8"))
    lock = (runtime_root / "uv.lock").read_text(encoding="utf-8")

    assert set(project["project"]["dependencies"]) == {
        "fastapi==0.165.2",
        "httpx==0.29.0",
        "pydantic==2.14.4",
        "pydantic-settings==2.16.4",
        "pyjwt[crypto]==2.15.1",
        "uvicorn[standard]==0.55.0",
    }
    for prohibited in ("fastembed", "langgraph", "openai", "qdrant-client", "redisvl"):
        assert f'name = "{prohibited}"' not in lock


def test_delivery_contract_records_activated_identity_and_remaining_gates() -> None:
    contract = _contract()

    assert contract["schema_version"] == "1"
    assert contract["status"] == (
        "identity_and_environment_controls_activated_staging_foundation_provisioned"
    )
    assert contract["repository"] == "hankgalt/ai_finance_assitant"
    assert contract["automated_cloud_deployment_enabled"] is False
    assert contract["long_lived_gcp_credentials_allowed"] is False
    assert contract["identity"]["method"] == "github_oidc_workload_identity_federation"
    assert contract["identity"]["credential_payload_in_github"] is False
    assert contract["identity"]["credential_payload_in_repository"] is False
    assert contract["identity"]["subject_format"] == (
        "repo:OWNER@OWNER-ID/REPO@REPO-ID:environment:ENVIRONMENT"
    )
    assert contract["identity"]["external_configuration_status"] == (
        "provisioned_and_identity_smoke_qualified"
    )
    assert contract["environments"] == {
        "staging": {
            "required_reviewer": "hankgalt",
            "prevent_self_review": False,
            "deployment_branch": "main",
            "external_configuration_status": "configured_smoke_passed",
        },
        "production": {
            "required_reviewer": "hankgalt",
            "prevent_self_review": False,
            "deployment_branch": "main",
            "external_configuration_status": "configured_smoke_passed",
        },
    }
    assert contract["deployment_images"] == {
        "source_registry": "ghcr.io",
        "registry": "us-west1-docker.pkg.dev/comfforts-369117/aifa-containers",
        "manifest_copy": "digest_preserving",
        "mixed_registry_hosts_allowed": False,
    }


def test_delivery_evidence_is_capability_owned_and_truthful_about_activated_controls() -> None:
    evidence = json.loads(DELIVERY_EVIDENCE.read_text(encoding="utf-8"))

    assert evidence["schema_version"] == "1"
    assert evidence["status"] == "repository_controls_and_cloud_identity_qualified"
    assert evidence["secret_payloads_recorded"] is False
    assert evidence["cloud_resources_mutated"] is True
    assert evidence["github_repository_settings_mutated"] is True
    assert [item["run_id"] for item in evidence["github_qualification"]] == [
        42887806884,
        42887806684,
        42887435575,
        42887806753,
    ]
    assert all(item["result"].startswith("passed") for item in evidence["github_qualification"])
    maintenance = evidence["container_scan_maintenance"][-1]
    assert maintenance["date"] == "2026-11-29"
    assert maintenance["triggering_main_run"]["run_id"] == 46297837206
    assert maintenance["prior_frontend_run"]["run_id"] == 44589456582
    assert maintenance["remediation"]["pull_request_job_permissions"] == ["contents:read"]
    assert maintenance["remediation"]["main_only_publish_and_attest"] is True
    assert maintenance["local_qualification"]["platforms"] == [
        "linux/arm64",
        "linux/amd64",
    ]
    assert maintenance["local_qualification"]["backend_high_critical_findings"] == 0
    assert maintenance["local_qualification"]["frontend_high_critical_findings"] == 0
    assert maintenance["github_requalification_pending"] is True
    assert maintenance["secret_payloads_recorded"] is False
    dependabot_maintenance = evidence["dependabot_maintenance"][-1]
    assert dependabot_maintenance["date"] == "2026-11-29"
    assert dependabot_maintenance["source_pull_requests"] == list(range(74, 85))
    assert dependabot_maintenance["security_alert"] == {
        "number": 1,
        "advisory": "GHSA-g3hv-75wg-m249",
        "cve": "CVE-2026-118764",
        "dependency": "minimatch",
        "affected_version": "10.2.6",
        "resolved_version": "11.0.9",
        "scope": "frontend development dependency",
    }
    assert len(dependabot_maintenance["commit_boundaries"]) == 11
    assert dependabot_maintenance["durable_controls"]["codeql_init_analyze_versions_match"]
    assert dependabot_maintenance["durable_controls"]["dependabot_codeql_group"] == (
        "codeql-actions"
    )
    assert dependabot_maintenance["local_qualification"]["delivery_workflow_tests"] == ("18 passed")
    assert (
        dependabot_maintenance["local_qualification"]["frontend_container_high_critical_findings"]
        == 0
    )
    assert dependabot_maintenance["container_build_repair"]["failed_pull_request_run"] == (
        46309451436
    )
    assert "pnpm-workspace.yaml" in dependabot_maintenance["container_build_repair"]["cause"]
    assert dependabot_maintenance["github_requalification_pending"] is True
    assert dependabot_maintenance["secret_payloads_recorded"] is False
    assert dependabot_maintenance["cloud_resources_mutated"] is False
    assert [item["run_id"] for item in evidence["identity_smoke_qualification"]] == [
        42903648350,
        42906846762,
        42903653548,
    ]
    assert evidence["external_qualification_pending"] == [
        "Terraform workflow qualification after this branch is merged",
        "Cloud SQL real-service migration, retention, backup/restore, and recovery qualification",
        "staging workload, IAP/load-balancer, no-direct-bypass, deployment, and "
        "rollback qualification",
    ]


def test_workflows_are_known_and_third_party_actions_are_immutable() -> None:
    expected = {
        "ci.yml",
        "cloud-identity-smoke.yml",
        "images.yml",
        "security.yml",
        "terraform.yml",
    }
    observed = {path.name for path in WORKFLOW_ROOT.glob("*.yml")}
    assert observed == expected

    for path in WORKFLOW_ROOT.glob("*.yml"):
        content = path.read_text(encoding="utf-8")
        assert "pull_request_target:" not in content
        assert "runs-on: self-hosted" not in content
        references = ACTION_REF.findall(content)
        assert references
        assert all(IMMUTABLE_ACTION_REF.fullmatch(reference) for reference in references)


def test_app_platform_migration_reviews_are_supporting_and_external() -> None:
    handoff = APP_PLATFORM_HANDOFF.read_text(encoding="utf-8")
    assets = APP_PLATFORM_ASSETS.read_text(encoding="utf-8")
    starting_prompt = APP_PLATFORM_STARTING_PROMPT.read_text(encoding="utf-8")
    m12_plan = APP_PLATFORM_M12_PLAN.read_text(encoding="utf-8")
    m13_plan = APP_PLATFORM_M13_PLAN.read_text(encoding="utf-8")
    m13_1_plan = APP_PLATFORM_M13_1_PLAN.read_text(encoding="utf-8")
    m14_plan = APP_PLATFORM_M14_PLAN.read_text(encoding="utf-8")
    former_project_audit = json.loads(FORMER_PROJECT_AUDIT.read_text(encoding="utf-8"))
    cleanup_draft = json.loads(FORMER_PROJECT_CLEANUP_DRAFT.read_text(encoding="utf-8"))
    normalized_handoff = " ".join(handoff.split())
    normalized_assets = " ".join(assets.split())
    normalized_prompt = " ".join(starting_prompt.split())
    normalized_m12_plan = " ".join(m12_plan.split())
    normalized_m13_plan = " ".join(m13_plan.split())
    normalized_m13_1_plan = " ".join(m13_1_plan.split())
    normalized_m14_plan = " ".join(m14_plan.split())

    assert (
        "Status: **Reviewed supporting input — partially adopted into current Finance authority**"
        in handoff
    )
    assert "PR-018, ADR-031 through" in normalized_handoff
    assert "Where this review differs, those adopted documents control." in normalized_handoff
    assert APP_PLATFORM_REVIEW_REVISION in handoff
    assert "apps-staging.comfforts.com/finance_assistant" in handoff
    assert "Finance Assistant—not App Platform—uses Finance-owned Terraform" in normalized_handoff
    assert "Status: **Historical supporting inventory — superseded as current authority**" in assets
    assert "Historical disposition: **Superseded; do not use as current instructions.**" in assets
    assert APP_PLATFORM_REVIEW_REVISION in assets
    assert "Mandatory teardown-script safety boundary" in assets
    assert "fail closed **before any Terraform initialization" in normalized_assets
    assert "Registration Generation" in normalized_assets
    assert "references the Finance attachments" in normalized_assets
    assert "X-Comfforts-Verified-Identity" in normalized_assets
    assert (
        "only the platform repository's separately approved operator workflow" in normalized_assets
    )
    assert (
        "Status: **Historical proposal — superseded and inactive; do not execute**"
        in starting_prompt
    )
    assert "Do not use the prompt below for current work." in normalized_prompt
    assert "Start from the adopted M12 authority" in normalized_prompt
    assert "Status: **Complete — Work-Items M12-W0 through M12-W6 passed" in normalized_m12_plan
    assert "20261208T220513Z-1781e071ae32-r44" in m12_plan
    assert "1781e071ae32f67e479e8c46bc8bf4f1add4f61d" in m12_plan
    assert "1a1aa06204e70b9493821d07d6d94bd64f553696" in m12_plan
    assert "Before M12-W1 begins" in m12_plan
    assert "accepted into the protected" in normalized_m12_plan
    assert "integration branch" in normalized_m12_plan
    assert "M12-W0 requires no App Platform source" in normalized_m12_plan
    assert "fail-before-mutation destruction guards" in normalized_m12_plan
    assert "cloud mutation" in normalized_m12_plan
    assert "activates neither if either is missing" in normalized_m12_plan
    assert "Candidate evidence is never release evidence" in normalized_m12_plan
    assert "Qualification-neutral Documentation Change" in normalized_m12_plan
    assert "does not become a Candidate Source" in normalized_m12_plan
    assert "descendant documentation revision is not qualified" in normalized_m12_plan
    assert "A pull request's base branch does not make its head revision" in normalized_m12_plan
    assert "staging Release Qualification" in normalized_m12_plan
    assert "Its branch SHA is not release-qualified" in normalized_m12_plan
    assert "no Terraform apply is required" in normalized_m12_plan
    assert "no Cloud Run attachment is deployed" in normalized_m12_plan
    assert "no App Platform registration exists" in normalized_m12_plan
    assert "Status: **In progress — M12 staging adoption is complete" in normalized_m13_plan
    assert "No production activation or qualification has run" in normalized_m13_plan
    assert "production Release Qualification" in " ".join(m13_plan.split())
    assert "Required predecessor:" in m13_1_plan
    assert "M13" in m13_1_plan
    assert "Planned — not implemented; M13 is the required predecessor" in normalized_m13_1_plan
    assert "platform-qualify" in m13_1_plan
    assert "qualification-evidence.v1" in m13_1_plan
    assert "## Audit scope" not in m13_1_plan
    assert "Required predecessor:" in m14_plan
    assert "M12" in m14_plan
    assert "Independent of:" in m14_plan
    assert "M13" in m14_plan
    assert "M13.1" in m14_plan
    assert "In progress — active GCP removals verified" in normalized_m14_plan
    assert "M14 is independent of M13 and M13.1" in normalized_m14_plan
    assert "The owner confirmed deletion of the historical OAuth client" in normalized_m14_plan
    assert "## Audit scope" in m14_plan
    assert "platform-qualify" not in m14_plan
    assert "qualification-evidence.v1" not in m14_plan
    assert former_project_audit["status"] == "preliminary_m12_supporting_snapshot_m14_not_started"
    assert former_project_audit["authority"]["preparation_milestone"] == "M12"
    assert cleanup_draft["status"] == ("inactive_m12_draft_m14_not_started_no_commands_authorized")
    assert cleanup_draft["guardrails"]["m13_completion_required"] is True
    assert cleanup_draft["approval"]["approved"] is False
    assert not (REPO_ROOT / "apps-platform").exists()
    assert not (WORKFLOW_ROOT / "apps-platform-ci.yml").exists()


def test_ci_runs_credential_free_checks_and_real_postgres_qualification() -> None:
    workflow = _workflow("ci.yml")

    assert "permissions:\n  contents: read" in workflow
    assert "uv sync --frozen" in workflow
    assert "pnpm install --frozen-lockfile" in workflow
    assert "ruff format --check" in workflow
    assert "ruff check" in workflow
    assert "mypy" in workflow
    assert "python -m pytest -q" in workflow
    assert "AIFA_TEST_POSTGRES_DSN" in workflow
    assert "pytest -q -m postgres tests/test_managed_persistence.py" in workflow
    assert "pnpm format:check" in workflow
    assert "pnpm lint" in workflow
    assert "pnpm typecheck" in workflow
    assert "pnpm test" in workflow
    assert "pnpm build" in workflow
    assert "postgres:17.11-alpine3.23@sha256:" in workflow


def test_pnpm_setup_is_explicit_when_package_manifest_is_not_at_repo_root() -> None:
    for workflow_name in ("ci.yml", "security.yml"):
        workflow = _workflow(workflow_name)
        assert PINNED_PNPM_SETUP.search(workflow), workflow_name


def test_security_pipeline_covers_dependencies_secrets_code_and_images() -> None:
    security = _workflow("security.yml")
    images = _workflow("images.yml")

    assert "dependency-review-action" in security
    assert "pip-audit==" in security
    assert "pnpm audit --prod" in security
    assert "gitleaks-action" in security
    assert "github/codeql-action/init" in security
    assert "github/codeql-action/analyze" in security
    assert "aquasecurity/trivy-action" in security
    assert "scan-type: fs" in security
    assert "aquasecurity/trivy-action" in images
    assert "scan-type: image" in images
    assert "actions/attest-build-provenance" in images
    assert "push-to-registry: true" in images
    assert "packages: write" in images
    assert "attestations: write" in images
    assert "id-token: write" in images


def test_temporary_python_audit_exceptions_are_exact_bounded_and_enforced() -> None:
    """Check the approved lock versions, advisory IDs, deadline, and release gate.

    Read the committed exception contract, workflow, and M13 plan without contacting
    advisory services. CI queries the advisory database and fails for an expired
    exception or an additional finding. The exceptions confer no production authority.
    """
    security = _workflow("security.yml")
    contract = json.loads(DEPENDENCY_AUDIT_EXCEPTIONS.read_text(encoding="utf-8"))
    orjson, pillow = contract["exceptions"]
    orjson_advisory_ids = [
        "PYSEC-2026-4403",
        "PYSEC-2026-4404",
        "PYSEC-2026-4405",
        "PYSEC-2026-4406",
    ]
    pillow_advisory_ids = ["GHSA-rr9w-vmjp-9cg9"]
    advisory_ids = orjson_advisory_ids + pillow_advisory_ids
    approved_on = date.fromisoformat(contract["approved_on"])
    expires_on = date.fromisoformat(contract["expires_on"])

    assert contract["schema_version"] == "1"
    assert contract["status"] == "active_temporary_exception"
    assert contract["owner"] == "hankgalt"
    assert contract["approval_scope"] == "ci_dependency_audit_only"
    assert expires_on == date(2027, 1, 14)
    assert expires_on == approved_on + timedelta(days=31)
    assert contract["release_posture"] == ("blocks_new_production_qualification_until_resolved")
    assert _contract()["repository_controls"]["dependency_audit_exceptions"] == (
        "contracts/deployment/dependency-audit-exceptions.v1.json"
    )
    assert (orjson["package"], orjson["version"]) == ("orjson", "3.13.0")
    assert orjson["advisory_ids"] == orjson_advisory_ids
    assert "no patched release" in orjson["reason"].lower()
    assert (pillow["package"], pillow["version"]) == ("pillow", "13.0.0")
    assert pillow["advisory_ids"] == pillow_advisory_ids
    assert pillow["approved_on"] == "2026-12-24"
    assert pillow["expires_on"] == contract["expires_on"]
    assert "no patched release" in pillow["reason"].lower()
    assert "dependency-audit-exceptions.v1.json" in security
    assert "date -u +%F" in security
    assert "grep -Fx 'orjson==3.13.0'" in security
    assert "grep -Fx 'pillow==13.0.0'" in security
    assert re.findall(r"--ignore-vuln\s+(\S+)", security) == advisory_ids
    production_plan = APP_PLATFORM_M13_PLAN.read_text(encoding="utf-8")
    assert "dependency-audit-exceptions.v1.json" in production_plan
    assert "before starting production Candidate or Release Qualification" in production_plan


def test_gitleaks_false_positive_uses_the_immutable_main_history_fingerprint() -> None:
    """Allow only the known public cleanup identifier at its squash-merge identity.

    The historical artifact contains a deletion command naming a Secret Manager
    resource but no secret value. Gitleaks scans the full main history on scheduled
    runs, so its immutable post-squash fingerprint must be present without adding a
    path-wide or rule-wide exclusion that could conceal a later credential.
    """
    ignored_fingerprints = GITLEAKS_IGNORE.read_text(encoding="utf-8")
    cleanup_manifest = json.loads(FORMER_PROJECT_CLEANUP_DRAFT.read_text(encoding="utf-8"))
    cleanup_target = next(
        target
        for target in cleanup_manifest["steps"]
        if target["target_id"] == "finance-iap-oauth-client-and-secret"
    )

    assert ignored_fingerprints.count(FORMER_PROJECT_CLEANUP_GITLEAKS_FINGERPRINT) == 1
    assert cleanup_target["commands"][-1] == (
        "gcloud secrets delete aifa-staging-iap-oauth-client-secret "
        "--project=comfforts-369117 --quiet"
    )


def test_codeql_actions_are_updated_as_one_immutable_revision() -> None:
    security = _workflow("security.yml")
    revisions = re.findall(
        r"uses: github/codeql-action/(?:init|analyze)@([0-9a-f]{40})",
        security,
    )

    assert len(revisions) == 2
    assert len(set(revisions)) == 1


def test_backend_python_floor_excludes_vulnerable_soupsieve_resolution() -> None:
    pyproject = tomllib.loads((REPO_ROOT / "backend/pyproject.toml").read_text(encoding="utf-8"))
    lock = tomllib.loads((REPO_ROOT / "backend/uv.lock").read_text(encoding="utf-8"))
    soupsieve_versions = {
        package["version"] for package in lock["package"] if package["name"] == "soupsieve"
    }

    assert pyproject["project"]["requires-python"] == ">=3.11.5"
    assert soupsieve_versions
    assert all(int(version.split(".", maxsplit=1)[0]) >= 4 for version in soupsieve_versions)


def test_gitleaks_receives_only_the_automatic_read_only_pull_request_token() -> None:
    security = _workflow("security.yml")

    assert GITLEAKS_WITH_AUTOMATIC_TOKEN.search(security)
    assert "pull-requests: read" in security
    assert 'GITLEAKS_ENABLE_COMMENTS: "false"' in security


def test_trivy_scans_pin_a_supported_action_and_scanner_version() -> None:
    security = _workflow("security.yml")
    images = _workflow("images.yml")

    assert security.count(PINNED_TRIVY_ACTION) == 1
    assert security.count(PINNED_TRIVY_VERSION) == 1
    assert images.count(PINNED_TRIVY_ACTION) == 4
    assert images.count(PINNED_TRIVY_VERSION) == 4


def test_image_pipeline_scans_before_exact_candidate_or_main_publish() -> None:
    images = _workflow("images.yml")
    policy = json.loads(APP_PLATFORM_IMAGE_POLICY.read_text(encoding="utf-8"))
    trigger = images.split("permissions:", maxsplit=1)[0]
    pull_request_job = images.split("  build-scan:\n", maxsplit=1)[1].split(
        "  build-scan-publish:\n", maxsplit=1
    )[0]
    publish_job = images.split("  build-scan-publish:\n", maxsplit=1)[1]
    main_push_guard = "github.event_name == 'push' && github.ref == 'refs/heads/main'"
    manual_guard = "github.event_name == 'workflow_dispatch'"

    assert re.search(
        r"^  pull_request:\n    branches: \[main, feat/app-platform-migration\]$",
        trigger,
        re.MULTILINE,
    )
    assert "if: github.event_name == 'pull_request'" in pull_request_job
    assert "permissions:\n      contents: read" in pull_request_job
    assert "packages: write" not in pull_request_job
    assert "attestations: write" not in pull_request_job
    assert "id-token: write" not in pull_request_job
    assert pull_request_job.count("scan-type: image") == 2
    assert "if: github.event_name != 'pull_request'" in publish_job
    assert publish_job.count(main_push_guard) == 4
    assert publish_job.count(manual_guard) == 5
    assert "expected_source_revision:" in trigger
    assert 'test "$GITHUB_SHA" = "$EXPECTED_SOURCE_REVISION"' in publish_job
    assert "attest-build-provenance" in publish_job
    assert policy["publication"]["protected_pull_request_targets"] == [
        "main",
        "feat/app-platform-migration",
    ]
    assert policy["publication"]["required_pull_request_check"] == "build-scan"


def test_cloud_identity_smoke_is_manual_environment_gated_and_keyless() -> None:
    workflow = _workflow("cloud-identity-smoke.yml")

    assert "workflow_dispatch:" in workflow
    assert "environment: ${{ inputs.environment }}" in workflow
    assert "id-token: write" in workflow
    assert "google-github-actions/auth" in workflow
    assert "vars.GCP_WORKLOAD_IDENTITY_PROVIDER" in workflow
    assert "vars.GCP_DEPLOY_SERVICE_ACCOUNT" in workflow
    assert "vars.FA_GCP_PROJECT_ID" in workflow
    assert "vars.FA_GCP_PROJECT_NUMBER" in workflow
    assert "gcloud projects describe" in workflow
    assert "credentials_json" not in workflow
    assert "secrets." not in workflow


def test_container_builds_are_non_root_pinned_and_base_path_scoped() -> None:
    backend = (REPO_ROOT / "infrastructure/container/backend/Dockerfile").read_text(
        encoding="utf-8"
    )
    frontend = (REPO_ROOT / "infrastructure/container/frontend/Dockerfile").read_text(
        encoding="utf-8"
    )
    _assert_container_image_policy(backend, frontend)
    workspace_copy = (
        "COPY frontend/package.json frontend/pnpm-lock.yaml frontend/pnpm-workspace.yaml ./"
    )
    assert workspace_copy in frontend
    assert frontend.index(workspace_copy) < frontend.index("RUN pnpm install --frozen-lockfile")
    assert "AIFA_FRONTEND_STATIC_ROOT=/app/frontend" in frontend
    assert not (REPO_ROOT / "infrastructure/container/frontend/nginx.conf").exists()
    assert '"--no-access-log"' in backend

    compose = (REPO_ROOT / "compose.yaml").read_text(encoding="utf-8")
    image_references = re.findall(r"^\s+image:\s+(\S+)$", compose, re.MULTILINE)
    assert image_references
    assert all(re.search(r"@sha256:[0-9a-f]{64}$", ref) for ref in image_references)


def test_container_policy_accepts_supported_runtime_patch_updates() -> None:
    backend = (REPO_ROOT / "infrastructure/container/backend/Dockerfile").read_text(
        encoding="utf-8"
    )
    frontend = (REPO_ROOT / "infrastructure/container/frontend/Dockerfile").read_text(
        encoding="utf-8"
    )

    updated_backend, backend_updates = re.subn(
        r"python:3\.12\.\d+-slim-bookworm@sha256:[0-9a-f]{64}",
        f"python:3.12.17-slim-bookworm@sha256:{'1' * 64}",
        backend,
    )
    updated_frontend, node_updates = re.subn(
        r"node:24\.\d+\.\d+-alpine3\.24@sha256:[0-9a-f]{64}",
        f"node:24.23.0-alpine3.24@sha256:{'2' * 64}",
        frontend,
    )
    updated_frontend, frontend_python_updates = re.subn(
        r"python:3\.12\.\d+-slim-bookworm@sha256:[0-9a-f]{64}",
        f"python:3.12.17-slim-bookworm@sha256:{'3' * 64}",
        updated_frontend,
    )

    assert (backend_updates, node_updates, frontend_python_updates) == (2, 1, 2)
    _assert_container_image_policy(updated_backend, updated_frontend)


@pytest.mark.parametrize(
    ("dockerfile", "qualified_pattern", "unqualified", "expected_updates"),
    [
        (
            "backend",
            r"python:3\.12\.\d+-slim-bookworm@sha256:[0-9a-f]{64}",
            f"python:3.15.0-slim-bookworm@sha256:{'4' * 64}",
            2,
        ),
        (
            "frontend",
            r"node:24\.\d+\.\d+-alpine3\.24@sha256:[0-9a-f]{64}",
            f"node:26.13.0-alpine3.24@sha256:{'5' * 64}",
            1,
        ),
        (
            "frontend",
            r"python:3\.12\.\d+-slim-bookworm@sha256:[0-9a-f]{64}",
            f"python:3.15.0-slim-bookworm@sha256:{'6' * 64}",
            2,
        ),
    ],
)
def test_container_policy_rejects_unqualified_runtime_line_updates(
    dockerfile: str,
    qualified_pattern: str,
    unqualified: str,
    expected_updates: int,
) -> None:
    backend = (REPO_ROOT / "infrastructure/container/backend/Dockerfile").read_text(
        encoding="utf-8"
    )
    frontend = (REPO_ROOT / "infrastructure/container/frontend/Dockerfile").read_text(
        encoding="utf-8"
    )
    if dockerfile == "backend":
        backend, updates = re.subn(qualified_pattern, unqualified, backend)
    else:
        frontend, updates = re.subn(qualified_pattern, unqualified, frontend)

    assert updates == expected_updates
    with pytest.raises(AssertionError):
        _assert_container_image_policy(backend, frontend)


def test_dependency_updates_and_delivery_ownership_are_repository_owned() -> None:
    """Read the committed delivery configuration and check its update scope.

    All configured locations share one weekly group, and Docker runtime-line
    upgrades still require separate qualification. The check reads local files and
    leaves scheduling and pull request creation to GitHub.
    """
    dependabot = (REPO_ROOT / ".github/dependabot.yml").read_text(encoding="utf-8")
    codeowners = (REPO_ROOT / ".github/CODEOWNERS").read_text(encoding="utf-8")

    update_locations = (
        ("github-actions", "/"),
        ("pip", "/backend"),
        ("pip", "/infrastructure/python"),
        ("npm", "/frontend"),
        ("pip", "/infrastructure/container/frontend/runtime"),
        ("docker", "/infrastructure/container/backend"),
        ("docker", "/infrastructure/container/frontend"),
    )
    weekly_schedule = (
        "multi-ecosystem-groups:\n  weekly-dependencies:\n    schedule:\n      interval: weekly\n"
    )
    assert weekly_schedule in dependabot
    assert dependabot.count("schedule:") == 1
    assert dependabot.count("package-ecosystem:") == len(update_locations)
    for ecosystem, directory in update_locations:
        assert (
            f"  - package-ecosystem: {ecosystem}\n"
            f'    directory: "{directory}"\n'
            '    patterns: ["*"]\n'
            "    multi-ecosystem-group: weekly-dependencies\n"
        ) in dependabot
    backend_docker_updates = dependabot.split(
        'directory: "/infrastructure/container/backend"', maxsplit=1
    )[1].split("- package-ecosystem:", maxsplit=1)[0]
    frontend_docker_updates = dependabot.split(
        'directory: "/infrastructure/container/frontend"', maxsplit=1
    )[1]
    assert "dependency-name: python" in backend_docker_updates
    assert "version-update:semver-major" in backend_docker_updates
    assert "version-update:semver-minor" in backend_docker_updates
    assert "dependency-name: node" in frontend_docker_updates
    assert "version-update:semver-major" in frontend_docker_updates
    assert "dependency-name: python" in frontend_docker_updates
    assert "version-update:semver-minor" in frontend_docker_updates
    for path in ("/.github/workflows/", "/contracts/deployment/", "/infrastructure/"):
        assert f"{path} @hankgalt" in codeowners
