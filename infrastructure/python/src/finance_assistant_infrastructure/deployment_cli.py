"""Operator entry point for immutable Finance deployment transactions."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

from finance_assistant_infrastructure.environment import (
    FinanceEnvironmentError,
    load_finance_environment,
)
from finance_assistant_infrastructure.gcp_project import (
    GcloudCommandRunner,
    GcpProjectLifecycle,
    ProjectConfiguration,
    ProjectConfigurationError,
    ProjectOperationError,
    load_project_environment,
)
from finance_assistant_infrastructure.operator_records import (
    DEFAULT_OPERATOR_RECORDS_ROOT,
    REPO_ROOT,
    DeploymentIntent,
    OperatorRecordError,
    OperatorRecordStore,
    QualificationKind,
    build_deployment_intent,
    build_runtime_profile,
    inspect_repository_state,
)

DEFAULT_PROJECT_ENVIRONMENT_FILE = REPO_ROOT / ".env" / ".gcp.env"
DEFAULT_FINANCE_ENVIRONMENT_FILE = REPO_ROOT / ".env" / ".finance.env"


def _accept(prompt: str) -> bool:
    """Accept only an explicit y/yes terminal response."""

    try:
        answer = input(prompt)
    except (EOFError, KeyboardInterrupt):
        return False
    return answer.strip().lower() in {"y", "yes"}


def _confirm_readiness_access(
    *,
    project_id: str,
    qualification_kind: str,
) -> bool:
    """Request approval before reading the active gcloud identity or project state."""

    print("FINANCE DEPLOYMENT READINESS ACCESS", file=sys.stderr)
    print(f"Finance project: {project_id}", file=sys.stderr)
    print("Target environment: staging", file=sys.stderr)
    print(f"Qualification kind: {qualification_kind.title()}", file=sys.stderr)
    print(
        "Finance will use gcloud for read-only inspection of the active CLI identity and exact "
        "selected project. It will also inspect local Git state. No cloud, Terraform, or App "
        "Platform mutation is authorized by this prompt.",
        file=sys.stderr,
    )
    return _accept("Proceed with deployment readiness inspection? [y/N] ")


def _confirm_intent(intent: DeploymentIntent) -> bool:
    """Display the exact derived intent and request approval before writing records."""

    predecessor = (
        str(intent.previous_attachment_revision)
        if intent.previous_attachment_revision is not None
        else "none"
    )
    print("FINANCE DEPLOYMENT INTENT", file=sys.stderr)
    print(f"Authenticated gcloud account: {intent.authenticated_gcloud_account}", file=sys.stderr)
    print(f"Finance project: {intent.project_id} ({intent.project_number})", file=sys.stderr)
    print(f"Target environment: {intent.target_environment}", file=sys.stderr)
    print(f"Qualification kind: {intent.qualification_kind.title()}", file=sys.stderr)
    print(f"Derived workload label: {intent.deployment_stage}", file=sys.stderr)
    print(f"Source branch: {intent.source_branch}", file=sys.stderr)
    print(f"Source revision: {intent.application_source_revision}", file=sys.stderr)
    print(f"Source clean: {str(intent.source_clean).lower()}", file=sys.stderr)
    print(f"Source pushed: {str(intent.source_pushed).lower()}", file=sys.stderr)
    if intent.source_snapshot_digest is not None:
        print(f"Local source snapshot: {intent.source_snapshot_digest}", file=sys.stderr)
    print(f"Attachment revision: {intent.attachment_revision}", file=sys.stderr)
    print(f"Previous attachment revision: {predecessor}", file=sys.stderr)
    print("Provider mode: credential_free", file=sys.stderr)
    print("Model mode: credential_free", file=sys.stderr)
    print("Attachments: api -> finance-backend /api; web -> finance-frontend /", file=sys.stderr)
    if intent.qualification_kind == "dirty":
        print(
            "Testing authority: dirty staging only; this transaction cannot qualify a Candidate "
            "or Release. GitHub-built runtime images include only an exact upstream revision, "
            "never local-only source.",
            file=sys.stderr,
        )
    print(
        "This creates one private immutable local transaction and runtime-profile record. It "
        "does not create a Terraform plan, apply Terraform, publish an image, execute a migration, "
        "register Finance, change DNS/OAuth, or bootstrap an owner.",
        file=sys.stderr,
    )
    return _accept("Create this exact deployment intent? [y/N] ")


def _active_gcloud_account(runner: GcloudCommandRunner) -> str:
    """Read exactly one active gcloud account without reflecting provider failures."""

    result = runner.run(["auth", "list", "--filter=status:ACTIVE", "--format=json"])
    if result.returncode != 0:
        raise ProjectOperationError("active gcloud account readback failed")
    try:
        value = json.loads(result.stdout)
        accounts = [
            item.get("account")
            for item in value
            if isinstance(item, dict)
            and item.get("status") == "ACTIVE"
            and isinstance(item.get("account"), str)
        ]
    except (json.JSONDecodeError, TypeError) as error:
        raise ProjectOperationError("active gcloud account readback failed") from error
    if len(accounts) != 1:
        raise ProjectOperationError("exactly one active gcloud account is required")
    return cast(str, accounts[0])


def _success_document(
    intent: DeploymentIntent,
    deployment_directory: Path,
    records_root: Path,
) -> dict[str, object]:
    """Return a bounded result without provider details or absolute local paths."""

    return {
        "application_id": intent.application_id,
        "attachment_revision": intent.attachment_revision,
        "deployment_id": intent.deployment_id,
        "deployment_stage": intent.deployment_stage,
        "operation": "deployment-intent-create",
        "qualification_kind": intent.qualification_kind,
        "record_directory": str(deployment_directory.relative_to(records_root)),
        "source_revision": intent.application_source_revision,
        "source_snapshot_digest": intent.source_snapshot_digest,
        "status": "created",
        "target_environment": intent.target_environment,
    }


def main(arguments: Sequence[str] | None = None) -> int:
    """Create one approved staging deployment intent without external mutation."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("intent-create",))
    parser.add_argument(
        "--qualification-kind",
        choices=("candidate", "release", "dirty"),
        required=True,
    )
    parser.add_argument(
        "--target-environment",
        choices=("staging",),
        default="staging",
        help="M12 permits staging only; production belongs to M13",
    )
    parser.add_argument(
        "--project-environment-file",
        type=Path,
        default=DEFAULT_PROJECT_ENVIRONMENT_FILE,
    )
    parser.add_argument(
        "--finance-environment-file",
        type=Path,
        default=DEFAULT_FINANCE_ENVIRONMENT_FILE,
    )
    parser.add_argument(
        "--records-root",
        type=Path,
        default=DEFAULT_OPERATOR_RECORDS_ROOT,
    )
    selected = parser.parse_args(arguments)
    try:
        project_environment = load_project_environment(
            os.environ,
            selected.project_environment_file,
        )
        project = ProjectConfiguration.from_environment(
            project_environment,
            require_number=True,
            require_name=False,
        )
        if project.project_number is None:
            raise OperatorRecordError("provider-assigned project number is required")
        runtime_environment = load_finance_environment(
            os.environ,
            selected.finance_environment_file,
        )
        qualification_kind = cast(QualificationKind, selected.qualification_kind)
        runtime_profile = build_runtime_profile(
            qualification_kind=qualification_kind,
            runtime_overrides=runtime_environment,
        )
        if not _confirm_readiness_access(
            project_id=project.project_id,
            qualification_kind=qualification_kind,
        ):
            raise OperatorRecordError("deployment readiness inspection was not approved")

        gcloud = GcloudCommandRunner()
        account = _active_gcloud_account(gcloud)
        project_result = GcpProjectLifecycle(gcloud).check(project)
        repository = inspect_repository_state(
            repository_root=REPO_ROOT,
            allow_dirty=qualification_kind == "dirty",
        )
        store = OperatorRecordStore(selected.records_root)
        previous = store.latest_attachment_revision()
        if qualification_kind == "release" and not store.has_candidate_transaction():
            raise OperatorRecordError(
                "Release intent requires a prior local Candidate deployment transaction"
            )
        intent = build_deployment_intent(
            qualification_kind=qualification_kind,
            repository_state=repository,
            project_id=project_result.readback.project_id,
            project_number=project_result.readback.project_number,
            authenticated_gcloud_account=account,
            previous_attachment_revision=previous,
            runtime_profile=runtime_profile,
            approved_at=datetime.now(UTC),
        )
        if not _confirm_intent(intent):
            raise OperatorRecordError("deployment intent was not approved")
        directory = store.write_intent(intent, runtime_profile)
    except (
        FinanceEnvironmentError,
        OperatorRecordError,
        ProjectConfigurationError,
        ProjectOperationError,
        ValueError,
    ) as error:
        print(f"Finance deployment operation refused: {error}", file=sys.stderr)
        return 2

    result = _success_document(intent, directory, selected.records_root)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
