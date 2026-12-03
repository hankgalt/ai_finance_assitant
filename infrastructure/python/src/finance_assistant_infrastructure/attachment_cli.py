"""Read-only operator checks for Finance App Platform attachment configuration and targets."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from finance_assistant_infrastructure.attachments import (
    DEFAULT_PROJECT_ENVIRONMENT_FILE,
    AttachmentConfiguration,
    AttachmentConfigurationError,
    FinanceAttachmentReadback,
    build_attachment_variables,
    load_attachment_configuration,
    read_json_object,
)
from finance_assistant_infrastructure.cloud_run_readback import (
    CloudRunReadbackError,
    GcloudCloudRunProvider,
    SubprocessCommandRunner,
    compile_attachment_readback,
)
from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
from finance_assistant_infrastructure.gcp_project import load_project_environment
from finance_assistant_infrastructure.integration_input import (
    FinanceInfrastructureIntegrationInput,
    consume_infrastructure_integration_input,
)
from finance_assistant_infrastructure.layer_inputs import ensure_layer_variables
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
    read_private_json,
)


def _write_readback(path: Path, document: str) -> Literal["created", "unchanged"]:
    """Create or exactly reuse one owner-private immutable readback artifact."""

    if not path.is_absolute():
        raise AttachmentConfigurationError("attachment readback output path must be absolute")
    rendered = f"{document}\n"
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            output.write(rendered)
    except FileExistsError as error:
        try:
            if path.is_symlink() or path.stat().st_mode & 0o077:
                raise AttachmentConfigurationError(
                    "existing attachment readback is not owner-private"
                )
            existing = path.read_text(encoding="utf-8")
        except OSError as read_error:
            raise AttachmentConfigurationError(
                "existing attachment readback could not be read"
            ) from read_error
        if existing != rendered:
            raise AttachmentConfigurationError(
                "existing attachment readback disagrees with current provider readback"
            ) from error
        return "unchanged"
    except OSError as error:
        raise AttachmentConfigurationError(
            "attachment readback output could not be created"
        ) from error
    return "created"


def _validated_inputs(
    *,
    project_environment_file: Path,
    records_root: Path,
    deployment_directory: Path,
) -> tuple[
    AttachmentConfiguration,
    FinanceInfrastructureIntegrationInput,
    dict[str, object],
]:
    """Load one immutable transaction and validate its two document bindings."""

    configuration = load_attachment_configuration(
        project_environment_file=project_environment_file,
        records_root=records_root,
        deployment_directory=deployment_directory,
    )
    integration_document = read_json_object(
        configuration.integration_input_path,
        "Finance infrastructure integration input",
    )
    migration_document = read_json_object(
        configuration.migration_readback_path,
        "Finance migration readback",
    )
    variables = build_attachment_variables(
        configuration,
        integration_document,
        migration_document,
    )
    integration = consume_infrastructure_integration_input(
        integration_document,
        expected_digest=configuration.integration_input_digest,
    )
    return configuration, integration, variables


def main(arguments: Sequence[str] | None = None) -> int:
    """Validate local inputs or read both targets without mutating cloud resources.

    ``check`` proves that `.gcp.env` and one exact immutable transaction form a valid, digest-bound
    attachment input. ``readback`` performs bounded provider reads for both exact services and
    creates or exactly reuses the canonical transaction output only after the complete pair passes.
    Normal mode keeps provider failures bounded; explicit development debug may print the original
    failed gcloud channel. Neither operation runs Terraform, changes provider state, or contacts
    App Platform.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("input-create", "check", "readback"))
    parser.add_argument(
        "--project-environment-file",
        type=Path,
        default=DEFAULT_PROJECT_ENVIRONMENT_FILE,
        help="shared project environment file (default: .env/.gcp.env)",
    )
    parser.add_argument(
        "--records-root",
        type=Path,
        default=DEFAULT_OPERATOR_RECORDS_ROOT,
        help="private operator-record root (default: .operator-records)",
    )
    parser.add_argument(
        "--deployment-id",
        required=True,
        help="exact immutable deployment transaction ID",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="emit unsanitized development diagnostics, including failed provider output",
    )
    selected = parser.parse_args(arguments)
    try:
        debug = debug_enabled(selected.debug, os.environ)
    except OperatorDiagnosticsError as error:
        print(f"Finance attachment operation refused: {error}", file=sys.stderr)
        return 2
    entry_diagnostics = OperatorDiagnostics("attachment-readback", debug=debug)
    try:
        store = OperatorRecordStore(selected.records_root)
        deployment_directory = store.find_deployment(selected.deployment_id)
        if selected.operation == "input-create":
            input_result = ensure_layer_variables(
                store=store,
                deployment_directory=deployment_directory,
                layer="attachments",
                project_environment=load_project_environment(
                    os.environ,
                    selected.project_environment_file,
                ),
            )
            print(
                json.dumps(
                    {
                        "application_id": "finance-assistant",
                        "complete": True,
                        "operation": "attachment-input-create",
                        "status": input_result.status,
                        "target_ids": ["api", "web"],
                    },
                    indent=2,
                    sort_keys=True,
                )
            )
            return 0
        configuration, integration, _variables = _validated_inputs(
            project_environment_file=selected.project_environment_file,
            records_root=selected.records_root,
            deployment_directory=deployment_directory,
        )
        if selected.operation == "check":
            print(
                json.dumps(
                    {
                        "application_id": "finance-assistant",
                        "complete": True,
                        "operation": "attachment-input-check",
                        "status": "passed",
                        "target_ids": ["api", "web"],
                    },
                    indent=2,
                    sort_keys=True,
                )
            )
            return 0

        readback_path = deployment_directory / ATTACHMENT_READBACK_RELATIVE_PATH
        existing_readback = (
            FinanceAttachmentReadback.model_validate(
                read_private_json(readback_path, "Finance attachment readback")
            )
            if readback_path.exists() or readback_path.is_symlink()
            else None
        )
        provider = GcloudCloudRunProvider(
            SubprocessCommandRunner(
                diagnostics=OperatorDiagnostics("cloud-run-cli", debug=debug),
            )
        )
        documents = {
            "api": provider.read_target(
                service_name="finance-backend",
                project_id=configuration.project_id,
                region=configuration.region,
            ),
            "web": provider.read_target(
                service_name="finance-frontend",
                project_id=configuration.project_id,
                region=configuration.region,
            ),
        }
        readback = compile_attachment_readback(
            configuration,
            integration,
            documents,
            observed_at=(
                existing_readback.observed_at
                if existing_readback is not None
                else datetime.now(UTC)
            ),
        )
        readback_status = _write_readback(
            readback_path,
            json.dumps(readback.model_dump(mode="json"), indent=2, sort_keys=True),
        )
    except (
        AttachmentConfigurationError,
        CloudRunReadbackError,
        OperatorDiagnosticsError,
        OperatorRecordError,
        ValueError,
    ) as error:
        print(f"Finance attachment operation refused: {error}", file=sys.stderr)
        return 2
    except UnexpectedInfrastructureError as error:
        print(f"Finance attachment operation failed: {error}", file=sys.stderr)
        return 1
    except Exception as error:
        unexpected = entry_diagnostics.unexpected("entry-point", error)
        print(f"Finance attachment operation failed: {unexpected}", file=sys.stderr)
        return 1

    print(
        json.dumps(
            {
                "application_id": "finance-assistant",
                "complete": True,
                "operation": "attachment-readback",
                "outcome": readback_status,
                "status": "passed",
                "target_ids": ["api", "web"],
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
