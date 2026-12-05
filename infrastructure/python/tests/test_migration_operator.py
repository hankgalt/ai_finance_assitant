"""Exact Finance migration job readback tests."""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import UTC, datetime

import pytest

from finance_assistant_infrastructure.attachments import FinanceMigrationReadback
from finance_assistant_infrastructure.gcp_project import CommandResult, GcloudCommandRunner
from finance_assistant_infrastructure.migration_operator import (
    MigrationOperatorError,
    _execution_list,
    _validate_existing_readback,
    active_execution_names,
    build_migration_readback,
    execution_name,
    failure_detail,
    new_execution_name,
    validate_job_readback,
)
from finance_assistant_infrastructure.operator_diagnostics import OperatorDiagnostics

IMAGE = "us-west1-docker.pkg.dev/finance-app-staging/finance-containers/backend@sha256:" + (
    "a" * 64
)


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


def test_migration_readback_uses_current_contract_and_accepts_only_true_legacy_proof() -> None:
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

    assert _validate_existing_readback(document, **inputs) == "aifa-staging-migrate-abc12"
    legacy = {**document, "owner_bootstrap_schema_version_read_granted": True}
    assert _validate_existing_readback(legacy, **inputs) == "aifa-staging-migrate-abc12"
    assert (
        FinanceMigrationReadback.model_validate(legacy).model_dump(mode="json", exclude_none=True)
        == document
    )

    legacy["owner_bootstrap_schema_version_read_granted"] = False
    with pytest.raises(MigrationOperatorError, match="exact transaction"):
        _validate_existing_readback(legacy, **inputs)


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
    assert "owner_bootstrap_schema_version_read_granted" not in document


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
