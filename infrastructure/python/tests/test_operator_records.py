"""Immutable Finance deployment-intent and operator-record tests."""

from __future__ import annotations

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
    INTENT_RELATIVE_PATH,
    RUNTIME_PROFILE_RELATIVE_PATH,
    OperatorRecordError,
    OperatorRecordStore,
    RepositoryState,
    TerraformApplyRecord,
    ValidatedTerraformPlanRecord,
    build_deployment_intent,
    build_runtime_profile,
    file_digest,
    inspect_repository_state,
)

REVISION = "5" * 40


class FakeGitRunner:
    """Return exact read-only Git values and retain the bounded command sequence."""

    def __init__(self, *, dirty: bool = False, upstream: str = REVISION) -> None:
        self.dirty = dirty
        self.upstream = upstream
        self.calls: list[tuple[str, ...]] = []

    def run(self, arguments: Sequence[str], *, cwd: Path) -> str:
        """Return one deterministic response without repository mutation."""

        del cwd
        command = tuple(arguments)
        self.calls.append(command)
        responses = {
            ("rev-parse", "HEAD"): REVISION,
            ("symbolic-ref", "--quiet", "--short", "HEAD"): ("feat/app-platform-migration"),
            ("status", "--porcelain", "--untracked-files=all"): (
                " M changed.py" if self.dirty else ""
            ),
            ("rev-parse", "@{upstream}"): self.upstream,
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
