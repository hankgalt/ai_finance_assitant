"""Operator entry point for Finance-owned GCP project bootstrap and readback."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
from finance_assistant_infrastructure.gcp_project import (
    GcloudCommandRunner,
    GcpProjectLifecycle,
    PlatformConnectPreview,
    ProjectBootstrapPreview,
    ProjectBootstrapReadiness,
    ProjectConfiguration,
    ProjectConfigurationError,
    ProjectLifecycleResult,
    ProjectOperationError,
    load_project_environment,
)
from finance_assistant_infrastructure.operator_diagnostics import (
    OperatorDiagnostics,
    OperatorDiagnosticsError,
    debug_enabled,
    read_approval,
)

DEFAULT_PROJECT_ENVIRONMENT_FILE = Path(__file__).resolve().parents[4] / ".env" / ".gcp.env"


def _accept(prompt: str) -> bool:
    """Read one acknowledgment prompt and accept only an explicit ``y`` or ``yes``.

    ``prompt`` is displayed by Python's input function. EOF, interruption, empty input, and every
    non-affirmative value return ``False``; no exception or partial approval escapes. The helper
    performs terminal I/O only and grants no provider authority by itself.
    """

    try:
        answer = read_approval(prompt)
    except (EOFError, KeyboardInterrupt):
        return False
    return answer.strip().lower() in {"y", "yes"}


def _confirm_provider_readback(configuration: ProjectConfiguration) -> bool:
    """Display the selected read-only scope and request provider-inspection approval.

    ``configuration`` supplies the already validated project and parent. The function writes only
    bounded non-secret scope to stderr, redacts billing details, and returns the result of one
    interactive acknowledgment. It performs no gcloud call or mutation; denial leaves provider
    state untouched and is converted to a lifecycle refusal by ``main``.
    """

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
    """Present the provider-resolved mutation scope and request separate approval.

    ``preview`` contains exact values established by the read-only readiness pass. The function
    writes the account, project, parent, action, and redacted billing posture to stderr, labels an
    ambiguous project lookup, and returns one interactive acknowledgment. It performs no provider
    access or mutation; only ``GcpProjectLifecycle.bootstrap`` may act on an affirmative result.
    """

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
        "This creates or repairs only the project, billing link, minimum bootstrap APIs, and "
        "Finance-owned App Platform connection prerequisites. It creates no Terraform state, "
        "workload, network connection, route, or registration.",
        file=sys.stderr,
    )
    if preview.missing_platform_connect_assets:
        print("Missing App Platform connection prerequisites:", file=sys.stderr)
        for asset in preview.missing_platform_connect_assets:
            print(f"- {asset}", file=sys.stderr)
    return _accept(f"Proceed with project {preview.action.lower()}? [y/N] ")


def _confirm_platform_connect(preview: PlatformConnectPreview) -> bool:
    """Display the exact missing Finance assets and request bounded repair approval.

    The immutable preview contains only the active account, exact project identity, and canonical
    non-secret missing-asset labels. Approval authorizes Finance-owned API enablement, Cloud Run
    service-identity materialization, and its normal project role only. The function performs no
    provider access or mutation itself, and denial leaves every cloud resource unchanged.
    """

    print("FINANCE PLATFORM-CONNECT PREREQUISITES", file=sys.stderr)
    print(f"Authenticated account: {preview.authenticated_account}", file=sys.stderr)
    print(f"Project: {preview.project_id} ({preview.project_number})", file=sys.stderr)
    print("Missing required cloud assets:", file=sys.stderr)
    for asset in preview.missing_assets:
        print(f"- {asset}", file=sys.stderr)
    print(
        "This repair may enable only the named APIs, materialize the project-derived Google "
        "Cloud Run service identity, and add its normal roles/run.serviceAgent binding inside "
        "the Finance project. It cannot connect Shared VPC or mutate App Platform.",
        file=sys.stderr,
    )
    return _accept("Install the missing platform-connect prerequisites? [y/N] ")


def _readiness_document(readiness: ProjectBootstrapReadiness) -> dict[str, object]:
    """Serialize one readiness result into a bounded operator JSON document.

    The returned mapping includes action, exact project/parent posture, account, and an optional
    assigned project number. Billing identity and display data, credentials, raw provider output,
    and local paths are excluded. The pure transformation performs no I/O, mutation, or validation
    beyond the invariants already established by ``bootstrap_check``.
    """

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
        "missing_platform_connect_assets": list(preview.missing_platform_connect_assets),
    }
    if readiness.readback is not None:
        document["project_number"] = readiness.readback.project_number
    return document


def _lifecycle_document(result: ProjectLifecycleResult) -> dict[str, object]:
    """Serialize a verified lifecycle result into a bounded operator JSON document.

    The immutable result supplies the exact project identity and enabled services. The returned
    mapping replaces billing identity with a boolean validation marker and excludes credentials,
    raw provider output, and local paths. The pure transformation performs no external access,
    state transition, or mutation.
    """

    readback = result.readback
    return {
        "outcome": result.outcome,
        "project_id": readback.project_id,
        "project_number": readback.project_number,
        "lifecycle_state": readback.lifecycle_state,
        "parent": readback.parent,
        "billing_account_validated": True,
        "enabled_services": sorted(readback.enabled_services),
        "cloud_run_service_identity": (
            "ready" if readback.cloud_run_service_agent_email is not None else "unavailable"
        ),
        "cloud_run_service_agent_role": (
            "ready" if readback.cloud_run_service_agent_role_granted else "missing"
        ),
    }


def main(arguments: Sequence[str] | None = None) -> int:
    """Run one explicit project operation and emit bounded operator output.

    ``arguments`` selects ``bootstrap-check``, ``bootstrap``, ``enable-platform-connect``, or
    ``check`` and may select a local
    allow-listed environment file; ``None`` uses process arguments. The command loads and validates
    configuration, requires readback approval before bootstrap inspection, requires a separate
    resolved-scope approval before mutation, then delegates all gcloud access to
    ``GcpProjectLifecycle``. Success prints redacted JSON and returns zero; initial bootstrap also
    prints the assigned-number export instruction. Configuration, denial, provider, or readback
    failure prints one bounded refusal to stderr and returns two. An unexpected boundary error is
    recorded once, presented by diagnostic ID, and returns one. Normal mode never reflects raw
    provider output; explicit development debug may print the original failed gcloud channel. The
    command never changes the active gcloud project or creates Terraform state, workloads,
    networking, routes, registration, or Platform-owned resources.
    """

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "operation",
        choices=("bootstrap", "bootstrap-check", "check", "enable-platform-connect"),
    )
    parser.add_argument(
        "--environment-file",
        type=Path,
        default=DEFAULT_PROJECT_ENVIRONMENT_FILE,
        help="local allow-listed project environment file (default: .env/.gcp.env)",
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
        print(f"Finance project operation refused: {error}", file=sys.stderr)
        return 2
    entry_diagnostics = OperatorDiagnostics("gcp-project", debug=debug)
    try:
        project_environment = load_project_environment(
            os.environ,
            selected.environment_file,
            diagnostics=OperatorDiagnostics("project-environment", debug=debug),
        )
        configuration = ProjectConfiguration.from_environment(
            project_environment,
            require_number=selected.operation in {"check", "enable-platform-connect"},
            require_name=selected.operation in {"bootstrap", "bootstrap-check"},
        )
        if selected.operation in {
            "bootstrap",
            "bootstrap-check",
            "enable-platform-connect",
        } and not (_confirm_provider_readback(configuration)):
            raise ProjectOperationError("gcloud readiness inspection was not approved")
        lifecycle = GcpProjectLifecycle(
            GcloudCommandRunner(
                diagnostics=OperatorDiagnostics("gcloud-cli", debug=debug),
            )
        )
        if selected.operation == "bootstrap-check":
            readiness = lifecycle.bootstrap_check(configuration)
            print(json.dumps(_readiness_document(readiness), indent=2, sort_keys=True))
            return 0
        if selected.operation == "bootstrap":
            result = lifecycle.bootstrap(configuration, confirm=_confirm)
        elif selected.operation == "enable-platform-connect":
            result = lifecycle.enable_platform_connect(
                configuration,
                confirm=_confirm_platform_connect,
            )
        else:
            result = lifecycle.check(configuration)
    except (OperatorDiagnosticsError, ProjectConfigurationError, ProjectOperationError) as error:
        print(f"Finance project operation refused: {error}", file=sys.stderr)
        return 2
    except UnexpectedInfrastructureError as error:
        print(f"Finance project operation failed: {error}", file=sys.stderr)
        return 1
    except Exception as error:
        unexpected = entry_diagnostics.unexpected("entry-point", error)
        print(f"Finance project operation failed: {unexpected}", file=sys.stderr)
        return 1

    print(json.dumps(_lifecycle_document(result), indent=2, sort_keys=True))
    if selected.operation == "bootstrap" and configuration.project_number is None:
        print(
            f"export FA_GCP_PROJECT_NUMBER={result.readback.project_number}",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
