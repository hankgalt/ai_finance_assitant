"""Install and verify base PostgreSQL grants through a temporary Cloud SQL Data API path."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from finance_assistant_infrastructure.gcp_project import (
    GcloudCommandRunner,
    ProjectOperationError,
)
from finance_assistant_infrastructure.integration_input import document_digest
from finance_assistant_infrastructure.operator_records import (
    DATABASE_PRIVILEGE_OPERATION_RELATIVE_PATH,
    DATABASE_PRIVILEGE_POLICY_RELATIVE_PATH,
    DATABASE_PRIVILEGE_RESULT_RELATIVE_PATH,
    DATABASE_PRIVILEGE_VERIFICATION_RELATIVE_PATH,
    DEFAULT_OPERATOR_RECORDS_ROOT,
    DatabasePrivilegeOperationRecord,
    DatabasePrivilegeResultRecord,
    OperatorRecordError,
    OperatorRecordStore,
    file_digest,
    read_private_json,
)

VERIFICATION_MARKER = "finance_database_role_policy_verified"
TEMPORARY_OWNER_READBACK_ATTEMPTS = 10
TEMPORARY_OWNER_READBACK_DELAY_SECONDS = 1.0


class DatabasePrivilegeOperatorError(RuntimeError):
    """Raised when grants or temporary-capability cleanup cannot be proven."""


@dataclass(frozen=True, slots=True)
class DatabaseContext:
    """Exact application-owned database and least-privilege role interface."""

    instance_name: str
    database_name: str
    schema_name: str
    migration_role: str
    runtime_role: str
    retention_role: str


def database_context(foundation: Mapping[str, Any]) -> DatabaseContext:
    """Derive the closed M12 database interface from applied foundation output."""

    managed_state = foundation.get("managed_state")
    accounts = foundation.get("service_account_emails")
    if not isinstance(managed_state, Mapping) or not isinstance(accounts, Mapping):
        raise DatabasePrivilegeOperatorError("foundation output has no managed-state interface")
    values = {
        "instance": managed_state.get("instance_name"),
        "database": managed_state.get("database_name"),
        "migration": accounts.get("migration"),
        "runtime": accounts.get("runtime"),
        "retention": accounts.get("retention"),
    }
    if (
        values["instance"] != "aifa-staging-postgres"
        or values["database"] != "aifa"
        or not all(isinstance(values[key], str) and values[key] for key in values)
    ):
        raise DatabasePrivilegeOperatorError(
            "foundation output has invalid managed-state interface"
        )
    return DatabaseContext(
        instance_name=cast(str, values["instance"]),
        database_name=cast(str, values["database"]),
        schema_name="public",
        migration_role=cast(str, values["migration"]),
        runtime_role=cast(str, values["runtime"]),
        retention_role=cast(str, values["retention"]),
    )


def data_api_enabled(instance: Mapping[str, Any]) -> bool:
    """Return whether exact provider readback exposes the temporary Data API path."""

    settings = instance.get("settings")
    if not isinstance(settings, Mapping):
        raise DatabasePrivilegeOperatorError("Cloud SQL instance readback is invalid")
    value = settings.get("dataApiAccess")
    if value not in {None, "ALLOW_DATA_API", "DISALLOW_DATA_API"}:
        raise DatabasePrivilegeOperatorError("Cloud SQL Data API readback is invalid")
    return value == "ALLOW_DATA_API"


def _user_matches(user: Mapping[str, Any], account: str) -> bool:
    return user.get("name") == account and str(user.get("type", "")).upper() == "CLOUD_IAM_USER"


def temporary_owner_present(users: Sequence[Any], account: str) -> bool:
    """Require the exact temporary IAM database user to hold only cloudsqlsuperuser."""

    for item in users:
        if not isinstance(item, Mapping) or not _user_matches(item, account):
            continue
        roles = item.get("databaseRoles", item.get("database_roles", []))
        return isinstance(roles, list) and roles == ["cloudsqlsuperuser"]
    return False


def wait_for_temporary_owner(
    read_users: Callable[[], Sequence[Any]],
    account: str,
    *,
    attempts: int = TEMPORARY_OWNER_READBACK_ATTEMPTS,
    delay_seconds: float = TEMPORARY_OWNER_READBACK_DELAY_SECONDS,
    sleep: Callable[[float], None] = time.sleep,
) -> bool:
    """Poll bounded provider readback until the exact temporary role is visible."""

    if attempts < 1 or delay_seconds < 0:
        raise ValueError("temporary owner readback bounds are invalid")
    for attempt in range(attempts):
        if temporary_owner_present(read_users(), account):
            return True
        if attempt + 1 < attempts:
            sleep(delay_seconds)
    return False


def _temporary_user_exists(users: Sequence[Any], account: str) -> bool:
    return any(isinstance(item, Mapping) and _user_matches(item, account) for item in users)


def validate_role_policy_readback(document: Mapping[str, Any]) -> None:
    """Require the exact marker returned only after all SQL assertions pass."""

    results = document.get("results")
    if not isinstance(results, list):
        raise DatabasePrivilegeOperatorError(
            "database role-policy verification readback is invalid"
        )
    markers: list[str] = []
    for result in results:
        if not isinstance(result, Mapping):
            continue
        rows = result.get("rows")
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, Mapping) or not isinstance(row.get("values"), list):
                continue
            for value in row["values"]:
                if isinstance(value, Mapping) and isinstance(value.get("value"), str):
                    markers.append(value["value"])
    if markers != [VERIFICATION_MARKER]:
        raise DatabasePrivilegeOperatorError(
            "database role-policy verification readback is invalid"
        )


def _foundation_value(directory: Path) -> Mapping[str, Any]:
    document = read_private_json(
        directory / "terraform/foundation/output.json",
        "foundation Terraform output",
    )
    entry = document.get("foundation")
    if not isinstance(entry, Mapping) or entry.get("sensitive") is not False:
        raise DatabasePrivilegeOperatorError("foundation Terraform output is invalid")
    value = entry.get("value")
    if not isinstance(value, Mapping):
        raise DatabasePrivilegeOperatorError("foundation Terraform output is invalid")
    return cast(Mapping[str, Any], value)


def _provider_json(stdout: str, description: str) -> Any:
    try:
        return json.loads(stdout)
    except json.JSONDecodeError as error:
        raise DatabasePrivilegeOperatorError(f"{description} is invalid") from error


def _run_json(gcloud: GcloudCommandRunner, arguments: Sequence[str], description: str) -> Any:
    result = gcloud.run(arguments)
    if result.returncode != 0:
        raise DatabasePrivilegeOperatorError(f"{description} failed")
    return _provider_json(result.stdout, f"{description} readback")


def _instance(gcloud: GcloudCommandRunner, *, project: str, instance: str) -> Mapping[str, Any]:
    document = _run_json(
        gcloud,
        ["sql", "instances", "describe", instance, f"--project={project}", "--format=json"],
        "Cloud SQL instance readback",
    )
    if not isinstance(document, Mapping) or document.get("name") != instance:
        raise DatabasePrivilegeOperatorError("Cloud SQL instance readback is invalid")
    return cast(Mapping[str, Any], document)


def _users(gcloud: GcloudCommandRunner, *, project: str, instance: str) -> list[Any]:
    document = _run_json(
        gcloud,
        ["sql", "users", "list", f"--project={project}", f"--instance={instance}", "--format=json"],
        "Cloud SQL user readback",
    )
    if not isinstance(document, list):
        raise DatabasePrivilegeOperatorError("Cloud SQL user readback is invalid")
    return document


def _active_account(gcloud: GcloudCommandRunner) -> str:
    result = gcloud.run(["auth", "list", "--filter=status:ACTIVE", "--format=value(account)"])
    accounts = [value.strip() for value in result.stdout.splitlines() if value.strip()]
    if result.returncode != 0 or len(accounts) != 1:
        raise DatabasePrivilegeOperatorError("active gcloud account readback failed")
    return accounts[0]


def _read_policy(path: Path, description: str) -> str:
    """Read one small owner-private application-rendered SQL document."""

    try:
        if not path.is_absolute() or path.is_symlink() or path.stat().st_mode & 0o077:
            raise DatabasePrivilegeOperatorError(f"{description} is not owner-private")
        if path.stat().st_size > 64 * 1024:
            raise DatabasePrivilegeOperatorError(f"{description} exceeds the size limit")
        content = path.read_text(encoding="utf-8")
    except OSError as error:
        raise DatabasePrivilegeOperatorError(f"{description} is unavailable") from error
    if not content.strip() or "\x00" in content:
        raise DatabasePrivilegeOperatorError(f"{description} is invalid")
    return content.rstrip() + "\n"


def _write_or_validate_text(path: Path, content: str, description: str) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.exists():
        try:
            if path.is_symlink() or path.stat().st_mode & 0o077:
                raise DatabasePrivilegeOperatorError(f"{description} is not owner-private")
            existing = path.read_text(encoding="utf-8")
        except OSError as error:
            raise DatabasePrivilegeOperatorError(f"{description} is unavailable") from error
        if existing != content:
            raise DatabasePrivilegeOperatorError(f"{description} disagrees with exact source")
        return
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            output.write(content)
    except OSError as error:
        raise DatabasePrivilegeOperatorError(f"{description} could not be created") from error


def _require_success(
    gcloud: GcloudCommandRunner,
    arguments: Sequence[str],
    description: str,
) -> None:
    if gcloud.run(arguments).returncode != 0:
        raise DatabasePrivilegeOperatorError(f"{description} failed")


def _cleanup(
    gcloud: GcloudCommandRunner,
    *,
    project: str,
    instance: str,
    operator_account: str,
) -> None:
    users = _users(gcloud, project=project, instance=instance)
    if _temporary_user_exists(users, operator_account):
        _require_success(
            gcloud,
            [
                "sql",
                "users",
                "delete",
                operator_account,
                f"--project={project}",
                f"--instance={instance}",
            ],
            "temporary database owner removal",
        )
    if data_api_enabled(_instance(gcloud, project=project, instance=instance)):
        _require_success(
            gcloud,
            [
                "sql",
                "instances",
                "patch",
                instance,
                f"--project={project}",
                "--data-api-access=DISALLOW_DATA_API",
            ],
            "Cloud SQL Data API disablement",
        )
    remaining = _users(gcloud, project=project, instance=instance)
    api_enabled = data_api_enabled(_instance(gcloud, project=project, instance=instance))
    if _temporary_user_exists(remaining, operator_account) or api_enabled:
        raise DatabasePrivilegeOperatorError(
            "temporary database elevation or Data API cleanup was not verified"
        )


def _validate_cleanup(
    gcloud: GcloudCommandRunner,
    *,
    project: str,
    instance: str,
    operator_account: str,
) -> None:
    """Read the completed posture without mutating unexpected later provider state."""

    users = _users(gcloud, project=project, instance=instance)
    api_enabled = data_api_enabled(_instance(gcloud, project=project, instance=instance))
    if _temporary_user_exists(users, operator_account) or api_enabled:
        raise DatabasePrivilegeOperatorError(
            "completed database privilege cleanup no longer matches provider state"
        )


def _execute_sql(
    gcloud: GcloudCommandRunner,
    *,
    project: str,
    context: DatabaseContext,
    path: Path,
    description: str,
) -> Mapping[str, Any]:
    document = _run_json(
        gcloud,
        [
            "sql",
            "instances",
            "execute-sql",
            context.instance_name,
            f"--project={project}",
            f"--database={context.database_name}",
            f"--sql=@{path}",
            "--partial-result-mode=FAIL_PARTIAL_RESULT",
            "--format=json",
        ],
        description,
    )
    if not isinstance(document, Mapping):
        raise DatabasePrivilegeOperatorError(f"{description} readback is invalid")
    return cast(Mapping[str, Any], document)


def main(arguments: Sequence[str] | None = None) -> int:
    """Run or resume one explicit privilege installation and cleanup transaction."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deployment-id", required=True)
    parser.add_argument("--policy-file", type=Path, required=True, help=argparse.SUPPRESS)
    parser.add_argument("--verification-file", type=Path, required=True, help=argparse.SUPPRESS)
    parser.add_argument("--records-root", type=Path, default=DEFAULT_OPERATOR_RECORDS_ROOT)
    selected = parser.parse_args(arguments)
    outcome = "succeeded"
    try:
        store = OperatorRecordStore(selected.records_root)
        directory = store.find_deployment(selected.deployment_id)
        intent = store.load_intent(directory)
        context = database_context(_foundation_value(directory))
        images = store.load_image_publication(directory)
        policy_path = directory / DATABASE_PRIVILEGE_POLICY_RELATIVE_PATH
        verification_path = directory / DATABASE_PRIVILEGE_VERIFICATION_RELATIVE_PATH
        policy = _read_policy(selected.policy_file, "database privilege policy input")
        verification = _read_policy(
            selected.verification_file,
            "database privilege verification input",
        )
        gcloud = GcloudCommandRunner()
        active_account = _active_account(gcloud)
        if active_account != intent.authenticated_gcloud_account:
            raise DatabasePrivilegeOperatorError(
                "active gcloud account does not match the deployment intent"
            )

        operation_exists = (directory / DATABASE_PRIVILEGE_OPERATION_RELATIVE_PATH).exists()
        result_exists = (directory / DATABASE_PRIVILEGE_RESULT_RELATIVE_PATH).exists()
        if result_exists:
            result = store.load_database_privilege_result(directory)
            _validate_cleanup(
                gcloud,
                project=intent.project_id,
                instance=context.instance_name,
                operator_account=active_account,
            )
            outcome = "unchanged"
        else:
            if operation_exists:
                operation = store.load_database_privilege_operation(directory)
                _cleanup(
                    gcloud,
                    project=intent.project_id,
                    instance=context.instance_name,
                    operator_account=active_account,
                )
            else:
                if data_api_enabled(
                    _instance(gcloud, project=intent.project_id, instance=context.instance_name)
                ):
                    raise DatabasePrivilegeOperatorError(
                        "Cloud SQL Data API must be disabled before a new operation"
                    )
                if _temporary_user_exists(
                    _users(gcloud, project=intent.project_id, instance=context.instance_name),
                    active_account,
                ):
                    raise DatabasePrivilegeOperatorError(
                        "operator database identity already exists outside this transaction"
                    )

            print("FINANCE DATABASE PRIVILEGE INITIALIZATION", file=sys.stderr)
            print(f"Project: {intent.project_id} ({intent.project_number})", file=sys.stderr)
            print(f"Region: {images.region}", file=sys.stderr)
            print(f"Cloud SQL instance: {context.instance_name}", file=sys.stderr)
            print(
                f"Database/schema: {context.database_name}/{context.schema_name}",
                file=sys.stderr,
            )
            print(f"Authenticated operator: {active_account}", file=sys.stderr)
            print("Temporary access: Cloud SQL Data API + cloudsqlsuperuser", file=sys.stderr)
            print(
                "Cleanup requirement: remove the operator database user and disable the Data API.",
                file=sys.stderr,
            )
            try:
                approved = (
                    input("Install and verify these base grants with temporary elevation? [y/N] ")
                    .strip()
                    .lower()
                )
            except (EOFError, KeyboardInterrupt):
                approved = ""
            if approved not in {"y", "yes"}:
                raise DatabasePrivilegeOperatorError(
                    "database privilege operation was not approved"
                )
            print("Exact reviewed PostgreSQL policy:", file=sys.stderr)
            for line in policy.splitlines():
                print(f"  {line}", file=sys.stderr)
            try:
                sql_approved = input("Execute exactly this role policy? [y/N] ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                sql_approved = ""
            if sql_approved not in {"y", "yes"}:
                raise DatabasePrivilegeOperatorError("database role policy was not approved")

            _write_or_validate_text(policy_path, policy, "database privilege policy")
            _write_or_validate_text(
                verification_path,
                verification,
                "database privilege verification",
            )
            if operation_exists:
                operation = store.load_database_privilege_operation(directory)
            else:
                operation = DatabasePrivilegeOperationRecord(
                    deployment_id=intent.deployment_id,
                    intent_digest=document_digest(intent),
                    application_source_revision=intent.application_source_revision,
                    project_id=intent.project_id,
                    project_number=intent.project_number,
                    region=images.region,
                    operator_account=active_account,
                    migration_role=context.migration_role,
                    runtime_role=context.runtime_role,
                    retention_role=context.retention_role,
                    policy_digest=file_digest(policy_path, "database privilege policy"),
                    verification_digest=file_digest(
                        verification_path,
                        "database privilege verification",
                    ),
                    approved_at=datetime.now(UTC),
                )
                store.write_database_privilege_operation(directory, operation)

            try:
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
                )
                if not data_api_enabled(
                    _instance(gcloud, project=intent.project_id, instance=context.instance_name)
                ):
                    raise DatabasePrivilegeOperatorError(
                        "Cloud SQL Data API enablement was not verified"
                    )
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
                )
                if not wait_for_temporary_owner(
                    lambda: _users(
                        gcloud,
                        project=intent.project_id,
                        instance=context.instance_name,
                    ),
                    active_account,
                ):
                    raise DatabasePrivilegeOperatorError(
                        "temporary database owner creation was not verified"
                    )
                _execute_sql(
                    gcloud,
                    project=intent.project_id,
                    context=context,
                    path=policy_path,
                    description="database role-policy execution",
                )
                verification_readback = _execute_sql(
                    gcloud,
                    project=intent.project_id,
                    context=context,
                    path=verification_path,
                    description="database role-policy verification",
                )
                validate_role_policy_readback(verification_readback)
            finally:
                try:
                    _cleanup(
                        gcloud,
                        project=intent.project_id,
                        instance=context.instance_name,
                        operator_account=active_account,
                    )
                except DatabasePrivilegeOperatorError as cleanup_error:
                    raise DatabasePrivilegeOperatorError(
                        "database privilege operation did not verify temporary cleanup"
                    ) from cleanup_error
            result = DatabasePrivilegeResultRecord(
                deployment_id=intent.deployment_id,
                operation_digest=document_digest(operation),
                policy_digest=operation.policy_digest,
                verification_digest=operation.verification_digest,
                completed_at=datetime.now(UTC),
            )
            store.write_database_privilege_result(directory, result)
    except (
        DatabasePrivilegeOperatorError,
        OperatorRecordError,
        ProjectOperationError,
        ValueError,
    ) as error:
        print(f"Finance database privilege operation refused: {error}", file=sys.stderr)
        return 2
    print(
        json.dumps(
            {
                "data_api_disabled": result.data_api_disabled,
                "deployment_id": intent.deployment_id,
                "grants_verified": result.grants_verified,
                "operation": "database-privilege-initialization",
                "outcome": outcome,
                "temporary_owner_removed": result.temporary_owner_removed,
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
