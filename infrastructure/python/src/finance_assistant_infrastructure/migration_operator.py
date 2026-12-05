"""Execute and bind the exact Finance schema migration Cloud Run job."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, cast

from pydantic import ValidationError

from finance_assistant_infrastructure.attachments import FinanceMigrationReadback
from finance_assistant_infrastructure.gcp_project import (
    GcloudCommandRunner,
    ProjectOperationError,
)
from finance_assistant_infrastructure.integration_input import document_digest
from finance_assistant_infrastructure.operator_diagnostics import (
    OperatorDiagnostics,
    OperatorDiagnosticsError,
    debug_enabled,
)
from finance_assistant_infrastructure.operator_records import (
    DATABASE_PRIVILEGE_RESULT_RELATIVE_PATH,
    DEFAULT_OPERATOR_RECORDS_ROOT,
    MIGRATION_READBACK_RELATIVE_PATH,
    MigrationAttemptRecord,
    OperatorRecordError,
    OperatorRecordStore,
    read_private_json,
)


class MigrationOperatorError(RuntimeError):
    """Raised when the exact migration cannot be proven without exposing provider output."""


@dataclass(frozen=True, slots=True)
class MigrationFailureDetail:
    """Bounded non-sensitive failure facts from one exact execution and its tasks."""

    reason: str
    message: Literal["migration task failed"]
    task_exit_codes: tuple[int, ...]


def build_migration_readback(
    *,
    project_id: str,
    project_number: str,
    region: str,
    deployment_stage: Literal["qualification", "staging", "production"],
    source_revision: str,
    backend_image: str,
    privilege_result_digest: str,
    job: str,
    execution: str,
    observed_at: datetime,
) -> FinanceMigrationReadback:
    """Create migration evidence through the same closed contract consumed downstream."""

    return FinanceMigrationReadback(
        contract_version=1,
        document_kind="finance-migration-readback",
        project_id=project_id,
        project_number=project_number,
        region=region,
        deployment_stage=deployment_stage,
        application_source_revision=source_revision,
        backend_image=backend_image,
        database_privilege_result_digest=privilege_result_digest,
        job_name=job,
        execution_name=execution,
        schema_version=6,
        status="succeeded",
        observed_at=observed_at,
    )


def _foundation_value(deployment_directory: Path) -> Mapping[str, Any]:
    document = read_private_json(
        deployment_directory / "terraform/foundation/output.json",
        "foundation Terraform output",
    )
    entry = document.get("foundation")
    if not isinstance(entry, Mapping) or entry.get("sensitive") is not False:
        raise MigrationOperatorError("foundation Terraform output is invalid")
    value = entry.get("value")
    if not isinstance(value, Mapping):
        raise MigrationOperatorError("foundation Terraform output is invalid")
    return cast(Mapping[str, Any], value)


def _migration_job(value: Mapping[str, Any]) -> str:
    managed_state = value.get("managed_state")
    if not isinstance(managed_state, Mapping):
        raise MigrationOperatorError("foundation output has no managed-state interface")
    jobs = managed_state.get("operator_jobs")
    if not isinstance(jobs, Mapping) or jobs.get("migration") != "aifa-staging-migrate":
        raise MigrationOperatorError("foundation output has no exact migration job")
    return "aifa-staging-migrate"


def _find_container(document: Mapping[str, Any], name: str) -> Mapping[str, Any]:
    """Find one named container in the bounded provider response."""

    pending: list[Any] = [document]
    matches: list[Mapping[str, Any]] = []
    while pending:
        value = pending.pop()
        if isinstance(value, Mapping):
            if value.get("name") == name and isinstance(value.get("image"), str):
                matches.append(cast(Mapping[str, Any], value))
            pending.extend(value.values())
        elif isinstance(value, list):
            pending.extend(value)
    if len(matches) != 1:
        raise MigrationOperatorError("migration job container readback is invalid")
    return matches[0]


def validate_job_readback(
    document: Mapping[str, Any],
    *,
    expected_job: str,
    expected_image: str,
) -> None:
    """Require the exact migration job name and transaction image before execution."""

    name = document.get("name")
    metadata = document.get("metadata")
    metadata_name = metadata.get("name") if isinstance(metadata, Mapping) else None
    if name not in {expected_job, None} and not str(name).endswith(f"/jobs/{expected_job}"):
        raise MigrationOperatorError("migration job readback identifies another job")
    if name is None and metadata_name != expected_job:
        raise MigrationOperatorError("migration job readback identifies another job")
    container = _find_container(document, "operator")
    if container.get("image") != expected_image:
        raise MigrationOperatorError("migration job image does not match the transaction")


def execution_name(document: Mapping[str, Any]) -> str:
    """Return a successful execution name from one completed provider response."""

    name = document.get("name")
    metadata = document.get("metadata")
    if not isinstance(name, str) and isinstance(metadata, Mapping):
        name = metadata.get("name")
    status = document.get("status")
    if not isinstance(name, str) or not name or not isinstance(status, Mapping):
        raise MigrationOperatorError("migration execution readback is invalid")
    conditions = status.get("conditions")
    if not isinstance(conditions, list):
        raise MigrationOperatorError("migration execution has no completion result")
    completed = any(
        isinstance(condition, Mapping)
        and condition.get("type") == "Completed"
        and str(condition.get("status")).lower() == "true"
        for condition in conditions
    )
    failed = status.get("failedCount", status.get("failed_count", 0))
    if not completed or failed not in {0, None}:
        raise MigrationOperatorError("migration execution did not succeed")
    return name.rsplit("/", 1)[-1]


def _execution_identity(document: Mapping[str, Any]) -> str | None:
    name = document.get("name")
    metadata = document.get("metadata")
    if not isinstance(name, str) and isinstance(metadata, Mapping):
        name = metadata.get("name")
    if not isinstance(name, str):
        return None
    short_name = name.rsplit("/", 1)[-1]
    if not short_name.startswith("aifa-staging-migrate-"):
        return None
    return short_name


def active_execution_names(executions: Sequence[Any]) -> tuple[str, ...]:
    """Return exact migration executions without a terminal Completed condition."""

    active: list[str] = []
    for value in executions:
        if not isinstance(value, Mapping):
            raise MigrationOperatorError("migration execution list readback is invalid")
        name = _execution_identity(value)
        status = value.get("status")
        if name is None or not isinstance(status, Mapping):
            raise MigrationOperatorError("migration execution list readback is invalid")
        conditions = status.get("conditions", [])
        if not isinstance(conditions, list):
            raise MigrationOperatorError("migration execution list readback is invalid")
        terminal = any(
            isinstance(condition, Mapping) and condition.get("type") == "Completed"
            for condition in conditions
        )
        if not terminal:
            active.append(name)
    return tuple(sorted(active))


def new_execution_name(before: Sequence[Any], after: Sequence[Any]) -> str:
    """Resolve exactly one execution created by the current bounded mutation."""

    before_names = {
        name
        for value in before
        if isinstance(value, Mapping) and (name := _execution_identity(value)) is not None
    }
    after_names = {
        name
        for value in after
        if isinstance(value, Mapping) and (name := _execution_identity(value)) is not None
    }
    created = sorted(after_names - before_names)
    if len(created) != 1:
        raise MigrationOperatorError("exact failed migration execution could not be identified")
    return created[0]


def failure_detail(
    execution: Mapping[str, Any],
    tasks: Sequence[Any],
) -> MigrationFailureDetail:
    """Extract only a reason and integer exit codes; never retain provider messages or logs."""

    status = execution.get("status")
    if not isinstance(status, Mapping):
        raise MigrationOperatorError("failed migration execution readback is invalid")
    conditions = status.get("conditions")
    if not isinstance(conditions, list):
        raise MigrationOperatorError("failed migration execution readback is invalid")
    reasons = [
        str(condition.get("reason"))
        for condition in conditions
        if isinstance(condition, Mapping)
        and condition.get("type") == "Completed"
        and isinstance(condition.get("reason"), str)
    ]
    reason = reasons[-1] if reasons else "UnknownFailure"
    if (
        not reason
        or len(reason) > 80
        or not all(character.isalnum() or character in "_.-" for character in reason)
    ):
        reason = "UnknownFailure"
    exit_codes: list[int] = []
    for task in tasks:
        if not isinstance(task, Mapping):
            raise MigrationOperatorError("failed migration task readback is invalid")
        task_status = task.get("status")
        attempt = task_status.get("lastAttemptResult") if isinstance(task_status, Mapping) else None
        exit_code = attempt.get("exitCode") if isinstance(attempt, Mapping) else None
        if isinstance(exit_code, int) and not isinstance(exit_code, bool):
            exit_codes.append(exit_code)
    return MigrationFailureDetail(
        reason=reason,
        message="migration task failed",
        task_exit_codes=tuple(exit_codes),
    )


def _provider_json(result_stdout: str, description: str) -> dict[str, Any]:
    try:
        value = json.loads(result_stdout)
    except json.JSONDecodeError as error:
        raise MigrationOperatorError(f"{description} is invalid") from error
    if not isinstance(value, dict):
        raise MigrationOperatorError(f"{description} is invalid")
    return cast(dict[str, Any], value)


def _private_write(path: Path, document: Mapping[str, Any]) -> None:
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            json.dump(document, output, indent=2, sort_keys=True)
            output.write("\n")
    except OSError as error:
        raise MigrationOperatorError("migration readback could not be created") from error


def _execution_list(
    gcloud: GcloudCommandRunner,
    *,
    project: str,
    region: str,
    job: str,
    diagnostics: OperatorDiagnostics | None = None,
) -> list[Any]:
    result = gcloud.run(
        [
            "run",
            "jobs",
            "executions",
            "list",
            f"--project={project}",
            f"--region={region}",
            f"--job={job}",
            "--limit=100",
            "--format=json",
        ]
    )
    if diagnostics is not None:
        diagnostics.provider_result(
            "list-migration-executions",
            returncode=result.returncode,
            stdout=result.stdout,
            stderr=result.stderr,
        )
    if result.returncode != 0:
        raise MigrationOperatorError("migration execution list readback failed")
    document = _provider_json_array(result.stdout, "migration execution list readback")
    if diagnostics is not None:
        diagnostics.response_shape("list-migration-executions", document)
    return document


def _provider_json_array(result_stdout: str, description: str) -> list[Any]:
    try:
        value = json.loads(result_stdout)
    except json.JSONDecodeError as error:
        raise MigrationOperatorError(f"{description} is invalid") from error
    if not isinstance(value, list):
        raise MigrationOperatorError(f"{description} is invalid")
    return value


def _execution_document(executions: Sequence[Any], name: str) -> Mapping[str, Any]:
    matches = [
        value
        for value in executions
        if isinstance(value, Mapping) and _execution_identity(value) == name
    ]
    if len(matches) != 1:
        raise MigrationOperatorError("exact failed migration execution readback is invalid")
    return cast(Mapping[str, Any], matches[0])


def _validate_existing_readback(
    document: Mapping[str, Any],
    *,
    project_id: str,
    project_number: str,
    region: str,
    deployment_stage: str,
    source_revision: str,
    backend_image: str,
    privilege_result_digest: str,
    job: str,
) -> str:
    try:
        readback = FinanceMigrationReadback.model_validate(document)
    except ValidationError as error:
        raise MigrationOperatorError(
            "existing migration readback disagrees with the exact transaction"
        ) from error
    bindings = {
        "project": readback.project_id == project_id,
        "project number": readback.project_number == project_number,
        "region": readback.region == region,
        "stage": readback.deployment_stage == deployment_stage,
        "source revision": readback.application_source_revision == source_revision,
        "backend image": readback.backend_image == backend_image,
        "database privilege result": readback.database_privilege_result_digest
        == privilege_result_digest,
        "job": readback.job_name == job,
    }
    failures = sorted(name for name, valid in bindings.items() if not valid)
    if failures:
        raise MigrationOperatorError(
            "existing migration readback disagrees with the exact transaction"
        )
    return readback.execution_name


def main(arguments: Sequence[str] | None = None) -> int:
    """Read, execute, and retain one exact migration with explicit approval."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deployment-id", required=True)
    parser.add_argument("--records-root", type=Path, default=DEFAULT_OPERATOR_RECORDS_ROOT)
    parser.add_argument(
        "--debug",
        action="store_true",
        help="emit bounded provider and phase diagnostics without payloads or identities",
    )
    selected = parser.parse_args(arguments)
    phase = "configuration"
    diagnostics = OperatorDiagnostics("migration")
    try:
        diagnostics = OperatorDiagnostics(
            "migration",
            debug=debug_enabled(selected.debug, os.environ),
        )
        diagnostics.phase("load-transaction", "reading immutable deployment inputs")
        phase = "load-transaction"
        store = OperatorRecordStore(selected.records_root)
        directory = store.find_deployment(selected.deployment_id)
        intent = store.load_intent(directory)
        foundation = _foundation_value(directory)
        job = _migration_job(foundation)
        images = store.load_image_publication(directory)
        if not (directory / DATABASE_PRIVILEGE_RESULT_RELATIVE_PATH).exists():
            raise MigrationOperatorError("database privilege initialization is required")
        privilege_result = store.load_database_privilege_result(directory)
        privilege_result_digest = document_digest(privilege_result)
        gcloud = GcloudCommandRunner()
        diagnostics.phase("read-job", "checking the exact migration job definition")
        phase = "read-job"
        description = gcloud.run(
            [
                "run",
                "jobs",
                "describe",
                job,
                f"--project={intent.project_id}",
                f"--region={images.region}",
                "--format=json",
            ]
        )
        diagnostics.provider_result(
            "read-migration-job",
            returncode=description.returncode,
            stdout=description.stdout,
            stderr=description.stderr,
        )
        if description.returncode != 0:
            raise MigrationOperatorError("migration job readback failed")
        job_document = _provider_json(description.stdout, "migration job readback")
        diagnostics.response_shape("read-migration-job", job_document)
        validate_job_readback(
            job_document,
            expected_job=job,
            expected_image=images.backend_image,
        )
        readback_path = directory / MIGRATION_READBACK_RELATIVE_PATH
        if readback_path.exists():
            diagnostics.phase(
                "verify-existing-readback",
                "checking immutable evidence and its provider execution",
            )
            phase = "verify-existing-readback"
            migration = read_private_json(readback_path, "migration readback")
            observed_execution = _validate_existing_readback(
                migration,
                project_id=intent.project_id,
                project_number=intent.project_number,
                region=images.region,
                deployment_stage=intent.deployment_stage,
                source_revision=intent.application_source_revision,
                backend_image=images.backend_image,
                privilege_result_digest=privilege_result_digest,
                job=job,
            )
            provider_execution = gcloud.run(
                [
                    "run",
                    "jobs",
                    "executions",
                    "describe",
                    observed_execution,
                    f"--project={intent.project_id}",
                    f"--region={images.region}",
                    "--format=json",
                ]
            )
            diagnostics.provider_result(
                "read-existing-migration-execution",
                returncode=provider_execution.returncode,
                stdout=provider_execution.stdout,
                stderr=provider_execution.stderr,
            )
            if provider_execution.returncode != 0:
                raise MigrationOperatorError("existing migration execution readback is invalid")
            provider_execution_document = _provider_json(
                provider_execution.stdout,
                "migration execution readback",
            )
            diagnostics.response_shape(
                "read-existing-migration-execution",
                provider_execution_document,
            )
            if execution_name(provider_execution_document) != observed_execution:
                raise MigrationOperatorError("existing migration execution readback is invalid")
            print(
                json.dumps(
                    {
                        "deployment_id": intent.deployment_id,
                        "execution_name": observed_execution,
                        "operation": "database-migration",
                        "outcome": "unchanged",
                        "schema_version": 6,
                        "status": "succeeded",
                    },
                    indent=2,
                    sort_keys=True,
                )
            )
            return 0
        diagnostics.phase(
            "list-executions",
            "checking for another active exact migration execution",
        )
        phase = "list-executions"
        executions_before = _execution_list(
            gcloud,
            project=intent.project_id,
            region=images.region,
            job=job,
            diagnostics=diagnostics,
        )
        active = active_execution_names(executions_before)
        if active:
            raise MigrationOperatorError(
                f"migration execution is already active: {', '.join(active)}"
            )
        print("FINANCE DATABASE MIGRATION", file=sys.stderr)
        print(f"Project: {intent.project_id} ({intent.project_number})", file=sys.stderr)
        print(f"Region: {images.region}", file=sys.stderr)
        print(f"Job: {job}", file=sys.stderr)
        print(f"Backend image: {images.backend_image}", file=sys.stderr)
        print(f"Database privilege evidence: {privilege_result_digest}", file=sys.stderr)
        print("The empty Finance database will be migrated to schema version 6.", file=sys.stderr)
        try:
            approved = input("Execute this exact migration job? [y/N] ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            approved = ""
        if approved not in {"y", "yes"}:
            raise MigrationOperatorError("migration execution was not approved")
        diagnostics.phase("execute-migration", "running the approved exact migration job")
        phase = "execute-migration"
        execution = gcloud.run(
            [
                "run",
                "jobs",
                "execute",
                job,
                f"--project={intent.project_id}",
                f"--region={images.region}",
                "--wait",
                "--format=json",
            ]
        )
        diagnostics.provider_result(
            "execute-migration",
            returncode=execution.returncode,
            stdout=execution.stdout,
            stderr=execution.stderr,
        )
        if execution.returncode != 0:
            diagnostics.phase(
                "read-failed-execution",
                "identifying the exact failed migration execution",
            )
            phase = "read-failed-execution"
            executions_after = _execution_list(
                gcloud,
                project=intent.project_id,
                region=images.region,
                job=job,
                diagnostics=diagnostics,
            )
            failed_execution = new_execution_name(executions_before, executions_after)
            failed_document = _execution_document(executions_after, failed_execution)
            diagnostics.phase(
                "read-failed-tasks",
                "reading bounded task exit metadata for the exact failed execution",
            )
            phase = "read-failed-tasks"
            tasks_result = gcloud.run(
                [
                    "run",
                    "jobs",
                    "executions",
                    "tasks",
                    "list",
                    f"--execution={failed_execution}",
                    f"--project={intent.project_id}",
                    f"--region={images.region}",
                    "--format=json",
                ]
            )
            diagnostics.provider_result(
                "read-failed-migration-tasks",
                returncode=tasks_result.returncode,
                stdout=tasks_result.stdout,
                stderr=tasks_result.stderr,
            )
            if tasks_result.returncode != 0:
                raise MigrationOperatorError("failed migration task readback failed")
            task_documents = _provider_json_array(
                tasks_result.stdout,
                "failed migration task readback",
            )
            diagnostics.response_shape("read-failed-migration-tasks", task_documents)
            detail = failure_detail(
                failed_document,
                task_documents,
            )
            attempt = MigrationAttemptRecord(
                deployment_id=intent.deployment_id,
                application_source_revision=intent.application_source_revision,
                project_id=intent.project_id,
                region=images.region,
                backend_image=images.backend_image,
                execution_name=failed_execution,
                failure_reason=detail.reason,
                failure_message=detail.message,
                task_exit_codes=detail.task_exit_codes,
                observed_at=datetime.now(UTC),
            )
            store.write_migration_attempt(directory, attempt)
            exit_summary = (
                ",".join(str(code) for code in detail.task_exit_codes)
                if detail.task_exit_codes
                else "unavailable"
            )
            raise MigrationOperatorError(
                f"migration execution {failed_execution} failed: reason={detail.reason}; "
                f"task_exit_codes={exit_summary}"
            )
        execution_document = _provider_json(execution.stdout, "migration execution readback")
        diagnostics.response_shape("execute-migration", execution_document)
        observed_execution = execution_name(execution_document)
        diagnostics.phase("write-readback", "recording immutable successful migration evidence")
        phase = "write-readback"
        readback = build_migration_readback(
            project_id=intent.project_id,
            project_number=intent.project_number,
            region=images.region,
            deployment_stage=intent.deployment_stage,
            source_revision=intent.application_source_revision,
            backend_image=images.backend_image,
            privilege_result_digest=privilege_result_digest,
            job=job,
            execution=observed_execution,
            observed_at=datetime.now(UTC),
        )
        _private_write(readback_path, readback.model_dump(mode="json", exclude_none=True))
    except (
        MigrationOperatorError,
        OperatorDiagnosticsError,
        OperatorRecordError,
        ProjectOperationError,
        ValueError,
    ) as error:
        diagnostics.failure(phase, error)
        print(f"Finance migration refused during {phase}: {error}", file=sys.stderr)
        return 2
    print(
        json.dumps(
            {
                "deployment_id": intent.deployment_id,
                "execution_name": observed_execution,
                "operation": "database-migration",
                "schema_version": 6,
                "status": "succeeded",
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
