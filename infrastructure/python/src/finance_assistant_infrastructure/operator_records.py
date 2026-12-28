"""Immutable local operator records for Finance deployment transactions."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any, Literal, Protocol, TypeVar
from urllib.parse import urlsplit

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    StringConstraints,
    model_validator,
)

from finance_assistant_infrastructure.integration_input import document_digest
from finance_assistant_infrastructure.operator_diagnostics import OperatorDiagnostics

if TYPE_CHECKING:
    from finance_assistant_infrastructure.deployment_profile import (
        DeploymentProfilePreflightResult,
    )

Digest = Annotated[
    str,
    StringConstraints(pattern=r"^sha256:[0-9a-f]{64}$", min_length=71, max_length=71),
]
SourceRevision = Annotated[
    str,
    StringConstraints(pattern=r"^[0-9a-f]{40}$", min_length=40, max_length=40),
]
ImageReference = Annotated[
    str,
    StringConstraints(pattern=r"^[a-z0-9.-]+/[a-z0-9_./-]+@sha256:[0-9a-f]{64}$"),
]
DeploymentId = Annotated[
    str,
    StringConstraints(
        pattern=r"^[0-9]{8}T[0-9]{6}Z-[0-9a-f]{12}-r[1-9][0-9]*$",
        min_length=32,
        max_length=64,
    ),
]
QualificationKind = Literal["candidate", "release", "dirty"]
DeploymentStage = Literal["qualification", "staging"]

REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_OPERATOR_RECORDS_ROOT = REPO_ROOT / ".operator-records"
INTENT_RELATIVE_PATH = Path("records/deployment-intent.v1.json")
RUNTIME_PROFILE_RELATIVE_PATH = Path("records/runtime-profile.v1.json")
PREFLIGHT_RESULT_RELATIVE_PATH = Path("records/preflight-result.json")
PREFLIGHT_INPUT_RELATIVE_PATH = Path("inputs/preflight-result.json")
RESOLUTION_RELATIVE_PATH = Path("records/attachment-resolution.v1.json")
INTEGRATION_INPUT_RELATIVE_PATH = Path("inputs/finance-infrastructure-integration-input.v1.json")
PLATFORM_BUNDLE_RELATIVE_PATH = Path("inputs/platform-integration-bundle.v3.json")
MIGRATION_READBACK_RELATIVE_PATH = Path("migration/readback.v2.json")
LEGACY_MIGRATION_READBACK_RELATIVE_PATH = Path("migration/readback.v1.json")
DATABASE_PRIVILEGE_OPERATION_RELATIVE_PATH = Path("migration/database-privilege-operation.v1.json")
DATABASE_PRIVILEGE_RESULT_RELATIVE_PATH = Path("migration/database-privilege-result.v1.json")
DATABASE_PRIVILEGE_POLICY_RELATIVE_PATH = Path("migration/database-privileges.sql")
DATABASE_PRIVILEGE_VERIFICATION_RELATIVE_PATH = Path(
    "migration/database-privileges-verification.sql"
)
MIGRATION_ATTEMPTS_RELATIVE_PATH = Path("migration/attempts")
LIVE_PROVIDER_CAPABILITY_ACTIVATION_RELATIVE_PATH = Path(
    "records/live-provider-capability-activation.v1.json"
)
KNOWLEDGE_EVIDENCE_RELATIVE_PATH = Path("knowledge/release-evidence.v1.json")
KNOWLEDGE_CONTRACT_RELATIVE_PATH = Path("knowledge/release-contract.v1.json")
KNOWLEDGE_OPERATION_RELATIVE_PATH = Path("knowledge/release-operation.v1.json")
ATTACHMENT_READBACK_RELATIVE_PATH = Path("attachments/readback.v1.json")
QUALIFICATION_RESULT_RELATIVE_PATH = Path("qualification/candidate-result.v1.json")
RELEASE_QUALIFICATION_RESULT_RELATIVE_PATH = Path("qualification/release-result.v1.json")
IMAGE_PUBLICATION_RELATIVE_PATH = Path("records/image-publication.v1.json")
OWNER_BOOTSTRAP_ROOT_RELATIVE_PATH = Path("staging/owner-bootstrap")
OWNER_BOOTSTRAP_OPERATION_RELATIVE_PATH = Path("operation.v1.json")
OWNER_BOOTSTRAP_RESULT_RELATIVE_PATH = Path("result.v1.json")
OWNER_BOOTSTRAP_CLEANUP_RECOVERY_RELATIVE_PATH = Path("cleanup-recovery.v1.json")
BOOTSTRAP_BACKEND_SELECTION_RELATIVE_PATH = Path("terraform/bootstrap/backend-selection.v1.json")
BOOTSTRAP_LOCAL_APPLY_CHECKPOINT_RELATIVE_PATH = Path(
    "terraform/bootstrap/local-apply-checkpoint.v1.json"
)

SAFE_RUNTIME_OVERRIDE_KEYS = frozenset(
    {
        "AIFA_LOG_LEVEL",
        "AIFA_OBSERVABILITY_MODE",
        "AIFA_OTEL_EXPORT_ENABLED",
        "AIFA_OTEL_EXPORTER_OTLP_ENDPOINT",
        "AIFA_OTEL_METRIC_EXPORT_INTERVAL_MILLIS",
        "AIFA_WORKFLOW_MAXIMUM_GRAPH_HOPS",
    }
)
_KNOWLEDGE_ARTIFACT_PATHSPEC = ":(exclude)backend/artifacts/knowledge/**"


def _deployment_stage(qualification_kind: QualificationKind) -> DeploymentStage:
    """Map non-release testing to the isolated qualification workload label."""

    return "staging" if qualification_kind == "release" else "qualification"


class OperatorRecordError(ValueError):
    """Raised before external mutation when an operator transaction is invalid."""


class _ClosedModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


RecordModel = TypeVar("RecordModel", bound=BaseModel)


@dataclass(frozen=True)
class PreflightResultSelection:
    """Newest validated durable Stage 1 result selected for one intent execution.

    ``path`` is the canonical append-only history location, ``result`` is the closed validated
    non-secret profile record, and ``digest`` binds its canonical content. Constructing this value
    performs no mutation; ``OperatorRecordStore.latest_preflight_result`` owns filesystem access,
    path validation, deterministic ordering, and expected refusal behavior.
    """

    path: Path
    result: DeploymentProfilePreflightResult
    digest: Digest


class RuntimeProfile(_ClosedModel):
    """Immutable non-secret runtime profile frozen with one deployment intent."""

    contract_version: Literal[1] = 1
    document_kind: Literal["finance-runtime-profile"] = "finance-runtime-profile"
    application_id: Literal["finance-assistant"] = "finance-assistant"
    target_environment: Literal["staging"] = "staging"
    qualification_kind: QualificationKind
    deployment_stage: DeploymentStage
    provider_mode: Literal["credential_free", "live"] = "credential_free"
    model_mode: Literal["credential_free", "openai_live"] = "credential_free"
    preflight_result_digest: Digest | None = None
    backend_overrides: dict[str, str] = Field(default_factory=dict)
    secret_payloads_recorded: Literal[False] = False

    @model_validator(mode="after")
    def validate_profile(self) -> RuntimeProfile:
        """Reject secret, derived, or malformed runtime overrides."""

        if self.deployment_stage != _deployment_stage(self.qualification_kind):
            raise ValueError("runtime stage does not match qualification kind")
        if self.provider_mode == "credential_free":
            if self.model_mode != "credential_free":
                raise ValueError("credential-free runtime requires credential-free model mode")
        elif self.model_mode != "openai_live" or self.preflight_result_digest is None:
            raise ValueError("live runtime requires a bound live preflight result")
        unsupported = sorted(set(self.backend_overrides) - SAFE_RUNTIME_OVERRIDE_KEYS)
        if unsupported:
            raise ValueError(f"runtime profile contains unsupported keys: {', '.join(unsupported)}")
        validate_runtime_overrides(self.backend_overrides)
        return self


class DeploymentIntent(_ClosedModel):
    """Approved immutable intent for one exact Finance deployment transaction."""

    contract_version: Literal[1] = 1
    document_kind: Literal["finance-deployment-intent"] = "finance-deployment-intent"
    deployment_id: DeploymentId
    application_id: Literal["finance-assistant"] = "finance-assistant"
    target_environment: Literal["staging"] = "staging"
    qualification_kind: QualificationKind
    deployment_stage: DeploymentStage
    application_source_revision: SourceRevision
    source_branch: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,254}$")
    source_clean: bool = True
    source_pushed: bool
    source_snapshot_digest: Digest | None = None
    project_id: str = Field(pattern=r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
    project_number: str = Field(pattern=r"^[1-9][0-9]{5,18}$")
    attachment_revision: StrictInt = Field(ge=1, le=2_147_483_647)
    previous_attachment_revision: StrictInt | None = Field(
        default=None,
        ge=1,
        le=2_147_483_647,
    )
    runtime_profile_digest: Digest
    provider_mode: Literal["credential_free", "live"] | None = None
    model_mode: Literal["credential_free", "openai_live"] | None = None
    preflight_result_digest: Digest | None = None
    provider_policy_digest: Digest | None = None
    live_provider_configuration_digest: Digest | None = None
    predecessor_activation_digest: Digest | None = None
    predecessor_deployment_id: DeploymentId | None = None
    authenticated_gcloud_account: str = Field(min_length=3, max_length=320)
    approved_at: AwareDatetime
    approved: Literal[True] = True

    @model_validator(mode="after")
    def validate_intent(self) -> DeploymentIntent:
        """Require M12 branch/stage semantics and a monotonic attachment revision."""

        expected_stage = _deployment_stage(self.qualification_kind)
        if self.deployment_stage != expected_stage:
            raise ValueError("deployment stage does not match qualification kind")
        if self.qualification_kind == "candidate" and self.source_branch == "main":
            raise ValueError("Candidate deployment requires a non-main source branch")
        if self.qualification_kind == "release" and self.source_branch != "main":
            raise ValueError("Release deployment requires the main source branch")
        if self.qualification_kind == "dirty":
            if self.source_snapshot_digest is None:
                raise ValueError("dirty test deployment requires an exact local source snapshot")
        elif (
            not self.source_clean
            or not self.source_pushed
            or self.source_snapshot_digest is not None
        ):
            raise ValueError("Candidate and Release deployments require clean pushed source")
        if self.previous_attachment_revision is None:
            if self.attachment_revision != 1:
                raise ValueError("first attachment revision must be one")
        elif self.attachment_revision != self.previous_attachment_revision + 1:
            raise ValueError("attachment revision must immediately follow its predecessor")
        preflight_binding = (
            self.provider_mode,
            self.model_mode,
            self.provider_policy_digest,
        )
        if self.preflight_result_digest is None:
            if any(value is not None for value in preflight_binding) or any(
                value is not None
                for value in (
                    self.live_provider_configuration_digest,
                    self.predecessor_activation_digest,
                    self.predecessor_deployment_id,
                )
            ):
                raise ValueError("unbound intent cannot contain preflight-derived values")
        elif any(value is None for value in preflight_binding):
            raise ValueError("bound intent requires complete preflight identity")
        elif self.provider_mode == "credential_free":
            if self.model_mode != "credential_free" or any(
                value is not None
                for value in (
                    self.live_provider_configuration_digest,
                    self.predecessor_activation_digest,
                    self.predecessor_deployment_id,
                )
            ):
                raise ValueError("credential-free intent contains live preflight evidence")
        elif (
            self.model_mode != "openai_live"
            or self.live_provider_configuration_digest is None
            or self.predecessor_activation_digest is None
            or self.predecessor_deployment_id is None
        ):
            raise ValueError("live intent preflight evidence is incomplete")
        return self


class ProviderSecretMetadata(_ClosedModel):
    """Foundation-owned provider secret container IDs without versions or payloads."""

    model: str = Field(pattern=r"^[A-Za-z0-9_-]{1,255}$")
    market: str = Field(pattern=r"^[A-Za-z0-9_-]{1,255}$")
    news: str = Field(pattern=r"^[A-Za-z0-9_-]{1,255}$")

    @model_validator(mode="after")
    def validate_distinct_ids(self) -> ProviderSecretMetadata:
        """Require a separate durable container for every required provider role."""

        if len({self.model, self.market, self.news}) != 3:
            raise ValueError("provider secret metadata requires three distinct containers")
        return self


class RuntimeSecretBinding(_ClosedModel):
    """One backend environment name bound to an exact numeric secret version."""

    environment_variable: str = Field(pattern=r"^AIFA_[A-Z0-9_]+$")
    id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,255}$")
    version: str = Field(pattern=r"^[1-9][0-9]*$")


class LiveProviderRuntimeProjection(_ClosedModel):
    """Complete non-secret backend projection for one live Application Release."""

    model_provider: Literal["openai"] = "openai"
    model: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]*$")
    market_provider: Literal["alpha_vantage", "massive"]
    news_provider: Literal["tavily"] = "tavily"
    model_request_budget: StrictInt = Field(ge=1, le=24)
    market_request_budget: StrictInt = Field(ge=1, le=100)
    market_requests_per_minute: StrictInt = Field(ge=1, le=600)
    news_request_budget: StrictInt = Field(ge=1, le=100)
    news_requests_per_minute: StrictInt = Field(ge=1, le=600)
    run_deadline_seconds: StrictInt = Field(ge=5, le=300)
    market_entitlement: str = Field(min_length=1, max_length=512)
    news_entitlement: str = Field(min_length=1, max_length=512)
    model_secret: RuntimeSecretBinding
    market_secret: RuntimeSecretBinding
    news_secret: RuntimeSecretBinding
    durable_provider_cache_allowed: Literal[False] = False
    automatic_fallback_allowed: Literal[False] = False
    feature_entitlement_status: Literal["not_implemented_out_of_scope"] = (
        "not_implemented_out_of_scope"
    )
    secret_payloads_recorded: Literal[False] = False

    @model_validator(mode="after")
    def validate_bindings(self) -> LiveProviderRuntimeProjection:
        """Bind each selected provider to its only accepted runtime environment name."""

        expected_market_environment = {
            "alpha_vantage": "AIFA_ALPHA_VANTAGE_API_KEY",
            "massive": "AIFA_MASSIVE_API_KEY",
        }[self.market_provider]
        expected_environments = (
            "AIFA_OPENAI_API_KEY",
            expected_market_environment,
            "AIFA_TAVILY_API_KEY",
        )
        bindings = (self.model_secret, self.market_secret, self.news_secret)
        if tuple(binding.environment_variable for binding in bindings) != expected_environments:
            raise ValueError("live-provider runtime secret environment does not match selection")
        if len({binding.id for binding in bindings}) != 3:
            raise ValueError("live-provider runtime requires three distinct secret containers")
        return self


class AttachmentResolution(_ClosedModel):
    """Immutable generated values required to compile one attachment plan.

    Historical checkpoint-4 credential-free records omit the provider fields and continue to load
    with their explicit credential-free defaults. Every newly generated record includes foundation
    secret metadata; a live record additionally binds one immutable capability activation and its
    complete backend-only runtime projection. The record contains selectors only, never payloads.
    """

    contract_version: Literal[1] = 1
    document_kind: Literal["finance-attachment-resolution"] = "finance-attachment-resolution"
    deployment_id: DeploymentId
    intent_digest: Digest
    runtime_profile_digest: Digest
    integration_input_digest: Digest
    knowledge_release_evidence_digest: Digest
    migration_readback_digest: Digest
    backend_image: ImageReference
    frontend_image: ImageReference
    cloud_sql_proxy_image: ImageReference
    backend_service_account_email: str
    frontend_service_account_email: str
    instance_connection_name: str
    database_name: str = Field(pattern=r"^[a-z][a-z0-9_]{2,62}$")
    qdrant_url: str = Field(pattern=r"^https://[^\s]+$")
    qdrant_secret_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,255}$")
    qdrant_secret_version: str = Field(pattern=r"^[1-9][0-9]*$")
    provider_mode: Literal["credential_free", "live"] = "credential_free"
    model_mode: Literal["credential_free", "openai_live"] = "credential_free"
    provider_secret_metadata: ProviderSecretMetadata | None = None
    live_provider_capability_activation_digest: Digest | None = None
    live_provider_runtime: LiveProviderRuntimeProjection | None = None
    resolved_at: AwareDatetime
    secret_payloads_recorded: Literal[False] = False

    @model_validator(mode="after")
    def validate_provider_projection(self) -> AttachmentResolution:
        """Require complete live projection or an explicitly binding-free credential-free one."""

        if self.provider_mode == "credential_free":
            if self.model_mode != "credential_free" or any(
                value is not None
                for value in (
                    self.live_provider_capability_activation_digest,
                    self.live_provider_runtime,
                )
            ):
                raise ValueError("credential-free resolution contains live-provider projection")
        elif (
            self.model_mode != "openai_live"
            or self.provider_secret_metadata is None
            or self.live_provider_capability_activation_digest is None
            or self.live_provider_runtime is None
        ):
            raise ValueError("live attachment resolution is incomplete")
        if self.provider_secret_metadata is not None and self.live_provider_runtime is not None:
            expected = self.provider_secret_metadata
            runtime = self.live_provider_runtime
            if (
                runtime.model_secret.id != expected.model
                or runtime.market_secret.id != expected.market
                or runtime.news_secret.id != expected.news
            ):
                raise ValueError("live runtime secret bindings disagree with foundation metadata")
        return self


class ImagePublicationRecord(_ClosedModel):
    """Immutable digest-pinned image set for one exact Finance source revision."""

    contract_version: Literal[1] = 1
    document_kind: Literal["finance-image-publication"] = "finance-image-publication"
    deployment_id: DeploymentId
    application_source_revision: SourceRevision
    project_id: str = Field(pattern=r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
    region: str = Field(pattern=r"^[a-z][a-z0-9-]{1,61}[a-z0-9]$")
    backend_source_image: ImageReference
    frontend_source_image: ImageReference
    cloud_sql_proxy_source_image: ImageReference
    backend_image: ImageReference
    frontend_image: ImageReference
    cloud_sql_proxy_image: ImageReference
    status: Literal["succeeded"] = "succeeded"
    published_at: AwareDatetime
    secret_payloads_recorded: Literal[False] = False

    @model_validator(mode="after")
    def validate_image_ownership(self) -> ImagePublicationRecord:
        """Require exact source repositories and the Finance-owned destination repository."""

        expected_sources = {
            "backend": "ghcr.io/hankgalt/ai-finance-assitant-backend@sha256:",
            "frontend": "ghcr.io/hankgalt/ai-finance-assitant-frontend@sha256:",
            "proxy": "gcr.io/cloud-sql-connectors/cloud-sql-proxy@sha256:",
        }
        expected_targets = {
            "backend": (
                f"{self.region}-docker.pkg.dev/{self.project_id}/finance-containers/"
                "finance-assistant-backend@sha256:"
            ),
            "frontend": (
                f"{self.region}-docker.pkg.dev/{self.project_id}/finance-containers/"
                "finance-assistant-frontend@sha256:"
            ),
            "proxy": (
                f"{self.region}-docker.pkg.dev/{self.project_id}/finance-containers/"
                "cloud-sql-proxy@sha256:"
            ),
        }
        comparisons = {
            "backend source": self.backend_source_image.startswith(expected_sources["backend"]),
            "frontend source": self.frontend_source_image.startswith(expected_sources["frontend"]),
            "proxy source": self.cloud_sql_proxy_source_image.startswith(expected_sources["proxy"]),
            "backend target": self.backend_image.startswith(expected_targets["backend"]),
            "frontend target": self.frontend_image.startswith(expected_targets["frontend"]),
            "proxy target": self.cloud_sql_proxy_image.startswith(expected_targets["proxy"]),
            "backend digest": self.backend_source_image.rsplit("@", 1)[1]
            == self.backend_image.rsplit("@", 1)[1],
            "frontend digest": self.frontend_source_image.rsplit("@", 1)[1]
            == self.frontend_image.rsplit("@", 1)[1],
            "proxy digest": self.cloud_sql_proxy_source_image.rsplit("@", 1)[1]
            == self.cloud_sql_proxy_image.rsplit("@", 1)[1],
        }
        failures = sorted(name for name, valid in comparisons.items() if not valid)
        if failures:
            raise ValueError(f"image publication disagrees: {', '.join(failures)}")
        return self


class CandidateQualificationOutcome(_ClosedModel):
    """One bounded successful EVAL-21 Candidate outcome without application data."""

    name: Literal[
        "source_and_transaction",
        "active_registration",
        "attachment_posture",
        "anonymous_and_direct_origin_denial",
        "detachment_refusal",
        "credential_free_runtime",
        "live_provider_capability",
        "live_provider_rights_and_budgets",
        "live_provider_readiness",
        "live_model_usage",
        "live_market_provenance",
        "live_news_attribution",
        "log_and_trace_redaction",
        "knowledge_and_schema",
        "temporary_capability_cleanup",
        "owner_app_platform_identity",
        "longest_mount_routing",
        "assistant_rag_and_sse",
        "portfolio_market_goals_history_inspector",
        "accessibility",
        "synthetic_state_cleanup",
    ]
    status: Literal["passed"] = "passed"


class CandidateQualificationResult(_ClosedModel):
    """Immutable least-data result for one exact credential-free or live M12 Candidate."""

    contract_version: Literal[1] = 1
    document_kind: Literal["finance-app-platform-candidate-qualification"] = (
        "finance-app-platform-candidate-qualification"
    )
    deployment_id: DeploymentId
    application_source_revision: SourceRevision
    attachment_revision: StrictInt = Field(ge=1, le=2_147_483_647)
    target_environment: Literal["staging"] = "staging"
    qualification_kind: Literal["candidate"] = "candidate"
    project_id: str = Field(pattern=r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
    project_number: str = Field(pattern=r"^[1-9][0-9]{5,18}$")
    platform_source_revision: SourceRevision
    integration_bundle_digest: Digest
    route_intent: Literal["/finance_assistant"] = "/finance_assistant"
    intent_digest: Digest
    runtime_profile_digest: Digest
    image_publication_digest: Digest
    backend_image: ImageReference
    frontend_image: ImageReference
    handoff_digest: Digest
    handoff_request_digest: Digest
    application_activation_digest: Digest | None = None
    attachment_readback_digest: Digest
    live_provider_capability_activation_digest: Digest | None = None
    provider_policy_digest: Digest | None = None
    live_provider_configuration_digest: Digest | None = None
    knowledge_release_evidence_digest: Digest
    migration_readback_digest: Digest
    database_privilege_result_digest: Digest
    registration_generation: StrictInt = Field(ge=1, le=2_147_483_647)
    registration_generation_digest: Digest
    active_revision_name: str = Field(pattern=r"^app-platform-edge-g[1-9][0-9]*-[0-9a-f]{12}$")
    provider_mode: Literal["credential_free", "live"] = "credential_free"
    model_mode: Literal["credential_free", "openai_live"] = "credential_free"
    outcomes: tuple[CandidateQualificationOutcome, ...]
    cleanup: Literal["passed"] = "passed"
    failures: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    skips: tuple[str, ...] = ()
    limitations: tuple[
        Literal[
            "owner-only Candidate qualification; ordinary-user admission remains unqualified",
            "live providers are not enabled or called by this credential-free result",
            "whole-generation rollback and restoration are deferred to the Slice 6 entry gate",
            "future market-data Feature Entitlement is not implemented or qualified",
            "whole-generation rollback and restoration are deferred to the M12-W6 entry gate",
            "App Platform whole-generation rollback and restoration are deferred to M14",
            "App Platform whole-generation rollback and restoration are deferred to M13.1",
        ],
        ...,
    ]
    qualified_at: AwareDatetime
    status: Literal["qualified"] = "qualified"
    secret_payloads_recorded: Literal[False] = False
    identity_values_recorded: Literal[False] = False
    provider_payloads_recorded: Literal[False] = False
    browser_state_recorded: Literal[False] = False

    @model_validator(mode="after")
    def validate_complete_result(self) -> CandidateQualificationResult:
        """Require the complete canonical successful outcome set and no failure residue."""

        common_prefix = (
            "source_and_transaction",
            "active_registration",
            "attachment_posture",
            "anonymous_and_direct_origin_denial",
            "detachment_refusal",
        )
        common_suffix = (
            "knowledge_and_schema",
            "temporary_capability_cleanup",
            "owner_app_platform_identity",
            "longest_mount_routing",
            "assistant_rag_and_sse",
            "portfolio_market_goals_history_inspector",
            "accessibility",
            "synthetic_state_cleanup",
        )
        credential_free_expected = (
            *common_prefix,
            "credential_free_runtime",
            *common_suffix,
        )
        live_expected = (
            *common_prefix,
            "live_provider_capability",
            "live_provider_rights_and_budgets",
            "live_provider_readiness",
            "live_model_usage",
            "live_market_provenance",
            "live_news_attribution",
            "log_and_trace_redaction",
            *common_suffix,
        )
        expected = (
            credential_free_expected if self.provider_mode == "credential_free" else live_expected
        )
        if tuple(outcome.name for outcome in self.outcomes) != expected:
            raise ValueError("Candidate qualification outcomes are incomplete or unordered")
        if self.failures or self.warnings or self.skips:
            raise ValueError("qualified Candidate result cannot contain unresolved findings")
        if self.provider_mode == "credential_free":
            if self.model_mode != "credential_free" or any(
                value is not None
                for value in (
                    self.live_provider_capability_activation_digest,
                    self.provider_policy_digest,
                    self.live_provider_configuration_digest,
                )
            ):
                raise ValueError("credential-free Candidate contains live-provider evidence")
            expected_limitations = (
                "owner-only Candidate qualification; ordinary-user admission remains unqualified",
                "live providers are not enabled or called by this credential-free result",
            )
            legacy_limitations = (
                *expected_limitations,
                "whole-generation rollback and restoration are deferred to the Slice 6 entry gate",
            )
        else:
            if self.model_mode != "openai_live" or any(
                value is None
                for value in (
                    self.application_activation_digest,
                    self.live_provider_capability_activation_digest,
                    self.provider_policy_digest,
                    self.live_provider_configuration_digest,
                )
            ):
                raise ValueError("live Candidate evidence is incomplete")
            expected_limitations = (
                "owner-only Candidate qualification; ordinary-user admission remains unqualified",
                "future market-data Feature Entitlement is not implemented or qualified",
            )
            legacy_limitations = (
                *expected_limitations,
                "whole-generation rollback and restoration are deferred to the M12-W6 entry gate",
            )
        previous_limitations = (
            *expected_limitations,
            "App Platform whole-generation rollback and restoration are deferred to M14",
        )
        current_limitations = (
            *expected_limitations,
            "App Platform whole-generation rollback and restoration are deferred to M13.1",
        )
        if self.limitations not in {
            legacy_limitations,
            previous_limitations,
            current_limitations,
        }:
            raise ValueError("Candidate qualification limitations are incomplete or unordered")
        return self


class ReleaseQualificationResult(_ClosedModel):
    """Immutable least-data result for one exact owner-only live staging Release.

    The result binds the accepted Finance source, accepted and qualified App Platform source,
    complete live-provider capability, active Registration Generation, deployed product journey,
    and cleanup evidence. It records no provider payload, identity value, browser state, prompt,
    application value, or secret payload. It proves no App Platform generation rollback or
    restoration and grants no production qualification.
    """

    contract_version: Literal[1] = 1
    document_kind: Literal["finance-app-platform-release-qualification"] = (
        "finance-app-platform-release-qualification"
    )
    deployment_id: DeploymentId
    application_source_revision: SourceRevision
    attachment_revision: StrictInt = Field(ge=1, le=2_147_483_647)
    target_environment: Literal["staging"] = "staging"
    qualification_kind: Literal["release"] = "release"
    project_id: str = Field(pattern=r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
    project_number: str = Field(pattern=r"^[1-9][0-9]{5,18}$")
    platform_source_revision: SourceRevision
    integration_bundle_digest: Digest
    route_intent: Literal["/finance_assistant"] = "/finance_assistant"
    intent_digest: Digest
    runtime_profile_digest: Digest
    image_publication_digest: Digest
    backend_image: ImageReference
    frontend_image: ImageReference
    handoff_digest: Digest
    handoff_request_digest: Digest
    application_activation_digest: Digest
    attachment_readback_digest: Digest
    live_provider_capability_activation_digest: Digest
    provider_policy_digest: Digest
    live_provider_configuration_digest: Digest
    knowledge_release_evidence_digest: Digest
    migration_readback_digest: Digest
    database_privilege_result_digest: Digest
    registration_generation: StrictInt = Field(ge=1, le=2_147_483_647)
    registration_generation_digest: Digest
    active_revision_name: str = Field(pattern=r"^app-platform-edge-g[1-9][0-9]*-[0-9a-f]{12}$")
    provider_mode: Literal["live"] = "live"
    model_mode: Literal["openai_live"] = "openai_live"
    outcomes: tuple[CandidateQualificationOutcome, ...]
    cleanup: Literal["passed"] = "passed"
    failures: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    skips: tuple[str, ...] = ()
    limitations: tuple[
        Literal[
            "owner-only Release qualification; ordinary-user admission remains unqualified",
            "future market-data Feature Entitlement is not implemented or qualified",
            "App Platform whole-generation rollback and restoration are deferred to M14",
            "App Platform whole-generation rollback and restoration are deferred to M13.1",
            "staging Release qualification does not qualify production activation",
        ],
        ...,
    ]
    qualified_at: AwareDatetime
    status: Literal["qualified"] = "qualified"
    secret_payloads_recorded: Literal[False] = False
    identity_values_recorded: Literal[False] = False
    provider_payloads_recorded: Literal[False] = False
    browser_state_recorded: Literal[False] = False

    @model_validator(mode="after")
    def validate_complete_result(self) -> ReleaseQualificationResult:
        """Require complete ordered live evidence and the bounded Release limitations."""

        expected_outcomes = (
            "source_and_transaction",
            "active_registration",
            "attachment_posture",
            "anonymous_and_direct_origin_denial",
            "detachment_refusal",
            "live_provider_capability",
            "live_provider_rights_and_budgets",
            "live_provider_readiness",
            "live_model_usage",
            "live_market_provenance",
            "live_news_attribution",
            "log_and_trace_redaction",
            "knowledge_and_schema",
            "temporary_capability_cleanup",
            "owner_app_platform_identity",
            "longest_mount_routing",
            "assistant_rag_and_sse",
            "portfolio_market_goals_history_inspector",
            "accessibility",
            "synthetic_state_cleanup",
        )
        if tuple(outcome.name for outcome in self.outcomes) != expected_outcomes:
            raise ValueError("Release qualification outcomes are incomplete or unordered")
        if self.failures or self.warnings or self.skips:
            raise ValueError("qualified Release result cannot contain unresolved findings")
        previous_limitations = (
            "owner-only Release qualification; ordinary-user admission remains unqualified",
            "future market-data Feature Entitlement is not implemented or qualified",
            "App Platform whole-generation rollback and restoration are deferred to M14",
            "staging Release qualification does not qualify production activation",
        )
        current_limitations = (
            "owner-only Release qualification; ordinary-user admission remains unqualified",
            "future market-data Feature Entitlement is not implemented or qualified",
            "App Platform whole-generation rollback and restoration are deferred to M13.1",
            "staging Release qualification does not qualify production activation",
        )
        if self.limitations not in {previous_limitations, current_limitations}:
            raise ValueError("Release qualification limitations are incomplete or unordered")
        return self


class DatabasePrivilegeOperationRecord(_ClosedModel):
    """Approved immutable binding for temporary database privilege initialization."""

    contract_version: Literal[1] = 1
    document_kind: Literal["finance-database-privilege-operation"] = (
        "finance-database-privilege-operation"
    )
    deployment_id: DeploymentId
    intent_digest: Digest
    application_source_revision: SourceRevision
    project_id: str = Field(pattern=r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
    project_number: str = Field(pattern=r"^[1-9][0-9]{5,18}$")
    region: str = Field(pattern=r"^[a-z][a-z0-9-]{1,61}[a-z0-9]$")
    instance_name: Literal["aifa-staging-postgres"] = "aifa-staging-postgres"
    database_name: Literal["aifa"] = "aifa"
    schema_name: Literal["public"] = "public"
    operator_account: str = Field(min_length=3, max_length=320)
    migration_role: str = Field(min_length=3, max_length=320)
    bootstrap_role: str | None = Field(default=None, min_length=3, max_length=320)
    runtime_role: str = Field(min_length=3, max_length=320)
    retention_role: str = Field(min_length=3, max_length=320)
    policy_digest: Digest
    verification_digest: Digest
    approved_at: AwareDatetime
    approved: Literal[True] = True
    secret_payloads_recorded: Literal[False] = False


class DatabasePrivilegeResultRecord(_ClosedModel):
    """Completed grant verification and temporary-capability cleanup evidence."""

    contract_version: Literal[1] = 1
    document_kind: Literal["finance-database-privilege-result"] = (
        "finance-database-privilege-result"
    )
    deployment_id: DeploymentId
    operation_digest: Digest
    policy_digest: Digest
    verification_digest: Digest
    grants_verified: Literal[True] = True
    temporary_owner_removed: Literal[True] = True
    data_api_disabled: Literal[True] = True
    status: Literal["succeeded"] = "succeeded"
    completed_at: AwareDatetime
    secret_payloads_recorded: Literal[False] = False


class MigrationAttemptRecord(_ClosedModel):
    """Bounded immutable outcome for one failed exact migration execution."""

    contract_version: Literal[1] = 1
    document_kind: Literal["finance-migration-attempt"] = "finance-migration-attempt"
    deployment_id: DeploymentId
    application_source_revision: SourceRevision
    project_id: str = Field(pattern=r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
    region: str = Field(pattern=r"^[a-z][a-z0-9-]{1,61}[a-z0-9]$")
    backend_image: ImageReference
    job_name: Literal["aifa-staging-migrate"] = "aifa-staging-migrate"
    execution_name: str = Field(pattern=r"^aifa-staging-migrate-[a-z0-9-]{1,40}$")
    failure_reason: str = Field(pattern=r"^[A-Za-z0-9_.-]{1,80}$")
    failure_message: Literal["migration task failed"] = "migration task failed"
    task_exit_codes: tuple[StrictInt, ...] = Field(max_length=32)
    status: Literal["failed"] = "failed"
    observed_at: AwareDatetime
    secret_payloads_recorded: Literal[False] = False


class SecretVersionBinding(_ClosedModel):
    """Protected Secret Manager resource metadata and positive numeric version binding."""

    id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,255}$")
    version: str = Field(pattern=r"^[1-9][0-9]*$")


class LiveProviderCapabilityActivationRecord(_ClosedModel):
    """Immutable proof that the durable staging live-provider capability is ready.

    The private record contains non-payload selections, exact dependency digests, positive enabled
    Secret Manager version selectors, and current operator attestations. It deliberately records
    no provider payload, runtime environment binding, or runtime IAM grant; those release-specific
    effects remain owned by the later attachments checkpoint. Protected resource IDs and selectors
    are never terminal presentation fields.
    """

    contract_version: Literal[1] = 1
    document_kind: Literal["finance-live-provider-capability-activation"] = (
        "finance-live-provider-capability-activation"
    )
    deployment_id: DeploymentId
    application_source_revision: SourceRevision
    target_environment: Literal["staging"] = "staging"
    qualification_kind: QualificationKind
    project_id: str = Field(pattern=r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
    project_number: str = Field(pattern=r"^[1-9][0-9]{5,18}$")
    provider_mode: Literal["live"] = "live"
    model_mode: Literal["openai_live"] = "openai_live"
    model_provider: Literal["openai"] = "openai"
    model: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]*$")
    market_provider: Literal["alpha_vantage", "massive"]
    news_provider: Literal["tavily"] = "tavily"
    intent_digest: Digest
    runtime_profile_digest: Digest
    preflight_result_digest: Digest
    live_requirements_digest: Digest
    provider_policy_digest: Digest
    live_provider_configuration_digest: Digest
    foundation_output_record_digest: Digest
    foundation_output_digest: Digest
    migration_readback_digest: Digest
    model_secret: SecretVersionBinding
    market_secret: SecretVersionBinding
    news_secret: SecretVersionBinding
    rights_reconfirmed_at: AwareDatetime
    activated_at: AwareDatetime
    status: Literal["succeeded"] = "succeeded"
    automatic_fallback_allowed: Literal[False] = False
    feature_entitlement_status: Literal["not_implemented_out_of_scope"] = (
        "not_implemented_out_of_scope"
    )
    runtime_bindings_created: Literal[False] = False
    runtime_iam_grants_created: Literal[False] = False
    secret_payloads_recorded: Literal[False] = False
    provider_payloads_recorded: Literal[False] = False

    @model_validator(mode="after")
    def validate_activation(self) -> LiveProviderCapabilityActivationRecord:
        """Require distinct containers and a non-retroactive activation timestamp."""

        secret_ids = (self.model_secret.id, self.market_secret.id, self.news_secret.id)
        if len(set(secret_ids)) != 3:
            raise ValueError("live-provider activation requires three distinct secret resources")
        if self.activated_at < self.rights_reconfirmed_at:
            raise ValueError("live-provider activation predates its rights confirmation")
        return self


class QualifiedKnowledgeReleaseSource(_ClosedModel):
    """Immutable origin of a digest-qualified knowledge release reused by a deployment."""

    deployment_id: DeploymentId
    application_source_revision: SourceRevision
    knowledge_contract_sha256: Digest
    knowledge_evidence_sha256: Digest
    qualified_at: AwareDatetime


class KnowledgeReleaseOperationRecord(_ClosedModel):
    """Transaction binding for a resumable Finance knowledge release."""

    contract_version: Literal[1] = 1
    document_kind: Literal["finance-knowledge-release-operation"] = (
        "finance-knowledge-release-operation"
    )
    deployment_id: DeploymentId
    qualification_kind: QualificationKind
    deployment_stage: DeploymentStage
    application_source_revision: SourceRevision
    project_id: str = Field(pattern=r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
    knowledge_contract_sha256: Digest
    knowledge_artifact_digest: Digest | None = None
    release_mode: Literal["published", "reused"] | None = None
    source_release: QualifiedKnowledgeReleaseSource | None = None
    runtime_secret: SecretVersionBinding
    release_secret: SecretVersionBinding
    created_at: AwareDatetime
    secret_payloads_recorded: Literal[False] = False

    @model_validator(mode="after")
    def validate_stage(self) -> KnowledgeReleaseOperationRecord:
        """Require the deployment stage implied by the immutable qualification kind."""

        expected = _deployment_stage(self.qualification_kind)
        if self.deployment_stage != expected:
            raise ValueError("knowledge release stage does not match qualification kind")
        if self.release_mode is not None and self.knowledge_artifact_digest is None:
            raise ValueError("knowledge release mode requires an artifact digest")
        if self.release_mode == "reused" and self.source_release is None:
            raise ValueError("reused knowledge release requires its qualified source")
        if self.release_mode != "reused" and self.source_release is not None:
            raise ValueError("only reused knowledge release may name a qualified source")
        return self


class PlatformIntegrationRecord(_ClosedModel):
    """Immutable binding for an application-validated Platform bundle projection."""

    contract_version: Literal[1] = 1
    document_kind: Literal["finance-platform-integration"] = "finance-platform-integration"
    deployment_id: DeploymentId
    application_id: Literal["finance-assistant"] = "finance-assistant"
    environment: Literal["staging"] = "staging"
    project_id: str = Field(pattern=r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
    project_number: str = Field(pattern=r"^[1-9][0-9]{5,18}$")
    platform_source_authority: Literal["accepted", "candidate"]
    platform_source_revision: SourceRevision
    qualification_status: Literal["qualified", "unqualified"]
    generation: StrictInt = Field(ge=1, le=2_147_483_647)
    integration_bundle_digest: Digest
    integration_bundle_file_digest: Digest
    infrastructure_input_digest: Digest
    imported_at: AwareDatetime
    secret_payloads_recorded: Literal[False] = False


class OwnerBootstrapOperationRecord(_ClosedModel):
    """Approved standalone capability for one initial-owner bootstrap attempt."""

    contract_version: Literal[1] = 1
    document_kind: Literal["finance-owner-bootstrap-operation"] = (
        "finance-owner-bootstrap-operation"
    )
    operation_id: str = Field(pattern=r"^[0-9]{8}T[0-9]{6}Z-[0-9a-f]{12}$")
    project_id: str = Field(pattern=r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
    project_number: str = Field(pattern=r"^[1-9][0-9]{5,18}$")
    region: Literal["us-west1"] = "us-west1"
    instance_name: Literal["aifa-staging-postgres"] = "aifa-staging-postgres"
    database_name: Literal["aifa"] = "aifa"
    backend_service_name: Literal["finance-backend"] = "finance-backend"
    backend_revision: str = Field(min_length=1, max_length=255)
    operator_account: str = Field(min_length=3, max_length=320)
    temporary_database_roles: tuple[str, str]
    approved_at: AwareDatetime
    approved: Literal[True] = True
    secret_payloads_recorded: Literal[False] = False

    @model_validator(mode="after")
    def validate_temporary_roles(self) -> OwnerBootstrapOperationRecord:
        expected_migration_role = f"finance-migration@{self.project_id}.iam"
        if self.temporary_database_roles != ("cloudsqlsuperuser", expected_migration_role):
            raise ValueError("owner-bootstrap temporary database roles disagree")
        return self


class OwnerBootstrapRecord(_ClosedModel):
    """Bounded immutable result for one standalone initial-owner bootstrap."""

    contract_version: Literal[1] = 1
    document_kind: Literal["finance-owner-bootstrap"] = "finance-owner-bootstrap"
    operation_id: str = Field(pattern=r"^[0-9]{8}T[0-9]{6}Z-[0-9a-f]{12}$")
    operation_digest: Digest
    project_id: str = Field(pattern=r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
    project_number: str = Field(pattern=r"^[1-9][0-9]{5,18}$")
    region: Literal["us-west1"] = "us-west1"
    principal_id: str = Field(pattern=r"^principal-[0-9a-f]{64}$")
    role: Literal["owner"] = "owner"
    status: Literal["active"] = "active"
    bootstrap_method: Literal["app_platform_authenticated_login"] = (
        "app_platform_authenticated_login"
    )
    identity_contract_version: Literal[2] = 2
    display_email_present: bool
    consumed_at: AwareDatetime
    observed_at: AwareDatetime
    temporary_database_user_removed: Literal[True] = True
    data_api_disabled: Literal[True] = True
    challenge_cleared_or_consumed: Literal[True] = True
    secret_payloads_recorded: Literal[False] = False


class OwnerBootstrapCleanupRecoveryRecord(_ClosedModel):
    """Verified removal of temporary capability used by one bootstrap attempt."""

    contract_version: Literal[1] = 1
    document_kind: Literal["finance-owner-bootstrap-cleanup-recovery"] = (
        "finance-owner-bootstrap-cleanup-recovery"
    )
    operation_id: str = Field(pattern=r"^[0-9]{8}T[0-9]{6}Z-[0-9a-f]{12}$")
    operation_digest: Digest
    project_id: str = Field(pattern=r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
    project_number: str = Field(pattern=r"^[1-9][0-9]{5,18}$")
    approved_at: AwareDatetime
    recovered_at: AwareDatetime
    approved: Literal[True] = True
    temporary_database_user_removed: Literal[True] = True
    data_api_disabled: Literal[True] = True
    secret_payloads_recorded: Literal[False] = False


class TerraformBootstrapBackendSelection(_ClosedModel):
    """Immutable choice between first-project local bootstrap and managed remote reuse."""

    contract_version: Literal[1] = 1
    document_kind: Literal["finance-terraform-bootstrap-backend-selection"] = (
        "finance-terraform-bootstrap-backend-selection"
    )
    deployment_id: DeploymentId
    project_id: str = Field(pattern=r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
    project_number: str = Field(pattern=r"^[1-9][0-9]{5,18}$")
    backend_mode: Literal["local_create", "remote_reuse"]
    state_bucket: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]{1,221}[a-z0-9]$")
    state_prefix: Literal["bootstrap"] = "bootstrap"
    observed_remote_lineage: str | None = Field(
        default=None,
        pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    )
    observed_remote_serial: StrictInt | None = Field(default=None, ge=0)
    secret_payloads_recorded: Literal[False] = False

    @model_validator(mode="after")
    def validate_backend_posture(self) -> TerraformBootstrapBackendSelection:
        """Keep local creation state-free and remote reuse bound to observed state identity."""

        has_remote_identity = (
            self.observed_remote_lineage is not None and self.observed_remote_serial is not None
        )
        if self.backend_mode == "remote_reuse" and not has_remote_identity:
            raise ValueError("remote bootstrap reuse requires observed state identity")
        if self.backend_mode == "local_create" and (
            self.observed_remote_lineage is not None or self.observed_remote_serial is not None
        ):
            raise ValueError("local bootstrap creation cannot bind existing remote state")
        return self


class TerraformBootstrapLocalApplyCheckpoint(_ClosedModel):
    """Resume a first bootstrap after local apply but before remote-state migration completes."""

    contract_version: Literal[1] = 1
    document_kind: Literal["finance-terraform-bootstrap-local-apply-checkpoint"] = (
        "finance-terraform-bootstrap-local-apply-checkpoint"
    )
    deployment_id: DeploymentId
    saved_plan_digest: Digest
    local_state_digest: Digest
    state_lineage: str = Field(
        pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
    )
    state_serial: StrictInt = Field(ge=0)
    status: Literal["local_apply_succeeded"] = "local_apply_succeeded"
    applied_at: AwareDatetime
    secret_payloads_recorded: Literal[False] = False


class ValidatedTerraformPlanRecord(_ClosedModel):
    """Digest-bound safe summary of one reviewed private Terraform saved plan."""

    contract_version: Literal[1] = 1
    document_kind: Literal["finance-validated-terraform-plan"] = "finance-validated-terraform-plan"
    deployment_id: DeploymentId
    plan_kind: Literal["bootstrap", "delivery", "foundation", "attachments"]
    intent_digest: Digest
    input_record_digests: dict[str, Digest]
    saved_plan_digest: Digest
    rendered_plan_digest: Digest
    terraform_version: str = Field(min_length=1, max_length=64)
    provider_versions: dict[str, str]
    resource_action_counts: dict[str, StrictInt]
    policy_status: Literal["passed"] = "passed"
    validated_at: AwareDatetime
    secret_payloads_recorded: Literal[False] = False


class TerraformApplyRecord(_ClosedModel):
    """Immutable result proving that one exact validated saved plan was applied."""

    contract_version: Literal[1] = 1
    document_kind: Literal["finance-terraform-apply"] = "finance-terraform-apply"
    deployment_id: DeploymentId
    plan_kind: Literal["bootstrap", "delivery", "foundation", "attachments"]
    validated_plan_record_digest: Digest
    saved_plan_digest: Digest
    application_source_revision: SourceRevision
    status: Literal["succeeded"] = "succeeded"
    applied_at: AwareDatetime
    secret_payloads_recorded: Literal[False] = False


class TerraformOutputRecord(_ClosedModel):
    """Immutable digest binding for one private, explicitly non-secret Terraform output asset."""

    contract_version: Literal[1] = 1
    document_kind: Literal["finance-terraform-output"] = "finance-terraform-output"
    deployment_id: DeploymentId
    plan_kind: Literal["bootstrap", "delivery", "foundation", "attachments"]
    apply_record_digest: Digest
    output_digest: Digest
    recorded_at: AwareDatetime
    secret_payloads_recorded: Literal[False] = False


class RepositoryState(_ClosedModel):
    """Exact local Git state used to derive a deployment intent."""

    revision: SourceRevision
    branch: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,254}$")
    clean: bool
    pushed: bool
    source_snapshot_digest: Digest | None = None

    @model_validator(mode="after")
    def validate_snapshot(self) -> RepositoryState:
        """Require modified state to be digest-bound while permitting clean test snapshots."""

        if not self.clean and self.source_snapshot_digest is None:
            raise ValueError("repository source snapshot posture is invalid")
        return self


class GitRunner(Protocol):
    """Execute bounded read-only Git commands for repository-state inspection."""

    def run(self, arguments: Sequence[str], *, cwd: Path) -> str:
        """Return stdout for one read-only Git command or raise a bounded refusal."""


class SubprocessGitRunner:
    """Read Git state without shell expansion or repository mutation."""

    def __init__(self, diagnostics: OperatorDiagnostics | None = None) -> None:
        """Select canonical diagnostics only for entry points that have adopted them."""

        self._diagnostics = diagnostics

    def run(self, arguments: Sequence[str], *, cwd: Path) -> str:
        """Run one allow-listed Git argument vector and return stripped stdout."""

        allowed = {
            ("rev-parse", "HEAD"),
            ("symbolic-ref", "--quiet", "--short", "HEAD"),
            ("status", "--porcelain", "--untracked-files=all"),
            ("rev-parse", "@{upstream}"),
            ("diff", "--binary", "HEAD", "--", ".", _KNOWLEDGE_ARTIFACT_PATHSPEC),
            (
                "ls-files",
                "--others",
                "--exclude-standard",
                "-z",
                "--",
                ".",
                _KNOWLEDGE_ARTIFACT_PATHSPEC,
            ),
        }
        command = tuple(arguments)
        if command not in allowed:
            raise OperatorRecordError("repository inspection command is not allowed")
        try:
            completed = subprocess.run(
                ["git", *arguments],
                cwd=cwd,
                check=False,
                capture_output=True,
                text=True,
                timeout=30,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            if self._diagnostics is not None:
                raise self._diagnostics.unexpected("inspect-repository", error) from error
            raise OperatorRecordError("repository state could not be inspected") from error
        except Exception as error:
            if self._diagnostics is None:
                raise
            raise self._diagnostics.unexpected("inspect-repository", error) from error
        if completed.returncode != 0:
            raise OperatorRecordError("repository state could not be inspected")
        return completed.stdout.strip()


def inspect_repository_state(
    runner: GitRunner | None = None,
    *,
    repository_root: Path = REPO_ROOT,
    allow_dirty: bool = False,
    allow_generated_knowledge: bool = False,
) -> RepositoryState:
    """Bind qualifying source or one exact staging-only dirty test snapshot."""

    selected = runner or SubprocessGitRunner()
    revision = selected.run(["rev-parse", "HEAD"], cwd=repository_root)
    branch = selected.run(["symbolic-ref", "--quiet", "--short", "HEAD"], cwd=repository_root)
    status = selected.run(["status", "--porcelain", "--untracked-files=all"], cwd=repository_root)
    try:
        upstream = selected.run(["rev-parse", "@{upstream}"], cwd=repository_root)
    except OperatorRecordError:
        if not allow_dirty:
            raise
        upstream = None
    pushed = upstream == revision
    filtered_inspection = allow_dirty or allow_generated_knowledge
    if status and not filtered_inspection:
        raise OperatorRecordError("deployment source must have a clean working tree")
    if not allow_dirty and not pushed:
        raise OperatorRecordError("deployment source must be pushed at its exact revision")
    if not filtered_inspection:
        return RepositoryState(revision=revision, branch=branch, clean=True, pushed=True)
    tracked_diff = selected.run(
        ["diff", "--binary", "HEAD", "--", ".", _KNOWLEDGE_ARTIFACT_PATHSPEC],
        cwd=repository_root,
    )
    untracked = selected.run(
        [
            "ls-files",
            "--others",
            "--exclude-standard",
            "-z",
            "--",
            ".",
            _KNOWLEDGE_ARTIFACT_PATHSPEC,
        ],
        cwd=repository_root,
    )
    digest = hashlib.sha256()
    digest.update(b"finance-dirty-source-v1\0")
    digest.update(revision.encode("ascii"))
    digest.update(b"\0tracked\0")
    digest.update(tracked_diff.encode("utf-8"))
    digest.update(b"\0untracked\0")
    for relative in sorted(value for value in untracked.split("\0") if value):
        path = (repository_root / relative).resolve()
        try:
            path.relative_to(repository_root.resolve())
        except ValueError as error:
            raise OperatorRecordError("dirty source contains an invalid untracked path") from error
        if path.is_symlink() or not path.is_file():
            raise OperatorRecordError("dirty source contains an unsupported untracked path")
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        try:
            with path.open("rb") as source:
                while chunk := source.read(1024 * 1024):
                    digest.update(chunk)
        except OSError as error:
            raise OperatorRecordError("dirty source could not be read") from error
        digest.update(b"\0")
    if not allow_dirty:
        if tracked_diff or untracked:
            raise OperatorRecordError(
                "repository changes outside generated knowledge evidence are not allowed"
            )
        return RepositoryState(revision=revision, branch=branch, clean=True, pushed=True)
    return RepositoryState(
        revision=revision,
        branch=branch,
        clean=not tracked_diff and not untracked,
        pushed=pushed,
        source_snapshot_digest=f"sha256:{digest.hexdigest()}",
    )


def verify_repository_source(
    intent: DeploymentIntent,
    runner: GitRunner | None = None,
    *,
    repository_root: Path = REPO_ROOT,
) -> RepositoryState:
    """Rebind the current repository to one immutable qualifying or dirty intent."""

    state = inspect_repository_state(
        runner,
        repository_root=repository_root,
        allow_dirty=intent.qualification_kind == "dirty",
        allow_generated_knowledge=intent.qualification_kind != "dirty",
    )
    if (
        state.revision != intent.application_source_revision
        or state.branch != intent.source_branch
        or state.clean != intent.source_clean
        or state.source_snapshot_digest != intent.source_snapshot_digest
    ):
        raise OperatorRecordError(
            "repository source does not match the immutable Deployment Intent"
        )
    return state


def build_runtime_profile(
    *,
    qualification_kind: QualificationKind,
    runtime_overrides: Mapping[str, str],
    preflight_result: DeploymentProfilePreflightResult | None = None,
    preflight_result_digest: str | None = None,
) -> RuntimeProfile:
    """Derive one runtime profile from bounded overrides and an optional Stage 1 result.

    Existing credential-free transactions that predate M12-W5 remain representable when both
    preflight arguments are absent. New intent execution supplies the validated durable Stage 1
    result and its canonical digest; live mode is never constructible without that binding. The
    function performs no file, provider, prompt, environment, or mutation operation.
    """

    deployment_stage = _deployment_stage(qualification_kind)
    if (preflight_result is None) != (preflight_result_digest is None):
        raise OperatorRecordError("runtime profile preflight binding is incomplete")
    if preflight_result is not None:
        if preflight_result.qualification_kind != qualification_kind:
            raise OperatorRecordError("runtime profile preflight qualification kind disagrees")
        if document_digest(preflight_result) != preflight_result_digest:
            raise OperatorRecordError("runtime profile preflight digest disagrees")
    return RuntimeProfile(
        qualification_kind=qualification_kind,
        deployment_stage=deployment_stage,
        provider_mode=(
            preflight_result.provider_mode if preflight_result is not None else "credential_free"
        ),
        model_mode=(
            preflight_result.model_mode if preflight_result is not None else "credential_free"
        ),
        preflight_result_digest=preflight_result_digest,
        backend_overrides=dict(sorted(runtime_overrides.items())),
    )


def build_deployment_intent(
    *,
    qualification_kind: QualificationKind,
    repository_state: RepositoryState,
    project_id: str,
    project_number: str,
    authenticated_gcloud_account: str,
    previous_attachment_revision: int | None,
    runtime_profile: RuntimeProfile,
    approved_at: datetime,
    preflight_result: DeploymentProfilePreflightResult | None = None,
) -> DeploymentIntent:
    """Build one immutable intent after all displayed values receive approval.

    New M12-W5 executions pass the exact selected Stage 1 model already bound by the runtime
    profile. Legacy credential-free test and historical construction may omit it only when the
    runtime profile has no preflight digest. The function validates all source, project, profile,
    and digest relationships in memory and performs no external access or mutation.
    """

    if approved_at.tzinfo is None or approved_at.utcoffset() is None:
        raise OperatorRecordError("approval time must be timezone-aware")
    if (preflight_result is None) != (runtime_profile.preflight_result_digest is None):
        raise OperatorRecordError("deployment intent preflight binding is incomplete")
    if preflight_result is not None:
        bindings = {
            "qualification kind": preflight_result.qualification_kind == qualification_kind,
            "source revision": (
                preflight_result.application_source_revision == repository_state.revision
            ),
            "source snapshot": (
                preflight_result.source_snapshot_digest == repository_state.source_snapshot_digest
            ),
            "project ID": preflight_result.project_id == project_id,
            "project number": preflight_result.project_number == project_number,
            "provider mode": preflight_result.provider_mode == runtime_profile.provider_mode,
            "model mode": preflight_result.model_mode == runtime_profile.model_mode,
            "digest": (
                document_digest(preflight_result) == runtime_profile.preflight_result_digest
            ),
        }
        failures = sorted(name for name, valid in bindings.items() if not valid)
        if failures:
            raise OperatorRecordError(
                "deployment intent preflight disagrees: " + ", ".join(failures)
            )
    attachment_revision = (previous_attachment_revision or 0) + 1
    timestamp = approved_at.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    deployment_id = f"{timestamp}-{repository_state.revision[:12]}-r{attachment_revision}"
    try:
        return DeploymentIntent(
            deployment_id=deployment_id,
            qualification_kind=qualification_kind,
            deployment_stage=runtime_profile.deployment_stage,
            application_source_revision=repository_state.revision,
            source_branch=repository_state.branch,
            source_clean=repository_state.clean,
            source_pushed=repository_state.pushed,
            source_snapshot_digest=repository_state.source_snapshot_digest,
            project_id=project_id,
            project_number=project_number,
            attachment_revision=attachment_revision,
            previous_attachment_revision=previous_attachment_revision,
            runtime_profile_digest=document_digest(runtime_profile),
            provider_mode=(
                preflight_result.provider_mode if preflight_result is not None else None
            ),
            model_mode=(preflight_result.model_mode if preflight_result is not None else None),
            preflight_result_digest=runtime_profile.preflight_result_digest,
            provider_policy_digest=(
                preflight_result.provider_policy_digest if preflight_result is not None else None
            ),
            live_provider_configuration_digest=(
                preflight_result.live_provider_configuration_digest
                if preflight_result is not None
                else None
            ),
            predecessor_activation_digest=(
                preflight_result.predecessor_activation_digest
                if preflight_result is not None
                else None
            ),
            predecessor_deployment_id=(
                preflight_result.predecessor_deployment_id if preflight_result is not None else None
            ),
            authenticated_gcloud_account=authenticated_gcloud_account,
            approved_at=approved_at,
        )
    except ValueError as error:
        raise OperatorRecordError("deployment intent is invalid") from error


class OperatorRecordStore:
    """Create and load immutable transaction directories under one private root."""

    def __init__(self, root: Path = DEFAULT_OPERATOR_RECORDS_ROOT) -> None:
        """Select one absolute ignored record root without creating it."""

        if not root.is_absolute():
            raise OperatorRecordError("operator-record root must be absolute")
        self.root = root

    def deployment_directory(self, intent: DeploymentIntent) -> Path:
        """Return the canonical environment/kind/ID directory for one intent."""

        return (
            self.root / intent.target_environment / intent.qualification_kind / intent.deployment_id
        )

    def preflight_record_path(
        self,
        result: DeploymentProfilePreflightResult,
    ) -> Path:
        """Return the canonical append-only history path for one validated Stage 1 result.

        The embedded aware timestamp and source revision derive the run identifier. This method
        performs no filesystem access or mutation and never treats a mutable pointer or file
        modification time as ordering authority.
        """

        timestamp = result.resolved_at.astimezone(UTC).strftime("%Y%m%dT%H%M%S%fZ")
        record_id = f"{timestamp}-{result.application_source_revision[:12]}"
        return (
            self.root
            / "staging"
            / "preflight"
            / result.qualification_kind
            / record_id
            / PREFLIGHT_RESULT_RELATIVE_PATH
        )

    def latest_preflight_result(
        self,
        qualification_kind: QualificationKind,
        *,
        diagnostics: OperatorDiagnostics | None = None,
    ) -> PreflightResultSelection:
        """Load the newest canonical durable preflight result for one qualification kind.

        Every discovered append-only record is required to be an owner-private regular file whose
        closed content agrees with its deterministic path and requested qualification kind. The
        newest result is selected by its embedded aware ``resolved_at`` value, never filesystem
        modification time. A missing set, malformed or misplaced record, or tied newest timestamp
        is an expected ``OperatorRecordError``. Unexpected filesystem/parser failures are recorded
        once when diagnostics are supplied. No file, provider, environment, or cloud state is
        changed.
        """

        from finance_assistant_infrastructure.deployment_profile import (
            DeploymentProfilePreflightResult,
        )

        qualification_root = self.root / "staging" / "preflight" / qualification_kind
        try:
            if not qualification_root.exists():
                raise OperatorRecordError(
                    "no approved preflight result exists for the requested qualification kind"
                )
            history_directories = (
                self.root,
                self.root / "staging",
                self.root / "staging" / "preflight",
                qualification_root,
            )
            for directory in history_directories:
                if (
                    directory.is_symlink()
                    or not directory.is_dir()
                    or directory.stat().st_mode & 0o077
                ):
                    raise OperatorRecordError("preflight result root is not owner-private")
            paths = sorted(
                qualification_root.glob(f"*/{PREFLIGHT_RESULT_RELATIVE_PATH.as_posix()}")
            )
            if not paths:
                raise OperatorRecordError(
                    "no approved preflight result exists for the requested qualification kind"
                )
            selections: list[PreflightResultSelection] = []
            for path in paths:
                for directory in (path.parent.parent, path.parent):
                    if (
                        directory.is_symlink()
                        or not directory.is_dir()
                        or directory.stat().st_mode & 0o077
                    ):
                        raise OperatorRecordError("preflight result path is not owner-private")
                result = _read_model(
                    path,
                    DeploymentProfilePreflightResult,
                    "preflight result",
                )
                if result.qualification_kind != qualification_kind:
                    raise OperatorRecordError(
                        "preflight result disagrees with its qualification namespace"
                    )
                if path != self.preflight_record_path(result):
                    raise OperatorRecordError("preflight result disagrees with its canonical path")
                selections.append(
                    PreflightResultSelection(
                        path=path,
                        result=result,
                        digest=document_digest(result),
                    )
                )
            newest_at = max(selection.result.resolved_at for selection in selections)
            newest = [
                selection for selection in selections if selection.result.resolved_at == newest_at
            ]
            if len(newest) != 1:
                raise OperatorRecordError("newest preflight result is ambiguous")
            return newest[0]
        except OperatorRecordError:
            raise
        except OSError as error:
            raise OperatorRecordError("preflight result history could not be inspected") from error
        except Exception as error:
            if diagnostics is None:
                raise
            raise diagnostics.unexpected("select-preflight-result", error) from error

    def latest_attachment_revision(
        self, target_environment: Literal["staging"] = "staging"
    ) -> int | None:
        """Return the highest valid local intent revision across qualification kinds."""

        environment_root = self.root / target_environment
        if not environment_root.exists():
            return None
        revisions: list[int] = []
        for path in sorted(environment_root.glob(f"*/**/{INTENT_RELATIVE_PATH.as_posix()}")):
            intent = _read_model(path, DeploymentIntent, "deployment intent")
            if intent.target_environment != target_environment:
                raise OperatorRecordError("operator-record path disagrees with deployment intent")
            expected = self.deployment_directory(intent) / INTENT_RELATIVE_PATH
            if path != expected:
                raise OperatorRecordError("operator-record path disagrees with deployment intent")
            revisions.append(intent.attachment_revision)
        if len(revisions) != len(set(revisions)):
            raise OperatorRecordError("operator records contain duplicate attachment revisions")
        return max(revisions, default=None)

    def has_candidate_transaction(self, target_environment: Literal["staging"] = "staging") -> bool:
        """Return whether a real Candidate intent exists independently of dirty tests."""

        candidate_root = self.root / target_environment / "candidate"
        if not candidate_root.exists():
            return False
        for path in sorted(candidate_root.glob(f"*/{INTENT_RELATIVE_PATH.as_posix()}")):
            intent = _read_model(path, DeploymentIntent, "deployment intent")
            if (
                intent.target_environment != target_environment
                or intent.qualification_kind != "candidate"
            ):
                raise OperatorRecordError("Candidate operator-record path is invalid")
            if path != self.deployment_directory(intent) / INTENT_RELATIVE_PATH:
                raise OperatorRecordError("operator-record path disagrees with deployment intent")
            return True
        return False

    def write_intent(
        self,
        intent: DeploymentIntent,
        runtime_profile: RuntimeProfile,
        preflight_result: DeploymentProfilePreflightResult | None = None,
    ) -> Path:
        """Atomically create one private immutable transaction directory.

        A preflight-bound intent requires the exact validated Stage 1 model and stores a canonical
        copy under ``inputs/``. Legacy credential-free records without a preflight digest remain
        writable for deterministic compatibility tests and readable historical transactions. The
        operation creates only the new owner-private transaction and never modifies its selected
        durable preflight-history source.
        """

        if document_digest(runtime_profile) != intent.runtime_profile_digest:
            raise OperatorRecordError("runtime profile digest does not match deployment intent")
        if (preflight_result is None) != (intent.preflight_result_digest is None):
            raise OperatorRecordError("deployment transaction preflight binding is incomplete")
        if preflight_result is not None:
            bindings = {
                "intent digest": (
                    document_digest(preflight_result) == intent.preflight_result_digest
                ),
                "runtime digest": (
                    document_digest(preflight_result) == runtime_profile.preflight_result_digest
                ),
                "qualification kind": (
                    preflight_result.qualification_kind == intent.qualification_kind
                ),
                "source revision": (
                    preflight_result.application_source_revision
                    == intent.application_source_revision
                ),
                "source snapshot": (
                    preflight_result.source_snapshot_digest == intent.source_snapshot_digest
                ),
                "project ID": preflight_result.project_id == intent.project_id,
                "project number": preflight_result.project_number == intent.project_number,
                "provider mode": preflight_result.provider_mode == intent.provider_mode,
                "model mode": preflight_result.model_mode == intent.model_mode,
            }
            failures = sorted(name for name, valid in bindings.items() if not valid)
            if failures:
                raise OperatorRecordError(
                    "deployment transaction preflight disagrees: " + ", ".join(failures)
                )
        destination = self.deployment_directory(intent)
        if destination.exists():
            raise OperatorRecordError("deployment transaction already exists")
        _ensure_private_directory(self.root)
        _ensure_private_directory(self.root / intent.target_environment)
        _ensure_private_directory(destination.parent)
        temporary = Path(
            tempfile.mkdtemp(prefix=f".{intent.deployment_id}.", dir=destination.parent)
        )
        try:
            _write_private_json(temporary / INTENT_RELATIVE_PATH, intent.model_dump(mode="json"))
            _write_private_json(
                temporary / RUNTIME_PROFILE_RELATIVE_PATH,
                runtime_profile.model_dump(mode="json"),
            )
            if preflight_result is not None:
                _write_private_json(
                    temporary / PREFLIGHT_INPUT_RELATIVE_PATH,
                    preflight_result.model_dump(mode="json"),
                )
            for relative in (
                Path("inputs"),
                Path("terraform/bootstrap"),
                Path("terraform/delivery"),
                Path("terraform/foundation"),
                Path("terraform/attachments"),
                Path("knowledge"),
                Path("migration"),
                Path("attachments"),
                Path("handoff"),
                Path("qualification"),
            ):
                (temporary / relative).mkdir(mode=0o700, parents=True, exist_ok=True)
            os.replace(temporary, destination)
        except OperatorRecordError:
            shutil.rmtree(temporary, ignore_errors=True)
            raise
        except OSError as error:
            shutil.rmtree(temporary, ignore_errors=True)
            raise OperatorRecordError("deployment transaction could not be created") from error
        except Exception:
            shutil.rmtree(temporary, ignore_errors=True)
            raise
        return destination

    def load_intent(self, deployment_directory: Path) -> DeploymentIntent:
        """Load an intent only when its directory path is canonical for its content."""

        directory = self._require_directory(deployment_directory)
        intent = _read_model(
            directory / INTENT_RELATIVE_PATH, DeploymentIntent, "deployment intent"
        )
        if directory != self.deployment_directory(intent):
            raise OperatorRecordError("operator-record path disagrees with deployment intent")
        return intent

    def load_runtime_profile(self, deployment_directory: Path) -> RuntimeProfile:
        """Load and digest-check the runtime profile bound by the intent."""

        directory = self._require_directory(deployment_directory)
        intent = self.load_intent(directory)
        profile = _read_model(
            directory / RUNTIME_PROFILE_RELATIVE_PATH,
            RuntimeProfile,
            "runtime profile",
        )
        if document_digest(profile) != intent.runtime_profile_digest:
            raise OperatorRecordError("runtime profile digest does not match deployment intent")
        if (
            profile.qualification_kind != intent.qualification_kind
            or profile.deployment_stage != intent.deployment_stage
        ):
            raise OperatorRecordError("runtime profile disagrees with deployment intent")
        return profile

    def load_preflight_result(
        self,
        deployment_directory: Path,
    ) -> DeploymentProfilePreflightResult:
        """Load and cross-check the exact Stage 1 result bound into one new transaction.

        Historical credential-free transactions without this M12-W5 binding are refused by this
        accessor but remain loadable through their intent and runtime-profile accessors. The method
        reads only the canonical owner-private transaction input and performs no mutation or
        provider access.
        """

        from finance_assistant_infrastructure.deployment_profile import (
            DeploymentProfilePreflightResult,
        )

        directory = self._require_directory(deployment_directory)
        intent = self.load_intent(directory)
        profile = self.load_runtime_profile(directory)
        if intent.preflight_result_digest is None or profile.preflight_result_digest is None:
            raise OperatorRecordError("deployment transaction has no bound preflight result")
        result = _read_model(
            directory / PREFLIGHT_INPUT_RELATIVE_PATH,
            DeploymentProfilePreflightResult,
            "deployment preflight input",
        )
        bindings = {
            "intent digest": document_digest(result) == intent.preflight_result_digest,
            "runtime digest": document_digest(result) == profile.preflight_result_digest,
            "qualification kind": result.qualification_kind == intent.qualification_kind,
            "source revision": (
                result.application_source_revision == intent.application_source_revision
            ),
            "source snapshot": result.source_snapshot_digest == intent.source_snapshot_digest,
            "project ID": result.project_id == intent.project_id,
            "project number": result.project_number == intent.project_number,
            "provider mode": (
                result.provider_mode == intent.provider_mode == profile.provider_mode
            ),
            "model mode": result.model_mode == intent.model_mode == profile.model_mode,
        }
        failures = sorted(name for name, valid in bindings.items() if not valid)
        if failures:
            raise OperatorRecordError(
                "deployment preflight input disagrees: " + ", ".join(failures)
            )
        return result

    def find_deployment(self, deployment_id: str) -> Path:
        """Resolve one exact transaction ID without a mutable latest/current pointer."""

        if re.fullmatch(r"[0-9]{8}T[0-9]{6}Z-[0-9a-f]{12}-r[1-9][0-9]*", deployment_id) is None:
            raise OperatorRecordError("deployment ID is invalid")
        matches = sorted((self.root / "staging").glob(f"*/{deployment_id}"))
        if len(matches) != 1:
            raise OperatorRecordError("exactly one deployment transaction is required")
        return self._require_directory(matches[0])

    def write_validated_plan(
        self,
        deployment_directory: Path,
        record: ValidatedTerraformPlanRecord,
    ) -> Path:
        """Append a plan record only when it matches the exact private Terraform assets."""

        directory = self._require_directory(deployment_directory)
        intent = self.load_intent(directory)
        plan_root = directory / "terraform" / record.plan_kind
        saved_plan = plan_root / "plan.tfplan"
        rendered_plan = plan_root / "plan.json"
        bindings = {
            "deployment": record.deployment_id == intent.deployment_id,
            "intent digest": record.intent_digest == document_digest(intent),
            "saved plan digest": record.saved_plan_digest
            == file_digest(saved_plan, "saved Terraform plan"),
            "rendered plan digest": record.rendered_plan_digest
            == file_digest(rendered_plan, "rendered Terraform plan"),
        }
        failures = sorted(name for name, valid in bindings.items() if not valid)
        if failures:
            raise OperatorRecordError(f"validated plan record disagrees: {', '.join(failures)}")
        path = directory / "records" / f"{record.plan_kind}-validated-plan.v1.json"
        _write_private_json(path, record.model_dump(mode="json"))
        return path

    def write_bootstrap_backend_selection(
        self,
        deployment_directory: Path,
        selection: TerraformBootstrapBackendSelection,
    ) -> Path:
        """Append the exact bootstrap backend choice for one deployment transaction."""

        directory = self._require_directory(deployment_directory)
        intent = self.load_intent(directory)
        expected_bucket = f"{intent.project_id}-aifa-tf-staging"
        bindings = {
            "deployment": selection.deployment_id == intent.deployment_id,
            "project": selection.project_id == intent.project_id,
            "project number": selection.project_number == intent.project_number,
            "state bucket": selection.state_bucket == expected_bucket,
        }
        failures = sorted(name for name, valid in bindings.items() if not valid)
        if failures:
            raise OperatorRecordError(
                f"bootstrap backend selection disagrees: {', '.join(failures)}"
            )
        path = directory / BOOTSTRAP_BACKEND_SELECTION_RELATIVE_PATH
        _write_private_json(path, selection.model_dump(mode="json"))
        return path

    def load_bootstrap_backend_selection(
        self,
        deployment_directory: Path,
    ) -> TerraformBootstrapBackendSelection:
        """Load and revalidate one transaction-bound bootstrap backend choice."""

        directory = self._require_directory(deployment_directory)
        selection = _read_model(
            directory / BOOTSTRAP_BACKEND_SELECTION_RELATIVE_PATH,
            TerraformBootstrapBackendSelection,
            "bootstrap backend selection",
        )
        intent = self.load_intent(directory)
        expected_bucket = f"{intent.project_id}-aifa-tf-staging"
        if (
            selection.deployment_id != intent.deployment_id
            or selection.project_id != intent.project_id
            or selection.project_number != intent.project_number
            or selection.state_bucket != expected_bucket
        ):
            raise OperatorRecordError("bootstrap backend selection disagrees with intent")
        return selection

    def write_bootstrap_local_apply_checkpoint(
        self,
        deployment_directory: Path,
        checkpoint: TerraformBootstrapLocalApplyCheckpoint,
    ) -> Path:
        """Append a resumable checkpoint after exact local bootstrap apply succeeds."""

        directory = self._require_directory(deployment_directory)
        intent = self.load_intent(directory)
        selection = self.load_bootstrap_backend_selection(directory)
        plan = _read_model(
            directory / "records/bootstrap-validated-plan.v1.json",
            ValidatedTerraformPlanRecord,
            "validated bootstrap plan record",
        )
        state_path = directory / "terraform/bootstrap/terraform.tfstate"
        bindings = {
            "deployment": checkpoint.deployment_id == intent.deployment_id,
            "backend mode": selection.backend_mode == "local_create",
            "saved plan": checkpoint.saved_plan_digest == plan.saved_plan_digest,
            "local state": checkpoint.local_state_digest
            == file_digest(state_path, "bootstrap local Terraform state"),
        }
        failures = sorted(name for name, valid in bindings.items() if not valid)
        if failures:
            raise OperatorRecordError(
                f"bootstrap local apply checkpoint disagrees: {', '.join(failures)}"
            )
        path = directory / BOOTSTRAP_LOCAL_APPLY_CHECKPOINT_RELATIVE_PATH
        _write_private_json(path, checkpoint.model_dump(mode="json"))
        return path

    def load_bootstrap_local_apply_checkpoint(
        self,
        deployment_directory: Path,
    ) -> TerraformBootstrapLocalApplyCheckpoint:
        """Load and bind a local-apply checkpoint to its exact plan and state file."""

        directory = self._require_directory(deployment_directory)
        checkpoint = _read_model(
            directory / BOOTSTRAP_LOCAL_APPLY_CHECKPOINT_RELATIVE_PATH,
            TerraformBootstrapLocalApplyCheckpoint,
            "bootstrap local apply checkpoint",
        )
        intent = self.load_intent(directory)
        plan = _read_model(
            directory / "records/bootstrap-validated-plan.v1.json",
            ValidatedTerraformPlanRecord,
            "validated bootstrap plan record",
        )
        state_path = directory / "terraform/bootstrap/terraform.tfstate"
        if (
            checkpoint.deployment_id != intent.deployment_id
            or checkpoint.saved_plan_digest != plan.saved_plan_digest
            or checkpoint.local_state_digest
            != file_digest(state_path, "bootstrap local Terraform state")
        ):
            raise OperatorRecordError("bootstrap local apply checkpoint disagrees")
        return checkpoint

    def write_image_publication(
        self,
        deployment_directory: Path,
        record: ImagePublicationRecord,
    ) -> Path:
        """Append one exact source-bound digest-preserving Finance image publication."""

        directory = self._require_directory(deployment_directory)
        intent = self.load_intent(directory)
        bindings = {
            "deployment": record.deployment_id == intent.deployment_id,
            "source revision": record.application_source_revision
            == intent.application_source_revision,
            "project": record.project_id == intent.project_id,
        }
        failures = sorted(name for name, valid in bindings.items() if not valid)
        if failures:
            raise OperatorRecordError(f"image publication disagrees: {', '.join(failures)}")
        path = directory / IMAGE_PUBLICATION_RELATIVE_PATH
        _write_private_json(path, record.model_dump(mode="json"))
        return path

    def load_image_publication(
        self,
        deployment_directory: Path,
    ) -> ImagePublicationRecord:
        """Load one immutable publication only when it remains bound to its exact intent."""

        directory = self._require_directory(deployment_directory)
        intent = self.load_intent(directory)
        record = _read_model(
            directory / IMAGE_PUBLICATION_RELATIVE_PATH,
            ImagePublicationRecord,
            "image publication",
        )
        bindings = {
            "deployment": record.deployment_id == intent.deployment_id,
            "source revision": record.application_source_revision
            == intent.application_source_revision,
            "project": record.project_id == intent.project_id,
        }
        failures = sorted(name for name, valid in bindings.items() if not valid)
        if failures:
            raise OperatorRecordError(f"image publication disagrees: {', '.join(failures)}")
        return record

    def load_platform_integration(
        self,
        deployment_directory: Path,
    ) -> PlatformIntegrationRecord:
        """Load the application-validated Platform bundle binding for one transaction."""

        directory = self._require_directory(deployment_directory)
        intent = self.load_intent(directory)
        record = _read_model(
            directory / "records/platform-integration.v1.json",
            PlatformIntegrationRecord,
            "platform integration",
        )
        if (
            record.deployment_id != intent.deployment_id
            or record.project_id != intent.project_id
            or record.project_number != intent.project_number
            or record.integration_bundle_file_digest
            != file_digest(directory / PLATFORM_BUNDLE_RELATIVE_PATH, "Platform Integration Bundle")
        ):
            raise OperatorRecordError("platform integration disagrees with transaction")
        return record

    def write_image_retention_preview(
        self, deployment_directory: Path, attempt_id: str, report: Mapping[str, Any]
    ) -> Path:
        """Append an owner-private preview without modifying publication or qualification records.

        The caller supplies a bounded, already-normalized report for the exact deployment and
        a fresh opaque attempt ID. The store checks both bindings and creates a mode-0600 file
        only once. It does not read cloud state or persist an approval for removal.
        """

        directory = self._require_directory(deployment_directory)
        intent = self.load_intent(directory)
        records = directory / "records"
        if (
            re.fullmatch(r"[0-9a-f]{32}", attempt_id) is None
            or report.get("deployment_id") != intent.deployment_id
            or records.is_symlink()
        ):
            raise OperatorRecordError("image retention preview disagrees with transaction")
        path = records / f"image-retention-preview.{attempt_id}.v1.json"
        _write_private_json(path, report)
        return path

    def write_image_cleanup_result(
        self, deployment_directory: Path, attempt_id: str, result: Mapping[str, Any]
    ) -> Path:
        """Append a private cleanup result while preserving the transaction's other evidence."""

        directory = self._require_directory(deployment_directory)
        intent = self.load_intent(directory)
        records = directory / "records"
        if (
            re.fullmatch(r"[0-9a-f]{32}", attempt_id) is None
            or result.get("deployment_id") != intent.deployment_id
            or records.is_symlink()
        ):
            raise OperatorRecordError("image cleanup result disagrees with transaction")
        path = records / f"image-retention-cleanup.{attempt_id}.v1.json"
        _write_private_json(path, result)
        return path

    def _qualification_bindings(
        self,
        directory: Path,
        record: CandidateQualificationResult | ReleaseQualificationResult,
        *,
        qualification_kind: Literal["candidate", "release"],
    ) -> dict[str, bool]:
        """Return every local immutable binding required by one qualification result.

        Both profile families bind the same source, images, Platform integration, handoff,
        attachment, knowledge, migration, and cleanup records. Candidate results preserve
        historical credential-free compatibility; Release results require the complete live
        capability and accepted Platform source. Every new persisted result binds the
        transaction's own Application Activation Record. This method reads only local immutable
        records and performs no provider or Platform operation.
        """

        intent = self.load_intent(directory)
        profile = self.load_runtime_profile(directory)
        images = self.load_image_publication(directory)
        integration = self.load_platform_integration(directory)
        bindings = {
            "qualification kind": (
                intent.qualification_kind == record.qualification_kind == qualification_kind
            ),
            "deployment": record.deployment_id == intent.deployment_id,
            "source revision": record.application_source_revision
            == intent.application_source_revision,
            "attachment revision": record.attachment_revision == intent.attachment_revision,
            "project": record.project_id == intent.project_id,
            "project number": record.project_number == intent.project_number,
            "platform source": record.platform_source_revision
            == integration.platform_source_revision,
            "integration bundle": record.integration_bundle_digest
            == integration.integration_bundle_digest,
            "intent": record.intent_digest == document_digest(intent),
            "runtime profile": record.runtime_profile_digest == document_digest(profile),
            "provider mode": record.provider_mode == profile.provider_mode,
            "model mode": record.model_mode == profile.model_mode,
            "image publication": record.image_publication_digest == document_digest(images),
            "backend image": record.backend_image == images.backend_image,
            "frontend image": record.frontend_image == images.frontend_image,
            "handoff request": record.handoff_request_digest
            == document_digest(
                read_private_json(
                    directory / "handoff/application-handoff-request.v1.json",
                    "Finance application handoff request",
                )
            ),
            "attachment readback": record.attachment_readback_digest
            == file_digest(
                directory / ATTACHMENT_READBACK_RELATIVE_PATH,
                "Finance attachment readback",
            ),
            "knowledge evidence": record.knowledge_release_evidence_digest
            == file_digest(
                directory / KNOWLEDGE_EVIDENCE_RELATIVE_PATH,
                "Finance knowledge-release evidence",
            ),
            "migration readback": record.migration_readback_digest
            == file_digest(
                directory / MIGRATION_READBACK_RELATIVE_PATH,
                "Finance migration readback",
            ),
            "database privilege result": record.database_privilege_result_digest
            == file_digest(
                directory / DATABASE_PRIVILEGE_RESULT_RELATIVE_PATH,
                "Finance database privilege result",
            ),
        }
        if record.application_activation_digest is not None:
            from finance_assistant_infrastructure.deployment_profile import (
                ApplicationActivationRecord,
            )

            activation = ApplicationActivationRecord.model_validate(
                read_private_json(
                    directory / "records/application-activation.v1.json",
                    "Application Activation Record",
                )
            )
            bindings["application activation"] = (
                record.application_activation_digest == document_digest(activation)
            )
            bindings.update(
                {
                    "activation deployment": activation.deployment_id == intent.deployment_id,
                    "activation source": (
                        activation.application_source_revision == intent.application_source_revision
                    ),
                    "activation qualification kind": (
                        activation.qualification_kind == qualification_kind
                    ),
                    "activation project": activation.project_id == intent.project_id,
                    "activation project number": (
                        activation.project_number == intent.project_number
                    ),
                    "activation provider mode": (activation.provider_mode == profile.provider_mode),
                    "activation model mode": activation.model_mode == profile.model_mode,
                    "activation intent": activation.intent_digest == document_digest(intent),
                    "activation runtime profile": (
                        activation.runtime_profile_digest == document_digest(profile)
                    ),
                    "activation attachment readback": (
                        activation.attachment_readback_digest == record.attachment_readback_digest
                    ),
                    "activation handoff": activation.handoff_digest == record.handoff_digest,
                    "activation generation": (
                        activation.registration_generation == record.registration_generation
                    ),
                    "activation generation digest": (
                        activation.registration_generation_digest
                        == record.registration_generation_digest
                    ),
                }
            )
        if qualification_kind == "release":
            bindings.update(
                {
                    "accepted Platform source": (
                        integration.platform_source_authority == "accepted"
                    ),
                    "qualified Platform source": integration.qualification_status == "qualified",
                }
            )
        if record.provider_mode == "live":
            capability = self.load_live_provider_capability_activation(directory)
            preflight = self.load_preflight_result(directory)
            bindings.update(
                {
                    "live-provider capability activation": (
                        record.live_provider_capability_activation_digest
                        == document_digest(capability)
                    ),
                    "provider policy": (
                        record.provider_policy_digest
                        == capability.provider_policy_digest
                        == preflight.provider_policy_digest
                    ),
                    "live-provider configuration": (
                        record.live_provider_configuration_digest
                        == capability.live_provider_configuration_digest
                        == preflight.live_provider_configuration_digest
                    ),
                }
            )
        return bindings

    def _candidate_qualification_bindings(
        self,
        directory: Path,
        record: CandidateQualificationResult,
    ) -> dict[str, bool]:
        """Return local bindings for one historical or current Candidate result."""

        return self._qualification_bindings(
            directory,
            record,
            qualification_kind="candidate",
        )

    def write_candidate_qualification(
        self,
        deployment_directory: Path,
        record: CandidateQualificationResult,
    ) -> Path:
        """Append one complete, owner-private Candidate qualification result.

        The result is accepted only when every local digest remains bound to the exact Candidate
        transaction. Platform registration facts and live outcomes are produced by the dedicated
        qualification flow; this persistence seam never reads or mutates external state.
        """

        directory = self._require_directory(deployment_directory)
        bindings = self._candidate_qualification_bindings(directory, record)
        failures = sorted(name for name, valid in bindings.items() if not valid)
        if failures:
            raise OperatorRecordError(
                f"Candidate qualification result disagrees: {', '.join(failures)}"
            )
        path = directory / QUALIFICATION_RESULT_RELATIVE_PATH
        _write_private_json(path, record.model_dump(mode="json"))
        return path

    def load_candidate_qualification(
        self,
        deployment_directory: Path,
    ) -> CandidateQualificationResult:
        """Load and rebind one immutable Candidate qualification result."""

        directory = self._require_directory(deployment_directory)
        record = _read_model(
            directory / QUALIFICATION_RESULT_RELATIVE_PATH,
            CandidateQualificationResult,
            "Candidate qualification result",
        )
        bindings = self._candidate_qualification_bindings(directory, record)
        failures = sorted(name for name, valid in bindings.items() if not valid)
        if failures:
            raise OperatorRecordError(
                f"Candidate qualification result disagrees: {', '.join(failures)}"
            )
        return record

    def write_release_qualification(
        self,
        deployment_directory: Path,
        record: ReleaseQualificationResult,
    ) -> Path:
        """Append one complete owner-private staging Release qualification result.

        The persistence seam rebinds every local transaction digest, the Release's own activation,
        complete live-provider evidence, and accepted qualified Platform source. It performs no
        external read, App Platform mutation, provider call, rollback, or restoration.
        """

        directory = self._require_directory(deployment_directory)
        bindings = self._qualification_bindings(
            directory,
            record,
            qualification_kind="release",
        )
        failures = sorted(name for name, valid in bindings.items() if not valid)
        if failures:
            raise OperatorRecordError(
                f"Release qualification result disagrees: {', '.join(failures)}"
            )
        path = directory / RELEASE_QUALIFICATION_RESULT_RELATIVE_PATH
        _write_private_json(path, record.model_dump(mode="json"))
        return path

    def load_release_qualification(
        self,
        deployment_directory: Path,
    ) -> ReleaseQualificationResult:
        """Load and rebind one immutable staging Release qualification result."""

        directory = self._require_directory(deployment_directory)
        record = _read_model(
            directory / RELEASE_QUALIFICATION_RESULT_RELATIVE_PATH,
            ReleaseQualificationResult,
            "Release qualification result",
        )
        bindings = self._qualification_bindings(
            directory,
            record,
            qualification_kind="release",
        )
        failures = sorted(name for name, valid in bindings.items() if not valid)
        if failures:
            raise OperatorRecordError(
                f"Release qualification result disagrees: {', '.join(failures)}"
            )
        return record

    def create_owner_bootstrap_directory(self, operation_id: str) -> Path:
        """Create one owner-private standalone bootstrap attempt directory."""

        if re.fullmatch(r"[0-9]{8}T[0-9]{6}Z-[0-9a-f]{12}", operation_id) is None:
            raise OperatorRecordError("owner-bootstrap operation ID is invalid")
        root = self.root / OWNER_BOOTSTRAP_ROOT_RELATIVE_PATH
        try:
            root.mkdir(mode=0o700, parents=True, exist_ok=True)
            directory = root / operation_id
            directory.mkdir(mode=0o700, exist_ok=False)
        except FileExistsError as error:
            raise OperatorRecordError("owner-bootstrap operation already exists") from error
        except OSError as error:
            raise OperatorRecordError(
                "owner-bootstrap operation directory could not be created"
            ) from error
        return directory

    def write_owner_bootstrap_operation(
        self,
        operation_directory: Path,
        record: OwnerBootstrapOperationRecord,
    ) -> Path:
        """Write one immutable standalone owner-bootstrap approval."""

        directory = self._require_owner_bootstrap_directory(operation_directory)
        if directory.name != record.operation_id:
            raise OperatorRecordError("owner-bootstrap operation directory disagrees")
        path = directory / OWNER_BOOTSTRAP_OPERATION_RELATIVE_PATH
        _write_private_json(path, record.model_dump(mode="json"))
        return path

    def load_owner_bootstrap_operation(
        self,
        operation_directory: Path,
    ) -> OwnerBootstrapOperationRecord:
        """Load one immutable standalone owner-bootstrap approval."""

        directory = self._require_owner_bootstrap_directory(operation_directory)
        record = _read_model(
            directory / OWNER_BOOTSTRAP_OPERATION_RELATIVE_PATH,
            OwnerBootstrapOperationRecord,
            "owner-bootstrap operation",
        )
        if directory.name != record.operation_id:
            raise OperatorRecordError("owner-bootstrap operation directory disagrees")
        return record

    def find_latest_incomplete_owner_bootstrap_operation(
        self,
        *,
        project_id: str,
        project_number: str,
        operator_account: str,
    ) -> tuple[Path, OwnerBootstrapOperationRecord] | None:
        """Find the newest matching attempt with neither result nor verified cleanup."""

        root = self.root / OWNER_BOOTSTRAP_ROOT_RELATIVE_PATH
        try:
            entries = sorted(root.iterdir(), key=lambda path: path.name, reverse=True)
        except FileNotFoundError:
            return None
        except OSError as error:
            raise OperatorRecordError("owner-bootstrap record root could not be read") from error
        for directory in entries:
            if re.fullmatch(r"[0-9]{8}T[0-9]{6}Z-[0-9a-f]{12}", directory.name) is None:
                continue
            if directory.is_symlink() or not directory.is_dir():
                raise OperatorRecordError("owner-bootstrap operation directory is invalid")
            if (directory / OWNER_BOOTSTRAP_RESULT_RELATIVE_PATH).exists():
                continue
            if (directory / OWNER_BOOTSTRAP_CLEANUP_RECOVERY_RELATIVE_PATH).exists():
                continue
            operation = self.load_owner_bootstrap_operation(directory)
            if (
                operation.project_id == project_id
                and operation.project_number == project_number
                and operation.operator_account == operator_account
            ):
                return directory, operation
        return None

    def write_owner_bootstrap_cleanup_recovery(
        self,
        operation_directory: Path,
        record: OwnerBootstrapCleanupRecoveryRecord,
    ) -> Path:
        """Append verified cleanup evidence to one matching bootstrap attempt."""

        directory = self._require_owner_bootstrap_directory(operation_directory)
        operation = self.load_owner_bootstrap_operation(directory)
        if (
            record.operation_id != operation.operation_id
            or record.operation_digest != document_digest(operation)
            or record.project_id != operation.project_id
            or record.project_number != operation.project_number
        ):
            raise OperatorRecordError("owner-bootstrap cleanup recovery disagrees with operation")
        path = directory / OWNER_BOOTSTRAP_CLEANUP_RECOVERY_RELATIVE_PATH
        _write_private_json(path, record.model_dump(mode="json"))
        return path

    def write_owner_bootstrap(
        self,
        operation_directory: Path,
        record: OwnerBootstrapRecord,
    ) -> Path:
        """Append one bounded standalone owner-bootstrap result."""

        directory = self._require_owner_bootstrap_directory(operation_directory)
        operation = self.load_owner_bootstrap_operation(directory)
        if (
            record.operation_id != operation.operation_id
            or record.operation_digest != document_digest(operation)
            or record.project_id != operation.project_id
            or record.project_number != operation.project_number
            or record.region != operation.region
        ):
            raise OperatorRecordError("owner-bootstrap result disagrees with operation")
        path = directory / OWNER_BOOTSTRAP_RESULT_RELATIVE_PATH
        _write_private_json(path, record.model_dump(mode="json"))
        return path

    def load_owner_bootstrap(
        self,
        operation_directory: Path,
    ) -> OwnerBootstrapRecord:
        """Load and rebind one standalone owner-bootstrap result."""

        directory = self._require_owner_bootstrap_directory(operation_directory)
        record = _read_model(
            directory / OWNER_BOOTSTRAP_RESULT_RELATIVE_PATH,
            OwnerBootstrapRecord,
            "owner bootstrap",
        )
        operation = self.load_owner_bootstrap_operation(directory)
        if (
            record.operation_id != operation.operation_id
            or record.operation_digest != document_digest(operation)
            or record.project_id != operation.project_id
            or record.project_number != operation.project_number
            or record.region != operation.region
        ):
            raise OperatorRecordError("owner-bootstrap result disagrees with operation")
        return record

    def write_database_privilege_operation(
        self,
        deployment_directory: Path,
        record: DatabasePrivilegeOperationRecord,
    ) -> Path:
        """Append the approved role-policy binding before any temporary provider mutation."""

        directory = self._require_directory(deployment_directory)
        intent = self.load_intent(directory)
        bindings = {
            "deployment": record.deployment_id == intent.deployment_id,
            "intent": record.intent_digest == document_digest(intent),
            "source revision": record.application_source_revision
            == intent.application_source_revision,
            "project": record.project_id == intent.project_id,
            "project number": record.project_number == intent.project_number,
            "operator": record.operator_account == intent.authenticated_gcloud_account,
            "policy": record.policy_digest
            == file_digest(
                directory / DATABASE_PRIVILEGE_POLICY_RELATIVE_PATH,
                "database privilege policy",
            ),
            "verification": record.verification_digest
            == file_digest(
                directory / DATABASE_PRIVILEGE_VERIFICATION_RELATIVE_PATH,
                "database privilege verification",
            ),
        }
        failures = sorted(name for name, valid in bindings.items() if not valid)
        if failures:
            raise OperatorRecordError(
                f"database privilege operation disagrees: {', '.join(failures)}"
            )
        path = directory / DATABASE_PRIVILEGE_OPERATION_RELATIVE_PATH
        _write_private_json(path, record.model_dump(mode="json"))
        return path

    def load_database_privilege_operation(
        self,
        deployment_directory: Path,
    ) -> DatabasePrivilegeOperationRecord:
        """Load and rebind the approved database role-policy operation."""

        directory = self._require_directory(deployment_directory)
        record = _read_model(
            directory / DATABASE_PRIVILEGE_OPERATION_RELATIVE_PATH,
            DatabasePrivilegeOperationRecord,
            "database privilege operation",
        )
        intent = self.load_intent(directory)
        if (
            record.deployment_id != intent.deployment_id
            or record.intent_digest != document_digest(intent)
            or record.application_source_revision != intent.application_source_revision
            or record.project_id != intent.project_id
            or record.project_number != intent.project_number
            or record.operator_account != intent.authenticated_gcloud_account
            or record.policy_digest
            != file_digest(
                directory / DATABASE_PRIVILEGE_POLICY_RELATIVE_PATH,
                "database privilege policy",
            )
            or record.verification_digest
            != file_digest(
                directory / DATABASE_PRIVILEGE_VERIFICATION_RELATIVE_PATH,
                "database privilege verification",
            )
        ):
            raise OperatorRecordError("database privilege operation disagrees")
        return record

    def write_database_privilege_result(
        self,
        deployment_directory: Path,
        record: DatabasePrivilegeResultRecord,
    ) -> Path:
        """Append success only after grants and provider cleanup are both verified."""

        directory = self._require_directory(deployment_directory)
        intent = self.load_intent(directory)
        operation = self.load_database_privilege_operation(directory)
        bindings = {
            "deployment": record.deployment_id == intent.deployment_id,
            "operation": record.operation_digest == document_digest(operation),
            "policy": record.policy_digest == operation.policy_digest,
            "verification": record.verification_digest == operation.verification_digest,
        }
        failures = sorted(name for name, valid in bindings.items() if not valid)
        if failures:
            raise OperatorRecordError(f"database privilege result disagrees: {', '.join(failures)}")
        path = directory / DATABASE_PRIVILEGE_RESULT_RELATIVE_PATH
        _write_private_json(path, record.model_dump(mode="json"))
        return path

    def load_database_privilege_result(
        self,
        deployment_directory: Path,
    ) -> DatabasePrivilegeResultRecord:
        """Load exact grant verification and temporary-capability cleanup evidence."""

        directory = self._require_directory(deployment_directory)
        operation = self.load_database_privilege_operation(directory)
        record = _read_model(
            directory / DATABASE_PRIVILEGE_RESULT_RELATIVE_PATH,
            DatabasePrivilegeResultRecord,
            "database privilege result",
        )
        if (
            record.deployment_id != operation.deployment_id
            or record.operation_digest != document_digest(operation)
            or record.policy_digest != operation.policy_digest
            or record.verification_digest != operation.verification_digest
        ):
            raise OperatorRecordError("database privilege result disagrees")
        return record

    def _validate_live_provider_capability_activation(
        self,
        deployment_directory: Path,
        record: LiveProviderCapabilityActivationRecord,
    ) -> None:
        """Rebind one activation record to every immutable local prerequisite.

        The canonical transaction and a closed non-secret activation record are inputs. The method
        reads the intent, runtime profile, copied preflight result, foundation output and its digest
        record, and successful migration readback. It performs no provider access or mutation and
        returns ``None`` only when every digest, provider selection, secret ID, optional preflight
        version, and rights timestamp agrees. Any missing or contradictory prerequisite raises
        ``OperatorRecordError`` before a record can be accepted or reused.
        """

        directory = self._require_directory(deployment_directory)
        intent = self.load_intent(directory)
        profile = self.load_runtime_profile(directory)
        preflight = self.load_preflight_result(directory)
        requirements = preflight.live_requirements
        if requirements is None:
            raise OperatorRecordError("live-provider activation requires live preflight inputs")
        foundation_output_path = directory / "terraform/foundation/output.json"
        foundation_output = read_private_json(
            foundation_output_path,
            "foundation Terraform output",
        )
        foundation_record = _read_model(
            directory / "records/foundation-output.v1.json",
            TerraformOutputRecord,
            "foundation Terraform output record",
        )
        migration = read_private_json(
            directory / MIGRATION_READBACK_RELATIVE_PATH,
            "Finance migration readback",
        )
        configured_versions = {
            "model": requirements.model.secret.version,
            "market": requirements.market.secret.version,
            "news": requirements.news.secret.version,
        }
        selected_versions = {
            "model": record.model_secret.version,
            "market": record.market_secret.version,
            "news": record.news_secret.version,
        }
        foundation_entry = foundation_output.get("foundation")
        foundation_value = (
            foundation_entry.get("value") if isinstance(foundation_entry, Mapping) else None
        )
        foundation_secrets = (
            foundation_value.get("live_provider_secrets")
            if isinstance(foundation_value, Mapping)
            else None
        )
        foundation_secret_ids = (
            {
                role: metadata.get("secret_id")
                for role, metadata in foundation_secrets.items()
                if isinstance(role, str) and isinstance(metadata, Mapping)
            }
            if isinstance(foundation_secrets, Mapping)
            else {}
        )
        selected_secret_ids = {
            "model": record.model_secret.id,
            "market": record.market_secret.id,
            "news": record.news_secret.id,
        }
        expected_secret_ids = {
            "model": requirements.model.secret.secret_id,
            "market": requirements.market.secret.secret_id,
            "news": requirements.news.secret.secret_id,
        }
        bindings = {
            "deployment": record.deployment_id == intent.deployment_id,
            "source revision": (
                record.application_source_revision == intent.application_source_revision
            ),
            "qualification kind": record.qualification_kind == intent.qualification_kind,
            "project": record.project_id == intent.project_id,
            "project number": record.project_number == intent.project_number,
            "live intent": intent.provider_mode == profile.provider_mode == "live",
            "live model mode": intent.model_mode == profile.model_mode == "openai_live",
            "intent digest": record.intent_digest == document_digest(intent),
            "runtime profile digest": (record.runtime_profile_digest == document_digest(profile)),
            "preflight digest": record.preflight_result_digest == document_digest(preflight),
            "requirements digest": (
                record.live_requirements_digest == document_digest(requirements)
            ),
            "provider policy": (
                record.provider_policy_digest
                == intent.provider_policy_digest
                == preflight.provider_policy_digest
            ),
            "provider configuration": (
                record.live_provider_configuration_digest
                == intent.live_provider_configuration_digest
                == preflight.live_provider_configuration_digest
            ),
            "foundation output kind": foundation_record.plan_kind == "foundation",
            "foundation output deployment": (
                foundation_record.deployment_id == intent.deployment_id
            ),
            "foundation output record": (
                record.foundation_output_record_digest == document_digest(foundation_record)
            ),
            "foundation output digest": (
                record.foundation_output_digest
                == foundation_record.output_digest
                == file_digest(foundation_output_path, "foundation Terraform output")
            ),
            "foundation secret IDs": (
                foundation_secret_ids == selected_secret_ids == expected_secret_ids
            ),
            "migration": record.migration_readback_digest == document_digest(migration),
            "model selection": (
                record.model_provider == requirements.model.provider
                and record.model_mode == requirements.model.model_mode
                and record.model == requirements.model.model
            ),
            "market selection": record.market_provider == requirements.market.provider,
            "news selection": record.news_provider == requirements.news.provider,
            "rights timestamp": record.rights_reconfirmed_at >= requirements.rights_reviewed_at,
            "feature entitlement": (
                record.feature_entitlement_status == requirements.feature_entitlement_status
            ),
            "automatic fallback": (
                record.automatic_fallback_allowed == requirements.automatic_fallback_allowed
            ),
            "configured versions": all(
                configured is None or selected_versions[role] == configured
                for role, configured in configured_versions.items()
            ),
        }
        failures = sorted(name for name, valid in bindings.items() if not valid)
        if failures:
            raise OperatorRecordError(
                "live-provider capability activation disagrees: " + ", ".join(failures)
            )

    def write_live_provider_capability_activation(
        self,
        deployment_directory: Path,
        record: LiveProviderCapabilityActivationRecord,
    ) -> Path:
        """Append one successful capability activation after all local bindings validate."""

        directory = self._require_directory(deployment_directory)
        self._validate_live_provider_capability_activation(directory, record)
        path = directory / LIVE_PROVIDER_CAPABILITY_ACTIVATION_RELATIVE_PATH
        _write_private_json(path, record.model_dump(mode="json"))
        return path

    def load_live_provider_capability_activation(
        self,
        deployment_directory: Path,
    ) -> LiveProviderCapabilityActivationRecord:
        """Load and rebind one immutable live-provider capability activation record."""

        directory = self._require_directory(deployment_directory)
        record = _read_model(
            directory / LIVE_PROVIDER_CAPABILITY_ACTIVATION_RELATIVE_PATH,
            LiveProviderCapabilityActivationRecord,
            "live-provider capability activation",
        )
        self._validate_live_provider_capability_activation(directory, record)
        return record

    def write_migration_attempt(
        self,
        deployment_directory: Path,
        record: MigrationAttemptRecord,
    ) -> Path:
        """Append one bounded failed-execution record without provider payloads."""

        directory = self._require_directory(deployment_directory)
        intent = self.load_intent(directory)
        images = self.load_image_publication(directory)
        if (
            record.deployment_id != intent.deployment_id
            or record.application_source_revision != intent.application_source_revision
            or record.project_id != intent.project_id
            or record.backend_image != images.backend_image
            or record.region != images.region
        ):
            raise OperatorRecordError("migration attempt disagrees with transaction")
        path = directory / MIGRATION_ATTEMPTS_RELATIVE_PATH / f"{record.execution_name}.v1.json"
        _write_private_json(path, record.model_dump(mode="json"))
        return path

    def write_platform_integration(
        self,
        deployment_directory: Path,
        record: PlatformIntegrationRecord,
    ) -> Path:
        """Append exact application-validated bundle and infrastructure-projection bindings."""

        directory = self._require_directory(deployment_directory)
        intent = self.load_intent(directory)
        bundle_path = directory / PLATFORM_BUNDLE_RELATIVE_PATH
        input_path = directory / INTEGRATION_INPUT_RELATIVE_PATH
        integration_input = read_private_json(
            input_path, "Finance infrastructure integration input"
        )
        application_project = integration_input.get("application_project")
        bindings = {
            "deployment": record.deployment_id == intent.deployment_id,
            "project": record.project_id == intent.project_id,
            "project number": record.project_number == intent.project_number,
            "bundle file digest": record.integration_bundle_file_digest
            == file_digest(bundle_path, "Platform Integration Bundle"),
            "infrastructure input digest": record.infrastructure_input_digest
            == document_digest(integration_input),
            "application": integration_input.get("application_id") == record.application_id,
            "environment": integration_input.get("environment") == record.environment,
            "platform revision": integration_input.get("platform_source_revision")
            == record.platform_source_revision,
            "platform source authority": integration_input.get("platform_source_authority")
            == record.platform_source_authority,
            "Platform qualification": integration_input.get("qualification_status")
            == record.qualification_status,
            "generation": integration_input.get("generation") == record.generation,
            "bundle digest": integration_input.get("integration_bundle_digest")
            == record.integration_bundle_digest,
            "input project": isinstance(application_project, Mapping)
            and application_project.get("project_id") == record.project_id
            and application_project.get("project_number") == record.project_number,
        }
        failures = sorted(name for name, valid in bindings.items() if not valid)
        if failures:
            raise OperatorRecordError(f"platform integration disagrees: {', '.join(failures)}")
        path = directory / "records/platform-integration.v1.json"
        _write_private_json(path, record.model_dump(mode="json"))
        return path

    def write_apply_result(
        self,
        deployment_directory: Path,
        record: TerraformApplyRecord,
    ) -> Path:
        """Append an apply result bound to the previously validated exact saved plan."""

        directory = self._require_directory(deployment_directory)
        intent = self.load_intent(directory)
        plan_path = directory / "records" / f"{record.plan_kind}-validated-plan.v1.json"
        plan = _read_model(plan_path, ValidatedTerraformPlanRecord, "validated plan record")
        bindings = {
            "deployment": record.deployment_id == intent.deployment_id,
            "source revision": record.application_source_revision
            == intent.application_source_revision,
            "validated plan digest": record.validated_plan_record_digest == document_digest(plan),
            "saved plan digest": record.saved_plan_digest == plan.saved_plan_digest,
        }
        failures = sorted(name for name, valid in bindings.items() if not valid)
        if failures:
            raise OperatorRecordError(f"apply result disagrees: {', '.join(failures)}")
        path = directory / "records" / f"{record.plan_kind}-apply-result.v1.json"
        _write_private_json(path, record.model_dump(mode="json"))
        return path

    def write_output_record(
        self,
        deployment_directory: Path,
        record: TerraformOutputRecord,
    ) -> Path:
        """Append a digest-bound record for one private post-apply Terraform output asset."""

        directory = self._require_directory(deployment_directory)
        intent = self.load_intent(directory)
        apply_path = directory / "records" / f"{record.plan_kind}-apply-result.v1.json"
        apply_record = _read_model(apply_path, TerraformApplyRecord, "Terraform apply record")
        output_path = directory / "terraform" / record.plan_kind / "output.json"
        bindings = {
            "deployment": record.deployment_id == intent.deployment_id,
            "apply deployment": apply_record.deployment_id == intent.deployment_id,
            "apply kind": apply_record.plan_kind == record.plan_kind,
            "apply record digest": record.apply_record_digest == document_digest(apply_record),
            "output digest": record.output_digest == file_digest(output_path, "Terraform output"),
        }
        failures = sorted(name for name, valid in bindings.items() if not valid)
        if failures:
            raise OperatorRecordError(f"Terraform output record disagrees: {', '.join(failures)}")
        path = directory / "records" / f"{record.plan_kind}-output.v1.json"
        _write_private_json(path, record.model_dump(mode="json"))
        return path

    def write_attachment_resolution(
        self,
        deployment_directory: Path,
        resolution: AttachmentResolution,
    ) -> Path:
        """Append generated attachment values only when all source records remain exact."""

        directory = self._require_directory(deployment_directory)
        intent = self.load_intent(directory)
        profile = self.load_runtime_profile(directory)
        integration = read_private_json(
            directory / INTEGRATION_INPUT_RELATIVE_PATH,
            "Finance infrastructure integration input",
        )
        knowledge = read_private_json(
            directory / KNOWLEDGE_EVIDENCE_RELATIVE_PATH,
            "Finance knowledge-release evidence",
        )
        migration = read_private_json(
            directory / MIGRATION_READBACK_RELATIVE_PATH,
            "Finance migration readback",
        )
        bindings = {
            "deployment": resolution.deployment_id == intent.deployment_id,
            "intent": resolution.intent_digest == document_digest(intent),
            "runtime profile": resolution.runtime_profile_digest == document_digest(profile),
            "integration input": resolution.integration_input_digest
            == document_digest(integration),
            "knowledge evidence": resolution.knowledge_release_evidence_digest
            == document_digest(knowledge),
            "migration readback": resolution.migration_readback_digest
            == document_digest(migration),
        }
        if intent.provider_mode == "live":
            activation = self.load_live_provider_capability_activation(directory)
            bindings["live-provider capability activation"] = (
                resolution.live_provider_capability_activation_digest == document_digest(activation)
            )
        else:
            bindings["credential-free provider projection"] = (
                resolution.provider_mode == "credential_free"
                and resolution.live_provider_capability_activation_digest is None
                and resolution.live_provider_runtime is None
            )
        failures = sorted(name for name, valid in bindings.items() if not valid)
        if failures:
            raise OperatorRecordError(f"attachment resolution disagrees: {', '.join(failures)}")
        path = directory / RESOLUTION_RELATIVE_PATH
        _write_private_json(path, resolution.model_dump(mode="json"))
        return path

    def _require_directory(self, deployment_directory: Path) -> Path:
        """Require one absolute transaction directory contained by the selected root."""

        if not deployment_directory.is_absolute():
            raise OperatorRecordError("deployment directory must be absolute")
        try:
            resolved_root = self.root.resolve(strict=True)
            resolved_directory = deployment_directory.resolve(strict=True)
            resolved_directory.relative_to(resolved_root)
        except (OSError, ValueError) as error:
            raise OperatorRecordError(
                "deployment directory is outside the operator-record root"
            ) from error
        if not resolved_directory.is_dir():
            raise OperatorRecordError("deployment transaction is unavailable")
        return resolved_directory

    def _require_owner_bootstrap_directory(self, operation_directory: Path) -> Path:
        """Require one exact attempt directory under the standalone bootstrap root."""

        directory = self._require_directory(operation_directory)
        try:
            expected_parent = (self.root / OWNER_BOOTSTRAP_ROOT_RELATIVE_PATH).resolve(strict=True)
        except OSError as error:
            raise OperatorRecordError("owner-bootstrap record root is unavailable") from error
        if directory.parent != expected_parent:
            raise OperatorRecordError("owner-bootstrap operation directory is invalid")
        return directory


def read_attachment_resolution(deployment_directory: Path) -> AttachmentResolution:
    """Load one generated attachment resolution from its canonical record path."""

    return _read_model(
        deployment_directory / RESOLUTION_RELATIVE_PATH,
        AttachmentResolution,
        "attachment resolution",
    )


def read_private_json(path: Path, description: str) -> dict[str, Any]:
    """Read one private JSON object without reflecting its path or content on failure."""

    try:
        if path.is_symlink() or path.stat().st_mode & 0o077:
            raise OperatorRecordError(f"{description} is not owner-private")
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise OperatorRecordError(f"{description} is unavailable or invalid") from error
    if not isinstance(value, dict):
        raise OperatorRecordError(f"{description} must be one JSON object")
    return value


def file_digest(path: Path, description: str) -> str:
    """Return a SHA-256 digest for one private file without exposing its contents."""

    import hashlib

    digest = hashlib.sha256()
    try:
        if path.is_symlink() or path.stat().st_mode & 0o077:
            raise OperatorRecordError(f"{description} is not owner-private")
        with path.open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError as error:
        raise OperatorRecordError(f"{description} is unavailable") from error
    return f"sha256:{digest.hexdigest()}"


def _write_private_json(path: Path, document: Mapping[str, Any]) -> None:
    """Create one canonical mode-0600 JSON file without overwrite."""

    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    rendered = json.dumps(document, indent=2, sort_keys=True, allow_nan=False) + "\n"
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            output.write(rendered)
    except OSError as error:
        raise OperatorRecordError("operator record could not be created") from error


def _read_model(
    path: Path,
    model: type[RecordModel],
    description: str,
) -> RecordModel:
    """Validate one private JSON record through its closed immutable model."""

    try:
        return model.model_validate(read_private_json(path, description))
    except ValueError as error:
        raise OperatorRecordError(f"{description} is invalid") from error


def validate_runtime_overrides(values: Mapping[str, str]) -> None:
    """Validate the small non-secret runtime override surface."""

    validators: dict[str, bool] = {}
    if "AIFA_LOG_LEVEL" in values:
        validators["AIFA_LOG_LEVEL"] = values["AIFA_LOG_LEVEL"] in {
            "DEBUG",
            "INFO",
            "WARNING",
            "ERROR",
            "CRITICAL",
        }
    if "AIFA_OBSERVABILITY_MODE" in values:
        validators["AIFA_OBSERVABILITY_MODE"] = values["AIFA_OBSERVABILITY_MODE"] in {
            "disabled",
            "in_memory",
            "opentelemetry",
        }
    if "AIFA_OTEL_EXPORT_ENABLED" in values:
        validators["AIFA_OTEL_EXPORT_ENABLED"] = values["AIFA_OTEL_EXPORT_ENABLED"] in {
            "true",
            "false",
        }
    if "AIFA_OTEL_EXPORTER_OTLP_ENDPOINT" in values:
        endpoint = values["AIFA_OTEL_EXPORTER_OTLP_ENDPOINT"]
        parsed_endpoint = urlsplit(endpoint)
        validators["AIFA_OTEL_EXPORTER_OTLP_ENDPOINT"] = (
            1 <= len(endpoint) <= 500
            and parsed_endpoint.scheme in {"http", "https"}
            and bool(parsed_endpoint.hostname)
            and parsed_endpoint.username is None
            and parsed_endpoint.password is None
            and not parsed_endpoint.query
            and not parsed_endpoint.fragment
            and not any(character.isspace() for character in endpoint)
        )
    if "AIFA_OTEL_METRIC_EXPORT_INTERVAL_MILLIS" in values:
        value = values["AIFA_OTEL_METRIC_EXPORT_INTERVAL_MILLIS"]
        validators["AIFA_OTEL_METRIC_EXPORT_INTERVAL_MILLIS"] = value.isdigit() and (
            1_000 <= int(value) <= 600_000
        )
    if "AIFA_WORKFLOW_MAXIMUM_GRAPH_HOPS" in values:
        value = values["AIFA_WORKFLOW_MAXIMUM_GRAPH_HOPS"]
        validators["AIFA_WORKFLOW_MAXIMUM_GRAPH_HOPS"] = value.isdigit() and (4 <= int(value) <= 64)
    invalid = sorted(key for key, valid in validators.items() if not valid)
    if invalid:
        raise ValueError(f"runtime profile contains invalid values: {', '.join(invalid)}")


def _ensure_private_directory(path: Path) -> None:
    """Create or tighten one operator-record directory to owner-only access."""

    try:
        path.mkdir(mode=0o700, exist_ok=True)
        if path.is_symlink() or not path.is_dir():
            raise OperatorRecordError("operator-record directory is invalid")
        path.chmod(0o700)
    except OSError as error:
        raise OperatorRecordError("operator-record directory could not be prepared") from error
