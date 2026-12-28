"""Operator entry point for immutable Finance deployment transactions."""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import sys
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

from finance_assistant_infrastructure.deployment_profile import (
    deployment_profile_effects_review,
    provider_credential_metadata_review,
)
from finance_assistant_infrastructure.environment import (
    DEPLOYMENT_PROFILE_ENVIRONMENT_KEYS,
    FinanceEnvironmentError,
    load_finance_environment,
)
from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
from finance_assistant_infrastructure.gcp_project import (
    GcloudCommandRunner,
    GcpProjectLifecycle,
    ProjectConfiguration,
    ProjectConfigurationError,
    ProjectOperationError,
    load_project_environment,
)
from finance_assistant_infrastructure.operator_diagnostics import (
    OperatorDiagnostics,
    OperatorDiagnosticsError,
    debug_enabled,
    read_approval,
)
from finance_assistant_infrastructure.operator_records import (
    DEFAULT_OPERATOR_RECORDS_ROOT,
    REPO_ROOT,
    DeploymentIntent,
    OperatorRecordError,
    OperatorRecordStore,
    PreflightResultSelection,
    QualificationKind,
    RepositoryState,
    build_deployment_intent,
    build_runtime_profile,
    inspect_repository_state,
)

DEFAULT_PROJECT_ENVIRONMENT_FILE = REPO_ROOT / ".env" / ".gcp.env"
DEFAULT_FINANCE_ENVIRONMENT_FILE = REPO_ROOT / ".env" / ".finance.env"


def _runtime_overrides_from_finance_environment(values: Mapping[str, str]) -> dict[str, str]:
    """Return only safe runtime overrides, excluding every Stage 1 selector.

    The selected durable preflight result is the sole deployment-profile authority for intent
    creation. Values in ``.finance.env`` may have changed since that result was produced, so this
    function neither validates nor reapplies provider, model, predecessor, or secret-version
    selectors. It performs no file, prompt, record, provider, or mutation operation and does not
    change the caller's mapping.
    """

    return {
        key: value
        for key, value in values.items()
        if key not in DEPLOYMENT_PROFILE_ENVIRONMENT_KEYS
    }


def _accept(prompt: str) -> bool:
    """Accept only explicit y/yes, treat EOF as refusal, and preserve interrupts."""

    try:
        answer = read_approval(prompt)
    except EOFError:
        return False
    return answer.strip().lower() in {"y", "yes"}


def _confirm_readiness_access(
    *,
    project_id: str,
    qualification_kind: str,
) -> bool:
    """Request approval before reading the active gcloud identity or project state."""

    print("FINANCE DEPLOYMENT INTENT READINESS REVIEW", file=sys.stderr)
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
    print(f"Provider mode: {intent.provider_mode or 'credential_free (legacy)'}", file=sys.stderr)
    print(f"Model mode: {intent.model_mode or 'credential_free (legacy)'}", file=sys.stderr)
    if intent.preflight_result_digest is not None:
        print(f"Preflight result digest: {intent.preflight_result_digest}", file=sys.stderr)
    print("Attachments: api -> finance-backend /api; web -> finance-frontend /", file=sys.stderr)
    if intent.qualification_kind == "dirty":
        print(
            "Testing authority: dirty staging only; this transaction cannot qualify a Candidate "
            "or Release. GitHub-built runtime images include only an exact upstream revision, "
            "never local-only source.",
            file=sys.stderr,
        )
    print(
        "This creates one private immutable local transaction, runtime-profile record, and bound "
        "preflight input. It does not create a Terraform plan, apply Terraform, publish an image, "
        "execute a migration, register Finance, change DNS/OAuth, or bootstrap an owner.",
        file=sys.stderr,
    )
    return _accept("Create this exact deployment intent? [y/N] ")


def _confirm_preflight_result(
    selection: PreflightResultSelection,
    *,
    records_root: Path,
) -> bool:
    """Display the selected durable Stage 1 values and require explicit approval to use them.

    The presentation identifies the canonical relative history path and digest,
    source/project/kind, resolved profile, live provider selection, protected credential-metadata
    status, predecessor proof, and planned effects. Provider account references, Secret Manager
    identifiers, and exact numeric selectors remain in the private record and are never reflected
    to terminal output. The function reads no files, prompts once, and performs no provider or
    mutation action.
    """

    result = selection.result
    print("FINANCE PREFLIGHT RESULT", file=sys.stderr)
    print(f"Record: {selection.path.relative_to(records_root)}", file=sys.stderr)
    print(f"Record digest: {selection.digest}", file=sys.stderr)
    print(f"Resolved at: {result.resolved_at.isoformat()}", file=sys.stderr)
    print(f"Qualification kind: {result.qualification_kind.title()}", file=sys.stderr)
    print(f"Source revision: {result.application_source_revision}", file=sys.stderr)
    if result.source_snapshot_digest is not None:
        print(f"Local source snapshot: {result.source_snapshot_digest}", file=sys.stderr)
    print(f"Finance project: {result.project_id} ({result.project_number})", file=sys.stderr)
    print(f"Provider mode: {result.provider_mode}", file=sys.stderr)
    print(f"Model mode: {result.model_mode}", file=sys.stderr)
    print(f"Provider policy digest: {result.provider_policy_digest}", file=sys.stderr)
    if result.live_provider_configuration_digest is not None:
        print(
            f"Live-provider configuration digest: {result.live_provider_configuration_digest}",
            file=sys.stderr,
        )
    if result.live_requirements is not None:
        requirements = result.live_requirements
        print(
            "Live providers: "
            f"model={requirements.model.provider}/{requirements.model.model}; "
            f"market={requirements.market.provider}; news={requirements.news.provider}",
            file=sys.stderr,
        )
        print(
            "Provider accounts: model, market, and news configured; references redacted; "
            f"model tier={requirements.model.usage_tier}; "
            f"market plan={requirements.market.plan}, "
            f"entitlement={requirements.market.entitlement}; "
            f"news plan={requirements.news.plan}, entitlement={requirements.news.entitlement}",
            file=sys.stderr,
        )
        print(f"Rights reviewed at: {requirements.rights_reviewed_at.isoformat()}", file=sys.stderr)
        print(
            "Provider policies: "
            f"model outbound={requirements.model.outbound_data_policy}; "
            f"market display={requirements.market.display_policy}, "
            f"retention={requirements.market.retention_policy}, "
            f"outbound={requirements.market.outbound_data_policy}; "
            f"news display={requirements.news.display_policy}, "
            f"retention={requirements.news.retention_policy}, "
            f"outbound={requirements.news.outbound_data_policy}; "
            "automatic fallback=disabled; feature entitlement=not implemented",
            file=sys.stderr,
        )
        print(
            "Request limits: "
            f"model/run={requirements.model.request_budget_per_run}; "
            f"market/operation={requirements.market.request_budget_per_operation}; "
            f"market/minute={requirements.market.requests_per_minute}; "
            f"news/run={requirements.news.request_budget_per_run}; "
            f"news/minute={requirements.news.requests_per_minute}; "
            f"run deadline={requirements.run_deadline_seconds}s",
            file=sys.stderr,
        )
        print(
            "Cost limits: "
            f"model=${requirements.model.monthly_usd_hard_limit}/month; "
            f"market=${requirements.market.monthly_usd_hard_limit}/month; "
            f"news={requirements.news.monthly_credits} credits and "
            f"${requirements.news.monthly_usd_hard_limit}/month",
            file=sys.stderr,
        )
        print(
            f"Credential-free predecessor: {result.predecessor_deployment_id} "
            f"({result.predecessor_activation_digest})",
            file=sys.stderr,
        )
        for check in result.secret_version_checks:
            print(
                "Provider credential metadata: " + provider_credential_metadata_review(check),
                file=sys.stderr,
            )
    effects = deployment_profile_effects_review(result.provider_mode)
    print(
        "Expected effects (protected values redacted): "
        f"foundation={effects['foundation_provider_credential_metadata']}; "
        f"runtime={effects['runtime_provider_credential_bindings']}; "
        f"IAM={effects['backend_provider_credential_access']}; "
        f"provider configuration={effects['provider_runtime_configuration']}",
        file=sys.stderr,
    )
    return _accept("Use this exact preflight result for deployment intent? [y/N] ")


def _validate_preflight_result(
    selection: PreflightResultSelection,
    *,
    qualification_kind: QualificationKind,
    repository: RepositoryState,
    project_id: str,
    project_number: str,
) -> None:
    """Require the newest Stage 1 result to match current source, project, and intent kind.

    The caller supplies already validated repository and project readback. This function performs
    no file, environment, prompt, provider, or mutation operation and never falls back to an older
    result when the newest record is stale or incompatible.
    """

    result = selection.result
    bindings = {
        "qualification kind": result.qualification_kind == qualification_kind,
        "source revision": result.application_source_revision == repository.revision,
        "source snapshot": result.source_snapshot_digest == repository.source_snapshot_digest,
        "project ID": result.project_id == project_id,
        "project number": result.project_number == project_number,
    }
    failures = sorted(name for name, valid in bindings.items() if not valid)
    if failures:
        raise OperatorRecordError(
            "newest preflight result is stale or incompatible: " + ", ".join(failures)
        )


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
        "provider_mode": intent.provider_mode,
        "model_mode": intent.model_mode,
        "preflight_result_digest": intent.preflight_result_digest,
        "qualification_kind": intent.qualification_kind,
        "record_directory": str(deployment_directory.relative_to(records_root)),
        "source_revision": intent.application_source_revision,
        "source_snapshot_digest": intent.source_snapshot_digest,
        "status": "created",
        "target_environment": intent.target_environment,
    }


def _write_result_file(
    path: Path,
    document: Mapping[str, object],
    diagnostics: OperatorDiagnostics,
) -> None:
    """Write one bounded machine result to an absolute, new, mode-0600 file.

    The optional file is an ephemeral caller-owned transport separate from the durable deployment
    transaction. It is created only after the intent succeeds, never overwrites an existing path,
    contains exactly the same bounded JSON printed by the CLI, and records no provider payload or
    secret. Expected filesystem refusals become ``OperatorRecordError``; an unforeseen filesystem
    exception is recorded once through the infrastructure diagnostic boundary.
    """

    if not path.is_absolute():
        raise OperatorRecordError("deployment result file path must be absolute")
    rendered = json.dumps(document, indent=2, sort_keys=True, allow_nan=False) + "\n"
    descriptor: int | None = None
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            descriptor = None
            output.write(rendered)
    except FileExistsError as error:
        raise OperatorRecordError("deployment result file already exists") from error
    except OSError as error:
        with contextlib.suppress(OSError):
            path.unlink(missing_ok=True)
        raise OperatorRecordError("deployment result file could not be created") from error
    except Exception as error:
        with contextlib.suppress(OSError):
            path.unlink(missing_ok=True)
        raise diagnostics.unexpected("write-result-file", error) from error
    finally:
        if descriptor is not None:
            with contextlib.suppress(OSError):
                os.close(descriptor)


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
    parser.add_argument(
        "--result-file",
        type=Path,
        help="Write the bounded success document to one new absolute mode-0600 file.",
    )
    selected = parser.parse_args(arguments)
    diagnostics: OperatorDiagnostics | None = None
    try:
        active_diagnostics = OperatorDiagnostics(
            "deployment-intent",
            debug=debug_enabled(False, os.environ),
        )
        diagnostics = active_diagnostics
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
        runtime_environment = _runtime_overrides_from_finance_environment(
            load_finance_environment(
                os.environ,
                selected.finance_environment_file,
            )
        )
        qualification_kind = cast(QualificationKind, selected.qualification_kind)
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
        preflight = store.latest_preflight_result(
            qualification_kind,
            diagnostics=active_diagnostics,
        )
        _validate_preflight_result(
            preflight,
            qualification_kind=qualification_kind,
            repository=repository,
            project_id=project_result.readback.project_id,
            project_number=project_result.readback.project_number,
        )
        if not _confirm_preflight_result(preflight, records_root=selected.records_root):
            raise OperatorRecordError("selected preflight result was not approved")
        runtime_profile = build_runtime_profile(
            qualification_kind=qualification_kind,
            runtime_overrides=runtime_environment,
            preflight_result=preflight.result,
            preflight_result_digest=preflight.digest,
        )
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
            preflight_result=preflight.result,
        )
        if not _confirm_intent(intent):
            raise OperatorRecordError("deployment intent was not approved")
        directory = store.write_intent(intent, runtime_profile, preflight.result)
        result = _success_document(intent, directory, selected.records_root)
        if selected.result_file is not None:
            _write_result_file(selected.result_file, result, active_diagnostics)
    except UnexpectedInfrastructureError as error:
        print(f"Finance deployment operation failed: {error}", file=sys.stderr)
        return 3
    except (
        FinanceEnvironmentError,
        OperatorDiagnosticsError,
        OperatorRecordError,
        ProjectConfigurationError,
        ProjectOperationError,
        ValueError,
    ) as error:
        print(f"Finance deployment operation refused: {error}", file=sys.stderr)
        return 2
    except Exception as error:
        if diagnostics is None:
            diagnostics = OperatorDiagnostics("deployment-intent")
        unexpected = diagnostics.unexpected("entrypoint", error)
        print(f"Finance deployment operation failed: {unexpected}", file=sys.stderr)
        return 3

    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
