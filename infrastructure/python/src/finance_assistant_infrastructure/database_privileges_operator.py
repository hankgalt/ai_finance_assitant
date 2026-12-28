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
from finance_assistant_infrastructure.operator_diagnostics import (
    OperatorDiagnostics,
    OperatorDiagnosticsError,
    debug_enabled,
    read_approval,
    record_entrypoint_failure,
)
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
    OwnerBootstrapCleanupRecoveryRecord,
    OwnerBootstrapOperationRecord,
    file_digest,
    read_private_json,
)

VERIFICATION_MARKER = "finance_database_role_policy_verified"
CLOUD_IAM_SERVICE_ACCOUNT_SUFFIX = ".gserviceaccount.com"
POSTGRES_IDENTIFIER_MAX_BYTES = 63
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
    bootstrap_role: str
    runtime_role: str
    retention_role: str


def _sql_literal(value: str) -> str:
    if not value or "\x00" in value:
        raise DatabasePrivilegeOperatorError("database role name is invalid")
    return "'" + value.replace("'", "''") + "'"


def temporary_owner_verification_sql(required_roles: Sequence[str]) -> str:
    """Render exact membership checks for one temporary Data API identity."""

    if not required_roles or len(set(required_roles)) != len(required_roles):
        raise DatabasePrivilegeOperatorError("temporary database roles are invalid")
    membership_checks = ", ".join(
        f"pg_has_role(current_user, {_sql_literal(role)}, 'MEMBER')" for role in required_roles
    )
    return f"SELECT current_user, {membership_checks};"


TEMPORARY_OWNER_VERIFICATION_SQL = temporary_owner_verification_sql(("cloudsqlsuperuser",))


def _database_service_account_role(email: str) -> str:
    """Return the PostgreSQL role created for one Cloud SQL IAM service account."""

    if not email.endswith(CLOUD_IAM_SERVICE_ACCOUNT_SUFFIX):
        raise DatabasePrivilegeOperatorError(
            "foundation output has invalid database service-account identity"
        )
    role = email.removesuffix(CLOUD_IAM_SERVICE_ACCOUNT_SUFFIX)
    if not role or len(role.encode("utf-8")) > POSTGRES_IDENTIFIER_MAX_BYTES:
        raise DatabasePrivilegeOperatorError(
            "foundation output has invalid database service-account role"
        )
    return role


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
        or not all(isinstance(value, str) and value for value in values.values())
    ):
        raise DatabasePrivilegeOperatorError(
            "foundation output has invalid managed-state interface"
        )
    return DatabaseContext(
        instance_name=cast(str, values["instance"]),
        database_name=cast(str, values["database"]),
        schema_name="public",
        migration_role=_database_service_account_role(cast(str, values["migration"])),
        # Browser bootstrap is performed by the runtime after a standalone operator arms the
        # singleton state. It needs no durable bootstrap service account or database user.
        bootstrap_role=_database_service_account_role(cast(str, values["runtime"])),
        runtime_role=_database_service_account_role(cast(str, values["runtime"])),
        retention_role=_database_service_account_role(cast(str, values["retention"])),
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


def temporary_owner_verified(
    document: Mapping[str, Any],
    account: str,
    *,
    required_roles: Sequence[str] = ("cloudsqlsuperuser",),
) -> bool:
    """Require Data API proof that the exact IAM user can use cloudsqlsuperuser."""

    results = document.get("results")
    if not isinstance(results, list) or len(results) != 1:
        return False
    result = results[0]
    if not isinstance(result, Mapping) or result.get("partialResult") is True:
        return False
    rows = result.get("rows")
    if not isinstance(rows, list) or len(rows) != 1:
        return False
    row = rows[0]
    if not isinstance(row, Mapping):
        return False
    values = row.get("values")
    if not isinstance(values, list) or len(values) != 1 + len(required_roles):
        return False
    identity, *memberships = values
    return (
        isinstance(identity, Mapping)
        and identity.get("value") == account
        and all(
            isinstance(membership, Mapping)
            and str(membership.get("value", "")).lower() in {"t", "true"}
            for membership in memberships
        )
    )


def wait_for_temporary_owner(
    read_owner: Callable[[], Mapping[str, Any]],
    account: str,
    *,
    attempts: int = TEMPORARY_OWNER_READBACK_ATTEMPTS,
    delay_seconds: float = TEMPORARY_OWNER_READBACK_DELAY_SECONDS,
    sleep: Callable[[float], None] = time.sleep,
    diagnostics: OperatorDiagnostics | None = None,
    required_roles: Sequence[str] = ("cloudsqlsuperuser",),
) -> bool:
    """Poll bounded Data API readback until the exact temporary role is usable."""

    if attempts < 1 or delay_seconds < 0:
        raise ValueError("temporary owner readback bounds are invalid")
    for attempt in range(attempts):
        try:
            verified = temporary_owner_verified(
                read_owner(),
                account,
                required_roles=required_roles,
            )
            result = "verified" if verified else "unverified-response"
        except DatabasePrivilegeOperatorError:
            verified = False
            result = "provider-refused"
        if diagnostics is not None:
            diagnostics.attempt("verify-temporary-owner", attempt + 1, attempts, result)
        if verified:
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


def _run_json(
    gcloud: GcloudCommandRunner,
    arguments: Sequence[str],
    description: str,
    *,
    diagnostics: OperatorDiagnostics | None = None,
) -> Any:
    result = gcloud.run(arguments)
    if diagnostics is not None:
        diagnostics.provider_result(
            description,
            returncode=result.returncode,
            stdout=result.stdout,
            stderr=result.stderr,
        )
    if result.returncode != 0:
        raise DatabasePrivilegeOperatorError(
            f"{description} failed with provider exit {result.returncode}"
        )
    document = _provider_json(result.stdout, f"{description} readback")
    if diagnostics is not None:
        diagnostics.response_shape(description, document)
    return document


def _instance(
    gcloud: GcloudCommandRunner,
    *,
    project: str,
    instance: str,
    diagnostics: OperatorDiagnostics | None = None,
) -> Mapping[str, Any]:
    document = _run_json(
        gcloud,
        ["sql", "instances", "describe", instance, f"--project={project}", "--format=json"],
        "Cloud SQL instance readback",
        diagnostics=diagnostics,
    )
    if not isinstance(document, Mapping) or document.get("name") != instance:
        raise DatabasePrivilegeOperatorError("Cloud SQL instance readback is invalid")
    return cast(Mapping[str, Any], document)


def _users(
    gcloud: GcloudCommandRunner,
    *,
    project: str,
    instance: str,
    diagnostics: OperatorDiagnostics | None = None,
) -> list[Any]:
    document = _run_json(
        gcloud,
        ["sql", "users", "list", f"--project={project}", f"--instance={instance}", "--format=json"],
        "Cloud SQL user readback",
        diagnostics=diagnostics,
    )
    if not isinstance(document, list):
        raise DatabasePrivilegeOperatorError("Cloud SQL user readback is invalid")
    return document


def _active_account(
    gcloud: GcloudCommandRunner,
    diagnostics: OperatorDiagnostics | None = None,
) -> str:
    result = gcloud.run(["auth", "list", "--filter=status:ACTIVE", "--format=value(account)"])
    if diagnostics is not None:
        diagnostics.provider_result(
            "read-active-gcloud-account",
            returncode=result.returncode,
            stdout=result.stdout,
            stderr=result.stderr,
        )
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
    *,
    diagnostics: OperatorDiagnostics | None = None,
) -> None:
    result = gcloud.run(arguments)
    if diagnostics is not None:
        diagnostics.provider_result(
            description,
            returncode=result.returncode,
            stdout=result.stdout,
            stderr=result.stderr,
        )
    if result.returncode != 0:
        raise DatabasePrivilegeOperatorError(
            f"{description} failed with provider exit {result.returncode}"
        )


def _cleanup(
    gcloud: GcloudCommandRunner,
    *,
    project: str,
    instance: str,
    operator_account: str,
    diagnostics: OperatorDiagnostics | None = None,
) -> None:
    users = _users(gcloud, project=project, instance=instance, diagnostics=diagnostics)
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
            diagnostics=diagnostics,
        )
    if data_api_enabled(
        _instance(gcloud, project=project, instance=instance, diagnostics=diagnostics)
    ):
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
            diagnostics=diagnostics,
        )
    remaining = _users(gcloud, project=project, instance=instance, diagnostics=diagnostics)
    api_enabled = data_api_enabled(
        _instance(gcloud, project=project, instance=instance, diagnostics=diagnostics)
    )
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
    diagnostics: OperatorDiagnostics | None = None,
) -> None:
    """Read the completed posture without mutating unexpected later provider state."""

    users = _users(gcloud, project=project, instance=instance, diagnostics=diagnostics)
    api_enabled = data_api_enabled(
        _instance(gcloud, project=project, instance=instance, diagnostics=diagnostics)
    )
    if _temporary_user_exists(users, operator_account) or api_enabled:
        raise DatabasePrivilegeOperatorError(
            "completed database privilege cleanup no longer matches provider state"
        )


def validate_completed_privilege_cleanup(
    gcloud: GcloudCommandRunner,
    *,
    project: str,
    instance: str,
    operator_account: str,
    diagnostics: OperatorDiagnostics | None = None,
) -> None:
    """Freshly prove that one completed privilege operation left no temporary capability.

    The function performs only Cloud SQL instance and user readbacks. It requires the transaction's
    temporary IAM database user to be absent and Data API access to be disabled. It never repairs,
    deletes, patches, grants, executes SQL, or otherwise mutates provider or database state.
    """

    _validate_cleanup(
        gcloud,
        project=project,
        instance=instance,
        operator_account=operator_account,
        diagnostics=diagnostics,
    )


def validate_qualification_privilege_cleanup(
    gcloud: GcloudCommandRunner,
    *,
    project: str,
    instance: str,
    diagnostics: OperatorDiagnostics | None = None,
) -> None:
    """Freshly prove no temporary human IAM database capability remains.

    Candidate qualification is later than both deployment privilege initialization and standalone
    owner bootstrap, which may have used different operators. This read-only check therefore
    requires every ``CLOUD_IAM_USER`` entry to be absent while permitting durable application
    ``CLOUD_IAM_SERVICE_ACCOUNT`` users, and requires Data API access to be disabled. It performs
    no cleanup or other mutation; residue is a qualification failure.
    """

    users = _users(gcloud, project=project, instance=instance, diagnostics=diagnostics)
    temporary_users = [
        item
        for item in users
        if isinstance(item, Mapping) and str(item.get("type", "")).upper() == "CLOUD_IAM_USER"
    ]
    api_enabled = data_api_enabled(
        _instance(gcloud, project=project, instance=instance, diagnostics=diagnostics)
    )
    if temporary_users or api_enabled:
        raise DatabasePrivilegeOperatorError(
            "Candidate qualification found temporary database capability residue"
        )


def _execute_sql(
    gcloud: GcloudCommandRunner,
    *,
    project: str,
    context: DatabaseContext,
    path: Path,
    description: str,
    diagnostics: OperatorDiagnostics | None = None,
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
        diagnostics=diagnostics,
    )
    if not isinstance(document, Mapping):
        raise DatabasePrivilegeOperatorError(f"{description} readback is invalid")
    _validate_sql_status(document, description, diagnostics=diagnostics)
    return cast(Mapping[str, Any], document)


def _validate_sql_status(
    document: Mapping[str, Any],
    description: str,
    *,
    diagnostics: OperatorDiagnostics | None = None,
) -> None:
    """Reject database errors embedded in a successful gcloud process result."""

    status = document.get("status")
    if status is None:
        return
    if not isinstance(status, Mapping):
        raise DatabasePrivilegeOperatorError(f"{description} status readback is invalid")
    code = status.get("code")
    if isinstance(code, bool) or not isinstance(code, int):
        raise DatabasePrivilegeOperatorError(f"{description} status readback is invalid")
    if code != 0:
        if diagnostics is not None:
            diagnostics.provider_failure(
                description,
                returncode=code,
                stdout=json.dumps(status, ensure_ascii=False, sort_keys=True),
                stderr="",
            )
        raise DatabasePrivilegeOperatorError(
            f"{description} failed with database status code {code}"
        )


def _temporary_owner_readback(
    gcloud: GcloudCommandRunner,
    *,
    project: str,
    context: DatabaseContext,
    diagnostics: OperatorDiagnostics | None = None,
    required_roles: Sequence[str] = ("cloudsqlsuperuser",),
) -> Mapping[str, Any]:
    """Use IAM-authenticated Data API SQL to prove the temporary database capability."""

    document = _run_json(
        gcloud,
        [
            "sql",
            "instances",
            "execute-sql",
            context.instance_name,
            f"--project={project}",
            f"--database={context.database_name}",
            f"--sql={temporary_owner_verification_sql(required_roles)}",
            "--partial-result-mode=FAIL_PARTIAL_RESULT",
            "--format=json",
        ],
        "temporary database owner verification",
        diagnostics=diagnostics,
    )
    if not isinstance(document, Mapping):
        raise DatabasePrivilegeOperatorError(
            "temporary database owner verification readback is invalid"
        )
    _validate_sql_status(
        document,
        "temporary database owner verification",
        diagnostics=diagnostics,
    )
    return cast(Mapping[str, Any], document)


def verify_temporary_owner(
    gcloud: GcloudCommandRunner,
    *,
    project: str,
    context: DatabaseContext,
    account: str,
    attempts: int = TEMPORARY_OWNER_READBACK_ATTEMPTS,
    delay_seconds: float = TEMPORARY_OWNER_READBACK_DELAY_SECONDS,
    sleep: Callable[[float], None] = time.sleep,
    diagnostics: OperatorDiagnostics | None = None,
    required_roles: Sequence[str] = ("cloudsqlsuperuser",),
) -> bool:
    """Verify the transaction-bound operator through the IAM-authenticated Data API."""

    return wait_for_temporary_owner(
        lambda: _temporary_owner_readback(
            gcloud,
            project=project,
            context=context,
            diagnostics=diagnostics,
            required_roles=required_roles,
        ),
        account,
        attempts=attempts,
        delay_seconds=delay_seconds,
        sleep=sleep,
        diagnostics=diagnostics,
        required_roles=required_roles,
    )


def _ensure_temporary_owner_capability(
    gcloud: GcloudCommandRunner,
    *,
    project: str,
    context: DatabaseContext,
    account: str,
    required_roles: Sequence[str],
    diagnostics: OperatorDiagnostics | None = None,
) -> None:
    """Reuse valid temporary database access and create only a missing capability."""

    temporary_owner_verification_sql(required_roles)

    api_present = data_api_enabled(
        _instance(
            gcloud,
            project=project,
            instance=context.instance_name,
            diagnostics=diagnostics,
        )
    )
    if api_present:
        if diagnostics is not None:
            diagnostics.phase("enable-data-api", "reusing the enabled temporary SQL path")
    else:
        if diagnostics is not None:
            diagnostics.phase("enable-data-api", "enabling the temporary SQL path")
        _require_success(
            gcloud,
            [
                "sql",
                "instances",
                "patch",
                context.instance_name,
                f"--project={project}",
                "--data-api-access=ALLOW_DATA_API",
            ],
            "Cloud SQL Data API enablement",
            diagnostics=diagnostics,
        )
    if not data_api_enabled(
        _instance(
            gcloud,
            project=project,
            instance=context.instance_name,
            diagnostics=diagnostics,
        )
    ):
        raise DatabasePrivilegeOperatorError("Cloud SQL Data API enablement was not verified")

    user_present = _temporary_user_exists(
        _users(
            gcloud,
            project=project,
            instance=context.instance_name,
            diagnostics=diagnostics,
        ),
        account,
    )
    if user_present:
        if diagnostics is not None:
            diagnostics.phase(
                "create-temporary-owner",
                "reusing the operator IAM database identity",
            )
        if verify_temporary_owner(
            gcloud,
            project=project,
            context=context,
            account=account,
            attempts=1,
            delay_seconds=0,
            diagnostics=diagnostics,
            required_roles=required_roles,
        ):
            return
        if diagnostics is not None:
            diagnostics.phase(
                "replace-temporary-owner",
                "replacing an operator IAM database identity without the required roles",
            )
        _require_success(
            gcloud,
            [
                "sql",
                "users",
                "delete",
                account,
                f"--project={project}",
                f"--instance={context.instance_name}",
            ],
            "temporary database owner replacement",
            diagnostics=diagnostics,
        )
    if diagnostics is not None:
        diagnostics.phase(
            "create-temporary-owner",
            "creating the operator IAM database identity",
        )
    _require_success(
        gcloud,
        [
            "sql",
            "users",
            "create",
            account,
            f"--project={project}",
            f"--instance={context.instance_name}",
            "--type=CLOUD_IAM_USER",
            f"--database-roles={','.join(required_roles)}",
        ],
        "temporary database owner creation",
        diagnostics=diagnostics,
    )
    if diagnostics is not None:
        diagnostics.phase(
            "verify-temporary-owner",
            "testing the exact IAM identity and required database roles through the Data API",
        )
    if not verify_temporary_owner(
        gcloud,
        project=project,
        context=context,
        account=account,
        diagnostics=diagnostics,
        required_roles=required_roles,
    ):
        raise DatabasePrivilegeOperatorError("temporary database owner capability was not verified")


def main(arguments: Sequence[str] | None = None) -> int:
    """Run or resume one explicit privilege installation and cleanup transaction.

    Returns ``0`` on success and ``2`` after printing a bounded refusal for an expected
    failure. An exception that no boundary classified reaches the final safety net, which
    records it once and prints only its safe diagnostic ID, then returns ``3``.
    ``KeyboardInterrupt`` and ``SystemExit`` propagate unchanged.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deployment-id", required=True)
    parser.add_argument("--policy-file", type=Path, required=True, help=argparse.SUPPRESS)
    parser.add_argument("--verification-file", type=Path, required=True, help=argparse.SUPPRESS)
    parser.add_argument("--records-root", type=Path, default=DEFAULT_OPERATOR_RECORDS_ROOT)
    parser.add_argument(
        "--debug",
        action="store_true",
        help="emit bounded provider and phase diagnostics without payloads or identities",
    )
    selected = parser.parse_args(arguments)
    outcome = "succeeded"
    phase = "configuration"
    diagnostics = OperatorDiagnostics("database-privileges")
    try:
        diagnostics = OperatorDiagnostics(
            "database-privileges",
            debug=debug_enabled(selected.debug, os.environ),
        )
        diagnostics.phase("load-transaction", "reading immutable deployment inputs")
        phase = "load-transaction"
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
        diagnostics.phase("verify-operator", "checking the transaction-bound gcloud identity")
        phase = "verify-operator"
        active_account = _active_account(gcloud, diagnostics)
        if active_account != intent.authenticated_gcloud_account:
            raise DatabasePrivilegeOperatorError(
                "active gcloud account does not match the deployment intent"
            )

        operation_exists = (directory / DATABASE_PRIVILEGE_OPERATION_RELATIVE_PATH).exists()
        result_exists = (directory / DATABASE_PRIVILEGE_RESULT_RELATIVE_PATH).exists()
        if result_exists:
            diagnostics.phase(
                "verify-completed-cleanup",
                "checking the existing successful result",
            )
            phase = "verify-completed-cleanup"
            result = store.load_database_privilege_result(directory)
            _validate_cleanup(
                gcloud,
                project=intent.project_id,
                instance=context.instance_name,
                operator_account=active_account,
                diagnostics=diagnostics,
            )
            outcome = "unchanged"
        else:
            recovered_owner_bootstrap: tuple[Path, OwnerBootstrapOperationRecord] | None = None
            if operation_exists:
                diagnostics.phase("resume-operation", "resuming the prior partial operation")
                phase = "resume-operation"
                operation = store.load_database_privilege_operation(directory)
            else:
                diagnostics.phase(
                    "initial-posture",
                    "checking for a reusable temporary capability",
                )
                phase = "initial-posture"

            initial_api_enabled = data_api_enabled(
                _instance(
                    gcloud,
                    project=intent.project_id,
                    instance=context.instance_name,
                    diagnostics=diagnostics,
                )
            )
            initial_user_exists = _temporary_user_exists(
                _users(
                    gcloud,
                    project=intent.project_id,
                    instance=context.instance_name,
                    diagnostics=diagnostics,
                ),
                active_account,
            )
            if initial_api_enabled or initial_user_exists:
                recovered_owner_bootstrap = store.find_latest_incomplete_owner_bootstrap_operation(
                    project_id=intent.project_id,
                    project_number=intent.project_number,
                    operator_account=active_account,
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
                f"Existing Data API access will be reused: {str(initial_api_enabled).lower()}",
                file=sys.stderr,
            )
            print(
                "Existing operator database identity will be reused: "
                f"{str(initial_user_exists).lower()}",
                file=sys.stderr,
            )
            print(
                "Cleanup requirement: remove the operator database user and disable the Data API.",
                file=sys.stderr,
            )
            try:
                approved = (
                    read_approval(
                        "Install and verify these base grants with temporary elevation? [y/N] "
                    )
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
                sql_approved = (
                    read_approval("Execute exactly this role policy? [y/N] ").strip().lower()
                )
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
                    bootstrap_role=context.bootstrap_role,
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
                diagnostics.phase(
                    "prepare-temporary-capability",
                    "reusing present access and creating only missing access",
                )
                phase = "prepare-temporary-capability"
                _ensure_temporary_owner_capability(
                    gcloud,
                    project=intent.project_id,
                    context=context,
                    account=active_account,
                    required_roles=("cloudsqlsuperuser",),
                    diagnostics=diagnostics,
                )
                diagnostics.phase(
                    "apply-role-policy",
                    "executing the approved base-grant policy",
                )
                phase = "apply-role-policy"
                _execute_sql(
                    gcloud,
                    project=intent.project_id,
                    context=context,
                    path=policy_path,
                    description="database role-policy execution",
                    diagnostics=diagnostics,
                )
                diagnostics.phase(
                    "verify-role-policy",
                    "checking all required least-privilege grants",
                )
                phase = "verify-role-policy"
                verification_readback = _execute_sql(
                    gcloud,
                    project=intent.project_id,
                    context=context,
                    path=verification_path,
                    description="database role-policy verification",
                    diagnostics=diagnostics,
                )
                validate_role_policy_readback(verification_readback)
            finally:
                prior_phase = phase
                try:
                    diagnostics.phase(
                        "cleanup",
                        "removing temporary elevation and Data API access",
                    )
                    phase = "cleanup"
                    _cleanup(
                        gcloud,
                        project=intent.project_id,
                        instance=context.instance_name,
                        operator_account=active_account,
                        diagnostics=diagnostics,
                    )
                    if recovered_owner_bootstrap is not None:
                        recovery_directory, recovery_operation = recovered_owner_bootstrap
                        store.write_owner_bootstrap_cleanup_recovery(
                            recovery_directory,
                            OwnerBootstrapCleanupRecoveryRecord(
                                operation_id=recovery_operation.operation_id,
                                operation_digest=document_digest(recovery_operation),
                                project_id=recovery_operation.project_id,
                                project_number=recovery_operation.project_number,
                                approved_at=operation.approved_at,
                                recovered_at=datetime.now(UTC),
                            ),
                        )
                except DatabasePrivilegeOperatorError as cleanup_error:
                    raise DatabasePrivilegeOperatorError(
                        "database privilege operation did not verify temporary cleanup"
                    ) from cleanup_error
                else:
                    phase = prior_phase
            diagnostics.phase(
                "write-result",
                "recording immutable successful privilege evidence",
            )
            phase = "write-result"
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
        OperatorDiagnosticsError,
        OperatorRecordError,
        ProjectOperationError,
        ValueError,
    ) as error:
        diagnostics.failure(phase, error)
        print(
            f"Finance database privilege operation refused during {phase}: {error}",
            file=sys.stderr,
        )
        return 2
    except Exception as error:
        unexpected = record_entrypoint_failure(
            "database-privileges", error, diagnostics=diagnostics
        )
        print(f"Finance database privilege operation failed: {unexpected}", file=sys.stderr)
        return 3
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
