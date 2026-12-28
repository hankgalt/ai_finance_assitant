"""Qualify or diagnostically exercise one exact owner-only App Platform transaction.

The operator composes existing Finance seams: immutable transaction/source validation, read-only
App Platform registration verification, release activation, all-or-none Cloud Run readback, Cloud
SQL cleanup and migration readback, Secret Manager version-state readback, denial probes, and the
deployed headed Playwright journey. The immutable runtime profile selects the credential-free or
complete live model/market/news evidence path. Candidate success writes one least-data result;
dirty success is diagnostic only and writes no qualification record. The operator performs no
infrastructure apply, provider-profile transition, owner creation, App Platform mutation, or
generation rollback. Raw provider documents, browser state, identity values, prompts, provider
payloads, and application values remain ephemeral and are never retained.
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

from pydantic import AwareDatetime, BaseModel, ConfigDict, ValidationError, model_validator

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
from finance_assistant_infrastructure.deployment_profile import (
    ApplicationActivationRecord,
    LiveProviderRequirements,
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
    validate_execution_evidence,
)
from finance_assistant_infrastructure.operator_diagnostics import (
    OperatorDiagnostics,
    OperatorDiagnosticsError,
    debug_enabled,
    read_approval,
)
from finance_assistant_infrastructure.operator_records import (
    ATTACHMENT_READBACK_RELATIVE_PATH,
    DATABASE_PRIVILEGE_RESULT_RELATIVE_PATH,
    DEFAULT_OPERATOR_RECORDS_ROOT,
    KNOWLEDGE_EVIDENCE_RELATIVE_PATH,
    KNOWLEDGE_OPERATION_RELATIVE_PATH,
    MIGRATION_READBACK_RELATIVE_PATH,
    QUALIFICATION_RESULT_RELATIVE_PATH,
    RELEASE_QUALIFICATION_RESULT_RELATIVE_PATH,
    REPO_ROOT,
    CandidateQualificationOutcome,
    CandidateQualificationResult,
    DeploymentIntent,
    KnowledgeReleaseOperationRecord,
    LiveProviderCapabilityActivationRecord,
    OperatorRecordError,
    OperatorRecordStore,
    ReleaseQualificationResult,
    RuntimeProfile,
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
CREDENTIAL_FREE_QUALIFICATION_LIMITATIONS = (
    "owner-only Candidate qualification; ordinary-user admission remains unqualified",
    "live providers are not enabled or called by this credential-free result",
    "App Platform whole-generation rollback and restoration are deferred to M13.1",
)
LIVE_QUALIFICATION_LIMITATIONS = (
    "owner-only Candidate qualification; ordinary-user admission remains unqualified",
    "future market-data Feature Entitlement is not implemented or qualified",
    "App Platform whole-generation rollback and restoration are deferred to M13.1",
)
RELEASE_QUALIFICATION_LIMITATIONS = (
    "owner-only Release qualification; ordinary-user admission remains unqualified",
    "future market-data Feature Entitlement is not implemented or qualified",
    "App Platform whole-generation rollback and restoration are deferred to M13.1",
    "staging Release qualification does not qualify production activation",
)
QUALIFICATION_LIMITATIONS = CREDENTIAL_FREE_QUALIFICATION_LIMITATIONS
APPLICATION_ACTIVATION_RELATIVE_PATH = Path("records/application-activation.v1.json")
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
    """Raised when an exact transaction cannot produce complete secret-free EVAL-21 evidence."""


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
    provider_mode: Literal["credential_free", "live"]
    model_mode: Literal["credential_free", "openai_live"]
    live_provider_secrets_present: bool
    model_provider: Literal["openai"] | None = None
    market_provider: Literal["alpha_vantage", "massive"] | None = None
    news_provider: Literal["tavily"] | None = None

    @model_validator(mode="after")
    def validate_profile(self) -> _BrowserProviderBoundary:
        """Require exact paired selectors and complete live provider identities."""

        provider_selections = (self.model_provider, self.market_provider, self.news_provider)
        if self.provider_mode == "credential_free":
            if (
                self.model_mode != "credential_free"
                or self.live_provider_secrets_present
                or any(value is not None for value in provider_selections)
            ):
                raise ValueError("credential-free browser provider boundary is invalid")
        elif (
            self.model_mode != "openai_live"
            or not self.live_provider_secrets_present
            or any(value is None for value in provider_selections)
        ):
            raise ValueError("live browser provider boundary is incomplete")
        return self


class _BrowserJourneys(_ClosedModel):
    owner_app_platform_identity: Literal["passed"]
    managed_readiness_and_active_knowledge: Literal["passed"]
    assistant_run_and_sse_replay: Literal["passed"]
    portfolio_import_snapshot_and_context: Literal["passed"]
    credential_free_market_provenance: Literal["passed"] | None = None
    live_provider_readiness: Literal["passed"] | None = None
    live_model_usage: Literal["passed_measured"] | None = None
    live_market_provenance: Literal["passed"] | None = None
    live_news_attribution: Literal["passed"] | None = None
    log_and_trace_redaction: Literal["passed"] | None = None
    goal_projection: Literal["passed"]
    history_archive_and_delete: Literal["passed"]
    inspector_run_event_reconciliation: Literal["passed"]
    accessibility_critical_views: Literal["passed_no_serious_or_critical_axe_findings"]
    synthetic_state_cleanup: Literal["passed"]


class BrowserQualificationResult(_ClosedModel):
    """Ephemeral least-data Playwright result consumed and removed by the operator."""

    schema_version: Literal["3"]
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

    @model_validator(mode="after")
    def validate_profile_journeys(self) -> BrowserQualificationResult:
        """Require only the profile-specific browser outcomes selected by runtime readback."""

        live_outcomes = (
            self.journeys.live_provider_readiness,
            self.journeys.live_model_usage,
            self.journeys.live_market_provenance,
            self.journeys.live_news_attribution,
            self.journeys.log_and_trace_redaction,
        )
        if self.provider_boundary.provider_mode == "credential_free":
            if self.journeys.credential_free_market_provenance != "passed" or any(
                value is not None for value in live_outcomes
            ):
                raise ValueError("credential-free browser journeys are incomplete")
        elif self.journeys.credential_free_market_provenance is not None or any(
            value is None for value in live_outcomes
        ):
            raise ValueError("live browser journeys are incomplete")
        return self


class DirtyQualificationResult(_ClosedModel):
    """Ephemeral least-data success summary for one non-baseline dirty journey."""

    deployment_id: str
    application_source_revision: str
    provider_mode: Literal["credential_free", "live"]
    model_mode: Literal["credential_free", "openai_live"]
    registration_generation: int
    registration_generation_digest: str
    active_revision_name: str
    outcomes: tuple[CandidateQualificationOutcome, ...]
    cleanup: Literal["passed"] = "passed"
    status: Literal["diagnostic_passed"] = "diagnostic_passed"
    persistence: Literal["not_persisted"] = "not_persisted"
    secret_payloads_recorded: Literal[False] = False
    provider_payloads_recorded: Literal[False] = False
    identity_values_recorded: Literal[False] = False
    browser_state_recorded: Literal[False] = False


@dataclass(frozen=True, slots=True)
class CandidateQualificationExecution:
    """Terminal Candidate or dirty result plus its explicit persistence disposition."""

    result: CandidateQualificationResult | DirtyQualificationResult
    persistence: Literal["created", "unchanged", "not_persisted"]


@dataclass(frozen=True, slots=True)
class ReleaseQualificationExecution:
    """Terminal staging Release result plus its immutable persistence disposition."""

    result: ReleaseQualificationResult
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
        provider_mode: Literal["credential_free", "live"],
        model_mode: Literal["credential_free", "openai_live"],
        market_provider: Literal["alpha_vantage", "massive"] | None,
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
        provider_mode: Literal["credential_free", "live"],
        model_mode: Literal["credential_free", "openai_live"],
        market_provider: Literal["alpha_vantage", "massive"] | None,
        result_path: Path,
    ) -> None:
        """Run headed Chrome for the immutable profile and one private result path.

        Credential-free mode receives the exact synthetic market window. Live mode receives only
        non-secret provider selectors; deployed credentials remain attached to Cloud Run and are
        never copied into the operator subprocess environment.
        """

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
                "AIFA_DEPLOYMENT_PROVIDER_MODE": provider_mode,
                "AIFA_DEPLOYMENT_MODEL_MODE": model_mode,
            }
        )
        if provider_mode == "live" and market_provider is not None:
            environment["AIFA_DEPLOYMENT_MARKET_PROVIDER"] = market_provider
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
    qualification_kind: Literal["candidate", "release", "dirty"],
    revision: str,
    backend_image: str,
    frontend_image: str,
    provider_mode: Literal["credential_free", "live"],
    model_mode: Literal["credential_free", "openai_live"],
    market_provider: Literal["alpha_vantage", "massive"] | None,
) -> BrowserQualificationResult:
    """Run, validate, and always remove one transaction-bound browser result."""

    qualification_directory = directory / "qualification"
    descriptor, raw_path = tempfile.mkstemp(
        prefix=f".{qualification_kind}-browser.",
        suffix=".json",
        dir=qualification_directory,
    )
    os.close(descriptor)
    result_path = Path(raw_path)
    result_path.unlink()
    try:
        runner.run(
            revision=revision,
            backend_image=backend_image,
            frontend_image=frontend_image,
            provider_mode=provider_mode,
            model_mode=model_mode,
            market_provider=market_provider,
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
        or result.provider_boundary.provider_mode != provider_mode
        or result.provider_boundary.model_mode != model_mode
        or result.provider_boundary.market_provider != market_provider
    ):
        raise CandidateQualificationError("browser qualification result disagrees with transaction")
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
    validate_execution_evidence(
        execution,
        expected_execution=migration.execution_name,
        expected_image=migration.backend_image,
        result_mode=migration.result_mode or "migrated",
    )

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


def _require_application_activation(
    *,
    directory: Path,
    intent: DeploymentIntent,
    profile: RuntimeProfile,
    readback: FinanceAttachmentReadback,
    registration: RegistrationVerification,
) -> ApplicationActivationRecord:
    """Require the transaction's own successful registration and target-validation record.

    The closed owner-private record is rebound to the immutable intent, runtime profile, stored
    attachment readback, and freshly verified active App Platform generation. The operation reads
    no Platform artifact directly, creates no missing record, and accepts no dirty transaction or
    provider payload. Registration verification remains fresh; this local record proves that the
    separately approved Stage 5 activation step completed for this exact Candidate or Release.
    """

    document = read_private_json(
        directory / APPLICATION_ACTIVATION_RELATIVE_PATH,
        "Application Activation Record",
    )
    try:
        activation = ApplicationActivationRecord.model_validate(document)
    except ValidationError as error:
        raise CandidateQualificationError("Application Activation Record is invalid") from error
    bindings = {
        "deployment": activation.deployment_id == intent.deployment_id,
        "source": activation.application_source_revision == intent.application_source_revision,
        "qualification kind": (
            activation.qualification_kind == intent.qualification_kind
            and intent.qualification_kind in {"candidate", "release"}
        ),
        "project": activation.project_id == intent.project_id,
        "project number": activation.project_number == intent.project_number,
        "provider mode": activation.provider_mode
        == profile.provider_mode
        == readback.provider_mode,
        "model mode": activation.model_mode == profile.model_mode == readback.model_mode,
        "intent": activation.intent_digest == document_digest(intent),
        "runtime profile": activation.runtime_profile_digest == document_digest(profile),
        "attachment readback": activation.attachment_readback_digest
        == file_digest(
            directory / ATTACHMENT_READBACK_RELATIVE_PATH,
            "Finance attachment readback",
        ),
        "handoff": activation.handoff_digest == registration.handoff_digest,
        "registration generation": (activation.registration_generation == registration.generation),
        "registration generation digest": (
            activation.registration_generation_digest == registration.generation_digest
        ),
    }
    failures = sorted(name for name, valid in bindings.items() if not valid)
    if failures:
        raise CandidateQualificationError(
            "Application Activation Record disagrees: " + ", ".join(failures)
        )
    return activation


def _require_live_provider_runtime(
    *,
    store: OperatorRecordStore,
    directory: Path,
    posture: CompleteAttachmentPosture,
    gcloud: GcloudCommandRunner,
    diagnostics: OperatorDiagnostics,
) -> tuple[LiveProviderRequirements, LiveProviderCapabilityActivationRecord]:
    """Revalidate complete live capability, selectors, versions, rights, budgets, and runtime.

    The record store rebinds the immutable capability to its policy, configuration, preflight,
    foundation, migration, and rights-review prerequisites. This function additionally compares
    the exact three runtime selectors and grants from fresh target readback and describes only the
    selected Secret Manager version states. Secret payloads, provider responses, account values,
    and raw Cloud Run documents are neither accessed nor retained. Any partial, stale, disabled,
    fallback, or mismatched input fails before the product journey can qualify.
    """

    preflight = store.load_preflight_result(directory)
    requirements = preflight.live_requirements
    if requirements is None:
        raise CandidateQualificationError("live qualification requires bound provider requirements")
    capability = store.load_live_provider_capability_activation(directory)
    capability_digest = document_digest(capability)
    readback = posture.readback
    expected_bindings = {
        "model": (
            requirements.model.secret.secret_id,
            capability.model_secret.version,
        ),
        "market": (
            requirements.market.secret.secret_id,
            capability.market_secret.version,
        ),
        "news": (
            requirements.news.secret.secret_id,
            capability.news_secret.version,
        ),
    }
    observed_bindings = {
        binding.role: (binding.secret_id, binding.version)
        for binding in readback.provider_secret_bindings
        if binding.backend_secret_accessor
    }
    bindings = {
        "live readback": readback.provider_mode == "live" and readback.model_mode == "openai_live",
        "capability digest": (
            readback.live_provider_capability_activation_digest == capability_digest
        ),
        "provider bindings": observed_bindings == expected_bindings,
        "provider policy": capability.provider_policy_digest == preflight.provider_policy_digest,
        "provider configuration": (
            capability.live_provider_configuration_digest
            == preflight.live_provider_configuration_digest
        ),
        "rights review": capability.rights_reconfirmed_at >= requirements.rights_reviewed_at,
        "model selection": (
            capability.model_provider == requirements.model.provider
            and capability.model == requirements.model.model
        ),
        "market selection": capability.market_provider == requirements.market.provider,
        "news selection": capability.news_provider == requirements.news.provider,
        "no fallback": not requirements.automatic_fallback_allowed,
        "no feature entitlement": (
            requirements.feature_entitlement_status == "not_implemented_out_of_scope"
        ),
    }
    failures = sorted(name for name, valid in bindings.items() if not valid)
    if failures:
        raise CandidateQualificationError("live-provider runtime disagrees: " + ", ".join(failures))
    for binding in (
        capability.model_secret,
        capability.market_secret,
        capability.news_secret,
    ):
        if (
            _secret_state(
                gcloud,
                diagnostics,
                project_id=capability.project_id,
                secret_id=binding.id,
                version=binding.version,
            )
            != "ENABLED"
        ):
            raise CandidateQualificationError("live-provider secret version is not enabled")
    return requirements, capability


def _qualification_outcome_names(provider_mode: str) -> tuple[str, ...]:
    """Return the canonical successful outcome order for one immutable runtime profile."""

    common_prefix = (
        "source_and_transaction",
        "active_registration",
        "attachment_posture",
        "anonymous_and_direct_origin_denial",
        "detachment_refusal",
    )
    profile = (
        ("credential_free_runtime",)
        if provider_mode == "credential_free"
        else (
            "live_provider_capability",
            "live_provider_rights_and_budgets",
            "live_provider_readiness",
            "live_model_usage",
            "live_market_provenance",
            "live_news_attribution",
            "log_and_trace_redaction",
        )
    )
    return (
        *common_prefix,
        *profile,
        "knowledge_and_schema",
        "temporary_capability_cleanup",
        "owner_app_platform_identity",
        "longest_mount_routing",
        "assistant_rag_and_sse",
        "portfolio_market_goals_history_inspector",
        "accessibility",
        "synthetic_state_cleanup",
    )


def _qualify_transaction(
    *,
    operator_kind: Literal["candidate", "release"],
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
) -> CandidateQualificationExecution | ReleaseQualificationExecution:
    """Run the shared read-only/provider-safe qualification journey.

    ``operator_kind=candidate`` accepts Candidate or dirty transactions and preserves the existing
    non-persistent dirty diagnostic. ``operator_kind=release`` accepts only one live Release and
    writes its distinct immutable result. Both paths require explicit approval, stable active
    registration, fresh complete target posture before and after the browser journey,
    anonymous/direct-origin denial, current runtime cleanup and key/migration readbacks, and a
    complete owner-authenticated Playwright result. Candidate and Release require their own
    successful Application Activation Record. Live mode also rebinds current rights/budgets,
    capability evidence, runtime selectors/grants, enabled secret versions, readiness, measured
    model usage, market provenance, news attribution, and redaction. External calls are read-only
    except for qualification-created application data, which the browser journey must delete
    before it can report success. Neither path mutates App Platform or exercises rollback.
    """

    directory = store.find_deployment(deployment_id)
    result_path = directory / (
        RELEASE_QUALIFICATION_RESULT_RELATIVE_PATH
        if operator_kind == "release"
        else QUALIFICATION_RESULT_RELATIVE_PATH
    )
    if result_path.exists() or result_path.is_symlink():
        intent = store.load_intent(directory)
        if intent.qualification_kind != operator_kind:
            raise CandidateQualificationError(
                f"{intent.qualification_kind} transaction contains a forbidden "
                f"{operator_kind} qualification record"
            )
        if operator_kind == "release":
            return ReleaseQualificationExecution(
                result=store.load_release_qualification(directory),
                persistence="unchanged",
            )
        return CandidateQualificationExecution(
            result=store.load_candidate_qualification(directory),
            persistence="unchanged",
        )
    if not approved:
        raise CandidateQualificationError("App Platform qualification journey was not approved")
    intent = store.load_intent(directory)
    allowed_kinds = {"release"} if operator_kind == "release" else {"candidate", "dirty"}
    if intent.qualification_kind not in allowed_kinds:
        raise CandidateQualificationError(
            f"{operator_kind} qualification does not accept a "
            f"{intent.qualification_kind} transaction"
        )
    source = verify_repository_source(intent, repository_root=repository_root)
    if intent.qualification_kind != "dirty" and (not source.clean or not source.pushed):
        raise CandidateQualificationError(
            f"{intent.qualification_kind.title()} source must be clean and pushed"
        )
    profile = store.load_runtime_profile(directory)
    if (profile.provider_mode, profile.model_mode) not in {
        ("credential_free", "credential_free"),
        ("live", "openai_live"),
    }:
        raise CandidateQualificationError("runtime profile is not supported for qualification")
    if operator_kind == "release" and profile.provider_mode != "live":
        raise CandidateQualificationError("M12-W6 Release qualification requires the live profile")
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
    application_activation = (
        _require_application_activation(
            directory=directory,
            intent=intent,
            profile=profile,
            readback=stored_readback,
            registration=registration_before,
        )
        if intent.qualification_kind in {"candidate", "release"}
        else None
    )
    selected_gcloud = gcloud or GcloudCommandRunner(diagnostics=diagnostics)
    live_requirements: LiveProviderRequirements | None = None
    live_capability: LiveProviderCapabilityActivationRecord | None = None
    if profile.provider_mode == "credential_free":
        _require_credential_free_environment(initial_posture)
    else:
        live_requirements, live_capability = _require_live_provider_runtime(
            store=store,
            directory=directory,
            posture=initial_posture,
            gcloud=selected_gcloud,
            diagnostics=diagnostics,
        )
    _require_denial(http_probe or UrllibHttpDenialProbe(diagnostics), initial_posture)
    _prove_detachment_refusal(
        integration=integration,
        registration=registration_before,
        readback=initial_posture.readback,
        now=clock(),
    )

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
        qualification_kind=intent.qualification_kind,
        revision=intent.application_source_revision,
        backend_image=images.backend_image,
        frontend_image=images.frontend_image,
        provider_mode=profile.provider_mode,
        model_mode=profile.model_mode,
        market_provider=(
            live_requirements.market.provider if live_requirements is not None else None
        ),
    )

    final_posture = read_complete_attachment_posture(
        configuration=configuration,
        integration=integration,
        provider=selected_provider,
        observed_at=clock(),
    )
    if not _same_posture(initial_posture.readback, final_posture.readback):
        raise CandidateQualificationError("Cloud Run target posture changed during qualification")
    if profile.provider_mode == "credential_free":
        _require_credential_free_environment(final_posture)
    else:
        final_requirements, final_capability = _require_live_provider_runtime(
            store=store,
            directory=directory,
            posture=final_posture,
            gcloud=selected_gcloud,
            diagnostics=diagnostics,
        )
        if final_requirements != live_requirements or final_capability != live_capability:
            raise CandidateQualificationError(
                "live-provider capability changed during qualification"
            )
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

    outcomes = tuple(
        CandidateQualificationOutcome(name=cast(Any, name))
        for name in _qualification_outcome_names(profile.provider_mode)
    )
    if intent.qualification_kind == "dirty":
        return CandidateQualificationExecution(
            result=DirtyQualificationResult(
                deployment_id=intent.deployment_id,
                application_source_revision=intent.application_source_revision,
                provider_mode=profile.provider_mode,
                model_mode=profile.model_mode,
                registration_generation=registration_after.generation,
                registration_generation_digest=registration_after.generation_digest,
                active_revision_name=registration_after.revision_name,
                outcomes=outcomes,
            ),
            persistence="not_persisted",
        )

    result_values: dict[str, Any] = dict(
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
        application_activation_digest=(
            document_digest(application_activation) if application_activation is not None else None
        ),
        attachment_readback_digest=file_digest(
            directory / ATTACHMENT_READBACK_RELATIVE_PATH,
            "Finance attachment readback",
        ),
        live_provider_capability_activation_digest=(
            document_digest(live_capability) if live_capability is not None else None
        ),
        provider_policy_digest=(
            live_capability.provider_policy_digest if live_capability is not None else None
        ),
        live_provider_configuration_digest=(
            live_capability.live_provider_configuration_digest
            if live_capability is not None
            else None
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
        provider_mode=profile.provider_mode,
        model_mode=profile.model_mode,
        outcomes=outcomes,
        qualified_at=clock(),
    )
    if operator_kind == "release":
        release_result = ReleaseQualificationResult(
            **result_values,
            limitations=RELEASE_QUALIFICATION_LIMITATIONS,
        )
        store.write_release_qualification(directory, release_result)
        return ReleaseQualificationExecution(result=release_result, persistence="created")
    result = CandidateQualificationResult(
        **result_values,
        limitations=(
            CREDENTIAL_FREE_QUALIFICATION_LIMITATIONS
            if profile.provider_mode == "credential_free"
            else LIVE_QUALIFICATION_LIMITATIONS
        ),
    )
    store.write_candidate_qualification(directory, result)
    return CandidateQualificationExecution(result=result, persistence="created")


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
    """Qualify one Candidate or run one non-persisted dirty diagnostic.

    This compatibility interface preserves the original Candidate/dirty authority and delegates
    to the shared journey. It never accepts or persists a Release transaction.
    """

    execution = _qualify_transaction(
        operator_kind="candidate",
        store=store,
        deployment_id=deployment_id,
        apps_platform_repository=apps_platform_repository,
        approved=approved,
        diagnostics=diagnostics,
        cloud_run_provider=cloud_run_provider,
        gcloud=gcloud,
        http_probe=http_probe,
        browser=browser,
        repository_root=repository_root,
        clock=clock,
    )
    if not isinstance(execution, CandidateQualificationExecution):
        raise CandidateQualificationError("Candidate qualification returned a Release result")
    return execution


def qualify_release(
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
) -> ReleaseQualificationExecution:
    """Qualify one exact accepted-main live staging Release without Platform mutation.

    The operation reuses the Candidate journey's stable registration, target, provider, product,
    privacy, and cleanup checks but requires a Release intent, clean pushed source, live profile,
    accepted qualified Platform bundle, and the Release's own Application Activation Record. It
    writes or replays only `release-result.v1.json`; it neither reads Candidate evidence as a
    Release result nor invokes App Platform rollback/restoration.
    """

    execution = _qualify_transaction(
        operator_kind="release",
        store=store,
        deployment_id=deployment_id,
        apps_platform_repository=apps_platform_repository,
        approved=approved,
        diagnostics=diagnostics,
        cloud_run_provider=cloud_run_provider,
        gcloud=gcloud,
        http_probe=http_probe,
        browser=browser,
        repository_root=repository_root,
        clock=clock,
    )
    if not isinstance(execution, ReleaseQualificationExecution):
        raise CandidateQualificationError("Release qualification returned a Candidate result")
    return execution


def _confirm(
    *,
    deployment_id: str,
    source_revision: str,
    attachment_revision: int,
    apps_platform_repository: Path,
    qualification_kind: Literal["candidate", "dirty"],
    provider_mode: Literal["credential_free", "live"],
    model_mode: Literal["credential_free", "openai_live"],
    live_requirements: LiveProviderRequirements | None,
) -> bool:
    """Display profile, cost-bearing effects, persistence, and the fixed mutation boundary."""

    print("FINANCE APP PLATFORM CANDIDATE QUALIFICATION")
    print(f"Deployment ID: {deployment_id}")
    print(f"Finance source revision: {source_revision}")
    print(f"Attachment revision: {attachment_revision}")
    print(f"Qualification kind: {qualification_kind}")
    print(f"App Platform repository: {apps_platform_repository}")
    print("Route: https://apps-staging.comfforts.com/finance_assistant")
    print(f"Profile: {provider_mode}/{model_mode}")
    if live_requirements is not None:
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
        print(
            "This journey makes bounded calls to all three configured live providers and may "
            "consume provider quota."
        )
    print(
        "Persistence: immutable Candidate result"
        if qualification_kind == "candidate"
        else "Persistence: none; dirty success is diagnostic and satisfies no baseline"
    )
    print("This reads Finance and App Platform state and creates then deletes synthetic app data.")
    print(
        "It does not apply infrastructure, change providers, create an owner, or mutate Platform."
    )
    try:
        answer = read_approval(
            "Run the owner-authenticated App Platform qualification journey? [y/N] "
        )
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
        if intent.qualification_kind not in {"candidate", "dirty"}:
            raise CandidateQualificationError(
                "qualification requires a Candidate or dirty transaction; "
                "use app-platform-release-qualify for a Release"
            )
        profile = store.load_runtime_profile(directory)
        live_requirements = (
            store.load_preflight_result(directory).live_requirements
            if profile.provider_mode == "live"
            else None
        )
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
                qualification_kind=intent.qualification_kind,
                provider_mode=profile.provider_mode,
                model_mode=profile.model_mode,
                live_requirements=live_requirements,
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
