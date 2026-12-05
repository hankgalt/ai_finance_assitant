"""Qualify one exact owner-only credential-free App Platform Candidate.

The operator composes existing Finance seams: immutable transaction/source validation, read-only
App Platform registration verification, all-or-none Cloud Run readback, Cloud SQL cleanup and
migration readback, Secret Manager version-state readback, denial probes, and the deployed headed
Playwright journey. The credential-free browser journey receives the exact synthetic market-data
fixture window instead of depending on the operator workstation date. It performs no
infrastructure apply, provider-profile transition, owner creation, App Platform mutation, or
generation rollback. Raw provider documents, browser state, identity values, prompts, and
application values remain ephemeral and are never retained.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import subprocess
import sys
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal, Protocol, cast
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from pydantic import AwareDatetime, BaseModel, ConfigDict, ValidationError

from finance_assistant_infrastructure.attachment_cli import validated_attachment_inputs
from finance_assistant_infrastructure.attachments import (
    FinanceAttachmentReadback,
    FinanceMigrationReadback,
)
from finance_assistant_infrastructure.cloud_run_readback import (
    CloudRunReadbackError,
    CompleteAttachmentPosture,
    GcloudCloudRunProvider,
    SubprocessCommandRunner,
    environment_variable_names,
    read_complete_attachment_posture,
    target_uri,
)
from finance_assistant_infrastructure.database_privileges_operator import (
    DatabasePrivilegeOperatorError,
    validate_qualification_privilege_cleanup,
)
from finance_assistant_infrastructure.detachment import (
    DestructionExpectation,
    DetachmentRefusal,
    run_guarded_target_destruction,
)
from finance_assistant_infrastructure.errors import UnexpectedInfrastructureError
from finance_assistant_infrastructure.gcp_project import (
    CommandResult,
    GcloudCommandRunner,
    ProjectOperationError,
)
from finance_assistant_infrastructure.integration_input import (
    FinanceInfrastructureIntegrationInput,
    document_digest,
)
from finance_assistant_infrastructure.migration_operator import (
    MigrationOperatorError,
    execution_name,
)
from finance_assistant_infrastructure.operator_diagnostics import (
    OperatorDiagnostics,
    OperatorDiagnosticsError,
    debug_enabled,
)
from finance_assistant_infrastructure.operator_records import (
    ATTACHMENT_READBACK_RELATIVE_PATH,
    DATABASE_PRIVILEGE_RESULT_RELATIVE_PATH,
    DEFAULT_OPERATOR_RECORDS_ROOT,
    KNOWLEDGE_EVIDENCE_RELATIVE_PATH,
    KNOWLEDGE_OPERATION_RELATIVE_PATH,
    MIGRATION_READBACK_RELATIVE_PATH,
    QUALIFICATION_RESULT_RELATIVE_PATH,
    REPO_ROOT,
    CandidateQualificationOutcome,
    CandidateQualificationResult,
    KnowledgeReleaseOperationRecord,
    OperatorRecordError,
    OperatorRecordStore,
    file_digest,
    read_attachment_resolution,
    read_private_json,
    verify_repository_source,
)
from finance_assistant_infrastructure.registration_verification import (
    RegistrationVerification,
    RegistrationVerificationError,
    verify_platform_registration,
)
from finance_assistant_infrastructure.resolution_cli import ResolutionError, build_resolution

TARGET_ORIGIN = "https://apps-staging.comfforts.com"
CREDENTIAL_FREE_MARKET_START_DATE = "2026-10-23"
CREDENTIAL_FREE_MARKET_END_DATE = "2026-10-26"
RUNTIME_SECRET_ID = "finance-staging-qdrant-runtime-api-key"
RELEASE_SECRET_ID = "finance-staging-qdrant-release-api-key"
QUALIFICATION_LIMITATIONS = (
    "owner-only Candidate qualification; ordinary-user admission remains unqualified",
    "live providers are not enabled or called by this credential-free result",
    "whole-generation rollback and restoration are deferred to the Slice 6 entry gate",
)
_LIVE_PROVIDER_CREDENTIAL_ENVIRONMENT_NAMES = frozenset(
    {
        "AIFA_ALPHA_VANTAGE_API_KEY",
        "AIFA_MASSIVE_API_KEY",
        "AIFA_OPENAI_API_KEY",
        "AIFA_TAVILY_API_KEY",
        "OPENAI_API_KEY",
    }
)


class CandidateQualificationError(RuntimeError):
    """Raised when an exact Candidate cannot produce complete secret-free EVAL-21 evidence."""


class _ClosedModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class _BrowserAccess(_ClosedModel):
    identity_mode: Literal["app_platform"]
    active_owner_verified: Literal[True]
    anonymous: Literal["denied_by_operator_readback"]
    direct_origin: Literal["denied_by_operator_readback"]


class _BrowserImages(_ClosedModel):
    backend: str
    frontend: str


class _BrowserProviderBoundary(_ClosedModel):
    provider_mode: Literal["credential_free"]
    model_mode: Literal["credential_free"]
    live_provider_secrets_present: Literal[False]


class _BrowserJourneys(_ClosedModel):
    owner_app_platform_identity: Literal["passed"]
    managed_readiness_and_active_knowledge: Literal["passed"]
    assistant_run_and_sse_replay: Literal["passed"]
    portfolio_import_snapshot_and_context: Literal["passed"]
    credential_free_market_provenance: Literal["passed"]
    goal_projection: Literal["passed"]
    history_archive_and_delete: Literal["passed"]
    inspector_run_event_reconciliation: Literal["passed"]
    accessibility_critical_views: Literal["passed_no_serious_or_critical_axe_findings"]
    synthetic_state_cleanup: Literal["passed"]


class BrowserQualificationResult(_ClosedModel):
    """Ephemeral least-data Playwright result consumed and removed by the operator."""

    schema_version: Literal["2"]
    status: Literal["qualified"]
    qualification_revision: str
    generated_at: AwareDatetime
    route_intent: Literal["/finance_assistant"]
    access: _BrowserAccess
    deployed_images: _BrowserImages
    provider_boundary: _BrowserProviderBoundary
    journeys: _BrowserJourneys
    cleanup: Literal["passed"]
    secret_payloads_recorded: Literal[False]
    identity_values_recorded: Literal[False]
    browser_state_recorded: Literal[False]


@dataclass(frozen=True, slots=True)
class CandidateQualificationExecution:
    """Terminal result plus whether the immutable record was created or reused."""

    result: CandidateQualificationResult
    persistence: Literal["created", "unchanged"]


class HttpDenialProbe(Protocol):
    """Read one unauthenticated URL without following redirects or retaining content."""

    def status(self, url: str) -> int | None:
        """Return the HTTP status, or ``None`` when the origin is transport-inaccessible."""


class _NoRedirect(HTTPRedirectHandler):
    """Keep admission probes on the first response instead of following login redirects."""

    def redirect_request(
        self,
        request: Request,
        file_pointer: Any,
        code: int,
        message: str,
        headers: Any,
        new_url: str,
    ) -> None:
        """Refuse redirect following so the initial unauthenticated admission status is visible."""

        return None


class UrllibHttpDenialProbe:
    """Perform bounded unauthenticated GET probes without redirects or response retention."""

    def __init__(self, diagnostics: OperatorDiagnostics, timeout_seconds: float = 15.0) -> None:
        """Bind redacted diagnostics and a finite per-request transport timeout."""

        self._diagnostics = diagnostics
        self._timeout_seconds = timeout_seconds
        self._opener = build_opener(_NoRedirect())

    def status(self, url: str) -> int | None:
        """Return only the response status while discarding headers and body immediately."""

        try:
            with self._opener.open(
                Request(url, method="GET", headers={"User-Agent": "finance-qualification/1"}),
                timeout=self._timeout_seconds,
            ) as response:
                return cast(int, response.status)
        except HTTPError as error:
            return error.code
        except URLError:
            return None
        except Exception as error:
            raise self._diagnostics.unexpected("anonymous-http-probe", error) from error


class BrowserQualificationRunner(Protocol):
    """Run the deployed browser journey and create one owner-private ephemeral result."""

    def run(
        self,
        *,
        revision: str,
        backend_image: str,
        frontend_image: str,
        result_path: Path,
    ) -> None:
        """Complete the headed journey or raise without retaining authentication state."""


class PlaywrightQualificationRunner:
    """Execute the reviewed deployed Playwright journey through a bounded subprocess."""

    def __init__(
        self,
        diagnostics: OperatorDiagnostics,
        *,
        repository_root: Path = REPO_ROOT,
        timeout_seconds: int = 30 * 60,
    ) -> None:
        """Bind the repository-local Playwright entry point and a finite journey timeout."""

        self._diagnostics = diagnostics
        self._repository_root = repository_root
        self._timeout_seconds = timeout_seconds

    def run(
        self,
        *,
        revision: str,
        backend_image: str,
        frontend_image: str,
        result_path: Path,
    ) -> None:
        """Run headed Chrome against the exact synthetic market window and private result path."""

        environment = dict(os.environ)
        environment.update(
            {
                "AIFA_RUN_DEPLOYED_QUALIFICATION": "true",
                "AIFA_APP_PLATFORM_CANDIDATE_QUALIFICATION": "true",
                "AIFA_DEPLOYMENT_TARGET_ORIGIN": TARGET_ORIGIN,
                "AIFA_DEPLOYMENT_IDENTITY_MODE": "app_platform",
                "AIFA_DEPLOYMENT_MARKET_START_DATE": CREDENTIAL_FREE_MARKET_START_DATE,
                "AIFA_DEPLOYMENT_MARKET_END_DATE": CREDENTIAL_FREE_MARKET_END_DATE,
                "AIFA_DEPLOYMENT_REVISION": revision,
                "AIFA_DEPLOYMENT_EVIDENCE_TEMP": str(result_path),
                "AIFA_DEPLOYED_BACKEND_IMAGE": backend_image,
                "AIFA_DEPLOYED_FRONTEND_IMAGE": frontend_image,
            }
        )
        try:
            completed = subprocess.run(
                [
                    "pnpm",
                    "exec",
                    "playwright",
                    "test",
                    "--config=playwright.deployment.config.ts",
                    "e2e/deployment/private-demo.spec.ts",
                ],
                cwd=self._repository_root / "frontend",
                env=environment,
                check=False,
                capture_output=True,
                text=True,
                timeout=self._timeout_seconds,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise self._diagnostics.unexpected("execute-playwright", error) from error
        except Exception as error:
            raise self._diagnostics.unexpected("execute-playwright", error) from error
        if completed.returncode != 0:
            self._diagnostics.provider_failure(
                "execute-playwright",
                returncode=completed.returncode,
                stdout=completed.stdout,
                stderr=completed.stderr,
            )
            raise CandidateQualificationError("deployed product journey failed")


def _provider_json(
    result: CommandResult,
    description: str,
    diagnostics: OperatorDiagnostics,
) -> Mapping[str, Any]:
    """Decode one successful bounded gcloud object without reflecting its content."""

    diagnostics.provider_result(
        description,
        returncode=result.returncode,
        stdout=result.stdout,
        stderr=result.stderr,
    )
    if result.returncode != 0:
        raise CandidateQualificationError(f"{description} failed")
    try:
        document = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise CandidateQualificationError(f"{description} is invalid") from error
    if not isinstance(document, Mapping):
        raise CandidateQualificationError(f"{description} is invalid")
    diagnostics.response_shape(description, document)
    return cast(Mapping[str, Any], document)


def _secret_state(
    gcloud: GcloudCommandRunner,
    diagnostics: OperatorDiagnostics,
    *,
    project_id: str,
    secret_id: str,
    version: str,
) -> str:
    """Read one exact Secret Manager version state without accessing its payload."""

    result = gcloud.run(
        [
            "secrets",
            "versions",
            "describe",
            version,
            f"--secret={secret_id}",
            f"--project={project_id}",
            "--format=value(state)",
        ]
    )
    diagnostics.provider_result(
        "secret-version-state",
        returncode=result.returncode,
        stdout=result.stdout,
        stderr=result.stderr,
    )
    state = result.stdout.strip()
    if result.returncode != 0 or state not in {"ENABLED", "DISABLED", "DESTROYED"}:
        raise CandidateQualificationError("Secret Manager version-state readback failed")
    return state


def _same_posture(left: FinanceAttachmentReadback, right: FinanceAttachmentReadback) -> bool:
    """Compare normalized target posture while ignoring observation timestamps."""

    return left.model_dump(mode="json", exclude={"observed_at"}) == right.model_dump(
        mode="json", exclude={"observed_at"}
    )


def _require_credential_free_environment(posture: CompleteAttachmentPosture) -> None:
    """Reject either target when a live-provider credential binding is configured.

    Only environment-variable names are inspected. Literal values, secret references, and secret
    payloads remain unread and unretained. The Qdrant runtime secret is intentionally allowed and
    is validated separately as the read-only knowledge dependency.
    """

    target_containers = {"api": "backend", "web": "frontend"}
    for attachment_id, container_name in target_containers.items():
        names = environment_variable_names(
            posture.provider_documents[attachment_id].service,
            container_name=container_name,
        )
        if names.intersection(_LIVE_PROVIDER_CREDENTIAL_ENVIRONMENT_NAMES):
            raise CandidateQualificationError(
                f"{attachment_id} target contains a live-provider credential binding"
            )


def _require_denial(probe: HttpDenialProbe, posture: CompleteAttachmentPosture) -> None:
    """Require anonymous edge admission denial and both direct origins to reject bypass."""

    edge_status = probe.status(f"{TARGET_ORIGIN}/finance_assistant/")
    if edge_status not in {301, 302, 303, 307, 308, 401, 403}:
        raise CandidateQualificationError("anonymous App Platform route admission was not denied")
    for attachment_id in ("api", "web"):
        uri = target_uri(posture.provider_documents[attachment_id].service)
        direct_status = probe.status(f"{uri}/")
        if direct_status not in {None, 401, 403, 404}:
            raise CandidateQualificationError(
                f"{attachment_id} direct origin did not deny anonymous access"
            )


def _prove_detachment_refusal(
    *,
    integration: FinanceInfrastructureIntegrationInput,
    registration: RegistrationVerification,
    readback: FinanceAttachmentReadback,
    now: datetime,
) -> None:
    """Prove five invalid detachment families cannot reach a mutation callback.

    The proof is a pure in-process exercise of the canonical destruction guard. It supplies
    missing, active, stale, partial, and generation-mismatched evidence and requires every case to
    fail before the sentinel callback. It never requests or performs live detachment or deletion.
    """

    references = {target.attachment_id: target.resource_reference for target in readback.targets}
    expectation = DestructionExpectation(
        environment="staging",
        application_id="finance-assistant",
        platform_source_revision=integration.platform_source_revision,
        generation=registration.generation,
        generation_digest=registration.generation_digest,
        integration_bundle_digest=integration.integration_bundle_digest,
        attachments=references,
    )
    base: dict[str, Any] = {
        "application_id": "finance-assistant",
        "attachments": [
            {"attachment_id": target.attachment_id, "resource_reference": target.resource_reference}
            for target in readback.targets
        ],
        "contract_version": 1,
        "document_kind": "finance-detachment-evidence",
        "environment": "staging",
        "expires_at": (now + timedelta(minutes=5)).isoformat(),
        "generation": registration.generation,
        "generation_digest": registration.generation_digest,
        "integration_bundle_digest": integration.integration_bundle_digest,
        "observed_at": now.isoformat(),
        "platform_source_revision": integration.platform_source_revision,
        "readback_complete": True,
        "registration_lifecycle": "suspended",
        "routing_active": False,
    }
    active = {**base, "registration_lifecycle": "active", "routing_active": True}
    stale = {
        **base,
        "observed_at": (now - timedelta(minutes=5)).isoformat(),
        "expires_at": (now - timedelta(seconds=1)).isoformat(),
    }
    partial = {**base, "attachments": base["attachments"][:1]}
    mismatched_generation = 1 if registration.generation != 1 else 2
    mismatched = {**base, "generation": mismatched_generation}
    mutation_reached = False

    def mutation() -> None:
        """Mark the forbidden mutation seam if a refusal case is accidentally accepted."""

        nonlocal mutation_reached
        mutation_reached = True

    for document in ({}, active, stale, partial, mismatched):
        try:
            run_guarded_target_destruction(
                document,
                expectation,
                now=now,
                mutation=mutation,
            )
        except DetachmentRefusal:
            continue
        raise CandidateQualificationError("invalid detachment evidence was accepted")
    if mutation_reached:
        raise CandidateQualificationError("detachment refusal crossed the mutation boundary")


def _read_browser_result(path: Path) -> BrowserQualificationResult:
    """Consume one small private browser result without retaining identity or application data."""

    try:
        if path.is_symlink() or path.stat().st_mode & 0o077 or path.stat().st_size > 64 * 1024:
            raise CandidateQualificationError("browser qualification result is not owner-private")
        document = json.loads(path.read_text(encoding="utf-8"))
    except CandidateQualificationError:
        raise
    except (OSError, json.JSONDecodeError) as error:
        raise CandidateQualificationError("browser qualification result is unavailable") from error
    try:
        return BrowserQualificationResult.model_validate(document)
    except ValidationError as error:
        raise CandidateQualificationError("browser qualification result is invalid") from error


def _run_browser(
    runner: BrowserQualificationRunner,
    *,
    directory: Path,
    revision: str,
    backend_image: str,
    frontend_image: str,
) -> BrowserQualificationResult:
    """Run, validate, and always remove the ephemeral browser result."""

    qualification_directory = directory / "qualification"
    descriptor, raw_path = tempfile.mkstemp(
        prefix=".candidate-browser.", suffix=".json", dir=qualification_directory
    )
    os.close(descriptor)
    result_path = Path(raw_path)
    result_path.unlink()
    try:
        runner.run(
            revision=revision,
            backend_image=backend_image,
            frontend_image=frontend_image,
            result_path=result_path,
        )
        result = _read_browser_result(result_path)
    finally:
        with contextlib.suppress(OSError):
            result_path.unlink(missing_ok=True)
    if (
        result.qualification_revision != revision
        or result.deployed_images.backend != backend_image
        or result.deployed_images.frontend != frontend_image
    ):
        raise CandidateQualificationError("browser qualification result disagrees with Candidate")
    return result


def _fresh_runtime_state(
    *,
    store: OperatorRecordStore,
    directory: Path,
    gcloud: GcloudCommandRunner,
    diagnostics: OperatorDiagnostics,
) -> None:
    """Prove exact schema, knowledge-key, migration, and temporary-capability state."""

    intent = store.load_intent(directory)
    operation = KnowledgeReleaseOperationRecord.model_validate(
        read_private_json(
            directory / KNOWLEDGE_OPERATION_RELATIVE_PATH,
            "knowledge-release operation",
        )
    )
    if operation.runtime_secret.id != RUNTIME_SECRET_ID or operation.release_secret.id != (
        RELEASE_SECRET_ID
    ):
        raise CandidateQualificationError("knowledge-release secret bindings are invalid")
    if (
        _secret_state(
            gcloud,
            diagnostics,
            project_id=intent.project_id,
            secret_id=operation.runtime_secret.id,
            version=operation.runtime_secret.version,
        )
        != "ENABLED"
    ):
        raise CandidateQualificationError("Qdrant runtime secret version is not enabled")
    if (
        _secret_state(
            gcloud,
            diagnostics,
            project_id=intent.project_id,
            secret_id=operation.release_secret.id,
            version=operation.release_secret.version,
        )
        != "DESTROYED"
    ):
        raise CandidateQualificationError("Qdrant release secret version is not destroyed")

    migration = FinanceMigrationReadback.model_validate(
        read_private_json(directory / MIGRATION_READBACK_RELATIVE_PATH, "migration readback")
    )
    if migration.schema_version != 6 or migration.status != "succeeded":
        raise CandidateQualificationError("schema-v6 migration evidence is unavailable")
    execution = _provider_json(
        gcloud.run(
            [
                "run",
                "jobs",
                "executions",
                "describe",
                migration.execution_name,
                f"--project={intent.project_id}",
                f"--region={migration.region}",
                "--format=json",
            ]
        ),
        "migration-execution-readback",
        diagnostics,
    )
    if execution_name(execution) != migration.execution_name:
        raise CandidateQualificationError("migration execution disagrees with transaction")

    privilege_operation = store.load_database_privilege_operation(directory)
    store.load_database_privilege_result(directory)
    validate_qualification_privilege_cleanup(
        gcloud,
        project=intent.project_id,
        instance=privilege_operation.instance_name,
        diagnostics=diagnostics,
    )


def _registration_unchanged(
    before: RegistrationVerification,
    after: RegistrationVerification,
) -> None:
    """Require the complete active-registration identity to remain stable across the journey."""

    if before != after:
        raise CandidateQualificationError(
            "App Platform active registration changed during qualification"
        )


def qualify_candidate(
    *,
    store: OperatorRecordStore,
    deployment_id: str,
    apps_platform_repository: Path,
    approved: bool,
    diagnostics: OperatorDiagnostics,
    cloud_run_provider: GcloudCloudRunProvider | None = None,
    gcloud: GcloudCommandRunner | None = None,
    http_probe: HttpDenialProbe | None = None,
    browser: BrowserQualificationRunner | None = None,
    repository_root: Path = REPO_ROOT,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> CandidateQualificationExecution:
    """Run the complete read-only/provider-safe Candidate qualification transaction.

    Inputs select one immutable Candidate and one absolute App Platform checkout. An existing valid
    result is returned unchanged. A new run requires explicit approval, exact clean/pushed source,
    a stable active registration, fresh complete target posture before and after the browser
    journey, anonymous/direct-origin denial, current runtime cleanup and key/migration readbacks,
    and a complete owner-authenticated Playwright result. Only then is one mode-0600 immutable
    result written. External calls are read-only except for qualification-created application data,
    which the Playwright journey must delete before it can report success.
    """

    directory = store.find_deployment(deployment_id)
    result_path = directory / QUALIFICATION_RESULT_RELATIVE_PATH
    if result_path.exists() or result_path.is_symlink():
        return CandidateQualificationExecution(
            result=store.load_candidate_qualification(directory),
            persistence="unchanged",
        )
    if not approved:
        raise CandidateQualificationError("Candidate qualification was not approved")
    intent = store.load_intent(directory)
    if intent.qualification_kind != "candidate":
        raise CandidateQualificationError("qualification requires a Candidate transaction")
    source = verify_repository_source(intent, repository_root=repository_root)
    if not source.clean or not source.pushed:
        raise CandidateQualificationError("Candidate source must be clean and pushed")
    profile = store.load_runtime_profile(directory)
    if profile.provider_mode != "credential_free" or profile.model_mode != "credential_free":
        raise CandidateQualificationError("Candidate runtime is not credential-free")
    images = store.load_image_publication(directory)
    resolution = read_attachment_resolution(directory)
    rebuilt_resolution = build_resolution(
        store=store,
        directory=directory,
        resolved_at=resolution.resolved_at,
    )
    if rebuilt_resolution != resolution:
        raise CandidateQualificationError("attachment resolution drifted before qualification")

    registration_before = verify_platform_registration(
        store=store,
        deployment_id=deployment_id,
        apps_platform_repository=apps_platform_repository,
        diagnostics=diagnostics,
    )
    configuration, integration, _variables = validated_attachment_inputs(
        project_environment_file=repository_root / ".env/.gcp.env",
        records_root=store.root,
        deployment_directory=directory,
    )
    selected_provider = cloud_run_provider or GcloudCloudRunProvider(
        SubprocessCommandRunner(diagnostics=diagnostics)
    )
    initial_posture = read_complete_attachment_posture(
        configuration=configuration,
        integration=integration,
        provider=selected_provider,
        observed_at=clock(),
    )
    stored_readback = FinanceAttachmentReadback.model_validate(
        read_private_json(
            directory / ATTACHMENT_READBACK_RELATIVE_PATH,
            "Finance attachment readback",
        )
    )
    if not _same_posture(initial_posture.readback, stored_readback):
        raise CandidateQualificationError("current Cloud Run targets drifted from handoff readback")
    _require_credential_free_environment(initial_posture)
    _require_denial(http_probe or UrllibHttpDenialProbe(diagnostics), initial_posture)
    _prove_detachment_refusal(
        integration=integration,
        registration=registration_before,
        readback=initial_posture.readback,
        now=clock(),
    )

    selected_gcloud = gcloud or GcloudCommandRunner(diagnostics=diagnostics)
    _fresh_runtime_state(
        store=store,
        directory=directory,
        gcloud=selected_gcloud,
        diagnostics=diagnostics,
    )
    print(
        "Open Chrome and complete App Platform Google authentication as the retained Finance "
        "owner. Qualification resumes automatically after the application shell loads.",
        file=sys.stderr,
    )
    _run_browser(
        browser or PlaywrightQualificationRunner(diagnostics, repository_root=repository_root),
        directory=directory,
        revision=intent.application_source_revision,
        backend_image=images.backend_image,
        frontend_image=images.frontend_image,
    )

    final_posture = read_complete_attachment_posture(
        configuration=configuration,
        integration=integration,
        provider=selected_provider,
        observed_at=clock(),
    )
    if not _same_posture(initial_posture.readback, final_posture.readback):
        raise CandidateQualificationError("Cloud Run target posture changed during qualification")
    _require_credential_free_environment(final_posture)
    _fresh_runtime_state(
        store=store,
        directory=directory,
        gcloud=selected_gcloud,
        diagnostics=diagnostics,
    )
    registration_after = verify_platform_registration(
        store=store,
        deployment_id=deployment_id,
        apps_platform_repository=apps_platform_repository,
        diagnostics=diagnostics,
    )
    _registration_unchanged(registration_before, registration_after)

    result = CandidateQualificationResult(
        deployment_id=intent.deployment_id,
        application_source_revision=intent.application_source_revision,
        attachment_revision=intent.attachment_revision,
        project_id=intent.project_id,
        project_number=intent.project_number,
        platform_source_revision=integration.platform_source_revision,
        integration_bundle_digest=integration.integration_bundle_digest,
        intent_digest=document_digest(intent),
        runtime_profile_digest=document_digest(profile),
        image_publication_digest=document_digest(images),
        backend_image=images.backend_image,
        frontend_image=images.frontend_image,
        handoff_digest=registration_after.handoff_digest,
        handoff_request_digest=document_digest(
            read_private_json(
                directory / "handoff/application-handoff-request.v1.json",
                "Finance application handoff request",
            )
        ),
        attachment_readback_digest=file_digest(
            directory / ATTACHMENT_READBACK_RELATIVE_PATH,
            "Finance attachment readback",
        ),
        knowledge_release_evidence_digest=file_digest(
            directory / KNOWLEDGE_EVIDENCE_RELATIVE_PATH,
            "Finance knowledge-release evidence",
        ),
        migration_readback_digest=file_digest(
            directory / MIGRATION_READBACK_RELATIVE_PATH,
            "Finance migration readback",
        ),
        database_privilege_result_digest=file_digest(
            directory / DATABASE_PRIVILEGE_RESULT_RELATIVE_PATH,
            "Finance database privilege result",
        ),
        registration_generation=registration_after.generation,
        registration_generation_digest=registration_after.generation_digest,
        active_revision_name=registration_after.revision_name,
        outcomes=tuple(
            CandidateQualificationOutcome(name=cast(Any, name))
            for name in (
                "source_and_transaction",
                "active_registration",
                "attachment_posture",
                "anonymous_and_direct_origin_denial",
                "detachment_refusal",
                "credential_free_runtime",
                "knowledge_and_schema",
                "temporary_capability_cleanup",
                "owner_app_platform_identity",
                "longest_mount_routing",
                "assistant_rag_and_sse",
                "portfolio_market_goals_history_inspector",
                "accessibility",
                "synthetic_state_cleanup",
            )
        ),
        limitations=QUALIFICATION_LIMITATIONS,
        qualified_at=clock(),
    )
    store.write_candidate_qualification(directory, result)
    return CandidateQualificationExecution(result=result, persistence="created")


def _confirm(
    *,
    deployment_id: str,
    source_revision: str,
    attachment_revision: int,
    apps_platform_repository: Path,
) -> bool:
    """Display the fixed mutation boundary and request explicit approval for the live journey."""

    print("FINANCE APP PLATFORM CANDIDATE QUALIFICATION")
    print(f"Deployment ID: {deployment_id}")
    print(f"Finance source revision: {source_revision}")
    print(f"Attachment revision: {attachment_revision}")
    print(f"App Platform repository: {apps_platform_repository}")
    print("Route: https://apps-staging.comfforts.com/finance_assistant")
    print("Profile: credential_free")
    print("This reads Finance and App Platform state and creates then deletes synthetic app data.")
    print(
        "It does not apply infrastructure, change providers, create an owner, or mutate Platform."
    )
    try:
        answer = input("Run the owner-authenticated Candidate qualification? [y/N] ")
    except EOFError:
        return False
    return answer.strip().lower() in {"y", "yes"}


def main(arguments: Sequence[str] | None = None) -> int:
    """Run the approval-gated operator and print only bounded terminal identifiers."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deployment-id", required=True)
    parser.add_argument("--apps-platform-repository", type=Path, required=True)
    parser.add_argument("--records-root", type=Path, default=DEFAULT_OPERATOR_RECORDS_ROOT)
    parser.add_argument("--debug", action="store_true")
    selected = parser.parse_args(arguments)
    diagnostics: OperatorDiagnostics | None = None
    try:
        active_diagnostics = OperatorDiagnostics(
            "candidate-qualification",
            debug=debug_enabled(selected.debug, os.environ),
        )
        diagnostics = active_diagnostics
        store = OperatorRecordStore(selected.records_root)
        directory = store.find_deployment(selected.deployment_id)
        intent = store.load_intent(directory)
        if not selected.apps_platform_repository.is_absolute():
            raise CandidateQualificationError("App Platform repository path must be absolute")
        result_path = directory / QUALIFICATION_RESULT_RELATIVE_PATH
        result_exists = result_path.exists() or result_path.is_symlink()
        execution = qualify_candidate(
            store=store,
            deployment_id=selected.deployment_id,
            apps_platform_repository=selected.apps_platform_repository,
            approved=result_exists
            or _confirm(
                deployment_id=selected.deployment_id,
                source_revision=intent.application_source_revision,
                attachment_revision=intent.attachment_revision,
                apps_platform_repository=selected.apps_platform_repository,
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
        print(f"Finance App Platform Candidate qualification refused: {error}", file=sys.stderr)
        return 2
    except Exception as error:
        if diagnostics is None:
            diagnostics = OperatorDiagnostics("candidate-qualification")
        unexpected = diagnostics.unexpected("entrypoint", error)
        print(f"Finance App Platform Candidate qualification failed: {unexpected}", file=sys.stderr)
        return 3
    print(
        json.dumps(
            {
                "active_revision_name": execution.result.active_revision_name,
                "deployment_id": execution.result.deployment_id,
                "generation": execution.result.registration_generation,
                "generation_digest": execution.result.registration_generation_digest,
                "operation": "app-platform-candidate-qualify",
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
