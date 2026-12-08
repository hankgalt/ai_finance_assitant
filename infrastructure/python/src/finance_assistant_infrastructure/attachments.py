"""Validated Finance attachment configuration and document contracts."""

from __future__ import annotations

import os
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    StringConstraints,
    model_validator,
)

from finance_assistant_infrastructure.gcp_project import load_project_environment
from finance_assistant_infrastructure.integration_input import (
    FinanceInfrastructureIntegrationInput,
    consume_infrastructure_integration_input,
    document_digest,
)
from finance_assistant_infrastructure.operator_records import (
    DEFAULT_OPERATOR_RECORDS_ROOT,
    INTEGRATION_INPUT_RELATIVE_PATH,
    MIGRATION_READBACK_RELATIVE_PATH,
    SAFE_RUNTIME_OVERRIDE_KEYS,
    AttachmentResolution,
    DeploymentId,
    DeploymentIntent,
    LiveProviderRuntimeProjection,
    OperatorRecordError,
    OperatorRecordStore,
    ProviderSecretMetadata,
    RuntimeProfile,
    read_attachment_resolution,
    read_private_json,
    validate_runtime_overrides,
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
ResourceReference = Annotated[
    str,
    StringConstraints(
        pattern=(
            r"^urn:comfforts:app-platform:gcp:cloud-run:[1-9][0-9]{5,18}:"
            r"[a-z][a-z0-9-]{1,61}[a-z0-9]:[a-z][a-z0-9-]{1,61}[a-z0-9]$"
        )
    ),
]

DEFAULT_PROJECT_ENVIRONMENT_FILE = Path(__file__).resolve().parents[4] / ".env" / ".gcp.env"


class AttachmentConfigurationError(ValueError):
    """Raised before Terraform or provider access when attachment configuration is invalid."""


class _ClosedModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class AttachmentConfiguration(_ClosedModel):
    """Exact record-derived inputs for one Finance attachment revision."""

    project_id: str = Field(pattern=r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
    project_number: str = Field(pattern=r"^[1-9][0-9]{5,18}$")
    region: str = Field(pattern=r"^[a-z][a-z0-9-]{1,61}[a-z0-9]$")
    deployment_stage: Literal["qualification", "staging", "production"]
    application_source_revision: SourceRevision
    attachment_revision: StrictInt = Field(ge=1, le=2_147_483_647)
    previous_attachment_revision: StrictInt | None = Field(
        default=None,
        ge=1,
        le=2_147_483_647,
    )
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
    backend_runtime_overrides: dict[str, str] = Field(default_factory=dict)
    integration_input_path: Path
    integration_input_digest: Digest
    migration_readback_path: Path
    migration_readback_digest: Digest

    @model_validator(mode="after")
    def validate_project_bindings(self) -> AttachmentConfiguration:
        """Require project-owned images, identities, database, and monotonic revision."""

        registry = f"{self.region}-docker.pkg.dev/{self.project_id}/finance-containers/"
        images = (self.backend_image, self.frontend_image, self.cloud_sql_proxy_image)
        if any(not image.startswith(registry) for image in images):
            raise ValueError("attachment images must use the selected Finance registry")
        expected_identities = {
            self.backend_service_account_email: "finance-backend",
            self.frontend_service_account_email: "finance-frontend",
        }
        for email, account_id in expected_identities.items():
            if email != f"{account_id}@{self.project_id}.iam.gserviceaccount.com":
                raise ValueError("attachment service account does not match the Finance project")
        if not self.instance_connection_name.startswith(f"{self.project_id}:{self.region}:"):
            raise ValueError("database instance does not match the Finance project and region")
        if (
            self.previous_attachment_revision is not None
            and self.attachment_revision <= self.previous_attachment_revision
        ):
            raise ValueError("attachment revision must increase monotonically")
        if (
            not self.integration_input_path.is_absolute()
            or not self.migration_readback_path.is_absolute()
        ):
            raise ValueError("attachment document paths must be absolute")
        unsupported = sorted(set(self.backend_runtime_overrides) - SAFE_RUNTIME_OVERRIDE_KEYS)
        if unsupported:
            raise ValueError("attachment runtime overrides contain unsupported keys")
        validate_runtime_overrides(self.backend_runtime_overrides)
        if self.provider_mode == "credential_free":
            if self.model_mode != "credential_free" or any(
                value is not None
                for value in (
                    self.live_provider_capability_activation_digest,
                    self.live_provider_runtime,
                )
            ):
                raise ValueError("credential-free attachment contains live-provider input")
        elif (
            self.model_mode != "openai_live"
            or self.provider_secret_metadata is None
            or self.live_provider_capability_activation_digest is None
            or self.live_provider_runtime is None
        ):
            raise ValueError("live attachment provider input is incomplete")
        return self


class FinanceMigrationReadback(_ClosedModel):
    """Least-data proof that the selected database was migrated or freshly verified.

    Version 1 records prove one exact mutation-capable migration execution and remain readable as
    historical M12 evidence. Version 2 records additionally bind the stable Finance schema
    contract and distinguish an executed migration from an operator-approved reuse backed by a
    fresh read-only execution of the current backend image. Reuse provenance identifies only the
    prior transaction and readback digest; it carries no database value, provider payload, or
    credential. The closed validator rejects mixed version fields and incomplete provenance.
    """

    contract_version: Literal[1, 2]
    document_kind: Literal["finance-migration-readback"]
    project_id: str = Field(pattern=r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")
    project_number: str = Field(pattern=r"^[1-9][0-9]{5,18}$")
    region: str
    deployment_stage: Literal["qualification", "staging", "production"]
    application_source_revision: SourceRevision
    backend_image: ImageReference
    database_privilege_result_digest: Digest
    schema_contract_digest: Digest | None = None
    job_name: str = Field(min_length=1, max_length=63)
    execution_name: str = Field(min_length=1, max_length=255)
    result_mode: Literal["migrated", "reused"] | None = None
    reused_from_deployment_id: DeploymentId | None = None
    reused_from_readback_digest: Digest | None = None
    schema_version: Literal[6]
    owner_bootstrap_schema_version_read_granted: Literal[True] | None = Field(
        default=None,
        exclude=True,
    )
    status: Literal["succeeded"]
    observed_at: AwareDatetime

    @model_validator(mode="after")
    def validate_versioned_evidence(self) -> FinanceMigrationReadback:
        """Require v1 migration-only shape or complete v2 migration/reuse evidence.

        The validator is pure and performs no provider or filesystem access. It preserves the
        historical literal-true owner-bootstrap compatibility field only through its excluded
        declaration above; false or additional legacy fields remain invalid.
        """

        versioned = (
            self.schema_contract_digest,
            self.result_mode,
            self.reused_from_deployment_id,
            self.reused_from_readback_digest,
        )
        if self.contract_version == 1:
            if any(value is not None for value in versioned):
                raise ValueError("migration readback v1 contains v2 evidence")
            return self
        if self.owner_bootstrap_schema_version_read_granted is not None:
            raise ValueError("migration readback v2 contains historical compatibility evidence")
        if self.schema_contract_digest is None or self.result_mode is None:
            raise ValueError("migration readback v2 is incomplete")
        reuse = (self.reused_from_deployment_id, self.reused_from_readback_digest)
        if self.result_mode == "reused" and any(value is None for value in reuse):
            raise ValueError("reused migration readback has incomplete provenance")
        if self.result_mode == "migrated" and any(value is not None for value in reuse):
            raise ValueError("migrated readback contains reuse provenance")
        return self


class AttachmentTargetReadback(_ClosedModel):
    """Exact normalized provider readback for one Finance Cloud Run attachment."""

    attachment_id: Literal["api", "web"]
    resource_reference: ResourceReference
    mount_path: Literal["/", "/api"]
    forwarding_mode: Literal["preserve", "strip_application_prefix"]
    owner_application_id: Literal["finance-assistant"]
    adapter_kind: Literal["gcp-cloud-run-v1"]
    application_project_id: str
    network_reference: str
    subnetwork_reference: str
    egress_mode: Literal["all-traffic"]
    ingress_mode: Literal["shared_edge_only"]
    caller_grant: str
    audience: Literal["urn:comfforts:app-platform:audience:finance-assistant"]
    environment_label: Literal["qualification", "staging", "production"]
    ready: Literal[True]
    public_invoker: Literal[False]
    service_account_email: str
    image: ImageReference
    latest_ready_revision: str = Field(min_length=1, max_length=255)


class AttachmentProviderSecretReadback(_ClosedModel):
    """Least-data runtime binding and IAM proof for one durable provider secret container."""

    role: Literal["model", "market", "news"]
    secret_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,255}$")
    environment_variable: str | None = Field(default=None, pattern=r"^AIFA_[A-Z0-9_]+$")
    version: str | None = Field(default=None, pattern=r"^[1-9][0-9]*$")
    backend_secret_accessor: bool


class FinanceAttachmentReadback(_ClosedModel):
    """Complete canonical readback emitted only after both target validations pass."""

    contract_version: Literal[1] = 1
    document_kind: Literal["finance-attachment-readback"] = "finance-attachment-readback"
    platform_environment: Literal["staging", "production"]
    application_id: Literal["finance-assistant"] = "finance-assistant"
    application_source_revision: SourceRevision
    attachment_revision: StrictInt = Field(ge=1, le=2_147_483_647)
    integration_bundle_digest: Digest
    provider_mode: Literal["credential_free", "live"] = "credential_free"
    model_mode: Literal["credential_free", "openai_live"] = "credential_free"
    live_provider_capability_activation_digest: Digest | None = None
    provider_secret_bindings: tuple[AttachmentProviderSecretReadback, ...] = ()
    provider_configuration_verified: Literal[True] = True
    secret_payloads_recorded: Literal[False] = False
    observed_at: AwareDatetime
    targets: tuple[AttachmentTargetReadback, AttachmentTargetReadback]

    @model_validator(mode="after")
    def validate_complete_set(self) -> FinanceAttachmentReadback:
        """Require canonical api/web ordering, exact routes, and unique references."""

        if [target.attachment_id for target in self.targets] != ["api", "web"]:
            raise ValueError("attachment readback must contain canonical api and web targets")
        if len({target.resource_reference for target in self.targets}) != 2:
            raise ValueError("attachment resource references must be unique")
        expected_routes = {
            "api": ("/api", "strip_application_prefix"),
            "web": ("/", "preserve"),
        }
        if any(
            (target.mount_path, target.forwarding_mode) != expected_routes[target.attachment_id]
            for target in self.targets
        ):
            raise ValueError("attachment readback routes do not match Finance attachment policy")
        bindings = self.provider_secret_bindings
        if self.provider_mode == "credential_free":
            if self.model_mode != "credential_free" or (
                self.live_provider_capability_activation_digest is not None
            ):
                raise ValueError("credential-free readback contains a live-provider identity")
            if bindings and (
                [binding.role for binding in bindings] != ["model", "market", "news"]
                or any(
                    binding.environment_variable is not None
                    or binding.version is not None
                    or binding.backend_secret_accessor
                    for binding in bindings
                )
            ):
                raise ValueError("credential-free readback contains a live-provider binding")
        elif (
            self.model_mode != "openai_live"
            or self.live_provider_capability_activation_digest is None
            or [binding.role for binding in bindings] != ["model", "market", "news"]
            or any(
                binding.environment_variable is None
                or binding.version is None
                or not binding.backend_secret_accessor
                for binding in bindings
            )
        ):
            raise ValueError("live-provider attachment readback is incomplete")
        if bindings and len({binding.secret_id for binding in bindings}) != 3:
            raise ValueError("provider readback requires three distinct secret containers")
        if self.provider_mode == "live" and tuple(
            binding.environment_variable for binding in bindings
        ) not in {
            (
                "AIFA_OPENAI_API_KEY",
                "AIFA_ALPHA_VANTAGE_API_KEY",
                "AIFA_TAVILY_API_KEY",
            ),
            (
                "AIFA_OPENAI_API_KEY",
                "AIFA_MASSIVE_API_KEY",
                "AIFA_TAVILY_API_KEY",
            ),
        }:
            raise ValueError("live-provider readback environment selection is invalid")
        return self


def provider_literal_environment(configuration: AttachmentConfiguration) -> dict[str, str]:
    """Return the exact non-secret provider environment expected on the backend container.

    The immutable attachment configuration is the only input. Credential-free mode returns only
    its paired selectors. Live mode projects the selected model, market, news, entitlement, rate,
    budget, deadline, cache, and no-fallback settings already frozen in the resolution. Secret
    environment names and versions are deliberately excluded. The pure function performs no file,
    provider, Terraform, credential, payload, or mutation operation.
    """

    environment: dict[str, str] = {
        "AIFA_PROVIDER_MODE": configuration.provider_mode,
        "AIFA_MODEL_MODE": configuration.model_mode,
    }
    runtime = configuration.live_provider_runtime
    if runtime is None:
        return environment
    market_prefix = {
        "alpha_vantage": "AIFA_ALPHA_VANTAGE",
        "massive": "AIFA_MASSIVE",
    }[runtime.market_provider]
    environment.update(
        {
            "AIFA_MARKET_DATA_PROVIDER": runtime.market_provider,
            f"{market_prefix}_TERMS_APPROVED": "true",
            f"{market_prefix}_ENTITLEMENT": runtime.market_entitlement,
            "AIFA_MARKET_PROVIDER_REQUEST_BUDGET": str(runtime.market_request_budget),
            "AIFA_MARKET_PROVIDER_REQUESTS_PER_MINUTE": str(runtime.market_requests_per_minute),
            "AIFA_TAVILY_TERMS_APPROVED": "true",
            "AIFA_TAVILY_ENTITLEMENT": runtime.news_entitlement,
            "AIFA_NEWS_PROVIDER_REQUEST_BUDGET": str(runtime.news_request_budget),
            "AIFA_NEWS_PROVIDER_REQUESTS_PER_MINUTE": str(runtime.news_requests_per_minute),
            "AIFA_OPENAI_MODEL": runtime.model,
            "AIFA_OPENAI_TERMS_APPROVED": "true",
            "AIFA_MODEL_REQUEST_BUDGET": str(runtime.model_request_budget),
            "AIFA_API_RUN_DEADLINE_SECONDS": str(runtime.run_deadline_seconds),
            "AIFA_LOCAL_DEPLOYMENT_AUDIENCE": "owner_only",
            "AIFA_PROVIDER_CACHE_ENABLED": "false",
        }
    )
    return environment


def load_attachment_configuration(
    *,
    environment: Mapping[str, str] | None = None,
    project_environment_file: Path = DEFAULT_PROJECT_ENVIRONMENT_FILE,
    records_root: Path = DEFAULT_OPERATOR_RECORDS_ROOT,
    deployment_directory: Path,
) -> AttachmentConfiguration:
    """Derive exact attachment configuration from one immutable transaction.

    ``.gcp.env`` supplies only the project identity and must agree with the approved intent. Every
    workload value, path, and digest comes from canonical records beneath ``deployment_directory``;
    `.finance.env` diagnostic overrides are consumed only while creating and freezing the intent's
    non-secret runtime profile; its provider/model selectors are resolved by preflight and the
    later live-aware intent consumer. No provider, Terraform, network, credential, or mutation
    operation occurs.
    """

    selected = os.environ if environment is None else environment
    project = load_project_environment(selected, project_environment_file)
    return load_attachment_configuration_from_project_environment(
        project_environment=project,
        records_root=records_root,
        deployment_directory=deployment_directory,
    )


def load_attachment_configuration_from_project_environment(
    *,
    project_environment: Mapping[str, str],
    records_root: Path = DEFAULT_OPERATOR_RECORDS_ROOT,
    deployment_directory: Path,
) -> AttachmentConfiguration:
    """Derive attachment configuration from an already validated project selection.

    Callers that have crossed the strict ``.gcp.env`` boundary use this interface so nested
    record derivation cannot reread ambient or repository-local configuration.
    """

    project_id = project_environment.get("FA_GCP_PROJECT_ID", "").strip()
    project_number = project_environment.get("FA_GCP_PROJECT_NUMBER", "").strip()
    store = OperatorRecordStore(records_root)
    try:
        intent = store.load_intent(deployment_directory)
        profile = store.load_runtime_profile(deployment_directory)
        resolution = read_attachment_resolution(deployment_directory)
        integration_path = deployment_directory / INTEGRATION_INPUT_RELATIVE_PATH
        migration_path = deployment_directory / MIGRATION_READBACK_RELATIVE_PATH
        integration_document = read_private_json(
            integration_path, "infrastructure integration input"
        )
        migration_document = read_private_json(migration_path, "migration readback")
        integration = consume_infrastructure_integration_input(
            integration_document,
            expected_digest=resolution.integration_input_digest,
        )
        consume_migration_readback(
            migration_document,
            expected_digest=resolution.migration_readback_digest,
        )
        _validate_record_bindings(
            intent=intent,
            profile=profile,
            resolution=resolution,
            integration=integration,
            project_id=project_id,
            project_number=project_number,
        )
        return AttachmentConfiguration(
            project_id=intent.project_id,
            project_number=intent.project_number,
            region=integration.network.region,
            deployment_stage=intent.deployment_stage,
            application_source_revision=intent.application_source_revision,
            attachment_revision=intent.attachment_revision,
            previous_attachment_revision=intent.previous_attachment_revision,
            backend_image=resolution.backend_image,
            frontend_image=resolution.frontend_image,
            cloud_sql_proxy_image=resolution.cloud_sql_proxy_image,
            backend_service_account_email=resolution.backend_service_account_email,
            frontend_service_account_email=resolution.frontend_service_account_email,
            instance_connection_name=resolution.instance_connection_name,
            database_name=resolution.database_name,
            qdrant_url=resolution.qdrant_url,
            qdrant_secret_id=resolution.qdrant_secret_id,
            qdrant_secret_version=resolution.qdrant_secret_version,
            provider_mode=resolution.provider_mode,
            model_mode=resolution.model_mode,
            provider_secret_metadata=resolution.provider_secret_metadata,
            live_provider_capability_activation_digest=(
                resolution.live_provider_capability_activation_digest
            ),
            live_provider_runtime=resolution.live_provider_runtime,
            backend_runtime_overrides=profile.backend_overrides,
            integration_input_path=integration_path,
            integration_input_digest=resolution.integration_input_digest,
            migration_readback_path=migration_path,
            migration_readback_digest=resolution.migration_readback_digest,
        )
    except (OperatorRecordError, ValueError) as error:
        raise AttachmentConfigurationError("attachment operator records are invalid") from error


def _validate_record_bindings(
    *,
    intent: DeploymentIntent,
    profile: RuntimeProfile,
    resolution: AttachmentResolution,
    integration: FinanceInfrastructureIntegrationInput,
    project_id: str,
    project_number: str,
) -> None:
    """Reject any disagreement among project, intent, generated values, and Platform input."""

    bindings = {
        "project environment ID": bool(project_id) and project_id == intent.project_id,
        "project environment number": bool(project_number)
        and project_number == intent.project_number,
        "resolution deployment": resolution.deployment_id == intent.deployment_id,
        "resolution intent digest": resolution.intent_digest == document_digest(intent),
        "resolution runtime digest": resolution.runtime_profile_digest
        == intent.runtime_profile_digest,
        "profile target": profile.target_environment == intent.target_environment,
        "provider mode": resolution.provider_mode
        == (intent.provider_mode or profile.provider_mode),
        "model mode": resolution.model_mode == (intent.model_mode or profile.model_mode),
        "integration target": integration.environment == intent.target_environment,
        "integration project ID": integration.application_project.project_id == intent.project_id,
        "integration project number": integration.application_project.project_number
        == intent.project_number,
    }
    failures = sorted(name for name, valid in bindings.items() if not valid)
    if failures:
        raise AttachmentConfigurationError(f"attachment records disagree: {', '.join(failures)}")


def consume_migration_readback(
    document: Mapping[str, Any],
    *,
    expected_digest: str,
) -> FinanceMigrationReadback:
    """Validate one closed migration readback and its independently transferred digest."""

    readback = FinanceMigrationReadback.model_validate(document)
    if document_digest(document) != expected_digest:
        raise AttachmentConfigurationError("migration readback digest mismatch")
    return readback


def build_attachment_variables(
    configuration: AttachmentConfiguration,
    integration_document: Mapping[str, Any],
    migration_document: Mapping[str, Any],
) -> dict[str, object]:
    """Build exact Terraform variables after both document seams and bindings validate.

    The pure function consumes decoded non-secret documents and returns no variable set unless the
    project, region, stage, source revision, image, migration, network, and identity bindings all
    agree. It performs no file, provider, Terraform, network, credential, or mutation operation.
    """

    try:
        integration = consume_infrastructure_integration_input(
            integration_document,
            expected_digest=configuration.integration_input_digest,
        )
        migration = consume_migration_readback(
            migration_document,
            expected_digest=configuration.migration_readback_digest,
        )
    except ValueError as error:
        raise AttachmentConfigurationError("attachment input document is invalid") from error
    _validate_attachment_bindings(configuration, integration, migration)
    return {
        "project_id": configuration.project_id,
        "project_number": configuration.project_number,
        "region": configuration.region,
        "platform_environment": integration.environment,
        "deployment_stage": configuration.deployment_stage,
        "application_source_revision": configuration.application_source_revision,
        "attachment_revision": configuration.attachment_revision,
        "integration_bundle_digest": integration.integration_bundle_digest,
        "platform_network": {
            "network_reference": integration.network.network_reference,
            "subnetwork_reference": integration.network.subnetwork_reference,
            "egress_mode": integration.network.egress_mode,
        },
        "platform_identity": integration.identity.model_dump(mode="json"),
        "backend_image": configuration.backend_image,
        "frontend_image": configuration.frontend_image,
        "cloud_sql_proxy_image": configuration.cloud_sql_proxy_image,
        "backend_service_account_email": configuration.backend_service_account_email,
        "frontend_service_account_email": configuration.frontend_service_account_email,
        "instance_connection_name": configuration.instance_connection_name,
        "database_name": configuration.database_name,
        "qdrant_url": configuration.qdrant_url,
        "qdrant_secret_id": configuration.qdrant_secret_id,
        "qdrant_secret_version": configuration.qdrant_secret_version,
        "provider_mode": configuration.provider_mode,
        "model_mode": configuration.model_mode,
        "provider_secret_metadata": (
            configuration.provider_secret_metadata.model_dump(mode="json")
            if configuration.provider_secret_metadata is not None
            else None
        ),
        "live_provider_capability_activation_digest": (
            configuration.live_provider_capability_activation_digest
        ),
        "live_provider_runtime": (
            configuration.live_provider_runtime.model_dump(mode="json")
            if configuration.live_provider_runtime is not None
            else None
        ),
        "provider_literal_environment": provider_literal_environment(configuration),
        "backend_runtime_overrides": dict(sorted(configuration.backend_runtime_overrides.items())),
        "migration_readback": {
            "job_name": migration.job_name,
            "execution_name": migration.execution_name,
            "application_source_revision": migration.application_source_revision,
            "backend_image": migration.backend_image,
            "database_privilege_result_digest": migration.database_privilege_result_digest,
            "schema_version": migration.schema_version,
            "status": migration.status,
        },
    }


def _validate_attachment_bindings(
    configuration: AttachmentConfiguration,
    integration: FinanceInfrastructureIntegrationInput,
    migration: FinanceMigrationReadback,
) -> None:
    """Reject any cross-document project, stage, source, image, or region mismatch."""

    expected_stage = (
        {"qualification", "staging"} if integration.environment == "staging" else {"production"}
    )
    bindings = {
        "integration project ID": integration.application_project.project_id
        == configuration.project_id,
        "integration project number": integration.application_project.project_number
        == configuration.project_number,
        "integration region": integration.network.region == configuration.region,
        "deployment stage": configuration.deployment_stage in expected_stage,
        "migration project ID": migration.project_id == configuration.project_id,
        "migration project number": migration.project_number == configuration.project_number,
        "migration region": migration.region == configuration.region,
        "migration stage": migration.deployment_stage == configuration.deployment_stage,
        "migration source": migration.application_source_revision
        == configuration.application_source_revision,
        "migration image": migration.backend_image == configuration.backend_image,
    }
    failures = sorted(name for name, valid in bindings.items() if not valid)
    if failures:
        raise AttachmentConfigurationError(f"attachment inputs disagree: {', '.join(failures)}")


def read_json_object(path: Path, description: str) -> dict[str, Any]:
    """Read one local JSON object with generic failure text and no partial result."""

    import json

    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise AttachmentConfigurationError(f"{description} is unavailable or invalid") from error
    if not isinstance(value, dict):
        raise AttachmentConfigurationError(f"{description} must be one JSON object")
    return value


def utc_timestamp(value: datetime) -> datetime:
    """Return one timezone-aware timestamp or reject it before readback construction."""

    if value.tzinfo is None or value.utcoffset() is None:
        raise AttachmentConfigurationError("provider observation time must be timezone-aware")
    return value
