"""Transaction-bound deployed owner-bootstrap operator behavior."""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from datetime import UTC, datetime
from io import StringIO
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
from finance_assistant_infrastructure.gcp_project import CommandResult
from finance_assistant_infrastructure.integration_input import document_digest
from finance_assistant_infrastructure.operator_diagnostics import OperatorDiagnostics
from finance_assistant_infrastructure.operator_records import (
    DATABASE_PRIVILEGE_AMENDMENT_POLICY_RELATIVE_PATH,
    DATABASE_PRIVILEGE_AMENDMENT_VERIFICATION_RELATIVE_PATH,
    DATABASE_PRIVILEGE_POLICY_RELATIVE_PATH,
    DATABASE_PRIVILEGE_VERIFICATION_RELATIVE_PATH,
    MIGRATION_READBACK_RELATIVE_PATH,
    DatabasePrivilegeAmendmentOperationRecord,
    DatabasePrivilegeAmendmentResultRecord,
    DatabasePrivilegeOperationRecord,
    DatabasePrivilegeResultRecord,
    ImagePublicationRecord,
    OperatorRecordError,
    OperatorRecordStore,
    RepositoryState,
    build_deployment_intent,
    build_runtime_profile,
    file_digest,
)
from finance_assistant_infrastructure.owner_bootstrap_operator import (
    _open_browser,
    _require_database_privilege_prerequisite,
    execute_owner_bootstrap,
    validate_job_readback,
)
from finance_assistant_infrastructure.platform_inputs import persist_platform_projection

REVISION = "c" * 40
PROJECT_ID = "finance-app-staging"
PROJECT_NUMBER = "123456789012"
ACCOUNT = "finance-operator@example.com"
BUNDLE_DIGEST = "sha256:e9c0eb6534f62aaef2ad043e88f861d0d8de6c0d4745680ccdd492e9c1c50e03"
PRINCIPAL_ID = "principal-" + "8" * 64
CHALLENGE = "bootstrap-token-0123456789abcdefghijklmnop"
NOW = datetime(2026, 12, 4, 7, 0, tzinfo=UTC)
REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURE_ROOT = REPO_ROOT / "backend/data/qualification/deployment/app-platform"


def _private_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    path.chmod(0o600)


def _transaction(
    tmp_path: Path,
    *,
    schema_version_read_granted: bool = True,
) -> tuple[OperatorRecordStore, Path]:
    tmp_path.mkdir(parents=True, exist_ok=True)
    profile = build_runtime_profile(qualification_kind="candidate", runtime_overrides={})
    intent = build_deployment_intent(
        qualification_kind="candidate",
        repository_state=RepositoryState(
            revision=REVISION,
            branch="feat/platform-application-attachments",
            clean=True,
            pushed=True,
        ),
        project_id=PROJECT_ID,
        project_number=PROJECT_NUMBER,
        authenticated_gcloud_account=ACCOUNT,
        previous_attachment_revision=None,
        runtime_profile=profile,
        approved_at=NOW,
    )
    store = OperatorRecordStore(tmp_path / ".operator-records")
    directory = store.write_intent(intent, profile)
    bundle = (FIXTURE_ROOT / "platform-integration-bundle.staging.synthetic.v3.json").read_bytes()
    integration = json.loads(
        (
            FIXTURE_ROOT / "finance-infrastructure-integration-input.staging.synthetic.v1.json"
        ).read_text(encoding="utf-8")
    )
    persist_platform_projection(
        store=store,
        deployment_directory=directory,
        bundle_bytes=bundle,
        integration_document=integration,
        integration_bundle_digest=BUNDLE_DIGEST,
        imported_at=NOW,
    )
    backend_digest = "sha256:" + "a" * 64
    frontend_digest = "sha256:" + "b" * 64
    proxy_digest = "sha256:" + "d" * 64
    backend_image = (
        f"us-west1-docker.pkg.dev/{PROJECT_ID}/finance-containers/"
        f"finance-assistant-backend@{backend_digest}"
    )
    store.write_image_publication(
        directory,
        ImagePublicationRecord(
            deployment_id=intent.deployment_id,
            application_source_revision=REVISION,
            project_id=PROJECT_ID,
            region="us-west1",
            backend_source_image=(f"ghcr.io/hankgalt/ai-finance-assitant-backend@{backend_digest}"),
            frontend_source_image=(
                f"ghcr.io/hankgalt/ai-finance-assitant-frontend@{frontend_digest}"
            ),
            cloud_sql_proxy_source_image=(
                f"gcr.io/cloud-sql-connectors/cloud-sql-proxy@{proxy_digest}"
            ),
            backend_image=backend_image,
            frontend_image=(
                f"us-west1-docker.pkg.dev/{PROJECT_ID}/finance-containers/"
                f"finance-assistant-frontend@{frontend_digest}"
            ),
            cloud_sql_proxy_image=(
                f"us-west1-docker.pkg.dev/{PROJECT_ID}/finance-containers/"
                f"cloud-sql-proxy@{proxy_digest}"
            ),
            published_at=NOW,
        ),
    )
    _private_json(
        directory / "terraform/foundation/output.json",
        {
            "foundation": {
                "sensitive": False,
                "value": {
                    "integration_bundle_digest": BUNDLE_DIGEST,
                    "managed_state": {
                        "operator_jobs": {
                            "migration": "aifa-staging-migrate",
                            "owner_bootstrap": "aifa-staging-bootstrap-owner",
                            "qualification": "aifa-staging-qualify",
                            "retention": "aifa-staging-retention",
                        }
                    },
                },
            }
        },
    )
    policy_path = directory / DATABASE_PRIVILEGE_POLICY_RELATIVE_PATH
    verification_path = directory / DATABASE_PRIVILEGE_VERIFICATION_RELATIVE_PATH
    policy = 'GRANT CONNECT ON DATABASE "aifa" TO "finance-migration";\n'
    if schema_version_read_granted:
        policy += (
            'GRANT SELECT ON TABLE "public"."schema_migrations" TO "finance-owner-bootstrap";\n'
        )
    policy_path.write_text(policy, encoding="utf-8")
    verification_path.write_text("SELECT 'finance_database_role_policy_verified';\n")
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
        migration_role="finance-migration",
        bootstrap_role="finance-owner-bootstrap",
        runtime_role="finance-backend",
        retention_role="finance-retention",
        policy_digest=file_digest(policy_path, "database privilege policy"),
        verification_digest=file_digest(
            verification_path,
            "database privilege verification",
        ),
        approved_at=NOW,
    )
    store.write_database_privilege_operation(directory, operation)
    store.write_database_privilege_result(
        directory,
        DatabasePrivilegeResultRecord(
            deployment_id=intent.deployment_id,
            operation_digest=document_digest(operation),
            policy_digest=operation.policy_digest,
            verification_digest=operation.verification_digest,
            completed_at=NOW,
        ),
    )
    _private_json(
        directory / MIGRATION_READBACK_RELATIVE_PATH,
        {
            "contract_version": 1,
            "document_kind": "finance-migration-readback",
            "schema_version": 6,
            "owner_bootstrap_schema_version_read_granted": schema_version_read_granted,
            "status": "succeeded",
        },
    )
    return store, directory


def _record_legacy_amendment(store: OperatorRecordStore, directory: Path) -> None:
    intent = store.load_intent(directory)
    base_result = store.load_database_privilege_result(directory)
    policy_path = directory / DATABASE_PRIVILEGE_AMENDMENT_POLICY_RELATIVE_PATH
    verification_path = directory / DATABASE_PRIVILEGE_AMENDMENT_VERIFICATION_RELATIVE_PATH
    policy_path.parent.mkdir(mode=0o700, parents=True)
    policy_path.write_text(
        'GRANT SELECT ON TABLE "public"."schema_migrations" TO "finance-owner-bootstrap";\n',
        encoding="utf-8",
    )
    verification_path.write_text(
        "SELECT 'finance_owner_bootstrap_schema_read_verified';\n",
        encoding="utf-8",
    )
    policy_path.chmod(0o600)
    verification_path.chmod(0o600)
    operation = DatabasePrivilegeAmendmentOperationRecord(
        deployment_id=intent.deployment_id,
        intent_digest=document_digest(intent),
        application_source_revision=intent.application_source_revision,
        operator_source_revision="d" * 40,
        base_result_digest=document_digest(base_result),
        migration_readback_digest=file_digest(
            directory / MIGRATION_READBACK_RELATIVE_PATH,
            "Finance migration readback",
        ),
        project_id=intent.project_id,
        project_number=intent.project_number,
        region="us-west1",
        operator_account=intent.authenticated_gcloud_account,
        bootstrap_role="finance-owner-bootstrap",
        policy_digest=file_digest(policy_path, "database privilege amendment policy"),
        verification_digest=file_digest(
            verification_path,
            "database privilege amendment verification",
        ),
        approved_at=NOW,
    )
    store.write_database_privilege_amendment_operation(directory, operation)
    store.write_database_privilege_amendment_result(
        directory,
        DatabasePrivilegeAmendmentResultRecord(
            deployment_id=intent.deployment_id,
            operation_digest=document_digest(operation),
            base_result_digest=document_digest(base_result),
            policy_digest=operation.policy_digest,
            verification_digest=operation.verification_digest,
            completed_at=NOW,
        ),
    )


class BootstrapRunner:
    def __init__(self, backend_image: str) -> None:
        self.backend_image = backend_image
        self.calls: list[tuple[str, ...]] = []
        self.secret_value: str | None = None
        self.log_reads = 0

    def run_with_input(self, arguments: Sequence[str], input_text: str) -> CommandResult:
        self.secret_value = input_text
        return self.run(arguments)

    def run(self, arguments: Sequence[str]) -> CommandResult:
        command = tuple(arguments)
        self.calls.append(command)
        if command[:2] == ("auth", "list"):
            return CommandResult(0, ACCOUNT + "\n", "")
        if command[:3] == ("run", "jobs", "describe"):
            return CommandResult(
                0,
                json.dumps(
                    {
                        "name": (
                            f"projects/{PROJECT_ID}/locations/us-west1/jobs/"
                            "aifa-staging-bootstrap-owner"
                        ),
                        "template": {
                            "template": {
                                "serviceAccount": (
                                    "finance-owner-bootstrap@finance-app-staging."
                                    "iam.gserviceaccount.com"
                                ),
                                "containers": [
                                    {
                                        "name": "operator",
                                        "image": self.backend_image,
                                        "command": ["python"],
                                        "args": [
                                            "-m",
                                            "ai_finance_assistant.identity.operator",
                                            "deployed-bootstrap-owner",
                                        ],
                                        "env": [
                                            {
                                                "name": (
                                                    "AIFA_APP_PLATFORM_INTEGRATION_BUNDLE_DIGEST"
                                                ),
                                                "value": BUNDLE_DIGEST,
                                            },
                                            {
                                                "name": (
                                                    "AIFA_OWNER_BOOTSTRAP_CHALLENGE_SECRET_RESOURCE"
                                                ),
                                                "value": (
                                                    "projects/finance-app-staging/secrets/"
                                                    "finance-staging-owner-bootstrap-challenge/"
                                                    "versions/latest"
                                                ),
                                            },
                                        ],
                                    }
                                ],
                            }
                        },
                    }
                ),
                "",
            )
        if command[:4] == (
            "secrets",
            "versions",
            "list",
            "finance-staging-owner-bootstrap-challenge",
        ):
            return CommandResult(0, "[]", "")
        if command[:3] == ("secrets", "versions", "add"):
            assert "--data-file=-" in command
            return CommandResult(
                0,
                json.dumps(
                    {
                        "name": (
                            f"projects/{PROJECT_NUMBER}/secrets/"
                            "finance-staging-owner-bootstrap-challenge/versions/3"
                        ),
                        "state": "ENABLED",
                    }
                ),
                "",
            )
        if command[:3] == ("run", "jobs", "execute"):
            return CommandResult(
                0,
                json.dumps(
                    {
                        "metadata": {"name": "aifa-staging-bootstrap-owner-abc12"},
                        "status": {"conditions": [{"type": "Started", "status": "True"}]},
                    }
                ),
                "",
            )
        if command[:2] == ("logging", "read"):
            self.log_reads += 1
            payload = (
                "FINANCE_OWNER_BOOTSTRAP_ARMED"
                if self.log_reads == 1
                else "FINANCE_OWNER_BOOTSTRAP_RESULT "
                + json.dumps(
                    {
                        "backend": "postgres",
                        "bootstrap": "consumed",
                        "bootstrap_method": "app_platform_authenticated_login",
                        "consumed_at": "2026-12-04T07:02:00+00:00",
                        "display_email_present": False,
                        "identity_contract_version": 2,
                        "platform_integration_bundle_digest": BUNDLE_DIGEST,
                        "principal_id": PRINCIPAL_ID,
                        "role": "owner",
                        "status": "active",
                    },
                    sort_keys=True,
                )
            )
            return CommandResult(0, json.dumps([{"textPayload": payload}]), "")
        if command[:4] == ("secrets", "versions", "destroy", "3"):
            return CommandResult(0, json.dumps({"state": "DESTROYED"}), "")
        if command[:4] == ("run", "jobs", "executions", "describe"):
            return CommandResult(
                0,
                json.dumps(
                    {
                        "metadata": {"name": "aifa-staging-bootstrap-owner-abc12"},
                        "status": {
                            "conditions": [{"type": "Completed", "status": "True"}],
                            "failedCount": 0,
                        },
                    }
                ),
                "",
            )
        raise AssertionError(f"unexpected command: {command}")


class FailedArmRunner(BootstrapRunner):
    """Expose a failed execution before the bounded arm wait expires."""

    def run(self, arguments: Sequence[str]) -> CommandResult:
        command = tuple(arguments)
        if command[:2] == ("logging", "read"):
            self.calls.append(command)
            return CommandResult(0, "[]", "")
        if command[:4] == ("run", "jobs", "executions", "describe"):
            self.calls.append(command)
            return CommandResult(
                0,
                json.dumps(
                    {
                        "metadata": {"name": "aifa-staging-bootstrap-owner-abc12"},
                        "status": {
                            "conditions": [{"type": "Completed", "status": "False"}],
                            "failedCount": 1,
                        },
                    }
                ),
                "",
            )
        return super().run(arguments)


def test_job_readback_accepts_exact_gcloud_service_account_shape() -> None:
    """Normalize the Kubernetes-style identity field returned by gcloud run jobs describe."""

    backend_image = (
        f"us-west1-docker.pkg.dev/{PROJECT_ID}/finance-containers/"
        f"finance-assistant-backend@sha256:{'a' * 64}"
    )
    document = {
        "apiVersion": "run.googleapis.com/v1",
        "kind": "Job",
        "metadata": {"name": "aifa-staging-bootstrap-owner"},
        "spec": {
            "template": {
                "spec": {
                    "template": {
                        "spec": {
                            "serviceAccountName": (
                                "finance-owner-bootstrap@finance-app-staging."
                                "iam.gserviceaccount.com"
                            ),
                            "containers": [
                                {
                                    "name": "operator",
                                    "image": backend_image,
                                    "command": ["python"],
                                    "args": [
                                        "-m",
                                        "ai_finance_assistant.identity.operator",
                                        "deployed-bootstrap-owner",
                                    ],
                                    "env": [
                                        {
                                            "name": ("AIFA_APP_PLATFORM_INTEGRATION_BUNDLE_DIGEST"),
                                            "value": BUNDLE_DIGEST,
                                        },
                                        {
                                            "name": (
                                                "AIFA_OWNER_BOOTSTRAP_CHALLENGE_SECRET_RESOURCE"
                                            ),
                                            "value": (
                                                "projects/finance-app-staging/secrets/"
                                                "finance-staging-owner-bootstrap-challenge/"
                                                "versions/latest"
                                            ),
                                        },
                                    ],
                                }
                            ],
                        }
                    }
                }
            }
        },
    }

    validate_job_readback(
        document,
        expected_project_id=PROJECT_ID,
        expected_image=backend_image,
        expected_bundle_digest=BUNDLE_DIGEST,
    )


def test_job_readback_rejects_disagreeing_service_account_shapes() -> None:
    expected_identity = "finance-owner-bootstrap@finance-app-staging.iam.gserviceaccount.com"
    document = {
        "name": "aifa-staging-bootstrap-owner",
        "template": {"template": {"serviceAccount": expected_identity}},
        "spec": {
            "template": {
                "spec": {
                    "template": {
                        "spec": {
                            "serviceAccountName": (
                                "another-identity@finance-app-staging.iam.gserviceaccount.com"
                            )
                        }
                    }
                }
            }
        },
    }

    with pytest.raises(
        RuntimeError,
        match="owner-bootstrap job identity is invalid",
    ):
        validate_job_readback(
            document,
            expected_project_id=PROJECT_ID,
            expected_image="not-reached",
            expected_bundle_digest=BUNDLE_DIGEST,
        )


def test_operator_bootstraps_the_exact_candidate_in_deployed_state(tmp_path: Path) -> None:
    """The Make-level flow keeps the challenge secret and records exact consumed-owner evidence."""

    store, directory = _transaction(tmp_path)
    images = store.load_image_publication(directory)
    runner = BootstrapRunner(images.backend_image)
    opened: list[str] = []
    operator_output = StringIO()

    def open_browser(url: str) -> bool:
        opened.append(url)
        return True

    result = execute_owner_bootstrap(
        store=store,
        deployment_id=store.load_intent(directory).deployment_id,
        runner=runner,
        confirm=lambda _prompt: True,
        open_browser=open_browser,
        challenge_factory=lambda: CHALLENGE,
        sleep=lambda _seconds: None,
        clock=lambda: NOW,
        output=operator_output,
    )

    assert result.status == "created"
    assert result.record.principal_id == PRINCIPAL_ID
    assert result.record.challenge_secret_version_destroyed is True
    assert runner.secret_value == CHALLENGE
    assert re.fullmatch(r"sha256:[0-9a-f]{64}", result.record.integration_bundle_digest)
    assert len(opened) == 1
    assert not (directory / "handoff/application-attachment-bundle.v3.json").exists()
    assert not (directory / "qualification/platform-registration-result.json").exists()
    logout = urlsplit(opened[0])
    assert f"{logout.scheme}://{logout.netloc}{logout.path}" == (
        "https://apps-staging.comfforts.com/_platform/logout"
    )
    return_to = parse_qs(logout.query)["return_to"][0]
    assert urlsplit(return_to).path == "/finance_assistant/api/v1/identity/bootstrap-owner"
    assert parse_qs(urlsplit(return_to).query) == {"bootstrap_token": [CHALLENGE]}
    assert (directory / "qualification/owner-bootstrap.v1.json").is_file()
    assert CHALLENGE not in (directory / "qualification/owner-bootstrap.v1.json").read_text(
        encoding="utf-8"
    )
    assert all(CHALLENGE not in " ".join(command) for command in runner.calls)
    assert any("--data-file=-" in command for command in runner.calls)
    presented = operator_output.getvalue()
    assert (
        "Temporary owner-bootstrap challenge: Secret Manager version destroyed before login."
        in presented
    )
    assert "finance-staging-owner-bootstrap-challenge" not in presented
    assert CHALLENGE not in presented


def test_owner_bootstrap_accepts_current_base_or_verified_legacy_amendment(
    tmp_path: Path,
) -> None:
    current_store, current_directory = _transaction(tmp_path / "current")
    _require_database_privilege_prerequisite(current_store, current_directory)

    legacy_store, legacy_directory = _transaction(
        tmp_path / "legacy",
        schema_version_read_granted=False,
    )
    with pytest.raises(
        RuntimeError,
        match="app-platform-owner-bootstrap-prerequisites",
    ):
        _require_database_privilege_prerequisite(legacy_store, legacy_directory)

    _record_legacy_amendment(legacy_store, legacy_directory)
    _require_database_privilege_prerequisite(legacy_store, legacy_directory)


def test_failed_job_is_reported_during_arm_wait_and_challenge_is_destroyed(
    tmp_path: Path,
) -> None:
    store, directory = _transaction(tmp_path)
    runner = FailedArmRunner(store.load_image_publication(directory).backend_image)
    output = StringIO()

    with pytest.raises(RuntimeError, match="owner-bootstrap execution failed"):
        execute_owner_bootstrap(
            store=store,
            deployment_id=store.load_intent(directory).deployment_id,
            runner=runner,
            confirm=lambda _prompt: True,
            challenge_factory=lambda: CHALLENGE,
            sleep=lambda _seconds: None,
            output=output,
        )

    assert any(command[:4] == ("secrets", "versions", "destroy", "3") for command in runner.calls)
    assert "Waiting for owner-bootstrap job" in output.getvalue()


def test_make_interface_requires_only_the_exact_deployment_id() -> None:
    makefile = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
    target = makefile.split("bootstrap-owner:", maxsplit=1)[1].split("\n\n", maxsplit=1)[0]

    assert 'test -n "$(DEPLOYMENT_ID)"' in target
    assert "finance_assistant_infrastructure.owner_bootstrap_operator" in target
    assert "INTEGRATION_BUNDLE" not in target
    assert "INTEGRATION_BUNDLE_DIGEST" not in target


def test_make_exposes_the_legacy_privilege_amendment_separately() -> None:
    makefile = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
    target = makefile.split(
        "app-platform-owner-bootstrap-prerequisites:",
        maxsplit=1,
    )[1].split("\n\n", maxsplit=1)[0]

    assert "--operation owner-bootstrap-schema-read-amendment" in target
    assert "app-platform-source-check" not in target


def test_existing_bootstrap_evidence_rebinds_finance_deployment_inputs(tmp_path: Path) -> None:
    store, directory = _transaction(tmp_path)
    runner = BootstrapRunner(store.load_image_publication(directory).backend_image)
    deployment_id = store.load_intent(directory).deployment_id
    execute_owner_bootstrap(
        store=store,
        deployment_id=deployment_id,
        runner=runner,
        confirm=lambda _prompt: True,
        open_browser=lambda _url: True,
        challenge_factory=lambda: CHALLENGE,
        sleep=lambda _seconds: None,
        clock=lambda: NOW,
    )
    replay_runner = BootstrapRunner(store.load_image_publication(directory).backend_image)

    replay = execute_owner_bootstrap(
        store=store,
        deployment_id=deployment_id,
        runner=replay_runner,
        confirm=lambda _prompt: pytest.fail("exact evidence replay must not prompt"),
    )

    assert replay.status == "unchanged"
    assert replay_runner.calls == []
    foundation_path = directory / "terraform/foundation/output.json"
    foundation = json.loads(foundation_path.read_text(encoding="utf-8"))
    foundation["foundation"]["value"]["managed_state"]["operator_jobs"]["owner_bootstrap"] = (
        "another-job"
    )
    _private_json(foundation_path, foundation)
    with pytest.raises(OperatorRecordError, match="disagrees with transaction"):
        execute_owner_bootstrap(
            store=store,
            deployment_id=deployment_id,
            runner=replay_runner,
            confirm=lambda _prompt: True,
        )


def test_browser_adapter_records_an_unexpected_error_at_its_boundary(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def fail(_url: str) -> bool:
        raise RuntimeError("private browser failure")

    monkeypatch.setattr("webbrowser.open", fail)
    diagnostics = OperatorDiagnostics(
        "owner-bootstrap",
        diagnostic_id_factory=lambda: "7" * 32,
    )

    with pytest.raises(UnexpectedInfrastructureError) as raised:
        _open_browser("https://apps-staging.comfforts.com", diagnostics)

    assert isinstance(raised.value.__cause__, RuntimeError)
    output = capsys.readouterr().err
    assert output.count("event=unexpected-error") == 1
    assert "private browser failure" not in output
