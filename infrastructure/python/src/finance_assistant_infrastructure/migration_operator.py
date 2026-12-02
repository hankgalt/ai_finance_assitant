"""Execute and bind the exact Finance schema migration Cloud Run job."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from finance_assistant_infrastructure.gcp_project import (
    GcloudCommandRunner,
    ProjectOperationError,
)
from finance_assistant_infrastructure.operator_records import (
    DEFAULT_OPERATOR_RECORDS_ROOT,
    IMAGE_PUBLICATION_RELATIVE_PATH,
    MIGRATION_READBACK_RELATIVE_PATH,
    ImagePublicationRecord,
    OperatorRecordError,
    OperatorRecordStore,
    read_private_json,
)


class MigrationOperatorError(RuntimeError):
    """Raised when the exact migration cannot be proven without exposing provider output."""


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
    return name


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


def main(arguments: Sequence[str] | None = None) -> int:
    """Read, execute, and retain one exact migration with explicit approval."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deployment-id", required=True)
    parser.add_argument("--records-root", type=Path, default=DEFAULT_OPERATOR_RECORDS_ROOT)
    selected = parser.parse_args(arguments)
    try:
        store = OperatorRecordStore(selected.records_root)
        directory = store.find_deployment(selected.deployment_id)
        intent = store.load_intent(directory)
        foundation = _foundation_value(directory)
        job = _migration_job(foundation)
        images = ImagePublicationRecord.model_validate(
            read_private_json(directory / IMAGE_PUBLICATION_RELATIVE_PATH, "image publication")
        )
        gcloud = GcloudCommandRunner()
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
        if description.returncode != 0:
            raise MigrationOperatorError("migration job readback failed")
        validate_job_readback(
            _provider_json(description.stdout, "migration job readback"),
            expected_job=job,
            expected_image=images.backend_image,
        )
        print("FINANCE DATABASE MIGRATION", file=sys.stderr)
        print(f"Project: {intent.project_id} ({intent.project_number})", file=sys.stderr)
        print(f"Region: {images.region}", file=sys.stderr)
        print(f"Job: {job}", file=sys.stderr)
        print(f"Backend image: {images.backend_image}", file=sys.stderr)
        print("The empty Finance database will be migrated to schema version 6.", file=sys.stderr)
        try:
            approved = input("Execute this exact migration job? [y/N] ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            approved = ""
        if approved not in {"y", "yes"}:
            raise MigrationOperatorError("migration execution was not approved")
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
        if execution.returncode != 0:
            raise MigrationOperatorError("migration execution failed")
        observed_execution = execution_name(
            _provider_json(execution.stdout, "migration execution readback")
        )
        readback = {
            "contract_version": 1,
            "document_kind": "finance-migration-readback",
            "project_id": intent.project_id,
            "project_number": intent.project_number,
            "region": images.region,
            "deployment_stage": intent.deployment_stage,
            "application_source_revision": intent.application_source_revision,
            "backend_image": images.backend_image,
            "job_name": job,
            "execution_name": observed_execution,
            "schema_version": 6,
            "status": "succeeded",
            "observed_at": datetime.now(UTC).isoformat(),
        }
        _private_write(directory / MIGRATION_READBACK_RELATIVE_PATH, readback)
    except (
        MigrationOperatorError,
        OperatorRecordError,
        ProjectOperationError,
        ValueError,
    ) as error:
        print(f"Finance migration refused: {error}", file=sys.stderr)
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
