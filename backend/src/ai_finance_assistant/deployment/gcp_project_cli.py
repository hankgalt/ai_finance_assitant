"""Operator entry point for Finance-owned GCP project bootstrap and readback."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path

from ai_finance_assistant.deployment.gcp_project import (
    GcloudCommandRunner,
    GcpProjectLifecycle,
    ProjectBootstrapPreview,
    ProjectConfiguration,
    ProjectConfigurationError,
    ProjectOperationError,
    load_project_environment,
)

DEFAULT_PROJECT_ENVIRONMENT_FILE = Path(__file__).resolve().parents[4] / ".env" / ".gcp.env"


def _accept(prompt: str) -> bool:
    try:
        answer = input(prompt)
    except (EOFError, KeyboardInterrupt):
        return False
    return answer.strip().lower() in {"y", "yes"}


def _confirm_provider_readback(configuration: ProjectConfiguration) -> bool:
    print("GCP PROJECT READINESS ACCESS", file=sys.stderr)
    print(f"Project ID: {configuration.project_id}", file=sys.stderr)
    print(f"Parent: {configuration.parent.reference}", file=sys.stderr)
    print(
        f"Billing account: billingAccounts/{configuration.billing_account_id}",
        file=sys.stderr,
    )
    print(
        "Finance will now use gcloud for read-only inspection of the active CLI identity and "
        "these exact resources. No cloud mutation is authorized by this prompt.",
        file=sys.stderr,
    )
    return _accept("Proceed with read-only gcloud inspection? [y/N] ")


def _confirm(preview: ProjectBootstrapPreview) -> bool:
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
    billing_state = "open" if preview.billing_account_open else "closed"
    print(
        # f"Billing account: {preview.billing_account_reference} "
        # f"({preview.billing_account_display_name}; {billing_state})",
        f"Billing account: [redacted] ({billing_state})",
        file=sys.stderr,
    )
    print(
        "This creates or repairs only the project, billing link, and minimum bootstrap APIs. "
        "It creates no Terraform state, workload, network connection, route, or registration.",
        file=sys.stderr,
    )
    return _accept(f"Proceed with project {preview.action.lower()}? [y/N] ")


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
            document = {
                "outcome": readiness.outcome,
                "complete": readiness.complete,
                **asdict(readiness.preview),
            }
            if readiness.readback is not None:
                document["project_number"] = readiness.readback.project_number
            print(json.dumps(document, indent=2, sort_keys=True))
            return 0
        if selected.operation == "bootstrap":
            result = lifecycle.bootstrap(configuration, confirm=_confirm)
        else:
            result = lifecycle.check(configuration)
    except (ProjectConfigurationError, ProjectOperationError) as error:
        print(f"Finance project operation refused: {error}", file=sys.stderr)
        return 2

    document = {
        "outcome": result.outcome,
        **asdict(result.readback),
    }
    document["enabled_services"] = sorted(result.readback.enabled_services)
    print(json.dumps(document, indent=2, sort_keys=True))
    if selected.operation == "bootstrap" and configuration.project_number is None:
        print(
            f"export FA_GCP_PROJECT_NUMBER={result.readback.project_number}",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
