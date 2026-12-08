"""Persist an application-validated Platform bundle projection into one transaction."""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from finance_assistant_infrastructure.integration_input import (
    consume_infrastructure_integration_input,
    document_digest,
)
from finance_assistant_infrastructure.operator_records import (
    INTEGRATION_INPUT_RELATIVE_PATH,
    PLATFORM_BUNDLE_RELATIVE_PATH,
    OperatorRecordError,
    OperatorRecordStore,
    PlatformIntegrationRecord,
    file_digest,
)


def _exclusive_private_write(path: Path, contents: bytes) -> None:
    """Create one mode-0600 immutable input without replacing existing transaction data."""

    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as output:
            output.write(contents)
            if not contents.endswith(b"\n"):
                output.write(b"\n")
    except OSError as error:
        raise OperatorRecordError("private Platform input could not be created") from error


def persist_platform_projection(
    *,
    store: OperatorRecordStore,
    deployment_directory: Path,
    bundle_bytes: bytes,
    integration_document: Mapping[str, Any],
    integration_bundle_digest: str,
    imported_at: datetime | None = None,
) -> PlatformIntegrationRecord:
    """Validate the narrow infrastructure input and bind both application-produced documents."""

    intent = store.load_intent(deployment_directory)
    try:
        integration = consume_infrastructure_integration_input(
            integration_document,
            expected_digest=document_digest(integration_document),
        )
    except ValueError as error:
        raise OperatorRecordError("Finance infrastructure integration input is invalid") from error
    bindings = {
        "bundle digest": integration.integration_bundle_digest == integration_bundle_digest,
        "environment": integration.environment == intent.target_environment,
        "application": integration.application_id == intent.application_id,
        "project": integration.application_project.project_id == intent.project_id,
        "project number": integration.application_project.project_number == intent.project_number,
    }
    failures = sorted(name for name, valid in bindings.items() if not valid)
    if failures:
        raise OperatorRecordError(f"Platform projection disagrees: {', '.join(failures)}")
    if intent.qualification_kind == "release" and (
        integration.platform_source_authority != "accepted"
        or integration.qualification_status != "qualified"
    ):
        raise OperatorRecordError(
            "Release deployment requires an accepted, qualified Platform source"
        )
    bundle_path = deployment_directory / PLATFORM_BUNDLE_RELATIVE_PATH
    input_path = deployment_directory / INTEGRATION_INPUT_RELATIVE_PATH
    rendered_input = (
        json.dumps(
            integration.model_dump(mode="json"),
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
            allow_nan=False,
        ).encode("utf-8")
        + b"\n"
    )
    _exclusive_private_write(bundle_path, bundle_bytes)
    try:
        _exclusive_private_write(input_path, rendered_input)
    except OperatorRecordError:
        bundle_path.unlink(missing_ok=True)
        raise
    record = PlatformIntegrationRecord(
        deployment_id=intent.deployment_id,
        project_id=intent.project_id,
        project_number=intent.project_number,
        platform_source_authority=integration.platform_source_authority,
        platform_source_revision=integration.platform_source_revision,
        qualification_status=integration.qualification_status,
        generation=integration.generation,
        integration_bundle_digest=integration_bundle_digest,
        integration_bundle_file_digest=file_digest(bundle_path, "Platform Integration Bundle"),
        infrastructure_input_digest=document_digest(integration_document),
        imported_at=imported_at or datetime.now(UTC),
    )
    try:
        store.write_platform_integration(deployment_directory, record)
    except OperatorRecordError:
        input_path.unlink(missing_ok=True)
        bundle_path.unlink(missing_ok=True)
        raise
    return record
