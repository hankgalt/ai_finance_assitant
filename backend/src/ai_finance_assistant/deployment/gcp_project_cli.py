"""Operator entry point for Finance-owned GCP project bootstrap and readback."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from ai_finance_assistant.deployment.gcp_project import (
    GcloudCommandRunner,
    GcpProjectLifecycle,
    ProjectBootstrapPreview,
    ProjectBootstrapReadiness,
    ProjectConfiguration,
    ProjectConfigurationError,
    ProjectLifecycleResult,
    ProjectOperationError,
    load_project_environment,
)

DEFAULT_PROJECT_ENVIRONMENT_FILE = Path(__file__).resolve().parents[4] / ".env" / ".gcp.env"


def _accept(prompt: str) -> bool:
    """Return true only for an explicit affirmative interactive operator response."""

    try:
        answer = input(prompt)
    except (EOFError, KeyboardInterrupt):
        return False
    return answer.strip().lower() in {"y", "yes"}


def _confirm_provider_readback(configuration: ProjectConfiguration) -> bool:
    """Request approval before gcloud identity or selected-resource readback."""

    print("GCP PROJECT READINESS ACCESS", file=sys.stderr)
    print(f"Project ID: {configuration.project_id}", file=sys.stderr)
    print(f"Parent: {configuration.parent.reference}", file=sys.stderr)
    print("Billing account: [configured; details redacted]", file=sys.stderr)
    print(
        "Finance will now use gcloud for read-only inspection of the active CLI identity and "
        "these exact resources. No cloud mutation is authorized by this prompt.",
        file=sys.stderr,
    )
    return _accept("Proceed with read-only gcloud inspection? [y/N] ")


def _confirm(preview: ProjectBootstrapPreview) -> bool:
    """Present the provider-resolved mutation scope and request a second approval."""

    print("GCP PROJECT BOOTSTRAP", file=sys.stderr)
    print(f"Action: {preview.action}", file=sys.stderr)
    print(f"Authenticated account: {preview.authenticated_account}", file=sys.stderr)
    print(f"Project ID: {preview.project_id}", file=sys.stderr)
    print(f"Project name: {preview.project_name}", file=sys.stderr)
    if preview.project_existence_unconfirmed:
        print(
            "Project lookup: inaccessible or unused; creation must succeed before any other "
            "mutation.",
            file=sys.stderr,
        )
    print(
        f"Parent: {preview.parent_reference} "
        f"({preview.parent_display_name}; {preview.parent_state})",
        file=sys.stderr,
    )
    print("Billing account: [redacted and provider-validated]", file=sys.stderr)
    print(
        "This creates or repairs only the project, billing link, and minimum bootstrap APIs. "
        "It creates no Terraform state, workload, network connection, route, or registration.",
        file=sys.stderr,
    )
    return _accept(f"Proceed with project {preview.action.lower()}? [y/N] ")


def _readiness_document(readiness: ProjectBootstrapReadiness) -> dict[str, object]:
    """Serialize readiness without exposing provider-derived billing details."""

    preview = readiness.preview
    document: dict[str, object] = {
        "outcome": readiness.outcome,
        "complete": readiness.complete,
        "action": preview.action,
        "authenticated_account": preview.authenticated_account,
        "project_id": preview.project_id,
        "project_name": preview.project_name,
        "parent_reference": preview.parent_reference,
        "parent_display_name": preview.parent_display_name,
        "parent_state": preview.parent_state,
        "project_existence_unconfirmed": preview.project_existence_unconfirmed,
        "selected_billing_account_validated": True,
    }
    if readiness.readback is not None:
        document["project_number"] = readiness.readback.project_number
    return document


def _lifecycle_document(result: ProjectLifecycleResult) -> dict[str, object]:
    """Serialize a successful lifecycle result using a safe billing marker."""

    readback = result.readback
    return {
        "outcome": result.outcome,
        "project_id": readback.project_id,
        "project_number": readback.project_number,
        "lifecycle_state": readback.lifecycle_state,
        "parent": readback.parent,
        "billing_account_validated": True,
        "enabled_services": sorted(readback.enabled_services),
    }


def main(arguments: Sequence[str] | None = None) -> int:
    """Run one explicit project operation and emit a secret-free JSON result."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("bootstrap", "bootstrap-check", "check"))
    parser.add_argument(
        "--environment-file",
        type=Path,
        default=DEFAULT_PROJECT_ENVIRONMENT_FILE,
        help="local allow-listed project environment file (default: .env/.gcp.env)",
    )
    selected = parser.parse_args(arguments)
    try:
        project_environment = load_project_environment(os.environ, selected.environment_file)
        configuration = ProjectConfiguration.from_environment(
            project_environment,
            require_number=selected.operation == "check",
            require_name=selected.operation in {"bootstrap", "bootstrap-check"},
        )
        if selected.operation in {"bootstrap", "bootstrap-check"} and not (
            _confirm_provider_readback(configuration)
        ):
            raise ProjectOperationError("gcloud readiness inspection was not approved")
        lifecycle = GcpProjectLifecycle(GcloudCommandRunner())
        if selected.operation == "bootstrap-check":
            readiness = lifecycle.bootstrap_check(configuration)
            print(json.dumps(_readiness_document(readiness), indent=2, sort_keys=True))
            return 0
        if selected.operation == "bootstrap":
            result = lifecycle.bootstrap(configuration, confirm=_confirm)
        else:
            result = lifecycle.check(configuration)
    except (ProjectConfigurationError, ProjectOperationError) as error:
        print(f"Finance project operation refused: {error}", file=sys.stderr)
        return 2

    print(json.dumps(_lifecycle_document(result), indent=2, sort_keys=True))
    if selected.operation == "bootstrap" and configuration.project_number is None:
        print(
            f"export FA_GCP_PROJECT_NUMBER={result.readback.project_number}",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
