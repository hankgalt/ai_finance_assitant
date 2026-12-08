"""Exact Finance migration job readback tests."""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import ClassVar, cast

import pytest

from finance_assistant_infrastructure import migration_operator
from finance_assistant_infrastructure.attachments import FinanceMigrationReadback
from finance_assistant_infrastructure.gcp_project import CommandResult, GcloudCommandRunner
from finance_assistant_infrastructure.integration_input import document_digest
from finance_assistant_infrastructure.migration_operator import (
    FINANCE_SCHEMA_CONTRACT_DIGEST,
    MigrationOperatorError,
    ReusableMigration,
    _execution_list,
    _validate_existing_readback,
    active_execution_names,
    build_migration_readback,
    discover_reusable_migration,
    execution_name,
    failure_detail,
    new_execution_name,
    schema_execution_command,
    validate_execution_evidence,
    validate_job_readback,
)
from finance_assistant_infrastructure.operator_diagnostics import OperatorDiagnostics
from finance_assistant_infrastructure.operator_records import (
    DATABASE_PRIVILEGE_RESULT_RELATIVE_PATH,
    LEGACY_MIGRATION_READBACK_RELATIVE_PATH,
    MIGRATION_READBACK_RELATIVE_PATH,
    OperatorRecordStore,
)

IMAGE = "us-west1-docker.pkg.dev/finance-app-staging/finance-containers/backend@sha256:" + (
    "a" * 64
)
REPO_ROOT = Path(__file__).resolve().parents[3]


def _job(image: str = IMAGE) -> dict[str, object]:
    return {
        "name": "projects/finance-app-staging/locations/us-west1/jobs/aifa-staging-migrate",
        "template": {
            "template": {
                "containers": [
                    {
                        "name": "operator",
                        "image": image,
                        "command": ["python"],
                        "args": [
                            "-m",
                            "ai_finance_assistant.persistence.cli",
                            "migrate",
                        ],
                    }
                ]
            }
        },
    }


def _execution(
    name: str,
    *,
    command: str = "migrate",
    image: str = IMAGE,
) -> dict[str, object]:
    """Return a completed bounded Cloud Run execution fixture."""

    return {
        "metadata": {"name": name},
        "spec": {
            "template": {
                "spec": {
                    "containers": [
                        {
                            "name": "operator",
                            "image": image,
                            "args": [
                                "-m",
                                "ai_finance_assistant.persistence.cli",
                                command,
                            ],
                        }
                    ]
                }
            }
        },
        "status": {"conditions": [{"type": "Completed", "status": "True"}]},
    }


def test_schema_contract_digest_is_stable_and_versioned() -> None:
    """Bind runtime reuse evidence to the reviewed version-controlled schema contract."""

    contract = json.loads(
        (REPO_ROOT / "contracts/deployment/finance-schema.v1.json").read_text(encoding="utf-8")
    )

    assert contract["application_schema_version"] == 6
    assert document_digest(contract) == FINANCE_SCHEMA_CONTRACT_DIGEST


def test_job_readback_requires_exact_transaction_image() -> None:
    validate_job_readback(
        _job(),
        expected_job="aifa-staging-migrate",
        expected_image=IMAGE,
    )
    with pytest.raises(MigrationOperatorError, match="image"):
        validate_job_readback(
            _job(IMAGE.replace("a" * 64, "b" * 64)),
            expected_job="aifa-staging-migrate",
            expected_image=IMAGE,
        )


def test_execution_readback_requires_completed_without_failures() -> None:
    document = {
        "metadata": {"name": "aifa-staging-migrate-abc12"},
        "status": {"conditions": [{"type": "Completed", "status": "True"}], "failedCount": 0},
    }
    assert execution_name(document) == "aifa-staging-migrate-abc12"
    document["status"]["failedCount"] = 1  # type: ignore[index]
    with pytest.raises(MigrationOperatorError, match="did not succeed"):
        execution_name(document)


def test_migration_readback_preserves_v1_history_and_validates_current_v2_binding() -> None:
    document = {
        "contract_version": 1,
        "document_kind": "finance-migration-readback",
        "project_id": "finance-app-staging",
        "project_number": "123456789012",
        "region": "us-west1",
        "deployment_stage": "qualification",
        "application_source_revision": "c" * 40,
        "backend_image": IMAGE,
        "database_privilege_result_digest": "sha256:" + "d" * 64,
        "job_name": "aifa-staging-migrate",
        "execution_name": "aifa-staging-migrate-abc12",
        "schema_version": 6,
        "status": "succeeded",
        "observed_at": "2026-12-04T23:59:00Z",
    }
    inputs = {
        "project_id": "finance-app-staging",
        "project_number": "123456789012",
        "region": "us-west1",
        "deployment_stage": "qualification",
        "source_revision": "c" * 40,
        "backend_image": IMAGE,
        "privilege_result_digest": "sha256:" + "d" * 64,
        "job": "aifa-staging-migrate",
    }

    legacy = {**document, "owner_bootstrap_schema_version_read_granted": True}
    assert (
        FinanceMigrationReadback.model_validate(legacy).model_dump(mode="json", exclude_none=True)
        == document
    )

    legacy["owner_bootstrap_schema_version_read_granted"] = False
    with pytest.raises(ValueError):
        FinanceMigrationReadback.model_validate(legacy)

    current = {
        **document,
        "contract_version": 2,
        "schema_contract_digest": FINANCE_SCHEMA_CONTRACT_DIGEST,
        "result_mode": "migrated",
    }
    readback = _validate_existing_readback(current, **inputs)
    assert readback.execution_name == "aifa-staging-migrate-abc12"
    assert readback.result_mode == "migrated"


def test_new_migration_readback_is_emitted_through_the_attachment_contract() -> None:
    readback = build_migration_readback(
        project_id="finance-app-staging",
        project_number="123456789012",
        region="us-west1",
        deployment_stage="qualification",
        source_revision="c" * 40,
        backend_image=IMAGE,
        privilege_result_digest="sha256:" + "d" * 64,
        job="aifa-staging-migrate",
        execution="aifa-staging-migrate-abc12",
        observed_at=datetime(2026, 12, 4, 23, 59, tzinfo=UTC),
    )

    document = readback.model_dump(mode="json", exclude_none=True)
    assert FinanceMigrationReadback.model_validate(document) == readback
    assert document["contract_version"] == 2
    assert document["result_mode"] == "migrated"
    assert document["schema_contract_digest"] == FINANCE_SCHEMA_CONTRACT_DIGEST
    assert "owner_bootstrap_schema_version_read_granted" not in document


def test_reused_readback_requires_complete_prior_provenance() -> None:
    source = ReusableMigration(
        deployment_id="20261205T070416Z-ab52a1bfca82-r35",
        readback_digest="sha256:" + "e" * 64,
        execution_name="aifa-staging-migrate-source",
        observed_at=datetime(2026, 12, 5, 7, 4, 16, tzinfo=UTC),
    )
    readback = build_migration_readback(
        project_id="finance-app-staging",
        project_number="123456789012",
        region="us-west1",
        deployment_stage="qualification",
        source_revision="c" * 40,
        backend_image=IMAGE,
        privilege_result_digest="sha256:" + "d" * 64,
        job="aifa-staging-migrate",
        execution="aifa-staging-migrate-verify",
        observed_at=datetime(2026, 12, 7, 23, 59, tzinfo=UTC),
        result_mode="reused",
        reused_from=source,
    )

    assert readback.result_mode == "reused"
    assert readback.reused_from_deployment_id == source.deployment_id
    assert readback.reused_from_readback_digest == source.readback_digest
    invalid = readback.model_dump(mode="json", exclude_none=True)
    invalid.pop("reused_from_readback_digest")
    with pytest.raises(ValueError, match="incomplete provenance"):
        FinanceMigrationReadback.model_validate(invalid)


def test_schema_execution_mode_is_bound_to_exact_current_image_and_command() -> None:
    migrated = _execution("aifa-staging-migrate-migrated")
    validate_execution_evidence(
        migrated,
        expected_execution="aifa-staging-migrate-migrated",
        expected_image=IMAGE,
        result_mode="migrated",
    )
    reused = _execution("aifa-staging-migrate-verified", command="verify")
    validate_execution_evidence(
        reused,
        expected_execution="aifa-staging-migrate-verified",
        expected_image=IMAGE,
        result_mode="reused",
    )
    with pytest.raises(MigrationOperatorError, match="result mode"):
        validate_execution_evidence(
            migrated,
            expected_execution="aifa-staging-migrate-migrated",
            expected_image=IMAGE,
            result_mode="reused",
        )

    command = schema_execution_command(
        job="aifa-staging-migrate",
        project_id="finance-app-staging",
        region="us-west1",
        result_mode="reused",
    )
    assert command[-2:] == [
        "--container=operator",
        "--args=-m,ai_finance_assistant.persistence.cli,verify",
    ]


def test_reuse_discovery_requires_same_database_and_uses_embedded_observation_time(
    tmp_path: Path,
) -> None:
    """Offer only the newest successful record for the same durable Cloud SQL database."""

    class DiscoveryStore:
        """Minimal canonical-store projection needed by reuse discovery."""

        root = tmp_path

        def load_intent(self, directory: Path) -> SimpleNamespace:
            """Return the deployment ID encoded by the deterministic test directory."""

            return SimpleNamespace(deployment_id=directory.name)

    def write_private(path: Path, value: object) -> None:
        """Create one mode-0600 JSON fixture beneath the private test root."""

        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value), encoding="utf-8")
        path.chmod(0o600)

    def write_candidate(
        deployment_id: str,
        *,
        observed_at: str,
        database: str = "finance",
    ) -> None:
        """Write compatible legacy evidence and its exact foundation database identity."""

        directory = tmp_path / "staging/candidate" / deployment_id
        write_private(
            directory / LEGACY_MIGRATION_READBACK_RELATIVE_PATH,
            {
                "contract_version": 1,
                "document_kind": "finance-migration-readback",
                "project_id": "finance-app-staging",
                "project_number": "123456789012",
                "region": "us-west1",
                "deployment_stage": "qualification",
                "application_source_revision": "c" * 40,
                "backend_image": IMAGE,
                "database_privilege_result_digest": "sha256:" + "d" * 64,
                "job_name": "aifa-staging-migrate",
                "execution_name": f"aifa-staging-migrate-{deployment_id[-2:]}",
                "schema_version": 6,
                "status": "succeeded",
                "observed_at": observed_at,
            },
        )
        write_private(
            directory / "terraform/foundation/output.json",
            {
                "foundation": {
                    "sensitive": False,
                    "value": {
                        "managed_state": {
                            "database_name": database,
                            "instance_connection_name": (
                                "finance-app-staging:us-west1:finance-postgres"
                            ),
                        }
                    },
                }
            },
        )

    older = "20261205T070416Z-ab52a1bfca82-r35"
    newest = "20261207T222556Z-44dabe6ccf2c-r39"
    wrong_database = "20261207T231016Z-2a74f51c7816-r40"
    current = tmp_path / "staging/dirty/20261207T235959Z-cccccccccccc-r41"
    write_candidate(older, observed_at="2026-12-05T07:04:16Z")
    write_candidate(newest, observed_at="2026-12-07T22:25:56Z")
    write_candidate(
        wrong_database,
        observed_at="2026-12-07T23:10:16Z",
        database="another_database",
    )

    discovered = discover_reusable_migration(
        store=cast(OperatorRecordStore, DiscoveryStore()),
        current_directory=current,
        project_id="finance-app-staging",
        project_number="123456789012",
        region="us-west1",
        database_identity=(
            "finance-app-staging:us-west1:finance-postgres",
            "finance",
        ),
    )

    assert discovered is not None
    assert discovered.deployment_id == newest


def test_cli_approves_current_image_verification_then_records_reuse(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Exercise the public operator path without launching the mutation-capable command."""

    current_id = "20261207T235959Z-cccccccccccc-r41"
    source_id = "20261205T070416Z-ab52a1bfca82-r35"
    current = tmp_path / "staging/dirty" / current_id
    source = tmp_path / "staging/candidate" / source_id

    def write_private(path: Path, value: object) -> None:
        """Write one canonical owner-private test input."""

        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value), encoding="utf-8")
        path.chmod(0o600)

    foundation = {
        "foundation": {
            "sensitive": False,
            "value": {
                "managed_state": {
                    "database_name": "finance",
                    "instance_connection_name": ("finance-app-staging:us-west1:finance-postgres"),
                    "operator_jobs": {"migration": "aifa-staging-migrate"},
                }
            },
        }
    }
    write_private(current / "terraform/foundation/output.json", foundation)
    write_private(source / "terraform/foundation/output.json", foundation)
    write_private(current / DATABASE_PRIVILEGE_RESULT_RELATIVE_PATH, {"status": "succeeded"})
    write_private(
        source / LEGACY_MIGRATION_READBACK_RELATIVE_PATH,
        {
            "contract_version": 1,
            "document_kind": "finance-migration-readback",
            "project_id": "finance-app-staging",
            "project_number": "123456789012",
            "region": "us-west1",
            "deployment_stage": "qualification",
            "application_source_revision": "b" * 40,
            "backend_image": IMAGE,
            "database_privilege_result_digest": "sha256:" + "d" * 64,
            "job_name": "aifa-staging-migrate",
            "execution_name": "aifa-staging-migrate-source",
            "schema_version": 6,
            "status": "succeeded",
            "observed_at": "2026-12-05T07:04:16Z",
        },
    )

    class Store:
        """Supply exact transaction inputs while retaining filesystem discovery."""

        root = tmp_path
        intent = SimpleNamespace(
            deployment_id=current_id,
            project_id="finance-app-staging",
            project_number="123456789012",
            deployment_stage="qualification",
            application_source_revision="c" * 40,
        )

        def find_deployment(self, deployment_id: str) -> Path:
            """Resolve only the selected current transaction."""

            assert deployment_id == current_id
            return current

        def load_intent(self, directory: Path) -> SimpleNamespace:
            """Return current or source identity from its deterministic directory."""

            if directory == current:
                return self.intent
            return SimpleNamespace(deployment_id=directory.name)

        def load_image_publication(self, directory: Path) -> SimpleNamespace:
            """Return the exact current backend image and region."""

            assert directory == current
            return SimpleNamespace(region="us-west1", backend_image=IMAGE)

        def load_database_privilege_result(self, directory: Path) -> dict[str, str]:
            """Return the exact completed privilege evidence mapping."""

            assert directory == current
            return {"status": "succeeded"}

    verification = _execution("aifa-staging-migrate-verified", command="verify")

    class Runner:
        """Return deterministic job, execution-list, verification, and describe results."""

        commands: ClassVar[list[list[str]]] = []

        def __init__(self, **_kwargs: object) -> None:
            """Accept the production diagnostic dependency without external access."""

        def run(self, arguments: Sequence[str]) -> CommandResult:
            """Return the provider fixture matching one exact allow-listed command."""

            command = list(arguments)
            self.commands.append(command)
            if command[:3] == ["run", "jobs", "describe"]:
                return CommandResult(0, json.dumps(_job()), "")
            if command[:4] == ["run", "jobs", "executions", "list"]:
                return CommandResult(0, "[]", "")
            if command[:3] == ["run", "jobs", "execute"]:
                assert command[-1].endswith(",verify")
                return CommandResult(0, json.dumps(verification), "")
            if command[:4] == ["run", "jobs", "executions", "describe"]:
                return CommandResult(0, json.dumps(verification), "")
            raise AssertionError(f"unexpected provider command: {command[:4]}")

    approvals = iter(("y", "y"))
    monkeypatch.setattr(migration_operator, "OperatorRecordStore", lambda _root: Store())
    monkeypatch.setattr(migration_operator, "GcloudCommandRunner", Runner)
    monkeypatch.setattr("builtins.input", lambda _prompt: next(approvals))

    assert (
        migration_operator.main(["--deployment-id", current_id, "--records-root", str(tmp_path)])
        == 0
    )

    record = FinanceMigrationReadback.model_validate_json(
        (current / MIGRATION_READBACK_RELATIVE_PATH).read_bytes()
    )
    assert record.result_mode == "reused"
    assert record.reused_from_deployment_id == source_id
    assert not any(
        command[:3] == ["run", "jobs", "execute"] and "--container=operator" not in command
        for command in Runner.commands
    )
    terminal = capsys.readouterr()
    assert "READ-ONLY SCHEMA VERIFICATION SUCCEEDED" in terminal.err
    assert '"result_mode": "reused"' in terminal.out


def test_migration_retry_refuses_an_active_exact_job_execution() -> None:
    executions = [
        {
            "metadata": {"name": "aifa-staging-migrate-running"},
            "status": {"conditions": [{"type": "Started", "status": "True"}]},
        },
        {
            "metadata": {"name": "aifa-staging-migrate-done"},
            "status": {"conditions": [{"type": "Completed", "status": "True"}]},
        },
    ]

    assert active_execution_names(executions) == ("aifa-staging-migrate-running",)


def test_failed_migration_is_bound_to_one_new_execution_with_bounded_detail() -> None:
    before = [
        {
            "metadata": {"name": "aifa-staging-migrate-old"},
            "status": {"conditions": [{"type": "Completed", "status": "True"}]},
        }
    ]
    after = [
        *before,
        {
            "metadata": {"name": "aifa-staging-migrate-new"},
            "status": {
                "conditions": [
                    {
                        "type": "Completed",
                        "status": "False",
                        "reason": "NonZeroExitCode",
                        "message": "Task aifa-staging-migrate-new-task0 failed",
                    }
                ],
                "failedCount": 1,
            },
        },
    ]
    tasks = [
        {
            "metadata": {"name": "aifa-staging-migrate-new-task0"},
            "status": {"lastAttemptResult": {"exitCode": 1}},
        }
    ]

    assert new_execution_name(before, after) == "aifa-staging-migrate-new"
    detail = failure_detail(after[-1], tasks)
    assert detail.reason == "NonZeroExitCode"
    assert detail.message == "migration task failed"
    assert detail.task_exit_codes == (1,)


def test_failed_migration_requires_one_unambiguous_new_execution() -> None:
    after = [
        {"metadata": {"name": "aifa-staging-migrate-a"}},
        {"metadata": {"name": "aifa-staging-migrate-b"}},
    ]
    with pytest.raises(MigrationOperatorError, match="exact failed migration execution"):
        new_execution_name([], after)


def test_migration_execution_list_uses_secret_safe_shared_diagnostics(
    capsys: pytest.CaptureFixture[str],
) -> None:
    account = "finance-operator@example.com"

    class ExecutionRunner(GcloudCommandRunner):
        def run(self, arguments: Sequence[str]) -> CommandResult:
            del arguments
            return CommandResult(
                0,
                json.dumps(
                    [
                        {
                            "metadata": {"name": "aifa-staging-migrate-done"},
                            "status": {"conditions": [{"type": "Completed"}]},
                            "private": account,
                        }
                    ]
                ),
                "",
            )

    executions = _execution_list(
        ExecutionRunner(),
        project="finance-app-staging",
        region="us-west1",
        job="aifa-staging-migrate",
        diagnostics=OperatorDiagnostics("migration", debug=True),
    )

    assert len(executions) == 1
    diagnostic = capsys.readouterr().err
    assert "operation=list-migration-executions exit=0" in diagnostic
    assert "response=items=1" in diagnostic
    assert account not in diagnostic
