"""Operator entry point for Finance-owned GCP project bootstrap and readback."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Sequence
from dataclasses import asdict

from ai_finance_assistant.deployment.gcp_project import (
    GcloudCommandRunner,
    GcpProjectLifecycle,
    ProjectBootstrapPreview,
    ProjectConfiguration,
    ProjectConfigurationError,
    ProjectOperationError,
)


def _confirm(preview: ProjectBootstrapPreview) -> bool:
    print("GCP PROJECT BOOTSTRAP", file=sys.stderr)
    print(f"Action: {preview.action}", file=sys.stderr)
    print(f"Authenticated account: {preview.authenticated_account}", file=sys.stderr)
    print(f"Project ID: {preview.project_id}", file=sys.stderr)
    print(f"Project name: {preview.project_name}", file=sys.stderr)
    print(
        f"Parent: {preview.parent_reference} "
        f"({preview.parent_display_name}; {preview.parent_state})",
        file=sys.stderr,
    )
    billing_state = "open" if preview.billing_account_open else "closed"
    print(
        f"Billing account: {preview.billing_account_reference} "
        f"({preview.billing_account_display_name}; {billing_state})",
        file=sys.stderr,
    )
    print(
        "This creates or repairs only the project, billing link, and minimum bootstrap APIs. "
        "It creates no Terraform state, workload, network connection, route, or registration.",
        file=sys.stderr,
    )
    try:
        answer = input("Continue? [y/N] ")
    except (EOFError, KeyboardInterrupt):
        return False
    return answer.strip().lower() in {"y", "yes"}


def main(arguments: Sequence[str] | None = None) -> int:
    """Run one explicit project operation and emit a secret-free JSON result."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("bootstrap", "check"))
    selected = parser.parse_args(arguments)
    try:
        configuration = ProjectConfiguration.from_environment(
            os.environ,
            require_number=selected.operation == "check",
            require_name=selected.operation == "bootstrap",
        )
        lifecycle = GcpProjectLifecycle(GcloudCommandRunner())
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
