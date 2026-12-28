"""Reuse or migrate the Finance schema and bind exact Cloud Run evidence."""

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
    read_approval,
)
from finance_assistant_infrastructure.operator_records import (
    DATABASE_PRIVILEGE_RESULT_RELATIVE_PATH,
    DEFAULT_OPERATOR_RECORDS_ROOT,
    LEGACY_MIGRATION_READBACK_RELATIVE_PATH,
    MIGRATION_READBACK_RELATIVE_PATH,
    MigrationAttemptRecord,
    OperatorRecordError,
    OperatorRecordStore,
    read_private_json,
)

FINANCE_SCHEMA_CONTRACT_DIGEST = (
    "sha256:f55a464b2bfed69926dceacd88f40e00f0f2dd6067688c64053a8a34f6314c3a"
)
FINANCE_SCHEMA_VERSION = 6
PERSISTENCE_MODULE = "ai_finance_assistant.persistence.cli"
MIGRATION_ARGUMENTS = ("-m", PERSISTENCE_MODULE, "migrate")
SCHEMA_VERIFICATION_ARGUMENTS = ("-m", PERSISTENCE_MODULE, "verify")


class MigrationOperatorError(RuntimeError):
    """Expected refusal when exact schema migration or verified reuse cannot be proven."""


@dataclass(frozen=True, slots=True)
class MigrationFailureDetail:
    """Bounded non-sensitive failure facts from one exact execution and its tasks."""

    reason: str
    message: Literal["migration task failed"]
    task_exit_codes: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class ReusableMigration:
    """Compatible prior schema evidence offered for current-image verification.

    The object contains only the source transaction ID, canonical readback digest, successful
    execution name, and observation time. Discovery already proved the same Finance project,
    region, Cloud SQL instance/database identity, required schema version, and successful status.
    It does not assert that the database is still current; the approved read-only verification
    execution is the fresh authority for that fact.
    """

    deployment_id: str
    readback_digest: str
    execution_name: str
    observed_at: datetime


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
    result_mode: Literal["migrated", "reused"] = "migrated",
    reused_from: ReusableMigration | None = None,
) -> FinanceMigrationReadback:
    """Create closed v2 evidence for one migration or verified schema reuse.

    All deployment, image, privilege, job, and execution inputs are persisted exactly as supplied.
    ``reused_from`` is mandatory only for ``reused`` and is reduced to its transaction ID and
    canonical digest. The function performs no file or provider access and lets the shared closed
    model reject mixed migration/reuse inputs.
    """

    return FinanceMigrationReadback(
        contract_version=2,
        document_kind="finance-migration-readback",
        project_id=project_id,
        project_number=project_number,
        region=region,
        deployment_stage=deployment_stage,
        application_source_revision=source_revision,
        backend_image=backend_image,
        database_privilege_result_digest=privilege_result_digest,
        schema_contract_digest=FINANCE_SCHEMA_CONTRACT_DIGEST,
        job_name=job,
        execution_name=execution,
        result_mode=result_mode,
        reused_from_deployment_id=(reused_from.deployment_id if reused_from else None),
        reused_from_readback_digest=(reused_from.readback_digest if reused_from else None),
        schema_version=FINANCE_SCHEMA_VERSION,
        status="succeeded",
        observed_at=observed_at,
    )


def _foundation_value(deployment_directory: Path) -> Mapping[str, Any]:
    """Read one transaction's owner-private non-secret foundation output value.

    The exact canonical output path is read through the shared private-record boundary. The
    function returns only the non-sensitive ``foundation.value`` mapping and rejects a missing,
    sensitive, malformed, or non-mapping result. It performs no provider access or mutation.
    """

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
    """Return the one allowed migration job from validated foundation output.

    ``value`` is the non-secret foundation mapping. The function accepts only the fixed staging
    migration job, performs no external access, and raises ``MigrationOperatorError`` when the
    managed-state interface is absent or disagrees.
    """

    managed_state = value.get("managed_state")
    if not isinstance(managed_state, Mapping):
        raise MigrationOperatorError("foundation output has no managed-state interface")
    jobs = managed_state.get("operator_jobs")
    if not isinstance(jobs, Mapping) or jobs.get("migration") != "aifa-staging-migrate":
        raise MigrationOperatorError("foundation output has no exact migration job")
    return "aifa-staging-migrate"


def _database_identity(value: Mapping[str, Any]) -> tuple[str, str]:
    """Extract the stable Cloud SQL instance and database names from foundation output.

    The returned pair identifies the durable database whose schema may be reused. Empty,
    non-string, or absent managed-state values are rejected. No connection, schema read, provider
    access, or mutation occurs.
    """

    managed_state = value.get("managed_state")
    if not isinstance(managed_state, Mapping):
        raise MigrationOperatorError("foundation output has no managed-state interface")
    instance = managed_state.get("instance_connection_name")
    database = managed_state.get("database_name")
    if (
        not isinstance(instance, str)
        or not instance
        or not isinstance(database, str)
        or not database
    ):
        raise MigrationOperatorError("foundation output has no exact database identity")
    return instance, database


def discover_reusable_migration(
    *,
    store: OperatorRecordStore,
    current_directory: Path,
    project_id: str,
    project_number: str,
    region: str,
    database_identity: tuple[str, str],
) -> ReusableMigration | None:
    """Find the newest compatible prior successful schema readback.

    Discovery inspects only canonical owner-private staging transactions beneath ``store.root``
    and accepts v1 historical migration records or v2 records bound to the current schema
    contract. Each candidate must bind the same project, project number, region, successful schema
    version, fixed migration job, and exact Cloud SQL instance/database identity. The current
    transaction is excluded. Malformed or incomplete historical transactions are not reuse proof
    and are skipped without reflecting their paths or content. The newest embedded ``observed_at``
    wins deterministically; filesystem timestamps are never authority. The result only permits a
    later prompt and fresh read-only verification—it never establishes current schema readiness or
    mutates a record/provider.
    """

    candidates: list[ReusableMigration] = []
    roots = (
        LEGACY_MIGRATION_READBACK_RELATIVE_PATH,
        MIGRATION_READBACK_RELATIVE_PATH,
    )
    for relative in roots:
        for path in sorted((store.root / "staging").glob(f"*/*/{relative.as_posix()}")):
            directory = path.parents[1]
            if directory == current_directory:
                continue
            try:
                intent = store.load_intent(directory)
                document = read_private_json(path, "prior migration readback")
                readback = FinanceMigrationReadback.model_validate(document)
                prior_identity = _database_identity(_foundation_value(directory))
            except (MigrationOperatorError, OperatorRecordError, ValidationError, ValueError):
                continue
            if readback.contract_version == 2 and (
                readback.schema_contract_digest != FINANCE_SCHEMA_CONTRACT_DIGEST
            ):
                continue
            if not all(
                (
                    intent.deployment_id == directory.name,
                    readback.project_id == project_id,
                    readback.project_number == project_number,
                    readback.region == region,
                    readback.schema_version == FINANCE_SCHEMA_VERSION,
                    readback.status == "succeeded",
                    readback.job_name == "aifa-staging-migrate",
                    prior_identity == database_identity,
                )
            ):
                continue
            candidates.append(
                ReusableMigration(
                    deployment_id=intent.deployment_id,
                    readback_digest=document_digest(document),
                    execution_name=readback.execution_name,
                    observed_at=readback.observed_at,
                )
            )
    if not candidates:
        return None
    return max(candidates, key=lambda candidate: (candidate.observed_at, candidate.deployment_id))


def _find_container(document: Mapping[str, Any], name: str) -> Mapping[str, Any]:
    """Find exactly one named image-bearing container in a provider document.

    Nested mappings/lists are traversed in memory without retaining or printing values. Missing or
    duplicate matches raise a bounded domain error. No provider, filesystem, or mutation operation
    occurs.
    """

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
    """Require the exact migration job name and transaction image before execution.

    ``document`` is one already-decoded Cloud Run job response. The pure validator accepts the
    provider's short or fully qualified name representation and requires exactly one ``operator``
    container using ``expected_image``. It returns no value and raises a bounded domain error on
    drift; it performs no provider access or mutation.
    """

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
    """Return a successful short execution name from one completed provider response.

    The pure parser accepts the provider's top-level or metadata name, requires one true Completed
    condition and no failed tasks, and exposes no provider message. Missing, running, or failed
    execution state raises a bounded domain error; no external operation occurs.
    """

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


def validate_execution_evidence(
    document: Mapping[str, Any],
    *,
    expected_execution: str,
    expected_image: str,
    result_mode: Literal["migrated", "reused"],
) -> None:
    """Validate one completed execution as migration or read-only schema verification.

    The already-decoded Cloud Run execution must identify ``expected_execution``, contain exactly
    one ``operator`` container using the current transaction image, and expose the exact
    persistence CLI arguments for ``result_mode``. ``reused`` therefore cannot be backed by a
    mutation-capable migration command, while ``migrated`` cannot be backed by the read-only probe.
    The function is pure, returns no value, and raises a bounded domain error on any drift.
    """

    if execution_name(document) != expected_execution:
        raise MigrationOperatorError("schema execution readback identifies another execution")
    container = _find_container(document, "operator")
    if container.get("image") != expected_image:
        raise MigrationOperatorError("schema execution image does not match the transaction")
    arguments = container.get("args")
    expected_arguments = (
        SCHEMA_VERIFICATION_ARGUMENTS if result_mode == "reused" else MIGRATION_ARGUMENTS
    )
    if not isinstance(arguments, list) or tuple(arguments) != expected_arguments:
        raise MigrationOperatorError("schema execution command disagrees with its result mode")


def _execution_identity(document: Mapping[str, Any]) -> str | None:
    """Return a bounded migration-job execution name or ``None`` for another resource.

    The pure parser accepts top-level or metadata names and deliberately ignores any resource whose
    short name does not carry the fixed migration-job prefix. It performs no validation of status,
    provider access, logging, or mutation.
    """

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
    """Decode one provider stdout JSON object without reflecting its content.

    ``description`` supplies only a static safe failure label. Invalid JSON or a non-object raises
    ``MigrationOperatorError`` with no provider payload. The function performs no I/O itself.
    """

    try:
        value = json.loads(result_stdout)
    except json.JSONDecodeError as error:
        raise MigrationOperatorError(f"{description} is invalid") from error
    if not isinstance(value, dict):
        raise MigrationOperatorError(f"{description} is invalid")
    return cast(dict[str, Any], value)


def _private_write(path: Path, document: Mapping[str, Any]) -> None:
    """Create one owner-private canonical migration readback without overwrite.

    The exact caller-selected transaction path is opened atomically with mode 0600, serialized as
    sorted JSON, and never replaced. Filesystem failures become a bounded domain error without the
    path or document. The function mutates only that new file and performs no provider access.
    """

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
    """Read up to 100 executions for the exact Cloud Run migration job.

    The supplied authenticated runner performs one read-only provider command scoped to project,
    region, and job. Optional diagnostics retain only bounded result metadata and response shape.
    Non-success or invalid JSON becomes a bounded domain error; raw output is neither returned on
    failure nor persisted. The function creates no execution and mutates no cloud resource.
    """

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
    """Decode one provider stdout JSON array without reflecting its content.

    Invalid JSON or a non-array raises a static bounded domain error using ``description``. The
    function has no filesystem, provider, logging, or mutation side effect.
    """

    try:
        value = json.loads(result_stdout)
    except json.JSONDecodeError as error:
        raise MigrationOperatorError(f"{description} is invalid") from error
    if not isinstance(value, list):
        raise MigrationOperatorError(f"{description} is invalid")
    return value


def _execution_document(executions: Sequence[Any], name: str) -> Mapping[str, Any]:
    """Select exactly one execution mapping by its bounded short name.

    ``executions`` is an already-decoded provider list. Missing, duplicate, or malformed matches
    raise a bounded domain error. No output is logged or persisted and no external operation occurs.
    """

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
) -> FinanceMigrationReadback:
    """Validate one immutable v2 readback against the exact current transaction.

    The closed model and all project, region, stage, source, image, privilege, job, and stable
    schema-contract bindings must agree. The function returns the validated model for provider
    execution revalidation and performs no filesystem/provider operation or mutation.
    """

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
        "schema contract": (
            readback.contract_version == 2
            and readback.schema_contract_digest == FINANCE_SCHEMA_CONTRACT_DIGEST
            and readback.result_mode in {"migrated", "reused"}
        ),
        "job": readback.job_name == job,
    }
    failures = sorted(name for name, valid in bindings.items() if not valid)
    if failures:
        raise MigrationOperatorError(
            "existing migration readback disagrees with the exact transaction"
        )
    return readback


def schema_execution_command(
    *,
    job: str,
    project_id: str,
    region: str,
    result_mode: Literal["migrated", "reused"],
) -> list[str]:
    """Build the exact non-shell gcloud execution vector for one schema outcome.

    ``migrated`` uses the immutable job's default migration command. ``reused`` overrides only the
    ``operator`` container arguments with the strict read-only persistence verifier; global flags
    precede the container selector as required by gcloud. The pure function creates no execution,
    reads no environment, and rejects neither provider state nor operator approval itself.
    """

    command = [
        "run",
        "jobs",
        "execute",
        job,
        f"--project={project_id}",
        f"--region={region}",
        "--wait",
        "--format=json",
    ]
    if result_mode == "reused":
        command.extend(
            [
                "--container=operator",
                f"--args={','.join(SCHEMA_VERIFICATION_ARGUMENTS)}",
            ]
        )
    return command


def _describe_execution(
    gcloud: GcloudCommandRunner,
    diagnostics: OperatorDiagnostics,
    *,
    execution: str,
    project_id: str,
    region: str,
    operation: str,
) -> dict[str, Any]:
    """Read and decode one exact Cloud Run execution through the shared diagnostics boundary.

    The command is read-only and scoped to the supplied execution, project, and region. Normal
    output retains no provider payload; debug mode may expose a failed provider channel through the
    runner's explicit unsanitized policy. Non-success and invalid JSON become bounded migration
    refusals. The returned mapping remains in memory and no record or cloud resource is mutated.
    """

    result = gcloud.run(
        [
            "run",
            "jobs",
            "executions",
            "describe",
            execution,
            f"--project={project_id}",
            f"--region={region}",
            "--format=json",
        ]
    )
    diagnostics.provider_result(
        operation,
        returncode=result.returncode,
        stdout=result.stdout,
        stderr=result.stderr,
    )
    if result.returncode != 0:
        raise MigrationOperatorError("schema execution readback failed")
    document = _provider_json(result.stdout, "schema execution readback")
    diagnostics.response_shape(operation, document)
    return document


def _confirm(prompt: str) -> bool:
    """Return true only for an explicit yes at one operator approval boundary.

    End-of-input and keyboard interruption are treated as a safe negative response. Other input
    failures propagate to the entry-point diagnostic boundary. The function performs no provider,
    filesystem, or record mutation.
    """

    try:
        return read_approval(prompt).strip().lower() in {"y", "yes"}
    except (EOFError, KeyboardInterrupt):
        return False


def main(arguments: Sequence[str] | None = None) -> int:
    """Reuse or migrate one exact database schema with explicit operator approvals.

    The entry point loads one immutable deployment transaction, validates the current migration
    job/image and database-privilege evidence, and revalidates an existing v2 result idempotently.
    For a new result it may discover compatible prior evidence for the same Cloud SQL database,
    separately approve and execute the current image's read-only schema verifier, show that fresh
    result, and ask whether to reuse it. Otherwise it offers the existing mutation-capable
    migration execution. Exactly one owner-private v2 readback is created on success. Expected
    refusals return 2; unexpected infrastructure failures are recorded once and return 1. The
    command never reads database values, provider logs, credentials, or secret payloads.
    """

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
        database_identity = _database_identity(foundation)
        images = store.load_image_publication(directory)
        if not (directory / DATABASE_PRIVILEGE_RESULT_RELATIVE_PATH).exists():
            raise MigrationOperatorError("database privilege initialization is required")
        privilege_result = store.load_database_privilege_result(directory)
        privilege_result_digest = document_digest(privilege_result)
        gcloud = GcloudCommandRunner(diagnostics=diagnostics)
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
            readback = _validate_existing_readback(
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
            observed_execution = readback.execution_name
            provider_execution_document = _describe_execution(
                gcloud,
                diagnostics,
                execution=observed_execution,
                project_id=intent.project_id,
                region=images.region,
                operation="read-existing-schema-execution",
            )
            existing_result_mode = cast(Literal["migrated", "reused"], readback.result_mode)
            validate_execution_evidence(
                provider_execution_document,
                expected_execution=observed_execution,
                expected_image=images.backend_image,
                result_mode=existing_result_mode,
            )
            print(
                json.dumps(
                    {
                        "deployment_id": intent.deployment_id,
                        "execution_name": observed_execution,
                        "operation": "database-migration",
                        "outcome": "unchanged",
                        "result_mode": existing_result_mode,
                        "schema_version": FINANCE_SCHEMA_VERSION,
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
        print("FINANCE DATABASE SCHEMA", file=sys.stderr)
        print(f"Project: {intent.project_id} ({intent.project_number})", file=sys.stderr)
        print(f"Region: {images.region}", file=sys.stderr)
        print(f"Job: {job}", file=sys.stderr)
        print(f"Backend image: {images.backend_image}", file=sys.stderr)
        print(f"Database privilege evidence: {privilege_result_digest}", file=sys.stderr)
        print(f"Required schema contract: {FINANCE_SCHEMA_CONTRACT_DIGEST}", file=sys.stderr)
        reusable = discover_reusable_migration(
            store=store,
            current_directory=directory,
            project_id=intent.project_id,
            project_number=intent.project_number,
            region=images.region,
            database_identity=database_identity,
        )
        result_mode: Literal["migrated", "reused"] = "migrated"
        reused_from: ReusableMigration | None = None
        observed_execution = ""
        if reusable is not None:
            print("Compatible prior schema evidence is available.", file=sys.stderr)
            print(f"Source deployment: {reusable.deployment_id}", file=sys.stderr)
            print(f"Schema version: {FINANCE_SCHEMA_VERSION}", file=sys.stderr)
            if _confirm(
                "Run a read-only current-image schema verification for possible reuse? [y/N] "
            ):
                diagnostics.phase(
                    "verify-schema-reuse",
                    "running the approved read-only current-image schema verification",
                )
                phase = "verify-schema-reuse"
                verification = gcloud.run(
                    schema_execution_command(
                        job=job,
                        project_id=intent.project_id,
                        region=images.region,
                        result_mode="reused",
                    )
                )
                diagnostics.provider_result(
                    "execute-schema-verification",
                    returncode=verification.returncode,
                    stdout=verification.stdout,
                    stderr=verification.stderr,
                )
                if verification.returncode != 0:
                    raise MigrationOperatorError(
                        "read-only schema reuse verification failed; migration was not executed"
                    )
                verification_document = _provider_json(
                    verification.stdout,
                    "schema verification execution readback",
                )
                diagnostics.response_shape(
                    "execute-schema-verification",
                    verification_document,
                )
                observed_verification = execution_name(verification_document)
                described_verification = _describe_execution(
                    gcloud,
                    diagnostics,
                    execution=observed_verification,
                    project_id=intent.project_id,
                    region=images.region,
                    operation="read-schema-verification",
                )
                validate_execution_evidence(
                    described_verification,
                    expected_execution=observed_verification,
                    expected_image=images.backend_image,
                    result_mode="reused",
                )
                print("READ-ONLY SCHEMA VERIFICATION SUCCEEDED", file=sys.stderr)
                print(f"Execution: {observed_verification}", file=sys.stderr)
                print(f"Verified schema version: {FINANCE_SCHEMA_VERSION}", file=sys.stderr)
                print(f"Source deployment: {reusable.deployment_id}", file=sys.stderr)
                if _confirm("Reuse this verified Finance schema without running migration? [y/N] "):
                    result_mode = "reused"
                    reused_from = reusable
                    observed_execution = observed_verification
                else:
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
        else:
            print("No compatible prior schema evidence is available.", file=sys.stderr)
        if result_mode == "migrated":
            print(
                "The migration job will advance the Finance database to schema version 6 "
                "only if needed.",
                file=sys.stderr,
            )
            if not _confirm("Execute this exact migration job? [y/N] "):
                raise MigrationOperatorError("schema reuse or migration was not approved")
            diagnostics.phase("execute-migration", "running the approved exact migration job")
            phase = "execute-migration"
            execution = gcloud.run(
                schema_execution_command(
                    job=job,
                    project_id=intent.project_id,
                    region=images.region,
                    result_mode="migrated",
                )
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
                detail = failure_detail(failed_document, task_documents)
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
            described_migration = _describe_execution(
                gcloud,
                diagnostics,
                execution=observed_execution,
                project_id=intent.project_id,
                region=images.region,
                operation="read-successful-migration",
            )
            validate_execution_evidence(
                described_migration,
                expected_execution=observed_execution,
                expected_image=images.backend_image,
                result_mode="migrated",
            )
        diagnostics.phase("write-readback", "recording immutable successful schema evidence")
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
            result_mode=result_mode,
            reused_from=reused_from,
        )
        _private_write(readback_path, readback.model_dump(mode="json", exclude_none=True))
    except UnexpectedInfrastructureError as error:
        print(str(error), file=sys.stderr)
        return 1
    except (
        MigrationOperatorError,
        OperatorDiagnosticsError,
        OperatorRecordError,
        ProjectOperationError,
    ) as error:
        diagnostics.failure(phase, error)
        print(f"Finance migration refused during {phase}: {error}", file=sys.stderr)
        return 2
    except Exception as error:
        unexpected = diagnostics.unexpected("entry-point", error)
        print(str(unexpected), file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "deployment_id": intent.deployment_id,
                "execution_name": observed_execution,
                "operation": "database-migration",
                "result_mode": result_mode,
                "schema_version": FINANCE_SCHEMA_VERSION,
                "status": "succeeded",
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
