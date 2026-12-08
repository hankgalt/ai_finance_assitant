"""Prepare the legacy owner-bootstrap database role for one Terraform retirement."""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Mapping, Sequence
from typing import TextIO, cast

from finance_assistant_infrastructure.database_privileges_operator import (
    DatabaseContext,
    data_api_enabled,
    verify_temporary_owner,
)
from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
from finance_assistant_infrastructure.gcp_project import CommandRunner, GcloudCommandRunner
from finance_assistant_infrastructure.operator_diagnostics import OperatorDiagnostics

LEGACY_RETIREMENT_MARKER = "finance_legacy_owner_bootstrap_retired_v1"
_INSTANCE = "aifa-staging-postgres"
_DATABASE = "aifa"
_ROLE_PATTERN = re.compile(r"^finance-owner-bootstrap@[a-z][a-z0-9-]{4,28}[a-z0-9]\.iam$")


class LegacyOwnerBootstrapRetirementError(RuntimeError):
    """Raised when the exact legacy database capability cannot be retired safely."""


def _sql_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _sql_identifier(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


def legacy_owner_bootstrap_retirement_sql(*, database_name: str, legacy_role: str) -> str:
    """Render fail-closed SQL that revokes the obsolete role without dropping owned objects."""

    if database_name != _DATABASE or _ROLE_PATTERN.fullmatch(legacy_role) is None:
        raise LegacyOwnerBootstrapRetirementError("legacy database identity is invalid")
    role_literal = _sql_literal(legacy_role)
    role_identifier = _sql_identifier(legacy_role)
    database_identifier = _sql_identifier(database_name)
    marker_literal = _sql_literal(LEGACY_RETIREMENT_MARKER)
    return f"""DO $finance_legacy_owner_bootstrap_retirement$
DECLARE
  target_role_oid oid;
  current_database_oid oid;
BEGIN
  SELECT oid INTO target_role_oid FROM pg_roles WHERE rolname = {role_literal};
  SELECT oid INTO current_database_oid FROM pg_database WHERE datname = current_database();
  IF target_role_oid IS NULL OR current_database_oid IS NULL THEN
    RAISE EXCEPTION 'legacy owner-bootstrap database role is unavailable';
  END IF;
  IF EXISTS (
    SELECT 1
    FROM pg_shdepend
    WHERE refclassid = 'pg_authid'::regclass
      AND refobjid = target_role_oid
      AND deptype = 'o'
  ) THEN
    RAISE EXCEPTION 'legacy owner-bootstrap role owns database objects';
  END IF;
  IF EXISTS (
    SELECT 1
    FROM pg_shdepend
    WHERE refclassid = 'pg_authid'::regclass
      AND refobjid = target_role_oid
      AND dbid NOT IN (0, current_database_oid)
  ) THEN
    RAISE EXCEPTION 'legacy owner-bootstrap role has dependencies in another database';
  END IF;
END
$finance_legacy_owner_bootstrap_retirement$;
DROP OWNED BY {role_identifier};
ALTER ROLE {role_identifier} IN DATABASE {database_identifier} RESET ALL;
SELECT
  {marker_literal},
  (
    SELECT count(*)::text
    FROM pg_shdepend
    WHERE refclassid = 'pg_authid'::regclass
      AND refobjid = (SELECT oid FROM pg_roles WHERE rolname = {role_literal})
      AND deptype IN ('a', 'o', 'r')
  ),
  (
    SELECT count(*)::text
    FROM pg_db_role_setting
    WHERE setrole = (SELECT oid FROM pg_roles WHERE rolname = {role_literal})
  );
"""


def _run_json(
    runner: CommandRunner,
    arguments: Sequence[str],
    description: str,
    *,
    diagnostics: OperatorDiagnostics,
) -> object:
    result = runner.run(arguments)
    diagnostics.provider_result(
        description,
        returncode=result.returncode,
        stdout=result.stdout,
        stderr=result.stderr,
    )
    if result.returncode != 0:
        raise LegacyOwnerBootstrapRetirementError(
            f"{description} failed with provider exit {result.returncode}"
        )
    try:
        document = json.loads(result.stdout)
    except (json.JSONDecodeError, TypeError) as error:
        raise LegacyOwnerBootstrapRetirementError(f"{description} readback is invalid") from error
    diagnostics.response_shape(description, document)
    return document


def _require_success(
    runner: CommandRunner,
    arguments: Sequence[str],
    description: str,
    *,
    diagnostics: OperatorDiagnostics,
) -> None:
    result = runner.run(arguments)
    diagnostics.provider_result(
        description,
        returncode=result.returncode,
        stdout=result.stdout,
        stderr=result.stderr,
    )
    if result.returncode != 0:
        raise LegacyOwnerBootstrapRetirementError(
            f"{description} failed with provider exit {result.returncode}"
        )


def _instance(
    runner: CommandRunner,
    *,
    project_id: str,
    diagnostics: OperatorDiagnostics,
) -> Mapping[str, object]:
    document = _run_json(
        runner,
        ["sql", "instances", "describe", _INSTANCE, f"--project={project_id}", "--format=json"],
        "legacy retirement Cloud SQL instance readback",
        diagnostics=diagnostics,
    )
    if not isinstance(document, Mapping) or document.get("name") != _INSTANCE:
        raise LegacyOwnerBootstrapRetirementError("Cloud SQL instance readback is invalid")
    return cast(Mapping[str, object], document)


def _users(
    runner: CommandRunner,
    *,
    project_id: str,
    diagnostics: OperatorDiagnostics,
) -> list[object]:
    document = _run_json(
        runner,
        [
            "sql",
            "users",
            "list",
            f"--project={project_id}",
            f"--instance={_INSTANCE}",
            "--format=json",
        ],
        "legacy retirement Cloud SQL user readback",
        diagnostics=diagnostics,
    )
    if not isinstance(document, list):
        raise LegacyOwnerBootstrapRetirementError("Cloud SQL user readback is invalid")
    return cast(list[object], document)


def _user_exists(users: Sequence[object], name: str, user_type: str) -> bool:
    return any(
        isinstance(user, Mapping)
        and user.get("name") == name
        and str(user.get("type", "")).upper() == user_type
        for user in users
    )


def _validate_database_cleanup(
    document: Mapping[str, object],
    *,
    diagnostics: OperatorDiagnostics,
) -> None:
    status = document.get("status")
    if isinstance(status, Mapping) and status.get("code") not in {None, 0}:
        code = status.get("code")
        diagnostics.provider_failure(
            "legacy owner-bootstrap database cleanup",
            returncode=code if isinstance(code, int) and not isinstance(code, bool) else 1,
            stdout=json.dumps(status, ensure_ascii=False, sort_keys=True),
            stderr="",
        )
        raise LegacyOwnerBootstrapRetirementError("legacy database cleanup failed")
    matches: list[list[str]] = []
    results = document.get("results")
    if isinstance(results, list):
        for result in results:
            rows = result.get("rows") if isinstance(result, Mapping) else None
            if not isinstance(rows, list):
                continue
            for row in rows:
                values = row.get("values") if isinstance(row, Mapping) else None
                if not isinstance(values, list):
                    continue
                decoded = [
                    str(value.get("value", "")) if isinstance(value, Mapping) else ""
                    for value in values
                ]
                if decoded and decoded[0] == LEGACY_RETIREMENT_MARKER:
                    matches.append(decoded)
    if matches != [[LEGACY_RETIREMENT_MARKER, "0", "0"]]:
        raise LegacyOwnerBootstrapRetirementError("legacy database cleanup verification is invalid")


def _execute_cleanup_sql(
    runner: CommandRunner,
    *,
    project_id: str,
    context: DatabaseContext,
    legacy_role: str,
    diagnostics: OperatorDiagnostics,
) -> None:
    sql = legacy_owner_bootstrap_retirement_sql(
        database_name=context.database_name,
        legacy_role=legacy_role,
    )
    document = _run_json(
        runner,
        [
            "sql",
            "instances",
            "execute-sql",
            context.instance_name,
            f"--project={project_id}",
            f"--database={context.database_name}",
            f"--sql={sql}",
            "--partial-result-mode=FAIL_PARTIAL_RESULT",
            "--format=json",
        ],
        "legacy owner-bootstrap database cleanup",
        diagnostics=diagnostics,
    )
    if not isinstance(document, Mapping):
        raise LegacyOwnerBootstrapRetirementError("legacy database cleanup readback is invalid")
    _validate_database_cleanup(
        cast(Mapping[str, object], document),
        diagnostics=diagnostics,
    )


def _cleanup_temporary_access(
    runner: CommandRunner,
    *,
    project_id: str,
    operator_account: str,
    diagnostics: OperatorDiagnostics,
) -> None:
    users = _users(runner, project_id=project_id, diagnostics=diagnostics)
    if _user_exists(users, operator_account, "CLOUD_IAM_USER"):
        _require_success(
            runner,
            [
                "sql",
                "users",
                "delete",
                operator_account,
                f"--project={project_id}",
                f"--instance={_INSTANCE}",
            ],
            "legacy retirement temporary database user removal",
            diagnostics=diagnostics,
        )
    if data_api_enabled(_instance(runner, project_id=project_id, diagnostics=diagnostics)):
        _require_success(
            runner,
            [
                "sql",
                "instances",
                "patch",
                _INSTANCE,
                f"--project={project_id}",
                "--data-api-access=DISALLOW_DATA_API",
            ],
            "legacy retirement Data API disablement",
            diagnostics=diagnostics,
        )
    remaining = _users(runner, project_id=project_id, diagnostics=diagnostics)
    if _user_exists(remaining, operator_account, "CLOUD_IAM_USER") or data_api_enabled(
        _instance(runner, project_id=project_id, diagnostics=diagnostics)
    ):
        raise LegacyOwnerBootstrapRetirementError(
            "legacy retirement temporary database access cleanup was not verified"
        )


def prepare_legacy_owner_bootstrap_database_retirement(
    *,
    project_id: str,
    project_number: str,
    operator_account: str,
    runner: CommandRunner,
    diagnostics: OperatorDiagnostics,
    output: TextIO = sys.stderr,
) -> None:
    """Revoke legacy database dependencies before Terraform deletes the obsolete IAM user."""

    legacy_role = f"finance-owner-bootstrap@{project_id}.iam"
    legacy_user = legacy_role
    migration_role = f"finance-migration@{project_id}.iam"
    if _ROLE_PATTERN.fullmatch(legacy_role) is None or not project_number.isdecimal():
        raise LegacyOwnerBootstrapRetirementError("legacy retirement project identity is invalid")
    context = DatabaseContext(
        instance_name=_INSTANCE,
        database_name=_DATABASE,
        schema_name="public",
        migration_role=migration_role,
        bootstrap_role=legacy_role,
        runtime_role=f"finance-backend@{project_id}.iam",
        retention_role=f"finance-retention@{project_id}.iam",
    )
    initial_instance = _instance(runner, project_id=project_id, diagnostics=diagnostics)
    initial_users = _users(runner, project_id=project_id, diagnostics=diagnostics)
    if data_api_enabled(initial_instance) or _user_exists(
        initial_users, operator_account, "CLOUD_IAM_USER"
    ):
        raise LegacyOwnerBootstrapRetirementError(
            "temporary database access exists outside the legacy retirement"
        )
    if not _user_exists(initial_users, legacy_user, "CLOUD_IAM_SERVICE_ACCOUNT"):
        raise LegacyOwnerBootstrapRetirementError("legacy Cloud SQL IAM user is unavailable")

    print("LEGACY OWNER-BOOTSTRAP DATABASE RETIREMENT", file=output)
    print(f"Project: {project_id} ({project_number})", file=output)
    print(f"Cloud SQL instance/database: {_INSTANCE}/{_DATABASE}", file=output)
    print(f"Legacy database role: {legacy_role}", file=output)
    print(
        "The role must own no database objects. Its obsolete grants and database settings will "
        "be removed before Terraform deletes the Cloud SQL IAM user.",
        file=output,
    )
    print(
        "Temporary operator database access and the Data API are removed before Terraform apply.",
        file=output,
    )

    cleanup_error: Exception | None = None
    try:
        diagnostics.phase("enable-data-api", "enabling the temporary legacy-retirement SQL path")
        _require_success(
            runner,
            [
                "sql",
                "instances",
                "patch",
                _INSTANCE,
                f"--project={project_id}",
                "--data-api-access=ALLOW_DATA_API",
            ],
            "legacy retirement Data API enablement",
            diagnostics=diagnostics,
        )
        diagnostics.phase("create-temporary-user", "creating the temporary database operator")
        _require_success(
            runner,
            [
                "sql",
                "users",
                "create",
                operator_account,
                f"--project={project_id}",
                f"--instance={_INSTANCE}",
                "--type=CLOUD_IAM_USER",
                f"--database-roles=cloudsqlsuperuser,{migration_role},{legacy_role}",
            ],
            "legacy retirement temporary database user creation",
            diagnostics=diagnostics,
        )
        if not verify_temporary_owner(
            cast(GcloudCommandRunner, runner),
            project=project_id,
            context=context,
            account=operator_account,
            required_roles=("cloudsqlsuperuser", migration_role, legacy_role),
            diagnostics=diagnostics,
        ):
            raise LegacyOwnerBootstrapRetirementError(
                "legacy retirement temporary database capability was not verified"
            )
        diagnostics.phase("revoke-dependencies", "removing the exact obsolete database grants")
        _execute_cleanup_sql(
            runner,
            project_id=project_id,
            context=context,
            legacy_role=legacy_role,
            diagnostics=diagnostics,
        )
    finally:
        try:
            diagnostics.phase("cleanup", "removing temporary database access")
            _cleanup_temporary_access(
                runner,
                project_id=project_id,
                operator_account=operator_account,
                diagnostics=diagnostics,
            )
        except UnexpectedInfrastructureError:
            raise
        except Exception as error:
            cleanup_error = error
        if cleanup_error is not None:
            raise LegacyOwnerBootstrapRetirementError(
                "legacy retirement temporary database access cleanup was not verified"
            ) from cleanup_error

    final_users = _users(runner, project_id=project_id, diagnostics=diagnostics)
    if not _user_exists(final_users, legacy_user, "CLOUD_IAM_SERVICE_ACCOUNT"):
        raise LegacyOwnerBootstrapRetirementError(
            "legacy Cloud SQL IAM user disappeared before Terraform apply"
        )
    print(
        "Database dependencies are absent. Terraform will delete the remaining legacy Cloud SQL "
        "user and service account.",
        file=output,
    )
