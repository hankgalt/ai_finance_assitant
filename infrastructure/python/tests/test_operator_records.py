"""Immutable Finance deployment-intent and operator-record tests."""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

import pytest

from finance_assistant_infrastructure import deployment_cli
from finance_assistant_infrastructure.environment import (
    FinanceEnvironmentError,
    load_finance_environment,
)
from finance_assistant_infrastructure.integration_input import document_digest
from finance_assistant_infrastructure.operator_records import (
    DATABASE_PRIVILEGE_AMENDMENT_OPERATION_RELATIVE_PATH,
    DATABASE_PRIVILEGE_AMENDMENT_POLICY_RELATIVE_PATH,
    DATABASE_PRIVILEGE_AMENDMENT_RESULT_RELATIVE_PATH,
    DATABASE_PRIVILEGE_AMENDMENT_VERIFICATION_RELATIVE_PATH,
    DATABASE_PRIVILEGE_OPERATION_RELATIVE_PATH,
    DATABASE_PRIVILEGE_POLICY_RELATIVE_PATH,
    DATABASE_PRIVILEGE_RESULT_RELATIVE_PATH,
    DATABASE_PRIVILEGE_VERIFICATION_RELATIVE_PATH,
    IMAGE_PUBLICATION_RELATIVE_PATH,
    INTEGRATION_INPUT_RELATIVE_PATH,
    INTENT_RELATIVE_PATH,
    MIGRATION_READBACK_RELATIVE_PATH,
    PLATFORM_BUNDLE_RELATIVE_PATH,
    RUNTIME_PROFILE_RELATIVE_PATH,
    DatabasePrivilegeAmendmentOperationRecord,
    DatabasePrivilegeAmendmentResultRecord,
    DatabasePrivilegeOperationRecord,
    DatabasePrivilegeResultRecord,
    ImagePublicationRecord,
    OperatorRecordError,
    OperatorRecordStore,
    PlatformIntegrationRecord,
    RepositoryState,
    TerraformApplyRecord,
    ValidatedTerraformPlanRecord,
    build_deployment_intent,
    build_runtime_profile,
    file_digest,
    inspect_repository_state,
    verify_repository_source,
)

REVISION = "5" * 40


class FakeGitRunner:
    """Return exact read-only Git values and retain the bounded command sequence."""

    def __init__(
        self,
        *,
        dirty: bool = False,
        upstream: str = REVISION,
        branch: str = "feat/app-platform-migration",
        tracked_diff: str = "diff --git a/changed.py b/changed.py\n+local change",
    ) -> None:
        self.dirty = dirty
        self.upstream = upstream
        self.branch = branch
        self.tracked_diff = tracked_diff
        self.calls: list[tuple[str, ...]] = []

    def run(self, arguments: Sequence[str], *, cwd: Path) -> str:
        """Return one deterministic response without repository mutation."""

        del cwd
        command = tuple(arguments)
        self.calls.append(command)
        responses = {
            ("rev-parse", "HEAD"): REVISION,
            ("symbolic-ref", "--quiet", "--short", "HEAD"): self.branch,
            ("status", "--porcelain", "--untracked-files=all"): (
                " M changed.py" if self.dirty else ""
            ),
            ("rev-parse", "@{upstream}"): self.upstream,
            (
                "diff",
                "--binary",
                "HEAD",
                "--",
                ".",
                ":(exclude)backend/artifacts/knowledge/**",
            ): self.tracked_diff if self.dirty else "",
            (
                "ls-files",
                "--others",
                "--exclude-standard",
                "-z",
                "--",
                ".",
                ":(exclude)backend/artifacts/knowledge/**",
            ): "",
        }
        return responses[command]


def _candidate_intent(previous: int | None = None):  # type: ignore[no-untyped-def]
    """Return one synthetic approved intent and its bound runtime profile."""

    profile = build_runtime_profile(
        qualification_kind="candidate",
        runtime_overrides={"AIFA_LOG_LEVEL": "INFO"},
    )
    intent = build_deployment_intent(
        qualification_kind="candidate",
        repository_state=RepositoryState(
            revision=REVISION,
            branch="feat/app-platform-migration",
            clean=True,
            pushed=True,
        ),
        project_id="finance-app-staging",
        project_number="123456789012",
        authenticated_gcloud_account="finance-operator@example.com",
        previous_attachment_revision=previous,
        runtime_profile=profile,
        approved_at=datetime(2026, 12, 1, 21, 0, tzinfo=UTC),
    )
    return intent, profile


def test_repository_state_requires_clean_exact_upstream_revision(tmp_path: Path) -> None:
    """Derive the exact Candidate source without allowing dirty or unpushed work."""

    state = inspect_repository_state(FakeGitRunner(), repository_root=tmp_path)

    assert state.revision == REVISION
    assert state.branch == "feat/app-platform-migration"
    with pytest.raises(OperatorRecordError, match="clean working tree"):
        inspect_repository_state(FakeGitRunner(dirty=True), repository_root=tmp_path)
    with pytest.raises(OperatorRecordError, match="pushed"):
        inspect_repository_state(
            FakeGitRunner(upstream="6" * 40),
            repository_root=tmp_path,
        )


def test_dirty_repository_state_binds_clean_or_modified_source_on_any_staging_branch(
    tmp_path: Path,
) -> None:
    """Treat dirty as testing authority rather than a required Git worktree condition."""

    state = inspect_repository_state(
        FakeGitRunner(dirty=True),
        repository_root=tmp_path,
        allow_dirty=True,
    )

    assert state.clean is False
    assert state.pushed is True
    assert state.source_snapshot_digest is not None
    changed = inspect_repository_state(
        FakeGitRunner(dirty=True, tracked_diff="different local source"),
        repository_root=tmp_path,
        allow_dirty=True,
    )
    assert changed.source_snapshot_digest != state.source_snapshot_digest
    clean_main = inspect_repository_state(
        FakeGitRunner(branch="main", upstream="6" * 40),
        repository_root=tmp_path,
        allow_dirty=True,
    )
    assert clean_main.branch == "main"
    assert clean_main.clean is True
    assert clean_main.pushed is False
    assert clean_main.source_snapshot_digest is not None

    class NoUpstreamRunner(FakeGitRunner):
        def run(self, arguments: Sequence[str], *, cwd: Path) -> str:
            if tuple(arguments) == ("rev-parse", "@{upstream}"):
                raise OperatorRecordError("repository state could not be inspected")
            return super().run(arguments, cwd=cwd)

    no_upstream = inspect_repository_state(
        NoUpstreamRunner(branch="local-test"),
        repository_root=tmp_path,
        allow_dirty=True,
    )
    assert no_upstream.branch == "local-test"
    assert no_upstream.clean is True
    assert no_upstream.pushed is False


def test_runtime_environment_accepts_only_non_secret_diagnostic_overrides(
    tmp_path: Path,
) -> None:
    """Keep deployment selectors, generated values, and credentials out of .finance.env."""

    path = tmp_path / ".finance.env"
    path.write_text(
        "AIFA_LOG_LEVEL=INFO\nAIFA_OTEL_EXPORT_ENABLED=false\n",
        encoding="utf-8",
    )

    assert load_finance_environment({}, path) == {
        "AIFA_LOG_LEVEL": "INFO",
        "AIFA_OTEL_EXPORT_ENABLED": "false",
    }

    build_runtime_profile(
        qualification_kind="candidate",
        runtime_overrides={
            "AIFA_OTEL_EXPORTER_OTLP_ENDPOINT": "https://telemetry.example.test/v1/metrics"
        },
    )
    with pytest.raises(ValueError, match="invalid values"):
        build_runtime_profile(
            qualification_kind="candidate",
            runtime_overrides={
                "AIFA_OTEL_EXPORTER_OTLP_ENDPOINT": "https://operator:secret@telemetry.example.test"
            },
        )

    for prohibited in (
        "FA_DEPLOYMENT_STAGE=qualification",
        "FA_BACKEND_IMAGE_DIGEST=sha256:abc",
        "AIFA_PROVIDER_MODE=live",
        "AIFA_OPENAI_API_KEY=secret",
    ):
        path.write_text(prohibited + "\n", encoding="utf-8")
        with pytest.raises(FinanceEnvironmentError, match="unsupported key"):
            load_finance_environment({}, path)


def test_intent_store_is_environment_and_kind_scoped_private_and_immutable(
    tmp_path: Path,
) -> None:
    """Create one atomic private transaction with no mutable latest pointer."""

    root = tmp_path / ".operator-records"
    store = OperatorRecordStore(root)
    intent, profile = _candidate_intent()

    directory = store.write_intent(intent, profile)

    assert directory == root / "staging" / "candidate" / intent.deployment_id
    assert store.find_deployment(intent.deployment_id) == directory
    assert store.latest_attachment_revision() == 1
    assert store.load_intent(directory) == intent
    assert store.load_runtime_profile(directory) == profile
    assert (directory / INTENT_RELATIVE_PATH).stat().st_mode & 0o777 == 0o600
    assert (directory / RUNTIME_PROFILE_RELATIVE_PATH).stat().st_mode & 0o777 == 0o600
    assert not (root / "latest").exists()
    with pytest.raises(OperatorRecordError, match="already exists"):
        store.write_intent(intent, profile)


def test_candidate_and_release_intents_derive_stage_and_enforce_branch() -> None:
    """Keep qualification kind separate from the derived workload stage."""

    candidate, profile = _candidate_intent()
    assert candidate.deployment_stage == "qualification"
    assert profile.provider_mode == "credential_free"

    release_profile = build_runtime_profile(
        qualification_kind="release",
        runtime_overrides={},
    )
    release = build_deployment_intent(
        qualification_kind="release",
        repository_state=RepositoryState(
            revision="6" * 40,
            branch="main",
            clean=True,
            pushed=True,
        ),
        project_id="finance-app-staging",
        project_number="123456789012",
        authenticated_gcloud_account="finance-operator@example.com",
        previous_attachment_revision=1,
        runtime_profile=release_profile,
        approved_at=datetime(2026, 12, 1, 22, 0, tzinfo=UTC),
    )
    assert release.deployment_stage == "staging"
    assert release.attachment_revision == 2

    with pytest.raises(OperatorRecordError, match="invalid"):
        build_deployment_intent(
            qualification_kind="release",
            repository_state=RepositoryState(
                revision="7" * 40,
                branch="feat/not-main",
                clean=True,
                pushed=True,
            ),
            project_id="finance-app-staging",
            project_number="123456789012",
            authenticated_gcloud_account="finance-operator@example.com",
            previous_attachment_revision=1,
            runtime_profile=release_profile,
            approved_at=datetime(2026, 12, 1, 22, 1, tzinfo=UTC),
        )


@pytest.mark.parametrize(
    ("branch", "clean", "pushed"),
    (("main", True, False), ("feat/app-platform-migration", False, True)),
)
def test_dirty_intent_is_staging_only_nonqualifying_and_snapshot_bound(
    branch: str,
    clean: bool,
    pushed: bool,
) -> None:
    """Allow any exact local source posture without granting qualification authority."""

    profile = build_runtime_profile(qualification_kind="dirty", runtime_overrides={})
    intent = build_deployment_intent(
        qualification_kind="dirty",
        repository_state=RepositoryState(
            revision=REVISION,
            branch=branch,
            clean=clean,
            pushed=pushed,
            source_snapshot_digest="sha256:" + "a" * 64,
        ),
        project_id="finance-app-staging",
        project_number="123456789012",
        authenticated_gcloud_account="finance-operator@example.com",
        previous_attachment_revision=2,
        runtime_profile=profile,
        approved_at=datetime(2026, 12, 2, 23, 30, tzinfo=UTC),
    )

    assert intent.target_environment == "staging"
    assert intent.qualification_kind == "dirty"
    assert intent.deployment_stage == "qualification"
    assert intent.source_branch == branch
    assert intent.source_clean is clean
    assert intent.source_pushed is pushed
    assert intent.source_snapshot_digest == "sha256:" + "a" * 64


def test_dirty_intent_rejects_a_changed_local_snapshot(tmp_path: Path) -> None:
    """Prevent an approved dirty transaction from drifting during operator execution."""

    profile = build_runtime_profile(qualification_kind="dirty", runtime_overrides={})
    original = inspect_repository_state(
        FakeGitRunner(dirty=True),
        repository_root=tmp_path,
        allow_dirty=True,
    )
    intent = build_deployment_intent(
        qualification_kind="dirty",
        repository_state=original,
        project_id="finance-app-staging",
        project_number="123456789012",
        authenticated_gcloud_account="finance-operator@example.com",
        previous_attachment_revision=2,
        runtime_profile=profile,
        approved_at=datetime(2026, 12, 2, 23, 31, tzinfo=UTC),
    )

    assert (
        verify_repository_source(
            intent,
            FakeGitRunner(dirty=True),
            repository_root=tmp_path,
        ).source_snapshot_digest
        == intent.source_snapshot_digest
    )
    with pytest.raises(OperatorRecordError, match="does not match"):
        verify_repository_source(
            intent,
            FakeGitRunner(dirty=True, tracked_diff="different local source"),
            repository_root=tmp_path,
        )


def test_dirty_transaction_does_not_count_as_release_candidate_predecessor(
    tmp_path: Path,
) -> None:
    """Keep dirty testing outside Candidate and Release qualification lineage."""

    root = tmp_path / ".operator-records"
    store = OperatorRecordStore(root)
    dirty_profile = build_runtime_profile(qualification_kind="dirty", runtime_overrides={})
    dirty = build_deployment_intent(
        qualification_kind="dirty",
        repository_state=RepositoryState(
            revision=REVISION,
            branch="feat/app-platform-migration",
            clean=False,
            pushed=True,
            source_snapshot_digest="sha256:" + "a" * 64,
        ),
        project_id="finance-app-staging",
        project_number="123456789012",
        authenticated_gcloud_account="finance-operator@example.com",
        previous_attachment_revision=None,
        runtime_profile=dirty_profile,
        approved_at=datetime(2026, 12, 2, 23, 32, tzinfo=UTC),
    )
    store.write_intent(dirty, dirty_profile)

    assert store.latest_attachment_revision() == 1
    assert store.has_candidate_transaction() is False

    candidate, candidate_profile = _candidate_intent(previous=1)
    store.write_intent(candidate, candidate_profile)
    assert store.has_candidate_transaction() is True


def test_validated_plan_and_apply_results_append_against_exact_private_assets(
    tmp_path: Path,
) -> None:
    """Bind apply history to one reviewed saved plan without permitting replacement."""

    store = OperatorRecordStore(tmp_path / ".operator-records")
    intent, profile = _candidate_intent()
    directory = store.write_intent(intent, profile)
    plan_root = directory / "terraform" / "attachments"
    saved_plan = plan_root / "plan.tfplan"
    rendered_plan = plan_root / "plan.json"
    saved_plan.write_bytes(b"private-saved-plan")
    rendered_plan.write_text('{"resource_changes":[]}\n', encoding="utf-8")
    saved_plan.chmod(0o600)
    rendered_plan.chmod(0o600)
    plan_record = ValidatedTerraformPlanRecord(
        deployment_id=intent.deployment_id,
        plan_kind="attachments",
        intent_digest=document_digest(intent),
        input_record_digests={"runtime_profile": document_digest(profile)},
        saved_plan_digest=file_digest(saved_plan, "saved plan"),
        rendered_plan_digest=file_digest(rendered_plan, "rendered plan"),
        terraform_version="1.17.0",
        provider_versions={"hashicorp/google": "8.9.0"},
        resource_action_counts={"create": 5, "update": 0, "delete": 0},
        validated_at=datetime(2026, 12, 1, 21, 5, tzinfo=UTC),
    )

    plan_record_path = store.write_validated_plan(directory, plan_record)
    apply_record = TerraformApplyRecord(
        deployment_id=intent.deployment_id,
        plan_kind="attachments",
        validated_plan_record_digest=document_digest(plan_record),
        saved_plan_digest=plan_record.saved_plan_digest,
        application_source_revision=intent.application_source_revision,
        applied_at=datetime(2026, 12, 1, 21, 6, tzinfo=UTC),
    )
    apply_path = store.write_apply_result(directory, apply_record)

    assert plan_record_path.stat().st_mode & 0o777 == 0o600
    assert apply_path.stat().st_mode & 0o777 == 0o600
    with pytest.raises(OperatorRecordError, match="could not be created"):
        store.write_apply_result(directory, apply_record)


def test_image_publication_is_source_bound_digest_preserving_and_immutable(
    tmp_path: Path,
) -> None:
    """Record only matching GHCR/proxy and Finance Artifact Registry digests."""

    store = OperatorRecordStore(tmp_path / ".operator-records")
    intent, profile = _candidate_intent()
    directory = store.write_intent(intent, profile)
    registry = "us-west1-docker.pkg.dev/finance-app-staging/finance-containers"
    record = ImagePublicationRecord(
        deployment_id=intent.deployment_id,
        application_source_revision=intent.application_source_revision,
        project_id=intent.project_id,
        region="us-west1",
        backend_source_image=f"ghcr.io/hankgalt/ai-finance-assitant-backend@sha256:{'a' * 64}",
        frontend_source_image=f"ghcr.io/hankgalt/ai-finance-assitant-frontend@sha256:{'b' * 64}",
        cloud_sql_proxy_source_image=(
            f"gcr.io/cloud-sql-connectors/cloud-sql-proxy@sha256:{'c' * 64}"
        ),
        backend_image=f"{registry}/finance-assistant-backend@sha256:{'a' * 64}",
        frontend_image=f"{registry}/finance-assistant-frontend@sha256:{'b' * 64}",
        cloud_sql_proxy_image=f"{registry}/cloud-sql-proxy@sha256:{'c' * 64}",
        published_at=datetime(2026, 12, 1, 21, 4, tzinfo=UTC),
    )

    path = store.write_image_publication(directory, record)

    assert path == directory / IMAGE_PUBLICATION_RELATIVE_PATH
    assert path.stat().st_mode & 0o777 == 0o600
    assert store.load_image_publication(directory) == record
    with pytest.raises(OperatorRecordError, match="could not be created"):
        store.write_image_publication(directory, record)
    with pytest.raises(ValueError, match="backend digest"):
        ImagePublicationRecord.model_validate(
            {**record.model_dump(mode="json"), "backend_image": record.backend_image[:-1] + "d"}
        )


def test_database_privilege_result_binds_reviewed_sql_and_cleanup_evidence(
    tmp_path: Path,
) -> None:
    """Require exact SQL digests and one immutable successful cleanup result."""

    store = OperatorRecordStore(tmp_path / ".operator-records")
    intent, profile = _candidate_intent()
    directory = store.write_intent(intent, profile)
    policy_path = directory / DATABASE_PRIVILEGE_POLICY_RELATIVE_PATH
    verification_path = directory / DATABASE_PRIVILEGE_VERIFICATION_RELATIVE_PATH
    policy_path.write_text('GRANT CONNECT ON DATABASE "aifa" TO "migration";\n', encoding="utf-8")
    verification_path.write_text("SELECT 'verified';\n", encoding="utf-8")
    policy_path.chmod(0o600)
    verification_path.chmod(0o600)
    operation = DatabasePrivilegeOperationRecord(
        deployment_id=intent.deployment_id,
        intent_digest=document_digest(intent),
        application_source_revision=intent.application_source_revision,
        project_id=intent.project_id,
        project_number=intent.project_number,
        region="us-west1",
        operator_account=intent.authenticated_gcloud_account,
        migration_role="finance-migration@finance-app-staging.iam.gserviceaccount.com",
        bootstrap_role="finance-owner-bootstrap@finance-app-staging.iam.gserviceaccount.com",
        runtime_role="finance-backend@finance-app-staging.iam.gserviceaccount.com",
        retention_role="finance-retention@finance-app-staging.iam.gserviceaccount.com",
        policy_digest=file_digest(policy_path, "policy"),
        verification_digest=file_digest(verification_path, "verification"),
        approved_at=datetime(2026, 12, 1, 21, 7, tzinfo=UTC),
    )
    operation_path = store.write_database_privilege_operation(directory, operation)
    result = DatabasePrivilegeResultRecord(
        deployment_id=intent.deployment_id,
        operation_digest=document_digest(operation),
        policy_digest=operation.policy_digest,
        verification_digest=operation.verification_digest,
        completed_at=datetime(2026, 12, 1, 21, 8, tzinfo=UTC),
    )
    result_path = store.write_database_privilege_result(directory, result)

    assert operation_path == directory / DATABASE_PRIVILEGE_OPERATION_RELATIVE_PATH
    assert result_path == directory / DATABASE_PRIVILEGE_RESULT_RELATIVE_PATH
    assert store.load_database_privilege_operation(directory) == operation
    assert store.load_database_privilege_result(directory) == result
    with pytest.raises(OperatorRecordError, match="could not be created"):
        store.write_database_privilege_result(directory, result)


def test_database_privilege_amendment_appends_to_the_original_result(
    tmp_path: Path,
) -> None:
    """Preserve the original operation while chaining one exact approved amendment."""

    store = OperatorRecordStore(tmp_path / ".operator-records")
    intent, profile = _candidate_intent()
    directory = store.write_intent(intent, profile)
    base_policy = directory / DATABASE_PRIVILEGE_POLICY_RELATIVE_PATH
    base_verification = directory / DATABASE_PRIVILEGE_VERIFICATION_RELATIVE_PATH
    base_policy.write_text('GRANT CONNECT ON DATABASE "aifa" TO "migration";\n')
    base_verification.write_text("SELECT 'verified';\n")
    base_policy.chmod(0o600)
    base_verification.chmod(0o600)
    base_operation = DatabasePrivilegeOperationRecord(
        deployment_id=intent.deployment_id,
        intent_digest=document_digest(intent),
        application_source_revision=intent.application_source_revision,
        project_id=intent.project_id,
        project_number=intent.project_number,
        region="us-west1",
        operator_account=intent.authenticated_gcloud_account,
        migration_role="finance-migration@finance-app-staging.iam",
        bootstrap_role="finance-owner-bootstrap@finance-app-staging.iam",
        runtime_role="finance-backend@finance-app-staging.iam",
        retention_role="finance-retention@finance-app-staging.iam",
        policy_digest=file_digest(base_policy, "base policy"),
        verification_digest=file_digest(base_verification, "base verification"),
        approved_at=datetime(2026, 12, 4, 10, 0, tzinfo=UTC),
    )
    store.write_database_privilege_operation(directory, base_operation)
    base_result = DatabasePrivilegeResultRecord(
        deployment_id=intent.deployment_id,
        operation_digest=document_digest(base_operation),
        policy_digest=base_operation.policy_digest,
        verification_digest=base_operation.verification_digest,
        completed_at=datetime(2026, 12, 4, 10, 1, tzinfo=UTC),
    )
    store.write_database_privilege_result(directory, base_result)
    migration_readback = directory / MIGRATION_READBACK_RELATIVE_PATH
    migration_readback.write_text(
        '{"document_kind":"finance-migration-readback","schema_version":6}\n'
    )
    migration_readback.chmod(0o600)
    amendment_policy = directory / DATABASE_PRIVILEGE_AMENDMENT_POLICY_RELATIVE_PATH
    amendment_verification = directory / DATABASE_PRIVILEGE_AMENDMENT_VERIFICATION_RELATIVE_PATH
    amendment_policy.parent.mkdir(mode=0o700, parents=True)
    amendment_policy.write_text("GRANT SELECT ON public.schema_migrations TO bootstrap;\n")
    amendment_verification.write_text("SELECT 'verified';\n")
    amendment_policy.chmod(0o600)
    amendment_verification.chmod(0o600)
    operation = DatabasePrivilegeAmendmentOperationRecord(
        deployment_id=intent.deployment_id,
        intent_digest=document_digest(intent),
        application_source_revision=intent.application_source_revision,
        operator_source_revision="6" * 40,
        base_result_digest=document_digest(base_result),
        migration_readback_digest=file_digest(migration_readback, "migration readback"),
        project_id=intent.project_id,
        project_number=intent.project_number,
        region="us-west1",
        operator_account=intent.authenticated_gcloud_account,
        bootstrap_role="finance-owner-bootstrap@finance-app-staging.iam",
        policy_digest=file_digest(amendment_policy, "amendment policy"),
        verification_digest=file_digest(amendment_verification, "amendment verification"),
        approved_at=datetime(2026, 12, 4, 10, 2, tzinfo=UTC),
    )
    operation_path = store.write_database_privilege_amendment_operation(directory, operation)
    result = DatabasePrivilegeAmendmentResultRecord(
        deployment_id=intent.deployment_id,
        operation_digest=document_digest(operation),
        base_result_digest=document_digest(base_result),
        policy_digest=operation.policy_digest,
        verification_digest=operation.verification_digest,
        completed_at=datetime(2026, 12, 4, 10, 3, tzinfo=UTC),
    )
    result_path = store.write_database_privilege_amendment_result(directory, result)

    assert operation_path == directory / DATABASE_PRIVILEGE_AMENDMENT_OPERATION_RELATIVE_PATH
    assert result_path == directory / DATABASE_PRIVILEGE_AMENDMENT_RESULT_RELATIVE_PATH
    assert store.load_database_privilege_amendment_operation(directory) == operation
    assert store.load_database_privilege_amendment_result(directory) == result
    assert store.load_database_privilege_result(directory) == base_result


def test_platform_integration_record_binds_private_bundle_projection_and_project(
    tmp_path: Path,
) -> None:
    """Keep the validated external bundle and narrow Finance input in one transaction."""

    store = OperatorRecordStore(tmp_path / ".operator-records")
    intent, profile = _candidate_intent()
    directory = store.write_intent(intent, profile)
    bundle_path = directory / PLATFORM_BUNDLE_RELATIVE_PATH
    bundle_path.write_text('{"synthetic":"validated by application"}\n', encoding="utf-8")
    bundle_path.chmod(0o600)
    bundle_digest = f"sha256:{'a' * 64}"
    integration_input = {
        "contract_version": 1,
        "document_kind": "finance-infrastructure-integration-input",
        "environment": "staging",
        "application_id": "finance-assistant",
        "route_intent": "/finance_assistant",
        "generation": 7,
        "platform_source_authority": "candidate",
        "platform_source_revision": "6" * 40,
        "qualification_status": "unqualified",
        "integration_bundle_digest": bundle_digest,
        "application_project": {
            "project_id": intent.project_id,
            "project_number": intent.project_number,
        },
        "network": {},
        "identity": {},
        "attachment": {},
    }
    input_path = directory / INTEGRATION_INPUT_RELATIVE_PATH
    input_path.write_text(json.dumps(integration_input) + "\n", encoding="utf-8")
    input_path.chmod(0o600)
    record = PlatformIntegrationRecord(
        deployment_id=intent.deployment_id,
        project_id=intent.project_id,
        project_number=intent.project_number,
        platform_source_authority="candidate",
        platform_source_revision="6" * 40,
        qualification_status="unqualified",
        generation=7,
        integration_bundle_digest=bundle_digest,
        integration_bundle_file_digest=file_digest(bundle_path, "bundle"),
        infrastructure_input_digest=document_digest(integration_input),
        imported_at=datetime(2026, 12, 1, 21, 3, tzinfo=UTC),
    )

    path = store.write_platform_integration(directory, record)

    assert path.name == "platform-integration.v1.json"
    with pytest.raises(OperatorRecordError, match="could not be created"):
        store.write_platform_integration(directory, record)


def test_intent_confirmation_displays_scope_and_requires_explicit_yes(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Explain the exact bounded action before creating any operator record."""

    intent, _ = _candidate_intent()
    monkeypatch.setattr("builtins.input", lambda _: "yes")

    assert deployment_cli._confirm_intent(intent) is True

    output = capsys.readouterr().err
    assert "FINANCE DEPLOYMENT INTENT" in output
    assert "Derived workload label: qualification" in output
    assert f"Source revision: {REVISION}" in output
    assert "does not create a Terraform plan" in output
    monkeypatch.setattr("builtins.input", lambda _: "")
    assert deployment_cli._confirm_intent(intent) is False
