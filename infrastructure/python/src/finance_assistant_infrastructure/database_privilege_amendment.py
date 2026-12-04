"""Apply one append-only owner-bootstrap schema-version read amendment."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, TextIO

from finance_assistant_infrastructure.database_privileges_operator import (
    DatabasePrivilegeOperatorError,
    _active_account,
    _cleanup,
    _execute_sql,
    _foundation_value,
    _instance,
    _read_policy,
    _require_success,
    _temporary_user_exists,
    _users,
    _validate_cleanup,
    _write_or_validate_text,
    data_api_enabled,
    database_context,
    verify_temporary_owner,
)
from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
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
    DATABASE_PRIVILEGE_AMENDMENT_OPERATION_RELATIVE_PATH,
    DATABASE_PRIVILEGE_AMENDMENT_POLICY_RELATIVE_PATH,
    DATABASE_PRIVILEGE_AMENDMENT_RESULT_RELATIVE_PATH,
    DATABASE_PRIVILEGE_AMENDMENT_VERIFICATION_RELATIVE_PATH,
    DEFAULT_OPERATOR_RECORDS_ROOT,
    MIGRATION_READBACK_RELATIVE_PATH,
    REPO_ROOT,
    DatabasePrivilegeAmendmentOperationRecord,
    DatabasePrivilegeAmendmentResultRecord,
    OperatorRecordError,
    OperatorRecordStore,
    RepositoryState,
    file_digest,
    inspect_repository_state,
    read_private_json,
)

OWNER_BOOTSTRAP_SCHEMA_READ_VERIFICATION_MARKER = "finance_owner_bootstrap_schema_read_verified"


@dataclass(frozen=True, slots=True)
class DatabasePrivilegeAmendmentExecutionResult:
    status: Literal["created", "unchanged"]
    record: DatabasePrivilegeAmendmentResultRecord


def validate_amendment_readback(document: Mapping[str, object]) -> None:
    """Require the exact marker returned only after every amendment assertion passes."""

    results = document.get("results")
    markers: list[str] = []
    if isinstance(results, list):
        for result in results:
            if not isinstance(result, Mapping):
                continue
            rows = result.get("rows")
            if not isinstance(rows, list):
                continue
            for row in rows:
                if not isinstance(row, Mapping):
                    continue
                values = row.get("values")
                if not isinstance(values, list):
                    continue
                for value in values:
                    if isinstance(value, Mapping) and isinstance(value.get("value"), str):
                        markers.append(value["value"])
    if markers != [OWNER_BOOTSTRAP_SCHEMA_READ_VERIFICATION_MARKER]:
        raise DatabasePrivilegeOperatorError(
            "database privilege amendment verification readback is invalid"
        )


def _confirm(prompt: str, diagnostics: OperatorDiagnostics) -> bool:
    try:
        return input(prompt).strip().lower() in {"y", "yes"}
    except (EOFError, KeyboardInterrupt):
        return False
    except Exception as error:
        raise diagnostics.unexpected("read-approval", error) from error


def execute_owner_bootstrap_schema_read_amendment(
    *,
    store: OperatorRecordStore,
    deployment_id: str,
    policy_input: Path,
    verification_input: Path,
    operator_state: RepositoryState,
    gcloud: GcloudCommandRunner,
    diagnostics: OperatorDiagnostics,
    confirm: Callable[[str], bool],
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    output: TextIO = sys.stderr,
) -> DatabasePrivilegeAmendmentExecutionResult:
    """Apply or replay one exact additive privilege correction with verified cleanup."""

    if not operator_state.clean or not operator_state.pushed:
        raise DatabasePrivilegeOperatorError(
            "database privilege amendment requires one clean pushed operator revision"
        )
    diagnostics.phase("load-transaction", "reading immutable base privilege evidence")
    directory = store.find_deployment(deployment_id)
    intent = store.load_intent(directory)
    base_result = store.load_database_privilege_result(directory)
    context = database_context(_foundation_value(directory))
    images = store.load_image_publication(directory)
    migration_path = directory / MIGRATION_READBACK_RELATIVE_PATH
    migration = read_private_json(migration_path, "Finance migration readback")
    migration_bindings = {
        "document kind": migration.get("document_kind") == "finance-migration-readback",
        "source revision": migration.get("application_source_revision")
        == intent.application_source_revision,
        "backend image": migration.get("backend_image") == images.backend_image,
        "database privilege result": migration.get("database_privilege_result_digest")
        == document_digest(base_result),
        "schema": migration.get("schema_version") == 6,
        "status": migration.get("status") == "succeeded",
    }
    migration_failures = sorted(name for name, valid in migration_bindings.items() if not valid)
    if migration_failures:
        raise DatabasePrivilegeOperatorError(
            "database privilege amendment migration readback disagrees: "
            + ", ".join(migration_failures)
        )
    policy = _read_policy(policy_input, "database privilege amendment policy input")
    verification = _read_policy(
        verification_input,
        "database privilege amendment verification input",
    )
    policy_path = directory / DATABASE_PRIVILEGE_AMENDMENT_POLICY_RELATIVE_PATH
    verification_path = directory / DATABASE_PRIVILEGE_AMENDMENT_VERIFICATION_RELATIVE_PATH
    operation_path = directory / DATABASE_PRIVILEGE_AMENDMENT_OPERATION_RELATIVE_PATH
    result_path = directory / DATABASE_PRIVILEGE_AMENDMENT_RESULT_RELATIVE_PATH

    diagnostics.phase("verify-operator", "checking the transaction-bound gcloud identity")
    active_account = _active_account(gcloud, diagnostics)
    if active_account != intent.authenticated_gcloud_account:
        raise DatabasePrivilegeOperatorError(
            "active gcloud account does not match the deployment intent"
        )
    if result_path.exists():
        result = store.load_database_privilege_amendment_result(directory)
        _validate_cleanup(
            gcloud,
            project=intent.project_id,
            instance=context.instance_name,
            operator_account=active_account,
            diagnostics=diagnostics,
        )
        return DatabasePrivilegeAmendmentExecutionResult("unchanged", result)
    if migration.get("owner_bootstrap_schema_version_read_granted") is True:
        raise DatabasePrivilegeOperatorError(
            "database privilege amendment is unnecessary for this migration"
        )

    operation_exists = operation_path.exists()
    if operation_exists:
        operation = store.load_database_privilege_amendment_operation(directory)
        if operation.operator_source_revision != operator_state.revision:
            raise DatabasePrivilegeOperatorError(
                "partial amendment requires its exact operator source revision"
            )
        diagnostics.phase("resume-cleanup", "reconciling prior temporary capability")
        _cleanup(
            gcloud,
            project=intent.project_id,
            instance=context.instance_name,
            operator_account=active_account,
            diagnostics=diagnostics,
        )
    else:
        diagnostics.phase("initial-posture", "checking for an unowned temporary capability")
        if data_api_enabled(
            _instance(
                gcloud,
                project=intent.project_id,
                instance=context.instance_name,
                diagnostics=diagnostics,
            )
        ):
            raise DatabasePrivilegeOperatorError(
                "Cloud SQL Data API must be disabled before a new amendment"
            )
        if _temporary_user_exists(
            _users(
                gcloud,
                project=intent.project_id,
                instance=context.instance_name,
                diagnostics=diagnostics,
            ),
            active_account,
        ):
            raise DatabasePrivilegeOperatorError(
                "operator database identity already exists outside this amendment"
            )

    print("FINANCE OWNER-BOOTSTRAP DATABASE PRIVILEGE AMENDMENT", file=output)
    print(f"Target deployment: {intent.deployment_id}", file=output)
    print(f"Application source: {intent.application_source_revision}", file=output)
    print(f"Operator source: {operator_state.revision}", file=output)
    print(f"Project: {intent.project_id} ({intent.project_number})", file=output)
    print(f"Cloud SQL instance: {context.instance_name}", file=output)
    print(f"Database/schema: {context.database_name}/{context.schema_name}", file=output)
    print(f"Bootstrap role: {context.bootstrap_role}", file=output)
    print("Change: read-only SELECT on public.schema_migrations.", file=output)
    print("No existing r24 privilege evidence will be changed.", file=output)
    print("Temporary access: Cloud SQL Data API + cloudsqlsuperuser.", file=output)
    if not confirm("Prepare this append-only privilege amendment? [y/N] "):
        raise DatabasePrivilegeOperatorError("database privilege amendment was not approved")
    print("Exact reviewed PostgreSQL amendment:", file=output)
    for line in policy.splitlines():
        print(f"  {line}", file=output)
    if not confirm("Execute exactly this amendment and verification? [y/N] "):
        raise DatabasePrivilegeOperatorError("database privilege amendment SQL was not approved")

    _write_or_validate_text(
        policy_path,
        policy,
        "database privilege amendment policy",
    )
    _write_or_validate_text(
        verification_path,
        verification,
        "database privilege amendment verification",
    )
    if operation_exists:
        operation = store.load_database_privilege_amendment_operation(directory)
    else:
        operation = DatabasePrivilegeAmendmentOperationRecord(
            deployment_id=intent.deployment_id,
            intent_digest=document_digest(intent),
            application_source_revision=intent.application_source_revision,
            operator_source_revision=operator_state.revision,
            base_result_digest=document_digest(base_result),
            migration_readback_digest=file_digest(
                migration_path,
                "Finance migration readback",
            ),
            project_id=intent.project_id,
            project_number=intent.project_number,
            region=images.region,
            operator_account=active_account,
            bootstrap_role=context.bootstrap_role,
            policy_digest=file_digest(policy_path, "database privilege amendment policy"),
            verification_digest=file_digest(
                verification_path,
                "database privilege amendment verification",
            ),
            approved_at=clock(),
        )
        store.write_database_privilege_amendment_operation(directory, operation)

    try:
        diagnostics.phase("enable-data-api", "enabling the approved temporary SQL path")
        _require_success(
            gcloud,
            [
                "sql",
                "instances",
                "patch",
                context.instance_name,
                f"--project={intent.project_id}",
                "--data-api-access=ALLOW_DATA_API",
            ],
            "Cloud SQL Data API enablement",
            diagnostics=diagnostics,
        )
        if not data_api_enabled(
            _instance(
                gcloud,
                project=intent.project_id,
                instance=context.instance_name,
                diagnostics=diagnostics,
            )
        ):
            raise DatabasePrivilegeOperatorError("Cloud SQL Data API enablement was not verified")
        diagnostics.phase("create-temporary-owner", "creating the temporary IAM database user")
        _require_success(
            gcloud,
            [
                "sql",
                "users",
                "create",
                active_account,
                f"--project={intent.project_id}",
                f"--instance={context.instance_name}",
                "--type=CLOUD_IAM_USER",
                "--database-roles=cloudsqlsuperuser",
            ],
            "temporary database owner creation",
            diagnostics=diagnostics,
        )
        if not verify_temporary_owner(
            gcloud,
            project=intent.project_id,
            context=context,
            account=active_account,
            diagnostics=diagnostics,
        ):
            raise DatabasePrivilegeOperatorError(
                "temporary database owner capability was not verified"
            )
        diagnostics.phase("apply-amendment", "executing the approved additive grant")
        _execute_sql(
            gcloud,
            project=intent.project_id,
            context=context,
            path=policy_path,
            description="database privilege amendment execution",
            diagnostics=diagnostics,
        )
        diagnostics.phase("verify-amendment", "checking positive and negative grant assertions")
        readback = _execute_sql(
            gcloud,
            project=intent.project_id,
            context=context,
            path=verification_path,
            description="database privilege amendment verification",
            diagnostics=diagnostics,
        )
        validate_amendment_readback(readback)
    finally:
        try:
            diagnostics.phase("cleanup", "removing temporary elevation and Data API access")
            _cleanup(
                gcloud,
                project=intent.project_id,
                instance=context.instance_name,
                operator_account=active_account,
                diagnostics=diagnostics,
            )
        except DatabasePrivilegeOperatorError as cleanup_error:
            raise DatabasePrivilegeOperatorError(
                "database privilege amendment did not verify temporary cleanup"
            ) from cleanup_error

    result = DatabasePrivilegeAmendmentResultRecord(
        deployment_id=intent.deployment_id,
        operation_digest=document_digest(operation),
        base_result_digest=operation.base_result_digest,
        policy_digest=operation.policy_digest,
        verification_digest=operation.verification_digest,
        completed_at=clock(),
    )
    store.write_database_privilege_amendment_result(directory, result)
    return DatabasePrivilegeAmendmentExecutionResult("created", result)


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deployment-id", required=True)
    parser.add_argument("--policy-file", required=True, type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--verification-file", required=True, type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--records-root", type=Path, default=DEFAULT_OPERATOR_RECORDS_ROOT)
    parser.add_argument("--debug", action="store_true")
    selected = parser.parse_args(arguments)
    diagnostics = OperatorDiagnostics(
        "database-privilege-amendment",
        debug=debug_enabled(selected.debug, os.environ),
    )
    try:
        result = execute_owner_bootstrap_schema_read_amendment(
            store=OperatorRecordStore(selected.records_root),
            deployment_id=selected.deployment_id,
            policy_input=selected.policy_file,
            verification_input=selected.verification_file,
            operator_state=inspect_repository_state(repository_root=REPO_ROOT),
            gcloud=GcloudCommandRunner(diagnostics=diagnostics),
            diagnostics=diagnostics,
            confirm=lambda prompt: _confirm(prompt, diagnostics),
        )
    except UnexpectedInfrastructureError as error:
        print(f"Finance database privilege amendment failed: {error}", file=sys.stderr)
        return 3
    except (
        DatabasePrivilegeOperatorError,
        OperatorDiagnosticsError,
        OperatorRecordError,
        ProjectOperationError,
        ValueError,
    ) as error:
        diagnostics.failure("amendment", error)
        print(f"Finance database privilege amendment refused: {error}", file=sys.stderr)
        return 2
    print(
        json.dumps(
            {
                "amendment_id": result.record.amendment_id,
                "data_api_disabled": result.record.data_api_disabled,
                "deployment_id": result.record.deployment_id,
                "grants_verified": result.record.grants_verified,
                "outcome": result.status,
                "temporary_owner_removed": result.record.temporary_owner_removed,
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
