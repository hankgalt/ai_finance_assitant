"""Qualify one exact accepted-main owner-only live App Platform staging Release.

The operator reuses the Finance-owned Candidate journey's registration, target, provider, product,
privacy, and cleanup checks but accepts only an immutable `release` transaction with the complete
live profile. Success writes one distinct least-data Release result. The operator performs no
infrastructure apply, provider transition, owner creation, App Platform mutation, generation
rollback, or restoration.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from pydantic import ValidationError

from finance_assistant_infrastructure.candidate_qualification import (
    CandidateQualificationError,
    qualify_release,
)
from finance_assistant_infrastructure.cloud_run_readback import CloudRunReadbackError
from finance_assistant_infrastructure.database_privileges_operator import (
    DatabasePrivilegeOperatorError,
)
from finance_assistant_infrastructure.deployment_profile import LiveProviderRequirements
from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
from finance_assistant_infrastructure.gcp_project import ProjectOperationError
from finance_assistant_infrastructure.migration_operator import MigrationOperatorError
from finance_assistant_infrastructure.operator_diagnostics import (
    OperatorDiagnostics,
    OperatorDiagnosticsError,
    debug_enabled,
    read_approval,
)
from finance_assistant_infrastructure.operator_records import (
    DEFAULT_OPERATOR_RECORDS_ROOT,
    RELEASE_QUALIFICATION_RESULT_RELATIVE_PATH,
    OperatorRecordError,
    OperatorRecordStore,
)
from finance_assistant_infrastructure.registration_verification import (
    RegistrationVerificationError,
)
from finance_assistant_infrastructure.resolution_cli import ResolutionError


def _confirm(
    *,
    deployment_id: str,
    source_revision: str,
    attachment_revision: int,
    apps_platform_repository: Path,
    platform_source_revision: str,
    integration_bundle_digest: str,
    live_requirements: LiveProviderRequirements,
) -> bool:
    """Display exact scope and cost-bearing effects before the owner approves the journey."""

    print("FINANCE APP PLATFORM RELEASE QUALIFICATION")
    print(f"Deployment ID: {deployment_id}")
    print(f"Finance source revision: {source_revision}")
    print(f"Attachment revision: {attachment_revision}")
    print("Qualification kind: release")
    print(f"App Platform repository: {apps_platform_repository}")
    print(f"Accepted App Platform source revision: {platform_source_revision}")
    print(f"Platform Integration Bundle digest: {integration_bundle_digest}")
    print("Route: https://apps-staging.comfforts.com/finance_assistant")
    print("Profile: live/openai_live")
    print(
        "Live providers: "
        f"model=openai/{live_requirements.model.model}, "
        f"market={live_requirements.market.provider}, news=tavily"
    )
    print(
        "Request budgets: "
        f"model={live_requirements.model.request_budget_per_run}/run, "
        f"market={live_requirements.market.request_budget_per_operation}/operation, "
        f"news={live_requirements.news.request_budget_per_run}/run"
    )
    print("Persistence: immutable staging Release result")
    print(
        "This journey makes bounded calls to all three configured live providers and may consume "
        "provider quota."
    )
    print("It reads Finance and App Platform state and creates then deletes synthetic app data.")
    print(
        "It does not apply infrastructure, change providers, create an owner, mutate App Platform, "
        "or exercise generation rollback/restoration."
    )
    try:
        answer = read_approval(
            "Run the owner-authenticated live Release qualification journey? [y/N] "
        )
    except EOFError:
        return False
    return answer.strip().lower() in {"y", "yes"}


def main(arguments: Sequence[str] | None = None) -> int:
    """Run the approval-gated Release operator and print bounded terminal identifiers."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deployment-id", required=True)
    parser.add_argument("--apps-platform-repository", type=Path, required=True)
    parser.add_argument("--records-root", type=Path, default=DEFAULT_OPERATOR_RECORDS_ROOT)
    parser.add_argument("--debug", action="store_true")
    selected = parser.parse_args(arguments)
    diagnostics: OperatorDiagnostics | None = None
    try:
        active_diagnostics = OperatorDiagnostics(
            "release-qualification",
            debug=debug_enabled(selected.debug, os.environ),
        )
        diagnostics = active_diagnostics
        store = OperatorRecordStore(selected.records_root)
        directory = store.find_deployment(selected.deployment_id)
        intent = store.load_intent(directory)
        if intent.qualification_kind != "release":
            raise CandidateQualificationError(
                "Release qualification requires an immutable Release transaction"
            )
        profile = store.load_runtime_profile(directory)
        if (profile.provider_mode, profile.model_mode) != ("live", "openai_live"):
            raise CandidateQualificationError(
                "M12-W6 Release qualification requires the live/openai_live profile"
            )
        preflight = store.load_preflight_result(directory)
        if preflight.live_requirements is None:
            raise CandidateQualificationError(
                "Release qualification requires bound live-provider requirements"
            )
        if not selected.apps_platform_repository.is_absolute():
            raise CandidateQualificationError("App Platform repository path must be absolute")
        integration = store.load_platform_integration(directory)
        if (
            integration.platform_source_authority != "accepted"
            or integration.qualification_status != "qualified"
        ):
            raise CandidateQualificationError(
                "Release qualification requires an accepted, qualified App Platform source"
            )
        result_path = directory / RELEASE_QUALIFICATION_RESULT_RELATIVE_PATH
        result_exists = result_path.exists() or result_path.is_symlink()
        execution = qualify_release(
            store=store,
            deployment_id=selected.deployment_id,
            apps_platform_repository=selected.apps_platform_repository,
            approved=result_exists
            or _confirm(
                deployment_id=selected.deployment_id,
                source_revision=intent.application_source_revision,
                attachment_revision=intent.attachment_revision,
                apps_platform_repository=selected.apps_platform_repository,
                platform_source_revision=integration.platform_source_revision,
                integration_bundle_digest=integration.integration_bundle_digest,
                live_requirements=preflight.live_requirements,
            ),
            diagnostics=active_diagnostics,
        )
    except (
        CandidateQualificationError,
        CloudRunReadbackError,
        DatabasePrivilegeOperatorError,
        MigrationOperatorError,
        OperatorDiagnosticsError,
        OperatorRecordError,
        ProjectOperationError,
        RegistrationVerificationError,
        ResolutionError,
        UnexpectedInfrastructureError,
        ValidationError,
        ValueError,
    ) as error:
        print(f"Finance App Platform Release qualification refused: {error}", file=sys.stderr)
        return 2
    except Exception as error:
        if diagnostics is None:
            diagnostics = OperatorDiagnostics("release-qualification")
        unexpected = diagnostics.unexpected("entrypoint", error)
        print(f"Finance App Platform Release qualification failed: {unexpected}", file=sys.stderr)
        return 3
    print(
        json.dumps(
            {
                "active_revision_name": execution.result.active_revision_name,
                "deployment_id": execution.result.deployment_id,
                "generation": execution.result.registration_generation,
                "generation_digest": execution.result.registration_generation_digest,
                "operation": "app-platform-release-qualify",
                "persistence": execution.persistence,
                "source_revision": execution.result.application_source_revision,
                "status": execution.result.status,
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
