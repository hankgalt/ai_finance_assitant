"""Create the first Finance owner as one standalone application operation."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import sys
import time
import webbrowser
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal, TextIO, cast
from urllib.parse import quote, urlencode

from finance_assistant_infrastructure.attachments import DEFAULT_PROJECT_ENVIRONMENT_FILE
from finance_assistant_infrastructure.database_privileges_operator import (
    DatabaseContext,
    DatabasePrivilegeOperatorError,
    _active_account,
    _cleanup,
    _instance,
    _require_success,
    _run_json,
    _temporary_user_exists,
    _users,
    data_api_enabled,
    verify_temporary_owner,
)
from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
from finance_assistant_infrastructure.gcp_project import (
    GcloudCommandRunner,
    ProjectConfiguration,
    ProjectConfigurationError,
    ProjectOperationError,
    load_project_environment,
)
from finance_assistant_infrastructure.integration_input import document_digest
from finance_assistant_infrastructure.operator_diagnostics import (
    OperatorDiagnostics,
    OperatorDiagnosticsError,
    debug_enabled,
)
from finance_assistant_infrastructure.operator_records import (
    DEFAULT_OPERATOR_RECORDS_ROOT,
    OperatorRecordError,
    OperatorRecordStore,
    OwnerBootstrapCleanupRecoveryRecord,
    OwnerBootstrapOperationRecord,
    OwnerBootstrapRecord,
)

_REGION = "us-west1"
_INSTANCE = "aifa-staging-postgres"
_DATABASE = "aifa"
_BACKEND_SERVICE = "finance-backend"
_BOOTSTRAP_ROUTE = "/finance_assistant/api/v1/identity/bootstrap-owner"
_EXTERNAL_ORIGIN = "https://apps-staging.comfforts.com"
_EXPECTED_ISSUER = f"{_EXTERNAL_ORIGIN}/_platform"
_CHALLENGE_PATTERN = re.compile(r"^[A-Za-z0-9_-]{32,128}$")
_PRINCIPAL_PATTERN = re.compile(r"^principal-[0-9a-f]{64}$")
_PREFLIGHT_MARKER = "finance_owner_bootstrap_preflight_v1"
_ARMED_MARKER = "finance_owner_bootstrap_armed_v1"
_RESULT_MARKER = "finance_owner_bootstrap_result_v1"
_CLEANUP_MARKER = "finance_owner_bootstrap_challenge_cleanup_v1"
_POLL_ATTEMPTS = 200
_POLL_INTERVAL_SECONDS = 3.0
_PROGRESS_EVERY_ATTEMPTS = 10


class OwnerBootstrapOperatorError(RuntimeError):
    """Raised when the standalone initial-owner operation cannot be proven safely."""


@dataclass(frozen=True, slots=True)
class OwnerBootstrapExecutionResult:
    """Created or idempotently observed standalone owner-bootstrap evidence."""

    status: Literal["created", "unchanged"]
    record: OwnerBootstrapRecord


@dataclass(frozen=True, slots=True)
class LiveBackend:
    """Bounded live application posture required before initial-owner creation."""

    revision: str


@dataclass(frozen=True, slots=True)
class BootstrapState:
    """Bounded singleton and Principal-store readback."""

    principal_count: int
    consumed: bool
    principal_id: str | None
    consumed_at: datetime | None
    bootstrap_method: str | None
    identity_contract_version: int | None
    role: str | None
    status: str | None
    display_email_present: bool | None
    challenge_expires_at: datetime | None


def _sql_literal(value: str) -> str:
    if not value or "\x00" in value:
        raise OwnerBootstrapOperatorError("owner-bootstrap SQL value is invalid")
    return "'" + value.replace("'", "''") + "'"


def owner_bootstrap_preflight_sql() -> str:
    """Return the application-owned bounded state readback query."""

    return f"""
SELECT
  '{_PREFLIGHT_MARKER}',
  COALESCE((SELECT MAX(version)::text FROM schema_migrations), '0'),
  (SELECT COUNT(*)::text FROM application_principals),
  state.owner_bootstrap_consumed::text,
  COALESCE(state.owner_principal_id, ''),
  COALESCE(state.consumed_at, ''),
  COALESCE(state.bootstrap_method, ''),
  COALESCE(state.identity_contract_version::text, ''),
  COALESCE(principal.role, ''),
  COALESCE(principal.status, ''),
  CASE WHEN principal.display_email IS NULL THEN 'false' ELSE 'true' END,
  COALESCE(state.challenge_expires_at, '')
FROM principal_bootstrap_state AS state
LEFT JOIN application_principals AS principal
  ON principal.principal_id = state.owner_principal_id
WHERE state.singleton = 1;
""".strip()


def owner_bootstrap_arm_sql(*, challenge_digest: str, now: datetime, expires_at: datetime) -> str:
    """Return one atomic arm operation containing no raw challenge."""

    if re.fullmatch(r"[0-9a-f]{64}", challenge_digest) is None:
        raise OwnerBootstrapOperatorError("owner-bootstrap challenge digest is invalid")
    return f"""
DO $finance_owner_bootstrap$
DECLARE
  armed_count integer;
BEGIN
  IF (SELECT COALESCE(MAX(version), 0) FROM schema_migrations) <> 6 THEN
    RAISE EXCEPTION 'owner bootstrap requires schema version 6';
  END IF;
  IF (SELECT COUNT(*) FROM application_principals) <> 0 THEN
    RAISE EXCEPTION 'owner bootstrap requires an empty Principal store';
  END IF;
  UPDATE principal_bootstrap_state
  SET challenge_digest = {_sql_literal(challenge_digest)},
      challenge_expires_at = {_sql_literal(expires_at.isoformat())},
      platform_integration_bundle_digest = NULL
  WHERE singleton = 1
    AND owner_bootstrap_consumed = 0
    AND (challenge_expires_at IS NULL
         OR challenge_expires_at::timestamptz <= {_sql_literal(now.isoformat())}::timestamptz);
  GET DIAGNOSTICS armed_count = ROW_COUNT;
  IF armed_count <> 1 THEN
    RAISE EXCEPTION 'owner bootstrap is consumed or another challenge is pending';
  END IF;
END
$finance_owner_bootstrap$;
SELECT '{_ARMED_MARKER}';
""".strip()


def owner_bootstrap_result_sql() -> str:
    """Return the bounded result readback query used by polling and replay."""

    return owner_bootstrap_preflight_sql().replace(_PREFLIGHT_MARKER, _RESULT_MARKER)


def owner_bootstrap_cleanup_sql(challenge_digest: str) -> str:
    """Return cleanup restricted to the challenge owned by the current attempt."""

    if re.fullmatch(r"[0-9a-f]{64}", challenge_digest) is None:
        raise OwnerBootstrapOperatorError("owner-bootstrap challenge digest is invalid")
    return f"""
UPDATE principal_bootstrap_state
SET challenge_digest = NULL, challenge_expires_at = NULL
WHERE singleton = 1
  AND owner_bootstrap_consumed = 0
  AND challenge_digest = {_sql_literal(challenge_digest)};
SELECT '{_CLEANUP_MARKER}';
""".strip()


def _provider_object(result: Any, description: str) -> Mapping[str, Any]:
    if not isinstance(result, Mapping):
        raise OwnerBootstrapOperatorError(f"{description} is invalid")
    return cast(Mapping[str, Any], result)


def _template(document: Mapping[str, Any]) -> Mapping[str, Any]:
    value = document.get("template")
    if isinstance(value, Mapping):
        return cast(Mapping[str, Any], value)
    specification = document.get("spec")
    if isinstance(specification, Mapping):
        wrapper = specification.get("template")
        if isinstance(wrapper, Mapping) and isinstance(wrapper.get("spec"), Mapping):
            return cast(Mapping[str, Any], wrapper["spec"])
    raise OwnerBootstrapOperatorError("Finance backend template readback is invalid")


def _literal_environment(container: Mapping[str, Any]) -> dict[str, str]:
    environment = container.get("env", [])
    if not isinstance(environment, list):
        raise OwnerBootstrapOperatorError("Finance backend environment readback is invalid")
    return {
        str(item["name"]): str(item["value"])
        for item in environment
        if isinstance(item, Mapping)
        and isinstance(item.get("name"), str)
        and isinstance(item.get("value"), str)
    }


def _read_live_backend(
    runner: GcloudCommandRunner, *, project_id: str, diagnostics: OperatorDiagnostics
) -> LiveBackend:
    document = _provider_object(
        _run_json(
            runner,
            [
                "run",
                "services",
                "describe",
                _BACKEND_SERVICE,
                f"--project={project_id}",
                f"--region={_REGION}",
                "--platform=managed",
                "--format=json",
            ],
            "Finance backend readback",
            diagnostics=diagnostics,
        ),
        "Finance backend readback",
    )
    template = _template(document)
    service_account = template.get("serviceAccount") or template.get("serviceAccountName")
    if service_account != f"finance-backend@{project_id}.iam.gserviceaccount.com":
        raise OwnerBootstrapOperatorError("Finance backend identity is invalid")
    containers = template.get("containers")
    matches = (
        [item for item in containers if isinstance(item, Mapping) and item.get("name") == "backend"]
        if isinstance(containers, list)
        else []
    )
    if len(matches) != 1:
        raise OwnerBootstrapOperatorError("Finance backend container readback is invalid")
    environment = _literal_environment(cast(Mapping[str, Any], matches[0]))
    expected = {
        "AIFA_OWNER_BOOTSTRAP_PROTOCOL_VERSION": "2",
        "AIFA_IDENTITY_MODE": "app_platform",
        "AIFA_APP_PLATFORM_ISSUER": _EXPECTED_ISSUER,
        "AIFA_STORAGE_BACKEND": "postgres",
        "AIFA_STORAGE_EXPECTED_SCHEMA_VERSION": "6",
    }
    if any(environment.get(key) != value for key, value in expected.items()):
        raise OwnerBootstrapOperatorError("Finance backend owner-bootstrap posture is invalid")
    revision = document.get("latestReadyRevision")
    if not isinstance(revision, str):
        status = document.get("status")
        revision = status.get("latestReadyRevisionName") if isinstance(status, Mapping) else None
    if not isinstance(revision, str) or not revision:
        raise OwnerBootstrapOperatorError("Finance backend ready revision is unavailable")
    return LiveBackend(revision=revision)


def _execute_sql(
    runner: GcloudCommandRunner,
    *,
    project_id: str,
    context: DatabaseContext,
    sql: str,
    description: str,
    diagnostics: OperatorDiagnostics,
) -> Mapping[str, Any]:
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
        description,
        diagnostics=diagnostics,
    )
    result = _provider_object(document, f"{description} readback")
    status = result.get("status")
    if isinstance(status, Mapping) and status.get("code") not in {None, 0}:
        code = status.get("code")
        diagnostics.provider_failure(
            description,
            returncode=code if isinstance(code, int) and not isinstance(code, bool) else 1,
            stdout=json.dumps(status, sort_keys=True),
            stderr="",
        )
        raise OwnerBootstrapOperatorError(f"{description} failed")
    return result


def _marker_row(document: Mapping[str, Any], marker: str) -> list[str]:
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
                if decoded and decoded[0] == marker:
                    matches.append(decoded)
    if len(matches) != 1:
        raise OwnerBootstrapOperatorError("owner-bootstrap database readback is invalid")
    return matches[0]


def _optional_time(value: str) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as error:
        raise OwnerBootstrapOperatorError("owner-bootstrap database time is invalid") from error
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise OwnerBootstrapOperatorError("owner-bootstrap database time is invalid")
    return parsed


def _bootstrap_state(document: Mapping[str, Any], marker: str) -> BootstrapState:
    row = _marker_row(document, marker)
    if len(row) != 12 or row[1] != "6" or row[3] not in {"0", "1"}:
        raise OwnerBootstrapOperatorError("owner-bootstrap database state is invalid")
    try:
        principal_count = int(row[2])
        identity_version = int(row[7]) if row[7] else None
    except ValueError as error:
        raise OwnerBootstrapOperatorError("owner-bootstrap database state is invalid") from error
    return BootstrapState(
        principal_count=principal_count,
        consumed=row[3] == "1",
        principal_id=row[4] or None,
        consumed_at=_optional_time(row[5]),
        bootstrap_method=row[6] or None,
        identity_contract_version=identity_version,
        role=row[8] or None,
        status=row[9] or None,
        display_email_present=row[10].lower() == "true" if row[10] else None,
        challenge_expires_at=_optional_time(row[11]),
    )


def _validate_completed_state(state: BootstrapState) -> None:
    if (
        not state.consumed
        or state.principal_count != 1
        or state.principal_id is None
        or _PRINCIPAL_PATTERN.fullmatch(state.principal_id) is None
        or state.consumed_at is None
        or state.bootstrap_method != "app_platform_authenticated_login"
        or state.identity_contract_version != 2
        or state.role != "owner"
        or state.status != "active"
        or state.display_email_present is None
        or state.challenge_expires_at is not None
    ):
        raise OwnerBootstrapOperatorError("completed owner-bootstrap state is invalid")


def _bootstrap_url(challenge: str) -> str:
    return_to = f"{_BOOTSTRAP_ROUTE}?{urlencode({'bootstrap_token': challenge})}"
    return f"{_EXTERNAL_ORIGIN}/_platform/logout?return_to={quote(return_to, safe='')}"


def _confirm(prompt: str, diagnostics: OperatorDiagnostics) -> bool:
    try:
        return input(prompt).strip().lower() in {"y", "yes"}
    except (EOFError, KeyboardInterrupt):
        return False
    except Exception as error:
        raise diagnostics.unexpected("read-approval", error) from error


def _open_browser(url: str, diagnostics: OperatorDiagnostics) -> bool:
    try:
        return webbrowser.open(url)
    except Exception as error:
        raise diagnostics.unexpected("open-browser", error) from error


def execute_owner_bootstrap(
    *,
    store: OperatorRecordStore,
    project_environment: Mapping[str, str],
    runner: GcloudCommandRunner,
    diagnostics: OperatorDiagnostics,
    confirm: Callable[[str], bool],
    open_browser: Callable[[str], bool] = webbrowser.open,
    challenge_factory: Callable[[], str] = lambda: secrets.token_urlsafe(32),
    operation_nonce_factory: Callable[[], str] = lambda: secrets.token_hex(6),
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    output: TextIO = sys.stderr,
) -> OwnerBootstrapExecutionResult:
    """Create or idempotently observe the initial owner without deployment records."""

    configuration = ProjectConfiguration.from_environment(
        project_environment, require_number=True, require_name=False
    )
    assert configuration.project_number is not None
    project = _provider_object(
        _run_json(
            runner,
            ["projects", "describe", configuration.project_id, "--format=json"],
            "Finance project readback",
            diagnostics=diagnostics,
        ),
        "Finance project readback",
    )
    if str(project.get("projectNumber")) != configuration.project_number:
        raise OwnerBootstrapOperatorError("Finance project number differs from .gcp.env")
    account = _active_account(runner, diagnostics)
    backend = _read_live_backend(
        runner, project_id=configuration.project_id, diagnostics=diagnostics
    )
    migration_role = f"finance-migration@{configuration.project_id}.iam"
    context = DatabaseContext(
        instance_name=_INSTANCE,
        database_name=_DATABASE,
        schema_name="public",
        migration_role=migration_role,
        bootstrap_role=migration_role,
        runtime_role=f"finance-backend@{configuration.project_id}.iam",
        retention_role=f"finance-retention@{configuration.project_id}.iam",
    )
    initial_api_enabled = data_api_enabled(
        _instance(
            runner,
            project=configuration.project_id,
            instance=context.instance_name,
            diagnostics=diagnostics,
        )
    )
    initial_user_exists = _temporary_user_exists(
        _users(
            runner,
            project=configuration.project_id,
            instance=context.instance_name,
            diagnostics=diagnostics,
        ),
        account,
    )
    incomplete: tuple[Path, OwnerBootstrapOperationRecord] | None = None
    recovery_approved_at: datetime | None = None
    if initial_api_enabled or initial_user_exists:
        incomplete = store.find_latest_incomplete_owner_bootstrap_operation(
            project_id=configuration.project_id,
            project_number=configuration.project_number,
            operator_account=account,
        )
        if incomplete is None:
            raise OwnerBootstrapOperatorError(
                "Cloud SQL Data API or operator database identity exists without a matching "
                "incomplete owner-bootstrap operation"
            )
        _, incomplete_operation = incomplete
        print("INCOMPLETE OWNER-BOOTSTRAP CLEANUP DETECTED", file=output)
        print(f"Operation: {incomplete_operation.operation_id}", file=output)
        print(f"Cloud SQL Data API enabled: {str(initial_api_enabled).lower()}", file=output)
        print(
            f"Temporary operator database user present: {str(initial_user_exists).lower()}",
            file=output,
        )
        print(
            "This run can reuse those exact prerequisites, create only a missing counterpart, "
            "and remove both before exit.",
            file=output,
        )
        if not confirm("Reuse this capability and guarantee cleanup in this run? [y/N] "):
            raise OwnerBootstrapOperatorError(
                "incomplete owner-bootstrap capability reuse was not approved"
            )
        recovery_approved_at = clock().astimezone(UTC)

    print("FINANCE INITIAL OWNER BOOTSTRAP", file=output)
    print(f"Project: {configuration.project_id} ({configuration.project_number})", file=output)
    print(f"Region: {_REGION}", file=output)
    print(f"Live backend revision: {backend.revision}", file=output)
    print(f"Authenticated gcloud operator: {account}", file=output)
    print(
        "Temporary access: Cloud SQL Data API + operator IAM database user "
        f"with cloudsqlsuperuser and {migration_role}.",
        file=output,
    )
    print("No deployment transaction, Cloud Run job, or App Platform task will run.", file=output)
    print("Temporary database access and the Data API are removed before exit.", file=output)
    if incomplete is None and not confirm(
        "Create and later remove this temporary bootstrap capability? [y/N] "
    ):
        raise OwnerBootstrapOperatorError("owner bootstrap was not approved")

    now = clock().astimezone(UTC)
    nonce = operation_nonce_factory()
    if re.fullmatch(r"[0-9a-f]{12}", nonce) is None:
        raise OwnerBootstrapOperatorError("owner-bootstrap operation nonce is invalid")
    operation_id = f"{now.strftime('%Y%m%dT%H%M%SZ')}-{nonce}"
    operation_directory = store.create_owner_bootstrap_directory(operation_id)
    operation = OwnerBootstrapOperationRecord(
        operation_id=operation_id,
        project_id=configuration.project_id,
        project_number=configuration.project_number,
        backend_revision=backend.revision,
        operator_account=account,
        temporary_database_roles=("cloudsqlsuperuser", migration_role),
        approved_at=now,
    )
    store.write_owner_bootstrap_operation(operation_directory, operation)

    challenge_digest: str | None = None
    completed_state: BootstrapState | None = None
    cleanup_error: Exception | None = None
    initial_state: BootstrapState | None = None
    try:
        if not initial_api_enabled:
            diagnostics.phase("enable-data-api", "enabling the temporary SQL path")
            _require_success(
                runner,
                [
                    "sql",
                    "instances",
                    "patch",
                    context.instance_name,
                    f"--project={configuration.project_id}",
                    "--data-api-access=ALLOW_DATA_API",
                ],
                "Cloud SQL Data API enablement",
                diagnostics=diagnostics,
            )
        else:
            diagnostics.phase("enable-data-api", "reusing the enabled temporary SQL path")
        if not initial_user_exists:
            diagnostics.phase(
                "create-temporary-user", "creating the operator IAM database identity"
            )
            _require_success(
                runner,
                [
                    "sql",
                    "users",
                    "create",
                    account,
                    f"--project={configuration.project_id}",
                    f"--instance={context.instance_name}",
                    "--type=CLOUD_IAM_USER",
                    f"--database-roles=cloudsqlsuperuser,{migration_role}",
                ],
                "temporary owner-bootstrap database user creation",
                diagnostics=diagnostics,
            )
        else:
            diagnostics.phase("create-temporary-user", "reusing the operator IAM database identity")
        if not verify_temporary_owner(
            runner,
            project=configuration.project_id,
            context=context,
            account=account,
            required_roles=("cloudsqlsuperuser", migration_role),
            diagnostics=diagnostics,
        ):
            raise OwnerBootstrapOperatorError(
                "temporary owner-bootstrap database capability was not verified"
            )
        initial_state = _bootstrap_state(
            _execute_sql(
                runner,
                project_id=configuration.project_id,
                context=context,
                sql=owner_bootstrap_preflight_sql(),
                description="owner-bootstrap preflight",
                diagnostics=diagnostics,
            ),
            _PREFLIGHT_MARKER,
        )
        if initial_state.consumed:
            _validate_completed_state(initial_state)
            completed_state = initial_state
        else:
            if initial_state.principal_count != 0 or initial_state.principal_id is not None:
                raise OwnerBootstrapOperatorError(
                    "owner bootstrap requires an empty Principal store"
                )
            if (
                initial_state.challenge_expires_at is not None
                and initial_state.challenge_expires_at > now
            ):
                raise OwnerBootstrapOperatorError(
                    "another owner-bootstrap challenge is still pending"
                )
            print(
                "The existing singleton state is unused and the Principal store is empty.",
                file=output,
            )
            print(
                "The next authenticated App Platform login will become the immutable "
                "Finance owner.",
                file=output,
            )
            if not confirm("Arm the one-use challenge and open Platform login? [y/N] "):
                raise OwnerBootstrapOperatorError("owner-bootstrap login was not approved")
            challenge = challenge_factory()
            if _CHALLENGE_PATTERN.fullmatch(challenge) is None:
                raise OwnerBootstrapOperatorError("generated owner-bootstrap challenge is invalid")
            challenge_digest = hashlib.sha256(challenge.encode("ascii")).hexdigest()
            expires_at = now + timedelta(minutes=10)
            _marker_row(
                _execute_sql(
                    runner,
                    project_id=configuration.project_id,
                    context=context,
                    sql=owner_bootstrap_arm_sql(
                        challenge_digest=challenge_digest,
                        now=now,
                        expires_at=expires_at,
                    ),
                    description="owner-bootstrap arm",
                    diagnostics=diagnostics,
                ),
                _ARMED_MARKER,
            )
            if not open_browser(_bootstrap_url(challenge)):
                raise OwnerBootstrapOperatorError("owner-bootstrap browser could not be opened")
            print(
                "Complete App Platform login in the opened browser. Successful login consumes "
                "the one-use challenge automatically; there is no second confirmation step.",
                file=output,
            )
            print(
                "Polling every 3 seconds until completion or the 10-minute challenge expires. "
                "After login, completion normally appears on the next one or two polls.",
                file=output,
            )
            try:
                for attempt in range(_POLL_ATTEMPTS):
                    polled = _bootstrap_state(
                        _execute_sql(
                            runner,
                            project_id=configuration.project_id,
                            context=context,
                            sql=owner_bootstrap_result_sql(),
                            description="owner-bootstrap result readback",
                            diagnostics=diagnostics,
                        ),
                        _RESULT_MARKER,
                    )
                    if polled.consumed:
                        _validate_completed_state(polled)
                        completed_state = polled
                        print("Owner creation observed; verifying cleanup...", file=output)
                        break
                    diagnostics.attempt("wait-for-owner", attempt + 1, _POLL_ATTEMPTS, "pending")
                    if (attempt + 1) % _PROGRESS_EVERY_ATTEMPTS == 0:
                        print(
                            f"Still waiting for browser login ({attempt + 1} checks completed).",
                            file=output,
                        )
                    if (
                        polled.challenge_expires_at is None
                        or polled.challenge_expires_at <= clock().astimezone(UTC)
                    ):
                        break
                    if attempt + 1 < _POLL_ATTEMPTS:
                        sleep(_POLL_INTERVAL_SECONDS)
                if completed_state is None:
                    raise OwnerBootstrapOperatorError("owner bootstrap timed out")
            except KeyboardInterrupt:
                print(
                    "Interrupt received. Cleaning the armed challenge and temporary database "
                    "capability now; wait for the cleanup result before returning to the shell.",
                    file=output,
                )
                raise
    finally:
        try:
            if challenge_digest is not None:
                _marker_row(
                    _execute_sql(
                        runner,
                        project_id=configuration.project_id,
                        context=context,
                        sql=owner_bootstrap_cleanup_sql(challenge_digest),
                        description="owner-bootstrap challenge cleanup",
                        diagnostics=diagnostics,
                    ),
                    _CLEANUP_MARKER,
                )
        except Exception as error:
            cleanup_error = error
        try:
            _cleanup(
                runner,
                project=configuration.project_id,
                instance=context.instance_name,
                operator_account=account,
                diagnostics=diagnostics,
            )
        except Exception as error:
            cleanup_error = cleanup_error or error
        try:
            if cleanup_error is None:
                recovered_at = clock().astimezone(UTC)
                cleanup_records = [
                    (operation_directory, operation, operation.approved_at),
                ]
                if incomplete is not None:
                    incomplete_directory, incomplete_operation = incomplete
                    assert recovery_approved_at is not None
                    cleanup_records.append(
                        (incomplete_directory, incomplete_operation, recovery_approved_at)
                    )
                for directory, cleaned_operation, approved_at in cleanup_records:
                    store.write_owner_bootstrap_cleanup_recovery(
                        directory,
                        OwnerBootstrapCleanupRecoveryRecord(
                            operation_id=cleaned_operation.operation_id,
                            operation_digest=document_digest(cleaned_operation),
                            project_id=cleaned_operation.project_id,
                            project_number=cleaned_operation.project_number,
                            approved_at=approved_at,
                            recovered_at=recovered_at,
                        ),
                    )
        except Exception as error:
            cleanup_error = cleanup_error or error
        if cleanup_error is not None:
            raise OwnerBootstrapOperatorError(
                "temporary owner-bootstrap capability cleanup was not verified"
            ) from cleanup_error
        print("Temporary database capability removed and Data API disabled.", file=output)

    assert completed_state is not None
    assert initial_state is not None
    assert completed_state.principal_id is not None
    assert completed_state.consumed_at is not None
    observed_at = clock().astimezone(UTC)
    record = OwnerBootstrapRecord(
        operation_id=operation.operation_id,
        operation_digest=document_digest(operation),
        project_id=operation.project_id,
        project_number=operation.project_number,
        principal_id=completed_state.principal_id,
        display_email_present=cast(bool, completed_state.display_email_present),
        consumed_at=completed_state.consumed_at,
        observed_at=observed_at,
    )
    store.write_owner_bootstrap(operation_directory, record)
    return OwnerBootstrapExecutionResult(
        "unchanged" if initial_state.consumed else "created", record
    )


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--project-environment-file", type=Path, default=DEFAULT_PROJECT_ENVIRONMENT_FILE
    )
    parser.add_argument("--operator-records", type=Path, default=DEFAULT_OPERATOR_RECORDS_ROOT)
    parser.add_argument("--debug", action="store_true")
    selected = parser.parse_args(arguments)
    try:
        debug = debug_enabled(selected.debug, os.environ)
    except OperatorDiagnosticsError as error:
        print(f"Finance owner bootstrap refused: {error}", file=sys.stderr)
        return 2
    diagnostics = OperatorDiagnostics("owner-bootstrap", debug=debug)
    try:
        result = execute_owner_bootstrap(
            store=OperatorRecordStore(selected.operator_records),
            project_environment=load_project_environment(
                os.environ, selected.project_environment_file, diagnostics=diagnostics
            ),
            runner=GcloudCommandRunner(diagnostics=diagnostics),
            diagnostics=diagnostics,
            confirm=lambda prompt: _confirm(prompt, diagnostics),
            open_browser=lambda url: _open_browser(url, diagnostics),
        )
    except UnexpectedInfrastructureError as error:
        print(f"Finance owner bootstrap failed: {error}", file=sys.stderr)
        return 3
    except (
        DatabasePrivilegeOperatorError,
        OperatorDiagnosticsError,
        OperatorRecordError,
        OwnerBootstrapOperatorError,
        ProjectConfigurationError,
        ProjectOperationError,
        ValueError,
    ) as error:
        diagnostics.failure("owner-bootstrap", error)
        print(f"Finance owner bootstrap refused: {error}", file=sys.stderr)
        return 2
    except Exception as error:
        unexpected = diagnostics.unexpected("entry-point", error)
        print(f"Finance owner bootstrap failed: {unexpected}", file=sys.stderr)
        return 3
    print(
        json.dumps(
            {
                "operation_id": result.record.operation_id,
                "principal_id": result.record.principal_id,
                "role": result.record.role,
                "status": result.status,
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
