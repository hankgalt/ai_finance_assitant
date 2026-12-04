"""Bootstrap the first Finance owner through exact deployed Candidate state."""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import sys
import time
import webbrowser
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, Protocol, TextIO, cast
from urllib.parse import quote, urlencode

from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
from finance_assistant_infrastructure.gcp_project import (
    CommandResult,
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
    DATABASE_PRIVILEGE_AMENDMENT_RESULT_RELATIVE_PATH,
    DEFAULT_OPERATOR_RECORDS_ROOT,
    MIGRATION_READBACK_RELATIVE_PATH,
    OWNER_BOOTSTRAP_RELATIVE_PATH,
    PLATFORM_BUNDLE_RELATIVE_PATH,
    OperatorRecordError,
    OperatorRecordStore,
    OwnerBootstrapRecord,
    file_digest,
    read_private_json,
)

_JOB_NAME = "aifa-staging-bootstrap-owner"
_SECRET_ID = "finance-staging-owner-bootstrap-challenge"
_BOOTSTRAP_ROUTE_SUFFIX = "/api/v1/identity/bootstrap-owner"
_ARMED_MARKER = "FINANCE_OWNER_BOOTSTRAP_ARMED"
_RESULT_PREFIX = "FINANCE_OWNER_BOOTSTRAP_RESULT "
_EXECUTION_PATTERN = re.compile(r"^aifa-staging-bootstrap-owner-[a-z0-9-]{1,40}$")
_PRINCIPAL_PATTERN = re.compile(r"^principal-[0-9a-f]{64}$")


class OwnerBootstrapOperatorError(RuntimeError):
    """Raised when deployed owner bootstrap cannot be proven safely."""


class OwnerBootstrapCommandRunner(Protocol):
    """Secret-aware gcloud seam used by one owner-bootstrap transaction."""

    def run(self, arguments: Sequence[str]) -> CommandResult:
        """Run one bounded non-secret provider command."""

        ...

    def run_with_input(self, arguments: Sequence[str], input_text: str) -> CommandResult:
        """Run one provider command with an ephemeral stdin value."""

        ...


@dataclass(frozen=True, slots=True)
class OwnerBootstrapExecutionResult:
    """Created or replayed immutable owner-bootstrap evidence."""

    status: Literal["created", "unchanged"]
    record: OwnerBootstrapRecord


def _require_database_privilege_prerequisite(
    store: OperatorRecordStore,
    directory: Path,
) -> None:
    """Accept a current migration proof or one verified legacy amendment."""

    store.load_database_privilege_result(directory)
    store.load_database_privilege_operation(directory)
    migration = read_private_json(
        directory / MIGRATION_READBACK_RELATIVE_PATH,
        "Finance migration readback",
    )
    if migration.get("owner_bootstrap_schema_version_read_granted") is True:
        return
    amendment_path = directory / DATABASE_PRIVILEGE_AMENDMENT_RESULT_RELATIVE_PATH
    if not amendment_path.is_file():
        raise OwnerBootstrapOperatorError(
            "legacy deployment requires its owner-bootstrap database privilege amendment; "
            "run make app-platform-owner-bootstrap-prerequisites DEPLOYMENT_ID=<id>"
        )
    store.load_database_privilege_amendment_result(directory)


def _confirm(prompt: str, diagnostics: OperatorDiagnostics) -> bool:
    """Read one approval while classifying the terminal boundary exactly once."""

    try:
        return input(prompt).strip().lower() in {"y", "yes"}
    except EOFError:
        return False
    except Exception as error:
        raise diagnostics.unexpected("read-approval", error) from error


def _open_browser(url: str, diagnostics: OperatorDiagnostics) -> bool:
    """Open the local browser and record unforeseen adapter failures at the boundary."""

    try:
        return webbrowser.open(url)
    except Exception as error:
        raise diagnostics.unexpected("open-browser", error) from error


def _provider_object(result: CommandResult, description: str) -> Mapping[str, Any]:
    if result.returncode != 0:
        raise OwnerBootstrapOperatorError(f"{description} failed")
    try:
        document = json.loads(result.stdout)
    except (UnicodeError, json.JSONDecodeError) as error:
        raise OwnerBootstrapOperatorError(f"{description} is invalid") from error
    if not isinstance(document, Mapping):
        raise OwnerBootstrapOperatorError(f"{description} is invalid")
    return cast(Mapping[str, Any], document)


def _provider_array(result: CommandResult, description: str) -> list[Any]:
    if result.returncode != 0:
        raise OwnerBootstrapOperatorError(f"{description} failed")
    try:
        document = json.loads(result.stdout)
    except (UnicodeError, json.JSONDecodeError) as error:
        raise OwnerBootstrapOperatorError(f"{description} is invalid") from error
    if not isinstance(document, list):
        raise OwnerBootstrapOperatorError(f"{description} is invalid")
    return document


def _find_operator_container(document: Mapping[str, Any]) -> Mapping[str, Any]:
    pending: list[Any] = [document]
    matches: list[Mapping[str, Any]] = []
    while pending:
        value = pending.pop()
        if isinstance(value, Mapping):
            if value.get("name") == "operator" and isinstance(value.get("image"), str):
                matches.append(cast(Mapping[str, Any], value))
            pending.extend(value.values())
        elif isinstance(value, list):
            pending.extend(value)
    if len(matches) != 1:
        raise OwnerBootstrapOperatorError("owner-bootstrap job container readback is invalid")
    return matches[0]


def _job_service_account_readbacks(document: Mapping[str, Any]) -> tuple[object, ...]:
    """Return every identity exposed by supported Cloud Run job readback shapes."""

    identities: list[object] = []
    template = document.get("template")
    api_task_template = template.get("template") if isinstance(template, Mapping) else None
    if isinstance(api_task_template, Mapping) and "serviceAccount" in api_task_template:
        identities.append(api_task_template["serviceAccount"])

    specification = document.get("spec")
    job_template = specification.get("template") if isinstance(specification, Mapping) else None
    execution_specification = (
        job_template.get("spec") if isinstance(job_template, Mapping) else None
    )
    task_template = (
        execution_specification.get("template")
        if isinstance(execution_specification, Mapping)
        else None
    )
    task_specification = task_template.get("spec") if isinstance(task_template, Mapping) else None
    if isinstance(task_specification, Mapping) and "serviceAccountName" in task_specification:
        identities.append(task_specification["serviceAccountName"])
    return tuple(identities)


def validate_job_readback(
    document: Mapping[str, Any],
    *,
    expected_project_id: str,
    expected_image: str,
    expected_bundle_digest: str,
) -> None:
    """Require the exact image, command, digest, and secret reference before execution."""

    name = document.get("name")
    metadata = document.get("metadata")
    metadata_name = metadata.get("name") if isinstance(metadata, Mapping) else None
    if name not in {_JOB_NAME, None} and not str(name).endswith(f"/jobs/{_JOB_NAME}"):
        raise OwnerBootstrapOperatorError("owner-bootstrap job readback identifies another job")
    if name is None and metadata_name != _JOB_NAME:
        raise OwnerBootstrapOperatorError("owner-bootstrap job readback identifies another job")
    expected_identity = f"finance-owner-bootstrap@{expected_project_id}.iam.gserviceaccount.com"
    observed_identities = _job_service_account_readbacks(document)
    if not observed_identities or any(
        identity != expected_identity for identity in observed_identities
    ):
        raise OwnerBootstrapOperatorError("owner-bootstrap job identity is invalid")
    container = _find_operator_container(document)
    if container.get("image") != expected_image:
        raise OwnerBootstrapOperatorError("owner-bootstrap job image differs from the transaction")
    if container.get("command") != ["python"] or container.get("args") != [
        "-m",
        "ai_finance_assistant.identity.operator",
        "deployed-bootstrap-owner",
    ]:
        raise OwnerBootstrapOperatorError("owner-bootstrap job command is invalid")
    environment = container.get("env")
    if not isinstance(environment, list):
        raise OwnerBootstrapOperatorError("owner-bootstrap job environment is invalid")
    entries = {
        str(item.get("name")): item
        for item in environment
        if isinstance(item, Mapping) and isinstance(item.get("name"), str)
    }
    digest = entries.get("AIFA_APP_PLATFORM_INTEGRATION_BUNDLE_DIGEST")
    challenge = entries.get("AIFA_OWNER_BOOTSTRAP_CHALLENGE_SECRET_RESOURCE")
    if not isinstance(digest, Mapping) or digest.get("value") != expected_bundle_digest:
        raise OwnerBootstrapOperatorError("owner-bootstrap job bundle digest is invalid")
    expected_resource = f"projects/{expected_project_id}/secrets/{_SECRET_ID}/versions/latest"
    if (
        not isinstance(challenge, Mapping)
        or challenge.get("value") != expected_resource
        or "valueSource" in challenge
        or "value_source" in challenge
    ):
        raise OwnerBootstrapOperatorError("owner-bootstrap challenge resource is invalid")


def _foundation_job(directory: Path, expected_bundle_digest: str) -> str:
    document = read_private_json(
        directory / "terraform/foundation/output.json",
        "foundation Terraform output",
    )
    entry = document.get("foundation")
    if not isinstance(entry, Mapping) or entry.get("sensitive") is not False:
        raise OwnerBootstrapOperatorError("foundation Terraform output is invalid")
    value = entry.get("value")
    managed = value.get("managed_state") if isinstance(value, Mapping) else None
    jobs = managed.get("operator_jobs") if isinstance(managed, Mapping) else None
    if (
        not isinstance(value, Mapping)
        or value.get("integration_bundle_digest") != expected_bundle_digest
        or not isinstance(jobs, Mapping)
        or jobs.get("owner_bootstrap") != _JOB_NAME
    ):
        raise OwnerBootstrapOperatorError("foundation has no exact owner-bootstrap job")
    return _JOB_NAME


def _execution_name(document: Mapping[str, Any]) -> str:
    name = document.get("name")
    metadata = document.get("metadata")
    if not isinstance(name, str) and isinstance(metadata, Mapping):
        name = metadata.get("name")
    if not isinstance(name, str):
        raise OwnerBootstrapOperatorError("owner-bootstrap execution readback is invalid")
    short = name.rsplit("/", 1)[-1]
    if _EXECUTION_PATTERN.fullmatch(short) is None:
        raise OwnerBootstrapOperatorError("owner-bootstrap execution readback is invalid")
    return short


def _execution_completed(document: Mapping[str, Any]) -> bool:
    status = document.get("status")
    if not isinstance(status, Mapping):
        raise OwnerBootstrapOperatorError("owner-bootstrap execution status is invalid")
    conditions = status.get("conditions")
    if not isinstance(conditions, list):
        raise OwnerBootstrapOperatorError("owner-bootstrap execution status is invalid")
    completed = [
        item for item in conditions if isinstance(item, Mapping) and item.get("type") == "Completed"
    ]
    if not completed:
        return False
    condition = completed[-1]
    failed = status.get("failedCount", status.get("failed_count", 0))
    if str(condition.get("status")).lower() != "true" or failed not in {0, None}:
        raise OwnerBootstrapOperatorError("owner-bootstrap execution failed")
    return True


def _log_messages(entries: Sequence[Any]) -> tuple[str, ...]:
    messages: list[str] = []
    for entry in entries:
        if not isinstance(entry, Mapping):
            raise OwnerBootstrapOperatorError("owner-bootstrap log readback is invalid")
        payload = entry.get("textPayload")
        if isinstance(payload, str):
            messages.append(payload.strip())
            continue
        structured = entry.get("jsonPayload")
        message = structured.get("message") if isinstance(structured, Mapping) else None
        if isinstance(message, str):
            messages.append(message.strip())
    return tuple(messages)


def _read_execution_logs(
    runner: OwnerBootstrapCommandRunner,
    *,
    project_id: str,
    execution: str,
) -> tuple[str, ...]:
    provider_filter = (
        'resource.type="cloud_run_job" '
        f'AND resource.labels.job_name="{_JOB_NAME}" '
        f'AND labels."run.googleapis.com/execution_name"="{execution}"'
    )
    result = runner.run(
        [
            "logging",
            "read",
            provider_filter,
            f"--project={project_id}",
            "--order=desc",
            "--limit=100",
            "--format=json",
        ]
    )
    return _log_messages(_provider_array(result, "owner-bootstrap log readback"))


def _parse_result(messages: Sequence[str]) -> Mapping[str, Any] | None:
    results = [
        message.removeprefix(_RESULT_PREFIX)
        for message in messages
        if message.startswith(_RESULT_PREFIX)
    ]
    if not results:
        return None
    if len(results) != 1:
        raise OwnerBootstrapOperatorError("owner-bootstrap result readback is ambiguous")
    try:
        document = json.loads(results[0])
    except json.JSONDecodeError as error:
        raise OwnerBootstrapOperatorError("owner-bootstrap result readback is invalid") from error
    if not isinstance(document, Mapping):
        raise OwnerBootstrapOperatorError("owner-bootstrap result readback is invalid")
    return cast(Mapping[str, Any], document)


def _secret_version(document: Mapping[str, Any]) -> tuple[str, str]:
    name = document.get("name")
    if not isinstance(name, str):
        raise OwnerBootstrapOperatorError("owner-bootstrap challenge version is invalid")
    matched = re.fullmatch(
        rf"projects/[A-Za-z0-9-]+/secrets/{_SECRET_ID}/versions/([1-9][0-9]*)",
        name,
    )
    if matched is None or document.get("state") not in {None, "ENABLED"}:
        raise OwnerBootstrapOperatorError("owner-bootstrap challenge version is invalid")
    return name, matched.group(1)


def _require_no_enabled_challenge_version(
    runner: OwnerBootstrapCommandRunner,
    *,
    project_id: str,
) -> None:
    versions = _provider_array(
        runner.run(
            [
                "secrets",
                "versions",
                "list",
                _SECRET_ID,
                f"--project={project_id}",
                "--filter=state=ENABLED",
                "--format=json",
            ]
        ),
        "owner-bootstrap challenge version readback",
    )
    if versions:
        raise OwnerBootstrapOperatorError(
            "owner-bootstrap challenge secret has an enabled residual version"
        )


def _destroy_secret_version(
    runner: OwnerBootstrapCommandRunner,
    *,
    project_id: str,
    version: str,
) -> None:
    document = _provider_object(
        runner.run(
            [
                "secrets",
                "versions",
                "destroy",
                version,
                f"--secret={_SECRET_ID}",
                f"--project={project_id}",
                "--format=json",
            ]
        ),
        "owner-bootstrap challenge cleanup",
    )
    if document.get("state") != "DESTROYED":
        raise OwnerBootstrapOperatorError("owner-bootstrap challenge cleanup was not verified")


def _bootstrap_url(bundle: Mapping[str, Any], challenge: str) -> str:
    endpoints = bundle.get("endpoints")
    origin = endpoints.get("external_origin") if isinstance(endpoints, Mapping) else None
    route = bundle.get("route_intent")
    if origin != "https://apps-staging.comfforts.com" or route != "/finance_assistant":
        raise OwnerBootstrapOperatorError("Platform Integration Bundle route is invalid")
    return_to = f"{route}{_BOOTSTRAP_ROUTE_SUFFIX}?{urlencode({'bootstrap_token': challenge})}"
    return f"{origin}/_platform/logout?return_to={quote(return_to, safe='')}"


def execute_owner_bootstrap(
    *,
    store: OperatorRecordStore,
    deployment_id: str,
    runner: OwnerBootstrapCommandRunner,
    confirm: Callable[[str], bool],
    open_browser: Callable[[str], bool] = webbrowser.open,
    challenge_factory: Callable[[], str] = lambda: secrets.token_urlsafe(32),
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    output: TextIO = sys.stderr,
) -> OwnerBootstrapExecutionResult:
    """Run or replay the exact Candidate owner bootstrap as one operator transaction."""

    directory = store.find_deployment(deployment_id)
    intent = store.load_intent(directory)
    if intent.qualification_kind != "candidate":
        raise OwnerBootstrapOperatorError("owner bootstrap requires a Candidate transaction")
    existing_path = directory / OWNER_BOOTSTRAP_RELATIVE_PATH
    if existing_path.is_file():
        return OwnerBootstrapExecutionResult("unchanged", store.load_owner_bootstrap(directory))
    _require_database_privilege_prerequisite(store, directory)
    integration = store.load_platform_integration(directory)
    images = store.load_image_publication(directory)
    job = _foundation_job(directory, integration.integration_bundle_digest)
    bundle = read_private_json(
        directory / PLATFORM_BUNDLE_RELATIVE_PATH, "Platform Integration Bundle"
    )
    account = runner.run(["auth", "list", "--filter=status:ACTIVE", "--format=value(account)"])
    if account.returncode != 0 or account.stdout.strip() != intent.authenticated_gcloud_account:
        raise OwnerBootstrapOperatorError("active gcloud account differs from Deployment Intent")
    job_document = _provider_object(
        runner.run(
            [
                "run",
                "jobs",
                "describe",
                job,
                f"--project={intent.project_id}",
                f"--region={images.region}",
                "--format=json",
            ]
        ),
        "owner-bootstrap job readback",
    )
    validate_job_readback(
        job_document,
        expected_project_id=intent.project_id,
        expected_image=images.backend_image,
        expected_bundle_digest=integration.integration_bundle_digest,
    )
    print("FINANCE OWNER BOOTSTRAP", file=output)
    print(f"Deployment: {intent.deployment_id}", file=output)
    print(f"Source revision: {intent.application_source_revision}", file=output)
    print(f"Project: {intent.project_id} ({intent.project_number})", file=output)
    print(f"Job: {job}", file=output)
    print(
        "Temporary owner-bootstrap challenge: Secret Manager version destroyed before login.",
        file=output,
    )
    print("The browser login will atomically create the first Finance owner.", file=output)
    if not confirm("Arm the deployed owner bootstrap and open Platform login? [y/N] "):
        raise OwnerBootstrapOperatorError("owner bootstrap was not approved")
    challenge = challenge_factory()
    if re.fullmatch(r"[A-Za-z0-9._~-]{32,512}", challenge) is None:
        raise OwnerBootstrapOperatorError("generated owner-bootstrap challenge is invalid")
    version: str | None = None
    version_destroyed = False
    execution = ""
    result_document: Mapping[str, Any] | None = None
    try:
        print("Checking for residual owner-bootstrap challenge versions...", file=output)
        _require_no_enabled_challenge_version(runner, project_id=intent.project_id)
        print("Creating the temporary owner-bootstrap challenge version...", file=output)
        secret_document = _provider_object(
            runner.run_with_input(
                [
                    "secrets",
                    "versions",
                    "add",
                    _SECRET_ID,
                    f"--project={intent.project_id}",
                    "--data-file=-",
                    "--format=json",
                ],
                challenge,
            ),
            "owner-bootstrap challenge creation",
        )
        _, version = _secret_version(secret_document)
        print("Starting the deployed owner-bootstrap job...", file=output)
        execution_document = _provider_object(
            runner.run(
                [
                    "run",
                    "jobs",
                    "execute",
                    job,
                    f"--project={intent.project_id}",
                    f"--region={images.region}",
                    "--format=json",
                ]
            ),
            "owner-bootstrap execution start",
        )
        execution = _execution_name(execution_document)
        print(f"Waiting for owner-bootstrap job {execution} to arm...", file=output)
        for _ in range(60):
            messages = _read_execution_logs(
                runner,
                project_id=intent.project_id,
                execution=execution,
            )
            result_document = _parse_result(messages)
            if result_document is not None or _ARMED_MARKER in messages:
                break
            status = _provider_object(
                runner.run(
                    [
                        "run",
                        "jobs",
                        "executions",
                        "describe",
                        execution,
                        f"--project={intent.project_id}",
                        f"--region={images.region}",
                        "--format=json",
                    ]
                ),
                "owner-bootstrap execution status",
            )
            if _execution_completed(status):
                raise OwnerBootstrapOperatorError(
                    "owner-bootstrap execution completed without an armed marker or result"
                )
            sleep(1.0)
        else:
            raise OwnerBootstrapOperatorError("deployed owner-bootstrap arm was not observed")
        _destroy_secret_version(
            runner,
            project_id=intent.project_id,
            version=version,
        )
        version_destroyed = True
        if result_document is None:
            print("Owner-bootstrap job armed; temporary challenge version destroyed.", file=output)
            print("Opening the App Platform logout/login journey...", file=output)
            if not open_browser(_bootstrap_url(bundle, challenge)):
                raise OwnerBootstrapOperatorError("owner-bootstrap browser could not be opened")
            print("Waiting for the authenticated owner-bootstrap result...", file=output)
            for _ in range(600):
                status = _provider_object(
                    runner.run(
                        [
                            "run",
                            "jobs",
                            "executions",
                            "describe",
                            execution,
                            f"--project={intent.project_id}",
                            f"--region={images.region}",
                            "--format=json",
                        ]
                    ),
                    "owner-bootstrap execution status",
                )
                if _execution_completed(status):
                    break
                sleep(1.0)
            else:
                raise OwnerBootstrapOperatorError("owner-bootstrap execution timed out")
            result_document = _parse_result(
                _read_execution_logs(
                    runner,
                    project_id=intent.project_id,
                    execution=execution,
                )
            )
            if result_document is None:
                raise OwnerBootstrapOperatorError("owner-bootstrap result is unavailable")
    finally:
        if version is not None and not version_destroyed:
            _destroy_secret_version(runner, project_id=intent.project_id, version=version)
    assert result_document is not None
    consumed_at = result_document.get("consumed_at")
    principal_id = result_document.get("principal_id")
    if (
        result_document.get("backend") != "postgres"
        or result_document.get("bootstrap") != "consumed"
        or result_document.get("bootstrap_method") != "app_platform_authenticated_login"
        or result_document.get("platform_integration_bundle_digest")
        != integration.integration_bundle_digest
        or result_document.get("identity_contract_version") != 2
        or result_document.get("role") != "owner"
        or result_document.get("status") != "active"
        or not isinstance(result_document.get("display_email_present"), bool)
        or not isinstance(consumed_at, str)
        or not isinstance(principal_id, str)
        or _PRINCIPAL_PATTERN.fullmatch(principal_id) is None
    ):
        raise OwnerBootstrapOperatorError("owner-bootstrap bounded result is invalid")
    try:
        consumed = datetime.fromisoformat(consumed_at)
    except ValueError as error:
        raise OwnerBootstrapOperatorError("owner-bootstrap consumed time is invalid") from error
    if consumed.tzinfo is None or consumed.utcoffset() is None:
        raise OwnerBootstrapOperatorError("owner-bootstrap consumed time is invalid")
    observed_at = clock()
    if observed_at.tzinfo is None or observed_at.utcoffset() is None:
        raise OwnerBootstrapOperatorError("owner-bootstrap observation time is invalid")
    record = OwnerBootstrapRecord(
        deployment_id=intent.deployment_id,
        intent_digest=document_digest(intent),
        application_source_revision=intent.application_source_revision,
        project_id=intent.project_id,
        region=images.region,
        integration_bundle_digest=integration.integration_bundle_digest,
        foundation_output_digest=file_digest(
            directory / "terraform/foundation/output.json",
            "foundation Terraform output",
        ),
        execution_name=execution,
        principal_id=principal_id,
        display_email_present=cast(bool, result_document["display_email_present"]),
        consumed_at=consumed,
        observed_at=observed_at,
        challenge_secret_version_destroyed=True,
    )
    store.write_owner_bootstrap(directory, record)
    return OwnerBootstrapExecutionResult("created", record)


def main(arguments: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deployment-id", required=True)
    parser.add_argument("--operator-records", type=Path, default=DEFAULT_OPERATOR_RECORDS_ROOT)
    parser.add_argument("--debug", action="store_true")
    selected = parser.parse_args(arguments)
    diagnostics = OperatorDiagnostics(
        "owner-bootstrap",
        debug=debug_enabled(selected.debug, os.environ),
    )
    try:
        result = execute_owner_bootstrap(
            store=OperatorRecordStore(selected.operator_records),
            deployment_id=selected.deployment_id,
            runner=GcloudCommandRunner(diagnostics=diagnostics),
            confirm=lambda prompt: _confirm(prompt, diagnostics),
            open_browser=lambda url: _open_browser(url, diagnostics),
        )
    except UnexpectedInfrastructureError as error:
        print(f"Finance owner bootstrap failed: {error}", file=sys.stderr)
        return 3
    except (
        OperatorDiagnosticsError,
        OperatorRecordError,
        OwnerBootstrapOperatorError,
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
                "deployment_id": result.record.deployment_id,
                "execution_name": result.record.execution_name,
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
