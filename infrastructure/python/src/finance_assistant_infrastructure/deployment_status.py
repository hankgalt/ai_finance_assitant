"""Report the Finance staging deployment serving on the two Finance Cloud Run services."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

from pydantic import ValidationError

from finance_assistant_infrastructure.attachments import (
    DEFAULT_PROJECT_ENVIRONMENT_FILE,
    FinanceAttachmentReadback,
)
from finance_assistant_infrastructure.cloud_run_readback import (
    CloudRunReadbackError,
    GcloudCloudRunProvider,
    ServingRevision,
    SubprocessCommandRunner,
)
from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
from finance_assistant_infrastructure.gcp_project import (
    PROJECT_ID_PATTERN,
    ProjectConfigurationError,
    load_project_environment,
)
from finance_assistant_infrastructure.operator_diagnostics import (
    OperatorDiagnostics,
    OperatorDiagnosticsError,
    debug_enabled,
)
from finance_assistant_infrastructure.operator_records import (
    ATTACHMENT_READBACK_RELATIVE_PATH,
    QUALIFICATION_RESULT_RELATIVE_PATH,
    RELEASE_QUALIFICATION_RESULT_RELATIVE_PATH,
    DeploymentIntent,
    OperatorRecordError,
    OperatorRecordStore,
    QualificationKind,
    read_private_json,
)

AcceptanceStatus = Literal["accepted", "candidate", "diagnostic", "release_unverified"]
QualificationStatus = Literal["qualified", "not_recorded", "unverified", "not_applicable"]


class DeploymentStatusError(RuntimeError):
    """The active Finance staging deployment cannot be established safely."""


@dataclass(frozen=True, slots=True)
class DeploymentStatus:
    """One live Finance deployment's identity and recorded qualification outcome."""

    deployment_id: str
    source_commit: str
    deployment_kind: QualificationKind
    acceptance_status: AcceptanceStatus
    qualification_status: QualificationStatus
    qualified_registration_generation: int | None


@dataclass(frozen=True, slots=True)
class _FinanceServices:
    """The API and web services derived from validated staging attachment evidence."""

    project_number: str
    region: str
    api: str
    web: str


@dataclass(frozen=True, slots=True)
class _PublishedDeployment:
    """A local transaction with matching publication and complete two-target readback."""

    directory: Path
    intent: DeploymentIntent
    services: _FinanceServices
    readback: FinanceAttachmentReadback


def _serving_pair(
    services: _FinanceServices, project_id: str, provider: GcloudCloudRunProvider
) -> tuple[ServingRevision, ServingRevision]:
    """Read both Finance serving revisions in API and web order from the exact project."""

    return (
        provider.read_serving_revision(
            service_name=services.api,
            project_id=project_id,
            project_number=services.project_number,
            region=services.region,
        ),
        provider.read_serving_revision(
            service_name=services.web,
            project_id=project_id,
            project_number=services.project_number,
            region=services.region,
        ),
    )


def _published_deployments(
    store: OperatorRecordStore, project_id: str, diagnostics: OperatorDiagnostics
) -> list[_PublishedDeployment]:
    """Read valid local publications and derive their exact Finance Cloud Run target pair.

    Only staging records for the configured project with a complete attachment readback bound
    to the intent and publication can enter the live comparison. Unrelated, incomplete or invalid
    records supply no authority. The directory search and validation perform no writes.
    """

    try:
        paths = tuple((store.root / "staging").glob(f"*/*/{ATTACHMENT_READBACK_RELATIVE_PATH}"))
    except OSError as error:
        raise DeploymentStatusError("Finance staging records could not be listed") from error
    except Exception as error:
        raise diagnostics.unexpected("list-staging-records", error) from error
    deployments: list[_PublishedDeployment] = []
    for path in paths:
        directory = path.parent.parent
        try:
            intent = store.load_intent(directory)
            if intent.project_id != project_id or path.parent.is_symlink():
                continue
            readback = FinanceAttachmentReadback.model_validate(
                read_private_json(path, "Finance attachment readback")
            )
            publication = store.load_image_publication(directory)
            prefix = (
                f"urn:comfforts:app-platform:gcp:cloud-run:"
                f"{intent.project_number}:{publication.region}:"
            )
            if (
                readback.platform_environment != "staging"
                or readback.application_source_revision != intent.application_source_revision
                or readback.attachment_revision != intent.attachment_revision
                or tuple(target.image for target in readback.targets)
                != (publication.backend_image, publication.frontend_image)
                or any(
                    target.application_project_id != project_id
                    or target.environment_label != intent.deployment_stage
                    or not target.resource_reference.startswith(prefix)
                    for target in readback.targets
                )
            ):
                continue
            api, web = readback.targets
            services = _FinanceServices(
                intent.project_number,
                publication.region,
                api.resource_reference.removeprefix(prefix),
                web.resource_reference.removeprefix(prefix),
            )
            deployments.append(_PublishedDeployment(directory, intent, services, readback))
        except (OperatorRecordError, ValidationError, UnicodeError):
            continue
        except Exception as error:
            raise diagnostics.unexpected("read-finance-deployment", error) from error
    return deployments


def _qualification_result(
    store: OperatorRecordStore,
    directory: Path,
    intent: DeploymentIntent,
    diagnostics: OperatorDiagnostics,
) -> tuple[QualificationStatus, int | None]:
    """Read the selected deployment's validated Finance qualification and recorded generation."""

    if intent.qualification_kind == "dirty":
        return "not_applicable", None
    release = intent.qualification_kind == "release"
    path = directory / (
        RELEASE_QUALIFICATION_RESULT_RELATIVE_PATH
        if release
        else QUALIFICATION_RESULT_RELATIVE_PATH
    )
    try:
        path.lstat()
    except FileNotFoundError:
        return "not_recorded", None
    except OSError:
        return "unverified", None
    except Exception as error:
        raise diagnostics.unexpected("find-qualification-result", error) from error
    try:
        result = (
            store.load_release_qualification(directory)
            if release
            else store.load_candidate_qualification(directory)
        )
    except (OperatorRecordError, ValidationError, UnicodeError):
        return "unverified", None
    except Exception as error:
        raise diagnostics.unexpected("read-qualification-result", error) from error
    return result.status, result.registration_generation


def read_deployment_status(
    *,
    store: OperatorRecordStore,
    project_id: str,
    provider: GcloudCloudRunProvider,
    diagnostics: OperatorDiagnostics,
) -> DeploymentStatus:
    """Resolve one currently serving Finance staging deployment without changing any state."""

    if PROJECT_ID_PATTERN.fullmatch(project_id) is None:
        raise ProjectConfigurationError("FA_GCP_PROJECT_ID is required and must be exact")
    deployments = _published_deployments(store, project_id, diagnostics)
    services = {deployment.services for deployment in deployments}
    if len(services) != 1:
        raise DeploymentStatusError(
            "Finance staging records must identify exactly one Cloud Run service pair"
        )
    (service_pair,) = services
    serving = _serving_pair(service_pair, project_id, provider)
    matches = [
        deployment
        for deployment in deployments
        if all(
            target.latest_ready_revision == observed.name and target.image in observed.images
            for target, observed in zip(deployment.readback.targets, serving, strict=True)
        )
    ]
    if len(matches) != 1:
        raise DeploymentStatusError(
            "serving targets do not match exactly one local Finance deployment"
        )
    (deployment,) = matches
    intent = deployment.intent
    qualification, qualified_generation = _qualification_result(
        store, deployment.directory, intent, diagnostics
    )
    if _serving_pair(service_pair, project_id, provider) != serving:
        raise DeploymentStatusError("Finance Cloud Run traffic changed during status")
    acceptance: AcceptanceStatus
    if intent.qualification_kind == "release":
        acceptance = "accepted" if qualified_generation is not None else "release_unverified"
    elif intent.qualification_kind == "candidate":
        acceptance = "candidate"
    else:
        acceptance = "diagnostic"
    return DeploymentStatus(
        intent.deployment_id,
        intent.application_source_revision,
        intent.qualification_kind,
        acceptance,
        qualification,
        qualified_generation,
    )


def read_configured_deployment_status(
    store: OperatorRecordStore, diagnostics: OperatorDiagnostics
) -> DeploymentStatus:
    """Resolve serving Finance targets in the configured staging project using read-only access."""

    environment = load_project_environment(
        os.environ, DEFAULT_PROJECT_ENVIRONMENT_FILE, diagnostics=diagnostics
    )
    return read_deployment_status(
        store=store,
        project_id=environment.get("FA_GCP_PROJECT_ID", "").strip(),
        provider=GcloudCloudRunProvider(SubprocessCommandRunner(diagnostics=diagnostics)),
        diagnostics=diagnostics,
    )


def main(arguments: Sequence[str] | None = None) -> int:
    """Print the bounded status as JSON, or return an expected or unexpected failure."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(arguments)
    diagnostics = OperatorDiagnostics("deployment-status")
    try:
        diagnostics = OperatorDiagnostics(
            "deployment-status", debug=debug_enabled(False, os.environ)
        )
        result = read_configured_deployment_status(OperatorRecordStore(), diagnostics)
    except (
        CloudRunReadbackError,
        DeploymentStatusError,
        OperatorDiagnosticsError,
        OperatorRecordError,
        ProjectConfigurationError,
    ) as error:
        print(f"Finance deployment status refused: {error}", file=sys.stderr)
        return 2
    except UnexpectedInfrastructureError as error:
        print(f"Finance deployment status failed: {error}", file=sys.stderr)
        return 1
    except Exception as error:
        unexpected = diagnostics.unexpected("entry-point", error)
        print(f"Finance deployment status failed: {unexpected}", file=sys.stderr)
        return 1
    print(json.dumps(asdict(result), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
