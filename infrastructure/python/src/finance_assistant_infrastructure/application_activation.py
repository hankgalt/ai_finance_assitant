"""Verify and record one registered, target-validated Finance Candidate or Release activation."""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import stat
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import ValidationError

from finance_assistant_infrastructure.attachments import FinanceAttachmentReadback
from finance_assistant_infrastructure.deployment_profile import ApplicationActivationRecord
from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
from finance_assistant_infrastructure.integration_input import document_digest
from finance_assistant_infrastructure.operator_diagnostics import (
    OperatorDiagnostics,
    OperatorDiagnosticsError,
    debug_enabled,
)
from finance_assistant_infrastructure.operator_records import (
    ATTACHMENT_READBACK_RELATIVE_PATH,
    DEFAULT_OPERATOR_RECORDS_ROOT,
    OperatorRecordError,
    OperatorRecordStore,
    file_digest,
)
from finance_assistant_infrastructure.registration_verification import (
    RegistrationVerification,
    RegistrationVerificationError,
    verify_platform_registration,
)

APPLICATION_ACTIVATION_RELATIVE_PATH = Path("records/application-activation.v1.json")
_MAXIMUM_RECORD_BYTES = 1024 * 1024


class ApplicationActivationError(RuntimeError):
    """Raised when local and Platform evidence cannot prove one successful activation."""


@dataclass(frozen=True, slots=True)
class ApplicationActivationResult:
    """Bounded outcome for one created or exactly reused activation record."""

    record: ApplicationActivationRecord
    status: Literal["created", "unchanged"]


def _load_existing_record(
    path: Path,
    diagnostics: OperatorDiagnostics,
) -> ApplicationActivationRecord:
    """Read one bounded owner-private activation record at its filesystem boundary.

    The function accepts only a regular non-symlink file no larger than one MiB with no group or
    other permission bits. Missing, unreadable, malformed, or contract-invalid content is an
    expected activation refusal. An unforeseen filesystem/parser exception is recorded exactly
    once and raised as the canonical unexpected infrastructure error. No path or content is
    reflected in normal diagnostics.
    """

    try:
        if path.is_symlink():
            raise ApplicationActivationError("application activation record is not owner-private")
        metadata = path.stat()
        if (
            not stat.S_ISREG(metadata.st_mode)
            or metadata.st_size > _MAXIMUM_RECORD_BYTES
            or metadata.st_mode & 0o077
        ):
            raise ApplicationActivationError("application activation record is not owner-private")
        value = json.loads(path.read_text(encoding="utf-8"))
    except ApplicationActivationError:
        raise
    except (FileNotFoundError, PermissionError, UnicodeError, json.JSONDecodeError) as error:
        raise ApplicationActivationError(
            "application activation record is unavailable or invalid"
        ) from error
    except OSError as error:
        raise ApplicationActivationError(
            "application activation record could not be read"
        ) from error
    except Exception as error:
        raise diagnostics.unexpected("read-activation-record", error) from error
    if not isinstance(value, dict):
        raise ApplicationActivationError("application activation record must be one JSON object")
    try:
        return ApplicationActivationRecord.model_validate(value)
    except ValidationError as error:
        raise ApplicationActivationError("application activation record is invalid") from error


def _write_record(
    path: Path,
    record: ApplicationActivationRecord,
    diagnostics: OperatorDiagnostics,
) -> None:
    """Create one canonical mode-0600 activation record without overwrite.

    The parent transaction already exists and is owner-private. The record is written only after
    local readback and durable Platform registration validation succeed. Expected filesystem
    failures are bounded activation refusals; unforeseen exceptions are recorded once. Partial
    output is removed and secret/provider payloads are never accepted by the closed record model.
    """

    rendered = json.dumps(record.model_dump(mode="json"), indent=2, sort_keys=True) + "\n"
    descriptor: int | None = None
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            descriptor = None
            output.write(rendered)
    except FileExistsError as error:
        raise ApplicationActivationError("application activation record already exists") from error
    except OSError as error:
        with contextlib.suppress(OSError):
            path.unlink(missing_ok=True)
        raise ApplicationActivationError(
            "application activation record could not be created"
        ) from error
    except Exception as error:
        with contextlib.suppress(OSError):
            path.unlink(missing_ok=True)
        raise diagnostics.unexpected("write-activation-record", error) from error
    finally:
        if descriptor is not None:
            with contextlib.suppress(OSError):
                os.close(descriptor)


def _validate_bindings(
    *,
    record: ApplicationActivationRecord,
    registration: RegistrationVerification,
    intent_digest: str,
    runtime_profile_digest: str,
    attachment_readback_digest: str,
    qualification_kind: Literal["candidate", "release"],
    provider_mode: str,
    model_mode: str,
) -> None:
    """Bind an activation record to the exact local transaction and verified registration.

    The caller supplies the immutable qualification kind and runtime selectors after loading the
    Candidate or Release transaction. This keeps a successful registration/target-validation
    record transaction- and profile-specific without making it provider qualification evidence or
    accepting any provider payload. Any mismatch raises ``ApplicationActivationError``; the
    function has no side effects or external interactions.
    """

    bindings = {
        "deployment": record.deployment_id == registration.deployment_id,
        "source revision": (
            record.application_source_revision == registration.application_source_revision
        ),
        "registration generation": record.registration_generation == registration.generation,
        "generation digest": (
            record.registration_generation_digest == registration.generation_digest
        ),
        "handoff digest": record.handoff_digest == registration.handoff_digest,
        "intent digest": record.intent_digest == intent_digest,
        "runtime profile digest": record.runtime_profile_digest == runtime_profile_digest,
        "attachment readback digest": (
            record.attachment_readback_digest == attachment_readback_digest
        ),
        "qualification kind": record.qualification_kind == qualification_kind,
        "provider mode": record.provider_mode == provider_mode,
        "model mode": record.model_mode == model_mode,
    }
    failures = sorted(name for name, valid in bindings.items() if not valid)
    if failures:
        raise ApplicationActivationError(
            f"application activation record disagrees: {', '.join(failures)}"
        )


def _validate_candidate_qualification_bindings(
    *,
    record: ApplicationActivationRecord,
    deployment_id: str,
    application_source_revision: str,
    project_id: str,
    project_number: str,
    intent_digest: str,
    runtime_profile_digest: str,
    attachment_readback_digest: str,
    handoff_digest: str,
    registration_generation: int,
    registration_generation_digest: str,
) -> None:
    """Bind one normalized activation to an already validated Candidate qualification.

    The Candidate result has already been rebound by ``OperatorRecordStore`` to every local
    immutable transaction artifact. This comparison intentionally excludes ``activated_at`` so a
    record produced immediately after registration and one normalized later from the stronger
    successful qualification proof remain equivalent activation evidence.
    """

    bindings = {
        "deployment": record.deployment_id == deployment_id,
        "source revision": record.application_source_revision == application_source_revision,
        "project": record.project_id == project_id,
        "project number": record.project_number == project_number,
        "intent digest": record.intent_digest == intent_digest,
        "runtime profile digest": record.runtime_profile_digest == runtime_profile_digest,
        "attachment readback digest": (
            record.attachment_readback_digest == attachment_readback_digest
        ),
        "handoff digest": record.handoff_digest == handoff_digest,
        "registration generation": record.registration_generation == registration_generation,
        "generation digest": (
            record.registration_generation_digest == registration_generation_digest
        ),
    }
    failures = sorted(name for name, valid in bindings.items() if not valid)
    if failures:
        raise ApplicationActivationError(
            f"application activation record disagrees: {', '.join(failures)}"
        )


def normalize_application_activation_from_candidate_qualification(
    *,
    store: OperatorRecordStore,
    deployment_id: str,
    expected_project_id: str,
    expected_project_number: str,
    diagnostics: OperatorDiagnostics,
) -> ApplicationActivationResult:
    """Create a missing activation record from one successful historical Candidate result.

    This compatibility path is limited to an already qualified, credential-free Candidate whose
    closed result rebinds the exact local intent, runtime profile, handoff request, attachment
    readback, images, knowledge, migration, and database-cleanup evidence. The result supplies the
    previously verified App Platform handoff and registration generation facts. Project mismatch,
    dirty/Release transactions, live profiles, missing qualification, or any local digest drift
    refuse before writing. A new mode-0600 record is appended without overwrite; an existing
    equivalent record is returned unchanged. The operation reads and writes only the ignored local
    operator transaction and performs no cloud, provider, Git, or App Platform interaction.
    """

    directory = store.find_deployment(deployment_id)
    intent = store.load_intent(directory)
    profile = store.load_runtime_profile(directory)
    if intent.qualification_kind != "candidate":
        raise ApplicationActivationError(
            "historical activation normalization requires a Candidate transaction"
        )
    if intent.project_id != expected_project_id or intent.project_number != expected_project_number:
        raise ApplicationActivationError(
            "selected credential-free predecessor belongs to another Finance project"
        )
    if profile.provider_mode != "credential_free" or profile.model_mode != "credential_free":
        raise ApplicationActivationError(
            "historical activation normalization requires a credential-free runtime profile"
        )
    qualification = store.load_candidate_qualification(directory)
    record = ApplicationActivationRecord(
        deployment_id=qualification.deployment_id,
        application_source_revision=qualification.application_source_revision,
        qualification_kind=qualification.qualification_kind,
        project_id=qualification.project_id,
        project_number=qualification.project_number,
        intent_digest=qualification.intent_digest,
        runtime_profile_digest=qualification.runtime_profile_digest,
        attachment_readback_digest=qualification.attachment_readback_digest,
        handoff_digest=qualification.handoff_digest,
        registration_generation=qualification.registration_generation,
        registration_generation_digest=qualification.registration_generation_digest,
        activated_at=qualification.qualified_at,
    )
    _validate_candidate_qualification_bindings(
        record=record,
        deployment_id=intent.deployment_id,
        application_source_revision=intent.application_source_revision,
        project_id=intent.project_id,
        project_number=intent.project_number,
        intent_digest=document_digest(intent),
        runtime_profile_digest=document_digest(profile),
        attachment_readback_digest=qualification.attachment_readback_digest,
        handoff_digest=qualification.handoff_digest,
        registration_generation=qualification.registration_generation,
        registration_generation_digest=qualification.registration_generation_digest,
    )
    path = directory / APPLICATION_ACTIVATION_RELATIVE_PATH
    if path.exists() or path.is_symlink():
        existing = _load_existing_record(path, diagnostics)
        _validate_candidate_qualification_bindings(
            record=existing,
            deployment_id=intent.deployment_id,
            application_source_revision=intent.application_source_revision,
            project_id=intent.project_id,
            project_number=intent.project_number,
            intent_digest=qualification.intent_digest,
            runtime_profile_digest=qualification.runtime_profile_digest,
            attachment_readback_digest=qualification.attachment_readback_digest,
            handoff_digest=qualification.handoff_digest,
            registration_generation=qualification.registration_generation,
            registration_generation_digest=qualification.registration_generation_digest,
        )
        return ApplicationActivationResult(existing, "unchanged")
    _write_record(path, record, diagnostics)
    return ApplicationActivationResult(record, "created")


def record_application_activation(
    *,
    store: OperatorRecordStore,
    deployment_id: str,
    apps_platform_repository: Path,
    diagnostics: OperatorDiagnostics,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> ApplicationActivationResult:
    """Verify and append one successful Application Activation Record.

    The operation first loads the immutable Finance intent and refuses dirty testing before any App
    Platform read. It then revalidates the exact active registration and loads the runtime profile
    and complete two-target readback. Candidate and Release transactions may record either the
    paired credential-free profile or the complete live profile. The readback must bind the same
    source, attachment revision, and profile. A new record is created at mode 0600 without
    overwrite, or an existing exact record is returned unchanged after all current bindings pass.
    The operation reads provider/Platform state only for an eligible transaction and changes only
    the ignored local operator transaction; it performs no cloud or Platform mutation and does not
    require or grant provider qualification.
    """

    directory = store.find_deployment(deployment_id)
    intent = store.load_intent(directory)
    if intent.qualification_kind == "dirty":
        raise ApplicationActivationError("dirty testing cannot create an activation predecessor")
    registration = verify_platform_registration(
        store=store,
        deployment_id=deployment_id,
        apps_platform_repository=apps_platform_repository,
        diagnostics=diagnostics,
    )
    profile = store.load_runtime_profile(directory)
    readback_path = directory / ATTACHMENT_READBACK_RELATIVE_PATH
    try:
        if readback_path.is_symlink():
            raise ApplicationActivationError("Finance attachment readback is not owner-private")
        readback_metadata = readback_path.stat()
        if (
            not stat.S_ISREG(readback_metadata.st_mode)
            or readback_metadata.st_size > _MAXIMUM_RECORD_BYTES
            or readback_metadata.st_mode & 0o077
        ):
            raise ApplicationActivationError("Finance attachment readback is not owner-private")
        readback = FinanceAttachmentReadback.model_validate(
            json.loads(readback_path.read_text(encoding="utf-8"))
        )
    except ApplicationActivationError:
        raise
    except (OSError, UnicodeError, json.JSONDecodeError, ValidationError) as error:
        raise ApplicationActivationError(
            "Finance attachment readback is unavailable or invalid"
        ) from error
    except Exception as error:
        raise diagnostics.unexpected("read-attachment-readback", error) from error
    if (
        readback.application_source_revision != intent.application_source_revision
        or readback.attachment_revision != intent.attachment_revision
        or readback.platform_environment != intent.target_environment
        or readback.provider_mode != profile.provider_mode
        or readback.model_mode != profile.model_mode
    ):
        raise ApplicationActivationError("Finance attachment readback disagrees with intent")

    intent_digest = document_digest(intent)
    runtime_profile_digest = document_digest(profile)
    readback_digest = file_digest(readback_path, "Finance attachment readback")
    path = directory / APPLICATION_ACTIVATION_RELATIVE_PATH
    if path.exists() or path.is_symlink():
        existing = _load_existing_record(path, diagnostics)
        _validate_bindings(
            record=existing,
            registration=registration,
            intent_digest=intent_digest,
            runtime_profile_digest=runtime_profile_digest,
            attachment_readback_digest=readback_digest,
            qualification_kind=intent.qualification_kind,
            provider_mode=profile.provider_mode,
            model_mode=profile.model_mode,
        )
        return ApplicationActivationResult(existing, "unchanged")

    activated_at = clock()
    if activated_at.tzinfo is None or activated_at.utcoffset() is None:
        raise ApplicationActivationError("activation clock must return an aware datetime")
    record = ApplicationActivationRecord(
        deployment_id=intent.deployment_id,
        application_source_revision=intent.application_source_revision,
        qualification_kind=intent.qualification_kind,
        project_id=intent.project_id,
        project_number=intent.project_number,
        provider_mode=profile.provider_mode,
        model_mode=profile.model_mode,
        intent_digest=intent_digest,
        runtime_profile_digest=runtime_profile_digest,
        attachment_readback_digest=readback_digest,
        handoff_digest=registration.handoff_digest,
        registration_generation=registration.generation,
        registration_generation_digest=registration.generation_digest,
        activated_at=activated_at,
    )
    _validate_bindings(
        record=record,
        registration=registration,
        intent_digest=intent_digest,
        runtime_profile_digest=runtime_profile_digest,
        attachment_readback_digest=readback_digest,
        qualification_kind=intent.qualification_kind,
        provider_mode=profile.provider_mode,
        model_mode=profile.model_mode,
    )
    _write_record(path, record, diagnostics)
    return ApplicationActivationResult(record, "created")


def main(arguments: Sequence[str] | None = None) -> int:
    """Record one successful activation with bounded expected/unexpected presentation."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deployment-id", required=True)
    parser.add_argument("--apps-platform-repository", type=Path, required=True)
    parser.add_argument("--records-root", type=Path, default=DEFAULT_OPERATOR_RECORDS_ROOT)
    parser.add_argument("--debug", action="store_true")
    selected = parser.parse_args(arguments)
    diagnostics: OperatorDiagnostics | None = None
    try:
        active_diagnostics = OperatorDiagnostics(
            "application-activation",
            debug=debug_enabled(selected.debug, os.environ),
        )
        diagnostics = active_diagnostics
        result = record_application_activation(
            store=OperatorRecordStore(selected.records_root),
            deployment_id=selected.deployment_id,
            apps_platform_repository=selected.apps_platform_repository,
            diagnostics=active_diagnostics,
        )
    except UnexpectedInfrastructureError as error:
        print(f"Finance application activation failed: {error}", file=sys.stderr)
        return 1
    except (
        ApplicationActivationError,
        OperatorDiagnosticsError,
        OperatorRecordError,
        RegistrationVerificationError,
        ValueError,
    ) as error:
        print(f"Finance application activation refused: {error}", file=sys.stderr)
        return 2
    except Exception as error:
        if diagnostics is None:
            diagnostics = OperatorDiagnostics("application-activation")
        unexpected = diagnostics.unexpected("entry-point", error)
        print(f"Finance application activation failed: {unexpected}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "application_source_revision": result.record.application_source_revision,
                "deployment_id": result.record.deployment_id,
                "operation": "app-platform-registration-verify",
                "provider_mode": result.record.provider_mode,
                "registration_generation": result.record.registration_generation,
                "status": result.status,
                "target_validation_status": result.record.target_validation_status,
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
