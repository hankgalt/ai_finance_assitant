"""Generated attachment-resolution tests."""

from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from finance_assistant_infrastructure import resolution_cli
from finance_assistant_infrastructure.candidate_preflight import _requirements_from_configuration
from finance_assistant_infrastructure.deployment_profile import (
    LiveProviderConfiguration,
    SecretVersionSelection,
)
from finance_assistant_infrastructure.integration_input import document_digest
from finance_assistant_infrastructure.operator_records import (
    IMAGE_PUBLICATION_RELATIVE_PATH,
    INTEGRATION_INPUT_RELATIVE_PATH,
    KNOWLEDGE_CONTRACT_RELATIVE_PATH,
    KNOWLEDGE_EVIDENCE_RELATIVE_PATH,
    KNOWLEDGE_OPERATION_RELATIVE_PATH,
    MIGRATION_READBACK_RELATIVE_PATH,
    ImagePublicationRecord,
    KnowledgeReleaseOperationRecord,
    LiveProviderCapabilityActivationRecord,
    OperatorRecordError,
    OperatorRecordStore,
    PlatformIntegrationRecord,
    QualifiedKnowledgeReleaseSource,
    RepositoryState,
    SecretVersionBinding,
    build_deployment_intent,
    build_runtime_profile,
)
from finance_assistant_infrastructure.resolution_cli import (
    ResolutionError,
    _live_runtime_projection,
    _provider_secret_metadata,
    _success_document,
    build_resolution,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURE = (
    REPO_ROOT / "backend/data/qualification/deployment/app-platform/"
    "finance-infrastructure-integration-input.staging.synthetic.v1.json"
)
REVISION = "5" * 40
DIGEST = "a" * 64


def _write(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, sort_keys=True) + "\n", encoding="utf-8")
    path.chmod(0o600)


def test_live_resolution_requires_capability_activation(
    tmp_path: Path,
) -> None:
    """Refuse live attachment resolution before the immutable capability record exists."""

    class LiveStore:
        def load_intent(self, directory: Path) -> SimpleNamespace:
            del directory
            return SimpleNamespace(provider_mode="live", model_mode="openai_live")

        def load_runtime_profile(self, directory: Path) -> SimpleNamespace:
            del directory
            return SimpleNamespace(provider_mode="live", model_mode="openai_live")

        def load_live_provider_capability_activation(self, directory: Path) -> object:
            del directory
            raise OperatorRecordError("activation unavailable")

    with pytest.raises(ResolutionError, match="capability activation is required"):
        build_resolution(
            store=cast(OperatorRecordStore, LiveStore()),
            directory=tmp_path,
        )


def test_live_runtime_projection_binds_complete_exact_activation() -> None:
    """Project the closed requirements into three exact backend-only numeric secret bindings."""

    configuration = LiveProviderConfiguration.model_validate_json(
        (REPO_ROOT / "contracts/deployment/live-provider-configuration.v1.json").read_bytes()
    )
    requirements = _requirements_from_configuration(
        configuration=configuration,
        reviewed_at=datetime(2026, 12, 6, 20, 0, tzinfo=UTC),
        model_secret=SecretVersionSelection(
            secret_id=configuration.secrets.model_secret_id,
            version="11",
        ),
        market_secret=SecretVersionSelection(
            secret_id=configuration.secrets.market_secret_id,
            version="12",
        ),
        news_secret=SecretVersionSelection(
            secret_id=configuration.secrets.news_secret_id,
            version="13",
        ),
    )
    digest = f"sha256:{'d' * 64}"
    activation = LiveProviderCapabilityActivationRecord(
        deployment_id="20261206T200000Z-aaaaaaaaaaaa-r1",
        application_source_revision=REVISION,
        qualification_kind="candidate",
        project_id="finance-app-staging",
        project_number="123456789012",
        model=requirements.model.model,
        market_provider=requirements.market.provider,
        intent_digest=digest,
        runtime_profile_digest=digest,
        preflight_result_digest=digest,
        live_requirements_digest=digest,
        provider_policy_digest=digest,
        live_provider_configuration_digest=digest,
        foundation_output_record_digest=digest,
        foundation_output_digest=digest,
        migration_readback_digest=digest,
        model_secret=SecretVersionBinding(
            id=requirements.model.secret.secret_id,
            version="11",
        ),
        market_secret=SecretVersionBinding(
            id=requirements.market.secret.secret_id,
            version="12",
        ),
        news_secret=SecretVersionBinding(
            id=requirements.news.secret.secret_id,
            version="13",
        ),
        rights_reconfirmed_at=datetime(2026, 12, 6, 20, 30, tzinfo=UTC),
        activated_at=datetime(2026, 12, 6, 20, 31, tzinfo=UTC),
    )

    projection = _live_runtime_projection(requirements=requirements, activation=activation)

    assert projection.model_secret.environment_variable == "AIFA_OPENAI_API_KEY"
    assert projection.market_secret.environment_variable in {
        "AIFA_ALPHA_VANTAGE_API_KEY",
        "AIFA_MASSIVE_API_KEY",
    }
    assert projection.news_secret.environment_variable == "AIFA_TAVILY_API_KEY"
    assert [
        projection.model_secret.version,
        projection.market_secret.version,
        projection.news_secret.version,
    ] == ["11", "12", "13"]


@pytest.mark.parametrize("project_selector", ["finance-app-staging", "123456789012"])
def test_provider_secret_metadata_accepts_intent_project_aliases(
    project_selector: str,
) -> None:
    """Accept only the intent-bound project ID or canonical project number from Terraform."""

    foundation = {
        "live_provider_secrets": {
            role: {
                "replication_region": "us-west1",
                "resource_name": f"projects/{project_selector}/secrets/finance-{role}",
                "secret_id": f"finance-{role}",
            }
            for role in ("model", "market", "news")
        }
    }

    metadata = _provider_secret_metadata(
        foundation,
        project_id="finance-app-staging",
        project_number="123456789012",
        region="us-west1",
    )

    assert metadata.model == "finance-model"


def test_provider_secret_metadata_rejects_a_foreign_project() -> None:
    """Reject a well-formed provider container name outside the intent-bound project."""

    foundation = {
        "live_provider_secrets": {
            role: {
                "replication_region": "us-west1",
                "resource_name": f"projects/999999999999/secrets/finance-{role}",
                "secret_id": f"finance-{role}",
            }
            for role in ("model", "market", "news")
        }
    }

    with pytest.raises(ResolutionError, match="metadata disagrees"):
        _provider_secret_metadata(
            foundation,
            project_id="finance-app-staging",
            project_number="123456789012",
            region="us-west1",
        )


def test_resolution_is_derived_only_from_qualified_transaction_records(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """Bind foundation, image, knowledge, migration, and secret-version readbacks."""

    profile = build_runtime_profile(qualification_kind="candidate", runtime_overrides={})
    intent = build_deployment_intent(
        qualification_kind="candidate",
        repository_state=RepositoryState(
            revision=REVISION,
            branch="feat/platform-application-attachments",
            clean=True,
            pushed=True,
        ),
        project_id="finance-app-staging",
        project_number="123456789012",
        authenticated_gcloud_account="finance-operator@example.com",
        previous_attachment_revision=None,
        runtime_profile=profile,
        approved_at=datetime(2026, 12, 1, 21, 0, tzinfo=UTC),
    )
    store = OperatorRecordStore(tmp_path / ".operator-records")
    directory = store.write_intent(intent, profile)
    integration = cast(dict[str, Any], json.loads(FIXTURE.read_text(encoding="utf-8")))
    _write(directory / INTEGRATION_INPUT_RELATIVE_PATH, integration)
    platform_record = PlatformIntegrationRecord(
        deployment_id=intent.deployment_id,
        project_id=intent.project_id,
        project_number=intent.project_number,
        platform_source_authority=cast(Any, integration["platform_source_authority"]),
        platform_source_revision=cast(str, integration["platform_source_revision"]),
        qualification_status=cast(Any, integration["qualification_status"]),
        generation=cast(int, integration["generation"]),
        integration_bundle_digest=integration["integration_bundle_digest"],
        integration_bundle_file_digest=f"sha256:{'d' * 64}",
        infrastructure_input_digest=document_digest(integration),
        imported_at=datetime(2026, 12, 1, 21, 0, 30, tzinfo=UTC),
    )
    _write(
        directory / "records/platform-integration.v1.json",
        platform_record.model_dump(mode="json"),
    )
    images = ImagePublicationRecord(
        deployment_id=intent.deployment_id,
        application_source_revision=REVISION,
        project_id=intent.project_id,
        region="us-west1",
        backend_source_image=f"ghcr.io/hankgalt/ai-finance-assitant-backend@sha256:{DIGEST}",
        frontend_source_image=(f"ghcr.io/hankgalt/ai-finance-assitant-frontend@sha256:{'b' * 64}"),
        cloud_sql_proxy_source_image=(
            f"gcr.io/cloud-sql-connectors/cloud-sql-proxy@sha256:{'c' * 64}"
        ),
        backend_image=(
            "us-west1-docker.pkg.dev/finance-app-staging/finance-containers/"
            f"finance-assistant-backend@sha256:{DIGEST}"
        ),
        frontend_image=(
            "us-west1-docker.pkg.dev/finance-app-staging/finance-containers/"
            f"finance-assistant-frontend@sha256:{'b' * 64}"
        ),
        cloud_sql_proxy_image=(
            "us-west1-docker.pkg.dev/finance-app-staging/finance-containers/"
            f"cloud-sql-proxy@sha256:{'c' * 64}"
        ),
        published_at=datetime(2026, 12, 1, 21, 1, tzinfo=UTC),
    )
    _write(directory / IMAGE_PUBLICATION_RELATIVE_PATH, images.model_dump(mode="json"))
    migration = {
        "contract_version": 1,
        "document_kind": "finance-migration-readback",
        "project_id": intent.project_id,
        "project_number": intent.project_number,
        "region": "us-west1",
        "deployment_stage": "qualification",
        "application_source_revision": REVISION,
        "backend_image": images.backend_image,
        "database_privilege_result_digest": f"sha256:{'d' * 64}",
        "job_name": "aifa-staging-migrate",
        "execution_name": "aifa-staging-migrate-abc12",
        "schema_version": 6,
        "status": "succeeded",
        "observed_at": datetime(2026, 12, 1, 21, 2, 0, 123456, tzinfo=UTC).isoformat(),
    }
    _write(directory / MIGRATION_READBACK_RELATIVE_PATH, migration)
    _write(
        directory / "terraform/foundation/output.json",
        {
            "foundation": {
                "sensitive": False,
                "value": {
                    "service_account_emails": {
                        "runtime": "finance-backend@finance-app-staging.iam.gserviceaccount.com",
                        "frontend": "finance-frontend@finance-app-staging.iam.gserviceaccount.com",
                    },
                    "managed_state": {
                        "instance_connection_name": (
                            "finance-app-staging:us-west1:finance-staging-postgres"
                        ),
                        "database_name": "finance_assistant",
                    },
                    "live_provider_secrets": {
                        role: {
                            "replication_region": "us-west1",
                            "resource_name": (f"projects/123456789012/secrets/finance-{role}"),
                            "secret_id": f"finance-{role}",
                        }
                        for role in ("model", "market", "news")
                    },
                },
            }
        },
    )
    contract = {
        "knowledge_artifact_digest": f"sha256:{'e' * 64}",
        "target": {"endpoint": "https://fresh.us-west1-0.gcp.cloud.qdrant.io"},
        "credentials": {
            "runtime": {"secret_id": "finance-staging-qdrant-runtime-api-key"},
            "release": {"secret_id": "finance-staging-qdrant-release-api-key"},
        },
    }
    contract_path = directory / KNOWLEDGE_CONTRACT_RELATIVE_PATH
    _write(contract_path, contract)
    operation = KnowledgeReleaseOperationRecord(
        deployment_id=intent.deployment_id,
        qualification_kind=intent.qualification_kind,
        deployment_stage=intent.deployment_stage,
        application_source_revision=intent.application_source_revision,
        project_id=intent.project_id,
        knowledge_contract_sha256=f"sha256:{hashlib.sha256(contract_path.read_bytes()).hexdigest()}",
        knowledge_artifact_digest=f"sha256:{'e' * 64}",
        release_mode="published",
        runtime_secret=SecretVersionBinding(
            id="finance-staging-qdrant-runtime-api-key",
            version="3",
        ),
        release_secret=SecretVersionBinding(
            id="finance-staging-qdrant-release-api-key",
            version="7",
        ),
        created_at=datetime(2026, 12, 1, 21, 1, 30, tzinfo=UTC),
    )
    _write(
        directory / KNOWLEDGE_OPERATION_RELATIVE_PATH,
        operation.model_dump(mode="json"),
    )
    evidence = {
        "status": "qualified",
        "revision": REVISION,
        "contract_sha256": hashlib.sha256(contract_path.read_bytes()).hexdigest(),
        "knowledge_artifact_digest": f"sha256:{'e' * 64}",
        "release_mode": "published",
        "target": {"endpoint": "https://fresh.us-west1-0.gcp.cloud.qdrant.io"},
        "runtime_permission": {"passed": True},
        "release_key": {"qdrant_revoked": True, "secret_version_destroyed": True},
        "provider_boundary": {
            "provider_mode": "credential_free",
            "model_mode": "credential_free",
        },
        "approved_provider_boundary": {"passed": True},
        "secret_payloads_recorded": False,
    }
    _write(directory / KNOWLEDGE_EVIDENCE_RELATIVE_PATH, evidence)

    resolution = build_resolution(
        store=store,
        directory=directory,
        resolved_at=datetime(2026, 12, 1, 21, 3, tzinfo=UTC),
    )
    store.write_attachment_resolution(directory, resolution)

    assert resolution.backend_image == images.backend_image
    assert resolution.qdrant_secret_id == "finance-staging-qdrant-runtime-api-key"
    assert resolution.qdrant_secret_version == "3"
    assert resolution.database_name == "finance_assistant"
    assert _success_document(resolution) == {
        "deployment_id": intent.deployment_id,
        "operation": "attachment-resolution",
        "status": "created",
    }

    def enabled_secret_version(
        *args: object,
        **kwargs: object,
    ) -> subprocess.CompletedProcess[str]:
        del args, kwargs
        return subprocess.CompletedProcess(
            args=["gcloud"],
            returncode=0,
            stdout="ENABLED\n",
            stderr="",
        )

    monkeypatch.setattr(
        "finance_assistant_infrastructure.gcp_project.subprocess.run",
        enabled_secret_version,
    )
    exit_code = resolution_cli.main(
        [
            "--deployment-id",
            intent.deployment_id,
            "--records-root",
            str(store.root),
        ]
    )
    assert exit_code == 0
    assert json.loads(capsys.readouterr().out)["status"] == "unchanged"

    source_release = QualifiedKnowledgeReleaseSource(
        deployment_id="20261130T200000Z-111111111111-r1",
        application_source_revision="4" * 40,
        knowledge_contract_sha256=f"sha256:{'a' * 64}",
        knowledge_evidence_sha256=f"sha256:{'b' * 64}",
        qualified_at=datetime(2026, 11, 30, 20, 30, tzinfo=UTC),
    )
    reused_operation = operation.model_copy(
        update={"release_mode": "reused", "source_release": source_release}
    )
    _write(
        directory / KNOWLEDGE_OPERATION_RELATIVE_PATH,
        reused_operation.model_dump(mode="json"),
    )
    reused_source_release: dict[str, Any] = {
        **source_release.model_dump(mode="json"),
        "qualified_at": "2026-11-30T20:30:00+00:00",
    }
    reused_evidence = {
        **evidence,
        "release_mode": "reused",
        "reuse_validation": {"passed": True},
        "source_release": reused_source_release,
    }
    _write(directory / KNOWLEDGE_EVIDENCE_RELATIVE_PATH, reused_evidence)

    reused_resolution = build_resolution(store=store, directory=directory)
    assert reused_resolution.qdrant_secret_version == "3"

    _write(
        directory / KNOWLEDGE_EVIDENCE_RELATIVE_PATH,
        {
            **reused_evidence,
            "source_release": {
                **reused_source_release,
                "qualified_at": "2026-11-30T20:30:01+00:00",
            },
        },
    )
    with pytest.raises(ResolutionError, match="reuse source"):
        build_resolution(store=store, directory=directory)

    _write(
        directory / KNOWLEDGE_EVIDENCE_RELATIVE_PATH,
        {**reused_evidence, "knowledge_artifact_digest": f"sha256:{'f' * 64}"},
    )
    with pytest.raises(ResolutionError, match="artifact digest"):
        build_resolution(store=store, directory=directory)
    _write(directory / KNOWLEDGE_EVIDENCE_RELATIVE_PATH, reused_evidence)

    _write(
        directory / KNOWLEDGE_OPERATION_RELATIVE_PATH,
        operation.model_copy(update={"application_source_revision": "6" * 40}).model_dump(
            mode="json"
        ),
    )
    with pytest.raises(ResolutionError, match="operation source"):
        build_resolution(store=store, directory=directory)


def test_resolution_cli_debug_reveals_original_failed_provider_error(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """Wire global debug through the resolution entry point to the gcloud boundary."""

    class FakeStore:
        """Supply only the transaction methods reached before provider refusal."""

        def find_deployment(self, deployment_id: str) -> Path:
            assert deployment_id == "deployment-1"
            return tmp_path

        def load_intent(self, directory: Path) -> SimpleNamespace:
            assert directory == tmp_path
            return SimpleNamespace(project_id="finance-app-staging")

    def failed_process(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        del args, kwargs
        return subprocess.CompletedProcess(
            args=["gcloud"],
            returncode=1,
            stdout="",
            stderr="PERMISSION_DENIED: secret version readback was refused",
        )

    monkeypatch.setenv("FA_DEBUG", "1")
    monkeypatch.setattr(resolution_cli, "OperatorRecordStore", lambda _root: FakeStore())
    monkeypatch.setattr(
        resolution_cli,
        "build_resolution",
        lambda **_kwargs: SimpleNamespace(
            qdrant_secret_id="finance-staging-qdrant-runtime-api-key",
            qdrant_secret_version="3",
            live_provider_runtime=None,
        ),
    )
    monkeypatch.setattr(
        "finance_assistant_infrastructure.gcp_project.subprocess.run",
        failed_process,
    )

    exit_code = resolution_cli.main(
        ["--deployment-id", "deployment-1", "--records-root", str(tmp_path)]
    )

    assert exit_code == 2
    stderr = capsys.readouterr().err
    assert "PERMISSION_DENIED: secret version readback was refused" in stderr
    assert "required runtime secret version is not enabled" in stderr
